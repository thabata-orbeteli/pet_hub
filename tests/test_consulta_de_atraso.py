"""A consulta de 1h30 de atraso e o aviso de 1h ao painel — T-089 (`cancelamentos.md`
§7.1, §7.2, §7.5, §7.6 · `notificacoes.md` §6.3 · `docs/arch/motor-notificacoes.md` §15 ·
`fila-do-dia.html` F1, F4).

O que se prova, por risco:
- **contra o combinado, nunca contra o previsto** (§7.2): a fila que desliza de 20 em
  20 min (o previsto sempre perto de agora) cruza a 1h30 do combinado e o tutor é
  consultado; o previsto atrasado sozinho não antecipa nada;
- **sem nenhum toque do fornecedor no dia** (§7.5): a varredura basta;
- **uma consulta por reserva**: rodar de novo não repete, dois pets da mesma reserva
  são uma pergunta, e quem já foi consultado à mão não recebe a automática;
- **o aviso de 1h** sai 30 min antes, só no painel (nenhuma `MensagemEnviada`), e
  some depois da consulta; *"Atrasado"* no cartão;
- **os limites são parâmetros** (90 e 60 min);
- **a antecipação**: o dono manda à mão; o `OPERADOR` sem a liberação leva 403 e com
  ela manda; só o dono liga a liberação;
- **isolamento** (§16.1): a empresa B não vê o aviso nem consulta o tutor da A;
- **concorrência**: a consulta espera o *"Começar banho"* que chegou antes e não sai
  sobre o atendimento que começou.

O relógio é o da suíte: quarta, 16/09/2026 (`tests/apoio_agenda.py`). A loja A atende o
Bob às 10h com a Amanda; a van A faz o Thor às 10h.
"""

import datetime

import pytest
from django.db.models import QuerySet
from django.contrib.auth import get_user_model
from django.contrib.messages import get_messages

from agendamentos.models import (
    Agendamento,
    AgendamentoEvento,
    AtorTipo,
    MotivoAtraso,
    Origem,
    ParadaMovel,
    Reserva,
    StatusAgendamento,
    TipoEvento,
)
from agendamentos.services import consulta_de_atraso as atraso
from agendamentos.services import deslize_da_fila as deslize
from agendamentos.services.agenda_do_dia import agenda_do_dia
from agendamentos.services.fila_do_dia import AcaoRecusada, comecar_atendimento
from notificacoes.services import varrer as varrer_notificacoes
from contas.models import PerfilCliente
from fornecedores.models import Empresa, Fornecedor, Profissional
from notificacoes.models import MensagemEnviada, StatusEntrega, TipoMensagem
from nucleo import parametros, worker
from nucleo.tempo import fuso_parede
from pets.models import Raca
from pets.services import criar_pet
from tests.apoio_agenda import HOJE, corrida
from tests.apoio_celular import celular_unico

URL = "/painel/agenda/"


def local_(hora, minuto=0, dia=HOJE):
    return datetime.datetime.combine(dia, datetime.time(hora, minuto), tzinfo=fuso_parede())


def _cliente(nome):
    usuario = get_user_model().objects.create_user(username=nome, first_name=nome.capitalize())
    return PerfilCliente.objects.create(user=usuario, telefone=celular_unico())


def _agendar(fornecedor, nome, inicio, *, profissional=None, van=None, reserva=None, minutos=45, regiao=None):
    cliente = reserva.cliente if reserva else _cliente(nome)
    pet = criar_pet(
        cliente=cliente,
        nome=nome.capitalize(),
        especie="CAO",
        raca=Raca.objects.get(nome="Labrador Retriever", especie="CAO"),
        peso_kg="30.00",
        data_nascimento=datetime.date(2022, 1, 1),
    )
    parada = None
    if van is not None:
        parada = ParadaMovel.objects.create(
            fornecedor=fornecedor, regiao=regiao, data=HOJE, horario_inicio=inicio.astimezone(fuso_parede()).time(), vagas=1
        )
    reserva = reserva or Reserva.objects.create(fornecedor=fornecedor, cliente=cliente)
    return Agendamento.objects.create(
        reserva=reserva,
        pet=pet,
        profissional=profissional,
        van=van,
        parada_movel=parada,
        inicio=inicio,
        fim=inicio + datetime.timedelta(minutes=minutos),
        status=StatusAgendamento.AGENDADO,
        valor_centavos=9000,
        porte=pet.porte,
        pelagem=pet.pelagem,
        peso_kg=pet.peso_kg,
        condicoes_aplicadas=[],
        buffer_minutos=0,
    )


@pytest.fixture
def d(duas_empresas, relogio):
    Fornecedor.objects.filter(pk=duas_empresas.fornecedor_a_movel.pk).update(deslocamento_medio_minutos=15)
    duas_empresas.relogio = relogio
    duas_empresas.bob = _agendar(duas_empresas.fornecedor_a_fixo, "bob", local_(10), profissional=duas_empresas.profissional_a)
    return duas_empresas


def _varrer(d, hora, minuto=0):
    d.relogio.momento = local_(hora, minuto)
    return atraso.varrer_consulta_de_atraso(d.relogio.momento)


def _consultas(agendamento):
    return list(
        MensagemEnviada.objects.filter(
            reserva=agendamento.reserva_id, agendamento__isnull=True, tipo=TipoMensagem.ATRASO_1H30
        )
    )


def _eventos(agendamento):
    return list(
        AgendamentoEvento.objects.filter(
            agendamento=agendamento, tipo=TipoEvento.ATRASO_INFORMADO, dados__has_key="consulta"
        ).order_by("id")
    )


def _html(client, membro):
    client.force_login(membro.user)
    resposta = client.get(URL, {"dia": HOJE.isoformat()})
    assert resposta.status_code == 200
    return resposta.content.decode()


def _consultar(client, membro, agendamento):
    client.force_login(membro.user)
    return client.post(f"{URL}atendimentos/{agendamento.uuid}/consultar/", {"dia": HOJE.isoformat()})


def _cartao(membro, agendamento, momento):
    for unidade in agenda_do_dia(membro, HOJE, momento):
        for cartao in unidade.cartoes:
            if cartao.agendamento.pk == agendamento.pk:
                return unidade, cartao
    raise AssertionError("cartão fora da agenda")


# ─── a consulta automática (§7.1, §7.5) ───


def test_consulta_sai_na_1h30_do_combinado_sem_nenhum_toque_do_fornecedor(d):
    """Ninguém tocou em nada no dia: às 11h29 nada; às 11h30 o tutor é consultado."""
    assert _varrer(d, 11, 29) == []
    assert _consultas(d.bob) == []

    consultas = _varrer(d, 11, 30)

    assert [m.reserva_id for m in consultas] == [d.bob.reserva_id]
    [mensagem] = _consultas(d.bob)
    assert mensagem.status_entrega == StatusEntrega.SIMULADA
    assert mensagem.enviada_em == local_(11, 30)
    assert mensagem.template == MotivoAtraso.GENERICO  # Pet Shop: não há fila de van para medir
    [evento] = _eventos(d.bob)
    assert evento.ator_tipo == AtorTipo.SISTEMA and evento.ator_user is None
    assert evento.origem == Origem.SISTEMA  # perguntar não é cancelar (§7.3)
    assert evento.dados == {"consulta": atraso.AUTOMATICA, "minutos": 90, "motivo": MotivoAtraso.GENERICO}
    # O combinado não muda, e o agendamento segue esperando a resposta (T-033).
    d.bob.refresh_from_db()
    assert (d.bob.inicio, d.bob.status) == (local_(10), StatusAgendamento.AGENDADO)


def test_rodar_de_novo_nao_repete_a_consulta(d):
    _varrer(d, 11, 30)
    assert _varrer(d, 11, 31) == []
    assert _varrer(d, 13, 0) == []
    assert len(_consultas(d.bob)) == 1 and len(_eventos(d.bob)) == 1


def test_consulta_mede_contra_o_combinado_e_nao_contra_o_previsto(d):
    """§7.2, o sapo na panela: a fila da van desliza de 20 em 20 min — o previsto
    anda sempre perto de agora, e a 1h30 sobre o PREVISTO nunca chegaria. Contra
    o combinado, ela chega às 11h30."""
    thor = _agendar(d.fornecedor_a_movel, "thor", local_(10), van=d.van_a, regiao=d.regiao)
    for hora, minuto in ((10, 20), (10, 40), (11, 0), (11, 20)):
        d.relogio.momento = local_(hora, minuto)
        deslize.andar_fila_da_van(d.van_a.pk, HOJE, d.relogio.momento, avisar=False)
        thor.refresh_from_db()
        assert thor.inicio_previsto == local_(hora, minuto)  # nunca mais de 1 min à frente de agora
        assert _consultas(thor) == []

    _varrer(d, 11, 30)

    [mensagem] = _consultas(thor)
    # A van não chegou e é o primeiro do dia: o motivo (N9) é o genérico.
    assert mensagem.template == MotivoAtraso.GENERICO


def test_previsto_atrasado_nao_antecipa_a_consulta(d):
    """A previsão de 11h40 (+1h40 sobre o combinado) às 10h30 não consulta ninguém:
    quem decide é o relógio contra o combinado."""
    Agendamento.objects.filter(pk=d.bob.pk).update(
        inicio_previsto=local_(11, 40), fim_previsto=local_(12, 25)
    )
    assert _varrer(d, 10, 30) == []
    assert _consultas(d.bob) == []


def test_chegou_mas_nao_comecou_tambem_e_consultado(d):
    """§7.5: o gatilho é seguir em AGENDADO — o *"Chegou"* não é início do atendimento."""
    Agendamento.objects.filter(pk=d.bob.pk).update(chegada_real=local_(10))
    _varrer(d, 11, 30)
    assert len(_consultas(d.bob)) == 1


@pytest.mark.parametrize(
    "status", [StatusAgendamento.EM_ANDAMENTO, StatusAgendamento.CONCLUIDO, StatusAgendamento.CANCELADO]
)
def test_quem_saiu_de_agendado_nao_e_consultado(d, status):
    Agendamento.objects.filter(pk=d.bob.pk).update(status=status)
    assert _varrer(d, 11, 30) == []
    assert _consultas(d.bob) == []


def test_so_no_dia_do_atendimento(d):
    """O que ficou AGENDADO de ontem não vira pergunta hoje — e a primeira passada
    em produção não consulta o histórico."""
    ontem = _agendar(d.fornecedor_a_fixo, "lua", local_(10, dia=HOJE - datetime.timedelta(days=1)),
                     profissional=d.profissional_a)
    _varrer(d, 11, 30)
    assert _consultas(ontem) == []
    assert len(_consultas(d.bob)) == 1


def test_dois_pets_da_mesma_reserva_sao_uma_consulta(d):
    """§1.1 — uma mensagem por reserva. O Rex, da mesma reserva às 10h45, também
    passou da 1h30 às 12h15: a reserva já foi consultada e nada repete."""
    rex = _agendar(d.fornecedor_a_fixo, "rex", local_(10, 45), profissional=d.profissional_a, reserva=d.bob.reserva)
    _varrer(d, 11, 30)
    assert len(_consultas(d.bob)) == 1
    assert len(_eventos(d.bob)) == 1 and _eventos(rex) == []

    _varrer(d, 12, 15)
    assert len(_consultas(d.bob)) == 1
    assert _eventos(rex) == []


def test_dois_pets_atrasados_na_mesma_passada_entram_os_dois_no_log(d):
    """Bob e Rex, da mesma reserva, os dois às 10h (Amanda e Rafael): uma pergunta
    só, e o `ATRASO_INFORMADO` nos dois — a pergunta cita os dois pets (§1.1)."""
    rafael = Profissional.objects.create(fornecedor=d.fornecedor_a_fixo, nome="Rafael", funcao=Profissional.Funcao.ATENDE)
    rex = _agendar(d.fornecedor_a_fixo, "rex", local_(10), profissional=rafael, reserva=d.bob.reserva)
    _varrer(d, 11, 30)
    assert len(_consultas(d.bob)) == 1
    assert len(_eventos(d.bob)) == 1 and len(_eventos(rex)) == 1


def test_os_limites_sao_parametros(d, monkeypatch):
    """Trocar o valor no registro muda a régua — ninguém tem 90 ou 60 fixo no código."""
    registro = dict(parametros.REGISTRO)
    registro["ATRASO_CONSULTA_MINUTOS"] = parametros.Parametro(120, "teste", "teste")
    registro["ATRASO_AVISO_PAINEL_MINUTOS"] = parametros.Parametro(30, "teste", "teste")
    monkeypatch.setattr(parametros, "REGISTRO", registro)

    assert _varrer(d, 11, 30) == []
    assert len(_varrer(d, 12, 0)) == 1
    assert atraso.momento_do_aviso(d.bob) == local_(10, 30)


def test_os_valores_de_partida_sao_90_e_60():
    assert parametros.parametro("ATRASO_CONSULTA_MINUTOS") == 90
    assert parametros.parametro("ATRASO_AVISO_PAINEL_MINUTOS") == 60


def test_uma_reserva_que_falha_nao_segura_as_outras(d, monkeypatch):
    outro = _agendar(d.fornecedor_a_fixo, "lua", local_(8, 30), profissional=d.profissional_a)
    original = atraso.consultar_reserva

    def quebra_a_do_bob(reserva_id, momento=None):
        if reserva_id == d.bob.reserva_id:
            raise ValueError("estourou")
        return original(reserva_id, momento)

    monkeypatch.setattr(atraso, "consultar_reserva", quebra_a_do_bob)
    d.relogio.momento = local_(11, 30)
    with pytest.raises(RuntimeError, match="1 reserva"):
        atraso.varrer_consulta_de_atraso(d.relogio.momento)
    assert len(_consultas(outro)) == 1


def test_o_worker_agenda_a_varredura_a_cada_minuto():
    [agendada] = [a for a in worker.AGENDAMENTOS if a["func"].endswith("tarefa_da_consulta")]
    assert agendada["minutos"] == 1


# ─── o aviso de 1h e "Atrasado" (§7.6, C8) ───


def test_aviso_de_1h_so_no_painel_e_30_min_antes_da_consulta(client, d):
    d.relogio.momento = local_(10, 59)
    assert 'data-aviso-atraso' not in _html(client, d.membro_dono_a)

    d.relogio.momento = local_(11, 0)
    html = _html(client, d.membro_dono_a)
    assert f'data-aviso-atraso="{d.bob.uuid}"' in html
    assert "O atendimento de Bob com Amanda está 1h atrasado." in html
    assert "às 11h30 ele será consultado sobre remarcar" in html
    assert 'data-status="ATRASADO"' in html and "1 atrasado" in html
    # Só no painel: as três varreduras do worker rodam na faixa do aviso e nada
    # sai ao tutor por causa dele — nem a consulta, nem evento de consulta.
    for minuto in (0, 29):
        d.relogio.momento = local_(11, minuto)
        atraso.varrer_consulta_de_atraso(d.relogio.momento)
        varrer_notificacoes(d.relogio.momento)
        deslize.varrer_deslize(d.relogio.momento)
    assert not MensagemEnviada.objects.filter(tipo=TipoMensagem.ATRASO_1H30).exists()
    assert not MensagemEnviada.objects.filter(reserva=d.bob.reserva_id).exclude(
        tipo__in=(TipoMensagem.M1, TipoMensagem.M2, TipoMensagem.M3, TipoMensagem.M4)
    ).exists()
    assert _eventos(d.bob) == []


def test_com_chegou_nao_ha_aviso_de_1h(client, d):
    """O aviso fala do mesmo cartão que diz "Atrasado": com "Chegou", nenhum dos dois.
    A consulta de 1h30, essa, continua valendo (§7.5)."""
    Agendamento.objects.filter(pk=d.bob.pk).update(chegada_real=local_(10, 50))
    d.relogio.momento = local_(11, 0)
    assert "data-aviso-atraso" not in _html(client, d.membro_dono_a)


def test_aviso_some_na_1h30_mesmo_sem_varredura(client, d):
    d.relogio.momento = local_(11, 30)
    html = _html(client, d.membro_dono_a)
    assert "data-aviso-atraso" not in html and 'data-status="ATRASADO"' in html


def test_aviso_de_1h_some_depois_da_consulta(client, d):
    _varrer(d, 11, 30)
    html = _html(client, d.membro_dono_a)
    assert "data-aviso-atraso" not in html
    assert 'data-status="ATRASADO"' in html  # o cartão continua atrasado
    assert "O tutor já foi consultado sobre o atraso." in html


def test_aviso_da_van_fala_da_van(client, d):
    thor = _agendar(d.fornecedor_a_movel, "thor", local_(10), van=d.van_a, regiao=d.regiao)
    d.relogio.momento = local_(11, 5)
    html = _html(client, d.membro_dono_a)
    assert f'data-aviso-atraso="{thor.uuid}"' in html
    assert "A Van A está 1h atrasada no atendimento de Thor." in html


def test_atrasado_so_sem_chegada_e_so_depois_de_1h(d):
    _, cartao = _cartao(d.membro_dono_a, d.bob, local_(10, 59))
    assert not cartao.atrasado and cartao.status_na_tela == "AGUARDANDO"
    _, cartao = _cartao(d.membro_dono_a, d.bob, local_(11, 0))
    assert cartao.atrasado and cartao.rotulo_do_status == "Atrasado"
    assert cartao.passo == "chegou"  # a fila não muda por isso

    Agendamento.objects.filter(pk=d.bob.pk).update(chegada_real=local_(11, 1))
    _, cartao = _cartao(d.membro_dono_a, d.bob, local_(11, 2))
    assert not cartao.atrasado and cartao.status_na_tela == "CHEGOU"


def test_empresa_b_nao_ve_o_aviso_da_a(client, d):
    d.relogio.momento = local_(11, 0)
    html = _html(client, d.membro_dono_b)
    assert "data-aviso-atraso" not in html and "Bob" not in html


# ─── a antecipação à mão (§7.5) ───


def test_dono_pergunta_a_mao_e_a_automatica_nao_repete(client, d):
    d.relogio.momento = local_(10, 20)
    resposta = _consultar(client, d.membro_dono_a, d.bob)

    assert resposta.status_code == 302
    assert "Pergunta enviada ao tutor de Bob." in [str(m) for m in get_messages(resposta.wsgi_request)]
    [mensagem] = _consultas(d.bob)
    assert mensagem.enviada_em == local_(10, 20)
    [evento] = _eventos(d.bob)
    assert evento.ator_user == d.membro_dono_a.user and evento.ator_tipo == AtorTipo.FORNECEDOR
    assert evento.dados["consulta"] == atraso.MANUAL and evento.dados["minutos"] == 20

    assert _varrer(d, 11, 30) == []
    assert len(_consultas(d.bob)) == 1


def test_pergunta_a_mao_duas_vezes_volta_com_mensagem(client, d):
    d.relogio.momento = local_(10, 20)
    _consultar(client, d.membro_dono_a, d.bob)
    resposta = _consultar(client, d.membro_dono_a, d.bob)
    assert "O tutor de Bob já foi consultado sobre o atraso." in [str(m) for m in get_messages(resposta.wsgi_request)]
    assert len(_consultas(d.bob)) == 1


def test_pergunta_a_mao_so_para_quem_espera_hoje(d):
    Agendamento.objects.filter(pk=d.bob.pk).update(status=StatusAgendamento.EM_ANDAMENTO)
    d.relogio.momento = local_(10, 20)
    with pytest.raises(AcaoRecusada):
        atraso.consultar_a_mao(d.membro_dono_a, d.bob.uuid, d.relogio.momento)
    assert _consultas(d.bob) == []


def test_pergunta_a_mao_de_outro_dia_e_recusada(d):
    amanha = _agendar(d.fornecedor_a_fixo, "lua", local_(10, dia=HOJE + datetime.timedelta(days=1)),
                      profissional=d.profissional_a)
    d.relogio.momento = local_(10, 20)
    with pytest.raises(AcaoRecusada):
        atraso.consultar_a_mao(d.membro_dono_a, amanha.uuid, d.relogio.momento)
    assert _consultas(amanha) == []


def test_a_liberacao_e_da_empresa_e_nao_global(client, d):
    """A empresa B liberada não libera o operador da A."""
    Empresa.objects.filter(pk=d.empresa_b.pk).update(operador_consulta_atraso=True)
    d.relogio.momento = local_(10, 20)
    assert _consultar(client, d.membro_operador_a_fixo, d.bob).status_code == 403


def test_operador_liberado_nao_alcanca_outra_unidade_da_empresa(client, d):
    """§16.1, segundo nível: o operador da loja não consulta o tutor da van."""
    Empresa.objects.filter(pk=d.empresa_a.pk).update(operador_consulta_atraso=True)
    thor = _agendar(d.fornecedor_a_movel, "thor", local_(10), van=d.van_a, regiao=d.regiao)
    d.relogio.momento = local_(10, 20)
    assert _consultar(client, d.membro_operador_a_fixo, thor).status_code == 404
    assert _consultas(thor) == []


def test_operador_sem_liberacao_e_recusado_e_com_ela_manda(client, d):
    d.relogio.momento = local_(10, 20)
    assert _consultar(client, d.membro_operador_a_fixo, d.bob).status_code == 403
    assert _consultas(d.bob) == []
    assert "data-consultar" not in _html(client, d.membro_operador_a_fixo)

    Empresa.objects.filter(pk=d.empresa_a.pk).update(operador_consulta_atraso=True)

    assert 'data-consultar' in _html(client, d.membro_operador_a_fixo)
    assert _consultar(client, d.membro_operador_a_fixo, d.bob).status_code == 302
    [evento] = _eventos(d.bob)
    assert evento.ator_user == d.membro_operador_a_fixo.user


def test_a_liberacao_nasce_desligada(d):
    assert Empresa.objects.get(pk=d.empresa_a.pk).operador_consulta_atraso is False


def test_empresa_b_nao_consulta_o_tutor_da_a(client, d):
    d.relogio.momento = local_(10, 20)
    assert _consultar(client, d.membro_dono_b, d.bob).status_code == 404
    assert _consultas(d.bob) == []


def test_get_nao_consulta(client, d):
    client.force_login(d.membro_dono_a.user)
    d.relogio.momento = local_(10, 20)
    assert client.get(f"{URL}atendimentos/{d.bob.uuid}/consultar/").status_code == 405
    assert _consultas(d.bob) == []


def test_botao_so_no_atendimento_que_ja_se_sabe_atrasado(d):
    """Antes do combinado e sem deslize, nada; com a fila deslizada, ou depois do
    combinado, o botão; com a reserva consultada, some."""
    _, cartao = _cartao(d.membro_dono_a, d.bob, local_(9, 30))
    assert not cartao.consultar
    Agendamento.objects.filter(pk=d.bob.pk).update(inicio_previsto=local_(10, 30), fim_previsto=local_(11, 15))
    _, cartao = _cartao(d.membro_dono_a, d.bob, local_(9, 30))
    assert cartao.consultar
    _varrer(d, 11, 30)
    _, cartao = _cartao(d.membro_dono_a, d.bob, local_(11, 30))
    assert not cartao.consultar and cartao.consultado


# ─── a liberação nas configurações do dono ───


def test_so_o_dono_liga_a_liberacao_da_propria_empresa(client, d):
    client.force_login(d.membro_operador_a_fixo.user)
    assert client.get("/painel/configuracoes/").status_code == 403
    assert client.post("/painel/configuracoes/", {"ligado": "1"}).status_code == 403

    client.force_login(d.membro_dono_b.user)
    client.post("/painel/configuracoes/", {"ligado": "1"})
    assert Empresa.objects.get(pk=d.empresa_a.pk).operador_consulta_atraso is False
    assert Empresa.objects.get(pk=d.empresa_b.pk).operador_consulta_atraso is True

    client.force_login(d.membro_dono_a.user)
    assert 'aria-checked="false"' in client.get("/painel/configuracoes/").content.decode()
    client.post("/painel/configuracoes/", {"ligado": "1"})
    assert Empresa.objects.get(pk=d.empresa_a.pk).operador_consulta_atraso is True
    assert 'aria-checked="true"' in client.get("/painel/configuracoes/").content.decode()
    client.post("/painel/configuracoes/", {"ligado": "0"})
    assert Empresa.objects.get(pk=d.empresa_a.pk).operador_consulta_atraso is False


def test_tutor_nao_abre_as_configuracoes(client, d):
    client.force_login(d.bob.reserva.cliente.user)
    assert client.get("/painel/configuracoes/").status_code == 403


# ─── concorrência ───


@pytest.mark.django_db(transaction=True, serialized_rollback=True)
def test_consulta_espera_o_comecar_banho_e_nao_sai_sobre_o_atendimento_que_comecou(d):
    """O *"Começar banho"* trava o agendamento; a varredura que chega no meio espera
    o commit, relê o estado e não consulta."""
    Agendamento.objects.filter(pk=d.bob.pk).update(chegada_real=local_(10))
    d.relogio.momento = local_(11, 30)

    de_t1, de_t2 = corrida(
        lambda: comecar_atendimento(d.membro_dono_a, d.bob.uuid, local_(11, 30)),
        lambda: atraso.consultar_reserva(d.bob.reserva_id, local_(11, 30)),
    )

    assert isinstance(de_t1, Agendamento), de_t1
    assert de_t2 is None, de_t2
    assert _consultas(d.bob) == []
    d.bob.refresh_from_db()
    assert d.bob.status == StatusAgendamento.EM_ANDAMENTO


def test_a_trava_do_banco_segura_a_segunda_consulta(d, monkeypatch):
    """Sem a pré-checagem, o UNIQUE parcial (`mensagem_unica_por_reserva`) segura:
    a segunda consulta volta `None`, sem segunda linha e sem evento a mais."""
    _varrer(d, 11, 30)
    monkeypatch.setattr(atraso, "reservas_a_consultar", lambda momento: [d.bob.reserva_id])
    original = QuerySet.exists
    chamadas = []

    def primeira_mente(self):
        chamadas.append(1)
        return False if len(chamadas) == 1 else original(self)

    monkeypatch.setattr(QuerySet, "exists", primeira_mente)
    assert atraso.consultar_reserva(d.bob.reserva_id, local_(11, 31)) is None
    monkeypatch.setattr(QuerySet, "exists", original)
    assert len(_consultas(d.bob)) == 1 and len(_eventos(d.bob)) == 1


@pytest.mark.django_db(transaction=True, serialized_rollback=True)
def test_dono_e_varredura_no_mesmo_instante_fazem_uma_consulta(d):
    """O toque do dono segura a reserva; a varredura espera, acorda com a consulta
    gravada e não repete — uma linha, um evento, nenhuma exceção."""
    d.relogio.momento = local_(11, 30)

    de_t1, de_t2 = corrida(
        lambda: atraso.consultar_a_mao(d.membro_dono_a, d.bob.uuid, local_(11, 30)),
        lambda: atraso.consultar_reserva(d.bob.reserva_id, local_(11, 30)),
    )

    assert isinstance(de_t1, Agendamento), de_t1
    assert de_t2 is None, de_t2
    assert len(_consultas(d.bob)) == 1
    [evento] = _eventos(d.bob)
    assert evento.dados["consulta"] == atraso.MANUAL
