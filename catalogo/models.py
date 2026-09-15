from django.db import models

from fornecedores.models import Fornecedor
from nucleo.managers import QuerySetComFornecedorComoDono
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


class ItemCatalogo(ModeloBase):
    """§3.4.1 — o que o fornecedor declara oferecer. `incluido_em` aponta para
    `Servico`, não para `ItemCatalogo`: custa a mesma coisa hoje e evita
    migração quando aparecer "hidratação inclusa no combo de tosa" (§5.4).

    A coerência de `incluido_em` com o próprio fornecedor não é expressável
    numa constraint (cruza duas linhas), então mora em `services.definir_ancora`.

    `vigencia_*` entram nulas, sem lógica: reserva de espaço para promoção
    (§5.5), sem construir gestão de promoção nenhuma.
    """

    fornecedor = models.ForeignKey(Fornecedor, on_delete=models.CASCADE, related_name="itens_catalogo")
    # PROTECT: o catálogo da plataforma sai de circulação por `ativo=False`,
    # nunca por DELETE (mesmo motivo de AplicabilidadeServico.servico).
    servico = models.ForeignKey(Servico, on_delete=models.PROTECT, related_name="itens_catalogo")
    incluido_em = models.ForeignKey(
        Servico,
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="itens_que_incluem",
    )
    vigencia_inicio = models.DateField(null=True, blank=True)
    vigencia_fim = models.DateField(null=True, blank=True)
    ativo = models.BooleanField(default=True)

    objects = QuerySetComFornecedorComoDono.as_manager()

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["fornecedor", "servico"], name="item_catalogo_unico_por_fornecedor"),
            models.CheckConstraint(
                condition=models.Q(incluido_em__isnull=True) | ~models.Q(incluido_em=models.F("servico")),
                name="item_catalogo_ancora_diferente_do_servico",
            ),
        ]
        verbose_name = "item de catálogo"
        verbose_name_plural = "itens de catálogo"

    def __str__(self):
        return f"{self.fornecedor} · {self.servico.nome}"
