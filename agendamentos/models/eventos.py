"""AgendamentoEvento — estados, histórico e origem — §3.7.4, §3.7.5 (E2.5).

O log de quem-fez-o-quê do agendamento: append-only, **nunca UPDATE, nunca
DELETE**. A recusa mora no BANCO, num trigger (§10.10, decisão 1) — promessa
em docstring não sobrevive a um `.update()` distraído três etapas à frente, e
este é o registro que vira prova numa contestação.

⚠️ Por causa do trigger, **toda FK daqui é `PROTECT`**: `SET_NULL` emitiria
`UPDATE` e `CASCADE` emitiria `DELETE` na tabela, e apagar um usuário viraria
erro de banco. Combina com §16.4 — conta se anonimiza, não se apaga.

O dinheiro tem log próprio (`MovimentoFinanceiro`, §14.2); aqui não entra
valor nenhum.
"""

from django.conf import settings
from django.db import models
from django.db.models import F, Q

from nucleo.managers import QuerySetComDono
from nucleo.models import ModeloImutavel

from .reserva import Agendamento, StatusAgendamento


class TipoEvento(models.TextChoices):
    """Que ESPÉCIE de mudança foi — não qual status (§10.10, decisão 2).

    Se `tipo` repetisse o nome do status, `tipo=CANCELADO` com
    `para_status=CONCLUIDO` seria representável: dois campos para o mesmo
    fato, livres para se contradizer. O CHECK `evento_status_coerente_com_tipo`
    amarra `tipo` à nulidade de `de_status`/`para_status`.
    """

    CRIADO = "CRIADO", "Criado"
    TRANSICAO = "TRANSICAO", "Transição de status"
    REMANEJADO = "REMANEJADO", "Recurso remanejado"
    # Sem produtor na E2.5: é o espaço reservado da remarcação (§3.7.6), que
    # muda `inicio`/`fim` e fica fora da E2 inteira. Adia-se a funcionalidade,
    # nunca o espaço no modelo.
    REAGENDADO = "REAGENDADO", "Reagendado"
    # §3.7.5 (T-026) — o que o CLIENTE foi avisado sobre o deslize da fila:
    # `dados = {motivo, minutos}`. Não muda status, origem nem `inicio` — só
    # registra a mensagem que saiu (`notificacoes.md` §6.4).
    ATRASO_INFORMADO = "ATRASO_INFORMADO", "Atraso informado"
    # G122 (k), T-026 — *"Chegou"* na fila do dia: não é status (§3.7.2), mas numa
    # contestação de ausência é preciso saber quem tocou e quando
    # (`cancelamentos.md` §4.2 item 3). O horário fica em `chegada_real`.
    CHEGADA = "CHEGADA", "Chegada marcada"
    # T-031 — um toque do motorista do taxi dog numa parada: `dados = {passo,
    # parada, viagem, sentido}` e, no `A_CAMINHO`, `vez` (a 1ª, 2ª... chamada
    # deste pet — a faixa do *"desça"*, `MensagemEnviada`). Não é status
    # (§3.7.2): o horário fica na coluna da `ParadaTaxiDog` (§3.7.7).
    PASSO_TAXI_DOG = "PASSO_TAXI_DOG", "Passo do taxi dog"


class MotivoAtraso(models.TextChoices):
    """N9 (`notificacoes.md` §6.4) — a variante do aviso de atraso, escolhida
    pelo SISTEMA nesta ordem: trânsito confirmado → motivo deduzido → genérico.
    Vai em `AgendamentoEvento.dados["motivo"]` e em `MensagemEnviada.template`."""

    ANTERIOR_DEMOROU = "ANTERIOR_DEMOROU", "Atendimento anterior demorou"
    TRANSITO = "TRANSITO", "Trânsito (declarado e medido)"
    A_CAMINHO = "A_CAMINHO", "A caminho"
    GENERICO = "GENERICO", "Sem motivo"


class AtorTipo(models.TextChoices):
    """Quem CLICOU (§3.7.4)."""

    CLIENTE = "CLIENTE", "Cliente"
    FORNECEDOR = "FORNECEDOR", "Fornecedor"
    ADMIN = "ADMIN", "Admin da plataforma"
    SISTEMA = "SISTEMA", "Sistema"


class Origem(models.TextChoices):
    """Quem é RESPONSÁVEL (§3.7.4, §4.6) — é a origem que decide dinheiro e
    alimenta as métricas de confiabilidade, nunca o ator. O caso que prova a
    diferença é a recusa por atraso: `ator = CLIENTE`, `origem = FORNECEDOR`.

    ⚠️ A assimetria com `AtorTipo` é proposital: `ADMIN` é ator, `PLATAFORMA`
    é origem — o admin clica, a plataforma responde.
    """

    CLIENTE = "CLIENTE", "Cliente"
    FORNECEDOR = "FORNECEDOR", "Fornecedor"
    PLATAFORMA = "PLATAFORMA", "Plataforma"
    SISTEMA = "SISTEMA", "Sistema"
    # G61 (T-024, L26) — o cliente cancela ou remarca por um PEDIDO DE REMARCAÇÃO:
    # o dono mudou o horário ou o roteiro (`cancelamentos.md` §5.5). Nem CLIENTE
    # nem FORNECEDOR: estorno integral, fora da confiabilidade do fornecedor,
    # separada nos relatórios, e a remarcação não consome as 2 tardias.
    MUDANCA_AGENDA_FORNECEDOR = "MUDANCA_AGENDA_FORNECEDOR", "Mudança na agenda do fornecedor"


class MotivoCancelamento(models.TextChoices):
    """C7 (`cancelamentos.md` §5.2) — lista fechada, não texto livre: é o que
    distingue imprevisto legítimo de descaso ao avaliar confiabilidade. O texto
    do `OUTRO` vai em `dados["motivo_texto"]`.

    ⚠️ "Obrigatório quando quem cancela é o fornecedor" é regra de **fechar o
    dia** (`cancelamentos.md` §5.1) e não existe na E2.5 — §10.10, decisão 3.
    """

    SAUDE = "SAUDE", "Saúde"
    PROBLEMA_NO_VEICULO = "PROBLEMA_NO_VEICULO", "Problema no veículo"
    PROBLEMA_NO_ESTABELECIMENTO = "PROBLEMA_NO_ESTABELECIMENTO", "Problema no estabelecimento"
    FALTA_DE_PROFISSIONAL = "FALTA_DE_PROFISSIONAL", "Falta de profissional"
    OUTRO = "OUTRO", "Outro"


class QuerySetDoEvento(QuerySetComDono):
    """§16.1 — empresa e fornecedor chegam por join, como em
    `QuerySetDoAgendamento`: o evento só tem `agendamento_id`."""

    campo_empresa = "agendamento__reserva__fornecedor__empresa_id"
    campo_fornecedor = "agendamento__reserva__fornecedor_id"


class AgendamentoEvento(ModeloImutavel):
    """§3.7.5 — uma linha por mudança. O `em` do §3.7.5 é o `criado_em`
    herdado do `ModeloImutavel`, como a `Reserva` faz com o `criada_em` do
    §3.6.2; `ModeloImutavel` não tem `atualizado_em` de propósito — dar essa
    coluna a um registro que nunca é atualizado seria um campo que mente.

    ⚠️ `CANCELADO` e `REAGENDADO` gravam a **antecedência calculada** em
    `dados["antecedencia_minutos"]`, medida contra `inicio` (§4.17) —
    recomputar depois é impossível, porque `agora()` já passou.
    """

    agendamento = models.ForeignKey(Agendamento, on_delete=models.PROTECT, related_name="eventos")
    tipo = models.CharField(max_length=16, choices=TipoEvento.choices)
    de_status = models.CharField(max_length=20, choices=StatusAgendamento.choices, null=True, blank=True)
    para_status = models.CharField(max_length=20, choices=StatusAgendamento.choices, null=True, blank=True)
    # PROTECT e nulável: nulo é o ator SISTEMA (expiração, varredura), que não
    # tem usuário. Ver o aviso do topo — SET_NULL seria um UPDATE no log.
    ator_user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="eventos_de_agendamento",
    )
    ator_tipo = models.CharField(max_length=10, choices=AtorTipo.choices)
    # §4.6 — campo PRÓPRIO, nunca derivado de `ator_tipo`.
    origem = models.CharField(max_length=25, choices=Origem.choices)
    motivo = models.CharField(max_length=30, choices=MotivoCancelamento.choices, null=True, blank=True)
    # `antecedencia_minutos`, `motivo_texto`, o de/para do remanejo e o
    # `{motivo, minutos}` do ATRASO_INFORMADO.
    dados = models.JSONField(default=dict, blank=True)

    objects = QuerySetDoEvento.as_manager()

    class Meta:
        verbose_name = "evento do agendamento"
        verbose_name_plural = "eventos do agendamento"
        indexes = [models.Index(fields=["agendamento", "criado_em"], name="evento_agendamento_em")]
        constraints = [
            # §10.10, decisão 2 — `tipo` e o par de status contam o mesmo fato;
            # o CHECK impede que contem versões diferentes dele.
            models.CheckConstraint(
                condition=(
                    Q(tipo=TipoEvento.CRIADO, de_status__isnull=True, para_status__isnull=False)
                    | (
                        Q(tipo=TipoEvento.TRANSICAO, de_status__isnull=False, para_status__isnull=False)
                        & ~Q(de_status=F("para_status"))
                    )
                    | Q(
                        tipo__in=[
                            TipoEvento.REMANEJADO,
                            TipoEvento.REAGENDADO,
                            TipoEvento.ATRASO_INFORMADO,
                            TipoEvento.CHEGADA,
                            TipoEvento.PASSO_TAXI_DOG,
                        ],
                        de_status__isnull=True,
                        para_status__isnull=True,
                    )
                ),
                name="evento_status_coerente_com_tipo",
                violation_error_message=(
                    "CRIADO tem só o status de destino; TRANSICAO tem os dois, diferentes; "
                    "REMANEJADO, REAGENDADO, ATRASO_INFORMADO, CHEGADA e PASSO_TAXI_DOG não mudam status."
                ),
            ),
            # `cancelamentos.md` §9 — motivo é "nulo exceto em cancelamento".
            models.CheckConstraint(
                condition=Q(motivo__isnull=True) | Q(para_status=StatusAgendamento.CANCELADO),
                name="evento_motivo_so_em_cancelamento",
                violation_error_message="Motivo só existe em cancelamento.",
            ),
        ]

    def __str__(self):
        if self.tipo == TipoEvento.TRANSICAO:
            return f"{self.criado_em:%d/%m %H:%M} · {self.de_status} → {self.para_status}"
        return f"{self.criado_em:%d/%m %H:%M} · {self.get_tipo_display()}"
