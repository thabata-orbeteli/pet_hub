"""T-032 — busca do taxi dog não realizada (G63) e o taxi dog no cancelamento do
último pet (G62).

`cancelamentos.md` §4.4 · `multiplos-pets.md` §3.5.1 · `notificacoes.md` §5.12, §10 ·
`taxi-dog.html` X6, X8, X9 · `tutor-agendamentos.html` I1–I3.

- **Sem as 4 provas não marca** (chegada, *"desça"* enviada, tentativa de contato,
  tolerância vencida) — cada uma faltando sozinha recusa.
- **A reserva não cai na hora**: o tutor recebe o aviso e tem 15 min; sem resposta a
  varredura grava `SEM_RESPOSTA` e vale o não comparecimento de sempre (fim + 15 min),
  sem antecipar o prazo do cliente.
- **Remarcar com taxi dog** encerra a original (CANCELADO, origem CLIENTE, com a marca
  do desfecho) e a reserva nova guarda `originada_de`.
- **A81**: com taxi dog, *"Não compareceu"* só com a busca não realizada marcada.
- **G62**: cancelar 1 de 2 pets mantém o taxi dog; o último o leva com o mesmo desfecho.
- **§16.1**: o dono B não marca a busca do A; o tutor de outra reserva leva 404.

O relógio fica no dia das viagens, 21/09/2026 (segunda).
"""

import dataclasses
import datetime

import pytest
from django.contrib.auth import get_user_model
from django.urls import reverse

from agendamentos.carrinho import origem_guardada
from agendamentos.models import (
    AgendamentoEvento,
    BuscaNaoRealizada,
    Origem,
    ParadaTaxiDog,
    Reserva,
    ResultadoContato,
    SentidoViagem,
    StatusAgendamento,
    TipoEvento,
)
from agendamentos.services import busca_nao_realizada as busca_srv
from agendamentos.services import fila_do_dia as fila
from agendamentos.services.busca_nao_realizada import (
    DESFECHO_REMARCOU_COM_TAXI_DOG,
    BuscaRecusada,
    cartoes_da_busca,
    desfecho_do_taxi_dog,
    mandar_de_novo,
    marcar_busca_nao_realizada,
    nao_consigo_voltar,
    pedir_volta,
    remarcar_com_taxi_dog,
    vencer_buscas,
)
from agendamentos.services.eventos import transicionar
from agendamentos.services.motorista_taxi_dog import marcar_a_caminho, marcar_cheguei, marcar_saida
from agendamentos.services.reserva import ReservaInvalida, criar_reserva
from agendamentos.services.taxi_dog import adicionar_pet, criar_viagem, registrar_tentativa_contato, responder_tentativa_contato
from agendamentos.models import AtorTipo
from contas.models import PerfilCliente
from fornecedores.models import Fornecedor, Profissional, Veiculo
from notificacoes import services as motor
from notificacoes.models import MensagemEnviada, TipoMensagem
from nucleo.tempo import instante_local
from pets.models import Raca
from pets.services import criar_pet
from tests.apoio_agenda import criar_agendamento
from tests.apoio_celular import celular_unico

DIA = datetime.date(2026, 9, 21)


def as_(hora, minuto=0, dia=DIA):
    return instante_local(dia, datetime.time(hora, minuto))


def _pet(cliente, nome):
    return criar_pet(
        cliente=cliente,
        nome=nome,
        especie="CAO",
        raca=Raca.objects.get(nome="Labrador Retriever", especie="CAO"),
        peso_kg="20.00",
        data_nascimento=datetime.date(2021, 1, 1),
    )


@pytest.fixture
def cena(agenda, relogio):
    """Pet Shop A com taxi dog de R$ 20,00. A Tata tem o Thor e a Mel numa reserva,
    atendimento 14h–15h; a ida da Kombi busca entre 13h e 13h10. Relógio: 12h50."""
    a = agenda
    f = a.fornecedor_a_fixo
    Fornecedor.objects.filter(pk=f.pk).update(taxi_dog_modo=Fornecedor.TaxiDogModo.INCLUSO, deslocamento_medio_minutos=20)
    f.refresh_from_db()
    relogio.momento = as_(12, 50)
    a.cliente.user.first_name = "Tata"
    a.cliente.user.save(update_fields=["first_name"])
    reserva = Reserva.objects.create(
        fornecedor=f,
        cliente=a.cliente,
        taxi_dog=True,
        taxi_dog_valor_centavos=2000,
        endereco_cep="09000000",
        endereco_logradouro="Av. Portugal",
        endereco_numero="1200",
        endereco_complemento="ap 82",
        endereco_bairro_texto="Centro",
        endereco_regiao=a.regiao,
    )
    agendado = {"status": StatusAgendamento.AGENDADO}
    thor = criar_agendamento(a, as_(14), as_(15), reserva=reserva, profissional=a.profissional_a, **agendado)
    mel = criar_agendamento(
        a, as_(14), as_(15), reserva=reserva, pet=_pet(a.cliente, "Mel"), profissional=a.profissional_a2, **agendado
    )
    kombi = Veiculo.objects.create(fornecedor=f, apelido="Kombi", placa="AAA2A22", capacidade_pets=4)
    jorge = Profissional.objects.create(fornecedor=f, nome="Jorge", dirige=True)
    ida = criar_viagem(
        fornecedor=f, veiculo=kombi, motorista=jorge, data=DIA, sentido=SentidoViagem.IDA,
        janela_inicio=as_(13), janela_fim=as_(13, 10),
    )
    p_thor, p_mel = adicionar_pet(ida, thor), adicionar_pet(ida, mel)
    campos = "a f relogio reserva thor mel ida p_thor p_mel dono"
    return dataclasses.make_dataclass("C", campos.split())(
        a, f, relogio, reserva, thor, mel, ida, p_thor, p_mel, a.membro_dono_a
    )


def _ate_a_chegada(c):
    """A caminho às 12h51 (o motor manda o "desça"), Cheguei às 13h."""
    c.relogio.momento = as_(12, 51)
    marcar_a_caminho(c.dono, c.p_thor.uuid)
    motor.varrer(as_(12, 51))
    c.relogio.momento = as_(13)
    marcar_cheguei(c.dono, c.p_thor.uuid)


def _com_as_quatro_provas(c):
    _ate_a_chegada(c)
    c.relogio.momento = as_(13, 5)
    tentativa = registrar_tentativa_contato(c.p_thor, por=c.dono.user)
    c.relogio.momento = as_(13, 6)
    responder_tentativa_contato(tentativa, ResultadoContato.NAO_ATENDEU)
    c.relogio.momento = as_(13, 15)


def _marcada(c):
    _com_as_quatro_provas(c)
    return marcar_busca_nao_realizada(c.dono, c.p_thor.uuid)


# ─── 1. Só se marca com prova ───


@pytest.mark.django_db
def test_sem_chegada_nao_marca(cena):
    c = cena
    c.relogio.momento = as_(13, 30)
    with pytest.raises(BuscaRecusada, match="Cheguei"):
        marcar_busca_nao_realizada(c.dono, c.p_thor.uuid)
    assert not BuscaNaoRealizada.objects.exists()


@pytest.mark.django_db
def test_sem_a_mensagem_desca_nao_marca(cena):
    c = cena
    c.relogio.momento = as_(12, 51)
    marcar_a_caminho(c.dono, c.p_thor.uuid)  # sem varredura: o "desça" não saiu
    c.relogio.momento = as_(13)
    marcar_cheguei(c.dono, c.p_thor.uuid)
    registrar_tentativa_contato(c.p_thor)
    c.relogio.momento = as_(13, 20)
    with pytest.raises(BuscaRecusada, match="desça"):
        marcar_busca_nao_realizada(c.dono, c.p_thor.uuid)


@pytest.mark.django_db
def test_sem_tentativa_de_contato_nao_marca(cena):
    c = cena
    _ate_a_chegada(c)
    c.relogio.momento = as_(13, 20)
    with pytest.raises(BuscaRecusada, match="tentar contato"):
        marcar_busca_nao_realizada(c.dono, c.p_thor.uuid)


@pytest.mark.django_db
def test_antes_da_tolerancia_nao_marca(cena):
    c = cena
    _com_as_quatro_provas(c)
    c.relogio.momento = as_(13, 14)  # 14 min de 15
    with pytest.raises(BuscaRecusada, match="13h15|13:15"):
        marcar_busca_nao_realizada(c.dono, c.p_thor.uuid)
    c.relogio.momento = as_(13, 15)
    assert marcar_busca_nao_realizada(c.dono, c.p_thor.uuid)


@pytest.mark.django_db
def test_com_as_quatro_provas_marca_congela_o_prazo_e_grava_a_prova(cena):
    c = cena
    busca = _marcada(c)

    assert busca.estado == BuscaNaoRealizada.Estado.AGUARDANDO
    assert busca.prazo_resposta == as_(13, 30)  # 15 min a partir do aviso
    assert set(busca.provas) == {"agendamentos", "chegada", "desca_enviada", "desca_status", "tentativa_contato", "espera_ate"}
    assert busca.provas["agendamentos"] == sorted([c.thor.pk, c.mel.pk])
    # A reserva não cai na hora (regra 2).
    c.thor.refresh_from_db()
    assert c.thor.status == StatusAgendamento.AGENDADO
    eventos = AgendamentoEvento.objects.filter(tipo=TipoEvento.PASSO_TAXI_DOG, dados__passo="BUSCA_NAO_REALIZADA")
    assert sorted(e.agendamento.pet.nome for e in eventos) == ["Mel", "Thor"]
    assert all(e.dados["provas"] == busca.provas for e in eventos)


@pytest.mark.django_db
def test_a_marca_e_uma_so_e_so_na_ida(cena):
    c = cena
    _marcada(c)
    with pytest.raises(BuscaRecusada, match="já foi marcada"):
        marcar_busca_nao_realizada(c.dono, c.p_mel.uuid)


@pytest.mark.django_db
def test_o_tutor_recebe_o_aviso_uma_vez_por_reserva_sem_esperar_a_janela(cena):
    c = cena
    _marcada(c)
    motor.varrer(as_(13, 16))
    motor.varrer(as_(13, 17))
    avisos = MensagemEnviada.objects.filter(tipo=TipoMensagem.BUSCA_NAO_FEITA)
    assert [(m.agendamento_id, m.faixa, m.template) for m in avisos] == [(None, 1, "BUSCA_NAO_FEITA")]


# ─── 2. Os 15 min do tutor ───


@pytest.mark.django_db
def test_sem_resposta_em_15_min_vira_sem_resposta_e_segue_o_nao_comparecimento(cena):
    c = cena
    busca = _marcada(c)
    assert vencer_buscas(as_(13, 29)) == 0
    assert vencer_buscas(as_(13, 30)) == 1
    busca.refresh_from_db()
    assert busca.estado == BuscaNaoRealizada.Estado.SEM_RESPOSTA

    c.relogio.momento = as_(13, 31)
    with pytest.raises(BuscaRecusada, match="prazo"):
        pedir_volta(c.a.cliente, busca.uuid)
    # A busca não antecipa o prazo do cliente: só fim (15h) + 15 min.
    assert not fila.pode_declarar_nao_comparecimento(c.thor, as_(15, 14))
    assert fila.pode_declarar_nao_comparecimento(c.thor, as_(15, 15))
    c.relogio.momento = as_(15, 15)
    fila.declarar_nao_comparecimento(c.dono, c.thor.uuid)
    c.thor.refresh_from_db()
    assert c.thor.status == StatusAgendamento.NAO_COMPARECEU


@pytest.mark.django_db
def test_pode_voltar_e_o_pet_shop_manda_o_motorista_de_novo(cena):
    c = cena
    busca = _marcada(c)
    c.relogio.momento = as_(13, 20)
    pedir_volta(c.a.cliente, busca.uuid)
    c.relogio.momento = as_(13, 22)
    mandar_de_novo(c.dono, busca.uuid)

    busca.refresh_from_db()
    assert busca.estado == BuscaNaoRealizada.Estado.VOLTA_ACEITA
    novas = ParadaTaxiDog.objects.filter(viagem=c.ida, chegada_real__isnull=True).order_by("ordem")
    assert [p.agendamento.pet.nome for p in novas] == ["Thor", "Mel"]
    # As paradas da primeira busca ficam: são prova.
    assert ParadaTaxiDog.objects.filter(viagem=c.ida, chegada_real=as_(13)).count() == 2
    # A segunda chamada sai na faixa 2 do "desça".
    c.relogio.momento = as_(13, 25)
    marcar_a_caminho(c.dono, novas[0].uuid)
    motor.varrer(as_(13, 25))
    assert sorted(
        MensagemEnviada.objects.filter(tipo=TipoMensagem.CHAMADA_TAXI).values_list("agendamento__pet__nome", "faixa")
    ) == [("Mel", 1), ("Mel", 2), ("Thor", 1), ("Thor", 2)]


@pytest.mark.django_db
def test_nao_consigo_voltar_avisa_o_tutor_e_ele_ainda_remarca(cena):
    c = cena
    busca = _marcada(c)
    c.relogio.momento = as_(13, 20)
    pedir_volta(c.a.cliente, busca.uuid)
    c.relogio.momento = as_(13, 21)
    nao_consigo_voltar(c.dono, busca.uuid)
    motor.varrer(as_(13, 21))
    assert sorted(MensagemEnviada.objects.filter(tipo=TipoMensagem.BUSCA_NAO_FEITA).values_list("faixa", flat=True)) == [1, 2]

    c.relogio.momento = as_(13, 40)  # depois do prazo do 1º aviso: I3 não tem prazo
    busca, encerrados = remarcar_com_taxi_dog(c.a.cliente, busca.uuid)
    assert busca.estado == BuscaNaoRealizada.Estado.REMARCOU_COM_TAXI_DOG
    assert {a.pet.nome for a in encerrados} == {"Thor", "Mel"}


@pytest.mark.django_db
def test_mandar_de_novo_so_depois_de_o_tutor_pedir(cena):
    c = cena
    busca = _marcada(c)
    with pytest.raises(BuscaRecusada):
        mandar_de_novo(c.dono, busca.uuid)
    with pytest.raises(BuscaRecusada):
        nao_consigo_voltar(c.dono, busca.uuid)


# ─── 3. Remarcar com taxi dog = encerrar + reserva nova com originada_de ───


@pytest.mark.django_db
def test_remarcar_com_taxi_dog_encerra_a_original_com_a_marca_do_desfecho(cena):
    c = cena
    busca = _marcada(c)
    c.relogio.momento = as_(13, 20)
    remarcar_com_taxi_dog(c.a.cliente, busca.uuid)

    for agendamento in (c.thor, c.mel):
        agendamento.refresh_from_db()
        assert agendamento.status == StatusAgendamento.CANCELADO
        evento = AgendamentoEvento.objects.get(agendamento=agendamento, para_status=StatusAgendamento.CANCELADO)
        assert (evento.ator_tipo, evento.origem) == (AtorTipo.CLIENTE, Origem.CLIENTE)
        assert evento.dados["desfecho"] == DESFECHO_REMARCOU_COM_TAXI_DOG
        assert evento.dados["antecedencia_minutos"] == 40
    # Não é remarcação: nenhum REAGENDADO (não consome as 2 tardias).
    assert not AgendamentoEvento.objects.filter(tipo=TipoEvento.REAGENDADO).exists()
    # O pet que saiu da agenda não recebe mais aviso da busca.
    nao_consigo = MensagemEnviada.objects.filter(tipo=TipoMensagem.BUSCA_NAO_FEITA, faixa=2)
    assert not nao_consigo.exists()


@pytest.mark.django_db
def test_reserva_nova_guarda_originada_de_e_so_do_mesmo_tutor_e_pet_shop(cena, agenda):
    c = cena
    original = c.reserva
    outro = PerfilCliente.objects.create(
        user=get_user_model().objects.create_user(username="bia"), telefone=celular_unico()
    )
    with pytest.raises(ReservaInvalida, match="origem"):
        criar_reserva(outro, c.f, [], originada_de=original)
    with pytest.raises(ReservaInvalida, match="origem"):
        criar_reserva(c.a.cliente, agenda.fornecedor_b_fixo, [], originada_de=original)

    nova = Reserva.objects.create(fornecedor=c.f, cliente=c.a.cliente, originada_de=original)
    assert list(original.reservas_originadas.all()) == [nova]


@pytest.mark.django_db
def test_a_pagina_do_tutor_remarca_com_taxi_dog_e_preenche_o_carrinho(cena, client):
    c = cena
    busca = _marcada(c)
    client.force_login(c.a.cliente.user)
    c.relogio.momento = as_(13, 20)
    url = reverse("busca_nao_realizada", args=[busca.uuid])

    pagina = client.get(url)
    assert pagina.status_code == 200
    html = pagina.content.decode()
    assert "Responda até 13:30" in html or "Responda até 13h30" in html
    assert "data-pode-voltar" in html and "data-remarcar-com-taxi-dog" in html
    assert "R$ 20,00" in html
    assert "levar" not in html.lower().replace("levaria", "")

    resposta = client.post(url, {"acao": "remarcar_com_taxi_dog"})
    assert resposta.status_code == 302
    assert resposta["Location"] == reverse("carrinho", kwargs={"fornecedor_uuid": c.f.uuid})
    sessao = client.session
    assert origem_guardada(sessao, c.f) == str(c.reserva.uuid)
    estado = sessao[f"carrinho:{c.f.uuid}"]
    assert estado["taxi_dog"] is True
    assert {e["pet"] for e in estado["pets"]} == {c.thor.pet_id, c.mel.pet_id}


@pytest.mark.django_db
def test_a_pagina_da_busca_de_outro_tutor_e_404(cena, client):
    c = cena
    busca = _marcada(c)
    bia = PerfilCliente.objects.create(
        user=get_user_model().objects.create_user(username="bia"), telefone=celular_unico()
    )
    client.force_login(bia.user)
    assert client.get(reverse("busca_nao_realizada", args=[busca.uuid])).status_code == 404


# ─── 4. A81 — "Não compareceu" com taxi dog só com a busca marcada ───


@pytest.mark.django_db
def test_com_taxi_dog_e_sem_busca_nao_ha_nao_comparecimento(cena):
    c = cena
    c.relogio.momento = as_(15, 20)
    assert not fila.pode_declarar_nao_comparecimento(c.thor)
    with pytest.raises(fila.AcaoRecusada, match="busca não realizada"):
        fila.declarar_nao_comparecimento(c.dono, c.thor.uuid)
    c.thor.refresh_from_db()
    assert c.thor.status == StatusAgendamento.AGENDADO


# ─── 5. G62 — o taxi dog segue o último pet ativo ───


@pytest.mark.django_db
def test_cancelar_1_de_2_mantem_o_taxi_dog_e_o_ultimo_o_leva_com_o_mesmo_desfecho(cena):
    c = cena
    c.relogio.momento = as_(9)
    transicionar(c.thor, StatusAgendamento.CANCELADO, ator_user=c.a.cliente.user, ator_tipo=AtorTipo.CLIENTE, origem=Origem.CLIENTE)
    desfecho = desfecho_do_taxi_dog(c.reserva)
    assert desfecho.segue and desfecho.valor_centavos == 2000
    # O lugar do Thor na Kombi fica livre; a viagem continua com a Mel.
    from agendamentos.services.taxi_dog import pets_na_viagem

    assert pets_na_viagem(c.ida) == 1

    c.relogio.momento = as_(12)
    transicionar(c.mel, StatusAgendamento.CANCELADO, ator_user=c.a.cliente.user, ator_tipo=AtorTipo.CLIENTE, origem=Origem.CLIENTE)
    desfecho = desfecho_do_taxi_dog(c.reserva)
    assert not desfecho.segue
    assert (desfecho.status, desfecho.origem, desfecho.antecedencia_minutos) == (
        StatusAgendamento.CANCELADO,
        Origem.CLIENTE,
        120,  # o da Mel (2h antes), não o do Thor (5h)
    )
    assert not desfecho.incluso


@pytest.mark.django_db
def test_o_ultimo_pet_que_nao_compareceu_leva_o_taxi_dog_e_incluso_nao_move_nada(cena):
    c = cena
    Reserva.objects.filter(pk=c.reserva.pk).update(taxi_dog_valor_centavos=0)
    c.reserva.refresh_from_db()
    transicionar(c.thor, StatusAgendamento.CANCELADO, ator_user=c.a.cliente.user, ator_tipo=AtorTipo.CLIENTE, origem=Origem.CLIENTE)
    transicionar(c.mel, StatusAgendamento.NAO_COMPARECEU, ator_user=c.dono.user, ator_tipo=AtorTipo.FORNECEDOR, origem=Origem.CLIENTE)
    desfecho = desfecho_do_taxi_dog(c.reserva)
    assert (desfecho.segue, desfecho.status) == (False, StatusAgendamento.NAO_COMPARECEU)
    assert desfecho.incluso


@pytest.mark.django_db
def test_sem_taxi_dog_nao_ha_desfecho(agenda):
    assert desfecho_do_taxi_dog(agenda.reserva_a_fixo) is None


# ─── 6. O cartão do dono e o isolamento (§16.1) ───


@pytest.mark.django_db
def test_o_cartao_passa_pelos_estados_e_diz_o_que_falta(cena, client):
    c = cena
    _ate_a_chegada(c)
    c.relogio.momento = as_(13, 9)
    [cartao] = cartoes_da_busca(c.dono, c.f, DIA)
    assert (cartao.estado, cartao.pets, cartao.minutos_de_espera) == (busca_srv.ESPERANDO, "Thor e Mel", 9)
    assert any("tentar contato" in falta for falta in cartao.provas.falta)

    client.force_login(c.dono.user)
    html = client.get(reverse("taxi_dog") + f"?unidade={c.f.uuid}&dia={DIA}").content.decode()
    assert 'data-cartao-busca="ESPERANDO"' in html and "data-busca-bloqueada" in html and "data-cadeado" in html

    client.post(reverse("taxi_dog_ligar", args=[c.p_thor.uuid]))
    html = client.get(reverse("taxi_dog") + f"?unidade={c.f.uuid}&dia={DIA}").content.decode()
    assert "data-conseguiu-falar" in html

    c.relogio.momento = as_(13, 15)
    [cartao] = cartoes_da_busca(c.dono, c.f, DIA)
    assert cartao.estado == busca_srv.VENCIDA and cartao.provas.completas
    resposta = client.post(reverse("taxi_dog_busca_nao_realizada", args=[c.p_thor.uuid]))
    assert resposta.status_code == 302
    [cartao] = cartoes_da_busca(c.dono, c.f, DIA)
    assert cartao.estado == busca_srv.MARCADA
    html = client.get(reverse("taxi_dog") + f"?unidade={c.f.uuid}&dia={DIA}").content.decode()
    assert "Aviso enviado a Tata" in html and "data-prazo" in html


@pytest.mark.django_db
def test_o_dono_b_nao_marca_a_busca_do_a(cena, client):
    c = cena
    _com_as_quatro_provas(c)
    with pytest.raises(ParadaTaxiDog.DoesNotExist):
        marcar_busca_nao_realizada(c.a.membro_dono_b, c.p_thor.uuid)
    client.force_login(c.a.membro_dono_b.user)
    assert client.post(reverse("taxi_dog_busca_nao_realizada", args=[c.p_thor.uuid])).status_code in (403, 404)
    assert not BuscaNaoRealizada.objects.exists()


# ─── 7. Achados dos revisores: a trava olha o estado; o prazo fecha; o motorista segue ───


@pytest.mark.django_db
def test_pediu_volta_nao_libera_a_ausencia_contra_quem_respondeu(cena):
    c = cena
    busca = _marcada(c)
    c.relogio.momento = as_(13, 20)
    pedir_volta(c.a.cliente, busca.uuid)
    assert not fila.pode_declarar_nao_comparecimento(c.thor, as_(15, 20))


@pytest.mark.django_db
def test_volta_aceita_so_libera_a_ausencia_com_a_nova_espera_provada(cena):
    c = cena
    busca = _marcada(c)
    c.relogio.momento = as_(13, 20)
    pedir_volta(c.a.cliente, busca.uuid)
    c.relogio.momento = as_(13, 22)
    mandar_de_novo(c.dono, busca.uuid)
    assert not fila.pode_declarar_nao_comparecimento(c.thor, as_(15, 20))
    nova = ParadaTaxiDog.objects.filter(viagem=c.ida, agendamento=c.thor, chegada_real__isnull=True).get()
    c.relogio.momento = as_(13, 25)
    marcar_a_caminho(c.dono, nova.uuid)
    c.relogio.momento = as_(13, 30)
    marcar_cheguei(c.dono, nova.uuid)
    assert not fila.pode_declarar_nao_comparecimento(c.thor, as_(13, 44))  # antes do fim + 15 também
    assert fila.pode_declarar_nao_comparecimento(c.thor, as_(15, 20))


@pytest.mark.django_db
def test_depois_de_nao_consigo_voltar_o_remarcar_fecha_no_prazo_do_cliente(cena):
    c = cena
    busca = _marcada(c)
    c.relogio.momento = as_(13, 20)
    pedir_volta(c.a.cliente, busca.uuid)
    nao_consigo_voltar(c.dono, busca.uuid)
    assert fila.pode_declarar_nao_comparecimento(c.thor, as_(15, 15))
    c.relogio.momento = as_(15, 15)
    with pytest.raises(BuscaRecusada, match="prazo"):
        remarcar_com_taxi_dog(c.a.cliente, busca.uuid)


@pytest.mark.django_db
def test_o_desfecho_do_remarcar_com_taxi_dog_diz_que_o_taxi_dog_fica_inteiro(cena):
    c = cena
    busca = _marcada(c)
    c.relogio.momento = as_(13, 20)
    remarcar_com_taxi_dog(c.a.cliente, busca.uuid)
    desfecho = desfecho_do_taxi_dog(c.reserva)
    assert not desfecho.segue and desfecho.retido_inteiro
    assert desfecho.marca == DESFECHO_REMARCOU_COM_TAXI_DOG


@pytest.mark.django_db
def test_marcada_a_busca_o_motorista_segue_e_nao_embarca_o_pet_da_primeira_parada(cena):
    from agendamentos.services.motorista_taxi_dog import ToqueRecusado, marcar_saida, viagem_na_tela

    c = cena
    _marcada(c)
    c.relogio.momento = as_(13, 16)
    with pytest.raises(ToqueRecusado):
        marcar_saida(c.dono, c.p_thor.uuid)
    tela = viagem_na_tela(c.dono, c.ida.uuid)
    assert tela.pets == 0  # a ida não fica presa em "Cheguei"


@pytest.mark.django_db
def test_o_aviso_de_nao_consigo_voltar_e_outro_texto(cena):
    c = cena
    busca = _marcada(c)
    c.relogio.momento = as_(13, 20)
    pedir_volta(c.a.cliente, busca.uuid)
    nao_consigo_voltar(c.dono, busca.uuid)
    motor.varrer(as_(13, 21))
    assert sorted(
        MensagemEnviada.objects.filter(tipo=TipoMensagem.BUSCA_NAO_FEITA).values_list("faixa", "template")
    ) == [(1, "BUSCA_NAO_FEITA"), (2, "BUSCA_NAO_VOLTA")]


# ─── A guarda "O motorista já está com o pet" (A126, T-096) ───


@pytest.mark.django_db
@pytest.mark.parametrize("com_o_pet", [None, "grupo", "um_pet"])
def test_motorista_com_o_pet_nao_deixa_marcar_a_busca(cena, com_o_pet):
    """`marcar_busca_nao_realizada` relê o grupo travado: o *"Com o pet"* tocado
    entre a tela e a marca (o grupo inteiro, ou só a Mel, acrescentada depois)
    recusa a marca. Controle (`None`): as mesmas quatro provas, sem a saída, marcam."""
    c = cena
    _com_as_quatro_provas(c)
    if com_o_pet == "grupo":
        marcar_saida(c.dono, c.p_thor.uuid)
    elif com_o_pet == "um_pet":
        ParadaTaxiDog.objects.filter(pk=c.p_mel.pk).update(saida_real=as_(13, 14))
    if com_o_pet is None:
        assert marcar_busca_nao_realizada(c.dono, c.p_thor.uuid).estado == BuscaNaoRealizada.Estado.AGUARDANDO
        return
    with pytest.raises(BuscaRecusada, match="O motorista já está com o pet"):
        marcar_busca_nao_realizada(c.dono, c.p_thor.uuid)
    assert not BuscaNaoRealizada.objects.exists()
    assert not AgendamentoEvento.objects.filter(dados__passo="BUSCA_NAO_REALIZADA").exists()
