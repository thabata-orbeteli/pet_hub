"""T-064 — o Admin legível: nomes em português, listas úteis, inlines e o índice
agrupado por assunto. As regras de cada porta do Admin (o form que passa pelo
serviço) têm os testes delas; aqui é o que faz o Admin servir para operar — e o
que falha quando um modelo novo entra no Admin sem isso."""

import datetime
from zoneinfo import ZoneInfo

import pytest
from django.contrib import admin
from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from django.urls import reverse

from agendamentos.models import AgendamentoEvento, AtorTipo, Origem, TipoEvento
from catalogo.admin import ItemCatalogoForm
from catalogo.models import ItemCatalogo, Servico
from fornecedores.models import Fornecedor
from nucleo.admin import GRUPO_SEM_ASSUNTO, GRUPOS_DO_ADMIN, agrupar_por_assunto
from tests.apoio_agenda import criar_agendamento

# O que vem pronto do Django e não é nosso para traduzir ou arrumar.
# As telas do django-q2 (T-021) também: vêm da biblioteca, só entram num grupo.
DO_DJANGO = {"auth.Group", "django_q.Schedule", "django_q.Failure", "django_q.Success", "django_q.OrmQ"}

GRUPOS_ESPERADOS = ["Fornecedores", "Clientes e pets", "Agenda", "Catálogo", "Plataforma", "Worker"]


def _do_projeto(modelo):
    return modelo._meta.label not in DO_DJANGO


def _modelos_no_admin():
    """Os registrados e os que aparecem como inline — o inline mostra o
    `verbose_name_plural` como título da seção."""
    modelos = set()
    for modelo, modeladmin in admin.site._registry.items():
        modelos.add(modelo)
        modelos.update(inline.model for inline in modeladmin.inlines)
    return sorted((m for m in modelos if _do_projeto(m)), key=lambda m: m._meta.label)


@pytest.fixture
def equipe(client, db):
    usuario = get_user_model().objects.create_superuser(username="equipe_admin")
    client.force_login(usuario)
    return client


# ─── O que falha quando um modelo novo entra sem o mínimo ───


@pytest.mark.parametrize("modelo", _modelos_no_admin(), ids=lambda m: m._meta.label)
def test_todo_modelo_do_admin_tem_nome_escrito_em_portugues(modelo):
    """`verbose_name` declarado, nunca o que o Django deriva do nome da classe
    ("regiao", "profissionals", "perfil cliente")."""
    opcoes = modelo._meta
    assert "verbose_name" in opcoes.original_attrs, f"{opcoes.label} sem verbose_name"
    assert "verbose_name_plural" in opcoes.original_attrs, f"{opcoes.label} sem verbose_name_plural"


@pytest.mark.parametrize(
    "modelo",
    [m for m in admin.site._registry if _do_projeto(m)],
    ids=lambda m: m._meta.label,
)
def test_toda_lista_do_admin_tem_colunas_e_filtro_ou_busca(modelo):
    modeladmin = admin.site._registry[modelo]
    assert tuple(modeladmin.list_display) != ("__str__",), f"{modelo._meta.label} sem list_display"
    assert modeladmin.list_filter or modeladmin.search_fields, f"{modelo._meta.label} sem filtro nem busca"


def test_todo_modelo_do_admin_esta_num_grupo_do_indice():
    """O modelo sem grupo cairia em "Outros": escolha o assunto dele em
    `nucleo/admin.py` (`GRUPOS_DO_ADMIN`)."""
    nos_grupos = [rotulo for _, rotulos in GRUPOS_DO_ADMIN for rotulo in rotulos]
    registrados = {modelo._meta.label for modelo in admin.site._registry}
    assert len(nos_grupos) == len(set(nos_grupos)), "modelo em dois grupos"
    assert registrados - set(nos_grupos) == set()
    # E o grupo não guarda nome velho de modelo que saiu do Admin.
    assert set(nos_grupos) - registrados == set()


# ─── O índice por assunto ───


@pytest.mark.django_db
def test_indice_mostra_os_grupos_por_assunto_na_ordem(equipe):
    resposta = equipe.get(reverse("admin:index"))
    assert resposta.status_code == 200
    grupos = [app["name"] for app in resposta.context["app_list"]]
    assert grupos == GRUPOS_ESPERADOS
    # A barra lateral usa a mesma lista.
    assert [app["name"] for app in resposta.context["available_apps"]] == GRUPOS_ESPERADOS
    conteudo = resposta.content.decode()
    assert "Regiões" in conteudo and "Tutores" in conteudo


@pytest.mark.django_db
def test_pagina_de_um_app_continua_a_do_django(equipe):
    """Controle: só o índice e a barra lateral mudam."""
    resposta = equipe.get(reverse("admin:app_list", args=["contas"]))
    assert resposta.status_code == 200
    assert [app["app_label"] for app in resposta.context["app_list"]] == ["contas"]


def _app(rotulo_do_app, *modelos):
    return {
        "app_label": rotulo_do_app,
        "models": [{"model": m, "name": str(m._meta.verbose_name_plural)} for m in modelos],
    }


def test_grupo_sem_modelo_visivel_some_e_modelo_sem_grupo_vai_para_outros():
    class SemGrupo:
        class _meta:
            label = "teste.SemGrupo"
            verbose_name_plural = "sem grupo"

    lista = [_app("fornecedores", Fornecedor), _app("teste", SemGrupo)]
    grupos = agrupar_por_assunto(lista)
    assert [g["name"] for g in grupos] == ["Fornecedores", GRUPO_SEM_ASSUNTO]
    assert [m["model"] for m in grupos[0]["models"]] == [Fornecedor]
    # O grupo não tem página própria: o link não pode marcar todo caminho do Admin como "atual".
    assert grupos[0]["app_url"].startswith("#")


# ─── As listas abrem (select_related, filtro e busca com nomes que existem) ───


@pytest.mark.django_db
@pytest.mark.parametrize("modelo", list(admin.site._registry), ids=lambda m: m._meta.label)
def test_toda_lista_do_admin_abre_com_busca(equipe, agenda, modelo):
    opcoes = modelo._meta
    url = reverse(f"admin:{opcoes.app_label}_{opcoes.model_name}_changelist")
    assert equipe.get(url).status_code == 200
    if admin.site._registry[modelo].search_fields:
        assert equipe.get(url, {"q": "a"}).status_code == 200


# ─── Os inlines ───


@pytest.mark.django_db
def test_fornecedor_mostra_o_catalogo_na_mesma_pagina(equipe, agenda):
    servico = Servico.objects.get(slug="banho")
    ItemCatalogo.objects.create(fornecedor=agenda.fornecedor_a_fixo, servico=servico)
    resposta = equipe.get(reverse("admin:fornecedores_fornecedor_change", args=[agenda.fornecedor_a_fixo.pk]))
    assert resposta.status_code == 200
    titulos = [f.opts.verbose_name_plural for f in resposta.context["inline_admin_formsets"]]
    assert {"vans", "profissionais", "regiões atendidas", "itens de catálogo"} <= set(titulos)
    catalogo = next(f for f in resposta.context["inline_admin_formsets"] if f.opts.model is ItemCatalogo)
    assert [form.instance.servico for form in catalogo.formset.forms] == [servico]


@pytest.mark.django_db
def test_ancora_no_catalogo_do_fornecedor_novo_e_recusada_com_mensagem(db):
    """No inline da página de criar fornecedor ainda não há item que sirva de
    âncora — a regra recusa no campo, em vez de 500 (filtro com instância não salva)."""
    novo = Fornecedor(nome="Novo", tipo=Fornecedor.Tipo.FIXO)
    banho, tosa = Servico.objects.get(slug="banho"), Servico.objects.exclude(slug="banho").first()
    form = ItemCatalogoForm(data={"servico": tosa.pk, "incluido_em": banho.pk, "ativo": True})
    form.is_valid()
    form.cleaned_data["fornecedor"] = novo
    with pytest.raises(ValidationError) as erro:
        form.clean()
    assert "Salve o fornecedor" in str(erro.value)


def _evento(agendamento, tipo, **campos):
    return AgendamentoEvento.objects.create(
        agendamento=agendamento, tipo=tipo, ator_tipo=AtorTipo.CLIENTE, origem=Origem.CLIENTE, **campos
    )


@pytest.mark.django_db
def test_reserva_mostra_os_atendimentos_e_os_eventos(equipe, agenda):
    inicio = datetime.datetime(2026, 9, 21, 13, tzinfo=datetime.UTC)
    agendamento = criar_agendamento(
        agenda, inicio, inicio + datetime.timedelta(hours=1), profissional=agenda.profissional_a
    )
    evento = _evento(agendamento, TipoEvento.CRIADO, para_status=agendamento.status)

    resposta = equipe.get(reverse("admin:agendamentos_reserva_change", args=[agenda.reserva_a_fixo.pk]))
    assert resposta.status_code == 200
    atendimentos = resposta.context["inline_admin_formsets"][0]
    assert [form.instance for form in atendimentos.formset.forms] == [agendamento]
    conteudo = resposta.content.decode()
    # O evento na hora de São Paulo, nunca em UTC, com o pet, o status e quem fez.
    hora_local = evento.criado_em.astimezone(ZoneInfo("America/Sao_Paulo")).strftime("%d/%m/%Y %H:%M")
    assert f"{hora_local} · Thor · Criado (Aguardando pagamento) · Cliente / Cliente" in conteudo
    # Só leitura: nada de adicionar ou apagar atendimento por aqui.
    assert not atendimentos.has_add_permission
    assert not atendimentos.has_delete_permission


@pytest.mark.django_db
def test_reserva_sem_evento_mostra_traco(equipe, agenda):
    resposta = equipe.get(reverse("admin:agendamentos_reserva_change", args=[agenda.reserva_b_fixo.pk]))
    assert resposta.status_code == 200
    conteudo = resposta.content.decode()
    assert "Eventos dos atendimentos" in conteudo
    assert '<div class="readonly">—</div>' in conteudo


@pytest.mark.django_db
def test_atendimento_mostra_o_historico_so_para_leitura(equipe, agenda):
    inicio = datetime.datetime(2026, 9, 21, 13, tzinfo=datetime.UTC)
    agendamento = criar_agendamento(
        agenda, inicio, inicio + datetime.timedelta(hours=1), profissional=agenda.profissional_a
    )
    evento = _evento(agendamento, TipoEvento.CRIADO, para_status=agendamento.status)

    resposta = equipe.get(reverse("admin:agendamentos_agendamento_change", args=[agendamento.pk]))
    assert resposta.status_code == 200
    historico = next(
        f for f in resposta.context["inline_admin_formsets"] if f.opts.model is AgendamentoEvento
    )
    assert [form.instance for form in historico.formset.forms] == [evento]
    assert not historico.has_add_permission
    assert not historico.has_change_permission
    assert not historico.has_delete_permission
