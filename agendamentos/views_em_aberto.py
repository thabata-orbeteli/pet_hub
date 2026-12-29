"""Encerrar o atendimento que ficou em aberto depois do dia — G142
(`docs/arch/telas.md` §17.11.12). Só o dono: o `OPERADOR` leva 403 (§16.2)."""

from django.contrib import messages
from django.core.exceptions import PermissionDenied
from django.http import Http404
from django.shortcuts import redirect, render
from django.views.decorators.http import require_http_methods

from agendamentos.models import Agendamento, MotivoCancelamento
from agendamentos.services import atendimento_em_aberto as servico
from agendamentos.services.eventos import TransicaoInvalida
from agendamentos.services.fila_do_dia import AcaoRecusada
from contas.acesso import exige_membro
from contas.models import Membro
from nucleo.parametros import parametro
from nucleo.templatetags.apresentacao import com_de

_AVISO = {
    servico.ATENDIDO: "Atendimento {} concluído.",
    servico.NAO_COMPARECEU: "Não comparecimento {} registrado. Devolva o resto do Pix em \"Devolver pelo Pix\".",
    servico.NAO_ATENDEU: "Atendimento {} cancelado. Devolva o Pix inteiro em \"Devolver pelo Pix\".",
}


def _centavos(request):
    """O valor que a tela mostrou. Ilegível é -1: não casa com nenhum, e a tela volta."""
    try:
        return int(request.POST.get("devolver", ""))
    except ValueError:
        return -1


@require_http_methods(["GET", "POST"])
@exige_membro
def encerrar(request, agendamento_uuid):
    membro = Membro.objects.select_related("empresa", "user").filter(user=request.user).order_by("id").first()
    if membro is None or membro.papel != Membro.Papel.DONO:
        raise PermissionDenied
    saida = request.POST.get("saida", "")
    erro = None
    try:
        if request.method == "POST":
            try:
                agendamento = servico.encerrar(
                    membro,
                    agendamento_uuid,
                    saida,
                    motivo=request.POST.get("motivo", ""),
                    motivo_texto=request.POST.get("motivo_texto", ""),
                    devolver_visto=_centavos(request),
                )
            except (AcaoRecusada, TransicaoInvalida) as recusa:
                erro = str(recusa)
            else:
                messages.success(request, _AVISO[saida].format(com_de(agendamento.pet)))
                return redirect("agenda_do_dia")
        saidas = servico.saidas(membro, agendamento_uuid)
    except Agendamento.DoesNotExist:
        raise Http404 from None
    if saidas is None:
        messages.error(request, erro or "Esse atendimento não está em aberto.")
        return redirect("agenda_do_dia")
    return render(
        request,
        "painel/encerrar.html",
        {
            "s": saidas,
            "a": saidas.agendamento,
            "erro": erro,
            "saida": saida,
            "motivos": MotivoCancelamento.choices,
            "motivo": request.POST.get("motivo", ""),
            "motivo_texto": request.POST.get("motivo_texto", ""),
            "motivo_max": servico.MOTIVO_TEXTO_MAX,
            "devolucao_horas": parametro("DEVOLUCAO_PIX_HORAS"),
            "contestacao_horas": parametro("CONTESTACAO_HORAS"),
        },
    )
