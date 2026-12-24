"""T-074 — custos da plataforma no back-office.

`docs/arch/modelagem-dados.md` §3.9.7 · `docs/arch/telas.md` §17.11.19 item 25 · mock
`painel-equipe.html` P22–P26. O "Pronto quando" da tarefa:

- sem a permissão → 403, inclusive para outra pessoa da equipe (superusuário sem a
  permissão dada a ela);
- um pet shop nunca lê essa tabela (nenhuma FK chega a `Empresa`/`Fornecedor`, nenhum
  manager com dono, dono e `OPERADOR` levam 403, e só as views do back-office
  importam o serviço);
- a regra de trechos de valor é a mesma da T-036: editar um trecho não altera meses
  anteriores nem apaga mudança posterior; encerrar remove só as mudanças posteriores.

O relógio é o da fixture `relogio`: 16/09/2026 — o mês aberto é setembro de 2026.
"""

import ast
import datetime
import pathlib

import pytest
from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group, Permission
from django.db import IntegrityError, transaction
from django.urls import reverse

from contas.acesso import ve_custos_da_plataforma
from financeiro.models import (
    CategoriaCustoPlataforma,
    CustoPlataforma,
    TrechoCustoPlataforma,
)
from financeiro.services import custos_plataforma as s
from financeiro.services.custos import PedeConfirmacao, RespostasFaltando
from nucleo.managers import QuerySetComDono

INFRA = CategoriaCustoPlataforma.INFRAESTRUTURA
JURIDICO = CategoriaCustoPlataforma.JURIDICO


def m(ano, mes):
    return datetime.date(ano, mes, 1)


JUN, JUL, AGO, SET, OUT, NOV, DEZ = (m(2026, n) for n in range(6, 13))


def dados(
    descricao="Render", valor=4000, frequencia="MENSAL", mes=SET, categoria=INFRA
):
    return s.DadosDoCustoPlataforma(descricao, valor, frequencia, mes, categoria)


def _permissao():
    return Permission.objects.get(
        content_type__app_label="financeiro", codename="ver_custos_da_plataforma"
    )


SENHA_DA_EQUIPE = "coelho-atento-31"


@pytest.fixture
def dona(db):
    usuario = get_user_model().objects.create_user(
        username="dona@pethub.test", password=SENHA_DA_EQUIPE, is_staff=True, is_superuser=True
    )
    usuario.user_permissions.add(_permissao())
    return usuario


@pytest.fixture
def outra_da_equipe(db):
    return get_user_model().objects.create_user(
        username="equipe@pethub.test", password=SENHA_DA_EQUIPE, is_staff=True, is_superuser=True
    )


def _rotas(custo):
    return [
        ("equipe_custos", ()),
        ("equipe_custo_novo", ()),
        ("equipe_custo_editar", (custo.uuid,)),
        ("equipe_custo_parar", (custo.uuid,)),
        ("equipe_custo_apagar", (custo.uuid,)),
    ]


# ─── Permissão ───


def test_outra_pessoa_da_equipe_leva_403_com_o_aviso_sem_numero(
    client, relogio, outra_da_equipe
):
    """P26 — o superusuário sem a permissão: 403 em toda rota, GET e POST, com o
    aviso e sem nenhum valor; nada muda no banco."""
    custo = s.criar(dados(valor=123456))
    client.force_login(outra_da_equipe)
    for nome, args in _rotas(custo):
        resposta = client.get(reverse(nome, args=args))
        assert resposta.status_code == 403, nome
        html = resposta.content.decode()
        assert "ver custos da plataforma" in html
        assert "1.234,56" not in html and "Render" not in html
        resposta = client.post(
            reverse(nome, args=args),
            {
                "descricao": "x",
                "valor": "10",
                "frequencia": "AVULSO",
                "mes": "2026-09",
                "categoria": INFRA,
                "confirmado": "sim",
            },
        )
        assert resposta.status_code in (403, 405), nome
    assert CustoPlataforma.objects.count() == 1
    assert CustoPlataforma.objects.get().trechos.count() == 1


def test_a_aba_so_aparece_para_quem_tem_a_permissao(
    client, relogio, dona, outra_da_equipe
):
    """P22/P26 — o resto do back-office continua igual para toda a equipe."""
    client.force_login(outra_da_equipe)
    html = client.get(reverse("equipe")).content.decode()
    assert 'data-aba="custos"' not in html
    client.force_login(dona)
    html = client.get(reverse("equipe")).content.decode()
    assert 'data-aba="custos"' in html


def test_permissao_vem_da_pessoa_ou_do_grupo_e_so_no_back_office(db):
    """O superusuário não herda a permissão; dada por grupo vale; sem superusuário
    (fora do back-office) não vale, nem com a permissão; conta inativa não vale."""
    Usuario = get_user_model()
    sem = Usuario.objects.create_user(username="a", is_superuser=True)
    assert sem.has_perm("financeiro.ver_custos_da_plataforma")  # o Django diria sim…
    assert not ve_custos_da_plataforma(sem)  # …a tela não.

    grupo = Group.objects.create(name="Donas")
    grupo.permissions.add(_permissao())
    por_grupo = Usuario.objects.create_user(username="b", is_superuser=True)
    por_grupo.groups.add(grupo)
    assert ve_custos_da_plataforma(por_grupo)

    comum = Usuario.objects.create_user(username="c")
    comum.user_permissions.add(_permissao())
    assert not ve_custos_da_plataforma(comum)

    inativa = Usuario.objects.create_user(
        username="d", is_superuser=True, is_active=False
    )
    inativa.user_permissions.add(_permissao())
    assert not ve_custos_da_plataforma(inativa)


def test_dono_operador_e_tutor_levam_403(client, relogio, agenda):
    custo = s.criar(dados())
    for usuario in (
        agenda.membro_dono_a.user,
        agenda.membro_operador_a_fixo.user,
        agenda.cliente.user,
    ):
        client.force_login(usuario)
        for nome, args in _rotas(custo):
            resposta = client.get(reverse(nome, args=args))
            assert resposta.status_code == 403, (usuario, nome)
            assert "Render" not in resposta.content.decode()


def test_sem_login_vai_para_a_entrada(client, relogio, db):
    resposta = client.get(reverse("equipe_custos"))
    assert resposta.status_code == 302


# ─── Um pet shop nunca lê essa tabela ───


def test_a_tabela_nao_alcanca_empresa_nem_fornecedor():
    """§3.9.7 item 1 — isolamento pelo modelo: nenhuma FK chega a um dono, e o manager
    não é o de dado de fornecedor (nenhum `.para(membro)` alcança a tabela)."""
    for modelo in (CustoPlataforma, TrechoCustoPlataforma):
        alvos = {
            f.related_model._meta.label
            for f in modelo._meta.get_fields()
            if f.is_relation and f.related_model
        }
        assert alvos <= {
            "financeiro.CustoPlataforma",
            "financeiro.TrechoCustoPlataforma",
        }, alvos
        assert not isinstance(modelo.objects.all(), QuerySetComDono)
        assert not hasattr(modelo.objects, "para")


RAIZ = pathlib.Path(__file__).resolve().parent.parent
PODEM_IMPORTAR = {
    "financeiro/models.py",
    "financeiro/services/custos_plataforma.py",
    "financeiro/views_plataforma.py",
    "financeiro/migrations/0002_custos_da_plataforma.py",
    "nucleo/management/commands/seed_demo.py",
}


def _importa_os_custos_da_plataforma(arvore):
    for no in ast.walk(arvore):
        if isinstance(no, ast.ImportFrom):
            nomes = {a.name for a in no.names}
            if (no.module or "").endswith("custos_plataforma"):
                return True
            if (
                no.module
                and no.module.endswith("services")
                and "custos_plataforma" in nomes
            ):
                return True
            if nomes & {"CustoPlataforma", "TrechoCustoPlataforma"}:
                return True
        if isinstance(no, ast.Import) and any(
            a.name.endswith("custos_plataforma") for a in no.names
        ):
            return True
    return False


def test_so_o_back_office_importa_os_custos_da_plataforma():
    """Cerca: nenhuma tela ou serviço de fornecedor importa o modelo ou o serviço —
    só as views do back-office, o seed e o próprio app."""
    fora = []
    for arquivo in RAIZ.rglob("*.py"):
        relativo = arquivo.relative_to(RAIZ).as_posix()
        if relativo.startswith((".venv/", "tests/", "node_modules/")):
            continue
        if _importa_os_custos_da_plataforma(
            ast.parse(arquivo.read_text(encoding="utf-8"))
        ):
            fora.append(relativo)
    assert set(fora) <= PODEM_IMPORTAR, sorted(set(fora) - PODEM_IMPORTAR)


def test_nao_ha_admin_da_tabela():
    from django.contrib import admin

    assert CustoPlataforma not in admin.site._registry
    assert TrechoCustoPlataforma not in admin.site._registry


# ─── A regra de trechos de valor (a mesma da T-036) ───


def test_editar_um_trecho_nao_altera_meses_anteriores(relogio, db):
    custo = s.criar(dados(mes=JUL), confirmado=True)
    s.editar_mensal(custo, dados(valor=9000, mes=OUT))
    assert [s.valor_no_mes(custo, mes) for mes in (JUL, AGO, SET, OUT, NOV)] == [
        4000,
        4000,
        4000,
        9000,
        9000,
    ]


def test_editar_um_mes_passado_vale_ate_a_proxima_mudanca_e_nao_a_apaga(relogio, db):
    custo = s.criar(dados(mes=JUN), confirmado=True)
    s.editar_mensal(custo, dados(valor=9000, mes=OUT))
    with pytest.raises(PedeConfirmacao) as e:
        s.editar_mensal(custo, dados(valor=5000, mes=AGO))
    assert e.value.meses == [AGO]  # setembro é o mês aberto; não pede.
    s.editar_mensal(custo, dados(valor=5000, mes=AGO), confirmado=True)
    assert [s.valor_no_mes(custo, mes) for mes in (JUN, JUL, AGO, SET, OUT, NOV)] == [
        4000,
        4000,
        5000,
        5000,
        9000,
        9000,
    ]


def test_encerrar_remove_so_as_mudancas_posteriores(relogio, db):
    custo = s.criar(dados(mes=JUN), confirmado=True)
    s.editar_mensal(custo, dados(valor=5000, mes=AGO), confirmado=True)
    s.editar_mensal(custo, dados(valor=9000, mes=DEZ))
    with pytest.raises(PedeConfirmacao):
        s.parar_de_repetir(custo, OUT)  # sempre pede confirmação
    s.parar_de_repetir(custo, OUT, confirmado=True)
    custo.refresh_from_db()
    assert custo.mes_encerramento == OUT
    assert sorted(t.mes_inicio for t in custo.trechos.all()) == [JUN, AGO]
    assert [s.valor_no_mes(custo, mes) for mes in (JUN, JUL, AGO, SET, OUT, DEZ)] == [
        4000,
        4000,
        5000,
        5000,
        None,
        None,
    ]


def test_parar_num_mes_passado_lista_os_meses_que_perdem_o_custo(relogio, db):
    custo = s.criar(dados(mes=JUN), confirmado=True)
    with pytest.raises(PedeConfirmacao) as e:
        s.parar_de_repetir(custo, JUL)
    assert e.value.meses == [JUL, AGO]
    with pytest.raises(RespostasFaltando):
        s.parar_de_repetir(custo, m(2026, 5), confirmado=True)


def test_sem_limite_inferior_e_o_passado_pede_confirmacao(relogio, db):
    """O domínio de antes do lançamento é custo da Pet Hub (§3.9.7 item 2)."""
    with pytest.raises(PedeConfirmacao) as e:
        s.criar(dados(mes=m(2025, 11), frequencia="AVULSO", descricao="Domínio"))
    assert e.value.meses == [m(2025, 11)]
    assert not CustoPlataforma.objects.exists()
    s.criar(
        dados(mes=m(2025, 11), frequencia="AVULSO", descricao="Domínio"),
        confirmado=True,
    )
    assert CustoPlataforma.objects.count() == 1


def test_mes_aberto_e_futuro_nao_pedem_confirmacao(relogio, db):
    s.criar(dados(mes=SET))
    s.criar(dados(mes=NOV, frequencia="AVULSO", descricao="INPI"))
    assert CustoPlataforma.objects.count() == 2


def test_avulso_vale_no_mes_dele_edita_e_apaga(relogio, db):
    custo = s.criar(
        dados(
            frequencia="AVULSO",
            mes=OUT,
            valor=80000,
            categoria=JURIDICO,
            descricao="Advogado",
        )
    )
    assert [s.valor_no_mes(custo, mes) for mes in (SET, OUT, NOV)] == [
        None,
        80000,
        None,
    ]
    s.editar_avulso(
        custo,
        dados(
            frequencia=None,
            mes=NOV,
            valor=90000,
            categoria=JURIDICO,
            descricao="Advogado",
        ),
    )
    assert [s.valor_no_mes(custo, mes) for mes in (OUT, NOV)] == [None, 90000]
    with pytest.raises(PedeConfirmacao) as e:
        s.editar_avulso(
            custo,
            dados(
                frequencia=None,
                mes=AGO,
                valor=90000,
                categoria=JURIDICO,
                descricao="Advogado",
            ),
        )
    assert e.value.meses == [AGO]
    with pytest.raises(PedeConfirmacao):
        s.apagar_avulso(custo)
    s.apagar_avulso(custo, confirmado=True)
    assert (
        not CustoPlataforma.objects.exists()
        and not TrechoCustoPlataforma.objects.exists()
    )


def test_categoria_obrigatoria_e_respostas_faltando(relogio, db):
    """P23 — a categoria não tem padrão; cada resposta que falta volta marcada."""
    with pytest.raises(RespostasFaltando) as e:
        s.criar(s.DadosDoCustoPlataforma(descricao="  ", valor_centavos=0))
    assert set(e.value.erros) == {
        "descricao",
        "valor",
        "categoria",
        "frequencia",
        "mes",
    }
    assert e.value.erros["categoria"] == "Escolha uma categoria."
    with pytest.raises(RespostasFaltando) as e:
        s.criar(dados(categoria="OUTRO"))
    assert set(e.value.erros) == {"categoria"}


def test_banco_recusa_o_que_o_servico_nunca_grava(relogio, db):
    """§4.19 — CHECK: categoria fora da lista, valor zero, mês fora do dia 1,
    encerramento no avulso."""
    custo = s.criar(dados())
    casos = [
        lambda: CustoPlataforma.objects.create(
            descricao="x", categoria="OUTRO", frequencia="MENSAL"
        ),
        lambda: CustoPlataforma.objects.create(
            descricao="x", categoria=INFRA, frequencia="AVULSO", mes_encerramento=OUT
        ),
        lambda: TrechoCustoPlataforma.objects.create(
            custo=custo, mes_inicio=OUT, valor_centavos=0
        ),
        lambda: TrechoCustoPlataforma.objects.create(
            custo=custo, mes_inicio=datetime.date(2026, 10, 2), valor_centavos=1
        ),
        lambda: TrechoCustoPlataforma.objects.create(
            custo=custo, mes_inicio=SET, valor_centavos=1
        ),
    ]
    for caso in casos:
        with pytest.raises(IntegrityError), transaction.atomic():
            caso()


# ─── Total do mês e acumulado ───


def test_total_do_mes_e_acumulado_desde_o_primeiro_custo(relogio, db):
    s.criar(dados(mes=JUL, valor=4000), confirmado=True)
    s.criar(
        dados(
            mes=AGO,
            valor=150000,
            frequencia="AVULSO",
            categoria=JURIDICO,
            descricao="Advogado",
        ),
        confirmado=True,
    )
    r = s.resumo(SET)
    assert r.total_do_mes == 4000
    assert r.acumulado == 4000 * 3 + 150000  # jul, ago, set + o advogado
    assert r.desde == JUL
    assert s.resumo(JUN).acumulado == 0 and s.resumo(JUN).total_do_mes == 0


def test_lista_agrupa_por_categoria_e_filtra(relogio, db):
    s.criar(dados(descricao="Render", valor=3900))
    s.criar(
        dados(
            descricao="Advogado", valor=150000, frequencia="AVULSO", categoria=JURIDICO
        )
    )
    grupos = s.lista_do_mes(SET)
    assert [(g.titulo, g.total) for g in grupos] == [
        ("Infraestrutura", 3900),
        ("Jurídico", 150000),
    ]
    assert grupos[1].linhas[0].frequencia == "Só em setembro"
    assert [g.titulo for g in s.lista_do_mes(SET, JURIDICO)] == ["Jurídico"]
    assert s.lista_do_mes(OUT, JURIDICO) == []


# ─── As telas ───


def test_dona_ve_a_lista_com_totais_e_a_receita_sem_numero(client, relogio, dona):
    s.criar(
        dados(descricao="Render · servidor e banco", valor=3900, mes=JUL),
        confirmado=True,
    )
    client.force_login(dona)
    resposta = client.get(reverse("equipe_custos"))
    assert resposta.status_code == 200
    html = resposta.content.decode()
    assert "Render · servidor e banco" in html
    assert "data-total-do-mes" in html and "data-acumulado" in html
    assert "julho de 2026 a setembro de 2026" in html
    assert "Começa com a comissão, no step 2." in html
    assert "R$ 0" not in html


def test_mes_sem_custo_some_com_os_totais(client, relogio, dona):
    """P25 — sem custo no mês os totais somem; antes do primeiro, a frase própria."""
    client.force_login(dona)
    html = client.get(reverse("equipe_custos")).content.decode()
    assert "Nenhum custo lançado ainda." in html and "data-total-do-mes" not in html
    s.criar(dados(frequencia="AVULSO", mes=OUT))
    html = client.get(reverse("equipe_custos")).content.decode()
    assert "Nenhum custo lançado em setembro." in html and "data-acumulado" not in html


def test_adicionar_pela_tela_com_confirmacao_no_passado(client, relogio, dona):
    client.force_login(dona)
    url = reverse("equipe_custo_novo")
    post = {
        "descricao": "Domínio",
        "valor": "40",
        "frequencia": "AVULSO",
        "mes": "2026-08",
        "mes_da_lista": "2026-09",
    }
    resposta = client.post(url, post)
    assert "Escolha uma categoria." in resposta.content.decode()
    post["categoria"] = INFRA
    resposta = client.post(url, post)
    assert "Isso muda o resultado de agosto." in resposta.content.decode()
    assert not CustoPlataforma.objects.exists()
    resposta = client.post(url, {**post, "confirmado": "sim"})
    assert resposta.status_code == 302
    custo = CustoPlataforma.objects.get()
    assert s.valor_no_mes(custo, AGO) == 4000


def test_editar_parar_e_apagar_pela_tela(client, relogio, dona):
    mensal = s.criar(dados(descricao="Claude", valor=10300, mes=JUL), confirmado=True)
    avulso = s.criar(
        dados(
            descricao="INPI",
            valor=14200,
            frequencia="AVULSO",
            mes=SET,
            categoria=CategoriaCustoPlataforma.MARCA,
        )
    )
    client.force_login(dona)

    resposta = client.get(
        reverse("equipe_custo_editar", args=[mensal.uuid]) + "?mes=2026-09"
    )
    assert "Todo mês, desde julho de 2026" in resposta.content.decode()
    resposta = client.post(
        reverse("equipe_custo_editar", args=[mensal.uuid]),
        {
            "descricao": "Claude",
            "valor": "110",
            "mes": "2026-10",
            "categoria": CategoriaCustoPlataforma.SERVICOS,
            "mes_da_lista": "2026-09",
        },
    )
    assert resposta.status_code == 302
    mensal.refresh_from_db()
    assert mensal.categoria == CategoriaCustoPlataforma.SERVICOS
    assert [s.valor_no_mes(mensal, mes) for mes in (SET, OUT)] == [10300, 11000]

    resposta = client.post(
        reverse("equipe_custo_parar", args=[mensal.uuid]),
        {"a_partir_de": "2026-10", "mes_da_lista": "2026-09", "confirmado": "sim"},
    )
    assert resposta.status_code == 302
    mensal.refresh_from_db()
    assert mensal.mes_encerramento == OUT and s.valor_no_mes(mensal, OUT) is None

    resposta = client.post(
        reverse("equipe_custo_apagar", args=[avulso.uuid]), {"confirmado": "sim"}
    )
    assert resposta.status_code == 302
    assert not CustoPlataforma.objects.filter(pk=avulso.pk).exists()
    # O mensal não se apaga; o avulso não para de repetir.
    assert (
        client.get(reverse("equipe_custo_apagar", args=[mensal.uuid])).status_code
        == 404
    )


# ─── O Admin não vira atalho para a permissão ───


def _form_do_usuario(client, usuario, **mudar):
    """O POST do formulário de mudança do usuário no Admin, com os campos de hoje."""
    post = {
        "username": usuario.username,
        "email": usuario.email,
        "first_name": "",
        "last_name": "",
        "is_active": "on",
        "is_staff": "on",
        "is_superuser": "on",
        "last_login_0": "",
        "last_login_1": "",
        "date_joined_0": "2026-09-01",
        "date_joined_1": "09:00:00",
        "groups": [str(g) for g in usuario.groups.values_list("pk", flat=True)],
        "user_permissions": [
            str(p) for p in usuario.user_permissions.values_list("pk", flat=True)
        ],
        "perfil_cliente-TOTAL_FORMS": "0",
        "perfil_cliente-INITIAL_FORMS": "0",
        "senha_de_quem_salva": SENHA_DA_EQUIPE,
        "_save": "Salvar",
    }
    post.update(mudar)
    resposta = client.post(reverse("admin:contas_usuario_change", args=[usuario.pk]), post)
    assert resposta.status_code == 302, resposta.content.decode()[:2000]  # salvou de verdade
    return resposta


def test_outra_pessoa_da_equipe_nao_se_da_a_permissao_no_admin(
    client, relogio, dona, outra_da_equipe
):
    """Revisão de segurança da T-074: toda a equipe é superusuário e entra no Admin.
    Marcar a permissão na própria conta, entrar num grupo que a tem ou tirá-la da
    dona não muda nada."""
    client.force_login(outra_da_equipe)
    _form_do_usuario(client, outra_da_equipe, user_permissions=[str(_permissao().pk)])
    outra_da_equipe.refresh_from_db()
    assert not ve_custos_da_plataforma(outra_da_equipe)

    grupo = Group.objects.create(name="Donas")
    grupo.permissions.add(_permissao())
    _form_do_usuario(client, outra_da_equipe, groups=[str(grupo.pk)])
    assert not ve_custos_da_plataforma(
        get_user_model().objects.get(pk=outra_da_equipe.pk)
    )

    _form_do_usuario(client, dona, user_permissions=[])
    assert ve_custos_da_plataforma(get_user_model().objects.get(pk=dona.pk))

    vazio = Group.objects.create(name="Equipe")
    resposta = client.post(
        reverse("admin:auth_group_change", args=[vazio.pk]),
        {"name": "Equipe", "permissions": [str(_permissao().pk)], "_save": "Salvar"},
    )
    assert resposta.status_code == 302
    assert not vazio.permissions.exists()


def test_a_dona_da_e_tira_e_ninguem_tendo_o_primeiro_superusuario_da(
    client, relogio, outra_da_equipe
):
    """Em produção a dona recebe a permissão no Admin: enquanto ninguém a tem, o
    primeiro superusuário a dá; depois, só quem a tem."""
    Usuario = get_user_model()
    dona = Usuario.objects.create_user(
        username="dona2@pethub.test", password=SENHA_DA_EQUIPE, is_staff=True, is_superuser=True
    )
    client.force_login(outra_da_equipe)
    _form_do_usuario(client, dona, user_permissions=[str(_permissao().pk)])
    assert ve_custos_da_plataforma(Usuario.objects.get(pk=dona.pk))

    client.force_login(dona)
    _form_do_usuario(client, outra_da_equipe, user_permissions=[str(_permissao().pk)])
    assert ve_custos_da_plataforma(Usuario.objects.get(pk=outra_da_equipe.pk))
