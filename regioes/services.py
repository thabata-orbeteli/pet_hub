import re

from .models import RegiaoFaixaCep

_NAO_DIGITO = re.compile(r"\D")


def normalizar_cep(cep):
    """Só dígitos, sem hífen nem espaço — formato de armazenamento em toda a
    base (§3.8.1). Todo lugar que grava CEP normaliza por aqui, antes de
    persistir — senão o valor digitado por um usuário real (sempre com
    hífen) estoura o `CharField(max_length=8)`."""
    return _NAO_DIGITO.sub("", cep)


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
