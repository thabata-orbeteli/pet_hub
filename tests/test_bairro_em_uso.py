"""G79 (T-083) — bairro em uso nunca é desativado.

"Em uso" = algum endereço de tutor, endereço de fornecedor, área de taxi dog ou
área de Pet Móvel aponta para ele (`docs/arch/modelagem-dados.md` §3.8.2). A
regra é uma só (`regioes.services.bairro_em_uso`); a recusa vale no serviço e
em toda porta do Admin que muda `ativa`.
"""

from types import SimpleNamespace

import pytest
from django.contrib import admin
from django.contrib.auth import get_user_model
from django.db.models import ProtectedError
from django.test import RequestFactory
from django.urls import reverse

from contas.models import PerfilCliente
from fornecedores.models import AtendimentoRegiao, Empresa, Fornecedor
from regioes.admin import RegiaoAdmin, RegiaoForm
from regioes.models import Regiao
from regioes.services import (
    AREA_DE_PET_MOVEL,
    AREA_DE_TAXI_DOG,
    ENDERECO_DE_FORNECEDOR,
    ENDERECO_DE_TUTOR,
    BairroEmUso,
    UsoDoBairro,
    bairro_em_uso,
    desativar_regiao,
)
from tests.apoio_agenda import endereco_em


@pytest.fixture
def mapa(db):
    """Uma cidade só deste teste, com dois bairros: o `bairro` que os testes
    tentam desativar e o `vizinho`, que recebe o que NÃO deve contar. Um tutor,
    e um fornecedor de cada tipo com o endereço fora dos dois bairros."""
    cidade = Regiao.objects.create(nome="Cidade G79", uf="SP", tipo=Regiao.Tipo.CIDADE)
    empresa = Empresa.objects.create(razao_social="Empresa G79", cnpj="33333333000133")

    def fornecedor(tipo, nome, regiao=None):
        return Fornecedor.objects.create(
            status=Fornecedor.Status.APROVADO,
            empresa=empresa,
            nome=nome,
            tipo=tipo,
            endereco_cep="09000000",
            endereco_logradouro="Rua Teste",
            endereco_numero="1",
            endereco_regiao=regiao,
            duracao_vaga_minutos=60 if tipo == Fornecedor.Tipo.MOVEL else None,
        )

    return SimpleNamespace(
        cidade=cidade,
        bairro=Regiao.objects.create(nome="Jardim G79", uf="SP", tipo=Regiao.Tipo.BAIRRO, pai=cidade),
        vizinho=Regiao.objects.create(nome="Vila G79", uf="SP", tipo=Regiao.Tipo.BAIRRO, pai=cidade),
        tutor=PerfilCliente.objects.create(
            user=get_user_model().objects.create_user(username="tutor_g79"), telefone="11999999999"
        ),
        fornecedor=fornecedor,
        fixo=fornecedor(Fornecedor.Tipo.FIXO, "Fixo G79"),
        movel=fornecedor(Fornecedor.Tipo.MOVEL, "Móvel G79"),
    )


# Cada fonte, sozinha, apontando para `regiao`.
FONTES = {
    ENDERECO_DE_TUTOR: lambda m, regiao: endereco_em(m.tutor, regiao),
    ENDERECO_DE_FORNECEDOR: lambda m, regiao: m.fornecedor(Fornecedor.Tipo.FIXO, "Loja no bairro", regiao),
    AREA_DE_TAXI_DOG: lambda m, regiao: AtendimentoRegiao.objects.create(
        fornecedor=m.fixo, regiao=regiao, tipo=AtendimentoRegiao.Tipo.TAXI_DOG
    ),
    AREA_DE_PET_MOVEL: lambda m, regiao: AtendimentoRegiao.objects.create(
        fornecedor=m.movel, regiao=regiao, tipo=AtendimentoRegiao.Tipo.ATENDIMENTO_MOVEL
    ),
}


def recarregado(regiao):
    regiao.refresh_from_db()
    return regiao


# ─── A regra ───


@pytest.mark.parametrize("fonte", FONTES)
def test_cada_fonte_sozinha_deixa_o_bairro_em_uso_e_so_ela_aparece(mapa, fonte):
    FONTES[fonte](mapa, mapa.bairro)

    assert bairro_em_uso(mapa.bairro) == (UsoDoBairro(fonte, 1),)


def test_bairro_sem_nenhuma_fonte_nao_esta_em_uso(mapa):
    assert bairro_em_uso(mapa.bairro) == ()


@pytest.mark.parametrize("fonte", FONTES)
def test_fonte_no_vizinho_ou_na_cidade_pai_nao_deixa_o_bairro_em_uso(mapa, fonte):
    """A regra é "aponta para ele": a área de Pet Móvel da cidade inteira cobre o
    bairro (`regiao_esta_em`), mas não muda quando ele sai — não conta."""
    FONTES[fonte](mapa, mapa.vizinho)
    FONTES[fonte](mapa, mapa.cidade)

    assert bairro_em_uso(mapa.bairro) == ()


def test_o_uso_conta_todas_as_fontes_com_a_quantidade_na_ordem_fixa(mapa):
    for fonte in reversed(list(FONTES)):
        FONTES[fonte](mapa, mapa.bairro)
    endereco_em(mapa.tutor, mapa.bairro, apelido="Trabalho")

    assert bairro_em_uso(mapa.bairro) == (
        UsoDoBairro(ENDERECO_DE_TUTOR, 2),
        UsoDoBairro(ENDERECO_DE_FORNECEDOR, 1),
        UsoDoBairro(AREA_DE_TAXI_DOG, 1),
        UsoDoBairro(AREA_DE_PET_MOVEL, 1),
    )


def test_fornecedor_e_tutor_inativos_tambem_contam(mapa):
    """Toda linha conta: o fornecedor desativado volta a aparecer quando
    reativado, e o bairro dele precisa estar lá."""
    loja = FONTES[ENDERECO_DE_FORNECEDOR](mapa, mapa.bairro)
    Fornecedor.objects.filter(pk=loja.pk).update(status=Fornecedor.Status.PAUSADO)

    assert bairro_em_uso(mapa.bairro) == (UsoDoBairro(ENDERECO_DE_FORNECEDOR, 1),)


# ─── O serviço ───


@pytest.mark.parametrize("fonte", FONTES)
def test_desativar_bairro_em_uso_e_recusado_dizendo_a_fonte(mapa, fonte):
    FONTES[fonte](mapa, mapa.bairro)

    with pytest.raises(BairroEmUso) as erro:
        desativar_regiao(mapa.bairro)

    assert erro.value.usos == (UsoDoBairro(fonte, 1),)
    assert f"{fonte} (1)" in str(erro.value)
    assert str(erro.value).startswith("Jardim G79 (Cidade G79)/SP está em uso e não pode ser desativado")
    assert recarregado(mapa.bairro).ativa is True


def test_desativar_bairro_sem_nenhuma_fonte_desativa(mapa):
    desativar_regiao(mapa.bairro)

    assert recarregado(mapa.bairro).ativa is False


def test_desativar_de_novo_um_bairro_ja_inativo_e_idempotente(mapa):
    Regiao.objects.filter(pk=mapa.bairro.pk).update(ativa=False)
    FONTES[ENDERECO_DE_TUTOR](mapa, mapa.bairro)

    desativar_regiao(recarregado(mapa.bairro))

    assert recarregado(mapa.bairro).ativa is False


@pytest.mark.parametrize("fonte", FONTES)
def test_cidade_em_uso_continua_desativavel_ate_o_g109(mapa, fonte):
    """A regra do G79 é do BAIRRO. Se a cidade em uso também é recusada está em
    aberto (G109 b) — este teste prende o comportamento de hoje até a decisão."""
    FONTES[fonte](mapa, mapa.cidade)

    desativar_regiao(mapa.cidade)

    assert recarregado(mapa.cidade).ativa is False


@pytest.mark.parametrize("fonte", FONTES)
def test_apagar_bairro_em_uso_e_recusado_pelo_protect(mapa, fonte):
    """Apagar não mexe em `ativa`, mas tiraria o bairro do mesmo jeito: as quatro
    FKs são `PROTECT`, e o `delete_selected` do Admin passa por aqui."""
    FONTES[fonte](mapa, mapa.bairro)

    with pytest.raises(ProtectedError):
        mapa.bairro.delete()

    assert Regiao.objects.filter(pk=mapa.bairro.pk).exists()


@pytest.mark.parametrize("fonte", FONTES)
def test_reativar_bairro_em_uso_nunca_e_barrado(mapa, fonte):
    """O bairro inativo com uso é justamente o estrago do G79 — reativar é o
    conserto, e passa pelo Admin sem conferência."""
    Regiao.objects.filter(pk=mapa.bairro.pk).update(ativa=False)
    FONTES[fonte](mapa, mapa.bairro)
    form = RegiaoForm(data=dados_do_bairro(recarregado(mapa.bairro), ativa=True), instance=mapa.bairro)

    assert form.is_valid(), form.errors
    assert not form.desativando
    RegiaoAdmin(Regiao, admin.site).save_model(None, form.instance, form, change=True)

    assert recarregado(mapa.bairro).ativa is True


# ─── As portas do Admin ───


def dados_do_bairro(bairro, ativa, **mudancas):
    """O POST do formulário de `Regiao`; os inlines vazios, para o change view."""
    return {
        "nome": bairro.nome,
        "uf": bairro.uf,
        "tipo": bairro.tipo,
        "pai": bairro.pai_id,
        "latitude": "",
        "longitude": "",
        **({"ativa": "on"} if ativa else {}),
        **mudancas,
    }


def inlines_vazios():
    return {
        f"{prefixo}-{campo}": valor
        for prefixo in ("faixas_cep", "apelidos")
        for campo, valor in (("TOTAL_FORMS", "0"), ("INITIAL_FORMS", "0"), ("MIN_NUM_FORMS", "0"),
                             ("MAX_NUM_FORMS", "1000"))
    }


@pytest.mark.parametrize("fonte", FONTES)
def test_form_desativando_bairro_em_uso_devolve_o_erro_em_ativa(mapa, fonte):
    FONTES[fonte](mapa, mapa.bairro)
    form = RegiaoForm(data=dados_do_bairro(mapa.bairro, ativa=False), instance=mapa.bairro)

    assert not form.is_valid()
    assert list(form.errors) == ["ativa"]
    assert f"{fonte} (1)" in form.errors["ativa"][0]


def test_form_desativando_bairro_livre_passa_e_o_save_model_desativa_pelo_servico(mapa):
    form = RegiaoForm(data=dados_do_bairro(mapa.bairro, ativa=False), instance=mapa.bairro)

    assert form.is_valid(), form.errors
    assert form.desativando
    RegiaoAdmin(Regiao, admin.site).save_model(None, form.instance, form, change=True)

    assert recarregado(mapa.bairro).ativa is False


def test_form_que_nao_esta_desativando_nao_confere_nada(mapa):
    """Renomear um bairro em uso é edição comum."""
    FONTES[ENDERECO_DE_TUTOR](mapa, mapa.bairro)
    form = RegiaoForm(data=dados_do_bairro(mapa.bairro, ativa=True, nome="Jardim G79 Novo"), instance=mapa.bairro)

    assert form.is_valid(), form.errors
    assert not form.desativando


def test_save_model_do_admin_passa_pelo_servico_mesmo_sem_o_form(mapa):
    """Defesa do `save_model`: se alguém chegar ali com a instância desativada
    sem o `_post_clean` (outro form), o serviço recusa do mesmo jeito."""
    FONTES[AREA_DE_TAXI_DOG](mapa, mapa.bairro)
    mapa.bairro.ativa = False

    with pytest.raises(BairroEmUso):
        RegiaoAdmin(Regiao, admin.site).save_model(None, mapa.bairro, SimpleNamespace(desativando=True), change=True)

    assert recarregado(mapa.bairro).ativa is True


@pytest.fixture
def equipe(client, db):
    client.force_login(get_user_model().objects.create_superuser(username="equipe_g79"))
    return client


def test_tela_do_admin_mostra_a_recusa_com_o_motivo_e_nao_desativa(equipe, mapa):
    FONTES[AREA_DE_PET_MOVEL](mapa, mapa.bairro)
    url = reverse("admin:regioes_regiao_change", args=[mapa.bairro.pk])

    resposta = equipe.post(url, dados_do_bairro(mapa.bairro, ativa=False) | inlines_vazios())

    assert resposta.status_code == 200  # a página volta com o erro, sem redirect
    assert "está em uso e não pode ser desativado: área de Pet Móvel (1)" in resposta.content.decode()
    assert recarregado(mapa.bairro).ativa is True


def test_tela_do_admin_desativa_o_bairro_livre(equipe, mapa):
    url = reverse("admin:regioes_regiao_change", args=[mapa.bairro.pk])

    resposta = equipe.post(url, dados_do_bairro(mapa.bairro, ativa=False) | inlines_vazios())

    assert resposta.status_code == 302, resposta.content.decode()[:2000]
    assert recarregado(mapa.bairro).ativa is False


def test_o_formulario_e_a_unica_porta_do_admin_que_muda_ativa(equipe):
    """Edição na lista e ação em lote passariam por fora do `RegiaoForm`. Hoje
    não existem; quem criar uma precisa ligá-la ao serviço e ao seu teste — e
    então mudar este. Apagar fica (o `PROTECT` das quatro FKs recusa bairro em
    uso), mas não mexe em `ativa`."""
    modelo_admin = admin.site._registry[Regiao]
    requisicao = RequestFactory().get("/")
    requisicao.user = get_user_model().objects.get(username="equipe_g79")

    assert type(modelo_admin) is RegiaoAdmin
    assert modelo_admin.form is RegiaoForm
    assert "ativa" not in modelo_admin.list_editable
    assert set(modelo_admin.get_actions(requisicao)) == {"delete_selected"}
