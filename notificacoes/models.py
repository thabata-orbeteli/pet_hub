"""O log do motor de notificações — `docs/arch/motor-notificacoes.md` §15.2 (T-022).

`MensagemEnviada` é a trava da varredura: o motor roda a cada minuto e o
`UNIQUE` é o que impede a mesma mensagem duas vezes — a mesma família do
webhook (`docs/arch/financeiro.md` §14.3). No MVP nada sai para a Meta: a linha
nasce `SIMULADA` (`docs/produto.md`, *Notificações*; envio real é step 2).
"""

from django.db import models
from django.db.models import Q

from nucleo.managers import QuerySetComDono
from nucleo.models import ModeloBase


class TipoMensagem(models.TextChoices):
    """§15.2 — a lista inteira, já com o espaço das que outras tarefas produzem.
    A régua de confirmação (M1 a M4, `docs/notificacoes.md` §2) é da T-022; o
    deslize da fila, da T-026; as mensagens que nascem de um evento — os dois do
    Pix, a conclusão, o não comparecimento e o *"sua vez"* —, da T-088."""

    M1 = "M1", "M1 · reserva criada"
    M2 = "M2", "M2 · confirmação 24h"
    M3 = "M3", "M3 · lembrete da manhã"
    M4 = "M4", "M4 · 4h antes"
    # `notificacoes.md` §10 — por reserva. A expirada usa o MESMO template da
    # cancelada por falta de pagamento, e por isso o mesmo tipo: a causa fica no
    # evento do agendamento (`EXPIRADO` × `CANCELADO`).
    PIX_CONFIRMADO = "PIX_CONFIRMADO", "Pix confirmado"
    FALTA_PAGAMENTO = "FALTA_PAGAMENTO", "Reserva cancelada por falta de pagamento"
    CHAMADA_FILA = "CHAMADA_FILA", "Móvel · sua vez"
    CHAMADA_TAXI = "CHAMADA_TAXI", "Taxi dog · motorista a caminho"
    DESLIZE_FILA = "DESLIZE_FILA", "Móvel · a fila atrasou"
    ATRASO_1H30 = "ATRASO_1H30", "Atraso acima de 1h30"
    CONCLUIDO = "CONCLUIDO", "Serviço concluído"
    NAO_COMPARECEU = "NAO_COMPARECEU", "Não comparecimento declarado"
    PESO = "PESO", "Peso corrigido pelo pet shop"
    # N13 (T-024) — uma por pedido; a `faixa` é o número do pedido na reserva.
    PEDIDO_REMARCAR = "PEDIDO_REMARCAR", "Pedido de remarcação (N13)"
    # G63 (T-032) — da reserva (§1.1). Faixa 1: *"Busca não realizada"* com as
    # opções; faixa 2: *"O pet shop não consegue voltar hoje"* (I3). A variante sem
    # valor retido (taxi dog "Incluso") vai no `template`.
    BUSCA_NAO_FEITA = "BUSCA_NAO_FEITA", "Taxi dog · busca não realizada (G63)"
    # T-033 (G125 (a), decisão da Thábata, 13/12/2026) — da reserva: a confirmação
    # do horário novo depois de cada remarcação. A `faixa` é o número da remarcação
    # na reserva (1, 2, 3…), e a régua M2–M4 recomeça na mesma faixa.
    REMARCADO = "REMARCADO", "Remarcação confirmada"
    # T-035 (`cancelamentos.md` §5.3, `notificacoes.md` §10) — da reserva: o dono
    # fechou o dia. Operacional, fura a janela como o *"Fornecedor cancelou"*. O
    # `template` diz qual: `FECHOU_O_DIA_PAGO` (escolha outro horário levando o Pix,
    # ou o pet shop devolve) × `FECHOU_O_DIA_SEM_PIX` (nada a pagar).
    FECHOU_O_DIA = "FECHOU_O_DIA", "Fechar o dia · o pet shop cancelou"
    # T-076 (`notificacoes.md` §10, *"Endereço novo da loja"*; `docs/arch/telas.md`
    # §17.11.19 item 17) — da reserva: a dona aprovou o endereço novo da loja, uma por
    # reserva futura do pet shop. Respeita a janela. A `faixa` é o número da aprovação
    # de endereço do pet shop (1, 2…): uma segunda mudança avisa de novo.
    ENDERECO_NOVO = "ENDERECO_NOVO", "Endereço novo da loja"
    # T-096 (`cancelamentos.md` §4.4 item 3, §5.3; `notificacoes.md` §10, *"Fornecedor
    # cancelou"*) — da reserva: o pet shop cancelou a busca do taxi dog por problema
    # dele (*"Problema nosso"*, X6). Operacional, fura a janela. O `template` diz se há
    # Pix a devolver: `PROBLEMA_NOSSO_PAGO` × `PROBLEMA_NOSSO_SEM_PIX`.
    PROBLEMA_NOSSO = "PROBLEMA_NOSSO", "Taxi dog · fornecedor cancelou a busca"


class StatusEntrega(models.TextChoices):
    """§15.2 + o `SIMULADA` do MVP: o motor decidiu enviar, e o envio ficou só no
    log. `SUPRIMIDA` não é enfeite — é o não-envio registrado com motivo (§4.23)."""

    SIMULADA = "SIMULADA", "Simulada (só no log)"
    ENVIADA = "ENVIADA", "Enviada"
    ENTREGUE = "ENTREGUE", "Entregue"
    LIDA = "LIDA", "Lida"
    FALHOU = "FALHOU", "Falhou"
    SUPRIMIDA = "SUPRIMIDA", "Suprimida"


class MotivoSupressao(models.TextChoices):
    # `docs/notificacoes.md` §3, regra 4: o deslize passou do início do atendimento.
    JANELA_DE_SILENCIO = (
        "JANELA_DE_SILENCIO",
        "Janela de silêncio passou do atendimento",
    )
    # A varredura chegou tarde demais (worker parado): o texto já não vale.
    PASSOU_DO_MOMENTO = "PASSOU_DO_MOMENTO", "Varredura atrasada: passou do momento"
    # A M1 pede o Pix até `pix_expira_em`; depois dele, nunca a chave Pix vencida
    # (`docs/arch/modelagem-dados.md` §3.7.3, decisão (2)). O atraso máximo da
    # varredura é maior que o prazo do Pix, então o `PASSOU_DO_MOMENTO` não basta.
    PRAZO_DO_PIX = "PRAZO_DO_PIX", "O prazo do Pix já tinha acabado"


class QuerySetDaMensagem(QuerySetComDono):
    """§16.1 (T-042, A82): a empresa chega pela reserva — a mensagem nasceu sem
    escopo, e o teste de isolamento por modelo a pega agora."""

    campo_empresa = "reserva__fornecedor__empresa_id"
    campo_fornecedor = "reserva__fornecedor_id"


class MensagemEnviada(ModeloBase):
    """Uma linha por mensagem que o motor decidiu — enviada, simulada ou
    suprimida. `agendamento` é nulo quando a mensagem é da RESERVA
    (`docs/notificacoes.md` §1.1: uma mensagem por reserva, mencionando os pets).

    PROTECT nas duas FKs: o log é histórico e nada da agenda é apagado em
    produção (§16.4)."""

    reserva = models.ForeignKey(
        "agendamentos.Reserva",
        on_delete=models.PROTECT,
        related_name="mensagens",
        verbose_name="reserva",
    )
    agendamento = models.ForeignKey(
        "agendamentos.Agendamento",
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="mensagens",
        verbose_name="agendamento",
    )
    tipo = models.CharField("tipo", max_length=16, choices=TipoMensagem.choices)
    # §15.2: o `DESLIZE_FILA` repete a cada faixa de +30 min, e a chave inclui a
    # faixa. O `PEDIDO_REMARCAR` (T-024) conta as mudanças do dono que atingiram a
    # reserva (1, 2, 3…). O `REMARCADO` e a régua M2–M4 (T-033) levam o número da
    # remarcação da reserva: zero para o horário que nasceu com ela, 1 depois da
    # primeira remarcação — a régua recomeça para o horário novo. Zero para o resto.
    faixa = models.PositiveSmallIntegerField("faixa", default=0)
    # A variante usada (M4A × M4B; no atraso, a variante de motivo — §15.2).
    template = models.CharField("template", max_length=32, blank=True, default="")
    enviada_em = models.DateTimeField("enviada em", null=True, blank=True)
    id_externo = models.CharField("id externo", max_length=128, blank=True, default="")
    status_entrega = models.CharField(
        "status de entrega", max_length=10, choices=StatusEntrega.choices
    )
    motivo_supressao = models.CharField(
        "motivo da supressão",
        max_length=20,
        choices=MotivoSupressao.choices,
        blank=True,
        default="",
    )

    objects = QuerySetDaMensagem.as_manager()

    class Meta:
        verbose_name = "mensagem enviada"
        verbose_name_plural = "mensagens enviadas"
        constraints = [
            # §15.2 — a trava. Duas parciais porque NULL não colide com NULL num
            # UNIQUE comum: sem a primeira, a M2 da reserva entraria duas vezes.
            models.UniqueConstraint(
                fields=["reserva", "tipo", "faixa"],
                condition=Q(agendamento__isnull=True),
                name="mensagem_unica_por_reserva",
            ),
            models.UniqueConstraint(
                fields=["reserva", "agendamento", "tipo", "faixa"],
                condition=Q(agendamento__isnull=False),
                name="mensagem_unica_por_agendamento",
            ),
            # §4.23 — suprimida sempre diz por quê, e só ela tem motivo.
            models.CheckConstraint(
                condition=(Q(status_entrega="SUPRIMIDA") & ~Q(motivo_supressao=""))
                | (~Q(status_entrega="SUPRIMIDA") & Q(motivo_supressao="")),
                name="mensagem_suprimida_com_motivo",
            ),
        ]

    def __str__(self):
        return f"{self.get_tipo_display()} · {self.get_status_entrega_display()}"
