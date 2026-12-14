import datetime

import pytest
from django.contrib import admin
from django.contrib.auth import get_user_model
from django.test import RequestFactory
from django.urls import reverse

from fornecedores.admin import (
    AtendimentoRegiaoInline,
    FornecedorAdmin,
    FornecedorInline,
    ProfissionalInline,
    VanInline,
    VeiculoInline,
)
from fornecedores import services
from fornecedores.models import AtendimentoRegiao, Empresa, Fornecedor, Profissional, Van, Veiculo
from fornecedores.services import (
    TipoFornecedorInvalido,
    criar_atendimento_regiao,
    criar_van,
    criar_veiculo,
    derivar_regiao_do_endereco,
)
from regioes.models import Regiao
from tests.apoio_agenda import criar_agendamento

# ─── Isolamento (§16.1) — para CADA model com dono, a empresa A não lê a B ───


@pytest.mark.django_db
def test_fornecedor_isolamento_por_empresa(duas_empresas):
    d = duas_empresas
    visiveis = set(Fornecedor.objects.para(d.membro_dono_a))

    assert visiveis == {d.fornecedor_a_fixo, d.fornecedor_a_movel}


@pytest.mark.django_db
def test_fornecedor_isolamento_por_unidade(duas_empresas):
    d = duas_empresas
    visiveis = set(Fornecedor.objects.para(d.membro_operador_a_fixo))

    assert visiveis == {d.fornecedor_a_fixo}


@pytest.mark.django_db
def test_van_isolamento_por_empresa(duas_empresas):
    d = duas_empresas
    visiveis = set(Van.objects.para(d.membro_dono_a))

    assert visiveis == {d.van_a}


@pytest.mark.django_db
def test_van_isolamento_por_unidade(duas_empresas):
    d = duas_empresas
    # membro preso à unidade FIXA da empresa A — a van é da unidade MÓVEL dela.
    visiveis = set(Van.objects.para(d.membro_operador_a_fixo))

    assert visiveis == set()


@pytest.mark.django_db
def test_veiculo_isolamento_por_empresa(duas_empresas):
    d = duas_empresas
    visiveis = set(Veiculo.objects.para(d.membro_dono_a))

    assert visiveis == {d.veiculo_a}


@pytest.mark.django_db
def test_veiculo_isolamento_por_unidade(duas_empresas):
    d = duas_empresas
    visiveis = set(Veiculo.objects.para(d.membro_operador_a_fixo))

    assert visiveis == {d.veiculo_a}


@pytest.mark.django_db
def test_profissional_isolamento_por_empresa(duas_empresas):
    d = duas_empresas
    visiveis = set(Profissional.objects.para(d.membro_dono_a))

    assert visiveis == {d.profissional_a}


@pytest.mark.django_db
def test_profissional_isolamento_por_unidade(duas_empresas):
    d = duas_empresas
    visiveis = set(Profissional.objects.para(d.membro_operador_a_fixo))

    assert visiveis == {d.profissional_a}


@pytest.mark.django_db
def test_atendimento_regiao_isolamento_por_empresa(duas_empresas):
    d = duas_empresas
    visiveis = set(AtendimentoRegiao.objects.para(d.membro_dono_a))

    assert visiveis == {d.atendimento_a}


@pytest.mark.django_db
def test_atendimento_regiao_isolamento_por_unidade(duas_empresas):
    d = duas_empresas
    # o atendimento é da unidade MÓVEL; o membro está preso à FIXA.
    visiveis = set(AtendimentoRegiao.objects.para(d.membro_operador_a_fixo))

    assert visiveis == set()


# ─── §3.9.2 — Van e Veiculo nunca coexistem no mesmo fornecedor ───


@pytest.mark.django_db
def test_criar_van_falha_em_fornecedor_fixo(duas_empresas):
    with pytest.raises(TipoFornecedorInvalido):
        criar_van(duas_empresas.fornecedor_a_fixo, apelido="Van X", placa="XXX0X00")


@pytest.mark.django_db
def test_criar_veiculo_falha_em_fornecedor_movel(duas_empresas):
    with pytest.raises(TipoFornecedorInvalido):
        criar_veiculo(duas_empresas.fornecedor_a_movel, apelido="Fusca X", placa="XXX1X11", capacidade_pets=2)


@pytest.mark.django_db
def test_criar_van_falha_se_fornecedor_ja_tem_veiculo(duas_empresas):
    d = duas_empresas
    # fornecedor_a_fixo já tem o veiculo_a — trocar o tipo não muda o histórico.
    d.fornecedor_a_fixo.tipo = Fornecedor.Tipo.MOVEL
    d.fornecedor_a_fixo.save()

    with pytest.raises(TipoFornecedorInvalido):
        criar_van(d.fornecedor_a_fixo, apelido="Van Y", placa="YYY0Y00")


@pytest.mark.django_db
def test_criar_veiculo_falha_se_fornecedor_ja_tem_van(duas_empresas):
    d = duas_empresas
    d.fornecedor_a_movel.tipo = Fornecedor.Tipo.FIXO
    d.fornecedor_a_movel.save()

    with pytest.raises(TipoFornecedorInvalido):
        criar_veiculo(d.fornecedor_a_movel, apelido="Fusca Y", placa="YYY1Y11", capacidade_pets=2)


@pytest.mark.django_db
def test_criar_atendimento_regiao_taxi_dog_exige_fixo(duas_empresas):
    d = duas_empresas
    with pytest.raises(TipoFornecedorInvalido):
        criar_atendimento_regiao(d.fornecedor_a_movel, d.regiao, AtendimentoRegiao.Tipo.TAXI_DOG)


@pytest.mark.django_db
def test_criar_atendimento_regiao_movel_exige_movel(duas_empresas):
    d = duas_empresas
    with pytest.raises(TipoFornecedorInvalido):
        criar_atendimento_regiao(d.fornecedor_a_fixo, d.regiao, AtendimentoRegiao.Tipo.ATENDIMENTO_MOVEL)


# ─── Taxi dog só se declara por bairro (§3.8.3, G98): serviço e as duas portas do Admin ───


def _bairro(cidade):
    return Regiao.objects.create(nome="Bairro do Taxi", uf="SP", tipo=Regiao.Tipo.BAIRRO, pai=cidade)


@pytest.mark.django_db
def test_servico_recusa_cidade_como_area_de_taxi_dog(duas_empresas):
    d = duas_empresas

    with pytest.raises(services.AreaDeTaxiDogInvalida):
        criar_atendimento_regiao(d.fornecedor_a_fixo, d.regiao, AtendimentoRegiao.Tipo.TAXI_DOG)

    # Controles: o bairro vale para o taxi dog, e a cidade segue valendo para o Pet Móvel.
    assert criar_atendimento_regiao(d.fornecedor_a_fixo, _bairro(d.regiao), AtendimentoRegiao.Tipo.TAXI_DOG).pk
    AtendimentoRegiao.objects.filter(fornecedor=d.fornecedor_a_movel).delete()
    assert criar_atendimento_regiao(d.fornecedor_a_movel, d.regiao, AtendimentoRegiao.Tipo.ATENDIMENTO_MOVEL).pk


@pytest.mark.django_db
def test_form_do_admin_da_area_recusa_cidade_no_taxi_dog(duas_empresas, request_de_superuser):
    d = duas_empresas
    Form = admin.site._registry[AtendimentoRegiao].get_form(request_de_superuser)
    dados = {"fornecedor": str(d.fornecedor_a_fixo.pk), "tipo": AtendimentoRegiao.Tipo.TAXI_DOG}

    na_cidade = Form({**dados, "regiao": str(d.regiao.pk)})
    assert not na_cidade.is_valid()
    assert "regiao" in na_cidade.errors

    no_bairro = Form({**dados, "regiao": str(_bairro(d.regiao).pk)})
    assert no_bairro.is_valid(), no_bairro.errors


@pytest.mark.django_db
def test_inline_do_fornecedor_recusa_cidade_no_taxi_dog(duas_empresas, request_de_superuser):
    d = duas_empresas
    FormSet = AtendimentoRegiaoInline(Fornecedor, admin.site).get_formset(
        request_de_superuser, d.fornecedor_a_fixo
    )
    prefixo = FormSet.get_default_prefix()

    def formset(regiao):
        return FormSet(
            {
                f"{prefixo}-TOTAL_FORMS": "1",
                f"{prefixo}-INITIAL_FORMS": "0",
                f"{prefixo}-MIN_NUM_FORMS": "0",
                f"{prefixo}-MAX_NUM_FORMS": "1000",
                f"{prefixo}-0-regiao": str(regiao.pk),
                f"{prefixo}-0-tipo": AtendimentoRegiao.Tipo.TAXI_DOG,
            },
            instance=d.fornecedor_a_fixo,
        )

    na_cidade = formset(d.regiao)
    assert not na_cidade.is_valid()
    assert "regiao" in na_cidade.errors[0]

    bairro = _bairro(d.regiao)
    no_bairro = formset(bairro)
    assert no_bairro.is_valid(), no_bairro.errors
    FornecedorAdmin(Fornecedor, admin.site).save_formset(request_de_superuser, None, no_bairro, change=True)
    assert AtendimentoRegiao.objects.filter(fornecedor=d.fornecedor_a_fixo, regiao=bairro).exists()


@pytest.mark.django_db
def test_tela_da_area_no_admin_grava_o_bairro(duas_empresas, request_de_superuser):
    d = duas_empresas
    bairro = _bairro(d.regiao)
    tela = admin.site._registry[AtendimentoRegiao]
    form = tela.get_form(request_de_superuser)(
        {"fornecedor": str(d.fornecedor_a_fixo.pk), "regiao": str(bairro.pk), "tipo": AtendimentoRegiao.Tipo.TAXI_DOG}
    )
    assert form.is_valid(), form.errors

    tela.save_model(request_de_superuser, form.save(commit=False), form, change=False)

    assert AtendimentoRegiao.objects.filter(fornecedor=d.fornecedor_a_fixo, regiao=bairro).exists()


@pytest.mark.django_db
@pytest.mark.parametrize("apagando", [False, True])
def test_linha_antiga_na_cidade_so_sai_do_fornecedor_apagando(duas_empresas, request_de_superuser, apagando):
    """Falha barulhenta (§4.23): salvar o Fornecedor com a área antiga acusa o
    campo; marcar "apagar" resolve."""
    d = duas_empresas
    antiga = AtendimentoRegiao.objects.create(
        fornecedor=d.fornecedor_a_fixo, regiao=d.regiao, tipo=AtendimentoRegiao.Tipo.TAXI_DOG
    )
    FormSet = AtendimentoRegiaoInline(Fornecedor, admin.site).get_formset(
        request_de_superuser, d.fornecedor_a_fixo
    )
    prefixo = FormSet.get_default_prefix()
    dados = {
        f"{prefixo}-TOTAL_FORMS": "1",
        f"{prefixo}-INITIAL_FORMS": "1",
        f"{prefixo}-MIN_NUM_FORMS": "0",
        f"{prefixo}-MAX_NUM_FORMS": "1000",
        f"{prefixo}-0-id": str(antiga.pk),
        f"{prefixo}-0-fornecedor": str(d.fornecedor_a_fixo.pk),
        f"{prefixo}-0-regiao": str(d.regiao.pk),
        f"{prefixo}-0-tipo": AtendimentoRegiao.Tipo.TAXI_DOG,
    }
    if apagando:
        dados[f"{prefixo}-0-DELETE"] = "on"

    formset = FormSet(dados, instance=d.fornecedor_a_fixo)

    assert formset.is_valid() is apagando, formset.errors
    if apagando:
        FornecedorAdmin(Fornecedor, admin.site).save_formset(request_de_superuser, None, formset, change=True)
        assert not AtendimentoRegiao.objects.filter(pk=antiga.pk).exists()
    else:
        assert "regiao" in formset.errors[0]


# ─── Derivação de região do endereço inline (§3.8.1) ───


@pytest.mark.django_db
def test_derivar_regiao_do_endereco_encontra_regiao_curada(duas_empresas):
    d = duas_empresas
    fornecedor = d.fornecedor_a_fixo
    fornecedor.endereco_cep = "09010-000"  # Santo André (sessão 2)

    regiao = derivar_regiao_do_endereco(fornecedor)

    assert regiao is not None
    assert regiao.nome == "Santo André"
    assert fornecedor.endereco_regiao == regiao
    # CEP com hífen normalizado antes de gravar — senão estoura o
    # CharField(max_length=8) na hora do save().
    assert fornecedor.endereco_cep == "09010000"


@pytest.mark.django_db
def test_derivar_regiao_do_endereco_none_fora_do_piloto(duas_empresas):
    d = duas_empresas
    fornecedor = d.fornecedor_a_fixo
    fornecedor.endereco_cep = "01310-100"  # Av. Paulista — fora do piloto

    regiao = derivar_regiao_do_endereco(fornecedor)

    assert regiao is None
    assert fornecedor.endereco_regiao is None


# ─── Admin: o que se desativa não se apaga, e o que se apaga é apagado de verdade ───


@pytest.fixture
def request_de_superuser(db):
    """`get_formset` decide `can_delete` cruzando a opção do inline com a
    permissão de quem pede — com superuser, o que sobra é só a opção."""
    Usuario = get_user_model()
    request = RequestFactory().get("/admin/")
    request.user = Usuario.objects.create_superuser(username="root")  # sem senha: ninguém loga aqui
    return request


@pytest.mark.django_db
def test_formset_do_admin_nao_oferece_apagar_van_nem_fornecedor(request_de_superuser):
    """Van e Fornecedor se desativam (§3.9.3, §13.8) — `Agendamento.van_id` e
    `Reserva.fornecedor` são PROTECT, é histórico. O controle (Veiculo) prova
    que o "não" vem da opção do inline, não de falta de permissão."""
    assert VanInline(Fornecedor, admin.site).get_formset(request_de_superuser).can_delete is False
    assert FornecedorInline(Empresa, admin.site).get_formset(request_de_superuser).can_delete is False

    assert VeiculoInline(Fornecedor, admin.site).get_formset(request_de_superuser).can_delete is True


@pytest.mark.django_db
def test_save_formset_do_fornecedor_apaga_o_que_foi_marcado_para_apagar(duas_empresas, request_de_superuser):
    """`formset.save(commit=False)` deixa a exclusão por conta de quem chama —
    sem tratar `deleted_objects`, marcar "apagar" não apagava nada, em silêncio."""
    d = duas_empresas
    fornecedor = d.fornecedor_a_movel
    inline = AtendimentoRegiaoInline(Fornecedor, admin.site)
    FormSet = inline.get_formset(request_de_superuser, fornecedor)
    prefixo = FormSet.get_default_prefix()
    formset = FormSet(
        {
            f"{prefixo}-TOTAL_FORMS": "1",
            f"{prefixo}-INITIAL_FORMS": "1",
            f"{prefixo}-MIN_NUM_FORMS": "0",
            f"{prefixo}-MAX_NUM_FORMS": "1000",
            f"{prefixo}-0-id": str(d.atendimento_a.pk),
            f"{prefixo}-0-fornecedor": str(fornecedor.pk),
            f"{prefixo}-0-regiao": str(d.regiao.pk),
            f"{prefixo}-0-tipo": AtendimentoRegiao.Tipo.ATENDIMENTO_MOVEL,
            f"{prefixo}-0-DELETE": "on",
        },
        instance=fornecedor,
    )
    assert formset.is_valid(), formset.errors

    FornecedorAdmin(Fornecedor, admin.site).save_formset(request_de_superuser, None, formset, change=True)

    assert not AtendimentoRegiao.objects.filter(pk=d.atendimento_a.pk).exists()


# ─── Apagar profissional — PROTECT vira mensagem, não 500 (§10.6, §16.4) ───


def formset_de_profissionais(fornecedor, profissionais, apagando, request):
    """O formset do inline, com TODOS os profissionais do fornecedor e um deles
    marcado para apagar — é assim que o POST da tela chega."""
    inline = ProfissionalInline(Fornecedor, admin.site)
    FormSet = inline.get_formset(request, fornecedor)
    prefixo = FormSet.get_default_prefix()
    dados = {
        f"{prefixo}-TOTAL_FORMS": str(len(profissionais)),
        f"{prefixo}-INITIAL_FORMS": str(len(profissionais)),
        f"{prefixo}-MIN_NUM_FORMS": "0",
        f"{prefixo}-MAX_NUM_FORMS": "1000",
    }
    for i, p in enumerate(profissionais):
        dados |= {
            f"{prefixo}-{i}-id": str(p.pk),
            f"{prefixo}-{i}-fornecedor": str(fornecedor.pk),
            f"{prefixo}-{i}-nome": p.nome,
            f"{prefixo}-{i}-atende": "on" if p.atende else "",
            f"{prefixo}-{i}-dirige": "on" if p.dirige else "",
            f"{prefixo}-{i}-ativo": "on" if p.ativo else "",
        }
        if p.pk == apagando.pk:
            dados[f"{prefixo}-{i}-DELETE"] = "on"
    return FormSet(dados, instance=fornecedor)


@pytest.mark.django_db
def test_apagar_profissional_com_agendamento_e_recusado_na_validacao(agenda, request_de_superuser):
    """`Agendamento.profissional` é PROTECT — registro histórico de quem
    executou (§3.2, §16.4). O laço de `deleted_objects` do `save_formset` NÃO
    derruba o Admin aqui: o próprio Django barra antes, na validação —
    `InlineModelAdmin.get_formset` embrulha o form num `DeleteProtectedModelForm`
    cujo `hand_clean_DELETE` levanta `ValidationError` nomeando os objetos
    protegidos (`django/contrib/admin/options.py:2515`). O formset volta
    inválido, e o Admin nunca chama `save_formset` com formset inválido.

    O teste existe para PRENDER essa garantia, que é de terceiro e não nossa:
    o dia em que este inline ganhar um `formset=` próprio, ou o Django mudar
    esse embrulho, é o dia em que ela cai em silêncio — e aí sim vira o 500
    contra §10.6."""
    criar_agendamento(
        agenda,
        datetime.datetime(2026, 9, 21, 15, tzinfo=datetime.UTC),
        datetime.datetime(2026, 9, 21, 16, tzinfo=datetime.UTC),
        profissional=agenda.profissional_a,
    )
    formset = formset_de_profissionais(
        agenda.fornecedor_a_fixo,
        [agenda.profissional_a, agenda.profissional_a2],
        apagando=agenda.profissional_a,
        request=request_de_superuser,
    )

    assert not formset.is_valid()
    erro = str(formset.non_form_errors())
    assert "Amanda" in erro  # quem não pode sair
    assert "agendamento" in erro  # e por quê
    assert Profissional.objects.filter(pk=agenda.profissional_a.pk).exists()


@pytest.mark.django_db
def test_apagar_profissional_sem_agendamento_apaga(agenda, request_de_superuser):
    """O controle: quem nunca atendeu se apaga normalmente — erro de cadastro
    tem conserto. Sem isto, `can_delete=False` passaria no teste de cima."""
    formset = formset_de_profissionais(
        agenda.fornecedor_a_fixo,
        [agenda.profissional_a, agenda.profissional_a2],
        apagando=agenda.profissional_a2,
        request=request_de_superuser,
    )
    assert formset.is_valid(), formset.errors

    FornecedorAdmin(Fornecedor, admin.site).save_formset(request_de_superuser, None, formset, change=True)

    assert not Profissional.objects.filter(pk=agenda.profissional_a2.pk).exists()


# ─── G46 — Van, Veiculo e AtendimentoRegiao: a recusa sai no form, não em 500 ───
#
# A regra mora no serviço (§3.9.2, §4.1.1); as duas portas são o serviço e o
# Admin (tela própria e inline do Fornecedor). Cada recusa tem o seu controle
# positivo: o erro vem da regra, não de um form que recusa tudo.


@pytest.mark.django_db
def test_servico_aceita_van_veiculo_e_area_no_tipo_certo(duas_empresas):
    """Controle positivo dos `test_criar_*_falha_*` acima — a porta do serviço."""
    d = duas_empresas

    assert criar_van(d.fornecedor_a_movel, apelido="Van 2", placa="AAA2A22").pk
    assert criar_veiculo(d.fornecedor_a_fixo, apelido="Fusca 2", placa="AAA3A33", capacidade_pets=2).pk
    assert criar_atendimento_regiao(d.fornecedor_a_movel, _bairro(d.regiao), AtendimentoRegiao.Tipo.ATENDIMENTO_MOVEL).pk


def _form_proprio(modelo, request, dados):
    return admin.site._registry[modelo].get_form(request)(dados)


@pytest.mark.django_db
def test_form_proprio_da_van_recusa_fornecedor_fixo_no_campo(duas_empresas, request_de_superuser):
    d = duas_empresas
    dados = {"apelido": "Van 2", "placa": "AAA2A22", "ativa": "on"}

    no_fixo = _form_proprio(Van, request_de_superuser, {**dados, "fornecedor": str(d.fornecedor_a_fixo.pk)})
    assert not no_fixo.is_valid()
    assert list(no_fixo.errors) == ["fornecedor"]
    assert "Van só existe em fornecedor móvel" in no_fixo.errors["fornecedor"][0]

    no_movel = _form_proprio(Van, request_de_superuser, {**dados, "fornecedor": str(d.fornecedor_a_movel.pk)})
    assert no_movel.is_valid(), no_movel.errors


@pytest.mark.django_db
def test_form_proprio_do_veiculo_recusa_fornecedor_movel_no_campo(duas_empresas, request_de_superuser):
    d = duas_empresas
    dados = {"apelido": "Fusca 2", "placa": "AAA3A33", "capacidade_pets": "2"}

    no_movel = _form_proprio(Veiculo, request_de_superuser, {**dados, "fornecedor": str(d.fornecedor_a_movel.pk)})
    assert not no_movel.is_valid()
    assert list(no_movel.errors) == ["fornecedor"]
    assert "Veiculo de taxi dog só existe em fornecedor fixo" in no_movel.errors["fornecedor"][0]

    no_fixo = _form_proprio(Veiculo, request_de_superuser, {**dados, "fornecedor": str(d.fornecedor_a_fixo.pk)})
    assert no_fixo.is_valid(), no_fixo.errors


@pytest.mark.django_db
def test_form_proprio_do_veiculo_recusa_quem_ja_tem_van(duas_empresas, request_de_superuser):
    """Van e veículo nunca coexistem (§3.9.2): o móvel que virou fixo com a van
    antiga não ganha veículo."""
    d = duas_empresas
    Fornecedor.objects.filter(pk=d.fornecedor_a_movel.pk).update(tipo=Fornecedor.Tipo.FIXO, duracao_vaga_minutos=None)

    form = _form_proprio(
        Veiculo,
        request_de_superuser,
        {"fornecedor": str(d.fornecedor_a_movel.pk), "apelido": "Fusca 2", "placa": "AAA3A33", "capacidade_pets": "2"},
    )

    assert not form.is_valid()
    assert "van e veículo nunca coexistem" in form.errors["fornecedor"][0]


@pytest.mark.django_db
@pytest.mark.parametrize(
    "fornecedor, tipo",
    [("fornecedor_a_movel", AtendimentoRegiao.Tipo.TAXI_DOG), ("fornecedor_a_fixo", AtendimentoRegiao.Tipo.ATENDIMENTO_MOVEL)],
)
def test_form_proprio_da_area_recusa_tipo_que_nao_bate_com_o_fornecedor(
    duas_empresas, request_de_superuser, fornecedor, tipo
):
    d = duas_empresas
    bairro = _bairro(d.regiao)
    errado = getattr(d, fornecedor)
    certo = d.fornecedor_a_fixo if errado == d.fornecedor_a_movel else d.fornecedor_a_movel

    recusado = _form_proprio(
        AtendimentoRegiao, request_de_superuser, {"fornecedor": str(errado.pk), "regiao": str(bairro.pk), "tipo": tipo}
    )
    assert not recusado.is_valid()
    assert list(recusado.errors) == ["tipo"]

    aceito = _form_proprio(
        AtendimentoRegiao, request_de_superuser, {"fornecedor": str(certo.pk), "regiao": str(bairro.pk), "tipo": tipo}
    )
    assert aceito.is_valid(), aceito.errors


def _formset_do_fornecedor(inline, request, fornecedor, linhas, iniciais=0):
    """O formset do inline como o `changeform_view` o monta: `instance` é o
    Fornecedor com o que veio no POST, gravado ou não."""
    FormSet = inline(Fornecedor, admin.site).get_formset(request, fornecedor)
    prefixo = FormSet.get_default_prefix()
    dados = {
        f"{prefixo}-TOTAL_FORMS": str(len(linhas)),
        f"{prefixo}-INITIAL_FORMS": str(iniciais),
        f"{prefixo}-MIN_NUM_FORMS": "0",
        f"{prefixo}-MAX_NUM_FORMS": "1000",
    }
    for i, linha in enumerate(linhas):
        dados.update({f"{prefixo}-{i}-{campo}": valor for campo, valor in linha.items()})
    return FormSet(dados, instance=fornecedor)


@pytest.mark.django_db
def test_inline_da_van_recusa_fornecedor_fixo_na_linha(duas_empresas, request_de_superuser):
    d = duas_empresas
    linha = {"apelido": "Van 2", "placa": "AAA2A22", "ativa": "on"}

    no_fixo = _formset_do_fornecedor(VanInline, request_de_superuser, d.fornecedor_a_fixo, [linha])
    assert not no_fixo.is_valid()
    # O campo `fornecedor` do inline é o pai, oculto: o erro sai na linha.
    assert "Van só existe em fornecedor móvel" in no_fixo.forms[0].non_field_errors()[0]

    # Controle — a linha existente (Van A) e a nova passam no móvel.
    no_movel = _formset_do_fornecedor(
        VanInline,
        request_de_superuser,
        d.fornecedor_a_movel,
        [{"id": str(d.van_a.pk), "apelido": "Van A", "placa": "AAA0A00", "ativa": "on"}, linha],
        iniciais=1,
    )
    assert no_movel.is_valid(), no_movel.errors
    FornecedorAdmin(Fornecedor, admin.site).save_formset(request_de_superuser, None, no_movel, change=True)
    assert d.fornecedor_a_movel.vans.count() == 2


@pytest.mark.django_db
def test_inline_da_area_recusa_tipo_errado_no_campo(duas_empresas, request_de_superuser):
    d = duas_empresas
    bairro = _bairro(d.regiao)

    no_movel = _formset_do_fornecedor(
        AtendimentoRegiaoInline,
        request_de_superuser,
        d.fornecedor_a_movel,
        [{"regiao": str(bairro.pk), "tipo": AtendimentoRegiao.Tipo.TAXI_DOG}],
    )
    assert not no_movel.is_valid()
    assert list(no_movel.errors[0]) == ["tipo"]

    no_fixo = _formset_do_fornecedor(
        AtendimentoRegiaoInline,
        request_de_superuser,
        d.fornecedor_a_fixo,
        [{"regiao": str(bairro.pk), "tipo": AtendimentoRegiao.Tipo.TAXI_DOG}],
    )
    assert no_fixo.is_valid(), no_fixo.errors


@pytest.mark.django_db
@pytest.mark.parametrize("apagando", [False, True])
def test_veiculo_antigo_do_fornecedor_que_virou_movel_e_acusado_ao_salvar(
    duas_empresas, request_de_superuser, apagando
):
    """Falha barulhenta (§4.23): a linha que não mudou também passa pela regra;
    marcar "apagar" resolve."""
    d = duas_empresas
    fornecedor = d.fornecedor_a_fixo
    fornecedor.tipo = Fornecedor.Tipo.MOVEL  # o que veio no POST, ainda não gravado
    linha = {"id": str(d.veiculo_a.pk), "apelido": "Fusca A", "placa": "AAA1A11", "capacidade_pets": "2"}
    if apagando:
        linha["DELETE"] = "on"

    formset = _formset_do_fornecedor(VeiculoInline, request_de_superuser, fornecedor, [linha], iniciais=1)

    assert formset.is_valid() is apagando, formset.errors
    if not apagando:
        assert "Veiculo de taxi dog só existe em fornecedor fixo" in formset.forms[0].non_field_errors()[0]


@pytest.mark.django_db
def test_inline_com_fornecedor_ainda_nao_gravado_nao_quebra(duas_empresas, request_de_superuser):
    """No "adicionar fornecedor", o pai ainda não tem pk quando o inline valida:
    a regra confere o tipo e não consulta van nem veículo de quem não existe."""
    d = duas_empresas
    novo = Fornecedor(empresa=d.fornecedor_a_movel.empresa, nome="Novo", tipo=Fornecedor.Tipo.MOVEL)
    linha = {"apelido": "Van N", "placa": "NNN0N00", "ativa": "on"}

    assert _formset_do_fornecedor(VanInline, request_de_superuser, novo, [linha]).is_valid()

    novo.tipo = Fornecedor.Tipo.FIXO
    recusado = _formset_do_fornecedor(VanInline, request_de_superuser, novo, [linha])
    assert not recusado.is_valid()
    assert "Van só existe em fornecedor móvel" in recusado.forms[0].non_field_errors()[0]


@pytest.fixture
def equipe_g46(client, request_de_superuser):
    client.force_login(request_de_superuser.user)
    return client


@pytest.mark.django_db
@pytest.mark.parametrize(
    "modelo, dados, fornecedor_errado, fornecedor_certo, mensagem",
    [
        (Van, {"apelido": "Van 2", "placa": "AAA2A22", "ativa": "on"}, "fornecedor_a_fixo", "fornecedor_a_movel",
         "Van só existe em fornecedor móvel"),
        (Veiculo, {"apelido": "Fusca 2", "placa": "AAA3A33", "capacidade_pets": "2"}, "fornecedor_a_movel",
         "fornecedor_a_fixo", "Veiculo de taxi dog só existe em fornecedor fixo"),
        (AtendimentoRegiao, {"tipo": AtendimentoRegiao.Tipo.TAXI_DOG}, "fornecedor_a_movel", "fornecedor_a_fixo",
         "Taxi dog só existe em fornecedor fixo"),
    ],
)
def test_tela_do_admin_devolve_a_recusa_na_pagina_e_nao_500(
    duas_empresas, equipe_g46, modelo, dados, fornecedor_errado, fornecedor_certo, mensagem
):
    d = duas_empresas
    if modelo is AtendimentoRegiao:
        dados = {**dados, "regiao": str(_bairro(d.regiao).pk)}
    url = reverse(f"admin:fornecedores_{modelo._meta.model_name}_add")
    antes = modelo.objects.count()

    recusa = equipe_g46.post(url, {**dados, "fornecedor": str(getattr(d, fornecedor_errado).pk)})

    assert recusa.status_code == 200  # a página volta com o erro, sem redirect
    assert mensagem in recusa.content.decode()
    assert modelo.objects.count() == antes

    aceite = equipe_g46.post(url, {**dados, "fornecedor": str(getattr(d, fornecedor_certo).pk)})

    assert aceite.status_code == 302, aceite.content.decode()[:2000]
    assert modelo.objects.count() == antes + 1


@pytest.mark.django_db
def test_movel_que_vira_fixo_com_van_e_barrado_na_linha_da_van(duas_empresas, request_de_superuser):
    """A van não se apaga (histórico, `can_delete=False`): o móvel com van não
    vira fixo pelo Admin, e o erro diz por quê na linha da van — a saída é
    manter o tipo (§3.9.2). O `changeform_view` monta o formset com o mesmo
    `form.instance` que o form do Fornecedor preenche com o POST, então o tipo
    novo é o que o inline confere."""
    d = duas_empresas
    fornecedor = d.fornecedor_a_movel
    linha = {"id": str(d.van_a.pk), "apelido": "Van A", "placa": "AAA0A00", "ativa": "on"}

    fornecedor.tipo = Fornecedor.Tipo.FIXO
    barrado = _formset_do_fornecedor(VanInline, request_de_superuser, fornecedor, [linha], iniciais=1)
    assert not barrado.is_valid()
    assert "Van só existe em fornecedor móvel" in barrado.forms[0].non_field_errors()[0]

    fornecedor.tipo = Fornecedor.Tipo.MOVEL
    assert _formset_do_fornecedor(VanInline, request_de_superuser, fornecedor, [linha], iniciais=1).is_valid()
