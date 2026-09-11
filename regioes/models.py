from django.db import models

from nucleo.models import ModeloBase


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
        ordering = ["uf", "nome"]
        constraints = [
            models.UniqueConstraint(
                fields=["nome", "uf", "tipo", "pai"],
                name="regiao_unica_por_nome_uf_tipo_pai",
            ),
        ]

    def __str__(self):
        return f"{self.nome}/{self.uf}"


class RegiaoFaixaCep(ModeloBase):
    """Uma linha por trecho contíguo — um bairro pode ter mais de uma linha
    quando a faixa dele não é contígua (§3.8.1)."""

    regiao = models.ForeignKey(Regiao, on_delete=models.CASCADE, related_name="faixas_cep")
    cep_inicio = models.PositiveIntegerField()
    cep_fim = models.PositiveIntegerField()

    class Meta:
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
        ordering = ["nome"]

    def __str__(self):
        return self.nome
