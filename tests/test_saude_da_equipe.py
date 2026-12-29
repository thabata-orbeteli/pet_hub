"""Os blocos *"Mensagens simuladas"* e *"Saúde"* do painel da equipe (G120 —
`docs/arch/telas.md` §17.11.18 · `painel-equipe.html` P1, P2, P6, T5).

O que se prova, por risco:
- **a porta** (§16): a lista cruza todas as empresas — só o superusuário entra, e o
  telefone do tutor não aparece;
- **nunca um zero falso** (§4.20): onde o worker não roda, o bloco diz isso;
- **o worker parado e a tarefa que estoura** (§4.23), que o sinal de vida não mostra,
  contada por função, sem o traceback;
- **a mensagem devida sem linha nenhuma** (A67, G127 (f)): aparece quando o worker ficou
  parado, e NÃO aparece quando ele rodou — o controle que mais importa.
"""

import datetime
import re
import uuid

import pytest
from django.contrib.auth import get_user_model
from django_q.models import Failure, Success

from agendamentos.models import (
    AgendamentoEvento,
    AtorTipo,
    Confirmacao,
    FechamentoAgenda,
    Origem,
    ReservaFechada,
    StatusAgendamento,
    TipoEvento,
)
from agendamentos.models.fechamento import Desfecho, MotivoCancelamento
from agendamentos.services.eventos import transicionar
from agendamentos.services.expiracao_pix import expirar_pix_vencidos
from fornecedores.models import Profissional
from notificacoes import log_da_equipe
from notificacoes import services as motor
from notificacoes.models import MensagemEnviada, MotivoSupressao, StatusEntrega, TipoMensagem
from nucleo import worker
from tests.apoio_agenda import AGORA, HOJE
from tests.test_notificacoes_por_evento import _pet, _receber_pix, _reserva, d, local_  # noqa: F401 — `d` é fixture

pytestmark = pytest.mark.django_db

URL = "/equipe/"
URL_MENSAGENS = "/equipe/mensagens/"
MINUTO = datetime.timedelta(minutes=1)
HORA = datetime.timedelta(hours=1)
DIA = datetime.timedelta(days=1)


@pytest.fixture
def equipe(client, d):  # noqa: F811
    usuario = get_user_model().objects.create_superuser(username="equipe@auzza")
    client.force_login(usuario)
    return usuario


@pytest.fixture
def com_worker(settings):
    settings.PETHUB_WORKER_ATIVO = True


def _tarefa(modelo, func, quando, **extra):
    return modelo.objects.create(
        id=uuid.uuid4().hex, name="t", func=func, started=quando, stopped=quando, success=modelo is Success, **extra
    )


def _sinal(quando=AGORA):
    _tarefa(Success, worker.FUNCAO_DO_SINAL, quando)


def _mensagem(reserva, tipo, **extra):
    extra.setdefault("status_entrega", StatusEntrega.SIMULADA)
    return MensagemEnviada.objects.create(reserva=reserva, tipo=tipo, template=tipo, **extra)


def _bloco(html, nome):
    return re.search(rf'data-bloco="{nome}".*?</section>', html, re.S).group(0)


def _faltam():
    return sorted((linha.reserva.pk, linha.tipo) for linha in log_da_equipe.sem_registro().linhas)


# ─── a porta ───


@pytest.mark.parametrize("quem", ["tutor", "membro_dono_a", "membro_operador_a_fixo", "staff"])
def test_so_o_superusuario_ve_a_lista(client, d, quem):  # noqa: F811
    if quem == "tutor":
        usuario = _reserva(d, d.fornecedor_a_fixo, "ana").cliente.user
    elif quem == "staff":
        usuario = get_user_model().objects.create_user(username="staff", is_staff=True)
    else:
        usuario = getattr(d, quem).user
    client.force_login(usuario)

    assert client.get(URL_MENSAGENS).status_code == 403


def test_anonimo_vai_ao_login(client, d):  # noqa: F811
    assert client.get(URL_MENSAGENS).status_code == 302


def test_nenhuma_tela_de_fornecedor_importa_o_log_da_equipe():
    """`log_da_equipe` não tem `.para(membro)`: o mesmo lembrete do `painel_equipe`."""
    import pathlib

    raiz = pathlib.Path(__file__).resolve().parent.parent
    importadores = {
        str(caminho.relative_to(raiz))
        for app in ("agendamentos", "fornecedores", "contas", "financeiro", "catalogo", "pets", "nucleo", "notificacoes")
        for caminho in (raiz / app).rglob("*.py")
        if re.search(r"import log_da_equipe|log_da_equipe import", caminho.read_text(encoding="utf-8"))
    }

    assert importadores == {"agendamentos/views_equipe.py", "agendamentos/services/backoffice.py"}


# ─── Saúde ───


def test_sem_worker_no_ambiente_os_dois_blocos_dizem_isso_e_nunca_zero(client, equipe):
    html = client.get(URL).content.decode()

    for nome in ("mensagens", "saude"):
        assert "Ainda não disponível" in _bloco(html, nome)
        assert "worker" in _bloco(html, nome)
        assert not re.search(r">\s*0\s*<", _bloco(html, nome))
    assert URL_MENSAGENS not in html  # sem log, nem a aba nem o link (P2)


@pytest.mark.parametrize(
    ("idade", "selo"),
    [(5 * MINUTO, "funcionando"), (5 * MINUTO + datetime.timedelta(seconds=1), "parado"), (None, "parado")],
)
def test_selo_do_worker_na_mesma_borda_do_health(client, equipe, com_worker, idade, selo):
    if idade is not None:
        _sinal(AGORA - idade)

    assert f'data-worker="{selo}"' in _bloco(client.get(URL).content.decode(), "saude")
    assert client.get("/health/").status_code == (200 if selo == "funcionando" else 503)


def test_worker_ligado_em_outra_maquina_conta_pelo_sinal_do_banco(client, equipe, settings):
    """O teste do Studio: o site no Render sem worker, e o worker no computador da
    Thábata contra o mesmo banco. Desligado depois, é "Desligado", não alarme."""
    settings.PETHUB_WORKER_ATIVO = False
    _sinal(AGORA)
    assert 'data-worker="funcionando"' in client.get(URL).content.decode()

    Success.objects.update(stopped=AGORA - HORA)
    html = client.get(URL).content.decode()
    assert 'data-worker="desligado"' in html
    assert "Último sinal qua 16/09 · 8h" in html


def test_erros_contados_por_tarefa_sem_traceback(client, equipe, com_worker):
    _sinal()
    varredura = "notificacoes.services.tarefa_de_varrer"
    for minutos in (1, 2, 3):
        _tarefa(Failure, varredura, AGORA - minutos * MINUTO, result="Traceback: cliente ana@example.com")
    _tarefa(Failure, "funcao.fora.da.lista", AGORA - 23 * HORA)
    _tarefa(Failure, varredura, AGORA - 25 * HORA)  # fora das 24 h
    _tarefa(Success, varredura, AGORA)

    falhas = worker.saude().falhas
    bloco = _bloco(client.get(URL).content.decode(), "saude")

    assert [(f.nome, f.vezes, f.ultima) for f in falhas] == [
        ("Varrer a régua de notificações", 3, AGORA - MINUTO),
        ("funcao.fora.da.lista", 1, AGORA - 23 * HORA),
    ]
    assert "3 vezes" in bloco and "1 vez " in bloco
    assert "ana@example.com" not in bloco
    assert "/admin/django_q/failure/" in bloco


def test_erros_sem_o_worker_nas_ultimas_24h_e_sem_dado_nao_zero(client, equipe, com_worker):
    _sinal(AGORA - 25 * HORA)
    assert "sem dado: o worker não rodou" in _bloco(client.get(URL).content.decode(), "saude")

    Success.objects.update(stopped=AGORA - 23 * HORA)
    assert "sem dado" not in _bloco(client.get(URL).content.decode(), "saude")


# ─── Mensagens simuladas ───


def test_bloco_conta_as_de_hoje_por_grupo_e_nenhuma_some(client, equipe, d, com_worker):  # noqa: F811
    _sinal()
    r1 = _reserva(d, d.fornecedor_a_fixo, "ana")
    r2 = _reserva(d, d.fornecedor_b_fixo, "bia")
    for reserva in (r1, r2):
        _mensagem(reserva, TipoMensagem.M1)
    _mensagem(r1, TipoMensagem.M2)
    _mensagem(r1, TipoMensagem.M4)
    _mensagem(r1, TipoMensagem.REMARCADO)
    _mensagem(r2, TipoMensagem.FALTA_PAGAMENTO)
    _mensagem(
        r2, TipoMensagem.M3, status_entrega=StatusEntrega.SUPRIMIDA, motivo_supressao=MotivoSupressao.PASSOU_DO_MOMENTO
    )
    # 0h de parede é a borda: o minuto anterior é ontem.
    ontem = _mensagem(r2, TipoMensagem.PIX_CONFIRMADO)
    MensagemEnviada.objects.filter(pk=ontem.pk).update(criado_em=local_(0) - MINUTO)

    hoje = log_da_equipe.mensagens_de_hoje()

    assert hoje.grupos == [
        ("Reserva criada", 2),
        ("Pix confirmado", 0),
        ("Reserva cancelada", 1),
        ("Lembretes", 2),
        ("Outras mensagens", 1),
    ]
    assert (hoje.nao_enviadas, hoje.total) == (1, 7)
    bloco = _bloco(client.get(URL).content.decode(), "mensagens")
    assert "data-contagem-parada" not in bloco
    assert URL_MENSAGENS in bloco


def test_worker_parado_com_mensagens_de_hoje_avisa_que_a_contagem_parou(client, equipe, d, com_worker):  # noqa: F811
    _sinal(AGORA - HORA)
    _mensagem(_reserva(d, d.fornecedor_a_fixo, "ana"), TipoMensagem.M1)

    assert "data-contagem-parada" in _bloco(client.get(URL).content.decode(), "mensagens")


def test_lista_mostra_reserva_mensagem_para_e_motivo_sem_telefone(client, equipe, d):  # noqa: F811
    reserva = _reserva(d, d.fornecedor_a_fixo, "ana")
    thor = _pet(d, reserva, "Thor", local_(14))
    _pet(d, reserva, "Mel", local_(15))
    outra = _reserva(d, d.fornecedor_b_fixo, "bia")
    _pet(d, outra, "Lulu", local_(16), recurso=d.profissional_b)
    _mensagem(reserva, TipoMensagem.M1)
    _mensagem(reserva, TipoMensagem.CONCLUIDO, agendamento=thor)
    _mensagem(
        outra, TipoMensagem.M1, status_entrega=StatusEntrega.SUPRIMIDA, motivo_supressao=MotivoSupressao.PRAZO_DO_PIX
    )

    html = client.get(URL_MENSAGENS).content.decode()

    tabela = re.search(r"<tbody>.*?</tbody>", html, re.S).group(0)
    linhas = re.findall(r"<tr.*?</tr>", tabela, re.S)
    assert len(linhas) == 3
    assert "Bia" in linhas[0] and "Não sairia" in linhas[0] and "o prazo do Pix já tinha acabado" in linhas[0]
    assert "Qua 16/09 · 14h · Thor<" in linhas[1]  # mensagem de um pet só
    assert "Thor e Mel" in linhas[2] and "Reserva criada" in linhas[2] and "Só no log" in linhas[2]
    assert reserva.cliente.telefone not in html

    # Filtrar por reserva: a sequência inteira dela, e só dela.
    so_dela = client.get(URL_MENSAGENS, {"reserva": str(reserva.uuid)}).content.decode()
    assert "Lulu" not in so_dela
    assert len(re.findall(r"<tr ", re.search(r"<tbody>.*?</tbody>", so_dela, re.S).group(0))) == 2


def test_lista_pagina_e_aguenta_url_editada_a_mao(client, equipe, d, monkeypatch):  # noqa: F811
    monkeypatch.setattr("agendamentos.views_equipe.MENSAGENS_POR_PAGINA", 1)
    reserva = _reserva(d, d.fornecedor_a_fixo, "ana")
    _mensagem(reserva, TipoMensagem.M1)
    _mensagem(reserva, TipoMensagem.M2)

    segunda = client.get(URL_MENSAGENS, {"pagina": 2, "reserva": str(reserva.uuid)})
    assert [linha.tipo for linha in segunda.context["linhas"]] == [TipoMensagem.M1]
    assert f"reserva={reserva.uuid}&amp;pagina=1" in segunda.content.decode()
    assert client.get(URL_MENSAGENS, {"pagina": "abc"}).status_code == 200
    assert client.get(URL_MENSAGENS, {"reserva": "abc"}).status_code == 404


def test_lista_nao_faz_uma_consulta_por_linha(client, equipe, d):  # noqa: F811
    def nova(nome):
        reserva = _reserva(d, d.fornecedor_a_fixo, nome)
        _pet(d, reserva, f"Pet {nome}", local_(10) + len(nome) * HORA)
        _mensagem(reserva, TipoMensagem.M1)

    from django.db import connection
    from django.test.utils import CaptureQueriesContext

    nova("a")
    with CaptureQueriesContext(connection) as uma:
        client.get(URL_MENSAGENS)
    nova("bb")
    nova("ccc")
    with CaptureQueriesContext(connection) as tres:
        client.get(URL_MENSAGENS)
    assert len(tres) == len(uma)


def test_o_sem_registro_nao_consulta_o_pet_de_cada_linha(client, equipe, d, com_worker):  # noqa: F811
    """O pet da mensagem de um pet só vem junto, não uma consulta por linha."""
    from django.db import connection
    from django.test.utils import CaptureQueriesContext

    def concluida(nome, hora):
        d.relogio.momento = AGORA
        pet = _pet(d, _reserva(d, d.fornecedor_a_fixo, nome), nome, local_(hora), status=StatusAgendamento.EM_ANDAMENTO)
        d.relogio.momento = local_(hora) + HORA
        transicionar(
            pet, StatusAgendamento.CONCLUIDO, ator_user=None, ator_tipo=AtorTipo.FORNECEDOR, origem=Origem.FORNECEDOR
        )

    contagens = []
    for lote in ([("ana", 9)], [("bia", 11), ("carla", 13)]):
        for nome, hora in lote:
            concluida(nome, hora)
        d.relogio.momento = AGORA + 2 * DIA
        with CaptureQueriesContext(connection) as consultas:
            client.get(URL_MENSAGENS)
        contagens.append(len(consultas))
    assert "CONCLUIDO" in {tipo for _, tipo in _faltam()}
    assert contagens[0] == contagens[1]


# ─── a mensagem devida que ficou sem linha nenhuma ───

ATENDIMENTO = local_(14, dia=HOJE + 3 * DIA)


def _reserva_paga(d, nome="ana", *, confirmada=False):  # noqa: F811
    reserva = _reserva(d, d.fornecedor_a_fixo, nome, criada=AGORA)
    pet = _pet(d, reserva, "Thor", ATENDIMENTO, status=StatusAgendamento.AGUARDANDO_PAGAMENTO)
    _receber_pix(d, reserva, AGORA + 5 * MINUTO)
    if confirmada:
        pet.refresh_from_db()
        pet.confirmacao = Confirmacao.CONFIRMADO
        pet.save(update_fields=["confirmacao"])
    return reserva, pet


def _atender(d, pet):  # noqa: F811
    """O pet passa por `EM_ANDAMENTO` e conclui, na hora marcada."""
    pet.refresh_from_db()
    for status, momento in (
        (StatusAgendamento.EM_ANDAMENTO, ATENDIMENTO),
        (StatusAgendamento.CONCLUIDO, ATENDIMENTO + HORA),
    ):
        d.relogio.momento = momento
        transicionar(pet, status, ator_user=None, ator_tipo=AtorTipo.FORNECEDOR, origem=Origem.FORNECEDOR)


def test_worker_parado_a_viagem_inteira_deixa_todas_sem_registro(d):  # noqa: F811
    reserva, pet = _reserva_paga(d)
    _atender(d, pet)
    d.relogio.momento = ATENDIMENTO + 2 * DIA

    assert _faltam() == sorted(
        (reserva.pk, tipo) for tipo in ("M1", "M2", "M3", "M4", "PIX_CONFIRMADO", "CONCLUIDO")
    )


@pytest.mark.parametrize("confirmada", [False, True])
def test_worker_rodando_nada_fica_sem_registro(d, confirmada):  # noqa: F811
    """O controle: a mesma reserva com a varredura passando de meia em meia hora. Em
    nenhum momento, até dois dias depois, a tela acusa falta."""
    _, pet = _reserva_paga(d, confirmada=confirmada)
    atendido = False
    momento = AGORA + 10 * MINUTO
    while momento <= ATENDIMENTO + 2 * DIA:
        if not atendido and momento > ATENDIMENTO + HORA:
            _atender(d, pet)
            atendido = True
        d.relogio.momento = momento
        motor.varrer()
        assert _faltam() == [], momento
        momento += 30 * MINUTO
    assert MensagemEnviada.objects.filter(tipo=TipoMensagem.CONCLUIDO).exists()


def test_o_que_a_varredura_ainda_alcanca_nao_e_falta(d):  # noqa: F811
    """A borda: antes do atendimento (M2 a M4) e dentro da recuperação (M1 e evento), a
    próxima varredura ainda grava a linha."""
    reserva, _ = _reserva_paga(d)

    d.relogio.momento = AGORA + DIA - MINUTO
    assert _faltam() == []
    d.relogio.momento = AGORA + DIA
    assert _faltam() == [(reserva.pk, "M1")]
    d.relogio.momento = AGORA + DIA + 5 * MINUTO
    assert _faltam() == [(reserva.pk, "M1"), (reserva.pk, "PIX_CONFIRMADO")]
    d.relogio.momento = ATENDIMENTO - MINUTO
    assert not {tipo for _, tipo in _faltam()} & {"M2", "M3", "M4"}
    d.relogio.momento = ATENDIMENTO
    assert {"M2", "M3", "M4"} <= {tipo for _, tipo in _faltam()}


def test_dois_pets_na_reserva_sao_uma_falta_da_reserva(d):  # noqa: F811
    reserva = _reserva(d, d.fornecedor_a_fixo, "ana", criada=AGORA)
    for nome, hora in (("Thor", 0), ("Mel", 1)):
        _pet(d, reserva, nome, ATENDIMENTO + hora * HORA, status=StatusAgendamento.AGUARDANDO_PAGAMENTO)
    _receber_pix(d, reserva, AGORA + 5 * MINUTO)
    d.relogio.momento = AGORA + 2 * DIA

    assert _faltam() == [(reserva.pk, "M1"), (reserva.pk, "PIX_CONFIRMADO")]


def test_falta_sai_da_conta_depois_de_7_dias(d):  # noqa: F811
    _, pet = _reserva_paga(d)
    _atender(d, pet)
    d.relogio.momento = ATENDIMENTO + HORA + 7 * DIA

    assert _faltam() == []


def test_o_dado_que_derruba_o_motor_nao_derruba_a_tela(client, equipe, d, com_worker, monkeypatch):  # noqa: F811
    _reserva_paga(d)
    d.relogio.momento = ATENDIMENTO + HORA

    def quebra(*args, **kwargs):
        raise RuntimeError("quebrou")

    monkeypatch.setattr(log_da_equipe, "regua_da_reserva", quebra)
    html = client.get(URL).content.decode()

    # E a conta que não deu para fazer aparece: "0 sem registro" sozinho seria falso.
    assert "1 reserva não pôde ser conferida por erro" in _bloco(html, "saude")


def test_a_que_a_janela_seguraria_nao_e_falta(d):  # noqa: F811
    """§3, regra 4: num banho às 7h, a M3 e a M4 nunca sairiam, nem o *"Pix confirmado"*
    tocado às 21h30 da véspera — com o worker rodando, seriam suprimidas."""
    sete = local_(7, dia=HOJE + 3 * DIA)
    regua = _reserva(d, d.fornecedor_a_fixo, "ana", criada=AGORA)
    _pet(d, regua, "Thor", sete)
    vespera = _reserva(d, d.fornecedor_a_fixo, "bia", criada=local_(21, 25, dia=HOJE + 2 * DIA))
    _pet(d, vespera, "Mel", sete, status=StatusAgendamento.AGUARDANDO_PAGAMENTO, recurso=_outro_profissional(d))
    _receber_pix(d, vespera, local_(21, 30, dia=HOJE + 2 * DIA))
    d.relogio.momento = sete + DIA

    assert _faltam() == [(regua.pk, "M1"), (regua.pk, "M2"), (vespera.pk, "M1")]


def _outro_profissional(d):  # noqa: F811
    return Profissional.objects.create(fornecedor=d.fornecedor_a_fixo, nome="Rafael", atende=True)


def _varrer_ate(d, inicio, fim):  # noqa: F811
    momento = inicio
    while momento <= fim:
        d.relogio.momento = momento
        motor.varrer()
        assert _faltam() == [], momento
        momento += 30 * MINUTO


def test_controle_remarcada_com_o_worker_rodando(d):  # noqa: F811
    """A régua recomeça na faixa da remarcação: a do horário velho e a do novo têm linha."""
    reserva, pet = _reserva_paga(d)
    troca = AGORA + DIA
    _varrer_ate(d, AGORA + 10 * MINUTO, troca)
    pet.refresh_from_db()
    pet.inicio, pet.fim = ATENDIMENTO + 2 * DIA, ATENDIMENTO + 2 * DIA + HORA
    pet.save(update_fields=["inicio", "fim"])
    AgendamentoEvento.objects.create(
        agendamento=pet,
        tipo=TipoEvento.REAGENDADO,
        ator_tipo=AtorTipo.CLIENTE,
        origem=Origem.CLIENTE,
        dados={"remarcacao": "r1"},
    )
    _varrer_ate(d, troca + MINUTO, ATENDIMENTO + 4 * DIA)
    assert MensagemEnviada.objects.filter(reserva=reserva, tipo="M2", faixa=1).exists()

    # E sem elas, a tela acusa as do horário novo.
    MensagemEnviada.objects.filter(faixa=1).delete()
    assert {"M2", "M3", "M4"} <= {tipo for _, tipo in _faltam()}


def test_controle_expirada_com_o_worker_rodando(d):  # noqa: F811
    reserva = _reserva(d, d.fornecedor_a_fixo, "ana", criada=AGORA)
    _pet(d, reserva, "Thor", ATENDIMENTO, status=StatusAgendamento.AGUARDANDO_PAGAMENTO)
    motor.varrer()
    d.relogio.momento = AGORA + 21 * MINUTO
    expirar_pix_vencidos()
    _varrer_ate(d, AGORA + 22 * MINUTO, ATENDIMENTO + 2 * DIA)

    MensagemEnviada.objects.all().delete()
    d.relogio.momento = AGORA + 2 * DIA
    assert _faltam() == [(reserva.pk, "FALTA_PAGAMENTO"), (reserva.pk, "M1")]


def test_reserva_que_herdou_o_pix_nao_deve_a_mensagem_de_reserva_criada(d):  # noqa: F811
    """T-035: ela nunca pediu Pix. Sem o vínculo, a mesma reserva acusaria a M1."""
    velha = _reserva(d, d.fornecedor_a_fixo, "ana", criada=AGORA - 20 * DIA)
    nova = _reserva(d, d.fornecedor_a_fixo, "bia", criada=AGORA)
    _pet(d, nova, "Thor", ATENDIMENTO)
    d.relogio.momento = AGORA + 2 * DIA
    assert _faltam() == [(nova.pk, "M1")]

    fechamento = FechamentoAgenda.objects.create(
        fornecedor=d.fornecedor_a_fixo,
        inicio=local_(8),
        fim=local_(18),
        dia_todo=True,
        motivo=MotivoCancelamento.SAUDE,
        feito_por=d.membro_dono_a.user,
    )
    ReservaFechada.objects.create(
        fechamento=fechamento,
        reserva=velha,
        pago=True,
        valor_centavos=9000,
        desfecho=Desfecho.REMARCOU,
        decidido_em=d.relogio.momento,
        reserva_nova=nova,
    )
    assert _faltam() == []


def test_na_van_a_conclusao_conta_e_o_sua_vez_nao(d):  # noqa: F811
    """O *"sua vez"* depende da fila daquela hora: fica de fora, e a conclusão conta."""
    reservas = []
    for nome, hora in (("ana", 10), ("bia", 11)):
        reserva = _reserva(d, d.fornecedor_a_movel, nome, criada=AGORA)
        reservas.append((reserva, _pet(d, reserva, f"Pet {nome}", local_(hora))))
    (primeira, pet), _ = reservas
    for status, hora in ((StatusAgendamento.EM_ANDAMENTO, 10), (StatusAgendamento.CONCLUIDO, 11)):
        d.relogio.momento = local_(hora)
        transicionar(pet, status, ator_user=None, ator_tipo=AtorTipo.FORNECEDOR, origem=Origem.FORNECEDOR)
    d.relogio.momento = local_(12, dia=HOJE + DIA)

    tipos = [tipo for _, tipo in _faltam()]
    assert (primeira.pk, "CONCLUIDO") in _faltam()
    assert "CHAMADA_FILA" not in tipos


def test_bloco_e_lista_mostram_a_falta(client, equipe, d, com_worker):  # noqa: F811
    reserva, _ = _reserva_paga(d)
    d.relogio.momento = AGORA + 2 * DIA
    _sinal(AGORA)

    bloco = _bloco(client.get(URL).content.decode(), "saude")
    lista = client.get(URL_MENSAGENS).content.decode()

    assert re.search(r'data-linha="sem-registro".*?>\s*2\s*</dd>', bloco, re.S)
    assert "#sem-registro" in bloco
    assert 'data-sem-registro="M1"' in lista and 'data-sem-registro="PIX_CONFIRMADO"' in lista
    assert f"reserva={reserva.uuid}" in lista


def test_sem_worker_no_ambiente_a_falta_nao_e_contada(client, equipe, d):  # noqa: F811
    _reserva_paga(d)
    d.relogio.momento = AGORA + 2 * DIA

    assert client.get(URL).context["sem_registro"] is None
