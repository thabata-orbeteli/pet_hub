from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from django.db import OperationalError, connection
from django.http import JsonResponse
from django.shortcuts import redirect

from contas.models import Membro, PerfilCliente


def health(request):
    try:
        with connection.cursor() as cursor:
            cursor.execute("SELECT 1")
    except OperationalError:
        return JsonResponse({"status": "erro", "banco": "indisponivel"}, status=503)
    return JsonResponse({"status": "ok"})


@login_required
def inicio(request):
    """Despacho por papel depois do login (E3.5 C1). Membro vem primeiro: dono
    de pet shop que também é tutor cai no painel. Sem nenhum vínculo, a equipe
    do Pet Hub (`is_staff`) vai para o Admin; o resto recebe 403 — a conta
    existe, mas não há tela para ela."""
    if Membro.objects.filter(user=request.user).exists():
        return redirect("agenda_do_dia")
    if PerfilCliente.objects.filter(user=request.user).exists():
        return redirect("busca")
    if request.user.is_staff:
        return redirect("admin:index")
    raise PermissionDenied
