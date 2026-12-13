"""As mensagens que nascem de um evento, e dois consertos da régua — T-088
(`docs/notificacoes.md` §1.1, §6.1, §10 · `docs/arch/motor-notificacoes.md` §15.1, §15.2).

O que se prova, por risco:
- **uma vez por evento** (§15.2): cada uma das cinco — *Pix confirmado*, *Reserva cancelada
  por falta de pagamento* (também a expirada), *Serviço concluído*, *Não comparecimento
  declarado* e *Móvel — sua vez* — sai numa linha só, mesmo com duas varreduras;
- **a janela do template** (§3, §10): a que respeita desliza para as 7h; a que não respeita
  sai na hora, às 21h31;
- **por pet × por reserva** (§1.1): conclusão, ausência e *"sua vez"* são de um pet; os dois
  do Pix, da reserva — dois pets, uma mensagem;
- **o *"sua vez"*** (§6.1, decisão da Thábata de 11/12/2026): o seguinte imediato da fila da
  van, quando o anterior conclui — nunca no Pet Shop, nunca para quem a van já alcançou, nunca
  para o primeiro do dia (G126); e a folha da conclusão chama o mesmo pet que o motor;
- **a M1 com o Pix vencido** (A60): depois de `pix_expira_em`, `SUPRIMIDA` com motivo —
  nunca `SIMULADA` pedindo o Pix que já não vale;
- **a varredura não cai inteira** (A61): uma reserva ou um evento que estoura vai ao log com
  o id da reserva, as outras são gravadas, e a passada termina com erro (§4.23).

Os eventos nascem pelos serviços de verdade (*"Recebi o Pix"*, a expiração, a conclusão...),
com o relógio da suíte (`relogio`) no instante de cada um: o motor lê o evento.
"""

import datetime
import logging
import re

import pytest
from django.contrib.auth import get_user_model

from agendamentos.models import (
    Agendamento,
    AtorTipo,
    Origem,
    ParadaMovel,
    Reserva,
    StatusAgendamento,
)
from agendamentos.services import fila_do_dia as fila
from agendamentos.services.eventos import transicionar
from agendamentos.services.expiracao_pix import expirar_pix_vencidos
from agendamentos.services.pix_do_fornecedor import cancelar_por_falta_de_pagamento, receber_pix
from contas.models import PerfilCliente
from fornecedores.models import Fornecedor, Van
from notificacoes import services as motor
from notificacoes.models import MensagemEnviada, MotivoSupressao, StatusEntrega, TipoMensagem
from nucleo.tempo import fuso_parede
from pets.models import Raca, Sexo
from pets.services import criar_pet
from tests.apoio_agenda import HOJE
from tests.apoio_celular import celular_unico

pytestmark = pytest.mark.django_db

AMANHA = HOJE + datetime.timedelta(days=1)
URL = "/painel/agenda/"


def local_(hora, minuto=0, dia=HOJE):
    return datetime.datetime.combine(dia, datetime.time(hora, minuto), tzinfo=fuso_parede())


@pytest.fixture
def d(duas_empresas, relogio):
    duas_empresas.relogio = relogio
    return duas_empresas


def _reserva(d, fornecedor, tutor, *, criada=None, taxi_dog=False):
    """A reserva nasce no relógio: `criado_em` e `pix_expira_em` saem dele."""
    if criada is not None:
        d.relogio.momento = criada
    usuario = get_user_model().objects.create_user(username=tutor, first_name=tutor.capitalize())
    cliente = PerfilCliente.objects.create(user=usuario, telefone=celular_unico())
    return Reserva.objects.create(
        fornecedor=fornecedor,
        cliente=cliente,
        taxi_dog=taxi_dog,
        taxi_dog_valor_centavos=0 if taxi_dog else None,
    )


def _pet(d, reserva, nome, inicio, *, status=StatusAgendamento.AGENDADO, recurso=None):
    pet = criar_pet(
        cliente=reserva.cliente,
        nome=nome,
        especie="CAO",
        raca=Raca.objects.get(nome="Labrador Retriever", especie="CAO"),
        peso_kg="30.00",
        data_nascimento=datetime.date(2022, 1, 1),
        sexo=Sexo.MACHO,
    )
    if reserva.fornecedor.tipo == Fornecedor.Tipo.MOVEL:
        local = inicio.astimezone(fuso_parede())
        parada, _ = ParadaMovel.objects.get_or_create(
            fornecedor=reserva.fornecedor,
            regiao=d.regiao,
            data=local.date(),
            horario_inicio=local.time(),
            defaults={"vagas": 2},
        )
        campos = {"van": recurso or d.van_a, "parada_movel": parada}
    else:
        campos = {"profissional": recurso or d.profissional_a}
    em_andamento = status == StatusAgendamento.EM_ANDAMENTO
    return Agendamento.objects.create(
        reserva=reserva,
        pet=pet,
        inicio=inicio,
        fim=inicio + datetime.timedelta(minutes=45),
        status=status,
        chegada_real=inicio if em_andamento else None,
        inicio_real=inicio if em_andamento else None,
        valor_centavos=9000,
        porte=pet.porte,
        pelagem=pet.pelagem,
        peso_kg=pet.peso_kg,
        condicoes_aplicadas=[],
        buffer_minutos=0,
        **campos,
    )


# ─── os eventos, pelos serviços de verdade ───


def _receber_pix(d, reserva, momento):
    d.relogio.momento = momento
    receber_pix(d.membro_dono_a, reserva.uuid)


def _cancelar_por_falta(d, reserva, momento):
    d.relogio.momento = momento
    cancelar_por_falta_de_pagamento(d.membro_dono_a, reserva.uuid)


def _expirar(d, momento):
    d.relogio.momento = momento
    expirar_pix_vencidos(momento)


def _concluir(d, agendamento, momento, membro=None):
    d.relogio.momento = momento
    fila.concluir_atendimento(membro or d.membro_dono_a, agendamento.uuid, momento=momento)


def _declarar_ausencia(d, agendamento, momento):
    d.relogio.momento = momento
    fila.declarar_nao_comparecimento(d.membro_dono_a, agendamento.uuid, momento=momento)


def _linhas(reserva, tipo):
    return list(MensagemEnviada.objects.filter(reserva=reserva, tipo=tipo))


# ─── cada evento às 21h30: fora da janela de silêncio (07h–21h) ───


def _cena_pix_confirmado(d):
    reserva = _reserva(d, d.fornecedor_a_fixo, "tata", criada=local_(21, 20))
    _pet(d, reserva, "Thor", local_(10, dia=AMANHA), status=StatusAgendamento.AGUARDANDO_PAGAMENTO)
    _receber_pix(d, reserva, local_(21, 30))
    return reserva, None


def _cena_cancelada(d):
    reserva = _reserva(d, d.fornecedor_a_fixo, "tata", criada=local_(21, 20))
    _pet(d, reserva, "Thor", local_(10, dia=AMANHA), status=StatusAgendamento.AGUARDANDO_PAGAMENTO)
    _cancelar_por_falta(d, reserva, local_(21, 30))
    return reserva, None


def _cena_expirada(d):
    reserva = _reserva(d, d.fornecedor_a_fixo, "tata", criada=local_(21, 10))  # o Pix vale até 21h30
    _pet(d, reserva, "Thor", local_(10, dia=AMANHA), status=StatusAgendamento.AGUARDANDO_PAGAMENTO)
    _expirar(d, local_(21, 30))
    return reserva, None


def _cena_concluido(d):
    reserva = _reserva(d, d.fornecedor_a_fixo, "tata")
    thor = _pet(d, reserva, "Thor", local_(20), status=StatusAgendamento.EM_ANDAMENTO)
    _concluir(d, thor, local_(21, 30))
    return reserva, thor


def _cena_nao_compareceu(d):
    reserva = _reserva(d, d.fornecedor_a_fixo, "tata")
    thor = _pet(d, reserva, "Thor", local_(20))  # o prazo do cliente termina às 21h
    _declarar_ausencia(d, thor, local_(21, 30))
    return reserva, thor


def _cena_sua_vez(d):
    rex = _pet(d, _reserva(d, d.fornecedor_a_movel, "ana"), "Rex", local_(20), status=StatusAgendamento.EM_ANDAMENTO)
    bob_da_reserva = _reserva(d, d.fornecedor_a_movel, "bia")
    bob = _pet(d, bob_da_reserva, "Bob", local_(21))
    _concluir(d, rex, local_(21, 30))
    return bob_da_reserva, bob


@pytest.mark.parametrize(
    ("cena", "tipo", "respeita_janela"),
    [
        (_cena_pix_confirmado, TipoMensagem.PIX_CONFIRMADO, True),
        (_cena_cancelada, TipoMensagem.FALTA_PAGAMENTO, False),
        (_cena_expirada, TipoMensagem.FALTA_PAGAMENTO, False),
        (_cena_concluido, TipoMensagem.CONCLUIDO, True),
        (_cena_nao_compareceu, TipoMensagem.NAO_COMPARECEU, True),
        (_cena_sua_vez, TipoMensagem.CHAMADA_FILA, False),
    ],
    ids=["pix-confirmado", "cancelada", "expirada", "concluido", "nao-compareceu", "sua-vez"],
)
def test_cada_evento_sai_uma_vez_com_a_janela_do_template(d, cena, tipo, respeita_janela):
    reserva, agendamento = cena(d)

    motor.varrer(local_(21, 31))
    motor.varrer(local_(21, 32))
    if respeita_janela:
        assert _linhas(reserva, tipo) == []  # desliza para frente, nunca sai fora da janela
        motor.varrer(local_(7, dia=AMANHA))
        motor.varrer(local_(7, 1, dia=AMANHA))
        esperado = local_(7, dia=AMANHA)
    else:
        esperado = local_(21, 31)  # operacional: fura a janela

    [linha] = _linhas(reserva, tipo)  # duas varreduras, uma linha
    assert linha.agendamento == agendamento  # por pet (§1.1) ou da reserva (None)
    assert (linha.status_entrega, linha.enviada_em) == (StatusEntrega.SIMULADA, esperado)


# ─── por pet × por reserva (§1.1) ───


def test_os_dois_do_pix_sao_da_reserva_dois_pets_uma_mensagem(d):
    confirmada = _reserva(d, d.fornecedor_a_fixo, "tata", criada=local_(9))
    _pet(d, confirmada, "Thor", local_(15), status=StatusAgendamento.AGUARDANDO_PAGAMENTO)
    _pet(d, confirmada, "Lulu", local_(16), status=StatusAgendamento.AGUARDANDO_PAGAMENTO)
    expirada = _reserva(d, d.fornecedor_a_fixo, "bia", criada=local_(9))
    _pet(d, expirada, "Rex", local_(17), status=StatusAgendamento.AGUARDANDO_PAGAMENTO)
    _pet(d, expirada, "Mel", local_(18), status=StatusAgendamento.AGUARDANDO_PAGAMENTO)

    _receber_pix(d, confirmada, local_(9, 5))
    _expirar(d, local_(9, 20))
    motor.varrer(local_(9, 21))
    motor.varrer(local_(9, 22))

    assert [m.agendamento for m in _linhas(confirmada, TipoMensagem.PIX_CONFIRMADO)] == [None]
    assert [m.agendamento for m in _linhas(expirada, TipoMensagem.FALTA_PAGAMENTO)] == [None]


def test_conclusao_e_ausencia_sao_de_um_pet(d):
    reserva = _reserva(d, d.fornecedor_a_fixo, "tata")
    thor = _pet(d, reserva, "Thor", local_(10), status=StatusAgendamento.EM_ANDAMENTO)
    lulu = _pet(d, reserva, "Lulu", local_(11))

    _concluir(d, thor, local_(10, 40))
    motor.varrer(local_(10, 41))
    assert [m.agendamento for m in _linhas(reserva, TipoMensagem.CONCLUIDO)] == [thor]
    assert _linhas(reserva, TipoMensagem.NAO_COMPARECEU) == []

    _declarar_ausencia(d, lulu, local_(12, 5))  # o prazo da Lulu terminou às 12h
    motor.varrer(local_(12, 6))
    motor.varrer(local_(12, 7))
    assert [m.agendamento for m in _linhas(reserva, TipoMensagem.CONCLUIDO)] == [thor]
    assert [m.agendamento for m in _linhas(reserva, TipoMensagem.NAO_COMPARECEU)] == [lulu]


@pytest.mark.parametrize(("taxi_dog", "template"), [(False, "CONCLUIDO"), (True, "CONCLUIDO_TAXI_DOG")])
def test_conclusao_com_taxi_dog_usa_a_variante_a_caminho_de_casa(d, taxi_dog, template):
    """§10, *Serviço concluído*: "Com taxi dog, trocar por: '…e já está a caminho de casa.'"."""
    reserva = _reserva(d, d.fornecedor_a_fixo, "tata", taxi_dog=taxi_dog)
    thor = _pet(d, reserva, "Thor", local_(10), status=StatusAgendamento.EM_ANDAMENTO)
    _concluir(d, thor, local_(10, 40))
    motor.varrer(local_(10, 41))
    assert [m.template for m in _linhas(reserva, TipoMensagem.CONCLUIDO)] == [template]


# ─── o Pix confirmado: aviso antes do atendimento ───


@pytest.mark.parametrize(
    ("hora_do_atendimento", "status", "motivo"),
    [
        (7, StatusEntrega.SUPRIMIDA, MotivoSupressao.JANELA_DE_SILENCIO),  # 21h30 → 7h = o atendimento
        (8, StatusEntrega.SIMULADA, ""),  # controle: 7h < 8h, sai
    ],
)
def test_pix_confirmado_que_desliza_ate_o_atendimento_nao_sai(d, hora_do_atendimento, status, motivo):
    """§3, regra 4, como na M4: a janela empurra o aviso para depois do início — registra."""
    reserva = _reserva(d, d.fornecedor_a_fixo, "tata", criada=local_(21, 20))
    _pet(d, reserva, "Thor", local_(hora_do_atendimento, dia=AMANHA), status=StatusAgendamento.AGUARDANDO_PAGAMENTO)
    _receber_pix(d, reserva, local_(21, 30))
    motor.varrer(local_(7, dia=AMANHA))
    [linha] = _linhas(reserva, TipoMensagem.PIX_CONFIRMADO)
    assert (linha.status_entrega, linha.motivo_supressao) == (status, motivo)


def test_pix_confirmado_de_quem_desistiu_antes_da_janela_nao_sai(d):
    """§15.1: o estado atual manda — confirmado às 21h30, cancelado às 6h, nada às 7h."""
    reserva = _reserva(d, d.fornecedor_a_fixo, "tata", criada=local_(21, 20))
    thor = _pet(d, reserva, "Thor", local_(10, dia=AMANHA), status=StatusAgendamento.AGUARDANDO_PAGAMENTO)
    _receber_pix(d, reserva, local_(21, 30))
    d.relogio.momento = local_(6, dia=AMANHA)
    transicionar(
        thor,
        StatusAgendamento.CANCELADO,
        ator_user=reserva.cliente.user,
        ator_tipo=AtorTipo.CLIENTE,
        origem=Origem.CLIENTE,
    )
    motor.varrer(local_(7, dia=AMANHA))
    assert _linhas(reserva, TipoMensagem.PIX_CONFIRMADO) == []


# ─── a falta de pagamento: só a do Pix ───


def test_cancelamento_que_nao_e_por_falta_de_pagamento_nao_recebe_essa_mensagem(d):
    """O tutor que cancela antes do Pix (T-033) não é *"o pet shop não recebeu o Pix"*. Com
    controle: o *"Cancelar por falta de pagamento"* do dono, na mesma passada, recebe."""
    do_tutor = _reserva(d, d.fornecedor_a_fixo, "tata", criada=local_(9))
    thor = _pet(d, do_tutor, "Thor", local_(15), status=StatusAgendamento.AGUARDANDO_PAGAMENTO)
    do_dono = _reserva(d, d.fornecedor_a_fixo, "bia", criada=local_(9))
    _pet(d, do_dono, "Rex", local_(16), status=StatusAgendamento.AGUARDANDO_PAGAMENTO)

    d.relogio.momento = local_(9, 5)
    transicionar(
        thor,
        StatusAgendamento.CANCELADO,
        ator_user=do_tutor.cliente.user,
        ator_tipo=AtorTipo.CLIENTE,
        origem=Origem.CLIENTE,
    )
    _cancelar_por_falta(d, do_dono, local_(9, 5))
    motor.varrer(local_(9, 6))

    assert _linhas(do_tutor, TipoMensagem.FALTA_PAGAMENTO) == []
    assert len(_linhas(do_dono, TipoMensagem.FALTA_PAGAMENTO)) == 1


def test_reserva_expirada_nao_recebe_a_regua(d):
    """A60: a M1 saiu, o Pix venceu — M2, M3 e M4 nunca, e a expirada ganha a dela."""
    reserva = _reserva(d, d.fornecedor_a_fixo, "tata", criada=local_(9))
    _pet(d, reserva, "Thor", local_(15, dia=HOJE + datetime.timedelta(days=2)), status=StatusAgendamento.AGUARDANDO_PAGAMENTO)
    motor.varrer(local_(9, 1))
    _expirar(d, local_(9, 20))

    depois_de_amanha = HOJE + datetime.timedelta(days=2)
    for momento in (local_(9, 21), local_(15, dia=AMANHA), local_(7, dia=depois_de_amanha), local_(11, dia=depois_de_amanha)):
        motor.varrer(momento)

    tipos = set(MensagemEnviada.objects.filter(reserva=reserva).values_list("tipo", flat=True))
    assert tipos == {TipoMensagem.M1, TipoMensagem.FALTA_PAGAMENTO}


# ─── o "sua vez" (§6.1) ───


@pytest.fixture
def van(d):
    """Van A: Thor 10h (no banho), Bob 11h, Rex 12h. Van A2: Mel 11h."""
    van_2 = Van.objects.create(fornecedor=d.fornecedor_a_movel, apelido="Van A2", placa="AAA2A22")
    d.thor = _pet(d, _reserva(d, d.fornecedor_a_movel, "ana"), "Thor", local_(10), status=StatusAgendamento.EM_ANDAMENTO)
    d.bob = _pet(d, _reserva(d, d.fornecedor_a_movel, "bia"), "Bob", local_(11))
    d.rex = _pet(d, _reserva(d, d.fornecedor_a_movel, "caio"), "Rex", local_(12))
    d.mel = _pet(d, _reserva(d, d.fornecedor_a_movel, "duda"), "Mel", local_(11), recurso=van_2)
    return d


def _chamados():
    return list(
        MensagemEnviada.objects.filter(tipo=TipoMensagem.CHAMADA_FILA).values_list("agendamento", flat=True)
    )


def test_sua_vez_chama_so_o_seguinte_da_mesma_van(van):
    _concluir(van, van.thor, local_(10, 40))
    motor.varrer(local_(10, 41))
    motor.varrer(local_(10, 42))

    [chamada] = MensagemEnviada.objects.filter(tipo=TipoMensagem.CHAMADA_FILA)
    assert (chamada.reserva, chamada.agendamento) == (van.bob.reserva, van.bob)
    assert (chamada.status_entrega, chamada.enviada_em) == (StatusEntrega.SIMULADA, local_(10, 41))
    # O primeiro do dia não é chamado por ninguém (G126); o Rex espera o Bob; a Mel é de outra van.
    assert _chamados() == [van.bob.pk]


@pytest.mark.parametrize("status", [StatusAgendamento.CANCELADO, StatusAgendamento.NAO_COMPARECEU])
def test_sua_vez_pula_quem_saiu_da_fila(van, status):
    """Cancelado e ausente não ocupam a van (`fila_da_van`, a fila do deslize): o seguinte
    imediato do Thor passa a ser o Rex."""
    Agendamento.objects.filter(pk=van.bob.pk).update(status=status)
    _concluir(van, van.thor, local_(10, 40))
    motor.varrer(local_(10, 41))
    assert _chamados() == [van.rex.pk]


def test_duas_conclusoes_na_mesma_passada_chamam_so_quem_ainda_espera(van):
    """Worker parado: Thor e Bob concluem antes da varredura — só o Rex é chamado, uma vez."""
    Agendamento.objects.filter(pk=van.bob.pk).update(
        status=StatusAgendamento.EM_ANDAMENTO, chegada_real=local_(10, 45), inicio_real=local_(10, 45)
    )
    _concluir(van, van.thor, local_(10, 40))
    _concluir(van, van.bob, local_(10, 55))
    motor.varrer(local_(10, 56))
    motor.varrer(local_(10, 57))
    assert _chamados() == [van.rex.pk]


def test_sua_vez_de_uma_empresa_nao_cruza_com_a_outra(van):
    """§16.1: a varredura é da plataforma inteira; a fila é por van, e cada chamada fica na
    reserva do pet chamado — mesmo horário, mesmo minuto, nas duas empresas."""
    thor_b = _pet(
        van, _reserva(van, van.fornecedor_b_movel, "eva"), "Thor", local_(10),
        status=StatusAgendamento.EM_ANDAMENTO, recurso=van.van_b,
    )
    bob_b = _pet(van, _reserva(van, van.fornecedor_b_movel, "fabi"), "Bob", local_(11), recurso=van.van_b)
    _concluir(van, van.thor, local_(10, 40))
    _concluir(van, thor_b, local_(10, 40), membro=van.membro_dono_b)
    motor.varrer(local_(10, 41))
    pares = set(
        MensagemEnviada.objects.filter(tipo=TipoMensagem.CHAMADA_FILA).values_list("reserva", "agendamento")
    )
    assert pares == {(van.bob.reserva_id, van.bob.pk), (bob_b.reserva_id, bob_b.pk)}


def test_sua_vez_nao_existe_no_pet_shop(d):
    """Controle positivo no móvel: o mesmo par, numa van, chama."""
    loja = _reserva(d, d.fornecedor_a_fixo, "tata")
    thor = _pet(d, loja, "Thor", local_(10), status=StatusAgendamento.EM_ANDAMENTO)
    _pet(d, loja, "Lulu", local_(11))
    movel = _reserva(d, d.fornecedor_a_movel, "bia")
    rex = _pet(d, movel, "Rex", local_(10), status=StatusAgendamento.EM_ANDAMENTO)
    mel = _pet(d, movel, "Mel", local_(11))

    _concluir(d, thor, local_(10, 40))
    _concluir(d, rex, local_(10, 40))
    motor.varrer(local_(10, 41))

    assert _chamados() == [mel.pk]


@pytest.mark.parametrize(
    ("minutos", "status", "motivo"),
    [
        (29, StatusEntrega.SIMULADA, ""),
        (30, StatusEntrega.SIMULADA, ""),  # o atraso máximo ainda sai
        (31, StatusEntrega.SUPRIMIDA, MotivoSupressao.PASSOU_DO_MOMENTO),
    ],
)
def test_atraso_maximo_vale_para_as_mensagens_por_evento(van, minutos, status, motivo):
    """Worker parado: depois de `NOTIFICACAO_ATRASO_MAXIMO_MINUTOS` o texto já não serve —
    registra, não manda. Uma que respeita a janela (a conclusão do Thor, às 10h40, dentro
    dela) e uma que não (o *"sua vez"* do Bob)."""
    _concluir(van, van.thor, local_(10, 40))
    motor.varrer(local_(10, 40) + datetime.timedelta(minutes=minutos))
    linhas = MensagemEnviada.objects.filter(
        tipo__in=[TipoMensagem.CONCLUIDO, TipoMensagem.CHAMADA_FILA]
    ).order_by("tipo")
    assert [(m.tipo, m.status_entrega, m.motivo_supressao) for m in linhas] == [
        (TipoMensagem.CHAMADA_FILA, status, motivo),
        (TipoMensagem.CONCLUIDO, status, motivo),
    ]


def _html(client, membro):
    client.force_login(membro.user)
    resposta = client.get(URL)
    assert resposta.status_code == 200
    return resposta.content.decode()


def _botoes_de_concluir(html):
    return re.findall(r">\s*(Concluir[^<]*?)\s*</button>", html)


def test_folha_do_movel_chama_o_mesmo_pet_que_o_motor(client, van):
    """G119 (b): *"Concluir e chamar o {próximo}"* — e o próximo do botão é quem recebe."""
    assert _botoes_de_concluir(_html(client, van.membro_dono_a)) == ["Concluir e chamar o Bob"]

    _concluir(van, van.thor, local_(10, 40))
    motor.varrer(local_(10, 41))
    assert _chamados() == [van.bob.pk]


@pytest.mark.parametrize(
    ("campos", "botoes"),
    [
        ({"chegada_real": local_(9, 30)}, ["Concluir"]),  # a van já está com o Bob
        (  # o Bob já está no banho: a folha dele chama o Rex, a do Thor ninguém
            {"status": StatusAgendamento.EM_ANDAMENTO, "chegada_real": local_(9, 30), "inicio_real": local_(9, 30)},
            ["Concluir", "Concluir e chamar o Rex"],
        ),
    ],
    ids=["chegou", "no-banho"],
)
def test_folha_e_motor_nao_chamam_quem_a_van_ja_alcancou(client, van, campos, botoes):
    """O contrário do anterior (§4.23): sem chamada no motor, sem promessa no botão."""
    Agendamento.objects.filter(pk=van.bob.pk).update(**campos)
    assert _botoes_de_concluir(_html(client, van.membro_dono_a)) == botoes

    _concluir(van, van.thor, local_(10, 40))
    motor.varrer(local_(10, 41))
    assert _chamados() == []


def test_folha_sem_seguinte_diz_so_concluir(client, d):
    """O último da van e o Pet Shop não prometem chamada que não sai (§4.23)."""
    _pet(d, _reserva(d, d.fornecedor_a_movel, "ana"), "Thor", local_(10), status=StatusAgendamento.EM_ANDAMENTO)
    _pet(d, _reserva(d, d.fornecedor_a_fixo, "bia"), "Bob", local_(10), status=StatusAgendamento.EM_ANDAMENTO)
    _pet(d, _reserva(d, d.fornecedor_a_fixo, "caio"), "Rex", local_(11))
    assert _botoes_de_concluir(_html(client, d.membro_dono_a)) == ["Concluir", "Concluir"]


# ─── a M1 com o Pix vencido (A60) ───


@pytest.mark.parametrize(
    ("minutos", "status", "motivo"),
    [
        (19, StatusEntrega.SIMULADA, ""),  # controle: dentro do prazo, a M1 pede o Pix
        (20, StatusEntrega.SUPRIMIDA, MotivoSupressao.PRAZO_DO_PIX),  # no instante do prazo já venceu
        (25, StatusEntrega.SUPRIMIDA, MotivoSupressao.PRAZO_DO_PIX),  # antes do atraso máximo (30)
    ],
)
def test_m1_nunca_pede_o_pix_vencido(d, minutos, status, motivo):
    reserva = _reserva(d, d.fornecedor_a_fixo, "tata", criada=local_(10))  # o Pix vale até 10h20
    _pet(d, reserva, "Thor", local_(15, dia=AMANHA), status=StatusAgendamento.AGUARDANDO_PAGAMENTO)
    motor.varrer(local_(10, minutos))
    [m1] = _linhas(reserva, TipoMensagem.M1)
    assert (m1.status_entrega, m1.motivo_supressao) == (status, motivo)


def test_m1_da_reserva_que_expirou_antes_da_primeira_varredura_fica_registrada(d):
    """Worker parado 25 min: quando a varredura volta, a reserva já expirou. A M1 não sai —
    o Pix venceu —, mas o não-envio fica escrito (§4.23); e a falta de pagamento sai."""
    reserva = _reserva(d, d.fornecedor_a_fixo, "tata", criada=local_(10))
    _pet(d, reserva, "Thor", local_(15, dia=AMANHA), status=StatusAgendamento.AGUARDANDO_PAGAMENTO)
    _expirar(d, local_(10, 20))
    motor.varrer(local_(10, 25))
    [m1] = _linhas(reserva, TipoMensagem.M1)
    assert (m1.status_entrega, m1.motivo_supressao) == (StatusEntrega.SUPRIMIDA, MotivoSupressao.PRAZO_DO_PIX)
    assert len(_linhas(reserva, TipoMensagem.FALTA_PAGAMENTO)) == 1


# ─── a varredura não cai inteira (A61) ───


def _erro_com_a_reserva(caplog, reserva):
    return [
        r
        for r in caplog.records
        if r.levelno == logging.ERROR and r.exc_info and f"da reserva {reserva.pk} falhou" in r.getMessage()
    ]


def test_reserva_com_dado_ruim_nao_derruba_a_regua_das_outras(d, monkeypatch, caplog):
    ruim = _reserva(d, d.fornecedor_a_fixo, "tata", criada=local_(9))
    _pet(d, ruim, "Thor", local_(15, dia=AMANHA))
    boa = _reserva(d, d.fornecedor_a_fixo, "bia", criada=local_(9))
    _pet(d, boa, "Rex", local_(16, dia=AMANHA))
    regua = motor.regua_da_reserva

    def regua_que_estoura(reserva, agendados, momento, **remarcacao):
        if reserva.pk == ruim.pk:
            raise ValueError("dado ruim")
        return regua(reserva, agendados, momento, **remarcacao)

    monkeypatch.setattr(motor, "regua_da_reserva", regua_que_estoura)
    with pytest.raises(RuntimeError):
        motor.varrer(local_(9, 1))

    assert len(_linhas(boa, TipoMensagem.M1)) == 1
    assert _linhas(ruim, TipoMensagem.M1) == []
    assert _erro_com_a_reserva(caplog, ruim)
    assert not _erro_com_a_reserva(caplog, boa)

    # A porta do worker propaga: a passada vira `Failure` no django-q2, não sucesso.
    d.relogio.momento = local_(9, 2)
    with pytest.raises(RuntimeError):
        motor.tarefa_de_varrer()


def test_evento_com_dado_ruim_nao_derruba_os_outros(d, monkeypatch, caplog):
    ruim = _reserva(d, d.fornecedor_a_fixo, "tata")
    thor = _pet(d, ruim, "Thor", local_(10), status=StatusAgendamento.EM_ANDAMENTO)
    boa = _reserva(d, d.fornecedor_a_fixo, "bia")
    rex = _pet(d, boa, "Rex", local_(11), status=StatusAgendamento.EM_ANDAMENTO)
    _concluir(d, thor, local_(10, 40))
    _concluir(d, rex, local_(10, 50))
    deslizar = motor.deslizar_para_janela

    def deslizar_que_estoura(momento):
        if momento == local_(10, 40):  # o instante da conclusão do Thor
            raise ValueError("dado ruim")
        return deslizar(momento)

    monkeypatch.setattr(motor, "deslizar_para_janela", deslizar_que_estoura)
    with pytest.raises(RuntimeError):
        motor.varrer(local_(10, 51))

    assert len(_linhas(boa, TipoMensagem.CONCLUIDO)) == 1
    assert _linhas(ruim, TipoMensagem.CONCLUIDO) == []
    assert _erro_com_a_reserva(caplog, ruim)
    assert not _erro_com_a_reserva(caplog, boa)
