from pets.models import CondicaoPet
from regioes.services import normalizar_cep, resolver_regiao_por_cep

from .models import AtendimentoRegiao, Fornecedor, PoliticaCondicao, Van, Veiculo


class TipoFornecedorInvalido(Exception):
    """§3.9.2 — Van/Veiculo e a cobertura declarada precisam bater com o tipo
    do fornecedor. Regra entre tabelas: não cabe em `CheckConstraint` (§4.19),
    então é bloqueio de serviço."""


def derivar_regiao_do_endereco(fornecedor):
    """Normaliza `endereco_cep` e deriva `endereco_regiao` dele, com o mesmo
    mecanismo do endereço do cliente (§3.8.1). Devolve a região encontrada,
    ou `None` se o CEP não cair em nenhuma região curada."""
    fornecedor.endereco_cep = normalizar_cep(fornecedor.endereco_cep)
    fornecedor.endereco_regiao = resolver_regiao_por_cep(fornecedor.endereco_cep)
    return fornecedor.endereco_regiao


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


def validar_atendimento_regiao(fornecedor, tipo):
    if tipo == AtendimentoRegiao.Tipo.TAXI_DOG and fornecedor.tipo != Fornecedor.Tipo.FIXO:
        raise TipoFornecedorInvalido("Taxi dog só existe em fornecedor fixo (§3.9.2).")
    if tipo == AtendimentoRegiao.Tipo.ATENDIMENTO_MOVEL and fornecedor.tipo != Fornecedor.Tipo.MOVEL:
        raise TipoFornecedorInvalido("Atendimento móvel só existe em fornecedor móvel (§3.9.2).")


def criar_van(fornecedor, apelido, placa):
    validar_van(fornecedor)
    return Van.objects.create(fornecedor=fornecedor, apelido=apelido, placa=placa)


def criar_veiculo(fornecedor, apelido, placa, capacidade_pets):
    validar_veiculo(fornecedor)
    return Veiculo.objects.create(
        fornecedor=fornecedor, apelido=apelido, placa=placa, capacidade_pets=capacidade_pets
    )


def criar_atendimento_regiao(fornecedor, regiao, tipo):
    validar_atendimento_regiao(fornecedor, tipo)
    return AtendimentoRegiao.objects.create(fornecedor=fornecedor, regiao=regiao, tipo=tipo)


def criar_politicas_condicao_padrao(fornecedor):
    """§3.3.1, §4.9 — chamado por `Fornecedor.save()` na criação. Ausência de
    linha é ambígua; as três nascem com `atende=False`, o dono revisa depois."""
    PoliticaCondicao.objects.bulk_create(
        PoliticaCondicao(fornecedor=fornecedor, condicao=condicao)
        for condicao in CondicaoPet.objects.all()
    )
