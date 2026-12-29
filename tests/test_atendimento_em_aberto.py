"""O alerta do atendimento que ficou em aberto depois do dia — G142 (`docs/architecture.md`
§4.23 · `docs/arch/telas.md` §17.11.12).

O que se prova, por risco:
- **a borda é a meia-noite de parede**, a mesma em que os botões da fila acabam;
- **só o que está sem desfecho**: concluído, não compareceu, cancelado, expirado e Pix
  pendente ficam de fora;
- **só avisa**: abrir a tela não muda status nem grava evento;
- **só o dono**, só na agenda de hoje, e **isolado por empresa e por unidade** (§16.1).

O relógio é o da suíte: quarta, 16/09/2026.
"""

import datetime

import pytest

from agendamentos.models import Agendamento, AgendamentoEvento, StatusAgendamento
from agendamentos.services.atendimento_em_aberto import DiaEmAberto, dias_em_aberto
from agendamentos.services.fila_do_dia import proximo_passo
from tests.apoio_agenda import HOJE
from tests.test_consulta_de_atraso import _agendar, local_

URL = "/painel/agenda/"
ONTEM = HOJE - datetime.timedelta(days=1)
AMANHA = HOJE + datetime.timedelta(days=1)


@pytest.fixture
def e(duas_empresas, relogio):
    """Bob ficou `AGENDADO` ontem, às 10h, na loja A. Agora são 9h de hoje."""
    relogio.momento = local_(9)
    duas_empresas.relogio = relogio
    duas_empresas.bob = _agendar(
        duas_empresas.fornecedor_a_fixo, "bob", local_(10, dia=ONTEM), profissional=duas_empresas.profissional_a
    )
    return duas_empresas


def _dias(e, membro=None, fornecedor=None):
    return dias_em_aberto(membro or e.membro_dono_a, fornecedor or e.fornecedor_a_fixo)


def _html(client, membro, dia=HOJE):
    client.force_login(membro.user)
    resposta = client.get(URL, {"dia": dia.isoformat()})
    assert resposta.status_code == 200
    return resposta.content.decode()


def test_comeca_na_meia_noite_quando_os_botoes_acabam(e):
    e.relogio.momento = local_(23, 59, dia=ONTEM)
    assert _dias(e) == []
    assert proximo_passo(e.bob) is not None
    e.relogio.momento = local_(0)
    assert _dias(e) == [DiaEmAberto(ONTEM, ("Bob",))]
    assert proximo_passo(e.bob) is None


def test_o_dia_e_o_de_parede(e):
    """22h em São Paulo já é o dia seguinte em UTC."""
    Agendamento.objects.filter(pk=e.bob.pk).update(inicio=local_(22, dia=ONTEM), fim=local_(23, dia=ONTEM))
    assert [d.dia for d in _dias(e)] == [ONTEM]


@pytest.mark.parametrize("status", StatusAgendamento.values)
def test_so_o_que_esta_sem_desfecho(e, status):
    Agendamento.objects.filter(pk=e.bob.pk).update(status=status)
    aberto = status in (StatusAgendamento.AGENDADO, StatusAgendamento.EM_ANDAMENTO)
    assert bool(_dias(e)) is aberto


def test_agrupa_por_dia_do_mais_recente_ao_mais_antigo(e):
    anteontem = ONTEM - datetime.timedelta(days=1)
    loja, amanda = e.fornecedor_a_fixo, e.profissional_a
    _agendar(loja, "thor", local_(14, dia=ONTEM), profissional=amanda)
    _agendar(loja, "lua", local_(10, dia=anteontem), profissional=amanda)
    _agendar(loja, "mel", local_(8, dia=ONTEM), profissional=amanda)
    assert _dias(e) == [DiaEmAberto(ONTEM, ("Mel", "Bob", "Thor")), DiaEmAberto(anteontem, ("Lua",))]


def test_dono_ve_o_alerta_e_o_link_abre_o_dia_inteiro(client, e):
    eventos = AgendamentoEvento.objects.count()
    html = _html(client, e.membro_dono_a)
    assert html.count("data-em-aberto") == 1  # só a unidade do Bob, não a do Pet Móvel
    assert f'href="?dia={ONTEM.isoformat()}&amp;recurso="' in html
    assert "Bob" in html
    # Só avisa: nada muda.
    e.bob.refresh_from_db()
    assert e.bob.status == StatusAgendamento.AGENDADO
    assert AgendamentoEvento.objects.count() == eventos


def test_so_na_agenda_de_hoje(client, e):
    assert "data-em-aberto" not in _html(client, e.membro_dono_a, ONTEM)
    assert "data-em-aberto" not in _html(client, e.membro_dono_a, AMANHA)


def test_sem_nada_em_aberto_nao_ha_alerta(client, e):
    Agendamento.objects.filter(pk=e.bob.pk).update(status=StatusAgendamento.CONCLUIDO)
    assert "data-em-aberto" not in _html(client, e.membro_dono_a)


def test_operador_nao_ve(client, e):
    assert "data-em-aberto" not in _html(client, e.membro_operador_a_fixo)


def test_empresa_b_nao_ve_o_da_a(client, e):
    assert "data-em-aberto" not in _html(client, e.membro_dono_b)
    assert _dias(e, membro=e.membro_dono_b) == []


def test_dono_preso_a_uma_unidade_nao_ve_a_outra(e):
    dono = e.membro_dono_a
    dono.fornecedor = e.fornecedor_a_movel
    dono.save(update_fields=["fornecedor"])
    assert _dias(e, membro=dono) == []
