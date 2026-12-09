"""Apoio de catálogo para os testes de busca (T-069).

Desde a T-069 a busca só mostra o fornecedor APROVADO **com catálogo** — ao
menos uma célula vendável (§17.11.19 A6). Os cenários das buscas sem pet
(`duas_empresas` e os que nascem dele) não cadastravam catálogo; com
`catalogo_minimo` cada fornecedor ganha uma célula só, numa combinação que
nenhum pet desses testes tem (cão MINI de pelo DURO), de um serviço próprio do
teste: conta como "tem catálogo" e não muda o que a busca com pet encontra.
"""

from catalogo.models import ItemCatalogo, PrecoServico, Servico

SLUG_DO_SERVICO_DE_BASE = "base-do-teste"


def catalogo_minimo(*fornecedores):
    servico, _ = Servico.objects.get_or_create(
        slug=SLUG_DO_SERVICO_DE_BASE, defaults={"nome": "Serviço de base (teste)", "ordem": 999}
    )
    for fornecedor in fornecedores:
        item, _ = ItemCatalogo.objects.get_or_create(fornecedor=fornecedor, servico=servico)
        PrecoServico.objects.get_or_create(
            item_catalogo=item,
            especie="CAO",
            porte="MINI",
            pelagem="DURO",
            defaults={"modo": PrecoServico.Modo.COBRADO, "preco_centavos": 5000, "duracao_minutos": 30},
        )
