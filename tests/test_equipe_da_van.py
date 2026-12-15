"""Equipe da van no dia — T-090 (G134 · `docs/arch/telas.md` §17.11.12 ·
`fila-do-dia.html` F12–F22 · `docs/arch/modelagem-dados.md` §3.5.5.11).

O que se prova, por risco:
- **a regra da equipe efetiva**: a troca vale a partir de um atendimento e só dali
  em diante, até a próxima troca; a declaração mais nova ganha;
- **quem atendeu não é o login**: o cartão concluído diz a equipe da van, mesmo
  que outro login tenha tocado *"Concluir"*;
- **a correção fica no log**: dono e `OPERADOR` corrigem um dia passado, sem regra
  nova de permissão; a linha nova guarda autor e hora, a equipe anterior continua
  no banco (append-only, por trigger) e o cartão diz quem corrigiu e quem estava;
- **o que é recusado**: profissional de outra empresa ou de outra unidade (§16.1),
  sem a função, inativo; atendimento de outra van; dia futuro; van de outra
  empresa é 404;
- **o que NÃO trava**: *"na Van 2 hoje"* é aviso; sem equipe, o aviso aparece e o
  *"Concluir"* segue funcionando — o atendimento fica *"Equipe não informada"*;
- **no Pet Shop nada muda**.

O relógio é o da suíte: quarta, 16/09/2026, 9h de parede.
"""

import datetime

import pytest
from django.db import connection
from psycopg.errors import CheckViolation, RestrictViolation

from agendamentos.models import Agendamento, EquipeVan, ParadaMovel, StatusAgendamento
from agendamentos.services import equipe_da_van as servico
from agendamentos.services.agenda_do_dia import agenda_do_dia
from agendamentos.services.fila_do_dia import concluir_atendimento
from contas.models import Membro
from django.contrib.auth import get_user_model
from fornecedores.models import Profissional, Van
from tests.apoio_agenda import HOJE, deve_falhar_com
from tests.test_fila_do_dia import _agendar, _mensagens, local_

URL = "/painel/agenda/"
ONTEM = HOJE - datetime.timedelta(days=1)


@pytest.fixture
def m(duas_empresas, relogio):
    """O móvel da empresa A com a Van A e a Van A2, a Paula (atende e dirige), o
    Rui (dirige), o Caio (atende), e um `OPERADOR` preso ao móvel. Hoje, na Van A:
    Mel às 10h, Bob às 11h, Thor às 14h, Lulu às 15h."""
    d = duas_empresas
    d.relogio = relogio
    movel = d.fornecedor_a_movel
    d.van_2 = Van.objects.create(fornecedor=movel, apelido="Van A2", placa="AAA2A22")
    d.paula = Profissional.objects.create(fornecedor=movel, nome="Paula", atende=True, dirige=True)
    d.rui = Profissional.objects.create(fornecedor=movel, nome="Rui", dirige=True)
    d.caio = Profissional.objects.create(fornecedor=movel, nome="Caio", atende=True)
    d.operador = Membro.objects.create(
        user=get_user_model().objects.create_user(username="amovel.balcao"),
        empresa=d.empresa_a,
        fornecedor=movel,
        papel=Membro.Papel.OPERADOR,
    )
    parada = ParadaMovel.objects.create(
        fornecedor=movel, regiao=d.regiao, data=HOJE, horario_inicio=datetime.time(10), vagas=8
    )
    d.parada = parada
    d.mel = _agendar(movel, "mel", local_(10), van=d.van_a, parada=parada)
    d.bob = _agendar(movel, "bob", local_(11), van=d.van_a, parada=parada)
    d.thor = _agendar(movel, "thor", local_(14), van=d.van_a, parada=parada)
    d.lulu = _agendar(movel, "lulu", local_(15), van=d.van_a, parada=parada)
    return d


def _informar(m, membro, motorista, atende, a_partir_de=None, dia=HOJE, van=None):
    return servico.informar_equipe(
        membro,
        (van or m.van_a).uuid,
        dia,
        motorista.uuid,
        atende.uuid,
        a_partir_de.uuid if a_partir_de else None,
    )


def _equipes(m, membro=None, dia=HOJE):
    [unidade] = [a for a in agenda_do_dia(membro or m.membro_dono_a, dia) if a.movel]
    return unidade


def _do(unidade, agendamento):
    return next(c for c in unidade.cartoes if c.agendamento.pk == agendamento.pk).equipe


def _concluir(agendamento, quando):
    agendamento.status = StatusAgendamento.CONCLUIDO
    agendamento.inicio_real = agendamento.inicio
    agendamento.fim_real = quando
    agendamento.save(update_fields=["status", "inicio_real", "fim_real"])


def _post(client, membro, van, **dados):
    client.force_login(membro.user)
    return client.post(f"{URL}vans/{van.uuid}/equipe/", {"dia": HOJE.isoformat(), **dados})


def _html(client, membro, **params):
    client.force_login(membro.user)
    resposta = client.get(URL, params)
    assert resposta.status_code == 200
    return resposta.content.decode()


# ─── a equipe ───


def test_a_mesma_pessoa_dirige_e_atende(m):
    equipe = _informar(m, m.membro_dono_a, m.paula, m.paula)

    assert (equipe.motorista, equipe.atende, equipe.a_partir_de, equipe.data) == (m.paula, m.paula, None, HOJE)
    assert servico.rotulo(equipe) == "Dirige e atende: Paula"
    assert servico.rotulo_no_passado(equipe) == "Atendeu e dirigiu: Paula"


def test_duas_pessoas_e_o_autor_e_a_hora_ficam_registrados(m):
    m.relogio.momento = local_(8, 50)
    equipe = _informar(m, m.operador, m.rui, m.caio)

    assert (equipe.motorista, equipe.atende) == (m.rui, m.caio)
    assert equipe.registrada_por == m.operador.user and equipe.criado_em == local_(8, 50)
    assert servico.rotulo_no_passado(equipe) == "Atendeu: Caio · Dirigiu: Rui"


@pytest.mark.parametrize(
    "campo, mensagem",
    [("motorista", servico.MENSAGEM_MOTORISTA), ("atende", servico.MENSAGEM_ATENDE)],
)
def test_profissional_de_outra_empresa_e_recusado(m, campo, mensagem):
    de_fora = Profissional.objects.create(fornecedor=m.fornecedor_b_movel, nome="Beto", atende=True, dirige=True)
    pessoas = {"motorista": m.paula, "atende": m.paula, campo: de_fora}

    with pytest.raises(servico.EquipeRecusada, match=mensagem):
        _informar(m, m.membro_dono_a, pessoas["motorista"], pessoas["atende"])
    assert not EquipeVan.objects.exists()


def test_profissional_de_outra_unidade_da_mesma_empresa_e_recusado(m):
    """A Amanda é do Pet Shop da empresa A, não da van."""
    with pytest.raises(servico.EquipeRecusada, match=servico.MENSAGEM_ATENDE):
        _informar(m, m.membro_dono_a, m.paula, m.profissional_a)


def test_quem_dirige_precisa_dirigir_e_quem_atende_precisa_atender(m):
    with pytest.raises(servico.EquipeRecusada, match=servico.MENSAGEM_MOTORISTA):
        _informar(m, m.membro_dono_a, m.caio, m.caio)
    with pytest.raises(servico.EquipeRecusada, match=servico.MENSAGEM_ATENDE):
        _informar(m, m.membro_dono_a, m.rui, m.rui)
    assert not EquipeVan.objects.exists()


def test_pessoa_inativa_e_recusada(m):
    m.rui.ativo = False
    m.rui.save(update_fields=["ativo"])
    with pytest.raises(servico.EquipeRecusada, match=servico.MENSAGEM_MOTORISTA):
        _informar(m, m.membro_dono_a, m.rui, m.caio)


def test_atendimento_de_outra_van_ou_de_outro_dia_e_recusado(m):
    outra_van = _agendar(m.fornecedor_a_movel, "kiko", local_(12), van=m.van_2, parada=m.parada)
    with pytest.raises(servico.EquipeRecusada, match=servico.MENSAGEM_ATENDIMENTO):
        _informar(m, m.membro_dono_a, m.paula, m.paula, a_partir_de=outra_van)
    with pytest.raises(servico.EquipeRecusada, match=servico.MENSAGEM_ATENDIMENTO):
        _informar(m, m.membro_dono_a, m.paula, m.paula, a_partir_de=m.thor, dia=ONTEM)


def test_dia_futuro_e_recusado(m):
    with pytest.raises(servico.EquipeRecusada, match="no dia do atendimento"):
        _informar(m, m.membro_dono_a, m.paula, m.paula, dia=HOJE + datetime.timedelta(days=1))


def test_van_de_outra_empresa_e_404(client, m):
    beto = Profissional.objects.create(fornecedor=m.fornecedor_b_movel, nome="Beto", atende=True, dirige=True)

    resposta = _post(client, m.membro_dono_a, m.van_b, motorista=str(beto.uuid), atende=str(beto.uuid))

    assert resposta.status_code == 404
    assert not EquipeVan.objects.exists()


# ─── a troca a partir de um atendimento ───


def test_a_troca_muda_so_os_atendimentos_dali_em_diante(m):
    m.relogio.momento = local_(8)
    _informar(m, m.membro_dono_a, m.paula, m.paula)
    m.relogio.momento = local_(13, 5)
    _informar(m, m.operador, m.rui, m.caio, a_partir_de=m.thor)

    unidade = _equipes(m)
    texto = {a.pet.nome: _do(unidade, a).texto_agora for a in (m.mel, m.bob, m.thor, m.lulu)}

    assert texto == {
        "Mel": "Dirige e atende: Paula",
        "Bob": "Dirige e atende: Paula",
        "Thor": "Dirige: Rui · Atende: Caio",
        "Lulu": "Dirige: Rui · Atende: Caio",
    }
    equipe = unidade.equipe_da(m.van_a)
    assert [(t.desde, t.texto) for t in equipe.trechos] == [
        (None, "Dirige e atende: Paula"),
        (m.thor, "Dirige: Rui · Atende: Caio"),
    ]
    assert equipe.rodape == "Trocada às 13h05, pelo login amovel.balcao"
    assert _do(unidade, m.lulu).desde == m.thor


def test_a_troca_mais_nova_ganha_ate_a_proxima_troca(m):
    """Troca a partir da Lulu e, depois, a partir do Bob: o Bob em diante fica com
    a última — a troca vale do atendimento escolhido até o fim do dia."""
    m.relogio.momento = local_(8)
    _informar(m, m.membro_dono_a, m.paula, m.paula)
    m.relogio.momento = local_(8, 10)
    _informar(m, m.membro_dono_a, m.rui, m.caio, a_partir_de=m.lulu)
    m.relogio.momento = local_(8, 20)
    _informar(m, m.membro_dono_a, m.paula, m.caio, a_partir_de=m.bob)

    unidade = _equipes(m)

    assert [_do(unidade, a).equipe.motorista for a in (m.mel, m.bob, m.thor, m.lulu)] == [m.paula] * 4
    assert [_do(unidade, a).equipe.atende for a in (m.mel, m.bob, m.thor, m.lulu)] == [m.paula, m.caio, m.caio, m.caio]


def test_a_equipe_vale_por_atendimento_nao_pelo_relogio(m):
    """A troca registrada às 16h, a partir do Thor (14h), vale para o Thor — o
    registro depois do fato é o caso de uso (F15)."""
    m.relogio.momento = local_(8)
    _informar(m, m.membro_dono_a, m.paula, m.paula)
    m.relogio.momento = local_(16)
    _informar(m, m.membro_dono_a, m.rui, m.caio, a_partir_de=m.thor)

    assert _do(_equipes(m), m.thor).equipe.motorista == m.rui


# ─── quem atendeu ───


def test_o_concluido_mostra_a_equipe_da_van_e_nao_o_login(client, m):
    """O dono tocou *"Concluir"*; quem atendeu foi a equipe que o operador informou."""
    m.relogio.momento = local_(8)
    _informar(m, m.operador, m.rui, m.caio)
    m.relogio.momento = local_(10)
    m.mel.status = StatusAgendamento.EM_ANDAMENTO
    m.mel.chegada_real = m.mel.inicio_real = local_(10)
    m.mel.save(update_fields=["status", "chegada_real", "inicio_real"])
    m.relogio.momento = local_(11)
    concluir_atendimento(m.membro_dono_a, m.mel.uuid)
    m.relogio.momento = local_(11, 30)

    html = _html(client, m.membro_dono_a, recurso=str(m.van_a.uuid))

    assert "Atendeu: Caio · Dirigiu: Rui" in html
    assert "dono_a" not in html


def test_concluir_sem_equipe_nao_trava_e_fica_nao_informada(client, m):
    m.relogio.momento = local_(10)
    m.mel.status = StatusAgendamento.EM_ANDAMENTO
    m.mel.chegada_real = local_(10)
    m.mel.inicio_real = local_(10)
    m.mel.save(update_fields=["status", "chegada_real", "inicio_real"])

    html = _html(client, m.membro_dono_a, recurso=str(m.van_a.uuid))
    assert "Equipe da Van A não informada" in html
    assert "data-equipe-na-conclusao" in html

    client.force_login(m.operador.user)
    resposta = client.post(f"{URL}atendimentos/{m.mel.uuid}/concluir/", {"dia": HOJE.isoformat()})
    m.mel.refresh_from_db()

    assert resposta.status_code == 302 and m.mel.status == StatusAgendamento.CONCLUIDO
    assert _do(_equipes(m), m.mel).equipe is None
    assert "data-quem-atendeu-nao-informado" in _html(client, m.membro_dono_a, recurso=str(m.van_a.uuid))


def test_informar_depois_de_concluir_nao_e_correcao(m):
    """F12: *"até alguém informar, mesmo depois"* — não havia equipe a corrigir."""
    _concluir(m.mel, local_(11))
    m.relogio.momento = local_(12)
    _informar(m, m.operador, m.paula, m.paula)

    registro = _do(_equipes(m), m.mel)

    assert registro.texto == "Atendeu e dirigiu: Paula" and registro.correcao is None


# ─── corrigir um dia passado ───


@pytest.fixture
def ontem(m):
    """Ontem, na Van A: Fred às 14h e Mia às 15h30, concluídos, com a Paula
    informada às 8h pelo operador."""
    parada = ParadaMovel.objects.create(
        fornecedor=m.fornecedor_a_movel, regiao=m.regiao, data=ONTEM, horario_inicio=datetime.time(14), vagas=4
    )
    m.fred = _agendar(m.fornecedor_a_movel, "fred", local_(14, dia=ONTEM), van=m.van_a, parada=parada)
    m.mia = _agendar(m.fornecedor_a_movel, "mia", local_(15, 30, dia=ONTEM), van=m.van_a, parada=parada)
    m.relogio.momento = local_(8, dia=ONTEM)
    m.antes = _informar(m, m.operador, m.paula, m.paula, dia=ONTEM)
    _concluir(m.fred, local_(15, dia=ONTEM))
    _concluir(m.mia, local_(16, 30, dia=ONTEM))
    m.relogio.momento = local_(9, 10)
    return m


@pytest.mark.parametrize("quem, autor", [("membro_dono_a", "dono"), ("operador", "login amovel.balcao")])
def test_dono_e_operador_corrigem_um_dia_passado_e_fica_no_log(client, ontem, quem, autor):
    membro = getattr(ontem, quem)

    resposta = _post(
        client,
        membro,
        ontem.van_a,
        dia=ONTEM.isoformat(),
        motorista=str(ontem.paula.uuid),
        atende=str(ontem.caio.uuid),
        a_partir_de=str(ontem.mia.uuid),
    )

    assert resposta.status_code == 302
    assert "Equipe da Van A corrigida." in _mensagens(resposta)[0]
    # O log: as duas linhas, a de antes intacta, a nova com autor e hora.
    antes, nova = EquipeVan.objects.filter(van=ontem.van_a, data=ONTEM).order_by("criado_em", "id")
    assert antes == ontem.antes and (antes.motorista, antes.atende) == (ontem.paula, ontem.paula)
    assert (nova.registrada_por, nova.criado_em, nova.a_partir_de) == (membro.user, local_(9, 10), ontem.mia)

    unidade = _equipes(ontem, dia=ONTEM)
    assert _do(unidade, ontem.fred).correcao is None
    correcao = _do(unidade, ontem.mia).correcao
    assert (correcao.anterior, correcao.por, correcao.quando) == (antes, autor, "hoje às 9h10")
    assert unidade.equipe_da(ontem.van_a).rodape == f"Corrigida hoje às 9h10, pelo {autor}"
    html = _html(client, membro, dia=ONTEM.isoformat(), recurso=str(ontem.van_a.uuid))
    assert f"Corrigido hoje às 9h10, pelo {autor}. Antes, Paula atendeu e dirigiu." in html
    assert "Equipe da Van A neste dia" in html and "Corrigir a equipe da Van A" in html


def test_trocar_a_partir_de_um_concluido_de_hoje_e_correcao(m):
    m.relogio.momento = local_(8)
    _informar(m, m.membro_dono_a, m.paula, m.paula)
    _concluir(m.mel, local_(11))
    m.relogio.momento = local_(14, 20)
    _informar(m, m.operador, m.rui, m.caio, a_partir_de=m.mel)

    unidade = _equipes(m)
    correcao = _do(unidade, m.mel).correcao

    assert correcao.quando == "às 14h20" and correcao.antes == "Paula atendeu e dirigiu"
    assert unidade.equipe_da(m.van_a).rodape == "Corrigida às 14h20, pelo login amovel.balcao"
    # O Bob ainda não tinha sido atendido: é troca, não correção.
    assert _do(unidade, m.bob).correcao is None


def test_a_equipe_e_append_only_no_banco(ontem):
    with deve_falhar_com(RestrictViolation, "equipe_van_append_only"):
        EquipeVan.objects.filter(pk=ontem.antes.pk).update(atende=ontem.caio)
    with deve_falhar_com(RestrictViolation, "equipe_van_append_only"):
        EquipeVan.objects.filter(pk=ontem.antes.pk).delete()
    with deve_falhar_com(RestrictViolation, "equipe_van_append_only"), connection.cursor() as cursor:
        cursor.execute("UPDATE agendamentos_equipevan SET motorista_id = %s", [ontem.rui.pk])


# ─── o que é aviso, não trava ───


def test_na_outra_van_hoje_e_aviso_nao_trava(client, m):
    m.relogio.momento = local_(8)
    _agendar(m.fornecedor_a_movel, "kiko", local_(12), van=m.van_2, parada=m.parada)
    _informar(m, m.membro_dono_a, m.paula, m.paula, van=m.van_2)

    equipe = _equipes(m).equipe_da(m.van_a)
    paula = next(o for o in equipe.motoristas if o.pessoa == m.paula)
    assert paula.outra_van == m.van_2
    html = _html(client, m.membro_dono_a, recurso=str(m.van_a.uuid))
    assert "na Van A2 hoje" in html

    resposta = _post(client, m.operador, m.van_a, motorista=str(m.paula.uuid), atende=str(m.paula.uuid))
    assert _mensagens(resposta) == ["Equipe da Van A salva."]
    assert EquipeVan.objects.filter(van=m.van_a, motorista=m.paula).exists()


def test_mesma_equipe_oferece_a_ultima_sem_copiar_sozinha(client, m):
    m.relogio.momento = local_(18, dia=ONTEM)
    servico.informar_equipe(m.membro_dono_a, m.van_a.uuid, ONTEM, m.rui.uuid, m.caio.uuid)
    m.relogio.momento = local_(8, 50)

    equipe = _equipes(m).equipe_da(m.van_a)
    assert not equipe.informada and equipe.ultima_anterior.motorista == m.rui
    assert all(t.equipe is None for t in equipe.trechos)
    html = _html(client, m.membro_dono_a, recurso=str(m.van_a.uuid))
    assert "Equipe da Van A não informada" in html and "Mesma equipe" in html
    assert "Dirige: Rui · Atende: Caio" in html

    _post(client, m.operador, m.van_a, motorista=str(m.rui.uuid), atende=str(m.caio.uuid))
    assert _equipes(m).equipe_da(m.van_a).informada


def test_mesma_equipe_some_quando_alguem_saiu_da_equipe(m):
    m.relogio.momento = local_(18, dia=ONTEM)
    servico.informar_equipe(m.membro_dono_a, m.van_a.uuid, ONTEM, m.rui.uuid, m.caio.uuid)
    m.caio.ativo = False
    m.caio.save(update_fields=["ativo"])
    m.relogio.momento = local_(8, 50)

    assert _equipes(m).equipe_da(m.van_a).ultima_anterior is None


# ─── as telas ───


def test_todas_as_vans_mostram_a_equipe_de_cada_uma(client, m):
    _agendar(m.fornecedor_a_movel, "kiko", local_(12), van=m.van_2, parada=m.parada)
    m.relogio.momento = local_(8)
    _informar(m, m.membro_dono_a, m.paula, m.paula)
    m.relogio.momento = local_(13, 5)
    _informar(m, m.membro_dono_a, m.rui, m.caio, a_partir_de=m.thor)

    html = _html(client, m.membro_dono_a, recurso="")

    assert "Equipes de hoje" in html
    # Pet sem sexo informado não ganha artigo (`apresentacao.com_artigo`, §4.9).
    assert "Desde Thor · 14h. Antes, Paula dirigia e atendia." in html
    assert html.count('data-equipe-resumo="%s"' % m.van_2.uuid) == 2  # bloco do celular e cabeçalho da grade
    assert 'id="equipe-%s"' % m.van_2.uuid in html and 'id="equipe-%s"' % m.van_a.uuid in html


def test_folha_de_troca_marca_o_primeiro_que_nao_comecou(client, m):
    m.relogio.momento = local_(8)
    _informar(m, m.membro_dono_a, m.paula, m.paula)
    _concluir(m.mel, local_(11))
    m.relogio.momento = local_(11, 30)

    equipe = _equipes(m).equipe_da(m.van_a)
    html = _html(client, m.membro_dono_a, recurso=str(m.van_a.uuid))

    assert equipe.marcado == m.bob
    assert f'value="{m.bob.uuid}" class="size-5" required checked' in html
    assert "Trocar a equipe da Van A" in html and "A partir de qual atendimento?" in html


def test_dia_futuro_nao_tem_equipe(client, m):
    amanha = HOJE + datetime.timedelta(days=1)
    parada = ParadaMovel.objects.create(
        fornecedor=m.fornecedor_a_movel, regiao=m.regiao, data=amanha, horario_inicio=datetime.time(10), vagas=1
    )
    _agendar(m.fornecedor_a_movel, "zeca", local_(10, dia=amanha), van=m.van_a, parada=parada)

    assert _equipes(m, dia=amanha).equipes == ()
    assert "data-equipe-van" not in _html(client, m.membro_dono_a, dia=amanha.isoformat(), recurso=str(m.van_a.uuid))


def test_no_pet_shop_nada_muda(client, m):
    _agendar(m.fornecedor_a_fixo, "nino", local_(10), profissional=m.profissional_a)

    [fixo] = [a for a in agenda_do_dia(m.membro_dono_a, HOJE) if not a.movel]

    assert fixo.equipes == () and all(c.equipe is None for c in fixo.cartoes)


# ─── os achados dos revisores ───


def test_remarcar_o_atendimento_da_troca_nao_move_a_troca(m):
    """`revisor-de-agenda`, achado 1: a posição da troca é a do combinado NA
    declaração (§4.17). O Thor remarcado para as 17h não devolve a Lulu (15h) à
    equipe de antes."""
    m.relogio.momento = local_(8)
    _informar(m, m.membro_dono_a, m.paula, m.paula)
    m.relogio.momento = local_(13)
    troca = _informar(m, m.operador, m.rui, m.caio, a_partir_de=m.thor)
    Agendamento.objects.filter(pk=m.thor.pk).update(inicio=local_(17), fim=local_(18))

    unidade = _equipes(m)

    assert troca.a_partir_de_inicio == local_(14)
    assert _do(unidade, m.lulu).equipe == troca and _do(unidade, m.bob).equipe.motorista == m.paula


def test_a_partir_de_sem_horario_e_recusado_no_banco(m):
    with deve_falhar_com(CheckViolation, "equipe_van_a_partir_de_com_inicio"):
        EquipeVan.objects.create(
            van=m.van_a, data=HOJE, a_partir_de=m.thor, motorista=m.paula, atende=m.paula,
            registrada_por=m.operador.user,
        )


def test_o_duplo_toque_nao_vira_troca(client, m):
    """`revisor-de-testes`, achado 2: dois envios iguais são uma declaração só."""
    for _ in range(2):
        _post(client, m.operador, m.van_a, motorista=str(m.rui.uuid), atende=str(m.caio.uuid))

    assert EquipeVan.objects.count() == 1
    assert _equipes(m).equipe_da(m.van_a).rodape == ""


def test_informar_um_dia_passado_pela_primeira_vez_nao_e_correcao(client, m):
    """`revisor-de-testes`, achado 1: sem equipe antes, não há o que corrigir."""
    parada = ParadaMovel.objects.create(
        fornecedor=m.fornecedor_a_movel, regiao=m.regiao, data=ONTEM, horario_inicio=datetime.time(14), vagas=1
    )
    fred = _agendar(m.fornecedor_a_movel, "fred", local_(14, dia=ONTEM), van=m.van_a, parada=parada)
    _concluir(fred, local_(15, dia=ONTEM))

    resposta = _post(
        client, m.membro_dono_a, m.van_a, dia=ONTEM.isoformat(), motorista=str(m.paula.uuid), atende=str(m.paula.uuid)
    )

    assert _mensagens(resposta) == ["Equipe da Van A salva."]
    unidade = _equipes(m, dia=ONTEM)
    assert unidade.equipe_da(m.van_a).rodape == "" and _do(unidade, fred).correcao is None


def test_dia_ilegivel_e_recusado_sem_virar_hoje(client, m):
    resposta = _post(client, m.operador, m.van_a, dia="ontem", motorista=str(m.paula.uuid), atende=str(m.paula.uuid))

    assert resposta.status_code == 302 and "Não deu para saber o dia" in _mensagens(resposta)[0]
    assert not EquipeVan.objects.exists()
