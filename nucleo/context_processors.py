from nucleo.marca import marca as _marca


def marca(request):
    """`BRAND` em todo template — nome, slogan, logo e as contrações
    (`nucleo/marca.py`)."""
    return {"BRAND": _marca()}
