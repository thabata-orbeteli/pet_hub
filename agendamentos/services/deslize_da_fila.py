"""O deslize da fila do Pet Móvel — N5 e N9 (T-026, `notificacoes.md` §6.3, §6.4 ·
`docs/arch/modelagem-dados.md` §3.6.9, §3.7.5 · `marca-identidade.md` §6.4, §7.1).

**O produtor do `inicio_previsto`.** A fila de uma van num dia é a sequência dos
atendimentos dela pela hora COMBINADA; cada um só começa quando a van fica livre
do anterior e chega ao endereço:

```
anterior CONCLUIDO      → livre na conclusão real (`fim_real`)
anterior EM_ANDAMENTO   → livre em max(início real + duração combinada, agora)
anterior com "Chegou"   → livre em max(combinado, agora) + duração combinada
o que espera a van      → previsto = max(combinado, livre + deslocamento médio)
                                     + "Vai atrasar no trajeto?" do operador,
                          e nunca antes de agora enquanto a van não chegou
```

- **`inicio` nunca muda** — só `inicio_previsto`/`fim_previsto` (§3.6.9). O
  previsto do que já chegou fica como estava: é o histórico do deslize.
- **O deslize é medido contra o combinado** (`cancelamentos.md` §7.2): é ele que
  decide os avisos, nunca a última estimativa.
- **Só a van**: no Pet Móvel a van é o pet shop e a fila é dela (`notificacoes.md`
  §6). No Pet Shop o cliente vai à loja, e o deslize de lá fica para quando for
  pedido (ver o PR da T-026).

**O aviso (N5):** a partir de `DESLIZE_PRIMEIRO_AVISO_MINUTOS` de deslize, e de novo
a cada `DESLIZE_NOVO_AVISO_MINUTOS`, até a consulta de `ATRASO_CONSULTA_MINUTOS`
(`cancelamentos.md` §7, fora daqui). Recebe quem a van ainda não alcançou e tem o
previsto no futuro. Cada faixa sai uma vez só: a trava é o `UNIQUE` de
`MensagemEnviada` (`docs/arch/motor-notificacoes.md` §15.2, a faixa na chave). É
operacional — não espera a janela de silêncio (§15.3). No MVP nada sai para a
Meta: a linha nasce `SIMULADA`, como a régua da T-022.

**O motivo (N9) muda só o texto**, nesta ordem: trânsito confirmado → deduzido →
genérico. *Trânsito* só com a declaração do dia **e** a medição acima do
deslocamento médio; só uma das duas vira *"a caminho"*.

Concorrência: quem escreve o previsto trava a **van** e depois os agendamentos da
fila dela, em `(inicio, id)` (a mesma ordem do remanejo, recurso → agendamento,
§10.9, §10.7) — o "Chegou" de outro tablet ou um cancelamento que chega no meio
espera o commit, e o aviso nunca sai sobre um estado que já mudou. As ações da fila
travam um agendamento só e não pedem a van, então não há ciclo.

**Uma mensagem por reserva** (`notificacoes.md` §1.1): o tutor com dois pets na van
recebe um aviso, com a faixa do primeiro pet que a van ainda não alcançou.
"""

import dataclasses
import datetime
import logging

from django.db import IntegrityError, transaction
from django.db.models import F

from agendamentos.models import (
    Agendamento,
    AtorTipo,
    MotivoAtraso,
    Origem,
    StatusAgendamento,
    TipoEvento,
    TransitoPesado,
)
from agendamentos.services.eventos import registrar_evento
from fornecedores.models import Van
from notificacoes.models import MensagemEnviada, StatusEntrega, TipoMensagem
from nucleo.parametros import parametro
from nucleo.tempo import agora, fuso_parede, instante_local

# *"Vai atrasar no trajeto?"* — os três botões do operador (`marca-identidade.md`
# §7.1). São as opções da tela, não um limite da regra.
AJUSTES_DE_TRAJETO = (15, 30, 45)

# Os que formam a fila da van. O Pix pendente não entra (não é atendimento ainda),
# e o que saiu da agenda — cancelado, expirado, ausente — não ocupa a van.
_NA_FILA = (StatusAgendamento.AGENDADO, StatusAgendamento.EM_ANDAMENTO, StatusAgendamento.CONCLUIDO)

_UM_MINUTO = datetime.timedelta(minutes=1)

logger = logging.getLogger(__name__)


class AjusteRecusado(Exception):
    """A mensagem vai para a tela como está (§10.6)."""


@dataclasses.dataclass(frozen=True, slots=True)
class Deslize:
    """A previsão de um atendimento que a van ainda não alcançou."""

    agendamento: Agendamento
    previsto: datetime.datetime
    minutos: int  # previsto − combinado, em minutos inteiros; nunca negativo
    motivo: str  # `MotivoAtraso`


def minutos_de_deslize(agendamento):
    """`inicio_previsto − inicio`, em minutos inteiros; 0 sem previsto. Nunca
    negativo: o previsto nunca é antes do combinado (§4.17)."""
    if agendamento.inicio_previsto is None:
        return 0
    return max(0, int((agendamento.inicio_previsto - agendamento.inicio) // _UM_MINUTO))


def limites_do_dia(dia):
    """O dia de PAREDE (§4.3), em UTC: [meia-noite, meia-noite seguinte)."""
    return instante_local(dia, datetime.time.min), instante_local(dia + datetime.timedelta(days=1), datetime.time.min)


def transito_declarado(van, dia):
    return TransitoPesado.objects.filter(van=van, data=dia).exists()


def fila_da_van(van, dia, *, travar=False):
    """A fila da van no dia, pela hora combinada. Com `travar`, as linhas ficam
    presas até o fim da transação (`FOR UPDATE OF` agendamento, na ordem
    `(inicio, id)`, §10.7): o "Chegou" de outro tablet ou o cancelamento que
    chega no meio espera, e o aviso nunca sai sobre um estado que já mudou.
    `van` é a `Van` ou o id dela."""
    inicio_do_dia, fim_do_dia = limites_do_dia(dia)
    consulta = Agendamento.objects.filter(
        van=van, status__in=_NA_FILA, inicio__gte=inicio_do_dia, inicio__lt=fim_do_dia
    ).order_by("inicio", "id")
    if travar:
        consulta = consulta.select_for_update(of=("self",))
    return list(consulta)


def _motivo(anterior, transito, deslocamento, momento):
    """N9 — `notificacoes.md` §6.4, a tabela das variantes, com "o anterior da
    mesma van" ao pé da letra: o cliente logo antes deste na fila."""
    if anterior is None:
        return MotivoAtraso.GENERICO  # o primeiro do dia não tem o que medir
    if anterior.status == StatusAgendamento.EM_ANDAMENTO:
        previsto_fim = (anterior.inicio_real or anterior.inicio) + (anterior.fim - anterior.inicio)
        return MotivoAtraso.ANTERIOR_DEMOROU if momento > previsto_fim else MotivoAtraso.GENERICO
    if anterior.status == StatusAgendamento.CONCLUIDO and anterior.fim_real is not None:
        medido = deslocamento is not None and momento - anterior.fim_real > datetime.timedelta(minutes=deslocamento)
        return MotivoAtraso.TRANSITO if transito and medido else MotivoAtraso.A_CAMINHO
    return MotivoAtraso.GENERICO


def calcular_fila(fila, *, deslocamento, transito, momento):
    """A conta pura, sem banco: `fila` pela hora combinada → `{pk: Deslize}` de
    quem a van ainda não alcançou (`AGENDADO` sem *"Chegou"*)."""
    deslocamento_td = datetime.timedelta(minutes=deslocamento or 0)
    # Ao minuto: a tela e o aviso falam em minutos, e um previsto com segundos
    # mudaria a cada varredura — um número que muda sem nada ter mudado (§4.18).
    momento = momento.replace(second=0, microsecond=0)
    livre = None  # quando a van fica livre do atendimento anterior
    anterior = None
    previsoes = {}
    for agendamento in fila:
        duracao = agendamento.fim - agendamento.inicio
        if agendamento.status == StatusAgendamento.CONCLUIDO:
            livre = agendamento.fim_real or agendamento.fim
        elif agendamento.status == StatusAgendamento.EM_ANDAMENTO:
            livre = max((agendamento.inicio_real or agendamento.inicio) + duracao, momento)
        elif agendamento.chegada_real is not None:
            livre = max(agendamento.inicio, momento) + duracao
        else:
            chegada = agendamento.inicio
            if livre is not None:
                # Pet da MESMA reserva logo antes: mesmo endereço, sem trajeto
                # entre os dois (`multiplos-pets.md` §3.1).
                mesma_casa = anterior is not None and anterior.reserva_id == agendamento.reserva_id
                chegada = max(chegada, livre + (datetime.timedelta(0) if mesma_casa else deslocamento_td))
            chegada += datetime.timedelta(minutes=agendamento.atraso_trajeto_minutos)
            # A van não chegou e o relógio passou: a previsão não fica no passado.
            previsto = max(chegada, momento)
            minutos = max(0, int((previsto - agendamento.inicio) // _UM_MINUTO))
            previsoes[agendamento.pk] = Deslize(
                agendamento, previsto, minutos, _motivo(anterior, transito, deslocamento, momento)
            )
            livre = previsto + duracao
        anterior = agendamento
    return previsoes


def faixa_do_aviso(minutos):
    """N5 — 0 = nada a avisar; 1 no primeiro limite, 2 depois de mais um passo,
    e assim por diante, até a consulta (fora daqui)."""
    primeiro = parametro("DESLIZE_PRIMEIRO_AVISO_MINUTOS")
    if minutos < primeiro or minutos >= parametro("ATRASO_CONSULTA_MINUTOS"):
        return 0
    return 1 + (minutos - primeiro) // parametro("DESLIZE_NOVO_AVISO_MINUTOS")


@transaction.atomic
def andar_fila_da_van(van_id, dia, momento=None, *, avisar=True):
    """Recalcula o previsto da fila da van no dia e, com `avisar`, registra os
    avisos de deslize que chegaram. Devolve os `Deslize` calculados.

    Chamado pela varredura (o worker, a cada minuto) e logo depois do toque em
    *"Vai atrasar no trajeto?"*. Idempotente: rodar de novo no mesmo minuto não
    muda nada nem avisa duas vezes."""
    momento = momento or agora()
    # Van antes dos agendamentos — a ordem do remanejo (recurso → agendamento, §10.9).
    # `of=("self",)`: o fornecedor é só lido — travá-lo a cada minuto seguraria as
    # reservas do móvel (D3b) e cruzaria com o `desativar_van` (G111 b).
    van = Van.objects.select_for_update(of=("self",)).select_related("fornecedor").get(pk=van_id)
    if van.fornecedor.deslocamento_medio_minutos is None:
        # O `clean()` exige no móvel (§3.5.4.5), mas um cadastro antigo pode não
        # ter: a previsão sai sem o trajeto e "trânsito" nunca confirma. Barulho,
        # não silêncio (§4.23).
        logger.warning("Deslize da fila: %s sem deslocamento médio — previsão sem o trajeto.", van.fornecedor)
    previsoes = calcular_fila(
        fila_da_van(van, dia, travar=True),
        deslocamento=van.fornecedor.deslocamento_medio_minutos,
        transito=transito_declarado(van, dia),
        momento=momento,
    )
    for deslize in previsoes.values():
        agendamento = deslize.agendamento
        fim_previsto = deslize.previsto + (agendamento.fim - agendamento.inicio)
        if (agendamento.inicio_previsto, agendamento.fim_previsto) == (deslize.previsto, fim_previsto):
            continue
        # As linhas estão travadas: o estado lido é o que vale até o commit.
        Agendamento.objects.filter(pk=agendamento.pk).update(
            inicio_previsto=deslize.previsto, fim_previsto=fim_previsto, atualizado_em=momento
        )
        agendamento.inicio_previsto, agendamento.fim_previsto = deslize.previsto, fim_previsto
    if avisar:
        for deslizes in _por_reserva(previsoes.values()).values():
            _avisar(deslizes, momento)
    return list(previsoes.values())


def _por_reserva(deslizes):
    """`notificacoes.md` §1.1: uma mensagem por RESERVA, mencionando os pets — o
    tutor com dois pets na van recebe um aviso, não dois."""
    grupos = {}
    for deslize in deslizes:
        grupos.setdefault(deslize.agendamento.reserva_id, []).append(deslize)
    return grupos


def _avisar(deslizes, momento):
    """Uma `MensagemEnviada` `DESLIZE_FILA` por reserva e por faixa
    (`agendamento` nulo, §1.1 — a trava é o `mensagem_unica_por_reserva`) e, junto,
    o `ATRASO_INFORMADO` em cada pet da reserva que o aviso cita (§3.7.5). A faixa
    e o motivo são os do PRIMEIRO pet da reserva que a van ainda não alcançou — é
    a chegada dele que o tutor espera. Mensagem e eventos na mesma transação:
    aviso sem registro, ou registro sem aviso, seria um log que mente."""
    primeiro = deslizes[0]
    faixa = faixa_do_aviso(primeiro.minutos)
    if faixa == 0 or primeiro.previsto <= momento:
        return None
    reserva_id = primeiro.agendamento.reserva_id
    chave = {
        "reserva_id": reserva_id,
        "agendamento": None,
        "tipo": TipoMensagem.DESLIZE_FILA,
        "faixa": faixa,
    }
    if MensagemEnviada.objects.filter(**chave).exists():
        return None
    try:
        with transaction.atomic():
            mensagem = MensagemEnviada.objects.create(
                **chave, template=primeiro.motivo, status_entrega=StatusEntrega.SIMULADA, enviada_em=momento
            )
            for deslize in deslizes:
                registrar_evento(
                    deslize.agendamento,
                    TipoEvento.ATRASO_INFORMADO,
                    ator_user=None,
                    ator_tipo=AtorTipo.SISTEMA,
                    # Informativo: a origem não é de ninguém, e o atraso não entra
                    # na confiabilidade nem no dinheiro (`cancelamentos.md` §7).
                    origem=Origem.SISTEMA,
                    dados={"motivo": primeiro.motivo, "minutos": primeiro.minutos},
                )
    except IntegrityError:
        # Só a colisão do UNIQUE é esperada (outra van da mesma reserva, na mesma
        # passada). Qualquer outra violação sobe — nunca vira silêncio (§4.23).
        if MensagemEnviada.objects.filter(**chave).exists():
            return None
        raise
    return mensagem


def vans_com_fila(dia):
    """As vans com atendimento ainda por fazer no dia."""
    inicio_do_dia, fim_do_dia = limites_do_dia(dia)
    return sorted(
        set(
            Agendamento.objects.filter(
                van__isnull=False,
                status__in=(StatusAgendamento.AGENDADO, StatusAgendamento.EM_ANDAMENTO),
                inicio__gte=inicio_do_dia,
                inicio__lt=fim_do_dia,
            ).values_list("van_id", flat=True)
        )
    )


def varrer_deslize(momento=None):
    """Uma passada: todas as vans com fila hoje. Uma transação por van — a trava
    de uma não segura as outras."""
    momento = momento or agora()
    dia = momento.astimezone(fuso_parede()).date()
    andadas, falhas = {}, []
    for van_id in vans_com_fila(dia):
        try:
            andadas[van_id] = andar_fila_da_van(van_id, dia, momento)
        except Exception:
            # Uma van com problema não segura o aviso das outras; e a falha não
            # some — log com o traceback, e a passada termina com erro (§4.23).
            logger.exception("Deslize da fila: a van %s falhou.", van_id)
            falhas.append(van_id)
    if falhas:
        raise RuntimeError(f"Deslize da fila: {len(falhas)} van(s) falharam: {falhas}.")
    return andadas


def tarefa_do_deslize():
    """A porta do worker (`nucleo/worker.py`), a cada minuto. Devolve quantas
    vans andaram, para o registro de sucesso do django-q2."""
    return len(varrer_deslize())


# ─── os controles do operador (`marca-identidade.md` §7.1) ───


def _van_do_membro(membro, van_uuid):
    """A van do escopo do membro (§16.1) — de outra empresa é `DoesNotExist`, o 404."""
    return Van.objects.para(membro).get(uuid=van_uuid)


def proximo_da_van(van, dia):
    """O próximo cliente da van: o primeiro que ela ainda não alcançou."""
    for agendamento in fila_da_van(van, dia):
        if agendamento.status == StatusAgendamento.AGENDADO and agendamento.chegada_real is None:
            return agendamento
    return None


def chamado_pela_conclusao(fila, agendamento):
    """O *"sua vez"* (`notificacoes.md` §6.1): quem a conclusão de `agendamento`
    chama — o **seguinte imediato** na `fila` da van (`fila_da_van`, pela hora
    combinada), se a van ainda não o alcançou (`AGENDADO` sem *"Chegou"*). `None`
    para o último da fila e para o seguinte que já chegou ou já está no banho.

    Literal ao §6.1, sem olhar o horário do seguinte (decisão da Thábata,
    11/12/2026): o primeiro do dia não é chamado por ninguém, e depois de um
    buraco no roteiro a chamada sai na conclusão do anterior — os dois são o
    **G125**. Regra única do motor de notificações e da folha *"Concluir e chamar
    o {próximo}"*, sobre a mesma consulta: o botão promete a chamada que o motor
    faz (§4.23) — salvo o estado mudar entre a tela aberta e a varredura seguinte
    (o *"Chegou"* do próximo, um cancelamento), e aí vale o estado novo."""
    posicao = next((i for i, outro in enumerate(fila) if outro.pk == agendamento.pk), None)
    if posicao is None or posicao + 1 == len(fila):
        return None
    seguinte = fila[posicao + 1]
    if seguinte.status == StatusAgendamento.AGENDADO and seguinte.chegada_real is None:
        return seguinte
    return None


@transaction.atomic
def ligar_transito(membro, van_uuid, ligado, momento=None):
    """*"Trânsito pesado hoje"*: liga ou desliga para a van, só no dia de hoje.
    Ligar duas vezes (dois tablets) é a mesma linha."""
    momento = momento or agora()
    van = _van_do_membro(membro, van_uuid)
    dia = momento.astimezone(fuso_parede()).date()
    if ligado:
        TransitoPesado.objects.get_or_create(van=van, data=dia, defaults={"ligado_por": membro.user})
    else:
        TransitoPesado.objects.filter(van=van, data=dia).delete()
    return van


def atrasar_trajeto(membro, van_uuid, minutos, momento=None):
    """*"Vai atrasar no trajeto?"*: soma na chegada do PRÓXIMO cliente da van —
    nunca no combinado (§3.6.9) — e recalcula a fila na hora. O aviso ao tutor
    sai pela varredura, pelas mesmas faixas do N5."""
    if minutos not in AJUSTES_DE_TRAJETO:
        raise AjusteRecusado("Escolha +15, +30 ou +45 min.")
    momento = momento or agora()
    van = _van_do_membro(membro, van_uuid)
    dia = momento.astimezone(fuso_parede()).date()
    with transaction.atomic():
        Van.objects.select_for_update().get(pk=van.pk)
        proximo = proximo_da_van(van, dia)
        if proximo is None:
            raise AjusteRecusado(f"A {van} não tem próximo cliente hoje.")
        atualizados = Agendamento.objects.filter(
            pk=proximo.pk, status=StatusAgendamento.AGENDADO, chegada_real__isnull=True
        ).update(atraso_trajeto_minutos=F("atraso_trajeto_minutos") + minutos, atualizado_em=momento)
        if not atualizados:
            raise AjusteRecusado(f"A {van} já chegou ao próximo cliente.")
    andar_fila_da_van(van.pk, dia, momento, avisar=False)
    proximo.refresh_from_db()
    return proximo
