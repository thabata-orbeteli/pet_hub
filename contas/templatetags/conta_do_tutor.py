"""Quem é tutor, para o cabeçalho (T-086, `docs/arch/telas.md` §17.11.8).

Filtro e não context processor: o processor pediria o `settings.py`, que está na lista
de parada. A pergunta é a mesma do `contas.acesso.exige_cliente` — tem `PerfilCliente`.
"""

from django import template

from contas.models import Membro, PerfilCliente

register = template.Library()


@register.filter
def eh_tutor(usuario):
    """`True` para o usuário logado com `PerfilCliente`; o visitante e quem é só do pet
    shop dão `False`. Uma consulta por página que mostra o cabeçalho."""
    return bool(usuario.is_authenticated and PerfilCliente.objects.filter(user=usuario).exists())


@register.filter
def eh_dono(usuario):
    """`True` para quem é DONO de um pet shop — o outro lado da troca *"Meus pets ·
    Meu pet shop"* (T-075, `docs/arch/telas.md` §17.11.19 item 11): o tutor que também é
    dono vê *"Meu pet shop"* no cabeçalho. O login da equipe (`OPERADOR`) não é tutor."""
    return bool(usuario.is_authenticated and Membro.objects.filter(user=usuario, papel=Membro.Papel.DONO).exists())
