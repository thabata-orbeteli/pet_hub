from django.shortcuts import render

from contas.acesso import exige_cliente


@exige_cliente
def busca(request):
    """Placeholder — a busca real entra na C2 (§17.2)."""
    return render(request, "busca/busca.html")
