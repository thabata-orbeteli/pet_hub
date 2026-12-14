"""Limite de tentativas (T-041) — `docs/arch/seguranca-lgpd.md` §16.6, G52, `docs/status.md`
A18, A29, A30, A50; telas `conta-tutor.html` 3 e `busca.html` 17 / B5.

Cada rota: passar do limite → 429 com a linha *"Muitas tentativas…"*; abaixo dele, passa
(o controle). Os limites ficam pequenos no teste pelo registro de parâmetros (§4.12)."""

import datetime
import logging
import threading
import time
import urllib.error

import pytest
from django.contrib.auth import get_user_model
from django.core import mail

from contas import conta_tutor, limites
from contas.models import ContadorDeTentativas, PerfilCliente
from fornecedores.models import Fornecedor
from nucleo.parametros import REGISTRO, Parametro
from regioes import cep as servico_de_cep
from regioes import viacep
from regioes.models import Regiao

SENHA = "cachorro-feliz-2026"
SENHA_NOVA = "gato-contente-2027"
CELULAR = "11912345678"
EMAIL = "ana.souza@email.com"

ENTRAR = "/entrar/"
ADMIN_ENTRAR = "/admin/login/"
CRIAR_CONTA = "/criar-conta/"
ESQUECI = "/entrar/esqueci-a-senha/"
ESCOLHER_REGIAO = "/busca/regiao/"

MUITAS = "Muitas tentativas. Tente de novo em"

# 12:03:30 UTC: a janela de 15 min começou às 12:00 e vira às 12:15 — faltam 11,5 min → "12 min".
MOMENTO = datetime.datetime(2026, 12, 14, 12, 3, 30, tzinfo=datetime.UTC)


def _limite(monkeypatch, nome, valor):
    monkeypatch.setitem(REGISTRO, nome, Parametro(valor, "teste", "teste"))


@pytest.fixture
def tutora(db):
    return conta_tutor.criar_conta_tutor("Ana Souza", CELULAR, EMAIL, SENHA)


def _entrar(client, identificador, senha=SENHA, ip="10.0.0.1", url=ENTRAR, **extra):
    return client.post(url, {"username": identificador, "password": senha, **extra}, REMOTE_ADDR=ip)


def _html(resposta):
    return resposta.content.decode()


# ─── Entrar ───


def test_entrar_abaixo_do_limite_passa_e_acima_recusa_com_429(client, tutora, monkeypatch):
    _limite(monkeypatch, "LIMITE_ENTRAR_POR_IDENTIFICADOR", 3)

    for _ in range(3):  # controle: as três dentro do limite respondem normalmente
        assert _entrar(client, EMAIL, "senha-errada").status_code == 200

    resposta = _entrar(client, EMAIL)  # a quarta, mesmo com a senha CERTA

    assert resposta.status_code == 429
    assert MUITAS in _html(resposta)
    assert "_auth_user_id" not in client.session
    assert f'value="{EMAIL}"' in _html(resposta)  # o que foi digitado continua lá


def test_entrar_com_a_senha_certa_dentro_do_limite_entra(client, tutora, monkeypatch):
    _limite(monkeypatch, "LIMITE_ENTRAR_POR_IDENTIFICADOR", 3)
    _entrar(client, EMAIL, "senha-errada")
    _entrar(client, EMAIL, "senha-errada")

    assert _entrar(client, EMAIL).status_code == 302
    assert client.session["_auth_user_id"] == str(tutora.pk)


def test_o_limite_do_identificador_vale_de_qualquer_ip_e_por_qualquer_grafia(client, tutora, monkeypatch):
    """Celular e e-mail são chaves diferentes, mas cada um conta igual digitado de qualquer jeito."""
    _limite(monkeypatch, "LIMITE_ENTRAR_POR_IDENTIFICADOR", 2)
    _entrar(client, "(11) 91234-5678", "x1", ip="10.0.0.1")
    _entrar(client, "+55 11 91234-5678", "x2", ip="10.0.0.2")

    assert _entrar(client, CELULAR, ip="10.0.0.3").status_code == 429
    assert _entrar(client, EMAIL, ip="10.0.0.4").status_code == 302  # o e-mail ainda não passou


def test_o_limite_do_ip_vale_para_qualquer_identificador(client, tutora, monkeypatch):
    _limite(monkeypatch, "LIMITE_ENTRAR_POR_IP", 2)
    _entrar(client, "outra@email.com", "x")
    _entrar(client, "11987654321", "x")

    assert _entrar(client, EMAIL).status_code == 429
    assert _entrar(client, EMAIL, ip="10.0.0.9").status_code == 302  # outro IP: passa


def test_a_linha_diz_quantos_minutos_faltam_e_a_janela_seguinte_zera(client, tutora, monkeypatch, relogio):
    _limite(monkeypatch, "LIMITE_ENTRAR_POR_IDENTIFICADOR", 1)
    relogio.momento = MOMENTO
    _entrar(client, EMAIL, "x")

    resposta = _entrar(client, EMAIL)
    assert resposta.status_code == 429
    assert "Muitas tentativas. Tente de novo em 12 min." in _html(resposta)

    relogio.momento = MOMENTO.replace(minute=14, second=59)  # ainda na mesma janela: 1 min
    assert "Tente de novo em 1 min." in _html(_entrar(client, EMAIL))

    relogio.momento = MOMENTO.replace(minute=15, second=0)  # janela nova
    assert _entrar(client, EMAIL).status_code == 302


# ─── O /admin/login/ (A29) ───


@pytest.fixture
def superusuario(db):
    usuario = get_user_model().objects.create_user(username="equipe", email="equipe@pethub.test", is_staff=True)
    usuario.is_superuser = True
    usuario.set_password(SENHA)
    usuario.save()
    return usuario


def test_admin_login_abaixo_do_limite_entra(client, superusuario, monkeypatch):
    _limite(monkeypatch, "LIMITE_ENTRAR_POR_IDENTIFICADOR", 2)
    _entrar(client, "equipe@pethub.test", "x", url=ADMIN_ENTRAR)

    resposta = _entrar(client, "equipe@pethub.test", url=ADMIN_ENTRAR, next="/admin/")

    assert resposta.status_code == 302
    assert client.session["_auth_user_id"] == str(superusuario.pk)


def test_admin_login_acima_do_limite_recusa_sem_conferir_a_senha(client, superusuario, monkeypatch):
    _limite(monkeypatch, "LIMITE_ENTRAR_POR_IDENTIFICADOR", 2)
    _entrar(client, "equipe@pethub.test", "x", url=ADMIN_ENTRAR)
    _entrar(client, "equipe@pethub.test", "y", url=ADMIN_ENTRAR)

    resposta = _entrar(client, "equipe@pethub.test", url=ADMIN_ENTRAR)  # a senha certa

    assert resposta.status_code == 429
    assert MUITAS in _html(resposta)
    assert "_auth_user_id" not in client.session


def test_admin_login_e_o_site_somam_no_mesmo_contador(client, superusuario, monkeypatch):
    """Senão, o limite do e-mail do superusuário seria o dobro: metade em cada porta."""
    _limite(monkeypatch, "LIMITE_ENTRAR_POR_IDENTIFICADOR", 2)
    _entrar(client, "equipe@pethub.test", "x", url=ENTRAR)
    _entrar(client, "equipe@pethub.test", "y", url=ENTRAR)

    assert _entrar(client, "equipe@pethub.test", url=ADMIN_ENTRAR).status_code == 429


def test_admin_login_get_continua_o_do_admin(client, db):
    resposta = client.get(ADMIN_ENTRAR)

    assert resposta.status_code == 200
    assert 'name="password"' in _html(resposta)


# ─── Criar conta ───


def _criar(client, n, ip="10.0.0.1"):
    return client.post(
        CRIAR_CONTA,
        {"nome": "Bia", "celular": f"1191234{n:04d}", "email": f"bia{n}@email.com", "senha": SENHA},
        REMOTE_ADDR=ip,
    )


def test_criar_conta_abaixo_do_limite_cria_e_acima_recusa(client, db, monkeypatch):
    _limite(monkeypatch, "LIMITE_CRIAR_CONTA_POR_IP", 2)
    assert _criar(client, 1).status_code == 302
    client.logout()
    assert _criar(client, 2).status_code == 302
    client.logout()

    resposta = _criar(client, 3)

    assert resposta.status_code == 429
    assert MUITAS in _html(resposta)
    assert not get_user_model().objects.filter(email="bia3@email.com").exists()
    assert SENHA not in _html(resposta)  # a senha nunca volta para a tela
    assert _criar(client, 4, ip="10.0.0.2").status_code == 302  # outro IP


def test_criar_conta_o_ja_tem_conta_tambem_conta(client, tutora, monkeypatch):
    """O oráculo do *"Este celular já tem conta"* é o motivo do limite (§16.6)."""
    _limite(monkeypatch, "LIMITE_CRIAR_CONTA_POR_IP", 2)
    dados = {"nome": "X", "celular": CELULAR, "email": "x@email.com", "senha": SENHA}
    assert client.post(CRIAR_CONTA, dados).status_code == 200
    assert client.post(CRIAR_CONTA, dados).status_code == 200

    assert client.post(CRIAR_CONTA, dados).status_code == 429


def test_a_conta_do_pet_shop_soma_no_limite_do_criar_conta(client, tutora, monkeypatch):
    """`/para-pet-shops/cadastro/conta/` usa o mesmo formulário e o mesmo *"já tem conta"*:
    sem o mesmo contador, seria a porta para contornar o limite (revisor de segurança)."""
    _limite(monkeypatch, "LIMITE_CRIAR_CONTA_POR_IP", 2)
    dados = {"nome": "X", "celular": CELULAR, "email": "x@email.com", "senha": SENHA}
    assert client.post(CRIAR_CONTA, dados).status_code == 200
    assert client.post("/para-pet-shops/cadastro/conta/", dados).status_code == 200  # controle

    resposta = client.post("/para-pet-shops/cadastro/conta/", dados)

    assert resposta.status_code == 429
    assert MUITAS in _html(resposta)
    assert SENHA not in _html(resposta)


# ─── Esqueci a senha (o "Mandar de novo" é o mesmo POST) ───


def test_link_de_senha_o_mesmo_email_tem_limite_de_qualquer_ip(client, tutora, monkeypatch):
    _limite(monkeypatch, "LIMITE_LINK_SENHA_POR_EMAIL", 2)
    assert client.post(ESQUECI, {"email": EMAIL}, REMOTE_ADDR="10.0.0.1").status_code == 302
    assert client.post(ESQUECI, {"email": " ANA.Souza@Email.com "}, REMOTE_ADDR="10.0.0.2").status_code == 302
    assert len(mail.outbox) == 2

    resposta = client.post(ESQUECI, {"email": EMAIL}, REMOTE_ADDR="10.0.0.3")

    assert resposta.status_code == 429
    assert MUITAS in _html(resposta)
    assert len(mail.outbox) == 2  # a caixa de ninguém enche
    assert client.post(ESQUECI, {"email": "outra@email.com"}, REMOTE_ADDR="10.0.0.3").status_code == 302


def test_link_de_senha_o_ip_tem_limite_para_qualquer_email(client, db, monkeypatch):
    _limite(monkeypatch, "LIMITE_LINK_SENHA_POR_IP", 2)
    client.post(ESQUECI, {"email": "a@email.com"})
    client.post(ESQUECI, {"email": "b@email.com"})

    assert client.post(ESQUECI, {"email": "c@email.com"}).status_code == 429


# ─── Minha conta (A30, T-086) ───


@pytest.fixture
def logada(client, tutora):
    client.force_login(tutora)
    return client


def test_minha_conta_celular_email_e_senha_somam_no_mesmo_limite(logada, tutora, monkeypatch):
    """Todo POST conta: com a própria senha, o *"Este e-mail já tem conta."* testaria
    quantos e-mails quisesse; com a sessão de alguém, quantas senhas quisesse."""
    _limite(monkeypatch, "LIMITE_MINHA_CONTA_POR_USUARIO", 3)
    assert logada.post("/conta/email/", {"email": "nova@email.com", "senha_atual": "errada"}).status_code == 200
    assert logada.post("/conta/celular/", {"celular": "11955554444", "senha_atual": "errada"}).status_code == 200
    assert logada.post("/conta/senha/", {"senha_atual": "errada", "senha_nova": SENHA_NOVA}).status_code == 200

    for rota, dados in (
        ("/conta/email/", {"email": "nova@email.com", "senha_atual": SENHA}),
        ("/conta/celular/", {"celular": "11955554444", "senha_atual": SENHA}),
        ("/conta/senha/", {"senha_atual": SENHA, "senha_nova": SENHA_NOVA}),
    ):
        resposta = logada.post(rota, dados)
        assert resposta.status_code == 429, rota
        assert MUITAS in _html(resposta)

    tutora.refresh_from_db()
    assert tutora.email == EMAIL and tutora.check_password(SENHA)  # nada trocou
    assert PerfilCliente.objects.get(user=tutora).telefone == CELULAR


def test_minha_conta_abaixo_do_limite_salva(logada, tutora, monkeypatch):
    _limite(monkeypatch, "LIMITE_MINHA_CONTA_POR_USUARIO", 2)
    logada.post("/conta/email/", {"email": "nova@email.com", "senha_atual": "errada"})

    assert logada.post("/conta/email/", {"email": "nova@email.com", "senha_atual": SENHA}).status_code == 302
    tutora.refresh_from_db()
    assert tutora.email == "nova@email.com"


def test_minha_conta_excluir_conta_soma_no_mesmo_limite(logada, tutora, monkeypatch):
    """/code-review da E4 (A95, 14/12/2026) — o *"Excluir conta"* também confere a senha:
    com a sessão de alguém, testaria quantas quisesse. Soma no mesmo limite de celular,
    e-mail e senha, e a quarta tentativa, mesmo com a senha CERTA, não exclui. O
    controle: dentro do limite, a senha errada só diz *"Senha incorreta."*."""
    _limite(monkeypatch, "LIMITE_MINHA_CONTA_POR_USUARIO", 3)
    excluir = "/conta/excluir/"
    assert logada.post("/conta/senha/", {"senha_atual": "errada", "senha_nova": SENHA_NOVA}).status_code == 200
    for _ in range(2):
        resposta = logada.post(excluir, {"senha": "errada"})
        assert resposta.status_code == 200 and "Senha incorreta." in _html(resposta)

    resposta = logada.post(excluir, {"senha": SENHA})

    assert resposta.status_code == 429
    assert MUITAS in _html(resposta)
    tutora.refresh_from_db()
    assert (tutora.is_active, tutora.email) == (True, EMAIL)


def test_minha_conta_o_get_nao_conta(logada, monkeypatch):
    _limite(monkeypatch, "LIMITE_MINHA_CONTA_POR_USUARIO", 1)
    for _ in range(3):
        assert logada.get("/conta/email/").status_code == 200
    assert not ContadorDeTentativas.objects.exists()


# ─── Busca por CEP (G52, busca.html 17) ───


def test_busca_por_cep_tem_limite_e_os_botoes_das_cidades_continuam(client, db, monkeypatch):
    _limite(monkeypatch, "LIMITE_BUSCA_CEP_POR_IP", 2)
    consultados = []
    monkeypatch.setattr(servico_de_cep, "consultar_cep", lambda cep: consultados.append(cep))
    assert client.post(ESCOLHER_REGIAO, {"cep": "123"}).status_code == 302  # inválido também conta
    assert client.post(ESCOLHER_REGIAO, {"cep": "09010-100"}).status_code == 302
    assert consultados == ["09010100"]

    resposta = client.post(ESCOLHER_REGIAO, {"cep": "09010-100"})

    assert resposta.status_code == 429
    assert MUITAS in _html(resposta)
    assert "09010" not in _html(resposta)  # o CEP não volta para a tela
    assert consultados == ["09010100"]  # nem sai para o ViaCEP

    cidade = Regiao.objects.filter(tipo=Regiao.Tipo.CIDADE, ativa=True).first()
    depois = client.post(ESCOLHER_REGIAO, {"cidade": str(cidade.uuid)}, follow=True)
    assert depois.status_code == 200
    assert cidade.nome in _html(depois)


# ─── O IP, a chave e a limpeza ───


class _Pedido:
    def __init__(self, **meta):
        self.META = meta


@pytest.mark.parametrize(
    ("meta", "esperado"),
    [
        ({"HTTP_CF_CONNECTING_IP": "200.1.2.3", "REMOTE_ADDR": "10.0.0.1"}, "200.1.2.3"),  # o do Cloudflare vence
        ({"HTTP_CF_CONNECTING_IP": "lixo", "REMOTE_ADDR": "10.0.0.1"}, "10.0.0.1"),
        ({"REMOTE_ADDR": "10.0.0.1"}, "10.0.0.1"),
        ({"HTTP_X_FORWARDED_FOR": "1.1.1.1", "REMOTE_ADDR": "10.0.0.1"}, "10.0.0.1"),  # o XFF é do cliente
        ({"HTTP_CF_CONNECTING_IP": "2804:14c:1:2:aaaa::1"}, "2804:14c:1:2::/64"),
        ({}, "-"),
    ],
)
def test_ip_do_cliente(meta, esperado):
    assert limites.ip_do_cliente(_Pedido(**meta)) == esperado


def test_o_mesmo_slash_64_conta_junto(client, tutora, monkeypatch):
    _limite(monkeypatch, "LIMITE_ENTRAR_POR_IP", 1)
    client.post(ENTRAR, {"username": "a@email.com", "password": "x"}, HTTP_CF_CONNECTING_IP="2804:14c:1:2::1")

    resposta = client.post(ENTRAR, {"username": EMAIL, "password": SENHA}, HTTP_CF_CONNECTING_IP="2804:14c:1:2::ff")

    assert resposta.status_code == 429


def test_o_banco_nao_guarda_ip_nem_identificador_em_claro(client, tutora):
    _entrar(client, EMAIL, "x", ip="200.1.2.3")

    linhas = list(ContadorDeTentativas.objects.values_list("rota", "chave"))
    assert len(linhas) == 2  # o IP e o identificador
    for rota, chave in linhas:
        assert rota == "entrar"
        assert len(chave) == 64 and "200.1.2.3" not in chave and "ana" not in chave


def test_contar_tentativa_soma_na_mesma_linha(db):
    for esperado in (1, 2, 3):
        limites.contar_tentativa(limites.Rota.CRIAR_CONTA, ip="10.0.0.1")
        assert ContadorDeTentativas.objects.get().contagem == esperado


def test_limpar_contadores_tira_so_as_janelas_vencidas(db, relogio):
    relogio.momento = MOMENTO - datetime.timedelta(days=2)
    limites.contar_tentativa(limites.Rota.CRIAR_CONTA, ip="10.0.0.1")
    relogio.momento = MOMENTO
    limites.contar_tentativa(limites.Rota.CRIAR_CONTA, ip="10.0.0.1")

    assert limites.limpar_contadores() == 1
    assert ContadorDeTentativas.objects.get().janela_inicio == MOMENTO.replace(minute=0, second=0)


def test_a_limpeza_esta_no_worker():
    from nucleo.worker import AGENDAMENTOS

    assert any(item["func"] == "contas.limites.limpar_contadores" for item in AGENDAMENTOS)


# ─── O `next` e o carrinho guardado (A50) ───


@pytest.mark.parametrize("perigoso", ["//evil.com", "https://evil.com/x", "javascript:alert(1)"])
def test_entrar_nao_segue_next_de_fora(client, tutora, perigoso):
    resposta = _entrar(client, EMAIL, next=perigoso)

    assert resposta.status_code == 302
    assert "evil.com" not in resposta["Location"] and "javascript" not in resposta["Location"]


@pytest.mark.parametrize("perigoso", ["//evil.com", "https://evil.com/x", "javascript:alert(1)"])
def test_criar_conta_nao_carrega_next_de_fora(client, db, perigoso):
    resposta = client.get(CRIAR_CONTA, {"next": perigoso})

    assert 'name="next" value=""' in _html(resposta)


def test_next_interno_e_seguido(client, tutora):
    """O controle dos dois testes acima."""
    assert _entrar(client, EMAIL, next="/busca/")["Location"] == "/busca/"
    client.logout()
    assert 'name="next" value="/busca/"' in _html(client.get(CRIAR_CONTA, {"next": "/busca/"}))


@pytest.mark.parametrize(
    ("status", "aparece"),
    [
        (Fornecedor.Status.APROVADO, True),
        (Fornecedor.Status.RASCUNHO, False),
        (Fornecedor.Status.EM_ANALISE, False),
        (Fornecedor.Status.PAUSADO, False),
    ],
)
def test_carrinho_guardado_so_mostra_pet_shop_aprovado(client, duas_empresas, status, aparece):
    fornecedor = duas_empresas.fornecedor_a_fixo
    Fornecedor.objects.filter(pk=fornecedor.pk).update(status=status, nome="Pet Shop Secreto")

    resposta = client.get(ENTRAR, {"next": f"/fornecedores/{fornecedor.uuid}/carrinho/"})

    assert ("Pet Shop Secreto" in _html(resposta)) is aparece


# ─── ViaCEP: o prazo total e o que é alarme ───


class _AbridorLento:
    def __init__(self):
        self.solta = threading.Event()

    def open(self, url, timeout=None):
        self.solta.wait(5)  # como um DNS que não responde
        raise urllib.error.URLError("tarde demais")


def test_viacep_corta_no_prazo_total_com_erro_proprio(monkeypatch):
    lento = _AbridorLento()
    monkeypatch.setattr(viacep, "_ABRIDOR", lento)
    monkeypatch.setattr(viacep, "PRAZO_TOTAL_SEGUNDOS", 0.2)

    inicio = time.monotonic()
    try:
        with pytest.raises(viacep.ViaCepIndisponivel, match="no prazo"):
            viacep.consultar_cep("09010100")
        assert time.monotonic() - inicio < 2
    finally:
        lento.solta.set()


class _Abridor:
    def __init__(self, erro):
        self.erro = erro

    def open(self, url, timeout=None):
        raise self.erro


def _na_tela(monkeypatch, erro, caplog):
    """O CEP pelo serviço da tela (`preencher_por_cep`), com o cliente de verdade."""
    monkeypatch.setattr(viacep, "_ABRIDOR", _Abridor(erro))
    monkeypatch.setattr(servico_de_cep, "consultar_cep", viacep.consultar_cep)
    with caplog.at_level(logging.ERROR, logger="regioes.cep"):
        return servico_de_cep.preencher_por_cep("09010100")


def test_400_do_viacep_na_tela_e_cep_inexistente_sem_alarme(db, monkeypatch, caplog):
    preenchimento = _na_tela(monkeypatch, urllib.error.HTTPError("u", 400, "x", {}, None), caplog)

    assert preenchimento.motivo is servico_de_cep.Motivo.INEXISTENTE
    assert not [r for r in caplog.records if r.levelno >= logging.ERROR]


def test_404_do_viacep_na_tela_conta_como_fora_do_ar(db, monkeypatch, caplog):
    preenchimento = _na_tela(monkeypatch, urllib.error.HTTPError("u", 404, "x", {}, None), caplog)

    assert preenchimento.motivo is servico_de_cep.Motivo.INDISPONIVEL
    assert any("ViaCEP indisponível" in r.getMessage() for r in caplog.records)
