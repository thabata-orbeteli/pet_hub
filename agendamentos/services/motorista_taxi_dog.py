"""A tela do motorista do taxi dog — a leitura e os três toques (T-031).

`docs/arch/telas.md` §17.11.13 · mock `taxi-dog.html` X4, X5, X10, X11, X13–X15 ·
`notificacoes.md` §5.1, §5.2 · `docs/arch/modelagem-dados.md` §3.5.4, §3.7.7.

**Sem personalizar pela pessoa logada** (pendência 6): o login é o da empresa
(`OPERADOR` ou dono), e a tela não sabe quem está com o aparelho. Por isso a
leitura é por **viagem**, nunca por motorista: a lista é a das viagens do dia, e
quem está com o aparelho escolhe.

**Os toques** — `SAIU → A_CAMINHO → CHEGOU → COM_O_PET / ENTREGUE` (§5.1):

- *"A caminho"* grava `a_caminho_em` e o evento `PASSO_TAXI_DOG` com `passo =
  A_CAMINHO`. **Quem manda o *"desça"* é o motor de notificações** (T-088): ele
  lê o evento, e o evento é de um pet desta parada — por isso a chamada sai **só
  para os pets da viagem**, nunca para o endereço (§5.2);
- *"Cheguei"* grava `chegada_real` — o começo dos 15 min de tolerância (§8, N2);
- *"Com o pet"* (ida) e *"Entregue"* (volta) gravam `saida_real`.

Cada toque vale para o **grupo** da parada: as paradas seguidas, na mesma viagem,
da mesma reserva (o Thor e a Mel da Tata — `taxi-dog.html` X4, *"Parada 1 · Thor e
Mel"*). Elas têm o mesmo endereço, que é o snapshot da reserva (§3.8.4), e o
motorista toca uma vez. Pets de tutores diferentes no mesmo prédio são paradas
diferentes: cada uma tem o seu *"A caminho"*.

**Nada aqui mexe no status do agendamento** (§3.7.2): o pet que entra no carro
continua `AGENDADO`, e o *"Chegou"* da loja é da fila do dia (T-025).

*"Vai atrasar no trajeto?"* (+15/+30/+45) **só registra e mostra ao pet shop**,
na montagem das viagens — **sem mensagem ao tutor** (decisão da Thábata, 12/12/2026,
Dúvida 1 da T-031): não muda janela, *"desça"* nem previsão de retorno, e não copia
a régua do N5 do móvel. O log é um `PASSO_TAXI_DOG` com `passo = ATRASO` em cada pet
que o carro ainda não alcançou.

**Fora daqui, por tarefa:** a busca não realizada e o *"Ninguém em casa"* da
entrega (X6–X9, `notificacoes.md` §5.12, G63 — T-032).

Isolamento (§16.1): toda consulta passa por `.para(membro)`; a viagem de outra
empresa não existe para esta. O `OPERADOR` não vê valor (§16.2): os dataclasses
daqui só levam o que a tela mostra, nunca a `Reserva` nem o `Agendamento`.
"""

import dataclasses
import datetime
from itertools import groupby

from django.db import transaction
from django.db.models import Exists, OuterRef

from agendamentos.models import (
    AgendamentoEvento,
    BuscaNaoRealizada,
    AtorTipo,
    Origem,
    ParadaTaxiDog,
    SentidoViagem,
    TipoEvento,
    ViagemTaxiDog,
)
from agendamentos.services.eventos import registrar_evento
from agendamentos.services.taxi_dog import STATUS_FORA_DA_VIAGEM
from nucleo.tempo import agora, hoje_parede


class PassoTaxiDog:
    """`dados["passo"]` do evento `PASSO_TAXI_DOG` — os nomes do §5.1."""

    A_CAMINHO = "A_CAMINHO"
    CHEGOU = "CHEGOU"
    COM_O_PET = "COM_O_PET"
    ENTREGUE = "ENTREGUE"
    ATRASO = "ATRASO"  # "Vai atrasar no trajeto?" — sem mensagem ao tutor
    # A busca não realizada (G63, T-032 — `services.busca_nao_realizada`): a marca do
    # pet shop, com as provas; o pedido do tutor; e a decisão do pet shop sobre voltar.
    BUSCA_NAO_REALIZADA = "BUSCA_NAO_REALIZADA"
    PEDIU_VOLTA = "PEDIU_VOLTA"
    NOVA_BUSCA = "NOVA_BUSCA"
    VOLTA_RECUSADA = "VOLTA_RECUSADA"


# Os mesmos três botões da van (`deslize_da_fila.AJUSTES_DE_TRAJETO`, X4).
AJUSTES_DE_TRAJETO = (15, 30, 45)


class ToqueRecusado(Exception):
    """O toque não vale mais: outro aparelho andou a parada, a viagem é de outro
    dia, ou o passo de antes ainda não foi dado. A mensagem vai para a tela."""


# O estado da parada na tela, do primeiro toque ao último.
PENDENTE = "PENDENTE"
A_CAMINHO = "A_CAMINHO"
CHEGOU = "CHEGOU"
FEITA = "FEITA"


@dataclasses.dataclass(frozen=True, slots=True)
class ViagemNaLista:
    """Uma linha da lista *"Qual viagem este aparelho vai fazer?"* (X13, X14)."""

    uuid: str
    fornecedor: str
    sentido: str
    janela_inicio: datetime.datetime
    janela_fim: datetime.datetime
    veiculo_uuid: str
    veiculo: str
    placa: str
    motorista: str  # o escalado pelo dono — nunca quem está logado
    paradas: int  # grupos, como o motorista vê (X13: "3 paradas")
    feita: bool
    agora: bool

    @property
    def ida(self):
        return self.sentido == SentidoViagem.IDA


@dataclasses.dataclass(frozen=True, slots=True)
class ParadaNaTela:
    """Um grupo de paradas — o que o motorista toca uma vez (X4)."""

    uuid: str  # o da primeira parada do grupo: a URL do toque
    numero: int
    endereco: str
    pets: tuple
    estado: str
    chegada: datetime.datetime | None
    espera_minutos: int | None  # desde o "Cheguei", enquanto o pet não entrou
    telefone: str

    @property
    def nomes(self):
        """`Thor` · `Thor e Mel` · `Thor, Mel e Nina`."""
        if len(self.pets) == 1:
            return self.pets[0]
        return ", ".join(self.pets[:-1]) + " e " + self.pets[-1]


@dataclasses.dataclass(frozen=True, slots=True)
class ViagemNaTela:
    """A viagem em curso (X4, X10), com as paradas na ordem da rota."""

    uuid: str
    fornecedor: str
    sentido: str
    janela_inicio: datetime.datetime
    janela_fim: datetime.datetime
    veiculo: str
    placa: str
    hoje: bool
    paradas: tuple

    @property
    def ida(self):
        return self.sentido == SentidoViagem.IDA

    @property
    def pela_frente(self):
        """Há parada que o carro ainda não alcançou — só então "Vai atrasar"."""
        return any(p.estado in (PENDENTE, A_CAMINHO) for p in self.paradas)

    @property
    def pets(self):
        return sum(len(p.pets) for p in self.paradas)


def sem_as_da_busca(paradas):
    """Tira as paradas que uma busca não realizada já encerrou (G63, T-032): as da
    mesma reserva, na mesma ida, de antes da marca. O motorista seguiu a rota — elas
    ficam no banco como prova, mas não seguram a viagem em *"Cheguei"* nem se juntam
    às paradas da nova busca (*"Mandar o motorista de novo"*), e um toque nelas é
    recusado: o pet não é dado como embarcado depois de a busca ter falhado."""
    encerrada = BuscaNaoRealizada.objects.filter(
        viagem_id=OuterRef("viagem_id"),
        reserva_id=OuterRef("agendamento__reserva_id"),
        marcada_em__gte=OuterRef("criado_em"),
    )
    return paradas.exclude(Exists(encerrada))


def _paradas_vivas(viagem_ids, membro):
    """As paradas dos pets ainda na agenda, na ordem da rota. O pet cancelado,
    expirado ou que não compareceu sai da rota do motorista (A77 (b)), e a parada
    de uma busca não realizada também (`sem_as_da_busca`)."""
    return (
        sem_as_da_busca(ParadaTaxiDog.objects.para(membro))
        .filter(viagem_id__in=viagem_ids)
        .exclude(agendamento__status__in=STATUS_FORA_DA_VIAGEM)
        .select_related("agendamento__pet", "agendamento__reserva__cliente")
        .order_by("viagem_id", "ordem", "id")
    )


def _grupos(paradas):
    """As paradas seguidas da mesma reserva viram um grupo (o mesmo endereço,
    o mesmo tutor). Recebe as paradas de UMA viagem, na ordem."""
    return [list(g) for _, g in groupby(paradas, key=lambda p: p.agendamento.reserva_id)]


def _estado(grupo):
    """O estado do grupo é o do pet mais atrasado: o grupo só está feito quando
    todos estão. Um toque marca todos; o grupo misto só nasce quando o dono
    acrescenta um pet depois — e o botão do passo que falta o alcança."""
    if all(p.saida_real for p in grupo):
        return FEITA
    if all(p.chegada_real for p in grupo):
        return CHEGOU
    if all(p.a_caminho_em for p in grupo):
        return A_CAMINHO
    return PENDENTE


def _endereco(reserva):
    """`Av. Portugal, 1200 · ap 82` — rua, número e complemento do SNAPSHOT da
    reserva (§3.8.4): é o que o motorista precisa na porta."""
    if not reserva.endereco_logradouro:
        return ""
    rua = f"{reserva.endereco_logradouro}, {reserva.endereco_numero}"
    return f"{rua} · {reserva.endereco_complemento}" if reserva.endereco_complemento else rua


def viagens_do_dia(membro, dia=None):
    """As viagens do dia de todas as unidades que o membro alcança, pela janela.

    *"Feita"*: todas as paradas com saída. *"Agora"*: a primeira viagem ainda não
    feita de cada carro cuja janela já começou — a que o motorista está fazendo."""
    dia = dia or hoje_parede()
    viagens = list(
        ViagemTaxiDog.objects.para(membro)
        .filter(data=dia)
        .select_related("fornecedor", "veiculo", "motorista")
        .order_by("janela_inicio", "ordem", "id")
    )
    paradas = list(_paradas_vivas([v.pk for v in viagens], membro))
    momento = agora()
    em_curso = set()  # carros que já têm uma viagem "Agora"
    linhas = []
    for viagem in viagens:
        grupos = _grupos([p for p in paradas if p.viagem_id == viagem.pk])
        feita = bool(grupos) and all(_estado(g) == FEITA for g in grupos)
        ja_comecou = viagem.janela_inicio <= momento or any(_estado(g) != PENDENTE for g in grupos)
        e_agora = not feita and ja_comecou and viagem.veiculo_id not in em_curso
        if e_agora:
            em_curso.add(viagem.veiculo_id)
        linhas.append(
            ViagemNaLista(
                uuid=str(viagem.uuid),
                fornecedor=viagem.fornecedor.nome,
                sentido=viagem.sentido,
                janela_inicio=viagem.janela_inicio,
                janela_fim=viagem.janela_fim,
                veiculo_uuid=str(viagem.veiculo.uuid),
                veiculo=viagem.veiculo.apelido,
                placa=viagem.veiculo.placa,
                motorista=viagem.motorista.nome,
                paradas=len(grupos),
                feita=feita,
                agora=e_agora,
            )
        )
    return linhas


def proxima_viagem_do_carro(membro, veiculo_uuid, dia=None):
    """*"Na próxima viagem do mesmo carro, ela já vem aberta"* (X13): a primeira
    viagem do dia deste carro que ainda não está feita, ou `None`."""
    for linha in viagens_do_dia(membro, dia):
        if linha.veiculo_uuid == str(veiculo_uuid) and not linha.feita:
            return linha.uuid
    return None


def viagem_na_tela(membro, viagem_uuid):
    """A viagem em curso; de outra empresa, `ViagemTaxiDog.DoesNotExist` (a view
    responde 404)."""
    viagem = (
        ViagemTaxiDog.objects.para(membro)
        .select_related("fornecedor", "veiculo")
        .get(uuid=viagem_uuid)
    )
    momento = agora()
    paradas = []
    for numero, grupo in enumerate(_grupos(list(_paradas_vivas([viagem.pk], membro))), start=1):
        reserva = grupo[0].agendamento.reserva
        estado = _estado(grupo)
        chegada = max((p.chegada_real for p in grupo if p.chegada_real), default=None)
        paradas.append(
            ParadaNaTela(
                uuid=str(grupo[0].uuid),
                numero=numero,
                endereco=_endereco(reserva),
                pets=tuple(p.agendamento.pet.nome for p in grupo),
                estado=estado,
                chegada=chegada,
                espera_minutos=(
                    max(0, int((momento - chegada).total_seconds() // 60)) if estado == CHEGOU else None
                ),
                telefone=reserva.cliente.telefone,
            )
        )
    return ViagemNaTela(
        uuid=str(viagem.uuid),
        fornecedor=viagem.fornecedor.nome,
        sentido=viagem.sentido,
        janela_inicio=viagem.janela_inicio,
        janela_fim=viagem.janela_fim,
        veiculo=viagem.veiculo.apelido,
        placa=viagem.veiculo.placa,
        hoje=viagem.data == hoje_parede(),
        paradas=tuple(paradas),
    )


# ─── os toques ───

# (coluna que o toque grava, coluna que precisa estar gravada antes, a mensagem
# de quando o passo de antes falta)
_A_CAMINHO = ("a_caminho_em", None, "")
_CHEGOU = ("chegada_real", "a_caminho_em", "Toque em “A caminho” antes de “Cheguei”.")
_SAIDA = ("saida_real", "chegada_real", "Toque em “Cheguei” antes.")


@transaction.atomic
def _tocar(membro, parada_uuid, coluna, antes, falta, passo_de, momento):
    """Trava a viagem e depois as paradas do grupo (a mesma ordem das portas da
    montagem, `services.taxi_dog.adicionar_pet`: viagem primeiro) e grava o
    horário do servidor — nunca um horário digitado (§3.7.7). Dois aparelhos na
    mesma viagem: o segundo toque relê a parada travada e é recusado com
    mensagem, sem 500 e sem segundo evento (§10.6)."""
    momento = momento or agora()
    # De outra empresa, ou a parada sumiu: `DoesNotExist`, e a view responde 404.
    alvo = ParadaTaxiDog.objects.para(membro).get(uuid=parada_uuid)
    viagem = ViagemTaxiDog.objects.para(membro).select_for_update(of=("self",)).get(pk=alvo.viagem_id)
    if viagem.data != hoje_parede():
        raise ToqueRecusado("Esta viagem não é de hoje.")
    travadas = list(
        sem_as_da_busca(ParadaTaxiDog.objects.para(membro))
        .filter(viagem=viagem)
        .exclude(agendamento__status__in=STATUS_FORA_DA_VIAGEM)
        .select_for_update(of=("self",))
        .select_related("agendamento__pet")
        .order_by("ordem", "id")
    )
    grupo = next((g for g in _grupos(travadas) if any(p.pk == alvo.pk for p in g)), None)
    if grupo is None:  # o pet saiu da agenda entre a tela e o toque
        raise ToqueRecusado("Este pet não está mais na viagem.")
    # O toque marca quem do grupo ainda não deu este passo: o pet que entrou no
    # grupo depois (o dono acrescentou a Mel com o Thor já "A caminho") é
    # alcançado pelo mesmo botão, e o grupo nunca trava entre dois estados.
    pendentes = [p for p in grupo if not getattr(p, coluna)]
    if not pendentes:
        raise ToqueRecusado("Esta parada já andou. Confira a tela de novo.")
    if antes and not all(getattr(p, antes) for p in pendentes):
        raise ToqueRecusado(falta)
    passo = passo_de(viagem)
    for parada in pendentes:
        setattr(parada, coluna, momento)
        parada.save(update_fields=[coluna, "atualizado_em"])
        dados = {"passo": passo, "parada": str(parada.uuid), "viagem": str(viagem.uuid), "sentido": viagem.sentido}
        if passo == PassoTaxiDog.A_CAMINHO:
            dados["vez"] = _vez_da_chamada(membro, parada.agendamento_id)
        registrar_evento(
            parada.agendamento,
            TipoEvento.PASSO_TAXI_DOG,
            ator_user=membro.user,
            ator_tipo=AtorTipo.FORNECEDOR,
            origem=Origem.FORNECEDOR,
            dados=dados,
        )
    return pendentes


def _vez_da_chamada(membro, agendamento_id):
    """A 1ª chamada deste pet é a da ida; a 2ª, a da volta; a 3ª, a nova tentativa
    da entrega (X7). É a faixa da `MensagemEnviada` `CHAMADA_TAXI`: a trava do
    banco segura a repetição de cada uma, e uma não apaga a outra."""
    return (
        AgendamentoEvento.objects.para(membro)
        .filter(
            agendamento_id=agendamento_id,
            tipo=TipoEvento.PASSO_TAXI_DOG,
            dados__passo=PassoTaxiDog.A_CAMINHO,
        ).count()
        + 1
    )


def marcar_a_caminho(membro, parada_uuid, momento=None):
    """*"A caminho"* — o toque que dispara o *"desça com o {pet}"* (§5.1)."""
    coluna, antes, falta = _A_CAMINHO
    return _tocar(membro, parada_uuid, coluna, antes, falta, lambda v: PassoTaxiDog.A_CAMINHO, momento)


def marcar_cheguei(membro, parada_uuid, momento=None):
    """*"Cheguei"* — começa a tolerância de 15 min (X5)."""
    coluna, antes, falta = _CHEGOU
    return _tocar(membro, parada_uuid, coluna, antes, falta, lambda v: PassoTaxiDog.CHEGOU, momento)


def marcar_saida(membro, parada_uuid, momento=None):
    """*"Com o pet"* na ida, *"Entregue"* na volta."""
    coluna, antes, falta = _SAIDA

    def passo(viagem):
        return PassoTaxiDog.COM_O_PET if viagem.sentido == SentidoViagem.IDA else PassoTaxiDog.ENTREGUE

    return _tocar(membro, parada_uuid, coluna, antes, falta, passo, momento)


@transaction.atomic
def avisar_atraso(membro, viagem_uuid, minutos, momento=None):
    """*"Vai atrasar no trajeto?"* (X4): registra o atraso nos pets que o carro
    ainda não alcançou, para o pet shop ver na montagem. **Nenhuma mensagem ao
    tutor** e nada muda no combinado nem nas janelas (decisão de 12/12/2026)."""
    if minutos not in AJUSTES_DE_TRAJETO:
        raise ToqueRecusado("Escolha +15, +30 ou +45 min.")
    momento = momento or agora()
    viagem = ViagemTaxiDog.objects.para(membro).select_for_update(of=("self",)).get(uuid=viagem_uuid)
    if viagem.data != hoje_parede():
        raise ToqueRecusado("Esta viagem não é de hoje.")
    pela_frente = list(
        ParadaTaxiDog.objects.para(membro)
        .filter(viagem=viagem, chegada_real__isnull=True)
        .exclude(agendamento__status__in=STATUS_FORA_DA_VIAGEM)
        .select_related("agendamento")
        .order_by("ordem", "id")
    )
    if not pela_frente:
        raise ToqueRecusado("O carro já chegou a todas as paradas desta viagem.")
    for parada in pela_frente:
        registrar_evento(
            parada.agendamento,
            TipoEvento.PASSO_TAXI_DOG,
            ator_user=membro.user,
            ator_tipo=AtorTipo.FORNECEDOR,
            origem=Origem.FORNECEDOR,
            dados={
                "passo": PassoTaxiDog.ATRASO,
                "minutos": minutos,
                "parada": str(parada.uuid),
                "viagem": str(viagem.uuid),
                "sentido": viagem.sentido,
                "em": momento.isoformat(),
            },
        )
    return minutos


def atrasos_avisados(membro, viagens):
    """`{viagem_uuid: (minutos somados, último aviso)}` — o que a montagem mostra ao
    dono. Um toque grava um evento por pet: conta-se cada toque uma vez (`dados.em`)."""
    uuids = [str(v.uuid) for v in viagens]
    toques = (
        AgendamentoEvento.objects.para(membro)
        .filter(tipo=TipoEvento.PASSO_TAXI_DOG, dados__passo=PassoTaxiDog.ATRASO, dados__viagem__in=uuids)
        .values_list("dados__viagem", "dados__em", "dados__minutos")
        .distinct()
    )
    somados = {}
    for viagem, em, minutos in toques:
        total, ultimo = somados.get(viagem, (0, None))
        quando = datetime.datetime.fromisoformat(em)
        somados[viagem] = (total + int(minutos), max(ultimo, quando) if ultimo else quando)
    return somados
