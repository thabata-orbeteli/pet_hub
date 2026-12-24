"""T-072 — o back-office da dona: aprovações e ações (`docs/arch/telas.md` §17.11.19
A7, A9, C16, D18, D20, E21–E24, H33; `painel-equipe.html` P7–P14, P16, P17).

O "Pronto quando" da tarefa, um bloco por item:
- toda ação → 403 para tutor e fornecedor (dono e `OPERADOR`);
- recusa sem motivo é recusada;
- aprovar e recusar pelo back-office mandam os e-mails do cadastro (`url_base`);
- toda ação gera uma linha no histórico;
- o link de senha nova gerado no back-office vale uma vez e expira como o do e-mail;
- aprovar exige chave Pix, no serviço (A33), e o fornecedor criado no Admin tem
  caminho para `EM_ANALISE`.
"""

import datetime
import re
from decimal import Decimal

import pytest
from django.contrib import admin
from django.contrib.auth import get_user_model
from django.contrib.auth.tokens import PasswordResetTokenGenerator
from django.contrib.messages.storage.fallback import FallbackStorage
from django.core import mail
from django.test import RequestFactory, override_settings
from django.urls import reverse

from agendamentos.services import backoffice
from contas import conta_tutor
from contas.models import Membro
from fornecedores import cadastro, mudancas
from fornecedores.admin import FornecedorAdmin, acao_enviar_para_analise
from fornecedores.chave_pix import TipoDeChave
from fornecedores.models import AcaoAdministrativa, AtendimentoRegiao, Empresa, Fornecedor
from fornecedores.services import (
    MENSAGEM_APROVAR_SEM_CHAVE_PIX,
    TransicaoDeStatusInvalida,
    aprovar,
    mudar_status,
    pausar,
)
from nucleo.contato import contato_da_equipe
from nucleo.parametros import REGISTRO, Parametro
from regioes.models import Regiao
from regioes.viacep import DadosCep
from agendamentos.models import Reserva, StatusAgendamento
from fornecedores.models import Profissional
from pets.models import Raca
from pets.services import criar_pet
from tests.test_cadastro_fornecedor import cadastro_completo_fixo, criar_usuario
from tests.apoio_agenda import AGORA
from tests.test_painel_equipe import _agendar, _tutor, dia_, local_

Status = Fornecedor.Status
Acao = AcaoAdministrativa.Acao
Mudanca = AcaoAdministrativa.Mudanca

URL_BASE = "http://testserver/"
SENHA_DA_EQUIPE = "coelho-atento-31"


# ─── Cenário ───


@pytest.fixture
def cidades(db):
    santo_andre = Regiao.objects.get(nome="Santo André", tipo=Regiao.Tipo.CIDADE)
    return {"santo_andre": santo_andre, "jardim": Regiao.objects.get(nome="Jardim", pai=santo_andre)}


@pytest.fixture
def viacep(monkeypatch):
    monkeypatch.setattr(
        "regioes.cep.consultar_cep",
        lambda cep: DadosCep(cep=cep, logradouro="Rua Bahia", bairro="Jardim", cidade="Santo André", uf="SP"),
    )


@pytest.fixture
def equipe(db):
    return get_user_model().objects.create_user(
        username="equipe@auzza.test", password=SENHA_DA_EQUIPE, first_name="Thábata", is_staff=True, is_superuser=True
    )


@pytest.fixture
def logada(client, equipe):
    client.force_login(equipe)
    return client


@pytest.fixture
def em_analise(cidades, viacep):
    """Um Pet Shop do autocadastro, enviado para análise — dono com e-mail."""
    dono = criar_usuario(email="rafael@amigofiel.test")
    fornecedor = cadastro_completo_fixo(dono)
    cadastro.enviar(fornecedor)
    fornecedor.refresh_from_db()
    mail.outbox.clear()
    return fornecedor


def _historico(fornecedor):
    return list(
        AcaoAdministrativa.objects.filter(fornecedor=fornecedor)
        .order_by("id")
        .values_list("acao", "mudanca", "motivo", "ator__username")
    )


def _conferido(fornecedor):
    empresa = Empresa.objects.get(pk=fornecedor.empresa_id)
    return {"chave_conferida": empresa.chave_pix, "razao_conferida": empresa.razao_social}


def _urls_de_acao(fornecedor):
    """Toda URL do back-office que age, com o POST que ela aceitaria da equipe."""
    uuid = fornecedor.uuid
    return [
        reverse("equipe_cadastros"),
        reverse("equipe_mudancas"),
        reverse("equipe_fornecedores"),
        reverse("equipe_ficha", args=[uuid]),
        reverse("equipe_aprovar", args=[uuid]),
        reverse("equipe_recusar", args=[uuid]),
        reverse("equipe_pausar", args=[uuid]),
        reverse("equipe_reativar", args=[uuid]),
        reverse("equipe_decidir_mudanca", args=[uuid, "chave-pix", "aprovar"]),
        reverse("equipe_decidir_mudanca", args=[uuid, "cnpj", "recusar"]),
        reverse("equipe_decidir_mudanca", args=[uuid, "endereco", "aprovar"]),
        reverse("equipe_link_de_senha"),
    ]


# ─── 403 para tutor e fornecedor ───


@pytest.mark.django_db
@pytest.mark.parametrize("quem", ["tutor", "dono", "operador", "staff_sem_superusuario"])
def test_toda_acao_e_403_para_tutor_e_fornecedor(client, duas_empresas, quem):
    if quem == "tutor":
        usuario = conta_tutor.criar_conta_tutor("Ana Souza", "11987650001", "ana@tutor.test", "gato-dormindo-99")
    elif quem == "dono":
        usuario = duas_empresas.membro_dono_a.user
    elif quem == "operador":
        usuario = duas_empresas.membro_operador_a_fixo.user
    else:
        usuario = get_user_model().objects.create_user(username="staff@auzza.test", is_staff=True)
    client.force_login(usuario)
    fornecedor = duas_empresas.fornecedor_a_fixo
    Fornecedor.objects.filter(pk=fornecedor.pk).update(status=Status.EM_ANALISE)

    for url in _urls_de_acao(fornecedor):
        assert client.get(url).status_code == 403, url
        resposta = client.post(url, {"motivo": "x", "latitude": "-23,66", "longitude": "-46,53", "conta": "a@b.c"})
        assert resposta.status_code == 403, url

    fornecedor.refresh_from_db()
    assert fornecedor.status == Status.EM_ANALISE
    assert not AcaoAdministrativa.objects.exists()


@pytest.mark.django_db
def test_sem_login_leva_ao_entrar(client, duas_empresas):
    for url in _urls_de_acao(duas_empresas.fornecedor_a_fixo):
        assert client.post(url).status_code == 302, url


# ─── Aprovar (A7, A9, A33) ───


def test_aprovar_pet_shop_grava_a_coordenada_manda_o_email_e_o_historico(
    logada, em_analise, equipe, django_capture_on_commit_callbacks
):
    url = reverse("equipe_aprovar", args=[em_analise.uuid])
    assert 'name="latitude"' in logada.get(url).content.decode()  # A9: só o Pet Shop

    with django_capture_on_commit_callbacks(execute=True):
        resposta = logada.post(url, {"latitude": "-23,6639", "longitude": "-46,5383", **_conferido(em_analise)})

    assert resposta.status_code == 302
    em_analise.refresh_from_db()
    assert em_analise.status == Status.APROVADO
    assert (em_analise.endereco_latitude, em_analise.endereco_longitude) == (Decimal("-23.663900"), Decimal("-46.538300"))
    assert _historico(em_analise) == [(Acao.APROVAR, None, "", equipe.username)]
    assert [e.to for e in mail.outbox] == [["rafael@amigofiel.test"]]
    assert mail.outbox[0].subject == "Seu pet shop foi aprovado na Auzza"
    assert "http://testserver/painel/agenda/" in mail.outbox[0].body


def test_coordenada_recusada_nao_aprova(logada, em_analise):
    resposta = logada.post(
        reverse("equipe_aprovar", args=[em_analise.uuid]),
        {"latitude": "abc", "longitude": "-46,5383", **_conferido(em_analise)},
    )

    html = resposta.content.decode()
    assert resposta.status_code == 200
    assert 'data-erro-campo="latitude"' in html
    assert "Nada foi alterado." in html
    em_analise.refresh_from_db()
    assert em_analise.status == Status.EM_ANALISE
    assert em_analise.endereco_latitude is None
    assert _historico(em_analise) == []


def test_aprovar_sem_chave_pix_e_recusado_no_servico(em_analise, equipe):
    """A33: a regra mora em `mudar_status` — vale para o back-office, o Admin e o seed."""
    Empresa.objects.filter(pk=em_analise.empresa_id).update(chave_pix=None)

    with pytest.raises(TransicaoDeStatusInvalida, match="chave Pix"):
        mudar_status(em_analise, Status.APROVADO, ator=equipe)
    with pytest.raises(TransicaoDeStatusInvalida):
        aprovar(em_analise, equipe, latitude="-23,6639", longitude="-46,5383")

    em_analise.refresh_from_db()
    assert em_analise.status == Status.EM_ANALISE
    assert em_analise.endereco_latitude is None  # a coordenada voltou junto
    assert _historico(em_analise) == []


def test_aprovar_sem_chave_pix_pelo_back_office_diz_que_nada_mudou(logada, em_analise):
    Empresa.objects.filter(pk=em_analise.empresa_id).update(chave_pix=None)

    resposta = logada.post(
        reverse("equipe_aprovar", args=[em_analise.uuid]),
        {"latitude": "-23,6639", "longitude": "-46,5383", "chave_conferida": "", "razao_conferida": "x"},
    )

    html = resposta.content.decode()
    assert MENSAGEM_APROVAR_SEM_CHAVE_PIX in html
    assert "Nada foi alterado." in html
    em_analise.refresh_from_db()
    assert em_analise.status == Status.EM_ANALISE


def test_reativar_nao_passa_pela_regra_da_chave(duas_empresas, equipe):
    """A chave aprovada não some depois da aprovação; reativar só volta a APROVADO."""
    fornecedor = duas_empresas.fornecedor_a_fixo
    pausar(fornecedor, equipe, motivo="teste")
    Empresa.objects.filter(pk=fornecedor.empresa_id).update(chave_pix=None)

    mudar_status(fornecedor, Status.APROVADO, ator=equipe)

    fornecedor.refresh_from_db()
    assert fornecedor.status == Status.APROVADO


def test_aprovar_recusa_a_chave_que_mudou_depois_de_conferida(logada, em_analise):
    """O dono cancelou o envio, trocou a chave e reenviou enquanto a dona conferia:
    ela não aprova o que não viu (B13)."""
    conferido = _conferido(em_analise)
    cadastro.cancelar_envio(em_analise)
    cadastro.salvar_chave_pix(em_analise, TipoDeChave.EMAIL, "outra@amigofiel.test", confirmou=True)
    cadastro.enviar(em_analise)

    resposta = logada.post(
        reverse("equipe_aprovar", args=[em_analise.uuid]), {"latitude": "-23,66", "longitude": "-46,53", **conferido}
    )

    assert "O cadastro mudou enquanto você conferia." in resposta.content.decode()
    em_analise.refresh_from_db()
    assert em_analise.status == Status.EM_ANALISE
    assert em_analise.endereco_latitude is None
    assert _historico(em_analise) == []


def test_pet_movel_aprova_sem_coordenada_e_a_ficha_mostra_cidades(logada, duas_empresas, cidades):
    fornecedor = duas_empresas.fornecedor_a_movel
    Fornecedor.objects.filter(pk=fornecedor.pk).update(status=Status.EM_ANALISE)
    AtendimentoRegiao.objects.create(
        fornecedor=fornecedor, regiao=cidades["jardim"], tipo=AtendimentoRegiao.Tipo.ATENDIMENTO_MOVEL
    )

    ficha = logada.get(reverse("equipe_ficha", args=[fornecedor.uuid])).content.decode()
    confirmar = logada.get(reverse("equipe_aprovar", args=[fornecedor.uuid])).content.decode()
    resposta = logada.post(reverse("equipe_aprovar", args=[fornecedor.uuid]), _conferido(fornecedor))

    assert "Ver os 1 bairro" in ficha and "Jardim" in ficha  # pendência 35 (c)
    assert "Cidade inteira" in ficha  # a "Cidade Teste" do cenário
    assert 'name="latitude"' not in confirmar
    assert "Falta: catálogo, vagas." in confirmar
    assert resposta.status_code == 302
    fornecedor.refresh_from_db()
    assert fornecedor.status == Status.APROVADO
    assert fornecedor.endereco_latitude is None


# ─── Recusar (A7) ───


def test_recusa_sem_motivo_e_recusada(logada, em_analise):
    resposta = logada.post(reverse("equipe_recusar", args=[em_analise.uuid]), {"motivo": "   "})

    html = resposta.content.decode()
    assert resposta.status_code == 200
    assert "Escreva o motivo para recusar." in html
    em_analise.refresh_from_db()
    assert em_analise.status == Status.EM_ANALISE
    assert _historico(em_analise) == []
    assert mail.outbox == []


def test_recusar_manda_o_email_com_o_motivo_e_grava_o_historico(
    logada, em_analise, equipe, django_capture_on_commit_callbacks
):
    motivo = "A chave Pix informada não é da conta da empresa."
    with django_capture_on_commit_callbacks(execute=True):
        resposta = logada.post(reverse("equipe_recusar", args=[em_analise.uuid]), {"motivo": motivo})

    assert resposta.status_code == 302
    em_analise.refresh_from_db()
    assert em_analise.status == Status.RECUSADO
    assert _historico(em_analise) == [(Acao.RECUSAR, None, motivo, equipe.username)]
    assert len(mail.outbox) == 1
    assert motivo in mail.outbox[0].body
    assert "http://testserver/para-pet-shops/cadastro/" in mail.outbox[0].body


# ─── Pausar e reativar (D18) ───


def test_pausar_mostra_o_impacto_exige_motivo_e_grava_o_historico(logada, duas_empresas, equipe):
    fornecedor = duas_empresas.fornecedor_a_fixo
    url = reverse("equipe_pausar", args=[fornecedor.uuid])

    pagina = logada.get(url).content.decode()
    sem_motivo = logada.post(url, {"motivo": ""}).content.decode()
    feito = logada.post(url, {"motivo": "Três cancelamentos pelo pet shop em 30 dias."})

    assert "0 reservas futuras e 0 aguardando Pix continuam valendo." in pagina
    assert "Escreva o motivo para pausar." in sem_motivo
    assert feito.status_code == 302
    fornecedor.refresh_from_db()
    assert fornecedor.status == Status.PAUSADO
    assert _historico(fornecedor) == [(Acao.PAUSAR, None, "Três cancelamentos pelo pet shop em 30 dias.", equipe.username)]

    ficha = logada.get(reverse("equipe_ficha", args=[fornecedor.uuid])).content.decode()
    assert "Pausado · sem reservas novas." in ficha and "Pausado por Thábata" in ficha

    assert logada.post(reverse("equipe_reativar", args=[fornecedor.uuid])).status_code == 302
    fornecedor.refresh_from_db()
    assert fornecedor.status == Status.APROVADO
    assert [linha[0] for linha in _historico(fornecedor)] == [Acao.PAUSAR, Acao.REATIVAR]


def test_impacto_da_pausa_conta_reservas_nao_pets(duas_empresas, relogio):
    """*"{N} reservas futuras e {M} aguardando Pix"* — por reserva (dois pets = 1), só
    o que ainda vai acontecer, o Pix só dentro do prazo, e só deste fornecedor."""
    d = duas_empresas
    loja = d.fornecedor_a_fixo
    outro = Profissional.objects.create(fornecedor=loja, nome="Rafael", atende=True)
    cliente, pet = _tutor("mel")
    segundo_pet = criar_pet(
        cliente=cliente,
        nome="Bob",
        especie="CAO",
        raca=Raca.objects.get(nome="Labrador Retriever", especie="CAO"),
        peso_kg="10.00",
        data_nascimento=datetime.date(2022, 1, 1),
    )
    futura = Reserva.objects.create(fornecedor=loja, cliente=cliente)
    _agendar(futura, pet, local_(dia_(1), 10), profissional=d.profissional_a)
    _agendar(futura, segundo_pet, local_(dia_(1), 10), profissional=outro)
    passada = Reserva.objects.create(fornecedor=loja, cliente=cliente)
    _agendar(passada, pet, local_(dia_(-1), 10), profissional=d.profissional_a)
    pix = Reserva.objects.create(fornecedor=loja, cliente=cliente)
    _agendar(pix, pet, local_(dia_(2), 10), status=StatusAgendamento.AGUARDANDO_PAGAMENTO, profissional=d.profissional_a)
    de_outro = Reserva.objects.create(fornecedor=d.fornecedor_b_fixo, cliente=cliente)
    _agendar(de_outro, pet, local_(dia_(3), 10), profissional=d.profissional_b)

    vencido = Reserva.objects.create(fornecedor=loja, cliente=cliente)
    _agendar(vencido, pet, local_(dia_(4), 10), status=StatusAgendamento.AGUARDANDO_PAGAMENTO, profissional=d.profissional_a)
    Reserva.objects.filter(pk=vencido.pk).update(
        criado_em=AGORA - datetime.timedelta(hours=1), pix_expira_em=AGORA - datetime.timedelta(minutes=40)
    )

    impacto = backoffice.impacto_da_pausa(loja)

    assert (impacto.futuras, impacto.aguardando_pix) == (1, 1)


def test_dono_pausado_ve_o_aviso_com_o_motivo_e_o_operador_nao(client, duas_empresas, equipe):
    fornecedor = duas_empresas.fornecedor_a_fixo
    pausar(fornecedor, equipe, motivo="Três cancelamentos pelo pet shop em 30 dias.")

    client.force_login(duas_empresas.membro_dono_a.user)
    do_dono = client.get(reverse("agenda_do_dia")).content.decode()
    client.force_login(duas_empresas.membro_operador_a_fixo.user)
    do_operador = client.get(reverse("agenda_do_dia")).content.decode()

    assert "Pausado · sem reservas novas." in do_dono
    assert "Motivo: Três cancelamentos pelo pet shop em 30 dias." in do_dono
    assert "data-contato-sem-configuracao" in do_dono  # sem configuração, nada inventado
    assert "Pausado · sem reservas novas." not in do_operador


@override_settings(EQUIPE_WHATSAPP="+55 (11) 99999-0000", EQUIPE_EMAIL="equipe@auzza.test")
def test_contato_da_equipe_vem_da_configuracao(client, duas_empresas, equipe):
    assert contato_da_equipe().link_whatsapp == "https://wa.me/5511999990000"
    pausar(duas_empresas.fornecedor_a_fixo, equipe, motivo="x")
    client.force_login(duas_empresas.membro_dono_a.user)

    html = client.get(reverse("agenda_do_dia")).content.decode()

    assert 'href="https://wa.me/5511999990000"' in html
    assert 'href="mailto:equipe@auzza.test"' in html


def test_sem_configuracao_nao_ha_contato():
    assert not contato_da_equipe()
    assert contato_da_equipe().link_whatsapp == ""


# ─── Mudanças pendentes (C16) ───


def test_mudancas_pendentes_lado_a_lado_e_aprovar_a_chave_que_a_dona_viu(logada, duas_empresas, equipe):
    empresa = duas_empresas.empresa_a
    mudancas.pedir_troca_de_chave_pix(empresa, TipoDeChave.EMAIL, "financeiro@a.test", confirmou=True)
    fornecedor = backoffice.mudancas_pendentes()[0].fornecedor

    lista = logada.get(reverse("equipe_mudancas")).content.decode()
    url = reverse("equipe_decidir_mudanca", args=[fornecedor.uuid, "chave-pix", "aprovar"])
    confirmar = logada.get(url).content.decode()
    resposta = logada.post(url, {"esperado": "financeiro@a.test"})

    assert "11.111.111/0001-11" in lista and "financeiro@a.test" in lista
    assert "confira se o recebedor é Empresa A Banho e Tosa Ltda" in lista
    assert 'name="esperado" value="financeiro@a.test"' in confirmar
    assert resposta.status_code == 302
    empresa.refresh_from_db()
    assert (empresa.chave_pix, empresa.chave_pix_nova) == ("financeiro@a.test", None)
    assert _historico(fornecedor) == [(Acao.APROVAR_MUDANCA, Mudanca.CHAVE_PIX, "", equipe.username)]


def test_aprovar_mudanca_recusa_o_pendente_que_mudou(logada, duas_empresas):
    empresa = duas_empresas.empresa_a
    mudancas.pedir_troca_de_chave_pix(empresa, TipoDeChave.EMAIL, "financeiro@a.test", confirmou=True)
    fornecedor = backoffice.mudancas_pendentes()[0].fornecedor
    mudancas.cancelar_troca_da_empresa(empresa, Mudanca.CHAVE_PIX)
    mudancas.pedir_troca_de_chave_pix(empresa, TipoDeChave.EMAIL, "golpe@x.test", confirmou=True)

    url = reverse("equipe_decidir_mudanca", args=[fornecedor.uuid, "chave-pix", "aprovar"])
    html = logada.post(url, {"esperado": "financeiro@a.test"}).content.decode()

    assert mudancas.MENSAGEM_PENDENTE_MUDOU in html and "Nada foi alterado." in html
    empresa.refresh_from_db()
    assert empresa.chave_pix == "11.111.111/0001-11"
    assert not AcaoAdministrativa.objects.exists()


def test_recusar_mudanca_sem_motivo_e_recusada_e_com_motivo_grava(logada, duas_empresas, equipe):
    empresa = duas_empresas.empresa_b
    mudancas.pedir_troca_de_chave_pix(empresa, TipoDeChave.EMAIL, "nova@b.test", confirmou=True)
    fornecedor = backoffice.mudancas_pendentes()[0].fornecedor
    url = reverse("equipe_decidir_mudanca", args=[fornecedor.uuid, "chave-pix", "recusar"])

    sem_motivo = logada.post(url, {"motivo": "", "esperado": "nova@b.test"}).content.decode()
    empresa.refresh_from_db()
    assert "Escreva o motivo para recusar." in sem_motivo
    assert empresa.chave_pix_nova == "nova@b.test"

    logada.post(url, {"motivo": "A chave não é do CNPJ.", "esperado": "nova@b.test"})
    empresa.refresh_from_db()
    assert (empresa.chave_pix, empresa.chave_pix_nova) == ("pix@empresa-b.test", None)
    assert _historico(fornecedor) == [(Acao.RECUSAR_MUDANCA, Mudanca.CHAVE_PIX, "A chave não é do CNPJ.", equipe.username)]


def test_aprovar_endereco_novo_pede_a_coordenada_nova(logada, cidades, viacep, em_analise, equipe):
    aprovar(em_analise, equipe, latitude="-23,6639", longitude="-46,5383")
    novo = cadastro.EnderecoDaLoja(cep="09040-000", logradouro="Rua das Figueiras", numero="300", complemento="", bairro_texto="Jardim")
    mudancas.pedir_troca_de_endereco(em_analise, novo)
    url = reverse("equipe_decidir_mudanca", args=[em_analise.uuid, "endereco", "aprovar"])
    esperado = {
        "esperado_cep": "09040000",
        "esperado_logradouro": "Rua das Figueiras",
        "esperado_numero": "300",
        "esperado_complemento": "",
        "esperado_bairro_texto": "Jardim",
    }

    confirmar = logada.get(url).content.decode()
    sem_coordenada = logada.post(url, {**esperado, "latitude": "", "longitude": ""}).content.decode()
    feito = logada.post(url, {**esperado, "latitude": "-23,6700", "longitude": "-46,5400"})

    assert 'name="latitude"' in confirmar and "Rua das Figueiras" in confirmar
    assert 'data-erro-campo="latitude"' in sem_coordenada
    assert feito.status_code == 302
    em_analise.refresh_from_db()
    assert (em_analise.endereco_logradouro, em_analise.endereco_latitude) == ("Rua das Figueiras", Decimal("-23.670000"))
    assert [linha[:2] for linha in _historico(em_analise)] == [(Acao.APROVAR, None), (Acao.APROVAR_MUDANCA, Mudanca.ENDERECO)]


def test_mudanca_desconhecida_na_url_e_404(logada, duas_empresas):
    url = reverse("equipe_decidir_mudanca", args=[duas_empresas.fornecedor_a_fixo.uuid, "senha", "aprovar"])
    assert logada.get(url).status_code == 404
    url = reverse("equipe_decidir_mudanca", args=[duas_empresas.fornecedor_a_fixo.uuid, "cnpj", "apagar"])
    assert logada.get(url).status_code == 404


# ─── Link de senha nova (T-014, G82) ───


SENHA = "gato-dormindo-99"


@pytest.fixture
def tutora(db):
    return conta_tutor.criar_conta_tutor("Ana Souza", "11987650002", "ana.souza@email.com", SENHA)


def _pedir_link(logada, uuid, senha=SENHA_DA_EQUIPE):
    return logada.post(reverse("equipe_link_de_senha"), {"passo": "gerar", "usuario": str(uuid), "senha": senha})


def _gerar_link(logada, conta):
    achada = logada.post(reverse("equipe_link_de_senha"), {"passo": "procurar", "conta": conta}).content.decode()
    uuid = re.search(r'name="usuario" value="([^"]+)"', achada).group(1)
    gerado = _pedir_link(logada, uuid).content.decode()
    return re.search(r'value="(http://testserver/entrar/senha-nova/[^"]+/)"', gerado).group(1)


def test_link_do_back_office_vale_uma_vez(logada, tutora, client):
    link = _gerar_link(logada, "(11) 98765-0002")  # pelo celular, como a tutora pediu
    logada.logout()

    formulario = client.get(link, follow=True)
    salva = client.post(formulario.redirect_chain[-1][0], {"new_password1": "outra-senha-boa-77"}, follow=True)
    de_novo = client.get(link, follow=True)

    assert "Senha nova salva" in salva.content.decode()
    assert "Este link não vale mais" in de_novo.content.decode()
    tutora.refresh_from_db()
    assert tutora.check_password("outra-senha-boa-77")


@pytest.mark.parametrize(("segundos", "vale"), [(3600, True), (3601, False)])
def test_link_do_back_office_expira_como_o_do_email(logada, tutora, client, monkeypatch, segundos, vale):
    gerado_em = datetime.datetime(2026, 9, 16, 9, 0, 0)
    monkeypatch.setattr(PasswordResetTokenGenerator, "_now", lambda self: gerado_em)
    link = _gerar_link(logada, "ana.souza@email.com")
    logada.logout()
    monkeypatch.setattr(PasswordResetTokenGenerator, "_now", lambda self: gerado_em + datetime.timedelta(seconds=segundos))

    html = client.get(link, follow=True).content.decode()

    assert ("Salvar senha nova" in html) is vale


def test_link_do_back_office_do_dono(logada, duas_empresas):
    dono = duas_empresas.membro_dono_a.user
    dono.email = "dono.a@petshop.test"
    dono.set_password(SENHA)
    dono.save()

    assert "/entrar/senha-nova/" in _gerar_link(logada, "dono.a@petshop.test")


@pytest.mark.parametrize("quem", ["operador", "equipe", "ninguem"])
def test_link_nao_sai_para_operador_nem_equipe_nem_conta_que_nao_existe(logada, duas_empresas, equipe, quem):
    if quem == "operador":
        usuario = duas_empresas.membro_operador_a_fixo.user
        usuario.email = "operador@petshop.test"
        usuario.set_password(SENHA)
        usuario.save()
        conta = usuario.email
    elif quem == "equipe":
        equipe.email = "equipe@auzza.test"
        equipe.set_password(SENHA)
        equipe.save()
        logada.force_login(equipe)
        conta = equipe.email
    else:
        conta = "ninguem@lugar.test"

    html = logada.post(reverse("equipe_link_de_senha"), {"passo": "procurar", "conta": conta}).content.decode()

    assert "Nenhuma conta de tutor ou dono" in html
    assert 'name="usuario"' not in html


def test_gerar_pelo_uuid_de_operador_tambem_e_recusado(logada, duas_empresas):
    operador = duas_empresas.membro_operador_a_fixo.user
    operador.set_password(SENHA)
    operador.save()

    html = _pedir_link(logada, operador.uuid).content.decode()

    assert "/entrar/senha-nova/" not in html
    assert "Nenhuma conta de tutor ou dono" in html


@pytest.mark.parametrize(
    ("senha", "erro"),
    [("", "Digite sua senha para confirmar."), ("errada", "Senha incorreta."), (SENHA, "Senha incorreta.")],
    ids=["vazia", "errada", "a da conta do link"],
)
def test_link_so_sai_com_a_senha_de_quem_gera(logada, tutora, caplog, senha, erro):
    """A sessão da equipe dura 14 dias: um computador logado não basta para gerar o link.
    Vale a senha de quem está na sessão, nunca a da conta do link; e a recusa não deixa
    no log o rastro de um link que não saiu."""
    with caplog.at_level("WARNING", logger="agendamentos.views_backoffice"):
        html = _pedir_link(logada, tutora.uuid, senha).content.decode()

    assert "/entrar/senha-nova/" not in html
    assert f"</span> {erro}</p>" in html
    assert "Gerar o link para Ana Souza?" in html  # a conta segue achada, para tentar de novo
    assert not [r for r in caplog.records if "Link de senha nova gerado" in r.getMessage()]


def test_link_sem_o_campo_da_senha_no_post_nao_sai(logada, tutora):
    html = logada.post(reverse("equipe_link_de_senha"), {"passo": "gerar", "usuario": str(tutora.uuid)}).content.decode()

    assert "/entrar/senha-nova/" not in html


def test_senha_ao_gerar_o_link_tem_limite_de_tentativas(logada, tutora, monkeypatch):
    """Com a sessão de alguém da equipe, testaria quantas senhas quisesse (§16.6). Passado
    o limite, nem a senha certa gera; procurar a conta não gasta tentativa."""
    monkeypatch.setitem(REGISTRO, "LIMITE_MINHA_CONTA_POR_USUARIO", Parametro(2, "teste", "teste"))
    for _ in range(3):
        logada.post(reverse("equipe_link_de_senha"), {"passo": "procurar", "conta": "11987650002"})
    for _ in range(2):
        assert _pedir_link(logada, tutora.uuid, "errada").status_code == 200

    resposta = _pedir_link(logada, tutora.uuid)

    assert resposta.status_code == 429
    html = resposta.content.decode()
    assert "Muitas tentativas. Tente de novo em" in html and "/entrar/senha-nova/" not in html


# ─── Admin: salvar um usuário pede a senha de quem salva ───


def _post_do_usuario(usuario, **mudar):
    return {
        "username": usuario.username, "email": usuario.email, "first_name": "", "last_name": "", "is_active": "on",
        "date_joined_0": "2026-09-01", "date_joined_1": "09:00:00", "_save": "Salvar", **mudar,
    }


@pytest.mark.parametrize(("senha", "salva"), [(None, False), ("errada", False), (SENHA, False), (SENHA_DA_EQUIPE, True)])
@pytest.mark.parametrize("caminho", ["senha", "email", "criar"])
def test_admin_so_salva_usuario_com_a_senha_de_quem_salva(logada, equipe, tutora, caminho, senha, salva):
    """Os três caminhos que dariam uma conta a quem está num computador logado da
    equipe: trocar a senha, trocar o e-mail (e pedir *"Esqueci a senha"*) e criar outro
    login. `SENHA` é a da conta mudada, que não serve."""
    confirmar = {} if senha is None else {"senha_de_quem_salva": senha}
    if caminho == "senha":
        url = reverse("admin:auth_user_password_change", args=[tutora.pk])
        post = {"password1": "senha-do-invasor-9", "password2": "senha-do-invasor-9", "usable_password": "true"}
    elif caminho == "email":
        url = reverse("admin:contas_usuario_change", args=[tutora.pk])
        post = _post_do_usuario(tutora, email="invasor@lugar.test")
    else:
        url = reverse("admin:contas_usuario_add")
        post = {"username": "invasor", "password1": "senha-do-invasor-9", "password2": "senha-do-invasor-9", "usable_password": "true"}

    assert 'name="senha_de_quem_salva"' in logada.get(url).content.decode()
    resposta = logada.post(url, {**post, **confirmar})

    assert resposta.status_code == (302 if salva else 200)
    tutora.refresh_from_db()
    mudou = {
        "senha": tutora.check_password("senha-do-invasor-9"),
        "email": tutora.email == "invasor@lugar.test",
        "criar": get_user_model().objects.filter(username="invasor").exists(),
    }
    assert mudou == {**dict.fromkeys(mudou, False), caminho: salva}


def test_admin_a_senha_de_quem_salva_tem_o_mesmo_limite_do_link(logada, tutora, monkeypatch):
    monkeypatch.setitem(REGISTRO, "LIMITE_MINHA_CONTA_POR_USUARIO", Parametro(1, "teste", "teste"))
    _pedir_link(logada, tutora.uuid, "errada")

    resposta = logada.post(
        reverse("admin:contas_usuario_change", args=[tutora.pk]),
        _post_do_usuario(tutora, email="nova@lugar.test", senha_de_quem_salva=SENHA_DA_EQUIPE),
    )

    assert "Muitas tentativas. Tente de novo em" in resposta.content.decode()
    tutora.refresh_from_db()
    assert tutora.email == "ana.souza@email.com"


# ─── Admin: o caminho de RASCUNHO para EM_ANALISE (A33) ───


def _request_do_admin(usuario):
    request = RequestFactory().post("/admin/fornecedores/fornecedor/")
    request.user = usuario
    request.session = {}
    request._messages = FallbackStorage(request)
    return request


def test_admin_envia_para_analise_so_o_cadastro_completo(cidades, viacep, equipe):
    completo = cadastro_completo_fixo(criar_usuario())
    incompleto = Fornecedor.objects.create(
        empresa=Empresa.objects.create(razao_social="Incompleta Ltda", cnpj="45723174000110"),
        nome="Incompleto",
        tipo=Fornecedor.Tipo.FIXO,
    )
    modeladmin = FornecedorAdmin(Fornecedor, admin.site)
    request = _request_do_admin(equipe)

    acao_enviar_para_analise(modeladmin, request, Fornecedor.objects.filter(pk__in=[completo.pk, incompleto.pk]))

    completo.refresh_from_db()
    incompleto.refresh_from_db()
    assert completo.status == Status.EM_ANALISE
    assert incompleto.status == Status.RASCUNHO
    mensagens = [str(m) for m in request._messages]
    assert any("Incompleto: falta" in m for m in mensagens)
    assert "acao_enviar_para_analise" in modeladmin.get_actions(request)


# ─── Visão geral e listas (P7, P8) ───


def test_visao_geral_e_listas_mostram_o_que_espera_a_equipe(logada, em_analise, duas_empresas, equipe):
    pausar(duas_empresas.fornecedor_b_fixo, equipe, motivo="teste")
    mudancas.pedir_troca_de_chave_pix(duas_empresas.empresa_a, TipoDeChave.EMAIL, "nova@a.test", confirmou=True)

    visao = logada.get(reverse("equipe")).content.decode()
    cadastros = logada.get(reverse("equipe_cadastros")).content.decode()
    fornecedores = logada.get(reverse("equipe_fornecedores")).content.decode()

    assert 'data-bloco="cadastros"' in visao and "Pet Shop Amigo Fiel" in visao
    assert "Cadastros · 1" in visao and "Mudanças · 1" in visao
    assert "B Fixo" in visao  # bloco de pausados
    assert "Admin (emergência)" in visao
    assert "Pet Shop Amigo Fiel" in cadastros and "Jardim · Santo André" in cadastros
    assert fornecedores.index("B Fixo") < fornecedores.index("A Fixo")  # pausados primeiro


def test_confirmacao_nao_se_atualiza_sozinha_e_a_lista_sim(logada, em_analise):
    lista = logada.get(reverse("equipe_cadastros")).content.decode()
    confirmar = logada.get(reverse("equipe_recusar", args=[em_analise.uuid])).content.decode()

    assert 'hx-trigger="every 60s"' in lista
    assert 'hx-trigger="every 60s"' not in confirmar


def test_ficha_em_analise_mostra_chave_com_a_razao_social_e_o_dono(logada, em_analise):
    html = logada.get(reverse("equipe_ficha", args=[em_analise.uuid])).content.decode()

    assert "11.222.333/0001-81" in html
    assert "confira se o recebedor é Amigo Fiel Banho e Tosa Ltda" in html
    assert "Rafael Souza · (11) •••••-" in html  # celular mascarado
    assert 'data-acao-ficha="aprovar"' in html and 'data-acao-ficha="recusar"' in html
    dono = Membro.objects.get(empresa_id=em_analise.empresa_id).user
    assert dono.email not in html  # a ficha não expõe o e-mail do dono


def test_link_gerado_deixa_rastro_no_log_sem_o_token_e_a_conta_aparece_mascarada(logada, tutora, equipe, caplog):
    """Sem `LOGGING` no projeto, só WARNING+ chega ao log de produção: é ali o rastro de
    quem gerou link para quem (revisor de segurança, T-072). E a conta achada aparece
    mascarada (§16.3): quem digitou o celular não lê o e-mail inteiro."""
    achada = logada.post(reverse("equipe_link_de_senha"), {"passo": "procurar", "conta": "11987650002"}).content.decode()
    assert "ana.souza@email.com" not in achada and "an•••@email.com" in achada
    assert "(11) •••••-0002" in achada

    with caplog.at_level("WARNING", logger="agendamentos.views_backoffice"):
        link = _gerar_link(logada, "11987650002")

    registro = [r for r in caplog.records if "Link de senha nova gerado" in r.getMessage()]
    assert len(registro) == 1 and registro[0].levelname == "WARNING"
    mensagem = registro[0].getMessage()
    assert f"ator={equipe.pk}" in mensagem and f"usuario={tutora.uuid}" in mensagem
    assert link.rstrip("/").rsplit("/", 1)[-1] not in mensagem  # nunca o token
