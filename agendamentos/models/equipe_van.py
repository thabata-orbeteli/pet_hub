"""A equipe da van — quem dirigiu e quem deu banho e tosa (T-090, G134 ·
`docs/arch/telas.md` §17.11.12 · `fila-do-dia.html` F12–F22 ·
`docs/arch/modelagem-dados.md` §3.5.5.11).

**Só Pet Móvel.** No Pet Shop quem atendeu é o `Agendamento.profissional`, e no
taxi dog é o motorista da viagem.

**Não é uma linha por van e dia** (G134, decisão da Thábata de 13/12/2026): a
troca no meio do dia vale **a partir de um atendimento**, não do relógio. Cada
linha é uma DECLARAÇÃO — *"desta van, neste dia, a partir deste atendimento,
quem dirige é X e quem atende é Y"* —, e a equipe de um atendimento é a da
declaração mais NOVA entre as que começam nele ou antes dele
(`agendamentos.services.equipe_da_van.equipe_efetiva`). `a_partir_de` nulo é
*"desde o começo do dia"*.

**Append-only, com trigger no banco** (como o `AgendamentoEvento`, §3.7.5): a
troca e a correção de um dia passado *"ficam no log, com autor, hora e a equipe
anterior"* — as linhas SÃO o log. Corrigir é declarar de novo; a equipe de antes
é a que valia sem a declaração nova, e nunca se perde. Por isso o atendimento não
tem coluna apontando para a equipe: o ponteiro seria uma segunda versão do mesmo
fato, que a próxima correção teria de reescrever (§4.23).

A equipe é **quem estava na van, não o login**: `registrada_por` é só o autor do
registro, para a auditoria (§17.11.12, pendência 6).
"""

from django.conf import settings
from django.db import models
from django.db.models import Q

from nucleo.managers import QuerySetComDono
from nucleo.models import ModeloImutavel


class QuerySetDaEquipe(QuerySetComDono):
    """§16.1 — a empresa e a unidade chegam pela van, como no `TransitoPesado`."""

    campo_empresa = "van__fornecedor__empresa_id"
    campo_fornecedor = "van__fornecedor_id"


class EquipeVan(ModeloImutavel):
    # PROTECT em tudo: o registro é prova numa reclamação, e o trigger recusaria
    # o UPDATE de um SET_NULL e o DELETE de um CASCADE (ver `AgendamentoEvento`).
    van = models.ForeignKey("fornecedores.Van", on_delete=models.PROTECT, related_name="equipes")
    # O dia de PAREDE (§4.3) da fila em que a equipe vale.
    data = models.DateField()
    # O primeiro atendimento em que esta equipe vale; nulo = desde o começo do dia.
    a_partir_de = models.ForeignKey(
        "agendamentos.Agendamento", on_delete=models.PROTECT, null=True, blank=True, related_name="+"
    )
    # O horário COMBINADO do `a_partir_de` no momento da declaração — a posição da
    # troca na fila, congelada (§4.17). A remarcação reescreve `inicio` na linha do
    # agendamento; ler a âncora dali faria a troca andar sozinha, em silêncio
    # (§4.23, achado do `revisor-de-agenda`). Nulo junto com `a_partir_de`.
    a_partir_de_inicio = models.DateTimeField(null=True, blank=True)
    motorista = models.ForeignKey(
        "fornecedores.Profissional", on_delete=models.PROTECT, related_name="+", verbose_name="quem dirige"
    )
    atende = models.ForeignKey(
        "fornecedores.Profissional", on_delete=models.PROTECT, related_name="+", verbose_name="quem dá banho e tosa"
    )
    # Quem registrou (dono ou o login do `OPERADOR`) — o autor da troca ou da
    # correção. PROTECT: conta se anonimiza, não se apaga (§16.4).
    registrada_por = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="+")

    objects = QuerySetDaEquipe.as_manager()

    class Meta:
        verbose_name = "equipe da van"
        verbose_name_plural = "equipes das vans"
        indexes = [models.Index(fields=["van", "data"], name="equipe_van_por_dia")]
        constraints = [
            models.CheckConstraint(
                condition=Q(a_partir_de__isnull=True, a_partir_de_inicio__isnull=True)
                | Q(a_partir_de__isnull=False, a_partir_de_inicio__isnull=False),
                name="equipe_van_a_partir_de_com_inicio",
                violation_error_message="O atendimento da troca e o horário dele andam juntos.",
            ),
        ]

    def __str__(self):
        return f"{self.van} · {self.data:%d/%m} · {self.motorista} / {self.atende}"

    @property
    def uma_pessoa(self):
        return self.motorista_id == self.atende_id
