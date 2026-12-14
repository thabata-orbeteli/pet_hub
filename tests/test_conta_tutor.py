"""A conta do tutor (T-014) — `docs/arch/telas.md` §17.11.8, `docs/arch/seguranca-lgpd.md` §16.6,
`marca-identidade.md` §6.9, `conta-tutor.html` 1–4 e 10–15."""

import datetime
import re
from pathlib import Path
from types import SimpleNamespace

import pytest
from django.conf import settings
from django.contrib.auth import get_user_model
from django.contrib.auth.tokens import PasswordResetTokenGenerator
from django.core import mail
from django.db import IntegrityError, transaction
from django.urls import reverse
from django.utils.encoding import force_bytes
from django.utils.http import urlsafe_base64_encode

from agendamentos import carrinho
from agendamentos.regiao_da_busca import CHAVE as CHAVE_REGIAO
from contas import conta_tutor
from contas.models import Membro, PerfilCliente
from nucleo.marca import marca
from contas import views_conta
from contas.views_conta import SESSAO_ENTRAR_COM

SENHA = "cachorro-feliz-2026"
CELULAR = "11912345678"
CELULAR_DIGITADO = "(11) 91234-5678"
EMAIL = "ana.souza@email.com"

Usuario = get_user_model()


@pytest.fixture
def tutora(db):
    return conta_tutor.criar_conta_tutor("Ana Souza", CELULAR, EMAIL, SENHA)


def _entrar(client, identificador, senha=SENHA, **extra):
    return client.post(reverse("entrar"), {"username": identificador, "password": senha, **extra})


def _logado(client):
    return "_auth_user_id" in client.session


# ─── Entrar com celular, e-mail ou usuário da equipe ───


@pytest.mark.parametrize("identificador", [CELULAR, CELULAR_DIGITADO, "+55 11 91234-5678", EMAIL, "  ANA.Souza@Email.com "])
def test_entra_com_celular_ou_email(client, tutora, identificador):
    resposta = _entrar(client, identificador)

    assert resposta.status_code == 302
    assert _logado(client)
    assert client.session["_auth_user_id"] == str(tutora.pk)


def test_entra_com_usuario_da_equipe(client, duas_empresas):
    operador = duas_empresas.membro_operador_a_fixo.user
    operador.username = "empresa-a.balcao"
    operador.set_password(SENHA)
    operador.save()

    assert _entrar(client, "empresa-a.balcao").status_code == 302
    assert client.session["_auth_user_id"] == str(operador.pk)


@pytest.mark.parametrize(
    ("identificador", "senha"),
    [(CELULAR, "senha-errada"), (EMAIL, "senha-errada"), ("11987654321", SENHA), ("outra@email.com", SENHA)],
)
def test_recusa_nao_diz_qual_dos_dois_errou(client, tutora, identificador, senha):
    resposta = _entrar(client, identificador, senha)

    assert resposta.status_code == 200
    assert not _logado(client)
    assert "Celular, e-mail, usuário ou senha incorretos." in resposta.content.decode()
    assert f'value="{identificador}"' in resposta.content.decode()  # o que foi digitado continua lá


def test_conta_inativa_nao_entra(client, tutora):
    tutora.is_active = False
    tutora.save()

    resposta = _entrar(client, EMAIL)

    assert not _logado(client)
    assert "Celular, e-mail, usuário ou senha incorretos." in resposta.content.decode()


def test_o_campo_unico_diz_os_tres_jeitos(client, db):
    html = client.get(reverse("entrar")).content.decode()

    assert "Celular, e-mail ou usuário da equipe" in html
    assert reverse("esqueci_a_senha") in html
    assert reverse("criar_conta") in html


# ─── Criar conta ───


def _criar(client, **mudancas):
    dados = {"nome": "Ana Souza", "celular": CELULAR_DIGITADO, "email": EMAIL, "senha": SENHA, **mudancas}
    return client.post(reverse("criar_conta"), dados)


def test_criar_conta_tem_os_rotulos_do_quadro_2(client, db):
    """`conta-tutor.html` 2: *"Seu nome"*, *"Celular com WhatsApp"*, *"E-mail"*, *"Senha"* —
    não os rótulos que o Django tira do nome do campo ("Celular", "Email"). T-086."""
    html = client.get(reverse("criar_conta")).content.decode()

    for campo, rotulo in (("nome", "Seu nome"), ("celular", "Celular com WhatsApp"), ("email", "E-mail"), ("senha", "Senha")):
        assert re.search(rf'<label for="id_{campo}"[^>]*>{rotulo}</label>', html), rotulo


def test_criar_conta_grava_o_celular_so_com_digitos_entra_e_segue_para_o_pet(client, db):
    resposta = _criar(client)

    assert resposta.status_code == 302
    assert resposta.url == reverse("cadastro_pet")
    perfil = PerfilCliente.objects.select_related("user").get()
    assert perfil.telefone == CELULAR
    assert perfil.user.email == EMAIL
    assert (perfil.user.first_name, perfil.user.last_name) == ("Ana", "Souza")
    assert perfil.user.check_password(SENHA)
    assert "." not in perfil.user.username  # nunca parece um login da equipe
    assert _logado(client)


@pytest.mark.parametrize(
    ("campo", "valor", "mensagem"),
    [
        ("nome", "", "Digite seu nome."),
        ("celular", "", "Digite seu celular."),
        ("celular", "1144445555", "Confira o celular digitado."),  # fixo, sem o 9
        ("celular", "119123", "Confira o celular digitado."),
        ("email", "", "Digite seu e-mail."),
        ("email", "ana.souza@", "Confira o e-mail digitado."),
        ("senha", "", "Crie uma senha."),
        ("senha", "curta", "pelo menos 8 caracteres"),
    ],
)
def test_os_quatro_campos_sao_obrigatorios_e_validados(client, db, campo, valor, mensagem):
    resposta = _criar(client, **{campo: valor})

    assert resposta.status_code == 200
    assert mensagem in resposta.content.decode()
    assert not Usuario.objects.exists()


@pytest.mark.parametrize(
    ("campo", "valor", "mensagem", "botao"),
    [
        ("celular", "11 91234 5678", "Este celular já tem conta.", "Entrar com este celular"),
        ("email", "ANA.SOUZA@email.com", "Este e-mail já tem conta.", "Entrar com este e-mail"),
    ],
)
def test_celular_ou_email_duplicado_recusado_no_formulario(client, tutora, campo, valor, mensagem, botao):
    outros = {"celular": "11987654321", "email": "outra@email.com"}
    outros[campo] = valor

    resposta = _criar(client, **outros)

    html = resposta.content.decode()
    assert resposta.status_code == 200
    assert mensagem in html and botao in html
    assert Usuario.objects.count() == 1
    assert not _logado(client)
    # "Entrar com este celular", já preenchido — pela sessão, nunca pela URL (§16.3).
    assert valor not in "".join(re.findall(r'href="([^"]*)"', html))
    entrar = client.get(reverse("entrar")).content.decode()
    assert f'value="{conta_tutor.normalizar_celular(valor) if campo == "celular" else valor.lower()}"' in entrar.lower()
    assert SESSAO_ENTRAR_COM not in client.session  # preenche uma vez só


def test_celular_duplicado_recusado_no_banco(tutora):
    outro = Usuario.objects.create_user(username="bia", email="bia@email.com")

    with pytest.raises(IntegrityError), transaction.atomic():
        PerfilCliente.objects.create(user=outro, telefone=CELULAR)


def test_email_duplicado_recusado_no_banco_sem_diferenca_de_maiusculas(tutora):
    with pytest.raises(IntegrityError), transaction.atomic():
        Usuario.objects.create_user(username="bia", email="Ana.Souza@Email.COM")


def test_varios_logins_sem_email_convivem(db):
    """O login da equipe (`OPERADOR`) não tem e-mail (§17.11.19 item 27)."""
    Usuario.objects.create_user(username="empresa-a.balcao", email="")
    Usuario.objects.create_user(username="empresa-a.banho", email="")

    assert Usuario.objects.filter(email="").count() == 2


@pytest.mark.parametrize(("campo", "duplicado"), [("celular", {"celular": CELULAR_DIGITADO}), ("email", {"email": EMAIL})])
def test_corrida_vira_a_mesma_mensagem_sem_o_valor_no_erro(client, tutora, monkeypatch, campo, duplicado):
    """A21: a conferência do serviço não viu (dois cadastros ao mesmo tempo); a
    constraint pega, e o erro que sai diz o CAMPO, nunca o valor — sem o `DETAIL`
    do Postgres na exceção nem na cadeia dela."""
    monkeypatch.setattr(conta_tutor, "campo_ja_cadastrado", lambda *_: None)
    dados = {"celular": "11987654321", "email": "outra@email.com", **duplicado}

    with pytest.raises(conta_tutor.ContaJaExiste) as erro:
        conta_tutor.criar_conta_tutor(
            "Bia",
            conta_tutor.normalizar_celular(dados["celular"]),
            conta_tutor.normalizar_email(dados["email"]),
            SENHA,
        )

    assert erro.value.campo == campo
    assert erro.value.__suppress_context__ and erro.value.__cause__ is None
    assert CELULAR not in str(erro.value) and EMAIL not in str(erro.value)

    resposta = _criar(client, nome="Bia", **dados)
    html = resposta.content.decode()
    assert ("Este celular já tem conta." if campo == "celular" else "Este e-mail já tem conta.") in html
    assert "DETAIL" not in html and "Key (" not in html
    assert Usuario.objects.count() == 1


# ─── A sessão preserva busca e carrinho ───


def test_busca_e_carrinho_sobrevivem_ao_login(client, tutora):
    sessao = client.session
    sessao[CHAVE_REGIAO] = 123
    sessao[carrinho._chave(SimpleNamespace(uuid="u"))] = {"pets": ["guardado"]}
    sessao.save()
    chave_antiga = sessao.session_key
    guardado = dict(sessao.items())

    _entrar(client, EMAIL)

    assert _logado(client)
    assert client.session.session_key != chave_antiga  # a chave troca (fixação de sessão)
    for chave, valor in guardado.items():
        assert client.session[chave] == valor


def test_busca_sobrevive_a_criar_conta(client, db):
    sessao = client.session
    sessao[CHAVE_REGIAO] = 123
    sessao.save()

    _criar(client)

    assert _logado(client)
    assert client.session[CHAVE_REGIAO] == 123


def test_entrar_no_meio_do_agendamento_diz_que_o_carrinho_continua(client, duas_empresas):
    fornecedor = duas_empresas.fornecedor_a_movel
    proximo = reverse("carrinho", kwargs={"fornecedor_uuid": fornecedor.uuid})

    for rota in ("entrar", "criar_conta", "esqueci_a_senha"):
        html = client.get(reverse(rota), {"next": proximo}).content.decode()
        assert "Seu carrinho no <strong>A Móvel</strong> continua guardado." in html, rota

    assert "continua guardado" not in client.get(reverse("entrar")).content.decode()
    assert "continua guardado" not in client.get(reverse("entrar"), {"next": "https://fora.example/"}).content.decode()


def test_sessao_dura_14_dias_escrito_no_settings():
    """A14 [D3]: a duração é decisão, não o padrão herdado — o padrão do Django também
    é 14 dias, então o teste confere que a linha EXISTE no `config/settings.py`."""
    import config.settings as modulo

    assert modulo.SESSION_COOKIE_AGE == 14 * 24 * 60 * 60
    assert "SESSION_COOKIE_AGE = 60 * 60 * 24 * 14" in Path(modulo.__file__).read_text()
    assert settings.SESSION_COOKIE_AGE == 14 * 24 * 60 * 60


def test_entrar_no_cabecalho_do_visitante(client, tutora):
    assert "data-entrar" in client.get(reverse("busca")).content.decode()

    client.force_login(tutora)
    assert "data-entrar" not in client.get(reverse("busca")).content.decode()


# ─── Recuperação de senha ───


def _pedir_link(client, email):
    return client.post(reverse("esqueci_a_senha"), {"email": email}, follow=True)


def _link_do_email():
    return re.search(r"https?://[^\s\"]+/entrar/senha-nova/[^\s\"]+/", mail.outbox[-1].body).group(0)


def test_recuperacao_manda_o_email_do_quadro_15(client, tutora):
    _pedir_link(client, "Ana.Souza@email.com")

    assert len(mail.outbox) == 1
    email = mail.outbox[0]
    assert email.to == [EMAIL]
    assert email.subject == f"Crie uma senha nova {marca()['em']}"  # "na Auzza"
    assert "Oi, Ana." in email.body and "Souza" not in email.body  # só o primeiro nome
    assert "O link vale por 1 hora e só funciona uma vez." in email.body
    html = email.alternatives[0][0]
    assert "Criar senha nova" in html
    assert html.count(_link_do_email()) == 1  # o link só no botão


def test_a_tela_de_email_enviado_e_a_mesma_com_e_sem_conta(client, tutora):
    com_conta = _pedir_link(client, EMAIL).content.decode()
    sem_conta = _pedir_link(client, "ninguem@email.com").content.decode()

    assert len(mail.outbox) == 1  # só a conta que existe recebe
    assert "Confira seu e-mail" in com_conta
    sem_token = re.compile(r'(csrfmiddlewaretoken" value="|X-CSRFToken": ")[^"]+')
    assert sem_token.sub("", com_conta.replace(EMAIL, "X")) == sem_token.sub("", sem_conta.replace("ninguem@email.com", "X"))


@pytest.mark.parametrize(
    ("digitado", "mensagem"),
    [
        ("ana.souza@", "Confira o e-mail digitado."),
        (CELULAR_DIGITADO, "Confira o e-mail digitado."),
        ("empresa-a.balcao", "Peça ao responsável pelo pet shop."),
        ("nao-existe.posto", "Peça ao responsável pelo pet shop."),  # pelo formato: não revela se existe
    ],
)
def test_recuperacao_responde_pelo_formato(client, duas_empresas, digitado, mensagem):
    """`empresa-a.balcao` existe (o operador da empresa A); `nao-existe.posto`, não.
    A resposta é a mesma: pelo formato, nunca pelo banco."""
    operador = duas_empresas.membro_operador_a_fixo.user
    operador.username = "empresa-a.balcao"
    operador.set_password(SENHA)
    operador.save()

    resposta = client.post(reverse("esqueci_a_senha"), {"email": digitado})

    assert resposta.status_code == 200
    assert mensagem in resposta.content.decode()
    assert mail.outbox == []


def test_usuario_da_equipe_existente_e_inexistente_recebem_a_mesma_tela(client, duas_empresas):
    operador = duas_empresas.membro_operador_a_fixo.user
    operador.username = "empresa-a.balcao"
    operador.save()
    sem_token = re.compile(r'(csrfmiddlewaretoken" value="|X-CSRFToken": ")[^"]+')

    existe = client.post(reverse("esqueci_a_senha"), {"email": "empresa-a.balcao"}).content.decode()
    nao_existe = client.post(reverse("esqueci_a_senha"), {"email": "empresa-z.posto"}).content.decode()

    assert sem_token.sub("", existe.replace("empresa-a.balcao", "X")) == sem_token.sub(
        "", nao_existe.replace("empresa-z.posto", "X")
    )


def test_link_dentro_da_hora_troca_a_senha_e_o_tutor_entra_de_novo(client, tutora):
    _pedir_link(client, EMAIL)

    formulario = client.get(_link_do_email(), follow=True)
    assert "Conta de <strong>ana.souza@email.com</strong>" in formulario.content.decode()
    salva = client.post(formulario.redirect_chain[-1][0], {"new_password1": "gato-dormindo-99"}, follow=True)

    assert "Senha nova salva" in salva.content.decode()
    assert not _logado(client)  # o padrão do Django não entra sozinho
    tutora.refresh_from_db()
    assert tutora.check_password("gato-dormindo-99")
    assert _entrar(client, EMAIL, "gato-dormindo-99").status_code == 302


def test_link_ja_usado_nao_troca_a_senha_de_novo(client, tutora):
    _pedir_link(client, EMAIL)
    link = _link_do_email()
    formulario = client.get(link, follow=True)
    client.post(formulario.redirect_chain[-1][0], {"new_password1": "gato-dormindo-99"})

    de_novo = client.get(link, follow=True)
    assert "Este link não vale mais" in de_novo.content.decode()
    client.post(de_novo.redirect_chain[-1][0] if de_novo.redirect_chain else link, {"new_password1": "outra-senha-77"})
    tutora.refresh_from_db()
    assert tutora.check_password("gato-dormindo-99")


@pytest.mark.parametrize(("segundos", "vale"), [(3600, True), (3601, False)])
def test_link_vale_uma_hora(client, tutora, monkeypatch, segundos, vale):
    assert settings.PASSWORD_RESET_TIMEOUT == 3600
    # O relógio do token fica parado desde o pedido: com o relógio de verdade, o segundo
    # que vira entre o pedido e o `now()` daqui fazia o caso de 3600 s medir 3601 (o
    # token guarda segundos inteiros) e falhar de vez em quando no CI.
    pedido = datetime.datetime(2026, 9, 16, 9, 0, 0)
    monkeypatch.setattr(PasswordResetTokenGenerator, "_now", lambda self: pedido)
    _pedir_link(client, EMAIL)
    link = _link_do_email()
    depois = pedido + datetime.timedelta(seconds=segundos)
    monkeypatch.setattr(PasswordResetTokenGenerator, "_now", lambda self: depois)

    html = client.get(link, follow=True).content.decode()

    assert ("Este link não vale mais" not in html) is vale
    assert ("Salvar senha nova" in html) is vale


def test_link_adulterado_tem_a_mesma_saida(client, tutora):
    _pedir_link(client, EMAIL)
    adulterado = _link_do_email().rstrip("/") + "x/"

    assert "Este link não vale mais" in client.get(adulterado, follow=True).content.decode()


def test_senha_nova_usa_os_validadores_do_django(client, tutora):
    _pedir_link(client, EMAIL)
    formulario = client.get(_link_do_email(), follow=True)

    resposta = client.post(formulario.redirect_chain[-1][0], {"new_password1": "curta"})

    assert "pelo menos 8 caracteres" in resposta.content.decode()
    tutora.refresh_from_db()
    assert tutora.check_password(SENHA)


def test_email_que_nao_sai_nao_derruba_a_tela(client, tutora, monkeypatch):
    """T-080: sem domínio, o Resend recusa — a tela é a mesma (e o Sentry sabe)."""
    monkeypatch.setattr("contas.views_conta.enviar_email", lambda *a, **k: False)

    resposta = _pedir_link(client, EMAIL)

    assert "Confira seu e-mail" in resposta.content.decode()


def test_email_vazio_nunca_casa_com_os_logins_sem_email(rf, duas_empresas):
    """`PasswordResetForm.get_users("")` casaria com todo login sem e-mail (a equipe):
    a guarda é do próprio envio, não só do formulário."""
    operador = duas_empresas.membro_operador_a_fixo.user
    operador.email = ""
    operador.set_password(SENHA)
    operador.save()

    views_conta._mandar_link(rf.get("/"), "")

    assert mail.outbox == []


def test_operador_com_email_nao_recupera_a_senha_sozinho(client, duas_empresas):
    """§16.6: quem troca a senha do operador é o dono — mesmo que o login tenha e-mail
    (o `seed_demo` dá e-mail aos operadores). A tela é a mesma de qualquer e-mail."""
    operador = duas_empresas.membro_operador_a_fixo.user
    assert Membro.objects.filter(user=operador, papel=Membro.Papel.OPERADOR).exists()
    operador.email = "op@email.com"
    operador.set_password(SENHA)
    operador.save()

    resposta = _pedir_link(client, "op@email.com")

    assert "Confira seu e-mail" in resposta.content.decode()
    assert mail.outbox == []


def test_dono_com_email_recupera_a_senha(client, duas_empresas):
    """Controle do teste acima: o `DONO` recebe o link."""
    dono = duas_empresas.membro_dono_a.user
    dono.email = "dono@email.com"
    dono.set_password(SENHA)
    dono.save()

    _pedir_link(client, "dono@email.com")

    assert [m.to for m in mail.outbox] == [["dono@email.com"]]


# ─── O link leva o `uuid`, nunca a PK (decisão de 10/12/2026, regra da T-081) ───


def test_o_link_leva_o_uuid_e_nao_a_pk(client, tutora):
    _pedir_link(client, EMAIL)
    link = _link_do_email()

    assert f"/entrar/senha-nova/{tutora.uuid}/" in link
    assert f"/{urlsafe_base64_encode(force_bytes(tutora.pk))}/" not in link


def test_link_no_formato_antigo_do_django_nao_vale(client, tutora):
    """O `uidb64` do Django (a PK em base64), com token válido: não acha ninguém —
    a mesma saída do link adulterado. Controle: o mesmo token com o `uuid` vale."""
    token = PasswordResetTokenGenerator().make_token(tutora)
    pela_pk = reverse("senha_nova", kwargs={"uidb64": urlsafe_base64_encode(force_bytes(tutora.pk)), "token": token})
    pelo_uuid = reverse("senha_nova", kwargs={"uidb64": str(tutora.uuid), "token": token})

    assert "Este link não vale mais" in client.get(pela_pk, follow=True).content.decode()
    assert "Este link não vale mais" not in client.get(pelo_uuid, follow=True).content.decode()


def test_cada_conta_nasce_com_um_uuid_proprio(db):
    uma = conta_tutor.criar_conta_tutor("Ana", "11912345671", "a@email.com", SENHA)
    outra = conta_tutor.criar_conta_tutor("Bia", "11912345672", "b@email.com", SENHA)

    assert uma.uuid and outra.uuid and uma.uuid != outra.uuid


# ─── A equipe da plataforma fora da recuperação pública (decisão de 10/12/2026) ───


@pytest.mark.parametrize("papel", ["is_staff", "is_superuser"])
def test_equipe_da_plataforma_nao_recupera_a_senha_pelo_link(client, db, papel):
    """A senha do Admin vê todas as empresas: troca por dentro, nunca por e-mail. A tela é
    a mesma de qualquer e-mail (nada revela que a conta existe). O controle é a
    `test_recuperacao_manda_o_email_do_quadro_15`: o tutor recebe."""
    equipe = Usuario.objects.create_user(username="equipe", email="equipe@email.com", password=SENHA, **{papel: True})

    resposta = _pedir_link(client, "equipe@email.com")

    assert "Confira seu e-mail" in resposta.content.decode()
    assert mail.outbox == []
    # E um link feito à mão para ela, com token válido, também não vale.
    link = reverse("senha_nova", kwargs={"uidb64": str(equipe.uuid), "token": PasswordResetTokenGenerator().make_token(equipe)})
    assert "Este link não vale mais" in client.get(link, follow=True).content.decode()


# ─── A migration dá um uuid diferente a cada login que já existia ───

ANTES_DO_UUID = [("contas", "0006_conta_tutor_unicidade")]


@pytest.mark.django_db(transaction=True, serialized_rollback=True)
def test_migration_da_um_uuid_proprio_a_cada_login_que_ja_existia():
    from django.db import connection
    from django.db.migrations.executor import MigrationExecutor

    try:
        executor = MigrationExecutor(connection)
        executor.migrate(ANTES_DO_UUID)
        apps = executor.loader.project_state(ANTES_DO_UUID).apps
        UsuarioAntigo = apps.get_model("contas", "Usuario")
        pks = [UsuarioAntigo.objects.create(username=f"antigo-{i}").pk for i in range(3)]

        executor = MigrationExecutor(connection)
        executor.migrate(executor.loader.graph.leaf_nodes())

        uuids = list(Usuario.objects.filter(pk__in=pks).values_list("uuid", flat=True))
        assert len(uuids) == 3 and None not in uuids
        assert len(set(uuids)) == 3
    finally:
        executor = MigrationExecutor(connection)
        executor.migrate(executor.loader.graph.leaf_nodes())
