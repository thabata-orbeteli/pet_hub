"""*"Avaliar"* e *"Não comparecimento"* — as páginas do tutor (T-034).

`docs/arch/telas.md` §17.11.7, §17.11.16 · `tutor-agendamentos.html` F (avaliação)
e G (contestação). As regras moram em `agendamentos.services.avaliacao` e
`agendamentos.services.contestacao` (§4.1). Agendamento de outro tutor é 404,
igual ao que não existe (§16.1) — nunca 403.
"""

from django.contrib import messages
from django.http import Http404
from django.shortcuts import redirect, render
from django.views.decorators.http import require_http_methods

from agendamentos.models import StatusAgendamento
from agendamentos.services.avaliacao import (
    NOTAS,
    AvaliacaoInvalida,
    agendamento_do_tutor,
    avaliacao_do_pet,
    avaliar,
)
from agendamentos.services.contestacao import ContestacaoInvalida, contestar, situacao_da_contestacao
from agendamentos.services.devolucao_pix import horas_para_devolver
from contas.acesso import exige_cliente, perfil_do_tutor
from nucleo.parametros import parametro
from nucleo.tempo import fuso_parede


@exige_cliente
@require_http_methods(["GET", "POST"])
def avaliar_atendimento(request, agendamento_uuid):
    perfil = perfil_do_tutor(request)
    agendamento = agendamento_do_tutor(perfil, agendamento_uuid)
    if agendamento is None:
        raise Http404
    detalhe = redirect("meu_agendamento", reserva_uuid=agendamento.reserva.uuid)
    if avaliacao_do_pet(agendamento) is not None:
        messages.info(request, f"Você já avaliou o atendimento de {agendamento.pet.nome}.")
        return detalhe

    erro = None
    if request.method == "POST":
        try:
            avaliar(perfil, agendamento_uuid, request.POST.get("nota"), request.POST.get("comentario", ""))
        except AvaliacaoInvalida as recusa:
            erro = str(recusa)
        else:
            messages.success(request, "Avaliação enviada. Obrigado!")
            return detalhe
    elif agendamento.status != StatusAgendamento.CONCLUIDO:
        messages.info(request, "Só dá para avaliar depois do atendimento.")
        return detalhe

    contexto = {
        "agendamento": agendamento,
        "data": agendamento.inicio.astimezone(fuso_parede()).date(),
        "notas": NOTAS,
        "nota_marcada": request.POST.get("nota", ""),
        "comentario": request.POST.get("comentario", ""),
        "teto_comentario": parametro("AVALIACAO_COMENTARIO_MAX_CARACTERES"),
        "erro": erro,
    }
    return render(request, "agendamentos/avaliar.html", contexto, status=422 if erro else 200)


@exige_cliente
@require_http_methods(["GET", "POST"])
def contestar_nao_comparecimento(request, agendamento_uuid):
    perfil = perfil_do_tutor(request)
    situacao = situacao_da_contestacao(perfil, agendamento_uuid)
    if situacao is None:
        raise Http404

    erro = None
    if request.method == "POST":
        try:
            contestar(perfil, agendamento_uuid, request.POST.get("texto", ""))
        except ContestacaoInvalida as recusa:
            erro = str(recusa)
            situacao = situacao_da_contestacao(perfil, agendamento_uuid)
        else:
            messages.success(request, "Contestação enviada. A equipe analisa e responde pelo WhatsApp.")
            return redirect("contestar_nao_comparecimento", agendamento_uuid=agendamento_uuid)

    contexto = {
        "s": situacao,
        "data": situacao.agendamento.inicio.astimezone(fuso_parede()).date(),
        "texto": request.POST.get("texto", ""),
        "teto_texto": parametro("CONTESTACAO_TEXTO_MAX_CARACTERES"),
        "horas": parametro("CONTESTACAO_HORAS"),
        "devolucao_horas": horas_para_devolver(),
        "erro": erro,
    }
    return render(request, "agendamentos/contestar.html", contexto, status=422 if erro else 200)
