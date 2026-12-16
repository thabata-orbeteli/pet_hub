"""T-075 — a navegação do painel e a troca de papel (`docs/arch/telas.md` §17.11.19 G,
itens 29–32 · `docs/arch/seguranca-lgpd.md` §16.2 · `painel-navegacao.html` N1–N10).

Duas coisas separadas, e os testes provam as duas:
- **o que o menu mostra** (`fornecedores/menu_do_painel.py`) — o operador vê só agenda,
  (com a fila, que é a própria agenda) e taxi dog; o dono vê o resto; a troca *"Meus pets · Meu pet shop"* só para quem
  é dono e tutor;
- **quem entra** — o 403 de cada tela do dono, inclusive em **toda porta `POST`** (A83:
  até aqui os testes só faziam `GET`), e o isolamento A×B no `POST` do roteiro com a
  `linha` de outra empresa. Tirar o item do menu sem o 403 seria segurança pela
  aparência.
"""

import datetime
import re

import pytest
from django.contrib.auth import get_user_model
from django.test import RequestFactory, override_settings
from django.urls import resolve, reverse

from agendamentos.models import DiaSemana, FechamentoAgenda, PadraoParadaMovel, ViagemTaxiDog
from agendamentos.services.vagas_e_horarios import salvar_linha_do_roteiro
from catalogo.models import PrecoServico
from contas.models import Membro, PerfilCliente
from financeiro.models import CustoFornecedor
from fornecedores.menu_do_painel import item_da_tela, montar_menu
from fornecedores.models import Empresa, Fornecedor
from tests.apoio_catalogo import catalogo_minimo
from tests.apoio_celular import celular_unico

# As telas que são só do dono (§16.2): o operador leva 403 em cada uma.
TELAS_DO_DONO = [
    "vagas_e_horarios",
    "catalogo_servicos",
    "catalogo_tabela",
    "catalogo_o_que_atendo",
    "catalogo_onde_atende",
    "resultado_do_mes",
    "relatorio",
    "custos",
    "custo_novo",
    "minha_confiabilidade",
    "fechar_o_dia",
    "dados_do_pet_shop",
    "configuracoes",
    "painel_chave_pix",
    "taxi_dog",
]

# A83 — as portas POST das telas do dono: vagas e horários, catálogo, "Onde atende" e,
# já que o molde é o mesmo, custos, fechar o dia, dados e configurações.
PORTAS_POST_DO_DONO = [
    "vagas_salvar_roteiro",
    "vagas_salvar_vaga",
    "horarios_salvar_loja",
    "horarios_fechar",
    "catalogo_servicos",
    "catalogo_tabela",
    "catalogo_o_que_atendo",
    "catalogo_onde_atende",
    "custo_novo",
    "fechar_o_dia",
    "dados_empresa",
    "dados_endereco",
    "dados_pessoa_nova",
    "dados_van_nova",
    "dados_login_novo",
    "configuracoes",
    "painel_chave_pix",
    "taxi_dog_nova_viagem",
]


def _html(resposta):
    return resposta.content.decode()


def _itens(html, menu):
    """As chaves dos itens de um dos menus (`lateral` ou `barra`), na ordem."""
    bloco = re.search(rf'<nav[^>]*data-menu="{menu}".*?</nav>', html, re.S).group(0)
    bloco = bloco.split("<details")[0]  # o "Mais" da barra tem os itens dele
    return re.findall(r'data-item="([a-z_]+)"', bloco)


def _menu(usuario, url_name="agenda_do_dia"):
    request = RequestFactory().get(reverse(url_name))
    request.user = usuario
    request.resolver_match = resolve(reverse(url_name))
    return montar_menu(request)


def _so_movel(nome="Móvel Só"):
    """Uma empresa só com um Pet Móvel e o dono dela."""
    empresa = Empresa.objects.create(razao_social=f"{nome} Ltda", cnpj="33333333000133")
    fornecedor = Fornecedor.objects.create(
        status=Fornecedor.Status.APROVADO,
        empresa=empresa,
        nome=nome,
        tipo=Fornecedor.Tipo.MOVEL,
        endereco_cep="09000000",
        endereco_logradouro="Rua Teste",
        endereco_numero="1",
        duracao_vaga_minutos=60,
    )
    dono = get_user_model().objects.create_user(username="dono_movel_so")
    Membro.objects.create(user=dono, empresa=empresa, papel=Membro.Papel.DONO)
    return fornecedor, dono


def _com_taxi_dog(fornecedor):
    Fornecedor.objects.filter(pk=fornecedor.pk).update(
        taxi_dog_modo=Fornecedor.TaxiDogModo.INCLUSO, deslocamento_medio_minutos=20
    )


def _com_catalogo(fornecedor):
    """Uma célula vendável — a mesma regra da busca (`tem_catalogo`)."""
    catalogo_minimo(fornecedor)


def _o_que_a_porta_grava():
    """Tudo o que alguma das portas da lista grava: o roteiro, o catálogo, os custos, os
    logins da equipe, a viagem do taxi dog, o fechamento e os dados da empresa e das
    unidades (chave Pix e endereço, com as mudanças pendentes)."""
    return (
        PadraoParadaMovel.objects.count(),
        PrecoServico.objects.count(),
        CustoFornecedor.objects.count(),
        Membro.objects.count(),
        get_user_model().objects.count(),
        ViagemTaxiDog.objects.count(),
        FechamentoAgenda.objects.count(),
        list(Empresa.objects.order_by("id").values()),
        list(Fornecedor.objects.order_by("id").values()),
    )


# ═══════════════════════ O que o menu mostra ═══════════════════════


@pytest.mark.django_db
def test_operador_ve_so_a_agenda_sem_taxi_dog(client, duas_empresas):
    """N4, N10 — o Pet Shop sem taxi dog: a barra tem só a Agenda (a fila do dia é a
    própria agenda — sem item "Fila", 15/12/2026), e nenhum endereço do dono aparece."""
    client.force_login(duas_empresas.membro_operador_a_fixo.user)

    html = _html(client.get(reverse("agenda_do_dia")))

    assert _itens(html, "lateral") == ["agenda"]
    assert _itens(html, "barra") == ["agenda"]
    for tela in TELAS_DO_DONO:
        assert f'href="{reverse(tela)}"' not in html, tela
    assert "data-mais" not in html  # N4: sem "Mais"


@pytest.mark.django_db
def test_operador_do_pet_shop_com_taxi_dog_ve_o_taxi_dog_do_motorista(client, duas_empresas):
    """N4, N7 — o Taxi dog do operador é a tela do motorista (T-031), não a montagem."""
    _com_taxi_dog(duas_empresas.fornecedor_a_fixo)
    client.force_login(duas_empresas.membro_operador_a_fixo.user)

    html = _html(client.get(reverse("agenda_do_dia")))

    assert _itens(html, "barra") == ["agenda", "taxi_dog"]
    assert f'href="{reverse("motorista")}"' in html
    assert f'href="{reverse("taxi_dog")}"' not in html


@pytest.mark.django_db
def test_operador_sai_pelo_cabecalho_no_celular(client, duas_empresas):
    """N4 — sem "Mais", o "Sair" do operador fica no cabeçalho do celular."""
    client.force_login(duas_empresas.membro_operador_a_fixo.user)

    html = _html(client.get(reverse("agenda_do_dia")))
    cabecalho = re.search(r"<header.*?</header>", html, re.S).group(0)

    assert 'action="/sair/"' in cabecalho


@pytest.mark.django_db
def test_dono_do_pet_movel_tem_o_menu_inteiro(client, relogio):
    """Item 29, N1, N2, N6 — Agenda do dia · Vagas · Catálogo · Resultado · Custos ·
    Confiabilidade · Dados (sem "Fila": é a própria agenda); a barra do celular tem
    Agenda e Vagas, e o resto vai para o "Mais"."""
    _fornecedor, dono = _so_movel()
    client.force_login(dono)

    html = _html(client.get(reverse("agenda_do_dia")))

    esperado = ["agenda", "vagas", "catalogo", "resultado", "custos", "confiabilidade", "dados"]
    assert _itens(html, "lateral") == esperado
    assert _itens(html, "barra") == esperado[:2]
    mais = re.search(r'<nav aria-label="Mais itens do painel".*?</nav>', html, re.S).group(0)
    assert re.findall(r'data-item="([a-z_]+)"', mais) == esperado[2:]
    assert ">Vagas<" in html and "Horários" not in html


@pytest.mark.django_db
def test_dono_do_pet_shop_com_taxi_dog_poe_o_taxi_dog_na_barra(duas_empresas):
    """N3, N8 — no Pet Shop com taxi dog, o segundo da barra é o Taxi dog (a montagem do
    dono) e Horários vai para o "Mais"."""
    _com_taxi_dog(duas_empresas.fornecedor_b_fixo)

    menu = _menu(duas_empresas.membro_dono_b.user)

    assert [i.chave for i in menu.barra] == ["agenda", "taxi_dog"]
    assert [i.chave for i in menu.mais][0] == "vagas"
    assert next(i for i in menu.itens if i.chave == "taxi_dog").url_name == "taxi_dog"
    assert next(i for i in menu.itens if i.chave == "vagas").rotulo == "Horários"


@pytest.mark.django_db
def test_quem_nao_e_membro_nao_tem_menu(db):
    tutor = get_user_model().objects.create_user(username="so_tutor")
    PerfilCliente.objects.create(user=tutor, telefone=celular_unico())

    assert _menu(tutor) is None


@pytest.mark.parametrize(
    "url_name, item",
    [
        ("agenda_do_dia", "agenda"),
        ("relatorio", "resultado"),
        ("custo_novo", "custos"),
        ("fechar_o_dia", "vagas"),  # item 31: "Fechar o dia" fica em Vagas/Horários
        ("catalogo_onde_atende", "catalogo"),
        ("dados_empresa", "dados"),
        ("motorista", "taxi_dog"),
        ("meus_agendamentos", ""),
    ],
)
def test_cada_tela_acende_o_item_dela(url_name, item):
    assert item_da_tela(url_name) == item


@pytest.mark.django_db
def test_o_item_da_tela_aberta_fica_marcado(client, duas_empresas):
    """N9 — o relatório é uma aba de Resultado: o item marcado é Resultado."""
    client.force_login(duas_empresas.membro_dono_a.user)

    html = _html(client.get(reverse("relatorio")))

    marcados = re.findall(r'<a [^>]*aria-current="page"[^>]*data-item="([a-z_]+)"', html)
    assert set(marcados) == {"resultado"}


@pytest.mark.django_db
def test_toda_tela_do_dono_tem_o_menu(client, duas_empresas):
    client.force_login(duas_empresas.membro_dono_a.user)

    for tela in ["vagas_e_horarios", "catalogo_servicos", "resultado_do_mes", "custos", "minha_confiabilidade", "dados_do_pet_shop"]:
        resposta = client.get(reverse(tela))
        assert resposta.status_code == 200, tela
        assert 'data-menu="lateral"' in _html(resposta), tela


# ═══════════════════════ Quem entra — o 403 do operador ═══════════════════════


@pytest.mark.django_db
@pytest.mark.parametrize("tela", TELAS_DO_DONO)
def test_operador_leva_403_com_o_aviso_n5(client, duas_empresas, tela):
    """N5 — o aviso, sem número nenhum, com o menu do operador e a volta à agenda; a
    resposta continua 403."""
    client.force_login(duas_empresas.membro_operador_a_fixo.user)

    resposta = client.get(reverse(tela))

    assert resposta.status_code == 403
    html = _html(resposta)
    assert "Esta área é só do responsável pelo pet shop." in html
    assert "R$" not in html
    assert _itens(html, "barra") == ["agenda"]
    assert f'href="{reverse("agenda_do_dia")}"' in html


@pytest.mark.django_db
@pytest.mark.parametrize("porta", PORTAS_POST_DO_DONO)
def test_operador_leva_403_em_toda_porta_post_do_dono(client, duas_empresas, porta):
    """A83 — o 403 também no `POST`, com o formulário que o dono mandaria: a unidade do
    operador, a da outra unidade da empresa e campos preenchidos. Nada é gravado."""
    client.force_login(duas_empresas.membro_operador_a_fixo.user)
    antes = _o_que_a_porta_grava()

    for unidade in (duas_empresas.fornecedor_a_fixo, duas_empresas.fornecedor_a_movel):
        resposta = client.post(
            reverse(porta),
            {
                "unidade": str(unidade.uuid),
                "dia": DiaSemana.SEGUNDA,
                "cidade": str(duas_empresas.regiao.uuid),
                "horario": "15:00",
                "vagas": "1",
                "especie": "CAO",
                "descricao": "Aluguel",
                "valor": "100,00",
            },
        )
        assert resposta.status_code == 403, (porta, unidade.nome)

    assert _o_que_a_porta_grava() == antes


@pytest.mark.django_db
def test_o_aviso_n5_e_so_do_painel(client, duas_empresas):
    """Um 403 fora do painel (a tela do tutor, para o login da equipe) é o de sempre:
    *"só do responsável pelo pet shop"* enganaria ali."""
    client.force_login(duas_empresas.membro_operador_a_fixo.user)

    resposta = client.get(reverse("meus_agendamentos"))

    assert resposta.status_code == 403
    assert "Esta área é só do responsável" not in _html(resposta)


@pytest.mark.django_db
def test_dono_nao_mexe_na_linha_do_roteiro_de_outra_empresa(client, duas_empresas, relogio):
    """A83 — A×B no `POST` do roteiro: o dono A manda a `linha` da empresa B, na unidade
    dele e na da B. A linha da B não muda, nem sai do roteiro."""
    salvar_linha_do_roteiro(
        PadraoParadaMovel(
            fornecedor=duas_empresas.fornecedor_b_movel,
            regiao=duas_empresas.regiao,
            dia_semana=DiaSemana.SEGUNDA,
            horario_inicio=datetime.time(15),
            vagas=1,
        )
    )
    linha_b = PadraoParadaMovel.objects.get(fornecedor=duas_empresas.fornecedor_b_movel, horario_inicio=datetime.time(15))
    client.force_login(duas_empresas.membro_dono_a.user)

    for unidade in (duas_empresas.fornecedor_a_movel, duas_empresas.fornecedor_b_movel):
        for extra in ({"horario": "16:00", "vagas": "1", "cidade": str(duas_empresas.regiao.uuid)}, {"acao": "tirar", "confirmar": "1"}):
            resposta = client.post(
                reverse("vagas_salvar_roteiro"),
                {"unidade": str(unidade.uuid), "linha": str(linha_b.uuid), **extra},
            )
            assert resposta.status_code == 404, (unidade.nome, extra)

    linha_b.refresh_from_db()
    assert linha_b.ativo and linha_b.horario_inicio == datetime.time(15) and linha_b.vagas == 1


@pytest.mark.django_db
def test_dono_de_outra_empresa_nao_ve_a_unidade_de_a_no_menu(duas_empresas):
    """§16.1 — o nome no topo e o Taxi dog vêm das unidades do login, nunca da URL."""
    _com_taxi_dog(duas_empresas.fornecedor_a_fixo)

    menu = _menu(duas_empresas.membro_dono_b.user)

    assert menu.nome == duas_empresas.fornecedor_b_fixo.nome
    assert "taxi_dog" not in [i.chave for i in menu.itens]


# ═══════════════════════ A troca "Meus pets · Meu pet shop" ═══════════════════════


@pytest.mark.django_db
def test_a_mesma_conta_troca_entre_tutor_e_dono(client, duas_empresas):
    """Item 11, N2, N9 — no painel, *"Meus pets"* leva ao lado do tutor; no lado do
    tutor, *"Meu pet shop"* volta ao painel. A mesma sessão, sem sair."""
    dono = duas_empresas.membro_dono_a.user
    PerfilCliente.objects.create(user=dono, telefone=celular_unico())
    client.force_login(dono)

    painel = _html(client.get(reverse("agenda_do_dia")))
    troca = re.search(r'<nav aria-label="Conta" data-troca>.*?</nav>', painel, re.S).group(0)
    assert f'href="{reverse("meus_agendamentos")}"' in troca
    assert re.search(r'aria-current="page"[^>]*>Meu pet shop<', troca)

    tutor = client.get(reverse("meus_agendamentos"))
    assert tutor.status_code == 200
    assert re.search(rf'href="{reverse("agenda_do_dia")}"[^>]*data-meu-pet-shop', _html(tutor))

    assert client.get(reverse("agenda_do_dia")).status_code == 200


@pytest.mark.django_db
def test_sem_os_dois_papeis_nao_tem_troca(client, duas_empresas):
    """N2 — *"Sem os dois papéis, a troca não aparece"*: nem no dono que não é tutor, nem
    no operador, nem no tutor que não é dono."""
    client.force_login(duas_empresas.membro_dono_a.user)
    assert "data-troca" not in _html(client.get(reverse("agenda_do_dia")))

    client.force_login(duas_empresas.membro_operador_a_fixo.user)
    assert "data-troca" not in _html(client.get(reverse("agenda_do_dia")))

    tutor = get_user_model().objects.create_user(username="so_tutor")
    PerfilCliente.objects.create(user=tutor, telefone=celular_unico())
    client.force_login(tutor)
    assert "data-meu-pet-shop" not in _html(client.get(reverse("meus_agendamentos")))


# ═══════════════════════ A faixa do catálogo e o fim do menu ═══════════════════════


@pytest.mark.django_db
def test_faixa_do_catalogo_so_para_o_dono_e_so_enquanto_falta(client, relogio):
    """N1, item 6 — *"Para aparecer na busca falta: catálogo."*, com o link; vaga aberta
    não é condição. O operador não vê; com catálogo, some."""
    fornecedor, dono = _so_movel()
    client.force_login(dono)
    html = _html(client.get(reverse("agenda_do_dia")))
    assert "Para aparecer na busca falta: catálogo." in html
    assert f'{reverse("catalogo_servicos")}?unidade={fornecedor.uuid}' in html

    operador = get_user_model().objects.create_user(username="operador_movel_so")
    Membro.objects.create(user=operador, empresa=fornecedor.empresa, fornecedor=fornecedor, papel=Membro.Papel.OPERADOR)
    client.force_login(operador)
    assert "data-falta-para-a-busca" not in _html(client.get(reverse("agenda_do_dia")))

    _com_catalogo(fornecedor)
    client.force_login(dono)
    assert "data-falta-para-a-busca" not in _html(client.get(reverse("agenda_do_dia")))


@pytest.mark.django_db
@override_settings(EQUIPE_WHATSAPP="+55 (11) 99999-0000", EQUIPE_EMAIL="")
def test_fale_com_a_equipe_usa_o_contato_configurado(client, duas_empresas):
    client.force_login(duas_empresas.membro_dono_a.user)

    html = _html(client.get(reverse("agenda_do_dia")))

    assert 'href="https://wa.me/5511999990000"' in html


@pytest.mark.django_db
@override_settings(EQUIPE_WHATSAPP="", EQUIPE_EMAIL="")
def test_sem_contato_configurado_fale_com_a_equipe_nao_tem_link(client, duas_empresas):
    """Item 33 — sem o contato, só o texto: nunca um número inventado."""
    client.force_login(duas_empresas.membro_dono_a.user)

    html = _html(client.get(reverse("agenda_do_dia")))
    rodape = re.search(r"<div[^>]*data-rodape-menu>.*?</div>", html, re.S).group(0)

    # T-079: o fim do menu ganhou os links dos documentos; o "Fale com a equipe" segue sem link.
    fale = re.search(r"<(\w+)[^>]*>Fale com a equipe[^<]*</\1>", rodape).group(0)
    assert fale.startswith("<p") and "href" not in fale

