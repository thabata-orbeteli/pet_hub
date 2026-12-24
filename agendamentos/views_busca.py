"""*"Busca não realizada"* — a página do tutor (G63, T-032).

`tutor-agendamentos.html` I1 (as opções, com o prazo), I2 (depois de *"Pode voltar"*)
e I3 (o pet shop não consegue voltar) · `cancelamentos.md` §4.4 · `notificacoes.md`
§10. Abre pelo botão da mensagem e pelo aviso em *"Seu agendamento"*.

As regras moram em `agendamentos.services.busca_nao_realizada` (§4.1). Busca de
outro tutor é 404, igual à que não existe (§16.1).

*"Remarcar com taxi dog"* encerra a reserva original e leva ao carrinho deste pet
shop já preenchido — os mesmos pets e serviços, com taxi dog — numa compra nova,
que nasce com `originada_de`. *"Remarcar sem taxi dog"* (T-096) é a tela de remarcar
do tutor (T-033), aberta daqui: os horários sem o deslocamento do taxi dog, e o
toque encerra o taxi dog antes de mover (G132 (b)).
"""

from django.contrib import messages
from django.http import Http404
from django.shortcuts import redirect, render
from django.views.decorators.http import require_http_methods

from agendamentos.carrinho import adicionar_pet, guardar_origem, guardar_taxi_dog
from agendamentos.models import BuscaNaoRealizada
from agendamentos.services.busca_nao_realizada import (
    BuscaRecusada,
    busca_encerrada,
    opcoes_do_tutor,
    pedir_volta,
    remarcar_com_taxi_dog,
    remarcar_sem_taxi_dog,
)
from agendamentos.services.minhas_reservas import reserva_do_tutor
from agendamentos.services.remarcacao import RemarcacaoInvalida
from agendamentos.services.remarcar_pelo_tutor import opcoes, situacao
from agendamentos.services.eventos import TransicaoInvalida
from catalogo.services import servicos_oferecidos
from contas.acesso import exige_cliente, perfil_do_tutor
from nucleo.parametros import parametro
from nucleo.templatetags.apresentacao import dia
from nucleo.tempo import agora, fuso_parede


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


def _opcoes_da_pagina(busca):
    """As opções da busca, com o *"Remarcar sem taxi dog"* só quando a remarcação é
    possível agora: depois do *"Não consigo voltar"* o horário combinado pode já ter
    passado, e as 2 tardias podem ter acabado — a página não oferece o que o toque
    recusaria (§10.6)."""
    opcoes_ = opcoes_do_tutor(busca)
    if opcoes_["remarcar_sem_taxi_dog"]:
        situacao_ = situacao(busca.reserva, sem_taxi_dog=True)
        opcoes_["remarcar_sem_taxi_dog"] = situacao_.remarcavel and not situacao_.esgotada
    return opcoes_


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
    encerrada = busca_encerrada(busca)
    agendamentos = reserva.agendamentos.select_related("pet").order_by("inicio", "id")
    if encerrada:  # só os pets desta busca: outro da reserva pode seguir agendado
        agendamentos = agendamentos.filter(pk__in=busca.provas.get("agendamentos") or [])
    pets = [a.pet.nome for a in agendamentos] or ["seu pet"]
    contexto = {
        "busca": busca,
        "reserva": reserva,
        "fornecedor": reserva.fornecedor,
        "pets": pets[0] if len(pets) == 1 else ", ".join(pets[:-1]) + " e " + pets[-1],
        "encerrada": encerrada,
        "opcoes": _opcoes_da_pagina(busca),
        "tolerancia": parametro("TOLERANCIA_ESPERA_MINUTOS"),
        "remarcacoes_tardias": parametro("REMARCACOES_TARDIAS_POR_RESERVA"),
        "minutos_restantes": max(0, int((busca.prazo_resposta - agora()).total_seconds() // 60)),
    }
    return render(request, "agendamentos/busca_nao_realizada.html", contexto)


@exige_cliente
@require_http_methods(["GET", "POST"])
def remarcar_sem_taxi_dog_view(request, busca_uuid):
    """*"Remarcar sem taxi dog"* (I1, I3): a tela de remarcar do tutor, com os
    horários sem o deslocamento do taxi dog. O toque encerra o taxi dog e move os
    pets numa transação só (`busca_nao_realizada.remarcar_sem_taxi_dog`)."""
    from agendamentos.views_cancelar import DIAS_NA_FAIXA, _instante, _opcao

    perfil = perfil_do_tutor(request)
    busca = _busca_do_tutor(perfil, busca_uuid)
    pagina_da_busca = redirect("busca_nao_realizada", busca_uuid=busca.uuid)
    if busca_encerrada(busca):  # a página diz que a reserva foi cancelada
        return pagina_da_busca
    if not opcoes_do_tutor(busca)["remarcar_sem_taxi_dog"]:
        messages.info(request, "O prazo para responder acabou.")
        return pagina_da_busca
    reserva = busca.reserva
    situacao_ = situacao(reserva, sem_taxi_dog=True)
    if not situacao_.remarcavel:
        messages.info(request, situacao_.motivo)
        return pagina_da_busca
    erro = None
    if request.method == "POST":
        inicio = _instante(request.POST.get("inicio"))
        if inicio is None:
            erro = "Escolha um horário."
        else:
            try:
                remarcar_sem_taxi_dog(perfil, busca.uuid, inicio)
            except (BuscaRecusada, RemarcacaoInvalida, TransicaoInvalida) as recusa:
                erro = str(recusa)
                situacao_ = situacao(reserva, sem_taxi_dog=True)
            else:
                messages.success(
                    request,
                    f"Remarcado para {dia(inicio.astimezone(fuso_parede()).date())}. "
                    "Você leva o pet à loja no horário novo.",
                )
                return redirect("meu_agendamento", reserva_uuid=reserva.uuid)
    livres = [_opcao(inicio) for inicio, _ in opcoes(reserva, situacao_, sem_taxi_dog=True)]
    dias = []
    for opcao in livres:
        if opcao["data"] not in dias:
            dias.append(opcao["data"])
    dias = dias[:DIAS_NA_FAIXA]
    escolhido = next((d for d in dias if d.isoformat() == request.GET.get("dia")), dias[0] if dias else None)
    contexto = {
        "r": reserva_do_tutor(perfil, reserva.uuid),
        "f": reserva.fornecedor,
        "situacao": situacao_,
        "dias": dias,
        "dia_escolhido": escolhido,
        "horarios": [o for o in livres if o["data"] == escolhido],
        "horas_sem_custo": parametro("CANCELAMENTO_SEM_CUSTO_HORAS"),
        "erro": erro,
        "busca": busca,
    }
    return render(request, "agendamentos/remarcar.html", contexto, status=409 if erro else 200)
