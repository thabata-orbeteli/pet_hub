"""`{% menu_do_painel as menu %}` — o menu do painel (T-075) para o
`templates/painel/base_painel.html`. Tag, e não context processor: só as telas do
painel pagam as consultas do menu; a tela do tutor não."""

from django import template

from fornecedores.menu_do_painel import montar_menu

register = template.Library()


@register.simple_tag(takes_context=True)
def menu_do_painel(context):
    request = context.get("request")
    return montar_menu(request) if request is not None else None
