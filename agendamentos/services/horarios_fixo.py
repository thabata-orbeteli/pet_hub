"""Horários reserváveis do fornecedor FIXO — G45 (a)(b)(c), T-006.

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
  confere, com as duas bordas inclusivas.

(c) *"Cabem os dois?"* é respondido **só no arranjo paralelo**: todos os pets
no mesmo início, cada um com um profissional. É a mesma leitura do móvel
(`agendamentos/horario.py`, `disponiveis >= N`). O "2 de 3" e o melhor
arranjo NÃO são procurados aqui — são a busca do §8.9, step 2. O arranjo
SEQUENCIAL no fixo (o mesmo banhista, um pet depois do outro) vale no MVP
(`multiplos-pets.md` §3.1) e `criar_reserva` o aceita, mas oferecê-lo na grade
é decisão em aberto — G67. Não ampliar sem ela.

A atribuição que decide `para_todos` é a MESMA de `_agendar_fixo`: pets por
`pk`, cada um com o primeiro profissional livre por ordem de cadastro (§10.8
D1) que ainda não foi usado. Um emparelhamento melhor poderia achar lugar onde
essa ordem não acha — e ofereceria o que o checkout recusa. O limite está
registrado no G66.

O profissional não sai daqui: o cliente escolhe o horário, não quem atende
(§3.5.6), como o `Horario` do móvel não expõe a van. Leitura sem lock — quem
garante o recurso é `criar_reserva`, sob `FOR UPDATE`.

Escopo por `fornecedor` explícito, sem `.para(membro)`: é o fluxo do cliente
(mesmo desenho de `disponibilidade`). Sem HTTP (§4.1).
"""

import dataclasses
import datetime

from agendamentos.services.disponibilidade import horarios_livres_fixo
from agendamentos.services.reserva import janela_de_antecedencia
from catalogo.services import compor_atendimento
from fornecedores.models import Fornecedor
from fornecedores.services import TipoFornecedorInvalido
from nucleo.tempo import instante_local


@dataclasses.dataclass(frozen=True, slots=True)
class HorarioReservavel:
    """Um início reservável do dia. `cabem`: cada pet que cabe SOZINHO aqui,
    por `pk` — é o que vira `[Só o Thor]` (§10.5). `para_todos`: cabem todos
    juntos, em paralelo, pela atribuição de `criar_reserva`."""

    inicio: datetime.datetime  # UTC (§4.3)
    cabem: tuple
    para_todos: bool


def horarios_reservaveis_fixo(fornecedor, data_local, pedidos):
    """`pedidos`: `[(pet, servicos), ...]`, um por pet — o carrinho de cada
    um. Devolve os `HorarioReservavel` do dia LOCAL, em ordem; só entra o
    início em que pelo menos um pet cabe.

    Fornecedor inativo ou dia fora da janela de antecedência: `()`, sem
    compor e sem ler a agenda. Serviço que o fornecedor não oferece ao pet, ou
    condição que ele não atende na data, levanta a `ReservaInvalida` da
    composição — a mesma mensagem que o checkout daria. Fornecedor móvel,
    lista vazia ou pet repetido é erro de quem chama."""
    if fornecedor.tipo != Fornecedor.Tipo.FIXO:
        raise TipoFornecedorInvalido("Horário reservável derivado é do fornecedor fixo; no móvel é a vaga (§3.5.5.1).")
    pets = sorted((pet for pet, _ in pedidos), key=lambda pet: pet.pk)  # a ordem de `_agendar_fixo`
    if not pets:
        raise ValueError("Sem pet não há o que reservar.")
    if len({pet.pk for pet in pets}) != len(pets):
        raise ValueError("Cada pet entra uma vez — como em criar_reserva.")
    if not fornecedor.ativo:
        return ()
    primeiro, ultimo = janela_de_antecedencia()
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
    horarios = []
    for inicio in inicios:
        cabem = tuple(pet for pet in pets if livres_do[pet.pk].get(inicio))
        if cabem:
            horarios.append(HorarioReservavel(inicio, cabem, _cabem_todos(pets, livres_do, inicio)))
    return tuple(horarios)


def _dia_toca_a_janela(data_local, primeiro, ultimo):
    """O dia LOCAL `[00h, 00h do dia seguinte)` tem algum instante em
    `[primeiro, ultimo]`."""
    comeco = instante_local(data_local, datetime.time.min)
    fim = instante_local(data_local + datetime.timedelta(days=1), datetime.time.min)
    return comeco <= ultimo and fim > primeiro


def _cabem_todos(pets, livres_do, inicio):
    """A atribuição de `_agendar_fixo`, sem banco: pets por `pk`, cada um com
    o primeiro profissional livre (por id) que nenhum anterior pegou. Mesmo
    início = intervalos sobrepostos, então quem já foi usado está ocupado para
    o próximo — é o que a releitura de `criar_reserva` enxergaria."""
    usados = set()
    for pet in pets:
        candidato = next((p for p in livres_do[pet.pk].get(inicio, []) if p.pk not in usados), None)
        if candidato is None:
            return False
        usados.add(candidato.pk)
    return True
