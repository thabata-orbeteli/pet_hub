from pets.models import CondicaoPet
from regioes.bairros import resolver_regiao_do_endereco
from regioes.models import Regiao
from regioes.services import normalizar_cep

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


def criar_politicas_condicao_padrao(fornecedor):
    """§3.3.1, §4.9 — chamado por `Fornecedor.save()` na criação. Ausência de
    linha é ambígua; as três nascem com `atende=False`, o dono revisa depois."""
    PoliticaCondicao.objects.bulk_create(
        PoliticaCondicao(fornecedor=fornecedor, condicao=condicao)
        for condicao in CondicaoPet.objects.all()
    )
