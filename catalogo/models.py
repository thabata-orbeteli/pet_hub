from django.db import models

from nucleo.models import ModeloBase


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
