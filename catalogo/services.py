from .models import AplicabilidadeServico, Servico


def servico_aplicavel(servico, especie, pelagem):
    """§5.7 — a tabela é lista de BLOQUEIOS; ausência de linha = aplicável."""
    return not AplicabilidadeServico.objects.filter(servico=servico, especie=especie, pelagem=pelagem).exists()


def servicos_aplicaveis(especie, pelagem):
    """Todo serviço ativo, exceto os bloqueados para esta espécie × pelagem (§5.7)."""
    bloqueados = AplicabilidadeServico.objects.filter(especie=especie, pelagem=pelagem).values("servico_id")
    return Servico.objects.filter(ativo=True).exclude(id__in=bloqueados)
