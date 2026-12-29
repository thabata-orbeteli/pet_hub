"""T-013 — a C5: o checkout que cria a reserva e a *"Reserva criada"* (`docs/arch/telas.md`
§17.10 e §17.11.2, `checkout-pix.html`, `marca-identidade.md` §6.2).

- O `POST` cria a reserva em `AGUARDANDO_PAGAMENTO`; a corrida perdida devolve a grade
  com *"Esse horário acabou de ser ocupado"*, nunca 500 (§10.6, A17).
- Dois pets são tudo ou nada; o `[Só X]` deixa o pet de fora no carrinho, e a *"Reserva
  criada"* oferece *"Agendar {o pet}"* pelo `uuid` (regra da T-081).
- Só o Pix submete; a chave mostrada é a da `Empresa` daquele fornecedor.
- A prévia compõe na data do atendimento (A7) e o preço que o tutor viu é conferido
  contra o que é gravado (G103 (a)).

Relógio em 16/09/2026 (quarta) às 9h de parede; a `parada_a` da `agenda` é 21/09, 11h.
"""

import datetime
import logging
import re
from html import unescape
from types import SimpleNamespace

import pytest
from django.contrib.auth import get_user_model

from agendamentos.carrinho import MENSAGEM_TAXI_DOG_NAO_OFERECE
from agendamentos.checkout import MENSAGEM_HORARIO_OCUPADO, MENSAGEM_PRECO_MUDOU
from agendamentos.models import Agendamento, AtorTipo, Origem, ParadaMovel, Reserva, StatusAgendamento
from agendamentos.services.eventos import transicionar
from agendamentos.services.pix_do_fornecedor import MOTIVO_FALTA_DE_PAGAMENTO
from agendamentos.services.reserva import HorarioOcupado
from catalogo.models import ItemCatalogo, PrecoServico, Servico
from catalogo.services import compor_atendimento
from contas.models import Endereco, PerfilCliente
from fornecedores.models import Empresa, Fornecedor, PoliticaCondicao, Profissional, Van
from nucleo.services import ReservaInvalida
from nucleo.tempo import fuso_parede
from pets.models import Pet, Raca, Sexo
from pets.services import criar_pet, pet_e_idoso
from regioes.models import Regiao
from tests.apoio_agenda import criar_agendamento, endereco_em
from tests.apoio_taxi_dog import PRECO_DO_TAXI_DOG, CASOS_QUE_DEIXAM_DE_VALER, declarar, deixar_de_valer, montar_loja

DIA = datetime.date(2026, 9, 21)  # segunda — o dia da `parada_a`


def _texto(html):
    return re.sub(r"\s+", " ", unescape(re.sub(r"<[^>]+>", " ", html))).strip()


@pytest.fixture
def movel(agenda, relogio, client):
    """O A Móvel da `agenda`, vaga de 60 min, banho de 60 min: Thor (macho, GRANDE·CURTO)
    a R$ 90,00 e Mel (fêmea, PEQUENO·LONGO) a R$ 110,00. Duas vans: a vaga é que dá o
    teto. O tutor tem o endereço da `agenda` como padrão e telefone de contato no móvel."""
    a = agenda
    f = a.fornecedor_a_movel
    banho = Servico.objects.get(slug="banho")
    item = ItemCatalogo.objects.create(fornecedor=f, servico=banho)
    for porte, pelagem, preco in (("GRANDE", "CURTO", 9000), ("PEQUENO", "LONGO", 11000)):
        PrecoServico.objects.create(
            item_catalogo=item,
            especie="CAO",
            porte=porte,
            pelagem=pelagem,
            modo=PrecoServico.Modo.COBRADO,
            preco_centavos=preco,
            duracao_minutos=60,
        )
    Pet.objects.filter(pk=a.pet.pk).update(sexo=Sexo.MACHO)
    a.pet.refresh_from_db()
    mel = criar_pet(
        cliente=a.cliente,
        nome="Mel",
        especie="CAO",
        raca=Raca.objects.get(nome="Shih Tzu", especie="CAO"),
        peso_kg="8.00",
        data_nascimento=datetime.date(2022, 1, 1),
        sexo=Sexo.FEMEA,
    )
    Van.objects.create(fornecedor=f, apelido="Van A2", placa="AAA2A22")
    Endereco.objects.filter(pk=a.endereco.pk).update(padrao=True)
    Fornecedor.objects.filter(pk=f.pk).update(telefone_contato="1140001234")
    f.refresh_from_db()
    client.force_login(a.cliente.user)
    return SimpleNamespace(**vars(a), client=client, fornecedor=f, banho=banho, item=item, thor=a.pet, mel=mel)


def _base(fornecedor):
    return f"/fornecedores/{fornecedor.uuid}"


def _pronto(h, *pets, client=None, observacao=None):
    client = client or h.client
    for pet in pets:
        client.post(f"{_base(h.fornecedor)}/carrinho/pets/", {"pet": pet.uuid})
        dados = {"servico": [h.banho.pk]}
        if observacao is not None:
            dados["observacao"] = observacao
        client.post(f"{_base(h.fornecedor)}/carrinho/pets/{pet.uuid}/", dados)


def _escolher_parada(h, parada, *pets, client=None):
    return (client or h.client).post(f"{_base(h.fornecedor)}/horario/", {"parada": parada.uuid, "pet": [p.uuid for p in pets]})


def _confirmar(h, client=None):
    resposta = (client or h.client).get(f"{_base(h.fornecedor)}/confirmar/")
    assert resposta.status_code == 200
    return resposta.content.decode()


def _conferencia(html):
    return unescape(re.search(r'name="conferencia" value="([^"]*)"', html).group(1))


def _postar(h, client=None, pagamento="PIX", conferencia=None):
    client = client or h.client
    if conferencia is None:
        conferencia = _conferencia(_confirmar(h, client))
    return client.post(f"{_base(h.fornecedor)}/confirmar/", {"pagamento": pagamento, "conferencia": conferencia})


def _reserva_criada(resposta):
    assert resposta.status_code == 302, resposta.status_code
    uuid = re.match(r"^/reservas/([0-9a-f-]+)/", resposta["Location"]).group(1)
    return Reserva.objects.get(uuid=uuid)


def _sessao(h, client=None):
    return (client or h.client).session.get(f"carrinho:{h.fornecedor.uuid}", {})


def _novas(h):
    """Os agendamentos que a C5 criou — a `agenda` já tem reservas vazias de apoio."""
    return Agendamento.objects.filter(reserva__fornecedor=h.fornecedor)


# ─── O POST cria a reserva ───


@pytest.mark.django_db
def test_post_cria_a_reserva_aguardando_pix_e_a_reserva_criada_mostra_a_chave_da_empresa(movel):
    _pronto(movel, movel.thor)
    _escolher_parada(movel, movel.parada_a, movel.thor)

    resposta = _postar(movel)

    reserva = _reserva_criada(resposta)
    [agendamento] = reserva.agendamentos.all()
    assert agendamento.status == StatusAgendamento.AGUARDANDO_PAGAMENTO
    assert agendamento.pet == movel.thor and agendamento.valor_centavos == 9000
    assert reserva.endereco_logradouro == movel.endereco.logradouro  # a van vai até o tutor
    assert resposta["Location"] == f"/reservas/{reserva.uuid}/"  # sem `?fora=`: ninguém ficou de fora
    assert _sessao(movel).get("pets") == []  # o Thor saiu do carrinho
    texto = _texto(movel.client.get(resposta["Location"]).content.decode())
    assert "Reserva criada" in texto and "Aguardando confirmação do Pix" in texto
    assert "Falta pagar o Pix para o A Móvel." in texto
    assert "Pague até as 9h20" in texto  # 9h + 20 min (PIX_PRAZO_MINUTOS)
    assert "Valor R$ 90,00" in texto
    assert "Chave Pix 11.111.111/0001-11" in texto  # a da Empresa A
    assert "pix@empresa-b.test" not in texto  # nunca a de outra empresa (§16.1)
    assert "Confira se o recebedor é Empresa A Banho e Tosa Ltda" in texto
    assert "Faça o Pix até as 9h20 para garantir o horário." in texto
    assert "Agendar" not in texto


@pytest.mark.django_db
def test_o_fixo_cria_a_reserva_com_o_profissional_do_plano_e_a_loja_como_onde(agenda, relogio, client):
    loja = SimpleNamespace(**vars(montar_loja(agenda)), client=client)
    declarar(loja.fornecedor, Fornecedor.TaxiDogModo.NAO_OFERECE, deslocamento=None)
    client.force_login(agenda.cliente.user)
    _pronto(loja, loja.pet)
    inicio = datetime.datetime.combine(DIA, datetime.time(10), tzinfo=fuso_parede())
    client.post(f"{_base(loja.fornecedor)}/horario/", {"inicio": inicio.isoformat(), "arranjo": "so", "pet": [loja.pet.uuid]})

    reserva = _reserva_criada(_postar(loja))

    [agendamento] = reserva.agendamentos.all()
    assert agendamento.inicio == inicio and agendamento.profissional_id in {
        agenda.profissional_a.pk,
        agenda.profissional_a2.pk,
    }
    assert reserva.endereco_logradouro is None and not reserva.taxi_dog  # o tutor leva à loja
    texto = _texto(client.get(f"/reservas/{reserva.uuid}/").content.decode())
    assert "Você leva à loja · Rua Teste, 1" in texto
    assert "Amanda" not in texto and "Rafael" not in texto  # o profissional nunca aparece (§3.5.6)


@pytest.mark.django_db
def test_hora_limite_e_o_prazo_gravado_na_reserva(movel):
    """A37 (T-067): o "Pague até" é o prazo congelado na criação, não um cálculo
    de agora."""
    _pronto(movel, movel.thor)
    _escolher_parada(movel, movel.parada_a, movel.thor)
    reserva = _reserva_criada(_postar(movel))
    criada = datetime.datetime.combine(datetime.date(2026, 9, 16), datetime.time(9, 37), tzinfo=fuso_parede())
    Reserva.objects.filter(pk=reserva.pk).update(criado_em=criada, pix_expira_em=criada + datetime.timedelta(minutes=20))

    texto = _texto(movel.client.get(f"/reservas/{reserva.uuid}/").content.decode())

    assert "Pague até as 9h57" in texto  # do `criado_em`, não do relógio
    assert "Pague até as 9h20" not in texto


# ─── Os estados da "Reserva criada" ───


def _reservado(h, *pets):
    _pronto(h, *pets)
    _escolher_parada(h, h.parada_a, *pets)
    return _reserva_criada(_postar(h))


@pytest.mark.django_db
def test_reserva_expirada_mostra_o_estado_expirado_com_agendar_de_novo_e_o_contato(movel):
    reserva = _reservado(movel, movel.thor)
    reserva.agendamentos.update(status=StatusAgendamento.EXPIRADO)

    html = movel.client.get(f"/reservas/{reserva.uuid}/?fora={movel.mel.uuid}").content.decode()
    texto = _texto(html)

    assert "Reserva expirada" in texto and "Cancelada" in texto
    assert "O Pix não foi confirmado em 20 minutos, e o horário ficou livre. Se quiser, agende de novo." in texto
    assert f'href="{_base(movel.fornecedor)}/carrinho/agendar/?pet={movel.thor.uuid}"' in html  # só os da reserva
    assert "Se você já fez o Pix, fale com o A Móvel." in texto
    assert 'href="tel:1140001234"' in html and "Ligar para o A Móvel" in texto
    assert "Pague até" not in texto and "Chave Pix" not in texto
    assert "fica fora desta reserva" not in texto and str(movel.mel.uuid) not in html  # (d): nunca na expirada


@pytest.mark.django_db
def test_pix_vencido_ja_mostra_reserva_expirada_antes_da_varredura(movel, relogio):
    """A25 (T-067; decisão da Thábata, 11/12/2026): o prazo acabou e o motor
    ainda não passou — o status segue `AGUARDANDO_PAGAMENTO`, mas o tutor já lê
    "Reserva expirada" com "Agendar de novo", e nunca a chave Pix vencida."""
    reserva = _reservado(movel, movel.thor)
    relogio.momento = reserva.pix_expira_em

    html = movel.client.get(f"/reservas/{reserva.uuid}/").content.decode()
    texto = _texto(html)

    assert set(reserva.agendamentos.values_list("status", flat=True)) == {StatusAgendamento.AGUARDANDO_PAGAMENTO}
    assert "Reserva expirada" in texto
    assert f'href="{_base(movel.fornecedor)}/carrinho/agendar/?pet={movel.thor.uuid}"' in html
    assert "Pague até" not in texto and "Chave Pix" not in texto
    assert "Cancelamento sem custo" not in texto


@pytest.mark.django_db
def test_reserva_cancelada_mostra_o_contato_e_nao_oferece_agendar(movel):
    reserva = _reservado(movel, movel.thor)
    # A36 (T-033): o texto sai do motivo do cancelamento — aqui, a falta de pagamento.
    for agendamento in reserva.agendamentos.all():
        transicionar(
            agendamento,
            StatusAgendamento.CANCELADO,
            ator_user=None,
            ator_tipo=AtorTipo.FORNECEDOR,
            origem=Origem.CLIENTE,
            dados={"motivo": MOTIVO_FALTA_DE_PAGAMENTO},
        )

    html = movel.client.get(f"/reservas/{reserva.uuid}/?fora={movel.mel.uuid}").content.decode()
    texto = _texto(html)

    assert "Reserva cancelada: o pet shop não recebeu o Pix. Se você já pagou, fale com o A Móvel." in texto
    assert "Ligar para o A Móvel" in texto
    assert "Agendar" not in texto and "R$" not in texto  # nada foi cobrado pela plataforma


@pytest.mark.django_db
def test_sem_telefone_de_contato_nao_ha_botao_de_ligar(movel):
    reserva = _reservado(movel, movel.thor)
    reserva.agendamentos.update(status=StatusAgendamento.CANCELADO)
    Fornecedor.objects.filter(pk=movel.fornecedor.pk).update(telefone_contato="")

    html = movel.client.get(f"/reservas/{reserva.uuid}/").content.decode()

    assert "tel:" not in html and "Ligar para" not in html


@pytest.mark.django_db
def test_confirmado_tem_o_titulo_da_marca_e_some_o_pix(movel):
    reserva = _reservado(movel, movel.thor)
    reserva.agendamentos.update(status=StatusAgendamento.AGENDADO)

    texto = _texto(movel.client.get(f"/reservas/{reserva.uuid}/").content.decode())

    assert "Tudo certo, o banho do Thor está confirmado" in texto
    assert "O A Móvel confirmou o Pix." in texto and "Seu pet está em boas mãos." in texto
    assert "Chave Pix" not in texto and "Pague até" not in texto


@pytest.mark.django_db
def test_reserva_de_outro_tutor_e_404(movel):
    reserva = _reservado(movel, movel.thor)
    outro = PerfilCliente.objects.create(user=get_user_model().objects.create_user(username="outro"))
    movel.client.force_login(outro.user)

    assert movel.client.get(f"/reservas/{reserva.uuid}/").status_code == 404


# ─── Corrida perdida (§10.6, A17) ───


@pytest.mark.django_db
def test_corrida_em_http_a_segunda_sessao_recebe_horario_ocupado(movel):
    """A17 — dois tutores, cada um na sua sessão, escolhem a mesma parada de 1 vaga. O
    primeiro confirma; o segundo, que já estava no confirmar, recebe a grade com a
    mensagem — nunca 500, nada criado para ele."""
    from django.test import Client

    segundo = PerfilCliente.objects.create(user=get_user_model().objects.create_user(username="segundo"))
    rex = criar_pet(
        cliente=segundo,
        nome="Rex",
        especie="CAO",
        raca=Raca.objects.get(nome="Labrador Retriever", especie="CAO"),
        peso_kg="30.00",
        data_nascimento=datetime.date(2022, 1, 1),
    )
    endereco_em(segundo, movel.regiao, padrao=True)
    outra_sessao = Client()
    outra_sessao.force_login(segundo.user)
    _pronto(movel, movel.thor)
    _escolher_parada(movel, movel.parada_a, movel.thor)
    _pronto(movel, rex, client=outra_sessao)
    _escolher_parada(movel, movel.parada_a, rex, client=outra_sessao)
    conferencia_do_segundo = _conferencia(_confirmar(movel, outra_sessao))

    _reserva_criada(_postar(movel))  # o primeiro ganha
    resposta = _postar(movel, client=outra_sessao, conferencia=conferencia_do_segundo)

    assert resposta.status_code == 302
    assert resposta["Location"] == f"{_base(movel.fornecedor)}/horario/"
    pagina = outra_sessao.get(resposta["Location"])
    assert pagina.status_code == 200
    assert MENSAGEM_HORARIO_OCUPADO in _texto(pagina.content.decode())
    assert not Agendamento.objects.filter(pet=rex).exists()
    assert "escolha" not in _sessao(movel, outra_sessao)  # a escolha perdida cai


@pytest.mark.django_db
def test_corrida_perdida_dentro_de_criar_reserva_volta_a_grade_e_nao_500(movel, monkeypatch):
    """A escolha ainda valia na releitura, mas outra reserva ganhou sob o lock."""
    _pronto(movel, movel.thor)
    _escolher_parada(movel, movel.parada_a, movel.thor)
    conferencia = _conferencia(_confirmar(movel))

    def perde(*args, **kwargs):
        raise HorarioOcupado("Esse horário acabou de ser ocupado.")

    monkeypatch.setattr("agendamentos.views.criar_reserva", perde)
    resposta = _postar(movel, conferencia=conferencia)

    assert resposta.status_code == 302 and resposta["Location"].endswith("/horario/")
    assert MENSAGEM_HORARIO_OCUPADO in _texto(movel.client.get(resposta["Location"]).content.decode())
    assert not _novas(movel).exists()


@pytest.mark.django_db
def test_recusa_do_dominio_no_post_volta_a_grade_com_a_mensagem(movel, monkeypatch):
    _pronto(movel, movel.thor)
    _escolher_parada(movel, movel.parada_a, movel.thor)
    conferencia = _conferencia(_confirmar(movel))

    def recusa(*args, **kwargs):
        raise ReservaInvalida("Esse horário não está mais aberto.")

    monkeypatch.setattr("agendamentos.views.criar_reserva", recusa)
    resposta = _postar(movel, conferencia=conferencia)

    assert resposta.status_code == 302
    assert "Esse horário não está mais aberto." in _texto(movel.client.get(resposta["Location"]).content.decode())


# ─── Dois pets: tudo ou nada, e o [Só X] ───


@pytest.mark.django_db
def test_dois_pets_sao_tudo_ou_nada_quando_a_parada_lota_antes_do_post(movel):
    parada = ParadaMovel.objects.create(
        fornecedor=movel.fornecedor, regiao=movel.regiao, data=DIA, horario_inicio=datetime.time(14), vagas=2
    )
    _pronto(movel, movel.thor, movel.mel)
    _escolher_parada(movel, parada, movel.thor, movel.mel)
    conferencia = _conferencia(_confirmar(movel))
    inicio, fim = parada.intervalo(60)
    ocupante = criar_pet(
        cliente=movel.cliente,
        nome="Bob",
        especie="CAO",
        raca=Raca.objects.get(nome="Labrador Retriever", especie="CAO"),
        peso_kg="30.00",
        data_nascimento=datetime.date(2022, 1, 1),
    )
    criar_agendamento(
        SimpleNamespace(**{**vars(movel), "pet": ocupante}),
        inicio,
        fim,
        van=movel.van_a,
        parada_movel=parada,
        reserva=movel.reserva_a_movel,
        status=StatusAgendamento.AGENDADO,
    )
    antes = _novas(movel).count()

    resposta = _postar(movel, conferencia=conferencia)

    assert resposta.status_code == 302 and resposta["Location"].endswith("/horario/")
    assert _novas(movel).count() == antes  # nem o Thor sozinho
    assert not Agendamento.objects.filter(pet__in=[movel.thor, movel.mel]).exists()


@pytest.mark.django_db
def test_so_o_thor_reserva_so_o_thor_e_a_mel_fica_no_carrinho_com_servico_e_observacao(movel):
    _pronto(movel, movel.thor, movel.mel, observacao="Tem medo de secador")
    _escolher_parada(movel, movel.parada_a, movel.thor)  # 1 vaga: [Só o Thor]

    confirmar = _texto(_confirmar(movel))
    assert "Mel · fica fora desta reserva" in confirmar
    assert "Total R$ 90,00" in confirmar  # a Mel não soma
    assert "R$ 110,00" not in confirmar and "R$ 200,00" not in confirmar

    resposta = _postar(movel)

    reserva = _reserva_criada(resposta)
    assert [a.pet for a in reserva.agendamentos.all()] == [movel.thor]
    assert not Agendamento.objects.filter(pet=movel.mel).exists()  # nenhum Agendamento para ela
    assert resposta["Location"] == f"/reservas/{reserva.uuid}/?fora={movel.mel.uuid}"  # uuid, nunca a PK
    assert _sessao(movel)["pets"] == [
        {"pet": movel.mel.pk, "servicos": [movel.banho.pk], "observacao": "Tem medo de secador"}
    ]
    html = movel.client.get(resposta["Location"]).content.decode()
    texto = _texto(html)
    assert "A Mel fica fora desta reserva." in texto
    assert "Agendar a Mel" in texto
    assert f'href="{_base(movel.fornecedor)}/carrinho/agendar/?pet={movel.mel.uuid}"' in html


@pytest.mark.django_db
def test_o_botao_agendar_existe_no_confirmado_e_nao_em_meus_agendamentos(movel):
    _pronto(movel, movel.thor, movel.mel)
    _escolher_parada(movel, movel.parada_a, movel.thor)
    reserva = _reserva_criada(_postar(movel))
    reserva.agendamentos.update(status=StatusAgendamento.AGENDADO)

    assert "Agendar a Mel" in _texto(movel.client.get(f"/reservas/{reserva.uuid}/?fora={movel.mel.uuid}").content.decode())
    assert "Agendar" not in _texto(movel.client.get(f"/meus-agendamentos/{reserva.uuid}/").content.decode())
    assert "Agendar" not in _texto(movel.client.get("/meus-agendamentos/").content.decode())


@pytest.mark.django_db
def test_fora_com_pet_alheio_ou_da_propria_reserva_e_ignorado(movel):
    reserva = _reservado(movel, movel.thor)
    outro = PerfilCliente.objects.create(user=get_user_model().objects.create_user(username="outro"))
    alheio = criar_pet(
        cliente=outro,
        nome="Bidu",
        especie="CAO",
        raca=Raca.objects.get(nome="Labrador Retriever", especie="CAO"),
        peso_kg="30.00",
        data_nascimento=datetime.date(2022, 1, 1),
    )

    html = movel.client.get(
        f"/reservas/{reserva.uuid}/?fora={alheio.uuid}&fora={movel.thor.uuid}&fora=lixo"
    ).content.decode()

    assert "Bidu" not in html and "fica fora" not in html and "ficam fora" not in html


@pytest.mark.django_db
def test_tres_pets_dois_de_fora_um_bloco_e_um_botao_com_o_artigo_de_cada(movel):
    lulu = criar_pet(
        cliente=movel.cliente,
        nome="Lulu",
        especie="CAO",
        raca=Raca.objects.get(nome="Shih Tzu", especie="CAO"),
        peso_kg="8.00",
        data_nascimento=datetime.date(2022, 1, 1),
    )  # sem sexo: sem artigo
    _pronto(movel, movel.thor, movel.mel, lulu)
    _escolher_parada(movel, movel.parada_a, movel.thor)

    resposta = _postar(movel)

    texto = _texto(movel.client.get(resposta["Location"]).content.decode())
    assert "Lulu e a Mel ficam fora desta reserva." in texto  # ordem por nome; Lulu sem artigo
    assert "Agendar Lulu e a Mel" in texto
    assert texto.count("Agendar") == 1  # um botão só (a)


# ─── "Agendar {o pet}": o link pelo uuid ───


@pytest.mark.django_db
def test_agendar_com_a_sessao_expirada_recoloca_o_pet_sem_servico(movel):
    movel.client.logout()
    movel.client.force_login(movel.cliente.user)  # sessão nova: o carrinho sumiu

    resposta = movel.client.get(f"{_base(movel.fornecedor)}/carrinho/agendar/", {"pet": str(movel.mel.uuid)})

    assert resposta.status_code == 302 and resposta["Location"] == f"{_base(movel.fornecedor)}/carrinho/"
    assert _sessao(movel)["pets"] == [{"pet": movel.mel.pk, "servicos": [], "observacao": ""}]  # "Sem serviço"


@pytest.mark.django_db
def test_agendar_nao_duplica_o_pet_e_mantem_os_servicos_guardados(movel):
    _pronto(movel, movel.mel, observacao="Calma")

    movel.client.get(f"{_base(movel.fornecedor)}/carrinho/agendar/", {"pet": [str(movel.mel.uuid)] * 2})

    assert _sessao(movel)["pets"] == [{"pet": movel.mel.pk, "servicos": [movel.banho.pk], "observacao": "Calma"}]


@pytest.mark.django_db
def test_agendar_pet_de_outro_tutor_ou_pela_pk_e_404_e_nada_entra(movel):
    outro = PerfilCliente.objects.create(user=get_user_model().objects.create_user(username="outro"))
    alheio = criar_pet(
        cliente=outro,
        nome="Bidu",
        especie="CAO",
        raca=Raca.objects.get(nome="Labrador Retriever", especie="CAO"),
        peso_kg="30.00",
        data_nascimento=datetime.date(2022, 1, 1),
    )
    url = f"{_base(movel.fornecedor)}/carrinho/agendar/"

    assert movel.client.get(url, {"pet": [str(movel.mel.uuid), str(alheio.uuid)]}).status_code == 404
    assert movel.client.get(url, {"pet": str(movel.mel.pk)}).status_code == 404  # a PK não serve
    assert movel.client.get(url).status_code == 404
    assert _sessao(movel).get("pets", []) == []  # nem a Mel, que era dele
    assert movel.client.get(url, {"pet": str(movel.mel.uuid)}).status_code == 302  # controle


@pytest.mark.django_db
def test_agendar_nao_mexe_no_carrinho_de_outro_pet_shop(movel):
    outro_fornecedor = movel.fornecedor_a_fixo
    movel.client.post(f"{_base(outro_fornecedor)}/carrinho/pets/", {"pet": movel.thor.uuid})
    antes = movel.client.session[f"carrinho:{outro_fornecedor.uuid}"]

    movel.client.get(f"{_base(movel.fornecedor)}/carrinho/agendar/", {"pet": str(movel.mel.uuid)})

    assert movel.client.session[f"carrinho:{outro_fornecedor.uuid}"] == antes


@pytest.mark.django_db
def test_agendar_pet_que_este_pet_shop_nao_atende_nao_entra_e_nao_ganha_botao(movel):
    gato = criar_pet(
        cliente=movel.cliente,
        nome="Mingau",
        especie="GATO",
        raca=Raca.objects.filter(especie="GATO").first(),
        peso_kg="4.00",
        data_nascimento=datetime.date(2022, 1, 1),
        pelagem="CURTO",
    )
    reserva = _reservado(movel, movel.thor)

    movel.client.get(f"{_base(movel.fornecedor)}/carrinho/agendar/", {"pet": str(gato.uuid)})

    assert all(e["pet"] != gato.pk for e in _sessao(movel).get("pets", []))
    assert "Mingau" not in movel.client.get(f"/reservas/{reserva.uuid}/?fora={gato.uuid}").content.decode()


# ─── Pagamento: só o Pix submete ───


@pytest.mark.django_db
def test_confirmar_tem_o_pix_ativo_e_cartao_e_carteiras_desativados_com_em_breve(movel):
    _pronto(movel, movel.thor)
    _escolher_parada(movel, movel.parada_a, movel.thor)

    html = _confirmar(movel)

    assert re.search(r'name="pagamento" value="PIX" checked', html)
    for valor in ("CARTAO", "APPLE_PAY", "GOOGLE_PAY"):
        assert re.search(rf'name="pagamento" value="{valor}" disabled', html)
    texto = _texto(html)
    assert texto.count("Em breve") == 3
    assert "Pix Direto para o A Móvel" in texto
    assert "Confirmar agendamento" in texto and "Depois de confirmar, você vê a chave Pix do pet shop." in texto
    assert "Cancelamento sem custo até segunda, 21/09, às 7h." in texto  # 11h − 4h


@pytest.mark.django_db
@pytest.mark.parametrize("pagamento", ["CARTAO", "APPLE_PAY", "GOOGLE_PAY", "", None])
def test_cartao_e_carteiras_nao_submetem(movel, pagamento):
    _pronto(movel, movel.thor)
    _escolher_parada(movel, movel.parada_a, movel.thor)
    conferencia = _conferencia(_confirmar(movel))
    dados = {"conferencia": conferencia}
    if pagamento is not None:
        dados["pagamento"] = pagamento

    resposta = movel.client.post(f"{_base(movel.fornecedor)}/confirmar/", dados)

    assert resposta.status_code == 400
    assert not _novas(movel).exists()


@pytest.mark.django_db
def test_empresa_sem_chave_pix_nao_recebe_reserva_e_dispara_o_alarme(movel, caplog):
    Empresa.objects.filter(pk=movel.empresa_a.pk).update(chave_pix=None)
    _pronto(movel, movel.thor)
    _escolher_parada(movel, movel.parada_a, movel.thor)

    with caplog.at_level(logging.ERROR, logger="agendamentos.views"):
        html = _confirmar(movel)
    resposta = movel.client.post(f"{_base(movel.fornecedor)}/confirmar/", {"pagamento": "PIX", "conferencia": "x"})

    assert "Esse pet shop não está recebendo agendamentos." in _texto(html)
    assert "Confirmar agendamento" not in html
    assert any("sem chave Pix" in r.getMessage() for r in caplog.records)
    assert resposta.status_code == 200 and not _novas(movel).exists()


# ─── A7: a prévia compõe na data da parada ───


def _quase_idoso(cliente):
    """Labrador GRANDE que faz 8 anos em 18/09: não é IDOSO hoje (16/09) e é em 21/09."""
    duque = criar_pet(
        cliente=cliente,
        nome="Duque",
        especie="CAO",
        raca=Raca.objects.get(nome="Labrador Retriever", especie="CAO"),
        peso_kg="30.00",
        data_nascimento=datetime.date(2018, 9, 18),
    )
    assert not pet_e_idoso(duque, datetime.date(2026, 9, 16)) and pet_e_idoso(duque, DIA)
    return duque


@pytest.mark.django_db
def test_a7_pet_que_vira_idoso_e_recusado_no_confirmar_e_nao_no_toque(movel):
    """O carrinho compõe hoje e aceita; na data da parada o Duque é IDOSO e o A Móvel
    não atende idoso. O confirmar diz por quê, sem o botão, e o POST não cria nada."""
    duque = _quase_idoso(movel.cliente)
    _pronto(movel, duque)
    _escolher_parada(movel, movel.parada_a, duque)
    with pytest.raises(ReservaInvalida) as recusa:
        compor_atendimento(movel.fornecedor, duque, [movel.banho], DIA)

    html = _confirmar(movel)

    assert recusa.value.args[0] in _texto(html)
    assert "Confirmar agendamento" not in html
    resposta = movel.client.post(f"{_base(movel.fornecedor)}/confirmar/", {"pagamento": "PIX", "conferencia": ""})
    assert resposta.status_code == 200 and not Agendamento.objects.filter(pet=duque).exists()


@pytest.mark.django_db
def test_a7_os_minutos_do_idoso_na_data_recusam_pela_regra_b_antes_do_toque(movel):
    """A regra B na data: com o acréscimo de 30 min do IDOSO o banho do Duque vira 90
    min, e a vaga é de 60 — a grade (que compõe hoje) ofereceu; o confirmar recusa."""
    PoliticaCondicao.objects.filter(fornecedor=movel.fornecedor, condicao__slug="IDOSO").update(
        atende=True, acrescimo_minutos=30
    )
    duque = _quase_idoso(movel.cliente)
    _pronto(movel, duque)
    _escolher_parada(movel, movel.parada_a, duque)

    html = _confirmar(movel)

    assert "O serviço de Duque leva 90 min e a vaga desse pet móvel é de 60 min." in _texto(html)
    assert "Confirmar agendamento" not in html


# ─── G103 (a): o preço que o tutor viu ───


@pytest.fixture
def loja_so_um(agenda, relogio, client):
    """O A Fixo com taxi dog (`montar_loja`), com um profissional só — dois pets às 10h
    não cabem juntos, e a grade oferece o `[Só X]`. A Mel é fêmea."""
    loja = montar_loja(agenda)
    Profissional.objects.filter(pk=agenda.profissional_a2.pk).update(ativo=False)
    Pet.objects.filter(pk=loja.mel.pk).update(sexo=Sexo.FEMEA)
    Pet.objects.filter(pk=loja.pet.pk).update(sexo=Sexo.MACHO)
    client.force_login(agenda.cliente.user)
    return SimpleNamespace(**vars(loja), client=client)


def _taxi_dog(loja):
    loja.client.post(f"{_base(loja.fornecedor)}/carrinho/ida-e-volta/", {"taxi_dog": "1", "endereco": str(loja.casa.uuid)})


def _escolher_fixo(loja, hora, *pets):
    inicio = datetime.datetime.combine(DIA, datetime.time(hora), tzinfo=fuso_parede())
    return loja.client.post(
        f"{_base(loja.fornecedor)}/horario/", {"inicio": inicio.isoformat(), "arranjo": "so", "pet": [p.uuid for p in pets]}
    )


@pytest.mark.django_db
def test_g103_taxi_dog_que_deixou_de_ser_incluso_entre_o_confirmar_e_o_post_recusa(loja_so_um):
    loja = loja_so_um
    declarar(loja.fornecedor, Fornecedor.TaxiDogModo.INCLUSO)
    _pronto(loja, loja.pet)
    _taxi_dog(loja)
    _escolher_fixo(loja, 10, loja.pet)
    vista = _conferencia(_confirmar(loja))
    assert "Taxi dog (busca e entrega) Incluso" in _texto(_confirmar(loja))

    declarar(loja.fornecedor, Fornecedor.TaxiDogModo.COM_TAXA, PRECO_DO_TAXI_DOG)
    resposta = _postar(loja, conferencia=vista)

    assert resposta.status_code == 200
    texto = _texto(resposta.content.decode())
    assert MENSAGEM_PRECO_MUDOU in texto
    assert "Taxi dog (busca e entrega) R$ 40,00" in texto
    assert not Agendamento.objects.filter(pet=loja.pet).exists()


@pytest.mark.django_db
@pytest.mark.parametrize("caso, aviso", CASOS_QUE_DEIXAM_DE_VALER)
def test_g103_taxi_dog_que_deixou_de_valer_entre_o_confirmar_e_o_post_nao_cria_e_diz_o_motivo(loja_so_um, caso, aviso):
    """T-087 — o total mudou porque o taxi dog saiu, e a mensagem é a do taxi dog, não
    *"o preço mudou"*: o tutor precisa saber que ninguém vai buscar. Nada é criado; o
    confirmar volta com o total sem o taxi dog, e confirmar de novo cria sem ele."""
    loja = loja_so_um
    _pronto(loja, loja.pet)
    _taxi_dog(loja)
    _escolher_fixo(loja, 10, loja.pet)
    vista = _conferencia(_confirmar(loja))

    deixar_de_valer(loja, caso)
    resposta = _postar(loja, conferencia=vista)

    assert resposta.status_code == 200
    texto = _texto(resposta.content.decode())
    assert aviso in texto
    assert MENSAGEM_PRECO_MUDOU not in texto
    assert "Taxi dog (busca e entrega)" not in texto and "Total R$ 90,00" in texto
    assert not Agendamento.objects.filter(pet=loja.pet).exists()
    assert _sessao(loja).get("taxi_dog") is False

    reserva = _reserva_criada(_postar(loja))  # controle: o total que ele viu agora
    assert not reserva.taxi_dog and reserva.endereco_logradouro is None
    pix = _texto(loja.client.get(f"/reservas/{reserva.uuid}/").content.decode())
    assert "Valor R$ 90,00" in pix  # o Pix sai do snapshot (G103 (b)), sem o taxi dog


@pytest.mark.django_db
def test_g103_taxi_dog_que_saiu_e_preco_que_mudou_juntos_dizem_as_duas_causas(loja_so_um):
    """T-087 × G103 (a) — o tutor viu R$ 130,00 (90 + 40). O taxi dog sai e o banho vai a
    R$ 95,00: só o aviso do taxi dog faria a conta dele (130 − 40 = 90) não bater com os
    R$ 95,00 sem dizer por quê (§4.20). As duas causas aparecem; nada é criado."""
    loja = loja_so_um
    _pronto(loja, loja.pet)
    _taxi_dog(loja)
    _escolher_fixo(loja, 10, loja.pet)
    vista = _conferencia(_confirmar(loja))

    deixar_de_valer(loja, "deixou_de_oferecer")
    PrecoServico.objects.filter(item_catalogo__fornecedor=loja.fornecedor, porte="GRANDE").update(preco_centavos=9500)
    resposta = _postar(loja, conferencia=vista)

    assert resposta.status_code == 200
    texto = _texto(resposta.content.decode())
    assert MENSAGEM_TAXI_DOG_NAO_OFERECE in texto
    assert MENSAGEM_PRECO_MUDOU in texto
    assert "Total R$ 95,00" in texto
    assert not Agendamento.objects.filter(pet=loja.pet).exists()


@pytest.mark.django_db
def test_endereco_do_taxi_dog_que_saiu_da_area_entre_o_confirmar_e_o_post_nao_cria(loja_so_um):
    """T-087 — o taxi dog continua, mas a busca seria noutro endereço: a reserva não nasce
    num endereço que o tutor não viu (§4.18). Confirmar de novo, vendo a Casa, cria."""
    loja = loja_so_um
    trabalho = endereco_em(loja.cliente, loja.jardim, apelido="Trabalho", logradouro="Rua do Trabalho", numero="20")
    _pronto(loja, loja.pet)
    loja.client.post(
        f"{_base(loja.fornecedor)}/carrinho/ida-e-volta/", {"taxi_dog": "1", "endereco": str(trabalho.uuid)}
    )
    _escolher_fixo(loja, 10, loja.pet)
    html = _confirmar(loja)
    assert "Buscar e entregar em Trabalho · Rua do Trabalho, 20" in _texto(html)  # controle
    vista = _conferencia(html)

    Regiao.objects.filter(pk=loja.jardim.pk).update(ativa=False)
    resposta = _postar(loja, conferencia=vista)

    assert resposta.status_code == 200
    texto = _texto(resposta.content.decode())
    assert "O taxi dog deste pet shop não busca no endereço Trabalho. A busca e entrega fica no endereço Casa." in texto
    assert MENSAGEM_PRECO_MUDOU not in texto
    assert "Buscar e entregar em Casa · Rua do Tutor, 10" in texto
    assert not Agendamento.objects.filter(pet=loja.pet).exists()

    reserva = _reserva_criada(_postar(loja))
    assert reserva.taxi_dog and reserva.endereco_logradouro == "Rua do Tutor"
    assert reserva.taxi_dog_valor_centavos == PRECO_DO_TAXI_DOG
    pix = _texto(loja.client.get(f"/reservas/{reserva.uuid}/").content.decode())
    assert "Valor R$ 130,00" in pix  # o Pix sai do snapshot (G103 (b)), com o taxi dog


@pytest.mark.django_db
def test_endereco_do_taxi_dog_que_saiu_da_area_sem_padrao_na_area_volta_ao_carrinho_sem_criar(loja_so_um):
    """T-087 — sem outro endereço da área para marcar, o POST não cria reserva com taxi dog
    e sem endereço: volta ao carrinho, com o aviso e o que falta escolher."""
    loja = loja_so_um
    trabalho = endereco_em(loja.cliente, loja.jardim, apelido="Trabalho", logradouro="Rua do Trabalho", numero="20")
    Endereco.objects.filter(pk=loja.casa.pk).update(padrao=False)
    _pronto(loja, loja.pet)
    loja.client.post(
        f"{_base(loja.fornecedor)}/carrinho/ida-e-volta/", {"taxi_dog": "1", "endereco": str(trabalho.uuid)}
    )
    _escolher_fixo(loja, 10, loja.pet)
    vista = _conferencia(_confirmar(loja))

    Regiao.objects.filter(pk=loja.jardim.pk).update(ativa=False)
    resposta = _postar(loja, conferencia=vista)

    assert resposta.status_code == 302 and resposta["Location"] == f"{_base(loja.fornecedor)}/carrinho/"
    mensagens = [str(m) for m in resposta.wsgi_request._messages]
    assert "O taxi dog deste pet shop não busca no endereço Trabalho. Escolha outro endereço para a busca e entrega." in (
        mensagens
    )
    assert "Falta escolher o endereço do atendimento." in mensagens
    assert not Agendamento.objects.filter(pet=loja.pet).exists()


@pytest.mark.django_db
def test_g103_preco_do_servico_que_mudou_recusa_e_o_igual_cria(loja_so_um):
    loja = loja_so_um
    _pronto(loja, loja.pet)
    _escolher_fixo(loja, 10, loja.pet)
    vista = _conferencia(_confirmar(loja))

    PrecoServico.objects.filter(item_catalogo__fornecedor=loja.fornecedor, porte="GRANDE").update(preco_centavos=9500)
    resposta = _postar(loja, conferencia=vista)

    assert resposta.status_code == 200
    texto = _texto(resposta.content.decode())
    assert MENSAGEM_PRECO_MUDOU in texto and "R$ 95,00" in texto
    assert not Agendamento.objects.filter(pet=loja.pet).exists()

    PrecoServico.objects.filter(item_catalogo__fornecedor=loja.fornecedor, porte="GRANDE").update(preco_centavos=9000)
    reserva = _reserva_criada(_postar(loja, conferencia=vista))  # controle: o preço que ele viu
    assert reserva.agendamentos.get().valor_centavos == 9000


@pytest.mark.django_db
def test_g103_valor_gravado_diferente_do_visto_desfaz_a_reserva_inteira(movel, monkeypatch):
    """A conferência depois de `criar_reserva`, na mesma transação: se o gravado não é o
    que o tutor viu (o catálogo mudou entre a prévia e o lock), nada fica no banco."""
    _pronto(movel, movel.thor)
    _escolher_parada(movel, movel.parada_a, movel.thor)
    vista = _conferencia(_confirmar(movel))
    monkeypatch.setattr("agendamentos.views.conferencia_da_reserva", lambda reserva: "outra")

    resposta = _postar(movel, conferencia=vista)

    assert resposta.status_code == 200 and MENSAGEM_PRECO_MUDOU in _texto(resposta.content.decode())
    assert not Agendamento.objects.filter(pet=movel.thor).exists()
    assert Reserva.objects.filter(fornecedor=movel.fornecedor).count() == 1  # só a de apoio da `agenda`


# ─── Taxi dog com [Só o Thor] (b) e G84 ───


@pytest.mark.django_db
def test_taxi_dog_desta_reserva_leva_so_o_thor_e_a_reserva_seguinte_paga_de_novo(loja_so_um):
    loja = loja_so_um
    _pronto(loja, loja.pet, loja.mel)
    _taxi_dog(loja)
    _escolher_fixo(loja, 10, loja.pet)

    confirmar = _texto(_confirmar(loja))
    assert "Mel · fica fora desta reserva" in confirmar
    assert "O taxi dog desta reserva leva só o Thor." in confirmar
    assert "Total R$ 130,00" in confirmar  # 90 + 40, sem a Mel

    primeira = _reserva_criada(_postar(loja))
    assert primeira.taxi_dog and primeira.taxi_dog_valor_centavos == PRECO_DO_TAXI_DOG

    # A Mel ficou no carrinho; a reserva dela é outra, com o taxi dog cobrado de novo
    # (G84: sem desconto entre reservas — observado, não corrigido).
    _escolher_fixo(loja, 12, loja.mel)
    confirmar = _texto(_confirmar(loja))
    assert "fica fora" not in confirmar and "leva só" not in confirmar
    segunda = _reserva_criada(_postar(loja))
    assert segunda.taxi_dog_valor_centavos == PRECO_DO_TAXI_DOG
    assert [a.pet for a in segunda.agendamentos.all()] == [loja.mel]
    texto = _texto(loja.client.get(f"/reservas/{primeira.uuid}/").content.decode())
    assert "Valor R$ 130,00" in texto  # o Pix inclui o taxi dog, uma vez


@pytest.mark.django_db
def test_taxi_dog_incluso_que_nao_mudou_cria_a_reserva(loja_so_um):
    """Controle do G103 com taxi dog: "Incluso" é 0 nos dois lados da conferência."""
    loja = loja_so_um
    declarar(loja.fornecedor, Fornecedor.TaxiDogModo.INCLUSO)
    _pronto(loja, loja.pet)
    _taxi_dog(loja)
    _escolher_fixo(loja, 10, loja.pet)

    reserva = _reserva_criada(_postar(loja))

    assert reserva.taxi_dog and reserva.taxi_dog_valor_centavos == 0
    pix = loja.client.get(f"/reservas/{reserva.uuid}/").content.decode()
    assert "Valor R$ 90,00" in _texto(pix)  # G103 (b): o Pix do snapshot, com o taxi dog incluso
    assert "R$ 0,00" not in pix


@pytest.mark.django_db
def test_a_chave_mostrada_e_a_da_empresa_do_fornecedor_nos_dois_sentidos(movel):
    """§16.1 — o espelho do primeiro teste: no B Móvel, a chave e a razão social da B,
    nunca as da A."""
    from catalogo.models import ItemCatalogo as Item

    b = movel.fornecedor_b_movel
    item = Item.objects.create(fornecedor=b, servico=movel.banho)
    PrecoServico.objects.create(
        item_catalogo=item,
        especie="CAO",
        porte="GRANDE",
        pelagem="CURTO",
        modo=PrecoServico.Modo.COBRADO,
        preco_centavos=9000,
        duracao_minutos=60,
    )
    parada = ParadaMovel.objects.create(
        fornecedor=b, regiao=movel.regiao, data=DIA, horario_inicio=datetime.time(11), vagas=1
    )
    h = SimpleNamespace(**{**vars(movel), "fornecedor": b})
    _pronto(h, movel.thor)
    _escolher_parada(h, parada, movel.thor)

    reserva = _reserva_criada(_postar(h))

    texto = _texto(movel.client.get(f"/reservas/{reserva.uuid}/").content.decode())
    assert "Chave Pix pix@empresa-b.test" in texto
    assert "Confira se o recebedor é Empresa B Ltda" in texto
    assert "11.111.111/0001-11" not in texto and "Empresa A" not in texto


# ─── O pet não está em dois lugares (T-013, Dúvida 1) ───


@pytest.mark.django_db
def test_segundo_toque_em_confirmar_leva_a_reserva_que_ja_deu_certo(movel):
    """Os dois toques levam a MESMA sessão; o navegador mostra a resposta do
    último. Parada de 2 vagas e 2 vans: o segundo POST não cria outra reserva do
    Thor — leva à "Reserva criada" da primeira, e o Thor não volta ao carrinho."""
    ParadaMovel.objects.filter(pk=movel.parada_a.pk).update(vagas=2)
    _pronto(movel, movel.thor)
    _escolher_parada(movel, movel.parada_a, movel.thor)
    conferencia = _conferencia(_confirmar(movel))
    chave = f"carrinho:{movel.fornecedor.uuid}"
    antes_do_toque = movel.client.session[chave]

    primeira = _reserva_criada(_postar(movel, conferencia=conferencia))
    sessao = movel.client.session
    sessao[chave] = antes_do_toque  # o segundo toque leu a sessão antes do primeiro gravar
    sessao.save()
    resposta = _postar(movel, conferencia=conferencia)

    assert _reserva_criada(resposta) == primeira
    assert Agendamento.objects.filter(pet=movel.thor).count() == 1
    assert movel.thor.pk not in [e["pet"] for e in _sessao(movel).get("pets", [])]


def _thor_ja_reservado(movel):
    """A `parada_a` com 3 vagas (e 3 vans) e o Thor já reservado nela, só com o banho."""
    Van.objects.create(fornecedor=movel.fornecedor, apelido="Van A3", placa="AAA3A33")
    ParadaMovel.objects.filter(pk=movel.parada_a.pk).update(vagas=3)
    _pronto(movel, movel.thor)
    _escolher_parada(movel, movel.parada_a, movel.thor)
    return _reserva_criada(_postar(movel))


def _recusado_com_o_carrinho_inteiro(movel, resposta, *pets):
    assert resposta.status_code == 302 and resposta["Location"].endswith("/horario/")
    assert "Thor já tem um agendamento às 11h nesse dia." in _texto(movel.client.get(resposta["Location"]).content.decode())
    assert {e["pet"] for e in _sessao(movel)["pets"]} == {pet.pk for pet in pets}


@pytest.mark.django_db
def test_thor_ja_reservado_e_a_mel_junto_nao_e_segundo_toque(movel):
    """G110 (d): *"Thor e Mel juntos às 11h"* com o Thor já reservado às 11h não é o
    toque repetido. Antes, a Mel saía do carrinho calada e nunca era agendada."""
    _thor_ja_reservado(movel)
    _pronto(movel, movel.thor, movel.mel)
    _escolher_parada(movel, movel.parada_a, movel.thor, movel.mel)

    resposta = _postar(movel)

    _recusado_com_o_carrinho_inteiro(movel, resposta, movel.thor, movel.mel)
    assert not Agendamento.objects.filter(pet=movel.mel).exists()


@pytest.mark.django_db
def test_o_mesmo_pet_com_outra_observacao_nao_e_segundo_toque(movel):
    """Mesmo pet, mesmo preço, instrução nova: ela não pode sumir em silêncio."""
    _thor_ja_reservado(movel)
    _pronto(movel, movel.thor, observacao="Não usar perfume")
    _escolher_parada(movel, movel.parada_a, movel.thor)

    _recusado_com_o_carrinho_inteiro(movel, _postar(movel), movel.thor)


@pytest.mark.django_db
def test_o_mesmo_pet_em_outro_endereco_nao_e_segundo_toque(movel):
    """A van iria ao endereço antigo sem ninguém avisar."""
    _thor_ja_reservado(movel)
    Endereco.objects.filter(pk=movel.endereco.pk).update(numero="999")
    _pronto(movel, movel.thor)
    _escolher_parada(movel, movel.parada_a, movel.thor)

    _recusado_com_o_carrinho_inteiro(movel, _postar(movel), movel.thor)


@pytest.mark.django_db
def test_o_mesmo_pet_com_outro_servico_de_mesmo_preco_nao_e_segundo_toque(movel):
    """O total igual não prova o mesmo pedido: os serviços é que dizem."""
    _thor_ja_reservado(movel)
    tosa = Servico.objects.get(slug="tosa-higienica")
    item = ItemCatalogo.objects.create(fornecedor=movel.fornecedor, servico=tosa)
    PrecoServico.objects.create(
        item_catalogo=item, especie="CAO", porte="GRANDE", pelagem="CURTO",
        modo=PrecoServico.Modo.COBRADO, preco_centavos=9000, duracao_minutos=60,
    )
    _pronto(SimpleNamespace(**{**vars(movel), "banho": tosa}), movel.thor)
    _escolher_parada(movel, movel.parada_a, movel.thor)

    _recusado_com_o_carrinho_inteiro(movel, _postar(movel), movel.thor)


@pytest.mark.django_db
def test_marcar_de_novo_o_pet_cancelado_nao_e_segundo_toque(movel):
    """Thor e Mel reservados, a Mel cancelada, os dois de novo no carrinho: a reserva
    antiga já não é este pedido — a Mel não pode sumir dizendo que deu certo."""
    Van.objects.create(fornecedor=movel.fornecedor, apelido="Van A3", placa="AAA3A33")
    ParadaMovel.objects.filter(pk=movel.parada_a.pk).update(vagas=3)
    _pronto(movel, movel.thor, movel.mel)
    _escolher_parada(movel, movel.parada_a, movel.thor, movel.mel)
    reserva = _reserva_criada(_postar(movel))
    reserva.agendamentos.filter(pet=movel.mel).update(status=StatusAgendamento.CANCELADO)
    _pronto(movel, movel.thor, movel.mel)
    _escolher_parada(movel, movel.parada_a, movel.thor, movel.mel)

    _recusado_com_o_carrinho_inteiro(movel, _postar(movel), movel.thor, movel.mel)


@pytest.mark.django_db
@pytest.mark.parametrize("volta_no_segundo", ["SEPARADO", "JUNTOS"])
def test_segundo_toque_com_dois_pets_taxi_dog_e_observacao_e_a_volta_que_mudou(agenda, relogio, client, volta_no_segundo):
    """O pedido cheio, repetido igual, leva à reserva que deu certo; com a volta
    trocada (P5) é outro pedido, e a resposta nova não some calada."""
    loja = SimpleNamespace(**vars(montar_loja(agenda)), client=client)
    client.force_login(agenda.cliente.user)
    _pronto(loja, loja.pet, loja.mel, observacao="Sem perfume\r\nSem laço")
    ida = f"{_base(loja.fornecedor)}/carrinho/ida-e-volta/"
    client.post(ida, {"taxi_dog": "1", "volta_dos_pets": "SEPARADO"})
    inicio = datetime.datetime.combine(DIA, datetime.time(11), tzinfo=fuso_parede())
    client.post(
        f"{_base(loja.fornecedor)}/horario/",
        {"inicio": inicio.isoformat(), "arranjo": "sequencia", "pet": [loja.pet.uuid, loja.mel.uuid]},
    )
    antes = _sessao(loja)
    conferencia = _conferencia(_confirmar(loja))
    primeira = _reserva_criada(_postar(loja, conferencia=conferencia))
    assert primeira.taxi_dog and primeira.volta_dos_pets == "SEPARADO" and primeira.agendamentos.count() == 2
    sessao = client.session
    sessao[f"carrinho:{loja.fornecedor.uuid}"] = {**antes, "volta_dos_pets": volta_no_segundo}
    sessao.save()

    resposta = _postar(loja, conferencia=conferencia)

    if volta_no_segundo == "SEPARADO":
        assert _reserva_criada(resposta) == primeira
    else:
        assert resposta.status_code == 302 and resposta["Location"].endswith("/horario/")
        assert len(_sessao(loja)["pets"]) == 2


@pytest.mark.django_db
def test_no_pet_shop_o_pet_ja_reservado_com_outra_observacao_tambem_e_recusado(agenda, relogio, client):
    loja = SimpleNamespace(**vars(montar_loja(agenda)), client=client)
    declarar(loja.fornecedor, Fornecedor.TaxiDogModo.NAO_OFERECE, deslocamento=None)
    client.force_login(agenda.cliente.user)
    inicio = datetime.datetime.combine(DIA, datetime.time(10), tzinfo=fuso_parede())

    def pronto_para_confirmar(**campos):
        _pronto(loja, loja.pet, **campos)
        client.post(
            f"{_base(loja.fornecedor)}/horario/", {"inicio": inicio.isoformat(), "arranjo": "so", "pet": [loja.pet.uuid]}
        )

    pronto_para_confirmar()
    antes = _sessao(loja)
    conferencia = _conferencia(_confirmar(loja))
    primeira = _reserva_criada(_postar(loja, conferencia=conferencia))
    sessao = client.session
    sessao[f"carrinho:{loja.fornecedor.uuid}"] = antes
    sessao.save()
    assert _reserva_criada(_postar(loja, conferencia=conferencia)) == primeira  # o toque repetido segue valendo

    pronto_para_confirmar(observacao="Não usar perfume")
    resposta = _postar(loja)

    assert resposta.status_code == 302 and resposta["Location"].endswith("/horario/")
    assert loja.pet.pk in [e["pet"] for e in _sessao(loja)["pets"]]


@pytest.mark.django_db
def test_pet_ja_agendado_em_outro_pet_shop_volta_a_grade_com_a_mensagem(movel):
    """Fora do segundo toque, a recusa do pet é a grade com o motivo — nunca 500."""
    criar_agendamento(
        movel,
        datetime.datetime.combine(DIA, datetime.time(11), tzinfo=fuso_parede()),
        datetime.datetime.combine(DIA, datetime.time(12), tzinfo=fuso_parede()),
        profissional=movel.profissional_a,
        status=StatusAgendamento.AGENDADO,
    )
    _pronto(movel, movel.thor)
    _escolher_parada(movel, movel.parada_a, movel.thor)

    resposta = _postar(movel)

    assert resposta.status_code == 302 and resposta["Location"].endswith("/horario/")
    pagina = _texto(movel.client.get(resposta["Location"]).content.decode())
    assert "Thor já tem um agendamento às 11h nesse dia." in pagina
    assert not _novas(movel).exists()


# ─── T-071: a chave que vale é sempre a aprovada (§17.11.19 B15, 15a, C16) ───


@pytest.mark.django_db
def test_chave_nova_pendente_nunca_aparece_ao_tutor_ate_a_aprovacao(movel):
    """A troca pedida não muda o checkout nem a *"Reserva criada"*: o tutor paga pela
    chave aprovada, com a razão social para conferir (B14). Aprovada, a mesma página
    passa a mostrar a nova."""
    from django.contrib.auth import get_user_model

    from fornecedores import mudancas
    from fornecedores.chave_pix import TipoDeChave
    from fornecedores.models import AcaoAdministrativa

    mudancas.pedir_troca_de_chave_pix(movel.empresa_a, TipoDeChave.EMAIL, "nova@empresa-a.test", confirmou=True)
    _pronto(movel, movel.thor)
    _escolher_parada(movel, movel.parada_a, movel.thor)

    confirmar = _texto(_confirmar(movel))
    reserva = _reserva_criada(_postar(movel))
    pagina = _texto(movel.client.get(f"/reservas/{reserva.uuid}/").content.decode())

    assert "nova@empresa-a.test" not in confirmar and "nova@empresa-a.test" not in pagina
    assert "Chave Pix 11.111.111/0001-11" in pagina
    assert "Confira se o recebedor é Empresa A Banho e Tosa Ltda" in pagina

    equipe = get_user_model().objects.create_user(username="equipe@auzza.test", is_staff=True)
    mudancas.aprovar_mudanca(movel.fornecedor, AcaoAdministrativa.Mudanca.CHAVE_PIX, equipe, esperado="nova@empresa-a.test")
    depois = _texto(movel.client.get(f"/reservas/{reserva.uuid}/").content.decode())

    assert "Chave Pix nova@empresa-a.test" in depois and "11.111.111/0001-11" not in depois


@pytest.mark.django_db
def test_primeira_chave_pendente_segue_recusando_o_checkout_ate_aprovar(movel):
    """15a (A55): a empresa que já existia sem chave pede a primeira; até a dona
    aprovar não há chave aprovada, e o checkout recusa como hoje."""
    from django.contrib.auth import get_user_model

    from fornecedores import mudancas
    from fornecedores.chave_pix import TipoDeChave
    from fornecedores.models import AcaoAdministrativa

    Empresa.objects.filter(pk=movel.empresa_a.pk).update(chave_pix=None)
    movel.empresa_a.refresh_from_db()
    mudancas.pedir_troca_de_chave_pix(movel.empresa_a, TipoDeChave.EMAIL, "primeira@empresa-a.test", confirmou=True)
    _pronto(movel, movel.thor)
    _escolher_parada(movel, movel.parada_a, movel.thor)

    antes = _texto(_confirmar(movel))
    assert "Esse pet shop não está recebendo agendamentos." in antes
    assert "primeira@empresa-a.test" not in antes

    equipe = get_user_model().objects.create_user(username="equipe@auzza.test", is_staff=True)
    # O POST também recusa antes da aprovação, não só a tela.
    recusado = movel.client.post(f"{_base(movel.fornecedor)}/confirmar/", {"pagamento": "PIX", "conferencia": "x"})
    assert recusado.status_code == 200 and not _novas(movel).exists()

    mudancas.aprovar_mudanca(
        movel.fornecedor, AcaoAdministrativa.Mudanca.CHAVE_PIX, equipe, esperado="primeira@empresa-a.test"
    )
    reserva = _reserva_criada(_postar(movel))

    assert "Chave Pix primeira@empresa-a.test" in _texto(movel.client.get(f"/reservas/{reserva.uuid}/").content.decode())
