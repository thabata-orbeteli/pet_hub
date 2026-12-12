"""*"Busca não realizada"* — a página do tutor (G63, T-032).

`tutor-agendamentos.html` I1 (as opções, com o prazo), I2 (depois de *"Pode voltar"*)
e I3 (o pet shop não consegue voltar) · `cancelamentos.md` §4.4 · `notificacoes.md`
§10. Abre pelo botão da mensagem e pelo aviso em *"Seu agendamento"*.

As regras moram em `agendamentos.services.busca_nao_realizada` (§4.1). Busca de
outro tutor é 404, igual à que não existe (§16.1).

*"Remarcar com taxi dog"* encerra a reserva original e leva ao carrinho deste pet
shop já preenchido — os mesmos pets e serviços, com taxi dog — numa compra nova,
que nasce com `originada_de`. *"Remarcar sem taxi dog"* é a remarcação da tela do
tutor (T-033): fora daqui.
"""

from django.contrib import messages
from django.http import Http404
from django.shortcuts import redirect, render
from django.views.decorators.http import require_http_methods

from agendamentos.carrinho import adicionar_pet, guardar_origem, guardar_taxi_dog
from agendamentos.models import BuscaNaoRealizada
from agendamentos.services.busca_nao_realizada import (
    BuscaRecusada,
    opcoes_do_tutor,
    pedir_volta,
    remarcar_com_taxi_dog,
)
from agendamentos.services.eventos import TransicaoInvalida
from catalogo.services import servicos_oferecidos
from contas.acesso import exige_cliente, perfil_do_tutor
from nucleo.parametros import parametro
from nucleo.tempo import agora


def _busca_do_tutor(perfil, busca_uuid):
    busca = (
        BuscaNaoRealizada.objects.select_related("reserva__fornecedor", "viagem")
        .filter(uuid=busca_uuid, reserva__cliente=perfil)
        .first()
    )
    if busca is None:
        raise Http404
    return busca


def _preencher_carrinho(request, reserva, agendamentos):
    """O carrinho pré-preenchido (G63): os pets que saíram, com os serviços de
    antes que o pet shop ainda oferece, e o taxi dog marcado. O horário e o
    endereço o tutor escolhe de novo — é uma compra nova (§4.18)."""
    fornecedor = reserva.fornecedor
    for agendamento in agendamentos:
        pet = agendamento.pet
        oferecidos = set(servicos_oferecidos(fornecedor, pet).values_list("pk", flat=True))
        servicos = [item.servico_id for item in agendamento.itens.all() if item.servico_id in oferecidos]
        adicionar_pet(request.session, fornecedor, pet, servicos)
    guardar_taxi_dog(request.session, fornecedor, True)
    guardar_origem(request.session, fornecedor, reserva)


@exige_cliente
@require_http_methods(["GET", "POST"])
def busca_nao_realizada(request, busca_uuid):
    perfil = perfil_do_tutor(request)
    busca = _busca_do_tutor(perfil, busca_uuid)
    if request.method == "POST":
        acao = request.POST.get("acao")
        try:
            if acao == "pode_voltar":
                pedir_volta(perfil, busca.uuid)
                return redirect("busca_nao_realizada", busca_uuid=busca.uuid)
            if acao == "remarcar_com_taxi_dog":
                busca, encerrados = remarcar_com_taxi_dog(perfil, busca.uuid)
                _preencher_carrinho(request, busca.reserva, encerrados)
                messages.success(
                    request, "Escolha o novo horário. Os pets e os serviços já estão no carrinho, com taxi dog."
                )
                return redirect("carrinho", fornecedor_uuid=busca.reserva.fornecedor.uuid)
        except (BuscaRecusada, TransicaoInvalida) as recusa:
            # §10.6 — a corrida perdida (a ausência declarada no mesmo instante)
            # volta como mensagem, e a página recarrega com o estado de agora.
            messages.info(request, str(recusa))
            return redirect("busca_nao_realizada", busca_uuid=busca.uuid)
        raise Http404
    reserva = busca.reserva
    pets = [a.pet.nome for a in reserva.agendamentos.select_related("pet").order_by("inicio", "id")]
    contexto = {
        "busca": busca,
        "reserva": reserva,
        "fornecedor": reserva.fornecedor,
        "pets": pets[0] if len(pets) == 1 else ", ".join(pets[:-1]) + " e " + pets[-1],
        "opcoes": opcoes_do_tutor(busca),
        "tolerancia": parametro("TOLERANCIA_ESPERA_MINUTOS"),
        "minutos_restantes": max(0, int((busca.prazo_resposta - agora()).total_seconds() // 60)),
    }
    return render(request, "agendamentos/busca_nao_realizada.html", contexto)
