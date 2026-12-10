"""Celular único por tutor de teste — `PerfilCliente.telefone` é único no banco desde a
T-014 (`perfil_cliente_telefone_unico`). Formato do serviço: DDD + 9 + oito dígitos."""

import itertools

_SEQUENCIA = itertools.count(10_000_000)


def celular_unico():
    return f"119{next(_SEQUENCIA):08d}"
