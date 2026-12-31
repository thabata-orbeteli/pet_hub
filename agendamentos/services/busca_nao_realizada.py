"""Busca do taxi dog não realizada — o tutor não desceu (G63, T-032).

`cancelamentos.md` §4.4 · `notificacoes.md` §5.12, §10 · `docs/arch/telas.md`
§17.11.13 · mocks `taxi-dog.html` X6, X8, X9 (o cartão do dono) e
`tutor-agendamentos.html` I1–I3 (a página do tutor).

**1. Só se marca com prova** — as quatro, no ato, com as linhas travadas:

- `CHEGOU`: o *"Cheguei"* do motorista em todas as paradas do grupo;
- o *"desça"* enviado: a `MensagemEnviada` `CHAMADA_TAXI` da busca, não suprimida;
- a tentativa de contato: uma `TentativaContato` numa parada do grupo;
- a tolerância vencida: `chegada + TOLERANCIA_ESPERA_MINUTOS`.

O **grupo** é o da tela do motorista (`motorista_taxi_dog._grupos`): as paradas
seguidas da mesma reserva na mesma ida — o mesmo endereço, o mesmo tutor.

**2. A reserva não cai na hora.** A marca vira uma `BuscaNaoRealizada` com o prazo
de resposta congelado (`BUSCA_NAO_REALIZADA_PRAZO_MINUTOS`), e um evento
`PASSO_TAXI_DOG` (`passo = BUSCA_NAO_REALIZADA`, com as provas) em cada pet: é a
evidência da contestação (§6.3) e o que o motor de notificações lê para mandar o
aviso ao tutor (`TipoMensagem.BUSCA_NAO_FEITA`, faixa 1). O tutor responde:

- *"Pode voltar para buscar"* → o pet shop decide: *"Mandar o motorista de novo"*
  (paradas novas no fim da mesma ida — o *"A caminho"* manda o *"desça"* de novo) ou
  *"Não consigo voltar"* (aviso de novo ao tutor, faixa 2, com as opções que sobram);
- *"Remarcar com taxi dog"* → a reserva original **encerra** e o tutor faz uma
  **compra nova** com o carrinho pré-preenchido; a nova guarda `originada_de`;
- *"Remarcar sem taxi dog"* → a remarcação da tela do tutor (T-033) — fora daqui.

Sem resposta no prazo, a varredura grava `SEM_RESPOSTA`, e vale o não
comparecimento de sempre: fim do bloco + 15 min (`cancelamentos.md` §4.1) —
**a busca não antecipa o prazo do cliente** (§4.17).

**O dinheiro não passa por aqui** (`docs/produto.md`, *Modelo de receita*): no MVP o
pet shop fica com o taxi dog e devolve os serviços pelo Pix, fora da plataforma. O
que se grava é status, origem e antecedência — e a marca do desfecho no evento.

**Lock:** Reserva → Busca → Viagem → Paradas → Agendamento, a ordem da remarcação
(Pet → Reserva → … → Agendamento) sem o pet: nada aqui cria horário.
"""

import dataclasses
import datetime
import logging
from collections import defaultdict

from django.db import transaction

from agendamentos.models import (
    Agendamento,
    AgendamentoEvento,
    AtorTipo,
    BuscaNaoRealizada,
    MotivoCancelamento,
    Origem,
    ParadaTaxiDog,
    Reserva,
    SentidoViagem,
    StatusAgendamento,
    TentativaContato,
    TipoEvento,
    ViagemTaxiDog,
)
from agendamentos.services.eventos import TransicaoInvalida, novo_toque, registrar_evento, transicionar
from agendamentos.services.motorista_taxi_dog import PassoTaxiDog, _grupos, ja_na_volta
from agendamentos.services.taxi_dog import STATUS_FORA_DA_VIAGEM, incluir_parada
from nucleo.parametros import parametro
from nucleo.tempo import agora, hoje_parede, hora_parede
from notificacoes.models import MensagemEnviada, StatusEntrega, TipoMensagem

logger = logging.getLogger(__name__)

# O template do *"desça"* da busca — `notificacoes.services.TEMPLATE_CHAMADA_TAXI["IDA"]`.
# Repetido aqui de propósito: `notificacoes.services` importa deste app.
TEMPLATE_DESCA_DA_BUSCA = "CHAMADA_TAXI_BUSCA"

# A marca do desfecho nos `dados` do `CANCELADO` do *"Remarcar com taxi dog"*: é
# o que separa este encerramento (serviços de volta integralmente, taxi dog com o
# pet shop) de um cancelamento comum do tutor, que tem a retenção do §3.
DESFECHO_REMARCOU_COM_TAXI_DOG = "BUSCA_NAO_REALIZADA_REMARCOU_COM_TAXI_DOG"

# O *"Remarcar sem taxi dog"* (G132 (b), T-096) não cancela nada: os pets são
# remarcados e a reserva ganha `taxi_dog_encerrado_em`. A marca só nomeia o desfecho
# do taxi dog (`DesfechoDoTaxiDog`): inteiro com o pet shop.
DESFECHO_REMARCOU_SEM_TAXI_DOG = "BUSCA_NAO_REALIZADA_REMARCOU_SEM_TAXI_DOG"

# A marca do *"Problema nosso"* (X6, `cancelamentos.md` §4.4 item 3) nos `dados` de cada
# `CANCELADO`: a busca não aconteceu por culpa do pet shop — cancelamento pelo
# fornecedor (§5), origem `FORNECEDOR`, o Pix volta inteiro (serviços e taxi dog).
DESFECHO_PROBLEMA_NOSSO = "BUSCA_PROBLEMA_NOSSO"

# Os motivos que o *"Problema nosso"* oferece (X6): os da lista fechada C7 (§5.2) que
# cabem numa busca — o carro e quem dirige —, e o `OUTRO` com texto.
MOTIVOS_DO_PROBLEMA_NOSSO = (
    MotivoCancelamento.PROBLEMA_NO_VEICULO,
    MotivoCancelamento.FALTA_DE_PROFISSIONAL,
    MotivoCancelamento.OUTRO,
)

# O que o tutor ainda pode escolher em cada estado (I1 e I3).
_PODE_REMARCAR = (BuscaNaoRealizada.Estado.AGUARDANDO, BuscaNaoRealizada.Estado.VOLTA_RECUSADA)


class BuscaRecusada(Exception):
    """A ação não vale mais — a mensagem vai para a tela como está (§10.6)."""


# ─── as provas ───


@dataclasses.dataclass(frozen=True, slots=True)
class Provas:
    """As quatro provas do §4.4, regra 1. Cada uma é o horário dela, ou `None`."""

    chegada: datetime.datetime | None
    desca: datetime.datetime | None  # quando a mensagem "desça" saiu (o log)
    desca_status: str | None
    tentativa: datetime.datetime | None  # a primeira ligação do pet shop
    espera_ate: datetime.datetime | None  # chegada + tolerância
    momento: datetime.datetime

    @property
    def espera_vencida(self):
        return self.espera_ate is not None and self.espera_ate <= self.momento

    @property
    def completas(self):
        return all((self.chegada, self.desca, self.tentativa, self.espera_vencida))

    @property
    def falta(self):
        """O que falta, na ordem da tela (X6: *"Disponível às 13h45, depois de
        tentar contato"*). Lista vazia quando o botão pode existir."""
        faltas = []
        if self.chegada is None:
            faltas.append("o motorista marcar \"Cheguei\"")
        if self.desca is None:
            faltas.append("a mensagem \"desça\" sair")
        if self.tentativa is None:
            faltas.append("tentar contato")
        if self.chegada is not None and not self.espera_vencida:
            faltas.append(f"a espera de {parametro('TOLERANCIA_ESPERA_MINUTOS')} min, às {hora_parede(self.espera_ate)}")
        return faltas

    def como_dados(self, grupo=()):
        """A foto que vai para o evento e para a `BuscaNaoRealizada` (§6.3) — com os
        pets do grupo: a busca vale para eles, não para a reserva inteira (P3, um pet
        da mesma reserva pode ir noutra ida)."""
        return {
            "agendamentos": sorted(p.agendamento_id for p in grupo),
            "chegada": self.chegada.isoformat(),
            "desca_enviada": self.desca.isoformat(),
            "desca_status": self.desca_status,
            "tentativa_contato": self.tentativa.isoformat(),
            "espera_ate": self.espera_ate.isoformat(),
        }


def provas_do_grupo(grupo, momento=None):
    """As provas de um grupo de paradas da mesma reserva numa ida. Sem trava:
    a tela lê daqui, e `marcar_busca_nao_realizada` relê com as linhas travadas."""
    momento = momento or agora()
    chegadas = [p.chegada_real for p in grupo]
    chegada = min(chegadas) if chegadas and all(chegadas) else None
    agendamento_ids = {p.agendamento_id for p in grupo}
    desca = (
        MensagemEnviada.objects.filter(
            agendamento_id__in=agendamento_ids,
            tipo=TipoMensagem.CHAMADA_TAXI,
            template=TEMPLATE_DESCA_DA_BUSCA,
            enviada_em__isnull=False,
        )
        .exclude(status_entrega__in=(StatusEntrega.SUPRIMIDA, StatusEntrega.FALHOU))
        .order_by("enviada_em")
        .first()
    )
    tentativa = (
        TentativaContato.objects.filter(parada__in=[p.pk for p in grupo])
        .order_by("ligou_em")
        .values_list("ligou_em", flat=True)
        .first()
    )
    espera_ate = chegada + datetime.timedelta(minutes=parametro("TOLERANCIA_ESPERA_MINUTOS")) if chegada else None
    return Provas(
        chegada=chegada,
        desca=desca.enviada_em if desca else None,
        desca_status=desca.status_entrega if desca else None,
        tentativa=tentativa,
        espera_ate=espera_ate,
        momento=momento,
    )


def grupo_da_parada(paradas, parada_pk):
    """O grupo (paradas seguidas da mesma reserva) que contém a parada."""
    return next((g for g in _grupos(paradas) if any(p.pk == parada_pk for p in g)), None)


def _paradas_da_viagem(viagem, membro=None, *, travar=False):
    consulta = ParadaTaxiDog.objects.para(membro) if membro is not None else ParadaTaxiDog.objects.all()
    consulta = (
        consulta.filter(viagem=viagem)
        .exclude(agendamento__status__in=STATUS_FORA_DA_VIAGEM)
        .select_related("agendamento__pet", "agendamento__reserva__cliente")
        .order_by("ordem", "id")
    )
    if travar:
        consulta = consulta.select_for_update(of=("self",))
    return list(consulta)


# ─── o pet shop ───


@transaction.atomic
def marcar_busca_nao_realizada(membro, parada_uuid, momento=None):
    """*"Busca não realizada"* (X6, estado 2, depois da confirmação). Só com as
    quatro provas, relidas com as linhas travadas: a tela pode ter sido aberta
    antes de uma delas valer, ou outra aba já ter marcado."""
    momento = momento or agora()
    alvo = ParadaTaxiDog.objects.para(membro).select_related("viagem").get(uuid=parada_uuid)
    reserva = Reserva.objects.para(membro).select_for_update(of=("self",)).get(pk=alvo.agendamento.reserva_id)
    viagem = ViagemTaxiDog.objects.para(membro).select_for_update(of=("self",)).get(pk=alvo.viagem_id)
    if BuscaNaoRealizada.objects.filter(reserva=reserva, viagem=viagem).exists():
        raise BuscaRecusada("A busca não realizada já foi marcada.")
    if not reserva.taxi_dog_vale:
        raise BuscaRecusada(_REMARCOU_SEM_TAXI_DOG)
    if viagem.sentido != SentidoViagem.IDA:
        raise BuscaRecusada("Busca não realizada é da ida. Na entrega, o motorista volta depois.")
    if viagem.data != hoje_parede():
        raise BuscaRecusada("Esta viagem não é de hoje.")
    grupo = grupo_da_parada(_paradas_da_viagem(viagem, membro, travar=True), alvo.pk)
    if grupo is None:
        raise BuscaRecusada("Este pet não está mais na viagem.")
    if any(p.saida_real for p in grupo):
        raise BuscaRecusada("O motorista já está com o pet.")
    provas = provas_do_grupo(grupo, momento)
    if not provas.completas:
        raise BuscaRecusada("Ainda falta: " + ", ".join(provas.falta) + ".")
    busca = BuscaNaoRealizada.objects.create(
        reserva=reserva,
        viagem=viagem,
        marcada_por=membro.user,
        marcada_em=momento,
        prazo_resposta=momento + datetime.timedelta(minutes=parametro("BUSCA_NAO_REALIZADA_PRAZO_MINUTOS")),
        provas=provas.como_dados(grupo),
    )
    _registrar_passo(busca, grupo, PassoTaxiDog.BUSCA_NAO_REALIZADA, membro.user, AtorTipo.FORNECEDOR, Origem.FORNECEDOR,
                     extra={"provas": busca.provas, "motivo": "TUTOR_NAO_DESCEU"})
    return busca


def _registrar_passo(busca, agendamentos_ou_grupo, passo, ator_user, ator_tipo, origem, extra=None):
    """Um evento `PASSO_TAXI_DOG` por pet — o log de quem fez o quê (§3.7.5)."""
    for item in agendamentos_ou_grupo:
        agendamento = getattr(item, "agendamento", item)
        dados = {"passo": passo, "busca": str(busca.uuid), "viagem": str(busca.viagem.uuid), "sentido": SentidoViagem.IDA}
        dados.update(extra or {})
        registrar_evento(
            agendamento,
            TipoEvento.PASSO_TAXI_DOG,
            ator_user=ator_user,
            ator_tipo=ator_tipo,
            origem=origem,
            dados=dados,
        )


def _busca_do_membro(membro, busca_uuid):
    """A busca do escopo do membro (§16.1 — de outra empresa é `DoesNotExist`),
    travada depois da reserva."""
    busca = BuscaNaoRealizada.objects.para(membro).get(uuid=busca_uuid)
    Reserva.objects.select_for_update(of=("self",)).get(pk=busca.reserva_id)
    return BuscaNaoRealizada.objects.select_for_update(of=("self",)).select_related("viagem").get(pk=busca.pk)


def _ativos(busca):
    """Os pets DESTA busca ainda na agenda, travados em `(inicio, id)` — depois da
    reserva, da busca e da viagem (§10.7): a ausência declarada na fila ao mesmo
    tempo espera aqui, e o status é relido."""
    ids = busca.provas.get("agendamentos") or []
    return list(
        Agendamento.objects.select_for_update(of=("self",))
        .filter(pk__in=ids, status=StatusAgendamento.AGENDADO)
        .select_related("pet")
        .order_by("inicio", "id")
    )


@transaction.atomic
def mandar_de_novo(membro, busca_uuid, momento=None):
    """*"Mandar o motorista de novo"* (X6, estado 4) — só depois de o tutor pedir,
    e é opção do pet shop, não obrigação. Os pets entram de novo no fim da mesma
    ida (como a nova tentativa da entrega, X7): paradas novas, sem apagar as da
    primeira busca, que são prova. O *"A caminho"* delas manda o *"desça"* de novo."""
    momento = momento or agora()
    busca = _busca_do_membro(membro, busca_uuid)
    if busca.estado != BuscaNaoRealizada.Estado.PEDIU_VOLTA:
        raise BuscaRecusada("O tutor não está esperando nova busca.")
    viagem = ViagemTaxiDog.objects.select_for_update(of=("self",)).get(pk=busca.viagem_id)
    ativos = _ativos(busca)
    if not ativos:
        raise BuscaRecusada("Nenhum pet desta reserva está mais na agenda.")
    ultima = viagem.paradas.order_by("-ordem").values_list("ordem", flat=True).first() or 0
    for posicao, agendamento in enumerate(ativos, start=1):
        incluir_parada(
            viagem,
            agendamento,
            ordem=ultima + posicao,
            janela_inicio=viagem.janela_inicio,
            janela_fim=viagem.janela_fim,
        )
    busca.estado = BuscaNaoRealizada.Estado.VOLTA_ACEITA
    busca.decidida_em = momento
    busca.save(update_fields=["estado", "decidida_em", "atualizado_em"])
    _registrar_passo(busca, ativos, PassoTaxiDog.NOVA_BUSCA, membro.user, AtorTipo.FORNECEDOR, Origem.FORNECEDOR)
    return busca


@transaction.atomic
def nao_consigo_voltar(membro, busca_uuid, momento=None):
    """*"Não consigo voltar"* (X6, estado 4): o tutor recebe as opções que sobram
    (I3) — o motor lê o evento e manda a faixa 2 do `BUSCA_NAO_FEITA`."""
    momento = momento or agora()
    busca = _busca_do_membro(membro, busca_uuid)
    if busca.estado != BuscaNaoRealizada.Estado.PEDIU_VOLTA:
        raise BuscaRecusada("O tutor não está esperando nova busca.")
    busca.estado = BuscaNaoRealizada.Estado.VOLTA_RECUSADA
    busca.decidida_em = momento
    busca.save(update_fields=["estado", "decidida_em", "atualizado_em"])
    _registrar_passo(
        busca, _ativos(busca), PassoTaxiDog.VOLTA_RECUSADA, membro.user, AtorTipo.FORNECEDOR, Origem.FORNECEDOR
    )
    return busca


# ─── o tutor ───


def prazo_vencido(busca, momento=None):
    """O prazo é lido do relógio (como o do Pix na tela, T-067): a varredura grava
    `SEM_RESPOSTA` depois, mas a página não espera por ela."""
    return busca.prazo_resposta <= (momento or agora())


def opcoes_do_tutor(busca, momento=None):
    """O que a página mostra (I1, I3): `pode_voltar` só no primeiro aviso e no
    prazo; remarcar com taxi dog no prazo, ou depois de o pet shop não conseguir
    voltar — enquanto o pet ainda está na agenda."""
    momento = momento or agora()
    estado = busca.estado
    aguardando = estado == BuscaNaoRealizada.Estado.AGUARDANDO and not prazo_vencido(busca, momento)
    # Depois de "Não consigo voltar" (I3) não há os 15 min, mas a saída fecha no
    # prazo de sempre do não comparecimento (fim + 15, `cancelamentos.md` §4.1): a
    # partir dali vale a ausência, nunca uma corrida entre as duas.
    recusada = estado == BuscaNaoRealizada.Estado.VOLTA_RECUSADA and momento < _prazo_do_cliente(busca)
    if (aguardando or recusada) and busca_encerrada(busca):
        aguardando = recusada = False
    return {
        "pode_voltar": aguardando,
        "remarcar_com_taxi_dog": aguardando or recusada,
        # G132 (b) — a mesma janela; se há horário é a tela de remarcar quem diz.
        "remarcar_sem_taxi_dog": aguardando or recusada,
    }


def _conferir_pet_a_buscar(busca):
    """Relido com a reserva travada: toda porta que cancela (*"Problema nosso"*, *"Fechar
    o dia"*, o tutor) a trava antes. O Pix ainda não confirmado não tira o pet."""
    if not Agendamento.objects.filter(
        pk__in=busca.provas.get("agendamentos") or [],
        status__in=(StatusAgendamento.AGUARDANDO_PAGAMENTO, StatusAgendamento.AGENDADO),
    ).exists():
        raise BuscaRecusada("Não há mais pet desta busca para o motorista buscar.")


def busca_encerrada(busca):
    """Todos os pets da busca saíram por cancelamento, sem o tutor ter remarcado por
    ela: não há mais o que responder nem motorista a esperar. O estado da busca não
    muda — é o que o tutor respondeu."""
    if busca.estado in (
        BuscaNaoRealizada.Estado.REMARCOU_COM_TAXI_DOG,
        BuscaNaoRealizada.Estado.REMARCOU_SEM_TAXI_DOG,
    ):
        return False
    return (
        not Agendamento.objects.filter(pk__in=busca.provas.get("agendamentos") or [])
        .exclude(status__in=(StatusAgendamento.CANCELADO, StatusAgendamento.EXPIRADO))
        .exists()
    )


def _prazo_do_cliente(busca):
    """Fim do bloco COMBINADO + tolerância, do primeiro pet da busca (§4.1, §4.17)."""
    from agendamentos.services.fila_do_dia import prazo_do_cliente

    primeiro = (
        Agendamento.objects.filter(pk__in=busca.provas.get("agendamentos") or [])
        .order_by("fim", "id")
        .first()
    )
    return prazo_do_cliente(primeiro) if primeiro else busca.prazo_resposta


def _busca_do_tutor(perfil, busca_uuid):
    busca = BuscaNaoRealizada.objects.filter(uuid=busca_uuid, reserva__cliente=perfil).first()
    if busca is None:
        raise BuscaNaoRealizada.DoesNotExist
    Reserva.objects.select_for_update(of=("self",)).get(pk=busca.reserva_id)
    return BuscaNaoRealizada.objects.select_for_update(of=("self",)).select_related("reserva", "viagem").get(pk=busca.pk)


@transaction.atomic
def pedir_volta(perfil, busca_uuid, momento=None):
    """*"Pode voltar para buscar"* (I1 → I2): é um pedido, não uma garantia."""
    momento = momento or agora()
    busca = _busca_do_tutor(perfil, busca_uuid)
    _conferir_pet_a_buscar(busca)
    if not opcoes_do_tutor(busca, momento)["pode_voltar"]:
        raise BuscaRecusada("O prazo para responder acabou.")
    busca.estado = BuscaNaoRealizada.Estado.PEDIU_VOLTA
    busca.respondida_em = momento
    busca.save(update_fields=["estado", "respondida_em", "atualizado_em"])
    _registrar_passo(
        busca, _ativos(busca), PassoTaxiDog.PEDIU_VOLTA, perfil.user, AtorTipo.CLIENTE, Origem.CLIENTE
    )
    return busca


def remarcar_com_taxi_dog(perfil, busca_uuid, momento=None):
    """*"Remarcar com taxi dog"* (I1, I3): a reserva original **encerra** — os
    pets ainda na agenda vão a `CANCELADO` (ator e origem `CLIENTE`, com a marca do
    desfecho) — e o tutor faz uma compra nova, com o carrinho pré-preenchido (a
    view). Não consome remarcação tardia: não é remarcação, é compra nova
    (`cancelamentos.md` §4.4). Devolve a busca e os agendamentos encerrados.

    Depois do commit, os pets saem da volta de hoje, e a que ficou vazia se desfaz
    (G159 (s)); a parada da busca que falhou fica, é prova."""
    from agendamentos.services.taxi_dog import tirar_das_viagens

    busca, encerrados = _remarcar_com_taxi_dog(perfil, busca_uuid, momento or agora())
    tirar_das_viagens(encerrados, depois_de="do remarcar com taxi dog", prova_esperada=True)
    return busca, encerrados


@transaction.atomic
def _remarcar_com_taxi_dog(perfil, busca_uuid, momento):
    """O corpo do `remarcar_com_taxi_dog`, numa transação só."""
    busca = _busca_do_tutor(perfil, busca_uuid)
    _conferir_pet_a_buscar(busca)
    if not opcoes_do_tutor(busca, momento)["remarcar_com_taxi_dog"]:
        raise BuscaRecusada("O prazo para responder acabou.")
    ativos = _ativos(busca)
    if not ativos:
        raise BuscaRecusada("Esta reserva não tem mais pet na agenda.")
    if momento >= _prazo_do_cliente(busca):
        raise BuscaRecusada("O prazo para responder acabou.")
    toque = novo_toque()  # T-073: uma linha no "Devolver pelo Pix"
    for agendamento in ativos:
        transicionar(
            agendamento,
            StatusAgendamento.CANCELADO,
            ator_user=perfil.user,
            ator_tipo=AtorTipo.CLIENTE,
            origem=Origem.CLIENTE,
            dados={"desfecho": DESFECHO_REMARCOU_COM_TAXI_DOG, "busca": str(busca.uuid), "toque": toque},
        )
    busca.estado = BuscaNaoRealizada.Estado.REMARCOU_COM_TAXI_DOG
    busca.respondida_em = momento
    busca.save(update_fields=["estado", "respondida_em", "atualizado_em"])
    return busca, ativos


def remarcar_sem_taxi_dog(perfil, busca_uuid, inicio, momento=None):
    """*"Remarcar sem taxi dog"* (I1, I3 · `cancelamentos.md` §4.4): uma remarcação
    normal — os mesmos pets, serviços e preço, para `inicio` —, e o tutor leva os pets
    à loja. O taxi dog de hoje fica com o pet shop: a reserva ganha
    `taxi_dog_encerrado_em`, e nada é devolvido. Origem `CLIENTE`: em cima da hora
    **consome 1 das 2** remarcações tardias (§2.4), pela régua do motor.

    Numa transação só: encerrar o taxi dog, mover e responder a busca — ou nada.
    Lock: Pet → Reserva → Busca, e o motor da remarcação segue a dele (Pet → Reserva
    → Parada/Prof → Agendamento, §10.9), com as duas primeiras já na mão. Depois do
    commit, as paradas sem história saem das viagens (a da busca que falhou fica,
    é prova) e a rede da remarcação fecha o que ficou vazio."""
    from agendamentos.services.remarcar_pelo_tutor import mover_para
    from agendamentos.services.reserva import HorarioOcupado, traduzindo_concorrencia

    momento = momento or agora()
    try:
        with traduzindo_concorrencia(), transaction.atomic():
            busca, reserva, movidos = _remarcar_sem_taxi_dog(perfil, busca_uuid, inicio, momento, mover_para)
    except HorarioOcupado as erro:  # §10.6 — o deadlock nas travas de fora também
        raise BuscaRecusada(str(erro)) from erro
    try:
        _depois_do_remarcar_sem_taxi_dog(reserva.fornecedor, movidos)
    except Exception:
        logger.exception("A rede depois do remarcar sem taxi dog falhou (reserva %s).", reserva.pk)
    return busca, movidos


def _remarcar_sem_taxi_dog(perfil, busca_uuid, inicio, momento, mover_para):
    """O corpo do `remarcar_sem_taxi_dog`, dentro da transação dele."""
    from pets.models import Pet

    reserva_id = (
        BuscaNaoRealizada.objects.filter(uuid=busca_uuid, reserva__cliente=perfil)
        .values_list("reserva_id", flat=True)
        .first()
    )
    if reserva_id is None:
        raise BuscaNaoRealizada.DoesNotExist
    pets = sorted(set(Agendamento.objects.filter(reserva_id=reserva_id).values_list("pet_id", flat=True)))
    list(Pet.objects.select_for_update().filter(pk__in=pets).order_by("pk").values_list("pk", flat=True))
    busca = _busca_do_tutor(perfil, busca_uuid)
    _conferir_pet_a_buscar(busca)
    if not opcoes_do_tutor(busca, momento)["remarcar_sem_taxi_dog"]:
        raise BuscaRecusada("O prazo para responder acabou.")
    reserva = busca.reserva
    _conferir_so_a_prova_da_busca(busca)
    reserva.taxi_dog_encerrado_em = momento
    reserva.save(update_fields=["taxi_dog_encerrado_em"])
    movidos = mover_para(reserva, inicio, ator_user=perfil.user, sem_taxi_dog=True)
    busca.estado = BuscaNaoRealizada.Estado.REMARCOU_SEM_TAXI_DOG
    busca.respondida_em = momento
    busca.save(update_fields=["estado", "respondida_em", "atualizado_em"])
    return busca, reserva, movidos


def _conferir_so_a_prova_da_busca(busca):
    """Viagens → Paradas da reserva, travadas (§10.9, a ordem do *"Problema nosso"*):
    a única parada com história pode ser a da busca que falhou (mesma ida, de antes da
    marca). Outra ida da reserva (P3) com *"Cheguei"*, ligação ou *"Com o pet"* quer
    dizer que o motorista está lá — remarcar agora largaria o pet na rota (§4.23)."""
    paradas = ParadaTaxiDog.objects.filter(agendamento__reserva_id=busca.reserva_id)
    viagens = sorted(set(paradas.values_list("viagem_id", flat=True)))
    list(ViagemTaxiDog.objects.select_for_update().filter(pk__in=viagens).order_by("pk").values_list("pk", flat=True))
    for parada in paradas.select_for_update(of=("self",)).order_by("pk"):
        da_busca = parada.viagem_id == busca.viagem_id and parada.criado_em <= busca.marcada_em
        if parada.saida_real is not None:
            raise BuscaRecusada(_JA_COM_O_PET_SHOP)
        if not da_busca and (parada.chegada_real is not None or parada.tentativas_contato.exists()):
            raise BuscaRecusada("O motorista já está numa busca desta reserva. Fale com o pet shop.")


def _depois_do_remarcar_sem_taxi_dog(fornecedor, movidos):
    """Sem desfazer a remarcação (§4.23): o pet sai da volta de hoje (e de qualquer
    parada sem história) e a rede da remarcação roda."""
    from agendamentos.services.remarcar_pelo_tutor import _depois_da_remarcacao
    from agendamentos.services.taxi_dog import tirar_das_viagens

    tirar_das_viagens(movidos, depois_de="do remarcar sem taxi dog", prova_esperada=True)
    _depois_da_remarcacao(fornecedor)


# ─── o motor de tempo ───


def vencer_buscas(momento=None):
    """A varredura do prazo: `AGUARDANDO` com o prazo passado vira `SEM_RESPOSTA`.
    Um `UPDATE` condicional — duas passadas concorrentes não brigam, e o tutor que
    respondeu no último segundo já tirou a linha do filtro."""
    momento = momento or agora()
    return BuscaNaoRealizada.objects.filter(
        estado=BuscaNaoRealizada.Estado.AGUARDANDO, prazo_resposta__lte=momento
    ).update(estado=BuscaNaoRealizada.Estado.SEM_RESPOSTA, atualizado_em=momento)


def tarefa_de_vencer_buscas():
    """A porta do worker (`nucleo/worker.py`), a cada minuto."""
    return vencer_buscas()


# ─── a trava do não comparecimento (A81) ───


def ausencia_liberada_pelo_taxi_dog(agendamento, momento=None):
    """Com taxi dog, a ausência só se declara com a busca não realizada marcada —
    as quatro provas (`cancelamentos.md` §4.4). Sem ela, o pet shop não foi buscar,
    ou foi e não provou: o caso é do fornecedor (§4.4, itens 1 e 3), e um
    `NAO_COMPARECEU` com origem `CLIENTE` decidiria o dinheiro contra quem não
    faltou. Sem taxi dog, nada muda."""
    reserva = agendamento.reserva
    if not reserva.taxi_dog_vale:  # sem taxi dog, ou remarcou sem ele (G132 (b))
        return True
    momento = momento or agora()
    for busca in BuscaNaoRealizada.objects.filter(reserva_id=reserva.pk, provas__agendamentos__contains=[agendamento.pk]):
        estado = busca.estado
        if estado in (BuscaNaoRealizada.Estado.SEM_RESPOSTA, BuscaNaoRealizada.Estado.VOLTA_RECUSADA):
            return True
        if estado == BuscaNaoRealizada.Estado.AGUARDANDO and prazo_vencido(busca, momento):
            return True  # a varredura ainda não passou: o relógio decide
        if estado == BuscaNaoRealizada.Estado.VOLTA_ACEITA and _nova_busca_esperou(busca, agendamento, momento):
            return True
        # PEDIU_VOLTA: o tutor respondeu, e quem deve a decisão é o pet shop.
        # AGUARDANDO no prazo: o tutor ainda pode responder.
    return False


def _nova_busca_esperou(busca, agendamento, momento):
    """Depois de *"Mandar o motorista de novo"*, a ausência pede a prova da volta:
    a parada nova deste pet com *"Cheguei"* e a tolerância vencida."""
    chegada = (
        ParadaTaxiDog.objects.filter(
            viagem_id=busca.viagem_id,
            agendamento=agendamento,
            criado_em__gt=busca.marcada_em,
            chegada_real__isnull=False,
            saida_real__isnull=True,
        )
        .order_by("chegada_real")
        .values_list("chegada_real", flat=True)
        .first()
    )
    return chegada is not None and chegada + datetime.timedelta(
        minutes=parametro("TOLERANCIA_ESPERA_MINUTOS")
    ) <= momento


# ─── "Problema nosso" (X6, `cancelamentos.md` §4.4 item 3) ───

# O pet já está com o pet shop, ou já teve desfecho: a reserva é a unidade (o Pix é um
# só), e cancelar só os outros dividiria o Pix — a mesma regra do *"Fechar o dia"*.
_JA_COM_O_PET_SHOP = "O motorista já está com o pet, ou um pet desta reserva já foi atendido. Fale com o tutor."


_REMARCOU_SEM_TAXI_DOG = "O tutor remarcou sem taxi dog: não há mais busca nesta reserva."
_JA_REMARCOU = "O tutor já remarcou esta reserva."
_SEM_PET_NA_AGENDA = "Nenhum pet desta reserva está mais na agenda."


# Os pets que o *"Problema nosso"* cancela.
_AINDA_VAO = (StatusAgendamento.AGUARDANDO_PAGAMENTO, StatusAgendamento.AGENDADO)


def _pix_confirmado(agendamentos):
    return any(a.status == StatusAgendamento.AGENDADO for a in agendamentos)


def _o_pet_ja_foi(agendamento, paradas, na_volta):
    if agendamento.status in (StatusAgendamento.EM_ANDAMENTO, StatusAgendamento.CONCLUIDO, StatusAgendamento.NAO_COMPARECEU):
        return True
    if agendamento.status == StatusAgendamento.AGENDADO and agendamento.chegada_real is not None:
        return True
    if agendamento.pk in na_volta:
        return True
    return any(p.saida_real for p in paradas if p.agendamento_id == agendamento.pk)


def _recusa_do_problema_nosso(reserva, busca, paradas, agendamentos, na_volta):
    """Por que o *"Problema nosso"* não vale nesta reserva, ou `None`. A mesma régua no
    toque e no cartão: ele não oferece o que o toque recusaria (G159 (g) e (l)).
    `paradas` e `agendamentos`: os da reserva inteira, em qualquer viagem. `na_volta`:
    `motorista_taxi_dog.ja_na_volta`, para quando ninguém tocou nada na ida (G159 (u))."""
    if busca is not None and busca.estado in (
        BuscaNaoRealizada.Estado.REMARCOU_COM_TAXI_DOG,
        BuscaNaoRealizada.Estado.REMARCOU_SEM_TAXI_DOG,
    ):
        return _JA_REMARCOU
    # A busca de OUTRA ida da mesma reserva (P3) pode ter encerrado o taxi dog.
    if not reserva.taxi_dog_vale:
        return _REMARCOU_SEM_TAXI_DOG
    if not any(a.status in _AINDA_VAO for a in agendamentos):
        return _SEM_PET_NA_AGENDA
    if any(_o_pet_ja_foi(a, paradas, na_volta) for a in agendamentos):
        return _JA_COM_O_PET_SHOP
    return None


def problema_nosso(membro, parada_uuid, motivo, motivo_texto="", momento=None):
    """*"Cancelar a busca por problema nosso"* (X6): a busca não acontece por culpa do
    pet shop — sem motorista, carro quebrado. É **cancelamento pelo fornecedor**
    (§5): todos os pets da reserva que ainda vão saem da agenda, ator e origem
    `FORNECEDOR`, com o motivo da lista fechada (C7); o Pix volta inteiro — serviços
    e taxi dog — pelo pet shop, em até 24 horas (o cartão *"Devolver pelo Pix"*); o
    tutor recebe o *"Fornecedor cancelou"*; e conta na confiabilidade (§8).

    Só o dono (§16.2: o `OPERADOR` não mexe em dinheiro). Vale em qualquer estado do
    cartão, enquanto o tutor não remarcou e nenhum pet da reserva está com o pet shop.
    Devolve `(cancelados, pago)`: sem o Pix confirmado não há nada a devolver.

    Lock: Pet → Reserva → Busca → Viagens → Paradas → Agendamento — a do *"Fechar o
    dia"* e a do cancelamento do tutor (Pet → Reserva), com a da busca no meio."""
    from agendamentos.services.fechamento import conferir_motivo, FechamentoInvalido
    from agendamentos.services.pix_do_fornecedor import SoODono
    from contas.models import Membro

    if membro is None or membro.papel != Membro.Papel.DONO:
        raise SoODono
    if motivo not in MOTIVOS_DO_PROBLEMA_NOSSO:
        raise BuscaRecusada("Escolha o motivo.")
    try:
        texto = conferir_motivo(motivo, motivo_texto)
    except FechamentoInvalido as erro:
        raise BuscaRecusada(str(erro)) from None
    momento = momento or agora()
    alvo = ParadaTaxiDog.objects.para(membro).select_related("viagem").get(uuid=parada_uuid)
    if alvo.viagem.sentido != SentidoViagem.IDA:
        raise BuscaRecusada("“Problema nosso” é da busca. Na entrega, o motorista volta depois.")
    reserva_id = alvo.agendamento.reserva_id
    with transaction.atomic():
        pets = sorted(set(Agendamento.objects.filter(reserva_id=reserva_id).values_list("pet_id", flat=True)))
        from pets.models import Pet

        list(Pet.objects.select_for_update().filter(pk__in=pets).order_by("pk").values_list("pk", flat=True))
        reserva = Reserva.objects.select_for_update(of=("self",)).select_related("fornecedor").get(pk=reserva_id)
        busca = (
            BuscaNaoRealizada.objects.select_for_update(of=("self",))
            .filter(reserva=reserva, viagem_id=alvo.viagem_id)
            .first()
        )
        paradas = ParadaTaxiDog.objects.filter(agendamento__reserva=reserva)
        viagens = sorted(set(paradas.values_list("viagem_id", flat=True)))
        travadas = list(
            ViagemTaxiDog.objects.select_for_update().filter(pk__in=viagens).order_by("pk")
        )
        if any(v.pk == alvo.viagem_id and v.data != hoje_parede() for v in travadas):
            raise BuscaRecusada("Esta viagem não é de hoje.")
        paradas = list(paradas.select_for_update(of=("self",)).order_by("pk"))
        agendamentos = list(
            Agendamento.objects.select_for_update(of=("self",))
            .filter(reserva=reserva)
            .select_related("pet")
            .order_by("inicio", "id")
        )
        na_volta = ja_na_volta(AgendamentoEvento.objects.all(), [a.pk for a in agendamentos], hoje_parede())
        if recusa := _recusa_do_problema_nosso(reserva, busca, paradas, agendamentos, na_volta):
            raise BuscaRecusada(recusa)
        vivos = [a for a in agendamentos if a.status in _AINDA_VAO]
        pago = _pix_confirmado(vivos)  # antes de transicionar: o Pix é por reserva
        toque = novo_toque()
        try:
            for agendamento in vivos:  # já em (inicio, id), a ordem do §10.7
                dados = {
                    "desfecho": DESFECHO_PROBLEMA_NOSSO,
                    "retencao_percentual": 0,
                    "toque": toque,
                    "antecedencia_minutos": max(0, int((agendamento.inicio - momento).total_seconds() // 60)),
                }
                if reserva.taxi_dog and agendamento is vivos[-1]:
                    # O taxi dog sai com o último pet, inteiro de volta (§4.4 item 3).
                    dados["taxi_dog_retencao_percentual"] = 0
                transicionar(
                    agendamento,
                    StatusAgendamento.CANCELADO,
                    ator_user=membro.user,
                    ator_tipo=AtorTipo.FORNECEDOR,
                    origem=Origem.FORNECEDOR,
                    motivo=motivo,
                    motivo_texto=texto or None,
                    dados=dados,
                )
        except TransicaoInvalida as erro:
            raise BuscaRecusada("A reserva mudou agora. Confira a tela de novo.") from erro
    _depois_do_problema_nosso(reserva.fornecedor, vivos)
    return vivos, pago


def _depois_do_problema_nosso(fornecedor, cancelados):
    """Depois do commit, sem desfazer o cancelamento (§4.23): os pets saem das viagens
    ainda sem história (a parada com chegada fica, é prova), e a rede do
    cancelamento fecha o que ficou vazio — como o *"Fechar o dia"*."""
    from agendamentos.services.cancelamento import _depois_do_cancelamento
    from agendamentos.services.taxi_dog import tirar_das_viagens

    tirar_das_viagens(cancelados, depois_de="do problema nosso", prova_esperada=True)
    _depois_do_cancelamento(fornecedor)


def reservas_do_problema_nosso(reserva_ids):
    """As reservas canceladas pelo *"Problema nosso"* — o cartão da busca delas some:
    o que resta é a devolução, no cartão *"Devolver pelo Pix"*."""
    return set(
        AgendamentoEvento.objects.filter(
            agendamento__reserva_id__in=reserva_ids,
            tipo=TipoEvento.TRANSICAO,
            para_status=StatusAgendamento.CANCELADO,
            dados__desfecho=DESFECHO_PROBLEMA_NOSSO,
        ).values_list("agendamento__reserva_id", flat=True)
    )


# ─── o taxi dog segue o último pet ativo (G62, P6) ───


@dataclasses.dataclass(frozen=True, slots=True)
class DesfechoDoTaxiDog:
    """O que aconteceu com o taxi dog (`multiplos-pets.md` §3.5.1): enquanto houver
    pet ativo, ele **segue** (`segue = True`, sem desconto); quando o último sai, ele
    sai **com o mesmo desfecho** desse último — status, origem e antecedência. O
    dinheiro é o pet shop quem aplica no MVP (a regra fica no evento)."""

    segue: bool
    status: str | None = None
    origem: str | None = None
    antecedencia_minutos: int | None = None
    valor_centavos: int = 0
    # A marca do desfecho no evento (`dados.desfecho`): no *"Remarcar com taxi dog"*
    # o taxi dog fica INTEIRO com o pet shop e os serviços voltam inteiros — a escada
    # 0/25% do §3 NÃO se aplica, mesmo com a mesma origem e a mesma antecedência.
    marca: str | None = None

    @property
    def retido_inteiro(self):
        return self.marca in (DESFECHO_REMARCOU_COM_TAXI_DOG, DESFECHO_REMARCOU_SEM_TAXI_DOG)

    @property
    def incluso(self):
        """Taxi dog "Incluso" (valor 0): nada a reter nem a estornar."""
        return self.valor_centavos == 0


_TERMINAIS_DO_PET = (StatusAgendamento.CANCELADO, StatusAgendamento.NAO_COMPARECEU, StatusAgendamento.EXPIRADO)


def desfecho_do_taxi_dog(reserva):
    """`None` sem taxi dog. Com ele, `segue` enquanto algum pet não saiu da agenda
    por cancelamento, ausência ou expiração (concluído também conta como "a ida
    aconteceu"); senão, o desfecho é o do evento que tirou o ÚLTIMO pet."""
    if not reserva.taxi_dog:
        return None
    valor = reserva.taxi_dog_valor_centavos or 0
    if reserva.taxi_dog_encerrado_em is not None:
        # G132 (b): encerrado no "Remarcar sem taxi dog" — inteiro com o pet shop.
        return DesfechoDoTaxiDog(segue=False, valor_centavos=valor, marca=DESFECHO_REMARCOU_SEM_TAXI_DOG)
    agendamentos = list(reserva.agendamentos.all())
    if any(a.status not in _TERMINAIS_DO_PET for a in agendamentos):
        return DesfechoDoTaxiDog(segue=True, valor_centavos=valor)
    ultimo = (
        AgendamentoEvento.objects.filter(
            agendamento__reserva=reserva, tipo=TipoEvento.TRANSICAO, para_status__in=_TERMINAIS_DO_PET
        )
        .order_by("-criado_em", "-id")
        .first()
    )
    if ultimo is None:  # sem log não há desfecho a contar — falha barulhenta (§4.23)
        raise RuntimeError(f"Reserva {reserva.pk} sem pet ativo e sem evento que o tirou.")
    return DesfechoDoTaxiDog(
        segue=False,
        status=ultimo.para_status,
        origem=ultimo.origem,
        antecedencia_minutos=ultimo.dados.get("antecedencia_minutos"),
        valor_centavos=valor,
        marca=ultimo.dados.get("desfecho"),
    )


# ─── a leitura do cartão do dono (X6, X8, X9) ───

# Os estados do cartão, na ordem do X6.
ESPERANDO = "ESPERANDO"  # 1 · motorista chegou, contando a tolerância
VENCIDA = "VENCIDA"  # 2 · 15 min vencidos — "Busca não realizada" com as provas
MARCADA = "MARCADA"  # 3 e 4 · a busca foi marcada; o estado dela diz o resto


@dataclasses.dataclass(frozen=True, slots=True)
class Ligacao:
    uuid: str
    ligou_em: datetime.datetime
    resultado: str | None  # rótulo, ou None enquanto falta a resposta


@dataclasses.dataclass(frozen=True, slots=True)
class CartaoDaBusca:
    """Um cartão da busca no topo da montagem — o que o dono vê e pode tocar.
    Só o dono vê esta tela (§16.2), por isso o celular do tutor vem aqui."""

    estado: str
    parada_uuid: str
    pets: str  # "Thor e Mel"
    plural: bool
    tutor: str
    celular: str
    provas: Provas
    ligacoes: list
    minutos_de_espera: int
    busca: BuscaNaoRealizada | None
    taxi_dog_pago: bool = True  # False no "Incluso" (valor 0): o X6 não fala em devolver taxi dog
    pix_confirmado: bool = True  # False antes do "Recebi o Pix": o "Problema nosso" não promete devolução
    encerrada: bool = False  # `busca_encerrada`: os pets da busca saíram da agenda
    sem_taxi_dog: bool = False  # o tutor remarcou sem taxi dog pela busca de OUTRA ida (G159 (t))
    faltaram: str = ""  # "Thor e Mel": quem não compareceu, quando nenhum pet da busca ainda vai
    faltaram_plural: bool = False
    problema_nosso_recusa: str | None = None  # `_recusa_do_problema_nosso`: por que não é oferecido

    @property
    def ligacao_sem_resposta(self):
        return next((ligacao for ligacao in self.ligacoes if ligacao.resultado is None), None)

    @property
    def problema_nosso_motivo(self):
        """O motivo que o cartão mostra no lugar do *"Problema nosso"*. Sem pet na agenda, ou
        com a reserva remarcada por esta busca, o resto do cartão já diz."""
        recusa = self.problema_nosso_recusa
        return recusa if recusa in (_JA_COM_O_PET_SHOP, _REMARCOU_SEM_TAXI_DOG) else None

    @property
    def prazo_vencido(self):
        return self.busca is not None and prazo_vencido(self.busca, self.provas.momento)

    @property
    def remarcou_para(self):
        """O novo horário do *"Remarcar sem taxi dog"* — o primeiro pet da reserva
        ainda na agenda. `None` fora desse estado."""
        if self.busca is None or self.busca.estado != BuscaNaoRealizada.Estado.REMARCOU_SEM_TAXI_DOG:
            return None
        return (
            Agendamento.objects.filter(reserva_id=self.busca.reserva_id, status=StatusAgendamento.AGENDADO)
            .order_by("inicio")
            .values_list("inicio", flat=True)
            .first()
        )


def _primeiro_nome(usuario):
    """Primeiro nome, sem artigo (`marca-identidade.md` §7.2) — como a montagem."""
    return usuario.primeiro_nome_de_exibicao()


def _quem_faltou(busca, grupo):
    """As paradas de quem não compareceu, quando nenhum pet da busca ainda vai (G159 (t)).
    Vazia se o tutor remarcou sem taxi dog: o cartão já diz o que houve com esta busca."""
    if busca is None or busca.estado == BuscaNaoRealizada.Estado.REMARCOU_SEM_TAXI_DOG:
        return []
    if any(p.agendamento.status not in STATUS_FORA_DA_VIAGEM for p in grupo):
        return []
    return [p for p in grupo if p.agendamento.status == StatusAgendamento.NAO_COMPARECEU]


def _nomes(grupo):
    nomes = [p.agendamento.pet.nome for p in grupo]
    return nomes[0] if len(nomes) == 1 else ", ".join(nomes[:-1]) + " e " + nomes[-1]


def cartoes_da_busca(membro, fornecedor, dia, momento=None):
    """Os grupos da ida de HOJE que esperam alguém descer (motorista chegou e não
    saiu com o pet), e os de busca já marcada que ainda pedem algo de alguém.
    Outro dia: nada — a busca é do dia (`marcar_busca_nao_realizada` confere)."""
    momento = momento or agora()
    if dia != hoje_parede():
        return []
    viagens = list(
        ViagemTaxiDog.objects.para(membro).filter(fornecedor=fornecedor, data=dia, sentido=SentidoViagem.IDA)
    )
    buscas = {
        (b.reserva_id, b.viagem_id): b
        for b in BuscaNaoRealizada.objects.para(membro).filter(viagem__in=viagens).select_related("viagem")
    }
    # Da reserva inteira, como no `problema_nosso`: ele cancela também o pet de outra ida.
    reservas = set(ParadaTaxiDog.objects.filter(viagem__in=viagens).values_list("agendamento__reserva_id", flat=True))
    da_reserva, paradas_da_reserva = defaultdict(list), defaultdict(list)
    for agendamento in Agendamento.objects.para(membro).filter(reserva__in=reservas):
        da_reserva[agendamento.reserva_id].append(agendamento)
    for parada in ParadaTaxiDog.objects.para(membro).filter(agendamento__reserva__in=reservas).select_related("agendamento"):
        paradas_da_reserva[parada.agendamento.reserva_id].append(parada)
    na_volta = ja_na_volta(
        AgendamentoEvento.objects.para(membro), [a.pk for lista in da_reserva.values() for a in lista], dia
    )
    canceladas = reservas_do_problema_nosso(reservas)
    cartoes = []
    for viagem in viagens:
        paradas = list(
            ParadaTaxiDog.objects.para(membro)
            .filter(viagem=viagem)
            .select_related("agendamento__pet", "agendamento__reserva__cliente__user")
            .prefetch_related("tentativas_contato")
            .order_by("ordem", "id")
        )
        for grupo in _grupos(paradas):
            reserva = grupo[0].agendamento.reserva
            if reserva.pk in canceladas:
                continue
            busca = buscas.get((reserva.pk, viagem.pk))
            if busca is None and not reserva.taxi_dog_vale:
                continue  # remarcou sem taxi dog pela busca de outra ida (P3): nada a buscar
            vivos = [p for p in grupo if p.agendamento.status not in STATUS_FORA_DA_VIAGEM]
            if busca is None:
                if not vivos or not all(p.chegada_real for p in vivos) or any(p.saida_real for p in vivos):
                    continue
                grupo = vivos
            elif grupo[0].criado_em > busca.marcada_em:
                continue  # as paradas da nova busca são do motorista, não deste cartão
            provas = provas_do_grupo(grupo, momento)
            ligacoes = [
                Ligacao(str(t.uuid), t.ligou_em, t.get_resultado_display() if t.resultado else None)
                for p in grupo
                for t in p.tentativas_contato.all()
            ]
            if busca is not None:
                estado = MARCADA
            else:
                estado = VENCIDA if provas.espera_vencida else ESPERANDO
            faltaram = _quem_faltou(busca, grupo)
            cartoes.append(
                CartaoDaBusca(
                    estado=estado,
                    parada_uuid=str(grupo[0].uuid),
                    pets=_nomes(grupo),
                    plural=len(grupo) > 1,
                    tutor=_primeiro_nome(reserva.cliente.user),
                    celular=reserva.cliente.telefone,
                    provas=provas,
                    ligacoes=sorted(ligacoes, key=lambda ligacao: ligacao.ligou_em),
                    minutos_de_espera=max(0, int((momento - provas.chegada) // datetime.timedelta(minutes=1)))
                    if provas.chegada
                    else 0,
                    busca=busca,
                    taxi_dog_pago=bool(reserva.taxi_dog_valor_centavos),
                    pix_confirmado=_pix_confirmado(da_reserva[reserva.pk]),
                    encerrada=busca is not None and busca_encerrada(busca),
                    sem_taxi_dog=busca is not None
                    and busca.estado
                    not in (
                        BuscaNaoRealizada.Estado.REMARCOU_COM_TAXI_DOG,
                        BuscaNaoRealizada.Estado.REMARCOU_SEM_TAXI_DOG,
                    )
                    and not reserva.taxi_dog_vale,
                    faltaram=_nomes(faltaram) if faltaram else "",
                    faltaram_plural=len(faltaram) > 1,
                    problema_nosso_recusa=_recusa_do_problema_nosso(
                        reserva, busca, paradas_da_reserva[reserva.pk], da_reserva[reserva.pk], na_volta
                    ),
                )
            )
    return cartoes
