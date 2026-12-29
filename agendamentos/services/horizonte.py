"""O horizonte de vagas do móvel — §3.5.5.5, §4.23.1 caso 4 (T-018, E4).

O roteiro semanal (`PadraoParadaMovel`) GERA as vagas concretas (`ParadaMovel`)
para o horizonte rolante — a sexta ocorrência de §4.14. O dado continua sendo a
vaga concreta: o gerador só CRIA o que falta e nunca mexe numa parada que já
existe — ativa, fechada ou editada pelo dono. Por isso editar uma semana não
mexe nas outras, e gerar duas vezes não duplica.

**"Já existe" é por SEMANA do roteiro, não pelo lugar atual da parada.** Uma
data da linha do roteiro está coberta se (a) já há parada naquele fornecedor,
região, data e horário (o UNIQUE — inclusive a declarada à mão), ou (b) a
linha já gerou parada naquela semana (`origem_padrao` + semana ISO). Sem o
(b), a parada que o dono mudou de horário, cidade ou dia voltaria no lugar
antigo na geração seguinte — e a linha do roteiro mudada (15h → 16h) dobraria
as semanas já geradas. Mudar as semanas já geradas quando o roteiro muda é a
tela da T-023 (§17.11.10), não o gerador.

O horizonte é a antecedência máxima (`ANTECEDENCIA_MAXIMA_DIAS`, 3.5.7): vaga
além dele ninguém consegue reservar.

**Sob o lock do teto (D3).** Cada parada nasce por `declarar_parada` — o mesmo
caminho do Admin —, que trava o `Fornecedor` e confere a declaração e o teto
Σ vagas ≤ vans. A geração de um fornecedor roda numa transação só, com o
`Fornecedor` travado ANTES de ler o que já existe: duas gerações simultâneas
se serializam nele, e a segunda enxerga o que a primeira criou.

**A geração nunca falha por uma parada** (3.5.5.10): a linha do roteiro que
estoura o teto, ou que perdeu a cobertura da região, fica sem aquela parada —
recusada, contada e avisada —, e o resto segue. Parar o gerador encolheria o
horizonte em silêncio, que é exatamente a falha do §4.23.1 caso 4.

**A van escolhida na linha** (3.5.5.10, T-028) é copiada para cada parada que
nasce; a que não cabe ali (em outro lugar no horário, inativa) fica de fora —
a parada nasce *"Qualquer van"* para ela, a aba *"Próximas semanas"* mostra o
alerta e a geração segue (§4.23.1 caso 4).

**O alarme** é `alertar_horizonte_curto`: buraco do roteiro até
hoje + `HORIZONTE_MINIMO_DIAS` vira `logger.error` — evento no Sentry, o
alerta da PLATAFORMA (`docs/arch/hospedagem.md` §13.5; o dono só vê *"Vagas
abertas até {data}"*, `docs/arch/telas.md` §17.11.10, na T-023). Pega o
gerador parado E a linha recusada todo dia: as duas deixam o mesmo buraco.

Quem agenda é o worker (T-021): `tarefa_do_horizonte`, diária (§10.4).
"""

import dataclasses
import datetime
import logging

from django.core.exceptions import ValidationError
from django.db import transaction

from agendamentos.models import PadraoParadaMovel, ParadaMovel
from agendamentos.services.parada_movel import TetoDeVansEstourado, copiar_escolhas, declarar_parada, escolhidas
from fornecedores.models import Fornecedor
from nucleo.parametros import parametro
from nucleo.tempo import agora, hoje_parede, instante_local

logger = logging.getLogger(__name__)

# Linha do roteiro criada ou mudada há menos que isto ainda não passou pelo
# gerador diário: o buraco dela não é alarme. Estrutura do agendamento diário
# (§10.4), não regra de negócio — por isso não está em `nucleo/parametros.py`.
CARENCIA_DO_ROTEIRO_NOVO = datetime.timedelta(days=1)


@dataclasses.dataclass(frozen=True, slots=True)
class Recusa:
    """Uma parada que o roteiro pedia e a declaração recusou."""

    padrao: PadraoParadaMovel
    data: datetime.date
    motivo: str


@dataclasses.dataclass(slots=True)
class ResultadoDaGeracao:
    criadas: int = 0
    ja_existiam: int = 0
    recusas: list[Recusa] = dataclasses.field(default_factory=list)
    # 3.5.5.10 — (parada, van) da van escolhida na linha que não coube na parada
    # gerada (em outro lugar, inativa): a parada nasceu sem ela.
    vans_de_fora: list = dataclasses.field(default_factory=list)
    # Fornecedores cuja geração quebrou por erro inesperado — logados com
    # traceback; os outros seguiram.
    falhas: list[int] = dataclasses.field(default_factory=list)


@dataclasses.dataclass(frozen=True, slots=True)
class HorizonteCurto:
    """A primeira data, até hoje + `HORIZONTE_MINIMO_DIAS`, em que a linha do
    roteiro não tem parada."""

    padrao: PadraoParadaMovel
    primeira_data_sem_parada: datetime.date

    @property
    def fornecedor(self):
        return self.padrao.fornecedor


def _datas_do_padrao(padrao, primeira, ultima):
    """As datas de `[primeira, ultima]` no dia da semana do padrão."""
    dias = (padrao.dia_semana - primeira.weekday()) % 7
    data = primeira + datetime.timedelta(days=dias)
    while data <= ultima:
        yield data
        data += datetime.timedelta(days=7)


def _chave(fornecedor_id, regiao_id, data, horario_inicio):
    """O UNIQUE `parada_movel_unica` — o que o gerador e o alarme comparam."""
    return (fornecedor_id, regiao_id, data, horario_inicio)


def _semana(data):
    return data.isocalendar()[:2]


def _cobertura(fornecedor_ids, primeira, ultima):
    """O que já cobre as datas de `[primeira, ultima]`: as chaves do UNIQUE e
    as semanas que cada linha do roteiro já gerou. A janela das semanas tem
    uma semana de folga para cada lado: a parada gerada pode ter sido movida
    de dia dentro da semana dela."""
    existentes = set(
        ParadaMovel.objects.filter(
            fornecedor_id__in=fornecedor_ids, data__gte=primeira, data__lte=ultima
        ).values_list("fornecedor_id", "regiao_id", "data", "horario_inicio")
    )
    folga = datetime.timedelta(days=7)
    semanas = {
        (origem, _semana(data))
        for origem, data in ParadaMovel.objects.filter(
            fornecedor_id__in=fornecedor_ids,
            origem_padrao__isnull=False,
            data__gte=primeira - folga,
            data__lte=ultima + folga,
        ).values_list("origem_padrao_id", "data")
    }
    return existentes, semanas


def _coberta(padrao, data, existentes, semanas):
    return (
        _chave(padrao.fornecedor_id, padrao.regiao_id, data, padrao.horario_inicio) in existentes
        or (padrao.pk, _semana(data)) in semanas
    )


def _padroes_ativos():
    return PadraoParadaMovel.objects.filter(ativo=True, fornecedor__tipo=Fornecedor.Tipo.MOVEL)


# ─── O gerador ───


def gerar_horizonte_do_fornecedor(fornecedor_id):
    """Cria, para cada linha ATIVA do roteiro do fornecedor, a parada de cada
    data de hoje até hoje + `ANTECEDENCIA_MAXIMA_DIAS` que ainda não está
    coberta (`_coberta`: o UNIQUE da parada, ou a semana já gerada). Parada
    cujo início já passou não nasce. Numa transação, com o `Fornecedor`
    travado antes de ler o que existe (D3); cada parada num savepoint
    (`declarar_parada` é atômica), então a recusa de uma não desfaz as outras.
    """
    resultado = ResultadoDaGeracao()
    hoje = hoje_parede()
    ultima = hoje + datetime.timedelta(days=parametro("ANTECEDENCIA_MAXIMA_DIAS"))
    momento = agora()
    with transaction.atomic():
        # D3 — o mesmo FOR UPDATE de `conferir_parada`, tomado ANTES da leitura
        # do que já existe: a segunda geração simultânea espera aqui.
        Fornecedor.objects.select_for_update().get(pk=fornecedor_id)
        padroes = list(
            _padroes_ativos()
            .filter(fornecedor_id=fornecedor_id)
            .select_related("regiao")
            .order_by("horario_inicio", "id")
        )
        if not padroes:
            return resultado
        existentes, semanas = _cobertura([fornecedor_id], hoje, ultima)
        vans_da_linha = {padrao.pk: escolhidas(padrao) for padrao in padroes}
        # Ordem de data, depois de horário: com duas linhas disputando o teto
        # no mesmo instante, a primeira declarada fica — sempre a mesma.
        pedidas = sorted(
            ((data, padrao) for padrao in padroes for data in _datas_do_padrao(padrao, hoje, ultima)),
            key=lambda par: (par[0], par[1].horario_inicio, par[1].id),
        )
        for data, padrao in pedidas:
            if _coberta(padrao, data, existentes, semanas):
                resultado.ja_existiam += 1
                continue
            if instante_local(data, padrao.horario_inicio) <= momento:
                continue
            parada = ParadaMovel(
                fornecedor_id=fornecedor_id,
                regiao=padrao.regiao,
                data=data,
                horario_inicio=padrao.horario_inicio,
                vagas=padrao.vagas,
                origem_padrao=padrao,
            )
            try:
                declarar_parada(parada)
            except TetoDeVansEstourado as erro:
                resultado.recusas.append(Recusa(padrao, data, str(erro)))
                continue
            except ValidationError as erro:
                resultado.recusas.append(Recusa(padrao, data, "; ".join(erro.messages)))
                continue
            if vans_da_linha[padrao.pk]:
                # 3.5.5.10 — a van que não cabe fica de fora; a geração segue.
                for van in copiar_escolhas(parada, vans_da_linha[padrao.pk]):
                    resultado.vans_de_fora.append((parada, van))
            existentes.add(_chave(fornecedor_id, padrao.regiao_id, data, padrao.horario_inicio))
            semanas.add((padrao.pk, _semana(data)))
            resultado.criadas += 1
        recusadas = len(resultado.recusas)
        if recusadas:
            # Aviso, não erro: o alarme do buraco (`alertar_horizonte_curto`) é
            # quem vira evento — uma vez por fornecedor, não por parada.
            primeira = resultado.recusas[0]
            logger.warning(
                "Gerador do horizonte (§3.5.5.5): fornecedor id=%s teve %s parada(s) do roteiro recusada(s); "
                "a primeira em %s: %s",
                fornecedor_id,
                recusadas,
                primeira.data.isoformat(),
                primeira.motivo,
            )
        if resultado.vans_de_fora:
            parada, van = resultado.vans_de_fora[0]
            logger.warning(
                "Gerador do horizonte (§3.5.5.10): fornecedor id=%s teve %s van(s) escolhida(s) no roteiro "
                "que não couberam na parada gerada; a primeira, van id=%s em %s.",
                fornecedor_id,
                len(resultado.vans_de_fora),
                van.pk,
                parada.data.isoformat(),
            )
    return resultado


def gerar_horizonte():
    """Todos os móveis com roteiro ativo. Um fornecedor que quebra por erro
    inesperado é logado com traceback e não impede os outros (§4.23); a
    transação dele volta inteira, e a contagem dele não entra no total."""
    resultado = ResultadoDaGeracao()
    fornecedores = _padroes_ativos().order_by("fornecedor_id").values_list("fornecedor_id", flat=True).distinct()
    for fornecedor_id in fornecedores:
        try:
            do_fornecedor = gerar_horizonte_do_fornecedor(fornecedor_id)
        except Exception:
            logger.exception("Gerador do horizonte (§3.5.5.5) quebrou no fornecedor id=%s.", fornecedor_id)
            resultado.falhas.append(fornecedor_id)
            continue
        resultado.criadas += do_fornecedor.criadas
        resultado.ja_existiam += do_fornecedor.ja_existiam
        resultado.recusas.extend(do_fornecedor.recusas)
        resultado.vans_de_fora.extend(do_fornecedor.vans_de_fora)
    return resultado


# ─── O alarme (§4.23.1 caso 4) ───


def horizontes_curtos():
    """Cada linha ATIVA do roteiro de fornecedor móvel `APROVADO` com alguma
    data, de amanhã até hoje + `HORIZONTE_MINIMO_DIAS`, que não está coberta —
    o mesmo `_coberta` do gerador —, com a primeira dessas datas. Parada
    fechada ou movida pelo dono conta: foi gerada, e o dono decidiu. Linha criada ou mudada há menos de
    `CARENCIA_DO_ROTEIRO_NOVO` fica de fora: o gerador diário ainda não passou
    por ela. Leitura, sem lock; três queries."""
    hoje = hoje_parede()
    primeira = hoje + datetime.timedelta(days=1)
    limite = hoje + datetime.timedelta(days=parametro("HORIZONTE_MINIMO_DIAS"))
    padroes = list(
        _padroes_ativos()
        .filter(fornecedor__status=Fornecedor.Status.APROVADO, atualizado_em__lte=agora() - CARENCIA_DO_ROTEIRO_NOVO)
        .select_related("fornecedor", "regiao")
        .order_by("fornecedor_id", "dia_semana", "horario_inicio", "id")
    )
    if not padroes:
        return []
    existentes, semanas = _cobertura({padrao.fornecedor_id for padrao in padroes}, primeira, limite)
    curtos = []
    for padrao in padroes:
        for data in _datas_do_padrao(padrao, primeira, limite):
            if not _coberta(padrao, data, existentes, semanas):
                curtos.append(HorizonteCurto(padrao, data))
                break
    return curtos


def alertar_horizonte_curto():
    """`logger.error` — evento no Sentry — uma vez por fornecedor com horizonte
    curto, com a primeira data sem parada. Devolve a lista de
    `horizontes_curtos()`, para quem quiser mostrar."""
    curtos = horizontes_curtos()
    por_fornecedor = {}
    for curto in curtos:
        por_fornecedor.setdefault(curto.padrao.fornecedor_id, []).append(curto)
    for fornecedor_id, linhas in por_fornecedor.items():
        primeira = min(linha.primeira_data_sem_parada for linha in linhas)
        logger.error(
            "Horizonte de vagas curto (§4.23.1 caso 4): fornecedor id=%s tem %s linha(s) do roteiro sem parada "
            "antes de %s dias; a primeira data sem parada é %s.",
            fornecedor_id,
            len(linhas),
            parametro("HORIZONTE_MINIMO_DIAS"),
            primeira.isoformat(),
        )
    return curtos


def tarefa_do_horizonte():
    """O que o worker agenda, diário (§10.4, T-021): gera e, aconteça o que
    acontecer com a geração, confere o horizonte — o alarme existe justamente
    para o dia em que o gerador quebra. Se algo falhou, a passada termina com erro
    depois de tudo — a `Failure` que o bloco "Saúde" conta (G151 (b))."""
    resultado, quebradas = None, []
    # G122 (b), T-024 — a rede: parada que só ficou por cliente e esvaziou por um
    # caminho que não fechou na hora (cancelamento, não comparecimento). ANTES
    # de gerar: a vaga que fecha aqui libera o teto para a parada que o gerador
    # cria (revisor de agenda).
    # E o pedaço do Pet Shop que ficou aberto só pelo cliente de um período e
    # que ele deixou por outro caminho que não o pedido (T-024).
    from agendamentos.services.pedido_remarcacao import fechar_buracos_do_periodo, fechar_esvaziadas

    try:
        fechar_esvaziadas()
    except Exception:
        logger.exception("Fechar as paradas esvaziadas (G122 b) falhou.")
        quebradas.append("fechar as paradas esvaziadas")
    try:
        fechar_buracos_do_periodo()
    except Exception:
        logger.exception("Fechar os pedaços do período (T-024) falhou.")
        quebradas.append("fechar os pedaços do período")
    try:
        resultado = gerar_horizonte()
    except Exception:
        logger.exception("Gerador do horizonte (§3.5.5.5) quebrou antes de terminar.")
        quebradas.append("gerar o horizonte")
    finally:
        curtos = alertar_horizonte_curto()
    if resultado is not None and resultado.falhas:
        quebradas.append(f"gerar {len(resultado.falhas)} fornecedor(es): {resultado.falhas}")
    if quebradas:
        raise RuntimeError(f"Horizonte de vagas: falhou em {'; '.join(quebradas)}.")
    return resultado, curtos
