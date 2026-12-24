"""T-071 — chave Pix e mudanças pendentes (`docs/arch/telas.md` §17.11.19 B12–B15, 15a, C16,
C17; `docs/arch/modelagem-dados.md` §3.9.1).

**Até a dona aprovar, vale o aprovado.** O CNPJ novo, a chave Pix nova e o endereço
novo da loja ficam pendentes ao lado do campo; aprovar troca e grava o histórico,
recusar mantém o anterior e exige motivo. A primeira chave de quem já existia sem
chave também é pendente (15a, A55). O que o checkout mostra fica em
`test_tela_checkout.py`, ao lado dos outros testes da *"Reserva criada"*.
"""

from decimal import Decimal

import pytest
from django.contrib import admin
from django.contrib.auth import get_user_model

from fornecedores import mudancas
from fornecedores.admin import EmpresaForm, FornecedorAdmin
from fornecedores.cadastro import DadoRecusado, EnderecoDaLoja
from fornecedores.chave_pix import MENSAGEM_CHAVE_DE_CPF, TipoDeChave
from fornecedores.models import AcaoAdministrativa, Empresa, Fornecedor
from fornecedores.services import (
    CadastroRecusado,
    CoordenadaRecusada,
    TipoFornecedorInvalido,
    conferir_cnpj,
    pedir_troca_de_cnpj,
)
from regioes.models import Regiao

Mudanca = AcaoAdministrativa.Mudanca
Acao = AcaoAdministrativa.Acao

CNPJ_LIVRE = "45723174000110"
OUTRO_CNPJ_LIVRE = "19131243000197"
CPF_FORMATADO = "529.982.247-25"
ENDERECO_NOVO = EnderecoDaLoja(
    cep="09040-000", logradouro="Rua das Figueiras", numero="300", complemento="Sala 2", bairro_texto="Jardim"
)


@pytest.fixture
def equipe(db):
    return get_user_model().objects.create_user(username="equipe@auzza.test", is_staff=True, is_superuser=True)


def _historico(fornecedor):
    return list(
        AcaoAdministrativa.objects.filter(fornecedor=fornecedor).values_list("acao", "mudanca", "motivo").order_by("id")
    )


# ─── Chave Pix (B12, B15) ───


@pytest.mark.django_db
@pytest.mark.parametrize("digitado", [CPF_FORMATADO, "52998224725"])
def test_chave_no_formato_de_cpf_e_recusada_na_troca(duas_empresas, digitado):
    empresa = duas_empresas.empresa_a

    with pytest.raises(DadoRecusado) as recusa:
        mudancas.pedir_troca_de_chave_pix(empresa, TipoDeChave.CNPJ, digitado, confirmou=True)

    assert recusa.value.erros["chave"] == MENSAGEM_CHAVE_DE_CPF
    empresa.refresh_from_db()
    assert empresa.chave_pix_nova is None


@pytest.mark.django_db
def test_troca_de_chave_fica_pendente_e_a_atual_continua_valendo(duas_empresas):
    empresa = duas_empresas.empresa_a
    atual = empresa.chave_pix

    mudancas.pedir_troca_de_chave_pix(empresa, TipoDeChave.EMAIL, "Financeiro@A.test", confirmou=True)

    empresa.refresh_from_db()
    assert (empresa.chave_pix, empresa.chave_pix_nova) == (atual, "financeiro@a.test")


@pytest.mark.django_db
def test_troca_de_chave_exige_a_confirmacao_e_recusa_a_chave_atual(duas_empresas):
    empresa = duas_empresas.empresa_b

    with pytest.raises(DadoRecusado) as sem_confirmar:
        mudancas.pedir_troca_de_chave_pix(empresa, TipoDeChave.EMAIL, "outra@b.test", confirmou=False)
    with pytest.raises(DadoRecusado) as igual:
        mudancas.pedir_troca_de_chave_pix(empresa, TipoDeChave.EMAIL, "PIX@empresa-b.test", confirmou=True)

    assert "confirmo" in sem_confirmar.value.erros
    assert igual.value.erros["chave"] == mudancas.MENSAGEM_CHAVE_IGUAL_A_ATUAL
    empresa.refresh_from_db()
    assert empresa.chave_pix_nova is None


@pytest.mark.django_db
def test_uma_troca_de_chave_por_vez(duas_empresas):
    """Com uma chave nova em análise, o dono cancela antes de pedir outra: a dona
    nunca aprova uma chave diferente da que conferiu no banco."""
    empresa = duas_empresas.empresa_a
    mudancas.pedir_troca_de_chave_pix(empresa, TipoDeChave.EMAIL, "um@a.test", confirmou=True)

    with pytest.raises(DadoRecusado) as recusa:
        mudancas.pedir_troca_de_chave_pix(empresa, TipoDeChave.EMAIL, "dois@a.test", confirmou=True)
    assert recusa.value.erros["chave"] == mudancas.MENSAGEM_CHAVE_JA_EM_ANALISE

    mudancas.cancelar_troca_da_empresa(empresa, Mudanca.CHAVE_PIX)
    mudancas.pedir_troca_de_chave_pix(empresa, TipoDeChave.EMAIL, "dois@a.test", confirmou=True)
    empresa.refresh_from_db()
    assert empresa.chave_pix_nova == "dois@a.test"


@pytest.mark.django_db
def test_aprovar_troca_a_chave_e_grava_o_historico(duas_empresas, equipe):
    fornecedor = duas_empresas.fornecedor_a_fixo
    mudancas.pedir_troca_de_chave_pix(duas_empresas.empresa_a, TipoDeChave.EMAIL, "nova@a.test", confirmou=True)

    mudancas.aprovar_mudanca(fornecedor, Mudanca.CHAVE_PIX, equipe, esperado="nova@a.test")

    empresa = Empresa.objects.get(pk=duas_empresas.empresa_a.pk)
    assert (empresa.chave_pix, empresa.chave_pix_nova) == ("nova@a.test", None)
    assert _historico(fornecedor) == [(Acao.APROVAR_MUDANCA, Mudanca.CHAVE_PIX, "")]
    assert AcaoAdministrativa.objects.get().ator == equipe


@pytest.mark.django_db
def test_recusar_mantem_a_chave_anterior_e_exige_motivo(duas_empresas, equipe):
    fornecedor = duas_empresas.fornecedor_a_fixo
    empresa = duas_empresas.empresa_a
    atual = empresa.chave_pix
    mudancas.pedir_troca_de_chave_pix(empresa, TipoDeChave.EMAIL, "golpe@x.test", confirmou=True)

    with pytest.raises(mudancas.MudancaRecusada):
        mudancas.recusar_mudanca(fornecedor, Mudanca.CHAVE_PIX, equipe, "  ")
    mudancas.recusar_mudanca(fornecedor, Mudanca.CHAVE_PIX, equipe, "A chave não é da conta do CNPJ.")

    empresa.refresh_from_db()
    assert (empresa.chave_pix, empresa.chave_pix_nova) == (atual, None)
    assert _historico(fornecedor) == [(Acao.RECUSAR_MUDANCA, Mudanca.CHAVE_PIX, "A chave não é da conta do CNPJ.")]
    assert mudancas.ultima_decisao(empresa, Mudanca.CHAVE_PIX).acao == Acao.RECUSAR_MUDANCA


@pytest.mark.django_db
def test_aprovar_ou_recusar_sem_pendente_sem_ator_ou_com_outro_valor_e_recusado(duas_empresas, equipe):
    fornecedor = duas_empresas.fornecedor_a_fixo

    with pytest.raises(mudancas.MudancaRecusada):
        mudancas.aprovar_mudanca(fornecedor, Mudanca.CHAVE_PIX, equipe)
    with pytest.raises(mudancas.MudancaRecusada):
        mudancas.recusar_mudanca(fornecedor, Mudanca.CNPJ, equipe, "motivo")

    mudancas.pedir_troca_de_chave_pix(duas_empresas.empresa_a, TipoDeChave.EMAIL, "nova@a.test", confirmou=True)
    with pytest.raises(mudancas.MudancaRecusada):
        mudancas.aprovar_mudanca(fornecedor, Mudanca.CHAVE_PIX, None, esperado="nova@a.test")
    # Sem dizer o que viu, a dona não aprova a chave (B13).
    with pytest.raises(mudancas.MudancaRecusada, match="Confira"):
        mudancas.aprovar_mudanca(fornecedor, Mudanca.CHAVE_PIX, equipe)
    # O que a dona viu não é o que está pendente: não aprova.
    with pytest.raises(mudancas.MudancaRecusada, match="mudou"):
        mudancas.aprovar_mudanca(fornecedor, Mudanca.CHAVE_PIX, equipe, esperado="outra@a.test")

    empresa = Empresa.objects.get(pk=duas_empresas.empresa_a.pk)
    assert empresa.chave_pix_nova == "nova@a.test"
    assert not AcaoAdministrativa.objects.exists()


@pytest.mark.django_db
def test_a_mudanca_de_uma_empresa_nao_toca_a_outra(duas_empresas, equipe):
    """§16.1 — aprovar pela ficha do fornecedor de A mexe só na empresa de A."""
    mudancas.pedir_troca_de_chave_pix(duas_empresas.empresa_a, TipoDeChave.EMAIL, "nova@a.test", confirmou=True)
    mudancas.pedir_troca_de_chave_pix(duas_empresas.empresa_b, TipoDeChave.EMAIL, "nova@b.test", confirmou=True)

    mudancas.aprovar_mudanca(duas_empresas.fornecedor_a_movel, Mudanca.CHAVE_PIX, equipe, esperado="nova@a.test")

    b = Empresa.objects.get(pk=duas_empresas.empresa_b.pk)
    assert (b.chave_pix, b.chave_pix_nova) == ("pix@empresa-b.test", "nova@b.test")


# ─── A primeira chave de quem já existe sem chave (15a, A55) ───


@pytest.mark.django_db
def test_empresa_aprovada_sem_chave_ganha_a_primeira_como_pendente(duas_empresas, equipe):
    empresa = duas_empresas.empresa_a
    Empresa.objects.filter(pk=empresa.pk).update(chave_pix=None)
    empresa.refresh_from_db()

    mudancas.pedir_troca_de_chave_pix(empresa, TipoDeChave.CNPJ, "11.222.333/0001-81", confirmou=True)
    empresa.refresh_from_db()
    assert (empresa.chave_pix, empresa.chave_pix_nova) == (None, "11222333000181")

    mudancas.aprovar_mudanca(duas_empresas.fornecedor_a_fixo, Mudanca.CHAVE_PIX, equipe, esperado="11222333000181")
    empresa.refresh_from_db()
    assert (empresa.chave_pix, empresa.chave_pix_nova) == ("11222333000181", None)


@pytest.mark.django_db
def test_empresa_sem_unidade_aprovada_usa_o_cadastro_e_nao_a_mudanca(duas_empresas):
    """No cadastro novo a chave passa pela análise do cadastro inteiro (A13)."""
    empresa = duas_empresas.empresa_a
    Fornecedor.objects.filter(empresa=empresa).update(status=Fornecedor.Status.RASCUNHO)

    with pytest.raises(mudancas.MudancaRecusada):
        mudancas.pedir_troca_de_chave_pix(empresa, TipoDeChave.EMAIL, "nova@a.test", confirmou=True)


# ─── CNPJ novo (A8, C16, A34) ───


@pytest.mark.django_db
def test_aprovar_cnpj_novo_troca_e_recusar_mantem(duas_empresas, equipe):
    a, b = duas_empresas.empresa_a, duas_empresas.empresa_b
    pedir_troca_de_cnpj(a, CNPJ_LIVRE)
    pedir_troca_de_cnpj(b, OUTRO_CNPJ_LIVRE)

    mudancas.aprovar_mudanca(duas_empresas.fornecedor_a_fixo, Mudanca.CNPJ, equipe, esperado=CNPJ_LIVRE)
    mudancas.recusar_mudanca(duas_empresas.fornecedor_b_fixo, Mudanca.CNPJ, equipe, "CNPJ inativo na Receita.")

    a.refresh_from_db()
    b.refresh_from_db()
    assert (a.cnpj, a.cnpj_novo) == (CNPJ_LIVRE, None)
    assert (b.cnpj, b.cnpj_novo) == ("22222222000122", None)


@pytest.mark.django_db
def test_cnpj_novo_ja_cadastrado_e_recusado_na_hora_sem_virar_pendente(duas_empresas):
    a = duas_empresas.empresa_a

    with pytest.raises(CadastroRecusado):
        pedir_troca_de_cnpj(a, duas_empresas.empresa_b.cnpj)

    a.refresh_from_db()
    assert a.cnpj_novo is None


@pytest.mark.django_db
def test_admin_nao_cria_empresa_com_o_cnpj_que_outra_espera_aprovar(duas_empresas, equipe):
    """A34 — o form do Admin chama o MESMO serviço do cadastro (§4.1.1): sem isto, a
    empresa criada com o CNPJ pendente da A faria a aprovação da A estourar o UNIQUE."""
    pedir_troca_de_cnpj(duas_empresas.empresa_a, CNPJ_LIVRE)

    form = EmpresaForm(data={"razao_social": "Nova Ltda", "cnpj": CNPJ_LIVRE, "operador_consulta_atraso": ""})

    assert not form.is_valid()
    assert "já está cadastrado" in form.errors["cnpj"][0]
    with pytest.raises(CadastroRecusado):
        conferir_cnpj(CNPJ_LIVRE)


@pytest.mark.django_db
def test_aprovar_cnpj_que_outra_empresa_ganhou_no_meio_e_recusado_sem_500(duas_empresas, equipe):
    """A corrida que a leitura não fecha: o UNIQUE fecha, e a dona vê a frase do
    cadastro, nunca um 500. O pendente continua para ela recusar com motivo."""
    a = duas_empresas.empresa_a
    pedir_troca_de_cnpj(a, CNPJ_LIVRE)
    # Uma porta que pulasse a regra (o shell) — o caso que o UNIQUE pega.
    Empresa.objects.create(razao_social="Fura-fila Ltda", cnpj=OUTRO_CNPJ_LIVRE)
    Empresa.objects.filter(pk=a.pk).update(cnpj_novo=OUTRO_CNPJ_LIVRE)

    with pytest.raises(mudancas.MudancaRecusada, match="já está cadastrado"):
        mudancas.aprovar_mudanca(duas_empresas.fornecedor_a_fixo, Mudanca.CNPJ, equipe, esperado=OUTRO_CNPJ_LIVRE)

    a.refresh_from_db()
    assert (a.cnpj, a.cnpj_novo) == ("11111111000111", OUTRO_CNPJ_LIVRE)
    assert not AcaoAdministrativa.objects.exists()


# ─── Endereço da loja (C16, C17, A9) ───


@pytest.fixture
def loja(duas_empresas):
    fornecedor = duas_empresas.fornecedor_a_fixo
    Fornecedor.objects.filter(pk=fornecedor.pk).update(
        endereco_latitude=Decimal("-23.600000"), endereco_longitude=Decimal("-46.500000")
    )
    fornecedor.refresh_from_db()
    return fornecedor


@pytest.mark.django_db
def test_endereco_novo_fica_pendente_e_o_atual_continua_valendo(loja):
    mudancas.pedir_troca_de_endereco(loja, ENDERECO_NOVO)

    loja.refresh_from_db()
    assert loja.endereco_logradouro == "Rua Teste"
    assert mudancas.endereco_pendente(loja) == EnderecoDaLoja(
        cep="09040000", logradouro="Rua das Figueiras", numero="300", complemento="Sala 2", bairro_texto="Jardim"
    )


@pytest.mark.django_db
def test_endereco_novo_segue_as_regras_do_cadastro(loja, duas_empresas):
    with pytest.raises(TipoFornecedorInvalido):
        mudancas.pedir_troca_de_endereco(duas_empresas.fornecedor_a_movel, ENDERECO_NOVO)
    with pytest.raises(DadoRecusado) as sem_numero:
        mudancas.pedir_troca_de_endereco(loja, EnderecoDaLoja("09040-000", "Rua X", "", "", ""))
    with pytest.raises(DadoRecusado) as fora:
        mudancas.pedir_troca_de_endereco(loja, EnderecoDaLoja("01310-100", "Av. Paulista", "1000", "", ""))
    assert "numero" in sem_numero.value.erros
    assert fora.value.erros["cep"] == mudancas.MENSAGEM_CEP_FORA_DAS_REGIOES

    mudancas.pedir_troca_de_endereco(loja, ENDERECO_NOVO)
    with pytest.raises(DadoRecusado) as de_novo:
        mudancas.pedir_troca_de_endereco(loja, ENDERECO_NOVO)
    assert de_novo.value.erros["cep"] == mudancas.MENSAGEM_ENDERECO_JA_EM_ANALISE


@pytest.mark.django_db
def test_aprovar_endereco_exige_a_coordenada_nova_e_troca_tudo_junto(loja, equipe):
    """A coordenada é da dona, na aprovação (A9): a antiga mediria o km da busca a
    partir da loja velha (§4.18)."""
    mudancas.pedir_troca_de_endereco(loja, ENDERECO_NOVO)

    with pytest.raises(CoordenadaRecusada):
        mudancas.aprovar_mudanca(loja, Mudanca.ENDERECO, equipe)
    loja.refresh_from_db()
    assert loja.endereco_logradouro == "Rua Teste" and loja.endereco_novo_cep == "09040000"

    mudancas.aprovar_mudanca(loja, Mudanca.ENDERECO, equipe, latitude="-23,6650", longitude="-46,5400")

    loja.refresh_from_db()
    santo_andre = Regiao.objects.get(nome="Santo André", tipo=Regiao.Tipo.CIDADE)
    assert (loja.endereco_cep, loja.endereco_logradouro, loja.endereco_numero, loja.endereco_complemento) == (
        "09040000",
        "Rua das Figueiras",
        "300",
        "Sala 2",
    )
    assert loja.endereco_regiao_id == santo_andre.pk or loja.endereco_regiao.pai_id == santo_andre.pk
    assert (loja.endereco_latitude, loja.endereco_longitude) == (Decimal("-23.665000"), Decimal("-46.540000"))
    assert mudancas.endereco_pendente(loja) is None
    assert _historico(loja) == [(Acao.APROVAR_MUDANCA, Mudanca.ENDERECO, "")]


@pytest.mark.django_db
def test_recusar_endereco_mantem_o_atual(loja, equipe):
    mudancas.pedir_troca_de_endereco(loja, ENDERECO_NOVO)

    mudancas.recusar_mudanca(loja, Mudanca.ENDERECO, equipe, "Endereço não confere com o comprovante.")

    loja.refresh_from_db()
    assert (loja.endereco_logradouro, loja.endereco_novo_cep) == ("Rua Teste", None)
    assert loja.endereco_latitude == Decimal("-23.600000")
    assert _historico(loja) == [(Acao.RECUSAR_MUDANCA, Mudanca.ENDERECO, "Endereço não confere com o comprovante.")]


# ─── Admin: a porta de emergência até o back-office (T-072) ───


@pytest.mark.django_db
def test_admin_recusa_chave_de_cpf_na_criacao_e_grava_no_formato_do_dict():
    recusada = EmpresaForm(
        data={"razao_social": "X Ltda", "cnpj": CNPJ_LIVRE, "chave_pix": CPF_FORMATADO, "tipo_da_chave": "CNPJ"}
    )
    sem_tipo = EmpresaForm(data={"razao_social": "X Ltda", "cnpj": CNPJ_LIVRE, "chave_pix": "pix@x.test"})
    aceita = EmpresaForm(
        data={"razao_social": "X Ltda", "cnpj": CNPJ_LIVRE, "chave_pix": "(11) 98765-4321", "tipo_da_chave": "CELULAR"}
    )

    assert recusada.errors["chave_pix"] == [MENSAGEM_CHAVE_DE_CPF]
    assert "chave_pix" in sem_tipo.errors
    assert aceita.is_valid(), aceita.errors
    assert aceita.save().chave_pix == "+5511987654321"


def _requisicao(rf, equipe, dados):
    from django.contrib.messages.storage.fallback import FallbackStorage

    requisicao = rf.post("/", dados)
    requisicao.user = equipe
    requisicao.session = {}
    requisicao._messages = FallbackStorage(requisicao)
    return requisicao


@pytest.mark.django_db
def test_acao_do_admin_mostra_a_chave_e_aprova_so_a_que_a_dona_viu(duas_empresas, equipe, rf):
    """B13 — o primeiro clique mostra a razão social e a chave nova para conferir no
    banco; só o "Aprovar" da página aprova, e aprova a chave que ela viu. Se o dono
    cancelou e pediu outra no meio, nada é aprovado."""
    empresa = duas_empresas.empresa_a
    fornecedor = duas_empresas.fornecedor_a_fixo
    mudancas.pedir_troca_de_chave_pix(empresa, TipoDeChave.EMAIL, "conferida@a.test", confirmou=True)
    modelo = FornecedorAdmin(Fornecedor, admin.site)
    [acao] = [a for a in modelo.actions if a.__name__ == "acao_aprovar_chave_pix"]
    so_a = Fornecedor.objects.filter(pk=fornecedor.pk)

    pagina = acao(modelo, _requisicao(rf, equipe, {}), so_a)
    pagina.render()
    html = pagina.content.decode()
    assert "conferida@a.test" in html and "Empresa A Banho e Tosa Ltda" in html
    assert Empresa.objects.get(pk=empresa.pk).chave_pix_nova == "conferida@a.test"  # nada aprovado ainda

    # No meio: o dono cancela e pede outra.
    mudancas.cancelar_troca_da_empresa(empresa, Mudanca.CHAVE_PIX)
    mudancas.pedir_troca_de_chave_pix(empresa, TipoDeChave.EMAIL, "golpe@x.test", confirmou=True)
    confirmar = _requisicao(rf, equipe, {"confirmado": "1", f"esperado_{fornecedor.pk}": "conferida@a.test"})
    acao(modelo, confirmar, so_a)

    empresa.refresh_from_db()
    assert (empresa.chave_pix, empresa.chave_pix_nova) == ("11.111.111/0001-11", "golpe@x.test")
    assert not AcaoAdministrativa.objects.exists()
    assert any("mudou" in str(m) for m in confirmar._messages)

    # A que ela vê agora, ela aprova.
    acao(modelo, _requisicao(rf, equipe, {"confirmado": "1", f"esperado_{fornecedor.pk}": "golpe@x.test"}), so_a)
    assert Empresa.objects.get(pk=empresa.pk).chave_pix == "golpe@x.test"
    assert AcaoAdministrativa.objects.get().ator == equipe


@pytest.mark.django_db
def test_acao_do_admin_sem_pendente_avisa_sem_excecao(duas_empresas, equipe, rf):
    modelo = FornecedorAdmin(Fornecedor, admin.site)
    [acao] = [a for a in modelo.actions if a.__name__ == "acao_aprovar_chave_pix"]
    requisicao = _requisicao(rf, equipe, {"confirmado": "1"})

    acao(modelo, requisicao, Fornecedor.objects.filter(pk=duas_empresas.fornecedor_b_fixo.pk))

    assert any("Não há chave Pix nova" in str(m) for m in requisicao._messages)


# ─── A tela do dono (`cadastro-fornecedor.html` 23, 24) ───


@pytest.mark.django_db
def test_so_o_dono_abre_a_tela_da_chave(client, duas_empresas):
    client.force_login(duas_empresas.membro_operador_a_fixo.user)
    assert client.get("/painel/chave-pix/").status_code == 403
    assert client.post("/painel/chave-pix/", {"tipo": "EMAIL", "chave": "x@a.test", "confirmo": "sim"}).status_code == 403
    assert Empresa.objects.get(pk=duas_empresas.empresa_a.pk).chave_pix_nova is None


@pytest.mark.django_db
def test_dono_pede_a_troca_pela_tela_e_ve_as_duas_chaves(client, duas_empresas):
    client.force_login(duas_empresas.membro_dono_a.user)

    resposta = client.post("/painel/chave-pix/", {"tipo": "EMAIL", "chave": "financeiro@a.test", "confirmo": "sim"})
    html = client.get("/painel/chave-pix/").content.decode()

    assert resposta.status_code == 302
    assert Empresa.objects.get(pk=duas_empresas.empresa_a.pk).chave_pix_nova == "financeiro@a.test"
    # A empresa B não mudou: a empresa é a do login, nunca da requisição (§16.1).
    assert Empresa.objects.get(pk=duas_empresas.empresa_b.pk).chave_pix_nova is None
    assert "Chave nova em análise" in html and "Os pagamentos continuam na chave atual." in html
    assert "E-mail · financeiro@a.test" in html and "Cancelar a troca" in html


@pytest.mark.django_db
def test_dono_cancela_a_troca_pela_tela(client, duas_empresas):
    mudancas.pedir_troca_de_chave_pix(duas_empresas.empresa_a, TipoDeChave.EMAIL, "nova@a.test", confirmou=True)
    client.force_login(duas_empresas.membro_dono_a.user)

    client.post("/painel/chave-pix/", {"acao": "cancelar"})

    assert Empresa.objects.get(pk=duas_empresas.empresa_a.pk).chave_pix_nova is None


@pytest.mark.django_db
def test_tela_recusa_cpf_no_campo(client, duas_empresas):
    client.force_login(duas_empresas.membro_dono_a.user)

    resposta = client.post("/painel/chave-pix/", {"tipo": "CNPJ", "chave": CPF_FORMATADO, "confirmo": "sim"})

    assert resposta.status_code == 200
    assert MENSAGEM_CHAVE_DE_CPF in resposta.content.decode()
    assert Empresa.objects.get(pk=duas_empresas.empresa_a.pk).chave_pix_nova is None


@pytest.mark.django_db
def test_chave_recusada_mostra_o_motivo_e_corrigir_e_reenviar(client, duas_empresas, equipe):
    mudancas.pedir_troca_de_chave_pix(duas_empresas.empresa_a, TipoDeChave.EMAIL, "golpe@x.test", confirmou=True)
    mudancas.recusar_mudanca(duas_empresas.fornecedor_a_fixo, Mudanca.CHAVE_PIX, equipe, "A chave não é do CNPJ.")
    client.force_login(duas_empresas.membro_dono_a.user)

    html = client.get("/painel/chave-pix/").content.decode()

    assert "Chave nova recusada" in html and "Motivo: A chave não é do CNPJ." in html
    assert "Corrigir e reenviar" in html
    client.force_login(duas_empresas.membro_dono_b.user)
    html_b = client.get("/painel/chave-pix/").content.decode()
    assert "recusada" not in html_b


@pytest.mark.django_db
def test_tela_da_empresa_sem_chave_pede_a_primeira(client, duas_empresas):
    Empresa.objects.filter(pk=duas_empresas.empresa_a.pk).update(chave_pix=None)
    client.force_login(duas_empresas.membro_dono_a.user)

    html = client.get("/painel/chave-pix/").content.decode()
    client.post("/painel/chave-pix/", {"tipo": "EMAIL", "chave": "pix@a.test", "confirmo": "sim"})
    depois = client.get("/painel/chave-pix/").content.decode()

    assert "A empresa ainda não tem chave Pix" in html and "Cadastrar chave" in html
    assert "Chave em análise" in depois and "o pet shop não recebe agendamentos" in depois


@pytest.mark.django_db
def test_dono_ainda_em_cadastro_vai_para_o_passo_da_chave(client, duas_empresas):
    Fornecedor.objects.filter(empresa=duas_empresas.empresa_a).update(status=Fornecedor.Status.RASCUNHO)
    client.force_login(duas_empresas.membro_dono_a.user)

    resposta = client.get("/painel/chave-pix/")

    assert resposta.status_code == 302 and resposta["Location"].endswith("/para-pet-shops/cadastro/chave-pix/")


@pytest.mark.django_db
def test_dono_preso_a_unidade_ve_a_chave_e_nao_pede_nem_cancela_a_troca(client, duas_empresas):
    """A chave é da empresa inteira (§16.1), como o CNPJ. O controle — o dono da empresa
    inteira pede e cancela — são os testes da tela acima."""
    d = duas_empresas
    d.membro_dono_a.fornecedor = d.fornecedor_a_fixo
    d.membro_dono_a.save()
    client.force_login(d.membro_dono_a.user)
    pedido = {"tipo": "EMAIL", "chave": "minha@a.test", "confirmo": "sim"}

    assert client.post("/painel/chave-pix/", pedido).status_code == 403
    assert Empresa.objects.get(pk=d.empresa_a.pk).chave_pix_nova is None
    sem_pendente = client.get("/painel/chave-pix/?trocar=1").content.decode()
    dados = client.get("/painel/dados/").content.decode()

    mudancas.pedir_troca_de_chave_pix(d.empresa_a, TipoDeChave.EMAIL, "nova@a.test", confirmou=True)
    assert client.post("/painel/chave-pix/", {"acao": "cancelar"}).status_code == 403
    assert Empresa.objects.get(pk=d.empresa_a.pk).chave_pix_nova == "nova@a.test"
    pendente = client.get("/painel/chave-pix/").content.decode()

    assert "Enviar para análise" not in sem_pendente and "?trocar=1" not in sem_pendente
    assert 'href="/painel/chave-pix/"' not in dados
    assert "nova@a.test" in pendente and "Cancelar a troca" not in pendente
