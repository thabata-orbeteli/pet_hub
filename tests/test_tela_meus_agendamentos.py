"""Meus agendamentos (T-016, `docs/arch/telas.md` §17.11.16 · `tutor-agendamentos.html`
A, B, B2, K) — lista e detalhe, só leitura.

O que se prova, por risco:
- **isolamento** (§16.1): o tutor só vê as próprias reservas; a de outro tutor é 404,
  igual à que não existe — nunca 403, que confirmaria que ela existe;
- **a régua de próximos × anteriores é a DATA** do atendimento, e a reserva
  cancelada (de quem quer que seja, inclusive a expirada sem Pix) fica em
  "Próximos" com o selo "Cancelada" até a data passar;
- **o prazo do cancelamento sem custo** é o combinado menos 4 h (§4.17), em hora de
  parede, e some quando já passou ou quando não há o que cancelar (§4.18);
- **"Total da reserva"**, nunca "Total pago", e a rota pelo `uuid` (regra da T-081).

O relógio é o da suíte: quarta, 16/09/2026, 9h de parede (`tests/apoio_agenda.py`).
"""

import datetime

import pytest
from django.contrib.auth import get_user_model
from django.db import connection
from django.test.utils import CaptureQueriesContext

from agendamentos.models import Agendamento, ItemAgendamento, Reserva, StatusAgendamento
from agendamentos.services.minhas_reservas import prazo_sem_custo, reserva_do_tutor, reservas_do_tutor
from catalogo.models import PrecoServico, Servico
from contas.models import PerfilCliente
from nucleo.parametros import REGISTRO, Parametro
from nucleo.tempo import fuso_parede
from pets.models import Raca
from regioes.models import Regiao
from pets.services import criar_pet
from tests.apoio_agenda import AGORA, HOJE

URL_LISTA = "/meus-agendamentos/"


def local_(dia, hora, minuto=0):
    return datetime.datetime.combine(dia, datetime.time(hora, minuto), tzinfo=fuso_parede())


def dia_(delta):
    return HOJE + datetime.timedelta(days=delta)


def _agendar(reserva, pet, inicio, *, profissional, status=StatusAgendamento.AGENDADO, valor=9000, itens=(("banho", 9000),)):
    """Um `Agendamento` de Pet Shop com os itens congelados — INSERT direto, como o
    `criar_agendamento` de `apoio_agenda`, mas com o pet e o status do teste."""
    agendamento = Agendamento.objects.create(
        reserva=reserva,
        pet=pet,
        profissional=profissional,
        inicio=inicio,
        fim=inicio + datetime.timedelta(hours=1),
        status=status,
        valor_centavos=valor,
        porte=pet.porte,
        pelagem=pet.pelagem,
        peso_kg=pet.peso_kg,
        condicoes_aplicadas=[],
        buffer_minutos=0,
    )
    for slug, preco in itens:
        servico = Servico.objects.get(slug=slug)
        ItemAgendamento.objects.create(
            agendamento=agendamento,
            servico=servico,
            nome=servico.nome,
            preco_centavos=preco,
            duracao_minutos=60,
            modo=PrecoServico.Modo.INCLUSO if preco == 0 else PrecoServico.Modo.COBRADO,
        )
    return agendamento


@pytest.fixture
def tutor(agenda, relogio, client):
    """O tutor da `agenda` logado, com uma reserva no Pet Shop da empresa A para
    segunda, 21/09, às 14h — a `reserva_a_fixo` da fixture, que nasce vazia."""
    client.force_login(agenda.cliente.user)
    _agendar(agenda.reserva_a_fixo, agenda.pet, local_(dia_(5), 14), profissional=agenda.profissional_a)
    return agenda


def _reserva(agenda, dia, hora, *, status=StatusAgendamento.AGENDADO, cliente=None, pet=None, profissional=None):
    reserva = Reserva.objects.create(fornecedor=agenda.fornecedor_a_fixo, cliente=cliente or agenda.cliente)
    _agendar(
        reserva,
        pet or agenda.pet,
        local_(dia, hora),
        profissional=profissional or agenda.profissional_a2,
        status=status,
    )
    return reserva


def _outro_tutor(agenda):
    cliente = PerfilCliente.objects.create(
        user=get_user_model().objects.create_user(username="outro_tutor"), telefone="11988887777"
    )
    pet = criar_pet(
        cliente=cliente,
        nome="Rex",
        especie="CAO",
        raca=Raca.objects.get(nome="Labrador Retriever", especie="CAO"),
        peso_kg="30.00",
        data_nascimento=datetime.date(2022, 1, 1),
    )
    return cliente, pet


def _com_endereco(reserva, regiao, *, logradouro="Rua das Flores", taxi_dog_valor=2000):
    """Taxi dog com o snapshot do endereço inteiro (CHECKs `reserva_endereco_inteiro_ou_nenhum`
    e `reserva_taxi_dog_com_valor`)."""
    reserva.taxi_dog = True
    reserva.taxi_dog_valor_centavos = taxi_dog_valor
    reserva.endereco_cep = "09000000"
    reserva.endereco_logradouro = logradouro
    reserva.endereco_numero = "120"
    reserva.endereco_complemento = ""
    reserva.endereco_bairro_texto = ""
    reserva.endereco_regiao = regiao
    reserva.save()
    return reserva


def _uuids(reservas):
    return [r.reserva.uuid for r in reservas]


# ─── 1. Isolamento (§16.1) ───


@pytest.mark.django_db
def test_reserva_de_outro_tutor_e_404_e_nao_aparece_na_lista(tutor, client):
    cliente, rex = _outro_tutor(tutor)
    alheia = _reserva(tutor, dia_(3), 10, cliente=cliente, pet=rex)

    resposta = client.get(f"{URL_LISTA}{alheia.uuid}/")
    lista = client.get(URL_LISTA)

    assert resposta.status_code == 404
    assert str(alheia.uuid) not in lista.content.decode()
    assert "Rex" not in lista.content.decode()
    assert _uuids(reservas_do_tutor(tutor.cliente)) == [tutor.reserva_a_fixo.uuid]


@pytest.mark.django_db
def test_o_endereco_de_outro_tutor_nao_aparece_em_aba_nenhuma(tutor, client):
    """O endereço guardado na reserva é o dado mais sensível (§16.3): a reserva
    alheia, com taxi dog e endereço, não vaza nem em Próximos, nem em Anteriores,
    nem no detalhe da própria reserva do tutor."""
    cliente, rex = _outro_tutor(tutor)
    alheias = [_reserva(tutor, dia_(3), 10, cliente=cliente, pet=rex), _reserva(tutor, dia_(-2), 10, cliente=cliente, pet=rex)]
    for alheia in alheias:
        _com_endereco(alheia, tutor.regiao, logradouro="Rua do Outro")
        assert client.get(f"{URL_LISTA}{alheia.uuid}/").status_code == 404

    paginas = [
        client.get(URL_LISTA).content.decode(),
        client.get(URL_LISTA, {"aba": "anteriores"}).content.decode(),
        client.get(f"{URL_LISTA}{tutor.reserva_a_fixo.uuid}/").content.decode(),
    ]

    for html in paginas:
        assert "Rua do Outro" not in html
        assert "Rex" not in html
        assert all(str(a.uuid) not in html for a in alheias)


@pytest.mark.django_db
def test_controle_a_propria_reserva_abre(tutor, client):
    resposta = client.get(f"{URL_LISTA}{tutor.reserva_a_fixo.uuid}/")

    assert resposta.status_code == 200
    assert "Thor" in resposta.content.decode()


@pytest.mark.django_db
def test_uuid_que_nao_existe_e_404_e_reserva_sem_agendamento_tambem(tutor, client):
    """A `reserva_b_fixo` da fixture é do tutor, mas vazia: não é algo que ele tenha
    marcado, então nem a lista nem o detalhe a mostram."""
    vazia = tutor.reserva_b_fixo

    assert client.get(f"{URL_LISTA}00000000-0000-0000-0000-000000000000/").status_code == 404
    assert client.get(f"{URL_LISTA}{vazia.uuid}/").status_code == 404
    assert client.get(f"{URL_LISTA}{tutor.reserva_a_fixo.pk}/").status_code == 404  # a PK nunca é rota
    assert reserva_do_tutor(tutor.cliente, vazia.uuid) is None


@pytest.mark.django_db
def test_sem_login_vai_para_o_login_e_membro_sem_perfil_de_tutor_e_403(agenda, client):
    assert client.get(URL_LISTA).status_code == 302

    client.force_login(agenda.membro_dono_a.user)
    assert client.get(URL_LISTA).status_code == 403
    assert client.get(f"{URL_LISTA}{agenda.reserva_a_fixo.uuid}/").status_code == 403


@pytest.mark.django_db
def test_a_lista_leva_ao_detalhe_pelo_uuid_nunca_pela_pk(tutor, client):
    html = client.get(URL_LISTA).content.decode()

    assert f'href="{URL_LISTA}{tutor.reserva_a_fixo.uuid}/"' in html
    assert f"{URL_LISTA}{tutor.reserva_a_fixo.pk}/" not in html


# ─── 2. Próximos × anteriores, pela data ───


@pytest.mark.django_db
def test_proximos_e_anteriores_sao_pela_data_em_ordem(tutor):
    """Hoje às 8h já passou no relógio (9h), mas a data é hoje: fica em Próximos."""
    hoje_cedo = _reserva(tutor, HOJE, 8)
    amanha = _reserva(tutor, dia_(1), 10)
    ontem = _reserva(tutor, dia_(-1), 10)
    semana_passada = _reserva(tutor, dia_(-7), 10)

    assert _uuids(reservas_do_tutor(tutor.cliente)) == [hoje_cedo.uuid, amanha.uuid, tutor.reserva_a_fixo.uuid]
    assert _uuids(reservas_do_tutor(tutor.cliente, anteriores=True)) == [ontem.uuid, semana_passada.uuid]


@pytest.mark.django_db
def test_a_virada_do_dia_e_a_de_parede_nao_a_de_greenwich(tutor):
    """Ontem às 22h de parede é hoje à 1h UTC: pela data de Greenwich cairia em
    Próximos. A régua é o dia de quem lê (§4.3)."""
    ontem_a_noite = _reserva(tutor, dia_(-1), 22)
    ultimo_minuto_de_ontem = _reserva(tutor, dia_(-1), 23, profissional=tutor.profissional_a)
    Agendamento.objects.filter(reserva=ultimo_minuto_de_ontem).update(
        inicio=local_(dia_(-1), 23, 59), fim=local_(HOJE, 0, 59)
    )
    meia_noite_de_hoje = _reserva(tutor, HOJE, 0)

    anteriores = _uuids(reservas_do_tutor(tutor.cliente, anteriores=True))
    proximos = _uuids(reservas_do_tutor(tutor.cliente))

    assert ontem_a_noite.uuid in anteriores and ontem_a_noite.uuid not in proximos
    assert ultimo_minuto_de_ontem.uuid in anteriores and ultimo_minuto_de_ontem.uuid not in proximos
    assert meia_noite_de_hoje.uuid in proximos and meia_noite_de_hoje.uuid not in anteriores


@pytest.mark.django_db
def test_aba_anteriores_na_tela(tutor, client):
    ontem = _reserva(tutor, dia_(-1), 10, status=StatusAgendamento.CONCLUIDO)

    proximos = client.get(URL_LISTA).content.decode()
    anteriores = client.get(URL_LISTA, {"aba": "anteriores"}).content.decode()
    qualquer = client.get(URL_LISTA, {"aba": "xyz"})

    assert str(ontem.uuid) not in proximos
    assert str(ontem.uuid) in anteriores
    assert "Concluído" in anteriores
    assert str(tutor.reserva_a_fixo.uuid) not in anteriores
    assert qualquer.status_code == 200  # aba desconhecida é Próximos, nunca erro


# ─── 3. Cancelada fica em Próximos até a data passar ───


@pytest.mark.django_db
@pytest.mark.parametrize("status", [StatusAgendamento.CANCELADO, StatusAgendamento.EXPIRADO])
def test_cancelada_fica_em_proximos_com_o_selo_ate_a_data_passar(tutor, client, status):
    """Vale para todo cancelamento — o status é um só, seja quem for que cancelou
    (§17.11.16) —, e a expirada sem Pix entra pela mesma regra."""
    amanha = _reserva(tutor, dia_(1), 10, status=status)
    hoje_cedo = _reserva(tutor, HOJE, 8, status=status)
    ontem = _reserva(tutor, dia_(-1), 10, status=status)

    proximos = _uuids(reservas_do_tutor(tutor.cliente))
    anteriores = _uuids(reservas_do_tutor(tutor.cliente, anteriores=True))
    html = client.get(URL_LISTA).content.decode()

    assert amanha.uuid in proximos and hoje_cedo.uuid in proximos
    assert ontem.uuid in anteriores and ontem.uuid not in proximos
    assert html.count("Cancelada") == 2
    assert "era entre 10h e 10h10" in html


@pytest.mark.django_db
def test_expirada_aparece_como_reserva_expirada_com_o_selo_cancelada(tutor, client):
    expirada = _reserva(tutor, dia_(1), 10, status=StatusAgendamento.EXPIRADO)

    lista = client.get(URL_LISTA).content.decode()
    detalhe = client.get(f"{URL_LISTA}{expirada.uuid}/").content.decode()

    assert "O Pix não foi confirmado a tempo." in lista
    assert "Reserva expirada" in detalhe
    assert "Cancelada" in detalhe
    assert "Se você já fez o Pix, fale com o A Fixo." in detalhe
    assert "Total pago" not in detalhe
    assert "Você pode cancelar sem custo" not in detalhe


@pytest.mark.django_db
def test_cancelada_pelo_pet_shop_nao_vira_expirada(tutor, client):
    """Só a expirada tem "Reserva expirada": a cancelada por outro caminho tem o selo,
    sem a frase do Pix."""
    cancelada = _reserva(tutor, dia_(1), 10, status=StatusAgendamento.CANCELADO)

    detalhe = client.get(f"{URL_LISTA}{cancelada.uuid}/").content.decode()

    assert "Seu agendamento" in detalhe and "Reserva expirada" not in detalhe
    assert "Cancelada" in detalhe
    assert "O Pix não foi confirmado" not in detalhe
    assert "Total da reserva" not in detalhe  # `tutor-agendamentos.html` K: sem valores


# ─── 4. O detalhe: prazo sem custo e o total ───


@pytest.mark.django_db
def test_detalhe_traz_o_prazo_sem_custo_quatro_horas_antes_do_combinado(tutor, client):
    """Segunda, 21/09, 14h → até segunda, 21/09, às 10h, em hora de parede."""
    html = client.get(f"{URL_LISTA}{tutor.reserva_a_fixo.uuid}/").content.decode()

    assert "Você pode cancelar sem custo até" in html
    assert "segunda, 21/09, às 10h" in html


@pytest.mark.django_db
def test_prazo_que_ja_passou_some_e_o_que_ainda_vale_fica(tutor, relogio):
    """Hoje às 13h: o prazo é 9h — o instante do relógio. Um minuto antes ainda vale;
    no instante exato, não (a tela não promete o que não vale mais, §4.18)."""
    reserva = _reserva(tutor, HOJE, 13)
    agendamentos = list(reserva.agendamentos.all())

    assert prazo_sem_custo(agendamentos) is None

    relogio.momento = local_(HOJE, 8, 59)
    assert prazo_sem_custo(agendamentos) == local_(HOJE, 9)


@pytest.mark.django_db
def test_prazo_le_as_horas_do_parametro(tutor, monkeypatch):
    monkeypatch.setitem(
        REGISTRO, "CANCELAMENTO_SEM_CUSTO_HORAS", Parametro(2, "cancelamentos.md §3", "teste")
    )

    r = reserva_do_tutor(tutor.cliente, tutor.reserva_a_fixo.uuid)

    assert r.prazo_sem_custo == local_(dia_(5), 12)


@pytest.mark.django_db
@pytest.mark.parametrize(
    "status",
    [
        StatusAgendamento.EM_ANDAMENTO,
        StatusAgendamento.CONCLUIDO,
        StatusAgendamento.NAO_COMPARECEU,
        StatusAgendamento.CANCELADO,
        StatusAgendamento.EXPIRADO,
    ],
)
def test_sem_prazo_quando_nao_ha_o_que_cancelar(tutor, status):
    reserva = _reserva(tutor, dia_(2), 15, status=status)

    assert reserva_do_tutor(tutor.cliente, reserva.uuid).prazo_sem_custo is None


@pytest.mark.django_db
def test_prazo_de_madrugada_cai_no_dia_anterior(tutor, client):
    reserva = _reserva(tutor, dia_(2), 2)  # sexta, 18/09, 2h → quinta, 17/09, 22h

    html = client.get(f"{URL_LISTA}{reserva.uuid}/").content.decode()

    assert "quinta, 17/09, às 22h" in html


@pytest.mark.django_db
def test_aguardando_pix_tambem_mostra_o_prazo_e_o_selo(tutor, client):
    reserva = _reserva(tutor, dia_(2), 15, status=StatusAgendamento.AGUARDANDO_PAGAMENTO)

    html = client.get(f"{URL_LISTA}{reserva.uuid}/").content.decode()

    assert "Aguardando Pix" in html
    assert "sexta, 18/09, às 11h" in html


@pytest.mark.django_db
def test_aguardando_pix_no_prazo_o_detalhe_leva_ao_pix(tutor, client, relogio):
    """A27 (T-067, §17.11.21 item 7): "pagar o Pix pendente" — dentro do prazo, o
    detalhe traz o bloco da "Reserva criada": valor, chave e até quando."""
    reserva = _reserva(tutor, dia_(2), 15, status=StatusAgendamento.AGUARDANDO_PAGAMENTO)
    relogio.momento = AGORA + datetime.timedelta(minutes=19)

    html = client.get(f"{URL_LISTA}{reserva.uuid}/").content.decode()

    assert "Pague com Pix" in html
    assert tutor.empresa_a.chave_pix in html and tutor.empresa_a.razao_social in html
    assert "Faça o Pix até as 9h20" in html
    assert "R$ 90,00" in html


@pytest.mark.django_db
@pytest.mark.parametrize(
    ("status", "minutos"),
    [
        (StatusAgendamento.AGUARDANDO_PAGAMENTO, 20),  # o prazo acabou, ainda sem a varredura
        (StatusAgendamento.AGENDADO, 5),
        (StatusAgendamento.EXPIRADO, 21),
    ],
)
def test_fora_do_prazo_ou_sem_pix_pendente_o_detalhe_nao_mostra_a_chave(tutor, client, relogio, status, minutos):
    reserva = _reserva(tutor, dia_(2), 15, status=status)
    relogio.momento = AGORA + datetime.timedelta(minutes=minutos)

    html = client.get(f"{URL_LISTA}{reserva.uuid}/").content.decode()

    assert "Pague com Pix" not in html
    assert tutor.empresa_a.chave_pix not in html


@pytest.mark.django_db
def test_total_da_reserva_soma_os_pets_e_o_taxi_dog_e_nunca_diz_total_pago(tutor, client):
    _com_endereco(tutor.reserva_a_fixo, tutor.regiao)

    html = client.get(f"{URL_LISTA}{tutor.reserva_a_fixo.uuid}/").content.decode()

    assert "Total da reserva" in html
    assert "R$ 110,00" in html  # 90 do banho + 20 do taxi dog
    assert "R$ 20,00" in html
    assert "Rua das Flores, 120 · Cidade Teste" in html
    assert "Total pago" not in html


@pytest.mark.django_db
def test_taxi_dog_incluso_diz_incluso_e_nao_soma(tutor, client):
    """0 é incluso: "Incluso", nunca "R$ 0,00" (§4.18), e o total é só o dos pets."""
    _com_endereco(tutor.reserva_a_fixo, tutor.regiao, taxi_dog_valor=0)

    html = client.get(f"{URL_LISTA}{tutor.reserva_a_fixo.uuid}/").content.decode()

    assert "Incluso" in html
    assert "R$ 0,00" not in html
    assert "R$ 90,00" in html


@pytest.mark.django_db
def test_pet_movel_mostra_vai_ate_voce_e_a_cidade_do_bairro(tutor, client):
    """No Pet Móvel o local é o endereço do snapshot; a região dele pode ser um
    BAIRRO, e a tela mostra a cidade (o pai). O endereço da base da van não aparece."""
    bairro = Regiao.objects.create(nome="Vila Teste", uf="SP", tipo=Regiao.Tipo.BAIRRO, pai=tutor.regiao)
    reserva = tutor.reserva_a_movel
    _com_endereco(reserva, bairro)
    Reserva.objects.filter(pk=reserva.pk).update(taxi_dog=False, taxi_dog_valor_centavos=None)
    parada = tutor.parada_a
    Agendamento.objects.create(
        reserva=reserva,
        pet=tutor.pet,
        van=tutor.van_a,
        parada_movel=parada,
        inicio=local_(parada.data, 11),
        fim=local_(parada.data, 12),
        status=StatusAgendamento.AGENDADO,
        valor_centavos=9000,
        porte=tutor.pet.porte,
        pelagem=tutor.pet.pelagem,
        peso_kg=tutor.pet.peso_kg,
        condicoes_aplicadas=[],
        buffer_minutos=0,
    )

    lista = client.get(URL_LISTA).content.decode()
    html = client.get(f"{URL_LISTA}{reserva.uuid}/").content.decode()

    assert "A Móvel · Pet Móvel · vai até você" in lista
    assert "A Móvel · vai até você" in html
    assert "Rua das Flores, 120 · Cidade Teste" in html
    assert "Vila Teste" not in html
    assert "Rua Teste" not in html  # a base do fornecedor (`duas_empresas`)
    assert "Você leva à loja" not in html


@pytest.mark.django_db
def test_pet_shop_sem_taxi_dog_mostra_a_loja(tutor, client):
    html = client.get(f"{URL_LISTA}{tutor.reserva_a_fixo.uuid}/").content.decode()

    assert "Você leva à loja · Rua Teste, 1" in html
    assert "Taxi dog" not in html


@pytest.mark.django_db
def test_total_com_um_pet_cancelado_tira_o_cancelado(tutor):
    """A36 (T-033, `docs/status.md` §13): uma conta só para o valor do Pix da
    reserva, a mesma da agenda do dono — o pet cancelado sai do "Total da reserva".
    O que fica com o pet shop e o que volta é texto do cancelar (`cancelamentos.md`
    §3.5). Era *"continua o combinado"* até a T-033 (Dúvida 1 do PR)."""
    mel = criar_pet(
        cliente=tutor.cliente,
        nome="Mel",
        especie="CAO",
        raca=Raca.objects.get(nome="Labrador Retriever", especie="CAO"),
        peso_kg="8.00",
        data_nascimento=datetime.date(2023, 1, 1),
    )
    _agendar(
        tutor.reserva_a_fixo, mel, local_(dia_(5), 13), profissional=tutor.profissional_a2,
        status=StatusAgendamento.CANCELADO, valor=5000,
    )

    r = reserva_do_tutor(tutor.cliente, tutor.reserva_a_fixo.uuid)

    assert r.total_centavos == 14000 - 5000
    # O prazo é o do pet que ainda vale (14h), não o do cancelado (13h).
    assert r.prazo_sem_custo == local_(dia_(5), 10)
    assert r.data == dia_(5)
    assert r.inicio == local_(dia_(5), 14)  # o horário do cartão é o do Thor, que continua
    assert [p.selo for p in r.pets] == ["Cancelada", None]


@pytest.mark.django_db
def test_dois_pets_em_seguida_e_o_item_incluso(tutor, client):
    mel = criar_pet(
        cliente=tutor.cliente,
        nome="Mel",
        especie="CAO",
        raca=Raca.objects.get(nome="Labrador Retriever", especie="CAO"),
        peso_kg="8.00",
        data_nascimento=datetime.date(2023, 1, 1),
    )
    _agendar(
        tutor.reserva_a_fixo,
        mel,
        local_(dia_(5), 15),
        profissional=tutor.profissional_a,
        valor=5000,
        itens=(("banho", 5000), ("corte-unhas", 0)),
    )

    lista = client.get(URL_LISTA).content.decode()
    detalhe = client.get(f"{URL_LISTA}{tutor.reserva_a_fixo.uuid}/").content.decode()

    assert "Thor e Mel" in lista
    assert "Mel · em seguida" in detalhe
    assert "(Incluso)" in detalhe
    assert "R$ 140,00" in detalhe
    assert "R$ 0,00" not in detalhe
    assert "segunda, 21/09, às 10h" in detalhe  # o prazo é o do primeiro pet


@pytest.mark.django_db
def test_pet_com_status_diferente_da_reserva_mostra_o_proprio_selo(tutor, client):
    """Um pet cancelado numa reserva que continua: o selo da reserva é o do que
    continua, e o pet cancelado leva o dele."""
    mel = criar_pet(
        cliente=tutor.cliente,
        nome="Mel",
        especie="CAO",
        raca=Raca.objects.get(nome="Labrador Retriever", especie="CAO"),
        peso_kg="8.00",
        data_nascimento=datetime.date(2023, 1, 1),
    )
    _agendar(
        tutor.reserva_a_fixo,
        mel,
        local_(dia_(5), 15),
        profissional=tutor.profissional_a,
        status=StatusAgendamento.CANCELADO,
    )

    r = reserva_do_tutor(tutor.cliente, tutor.reserva_a_fixo.uuid)

    assert r.selo == "Confirmado"
    assert [p.selo for p in r.pets] == [None, "Cancelada"]


@pytest.mark.django_db
def test_a_lista_nao_cresce_em_consultas_com_o_numero_de_reservas(tutor, client):
    """N+1: fornecedor, região (e a cidade), pets e itens vêm por
    `select_related`/`prefetch_related` — a contagem com 2 e com 6 reservas é a mesma."""
    bairro = Regiao.objects.create(nome="Vila Teste", uf="SP", tipo=Regiao.Tipo.BAIRRO, pai=tutor.regiao)

    def contar():
        with CaptureQueriesContext(connection) as consultas:
            resposta = client.get(URL_LISTA)
            detalhe = client.get(f"{URL_LISTA}{tutor.reserva_a_fixo.uuid}/")
        assert resposta.status_code == detalhe.status_code == 200
        return len(consultas), resposta.content.decode().count("data-reserva=")

    _com_endereco(_reserva(tutor, dia_(1), 10), bairro)
    contar()  # aquece o que o Django guarda em cache por processo
    antes, n_antes = contar()
    for delta in range(2, 6):
        _com_endereco(_reserva(tutor, dia_(delta), 10), bairro)
    depois, n_depois = contar()

    assert (n_antes, n_depois) == (2, 6)
    assert depois == antes
