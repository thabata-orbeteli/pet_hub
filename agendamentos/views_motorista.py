"""A tela do motorista do taxi dog (T-031).

`docs/arch/telas.md` §17.11.13 · mock `taxi-dog.html` X13, X14 (escolher a viagem),
X15 (nenhuma viagem), X4, X10 (viagem em curso), X5, X11 (esperando o tutor), X7 (entrega sem ninguém em casa).
Celular e tablet, sem desktop (exceção do §17.4).

Dono e `OPERADOR` fazem o mesmo, **sem personalizar pela pessoa logada**
(pendência 6): a tela abre na lista das viagens do dia, quem está com o aparelho
escolhe, e o aparelho guarda o CARRO escolhido (`localStorage`, como o filtro de
van da agenda do dia, M2) — na próxima viagem do mesmo carro, ela já vem aberta.
A leitura e os toques moram em `services.motorista_taxi_dog` (§4.1); a view lê,
chama e redesenha (POST → redirect → GET).

Escopo (§16.1): viagem ou parada de outra empresa é 404.
"""

import uuid

from django.contrib import messages
from django.db import OperationalError
from django.http import Http404
from django.shortcuts import redirect, render
from django.urls import reverse
from django.views.decorators.http import require_GET, require_POST
from psycopg.errors import DeadlockDetected

from agendamentos.models import ParadaTaxiDog, ViagemTaxiDog
from agendamentos.services.motorista_taxi_dog import (
    AJUSTES_DE_TRAJETO,
    ToqueRecusado,
    avisar_atraso,
    confirmar_mudanca,
    marcar_a_caminho,
    marcar_cheguei,
    marcar_ninguem_em_casa,
    marcar_saida,
    proxima_viagem_do_carro,
    viagem_da_parada_tirada,
    viagem_na_tela,
    viagens_do_dia,
)
from contas.acesso import exige_membro
from contas.models import Membro
from fornecedores.models import Fornecedor
from nucleo.parametros import parametro
from nucleo.tempo import agora, hoje_parede

MENSAGEM_PET_SAIU = "O pet shop tirou este pet desta volta. Confira a tela."
MENSAGEM_EM_CORRIDA = "Outro aparelho mexeu nesta viagem agora. Confira a tela e toque de novo."


def _membro(request):
    """Um login em duas empresas não existe no piloto (o seletor é step 2): vale o
    primeiro vínculo, como na agenda do dia."""
    return Membro.objects.select_related("empresa", "user").filter(user=request.user).order_by("id").first()


@exige_membro
@require_GET
def motorista(request):
    """X13–X15 — as viagens de hoje. `?carro=<uuid>` (o carro guardado no aparelho)
    abre direto a próxima viagem dele; sem nenhuma por fazer, fica a lista."""
    membro = _membro(request)
    carro = request.GET.get("carro", "")
    if carro:
        try:
            viagem = proxima_viagem_do_carro(membro, uuid.UUID(carro))
        except ValueError:
            viagem = None
        if viagem is not None:
            return redirect("motorista_viagem", viagem_uuid=viagem)
    unidades = Fornecedor.objects.para(membro).filter(tipo=Fornecedor.Tipo.FIXO).order_by("id")
    return render(
        request,
        "taxi_dog/motorista_lista.html",
        {
            "viagens": viagens_do_dia(membro),
            "unidade": unidades.first(),
            "dia": hoje_parede(),
            "atualizado_em": agora(),
        },
    )


@exige_membro
@require_GET
def motorista_viagem(request, viagem_uuid):
    """X4, X10 — a viagem escolhida, com as paradas na ordem da rota; X5, X11 — a
    parada em que o carro chegou mostra a espera e a tolerância."""
    membro = _membro(request)
    try:
        viagem = viagem_na_tela(membro, viagem_uuid)
    except ViagemTaxiDog.DoesNotExist:
        raise Http404 from None
    return render(
        request,
        "taxi_dog/motorista_viagem.html",
        {
            "viagem": viagem,
            "agora": agora(),
            "tolerancia": parametro("TOLERANCIA_ESPERA_MINUTOS"),
            "ajustes_de_trajeto": AJUSTES_DE_TRAJETO,
        },
    )


def _parada_sumiu(request, membro, parada_uuid):
    """A tela velha tocou numa parada apagada: se o dono tirou o pet, volta à viagem,
    que mostra o alerta; senão, 404 (de outra empresa, ou nunca existiu)."""
    viagem_uuid = viagem_da_parada_tirada(membro, parada_uuid)
    if viagem_uuid is None or not ViagemTaxiDog.objects.para(membro).filter(uuid=viagem_uuid).exists():
        raise Http404
    messages.error(request, MENSAGEM_PET_SAIU)
    return redirect("motorista_viagem", viagem_uuid=viagem_uuid)


def _toque(request, parada_uuid, acao):
    membro = _membro(request)
    viagem_uuid = (
        ParadaTaxiDog.objects.para(membro).filter(uuid=parada_uuid).values_list("viagem__uuid", flat=True).first()
    )
    if viagem_uuid is None:
        return _parada_sumiu(request, membro, parada_uuid)
    try:
        acao(membro, parada_uuid)
    except ParadaTaxiDog.DoesNotExist:
        return _parada_sumiu(request, membro, parada_uuid)
    except ToqueRecusado as erro:
        # Outro aparelho andou a parada no meio: a mensagem, nunca um 500 (§10.6).
        messages.error(request, str(erro))
    except OperationalError as erro:
        if not isinstance(erro.__cause__, DeadlockDetected):
            raise
        messages.error(request, MENSAGEM_EM_CORRIDA)
    return redirect(reverse("motorista_viagem", kwargs={"viagem_uuid": viagem_uuid}))


@exige_membro
@require_POST
def motorista_a_caminho(request, parada_uuid):
    return _toque(request, parada_uuid, marcar_a_caminho)


@exige_membro
@require_POST
def motorista_cheguei(request, parada_uuid):
    return _toque(request, parada_uuid, marcar_cheguei)


@exige_membro
@require_POST
def motorista_saida(request, parada_uuid):
    """*"Com o pet"* na ida, *"Entregue"* na volta — o serviço decide pelo sentido."""
    return _toque(request, parada_uuid, marcar_saida)


@exige_membro
@require_POST
def motorista_ninguem_em_casa(request, parada_uuid):
    """*"Ninguém em casa"* na volta (X7, T-096): o pet vai para o fim da rota como
    nova tentativa, e o pet shop vê o aviso na montagem."""
    return _toque(request, parada_uuid, marcar_ninguem_em_casa)


@exige_membro
@require_POST
def motorista_mudanca_vista(request, viagem_uuid, agendamento_uuid):
    """O motorista confirma que viu que o pet mudou de volta: ele some desta viagem."""
    membro = _membro(request)
    try:
        confirmar_mudanca(membro, viagem_uuid, agendamento_uuid)
    except ViagemTaxiDog.DoesNotExist:
        raise Http404 from None
    except ToqueRecusado as erro:
        messages.error(request, str(erro))
    return redirect("motorista_viagem", viagem_uuid=viagem_uuid)


@exige_membro
@require_POST
def motorista_atrasar(request, viagem_uuid):
    """*"Vai atrasar no trajeto?"* — registra e mostra ao pet shop; nenhuma
    mensagem ao tutor (decisão de 12/12/2026)."""
    membro = _membro(request)
    try:
        minutos = int(request.POST.get("minutos", ""))
    except ValueError:
        minutos = 0
    try:
        avisar_atraso(membro, viagem_uuid, minutos)
    except ViagemTaxiDog.DoesNotExist:
        raise Http404 from None
    except ToqueRecusado as erro:
        messages.error(request, str(erro))
    except OperationalError as erro:
        if not isinstance(erro.__cause__, DeadlockDetected):
            raise
        messages.error(request, MENSAGEM_EM_CORRIDA)
    else:
        messages.success(request, f"Atraso de +{minutos} min registrado. O pet shop vê no painel.")
    return redirect(reverse("motorista_viagem", kwargs={"viagem_uuid": viagem_uuid}))
