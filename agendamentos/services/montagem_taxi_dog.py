"""Montagem das viagens do taxi dog — a leitura do painel do dono (T-030).

`docs/arch/telas.md` §17.11.13 · mock `taxi-dog.html` X1–X3 · `docs/arch/modelagem-dados.md`
§3.5.4.1, §3.5.4.2 · `notificacoes.md` §5.5, §5.6 · `multiplos-pets.md` §3.2.1, §3.2.2.

**O sistema calcula, não compõe** (§3.5.4.1): quem monta é o dono; aqui sai a conta
que ele lê — por pet, a espera na gaiolinha e o tempo fora de casa — e os alertas:
o do **teto** (N8, minutos absolutos do pet shop) e o dos **pets da mesma reserva
voltando em viagens diferentes** (P3), com a **preferência de volta do tutor** (P5).
**Nada é bloqueado** (`architecture.md` §4.19).

As fórmulas são as do `notificacoes.md` §5.5, com o deslocamento médio do pet shop
(§3.5.4.5) nos dois trechos:

    chegada à loja        = fim da janela da ida + deslocamento
    espera na gaiolinha   = início do atendimento − chegada à loja      (nunca negativa)
    pronto                = fim do atendimento
    retorno               = saída da volta + deslocamento                (volta montada)
                          = pronto + folga + deslocamento                (sem volta ainda)
    tempo fora de casa    = retorno − início da janela da ida

A folga é o parâmetro `TAXI_DOG_FOLGA_VOLTA_MINUTOS` (0, fechado em 11/12/2026).

**O que o `OPERADOR` não vê não sai daqui** (§16.2, A28, G105 (a)): a tela é só do
dono, e mesmo assim o `PetNaViagem` nasce só com os campos operacionais — nunca o
`Agendamento` nem a `Reserva`, que levam `*_centavos`. Toda consulta passa por
`.para(membro)` (§16.1).
"""

import dataclasses
import datetime
from collections import defaultdict

from django.db.models import Q

from agendamentos.models import (
    STATUS_ATIVOS,
    Agendamento,
    ParadaTaxiDog,
    SentidoViagem,
    StatusAgendamento,
    ViagemTaxiDog,
)
from agendamentos.models.reserva import VoltaDosPets
from agendamentos.services.motorista_taxi_dog import atrasos_avisados, esperando_confirmacao
from agendamentos.services.taxi_dog import STATUS_FORA_DA_VIAGEM, falta_confirmar, voltou_para_a_loja
from fornecedores.models import Profissional, Veiculo
from nucleo.parametros import parametro
from nucleo.tempo import hora_parede, instante_local

# Saem da agenda do dia (§3.7.3) — e da lista "Sem viagem ainda".
_FORA_DA_AGENDA = (StatusAgendamento.CANCELADO, StatusAgendamento.EXPIRADO)


def tempo_aproximado(minutos):
    """`~3h` · `~4h20` · `~50 min` — a conta é estimativa (§4.18: *"por volta"*)."""
    if minutos < 60:
        return f"~{minutos} min"
    horas, resto = divmod(minutos, 60)
    return f"~{horas}h" if resto == 0 else f"~{horas}h{resto:02d}"


def espera_em_texto(minutos):
    """`espera 0 min` cravado; acima de zero, aproximado (`taxi-dog.html` X1)."""
    return "0 min" if minutos == 0 else tempo_aproximado(minutos)


def _minutos(delta):
    return max(0, int(delta.total_seconds() // 60))


@dataclasses.dataclass(frozen=True, slots=True)
class PetNaViagem:
    """Um pet numa viagem (ou ainda sem viagem) — só o que a montagem mostra."""

    parada_uuid: str | None  # None em "Sem viagem ainda"
    agendamento_uuid: str
    reserva_uuid: str
    pet: str
    tutor: str  # primeiro nome, sem artigo (`marca-identidade.md` §7.2)
    inicio: datetime.datetime
    fim: datetime.datetime
    fora_da_agenda: bool  # cancelado, expirado ou não compareceu: não ocupa lugar (A77 (b))
    endereco: str  # completo, só com a marca do bairro (pendência 34)
    bairro_do_cliente: bool
    espera_minutos: int | None  # ida: gaiolinha antes do atendimento · volta: pronto até a saída
    fora_de_casa_minutos: int | None  # None sem ida montada
    retorno: datetime.datetime | None
    acima_do_teto: bool
    com_os_pets: tuple = ()  # os outros pets da mesma reserva, no dia
    volta_dos_pets: str = VoltaDosPets.JUNTOS

    @property
    def espera(self):
        return None if self.espera_minutos is None else espera_em_texto(self.espera_minutos)

    @property
    def fora_de_casa(self):
        return None if self.fora_de_casa_minutos is None else tempo_aproximado(self.fora_de_casa_minutos)

    @property
    def rotulo_da_volta(self):
        return VoltaDosPets(self.volta_dos_pets).label


@dataclasses.dataclass(frozen=True, slots=True)
class ViagemNaTela:
    uuid: str
    sentido: str
    janela_inicio: datetime.datetime
    janela_fim: datetime.datetime
    veiculo: str
    placa: str
    motorista: str
    capacidade: int
    veiculo_uuid: str
    motorista_uuid: str
    pets: list
    acima_do_teto: int  # quantos pets passam do teto nesta viagem
    candidatos: list  # "Adicionar pet": os pets do dia ainda sem viagem neste sentido
    alertas_da_volta: list = dataclasses.field(default_factory=list)  # P3 com P5, na primeira volta
    # "Vai atrasar no trajeto?" do motorista (T-031): minutos somados e o último aviso.
    atraso_minutos: int = 0
    atraso_em: datetime.datetime | None = None
    pode_desfazer: bool = False  # só a viagem sem nenhuma parada, nem a que não aparece
    esperando: tuple = ()  # `MudancaDeVolta` que o motorista ainda não confirmou
    falta_confirmar: str = ""  # só eles impedem de desfazer: o motivo e a saída

    @property
    def ida(self):
        return self.sentido == SentidoViagem.IDA

    @property
    def ocupados(self):
        """Pets distintos que ocupam lugar, cada um só na volta que vale — e também na
        antiga até o motorista confirmar, porque ele pode estar no carro (G159 (m))."""
        return len({p.agendamento_uuid for p in self.pets if not p.fora_da_agenda}) + len(self.esperando)

    @property
    def passou(self):
        return self.ocupados > self.capacidade


@dataclasses.dataclass(frozen=True, slots=True)
class AlertaDaVolta:
    """P3 com P5: pets da mesma reserva voltando em viagens diferentes."""

    viagem_uuid: str  # a primeira das voltas — o cartão onde o alerta aparece (X1)
    pets: tuple  # nomes, na ordem da saída
    retornos: tuple  # o retorno de cada viagem, na mesma ordem
    tutor: str
    volta_dos_pets: str
    estoura_pet: str | None  # o pet que passaria do teto voltando junto
    estoura_minutos: int | None

    @property
    def rotulo_da_volta(self):
        return VoltaDosPets(self.volta_dos_pets).label

    @property
    def estoura(self):
        return None if self.estoura_minutos is None else tempo_aproximado(self.estoura_minutos)


@dataclasses.dataclass(frozen=True, slots=True)
class Montagem:
    dia: datetime.date
    teto_minutos: int | None
    viagens: list
    sem_viagem: list
    total_de_pets: int

    @property
    def teto(self):
        return None if self.teto_minutos is None else tempo_aproximado(self.teto_minutos).lstrip("~")


def montagem_do_dia(membro, fornecedor, dia):
    """A `Montagem` de um pet shop num dia LOCAL. `fornecedor` já veio por
    `.para(membro)` (a view); as consultas daqui também passam por ele."""
    deslocamento = datetime.timedelta(minutes=fornecedor.deslocamento_medio_minutos or 0)
    folga = datetime.timedelta(minutes=parametro("TAXI_DOG_FOLGA_VOLTA_MINUTOS"))
    teto = fornecedor.teto_tempo_fora_minutos

    janela_inicio = instante_local(dia, datetime.time.min)
    janela_fim = instante_local(dia + datetime.timedelta(days=1), datetime.time.min)
    # (e) A77 — o pet vendido com taxi dog aparece aqui mesmo que o pet shop tenha
    # deixado de oferecer depois: a reserva decide, não a declaração de hoje.
    agendamentos = list(
        Agendamento.objects.para(membro)
        .filter(reserva__fornecedor=fornecedor, reserva__taxi_dog=True, reserva__taxi_dog_encerrado_em__isnull=True, inicio__gte=janela_inicio, inicio__lt=janela_fim)
        .select_related("reserva__cliente__user", "reserva__endereco_regiao__pai", "pet")
        .order_by("inicio", "id")
    )
    viagens = list(
        ViagemTaxiDog.objects.para(membro)
        .filter(fornecedor=fornecedor, data=dia)
        .select_related("veiculo", "motorista")
        .order_by("janela_inicio", "ordem", "id")
    )
    paradas = list(
        ParadaTaxiDog.objects.para(membro)
        .filter(viagem__in=viagens)
        # G132 (b): a parada da busca que falhou fica no banco como prova, mas o pet que
        # remarcou sem taxi dog não está mais em viagem nenhuma.
        .exclude(agendamento__reserva__taxi_dog_encerrado_em__isnull=False)
        .select_related("agendamento__reserva__cliente__user", "agendamento__reserva__endereco_regiao__pai", "agendamento__pet")
        .order_by("viagem_id", "ordem", "id")
    )
    for parada in paradas:  # a parada de um pet de outro dia (dado antigo) também entra na conta
        if parada.agendamento not in agendamentos:
            agendamentos.append(parada.agendamento)

    viagem_por_pk = {v.pk: v for v in viagens}
    ida_de, volta_de = {}, {}  # agendamento_id → a viagem (a primeira, pela janela)
    na_volta = set()  # quem ainda tem entrega de pé: a parada sem ninguém em casa acabou
    # A volta que vale é a da parada de pé; sem ela, a da última marcada.
    def pela_que_vale(parada):
        marcada = parada.ninguem_em_casa_em
        return (0, 0) if marcada is None else (1, -marcada.timestamp())

    ultima_marcada = {}
    for parada in sorted(paradas, key=pela_que_vale):
        viagem = viagem_por_pk[parada.viagem_id]
        alvo = ida_de if viagem.sentido == SentidoViagem.IDA else volta_de
        alvo.setdefault(parada.agendamento_id, viagem)
        if viagem.sentido == SentidoViagem.VOLTA and parada.ninguem_em_casa_em is None:
            na_volta.add(parada.agendamento_id)
        if parada.ninguem_em_casa_em is not None:
            ultima_marcada.setdefault(parada.agendamento_id, parada.pk)

    da_reserva = defaultdict(list)
    for agendamento in agendamentos:
        if agendamento.status not in STATUS_FORA_DA_VIAGEM:
            da_reserva[agendamento.reserva_id].append(agendamento)

    def retorno_de(agendamento):
        volta = volta_de.get(agendamento.pk)
        if volta is not None:
            return volta.janela_inicio + deslocamento
        return agendamento.fim + folga + deslocamento

    def fora_de_casa(agendamento, retorno):
        ida = ida_de.get(agendamento.pk)
        if ida is None:
            return None
        return _minutos(retorno - ida.janela_inicio)

    def pet_na_tela(agendamento, viagem=None, parada=None):
        reserva = agendamento.reserva
        retorno = retorno_de(agendamento)
        fora = fora_de_casa(agendamento, retorno)
        espera = None
        if viagem is not None and viagem.sentido == SentidoViagem.IDA:
            espera = _minutos(agendamento.inicio - (viagem.janela_fim + deslocamento))
        elif viagem is not None:
            espera = _minutos(viagem.janela_inicio - agendamento.fim)
        usuario = reserva.cliente.user
        outros = tuple(a.pet.nome for a in da_reserva.get(reserva.pk, ()) if a.pk != agendamento.pk)
        return PetNaViagem(
            parada_uuid=str(parada.uuid) if parada else None,
            agendamento_uuid=str(agendamento.uuid),
            reserva_uuid=str(reserva.uuid),
            pet=agendamento.pet.nome,
            tutor=usuario.primeiro_nome_de_exibicao(),
            inicio=agendamento.inicio,
            fim=agendamento.fim,
            fora_da_agenda=agendamento.status in STATUS_FORA_DA_VIAGEM,
            endereco=_endereco_completo(reserva) if reserva.endereco_bairro_escolhido_pelo_tutor else "",
            bairro_do_cliente=reserva.endereco_bairro_escolhido_pelo_tutor,
            espera_minutos=espera,
            fora_de_casa_minutos=fora,
            retorno=retorno if ida_de.get(agendamento.pk) else None,
            acima_do_teto=bool(teto and fora is not None and fora > teto),
            com_os_pets=outros,
            volta_dos_pets=reserva.volta_dos_pets,
        )

    na_agenda = [a for a in agendamentos if a.status not in _FORA_DA_AGENDA]
    paradas_da_viagem = defaultdict(list)
    for parada in paradas:
        # O pet aparece uma vez só no dia: na entrega de pé — a nova tentativa (X7) ou a
        # segunda entrega, em outra volta. Sem ela (a segunda vez, ou a nova tentativa
        # tirada), a última parada marcada fica: é o último lugar do pet, e ele não some
        # da tela (§4.23).
        if parada.ninguem_em_casa_em is None or (
            parada.agendamento_id not in na_volta and ultima_marcada[parada.agendamento_id] == parada.pk
        ):
            paradas_da_viagem[parada.viagem_id].append(parada)

    alertas = [
        alerta
        for pets in da_reserva.values()
        if (alerta := _alerta_da_volta(pets, ida_de, volta_de, deslocamento, folga, teto)) is not None
    ]

    atrasos = atrasos_avisados(membro, viagens)
    # Toda parada, inclusive a que não aparece: é prova, e o `desfazer_viagem` recusa.
    com_parada = set(ParadaTaxiDog.objects.para(membro).filter(viagem__in=viagens).values_list("viagem_id", flat=True))
    por_confirmar = esperando_confirmacao(membro, viagens)
    na_tela = []
    for viagem in viagens:
        # O *"Tirar"* que entrou entre as leituras: o pet já está nas paradas lidas acima,
        # e o alerta não o mostra (nem conta) de novo. Desfazer segue pela lista inteira.
        por_confirmar_aqui = por_confirmar.get(viagem.pk, ())
        # Fora da agenda é o contrário: a parada não conta mais, e quem fica é o alerta.
        fora = {m.agendamento_id for m in por_confirmar_aqui if m.fora_do_taxi_dog}
        daqui = [p for p in paradas_da_viagem[viagem.pk] if p.agendamento_id not in fora]
        nas_paradas = {p.agendamento_id for p in daqui}
        esperando = tuple(m for m in por_confirmar_aqui if m.agendamento_id not in nas_paradas)
        atraso_minutos, atraso_em = atrasos.get(str(viagem.uuid), (0, None))
        pets = [pet_na_tela(p.agendamento, viagem, p) for p in daqui]
        ja_neste_sentido = ida_de if viagem.sentido == SentidoViagem.IDA else na_volta
        candidatos = [
            pet_na_tela(a)
            for a in na_agenda
            if a.status not in STATUS_FORA_DA_VIAGEM
            and a.pk not in ja_neste_sentido
            and not voltou_para_a_loja([p for p in paradas if p.viagem_id == viagem.pk and p.agendamento_id == a.pk])
        ]
        na_tela.append(
            ViagemNaTela(
                uuid=str(viagem.uuid),
                sentido=viagem.sentido,
                janela_inicio=viagem.janela_inicio,
                janela_fim=viagem.janela_fim,
                veiculo=viagem.veiculo.apelido,
                placa=viagem.veiculo.placa,
                motorista=viagem.motorista.nome,
                capacidade=viagem.veiculo.capacidade_pets,
                veiculo_uuid=str(viagem.veiculo.uuid),
                motorista_uuid=str(viagem.motorista.uuid),
                pets=pets,
                acima_do_teto=len({p.agendamento_uuid for p in pets if p.acima_do_teto and not p.fora_da_agenda}),
                candidatos=candidatos,
                alertas_da_volta=[a for a in alertas if a.viagem_uuid == str(viagem.uuid)],
                atraso_minutos=atraso_minutos,
                atraso_em=atraso_em,
                pode_desfazer=viagem.pk not in com_parada and not por_confirmar_aqui,
                esperando=esperando,
                falta_confirmar=falta_confirmar([m.pet for m in por_confirmar_aqui])
                if por_confirmar_aqui and viagem.pk not in com_parada
                else "",
            )
        )

    em_viagem = set(ida_de) | set(volta_de)
    sem_viagem = [
        pet_na_tela(a) for a in na_agenda if a.status not in STATUS_FORA_DA_VIAGEM and a.pk not in em_viagem
    ]
    return Montagem(
        dia=dia,
        teto_minutos=teto,
        viagens=na_tela,
        sem_viagem=sem_viagem,
        total_de_pets=len([a for a in na_agenda if a.status not in STATUS_FORA_DA_VIAGEM]),
    )


def _endereco_completo(reserva):
    """`Av. Portugal, 1200, ap 82 · Vila Pires · Santo André` — do SNAPSHOT da
    reserva (§3.8.1): editar o `Endereco` depois não muda o que o motorista leu."""
    if not reserva.endereco_logradouro:
        return ""
    rua = f"{reserva.endereco_logradouro}, {reserva.endereco_numero}"
    if reserva.endereco_complemento:
        rua += f", {reserva.endereco_complemento}"
    partes = [rua]
    if reserva.endereco_bairro_texto:
        partes.append(reserva.endereco_bairro_texto)
    regiao = reserva.endereco_regiao
    if regiao is not None:
        partes.append(regiao.pai.nome if regiao.pai_id else regiao.nome)
    return " · ".join(partes)


def juntos_estoura(pets, ida_de, deslocamento, folga, teto):
    """P5 — voltar juntos estoura o teto de algum pet? Juntos, todos saem quando o
    último fica pronto: retorno = o último `fim` + folga + deslocamento, e cada
    pet conta da própria ida (ou, sem ida, do atendimento menos o deslocamento).
    Devolve `(pet, minutos)` do que mais passa, ou `None`. Sem teto, nada estoura."""
    if not teto:
        return None
    retorno = max(a.fim for a in pets) + folga + deslocamento
    pior = None
    for agendamento in pets:
        ida = ida_de.get(agendamento.pk)
        # Sem ida montada, a busca estimada é o início do atendimento menos o
        # deslocamento: a preferência do tutor não some só porque a ida falta.
        busca = ida.janela_inicio if ida is not None else agendamento.inicio - deslocamento
        minutos = _minutos(retorno - busca)
        if minutos > teto and (pior is None or minutos > pior[1]):
            pior = (agendamento, minutos)
    return pior


def _alerta_da_volta(pets, ida_de, volta_de, deslocamento, folga, teto):
    """A tabela do P5 (`multiplos-pets.md` §3.2.2):

    | juntos não estoura                 | separar gera o P3 normal                 |
    | juntos estoura · tutor: "juntos"   | separar gera o P3, dizendo que ele aceitou a espera |
    | juntos estoura · tutor: "separado" | separar não gera alerta                  |

    Juntos na mesma volta, o alerta é o do teto, por pet, na viagem. Só alerta
    quando os pets da reserva já estão em voltas diferentes — antes disso não há
    o que separar."""
    if len(pets) < 2:
        return None
    voltas = {volta_de[a.pk].pk: volta_de[a.pk] for a in pets if a.pk in volta_de}
    if len(voltas) < 2:
        return None
    reserva = pets[0].reserva
    estoura = juntos_estoura(pets, ida_de, deslocamento, folga, teto)
    if estoura is not None and reserva.volta_dos_pets == VoltaDosPets.SEPARADO:
        return None
    por_saida = sorted((a for a in pets if a.pk in volta_de), key=lambda a: (volta_de[a.pk].janela_inicio, a.pk))
    usuario = reserva.cliente.user
    return AlertaDaVolta(
        viagem_uuid=str(volta_de[por_saida[0].pk].uuid),
        pets=tuple(a.pet.nome for a in por_saida),
        retornos=tuple(volta_de[a.pk].janela_inicio + deslocamento for a in por_saida),
        tutor=usuario.primeiro_nome_de_exibicao(),
        volta_dos_pets=reserva.volta_dos_pets,
        estoura_pet=estoura[0].pet.nome if estoura else None,
        estoura_minutos=estoura[1] if estoura else None,
    )


# ─── Quem está livre na janela (T-094 — G144 (i), `taxi-dog.html` X16–X19) ───

MENSAGEM_ESCOLHA_A_JANELA = "Escolha o início e o fim para ver quem está livre."
MENSAGEM_JANELA_INVERTIDA = "O fim da janela vem depois do início."
_SENTIDO_NO_MOTIVO = {SentidoViagem.IDA: "ida", SentidoViagem.VOLTA: "volta"}


@dataclasses.dataclass(frozen=True, slots=True)
class Ocupado:
    """Quem não pode ser escolhido na janela, com o motivo — em texto, sem caixa
    (`marca-identidade.md` §7.5, *"não se pode colocar"*)."""

    nome: str  # "Rafael" · "Carro 1"
    motivo: str  # "tem banho das 13h às 14h30" · "dirige a ida das 13h30 às 13h40" · "na ida das …"
    por_banho: bool = False


@dataclasses.dataclass(frozen=True, slots=True)
class QuemEstaLivre:
    """As duas listas da *"Nova viagem"* e do *"Trocar motorista ou veículo"*.

    **A oferta é o que é aceito** (§4.18): livre é quem nenhuma trava do banco
    recusaria nesta janela — o veículo e o motorista sem outra viagem sobreposta
    (`veiculo_sem_sobreposicao`, `motorista_sem_sobreposicao`) e o motorista sem
    banho ativo sobreposto (`motorista_sem_banho_no_horario`). Mesma borda `[)` e
    mesmos status ativos das travas; a recusa continua para a lista que ficou
    velha (X19)."""

    inicio: datetime.datetime | None
    fim: datetime.datetime | None
    veiculos: list  # `Veiculo` livres, por apelido
    motoristas: list  # `Profissional` livres, por nome
    veiculos_ocupados: list  # `Ocupado`
    motoristas_ocupados: list  # `Ocupado`
    sem_janela: str = ""  # a frase das duas listas quando a janela falta ou não serve

    @property
    def janela(self):
        return f"das {hora_parede(self.inicio)} às {hora_parede(self.fim)}" if self.inicio else ""

    @property
    def algum_banho(self):
        """*"Para liberar quem tem banho, passe o banho para outra pessoa na agenda do dia."*"""
        return any(o.por_banho for o in self.motoristas_ocupados)

    @property
    def falta(self):
        """O que falta para o *"Criar viagem"* (§7.5): o botão fica desativado e diz isso."""
        if self.sem_janela:
            return ""
        if not self.motoristas:
            return "Falta: um motorista livre na janela."
        if not self.veiculos:
            return "Falta: um veículo livre na janela."
        return ""


def _janela_em_texto(viagem):
    return f"das {hora_parede(viagem.janela_inicio)} às {hora_parede(viagem.janela_fim)}"


def quem_esta_livre(membro, fornecedor, inicio, fim, *, viagem=None):
    """Os veículos e os motoristas do pet shop livres em `[inicio, fim)` e os
    ocupados, com o motivo. `viagem`: a do *"Trocar"* — ela não ocupa ninguém (o
    motorista e o veículo dela continuam na lista). Toda consulta por
    `.para(membro)` (§16.1); `fornecedor` já veio por ele (a view).

    Sem janela, ou com o fim antes do início, as listas ficam vazias e dizem por
    quê: quem está livre depende da janela (X16)."""
    veiculos = list(Veiculo.objects.para(membro).filter(fornecedor=fornecedor).order_by("apelido", "id"))
    motoristas = list(
        Profissional.objects.para(membro).filter(fornecedor=fornecedor, ativo=True, dirige=True).order_by("nome", "id")
    )
    if inicio is None or fim is None:
        return QuemEstaLivre(None, None, [], [], [], [], sem_janela=MENSAGEM_ESCOLHA_A_JANELA)
    if fim <= inicio:
        return QuemEstaLivre(None, None, [], [], [], [], sem_janela=MENSAGEM_JANELA_INVERTIDA)

    outras = (
        ViagemTaxiDog.objects.para(membro)
        .filter(janela_inicio__lt=fim, janela_fim__gt=inicio)
        .filter(Q(veiculo__in=veiculos) | Q(motorista__in=motoristas))
        .order_by("janela_inicio", "id")
    )
    if viagem is not None:  # o modelo ou o `ViagemNaTela` — os dois têm o uuid
        outras = outras.exclude(uuid=viagem.uuid)
    motivo_do_veiculo, motivo_do_motorista = {}, {}
    for outra in outras:
        sentido = _SENTIDO_NO_MOTIVO[outra.sentido]
        motivo_do_veiculo.setdefault(outra.veiculo_id, Ocupado("", f"na {sentido} {_janela_em_texto(outra)}"))
        motivo_do_motorista.setdefault(outra.motorista_id, Ocupado("", f"dirige a {sentido} {_janela_em_texto(outra)}"))
    for banho in (
        Agendamento.objects.para(membro)
        .filter(profissional__in=motoristas, status__in=STATUS_ATIVOS, inicio__lt=fim, fim__gt=inicio)
        .order_by("inicio", "id")
    ):
        motivo_do_motorista.setdefault(
            banho.profissional_id,
            Ocupado("", f"tem banho das {hora_parede(banho.inicio)} às {hora_parede(banho.fim)}", por_banho=True),
        )

    def separar(recursos, motivos, nome):
        livres, ocupados = [], []
        for recurso in recursos:
            motivo = motivos.get(recurso.pk)
            if motivo is None:
                livres.append(recurso)
            else:
                ocupados.append(dataclasses.replace(motivo, nome=nome(recurso)))
        return livres, ocupados

    veiculos_livres, veiculos_ocupados = separar(veiculos, motivo_do_veiculo, lambda v: v.apelido)
    motoristas_livres, motoristas_ocupados = separar(motoristas, motivo_do_motorista, lambda p: p.nome)
    return QuemEstaLivre(inicio, fim, veiculos_livres, motoristas_livres, veiculos_ocupados, motoristas_ocupados)
