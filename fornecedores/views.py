"""Painel do pet shop — a agenda do dia (C6, T-017, `docs/arch/telas.md` §17.11.5,
§17.11.12). A leitura e as duas ações moram em `agendamentos.services`; a view só
escolhe o dia e o recurso e desenha (§4.1)."""

import datetime
import uuid

from django.contrib import messages
from django.core.exceptions import PermissionDenied
from django.db import OperationalError
from django.http import Http404
from django.shortcuts import redirect, render
from django.urls import reverse
from django.views.decorators.http import require_GET, require_http_methods, require_POST
from psycopg.errors import DeadlockDetected

from agendamentos.models import Agendamento, EquipeVan, Reserva
from agendamentos.services.agenda_do_dia import agenda_do_dia as montar_agenda
from agendamentos.services.atendimento_em_aberto import dias_em_aberto
from agendamentos.services.consulta_de_atraso import SemPermissao, consultar_a_mao, liberar_para_o_operador
from agendamentos.services.deslize_da_fila import (
    AJUSTES_DE_TRAJETO,
    AjusteRecusado,
    atrasar_trajeto,
    ligar_transito,
)
from agendamentos.services.equipe_da_van import EquipeRecusada, informar_equipe
from agendamentos.services.eventos import TransicaoInvalida
from agendamentos.services.devolucao_pix import cartao as cartao_de_devolucao
from agendamentos.services.fila_do_dia import (
    AcaoRecusada,
    comecar_atendimento,
    concluir_atendimento,
    declarar_nao_comparecimento,
    ler_peso,
    marcar_chegada,
    remanejar_na_fila,
)
from agendamentos.services.pix_do_fornecedor import (
    PixRecusado,
    SoODono,
    cancelar_por_falta_de_pagamento,
    receber_pix,
)
from contas.acesso import aceite_do_dono, exige_membro
from contas.models import Membro
from nucleo.parametros import parametro
from nucleo.tempo import agora, hoje_parede, hora_parede
from fornecedores.cadastro import motivo_da_pausa
from fornecedores.models import Fornecedor, Profissional, Van
from nucleo.contato import contato_da_equipe
from nucleo.templatetags.apresentacao import com_de, nomes_com_de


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
    dono = membro.papel == Membro.Papel.DONO
    unidades = []
    for agenda in montar_agenda(membro, dia):
        # Recurso de outra unidade (ou de outra empresa) não casa com nenhum desta:
        # a unidade fica em "Todas", nunca vazia por um filtro que não é dela.
        escolhido = next((r for r in agenda.recursos if str(r.uuid) == recurso), None)
        cartoes = agenda.do_recurso(escolhido) if escolhido else agenda.cartoes
        unidade = {
            "agenda": agenda,
            "escolhido": escolhido,
            "cartoes": cartoes,
            # T-094 — a lista do celular: os cartões e a viagem de quem atende e dirige.
            "itens": agenda.itens(escolhido),
            "avisos": agenda.avisos_do(cartoes),
            # T-035, T-073 — o cartão "Devolver pelo Pix" (V1–V8): todo Pix a devolver
            # da unidade, só do dono (vazio para o OPERADOR).
            "devolucoes": cartao_de_devolucao(membro, agenda.fornecedor),
            # G142 — o que ficou em aberto depois do dia: só o dono, só na agenda de hoje.
            "em_aberto": dias_em_aberto(membro, agenda.fornecedor) if dono and dia == hoje_parede() else [],
            # T-072 — "Pausado · sem reservas novas" (`cadastro-fornecedor.html` 22),
            # só para o dono: o motivo é para ele, e a agenda segue igual (D18).
            "pausado": dono and agenda.fornecedor.status == Fornecedor.Status.PAUSADO,
        }
        if unidade["pausado"]:
            unidade["motivo_da_pausa"] = motivo_da_pausa(agenda.fornecedor)
        if escolhido and agenda.movel:
            # Os controles do trajeto (§7.1) são da van escolhida, só no dia de hoje.
            unidade["transito_ligado"] = escolhido.pk in agenda.transito
            unidade["proximo"] = agenda.proximo_do_recurso(escolhido)
            # T-090 — a equipe da van escolhida no topo da fila (F12, F14, F17).
            unidade["equipe"] = agenda.equipe_da(escolhido)
        unidades.append(unidade)
    hoje = hoje_parede()
    return render(
        request,
        "painel/agenda_do_dia.html",
        {
            "unidades": unidades,
            "dono": dono,
            "contato_da_equipe": contato_da_equipe(),
            "dia": dia,
            "hoje": dia == hoje,
            # T-035 — "Fechar este dia" (§17.11.19 item 32): só o dono, nunca em dia passado.
            "pode_fechar_o_dia": membro.papel == Membro.Papel.DONO and dia >= hoje,
            "dia_anterior": (dia - datetime.timedelta(days=1)).isoformat(),
            "dia_seguinte": (dia + datetime.timedelta(days=1)).isoformat(),
            "atualizado_em": agora(),
            "recurso": recurso,
            "registro_tecnico_max": parametro("REGISTRO_TECNICO_MAX_CARACTERES"),
            "ajustes_de_trajeto": AJUSTES_DE_TRAJETO,
            "operador_consulta_atraso": membro.empresa.operador_consulta_atraso,
            "aviso_em": _duracao(parametro("ATRASO_AVISO_PAINEL_MINUTOS")),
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


MENSAGEM_PIX_EM_CORRIDA = "Outra ação mudou esta reserva agora. Confira a agenda e tente de novo."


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
    except OperationalError as erro:
        # G111 (b), §10.6 — o deadlock com outra ação na mesma reserva: o Postgres
        # desfez esta, nada mudou, e o dono tenta de novo. Outro OperationalError
        # é falha de verdade e sobe (§4.23).
        if not isinstance(erro.__cause__, DeadlockDetected):
            raise
        messages.error(request, MENSAGEM_PIX_EM_CORRIDA)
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


# ─── a fila do dia (T-025, `docs/arch/telas.md` §17.11.12 · `fila-do-dia.html`) ───
# Dono e `OPERADOR` fazem o mesmo (sem personalizar pela pessoa logada); o escopo
# é o da empresa (§16.1): agendamento de outra empresa é 404.


def _acao_da_fila(request, acao, aviso):
    try:
        agendamento = acao()
    except (Agendamento.DoesNotExist, Van.DoesNotExist, Profissional.DoesNotExist):
        raise Http404 from None
    except (AcaoRecusada, TransicaoInvalida) as erro:
        # Outro aparelho andou a fila no meio (dois tablets no balcão): a
        # mensagem do serviço, nunca um 500 (§10.6).
        messages.error(request, str(erro))
    else:
        messages.success(request, aviso(agendamento))
    return redirect(_voltar(request))


@require_POST
@exige_membro
def fila_chegou(request, agendamento_uuid):
    membro = _membro(request.user)
    return _acao_da_fila(
        request,
        lambda: marcar_chegada(membro, agendamento_uuid),
        lambda ag: f"Chegada {com_de(ag.pet)} marcada às {hora_parede(ag.chegada_real)}.",
    )


@require_POST
@exige_membro
def fila_comecar(request, agendamento_uuid):
    membro = _membro(request.user)
    return _acao_da_fila(
        request,
        lambda: comecar_atendimento(membro, agendamento_uuid),
        lambda ag: f"Banho {com_de(ag.pet)} começou às {hora_parede(ag.inicio_real)}.",
    )


@require_POST
@exige_membro
def fila_concluir(request, agendamento_uuid):
    """F2 — os dois campos são opcionais; peso ilegível volta com a mensagem."""
    membro = _membro(request.user)

    def concluir():
        return concluir_atendimento(
            membro,
            agendamento_uuid,
            peso_kg=ler_peso(request.POST.get("peso_kg", "")),
            registro_tecnico=request.POST.get("registro_tecnico", ""),
        )

    return _acao_da_fila(request, concluir, lambda ag: f"Atendimento {com_de(ag.pet)} concluído.")


@require_POST
@exige_membro
def fila_nao_compareceu(request, agendamento_uuid):
    """F3 — o prazo se confere de novo no serviço, com a linha travada."""
    membro = _membro(request.user)
    return _acao_da_fila(
        request,
        lambda: declarar_nao_comparecimento(membro, agendamento_uuid),
        lambda ag: f"Não comparecimento {com_de(ag.pet)} registrado.",
    )


@require_POST
@exige_membro
def fila_remanejar(request, agendamento_uuid):
    """F5 — o recurso escolhido vem do formulário, sempre dentro do escopo do membro."""
    membro = _membro(request.user)
    recurso_uuid = request.POST.get("recurso", "")
    try:
        uuid.UUID(recurso_uuid)
    except ValueError:
        messages.error(request, "Escolha para quem vai o atendimento.")
        return redirect(_voltar(request))

    def aviso(ag):
        return f"Atendimento {com_de(ag.pet)} agora com {ag.van or ag.profissional}."

    return _acao_da_fila(request, lambda: remanejar_na_fila(membro, agendamento_uuid, recurso_uuid), aviso)


# ─── o deslize da fila (T-026, `marca-identidade.md` §7.1 · `fila-do-dia.html` F1) ───
# Os dois controles falam da VAN, nunca de quem está logado (§17.11.12).


@require_POST
@exige_membro
def fila_transito(request, van_uuid):
    """*"Trânsito pesado hoje"* — liga ou desliga para a van, só no dia de hoje."""
    membro = _membro(request.user)
    ligado = request.POST.get("ligado") == "1"
    try:
        van = ligar_transito(membro, van_uuid, ligado)
    except Van.DoesNotExist:
        raise Http404 from None
    if ligado:
        messages.success(request, f"Trânsito pesado ligado para a {van} até a meia-noite.")
    else:
        messages.success(request, f"Trânsito pesado desligado para a {van}.")
    return redirect(_voltar(request))


@require_POST
@exige_membro
def fila_atrasar(request, van_uuid):
    """*"Vai atrasar no trajeto?"* — +15, +30 ou +45 min na previsão do próximo
    cliente da van; o combinado não muda."""
    membro = _membro(request.user)
    try:
        minutos = int(request.POST.get("minutos", ""))
    except ValueError:
        minutos = 0

    try:
        agendamento = atrasar_trajeto(membro, van_uuid, minutos)
    except Van.DoesNotExist:
        raise Http404 from None
    except AjusteRecusado as erro:
        messages.error(request, str(erro))
    else:
        previsao = hora_parede(agendamento.inicio_previsto)
        messages.success(request, f"Previsão {com_de(agendamento.pet)} agora às {previsao}.")
    return redirect(_voltar(request))


# ─── a equipe da van no dia (T-090, `fila-do-dia.html` F12–F22) ───
# Só Pet Móvel. Dono e `OPERADOR` fazem o mesmo, inclusive corrigir um dia que já
# passou (G134): o registro guarda quem foi. Van de outra empresa é 404 (§16.1).


@require_POST
@exige_membro
def fila_equipe(request, van_uuid):
    """Informar (F13), trocar a partir de um atendimento (F15) e corrigir um dia
    passado (F16) são o mesmo formulário: quem dirige, quem atende e, quando a
    van já tem equipe, a partir de qual atendimento. *"Mesma equipe"* (F12) manda
    as duas pessoas da última equipe, sem atendimento."""
    membro = _membro(request.user)
    try:
        dia = datetime.date.fromisoformat(request.POST.get("dia", ""))
    except ValueError:
        # Um dia ilegível nunca vira "hoje" em silêncio: a correção de ontem
        # cairia na equipe de hoje (achado do `revisor-de-agenda`).
        messages.error(request, "Não deu para saber o dia. Abra a agenda de novo e tente outra vez.")
        return redirect(_voltar(request))
    try:
        equipe = informar_equipe(
            membro,
            van_uuid,
            dia,
            request.POST.get("motorista", ""),
            request.POST.get("atende", ""),
            request.POST.get("a_partir_de", "") or None,
        )
    except Van.DoesNotExist:
        raise Http404 from None
    except EquipeRecusada as erro:
        messages.error(request, str(erro))
    else:
        if dia < hoje_parede() and EquipeVan.objects.filter(van=equipe.van, data=dia, id__lt=equipe.id).exists():
            messages.success(request, f"Equipe da {equipe.van} corrigida. Fica registrado quem corrigiu e a equipe de antes.")
        elif equipe.a_partir_de is not None:
            messages.success(request, f"Equipe da {equipe.van} trocada a partir {com_de(equipe.a_partir_de.pet)}.")
        else:
            messages.success(request, f"Equipe da {equipe.van} salva.")
    return redirect(_voltar(request))


# ─── a consulta de atraso à mão (T-089, `cancelamentos.md` §7.5) ───


@require_POST
@exige_membro
def fila_consultar(request, agendamento_uuid):
    """*"Perguntar ao tutor"* — a mesma consulta da 1h30, antes dela. O `OPERADOR`
    sem a liberação do dono leva 403; agendamento de outra empresa, 404."""
    membro = _membro(request.user)
    try:
        agendamento = consultar_a_mao(membro, agendamento_uuid)
    except SemPermissao:
        raise PermissionDenied from None
    except Agendamento.DoesNotExist:
        raise Http404 from None
    except AcaoRecusada as erro:
        messages.error(request, str(erro))
    except OperationalError as erro:
        # §10.6, §10.7 — o deadlock com outra ação na mesma reserva: nada mudou, e
        # a equipe tenta de novo. Outro OperationalError sobe (§4.23).
        if not isinstance(erro.__cause__, DeadlockDetected):
            raise
        messages.error(request, MENSAGEM_PIX_EM_CORRIDA)
    else:
        messages.success(request, f"Pergunta enviada ao tutor {com_de(agendamento.pet)}.")
    return redirect(_voltar(request))


@require_http_methods(["GET", "POST"])
@exige_membro
@aceite_do_dono
def configuracoes(request):
    """As configurações do dono — por ora, só a liberação da consulta de atraso
    para o `OPERADOR` (§7.5). O `OPERADOR` leva 403. A empresa é sempre a do
    membro logado, nunca um id da requisição (§16.1)."""
    membro = _membro(request.user)
    if membro.papel != Membro.Papel.DONO:
        raise PermissionDenied
    if request.method == "POST":
        empresa = liberar_para_o_operador(membro, request.POST.get("ligado") == "1")
        if empresa.operador_consulta_atraso:
            messages.success(request, "Pronto. O operador também pode perguntar ao tutor sobre o atraso.")
        else:
            messages.success(request, "Pronto. Só o dono pergunta ao tutor sobre o atraso.")
        return redirect("configuracoes")
    return render(
        request,
        "painel/configuracoes.html",
        {
            "empresa": membro.empresa,
            "ligado": membro.empresa.operador_consulta_atraso,
            "consulta_em": _duracao(parametro("ATRASO_CONSULTA_MINUTOS")),
        },
    )


def _duracao(minutos):
    """90 → "1h30" · 60 → "1h" · 45 → "45 min" — o jeito da tela dizer o limite."""
    horas, resto = divmod(minutos, 60)
    if not horas:
        return f"{resto} min"
    return f"{horas}h{resto:02d}" if resto else f"{horas}h"
