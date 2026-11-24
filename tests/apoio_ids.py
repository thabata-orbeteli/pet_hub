"""Ids de serviço que não são número ASCII — a busca e o carrinho os ignoram, nunca 500 (T-053).

Cada entrada recebe o pk VÁLIDO e devolve o texto colado na URL. As duas de outro alfabeto
escrevem esse mesmo pk: `isdecimal()` as aceita e o `int()` as converte, então ignorar é
provar que o filtro NÃO pegou o serviço que o número aponta."""


def _com_digitos(numero, zero):
    """O número escrito com os dígitos do alfabeto cujo dígito 0 é `zero`."""
    return "".join(chr(ord(zero) + int(digito)) for digito in str(numero))


IDS_INVALIDOS = {
    "sobrescrito": lambda _pk: "²",  # isdigit sim, isdecimal não; o int() quebra
    "arabico-indico": lambda pk: _com_digitos(pk, "٠"),
    "largura-total": lambda pk: _com_digitos(pk, "０"),
    "5000-digitos": lambda _pk: "1" * 5000,  # passa do limite de 4.300 do int()
    "acima-do-bigint": lambda _pk: "9999999999999999999",  # 19 dígitos, mas > 2⁶³ − 1
}
