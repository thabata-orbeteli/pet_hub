from django.db import models

from fornecedores.models import Fornecedor
from nucleo.managers import QuerySetComDono, QuerySetComFornecedorComoDono
from nucleo.models import ModeloBase
from pets.models import PELAGENS_POR_ESPECIE, PORTES_POR_ESPECIE, Especie, Pelagem, Porte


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


class QuerySetDoPrecoServico(QuerySetComDono):
    """`PrecoServico` só tem `item_catalogo_id` — empresa e fornecedor chegam
    por join (§3.4.8), sem `fornecedor_id` denormalizado."""

    campo_empresa = "item_catalogo__fornecedor__empresa_id"
    campo_fornecedor = "item_catalogo__fornecedor_id"


class PrecoServico(ModeloBase):
    """§3.4.1 — a célula da matriz: espécie × porte × pelagem. MUTÁVEL —
    nunca `ModeloImutavel`: o fornecedor reajusta preço, o histórico vive no
    snapshot do agendamento (§4.7, §3.6.3).

    A matriz NASCE VAZIA (§3.4.6) — célula ausente é `NAO_OFERECE` implícito;
    toda linha que existe aqui foi configurada por alguém, e é isso que
    permite `preco_centavos` ser `NOT NULL` e `> 0` mesmo para `NAO_OFERECE`
    já cadastrado (desliga sem perder o preço).
    """

    class Modo(models.TextChoices):
        COBRADO = "COBRADO", "Cobrado"
        INCLUSO = "INCLUSO", "Incluso"
        NAO_OFERECE = "NAO_OFERECE", "Não oferece"

    item_catalogo = models.ForeignKey(ItemCatalogo, on_delete=models.CASCADE, related_name="precos")
    especie = models.CharField(max_length=4, choices=Especie.choices)
    porte = models.CharField(max_length=7, choices=Porte.choices)
    pelagem = models.CharField(max_length=12, choices=Pelagem.choices)
    modo = models.CharField(max_length=11, choices=Modo.choices)
    # Sempre preenchido, inclusive quando INCLUSO — item incluso é vendido
    # avulso quando o âncora não está no carrinho (§5.2).
    preco_centavos = models.PositiveIntegerField()
    duracao_minutos = models.PositiveSmallIntegerField()

    objects = QuerySetDoPrecoServico.as_manager()

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["item_catalogo", "especie", "porte", "pelagem"],
                name="preco_servico_celula_unica",
            ),
            # C1 §2.2 — gato tem régua de porte própria (PEQUENO de gato ≠
            # PEQUENO de cão).
            models.CheckConstraint(
                condition=~models.Q(especie=Especie.GATO)
                | models.Q(porte__in=[porte.value for porte in PORTES_POR_ESPECIE[Especie.GATO]]),
                name="preco_servico_porte_valido_para_gato",
            ),
            # C2 §3.6 — gato só usa CURTO e LONGO.
            models.CheckConstraint(
                condition=~models.Q(especie=Especie.GATO)
                | models.Q(pelagem__in=[pelagem.value for pelagem in PELAGENS_POR_ESPECIE[Especie.GATO]]),
                name="preco_servico_pelagem_valida_para_gato",
            ),
            # C3 §5.2 — item incluso não tem preço zero: precisa poder ser
            # vendido avulso.
            models.CheckConstraint(condition=models.Q(preco_centavos__gt=0), name="preco_servico_preco_positivo"),
            models.CheckConstraint(condition=models.Q(duracao_minutos__gt=0), name="preco_servico_duracao_positiva"),
        ]
        verbose_name = "preço de serviço"
        verbose_name_plural = "preços de serviço"

    def __str__(self):
        return f"{self.item_catalogo} · {self.especie}/{self.porte}/{self.pelagem}"
