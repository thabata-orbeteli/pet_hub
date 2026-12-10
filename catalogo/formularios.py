"""A leitura do que o dono digita nas telas do catálogo (T-019) — camada HTTP.

As regras (o que é válido, o que gera, o que mantém) moram em `catalogo.services` e
`fornecedores.services` (§4.1). Aqui só se converte texto em número: *"50"*,
*"50,00"* ou *"50.5"* viram centavos, e o campo vazio vira `None`, para o serviço
dizer o que falta.
"""

import re
from decimal import Decimal, InvalidOperation

_REAIS = re.compile(r"^\d{1,6}([.,]\d{1,2})?$")


class CampoInvalido(ValueError):
    """O texto não é um número que a tela aceite — a mensagem vai para o dono."""


def centavos(texto, rotulo):
    """*"R$ 50"* → 5000. Vazio → `None`. Sem milhar: a tabela de balcão não passa de
    R$ 999.999. Negativo, letra ou três casas decimais → `CampoInvalido`."""
    texto = (texto or "").strip().removeprefix("R$").strip()
    if not texto:
        return None
    if not _REAIS.match(texto):
        raise CampoInvalido(f"{rotulo}: escreva só o valor em reais, como 50 ou 49,90.")
    try:
        return int((Decimal(texto.replace(",", ".")) * 100).to_integral_value())
    except InvalidOperation:
        raise CampoInvalido(f"{rotulo}: escreva só o valor em reais, como 50 ou 49,90.") from None


def minutos(texto, rotulo):
    """*"40"* → 40. Vazio → `None`. Só inteiro; o limite de cada campo é do serviço."""
    texto = (texto or "").strip().removesuffix("min").strip()
    if not texto:
        return None
    if not texto.isdigit():
        raise CampoInvalido(f"{rotulo}: escreva os minutos em número inteiro, como 40.")
    return int(texto)
