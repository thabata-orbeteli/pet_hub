"""Agenda do dia do pet shop — C6 (T-017, `docs/arch/telas.md` §17.11.5, §17.11.12 ·
`agenda-do-dia.html` M1–S5, D1–D5, E1, E2 · `docs/arch/modelagem-dados.md` §3.7.3).

O que se prova, por risco:
- **o que o `OPERADOR` não vê** (§16.2): o celular sim, o valor e os botões do Pix
  não — nem no HTML, nem no POST (403);
- **isolamento** (§16.1): a empresa A não vê a agenda da B nem age no Pix dela;
- **as duas ações do Pix**: a transição, o evento com ator e origem, a reserva
  inteira, e o **prazo conferido no ato** — 19 min passa, 21 min recusa;
- **o que sai da agenda**: `EXPIRADO`, `CANCELADO` e o Pix vencido — e o bloco
  volta a **Livre**;
- **"1ª vez"** só para cliente novo NESTE pet shop; rótulos de confirmação pela
  tabela do §17.11.5;
- a tela: Pet Móvel e Pet Shop, com e sem taxi dog, e a faixa "Sem conexão".

O relógio é o da suíte: quarta, 16/09/2026, 9h de parede (`tests/apoio_agenda.py`).
"""

import datetime

import pytest
from django.contrib.auth import get_user_model
from django.db import OperationalError
from psycopg.errors import DeadlockDetected

from agendamentos.models import (
    Agendamento,
    AtorTipo,
    Confirmacao,
    Origem,
    ParadaMovel,
    RegraDisponibilidade,
    Reserva,
    StatusAgendamento,
    TipoEvento,
)
from agendamentos.services.agenda_do_dia import ROTULO_DA_CONFIRMACAO, agenda_do_dia
from agendamentos.services.pix_do_fornecedor import (
    PixRecusado,
    SoODono,
    cancelar_por_falta_de_pagamento,
    receber_pix,
)
from contas.models import PerfilCliente
from fornecedores import views
from fornecedores.models import Profissional
from nucleo.tempo import fuso_parede
from pets.models import Raca
from pets.services import criar_pet
from tests.apoio_agenda import AGORA, HOJE
from tests.apoio_celular import celular_unico

URL = "/painel/agenda/"


def local_(hora, minuto=0, dia=HOJE):
    return datetime.datetime.combine(dia, datetime.time(hora, minuto), tzinfo=fuso_parede())


def _tutor(nome, telefone=None):
    # Celular único por tutor: `perfil_cliente_telefone_unico` (T-014).
    telefone = telefone or celular_unico()
    usuario = get_user_model().objects.create_user(username=nome, first_name=nome.capitalize())
    cliente = PerfilCliente.objects.create(user=usuario, telefone=telefone)
    pet = criar_pet(
        cliente=cliente,
        nome=f"Pet{nome.capitalize()}",
        especie="CAO",
        raca=Raca.objects.get(nome="Labrador Retriever", especie="CAO"),
        peso_kg="30.00",
        data_nascimento=datetime.date(2022, 1, 1),
    )
    return cliente, pet


def _agendar(reserva, pet, inicio, *, status=StatusAgendamento.AGENDADO, valor=9000, profissional=None,
             van=None, parada=None, confirmacao=Confirmacao.AGUARDANDO, minutos=60):
    return Agendamento.objects.create(
        reserva=reserva,
        pet=pet,
        profissional=profissional,
        van=van,
        parada_movel=parada,
        inicio=inicio,
        fim=inicio + datetime.timedelta(minutes=minutos),
        status=status,
        confirmacao=confirmacao,
        valor_centavos=valor,
        porte=pet.porte,
        pelagem=pet.pelagem,
        peso_kg=pet.peso_kg,
        condicoes_aplicadas=[],
        buffer_minutos=0,
    )


def _reserva(fornecedor, cliente, **kwargs):
    return Reserva.objects.create(fornecedor=fornecedor, cliente=cliente, **kwargs)


@pytest.fixture
def d(duas_empresas, relogio):
    """`duas_empresas` com o relógio congelado ANTES das reservas — o prazo do Pix
    conta do `criado_em` delas. A loja A abre das 9h às 12h hoje."""
    RegraDisponibilidade.objects.create(
        fornecedor=duas_empresas.fornecedor_a_fixo,
        dia_semana=HOJE.weekday(),
        hora_inicio=datetime.time(9),
        hora_fim=datetime.time(12),
    )
    duas_empresas.relogio = relogio
    return duas_empresas


def _pendente_no_fixo(d, nome="lulu", valor=23000, inicio=None, telefone=None):
    cliente, pet = _tutor(nome, telefone)
    reserva = _reserva(d.fornecedor_a_fixo, cliente)
    agendamento = _agendar(
        reserva, pet, inicio or local_(10), status=StatusAgendamento.AGUARDANDO_PAGAMENTO, valor=valor,
        profissional=d.profissional_a,
    )
    return reserva, agendamento


def _entrar(client, membro):
    client.force_login(membro.user)


def _html(client, **params):
    resposta = client.get(URL, params)
    assert resposta.status_code == 200
    return resposta.content.decode()


# ─── o que o OPERADOR vê (§16.2) ───


def test_operador_ve_o_celular_e_ligar_mas_nao_o_valor_nem_os_botoes(client, d):
    _pendente_no_fixo(d, valor=23000, telefone="11987654321")
    _entrar(client, d.membro_operador_a_fixo)

    html = _html(client)

    assert "(11) 98765-4321" in html
    assert 'href="tel:11987654321"' in html
    assert "Pagamento pendente" in html
    # O controle: o valor, o prazo e os dois botões não estão no HTML do operador.
    assert "230,00" not in html
    assert "expira às" not in html
    assert "Recebi o Pix" not in html
    assert "Cancelar por falta de pagamento" not in html
    assert "data-pix" not in html and "<dialog" not in html


def test_dono_ve_o_valor_o_prazo_e_os_dois_botoes(client, d):
    _pendente_no_fixo(d, valor=23000)
    _entrar(client, d.membro_dono_a)

    html = _html(client)

    assert "Pix de R$ 230,00 ainda não confirmado · expira às 9h20" in html
    assert "Recebi o Pix" in html
    assert "Cancelar por falta de pagamento" in html
    assert "Recebeu este Pix?" in html


def test_o_servico_nao_entrega_o_pix_ao_operador(d):
    """A barreira está no serviço, não no template: o cartão do operador nasce sem `pix`."""
    _pendente_no_fixo(d)

    (unidade,) = agenda_do_dia(d.membro_operador_a_fixo, HOJE)

    (cartao,) = unidade.cartoes
    assert cartao.pagamento_pendente and cartao.pix is None


def test_operador_recebe_403_nas_duas_acoes_e_nada_muda(client, d):
    reserva, agendamento = _pendente_no_fixo(d)
    _entrar(client, d.membro_operador_a_fixo)

    for acao in ("recebi-o-pix", "cancelar-por-falta-de-pagamento"):
        assert client.post(f"{URL}reservas/{reserva.uuid}/{acao}/").status_code == 403

    agendamento.refresh_from_db()
    assert agendamento.status == StatusAgendamento.AGUARDANDO_PAGAMENTO
    assert agendamento.eventos.count() == 0
    with pytest.raises(SoODono):
        receber_pix(d.membro_operador_a_fixo, reserva.uuid)


# ─── isolamento (§16.1) ───


def test_empresa_a_nao_ve_a_agenda_da_b(client, d):
    cliente, pet = _tutor("bia")
    _agendar(_reserva(d.fornecedor_b_fixo, cliente), pet, local_(10), profissional=d.profissional_b)
    _entrar(client, d.membro_dono_a)

    html = _html(client)

    assert "PetBia" not in html
    assert "B Fixo" not in html
    assert all(u.fornecedor.empresa == d.empresa_a for u in agenda_do_dia(d.membro_dono_a, HOJE))
    # E a B vê a dela.
    (fixo_b, _movel_b) = agenda_do_dia(d.membro_dono_b, HOJE)
    assert [c.pet.nome for c in fixo_b.cartoes] == ["PetBia"]


def test_dono_de_outra_empresa_recebe_404_no_pix_e_nada_muda(client, d):
    reserva, agendamento = _pendente_no_fixo(d)
    _entrar(client, d.membro_dono_b)

    assert client.post(f"{URL}reservas/{reserva.uuid}/recebi-o-pix/").status_code == 404
    assert client.post(f"{URL}reservas/{reserva.uuid}/cancelar-por-falta-de-pagamento/").status_code == 404

    agendamento.refresh_from_db()
    assert agendamento.status == StatusAgendamento.AGUARDANDO_PAGAMENTO


def test_operador_preso_a_uma_unidade_so_ve_ela(d):
    cliente, pet = _tutor("caio")
    parada = ParadaMovel.objects.create(
        fornecedor=d.fornecedor_a_movel, regiao=d.regiao, data=HOJE, horario_inicio=datetime.time(14), vagas=1
    )
    _agendar(_reserva(d.fornecedor_a_movel, cliente), pet, local_(14), van=d.van_a, parada=parada)

    unidades = agenda_do_dia(d.membro_operador_a_fixo, HOJE)

    assert [u.fornecedor for u in unidades] == [d.fornecedor_a_fixo]


# ─── "Recebi o Pix" e "Cancelar por falta de pagamento" (§3.7.3) ───


def test_recebi_o_pix_leva_a_agendado_com_evento_de_ator_e_origem(client, d):
    reserva, agendamento = _pendente_no_fixo(d)
    _entrar(client, d.membro_dono_a)

    resposta = client.post(f"{URL}reservas/{reserva.uuid}/recebi-o-pix/", {"dia": HOJE.isoformat()})

    assert resposta.status_code == 302
    assert resposta.url == f"{URL}?dia={HOJE.isoformat()}"
    agendamento.refresh_from_db()
    assert agendamento.status == StatusAgendamento.AGENDADO
    evento = agendamento.eventos.get()
    assert (evento.tipo, evento.de_status, evento.para_status) == (
        TipoEvento.TRANSICAO, StatusAgendamento.AGUARDANDO_PAGAMENTO, StatusAgendamento.AGENDADO,
    )
    assert (evento.ator_tipo, evento.origem, evento.ator_user) == (
        AtorTipo.FORNECEDOR, Origem.FORNECEDOR, d.membro_dono_a.user,
    )
    # D5: o cartão perde o selo e mostra a confirmação do cliente.
    html = _html(client)
    assert "Pix de PetLulu confirmado." in html
    assert "Pagamento pendente" not in html
    assert "Não confirmado" in html


def test_cancelar_por_falta_de_pagamento_cancela_com_origem_cliente_e_libera_o_horario(client, d):
    reserva, agendamento = _pendente_no_fixo(d)
    _entrar(client, d.membro_dono_a)

    client.post(f"{URL}reservas/{reserva.uuid}/cancelar-por-falta-de-pagamento/")

    agendamento.refresh_from_db()
    assert agendamento.status == StatusAgendamento.CANCELADO
    evento = agendamento.eventos.get()
    assert (evento.ator_tipo, evento.origem, evento.motivo) == (AtorTipo.FORNECEDOR, Origem.CLIENTE, None)
    assert evento.dados["motivo"] == "FALTA_DE_PAGAMENTO"
    # O cartão sai da agenda e o bloco das 10h volta a "Livre".
    (fixo, _movel) = agenda_do_dia(d.membro_dono_a, HOJE)
    assert fixo.cartoes == []
    linha = next(linha for linha in fixo.linhas if linha.inicio == local_(10))
    assert [celula.tipo for celula in linha.celulas] == ["livre"]
    html = _html(client)
    assert "Reserva de PetLulu cancelada. O horário das 10h está livre." in html


def test_as_duas_acoes_mudam_a_reserva_inteira(d):
    cliente, pet = _tutor("duda")
    segundo = criar_pet(
        cliente=cliente, nome="Zeca", especie="CAO", raca=Raca.objects.get(nome="Labrador Retriever", especie="CAO"),
        peso_kg="10.00", data_nascimento=datetime.date(2022, 1, 1),
    )
    rafael = Profissional.objects.create(fornecedor=d.fornecedor_a_fixo, nome="Rafael", funcao=Profissional.Funcao.ATENDE)
    reserva = _reserva(d.fornecedor_a_fixo, cliente, taxi_dog=True, taxi_dog_valor_centavos=4000)
    a1 = _agendar(reserva, pet, local_(10), status=StatusAgendamento.AGUARDANDO_PAGAMENTO, valor=18000,
                  profissional=d.profissional_a)
    a2 = _agendar(reserva, segundo, local_(10), status=StatusAgendamento.AGUARDANDO_PAGAMENTO, valor=5000,
                  profissional=rafael)

    (fixo, _movel) = agenda_do_dia(d.membro_dono_a, HOJE)
    (pix,) = {c.pix.valor_centavos for c in fixo.cartoes}
    assert pix == 18000 + 5000 + 4000  # o Pix é da reserva inteira, com o taxi dog

    receber_pix(d.membro_dono_a, reserva.uuid)

    for agendamento in (a1, a2):
        agendamento.refresh_from_db()
        assert agendamento.status == StatusAgendamento.AGENDADO


@pytest.mark.parametrize("acao", [receber_pix, cancelar_por_falta_de_pagamento])
def test_aos_19_minutos_ainda_vale(d, acao):
    reserva, agendamento = _pendente_no_fixo(d)
    d.relogio.momento = AGORA + datetime.timedelta(minutes=19)

    acao(d.membro_dono_a, reserva.uuid)

    agendamento.refresh_from_db()
    assert agendamento.status != StatusAgendamento.AGUARDANDO_PAGAMENTO


@pytest.mark.parametrize("acao", [receber_pix, cancelar_por_falta_de_pagamento])
def test_aos_21_minutos_e_recusado_e_nada_muda(d, acao):
    reserva, agendamento = _pendente_no_fixo(d)
    d.relogio.momento = AGORA + datetime.timedelta(minutes=21)

    with pytest.raises(PixRecusado, match="O prazo do Pix acabou às 9h20"):
        acao(d.membro_dono_a, reserva.uuid)

    agendamento.refresh_from_db()
    assert agendamento.status == StatusAgendamento.AGUARDANDO_PAGAMENTO
    assert agendamento.eventos.count() == 0


def test_aos_21_minutos_a_tela_avisa_e_nao_confirma(client, d):
    reserva, agendamento = _pendente_no_fixo(d)
    d.relogio.momento = AGORA + datetime.timedelta(minutes=21)
    _entrar(client, d.membro_dono_a)

    resposta = client.post(f"{URL}reservas/{reserva.uuid}/recebi-o-pix/", follow=True)

    assert "O prazo do Pix acabou às 9h20" in resposta.content.decode()
    agendamento.refresh_from_db()
    assert agendamento.status == StatusAgendamento.AGUARDANDO_PAGAMENTO


def test_reserva_que_nao_aguarda_pix_e_recusada(d):
    cliente, pet = _tutor("eva")
    reserva = _reserva(d.fornecedor_a_fixo, cliente)
    _agendar(reserva, pet, local_(10), profissional=d.profissional_a)

    with pytest.raises(PixRecusado, match="não está mais aguardando"):
        cancelar_por_falta_de_pagamento(d.membro_dono_a, reserva.uuid)


# ─── o que sai da agenda ───


@pytest.mark.parametrize("status", [StatusAgendamento.EXPIRADO, StatusAgendamento.CANCELADO])
def test_expirado_e_cancelado_nao_aparecem_e_o_bloco_volta_a_livre(d, status):
    cliente, pet = _tutor("fabi")
    _agendar(_reserva(d.fornecedor_a_fixo, cliente), pet, local_(10), status=status, profissional=d.profissional_a)

    (fixo, _movel) = agenda_do_dia(d.membro_dono_a, HOJE)

    assert fixo.cartoes == []
    linha = next(linha for linha in fixo.linhas if linha.inicio == local_(10))
    assert linha.celulas[0].tipo == "livre"


def test_pix_vencido_ainda_sem_expirado_continua_ocupando_sem_valor_nem_botoes(client, d):
    """Passados os 20 min, quem grava `EXPIRADO` é a T-067; até lá o agendamento
    ainda ocupa o horário (constraint e busca, §3.7.3) — a agenda não pode dizer
    "Livre" (§4.18). Fica o selo, sem o Pix: não há ação depois do prazo."""
    _pendente_no_fixo(d)
    d.relogio.momento = AGORA + datetime.timedelta(minutes=20)
    _entrar(client, d.membro_dono_a)

    (fixo, _movel) = agenda_do_dia(d.membro_dono_a, HOJE)

    (cartao,) = fixo.cartoes
    assert cartao.pagamento_pendente and cartao.pix is None
    linha = next(linha for linha in fixo.linhas if linha.inicio == local_(10))
    assert linha.celulas[0].tipo == "cartao"
    html = _html(client)
    assert "Pagamento pendente" in html and "Recebi o Pix" not in html and "230,00" not in html


@pytest.mark.parametrize("acao", [receber_pix, cancelar_por_falta_de_pagamento])
def test_aos_20_minutos_em_ponto_ja_e_recusado(d, acao):
    """A borda: no instante do prazo já expirou — a mesma do Painel da equipe."""
    reserva, _agendamento = _pendente_no_fixo(d)
    d.relogio.momento = AGORA + datetime.timedelta(minutes=20)

    with pytest.raises(PixRecusado):
        acao(d.membro_dono_a, reserva.uuid)


def test_atendimento_longo_continua_nos_blocos_seguintes(d):
    cliente, pet = _tutor("gil")
    _agendar(_reserva(d.fornecedor_a_fixo, cliente), pet, local_(9), profissional=d.profissional_a, minutos=90)

    (fixo, _movel) = agenda_do_dia(d.membro_dono_a, HOJE)

    tipos = {linha.inicio: linha.celulas[0].tipo for linha in fixo.linhas}
    assert tipos[local_(9)] == "cartao"
    assert tipos[local_(9, 30)] == tipos[local_(10)] == "continua"
    assert tipos[local_(10, 30)] == "livre"
    assert local_(12) not in tipos  # a jornada acaba às 12h


# ─── selos ───


def test_primeira_vez_so_para_cliente_novo_neste_pet_shop(d):
    veterano, pet_veterano = _tutor("hugo")
    _agendar(_reserva(d.fornecedor_a_fixo, veterano), pet_veterano, local_(10, dia=HOJE - datetime.timedelta(days=7)),
             status=StatusAgendamento.CONCLUIDO, profissional=d.profissional_a)
    _agendar(_reserva(d.fornecedor_a_fixo, veterano), pet_veterano, local_(10), profissional=d.profissional_a)
    # Atendido só em OUTRO pet shop da plataforma: continua "1ª vez" aqui.
    de_fora, pet_de_fora = _tutor("iris")
    _agendar(_reserva(d.fornecedor_b_fixo, de_fora), pet_de_fora, local_(10, dia=HOJE - datetime.timedelta(days=7)),
             status=StatusAgendamento.CONCLUIDO, profissional=d.profissional_b)
    _agendar(_reserva(d.fornecedor_a_fixo, de_fora), pet_de_fora, local_(11), profissional=d.profissional_a)
    # Cancelado aqui antes não é atendimento.
    cancelado, pet_cancelado = _tutor("juca")
    _agendar(_reserva(d.fornecedor_a_fixo, cancelado), pet_cancelado, local_(10, dia=HOJE - datetime.timedelta(days=7)),
             status=StatusAgendamento.CANCELADO, profissional=d.profissional_a)
    rafael = Profissional.objects.create(fornecedor=d.fornecedor_a_fixo, nome="Rafael", funcao=Profissional.Funcao.ATENDE)
    _agendar(_reserva(d.fornecedor_a_fixo, cancelado), pet_cancelado, local_(10), profissional=rafael)

    (fixo, _movel) = agenda_do_dia(d.membro_dono_a, HOJE)

    primeira_vez = {c.pet.nome: c.primeira_vez for c in fixo.cartoes}
    assert primeira_vez == {"PetHugo": False, "PetIris": True, "PetJuca": True}


@pytest.mark.parametrize(
    ("confirmacao", "rotulo"),
    [
        (Confirmacao.CONFIRMADO, "Confirmado"),
        (Confirmacao.AGUARDANDO, "Não confirmado"),
        (Confirmacao.NAO_RESPONDEU, "Sem resposta"),
    ],
)
def test_rotulo_da_confirmacao_pela_tabela(client, d, confirmacao, rotulo):
    cliente, pet = _tutor("lia")
    _agendar(_reserva(d.fornecedor_a_fixo, cliente), pet, local_(10), profissional=d.profissional_a,
             confirmacao=confirmacao)
    _entrar(client, d.membro_dono_a)

    (fixo, _movel) = agenda_do_dia(d.membro_dono_a, HOJE)

    assert fixo.cartoes[0].selo == rotulo == ROTULO_DA_CONFIRMACAO[confirmacao]
    assert f'data-selo="{confirmacao}"' in _html(client)


# ─── Pet Móvel, Pet Shop e taxi dog ───


def test_pet_movel_mostra_a_faixa_da_cidade_o_endereco_e_as_vagas_livres(client, d, agenda_movel):
    _entrar(client, d.membro_dono_a)

    html = _html(client)
    (_fixo, movel) = agenda_do_dia(d.membro_dono_a, HOJE)

    assert "Cidade Teste · 14h às 16h" in html
    assert "Rua Itu, 40" in html
    # Parada das 14h: 2 vagas, 1 ocupada → 1 Livre; a das 15h, as 2 livres.
    assert [linha.livres for linha in movel.linhas] == [1, 2]
    assert movel.vagas_abertas == 3


def test_pet_movel_com_duas_paradas_no_mesmo_horario_poe_cada_cartao_na_sua_cidade(d, apoio_endereco):
    """Paradas no mesmo horário em cidades diferentes (unicidade por região, §3.5.5.6):
    o cartão vai para a linha da parada DELE, uma vez só."""
    from fornecedores.models import Van
    from regioes.models import Regiao

    van2 = Van.objects.create(fornecedor=d.fornecedor_a_movel, apelido="Van 2", placa="AAA0A01")
    outra = Regiao.objects.create(nome="Outra Cidade", uf="SP", tipo=Regiao.Tipo.CIDADE)
    p_a = ParadaMovel.objects.create(fornecedor=d.fornecedor_a_movel, regiao=d.regiao, data=HOJE,
                                     horario_inicio=datetime.time(9), vagas=1)
    p_b = ParadaMovel.objects.create(fornecedor=d.fornecedor_a_movel, regiao=outra, data=HOJE,
                                     horario_inicio=datetime.time(9), vagas=1)
    c1, pet1 = _tutor("ana")
    c2, pet2 = _tutor("bob")
    _agendar(_reserva(d.fornecedor_a_movel, c1, **apoio_endereco), pet1, local_(9), van=d.van_a, parada=p_a)
    _agendar(_reserva(d.fornecedor_a_movel, c2, **apoio_endereco), pet2, local_(9), van=van2, parada=p_b)

    (_fixo, movel) = agenda_do_dia(d.membro_dono_a, HOJE)

    por_linha = [[(c.tipo, c.cartao.pet.nome if c.cartao else None) for c in linha.celulas] for linha in movel.linhas]
    assert sorted(por_linha) == sorted([
        [("cartao", "PetAna"), ("vazio", None)],
        [("vazio", None), ("cartao", "PetBob")],
    ])
    assert movel.vagas_abertas == 0


def test_operador_nao_ve_o_valor_nem_de_cartao_confirmado(client, d):
    cliente, pet = _tutor("vera")
    _agendar(_reserva(d.fornecedor_a_fixo, cliente), pet, local_(10), profissional=d.profissional_a, valor=12345)
    _entrar(client, d.membro_operador_a_fixo)

    assert "123,45" not in _html(client)


def test_confirmacao_do_cancelamento_nomeia_todos_os_pets_da_reserva(client, d):
    cliente, pet = _tutor("xica")
    segundo = criar_pet(
        cliente=cliente, nome="Zeca", especie="CAO", raca=Raca.objects.get(nome="Labrador Retriever", especie="CAO"),
        peso_kg="10.00", data_nascimento=datetime.date(2022, 1, 1),
    )
    rafael = Profissional.objects.create(fornecedor=d.fornecedor_a_fixo, nome="Rafael", funcao=Profissional.Funcao.ATENDE)
    reserva = _reserva(d.fornecedor_a_fixo, cliente)
    _agendar(reserva, pet, local_(10), status=StatusAgendamento.AGUARDANDO_PAGAMENTO, profissional=d.profissional_a)
    _agendar(reserva, segundo, local_(10), status=StatusAgendamento.AGUARDANDO_PAGAMENTO, profissional=rafael)
    _entrar(client, d.membro_dono_a)

    assert "PetXica, Zeca · Xica" in _html(client)


def test_pet_shop_sem_taxi_dog_diz_leva_a_loja(client, d):
    cliente, pet = _tutor("mel")
    _agendar(_reserva(d.fornecedor_a_fixo, cliente), pet, local_(10), profissional=d.profissional_a)
    _entrar(client, d.membro_operador_a_fixo)

    html = _html(client)

    assert "Mel · leva à loja" in html
    assert "Taxi dog hoje" not in html


def test_pet_shop_com_taxi_dog_mostra_a_faixa_e_o_endereco_da_busca(client, d, apoio_endereco):
    cliente, pet = _tutor("nina")
    reserva = _reserva(d.fornecedor_a_fixo, cliente, taxi_dog=True, taxi_dog_valor_centavos=4000, **apoio_endereco)
    _agendar(reserva, pet, local_(10), profissional=d.profissional_a)
    _entrar(client, d.membro_operador_a_fixo)

    html = _html(client)

    assert "Nina · taxi dog · Rua das Flores, 120" in html
    assert "Taxi dog hoje:" in html


def test_a_tela_atualiza_a_cada_60_s_e_tem_a_faixa_sem_conexao(client, d):
    _entrar(client, d.membro_dono_a)

    html = _html(client)

    assert 'hx-trigger="every 60s"' in html
    assert 'hx-select="#agenda"' in html
    assert "Sem conexão desde" in html
    assert "A agenda abaixo pode estar desatualizada." in html
    assert "Atualizado às 9h" in html


def test_dia_sem_agendamento(client, d):
    _entrar(client, d.membro_operador_a_fixo)

    html = _html(client)

    assert "Nenhum agendamento hoje" in html
    assert "Ver amanhã" in html


def test_filtro_por_profissional(client, d):
    cliente, pet = _tutor("otto")
    _agendar(_reserva(d.fornecedor_a_fixo, cliente), pet, local_(10), profissional=d.profissional_a)
    rafael = Profissional.objects.create(fornecedor=d.fornecedor_a_fixo, nome="Rafael", funcao=Profissional.Funcao.ATENDE)
    _entrar(client, d.membro_operador_a_fixo)

    html_rafael = _html(client, recurso=str(rafael.uuid))
    html_amanda = _html(client, recurso=str(d.profissional_a.uuid))

    assert "PetOtto" not in html_rafael and "0 atendimentos de Rafael" in html_rafael
    assert "PetOtto" in html_amanda and "1 atendimento de Amanda" in html_amanda


@pytest.fixture
def apoio_endereco(d):
    from regioes.models import Regiao

    bairro = Regiao.objects.create(nome="Centro", uf="SP", tipo=Regiao.Tipo.BAIRRO, pai=d.regiao)
    return {
        "endereco_cep": "09000000",
        "endereco_logradouro": "Rua das Flores",
        "endereco_numero": "120",
        "endereco_complemento": "",
        "endereco_bairro_texto": "Centro",
        "endereco_regiao": bairro,
    }


@pytest.fixture
def agenda_movel(d, apoio_endereco):
    from fornecedores.models import Van

    Van.objects.create(fornecedor=d.fornecedor_a_movel, apelido="Van 2", placa="AAA0A01")
    p14 = ParadaMovel.objects.create(
        fornecedor=d.fornecedor_a_movel, regiao=d.regiao, data=HOJE, horario_inicio=datetime.time(14), vagas=2
    )
    ParadaMovel.objects.create(
        fornecedor=d.fornecedor_a_movel, regiao=d.regiao, data=HOJE, horario_inicio=datetime.time(15), vagas=2
    )
    cliente, pet = _tutor("ana")
    reserva = _reserva(d.fornecedor_a_movel, cliente, **{**apoio_endereco, "endereco_logradouro": "Rua Itu",
                                                        "endereco_numero": "40"})
    _agendar(reserva, pet, local_(14), van=d.van_a, parada=p14)


@pytest.mark.parametrize("acao", ["recebi-o-pix", "cancelar-por-falta-de-pagamento"])
def test_deadlock_no_pix_volta_com_mensagem_e_nao_500(client, d, monkeypatch, acao):
    """G111 (b), §10.6 — o deadlock com outra ação sobre a mesma reserva (o remanejo
    pelo Admin ou pela fila, a expiração) vira mensagem, nunca "erro interno". O
    Postgres desfaz uma das duas; o dono tenta de novo."""
    def em_deadlock(membro, reserva_uuid):
        try:
            raise DeadlockDetected("deadlock detected")
        except DeadlockDetected as causa:
            raise OperationalError("deadlock detected") from causa

    monkeypatch.setattr(views, "receber_pix", em_deadlock)
    monkeypatch.setattr(views, "cancelar_por_falta_de_pagamento", em_deadlock)
    reserva, agendamento = _pendente_no_fixo(d)
    _entrar(client, d.membro_dono_a)

    resposta = client.post(f"{URL}reservas/{reserva.uuid}/{acao}/", {"dia": HOJE.isoformat()}, follow=True)

    assert resposta.status_code == 200
    assert "Outra ação mudou esta reserva agora. Confira a agenda e tente de novo." in resposta.content.decode()
    agendamento.refresh_from_db()
    assert agendamento.status == StatusAgendamento.AGUARDANDO_PAGAMENTO
