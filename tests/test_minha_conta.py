"""Trocar os dados em Minha conta (T-086) — `docs/arch/telas.md` §17.11.8,
`docs/arch/seguranca-lgpd.md` §16.6, `marca-identidade.md` §6.9.

Decisão de 10/12/2026: trocar e-mail, celular ou senha pede a **senha atual**; o valor
novo vale na hora, com a unicidade e as mensagens da T-014. A senha é conferida ANTES
da unicidade — sem ela, a tela nunca diz quem tem conta. Duas portas: o serviço
(`contas.conta_tutor`) e a tela (`/conta/…`).
"""

import pytest
from django.contrib.auth import get_user_model
from django.contrib.auth.tokens import default_token_generator
from django.core.exceptions import ValidationError
from django.test import Client
from django.urls import reverse

from contas import conta_tutor
from contas.models import PerfilCliente

SENHA = "cachorro-feliz-2026"
CELULAR = "11912345678"
EMAIL = "ana.souza@email.com"
CELULAR_DA_BIA = "11987654321"
EMAIL_DA_BIA = "bia.lima@email.com"

Usuario = get_user_model()


@pytest.fixture
def tutora(db):
    return conta_tutor.criar_conta_tutor("Ana Souza", CELULAR, EMAIL, SENHA)


@pytest.fixture
def bia(db):
    return conta_tutor.criar_conta_tutor("Bia Lima", CELULAR_DA_BIA, EMAIL_DA_BIA, SENHA)


@pytest.fixture
def logada(client, tutora):
    client.force_login(tutora)
    return client


def _recarregada(usuario):
    return Usuario.objects.select_related("perfil_cliente").get(pk=usuario.pk)


def _celular(usuario):
    return PerfilCliente.objects.get(user=usuario).telefone


# ─── O serviço (a porta que qualquer tela usa) ───


def test_trocar_celular_com_a_senha_certa_grava_normalizado(tutora):
    conta_tutor.trocar_celular(tutora, SENHA, "(11) 93333-4444")

    assert _celular(tutora) == "11933334444"


@pytest.mark.parametrize("trocar", ["trocar_celular", "trocar_email"])
def test_senha_atual_errada_recusa_no_servico_e_nada_muda(tutora, trocar):
    novo = "11933334444" if trocar == "trocar_celular" else "nova@email.com"

    with pytest.raises(conta_tutor.SenhaAtualIncorreta):
        getattr(conta_tutor, trocar)(tutora, "senha-errada", novo)

    assert (_celular(tutora), _recarregada(tutora).email) == (CELULAR, EMAIL)


def test_trocar_senha_com_a_atual_errada_recusa_no_servico(tutora):
    with pytest.raises(conta_tutor.SenhaAtualIncorreta):
        conta_tutor.trocar_senha(tutora, "senha-errada", "outra-senha-boa-2026")

    assert _recarregada(tutora).check_password(SENHA)


@pytest.mark.parametrize(("trocar", "valor", "campo"), [("trocar_celular", CELULAR_DA_BIA, "celular"), ("trocar_email", "Bia.Lima@Email.COM", "email")])
def test_valor_de_outra_conta_recusa_no_servico(tutora, bia, trocar, valor, campo):
    with pytest.raises(conta_tutor.ContaJaExiste) as erro:
        getattr(conta_tutor, trocar)(tutora, SENHA, conta_tutor.normalizar_email(valor) if campo == "email" else valor)

    assert erro.value.campo == campo
    assert (_celular(tutora), _recarregada(tutora).email) == (CELULAR, EMAIL)


@pytest.mark.parametrize(("trocar", "valor"), [("trocar_celular", CELULAR), ("trocar_email", EMAIL)])
def test_o_proprio_valor_nao_conta_como_de_outra_conta(tutora, bia, trocar, valor):
    """Controle positivo: a unicidade olha as OUTRAS contas — salvar o mesmo valor passa."""
    getattr(conta_tutor, trocar)(tutora, SENHA, valor)

    assert (_celular(tutora), _recarregada(tutora).email) == (CELULAR, EMAIL)


@pytest.mark.parametrize(("trocar", "valor", "campo"), [("trocar_celular", CELULAR_DA_BIA, "celular"), ("trocar_email", EMAIL_DA_BIA, "email")])
def test_corrida_pela_constraint_vira_conta_ja_existe_sem_o_valor(tutora, bia, monkeypatch, trocar, valor, campo):
    """A21: a conferência não viu (outra troca ao mesmo tempo); a constraint pega, e o
    erro diz o CAMPO, nunca o valor — sem o `DETAIL` do Postgres na cadeia."""
    monkeypatch.setattr(conta_tutor, "ja_e_de_outra_conta", lambda *_: False)

    with pytest.raises(conta_tutor.ContaJaExiste) as erro:
        getattr(conta_tutor, trocar)(tutora, SENHA, valor)

    assert erro.value.campo == campo
    assert erro.value.__suppress_context__ and erro.value.__cause__ is None
    assert valor not in str(erro.value)
    assert (_celular(tutora), _recarregada(tutora).email) == (CELULAR, EMAIL)
    assert tutora.email == EMAIL  # nem o objeto em memória (o `request.user` da tela) fica com o e-mail alheio


@pytest.mark.parametrize(
    ("trocar", "invalido", "erro"),
    [("trocar_celular", "1234", conta_tutor.CelularInvalido), ("trocar_email", "sem-arroba", ValidationError)],
)
def test_formato_invalido_recusa_no_servico_e_nada_muda(tutora, trocar, invalido, erro):
    """A porta do serviço normaliza e valida sozinha — outro chamador não grava lixo. E a
    recusa não leva o que foi digitado: exceção que sobe vai ao Sentry (A21, §16.3)."""
    with pytest.raises(erro) as recusa:
        getattr(conta_tutor, trocar)(tutora, SENHA, invalido)

    assert invalido not in str(recusa.value) and invalido not in repr(recusa.value.args)
    assert (_celular(tutora), _recarregada(tutora).email) == (CELULAR, EMAIL)


def test_senha_atual_errada_vem_antes_dos_validadores_da_nova(logada, tutora):
    """A ordem do §16.6: quem não sabe a senha ouve só *"Senha atual incorreta."*, nunca
    o que os validadores acham da senha nova."""
    with pytest.raises(conta_tutor.SenhaAtualIncorreta):
        conta_tutor.trocar_senha(tutora, "senha-errada", "123")

    html = logada.post("/conta/senha/", {"senha_atual": "senha-errada", "senha_nova": "123"}).content.decode()
    assert "Senha atual incorreta." in html and "muito curta" not in html
    assert _recarregada(tutora).check_password(SENHA)


def test_senha_nova_passa_pelos_validadores(tutora):
    with pytest.raises(ValidationError):
        conta_tutor.trocar_senha(tutora, SENHA, "123")

    assert _recarregada(tutora).check_password(SENHA)


def test_trocar_nome_separa_primeiro_nome_e_sobrenome(tutora):
    conta_tutor.trocar_nome(tutora, "  Ana   Paula Souza ")

    recarregada = _recarregada(tutora)
    assert (recarregada.first_name, recarregada.last_name) == ("Ana", "Paula Souza")


def test_trocar_nome_comprido_cabe_nos_campos_do_usuario(tutora):
    conta_tutor.trocar_nome(tutora, "A" * 200 + " " + "B" * 200)

    recarregada = _recarregada(tutora)
    assert (len(recarregada.first_name), len(recarregada.last_name)) == (150, 150)


# ─── A tela: celular e e-mail ───


def test_trocar_celular_pela_tela(logada, tutora):
    html = logada.get("/conta/celular/").content.decode()
    assert 'value="(11) 91234-5678"' in html and "Senha atual" in html

    resposta = logada.post("/conta/celular/", {"celular": "(11) 93333-4444", "senha_atual": SENHA})

    assert resposta.status_code == 302 and resposta["Location"] == "/conta/"
    assert _celular(tutora) == "11933334444"
    assert "Alterações salvas." in logada.get("/conta/").content.decode()

    pelo_antigo, pelo_novo = Client(), Client()
    pelo_antigo.post(reverse("entrar"), {"username": CELULAR, "password": SENHA})
    pelo_novo.post(reverse("entrar"), {"username": "(11) 93333-4444", "password": SENHA})
    assert "_auth_user_id" not in pelo_antigo.session
    assert pelo_novo.session["_auth_user_id"] == str(tutora.pk)


@pytest.mark.parametrize(
    ("url", "dados", "mensagem"),
    [
        ("/conta/celular/", {"celular": "11933334444", "senha_atual": ""}, "Digite sua senha atual."),
        ("/conta/celular/", {"celular": "11933334444", "senha_atual": "senha-errada"}, "Senha atual incorreta."),
        ("/conta/celular/", {"celular": "1234", "senha_atual": SENHA}, "Confira o celular digitado."),
        ("/conta/email/", {"email": "nova@email.com", "senha_atual": "senha-errada"}, "Senha atual incorreta."),
        ("/conta/email/", {"email": "sem-arroba", "senha_atual": SENHA}, "Confira o e-mail digitado."),
    ],
)
def test_a_tela_recusa_e_nada_muda(logada, tutora, url, dados, mensagem):
    resposta = logada.post(url, dados)

    assert resposta.status_code == 200 and mensagem in resposta.content.decode()
    assert (_celular(tutora), _recarregada(tutora).email) == (CELULAR, EMAIL)


@pytest.mark.parametrize(
    ("url", "dados", "mensagem"),
    [
        ("/conta/celular/", {"celular": "(11) 98765-4321"}, "Este celular já tem conta."),
        ("/conta/email/", {"email": "BIA.LIMA@email.com"}, "Este e-mail já tem conta."),
    ],
)
def test_valor_de_outra_conta_tem_a_mensagem_da_t014_so_com_a_senha_certa(logada, tutora, bia, url, dados, mensagem):
    """Com a senha errada, a resposta é só a da senha — a tela não diz se o celular ou
    o e-mail tem conta para quem não sabe a senha (§16.6)."""
    errada = logada.post(url, {**dados, "senha_atual": "senha-errada"}).content.decode()
    assert "Senha atual incorreta." in errada and mensagem not in errada

    certa = logada.post(url, {**dados, "senha_atual": SENHA}).content.decode()
    assert mensagem in certa and "Entrar com" not in certa
    assert (_celular(tutora), _recarregada(tutora).email) == (CELULAR, EMAIL)


def test_email_novo_entra_no_login_e_o_antigo_nao(logada, tutora):
    resposta = logada.post("/conta/email/", {"email": " Ana.Nova@Email.COM ", "senha_atual": SENHA})
    assert resposta.status_code == 302
    assert _recarregada(tutora).email == "Ana.Nova@email.com"

    pelo_antigo, pelo_novo = Client(), Client()
    pelo_antigo.post(reverse("entrar"), {"username": EMAIL, "password": SENHA})
    pelo_novo.post(reverse("entrar"), {"username": "ana.nova@email.com", "password": SENHA})

    assert "_auth_user_id" not in pelo_antigo.session
    assert pelo_novo.session["_auth_user_id"] == str(tutora.pk)


def test_link_de_recuperacao_pedido_antes_de_trocar_o_email_nao_vale_mais(logada, tutora):
    token = default_token_generator.make_token(tutora)
    assert default_token_generator.check_token(_recarregada(tutora), token)  # controle: valia

    logada.post("/conta/email/", {"email": "nova@email.com", "senha_atual": SENHA})

    assert not default_token_generator.check_token(_recarregada(tutora), token)


# ─── A tela: senha ───


def test_trocar_senha_mantem_esta_sessao_e_derruba_as_outras(logada, tutora):
    outra_sessao = Client()
    outra_sessao.force_login(tutora)
    assert outra_sessao.get("/conta/").status_code == 200  # controle: estava dentro

    resposta = logada.post("/conta/senha/", {"senha_atual": SENHA, "senha_nova": "outra-senha-boa-2026"})

    assert resposta.status_code == 302 and resposta["Location"] == "/conta/"
    assert _recarregada(tutora).check_password("outra-senha-boa-2026")
    assert logada.get("/conta/").status_code == 200
    assert outra_sessao.get("/conta/").status_code == 302


@pytest.mark.parametrize(
    ("dados", "mensagem"),
    [
        ({"senha_atual": "senha-errada", "senha_nova": "outra-senha-boa-2026"}, "Senha atual incorreta."),
        ({"senha_atual": "", "senha_nova": "outra-senha-boa-2026"}, "Digite sua senha atual."),
        ({"senha_atual": SENHA, "senha_nova": "123"}, "Esta senha é muito curta."),
    ],
)
def test_trocar_senha_recusada_nao_muda_nada(logada, tutora, dados, mensagem):
    resposta = logada.post("/conta/senha/", dados)

    assert resposta.status_code == 200 and mensagem in resposta.content.decode()
    assert _recarregada(tutora).check_password(SENHA)


# ─── A tela: nome ───


def test_trocar_nome_pela_tela(logada, tutora):
    resposta = logada.post("/conta/nome/", {"nome": "Ana Paula"})

    assert resposta.status_code == 302 and resposta["Location"] == "/conta/"
    assert _recarregada(tutora).get_full_name() == "Ana Paula"


def test_nome_vazio_e_recusado(logada, tutora):
    resposta = logada.post("/conta/nome/", {"nome": "   "})

    assert resposta.status_code == 200 and "Digite seu nome." in resposta.content.decode()
    assert _recarregada(tutora).get_full_name() == "Ana Souza"
