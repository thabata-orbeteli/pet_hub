"""A equipe digita a senha de novo no Admin e nas ações do back-office depois de um
tempo sem usá-los (`contas.senha_recente`, `docs/arch/seguranca-lgpd.md` §16.6, G158)."""

import time

import pytest
from django.contrib import admin
from django.contrib.auth import get_user_model
from django.urls import reverse

from contas import conta_tutor, senha_recente
from fornecedores.models import AcaoAdministrativa
from nucleo.parametros import REGISTRO, Parametro

SENHA = "coelho-atento-31"
CONFIRMAR = "/equipe/confirmar-senha/"


@pytest.fixture
def relogio(monkeypatch):
    """O `time.time` só deste módulo: o da sessão do Django segue o de verdade."""

    class Relogio:
        agora = time.time()

        def time(self):
            return self.agora

        def passar(self, minutos):
            self.agora += minutos * 60

    relogio = Relogio()
    monkeypatch.setattr(senha_recente, "time", relogio)
    return relogio


@pytest.fixture
def equipe(db):
    return get_user_model().objects.create_user(
        username="equipe@auzza.test", password=SENHA, is_staff=True, is_superuser=True
    )


@pytest.fixture
def logada(client, relogio, equipe):
    assert client.login(username=equipe.username, password=SENHA)
    return client


def _pede_a_senha(resposta):
    return resposta.status_code == 302 and resposta.url.startswith(CONFIRMAR)


def _acoes(fornecedor):
    return [
        *(reverse(f"equipe_{nome}", args=[fornecedor.uuid]) for nome in ("aprovar", "recusar", "pausar", "reativar")),
        reverse("equipe_decidir_mudanca", args=[fornecedor.uuid, "chave-pix", "aprovar"]),
        reverse("equipe_link_de_senha"),
    ]


def test_entrar_confirma_e_o_prazo_e_exato(logada, relogio):
    relogio.passar(15)
    assert _pede_a_senha(logada.get(reverse("equipe_link_de_senha")))


def test_dentro_do_prazo_o_uso_renova_e_ler_o_painel_nao(logada, relogio):
    link = reverse("equipe_link_de_senha")
    relogio.passar(14)
    assert logada.get(link).status_code == 200
    relogio.passar(14)
    assert logada.get(link).status_code == 200  # 28 min depois de entrar, 14 do último uso
    for _ in range(3):  # o painel se atualiza sozinho: não pode segurar a senha
        relogio.passar(5)
        assert logada.get(reverse("equipe")).status_code == 200
    assert _pede_a_senha(logada.get(link))


def test_usar_o_admin_nao_estica_os_14_dias_da_sessao(logada, relogio):
    fim = logada.session.get_expiry_date()
    relogio.passar(14)
    assert logada.get(reverse("admin:index")).status_code == 200  # renovou a marca e gravou a sessão
    assert logada.session.get_expiry_date() == fim
    assert abs(fim.timestamp() - time.time() - 14 * 24 * 3600) < 60


def test_vencido_nenhuma_acao_do_back_office_abre_nem_age(logada, relogio, duas_empresas):
    fornecedor = duas_empresas.fornecedor_a_fixo
    antes = (fornecedor.status, AcaoAdministrativa.objects.count())
    relogio.passar(16)

    for url in _acoes(fornecedor):
        assert _pede_a_senha(logada.get(url)), url
        assert _pede_a_senha(logada.post(url, {"motivo": "x", "confirmado": "sim"})), url

    fornecedor.refresh_from_db()
    assert (fornecedor.status, AcaoAdministrativa.objects.count()) == antes


def test_vencido_o_admin_inteiro_pede_a_senha(logada, equipe, relogio):
    """Cada caminho do G158: criar dono, trocar a conta de um tutor, trocar a senha de
    alguém ou a própria, criar outro login e apagar o contador de tentativas."""
    tutora = conta_tutor.criar_conta_tutor("Ana Souza", "11987650002", "ana@email.com", "gato-dormindo-99")
    relogio.passar(16)
    urls = [
        reverse("admin:index"),
        reverse("admin:contas_membro_add"),
        reverse("admin:contas_perfilcliente_change", args=[tutora.perfil_cliente.pk]),
        reverse("admin:contas_usuario_add"),
        reverse("admin:contas_usuario_change", args=[tutora.pk]),
        reverse("admin:auth_user_password_change", args=[tutora.pk]),
        reverse("admin:password_change"),
        reverse("admin:contas_contadordetentativas_changelist"),
        reverse("admin:jsi18n"),
        reverse("admin:autocomplete"),
    ]
    for url in urls:
        for resposta in (logada.get(url, follow=True), logada.post(url, {"password1": "nova-senha-77", "password2": "nova-senha-77"}, follow=True)):
            assert resposta.redirect_chain[-1][0].startswith(CONFIRMAR), url
            assert "Confirme sua senha" in resposta.content.decode()
    tutora.refresh_from_db()
    assert tutora.check_password("gato-dormindo-99")


def test_todas_as_telas_do_admin_passam_pela_mesma_porta(logada, relogio):
    """Um model registrado amanhã já nasce protegido."""
    relogio.passar(16)
    for modelo in admin.site._registry:
        url = reverse(f"admin:{modelo._meta.app_label}_{modelo._meta.model_name}_changelist")
        assert logada.get(url).status_code == 302, url


def test_a_senha_certa_volta_para_onde_a_pessoa_estava(logada, relogio):
    relogio.passar(16)
    destino = reverse("admin:contas_usuario_changelist") + "?is_staff__exact=1"
    pagina = logada.get(destino, follow=True)

    errada = logada.post(CONFIRMAR, {"senha": "errada", "next": pagina.context["next"]})
    assert "Senha incorreta." in errada.content.decode()
    assert _pede_a_senha(logada.get(reverse("equipe_link_de_senha")))

    certa = logada.post(CONFIRMAR, {"senha": SENHA, "next": pagina.context["next"]})
    assert certa.url == destino
    assert logada.get(destino).status_code == 200


def test_o_next_de_fora_nao_vale(logada):
    assert logada.post(CONFIRMAR, {"senha": SENHA, "next": "https://lugar.test/"}).url == reverse("equipe")


def test_a_senha_tem_limite_e_passado_ele_nem_a_certa_vale(logada, relogio, monkeypatch):
    monkeypatch.setitem(REGISTRO, "LIMITE_MINHA_CONTA_POR_USUARIO", Parametro(2, "teste", "teste"))
    relogio.passar(16)
    for _ in range(2):
        assert logada.post(CONFIRMAR, {"senha": "errada"}).status_code == 200

    resposta = logada.post(CONFIRMAR, {"senha": SENHA})

    assert resposta.status_code == 429 and "Muitas tentativas." in resposta.content.decode()
    assert _pede_a_senha(logada.get(reverse("equipe_link_de_senha")))


def test_sair_do_admin_nao_pede_a_senha(logada, relogio):
    relogio.passar(16)
    logada.post(reverse("admin:logout"))
    assert "_auth_user_id" not in logada.session


def test_quem_nao_e_da_equipe_nao_ve_a_tela_e_nao_ganha_a_marca(client, duas_empresas):
    dono = duas_empresas.membro_dono_a.user
    client.force_login(dono)
    assert senha_recente.SESSAO_SENHA_CONFIRMADA_EM not in client.session
    assert client.get(CONFIRMAR).status_code == 403
    assert client.get(reverse("equipe_link_de_senha")).status_code == 403
    client.logout()
    assert client.get(CONFIRMAR).url.startswith("/entrar/")


def test_sessao_de_antes_desta_regra_pede_a_senha(logada):
    """A sessão aberta antes do deploy não tem a marca."""
    sessao = logada.session
    del sessao[senha_recente.SESSAO_SENHA_CONFIRMADA_EM]
    sessao.save()
    assert _pede_a_senha(logada.get(reverse("equipe_link_de_senha")))
