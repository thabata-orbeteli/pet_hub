"""A grade de horários para a tela (E3.5 C4, §17.2) — camada HTTP, não serviço.
O móvel vem primeiro; o Pet Shop (fixo, T-007) está no fim do arquivo.

Só LÊ o que já existe: `vagas_livres_movel` (vaga e van livres, sem lock) e
`janela_de_antecedencia` (a MESMA janela que `criar_reserva` confere — uma vaga
que o checkout recusaria não é horário, §4.18). Nenhuma regra de domínio nova
(§17.3): a van nunca sai daqui, o cliente não a vê (§3.5.5.4), e quem garante a
vaga de verdade é `criar_reserva`, sob lock, na C5.

⚠️ Duas pessoas podem clicar no mesmo horário (§10.6): por isso a escolha guardada
na sessão é reconferida contra a grade a CADA leitura (`escolha_vigente`), e não
confiada.
"""

import dataclasses
import datetime

from agendamentos.carrinho import Carrinho, escolha_fixo_guardada, escolha_guardada
from agendamentos.models import ParadaMovel
from agendamentos.services.horarios_fixo import horarios_reservaveis_fixo
from agendamentos.services.parada_movel import vagas_livres_movel
from agendamentos.services.reserva import janela_de_antecedencia
from nucleo.services import ReservaInvalida
from nucleo.tempo import fuso_parede
from pets.models import Pet


@dataclasses.dataclass(frozen=True, slots=True)
class Horario:
    """Uma parada reservável. `disponiveis` é quantos pets cabem NELA (vagas
    restantes e vans livres, o menor); `para_todos`, se cabem os `n_pets` com que
    a grade foi montada. Sem van, sem profissional."""

    parada: ParadaMovel
    inicio: datetime.datetime  # UTC (§4.3)
    disponiveis: int
    para_todos: bool


@dataclasses.dataclass(frozen=True, slots=True)
class Dia:
    data: datetime.date  # dia LOCAL
    horarios: tuple[Horario, ...]


@dataclasses.dataclass(frozen=True, slots=True)
class Selecao:
    """Uma escolha da sessão que ainda vale: o horário (lido agora) e os pets."""

    horario: Horario
    pets: tuple[Pet, ...]


def _do_dia(fornecedor, cidade, data, n_pets, primeiro, ultimo):
    return tuple(
        Horario(vaga.parada, vaga.inicio, vaga.disponiveis, vaga.disponiveis >= n_pets)
        for vaga in vagas_livres_movel(fornecedor, cidade, data)
        if primeiro <= vaga.inicio <= ultimo
    )


def grade(fornecedor, cidade, n_pets):
    """Os dias com horário reservável, em ordem, dentro de `janela_de_antecedencia()`.
    As datas candidatas são as que têm parada ativa na cidade (a mesma consulta de
    `busca._proxima_vaga`); parada lotada não está em `vagas_livres_movel` e dia
    sem horário não entra."""
    primeiro, ultimo = janela_de_antecedencia()
    fuso = fuso_parede()
    datas = (
        ParadaMovel.objects.filter(
            fornecedor=fornecedor,
            regiao=cidade,
            ativa=True,
            so_quem_ja_esta=False,
            data__gte=primeiro.astimezone(fuso).date(),
            data__lte=ultimo.astimezone(fuso).date(),
        )
        .values_list("data", flat=True)
        .distinct()
        .order_by("data")
    )
    dias = []
    for data in datas:
        if horarios := _do_dia(fornecedor, cidade, data, n_pets, primeiro, ultimo):
            dias.append(Dia(data, horarios))
    return tuple(dias)


def horario_da_parada(fornecedor, cidade, parada, n_pets):
    """O `Horario` desta parada, lido agora — `None` se ela não está na grade
    (lotou, saiu da janela, é de outra cidade). O POST e a leitura da escolha
    passam por aqui: a tela e a escolha nunca discordam."""
    primeiro, ultimo = janela_de_antecedencia()
    horarios = _do_dia(fornecedor, cidade, parada.data, n_pets, primeiro, ultimo)
    return next((horario for horario in horarios if horario.parada.pk == parada.pk), None)


def escolha_vigente(sessao, fornecedor, carrinho: Carrinho, endereco, cidade):
    """A escolha guardada na sessão, SE ainda vale: foi feita para este endereço,
    a parada é DESTE fornecedor (§16.1), os pets continuam no carrinho do tutor e
    ainda cabem. `None` caso contrário — sem efeito colateral; quem chama decide
    se avisa e descarta."""
    guardada = escolha_guardada(sessao, fornecedor)
    if guardada is None or endereco is None or guardada.endereco_id != endereco.pk:
        return None
    do_carrinho = {bloco.pet.pk: bloco.pet for bloco in carrinho.blocos}
    if not set(guardada.pet_ids) <= do_carrinho.keys():
        return None
    parada = ParadaMovel.objects.filter(pk=guardada.parada_id, fornecedor=fornecedor).first()
    if parada is None:
        return None
    pets = tuple(pet for pk, pet in do_carrinho.items() if pk in guardada.pet_ids)
    horario = horario_da_parada(fornecedor, cidade, parada, len(pets))
    if horario is None or not horario.para_todos:
        return None
    return Selecao(horario=horario, pets=pets)


# ─── Pet Shop (FIXO) — T-007 ───
#
# A grade do fixo é `horarios_reservaveis_fixo` (T-006/T-058/T-060), chamada como
# está: cada início traz os planos `cabem` / `para_todos` / `em_sequencia`
# (`Passo(pet, inicio, profissional)`). A tela mostra um dia por vez (decisão de
# 24/11/2026): cada dia custa uma leitura da agenda, e o prazo tem ~31.
#
# A sessão guarda os PASSOS VISÍVEIS — cada pet com o seu início — e o arranjo
# (decisão de 24/11/2026). A cada leitura a grade é relida e o profissional sai
# dela: o tutor nunca o vê (§3.5.6), e quem garante o recurso é `criar_reserva`,
# sob lock, com o plano relido. Se a grade não oferece mais exatamente aqueles
# passos, a escolha caiu — o que o tutor viu é o que vai ao checkout (§4.18).

ARRANJOS_FIXO = ("juntos", "sequencia", "so")


@dataclasses.dataclass(frozen=True, slots=True)
class InicioFixo:
    """Um início do dia, com os planos que a tela oferece. Com dois ou mais
    pets: `sequencia` (vem primeiro, "Mais comum") e `juntos` — `()` quando não
    cabem —, e `so` só quando nenhum dos dois cabe: os pets que cabem SOZINHOS
    aqui (`[14h só o Thor]`, §10.5). Com um pet só, o plano dele é `so`."""

    inicio: datetime.datetime  # UTC (§4.3)
    sequencia: tuple
    juntos: tuple
    so: tuple


@dataclasses.dataclass(frozen=True, slots=True)
class DiaFixo:
    """Um dia LOCAL da grade do fixo, em Manhã e Tarde (`marca-identidade.md`
    §6.8). `recusa` é a mensagem do domínio quando a composição na data é
    recusada (R4 — o pet vira `IDOSO` e o Pet Shop não atende): o dia não tem
    horário, e a tela diz por quê."""

    data: datetime.date
    manha: tuple[InicioFixo, ...]
    tarde: tuple[InicioFixo, ...]
    recusa: str | None = None

    @property
    def vazio(self):
        return not (self.manha or self.tarde)


@dataclasses.dataclass(frozen=True, slots=True)
class SelecaoFixo:
    """Uma escolha do fixo que ainda vale: o plano relido agora (com o
    profissional, que só o checkout usa) e o arranjo."""

    passos: tuple  # horarios_fixo.Passo, na ordem do atendimento
    arranjo: str

    @property
    def pets(self):
        return tuple(passo.pet for passo in self.passos)

    @property
    def data(self):
        return self.passos[0].inicio.astimezone(fuso_parede()).date()


def servicos_do_bloco(bloco):
    """Os serviços marcados de um pet do carrinho, na ordem do catálogo."""
    return [servico for servico in bloco.oferecidos if servico.pk in bloco.marcados]


def pedidos_do_carrinho(carrinho: Carrinho):
    """`[(pet, servicos)]` na ordem do carrinho — a que a sequência tenta
    primeiro (G67 b)."""
    return [(bloco.pet, servicos_do_bloco(bloco)) for bloco in carrinho.blocos]


def dias_do_prazo(fornecedor=None, *, taxi_dog=False):
    """Os dias LOCAIS que tocam a `janela_de_antecedencia()`, em ordem — com taxi
    dog, a janela que soma o deslocamento do `fornecedor` (§3.5.7)."""
    primeiro, ultimo = janela_de_antecedencia(fornecedor, taxi_dog=taxi_dog)
    fuso = fuso_parede()
    dia, fim = primeiro.astimezone(fuso).date(), ultimo.astimezone(fuso).date()
    dias = []
    while dia <= fim:
        dias.append(dia)
        dia += datetime.timedelta(days=1)
    return tuple(dias)


def _reservaveis(fornecedor, pedidos, data, taxi_dog):
    """`(horarios, None)` ou `((), mensagem)` quando a composição na data é
    recusada — regra de domínio vira conteúdo da tela, nunca 500."""
    try:
        return horarios_reservaveis_fixo(fornecedor, data, pedidos, taxi_dog=taxi_dog), None
    except ReservaInvalida as erro:
        return (), str(erro)


def dia_fixo(fornecedor, pedidos, data, *, taxi_dog=False):
    horarios, recusa = _reservaveis(fornecedor, pedidos, data, taxi_dog)
    varios = len(pedidos) > 1
    manha, tarde = [], []
    for horario in horarios:
        if varios:
            cabe_todos = horario.em_sequencia or horario.para_todos
            item = InicioFixo(horario.inicio, horario.em_sequencia, horario.para_todos, () if cabe_todos else horario.cabem)
        else:
            item = InicioFixo(horario.inicio, (), (), horario.cabem)
        (manha if horario.inicio.astimezone(fuso_parede()).hour < 12 else tarde).append(item)
    return DiaFixo(data, tuple(manha), tuple(tarde), recusa)


def proximo_dia_com_vaga(fornecedor, pedidos, depois_de=None, *, taxi_dog=False):
    """O primeiro `DiaFixo` do prazo com algum início, depois de `depois_de`
    (exclusive) — `None` se não há. Para no primeiro: no caso comum é o
    primeiro ou o segundo dia."""
    for data in dias_do_prazo(fornecedor, taxi_dog=taxi_dog):
        if depois_de is not None and data <= depois_de:
            continue
        dia = dia_fixo(fornecedor, pedidos, data, taxi_dog=taxi_dog)
        if not dia.vazio:
            return dia
    return None


def plano_escolhido(fornecedor, pedidos, inicio, arranjo, *, taxi_dog=False):
    """O plano do `arranjo` em `inicio`, relido agora com os pets de `pedidos`
    — `()` se ele não está mais na grade. O POST e a releitura da escolha
    passam por aqui: a tela e a escolha nunca discordam. `so` é um pet só (o
    plano dele é o `para_todos` da grade de um pet); `juntos` e `sequencia`,
    dois ou mais. Com `taxi_dog`, a grade é a da antecedência com o deslocamento."""
    um = len(pedidos) == 1
    if (arranjo == "so") != um or arranjo not in ARRANJOS_FIXO:
        return ()
    horarios, _ = _reservaveis(fornecedor, pedidos, inicio.astimezone(fuso_parede()).date(), taxi_dog)
    horario = next((horario for horario in horarios if horario.inicio == inicio), None)
    if horario is None:
        return ()
    return horario.em_sequencia if arranjo == "sequencia" else horario.para_todos


def escolha_vigente_fixo(sessao, fornecedor, carrinho: Carrinho):
    """A escolha do fixo guardada na sessão, SE ainda vale: os pets continuam
    no carrinho do tutor (§16.1) e a grade relida oferece exatamente os mesmos
    passos (pet e início de cada um) — com o taxi dog do carrinho, que muda a
    antecedência (T-011). `None` caso contrário — sem efeito colateral; quem
    chama decide se avisa e descarta."""
    guardada = escolha_fixo_guardada(sessao, fornecedor)
    if guardada is None:
        return None
    escolhidos = {pet_id for pet_id, _ in guardada.passos}
    pedidos = [
        (bloco.pet, servicos_do_bloco(bloco)) for bloco in carrinho.blocos if bloco.pet.pk in escolhidos
    ]
    if len(pedidos) != len(escolhidos):
        return None
    if guardada.arranjo != "so" and len(pedidos) != len(carrinho.blocos):
        return None  # "juntos"/"sequencia" são o carrinho inteiro — o "2 de 3" é step 2 (§8.9)
    inicio = min(inicio for _, inicio in guardada.passos)
    plano = plano_escolhido(fornecedor, pedidos, inicio, guardada.arranjo, taxi_dog=carrinho.taxi_dog)
    if tuple((passo.pet.pk, passo.inicio) for passo in plano) != guardada.passos:
        return None
    return SelecaoFixo(passos=plano, arranjo=guardada.arranjo)
