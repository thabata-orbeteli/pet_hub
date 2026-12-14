from django.db import models

from nucleo.models import ModeloBase, ModeloImutavel


class Regiao(ModeloBase):
    """Dado curado pela plataforma (§3.8.1, §3.8.2) — o CEP nunca é a régua da
    região, só a chave de busca contra `RegiaoFaixaCep`."""

    class Tipo(models.TextChoices):
        CIDADE = "CIDADE", "Cidade"
        BAIRRO = "BAIRRO", "Bairro"

    nome = models.CharField(max_length=100)
    uf = models.CharField(max_length=2)
    tipo = models.CharField(max_length=10, choices=Tipo.choices)
    pai = models.ForeignKey(
        "self",
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="filhos",
    )
    # Centroide (§3.8.5) — NULOS na onda 1, usados só quando houver distância real.
    latitude = models.DecimalField(max_digits=9, decimal_places=6, null=True, blank=True)
    longitude = models.DecimalField(max_digits=9, decimal_places=6, null=True, blank=True)
    ativa = models.BooleanField(default=True)

    class Meta:
        verbose_name = "região"
        verbose_name_plural = "regiões"
        ordering = ["uf", "nome"]
        constraints = [
            models.UniqueConstraint(
                fields=["nome", "uf", "tipo", "pai"],
                name="regiao_unica_por_nome_uf_tipo_pai",
            ),
        ]

    def __str__(self):
        # Bairro leva a cidade: "Centro" existe nas três cidades do piloto, e o
        # autocomplete do Admin (cobertura do taxi dog) mostraria três iguais.
        if self.tipo == self.Tipo.BAIRRO and self.pai_id is not None:
            return f"{self.nome} ({self.pai.nome})/{self.uf}"
        return f"{self.nome}/{self.uf}"


class RegiaoFaixaCep(ModeloBase):
    """Uma linha por trecho contíguo — um bairro pode ter mais de uma linha
    quando a faixa dele não é contígua (§3.8.1)."""

    regiao = models.ForeignKey(Regiao, on_delete=models.CASCADE, related_name="faixas_cep")
    cep_inicio = models.PositiveIntegerField()
    cep_fim = models.PositiveIntegerField()

    class Meta:
        verbose_name = "faixa de CEP"
        verbose_name_plural = "faixas de CEP"
        ordering = ["cep_inicio"]
        constraints = [
            models.CheckConstraint(
                condition=models.Q(cep_inicio__lte=models.F("cep_fim")),
                name="faixa_cep_inicio_menor_ou_igual_fim",
            ),
        ]

    def __str__(self):
        return f"{self.cep_inicio:08d}-{self.cep_fim:08d} → {self.regiao}"


class RegiaoApelido(ModeloBase):
    """Dado de busca, não de resolução — 'Jd. Paulista' → Jardim Paulista."""

    regiao = models.ForeignKey(Regiao, on_delete=models.CASCADE, related_name="apelidos")
    nome = models.CharField(max_length=100)

    class Meta:
        verbose_name = "apelido da região"
        verbose_name_plural = "apelidos da região"
        ordering = ["nome"]

    def __str__(self):
        return self.nome


class BairroNaoReconhecido(ModeloBase):
    """Bairro que o ViaCEP devolveu e a curadoria ainda não tem (§3.8.1, revisão
    de 24/11/2026). O endereço fica na cidade, e o nome é contado aqui para a
    curadoria decidir: virar `Regiao` `BAIRRO`, virar `RegiaoApelido` de um que
    já existe, ou ficar de fora.

    ⚠️ Contagem por nome, **sem o CEP** e sem ligação a cliente (§16.3): é dado de
    curadoria, não de pessoa. **Só o nome que o ViaCEP devolveu e não casou**
    (T-062): bairro vazio e ViaCEP fora do ar não têm o que curar e não criam linha
    — as linhas de `nome` vazio que já existem são de antes da T-062."""

    cidade = models.ForeignKey(Regiao, on_delete=models.PROTECT, related_name="bairros_nao_reconhecidos")
    nome = models.CharField(max_length=100, blank=True)
    contagem = models.PositiveIntegerField(default=0)

    class Meta:
        verbose_name = "bairro não reconhecido"
        verbose_name_plural = "bairros não reconhecidos"
        ordering = ["-contagem", "nome"]
        constraints = [
            models.UniqueConstraint(fields=["cidade", "nome"], name="bairro_nao_reconhecido_unico_por_cidade"),
        ]

    def __str__(self):
        return f"{self.nome or '(sem bairro)'} — {self.cidade} ({self.contagem})"


class ConsultaViaCep(ModeloImutavel):
    """Uma linha por consulta que DE FATO saiu para o ViaCEP — a contagem dos dois
    tetos (por tutor e global, `nucleo/parametros.py`; G106 (2), T-062). O ViaCEP
    bloqueia o IP do servidor que consulta em laço, e o bloqueio derruba as três
    portas juntas: o endereço do tutor, o do fornecedor e a busca anônima (G52).

    ⚠️ **Sem o CEP** (§16.3): só quem consultou e quando. `cliente` nulo é consulta
    sem tutor — a do fornecedor e a da busca anônima, que contam só no teto global.
    Append-only: ninguém edita uma consulta que já aconteceu. O limite por IP da
    busca por CEP (T-041) NÃO mora aqui: é o `contas.ContadorDeTentativas`, sem IP em
    claro — a decisão de 13/12/2026 pediu contador próprio com incremento atômico."""

    # CASCADE: a linha só existe para o teto da última hora; não é histórico de ninguém.
    cliente = models.ForeignKey(
        "contas.PerfilCliente",
        on_delete=models.CASCADE,
        null=True,
        blank=True,
        related_name="consultas_viacep",
        db_index=False,  # o índice (cliente, criado_em) abaixo já serve à FK
    )

    class Meta:
        verbose_name = "consulta ao ViaCEP"
        verbose_name_plural = "consultas ao ViaCEP"
        indexes = [
            # O teto global lê "quantas desde X"; o do tutor, "quantas deste tutor desde X".
            models.Index(fields=["criado_em"], name="consulta_viacep_criado_em"),
            models.Index(fields=["cliente", "criado_em"], name="consulta_viacep_cliente"),
        ]

    def __str__(self):
        return f"Consulta ao ViaCEP em {self.criado_em:%d/%m/%Y %H:%M}"
