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

**"Ninguém em casa"** na volta (X7, `notificacoes.md` §5.12, N12 — T-096): passada a
tolerância, o motorista marca a parada e segue entregando os outros; o pet volta
para o **fim da rota** como nova tentativa (outra `ParadaTaxiDog`, na mesma viagem),
e o pet shop vê o aviso no topo da montagem para falar com o tutor. O toque grava
`ninguem_em_casa_em`, **nunca a `saida_real`** — a exclusão de conta lê a
`saida_real` da volta como *"Entregue"* (G147 (h)); o banco recusa as duas juntas.
Uma nova tentativa só: sem ninguém de novo, o pet volta com o motorista para a loja.

**O pet que mudou de volta** (decisão da Thábata, 29/12/2026): na viagem antiga ele
vira um **alerta** — para qual volta foi, e que é preciso tirá-lo se já estiver no
carro — até o motorista confirmar que viu. Depois some dali e fica só na volta nova.
Sem o alerta, o pet sumiria da tela com ele dentro do carro (`mudancas_de_volta`).

A busca não realizada da ida (X6–X9, G63) mora em `services.busca_nao_realizada`.

Isolamento (§16.1): toda consulta passa por `.para(membro)`; a viagem de outra
empresa não existe para esta. O `OPERADOR` não vê valor (§16.2): os dataclasses
daqui só levam o que a tela mostra, nunca a `Reserva` nem o `Agendamento`.
"""

import dataclasses
import datetime
from collections import defaultdict
from itertools import groupby

from django.db import transaction
from django.db.models import Exists, Max, OuterRef

from agendamentos.models import (
    Agendamento,
    AgendamentoEvento,
    BuscaNaoRealizada,
    AtorTipo,
    Origem,
    ParadaTaxiDog,
    SentidoViagem,
    StatusAgendamento,
    TipoEvento,
    ViagemTaxiDog,
)
from agendamentos.services.eventos import registrar_evento
from agendamentos.services.taxi_dog import STATUS_FORA_DA_VIAGEM, incluir_parada, tirar_parada
from nucleo.parametros import parametro
from nucleo.tempo import agora, fuso_parede, hoje_parede, hora_parede, instante_local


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
    # A entrega sem ninguém em casa (X7, T-096) — `dados.nova_tentativa` é a parada
    # nova no fim da rota, ou `None` quando o pet volta para a loja.
    NINGUEM_EM_CASA = "NINGUEM_EM_CASA"
    # O pet mudou de volta (29/12/2026): o dono o tirou desta, no dia dela; e o
    # motorista confirmou que viu. `dados.viagem` é sempre a volta ANTIGA.
    SAIU_DA_VOLTA = "SAIU_DA_VOLTA"
    MUDANCA_VISTA = "MUDANCA_VISTA"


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
NINGUEM_EM_CASA = "NINGUEM_EM_CASA"  # acabou sem entregar (X7): também não espera mais nada


def _juntar_nomes(nomes):
    """`Thor` · `Thor e Mel` · `Thor, Mel e Nina`."""
    return nomes[0] if len(nomes) == 1 else ", ".join(nomes[:-1]) + " e " + nomes[-1]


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
    # X7 — a volta: o *"Ninguém em casa"* vale a partir de `ninguem_a_partir_de`
    # (o "Cheguei" + a tolerância); `nova_tentativa` é a parada que voltou para o fim
    # da rota. Os pets da parada podem não estar no mesmo ponto (G159 (n)): esperando,
    # `de_novo` são os que já estão na nova tentativa e `primeira_vez` os outros; na
    # parada sem ninguém, `desfechos` diz o de cada um (`desfecho_da_marca`).
    ninguem_a_partir_de: datetime.datetime | None = None
    ninguem_liberado: bool = False
    nova_tentativa: bool = False
    de_novo: str = ""
    primeira_vez: str = ""
    desfechos: tuple = ()  # `DesfechoDosPets`, um por desfecho

    @property
    def nomes(self):
        return _juntar_nomes(self.pets)


@dataclasses.dataclass(frozen=True, slots=True)
class DesfechoDosPets:
    """O que acontece com estes pets de uma parada sem ninguém em casa."""

    desfecho: str  # `desfecho_da_marca`
    nomes: str
    plural: bool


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
    pets: int  # cada pet uma vez: a nova tentativa (X7) é o mesmo pet de novo
    mudancas: tuple = ()  # `MudancaDeVolta` que o motorista ainda não confirmou

    @property
    def ida(self):
        return self.sentido == SentidoViagem.IDA

    @property
    def ninguem_em_casa(self):
        """O *"Ninguém em casa"* só existe na volta (X7); na ida é a busca não realizada."""
        return not self.ida

    @property
    def pela_frente(self):
        """Há parada que o carro ainda não alcançou — só então "Vai atrasar"."""
        return any(p.estado in (PENDENTE, A_CAMINHO) for p in self.paradas)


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
    return _vivas(ParadaTaxiDog.objects.para(membro), viagem_ids)


def _vivas(paradas, viagem_ids):
    """As paradas dos pets ainda na agenda, na ordem da rota. O pet cancelado,
    expirado ou que não compareceu sai da rota do motorista (A77 (b)), e a parada
    de uma busca não realizada também (`sem_as_da_busca`)."""
    return (
        sem_as_da_busca(paradas)
        .filter(viagem_id__in=viagem_ids)
        .exclude(agendamento__status__in=STATUS_FORA_DA_VIAGEM)
        # G132 (b): remarcou sem taxi dog — o pet não está em rota nenhuma.
        .exclude(agendamento__reserva__taxi_dog_encerrado_em__isnull=False)
        .select_related("agendamento__pet", "agendamento__reserva__cliente")
        .order_by("viagem_id", "ordem", "id")
    )


def _grupos(paradas):
    """As paradas seguidas da mesma reserva viram um grupo (o mesmo endereço,
    o mesmo tutor). Recebe as paradas de UMA viagem, na ordem. A parada sem ninguém
    em casa (X7) fecha o grupo dela: a nova tentativa logo depois — quando a parada
    era a última da rota — é outra parada, com o seu *"A caminho"*."""
    return [
        list(g) for _, g in groupby(paradas, key=lambda p: (p.agendamento.reserva_id, p.ninguem_em_casa_em))
    ]


# O que veio depois de uma parada sem ninguém em casa (X7).
TENTA_DE_NOVO = "TENTA_DE_NOVO"  # a nova tentativa está no fim da rota
VOLTA_PARA_A_LOJA = "VOLTA_PARA_A_LOJA"  # ela já era a nova tentativa: uma só
FORA_DA_ROTA = "FORA_DA_ROTA"  # sem nova tentativa na rota (o pet shop a tirou)


def desfecho_da_marca(grupo, da_viagem):
    """`da_viagem`: as paradas vivas da mesma viagem. O *"volta para a loja"* sai do
    fato (havia uma parada marcada ANTES, do mesmo pet), nunca da falta de parada
    depois — a nova tentativa tirada na montagem não é uma segunda tentativa."""
    pets = {p.agendamento_id for p in grupo}
    antes = [p for p in da_viagem if p.agendamento_id in pets and p.ordem < grupo[0].ordem]
    depois = [p for p in da_viagem if p.agendamento_id in pets and p.ordem > grupo[-1].ordem]
    if any(p.ninguem_em_casa_em for p in antes):
        return VOLTA_PARA_A_LOJA
    return TENTA_DE_NOVO if depois else FORA_DA_ROTA


def _desfechos(grupo, vivas):
    """Pet a pet, como o aviso da montagem: quem tem o mesmo desfecho vai junto."""
    por_desfecho = defaultdict(list)
    for parada in grupo:
        por_desfecho[desfecho_da_marca([parada], vivas)].append(parada.agendamento.pet.nome)
    return tuple(
        DesfechoDosPets(desfecho=desfecho, nomes=_juntar_nomes(nomes), plural=len(nomes) > 1)
        for desfecho, nomes in por_desfecho.items()
    )


def _estado(grupo):
    """O estado do grupo é o do pet mais atrasado: o grupo só está feito quando
    todos estão. Um toque marca todos; o grupo misto só nasce quando o dono
    acrescenta um pet depois — e o botão do passo que falta o alcança."""
    if all(p.ninguem_em_casa_em for p in grupo):
        return NINGUEM_EM_CASA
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


# ─── o pet que mudou de volta ───


@dataclasses.dataclass(frozen=True, slots=True)
class MudancaDeVolta:
    """Um pet que era desta volta e não é mais."""

    agendamento_id: int
    agendamento_uuid: str
    pet: str
    destino: ViagemTaxiDog | None  # a volta nova; None enquanto o pet shop não escolheu
    pendente: bool  # o motorista ainda não confirmou
    remarcado_para: datetime.date | None = None  # sem volta nova porque o atendimento é em outro dia
    fora_do_taxi_dog: bool = False  # saiu da agenda, ou remarcou sem taxi dog, e pode estar no carro


def mudancas_de_volta(membro, dia):
    """`{viagem_id: [MudancaDeVolta]}` das voltas do dia, confirmadas ou não.

    O pet deixa uma volta por dois caminhos: o dono o tirou no próprio dia (a parada
    é apagada, e fica o evento `SAIU_DA_VOLTA`), ou não havia ninguém em casa e ele
    foi posto em outra volta (a parada marcada é prova e fica no banco). Com parada
    de pé nesta viagem, não mudou nada. Entregue na volta nova, não há o que avisar.
    A confirmação vale para a mudança que veio antes dela: outra mudança avisa de novo.
    O pet que saiu da agenda só segue aqui se pode estar no carro (`_podem_estar_no_carro`)."""
    return _mudancas(
        dia,
        ViagemTaxiDog.objects.para(membro),
        ParadaTaxiDog.objects.para(membro),
        AgendamentoEvento.objects.para(membro),
    )


def esperando_confirmacao(membro, viagens):
    """`{viagem_id: [MudancaDeVolta]}` só do que o motorista ainda vai confirmar: até lá
    o pet pode estar no carro, e segura o lugar na volta antiga (G159 (m)). Só nas voltas
    de HOJE: antes do dia não há alerta, e depois dele ninguém mais confirma."""
    hoje = hoje_parede()
    if not any(v.sentido == SentidoViagem.VOLTA and v.data == hoje for v in viagens):
        return {}
    return _so_pendentes(mudancas_de_volta(membro, hoje))


def esperando_na_viagem(viagem):
    """`esperando_confirmacao` de uma viagem só, para os serviços que recebem a viagem já
    conferida, sem `membro` (`taxi_dog.desfazer_viagem`, `pets_na_viagem`)."""
    if viagem.sentido != SentidoViagem.VOLTA or viagem.data != hoje_parede():
        return []
    da_unidade = _mudancas(
        viagem.data,
        ViagemTaxiDog.objects.filter(fornecedor=viagem.fornecedor_id),
        ParadaTaxiDog.objects.filter(viagem__fornecedor=viagem.fornecedor_id),
        AgendamentoEvento.objects.filter(agendamento__reserva__fornecedor=viagem.fornecedor_id),
    )
    return _so_pendentes(da_unidade).get(viagem.pk, [])


def _so_pendentes(mudancas):
    pendentes = {viagem_id: [m for m in lista if m.pendente] for viagem_id, lista in mudancas.items()}
    return {viagem_id: lista for viagem_id, lista in pendentes.items() if lista}


def _dia_de_parede(momento):
    return momento.astimezone(fuso_parede()).date()


def _fora_do_taxi_dog(agendamento):
    return agendamento.status in STATUS_FORA_DA_VIAGEM or agendamento.reserva.taxi_dog_encerrado_em is not None


def _passos_da_volta(todos_os_eventos, agendamento_ids, dia, *passos):
    """Os toques `passos` da volta em `dia`. Pelo evento, não pela parada: o *"Tirar"* apaga a
    parada que só tinha o *"A caminho"*."""
    return todos_os_eventos.filter(
        agendamento__in=agendamento_ids,
        tipo=TipoEvento.PASSO_TAXI_DOG,
        dados__passo__in=passos,
        dados__sentido=SentidoViagem.VOLTA,
        criado_em__gte=instante_local(dia, datetime.time(0)),
    )


def ja_na_volta(todos_os_eventos, agendamento_ids, dia):
    """Os `pk` dos pets que o motorista já levou numa volta de `dia` (G159 (u)), mesmo que
    ninguém tenha tocado *"Com o pet"* na ida nem *"Chegou"* na loja. O *"Cheguei"* na casa do
    tutor conta sempre: se o pet saiu do carro depois, foi para a loja. Só o *"A caminho"*
    pode ser engano: o *"Vi, não está no carro"* dado depois, na mesma volta, o desfaz."""
    levados = set(
        _passos_da_volta(todos_os_eventos, agendamento_ids, dia, PassoTaxiDog.CHEGOU).values_list(
            "agendamento_id", flat=True
        )
    )
    saiu, vista = {}, {}  # (pet, volta) → o `id` do último evento
    for pk, pet, volta in _passos_da_volta(
        todos_os_eventos, agendamento_ids, dia, PassoTaxiDog.A_CAMINHO
    ).values_list("id", "agendamento_id", "dados__viagem"):
        saiu[(pet, volta)] = max(pk, saiu.get((pet, volta), 0))
    if not saiu:
        return levados
    for pk, pet, volta in todos_os_eventos.filter(
        agendamento__in={pet for pet, _ in saiu},
        tipo=TipoEvento.PASSO_TAXI_DOG,
        dados__passo=PassoTaxiDog.MUDANCA_VISTA,
    ).values_list("id", "agendamento_id", "dados__viagem"):
        vista[(pet, volta)] = max(pk, vista.get((pet, volta), 0))
    return levados | {chave[0] for chave, pk in saiu.items() if pk > vista.get(chave, 0)}


def _podem_estar_no_carro(agendamentos, dia, todas_as_paradas, todos_os_eventos):
    """Dos pets que saíram da agenda (ou do taxi dog), os `pk` dos que podem estar no carro
    (decisão da Thábata, 30/12/2026, G159 (p)): o motorista ou o pet shop já estava com ele
    — *"Chegou"* na loja, *"Com o pet"* na ida ou *"A caminho"* na volta —, ou o horário
    combinado já tinha passado sem registro nenhum, e alguém pode ter esquecido de tocar.

    Vale a hora em que ele SAIU, nunca a de agora: senão o alerta voltaria sozinho mais
    tarde. O horário não conta quando o próprio desfecho diz que o pet não foi buscado: o
    *"Remarcar"* com ou sem taxi dog (a busca não realizada) e o não comparecimento. Remarcado para
    outro dia antes de sair, conta o último horário que ele teve em `dia`."""
    if not agendamentos:
        return set()
    pks = [a.pk for a in agendamentos]
    com_o_motorista = set(
        todas_as_paradas.filter(
            agendamento__in=pks, viagem__data=dia, viagem__sentido=SentidoViagem.IDA, saida_real__isnull=False
        ).values_list("agendamento_id", flat=True)
    ) | set(
        _passos_da_volta(todos_os_eventos, pks, dia, PassoTaxiDog.A_CAMINHO).values_list(
            "agendamento_id", flat=True
        )
    )
    # `busca_nao_realizada` importa deste módulo.
    from agendamentos.services.busca_nao_realizada import DESFECHO_REMARCOU_COM_TAXI_DOG

    saiu_em, remarcou_com_taxi_dog = {}, set()
    for pk, quando, desfecho in todos_os_eventos.filter(
        agendamento__in=pks, tipo=TipoEvento.TRANSICAO, para_status__in=STATUS_FORA_DA_VIAGEM
    ).values_list("agendamento_id", "criado_em", "dados__desfecho"):
        saiu_em[pk] = quando
        if desfecho == DESFECHO_REMARCOU_COM_TAXI_DOG:
            remarcou_com_taxi_dog.add(pk)
    horario_do_dia = {}
    for pk, de in (
        todos_os_eventos.filter(agendamento__in=pks, tipo=TipoEvento.REAGENDADO)
        .order_by("id")
        .values_list("agendamento_id", "dados__de__inicio")
    ):
        antes = datetime.datetime.fromisoformat(de)
        if _dia_de_parede(antes) == dia:
            horario_do_dia[pk] = antes
    podem = set()
    for agendamento in agendamentos:
        horario = agendamento.inicio
        if _dia_de_parede(horario) != dia:
            horario = horario_do_dia.get(agendamento.pk, horario)
        encerrado = agendamento.reserva.taxi_dog_encerrado_em
        saida = encerrado or saiu_em.get(agendamento.pk)
        chegada = agendamento.chegada_real
        # Remarcado sem taxi dog, o *"Chegou"* de depois é o tutor levando o pet à loja.
        chegou = chegada is not None and (saida is None or chegada <= saida)
        nao_foi_buscado = (
            encerrado is not None
            or agendamento.pk in remarcou_com_taxi_dog
            or agendamento.status == StatusAgendamento.NAO_COMPARECEU
        )
        passou_do_horario = not nao_foi_buscado and (saida is None or saida >= horario)
        if agendamento.pk in com_o_motorista or chegou or passou_do_horario:
            podem.add(agendamento.pk)
    return podem


def _mudancas(dia, viagens, todas_as_paradas, todos_os_eventos):
    """O miolo de `mudancas_de_volta`. As consultas já chegam restritas a quem pode ver."""
    voltas = {
        str(v.uuid): v
        for v in viagens.filter(data=dia, sentido=SentidoViagem.VOLTA).select_related("veiculo", "motorista")
    }
    por_pk = {v.pk: v for v in voltas.values()}
    pets, paradas_do_pet = {}, defaultdict(list)
    # Sem o filtro de `_vivas`: a parada de quem saiu da agenda já com "Cheguei" é prova, fica
    # no banco, e é ela que diz que o pet pode estar no carro.
    for parada in (
        todas_as_paradas.filter(viagem__in=por_pk)
        .select_related("agendamento__pet", "agendamento__reserva")
        .order_by("viagem_id", "ordem", "id")
    ):
        pets[parada.agendamento_id] = parada.agendamento
        paradas_do_pet[parada.agendamento_id].append(parada)

    saiu, vista = {}, {}  # (viagem_id, agendamento_id) → o último horário
    eventos = (
        todos_os_eventos.filter(
            tipo=TipoEvento.PASSO_TAXI_DOG,
            dados__passo__in=[PassoTaxiDog.SAIU_DA_VOLTA, PassoTaxiDog.MUDANCA_VISTA],
            dados__viagem__in=list(voltas),
        )
        .select_related("agendamento__pet", "agendamento__reserva")
        .order_by("id")
    )
    for evento in eventos:
        alvo = saiu if evento.dados["passo"] == PassoTaxiDog.SAIU_DA_VOLTA else vista
        alvo[(voltas[evento.dados["viagem"]].pk, evento.agendamento_id)] = evento.criado_em
        pets[evento.agendamento_id] = evento.agendamento

    # O pet que saiu da agenda, ou que remarcou sem taxi dog, não vai em volta nenhuma: o
    # alerta dele acaba, salvo se pode estar no carro.
    sairam = {pk: a for pk, a in pets.items() if _fora_do_taxi_dog(a)}
    no_carro = _podem_estar_no_carro(list(sairam.values()), dia, todas_as_paradas, todos_os_eventos)
    entregues = {pk for pk in no_carro if any(p.saida_real for p in paradas_do_pet[pk])}
    sem_alerta = set(sairam) - (no_carro - entregues)
    for pk in sem_alerta:
        paradas_do_pet.pop(pk, None)
    saiu = {chave: quando for chave, quando in saiu.items() if chave[1] not in sem_alerta}

    marcadas = {
        (p.viagem_id, p.agendamento_id)
        for paradas in paradas_do_pet.values()
        for p in paradas
        if p.ninguem_em_casa_em or p.agendamento_id in sairam
    }
    mudancas = defaultdict(list)
    for viagem_id, pet_id in sorted(marcadas | set(saiu)):
        chave = (viagem_id, pet_id)
        aqui = [p for p in paradas_do_pet[pet_id] if p.viagem_id == viagem_id]
        fora = pet_id in sairam
        if not fora and any(p.ninguem_em_casa_em is None for p in aqui):
            continue
        momentos = [p.ninguem_em_casa_em or p.criado_em for p in aqui]
        if chave in saiu:
            momentos.append(saiu[chave])
        desde = max(momentos)
        depois = [p for p in paradas_do_pet[pet_id] if p.viagem_id != viagem_id and p.criado_em >= desde]
        nova = max(depois, key=lambda p: p.pk, default=None)
        # A última marcada é o lugar do pet sem entrega de pé, a mesma conta da montagem:
        # só nela a parada marcada fica na tela. Marcado depois em outra volta, mudou.
        ultima_e_daqui = bool(aqui) and max(paradas_do_pet[pet_id], key=lambda p: p.pk).viagem_id == viagem_id
        if ultima_e_daqui and nova is None and not fora:
            continue  # sem ninguém em casa e sem outra volta: a parada marcada já diz isso
        confirmada = vista.get(chave)
        dia_do_pet = _dia_de_parede(pets[pet_id].inicio)
        mudancas[viagem_id].append(
            MudancaDeVolta(
                agendamento_id=pet_id,
                agendamento_uuid=str(pets[pet_id].uuid),
                pet=pets[pet_id].pet.nome,
                destino=por_pk[nova.viagem_id] if nova and not fora else None,
                pendente=not (confirmada and confirmada >= desde) and not (nova and nova.saida_real),
                remarcado_para=dia_do_pet
                if nova is None and dia_do_pet != dia and pets[pet_id].status not in STATUS_FORA_DA_VIAGEM
                else None,
                fora_do_taxi_dog=fora,
            )
        )
    return mudancas


def _sem_os_que_mudaram(paradas, mudancas):
    """A parada marcada do pet que foi para outra volta sai da tela da antiga: no
    lugar dela fica o alerta e, depois da confirmação, nada."""
    mudaram = {m.agendamento_id for m in mudancas}
    return [p for p in paradas if p.agendamento_id not in mudaram]


def _registrar_mudanca(membro, agendamento, viagem, passo, **dados):
    """`membro` None: foi a rede do sistema (`taxi_dog.tirar_das_viagens`)."""
    registrar_evento(
        agendamento,
        TipoEvento.PASSO_TAXI_DOG,
        ator_user=membro.user if membro else None,
        ator_tipo=AtorTipo.FORNECEDOR if membro else AtorTipo.SISTEMA,
        origem=Origem.FORNECEDOR if membro else Origem.SISTEMA,
        dados={"passo": passo, "viagem": str(viagem.uuid), "sentido": viagem.sentido, **dados},
    )


@transaction.atomic
def tirar_pet_da_viagem(membro, parada):
    """O *"Tirar"* da montagem. Na volta de HOJE o motorista pode já estar com o pet
    no carro: fica o evento que vira o alerta na tela dele. Antes do dia, a viagem
    ainda está sendo montada e não há o que avisar."""
    tirar_parada(parada)
    registrar_saida_da_volta(membro, parada)


def registrar_saida_da_volta(membro, parada):
    """O evento que vira o alerta, na volta de hoje. `membro` None: a rede do sistema."""
    viagem = parada.viagem
    if viagem.sentido == SentidoViagem.VOLTA and viagem.data == hoje_parede():
        _registrar_mudanca(membro, parada.agendamento, viagem, PassoTaxiDog.SAIU_DA_VOLTA, parada=str(parada.uuid))


@transaction.atomic
def confirmar_mudanca(membro, viagem_uuid, agendamento_uuid):
    """O motorista viu que o pet não vai nesta volta (e o tirou do carro, se estava
    nele). Travar a viagem serializa dois aparelhos: o segundo toque é recusado."""
    viagem = ViagemTaxiDog.objects.para(membro).select_for_update(of=("self",)).get(uuid=viagem_uuid)
    if viagem.data != hoje_parede():
        raise ToqueRecusado("Esta viagem não é de hoje.")
    for mudanca in mudancas_de_volta(membro, viagem.data)[viagem.pk]:
        if mudanca.pendente and mudanca.agendamento_uuid == str(agendamento_uuid):
            agendamento = Agendamento.objects.para(membro).get(pk=mudanca.agendamento_id)
            _registrar_mudanca(membro, agendamento, viagem, PassoTaxiDog.MUDANCA_VISTA)
            return
    raise ToqueRecusado("Este aviso já foi confirmado, ou a viagem mudou de novo. Confira a tela.")


def voltas_que_esperavam(agendamentos):
    """As voltas de hoje de que estes pets saíram sem o motorista confirmar: a que ficou
    vazia só por eles pode se desfazer (`taxi_dog.tirar_das_viagens`). A já confirmada não
    entra: se está vazia, é porque o dono quis."""
    ultimo = {}  # (viagem, pet) → o último passo
    for viagem, pet, passo in (
        AgendamentoEvento.objects.filter(
            agendamento__in=agendamentos,
            tipo=TipoEvento.PASSO_TAXI_DOG,
            dados__passo__in=[PassoTaxiDog.SAIU_DA_VOLTA, PassoTaxiDog.MUDANCA_VISTA],
        )
        .order_by("id")
        .values_list("dados__viagem", "agendamento_id", "dados__passo")
    ):
        ultimo[(viagem, pet)] = passo
    uuids = {viagem for (viagem, _), passo in ultimo.items() if passo == PassoTaxiDog.SAIU_DA_VOLTA}
    return ViagemTaxiDog.objects.filter(uuid__in=uuids, data=hoje_parede(), sentido=SentidoViagem.VOLTA)


def viagem_da_parada_tirada(membro, parada_uuid):
    """A volta de uma parada que o dono tirou hoje, para o toque numa tela velha
    voltar a ela e mostrar o alerta, em vez de um 404. `None` se não houve isso."""
    return (
        AgendamentoEvento.objects.para(membro)
        .filter(
            tipo=TipoEvento.PASSO_TAXI_DOG,
            dados__passo=PassoTaxiDog.SAIU_DA_VOLTA,
            dados__parada=str(parada_uuid),
        )
        .values_list("dados__viagem", flat=True)
        .first()
    )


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
    mudancas = mudancas_de_volta(membro, dia)
    momento = agora()
    em_curso = set()  # carros que já têm uma viagem "Agora"
    linhas = []
    for viagem in viagens:
        mudaram = mudancas.get(viagem.pk, [])
        grupos = _grupos(_sem_os_que_mudaram([p for p in paradas if p.viagem_id == viagem.pk], mudaram))
        # Com alerta por confirmar a viagem não acabou: o aparelho não pode pular para a
        # próxima sem o motorista ver. E a que ficou vazia porque todos mudaram acabou.
        feita = (
            bool(grupos or mudaram)
            and not any(m.pendente for m in mudaram)
            and all(_estado(g) in (FEITA, NINGUEM_EM_CASA) for g in grupos)
        )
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
    tolerancia = datetime.timedelta(minutes=parametro("TOLERANCIA_ESPERA_MINUTOS"))
    mudancas = mudancas_de_volta(membro, viagem.data).get(viagem.pk, [])
    vivas = _sem_os_que_mudaram(_paradas_vivas([viagem.pk], membro), mudancas)
    paradas = []
    for numero, grupo in enumerate(_grupos(vivas), start=1):
        reserva = grupo[0].agendamento.reserva
        estado = _estado(grupo)
        chegada = max((p.chegada_real for p in grupo if p.chegada_real), default=None)
        antes = {p.agendamento_id for p in vivas if p.ninguem_em_casa_em and p.ordem < grupo[0].ordem}
        de_novo = [p.agendamento.pet.nome for p in grupo if p.agendamento_id in antes]
        primeira_vez = [p.agendamento.pet.nome for p in grupo if p.agendamento_id not in antes]
        liberado = chegada + tolerancia if estado == CHEGOU and viagem.sentido == SentidoViagem.VOLTA else None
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
                ninguem_a_partir_de=liberado,
                ninguem_liberado=liberado is not None and liberado <= momento,
                nova_tentativa=not primeira_vez,
                de_novo=_juntar_nomes(de_novo) if de_novo else "",
                primeira_vez=_juntar_nomes(primeira_vez) if primeira_vez else "",
                desfechos=_desfechos(grupo, vivas) if estado == NINGUEM_EM_CASA else (),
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
        pets=len({p.agendamento_id for p in vivas}),
        mudancas=tuple(m for m in mudancas if m.pendente),
    )


# ─── os toques ───

# (coluna que o toque grava, coluna que precisa estar gravada antes, a mensagem
# de quando o passo de antes falta)
_A_CAMINHO = ("a_caminho_em", None, "")
_CHEGOU = ("chegada_real", "a_caminho_em", "Toque em “A caminho” antes de “Cheguei”.")
_SAIDA = ("saida_real", "chegada_real", "Toque em “Cheguei” antes.")


def _que_ainda_vao(paradas):
    """As paradas que um toque alcança. Relidas com a viagem travada: o *"Remarcar sem taxi
    dog"* a trava antes de encerrar, e a aba velha não embarca quem não vai mais (G155 (b))."""
    return paradas.exclude(agendamento__status__in=STATUS_FORA_DA_VIAGEM).exclude(
        agendamento__reserva__taxi_dog_encerrado_em__isnull=False
    )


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
        _que_ainda_vao(sem_as_da_busca(ParadaTaxiDog.objects.para(membro)))
        .filter(viagem=viagem)
        .select_for_update(of=("self",))
        .select_related("agendamento__pet")
        .order_by("ordem", "id")
    )
    grupo = next((g for g in _grupos(travadas) if any(p.pk == alvo.pk for p in g)), None)
    if grupo is None:  # o pet saiu da agenda, ou do taxi dog, entre a tela e o toque
        raise ToqueRecusado("Este pet não está mais na viagem.")
    if any(p.ninguem_em_casa_em for p in grupo):
        # A aba velha do *"Entregue"* depois do *"Ninguém em casa"* (X7): a entrega
        # agora é a da nova tentativa, no fim da rota.
        raise ToqueRecusado("Esta parada foi marcada como “Ninguém em casa”. Confira a tela de novo.")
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
    """A vez é a contagem dos *"A caminho"* deste pet, mais um: em geral a ida é a
    1ª, a volta a 2ª e a nova tentativa da entrega (X7) a 3ª — com a busca refeita
    na ida (*"Mandar o motorista de novo"*), cada uma anda uma casa. É a faixa da `MensagemEnviada` `CHAMADA_TAXI`: a trava do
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
def marcar_ninguem_em_casa(membro, parada_uuid, momento=None):
    """*"Ninguém em casa"* na volta (X7, `notificacoes.md` §5.12, N12): passada a
    tolerância desde o *"Cheguei"*, a parada acaba sem entrega e os pets voltam para
    o **fim da rota** como nova tentativa — paradas novas na mesma viagem, sem
    apagar esta, que é prova. O *"A caminho"* delas chama o tutor de novo (a 3ª vez
    da chamada, `_vez_da_chamada`). Uma nova tentativa só: sem ninguém de novo, o
    pet volta com o motorista para a loja, e o pet shop fala com o tutor.

    Grava `ninguem_em_casa_em`, **nunca a `saida_real`** (G147 (h)). Trava como os
    outros toques: viagem, depois as paradas (a ordem da montagem)."""
    momento = momento or agora()
    alvo = ParadaTaxiDog.objects.para(membro).get(uuid=parada_uuid)
    viagem = ViagemTaxiDog.objects.para(membro).select_for_update(of=("self",)).get(pk=alvo.viagem_id)
    if viagem.sentido != SentidoViagem.VOLTA:
        raise ToqueRecusado("“Ninguém em casa” é da entrega. Na busca, o pet shop marca a busca não realizada.")
    if viagem.data != hoje_parede():
        raise ToqueRecusado("Esta viagem não é de hoje.")
    travadas = list(
        _que_ainda_vao(ParadaTaxiDog.objects.para(membro))
        .filter(viagem=viagem)
        .select_for_update(of=("self",))
        .select_related("agendamento__pet")
        .order_by("ordem", "id")
    )
    grupo = next((g for g in _grupos(travadas) if any(p.pk == alvo.pk for p in g)), None)
    if grupo is None:
        raise ToqueRecusado("Este pet não está mais na viagem.")
    if any(p.saida_real or p.ninguem_em_casa_em for p in grupo):
        raise ToqueRecusado("Esta parada já andou. Confira a tela de novo.")
    if not all(p.chegada_real for p in grupo):
        raise ToqueRecusado("Toque em “Cheguei” antes.")
    liberado = max(p.chegada_real for p in grupo) + datetime.timedelta(minutes=parametro("TOLERANCIA_ESPERA_MINUTOS"))
    if momento < liberado:
        raise ToqueRecusado(f"Espere a tolerância: “Ninguém em casa” vale a partir das {hora_parede(liberado)}.")
    # Os pets relidos sob a trava, depois das paradas, em `(inicio, id)` (§10.7): o
    # cancelamento ou o falecimento que commitou entre a leitura e aqui é visto, e o
    # pet que saiu da agenda não ganha nova tentativa — sai dito no evento.
    na_agenda = set(
        Agendamento.objects.select_for_update(of=("self",))
        .filter(pk__in=[p.agendamento_id for p in grupo])
        .exclude(status__in=STATUS_FORA_DA_VIAGEM)
        .order_by("inicio", "id")
        .values_list("pk", flat=True)
    )
    # Já tentou de novo? Por pet: a parada marcada antes, do mesmo pet, nesta viagem.
    # Então não há uma terceira — o pet volta para a loja (uma nova tentativa só).
    ja_marcados = {p.agendamento_id for p in travadas if p.ninguem_em_casa_em and p not in grupo}
    ultima = viagem.paradas.aggregate(ultima=Max("ordem"))["ultima"] or 0
    for parada in grupo:
        parada.ninguem_em_casa_em = momento
        parada.save(update_fields=["ninguem_em_casa_em", "atualizado_em"])
        nova, motivo = None, None
        if parada.agendamento_id in ja_marcados:
            motivo = "SEGUNDA_TENTATIVA"
        elif parada.agendamento_id not in na_agenda:
            motivo = "FORA_DA_AGENDA"
        else:
            ultima += 1
            nova = incluir_parada(
                viagem,
                parada.agendamento,
                ordem=ultima,
                janela_inicio=viagem.janela_inicio,
                janela_fim=viagem.janela_fim,
            )
        registrar_evento(
            parada.agendamento,
            TipoEvento.PASSO_TAXI_DOG,
            ator_user=membro.user,
            ator_tipo=AtorTipo.FORNECEDOR,
            origem=Origem.FORNECEDOR,
            dados={
                "passo": PassoTaxiDog.NINGUEM_EM_CASA,
                "parada": str(parada.uuid),
                "viagem": str(viagem.uuid),
                "sentido": viagem.sentido,
                "nova_tentativa": str(nova.uuid) if nova else None,
                "sem_nova_tentativa": motivo,
            },
        )
    return grupo


@dataclasses.dataclass(frozen=True, slots=True)
class AvisoNinguemEmCasa:
    """O aviso ao pet shop no topo da montagem (N12: *"é avisado no painel para
    falar com o tutor"*) — nunca WhatsApp (N3). Fica enquanto pede algo: a nova
    tentativa ainda não aconteceu, ou o pet voltou para a loja."""

    pets: str
    plural: bool
    tutor: str
    celular: str
    endereco: str
    marcado_em: datetime.datetime
    desfecho: str  # `desfecho_da_marca`


def avisos_ninguem_em_casa(membro, fornecedor, dia):
    """As paradas da volta de HOJE marcadas *"Ninguém em casa"* que ainda pedem
    algo do pet shop. A que ganhou nova tentativa sai quando a nova tentativa anda
    (entregue, ou sem ninguém de novo — então o aviso é o dela). O pet que o dono pôs
    em outra volta depois da marca também sai: a entrega dele agora é a de lá."""
    if dia != hoje_parede():
        return []
    paradas = list(
        ParadaTaxiDog.objects.para(membro)
        .filter(viagem__fornecedor=fornecedor, viagem__data=dia, viagem__sentido=SentidoViagem.VOLTA)
        .exclude(agendamento__status__in=STATUS_FORA_DA_VIAGEM)
        .select_related("agendamento__pet", "agendamento__reserva__cliente__user")
        .order_by("viagem_id", "ordem", "id")
    )
    avisos = []
    for _, da_viagem in groupby(paradas, key=lambda p: p.viagem_id):
        da_viagem = list(da_viagem)
        for grupo in _grupos(da_viagem):
            if not all(p.ninguem_em_casa_em for p in grupo):
                continue
            # Pet a pet: os da mesma parada podem ter desfechos diferentes, e um aviso
            # só não diz os dois. Quem tem o mesmo desfecho segue num aviso só.
            por_desfecho = defaultdict(list)
            for parada in grupo:
                do_pet = [o for o in paradas if o.agendamento_id == parada.agendamento_id]
                if any(o.viagem_id != parada.viagem_id and o.pk > parada.pk for o in do_pet):
                    continue  # já está em outra volta
                nesta = [o for o in do_pet if o.viagem_id == parada.viagem_id]
                if any(o.ordem > parada.ordem and (o.saida_real or o.ninguem_em_casa_em) for o in nesta):
                    continue  # a nova tentativa já andou
                por_desfecho[desfecho_da_marca([parada], nesta)].append(parada.agendamento.pet.nome)
            reserva = grupo[0].agendamento.reserva
            for desfecho, nomes in por_desfecho.items():
                avisos.append(
                    AvisoNinguemEmCasa(
                        pets=_juntar_nomes(nomes),
                        plural=len(nomes) > 1,
                        tutor=reserva.cliente.user.primeiro_nome_de_exibicao(),
                        celular=reserva.cliente.telefone,
                        endereco=_endereco(reserva),
                        marcado_em=grupo[0].ninguem_em_casa_em,
                        desfecho=desfecho,
                    )
                )
    return avisos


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
        _que_ainda_vao(ParadaTaxiDog.objects.para(membro))
        .filter(viagem=viagem, chegada_real__isnull=True)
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
