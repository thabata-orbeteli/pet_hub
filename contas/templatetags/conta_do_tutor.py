"""Quem é tutor, para o cabeçalho (T-086, `docs/arch/telas.md` §17.11.8).

Filtro e não context processor: o processor pediria o `settings.py`, que está na lista
de parada. A pergunta é a mesma do `contas.acesso.exige_cliente` — tem `PerfilCliente`.
"""

from django import template

from contas.models import PerfilCliente

register = template.Library()


@register.filter
def eh_tutor(usuario):
    """`True` para o usuário logado com `PerfilCliente`; o visitante e quem é só do pet
    shop dão `False`. Uma consulta por página que mostra o cabeçalho."""
    return bool(usuario.is_authenticated and PerfilCliente.objects.filter(user=usuario).exists())
