from django.shortcuts import render

from contas.acesso import exige_membro


@exige_membro
def agenda_do_dia(request):
    """Placeholder — a agenda real entra na C3 (§17.2)."""
    return render(request, "painel/agenda_do_dia.html")
