"""Viagem, parada e tentativa de contato do taxi dog — §3.5.4, T-029.

O fornecedor **monta** as viagens (§3.5.4.1: o sistema calcula, não compõe);
aqui ficam só a forma do dado e as travas que não podem falhar:

- **motorista e veículo não estão em duas viagens ao mesmo tempo** — exclusion
  constraints do `docs/arch/concorrencia-agenda.md` §10.2, **NOT DEFERRABLE**: não há
  remanejo de motorista ou veículo no desenho (skill `migration-segura`), e
  adiada a colisão só apareceria no COMMIT;
- **a parada é de um pet**: `agendamento_id`, um por pet. A capacidade conta
  pets (`multiplos-pets.md` §3.2) — é a conta de `services.taxi_dog`;
- **a tentativa de contato** é a prova do G63 (`cancelamentos.md` §4.4) — e a
  evidência da contestação. Por isso é linha própria, uma por ligação: a
  segunda ligação não apaga a primeira.

A exclusion constraint depende de `btree_gist`, que nasce em
`agendamentos/0001_btree_gist` (G34) — mesmo app, a dependência vem pela cadeia.
"""

from django.conf import settings
from django.contrib.postgres.constraints import ExclusionConstraint
from django.contrib.postgres.fields import RangeBoundary, RangeOperators
from django.core.exceptions import ValidationError
from django.db import models
from django.db.models import F, Q

from nucleo.expressoes import TsTzRange
from nucleo.managers import QuerySetComDono, QuerySetComFornecedorComoDono
from nucleo.models import ModeloBase
from nucleo.tempo import fuso_parede


class QuerySetDaParada(QuerySetComDono):
    """§16.1 — a parada chega à empresa pela viagem (T-030, A77 (a)): ela mostra o
    endereço completo do tutor, e só se consulta por `.para(membro)`."""

    campo_empresa = "viagem__fornecedor__empresa_id"
    campo_fornecedor = "viagem__fornecedor_id"


class QuerySetDaTentativa(QuerySetComDono):
    """§16.1 — a tentativa de contato chega à empresa pela parada e pela viagem."""

    campo_empresa = "parada__viagem__fornecedor__empresa_id"
    campo_fornecedor = "parada__viagem__fornecedor_id"


class SentidoViagem(models.TextChoices):
    IDA = "IDA", "Ida"
    VOLTA = "VOLTA", "Volta"


class ViagemTaxiDog(ModeloBase):
    """§3.5.4 — uma saída do veículo, com um motorista, numa janela.

    `data` é o dia de parede da viagem (o painel do dia filtra por ela); a
    janela é o instante. O `clean` confere que os dois contam o mesmo dia."""

    # PROTECT nos três: a viagem é registro do que aconteceu — quem dirigiu,
    # em que carro — e a prova da busca não realizada (G63) mora nela.
    fornecedor = models.ForeignKey(
        "fornecedores.Fornecedor", on_delete=models.PROTECT, related_name="viagens_taxi_dog"
    )
    veiculo = models.ForeignKey("fornecedores.Veiculo", on_delete=models.PROTECT, related_name="viagens")
    motorista = models.ForeignKey(
        "fornecedores.Profissional", on_delete=models.PROTECT, related_name="viagens_dirigidas"
    )
    data = models.DateField()
    sentido = models.CharField(max_length=5, choices=SentidoViagem.choices)
    janela_inicio = models.DateTimeField()
    janela_fim = models.DateTimeField()
    ordem = models.PositiveSmallIntegerField(default=1)

    objects = QuerySetComFornecedorComoDono.as_manager()

    class Meta:
        verbose_name = "viagem do taxi dog"
        verbose_name_plural = "viagens do taxi dog"
        ordering = ["data", "janela_inicio", "ordem"]
        constraints = [
            # §10.2 — sem WHERE: a viagem não tem estado de cancelada; viagem
            # desfeita é linha apagada pela montagem (T-030), enquanto não tiver
            # parada. NOT DEFERRABLE de propósito (skill migration-segura).
            ExclusionConstraint(
                name="motorista_sem_sobreposicao",
                expressions=[
                    ("motorista", RangeOperators.EQUAL),
                    (TsTzRange("janela_inicio", "janela_fim", RangeBoundary()), RangeOperators.OVERLAPS),
                ],
                violation_error_message="Este motorista já está em outra viagem neste horário.",
            ),
            ExclusionConstraint(
                name="veiculo_sem_sobreposicao",
                expressions=[
                    ("veiculo", RangeOperators.EQUAL),
                    (TsTzRange("janela_inicio", "janela_fim", RangeBoundary()), RangeOperators.OVERLAPS),
                ],
                violation_error_message="Este veículo já está em outra viagem neste horário.",
            ),
            models.CheckConstraint(
                condition=Q(janela_fim__gt=F("janela_inicio")),
                name="viagem_taxi_dog_fim_depois_inicio",
                violation_error_message="O fim da janela vem depois do início.",
            ),
        ]

    def clean(self):
        """Só a regra da própria linha (`architecture.md` §4.1.1): a data é o dia
        de parede em que a janela começa. O que lê outra linha pela FK — veículo e
        motorista do mesmo pet shop, motorista que DIRIGE, só Pet Shop — mora em
        `agendamentos.services.taxi_dog.validar_viagem` (T-030, A77 (c))."""
        if self.janela_inicio and self.data and self.janela_inicio.astimezone(fuso_parede()).date() != self.data:
            raise ValidationError({"data": "A data é o dia em que a janela começa."})

    def __str__(self):
        return f"{self.get_sentido_display()} · {self.data:%d/%m} · {self.veiculo}"


class ParadaTaxiDog(ModeloBase):
    """§3.5.4 — um pet numa viagem. O mesmo agendamento pode aparecer duas
    vezes na mesma viagem: na volta, *"Ninguém em casa"* manda o pet para o
    fim da rota como nova tentativa (`taxi-dog.html` X7). Por isso não há
    `unique (viagem, agendamento)` — e a capacidade conta agendamentos
    distintos, não paradas.

    `a_caminho_em`, `chegada_real` e `saida_real` são os três toques do motorista
    (*"A caminho"* → *"Cheguei"* → *"Com o pet"* / *"Entregue"*, `notificacoes.md`
    §5.1, T-031). São coluna porque vão ser calculados em massa (§3.7.7: o
    deslocamento, e o *"chega em cerca de 10 minutos"* da chamada); quem tocou
    fica no log de eventos (`TipoEvento.PASSO_TAXI_DOG`).

    O pet ser de uma reserva com taxi dog, do mesmo pet shop, no dia da viagem e
    ainda na agenda lê outras linhas: mora em `services.taxi_dog.validar_parada`
    (§4.1.1)."""

    viagem = models.ForeignKey(ViagemTaxiDog, on_delete=models.PROTECT, related_name="paradas")
    ordem = models.PositiveSmallIntegerField()
    agendamento = models.ForeignKey(
        "agendamentos.Agendamento", on_delete=models.PROTECT, related_name="paradas_taxi_dog"
    )
    janela_inicio = models.DateTimeField()
    janela_fim = models.DateTimeField()
    a_caminho_em = models.DateTimeField(null=True, blank=True)
    chegada_real = models.DateTimeField(null=True, blank=True)
    saida_real = models.DateTimeField(null=True, blank=True)
    # *"Ninguém em casa"* na volta (X7, T-096): a parada acabou sem entregar. NUNCA
    # a `saida_real` — a exclusão de conta lê a `saida_real` da volta como
    # *"Entregue"* (G147 (h)). A nova tentativa é outra parada, no fim da rota.
    ninguem_em_casa_em = models.DateTimeField(null=True, blank=True)

    objects = QuerySetDaParada.as_manager()

    class Meta:
        verbose_name = "parada do taxi dog"
        verbose_name_plural = "paradas do taxi dog"
        ordering = ["viagem", "ordem"]
        constraints = [
            models.CheckConstraint(
                condition=Q(janela_fim__gt=F("janela_inicio")),
                name="parada_taxi_dog_fim_depois_inicio",
                violation_error_message="O fim da janela vem depois do início.",
            ),
            # Saída sem chegada, ou antes dela, é horário real que mente (§3.7.7).
            models.CheckConstraint(
                condition=Q(saida_real__isnull=True)
                | Q(chegada_real__isnull=False, saida_real__gte=F("chegada_real")),
                name="parada_taxi_dog_saida_depois_chegada",
                violation_error_message="A saída vem depois da chegada.",
            ),
            # G147 (h): a parada sem ninguém em casa não foi entregue — as duas
            # marcas juntas fariam a exclusão de conta ler o pet como devolvido.
            # E o motorista só sabe que não há ninguém depois de chegar.
            models.CheckConstraint(
                condition=Q(ninguem_em_casa_em__isnull=True)
                | Q(saida_real__isnull=True, chegada_real__isnull=False, ninguem_em_casa_em__gte=F("chegada_real")),
                name="parada_taxi_dog_ninguem_em_casa_sem_saida",
                violation_error_message="Ninguém em casa vem depois da chegada e nunca junto com a entrega.",
            ),
        ]

    def __str__(self):
        return f"Parada {self.ordem} · {self.viagem}"


class ResultadoContato(models.TextChoices):
    """A pergunta do `taxi-dog.html` X5: *"Conseguiu falar?"*."""

    ATENDEU = "ATENDEU", "Conseguiu falar"
    NAO_ATENDEU = "NAO_ATENDEU", "Não atendeu"


class TentativaContato(ModeloBase):
    """G63 — a ligação ao tutor que não desceu: uma das quatro provas da
    busca não realizada (`cancelamentos.md` §4.4) e evidência da contestação.

    Nasce quando o pet shop liga (`ligou_em`); a resposta à *"Conseguiu
    falar?"* chega depois, com o horário dela (`taxi-dog.html` X5: *"A resposta
    fica registrada com o horário"*). Os dois andam juntos — CHECK."""

    parada = models.ForeignKey(ParadaTaxiDog, on_delete=models.PROTECT, related_name="tentativas_contato")
    ligou_em = models.DateTimeField()
    resultado = models.CharField(max_length=11, choices=ResultadoContato.choices, null=True, blank=True)
    resultado_em = models.DateTimeField(null=True, blank=True)
    # Quem registrou — o login da empresa (OPERADOR ou DONO). SET_NULL: a prova
    # sobrevive à conta apagada (`docs/arch/seguranca-lgpd.md` §16).
    registrada_por = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="tentativas_contato_registradas",
    )

    objects = QuerySetDaTentativa.as_manager()

    class Meta:
        verbose_name = "tentativa de contato"
        verbose_name_plural = "tentativas de contato"
        ordering = ["parada", "ligou_em"]
        constraints = [
            models.CheckConstraint(
                condition=Q(resultado__isnull=True, resultado_em__isnull=True)
                | Q(resultado__isnull=False, resultado_em__isnull=False, resultado_em__gte=F("ligou_em")),
                name="tentativa_contato_resultado_com_horario",
                violation_error_message="A resposta tem horário, e vem depois da ligação.",
            ),
        ]

    def __str__(self):
        return f"Ligação · {self.parada}"


class QuerySetDaBusca(QuerySetComDono):
    """§16.1 — a busca não realizada chega à empresa pela reserva."""

    campo_empresa = "reserva__fornecedor__empresa_id"
    campo_fornecedor = "reserva__fornecedor_id"


class BuscaNaoRealizada(ModeloBase):
    """G63 (`cancelamentos.md` §4.4) — o pet shop marcou *"Busca não realizada —
    tutor não desceu"*, com as quatro provas, e o tutor tem um prazo para responder.

    **Não é cancelamento** (regra 2): a reserva continua de pé. Esta linha guarda
    o que a tela do tutor (`tutor-agendamentos.html` I1–I3) e o cartão do dono
    (`taxi-dog.html` X6, estados 3 e 4) precisam: a resposta e a decisão do pet
    shop sobre voltar. Uma por reserva **em cada ida** — os pets da mesma reserva
    podem ir em idas diferentes (P3, `multiplos-pets.md` §3.2.1), e a busca vale só
    para os pets do grupo (`provas["agendamentos"]`). Se a nova busca também falhar,
    vale o não comparecimento de sempre.

    `prazo_resposta` é **congelado** no ato (como o `pix_expira_em`, §4.17): o
    tutor leu *"Responda até 14h05"*, e é isso que vale mesmo que o parâmetro mude.
    `provas` é a foto das quatro provas no ato — a evidência da contestação
    (§6.3); a linha viva de cada uma continua onde está (a parada, a mensagem, a
    tentativa de contato)."""

    class Estado(models.TextChoices):
        AGUARDANDO = "AGUARDANDO", "Aguardando o tutor"
        PEDIU_VOLTA = "PEDIU_VOLTA", "O tutor pediu nova busca"
        VOLTA_ACEITA = "VOLTA_ACEITA", "O pet shop mandou o motorista de novo"
        VOLTA_RECUSADA = "VOLTA_RECUSADA", "O pet shop não consegue voltar"
        REMARCOU_COM_TAXI_DOG = "REMARCOU_COM_TAXI_DOG", "O tutor remarcou com taxi dog (reserva nova)"
        # Espaço reservado (§1: adia-se a funcionalidade, nunca o espaço): o
        # *"Remarcar sem taxi dog"* usa a remarcação da tela do tutor (T-033).
        REMARCOU_SEM_TAXI_DOG = "REMARCOU_SEM_TAXI_DOG", "O tutor remarcou sem taxi dog"
        SEM_RESPOSTA = "SEM_RESPOSTA", "Sem resposta do tutor no prazo"

    reserva = models.ForeignKey(
        "agendamentos.Reserva", on_delete=models.PROTECT, related_name="buscas_nao_realizadas"
    )
    viagem = models.ForeignKey(ViagemTaxiDog, on_delete=models.PROTECT, related_name="buscas_nao_realizadas")
    # Quem marcou (o dono). PROTECT, como o log: conta se anonimiza (§16.4).
    marcada_por = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="buscas_nao_realizadas_marcadas"
    )
    marcada_em = models.DateTimeField()
    prazo_resposta = models.DateTimeField()
    provas = models.JSONField(default=dict, blank=True)
    estado = models.CharField(max_length=22, choices=Estado.choices, default=Estado.AGUARDANDO)
    # A última resposta do tutor; e a decisão do pet shop sobre voltar.
    respondida_em = models.DateTimeField(null=True, blank=True)
    decidida_em = models.DateTimeField(null=True, blank=True)

    objects = QuerySetDaBusca.as_manager()

    class Meta:
        verbose_name = "busca não realizada"
        verbose_name_plural = "buscas não realizadas"
        constraints = [
            models.UniqueConstraint(fields=["reserva", "viagem"], name="busca_nao_realizada_uma_por_ida"),
            models.CheckConstraint(
                condition=Q(prazo_resposta__gt=F("marcada_em")),
                name="busca_nao_realizada_prazo_depois",
                violation_error_message="O prazo de resposta vem depois da marcação.",
            ),
            # O estado e os horários contam o mesmo fato: quem respondeu tem quando;
            # quem decidiu sobre voltar também.
            models.CheckConstraint(
                condition=(
                    Q(estado__in=["AGUARDANDO", "SEM_RESPOSTA"], respondida_em__isnull=True, decidida_em__isnull=True)
                    | Q(estado="PEDIU_VOLTA", respondida_em__isnull=False, decidida_em__isnull=True)
                    | Q(
                        estado__in=["VOLTA_ACEITA", "VOLTA_RECUSADA"],
                        respondida_em__isnull=False,
                        decidida_em__isnull=False,
                    )
                    | Q(estado__in=["REMARCOU_COM_TAXI_DOG", "REMARCOU_SEM_TAXI_DOG"], respondida_em__isnull=False)
                ),
                name="busca_nao_realizada_estado_coerente",
                violation_error_message="O estado da busca não bate com os horários de resposta e decisão.",
            ),
        ]

    def __str__(self):
        return f"Busca não realizada · {self.get_estado_display()}"
