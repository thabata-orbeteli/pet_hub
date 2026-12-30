"""O alerta do atendimento que ficou em aberto depois do dia — G142 (`docs/architecture.md`
§4.23 · `docs/arch/telas.md` §17.11.12).

O que se prova, por risco:
- **a borda é a meia-noite de parede**, a mesma em que os botões da fila acabam;
- **só o que está sem desfecho**: concluído, não compareceu, cancelado, expirado e Pix
  pendente ficam de fora;
- **nada se encerra sozinho**: abrir a tela não muda status nem grava evento;
- **as três saídas** gravam o que dizem e levam o dinheiro certo ao cartão *"Devolver pelo
  Pix"*, o mesmo número da tela; a ausência tem prazo, e o taxi dog sem busca a recusa;
- **as mensagens** de um atendimento de dias atrás não dizem *"está pronto"*;
- **só o dono**, só na agenda de hoje, e **isolado por empresa e por unidade** (§16.1).

O relógio é o da suíte: quarta, 16/09/2026.
"""

import datetime

import pytest

from agendamentos.models import Agendamento, AgendamentoEvento, Reserva, StatusAgendamento
from agendamentos.services.atendimento_em_aberto import (
    ATENDIDO,
    NAO_ATENDEU,
    NAO_COMPARECEU,
    dias_em_aberto,
    encerrar,
    saidas,
)
from agendamentos.services.devolucao_pix import cartao as cartao_de_devolucao
from agendamentos.services.devolucao_pix import registrar
from agendamentos.services.confiabilidade import confiabilidade
from agendamentos.services.contestacao import prazo_para_contestar
from agendamentos.services.fila_do_dia import AcaoRecusada, declarar_nao_comparecimento, proximo_passo
from agendamentos.services.pix_do_fornecedor import SoODono
from contas.models import PREFIXO_CONTA_EXCLUIDA
from notificacoes.models import MensagemEnviada, MotivoSupressao, StatusEntrega
from notificacoes.log_da_equipe import sem_registro
from notificacoes.services import varrer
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
    # A foto do "Recebi o Pix", de onde a devolução parte.
    Reserva.objects.filter(pk=duas_empresas.bob.reserva_id).update(pix_confirmado_centavos=9000)
    return duas_empresas


def _dias(e, membro=None, fornecedor=None):
    return dias_em_aberto(membro or e.membro_dono_a, fornecedor or e.fornecedor_a_fixo)


def _nomes(e, **quem):
    return [(d.dia, tuple(p.nome for p in d.pets)) for d in _dias(e, **quem)]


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
    assert _nomes(e) == [(ONTEM, ("Bob",))]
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
    assert _nomes(e) == [(ONTEM, ("Mel", "Bob", "Thor")), (anteontem, ("Lua",))]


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


# ─── As saídas ───


def _url(agendamento):
    return f"{URL}atendimentos/{agendamento.uuid}/encerrar/"


def _linhas(e):
    return cartao_de_devolucao(e.membro_dono_a, e.fornecedor_a_fixo).pendentes


def test_foi_atendido_conclui_sem_inventar_horario_nem_mexer_no_pix(client, e):
    client.force_login(e.membro_dono_a.user)
    assert client.get(_url(e.bob)).status_code == 200
    assert client.post(_url(e.bob), {"saida": ATENDIDO}).status_code == 302
    e.bob.refresh_from_db()
    assert e.bob.status == StatusAgendamento.CONCLUIDO
    assert (e.bob.inicio_real, e.bob.fim_real) == (None, None)
    assert _linhas(e) == [] and _dias(e) == []
    varrer(e.relogio.momento)
    [mensagem] = MensagemEnviada.objects.filter(agendamento=e.bob)
    assert mensagem.motivo_supressao == MotivoSupressao.PASSOU_DO_MOMENTO


@pytest.mark.parametrize("saida, falta", [(ATENDIDO, False), (NAO_ATENDEU, True)])
def test_com_o_worker_parado_a_equipe_so_ve_a_mensagem_que_sairia(e, saida, falta):
    encerrar(e.membro_dono_a, e.bob.uuid, saida, motivo="SAUDE" if saida == NAO_ATENDEU else "")
    e.relogio.momento += datetime.timedelta(days=2)
    tipos = {linha.tipo for linha in sem_registro().linhas}
    assert "CONCLUIDO" not in tipos
    assert ("PROBLEMA_NOSSO" in tipos) == falta


def test_tutor_nao_veio_segue_a_regra_da_ausencia(client, e):
    client.force_login(e.membro_dono_a.user)
    html = client.get(_url(e.bob)).content.decode()
    assert "R$ 45,00" in html
    client.post(_url(e.bob), {"saida": NAO_COMPARECEU, "devolver": "4500"})
    e.bob.refresh_from_db()
    assert e.bob.status == StatusAgendamento.NAO_COMPARECEU
    [linha] = _linhas(e)
    assert (linha.total_centavos, linha.retido_centavos, linha.calculado_centavos) == (9000, 4500, 4500)
    # As 24 h do tutor contam da declaração, não do dia do atendimento.
    assert prazo_para_contestar(e.bob) == e.bob.eventos.latest("id").criado_em + datetime.timedelta(hours=24)
    varrer(e.relogio.momento)
    assert MensagemEnviada.objects.get(agendamento=e.bob).status_entrega == StatusEntrega.SIMULADA


def test_pet_shop_nao_atendeu_devolve_tudo_e_conta_na_confiabilidade(client, e):
    client.force_login(e.membro_dono_a.user)
    antes = confiabilidade(e.fornecedor_a_fixo, 30)
    client.post(_url(e.bob), {"saida": NAO_ATENDEU, "motivo": "SAUDE", "devolver": "9000"})
    e.bob.refresh_from_db()
    assert e.bob.status == StatusAgendamento.CANCELADO
    [linha] = _linhas(e)
    assert (linha.retido_centavos, linha.calculado_centavos) == (0, 9000)
    assert linha.texto.startswith("Você não atendeu")
    assert confiabilidade(e.fornecedor_a_fixo, 30) != antes
    varrer(e.relogio.momento)
    assert MensagemEnviada.objects.get(agendamento=e.bob).template == "PROBLEMA_NOSSO_NAO_ATENDEU"


@pytest.mark.parametrize("dados", [{}, {"motivo": "OUTRO"}, {"motivo": "INVENTADO"}])
def test_nao_atendeu_pede_o_motivo(client, e, dados):
    client.force_login(e.membro_dono_a.user)
    assert "data-erro" in client.post(_url(e.bob), {"saida": NAO_ATENDEU, "devolver": "9000", **dados}).content.decode()
    e.bob.refresh_from_db()
    assert e.bob.status == StatusAgendamento.AGENDADO


def test_a_ausencia_esquecida_tem_prazo_e_as_outras_saidas_nao(e):
    # Bob é de 15/09: o segundo dia seguinte termina na meia-noite do dia 18.
    fim = local_(0, dia=ONTEM + datetime.timedelta(days=3))
    e.relogio.momento = fim - datetime.timedelta(minutes=1)
    assert saidas(e.membro_dono_a, e.bob.uuid).ausencia
    e.relogio.momento = fim
    assert not saidas(e.membro_dono_a, e.bob.uuid).ausencia
    with pytest.raises(AcaoRecusada):
        encerrar(e.membro_dono_a, e.bob.uuid, NAO_COMPARECEU)
    encerrar(e.membro_dono_a, e.bob.uuid, ATENDIDO)


def test_pela_fila_a_ausencia_continua_so_no_dia(e):
    with pytest.raises(AcaoRecusada):
        declarar_nao_comparecimento(e.membro_dono_a, e.bob.uuid)


def test_taxi_dog_sem_busca_provada_nao_e_ausencia_e_o_valor_leva_o_taxi_dog(e):
    Reserva.objects.filter(pk=e.bob.reserva_id).update(
        taxi_dog=True, taxi_dog_valor_centavos=2000, pix_confirmado_centavos=11000
    )
    s = saidas(e.membro_dono_a, e.bob.uuid)
    assert (s.ausencia, s.total_centavos) == (False, 11000)
    with pytest.raises(AcaoRecusada):
        encerrar(e.membro_dono_a, e.bob.uuid, NAO_COMPARECEU)
    encerrar(e.membro_dono_a, e.bob.uuid, NAO_ATENDEU, motivo="SAUDE")
    assert [linha.calculado_centavos for linha in _linhas(e)] == [s.total_centavos]


def test_banho_comecado_na_loja_so_pode_ter_sido_atendido(e):
    Agendamento.objects.filter(pk=e.bob.pk).update(status=StatusAgendamento.EM_ANDAMENTO)
    s = saidas(e.membro_dono_a, e.bob.uuid)
    assert (s.ausencia, s.nao_atendeu) == (False, False)
    encerrar(e.membro_dono_a, e.bob.uuid, ATENDIDO)


def test_no_dia_e_depois_de_encerrado_a_saida_recusa(e):
    encerrar(e.membro_dono_a, e.bob.uuid, ATENDIDO)
    with pytest.raises(AcaoRecusada):
        encerrar(e.membro_dono_a, e.bob.uuid, NAO_ATENDEU, motivo="SAUDE")
    nina = _agendar(e.fornecedor_a_fixo, "nina", local_(8), profissional=e.profissional_a)
    assert saidas(e.membro_dono_a, nina.uuid) is None
    with pytest.raises(AcaoRecusada):
        encerrar(e.membro_dono_a, nina.uuid, ATENDIDO)


def test_encerrar_e_so_do_dono_da_empresa(client, e):
    client.force_login(e.membro_operador_a_fixo.user)
    assert client.post(_url(e.bob), {"saida": ATENDIDO}).status_code == 403
    with pytest.raises(SoODono):
        encerrar(e.membro_operador_a_fixo, e.bob.uuid, ATENDIDO)
    client.force_login(e.membro_dono_b.user)
    assert client.get(_url(e.bob)).status_code == 404
    assert client.post(_url(e.bob), {"saida": ATENDIDO}).status_code == 404
    e.bob.refresh_from_db()
    assert e.bob.status == StatusAgendamento.AGENDADO


def _dois_pets(e, pix=20000):
    """Bob e Thor numa reserva só, com taxi dog de R$ 20."""
    thor = _agendar(
        e.fornecedor_a_fixo, "thor", local_(14, dia=ONTEM), profissional=e.profissional_a, reserva=e.bob.reserva
    )
    Reserva.objects.filter(pk=e.bob.reserva_id).update(
        taxi_dog=True, taxi_dog_valor_centavos=2000, pix_confirmado_centavos=pix
    )
    return thor


def test_com_dois_pets_o_taxi_dog_sai_com_o_ultimo_e_a_tela_bate_com_o_cartao(client, e):
    thor = _dois_pets(e)
    client.force_login(e.membro_dono_a.user)
    visto = saidas(e.membro_dono_a, thor.uuid).devolver_tudo
    assert (visto, saidas(e.membro_dono_a, e.bob.uuid).devolver_tudo) == (9000, 9000)
    encerrar(e.membro_dono_a, e.bob.uuid, NAO_ATENDEU, motivo="SAUDE")
    # A tela do Thor ficou aberta com o valor velho: recusa e mostra o novo.
    corpo = {"saida": NAO_ATENDEU, "motivo": "SAUDE", "devolver": str(visto)}
    html = client.post(_url(thor), corpo).content.decode()
    assert "O valor a devolver mudou" in html and 'value="11000"' in html
    client.post(_url(thor), {**corpo, "devolver": "11000"})
    assert sorted(linha.calculado_centavos for linha in _linhas(e)) == [9000, 11000]
    varrer(e.relogio.momento)
    assert MensagemEnviada.objects.filter(template="PROBLEMA_NOSSO_NAO_ATENDEU").count() == 2


def test_o_valor_da_tela_nao_passa_do_que_resta_do_pix(e):
    thor = _dois_pets(e)
    encerrar(e.membro_dono_a, e.bob.uuid, NAO_ATENDEU, motivo="SAUDE")
    [linha] = _linhas(e)
    registrar(e.membro_dono_a, linha.motivo, linha.chave, 15000)
    assert saidas(e.membro_dono_a, thor.uuid).devolver_tudo == 5000
    encerrar(e.membro_dono_a, thor.uuid, NAO_ATENDEU, motivo="SAUDE", devolver_visto=5000)
    assert [linha.calculado_centavos for linha in _linhas(e)] == [5000]


def test_ausencia_com_a_busca_provada_retem_tambem_do_taxi_dog(e, monkeypatch):
    for modulo in ("atendimento_em_aberto", "fila_do_dia"):
        monkeypatch.setattr(f"agendamentos.services.{modulo}.ausencia_liberada_pelo_taxi_dog", lambda *a: True)
    Agendamento.objects.filter(pk=e.bob.pk).update(valor_centavos=9001)
    Reserva.objects.filter(pk=e.bob.reserva_id).update(
        taxi_dog=True, taxi_dog_valor_centavos=2001, pix_confirmado_centavos=11002
    )
    s = saidas(e.membro_dono_a, e.bob.uuid)
    encerrar(e.membro_dono_a, e.bob.uuid, NAO_COMPARECEU)
    [linha] = _linhas(e)
    assert (linha.retido_centavos, linha.calculado_centavos) == (s.retido_centavos, s.devolver_na_ausencia) == (5500, 5502)


def test_conta_excluida_nao_perde_dinheiro_por_ausencia(client, e):
    usuario = e.bob.reserva.cliente.user
    usuario.is_active = False
    usuario.username = f"{PREFIXO_CONTA_EXCLUIDA}bob"
    usuario.save()
    assert usuario.conta_excluida
    with pytest.raises(AcaoRecusada):
        encerrar(e.membro_dono_a, e.bob.uuid, NAO_COMPARECEU)
    client.force_login(e.membro_dono_a.user)
    html = client.get(_url(e.bob)).content.decode()
    assert "Declarar não comparecimento" not in html and "data-conta-excluida" in html


def _no_movel(e, nome, inicio, dia, status):
    agendamento = _agendar(e.fornecedor_a_movel, nome, inicio, van=e.van_a, regiao=e.regiao)
    Agendamento.objects.filter(pk=agendamento.pk).update(status=status)
    return agendamento


def test_no_movel_o_banho_comecado_pode_ser_ausencia_e_a_conclusao_nao_chama_ninguem(e):
    comecado = _no_movel(e, "rex", local_(10, dia=ONTEM), ONTEM, StatusAgendamento.EM_ANDAMENTO)
    _no_movel(e, "tina", local_(12, dia=ONTEM), ONTEM, StatusAgendamento.AGENDADO)
    outro = _no_movel(e, "zeca", local_(8, dia=ONTEM), ONTEM, StatusAgendamento.AGENDADO)
    encerrar(e.membro_dono_a, outro.uuid, ATENDIDO)
    varrer(e.relogio.momento)
    assert not MensagemEnviada.objects.filter(tipo="CHAMADA_FILA").exists()
    assert saidas(e.membro_dono_a, comecado.uuid).ausencia
    encerrar(e.membro_dono_a, comecado.uuid, NAO_COMPARECEU)


def test_dono_de_outra_unidade_leva_404_pela_url(client, e):
    dono = e.membro_dono_a
    dono.fornecedor = e.fornecedor_a_movel
    dono.save(update_fields=["fornecedor"])
    client.force_login(dono.user)
    assert client.get(_url(e.bob)).status_code == 404
    assert client.post(_url(e.bob), {"saida": ATENDIDO}).status_code == 404
