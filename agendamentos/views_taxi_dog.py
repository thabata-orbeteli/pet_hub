"""Montagem das viagens do taxi dog — a tela do dono (T-030).

`docs/arch/telas.md` §17.11.13 · mock `taxi-dog.html` X1 (desktop), X2 (tablet), X3
(celular). Só o dono (§16.2 — o `OPERADOR` é o motorista, e a tela dele é a T-031);
só Pet Shop (o móvel não tem taxi dog, §3.9.2). A conta mora em
`services.montagem_taxi_dog`, as portas em `services.taxi_dog`; a view lê o
formulário, chama e redesenha (§4.1). Cada ação volta para a tela do mesmo dia
(POST → redirect → GET), com a mensagem de recusa quando houver.

Fica de fora, por tarefa: os cartões da busca e da entrega (X5–X9, T-031/T-032) e
o menu lateral do painel (T-075).
"""

import datetime
import uuid

from django.contrib import messages
from django.core.exceptions import ValidationError
from django.http import Http404
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.views.decorators.http import require_GET, require_POST

from agendamentos.models import Agendamento, ParadaTaxiDog, SentidoViagem, ViagemTaxiDog
from agendamentos.services.montagem_taxi_dog import montagem_do_dia
from agendamentos.services.taxi_dog import (
    adicionar_pet,
    criar_viagem,
    desfazer_viagem,
    tirar_parada,
    trocar_motorista_e_veiculo,
)
from contas.acesso import exige_membro, unidade_do_dono
from contas.models import Membro
from fornecedores.models import Fornecedor, Profissional, Veiculo
from nucleo.tempo import agora, hoje_parede, instante_local


def _dia(valor):
    try:
        return datetime.date.fromisoformat(valor or "")
    except ValueError:
        return hoje_parede()


def _uuid(valor):
    try:
        return uuid.UUID(valor or "")
    except ValueError:
        raise Http404 from None


def _hora(valor):
    try:
        return datetime.time.fromisoformat(valor or "")
    except ValueError:
        return None


def _membro(request):
    return Membro.objects.filter(user=request.user).order_by("id").first()


def _pet_shop_do_dono(request):
    """O dono e a unidade (`unidade_do_dono`: `OPERADOR` leva 403). Pet Móvel não
    tem taxi dog: 404, como qualquer URL que não existe para ele."""
    fornecedor = unidade_do_dono(request)
    if fornecedor.tipo != Fornecedor.Tipo.FIXO:
        raise Http404
    return fornecedor, _membro(request)


def _volta(fornecedor, dia):
    return redirect(f"{reverse('taxi_dog')}?unidade={fornecedor.uuid}&dia={dia.isoformat()}")


def _mensagens_de(request, erro):
    for mensagens in (erro.message_dict.values() if hasattr(erro, "error_dict") else [erro.messages]):
        for mensagem in mensagens:
            messages.error(request, mensagem)


@exige_membro
@require_GET
def taxi_dog(request):
    fornecedor, membro = _pet_shop_do_dono(request)
    dia = _dia(request.GET.get("dia"))
    montagem = montagem_do_dia(membro, fornecedor, dia)
    return render(
        request,
        "taxi_dog/montagem.html",
        {
            "fornecedor": fornecedor,
            "montagem": montagem,
            "dia": dia,
            "hoje": dia == hoje_parede(),
            "dia_anterior": (dia - datetime.timedelta(days=1)).isoformat(),
            "dia_seguinte": (dia + datetime.timedelta(days=1)).isoformat(),
            "atualizado_em": agora(),
            "veiculos": Veiculo.objects.para(membro).filter(fornecedor=fornecedor).order_by("apelido", "id"),
            "motoristas": Profissional.objects.para(membro)
            .filter(fornecedor=fornecedor, ativo=True, funcao=Profissional.Funcao.DIRIGE)
            .order_by("nome", "id"),
            "sentidos": SentidoViagem.choices,
        },
    )


@exige_membro
@require_POST
def nova_viagem(request):
    """*"Nova viagem"*: sentido, veículo, motorista e a janela — na ida, a busca;
    na volta, a saída da loja e o fim das entregas."""
    fornecedor, membro = _pet_shop_do_dono(request)
    dia = _dia(request.POST.get("dia"))
    sentido = request.POST.get("sentido")
    if sentido not in SentidoViagem.values:
        raise Http404
    veiculo, motorista = _recursos(request, membro, fornecedor)
    inicio, fim = _hora(request.POST.get("inicio")), _hora(request.POST.get("fim"))
    if inicio is None or fim is None:
        messages.error(request, "Diga o início e o fim da janela.")
        return _volta(fornecedor, dia)
    try:
        criar_viagem(
            fornecedor=fornecedor,
            veiculo=veiculo,
            motorista=motorista,
            data=dia,
            sentido=sentido,
            janela_inicio=instante_local(dia, inicio),
            janela_fim=instante_local(dia, fim),
        )
    except ValidationError as erro:
        _mensagens_de(request, erro)
    else:
        messages.success(request, "Viagem criada.")
    return _volta(fornecedor, dia)


def _recursos(request, membro, fornecedor):
    """O veículo e o motorista do formulário — só da unidade e pelo escopo do membro
    (§16.1). De fora ou inventado: 404."""
    veiculo = Veiculo.objects.para(membro).filter(fornecedor=fornecedor, uuid=_uuid(request.POST.get("veiculo"))).first()
    motorista = (
        Profissional.objects.para(membro)
        .filter(fornecedor=fornecedor, ativo=True, uuid=_uuid(request.POST.get("motorista")))
        .first()
    )
    if veiculo is None or motorista is None:
        raise Http404
    return veiculo, motorista


@exige_membro
@require_POST
def viagem_trocar(request, viagem_uuid):
    """*"Trocar motorista ou veículo"*, num passo só (decisão de 11/12/2026)."""
    fornecedor, membro = _pet_shop_do_dono(request)
    viagem = _viagem(membro, fornecedor, viagem_uuid)
    veiculo, motorista = _recursos(request, membro, fornecedor)
    try:
        trocar_motorista_e_veiculo(viagem, motorista=motorista, veiculo=veiculo)
    except ValidationError as erro:
        _mensagens_de(request, erro)
    else:
        messages.success(request, "Viagem atualizada.")
    return _volta(fornecedor, viagem.data)


def _viagem(membro, fornecedor, viagem_uuid):
    return get_object_or_404(ViagemTaxiDog.objects.para(membro).filter(fornecedor=fornecedor), uuid=viagem_uuid)


@exige_membro
@require_POST
def viagem_adicionar_pet(request, viagem_uuid):
    fornecedor, membro = _pet_shop_do_dono(request)
    viagem = _viagem(membro, fornecedor, viagem_uuid)
    agendamento = get_object_or_404(
        Agendamento.objects.para(membro).filter(reserva__fornecedor=fornecedor),
        uuid=_uuid(request.POST.get("agendamento")),
    )
    try:
        adicionar_pet(viagem, agendamento)
    except ValidationError as erro:
        _mensagens_de(request, erro)
    return _volta(fornecedor, viagem.data)


@exige_membro
@require_POST
def viagem_desfazer(request, viagem_uuid):
    fornecedor, membro = _pet_shop_do_dono(request)
    viagem = _viagem(membro, fornecedor, viagem_uuid)
    try:
        desfazer_viagem(viagem)
    except ValidationError as erro:
        _mensagens_de(request, erro)
    else:
        messages.success(request, "Viagem desfeita.")
    return _volta(fornecedor, viagem.data)


@exige_membro
@require_POST
def parada_tirar(request, parada_uuid):
    fornecedor, membro = _pet_shop_do_dono(request)
    parada = get_object_or_404(
        ParadaTaxiDog.objects.para(membro).filter(viagem__fornecedor=fornecedor).select_related("viagem"),
        uuid=parada_uuid,
    )
    try:
        tirar_parada(parada)
    except ValidationError as erro:
        _mensagens_de(request, erro)
    return _volta(fornecedor, parada.viagem.data)
