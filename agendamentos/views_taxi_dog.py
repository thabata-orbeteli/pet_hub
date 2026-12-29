"""Montagem das viagens do taxi dog — a tela do dono (T-030).

`docs/arch/telas.md` §17.11.13 · mock `taxi-dog.html` X1 (desktop), X2 (tablet), X3
(celular). Só o dono (§16.2 — o `OPERADOR` é o motorista, e a tela dele é a T-031);
só Pet Shop (o móvel não tem taxi dog, §3.9.2). A conta mora em
`services.montagem_taxi_dog`, as portas em `services.taxi_dog`; a view lê o
formulário, chama e redesenha (§4.1). Cada ação volta para a tela do mesmo dia
(POST → redirect → GET), com a mensagem de recusa quando houver.

Os cartões da busca (X6, X8, X9 — G63, T-032) ficam no topo, com as ações do dono:
ligar (a tentativa de contato, com o *"Conseguiu falar?"*), marcar a busca não
realizada, e decidir se volta quando o tutor pede. As regras moram em
`services.busca_nao_realizada`.

Fica de fora, por tarefa: o cartão da entrega sem ninguém em casa (X7).
"""

import datetime
import uuid

from django.contrib import messages
from django.core.exceptions import ValidationError
from django.http import Http404
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.views.decorators.http import require_GET, require_POST

from agendamentos.models import Agendamento, BuscaNaoRealizada, ParadaTaxiDog, SentidoViagem, TentativaContato, ViagemTaxiDog
from agendamentos.services.busca_nao_realizada import (
    BuscaRecusada,
    cartoes_da_busca,
    mandar_de_novo,
    marcar_busca_nao_realizada,
    nao_consigo_voltar,
    problema_nosso,
)
from agendamentos.services.devolucao_pix import horas_para_devolver
from agendamentos.services.montagem_taxi_dog import montagem_do_dia, quem_esta_livre
from agendamentos.services.motorista_taxi_dog import avisos_ninguem_em_casa, tirar_pet_da_viagem
from agendamentos.services.vagas_e_horarios import MOTIVO_MAX
from agendamentos.services.taxi_dog import (
    adicionar_pet,
    criar_viagem,
    desfazer_viagem,
    registrar_tentativa_contato,
    responder_tentativa_contato,
    trocar_motorista_e_veiculo,
)
from contas.acesso import exige_membro, unidade_do_dono
from contas.models import Membro
from fornecedores.models import Fornecedor, Profissional, Veiculo
from nucleo.parametros import parametro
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
    """A montagem do dia. `?nova=1` abre a *"Nova viagem"*; o `inicio` e o `fim` da
    janela (e o veículo e o motorista escolhidos) refazem as listas de quem está
    livre — é o pedido que o htmx faz quando a janela muda (X16)."""
    fornecedor, membro = _pet_shop_do_dono(request)
    dia = _dia(request.GET.get("dia"))
    nova = _nova(request.GET, aberta=request.GET.get("nova") == "1")
    return _tela(request, fornecedor, membro, dia, nova=nova)


def _nova(dados, *, aberta, erros=()):
    """O estado do formulário da *"Nova viagem"*: o que já foi escolhido volta
    escolhido, e a janela decide quem está livre."""
    sentido = dados.get("sentido")
    return {
        "aberta": aberta,
        "sentido": sentido if sentido in SentidoViagem.values else SentidoViagem.IDA,
        "inicio": _hora(dados.get("inicio")),
        "fim": _hora(dados.get("fim")),
        "veiculo": dados.get("veiculo") or "",
        "motorista": dados.get("motorista") or "",
        "erros": list(erros),
    }


def _janela(dia, inicio, fim):
    if inicio is None or fim is None:
        return None, None
    return instante_local(dia, inicio), instante_local(dia, fim)


def _tela(request, fornecedor, membro, dia, *, nova, troca=None):
    """Desenha a montagem. `troca`: a recusa do *"Trocar motorista ou veículo"*
    (X19) — a viagem, a frase do serviço e com quem ela segue."""
    montagem = montagem_do_dia(membro, fornecedor, dia)
    inicio, fim = _janela(dia, nova["inicio"], nova["fim"])
    return render(
        request,
        "taxi_dog/montagem.html",
        {
            "fornecedor": fornecedor,
            "montagem": montagem,
            # Cada viagem com quem está livre na janela DELA (ela mesma não ocupa).
            "viagens": [
                (v, quem_esta_livre(membro, fornecedor, v.janela_inicio, v.janela_fim, viagem=v))
                for v in montagem.viagens
            ],
            "dia": dia,
            "hoje": dia == hoje_parede(),
            "dia_anterior": (dia - datetime.timedelta(days=1)).isoformat(),
            "dia_seguinte": (dia + datetime.timedelta(days=1)).isoformat(),
            "atualizado_em": agora(),
            "veiculos": Veiculo.objects.para(membro).filter(fornecedor=fornecedor).exists(),
            "motoristas": Profissional.objects.para(membro)
            .filter(fornecedor=fornecedor, ativo=True, dirige=True)
            .exists(),
            "sentidos": SentidoViagem.choices,
            "nova": nova,
            "livres_da_nova": quem_esta_livre(membro, fornecedor, inicio, fim),
            "troca": troca,
            "cartoes_da_busca": cartoes_da_busca(membro, fornecedor, dia),
            "avisos_ninguem_em_casa": avisos_ninguem_em_casa(membro, fornecedor, dia),
            "tolerancia": parametro("TOLERANCIA_ESPERA_MINUTOS"),
            "prazo_resposta": parametro("BUSCA_NAO_REALIZADA_PRAZO_MINUTOS"),
            "horas_para_devolver": horas_para_devolver(),
            "motivo_max": MOTIVO_MAX,
        },
    )


def _textos(erro):
    return [m for ms in (erro.message_dict.values() if hasattr(erro, "error_dict") else [erro.messages]) for m in ms]


@exige_membro
@require_POST
def nova_viagem(request):
    """*"Nova viagem"*: sentido, a janela, veículo e motorista — na ida, a janela é
    a busca; na volta, a saída da loja e o fim das entregas. A recusa (a lista que
    ficou velha, X19) redesenha a tela com o painel aberto e a frase do serviço no
    topo dele, as listas refeitas — nada gravado, nunca 500."""
    fornecedor, membro = _pet_shop_do_dono(request)
    dia = _dia(request.POST.get("dia"))
    sentido = request.POST.get("sentido")
    if sentido not in SentidoViagem.values:
        raise Http404
    veiculo, motorista = _recursos(request, membro, fornecedor)
    inicio, fim = _hora(request.POST.get("inicio")), _hora(request.POST.get("fim"))
    if inicio is None or fim is None:
        nova = _nova(request.POST, aberta=True, erros=["Diga o início e o fim da janela."])
        return _tela(request, fornecedor, membro, dia, nova=nova)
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
        return _tela(request, fornecedor, membro, dia, nova=_nova(request.POST, aberta=True, erros=_textos(erro)))
    messages.success(request, "Viagem criada.")
    return _volta(fornecedor, dia)


def _recursos(request, membro, fornecedor):
    """O veículo e o motorista do formulário — só da unidade e pelo escopo do membro
    (§16.1). De fora ou inventado: 404."""
    veiculo = Veiculo.objects.para(membro).filter(fornecedor=fornecedor, uuid=_uuid(request.POST.get("veiculo"))).first()
    motorista = (
        Profissional.objects.para(membro)
        # Sem `ativo=True`: quem saiu da equipe com a lista aberta é recusado pelo
        # serviço com a mensagem (*"Esta pessoa não está mais na equipe."*), não 404.
        .filter(fornecedor=fornecedor, uuid=_uuid(request.POST.get("motorista")))
        .first()
    )
    if veiculo is None or motorista is None:
        raise Http404
    return veiculo, motorista


@exige_membro
@require_POST
def viagem_trocar(request, viagem_uuid):
    """*"Trocar motorista ou veículo"*, num passo só (decisão de 11/12/2026). A
    recusa redesenha a tela com a troca aberta: a frase do serviço, *"Nada mudou:
    a viagem segue com {motorista}."* e as listas refeitas (X19)."""
    fornecedor, membro = _pet_shop_do_dono(request)
    viagem = _viagem(membro, fornecedor, viagem_uuid)
    veiculo, motorista = _recursos(request, membro, fornecedor)
    try:
        trocar_motorista_e_veiculo(viagem, motorista=motorista, veiculo=veiculo)
    except ValidationError as erro:
        # Relida: o que segue valendo. Se ela sumiu (outra aba desfez), a recusa é a
        # mensagem do serviço na montagem do dia, como antes (§10.6) — nunca 404.
        atual = ViagemTaxiDog.objects.para(membro).filter(fornecedor=fornecedor, uuid=viagem_uuid).select_related("motorista").first()
        if atual is None:
            _mensagens_de(request, erro)
            return _volta(fornecedor, viagem.data)
        troca = {"uuid": str(atual.uuid), "erros": _textos(erro), "segue_com": atual.motorista.nome}
        return _tela(request, fornecedor, membro, atual.data, nova=_nova({}, aberta=False), troca=troca)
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
        tirar_pet_da_viagem(membro, parada)
    except ValidationError as erro:
        _mensagens_de(request, erro)
    return _volta(fornecedor, parada.viagem.data)


# ─── o cartão da busca (G63, T-032) ───


def _parada_de_hoje(membro, fornecedor, parada_uuid):
    return get_object_or_404(
        ParadaTaxiDog.objects.para(membro).filter(viagem__fornecedor=fornecedor).select_related("viagem"),
        uuid=parada_uuid,
    )


@exige_membro
@require_POST
def parada_ligar(request, parada_uuid):
    """*"Ligar para {tutor}"*: a tentativa de contato nasce no toque, com o horário
    do servidor (é prova, G63); a volta à tela pergunta *"Conseguiu falar?"*."""
    fornecedor, membro = _pet_shop_do_dono(request)
    parada = _parada_de_hoje(membro, fornecedor, parada_uuid)
    try:
        registrar_tentativa_contato(parada, por=request.user)
    except ValidationError as erro:
        _mensagens_de(request, erro)
    return _volta(fornecedor, parada.viagem.data)


@exige_membro
@require_POST
def ligacao_resposta(request, tentativa_uuid):
    fornecedor, membro = _pet_shop_do_dono(request)
    tentativa = get_object_or_404(
        TentativaContato.objects.para(membro).filter(parada__viagem__fornecedor=fornecedor).select_related(
            "parada__viagem"
        ),
        uuid=tentativa_uuid,
    )
    try:
        responder_tentativa_contato(tentativa, request.POST.get("resultado"))
    except ValidationError as erro:
        _mensagens_de(request, erro)
    return _volta(fornecedor, tentativa.parada.viagem.data)


@exige_membro
@require_POST
def parada_busca_nao_realizada(request, parada_uuid):
    fornecedor, membro = _pet_shop_do_dono(request)
    parada = _parada_de_hoje(membro, fornecedor, parada_uuid)
    try:
        marcar_busca_nao_realizada(membro, parada.uuid)
    except BuscaRecusada as erro:
        messages.error(request, str(erro))
    else:
        messages.success(request, "Busca não realizada marcada. O cliente recebeu as opções.")
    return _volta(fornecedor, parada.viagem.data)



@exige_membro
@require_POST
def parada_problema_nosso(request, parada_uuid):
    """X6 *"Problema nosso"*: a busca não acontece por um problema do pet shop
    (veículo, falta de motorista, outro). Cancela a reserva pelo fornecedor com o
    valor integral de volta (serviços e taxi dog) — só o dono (C7). Sem o Pix
    confirmado, não há o que devolver, e a mensagem diz isso."""
    fornecedor, membro = _pet_shop_do_dono(request)
    parada = _parada_de_hoje(membro, fornecedor, parada_uuid)
    try:
        _, pago = problema_nosso(
            membro,
            parada.uuid,
            request.POST.get("motivo", ""),
            request.POST.get("motivo_texto", "").strip(),
        )
    except BuscaRecusada as erro:
        messages.error(request, str(erro))
    else:
        devolver = (
            f"Devolva o valor integral pelo Pix em até {horas_para_devolver()} horas "
            "(está em \"Devolver pelo Pix\")."
            if pago
            else "O Pix desta reserva não foi confirmado. Se ele já caiu na sua conta, devolva o valor ao tutor."
        )
        messages.success(request, f"Busca cancelada por problema nosso. {devolver}")
    return _volta(fornecedor, parada.viagem.data)

def _decidir_volta(request, busca_uuid, acao, sucesso):
    fornecedor, membro = _pet_shop_do_dono(request)
    busca = get_object_or_404(
        BuscaNaoRealizada.objects.para(membro).filter(reserva__fornecedor=fornecedor).select_related("viagem"),
        uuid=busca_uuid,
    )
    try:
        acao(membro, busca.uuid)
    except BuscaRecusada as erro:
        messages.error(request, str(erro))
    except ValidationError as erro:  # a parada nova recusada (pet que saiu da agenda)
        _mensagens_de(request, erro)
    else:
        messages.success(request, sucesso)
    return _volta(fornecedor, busca.viagem.data)


@exige_membro
@require_POST
def busca_mandar_de_novo(request, busca_uuid):
    return _decidir_volta(request, busca_uuid, mandar_de_novo, "O pet voltou para o fim da ida.")


@exige_membro
@require_POST
def busca_nao_consigo_voltar(request, busca_uuid):
    return _decidir_volta(request, busca_uuid, nao_consigo_voltar, "O cliente foi avisado.")
