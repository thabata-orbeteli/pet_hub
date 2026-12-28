"""A chave Pix no painel do dono (`docs/arch/telas.md` §17.11.19 B15, 15a, C16 — T-071).

`cadastro-fornecedor.html` 23 (chave nova em análise) e 24 (recusada). Só o dono
abre; o `OPERADOR` leva 403. A chave é da empresa inteira: o dono preso a uma unidade
só a vê, e o POST dele leva 403. A empresa é sempre a do login, nunca um id da
requisição (§16.1). Antes da aprovação do cadastro, a chave é a do próprio cadastro
(passo 7) — esta tela manda para lá.
"""

from django.contrib import messages
from django.core.exceptions import PermissionDenied
from django.shortcuts import redirect, render
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_http_methods

from contas.acesso import aceite_do_dono, exige_membro
from contas.models import Membro

from . import mudancas
from .cadastro import DadoRecusado
from .chave_pix import ROTULOS, TipoDeChave, chave_para_exibir, tipo_da_chave
from .models import AcaoAdministrativa
from .views import _membro

Mudanca = AcaoAdministrativa.Mudanca


def _rotulo(chave):
    """`E-mail · financeiro@amigofiel.com.br` — o tipo e a chave, como o mock."""
    tipo = tipo_da_chave(chave)
    return f"{ROTULOS[tipo]} · {chave_para_exibir(chave)}" if tipo else ""


@never_cache
@require_http_methods(["GET", "POST"])
@exige_membro
@aceite_do_dono
def chave_pix(request):
    membro = _membro(request.user)
    if membro.papel != Membro.Papel.DONO:
        raise PermissionDenied
    empresa = membro.empresa
    if not mudancas.empresa_ja_aprovada(empresa.pk):
        return redirect("cadastro_chave_pix")
    pode_trocar = membro.fornecedor_id is None
    if request.method == "POST" and not pode_trocar:
        raise PermissionDenied

    valores = {"tipo": "", "chave": "", "confirmo": False}
    erros = {}
    if request.method == "POST":
        if request.POST.get("acao") == "cancelar":
            mudancas.cancelar_troca_da_empresa(empresa, Mudanca.CHAVE_PIX)
            messages.success(request, "Troca cancelada. A chave atual continua valendo.")
            return redirect("painel_chave_pix")
        valores = {
            "tipo": request.POST.get("tipo", "")[:20],
            "chave": request.POST.get("chave", "")[:120],
            "confirmo": request.POST.get("confirmo") == "sim",
        }
        try:
            mudancas.pedir_troca_de_chave_pix(empresa, valores["tipo"], valores["chave"], valores["confirmo"])
        except DadoRecusado as recusa:
            erros = recusa.erros
        else:
            messages.success(request, "Chave enviada para análise.")
            return redirect("painel_chave_pix")
        empresa.refresh_from_db()

    decisao = mudancas.ultima_decisao(empresa, Mudanca.CHAVE_PIX)
    recusa = (
        decisao
        if empresa.chave_pix_nova is None and decisao is not None and decisao.acao == AcaoAdministrativa.Acao.RECUSAR_MUDANCA
        else None
    )
    mostrar_formulario = pode_trocar and empresa.chave_pix_nova is None and (
        bool(erros) or request.GET.get("trocar") == "1" or not empresa.chave_pix
    )
    return render(
        request,
        "painel/chave_pix.html",
        {
            "empresa": empresa,
            "atual": _rotulo(empresa.chave_pix),
            "nova": _rotulo(empresa.chave_pix_nova),
            "recusa": recusa,
            "pode_trocar": pode_trocar,
            "mostrar_formulario": mostrar_formulario,
            "valores": valores,
            "erros": erros,
            "tipos": [(t.value, ROTULOS[t]) for t in TipoDeChave],
        },
    )
