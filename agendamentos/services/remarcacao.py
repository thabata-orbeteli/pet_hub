"""Remarcação — `docs/arch/modelagem-dados.md` §3.7.6 · `cancelamentos.md` §2.3, §2.4 ·
`multiplos-pets.md` §3.3 · G44 (T-027).

**Remarcar move, não recria** (§3.7.6): o MESMO `Agendamento` muda `inicio`/`fim`
e o recurso (profissional no fixo; van e parada no móvel), com um evento
`REAGENDADO` por pet movido. O snapshot do atendimento (preço, porte, duração
composta) **não é recalculado** — é o serviço já comprado noutro horário
(`cancelamentos.md` §2.3, `architecture.md` §4.7). No fixo o `fim` novo é o início
novo + a duração que já estava gravada; no móvel, a vaga inteira (regra A,
`docs/arch/concorrencia-agenda.md` §10.9).

**Mover um pet é criar horário novo** (G44): o horário novo passa pelo que a
criação confere — antecedência (com taxi dog, somando o deslocamento — G105 (d)),
"uma ida só", a região do endereço da reserva no móvel, o pet livre em qualquer pet
shop (§10.9, "toda porta nova que grava `inicio`/`fim` trava o `Pet`") — e a
**contiguidade da reserva**: a união dos `[inicio, fim)` dos agendamentos ATIVOS da
reserva, com os movidos já no lugar novo, continua um intervalo só. Por isso a
remarcação aceita vários pets de uma vez: mover só o Thor para longe da Mel é
recusado; mover os dois juntos passa.

**Remarcação tardia** (`cancelamentos.md` §2.4) — no MVP o limite substitui a multa,
e nada de dinheiro se move. É tardia a remarcação de ORIGEM `CLIENTE` com menos de
`CANCELAMENTO_SEM_CUSTO_HORAS` até o horário COMBINADO (§4.17) de algum pet movido.
Ela conta **1** por chamada — dois pets movidos juntos são uma remarcação só, como o
mock mostra (*"Esta será a 1ª de 2"* para a reserva inteira) — até
`REMARCACOES_TARDIAS_POR_RESERVA`, e o horário novo fica até
`REMARCACAO_HORIZONTE_DIAS` depois da data ORIGINAL da reserva (a do primeiro
horário combinado, não a da última remarcação — senão o horizonte andaria junto).
Outra origem não consome (G61: o pedido de remarcação do dono; `cancelamentos.md`
§7.3: a recusa por atraso).

O contador mora no log: cada `REAGENDADO` grava `dados = {de, para, remarcacao,
tardia, antecedencia_minutos, inicio_original}`. "Log para auditoria, coluna para
cálculo" (§3.7.7) — o contador é lido UMA reserva por vez, no ato, e não em massa;
se a medição do piloto (G18) precisar de conta em massa, aí vira coluna.

**Só `AGENDADO` se remarca.** Aguardando o Pix *"não há o que remarcar ainda"*
(`docs/mocks/tutor-agendamentos.html`, C4b): o tutor cancela sem custo e agenda de
novo. Em andamento já começou, e o que terminou não volta.

Ordem de lock (§10.9, com a `Reserva` entre o `Pet` e a `ParadaMovel`): `Pet` →
`Reserva` → `ParadaMovel` → `Van`/`Profissional` → `Agendamento`. A `Reserva`
travada serializa duas remarcações da MESMA reserva — sem ela, o Thor e a Mel
movidos em duas abas passariam, cada um, na contiguidade contra a posição velha do
outro, e a reserva acabaria espalhada. É a mesma ordem `Reserva` → `Agendamento`
do *"Recebi o Pix"* e da expiração (§10.7). As trocas de horário entre pets da
mesma reserva correm com a trava de sobreposição ADIADA e conferida no fim, como o
remanejo (§10.10, decisão 4).

Sem HTTP (§4.1): a tela é a T-033 (tutor) e o pedido de remarcação é a T-024.
"""

import dataclasses
import datetime
import uuid

from django.db import connection, transaction
from django.db.models import Count, IntegerField, Subquery
from django.db.models.fields.json import KT
from django.db.models.functions import Coalesce

from agendamentos.models import (
    STATUS_ATIVOS,
    Agendamento,
    AgendamentoEvento,
    Origem,
    ParadaMovel,
    Reserva,
    StatusAgendamento,
    TipoEvento,
)
from agendamentos.services.disponibilidade import horarios_livres_fixo
from agendamentos.services.eventos import antecedencia_minutos, registrar_evento
from agendamentos.services.parada_movel import vagas_livres_movel
from agendamentos.services.remanejo import CONSTRAINTS_DE_RECURSO
from agendamentos.services.reserva import (
    MENSAGEM_HORARIO_OCUPADO,
    HorarioIndisponivel,
    HorarioOcupado,
    PetJaAgendado,
    ReservaInvalida,
    _conferir_antecedencia,
    _conferir_contiguidade,
    traduzindo_concorrencia,
)
from fornecedores.models import Fornecedor, Profissional, Van
from nucleo.parametros import parametro
from nucleo.tempo import fuso_parede, hora_parede
from pets.models import Pet
from regioes.services import regiao_esta_em

__all__ = [
    "MovimentoFixo",
    "MovimentoMovel",
    "RemarcacaoInvalida",
    "contagem_de_remarcacoes",
    "remarcacoes_da_reserva",
    "remarcacoes_tardias",
    "subconsulta_de_remarcacoes",
    "limite_da_remarcacao_tardia",
    "remarcar",
]


class RemarcacaoInvalida(ReservaInvalida):
    """Remarcação que a regra recusa — a mensagem é para a tela, como está
    (§10.6). Subclasse de `ReservaInvalida`: quem já trata o erro da criação
    trata este."""


class PetJaAgendadoNaRemarcacao(RemarcacaoInvalida, PetJaAgendado):
    """O pet já tem outro agendamento ativo no horário novo (§10.9), em qualquer pet
    shop. É `RemarcacaoInvalida` — as três portas que remarcam (o *"Remarcar"*, a
    consulta por atraso e o pedido de remarcação) tratam a recusa com a mensagem na
    tela, nunca 500 (T-095, A104) — e é `PetJaAgendado`, com o `existente`, como na
    criação."""


@dataclasses.dataclass(frozen=True, slots=True)
class MovimentoFixo:
    """Um pet no Pet Shop: o início novo e o profissional do PLANO que a grade
    ofereceu (G66, como o `ItemFixo`) — conferido exato, sem reatribuir."""

    agendamento: Agendamento
    inicio: datetime.datetime  # UTC (§4.3), na grade
    profissional: Profissional


@dataclasses.dataclass(frozen=True, slots=True)
class MovimentoMovel:
    """Um pet no Pet Móvel: a vaga nova. A van sai da vaga: a do pet, se estiver
    livre lá; senão a do pet anterior desta remarcação (F); senão a primeira livre."""

    agendamento: Agendamento
    parada: ParadaMovel


# ─── O contador e o horizonte (cancelamentos.md §2.4) ───


def _eventos_da_reserva(reserva):
    return _eventos_da_reserva_id(reserva.pk)


def remarcacoes_da_reserva(reserva_id):
    """Quantas remarcações a reserva teve, de qualquer origem — uma por chamada do
    `remarcar`, que grava o mesmo `dados.remarcacao` em cada pet movido (T-027). É a
    faixa do `REMARCADO`, da M2–M4 e da consulta de atraso (`docs/arch/motor-notificacoes.md`
    §15.2): o número do horário combinado de agora."""
    return _eventos_da_reserva_id(reserva_id).aggregate(n=Count(KT("dados__remarcacao"), distinct=True))["n"]


def subconsulta_de_remarcacoes(reserva):
    """O mesmo número, numa subconsulta — `reserva` é o `OuterRef` da reserva. `NULL`
    sem remarcação: quem anota põe o `Coalesce(…, 0)`."""
    return (
        AgendamentoEvento.objects.filter(agendamento__reserva=reserva, tipo=TipoEvento.REAGENDADO)
        .order_by()
        .values("agendamento__reserva")
        .annotate(n=Count(KT("dados__remarcacao"), distinct=True))
        .values("n")
    )


def contagem_de_remarcacoes(reserva):
    """`subconsulta_de_remarcacoes` pronta para o `annotate`, com o 0 no lugar do `NULL`."""
    return Coalesce(Subquery(subconsulta_de_remarcacoes(reserva), output_field=IntegerField()), 0)


def _eventos_da_reserva_id(reserva_id):
    return AgendamentoEvento.objects.filter(agendamento__reserva_id=reserva_id, tipo=TipoEvento.REAGENDADO)


def remarcacoes_tardias(reserva):
    """Quantas remarcações em cima da hora a reserva já usou — por chamada de
    `remarcar`, não por pet, e só as de origem `CLIENTE`. Pública porque a tela
    (T-033) escreve *"Esta será a {n+1}ª de 2"*."""
    return (
        _eventos_da_reserva(reserva)
        .filter(origem=Origem.CLIENTE, dados__tardia=True)
        .values("dados__remarcacao")
        .distinct()
        .count()
    )


def _inicio_original(agendamento):
    """O primeiro horário combinado deste agendamento: o `inicio_original` do
    primeiro `REAGENDADO`, ou o `inicio` atual se ele nunca foi remarcado."""
    primeiro = (
        AgendamentoEvento.objects.filter(agendamento_id=agendamento.pk, tipo=TipoEvento.REAGENDADO)
        .order_by("criado_em", "id")
        .values_list("dados__inicio_original", flat=True)
        .first()
    )
    return datetime.datetime.fromisoformat(primeiro) if primeiro else agendamento.inicio


def limite_da_remarcacao_tardia(reserva):
    """A última DATA local (inclusiva) para onde a remarcação em cima da hora leva
    o horário: a data original da reserva + `REMARCACAO_HORIZONTE_DIAS`. A data
    original é a do primeiro horário combinado do pet que vinha antes — cancelado
    ou não: cancelar um pet não empurra o horizonte. Pública para a tela
    (*"Dá para remarcar até {data}"*)."""
    originais = [_inicio_original(agendamento) for agendamento in reserva.agendamentos.all()]
    data = min(originais).astimezone(fuso_parede()).date()
    return data + datetime.timedelta(days=parametro("REMARCACAO_HORIZONTE_DIAS"))


# ─── O serviço ───


def remarcar(reserva, movimentos, *, ator_user, ator_tipo, origem):
    """`movimentos`: lista de `MovimentoFixo` (Pet Shop) ou `MovimentoMovel` (Pet
    Móvel), um por pet movido, todos desta `reserva`. Move as linhas e grava um
    `REAGENDADO` por pet, ou levanta `ErroDeReserva` sem mudar nada. Devolve os
    agendamentos movidos, na ordem do novo `(inicio, id)`."""
    with traduzindo_concorrencia(), transaction.atomic():
        fornecedor = reserva.fornecedor
        _validar(reserva, fornecedor, movimentos)
        # §10.9 — o topo da cadeia: os pets movidos, em ordem de id.
        _travar_pets(movimentos)
        # Serializa remarcações da mesma reserva (ver o topo). `of=("self",)`:
        # só a linha da reserva.
        reserva = Reserva.objects.select_for_update(of=("self",)).select_related("fornecedor").get(pk=reserva.pk)
        ids = {movimento.agendamento.pk for movimento in movimentos}
        atuais = {ag.pk: ag for ag in Agendamento.objects.filter(reserva_id=reserva.pk).select_related("pet")}
        _conferir_estado(atuais, ids)
        tardia = _tardia(origem, [atuais[pk] for pk in ids])
        if fornecedor.tipo == Fornecedor.Tipo.FIXO:
            destinos = _destinos_fixo(fornecedor, movimentos, atuais)
        else:
            destinos = _destinos_movel(reserva, fornecedor, movimentos)
        if all(
            (destino.inicio, destino.fim) == (atuais[pk].inicio, atuais[pk].fim) for pk, destino in destinos.items()
        ):
            raise RemarcacaoInvalida("Escolha um horário diferente do atual.")
        _conferir_regras_do_horario_novo(reserva, fornecedor, atuais, destinos, tardia)
        for pk, destino in destinos.items():
            _conferir_pet_livre(atuais[pk], destino.inicio, destino.fim)
        # Os recursos, em (inicio, id) — §10.7, D4 —, cada um conferido com o
        # lock na mão.
        if fornecedor.tipo == Fornecedor.Tipo.FIXO:
            _confirmar_profissionais(fornecedor, destinos, ids)
        else:
            _escolher_vans(fornecedor, destinos, atuais, ids)
        return _mover(
            atuais,
            destinos,
            tardia=tardia,
            ator_user=ator_user,
            ator_tipo=ator_tipo,
            origem=origem,
        )


@dataclasses.dataclass(slots=True)
class _Destino:
    inicio: datetime.datetime
    fim: datetime.datetime
    profissional: Profissional | None = None
    parada: ParadaMovel | None = None
    van: Van | None = None


def _validar(reserva, fornecedor, movimentos):
    """Antes de qualquer lock: a forma da chamada. O estado (status, horário)
    é conferido depois, na linha fresca."""
    if not movimentos:
        raise RemarcacaoInvalida("Escolha pelo menos um pet para remarcar.")
    tipo = MovimentoFixo if fornecedor.tipo == Fornecedor.Tipo.FIXO else MovimentoMovel
    if any(not isinstance(movimento, tipo) for movimento in movimentos):
        raise RemarcacaoInvalida(
            "Pet shop fixo remarca por horário; pet móvel, por vaga — o pedido não bate com o pet shop."
        )
    ids = [movimento.agendamento.pk for movimento in movimentos]
    if len(set(ids)) != len(ids):
        raise RemarcacaoInvalida("Cada pet entra uma vez na remarcação.")
    if any(movimento.agendamento.reserva_id != reserva.pk for movimento in movimentos):
        raise RemarcacaoInvalida("Esse atendimento é de outra reserva.")
    for movimento in movimentos:
        # §16.1 — nunca se trava linha de outra empresa.
        if tipo is MovimentoFixo:
            if movimento.profissional is None or movimento.profissional.fornecedor_id != fornecedor.pk:
                raise RemarcacaoInvalida("Esse horário não está mais aberto.")
        elif movimento.parada.fornecedor_id != fornecedor.pk or not movimento.parada.ativa:
            raise RemarcacaoInvalida("Esse horário não está mais aberto.")


def _travar_pets(movimentos):
    ids = sorted({movimento.agendamento.pet_id for movimento in movimentos})
    list(Pet.objects.select_for_update().filter(pk__in=ids).order_by("pk").values_list("pk", flat=True))


def _conferir_estado(atuais, ids):
    """Com a reserva travada, ninguém mais remarca: o horário lido aqui é o que
    vale. O status ainda pode mudar (uma transição só trava o agendamento), e por
    isso é reconferido em `_mover`, com a linha do agendamento travada."""
    for pk in ids:
        _conferir_remarcavel(atuais[pk])


def _conferir_remarcavel(agendamento):
    if agendamento.status == StatusAgendamento.AGUARDANDO_PAGAMENTO:
        raise RemarcacaoInvalida(
            f"O Pix de {agendamento.pet.nome} ainda não foi confirmado — não há o que remarcar ainda."
        )
    if agendamento.status != StatusAgendamento.AGENDADO:
        raise RemarcacaoInvalida(
            f"O atendimento de {agendamento.pet.nome} está "
            f"{StatusAgendamento(agendamento.status).label.lower()} — não dá para remarcar."
        )
    # T-025 — "Chegou" já foi tocado na fila do dia: o pet está lá.
    if agendamento.chegada_real is not None:
        raise RemarcacaoInvalida(f"{agendamento.pet.nome} já chegou para o atendimento — não dá para remarcar.")
    # Revisor de agenda (T-027): a parada do taxi dog guarda a janela da busca e
    # da volta, e mover só o atendimento deixaria o motorista indo no horário
    # velho (§4.23). Com o pet já numa viagem montada, quem remarca é o pet shop,
    # tirando-o da viagem antes. Pelo lock: a montagem insere a parada com a FK
    # para esta linha (KEY SHARE), que espera o FOR UPDATE de `_mover`.
    # G132 (b): no *"Remarcar sem taxi dog"* a parada da busca que falhou fica como
    # prova, mas não segura nada — o taxi dog foi encerrado antes de mover.
    if agendamento.paradas_taxi_dog.exists() and agendamento.reserva.taxi_dog_encerrado_em is None:
        raise RemarcacaoInvalida(
            f"{agendamento.pet.nome} já está numa viagem do taxi dog. "
            "Para mudar o horário, fale com o pet shop."
        )


def _tardia(origem, movidos):
    """§2.4 — a remarcação é tardia se a menor antecedência entre os pets movidos,
    contra o COMBINADO (§4.17), fica abaixo do limite do cancelamento sem custo.
    Só a origem `CLIENTE` é tardia: o pedido do dono (G61) e a recusa por atraso
    (§7.3) não consomem o limite do tutor."""
    antecedencia = min(antecedencia_minutos(agendamento) for agendamento in movidos)
    return origem == Origem.CLIENTE and antecedencia < parametro("CANCELAMENTO_SEM_CUSTO_HORAS") * 60


def _destinos_fixo(fornecedor, movimentos, atuais):
    destinos = {}
    for movimento in movimentos:
        atual = atuais[movimento.agendamento.pk]
        duracao = atual.fim - atual.inicio  # o snapshot: a duração não é recomposta
        destinos[atual.pk] = _Destino(movimento.inicio, movimento.inicio + duracao, profissional=movimento.profissional)
    return destinos


def _destinos_movel(reserva, fornecedor, movimentos):
    """Trava cada parada nova uma vez, em `(inicio, id)`, e confere a linha
    fresca: ativa, deste pet shop, na região do endereço da reserva (§3.6.10) e
    com vaga para os pets que chegam (D3b) — sem contar os que já estão nela e
    só mudam de lugar dentro da reserva."""
    minutos = fornecedor.duracao_vaga_minutos
    distintas = {movimento.parada.pk: movimento.parada for movimento in movimentos}.values()
    travadas = {}
    for parada in sorted(distintas, key=lambda p: (p.intervalo(minutos)[0], p.pk)):
        travada = ParadaMovel.objects.select_for_update().select_related("regiao").get(pk=parada.pk)
        # `so_quem_ja_esta` (G122 (b), T-024): a parada que saiu não recebe ninguém.
        if travada.fornecedor_id != fornecedor.pk or not travada.ativa:
            raise RemarcacaoInvalida("Esse horário não está mais aberto.")
        if travada.so_quem_ja_esta:
            # Saiu da venda entre a tela e o clique: para quem escolhe, é a
            # vaga que acabou de ser ocupada (§10.6).
            raise HorarioOcupado(MENSAGEM_HORARIO_OCUPADO)
        if reserva.endereco_regiao_id is None or not regiao_esta_em(reserva.endereco_regiao, travada.regiao_id):
            raise RemarcacaoInvalida(
                f"A vaga é em {travada.regiao.nome}, e o endereço desta reserva fica fora de lá."
            )
        travada.fornecedor = fornecedor
        travadas[parada.pk] = travada
    ids = [movimento.agendamento.pk for movimento in movimentos]
    for pk, travada in travadas.items():
        chegando = [m for m in movimentos if m.parada.pk == pk]
        ocupadas = travada.agendamentos.filter(status__in=STATUS_ATIVOS).exclude(pk__in=ids).count()
        if ocupadas + len(chegando) > travada.vagas:
            hora = hora_parede(travada.intervalo(minutos)[0])
            pet = sorted((m.agendamento.pet for m in chegando), key=lambda p: p.pk)[max(travada.vagas - ocupadas, 0)]
            raise HorarioIndisponivel(f"Não há mais vaga às {hora} para {pet.nome}.", pet)
    return {
        movimento.agendamento.pk: _Destino(
            *travadas[movimento.parada.pk].intervalo(minutos), parada=travadas[movimento.parada.pk]
        )
        for movimento in movimentos
    }


def _conferir_regras_do_horario_novo(reserva, fornecedor, atuais, destinos, tardia):
    """G44 — o horário novo é horário que NASCE: antecedência, "uma ida só" e a
    contiguidade, contra os agendamentos ativos da reserva com os movidos no lugar
    novo. Os cancelados ficam de fora: o buraco que eles deixaram está certo
    (`multiplos-pets.md` §3.3), mas não pode ser usado para espalhar os que ficam.
    Na tardia, também o contador e o horizonte (§2.4)."""
    inicios = [destino.inicio for destino in destinos.values()]
    # G105 (d) — com taxi dog a mínima soma o deslocamento, como na criação.
    _conferir_antecedencia(inicios, fornecedor, taxi_dog=reserva.taxi_dog_vale)
    intervalos = [
        (destinos[pk].inicio, destinos[pk].fim, ag.pet) if pk in destinos else (ag.inicio, ag.fim, ag.pet)
        for pk, ag in atuais.items()
        if pk in destinos or ag.status in STATUS_ATIVOS
    ]
    fuso = fuso_parede()
    if len({inicio.astimezone(fuso).date() for inicio, _, _ in intervalos}) > 1:
        raise RemarcacaoInvalida(
            "Uma reserva é uma ida só — os pets continuam no mesmo dia. Para mudar o dia, remarque os pets juntos."
        )
    _conferir_contiguidade(intervalos)
    if not tardia:
        return
    maximo = parametro("REMARCACOES_TARDIAS_POR_RESERVA")
    if remarcacoes_tardias(reserva) >= maximo:
        raise RemarcacaoInvalida(
            f"Esta reserva já usou as {maximo} remarcações em cima da hora. "
            "Ainda dá para cancelar, pela regra de cancelamento."
        )
    limite = limite_da_remarcacao_tardia(reserva)
    if max(inicio.astimezone(fuso).date() for inicio in inicios) > limite:
        raise RemarcacaoInvalida(f"Em cima da hora, dá para remarcar até {limite:%d/%m}.")


def _conferir_pet_livre(agendamento, inicio, fim):
    """§10.9 — a mesma regra de `criar_reserva`, sem contar o próprio agendamento
    que está sendo movido."""
    existente = (
        Agendamento.objects.filter(
            pet_id=agendamento.pet_id, status__in=STATUS_ATIVOS, inicio__lt=fim, fim__gt=inicio
        )
        .exclude(pk=agendamento.pk)
        .order_by("inicio", "id")
        .first()
    )
    if existente is not None:
        raise PetJaAgendadoNaRemarcacao(
            f"{agendamento.pet.nome} já tem um agendamento às {hora_parede(existente.inicio)} nesse dia. "
            "Confira em Meus agendamentos.",
            existente,
            inicio,
        )


def _confirmar_profissionais(fornecedor, destinos, ids):
    """Como o `_agendar_fixo` da criação (T-060): o profissional do plano,
    travado e reconferido pelo MESMO cálculo da grade — sem contar os agendamentos
    que estão sendo movidos, que liberam o lugar velho."""
    fuso = fuso_parede()
    ordem = sorted(destinos.items(), key=lambda par: (par[1].inicio, par[1].profissional.pk, par[0]))
    # Cada conta abaixo ignora TODOS os movidos: dois pets desta remarcação no
    # mesmo profissional, em horários que se cruzam, passariam um a um. O pedido
    # que colide consigo mesmo é recusado aqui, com o nome do problema — a trava
    # adiada diria "acabou de ser ocupado", o que não é verdade.
    escolhidos = {}  # profissional_id → intervalos que esta remarcação já pôs nele
    for pk, destino in ordem:
        if any(
            i < destino.fim and f > destino.inicio for i, f in escolhidos.get(destino.profissional.pk, [])
        ):
            raise RemarcacaoInvalida(
                f"{destino.profissional.nome} não atende dois pets ao mesmo tempo — escolha horários em sequência."
            )
        escolhidos.setdefault(destino.profissional.pk, []).append((destino.inicio, destino.fim))
        travado = (
            Profissional.objects.select_for_update()
            .filter(pk=destino.profissional.pk, fornecedor_id=fornecedor.pk)
            .first()
        )
        if travado is None:
            raise HorarioOcupado(MENSAGEM_HORARIO_OCUPADO)
        duracao = int((destino.fim - destino.inicio) / datetime.timedelta(minutes=1))
        livres = horarios_livres_fixo(fornecedor, destino.inicio.astimezone(fuso).date(), duracao, ignorar=ids)
        if not any(h.inicio == destino.inicio and travado in h.profissionais for h in livres):
            raise HorarioOcupado(MENSAGEM_HORARIO_OCUPADO)
        destino.profissional = travado


def _escolher_vans(fornecedor, destinos, atuais, ids):
    """A van de cada pet, em `(inicio, id)`: a dele se estiver livre na vaga nova,
    depois a do pet anterior desta remarcação (F, §10.9), depois a ordem de
    cadastro. Cada candidata é travada e conferida com o lock na mão."""
    van_anterior = None
    escolhidas = {}  # van_id → intervalos que esta remarcação já pôs nela
    for pk, destino in sorted(destinos.items(), key=lambda par: (par[1].inicio, par[0])):
        parada = destino.parada
        vaga = next(
            (
                v
                for v in vagas_livres_movel(fornecedor, parada.regiao_id, parada.data, ignorar=ids)
                if v.parada.pk == parada.pk
            ),
            None,
        )
        candidatas = [] if vaga is None else list(vaga.vans_livres)
        for preferida in (van_anterior, atuais[pk].van):
            if preferida is not None and preferida in candidatas:
                candidatas.remove(preferida)
                candidatas.insert(0, preferida)
        for van in candidatas:
            travada = Van.objects.select_for_update().get(pk=van.pk)
            if not travada.ativa:
                continue
            ocupada = (
                Agendamento.objects.filter(
                    van_id=travada.pk, status__in=STATUS_ATIVOS, inicio__lt=destino.fim, fim__gt=destino.inicio
                )
                .exclude(pk__in=ids)
                .exists()
            )
            cruza = any(i < destino.fim and f > destino.inicio for i, f in escolhidas.get(travada.pk, []))
            if not ocupada and not cruza:
                destino.van = travada
                escolhidas.setdefault(travada.pk, []).append((destino.inicio, destino.fim))
                van_anterior = travada
                break
        else:
            pet = atuais[pk].pet
            raise HorarioIndisponivel(
                f"Não há mais horário às {hora_parede(destino.inicio)} para {pet.nome}.", pet
            )


def _mover(atuais, destinos, *, tardia, ator_user, ator_tipo, origem):
    """Os UPDATEs, em `(inicio, id)` da linha velha, com a trava de sobreposição
    adiada e conferida AQUI no fim (o §10.6 vira mensagem, não 500 no commit):
    trocar o Thor e a Mel de lugar passa por um estado intermediário sobreposto.

    Sem `constraints_imediatas()` da criação, de propósito: lá a FK adiada pegaria
    KEY SHARE no `Fornecedor` só no COMMIT, fora da cadeia. Aqui os UPDATEs
    apontam para `Van`/`Profissional`/`ParadaMovel` que esta transação já travou,
    e o INSERT do evento para o `User` — que ninguém trava com FOR UPDATE na agenda.

    ⚠️ Risco registrado (revisor de agenda): os agendamentos são travados DEPOIS
    de todos os recursos, e o `remanejar_em_lote` trava intercalado (recurso,
    agendamento, recurso, agendamento). Os dois cruzando os mesmos pets podem dar
    deadlock — vira a mensagem do §10.6 pelo `traduzindo_concorrencia`."""
    remarcacao = str(uuid.uuid4())
    with connection.cursor() as cursor:
        cursor.execute(f"SET CONSTRAINTS {CONSTRAINTS_DE_RECURSO} DEFERRED")
    movidos = []
    for pk in sorted(destinos, key=lambda pk: (atuais[pk].inicio, pk)):
        destino = destinos[pk]
        linha = Agendamento.objects.select_for_update(of=("self",)).select_related("pet").get(pk=pk)
        _conferir_remarcavel(linha)  # a linha travada: uma transição pode ter entrado
        de = _horario(linha)
        antecedencia = antecedencia_minutos(linha)  # §3.7.5 — antes de mudar o `inicio`
        original = _inicio_original(linha)
        linha.inicio, linha.fim = destino.inicio, destino.fim
        if destino.profissional is not None:
            linha.profissional = destino.profissional
        else:
            linha.van, linha.parada_movel = destino.van, destino.parada
        # O previsto e o "+15" eram do horário velho: a fila do dia novo recalcula.
        linha.inicio_previsto = linha.fim_previsto = None
        linha.atraso_trajeto_minutos = 0
        # §3.7.6 — só o horário e o recurso; o snapshot não está aqui.
        linha.save(
            update_fields=[
                "inicio",
                "fim",
                "profissional",
                "van",
                "parada_movel",
                "inicio_previsto",
                "fim_previsto",
                "atraso_trajeto_minutos",
                "atualizado_em",
            ]
        )
        registrar_evento(
            linha,
            TipoEvento.REAGENDADO,
            ator_user=ator_user,
            ator_tipo=ator_tipo,
            origem=origem,
            dados={
                "de": de,
                "para": _horario(linha),
                "remarcacao": remarcacao,
                "tardia": tardia,
                # §3.7.5 — a deste pet, contra o combinado velho (§4.17).
                "antecedencia_minutos": antecedencia,
                "inicio_original": original.isoformat(),
            },
        )
        movidos.append(linha)
    with connection.cursor() as cursor:
        cursor.execute(f"SET CONSTRAINTS {CONSTRAINTS_DE_RECURSO} IMMEDIATE")
    return sorted(movidos, key=lambda ag: (ag.inicio, ag.pk))


def _horario(agendamento):
    return {
        "inicio": agendamento.inicio.isoformat(),
        "fim": agendamento.fim.isoformat(),
        "profissional": agendamento.profissional_id,
        "van": agendamento.van_id,
        "parada_movel": agendamento.parada_movel_id,
    }
