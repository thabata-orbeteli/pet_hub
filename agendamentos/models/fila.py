"""A declaração *"Trânsito pesado hoje"* — N9 (T-026, `notificacoes.md` §6.4 ·
`marca-identidade.md` §7.1 · `docs/arch/modelagem-dados.md` §3.7.5).

**Um registro por van e por data**, sem coluna nova em `Agendamento` (§3.7.5):
a declaração vale pelo dia e "desliga à meia-noite" porque a data é a chave —
amanhã simplesmente não há linha. Ligar cria a linha; desligar a apaga: é um
interruptor do dia, não um log (o que o cliente foi avisado fica no
`ATRASO_INFORMADO`, que é append-only).

Sozinha ela não afirma trânsito: o aviso só diz *"pegou trânsito"* quando a
declaração E a medição (`agora − conclusão do anterior` > o deslocamento médio
do fornecedor) concordam — `agendamentos.services.deslize_da_fila`.
"""

from django.conf import settings
from django.db import models

from nucleo.managers import QuerySetComDono
from nucleo.models import ModeloBase


class QuerySetDoTransito(QuerySetComDono):
    """§16.1 — a empresa e a unidade chegam pela van."""

    campo_empresa = "van__fornecedor__empresa_id"
    campo_fornecedor = "van__fornecedor_id"


class TransitoPesado(ModeloBase):
    # PROTECT: a van é eixo de relatório (§3.9.3) e não some em produção.
    van = models.ForeignKey("fornecedores.Van", on_delete=models.PROTECT, related_name="transitos")
    # O dia de PAREDE (§4.3) em que a declaração vale.
    data = models.DateField()
    # Quem ligou — o login é o `OPERADOR` da empresa (§17.11.12), mas o dono
    # também liga. PROTECT, como no log de eventos: conta se anonimiza (§16.4).
    ligado_por = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="+")

    objects = QuerySetDoTransito.as_manager()

    class Meta:
        verbose_name = "trânsito pesado declarado"
        verbose_name_plural = "trânsito pesado declarado"
        constraints = [
            # Um interruptor por van e por dia: dois tablets ligando ao mesmo
            # tempo não criam duas declarações.
            models.UniqueConstraint(fields=["van", "data"], name="transito_um_por_van_e_dia"),
        ]

    def __str__(self):
        return f"{self.van} · {self.data:%d/%m}"
