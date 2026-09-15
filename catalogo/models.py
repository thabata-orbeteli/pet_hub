from django.db import models

from nucleo.models import ModeloBase
from pets.models import Especie, Pelagem


class Servico(ModeloBase):
    """Catálogo FECHADO da plataforma (§3.4, `catalogo-servicos.md` §1) — o
    fornecedor escolhe quais oferece, nunca digita o nome.

    `slug` e `nome` são separados porque o que pode mudar é o nome: o K7 pode
    mostrar que o mercado chama trimming/stripping de "deslanche"
    (`catalogo-servicos.md` §1.12). Renomear vira data migration de uma linha,
    e o slug — que é o que o código e as FKs usam — não se mexe.
    """

    slug = models.SlugField(max_length=30, unique=True)
    nome = models.CharField(max_length=60)
    descricao = models.TextField(blank=True)
    # Múltiplos de 10: serviço novo entra no meio sem renumerar os outros.
    ordem = models.PositiveSmallIntegerField()
    # Desativar é a operação real; apagar serviço já referenciado por
    # ItemCatalogo não acontece.
    ativo = models.BooleanField(default=True)

    class Meta:
        ordering = ["ordem", "slug"]
        verbose_name = "serviço"
        verbose_name_plural = "serviços"

    def __str__(self):
        return self.nome


class AplicabilidadeServico(ModeloBase):
    """§5.7 — TODA LINHA AQUI É UM BLOQUEIO. Não existe campo `aplicavel`;
    ausência de linha significa aplicável. A plataforma só impede o que causa
    dano ao pet — todo o resto é catálogo do fornecedor (modo `NAO_OFERECE`,
    §5), nunca regra técnica da Pet Hub.

    `motivo` é obrigatório: obriga quem adicionar um bloqueio novo a
    justificá-lo, e é o que impede a tabela de virar manual clínico.
    """

    servico = models.ForeignKey(Servico, on_delete=models.PROTECT, related_name="bloqueios")
    especie = models.CharField(max_length=4, choices=Especie.choices)
    pelagem = models.CharField(max_length=12, choices=Pelagem.choices)
    motivo = models.CharField(max_length=200)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["servico", "especie", "pelagem"], name="aplicabilidade_servico_unica"),
        ]
        verbose_name = "aplicabilidade de serviço"
        verbose_name_plural = "aplicabilidades de serviço"

    def __str__(self):
        return f"{self.servico.nome} bloqueado em {self.especie}·{self.pelagem}"
