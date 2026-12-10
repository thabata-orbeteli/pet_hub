"""Painel do pet shop — a agenda do dia (C6, T-017, `docs/arch/telas.md` §17.11.5,
§17.11.12). A leitura e as duas ações moram em `agendamentos.services`; a view só
escolhe o dia e o recurso e desenha (§4.1)."""

import datetime

from django.contrib import messages
from django.core.exceptions import PermissionDenied
from django.http import Http404
from django.shortcuts import redirect, render
from django.urls import reverse
from django.views.decorators.http import require_GET, require_POST

from agendamentos.models import Reserva
from agendamentos.services.agenda_do_dia import agenda_do_dia as montar_agenda
from agendamentos.services.eventos import TransicaoInvalida
from agendamentos.services.pix_do_fornecedor import (
    PixRecusado,
    SoODono,
    cancelar_por_falta_de_pagamento,
    receber_pix,
)
from contas.acesso import exige_membro
from contas.models import Membro
from nucleo.tempo import agora, hoje_parede, hora_parede
from nucleo.templatetags.apresentacao import nomes_com_de


def _membro(user):
    """O vínculo do usuário. Um login em duas empresas não existe no piloto
    (`Membro` é único por usuário e empresa, e o seletor de unidade é step 2,
    `roadmap.md` §8.19): vale o primeiro, por cadastro."""
    return Membro.objects.select_related("empresa", "user").filter(user=user).order_by("id").first()


def _dia(request):
    """`?dia=2026-09-17` → a data; ausente ou inválido é hoje (de parede, §4.3) —
    URL editada à mão não vira 500."""
    try:
        return datetime.date.fromisoformat(request.GET.get("dia", ""))
    except ValueError:
        return hoje_parede()


@require_GET
@exige_membro
def agenda_do_dia(request):
    """C6 — atualiza sozinha a cada 60 s (o template pede de novo esta URL e troca
    só a agenda); o filtro por recurso é `?recurso=<uuid>`, guardado no aparelho."""
    membro = _membro(request.user)
    dia = _dia(request)
    recurso = request.GET.get("recurso", "")
    unidades = []
    for agenda in montar_agenda(membro, dia):
        # Recurso de outra unidade (ou de outra empresa) não casa com nenhum desta:
        # a unidade fica em "Todas", nunca vazia por um filtro que não é dela.
        escolhido = next((r for r in agenda.recursos if str(r.uuid) == recurso), None)
        cartoes = agenda.do_recurso(escolhido) if escolhido else agenda.cartoes
        unidades.append({"agenda": agenda, "escolhido": escolhido, "cartoes": cartoes})
    hoje = hoje_parede()
    return render(
        request,
        "painel/agenda_do_dia.html",
        {
            "unidades": unidades,
            "dono": membro.papel == Membro.Papel.DONO,
            "dia": dia,
            "hoje": dia == hoje,
            "dia_anterior": (dia - datetime.timedelta(days=1)).isoformat(),
            "dia_seguinte": (dia + datetime.timedelta(days=1)).isoformat(),
            "atualizado_em": agora(),
            "recurso": recurso,
        },
    )


def _voltar(request):
    """De volta à agenda no mesmo dia — o `dia` vem do formulário e só entra se
    for uma data (nunca um redirecionamento aberto)."""
    url = reverse("agenda_do_dia")
    try:
        return f"{url}?dia={datetime.date.fromisoformat(request.POST.get('dia', '')).isoformat()}"
    except ValueError:
        return url


def _acao_do_pix(request, reserva_uuid, acao, aviso):
    membro = _membro(request.user)
    try:
        agendamentos = acao(membro, reserva_uuid)
    except SoODono:
        raise PermissionDenied from None
    except Reserva.DoesNotExist:
        raise Http404 from None
    except PixRecusado as erro:
        messages.error(request, str(erro))
    except TransicaoInvalida:
        # Outro caminho mudou o status no meio (o Admin hoje; a T-033 e a T-067
        # adiante): a reserva já não aguarda o Pix — §10.6, nunca um 500.
        messages.error(request, "Esta reserva não está mais aguardando o Pix.")
    else:
        messages.success(request, aviso(agendamentos))
    return redirect(_voltar(request))


@require_POST
@exige_membro
def recebi_o_pix(request, reserva_uuid):
    """D1, D2 — sem desfazer; a confirmação com o valor vem antes, na tela."""
    return _acao_do_pix(request, reserva_uuid, receber_pix, lambda ags: f"Pix {_de(ags)} confirmado.")


@require_POST
@exige_membro
def cancelar_falta_de_pagamento(request, reserva_uuid):
    """D3, D4 — a reserva sai da agenda e o horário volta a ficar livre."""

    def aviso(agendamentos):
        horario = hora_parede(min(a.inicio for a in agendamentos))
        return f"Reserva {_de(agendamentos)} cancelada. O horário das {horario} está livre."

    return _acao_do_pix(request, reserva_uuid, cancelar_por_falta_de_pagamento, aviso)


def _de(agendamentos):
    """"da Lulu" · "do Thor e da Mel" — cada pet com o "de" do próprio artigo
    (`marca-identidade.md` §5.2.1; `agenda-do-dia.html` D5)."""
    return nomes_com_de([agendamento.pet for agendamento in agendamentos])
