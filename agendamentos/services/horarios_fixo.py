"""Horários reserváveis do fornecedor FIXO — G45 (a)(b)(c), T-006 · G67, T-058
· G66 e G67 (b), T-060.

Um serviço só responde o que a tela de horário do fixo (T-007) pergunta: em
que inícios deste dia dá para reservar ESTES pets, com ESTES serviços? E a
resposta segue a regra do §4.18: **o que este serviço oferece, `criar_reserva`
aceita** (fora da corrida, que o §10.6 trata na hora de reservar).

Por isso ele junta as três coisas que, separadas, faziam a grade prometer o
que o checkout recusava:

- (b) compõe cada pet **na data** do atendimento (R4, §3.4.9) — `IDOSO` é
  derivado nela, e com ele a duração;
- pede `horarios_livres_fixo` com essa duração, por pet;
- (a) filtra pela `janela_de_antecedencia()` — a mesma que `criar_reserva`
  confere, com as duas bordas inclusivas. Com taxi dog, a mínima soma o
  deslocamento médio do pet shop (§3.5.7, T-011), dos dois lados.

**A grade procura a melhor distribuição; o checkout confere o plano
escolhido** (G66, G67 b — decisão de 18/11/2026). Cada resposta é um PLANO:
uma tupla de `Passo(pet, inicio, profissional)`, que a tela leva ao checkout
como `ItemFixo` — e `criar_reserva` valida esse plano exato sob lock, sem
reatribuir (`docs/arch/concorrencia-agenda.md` §10.8 D1). *"Cabem os dois?"*
é respondido nos dois arranjos do `multiplos-pets.md` §3.1, cada um num campo:

- **paralelo** (`para_todos`): todos os pets no mesmo início, cada um com um
  profissional diferente. A busca é um emparelhamento por retrocesso — pets
  por `pk`, profissionais por id (§10.8 D1) —, então o primeiro ramo é a
  atribuição gulosa de antes: onde ela já cabia, o plano é o mesmo; onde não
  cabia (Thor pega a Amanda e a Mel fica sem ninguém), outro emparelhamento é
  tentado.
- **em sequência** (`em_sequencia`): um pet logo depois do outro, a partir do
  início. As ordens são tentadas a partir da do carrinho (a primeira
  permutação dos `pedidos`); vale a primeira que cabe. Os intervalos ficam
  encostados e disjuntos, então um passo nunca disputa profissional com
  outro: cada um leva o primeiro livre por id durante o atendimento dele (a
  mesma `horarios_livres_fixo`, com a duração composta — buffer incluído), e
  todos os inícios ficam na janela (a borda de baixo morde o primeiro; a de
  cima, o último). Num Pet Shop de um banhista é ele em todos os passos. A
  contiguidade do §3.3 vale por construção.

As outras recusas de `_validar` (dono do pet, observação) não são de horário
e valem igual para qualquer plano.

O misto (dois juntos e o terceiro depois) e o "2 de 3" NÃO são procurados
aqui — seguem no `docs/arch/roadmap.md` §8.9, step 2. Sem teto de pets: são
n! ordens por início, e o carrinho real tem dois ou três.

O profissional está no plano, mas o tutor não o vê: o cliente escolhe o
horário, não quem atende (§3.5.6) — a tela usa o plano para reservar, não
para mostrar. Leitura sem lock — quem garante o recurso é `criar_reserva`,
sob `FOR UPDATE`.

Escopo por `fornecedor` explícito, sem `.para(membro)`: é o fluxo do cliente
(mesmo desenho de `disponibilidade`). Sem HTTP (§4.1).
"""

import dataclasses
import datetime
import itertools

from agendamentos.services.disponibilidade import horarios_livres_fixo
from agendamentos.services.reserva import janela_de_antecedencia
from catalogo.services import compor_atendimento
from fornecedores.models import Fornecedor
from fornecedores.services import TipoFornecedorInvalido
from nucleo.tempo import instante_local


@dataclasses.dataclass(frozen=True, slots=True)
class Passo:
    """Um passo de um plano: o pet, o início dele e quem o atende — é o
    `ItemFixo` que a tela manda ao checkout."""

    pet: object
    inicio: datetime.datetime  # UTC (§4.3)
    profissional: object


@dataclasses.dataclass(frozen=True, slots=True)
class HorarioReservavel:
    """Um início reservável do dia; os três campos são planos (tuplas de
    `Passo`). `cabem`: um passo por pet que cabe SOZINHO aqui, por `pk` — é o
    que vira `[Só o Thor]` (§10.5). `para_todos`: todos juntos, em paralelo;
    `()` quando não cabem. `em_sequencia`: um depois do outro a partir daqui,
    na primeira ordem que cabe; `()` quando nenhuma cabe — ou com um pet só."""

    inicio: datetime.datetime  # UTC (§4.3)
    cabem: tuple
    para_todos: tuple
    em_sequencia: tuple


def horarios_reservaveis_fixo(fornecedor, data_local, pedidos, *, taxi_dog=False):
    """`pedidos`: `[(pet, servicos), ...]`, um por pet, na ordem do carrinho.
    Devolve os `HorarioReservavel` do dia LOCAL, em ordem; só entra o início
    em que pelo menos um pet cabe. `taxi_dog`: o tutor escolheu busca e entrega —
    a janela começa depois do deslocamento médio (§3.5.7).

    Fornecedor não `APROVADO` (T-069) ou dia fora da janela de antecedência: `()`, sem
    compor e sem ler a agenda. Serviço que o fornecedor não oferece ao pet, ou
    condição que ele não atende na data, levanta a `ReservaInvalida` da
    composição — a mesma mensagem que o checkout daria. Fornecedor móvel,
    lista vazia ou pet repetido é erro de quem chama."""
    if fornecedor.tipo != Fornecedor.Tipo.FIXO:
        raise TipoFornecedorInvalido("Horário reservável derivado é do fornecedor fixo; no móvel é a vaga (§3.5.5.1).")
    pets = sorted((pet for pet, _ in pedidos), key=lambda pet: pet.pk)  # a ordem do paralelo
    if not pets:
        raise ValueError("Sem pet não há o que reservar.")
    if len({pet.pk for pet in pets}) != len(pets):
        raise ValueError("Cada pet entra uma vez — como em criar_reserva.")
    if not fornecedor.aprovado:
        return ()
    primeiro, ultimo = janela_de_antecedencia(fornecedor, taxi_dog=taxi_dog)
    if not _dia_toca_a_janela(data_local, primeiro, ultimo):
        return ()

    servicos_do = {pet.pk: servicos for pet, servicos in pedidos}
    duracao_do = {
        pet.pk: compor_atendimento(fornecedor, pet, servicos_do[pet.pk], data_local).duracao_minutos for pet in pets
    }
    # Uma leitura da agenda por duração distinta: início → profissionais livres, por id.
    livres_por_duracao = {
        duracao: {
            horario.inicio: horario.profissionais for horario in horarios_livres_fixo(fornecedor, data_local, duracao)
        }
        for duracao in set(duracao_do.values())
    }
    livres_do = {pet.pk: livres_por_duracao[duracao_do[pet.pk]] for pet in pets}

    inicios = sorted(
        {inicio for livres in livres_por_duracao.values() for inicio in livres if primeiro <= inicio <= ultimo}
    )
    na_ordem_do_carrinho = [pet for pet, _ in pedidos]
    horarios = []
    for inicio in inicios:
        cabem = tuple(Passo(pet, inicio, livres_do[pet.pk][inicio][0]) for pet in pets if livres_do[pet.pk].get(inicio))
        if cabem:
            horarios.append(
                HorarioReservavel(
                    inicio,
                    cabem,
                    _plano_paralelo(pets, livres_do, inicio),
                    _plano_sequencial(na_ordem_do_carrinho, livres_do, duracao_do, inicio, ultimo),
                )
            )
    return tuple(horarios)


def _dia_toca_a_janela(data_local, primeiro, ultimo):
    """O dia LOCAL `[00h, 00h do dia seguinte)` tem algum instante em
    `[primeiro, ultimo]`."""
    comeco = instante_local(data_local, datetime.time.min)
    fim = instante_local(data_local + datetime.timedelta(days=1), datetime.time.min)
    return comeco <= ultimo and fim > primeiro


def _plano_paralelo(pets, livres_do, inicio):
    """G66 — todos os `pets` em `inicio`, cada um com um profissional livre
    que nenhum outro usa, ou `()`. Retrocesso: pets por `pk`, candidatos por
    id; o primeiro ramo é a atribuição gulosa (§10.8 D1), e só quando ela
    deixa alguém sem profissional os outros emparelhamentos são tentados.
    Mesmo início = intervalos sobrepostos, então um profissional não serve a
    dois pets — é o que a constraint recusaria no checkout. Com um pet só, é
    o passo dele em `cabem`, como antes."""
    escolhidos = _emparelhar(pets, livres_do, inicio, usados=frozenset())
    if escolhidos is None:
        return ()
    return tuple(Passo(pet, inicio, profissional) for pet, profissional in zip(pets, escolhidos, strict=True))


def _emparelhar(pets, livres_do, inicio, usados):
    """Os profissionais de `pets`, na ordem deles, sem repetir nenhum de
    `usados` — ou `None` se não há emparelhamento."""
    if not pets:
        return []
    for candidato in livres_do[pets[0].pk].get(inicio, []):
        if candidato.pk in usados:
            continue
        resto = _emparelhar(pets[1:], livres_do, inicio, usados | {candidato.pk})
        if resto is not None:
            return [candidato, *resto]
    return None


def _plano_sequencial(ordem_do_carrinho, livres_do, duracao_do, inicio, ultimo):
    """G67 (b) revisto — os pets um logo depois do outro a partir de `inicio`,
    na primeira ordem que cabe, começando pela do carrinho; `()` se nenhuma
    cabe ou com um pet só."""
    if len(ordem_do_carrinho) < 2:
        return ()
    for ordem in itertools.permutations(ordem_do_carrinho):
        plano = _em_fila(ordem, livres_do, duracao_do, inicio, ultimo)
        if plano:
            return plano
    return ()


def _em_fila(ordem, livres_do, duracao_do, inicio, ultimo):
    """Os pets de `ordem` encostados a partir de `inicio`, ou `()`. Cada passo
    leva o primeiro profissional livre pela duração dele (é o que `livres_do`
    guarda, por início), e nenhum início pode passar de `ultimo`
    (`_conferir_antecedencia` olha o maior). Os intervalos são disjuntos,
    então o que `criar_reserva` insere para um passo não ocupa o seguinte —
    nem quando é o mesmo profissional. `livres_do` só tem inícios deste dia:
    passo que cairia no seguinte não acha ninguém."""
    passos = []
    for pet in ordem:
        livres = livres_do[pet.pk].get(inicio)
        if inicio > ultimo or not livres:
            return ()
        passos.append(Passo(pet, inicio, livres[0]))
        inicio += datetime.timedelta(minutes=duracao_do[pet.pk])
    return tuple(passos)
