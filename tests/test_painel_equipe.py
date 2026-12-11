"""Painel da equipe (T-065, `docs/arch/telas.md` §17.11.18 · `painel-equipe.html`
P1–P6, T1–T5) — só leitura, só para o superusuário.

O que se prova, por risco:
- **a porta** (§16): o painel cruza todas as empresas — tutor, dono, `OPERADOR` e
  `is_staff` sem superusuário levam 403;
- **cada número bate com o banco**, inclusive os controles que NÃO podem contar
  (outro dia, outro status, dois pets na mesma reserva);
- **Pix aguardando** pela hora em que expira, com o selo a 5 min ou menos e a
  borda dos 20 min, com o relógio congelado;
- **Clientes**: recorrente por reserva, "Cliente do app" só com concluído em
  OUTRO pet shop, cancelado e não comparecimento fora, e os períodos de 7 e 30 dias;
- **"Ainda não disponível"** onde a origem do dado ainda não existe — nunca zero.

O relógio é o da suíte: quarta, 16/09/2026, 9h de parede (`tests/apoio_agenda.py`).
"""

import datetime
import re

import pytest
from django.contrib.auth import get_user_model

from agendamentos.models import (
    Agendamento,
    AgendamentoEvento,
    AtorTipo,
    BuscaSemResultado,
    Origem,
    ParadaMovel,
    Reserva,
    StatusAgendamento,
    TipoEvento,
)
from agendamentos.services import painel_equipe as painel
from contas.models import PerfilCliente
from fornecedores.models import Profissional
from nucleo.tempo import fuso_parede
from pets.models import Raca
from pets.services import criar_pet
from regioes.models import Regiao
from tests.apoio_agenda import AGORA, HOJE
from tests.apoio_celular import celular_unico

URL = "/equipe/"
URL_PIX = "/equipe/pix/"
URL_CLIENTES = "/equipe/clientes/"
URL_DEMANDA = "/equipe/demanda/"
TODAS = (URL, URL_PIX, URL_CLIENTES, URL_DEMANDA)


def local_(dia, hora, minuto=0):
    return datetime.datetime.combine(dia, datetime.time(hora, minuto), tzinfo=fuso_parede())


def dia_(delta):
    return HOJE + datetime.timedelta(days=delta)


def _agendar(reserva, pet, inicio, *, status=StatusAgendamento.AGENDADO, valor=9000, profissional=None, van=None, parada=None):
    """INSERT direto, como em `test_tela_meus_agendamentos.py`: o que se testa é a
    leitura, não a criação da reserva."""
    return Agendamento.objects.create(
        reserva=reserva,
        pet=pet,
        profissional=profissional,
        van=van,
        parada_movel=parada,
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


def _evento(agendamento, de, para, origem, *, ator=AtorTipo.CLIENTE):
    return AgendamentoEvento.objects.create(
        agendamento=agendamento,
        tipo=TipoEvento.TRANSICAO,
        de_status=de,
        para_status=para,
        ator_tipo=ator,
        origem=origem,
    )


def _tutor(nome, telefone=None):
    Usuario = get_user_model()
    cliente = PerfilCliente.objects.create(user=Usuario.objects.create_user(username=nome), telefone=telefone or celular_unico())
    pet = criar_pet(
        cliente=cliente,
        nome=f"Pet de {nome}",
        especie="CAO",
        raca=Raca.objects.get(nome="Labrador Retriever", especie="CAO"),
        peso_kg="30.00",
        data_nascimento=datetime.date(2022, 1, 1),
    )
    return cliente, pet


@pytest.fixture
def cenario(duas_empresas, relogio):
    """`duas_empresas` com o relógio congelado ANTES de criar qualquer reserva — o
    `criado_em` dela é o relógio, e o prazo do Pix conta dele."""
    return duas_empresas


@pytest.fixture
def equipe(client, db):
    usuario = get_user_model().objects.create_superuser(username="equipe@auzza")
    client.force_login(usuario)
    return usuario


def _segundo_profissional(d):
    """O segundo pet da mesma reserva no Pet Shop, em paralelo: outro profissional,
    senão a exclusion constraint recusa no fim do teste."""
    return Profissional.objects.create(fornecedor=d.fornecedor_a_fixo, nome="Rafael", funcao=Profissional.Funcao.ATENDE)


def _reserva(fornecedor, cliente, pet, inicio, **kwargs):
    reserva = Reserva.objects.create(fornecedor=fornecedor, cliente=cliente)
    return reserva, _agendar(reserva, pet, inicio, **kwargs)


# ─── a porta ───


@pytest.mark.parametrize("url", TODAS)
def test_tutor_recebe_403(client, cenario, url):
    cliente, _ = _tutor("tutor")
    client.force_login(cliente.user)

    assert client.get(url).status_code == 403


@pytest.mark.parametrize("url", TODAS)
@pytest.mark.parametrize("membro", ["membro_dono_a", "membro_operador_a_fixo"])
def test_fornecedor_recebe_403(client, cenario, url, membro):
    client.force_login(getattr(cenario, membro).user)

    assert client.get(url).status_code == 403


def test_staff_sem_superusuario_recebe_403(client, cenario):
    """`is_staff` entra no Admin; o painel é só do superusuário (§17.11.18)."""
    usuario = get_user_model().objects.create_user(username="staff", is_staff=True)
    client.force_login(usuario)

    assert client.get(URL).status_code == 403


def test_anonimo_vai_para_o_login(client, db):
    resposta = client.get(URL)

    assert resposta.status_code == 302
    assert resposta.url.startswith("/entrar/")


@pytest.mark.parametrize("url", TODAS)
def test_superusuario_entra_com_o_banco_vazio(client, equipe, relogio, url):
    """Banco sem reserva, sem busca e sem cidade: todas as telas abrem, sem erro."""
    assert client.get(url).status_code == 200


# ─── Hoje ───


def test_reservas_para_hoje_por_tipo_contam_reserva_e_so_pix_confirmado(cenario):
    d = cenario
    cliente, pet = _tutor("ana")
    _, outro_pet = _tutor("bia")
    parada = ParadaMovel.objects.create(
        fornecedor=d.fornecedor_a_movel, regiao=d.regiao, data=HOJE, horario_inicio=datetime.time(9), vagas=3
    )
    # Pet Shop: uma reserva com DOIS pets hoje = 1 reserva.
    reserva, _ = _reserva(d.fornecedor_a_fixo, cliente, pet, local_(HOJE, 14), profissional=d.profissional_a)
    _agendar(reserva, outro_pet, local_(HOJE, 14), profissional=_segundo_profissional(d))
    # Pet Shop da outra empresa, já concluída hoje: conta (o painel cruza empresas).
    _reserva(d.fornecedor_b_fixo, cliente, pet, local_(HOJE, 8), status=StatusAgendamento.CONCLUIDO, profissional=d.profissional_b)
    # Pet Móvel em andamento hoje.
    _reserva(d.fornecedor_a_movel, cliente, pet, local_(HOJE, 9), status=StatusAgendamento.EM_ANDAMENTO, van=d.van_a, parada=parada)
    # Controles — não contam: amanhã; aguardando Pix; cancelada; não comparecimento.
    _reserva(d.fornecedor_a_fixo, cliente, pet, local_(dia_(1), 14), profissional=d.profissional_a)
    _reserva(d.fornecedor_a_fixo, cliente, pet, local_(HOJE, 16), status=StatusAgendamento.AGUARDANDO_PAGAMENTO, profissional=d.profissional_a)
    _reserva(d.fornecedor_a_fixo, cliente, pet, local_(HOJE, 17), status=StatusAgendamento.CANCELADO, profissional=d.profissional_a)
    _reserva(d.fornecedor_a_fixo, cliente, pet, local_(HOJE, 18), status=StatusAgendamento.NAO_COMPARECEU, profissional=d.profissional_a)

    hoje = painel.hoje()

    assert hoje.dia == HOJE
    assert (hoje.reservas_pet_shop, hoje.reservas_pet_movel, hoje.reservas) == (2, 1, 3)


def test_hoje_vira_meia_noite_de_parede_e_nao_de_greenwich(cenario, relogio):
    """23h30 de quarta em São Paulo já é quinta em UTC: o atendimento de quarta às
    8h ainda é "hoje", e o de quinta às 8h ainda não."""
    d = cenario
    cliente, pet = _tutor("ana")
    _reserva(d.fornecedor_a_fixo, cliente, pet, local_(HOJE, 8), profissional=d.profissional_a)
    _reserva(d.fornecedor_a_fixo, cliente, pet, local_(dia_(1), 8), profissional=d.profissional_a)
    relogio.momento = local_(HOJE, 23, 30)

    assert painel.hoje().reservas_pet_shop == 1


def test_cancelamentos_de_hoje_por_quem_cancelou_e_por_reserva(cenario, relogio):
    d = cenario
    cliente, pet = _tutor("ana")
    _, outro_pet = _tutor("bia")
    # Dois pets da mesma reserva cancelados pelo cliente = 1.
    reserva, a1 = _reserva(d.fornecedor_a_fixo, cliente, pet, local_(dia_(3), 14), status=StatusAgendamento.CANCELADO, profissional=d.profissional_a)
    a2 = _agendar(reserva, outro_pet, local_(dia_(3), 14), status=StatusAgendamento.CANCELADO, profissional=d.profissional_a)
    _evento(a1, StatusAgendamento.AGENDADO, StatusAgendamento.CANCELADO, Origem.CLIENTE)
    _evento(a2, StatusAgendamento.AGENDADO, StatusAgendamento.CANCELADO, Origem.CLIENTE)
    # Pelo pet shop — a ORIGEM decide, não o ator (§3.7.4): a recusa por atraso é
    # clicada pelo cliente e é do fornecedor.
    _, b = _reserva(d.fornecedor_b_fixo, cliente, pet, local_(dia_(2), 10), status=StatusAgendamento.CANCELADO, profissional=d.profissional_b)
    _evento(b, StatusAgendamento.AGENDADO, StatusAgendamento.CANCELADO, Origem.FORNECEDOR, ator=AtorTipo.CLIENTE)
    # Controles: cancelamento de ONTEM não conta; não comparecimento não é cancelamento.
    relogio.momento = AGORA - datetime.timedelta(days=1)
    _, ontem = _reserva(d.fornecedor_a_fixo, cliente, pet, local_(dia_(4), 10), status=StatusAgendamento.CANCELADO, profissional=d.profissional_a)
    _evento(ontem, StatusAgendamento.AGENDADO, StatusAgendamento.CANCELADO, Origem.CLIENTE)
    relogio.momento = AGORA
    _, faltou = _reserva(d.fornecedor_a_fixo, cliente, pet, local_(HOJE, 7), status=StatusAgendamento.NAO_COMPARECEU, profissional=d.profissional_a)
    _evento(faltou, StatusAgendamento.AGENDADO, StatusAgendamento.NAO_COMPARECEU, Origem.CLIENTE, ator=AtorTipo.FORNECEDOR)

    hoje = painel.hoje()

    assert hoje.cancelamentos == [("pelo cliente", 1), ("pelo pet shop", 1)]
    assert hoje.total_cancelamentos == 2
    assert hoje.nao_comparecimentos == 1


def test_expiradas_sem_pix_conta_so_expirado(cenario):
    d = cenario
    cliente, pet = _tutor("ana")
    _, expirou = _reserva(d.fornecedor_a_fixo, cliente, pet, local_(dia_(1), 14), status=StatusAgendamento.EXPIRADO, profissional=d.profissional_a)
    _evento(expirou, StatusAgendamento.AGUARDANDO_PAGAMENTO, StatusAgendamento.EXPIRADO, Origem.SISTEMA, ator=AtorTipo.SISTEMA)
    # Controle: o Pix confirmado (AGUARDANDO_PAGAMENTO → AGENDADO) não é expiração.
    _, pagou = _reserva(d.fornecedor_a_fixo, cliente, pet, local_(dia_(1), 15), profissional=d.profissional_a)
    _evento(pagou, StatusAgendamento.AGUARDANDO_PAGAMENTO, StatusAgendamento.AGENDADO, Origem.FORNECEDOR, ator=AtorTipo.FORNECEDOR)

    assert painel.hoje().expiradas == 1


# ─── Pix aguardando ───


def _pix_criado_ha(relogio, minutos, fornecedor, cliente, pet, inicio, **kwargs):
    relogio.momento = AGORA - datetime.timedelta(minutes=minutos)
    reserva, _ = _reserva(fornecedor, cliente, pet, inicio, status=StatusAgendamento.AGUARDANDO_PAGAMENTO, **kwargs)
    relogio.momento = AGORA
    return reserva


def test_pix_aguardando_pela_hora_em_que_expira_com_selo_a_5_min(cenario, relogio):
    d = cenario
    cliente, pet = _tutor("ana")
    p = {"fornecedor": d.fornecedor_a_fixo, "cliente": cliente, "pet": pet, "profissional": d.profissional_a}
    ha_14 = _pix_criado_ha(relogio, 14, inicio=local_(dia_(1), 10), **p)
    ha_19 = _pix_criado_ha(relogio, 19, inicio=local_(dia_(3), 10), **p)
    ha_15 = _pix_criado_ha(relogio, 15, inicio=local_(HOJE, 16), **p)
    # Controles: passou dos 20 min (sai da lista); exatamente 20 (já expirou);
    # Pix já confirmado (AGENDADO), criado há 2 min.
    _pix_criado_ha(relogio, 21, inicio=local_(dia_(1), 11), **p)
    _pix_criado_ha(relogio, 20, inicio=local_(dia_(1), 12), **p)
    relogio.momento = AGORA - datetime.timedelta(minutes=2)
    _reserva(d.fornecedor_a_fixo, cliente, pet, local_(dia_(1), 13), profissional=d.profissional_a)
    relogio.momento = AGORA

    lista = painel.pix_aguardando()

    assert [item.reserva for item in lista] == [ha_19, ha_15, ha_14]
    assert [item.minutos_restantes for item in lista] == [1, 5, 6]
    assert [item.expirando for item in lista] == [True, True, False]
    assert lista[0].expira_em == AGORA + datetime.timedelta(minutes=1)


def test_pix_aguardando_soma_os_pets_e_o_taxi_dog(cenario, relogio):
    d = cenario
    cliente, pet = _tutor("ana")
    _, outro_pet = _tutor("bia")
    reserva = _pix_criado_ha(relogio, 3, d.fornecedor_a_fixo, cliente, pet, local_(dia_(1), 10), profissional=d.profissional_a, valor=9000)
    _agendar(reserva, outro_pet, local_(dia_(1), 10), status=StatusAgendamento.AGUARDANDO_PAGAMENTO, profissional=_segundo_profissional(d), valor=5000)
    reserva.taxi_dog = True
    reserva.taxi_dog_valor_centavos = 2000
    reserva.endereco_cep = "09000000"
    reserva.endereco_logradouro = "Rua das Flores"
    reserva.endereco_numero = "120"
    reserva.endereco_complemento = ""
    reserva.endereco_bairro_texto = ""
    reserva.endereco_regiao = d.regiao
    reserva.save()

    (item,) = painel.pix_aguardando()

    assert item.valor_centavos == 16000
    assert [p.nome for p in item.pets] == ["Pet de ana", "Pet de bia"]


def test_tela_do_pix_mostra_o_selo_e_o_valor(client, equipe, cenario, relogio):
    d = cenario
    cliente, pet = _tutor("ana", telefone="11988881234")
    _pix_criado_ha(relogio, 19, d.fornecedor_a_fixo, cliente, pet, local_(dia_(1), 15), profissional=d.profissional_a, valor=12000)

    html = client.get(URL_PIX).content.decode()

    assert "R$ 120,00" in html
    assert "(11) 98888-1234" in html
    assert "às 9h01" in html  # criada às 8h41, expira às 9h01
    assert "data-expirando" in html
    assert "em 1 min" in html


# ─── Clientes ───


def _concluido(d, fornecedor, cliente, pet, inicio, **kwargs):
    recurso = {"profissional": d.profissional_a if fornecedor == d.fornecedor_a_fixo else d.profissional_b}
    return _reserva(fornecedor, cliente, pet, inicio, status=StatusAgendamento.CONCLUIDO, **{**recurso, **kwargs})


def test_clientes_recorrente_novo_no_app_e_cliente_do_app(cenario):
    d = cenario
    a, b = d.fornecedor_a_fixo, d.fornecedor_b_fixo
    ana, pet_ana = _tutor("ana")  # 2 reservas concluídas em A → recorrente; e 1 em B → cliente do app
    bia, pet_bia = _tutor("bia")  # 2 concluídas em A, só lá → recorrente, sem o selo
    rafa, pet_rafa = _tutor("rafa")  # 1 só, em A → novo no app
    tata, pet_tata = _tutor("tata")  # 1 em B (antiga) e 1 em A (no período) → novo no pet shop, cliente do app
    _concluido(d, a, ana, pet_ana, local_(dia_(-40), 10))
    _concluido(d, a, ana, pet_ana, local_(dia_(-2), 10))
    _concluido(d, b, ana, pet_ana, local_(dia_(-60), 10))
    _concluido(d, a, bia, pet_bia, local_(dia_(-3), 10))
    _concluido(d, a, bia, pet_bia, local_(dia_(-1), 10))
    _concluido(d, a, rafa, pet_rafa, local_(dia_(-1), 11))
    _concluido(d, b, tata, pet_tata, local_(dia_(-90), 10))
    _concluido(d, a, tata, pet_tata, local_(dia_(-4), 12))

    resultado = painel.clientes(7)

    linhas = {(painel.nome_do_tutor(linha.cliente), linha.fornecedor.nome): linha for linha in resultado.linhas}
    # O período escolhe quem aparece: a conclusão em B de ana e de tata é antiga.
    assert set(linhas) == {("ana", "A Fixo"), ("bia", "A Fixo"), ("rafa", "A Fixo"), ("tata", "A Fixo")}
    assert (linhas["ana", "A Fixo"].classificacao, linhas["ana", "A Fixo"].cliente_do_app) == (painel.RECORRENTE, True)
    assert (linhas["bia", "A Fixo"].classificacao, linhas["bia", "A Fixo"].cliente_do_app) == (painel.RECORRENTE, False)
    assert (linhas["rafa", "A Fixo"].classificacao, linhas["rafa", "A Fixo"].cliente_do_app) == (painel.NOVO_NO_APP, False)
    assert (linhas["tata", "A Fixo"].classificacao, linhas["tata", "A Fixo"].cliente_do_app) == (painel.NOVO_NO_PET_SHOP, True)
    assert linhas["ana", "A Fixo"].concluidos_ali == 2
    assert (resultado.novos_no_app, resultado.novos_no_pet_shop, resultado.recorrentes) == (1, 1, 2)


def test_recorrente_conta_por_reserva_e_so_concluido(cenario):
    """Controle: dois pets na mesma reserva = 1; cancelado e não comparecimento
    não contam — nem para recorrente, nem para "Cliente do app"."""
    d = cenario
    ana, pet = _tutor("ana")
    _, outro_pet = _tutor("bia")
    reserva, _ = _concluido(d, d.fornecedor_a_fixo, ana, pet, local_(dia_(-1), 10))
    _agendar(reserva, outro_pet, local_(dia_(-1), 10), status=StatusAgendamento.CONCLUIDO, profissional=d.profissional_a)
    _reserva(d.fornecedor_a_fixo, ana, pet, local_(dia_(-5), 10), status=StatusAgendamento.CANCELADO, profissional=d.profissional_a)
    _reserva(d.fornecedor_a_fixo, ana, pet, local_(dia_(-6), 10), status=StatusAgendamento.NAO_COMPARECEU, profissional=d.profissional_a)
    _reserva(d.fornecedor_b_fixo, ana, pet, local_(dia_(-8), 10), status=StatusAgendamento.CANCELADO, profissional=d.profissional_b)

    (linha,) = painel.clientes(7).linhas

    assert linha.concluidos_ali == 1
    assert linha.classificacao == painel.NOVO_NO_APP
    assert linha.cliente_do_app is False


def test_clientes_7_e_30_dias(client, equipe, cenario):
    d = cenario
    ana, pet_ana = _tutor("ana")
    bia, pet_bia = _tutor("bia")
    _concluido(d, d.fornecedor_a_fixo, ana, pet_ana, local_(dia_(-3), 10))
    _concluido(d, d.fornecedor_a_fixo, bia, pet_bia, local_(dia_(-20), 10))

    assert len(painel.clientes(7).linhas) == 1
    assert len(painel.clientes(30).linhas) == 2
    assert client.get(URL_CLIENTES).context["clientes"].dias == 7
    assert client.get(URL_CLIENTES, {"dias": 30}).context["clientes"].dias == 30
    # Período fora do seletor (URL editada à mão) cai no padrão, sem 500.
    assert client.get(URL_CLIENTES, {"dias": "999"}).context["clientes"].dias == 7
    assert client.get(URL, {"clientes": "abc"}).context["clientes"].dias == 7


# ─── Demanda ───


def test_demanda_soma_na_cidade_com_7_e_30_dias(cenario, relogio):
    cidade = cenario.regiao
    bairro = Regiao.objects.create(nome="Centro", uf="SP", tipo=Regiao.Tipo.BAIRRO, pai=cidade)
    parada = Regiao.objects.create(nome="Cidade Parada", uf="SP", tipo=Regiao.Tipo.CIDADE)
    Regiao.objects.create(nome="Cidade Inativa", uf="SP", tipo=Regiao.Tipo.CIDADE, ativa=False)
    BuscaSemResultado.objects.create(regiao=cidade)
    BuscaSemResultado.objects.create(regiao=bairro)  # conta na cidade dele
    relogio.momento = AGORA - datetime.timedelta(days=10)
    BuscaSemResultado.objects.create(regiao=cidade)  # fora dos 7, dentro dos 30
    relogio.momento = AGORA - datetime.timedelta(days=40)
    BuscaSemResultado.objects.create(regiao=cidade)  # fora dos dois
    relogio.momento = AGORA

    # As cidades do piloto vêm da migration de dados e entram com 0, como a "parada".
    sete, trinta = painel.demanda(7), painel.demanda(30)
    assert sete[0] == (cidade, 2) and trinta[0] == (cidade, 3)
    assert (parada, 0) in sete and (parada, 0) in trinta
    assert all(n == 0 for _, n in sete[1:])
    assert "Cidade Inativa" not in {c.nome for c, _ in sete} | {c.nome for c, _ in trinta}
    assert bairro not in {c for c, _ in sete}  # o bairro soma na cidade, não vira linha
    por_dia = painel.demanda_por_dia(30)
    assert por_dia == [(HOJE, [(cidade, 2)]), (dia_(-10), [(cidade, 1)])]


# ─── a visão geral ───


def _linha(html, nome):
    """O trecho de uma linha do bloco, de `data-linha="{nome}"` até o fim do `<div>`."""
    return re.search(rf'data-linha="{nome}".*?</div>', html, re.S).group(0)


def test_visao_geral_mostra_os_numeros_do_banco(client, equipe, cenario, relogio):
    d = cenario
    cliente, pet = _tutor("ana")
    _reserva(d.fornecedor_a_fixo, cliente, pet, local_(HOJE, 14), profissional=d.profissional_a)
    _reserva(d.fornecedor_b_fixo, cliente, pet, local_(HOJE, 15), profissional=d.profissional_b)
    _pix_criado_ha(relogio, 19, d.fornecedor_a_fixo, cliente, pet, local_(dia_(1), 15), profissional=d.profissional_a)
    _, c = _reserva(d.fornecedor_a_fixo, cliente, pet, local_(dia_(2), 15), status=StatusAgendamento.CANCELADO, profissional=d.profissional_a)
    _evento(c, StatusAgendamento.AGENDADO, StatusAgendamento.CANCELADO, Origem.CLIENTE)
    _concluido(d, d.fornecedor_a_fixo, cliente, pet, local_(dia_(-1), 10))
    BuscaSemResultado.objects.create(regiao=d.regiao)

    html = client.get(URL).content.decode()

    assert re.search(r">\s*2\s*</dd>", _linha(html, "reservas"))
    assert "0 Pet Móvel · 2 Pet Shop" in _linha(html, "reservas")
    assert re.search(r">\s*1\s*</dd>", _linha(html, "pix"))
    assert "data-expirando" in _linha(html, "pix")
    assert "1 pelo cliente" in _linha(html, "cancelamentos")
    assert re.search(r">\s*1\s*</dd>", _linha(html, "novos-no-app"))
    assert re.search(r'data-cidade="Cidade Teste".*?>\s*1\s*</dd>', html, re.S)
    assert "4 ativos no piloto" in html


def test_blocos_sem_origem_dizem_ainda_nao_disponivel_e_nunca_zero(client, equipe, cenario):
    """Mensagens e Saúde (G120), o resto de Fornecedores (T-018, T-035) e
    "Expiradas sem Pix" (T-067): o bloco ainda não mostra o dado."""
    html = client.get(URL).content.decode()

    for bloco in ("mensagens", "saude", "fornecedores"):
        trecho = re.search(rf'data-bloco="{bloco}".*?</section>', html, re.S).group(0)
        assert "Ainda não disponível" in trecho
        assert not re.search(r">\s*0\s*<", trecho)
    # A T-022 e a T-021 já entraram: o que falta é ligar o bloco ao dado (G120,
    # fechamento da E6), e o texto não pode seguir esperando por elas.
    for bloco in ("mensagens", "saude"):
        trecho = re.search(rf'data-bloco="{bloco}".*?</section>', html, re.S).group(0)
        assert "G120" in trecho
        assert "T-022" not in trecho and "T-021" not in trecho
    expiradas = _linha(html, "expiradas")
    assert "Ainda não disponível" in expiradas
    assert "T-067" in expiradas
    # O link para a lista some enquanto não há dado (P2).
    assert "/equipe/mensagens" not in html and "/equipe/saude" not in html


def test_expiradas_aparecem_quando_a_origem_existir(client, equipe, cenario, monkeypatch):
    """Quando a T-067 tirar a linha de `AINDA_NAO_DISPONIVEL`, o número aparece."""
    monkeypatch.delitem(painel.AINDA_NAO_DISPONIVEL, "expiradas")

    expiradas = _linha(client.get(URL).content.decode(), "expiradas")

    assert "passaram dos 20 min" in expiradas
    assert re.search(r">\s*0\s*</dd>", expiradas)


def test_ver_reservas_de_hoje_leva_ao_admin_filtrado_pelo_dia(client, equipe, cenario):
    html = client.get(URL).content.decode()

    assert "/admin/agendamentos/agendamento/?inicio__day=16&amp;inicio__month=9&amp;inicio__year=2026" in html
    assert client.get("/admin/agendamentos/agendamento/?inicio__day=16&inicio__month=9&inicio__year=2026").status_code == 200


# ─── os filtros novos ───


@pytest.mark.parametrize(
    ("numero", "esperado"),
    [
        ("11988881234", "(11) 98888-1234"),
        ("1144445555", "(11) 4444-5555"),
        ("(11) 98888-1234", "(11) 98888-1234"),
        # Fora de 10 ou 11 dígitos, ou com letra: como está, nunca adivinhado.
        ("988881234", "988881234"),
        ("+55 11 98888-1234", "+55 11 98888-1234"),
        ("ramal 12", "ramal 12"),
    ],
)
def test_telefone(numero, esperado):
    from nucleo.templatetags.apresentacao import telefone

    assert telefone(numero) == esperado


def test_dia_e_hora_em_hora_de_parede_e_recusa_naive():
    from nucleo.templatetags.apresentacao import dia_e_hora

    # 23h30 de quarta em São Paulo é quinta em UTC — a tela diz quarta.
    assert dia_e_hora(local_(HOJE, 23, 30)) == "qua 16/09 · 23h30"
    with pytest.raises(ValueError):
        dia_e_hora(datetime.datetime(2026, 9, 16, 15))


def test_so_a_view_do_painel_importa_o_servico_sem_escopo():
    """`painel_equipe` cruza todas as empresas e não tem `.para(membro)` — a porta
    é o `exige_superusuario` da view. §16.1: "se ficar na view, a próxima view
    esquece". Este teste é o lembrete: tela de fornecedor que reaproveitar o
    serviço (o "Pix aguardando" da agenda do dia, por exemplo) mostraria a um dono
    o Pix e os tutores das outras empresas. Quem precisar do mesmo número numa
    tela de fornecedor escreve a consulta com `.para(membro)`."""
    import pathlib

    raiz = pathlib.Path(__file__).resolve().parent.parent
    permitidos = {raiz / "agendamentos" / "views_equipe.py", raiz / "agendamentos" / "services" / "painel_equipe.py"}
    importadores = {
        caminho
        for caminho in raiz.rglob("*.py")
        if ".venv" not in caminho.parts
        and "node_modules" not in caminho.parts
        and caminho.parent.name != "tests"
        and "painel_equipe" in caminho.read_text(encoding="utf-8")
    }

    assert importadores <= permitidos, sorted(map(str, importadores - permitidos))


def test_cancelamento_pelo_pedido_de_remarcacao_aparece_separado(cenario, relogio):
    """G61 (T-024) — o cancelamento pelo pedido de remarcação não é do cliente nem
    do pet shop: aparece separado nos relatórios."""
    d = cenario
    cliente, pet = _tutor("ana")
    _, a = _reserva(d.fornecedor_a_fixo, cliente, pet, local_(dia_(3), 14), status=StatusAgendamento.CANCELADO, profissional=d.profissional_a)
    _evento(a, StatusAgendamento.AGENDADO, StatusAgendamento.CANCELADO, Origem.MUDANCA_AGENDA_FORNECEDOR, ator=AtorTipo.CLIENTE)

    assert painel.hoje().cancelamentos == [("por mudança na agenda do pet shop", 1)]
