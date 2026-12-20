"""Cancelar, remarcar e a consulta por atraso — as telas do tutor da T-033.

`docs/arch/telas.md` §17.11.16 · `cancelamentos.md` §2, §3, §7 · `marca-identidade.md`
§6.3 · `tutor-agendamentos.html` C, C2, C3, C4, D, E, E2.

As regras moram nos serviços (§4.1): `cancelamento` (a escada, o valor, o cancelar) e
`remarcar_pelo_tutor` (as opções e o remarcar, em cima da T-027). Sem JS, como o
pedido de remarcação: escolher pet ou sugestão recarrega com a escolha na URL, e o
número da tela é sempre o da escolha que está nela (§4.18). Reserva de outro tutor é
404, igual à que não existe (§16.1).

**A ordem de toda tela de cancelar** (§2, §2.1): horários do mesmo pet shop → outros
pet shops na região → cancelar, a um toque, visualmente secundário. O botão principal
é *"Manter agendamento"*.
"""

import datetime
from urllib.parse import urlencode

from django.contrib import messages
from django.http import Http404
from django.shortcuts import redirect, render
from django.urls import reverse
from django.views.decorators.http import require_http_methods

from agendamentos.models import Origem, Reserva
from agendamentos.services.cancelamento import (
    CancelamentoInvalido,
    cancelar,
    cancelaveis,
    foi_consultada,
    numero_da_tela,
    previa,
)
from agendamentos.services.minhas_reservas import reserva_do_tutor
from agendamentos.services.pedido_remarcacao import horarios_parecidos
from agendamentos.services.remarcacao import RemarcacaoInvalida
from agendamentos.services.remarcar_pelo_tutor import opcoes, remarcar_para, situacao
from contas.acesso import exige_cliente, perfil_do_tutor
from nucleo.parametros import parametro
from nucleo.templatetags.apresentacao import dia, entre, reais
from nucleo.tempo import fuso_parede

# Quantos dias a tela de remarcar mostra na faixa de dias.
DIAS_NA_FAIXA = 14
QUANTAS_SUGESTOES = 2


def _do_tutor(request, reserva_uuid):
    perfil = perfil_do_tutor(request)
    reserva = Reserva.objects.select_related("fornecedor").filter(uuid=reserva_uuid, cliente=perfil).first()
    if reserva is None:
        raise Http404
    return perfil, reserva


def _instante(valor):
    try:
        instante = datetime.datetime.fromisoformat(valor or "")
    except ValueError:
        return None
    return instante if instante.tzinfo is not None else None


def _opcao(inicio, numero=None):
    local = inicio.astimezone(fuso_parede()).date()
    return {"inicio": inicio, "valor": inicio.isoformat(), "dia": dia(local), "data": local, "entre": entre(inicio), "numero": numero}


def _outros_pet_shops(reserva):
    """§2.2 — a busca já filtrada pelo pet e pelos serviços do primeiro pet da reserva
    (a busca filtra um pet por vez); a região é a da busca do tutor. Sem pet vivo,
    a busca sem filtro."""
    primeiro = (
        reserva.agendamentos.filter(pet__falecido_em__isnull=True)
        .select_related("pet")
        .prefetch_related("itens")
        .order_by("inicio", "id")
        .first()
    )
    if primeiro is None:
        return reverse("busca")
    parametros = [("pet", primeiro.pet.uuid), *(("servico", item.servico_id) for item in primeiro.itens.all())]
    return f"{reverse('busca')}?{urlencode(parametros)}"


def _sugestoes(reserva, situacao_):
    """As 2 sugestões do *"Antes de cancelar"* (C, E2): os horários mais parecidos
    com o combinado, dentro do limite da tardia quando ela vale."""
    if not situacao_.remarcavel or situacao_.esgotada:
        return []
    parecidos = horarios_parecidos(reserva, QUANTAS_SUGESTOES + 5)
    if situacao_.limite is not None:
        parecidos = [c for c in parecidos if c[0].astimezone(fuso_parede()).date() <= situacao_.limite]
    return [_opcao(inicio, numero) for numero, (inicio, _) in enumerate(parecidos[:QUANTAS_SUGESTOES], start=1)]


def _marcada(request, sugestoes):
    try:
        indice = int(request.GET.get("sugestao", "1")) - 1
    except ValueError:
        indice = 0
    return sugestoes[indice] if 0 <= indice < len(sugestoes) else (sugestoes[0] if sugestoes else None)


# ─── Cancelar ───


@exige_cliente
@require_http_methods(["GET", "POST"])
def cancelar_reserva(request, reserva_uuid):
    perfil, reserva = _do_tutor(request, reserva_uuid)
    detalhe = redirect("meu_agendamento", reserva_uuid=reserva.uuid)
    # Consultado sobre o atraso, recusar não é cancelar (§7.3): o caminho é o da consulta.
    if foi_consultada(reserva) and cancelaveis(reserva, recusa_por_atraso=True):
        return redirect(f"{reverse('atraso_no_atendimento', args=[reserva.uuid])}?nao=1")
    fornecedor = reserva.fornecedor
    erro = None
    if request.method == "POST":
        try:
            visto = int(request.POST.get("devolvido", ""))
        except ValueError:
            visto = None
        try:
            if visto is None:
                raise CancelamentoInvalido("Confira de novo antes de cancelar.")
            aplicada = cancelar(reserva, request.POST.getlist("pet"), ator_user=request.user, devolvido_visto=visto)
        except CancelamentoInvalido as recusa:
            erro = str(recusa)
        else:
            messages.success(request, mensagem_do_cancelado(aplicada, fornecedor))
            return detalhe

    marcados = request.GET.getlist("pet") or None
    try:
        p = previa(reserva, marcados)
    except CancelamentoInvalido as recusa:
        if marcados is None:
            messages.info(request, str(recusa))
            return detalhe
        # A escolha da URL ficou velha: volta para todos — e, sem nenhum (a outra aba
        # cancelou tudo), ao detalhe, nunca um 500 (`/code-review` da E4, A92).
        try:
            p = previa(reserva)
        except CancelamentoInvalido as recusa:
            messages.info(request, str(recusa))
            return detalhe
    situacao_ = situacao(reserva)
    sugestoes = [] if p.antes_do_pix else _sugestoes(reserva, situacao_)
    escolhidos = {str(linha.agendamento.uuid) for linha in p.escolhidos}
    possiveis = cancelaveis(reserva)
    pets = []
    for agendamento in possiveis:
        uuid = str(agendamento.uuid)
        outra = escolhidos ^ {uuid}
        linha = next((linha for linha in p.escolhidos if linha.agendamento.pk == agendamento.pk), None)
        pets.append(
            {
                "agendamento": agendamento,
                "marcado": linha is not None,
                "linha": linha or previa(reserva, [uuid]).escolhidos[0],
                # Desmarcar o último não leva a lugar nenhum: sem pet não há o que cancelar.
                "alternar": "?" + urlencode([("pet", u) for u in sorted(outra)]) if outra else None,
            }
        )
    contexto = {
        "r": reserva_do_tutor(perfil, reserva.uuid),
        "f": fornecedor,
        "p": p,
        "pets": pets,
        "pets_escolhidos": [linha.agendamento.pet for linha in p.escolhidos],
        "todos": len(escolhidos) == len(possiveis),
        "numero_da_tela": numero_da_tela(p),
        "sugestoes": sugestoes,
        "marcada": _marcada(request, sugestoes),
        "query_dos_pets": urlencode([("pet", u) for u in sorted(escolhidos)]) if marcados else "",
        "situacao": situacao_,
        "outros_pet_shops": _outros_pet_shops(reserva),
        "horas_sem_custo": parametro("CANCELAMENTO_SEM_CUSTO_HORAS"),
        "erro": erro,
    }
    return render(request, "agendamentos/cancelar.html", contexto, status=409 if erro else 200)


def mensagem_do_cancelado(aplicada, fornecedor):
    """O aviso depois do toque, com o valor aplicado — também o do *"Cancelar com
    estorno integral"* do pedido de remarcação (T-095)."""
    if aplicada.antes_do_pix:
        return (
            "Agendamento cancelado, sem custo. Se você já fez o Pix, "
            f"o {fornecedor.nome} devolve o valor em até 24 horas."
        )
    if aplicada.devolvido_centavos:
        return (
            f"Agendamento cancelado. O {fornecedor.nome} devolve {reais(aplicada.devolvido_centavos)} pelo Pix, "
            "em até 24 horas. Se não chegar, fale com o pet shop."
        )
    return "Agendamento cancelado."


# ─── Remarcar ───


@exige_cliente
@require_http_methods(["GET", "POST"])
def remarcar_reserva(request, reserva_uuid):
    perfil, reserva = _do_tutor(request, reserva_uuid)
    detalhe = redirect("meu_agendamento", reserva_uuid=reserva.uuid)
    # Consultado sobre o atraso, remarcar é o da consulta, sem custo (§7.3) — também
    # para a aba aberta antes da pergunta (`/code-review` da E4, A97; a corrida no
    # mesmo instante é o G147 (a)).
    if foi_consultada(reserva) and cancelaveis(reserva, recusa_por_atraso=True):
        return redirect(f"{reverse('atraso_no_atendimento', args=[reserva.uuid])}?nao=1")
    situacao_ = situacao(reserva)
    if not situacao_.remarcavel:
        messages.info(request, situacao_.motivo)
        return detalhe
    erro = None
    if request.method == "POST":
        inicio = _instante(request.POST.get("inicio"))
        if inicio is None:
            erro = "Escolha um horário."
        else:
            try:
                remarcar_para(reserva, inicio, ator_user=request.user)
            except RemarcacaoInvalida as recusa:
                erro = str(recusa)
                situacao_ = situacao(reserva)
            else:
                messages.success(request, f"Remarcado para {dia(inicio.astimezone(fuso_parede()).date())}, {entre(inicio)}.")
                return detalhe

    livres = [_opcao(inicio) for inicio, _ in opcoes(reserva, situacao_)]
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
    }
    return render(request, "agendamentos/remarcar.html", contexto, status=409 if erro else 200)


# ─── A consulta por atraso ───


@exige_cliente
@require_http_methods(["GET", "POST"])
def atraso_no_atendimento(request, reserva_uuid):
    """E (*"Consigo aguardar"* · *"Não consigo"*) e E2 (`?nao=1`: remarcar, outros pet
    shops ou cancelar, sem custo). Só para a reserva consultada (T-089) que ainda tem
    pet esperando o atendimento."""
    perfil, reserva = _do_tutor(request, reserva_uuid)
    detalhe = redirect("meu_agendamento", reserva_uuid=reserva.uuid)
    pendentes = cancelaveis(reserva, recusa_por_atraso=True)
    if not (foi_consultada(reserva) and pendentes):
        messages.info(request, "Não há consulta de atraso aberta para este agendamento.")
        return detalhe
    fornecedor = reserva.fornecedor
    erro = None
    if request.method == "POST":
        acao = request.POST.get("acao")
        if acao == "aguardar":
            messages.success(request, "Combinado. Seu agendamento continua valendo.")
            return detalhe
        if acao == "remarcar":
            inicio = _instante(request.POST.get("inicio"))
            try:
                if inicio is None:
                    raise RemarcacaoInvalida("Escolha um horário.")
                remarcar_para(reserva, inicio, ator_user=request.user, origem=Origem.FORNECEDOR)
            except RemarcacaoInvalida as recusa:
                erro = str(recusa)
            else:
                messages.success(request, f"Remarcado para {dia(inicio.astimezone(fuso_parede()).date())}, {entre(inicio)}. Sem custo.")
                return detalhe
        elif acao == "cancelar":
            try:
                visto = int(request.POST.get("devolvido", ""))
            except ValueError:
                visto = None
            try:
                if visto is None:
                    raise CancelamentoInvalido("Confira de novo antes de cancelar.")
                aplicada = cancelar(
                    reserva, None, ator_user=request.user, devolvido_visto=visto, recusa_por_atraso=True
                )
            except CancelamentoInvalido as recusa:
                erro = str(recusa)
            else:
                messages.success(request, mensagem_do_cancelado(aplicada, fornecedor))
                return detalhe
    nao_consigo = request.GET.get("nao") == "1" or request.method == "POST"
    try:
        p = previa(reserva, None, recusa_por_atraso=True)
    except CancelamentoInvalido as recusa:
        # A outra aba (ou o pet shop) já cancelou, ou o atendimento começou, entre a
        # conferência do topo e aqui: o detalhe, nunca um 500 (`/code-review` da E4, A92).
        messages.info(request, str(recusa))
        return detalhe
    situacao_ = situacao(reserva, origem=Origem.FORNECEDOR)
    sugestoes = _sugestoes(reserva, situacao_) if nao_consigo else []
    primeiro = pendentes[0]
    previsto = primeiro.inicio_previsto if primeiro.inicio_previsto and primeiro.inicio_previsto > primeiro.inicio else None
    contexto = {
        "r": reserva_do_tutor(perfil, reserva.uuid),
        "f": fornecedor,
        "reserva": reserva,
        "p": p,
        "pets": [a.pet for a in pendentes],
        "combinado": primeiro.inicio,
        "previsto": previsto,
        "nao_consigo": nao_consigo,
        "sugestoes": sugestoes,
        "marcada": _marcada(request, sugestoes),
        "numero_da_tela": numero_da_tela(p),
        "outros_pet_shops": _outros_pet_shops(reserva),
        "erro": erro,
    }
    return render(request, "agendamentos/atraso.html", contexto, status=409 if erro else 200)
