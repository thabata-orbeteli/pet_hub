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
from django.core.exceptions import ValidationError
from django.urls import reverse

from agendamentos.models import (
    AgendamentoEvento,
    AtorTipo,
    DiaSemana,
    Origem,
    ParadaTaxiDog,
    Reserva,
    SentidoViagem,
    TipoEvento,
)
from agendamentos.services.busca_nao_realizada import BuscaRecusada
from agendamentos.services.disponibilidade import criar_regra_disponibilidade
from agendamentos.services.motorista_taxi_dog import (
    ToqueRecusado,
    avisos_ninguem_em_casa,
    marcar_a_caminho,
    marcar_cheguei,
    marcar_ninguem_em_casa,
    marcar_saida,
    proxima_viagem_do_carro,
    viagem_na_tela,
    viagens_do_dia,
)
from agendamentos.services.montagem_taxi_dog import montagem_do_dia
from agendamentos.services.remarcacao import MovimentoFixo, remarcar
from agendamentos.services.taxi_dog import (
    adicionar_pet,
    criar_viagem,
    lugares_livres,
    pets_na_viagem,
    tirar_das_viagens,
)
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
    jorge = Profissional.objects.create(fornecedor=f, nome="Jorge", dirige=True)
    denis = Profissional.objects.create(fornecedor=f, nome="Dênis", dirige=True)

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
    quem = Profissional.objects.create(fornecedor=outra, nome="Caio", dirige=True)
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


# ─── "Ninguém em casa" na entrega (X7, T-096) ───


def _volta_com_thor_e_bidu(c):
    """A volta da Kombi: Thor (parada 1) e Bidu (parada 2). Às 16h05 o carro sai, às
    16h10 chega na casa da Tata — ninguém. Devolve as paradas, na ordem."""
    p_bidu_volta = adicionar_pet(c.volta_kombi, c.bidu)
    op = _operador(c)
    c.relogio.momento = as_(16, 5)
    marcar_a_caminho(op, c.p_volta.uuid)
    c.relogio.momento = as_(16, 10)
    marcar_cheguei(op, c.p_volta.uuid)
    return op, p_bidu_volta


def _montagem_html(c, client):
    client.force_login(c.a.membro_dono_a.user)
    return client.get(reverse("taxi_dog") + f"?unidade={c.f.uuid}&dia={DIA}").content.decode()


def _volta_na_montagem(c):
    [volta] = [v for v in montagem_do_dia(c.a.membro_dono_a, c.f, DIA).viagens if v.uuid == str(c.volta_kombi.uuid)]
    return volta


def _paradas_do_thor(c):
    return list(ParadaTaxiDog.objects.filter(viagem=c.volta_kombi, agendamento=c.thor).order_by("ordem"))


@pytest.mark.django_db
def test_ninguem_em_casa_so_depois_da_tolerancia_e_nunca_grava_a_saida(cena):
    c = cena
    op, _ = _volta_com_thor_e_bidu(c)
    c.relogio.momento = as_(16, 24)  # 14 min de 15
    with pytest.raises(ToqueRecusado, match="16h25"):
        marcar_ninguem_em_casa(op, c.p_volta.uuid)
    assert len(_paradas_do_thor(c)) == 1

    c.relogio.momento = as_(16, 25)
    marcar_ninguem_em_casa(op, c.p_volta.uuid)

    primeira, nova = _paradas_do_thor(c)
    assert primeira.pk == c.p_volta.pk and primeira.ninguem_em_casa_em == as_(16, 25)
    # G147 (h): a exclusão de conta lê a saida_real da volta como "Entregue".
    assert primeira.saida_real is None and nova.saida_real is None
    # A nova tentativa vai para o FIM da rota, depois do Bidu, com a janela da viagem.
    assert nova.ordem > max(p.ordem for p in ParadaTaxiDog.objects.filter(viagem=c.volta_kombi).exclude(pk=nova.pk))
    assert (nova.janela_inicio, nova.janela_fim) == (c.volta_kombi.janela_inicio, c.volta_kombi.janela_fim)
    [evento] = AgendamentoEvento.objects.filter(agendamento=c.thor, dados__passo="NINGUEM_EM_CASA")
    assert evento.dados["nova_tentativa"] == str(nova.uuid) and evento.ator_user == op.user


@pytest.mark.django_db
def test_o_banco_recusa_ninguem_em_casa_junto_com_a_entrega_ou_antes_da_chegada(cena):
    from django.db import IntegrityError, transaction

    c = cena
    _volta_com_thor_e_bidu(c)
    with pytest.raises(IntegrityError), transaction.atomic():
        ParadaTaxiDog.objects.filter(pk=c.p_volta.pk).update(saida_real=as_(16, 30), ninguem_em_casa_em=as_(16, 30))
    with pytest.raises(IntegrityError), transaction.atomic():
        ParadaTaxiDog.objects.filter(pk=c.p_bidu.pk).update(ninguem_em_casa_em=as_(16, 30))  # sem chegada
    # Controle: depois da chegada, sem saída, passa.
    ParadaTaxiDog.objects.filter(pk=c.p_volta.pk).update(ninguem_em_casa_em=as_(16, 30))


@pytest.mark.django_db
def test_ninguem_em_casa_nao_vale_na_ida_nem_antes_do_cheguei(cena):
    c = cena
    op = _operador(c)
    marcar_a_caminho(op, c.p_bidu.uuid)
    marcar_cheguei(op, c.p_bidu.uuid)
    c.relogio.momento = as_(13, 30)
    with pytest.raises(ToqueRecusado, match="busca não realizada"):
        marcar_ninguem_em_casa(op, c.p_bidu.uuid)
    c.relogio.momento = as_(16, 5)
    marcar_a_caminho(op, c.p_volta.uuid)
    c.relogio.momento = as_(16, 40)
    with pytest.raises(ToqueRecusado, match="Cheguei"):
        marcar_ninguem_em_casa(op, c.p_volta.uuid)
    assert not AgendamentoEvento.objects.filter(dados__passo="NINGUEM_EM_CASA").exists()


@pytest.mark.django_db
def test_entregue_da_aba_velha_depois_de_ninguem_em_casa_vira_mensagem(cena, client):
    c = cena
    op, _ = _volta_com_thor_e_bidu(c)
    c.relogio.momento = as_(16, 25)
    marcar_ninguem_em_casa(op, c.p_volta.uuid)
    with pytest.raises(ToqueRecusado, match="Ninguém em casa"):
        marcar_saida(op, c.p_volta.uuid)
    client.force_login(op.user)
    resposta = client.post(reverse("motorista_saida", args=[c.p_volta.uuid]), follow=True)
    assert resposta.status_code == 200 and "Ninguém em casa" in resposta.content.decode()
    resposta = client.post(reverse("motorista_ninguem_em_casa", args=[c.p_volta.uuid]), follow=True)
    assert resposta.status_code == 200 and "Esta parada já andou" in resposta.content.decode()
    c.p_volta.refresh_from_db()
    assert c.p_volta.saida_real is None
    assert len(_paradas_do_thor(c)) == 2


@pytest.mark.django_db
def test_a_nova_tentativa_chama_o_tutor_de_novo_e_entrega(cena):
    c = cena
    op, _ = _volta_com_thor_e_bidu(c)
    c.relogio.momento = as_(16, 25)
    marcar_ninguem_em_casa(op, c.p_volta.uuid)
    _, nova = _paradas_do_thor(c)
    marcar_a_caminho(op, nova.uuid, momento=as_(16, 40))
    motor.varrer(as_(16, 41))
    # A volta (vez 1 deste pet nesta cena) e a nova tentativa (vez 2): uma não apaga a outra.
    assert [ch for ch in _chamadas() if ch[0] == "Thor"] == [
        ("Thor", 1, "CHAMADA_TAXI_ENTREGA"),
        ("Thor", 2, "CHAMADA_TAXI_ENTREGA"),
    ]
    marcar_cheguei(op, nova.uuid, momento=as_(16, 45))
    marcar_saida(op, nova.uuid, momento=as_(16, 46))
    nova.refresh_from_db()
    assert nova.saida_real == as_(16, 46)
    assert AgendamentoEvento.objects.filter(agendamento=c.thor, dados__passo="ENTREGUE").count() == 1


@pytest.mark.django_db
def test_na_nova_tentativa_sem_ninguem_o_pet_volta_para_a_loja(cena, client):
    c = cena
    op, _ = _volta_com_thor_e_bidu(c)
    c.relogio.momento = as_(16, 25)
    marcar_ninguem_em_casa(op, c.p_volta.uuid)
    _, nova = _paradas_do_thor(c)
    marcar_a_caminho(op, nova.uuid, momento=as_(16, 40))
    marcar_cheguei(op, nova.uuid, momento=as_(16, 45))
    marcar_ninguem_em_casa(op, nova.uuid, momento=as_(17, 0))
    assert len(_paradas_do_thor(c)) == 2  # uma nova tentativa só
    ultimo = AgendamentoEvento.objects.filter(agendamento=c.thor, dados__passo="NINGUEM_EM_CASA").order_by("-id").first()
    assert ultimo.dados["nova_tentativa"] is None

    c.relogio.momento = as_(17, 1)
    [aviso] = avisos_ninguem_em_casa(c.a.membro_dono_a, c.f, DIA)
    assert (aviso.desfecho, aviso.pets) == ("VOLTA_PARA_A_LOJA", "Thor")
    assert ultimo.dados["sem_nova_tentativa"] == "SEGUNDA_TENTATIVA"
    html = _montagem_html(c, client)
    assert 'data-aviso-ninguem="VOLTA_PARA_A_LOJA"' in html and "volta para a loja" in html
    # O Thor não some da montagem: a última parada dele na volta continua na lista.
    assert [p.pet for p in _volta_na_montagem(c).pets] == ["Bidu", "Thor"]
    viagem = viagem_na_tela(op, c.volta_kombi.uuid)
    assert [d.desfecho for d in viagem.paradas[-1].desfechos] == ["VOLTA_PARA_A_LOJA"] and viagem.pets == 2


@pytest.mark.django_db
def test_aviso_ao_pet_shop_fica_ate_a_nova_tentativa_andar(cena, client):
    c = cena
    op, _ = _volta_com_thor_e_bidu(c)
    dono = c.a.membro_dono_a
    assert avisos_ninguem_em_casa(dono, c.f, DIA) == []
    c.relogio.momento = as_(16, 25)
    marcar_ninguem_em_casa(op, c.p_volta.uuid)

    [aviso] = avisos_ninguem_em_casa(dono, c.f, DIA)
    assert (aviso.pets, aviso.tutor, aviso.desfecho) == ("Thor", "Tata", "TENTA_DE_NOVO")
    client.force_login(dono.user)
    html = client.get(reverse("taxi_dog") + f"?unidade={c.f.uuid}&dia={DIA}").content.decode()
    assert 'data-aviso-ninguem="TENTA_DE_NOVO"' in html and "Ninguém em casa para receber Thor" in html
    assert "Ligar para Tata" in html
    # Na montagem, o Thor aparece uma vez na volta: a nova tentativa (a parada sem
    # ninguém acabou, e o aviso acima conta o que houve).
    assert [p.pet for p in _volta_na_montagem(c).pets] == ["Bidu", "Thor"]

    # A empresa B não vê o aviso da A (§16.1); outro dia, nada.
    assert avisos_ninguem_em_casa(c.a.membro_dono_b, c.f, DIA) == []
    assert avisos_ninguem_em_casa(dono, c.f, DIA + datetime.timedelta(days=1)) == []

    _, nova = _paradas_do_thor(c)
    marcar_a_caminho(op, nova.uuid, momento=as_(16, 40))
    marcar_cheguei(op, nova.uuid, momento=as_(16, 45))
    marcar_saida(op, nova.uuid, momento=as_(16, 46))
    assert avisos_ninguem_em_casa(dono, c.f, DIA) == []


@pytest.mark.django_db
def test_a_tela_da_volta_com_ninguem_em_casa(cena, client):
    c = cena
    op, p_bidu_volta = _volta_com_thor_e_bidu(c)
    client.force_login(op.user)
    url = reverse("motorista_viagem", args=[c.volta_kombi.uuid])

    c.relogio.momento = as_(16, 20)
    html = client.get(url).content.decode()
    assert "data-ninguem-bloqueado" in html and "Disponível às 16h25" in html and "data-cadeado" in html
    assert "data-ninguem>" not in html

    c.relogio.momento = as_(16, 25)
    html = client.get(url).content.decode()
    assert "data-ninguem>" in html and "data-ninguem-bloqueado" not in html
    assert client.post(reverse("motorista_ninguem_em_casa", args=[c.p_volta.uuid])).status_code == 302

    viagem = viagem_na_tela(op, c.volta_kombi.uuid)
    assert [(p.numero, p.nomes, p.estado, p.nova_tentativa) for p in viagem.paradas] == [
        (1, "Thor", "NINGUEM_EM_CASA", False),
        (2, "Bidu", "PENDENTE", False),
        (3, "Thor", "PENDENTE", True),
    ]
    html = client.get(url).content.decode()
    assert "Ninguém em casa · tentar de novo no fim" in html and "Thor · nova tentativa" in html
    assert viagem.pets == 2 and "2 pets · 3 paradas" in html
    # O motorista segue: a viagem não está feita, e o Bidu anda com o "A caminho".
    assert not next(v for v in viagens_do_dia(op) if v.uuid == str(c.volta_kombi.uuid)).feita
    marcar_a_caminho(op, p_bidu_volta.uuid)


@pytest.mark.django_db
def test_nova_tentativa_ultima_da_rota_e_outra_parada(cena):
    """Sem o Bidu, a parada do Thor é a última: a nova tentativa fica logo depois,
    da mesma reserva — e ainda assim é outra parada, com o seu "A caminho"."""
    c = cena
    op = _operador(c)
    c.relogio.momento = as_(16, 5)
    marcar_a_caminho(op, c.p_volta.uuid)
    marcar_cheguei(op, c.p_volta.uuid)
    c.relogio.momento = as_(16, 20)
    marcar_ninguem_em_casa(op, c.p_volta.uuid)
    viagem = viagem_na_tela(op, c.volta_kombi.uuid)
    assert [(p.estado, p.nova_tentativa) for p in viagem.paradas] == [("NINGUEM_EM_CASA", False), ("PENDENTE", True)]
    _, nova = _paradas_do_thor(c)
    marcar_a_caminho(op, nova.uuid)
    c.p_volta.refresh_from_db()
    assert c.p_volta.saida_real is None


@pytest.mark.django_db
def test_viagem_feita_quando_a_nova_tentativa_entrega(cena):
    c = cena
    op = _operador(c)
    c.relogio.momento = as_(16, 5)
    marcar_a_caminho(op, c.p_volta.uuid)
    marcar_cheguei(op, c.p_volta.uuid)
    c.relogio.momento = as_(16, 20)
    marcar_ninguem_em_casa(op, c.p_volta.uuid)
    _, nova = _paradas_do_thor(c)
    for toque in (marcar_a_caminho, marcar_cheguei, marcar_saida):
        toque(op, nova.uuid)
    assert next(v for v in viagens_do_dia(op) if v.uuid == str(c.volta_kombi.uuid)).feita


@pytest.mark.django_db
def test_empresa_b_nao_marca_ninguem_em_casa_da_a(cena, client):
    c = cena
    _volta_com_thor_e_bidu(c)
    c.relogio.momento = as_(16, 30)
    with pytest.raises(ParadaTaxiDog.DoesNotExist):
        marcar_ninguem_em_casa(c.a.membro_dono_b, c.p_volta.uuid)
    client.force_login(c.a.membro_dono_b.user)
    assert client.post(reverse("motorista_ninguem_em_casa", args=[c.p_volta.uuid])).status_code == 404
    assert len(_paradas_do_thor(c)) == 1


@pytest.mark.django_db(transaction=True, serialized_rollback=True)
def test_dois_aparelhos_ninguem_em_casa_ao_mesmo_tempo_uma_nova_tentativa_so(cena):
    c = cena
    _volta_com_thor_e_bidu(c)
    c.relogio.momento = as_(16, 30)
    de_t1, de_t2 = corrida(
        lambda: marcar_ninguem_em_casa(_operador(c), c.p_volta.uuid),
        lambda: marcar_ninguem_em_casa(c.a.membro_dono_a, c.p_volta.uuid),
    )
    assert isinstance(de_t1, list), de_t1
    assert isinstance(de_t2, ToqueRecusado), de_t2
    assert len(_paradas_do_thor(c)) == 2
    assert AgendamentoEvento.objects.filter(agendamento=c.thor, dados__passo="NINGUEM_EM_CASA").count() == 1


@pytest.mark.django_db
def test_entregue_primeiro_e_ninguem_em_casa_da_aba_velha_depois_vira_mensagem(cena, client):
    c = cena
    op, _ = _volta_com_thor_e_bidu(c)
    c.relogio.momento = as_(16, 25)
    marcar_saida(op, c.p_volta.uuid)
    with pytest.raises(ToqueRecusado, match="já andou"):
        marcar_ninguem_em_casa(op, c.p_volta.uuid)
    client.force_login(op.user)
    resposta = client.post(reverse("motorista_ninguem_em_casa", args=[c.p_volta.uuid]), follow=True)
    assert resposta.status_code == 200 and "Esta parada já andou" in resposta.content.decode()
    c.p_volta.refresh_from_db()
    assert c.p_volta.ninguem_em_casa_em is None and len(_paradas_do_thor(c)) == 1


@pytest.mark.django_db
def test_viagem_de_outro_dia_nao_recebe_ninguem_em_casa(cena):
    c = cena
    op, _ = _volta_com_thor_e_bidu(c)
    c.relogio.momento = as_(9, 0, dia=DIA + datetime.timedelta(days=1))
    with pytest.raises(ToqueRecusado, match="não é de hoje"):
        marcar_ninguem_em_casa(op, c.p_volta.uuid)


@pytest.mark.django_db
def test_a_tolerancia_vem_do_parametro(cena, monkeypatch):
    from nucleo import parametros

    c = cena
    op, _ = _volta_com_thor_e_bidu(c)
    monkeypatch.setitem(
        parametros.REGISTRO, "TOLERANCIA_ESPERA_MINUTOS", parametros.Parametro(20, "teste", "a tolerância mudou")
    )
    c.relogio.momento = as_(16, 29)
    with pytest.raises(ToqueRecusado, match="16h30"):
        marcar_ninguem_em_casa(op, c.p_volta.uuid)
    c.relogio.momento = as_(16, 30)
    marcar_ninguem_em_casa(op, c.p_volta.uuid)


@pytest.mark.django_db
def test_ida_volta_e_nova_tentativa_sao_tres_chamadas(cena):
    """A vez é a contagem dos "A caminho" do pet: a ida (1), a volta (2) e a nova
    tentativa (3) — três linhas, nenhuma engolida pela trava da faixa."""
    c = cena
    op = _operador(c)
    marcar_a_caminho(op, c.p_thor.uuid, momento=as_(12, 55))
    _volta_com_thor_e_bidu(c)
    c.relogio.momento = as_(16, 25)
    marcar_ninguem_em_casa(op, c.p_volta.uuid)
    _, nova = _paradas_do_thor(c)
    marcar_a_caminho(op, nova.uuid, momento=as_(16, 40))
    motor.varrer(as_(16, 41))
    assert [ch for ch in _chamadas() if ch[0] == "Thor"] == [
        ("Thor", 1, "CHAMADA_TAXI_BUSCA"),
        ("Thor", 2, "CHAMADA_TAXI_ENTREGA"),
        ("Thor", 3, "CHAMADA_TAXI_ENTREGA"),
    ]


@pytest.mark.django_db
def test_grupo_de_dois_pets_volta_junto_para_o_fim_da_rota(cena):
    c = cena
    p_mel_volta = adicionar_pet(c.volta_kombi, c.mel)  # Thor e Mel: o mesmo grupo
    p_bidu_volta = adicionar_pet(c.volta_kombi, c.bidu)
    op = _operador(c)
    c.relogio.momento = as_(16, 5)
    marcar_a_caminho(op, c.p_volta.uuid)
    marcar_cheguei(op, c.p_volta.uuid)
    c.relogio.momento = as_(16, 20)
    marcar_ninguem_em_casa(op, c.p_volta.uuid)

    p_mel_volta.refresh_from_db()
    assert p_mel_volta.ninguem_em_casa_em == as_(16, 20) and p_mel_volta.saida_real is None
    assert AgendamentoEvento.objects.filter(dados__passo="NINGUEM_EM_CASA").count() == 2
    viagem = viagem_na_tela(op, c.volta_kombi.uuid)
    assert [(p.nomes, p.estado, p.nova_tentativa) for p in viagem.paradas] == [
        ("Thor e Mel", "NINGUEM_EM_CASA", False),
        ("Bidu", "PENDENTE", False),
        ("Thor e Mel", "PENDENTE", True),
    ]
    assert viagem.pets == 3
    nova = viagem.paradas[-1]
    assert ParadaTaxiDog.objects.get(uuid=nova.uuid).ordem > p_bidu_volta.ordem
    [aviso] = avisos_ninguem_em_casa(c.a.membro_dono_a, c.f, DIA)
    assert (aviso.pets, aviso.plural) == ("Thor e Mel", True)


@pytest.mark.django_db
def test_pet_cancelado_no_meio_nao_ganha_nova_tentativa_e_o_evento_diz_por_que(cena):
    c = cena
    p_mel_volta = adicionar_pet(c.volta_kombi, c.mel)
    op = _operador(c)
    c.relogio.momento = as_(16, 5)
    marcar_a_caminho(op, c.p_volta.uuid)
    marcar_cheguei(op, c.p_volta.uuid)
    c.relogio.momento = as_(16, 20)
    # A Mel sai da agenda entre a leitura da tela e o toque: simula o commit no meio
    # (a releitura sob a trava é que decide, não o retrato das paradas).
    from unittest import mock

    from agendamentos.services import motorista_taxi_dog as srv

    real = srv._grupos

    def grupos_e_cancela(paradas):
        type(c.mel).objects.filter(pk=c.mel.pk).update(status="CANCELADO")
        return real(paradas)

    with mock.patch.object(srv, "_grupos", grupos_e_cancela):
        marcar_ninguem_em_casa(op, c.p_volta.uuid)
    assert ParadaTaxiDog.objects.filter(viagem=c.volta_kombi, agendamento=c.mel).count() == 1
    assert len(_paradas_do_thor(c)) == 2
    mel = AgendamentoEvento.objects.get(agendamento=c.mel, dados__passo="NINGUEM_EM_CASA")
    assert mel.dados["sem_nova_tentativa"] == "FORA_DA_AGENDA" and mel.dados["nova_tentativa"] is None
    p_mel_volta.refresh_from_db()
    assert p_mel_volta.saida_real is None


@pytest.mark.django_db
def test_nova_tentativa_tirada_na_montagem_nao_vira_volta_para_a_loja(cena, client):
    from agendamentos.services.taxi_dog import tirar_parada

    c = cena
    op, _ = _volta_com_thor_e_bidu(c)
    c.relogio.momento = as_(16, 25)
    marcar_ninguem_em_casa(op, c.p_volta.uuid)
    _, nova = _paradas_do_thor(c)
    tirar_parada(nova)  # o tutor vai buscar na loja

    [aviso] = avisos_ninguem_em_casa(c.a.membro_dono_a, c.f, DIA)
    assert aviso.desfecho == "FORA_DA_ROTA"
    assert viagem_na_tela(op, c.volta_kombi.uuid).paradas[0].desfechos[0].desfecho == "FORA_DA_ROTA"
    html = _montagem_html(c, client)
    assert 'data-aviso-ninguem="FORA_DA_ROTA"' in html and "tentou de novo" not in html
    # O Thor continua na montagem, na parada marcada.
    assert [p.pet for p in _volta_na_montagem(c).pets] == ["Thor", "Bidu"]


# ─── A segunda entrega (decisão da Thábata, 24/12/2026): o pet volta a outra volta ───


def _voltou_para_a_loja(c):
    """O Thor sem ninguém em casa nas duas tentativas da volta das 16h. São 17h."""
    op, _ = _volta_com_thor_e_bidu(c)
    c.relogio.momento = as_(16, 25)
    marcar_ninguem_em_casa(op, c.p_volta.uuid)
    _, nova = _paradas_do_thor(c)
    marcar_a_caminho(op, nova.uuid, momento=as_(16, 40))
    marcar_cheguei(op, nova.uuid, momento=as_(16, 45))
    marcar_ninguem_em_casa(op, nova.uuid, momento=as_(17, 0))
    c.relogio.momento = as_(17, 0)
    return op


def _segunda_volta(c):
    v = c.volta_kombi
    return criar_viagem(
        fornecedor=c.f, veiculo=v.veiculo, motorista=v.motorista, data=DIA, sentido=SentidoViagem.VOLTA,
        janela_inicio=as_(18), janela_fim=as_(18, 30),
    )


def _candidatos(c, viagem):
    montagem = montagem_do_dia(c.a.membro_dono_a, c.f, DIA)
    [na_tela] = [v for v in montagem.viagens if v.uuid == str(viagem.uuid)]
    return {p.pet for p in na_tela.candidatos}


@pytest.mark.django_db
def test_segunda_entrega_o_pet_que_voltou_para_a_loja_entra_em_outra_volta(cena):
    c = cena
    segunda = _segunda_volta(c)
    op = _voltou_para_a_loja(c)
    dono = c.a.membro_dono_a
    assert "Thor" in _candidatos(c, segunda)  # a tela oferece
    assert [a.desfecho for a in avisos_ninguem_em_casa(dono, c.f, DIA)] == ["VOLTA_PARA_A_LOJA"]

    parada = adicionar_pet(segunda, c.thor)

    assert "Thor" not in _candidatos(c, segunda)
    assert avisos_ninguem_em_casa(dono, c.f, DIA) == []  # resolvido: já está noutra volta
    marcar_a_caminho(op, parada.uuid, momento=as_(18, 5))
    marcar_cheguei(op, parada.uuid, momento=as_(18, 10))
    marcar_saida(op, parada.uuid, momento=as_(18, 11))
    parada.refresh_from_db()
    assert parada.saida_real == as_(18, 11)
    with pytest.raises(ValidationError, match="já está numa volta"):  # entregue não volta
        adicionar_pet(_terceira_volta(c), c.thor)


def _terceira_volta(c):
    v = c.volta_kombi
    return criar_viagem(
        fornecedor=c.f, veiculo=v.veiculo, motorista=v.motorista, data=DIA, sentido=SentidoViagem.VOLTA,
        janela_inicio=as_(19), janela_fim=as_(19, 30),
    )


@pytest.mark.django_db
def test_com_a_nova_tentativa_na_rota_o_pet_nao_entra_em_outra_volta(cena):
    """Controle: a parada sem ninguém não conta, mas a nova tentativa conta."""
    c = cena
    segunda = _segunda_volta(c)
    op, _ = _volta_com_thor_e_bidu(c)
    assert "Thor" not in _candidatos(c, segunda)
    c.relogio.momento = as_(16, 25)
    marcar_ninguem_em_casa(op, c.p_volta.uuid)
    assert "Thor" not in _candidatos(c, segunda)
    with pytest.raises(ValidationError, match="já está numa volta"):
        adicionar_pet(segunda, c.thor)


@pytest.mark.django_db
def test_o_aviso_fica_so_com_o_pet_que_nao_foi_para_outra_volta(cena):
    """Dois pets da mesma casa voltaram para a loja, e só um entra na segunda volta."""
    c = cena
    segunda = _segunda_volta(c)
    _voltou_para_a_loja(c)
    # A Lua, da mesma reserva e do mesmo grupo, nas mesmas condições: as duas tentativas.
    lua = criar_agendamento(
        c.a, inicio=as_(10), fim=as_(11), reserva=c.thor.reserva, pet=_pet(c.a.cliente, "Lua"),
        profissional=c.a.profissional_a2,
    )
    for marcada in _paradas_do_thor(c):
        ParadaTaxiDog.objects.create(
            viagem=marcada.viagem, agendamento=lua, ordem=marcada.ordem, a_caminho_em=marcada.a_caminho_em,
            chegada_real=marcada.chegada_real, ninguem_em_casa_em=marcada.ninguem_em_casa_em,
            janela_inicio=marcada.janela_inicio, janela_fim=marcada.janela_fim,
        )
    dono = c.a.membro_dono_a
    assert any("Lua" in a.pets and "Thor" in a.pets for a in avisos_ninguem_em_casa(dono, c.f, DIA))  # controle
    adicionar_pet(segunda, c.thor)
    assert [a.pets for a in avisos_ninguem_em_casa(dono, c.f, DIA)] == ["Lua"]


@pytest.mark.django_db
def test_a_segunda_entrega_e_em_outra_volta_nao_na_mesma(cena):
    c = cena
    _voltou_para_a_loja(c)
    assert "Thor" not in _candidatos(c, c.volta_kombi)
    with pytest.raises(ValidationError, match="já tentou duas vezes nesta volta"):
        adicionar_pet(c.volta_kombi, c.thor)


@pytest.mark.django_db
def test_a_nova_tentativa_tirada_pode_voltar_para_a_mesma_volta(cena):
    """Controle: com uma tentativa só, o dono que tirou a parada pode pôr de novo."""
    from agendamentos.services.taxi_dog import tirar_parada

    c = cena
    op, _ = _volta_com_thor_e_bidu(c)
    c.relogio.momento = as_(16, 25)
    marcar_ninguem_em_casa(op, c.p_volta.uuid)
    tirar_parada(_paradas_do_thor(c)[-1])
    assert "Thor" in _candidatos(c, c.volta_kombi)
    adicionar_pet(c.volta_kombi, c.thor)
    assert [a.desfecho for a in avisos_ninguem_em_casa(c.a.membro_dono_a, c.f, DIA)] == ["TENTA_DE_NOVO"]


@pytest.mark.django_db
def test_o_pet_na_segunda_entrega_aparece_so_na_volta_nova(cena):
    """Fechamento da E7 (T-051), /code-review: ele aparecia nas duas viagens, contava duas
    vezes no teto, e tirá-lo da antiga era recusado (tem história)."""
    c = cena
    segunda = _segunda_volta(c)
    _voltou_para_a_loja(c)
    type(c.f).objects.filter(pk=c.f.pk).update(teto_tempo_fora_minutos=60)
    c.f.refresh_from_db()

    def na_tela():
        voltas = [v for v in montagem_do_dia(c.a.membro_dono_a, c.f, DIA).viagens if v.sentido == SentidoViagem.VOLTA]
        return {v.uuid: ([p.pet for p in v.pets].count("Thor"), v.acima_do_teto) for v in voltas}

    antiga, nova = str(c.volta_kombi.uuid), str(segunda.uuid)
    antes = na_tela()
    assert (antes[antiga][0], antes[nova][0]) == (1, 0)  # controle: não some da tela

    adicionar_pet(segunda, c.thor)

    depois = na_tela()
    assert (depois[antiga][0], depois[nova][0]) == (0, 1)
    assert depois[antiga][1] == antes[antiga][1] - 1 and depois[nova][1] == 1


@pytest.mark.django_db
def test_a_volta_antiga_vazia_na_tela_nao_oferece_desfazer(cena, client):
    """O Bidu sai e o Thor vai para outra volta: a viagem parece vazia, mas guarda a prova."""
    c = cena
    segunda = _segunda_volta(c)
    _voltou_para_a_loja(c)
    c.volta_kombi.paradas.exclude(agendamento=c.thor).delete()
    adicionar_pet(segunda, c.thor)
    vazia = _terceira_volta(c)
    _confirmar(c, client, c.volta_kombi, c.thor)
    por_uuid = {v.uuid: v for v in montagem_do_dia(c.a.membro_dono_a, c.f, DIA).viagens}
    antiga = por_uuid[str(c.volta_kombi.uuid)]
    assert antiga.pets == [] and antiga.pode_desfazer is False
    assert por_uuid[str(vazia.uuid)].pode_desfazer is True  # controle
    assert antiga.ocupados == 0 and por_uuid[str(segunda.uuid)].ocupados == 1
    client.force_login(c.a.membro_dono_a.user)
    html = client.get(reverse("taxi_dog") + f"?unidade={c.f.uuid}&dia={DIA}").content.decode()
    assert reverse("taxi_dog_desfazer_viagem", args=[vazia.uuid]) in html  # controle
    assert reverse("taxi_dog_desfazer_viagem", args=[antiga.uuid]) not in html


@pytest.mark.django_db
def test_sem_ninguem_em_casa_tambem_na_segunda_volta_o_pet_fica_so_nela(cena):
    c = cena
    segunda = _segunda_volta(c)
    op = _voltou_para_a_loja(c)
    parada = adicionar_pet(segunda, c.thor)
    marcar_a_caminho(op, parada.uuid, momento=as_(18, 5))
    marcar_cheguei(op, parada.uuid, momento=as_(18, 10))
    c.relogio.momento = as_(18, 30)
    marcar_ninguem_em_casa(op, parada.uuid, momento=as_(18, 30))
    [nova_tentativa] = ParadaTaxiDog.objects.filter(viagem=segunda, agendamento=c.thor, ninguem_em_casa_em__isnull=True)
    nova_tentativa.delete()
    com_o_thor = [
        v.uuid for v in montagem_do_dia(c.a.membro_dono_a, c.f, DIA).viagens
        if v.sentido == SentidoViagem.VOLTA and "Thor" in [p.pet for p in v.pets]
    ]
    assert com_o_thor == [str(segunda.uuid)]


# ─── O pet que mudou de volta: alerta na antiga até o motorista confirmar (29/12/2026) ───


def _tirar(c, client, parada):
    client.force_login(c.a.membro_dono_a.user)
    client.post(reverse("taxi_dog_tirar_pet", args=[parada.uuid]))


def _mudou(op, viagem):
    return [(m.pet, str(m.destino.uuid) if m.destino else None) for m in viagem_na_tela(op, viagem.uuid).mudancas]


def _confirmar(c, client, viagem, pet):
    client.force_login(_operador(c).user)
    url = reverse("motorista_mudanca_vista", args=[viagem.uuid, pet.uuid])
    return client.post(url, follow=True).content.decode()


@pytest.mark.django_db
def test_pet_tirado_da_volta_vira_alerta_ate_o_motorista_confirmar(cena, client):
    c = cena
    op = _operador(c)
    adicionar_pet(c.volta_kombi, c.bidu)
    segunda = _segunda_volta(c)
    marcar_a_caminho(op, c.p_volta.uuid, momento=as_(16, 5))
    c.relogio.momento = as_(16, 6)
    assert _mudou(op, c.volta_kombi) == []  # controle

    _tirar(c, client, c.p_volta)
    assert _mudou(op, c.volta_kombi) == [("Thor", None)]  # já avisa, antes da volta nova
    adicionar_pet(segunda, c.thor)
    assert _mudou(op, c.volta_kombi) == [("Thor", str(segunda.uuid))]
    assert _mudou(op, segunda) == []

    client.force_login(op.user)
    html = client.get(reverse("motorista_viagem", args=[c.volta_kombi.uuid])).content.decode()
    assert 'data-mudou-de-volta="Thor"' in html and "volta das 18h, no carro Kombi, com Jorge" in html
    assert 'hx-trigger="every 60s"' in html

    html = _confirmar(c, client, c.volta_kombi, c.thor)
    assert "data-mudou-de-volta" not in html and "Thor" not in html and "Bidu" in html
    assert [p.nomes for p in viagem_na_tela(op, segunda.uuid).paradas] == ["Thor"]
    evento = AgendamentoEvento.objects.get(dados__passo="MUDANCA_VISTA")
    assert (evento.agendamento, evento.ator_user) == (c.thor, op.user)

    # O segundo aparelho: mensagem, sem segundo evento.
    assert "já foi confirmado" in _confirmar(c, client, c.volta_kombi, c.thor)
    assert AgendamentoEvento.objects.filter(dados__passo="MUDANCA_VISTA").count() == 1


@pytest.mark.django_db
def test_sem_ninguem_em_casa_e_posto_em_outra_volta_troca_a_parada_pelo_alerta(cena, client):
    c = cena
    segunda = _segunda_volta(c)
    op = _voltou_para_a_loja(c)
    assert _mudou(op, c.volta_kombi) == []  # controle: ainda sem outra volta, fica a parada marcada
    c.relogio.momento = as_(17, 5)
    adicionar_pet(segunda, c.thor)

    antiga = viagem_na_tela(op, c.volta_kombi.uuid)
    assert [p.nomes for p in antiga.paradas] == ["Bidu"] and antiga.pets == 1
    assert _mudou(op, c.volta_kombi) == [("Thor", str(segunda.uuid))]
    c.relogio.momento = as_(17, 10)
    _confirmar(c, client, c.volta_kombi, c.thor)
    antiga = viagem_na_tela(op, c.volta_kombi.uuid)
    assert antiga.mudancas == () and [p.nomes for p in antiga.paradas] == ["Bidu"]
    # A prova continua no banco.
    assert ParadaTaxiDog.objects.filter(viagem=c.volta_kombi, agendamento=c.thor).count() == 2


@pytest.mark.django_db
def test_o_aparelho_nao_pula_para_a_proxima_viagem_com_alerta_por_confirmar(cena, client):
    """O Thor era o único da volta: sem o alerta contar, o carro ia direto para a das 18h."""
    c = cena
    op = _operador(c)
    segunda = _segunda_volta(c)
    marcar_a_caminho(op, c.p_thor.uuid)  # a ida do mesmo carro, feita
    marcar_cheguei(op, c.p_thor.uuid)
    marcar_saida(op, c.p_thor.uuid)
    c.relogio.momento = as_(16, 6)
    _tirar(c, client, c.p_volta)
    adicionar_pet(segunda, c.thor)
    carro = c.volta_kombi.veiculo.uuid
    assert proxima_viagem_do_carro(op, carro) == str(c.volta_kombi.uuid)
    _confirmar(c, client, c.volta_kombi, c.thor)
    assert proxima_viagem_do_carro(op, carro) == str(segunda.uuid)


@pytest.mark.django_db
def test_pet_que_volta_para_a_mesma_viagem_nao_alerta_e_nova_mudanca_alerta_de_novo(cena, client):
    c = cena
    op = _operador(c)
    c.relogio.momento = as_(15, 0)
    _tirar(c, client, c.p_volta)
    c.relogio.momento = as_(15, 1)
    _confirmar(c, client, c.volta_kombi, c.thor)
    c.relogio.momento = as_(15, 2)
    de_novo = adicionar_pet(c.volta_kombi, c.thor)
    assert _mudou(op, c.volta_kombi) == []
    c.relogio.momento = as_(15, 3)
    _tirar(c, client, de_novo)
    assert _mudou(op, c.volta_kombi) == [("Thor", None)]


@pytest.mark.django_db
def test_nao_ha_alerta_antes_do_dia_na_ida_entregue_ou_fora_da_agenda(cena, client):
    c = cena
    op = _operador(c)
    segunda = _segunda_volta(c)
    _tirar(c, client, c.p_mel)  # ida
    c.relogio.momento = as_(18, 0, dia=DIA - datetime.timedelta(days=1))  # montando na véspera
    _tirar(c, client, c.p_volta)
    c.relogio.momento = as_(12, 55)
    assert not AgendamentoEvento.objects.filter(dados__passo="SAIU_DA_VOLTA").exists()
    assert _mudou(op, c.volta_kombi) == [] and _mudou(op, c.ida_kombi) == []

    parada = adicionar_pet(c.volta_kombi, c.thor)
    _tirar(c, client, parada)
    assert _mudou(op, c.volta_kombi) == [("Thor", None)]  # controle
    nova = adicionar_pet(segunda, c.thor)
    marcar_a_caminho(op, nova.uuid)
    marcar_cheguei(op, nova.uuid)
    marcar_saida(op, nova.uuid)
    assert _mudou(op, c.volta_kombi) == []  # entregue na volta nova

    parada = adicionar_pet(c.volta_kombi, c.bidu)
    _tirar(c, client, parada)
    assert _mudou(op, c.volta_kombi) == [("Bidu", None)]
    _sai_da_agenda(c.bidu)  # antes do horário e sem ter sido buscado: não está no carro
    assert _mudou(op, c.volta_kombi) == []


@pytest.mark.django_db
def test_toque_em_parada_tirada_volta_a_viagem_com_o_alerta_e_outra_empresa_nao_confirma(cena, client):
    c = cena
    c.relogio.momento = as_(16, 6)
    _tirar(c, client, c.p_volta)
    client.force_login(_operador(c).user)
    html = client.post(reverse("motorista_a_caminho", args=[c.p_volta.uuid]), follow=True).content.decode()
    assert "tirou este pet desta volta" in html and 'data-mudou-de-volta="Thor"' in html

    client.force_login(c.a.membro_dono_b.user)
    assert client.post(reverse("motorista_a_caminho", args=[c.p_volta.uuid])).status_code == 404
    url = reverse("motorista_mudanca_vista", args=[c.volta_kombi.uuid, c.thor.uuid])
    assert client.post(url).status_code == 404
    assert not AgendamentoEvento.objects.filter(dados__passo="MUDANCA_VISTA").exists()


def _pets_por_volta(c, *voltas):
    """`[(na montagem, na agenda do dia)]` de cada volta. As duas contas têm de bater."""
    from agendamentos.services.agenda_do_dia import _viagens_de_quem_atende

    dono = c.a.membro_dono_a
    na_montagem = {v.uuid: v.ocupados for v in montagem_do_dia(dono, c.f, DIA).viagens}
    na_agenda = {
        v.uuid: v.pets for v in _viagens_de_quem_atende(dono, c.f, [c.volta_kombi.motorista], as_(0), as_(23, 59))
    }
    return [(na_montagem[str(v.uuid)], na_agenda[str(v.uuid)]) for v in voltas]


@pytest.mark.django_db
def test_a_agenda_do_dia_conta_o_pet_so_na_volta_nova(cena, client):
    """G159 (f): a agenda contava o Thor nas duas voltas, e a montagem só na nova."""
    from agendamentos.services.taxi_dog import tirar_parada

    c = cena
    segunda = _segunda_volta(c)
    _voltou_para_a_loja(c)
    assert _pets_por_volta(c, c.volta_kombi, segunda) == [(2, 2), (0, 0)]  # controle: Thor e Bidu

    parada = adicionar_pet(segunda, c.thor)
    _confirmar(c, client, c.volta_kombi, c.thor)
    assert _pets_por_volta(c, c.volta_kombi, segunda) == [(1, 1), (1, 1)]
    assert len(_paradas_do_thor(c)) == 2  # as marcadas ficam no banco: são prova

    tirar_parada(parada)  # tirado da outra volta, ele não some da conta (§4.23)
    assert _pets_por_volta(c, c.volta_kombi, segunda) == [(2, 2), (0, 0)]


@pytest.mark.django_db
def test_sem_ninguem_em_casa_nas_duas_voltas_a_agenda_conta_o_pet_na_ultima(cena, client):
    c = cena
    segunda = _segunda_volta(c)
    op = _voltou_para_a_loja(c)
    parada = adicionar_pet(segunda, c.thor)
    for minuto in (5, 35):  # a primeira tentativa e a nova, na segunda volta
        marcar_a_caminho(op, parada.uuid, momento=as_(18, minuto))
        marcar_cheguei(op, parada.uuid, momento=as_(18, minuto + 5))
        marcar_ninguem_em_casa(op, parada.uuid, momento=as_(18, minuto + 20))
        parada = ParadaTaxiDog.objects.filter(viagem=segunda, agendamento=c.thor).order_by("-ordem").first()
    assert not ParadaTaxiDog.objects.filter(
        agendamento=c.thor, viagem__sentido=SentidoViagem.VOLTA, ninguem_em_casa_em__isnull=True
    ).exists()  # controle: nenhuma entrega de pé
    _confirmar(c, client, c.volta_kombi, c.thor)
    assert _pets_por_volta(c, c.volta_kombi, segunda) == [(1, 1), (1, 1)]


@pytest.mark.django_db
def test_so_sai_da_volta_antiga_o_pet_que_foi_para_a_nova(cena, client):
    """A Lua também voltou para a loja, mas ninguém a pôs em outra volta: ela segue na conta."""
    c = cena
    segunda = _segunda_volta(c)
    _voltou_para_a_loja(c)
    marcada = _paradas_do_thor(c)[-1]
    lua = criar_agendamento(
        c.a, inicio=as_(10), fim=as_(11), reserva=c.thor.reserva, pet=_pet(c.a.cliente, "Lua"),
        profissional=c.a.profissional_a2,
    )
    ParadaTaxiDog.objects.create(
        viagem=marcada.viagem, agendamento=lua, ordem=marcada.ordem + 1, a_caminho_em=marcada.a_caminho_em,
        chegada_real=marcada.chegada_real, ninguem_em_casa_em=marcada.ninguem_em_casa_em,
        janela_inicio=marcada.janela_inicio, janela_fim=marcada.janela_fim,
    )
    assert _pets_por_volta(c, c.volta_kombi, segunda) == [(3, 3), (0, 0)]  # controle
    adicionar_pet(segunda, c.thor)
    _confirmar(c, client, c.volta_kombi, c.thor)
    assert _pets_por_volta(c, c.volta_kombi, segunda) == [(2, 2), (1, 1)]


# ─── Volta e lugar no carro (G159 (i), (j) e (k)) ───


def _ninguem_em_casa(c, op, parada, hora):
    """A caminho, cheguei e, passada a tolerância, ninguém em casa. Devolve a nova tentativa."""
    marcar_a_caminho(op, parada.uuid, momento=as_(hora, 5))
    marcar_cheguei(op, parada.uuid, momento=as_(hora, 10))
    c.relogio.momento = as_(hora, 30)
    marcar_ninguem_em_casa(op, parada.uuid, momento=as_(hora, 30))
    return ParadaTaxiDog.objects.get(viagem=parada.viagem, agendamento=parada.agendamento, ninguem_em_casa_em__isnull=True)


@pytest.mark.django_db
def test_pet_posto_de_novo_na_primeira_volta_e_tirado_dela_nao_fica_nas_duas(cena, client):
    """A157: ninguém em casa na volta A e depois na B; de novo na A, e tirado dela."""
    c = cena
    op = _operador(c)
    segunda = _segunda_volta(c)

    def onde():
        return [
            [n for p in viagem_na_tela(op, v.uuid).paradas for n in p.pets].count("Thor") for v in (c.volta_kombi, segunda)
        ]

    _tirar(c, client, _ninguem_em_casa(c, op, c.p_volta, 16))
    # Controle: tirada só a nova tentativa, sem outra volta, a parada marcada diz tudo.
    assert (onde(), _mudou(op, c.volta_kombi)) == ([1, 0], [])
    c.relogio.momento = as_(17, 0)
    na_segunda = adicionar_pet(segunda, c.thor)
    _confirmar(c, client, c.volta_kombi, c.thor)
    _tirar(c, client, _ninguem_em_casa(c, op, na_segunda, 18))
    c.relogio.momento = as_(18, 40)
    de_novo = adicionar_pet(c.volta_kombi, c.thor)
    c.relogio.momento = as_(18, 45)
    _tirar(c, client, de_novo)

    assert onde() == [0, 1]
    assert _mudou(op, c.volta_kombi) == [("Thor", None)]  # sem entrega de pé em volta nenhuma
    assert _mudou(op, segunda) == []
    c.relogio.momento = as_(18, 50)
    _confirmar(c, client, c.volta_kombi, c.thor)
    assert (onde(), _mudou(op, c.volta_kombi)) == ([0, 1], [])


@pytest.mark.django_db
def test_o_aviso_diz_o_desfecho_de_cada_pet_nao_o_do_grupo(cena):
    """A156: o Thor já estava na nova tentativa quando a Lua entrou na rota, e os dois
    ficaram sem ninguém em casa juntos. O Thor volta para a loja; a Lua tenta de novo."""
    c = cena
    segunda = _segunda_volta(c)
    op = _operador(c)
    nova_do_thor = _ninguem_em_casa(c, op, c.p_volta, 16)
    lua = criar_agendamento(
        c.a, inicio=as_(10), fim=as_(11), reserva=c.thor.reserva, pet=_pet(c.a.cliente, "Lua"),
        profissional=c.a.profissional_a2,
    )
    adicionar_pet(c.volta_kombi, lua)
    marcar_a_caminho(op, nova_do_thor.uuid, momento=as_(16, 40))
    marcar_cheguei(op, nova_do_thor.uuid, momento=as_(16, 45))
    c.relogio.momento = as_(17, 0)
    marcar_ninguem_em_casa(op, nova_do_thor.uuid, momento=as_(17, 0))
    assert ParadaTaxiDog.objects.filter(agendamento=lua, ninguem_em_casa_em__isnull=True).count() == 1  # controle

    def avisos():
        return {(a.pets, a.desfecho) for a in avisos_ninguem_em_casa(c.a.membro_dono_a, c.f, DIA)}

    assert avisos() == {("Thor", "VOLTA_PARA_A_LOJA"), ("Lua", "TENTA_DE_NOVO")}
    adicionar_pet(segunda, c.thor)
    assert avisos() == {("Lua", "TENTA_DE_NOVO")}


@pytest.mark.django_db
def test_o_aviso_do_pet_que_voltou_para_a_loja_nao_some_quando_o_outro_e_entregue(cena):
    """A156: a nova tentativa da Lua anda e resolve o aviso dela, não o do Thor."""
    c = cena
    op = _operador(c)
    nova_do_thor = _ninguem_em_casa(c, op, c.p_volta, 16)
    lua = criar_agendamento(
        c.a, inicio=as_(10), fim=as_(11), reserva=c.thor.reserva, pet=_pet(c.a.cliente, "Lua"),
        profissional=c.a.profissional_a2,
    )
    adicionar_pet(c.volta_kombi, lua)
    marcar_a_caminho(op, nova_do_thor.uuid, momento=as_(16, 40))
    marcar_cheguei(op, nova_do_thor.uuid, momento=as_(16, 45))
    c.relogio.momento = as_(17, 0)
    marcar_ninguem_em_casa(op, nova_do_thor.uuid, momento=as_(17, 0))
    da_lua = ParadaTaxiDog.objects.get(agendamento=lua, ninguem_em_casa_em__isnull=True)
    marcar_a_caminho(op, da_lua.uuid, momento=as_(17, 5))
    marcar_cheguei(op, da_lua.uuid, momento=as_(17, 10))
    marcar_saida(op, da_lua.uuid, momento=as_(17, 11))
    avisos = avisos_ninguem_em_casa(c.a.membro_dono_a, c.f, DIA)
    assert [(a.pets, a.desfecho) for a in avisos] == [("Thor", "VOLTA_PARA_A_LOJA")]


@pytest.mark.django_db
def test_a_volta_que_so_tem_prova_diz_por_que_nao_se_desfaz(cena, client):
    """A158: com a prova no banco, *"Nenhum pet nesta viagem"* sozinho não explica."""
    c = cena
    segunda = _segunda_volta(c)
    op = _operador(c)
    _tirar(c, client, _ninguem_em_casa(c, op, c.p_volta, 16))
    adicionar_pet(segunda, c.thor)
    _confirmar(c, client, c.volta_kombi, c.thor)
    vazia = _terceira_volta(c)
    client.force_login(c.a.membro_dono_a.user)
    html = client.get(reverse("taxi_dog") + f"?unidade={c.f.uuid}&dia={DIA}").content.decode()
    cartoes = {v.uuid: html.split(f'data-viagem="{v.uuid}"')[1].split("</section>")[0] for v in (c.volta_kombi, vazia)}
    assert all("Nenhum pet nesta viagem." in cartao for cartao in cartoes.values())
    assert "data-so-prova" in cartoes[c.volta_kombi.uuid]
    assert "data-so-prova" not in cartoes[vazia.uuid]  # controle: a vazia de verdade se desfaz
    assert reverse("taxi_dog_desfazer_viagem", args=[vazia.uuid]) in cartoes[vazia.uuid]


# ─── O lugar na volta antiga até o motorista confirmar (G159 (m)) ───

ESPERANDO = "Mudou de volta, esperando o motorista confirmar"


def _lugares(c, *voltas):
    """`[(montagem, agenda do dia, pets_na_viagem)]`. As três contas têm de bater."""
    contas = _pets_por_volta(c, *voltas)
    return [(*conta, pets_na_viagem(v)) for conta, v in zip(contas, voltas, strict=True)]


def _cartao(c, client, viagem):
    client.force_login(c.a.membro_dono_a.user)
    html = client.get(reverse("taxi_dog") + f"?unidade={c.f.uuid}&dia={DIA}").content.decode()
    return html.split(f'data-viagem="{viagem.uuid}"')[1].split("</section>")[0]


def _desfazer(c, client, viagem):
    client.force_login(c.a.membro_dono_a.user)
    url = reverse("taxi_dog_desfazer_viagem", args=[viagem.uuid])
    return client.post(url, {"unidade": c.f.uuid}, follow=True).content.decode()


@pytest.mark.django_db
def test_o_pet_tirado_segura_o_lugar_na_volta_antiga_ate_o_motorista_confirmar(cena, client):
    c = cena
    segunda = _segunda_volta(c)
    Veiculo.objects.filter(pk=c.volta_kombi.veiculo_id).update(capacidade_pets=2)
    adicionar_pet(c.volta_kombi, c.bidu)
    c.relogio.momento = as_(16, 6)
    assert _lugares(c, c.volta_kombi, segunda) == [(2, 2, 2), (0, 0, 0)]  # controle

    _tirar(c, client, c.p_volta)
    assert _lugares(c, c.volta_kombi, segunda) == [(2, 2, 2), (0, 0, 0)]  # ainda sem outra volta
    assert "Thor" in _candidatos(c, segunda)
    adicionar_pet(segunda, c.thor)
    assert _lugares(c, c.volta_kombi, segunda) == [(2, 2, 2), (1, 1, 1)]
    adicionar_pet(c.volta_kombi, c.nina)
    assert _lugares(c, c.volta_kombi, segunda) == [(3, 3, 3), (1, 1, 1)]
    c.volta_kombi.veiculo.refresh_from_db()
    assert lugares_livres(c.volta_kombi) == -1

    cartao = _cartao(c, client, c.volta_kombi)
    assert ESPERANDO in cartao and 'data-esperando="Thor"' in cartao
    assert "3 de 2 pets" in cartao and "data-alerta-capacidade" in cartao
    assert ESPERANDO not in _cartao(c, client, segunda)

    _confirmar(c, client, c.volta_kombi, c.thor)
    assert _lugares(c, c.volta_kombi, segunda) == [(2, 2, 2), (1, 1, 1)]
    cartao = _cartao(c, client, c.volta_kombi)
    assert ESPERANDO not in cartao and "data-alerta-capacidade" not in cartao


@pytest.mark.django_db
def test_sem_ninguem_em_casa_e_em_outra_volta_segura_o_lugar_ate_confirmar(cena, client):
    c = cena
    segunda = _segunda_volta(c)
    _voltou_para_a_loja(c)
    c.relogio.momento = as_(17, 5)
    adicionar_pet(segunda, c.thor)
    assert _lugares(c, c.volta_kombi, segunda) == [(2, 2, 2), (1, 1, 1)]
    _confirmar(c, client, c.volta_kombi, c.thor)
    assert _lugares(c, c.volta_kombi, segunda) == [(1, 1, 1), (1, 1, 1)]


@pytest.mark.django_db
def test_a_mudanca_antes_do_dia_da_viagem_libera_o_lugar_na_hora(cena, client):
    """Sem alerta para o motorista confirmar, ninguém soltaria o lugar."""
    c = cena
    segunda = _segunda_volta(c)
    c.relogio.momento = as_(18, 0, dia=DIA - datetime.timedelta(days=1))
    _tirar(c, client, c.p_volta)
    adicionar_pet(segunda, c.thor)
    assert _lugares(c, c.volta_kombi, segunda) == [(0, 0, 0), (1, 1, 1)]
    c.relogio.momento = as_(12, 55)  # no dia, continua livre, e a viagem se desfaz
    assert _mudou(_operador(c), c.volta_kombi) == []
    assert _lugares(c, c.volta_kombi, segunda) == [(0, 0, 0), (1, 1, 1)]
    assert "Viagem desfeita." in _desfazer(c, client, c.volta_kombi)


@pytest.mark.django_db
def test_sem_confirmar_o_lugar_solta_na_entrega_no_cancelamento_ou_no_fim_do_dia(cena, client):
    c = cena
    op = _operador(c)
    segunda = _segunda_volta(c)
    adicionar_pet(c.volta_kombi, c.bidu)
    c.relogio.momento = as_(16, 6)
    _tirar(c, client, c.p_volta)
    nova = adicionar_pet(segunda, c.thor)
    assert _lugares(c, c.volta_kombi) == [(2, 2, 2)]  # controle

    c.relogio.momento = as_(0, 5, dia=DIA + datetime.timedelta(days=1))
    assert _lugares(c, c.volta_kombi, segunda) == [(1, 1, 1), (1, 1, 1)]
    c.relogio.momento = as_(18, 5)
    assert _lugares(c, c.volta_kombi) == [(2, 2, 2)]  # controle: foi o dia que soltou

    status = c.thor.status
    c.relogio.momento = as_(13, 30)  # saiu da agenda antes do horário, sem ter sido buscado
    _sai_da_agenda(c.thor)
    c.relogio.momento = as_(18, 5)
    assert _lugares(c, c.volta_kombi) == [(1, 1, 1)]
    assert _mudou(op, segunda) == []  # a parada de pé na outra volta também não vira alerta
    type(c.thor).objects.filter(pk=c.thor.pk).update(status=status)
    assert _lugares(c, c.volta_kombi) == [(2, 2, 2)]

    marcar_a_caminho(op, nova.uuid)
    marcar_cheguei(op, nova.uuid)
    marcar_saida(op, nova.uuid)
    assert _lugares(c, c.volta_kombi) == [(1, 1, 1)]


@pytest.mark.django_db
def test_a_agenda_do_dia_diz_quem_espera_a_confirmacao(cena, client):
    c = cena
    Profissional.objects.filter(pk=c.volta_kombi.motorista_id).update(atende=True)
    c.relogio.momento = as_(15, 50)
    url = reverse("agenda_do_dia") + f"?dia={DIA}"

    def na_agenda():
        client.force_login(c.a.membro_dono_a.user)
        html = client.get(url).content.decode()
        return html.split(f'data-viagem-na-agenda="{c.volta_kombi.uuid}"')[1].split("</article>")[0]

    assert "Kombi · 1 pet<" in na_agenda() and "data-esperando" not in na_agenda()  # controle
    _tirar(c, client, c.p_volta)
    assert "Kombi · 1 pet<" in na_agenda()
    assert "1 mudou de volta, esperando o motorista confirmar" in na_agenda()
    _confirmar(c, client, c.volta_kombi, c.thor)
    assert "Kombi · 0 pets<" in na_agenda() and "data-esperando" not in na_agenda()


@pytest.mark.django_db
def test_a_viagem_nao_se_desfaz_com_confirmacao_pendente_e_se_desfaz_depois(cena, client):
    c = cena
    segunda = _segunda_volta(c)
    c.relogio.momento = as_(16, 6)
    _tirar(c, client, c.p_volta)
    adicionar_pet(segunda, c.thor)
    motivo = "Falta confirmar que Thor não está no carro"
    desfazer = reverse("taxi_dog_desfazer_viagem", args=[c.volta_kombi.uuid])

    cartao = _cartao(c, client, c.volta_kombi)
    assert desfazer not in cartao and motivo in cartao
    html = _desfazer(c, client, c.volta_kombi)  # a tela velha ainda tem o botão
    assert "Viagem desfeita." not in html
    no_topo = html.split("data-viagem=")[0]  # a mensagem da recusa, não a do cartão
    assert motivo in no_topo and "na tela do motorista" in no_topo
    assert type(segunda).objects.filter(pk=c.volta_kombi.pk).exists()
    assert _mudou(_operador(c), c.volta_kombi) == [("Thor", str(segunda.uuid))]

    _confirmar(c, client, c.volta_kombi, c.thor)
    assert desfazer in _cartao(c, client, c.volta_kombi)
    assert "Viagem desfeita." in _desfazer(c, client, c.volta_kombi)
    assert not type(segunda).objects.filter(pk=c.volta_kombi.pk).exists()


@pytest.mark.django_db
def test_o_cancelamento_do_ultimo_pet_nao_desfaz_a_viagem_com_alerta_nem_loga_erro(cena, client, caplog):
    """`tirar_das_viagens` desfaz a viagem vazia: com o Thor por confirmar, ela fica."""
    c = cena
    adicionar_pet(c.volta_kombi, c.bidu)
    c.relogio.momento = as_(14, 30)  # antes do horário do Bidu
    _tirar(c, client, c.p_volta)
    _sai_da_agenda(c.bidu)
    tirar_das_viagens([c.bidu], depois_de="do teste")
    assert not c.volta_kombi.paradas.exists()
    assert _mudou(_operador(c), c.volta_kombi) == [("Thor", None)]
    assert "falhou" not in caplog.text


@pytest.mark.django_db
def test_o_dono_chega_da_montagem_a_tela_onde_confirma(cena, client):
    """A mensagem manda confirmar na tela do motorista, e o menu do dono não leva a ela."""
    c = cena
    adicionar_pet(c.volta_kombi, c.bidu)
    c.relogio.momento = as_(16, 6)
    link = reverse("motorista_viagem", args=[c.volta_kombi.uuid])
    assert link not in _cartao(c, client, c.volta_kombi)  # controle: sem alerta, sem link
    _tirar(c, client, c.p_volta)
    assert link in _cartao(c, client, c.volta_kombi)
    assert "Vi, não está no carro" in client.get(link).content.decode()
    client.post(reverse("motorista_mudanca_vista", args=[c.volta_kombi.uuid, c.thor.uuid]))
    assert _lugares(c, c.volta_kombi) == [(1, 1, 1)]


@pytest.mark.django_db
def test_com_dois_por_confirmar_a_mensagem_diz_os_dois(cena, client):
    c = cena
    p_bidu = adicionar_pet(c.volta_kombi, c.bidu)
    c.relogio.momento = as_(16, 6)
    _tirar(c, client, c.p_volta)
    _tirar(c, client, p_bidu)
    assert "Falta confirmar que Thor e Bidu não estão no carro" in _cartao(c, client, c.volta_kombi)
    _confirmar(c, client, c.volta_kombi, c.thor)
    assert "Falta confirmar que Bidu não está no carro" in _desfazer(c, client, c.volta_kombi)


@pytest.mark.django_db
def test_o_pet_remarcado_para_outro_dia_segue_no_alerta_com_a_nova_data(cena, client):
    """A162: remarcado, ele não espera outra volta de hoje. O alerta continua (o pet pode
    estar no carro), e o texto diz a nova data nas duas telas."""
    c = cena
    c.relogio.momento = as_(8)
    for parada in (c.p_thor, c.p_mel, c.p_volta):
        _tirar(c, client, parada)
    sem_volta = "O pet shop ainda não escolheu outra volta"

    def no_motorista():
        client.force_login(_operador(c).user)
        html = client.get(reverse("motorista_viagem", args=[c.volta_kombi.uuid])).content.decode()
        return html.split('data-mudou-de-volta="Thor"')[1].split("</form>")[0]

    assert sem_volta in no_motorista() and "remarcado" not in no_motorista()  # controle
    assert ESPERANDO in _cartao(c, client, c.volta_kombi)

    c.thor.reserva.agendamentos.update(status="AGENDADO")  # só remarca com o Pix confirmado
    quinta = DIA + datetime.timedelta(days=3)
    criar_regra_disponibilidade(c.f, DiaSemana.QUINTA, datetime.time(9), datetime.time(18))
    movimentos = [
        MovimentoFixo(c.thor, as_(14, dia=quinta), c.a.profissional_a),
        MovimentoFixo(c.mel, as_(14, dia=quinta), c.a.profissional_a2),
    ]
    remarcar(
        c.thor.reserva, movimentos, ator_user=c.a.cliente.user, ator_tipo=AtorTipo.CLIENTE, origem=Origem.CLIENTE
    )
    alerta = no_motorista()
    assert "O atendimento de Thor foi remarcado para 24/09." in alerta
    assert "Falta confirmar que Thor não está no carro." in alerta and "Vi, não está no carro" in alerta
    assert sem_volta not in alerta
    cartao = _cartao(c, client, c.volta_kombi)
    assert "Atendimento remarcado para 24/09." in cartao
    assert "Falta o motorista confirmar que Thor não está no carro." in cartao
    assert ESPERANDO not in cartao

    # O resto não muda: segura o lugar e a viagem não se desfaz, até alguém confirmar.
    assert _lugares(c, c.volta_kombi) == [(1, 1, 1)]
    assert "Falta confirmar que Thor não está no carro" in _desfazer(c, client, c.volta_kombi)
    _confirmar(c, client, c.volta_kombi, c.thor)
    assert _lugares(c, c.volta_kombi) == [(0, 0, 0)]
    assert "Viagem desfeita." in _desfazer(c, client, c.volta_kombi)


# ─── O que sobrou do G159: a parada com dois desfechos, a agenda e a montagem ((n), (r) e (q)) ───


def _thor_na_segunda_tentativa_com_a_lua(c):
    """O Thor já estava na nova tentativa quando a Lua, da mesma casa, entrou na rota. O
    motorista chegou às 16h45 e espera os dois. Devolve `(operador, parada do Thor)`."""
    op = _operador(c)
    nova_do_thor = _ninguem_em_casa(c, op, c.p_volta, 16)
    lua = criar_agendamento(
        c.a, inicio=as_(10), fim=as_(11), reserva=c.thor.reserva, pet=_pet(c.a.cliente, "Lua"),
        profissional=c.a.profissional_a2,
    )
    adicionar_pet(c.volta_kombi, lua)
    marcar_a_caminho(op, nova_do_thor.uuid, momento=as_(16, 40))
    marcar_cheguei(op, nova_do_thor.uuid, momento=as_(16, 45))
    c.relogio.momento = as_(17, 0)
    return op, nova_do_thor


def _tela_do_motorista(client, op, viagem):
    client.force_login(op.user)
    return client.get(reverse("motorista_viagem", args=[viagem.uuid])).content.decode()


@pytest.mark.django_db
def test_a_parada_marcada_diz_ao_motorista_o_desfecho_de_cada_pet(cena, client):
    """G159 (n): só o Thor volta para a loja. A Lua ainda tem a nova tentativa."""
    c = cena
    op, nova_do_thor = _thor_na_segunda_tentativa_com_a_lua(c)
    marcar_ninguem_em_casa(op, nova_do_thor.uuid, momento=as_(17, 0))
    html = _tela_do_motorista(client, op, c.volta_kombi)
    assert "Ninguém em casa de novo · Thor volta com você para a loja" in html
    assert "Ninguém em casa · Lua: tentar de novo no fim" in html
    assert "Thor e Lua volta" not in html


@pytest.mark.django_db
def test_esperando_os_dois_a_tela_diz_quem_volta_para_a_rota_e_quem_vai_para_a_loja(cena, client):
    """G159 (n), antes do toque: dizia que o Thor também voltava para o fim da rota."""
    c = cena
    op, _ = _thor_na_segunda_tentativa_com_a_lua(c)
    html = _tela_do_motorista(client, op, c.volta_kombi)
    assert "Esperando há 15 min" in html  # controle
    assert "Lua volta para o fim da rota" in html and "Thor volta com você para a loja" in html
    assert "Thor e Lua volta para o fim da rota" not in html


@pytest.mark.django_db
def test_a_agenda_do_dia_separa_o_remarcado_de_quem_mudou_de_volta(cena, client):
    """G159 (r): o Thor foi para outro dia. *"Mudou de volta"* é só do Bidu."""
    c = cena
    Profissional.objects.filter(pk=c.volta_kombi.motorista_id).update(atende=True)
    p_bidu = adicionar_pet(c.volta_kombi, c.bidu)
    c.relogio.momento = as_(15, 50)

    def na_agenda():
        client.force_login(c.a.membro_dono_a.user)
        html = client.get(reverse("agenda_do_dia") + f"?dia={DIA}").content.decode()
        return html.split(f'data-viagem-na-agenda="{c.volta_kombi.uuid}"')[1].split("</article>")[0]

    _tirar(c, client, c.p_volta)
    assert "1 mudou de volta" in na_agenda() and "remarcado" not in na_agenda()  # controle
    outro_dia = DIA + datetime.timedelta(days=3)
    type(c.thor).objects.filter(pk=c.thor.pk).update(inicio=as_(14, dia=outro_dia), fim=as_(15, dia=outro_dia))
    assert "1 remarcado para outro dia, falta o motorista confirmar" in na_agenda()
    assert "de volta, esperando" not in na_agenda()
    _tirar(c, client, p_bidu)
    assert "1 remarcado para outro dia" in na_agenda() and "1 mudou de volta" in na_agenda()
    assert "Kombi · 2 pets<" in na_agenda()  # os dois seguram o lugar


@pytest.mark.django_db
def test_montagem_lida_no_meio_do_tirar_nao_mostra_o_pet_duas_vezes(cena, monkeypatch):
    """G159 (q): o *"Tirar"* entra entre a leitura das paradas e a dos alertas."""
    from agendamentos.services import montagem_taxi_dog
    from agendamentos.services.motorista_taxi_dog import tirar_pet_da_viagem

    c = cena
    c.relogio.momento = as_(15, 50)
    ler = montagem_taxi_dog.esperando_confirmacao

    def com_o_tirar_no_meio(membro, viagens):
        if ParadaTaxiDog.objects.filter(pk=c.p_volta.pk).exists():
            tirar_pet_da_viagem(c.a.membro_dono_a, c.p_volta)
        return ler(membro, viagens)

    monkeypatch.setattr(montagem_taxi_dog, "esperando_confirmacao", com_o_tirar_no_meio)

    def volta():
        tela = montagem_do_dia(c.a.membro_dono_a, c.f, DIA)
        [v] = [v for v in tela.viagens if v.uuid == str(c.volta_kombi.uuid)]
        return [p.pet for p in v.pets] + [m.pet for m in v.esperando], v.ocupados, v.pode_desfazer

    assert volta() == (["Thor"], 1, False)
    assert volta() == (["Thor"], 1, False)  # recarregada: agora só no alerta


def _volta_com_alerta(c, fornecedor, dono, nome):
    """Uma volta de hoje de outra unidade, com um pet que o dono dela tirou."""
    from agendamentos.services.motorista_taxi_dog import tirar_pet_da_viagem

    Fornecedor.objects.filter(pk=fornecedor.pk).update(
        taxi_dog_modo=Fornecedor.TaxiDogModo.INCLUSO, deslocamento_medio_minutos=20
    )
    fornecedor.refresh_from_db()
    reserva = Reserva.objects.create(
        fornecedor=fornecedor, cliente=c.a.cliente, taxi_dog=True, taxi_dog_valor_centavos=0,
        **_snapshot(c.a.regiao, "ap 82"),
    )
    pet = criar_agendamento(
        c.a, as_(9), as_(10), reserva=reserva, pet=_pet(c.a.cliente, nome),
        profissional=Profissional.objects.create(fornecedor=fornecedor, nome="Caio", atende=True),
    )
    volta = criar_viagem(
        fornecedor=fornecedor,
        veiculo=Veiculo.objects.create(fornecedor=fornecedor, apelido=f"Carro {nome}", placa="CCC3C33", capacidade_pets=3),
        motorista=Profissional.objects.create(fornecedor=fornecedor, nome="Ivo", dirige=True),
        data=DIA, sentido=SentidoViagem.VOLTA, janela_inicio=as_(16), janela_fim=as_(16, 30),
    )
    tirar_pet_da_viagem(dono, adicionar_pet(volta, pet))
    return volta, pet


@pytest.mark.django_db
@pytest.mark.parametrize("de_quem", ["outra_empresa", "outra_unidade"])
def test_a_pendencia_de_uma_unidade_nao_aparece_nem_segura_a_volta_de_outra(cena, client, de_quem):
    """G159 (q): as duas unidades têm um alerta no mesmo dia, e cada uma só vê o seu."""
    from agendamentos.services.motorista_taxi_dog import PassoTaxiDog, esperando_confirmacao, esperando_na_viagem

    c = cena
    c.relogio.momento = as_(15, 50)
    if de_quem == "outra_empresa":
        outra, dono = c.a.fornecedor_b_fixo, c.a.membro_dono_b
    else:
        dono = c.a.membro_dono_a
        outra = Fornecedor.objects.create(
            status=Fornecedor.Status.APROVADO, empresa=c.a.empresa_a, nome="A Fixo 2", tipo=Fornecedor.Tipo.FIXO,
            endereco_cep="09000000", endereco_logradouro="Rua Teste", endereco_numero="2",
        )
    volta_dela, rex = _volta_com_alerta(c, outra, dono, "Rex")
    if de_quem == "outra_empresa":
        # Nem um evento da outra empresa que cita a NOSSA volta entra: quem filtra é a empresa
        # do evento, não só a viagem citada. (O dono das duas unidades alcança as duas.)
        AgendamentoEvento.objects.create(
            agendamento=rex, tipo=TipoEvento.PASSO_TAXI_DOG, ator_tipo=AtorTipo.FORNECEDOR, origem=Origem.FORNECEDOR,
            dados={"passo": PassoTaxiDog.SAIU_DA_VOLTA, "viagem": str(c.volta_kombi.uuid), "sentido": "VOLTA"},
        )

    def nomes(mudancas):
        return [m.pet for m in mudancas]

    assert nomes(esperando_na_viagem(volta_dela)) == ["Rex"]  # controle: o alerta de lá existe
    assert esperando_na_viagem(c.volta_kombi) == []
    operador = _operador(c)  # preso à unidade A
    assert volta_dela.pk not in esperando_confirmacao(operador, [c.volta_kombi, volta_dela])
    assert c.volta_kombi.pk not in esperando_confirmacao(operador, [c.volta_kombi])
    assert "Rex" not in _cartao(c, client, c.volta_kombi) and pets_na_viagem(c.volta_kombi) == 1

    _tirar(c, client, c.p_volta)
    assert nomes(esperando_na_viagem(c.volta_kombi)) == ["Thor"]
    assert nomes(esperando_na_viagem(volta_dela)) == ["Rex"]
    # Ninguém da nossa unidade confirma o de lá.
    client.force_login(operador.user)
    assert client.post(reverse("motorista_mudanca_vista", args=[volta_dela.uuid, rex.uuid])).status_code == 404
    assert nomes(esperando_na_viagem(volta_dela)) == ["Rex"]
    # Confirmado o nosso, a nossa volta se desfaz, com o de lá ainda por confirmar.
    _confirmar(c, client, c.volta_kombi, c.thor)
    assert "Viagem desfeita." in _desfazer(c, client, c.volta_kombi)
    assert nomes(esperando_na_viagem(volta_dela)) == ["Rex"]


@pytest.mark.django_db(transaction=True, serialized_rollback=True)
def test_tirar_e_desfazer_viagem_em_duas_abas_nao_perdem_o_alerta(cena):
    """G159 (q): uma aba tira o Thor e ainda não gravou; a outra desfaz a viagem."""
    from django.db import transaction

    from agendamentos.services.motorista_taxi_dog import esperando_na_viagem, tirar_pet_da_viagem
    from agendamentos.services.taxi_dog import MENSAGEM_VIAGEM_COM_PARADA, desfazer_viagem
    from tests.apoio_agenda import em_thread

    c = cena
    c.relogio.momento = as_(15, 50)
    resultado = {}
    with transaction.atomic():
        tirar_pet_da_viagem(c.a.membro_dono_a, c.p_volta)
        aba = em_thread(lambda: desfazer_viagem(c.volta_kombi), resultado, "antes")
        aba.join(timeout=10)
        assert not aba.is_alive()
    assert isinstance(resultado["antes"], ValidationError), resultado
    assert MENSAGEM_VIAGEM_COM_PARADA in resultado["antes"].messages
    em_thread(lambda: desfazer_viagem(c.volta_kombi), resultado, "depois").join(timeout=10)
    assert isinstance(resultado["depois"], ValidationError), resultado
    assert "Falta confirmar que Thor" in resultado["depois"].messages[0]
    assert [m.pet for m in esperando_na_viagem(c.volta_kombi)] == ["Thor"]


@pytest.mark.django_db
def test_o_tirar_que_grava_entre_as_duas_conferencias_do_desfazer_nao_passa(cena, monkeypatch):
    """G159 (q): o `desfazer_viagem` confere a parada ANTES do alerta. Ao contrário, o
    *"Tirar"* gravado entre as duas leituras apagaria a viagem com o alerta dela."""
    from agendamentos.services import taxi_dog
    from agendamentos.services.motorista_taxi_dog import tirar_pet_da_viagem

    c = cena
    c.relogio.momento = as_(15, 50)
    ler = taxi_dog._esperando

    def e_o_tirar_grava_logo_depois(viagem):
        lido = ler(viagem)
        if ParadaTaxiDog.objects.filter(pk=c.p_volta.pk).exists():
            tirar_pet_da_viagem(c.a.membro_dono_a, c.p_volta)
        return lido

    monkeypatch.setattr(taxi_dog, "_esperando", e_o_tirar_grava_logo_depois)
    with pytest.raises(ValidationError):
        taxi_dog.desfazer_viagem(c.volta_kombi)
    assert type(c.volta_kombi).objects.filter(pk=c.volta_kombi.pk).exists()


# ─── A volta que esperava um pet que saiu da agenda (G159 (p)) ───


def _sai_da_agenda(pet, status="CANCELADO"):
    """Sai de verdade, com o evento: a hora da saída é a do relógio da cena."""
    from agendamentos.services.eventos import transicionar

    pet.refresh_from_db()
    transicionar(pet, status, ator_user=None, ator_tipo=AtorTipo.SISTEMA, origem=Origem.SISTEMA)


def _fechar_o_dia(c):
    from agendamentos.services import fechamento

    lista = fechamento.atingidos(c.f, DIA)
    fechamento.fechar_o_dia(
        c.a.membro_dono_a, c.f, DIA, motivo="SAUDE", vistos=lista.uuids, devolver_visto=lista.devolver_centavos
    )


def _falecimento(c):
    from agendamentos.services.pet_que_faleceu import informar_falecimento

    informar_falecimento(c.thor.pet, ator_user=c.a.cliente.user, cancelar_tambem=[c.mel.uuid])


def _problema_nosso(c):
    from agendamentos.services.busca_nao_realizada import problema_nosso

    problema_nosso(c.a.membro_dono_a, c.p_thor.uuid, "PROBLEMA_NO_VEICULO")


def _busca_marcada(c):
    """A busca não realizada, marcada às 13h15 com as quatro provas."""
    from agendamentos.models import ResultadoContato
    from agendamentos.services import busca_nao_realizada as busca_srv
    from agendamentos.services.taxi_dog import registrar_tentativa_contato, responder_tentativa_contato

    dono = c.a.membro_dono_a
    marcar_a_caminho(dono, c.p_thor.uuid)
    motor.varrer(c.relogio.momento)
    c.relogio.momento = as_(13)
    marcar_cheguei(dono, c.p_thor.uuid)
    responder_tentativa_contato(registrar_tentativa_contato(c.p_thor), ResultadoContato.NAO_ATENDEU)
    c.relogio.momento = as_(13, 15)
    return busca_srv.marcar_busca_nao_realizada(dono, c.p_thor.uuid)


def _remarcar_sem_taxi_dog(c):
    from agendamentos.services import busca_nao_realizada as busca_srv
    from agendamentos.services.remarcar_pelo_tutor import opcoes

    busca = _busca_marcada(c)
    c.thor.reserva.refresh_from_db()
    criar_regra_disponibilidade(c.f, DiaSemana.QUINTA, datetime.time(9), datetime.time(18))
    livres = opcoes(c.thor.reserva, sem_taxi_dog=True)
    busca_srv.remarcar_sem_taxi_dog(c.a.cliente, busca.uuid, livres[0][0])


def _remarcar_com_taxi_dog(c):
    from agendamentos.services import busca_nao_realizada as busca_srv

    busca_srv.remarcar_com_taxi_dog(c.a.cliente, _busca_marcada(c).uuid)


def _expirar_o_pix(c):
    from agendamentos.services.expiracao_pix import expirar_pix_vencidos

    c.relogio.momento += datetime.timedelta(minutes=1)
    _sem_pix(c, c.relogio.momento)
    assert len(expirar_pix_vencidos()) == 2


def _falta_de_pagamento(c):
    from agendamentos.services.pix_do_fornecedor import cancelar_por_falta_de_pagamento

    _sem_pix(c, c.relogio.momento + datetime.timedelta(minutes=5))
    cancelar_por_falta_de_pagamento(c.a.membro_dono_a, c.thor.reserva.uuid)


def _sem_pix(c, expira_em):
    c.thor.reserva.agendamentos.update(status="AGUARDANDO_PAGAMENTO")
    Reserva.objects.filter(pk=c.thor.reserva_id).update(pix_expira_em=expira_em)


def _pedido_de_remarcacao(c):
    from agendamentos.models import PedidoRemarcacao
    from agendamentos.services.pedido_remarcacao import cancelar_pelo_pedido, pedir_remarcacao

    pedido = pedir_remarcacao(
        c.thor.reserva_id, c.thor.inicio, pedido_por=c.a.membro_dono_a.user,
        alcance=PedidoRemarcacao.Alcance.PARA_SEMPRE, mudanca="mudou o horário",
    )
    cancelar_pelo_pedido(pedido, ator_user=c.a.cliente.user)


def _cancelamento_do_tutor(c):
    from agendamentos.services.cancelamento import cancelar

    cancelar(c.thor.reserva, None, ator_user=c.a.cliente.user)


CAMINHOS = [
    _fechar_o_dia, _falecimento, _problema_nosso, _remarcar_sem_taxi_dog, _pedido_de_remarcacao, _cancelamento_do_tutor,
    _remarcar_com_taxi_dog, _expirar_o_pix, _falta_de_pagamento,
]


def _existe(viagem):
    return type(viagem).objects.filter(pk=viagem.pk).exists()


@pytest.mark.django_db
@pytest.mark.parametrize("no_carro", [False, True], ids=["desfaz", "mantem"])
@pytest.mark.parametrize("caminho", CAMINHOS, ids=lambda f: f.__name__.strip("_"))
def test_a_volta_so_se_desfaz_sozinha_se_o_pet_nao_esta_no_carro(cena, client, caminho, no_carro):
    """O Thor foi tirado da volta e sai da agenda. Com o *"A caminho"* da volta ele já
    estava com o motorista: a volta e o alerta ficam até alguém confirmar."""
    c = cena
    c.thor.reserva.agendamentos.update(status="AGENDADO")
    c.thor.refresh_from_db()
    op = _operador(c)
    if no_carro:
        marcar_a_caminho(op, c.p_volta.uuid)
    _tirar(c, client, c.p_volta)
    if caminho in (_pedido_de_remarcacao, _cancelamento_do_tutor):  # com o pet numa ida, o tutor não cancela
        _tirar(c, client, c.p_thor)
        _tirar(c, client, c.p_mel)
    assert _mudou(op, c.volta_kombi) == [("Thor", None)]  # controle

    if caminho is _problema_nosso and no_carro:  # G159 (u): com o pet na volta, nem cancela
        with pytest.raises(BuscaRecusada, match="já está com o pet"):
            caminho(c)
        assert _existe(c.volta_kombi) and _mudou(op, c.volta_kombi) == [("Thor", None)]
        return
    caminho(c)
    c.thor.refresh_from_db()
    assert c.thor.status in ("CANCELADO", "EXPIRADO") or c.thor.reserva.taxi_dog_encerrado_em  # controle: saiu mesmo
    assert _existe(c.volta_kombi) is no_carro
    if no_carro:
        assert _mudou(op, c.volta_kombi) == [("Thor", None)]
        assert "Falta confirmar que Thor" in _desfazer(c, client, c.volta_kombi)
        _confirmar(c, client, c.volta_kombi, c.thor)
        assert _mudou(op, c.volta_kombi) == []
        assert "Viagem desfeita." in _desfazer(c, client, c.volta_kombi)


@pytest.mark.django_db
@pytest.mark.parametrize("registro", ["com_o_pet_na_ida", "chegou_na_loja"])
def test_o_falecimento_do_pet_que_ja_foi_buscado_mantem_a_volta_e_o_alerta(cena, client, registro):
    """Este caminho não olha se o pet já está com o pet shop: o alerta sumia."""
    c = cena
    c.thor.reserva.agendamentos.update(status="AGENDADO")
    op = _operador(c)
    if registro == "com_o_pet_na_ida":
        for toque in (marcar_a_caminho, marcar_cheguei, marcar_saida):
            toque(op, c.p_thor.uuid)
    else:
        type(c.thor).objects.filter(pk=c.thor.pk).update(chegada_real=as_(12, 50))
    c.relogio.momento = as_(13, 30)
    _tirar(c, client, c.p_volta)
    _falecimento(c)
    assert _existe(c.volta_kombi) and _mudou(op, c.volta_kombi) == [("Thor", None)]
    assert _lugares(c, c.volta_kombi) == [(1, 1, 1)]


@pytest.mark.django_db
def test_o_pet_ainda_na_volta_que_sai_da_agenda_ja_buscado_vira_alerta(cena, client, caplog):
    """Sem o *"Tirar"* antes: a rede apagava a parada e a viagem, sem avisar o motorista."""
    c = cena
    c.thor.reserva.agendamentos.update(status="AGENDADO")
    op = _operador(c)
    for toque in (marcar_a_caminho, marcar_cheguei, marcar_saida):
        toque(op, c.p_thor.uuid)
    _falecimento(c)
    assert not ParadaTaxiDog.objects.filter(pk=c.p_volta.pk).exists()
    assert _existe(c.volta_kombi) and _mudou(op, c.volta_kombi) == [("Thor", None)]


@pytest.mark.django_db
def test_o_pet_ainda_na_volta_que_sai_da_agenda_sem_ser_buscado_desfaz_a_viagem(cena, client):
    c = cena
    c.thor.reserva.agendamentos.update(status="AGENDADO")
    _falecimento(c)
    assert not _existe(c.volta_kombi)


@pytest.mark.django_db
def test_sem_registro_nenhum_o_horario_combinado_decide(cena, client):
    """Passado o horário, alguém pode ter esquecido de tocar: o alerta fica. Vale a hora em
    que o pet SAIU da agenda, não a de quem abre a tela depois."""
    c = cena
    op = _operador(c)
    adicionar_pet(c.volta_kombi, c.bidu)  # a volta não fica vazia
    p_nina = adicionar_pet(c.volta_kombi, c.nina)
    c.relogio.momento = as_(13, 59)
    _tirar(c, client, c.p_volta)
    _tirar(c, client, p_nina)
    _sai_da_agenda(c.thor)
    assert _mudou(op, c.volta_kombi) == [("Nina", None)]
    c.relogio.momento = as_(15, 0)  # a hora da Nina, em ponto
    assert _mudou(op, c.volta_kombi) == [("Nina", None)]  # o do Thor não volta
    _sai_da_agenda(c.nina)
    assert _mudou(op, c.volta_kombi) == [("Nina", None)]


@pytest.mark.django_db
def test_o_nao_comparecimento_diz_que_o_pet_nunca_veio(cena, client):
    """É sempre depois do horário, e é o pet shop dizendo que o pet não veio."""
    c = cena
    op = _operador(c)
    type(c.thor).objects.filter(pk=c.thor.pk).update(status="AGENDADO")
    c.relogio.momento = as_(15, 20)
    _tirar(c, client, c.p_volta)
    assert _mudou(op, c.volta_kombi) == [("Thor", None)]  # controle
    _sai_da_agenda(c.thor, "NAO_COMPARECEU")
    assert _mudou(op, c.volta_kombi) == []


@pytest.mark.django_db
def test_a_volta_ja_confirmada_e_vazia_nao_se_desfaz_quando_o_pet_sai(cena, client):
    """Ela já não esperava o Thor: ficou vazia porque o dono quis."""
    c = cena
    c.thor.reserva.agendamentos.update(status="AGENDADO")
    _tirar(c, client, c.p_volta)
    c.relogio.momento = as_(12, 55)
    _confirmar(c, client, c.volta_kombi, c.thor)
    _falecimento(c)
    assert _existe(c.volta_kombi)


@pytest.mark.django_db
def test_as_telas_dizem_que_o_pet_nao_vai_mais_de_taxi_dog(cena, client):
    c = cena
    c.thor.reserva.agendamentos.update(status="AGENDADO")
    Profissional.objects.filter(pk=c.volta_kombi.motorista_id).update(atende=True)
    op = _operador(c)
    marcar_a_caminho(op, c.p_volta.uuid)
    _tirar(c, client, c.p_volta)
    _falecimento(c)
    html = _tela_do_motorista(client, op, c.volta_kombi)
    assert "Thor não vai mais de taxi dog. Falta confirmar que Thor não está no carro." in html
    assert "ainda não escolheu outra volta" not in html
    cartao = _cartao(c, client, c.volta_kombi)
    assert "Não vai mais de taxi dog. Falta o motorista confirmar que Thor não está no carro." in cartao
    assert ESPERANDO not in cartao
    agenda = client.get(reverse("agenda_do_dia") + f"?dia={DIA}").content.decode()
    assert "1 não vai mais de taxi dog, falta o motorista confirmar" in agenda
    assert "mudou de volta" not in agenda


# ─── O pet que sai da agenda com parada ainda na volta (revisão de 30/12/2026) ───


def _thor_na_porta(c, op):
    """Na volta, o motorista tocou "A caminho" e "Cheguei". Os pets são das 21h: ainda dá para cancelar."""
    c.thor.reserva.agendamentos.update(status="AGENDADO", inicio=as_(21), fim=as_(22))
    c.thor.refresh_from_db()
    marcar_a_caminho(op, c.p_volta.uuid, momento=as_(16, 5))
    marcar_cheguei(op, c.p_volta.uuid, momento=as_(16, 10))
    c.relogio.momento = as_(16, 12)


@pytest.mark.django_db
@pytest.mark.parametrize("ate_onde", ["cheguei", "ninguem_em_casa", "ninguem_duas_vezes"])
def test_o_pet_na_porta_que_sai_da_agenda_segue_no_alerta_ate_confirmar(cena, client, ate_onde):
    """A parada com "Cheguei" é prova e não sai do banco. O pet sumia da tela sem alerta."""
    c = cena
    op = _operador(c)
    _thor_na_porta(c, op)
    if ate_onde != "cheguei":
        c.relogio.momento = as_(16, 30)
        marcar_ninguem_em_casa(op, c.p_volta.uuid)
    if ate_onde == "ninguem_duas_vezes":
        _, nova = _paradas_do_thor(c)
        marcar_a_caminho(op, nova.uuid, momento=as_(16, 40))
        marcar_cheguei(op, nova.uuid, momento=as_(16, 45))
        c.relogio.momento = as_(17, 5)
        marcar_ninguem_em_casa(op, nova.uuid)
    assert _mudou(op, c.volta_kombi) == [] and _lugares(c, c.volta_kombi) == [(1, 1, 1)]  # controle

    _falecimento(c)
    assert _mudou(op, c.volta_kombi) == [("Thor", None)]
    assert _lugares(c, c.volta_kombi) == [(1, 1, 1)]
    cartao = _cartao(c, client, c.volta_kombi)
    assert "Não vai mais de taxi dog." in cartao and cartao.count(">Thor<") == 1
    _confirmar(c, client, c.volta_kombi, c.thor)
    assert _mudou(op, c.volta_kombi) == [] and _lugares(c, c.volta_kombi) == [(0, 0, 0)]


@pytest.mark.django_db
def test_o_pet_entregue_na_volta_que_sai_da_agenda_nao_vira_alerta(cena, client):
    c = cena
    op = _operador(c)
    _thor_na_porta(c, op)
    marcar_saida(op, c.p_volta.uuid)
    _falecimento(c)
    assert _mudou(op, c.volta_kombi) == [] and _lugares(c, c.volta_kombi) == [(0, 0, 0)]


@pytest.mark.django_db
def test_ninguem_em_casa_e_posto_em_outra_volta_sai_da_agenda_e_segue_nas_duas(cena, client):
    """Ele pode estar em qualquer uma: cada volta pede a sua confirmação."""
    c = cena
    op = _operador(c)
    segunda = _segunda_volta(c)
    _thor_na_porta(c, op)
    c.relogio.momento = as_(16, 30)
    marcar_ninguem_em_casa(op, c.p_volta.uuid)
    _tirar(c, client, _paradas_do_thor(c)[-1])
    adicionar_pet(segunda, c.thor)
    c.relogio.momento = as_(16, 40)
    _falecimento(c)
    assert _mudou(op, c.volta_kombi) == _mudou(op, segunda) == [("Thor", None)]
    assert _lugares(c, c.volta_kombi, segunda) == [(1, 1, 1), (1, 1, 1)]
    assert "Não vai mais de taxi dog." in _cartao(c, client, c.volta_kombi)
    c.relogio.momento = as_(16, 45)
    _confirmar(c, client, c.volta_kombi, c.thor)
    assert _lugares(c, c.volta_kombi, segunda) == [(0, 0, 0), (1, 1, 1)]


@pytest.mark.django_db
@pytest.mark.parametrize("hora, fica", [(13, False), (15, True)], ids=["antes_das_14h", "depois_das_14h"])
def test_remarcado_para_outro_dia_e_cancelado_depois_conta_o_horario_de_hoje(cena, client, hora, fica):
    """Era das 14h, sem registro nenhum. Depois dessa hora o cancelamento não diz nada novo sobre o carro."""
    c = cena
    op = _operador(c)
    c.thor.reserva.agendamentos.update(status="AGENDADO")
    for parada in (c.p_thor, c.p_mel, c.p_volta):
        _tirar(c, client, parada)
    quinta = DIA + datetime.timedelta(days=3)
    criar_regra_disponibilidade(c.f, DiaSemana.QUINTA, datetime.time(9), datetime.time(18))
    for pet in (c.thor, c.mel):
        pet.refresh_from_db()
    movimentos = [
        MovimentoFixo(c.thor, as_(14, dia=quinta), c.a.profissional_a),
        MovimentoFixo(c.mel, as_(14, dia=quinta), c.a.profissional_a2),
    ]
    remarcar(
        c.thor.reserva, movimentos, ator_user=c.a.cliente.user, ator_tipo=AtorTipo.CLIENTE, origem=Origem.CLIENTE
    )
    assert _mudou(op, c.volta_kombi) == [("Thor", None)]  # controle
    c.relogio.momento = as_(hora, 40)
    _cancelamento_do_tutor(c)
    assert _existe(c.volta_kombi) is fica
    if fica:
        assert _mudou(op, c.volta_kombi) == [("Thor", None)]


@pytest.mark.django_db
def test_o_chegou_de_depois_do_remarcar_sem_taxi_dog_nao_traz_o_alerta_de_volta(cena, client):
    """Remarcado para mais tarde, o tutor levou o Thor à loja: ele nunca esteve no carro."""
    c = cena
    op = _operador(c)
    c.thor.reserva.agendamentos.update(status="AGENDADO")
    adicionar_pet(c.volta_kombi, c.bidu)  # a volta segue, por causa do Bidu
    _tirar(c, client, c.p_volta)
    Reserva.objects.filter(pk=c.thor.reserva_id).update(taxi_dog_encerrado_em=as_(13, 15))
    pet = type(c.thor).objects.filter(pk=c.thor.pk)
    pet.update(chegada_real=as_(13, 10))
    assert _mudou(op, c.volta_kombi) == [("Thor", None)]  # controle: chegou antes de encerrar
    pet.update(chegada_real=as_(15, 0))
    assert _mudou(op, c.volta_kombi) == []


@pytest.mark.django_db
def test_remarcou_sem_taxi_dog_para_outro_dia_a_frase_e_a_da_nova_data(cena, client):
    c = cena
    c.thor.reserva.agendamentos.update(status="AGENDADO")
    Profissional.objects.filter(pk=c.volta_kombi.motorista_id).update(atende=True)
    op = _operador(c)
    marcar_a_caminho(op, c.p_volta.uuid)
    _tirar(c, client, c.p_volta)
    _remarcar_sem_taxi_dog(c)
    c.thor.refresh_from_db()
    assert c.thor.inicio >= as_(0, dia=DIA + datetime.timedelta(days=1))  # controle
    assert "foi remarcado para" in _tela_do_motorista(client, op, c.volta_kombi)
    cartao = _cartao(c, client, c.volta_kombi)
    assert "Atendimento remarcado para" in cartao and "Não vai mais" not in cartao
    agenda = client.get(reverse("agenda_do_dia") + f"?dia={DIA}").content.decode()
    assert "1 remarcado para outro dia" in agenda
    assert "mais de taxi dog" not in agenda and "de volta, esperando" not in agenda


@pytest.mark.django_db
def test_a_volta_de_ontem_nunca_confirmada_nao_se_desfaz_hoje(cena, client):
    c = cena
    c.thor.reserva.agendamentos.update(status="AGENDADO")
    _tirar(c, client, c.p_volta)
    c.relogio.momento = as_(9, dia=DIA + datetime.timedelta(days=1))
    _sai_da_agenda(c.thor)
    tirar_das_viagens([c.thor], depois_de="do teste")
    assert _existe(c.volta_kombi)


@pytest.mark.django_db
def test_a_falha_ao_procurar_as_voltas_nao_derruba_o_cancelamento(cena, client, monkeypatch, caplog):
    from agendamentos.services import motorista_taxi_dog

    c = cena
    c.thor.reserva.agendamentos.update(status="AGENDADO")
    for parada in (c.p_thor, c.p_mel, c.p_volta):
        _tirar(c, client, parada)

    def quebra(_):
        raise RuntimeError("quebrou")

    monkeypatch.setattr(motorista_taxi_dog, "voltas_que_esperavam", quebra)
    _cancelamento_do_tutor(c)
    c.thor.refresh_from_db()
    assert c.thor.status == "CANCELADO" and "falhou depois do cancelamento do tutor" in caplog.text


@pytest.mark.django_db(transaction=True, serialized_rollback=True)
def test_o_a_caminho_que_ganha_a_corrida_do_falecimento_deixa_o_alerta(cena):
    """t1 toca "A caminho" na volta e segura; t2 informa o falecimento e espera a parada."""
    c = cena
    c.thor.reserva.agendamentos.update(status="AGENDADO")
    op = _operador(c)
    _, de_t2 = corrida(lambda: marcar_a_caminho(op, c.p_volta.uuid), lambda: _falecimento(c))
    assert not isinstance(de_t2, Exception), de_t2
    c.thor.refresh_from_db()
    assert c.thor.status == "CANCELADO"
    assert _existe(c.volta_kombi) and _mudou(op, c.volta_kombi) == [("Thor", None)]


@pytest.mark.django_db
def test_no_remarcar_sem_taxi_dog_o_horario_combinado_nao_conta(cena, client):
    """Encerrado às 15h, depois do horário das 14h e sem registro: a busca não realizada já
    diz que o Thor não foi buscado."""
    c = cena
    op = _operador(c)
    adicionar_pet(c.volta_kombi, c.bidu)
    _tirar(c, client, c.p_volta)
    c.relogio.momento = as_(15, 10)
    assert _mudou(op, c.volta_kombi) == [("Thor", None)]  # controle
    Reserva.objects.filter(pk=c.thor.reserva_id).update(taxi_dog_encerrado_em=as_(15))
    assert _mudou(op, c.volta_kombi) == []


@pytest.mark.django_db
@pytest.mark.parametrize("dias, fica", [(0, True), (1, False)], ids=["de_hoje", "de_ontem"])
def test_so_o_registro_do_dia_da_volta_diz_que_o_pet_esta_no_carro(cena, client, dias, fica):
    c = cena
    op = _operador(c)
    c.thor.reserva.agendamentos.update(status="AGENDADO")
    adicionar_pet(c.volta_kombi, c.bidu)
    marcar_a_caminho(op, c.p_volta.uuid)
    _tirar(c, client, c.p_volta)
    _sai_da_agenda(c.thor)
    assert _mudou(op, c.volta_kombi) == [("Thor", None)]  # controle
    from agendamentos.services.motorista_taxi_dog import _podem_estar_no_carro

    podem = _podem_estar_no_carro(
        [c.thor], DIA + datetime.timedelta(days=dias), ParadaTaxiDog.objects.all(), AgendamentoEvento.objects.all()
    )
    assert (c.thor.pk in podem) is fica


# ─── Antes do piloto (31/12/2026): G159 (s), (u) e G155 (b) ───


@pytest.mark.django_db
def test_remarcar_com_taxi_dog_depois_do_horario_nao_deixa_alerta(cena, client):
    """O horário passou, mas a busca não realizada já diz que o Thor não foi buscado."""
    from agendamentos.models import BuscaNaoRealizada
    from agendamentos.services import busca_nao_realizada as busca_srv

    c = cena
    c.thor.reserva.agendamentos.update(status="AGENDADO")
    op = _operador(c)
    adicionar_pet(c.volta_kombi, c.bidu)  # a volta não fica vazia: o que se olha é o alerta
    busca = _busca_marcada(c)
    BuscaNaoRealizada.objects.filter(pk=busca.pk).update(prazo_resposta=as_(14, 30))
    _tirar(c, client, c.p_volta)
    c.relogio.momento = as_(14, 10)
    assert _mudou(op, c.volta_kombi) == [("Thor", None)]  # controle
    busca_srv.remarcar_com_taxi_dog(c.a.cliente, busca.uuid)
    assert _mudou(op, c.volta_kombi) == []


@pytest.mark.django_db
def test_problema_nosso_com_o_toque_por_engano_desfeito_pelo_motorista(cena, client):
    """O "A caminho" da volta trava o cancelamento até o motorista dizer que o pet não está
    no carro; um "A caminho" novo trava de novo."""
    c = cena
    c.thor.reserva.agendamentos.update(status="AGENDADO")
    op = _operador(c)
    marcar_a_caminho(op, c.p_volta.uuid)
    with pytest.raises(BuscaRecusada, match="já está com o pet"):
        _problema_nosso(c)
    _tirar(c, client, c.p_volta)
    c.relogio.momento = as_(12, 55)
    _confirmar(c, client, c.volta_kombi, c.thor)
    de_novo = adicionar_pet(c.volta_kombi, c.thor)
    marcar_a_caminho(op, de_novo.uuid)
    with pytest.raises(BuscaRecusada, match="já está com o pet"):
        _problema_nosso(c)
    c.relogio.momento = as_(12, 57)
    _tirar(c, client, de_novo)
    c.relogio.momento = as_(12, 58)
    _confirmar(c, client, c.volta_kombi, c.thor)
    _problema_nosso(c)
    c.thor.refresh_from_db()
    assert c.thor.status == "CANCELADO"


@pytest.mark.django_db
def test_problema_nosso_nao_vale_para_quem_ja_foi_ate_a_casa_e_voltou_para_a_loja(cena, client):
    """Na volta, ninguém em casa; o dono tirou a nova tentativa e pôs o Thor noutra volta, e o
    motorista confirmou que ele saiu do carro. Ele está na loja: não cabe devolver o Pix."""
    c = cena
    c.thor.reserva.agendamentos.update(status="AGENDADO", inicio=as_(21), fim=as_(22))
    op = _operador(c)
    marcar_a_caminho(op, c.p_volta.uuid, momento=as_(16, 5))
    marcar_cheguei(op, c.p_volta.uuid, momento=as_(16, 10))
    c.relogio.momento = as_(16, 30)
    marcar_ninguem_em_casa(op, c.p_volta.uuid)
    _tirar(c, client, ParadaTaxiDog.objects.get(viagem=c.volta_kombi, ninguem_em_casa_em=None))
    adicionar_pet(_segunda_volta(c), c.thor)
    c.relogio.momento = as_(16, 35)
    _confirmar(c, client, c.volta_kombi, c.thor)
    assert _mudou(op, c.volta_kombi) == []  # controle: confirmado
    with pytest.raises(BuscaRecusada, match="já está com o pet"):
        _problema_nosso(c)


@pytest.mark.django_db
@pytest.mark.parametrize("toque", ["a_caminho", "cheguei", "saida", "ninguem", "atraso"])
def test_a_aba_velha_nao_anda_com_o_pet_que_remarcou_sem_taxi_dog(cena, toque):
    """G155 (b): o taxi dog foi encerrado depois que a tela do motorista abriu."""
    from agendamentos.services.motorista_taxi_dog import avisar_atraso

    c = cena
    op = _operador(c)
    c.relogio.momento = as_(16, 0)
    if toque in ("cheguei", "saida", "ninguem"):
        marcar_a_caminho(op, c.p_volta.uuid)
    if toque in ("saida", "ninguem"):
        marcar_cheguei(op, c.p_volta.uuid)
    c.relogio.momento = as_(16, 20)
    Reserva.objects.filter(pk=c.thor.reserva_id).update(taxi_dog_encerrado_em=as_(16, 19))
    eventos = AgendamentoEvento.objects.count()
    with pytest.raises(ToqueRecusado):
        {
            "a_caminho": lambda: marcar_a_caminho(op, c.p_volta.uuid),
            "cheguei": lambda: marcar_cheguei(op, c.p_volta.uuid),
            "saida": lambda: marcar_saida(op, c.p_volta.uuid),
            "ninguem": lambda: marcar_ninguem_em_casa(op, c.p_volta.uuid),
            "atraso": lambda: avisar_atraso(op, c.volta_kombi.uuid, 15),
        }[toque]()
    assert AgendamentoEvento.objects.count() == eventos


@pytest.mark.django_db(transaction=True, serialized_rollback=True)
def test_o_toque_que_espera_o_encerramento_do_taxi_dog_e_recusado(cena):
    """t1 encerra o taxi dog com a viagem travada, como o *"Remarcar sem taxi dog"*; t2
    toca *"A caminho"*, espera a trava e relê a reserva."""
    from agendamentos.models import ViagemTaxiDog

    c = cena
    op = _operador(c)

    def encerrar():
        ViagemTaxiDog.objects.select_for_update().get(pk=c.ida_kombi.pk)
        Reserva.objects.filter(pk=c.thor.reserva_id).update(taxi_dog_encerrado_em=as_(12, 50))

    de_t1, de_t2 = corrida(encerrar, lambda: marcar_a_caminho(op, c.p_thor.uuid))
    assert not isinstance(de_t1, Exception), de_t1
    assert isinstance(de_t2, ToqueRecusado), de_t2
    c.p_thor.refresh_from_db()
    assert c.p_thor.a_caminho_em is None
