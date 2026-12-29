import dataclasses
from decimal import Decimal

from django.db import transaction

from fornecedores.models import MINUTOS_DA_GRADE, PoliticaCondicao
from nucleo.services import ReservaInvalida
from nucleo.tempo import MINUTOS_MAXIMO, mensagem_minutos_demais
from pets.models import PELAGENS_POR_ESPECIE, PORTES_POR_ESPECIE, CondicaoPet, Pelagem, Porte
from pets.services import condicoes_do_pet, preposicao_de

from .models import (
    AplicabilidadeServico,
    ItemCatalogo,
    LoteEspecie,
    LotePelagem,
    LotePorte,
    LoteServico,
    PrecoServico,
    Servico,
)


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


@dataclasses.dataclass(frozen=True, slots=True)
class PrecoETempo:
    """O que o dono digita por porte no cadastro em lote (§5.6, K6 revisto em
    14/11): o preço e o tempo da tabela de balcão dele, sem fator nenhum."""

    preco_centavos: int
    duracao_minutos: int


@dataclasses.dataclass(frozen=True, slots=True)
class AcrescimoPelagem:
    """O que cada pelagem soma ao pelo curto (§5.6): `minutos` vale sempre — é
    agenda —, e `centavos` só entra com "Cobro a mais por pelagem"."""

    minutos: int = 0
    centavos: int = 0


SEM_ACRESCIMO = AcrescimoPelagem()


def _validar_entrada_do_lote(especie, por_porte, acrescimo_pelagem):
    """Tudo o que o lote recebe é conferido ANTES de gerar qualquer célula —
    nunca uma matriz parcial. C1 e C2 na porta (§2.2, §3.6); o banco continua
    sendo o backstop (`preco_servico_porte_valido_para_gato`, C3, C4)."""
    portes_invalidos = set(por_porte) - set(PORTES_POR_ESPECIE[especie])
    if portes_invalidos:
        raise ValueError(
            f"Porte(s) inválido(s) para {especie}: {sorted(p.value for p in portes_invalidos)} — "
            f"régua permitida: {[p.value for p in PORTES_POR_ESPECIE[especie]]}."
        )
    pelagens_invalidas = set(acrescimo_pelagem) - set(PELAGENS_POR_ESPECIE[especie])
    if pelagens_invalidas:
        raise ValueError(
            f"Pelagem(ns) inválida(s) para {especie}: {sorted(p.value for p in pelagens_invalidas)} — "
            f"permitidas: {[p.value for p in PELAGENS_POR_ESPECIE[especie]]}."
        )
    for porte, valor in por_porte.items():
        if valor.preco_centavos <= 0 or valor.duracao_minutos <= 0:
            raise ValueError(f"Preço e tempo do porte {porte} precisam ser maiores que zero.")
    for pelagem, acrescimo in acrescimo_pelagem.items():
        if acrescimo.minutos < 0 or acrescimo.centavos < 0:
            raise ValueError(f"O acréscimo da pelagem {pelagem} não pode ser negativo.")


def gerar_matriz(item_catalogo, especie, modo, por_porte, acrescimo_pelagem, cobra_por_pelagem):
    """§5.6 — o cadastro em lote SEM multiplicadores (K6 revisto em 14/11,
    L25): célula = preço e tempo do porte + o acréscimo da pelagem. O tempo a
    mais soma sempre (é agenda); o valor a mais só com `cobra_por_pelagem`
    ("Cobro a mais por pelagem" — há pet shop que não cobra).

    Função PURA: devolve as instâncias de `PrecoServico`, não persiste — quem
    grava é o chamador (e, ao gerar de novo, `regerar_matriz` decide o que
    mantém). Só gera os portes de `por_porte` (porte fora = não atende, §3.4.7)
    e nunca gera a pelagem bloqueada pela plataforma (§5.7). Pelagem fora de
    `acrescimo_pelagem` soma zero. Os valores são os que o dono digitou,
    somados: não há fator, então não há o que arredondar.
    """
    _validar_entrada_do_lote(especie, por_porte, acrescimo_pelagem)

    # O bloqueio (§5.7) só varia por pelagem, nunca por porte — resolvido uma
    # vez, fora do laço de porte, em vez de reconsultar a cada célula.
    pelagens_aplicaveis = [
        pelagem
        for pelagem in PELAGENS_POR_ESPECIE[especie]
        if servico_aplicavel(item_catalogo.servico, especie, pelagem)
    ]

    celulas = []
    for porte in PORTES_POR_ESPECIE[especie]:
        if porte not in por_porte:
            continue
        base = por_porte[porte]
        for pelagem in pelagens_aplicaveis:
            acrescimo = acrescimo_pelagem.get(pelagem, SEM_ACRESCIMO)
            celulas.append(
                PrecoServico(
                    item_catalogo=item_catalogo,
                    especie=especie,
                    porte=porte,
                    pelagem=pelagem,
                    modo=modo,
                    preco_centavos=base.preco_centavos + (acrescimo.centavos if cobra_por_pelagem else 0),
                    duracao_minutos=base.duracao_minutos + acrescimo.minutos,
                )
            )
    return celulas


def chave_da_celula(celula):
    """A identidade da célula dentro de um item (`preco_servico_celula_unica`),
    como `str` — o que sai do banco é `str`, o que sai de `gerar_matriz` é o
    membro do enum, e os dois precisam casar."""
    return (str(celula.especie), str(celula.porte), str(celula.pelagem))


@dataclasses.dataclass(frozen=True, slots=True)
class Regeracao:
    """O resultado de gerar a tabela de novo: `celulas` é o que o chamador
    grava (novas sem `pk`, existentes já com os valores novos) e `mantidas` é
    quantas ajustadas à mão ficaram como estavam — o número do aviso *"{N}
    valores ajustados à mão foram mantidos"* (§5.6, `catalogo.html` G11)."""

    celulas: list
    mantidas: int


def regerar_matriz(existentes, geradas, ajustadas, recalcular_ajustadas=False):
    """§5.6 — gerar a tabela de novo MANTÉM os ajustes feitos à mão, e
    *"Recalcular esses também"* (`recalcular_ajustadas`) os sobrescreve.

    Função PURA, como `gerar_matriz`: recebe as células que já existem no item,
    as recém-geradas e o conjunto de `chave_da_celula` das ajustadas à mão — de
    onde vem esse conjunto é do chamador, e esta função não depende dele. A
    célula existente que a geração não alcança (um porte que saiu do lote, uma
    pelagem bloqueada) não é tocada: tirar porte é outra decisão (§3.4.7), não
    efeito colateral de regerar. Sem efeito no banco."""
    por_chave = {chave_da_celula(celula): celula for celula in existentes}
    celulas = []
    mantidas = 0
    for gerada in geradas:
        chave = chave_da_celula(gerada)
        existente = por_chave.get(chave)
        if existente is None:
            celulas.append(gerada)
            continue
        existente.modo = gerada.modo
        if chave in ajustadas and not recalcular_ajustadas:
            # O ajuste à mão é de preço e tempo; o modo segue o lote ("Cobro" →
            # "Não faço" desliga também a célula ajustada).
            mantidas += 1
            celulas.append(existente)
            continue
        existente.preco_centavos = gerada.preco_centavos
        existente.duracao_minutos = gerada.duracao_minutos
        celulas.append(existente)
    return Regeracao(celulas=celulas, mantidas=mantidas)


class LoteInvalido(Exception):
    """O lote não pode ser gravado como veio — a mensagem é a que a tela mostra."""


@dataclasses.dataclass(frozen=True, slots=True)
class ServicoDoLote:
    """Uma linha do cadastro em lote (`catalogo.html` G1): o serviço, o modo
    (*"Cobro · Incluso no banho · Não faço"*) e o preço e o tempo por porte."""

    servico: Servico
    modo: str
    por_porte: dict


CAMPOS_DA_CELULA = ["modo", "preco_centavos", "duracao_minutos", "ajustado_a_mao", "atualizado_em"]
SLUG_DA_ANCORA_DO_INCLUSO = "banho"


def _gravar_lote_especie(fornecedor, especie, cobra_por_pelagem, acrescimos):
    lote, _ = LoteEspecie.objects.update_or_create(
        fornecedor=fornecedor, especie=especie, defaults={"cobra_por_pelagem": cobra_por_pelagem}
    )
    lote.acrescimos.all().delete()
    LotePelagem.objects.bulk_create(
        LotePelagem(lote=lote, pelagem=pelagem, minutos=acrescimo.minutos, centavos=acrescimo.centavos)
        for pelagem, acrescimo in acrescimos.items()
    )


def _gravar_lote_servico(item, especie, linha):
    lote, _ = LoteServico.objects.update_or_create(item_catalogo=item, especie=especie, defaults={"modo": linha.modo})
    lote.portes.all().delete()
    LotePorte.objects.bulk_create(
        LotePorte(lote=lote, porte=porte, preco_centavos=valor.preco_centavos, duracao_minutos=valor.duracao_minutos)
        for porte, valor in linha.por_porte.items()
    )


def _ancorar_no_banho(item):
    """"Incluso no banho" (§5.2): a âncora é o banho do próprio fornecedor, que
    precisa estar à venda — `definir_ancora` recusa o que não está."""
    banho = Servico.objects.get(slug=SLUG_DA_ANCORA_DO_INCLUSO)
    if item.servico_id == banho.pk:
        raise LoteInvalido("O banho não pode ser incluso nele mesmo: escolha Cobro ou Não faço.")
    if item.incluido_em_id == banho.pk:
        return
    try:
        definir_ancora(item, banho)
    except AncoraInvalida:
        raise LoteInvalido(
            f"Para {item.servico.nome.lower()} ser incluso no banho, o banho precisa estar em Cobro."
        ) from None


def salvar_lote(fornecedor, especie, cobra_por_pelagem, acrescimos, linhas, recalcular_ajustadas=False):
    """§5.6 — grava o que o dono digitou e gera a tabela (`catalogo.html` G1 → G2,
    G11). Devolve quantas células ajustadas à mão foram MANTIDAS — o número do
    aviso *"{N} valores ajustados à mão foram mantidos"*; com
    `recalcular_ajustadas` ("Recalcular esses também") é sempre 0.

    Tudo ou nada (`transaction.atomic`): um serviço com erro não deixa os outros
    gravados pela metade. Por serviço:
    - *"Não faço"*: as células que já existem viram `NAO_OFERECE`, com o preço
      preservado (§3.4.6) — nada é apagado; serviço nunca configurado não ganha linha.
    - *"Cobro"* / *"Incluso no banho"*: gera a matriz (`gerar_matriz`) e a mescla com
      a que existe (`regerar_matriz`). A célula que a geração não alcança mais (o
      porte que saiu do lote) vira `NAO_OFERECE`: tirar o porte é deixar de atendê-lo
      (§3.4.7), e o preço fica para quando ele voltar.
    A reserva já marcada não muda: ela congelou preço e duração (§4.7)."""
    linhas = sorted(linhas, key=lambda linha: (linha.servico.ordem, linha.servico.slug))
    modo_do_banho = {linha.servico.slug: linha.modo for linha in linhas}.get(SLUG_DA_ANCORA_DO_INCLUSO)
    if modo_do_banho == PrecoServico.Modo.NAO_OFERECE and any(
        linha.modo == PrecoServico.Modo.INCLUSO for linha in linhas
    ):
        # "Incluso no banho" com o banho em "Não faço" prometeria uma cortesia que
        # nunca acontece (§5.2).
        raise LoteInvalido("Para ter serviço incluso no banho, o banho precisa estar em Cobro.")
    _conferir_minutos_do_lote(acrescimos, linhas)
    mantidas = 0
    with transaction.atomic():
        _gravar_lote_especie(fornecedor, especie, cobra_por_pelagem, acrescimos)
        for linha in linhas:
            mantidas += _salvar_linha(
                fornecedor, especie, cobra_por_pelagem, acrescimos, linha, recalcular_ajustadas
            )
    return mantidas


def _conferir_minutos_do_lote(acrescimos, linhas):
    """G124 (b) — tempo que não cabe na coluna é recusado aqui, antes de gravar, com o
    nome do campo: sem isto o banco responde `DataError` e o dono perde o formulário.
    Vale também para a linha em *"Não faço"*, cujo lote é gravado, e para a SOMA do
    porte com a pelagem, que é o que a célula guarda."""
    for pelagem, acrescimo in acrescimos.items():
        if acrescimo.minutos > MINUTOS_MAXIMO:
            raise LoteInvalido(mensagem_minutos_demais(f"{Pelagem(pelagem).label}, tempo a mais"))
    maior_acrescimo = max((acrescimo.minutos for acrescimo in acrescimos.values()), default=0)
    for linha in linhas:
        for porte, valor in linha.por_porte.items():
            rotulo = f"{linha.servico.nome}, {Porte(porte).label}, tempo"
            if valor.duracao_minutos > MINUTOS_MAXIMO:
                raise LoteInvalido(mensagem_minutos_demais(rotulo))
            if valor.duracao_minutos + maior_acrescimo > MINUTOS_MAXIMO:
                raise LoteInvalido(mensagem_minutos_demais(f"{rotulo} somado ao tempo a mais da pelagem"))


def _salvar_linha(fornecedor, especie, cobra_por_pelagem, acrescimos, linha, recalcular_ajustadas):
    servico = linha.servico
    if linha.modo == PrecoServico.Modo.NAO_OFERECE:
        item = ItemCatalogo.objects.filter(fornecedor=fornecedor, servico=servico).first()
        if item is None:
            return 0
        _gravar_lote_servico(item, especie, linha)
        item.precos.filter(especie=especie).update(modo=PrecoServico.Modo.NAO_OFERECE)
        return 0

    if not linha.por_porte:
        raise LoteInvalido(f"Falta o preço e o tempo de pelo menos um porte em {servico.nome.lower()}.")
    item, _ = ItemCatalogo.objects.get_or_create(fornecedor=fornecedor, servico=servico)
    if not item.ativo:
        item.ativo = True
        item.save(update_fields=["ativo", "atualizado_em"])
    if linha.modo == PrecoServico.Modo.INCLUSO:
        _ancorar_no_banho(item)
    try:
        geradas = gerar_matriz(item, especie, linha.modo, linha.por_porte, acrescimos, cobra_por_pelagem)
    except ValueError as erro:
        raise LoteInvalido(str(erro)) from None
    _gravar_lote_servico(item, especie, linha)

    # FOR UPDATE: um ajuste à mão feito em outra aba durante o "Gerar" espera, e
    # entra na conta de `ajustadas` — nunca é sobrescrito sem aviso (§5.6).
    existentes = list(item.precos.select_for_update().filter(especie=especie))
    ajustadas = {chave_da_celula(celula) for celula in existentes if celula.ajustado_a_mao}
    resultado = regerar_matriz(existentes, geradas, ajustadas, recalcular_ajustadas)
    novas = [celula for celula in resultado.celulas if celula.pk is None]
    atualizadas = [celula for celula in resultado.celulas if celula.pk is not None]
    for celula in atualizadas:
        if recalcular_ajustadas:
            celula.ajustado_a_mao = False
    alcancadas = {chave_da_celula(celula) for celula in geradas}
    fora = [celula for celula in existentes if chave_da_celula(celula) not in alcancadas]
    for celula in fora:
        celula.modo = PrecoServico.Modo.NAO_OFERECE
    PrecoServico.objects.bulk_create(novas)
    PrecoServico.objects.bulk_update(atualizadas + fora, CAMPOS_DA_CELULA)
    return resultado.mantidas


class CelulaNaoEditavel(Exception):
    """O bloqueio da plataforma (§5.7) não é editável — na tela é "—"."""


@transaction.atomic
def ajustar_celula(fornecedor, celula_uuid, preco_centavos, duracao_minutos):
    """A "Tabela completa" (G2): o dono muda o preço e o tempo de UMA célula, e ela
    fica marcada como ajustada à mão — gerar de novo a mantém (§5.6). O escopo é o
    `fornecedor` que a view já resolveu pelo `Membro` (§16.1): célula de outro
    fornecedor não existe para ele (`PrecoServico.DoesNotExist`)."""
    celula = (
        PrecoServico.objects.select_for_update(of=("self",))
        .select_related("item_catalogo__servico")
        .get(uuid=celula_uuid, item_catalogo__fornecedor=fornecedor)
    )
    if not servico_aplicavel(celula.item_catalogo.servico, celula.especie, celula.pelagem):
        raise CelulaNaoEditavel("A plataforma bloqueia este serviço nesta pelagem — não é editável.")
    if preco_centavos <= 0 or duracao_minutos <= 0:
        raise LoteInvalido("Preço e tempo precisam ser maiores que zero.")
    if duracao_minutos > MINUTOS_MAXIMO:
        raise LoteInvalido(mensagem_minutos_demais("Tempo"))
    celula.preco_centavos = preco_centavos
    celula.duracao_minutos = duracao_minutos
    celula.ajustado_a_mao = True
    celula.save(update_fields=["preco_centavos", "duracao_minutos", "ajustado_a_mao", "atualizado_em"])
    return celula


# ─── A leitura das telas do catálogo (`catalogo.html` G1, G2) ───


@dataclasses.dataclass(frozen=True, slots=True)
class LinhaDoLote:
    servico: Servico
    modo: str
    por_porte: dict


@dataclasses.dataclass(frozen=True, slots=True)
class LoteDaTela:
    especie: str
    portes: list
    pelagens: list
    cobra_por_pelagem: bool
    acrescimos: dict
    linhas: list


def lote_da_tela(fornecedor, especie):
    """O que o G1 mostra: o lote como o dono deixou, cada serviço ativo da
    plataforma numa linha. Serviço nunca configurado começa em *"Não faço"* (K1)."""
    lote_especie = LoteEspecie.objects.filter(fornecedor=fornecedor, especie=especie).first()
    acrescimos = {}
    if lote_especie is not None:
        acrescimos = {
            a.pelagem: AcrescimoPelagem(minutos=a.minutos, centavos=a.centavos) for a in lote_especie.acrescimos.all()
        }
    lotes = {
        lote.item_catalogo.servico_id: lote
        for lote in LoteServico.objects.filter(item_catalogo__fornecedor=fornecedor, especie=especie)
        .select_related("item_catalogo")
        .prefetch_related("portes")
    }
    linhas = []
    for servico in Servico.objects.filter(ativo=True):
        lote = lotes.get(servico.pk)
        if lote is None:
            linhas.append(LinhaDoLote(servico, PrecoServico.Modo.NAO_OFERECE, {}))
            continue
        por_porte = {p.porte: PrecoETempo(p.preco_centavos, p.duracao_minutos) for p in lote.portes.all()}
        linhas.append(LinhaDoLote(servico, lote.modo, por_porte))
    return LoteDaTela(
        especie=especie,
        portes=list(PORTES_POR_ESPECIE[especie]),
        pelagens=list(PELAGENS_POR_ESPECIE[especie]),
        cobra_por_pelagem=lote_especie.cobra_por_pelagem if lote_especie else False,
        acrescimos=acrescimos,
        linhas=linhas,
    )


@dataclasses.dataclass(frozen=True, slots=True)
class TabelaDoServico:
    """Uma tabela do G2: `linhas` é uma por pelagem, cada uma com uma entrada por
    porte — a `PrecoServico`, `BLOQUEADA` (o "—" da plataforma) ou `None` (não faz)."""

    servico: Servico
    linhas: list


BLOQUEADA = "bloqueada"


def tabela_completa(fornecedor, especie):
    """O G2: a matriz que a busca e o carrinho usam de verdade, só dos serviços
    que o fornecedor oferece nesta espécie (alguma célula `COBRADO`/`INCLUSO`)."""
    portes = list(PORTES_POR_ESPECIE[especie])
    pelagens = list(PELAGENS_POR_ESPECIE[especie])
    celulas = (
        PrecoServico.objects.filter(item_catalogo__fornecedor=fornecedor, item_catalogo__ativo=True, especie=especie)
        .exclude(modo=PrecoServico.Modo.NAO_OFERECE)
        .select_related("item_catalogo__servico")
    )
    por_servico = {}
    for celula in celulas:
        por_servico.setdefault(celula.item_catalogo.servico, {})[(str(celula.porte), str(celula.pelagem))] = celula
    bloqueios = set(
        AplicabilidadeServico.objects.filter(especie=especie).values_list("servico_id", "pelagem")
    )
    tabelas = []
    for servico in sorted(por_servico, key=lambda s: (s.ordem, s.slug)):
        linhas = []
        for pelagem in pelagens:
            entradas = []
            for porte in portes:
                if (servico.pk, str(pelagem)) in bloqueios:
                    entradas.append(BLOQUEADA)
                else:
                    entradas.append(por_servico[servico].get((str(porte), str(pelagem))))
            linhas.append((pelagem, entradas))
        tabelas.append(TabelaDoServico(servico, linhas))
    return tabelas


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
