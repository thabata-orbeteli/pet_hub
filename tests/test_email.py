# ruff: noqa: F811 — as fixtures do test_settings.py entram por import e viram parâmetro.
"""T-080 — e-mail em produção (Resend), `docs/arch/hospedagem.md` §13.1, §13.10.

Três coisas: (1) o `settings.py` escolhe o backend pelo ambiente e falha fechado sem
a configuração fora do desenvolvimento; (2) `enviar_email` não derruba a tela quando o
envio falha, e o alerta chega ao Sentry sem o destinatário; (3) o superusuário dispara
um e-mail real pelo Admin (o Render Free não tem Shell).
"""

import smtplib
from pathlib import Path

import pytest
from django.conf import settings
from django.contrib.auth import get_user_model
from django.core import mail
from django.core.exceptions import ImproperlyConfigured
from django.core.mail.backends.base import BaseEmailBackend
from django.test import Client, override_settings
from django.urls import reverse

from nucleo.email import enviar_email
from nucleo.marca import marca
from tests.test_settings import (  # noqa: F401 — fixtures
    EMAIL_FALSO,
    _onde_aparece,
    eventos_do_sentry,
    reload_settings,
)

CHAVE = {"DJANGO_SECRET_KEY": "chave-de-teste-qualquer"}
SMTP = "django.core.mail.backends.smtp.EmailBackend"
CONSOLE = "django.core.mail.backends.console.EmailBackend"
SEM_EMAIL = {nome: None for nome in EMAIL_FALSO}


# ─── (1) O settings.py ───


def test_em_teste_o_backend_e_o_de_memoria():
    """Nenhum e-mail sai da suíte: o pytest-django troca o backend, seja qual for o ambiente."""
    assert settings.EMAIL_BACKEND == "django.core.mail.backends.locmem.EmailBackend"


@pytest.mark.parametrize("ambiente", ["producao", "demonstracao"])
@pytest.mark.parametrize("falta", sorted(EMAIL_FALSO))
def test_fora_do_desenvolvimento_cada_variavel_que_falta_derruba_o_boot(reload_settings, ambiente, falta):
    with pytest.raises(ImproperlyConfigured, match=falta):
        reload_settings({**CHAVE, "PETHUB_AMBIENTE": ambiente, falta: None})


def test_producao_sem_nenhuma_variavel_derruba_o_boot(reload_settings):
    """O caso real do primeiro deploy: o ambiente sem nenhuma das três."""
    with pytest.raises(ImproperlyConfigured, match="EMAIL_HOST_PASSWORD, DEFAULT_FROM_EMAIL, EMAIL_PORT"):
        reload_settings({**CHAVE, **SEM_EMAIL})


def test_variavel_vazia_conta_como_ausente(reload_settings):
    with pytest.raises(ImproperlyConfigured, match="EMAIL_HOST_PASSWORD"):
        reload_settings({**CHAVE, "EMAIL_HOST_PASSWORD": ""})


@pytest.mark.parametrize("porta", ["dois", "25.87", "2587a"])
def test_porta_que_nao_e_numero_derruba_o_boot(reload_settings, porta):
    with pytest.raises(ImproperlyConfigured, match="EMAIL_PORT"):
        reload_settings({**CHAVE, "EMAIL_PORT": porta})


def test_producao_usa_o_smtp_do_resend_com_a_configuracao_do_ambiente(reload_settings):
    fresh = reload_settings(
        {**CHAVE, "EMAIL_HOST_PASSWORD": "re_chave", "DEFAULT_FROM_EMAIL": "onboarding@resend.dev", "EMAIL_PORT": "2587"}
    )
    assert fresh.EMAIL_BACKEND == SMTP
    assert fresh.EMAIL_HOST == "smtp.resend.com"
    assert fresh.EMAIL_HOST_USER == "resend"
    assert fresh.EMAIL_HOST_PASSWORD == "re_chave"  # pragma: allowlist secret
    assert fresh.DEFAULT_FROM_EMAIL == "onboarding@resend.dev"
    assert fresh.SERVER_EMAIL == "onboarding@resend.dev"
    assert fresh.EMAIL_PORT == 2587
    assert (fresh.EMAIL_USE_TLS, fresh.EMAIL_USE_SSL) == (True, False)
    assert fresh.EMAIL_TIMEOUT == 10  # nenhuma tela fica pendurada no SMTP


@pytest.mark.parametrize("porta, tls, ssl", [("587", True, False), ("2587", True, False), ("465", False, True), ("2465", False, True)])
def test_a_porta_decide_entre_starttls_e_ssl(reload_settings, porta, tls, ssl):
    """O Django recusa TLS e SSL juntos; o Resend fala SSL direto em 465/2465."""
    fresh = reload_settings({**CHAVE, "EMAIL_PORT": porta})
    assert (fresh.EMAIL_USE_TLS, fresh.EMAIL_USE_SSL) == (tls, ssl)


def test_desenvolvimento_sem_chave_escreve_no_console(reload_settings):
    fresh = reload_settings({**CHAVE, **SEM_EMAIL, "PETHUB_AMBIENTE": "desenvolvimento"})
    assert fresh.EMAIL_BACKEND == CONSOLE
    assert fresh.DEFAULT_FROM_EMAIL  # o Django precisa de um remetente mesmo no console


def test_desenvolvimento_com_a_chave_manda_de_verdade(reload_settings):
    """É como a Thábata confere o envio real na máquina dela, com o Resend sem domínio."""
    fresh = reload_settings({**CHAVE, "PETHUB_AMBIENTE": "desenvolvimento", "EMAIL_PORT": "587"})
    assert fresh.EMAIL_BACKEND == SMTP
    assert fresh.EMAIL_PORT == 587


def test_desenvolvimento_com_a_chave_e_sem_remetente_derruba_o_boot(reload_settings):
    """Ligou o envio real: o resto é obrigatório também — nada de remetente inventado."""
    with pytest.raises(ImproperlyConfigured, match="DEFAULT_FROM_EMAIL"):
        reload_settings({**CHAVE, "PETHUB_AMBIENTE": "desenvolvimento", "DEFAULT_FROM_EMAIL": None})


def test_nenhum_valor_de_email_esta_escrito_no_settings():
    """Remetente e chave vêm de configuração, nunca do código."""
    texto = (Path(settings.BASE_DIR) / "config" / "settings.py").read_text(encoding="utf-8")
    assert "resend.dev" not in texto
    assert "@" not in texto.split("T-080")[1].split("SERVER_EMAIL")[0].replace("webmaster@localhost", "")


def test_render_yaml_declara_as_tres_variaveis_nos_dois_servicos():
    texto = (Path(settings.BASE_DIR) / "render.yaml").read_text(encoding="utf-8")
    servicos = texto.split("  - type: web")[1:]
    assert len(servicos) == 2
    for servico in servicos:
        for nome in EMAIL_FALSO:
            assert f"      - key: {nome}\n        sync: false\n" in servico, nome


# ─── (2) Envio que falha não derruba a tela ───

DESTINO = "tutora.qualquer@exemplo.com.br"


class BackendQueRecusa(BaseEmailBackend):
    """O que o Resend sem domínio faz com qualquer endereço que não o da conta — e o
    texto do servidor repete o destinatário."""

    def send_messages(self, mensagens):
        raise smtplib.SMTPRecipientsRefused(
            {DESTINO: (550, f"You can only send testing emails to your own email address ({DESTINO}).".encode())}
        )


class BackendQueCaiNoTimeout(BaseEmailBackend):
    def send_messages(self, mensagens):
        raise TimeoutError("timed out")


def test_envio_que_sai_devolve_true_e_chega_a_caixa():
    assert enviar_email("Assunto", "texto", DESTINO, html="<p>texto</p>") is True
    assert len(mail.outbox) == 1
    enviado = mail.outbox[0]
    assert enviado.to == [DESTINO]
    assert enviado.from_email == settings.DEFAULT_FROM_EMAIL
    assert enviado.alternatives[0][1] == "text/html"


@pytest.mark.parametrize("backend", [BackendQueRecusa, BackendQueCaiNoTimeout])
def test_envio_que_falha_devolve_false_sem_excecao(backend):
    with override_settings(EMAIL_BACKEND=f"{__name__}.{backend.__name__}"):
        assert enviar_email("Assunto", "texto", DESTINO) is False


def test_envio_que_falha_vira_evento_no_sentry_sem_o_destinatario(eventos_do_sentry):
    with override_settings(EMAIL_BACKEND=f"{__name__}.BackendQueRecusa"):
        assert enviar_email("Assunto", "texto", DESTINO) is False

    assert len(eventos_do_sentry) == 1  # o alarme chegou (§4.23)
    assert "SMTPRecipientsRefused" in str(eventos_do_sentry[0])
    assert _onde_aparece(eventos_do_sentry, DESTINO, "tutora.qualquer") == []


# ─── (3) O disparo pelo Admin ───


def _acao(cliente, *usuarios):
    return cliente.post(
        reverse("admin:contas_usuario_changelist"),
        {"action": "mandar_email_de_teste", "_selected_action": [u.pk for u in usuarios]},
        follow=True,
    )


@pytest.fixture
def superusuario():
    return get_user_model().objects.create_user(
        username="dona", email="dona@exemplo.invalid", is_staff=True, is_superuser=True
    )


def test_erro_500_nao_vai_por_email():
    """§16.3: o `mail_admins` levaria o corpo do POST; o erro vai só ao Sentry."""
    assert settings.ADMINS == []


@pytest.mark.django_db
def test_superusuario_manda_o_email_de_teste_ao_proprio_email(superusuario):
    cliente = Client()
    cliente.force_login(superusuario)

    resposta = _acao(cliente, superusuario)

    assert resposta.status_code == 200
    assert [m.to for m in mail.outbox] == [["dona@exemplo.invalid"]]
    assert marca()["de"] in mail.outbox[0].body  # a marca vem da configuração, com a concordância
    assert settings.BRAND["name"] in mail.outbox[0].subject
    assert "E-mail de teste enviado" in resposta.content.decode()


@pytest.mark.django_db
def test_o_teste_nunca_vai_ao_usuario_selecionado(superusuario):
    """Selecionar um tutor não manda nada a ele: um teste não chega a pessoa real (§16.3)."""
    tutor = get_user_model().objects.create_user(username="tutor", email="tutor@exemplo.invalid")
    cliente = Client()
    cliente.force_login(superusuario)

    _acao(cliente, tutor)

    assert [m.to for m in mail.outbox] == [["dona@exemplo.invalid"]]


@pytest.mark.django_db
def test_superusuario_sem_email_nao_manda_nada():
    sem_email = get_user_model().objects.create_user(username="sem", is_staff=True, is_superuser=True)
    cliente = Client()
    cliente.force_login(sem_email)

    resposta = _acao(cliente, sem_email)

    assert mail.outbox == []
    assert "Sua conta não tem e-mail" in resposta.content.decode()


@pytest.mark.django_db
def test_falha_no_envio_aparece_na_tela_sem_500(superusuario):
    cliente = Client()
    cliente.force_login(superusuario)

    with override_settings(EMAIL_BACKEND=f"{__name__}.BackendQueRecusa"):
        resposta = _acao(cliente, superusuario)

    assert resposta.status_code == 200
    assert "O e-mail não saiu" in resposta.content.decode()


@pytest.mark.django_db
def test_equipe_que_nao_e_superusuario_nao_tem_a_acao():
    """Staff com permissão de editar usuário (o OPERADOR nunca chega aqui, mas a
    regra não depende disso): a ação some da lista e o POST direto não manda nada."""
    from django.contrib.auth.models import Permission

    equipe = get_user_model().objects.create_user(username="equipe", email="equipe@exemplo.invalid", is_staff=True)
    equipe.user_permissions.add(*Permission.objects.filter(codename__in=["view_usuario", "change_usuario"]))
    cliente = Client()
    cliente.force_login(equipe)

    pagina = cliente.get(reverse("admin:contas_usuario_changelist"))
    assert pagina.status_code == 200
    assert "mandar_email_de_teste" not in pagina.content.decode()

    _acao(cliente, equipe)
    assert mail.outbox == []
