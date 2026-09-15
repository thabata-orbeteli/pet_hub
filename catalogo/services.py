from .models import AplicabilidadeServico, ItemCatalogo, Servico


class AncoraInvalida(Exception):
    """§5.4 — a coerência de `incluido_em` com o fornecedor não é expressável
    numa constraint (cruza `ItemCatalogo` do serviço e da âncora), por isso
    mora aqui. O banco continua sendo o backstop para `incluido_em = servico`
    (§4.19); esta exceção cobre o que ele não alcança."""


def definir_ancora(item, servico_ancora):
    """Recusa o próprio serviço como âncora e recusa âncora que o fornecedor
    não oferece — "oferecer" é ter `ItemCatalogo` ativo para esse serviço
    (§5.2: o âncora precisa poder ser vendido para a cortesia existir)."""
    if servico_ancora == item.servico:
        raise AncoraInvalida(f"'{item.servico.nome}' não pode ser âncora de si mesmo.")
    if not ItemCatalogo.objects.filter(fornecedor=item.fornecedor, servico=servico_ancora, ativo=True).exists():
        raise AncoraInvalida(f"O fornecedor não oferece '{servico_ancora.nome}' — não pode ser âncora.")

    item.incluido_em = servico_ancora
    item.save(update_fields=["incluido_em"])
    return item


def servico_aplicavel(servico, especie, pelagem):
    """§5.7 — a tabela é lista de BLOQUEIOS; ausência de linha = aplicável."""
    return not AplicabilidadeServico.objects.filter(servico=servico, especie=especie, pelagem=pelagem).exists()


def servicos_aplicaveis(especie, pelagem):
    """Todo serviço ativo, exceto os bloqueados para esta espécie × pelagem (§5.7)."""
    bloqueados = AplicabilidadeServico.objects.filter(especie=especie, pelagem=pelagem).values("servico_id")
    return Servico.objects.filter(ativo=True).exclude(id__in=bloqueados)
