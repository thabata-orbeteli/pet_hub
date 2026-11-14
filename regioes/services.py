import re
import uuid

from .models import Regiao, RegiaoFaixaCep

_NAO_DIGITO = re.compile(r"\D")


def normalizar_cep(cep):
    """Só dígitos, sem hífen nem espaço — formato de armazenamento em toda a
    base (§3.8.1). Todo lugar que grava CEP normaliza por aqui, antes de
    persistir — senão o valor digitado por um usuário real (sempre com
    hífen) estoura o `CharField(max_length=8)`."""
    return _NAO_DIGITO.sub("", cep)


_OITO_DIGITOS = re.compile(r"[0-9]{8}")


def cep_valido(cep):
    """`cep` já normalizado: oito dígitos ASCII. O regex de `normalizar_cep` deixa
    passar dígito de outros alfabetos, e o CEP da busca sem cadastro vai numa URL
    do ViaCEP — por isso a conferência é por `[0-9]`."""
    return bool(_OITO_DIGITOS.fullmatch(cep))


def cidades_atendidas():
    """As cidades curadas e ativas — os botões da busca sem cadastro (§3.8.7).
    `BAIRRO` não entra: na onda 1 tudo é por cidade (§3.8.2)."""
    return Regiao.objects.filter(tipo=Regiao.Tipo.CIDADE, ativa=True).order_by("nome", "id")


def cidade_da_busca(regiao):
    """A `CIDADE` ativa em que uma região entra na busca: ela mesma, ou o pai se
    for um bairro (§3.8.8: a busca é por cidade na onda 1). `None` quando não há
    região, o bairro não tem pai, ou a cidade está desativada — a plataforma não
    sabe, então não promete (§3.8.2).

    É a ÚNICA regra de "bairro sobe para o pai" da busca: endereço, sessão e CEP
    passam por aqui, para a mesma região não dar respostas diferentes por caminho."""
    if regiao is not None and regiao.tipo == Regiao.Tipo.BAIRRO:
        regiao = regiao.pai
    if regiao is None or regiao.tipo != Regiao.Tipo.CIDADE or not regiao.ativa:
        return None
    return regiao


def cidade_ativa_por_uuid(valor):
    """A cidade curada e ativa de um botão. O identificador público é o `uuid`
    (§4.2) — a PK é interna e sequencial, e não vai a uma URL ou formulário
    de anônimo. Valor que não é uuid, ou de região que não é cidade ativa, é
    `None`: "sem escolha", nunca erro."""
    try:
        codigo = uuid.UUID(str(valor))
    except ValueError:
        return None
    return Regiao.objects.filter(uuid=codigo, tipo=Regiao.Tipo.CIDADE, ativa=True).first()


def resolver_cidade_por_cep(cep):
    """A `CIDADE` da busca para um CEP, ou `None` se a nossa faixa não o cobre."""
    return cidade_da_busca(resolver_regiao_por_cep(cep))


def resolver_regiao_por_cep(cep):
    """§3.8.1 — o CEP entra como chave de busca, nunca como régua de região.

    Devolve a `Regiao` cuja faixa contém o CEP, ou `None` se não houver
    cobertura curada: "a plataforma não sabe, então não promete" (§3.8.2).
    """
    numero = int(normalizar_cep(cep))
    faixa = (
        RegiaoFaixaCep.objects
        .filter(cep_inicio__lte=numero, cep_fim__gte=numero, regiao__ativa=True)
        .select_related("regiao")
        .first()
    )
    return faixa.regiao if faixa else None
