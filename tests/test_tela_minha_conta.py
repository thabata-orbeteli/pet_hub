"""Tela Minha conta (T-086) — `docs/arch/telas.md` §17.11.8, `marca-identidade.md` §6.9,
`docs/mocks/conta-tutor.html` 5 e 8, `conta-tutor-tablet-desktop.html` K3, K6 e K12.

Meus dados (cada um abre a própria tela), Meus endereços (a lista que vivia em
`/conta/enderecos/`), Meus pets (abre o cadastro já preenchido), *"Cadastrar pet"* e,
no fim, *"Sair"*. Só o que é do tutor logado aparece (§16.1)."""

import datetime
import re
from decimal import Decimal
from html import unescape

import pytest
from django.contrib.auth import get_user_model

from contas import conta_tutor
from contas.models import PerfilCliente
from pets.models import Raca
from pets.services import criar_pet
from tests.apoio_agenda import endereco_em
from tests.apoio_enderecos import cidade

SENHA = "cachorro-feliz-2026"

ROTAS = ["/conta/", "/conta/nome/", "/conta/celular/", "/conta/email/", "/conta/senha/"]


def _texto(html):
    return re.sub(r"\s+", " ", unescape(re.sub(r"<[^>]+>", " ", html))).strip()


def _principal(html):
    return re.search(r"<main.*?</main>", html, re.S).group(0)


@pytest.fixture
def tutora(db, client):
    usuario = conta_tutor.criar_conta_tutor("Ana Souza", "11912345678", "ana.souza@email.com", SENHA)
    client.force_login(usuario)
    return PerfilCliente.objects.get(user=usuario)


def _pet(perfil, nome, raca="Shih Tzu", peso="8", pelagem=None):
    return criar_pet(
        cliente=perfil,
        nome=nome,
        especie="CAO",
        raca=Raca.objects.get(nome=raca, especie="CAO"),
        peso_kg=Decimal(peso),
        data_nascimento=datetime.date(2019, 3, 1),
        pelagem=pelagem,
    )


# ─── Acesso (§16.1) ───


@pytest.mark.django_db
@pytest.mark.parametrize("url", ROTAS)
def test_anonimo_vai_para_o_login(client, url):
    resposta = client.get(url)

    assert resposta.status_code == 302 and resposta["Location"] == f"/entrar/?next={url}"


@pytest.mark.django_db
@pytest.mark.parametrize("url", ROTAS)
def test_quem_nao_e_tutor_recebe_403(client, duas_empresas, url):
    client.force_login(duas_empresas.membro_dono_a.user)

    assert client.get(url).status_code == 403
    assert client.post(url, {"nome": "Outro"}).status_code == 403


@pytest.mark.django_db
def test_a_lista_antiga_de_enderecos_leva_a_minha_conta(client, tutora):
    resposta = client.get("/conta/enderecos/")

    assert resposta.status_code == 302 and resposta["Location"] == "/conta/"


# ─── Meus dados (quadro 5) ───


def test_meus_dados_mostram_os_quatro_e_cada_um_abre_a_propria_tela(client, tutora):
    html = client.get("/conta/").content.decode()
    texto = _texto(html)

    assert "Minha conta" in texto and "Meus dados" in texto
    assert "Nome Ana Souza" in texto
    assert "Celular com WhatsApp (11) 91234-5678" in texto
    assert "E-mail ana.souza@email.com" in texto
    assert "Senha Trocar senha" in texto
    for url in ROTAS[1:]:
        assert f'href="{url}"' in html


@pytest.mark.parametrize(
    ("url", "titulo", "campos"),
    [
        ("/conta/nome/", "Nome", ['name="nome"']),
        ("/conta/celular/", "Celular com WhatsApp", ['name="celular"', 'name="senha_atual"']),
        ("/conta/email/", "E-mail", ['name="email"', 'name="senha_atual"']),
        ("/conta/senha/", "Trocar senha", ['name="senha_atual"', 'name="senha_nova"']),
    ],
)
def test_cada_dado_tem_a_propria_tela_com_salvar_e_voltar(client, tutora, url, titulo, campos):
    html = _principal(client.get(url).content.decode())

    assert re.search(rf"<h1[^>]*>\s*{titulo}\s*</h1>", html)
    assert f'action="{url}"' in html and 'method="post"' in html
    assert all(campo in html for campo in campos)
    assert "Salvar alterações" in html and 'href="/conta/"' in html and "Voltar para Minha conta" in html


@pytest.mark.parametrize(
    ("url", "dados"),
    [
        ("/conta/celular/", {"celular": "11933334444"}),
        ("/conta/email/", {"email": "nova@email.com"}),
        ("/conta/senha/", {"senha_nova": "outra-senha-boa-2026"}),
    ],
)
def test_a_senha_nunca_volta_preenchida(client, tutora, url, dados):
    resposta = client.post(url, {**dados, "senha_atual": "senha-errada"})
    html = resposta.content.decode()

    assert resposta.status_code == 200 and "Senha atual incorreta." in html  # controle: a tela voltou com o erro
    assert "senha-errada" not in html


# ─── Meus endereços (quadros 5 e 8 — a lista da T-062, agora aqui) ───


def test_sem_endereco_a_lista_explica_para_que_serve(client, tutora):
    texto = _texto(client.get("/conta/").content.decode())

    assert "Meus endereços" in texto
    assert "Nenhum endereço salvo. Ele é usado quando o Pet Móvel ou o taxi dog vai até você." in texto
    assert "Adicionar endereço" in texto


def test_os_enderecos_tem_o_selo_do_padrao_e_as_acoes(client, tutora):
    casa = endereco_em(tutora, cidade("Santo André"), apelido="Casa", padrao=True, logradouro="Rua das Flores")
    trabalho = endereco_em(tutora, cidade("Santo André"), apelido="Trabalho", logradouro="Av. Industrial")

    html = client.get("/conta/").content.decode()
    texto = _texto(html)

    assert "Casa Padrão Rua das Flores, 10 · Santo André" in texto
    assert "Trabalho Av. Industrial, 10 · Santo André Usar como padrão" in texto
    assert f'action="/conta/enderecos/{trabalho.uuid}/padrao/"' in html
    assert f'action="/conta/enderecos/{casa.uuid}/padrao/"' not in html
    assert f'href="/conta/enderecos/{casa.uuid}/"' in html and 'aria-label="Editar Casa"' in html
    assert f'href="/conta/enderecos/{trabalho.uuid}/apagar/"' in html and 'aria-label="Apagar Trabalho"' in html
    assert 'href="/conta/enderecos/novo/"' in html


def test_endereco_de_outro_tutor_nao_aparece(client, tutora):
    outro = PerfilCliente.objects.create(user=get_user_model().objects.create_user(username="bia"), telefone="11987654321")
    endereco_em(outro, cidade("Santo André"), apelido="Casa da Bia", logradouro="Rua da Bia")
    endereco_em(tutora, cidade("Santo André"), apelido="Casa", logradouro="Rua das Flores")

    resposta = client.get("/conta/")
    texto = _texto(resposta.content.decode())

    assert resposta.status_code == 200 and "Casa" in texto and "Rua das Flores" in texto  # controle
    assert "Casa da Bia" not in texto and "Rua da Bia" not in texto


# ─── Meus pets ───


def test_meus_pets_mostram_so_os_do_tutor_e_abrem_o_cadastro_preenchido(client, tutora):
    thor = _pet(tutora, "Thor")
    lulu = _pet(tutora, "Lulu", raca="Spitz Alemão (Lulu da Pomerânia)", peso="4.5")
    mel = _pet(tutora, "Mel", raca="SRD", peso="12", pelagem="CURTO")
    outro = PerfilCliente.objects.create(user=get_user_model().objects.create_user(username="bia"), telefone="11987654321")
    rex = _pet(outro, "Rex")

    html = client.get("/conta/").content.decode()
    texto = _texto(html)

    assert "Meus pets" in texto
    assert "Thor Shih Tzu · 8 kg · pelo longo" in texto
    assert "Lulu Spitz Alemão (Lulu da Pomerânia) · 4,5 kg · pelo duplo" in texto
    assert "Mel Sem raça definida · 12 kg · pelo curto" in texto
    for pet in (thor, lulu, mel):
        assert f'href="/pets/{pet.uuid}/"' in html
    assert "Rex" not in texto and str(rex.uuid) not in html


def test_cadastrar_pet_e_sair_no_fim(client, tutora):
    _pet(tutora, "Thor")

    principal = _principal(client.get("/conta/").content.decode())

    assert 'href="/pets/novo/"' in principal and "Cadastrar pet" in principal
    sair = re.search(r'<form method="post" action="/sair/"[^>]*>.*?Sair.*?</form>', principal, re.S)
    assert sair and "csrfmiddlewaretoken" in sair.group(0)
    assert principal.index("Thor") < principal.index("Cadastrar pet") < sair.start()


def test_as_telas_com_dado_pessoal_nao_ficam_no_cache_do_navegador(client, tutora):
    """Computador compartilhado: depois do *"Sair"* (o fim de Minha conta), o *"Voltar"* do
    navegador não pode mostrar do cache os dados, os endereços e os pets (§16.3)."""
    thor = _pet(tutora, "Thor")
    casa = endereco_em(tutora, cidade("Santo André"), apelido="Casa")

    for url in [*ROTAS, f"/pets/{thor.uuid}/", "/conta/enderecos/novo/", f"/conta/enderecos/{casa.uuid}/", f"/conta/enderecos/{casa.uuid}/apagar/"]:
        resposta = client.get(url)
        assert resposta.status_code == 200, url
        assert "no-store" in resposta.get("Cache-Control", ""), url
