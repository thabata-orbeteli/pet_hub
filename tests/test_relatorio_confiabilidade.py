"""T-035 — relatório básico e minha confiabilidade (`docs/arch/telas.md` §17.11.17 ·
`cancelamentos.md` §8, §9 · `financeiro/services/relatorio.py` ·
`agendamentos/services/confiabilidade.py`).

O relógio começa congelado em 16/09/2026 9h local (`relogio`). Os atendimentos são
escritos direto (`criar_agendamento`): aqui importa a conta, não o caminho até o status.
"""

import datetime
import re
from types import SimpleNamespace

import pytest
from django.urls import reverse

from agendamentos.models import (
    AgendamentoEvento,
    AtorTipo,
    Avaliacao,
    ItemAgendamento,
    MotivoCancelamento,
    Origem,
    Reserva,
    StatusAgendamento,
    TipoEvento,
)
from agendamentos.services.cancelamento import MOTIVO_RECUSA_POR_ATRASO
from agendamentos.services.confiabilidade import confiabilidade
from agendamentos.services.pix_do_fornecedor import MOTIVO_FALTA_DE_PAGAMENTO
from catalogo.models import Servico
from financeiro.services.relatorio import relatorio
from financeiro.services.resultado import receita_da_loja, receita_por_van
from fornecedores.models import Van
from nucleo.tempo import instante_local
from tests.apoio_agenda import HOJE, criar_agendamento, pet_do_ocupante

SET = datetime.date(2026, 9, 1)
CONCLUIDO = StatusAgendamento.CONCLUIDO


def em(dia, hora, minuto=0):
    return instante_local(dia, datetime.time(hora, minuto))


def _texto(html):
    return re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", html)).strip()


def atendimento(agenda, dia, hora, **campos):
    return criar_agendamento(agenda, em(dia, hora), em(dia, hora + 1), **campos)


def item(agendamento, slug, preco):
    servico = Servico.objects.get(slug=slug)
    return ItemAgendamento.objects.create(
        agendamento=agendamento, servico=servico, nome=servico.nome, preco_centavos=preco, duracao_minutos=60,
        modo="COBRADO",
    )


# ─── Relatório ───


@pytest.fixture
def loja(agenda, relogio):
    f = agenda.fornecedor_a_fixo
    taxi = Reserva.objects.create(fornecedor=f, cliente=agenda.cliente, taxi_dog=True, taxi_dog_valor_centavos=2500)
    dia = datetime.date(2026, 9, 14)
    amanda = atendimento(agenda, dia, 9, reserva=taxi, profissional=agenda.profissional_a, status=CONCLUIDO,
                         valor_centavos=9000)
    bob = pet_do_ocupante()
    do_ocupante = Reserva.objects.create(fornecedor=f, cliente=bob.cliente)
    rafael = atendimento(agenda, dia, 9, reserva=do_ocupante, profissional=agenda.profissional_a2,
                         pet=bob, status=CONCLUIDO, valor_centavos=6000)
    # Fora da conta: cancelado no mês, concluído em outubro.
    atendimento(agenda, dia, 11, profissional=agenda.profissional_a, status=StatusAgendamento.CANCELADO,
                valor_centavos=9900)
    atendimento(agenda, datetime.date(2026, 10, 5), 9, profissional=agenda.profissional_a, status=CONCLUIDO,
                valor_centavos=7000)
    item(amanda, "banho", 9000)
    item(rafael, "banho", 4000)
    item(rafael, "tosa-maquina", 2000)
    return SimpleNamespace(**vars(agenda), f=f)


@pytest.mark.django_db
def test_vendas_do_mes_sao_a_receita_do_resultado(loja):
    r = relatorio(loja.f, "mes", HOJE)

    assert r.vendas_centavos == receita_da_loja(loja.f, SET) == 9000 + 6000 + 2500
    assert r.atendimentos == 2


@pytest.mark.django_db
def test_por_profissional_com_a_linha_do_taxi_dog_fecha_com_o_total(loja):
    r = relatorio(loja.f, "mes", HOJE)

    assert [(l.nome, l.atendimentos, l.vendas_centavos) for l in r.por_recurso] == [
        ("Amanda", 1, 9000),
        ("Rafael", 1, 6000),
        ("Taxi dog", 1, 2500),
    ]
    assert sum(l.vendas_centavos for l in r.por_recurso) == r.vendas_centavos


@pytest.mark.django_db
def test_mais_vendidos_por_servico_em_ordem_de_vendas(loja):
    r = relatorio(loja.f, "mes", HOJE)

    assert [(l.nome, l.atendimentos, l.vendas_centavos) for l in r.mais_vendidos] == [
        (Servico.objects.get(slug="banho").nome, 2, 13000),
        (Servico.objects.get(slug="tosa-maquina").nome, 1, 2000),
    ]


@pytest.mark.django_db
def test_cliente_novo_e_o_do_primeiro_atendimento_concluido_no_periodo(loja):
    """O tutor e o ocupante têm o primeiro concluído em setembro: dois novos. Em
    outubro, o tutor volta — não é novo."""
    assert relatorio(loja.f, "mes", HOJE).clientes_novos == 2
    assert relatorio(loja.f, "mes", datetime.date(2026, 10, 5)).clientes_novos == 0


@pytest.mark.django_db
def test_hoje_e_semana_recortam_o_periodo(loja):
    assert relatorio(loja.f, "hoje", datetime.date(2026, 9, 14)).atendimentos == 2
    assert relatorio(loja.f, "hoje", datetime.date(2026, 9, 15)).atendimentos == 0
    # 14/09 é segunda: a semana de 20/09 (domingo) ainda a contém; a de 21/09, não.
    assert relatorio(loja.f, "semana", datetime.date(2026, 9, 20)).atendimentos == 2
    assert relatorio(loja.f, "semana", datetime.date(2026, 9, 21)).atendimentos == 0


@pytest.mark.django_db
def test_pet_movel_e_por_van_e_fecha_com_a_receita_das_vans(agenda, relogio):
    f = agenda.fornecedor_a_movel
    van2 = Van.objects.create(fornecedor=f, apelido="Van 2", placa="AAA0A02")
    from agendamentos.models import ParadaMovel

    dia = datetime.date(2026, 9, 14)
    parada = ParadaMovel.objects.create(fornecedor=f, regiao=agenda.regiao, data=dia,
                                        horario_inicio=datetime.time(9), vagas=3)
    atendimento(agenda, dia, 9, reserva=agenda.reserva_a_movel, van=agenda.van_a, parada_movel=parada,
                status=CONCLUIDO, valor_centavos=8000)
    atendimento(agenda, dia, 9, reserva=agenda.reserva_a_movel, van=van2, parada_movel=parada,
                pet=pet_do_ocupante(), status=CONCLUIDO, valor_centavos=5000)

    r = relatorio(f, "mes", HOJE)

    assert [(l.nome, l.vendas_centavos) for l in r.por_recurso] == [("Van A", 8000), ("Van 2", 5000)]
    assert r.vendas_centavos == sum(receita_por_van(f, SET).values())


@pytest.mark.django_db
def test_a_outra_empresa_nao_entra_no_relatorio_nem_na_confiabilidade(loja):
    """§16.1 — o mesmo dia, o mesmo mês, outra empresa: nada muda nos números da A."""
    antes_r = relatorio(loja.f, "mes", HOJE)
    antes_c = confiabilidade(loja.f, 30)
    dia = datetime.date(2026, 9, 14)
    de_b = atendimento(loja, dia, 9, reserva=loja.reserva_b_fixo, profissional=loja.profissional_b,
                       pet=pet_do_ocupante(), status=CONCLUIDO, valor_centavos=50000)
    item(de_b, "banho", 50000)
    cancelado_b = atendimento(loja, dia, 11, reserva=loja.reserva_b_fixo, profissional=loja.profissional_b,
                              status=StatusAgendamento.CANCELADO)
    _evento(cancelado_b, Origem.FORNECEDOR, AtorTipo.FORNECEDOR, c7=MotivoCancelamento.SAUDE)

    depois_r = relatorio(loja.f, "mes", HOJE)
    depois_c = confiabilidade(loja.f, 30, em(HOJE, 10))

    assert (depois_r.vendas_centavos, depois_r.atendimentos, depois_r.clientes_novos) == (
        antes_r.vendas_centavos, antes_r.atendimentos, antes_r.clientes_novos
    )
    assert depois_r.mais_vendidos == antes_r.mais_vendidos
    assert depois_c.cancelados_por_voce.quantidade == antes_c.cancelados_por_voce.quantidade == 0


@pytest.mark.django_db
def test_a_tela_do_relatorio_e_so_do_dono(client, loja):
    client.force_login(loja.membro_operador_a_fixo.user)
    assert client.get(reverse("relatorio")).status_code == 403

    client.force_login(loja.membro_dono_a.user)
    texto = _texto(client.get(reverse("relatorio"), {"unidade": loja.f.uuid, "periodo": "mes"}).content.decode())

    assert "Vendas R$ 175,00" in texto
    assert "Vendas = valor dos atendimentos concluídos no período" in texto
    assert "comissão" not in texto.lower()
    assert "Resultado" in texto  # as abas


@pytest.mark.django_db
def test_o_dono_de_outra_empresa_com_a_unidade_de_a_na_url_nao_ve_a(client, loja):
    """§16.1: a unidade da URL que não é dele não abre a de A (cai na dele)."""
    client.force_login(loja.membro_dono_b.user)

    for nome in ("relatorio", "minha_confiabilidade"):
        resposta = client.get(reverse(nome), {"unidade": loja.f.uuid})
        assert resposta.status_code == 200
        assert loja.f.nome not in resposta.content.decode()
    assert "R$ 175,00" not in _texto(client.get(reverse("relatorio"), {"unidade": loja.f.uuid}).content.decode())


# ─── Minha confiabilidade ───


def _evento(agendamento, origem, ator, *, de=StatusAgendamento.AGENDADO, c7=None, **dados):
    return AgendamentoEvento.objects.create(
        agendamento=agendamento,
        tipo=TipoEvento.TRANSICAO,
        de_status=de,
        para_status=agendamento.status,
        ator_tipo=ator,
        origem=origem,
        motivo=c7,
        dados=dados,
    )


@pytest.fixture
def historico(agenda, relogio):
    """Uma loja com 30 dias de história, cada linha numa das portas da origem."""
    relogio.momento = em(datetime.date(2026, 9, 15), 9)
    f = agenda.fornecedor_a_fixo
    a = agenda.profissional_a
    dia = datetime.date(2026, 9, 10)
    cancelado = StatusAgendamento.CANCELADO
    linhas = SimpleNamespace(
        concluido=atendimento(agenda, dia, 9, profissional=a, status=CONCLUIDO),
        pelo_pet_shop=atendimento(agenda, datetime.date(2026, 9, 25), 9, profissional=a, status=cancelado),
        recusa=atendimento(agenda, dia, 10, profissional=a, status=cancelado),
        mudanca=atendimento(agenda, dia, 11, profissional=a, status=cancelado),
        falta_de_pagamento=atendimento(agenda, dia, 12, profissional=a, status=cancelado),
        expirado=atendimento(agenda, dia, 13, profissional=a, status=StatusAgendamento.EXPIRADO),
    )
    _evento(linhas.pelo_pet_shop, Origem.FORNECEDOR, AtorTipo.FORNECEDOR, c7=MotivoCancelamento.SAUDE)
    _evento(linhas.recusa, Origem.FORNECEDOR, AtorTipo.CLIENTE, motivo=MOTIVO_RECUSA_POR_ATRASO)
    _evento(linhas.mudanca, Origem.MUDANCA_AGENDA_FORNECEDOR, AtorTipo.CLIENTE)
    _evento(
        linhas.falta_de_pagamento, Origem.CLIENTE, AtorTipo.FORNECEDOR,
        de=StatusAgendamento.AGUARDANDO_PAGAMENTO, motivo=MOTIVO_FALTA_DE_PAGAMENTO,
    )
    relogio.momento = em(HOJE, 9)
    return SimpleNamespace(**vars(agenda), f=f, linhas=linhas)


@pytest.mark.django_db
def test_confiabilidade_conta_pela_origem(historico):
    """O cancelado pelo pet shop (de um dia futuro, pelo dia do cancelamento) conta;
    a recusa por atraso conta para o pet shop; a mudança de agenda e a falta de
    pagamento, não. O expirado e o cancelado antes do Pix nunca foram atendimento."""
    c = confiabilidade(historico.f, 30)

    # Base: concluído, recusa, mudança e o cancelado pelo pet shop.
    assert c.atendimentos == 4
    assert (c.cancelados_por_voce.quantidade, c.cancelados_por_voce.percentual) == (1, "25,0%")
    assert (c.recusas_por_atraso.quantidade, c.recusas_por_atraso.percentual) == (1, "25,0%")


def test_o_percentual_tem_uma_casa_arredondada():
    from agendamentos.services.confiabilidade import Contagem

    assert (Contagem(1, 3).percentual, Contagem(2, 3).percentual, Contagem(1, 8).percentual) == (
        "33,3%", "66,7%", "12,5%"
    )


@pytest.mark.django_db
def test_sem_atendimento_nao_ha_percentual(agenda, relogio):
    c = confiabilidade(agenda.fornecedor_a_fixo, 30)

    assert (c.atendimentos, c.cancelados_por_voce.percentual) == (0, None)


@pytest.mark.django_db
@pytest.mark.parametrize(("chegada", "inicio_real", "atrasado"), [
    (5, 24, False),  # 19 min depois da chegada
    (5, 25, True),   # 20 min
    (30, 45, False),  # o pet chegou tarde: 15 min depois dele, não da combinada
    (None, 20, True),
])
def test_atraso_do_pet_shop_conta_do_mais_tarde_entre_combinado_e_chegada(agenda, relogio, chegada, inicio_real, atrasado):
    dia = datetime.date(2026, 9, 14)
    atendimento(
        agenda, dia, 10, profissional=agenda.profissional_a, status=CONCLUIDO,
        chegada_real=em(dia, 10, chegada) if chegada is not None else None, inicio_real=em(dia, 10, inicio_real),
    )

    assert confiabilidade(agenda.fornecedor_a_fixo, 30).atrasos.quantidade == int(atrasado)


@pytest.mark.django_db
@pytest.mark.parametrize(("chegada", "inicio_real", "atrasado"), [
    (19, 25, False),  # a van chegou em 19 min: o início depois não é atraso dela
    (20, 25, True),
    (None, 20, True),
    (None, 19, False),
])
def test_atraso_do_pet_movel_conta_da_chegada_ou_do_inicio(agenda, relogio, chegada, inicio_real, atrasado):
    from agendamentos.models import ParadaMovel

    f = agenda.fornecedor_a_movel
    dia = datetime.date(2026, 9, 14)
    parada = ParadaMovel.objects.create(fornecedor=f, regiao=agenda.regiao, data=dia,
                                        horario_inicio=datetime.time(10), vagas=1)
    atendimento(
        agenda, dia, 10, reserva=agenda.reserva_a_movel, van=agenda.van_a, parada_movel=parada, status=CONCLUIDO,
        chegada_real=em(dia, 10, chegada) if chegada is not None else None, inicio_real=em(dia, 10, inicio_real),
    )

    assert confiabilidade(f, 30).atrasos.quantidade == int(atrasado)


@pytest.mark.django_db
def test_avaliacoes_sempre_com_a_quantidade(client, historico):
    Avaliacao.objects.create(agendamento=historico.linhas.concluido, nota=5)
    outro = atendimento(historico, datetime.date(2026, 9, 11), 9, profissional=historico.profissional_a,
                        pet=pet_do_ocupante(), status=CONCLUIDO)
    Avaliacao.objects.create(agendamento=outro, nota=4)

    c = confiabilidade(historico.f, 30)
    assert (c.nota_texto, c.avaliacoes) == ("4,5", 2)

    client.force_login(historico.membro_dono_a.user)
    texto = _texto(client.get(reverse("minha_confiabilidade"), {"unidade": historico.f.uuid}).content.decode())
    assert "★ 4,5 · 2 avaliações" in texto
    assert "onda" not in texto.lower()


@pytest.mark.django_db
def test_a_tela_lista_o_fechamento_com_link_e_e_so_do_dono(client, historico, relogio):
    from agendamentos.models import FechamentoAgenda

    relogio.momento = em(datetime.date(2026, 9, 15), 9)
    fechamento = FechamentoAgenda.objects.create(
        fornecedor=historico.f, inicio=em(datetime.date(2026, 9, 25), 0), fim=em(datetime.date(2026, 9, 26), 0),
        dia_todo=True, motivo=MotivoCancelamento.SAUDE, feito_por=historico.membro_dono_a.user,
    )
    relogio.momento = em(HOJE, 9)

    client.force_login(historico.membro_operador_a_fixo.user)
    assert client.get(reverse("minha_confiabilidade")).status_code == 403

    client.force_login(historico.membro_dono_a.user)
    html = client.get(reverse("minha_confiabilidade"), {"unidade": historico.f.uuid, "dias": "90"}).content.decode()
    assert reverse("fechamento", args=[fechamento.uuid]) in html
    assert "25/09 · dia todo" in _texto(html)
    assert "Últimos 90 dias" in _texto(html)
