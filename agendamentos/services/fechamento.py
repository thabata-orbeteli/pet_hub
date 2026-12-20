"""Fechar o dia com clientes — T-035 (`cancelamentos.md` §5.1–§5.3 · `docs/arch/telas.md`
§17.11.17 · `notificacoes.md` §10 · mock `painel-fechar-relatorio-confiabilidade.html`
Qa–Qc, Q2a–Q2c · modelo em `agendamentos/models/fechamento.py`).

O dono fecha um dia (ou um período dele) de uma unidade e cancela de uma vez os clientes
que estavam ali. Cada pet vai a `CANCELADO` pelo `transicionar`, com ator e origem
`FORNECEDOR` e o motivo da lista fechada C7 — é o que a confiabilidade conta (§8, §9).

**A reserva é a unidade** (o Pix é um só): é atingida quando um pet dela cai no período,
e então TODOS os pets dela que ainda vão são cancelados. A reserva com algum pet que já
chegou, começou ou está numa viagem do taxi dog com história **fica inteira** fora do
fechamento — a tela diz — e o dono resolve com o cliente: cancelar só parte dela
dividiria o Pix (decisão registrada no PR; G no `architecture.md` §7).

**O dinheiro no MVP** (`architecture.md` §6): quem já pagou escolhe outro horário
**levando o Pix** — uma reserva nova, já confirmada, sem Pix novo — até `remarcar_ate`,
ou o pet shop devolve o valor inteiro pelo Pix em até 24 horas; quem aguardava o Pix é
cancelado sem nada a devolver (decisão da Thábata, 13/12/2026).

**O período fecha na mesma transação** que cancela: no Pet Shop, `Bloqueio` nos pedaços
livres (da loja onde ninguém ficou; do profissional onde só um colega ficou); no Pet
Móvel, as paradas do período que ficaram sem cliente fecham, e a que ficou com cliente
sai da venda (`so_quem_ja_esta`, G122 (b)).

**A tela é o que se aplica** (§4.18): o POST leva os pets e o total a devolver que a
tela mostrou; relido sob a trava, se mudou, nada acontece (*"A lista mudou."*).

Ordem de lock (§10.9): Pet → Reserva → Fornecedor → ParadaMovel / Profissional →
Agendamento, cada um em ordem de id (o agendamento em `(inicio, id)`). O `Fornecedor`
entra antes das paradas porque fechar uma parada é mexer no teto (D3), e a criação de
reserva o segura em KEY SHARE antes de travar parada e profissional — a mesma ordem.

Sem HTTP (§4.1).
"""

import dataclasses
import datetime

from django.db import transaction
from django.db.models import Q

from agendamentos.models import (
    STATUS_ATIVOS,
    Agendamento,
    AgendamentoEvento,
    AtorTipo,
    Bloqueio,
    FechamentoAgenda,
    ItemAgendamento,
    MotivoCancelamento,
    Origem,
    ParadaMovel,
    ParadaTaxiDog,
    Reserva,
    ReservaFechada,
    StatusAgendamento,
    TipoEvento,
    ViagemTaxiDog,
)
from agendamentos.services.cancelamento import valor_que_volta
from agendamentos.services.disponibilidade import salvar_bloqueio
from agendamentos.services.eventos import TransicaoInvalida, registrar_evento, transicionar
from agendamentos.services.parada_movel import editar_parada
from agendamentos.services.pedido_remarcacao import horarios_livres
from agendamentos.services.pix_do_fornecedor import SoODono
from agendamentos.services.remarcacao import (
    RemarcacaoInvalida,
    _conferir_pet_livre,
    _conferir_regras_do_horario_novo,
    _confirmar_profissionais,
    _destinos_fixo,
    _destinos_movel,
    _escolher_vans,
)
from agendamentos.services.reserva import (
    HorarioIndisponivel,
    HorarioOcupado,
    constraints_imediatas,
    traduzindo_concorrencia,
)
from agendamentos.services.vagas_e_horarios import MOTIVO_MAX, _agora_na_grade, _livres, _so_para_quem_ja_esta
from contas.models import Membro
from fornecedores.models import Fornecedor, Profissional
from nucleo.tempo import agora, fuso_parede, hoje_parede, instante_local
from pets.models import Pet

MENSAGEM_MUDOU = "A lista mudou desde que você abriu a tela. Confira de novo antes de cancelar."
MENSAGEM_PASSOU = "Esse horário já passou."
MENSAGEM_DIA_PASSADO = "Esse dia já passou."
MENSAGEM_PERIODO = "Escolha um período dentro do dia: o fim depois do início."
MENSAGEM_SEM_CLIENTE = "Nenhum cliente agendado nesse período."
MENSAGEM_ESCOLHA_O_MOTIVO = "Escolha o motivo."
MENSAGEM_OUTRO_SEM_TEXTO = "Escolhendo 'Outro', descreva o motivo."
MENSAGEM_OCUPADO = "Esse horário acabou de ser ocupado. Escolha outro."
MENSAGEM_PRAZO_PASSOU = "O prazo para escolher outro horário acabou. O pet shop devolve o valor pelo Pix."
MENSAGEM_JA_REMARCOU = "Você já escolheu outro horário para esta reserva."
MENSAGEM_JA_PEDIU_DEVOLUCAO = "Você pediu a devolução. O pet shop devolve o valor pelo Pix."
MENSAGEM_AINDA_PODE_REMARCAR = "O cliente ainda pode escolher outro horário. A devolução fica para depois do prazo dele."
MENSAGEM_NADA_A_DEVOLVER = "Não há valor a devolver nesta reserva."


class FechamentoInvalido(Exception):
    """Recusa com mensagem para a tela, como está (§10.6)."""


# ─── Quem é atingido (só lê) ───


@dataclasses.dataclass(frozen=True, slots=True)
class ReservaAtingida:
    reserva: Reserva
    agendamentos: tuple  # os pets cancelados, em (inicio, id)
    pago: bool
    valor_centavos: int  # o que volta (`valor_que_volta`: o Pix sem o taxi dog encerrado) antes de cancelar

    @property
    def inicio(self):
        return self.agendamentos[0].inicio

    @property
    def pets(self):
        return [a.pet for a in self.agendamentos]


@dataclasses.dataclass(frozen=True, slots=True)
class Atingidos:
    fornecedor: Fornecedor
    dia: datetime.date
    inicio: datetime.datetime  # já de agora em diante (`_agora_na_grade`)
    fim: datetime.datetime
    dia_todo: bool
    reservas: tuple  # `ReservaAtingida`, em ordem de início
    ficam: tuple  # `Agendamento` no período cuja reserva fica (já chegou, começou, está na rua)

    @property
    def pagas(self):
        return [r for r in self.reservas if r.pago]

    @property
    def sem_pix(self):
        return [r for r in self.reservas if not r.pago]

    @property
    def pets(self):
        return sum(len(r.agendamentos) for r in self.reservas)

    @property
    def clientes(self):
        """Tutores distintos — quem recebe a mensagem é a pessoa, uma vez por reserva."""
        return len({r.reserva.cliente_id for r in self.reservas})

    @property
    def devolver_centavos(self):
        return sum(r.valor_centavos for r in self.pagas)

    @property
    def uuids(self):
        """Os pets que a tela mostrou — o que o POST devolve para conferir."""
        return sorted(str(a.uuid) for r in self.reservas for a in r.agendamentos)


def periodo(dia, de=None, ate=None):
    """`(inicio, fim, dia_todo)` em UTC: o dia inteiro, ou das `de` às `ate` (hora de
    parede, `datetime.time`), sempre de agora em diante."""
    if dia < hoje_parede():
        raise FechamentoInvalido(MENSAGEM_DIA_PASSADO)
    dia_todo = de is None and ate is None
    comeco = instante_local(dia, de or datetime.time(0))
    fim = instante_local(dia + datetime.timedelta(days=1), datetime.time(0)) if ate is None else instante_local(dia, ate)
    if fim <= comeco:
        raise FechamentoInvalido(MENSAGEM_PERIODO)
    comeco = max(comeco, _agora_na_grade())
    if fim <= comeco:
        raise FechamentoInvalido(MENSAGEM_PASSOU)
    return comeco, fim, dia_todo


# O pet que já teve desfecho: o Pix da reserva já pagou (ou reteve) por ele — devolver
# "o valor inteiro" devolveria o banho feito ou a retenção (`cancelamentos.md` §3).
_JA_TEVE_DESFECHO = frozenset({StatusAgendamento.CONCLUIDO, StatusAgendamento.NAO_COMPARECEU})


def _fica(agendamento):
    """O pet que já está com o pet shop — chegou, começou ou está na rua."""
    if agendamento.status == StatusAgendamento.EM_ANDAMENTO:
        return True
    if agendamento.status == StatusAgendamento.AGENDADO and agendamento.chegada_real is not None:
        return True
    # A parada do taxi dog com chegada ou ligação registrada é prova (G63) e não sai.
    # Com o taxi dog encerrado ("Remarcar sem taxi dog", G132 (b)) a única parada com
    # história é a da busca que falhou — o pet não está com ninguém.
    if agendamento.reserva.taxi_dog_encerrado_em is not None:
        return False
    return any(p.chegada_real is not None or p.tentativas_contato.all() for p in agendamento.paradas_taxi_dog.all())


def atingidos(fornecedor, dia, de=None, ate=None):
    """Só lê. As reservas da unidade com pet ativo no período (sobreposição `[)`)."""
    inicio, fim, dia_todo = periodo(dia, de, ate)
    return _atingidos(fornecedor, dia, inicio, fim, dia_todo)


def _no_periodo(fornecedor, inicio, fim):
    """Os ids das reservas da unidade com algum pet ativo que cruza `[inicio, fim)`."""
    return set(
        Agendamento.objects.filter(
            reserva__fornecedor=fornecedor, status__in=STATUS_ATIVOS, inicio__lt=fim, fim__gt=inicio
        ).values_list("reserva_id", flat=True)
    )


def _atingidos(fornecedor, dia, inicio, fim, dia_todo, reserva_ids=None):
    if reserva_ids is None:
        reserva_ids = _no_periodo(fornecedor, inicio, fim)
    agendamentos = list(
        Agendamento.objects.filter(reserva_id__in=reserva_ids)
        .select_related("pet", "profissional", "van", "reserva__cliente__user", "reserva__fornecedor")
        .prefetch_related("paradas_taxi_dog__tentativas_contato")
        .order_by("inicio", "id")
    )
    por_reserva = {}
    for agendamento in agendamentos:
        por_reserva.setdefault(agendamento.reserva_id, []).append(agendamento)
    reservas, ficam = [], []
    for todos in por_reserva.values():
        vivos = [a for a in todos if a.status in STATUS_ATIVOS]
        if not vivos:
            continue  # saiu da agenda entre a leitura dos ids e esta
        # A reserva é a unidade (o Pix é um só): com um pet que já está com o pet shop
        # ou que já teve desfecho, ela fica inteira e o dono resolve com o cliente.
        if any(_fica(a) for a in vivos) or any(a.status in _JA_TEVE_DESFECHO for a in todos):
            ficam += [a for a in vivos if a.inicio < fim and a.fim > inicio]
            continue
        reserva = vivos[0].reserva
        pago = any(a.status == StatusAgendamento.AGENDADO for a in vivos)
        reservas.append(
            ReservaAtingida(
                reserva=reserva,
                agendamentos=tuple(vivos),
                pago=pago,
                valor_centavos=valor_que_volta(reserva, todos) if pago else 0,
            )
        )
    reservas.sort(key=lambda r: (r.inicio, r.reserva.pk))
    ficam.sort(key=lambda a: (a.inicio, a.pk))
    return Atingidos(fornecedor, dia, inicio, fim, dia_todo, tuple(reservas), tuple(ficam))


def conferir_motivo(motivo, motivo_texto):
    """C7 (`cancelamentos.md` §5.2): a lista fechada; `OUTRO` exige texto."""
    if motivo not in MotivoCancelamento.values:
        raise FechamentoInvalido(MENSAGEM_ESCOLHA_O_MOTIVO)
    texto = (motivo_texto or "").strip()
    if motivo == MotivoCancelamento.OUTRO and not texto:
        raise FechamentoInvalido(MENSAGEM_OUTRO_SEM_TEXTO)
    if len(texto) > MOTIVO_MAX:
        raise FechamentoInvalido(f"O motivo tem no máximo {MOTIVO_MAX} letras.")
    return texto if motivo == MotivoCancelamento.OUTRO else ""


def _dono(membro, fornecedor):
    """Só o DONO fecha o dia e registra devolução (§16.2), e só da unidade dele (§16.1)."""
    if membro is None or membro.papel != Membro.Papel.DONO:
        raise SoODono
    if not Fornecedor.objects.para(membro).filter(pk=fornecedor.pk).exists():
        raise Fornecedor.DoesNotExist


def fechamento_do_dono(membro, fechamento_uuid):
    """A página do fechamento: o valor de cada reserva é do DONO (§16.2) — o OPERADOR
    leva `SoODono` aqui, no serviço, e não só na view. De outra empresa: `None` (§16.1)."""
    if membro is None or membro.papel != Membro.Papel.DONO:
        raise SoODono
    return (
        FechamentoAgenda.objects.para(membro)
        .select_related("fornecedor", "feito_por")
        .filter(uuid=fechamento_uuid)
        .first()
    )


# ─── Fechar ───


def fechar_o_dia(membro, fornecedor, dia, *, de=None, ate=None, motivo, motivo_texto="", vistos, devolver_visto):
    """*"Cancelar e avisar"*. `vistos`: os uuids dos pets que a tela mostrou;
    `devolver_visto`: o *"devolver R$ X"* dela. Devolve o `FechamentoAgenda`."""
    _dono(membro, fornecedor)
    texto = conferir_motivo(motivo, motivo_texto)
    inicio, fim, dia_todo = periodo(dia, de, ate)
    reserva_ids = _no_periodo(fornecedor, inicio, fim)
    if not reserva_ids:
        raise FechamentoInvalido(MENSAGEM_SEM_CLIENTE)
    try:
        with traduzindo_concorrencia(), transaction.atomic():
            _travar_cadeia(fornecedor, inicio, fim, reserva_ids)
            # Relido sob a trava, com o mesmo período: a reserva que entrou no meio
            # também conta, e a lista tem de ser a da tela (§4.18).
            aplicados = _atingidos(fornecedor, dia, inicio, fim, dia_todo, _no_periodo(fornecedor, inicio, fim))
            if (
                not aplicados.reservas
                or aplicados.uuids != sorted(str(v) for v in vistos)
                or aplicados.devolver_centavos != devolver_visto
            ):
                raise FechamentoInvalido(MENSAGEM_MUDOU if aplicados.reservas else MENSAGEM_SEM_CLIENTE)
            fechamento = FechamentoAgenda(
                fornecedor=fornecedor,
                inicio=inicio,
                fim=fim,
                dia_todo=dia_todo,
                motivo=motivo,
                motivo_texto=texto,
                feito_por=membro.user,
            )
            fechamento.save()
            for atingida in aplicados.reservas:
                ReservaFechada.objects.create(
                    fechamento=fechamento,
                    reserva=atingida.reserva,
                    pago=atingida.pago,
                    valor_centavos=atingida.valor_centavos,
                    desfecho=ReservaFechada.Desfecho.AGUARDANDO if atingida.pago else ReservaFechada.Desfecho.SEM_PIX,
                )
                for agendamento in atingida.agendamentos:  # já em (inicio, id)
                    transicionar(
                        agendamento,
                        StatusAgendamento.CANCELADO,
                        ator_user=membro.user,
                        ator_tipo=AtorTipo.FORNECEDOR,
                        origem=Origem.FORNECEDOR,
                        motivo=motivo,
                        motivo_texto=texto or None,
                        dados={"fechamento": str(fechamento.uuid)},
                    )
            fechamento.fechar_ao_sair = _fechar_o_periodo(fornecedor, inicio, fim, motivo, texto)
            fechamento.save(update_fields=["fechar_ao_sair", "atualizado_em"])
    except TransicaoInvalida as erro:
        raise FechamentoInvalido(MENSAGEM_MUDOU) from erro
    except HorarioOcupado as erro:  # o deadlock traduzido (§10.6)
        raise FechamentoInvalido(MENSAGEM_MUDOU) from erro
    _depois_do_fechamento(fornecedor, [a for r in aplicados.reservas for a in r.agendamentos])
    return fechamento


def _travar_cadeia(fornecedor, inicio, fim, reserva_ids):
    pets = sorted(set(Agendamento.objects.filter(reserva_id__in=reserva_ids).values_list("pet_id", flat=True)))
    list(Pet.objects.select_for_update().filter(pk__in=pets).order_by("pk").values_list("pk", flat=True))
    list(Reserva.objects.select_for_update(of=("self",)).filter(pk__in=reserva_ids).order_by("pk").values_list("pk", flat=True))
    Fornecedor.objects.select_for_update().get(pk=fornecedor.pk)
    if fornecedor.tipo == Fornecedor.Tipo.MOVEL:
        list(ParadaMovel.objects.select_for_update().filter(pk__in=[p.pk for p in _paradas_do_periodo(fornecedor, inicio, fim)]).order_by("pk").values_list("pk", flat=True))
    else:
        list(
            Profissional.objects.select_for_update()
            .filter(fornecedor=fornecedor, atende=True, ativo=True)
            .order_by("id")
            .values_list("pk", flat=True)
        )
    # Viagem → paradas ANTES do agendamento: "a parada com história segura a reserva" é
    # decidida sob a trava que o "Cheguei" do motorista também pega (`_tocar`: viagem →
    # paradas, e só KEY SHARE no agendamento no COMMIT). Depois do agendamento, as duas
    # cadeias fechariam um ciclo (§10.9, T-035).
    paradas = ParadaTaxiDog.objects.filter(agendamento__reserva_id__in=reserva_ids)
    viagens = sorted(set(paradas.values_list("viagem_id", flat=True)))
    list(ViagemTaxiDog.objects.select_for_update().filter(pk__in=viagens).order_by("pk").values_list("pk", flat=True))
    list(paradas.select_for_update(of=("self",)).order_by("pk").values_list("pk", flat=True))
    list(
        Agendamento.objects.select_for_update(of=("self",))
        .filter(reserva_id__in=reserva_ids)
        .order_by("inicio", "id")
        .values_list("pk", flat=True)
    )


def _paradas_do_periodo(fornecedor, inicio, fim):
    fuso = fuso_parede()
    minutos = fornecedor.duracao_vaga_minutos or 0
    datas = {inicio.astimezone(fuso).date(), (fim - datetime.timedelta(microseconds=1)).astimezone(fuso).date()}
    paradas = ParadaMovel.objects.filter(fornecedor=fornecedor, ativa=True, data__in=datas).order_by("pk")
    return [p for p in paradas if p.intervalo(minutos)[0] < fim and p.intervalo(minutos)[1] > inicio]


def _motivo_do_bloqueio(motivo, texto):
    return (texto or MotivoCancelamento(motivo).label)[:MOTIVO_MAX]


def _fechar_o_periodo(fornecedor, inicio, fim, motivo, texto):
    """Dentro da transação do fechamento: o período deixa de ser vendido. Devolve o
    `fechar_ao_sair` do Pet Shop: os pedaços em que ficou cliente, que fecham quando
    ele sai (no Pet Móvel a parada `so_quem_ja_esta` já faz esse papel)."""
    if fornecedor.tipo == Fornecedor.Tipo.MOVEL:
        for parada in _paradas_do_periodo(fornecedor, inicio, fim):
            reservados = parada.agendamentos.filter(status__in=STATUS_ATIVOS).count()
            if reservados:
                # Ficou cliente que já está com o pet shop: a parada sai da venda e
                # fecha sozinha quando ele sai (G122 (b)).
                if not parada.so_quem_ja_esta:
                    _so_para_quem_ja_esta(parada, reservados, soltar_da_linha=False)
            else:
                editar_parada(parada, ativa=False)
        return []
    motivo_do_bloqueio = _motivo_do_bloqueio(motivo, texto)
    ocupados = list(
        Agendamento.objects.filter(
            profissional__fornecedor=fornecedor, status__in=STATUS_ATIVOS, inicio__lt=fim, fim__gt=inicio
        ).values_list("profissional_id", "inicio", "fim")
    )
    da_loja = _livres(inicio, fim, [(i, f) for _, i, f in ocupados])
    for i, f in da_loja:
        if not Bloqueio.objects.filter(fornecedor=fornecedor, profissional__isnull=True, inicio__lte=i, fim__gte=f).exists():
            salvar_bloqueio(Bloqueio(fornecedor=fornecedor, inicio=i, fim=f, motivo=motivo_do_bloqueio))
    # Onde ficou cliente com um profissional, os colegas dele também param.
    profissionais = Profissional.objects.filter(fornecedor=fornecedor, atende=True, ativo=True).order_by("id")
    for profissional in profissionais:
        dele = [(i, f) for p, i, f in ocupados if p == profissional.pk]
        for i, f in _menos(_livres(inicio, fim, dele), da_loja):
            salvar_bloqueio(
                Bloqueio(fornecedor=fornecedor, profissional=profissional, inicio=i, fim=f, motivo=motivo_do_bloqueio)
            )
    return [
        {"profissional": p, "inicio": max(i, inicio).isoformat(), "fim": min(f, fim).isoformat()}
        for p, i, f in sorted(ocupados, key=lambda o: (o[1], o[0]))
    ]


def _menos(pedacos, tirar):
    """Os pedaços que `tirar` não cobre — intervalos `[)` em UTC."""
    resultado = []
    for inicio, fim in pedacos:
        cursor = inicio
        for t_inicio, t_fim in sorted(tirar):
            if t_fim <= cursor or t_inicio >= fim:
                continue
            if t_inicio > cursor:
                resultado.append((cursor, t_inicio))
            cursor = max(cursor, t_fim)
        if cursor < fim:
            resultado.append((cursor, fim))
    return resultado


def _depois_do_fechamento(fornecedor, cancelados):
    """Depois do commit, cada passo na sua transação e sem desfazer o fechamento
    (§4.23, como `cancelamento._depois_do_cancelamento`): os pets saem das viagens do
    taxi dog ainda sem história, e a viagem que ficou vazia é desfeita (Q2: *"as
    viagens do dia são desfeitas junto"*) — `taxi_dog.tirar_das_viagens`, a mesma rede
    do pet que faleceu."""
    from agendamentos.services.cancelamento import _depois_do_cancelamento
    from agendamentos.services.taxi_dog import tirar_das_viagens

    tirar_das_viagens(cancelados, depois_de="do fechamento")
    _depois_do_cancelamento(fornecedor)


# ─── Depois: o que ficou para resolver em cada reserva ───


def ainda_pode_remarcar(reserva_fechada, momento=None):
    return (
        reserva_fechada.desfecho == ReservaFechada.Desfecho.AGUARDANDO
        and (momento or agora()) < reserva_fechada.fechamento.remarcar_ate
    )


def a_devolver(reserva_fechada, momento=None):
    """Pago, não remarcou, sem devolução registrada — e o tutor recusou ou o prazo
    de remarcar passou. Lido do relógio, sem worker (§4.2)."""
    if not reserva_fechada.pago or reserva_fechada.devolvido_em is not None:
        return False
    if reserva_fechada.desfecho == ReservaFechada.Desfecho.DEVOLUCAO_PEDIDA:
        return True
    return reserva_fechada.desfecho == ReservaFechada.Desfecho.AGUARDANDO and not ainda_pode_remarcar(
        reserva_fechada, momento
    )


def devolver_ate(reserva_fechada):
    """Até quando o pet shop devolve: as horas congeladas no fechamento, contadas da
    recusa ou do fim do prazo de remarcar (§4.17)."""
    desde = (
        reserva_fechada.decidido_em
        if reserva_fechada.desfecho == ReservaFechada.Desfecho.DEVOLUCAO_PEDIDA
        else reserva_fechada.fechamento.remarcar_ate
    )
    return desde + datetime.timedelta(hours=reserva_fechada.fechamento.devolucao_horas)


@dataclasses.dataclass(frozen=True, slots=True)
class Devolucao:
    """Uma linha do cartão *"Devolver pelo Pix"*: quem, quanto e até quando."""

    rf: ReservaFechada
    tutor: str
    telefone: str
    pets: list
    devolver_ate: datetime.datetime


def devolucao(reserva_fechada, pets=None):
    usuario = reserva_fechada.reserva.cliente.user
    return Devolucao(
        rf=reserva_fechada,
        tutor=usuario.primeiro_nome_de_exibicao(),
        telefone=reserva_fechada.reserva.cliente.telefone,
        pets=[a.pet for a in _moldes(reserva_fechada)] if pets is None else pets,
        devolver_ate=devolver_ate(reserva_fechada),
    )


def devolucoes(reservas_fechadas):
    """`devolucao` de várias, com os pets numa consulta só — o cartão da agenda
    recarrega a cada 60 s, e uma consulta por reserva pesaria (N+1)."""
    reservas_fechadas = list(reservas_fechadas)
    if not reservas_fechadas:
        return []
    dono_da_chave = {(rf.reserva_id, str(rf.fechamento.uuid)): rf.pk for rf in reservas_fechadas}
    pets = {rf.pk: [] for rf in reservas_fechadas}
    eventos = (
        AgendamentoEvento.objects.filter(
            agendamento__reserva_id__in=[rf.reserva_id for rf in reservas_fechadas],
            tipo=TipoEvento.TRANSICAO,
            para_status=StatusAgendamento.CANCELADO,
            dados__has_key="fechamento",
        )
        .select_related("agendamento__pet")
        .order_by("agendamento__inicio", "agendamento_id")
    )
    for evento in eventos:
        chave = dono_da_chave.get((evento.agendamento.reserva_id, evento.dados["fechamento"]))
        if chave is not None:
            pets[chave].append(evento.agendamento.pet)
    return [devolucao(rf, pets[rf.pk]) for rf in reservas_fechadas]


def devolucoes_pendentes(membro, fornecedor=None):
    """O cartão *"Devolver pelo Pix"* da agenda: o que o dono ainda tem a devolver,
    o prazo mais perto primeiro. Só o dono vê dinheiro (§16.2) — para o `OPERADOR`,
    a lista é vazia e o cartão não existe."""
    if membro is None or membro.papel != Membro.Papel.DONO:
        return []
    momento = agora()
    consulta = (
        ReservaFechada.objects.para(membro)
        .filter(pago=True, devolvido_em__isnull=True)
        .filter(
            Q(desfecho=ReservaFechada.Desfecho.DEVOLUCAO_PEDIDA)
            | Q(desfecho=ReservaFechada.Desfecho.AGUARDANDO, fechamento__remarcar_ate__lte=momento)
        )
        .select_related("fechamento__fornecedor", "reserva__cliente__user")
    )
    if fornecedor is not None:
        consulta = consulta.filter(fechamento__fornecedor=fornecedor)
    return sorted(devolucoes(consulta), key=lambda d: (d.devolver_ate, d.rf.pk))


def registrar_devolucao(membro, reserva_fechada_uuid, valor_centavos):
    """*"Devolvi o Pix"* da reserva fechada — sem desfazer, como o *"Recebi o Pix"*
    (§3.7.3). Desde a T-073 grava o valor digitado (`DevolucaoPix`, de R$ 0,01 até o
    que resta do Pix): é o mesmo *"Devolvi o Pix"* do cartão da agenda
    (`devolucao_pix.registrar`), com as recusas do fechamento antes."""
    from agendamentos.services import devolucao_pix

    if membro is None or membro.papel != Membro.Papel.DONO:
        raise SoODono
    travada = ReservaFechada.objects.para(membro).select_related("fechamento").get(uuid=reserva_fechada_uuid)
    if travada.devolvido_em is not None:
        return travada  # o segundo toque não muda nada
    if not travada.pago or travada.desfecho == ReservaFechada.Desfecho.REMARCOU:
        raise FechamentoInvalido(MENSAGEM_NADA_A_DEVOLVER)
    if ainda_pode_remarcar(travada):
        raise FechamentoInvalido(MENSAGEM_AINDA_PODE_REMARCAR)
    try:
        devolucao_pix.registrar(membro, devolucao_pix.MotivoDevolucao.FECHAMENTO, travada.uuid, valor_centavos)
    except devolucao_pix.DevolucaoInvalida as recusa:
        raise FechamentoInvalido(str(recusa)) from None
    travada.refresh_from_db()
    return travada


# ─── O tutor: outro horário levando o Pix, ou a devolução ───


def reserva_fechada_do_tutor(cliente, reserva_uuid):
    """A `ReservaFechada` paga da reserva do tutor — `None` para reserva de outro tutor,
    que não foi fechada ou que não tinha pago (§16.1: a mesma resposta)."""
    return (
        ReservaFechada.objects.select_related("fechamento__fornecedor", "reserva__fornecedor", "reserva_nova")
        .filter(reserva__uuid=reserva_uuid, reserva__cliente=cliente, pago=True)
        .first()
    )


def _moldes(reserva_fechada):
    """Os pets que o fechamento cancelou — o molde da reserva nova (mesmos pets,
    mesmo arranjo, mesmo serviço e valor)."""
    ids = AgendamentoEvento.objects.filter(
        agendamento__reserva_id=reserva_fechada.reserva_id,
        tipo=TipoEvento.TRANSICAO,
        para_status=StatusAgendamento.CANCELADO,
        dados__fechamento=str(reserva_fechada.fechamento.uuid),
    ).values_list("agendamento_id", flat=True)
    return list(
        Agendamento.objects.filter(pk__in=ids).select_related("pet", "van", "profissional").order_by("inicio", "id")
    )


def horarios_para_remarcar(reserva_fechada, *, pet_livre=True):
    """`[(inicio, movimentos)]`: os horários livres do mesmo pet shop para os mesmos
    pets, juntos e com o mesmo arranjo (`pedido_remarcacao.horarios_livres`). A lista
    não oferece o horário em que um dos pets já tem outro agendamento; o toque pede
    `pet_livre=False`, e quem recusa, dizendo por quê, é o `_conferir_pet_livre`."""
    if not ainda_pode_remarcar(reserva_fechada):
        return []
    return horarios_livres(reserva_fechada.reserva, agendamentos=_moldes(reserva_fechada), pet_livre=pet_livre)


def _conferir_decisao(travada, momento):
    if travada.desfecho == ReservaFechada.Desfecho.REMARCOU:
        raise FechamentoInvalido(MENSAGEM_JA_REMARCOU)
    if travada.desfecho == ReservaFechada.Desfecho.DEVOLUCAO_PEDIDA:
        raise FechamentoInvalido(MENSAGEM_JA_PEDIU_DEVOLUCAO)
    if travada.devolvido_em is not None or not ainda_pode_remarcar(travada, momento):
        raise FechamentoInvalido(MENSAGEM_PRAZO_PASSOU)


def remarcar_com_o_pix(reserva_fechada, inicio, *, ator_user):
    """O tutor escolheu `inicio`: nasce uma reserva nova, já `AGENDADO`, com os mesmos
    pets, serviços e valor — o Pix pago vai com ela (`originada_de` = a fechada).
    Conferida como a remarcação (T-027): a antecedência, "uma ida só", o pet livre e o
    recurso, sob os locks; ocupado no caminho, `MENSAGEM_OCUPADO`. Devolve a reserva nova."""
    plano = dict(horarios_para_remarcar(reserva_fechada, pet_livre=False))
    movimentos = plano.get(inicio)
    if movimentos is None:
        if not ainda_pode_remarcar(reserva_fechada):
            _conferir_decisao(reserva_fechada, agora())
        raise RemarcacaoInvalida(MENSAGEM_OCUPADO)
    original = reserva_fechada.reserva
    fornecedor = original.fornecedor
    try:
        with traduzindo_concorrencia(), transaction.atomic():
            # Nada adiado: a colisão aparece no INSERT, e a FK trava o Fornecedor no
            # primeiro INSERT — a ordem da criação (§10.8 D1, §10.9).
            constraints_imediatas()
            moldes = _moldes(reserva_fechada)
            pets = sorted({a.pet_id for a in moldes})
            vivos = list(
                Pet.objects.select_for_update().vivos().filter(pk__in=pets).order_by("pk").values_list("pk", flat=True)
            )
            if vivos != pets:  # o portão da criação (T-063): o pet que faleceu não entra
                raise RemarcacaoInvalida("Um dos pets não está mais na sua conta.")
            Reserva.objects.select_for_update(of=("self",)).get(pk=original.pk)
            travada = ReservaFechada.objects.select_for_update(of=("self",)).select_related("fechamento").get(pk=reserva_fechada.pk)
            _conferir_decisao(travada, agora())
            atuais = {a.pk: a for a in moldes}
            ids = list(atuais)
            nova = Reserva.objects.create(
                fornecedor=fornecedor,
                cliente_id=original.cliente_id,
                endereco_cep=original.endereco_cep,
                endereco_logradouro=original.endereco_logradouro,
                endereco_numero=original.endereco_numero,
                endereco_complemento=original.endereco_complemento,
                endereco_bairro_texto=original.endereco_bairro_texto,
                endereco_regiao_id=original.endereco_regiao_id,
                endereco_bairro_escolhido_pelo_tutor=original.endereco_bairro_escolhido_pelo_tutor,
                taxi_dog=original.taxi_dog,
                taxi_dog_valor_centavos=original.taxi_dog_valor_centavos,
                taxi_dog_encerrado_em=original.taxi_dog_encerrado_em,
                volta_dos_pets=original.volta_dos_pets,
                originada_de=original,
            )
            if fornecedor.tipo == Fornecedor.Tipo.FIXO:
                destinos = _destinos_fixo(fornecedor, movimentos, atuais)
            else:
                destinos = _destinos_movel(original, fornecedor, movimentos)
            _conferir_regras_do_horario_novo(original, fornecedor, atuais, destinos, tardia=False)
            for pk, destino in destinos.items():
                _conferir_pet_livre(atuais[pk], destino.inicio, destino.fim)
            if fornecedor.tipo == Fornecedor.Tipo.FIXO:
                _confirmar_profissionais(fornecedor, destinos, ids)
            else:
                _escolher_vans(fornecedor, destinos, atuais, ids)
            novos = []
            for pk in sorted(destinos, key=lambda pk: (destinos[pk].inicio, pk)):
                molde, destino = atuais[pk], destinos[pk]
                novo = Agendamento.objects.create(
                    reserva=nova,
                    pet_id=molde.pet_id,
                    profissional=destino.profissional,
                    van=destino.van,
                    parada_movel=destino.parada,
                    inicio=destino.inicio,
                    fim=destino.fim,
                    status=StatusAgendamento.AGENDADO,
                    valor_centavos=molde.valor_centavos,
                    porte=molde.porte,
                    pelagem=molde.pelagem,
                    peso_kg=molde.peso_kg,
                    condicoes_aplicadas=molde.condicoes_aplicadas,
                    buffer_minutos=molde.buffer_minutos,
                    observacao_atendimento=molde.observacao_atendimento,
                )
                ItemAgendamento.objects.bulk_create(
                    ItemAgendamento(
                        agendamento=novo,
                        servico_id=item.servico_id,
                        nome=item.nome,
                        preco_centavos=item.preco_centavos,
                        duracao_minutos=item.duracao_minutos,
                        modo=item.modo,
                    )
                    for item in molde.itens.order_by("id")
                )
                novos.append(novo)
            # §3.7.5 — o log começa no nascimento, já confirmado: o Pix é o da reserva
            # fechada. Origem FORNECEDOR: a remarcação nasce do fechamento, não conta
            # como remarcação do tutor (`cancelamentos.md` §5.3).
            for novo in novos:
                registrar_evento(
                    novo,
                    TipoEvento.CRIADO,
                    para_status=StatusAgendamento.AGENDADO,
                    ator_user=ator_user,
                    ator_tipo=AtorTipo.CLIENTE,
                    origem=Origem.FORNECEDOR,
                    dados={"pix_herdado_de": str(original.uuid)},
                )
            # Pix pago = Pix herdado (o equivalente da soma zero no MVP, §14.2): se a
            # conta não fecha, nada é gravado — e a falha é barulhenta (§4.23).
            herdado = valor_que_volta(nova, novos)
            if herdado != travada.valor_centavos:
                raise RuntimeError(
                    f"Pix herdado não confere: a reserva nova vale {herdado}, o Pix pago foi "
                    f"{travada.valor_centavos} (reserva fechada {travada.pk})."
                )
            travada.desfecho = ReservaFechada.Desfecho.REMARCOU
            travada.reserva_nova = nova
            travada.decidido_em = agora()
            travada.save(update_fields=["desfecho", "reserva_nova", "decidido_em", "atualizado_em"])
    except (HorarioOcupado, HorarioIndisponivel) as erro:
        raise RemarcacaoInvalida(MENSAGEM_OCUPADO) from erro
    return nova


def preferir_devolucao(reserva_fechada):
    """*"Prefiro a devolução"* — antes do prazo; depois dele, a devolução já é o caminho."""
    with transaction.atomic():
        travada = ReservaFechada.objects.select_for_update(of=("self",)).select_related("fechamento").get(pk=reserva_fechada.pk)
        if travada.desfecho == ReservaFechada.Desfecho.DEVOLUCAO_PEDIDA:
            return travada
        _conferir_decisao(travada, agora())
        travada.desfecho = ReservaFechada.Desfecho.DEVOLUCAO_PEDIDA
        travada.decidido_em = agora()
        travada.save(update_fields=["desfecho", "decidido_em", "atualizado_em"])
    return travada
