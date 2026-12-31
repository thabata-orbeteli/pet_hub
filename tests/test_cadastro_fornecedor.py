"""T-070 — o autocadastro do fornecedor (`docs/arch/telas.md` §17.11.19 A;
`notificacoes.md` §10.1; `cadastro-fornecedor.html` 1–26).

O que a tarefa pede provado ("Pronto quando"):
- enviar exige empresa, onde atende, equipe e vans e chave Pix — catálogo e vagas não;
- em análise o cadastro é só leitura; "Cancelar envio e editar" volta a `RASCUNHO`;
- `RECUSADO` corrige e volta a `EM_ANALISE`;
- o Pet Móvel declara, por cidade, a cidade inteira ou bairros (§3.8.3);
- a mesma conta pode ser tutor e dono;
- os e-mails de aprovação e de recusa saem (backend de teste);
- criar o fornecedor é atômico (A35): falha no meio não deixa fornecedor sem políticas.
"""

import dataclasses

import pytest
from django.contrib.auth import get_user_model
from django.core import mail
from django.urls import reverse

from contas.models import Membro, PerfilCliente
from fornecedores import cadastro
from fornecedores.chave_pix import (
    MENSAGEM_CHAVE_DE_CPF,
    ChaveRecusada,
    TipoDeChave,
    chave_para_exibir,
    normalizar_chave,
    tipo_da_chave,
)
from fornecedores.models import AtendimentoRegiao, Empresa, Fornecedor, PoliticaCondicao, Profissional, Van
from fornecedores.services import CIDADE_INTEIRA, aprovar, recusar
from pets.models import CondicaoPet
from regioes.models import Regiao, RegiaoFaixaCep
from regioes.viacep import DadosCep
from tests.apoio_catalogo import catalogo_minimo
from tests.apoio_celular import celular_unico

Status = Fornecedor.Status

CNPJ = "11222333000181"
CNPJ_FORMATADO = "11.222.333/0001-81"
OUTRO_CNPJ = "45723174000110"
CPF_VALIDO = "52998224725"
CPF_FORMATADO = "529.982.247-25"
SENHA = "cachorro-feliz-2026"


# ─── Apoio ───


@pytest.fixture
def cidades(db):
    """As cidades do piloto e dois bairros de Santo André — da curadoria das
    migrations (`regioes` 0002 e 0004), com as faixas de CEP delas."""
    cidade = Regiao.Tipo.CIDADE
    santo_andre = Regiao.objects.get(nome="Santo André", tipo=cidade)
    sao_bernardo = Regiao.objects.get(nome="São Bernardo do Campo", tipo=cidade)
    jardim = Regiao.objects.get(nome="Jardim", pai=santo_andre)
    centro = Regiao.objects.get(nome="Centro", pai=santo_andre)
    assert RegiaoFaixaCep.objects.filter(regiao=santo_andre, cep_inicio__lte=9040000, cep_fim__gte=9040000).exists()
    return {"santo_andre": santo_andre, "sao_bernardo": sao_bernardo, "jardim": jardim, "centro": centro}


@pytest.fixture
def viacep(monkeypatch):
    """O ViaCEP responde a rua e o bairro "Jardim" de Santo André."""
    monkeypatch.setattr(
        "regioes.cep.consultar_cep",
        lambda cep: DadosCep(cep=cep, logradouro="Rua Bahia", bairro="Jardim", cidade="Santo André", uf="SP"),
    )


def criar_usuario(email=None, nome="Rafael Souza", tutor=True):
    Usuario = get_user_model()
    email = email or f"dono-{celular_unico()}@petshop.test"
    primeiro, _, resto = nome.partition(" ")
    usuario = Usuario.objects.create_user(username=f"u-{email}", email=email, first_name=primeiro, last_name=resto)
    if tutor:
        PerfilCliente.objects.create(user=usuario, telefone=celular_unico())
    return usuario


def dados_da_empresa(tipo=Fornecedor.Tipo.FIXO, cnpj=CNPJ, **extra):
    base = {
        "tipo": tipo,
        "nome": "Pet Shop Amigo Fiel",
        "razao_social": "Amigo Fiel Banho e Tosa Ltda",
        "cnpj": cnpj,
        "telefone": "(11) 4433-2211",
    }
    base.update(extra)
    return cadastro.DadosDaEmpresa(**base)


def cadastro_completo_fixo(usuario, viacep_ativo=True):
    """Um Pet Shop com as quatro obrigatórias feitas — e sem catálogo nem horários."""
    fornecedor = cadastro.iniciar_cadastro(usuario, dados_da_empresa())
    cadastro.salvar_endereco_da_loja(
        fornecedor, cadastro.EnderecoDaLoja(cep="09040000", logradouro="Rua Bahia", numero="50", complemento="", bairro_texto="Jardim")
    )
    cadastro.adicionar_pessoa(fornecedor, "Amanda", atende=True, dirige=False)
    cadastro.salvar_chave_pix(fornecedor, TipoDeChave.CNPJ, CNPJ_FORMATADO, confirmou=True, membro=None)
    fornecedor.refresh_from_db()
    return fornecedor


@pytest.fixture
def equipe_da_plataforma(db):
    return get_user_model().objects.create_user(username="equipe@auzza.test", is_staff=True, is_superuser=True)


# ─── A35: criar o fornecedor é atômico ───


def test_fornecedor_novo_e_politicas_nascem_juntos_ou_nada(db, monkeypatch):
    """Falha ao criar as políticas (o segundo passo do `save()`) desfaz o
    fornecedor — nunca fica um fornecedor sem as três políticas (§4.9)."""
    CondicaoPet.objects.get_or_create(slug="idoso", defaults={"nome": "Idoso"})
    empresa = Empresa.objects.create(razao_social="X Ltda", cnpj=CNPJ)

    def quebra(fornecedor):
        raise RuntimeError("falha no meio")

    monkeypatch.setattr("fornecedores.services.criar_politicas_condicao_padrao", quebra)
    with pytest.raises(RuntimeError):
        Fornecedor.objects.create(
            empresa=empresa, nome="Meio", tipo=Fornecedor.Tipo.FIXO, endereco_cep="", endereco_logradouro="", endereco_numero=""
        )
    assert not Fornecedor.objects.filter(nome="Meio").exists()


def test_iniciar_cadastro_e_atomico(db, monkeypatch):
    """Empresa, fornecedor e o `Membro` DONO num passo só: a falha no último
    desfaz os outros dois (A35) — e o CNPJ fica livre para tentar de novo."""
    usuario = criar_usuario()

    def quebra(*args, **kwargs):
        raise RuntimeError("falha no meio")

    monkeypatch.setattr(Membro.objects, "create", quebra)
    with pytest.raises(RuntimeError):
        cadastro.iniciar_cadastro(usuario, dados_da_empresa())
    assert not Empresa.objects.filter(cnpj=CNPJ).exists()
    assert not Fornecedor.objects.exists()


def test_iniciar_cadastro_cria_rascunho_com_dono_e_politicas(db):
    CondicaoPet.objects.get_or_create(slug="idoso", defaults={"nome": "Idoso"})
    usuario = criar_usuario()
    fornecedor = cadastro.iniciar_cadastro(usuario, dados_da_empresa())
    assert fornecedor.status == Status.RASCUNHO
    assert fornecedor.empresa.cnpj == CNPJ
    assert fornecedor.empresa.chave_pix is None
    assert fornecedor.telefone_contato == "(11) 4433-2211"
    assert Membro.objects.get(user=usuario).papel == Membro.Papel.DONO
    assert PoliticaCondicao.objects.filter(fornecedor=fornecedor).count() == CondicaoPet.objects.count()
    assert cadastro.cadastro_do_usuario(usuario) == fornecedor


# ─── Etapa "Empresa" ───


@pytest.mark.parametrize(
    ("campo", "valor", "mensagem"),
    [
        ("cnpj", "11.222.333/0001-00", "CNPJ inválido"),
        ("razao_social", "  ", "razão social"),
        ("nome", "", "nome do pet shop"),
        ("telefone", "4433-2211", "DDD"),
        ("tipo", "OUTRO", "Pet Shop ou Pet Móvel"),
    ],
)
def test_empresa_recusa_o_campo_errado(db, campo, valor, mensagem):
    with pytest.raises(cadastro.DadoRecusado) as recusa:
        cadastro.iniciar_cadastro(criar_usuario(), dados_da_empresa(**{campo: valor}))
    assert mensagem in recusa.value.erros[campo]
    assert not Empresa.objects.exists()


def test_cnpj_ja_cadastrado_e_recusado_no_campo(db):
    """A8 — inclusive o CNPJ novo que outra empresa espera aprovar."""
    Empresa.objects.create(razao_social="Outra Ltda", cnpj=OUTRO_CNPJ, cnpj_novo=CNPJ)
    with pytest.raises(cadastro.DadoRecusado) as recusa:
        cadastro.iniciar_cadastro(criar_usuario(), dados_da_empresa())
    assert "já está cadastrado na Auzza" in recusa.value.erros["cnpj"]


def test_no_rascunho_o_cnpj_troca_direto(db):
    """A mudança pendente (C16) é de quem já foi aprovado; no rascunho, nada foi aprovado."""
    fornecedor = cadastro.iniciar_cadastro(criar_usuario(), dados_da_empresa())
    cadastro.salvar_empresa(fornecedor, dados_da_empresa(cnpj=OUTRO_CNPJ, nome="Novo Nome"), membro=None)
    fornecedor.refresh_from_db()
    assert fornecedor.empresa.cnpj == OUTRO_CNPJ
    assert fornecedor.empresa.cnpj_novo is None
    assert fornecedor.nome == "Novo Nome"


def test_tipo_so_muda_antes_de_preencher_os_passos_que_dependem_dele(db):
    fornecedor = cadastro.iniciar_cadastro(criar_usuario(), dados_da_empresa())
    cadastro.salvar_empresa(fornecedor, dados_da_empresa(tipo=Fornecedor.Tipo.MOVEL), membro=None)
    fornecedor.refresh_from_db()
    assert fornecedor.tipo == Fornecedor.Tipo.MOVEL
    cadastro.adicionar_van(fornecedor, "Van 1")
    with pytest.raises(cadastro.DadoRecusado) as recusa:
        cadastro.salvar_empresa(fornecedor, dados_da_empresa(tipo=Fornecedor.Tipo.FIXO), membro=None)
    assert recusa.value.erros["tipo"] == cadastro.MENSAGEM_TIPO_TRAVADO
    fornecedor.refresh_from_db()
    assert fornecedor.tipo == Fornecedor.Tipo.MOVEL


@pytest.mark.parametrize(
    ("digitado", "gravado"),
    [("(11) 4433-2211", "(11) 4433-2211"), ("11987654321", "(11) 98765-4321"), ("+55 11 98765-4321", "(11) 98765-4321")],
)
def test_telefone_de_contato_no_formato_do_botao_ligar(digitado, gravado):
    assert cadastro.formatar_telefone(digitado) == gravado


# ─── Etapa "Onde atende" ───


def test_pet_shop_grava_o_endereco_da_loja_com_a_regiao_do_cep(db, cidades, viacep):
    fornecedor = cadastro.iniciar_cadastro(criar_usuario(), dados_da_empresa())
    assert not cadastro.tem_onde_atende(fornecedor)
    cadastro.salvar_endereco_da_loja(
        fornecedor, cadastro.EnderecoDaLoja(cep="09040-000", logradouro="Rua Bahia", numero="50", complemento="", bairro_texto="Jardim")
    )
    fornecedor.refresh_from_db()
    assert fornecedor.endereco_cep == "09040000"
    assert fornecedor.endereco_regiao == cidades["jardim"]
    # A coordenada é da dona, na aprovação (A9) — o cadastro nunca a grava.
    assert fornecedor.endereco_latitude is None
    assert cadastro.tem_onde_atende(fornecedor)


def test_endereco_da_loja_exige_numero(db, cidades, viacep):
    fornecedor = cadastro.iniciar_cadastro(criar_usuario(), dados_da_empresa())
    with pytest.raises(cadastro.DadoRecusado) as recusa:
        cadastro.salvar_endereco_da_loja(
            fornecedor, cadastro.EnderecoDaLoja(cep="09040000", logradouro="Rua Bahia", numero=" ", complemento="", bairro_texto="")
        )
    assert "S/N" in recusa.value.erros["numero"]


def test_pet_movel_declara_por_cidade_a_cidade_inteira_ou_bairros(db, cidades):
    """§3.8.3 — o mesmo fornecedor mistura: Santo André só em bairros, São Bernardo inteira."""
    fornecedor = cadastro.iniciar_cadastro(criar_usuario(), dados_da_empresa(tipo=Fornecedor.Tipo.MOVEL))
    sa, sbc = cidades["santo_andre"], cidades["sao_bernardo"]
    with pytest.raises(cadastro.services.AreaIncompleta) as falta:
        cadastro.salvar_area_do_movel(fornecedor, {sa.pk: None, sbc.pk: CIDADE_INTEIRA})
    assert "Santo André" in falta.value.faltas[0]
    cadastro.salvar_area_do_movel(fornecedor, {sa.pk: {cidades["jardim"].pk}, sbc.pk: CIDADE_INTEIRA})
    regioes = set(
        AtendimentoRegiao.objects.filter(fornecedor=fornecedor, tipo=AtendimentoRegiao.Tipo.ATENDIMENTO_MOVEL).values_list(
            "regiao_id", flat=True
        )
    )
    assert regioes == {cidades["jardim"].pk, sbc.pk}
    assert cadastro.tem_onde_atende(fornecedor)


# ─── Etapa "Equipe e vans" ───


def test_pet_shop_precisa_de_quem_atende_e_movel_tambem_de_van(db):
    fixo = cadastro.iniciar_cadastro(criar_usuario(), dados_da_empresa())
    assert cadastro.faltas_da_equipe(fixo) == ["uma pessoa que atende"]
    cadastro.adicionar_pessoa(fixo, "Carlos", atende=False, dirige=True)
    assert cadastro.faltas_da_equipe(fixo) == ["uma pessoa que atende"]
    cadastro.adicionar_pessoa(fixo, "Amanda", atende=True, dirige=False)
    assert cadastro.faltas_da_equipe(fixo) == []

    movel = cadastro.iniciar_cadastro(criar_usuario(), dados_da_empresa(tipo=Fornecedor.Tipo.MOVEL, cnpj=OUTRO_CNPJ))
    cadastro.adicionar_pessoa(movel, "Paula", atende=True, dirige=False)
    assert cadastro.faltas_da_equipe(movel) == ["uma van", "uma pessoa que dirige a van"]
    van = cadastro.adicionar_van(movel, "Van 1")
    assert van.placa == ""
    assert cadastro.faltas_da_equipe(movel) == ["uma pessoa que dirige a van"]
    cadastro.adicionar_pessoa(movel, "Bruno", atende=False, dirige=True)
    assert cadastro.faltas_da_equipe(movel) == []


def test_no_pet_movel_a_mesma_pessoa_atende_e_dirige(db):
    """G134 (Thábata, 13/12/2026): a van precisa de alguém que dirige, e
    normalmente é quem atende — uma pessoa só fecha a equipe."""
    movel = cadastro.iniciar_cadastro(criar_usuario(), dados_da_empresa(tipo=Fornecedor.Tipo.MOVEL))
    cadastro.adicionar_van(movel, "Van 1")
    paula = cadastro.adicionar_pessoa(movel, "Paula", atende=True, dirige=True)
    assert (paula.atende, paula.dirige) == (True, True)
    assert cadastro.faltas_da_equipe(movel) == []


def test_quem_dirige_inativo_nao_conta_no_movel(db):
    movel = cadastro.iniciar_cadastro(criar_usuario(), dados_da_empresa(tipo=Fornecedor.Tipo.MOVEL))
    cadastro.adicionar_van(movel, "Van 1")
    cadastro.adicionar_pessoa(movel, "Paula", atende=True, dirige=False)
    bruno = cadastro.adicionar_pessoa(movel, "Bruno", atende=False, dirige=True)
    Profissional.objects.filter(pk=bruno.pk).update(ativo=False)
    assert cadastro.faltas_da_equipe(movel) == ["uma pessoa que dirige a van"]


def test_pet_shop_nao_exige_quem_dirige(db):
    """O motorista é exigência do Pet Móvel; o Pet Shop com taxi dog sem
    motorista é a G144 (f), a decidir."""
    fixo = cadastro.iniciar_cadastro(criar_usuario(), dados_da_empresa())
    cadastro.adicionar_pessoa(fixo, "Amanda", atende=True, dirige=False)
    assert cadastro.faltas_da_equipe(fixo) == []


def test_pet_shop_que_oferece_taxi_dog_exige_quem_dirige(db):
    """Thábata, 14/12/2026 (G144 (f))."""
    fixo = cadastro.iniciar_cadastro(criar_usuario(), dados_da_empresa())
    cadastro.adicionar_pessoa(fixo, "Amanda", atende=True, dirige=False)
    Fornecedor.objects.filter(pk=fixo.pk).update(
        taxi_dog_modo=Fornecedor.TaxiDogModo.INCLUSO, deslocamento_medio_minutos=20
    )
    fixo.refresh_from_db()
    assert cadastro.faltas_da_equipe(fixo) == ["uma pessoa que dirige o taxi dog"]
    cadastro.adicionar_pessoa(fixo, "Jorge", atende=False, dirige=True)
    assert cadastro.faltas_da_equipe(fixo) == []


def test_pessoa_sem_funcao_nenhuma_e_recusada(db):
    fixo = cadastro.iniciar_cadastro(criar_usuario(), dados_da_empresa())
    with pytest.raises(cadastro.DadoRecusado) as recusa:
        cadastro.adicionar_pessoa(fixo, "Bruno", atende=False, dirige=False)
    assert recusa.value.erros["funcao"] == cadastro.MENSAGEM_FUNCAO
    assert not Profissional.objects.filter(fornecedor=fixo).exists()


def test_editar_pessoa_troca_as_funcoes(db):
    fixo = cadastro.iniciar_cadastro(criar_usuario(), dados_da_empresa())
    pessoa = cadastro.adicionar_pessoa(fixo, "Carlos", atende=True, dirige=False)
    cadastro.editar_pessoa(fixo, pessoa, "Carlos", atende=True, dirige=True)
    pessoa.refresh_from_db()
    assert (pessoa.atende, pessoa.dirige) == (True, True)
    with pytest.raises(cadastro.DadoRecusado) as recusa:
        cadastro.editar_pessoa(fixo, pessoa, "Carlos", atende=False, dirige=False)
    assert recusa.value.erros["funcao"] == cadastro.MENSAGEM_FUNCAO
    pessoa.refresh_from_db()
    assert (pessoa.atende, pessoa.dirige) == (True, True)


def test_pet_shop_nao_cadastra_van(db):
    fixo = cadastro.iniciar_cadastro(criar_usuario(), dados_da_empresa())
    with pytest.raises(cadastro.services.TipoFornecedorInvalido):
        cadastro.adicionar_van(fixo, "Van 1")


# ─── Etapa "Chave Pix" ───


@pytest.mark.parametrize(
    ("tipo", "digitado", "gravado"),
    [
        (TipoDeChave.CNPJ, CNPJ_FORMATADO, CNPJ),
        (TipoDeChave.EMAIL, "Financeiro@AmigoFiel.com.br", "financeiro@amigofiel.com.br"),
        (TipoDeChave.CELULAR, "(11) 98765-4321", "+5511987654321"),
        (TipoDeChave.ALEATORIA, "123E4567-E89B-42D3-A456-426614174000", "123e4567-e89b-42d3-a456-426614174000"),
    ],
)
def test_chave_dos_quatro_tipos_no_formato_do_dict(tipo, digitado, gravado):
    assert normalizar_chave(tipo, digitado) == gravado
    assert tipo_da_chave(gravado) == tipo


@pytest.mark.parametrize(
    ("tipo", "digitado"),
    [
        (TipoDeChave.CNPJ, CPF_VALIDO),
        (TipoDeChave.CNPJ, CPF_FORMATADO),
        (TipoDeChave.ALEATORIA, CPF_VALIDO),
        (TipoDeChave.EMAIL, CPF_FORMATADO),
        (TipoDeChave.CELULAR, CPF_FORMATADO),
    ],
)
def test_chave_no_formato_de_cpf_e_recusada(tipo, digitado):
    """B12 — o titular da chave é o CNPJ."""
    with pytest.raises(ChaveRecusada) as recusa:
        normalizar_chave(tipo, digitado)
    assert str(recusa.value) == MENSAGEM_CHAVE_DE_CPF


def test_celular_com_onze_digitos_e_celular_quando_o_dono_diz_que_e():
    """DDD + 9 + oito números também tem 11 dígitos: no tipo celular, vale o celular."""
    assert normalizar_chave(TipoDeChave.CELULAR, "11987654321") == "+5511987654321"
    assert chave_para_exibir("+5511987654321") == "(11) 98765-4321"


def test_chave_exige_a_confirmacao(db):
    fornecedor = cadastro.iniciar_cadastro(criar_usuario(), dados_da_empresa())
    with pytest.raises(cadastro.DadoRecusado) as recusa:
        cadastro.salvar_chave_pix(fornecedor, TipoDeChave.CNPJ, CNPJ, confirmou=False, membro=None)
    assert recusa.value.erros["confirmo"] == cadastro.MENSAGEM_CONFIRMAR_CHAVE
    fornecedor.empresa.refresh_from_db()
    assert fornecedor.empresa.chave_pix is None


def test_chave_de_cpf_nao_e_gravada(db):
    fornecedor = cadastro.iniciar_cadastro(criar_usuario(), dados_da_empresa())
    with pytest.raises(cadastro.DadoRecusado) as recusa:
        cadastro.salvar_chave_pix(fornecedor, TipoDeChave.CNPJ, CPF_FORMATADO, confirmou=True, membro=None)
    assert recusa.value.erros["chave"] == MENSAGEM_CHAVE_DE_CPF
    fornecedor.empresa.refresh_from_db()
    assert fornecedor.empresa.chave_pix is None


# ─── Enviar: as obrigatórias ───


def test_enviar_exige_as_quatro_obrigatorias_e_nao_catalogo_nem_horarios(db, cidades, viacep):
    usuario = criar_usuario()
    fornecedor = cadastro.iniciar_cadastro(usuario, dados_da_empresa())
    with pytest.raises(cadastro.CadastroIncompleto) as falta:
        cadastro.enviar(fornecedor)
    assert falta.value.faltas == ["Onde atende", "Equipe e vans", "Chave Pix"]

    cadastro.salvar_endereco_da_loja(
        fornecedor, cadastro.EnderecoDaLoja(cep="09040000", logradouro="Rua Bahia", numero="50", complemento="", bairro_texto="")
    )
    cadastro.adicionar_pessoa(fornecedor, "Amanda", atende=True, dirige=False)
    with pytest.raises(cadastro.CadastroIncompleto) as falta:
        cadastro.enviar(fornecedor)
    assert falta.value.faltas == ["Chave Pix"]
    fornecedor.refresh_from_db()
    assert fornecedor.status == Status.RASCUNHO

    cadastro.salvar_chave_pix(fornecedor, TipoDeChave.CNPJ, CNPJ, confirmou=True, membro=None)
    assert not cadastro.tem_catalogo(fornecedor)
    assert not cadastro.tem_horarios(fornecedor)
    cadastro.enviar(fornecedor)
    fornecedor.refresh_from_db()
    assert fornecedor.status == Status.EM_ANALISE


def test_movel_envia_com_area_van_e_quem_atende_e_dirige(db, cidades):
    fornecedor = cadastro.iniciar_cadastro(criar_usuario(), dados_da_empresa(tipo=Fornecedor.Tipo.MOVEL))
    cadastro.salvar_area_do_movel(fornecedor, {cidades["sao_bernardo"].pk: CIDADE_INTEIRA})
    cadastro.adicionar_pessoa(fornecedor, "Paula", atende=True, dirige=True)
    with pytest.raises(cadastro.CadastroIncompleto) as falta:
        cadastro.enviar(fornecedor)
    assert falta.value.faltas == ["Equipe e vans", "Chave Pix"]
    cadastro.adicionar_van(fornecedor, "Van 1")
    cadastro.salvar_chave_pix(fornecedor, TipoDeChave.EMAIL, "pix@movel.test", confirmou=True, membro=None)
    cadastro.enviar(fornecedor)
    fornecedor.refresh_from_db()
    assert fornecedor.status == Status.EM_ANALISE


# ─── Em análise é só leitura · cancelar · recusado volta ───


def test_em_analise_o_cadastro_e_so_leitura(db, cidades, viacep):
    fornecedor = cadastro_completo_fixo(criar_usuario())
    cadastro.enviar(fornecedor)
    escritas = [
        lambda: cadastro.salvar_empresa(fornecedor, dados_da_empresa(nome="Outro"), membro=None),
        lambda: cadastro.salvar_endereco_da_loja(
            fornecedor, cadastro.EnderecoDaLoja(cep="09040000", logradouro="Rua X", numero="1", complemento="", bairro_texto="")
        ),
        lambda: cadastro.adicionar_pessoa(fornecedor, "Nova", atende=True, dirige=False),
        lambda: cadastro.salvar_chave_pix(fornecedor, TipoDeChave.EMAIL, "outra@pix.test", confirmou=True, membro=None),
        lambda: cadastro.remover_pessoa(fornecedor, Profissional.objects.get(fornecedor=fornecedor)),
    ]
    for escrita in escritas:
        with pytest.raises(cadastro.CadastroSoLeitura):
            escrita()
    fornecedor.refresh_from_db()
    assert fornecedor.nome == "Pet Shop Amigo Fiel"
    assert fornecedor.endereco_logradouro == "Rua Bahia"
    assert fornecedor.empresa.chave_pix == CNPJ
    assert Profissional.objects.filter(fornecedor=fornecedor).count() == 1


def test_cancelar_envio_volta_a_rascunho_e_libera_a_edicao(db, cidades, viacep):
    fornecedor = cadastro_completo_fixo(criar_usuario())
    cadastro.enviar(fornecedor)
    cadastro.cancelar_envio(fornecedor)
    fornecedor.refresh_from_db()
    assert fornecedor.status == Status.RASCUNHO
    cadastro.salvar_empresa(fornecedor, dados_da_empresa(nome="Editado"), membro=None)
    fornecedor.refresh_from_db()
    assert fornecedor.nome == "Editado"


def test_recusado_corrige_e_volta_a_em_analise(db, cidades, viacep, equipe_da_plataforma):
    fornecedor = cadastro_completo_fixo(criar_usuario())
    cadastro.enviar(fornecedor)
    recusar(fornecedor, equipe_da_plataforma, "A chave Pix não é da conta da empresa.")
    fornecedor.refresh_from_db()
    assert fornecedor.status == Status.RECUSADO
    assert cadastro.motivo_da_recusa(fornecedor) == "A chave Pix não é da conta da empresa."
    cadastro.salvar_chave_pix(fornecedor, TipoDeChave.EMAIL, "financeiro@amigofiel.test", confirmou=True, membro=None)
    cadastro.enviar(fornecedor)
    fornecedor.refresh_from_db()
    assert fornecedor.status == Status.EM_ANALISE
    assert fornecedor.empresa.chave_pix == "financeiro@amigofiel.test"


def test_aprovado_nao_edita_pelo_cadastro(db, cidades, viacep, equipe_da_plataforma):
    """Depois de aprovado, o caminho é "Dados do pet shop" (T-076), com as
    mudanças pendentes (T-071)."""
    fornecedor = cadastro_completo_fixo(criar_usuario())
    cadastro.enviar(fornecedor)
    aprovar(fornecedor, equipe_da_plataforma)
    with pytest.raises(cadastro.CadastroSoLeitura):
        cadastro.salvar_chave_pix(fornecedor, TipoDeChave.EMAIL, "outra@pix.test", confirmou=True, membro=None)


# ─── E-mails de aprovação e de recusa (`notificacoes.md` §10.1) ───


def test_email_de_aprovacao_sai_ao_dono_com_o_que_falta(
    db, cidades, viacep, equipe_da_plataforma, django_capture_on_commit_callbacks
):
    dono = criar_usuario(email="rafael@amigofiel.test")
    fornecedor = cadastro_completo_fixo(dono)
    cadastro.enviar(fornecedor)
    mail.outbox.clear()
    with django_capture_on_commit_callbacks(execute=True):
        aprovar(fornecedor, equipe_da_plataforma, url_base="https://app.auzza.test/")
    assert len(mail.outbox) == 1
    email = mail.outbox[0]
    assert email.to == ["rafael@amigofiel.test"]
    assert email.subject == "Seu pet shop foi aprovado na Auzza"
    assert "Olá, Rafael." in email.body
    assert "O cadastro do Pet Shop Amigo Fiel foi aprovado." in email.body
    assert "Para aparecer na busca, falta montar o catálogo." in email.body
    assert "https://app.auzza.test/painel/agenda/" in email.body


def test_email_de_aprovacao_sem_falta_quando_ja_tem_catalogo(
    db, cidades, viacep, equipe_da_plataforma, django_capture_on_commit_callbacks
):
    fornecedor = cadastro_completo_fixo(criar_usuario(email="dono@amigofiel.test"))
    catalogo_minimo(fornecedor)
    cadastro.enviar(fornecedor)
    with django_capture_on_commit_callbacks(execute=True):
        aprovar(fornecedor, equipe_da_plataforma, url_base="https://app.auzza.test")
    assert "falta montar o catálogo" not in mail.outbox[-1].body


def test_email_de_recusa_leva_o_motivo_e_o_caminho_de_corrigir(
    db, cidades, viacep, equipe_da_plataforma, django_capture_on_commit_callbacks
):
    fornecedor = cadastro_completo_fixo(criar_usuario(email="rafael@amigofiel.test"))
    cadastro.enviar(fornecedor)
    mail.outbox.clear()
    with django_capture_on_commit_callbacks(execute=True):
        recusar(fornecedor, equipe_da_plataforma, "A chave Pix informada não é da conta da empresa.", url_base="https://app.auzza.test")
    assert len(mail.outbox) == 1
    email = mail.outbox[0]
    assert email.subject == "O cadastro do seu pet shop precisa de correção"
    assert "A chave Pix informada não é da conta da empresa." in email.body
    assert "https://app.auzza.test/para-pet-shops/cadastro/" in email.body
    html = email.alternatives[0][0]
    assert "A chave Pix informada não é da conta da empresa." in html


def test_sem_url_base_nenhum_email_sai(db, cidades, viacep, equipe_da_plataforma, django_capture_on_commit_callbacks):
    """O seed e o shell aprovam sem e-mail: só a tela sabe o endereço do site."""
    fornecedor = cadastro_completo_fixo(criar_usuario(email="dono@amigofiel.test"))
    cadastro.enviar(fornecedor)
    mail.outbox.clear()
    with django_capture_on_commit_callbacks(execute=True):
        aprovar(fornecedor, equipe_da_plataforma)
    assert mail.outbox == []


def test_email_vai_so_aos_donos_com_email(db, cidades, viacep, equipe_da_plataforma, django_capture_on_commit_callbacks):
    """O `OPERADOR` não tem e-mail (§17.11.19 item 27) e não é dono."""
    fornecedor = cadastro_completo_fixo(criar_usuario(email="dono@amigofiel.test"))
    operador = get_user_model().objects.create_user(username="amigofiel.balcao")
    Membro.objects.create(user=operador, empresa=fornecedor.empresa, papel=Membro.Papel.OPERADOR)
    cadastro.enviar(fornecedor)
    mail.outbox.clear()
    with django_capture_on_commit_callbacks(execute=True):
        aprovar(fornecedor, equipe_da_plataforma, url_base="https://app.auzza.test")
    assert [e.to for e in mail.outbox] == [["dono@amigofiel.test"]]


def test_aprovacao_que_volta_atras_nao_manda_email(db, cidades, viacep, equipe_da_plataforma, django_capture_on_commit_callbacks):
    """O e-mail sai depois do commit: aprovar dentro de uma transação que falha não avisa ninguém."""
    from django.db import transaction

    fornecedor = cadastro_completo_fixo(criar_usuario(email="dono@amigofiel.test"))
    cadastro.enviar(fornecedor)
    mail.outbox.clear()
    with django_capture_on_commit_callbacks(execute=True), pytest.raises(RuntimeError):
        with transaction.atomic():
            aprovar(fornecedor, equipe_da_plataforma, url_base="https://app.auzza.test")
            raise RuntimeError("desfaz")
    assert mail.outbox == []
    fornecedor.refresh_from_db()
    assert fornecedor.status == Status.EM_ANALISE


# ─── As telas ───


def test_entrada_para_pet_shops(client, db):
    resposta = client.get(reverse("para_pet_shops"))
    assert resposta.status_code == 200
    texto = resposta.content.decode()
    assert "Seu pet shop na Auzza" in texto
    assert "Sem custo por enquanto" in texto
    assert reverse("cadastro_fornecedor") in texto


def test_visitante_cria_a_conta_e_segue_para_a_empresa(client, db):
    resposta = client.post(
        reverse("cadastro_conta"),
        {"nome": "Rafael Souza", "celular": "(11) 98765-4321", "email": "rafael@amigofiel.test", "senha": SENHA},
    )
    assert resposta.status_code == 302
    assert resposta["Location"] == reverse("cadastro_empresa")
    usuario = get_user_model().objects.get(email="rafael@amigofiel.test")
    assert PerfilCliente.objects.filter(user=usuario).exists()


def test_a_mesma_conta_e_tutor_e_dono(client, db):
    """A11 — quem já é tutor entra com a mesma conta; o pet shop fica nela, e o
    perfil de tutor continua lá."""
    tutor = criar_usuario(email="tutora@petshop.test", nome="Ana Souza")
    client.force_login(tutor)
    resposta = client.get(reverse("cadastro_conta"))
    assert "Você entrou como" in resposta.content.decode()
    assert "Ana Souza" in resposta.content.decode()
    resposta = client.post(reverse("cadastro_empresa"), {**dados_da_empresa().__dict__, "cnpj": CNPJ_FORMATADO})
    assert resposta.status_code == 302
    assert resposta["Location"] == reverse("cadastro_onde_atende")
    membro = Membro.objects.get(user=tutor)
    assert membro.papel == Membro.Papel.DONO
    assert PerfilCliente.objects.filter(user=tutor).exists()
    # E o tutor continua tutor: a busca e "Meus agendamentos" seguem abertos para ele.
    assert client.get(reverse("meus_agendamentos")).status_code == 200


def test_tela_da_empresa_mostra_o_cnpj_ja_cadastrado_no_campo(client, db):
    Empresa.objects.create(razao_social="Outra Ltda", cnpj=CNPJ)
    client.force_login(criar_usuario())
    resposta = client.post(reverse("cadastro_empresa"), {**dados_da_empresa().__dict__})
    assert resposta.status_code == 200
    texto = resposta.content.decode()
    assert "Este CNPJ já está cadastrado na Auzza." in texto
    assert "Falta: um CNPJ que ainda não esteja cadastrado." in texto


def test_salvar_e_sair_leva_a_continuar_cadastro(client, db):
    client.force_login(criar_usuario())
    resposta = client.post(reverse("cadastro_empresa"), {**dados_da_empresa().__dict__, "sair": "1"})
    assert resposta["Location"] == reverse("cadastro_fornecedor")
    resposta = client.get(reverse("cadastro_fornecedor"))
    texto = resposta.content.decode()
    assert "Seu cadastro está pela metade" in texto
    assert "Continuar do passo 3 · Onde atende" in texto


def test_tela_da_loja_consulta_o_cep_e_grava(client, db, cidades, viacep):
    usuario = criar_usuario()
    cadastro.iniciar_cadastro(usuario, dados_da_empresa())
    client.force_login(usuario)
    resposta = client.post(reverse("cadastro_onde_atende"), {"cep": "09040-000", "passo": "cep"})
    assert resposta.status_code == 200
    assert "Rua Bahia · Jardim · Santo André (SP)" in resposta.content.decode()
    resposta = client.post(
        reverse("cadastro_onde_atende"),
        {"cep": "09040-000", "cep_consultado": "09040-000", "passo": "salvar", "numero": "50", "complemento": "Loja 2"},
    )
    assert resposta["Location"] == reverse("cadastro_equipe")
    fornecedor = cadastro.cadastro_do_usuario(usuario)
    assert (fornecedor.endereco_logradouro, fornecedor.endereco_numero, fornecedor.endereco_complemento) == (
        "Rua Bahia",
        "50",
        "Loja 2",
    )


def test_tela_da_loja_recusa_cep_fora_das_cidades(client, db, cidades, viacep):
    usuario = criar_usuario()
    cadastro.iniciar_cadastro(usuario, dados_da_empresa())
    client.force_login(usuario)
    resposta = client.post(reverse("cadastro_onde_atende"), {"cep": "01310-100", "passo": "cep"})
    assert "Ainda não atendemos aqui." in resposta.content.decode()


def test_tela_do_movel_diz_o_que_falta_por_cidade(client, db, cidades):
    usuario = criar_usuario()
    cadastro.iniciar_cadastro(usuario, dados_da_empresa(tipo=Fornecedor.Tipo.MOVEL))
    client.force_login(usuario)
    sa = cidades["santo_andre"]
    resposta = client.post(reverse("cadastro_onde_atende"), {"movel_cidade": [str(sa.pk)]})
    assert resposta.status_code == 200
    assert "Falta dizer se a van atende Santo André inteira ou só alguns bairros." in resposta.content.decode()
    resposta = client.post(
        reverse("cadastro_onde_atende"), {"movel_cidade": [str(sa.pk)], f"movel_{sa.pk}_modo": CIDADE_INTEIRA}
    )
    assert resposta["Location"] == reverse("cadastro_equipe")


def test_tela_da_equipe_trava_o_continuar_e_diz_o_que_falta(client, db):
    usuario = criar_usuario()
    cadastro.iniciar_cadastro(usuario, dados_da_empresa(tipo=Fornecedor.Tipo.MOVEL))
    client.force_login(usuario)
    texto = client.get(reverse("cadastro_equipe")).content.decode()
    assert "Nenhuma van cadastrada." in texto
    assert "Falta: uma van, uma pessoa que atende, uma pessoa que dirige a van." in texto
    assert "Dirige a van" in texto
    client.post(reverse("cadastro_equipe"), {"acao": "van", "apelido": "Van 1"})
    client.post(reverse("cadastro_equipe"), {"acao": "pessoa", "nome": "Paula", "atende": "on"})
    texto = client.post(reverse("cadastro_equipe"), {"acao": "continuar"}).content.decode()
    assert "Falta: uma pessoa que dirige a van." in texto
    client.post(reverse("cadastro_equipe"), {"acao": "pessoa", "nome": "Bruno", "atende": "on", "dirige": "on"})
    bruno = Profissional.objects.get(nome="Bruno")
    assert (bruno.atende, bruno.dirige) == (True, True)
    texto = client.get(reverse("cadastro_equipe")).content.decode()
    assert "Atende e dirige a van" in texto
    resposta = client.post(reverse("cadastro_equipe"), {"acao": "continuar"})
    assert resposta["Location"] == reverse("cadastro_catalogo")


def test_pessoa_e_van_de_outro_cadastro_sao_404(client, db, duas_empresas):
    """§16.1 — pelo `uuid`, só o que é do próprio cadastro."""
    usuario = criar_usuario()
    cadastro.iniciar_cadastro(usuario, dados_da_empresa())
    client.force_login(usuario)
    assert client.get(reverse("cadastro_editar_pessoa", args=[duas_empresas.profissional_b.uuid])).status_code == 404
    assert client.post(
        reverse("cadastro_editar_pessoa", args=[duas_empresas.profissional_b.uuid]), {"acao": "remover"}
    ).status_code == 404
    assert client.get(reverse("cadastro_editar_van", args=[duas_empresas.van_b.uuid])).status_code == 404
    assert Profissional.objects.filter(pk=duas_empresas.profissional_b.pk).exists()
    assert Van.objects.filter(pk=duas_empresas.van_b.pk).exists()


def test_tela_da_chave_recusa_cpf_no_campo(client, db):
    usuario = criar_usuario()
    cadastro.iniciar_cadastro(usuario, dados_da_empresa())
    client.force_login(usuario)
    resposta = client.post(reverse("cadastro_chave_pix"), {"tipo": "CNPJ", "chave": CPF_FORMATADO, "confirmo": "sim"})
    texto = resposta.content.decode()
    assert MENSAGEM_CHAVE_DE_CPF in texto
    assert "Falta: uma chave da conta da empresa." in texto


def test_revisar_trava_o_envio_e_diz_o_que_falta(client, db):
    usuario = criar_usuario()
    cadastro.iniciar_cadastro(usuario, dados_da_empresa())
    client.force_login(usuario)
    texto = client.get(reverse("cadastro_revisar")).content.decode()
    assert "Falta: Onde atende, Equipe e vans, Chave Pix." in texto
    assert "disabled" in texto
    client.post(reverse("cadastro_revisar"))
    assert cadastro.cadastro_do_usuario(usuario).status == Status.RASCUNHO


def test_revisar_resume_quem_atende_e_dirige(client, db, cidades, viacep):
    """G134: o resumo separa quem só atende, quem faz as duas coisas e quem só dirige."""
    usuario = criar_usuario()
    fornecedor = cadastro_completo_fixo(usuario)
    cadastro.adicionar_pessoa(fornecedor, "Paulo", atende=True, dirige=True)
    cadastro.adicionar_pessoa(fornecedor, "Valdir", atende=False, dirige=True)
    client.force_login(usuario)
    texto = client.get(reverse("cadastro_revisar")).content.decode()
    assert "Amanda (atende) · Paulo (atende e dirige o taxi dog) · Valdir (dirige o taxi dog)" in texto


def test_tela_de_editar_pessoa_marca_as_duas_funcoes(client, db, cidades, viacep):
    usuario = criar_usuario()
    fornecedor = cadastro_completo_fixo(usuario)
    amanda = Profissional.objects.get(fornecedor=fornecedor)
    client.force_login(usuario)
    url = reverse("cadastro_editar_pessoa", args=[amanda.uuid])
    assert "Dirige o taxi dog" in client.get(url).content.decode()
    resposta = client.post(url, {"acao": "salvar", "nome": "Amanda", "atende": "on", "dirige": "on"})
    assert resposta["Location"] == reverse("cadastro_equipe")
    amanda.refresh_from_db()
    assert (amanda.atende, amanda.dirige) == (True, True)
    texto = client.post(url, {"acao": "salvar", "nome": "Amanda"}).content.decode()
    assert cadastro.MENSAGEM_FUNCAO in texto
    amanda.refresh_from_db()
    assert (amanda.atende, amanda.dirige) == (True, True)


def test_tela_envia_e_em_analise_e_so_leitura(client, db, cidades, viacep):
    usuario = criar_usuario()
    fornecedor = cadastro_completo_fixo(usuario)
    client.force_login(usuario)
    resposta = client.post(reverse("cadastro_revisar"))
    assert resposta["Location"] == reverse("cadastro_fornecedor")
    texto = client.get(reverse("cadastro_fornecedor")).content.decode()
    assert "Cadastro em análise" in texto
    assert "Cancelar envio e editar" in texto
    # Toda etapa devolve à tela do status, e nada muda.
    for nome in ("cadastro_empresa", "cadastro_onde_atende", "cadastro_equipe", "cadastro_chave_pix", "cadastro_revisar"):
        resposta = client.post(reverse(nome), {"nome": "Outro", "acao": "pessoa", "atende": "on"})
        assert resposta["Location"] == reverse("cadastro_fornecedor"), nome
    fornecedor.refresh_from_db()
    assert fornecedor.nome == "Pet Shop Amigo Fiel"
    assert Profissional.objects.filter(fornecedor=fornecedor).count() == 1
    # Cancelar o envio pede confirmação e volta a rascunho.
    assert "Cancelar o envio?" in client.get(reverse("cadastro_cancelar_envio")).content.decode()
    client.post(reverse("cadastro_cancelar_envio"))
    fornecedor.refresh_from_db()
    assert fornecedor.status == Status.RASCUNHO


def test_tela_do_recusado_mostra_o_motivo(client, db, cidades, viacep, equipe_da_plataforma):
    usuario = criar_usuario()
    fornecedor = cadastro_completo_fixo(usuario)
    cadastro.enviar(fornecedor)
    recusar(fornecedor, equipe_da_plataforma, "Use uma chave do CNPJ da empresa.")
    client.force_login(usuario)
    texto = client.get(reverse("cadastro_fornecedor")).content.decode()
    assert "Cadastro recusado" in texto
    assert "Use uma chave do CNPJ da empresa." in texto
    texto = client.get(reverse("cadastro_revisar")).content.decode()
    assert "Motivo da recusa" in texto
    client.post(reverse("cadastro_revisar"))
    fornecedor.refresh_from_db()
    assert fornecedor.status == Status.EM_ANALISE


def test_aprovado_vai_para_o_painel(client, db, cidades, viacep, equipe_da_plataforma):
    usuario = criar_usuario()
    fornecedor = cadastro_completo_fixo(usuario)
    cadastro.enviar(fornecedor)
    aprovar(fornecedor, equipe_da_plataforma)
    client.force_login(usuario)
    assert client.get(reverse("cadastro_fornecedor"))["Location"] == reverse("agenda_do_dia")
    assert client.get(reverse("cadastro_empresa"))["Location"] == reverse("cadastro_fornecedor")


def test_operador_nao_abre_cadastro(client, duas_empresas):
    """O login da equipe do pet shop não tem celular nem e-mail, e a empresa dele já existe."""
    client.force_login(duas_empresas.membro_operador_a_fixo.user)
    assert client.get(reverse("cadastro_fornecedor")).status_code == 403
    assert client.post(reverse("cadastro_empresa"), {**dados_da_empresa().__dict__}).status_code == 403
    with pytest.raises(cadastro.CadastroSoLeitura):
        cadastro.iniciar_cadastro(duas_empresas.membro_operador_a_fixo.user, dados_da_empresa())


def test_visitante_cai_na_conta(client, db):
    for nome in ("cadastro_fornecedor", "cadastro_empresa", "cadastro_equipe", "cadastro_revisar"):
        assert client.get(reverse(nome))["Location"] == reverse("cadastro_conta"), nome


# ─── Revisão (financeiro e segurança): a empresa é dividida entre as unidades ───


def test_unidade_em_rascunho_nao_reescreve_a_chave_da_empresa_ja_aprovada(
    client, db, cidades, viacep, equipe_da_plataforma
):
    """§17.11.19 itens 15, 15a e 16 — a chave, o CNPJ e a razão social da empresa
    valem para a unidade aprovada: a outra unidade, ainda em rascunho (nasceu no
    Admin), não os reescreve pelo cadastro. Mudar é mudança pendente (T-071)."""
    usuario = criar_usuario()
    rascunho = cadastro.iniciar_cadastro(usuario, dados_da_empresa())
    aprovada = Fornecedor.objects.create(
        empresa=rascunho.empresa, nome="Unidade 2", tipo=Fornecedor.Tipo.FIXO,
        endereco_cep="09040000", endereco_logradouro="Rua Y", endereco_numero="2", status=Status.APROVADO,
    )
    Empresa.objects.filter(pk=rascunho.empresa_id).update(chave_pix=CNPJ)
    assert cadastro.cadastro_do_usuario(usuario) == rascunho
    assert not cadastro.editavel(rascunho)
    for escrita in (
        lambda: cadastro.salvar_chave_pix(rascunho, TipoDeChave.EMAIL, "golpe@x.test", confirmou=True, membro=None),
        lambda: cadastro.salvar_empresa(rascunho, dados_da_empresa(cnpj=OUTRO_CNPJ, razao_social="Outra"), membro=None),
    ):
        with pytest.raises(cadastro.CadastroSoLeitura):
            escrita()
    aprovada.empresa.refresh_from_db()
    assert (aprovada.empresa.chave_pix, aprovada.empresa.cnpj) == (CNPJ, CNPJ)
    client.force_login(usuario)
    resposta = client.post(reverse("cadastro_chave_pix"), {"tipo": "EMAIL", "chave": "golpe@x.test", "confirmo": "sim"})
    assert resposta["Location"] == reverse("cadastro_fornecedor")
    aprovada.empresa.refresh_from_db()
    assert aprovada.empresa.chave_pix == CNPJ


def test_pausado_tambem_nao_edita_pelo_cadastro(db, cidades, viacep, equipe_da_plataforma):
    from fornecedores.services import pausar

    fornecedor = cadastro_completo_fixo(criar_usuario())
    cadastro.enviar(fornecedor)
    aprovar(fornecedor, equipe_da_plataforma)
    pausar(fornecedor, equipe_da_plataforma)
    with pytest.raises(cadastro.CadastroSoLeitura):
        cadastro.salvar_chave_pix(fornecedor, TipoDeChave.EMAIL, "outra@pix.test", confirmou=True, membro=None)


def test_dono_preso_a_uma_unidade_so_alcanca_ela(db):
    """§16.1 — o cadastro passa por `Fornecedor.objects.para(membro)`."""
    usuario = criar_usuario()
    primeira = cadastro.iniciar_cadastro(usuario, dados_da_empresa())
    segunda = Fornecedor.objects.create(
        empresa=primeira.empresa, nome="Unidade 2", tipo=Fornecedor.Tipo.FIXO,
        endereco_cep="", endereco_logradouro="", endereco_numero="",
    )
    Membro.objects.filter(user=usuario).update(fornecedor=segunda)
    assert cadastro.cadastro_do_usuario(usuario) == segunda


# ─── G159 (a): CNPJ, razão social e chave Pix são da empresa inteira ───


def _preso_a_unidade(client):
    """O dono de uma unidade só, numa empresa sem unidade aprovada (criado pelo Admin)."""
    usuario = criar_usuario()
    fornecedor = cadastro_completo_fixo(usuario)
    Membro.objects.filter(user=usuario).update(fornecedor=fornecedor)
    client.force_login(usuario)
    return fornecedor


@pytest.mark.parametrize("campo, valor", [("cnpj", OUTRO_CNPJ), ("razao_social", "Outra Razão Ltda")])
def test_dono_de_uma_unidade_nao_muda_cnpj_nem_razao_social_pelo_cadastro(client, db, cidades, viacep, campo, valor):
    fornecedor = _preso_a_unidade(client)
    dados = dataclasses.asdict(dados_da_empresa(nome="Nome Novo"))
    resposta = client.post(reverse("cadastro_empresa"), {**dados, campo: valor})
    assert resposta.status_code == 200 and cadastro.MENSAGEM_DA_EMPRESA_INTEIRA in resposta.content.decode()
    fornecedor.refresh_from_db()
    fornecedor.empresa.refresh_from_db()
    assert (fornecedor.empresa.cnpj, fornecedor.empresa.razao_social) == (CNPJ, dados["razao_social"])
    assert fornecedor.nome == "Pet Shop Amigo Fiel"  # nada pela metade

    # O que é da unidade dele continua dele.
    assert client.post(reverse("cadastro_empresa"), dados).status_code == 302
    fornecedor.refresh_from_db()
    assert fornecedor.nome == "Nome Novo"


def test_dono_de_uma_unidade_nao_muda_a_chave_pix_pelo_cadastro(client, db, cidades, viacep):
    fornecedor = _preso_a_unidade(client)
    chave = fornecedor.empresa.chave_pix
    url = reverse("cadastro_chave_pix")
    resposta = client.post(url, {"tipo": TipoDeChave.EMAIL.value, "chave": "golpe@x.test", "confirmo": "sim"})
    html = resposta.content.decode()
    assert resposta.status_code == 200 and cadastro.MENSAGEM_DA_EMPRESA_INTEIRA in html and "data-falta" not in html
    fornecedor.empresa.refresh_from_db()
    assert fornecedor.empresa.chave_pix == chave
    # A mesma chave segue adiante; e o dono da empresa inteira troca (controle).
    mesma = {"tipo": TipoDeChave.CNPJ.value, "chave": CNPJ_FORMATADO, "confirmo": "sim"}
    assert client.post(url, mesma).status_code == 302
    Membro.objects.filter(empresa=fornecedor.empresa).update(fornecedor=None)
    nova = {"tipo": TipoDeChave.EMAIL.value, "chave": "nova@x.test", "confirmo": "sim"}
    assert client.post(url, nova).status_code == 302
    fornecedor.empresa.refresh_from_db()
    assert fornecedor.empresa.chave_pix == "nova@x.test"
