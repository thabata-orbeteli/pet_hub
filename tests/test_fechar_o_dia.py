"""T-035 — fechar o dia com clientes (`cancelamentos.md` §5 · `docs/arch/telas.md`
§17.11.17 · `notificacoes.md` §10 · `agendamentos/services/fechamento.py`).

O relógio começa congelado em 16/09/2026 9h local (`relogio`); o dia fechado é 21/09,
segunda, com reservas criadas pelo `criar_reserva` de verdade — Thor às 10h e Mel às
11h com a Amanda (pagos, uma reserva), Rex às 10h com o Rafael (aguardando o Pix).
"""

import datetime
import re
from types import SimpleNamespace

import pytest
from django.core.exceptions import ValidationError
from django.db import IntegrityError, connection, transaction
from django.urls import reverse

from agendamentos.models import (
    AgendamentoEvento,
    AtorTipo,
    Bloqueio,
    FechamentoAgenda,
    MotivoCancelamento,
    Origem,
    ParadaMovel,
    Reserva,
    ReservaFechada,
    StatusAgendamento,
    TipoEvento,
)
from agendamentos.services import fechamento as f
from agendamentos.services.minhas_reservas import reserva_do_tutor
from agendamentos.services.parada_movel import conferir_parada, editar_parada
from agendamentos.services.pix_do_fornecedor import SoODono
from agendamentos.services.remarcacao import RemarcacaoInvalida
from agendamentos.services.reserva import ItemFixo, criar_reserva
from fornecedores.models import AtendimentoRegiao
from notificacoes import services as motor
from notificacoes.models import MensagemEnviada, StatusEntrega, TipoMensagem
from regioes.models import Regiao
from tests import test_reserva as base
from tests.test_remarcacao import pagar
from tests.test_reserva import DIA, declarar, item_fixo, item_movel, local_, outro_cliente, segundo_pet

fixo = base.fixo
movel = base.movel

SAUDE = MotivoCancelamento.SAUDE
OUTRO = MotivoCancelamento.OUTRO


def _texto(html):
    return re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", html)).strip()


@pytest.fixture
def cenario(fixo):
    mel = segundo_pet(fixo.cliente)
    paga = pagar(criar_reserva(fixo.cliente, fixo.fornecedor, [item_fixo(fixo.pet, 10), item_fixo(mel, 11)]))
    rex = outro_cliente()
    aguardando = criar_reserva(rex.cliente, fixo.fornecedor, [item_fixo(rex.pet, 10, profissional=fixo.a2)])
    return SimpleNamespace(
        **vars(fixo), mel=mel, paga=paga, rex=rex, aguardando=aguardando, dono=fixo.membro_dono_a
    )


def fechar(c, *, membro=None, motivo=SAUDE, texto="", de=None, ate=None, dia=DIA):
    """O que a tela faz: lê a lista e devolve, no POST, o que mostrou."""
    lista = f.atingidos(c.fornecedor, dia, de, ate)
    return f.fechar_o_dia(
        membro or c.dono,
        c.fornecedor,
        dia,
        de=de,
        ate=ate,
        motivo=motivo,
        motivo_texto=texto,
        vistos=lista.uuids,
        devolver_visto=lista.devolver_centavos,
    )


def _status(reserva):
    return set(reserva.agendamentos.values_list("status", flat=True))


def _rf(reserva):
    return ReservaFechada.objects.select_related("fechamento", "reserva").get(reserva=reserva)


# ─── Quem é atingido e o que acontece ───


@pytest.mark.django_db
def test_a_lista_separa_quem_pagou_de_quem_aguarda_o_pix_e_soma_o_que_devolver(cenario):
    lista = f.atingidos(cenario.fornecedor, DIA)

    assert (lista.pets, lista.clientes) == (3, 2)
    assert [r.reserva for r in lista.pagas] == [cenario.paga]
    assert [r.reserva for r in lista.sem_pix] == [cenario.aguardando]
    assert lista.devolver_centavos == sum(cenario.paga.agendamentos.values_list("valor_centavos", flat=True))


@pytest.mark.django_db
def test_fechar_cancela_todos_pela_origem_do_pet_shop_com_o_motivo_e_o_fechamento(cenario, relogio):
    fechamento = fechar(cenario)

    assert _status(cenario.paga) == _status(cenario.aguardando) == {StatusAgendamento.CANCELADO}
    eventos = AgendamentoEvento.objects.filter(tipo=TipoEvento.TRANSICAO, para_status=StatusAgendamento.CANCELADO)
    assert eventos.count() == 3
    for evento in eventos:
        assert (evento.origem, evento.ator_tipo, evento.motivo) == (Origem.FORNECEDOR, AtorTipo.FORNECEDOR, SAUDE)
        assert evento.dados["fechamento"] == str(fechamento.uuid)
    # A antecedência contra o combinado: de 16/09 9h a 21/09 10h são 5 dias e 1 hora.
    antecedencias = sorted(e.dados["antecedencia_minutos"] for e in eventos)
    assert antecedencias == [5 * 24 * 60 + 60, 5 * 24 * 60 + 60, 5 * 24 * 60 + 120]
    assert _rf(cenario.paga).desfecho == ReservaFechada.Desfecho.AGUARDANDO
    assert _rf(cenario.paga).valor_centavos == 18000
    assert (_rf(cenario.aguardando).desfecho, _rf(cenario.aguardando).pago) == (ReservaFechada.Desfecho.SEM_PIX, False)
    # Quem não pagou não tem valor: a tela mostra "Aguardando Pix", nunca um número.
    assert _rf(cenario.aguardando).valor_centavos == 0
    # O prazo de remarcar nasce congelado (§4.17): 24 h depois do fechamento.
    assert fechamento.remarcar_ate == relogio.momento + datetime.timedelta(hours=24)


@pytest.mark.django_db
def test_o_dia_fica_fechado_para_venda_na_mesma_transacao(cenario):
    fechar(cenario)

    da_loja = sorted((b.inicio, b.fim) for b in Bloqueio.objects.filter(profissional__isnull=True))
    assert da_loja == [(local_(0), local_(0, dia=DIA + datetime.timedelta(days=1)))]
    assert not Bloqueio.objects.filter(profissional__isnull=False).exists()


@pytest.mark.django_db
def test_o_pet_que_ja_chegou_segura_a_reserva_inteira_e_os_colegas_param_em_volta(cenario):
    """A reserva é a unidade (o Pix é um só): o Thor chegou, Thor e Mel ficam; o Rex
    sai. A loja fecha onde ninguém ficou; o Rafael, onde só a Amanda ficou."""
    thor = cenario.paga.agendamentos.get(pet=cenario.pet)
    thor.chegada_real = local_(9, 50)
    thor.save(update_fields=["chegada_real"])

    lista = f.atingidos(cenario.fornecedor, DIA)
    assert [r.reserva for r in lista.reservas] == [cenario.aguardando]
    assert {a.pet for a in lista.ficam} == {cenario.pet, cenario.mel}

    fechar(cenario)

    assert _status(cenario.paga) == {StatusAgendamento.AGENDADO}
    assert _status(cenario.aguardando) == {StatusAgendamento.CANCELADO}
    da_loja = sorted((b.inicio, b.fim) for b in Bloqueio.objects.filter(profissional__isnull=True))
    assert da_loja == [(local_(0), local_(10)), (local_(12), local_(0, dia=DIA + datetime.timedelta(days=1)))]
    do_rafael = [(b.inicio, b.fim) for b in Bloqueio.objects.filter(profissional=cenario.a2)]
    assert do_rafael == [(local_(10), local_(12))]


@pytest.mark.django_db
def test_o_horario_de_quem_ficou_fecha_quando_ele_sai(cenario):
    """O período fecha junto (§5.3): onde ficou cliente, o pedaço sai da venda quando
    ele sai — como o `fechar_ao_sair` do pedido de remarcação. A Mel cancelada
    depois, a Amanda às 11h não volta a ser vendida num dia fechado."""
    from agendamentos.services import cancelamento
    from agendamentos.services.reserva import ErroDeReserva

    thor = cenario.paga.agendamentos.get(pet=cenario.pet)
    thor.chegada_real = local_(9, 50)
    thor.save(update_fields=["chegada_real"])
    fechar(cenario)
    assert not Bloqueio.objects.filter(profissional=cenario.a).exists()  # ainda com cliente

    mel = cenario.paga.agendamentos.get(pet=cenario.mel)
    cancelamento.cancelar(cenario.paga, [str(mel.uuid)], ator_user=cenario.cliente.user)

    assert [(b.inicio, b.fim) for b in Bloqueio.objects.filter(profissional=cenario.a)] == [(local_(11), local_(12))]
    terceiro = outro_cliente("tutor3")
    with pytest.raises(ErroDeReserva):
        criar_reserva(terceiro.cliente, cenario.fornecedor, [item_fixo(terceiro.pet, 11)])


@pytest.mark.django_db
def test_concluir_cedo_o_atendimento_de_quem_ficou_fecha_o_resto_do_pedaco(cenario, relogio):
    """Quem fica no fechamento é quem já está no banho — e a saída dele é o "Concluir".
    Terminou antes do fim combinado: o resto do pedaço não volta à venda no dia fechado."""
    from agendamentos.services.fila_do_dia import concluir_atendimento

    cenario.paga.agendamentos.filter(pet=cenario.pet).update(
        status=StatusAgendamento.EM_ANDAMENTO, chegada_real=local_(9, 50), inicio_real=local_(10)
    )
    relogio.momento = local_(10, 5)
    fechar(cenario)
    assert not Bloqueio.objects.filter(profissional=cenario.a).exists()

    relogio.momento = local_(10, 40)
    concluir_atendimento(cenario.dono, cenario.paga.agendamentos.get(pet=cenario.pet).uuid)

    assert Bloqueio.objects.filter(profissional=cenario.a, inicio__lte=local_(10, 40), fim__gte=local_(11)).exists()


@pytest.mark.django_db
def test_o_dia_fechado_nao_aceita_reserva_nova(cenario):
    from agendamentos.services.reserva import ErroDeReserva

    terceiro = outro_cliente("tutor3")
    controle = criar_reserva(terceiro.cliente, cenario.fornecedor, [item_fixo(terceiro.pet, 14)])
    controle.agendamentos.update(status=StatusAgendamento.CANCELADO)  # o controle: antes, vendia

    fechar(cenario)

    with pytest.raises(ErroDeReserva):
        criar_reserva(terceiro.cliente, cenario.fornecedor, [item_fixo(terceiro.pet, 14)])


@pytest.mark.django_db
def test_o_pet_no_banho_segura_a_reserva(cenario):
    """O caso mais grave: o pet que está no banho nunca é cancelado pelo fechamento."""
    cenario.paga.agendamentos.filter(pet=cenario.pet).update(
        status=StatusAgendamento.EM_ANDAMENTO, chegada_real=local_(9, 50), inicio_real=local_(10)
    )

    fechar(cenario)

    assert set(cenario.paga.agendamentos.values_list("status", flat=True)) == {
        StatusAgendamento.EM_ANDAMENTO, StatusAgendamento.AGENDADO
    }
    assert not ReservaFechada.objects.filter(reserva=cenario.paga).exists()


@pytest.mark.django_db
@pytest.mark.parametrize("desfecho", [StatusAgendamento.CONCLUIDO, StatusAgendamento.NAO_COMPARECEU])
def test_a_reserva_com_pet_ja_atendido_fica_inteira_e_nao_vira_devolucao(cenario, desfecho):
    """O Pix é um só: o Thor das 10h já teve desfecho, a Mel das 11h ainda vai. Devolver
    "o valor inteiro" devolveria o banho feito; cancelar só a Mel dividiria o Pix. A
    reserva fica, como a do pet que já chegou, e o dono resolve com o cliente."""
    cenario.paga.agendamentos.filter(pet=cenario.pet).update(status=desfecho)

    lista = f.atingidos(cenario.fornecedor, DIA)

    assert cenario.paga not in [r.reserva for r in lista.reservas]
    assert lista.devolver_centavos == 0
    assert {a.pet for a in lista.ficam} == {cenario.mel}
    fechar(cenario)
    assert cenario.paga.agendamentos.get(pet=cenario.mel).status == StatusAgendamento.AGENDADO
    assert not ReservaFechada.objects.filter(reserva=cenario.paga).exists()


@pytest.mark.django_db
def test_o_prazo_da_devolucao_que_o_tutor_le_vem_do_parametro(tutor, cenario, monkeypatch):
    from nucleo.parametros import REGISTRO, Parametro

    monkeypatch.setitem(REGISTRO, "FECHAR_DIA_DEVOLUCAO_HORAS", Parametro(48, "cancelamentos.md §5.3", "teste"))
    fechar(cenario)

    detalhe = _texto(tutor.get(reverse("meu_agendamento", args=[cenario.paga.uuid])).content.decode())
    outro = _texto(tutor.get(reverse("outro_horario", args=[cenario.paga.uuid])).content.decode())

    assert "Em até 48 horas" in detalhe and "24 horas" not in detalhe
    assert "Em até 48 horas" in outro and "24 horas" not in outro


@pytest.mark.django_db
def test_o_prazo_da_devolucao_nasce_congelado_no_fechamento(tutor, cenario, monkeypatch):
    """§4.17: o "em até 24 horas" que o tutor leu é o que vale — mudar o parâmetro
    depois não muda a promessa já feita."""
    from nucleo.parametros import REGISTRO, Parametro

    fechamento = fechar(cenario)
    antes = f.devolver_ate(_rf(cenario.paga))
    monkeypatch.setitem(REGISTRO, "FECHAR_DIA_DEVOLUCAO_HORAS", Parametro(72, "cancelamentos.md §5.3", "teste"))

    assert f.devolver_ate(_rf(cenario.paga)) == antes == fechamento.remarcar_ate + datetime.timedelta(hours=24)
    detalhe = _texto(tutor.get(reverse("meu_agendamento", args=[cenario.paga.uuid])).content.decode())
    assert "Em até 24 horas" in detalhe and "72 horas" not in detalhe


@pytest.mark.django_db
def test_fechar_uma_unidade_nao_toca_a_outra_empresa(cenario):
    """§16.1 — a reserva da empresa B no mesmo dia e hora não entra na lista, não é
    cancelada e a loja dela não é bloqueada."""
    from tests.apoio_agenda import criar_agendamento

    de_b = criar_agendamento(
        cenario, local_(10), local_(11), reserva=cenario.reserva_b_fixo, profissional=cenario.profissional_b,
        pet=cenario.rex.pet, status=StatusAgendamento.AGENDADO,
    )

    lista = f.atingidos(cenario.fornecedor, DIA)
    fechar(cenario)

    assert cenario.reserva_b_fixo not in [r.reserva for r in lista.reservas]
    de_b.refresh_from_db()
    assert de_b.status == StatusAgendamento.AGENDADO
    assert not Bloqueio.objects.filter(fornecedor=cenario.fornecedor_b_fixo).exists()


@pytest.mark.django_db
def test_fechar_de_novo_o_mesmo_dia_nao_cria_outro_fechamento(cenario):
    fechar(cenario)
    bloqueios = Bloqueio.objects.count()

    with pytest.raises(f.FechamentoInvalido, match="Nenhum cliente agendado"):
        f.fechar_o_dia(cenario.dono, cenario.fornecedor, DIA, motivo=SAUDE, vistos=[], devolver_visto=0)

    assert FechamentoAgenda.objects.count() == 1
    assert Bloqueio.objects.count() == bloqueios


@pytest.mark.django_db
def test_o_fechamento_conta_na_confiabilidade_pelo_dia_em_que_cancelou(cenario, relogio):
    """As duas pontas ligadas: o `fechar_o_dia` de verdade alimenta *"Cancelados por
    você"* e *"Seus cancelamentos"* — o dia fechado é futuro, o cancelamento é hoje."""
    from agendamentos.services.confiabilidade import confiabilidade

    fechamento = fechar(cenario)

    c = confiabilidade(cenario.fornecedor, 30, relogio.momento + datetime.timedelta(minutes=1))
    assert c.cancelados_por_voce.quantidade == 3
    assert [(linha.fechamento, linha.pets) for linha in c.fechamentos] == [(fechamento, 3)]


@pytest.mark.django_db
def test_so_o_periodo_escolhido_e_atingido(cenario):
    """Das 11h às 12h: só a reserva com pet nesse período — e ela inteira."""
    lista = f.atingidos(cenario.fornecedor, DIA, datetime.time(11), datetime.time(12))

    assert [r.reserva for r in lista.reservas] == [cenario.paga]
    assert lista.pets == 2


@pytest.mark.django_db
def test_a_lista_que_mudou_entre_a_tela_e_o_toque_nao_fecha_nada(cenario):
    lista = f.atingidos(cenario.fornecedor, DIA)
    terceiro = outro_cliente("tutor3")
    criar_reserva(terceiro.cliente, cenario.fornecedor, [item_fixo(terceiro.pet, 14, profissional=cenario.a2)])

    with pytest.raises(f.FechamentoInvalido, match="A lista mudou"):
        f.fechar_o_dia(
            cenario.dono, cenario.fornecedor, DIA, motivo=SAUDE,
            vistos=lista.uuids, devolver_visto=lista.devolver_centavos,
        )

    assert not FechamentoAgenda.objects.exists()
    assert _status(cenario.paga) == {StatusAgendamento.AGENDADO}
    assert not Bloqueio.objects.exists()
    # O controle: relida a lista, o mesmo toque fecha.
    fechar(cenario)
    assert FechamentoAgenda.objects.count() == 1


@pytest.mark.django_db
def test_o_total_que_mudou_tambem_nao_fecha(cenario):
    lista = f.atingidos(cenario.fornecedor, DIA)

    with pytest.raises(f.FechamentoInvalido, match="A lista mudou"):
        f.fechar_o_dia(
            cenario.dono, cenario.fornecedor, DIA, motivo=SAUDE,
            vistos=lista.uuids, devolver_visto=lista.devolver_centavos - 1,
        )
    assert not FechamentoAgenda.objects.exists()


@pytest.mark.django_db
def test_outro_sem_texto_e_recusado_e_com_texto_passa(cenario):
    with pytest.raises(f.FechamentoInvalido, match="descreva o motivo"):
        fechar(cenario, motivo=OUTRO, texto="   ")
    with pytest.raises(f.FechamentoInvalido, match="Escolha o motivo"):
        fechar(cenario, motivo="")
    assert not FechamentoAgenda.objects.exists()

    fechamento = fechar(cenario, motivo=OUTRO, texto="falta de luz")
    assert fechamento.motivo_texto == "falta de luz"


@pytest.mark.django_db
def test_dia_que_ja_passou_e_recusado(cenario, relogio):
    relogio.momento = local_(0, dia=DIA + datetime.timedelta(days=1))

    with pytest.raises(f.FechamentoInvalido, match="Esse dia já passou"):
        f.atingidos(cenario.fornecedor, DIA)


@pytest.mark.django_db
def test_o_operador_nao_fecha_e_o_dono_de_outra_empresa_nao_alcanca(cenario):
    with pytest.raises(SoODono):
        fechar(cenario, membro=cenario.membro_operador_a_fixo)
    from fornecedores.models import Fornecedor

    with pytest.raises(Fornecedor.DoesNotExist):
        fechar(cenario, membro=cenario.membro_dono_b)
    assert not FechamentoAgenda.objects.exists()


@pytest.mark.django_db
def test_pet_movel_fecha_as_paradas_que_ficaram_sem_cliente(movel):
    parada = declarar(movel, 14, 2)
    pagar(criar_reserva(movel.cliente, movel.fornecedor, [item_movel(movel.pet, parada)], endereco=movel.endereco))
    vazia = movel.parada_a  # 11h, ninguém marcado

    f.fechar_o_dia(
        movel.membro_dono_a, movel.fornecedor, DIA, motivo=MotivoCancelamento.PROBLEMA_NO_VEICULO,
        vistos=f.atingidos(movel.fornecedor, DIA).uuids,
        devolver_visto=f.atingidos(movel.fornecedor, DIA).devolver_centavos,
    )

    assert not ParadaMovel.objects.get(pk=parada.pk).ativa
    assert not ParadaMovel.objects.get(pk=vazia.pk).ativa


@pytest.mark.django_db
def test_pet_movel_a_parada_com_quem_ficou_sai_da_venda_e_os_outros_saem(movel):
    """G122 (b): ficou cliente que já chegou, a parada fica só para ele (sai da venda)."""
    parada = declarar(movel, 14, 3)
    fica = pagar(criar_reserva(movel.cliente, movel.fornecedor, [item_movel(movel.pet, parada)], endereco=movel.endereco))
    fica.agendamentos.update(chegada_real=local_(13, 50))
    rex = outro_cliente(regiao=movel.cidade)
    sai = criar_reserva(rex.cliente, movel.fornecedor, [item_movel(rex.pet, parada)], endereco=rex.endereco)
    lista = f.atingidos(movel.fornecedor, DIA)

    f.fechar_o_dia(
        movel.membro_dono_a, movel.fornecedor, DIA, motivo=SAUDE,
        vistos=lista.uuids, devolver_visto=lista.devolver_centavos,
    )

    parada.refresh_from_db()
    assert (parada.ativa, parada.so_quem_ja_esta) == (True, True)
    assert _status(fica) == {StatusAgendamento.AGENDADO}
    assert _status(sai) == {StatusAgendamento.CANCELADO}


@pytest.mark.django_db
def test_pet_movel_fecha_o_dia_com_cliente_na_cidade_que_saiu_da_area(movel):
    """G137 (c): a cidade saiu de *"Onde atende"* e ficou quem já chegou nela. Fechar
    o dia tira a parada da venda; antes, a cobertura recusava e a tela dava 500."""
    parada = declarar(movel, 14, 2)
    fica = pagar(criar_reserva(movel.cliente, movel.fornecedor, [item_movel(movel.pet, parada)], endereco=movel.endereco))
    fica.agendamentos.update(chegada_real=local_(13, 50))
    rex = outro_cliente(regiao=movel.cidade)
    sai = criar_reserva(rex.cliente, movel.fornecedor, [item_movel(rex.pet, parada)], endereco=rex.endereco)
    AtendimentoRegiao.objects.filter(fornecedor=movel.fornecedor).delete()
    lista = f.atingidos(movel.fornecedor, DIA)

    f.fechar_o_dia(
        movel.membro_dono_a, movel.fornecedor, DIA, motivo=SAUDE,
        vistos=lista.uuids, devolver_visto=lista.devolver_centavos,
    )

    parada.refresh_from_db()
    assert (parada.ativa, parada.so_quem_ja_esta, parada.vagas) == (True, True, 1)
    assert _status(fica) == {StatusAgendamento.AGENDADO}
    assert _status(sai) == {StatusAgendamento.CANCELADO}
    # Voltar a vender confere a cobertura de novo.
    parada.so_quem_ja_esta = False
    with pytest.raises(ValidationError, match="não declarou atender"):
        editar_parada(parada)
    # E a marca não serve para levar a parada a outra cidade fora da área (o form do Admin).
    parada.refresh_from_db()
    parada.regiao = Regiao.objects.create(nome="Outra Cidade", uf="SP", tipo=Regiao.Tipo.CIDADE)
    parada.agendamentos.update(status=StatusAgendamento.CANCELADO)
    with pytest.raises(ValidationError, match="não declarou atender"), transaction.atomic():
        conferir_parada(parada)


# ─── O taxi dog do dia fechado (Q2: *"as viagens do dia são desfeitas junto"*) ───


@pytest.fixture
def ida(cenario):
    """O Thor (da reserva paga) numa ida do taxi dog, ainda sem chegada nem ligação."""
    from agendamentos.models import SentidoViagem
    from agendamentos.services.taxi_dog import adicionar_pet, criar_viagem
    from fornecedores.models import Fornecedor, Profissional

    Fornecedor.objects.filter(pk=cenario.fornecedor.pk).update(
        taxi_dog_modo=Fornecedor.TaxiDogModo.INCLUSO, deslocamento_medio_minutos=30
    )
    Reserva.objects.filter(pk=cenario.paga.pk).update(taxi_dog=True, taxi_dog_valor_centavos=0)
    jorge = Profissional.objects.create(fornecedor=cenario.fornecedor, nome="Jorge", dirige=True)
    viagem = criar_viagem(
        fornecedor=cenario.fornecedor, veiculo=cenario.veiculo_a, motorista=jorge, data=DIA,
        sentido=SentidoViagem.IDA, janela_inicio=local_(9), janela_fim=local_(9, 10),
    )
    adicionar_pet(viagem, cenario.paga.agendamentos.get(pet=cenario.pet))
    return viagem


@pytest.mark.django_db
def test_o_pet_sai_da_viagem_e_a_viagem_vazia_e_desfeita(cenario, ida):
    from agendamentos.models import ParadaTaxiDog, ViagemTaxiDog

    fechar(cenario)

    assert not ParadaTaxiDog.objects.exists()
    assert not ViagemTaxiDog.objects.filter(pk=ida.pk).exists()


@pytest.mark.django_db
def test_a_falha_ao_tirar_da_viagem_nao_desfaz_o_fechamento_e_fica_no_log(cenario, ida, monkeypatch, caplog):
    """§4.23: depois do commit, cada passo no seu `try` — a falha fica registrada e o
    fechamento (que já avisou os clientes) vale."""
    from agendamentos.models import ParadaTaxiDog
    from agendamentos.services import taxi_dog

    def quebra(_parada):
        raise RuntimeError("banco fora do ar")

    monkeypatch.setattr(taxi_dog, "tirar_parada", quebra)

    fechar(cenario)

    assert FechamentoAgenda.objects.count() == 1
    assert _status(cenario.paga) == {StatusAgendamento.CANCELADO}
    assert ParadaTaxiDog.objects.count() == 1
    assert "Tirar o pet da viagem falhou depois do fechamento" in caplog.text


@pytest.mark.django_db
def test_o_fechamento_trava_a_viagem_e_as_paradas_antes_dos_agendamentos(cenario, ida):
    """A parada com história segura a reserva — e essa decisão é tomada sob a trava da
    viagem e das paradas, a mesma do "Cheguei" do motorista (`_tocar`: viagem →
    paradas), e ANTES dos agendamentos: quem tocou primeiro vale, sem ciclo (§10.9)."""
    from django.test.utils import CaptureQueriesContext

    with CaptureQueriesContext(connection) as capturadas:
        fechar(cenario)
    travas = [q["sql"] for q in capturadas.captured_queries if "FOR UPDATE" in q["sql"]]

    def primeira(tabela):
        return next(i for i, sql in enumerate(travas) if f'FROM "{tabela}"' in sql)

    assert (
        primeira("agendamentos_viagemtaxidog")
        < primeira("agendamentos_paradataxidog")
        < primeira("agendamentos_agendamento")
    )


@pytest.mark.django_db
def test_ligar_para_o_tutor_do_pet_cancelado_e_recusado(cenario, ida, monkeypatch):
    """O "Ligar" trava a parada e relê o pet: não nasce prova (G63) numa parada de
    pet que o fechamento cancelou."""
    from django.core.exceptions import ValidationError

    from agendamentos.models import ParadaTaxiDog, TentativaContato
    from agendamentos.services import taxi_dog

    monkeypatch.setattr(taxi_dog, "tirar_parada", lambda _parada: None)  # a parada fica
    fechar(cenario)

    with pytest.raises(ValidationError):
        taxi_dog.registrar_tentativa_contato(ParadaTaxiDog.objects.get())
    assert not TentativaContato.objects.exists()


# ─── O Admin é só leitura (a outra porta) ───


@pytest.mark.django_db
def test_o_admin_mostra_o_fechamento_e_nao_cria_nem_altera(client, cenario):
    from django.contrib.auth import get_user_model

    fechamento = fechar(cenario)
    client.force_login(get_user_model().objects.create_superuser(username="equipe", password=None))

    assert client.get(reverse("admin:agendamentos_fechamentoagenda_changelist")).status_code == 200
    assert client.get(reverse("admin:agendamentos_reservafechada_changelist")).status_code == 200
    assert client.get(reverse("admin:agendamentos_fechamentoagenda_add")).status_code == 403
    alterar = reverse("admin:agendamentos_fechamentoagenda_change", args=[fechamento.pk])
    assert client.post(alterar, {"motivo_texto": "mudei"}).status_code == 403
    fechamento.refresh_from_db()
    assert fechamento.motivo_texto == ""


# ─── O banco segura o que é catastrófico (§4.19) ───


def _imediatas():
    with connection.cursor() as cursor:
        cursor.execute("SET CONSTRAINTS ALL IMMEDIATE")


@pytest.mark.django_db
def test_o_banco_recusa_outro_sem_texto_e_aceita_com_texto(cenario):
    _imediatas()
    with pytest.raises(IntegrityError), transaction.atomic():
        FechamentoAgenda.objects.create(
            fornecedor=cenario.fornecedor, inicio=local_(10), fim=local_(12), dia_todo=False, motivo=OUTRO, motivo_texto="",
            feito_por=cenario.dono.user,
        )
    FechamentoAgenda.objects.create(
        fornecedor=cenario.fornecedor, inicio=local_(10), fim=local_(12), dia_todo=False, motivo=OUTRO, motivo_texto="luz",
        feito_por=cenario.dono.user,
    )


@pytest.mark.django_db
def test_o_banco_recusa_devolucao_sem_pix_e_aceita_a_de_quem_pagou(cenario):
    fechar(cenario)
    _imediatas()
    sem_pix, paga = _rf(cenario.aguardando), _rf(cenario.paga)

    with pytest.raises(IntegrityError), transaction.atomic():
        ReservaFechada.objects.filter(pk=sem_pix.pk).update(
            devolvido_em=local_(9, dia=DIA), devolvido_por=cenario.dono.user
        )
    with pytest.raises(IntegrityError), transaction.atomic():
        ReservaFechada.objects.filter(pk=paga.pk).update(desfecho=ReservaFechada.Desfecho.SEM_PIX)
    with pytest.raises(IntegrityError), transaction.atomic():
        ReservaFechada.objects.filter(pk=sem_pix.pk).update(valor_centavos=9000)
    ReservaFechada.objects.filter(pk=paga.pk).update(devolvido_em=local_(9, dia=DIA), devolvido_por=cenario.dono.user)


# ─── As mensagens (`notificacoes.md` §10) ───


@pytest.mark.django_db
def test_cada_cliente_recebe_uma_mensagem_pelo_que_pagou(cenario, relogio):
    fechar(cenario)

    motor.varrer(relogio.momento)

    fechou = MensagemEnviada.objects.filter(tipo=TipoMensagem.FECHOU_O_DIA)
    # Uma por reserva (§1.1): Thor e Mel, cancelados juntos, são uma mensagem só.
    assert sorted((m.reserva_id, m.template) for m in fechou) == sorted([
        (cenario.paga.pk, "FECHOU_O_DIA_PAGO"),
        (cenario.aguardando.pk, "FECHOU_O_DIA_SEM_PIX"),
    ])
    # Não é a falta de pagamento: o pet shop é que cancelou.
    assert not MensagemEnviada.objects.filter(tipo=TipoMensagem.FALTA_PAGAMENTO).exists()
    # A varredura seguinte não grava de novo.
    antes = MensagemEnviada.objects.count()
    motor.varrer(relogio.momento + datetime.timedelta(minutes=1))
    assert MensagemEnviada.objects.count() == antes


@pytest.mark.django_db
def test_a_mensagem_do_fechamento_fura_a_janela_de_silencio(cenario, relogio):
    """Operacional, como o *"Fornecedor cancelou"* (`notificacoes.md` §3): fechado às
    23h, sai às 23h — não desliza para as 7h."""
    relogio.momento = local_(23, dia=datetime.date(2026, 9, 16))
    fechar(cenario)

    motor.varrer(relogio.momento)

    fechou = MensagemEnviada.objects.filter(tipo=TipoMensagem.FECHOU_O_DIA)
    assert fechou.count() == 2
    assert {m.status_entrega for m in fechou} == {StatusEntrega.SIMULADA}


# ─── Remarcar levando o Pix ───


@pytest.mark.django_db
def test_remarcar_com_o_pix_cria_a_reserva_confirmada_com_o_mesmo_valor_e_os_mesmos_itens(cenario, relogio):
    fechar(cenario)
    rf = _rf(cenario.paga)
    horarios = f.horarios_para_remarcar(rf)
    assert horarios
    inicio = horarios[0][0]

    nova = f.remarcar_com_o_pix(rf, inicio, ator_user=cenario.cliente.user)

    assert nova.originada_de == cenario.paga
    assert _status(nova) == {StatusAgendamento.AGENDADO}
    antigos = {a.pet_id: a for a in cenario.paga.agendamentos.all()}
    for novo in nova.agendamentos.all():
        molde = antigos[novo.pet_id]
        assert novo.valor_centavos == molde.valor_centavos
        assert list(novo.itens.values_list("nome", "preco_centavos")) == list(molde.itens.values_list("nome", "preco_centavos"))
    criados = AgendamentoEvento.objects.filter(agendamento__reserva=nova, tipo=TipoEvento.CRIADO)
    assert {(e.para_status, e.ator_tipo, e.origem) for e in criados} == {
        (StatusAgendamento.AGENDADO, AtorTipo.CLIENTE, Origem.FORNECEDOR)
    }
    rf.refresh_from_db()
    assert (rf.desfecho, rf.reserva_nova) == (ReservaFechada.Desfecho.REMARCOU, nova)
    assert not f.a_devolver(rf)


@pytest.mark.django_db
def test_a_reserva_que_levou_o_pix_nao_recebe_a_m1_e_recebe_o_remarcado(cenario, relogio):
    fechar(cenario)
    rf = _rf(cenario.paga)
    nova = f.remarcar_com_o_pix(rf, f.horarios_para_remarcar(rf)[0][0], ator_user=cenario.cliente.user)
    # O controle: uma reserva comum criada agora recebe a M1.
    comum = criar_reserva(
        cenario.rex.cliente, cenario.fornecedor,
        [item_fixo(cenario.rex.pet, 10, dia=DIA + datetime.timedelta(days=7), profissional=cenario.a2)],
    )

    motor.varrer(relogio.momento)

    assert MensagemEnviada.objects.filter(reserva=comum, tipo=TipoMensagem.M1).exists()
    assert not MensagemEnviada.objects.filter(reserva=nova, tipo=TipoMensagem.M1).exists()
    assert MensagemEnviada.objects.filter(reserva=nova, tipo=TipoMensagem.REMARCADO, faixa=0).count() == 1


@pytest.mark.django_db
def test_a_reserva_que_levou_o_pix_e_foi_remarcada_de_novo_recebe_uma_confirmacao_so(cenario, relogio):
    """Só a última confirma (`notificacoes.md` §10, *"Remarcado"*): o tutor levou o Pix
    e, antes da confirmação sair, remarcou a reserva nova — uma mensagem, a faixa 1."""
    from agendamentos.services.pedido_remarcacao import horarios_livres
    from agendamentos.services.remarcacao import remarcar

    fechar(cenario)
    rf = _rf(cenario.paga)
    nova = f.remarcar_com_o_pix(rf, f.horarios_para_remarcar(rf)[0][0], ator_user=cenario.cliente.user)
    _, movimentos = horarios_livres(nova)[0]
    remarcar(nova, movimentos, ator_user=cenario.cliente.user, ator_tipo=AtorTipo.CLIENTE, origem=Origem.CLIENTE)

    motor.varrer(relogio.momento)

    remarcado = MensagemEnviada.objects.filter(reserva=nova, tipo=TipoMensagem.REMARCADO)
    assert list(remarcado.values_list("faixa", flat=True)) == [1]


@pytest.mark.django_db
def test_remarcar_duas_vezes_ou_depois_do_prazo_e_recusado(cenario, relogio):
    fechar(cenario)
    rf = _rf(cenario.paga)
    inicio = f.horarios_para_remarcar(rf)[0][0]
    f.remarcar_com_o_pix(rf, inicio, ator_user=cenario.cliente.user)

    with pytest.raises(f.FechamentoInvalido, match="já escolheu outro horário"):
        f.remarcar_com_o_pix(_rf(cenario.paga), inicio, ator_user=cenario.cliente.user)
    with pytest.raises(f.FechamentoInvalido, match="já escolheu outro horário"):
        f.preferir_devolucao(_rf(cenario.paga))
    assert Reserva.objects.filter(originada_de=cenario.paga).count() == 1
    assert _rf(cenario.paga).desfecho == ReservaFechada.Desfecho.REMARCOU


@pytest.mark.django_db
def test_um_segundo_antes_do_prazo_ainda_remarca(cenario, relogio):
    """A borda do prazo pelo lado de dentro — o controle do teste abaixo."""
    fechamento = fechar(cenario)
    relogio.momento = fechamento.remarcar_ate - datetime.timedelta(seconds=1)
    rf = _rf(cenario.paga)
    horarios = f.horarios_para_remarcar(rf)
    assert horarios

    f.remarcar_com_o_pix(rf, horarios[0][0], ator_user=cenario.cliente.user)

    assert _rf(cenario.paga).desfecho == ReservaFechada.Desfecho.REMARCOU


@pytest.mark.django_db
def test_depois_de_pedir_a_devolucao_nao_remarca_e_pedir_de_novo_nao_muda_nada(cenario):
    fechar(cenario)
    rf = _rf(cenario.paga)
    inicio = f.horarios_para_remarcar(rf)[0][0]
    primeira = f.preferir_devolucao(rf)

    segunda = f.preferir_devolucao(_rf(cenario.paga))

    assert segunda.decidido_em == primeira.decidido_em
    with pytest.raises(f.FechamentoInvalido, match="Você pediu a devolução"):
        f.remarcar_com_o_pix(_rf(cenario.paga), inicio, ator_user=cenario.cliente.user)
    assert not Reserva.objects.filter(originada_de=cenario.paga).exists()


@pytest.fixture
def com_taxi_dog(cenario):
    """A reserva paga com taxi dog de R$ 25,00 — o Pix é serviços + taxi dog."""
    from fornecedores.models import Fornecedor

    Fornecedor.objects.filter(pk=cenario.fornecedor.pk).update(
        taxi_dog_modo=Fornecedor.TaxiDogModo.COM_TAXA, taxi_dog_preco_centavos=2500, deslocamento_medio_minutos=30
    )
    Reserva.objects.filter(pk=cenario.paga.pk).update(taxi_dog=True, taxi_dog_valor_centavos=2500)
    cenario.paga.refresh_from_db()
    return cenario


@pytest.mark.django_db
def test_o_pix_com_taxi_dog_e_conservado_na_devolucao_e_na_reserva_nova(com_taxi_dog):
    """Pix pago = Pix devolvido ou Pix herdado (o equivalente da soma zero no MVP):
    o taxi dog entra uma vez no "devolver", uma vez na reserva nova e uma vez nas Vendas."""
    from agendamentos.services.cancelamento import valor_do_pix
    from financeiro.services.resultado import receita_da_loja

    c = com_taxi_dog
    assert f.atingidos(c.fornecedor, DIA).devolver_centavos == 18000 + 2500
    fechar(c)
    rf = _rf(c.paga)
    assert rf.valor_centavos == 20500

    nova = f.remarcar_com_o_pix(rf, f.horarios_para_remarcar(rf)[0][0], ator_user=c.cliente.user)

    assert (nova.taxi_dog, nova.taxi_dog_valor_centavos) == (True, 2500)
    assert valor_do_pix(nova, list(nova.agendamentos.all())) == rf.valor_centavos
    nova.agendamentos.update(status=StatusAgendamento.CONCLUIDO)
    assert receita_da_loja(c.fornecedor, datetime.date(2026, 9, 1)) == 20500


@pytest.mark.django_db
def test_o_pet_que_o_tutor_ja_cancelou_fica_fora_do_valor_e_da_reserva_nova(cenario):
    from agendamentos.services import cancelamento
    from agendamentos.services.cancelamento import valor_do_pix

    mel = cenario.paga.agendamentos.get(pet=cenario.mel)
    cancelamento.cancelar(cenario.paga, [str(mel.uuid)], ator_user=cenario.cliente.user)
    assert f.atingidos(cenario.fornecedor, DIA).devolver_centavos == 9000

    fechar(cenario)
    rf = _rf(cenario.paga)
    nova = f.remarcar_com_o_pix(rf, f.horarios_para_remarcar(rf)[0][0], ator_user=cenario.cliente.user)

    assert [a.pet for a in nova.agendamentos.all()] == [cenario.pet]
    assert valor_do_pix(nova, list(nova.agendamentos.all())) == rf.valor_centavos == 9000


@pytest.mark.django_db
def test_concluido_o_horario_novo_o_pix_conta_uma_vez_nas_vendas(cenario):
    """O Pix herdado não duplica: a original cancelada fica fora, a nova concluída entra
    com o mesmo valor — no Relatório e no Resultado."""
    from financeiro.services.relatorio import relatorio
    from financeiro.services.resultado import receita_da_loja

    fechar(cenario)
    rf = _rf(cenario.paga)
    nova = f.remarcar_com_o_pix(rf, f.horarios_para_remarcar(rf)[0][0], ator_user=cenario.cliente.user)
    nova.agendamentos.update(status=StatusAgendamento.CONCLUIDO)
    setembro = datetime.date(2026, 9, 1)
    assert min(a.inicio for a in nova.agendamentos.all()).month == 9

    assert receita_da_loja(cenario.fornecedor, setembro) == rf.valor_centavos == 18000
    assert relatorio(cenario.fornecedor, "mes", datetime.date(2026, 9, 16)).vendas_centavos == 18000


@pytest.mark.django_db
def test_depois_do_prazo_nao_ha_horario_e_a_devolucao_entra_no_cartao(cenario, relogio):
    fechamento = fechar(cenario)
    rf = _rf(cenario.paga)
    inicio = f.horarios_para_remarcar(rf)[0][0]
    relogio.momento = fechamento.remarcar_ate

    assert f.horarios_para_remarcar(rf) == []
    with pytest.raises(f.FechamentoInvalido, match="O prazo"):
        f.remarcar_com_o_pix(rf, inicio, ator_user=cenario.cliente.user)
    assert f.a_devolver(rf)
    pendentes = f.devolucoes_pendentes(cenario.dono)
    assert [d.rf for d in pendentes] == [rf]
    assert pendentes[0].devolver_ate == fechamento.remarcar_ate + datetime.timedelta(hours=24)


@pytest.mark.django_db
def test_horario_ocupado_no_caminho_e_recusado_sem_criar_nada(cenario, monkeypatch):
    """Outro cliente pega o horário entre a tela e o toque, e a releitura ainda
    o mostra livre (a tela velha): a trava e a constraint seguram."""
    fechar(cenario)
    rf = _rf(cenario.paga)
    plano = f.horarios_para_remarcar(rf)
    inicio, movimentos = plano[0]
    primeiro = min(movimentos, key=lambda m: m.inicio)
    terceiro = outro_cliente("tutor3")
    criar_reserva(
        terceiro.cliente, cenario.fornecedor,
        [ItemFixo(pet=terceiro.pet, inicio=primeiro.inicio, servicos=[base._banho()], profissional=primeiro.profissional)],
    )
    monkeypatch.setattr(f, "horarios_para_remarcar", lambda _rf, **_: plano)  # T-095: o toque passa `pet_livre`

    with pytest.raises(RemarcacaoInvalida, match="acabou de ser ocupado"):
        f.remarcar_com_o_pix(rf, inicio, ator_user=cenario.cliente.user)
    assert not Reserva.objects.filter(originada_de=cenario.paga).exists()
    assert _rf(cenario.paga).desfecho == ReservaFechada.Desfecho.AGUARDANDO


@pytest.mark.django_db
def test_o_pet_que_faleceu_nao_ganha_horario_novo(cenario):
    """A reserva nova passa pelo portão da criação (T-063): pet falecido não entra."""
    from pets.models import Pet

    fechar(cenario)
    rf = _rf(cenario.paga)
    inicio = f.horarios_para_remarcar(rf)[0][0]
    Pet.objects.filter(pk=cenario.mel.pk).update(falecido_em=local_(8))

    with pytest.raises(RemarcacaoInvalida, match="não está mais na sua conta"):
        f.remarcar_com_o_pix(rf, inicio, ator_user=cenario.cliente.user)
    assert not Reserva.objects.filter(originada_de=cenario.paga).exists()


@pytest.mark.django_db
def test_o_pix_herdado_diferente_do_valor_da_reserva_nova_nao_remarca(cenario):
    """Pix pago = Pix herdado: se a conta não fecha, nada é gravado, e a falha é
    barulhenta (§4.23) — nunca uma reserva nova com outro valor."""
    fechar(cenario)
    rf = _rf(cenario.paga)
    inicio = f.horarios_para_remarcar(rf)[0][0]
    ReservaFechada.objects.filter(pk=rf.pk).update(valor_centavos=rf.valor_centavos + 1)
    rf.refresh_from_db()

    with pytest.raises(RuntimeError, match="Pix herdado"):
        f.remarcar_com_o_pix(rf, inicio, ator_user=cenario.cliente.user)
    assert not Reserva.objects.filter(originada_de=cenario.paga).exists()
    assert _rf(cenario.paga).desfecho == ReservaFechada.Desfecho.AGUARDANDO


@pytest.mark.django_db
def test_o_pet_ja_agendado_no_horario_escolhido_vira_mensagem_na_tela(tutor, cenario):
    """O Thor já marcado no mesmo horário (com o outro profissional): a conferência sob
    a trava recusa (`PetJaAgendado`) — a tela diz, sem erro 500 (§10.6)."""
    fechar(cenario)
    inicio, movimentos = f.horarios_para_remarcar(_rf(cenario.paga))[0]
    do_thor = next(m for m in movimentos if m.agendamento.pet_id == cenario.pet.pk)
    colega = cenario.a2 if do_thor.profissional == cenario.a else cenario.a
    criar_reserva(
        cenario.cliente, cenario.fornecedor,
        [ItemFixo(pet=cenario.pet, inicio=do_thor.inicio, servicos=[base._banho()], profissional=colega)],
    )

    resposta = tutor.post(reverse("outro_horario", args=[cenario.paga.uuid]), {"inicio": inicio.isoformat()})

    # A recusa desta tela é 409 com a mensagem (a convenção dela), nunca 500.
    assert resposta.status_code == 409
    assert "Thor já tem um agendamento" in _texto(resposta.content.decode())
    assert not Reserva.objects.filter(originada_de=cenario.paga).exists()
    assert _rf(cenario.paga).desfecho == ReservaFechada.Desfecho.AGUARDANDO


@pytest.mark.django_db
def test_a_lista_nao_oferece_o_horario_em_que_o_pet_ja_esta_agendado(cenario):
    """T-095 (A104) — o molde são os pets CANCELADOS pelo fechamento: a lista lê o
    agendamento novo do Thor e deixa o horário de fora; o plano do toque ainda o tem,
    para o motor dizer por quê (o controle)."""
    fechar(cenario)
    rf = _rf(cenario.paga)
    inicio, movimentos = f.horarios_para_remarcar(rf)[0]
    do_thor = next(m for m in movimentos if m.agendamento.pet_id == cenario.pet.pk)
    colega = cenario.a2 if do_thor.profissional == cenario.a else cenario.a
    criar_reserva(
        cenario.cliente, cenario.fornecedor,
        [ItemFixo(pet=cenario.pet, inicio=do_thor.inicio, servicos=[base._banho()], profissional=colega)],
    )

    assert inicio not in dict(f.horarios_para_remarcar(rf))
    assert inicio in dict(f.horarios_para_remarcar(rf, pet_livre=False))


# ─── A devolução ───


@pytest.mark.django_db
def test_prefiro_a_devolucao_vai_ao_cartao_e_devolvi_o_pix_tira(cenario, relogio):
    fechar(cenario)
    rf = _rf(cenario.paga)
    assert f.devolucoes_pendentes(cenario.dono) == []

    f.preferir_devolucao(rf)

    assert [d.rf.pk for d in f.devolucoes_pendentes(cenario.dono)] == [rf.pk]
    assert f.devolucoes_pendentes(cenario.membro_operador_a_fixo) == []
    assert f.devolucoes_pendentes(cenario.membro_dono_b) == []  # §16.1
    with pytest.raises(SoODono):
        f.registrar_devolucao(cenario.membro_operador_a_fixo, rf.uuid, rf.valor_centavos)
    with pytest.raises(ReservaFechada.DoesNotExist):
        f.registrar_devolucao(cenario.membro_dono_b, rf.uuid, rf.valor_centavos)

    f.registrar_devolucao(cenario.dono, rf.uuid, rf.valor_centavos)

    assert f.devolucoes_pendentes(cenario.dono) == []
    rf.refresh_from_db()
    assert rf.devolvido_por == cenario.dono.user


@pytest.mark.django_db
def test_devolvi_o_pix_depois_do_prazo_sem_pedido_e_registrar_de_novo_nao_muda(cenario, relogio):
    fechamento = fechar(cenario)
    relogio.momento = fechamento.remarcar_ate
    rf = _rf(cenario.paga)

    primeira = f.registrar_devolucao(cenario.dono, rf.uuid, rf.valor_centavos)
    relogio.momento += datetime.timedelta(minutes=5)
    segunda = f.registrar_devolucao(cenario.dono, rf.uuid, 1)

    assert primeira.devolvido_em == segunda.devolvido_em == fechamento.remarcar_ate
    assert f.devolucoes_pendentes(cenario.dono) == []


@pytest.mark.django_db
def test_devolvi_o_pix_antes_do_prazo_do_cliente_e_recusado(cenario):
    fechar(cenario)

    with pytest.raises(f.FechamentoInvalido, match="ainda pode escolher"):
        f.registrar_devolucao(cenario.dono, _rf(cenario.paga).uuid, 100)
    with pytest.raises(f.FechamentoInvalido, match="Não há valor a devolver"):
        f.registrar_devolucao(cenario.dono, _rf(cenario.aguardando).uuid, 100)


# ─── As telas do painel ───


@pytest.fixture
def dono(client, cenario):
    client.force_login(cenario.dono.user)
    return client


def _url_fechar():
    return reverse("fechar_o_dia")


@pytest.mark.django_db
def test_a_tela_mostra_a_lista_e_o_post_fecha_e_leva_ao_fechamento(dono, cenario):
    params = {"unidade": cenario.fornecedor.uuid, "dia": DIA.isoformat()}
    tela = dono.get(_url_fechar(), params)
    texto = _texto(tela.content.decode())

    assert tela.status_code == 200
    assert "3 pets de 2 clientes agendados" in texto
    assert "1 já pagou · devolver R$ 180,00" in texto
    assert "1 ainda não pagou: nada a devolver" in texto
    assert "Cancelar e avisar 2 clientes" in texto
    assert "automaticamente" not in texto.lower()

    lista = f.atingidos(cenario.fornecedor, DIA)
    resposta = dono.post(
        _url_fechar(),
        {**params, "motivo": SAUDE, "pet": lista.uuids, "devolver": lista.devolver_centavos},
    )

    fechamento = FechamentoAgenda.objects.get()
    assert resposta.status_code == 302
    assert resposta.url == reverse("fechamento", args=[fechamento.uuid])
    pagina = _texto(dono.get(resposta.url).content.decode())
    assert "Aguardando o cliente" in pagina
    assert "Sem nada a devolver" in pagina
    assert "Não tinha pago" in pagina


@pytest.mark.django_db
def test_a_tela_recusa_outro_sem_texto_sem_fechar(dono, cenario):
    lista = f.atingidos(cenario.fornecedor, DIA)
    dados = {"unidade": cenario.fornecedor.uuid, "dia": DIA.isoformat(), "pet": lista.uuids,
             "devolver": lista.devolver_centavos}

    recusa = dono.post(_url_fechar(), {**dados, "motivo": OUTRO, "motivo_texto": ""})

    assert recusa.status_code == 409
    assert "descreva o motivo" in recusa.content.decode()
    assert not FechamentoAgenda.objects.exists()
    assert dono.post(_url_fechar(), {**dados, "motivo": OUTRO, "motivo_texto": "luz"}).status_code == 302


@pytest.mark.django_db
def test_periodo_sem_cliente_leva_ao_fechar_horario(dono, cenario):
    texto = _texto(dono.get(_url_fechar(), {"unidade": cenario.fornecedor.uuid, "dia": "2026-09-28"}).content.decode())

    assert "Nenhum cliente agendado nesse período." in texto
    assert "Fechar horário" in texto


@pytest.mark.django_db
def test_o_operador_leva_403_em_todas_as_portas_e_nao_ve_o_atalho(client, cenario):
    fechamento = fechar(cenario)
    rf = _rf(cenario.paga)
    client.force_login(cenario.membro_operador_a_fixo.user)

    assert client.get(_url_fechar(), {"dia": DIA.isoformat()}).status_code == 403
    assert client.post(_url_fechar(), {"dia": DIA.isoformat(), "motivo": SAUDE}).status_code == 403
    assert client.get(reverse("fechamento", args=[fechamento.uuid])).status_code == 403
    assert client.post(reverse("devolvi_o_pix", args=["fechamento", rf.uuid])).status_code == 403
    agenda = client.get(reverse("agenda_do_dia"), {"dia": DIA.isoformat()}).content.decode()
    assert "data-fechar-este-dia" not in agenda
    # O controle: o dono vê o atalho no mesmo dia.
    client.force_login(cenario.dono.user)
    assert "data-fechar-este-dia" in client.get(reverse("agenda_do_dia"), {"dia": DIA.isoformat()}).content.decode()


@pytest.mark.django_db
def test_o_fechamento_de_outra_empresa_e_404(client, cenario):
    fechamento = fechar(cenario)
    rf = _rf(cenario.paga)
    client.force_login(cenario.membro_dono_b.user)

    assert client.get(reverse("fechamento", args=[fechamento.uuid])).status_code == 404
    assert client.post(reverse("devolvi_o_pix", args=["fechamento", rf.uuid])).status_code == 404


@pytest.mark.django_db
def test_o_fechamento_so_sai_do_servico_para_o_dono_da_empresa(cenario):
    """§16.2 no serviço, não só na view: o OPERADOR não lê o valor de cada reserva."""
    fechamento = fechar(cenario)

    assert f.fechamento_do_dono(cenario.dono, fechamento.uuid) == fechamento
    assert f.fechamento_do_dono(cenario.membro_dono_b, fechamento.uuid) is None
    with pytest.raises(SoODono):
        f.fechamento_do_dono(cenario.membro_operador_a_fixo, fechamento.uuid)


@pytest.mark.django_db
def test_o_cartao_devolver_pelo_pix_aparece_na_agenda_do_dono(dono, cenario):
    fechar(cenario)
    rf = _rf(cenario.paga)
    f.preferir_devolucao(rf)

    agenda = dono.get(reverse("agenda_do_dia")).content.decode()

    assert f'data-devolver-linha="{rf.uuid}"' in agenda
    resposta = dono.post(reverse("devolvi_o_pix", args=["fechamento", rf.uuid]), {"voltar": "agenda", "valor": "180,00"})
    assert resposta.url == reverse("agenda_do_dia")
    depois = dono.get(reverse("agenda_do_dia")).content.decode()
    # Sai das linhas a devolver e fica como recibo do dia (V4).
    assert "data-devolver-linha" not in depois
    assert f'data-devolvida="{rf.uuid}"' in depois


@pytest.mark.django_db
def test_a_recusa_do_fechar_horario_leva_ao_fechar_com_os_clientes(dono, cenario):
    """P5: as portas antigas continuam recusando horário com cliente — e agora
    apontam para esta."""
    dados = {"unidade": cenario.fornecedor.uuid, "data": DIA.isoformat(), "modo": "horarios", "de": "09:00", "ate": "12:00"}

    recusa = dono.post(reverse("horarios_fechar"), dados).content.decode()

    assert "data-fechar-com-clientes" in recusa
    assert "periodo=1&amp;de=09:00&amp;ate=12:00" in recusa
    assert not Bloqueio.objects.exists()


# ─── As telas do tutor ───


@pytest.fixture
def tutor(client, cenario):
    client.force_login(cenario.cliente.user)
    return client


@pytest.mark.django_db
@pytest.mark.parametrize("tela", ["meu_agendamento", "reserva_criada"])
def test_a_reserva_paga_fechada_nunca_diz_que_o_pix_nao_chegou(tutor, cenario, tela):
    fechar(cenario)

    texto = _texto(tutor.get(reverse(tela, args=[cenario.paga.uuid])).content.decode())

    assert f"O {cenario.fornecedor.nome} precisou cancelar o atendimento." in texto
    assert "não recebeu o Pix" not in texto
    assert "automaticamente" not in texto.lower()
    assert "Escolher outro horário" in texto
    assert "devolve pelo Pix · R$ 180,00" in texto


@pytest.mark.django_db
def test_a_lista_do_tutor_leva_a_escolher_outro_horario(tutor, cenario):
    fechar(cenario)

    html = tutor.get(reverse("meus_agendamentos")).content.decode()

    assert reverse("outro_horario", args=[cenario.paga.uuid]) in html
    assert f"O {cenario.fornecedor.nome} precisou cancelar." in _texto(html)


@pytest.mark.django_db
def test_a_reserva_sem_pix_fechada_nao_tem_nada_a_pagar(client, cenario):
    fechar(cenario)
    client.force_login(cenario.rex.cliente.user)

    texto = _texto(client.get(reverse("meu_agendamento", args=[cenario.aguardando.uuid])).content.decode())

    assert "Como o Pix ainda não tinha sido feito, não há nada a pagar." in texto
    assert "não recebeu o Pix" not in texto
    # Sem Pix não há "outro horário levando o Pix".
    assert client.get(reverse("outro_horario", args=[cenario.aguardando.uuid])).status_code == 404


@pytest.mark.django_db
def test_a_reserva_sem_pix_fechada_diz_o_que_fazer_se_o_pix_ja_foi_feito(client, cenario):
    """`cancelamentos.md` §3, exceção 1: o Pix feito e ainda não confirmado é devolvido
    — a tela leva ao pet shop, como a da reserva expirada."""
    fechar(cenario)
    client.force_login(cenario.rex.cliente.user)

    texto = _texto(client.get(reverse("meu_agendamento", args=[cenario.aguardando.uuid])).content.decode())

    assert f"Se você já fez o Pix, fale com o {cenario.fornecedor.nome}" in texto


@pytest.mark.django_db
def test_o_tutor_escolhe_outro_horario_pela_tela(tutor, cenario):
    fechar(cenario)
    url = reverse("outro_horario", args=[cenario.paga.uuid])
    tela = tutor.get(url)
    assert tela.status_code == 200
    assert "Prefiro a devolução" in tela.content.decode()
    inicio = f.horarios_para_remarcar(_rf(cenario.paga))[0][0]

    resposta = tutor.post(url, {"inicio": inicio.isoformat()})

    nova = Reserva.objects.get(originada_de=cenario.paga)
    assert resposta.url == reverse("meu_agendamento", args=[nova.uuid])
    assert "Você escolheu outro horário" in _texto(tutor.get(reverse("meu_agendamento", args=[cenario.paga.uuid])).content.decode())


@pytest.mark.django_db
def test_o_outro_horario_de_outro_tutor_e_404_e_o_post_nao_muda_nada(client, cenario):
    fechar(cenario)
    inicio = f.horarios_para_remarcar(_rf(cenario.paga))[0][0]
    client.force_login(cenario.rex.cliente.user)
    url = reverse("outro_horario", args=[cenario.paga.uuid])

    assert client.get(url).status_code == 404
    assert client.post(url, {"acao": "devolucao"}).status_code == 404
    assert client.post(url, {"inicio": inicio.isoformat()}).status_code == 404
    assert _rf(cenario.paga).desfecho == ReservaFechada.Desfecho.AGUARDANDO
    assert not Reserva.objects.filter(originada_de=cenario.paga).exists()


@pytest.mark.django_db
def test_prefiro_a_devolucao_pela_tela(tutor, cenario):
    fechar(cenario)

    tutor.post(reverse("outro_horario", args=[cenario.paga.uuid]), {"acao": "devolucao", "confirmado": "1"})

    assert _rf(cenario.paga).desfecho == ReservaFechada.Desfecho.DEVOLUCAO_PEDIDA
    r = reserva_do_tutor(cenario.cliente, cenario.paga.uuid)
    assert not r.remarcar_levando_o_pix
