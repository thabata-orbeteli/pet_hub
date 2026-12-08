"""Bairro pelo texto do ViaCEP (§3.8.1, revisão de 24/11/2026 — T-009).

Em SBC, Santo André e São Caetano o CEP é por logradouro, e os bairros se
intercalam: não há faixa de CEP por bairro. A CIDADE continua pela
`RegiaoFaixaCep`; o BAIRRO vem do texto que o ViaCEP devolve, comparado com os
nomes curados. Bairro vazio ou desconhecido fica na cidade e é contado em
`BairroNaoReconhecido`, sem o CEP.

O ViaCEP nunca é chamado de verdade: a fixture autouse do `conftest` troca
`regioes.cep.consultar_cep` por um falso que devolve `None`, e cada teste
daqui põe a resposta que precisa.
"""

import datetime
import logging
from types import SimpleNamespace

import pytest
from django.contrib import admin
from django.contrib.auth import get_user_model

from contas.models import PerfilCliente
from contas.services import criar_endereco
from fornecedores.admin import EmpresaAdmin, FornecedorAdmin
from fornecedores.models import Empresa, Fornecedor
from fornecedores.services import derivar_regiao_do_endereco
from regioes import cep
from regioes.bairros import normalizar_nome, resolver_regiao_do_endereco
from regioes.models import BairroNaoReconhecido, Regiao, RegiaoApelido, RegiaoFaixaCep
from regioes.viacep import DadosCep, ViaCepIndisponivel

CEP_SCS = "09520100"  # Fundação, São Caetano do Sul
CEP_SBC = "09750000"  # Centro, São Bernardo do Campo
CIDADES = ("Santo André", "São Bernardo do Campo", "São Caetano do Sul")


def cidade(nome):
    return Regiao.objects.get(nome=nome, uf="SP", tipo=Regiao.Tipo.CIDADE)


def bairro(nome_cidade, nome):
    return Regiao.objects.get(nome=nome, tipo=Regiao.Tipo.BAIRRO, pai=cidade(nome_cidade))


@pytest.fixture
def viacep(monkeypatch):
    """`viacep(bairro=..., cidade=...)` põe a resposta do ViaCEP falso e devolve a
    lista de CEPs consultados — para provar quando ele NÃO é chamado."""
    consultados = []

    def configurar(bairro="", cidade="São Caetano do Sul", erro=None, inexistente=False):
        def falso(cep):
            consultados.append(cep)
            if erro is not None:
                raise erro
            if inexistente:
                return None
            return DadosCep(cep=cep, logradouro="Rua X", bairro=bairro, cidade=cidade, uf="SP")

        monkeypatch.setattr(cep, "consultar_cep", falso)
        return consultados

    return configurar


# ─── Resolução ───


@pytest.mark.django_db
def test_bairro_conhecido_resolve_para_o_bairro_filho_da_cidade(viacep):
    viacep(bairro="Fundação")

    regiao = resolver_regiao_do_endereco(CEP_SCS)

    assert regiao == bairro("São Caetano do Sul", "Fundação")
    assert regiao.pai == cidade("São Caetano do Sul")


@pytest.mark.django_db
@pytest.mark.parametrize("texto", ["fundacao", "  FUNDAÇÃO ", "Fundação\t", "fundação."])
def test_caixa_acento_espaco_e_pontuacao_nao_impedem_o_casamento(viacep, texto):
    viacep(bairro=texto)

    assert resolver_regiao_do_endereco(CEP_SCS) == bairro("São Caetano do Sul", "Fundação")


@pytest.mark.django_db
def test_apelido_do_bairro_casa(viacep):
    osvaldo = bairro("São Caetano do Sul", "Osvaldo Cruz")
    RegiaoApelido.objects.create(regiao=osvaldo, nome="Oswaldo Cruz")
    viacep(bairro="Oswaldo Cruz")

    assert resolver_regiao_do_endereco(CEP_SCS) == osvaldo


@pytest.mark.django_db
def test_bairro_desconhecido_fica_na_cidade_e_e_contado(viacep):
    viacep(bairro="Bairro Que Não Existe")

    assert resolver_regiao_do_endereco(CEP_SCS) == cidade("São Caetano do Sul")
    assert resolver_regiao_do_endereco(CEP_SCS) == cidade("São Caetano do Sul")

    registro = BairroNaoReconhecido.objects.get()
    assert registro.cidade == cidade("São Caetano do Sul")
    assert registro.nome == "Bairro Que Não Existe"
    assert registro.contagem == 2


@pytest.mark.django_db
def test_bairro_vazio_fica_na_cidade_e_nao_e_contado(viacep):
    """§3.8.1 (T-062) — só o nome que o ViaCEP devolveu e não casou vai para a
    curadoria: bairro vazio não tem o que curar."""
    viacep(bairro="")

    assert resolver_regiao_do_endereco(CEP_SCS) == cidade("São Caetano do Sul")

    assert not BairroNaoReconhecido.objects.exists()


@pytest.mark.django_db
def test_o_registro_nao_guarda_o_cep(viacep):
    """§16.3 — o registro é contagem por nome; o CEP não vai a lugar nenhum."""
    viacep(bairro="Bairro Que Não Existe")

    resolver_regiao_do_endereco(CEP_SCS)

    campos = {f.name for f in BairroNaoReconhecido._meta.get_fields()}
    assert not any("cep" in nome for nome in campos)
    valores = BairroNaoReconhecido.objects.values_list().get()
    assert not any(CEP_SCS in str(valor) for valor in valores)


@pytest.mark.django_db
def test_bairro_com_nome_de_outra_cidade_nao_casa(viacep):
    """O casamento é só entre os filhos da cidade da faixa: "Vila Assunção" é de
    Santo André, e um CEP de SBC com esse texto fica em SBC."""
    assert bairro("Santo André", "Vila Assunção")
    viacep(bairro="Vila Assunção", cidade="São Bernardo do Campo")

    assert resolver_regiao_do_endereco(CEP_SBC) == cidade("São Bernardo do Campo")
    assert BairroNaoReconhecido.objects.get().cidade == cidade("São Bernardo do Campo")


@pytest.mark.django_db
def test_bairro_desativado_nao_casa(viacep):
    fundacao = bairro("São Caetano do Sul", "Fundação")
    fundacao.ativa = False
    fundacao.save()
    viacep(bairro="Fundação")

    assert resolver_regiao_do_endereco(CEP_SCS) == cidade("São Caetano do Sul")


@pytest.mark.django_db
def test_viacep_fora_do_ar_fica_na_cidade_loga_sem_o_cep_e_nao_conta(viacep, caplog):
    """§4.23 — a falha vira evento no Sentry, não silêncio; e o CEP não vai no log."""
    viacep(erro=ViaCepIndisponivel("O ViaCEP não respondeu."))

    with caplog.at_level(logging.ERROR, logger="regioes.cep"):
        regiao = resolver_regiao_do_endereco(CEP_SCS)

    assert regiao == cidade("São Caetano do Sul")
    assert [r.levelno for r in caplog.records] == [logging.ERROR]
    assert CEP_SCS not in caplog.text and "09520-100" not in caplog.text
    assert not BairroNaoReconhecido.objects.exists()


@pytest.mark.django_db
def test_cep_que_o_viacep_nao_conhece_fica_na_cidade_sem_contar(viacep):
    viacep(inexistente=True)

    assert resolver_regiao_do_endereco(CEP_SCS) == cidade("São Caetano do Sul")
    assert not BairroNaoReconhecido.objects.exists()


@pytest.mark.django_db
def test_localidade_do_viacep_diferente_da_cidade_da_faixa_fica_na_cidade(viacep, caplog):
    """Faixa de cidade errada é falha NOSSA: vira evento (ERROR, que é o que o
    Sentry recebe — §4.23), e não casa bairro de lugar nenhum — nem conta como
    bairro desconhecido."""
    viacep(bairro="Fundação", cidade="Diadema")

    with caplog.at_level(logging.WARNING, logger="regioes.cep"):
        regiao = resolver_regiao_do_endereco(CEP_SCS)

    assert regiao == cidade("São Caetano do Sul")
    assert [r.levelno for r in caplog.records] == [logging.ERROR]
    assert CEP_SCS not in caplog.text and "09520-100" not in caplog.text
    assert not BairroNaoReconhecido.objects.exists()


@pytest.mark.django_db
def test_cep_fora_do_piloto_nao_sai_para_o_viacep(viacep):
    """CEP que não atendemos nem sai para o terceiro (§16, igual à busca por CEP)."""
    consultados = viacep(bairro="Bela Vista", cidade="São Paulo")

    assert resolver_regiao_do_endereco("01310100") is None
    assert consultados == []


@pytest.mark.django_db
@pytest.mark.parametrize("cep", ["0952010", "095201000", ""])
def test_cep_invalido_nao_sai_para_o_viacep(viacep, cep):
    consultados = viacep(bairro="Fundação")

    resolver_regiao_do_endereco(cep)

    assert consultados == []


@pytest.mark.django_db
def test_faixa_que_ja_aponta_para_bairro_e_respeitada_sem_viacep(viacep):
    """Uma faixa curada de bairro (cidade com CEP único, ou curadoria manual) já
    decide — o ViaCEP não é chamado."""
    fundacao = bairro("São Caetano do Sul", "Fundação")
    RegiaoFaixaCep.objects.create(regiao=fundacao, cep_inicio=99_000_000, cep_fim=99_000_999)
    consultados = viacep(bairro="Centro")

    assert resolver_regiao_do_endereco("99000500") == fundacao
    assert consultados == []


def test_normalizar_nome():
    assert normalizar_nome("  Jardim São  Caetano ") == "jardim sao caetano"
    assert normalizar_nome("Acampamento Anchieta(Bloco A)") == "acampamento anchieta bloco a"
    assert normalizar_nome("") == ""


# ─── As portas: endereço do tutor, endereço do fornecedor e o Admin ───


@pytest.fixture
def tutor(db):
    user = get_user_model().objects.create_user(username="tutor-bairro")
    return PerfilCliente.objects.create(user=user, telefone="11999990001")


@pytest.mark.django_db
def test_criar_endereco_grava_o_bairro(viacep, tutor):
    viacep(bairro="Fundação")

    endereco = criar_endereco(tutor, cep="09520-100", logradouro="Av. Conde Francisco Matarazzo", numero="10")

    assert endereco.regiao == bairro("São Caetano do Sul", "Fundação")


@pytest.mark.django_db
def test_criar_endereco_com_bairro_desconhecido_grava_a_cidade(viacep, tutor):
    """Controle da porta: o que não casa continua na cidade, como antes."""
    viacep(bairro="Bairro Que Não Existe")

    endereco = criar_endereco(tutor, cep="09520-100", logradouro="Rua X", numero="10")

    assert endereco.regiao == cidade("São Caetano do Sul")


@pytest.mark.django_db
def test_derivar_regiao_do_endereco_do_fornecedor_grava_o_bairro(viacep, duas_empresas):
    viacep(bairro="Centro", cidade="São Bernardo do Campo")
    fornecedor = duas_empresas.fornecedor_a_fixo
    fornecedor.endereco_cep = "09750-000"

    regiao = derivar_regiao_do_endereco(fornecedor)

    assert regiao == fornecedor.endereco_regiao == bairro("São Bernardo do Campo", "Centro")


@pytest.mark.django_db
def test_save_do_admin_do_fornecedor_grava_o_bairro(viacep, duas_empresas):
    viacep(bairro="Centro", cidade="São Bernardo do Campo")
    fornecedor = duas_empresas.fornecedor_a_fixo
    fornecedor.endereco_cep = "09750-000"

    FornecedorAdmin(Fornecedor, admin.site).save_model(
        None, fornecedor, SimpleNamespace(mexeu_na_duracao=False), change=True
    )

    fornecedor.refresh_from_db()
    assert fornecedor.endereco_regiao == bairro("São Bernardo do Campo", "Centro")


@pytest.mark.django_db
def test_save_do_inline_de_fornecedor_no_admin_da_empresa_grava_o_bairro(viacep, duas_empresas):
    viacep(bairro="Centro", cidade="São Bernardo do Campo")
    fornecedor = duas_empresas.fornecedor_a_fixo
    fornecedor.endereco_cep = "09750-000"
    formset = SimpleNamespace(forms=[], save=lambda commit: [fornecedor], save_m2m=lambda: None)

    EmpresaAdmin(Empresa, admin.site).save_formset(None, None, formset, change=True)

    fornecedor.refresh_from_db()
    assert fornecedor.endereco_regiao == bairro("São Bernardo do Campo", "Centro")


# ─── O dado semeado (regioes 0004) ───


@pytest.mark.django_db
@pytest.mark.parametrize("nome_cidade", CIDADES)
def test_cada_cidade_tem_bairros_curados_sem_faixa_de_cep(nome_cidade):
    filhos = Regiao.objects.filter(pai=cidade(nome_cidade))

    assert filhos.count() >= 15
    assert set(filhos.values_list("tipo", flat=True)) == {Regiao.Tipo.BAIRRO}
    assert not RegiaoFaixaCep.objects.filter(regiao__in=filhos).exists()
    assert not filhos.filter(nome__startswith="Área Rural").exists()


@pytest.mark.django_db
@pytest.mark.parametrize("nome_cidade", CIDADES)
def test_nenhum_par_de_nomes_normalizados_colide_dentro_da_cidade(nome_cidade):
    """Dois bairros com o mesmo nome normalizado tornariam o casamento ambíguo."""
    nomes = [normalizar_nome(n) for n in Regiao.objects.filter(pai=cidade(nome_cidade)).values_list("nome", flat=True)]
    nomes += [
        normalizar_nome(n)
        for n in RegiaoApelido.objects.filter(regiao__pai=cidade(nome_cidade)).values_list("nome", flat=True)
    ]

    assert len(nomes) == len(set(nomes))


@pytest.mark.django_db
@pytest.mark.parametrize(
    "nome_cidade, nome_bairro",
    [
        ("São Caetano do Sul", "Fundação"),
        ("São Caetano do Sul", "Santa Paula"),
        ("Santo André", "Vila Assunção"),
        ("Santo André", "Casa Branca"),
        ("São Bernardo do Campo", "Rudge Ramos"),
        ("São Bernardo do Campo", "Centro"),
    ],
)
def test_bairros_conhecidos_estao_semeados(nome_cidade, nome_bairro):
    assert bairro(nome_cidade, nome_bairro).ativa


@pytest.mark.django_db
def test_a_cidade_continua_resolvendo_pela_faixa(viacep):
    """Controle: a semeadura dos bairros não mexe na faixa da cidade."""
    viacep(inexistente=True)

    assert resolver_regiao_do_endereco("09010000") == cidade("Santo André")
    assert resolver_regiao_do_endereco("09700000") == cidade("São Bernardo do Campo")
    assert resolver_regiao_do_endereco("09550000") == cidade("São Caetano do Sul")


# ─── Revisão (24/11): o digitado não decide, texto de terceiro, idempotência ───


@pytest.mark.django_db
def test_bairro_texto_digitado_nunca_decide_a_regiao(viacep, tutor):
    """§3.8.1 — se o texto digitado decidisse, editar o texto bastaria para cair
    num bairro que o taxi dog cobre. Só o ViaCEP decide."""
    viacep(inexistente=True)
    sem_viacep = criar_endereco(tutor, cep="09520-100", logradouro="Rua X", numero="1", bairro_texto="Fundação")
    viacep(bairro="Bairro Que Não Existe")
    desconhecido = criar_endereco(tutor, cep="09520-100", logradouro="Rua X", numero="2", bairro_texto="Fundação")
    viacep(bairro="Santa Paula")
    divergente = criar_endereco(tutor, cep="09520-100", logradouro="Rua X", numero="3", bairro_texto="Fundação")

    assert sem_viacep.regiao == cidade("São Caetano do Sul")
    assert desconhecido.regiao == cidade("São Caetano do Sul")
    assert divergente.regiao == bairro("São Caetano do Sul", "Santa Paula")


@pytest.mark.django_db
def test_nome_longo_do_viacep_e_cortado_e_o_endereco_e_gravado(viacep, tutor):
    viacep(bairro="X" * 150)

    endereco = criar_endereco(tutor, cep="09520-100", logradouro="Rua X", numero="1")

    assert endereco.regiao == cidade("São Caetano do Sul")
    assert BairroNaoReconhecido.objects.get().nome == "X" * 100


@pytest.mark.django_db
def test_espacos_em_volta_caem_na_mesma_linha_e_so_espacos_nao_conta(viacep):
    viacep(bairro="Vila Nova")
    resolver_regiao_do_endereco(CEP_SCS)
    viacep(bairro="  Vila Nova ")
    resolver_regiao_do_endereco(CEP_SCS)
    viacep(bairro="   ")
    resolver_regiao_do_endereco(CEP_SCS)

    assert dict(BairroNaoReconhecido.objects.values_list("nome", "contagem")) == {"Vila Nova": 2}


@pytest.mark.django_db
def test_caractere_de_controle_do_viacep_nao_derruba_a_gravacao(viacep, tutor):
    """Terceiro: NUL o Postgres recusa (e levaria o endereço junto); U+202E
    inverteria o nome na fila de curadoria."""
    viacep(bairro="Vila\x00 Nova‮")

    endereco = criar_endereco(tutor, cep="09520-100", logradouro="Rua X", numero="1")

    assert endereco.regiao == cidade("São Caetano do Sul")
    assert BairroNaoReconhecido.objects.get().nome == "Vila Nova"


@pytest.mark.django_db
def test_a_contagem_atualiza_o_atualizado_em(viacep, relogio):
    viacep(bairro="Vila Nova")
    resolver_regiao_do_endereco(CEP_SCS)
    primeiro = BairroNaoReconhecido.objects.get().atualizado_em

    relogio.momento = relogio.momento + datetime.timedelta(days=3)
    resolver_regiao_do_endereco(CEP_SCS)

    assert BairroNaoReconhecido.objects.get().atualizado_em == primeiro + datetime.timedelta(days=3)


@pytest.mark.django_db
def test_localidade_do_viacep_em_outra_caixa_e_sem_acento_ainda_casa(viacep):
    viacep(bairro="Fundação", cidade="SAO CAETANO DO SUL")

    assert resolver_regiao_do_endereco(CEP_SCS) == bairro("São Caetano do Sul", "Fundação")


@pytest.mark.django_db
def test_cep_invalido_nao_tem_regiao():
    """Contrato: CEP que não tem 8 dígitos não tem região — `None`, como fora do
    piloto. Recusar com mensagem é da tela de endereço (T-062)."""
    assert resolver_regiao_do_endereco("") is None
    assert resolver_regiao_do_endereco("abc") is None
    assert resolver_regiao_do_endereco("0952010") is None


@pytest.mark.django_db
def test_save_do_admin_sem_mudar_o_cep_nao_consulta_nem_conta_de_novo(viacep, duas_empresas):
    """O Admin deriva a região em todo save. Com o CEP igual, nem o ViaCEP é
    consultado: a contagem é de endereços, não de saves."""
    consultados = viacep(bairro="Bairro Que Não Existe", cidade="São Bernardo do Campo")
    fornecedor = duas_empresas.fornecedor_a_fixo
    fornecedor.endereco_cep = "09750-000"
    admin_do_fornecedor = FornecedorAdmin(Fornecedor, admin.site)
    sem_vaga = SimpleNamespace(mexeu_na_duracao=False)

    admin_do_fornecedor.save_model(None, fornecedor, sem_vaga, change=True)
    fornecedor.nome = "Outro nome"
    admin_do_fornecedor.save_model(None, fornecedor, sem_vaga, change=True)

    assert len(consultados) == 1
    assert BairroNaoReconhecido.objects.get().contagem == 1
    fornecedor.refresh_from_db()
    assert fornecedor.endereco_regiao == cidade("São Bernardo do Campo")


@pytest.mark.django_db
def test_viacep_fora_num_save_sem_mudar_o_cep_mantem_o_bairro(viacep, duas_empresas):
    viacep(bairro="Centro", cidade="São Bernardo do Campo")
    fornecedor = duas_empresas.fornecedor_a_fixo
    fornecedor.endereco_cep = "09750-000"
    admin_do_fornecedor = FornecedorAdmin(Fornecedor, admin.site)
    sem_vaga = SimpleNamespace(mexeu_na_duracao=False)
    admin_do_fornecedor.save_model(None, fornecedor, sem_vaga, change=True)

    viacep(erro=ViaCepIndisponivel("O ViaCEP não respondeu."))
    fornecedor.nome = "Outro nome"
    admin_do_fornecedor.save_model(None, fornecedor, sem_vaga, change=True)

    fornecedor.refresh_from_db()
    assert fornecedor.endereco_regiao == bairro("São Bernardo do Campo", "Centro")


@pytest.mark.django_db
def test_mudar_o_cep_resolve_de_novo(viacep, duas_empresas):
    """Controle do teste acima: o atalho é só para o CEP igual."""
    viacep(bairro="Centro", cidade="São Bernardo do Campo")
    fornecedor = duas_empresas.fornecedor_a_fixo
    fornecedor.endereco_cep = "09750-000"
    derivar_regiao_do_endereco(fornecedor)
    fornecedor.save()

    viacep(bairro="Fundação")
    fornecedor.endereco_cep = "09520-100"
    derivar_regiao_do_endereco(fornecedor)

    assert fornecedor.endereco_regiao == bairro("São Caetano do Sul", "Fundação")


@pytest.mark.django_db
def test_save_do_admin_com_bairro_desconhecido_grava_a_cidade(viacep, duas_empresas):
    viacep(bairro="Bairro Que Não Existe", cidade="São Bernardo do Campo")
    fornecedor = duas_empresas.fornecedor_a_fixo
    fornecedor.endereco_cep = "09750-000"

    FornecedorAdmin(Fornecedor, admin.site).save_model(
        None, fornecedor, SimpleNamespace(mexeu_na_duracao=False), change=True
    )

    fornecedor.refresh_from_db()
    assert fornecedor.endereco_regiao == cidade("São Bernardo do Campo")


@pytest.mark.django_db
def test_admin_da_fila_de_curadoria_nao_cria_nem_edita_mas_apaga():
    modelo_admin = admin.site._registry[BairroNaoReconhecido]
    pedido = SimpleNamespace(user=SimpleNamespace(is_active=True, is_staff=True, has_perm=lambda *a, **k: True))

    assert modelo_admin.has_add_permission(pedido) is False
    assert modelo_admin.has_change_permission(pedido) is False
    assert modelo_admin.has_delete_permission(pedido) is True


@pytest.mark.django_db
def test_bairro_leva_a_cidade_no_nome_exibido():
    """"Centro" existe nas três cidades: no autocomplete do Admin (cobertura do
    taxi dog) precisam ser distinguíveis."""
    assert str(bairro("São Bernardo do Campo", "Centro")) == "Centro (São Bernardo do Campo)/SP"
    assert str(cidade("São Bernardo do Campo")) == "São Bernardo do Campo/SP"
