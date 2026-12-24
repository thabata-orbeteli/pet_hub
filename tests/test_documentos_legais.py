"""T-079 — páginas legais e aceite versionado (`docs/arch/telas.md` §17.11.21 ·
`docs/arch/modelagem-dados.md` §3.1.1 · `termos-e-privacidade.html` L1–L6, A1–A8).

Todo teste daqui pede `aceite_de_verdade`: fora daqui, a suíte inteira roda com o aceite
em dia (`tests/conftest.py`), porque tutores e donos de teste nascem direto no ORM.

O "Pronto quando" da tarefa:
- sem aceite, o tutor não cria reserva, mas cancela e paga;
- o operador nunca é bloqueado;
- o dono sem aceite opera a agenda, mas não edita o catálogo.
"""

import dataclasses
import datetime
import re

import pytest
from django.contrib.auth import get_user_model
from django.core.checks import run_checks
from django.core.management import call_command
from django.core.management.base import SystemCheckError
from django.db import IntegrityError, transaction
from django.urls import reverse

from agendamentos.models import Reserva, StatusAgendamento
from agendamentos.services.reserva import criar_reserva
from catalogo.models import PrecoServico
from contas import documentos_legais as legais
from contas.models import AceiteDocumento, DocumentoLegal, Membro, PerfilCliente
from fornecedores.models import Fornecedor
from tests.apoio_celular import celular_unico
from tests import test_reserva as base
from tests.test_reserva import item_fixo, local_

Tipo = DocumentoLegal.Tipo
SENHA = "cachorro-feliz-2026"
ACEITE = reverse("novo_aceite")

pytestmark = pytest.mark.usefixtures("aceite_de_verdade")

fixo = base.fixo


def _texto(html):
    return re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", html)).strip()


def _no_aceite(resposta):
    return resposta.status_code == 302 and resposta["Location"].startswith(ACEITE)


def _aceitar_tudo(usuario):
    legais.aceitar(usuario, legais.pendencias(usuario).lista)


def _tutor(username="tutora"):
    usuario = get_user_model().objects.create_user(username=username)
    PerfilCliente.objects.create(user=usuario, telefone=celular_unico())
    return usuario


def _versao_nova(monkeypatch, tipo):
    """Publica, no registro, uma versão nova de `tipo` — o mesmo arquivo da última (o
    teste prova a regra de versão, não o texto), já em vigor (mesma data da última)."""
    ultima = max((v for v in legais.VERSOES if v.tipo == tipo), key=lambda v: v.numero)
    nova = dataclasses.replace(ultima, numero=ultima.numero + 1)
    monkeypatch.setattr(legais, "VERSOES", (*legais.VERSOES, nova))
    return nova


# ─── O texto: versão, hash e marcadores ───


def test_o_texto_publicado_e_o_do_registro():
    """Cada template de versão publicada bate com o SHA-256 do registro: editar o texto
    sem versão nova quebra aqui (e em produção, `TextoForaDoRegistro`)."""
    for versao in legais.VERSOES:
        legais.conferir_texto(versao)


def test_texto_trocado_sem_versao_nova_levanta():
    versao = dataclasses.replace(legais.VERSOES[0], sha256="0" * 64)

    with pytest.raises(legais.TextoForaDoRegistro):
        legais.conferir_texto(versao)


# Decisão da Thábata (24/12/2026, `/code-review` da busca completa; G148 (b)): o texto fora do
# registro barra o DEPLOY (o system check roda no `migrate`) e não derruba o site: na
# requisição, só o log de erro.


def _erros_do_deploy():
    return {erro.id for erro in run_checks(databases=["default"]) if erro.id.startswith("contas.")}


def _marca_trocada(settings):
    settings.BRAND = {**settings.BRAND, "name": "Outra Marca"}


@pytest.mark.django_db
def test_com_o_texto_em_dia_o_deploy_passa(caplog):
    """Controle: sem linha no banco (primeiro deploy) e com as linhas em dia."""
    assert _erros_do_deploy() == set()
    for tipo in Tipo.values:
        legais.vigente(tipo)
    assert _erros_do_deploy() == set()
    assert not caplog.records


@pytest.mark.django_db
def test_a_linha_do_banco_com_outro_hash_barra_o_deploy_e_so_loga_na_requisicao(caplog):
    versao = legais.versao_vigente(Tipo.TERMOS_USO)
    linha = DocumentoLegal.objects.create(
        tipo=versao.tipo, versao=versao.numero, hash="f" * 64, vigente_desde=legais._vigencia(versao)
    )

    assert _erros_do_deploy() == {"contas.E002"}
    assert legais.documento(versao) == linha
    assert [r.levelname for r in caplog.records] == ["ERROR"] and "outro hash" in caplog.text


@pytest.mark.django_db
def test_trocar_a_marca_sem_versao_nova_barra_o_deploy_e_o_site_continua_no_ar(settings, client, caplog):
    """O hash do banco cobre o template e os valores dos marcadores: trocar o nome da
    marca muda o texto que a pessoa leu, e pede versão nova."""
    tutor = _tutor()
    _aceitar_tudo(tutor)
    client.force_login(tutor)
    _marca_trocada(settings)

    for rota in ("meus_agendamentos", "termos_de_uso", "politica_de_privacidade"):
        assert client.get(reverse(rota)).status_code == 200
    assert any(r.levelname == "ERROR" and "versão nova" in r.getMessage() for r in caplog.records)
    with pytest.raises(SystemCheckError, match="versão nova"):
        call_command("migrate", plan=True, skip_checks=False)  # o comando do deploy


@pytest.mark.django_db
def test_a_versao_nova_libera_o_deploy_com_a_marca_trocada(settings, monkeypatch):
    for tipo in Tipo.values:
        legais.vigente(tipo)
    _marca_trocada(settings)
    assert _erros_do_deploy() == {"contas.E002"}
    for tipo in Tipo.values:
        _versao_nova(monkeypatch, tipo)
    assert _erros_do_deploy() == set()


@pytest.mark.django_db
def test_template_trocado_ou_sumido_barra_o_deploy_e_so_loga_na_requisicao(monkeypatch, client, caplog):
    originais = legais.VERSOES
    monkeypatch.setattr(legais, "VERSOES", tuple(dataclasses.replace(v, sha256="0" * 64) for v in originais))
    assert _erros_do_deploy() == {"contas.E001"}
    assert client.get(reverse("termos_de_uso")).status_code == 200
    assert "mudou depois de publicado" in caplog.text

    monkeypatch.setattr(
        legais, "VERSOES", (*originais[1:], dataclasses.replace(originais[0], template="legal/versoes/nao_existe.html"))
    )
    assert _erros_do_deploy() == {"contas.E001"}


@pytest.mark.django_db
def test_marcador_sem_valor_barra_o_deploy_e_so_loga_na_requisicao(monkeypatch, client, caplog):
    """`docs/legal/README.md`: nenhum documento vai ao ar com marcador sem valor."""
    valores = legais.valores_dos_marcadores()
    monkeypatch.setattr(legais, "valores_dos_marcadores", lambda: {**valores, "CONTATO_PRIVACIDADE": ""})

    assert _erros_do_deploy() == {"contas.E001"}
    assert client.get(reverse("politica_de_privacidade")).status_code == 200
    assert "CONTATO_PRIVACIDADE" in caplog.text


@pytest.mark.django_db
@pytest.mark.parametrize(
    ("rota", "titulo", "trecho", "data", "numero"),
    [
        ("termos_de_uso", "Termos de uso", "Você tem 20 minutos para pagar.", "13/12/2026", 1),
        ("termos_para_pet_shops", "Termos para pet shops", "Pix direto para a sua empresa", "13/12/2026", 1),
        # v2 de 19/12: corrige o pet atendido na exclusão de conta e a senha em hash.
        ("politica_de_privacidade", "Política de privacidade", "00.000.000/0000-00", "19/12/2026", 2),
    ],
)
def test_as_paginas_sao_publicas_com_versao_sumario_e_sem_marcador(client, rota, titulo, trecho, data, numero):
    html = client.get(reverse(rota)).content.decode()
    texto = _texto(html)

    assert "Versão provisória do período de teste." in texto
    assert "<h1" in html and titulo in texto
    assert f"Versão de {data}" in texto
    assert trecho in texto
    assert "{{" not in html and "Auzza" in texto  # a marca vem do BRAND
    assert 'href="#secao-1"' in html and 'id="secao-1"' in html
    assert "Voltar ao sumário" in texto
    assert DocumentoLegal.objects.filter(versao=numero).exists()


@pytest.mark.django_db
def test_a_politica_traz_os_valores_ficticios_do_teste(client):
    texto = _texto(client.get(reverse("politica_de_privacidade")).content.decode())

    assert "Auzza (empresa em constituição)" in texto
    assert "privacidade@auzza.example" in texto


# ─── O aceite: registrado, por documento, só do que mudou ───


@pytest.mark.django_db
def test_criar_conta_e_o_aceite_dos_termos_de_uso_e_da_politica(client):
    html = client.get(reverse("criar_conta")).content.decode()
    assert "Ao continuar, você aceita os" in _texto(html)
    assert reverse("termos_de_uso") in html and reverse("politica_de_privacidade") in html

    client.post(
        reverse("criar_conta"),
        {"nome": "Ana Souza", "celular": "(11) 91234-5678", "email": "ana@email.test", "senha": SENHA},
    )

    usuario = get_user_model().objects.get(email="ana@email.test")
    aceites = AceiteDocumento.objects.filter(usuario=usuario)
    assert {(a.documento.tipo, a.documento.versao, a.empresa) for a in aceites} == {
        (Tipo.TERMOS_USO, 1, None),
        (Tipo.POLITICA_PRIVACIDADE, legais.versao_vigente(Tipo.POLITICA_PRIVACIDADE).numero, None),
    }
    assert all(a.aceito_em for a in aceites)
    assert not legais.pendencias(usuario)


@pytest.mark.django_db
def test_versao_nova_pede_so_o_documento_que_mudou(monkeypatch):
    """A8 — cada documento tem a própria versão e o próprio aceite."""
    tutora = _tutor()
    _aceitar_tudo(tutora)
    assert not legais.pendencias(tutora)

    nova = _versao_nova(monkeypatch, Tipo.POLITICA_PRIVACIDADE)

    [pendencia] = legais.pendencias(tutora).lista
    assert (pendencia.tipo, pendencia.documento.versao) == (Tipo.POLITICA_PRIVACIDADE, nova.numero)


@pytest.mark.django_db
def test_a_tela_lista_so_o_que_mudou_e_o_botao_aceita(client, monkeypatch):
    tutora = _tutor()
    _aceitar_tudo(tutora)
    nova = _versao_nova(monkeypatch, Tipo.POLITICA_PRIVACIDADE)
    client.force_login(tutora)

    texto = _texto(client.get(f"{ACEITE}?next=/meus-agendamentos/").content.decode())

    assert "Atualizamos a política de privacidade." in texto
    assert "Termos de uso" not in texto
    assert f"Versão de {nova.data:%d/%m/%Y}" in texto
    assert "Sem aceitar, dá para ver e cancelar seus agendamentos" in texto

    resposta = client.post(ACEITE, {"documento": [str(legais.vigente(Tipo.POLITICA_PRIVACIDADE).uuid)], "next": "/meus-agendamentos/"})

    assert resposta["Location"] == "/meus-agendamentos/"
    assert not legais.pendencias(tutora)


@pytest.mark.django_db
def test_o_botao_aceita_so_o_que_a_tela_mostrou(client, monkeypatch):
    """Versão nova entre o GET e o POST: o que a pessoa não viu não é aceito por ela."""
    tutora = _tutor()
    client.force_login(tutora)
    termos_v1 = legais.vigente(Tipo.TERMOS_USO)

    resposta = client.post(ACEITE, {"documento": [str(termos_v1.uuid)]})

    assert _no_aceite(resposta)
    assert [p.tipo for p in legais.pendencias(tutora).lista] == [Tipo.POLITICA_PRIVACIDADE]


@pytest.mark.django_db
def test_o_aceite_e_so_de_insercao():
    tutora = _tutor()
    _aceitar_tudo(tutora)
    aceite = AceiteDocumento.objects.filter(usuario=tutora).first()

    with pytest.raises(IntegrityError, match="só de inserção"), transaction.atomic():
        AceiteDocumento.objects.filter(pk=aceite.pk).update(aceito_em=aceite.aceito_em)
    with pytest.raises(IntegrityError, match="só de inserção"), transaction.atomic():
        AceiteDocumento.objects.filter(pk=aceite.pk).delete()


@pytest.mark.django_db
def test_a_pessoa_aceita_uma_vez_so_por_documento():
    tutora = _tutor()
    termos = legais.vigente(Tipo.TERMOS_USO)
    AceiteDocumento.objects.create(usuario=tutora, documento=termos, aceito_em=legais.agora())

    with pytest.raises(IntegrityError), transaction.atomic():
        AceiteDocumento.objects.create(usuario=tutora, documento=termos, aceito_em=legais.agora())
    # Pelo serviço, o segundo clique não quebra nem duplica.
    legais.aceitar(tutora, [legais.Pendencia(termos)])
    assert AceiteDocumento.objects.filter(usuario=tutora, documento=termos).count() == 1


# ─── Os termos para pet shops são da empresa ───


@pytest.mark.django_db
def test_outro_dono_da_mesma_empresa_nao_aceita_de_novo(duas_empresas):
    d = duas_empresas
    primeiro = d.membro_dono_a.user
    segundo = get_user_model().objects.create_user(username="socia")
    Membro.objects.create(user=segundo, empresa=d.empresa_a, papel=Membro.Papel.DONO)

    _aceitar_tudo(primeiro)

    assert [p.tipo for p in legais.pendencias(segundo).lista] == [Tipo.POLITICA_PRIVACIDADE]
    aceite = AceiteDocumento.objects.get(documento__tipo=Tipo.TERMOS_PET_SHOP)
    assert (aceite.empresa, aceite.usuario) == (d.empresa_a, primeiro)
    # A empresa B continua devendo o dela.
    assert Tipo.TERMOS_PET_SHOP in [p.tipo for p in legais.pendencias(d.membro_dono_b.user).lista]


@pytest.mark.django_db
def test_so_o_dono_aceita_pela_empresa(duas_empresas):
    d = duas_empresas
    termos = legais.vigente(Tipo.TERMOS_PET_SHOP)

    with pytest.raises(ValueError):
        legais.aceitar(d.membro_operador_a_fixo.user, [legais.Pendencia(termos, d.empresa_a)])
    with pytest.raises(ValueError):
        legais.aceitar(d.membro_dono_a.user, [legais.Pendencia(termos, d.empresa_b)])
    with pytest.raises(ValueError):
        legais.aceitar(d.membro_dono_a.user, [legais.Pendencia(legais.vigente(Tipo.TERMOS_USO), d.empresa_a)])
    assert not AceiteDocumento.objects.exists()


@pytest.mark.django_db
def test_o_passo_1_do_cadastro_aceita_a_politica_e_a_empresa_os_termos(client):
    """Quadros 2 e 3: a linha fica acima do botão do passo 1; os termos para pet shops
    entram pela empresa quando o passo 2 a cria."""
    html = client.get(reverse("cadastro_conta")).content.decode()
    assert "Ao continuar, você aceita os" in _texto(html) and reverse("termos_para_pet_shops") in html

    client.post(
        reverse("cadastro_conta"),
        {"nome": "Rafael Souza", "celular": "(11) 98765-4321", "email": "rafael@amigofiel.test", "senha": SENHA},
    )
    usuario = get_user_model().objects.get(email="rafael@amigofiel.test")
    assert list(AceiteDocumento.objects.filter(usuario=usuario).values_list("documento__tipo", flat=True)) == [
        Tipo.POLITICA_PRIVACIDADE
    ]

    client.post(
        reverse("cadastro_empresa"),
        {
            "tipo": Fornecedor.Tipo.FIXO,
            "nome": "Pet Shop Amigo Fiel",
            "razao_social": "Amigo Fiel Banho e Tosa Ltda",
            "cnpj": "11.222.333/0001-81",
            "telefone": "(11) 4433-2211",
        },
    )

    empresa = Membro.objects.get(user=usuario).empresa
    aceite = AceiteDocumento.objects.get(documento__tipo=Tipo.TERMOS_PET_SHOP)
    assert (aceite.empresa, aceite.usuario) == (empresa, usuario)
    assert legais.pendencias(usuario).dono_em_dia
    # Os termos de uso não foram aceitos aqui: a conta é tutor também, e a busca os pede.
    assert not legais.pendencias(usuario).tutor_em_dia


# ─── Pronto quando: o tutor ───


@pytest.mark.django_db
def test_sem_aceite_o_tutor_nao_cria_reserva_mas_cancela_e_paga(client, fixo, relogio):
    """A3 — o modo limitado: reserva nova leva ao aceite; Meus agendamentos (ver, pagar
    o Pix pendente, cancelar) segue."""
    relogio.momento = local_(5)
    reserva = criar_reserva(fixo.cliente, fixo.fornecedor, [item_fixo(fixo.pet, 10)])
    client.force_login(fixo.cliente.user)
    antes = Reserva.objects.count()

    for rota in ("carrinho", "escolher_horario", "carrinho_agendar"):
        assert _no_aceite(client.get(reverse(rota, args=[fixo.fornecedor.uuid]))), rota
    assert _no_aceite(client.get(reverse("busca")))
    assert _no_aceite(client.post(reverse("confirmar", args=[fixo.fornecedor.uuid]), {}))
    assert Reserva.objects.count() == antes

    lista = client.get(reverse("meus_agendamentos"))
    assert lista.status_code == 200
    assert "Para continuar usando tudo, aceite os termos atualizados." in _texto(lista.content.decode())
    detalhe = client.get(reverse("meu_agendamento", args=[reserva.uuid]))
    assert detalhe.status_code == 200
    assert fixo.empresa_a.chave_pix in detalhe.content.decode()  # a chave para pagar

    url = reverse("cancelar_reserva", args=[reserva.uuid])
    tela = client.get(url)
    assert tela.status_code == 200
    devolvido = re.search(r'name="devolvido" value="(-?\d+)"', tela.content.decode()).group(1)
    client.post(url, {"pet": [str(fixo.pet.uuid)], "devolvido": devolvido})
    assert reserva.agendamentos.get().status == StatusAgendamento.CANCELADO


@pytest.mark.django_db
def test_depois_do_aceite_o_tutor_volta_a_reservar(client, fixo, relogio):
    """O controle: a mesma tela, depois do aceite, não leva mais ao aceite."""
    client.force_login(fixo.cliente.user)
    url = reverse("escolher_horario", args=[fixo.fornecedor.uuid])
    assert _no_aceite(client.get(url))

    _aceitar_tudo(fixo.cliente.user)

    assert not _no_aceite(client.get(url))
    assert "aceite os termos atualizados" not in client.get(reverse("meus_agendamentos")).content.decode()


@pytest.mark.django_db
def test_o_htmx_da_busca_vai_ao_aceite_pela_pagina_inteira(client):
    client.force_login(_tutor())

    resposta = client.get(reverse("busca"), headers={"HX-Request": "true"})

    assert resposta.status_code == 204 and resposta["HX-Redirect"].startswith(ACEITE)


@pytest.mark.django_db
def test_o_visitante_busca_sem_aceite_nenhum(client):
    assert client.get(reverse("busca")).status_code == 200


@pytest.mark.django_db
def test_ao_entrar_a_versao_nova_aparece_antes_de_qualquer_tela(client):
    """A1 — e o "Aceitar e continuar" segue para onde a pessoa ia."""
    tutora = _tutor()
    tutora.set_password(SENHA)
    tutora.save()

    resposta = client.post(f"{reverse('entrar')}?next=/meus-agendamentos/", {"username": "tutora", "password": SENHA})

    assert resposta["Location"] == f"{ACEITE}?next=%2Fmeus-agendamentos%2F"
    texto = _texto(client.get(resposta["Location"]).content.decode())
    assert "Atualizamos os termos de uso e a política de privacidade." in texto
    assert "Ver meus agendamentos" in texto and "Excluir minha conta" in texto


# ─── Pronto quando: o dono ───


@pytest.mark.django_db
def test_o_dono_sem_aceite_opera_a_agenda_mas_nao_edita_o_catalogo(client, duas_empresas):
    """A4 — agenda, fila, taxi dog, "Recebi o Pix" e fechar o dia seguem; catálogo,
    vagas, dados, custos, resultado e confiabilidade levam ao aceite."""
    d = duas_empresas
    client.force_login(d.membro_dono_a.user)

    agenda = client.get(reverse("agenda_do_dia"))
    assert agenda.status_code == 200
    assert "Para continuar usando tudo, aceite os termos atualizados." in _texto(agenda.content.decode())
    assert client.get(reverse("fechar_o_dia")).status_code == 200

    loja = d.fornecedor_a_fixo
    lote = {"unidade": loja.uuid, "especie": "CAO", "modo_banho": "COBRADO", "preco_banho_MINI": "50", "tempo_banho_MINI": "40"}
    assert _no_aceite(client.post(reverse("catalogo_servicos"), lote))
    assert not PrecoServico.objects.filter(item_catalogo__fornecedor=loja).exists()
    for rota in (
        "catalogo_servicos",
        "vagas_e_horarios",
        "dados_do_pet_shop",
        "painel_chave_pix",
        "custos",
        "resultado_do_mes",
        "minha_confiabilidade",
    ):
        assert _no_aceite(client.get(reverse(rota))), rota


@pytest.mark.django_db
def test_o_menu_do_dono_sem_aceite_mostra_o_cadeado_e_leva_ao_aceite(client, duas_empresas):
    client.force_login(duas_empresas.membro_dono_a.user)

    html = client.get(reverse("agenda_do_dia")).content.decode()

    catalogo = re.search(r'<a href="([^"]+)"[^>]*data-item="catalogo"', html).group(1)
    assert catalogo.startswith(ACEITE)
    assert "aceite os termos" in html and "data-travado" in html
    agenda = re.search(r'<a href="([^"]+)"[^>]*data-item="agenda"', html).group(1)
    assert agenda == reverse("agenda_do_dia")
    # O fim do menu leva aos documentos do pet shop.
    assert reverse("termos_para_pet_shops") in html and reverse("politica_de_privacidade") in html


@pytest.mark.django_db
def test_depois_do_aceite_o_dono_edita_o_catalogo(client, duas_empresas):
    client.force_login(duas_empresas.membro_dono_a.user)
    _aceitar_tudo(duas_empresas.membro_dono_a.user)

    assert client.get(reverse("catalogo_servicos")).status_code == 200
    assert "data-travado" not in client.get(reverse("agenda_do_dia")).content.decode()


@pytest.mark.django_db
def test_a_tela_do_dono_diz_o_que_continua(client, duas_empresas):
    client.force_login(duas_empresas.membro_dono_a.user)

    texto = _texto(client.get(ACEITE).content.decode())

    assert "Atualizamos os termos para pet shops e a política de privacidade." in texto
    assert "a agenda, a fila, o taxi dog" in texto
    assert "Ir para a agenda do dia" in texto
    assert "Excluir minha conta" not in texto  # a exclusão pela tela é do tutor (T-042)


@pytest.mark.django_db
def test_quem_e_tutor_e_dono_aceita_os_dois_de_uma_vez(client, duas_empresas):
    """A5."""
    dono = duas_empresas.membro_dono_a.user
    PerfilCliente.objects.create(user=dono, telefone=celular_unico())
    client.force_login(dono)

    texto = _texto(client.get(ACEITE).content.decode())

    assert "Atualizamos os termos e a política de privacidade." in texto
    assert "Quem tem os dois papéis aceita os dois termos de uma vez." in texto
    uuids = [str(legais.vigente(t).uuid) for t in Tipo.values]
    client.post(ACEITE, {"documento": uuids})
    assert not legais.pendencias(dono)


# ─── Pronto quando: o operador ───


@pytest.mark.django_db
def test_o_operador_nunca_e_bloqueado(client, duas_empresas):
    d = duas_empresas
    operador = d.membro_operador_a_fixo.user
    operador.set_password(SENHA)
    operador.save()

    assert not legais.pendencias(operador)
    resposta = client.post(reverse("entrar"), {"username": operador.username, "password": SENHA})
    assert not resposta["Location"].startswith(ACEITE)
    html = client.get(reverse("agenda_do_dia")).content.decode()
    assert "aceite os termos" not in html
    # Nem a tela de aceite tem o que mostrar a ele.
    assert not _no_aceite(client.get(ACEITE))


# ─── O rodapé do tutor (item 8, L6) ───


@pytest.mark.django_db
@pytest.mark.parametrize("rota", ["busca", "para_pet_shops", "termos_de_uso"])
def test_o_rodape_do_tutor_nas_telas_dele(client, rota):
    html = client.get(reverse(rota)).content.decode()

    rodape = re.search(r"<footer[^>]*data-rodape-do-tutor.*?</footer>", html, re.S).group(0)
    texto = _texto(rodape)
    for item in ("Termos de uso", "Política de privacidade", "Tenho um pet shop", "Fale com a equipe"):
        assert item in texto


@pytest.mark.django_db
def test_sem_rodape_no_caminho_da_reserva(client, fixo, relogio):
    _aceitar_tudo(fixo.cliente.user)
    client.force_login(fixo.cliente.user)

    assert "data-rodape-do-tutor" in client.get(reverse("meus_agendamentos")).content.decode()
    assert "data-rodape-do-tutor" in client.get(reverse("minha_conta")).content.decode()
    html = client.get(reverse("escolher_horario", args=[fixo.fornecedor.uuid]), follow=True).content.decode()
    assert "data-rodape-do-tutor" not in html


def test_marcador_sem_valor_na_versao_que_ainda_vai_valer_barra_o_deploy(monkeypatch):
    """Publicada com data futura, ela entraria no ar sem outro deploy."""
    from contas.checks import textos_legais_no_registro

    atual = legais.versao_vigente(Tipo.TERMOS_USO)
    futura = dataclasses.replace(atual, numero=atual.numero + 1, data=atual.data + datetime.timedelta(days=3650))
    monkeypatch.setattr(legais, "VERSOES", (*legais.VERSOES, futura))
    assert textos_legais_no_registro(None) == []  # controle
    monkeypatch.setattr(legais, "marcadores_sem_valor", lambda v: ["CONTATO_EQUIPE"] if v is futura else [])
    assert [e.id for e in textos_legais_no_registro(None)] == ["contas.E001"]
