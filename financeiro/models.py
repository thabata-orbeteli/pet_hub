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
  multi-unidade do step 2 (`roadmap.md` §8.19) só acrescentar as lojas. O custo de
  **todas as vans ativas** (`todas_as_vans`) não tem linha aqui: as vans saem do mês
  (§3.9.5), e a van nova entra sozinha;
- `ParteDoTrecho` — no **valor por van** (§3.9.5), a parte de cada van, por trecho:
  a parte muda junto com o valor, e a soma das partes é o valor do trecho.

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
        """§3.9.5 — os quatro estados. Só o custo da empresa divide; os outros são
        `NENHUM`. `VALOR_POR_VAN`: o dono diz quanto é de cada van (`ParteDoTrecho`)."""

        NENHUM = "NENHUM", "Não dividir"
        IGUAL = "IGUAL", "Igual"
        POR_FATURAMENTO = "POR_FATURAMENTO", "Pelo faturamento"
        VALOR_POR_VAN = "VALOR_POR_VAN", "Valor por van"

    # PROTECT: o custo é histórico do resultado — some só por ação do dono
    # (avulso apagado), nunca com a unidade.
    fornecedor = models.ForeignKey("fornecedores.Fornecedor", on_delete=models.PROTECT, related_name="custos")
    descricao = models.CharField("descrição", max_length=120)
    categoria = models.CharField(max_length=16, choices=CategoriaCusto.choices, default=CategoriaCusto.OUTRO)
    frequencia = models.CharField("frequência", max_length=6, choices=Frequencia.choices)
    destino = models.CharField(max_length=8, choices=Destino.choices)
    rateio = models.CharField(max_length=15, choices=Rateio.choices, default=Rateio.NENHUM)
    # Divide entre **todas as vans ativas no mês** (§3.9.5): sem linha em `CustoVan`,
    # as vans saem de cada mês — a van nova entra sozinha. Só igual ou pelo
    # faturamento: valor por van precisa saber as vans.
    todas_as_vans = models.BooleanField("todas as vans ativas", default=False)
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
            models.CheckConstraint(
                condition=Q(todas_as_vans=False) | Q(rateio__in=["IGUAL", "POR_FATURAMENTO"]),
                name="custo_todas_as_vans_igual_ou_faturamento",
                violation_error_message="Todas as vans ativas divide igual ou pelo faturamento.",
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
    empresa dividido = as vans escolhidas (2 ou mais); da empresa sem divisão ou entre
    todas as vans ativas = nenhuma."""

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


class QuerySetDaParte(QuerySetComDono):
    campo_empresa = "trecho__custo__fornecedor__empresa_id"
    campo_fornecedor = "trecho__custo__fornecedor_id"


class ParteDoTrecho(models.Model):
    """No **valor por van** (§3.9.5), quanto do trecho é de cada van. A parte mora
    no trecho, e não em `CustoVan`, porque muda junto com o valor: editar o mensal a
    partir de um mês pede as partes daquele mês. A soma das partes = o valor do
    trecho — regra que cruza linhas, no serviço (§4.1.1); o resultado nunca perde a
    diferença (vai para *"Custos sem divisão"*, §4.23)."""

    # CASCADE: a parte não existe sem o trecho.
    trecho = models.ForeignKey(TrechoCusto, on_delete=models.CASCADE, related_name="partes")
    # PROTECT: a van é o eixo do relatório (§3.9.3).
    van = models.ForeignKey("fornecedores.Van", on_delete=models.PROTECT, related_name="partes_de_custos")
    valor_centavos = models.PositiveIntegerField("valor (centavos)")

    objects = QuerySetDaParte.as_manager()

    class Meta:
        verbose_name = "parte da van no custo"
        verbose_name_plural = "partes das vans no custo"
        constraints = [
            models.UniqueConstraint(fields=["trecho", "van"], name="parte_trecho_van_unica"),
            models.CheckConstraint(
                condition=Q(valor_centavos__gt=0),
                name="parte_trecho_valor_positivo",
                violation_error_message="Digite o valor de cada van.",
            ),
        ]

    def __str__(self):
        return f"{self.trecho} → {self.van}"


# ─── Custos da plataforma (T-074) ───
#
# `docs/arch/modelagem-dados.md` §3.9.7 · mock `painel-equipe.html` P22–P26, T10–T11.
# O custo da Pet Hub, lançado no back-office pela dona. **Tabela separada** da dos pet
# shops para o isolamento ser garantido pelo modelo (item 1): nenhuma FK alcança uma
# `Empresa` ou um `Fornecedor`, e o manager é o padrão do Django — nenhum
# `.para(membro)` chega aqui. A barreira de quem vê é a view
# (`contas.acesso.exige_custos_da_plataforma`): superusuário **com** a permissão
# própria, dada à pessoa — o superusuário não a ganha por ser superusuário.
#
# A regra no tempo é a mesma do custo do pet shop (item 2; §3.9.4 itens 6 e 7), sem
# van, loja nem rateio, e **sem limite inferior**: o custo de antes do lançamento é
# custo da Pet Hub.


class CategoriaCustoPlataforma(models.TextChoices):
    """§3.9.7 item 2. Obrigatória (mock P23): sem `OUTRO` e sem padrão."""

    INFRAESTRUTURA = "INFRAESTRUTURA", "Infraestrutura"
    SERVICOS = "SERVICOS", "Serviços"
    JURIDICO = "JURIDICO", "Jurídico"
    MARCA = "MARCA", "Marca"


class CustoPlataforma(ModeloBase):
    """Um custo da Pet Hub — o valor mora nos trechos (`TrechoCustoPlataforma`)."""

    descricao = models.CharField("descrição", max_length=120)
    categoria = models.CharField(max_length=16, choices=CategoriaCustoPlataforma.choices)
    frequencia = models.CharField("frequência", max_length=6, choices=CustoFornecedor.Frequencia.choices)
    # O PRIMEIRO mês sem o custo, como no `CustoFornecedor`. NULO = repete até parar.
    mes_encerramento = models.DateField("parou a partir de", null=True, blank=True)

    class Meta:
        verbose_name = "custo da plataforma"
        verbose_name_plural = "custos da plataforma"
        # Sem as permissões padrão (ver/criar/mudar/apagar): a única que existe é a
        # da tela, e o Admin não tem esta tabela (§17.11.19 item 25).
        default_permissions = ()
        permissions = [("ver_custos_da_plataforma", "Ver custos da plataforma")]
        constraints = [
            models.CheckConstraint(
                condition=Q(categoria__in=["INFRAESTRUTURA", "SERVICOS", "JURIDICO", "MARCA"]),
                name="custo_plataforma_categoria_valida",
                violation_error_message="Escolha uma categoria.",
            ),
            models.CheckConstraint(
                condition=Q(frequencia__in=["MENSAL", "AVULSO"]),
                name="custo_plataforma_frequencia_valida",
                violation_error_message="Escolha a frequência.",
            ),
            models.CheckConstraint(
                condition=Q(mes_encerramento__isnull=True) | Q(frequencia="MENSAL"),
                name="custo_plataforma_encerramento_so_no_mensal",
                violation_error_message="Só o custo que repete para de repetir.",
            ),
            models.CheckConstraint(
                condition=Q(mes_encerramento__isnull=True) | Q(mes_encerramento__day=1),
                name="custo_plataforma_encerramento_no_dia_1",
                violation_error_message="O mês do custo é guardado no dia 1.",
            ),
            models.CheckConstraint(
                condition=~Q(descricao=""),
                name="custo_plataforma_descricao_preenchida",
                violation_error_message="Diga o que é o custo.",
            ),
        ]

    def __str__(self):
        return self.descricao


class TrechoCustoPlataforma(ModeloBase):
    """Um valor do custo da plataforma, de `mes_inicio` até o próximo trecho (ou o
    encerramento) — a mesma regra do `TrechoCusto` (§3.9.4 item 6)."""

    # CASCADE: o trecho não existe sem o custo — apagar o avulso leva o valor junto.
    custo = models.ForeignKey(CustoPlataforma, on_delete=models.CASCADE, related_name="trechos")
    mes_inicio = models.DateField("a partir de")
    valor_centavos = models.PositiveIntegerField("valor (centavos)")

    class Meta:
        verbose_name = "valor do custo da plataforma"
        verbose_name_plural = "valores do custo da plataforma"
        default_permissions = ()
        ordering = ["custo_id", "mes_inicio"]
        constraints = [
            models.UniqueConstraint(fields=["custo", "mes_inicio"], name="trecho_plataforma_um_por_mes"),
            models.CheckConstraint(
                condition=Q(valor_centavos__gt=0),
                name="trecho_plataforma_valor_positivo",
                violation_error_message="Digite o valor.",
            ),
            models.CheckConstraint(
                condition=Q(mes_inicio__day=1),
                name="trecho_plataforma_mes_no_dia_1",
                violation_error_message="O mês do custo é guardado no dia 1.",
            ),
        ]

    def __str__(self):
        return f"{self.custo.descricao} · {self.mes_inicio:%m/%Y}"
