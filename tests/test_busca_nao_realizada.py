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
from agendamentos.services import devolucao_pix
from agendamentos.services.busca_nao_realizada import (
    DESFECHO_PROBLEMA_NOSSO,
    DESFECHO_REMARCOU_COM_TAXI_DOG,
    BuscaRecusada,
    cartoes_da_busca,
    desfecho_do_taxi_dog,
    mandar_de_novo,
    marcar_busca_nao_realizada,
    nao_consigo_voltar,
    pedir_volta,
    problema_nosso,
    remarcar_com_taxi_dog,
    remarcar_sem_taxi_dog,
    vencer_buscas,
)
from agendamentos.services.eventos import transicionar
from agendamentos.services.motorista_taxi_dog import marcar_a_caminho, marcar_cheguei, marcar_saida
from agendamentos.services.reserva import ReservaInvalida, criar_reserva
from agendamentos.services.taxi_dog import adicionar_pet, criar_viagem, registrar_tentativa_contato, responder_tentativa_contato
from agendamentos.models import AtorTipo, MotivoCancelamento
from agendamentos.services.cancelamento import cancelar, previa
from agendamentos.services.confiabilidade import confiabilidade
from agendamentos.services.remarcacao import RemarcacaoInvalida, remarcacoes_tardias
from agendamentos.services.remarcar_pelo_tutor import opcoes as opcoes_de_remarcar
from django.core.exceptions import ValidationError
from agendamentos.services.pix_do_fornecedor import SoODono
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


# ─── "Problema nosso" (X6, T-096): a busca não acontece por culpa do pet shop ───


def _problema_nosso(c, motivo=MotivoCancelamento.PROBLEMA_NO_VEICULO, texto=""):
    return problema_nosso(c.dono, c.p_thor.uuid, motivo, texto)


@pytest.mark.django_db
@pytest.mark.parametrize("quando", ["antes_de_chegar", "esperando", "marcada", "volta_recusada"])
def test_problema_nosso_cancela_a_reserva_pelo_fornecedor_em_qualquer_estado(cena, quando):
    """Todos os pets saem da agenda num toque só, origem e ator FORNECEDOR, com o
    motivo C7 e a marca do desfecho; o taxi dog sai com o último, inteiro de volta."""
    c = cena
    if quando == "esperando":
        _ate_a_chegada(c)
    elif quando == "marcada":
        _marcada(c)
    elif quando == "volta_recusada":
        busca = _marcada(c)
        c.relogio.momento = as_(13, 20)
        pedir_volta(c.a.cliente, busca.uuid)
        nao_consigo_voltar(c.dono, busca.uuid)
    _problema_nosso(c)
    eventos = list(
        AgendamentoEvento.objects.filter(dados__desfecho=DESFECHO_PROBLEMA_NOSSO).order_by("id")
    )
    assert [e.agendamento_id for e in eventos] == [c.thor.pk, c.mel.pk]
    assert {(e.origem, e.ator_tipo, e.motivo, e.para_status) for e in eventos} == {
        (Origem.FORNECEDOR, AtorTipo.FORNECEDOR, MotivoCancelamento.PROBLEMA_NO_VEICULO, StatusAgendamento.CANCELADO)
    }
    assert len({e.dados["toque"] for e in eventos}) == 1
    assert [e.dados.get("taxi_dog_retencao_percentual") for e in eventos] == [None, 0]
    assert not ParadaTaxiDog.objects.filter(viagem=c.ida, chegada_real__isnull=True).exists()
    assert cartoes_da_busca(c.dono, c.f, DIA) == []


@pytest.mark.django_db
def test_problema_nosso_devolve_o_pix_inteiro_com_o_taxi_dog(cena):
    c = cena
    total = c.thor.valor_centavos + c.mel.valor_centavos + 2000
    Reserva.objects.filter(pk=c.reserva.pk).update(pix_confirmado_centavos=total)
    _marcada(c)
    _problema_nosso(c)
    [linha] = devolucao_pix.linhas(c.dono, c.f)
    assert (linha.total_centavos, linha.retido_centavos, linha.calculado_centavos) == (total, 0, total)
    assert "problema nosso" in linha.texto and "voltam inteiros" in linha.texto


@pytest.mark.django_db
def test_problema_nosso_conta_na_confiabilidade_do_pet_shop(cena):
    c = cena
    _problema_nosso(c)
    numeros = confiabilidade(c.f, 30, as_(23))
    assert numeros.cancelados_por_voce.quantidade == 2


@pytest.mark.django_db
def test_problema_nosso_avisa_o_tutor_uma_vez_sem_esperar_a_janela(cena):
    c = cena
    _marcada(c)
    _problema_nosso(c, MotivoCancelamento.FALTA_DE_PROFISSIONAL)
    motor.varrer(as_(13, 16))
    motor.varrer(as_(13, 17))
    avisos = MensagemEnviada.objects.filter(tipo=TipoMensagem.PROBLEMA_NOSSO)
    assert [(m.agendamento_id, m.template) for m in avisos] == [(None, "PROBLEMA_NOSSO_PAGO")]


@pytest.mark.django_db
@pytest.mark.parametrize(
    "motivo, texto, erro",
    [
        ("", "", "Escolha o motivo"),
        (MotivoCancelamento.SAUDE, "", "Escolha o motivo"),
        (MotivoCancelamento.OUTRO, "  ", "escreva"),
    ],
)
def test_problema_nosso_exige_motivo_da_lista(cena, motivo, texto, erro):
    c = cena
    with pytest.raises(BuscaRecusada, match=f"(?i){erro}"):
        _problema_nosso(c, motivo, texto)
    assert not AgendamentoEvento.objects.filter(dados__desfecho=DESFECHO_PROBLEMA_NOSSO).exists()


@pytest.mark.django_db
def test_problema_nosso_com_outro_motivo_guarda_o_texto(cena):
    c = cena
    _problema_nosso(c, MotivoCancelamento.OUTRO, " motorista acidentado ")
    assert set(
        AgendamentoEvento.objects.filter(dados__desfecho=DESFECHO_PROBLEMA_NOSSO).values_list("dados__motivo_texto", flat=True)
    ) == {"motorista acidentado"}


@pytest.mark.django_db
def test_problema_nosso_so_o_dono(cena):
    c = cena
    with pytest.raises(SoODono):
        problema_nosso(c.a.membro_operador_a_fixo, c.p_thor.uuid, MotivoCancelamento.PROBLEMA_NO_VEICULO)
    with pytest.raises(ParadaTaxiDog.DoesNotExist):
        problema_nosso(c.a.membro_dono_b, c.p_thor.uuid, MotivoCancelamento.PROBLEMA_NO_VEICULO)
    assert not AgendamentoEvento.objects.filter(dados__desfecho=DESFECHO_PROBLEMA_NOSSO).exists()


@pytest.mark.django_db
@pytest.mark.parametrize("com_o_pet", ["grupo", "um_pet", "chegou_na_loja"])
def test_problema_nosso_nao_vale_com_o_pet_ja_com_o_pet_shop(cena, com_o_pet):
    c = cena
    _com_as_quatro_provas(c)
    if com_o_pet == "grupo":
        marcar_saida(c.dono, c.p_thor.uuid)
    elif com_o_pet == "um_pet":
        ParadaTaxiDog.objects.filter(pk=c.p_mel.pk).update(saida_real=as_(13, 14))
    else:
        type(c.mel).objects.filter(pk=c.mel.pk).update(chegada_real=as_(13, 14))
    with pytest.raises(BuscaRecusada, match="O motorista já está com o pet"):
        _problema_nosso(c)
    assert not AgendamentoEvento.objects.filter(dados__desfecho=DESFECHO_PROBLEMA_NOSSO).exists()


@pytest.mark.django_db
def test_problema_nosso_nao_vale_depois_que_o_tutor_remarcou(cena):
    c = cena
    busca = _marcada(c)
    remarcar_com_taxi_dog(c.a.cliente, busca.uuid)
    with pytest.raises(BuscaRecusada, match="já remarcou"):
        _problema_nosso(c)


@pytest.mark.django_db
def test_problema_nosso_so_na_ida_de_hoje(cena):
    c = cena
    c.relogio.momento = as_(12, 50, dia=DIA - datetime.timedelta(days=1))
    with pytest.raises(BuscaRecusada, match="não é de hoje"):
        _problema_nosso(c)
    c.relogio.momento = as_(12, 50)
    volta = criar_viagem(
        fornecedor=c.f, veiculo=c.ida.veiculo, motorista=c.ida.motorista, data=DIA, sentido=SentidoViagem.VOLTA,
        janela_inicio=as_(15, 10), janela_fim=as_(15, 30),
    )
    p_volta = adicionar_pet(volta, c.thor)
    with pytest.raises(BuscaRecusada, match="da busca"):
        problema_nosso(c.dono, p_volta.uuid, MotivoCancelamento.PROBLEMA_NO_VEICULO)


@pytest.mark.django_db
def test_problema_nosso_pela_tela(cena, client):
    c = cena
    _ate_a_chegada(c)
    tela = reverse("taxi_dog") + f"?unidade={c.f.uuid}&dia={DIA}"
    client.force_login(c.dono.user)
    html = client.get(tela).content.decode()
    assert "data-problema-nosso" in html and "Tata recebe o valor integral de volta" in html
    resposta = client.post(reverse("taxi_dog_problema_nosso", args=[c.p_thor.uuid]), {"motivo": "OUTRO"})
    assert resposta.status_code == 302
    assert not AgendamentoEvento.objects.filter(dados__desfecho=DESFECHO_PROBLEMA_NOSSO).exists()
    resposta = client.post(
        reverse("taxi_dog_problema_nosso", args=[c.p_thor.uuid]), {"motivo": "PROBLEMA_NO_VEICULO"}, follow=True
    )
    assert "Busca cancelada por problema nosso" in resposta.content.decode()
    assert "data-problema-nosso" not in client.get(tela).content.decode()

    client.force_login(c.a.membro_operador_a_fixo.user)
    assert client.post(reverse("taxi_dog_problema_nosso", args=[c.p_thor.uuid]), {"motivo": "OUTRO"}).status_code == 403


# ─── "Remarcar sem taxi dog" (I1, I3, T-096): remarcação normal, taxi dog encerrado ───


def _loja_aberta(c):
    """A loja aberta 9–18 na segunda: o horário novo do mesmo dia (16h) é possível."""
    from agendamentos.models import DiaSemana
    from agendamentos.services.disponibilidade import criar_regra_disponibilidade

    criar_regra_disponibilidade(c.f, DiaSemana.SEGUNDA, datetime.time(9), datetime.time(18))


def _remarcou_sem_taxi_dog(c):
    _loja_aberta(c)
    busca = _marcada(c)
    c.relogio.momento = as_(13, 20)
    livres = opcoes_de_remarcar(c.reserva, sem_taxi_dog=True)
    assert livres, "o cenário precisa de horário livre para remarcar"
    inicio = livres[0][0]
    busca, movidos = remarcar_sem_taxi_dog(c.a.cliente, busca.uuid, inicio)
    c.reserva.refresh_from_db()
    return busca, inicio


@pytest.mark.django_db
def test_remarcar_sem_taxi_dog_move_os_pets_e_encerra_o_taxi_dog(cena):
    c = cena
    busca, inicio = _remarcou_sem_taxi_dog(c)
    assert busca.estado == BuscaNaoRealizada.Estado.REMARCOU_SEM_TAXI_DOG
    assert c.reserva.taxi_dog_encerrado_em == as_(13, 20)
    assert (c.reserva.taxi_dog, c.reserva.taxi_dog_valor_centavos, c.reserva.taxi_dog_vale) == (True, 2000, False)
    c.thor.refresh_from_db()
    c.mel.refresh_from_db()
    assert (c.thor.inicio, c.thor.status, c.mel.status) == (inicio, StatusAgendamento.AGENDADO, StatusAgendamento.AGENDADO)
    # Remarcação normal, em cima da hora: consome 1 das 2 tardias (§2.4).
    assert remarcacoes_tardias(c.reserva) == 1
    # A parada da busca que falhou fica (prova); nada cancelado, nada a devolver.
    assert ParadaTaxiDog.objects.filter(pk=c.p_thor.pk).exists()
    assert not AgendamentoEvento.objects.filter(para_status=StatusAgendamento.CANCELADO).exists()
    assert devolucao_pix.linhas(c.dono, c.f) == []
    assert desfecho_do_taxi_dog(c.reserva).retido_inteiro
    [cartao] = cartoes_da_busca(c.dono, c.f, DIA)
    assert cartao.remarcou_para == inicio


@pytest.mark.django_db
def test_depois_de_remarcar_sem_taxi_dog_o_motorista_nao_busca_mais(cena):
    c = cena
    _, inicio = _remarcou_sem_taxi_dog(c)
    c.thor.refresh_from_db()
    dia_novo = inicio.astimezone(instante_local(DIA, datetime.time(0)).tzinfo).date()
    nova = criar_viagem(
        fornecedor=c.f, veiculo=c.ida.veiculo, motorista=c.ida.motorista, data=dia_novo, sentido=SentidoViagem.IDA,
        janela_inicio=inicio - datetime.timedelta(minutes=40), janela_fim=inicio - datetime.timedelta(minutes=30),
    )
    from agendamentos.services.taxi_dog import validar_parada

    with pytest.raises(ValidationError, match="remarcou sem taxi dog"):
        validar_parada(ParadaTaxiDog(viagem=nova, agendamento=c.thor, ordem=1, janela_inicio=nova.janela_inicio, janela_fim=nova.janela_fim))
    # Com taxi dog, a ausência pedia a busca; agora vale a regra de sempre.
    assert busca_srv.ausencia_liberada_pelo_taxi_dog(c.thor)


@pytest.mark.django_db
def test_cancelar_depois_nao_poe_o_taxi_dog_encerrado_em_linha_nenhuma(cena):
    """O taxi dog encerrado ficou com o pet shop pela busca: cancelar depois não o
    devolve nem o retém pela escada (o texto diria o motivo errado)."""
    c = cena
    total = c.thor.valor_centavos + c.mel.valor_centavos + 2000
    Reserva.objects.filter(pk=c.reserva.pk).update(pix_confirmado_centavos=total)
    _remarcou_sem_taxi_dog(c)
    reserva = Reserva.objects.get(pk=c.reserva.pk)
    so_o_thor = previa(reserva, [str(c.thor.uuid)])
    assert so_o_thor.taxi_dog is None and not so_o_thor.taxi_dog_segue
    p = previa(reserva, [str(c.thor.uuid), str(c.mel.uuid)])
    assert p.taxi_dog is None
    retido = sum(linha.retido_centavos for linha in p.escolhidos)
    cancelar(reserva, [str(c.thor.uuid), str(c.mel.uuid)], ator_user=c.a.cliente.user)
    [linha] = devolucao_pix.linhas(c.dono, c.f)
    servicos = c.thor.valor_centavos + c.mel.valor_centavos
    assert (linha.total_centavos, linha.retido_centavos, linha.calculado_centavos) == (servicos, retido, servicos - retido)
    assert "taxi dog" not in linha.texto


@pytest.mark.django_db
def test_ausencia_depois_de_remarcar_sem_taxi_dog_nao_leva_o_taxi_dog(cena):
    """A ausência no horário novo não carrega o taxi dog: a contestação aceita
    devolveria a retenção inteira, e o taxi dog ficou com o pet shop pela busca."""
    c = cena
    _remarcou_sem_taxi_dog(c)
    for agendamento in (c.thor, c.mel):
        agendamento.refresh_from_db()
        transicionar(
            agendamento, StatusAgendamento.NAO_COMPARECEU, ator_user=c.dono.user,
            ator_tipo=AtorTipo.FORNECEDOR, origem=Origem.CLIENTE, dados={"retencao_percentual": 50},
        )
    assert devolucao_pix.destinos_do_taxi_dog([c.reserva.pk]) == {}


@pytest.mark.django_db
def test_remarcar_sem_taxi_dog_uma_vez_so(cena):
    c = cena
    busca, inicio = _remarcou_sem_taxi_dog(c)
    outro = opcoes_de_remarcar(c.reserva)[-1][0]
    with pytest.raises(BuscaRecusada, match="prazo"):
        remarcar_sem_taxi_dog(c.a.cliente, busca.uuid, outro)
    assert remarcacoes_tardias(c.reserva) == 1
    with pytest.raises(BuscaRecusada, match="remarcou"):
        _problema_nosso(c)


@pytest.mark.django_db
def test_remarcar_sem_taxi_dog_recusa_com_o_motorista_em_outra_parada_da_reserva(cena):
    """P3: outra parada da reserva com "Cheguei" (outra ida, ou a volta) quer dizer
    que o motorista está lá — remarcar largaria o pet na rota."""
    c = cena
    _loja_aberta(c)
    busca = _marcada(c)
    c.relogio.momento = as_(13, 20)
    volta = criar_viagem(
        fornecedor=c.f, veiculo=c.ida.veiculo, motorista=c.ida.motorista, data=DIA, sentido=SentidoViagem.VOLTA,
        janela_inicio=as_(15, 10), janela_fim=as_(15, 30),
    )
    ParadaTaxiDog.objects.filter(pk=adicionar_pet(volta, c.mel).pk).update(chegada_real=as_(13, 19))
    inicio = opcoes_de_remarcar(c.reserva, sem_taxi_dog=True)[0][0]
    with pytest.raises(BuscaRecusada, match="motorista já está"):
        remarcar_sem_taxi_dog(c.a.cliente, busca.uuid, inicio)
    c.reserva.refresh_from_db()
    assert c.reserva.taxi_dog_encerrado_em is None


@pytest.mark.django_db
def test_problema_nosso_com_taxi_dog_incluso_nao_fala_em_taxi_dog(cena, client):
    c = cena
    Reserva.objects.filter(pk=c.reserva.pk).update(taxi_dog_valor_centavos=0)
    _ate_a_chegada(c)
    client.force_login(c.dono.user)
    html = client.get(reverse("taxi_dog") + f"?unidade={c.f.uuid}&dia={DIA}").content.decode()
    assert "Tata recebe o valor integral de volta, devolvido" in html
    _problema_nosso(c)
    motor.varrer(as_(13, 1))
    assert list(MensagemEnviada.objects.filter(tipo=TipoMensagem.PROBLEMA_NOSSO).values_list("template", flat=True)) == [
        "PROBLEMA_NOSSO_PAGO_INCLUSO"
    ]


@pytest.mark.django_db
def test_problema_nosso_antes_do_pix_avisa_sem_pix(cena):
    c = cena
    type(c.thor).objects.filter(reserva=c.reserva).update(status=StatusAgendamento.AGUARDANDO_PAGAMENTO)
    _problema_nosso(c)
    motor.varrer(as_(12, 51))
    assert list(MensagemEnviada.objects.filter(tipo=TipoMensagem.PROBLEMA_NOSSO).values_list("template", flat=True)) == [
        "PROBLEMA_NOSSO_SEM_PIX"
    ]


@pytest.mark.django_db
def test_remarcar_sem_taxi_dog_so_no_prazo_e_uma_vez(cena):
    c = cena
    busca = _marcada(c)
    c.relogio.momento = as_(13, 31)  # os 15 min do aviso venceram
    inicio = as_(16)
    with pytest.raises(BuscaRecusada, match="prazo"):
        remarcar_sem_taxi_dog(c.a.cliente, busca.uuid, inicio)
    c.reserva.refresh_from_db()
    assert c.reserva.taxi_dog_encerrado_em is None


@pytest.mark.django_db
def test_horario_recusado_nao_encerra_o_taxi_dog(cena):
    c = cena
    _loja_aberta(c)
    busca = _marcada(c)
    c.relogio.momento = as_(13, 20)
    with pytest.raises(RemarcacaoInvalida):
        remarcar_sem_taxi_dog(c.a.cliente, busca.uuid, as_(3))
    c.reserva.refresh_from_db()
    busca.refresh_from_db()
    assert c.reserva.taxi_dog_encerrado_em is None
    assert busca.estado == BuscaNaoRealizada.Estado.AGUARDANDO


@pytest.mark.django_db
def test_remarcar_sem_taxi_dog_pela_tela(cena, client):
    c = cena
    _loja_aberta(c)
    busca = _marcada(c)
    c.relogio.momento = as_(13, 20)
    client.force_login(c.a.cliente.user)
    pagina = client.get(reverse("busca_nao_realizada", args=[busca.uuid])).content.decode()
    assert "data-remarcar-sem-taxi-dog" in pagina
    url = reverse("busca_remarcar_sem_taxi_dog", args=[busca.uuid])
    tela = client.get(url).content.decode()
    assert "Remarcar sem taxi dog" in tela and "data-sem-taxi-dog" in tela and "data-tardia" in tela
    inicio = opcoes_de_remarcar(c.reserva, sem_taxi_dog=True)[0][0]
    resposta = client.post(url, {"inicio": inicio.isoformat()})
    assert resposta.status_code == 302
    busca.refresh_from_db()
    assert busca.estado == BuscaNaoRealizada.Estado.REMARCOU_SEM_TAXI_DOG
    assert "data-remarcou-sem" in client.get(reverse("busca_nao_realizada", args=[busca.uuid])).content.decode()

    client.force_login(c.dono.user)
    html = client.get(reverse("taxi_dog") + f"?unidade={c.f.uuid}&dia={DIA}").content.decode()
    assert "data-remarcou-sem-taxi-dog" in html and "data-problema-nosso" not in html


@pytest.mark.django_db
def test_remarcar_sem_taxi_dog_de_outro_tutor_e_404(cena, client):
    c = cena
    busca = _marcada(c)
    outro = get_user_model().objects.create_user(username="outro_tutor")
    PerfilCliente.objects.create(user=outro, telefone=celular_unico())
    client.force_login(outro)
    assert client.get(reverse("busca_remarcar_sem_taxi_dog", args=[busca.uuid])).status_code == 404


@pytest.mark.django_db
def test_remarcou_sem_taxi_dog_sai_da_montagem_e_libera_o_lugar(cena):
    from agendamentos.services.montagem_taxi_dog import montagem_do_dia
    from agendamentos.services.taxi_dog import pets_na_viagem

    c = cena
    _remarcou_sem_taxi_dog(c)
    montagem = montagem_do_dia(c.dono, c.f, DIA)
    na_tela = {p.agendamento_uuid for v in montagem.viagens for p in v.pets}
    na_tela |= {p.agendamento_uuid for p in montagem.sem_viagem}
    assert not na_tela & {str(c.thor.uuid), str(c.mel.uuid)}
    assert pets_na_viagem(c.ida) == 0


@pytest.mark.django_db
def test_fechar_o_dia_depois_de_remarcar_sem_taxi_dog_nao_devolve_o_taxi_dog(cena):
    """G154 (a), decisão da Thábata (20/12/2026): o taxi dog que ficou com o pet shop
    pela busca não volta nem quando o pet shop fecha o dia — o tutor recebe os serviços.
    A parada da busca (prova) não segura a reserva no fechamento."""
    from agendamentos.models import MotivoCancelamento as M
    from agendamentos.models import ReservaFechada
    from agendamentos.services import fechamento as f

    c = cena
    total = c.thor.valor_centavos + c.mel.valor_centavos + 2000
    Reserva.objects.filter(pk=c.reserva.pk).update(pix_confirmado_centavos=total)
    _remarcou_sem_taxi_dog(c)
    lista = f.atingidos(c.f, DIA)
    [atingida] = [r for r in lista.reservas if r.reserva.pk == c.reserva.pk]
    servicos = c.thor.valor_centavos + c.mel.valor_centavos
    assert atingida.valor_centavos == servicos
    f.fechar_o_dia(
        c.dono, c.f, DIA, motivo=M.SAUDE, vistos=lista.uuids, devolver_visto=lista.devolver_centavos
    )
    assert ReservaFechada.objects.get(reserva=c.reserva).valor_centavos == servicos
    assert ParadaTaxiDog.objects.filter(pk=c.p_thor.pk).exists()


# ─── Fechamento da busca completa (T-050): revisão local e /code-review ───


@pytest.mark.django_db
def test_reserva_criada_depois_de_remarcar_sem_taxi_dog_manda_levar_a_loja(cena, client):
    c = cena
    url = reverse("reserva_criada", args=[c.reserva.uuid])
    client.force_login(c.a.cliente.user)
    assert "Taxi dog em Av. Portugal, 1200" in client.get(url).content.decode()  # controle
    _remarcou_sem_taxi_dog(c)
    html = client.get(url).content.decode()
    assert "Você leva à loja" in html and "Taxi dog em" not in html


@pytest.mark.django_db
@pytest.mark.parametrize("pago", [True, False])
def test_problema_nosso_so_manda_devolver_o_pix_recebido(cena, client, pago):
    c = cena
    if pago:
        total = c.thor.valor_centavos + c.mel.valor_centavos + 2000
        Reserva.objects.filter(pk=c.reserva.pk).update(pix_confirmado_centavos=total)
    else:
        type(c.thor).objects.filter(reserva=c.reserva).update(status=StatusAgendamento.AGUARDANDO_PAGAMENTO)
    client.force_login(c.dono.user)
    ParadaTaxiDog.objects.filter(viagem=c.ida).update(a_caminho_em=as_(12, 40), chegada_real=as_(12, 45))
    antes = client.get(reverse("taxi_dog") + f"?unidade={c.f.uuid}&dia={DIA}").content.decode()
    assert ("recebe o valor integral de volta" in antes) is pago  # o diálogo, antes do toque
    html = client.post(
        reverse("taxi_dog_problema_nosso", args=[c.p_thor.uuid]), {"motivo": "PROBLEMA_NO_VEICULO"}, follow=True
    ).content.decode()
    assert "Busca cancelada por problema nosso" in html
    assert ("Devolva o valor integral" in html) is pago
    aviso = "não foi confirmado. Se ele já caiu na sua conta, devolva o valor ao tutor."
    assert (aviso in antes) is not pago and (aviso in html) is not pago
    assert "nada a devolver" not in antes + html
    assert len(devolucao_pix.linhas(c.dono, c.f)) == int(pago)


@pytest.mark.django_db
@pytest.mark.parametrize("pediu_volta", [True, False])
def test_problema_nosso_encerra_a_busca_na_pagina_do_tutor(cena, client, pediu_volta):
    """O pet shop cancelou: a página não manda deixar o pet pronto nem oferece voltar, e
    a aba velha é recusada."""
    c = cena
    busca = _marcada(c)
    c.relogio.momento = as_(13, 20)
    pagina = reverse("busca_nao_realizada", args=[busca.uuid])
    detalhe = reverse("meu_agendamento", args=[c.reserva.uuid])
    client.force_login(c.a.cliente.user)
    if pediu_volta:
        pedir_volta(c.a.cliente, busca.uuid)
        assert "data-pedido-enviado" in client.get(pagina).content.decode()  # controle
    else:
        assert "data-pode-voltar" in client.get(pagina).content.decode()  # controle
    assert "data-busca-nao-realizada" in client.get(detalhe).content.decode()  # controle

    _problema_nosso(c)

    html = client.get(pagina).content.decode()
    assert "data-busca-encerrada" in html
    for velho in ("data-pedido-enviado", "data-pode-voltar", "data-remarcar-com-taxi-dog", "data-regra", "data-prazo"):
        assert velho not in html
    assert "data-busca-nao-realizada" not in client.get(detalhe).content.decode()
    with pytest.raises(BuscaRecusada):
        pedir_volta(c.a.cliente, busca.uuid)
    busca.refresh_from_db()
    assert busca.estado == (BuscaNaoRealizada.Estado.PEDIU_VOLTA if pediu_volta else BuscaNaoRealizada.Estado.AGUARDANDO)


@pytest.mark.django_db
def test_a_busca_da_reserva_sem_pix_confirmado_nao_esta_encerrada(cena, client):
    """O Pix ainda não confirmado não tira o pet da agenda: a página segue respondendo."""
    c = cena
    type(c.thor).objects.filter(reserva=c.reserva).update(status=StatusAgendamento.AGUARDANDO_PAGAMENTO)
    busca = _marcada(c)
    client.force_login(c.a.cliente.user)
    html = client.get(reverse("busca_nao_realizada", args=[busca.uuid])).content.decode()
    assert "data-pode-voltar" in html and "data-busca-encerrada" not in html
    assert pedir_volta(c.a.cliente, busca.uuid).estado == BuscaNaoRealizada.Estado.PEDIU_VOLTA


@pytest.mark.django_db
@pytest.mark.parametrize("quem", ["pet_shop_sem_pix", "pet_shop_pago", "tutor"])
def test_a_busca_encerrada_nao_fala_em_devolucao(cena, client, quem):
    """O valor depende do que já foi retido e devolvido: quem diz é o agendamento."""
    c = cena
    busca = _marcada(c)
    if quem == "tutor":
        for a in (c.thor, c.mel):
            transicionar(
                a, StatusAgendamento.CANCELADO, ator_user=c.a.cliente.user, ator_tipo=AtorTipo.CLIENTE,
                origem=Origem.CLIENTE,
            )
    else:
        if quem == "pet_shop_sem_pix":
            type(c.thor).objects.filter(reserva=c.reserva).update(status=StatusAgendamento.AGUARDANDO_PAGAMENTO)
        _problema_nosso(c)
    client.force_login(c.a.cliente.user)
    html = client.get(reverse("busca_nao_realizada", args=[busca.uuid])).content.decode()
    assert "data-busca-encerrada" in html and "devolve" not in html


@pytest.mark.django_db
def test_depois_do_problema_nosso_as_outras_respostas_tambem_sao_recusadas(cena, client):
    c = cena
    busca = _marcada(c)
    _problema_nosso(c)
    with pytest.raises(BuscaRecusada, match="mais pet desta busca"):
        remarcar_com_taxi_dog(c.a.cliente, busca.uuid)
    with pytest.raises(BuscaRecusada, match="mais pet desta busca"):
        remarcar_sem_taxi_dog(c.a.cliente, busca.uuid, as_(15), None)
    client.force_login(c.a.cliente.user)
    pagina = reverse("busca_nao_realizada", args=[busca.uuid])
    sem = client.get(reverse("busca_remarcar_sem_taxi_dog", args=[busca.uuid]))
    assert (sem.status_code, sem.url) == (302, pagina)


@pytest.mark.django_db
def test_a_busca_encerrada_fala_so_dos_pets_dela(cena, client):
    """A Mel, noutra ida, segue agendada: a reserva não foi cancelada."""
    c = cena
    c.p_mel.delete()
    busca = _marcada(c)
    assert busca.provas["agendamentos"] == [c.thor.pk]
    transicionar(
        c.thor, StatusAgendamento.CANCELADO, ator_user=c.a.cliente.user, ator_tipo=AtorTipo.CLIENTE,
        origem=Origem.CLIENTE,
    )
    client.force_login(c.a.cliente.user)
    html = client.get(reverse("busca_nao_realizada", args=[busca.uuid])).content.decode()
    assert "não volta para buscar Thor," in html and "reserva foi cancelada" not in html


@pytest.mark.django_db
def test_com_o_pet_em_atendimento_a_pagina_nao_fala_em_nao_comparecimento(cena, client):
    """O tutor levou o pet à loja dentro dos 15 min: não há ausência a cobrar."""
    c = cena
    busca = _marcada(c)
    type(c.thor).objects.filter(reserva=c.reserva).update(status=StatusAgendamento.EM_ANDAMENTO)
    client.force_login(c.a.cliente.user)
    html = client.get(reverse("busca_nao_realizada", args=[busca.uuid])).content.decode()
    assert "O prazo para responder acabou" not in html


@pytest.mark.django_db
def test_com_um_pet_ainda_na_agenda_a_busca_segue_aberta(cena, client):
    """Controle: só a saída do último pet encerra a busca."""
    c = cena
    busca = _marcada(c)
    transicionar(
        c.mel, StatusAgendamento.CANCELADO, ator_user=c.a.cliente.user, ator_tipo=AtorTipo.CLIENTE,
        origem=Origem.CLIENTE,
    )
    client.force_login(c.a.cliente.user)
    html = client.get(reverse("busca_nao_realizada", args=[busca.uuid])).content.decode()
    assert "data-pode-voltar" in html and "data-busca-encerrada" not in html
    pedir_volta(c.a.cliente, busca.uuid)


# ─── Fechamento da E7 (T-051): /code-review ───


@pytest.mark.django_db
@pytest.mark.parametrize("status", [StatusAgendamento.EXPIRADO, StatusAgendamento.CANCELADO])
def test_sem_pet_na_agenda_o_cartao_nao_oferece_problema_nosso(cena, client, status):
    """A reserva não paga que expirou, ou foi cancelada, contava como paga: o diálogo
    prometia o valor integral, e o toque era recusado."""
    c = cena
    _marcada(c)
    client.force_login(c.dono.user)
    url = reverse("taxi_dog") + f"?unidade={c.f.uuid}&dia={DIA}"
    assert "data-problema-nosso" in client.get(url).content.decode()  # controle
    type(c.thor).objects.filter(reserva=c.reserva).update(status=status)
    html = client.get(url).content.decode()
    assert "data-cartao-busca" in html
    assert "data-problema-nosso" not in html and "recebe o valor integral de volta" not in html


@pytest.mark.django_db
def test_problema_nosso_segue_valendo_com_o_outro_pet_na_agenda(cena, client):
    """A unidade é a reserva: o Thor saiu, a Mel (noutra ida) ainda vai, e o Pix foi pago."""
    c = cena
    c.p_mel.delete()
    _marcada(c)
    type(c.thor).objects.filter(pk=c.thor.pk).update(status=StatusAgendamento.CANCELADO)
    client.force_login(c.dono.user)
    html = client.get(reverse("taxi_dog") + f"?unidade={c.f.uuid}&dia={DIA}").content.decode()
    assert "data-problema-nosso" in html and "recebe o valor integral de volta" in html


# ─── O cartão da busca só diz e oferece o que vale (G159 (g), (h) e (l)) ───

MOTIVO_JA_COM_O_PET_SHOP = "O motorista já está com o pet, ou um pet desta reserva já foi atendido. Fale com o tutor."


def _pagina_do_dono(c, client):
    client.force_login(c.dono.user)
    return client.get(reverse("taxi_dog") + f"?unidade={c.f.uuid}&dia={DIA}").content.decode()


@pytest.mark.django_db
@pytest.mark.parametrize("status", [StatusAgendamento.EXPIRADO, StatusAgendamento.CANCELADO])
@pytest.mark.parametrize("pediu_volta", [False, True])
def test_o_cartao_diz_que_a_busca_foi_encerrada(cena, client, status, pediu_volta):
    c = cena
    busca = _marcada(c)
    if pediu_volta:
        pedir_volta(c.a.cliente, busca.uuid)
    html = _pagina_do_dono(c, client)
    assert ("data-mandar-de-novo" if pediu_volta else "data-prazo") in html  # controle
    assert "Esta busca foi encerrada" not in html

    type(c.thor).objects.filter(pk=c.thor.pk).update(status=status)
    assert "Esta busca foi encerrada" not in _pagina_do_dono(c, client)  # a Mel ainda vai
    type(c.thor).objects.filter(pk=c.mel.pk).update(status=status)
    html = _pagina_do_dono(c, client)
    assert "Esta busca foi encerrada" in html
    assert "Thor e Mel saíram da agenda, e o motorista não precisa voltar." in html
    for sumiu in ("data-prazo", "Aviso enviado", "data-mandar-de-novo", "data-nao-consigo-voltar", "pediu nova busca"):
        assert sumiu not in html


@pytest.mark.django_db
def test_a_busca_encerrada_de_um_pet_so_fala_dele(cena, client):
    """A Mel, da mesma reserva, segue na agenda: o cartão não diz que a reserva saiu."""
    c = cena
    c.p_mel.delete()
    _marcada(c)
    type(c.thor).objects.filter(pk=c.thor.pk).update(status=StatusAgendamento.CANCELADO)
    html = _pagina_do_dono(c, client)
    assert "Thor saiu da agenda, e o motorista não precisa voltar." in html


@pytest.mark.django_db
def test_quem_remarcou_com_taxi_dog_segue_com_a_devolucao_no_cartao(cena, client):
    """Os pets também ficam `CANCELADO`, mas ainda há o que devolver."""
    c = cena
    remarcar_com_taxi_dog(c.a.cliente, _marcada(c).uuid)
    html = _pagina_do_dono(c, client)
    assert "data-devolver" in html and "Esta busca foi encerrada" not in html


@pytest.mark.django_db
@pytest.mark.parametrize("caso", ["com_o_motorista", "chegou_na_loja", "em_atendimento", "concluido"])
def test_problema_nosso_da_lugar_ao_motivo_quando_o_toque_seria_recusado(cena, client, caso):
    """O Thor não desceu; a Mel, noutra ida, já está com o pet shop."""
    c = cena
    c.p_mel.delete()
    denis = Profissional.objects.create(fornecedor=c.f, nome="Dênis", dirige=True)
    outra = criar_viagem(
        fornecedor=c.f, veiculo=c.a.veiculo_a, motorista=denis, data=DIA, sentido=SentidoViagem.IDA,
        janela_inicio=as_(13), janela_fim=as_(13, 10),
    )
    da_mel = adicionar_pet(outra, c.mel)
    _marcada(c)
    html = _pagina_do_dono(c, client)
    assert "data-problema-nosso" in html and MOTIVO_JA_COM_O_PET_SHOP not in html  # controle

    mel = type(c.mel).objects.filter(pk=c.mel.pk)
    if caso == "com_o_motorista":
        marcar_a_caminho(c.dono, da_mel.uuid)
        marcar_cheguei(c.dono, da_mel.uuid)
        marcar_saida(c.dono, da_mel.uuid)
    elif caso == "chegou_na_loja":
        mel.update(chegada_real=as_(13, 10))
    else:
        mel.update(status=StatusAgendamento.EM_ANDAMENTO if caso == "em_atendimento" else StatusAgendamento.CONCLUIDO)
    with pytest.raises(BuscaRecusada, match="Fale com o tutor"):  # é a recusa do serviço
        _problema_nosso(c)
    html = _pagina_do_dono(c, client)
    assert "data-problema-nosso" not in html and MOTIVO_JA_COM_O_PET_SHOP in html


@pytest.mark.django_db
def test_problema_nosso_da_lugar_ao_motivo_com_o_taxi_dog_encerrado_por_outra_busca(cena, client):
    c = cena
    _marcada(c)
    assert "data-problema-nosso" in _pagina_do_dono(c, client)  # controle
    Reserva.objects.filter(pk=c.reserva.pk).update(taxi_dog_encerrado_em=as_(13, 18))
    with pytest.raises(BuscaRecusada, match="remarcou sem taxi dog"):
        _problema_nosso(c)
    html = _pagina_do_dono(c, client)
    assert "data-problema-nosso" not in html
    assert "O tutor remarcou sem taxi dog: não há mais busca nesta reserva." in html


# ─── Antes do piloto (31/12/2026): G159 (t) e (u) ───


@pytest.mark.django_db
def test_problema_nosso_da_lugar_ao_motivo_com_o_pet_ja_na_volta(cena, client):
    """Ninguém tocou nada na ida nem na loja, mas o motorista já saiu com o Thor na volta."""
    c = cena
    volta = criar_viagem(
        fornecedor=c.f, veiculo=c.ida.veiculo, motorista=c.ida.motorista, data=DIA, sentido=SentidoViagem.VOLTA,
        janela_inicio=as_(16), janela_fim=as_(16, 30),
    )
    na_volta = adicionar_pet(volta, c.thor)
    _marcada(c)
    assert "data-problema-nosso" in _pagina_do_dono(c, client)  # controle
    marcar_a_caminho(c.dono, na_volta.uuid)
    with pytest.raises(BuscaRecusada, match="Fale com o tutor"):
        _problema_nosso(c)
    c.thor.refresh_from_db()
    assert c.thor.status == StatusAgendamento.AGENDADO
    html = _pagina_do_dono(c, client)
    assert "data-problema-nosso" not in html and MOTIVO_JA_COM_O_PET_SHOP in html


@pytest.mark.django_db
def test_o_cartao_da_outra_ida_para_de_esperar_quem_remarcou_sem_taxi_dog(cena, client):
    c = cena
    _marcada(c)
    assert "data-prazo" in _pagina_do_dono(c, client)  # controle
    Reserva.objects.filter(pk=c.reserva.pk).update(taxi_dog_encerrado_em=as_(13, 18))
    html = _pagina_do_dono(c, client)
    assert "Esta busca foi encerrada" in html and "O tutor remarcou sem taxi dog" in html
    assert "data-prazo" not in html and "Aviso enviado a" not in html


@pytest.mark.django_db
def test_com_todos_ausentes_o_cartao_nao_diz_que_a_reserva_continua(cena, client):
    c = cena
    _marcada(c)
    c.relogio.momento = as_(15, 20)
    vencer_buscas(as_(15, 20))
    pets = type(c.thor).objects.filter(reserva=c.reserva)
    pets.filter(pk=c.thor.pk).update(status=StatusAgendamento.NAO_COMPARECEU)
    assert "A reserva continua" in _pagina_do_dono(c, client)  # a Mel ainda vai
    pets.filter(pk=c.mel.pk).update(status=StatusAgendamento.CANCELADO)
    assert "Thor não compareceu" in _pagina_do_dono(c, client)
    pets.update(status=StatusAgendamento.NAO_COMPARECEU)
    html = _pagina_do_dono(c, client)
    assert "Thor e Mel não compareceram" in html and "A reserva continua" not in html
