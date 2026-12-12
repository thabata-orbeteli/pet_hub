"""T-031 — a tela do motorista do taxi dog.

`docs/arch/telas.md` §17.11.13 · `taxi-dog.html` X4, X5, X10, X13–X15 ·
`notificacoes.md` §5.1, §5.2 · `docs/arch/modelagem-dados.md` §3.5.4, §3.7.7.

- **O "desça" só para os pets da viagem** (§5.2): a Tata e a Bia moram no mesmo
  prédio; o Thor e a Mel vão na Kombi, o Bidu no Fusca. O *"A caminho"* da Kombi
  chama o Thor e a Mel — nunca o Bidu, nem pelo endereço.
- **Cada passo grava o horário real** (§3.7.7), com o log de quem tocou; a ordem é
  a do §5.1, e o toque repetido (dois aparelhos) vira mensagem, sem segundo evento.
- **A empresa A não vê viagem da B** (§16.1): lista, viagem e toque.
- **A tela** (pendência 6): lista das viagens do dia, *"Nenhuma viagem montada
  para hoje"*, *"Trocar viagem"*, *"este carro recebe um chamado"* e nada de
  *"você"*; o `OPERADOR` entra e não vê valor (§16.2).

O relógio fica no dia das viagens, 21/09/2026 (segunda).
"""

import dataclasses
import datetime

import pytest
from django.contrib.auth import get_user_model
from django.urls import reverse

from agendamentos.models import AgendamentoEvento, ParadaTaxiDog, Reserva, SentidoViagem, TipoEvento
from agendamentos.services.motorista_taxi_dog import (
    ToqueRecusado,
    marcar_a_caminho,
    marcar_cheguei,
    marcar_saida,
    viagem_na_tela,
    viagens_do_dia,
)
from agendamentos.services.taxi_dog import adicionar_pet, criar_viagem
from contas.models import PerfilCliente
from fornecedores.models import Fornecedor, Profissional, Veiculo
from notificacoes import services as motor
from notificacoes.models import MensagemEnviada, StatusEntrega, TipoMensagem
from nucleo.tempo import instante_local
from pets.models import Raca
from pets.services import criar_pet
from tests.apoio_agenda import corrida, criar_agendamento
from tests.apoio_celular import celular_unico

DIA = datetime.date(2026, 9, 21)
PREDIO = {"endereco_logradouro": "Av. Portugal", "endereco_numero": "1200"}


def as_(hora, minuto=0, dia=DIA):
    return instante_local(dia, datetime.time(hora, minuto))


def _snapshot(regiao, complemento):
    return {
        **PREDIO,
        "endereco_cep": "09000000",
        "endereco_complemento": complemento,
        "endereco_bairro_texto": "Centro",
        "endereco_regiao": regiao,
    }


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
    """Pet Shop A com taxi dog. A Tata (Thor e Mel, ap 82) e a Bia (Bidu, ap 41) no
    mesmo prédio. Ida da Kombi 13h–13h10 com Thor e Mel; ida do Fusca 13h–13h10 com
    o Bidu; volta da Kombi às 16h com o Thor. Relógio: 21/09, 12h50."""
    a = agenda
    f = a.fornecedor_a_fixo
    Fornecedor.objects.filter(pk=f.pk).update(taxi_dog_modo=Fornecedor.TaxiDogModo.INCLUSO, deslocamento_medio_minutos=20)
    f.refresh_from_db()
    relogio.momento = as_(12, 50)
    a.cliente.user.first_name = "Tata"
    a.cliente.user.save(update_fields=["first_name"])
    tata = Reserva.objects.create(
        fornecedor=f, cliente=a.cliente, taxi_dog=True, taxi_dog_valor_centavos=4321, **_snapshot(a.regiao, "ap 82")
    )
    bia = PerfilCliente.objects.create(
        user=get_user_model().objects.create_user(username="bia", first_name="Bia"), telefone=celular_unico()
    )
    reserva_bia = Reserva.objects.create(
        fornecedor=f, cliente=bia, taxi_dog=True, taxi_dog_valor_centavos=0, **_snapshot(a.regiao, "ap 41")
    )
    thor = criar_agendamento(a, as_(14), as_(15), reserva=tata, profissional=a.profissional_a)
    mel = criar_agendamento(a, as_(14), as_(15), reserva=tata, pet=_pet(a.cliente, "Mel"), profissional=a.profissional_a2)
    bidu = criar_agendamento(a, as_(15), as_(16), reserva=reserva_bia, pet=_pet(bia, "Bidu"), profissional=a.profissional_a)
    kombi = Veiculo.objects.create(fornecedor=f, apelido="Kombi", placa="AAA2A22", capacidade_pets=4)
    jorge = Profissional.objects.create(fornecedor=f, nome="Jorge", funcao=Profissional.Funcao.DIRIGE)
    denis = Profissional.objects.create(fornecedor=f, nome="Dênis", funcao=Profissional.Funcao.DIRIGE)

    def viagem(veiculo, motorista, sentido, inicio, fim):
        return criar_viagem(
            fornecedor=f, veiculo=veiculo, motorista=motorista, data=DIA, sentido=sentido, janela_inicio=inicio, janela_fim=fim
        )

    ida_kombi = viagem(kombi, jorge, SentidoViagem.IDA, as_(13), as_(13, 10))
    ida_fusca = viagem(a.veiculo_a, denis, SentidoViagem.IDA, as_(13), as_(13, 10))
    volta_kombi = viagem(kombi, jorge, SentidoViagem.VOLTA, as_(16), as_(16, 30))
    p_thor, p_mel = adicionar_pet(ida_kombi, thor), adicionar_pet(ida_kombi, mel)
    p_bidu = adicionar_pet(ida_fusca, bidu)
    p_volta = adicionar_pet(volta_kombi, thor)
    nina = criar_agendamento(a, as_(15), as_(16), reserva=reserva_bia, pet=_pet(bia, "Nina"), profissional=a.profissional_a2)
    campos = "a f relogio nina thor mel bidu ida_kombi ida_fusca volta_kombi p_thor p_mel p_bidu p_volta"
    return dataclasses.make_dataclass("C", campos.split())(
        a, f, relogio, nina, thor, mel, bidu, ida_kombi, ida_fusca, volta_kombi, p_thor, p_mel, p_bidu, p_volta
    )


def _operador(c):
    return c.a.membro_operador_a_fixo


def _chamadas():
    return sorted(
        MensagemEnviada.objects.filter(tipo=TipoMensagem.CHAMADA_TAXI).values_list("agendamento__pet__nome", "faixa", "template")
    )


# ─── O "desça" só para os pets da viagem (§5.2) ───


@pytest.mark.django_db
def test_a_caminho_chama_so_os_pets_da_viagem_nunca_o_predio(cena):
    c = cena
    marcar_a_caminho(_operador(c), c.p_thor.uuid)  # o Thor e a Mel são um grupo: um toque
    motor.varrer(as_(12, 51))

    assert _chamadas() == [("Mel", 1, "CHAMADA_TAXI_BUSCA"), ("Thor", 1, "CHAMADA_TAXI_BUSCA")]
    # O Bidu mora no mesmo prédio, mas está em outra viagem: não desce.
    assert not MensagemEnviada.objects.filter(agendamento=c.bidu).exists()
    chamada = MensagemEnviada.objects.get(agendamento=c.thor)
    assert (chamada.status_entrega, chamada.enviada_em) == (StatusEntrega.SIMULADA, as_(12, 51))


@pytest.mark.django_db
def test_chamada_nao_repete_e_a_volta_e_outra_faixa(cena):
    c = cena
    marcar_a_caminho(_operador(c), c.p_thor.uuid)
    motor.varrer(as_(12, 51))
    motor.varrer(as_(12, 52))
    assert MensagemEnviada.objects.filter(agendamento=c.thor).count() == 1

    c.relogio.momento = as_(16, 5)
    marcar_a_caminho(_operador(c), c.p_volta.uuid)
    motor.varrer(as_(16, 6))
    assert ("Thor", 2, "CHAMADA_TAXI_ENTREGA") in _chamadas()
    assert MensagemEnviada.objects.filter(agendamento=c.thor).count() == 2


@pytest.mark.django_db
def test_chamada_nao_espera_a_janela_de_silencio(cena):
    """Operacional (§15.3): o *"desça"* sai na hora, também cedo."""
    c = cena
    c.relogio.momento = as_(6, 30)
    marcar_a_caminho(_operador(c), c.p_bidu.uuid)
    motor.varrer(as_(6, 31))
    assert _chamadas() == [("Bidu", 1, "CHAMADA_TAXI_BUSCA")]


# ─── Cada passo grava o horário real (§3.7.7) ───


@pytest.mark.django_db
def test_cada_passo_grava_o_horario_real_e_quem_tocou(cena):
    c = cena
    op = _operador(c)
    antes = c.thor.status
    marcar_a_caminho(op, c.p_thor.uuid, momento=as_(12, 55))
    marcar_cheguei(op, c.p_thor.uuid, momento=as_(13, 4))
    marcar_saida(op, c.p_thor.uuid, momento=as_(13, 9))

    for parada in (c.p_thor, c.p_mel):
        parada.refresh_from_db()
        assert (parada.a_caminho_em, parada.chegada_real, parada.saida_real) == (as_(12, 55), as_(13, 4), as_(13, 9))
    passos = list(
        AgendamentoEvento.objects.filter(agendamento=c.thor, tipo=TipoEvento.PASSO_TAXI_DOG)
        .order_by("criado_em", "id")
        .values_list("dados__passo", "ator_user", "ator_tipo", "origem")
    )
    assert passos == [
        ("A_CAMINHO", op.user.pk, "FORNECEDOR", "FORNECEDOR"),
        ("CHEGOU", op.user.pk, "FORNECEDOR", "FORNECEDOR"),
        ("COM_O_PET", op.user.pk, "FORNECEDOR", "FORNECEDOR"),
    ]
    c.thor.refresh_from_db()
    assert c.thor.status == antes  # nenhum toque do motorista muda o status (§3.7.2)


@pytest.mark.django_db
def test_na_volta_a_saida_e_entregue(cena):
    c = cena
    c.relogio.momento = as_(16, 5)
    op = _operador(c)
    marcar_a_caminho(op, c.p_volta.uuid)
    marcar_cheguei(op, c.p_volta.uuid)
    marcar_saida(op, c.p_volta.uuid)
    assert AgendamentoEvento.objects.filter(agendamento=c.thor, dados__passo="ENTREGUE").count() == 1


@pytest.mark.django_db
def test_a_ordem_e_a_do_paragrafo_5_1(cena):
    c = cena
    op = _operador(c)
    with pytest.raises(ToqueRecusado, match="A caminho"):
        marcar_cheguei(op, c.p_bidu.uuid)
    with pytest.raises(ToqueRecusado, match="Cheguei"):
        marcar_saida(op, c.p_bidu.uuid)
    assert not AgendamentoEvento.objects.filter(tipo=TipoEvento.PASSO_TAXI_DOG).exists()


@pytest.mark.django_db
def test_toque_repetido_por_outro_aparelho_e_recusado_sem_segundo_evento(cena):
    c = cena
    op = _operador(c)
    marcar_a_caminho(op, c.p_bidu.uuid, momento=as_(12, 55))
    with pytest.raises(ToqueRecusado):
        marcar_a_caminho(c.a.membro_dono_a, c.p_bidu.uuid, momento=as_(12, 56))
    c.p_bidu.refresh_from_db()
    assert c.p_bidu.a_caminho_em == as_(12, 55)
    assert AgendamentoEvento.objects.filter(agendamento=c.bidu, tipo=TipoEvento.PASSO_TAXI_DOG).count() == 1


@pytest.mark.django_db
def test_viagem_de_outro_dia_nao_recebe_toque(cena):
    c = cena
    c.relogio.momento = as_(9, 0, dia=DIA + datetime.timedelta(days=1))
    with pytest.raises(ToqueRecusado, match="não é de hoje"):
        marcar_a_caminho(_operador(c), c.p_bidu.uuid)


@pytest.mark.django_db
def test_pet_cancelado_sai_da_rota_e_do_grupo(cena):
    c = cena
    type(c.mel).objects.filter(pk=c.mel.pk).update(status="CANCELADO")
    marcar_a_caminho(_operador(c), c.p_thor.uuid)
    c.p_mel.refresh_from_db()
    assert c.p_mel.a_caminho_em is None
    motor.varrer(as_(12, 51))
    assert _chamadas() == [("Thor", 1, "CHAMADA_TAXI_BUSCA")]


# ─── Isolamento (§16.1) ───


@pytest.mark.django_db
def test_empresa_b_nao_ve_nem_toca_viagem_da_a(cena, client):
    c = cena
    dono_b = c.a.membro_dono_b
    assert viagens_do_dia(dono_b) == []
    with pytest.raises(ParadaTaxiDog.DoesNotExist):
        marcar_a_caminho(dono_b, c.p_thor.uuid)

    client.force_login(dono_b.user)
    lista = client.get(reverse("motorista") + "?trocar=1").content.decode()
    assert "Kombi" not in lista and "Nenhuma viagem montada para hoje" in lista
    assert client.get(reverse("motorista_viagem", args=[c.ida_kombi.uuid])).status_code == 404
    assert client.post(reverse("motorista_a_caminho", args=[c.p_thor.uuid])).status_code == 404
    c.p_thor.refresh_from_db()
    assert c.p_thor.a_caminho_em is None


@pytest.mark.django_db
def test_carro_guardado_de_outra_empresa_nao_abre_nada(cena, client):
    c = cena
    client.force_login(c.a.membro_dono_b.user)
    resposta = client.get(reverse("motorista") + f"?carro={c.ida_kombi.veiculo.uuid}")
    assert resposta.status_code == 200 and "Kombi" not in resposta.content.decode()


# ─── A tela (pendência 6) ───


@pytest.mark.django_db
def test_lista_das_viagens_do_dia_sem_personalizar_e_sem_valor(cena, client):
    c = cena
    client.force_login(_operador(c).user)
    pagina = client.get(reverse("motorista") + "?trocar=1").content.decode()
    assert "Qual viagem este aparelho vai fazer?" in pagina
    assert "Ida · 13h às 13h10" in pagina and "Volta · saída 16h" in pagina
    assert "Kombi · AAA2A22 · Jorge · 1 parada" in pagina  # Thor e Mel: um grupo
    assert "Fusca A · AAA1A11 · Dênis · 1 parada" in pagina
    assert "Você" not in pagina and "você" not in pagina and "operador_a_fixo" not in pagina.replace("Sair", "")
    assert "43,21" not in pagina and "4321" not in pagina


@pytest.mark.django_db
def test_agora_e_feita_na_lista(cena):
    c = cena
    op = _operador(c)
    c.relogio.momento = as_(13, 1)
    for toque in (marcar_a_caminho, marcar_cheguei, marcar_saida):
        toque(op, c.p_bidu.uuid)
    situacao = {(v.veiculo, v.sentido): (v.agora, v.feita) for v in viagens_do_dia(op)}
    assert situacao[("Fusca A", "IDA")] == (False, True)
    assert situacao[("Kombi", "IDA")] == (True, False)
    assert situacao[("Kombi", "VOLTA")] == (False, False)  # a volta do mesmo carro espera a ida


@pytest.mark.django_db
def test_carro_guardado_abre_a_proxima_viagem_dele(cena, client):
    c = cena
    client.force_login(_operador(c).user)
    url = reverse("motorista") + f"?carro={c.ida_kombi.veiculo.uuid}"
    assert client.get(url).url == reverse("motorista_viagem", args=[c.ida_kombi.uuid])
    c.relogio.momento = as_(13, 5)
    for toque in (marcar_a_caminho, marcar_cheguei, marcar_saida):
        toque(_operador(c), c.p_thor.uuid)
    assert client.get(url).url == reverse("motorista_viagem", args=[c.volta_kombi.uuid])
    assert client.get(reverse("motorista") + "?carro=nao-e-uuid").status_code == 200


@pytest.mark.django_db
def test_sem_viagem_hoje_diz_por_que_e_tem_atualizar(agenda, relogio, client):
    relogio.momento = as_(9)
    client.force_login(agenda.membro_operador_a_fixo.user)
    pagina = client.get(reverse("motorista")).content.decode()
    assert "Nenhuma viagem montada para hoje" in pagina
    assert "As viagens aparecem aqui quando o pet shop montar no painel." in pagina
    assert "Atualizar" in pagina


@pytest.mark.django_db
def test_viagem_em_curso_pelos_toques_da_tela(cena, client):
    c = cena
    client.force_login(_operador(c).user)
    url = reverse("motorista_viagem", args=[c.ida_kombi.uuid])
    pagina = client.get(url).content.decode()
    assert "Trocar viagem" in pagina and "2 pets · 1 parada" in pagina
    assert "Av. Portugal, 1200 · ap 82" in pagina and "Thor e Mel" in pagina
    assert "A caminho</button>" in pagina

    assert client.post(reverse("motorista_a_caminho", args=[c.p_thor.uuid])).url == url
    pagina = client.get(url).content.decode()
    assert "o tutor foi avisado para descer com Thor e Mel" in pagina and "Cheguei</button>" in pagina

    client.post(reverse("motorista_cheguei", args=[c.p_thor.uuid]))
    c.relogio.momento = as_(12, 59)
    pagina = client.get(url).content.decode()
    assert "Esperando há 9 min" in pagina and "A tolerância é de 15 min." in pagina
    assert "este carro recebe um chamado" in pagina and "Ligar para o tutor" in pagina
    assert "Com o pet</button>" in pagina

    client.post(reverse("motorista_saida", args=[c.p_thor.uuid]))
    pagina = client.get(url).content.decode()
    assert "Parada 1 · feita" in pagina and "<form method=\"post\" class=\"mt-3 flex gap-2\" data-toque>" not in pagina
    assert "43,21" not in pagina and "4321" not in pagina


@pytest.mark.django_db
def test_toque_repetido_pela_tela_vira_mensagem_e_nao_500(cena, client):
    c = cena
    client.force_login(_operador(c).user)
    url = reverse("motorista_a_caminho", args=[c.p_bidu.uuid])
    assert client.post(url).status_code == 302
    resposta = client.post(url, follow=True)
    assert resposta.status_code == 200 and "Esta parada já andou" in resposta.content.decode()


@pytest.mark.django_db
def test_volta_mostra_entregue(cena, client):
    c = cena
    c.relogio.momento = as_(16, 5)
    op = _operador(c)
    marcar_a_caminho(op, c.p_volta.uuid)
    marcar_cheguei(op, c.p_volta.uuid)
    client.force_login(op.user)
    pagina = client.get(reverse("motorista_viagem", args=[c.volta_kombi.uuid])).content.decode()
    assert "Volta · saída 16h" in pagina and "Entregue</button>" in pagina


@pytest.mark.django_db
def test_tutor_e_visitante_nao_abrem_a_tela(cena, client):
    c = cena
    assert client.get(reverse("motorista")).status_code == 302  # login
    client.force_login(c.a.cliente.user)
    assert client.get(reverse("motorista")).status_code == 403
    assert client.post(reverse("motorista_a_caminho", args=[c.p_thor.uuid])).status_code == 403


# ─── O grupo é a reserva, dentro da viagem (revisores de testes e de notificações) ───


@pytest.mark.django_db
def test_dois_tutores_na_mesma_viagem_e_a_mesma_reserva_separada_sao_paradas_diferentes(cena):
    """Kombi: Thor e Mel (Tata), depois a Nina (Bia), do mesmo prédio. O toque no grupo
    da Tata não chama a Nina. Com a Nina entre o Thor e a Mel, são três paradas."""
    c = cena
    op = _operador(c)
    p_nina = adicionar_pet(c.ida_kombi, c.nina)
    tela = [(p.numero, p.nomes) for p in viagem_na_tela(op, c.ida_kombi.uuid).paradas]
    assert tela == [(1, "Thor e Mel"), (2, "Nina")]
    marcar_a_caminho(op, c.p_thor.uuid)
    p_nina.refresh_from_db()
    assert p_nina.a_caminho_em is None
    motor.varrer(as_(12, 51))
    assert [n for n, _, _ in _chamadas()] == ["Mel", "Thor"]

    ParadaTaxiDog.objects.filter(pk=c.p_mel.pk).update(ordem=9)  # a Mel vai para o fim
    assert [p.nomes for p in viagem_na_tela(op, c.ida_kombi.uuid).paradas] == ["Thor", "Nina", "Mel"]


@pytest.mark.django_db
def test_pet_acrescentado_ao_grupo_depois_do_toque_e_alcancado_pelo_mesmo_botao(cena):
    c = cena
    op = _operador(c)
    ParadaTaxiDog.objects.filter(pk=c.p_mel.pk).delete()
    marcar_a_caminho(op, c.p_thor.uuid, momento=as_(12, 52))
    p_mel = adicionar_pet(c.ida_kombi, c.mel)  # o dono acrescenta a Mel depois

    [grupo] = viagem_na_tela(op, c.ida_kombi.uuid).paradas
    assert grupo.estado == "PENDENTE"  # o botão "A caminho" continua lá, para a Mel
    with pytest.raises(ToqueRecusado, match="A caminho"):
        marcar_cheguei(op, c.p_thor.uuid)
    marcar_a_caminho(op, c.p_thor.uuid, momento=as_(12, 54))
    c.p_thor.refresh_from_db()
    p_mel.refresh_from_db()
    assert (c.p_thor.a_caminho_em, p_mel.a_caminho_em) == (as_(12, 52), as_(12, 54))
    motor.varrer(as_(12, 55))
    assert _chamadas() == [("Mel", 1, "CHAMADA_TAXI_BUSCA"), ("Thor", 1, "CHAMADA_TAXI_BUSCA")]


@pytest.mark.django_db
def test_pet_cancelado_entre_o_toque_e_a_varredura_nao_e_chamado(cena):
    """§15.1 — o estado atual decide (revisor de notificações)."""
    c = cena
    marcar_a_caminho(_operador(c), c.p_thor.uuid)
    type(c.mel).objects.filter(pk=c.mel.pk).update(status="CANCELADO")
    motor.varrer(as_(12, 51))
    assert _chamadas() == [("Thor", 1, "CHAMADA_TAXI_BUSCA")]


@pytest.mark.django_db
def test_operador_preso_a_uma_unidade_nao_ve_viagem_de_outra_unidade_da_empresa(cena, client):
    """§16.1, segundo nível: o `OPERADOR` da A Fixo não vê a viagem da A Fixo 2."""
    c = cena
    outra = Fornecedor.objects.create(
        status=Fornecedor.Status.APROVADO,
        empresa=c.a.empresa_a,
        nome="A Fixo 2",
        tipo=Fornecedor.Tipo.FIXO,
        endereco_cep="09000000",
        endereco_logradouro="Rua Teste",
        endereco_numero="2",
    )
    carro = Veiculo.objects.create(fornecedor=outra, apelido="Van Branca", placa="CCC3C33", capacidade_pets=3)
    quem = Profissional.objects.create(fornecedor=outra, nome="Caio", funcao=Profissional.Funcao.DIRIGE)
    longe = criar_viagem(
        fornecedor=outra, veiculo=carro, motorista=quem, data=DIA, sentido=SentidoViagem.IDA,
        janela_inicio=as_(13), janela_fim=as_(13, 10),
    )
    assert "Van Branca" not in [v.veiculo for v in viagens_do_dia(_operador(c))]
    assert "Van Branca" in [v.veiculo for v in viagens_do_dia(c.a.membro_dono_a)]
    client.force_login(_operador(c).user)
    assert client.get(reverse("motorista_viagem", args=[longe.uuid])).status_code == 404


@pytest.mark.django_db(transaction=True, serialized_rollback=True)
def test_dois_aparelhos_ao_mesmo_tempo_so_um_toque_passa(cena):
    """t1 toca "A caminho" e segura a trava da viagem; t2 toca o mesmo e espera o FOR
    UPDATE; quando acorda, relê a parada e recusa — um evento só (§10.6)."""
    c = cena
    de_t1, de_t2 = corrida(
        lambda: marcar_a_caminho(_operador(c), c.p_bidu.uuid),
        lambda: marcar_a_caminho(c.a.membro_dono_a, c.p_bidu.uuid),
    )
    assert isinstance(de_t1, list), de_t1
    assert isinstance(de_t2, ToqueRecusado), de_t2
    assert AgendamentoEvento.objects.filter(agendamento=c.bidu, tipo=TipoEvento.PASSO_TAXI_DOG).count() == 1


# ─── "Vai atrasar no trajeto?" — só registra e mostra ao pet shop (12/12/2026) ───


@pytest.mark.django_db
def test_atraso_no_trajeto_registra_mostra_ao_dono_e_nao_avisa_o_tutor(cena, client):
    from agendamentos.services.montagem_taxi_dog import montagem_do_dia
    from agendamentos.services.motorista_taxi_dog import avisar_atraso

    c = cena
    op = _operador(c)
    marcar_a_caminho(op, c.p_thor.uuid, momento=as_(12, 50))
    marcar_cheguei(op, c.p_thor.uuid, momento=as_(12, 58))  # o grupo da Tata já foi alcançado
    p_nina = adicionar_pet(c.ida_kombi, c.nina)
    avisar_atraso(op, c.ida_kombi.uuid, 15, momento=as_(13, 0))
    avisar_atraso(op, c.ida_kombi.uuid, 30, momento=as_(13, 5))

    atrasos = AgendamentoEvento.objects.filter(dados__passo="ATRASO")
    assert sorted(atrasos.values_list("agendamento__pet__nome", "dados__minutos")) == [("Nina", 15), ("Nina", 30)]
    motor.varrer(as_(13, 6))
    assert not MensagemEnviada.objects.filter(agendamento=c.nina).exists()  # nada ao tutor
    p_nina.refresh_from_db()
    assert p_nina.janela_inicio == c.ida_kombi.janela_inicio  # nada muda na janela

    [kombi] = [v for v in montagem_do_dia(c.a.membro_dono_a, c.f, DIA).viagens if v.uuid == str(c.ida_kombi.uuid)]
    assert (kombi.atraso_minutos, kombi.atraso_em) == (45, as_(13, 5))
    client.force_login(c.a.membro_dono_a.user)
    pagina = client.get(reverse("taxi_dog") + f"?unidade={c.f.uuid}&dia={DIA.isoformat()}").content.decode()
    assert "O motorista avisou atraso de +45 min no trajeto (às 13h05)" in pagina


@pytest.mark.django_db
def test_atraso_recusa_valor_fora_dos_botoes_viagem_alcancada_e_outra_empresa(cena, client):
    from agendamentos.services.motorista_taxi_dog import avisar_atraso

    c = cena
    op = _operador(c)
    with pytest.raises(ToqueRecusado, match="Escolha"):
        avisar_atraso(op, c.ida_fusca.uuid, 20)
    marcar_a_caminho(op, c.p_bidu.uuid)
    marcar_cheguei(op, c.p_bidu.uuid)
    with pytest.raises(ToqueRecusado, match="já chegou"):
        avisar_atraso(op, c.ida_fusca.uuid, 15)
    client.force_login(c.a.membro_dono_b.user)
    url = reverse("motorista_atrasar", args=[c.ida_kombi.uuid])
    assert client.post(url, {"minutos": "15"}).status_code == 404
    assert not AgendamentoEvento.objects.filter(dados__passo="ATRASO").exists()


@pytest.mark.django_db
def test_atraso_pela_tela(cena, client):
    c = cena
    client.force_login(_operador(c).user)
    viagem = reverse("motorista_viagem", args=[c.ida_kombi.uuid])
    assert "Vai atrasar no trajeto?" in client.get(viagem).content.decode()
    resposta = client.post(reverse("motorista_atrasar", args=[c.ida_kombi.uuid]), {"minutos": "30"}, follow=True)
    assert "Atraso de +30 min registrado. O pet shop vê no painel." in resposta.content.decode()
    resposta = client.post(reverse("motorista_atrasar", args=[c.ida_kombi.uuid]), {"minutos": "x"}, follow=True)
    assert "Escolha +15, +30 ou +45 min." in resposta.content.decode()
