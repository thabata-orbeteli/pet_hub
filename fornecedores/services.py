from pets.models import CondicaoPet
from regioes.bairros import resolver_regiao_do_endereco
from regioes.models import Regiao
from regioes.services import normalizar_cep, regiao_esta_em

from .models import AtendimentoRegiao, Fornecedor, PoliticaCondicao, Van, Veiculo


class TipoFornecedorInvalido(Exception):
    """§3.9.2 — Van/Veiculo e a cobertura declarada precisam bater com o tipo
    do fornecedor. Regra entre tabelas: não cabe em `CheckConstraint` (§4.19),
    então é bloqueio de serviço."""


def derivar_regiao_do_endereco(fornecedor):
    """Normaliza `endereco_cep` e deriva `endereco_regiao` dele, com o mesmo
    mecanismo do endereço do cliente (§3.8.1: cidade pela faixa, bairro pelo
    ViaCEP). Devolve a região encontrada, ou `None` se o CEP não cair em
    nenhuma região curada.

    **Só resolve de novo quando o CEP mudou** (ou a região está vazia). O Admin
    chama esta função em todo save: sem isso, editar o nome da loja com o ViaCEP
    fora do ar rebaixaria em silêncio o bairro já gravado para a cidade, e cada
    save somaria +1 na fila de curadoria (`BairroNaoReconhecido`). Bairro curado
    depois do cadastro só é pego quando o CEP muda — a região é classificada no
    cadastro (§4.7)."""
    cep = normalizar_cep(fornecedor.endereco_cep)
    fornecedor.endereco_cep = cep
    if fornecedor.pk is not None and fornecedor.endereco_regiao_id is not None:
        cep_gravado = Fornecedor.objects.filter(pk=fornecedor.pk).values_list("endereco_cep", flat=True).first()
        if cep_gravado == cep:
            return fornecedor.endereco_regiao
    fornecedor.endereco_regiao = resolver_regiao_do_endereco(cep)
    return fornecedor.endereco_regiao


class AreaDeTaxiDogInvalida(Exception):
    """§3.8.3 — o fixo declara os BAIRROS onde faz taxi dog, nunca a cidade."""


def validar_van(fornecedor):
    if fornecedor.tipo != Fornecedor.Tipo.MOVEL:
        raise TipoFornecedorInvalido("Van só existe em fornecedor móvel (§3.9.2).")
    if fornecedor.veiculos.exists():
        raise TipoFornecedorInvalido(
            "Fornecedor já tem Veiculo cadastrado — van e veículo nunca coexistem (§3.9.2)."
        )


def validar_veiculo(fornecedor):
    if fornecedor.tipo != Fornecedor.Tipo.FIXO:
        raise TipoFornecedorInvalido("Veiculo de taxi dog só existe em fornecedor fixo (§3.9.2).")
    if fornecedor.vans.exists():
        raise TipoFornecedorInvalido(
            "Fornecedor já tem Van cadastrada — van e veículo nunca coexistem (§3.9.2)."
        )


def validar_area_de_taxi_dog(regiao, tipo):
    if tipo == AtendimentoRegiao.Tipo.TAXI_DOG and regiao.tipo != Regiao.Tipo.BAIRRO:
        raise AreaDeTaxiDogInvalida("Taxi dog se declara por bairro, não pela cidade inteira (§3.8.3).")


def validar_atendimento_regiao(fornecedor, regiao, tipo):
    if tipo == AtendimentoRegiao.Tipo.TAXI_DOG and fornecedor.tipo != Fornecedor.Tipo.FIXO:
        raise TipoFornecedorInvalido("Taxi dog só existe em fornecedor fixo (§3.9.2).")
    if tipo == AtendimentoRegiao.Tipo.ATENDIMENTO_MOVEL and fornecedor.tipo != Fornecedor.Tipo.MOVEL:
        raise TipoFornecedorInvalido("Atendimento móvel só existe em fornecedor móvel (§3.9.2).")
    validar_area_de_taxi_dog(regiao, tipo)


def criar_van(fornecedor, apelido, placa):
    validar_van(fornecedor)
    return Van.objects.create(fornecedor=fornecedor, apelido=apelido, placa=placa)


def criar_veiculo(fornecedor, apelido, placa, capacidade_pets):
    validar_veiculo(fornecedor)
    return Veiculo.objects.create(
        fornecedor=fornecedor, apelido=apelido, placa=placa, capacidade_pets=capacidade_pets
    )


def criar_atendimento_regiao(fornecedor, regiao, tipo):
    validar_atendimento_regiao(fornecedor, regiao, tipo)
    return AtendimentoRegiao.objects.create(fornecedor=fornecedor, regiao=regiao, tipo=tipo)


# ─── O taxi dog (T-011) — a regra única de busca, carrinho e reserva ───
#
# **Oferecer é a declaração MAIS a área.** A declaração é o `taxi_dog_modo` do
# `Fornecedor` (§4.9); a área, os bairros ATIVOS da `AtendimentoRegiao` TAXI_DOG
# (`modelagem-dados.md` §3.6.10, §3.8.3). Quem declara e não tem bairro ativo não
# oferece; quem tem área e declara "não oferece" também não (G99). A busca, o
# carrinho e `criar_reserva` passam por aqui — a listagem não pode prometer o que
# o checkout recusa (§4.18).

MODOS_QUE_OFERECEM = (Fornecedor.TaxiDogModo.COM_TAXA, Fornecedor.TaxiDogModo.INCLUSO)


def declara_taxi_dog(fornecedor):
    """Só a declaração. O CHECK `fornecedor_taxi_dog_so_no_fixo_com_deslocamento`
    já garante Pet Shop; o `tipo` aqui é para a instância ainda não gravada."""
    return fornecedor.tipo == Fornecedor.Tipo.FIXO and fornecedor.taxi_dog_modo in MODOS_QUE_OFERECEM


def valor_do_taxi_dog(fornecedor):
    """O valor que a reserva congela, por reserva e não por pet (§3.5.4): o preço
    declarado com taxa, 0 no incluso (§3.6.2). Lido da instância recebida, como a
    composição lê o `Pet` (§3.4.9). Quem não declara não tem valor: chamar é bug."""
    if fornecedor.taxi_dog_modo == Fornecedor.TaxiDogModo.COM_TAXA:
        return fornecedor.taxi_dog_preco_centavos
    if fornecedor.taxi_dog_modo == Fornecedor.TaxiDogModo.INCLUSO:
        return 0
    raise ValueError(f"Fornecedor {fornecedor.pk} não oferece taxi dog — não há valor a congelar.")


def areas_de_taxi_dog(fornecedores):
    """`{id do fornecedor: frozenset(ids dos bairros ATIVOS da área)}`, numa
    consulta só. Só quem DECLARA entra, e só quem tem bairro ativo aparece: estar
    no dicionário é oferecer. Linha antiga na cidade não conta (§3.8.3)."""
    ids = [f.pk for f in fornecedores if declara_taxi_dog(f)]
    if not ids:
        return {}
    areas = {}
    linhas = AtendimentoRegiao.objects.filter(
        fornecedor__in=ids,
        tipo=AtendimentoRegiao.Tipo.TAXI_DOG,
        regiao__tipo=Regiao.Tipo.BAIRRO,
        regiao__ativa=True,
    ).values_list("fornecedor_id", "regiao_id")
    for fornecedor_id, regiao_id in linhas:
        areas.setdefault(fornecedor_id, set()).add(regiao_id)
    return {fornecedor_id: frozenset(bairros) for fornecedor_id, bairros in areas.items()}


def area_de_taxi_dog(fornecedor):
    """A área de um fornecedor só; vazia é não oferecer."""
    return areas_de_taxi_dog([fornecedor]).get(fornecedor.pk, frozenset())


def taxi_dog_cobre(area, regiao):
    """Se o endereço na `regiao` está na `area` — a regra única da G47
    (`regiao_esta_em`). Região nula (CEP fora das curadas) e a cidade (*"Meu bairro
    não está na lista"*) nunca: a área só tem bairro. Bairro inativo não está na
    área, então também não."""
    return regiao is not None and any(regiao_esta_em(regiao, bairro_id) for bairro_id in area)


# ─── A área do Pet Móvel (T-082) — a regra única de busca, horário e reserva ───
#
# Por cidade, *"a cidade inteira"* (linha `ATENDIMENTO_MOVEL` na `CIDADE`) ou *"só
# alguns bairros"* (uma linha por `BAIRRO`); o mesmo fornecedor pode misturar
# (`modelagem-dados.md` §3.8.3). Cobertura = `regiao_esta_em(região do endereço,
# área)`, a regra da T-010. Só região ATIVA conta — o bairro inativo sai da área. A
# vaga (`ParadaMovel`) continua por cidade: área não é agenda (§3.5.5.8).


def areas_do_movel(fornecedores):
    """`{id do fornecedor: frozenset(ids das regiões ATIVAS da área)}`, numa consulta
    só. A área mistura cidades (a cidade inteira) e bairros (só alguns). Quem não
    é móvel não entra; móvel sem região ativa declarada fica de fora do dicionário."""
    ids = [f.pk for f in fornecedores if f.tipo == Fornecedor.Tipo.MOVEL]
    if not ids:
        return {}
    areas = {}
    linhas = AtendimentoRegiao.objects.filter(
        fornecedor__in=ids,
        tipo=AtendimentoRegiao.Tipo.ATENDIMENTO_MOVEL,
        regiao__ativa=True,
    ).values_list("fornecedor_id", "regiao_id")
    for fornecedor_id, regiao_id in linhas:
        areas.setdefault(fornecedor_id, set()).add(regiao_id)
    return {fornecedor_id: frozenset(regioes) for fornecedor_id, regioes in areas.items()}


def area_do_movel(fornecedor):
    """A área de um móvel só; vazia é não atender lugar nenhum."""
    return areas_do_movel([fornecedor]).get(fornecedor.pk, frozenset())


def movel_cobre(area, regiao):
    """Se o endereço na `regiao` está na `area` do móvel — `regiao_esta_em` (G47).
    Cidade na área cobre a cidade e todo bairro dela; bairro na área cobre só ele.
    Por isso o endereço só com a cidade (*"Meu bairro não está na lista"*) só é
    atendido por quem declarou a cidade inteira. Região nula (CEP fora das
    curadas) nunca."""
    return regiao is not None and any(regiao_esta_em(regiao, alvo_id) for alvo_id in area)


def area_toca_a_cidade(area, cidade):
    """Se a `area` (do Pet Móvel ou do taxi dog: ids de regiões) atende ALGO na
    `cidade` — ela inteira ou um bairro dela (T-062). É o corte por cidade do
    endereço do tutor: CEP de cidade em que o fornecedor não atende nada é recusado
    no carrinho (`docs/mocks/carrinho.html` 15), e o *"Fora da área."* nomeia a
    cidade, o nível em que ele não atende (`docs/arch/telas.md` §17.11.2)."""
    return cidade.pk in area or Regiao.objects.filter(pk__in=area, pai=cidade).exists()


def criar_politicas_condicao_padrao(fornecedor):
    """§3.3.1, §4.9 — chamado por `Fornecedor.save()` na criação. Ausência de
    linha é ambígua; as três nascem com `atende=False`, o dono revisa depois."""
    PoliticaCondicao.objects.bulk_create(
        PoliticaCondicao(fornecedor=fornecedor, condicao=condicao)
        for condicao in CondicaoPet.objects.all()
    )
