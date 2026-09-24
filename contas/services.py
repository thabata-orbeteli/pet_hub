from regioes.services import normalizar_cep, resolver_regiao_por_cep

from .models import Endereco, Membro

# §3.8.4 — o Admin usa a mesma, no `required` do campo.
MENSAGEM_NUMERO_OBRIGATORIO = "Informe o número do endereço. Se não tiver, use S/N."


class NumeroObrigatorio(Exception):
    """§3.8.4 — endereço sem número é `S/N`, nunca vazio: a van precisa achar
    a casa, e o snapshot da reserva recusa `''` no banco. Aqui a recusa chega
    antes, com mensagem que orienta."""


def validar_numero(numero):
    """Vazio ou só espaços é recusado; `S/N` passa (§3.8.4). Pública para o
    serviço de edição, quando existir, passar pela mesma regra."""
    if not numero or not numero.strip():
        raise NumeroObrigatorio(MENSAGEM_NUMERO_OBRIGATORIO)


def criar_endereco(cliente, cep, logradouro, numero, complemento="", bairro_texto="", apelido="", padrao=False):
    """Deriva `regiao` do CEP (§3.8.1) — mesmo mecanismo do endereço inline
    do Fornecedor. `regiao=None` quando o CEP não cai em nenhuma região
    curada; o cadastro não falha por isso (§3.8.2)."""
    validar_numero(numero)
    cep = normalizar_cep(cep)
    return Endereco.objects.create(
        cliente=cliente,
        cep=cep,
        logradouro=logradouro,
        numero=numero,
        complemento=complemento,
        bairro_texto=bairro_texto,
        regiao=resolver_regiao_por_cep(cep),
        apelido=apelido,
        padrao=padrao,
    )


# §16.2 — o OPERADOR não vê dado financeiro. Nasce pequeno (só a subconta do
# gateway existe hoje) e cresce junto com o modelo.
CAMPOS_FINANCEIROS_EMPRESA = ("subconta_gateway_id",)


def dados_da_empresa_para(membro):
    """Devolve os dados da empresa do `membro`, sem os campos financeiros
    quando o papel é OPERADOR (§16.2)."""
    empresa = membro.empresa
    dados = {"razao_social": empresa.razao_social, "cnpj": empresa.cnpj}
    if membro.papel == Membro.Papel.DONO:
        for campo in CAMPOS_FINANCEIROS_EMPRESA:
            dados[campo] = getattr(empresa, campo)
    return dados
