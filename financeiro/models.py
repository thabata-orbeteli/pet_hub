"""Custos do fornecedor (`docs/arch/modelagem-dados.md` §3.9.4–3.9.6, T-036).

O dono lança os próprios custos numa tela própria; o resultado do mês
(`financeiro.services.resultado`) os cruza com a receita por van (§3.9.3). Três
tabelas:

- `CustoFornecedor` — o custo: de quem (a unidade), para onde vai (`destino`), como
  divide (`rateio`), se repete (`frequencia`) e quando parou (`mes_encerramento`);
- `TrechoCusto` — **o valor mora aqui**, um trecho por mudança de valor, cada um com o
  mês de início (§3.9.4, item 6). O avulso tem um trecho só, que é o mês dele;
- `CustoVan` — a relação custo ↔ vans (§3.9.4, item 5): quais unidades recebem o
  custo. A regra é genérica — "dividir entre as unidades escolhidas" —, para a
  multi-unidade do step 2 (`roadmap.md` §8.19) só acrescentar as lojas.

As regras que cruzam linhas (quantas vans para cada destino, van da mesma unidade,
começo nunca antes da entrada do pet shop, o passado só muda com confirmação) moram
em `financeiro.services.custos` (§4.1.1). O que é da própria linha vai para CHECK
(§4.19).

Isolamento (§16.1): os três managers são `.para(membro)`. Só o dono vê (§16.2) — a
barreira é a view (`contas.acesso.unidade_do_dono`), porque o `OPERADOR` preso a uma
unidade alcançaria as linhas dela pelo manager.
"""

from django.db import models
from django.db.models import Q

from nucleo.managers import QuerySetComDono, QuerySetComFornecedorComoDono
from nucleo.models import ModeloBase


class CategoriaCusto(models.TextChoices):
    """Semente do G25 (§3.9.4, item 2) — observada no teste do Studio; se mudar,
    muda a lista. Sem escolha, grava `OUTRO`."""

    PESSOAL = "PESSOAL", "Pessoal"
    COMBUSTIVEL = "COMBUSTIVEL", "Combustível"
    VEICULO = "VEICULO", "Veículo"
    ALUGUEL = "ALUGUEL", "Aluguel"
    PRODUTOS = "PRODUTOS", "Produtos"
    TAXAS_E_IMPOSTOS = "TAXAS_E_IMPOSTOS", "Taxas e impostos"
    OUTRO = "OUTRO", "Outro"


class CustoFornecedor(ModeloBase):
    class Frequencia(models.TextChoices):
        MENSAL = "MENSAL", "Todo mês"
        AVULSO = "AVULSO", "Só neste mês"

    class Destino(models.TextChoices):
        """Para onde o custo vai (§3.9.4, itens 3 e 4). Pet Móvel: `VAN` (direto
        numa van) ou `EMPRESA`. Pet Shop: `LOJA` ou `TAXI_DOG`."""

        VAN = "VAN", "Da van"
        EMPRESA = "EMPRESA", "Da empresa"
        LOJA = "LOJA", "Da loja"
        TAXI_DOG = "TAXI_DOG", "Do taxi dog"

    class Rateio(models.TextChoices):
        """§3.9.5 — os três estados. Só o custo da empresa divide; os outros são
        `NENHUM`."""

        NENHUM = "NENHUM", "Não dividir"
        IGUAL = "IGUAL", "Igual"
        POR_FATURAMENTO = "POR_FATURAMENTO", "Pelo faturamento"

    # PROTECT: o custo é histórico do resultado — some só por ação do dono
    # (avulso apagado), nunca com a unidade.
    fornecedor = models.ForeignKey(
        "fornecedores.Fornecedor", on_delete=models.PROTECT, related_name="custos"
    )
    descricao = models.CharField("descrição", max_length=120)
    categoria = models.CharField(
        max_length=16, choices=CategoriaCusto.choices, default=CategoriaCusto.OUTRO
    )
    frequencia = models.CharField("frequência", max_length=6, choices=Frequencia.choices)
    destino = models.CharField(max_length=8, choices=Destino.choices)
    rateio = models.CharField(max_length=15, choices=Rateio.choices, default=Rateio.NENHUM)
    # O PRIMEIRO mês sem o custo — *"Parar a partir de qual mês?"* (mock 8, 21).
    # NULO = repete até parar. Dia 1, como todo mês daqui. Só no mensal.
    mes_encerramento = models.DateField("parou a partir de", null=True, blank=True)
    vans = models.ManyToManyField("fornecedores.Van", through="CustoVan", related_name="custos")

    objects = QuerySetComFornecedorComoDono.as_manager()

    class Meta:
        verbose_name = "custo do fornecedor"
        verbose_name_plural = "custos do fornecedor"
        indexes = [models.Index(fields=["fornecedor", "frequencia"], name="custo_fornecedor_freq_idx")]
        # Literais, e não as choices: o `Meta` aninhado não enxerga o corpo da classe.
        constraints = [
            # §3.9.5 — só o custo da empresa divide entre as vans.
            models.CheckConstraint(
                condition=Q(destino="EMPRESA") | Q(rateio="NENHUM"),
                name="custo_rateio_so_da_empresa",
                violation_error_message="Só o custo da empresa divide entre as vans.",
            ),
            # Parar de repetir é do mensal; o avulso se apaga (mock 9, 10).
            models.CheckConstraint(
                condition=Q(mes_encerramento__isnull=True) | Q(frequencia="MENSAL"),
                name="custo_encerramento_so_no_mensal",
                violation_error_message="Só o custo que repete para de repetir.",
            ),
            models.CheckConstraint(
                condition=Q(mes_encerramento__isnull=True) | Q(mes_encerramento__day=1),
                name="custo_encerramento_no_dia_1",
                violation_error_message="O mês do custo é guardado no dia 1.",
            ),
            models.CheckConstraint(
                condition=~Q(descricao=""),
                name="custo_descricao_preenchida",
                violation_error_message="Diga o que é o custo.",
            ),
        ]

    def __str__(self):
        return f"{self.descricao} · {self.fornecedor}"


class QuerySetDoTrecho(QuerySetComDono):
    campo_empresa = "custo__fornecedor__empresa_id"
    campo_fornecedor = "custo__fornecedor_id"


class TrechoCusto(ModeloBase):
    """Um valor do custo, de `mes_inicio` até o próximo trecho (ou o encerramento)
    — §3.9.4, item 6. Editar o valor num mês cria (ou corrige) o trecho daquele mês;
    nunca apaga um trecho posterior."""

    # CASCADE: o trecho não existe sem o custo — apagar o avulso leva o valor junto.
    custo = models.ForeignKey(CustoFornecedor, on_delete=models.CASCADE, related_name="trechos")
    mes_inicio = models.DateField("a partir de")
    valor_centavos = models.PositiveIntegerField("valor (centavos)")

    objects = QuerySetDoTrecho.as_manager()

    class Meta:
        verbose_name = "valor do custo"
        verbose_name_plural = "valores do custo"
        ordering = ["custo_id", "mes_inicio"]
        constraints = [
            models.UniqueConstraint(fields=["custo", "mes_inicio"], name="trecho_custo_um_por_mes"),
            # Valor zero conta como vazio (mock 5): custo de R$ 0 não é custo.
            models.CheckConstraint(
                condition=Q(valor_centavos__gt=0),
                name="trecho_custo_valor_positivo",
                violation_error_message="Digite o valor.",
            ),
            models.CheckConstraint(
                condition=Q(mes_inicio__day=1),
                name="trecho_custo_mes_no_dia_1",
                violation_error_message="O mês do custo é guardado no dia 1.",
            ),
        ]

    def __str__(self):
        return f"{self.custo.descricao} · {self.mes_inicio:%m/%Y}"


class QuerySetDoCustoVan(QuerySetComDono):
    campo_empresa = "custo__fornecedor__empresa_id"
    campo_fornecedor = "custo__fornecedor_id"


class CustoVan(models.Model):
    """A relação custo ↔ vans (§3.9.4, item 5): direto numa van = uma linha; da
    empresa dividido = as vans escolhidas (2 ou mais); da empresa sem divisão = nenhuma."""

    custo = models.ForeignKey(CustoFornecedor, on_delete=models.CASCADE, related_name="divisao")
    # PROTECT: a van é o eixo do relatório (§3.9.3).
    van = models.ForeignKey("fornecedores.Van", on_delete=models.PROTECT, related_name="divisao_de_custos")

    objects = QuerySetDoCustoVan.as_manager()

    class Meta:
        verbose_name = "van do custo"
        verbose_name_plural = "vans do custo"
        constraints = [
            models.UniqueConstraint(fields=["custo", "van"], name="custo_van_unica"),
        ]

    def __str__(self):
        return f"{self.custo.descricao} → {self.van}"
