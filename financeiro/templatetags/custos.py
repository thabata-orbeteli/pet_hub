from django import template

from financeiro.services.meses import nome_curto

register = template.Library()


@register.filter
def mes_por_extenso(mes):
    """`date(2026, 10, 1)` → *"outubro"* — o histórico da linha do custo (mock 1)."""
    return nome_curto(mes)


@register.filter
def parte_da_van(partes, van):
    """O valor digitado para `van` no *"Valor por van"* — `partes` é {uuid: texto}."""
    return (partes or {}).get(str(van.uuid), "")
