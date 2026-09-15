import math

from pets.models import PELAGENS_POR_ESPECIE, PORTES_POR_ESPECIE

from .models import AplicabilidadeServico, ItemCatalogo, PrecoServico, Servico


class AncoraInvalida(Exception):
    """§5.4 — a coerência de `incluido_em` com o fornecedor não é expressável
    numa constraint (cruza `ItemCatalogo` do serviço e da âncora), por isso
    mora aqui. O banco continua sendo o backstop para `incluido_em = servico`
    (§4.19); esta exceção cobre o que ele não alcança."""


def validar_ancora(fornecedor, servico, servico_ancora):
    """A regra em si, separada de `definir_ancora` para que o Admin (que
    edita `incluido_em` fora do fluxo de serviço) valide pelo mesmo caminho
    — nunca uma segunda cópia da regra divergindo da primeira."""
    if servico_ancora == servico:
        raise AncoraInvalida(f"'{servico.nome}' não pode ser âncora de si mesmo.")
    if not ItemCatalogo.objects.filter(fornecedor=fornecedor, servico=servico_ancora, ativo=True).exists():
        raise AncoraInvalida(f"O fornecedor não oferece '{servico_ancora.nome}' — não pode ser âncora.")


def definir_ancora(item, servico_ancora):
    """Recusa o próprio serviço como âncora e recusa âncora que o fornecedor
    não oferece — "oferecer" é ter `ItemCatalogo` ativo para esse serviço
    (§5.2: o âncora precisa poder ser vendido para a cortesia existir)."""
    validar_ancora(item.fornecedor, item.servico, servico_ancora)

    item.incluido_em = servico_ancora
    item.save(update_fields=["incluido_em", "atualizado_em"])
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
    centavos. `9999 → 10000`; `9000` fica.

    `round()` primeiro porque centavo é a menor unidade — o `preco_centavos`
    que chega aqui é `base × fator` em ponto flutuante, e `3000 × 1.1` vira
    `3300.0000000000005` no Python. Sem o `round()`, essa sobra de ponto
    flutuante empurra `9000×1.1` de 9900 para 9910: uma dezena inteira a
    mais, silenciosa, em toda combinação de base e fator que devia cair
    exata numa dezena. Trabalhar em inteiro depois evita repetir o problema
    na divisão por 10."""
    centavos = round(preco_centavos)
    resto = centavos % 10
    return centavos if resto == 0 else centavos + (10 - resto)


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

    # O bloqueio (§5.7) só varia por pelagem, nunca por porte — resolvido uma
    # vez, fora do laço de porte, em vez de reconsultar a cada célula.
    pelagens_aplicaveis = [
        pelagem
        for pelagem in PELAGENS_POR_ESPECIE[especie]
        if servico_aplicavel(item_catalogo.servico, especie, pelagem)
    ]

    celulas = []
    for porte in PORTES_POR_ESPECIE[especie]:
        if porte not in portes_atendidos:
            continue
        for pelagem in pelagens_aplicaveis:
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
