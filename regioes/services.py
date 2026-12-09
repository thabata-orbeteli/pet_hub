import dataclasses
import re
import uuid

from django.db.models import Count, Q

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


def regiao_esta_em(regiao, alvo_id):
    """G47 — a regra única "a região é ela ou um bairro filho dela", em Python.
    A forma `Q` é `q_regiao_esta_em`: as duas passam pela mesma tabela de casos
    (`tests/test_regiao_esta_em.py`). Região nula (CEP fora das regiões curadas)
    não está em lugar nenhum: a plataforma não sabe onde é, então não promete
    (§3.8.2). `ativa` não entra: é de quem chama.

    `alvo_id` nulo é erro de programação: `None in (pk, pai_id)` seria verdade
    para toda cidade, cujo `pai_id` é nulo."""
    if alvo_id is None:
        raise ValueError("regiao_esta_em precisa de uma região-alvo.")
    return regiao is not None and alvo_id in (regiao.pk, regiao.pai_id)


def q_regiao_esta_em(campo, alvo):
    """G47 — a mesma regra de `regiao_esta_em`, como `Q` sobre o campo FK de
    região `campo`: ele aponta para `alvo` ou para um bairro filho dele. `alvo`
    nulo é erro de programação: viraria `IS NULL` — "toda cidade está dentro"."""
    if alvo is None:
        raise ValueError("q_regiao_esta_em precisa de uma região-alvo.")
    return Q(**{campo: alvo}) | Q(**{f"{campo}__pai": alvo})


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


# ─── G79 (T-083): bairro em uso nunca é desativado ───


@dataclasses.dataclass(frozen=True, slots=True)
class UsoDoBairro:
    """Uma fonte que aponta para o bairro e quantas linhas dela apontam."""

    fonte: str
    quantidade: int

    def __str__(self):
        return f"{self.fonte} ({self.quantidade})"


class BairroEmUso(Exception):
    """G79 — desativar um bairro em uso tiraria da busca o que aponta para ele
    (o Pet Shop gravado ali some, a área do taxi dog e a do Pet Móvel deixam de
    cobrir, G78). A correção de nome errado, duplicado ou aposentado é o apelido."""

    def __init__(self, bairro, usos):
        self.bairro = bairro
        self.usos = tuple(usos)
        super().__init__(
            f"{bairro} está em uso e não pode ser desativado: "
            f"{', '.join(str(uso) for uso in self.usos)}. "
            "Nome errado, duplicado ou aposentado se corrige por apelido."
        )


ENDERECO_DE_TUTOR = "endereço de tutor"
ENDERECO_DE_FORNECEDOR = "endereço de fornecedor"
AREA_DE_TAXI_DOG = "área de taxi dog"
AREA_DE_PET_MOVEL = "área de Pet Móvel"


def bairro_em_uso(bairro):
    """G79 — a regra única de "bairro em uso" (`docs/arch/modelagem-dados.md`
    §3.8.2): as fontes que apontam **direto** para ele — endereço de tutor,
    endereço de fornecedor, área de taxi dog, área de Pet Móvel —, na ordem
    fixa, só as que têm alguma linha. Vazio = livre.

    Toda linha conta, de qualquer fornecedor ou tutor, ativo ou não: a regra é
    "aponta para ele", e quem decide o resto é a curadoria (G73), que reusa esta
    função. Linha que aponta para a cidade-pai **não** conta — ela não muda
    quando o bairro sai.

    Pelas relações reversas de `Regiao`, sem importar `contas` nem
    `fornecedores`: `regioes` é a camada de baixo, e eles a importam."""
    Tipo = bairro.atendimentos.model.Tipo
    por_tipo = dict(
        bairro.atendimentos.order_by().values_list("tipo").annotate(quantidade=Count("pk"))
    )
    contagens = (
        (ENDERECO_DE_TUTOR, bairro.enderecos.count()),
        (ENDERECO_DE_FORNECEDOR, bairro.fornecedores.count()),
        (AREA_DE_TAXI_DOG, por_tipo.get(Tipo.TAXI_DOG, 0)),
        (AREA_DE_PET_MOVEL, por_tipo.get(Tipo.ATENDIMENTO_MOVEL, 0)),
    )
    return tuple(UsoDoBairro(fonte, quantidade) for fonte, quantidade in contagens if quantidade)


def conferir_desativacao_regiao(regiao):
    """Sem salvar: recusa com `BairroEmUso` se a região, como está no banco, é um
    bairro **ativo** em uso (G79). Cidade e região já inativa não têm o que
    conferir aqui — reativar nunca é barrado.

    ⚠️ **Sem lock, de propósito (G109).** As FKs do Django no Postgres são
    `DEFERRABLE INITIALLY DEFERRED`: quem grava um endereço ou uma área só toca a
    linha da região no commit, então um FOR UPDATE aqui não faria ninguém esperar.
    Fechar a corrida é dos caminhos que gravam, não deste."""
    atual = Regiao.objects.get(pk=regiao.pk)
    if atual.tipo != Regiao.Tipo.BAIRRO or not atual.ativa:
        return
    usos = bairro_em_uso(atual)
    if usos:
        raise BairroEmUso(atual, usos)


def desativar_regiao(regiao):
    """Salva a instância recebida com `ativa=False` (o Admin já pôs nela os
    outros campos editados), depois de `conferir_desativacao_regiao`.
    Idempotente."""
    conferir_desativacao_regiao(regiao)
    regiao.ativa = False
    regiao.save()
    return regiao
