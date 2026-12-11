"""*"Escolher outro horário"* — a página do tutor do pedido de remarcação (T-024).

`docs/arch/telas.md` §17.11.11 · `marca-identidade.md` §6.11 · mock
`vagas-e-horarios.html` (R1–R3). Abre pelo botão do WhatsApp (N13), já com a
sugestão tocada marcada (`?sugestao=1|2`). *"Mesmo serviço, mesmo preço"*, sem pagar
de novo; *"Ver outros horários"* lista os próximos livres parecidos; cancelar fica
em segundo plano e pede confirmação; *"Se não fizer nada, seu horário de {data}
continua valendo."*

As regras moram em `agendamentos.services.pedido_remarcacao` (§4.1). Pedido de
outro tutor é 404, igual ao que não existe (§16.1).
"""

import datetime

from django.contrib import messages
from django.http import Http404
from django.shortcuts import redirect, render
from django.views.decorators.http import require_http_methods

from agendamentos.models import PedidoRemarcacao
from agendamentos.services.minhas_reservas import reserva_do_tutor
from agendamentos.services.pedido_remarcacao import (
    QUANTOS_OUTROS,
    PedidoEncerrado,
    cancelar_pelo_pedido,
    horarios_parecidos,
    pedido_aberto,
    remarcar_pelo_pedido,
)
from agendamentos.services.remarcacao import RemarcacaoInvalida
from contas.acesso import exige_cliente, perfil_do_tutor
from nucleo.templatetags.apresentacao import dia, entre
from nucleo.tempo import fuso_parede


def _pedido_do_tutor(request, pedido_uuid):
    perfil = perfil_do_tutor(request)
    pedido = (
        PedidoRemarcacao.objects.select_related("reserva__fornecedor", "reserva__cliente")
        .filter(uuid=pedido_uuid, reserva__cliente=perfil)
        .first()
    )
    if pedido is None:
        raise Http404
    return perfil, pedido


def _instante(valor):
    try:
        instante = datetime.datetime.fromisoformat(valor or "")
    except ValueError:
        return None
    return instante if instante.tzinfo is not None else None


def _opcao(inicio):
    local = inicio.astimezone(fuso_parede()).date()
    return {"inicio": inicio, "valor": inicio.isoformat(), "dia": dia(local), "entre": entre(inicio)}


@exige_cliente
@require_http_methods(["GET", "POST"])
def escolher_outro_horario(request, pedido_uuid):
    perfil, pedido = _pedido_do_tutor(request, pedido_uuid)
    r = reserva_do_tutor(perfil, pedido.reserva.uuid)
    detalhe = redirect("meu_agendamento", reserva_uuid=pedido.reserva.uuid)
    if not pedido_aberto(pedido):
        if pedido.estado == PedidoRemarcacao.Estado.ABERTO:
            messages.info(request, "Esse pedido não vale mais: o horário já passou.")
        else:
            messages.info(request, "Este pedido já foi respondido.")
        return detalhe

    erro = None
    if request.method == "POST":
        try:
            if request.POST.get("acao") == "cancelar":
                cancelar_pelo_pedido(pedido, ator_user=request.user)
                fornecedor = pedido.reserva.fornecedor
                messages.success(
                    request,
                    f"Agendamento cancelado. O {fornecedor.nome} devolve o valor inteiro pelo Pix, em até 24 horas. "
                    "Se não chegar, fale com o pet shop.",
                )
                return detalhe
            inicio = _instante(request.POST.get("inicio"))
            if inicio is None:
                erro = "Escolha um horário."
            else:
                remarcar_pelo_pedido(pedido, inicio, ator_user=request.user)
                messages.success(request, f"Remarcado para {dia(inicio.astimezone(fuso_parede()).date())}, {entre(inicio)}.")
                return detalhe
        except PedidoEncerrado as recusa:
            messages.info(request, str(recusa))
            return detalhe
        except RemarcacaoInvalida as recusa:
            erro = str(recusa)

    sugeridos = [_instante(s.get("inicio")) for s in pedido.sugestoes]
    sugeridos = [s for s in sugeridos if s is not None]
    outros = []
    if request.GET.get("outros") == "1":
        outros = [i for i, _ in horarios_parecidos(pedido.reserva, QUANTOS_OUTROS, evitar=sugeridos)]
    try:
        marcada = int(request.GET.get("sugestao", "1")) - 1
    except ValueError:
        marcada = 0
    opcoes = [_opcao(i) for i in sugeridos + outros]
    for numero, opcao in enumerate(opcoes, start=1):
        opcao["numero"] = numero
    escolhida = request.POST.get("inicio") or (opcoes[marcada]["valor"] if 0 <= marcada < len(opcoes) else None)
    contexto = {
        "pedido": pedido,
        "r": r,
        "sugeridos": opcoes[: len(sugeridos)],
        "outros": opcoes[len(sugeridos) :],
        "mostrou_outros": request.GET.get("outros") == "1",
        "escolhida": next((o for o in opcoes if o["valor"] == escolhida), None),
        "confirmar_cancelamento": request.GET.get("cancelar") == "1",
        "erro": erro,
    }
    return render(request, "agendamentos/escolher_outro_horario.html", contexto)
