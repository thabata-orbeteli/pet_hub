"""Fechar o dia, a página do fechamento, *"Devolvi o Pix"*, Minha confiabilidade e o
*"Escolher outro horário"* do tutor — as telas da T-035.

`docs/arch/telas.md` §17.11.17 · `cancelamentos.md` §5, §8 · `notificacoes.md` §10 · mock
`painel-fechar-relatorio-confiabilidade.html` (Qa–Qc, Q2a–Q2c, Sa–Sc, S2). As regras
moram nos serviços `fechamento` e `confiabilidade` (§4.1); aqui se lê o formulário,
chama e desenha. Sem JS, como a T-033: o período escolhido vai na URL, e o POST leva o
que a tela mostrou (§4.18).

**Só o dono** (§16.2, §17.11.19 item 32): o `OPERADOR` leva 403 em todas as telas do
painel daqui, e o atalho *"Fechar este dia"* nem aparece para ele. Fechamento de outra
empresa é 404 (§16.1). Do lado do tutor, reserva de outro tutor também é 404.
"""

import datetime
import uuid

from django.contrib import messages
from django.core.exceptions import PermissionDenied
from django.http import Http404
from django.shortcuts import redirect, render
from django.urls import reverse
from django.views.decorators.http import require_http_methods, require_POST

from agendamentos.models import FechamentoAgenda, MotivoCancelamento
from agendamentos.services import devolucao_pix
from agendamentos.services import fechamento as servico
from agendamentos.services import pagina_do_fechamento
from agendamentos.services.confiabilidade import PERIODOS, confiabilidade
from agendamentos.services.minhas_reservas import reserva_do_tutor
from agendamentos.services.pix_do_fornecedor import SoODono
from agendamentos.services.remarcacao import RemarcacaoInvalida
from agendamentos.services.reserva import ErroDeReserva
from agendamentos.services.vagas_e_horarios import MOTIVO_MAX, grade_de_horarios, hora_curta
from contas.acesso import aceite_do_dono, exige_cliente, exige_membro, perfil_do_tutor, unidade_do_dono
from contas.models import Membro
from fornecedores.models import Fornecedor
from nucleo.parametros import parametro
from nucleo.templatetags.apresentacao import dia, entre, reais
from nucleo.tempo import agora, fuso_parede, hoje_parede

# Quantos dias a tela de escolher outro horário mostra na faixa de dias.
DIAS_NA_FAIXA = 14


def _membro(request):
    return Membro.objects.select_related("empresa", "user").filter(user=request.user).order_by("id").first()


def _data(valor):
    try:
        return datetime.date.fromisoformat(valor or "")
    except ValueError:
        return None


def _hora(valor):
    try:
        hora = datetime.time.fromisoformat(valor or "")
    except ValueError:
        return None
    return hora if hora in grade_de_horarios() else None


# ─── Fechar o dia ───


@require_http_methods(["GET", "POST"])
@exige_membro
def fechar_o_dia(request):
    """Qa–Qc, Q2a–Q2c. `?dia=` (padrão: hoje), `?periodo=1&de=&ate=` para *"Escolher
    período"*. O POST leva os pets e o *"devolver R$ X"* da tela."""
    fornecedor = unidade_do_dono(request)
    membro = _membro(request)
    dados = request.POST if request.method == "POST" else request.GET
    data = _data(dados.get("dia")) or hoje_parede()
    escolher = dados.get("periodo") == "1"
    de = _hora(dados.get("de")) if escolher else None
    ate = _hora(dados.get("ate")) if escolher else None
    motivo = request.POST.get("motivo", "")
    motivo_texto = request.POST.get("motivo_texto", "")
    erro = None
    if request.method == "POST":
        try:
            if escolher and (de is None or ate is None):
                raise servico.FechamentoInvalido(servico.MENSAGEM_PERIODO)
            try:
                devolver = int(request.POST.get("devolver", ""))
            except ValueError:
                raise servico.FechamentoInvalido(servico.MENSAGEM_MUDOU) from None
            fechamento = servico.fechar_o_dia(
                membro,
                fornecedor,
                data,
                de=de,
                ate=ate,
                motivo=motivo,
                motivo_texto=motivo_texto,
                vistos=request.POST.getlist("pet"),
                devolver_visto=devolver,
            )
        except SoODono:
            raise PermissionDenied from None
        except Fornecedor.DoesNotExist:
            raise Http404 from None
        except servico.FechamentoInvalido as recusa:
            erro = str(recusa)
        else:
            # Q3b (Thábata, 14/12/2026, G136 (c)): no MVP a mensagem é simulada — o
            # tutor vê o cancelamento ao abrir o app. Nunca "avisados" até o G2.
            n = fechamento.reservas.count()
            vao = "1 cliente vai" if n == 1 else f"{n} clientes vão"
            messages.success(request, f"Agenda fechada. {vao} ver o aviso no app.")
            return redirect("fechamento", fechamento_uuid=fechamento.uuid)

    lista = None
    aviso = None
    if escolher and (de is None or ate is None):
        aviso = "Escolha de que horas a que horas."
    else:
        try:
            lista = servico.atingidos(fornecedor, data, de, ate)
        except servico.FechamentoInvalido as recusa:
            aviso = str(recusa)
    contexto = {
        "fornecedor": fornecedor,
        "movel": fornecedor.tipo == Fornecedor.Tipo.MOVEL,
        "data": data,
        "escolher": escolher,
        "de": de,
        "ate": ate,
        "valor_de": de.strftime("%H:%M") if de else "",
        "valor_ate": ate.strftime("%H:%M") if ate else "",
        "grade": [(h.strftime("%H:%M"), hora_curta(h)) for h in grade_de_horarios()],
        "lista": lista,
        "aviso": aviso,
        "erro": erro,
        "motivos": MotivoCancelamento.choices,
        "motivo": motivo,
        "motivo_texto": motivo_texto,
        "motivo_max": MOTIVO_MAX,
        "remarcar_horas": parametro("FECHAR_DIA_REMARCAR_HORAS"),
        # O prazo que a mensagem vai dizer se o dono fechar agora (o fechamento o congela).
        "prazo_para_remarcar": agora() + datetime.timedelta(hours=parametro("FECHAR_DIA_REMARCAR_HORAS")),
        "devolucao_horas": parametro("FECHAR_DIA_DEVOLUCAO_HORAS"),
        "url_fechar_horario": _url_fechar_horario(fornecedor, data),
    }
    return render(request, "fechamento/fechar_o_dia.html", contexto, status=409 if erro else 200)


def _url_fechar_horario(fornecedor, data):
    """O período sem cliente fecha pelo *"Fechar horário"* que já existe (P5 / vaga do dia)."""
    return f"{reverse('vagas_e_horarios')}?unidade={fornecedor.uuid}&aba=semanas&data={data.isoformat()}"


# ─── A página do fechamento ───


def _do_dono(request, fechamento_uuid):
    membro = _membro(request)
    try:
        fechamento = servico.fechamento_do_dono(membro, fechamento_uuid)
    except SoODono:
        raise PermissionDenied from None
    if fechamento is None:
        raise Http404
    return membro, fechamento


@require_http_methods(["GET"])
@exige_membro
def fechamento(request, fechamento_uuid):
    """Q3a–Q3c: o cabeçalho e os três blocos — *"Devolver pelo Pix"* (a mesma linha da
    agenda; a devolvida fica de vez), *"Aguardando o cliente"* e *"Sem nada a
    devolver"* (`pagina_do_fechamento`)."""
    membro, fechamento_ = _do_dono(request, fechamento_uuid)
    contexto = {
        "fornecedor": fechamento_.fornecedor,
        "f": fechamento_,
        "dia_do_fechamento": fechamento_.inicio.astimezone(fuso_parede()).date(),
        "p": pagina_do_fechamento.pagina(membro, fechamento_),
    }
    return render(request, "fechamento/fechamento.html", contexto)


@require_POST
@exige_membro
def devolvi_o_pix(request, motivo, chave):
    """*"Devolvi o Pix"* de uma linha do cartão *"Devolver pelo Pix"* (T-073, V2–V4):
    o valor digitado, de R$ 0,01 até o que resta do Pix. Da agenda do dia ou da
    página do fechamento (`voltar` = o uuid do fechamento). Só o dono (403); fato de
    outra empresa, ou que não tem o que devolver, 404 (§16.1)."""
    membro = _membro(request)
    motivo = motivo.upper()
    valor = devolucao_pix.valor_digitado(request.POST.get("valor"))
    try:
        devolucao = devolucao_pix.registrar(membro, motivo, chave, valor)
    except SoODono:
        raise PermissionDenied from None
    except devolucao_pix.DevolucaoInvalida as recusa:
        messages.error(request, str(recusa))
    else:
        if devolucao is None:
            raise Http404
        tutor = devolucao.reserva.cliente.user.primeiro_nome_de_exibicao()
        messages.success(request, f"Devolução de {reais(devolucao.valor_centavos)} para {tutor} registrada.")
    voltar = request.POST.get("voltar", "")
    fechamento_ = FechamentoAgenda.objects.para(membro).filter(uuid=voltar).first() if _e_uuid(voltar) else None
    if fechamento_ is not None:
        return redirect("fechamento", fechamento_uuid=fechamento_.uuid)
    return redirect("agenda_do_dia")


def _e_uuid(valor):
    try:
        uuid.UUID(valor)
    except ValueError:
        return False
    return True


# ─── Minha confiabilidade ───


@require_http_methods(["GET"])
@exige_membro
@aceite_do_dono
def minha_confiabilidade(request):
    """Sa–Sc, S2 — estágio 1 (`cancelamentos.md` §8): só o dono vê."""
    fornecedor = unidade_do_dono(request)
    try:
        dias = int(request.GET.get("dias", PERIODOS[0]))
    except ValueError:
        dias = PERIODOS[0]
    if dias not in PERIODOS:
        dias = PERIODOS[0]
    contexto = {
        "fornecedor": fornecedor,
        "c": confiabilidade(fornecedor, dias),
        "periodos": PERIODOS,
        "amostra_minima": parametro("AVALIACAO_AMOSTRA_MINIMA"),
    }
    return render(request, "fechamento/confiabilidade.html", contexto)


# ─── O tutor: escolher outro horário levando o Pix ───


def _opcao(inicio, movimentos):
    local = inicio.astimezone(fuso_parede()).date()
    return {
        "inicio": inicio,
        "valor": inicio.isoformat(),
        "data": local,
        "entre": entre(inicio),
        "pets": _como_vao_os_pets(inicio, movimentos),
    }


def _como_vao_os_pets(inicio, movimentos):
    """A linha de baixo do horário (`tutor-agendamentos.html` Na): *"Thor entre 9h e
    9h10 · Lulu em seguida"* — os pets vão juntos e no arranjo da reserva. Um pet só
    não precisa da linha (Nb). Pet Shop: o início de cada pet vem do plano; Pet Móvel:
    a vaga é uma só, e a ordem é a da reserva."""
    if len(movimentos) < 2:
        return ""
    grupos = []  # [[início, [nomes]]], na ordem do dia
    for movimento in movimentos:
        comeco = getattr(movimento, "inicio", None) or movimento.agendamento.inicio
        if grupos and grupos[-1][0] == comeco:
            grupos[-1][1].append(movimento.agendamento.pet.nome)
        else:
            grupos.append([comeco, [movimento.agendamento.pet.nome]])
    if len(grupos) == 1:
        return f"{_e(grupos[0][1])} ao mesmo tempo"
    partes = [f"{_e(grupos[0][1])} {entre(inicio)}"] + [f"{_e(nomes)} em seguida" for _, nomes in grupos[1:]]
    return " · ".join(partes)


def _e(nomes):
    return nomes[0] if len(nomes) == 1 else f"{', '.join(nomes[:-1])} e {nomes[-1]}"


def _instante(valor):
    try:
        instante = datetime.datetime.fromisoformat(valor or "")
    except ValueError:
        return None
    return instante if instante.tzinfo is not None else None


@require_http_methods(["GET", "POST"])
@exige_cliente
def outro_horario(request, reserva_uuid):
    """O pet shop fechou o dia desta reserva paga: os horários livres do mesmo pet shop
    para os mesmos pets, sem Pix novo, até o prazo; *"Prefiro a devolução"* embaixo.
    Depois do prazo (ou da escolha), a tela diz o que vale."""
    perfil = perfil_do_tutor(request)
    rf = servico.reserva_fechada_do_tutor(perfil, reserva_uuid)
    r = reserva_do_tutor(perfil, reserva_uuid)
    if rf is None or r is None:
        raise Http404
    erro = None
    # N2 (Thábata, 14/12/2026): "Prefiro a devolução" pede confirmação na própria
    # página — o primeiro toque só mostra a confirmação; só o confirmar grava.
    confirmar_devolucao = request.GET.get("devolucao") == "1"
    if request.method == "POST" and request.POST.get("acao") == "devolucao" and request.POST.get("confirmado") != "1":
        confirmar_devolucao = True  # sem a confirmação, não grava nada: mostra a N2
    elif request.method == "POST":
        try:
            if request.POST.get("acao") == "devolucao":
                servico.preferir_devolucao(rf)
                messages.success(
                    request,
                    f"Combinado. O {rf.reserva.fornecedor.nome} devolve o valor pelo Pix, em até {rf.devolucao_horas} horas.",
                )
                return redirect("meu_agendamento", reserva_uuid=r.reserva.uuid)
            inicio = _instante(request.POST.get("inicio"))
            if inicio is None:
                raise RemarcacaoInvalida("Escolha um horário.")
            nova = servico.remarcar_com_o_pix(rf, inicio, ator_user=request.user)
        except (servico.FechamentoInvalido, ErroDeReserva) as recusa:
            # `ErroDeReserva`: a conferência sob a trava — o pet já marcado no horário
            # (`PetJaAgendado`), a antecedência que passou no meio — vira mensagem (§10.6).
            erro = str(recusa)
            confirmar_devolucao = False
            rf.refresh_from_db()
        else:
            messages.success(
                request, f"Agendado para {dia(inicio.astimezone(fuso_parede()).date())}, {entre(inicio)}. Sem pagar de novo."
            )
            return redirect("meu_agendamento", reserva_uuid=nova.uuid)

    pode = servico.ainda_pode_remarcar(rf)
    livres = [_opcao(inicio, movimentos) for inicio, movimentos in servico.horarios_para_remarcar(rf)] if pode else []
    dias = []
    for opcao in livres:
        if opcao["data"] not in dias:
            dias.append(opcao["data"])
    dias = dias[:DIAS_NA_FAIXA]
    escolhido = next((d for d in dias if d.isoformat() == request.GET.get("dia")), dias[0] if dias else None)
    contexto = {
        "r": r,
        "rf": rf,
        "f": rf.reserva.fornecedor,
        "pode": pode,
        "a_devolver": servico.a_devolver(rf),
        "dias": dias,
        "dia_escolhido": escolhido,
        "horarios": [o for o in livres if o["data"] == escolhido],
        "erro": erro,
        # Depois do prazo (ou já decidida) a confirmação não aparece: a tela diz o que vale.
        "confirmar_devolucao": confirmar_devolucao and pode,
    }
    return render(request, "agendamentos/outro_horario.html", contexto, status=409 if erro else 200)
