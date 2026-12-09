import dataclasses
import math
from decimal import Decimal

from fornecedores.models import MINUTOS_DA_GRADE, PoliticaCondicao
from nucleo.services import ReservaInvalida
from pets.models import PELAGENS_POR_ESPECIE, PORTES_POR_ESPECIE, CondicaoPet
from pets.services import condicoes_do_pet, preposicao_de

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


def celulas_vendaveis():
    """T-069 (§17.11.19 A6) — a célula que vende a ALGUM pet: item ATIVO, de
    serviço ativo, em modo `COBRADO`/`INCLUSO`. É o "tem catálogo" da busca sem
    pet: um fornecedor sem nenhuma destas não tem o que vender e não aparece.
    `celulas_oferecidas` é esta mesma regra recortada para um pet."""
    return PrecoServico.objects.filter(
        item_catalogo__ativo=True,
        item_catalogo__servico__ativo=True,
        modo__in=[PrecoServico.Modo.COBRADO, PrecoServico.Modo.INCLUSO],
    )


def celulas_oferecidas(pet):
    """E3.x4 — A regra do que se pode vender a este pet, num lugar só: a célula
    da matriz (espécie × porte × pelagem do pet) de item ATIVO, em modo
    `COBRADO`/`INCLUSO` (`NAO_OFERECE` cadastrado não conta, §3.4.6), de um
    serviço aplicável — ativo e não bloqueado (§5.7, `servicos_aplicaveis`).

    Sem filtro de fornecedor, de propósito: quem chama filtra. A busca a usa
    como subconsulta correlacionada (`Exists`, §3.8.8) e o carrinho por
    fornecedor (`servicos_oferecidos`) — os dois leem ESTA regra, então a lista
    mostra um pet shop só se o carrinho tem o que vender nele."""
    return celulas_vendaveis().filter(
        item_catalogo__servico__in=servicos_aplicaveis(pet.especie, pet.pelagem),
        especie=pet.especie,
        porte=pet.porte,
        pelagem=pet.pelagem,
    )


def servicos_oferecidos(fornecedor, pet):
    """E3.x4 — o que o carrinho lista para este pet neste fornecedor, na ordem
    do catálogo da plataforma (`Servico.Meta.ordering`). Escopo por
    `fornecedor` explícito, não `.para(membro)`: quem chama é o fluxo do
    cliente, sem `Membro` — o mesmo desenho de `compor_atendimento`. É leitura:
    o preço e a duração continuam sendo de `compor_atendimento`."""
    ofertados = celulas_oferecidas(pet).filter(item_catalogo__fornecedor=fornecedor)
    return Servico.objects.filter(id__in=ofertados.values("item_catalogo__servico_id"))


TIPO_BLOQUEADO = "bloqueado"
TIPO_INDISPONIVEL = "indisponível"


@dataclasses.dataclass(frozen=True, slots=True)
class ServicoNaoOferecido:
    """G53 — um serviço que o pet shop faz, mas não para ESTE pet, com o texto pronto
    para a tela. `tipo`: `bloqueado` (a plataforma barra, §5.7 — `texto` é o
    `AplicabilidadeServico.motivo`) ou `indisponível` (o pet shop não faz para
    esse perfil — `NAO_OFERECE` ou célula nunca cadastrada)."""

    servico: Servico
    tipo: str
    texto: str


def servicos_nao_oferecidos(fornecedor, pet):
    """G53 (T-037) — o que o carrinho mostra COM O MOTIVO, em vez de omitir: os
    serviços que o fornecedor oferece em ALGUM perfil e que `servicos_oferecidos`
    não traz para este pet. Leitura ao lado de `servicos_oferecidos`, que NÃO
    muda — a busca e a composição dependem de ela trazer só o oferecido.

    "Nem aparece" vale para o que o fornecedor não oferece em perfil nenhum, e
    para serviço `ativo=False` (§5, §5.7, §6.2). Ordem: indisponível antes de
    bloqueado, cada grupo na ordem do catálogo (`Servico.Meta.ordering`). Um
    serviço bloqueado pela plataforma é sempre `bloqueado`, mesmo que a célula do
    fornecedor seja `NAO_OFERECE` — o dano ao pet é o motivo que importa."""
    oferecidos = set(servicos_oferecidos(fornecedor, pet).values_list("pk", flat=True))
    do_fornecedor = Servico.objects.filter(
        ativo=True,
        id__in=PrecoServico.objects.filter(
            item_catalogo__fornecedor=fornecedor,
            item_catalogo__ativo=True,
            modo__in=[PrecoServico.Modo.COBRADO, PrecoServico.Modo.INCLUSO],
        ).values("item_catalogo__servico_id"),
    )
    motivos = dict(
        AplicabilidadeServico.objects.filter(especie=pet.especie, pelagem=pet.pelagem).values_list("servico_id", "motivo")
    )
    texto_indisponivel = f"Esse lugar não faz para o perfil {preposicao_de(pet)} {pet.nome}."
    indisponiveis, bloqueados = [], []
    for servico in do_fornecedor:
        if servico.pk in oferecidos:
            continue
        if servico.pk in motivos:
            bloqueados.append(ServicoNaoOferecido(servico, TIPO_BLOQUEADO, motivos[servico.pk]))
        else:
            indisponiveis.append(ServicoNaoOferecido(servico, TIPO_INDISPONIVEL, texto_indisponivel))
    return indisponiveis + bloqueados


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


# ─── Composição de duração e preço do carrinho — §3.4.3, §3.4.9 (E3.1) ───


@dataclasses.dataclass(frozen=True, slots=True)
class CelulaEscolhida:
    """Uma célula da matriz (§3.4.1) escolhida para o carrinho — o que o
    núcleo `compor` recebe, já resolvida por quem chama (o wrapper
    `compor_atendimento`, ou um teste). `ancora_servico_id` é
    `ItemCatalogo.incluido_em_id`: pode ser `None`."""

    servico_id: object
    nome: str
    modo: str
    preco_centavos: int
    duracao_minutos: int
    ancora_servico_id: object | None


@dataclasses.dataclass(frozen=True, slots=True)
class CondicaoAplicada:
    """Uma condição do pet que o fornecedor ATENDE (§3.3.1, §4.9) — já
    filtrada por quem chama; o núcleo só soma os minutos."""

    slug: str
    acrescimo_minutos: int


@dataclasses.dataclass(frozen=True, slots=True)
class LinhaComposta:
    """Uma linha do carrinho, no formato que a E3.2 congela em
    `ItemAgendamento` (§3.6.2). `modo` e `preco_centavos` já são o EFETIVO
    (R2, §3.4.9): `INCLUSO` só quando o preço realmente zerou — nunca o modo
    cadastrado na célula por si só."""

    servico_id: object
    nome: str
    preco_centavos: int
    duracao_minutos: int
    modo: str


@dataclasses.dataclass(frozen=True, slots=True)
class Composicao:
    """O resultado de compor um carrinho para um pet — duração e preço já
    somados, prontos para o slot do fixo, o `fim` do agendamento e o
    congelamento em `Agendamento`/`ItemAgendamento` (E3.2).

    `especie`/`porte`/`pelagem`/`peso_kg` são o SNAPSHOT do pet no momento em
    que a célula foi escolhida (E3.2a) — a E3.2b congela o `Agendamento` a
    partir DESTES campos, nunca re-derivando do `Pet` ao vivo: entre compor e
    gravar o tutor pode editar o peso, e o que vale é o que decidiu o preço
    agora (§4.7). Ficam `None` só quando saem do núcleo `compor()`, que não
    vê o pet — `compor_atendimento` sempre os preenche."""

    duracao_minutos: int
    preco_centavos: int
    buffer_minutos: int
    condicoes_aplicadas: tuple[CondicaoAplicada, ...]
    linhas: tuple[LinhaComposta, ...]
    especie: str | None = None
    porte: str | None = None
    pelagem: str | None = None
    peso_kg: Decimal | None = None


def _arredondar_duracao_para_cima_na_grade(duracao_minutos):
    """§3.5.1 — os inícios caem em blocos de `MINUTOS_DA_GRADE`; a duração
    composta sempre arredonda PARA CIMA, nunca para baixo (o colchão absorve
    atraso, nunca cria expectativa que o atendimento não cumpre)."""
    resto = duracao_minutos % MINUTOS_DA_GRADE
    return duracao_minutos if resto == 0 else duracao_minutos + (MINUTOS_DA_GRADE - resto)


def compor(celulas, condicoes, buffer_minutos):
    """§3.4.3 — núcleo PURO: nenhuma query, opera sobre valores já
    carregados por quem chama. Levanta `ReservaInvalida` (R1, R6) com
    mensagem pronta para a tela — a mesma exceção que `criar_reserva` já usa.

    R1 (célula `NAO_OFERECE`) e R6 (carrinho vazio, serviço repetido) são
    inteiramente do núcleo. R2 (INCLUSO) também: a duração de toda célula
    soma sempre; o preço zera só quando o serviço-âncora está no carrinho —
    `ancora_servico_id` nulo conta como âncora ausente, cobra avulso.
    """
    celulas = list(celulas)
    if not celulas:
        raise ReservaInvalida("Escolha pelo menos um serviço.")

    vistos = set()
    for celula in celulas:
        if celula.servico_id in vistos:
            raise ReservaInvalida(f'"{celula.nome}" entrou duas vezes no carrinho.')
        vistos.add(celula.servico_id)
        if celula.modo == PrecoServico.Modo.NAO_OFERECE:
            raise ReservaInvalida(f'Esse fornecedor não oferece "{celula.nome}" para esse pet.')

    presentes_no_carrinho = vistos
    linhas = []
    for celula in celulas:
        if celula.modo == PrecoServico.Modo.INCLUSO and celula.ancora_servico_id in presentes_no_carrinho:
            preco_efetivo, modo_efetivo = 0, PrecoServico.Modo.INCLUSO
        else:
            preco_efetivo, modo_efetivo = celula.preco_centavos, PrecoServico.Modo.COBRADO
        linhas.append(
            LinhaComposta(
                servico_id=celula.servico_id,
                nome=celula.nome,
                preco_centavos=preco_efetivo,
                duracao_minutos=celula.duracao_minutos,
                modo=modo_efetivo,
            )
        )

    duracao_bruta = (
        sum(celula.duracao_minutos for celula in celulas)
        + sum(condicao.acrescimo_minutos for condicao in condicoes)
        + buffer_minutos
    )

    return Composicao(
        duracao_minutos=_arredondar_duracao_para_cima_na_grade(duracao_bruta),
        preco_centavos=sum(linha.preco_centavos for linha in linhas),
        buffer_minutos=buffer_minutos,
        condicoes_aplicadas=tuple(condicoes),
        linhas=tuple(linhas),
    )


def _celula_do_servico(fornecedor, pet, servico):
    """A célula da matriz para este serviço × pet, com escopo de fornecedor
    por join (§3.4.8) — sem `fornecedor_id` denormalizado em `PrecoServico`.

    Sai de `celulas_oferecidas` — a MESMA regra do carrinho
    (`servicos_oferecidos`) e da busca (G48, E3.x5): o que não se oferece a
    este pet aqui é recusado nomeando o serviço, porque não há célula vendável
    para `compor` examinar. Isso inclui célula ausente (`NAO_OFERECE` implícito,
    §3.4.6), `NAO_OFERECE` explícito, item inativo, e serviço bloqueado (§5.7)
    ou desativado — célula criada à mão no Admin não se vende por quem chamar
    o serviço direto. Uma mensagem só: o tutor não precisa do porquê."""
    preco = (
        celulas_oferecidas(pet)
        .filter(item_catalogo__fornecedor=fornecedor, item_catalogo__servico=servico)
        .select_related("item_catalogo")
        .first()
    )
    if preco is None:
        raise ReservaInvalida(f'Esse fornecedor não oferece "{servico.nome}" para o {pet.nome}.')
    return CelulaEscolhida(
        servico_id=servico.pk,
        nome=servico.nome,
        modo=preco.modo,
        preco_centavos=preco.preco_centavos,
        duracao_minutos=preco.duracao_minutos,
        ancora_servico_id=preco.item_catalogo.incluido_em_id,
    )


def _condicao_aplicada(fornecedor, slug):
    """R3, §4.9 — três estados, nunca dois: `PoliticaCondicao` ausente é tão
    recusa quanto `atende=False` explícito. `acrescimo_tipo`/`acrescimo_valor`
    nem são lidos (R5 — step 2, §3.3.1): só os minutos entram no MVP."""
    condicao = CondicaoPet.objects.get(slug=slug)
    politica = PoliticaCondicao.objects.filter(fornecedor=fornecedor, condicao=condicao).first()
    if politica is None or not politica.atende:
        raise ReservaInvalida(f'Esse fornecedor não atende pets com a condição "{condicao.nome}".')
    return CondicaoAplicada(slug=slug, acrescimo_minutos=politica.acrescimo_minutos)


def compor_atendimento(fornecedor, pet, servicos, data_atendimento):
    """§3.4.3 — wrapper fino: carrega células e condições (escopo de
    fornecedor, §3.4.8) e chama `compor`. `data_atendimento` é a data contra
    a qual `IDOSO` é derivado (R4) — nunca "hoje". Escopo por `fornecedor`
    explícito, não `.para(membro)`: quem chama é o fluxo do cliente, sem
    `Membro` (mesmo desenho de `agendamentos.services.disponibilidade`).

    Só compõe o que `servicos_oferecidos` mostraria (G48, E3.x5): a oferta é
    `celulas_oferecidas`, lida em `_celula_do_servico`. Serviço bloqueado ou
    desativado levanta `ReservaInvalida` — e, chamada por `criar_reserva`, isso
    acontece antes do primeiro `FOR UPDATE` (§10.7)."""
    celulas = [_celula_do_servico(fornecedor, pet, servico) for servico in servicos]
    condicoes = [_condicao_aplicada(fornecedor, slug) for slug in condicoes_do_pet(pet, data_atendimento)]
    composicao = compor(celulas, condicoes, fornecedor.buffer_minutos)
    return dataclasses.replace(
        composicao, especie=pet.especie, porte=pet.porte, pelagem=pet.pelagem, peso_kg=pet.peso_kg
    )
