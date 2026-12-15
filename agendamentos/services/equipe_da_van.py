"""A equipe da van no dia — T-090 (G134 · `docs/arch/telas.md` §17.11.12 ·
`fila-do-dia.html` F12–F22 · `docs/arch/modelagem-dados.md` §3.5.5.11).

Só Pet Móvel. Quem dirigiu e quem deu banho e tosa em cada atendimento — a mesma
pessoa ou duas —, **independente do login** que tocou os botões da fila.

A regra de leitura é uma só, `equipe_efetiva`: a equipe de um atendimento é a da
declaração (`EquipeVan`) mais NOVA entre as que começam nele ou antes dele. Daí
sai tudo:
- **a troca no meio do dia** vale *"a partir de um atendimento"* e segue até a
  próxima troca — a declaração nova cobre do atendimento escolhido em diante;
- **corrigir** (um dia passado, ou um atendimento já concluído hoje) é declarar
  de novo; a equipe de antes é a efetiva SEM a declaração nova, e o cartão diz
  quem corrigiu, quando e quem estava antes (F17);
- **sem declaração**, o atendimento fica *"Equipe não informada"* — o aviso não
  trava nada: o *"Concluir"* segue liberado (F12, F18).

A ordem dos atendimentos é a da fila: `(inicio, id)` — o horário COMBINADO
(§4.17), que o deslize não move.

Dono e `OPERADOR` fazem o mesmo, sem regra nova de permissão (G134): quem
registrou fica em `registrada_por`. *"Na Van 2 hoje"* é aviso, não trava.
"""

import dataclasses
import datetime
from collections import defaultdict

from django.db import transaction

from agendamentos.models import Agendamento, EquipeVan, StatusAgendamento
from contas.models import Membro
from fornecedores.models import Profissional, Van
from nucleo.tempo import agora, fuso_parede, hoje_parede, instante_local

# Saem da agenda (§3.7.3) e não são atendimento da van no dia.
_FORA_DA_FILA = (StatusAgendamento.CANCELADO, StatusAgendamento.EXPIRADO)

MENSAGEM_DIA_FUTURO = "A equipe se informa no dia do atendimento, ou depois dele para corrigir."
MENSAGEM_MOTORISTA = "Escolha quem dirige entre as pessoas do pet shop que dirigem."
MENSAGEM_ATENDE = "Escolha quem dá banho e tosa entre as pessoas do pet shop que atendem."
MENSAGEM_ATENDIMENTO = "Escolha um atendimento desta van neste dia."


class EquipeRecusada(Exception):
    """A mensagem vai para a tela como está (§10.6)."""


# ─── registrar ───


def informar_equipe(membro, van_uuid, dia, motorista_uuid, atende_uuid, a_partir_de_uuid=None):
    """Declara a equipe da van no dia `dia`, a partir do atendimento
    `a_partir_de_uuid` (nenhum = desde o começo do dia). Serve para informar,
    trocar no meio do dia e corrigir um dia passado — as três são a mesma
    declaração; a diferença é só o que ela cobre.

    `Van.DoesNotExist` para a van fora do escopo do membro (404, §16.1); o resto
    que não cabe é `EquipeRecusada`, com a mensagem da tela."""
    van = Van.objects.para(membro).select_related("fornecedor").get(uuid=van_uuid)
    if dia > hoje_parede():
        raise EquipeRecusada(MENSAGEM_DIA_FUTURO)
    pessoas = Profissional.objects.para(membro).filter(fornecedor_id=van.fornecedor_id, ativo=True)
    motorista = _pessoa(pessoas.filter(dirige=True), motorista_uuid, MENSAGEM_MOTORISTA)
    atende = _pessoa(pessoas.filter(atende=True), atende_uuid, MENSAGEM_ATENDE)
    a_partir_de = None
    if a_partir_de_uuid:
        janela_inicio, janela_fim = _janela(dia)
        try:
            a_partir_de = (
                Agendamento.objects.para(membro)
                .exclude(status__in=_FORA_DA_FILA)
                .get(uuid=a_partir_de_uuid, van=van, inicio__gte=janela_inicio, inicio__lt=janela_fim)
            )
        except (Agendamento.DoesNotExist, ValueError, TypeError):
            raise EquipeRecusada(MENSAGEM_ATENDIMENTO) from None
    with transaction.atomic():
        # Uma declaração por vez na van (§10.7): a ordem das linhas (`id`) é a
        # ordem em que valem, e o duplo toque não vira uma "troca" fantasma.
        Van.objects.select_for_update().filter(pk=van.pk).first()
        ultima = EquipeVan.objects.filter(van=van, data=dia).order_by("-id").first()
        if (
            ultima is not None
            and ultima.a_partir_de_id == (a_partir_de.pk if a_partir_de else None)
            and (ultima.motorista_id, ultima.atende_id) == (motorista.pk, atende.pk)
        ):
            return ultima
        return EquipeVan.objects.create(
            van=van,
            data=dia,
            a_partir_de=a_partir_de,
            a_partir_de_inicio=a_partir_de.inicio if a_partir_de else None,
            motorista=motorista,
            atende=atende,
            registrada_por=membro.user,
        )


def _pessoa(queryset, valor, mensagem):
    """A pessoa da unidade da van, ativa e com a função — profissional de outra
    empresa ou de outra unidade não existe aqui (§16.1) e volta como recusa."""
    try:
        return queryset.get(uuid=valor)
    except (Profissional.DoesNotExist, ValueError, TypeError):
        raise EquipeRecusada(mensagem) from None


def _janela(dia):
    return (
        instante_local(dia, datetime.time.min),
        instante_local(dia + datetime.timedelta(days=1), datetime.time.min),
    )


# ─── ler ───


def _chave_do_atendimento(agendamento):
    return (agendamento.inicio, agendamento.pk)


def _chave_da_declaracao(equipe):
    """Nulo é o começo do dia: vem antes de qualquer atendimento. A posição é a
    CONGELADA na declaração (`a_partir_de_inicio`): remarcar o atendimento da
    troca não move a troca (§4.17)."""
    if equipe.a_partir_de_id is None:
        return (datetime.datetime.min.replace(tzinfo=datetime.UTC), 0)
    return (equipe.a_partir_de_inicio, equipe.a_partir_de_id)


def equipe_efetiva(declaracoes, agendamento):
    """A equipe do atendimento: a declaração mais nova (`declaracoes` vem na
    ordem em que foram registradas) entre as que começam nele ou antes dele."""
    chave = _chave_do_atendimento(agendamento)
    efetiva = None
    for equipe in declaracoes:
        if _chave_da_declaracao(equipe) <= chave:
            efetiva = equipe
    return efetiva


def mesma_equipe(equipe, outra):
    return (
        equipe is not None
        and outra is not None
        and (equipe.motorista_id, equipe.atende_id) == (outra.motorista_id, outra.atende_id)
    )


@dataclasses.dataclass(frozen=True, slots=True)
class Correcao:
    """F17 — o cartão concluído cuja equipe foi trocada depois da conclusão."""

    equipe: EquipeVan  # a declaração que corrigiu
    anterior: EquipeVan  # quem estava antes
    por: str  # "dono" · "login bichofeliz.balcao"
    quando: str  # "às 14h20" · "hoje às 9h10" · "em 16/11 às 9h10"

    @property
    def antes(self):
        return quem_estava(self.anterior)


@dataclasses.dataclass(frozen=True, slots=True)
class EquipeDoAtendimento:
    """O que o cartão mostra: a equipe efetiva, o atendimento em que o trecho
    dela começa (*"Equipe da Van 1 a partir do Thor"*, F18) e a correção."""

    equipe: EquipeVan | None
    desde: Agendamento | None  # o primeiro atendimento do trecho; None = começo do dia
    correcao: Correcao | None = None

    @property
    def texto(self):
        return rotulo_no_passado(self.equipe) if self.equipe else ""

    @property
    def texto_agora(self):
        return rotulo(self.equipe) if self.equipe else "Equipe não informada"


@dataclasses.dataclass(frozen=True, slots=True)
class Trecho:
    """Um pedaço do dia com a mesma declaração: *"Desde o começo do dia"* ou
    *"A partir do Thor · 14h"* (F14)."""

    desde: Agendamento | None  # None = desde o começo do dia
    equipe: EquipeVan | None  # None = não informada
    pets: tuple  # os pets do trecho, para o *"Como fica"*

    @property
    def texto(self):
        return rotulo(self.equipe) if self.equipe else "Equipe não informada"


@dataclasses.dataclass(frozen=True, slots=True)
class ItemDaFolha:
    """Um atendimento no *"A partir de qual atendimento?"* (F15, F16)."""

    cartao: object  # o `Cartao` da agenda
    registro: EquipeDoAtendimento

    @property
    def concluido(self):
        return self.cartao.agendamento.status == StatusAgendamento.CONCLUIDO


@dataclasses.dataclass(frozen=True, slots=True)
class Opcao:
    pessoa: Profissional
    outra_van: Van | None  # *"na Van 2 hoje"* — aviso, não trava


@dataclasses.dataclass(frozen=True, slots=True)
class EquipeDoDia:
    """A equipe de uma van no dia — o cartão do topo da fila e a folha que troca."""

    van: Van
    dia: datetime.date
    passado: bool  # *"neste dia"* e *"Corrigir"* (F16, F17)
    atendimentos: tuple  # `ItemDaFolha`, na ordem da fila
    trechos: tuple
    declaracoes: tuple
    ultima_registrada: EquipeVan | None
    rodape: str  # *"Trocada às 13h05, pelo login …"* / *"Corrigida hoje às 9h10, pelo dono"*
    ultima_anterior: EquipeVan | None  # *"Mesma equipe"*: a última de um dia anterior
    motoristas: tuple  # `Opcao`, quem dirige
    atendentes: tuple  # `Opcao`, quem dá banho e tosa
    marcado: Agendamento | None  # o *"A partir de qual atendimento?"* que vem marcado

    @property
    def informada(self):
        return bool(self.declaracoes)

    @property
    def sem_equipe(self):
        """Algum atendimento do dia ainda sem equipe — o aviso do topo (F12)."""
        return not self.declaracoes or any(t.equipe is None for t in self.trechos)

    @property
    def atual(self):
        """A equipe *"de agora"*: a do último trecho (F19)."""
        return self.trechos[-1].equipe if self.trechos else None

    @property
    def anterior_ao_atual(self):
        """F19 — *"Desde o Thor · 14h. Antes, Paula dirigia e atendia."*"""
        return self.trechos[-2] if len(self.trechos) > 1 else None

    @property
    def antes_do_atual(self):
        anterior = self.anterior_ao_atual
        return quem_estava_no_imperfeito(anterior.equipe) if anterior and anterior.equipe else ""

    @property
    def texto_anterior(self):
        return rotulo(self.ultima_anterior) if self.ultima_anterior else ""


def equipes_da_agenda(membro, fornecedor, dia, recursos, cartoes, momento=None):
    """Uma `EquipeDoDia` por van da agenda (na ordem de `recursos`) e a
    `EquipeDoAtendimento` de cada cartão, por `agendamento.pk`. Três consultas
    para a unidade inteira, nunca uma por cartão."""
    momento = momento or agora()
    vans = [r for r in recursos if isinstance(r, Van)]
    por_van = defaultdict(list)
    for cartao in cartoes:
        if cartao.agendamento.van_id is not None:
            por_van[cartao.agendamento.van_id].append(cartao)
    declaracoes = defaultdict(list)
    for equipe in (
        EquipeVan.objects.para(membro)
        .filter(van__in=vans, data=dia)
        .select_related("motorista", "atende", "a_partir_de__pet", "registrada_por")
        .order_by("id")
    ):
        declaracoes[equipe.van_id].append(equipe)
    anteriores = _ultimas_anteriores(membro, vans, dia)
    autores = _autores(fornecedor, [e for lista in declaracoes.values() for e in lista])
    pessoas = list(
        Profissional.objects.para(membro).filter(fornecedor=fornecedor, ativo=True).order_by("nome", "id")
    )

    do_atendimento = {}
    lidas = {}
    for van in vans:
        cartoes_da_van = sorted(por_van.get(van.pk, []), key=lambda c: _chave_do_atendimento(c.agendamento))
        lista = declaracoes.get(van.pk, [])
        trechos, registros = _trechos(cartoes_da_van, lista, autores, dia, momento)
        do_atendimento.update(registros)
        lidas[van.pk] = (cartoes_da_van, lista, trechos)

    # *"na Van 2 hoje"*: a equipe de agora das OUTRAS vans do dia.
    agora_em = {van_id: (t[-1].equipe if t else None) for van_id, (_, _, t) in lidas.items()}
    equipes = []
    for van in vans:
        cartoes_da_van, lista, trechos = lidas[van.pk]
        em_outra = {}
        for outra_id, equipe in agora_em.items():
            if outra_id != van.pk and equipe is not None:
                outra = next(v for v in vans if v.pk == outra_id)
                em_outra.setdefault(equipe.motorista_id, outra)
                em_outra.setdefault(equipe.atende_id, outra)
        anterior = anteriores.get(van.pk)
        if anterior is not None and not _ainda_cabe(anterior, pessoas):
            anterior = None
        equipes.append(
            EquipeDoDia(
                van=van,
                dia=dia,
                passado=dia < momento.astimezone(fuso_parede()).date(),
                atendimentos=tuple(ItemDaFolha(c, do_atendimento[c.agendamento.pk]) for c in cartoes_da_van),
                trechos=tuple(trechos),
                declaracoes=tuple(lista),
                ultima_registrada=lista[-1] if lista else None,
                rodape=_rodape(lista, dia, autores, do_atendimento, momento),
                ultima_anterior=anterior,
                motoristas=tuple(Opcao(p, em_outra.get(p.pk)) for p in pessoas if p.dirige),
                atendentes=tuple(Opcao(p, em_outra.get(p.pk)) for p in pessoas if p.atende),
                marcado=_marcado(cartoes_da_van),
            )
        )
    return equipes, do_atendimento


def _trechos(cartoes_da_van, declaracoes, autores, dia, momento):
    """Os trechos do dia e o registro de cada atendimento da van."""
    trechos, registros = [], {}
    for cartao in cartoes_da_van:
        agendamento = cartao.agendamento
        equipe = equipe_efetiva(declaracoes, agendamento)
        if not trechos or trechos[-1][1] is not equipe:
            trechos.append([agendamento if trechos else None, equipe, []])
        trechos[-1][2].append(agendamento.pet)
        registros[agendamento.pk] = EquipeDoAtendimento(
            equipe=equipe,
            desde=trechos[-1][0],
            correcao=_correcao(agendamento, equipe, declaracoes, autores, dia, momento),
        )
    return [Trecho(desde, equipe, tuple(pets)) for desde, equipe, pets in trechos], registros


def _correcao(agendamento, equipe, declaracoes, autores, dia, momento):
    """Concluído, e a equipe dele foi registrada DEPOIS da conclusão, trocando
    quem estava: é correção (F16, F17). Informar pela primeira vez depois de
    concluir não é — não havia quem corrigir."""
    if equipe is None or agendamento.status != StatusAgendamento.CONCLUIDO:
        return None
    concluido_em = agendamento.fim_real or agendamento.fim
    if equipe.criado_em <= concluido_em:
        return None
    antes = equipe_efetiva(declaracoes[: declaracoes.index(equipe)], agendamento)
    if antes is None or mesma_equipe(antes, equipe):
        return None
    return Correcao(
        equipe=equipe,
        anterior=antes,
        por=autores.get(equipe.registrada_por_id, ""),
        quando=_quando(equipe.criado_em, dia, momento),
    )


def _rodape(declaracoes, dia, autores, registros, momento):
    """A linha de baixo do cartão da equipe: a última troca ou correção, com a
    hora e o login que a fez (F14, F17). A primeira declaração do dia não tem
    rodapé: é a equipe, não uma troca."""
    if not declaracoes:
        return ""
    ultima = declaracoes[-1]
    corrigiu = any(r.correcao is not None and r.correcao.equipe is ultima for r in registros.values())
    # A primeira declaração do dia, mesmo feita depois, não corrige nada: não
    # havia equipe antes (achado do `revisor-de-testes`).
    if len(declaracoes) == 1 and not corrigiu:
        return ""
    por = autores.get(ultima.registrada_por_id, "")
    quando = _quando(ultima.criado_em, dia, momento)
    if corrigiu:
        return f"Corrigida {quando}, pelo {por}"
    return f"Trocada {quando}, pelo {por}"


def _quando(instante, dia, momento):
    """*"às 13h05"* no próprio dia; *"hoje às 9h10"* ou *"em 16/11 às 9h10"* depois."""
    registrada = instante.astimezone(fuso_parede()).date()
    hora = _hora(instante)
    if registrada <= dia:
        return f"às {hora}"
    if registrada == momento.astimezone(fuso_parede()).date():
        return f"hoje às {hora}"
    return f"em {registrada:%d/%m} às {hora}"


def _hora(instante):
    local = instante.astimezone(fuso_parede())
    return f"{local.hour}h{local.minute:02d}" if local.minute else f"{local.hour}h"


def _autores(fornecedor, declaracoes):
    """*"dono"* ou *"login {usuário}"* — a tela não diz quem está logado, mas o
    registro diz quem registrou (F14, F17)."""
    ids = {e.registrada_por_id for e in declaracoes}
    if not ids:
        return {}
    donos = set(
        Membro.objects.filter(user_id__in=ids, empresa_id=fornecedor.empresa_id, papel=Membro.Papel.DONO).values_list(
            "user_id", flat=True
        )
    )
    usuarios = {e.registrada_por_id: e.registrada_por for e in declaracoes}
    return {uid: "dono" if uid in donos else f"login {usuarios[uid].username}" for uid in ids}


def _ultimas_anteriores(membro, vans, dia):
    """*"Mesma equipe"* (F12): a última equipe registrada de cada van num dia
    ANTERIOR — a que valia no fim daquele dia. O sistema só oferece; nunca copia
    sozinho (§4.21, §4.23)."""
    ultimas = {}
    for equipe in (
        EquipeVan.objects.para(membro)
        .filter(van__in=vans, data__lt=dia)
        .select_related("motorista", "atende")
        .order_by("van_id", "-data", "-id")
        .distinct("van_id")
    ):
        ultimas[equipe.van_id] = equipe
    return ultimas


def _ainda_cabe(equipe, pessoas):
    """A *"Mesma equipe"* só se oferece se as duas pessoas ainda estão ativas e
    com a função — senão o toque seria recusado."""
    ativas = {p.pk: p for p in pessoas}
    motorista, atende = ativas.get(equipe.motorista_id), ativas.get(equipe.atende_id)
    return motorista is not None and motorista.dirige and atende is not None and atende.atende


def _marcado(cartoes_da_van):
    """F15 — vem marcado o primeiro atendimento que ainda não começou; no dia
    que já terminou, o primeiro do dia (F16)."""
    for cartao in cartoes_da_van:
        agendamento = cartao.agendamento
        if agendamento.status == StatusAgendamento.AGENDADO and agendamento.inicio_real is None:
            return agendamento
    return cartoes_da_van[0].agendamento if cartoes_da_van else None


# ─── texto ───


def rotulo(equipe):
    """*"Dirige e atende: Paula"* · *"Dirige: Rui · Atende: Caio"* (F13, F14)."""
    if equipe.uma_pessoa:
        return f"Dirige e atende: {equipe.motorista.nome}"
    return f"Dirige: {equipe.motorista.nome} · Atende: {equipe.atende.nome}"


def rotulo_no_passado(equipe):
    """*"Atendeu e dirigiu: Paula"* · *"Atendeu: Caio · Dirigiu: Rui"* (F14)."""
    if equipe.uma_pessoa:
        return f"Atendeu e dirigiu: {equipe.atende.nome}"
    return f"Atendeu: {equipe.atende.nome} · Dirigiu: {equipe.motorista.nome}"


def quem_estava(equipe):
    """*"Paula atendeu e dirigiu"* · *"Caio atendeu e Rui dirigiu"* (F17)."""
    if equipe.uma_pessoa:
        return f"{equipe.atende.nome} atendeu e dirigiu"
    return f"{equipe.atende.nome} atendeu e {equipe.motorista.nome} dirigiu"


def quem_estava_no_imperfeito(equipe):
    """*"Paula dirigia e atendia"* · *"Rui dirigia e Caio atendia"* (F19)."""
    if equipe.uma_pessoa:
        return f"{equipe.motorista.nome} dirigia e atendia"
    return f"{equipe.motorista.nome} dirigia e {equipe.atende.nome} atendia"
