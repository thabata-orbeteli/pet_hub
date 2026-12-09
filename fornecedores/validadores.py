"""Validadores do cadastro do fornecedor (`docs/arch/telas.md` §17.11.19 A1, T-069).

O CNPJ é conferido só pelos dígitos verificadores, sem API — a verificação na
Receita é step 2 (§17.11.19 I34, G72). Mora aqui, e não em `services`, porque o
campo `Empresa.cnpj` o usa como `validator` (Admin e `full_clean`) e `models`
não importa `services`.
"""

from django.core.exceptions import ValidationError

PESOS_DO_PRIMEIRO = (5, 4, 3, 2, 9, 8, 7, 6, 5, 4, 3, 2)
PESOS_DO_SEGUNDO = (6, 5, 4, 3, 2, 9, 8, 7, 6, 5, 4, 3, 2)

MENSAGEM_CNPJ_INVALIDO = "CNPJ inválido. Confira os 14 números."


def so_digitos(valor):
    """`12.345.678/0001-95` → `12345678000195`. Tudo que não é dígito sai —
    o banco guarda só os 14 números (`Empresa.cnpj`, max_length=14)."""
    return "".join(caractere for caractere in (valor or "") if caractere.isdigit())


def _digito(numeros, pesos):
    resto = sum(int(n) * p for n, p in zip(numeros, pesos, strict=True)) % 11
    return "0" if resto < 2 else str(11 - resto)


def cnpj_valido(digitos):
    """Módulo 11 nos dois dígitos verificadores. Recusa sequência repetida
    (`00000000000000`, `11111111111111`…): passa na conta, mas não é CNPJ."""
    if len(digitos) != 14 or not digitos.isdigit() or len(set(digitos)) == 1:
        return False
    primeiro = _digito(digitos[:12], PESOS_DO_PRIMEIRO)
    segundo = _digito(digitos[:12] + primeiro, PESOS_DO_SEGUNDO)
    return digitos[12:] == primeiro + segundo


def validar_cnpj(valor):
    """Validator de campo: o valor já chega normalizado (só dígitos)."""
    if not cnpj_valido(valor or ""):
        raise ValidationError(MENSAGEM_CNPJ_INVALIDO, code="cnpj_invalido")
