"""Painel da equipe — `docs/arch/telas.md` §17.11.18 (T-065).

Só leitura, desktop e tablet. A porta é `exige_superusuario` (superusuário); os
números vêm de `agendamentos.services.painel_equipe`, e a view só escolhe o
período e desenha.
"""

import uuid
from urllib.parse import urlencode

from django.core.paginator import Paginator
from django.http import Http404
from django.shortcuts import render
from django.views.decorators.cache import never_cache
from django.urls import reverse

from agendamentos.services import backoffice, clientes_da_equipe
from agendamentos.services import painel_equipe as painel
from contas.acesso import exige_superusuario
from fornecedores.models import Fornecedor
from notificacoes import log_da_equipe
from nucleo import worker
from nucleo.parametros import parametro
from nucleo.tempo import agora


MENSAGENS_POR_PAGINA = 50


def _periodo(request, nome):
    """`?clientes=30` → 30. Fora de "7 · 30" (ou ausente) é o padrão — URL
    editada à mão não vira 500 nem período que a tela não oferece."""
    valor = request.GET.get(nome, "")
    return int(valor) if valor.isdigit() and int(valor) in painel.PERIODOS_DIAS else painel.PERIODOS_DIAS[0]


def _seletor(request, nome, escolhido):
    """As duas opções do seletor "7 dias · 30 dias", cada uma com a URL que troca
    só o próprio parâmetro e guarda os outros (Clientes e Demanda na visão geral)."""
    opcoes = []
    for dias in painel.PERIODOS_DIAS:
        parametros = request.GET.copy()
        parametros[nome] = dias
        opcoes.append({"dias": dias, "url": f"?{parametros.urlencode()}", "escolhido": dias == escolhido})
    return opcoes


def _contexto(aba, **extra):
    return {
        "aba": aba,
        "atualizado_em": agora(),
        "ainda_nao_disponivel": painel.AINDA_NAO_DISPONIVEL,
        "prazo_pix": parametro("PIX_PRAZO_MINUTOS"),
        # T-072 (P7): as abas das ações levam a contagem do que espera a equipe.
        "contagens": backoffice.contagens(),
        **extra,
    }


def _admin_de_hoje(dia):
    """"Ver reservas de hoje" → os agendamentos do dia no Admin, pelo
    `date_hierarchy` do `AgendamentoAdmin` (dia de parede: o Admin filtra no
    fuso local com `USE_TZ`)."""
    url = reverse("admin:agendamentos_agendamento_changelist")
    return f"{url}?{urlencode({'inicio__day': dia.day, 'inicio__month': dia.month, 'inicio__year': dia.year})}"


@exige_superusuario
def visao_geral(request):
    """P1/P2 · T1 — os seis blocos."""
    momento = agora()
    dias_clientes = _periodo(request, "clientes")
    dias_demanda = _periodo(request, "demanda")
    hoje = painel.hoje(momento)
    contexto = _contexto(
        "visao_geral",
        hoje=hoje,
        admin_hoje=_admin_de_hoje(hoje.dia),
        fornecedores_ativos=painel.fornecedores_ativos(),
        clientes=painel.clientes(dias_clientes, momento),
        seletor_clientes=_seletor(request, "clientes", dias_clientes),
        demanda=painel.demanda(dias_demanda, momento),
        dias_demanda=dias_demanda,
        seletor_demanda=_seletor(request, "demanda", dias_demanda),
        # T-072 (P7): os três blocos com ação, no topo.
        em_analise=backoffice.cadastros_em_analise(),
        pendentes=backoffice.mudancas_pendentes(),
        pausados=backoffice.fornecedores_por_status(Fornecedor.Status.PAUSADO),
        # G120 — "Mensagens simuladas" e "Saúde".
        mensagens=log_da_equipe.mensagens_de_hoje(),
        admin_falhas=reverse("admin:django_q_failure_changelist"),
        **_saude_e_faltas(momento),
    )
    return render(request, "equipe/visao_geral.html", contexto)


def _saude_e_faltas(momento):
    """O estado do worker e as mensagens que ficaram sem registro. Onde o worker nunca
    rodou nem deveria (G83), nenhuma mensagem é devida pelo motor: `None`, não zero."""
    saude = worker.saude()
    acompanha = saude.esperado or saude.ultimo_sinal is not None
    return {"saude": saude, "sem_registro": log_da_equipe.sem_registro(momento) if acompanha else None}


@exige_superusuario
def pix(request):
    """P3 · T2 — Pix aguardando confirmação, a que expira primeiro no topo."""
    return render(request, "equipe/pix.html", _contexto("hoje", pix=painel.pix_aguardando()))


@never_cache
@exige_superusuario
def clientes(request):
    """P5 · T4 — uma linha por tutor e pet shop. Com `?q=`, a busca por nome ou
    telefone (P18, T-073), que leva à ficha do cliente."""
    termo = request.GET.get("q")
    if termo is not None:
        contexto = _contexto("clientes", busca=clientes_da_equipe.buscar(termo))
        return render(request, "equipe/clientes_busca.html", contexto)
    dias = _periodo(request, "dias")
    contexto = _contexto("clientes", clientes=painel.clientes(dias), seletor=_seletor(request, "dias", dias))
    return render(request, "equipe/clientes.html", contexto)


@exige_superusuario
def demanda(request):
    """Demanda por dia: cidade e quantidade (nota do mock: "Demanda: região e
    quantidade por dia")."""
    dias = _periodo(request, "dias")
    contexto = _contexto(
        "demanda", periodo=dias, por_dia=painel.demanda_por_dia(dias), seletor=_seletor(request, "dias", dias)
    )
    return render(request, "equipe/demanda.html", contexto)


@never_cache
@exige_superusuario
def mensagens(request):
    """P6 · T5 — o log do motor, a mais recente no topo. Com `?reserva=`, a sequência
    inteira daquela reserva."""
    reserva_uuid = None
    if "reserva" in request.GET:
        try:
            reserva_uuid = uuid.UUID(request.GET["reserva"])
        except ValueError as erro:
            raise Http404 from erro
    pagina = Paginator(log_da_equipe.log(reserva_uuid), MENSAGENS_POR_PAGINA).get_page(request.GET.get("pagina"))
    extra = _saude_e_faltas(agora())
    faltas = extra["sem_registro"].linhas if extra["sem_registro"] else []
    if reserva_uuid:
        faltas = [linha for linha in faltas if linha.reserva.uuid == reserva_uuid]
    contexto = _contexto(
        "mensagens",
        pagina=pagina,
        linhas=log_da_equipe.linhas(pagina),
        reserva_uuid=reserva_uuid,
        faltas=faltas,
        **extra,
    )
    return render(request, "equipe/mensagens.html", contexto)
