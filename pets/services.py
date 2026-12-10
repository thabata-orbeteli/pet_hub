from django.db import models

from nucleo.tempo import hoje_parede

from .models import CondicaoPet, FaixaPesoPorte, IdadeIdosoPorPorte, Pet, Sexo


class FaixaPesoPorteNaoEncontrada(Exception):
    """§4.23 — falha silenciosa é pior que falha barulhenta. Nenhuma
    combinação (especie, peso) devia ficar sem faixa vigente; se ficar, é erro
    de seed, não um `None` escondido."""


class RegraIdadeIdosoNaoEncontrada(Exception):
    """Mesmo princípio do erro acima, para a derivação de IDOSO."""


class PelagemObrigatoria(Exception):
    """A raça não sugere pelagem (SRD, Outro) — quem cria o pet precisa
    declarar explicitamente, em vez de estourar `IntegrityError` no banco."""


def faixa_vigente(especie, peso_kg):
    """A faixa vigente de (especie, peso_kg), ou `None` se nenhuma cobre o peso.
    Intervalo meio-aberto: `peso_min_kg` inclusivo, `peso_max_kg` exclusivo."""
    return (
        FaixaPesoPorte.objects.filter(
            especie=especie,
            vigencia_fim__isnull=True,
            peso_min_kg__lte=peso_kg,
        )
        .filter(models.Q(peso_max_kg__isnull=True) | models.Q(peso_max_kg__gt=peso_kg))
        .first()
    )


def derivar_porte(especie, peso_kg):
    """(especie, peso_kg) → porte, pela faixa vigente (§3.3, §3.3.2).

    Intervalo meio-aberto: `peso_min_kg` inclusivo, `peso_max_kg` exclusivo,
    nulo = sem teto. Vale nas cinco faixas, sem exceção — 9,99 é PEQUENO,
    10,00 é MEDIO.
    """
    faixa = faixa_vigente(especie, peso_kg)
    if faixa is None:
        raise FaixaPesoPorteNaoEncontrada(f"Nenhuma faixa vigente para {especie} · {peso_kg}kg.")
    return faixa.porte


def _idade_em_anos(data_nascimento, hoje):
    anos = hoje.year - data_nascimento.year
    if (hoje.month, hoje.day) < (data_nascimento.month, data_nascimento.day):
        anos -= 1
    return anos


def pet_e_idoso(pet, data=None):
    """Deriva de (porte, data_nascimento) NA LEITURA — nunca armazenado. O pet
    faz aniversário sem ninguém tocar no banco; armazenar viraria errado em
    silêncio no dia seguinte ao aniversário (§4.23).

    `data` é a data contra a qual a idade é medida — `hoje_parede()` por
    padrão, mas a composição do carrinho (§3.4.3) passa a DATA DO
    ATENDIMENTO (R4): um pet pode completar a idade de IDOSO entre hoje e o
    dia agendado, e é essa data que decide, não hoje."""
    regra = IdadeIdosoPorPorte.objects.filter(especie=pet.especie, porte=pet.porte, vigencia_fim__isnull=True).first()
    if regra is None:
        raise RegraIdadeIdosoNaoEncontrada(f"Nenhuma regra de IDOSO vigente para {pet.especie} · {pet.porte}.")
    idade = _idade_em_anos(pet.data_nascimento, data or hoje_parede())
    return idade >= regra.idade_anos


def condicoes_do_pet(pet, data):
    """§3.3.1 — os slugs de `CondicaoPet` que se aplicam a este pet nesta
    `data`: as duas flags do perfil, mais `IDOSO`, derivado na mesma data
    (R4). Não sabe nada de fornecedor — quem decide se ele ATENDE é
    `catalogo.services.compor_atendimento` (§4.9)."""
    slugs = []
    if pet.agressivo:
        slugs.append(CondicaoPet.Slug.AGRESSIVO)
    if pet_e_idoso(pet, data):
        slugs.append(CondicaoPet.Slug.IDOSO)
    if pet.necessidades_especiais:
        slugs.append(CondicaoPet.Slug.NECESSIDADES_ESPECIAIS)
    return slugs


def preposicao_de(pet):
    """`"do"` (macho) · `"da"` (fêmea) · `"de"` (não informado) — o "de" com o artigo
    do pet, para o texto falar "o banho do Thor" / "da Lulu" / "de Mel"
    (`marca-identidade.md` §5.2.1, G54). Qualquer valor que não seja macho ou fêmea
    cai em `"de"`: sem artigo, nunca um palpite — e nunca um 500 no meio da
    tela (A12). A porta que grava (`criar_pet`) é quem recusa o valor impossível."""
    if pet.sexo == Sexo.MACHO:
        return "do"
    if pet.sexo == Sexo.FEMEA:
        return "da"
    return "de"


class SexoInvalido(Exception):
    """A12 — sexo fora de `Sexo` é recusado na porta do serviço: o campo não tem
    CHECK (§4.9), e um valor impossível viraria artigo errado na tela em silêncio
    (§4.23). Vazio e `None` são o "não informado" e passam."""


def _conferir(raca, pelagem, sexo):
    """As portas que gravam o pet (`criar_pet`, `atualizar_pet`) recusam o sexo fora
    das opções (A12) e devolvem a pelagem: a informada, ou a sugerida pela raça."""
    if sexo not in (None, "", *Sexo.values):
        raise SexoInvalido(f"Sexo '{sexo}' não é uma das opções.")
    pelagem = pelagem or raca.pelagem_sugerida
    if pelagem is None:
        raise PelagemObrigatoria(f"A raça '{raca.nome}' não sugere pelagem — informe explicitamente.")
    return pelagem


def criar_pet(cliente, nome, especie, raca, peso_kg, data_nascimento, pelagem=None, **campos_opcionais):
    """Pelagem: usa a sugerida pela raça se o chamador não informar uma. Se a
    raça também não sugere (SRD, Outro), é obrigatório informar — nunca se
    adivinha o eixo que decide quais serviços existem (§3.3)."""
    pelagem = _conferir(raca, pelagem, campos_opcionais.get("sexo"))

    pet = Pet(
        cliente=cliente,
        nome=nome,
        especie=especie,
        raca=raca,
        peso_kg=peso_kg,
        data_nascimento=data_nascimento,
        pelagem=pelagem,
        **campos_opcionais,
    )
    pet.save()
    return pet


# O que o tutor edita além dos obrigatórios — o perfil do `FormularioPet`. `cliente`
# fica de fora: o dono do pet nunca muda por uma edição (§16.1).
_CAMPOS_OPCIONAIS = frozenset(
    {"sexo", "castrado", "acostumado_banho", "agressivo", "necessidades_especiais", "problema_saude", "observacoes_permanentes"}
)


def atualizar_pet(pet, nome, especie, raca, peso_kg, data_nascimento, pelagem=None, **campos_opcionais):
    """*"Editar pet"* (T-086): as mesmas guardas do `criar_pet`, sobre o pet que já
    existe. O dono (`cliente`) não muda por aqui. O porte se recalcula no `save()`; as
    reservas não mudam, porque guardam o snapshot do atendimento (§3.6.2, §4.7)."""
    fora = set(campos_opcionais) - _CAMPOS_OPCIONAIS
    if fora:
        raise TypeError(f"atualizar_pet não muda {sorted(fora)}.")
    pelagem = _conferir(raca, pelagem, campos_opcionais.get("sexo"))
    pet.nome, pet.especie, pet.raca = nome, especie, raca
    pet.peso_kg, pet.data_nascimento, pet.pelagem = peso_kg, data_nascimento, pelagem
    for campo, valor in campos_opcionais.items():
        setattr(pet, campo, valor)
    pet.save()
    return pet


def pets_do_cliente(cliente):
    """Isolamento do lado do cliente (§16.1 é sobre o eixo empresa/fornecedor;
    aqui o dono é o próprio cliente, e o filtro é direto — sem manager
    dedicado, não há ambiguidade de "todas as unidades" a resolver)."""
    return Pet.objects.filter(cliente=cliente)


def recalcular_portes():
    """G8 — quando a faixa de peso é recalibrada, todo pet precisa ser
    reclassificado em lote. `Pet.save()` já recalcula o porte sozinho."""
    for pet in Pet.objects.all().iterator():
        pet.save()
