"""Avaliação do pet shop e contestação do não comparecimento (T-034).

`docs/arch/telas.md` §17.11.7, §17.11.16 · `cancelamentos.md` §4.2, §6.3, §8.1 ·
`docs/produto.md`, *Avaliação pós-serviço*.

**Avaliação:** estrelas + comentário, **uma por pet atendido** — o pet atendido é
o `Agendamento` `CONCLUIDO`. Só a do **pet shop** no MVP; a do profissional é step
2 e já tem o espaço: o `alvo` (§1 — adiar a funcionalidade, nunca o espaço no
modelo). *"Coletar agora, exibir depois"*: a nota só aparece com 10+ avaliações e
sempre com a quantidade (`agendamentos.services.avaliacao`).

**Contestação:** uma por pet declarado `NAO_COMPARECEU`, dentro de 24 horas corridas
da declaração (§6.3). Quem resolve é o admin da plataforma (no MVP, pelo Admin);
o agendamento **não muda de status** — `NAO_COMPARECEU` é terminal (§3.7.2), e a
decisão mora aqui, com autor e horário.
"""

from django.conf import settings
from django.db import models
from django.db.models import Q

from nucleo.managers import QuerySetComDono
from nucleo.models import ModeloBase


class _QuerySetPeloAgendamento(QuerySetComDono):
    """§16.1 — empresa e fornecedor chegam por join, como no `AgendamentoEvento`."""

    campo_empresa = "agendamento__reserva__fornecedor__empresa_id"
    campo_fornecedor = "agendamento__reserva__fornecedor_id"


class Avaliacao(ModeloBase):
    class Alvo(models.TextChoices):
        PET_SHOP = "PET_SHOP", "Pet shop"
        # PROFISSIONAL — step 2 (`docs/produto.md`, *Avaliação pós-serviço*).

    agendamento = models.ForeignKey(
        "agendamentos.Agendamento", on_delete=models.PROTECT, related_name="avaliacoes"
    )
    alvo = models.CharField(max_length=12, choices=Alvo.choices, default=Alvo.PET_SHOP)
    nota = models.PositiveSmallIntegerField()
    comentario = models.TextField(blank=True, default="")

    objects = _QuerySetPeloAgendamento.as_manager()

    class Meta:
        verbose_name = "avaliação"
        verbose_name_plural = "avaliações"
        constraints = [
            # Uma por pet atendido, por alvo — o duplo toque em "Enviar" vira
            # IntegrityError, não duas notas (§4.19).
            models.UniqueConstraint(fields=["agendamento", "alvo"], name="avaliacao_uma_por_pet_e_alvo"),
            models.CheckConstraint(
                condition=Q(nota__gte=1, nota__lte=5),
                name="avaliacao_nota_de_1_a_5",
                violation_error_message="A nota vai de 1 a 5 estrelas.",
            ),
        ]

    def __str__(self):
        return f"{self.nota}★ · {self.agendamento_id}"


class ContestacaoNaoComparecimento(ModeloBase):
    class Estado(models.TextChoices):
        ABERTA = "ABERTA", "Aguardando a equipe"
        ACEITA = "ACEITA", "Aceita"
        RECUSADA = "RECUSADA", "Recusada"

    agendamento = models.OneToOneField(
        "agendamentos.Agendamento", on_delete=models.PROTECT, related_name="contestacao"
    )
    texto = models.TextField()
    estado = models.CharField(max_length=8, choices=Estado.choices, default=Estado.ABERTA)
    # A decisão do admin (§6.3): quem e quando. PROTECT, como o log — conta se
    # anonimiza, não se apaga (§16.4).
    decidida_em = models.DateTimeField(null=True, blank=True)
    decidida_por = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="contestacoes_decididas",
    )
    resposta = models.TextField(blank=True, default="")

    objects = _QuerySetPeloAgendamento.as_manager()

    class Meta:
        verbose_name = "contestação de não comparecimento"
        verbose_name_plural = "contestações de não comparecimento"
        constraints = [
            # §4.19 — decidida tem autor e horário; aberta não tem nenhum dos dois.
            models.CheckConstraint(
                condition=Q(estado="ABERTA", decidida_em__isnull=True, decidida_por__isnull=True)
                | (~Q(estado="ABERTA") & Q(decidida_em__isnull=False, decidida_por__isnull=False)),
                name="contestacao_decidida_com_autor",
                violation_error_message="Contestação decidida tem autor e horário; aberta não tem.",
            ),
            models.CheckConstraint(
                condition=~Q(texto=""),
                name="contestacao_com_texto",
                violation_error_message="Conte o que houve.",
            ),
        ]

    def __str__(self):
        return f"Contestação · {self.agendamento_id} · {self.get_estado_display()}"
