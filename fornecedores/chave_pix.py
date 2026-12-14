"""A chave Pix da empresa (`docs/arch/telas.md` §17.11.19 B12 — T-070, T-071).

**Tipos aceitos: CNPJ, e-mail, celular e aleatória. Chave no formato de CPF é
recusada**: o titular da chave é o CNPJ (`docs/arch/modelagem-dados.md` §3.9.1), e
uma chave de pessoa física é exatamente o que a dona recusaria na análise.

A `Empresa.chave_pix` guarda só a chave, no formato do DICT (o diretório do Pix):
CNPJ em 14 dígitos, e-mail em minúsculas, celular em `+55DDDNNNNNNNNN` e aleatória
no formato de UUID. Os quatro formatos não se confundem, por isso o tipo se lê da
própria chave (`tipo_da_chave`) e não precisa de coluna.

A regra mora aqui, e não no formulário, para o cadastro (T-070) e a troca de chave
(T-071) terem uma versão só dela.
"""

import enum
import re
import uuid

from django.core.exceptions import ValidationError
from django.core.validators import validate_email

from .validadores import cnpj_valido, so_digitos


class TipoDeChave(enum.StrEnum):
    CNPJ = "CNPJ"
    EMAIL = "EMAIL"
    CELULAR = "CELULAR"
    ALEATORIA = "ALEATORIA"

    @property
    def rotulo(self):
        return ROTULOS[self]


ROTULOS = {
    TipoDeChave.CNPJ: "CNPJ",
    TipoDeChave.EMAIL: "E-mail",
    TipoDeChave.CELULAR: "Celular",
    TipoDeChave.ALEATORIA: "Aleatória",
}

# `cadastro-fornecedor.html` 14 — o texto diz quais tipos servem.
MENSAGEM_CHAVE_DE_CPF = "Use uma chave da conta da empresa (CNPJ, e-mail, celular ou aleatória)."
MENSAGENS_DE_FORMATO = {
    TipoDeChave.CNPJ: "CNPJ inválido. Confira os 14 números.",
    TipoDeChave.EMAIL: "Confira o e-mail digitado.",
    TipoDeChave.CELULAR: "Confira o celular: DDD e o número, com o 9 na frente.",
    TipoDeChave.ALEATORIA: "A chave aleatória tem 32 letras e números, separados por hífens.",
}
MENSAGEM_TIPO_OBRIGATORIO = "Escolha o tipo de chave."
MENSAGEM_CHAVE_OBRIGATORIA = "Informe a chave Pix."

_CPF_COM_PONTUACAO = re.compile(r"^\s*\d{3}\.\d{3}\.\d{3}-\d{2}\s*$")
_PONTUACAO_DO_CELULAR = re.compile(r"[\s().+-]")


class ChaveRecusada(ValueError):
    """`str(erro)` é a mensagem da tela."""


def cpf_valido(digitos):
    """Módulo 11 nos dois dígitos verificadores do CPF. Sequência repetida
    (`11111111111`) passa na conta, mas não é CPF."""
    if len(digitos) != 11 or not digitos.isdigit() or len(set(digitos)) == 1:
        return False
    for tamanho in (9, 10):
        soma = sum(int(n) * peso for n, peso in zip(digitos[:tamanho], range(tamanho + 1, 1, -1), strict=True))
        digito = (soma * 10) % 11 % 10
        if str(digito) != digitos[tamanho]:
            return False
    return True


def _parece_cpf(texto, tipo):
    """O formato de CPF: com a pontuação dele (`123.456.789-09`), sempre; só com os
    11 dígitos, quando o tipo escolhido não é celular — DDD + 9 + oito números
    também tem 11 dígitos, e é o celular que o dono disse que é."""
    if _CPF_COM_PONTUACAO.match(texto or ""):
        return True
    return tipo != TipoDeChave.CELULAR and cpf_valido(so_digitos(texto))


def normalizar_chave(tipo, texto):
    """A chave no formato do DICT, ou `ChaveRecusada`. `tipo` é o que o dono
    escolheu na tela (`TipoDeChave` ou o valor dele)."""
    texto = (texto or "").strip()
    try:
        tipo = TipoDeChave(tipo)
    except ValueError:
        raise ChaveRecusada(MENSAGEM_TIPO_OBRIGATORIO) from None
    if not texto:
        raise ChaveRecusada(MENSAGEM_CHAVE_OBRIGATORIA)
    if _parece_cpf(texto, tipo):
        raise ChaveRecusada(MENSAGEM_CHAVE_DE_CPF)
    if tipo == TipoDeChave.CNPJ:
        digitos = so_digitos(texto)
        if not cnpj_valido(digitos):
            raise ChaveRecusada(MENSAGENS_DE_FORMATO[tipo])
        return digitos
    if tipo == TipoDeChave.EMAIL:
        email = texto.lower()
        try:
            validate_email(email)
        except ValidationError:
            raise ChaveRecusada(MENSAGENS_DE_FORMATO[tipo]) from None
        # O DICT aceita até 77 caracteres — o tamanho de `Empresa.chave_pix`.
        if len(email) > 77:
            raise ChaveRecusada(MENSAGENS_DE_FORMATO[tipo])
        return email
    if tipo == TipoDeChave.CELULAR:
        digitos = _PONTUACAO_DO_CELULAR.sub("", texto)
        if len(digitos) == 13 and digitos.startswith("55"):
            digitos = digitos[2:]
        valido = (
            digitos.isascii()
            and digitos.isdigit()
            and len(digitos) == 11
            and digitos[0] != "0"
            and digitos[1] != "0"
            and digitos[2] == "9"
        )
        if not valido:
            raise ChaveRecusada(MENSAGENS_DE_FORMATO[tipo])
        return f"+55{digitos}"
    try:
        aleatoria = uuid.UUID(texto)
    except ValueError:
        raise ChaveRecusada(MENSAGENS_DE_FORMATO[tipo]) from None
    return str(aleatoria)


def tipo_da_chave(chave):
    """O tipo de uma chave já gravada (formato do DICT), ou `None`."""
    if not chave:
        return None
    if "@" in chave:
        return TipoDeChave.EMAIL
    if chave.startswith("+55"):
        return TipoDeChave.CELULAR
    if len(chave) == 14 and chave.isdigit():
        return TipoDeChave.CNPJ
    return TipoDeChave.ALEATORIA


def chave_para_exibir(chave):
    """`12.345.678/0001-95`, `(11) 98765-4321`, ou a chave como está."""
    tipo = tipo_da_chave(chave)
    if tipo == TipoDeChave.CNPJ:
        return cnpj_formatado(chave)
    if tipo == TipoDeChave.CELULAR:
        digitos = chave[3:]
        return f"({digitos[:2]}) {digitos[2:7]}-{digitos[7:]}"
    return chave or ""


def cnpj_formatado(digitos):
    if len(digitos or "") != 14:
        return digitos or ""
    return f"{digitos[:2]}.{digitos[2:5]}.{digitos[5:8]}/{digitos[8:12]}-{digitos[12:]}"
