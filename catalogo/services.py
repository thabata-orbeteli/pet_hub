import math

from pets.models import PELAGENS_POR_ESPECIE, PORTES_POR_ESPECIE

from .models import AplicabilidadeServico, ItemCatalogo, PrecoServico, Servico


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


def _arredondar_preco_para_cima_na_dezena_de_centavos(preco_centavos):
    """§5.6 — arredondamento do preço gerado: sempre para cima, na dezena de
    centavos. `9999 → 10000`; `9000` fica."""
    return math.ceil(preco_centavos / 10) * 10


def _arredondar_duracao_para_multiplo_de_5(duracao_minutos):
    """Múltiplo de 5 minutos mais próximo, empate sobe — 87 min gravado na
    célula é ilegível na tela do dono; a grade de 30 min (§3.5.1) arredonda
    de novo depois. Nunca cai abaixo de 5, para não estourar a C4."""
    arredondado = 5 * math.floor(duracao_minutos / 5 + 0.5)
    return max(5, int(arredondado))


def gerar_matriz(
    item_catalogo,
    especie,
    preco_base_centavos,
    duracao_base_minutos,
    modo_base,
    multiplicadores_porte,
    multiplicadores_pelagem,
    portes_atendidos,
):
    """§5.6 — resolução do K6: armazena-se a matriz explícita, cadastra-se com
    preço/duração/modo base + multiplicadores. Função PURA: devolve as
    instâncias de `PrecoServico`, não persiste — quem grava é o chamador.

    Multiplicadores não são persistidos (§3.4.4) — entram, geram, somem; um
    fator ausente no dicionário vale 1. O mesmo fator escala preço e duração
    por economia de onboarding (§5.6), não porque os dois andem juntos: a
    célula gerada é editável depois.

    C1 na porta da função — `portes_atendidos` fora da régua da espécie
    (§2.2) falha com `ValueError` antes de gerar qualquer célula. O banco
    continua sendo o backstop (`preco_servico_porte_valido_para_gato`).
    """
    portes_validos = set(PORTES_POR_ESPECIE[especie])
    portes_invalidos = set(portes_atendidos) - portes_validos
    if portes_invalidos:
        raise ValueError(
            f"Porte(s) inválido(s) para {especie}: {sorted(p.value for p in portes_invalidos)} — "
            f"régua permitida: {[p.value for p in PORTES_POR_ESPECIE[especie]]}."
        )

    celulas = []
    for porte in PORTES_POR_ESPECIE[especie]:
        if porte not in portes_atendidos:
            continue
        for pelagem in PELAGENS_POR_ESPECIE[especie]:
            if not servico_aplicavel(item_catalogo.servico, especie, pelagem):
                continue
            fator = multiplicadores_porte.get(porte, 1) * multiplicadores_pelagem.get(pelagem, 1)
            celulas.append(
                PrecoServico(
                    item_catalogo=item_catalogo,
                    especie=especie,
                    porte=porte,
                    pelagem=pelagem,
                    modo=modo_base,
                    preco_centavos=_arredondar_preco_para_cima_na_dezena_de_centavos(preco_base_centavos * fator),
                    duracao_minutos=_arredondar_duracao_para_multiplo_de_5(duracao_base_minutos * fator),
                )
            )
    return celulas
