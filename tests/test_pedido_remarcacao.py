"""T-024 — pedido de remarcação quando o dono muda horário ou roteiro.

`docs/arch/telas.md` §17.11.11 · `cancelamentos.md` §5.5 · `notificacoes.md` N13 ·
`docs/arch/modelagem-dados.md` §3.7.4 (G61) · G122 (b). O "Pronto quando":

- sem resposta, o horário antigo vale;
- remarcar pelo pedido não consome as 2 tardias;
- cancelar pelo pedido tem origem `MUDANCA_AGENDA_FORNECEDOR` e fica fora da
  confiabilidade (separada nos relatórios);
- sugestão ocupada → *"Esse horário acabou de ser ocupado. Escolha outro."*

E as decisões da Thábata de 11/12/2026: o pedido em tabela própria; a vaga que
fica só por cliente sai da venda e fecha quando esvazia; *"Só por um período"* no
Pet Shop só fecha horas.

Relógio da fixture `relogio`: quarta, 16/09/2026, 9h de parede.
"""

import datetime
import re

import pytest
from django.urls import reverse

from agendamentos.models import (
    AgendamentoEvento,
    AtorTipo,
    Bloqueio,
    DiaSemana,
    Origem,
    ParadaMovel,
    PedidoRemarcacao,
    RegraDisponibilidade,
    StatusAgendamento,
    TipoEvento,
)
from agendamentos.services.parada_movel import editar_parada, vagas_livres_movel
from agendamentos.services.pedido_remarcacao import (
    MENSAGEM_OCUPADO,
    QUANTOS_OUTROS,
    PedidoEncerrado,
    cancelar_pelo_pedido,
    fechar_buracos_do_periodo,
    fechar_esvaziadas,
    pedido_aberto,
    pedir_remarcacao,
    remarcar_pelo_pedido,
    texto_do_pedido,
)
from agendamentos.services.remarcacao import RemarcacaoInvalida, remarcacoes_tardias
from agendamentos.services.vagas_e_horarios import (
    PERIODO,
    HorarioInvalido,
    Intervalo,
    atingidos_pelo_horario,
    salvar_horario_do_dia,
    salvar_linha_do_roteiro,
    tirar_do_roteiro,
)
from fornecedores.models import Profissional
from notificacoes.models import MensagemEnviada, MotivoSupressao, StatusEntrega, TipoMensagem
from nucleo.parametros import REGISTRO, Parametro
from nucleo.tempo import fuso_parede, instante_local
from tests.apoio_agenda import criar_agendamento
from tests import test_vagas_e_horarios as vagas
from tests.test_vagas_e_horarios import SEGUNDA, SEGUNDA_2, linha, padrao, parada_em

# As fixtures da tela de vagas (o móvel com 3 vans e a loja das 9h às 18h).
movel = vagas.movel
loja = vagas.loja

H = datetime.time


def local(dia, hora, minuto=0):
    return instante_local(dia, H(hora, minuto))


def dono(agenda):
    return agenda.membro_dono_a.user


# ═══════════════════════ Pet Shop ═══════════════════════


def thor_na_loja(loja, dia=SEGUNDA, hora=16):
    return criar_agendamento(
        loja,
        local(dia, hora),
        local(dia, hora + 1),
        profissional=loja.profissional_a,
        reserva=loja.reserva_a_fixo,
        status=StatusAgendamento.AGENDADO,
    )


def mudar_segunda_para_9_15(loja, **kwargs):
    return salvar_horario_do_dia(
        loja.fornecedor, DiaSemana.SEGUNDA, [Intervalo(H(9), H(15))], pedido_por=dono(loja), **kwargs
    )


@pytest.mark.django_db
def test_mudar_o_horario_com_cliente_pede_remarcacao_e_o_horario_antigo_vale(loja):
    """O agendamento continua de pé; o tutor recebe o pedido (N13, SIMULADA)
    com 2 horários parecidos — a mesma hora, nas datas mais perto."""
    thor = thor_na_loja(loja)

    continuam = mudar_segunda_para_9_15(loja)

    assert continuam == [SEGUNDA]
    thor.refresh_from_db()
    assert (thor.inicio, thor.status) == (local(SEGUNDA, 16), StatusAgendamento.AGENDADO)
    pedido = PedidoRemarcacao.objects.get(reserva=loja.reserva_a_fixo)
    assert (pedido.estado, pedido.alcance) == (PedidoRemarcacao.Estado.ABERTO, PedidoRemarcacao.Alcance.PARA_SEMPRE)
    sugeridos = [datetime.datetime.fromisoformat(s["inicio"]) for s in pedido.sugestoes]
    assert sugeridos == [local(datetime.date(2026, 9, 19), 16), local(datetime.date(2026, 9, 22), 16)]
    mensagem = MensagemEnviada.objects.get(reserva=loja.reserva_a_fixo, tipo=TipoMensagem.PEDIDO_REMARCAR)
    assert (mensagem.status_entrega, mensagem.faixa) == (StatusEntrega.SIMULADA, 1)
    texto = texto_do_pedido(pedido)
    assert "mudou o horário de vez" in texto
    assert "ficou fora" in texto
    assert texto.endswith("Se preferir, cancele com estorno integral. Se não responder, seu horário continua valendo.")


@pytest.mark.django_db
def test_a_folha_lista_quem_fica_fora_antes_de_salvar(loja):
    thor_na_loja(loja)

    lista = atingidos_pelo_horario(loja.fornecedor, DiaSemana.SEGUNDA, [Intervalo(H(9), H(15))])

    assert len(lista) == 1
    assert lista[0].rotulo.startswith("Seg 21/09 · 16h · Thor (")


@pytest.mark.django_db
def test_remarcar_pelo_pedido_nao_consome_as_tardias(loja, relogio):
    """G61 — origem `MUDANCA_AGENDA_FORNECEDOR`, ator CLIENTE; mesmo em cima da
    hora (aqui, 3h antes do novo e do velho), não é tardia."""
    thor = thor_na_loja(loja, dia=datetime.date(2026, 9, 16), hora=13)
    salvar_horario_do_dia(loja.fornecedor, DiaSemana.QUARTA, [Intervalo(H(9), H(12))], pedido_por=dono(loja))
    pedido = PedidoRemarcacao.objects.get()
    destino = datetime.datetime.fromisoformat(pedido.sugestoes[0]["inicio"])

    remarcar_pelo_pedido(pedido, destino, ator_user=loja.cliente.user)

    thor.refresh_from_db()
    assert thor.inicio == destino
    evento = AgendamentoEvento.objects.get(agendamento=thor, tipo=TipoEvento.REAGENDADO)
    assert (evento.ator_tipo, evento.origem) == (AtorTipo.CLIENTE, Origem.MUDANCA_AGENDA_FORNECEDOR)
    assert remarcacoes_tardias(loja.reserva_a_fixo) == 0
    pedido.refresh_from_db()
    assert pedido.estado == PedidoRemarcacao.Estado.REMARCADO


@pytest.mark.django_db
def test_sugestao_ocupada_no_caminho(loja):
    """As sugestões não ficam reservadas: a loja fechou aquele horário depois da
    mensagem — *"Esse horário acabou de ser ocupado. Escolha outro."* — e nada muda."""
    thor = thor_na_loja(loja)
    mudar_segunda_para_9_15(loja)
    pedido = PedidoRemarcacao.objects.get()
    destino = datetime.datetime.fromisoformat(pedido.sugestoes[0]["inicio"])
    Bloqueio.objects.create(fornecedor=loja.fornecedor, inicio=destino, fim=destino + datetime.timedelta(hours=1))

    with pytest.raises(RemarcacaoInvalida, match=MENSAGEM_OCUPADO):
        remarcar_pelo_pedido(pedido, destino, ator_user=loja.cliente.user)

    thor.refresh_from_db()
    pedido.refresh_from_db()
    assert thor.inicio == local(SEGUNDA, 16)
    assert pedido.estado == PedidoRemarcacao.Estado.ABERTO


@pytest.mark.django_db
def test_cancelar_pelo_pedido_tem_origem_propria(loja):
    """G61 — estorno integral, fora da confiabilidade: origem
    `MUDANCA_AGENDA_FORNECEDOR`, ator CLIENTE."""
    thor = thor_na_loja(loja)
    mudar_segunda_para_9_15(loja)
    pedido = PedidoRemarcacao.objects.get()

    cancelar_pelo_pedido(pedido, ator_user=loja.cliente.user)

    thor.refresh_from_db()
    assert thor.status == StatusAgendamento.CANCELADO
    evento = AgendamentoEvento.objects.get(agendamento=thor, para_status=StatusAgendamento.CANCELADO)
    assert (evento.ator_tipo, evento.origem) == (AtorTipo.CLIENTE, Origem.MUDANCA_AGENDA_FORNECEDOR)
    pedido.refresh_from_db()
    assert pedido.estado == PedidoRemarcacao.Estado.CANCELADO


@pytest.mark.django_db
def test_sem_resposta_o_horario_antigo_vale_e_depois_nao_ha_o_que_responder(loja, relogio):
    thor = thor_na_loja(loja)
    mudar_segunda_para_9_15(loja)
    pedido = PedidoRemarcacao.objects.get()
    relogio.momento = local(SEGUNDA, 16, 30)

    assert pedido_aberto(pedido) is False
    with pytest.raises(PedidoEncerrado):
        cancelar_pelo_pedido(pedido, ator_user=loja.cliente.user)
    thor.refresh_from_db()
    assert thor.status == StatusAgendamento.AGENDADO


@pytest.mark.django_db
def test_o_pedido_respondido_nao_responde_de_novo(loja):
    thor_na_loja(loja)
    mudar_segunda_para_9_15(loja)
    pedido = PedidoRemarcacao.objects.get()
    cancelar_pelo_pedido(pedido, ator_user=loja.cliente.user)

    with pytest.raises(PedidoEncerrado):
        cancelar_pelo_pedido(pedido, ator_user=loja.cliente.user)


@pytest.mark.django_db
def test_segunda_mudanca_atualiza_o_pedido_aberto(loja):
    """Um pedido aberto por reserva; a segunda mudança avisa de novo (faixa 2)."""
    thor_na_loja(loja)
    mudar_segunda_para_9_15(loja)
    salvar_horario_do_dia(loja.fornecedor, DiaSemana.SEGUNDA, [Intervalo(H(9), H(14))], pedido_por=dono(loja))

    assert PedidoRemarcacao.objects.count() == 1
    assert list(MensagemEnviada.objects.order_by("faixa").values_list("faixa", flat=True)) == [1, 2]


@pytest.mark.django_db
def test_so_por_um_periodo_no_pet_shop_fecha_as_horas_que_sairam(loja):
    """Decisão da Thábata: a regra da loja fica; no período, as horas que saíram
    fecham — POR PROFISSIONAL (revisor de agenda): o buraco das 16h às 17h fica
    aberto só no profissional do Thor; a Carla fecha das 15h às 18h inteiro, e a
    Dora, que tem regra própria na segunda (D2), não segue o horário da loja."""
    carla = Profissional.objects.create(fornecedor=loja.fornecedor, nome="Carla", atende=True)
    dora = Profissional.objects.create(fornecedor=loja.fornecedor, nome="Dora", atende=True)
    RegraDisponibilidade.objects.create(
        fornecedor=loja.fornecedor, profissional=dora, dia_semana=DiaSemana.SEGUNDA, hora_inicio=H(9), hora_fim=H(18)
    )
    thor_na_loja(loja, dia=SEGUNDA_2, hora=16)

    continuam = mudar_segunda_para_9_15(loja, alcance=PERIODO, de=SEGUNDA_2, ate=SEGUNDA_2)

    assert continuam == [SEGUNDA_2]
    fechados = sorted((b.profissional_id, b.inicio, b.fim) for b in Bloqueio.objects.all())
    assert fechados == sorted(
        [
            (loja.profissional_a.pk, local(SEGUNDA_2, 15), local(SEGUNDA_2, 16)),
            (loja.profissional_a.pk, local(SEGUNDA_2, 17), local(SEGUNDA_2, 18)),
        ]
        + [
            (outro, local(SEGUNDA_2, 15), local(SEGUNDA_2, 18))
            for outro in Profissional.objects.filter(fornecedor=loja.fornecedor, atende=True)
            .exclude(pk__in=[loja.profissional_a.pk, dora.pk])
            .values_list("pk", flat=True)
        ]
    )
    assert carla.pk in {b.profissional_id for b in Bloqueio.objects.all()}
    assert dora.pk not in {b.profissional_id for b in Bloqueio.objects.all()}
    pedido = PedidoRemarcacao.objects.get()
    assert (pedido.alcance, pedido.periodo_de, pedido.periodo_ate) == (PERIODO, SEGUNDA_2, SEGUNDA_2)
    assert pedido.inicio_atingido == local(SEGUNDA_2, 16)
    assert "vai funcionar em outro horário entre 28/09 e 28/09" in texto_do_pedido(pedido)


@pytest.mark.django_db
def test_o_buraco_do_periodo_fecha_quando_o_cliente_sai(loja):
    """O pedaço que ficou aberto só pelo Thor fecha quando ele cancela pelo
    pedido — senão a hora que a loja tirou voltaria a ser vendida."""
    thor_na_loja(loja, dia=SEGUNDA_2, hora=16)
    mudar_segunda_para_9_15(loja, alcance=PERIODO, de=SEGUNDA_2, ate=SEGUNDA_2)

    cancelar_pelo_pedido(PedidoRemarcacao.objects.get(), ator_user=loja.cliente.user)

    assert Bloqueio.objects.filter(
        profissional=loja.profissional_a, inicio=local(SEGUNDA_2, 16), fim=local(SEGUNDA_2, 17)
    ).exists()


@pytest.mark.django_db
def test_pedido_de_reserva_que_ja_saiu_do_horario_nao_responde(loja):
    """Revisor de agenda — o pedido guarda o horário que a mudança atingiu: se
    a reserva saiu dele por outro caminho (o pet shop moveu), responder daria
    uma remarcação de graça (origem MUDANCA_AGENDA_FORNECEDOR) que ninguém pediu."""
    thor = thor_na_loja(loja)
    mudar_segunda_para_9_15(loja)
    pedido = PedidoRemarcacao.objects.get()
    thor.inicio, thor.fim = local(SEGUNDA, 10), local(SEGUNDA, 11)
    thor.save(update_fields=["inicio", "fim"])

    assert pedido_aberto(pedido) is False
    with pytest.raises(PedidoEncerrado):
        cancelar_pelo_pedido(pedido, ator_user=loja.cliente.user)


@pytest.mark.django_db
def test_reserva_ja_cancelada_nao_recebe_pedido(loja):
    """O pedido nasce depois do commit da mudança, com a Reserva travada e o
    que ainda vale relido: o tutor que cancelou no meio não recebe nada."""
    thor = thor_na_loja(loja)
    thor.status = StatusAgendamento.CANCELADO
    thor.save(update_fields=["status"])

    assert (
        pedir_remarcacao(
            loja.reserva_a_fixo.pk,
            thor.inicio,
            pedido_por=dono(loja),
            alcance=PedidoRemarcacao.Alcance.PARA_SEMPRE,
            mudanca="x",
        )
        is None
    )
    assert not PedidoRemarcacao.objects.exists()
    assert not MensagemEnviada.objects.exists()


@pytest.mark.django_db
def test_reserva_que_mudou_de_horario_antes_do_aviso_nao_recebe_pedido(loja):
    """Revisor de agenda — o tutor remarcou entre o commit do dono e o aviso:
    o pedido não pode nascer para o horário NOVO dele."""
    thor = thor_na_loja(loja)
    atingido_em = thor.inicio
    thor.inicio, thor.fim = local(SEGUNDA, 10), local(SEGUNDA, 11)
    thor.save(update_fields=["inicio", "fim"])

    assert (
        pedir_remarcacao(
            loja.reserva_a_fixo.pk,
            atingido_em,
            pedido_por=dono(loja),
            alcance=PedidoRemarcacao.Alcance.PARA_SEMPRE,
            mudanca="x",
        )
        is None
    )


@pytest.mark.django_db
def test_o_buraco_do_periodo_fecha_pela_rede_quando_o_cliente_sai_por_outro_caminho(loja):
    """Cancelamento normal (não pelo pedido): a rede diária fecha o pedaço."""
    thor = thor_na_loja(loja, dia=SEGUNDA_2, hora=16)
    mudar_segunda_para_9_15(loja, alcance=PERIODO, de=SEGUNDA_2, ate=SEGUNDA_2)
    assert fechar_buracos_do_periodo() == 0  # o Thor ainda está lá
    thor.status = StatusAgendamento.CANCELADO
    thor.save(update_fields=["status"])

    assert fechar_buracos_do_periodo() == 1
    assert fechar_buracos_do_periodo() == 0  # idempotente
    assert Bloqueio.objects.filter(
        profissional=loja.profissional_a, inicio=local(SEGUNDA_2, 16), fim=local(SEGUNDA_2, 17)
    ).exists()


@pytest.mark.django_db
def test_n13_que_so_sairia_depois_do_atendimento_fica_suprimida(loja, relogio):
    """Janela de silêncio (`notificacoes.md` §3): a mudança feita às 23h para o
    atendimento das 8h — o deslize iria para depois dele. Não envia, e o log diz
    por quê (§4.23)."""
    terca = datetime.date(2026, 9, 22)
    RegraDisponibilidade.objects.filter(fornecedor=loja.fornecedor, dia_semana=DiaSemana.TERCA).update(hora_inicio=H(7))
    criar_agendamento(
        loja,
        local(terca, 7),
        local(terca, 8),
        profissional=loja.profissional_a,
        reserva=loja.reserva_a_fixo,
        status=StatusAgendamento.AGENDADO,
    )
    relogio.momento = local(datetime.date(2026, 9, 21), 23)

    salvar_horario_do_dia(loja.fornecedor, DiaSemana.TERCA, [Intervalo(H(9), H(18))], pedido_por=dono(loja))

    mensagem = MensagemEnviada.objects.get(tipo=TipoMensagem.PEDIDO_REMARCAR)
    assert (mensagem.status_entrega, mensagem.motivo_supressao, mensagem.enviada_em) == (
        StatusEntrega.SUPRIMIDA,
        MotivoSupressao.JANELA_DE_SILENCIO,
        None,
    )


@pytest.mark.django_db
def test_devolver_as_horas_tira_o_efeito_do_pedido(loja):
    """O dono voltou atrás: o Thor cabe de novo no horário de sempre, e o pedido
    não pode mais render remarcação de origem MUDANCA_AGENDA_FORNECEDOR."""
    thor_na_loja(loja)
    mudar_segunda_para_9_15(loja)

    salvar_horario_do_dia(loja.fornecedor, DiaSemana.SEGUNDA, [Intervalo(H(9), H(18))], pedido_por=dono(loja))

    assert PedidoRemarcacao.objects.get().estado == PedidoRemarcacao.Estado.SEM_EFEITO


@pytest.mark.django_db
def test_so_por_um_periodo_nao_abre_hora_nova(loja):
    with pytest.raises(HorarioInvalido):
        salvar_horario_do_dia(
            loja.fornecedor, DiaSemana.SEGUNDA, [Intervalo(H(7), H(18))], alcance=PERIODO, de=SEGUNDA, ate=SEGUNDA_2
        )


# ═══════════════════════ Pet Móvel ═══════════════════════


def lulu_na_van(movel, parada, status=StatusAgendamento.AGENDADO):
    reserva = movel.reserva_a_movel
    reserva.endereco_cep, reserva.endereco_logradouro, reserva.endereco_numero = "09750000", "Rua A", "10"
    reserva.endereco_complemento, reserva.endereco_bairro_texto = "", "Centro"
    reserva.endereco_regiao = movel.cidade
    reserva.save()
    inicio, fim = parada.intervalo(60)
    return criar_agendamento(
        movel, inicio, fim, van=movel.van_a, parada_movel=parada, reserva=reserva, status=status
    )


@pytest.mark.django_db
def test_tirar_do_roteiro_com_pix_pendente_para_de_vender_e_fecha_quando_esvazia(movel):
    """G122 (b) — antes, a parada ficava aberta e vendendo no lugar antigo, e
    seguia assim quando o Pix expirava."""
    linha(movel, vagas=2)
    pendente = lulu_na_van(movel, parada_em(movel, SEGUNDA), status=StatusAgendamento.AGUARDANDO_PAGAMENTO)

    tirar_do_roteiro(padrao(movel), pedido_por=dono(movel))

    parada = parada_em(movel, SEGUNDA)
    assert (parada.ativa, parada.so_quem_ja_esta, parada.vagas) == (True, True, 1)
    assert not [v for v in vagas_livres_movel(movel.fornecedor, movel.cidade, SEGUNDA) if v.parada.pk == parada.pk]

    pendente.status = StatusAgendamento.EXPIRADO  # o Pix expirou (T-067)
    pendente.save(update_fields=["status"])
    assert fechar_esvaziadas(movel.fornecedor) == 1

    parada.refresh_from_db()
    assert (parada.ativa, parada.so_quem_ja_esta, parada.fechada_pelo_roteiro) == (False, False, True)


@pytest.mark.django_db
def test_mudar_o_roteiro_com_cliente_abre_o_lugar_novo_na_semana_e_pede_remarcacao(movel):
    """A parada com cliente fica, só para ele; a semana dela ganha a parada no
    lugar novo — é lá que a sugestão vai buscar."""
    linha(movel, vagas=2)
    lulu = lulu_na_van(movel, parada_em(movel, SEGUNDA))
    editada = padrao(movel)
    editada.horario_inicio = H(17)

    resultado = salvar_linha_do_roteiro(editada, pedido_por=dono(movel))

    velha = parada_em(movel, SEGUNDA)
    assert (velha.so_quem_ja_esta, velha.origem_padrao_id) == (True, None)
    assert parada_em(movel, SEGUNDA, H(17)).origem_padrao_id == editada.pk
    assert resultado.avisados == 1
    pedido = PedidoRemarcacao.objects.get()
    assert "mudou o roteiro de vez: não atende mais Cidade Teste às segundas, 15h" in texto_do_pedido(pedido)
    destino = datetime.datetime.fromisoformat(pedido.sugestoes[0]["inicio"])
    assert destino == local(SEGUNDA, 17)

    remarcar_pelo_pedido(pedido, destino, ator_user=movel.cliente.user)

    lulu.refresh_from_db()
    assert lulu.parada_movel == parada_em(movel, SEGUNDA, H(17))
    assert not ParadaMovel.objects.get(pk=velha.pk).ativa  # esvaziou e fechou


@pytest.mark.django_db
def test_so_por_um_periodo_no_movel_a_linha_fica(movel):
    linha(movel, vagas=2)
    lulu_na_van(movel, parada_em(movel, SEGUNDA))

    tirar_do_roteiro(padrao(movel), pedido_por=dono(movel), alcance=PERIODO, de=SEGUNDA, ate=SEGUNDA_2)

    assert padrao(movel).ativo is True
    assert parada_em(movel, SEGUNDA).so_quem_ja_esta is True
    assert parada_em(movel, SEGUNDA_2).ativa is False
    seguinte = SEGUNDA_2 + datetime.timedelta(days=7)
    assert parada_em(movel, seguinte).ativa is True
    pedido = PedidoRemarcacao.objects.get()
    assert "entre 21/09 e 28/09" in texto_do_pedido(pedido)


@pytest.mark.django_db
def test_a_linha_que_volta_devolve_a_parada_a_venda(movel):
    linha(movel, vagas=2)
    lulu_na_van(movel, parada_em(movel, SEGUNDA))
    tirar_do_roteiro(padrao(movel), pedido_por=dono(movel))

    linha(movel, vagas=2)

    parada = parada_em(movel, SEGUNDA)
    assert (parada.so_quem_ja_esta, parada.vagas) == (False, 2)
    # O horário da Lulu voltou a ser o de sempre: o pedido perde o efeito.
    assert PedidoRemarcacao.objects.get().estado == PedidoRemarcacao.Estado.SEM_EFEITO


@pytest.mark.django_db
def test_fechar_esvaziadas_reconfere_a_marca_sob_o_lock(movel):
    """Revisor de agenda — a lista é lida sem lock; a parada que a linha que
    voltou devolveu à venda (sem marca) no meio não fecha."""
    linha(movel, vagas=2)
    pendente = lulu_na_van(movel, parada_em(movel, SEGUNDA), status=StatusAgendamento.AGUARDANDO_PAGAMENTO)
    tirar_do_roteiro(padrao(movel))
    pendente.status = StatusAgendamento.EXPIRADO
    pendente.save(update_fields=["status"])
    linha(movel, vagas=2)  # a linha volta: a marca sai

    assert fechar_esvaziadas(movel.fornecedor) == 0
    assert parada_em(movel, SEGUNDA).ativa is True


@pytest.mark.django_db
def test_fechar_a_parada_tira_a_marca(movel):
    """O CHECK só aceita a marca em parada aberta: fechar zera."""
    linha(movel, vagas=2)
    pendente = lulu_na_van(movel, parada_em(movel, SEGUNDA), status=StatusAgendamento.AGUARDANDO_PAGAMENTO)
    tirar_do_roteiro(padrao(movel))
    pendente.status = StatusAgendamento.EXPIRADO
    pendente.save(update_fields=["status"])

    parada = editar_parada(parada_em(movel, SEGUNDA), ativa=False)

    assert parada.so_quem_ja_esta is False


@pytest.mark.django_db
def test_a_expiracao_do_pix_fecha_a_parada_que_so_ficou_por_ele(movel, relogio):
    """G122 (b) — o caminho de verdade: o worker expira o Pix e, na mesma tarefa,
    a parada tirada do roteiro que ficou vazia fecha."""
    from agendamentos.services.expiracao_pix import tarefa_de_expirar_pix

    linha(movel, vagas=2)
    lulu_na_van(movel, parada_em(movel, SEGUNDA), status=StatusAgendamento.AGUARDANDO_PAGAMENTO)
    tirar_do_roteiro(padrao(movel))
    relogio.momento = movel.reserva_a_movel.pix_expira_em + datetime.timedelta(minutes=1)

    assert tarefa_de_expirar_pix() == 1

    parada = parada_em(movel, SEGUNDA)
    assert (parada.ativa, parada.fechada_pelo_roteiro) == (False, True)


# ═══════════════════════ A tela do dono ═══════════════════════


@pytest.fixture
def cliente_dono(client, loja):
    client.force_login(loja.membro_dono_a.user)
    return client


@pytest.mark.django_db
def test_a_tela_mostra_quem_sai_e_a_mensagem_antes_de_salvar(cliente_dono, loja):
    """§17.11.11 — a mudança que atinge cliente não salva no primeiro toque: a
    folha lista quem e mostra a mensagem; o botão é *"Salvar e avisar 1 cliente"*."""
    thor_na_loja(loja)
    dados = {"unidade": loja.fornecedor.uuid, "dia": DiaSemana.SEGUNDA, "inicio": ["09:00"], "fim": ["15:00"]}

    folha = cliente_dono.post(reverse("horarios_salvar_loja"), dados)

    assert folha.status_code == 200
    assert "Salvar e avisar 1 cliente" in folha.text
    assert "Seg 21/09 · 16h · Thor" in folha.text
    assert "mudou o horário de vez" in folha.text
    assert not PedidoRemarcacao.objects.exists()

    salvo = cliente_dono.post(reverse("horarios_salvar_loja"), {**dados, "confirmar": "1"}, follow=True)

    assert "1 cliente avisado." in salvo.text
    assert PedidoRemarcacao.objects.get().pedido_por == loja.membro_dono_a.user


@pytest.mark.django_db
def test_a_tela_sem_cliente_atingido_salva_direto(cliente_dono, loja):
    resposta = cliente_dono.post(
        reverse("horarios_salvar_loja"),
        {"unidade": loja.fornecedor.uuid, "dia": DiaSemana.SEGUNDA, "inicio": ["09:00"], "fim": ["15:00"]},
    )

    assert resposta.status_code == 302
    assert not PedidoRemarcacao.objects.exists()


# ═══════════════════════ A página do tutor ═══════════════════════


@pytest.fixture
def pedido_do_thor(loja):
    thor_na_loja(loja)
    mudar_segunda_para_9_15(loja)
    return PedidoRemarcacao.objects.get()


def _url(pedido, **query):
    url = reverse("escolher_outro_horario", kwargs={"pedido_uuid": pedido.uuid})
    return url + ("?" + "&".join(f"{k}={v}" for k, v in query.items()) if query else "")


@pytest.mark.django_db
def test_a_pagina_do_tutor_abre_com_a_sugestao_tocada_marcada(client, loja, pedido_do_thor):
    """§6.11 — a sugestão do botão do WhatsApp já vem marcada; *"mesmo serviço,
    mesmo preço"*; *"Se não fizer nada, seu horário de 21/09 continua valendo."*"""
    client.force_login(loja.cliente.user)

    pagina = client.get(_url(pedido_do_thor, sugestao=2)).text

    assert "O pet shop mudou o horário de vez." in pagina
    assert "mesmo serviço, mesmo preço" in pagina
    assert "Remarcar para terça, 22/09" in pagina
    assert "Se não fizer nada, seu horário de 21/09 continua valendo." in pagina
    assert "Cancelar com estorno integral" in pagina


@pytest.mark.django_db
def test_a_pagina_do_tutor_remarca_e_volta_ao_agendamento(client, loja, pedido_do_thor):
    client.force_login(loja.cliente.user)
    destino = pedido_do_thor.sugestoes[0]["inicio"]

    resposta = client.post(_url(pedido_do_thor), {"acao": "remarcar", "inicio": destino}, follow=True)

    assert "Remarcado para sábado, 19/09, entre 16h e 16h10." in resposta.text
    pedido_do_thor.refresh_from_db()
    assert pedido_do_thor.estado == PedidoRemarcacao.Estado.REMARCADO


@pytest.mark.django_db
def test_a_pagina_do_tutor_remarca_para_um_outro_horario_no_dia_de_uma_sugestao(client, loja, pedido_do_thor, monkeypatch):
    """/code-review da E4 (A96, 14/12/2026) — *"Ver outros horários"* lista, no dia de
    uma sugestão, o segundo horário mais parecido daquele dia (a sugestão vai em
    `evitar`). Escolhido, ele remarca: o plano do POST tem TODOS os horários livres, não
    um por dia. Com o horizonte em 7 dias, os 8 *"outros"* chegam aos dias das sugestões
    (o controle: existe um *"outro"* no dia de uma sugestão)."""
    monkeypatch.setitem(REGISTRO, "ANTECEDENCIA_MAXIMA_DIAS", Parametro(7, "teste", "teste"))
    client.force_login(loja.cliente.user)
    quantas = len(pedido_do_thor.sugestoes)
    valores = []
    for numero in range(1, quantas + QUANTOS_OUTROS + 1):  # cada opção da página, marcada
        marcada = re.search(r'name="inicio" value="([^"]+)"', client.get(_url(pedido_do_thor, outros=1, sugestao=numero)).text)
        if marcada is None or marcada.group(1) in valores:  # acabou a lista: volta à primeira
            break
        valores.append(marcada.group(1))
    dias_sugeridos = {datetime.datetime.fromisoformat(v).astimezone(fuso_parede()).date() for v in valores[:quantas]}
    destino = next(
        v for v in valores[quantas:] if datetime.datetime.fromisoformat(v).astimezone(fuso_parede()).date() in dias_sugeridos
    )

    resposta = client.post(_url(pedido_do_thor), {"acao": "remarcar", "inicio": destino})

    assert resposta.status_code == 302
    pedido_do_thor.refresh_from_db()
    assert pedido_do_thor.estado == PedidoRemarcacao.Estado.REMARCADO
    assert pedido_do_thor.reserva.agendamentos.get().inicio == datetime.datetime.fromisoformat(destino)


@pytest.mark.django_db
def test_a_pagina_do_tutor_diz_quando_a_sugestao_foi_ocupada(client, loja, pedido_do_thor):
    client.force_login(loja.cliente.user)
    destino = datetime.datetime.fromisoformat(pedido_do_thor.sugestoes[0]["inicio"])
    Bloqueio.objects.create(fornecedor=loja.fornecedor, inicio=destino, fim=destino + datetime.timedelta(hours=1))

    resposta = client.post(_url(pedido_do_thor), {"acao": "remarcar", "inicio": destino.isoformat()})

    assert resposta.status_code == 200
    assert "Esse horário acabou de ser ocupado. Escolha outro." in resposta.text


@pytest.mark.django_db
def test_a_pagina_do_tutor_cancela_com_confirmacao(client, loja, pedido_do_thor):
    client.force_login(loja.cliente.user)

    confirmar = client.get(_url(pedido_do_thor, cancelar=1)).text
    resposta = client.post(_url(pedido_do_thor), {"acao": "cancelar"}, follow=True)

    assert "devolve pelo Pix" in confirmar
    assert "Agendamento cancelado." in resposta.text
    pedido_do_thor.refresh_from_db()
    assert pedido_do_thor.estado == PedidoRemarcacao.Estado.CANCELADO


@pytest.mark.django_db
def test_o_pedido_de_outro_tutor_e_404(client, loja, pedido_do_thor, django_user_model):
    """§16.1 — 404, igual ao que não existe."""
    from contas.models import PerfilCliente
    from tests.apoio_celular import celular_unico

    outro = django_user_model.objects.create(username="outro", email="outro@exemplo.com")
    PerfilCliente.objects.create(user=outro, telefone=celular_unico())
    client.force_login(outro)

    assert client.get(_url(pedido_do_thor)).status_code == 404


@pytest.mark.django_db
def test_o_selo_remarcacao_pedida_na_lista_do_tutor_e_na_agenda_do_dono(client, loja, pedido_do_thor):
    """§17.11.11, §17.11.12 — o selo novo nos dois lados; sai quando o tutor responde."""
    client.force_login(loja.cliente.user)
    lista = client.get(reverse("meus_agendamentos")).text
    client.force_login(loja.membro_dono_a.user)
    agenda = client.get(reverse("agenda_do_dia"), {"unidade": loja.fornecedor.uuid, "dia": "2026-09-21"}).text

    assert "Remarcação pedida" in lista and "Escolher outro horário" in lista
    assert "data-remarcacao-pedida" in agenda

    cancelar_pelo_pedido(pedido_do_thor, ator_user=loja.cliente.user)
    client.force_login(loja.cliente.user)
    assert "Remarcação pedida" not in client.get(reverse("meus_agendamentos")).text
