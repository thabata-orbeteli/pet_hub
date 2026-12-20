"""Pedido de remarcação — o dono mudou o horário ou o roteiro e a mudança atinge
cliente agendado (T-024). `docs/arch/telas.md` §17.11.11 · `cancelamentos.md` §5.5 ·
`notificacoes.md` N13 · `docs/arch/modelagem-dados.md` §3.7.4 (G61) · mock
`vagas-e-horarios.html` (o dono e o tutor).

**O agendamento continua valendo.** O pedido só convida o tutor a sair do horário
que ficou fora: ele escolhe uma das 2 sugestões (ou outro horário) ou cancela com
estorno integral; sem resposta, nada muda. As duas saídas têm ator `CLIENTE` e
origem **`MUDANCA_AGENDA_FORNECEDOR`** — fora da confiabilidade do fornecedor,
separada nos relatórios, e a remarcação não consome as 2 tardias (o `remarcar` da
T-027 só conta a origem `CLIENTE`).

**As sugestões não ficam reservadas** (§17.11.11): são os próximos horários livres
parecidos com o original — a mesma hora do dia, a data mais perto —, guardadas no
pedido como foram na mensagem. No toque, o horário é conferido de novo pelo
`remarcar`, sob os locks dele; ocupado no caminho, *"Esse horário acabou de ser
ocupado. Escolha outro."*

**A vaga que ficou só por cliente sai da venda** (G122 (b), decisão da Thábata em
11/12/2026): no Pet Móvel, a parada que o dono tirou ou mudou e que continua de pé
porque tem cliente (Pix pendente ou pago) ganha `so_quem_ja_esta` — a busca, a
grade e a criação da reserva não a oferecem — e fecha sozinha quando o último
cliente sai (`fechar_esvaziadas`). No Pet Shop não precisa: a disponibilidade é
derivada da regra (§10.8 D2), e a regra nova já não oferece o horário antigo.

**N13 no MVP** é a `MensagemEnviada` `SIMULADA`, como a régua (T-022), na janela de
silêncio (`notificacoes.md` §3; `SUPRIMIDA` se o deslize passar do atendimento). Uma
por MUDANÇA do dono que atinge a reserva: a `faixa` conta as N13 da reserva. O texto
final é da submissão do template (G2).

**Ordem de lock** (revisor de agenda): o pedido nasce DEPOIS da transação da mudança
do dono, uma transação por reserva, Reserva → Pedido; a resposta do tutor também
começa por Reserva → Pedido. O pedido guarda o horário que a mudança atingiu
(`inicio_atingido`): se a reserva saiu dele por outro caminho, o pedido não vale.

Sem HTTP (§4.1).
"""

import dataclasses
import datetime
import logging

from django.db import transaction
from django.db.models import Max
from django.utils.text import capfirst

from agendamentos.models import (
    STATUS_ATIVOS,
    Agendamento,
    AtorTipo,
    Bloqueio,
    FechamentoAgenda,
    MotivoCancelamento,
    Origem,
    ParadaMovel,
    PedidoRemarcacao,
    Reserva,
    StatusAgendamento,
)
from agendamentos.services.cancelamento import (
    FICA_CHEGOU,
    FICA_EM_ANDAMENTO,
    FICA_HORARIO_PASSOU,
    FICA_NA_VIAGEM,
    MENSAGEM_NADA_A_CANCELAR,
    MENSAGEM_VALOR_MUDOU,
    CancelamentoInvalido,
    Previa,
    numero_da_tela,
    por_que_fica,
    previa,
)
from agendamentos.services.disponibilidade import (
    MOTIVO_DO_PERIODO,
    BloqueioComReserva,
    horarios_livres_fixo,
    salvar_bloqueio,
)
from agendamentos.services.eventos import TransicaoInvalida, novo_toque, transicionar
from agendamentos.services.parada_movel import editar_parada, vagas_livres_movel
from agendamentos.services.remarcacao import MovimentoFixo, MovimentoMovel, RemarcacaoInvalida, remarcar
from agendamentos.services.reserva import (
    HorarioIndisponivel,
    HorarioOcupado,
    janela_de_antecedencia,
    traduzindo_concorrencia,
)
from fornecedores.models import Fornecedor
from notificacoes.models import MensagemEnviada, MotivoSupressao, StatusEntrega, TipoMensagem
from notificacoes.services import deslizar_para_janela
from nucleo.templatetags.apresentacao import com_artigo, com_de, nomes_com_de
from nucleo.tempo import agora, fuso_parede, hoje_parede, hora_parede
from pets.models import Pet
from regioes.models import Regiao

logger = logging.getLogger(__name__)

QUANTAS_SUGESTOES = 2
# O motivo do `Bloqueio` que o *"Só por um período"* do Pet Shop cria (só o dono vê)
# mora em `services.disponibilidade` desde a T-094 (a agenda do dia o lê, e daqui
# ela não pode importar: ciclo com `notificacoes.services`); segue exportado daqui.
# "Ver outros horários" na página do tutor: os próximos livres parecidos.
QUANTOS_OUTROS = 8

MENSAGEM_OCUPADO = "Esse horário acabou de ser ocupado. Escolha outro."
MENSAGEM_RESPONDIDO = "Este pedido já foi respondido."
MENSAGEM_PASSOU = "Esse horário já passou. Seu agendamento segue como está."

_DIAS = ("segunda", "terça", "quarta", "quinta", "sexta", "sábado", "domingo")


class PedidoEncerrado(Exception):
    """O pedido não aceita mais resposta (respondido, ou o horário passou)."""


# ─── Quem foi atingido ───


@dataclasses.dataclass(frozen=True, slots=True)
class Atingido:
    """Uma linha de *"2 clientes agendados no que saiu"* (mock):
    *"Seg 23/11 · 17h · Lulu (Ana Souza)"*."""

    reserva: Reserva
    agendamentos: tuple

    @property
    def inicio(self):
        return self.agendamentos[0].inicio

    @property
    def rotulo(self):
        local = self.inicio.astimezone(fuso_parede())
        pets = " e ".join(a.pet.nome for a in self.agendamentos)
        tutor = self.reserva.cliente.user.nome_de_exibicao()
        return f"{_DIAS[local.weekday()][:3].capitalize()} {local:%d/%m} · {hora_parede(self.inicio)} · {pets} ({tutor})"


def atingidos(agendamentos):
    """Agrupa por reserva (uma mensagem por reserva, `notificacoes.md` §1.1), na
    ordem do primeiro horário."""
    por_reserva = {}
    for agendamento in sorted(agendamentos, key=lambda a: (a.inicio, a.pk)):
        por_reserva.setdefault(agendamento.reserva_id, []).append(agendamento)
    return [Atingido(itens[0].reserva, tuple(itens)) for itens in por_reserva.values()]


def _futuros_ativos():
    return Agendamento.objects.filter(status__in=STATUS_ATIVOS, inicio__gt=agora()).select_related(
        "reserva__cliente__user", "reserva__fornecedor", "pet"
    )


def agendamentos_nas_paradas(paradas):
    return list(_futuros_ativos().filter(parada_movel__in=paradas).order_by("inicio", "id"))


# ─── As sugestões ───


def _minutos_do_dia(instante):
    local = instante.astimezone(fuso_parede())
    return local.hour * 60 + local.minute


def _candidatos_fixo(reserva, ativos, primeiro, ultimo, evitar):
    """Inícios em que TODOS os pets cabem com o mesmo arranjo de hoje (cada um
    deslocado pelo mesmo tanto), cada pet com um profissional livre — e dois pets
    que se cruzam, com profissionais diferentes. Devolve `[(inicio, movimentos)]`."""
    fornecedor = reserva.fornecedor
    base = ativos[0].inicio
    ids = [a.pk for a in ativos]
    fuso = fuso_parede()
    data = primeiro.astimezone(fuso).date()
    fim_data = ultimo.astimezone(fuso).date()
    resultado = []
    cache = {}

    def livres(dia, duracao):
        chave = (dia, duracao)
        if chave not in cache:
            cache[chave] = {h.inicio: h.profissionais for h in horarios_livres_fixo(fornecedor, dia, duracao, ignorar=ids)}
        return cache[chave]

    while data <= fim_data:
        for inicio in sorted(livres(data, int((ativos[0].fim - ativos[0].inicio).total_seconds() // 60))):
            if not (primeiro <= inicio <= ultimo) or (evitar and inicio in evitar):
                continue
            plano = []
            for agendamento in ativos:
                novo = inicio + (agendamento.inicio - base)
                duracao = agendamento.fim - agendamento.inicio
                dia = novo.astimezone(fuso).date()
                candidatos = livres(dia, int(duracao.total_seconds() // 60)).get(novo, [])
                usados = {p.pk for (n, d, p) in plano if n < novo + duracao and novo < n + d}
                escolhido = next((p for p in candidatos if p.pk not in usados), None)
                if escolhido is None:
                    plano = None
                    break
                plano.append((novo, duracao, escolhido))
            if plano:
                resultado.append(
                    (inicio, [MovimentoFixo(a, n, p) for a, (n, _, p) in zip(ativos, plano, strict=True)])
                )
        data += datetime.timedelta(days=1)
    return resultado


def _cidade_da_reserva(reserva):
    regiao = reserva.endereco_regiao
    if regiao is not None and regiao.tipo == Regiao.Tipo.BAIRRO and regiao.pai is not None:
        return regiao.pai
    return regiao


def _candidatos_movel(reserva, ativos, primeiro, ultimo, evitar):
    """As paradas da cidade do endereço com vaga e van para todos os pets juntos
    (a reserva do móvel é uma vaga só, regra A). `[(inicio, movimentos)]`."""
    cidade = _cidade_da_reserva(reserva)
    if cidade is None:
        return []
    ids = [a.pk for a in ativos]
    fuso = fuso_parede()
    datas = (
        ParadaMovel.objects.filter(
            fornecedor=reserva.fornecedor,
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
    resultado = []
    for data in datas:
        for vaga in vagas_livres_movel(reserva.fornecedor, cidade, data, ignorar=ids):
            if not (primeiro <= vaga.inicio <= ultimo) or vaga.inicio in evitar:
                continue
            if vaga.vagas_restantes >= len(ativos) and len(vaga.vans_livres) >= len(ativos):
                resultado.append((vaga.inicio, [MovimentoMovel(a, vaga.parada) for a in ativos]))
    return resultado


def _intervalo_do_movimento(movimento, minutos_da_vaga):
    """O `[inicio, fim)` que o `remarcar` grava para o movimento: no fixo, o início
    novo + a duração já gravada; no móvel, a vaga inteira (regra A, §10.9)."""
    if isinstance(movimento, MovimentoMovel):
        return movimento.parada.intervalo(minutos_da_vaga)
    agendamento = movimento.agendamento
    return movimento.inicio, movimento.inicio + (agendamento.fim - agendamento.inicio)


def _sem_pet_ocupado(reserva, ativos, candidatos):
    """Tira o plano em que algum pet já tem OUTRO agendamento ativo que cruza o
    horário novo, em qualquer pet shop — a régua do `_conferir_pet_livre` do
    `remarcar` (§10.9), lida numa consulta só para a lista inteira. Sem isto, a lista
    oferece o horário que o toque recusa (T-095, A104; §4.18). Os agendamentos que se
    movem não contam."""
    if not candidatos:
        return candidatos
    minutos = reserva.fornecedor.duracao_vaga_minutos
    planos = [
        [(m.agendamento.pet_id, *_intervalo_do_movimento(m, minutos)) for m in movimentos]
        for _, movimentos in candidatos
    ]
    comeco = min(inicio for plano in planos for _, inicio, _ in plano)
    final = max(fim for plano in planos for _, _, fim in plano)
    ocupados = {}
    for pet_id, inicio, fim in (
        Agendamento.objects.filter(
            pet_id__in={a.pet_id for a in ativos}, status__in=STATUS_ATIVOS, inicio__lt=final, fim__gt=comeco
        )
        .exclude(pk__in=[a.pk for a in ativos])
        .values_list("pet_id", "inicio", "fim")
    ):
        ocupados.setdefault(pet_id, []).append((inicio, fim))
    if not ocupados:
        return candidatos
    return [
        candidato
        for candidato, plano in zip(candidatos, planos, strict=True)
        if not any(
            inicio < fim_ocupado and inicio_ocupado < fim
            for pet_id, inicio, fim in plano
            for inicio_ocupado, fim_ocupado in ocupados.get(pet_id, ())
        )
    ]


def horarios_livres(reserva, *, evitar=(), agendamentos=None, pet_livre=True, sem_taxi_dog=False):
    """TODOS os horários livres em que os pets ativos da reserva cabem juntos, com o
    mesmo arranjo de hoje, dentro da antecedência de qualquer agendamento — fora o
    horário atual e os de `evitar`. `[(inicio, movimentos)]`, em ordem de início.
    A remarcação pelo tutor (T-033) lista daqui, por dia. `agendamentos`: o molde,
    no lugar dos pets ativos — os cancelados pelo fechamento do dia (T-035), que
    voltam numa reserva nova com o mesmo arranjo.

    `pet_livre`: a lista não oferece o horário em que um dos pets já tem outro
    agendamento (T-095). O plano do TOQUE pede `False` — o horário escolhido segue
    para o motor, que diz qual agendamento está no caminho (*"Thor já tem um
    agendamento às 15h…"*), em vez do *"acabou de ser ocupado"*.`sem_taxi_dog`: o *"Remarcar sem taxi dog"* (G132 (b)) — a antecedência sem o
    deslocamento, porque o tutor leva o pet à loja.
    """
    ativos = _ativos_da_reserva(reserva) if agendamentos is None else list(agendamentos)
    if not ativos:
        return []
    primeiro, ultimo = janela_de_antecedencia(reserva.fornecedor, taxi_dog=reserva.taxi_dog_vale and not sem_taxi_dog)
    evitar = set(evitar) | {ativos[0].inicio}
    if reserva.fornecedor.tipo == Fornecedor.Tipo.FIXO:
        candidatos = _candidatos_fixo(reserva, ativos, primeiro, ultimo, evitar)
    else:
        candidatos = _candidatos_movel(reserva, ativos, primeiro, ultimo, evitar)
    if pet_livre:
        candidatos = _sem_pet_ocupado(reserva, ativos, candidatos)
    return sorted(candidatos, key=lambda c: c[0])


def horarios_parecidos(reserva, quantos, *, evitar=()):
    """Os `quantos` horários livres mais parecidos com o combinado: primeiro a
    mesma hora do dia, depois a data mais perto (antes ou depois). `evitar`: os
    inícios que o pedido está tirando (o horário antigo e o que saiu). Devolve
    `[(inicio, movimentos)]`, em ordem de data."""
    ativos = _ativos_da_reserva(reserva)
    if not ativos:
        return []
    candidatos = horarios_livres(reserva, evitar=evitar)
    original = ativos[0].inicio
    alvo = _minutos_do_dia(original)
    candidatos.sort(key=lambda c: (abs(_minutos_do_dia(c[0]) - alvo), abs(c[0] - original), c[0]))
    escolhidos, datas = [], set()
    for candidato in candidatos:  # um por dia: duas sugestões no mesmo dia não ajudam
        dia = candidato[0].astimezone(fuso_parede()).date()
        if dia in datas:
            continue
        datas.add(dia)
        escolhidos.append(candidato)
        if len(escolhidos) == quantos:
            break
    return sorted(escolhidos, key=lambda c: c[0])


def _foto_da_sugestao(inicio, movimentos):
    foto = {"inicio": inicio.isoformat()}
    if movimentos and isinstance(movimentos[0], MovimentoMovel):
        foto["parada"] = str(movimentos[0].parada.uuid)
    return foto


# ─── O pedido ───


def _frase_do_periodo(alcance, de, ate):
    if alcance == PedidoRemarcacao.Alcance.PERIODO:
        return f"entre {de:%d/%m} e {ate:%d/%m}"
    return "de vez"


def frase_da_mudanca_movel(regiao, dia_semana, hora, alcance, de=None, ate=None):
    """*"mudou o roteiro de vez: não atende mais Santo André às segundas, 17h"*."""
    plural = {5: "aos sábados", 6: "aos domingos"}.get(dia_semana, f"às {_DIAS[dia_semana]}s")
    return (
        f"mudou o roteiro {_frase_do_periodo(alcance, de, ate)}: não atende mais "
        f"{regiao.nome} {plural}, {hora.hour}h{hora.minute:02d}".replace("h00", "h")
    )


def frase_da_mudanca_fixo(alcance, de=None, ate=None):
    """*"vai funcionar em outro horário entre 20/12 e 10/01"* · *"mudou o horário de vez"*."""
    if alcance == PedidoRemarcacao.Alcance.PERIODO:
        return f"vai funcionar em outro horário {_frase_do_periodo(alcance, de, ate)}"
    return "mudou o horário de vez"


def texto_do_pedido(pedido, agendamentos=None):
    """N13 (`notificacoes.md`): pontual ou de vez, o que ficou fora, as saídas.
    *"O Bicho Feliz Móvel mudou o roteiro de vez: … O atendimento da Lulu,
    segunda 23/11 às 17h, ficou fora. Separamos dois horários parecidos para
    você. Se preferir, cancele com estorno integral. Se não responder, seu
    horário continua valendo."* — o texto final é o da submissão (G2)."""
    reserva = pedido.reserva
    if agendamentos is None:
        agendamentos = list(reserva.agendamentos.filter(status__in=STATUS_ATIVOS).select_related("pet").order_by("inicio", "id"))
    inicio = agendamentos[0].inicio
    local = inicio.astimezone(fuso_parede())
    sugestoes = (
        "Separamos dois horários parecidos para você. "
        if len(pedido.sugestoes) > 1
        else "Separamos um horário parecido para você. "
        if pedido.sugestoes
        else ""
    )
    return (
        f"O {reserva.fornecedor.nome} {pedido.mudanca}. "
        f"O atendimento {nomes_com_de([a.pet for a in agendamentos])}, {_DIAS[local.weekday()]} "
        f"{local:%d/%m} às {hora_parede(inicio)}, ficou fora. {sugestoes}"
        "Se preferir, cancele com estorno integral. Se não responder, seu horário continua valendo."
    )


def previa_do_texto(atingido, mudanca):
    """*"O que eles recebem no WhatsApp"* (mock): o texto do pedido do primeiro
    atingido, antes de salvar. As sugestões só existem depois da mudança — a
    prévia diz que vão 2."""
    previa = PedidoRemarcacao(reserva=atingido.reserva, mudanca=mudanca, sugestoes=[{}] * QUANTAS_SUGESTOES)
    return texto_do_pedido(previa, list(atingido.agendamentos))


def pedir_remarcacao(reserva_id, inicio_atingido, *, pedido_por, alcance, mudanca, de=None, ate=None, fechar_ao_sair=()):
    """O pedido de UMA reserva atingida, numa transação própria, DEPOIS da
    transação da mudança do dono (revisor de agenda): a ordem aqui é Reserva →
    Pedido, a mesma da resposta do tutor; dentro da transação do dono (que já
    segura o Fornecedor, as paradas ou os profissionais) a FK para a Reserva
    inverteria a ordem do §10.7 no COMMIT.

    Com a Reserva travada, relê o que ainda vale: só segue se um agendamento
    ativo da reserva ainda está em `inicio_atingido` — o horário que a mudança
    atingiu, lido na transação do dono. O tutor que cancelou ou remarcou no meio
    não recebe pedido (nem uma remarcação de graça para o horário novo dele). Cria (ou atualiza, se já
    há um aberto) o pedido com as sugestões de agora e a N13. Devolve o pedido,
    ou None quando não há mais o que pedir."""
    with transaction.atomic():
        reserva = Reserva.objects.select_for_update(of=("self",)).select_related("fornecedor").get(pk=reserva_id)
        ativos = _ativos_da_reserva(reserva)
        if inicio_atingido <= agora() or not any(a.inicio == inicio_atingido for a in ativos):
            return None
        sugestoes = [_foto_da_sugestao(i, m) for i, m in horarios_parecidos(reserva, QUANTAS_SUGESTOES)]
        aberto = PedidoRemarcacao.objects.select_for_update().filter(reserva=reserva, estado=PedidoRemarcacao.Estado.ABERTO).first()
        pedido = aberto or PedidoRemarcacao(reserva=reserva)
        pedido.pedido_por = pedido_por
        pedido.alcance = alcance
        pedido.periodo_de, pedido.periodo_ate = (de, ate) if alcance == PedidoRemarcacao.Alcance.PERIODO else (None, None)
        pedido.mudanca = mudanca
        pedido.sugestoes = sugestoes
        pedido.inicio_atingido = inicio_atingido
        pedido.fechar_ao_sair = list(fechar_ao_sair)
        pedido.full_clean()
        pedido.save()
        _gravar_n13(reserva, inicio_atingido, alcance)
    return pedido


def _gravar_n13(reserva, inicio, alcance):
    """N13 respeita a janela (`notificacoes.md` §3): fora dela, desliza; se o
    deslize passar do início do atendimento, não envia — `SUPRIMIDA` com o
    motivo (regra 4, §4.23), como a régua faz (`notificacoes.services._linha`).
    Uma por MUDANÇA do dono: a segunda mudança que atinge a mesma reserva manda
    outra (`faixa` 2, 3…) — com a Reserva travada, a conta não corre."""
    numero = (
        MensagemEnviada.objects.filter(reserva=reserva, tipo=TipoMensagem.PEDIDO_REMARCAR).aggregate(m=Max("faixa"))["m"]
        or 0
    ) + 1
    real = deslizar_para_janela(agora())
    campos = {"enviada_em": real, "status_entrega": StatusEntrega.SIMULADA}
    if real >= inicio:
        campos = {"status_entrega": StatusEntrega.SUPRIMIDA, "motivo_supressao": MotivoSupressao.JANELA_DE_SILENCIO}
    MensagemEnviada.objects.create(
        reserva=reserva,
        tipo=TipoMensagem.PEDIDO_REMARCAR,
        faixa=numero,
        template="N13_PERIODO" if alcance == PedidoRemarcacao.Alcance.PERIODO else "N13_PARA_SEMPRE",
        **campos,
    )


def avisar_atingidos(lista, *, pedido_por, alcance, mudanca, de=None, ate=None, fechar_ao_sair=None):
    """`pedir_remarcacao` para cada reserva de `lista` (`Atingido` ou o par
    `(reserva_id, inicio_atingido)` lido na transação do dono), cada
    uma na sua transação. A que falhar não segura as outras e vai para o log de
    erro (Sentry, §4.23): a mudança do dono já está salva. Devolve quantas
    reservas receberam o pedido."""
    fechar_ao_sair = fechar_ao_sair or {}
    avisados = 0
    for item in lista:
        reserva_id, inicio = (item.reserva.pk, item.inicio) if isinstance(item, Atingido) else item
        try:
            pedido = pedir_remarcacao(
                reserva_id,
                inicio,
                pedido_por=pedido_por,
                alcance=alcance,
                mudanca=mudanca,
                de=de,
                ate=ate,
                fechar_ao_sair=fechar_ao_sair.get(reserva_id, ()),
            )
        except Exception:
            logger.exception("Pedido de remarcação (T-024) falhou na reserva %s.", reserva_id)
            continue
        avisados += pedido is not None
    return avisados


def retirar_pedidos(reserva_ids):
    """O dono desfez a mudança (a linha do roteiro voltou): o pedido aberto
    dessas reservas fica SEM_EFEITO — o horário delas voltou a ser o de sempre,
    e responder daria uma remarcação de origem MUDANCA_AGENDA_FORNECEDOR que a
    mudança já não justifica. Reserva → Pedido, uma transação por reserva."""
    for reserva_id in reserva_ids:
        try:
            with transaction.atomic():
                Reserva.objects.select_for_update(of=("self",)).get(pk=reserva_id)
                PedidoRemarcacao.objects.filter(reserva_id=reserva_id, estado=PedidoRemarcacao.Estado.ABERTO).update(
                    estado=PedidoRemarcacao.Estado.SEM_EFEITO, respondido_em=agora(), atualizado_em=agora()
                )
        except Exception:
            logger.exception("Tirar o efeito do pedido da reserva %s (T-024) falhou.", reserva_id)


# ─── A resposta do tutor ───


def _travar_pets_e_reserva(reserva_id):
    """§10.9 (T-027): Pet → Reserva, os Pets por pk — a mesma ordem do
    `remarcar`, senão a remarcação direta de outra aba (que trava o Pet e espera
    a Reserva) e esta (que trava a Reserva e pede o Pet) se travariam."""
    pets = sorted(set(Agendamento.objects.filter(reserva_id=reserva_id).values_list("pet_id", flat=True)))
    list(Pet.objects.select_for_update().filter(pk__in=pets).order_by("pk").values_list("pk", flat=True))
    return Reserva.objects.select_for_update(of=("self",)).get(pk=reserva_id)


def _ativos_da_reserva(reserva):
    return list(reserva.agendamentos.filter(status__in=STATUS_ATIVOS).select_related("pet").order_by("inicio", "id"))


def _ainda_no_horario_atingido(pedido, ativos):
    """O pedido vale enquanto a reserva tem pet no horário que a mudança atingiu
    e ele ainda não começou."""
    return pedido.inicio_atingido > agora() and any(a.inicio == pedido.inicio_atingido for a in ativos)


def pedido_aberto(pedido):
    """Aceita resposta: ABERTO e a reserva ainda no horário atingido, antes dele."""
    if pedido.estado != PedidoRemarcacao.Estado.ABERTO:
        return False
    return _ainda_no_horario_atingido(pedido, _ativos_da_reserva(pedido.reserva))


def _travar_aberto(pedido):
    travado = PedidoRemarcacao.objects.select_for_update().get(pk=pedido.pk)
    if travado.estado != PedidoRemarcacao.Estado.ABERTO:
        raise PedidoEncerrado(MENSAGEM_RESPONDIDO)
    return travado


MENSAGEM_TENTE_DE_NOVO = "Outra ação mudou esta reserva agora. Tente de novo."


def remarcar_pelo_pedido(pedido, inicio, *, ator_user):
    """O tutor escolheu `inicio` (uma sugestão ou outro horário da lista). O
    plano é refeito agora — a sugestão não estava reservada — e o `remarcar` da
    T-027 confere tudo sob os locks. Sem plano, ou recusado no caminho: a
    mensagem do §17.11.11 (`MENSAGEM_OCUPADO`).

    O plano é TODO horário livre (`horarios_livres`), como na remarcação pelo tutor
    (`remarcar_pelo_tutor.opcoes`) — nunca `horarios_parecidos`, que guarda um por dia:
    o *"Ver outros horários"* lista o segundo melhor do dia de uma sugestão, e ele
    voltaria *"ocupado"* estando livre (`/code-review` da E4, A96)."""
    if not pedido_aberto(pedido):
        raise PedidoEncerrado(MENSAGEM_RESPONDIDO if pedido.estado != PedidoRemarcacao.Estado.ABERTO else MENSAGEM_PASSOU)
    # Sem o filtro do pet livre: o motor diz qual agendamento está no caminho (A104).
    plano = dict(horarios_livres(pedido.reserva, pet_livre=False))
    movimentos = plano.get(inicio)
    if movimentos is None:
        raise RemarcacaoInvalida(MENSAGEM_OCUPADO)
    atingidos_antes = _ativos_da_reserva(pedido.reserva)
    try:
        with traduzindo_concorrencia(), transaction.atomic():
            # Pet → Reserva → Pedido, e só então o `remarcar` (Pet → Reserva →
            # Parada…, §10.9): os locks que ele pede de novo já são desta
            # transação, e o Pedido entra antes de qualquer recurso.
            _travar_pets_e_reserva(pedido.reserva_id)
            travado = _travar_aberto(pedido)
            if not _ainda_no_horario_atingido(travado, _ativos_da_reserva(travado.reserva)):
                raise PedidoEncerrado(MENSAGEM_PASSOU)
            remarcar(
                travado.reserva,
                movimentos,
                ator_user=ator_user,
                ator_tipo=AtorTipo.CLIENTE,
                origem=Origem.MUDANCA_AGENDA_FORNECEDOR,
            )
            travado.estado = PedidoRemarcacao.Estado.REMARCADO
            travado.respondido_em = agora()
            travado.save(update_fields=["estado", "respondido_em", "atualizado_em"])
    except (HorarioOcupado, HorarioIndisponivel) as erro:
        # A corrida (§10.6) ou a vaga que lotou: para o tutor, a sugestão não
        # está mais lá (§17.11.11). Outra recusa do `remarcar` vai como está.
        raise RemarcacaoInvalida(MENSAGEM_OCUPADO) from erro
    _depois_da_resposta(travado, atingidos_antes)
    return travado


# ─── O cancelar do pedido (T-095, A101) ───

# *"O Thor fica: já chegou ao pet shop."* — o motivo, depois do nome.
_FICA = {
    FICA_EM_ANDAMENTO: "o atendimento já começou",
    FICA_CHEGOU: "já chegou ao pet shop",
    FICA_NA_VIAGEM: "já está numa viagem do taxi dog",
    FICA_HORARIO_PASSOU: "o horário já passou",
}


def _nao_sai(agendamento, motivo):
    """O pedaço da recusa: *"o Thor já chegou ao pet shop"*."""
    pet = agendamento.pet
    return {
        FICA_EM_ANDAMENTO: f"o atendimento {com_de(pet)} já começou",
        FICA_CHEGOU: f"{com_artigo(pet)} já chegou ao pet shop",
        FICA_NA_VIAGEM: f"{com_artigo(pet)} já está numa viagem do taxi dog",
        FICA_HORARIO_PASSOU: f"o horário {com_de(pet)} já passou",
    }[motivo]


def _em_lista(partes):
    return partes[0] if len(partes) == 1 else f"{', '.join(partes[:-1])} e {partes[-1]}"


@dataclasses.dataclass(frozen=True, slots=True)
class CancelamentoDoPedido:
    """O que o *"Cancelar com estorno integral"* faz AGORA (decisão da Thábata,
    19/12/2026 — `cancelamentos.md` §5.5): saem os pets que o cancelamento do tutor
    cancelaria (`cancelamento.cancelavel`), cada um com o valor inteiro de volta; quem
    não pode sair (chegou, começou, está numa viagem do taxi dog, o horário passou)
    fica e é atendido, e o taxi dog segue com ele, sem desconto (P6). A confirmação e o
    toque leem daqui — o número da tela é o aplicado (§4.18)."""

    previa: Previa | None  # None: nenhum pet sai
    ficam: tuple  # (agendamento, motivo) de cada pet ativo que não sai, em (inicio, id)

    @property
    def saem(self):
        return [linha.agendamento.pet for linha in self.previa.escolhidos] if self.previa else []

    @property
    def por_que_ficam(self):
        """*"O Thor fica: já chegou ao pet shop."* — uma frase por pet que fica."""
        return [f"{capfirst(com_artigo(a.pet))} fica: {_FICA[motivo]}." for a, motivo in self.ficam]

    @property
    def recusa(self):
        """Sem pet que saia: *"Não dá para cancelar: o Thor já chegou ao pet shop."* O
        pet na viagem do taxi dog sai pelo pet shop (G125 (b)), e a frase diz isso."""
        if self.previa is not None:
            return None
        if not self.ficam:  # outra aba cancelou tudo entre a abertura e a leitura (§10.6)
            return MENSAGEM_NADA_A_CANCELAR
        texto = f"Não dá para cancelar: {_em_lista([_nao_sai(a, motivo) for a, motivo in self.ficam])}."
        if any(motivo == FICA_NA_VIAGEM for _, motivo in self.ficam):
            texto += " Para cancelar, fale com o pet shop."
        return texto

    @property
    def numero_da_tela(self):
        return numero_da_tela(self.previa) if self.previa is not None else None


def cancelamento_do_pedido(reserva, momento=None, *, agendamentos=None):
    """Só lê: quem sai, com que valor, e quem fica e por quê. `agendamentos`: os da
    reserva, já lidos (todos — o atendido conta para o taxi dog seguir, P6)."""
    momento = momento or agora()
    if agendamentos is None:
        agendamentos = list(reserva.agendamentos.select_related("pet"))
    ativos = sorted((a for a in agendamentos if a.status in STATUS_ATIVOS), key=lambda a: (a.inicio, a.pk))
    ficam = tuple((a, motivo) for a in ativos if (motivo := por_que_fica(a, momento)) is not None)
    try:
        aplicavel = previa(reserva, None, momento, sem_retencao=True, agendamentos=agendamentos)
    except CancelamentoInvalido:
        aplicavel = None
    return CancelamentoDoPedido(previa=aplicavel, ficam=ficam)


def cancelar_pelo_pedido(pedido, *, ator_user, devolvido_visto=None):
    """*"Cancelar com estorno integral"* — os pets que podem sair (`cancelamento_do_pedido`),
    `→ CANCELADO`, ator CLIENTE, origem MUDANCA_AGENDA_FORNECEDOR (G61), com 0% gravado:
    estorno integral, que no MVP o pet shop devolve pelo Pix (`cancelamentos.md`, topo).

    `devolvido_visto`: o número que a confirmação mostrou — se a conta de agora der outro
    (o pet chegou entre a tela e o toque), nada muda e vem `MENSAGEM_VALOR_MUDOU`, como
    no cancelar do tutor (§4.18). Sem pet que possa sair, `CancelamentoInvalido` com o
    porquê. Devolve a `Previa` aplicada."""
    try:
        with traduzindo_concorrencia(), transaction.atomic():
            # Pet → Reserva → Pedido → Agendamentos: a ordem da remarcação acima, e os
            # agendamentos em (inicio, id), como no cancelar do tutor — o *"Chegou"* e o
            # *"Começar banho"* travam só o agendamento (§10.7, D4), e a releitura
            # sob a trava decide quem sai.
            reserva = _travar_pets_e_reserva(pedido.reserva_id)
            travado = _travar_aberto(pedido)
            todos = list(
                Agendamento.objects.select_for_update(of=("self",))
                .filter(reserva_id=reserva.pk)
                .select_related("pet")
                .order_by("inicio", "id")
            )
            ativos = [a for a in todos if a.status in STATUS_ATIVOS]
            if not _ainda_no_horario_atingido(travado, ativos):
                raise PedidoEncerrado(MENSAGEM_PASSOU)
            situacao = cancelamento_do_pedido(reserva, agora(), agendamentos=todos)
            if situacao.previa is None:
                raise CancelamentoInvalido(situacao.recusa)
            aplicada = situacao.previa
            if devolvido_visto is not None and devolvido_visto != numero_da_tela(aplicada):
                raise CancelamentoInvalido(MENSAGEM_VALOR_MUDOU)
            toque = novo_toque()  # T-073: uma linha no "Devolver pelo Pix"
            for linha in aplicada.escolhidos:  # já em (inicio, id)
                dados = {"retencao_percentual": linha.percentual, "toque": toque}
                if aplicada.taxi_dog is not None and linha is aplicada.escolhidos[-1]:
                    # O taxi dog sai com o último pet (P6), e o desfecho fica no evento dele.
                    dados["taxi_dog_retencao_percentual"] = aplicada.taxi_dog.percentual
                transicionar(
                    linha.agendamento,
                    StatusAgendamento.CANCELADO,
                    ator_user=ator_user,
                    ator_tipo=AtorTipo.CLIENTE,
                    origem=Origem.MUDANCA_AGENDA_FORNECEDOR,
                    dados=dados,
                )
            travado.estado = PedidoRemarcacao.Estado.CANCELADO
            travado.respondido_em = agora()
            travado.save(update_fields=["estado", "respondido_em", "atualizado_em"])
    except (TransicaoInvalida, HorarioOcupado) as erro:
        # Mudou no meio, com tudo travado, ou o deadlock traduzido (§10.6).
        raise RemarcacaoInvalida(MENSAGEM_TENTE_DE_NOVO) from erro
    _depois_da_resposta(travado, ativos)
    # A rede, como no falecimento (A93; decisão da Thábata, 19/12/2026): o pet numa
    # viagem não sai por aqui (`cancelavel`), mas se sair, não fica na tela do motorista.
    from agendamentos.services.taxi_dog import tirar_das_viagens

    tirar_das_viagens([linha.agendamento for linha in aplicada.escolhidos], depois_de="do pedido de remarcação")
    return aplicada


def _depois_da_resposta(pedido, saiu):
    """Depois do commit da resposta, cada passo na sua transação e sem derrubar
    a resposta que já deu certo (§4.23: falha vai para o log de erro): no Pet
    Móvel, a parada que ficou só por este cliente fecha; no Pet Shop *"Só por um
    período"*, o buraco que ficou aberto só por ele fecha (`fechar_ao_sair`)."""
    try:
        fechar_esvaziadas(pedido.reserva.fornecedor)
    except Exception:
        logger.exception("Fechar as paradas esvaziadas falhou depois do pedido %s.", pedido.pk)
    try:
        # A rede inteira, não só este pedido: o pet que ficou num "Fechar o dia"
        # também pode sair respondendo a um pedido (T-035).
        fechar_buracos_do_periodo(PedidoRemarcacao.objects.filter(pk=pedido.pk))
        fechar_buracos_do_periodo()
    except Exception:
        logger.exception("Fechar o horário do período falhou depois do pedido %s.", pedido.pk)


def fechar_buracos_do_periodo(pedidos=None):
    """Pet Shop, *"Só por um período"*: o pedaço que ficou aberto só pelo
    cliente atingido (`fechar_ao_sair`) fecha quando ele sai — pela resposta ao
    pedido, e pela rede (horizonte diário, expiração do Pix) quando sai por
    outro caminho (cancelamento, Pix expirado, remarcação direta). Ainda com
    cliente ali, `BloqueioComReserva` e fica para a próxima. Idempotente: o
    pedaço já fechado não fecha de novo. Devolve quantos fechou.

    A rede (sem `pedidos`) fecha também os pedaços do *"Fechar o dia"* (T-035) em que
    ficou cliente (`FechamentoAgenda.fechar_ao_sair`): o dia fechado não volta à venda
    quando ele sai (`cancelamentos.md` §5.3)."""
    rede = pedidos is None
    if pedidos is None:
        pedidos = PedidoRemarcacao.objects.filter(alcance=PedidoRemarcacao.Alcance.PERIODO, periodo_ate__gte=hoje_parede())
    fechados = 0
    for pedido in pedidos.exclude(fechar_ao_sair=[]).select_related("reserva"):
        fechados += _fechar_pedacos(
            pedido.reserva.fornecedor_id, pedido.fechar_ao_sair, MOTIVO_DO_PERIODO, f"do pedido {pedido.pk}"
        )
    if rede:
        for fechamento in FechamentoAgenda.objects.filter(fim__gt=agora()).exclude(fechar_ao_sair=[]):
            motivo = (fechamento.motivo_texto or MotivoCancelamento(fechamento.motivo).label)[
                : Bloqueio._meta.get_field("motivo").max_length
            ]
            fechados += _fechar_pedacos(
                fechamento.fornecedor_id, fechamento.fechar_ao_sair, motivo, f"do fechamento {fechamento.pk}"
            )
    return fechados


def _fechar_pedacos(fornecedor_id, pedacos, motivo, de_quem):
    fechados = 0
    for pedaco in pedacos:
        inicio = max(datetime.datetime.fromisoformat(pedaco["inicio"]), agora())
        fim = datetime.datetime.fromisoformat(pedaco["fim"])
        if fim <= inicio:
            continue
        ja = Bloqueio.objects.filter(profissional_id=pedaco["profissional"], inicio__lte=inicio, fim__gte=fim).exists()
        if ja:
            continue
        try:
            salvar_bloqueio(
                Bloqueio(
                    fornecedor_id=fornecedor_id,
                    profissional_id=pedaco["profissional"],
                    inicio=inicio,
                    fim=fim,
                    motivo=motivo,
                )
            )
            fechados += 1
        except BloqueioComReserva:
            # Ainda tem cliente no pedaço (o atingido, ou outro que entrou
            # antes deste fechar): a próxima passada tenta de novo.
            logger.info("Pedaço %s ainda ocupado; fica para a próxima.", de_quem)
        except Exception:
            logger.exception("Fechar o pedaço %s falhou.", de_quem)
    return fechados


def fechar_esvaziadas(fornecedor=None):
    """Fecha as paradas `so_quem_ja_esta` que ficaram sem cliente ativo. Cada
    uma na sua transação, DEPOIS da transação de quem tirou o cliente: trava o
    Fornecedor (D3) e a parada, e RECONFERE na linha travada — o dono que
    devolveu a linha ao roteiro no meio já tirou a marca, e a parada fica
    (revisor de agenda). A que o roteiro gerou e cuja linha saiu fecha com
    `fechada_pelo_roteiro` (a linha que volta a reabre, T-023); a soltada da
    linha ou a do *"Só por um período"* fecha como fechada à mão. Idempotente: o
    horizonte diário e a expiração do Pix chamam também. A que falhar vai para o
    log de erro e não segura as outras."""
    vazias = ParadaMovel.objects.filter(so_quem_ja_esta=True, ativa=True)
    if fornecedor is not None:
        vazias = vazias.filter(fornecedor=fornecedor)
    fechadas = 0
    for parada_id, fornecedor_id in list(vazias.values_list("pk", "fornecedor_id")):
        try:
            with transaction.atomic():
                Fornecedor.objects.select_for_update().get(pk=fornecedor_id)
                atual = ParadaMovel.objects.select_for_update(of=("self",)).select_related("origem_padrao").get(pk=parada_id)
                if not (atual.so_quem_ja_esta and atual.ativa) or reservados_na(atual):
                    continue
                atual.fechada_pelo_roteiro = atual.origem_padrao is not None and not atual.origem_padrao.ativo
                editar_parada(atual, ativa=False)  # zera `so_quem_ja_esta`
                fechadas += 1
        except Exception:
            logger.exception("Fechar a parada esvaziada %s (G122 b) falhou.", parada_id)
    return fechadas


def reservados_na(parada):
    return parada.agendamentos.filter(status__in=STATUS_ATIVOS).count()
