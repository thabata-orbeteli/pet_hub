"""Back-office da dona — o *"Movimentado pelo app"* e os clientes (T-073 ·
`docs/arch/telas.md` §17.11.19 item 22, 23 e 23a · `painel-equipe.html` P15, P18,
P19, P21, T8).

O que se prova, por risco:
- **o movimentado bate com Pix confirmado menos devoluções** — com os controles que
  NÃO podem contar: a expirada sem Pix, a que ainda aguarda, a de outro pet shop, o
  Pix herdado pela reserva nova de um fechamento (contaria duas vezes) e o valor que
  a escada calcula sem o *"Devolvi o Pix"* (regra 1);
- **o período segue a data do Pix confirmado**, não a do atendimento (regra 2);
- **reservas e ticket médio só com Pix confirmado** (regra 3); **pets atendidos só
  `CONCLUIDO`** (regra 4);
- **a porta**: tela da equipe, ficha do cliente → 403 para quem não é da equipe;
- **a busca** acha por nome e por telefone, mascara o telefone na lista e não mostra
  conta excluída; a ficha mostra o telefone inteiro e conta por reserva.

O relógio é o da suíte: quarta, 16/09/2026, 9h de parede (`tests/apoio_agenda.py`).
"""

import datetime

import pytest
from django.contrib.auth import get_user_model

from agendamentos.models import (
    Agendamento,
    AgendamentoEvento,
    AtorTipo,
    FechamentoAgenda,
    MotivoCancelamento,
    Origem,
    Reserva,
    DevolucaoPix,
    ReservaFechada,
    StatusAgendamento,
    TipoEvento,
)
from agendamentos.services import clientes_da_equipe, movimentado
from contas.models import PREFIXO_CONTA_EXCLUIDA, PerfilCliente
from fornecedores.models import Fornecedor, Profissional
from nucleo.tempo import fuso_parede
from pets.models import Raca
from pets.services import criar_pet
from tests.apoio_agenda import AGORA, HOJE

S = StatusAgendamento


def local_(dia, hora, minuto=0):
    return datetime.datetime.combine(dia, datetime.time(hora, minuto), tzinfo=fuso_parede())


def dia_(delta):
    return HOJE + datetime.timedelta(days=delta)


_contador = iter(range(10_000_000, 99_999_999))


def _tutor(primeiro, sobrenome="Teste", telefone=None):
    Usuario = get_user_model()
    user = Usuario.objects.create_user(username=f"{primeiro.lower()}{next(_contador)}@x.test", first_name=primeiro, last_name=sobrenome, email=f"{primeiro.lower()}@x.test")
    cliente = PerfilCliente.objects.create(user=user, telefone=telefone or f"119{next(_contador)}")
    return cliente


def _pet(cliente, nome):
    return criar_pet(
        cliente=cliente,
        nome=nome,
        especie="CAO",
        raca=Raca.objects.get(nome="Labrador Retriever", especie="CAO"),
        peso_kg="30.00",
        data_nascimento=datetime.date(2022, 1, 1),
    )


def _recurso(fornecedor):
    """Um recurso novo por agendamento: a leitura é o que se testa, não a agenda —
    assim as exclusion constraints (§10.8) não entram no caminho. Só Pet Shop: o
    móvel pede a parada, que nada daqui lê."""
    n = next(_contador)
    return {"profissional": Profissional.objects.create(fornecedor=fornecedor, nome=f"P{n}", atende=True)}


def _agendar(reserva, pet, inicio, *, status=S.AGENDADO, valor=9000, profissional=None):
    recurso = {"profissional": profissional} if profissional else _recurso(reserva.fornecedor)
    return Agendamento.objects.create(
        reserva=reserva,
        pet=pet,
        **recurso,
        inicio=inicio,
        fim=inicio + datetime.timedelta(hours=1),
        status=status,
        valor_centavos=valor,
        porte=pet.porte,
        pelagem=pet.pelagem,
        peso_kg=pet.peso_kg,
        condicoes_aplicadas=[],
        buffer_minutos=0,
    )


def _evento(agendamento, de, para, *, origem=Origem.FORNECEDOR, ator=AtorTipo.FORNECEDOR, em=None, tipo=TipoEvento.TRANSICAO, dados=None):
    """O log é append-only (§3.7.5, o trigger recusa UPDATE): a data do evento é a
    do relógio na hora do INSERT — ele anda até `em` e volta."""
    antes = _RELOGIO["r"].momento
    if em is not None:
        _RELOGIO["r"].momento = em
    try:
        return AgendamentoEvento.objects.create(
            agendamento=agendamento, tipo=tipo, de_status=de, para_status=para, ator_tipo=ator, origem=origem, dados=dados or {}
        )
    finally:
        _RELOGIO["r"].momento = antes


def _paga(fornecedor, cliente, pets_e_valores, *, pix_em, inicio, status=S.AGENDADO, taxi_dog=None, profissionais=None):
    """Uma reserva com o *"Recebi o Pix"* em `pix_em`: cada pet nasce aguardando e
    passa a `AGENDADO` no log, depois vai ao `status` pedido."""
    reserva = Reserva.objects.create(
        fornecedor=fornecedor, cliente=cliente, taxi_dog=taxi_dog is not None, taxi_dog_valor_centavos=taxi_dog
    )
    agendamentos = []
    for i, (pet, valor) in enumerate(pets_e_valores):
        prof = (profissionais or [None] * len(pets_e_valores))[i]
        a = _agendar(reserva, pet, inicio, status=status, valor=valor, profissional=prof)
        _evento(a, S.AGUARDANDO_PAGAMENTO, S.AGENDADO, em=pix_em)
        agendamentos.append(a)
    # O "Recebi o Pix" congela o Pix (T-073): o teto das devoluções.
    reserva.pix_confirmado_centavos = sum(v for _, v in pets_e_valores) + (taxi_dog or 0)
    reserva.save(update_fields=["pix_confirmado_centavos"])
    return reserva, agendamentos


def _devolvido(rf, pix_de, valor, em, por):
    """O "Devolvi o Pix" do fechamento, gravado como a T-073 grava: a `DevolucaoPix`
    com o valor digitado, e o `devolvido_em` da reserva fechada."""
    devolucao = DevolucaoPix.objects.create(
        reserva=rf.reserva, pix_de=pix_de, motivo=DevolucaoPix.Motivo.FECHAMENTO, reserva_fechada=rf,
        valor_centavos=valor, valor_calculado_centavos=rf.valor_centavos, devolvido_por=por,
    )
    DevolucaoPix.objects.filter(pk=devolucao.pk).update(criado_em=em)
    ReservaFechada.objects.filter(pk=rf.pk).update(devolvido_em=em, devolvido_por=por)
    return devolucao


_RELOGIO = {}


@pytest.fixture
def cenario(duas_empresas, relogio):
    _RELOGIO["r"] = relogio
    d = duas_empresas
    d.ana = _tutor("Ana", "Souza", telefone="11988771188")
    d.thor = _pet(d.ana, "Thor")
    d.lulu = _pet(d.ana, "Lulu")
    d.bia = _tutor("Bia", "Reis", telefone="11955025502")
    d.mel = _pet(d.bia, "Mel")
    d.rafael = Profissional.objects.create(fornecedor=d.fornecedor_a_fixo, nome="Rafael", atende=True)
    return d


def _mov(fornecedor, periodo="30"):
    return movimentado.movimentado(fornecedor, periodo)


# ─── o número (regras 1 a 4) ───


@pytest.mark.django_db
def test_movimentado_bate_com_pix_confirmado_menos_devolucoes(cenario):
    d = cenario
    f = d.fornecedor_a_fixo
    # Pix de 2 pets + taxi dog, há 2 dias; um pet atendido, o outro ainda vai.
    r1, (thor, lulu) = _paga(
        f, d.ana, [(d.thor, 9000), (d.lulu, 8000)], pix_em=AGORA - datetime.timedelta(days=2), inicio=local_(dia_(-1), 10),
        taxi_dog=3000, profissionais=[d.profissional_a, d.rafael],
    )
    Agendamento.objects.filter(pk=thor.pk).update(status=S.CONCLUIDO)
    # Pix de 60, há 3 dias, fechado pelo pet shop e devolvido ("Devolvi o Pix").
    r2, (mel,) = _paga(f, d.bia, [(d.mel, 6000)], pix_em=AGORA - datetime.timedelta(days=3), inicio=local_(dia_(2), 10))
    fechamento = FechamentoAgenda.objects.create(
        fornecedor=f, inicio=local_(dia_(2), 8), fim=local_(dia_(2), 18), dia_todo=True,
        motivo=MotivoCancelamento.SAUDE, feito_por=d.membro_dono_a.user,
    )
    rf2 = ReservaFechada.objects.create(
        fechamento=fechamento, reserva=r2, pago=True, valor_centavos=6000,
        desfecho=ReservaFechada.Desfecho.DEVOLUCAO_PEDIDA, decidido_em=AGORA,
    )
    _devolvido(rf2, r2, 6000, AGORA, d.membro_dono_a.user)
    # Controles que NÃO contam:
    # a expirada sem Pix (nunca teve o "Recebi o Pix");
    expirada = Reserva.objects.create(fornecedor=f, cliente=d.bia)
    a = _agendar(expirada, d.mel, local_(dia_(3), 14), status=S.EXPIRADO, valor=5000)
    _evento(a, S.AGUARDANDO_PAGAMENTO, S.EXPIRADO, origem=Origem.SISTEMA, ator=AtorTipo.SISTEMA)
    # a que ainda aguarda o Pix;
    aguardando = Reserva.objects.create(fornecedor=f, cliente=d.bia)
    _agendar(aguardando, d.mel, local_(dia_(4), 14), status=S.AGUARDANDO_PAGAMENTO, valor=5000)
    # o Pix de outro pet shop.
    _paga(d.fornecedor_b_fixo, d.ana, [(d.thor, 99900)], pix_em=AGORA - datetime.timedelta(days=1), inicio=local_(dia_(1), 10))

    m = _mov(f)

    assert m.pix_centavos == 9000 + 8000 + 3000 + 6000
    assert m.devolvido_centavos == 6000
    assert m.total_centavos == 20000
    assert m.reservas == 2
    assert m.pets_atendidos == 1  # só o CONCLUIDO
    assert m.ticket_medio_centavos == 10000


@pytest.mark.django_db
def test_sem_devolvi_o_pix_nada_e_descontado(cenario):
    """Regra 1: o valor que a escada calcula no cancelamento, ou a devolução que o
    fechamento promete, não contam sozinhos — só o que o pet shop marcou."""
    d = cenario
    f = d.fornecedor_a_fixo
    r, (mel,) = _paga(f, d.bia, [(d.mel, 6000)], pix_em=AGORA - datetime.timedelta(days=1), inicio=local_(dia_(1), 10))
    # O tutor cancelou em cima da hora: a escada devolve 75% — mas ninguém marcou.
    Agendamento.objects.filter(pk=mel.pk).update(status=S.CANCELADO)
    _evento(mel, S.AGENDADO, S.CANCELADO, origem=Origem.CLIENTE, ator=AtorTipo.CLIENTE, dados={"retencao_percentual": 25})
    # Uma reserva fechada pelo pet shop, a devolver, ainda sem "Devolvi o Pix".
    r2, _ = _paga(f, d.ana, [(d.thor, 9000)], pix_em=AGORA - datetime.timedelta(days=1), inicio=local_(dia_(2), 10))
    fechamento = FechamentoAgenda.objects.create(
        fornecedor=f, inicio=local_(dia_(2), 8), fim=local_(dia_(2), 18), dia_todo=True,
        motivo=MotivoCancelamento.SAUDE, feito_por=d.membro_dono_a.user,
    )
    ReservaFechada.objects.create(
        fechamento=fechamento, reserva=r2, pago=True, valor_centavos=9000,
        desfecho=ReservaFechada.Desfecho.DEVOLUCAO_PEDIDA, decidido_em=AGORA,
    )

    m = _mov(f)

    assert m.pix_centavos == 15000
    assert m.devolvido_centavos == 0
    assert m.total_centavos == 15000


@pytest.mark.django_db
def test_o_periodo_segue_a_data_do_pix_confirmado(cenario):
    """Regra 2: Pix confirmado em 30/08 para um banho em 17/09 entra em agosto — fora
    do "Mês" (setembro) e dentro de 30 dias; fora de 7 dias."""
    d = cenario
    f = d.fornecedor_a_fixo
    _paga(f, d.ana, [(d.thor, 9000)], pix_em=local_(datetime.date(2026, 8, 30), 18), inicio=local_(dia_(1), 10))
    # E um Pix de 01/09, 0h05 de parede (03:05 UTC): é setembro, mesmo que em UTC
    # o mês também fosse setembro — e 31/08, 23h50 de parede (02:50 UTC de 01/09)
    # é AGOSTO: o mês é o de parede (§4.3).
    _paga(f, d.bia, [(d.mel, 5000)], pix_em=local_(datetime.date(2026, 9, 1), 0, 5), inicio=local_(dia_(1), 11))
    _paga(f, d.bia, [(d.mel, 700)], pix_em=local_(datetime.date(2026, 8, 31), 23, 50), inicio=local_(dia_(1), 12), profissionais=[d.rafael])

    assert _mov(f, "7").total_centavos == 0
    assert _mov(f, "30").total_centavos == 9000 + 5000 + 700
    assert _mov(f, "mes").total_centavos == 5000
    assert _mov(f, "mes").reservas == 1


@pytest.mark.django_db
def test_o_pix_herdado_pela_reserva_nova_nao_conta_duas_vezes(cenario):
    """A reserva nova que leva o Pix de uma fechada nasce `AGENDADO` sem o *"Recebi o
    Pix"*: o dinheiro já contou na fechada. O pet atendido nela conta para o Pix que
    pagou."""
    d = cenario
    f = d.fornecedor_a_fixo
    original, _ = _paga(f, d.ana, [(d.thor, 9000)], pix_em=AGORA - datetime.timedelta(days=2), inicio=local_(dia_(-1), 10))
    fechamento = FechamentoAgenda.objects.create(
        fornecedor=f, inicio=local_(dia_(-1), 8), fim=local_(dia_(-1), 18), dia_todo=True,
        motivo=MotivoCancelamento.SAUDE, feito_por=d.membro_dono_a.user,
    )
    nova = Reserva.objects.create(fornecedor=f, cliente=d.ana, originada_de=original)
    banho = _agendar(nova, d.thor, local_(dia_(-1), 15), status=S.CONCLUIDO, valor=9000)
    _evento(banho, None, S.AGENDADO, tipo=TipoEvento.CRIADO, origem=Origem.FORNECEDOR, ator=AtorTipo.CLIENTE, dados={"pix_herdado_de": str(original.uuid)})
    ReservaFechada.objects.create(
        fechamento=fechamento, reserva=original, pago=True, valor_centavos=9000,
        desfecho=ReservaFechada.Desfecho.REMARCOU, reserva_nova=nova, decidido_em=AGORA,
    )

    m = _mov(f)

    assert (m.pix_centavos, m.devolvido_centavos, m.reservas, m.pets_atendidos) == (9000, 0, 1, 1)


@pytest.mark.django_db
def test_ticket_medio_arredonda_ao_centavo_e_some_sem_reserva(cenario):
    d = cenario
    f = d.fornecedor_a_fixo
    assert _mov(f).ticket_medio_centavos is None
    for i, valor in enumerate((1000, 1000, 1001)):
        cliente = _tutor(f"T{i}")
        _paga(f, cliente, [(_pet(cliente, "P"), valor)], pix_em=AGORA - datetime.timedelta(hours=1), inicio=local_(dia_(i + 1), 10))
    assert _mov(f).ticket_medio_centavos == 1000  # 3001 / 3 = 1000,33


@pytest.mark.django_db
def test_ticket_medio_meio_centavo_sobe(cenario):
    d = cenario
    f = d.fornecedor_a_fixo
    _paga(f, d.ana, [(d.thor, 500)], pix_em=AGORA - datetime.timedelta(hours=1), inicio=local_(dia_(1), 10))
    _paga(f, d.bia, [(d.mel, 501)], pix_em=AGORA - datetime.timedelta(hours=1), inicio=local_(dia_(2), 10))
    assert _mov(f).ticket_medio_centavos == 501  # 1001 / 2 = 500,5 → 501


def _fechar(d, reserva, inicio, **kwargs):
    fechamento = FechamentoAgenda.objects.create(
        fornecedor=reserva.fornecedor, inicio=inicio, fim=inicio + datetime.timedelta(hours=8), dia_todo=True,
        motivo=MotivoCancelamento.SAUDE, feito_por=d.membro_dono_a.user,
    )
    return ReservaFechada.objects.create(fechamento=fechamento, reserva=reserva, pago=True, **kwargs)


@pytest.mark.django_db
def test_devolucao_da_reserva_nova_desconta_do_pix_que_pagou(cenario):
    """Pix de R$ 90 → o dia é fechado e a Ana remarca levando o Pix → a reserva nova
    é fechada de novo e o pet shop devolve os R$ 90. O movimentado fica R$ 0: a
    devolução vai para a raiz da cadeia, a reserva que teve o "Recebi o Pix"."""
    d = cenario
    f = d.fornecedor_a_fixo
    original, _ = _paga(f, d.ana, [(d.thor, 9000)], pix_em=AGORA - datetime.timedelta(days=2), inicio=local_(dia_(1), 10))
    nova = Reserva.objects.create(fornecedor=f, cliente=d.ana, originada_de=original)
    a = _agendar(nova, d.thor, local_(dia_(3), 10), status=S.CANCELADO, valor=9000)
    _evento(a, None, S.AGENDADO, tipo=TipoEvento.CRIADO, origem=Origem.FORNECEDOR, ator=AtorTipo.CLIENTE)
    _fechar(d, original, local_(dia_(1), 8), valor_centavos=9000, desfecho=ReservaFechada.Desfecho.REMARCOU, reserva_nova=nova, decidido_em=AGORA)
    rf = _fechar(
        d, nova, local_(dia_(3), 8), valor_centavos=9000, desfecho=ReservaFechada.Desfecho.DEVOLUCAO_PEDIDA,
        decidido_em=AGORA,
    )
    _devolvido(rf, original, 9000, AGORA, d.membro_dono_a.user)

    m = _mov(f)

    assert (m.pix_centavos, m.devolvido_centavos, m.total_centavos, m.reservas) == (9000, 9000, 0, 1)


@pytest.mark.django_db
def test_devolucao_conta_no_periodo_do_pix_e_nao_no_do_devolvi_o_pix(cenario, relogio):
    """Pix de R$ 60 confirmado em 31/08, 23h50; "Devolvi o Pix" em 05/09. Em
    setembro ("Mês") não entra nada — nem o Pix, nem a devolução; em 30 dias, os
    dois, e o total é R$ 0."""
    d = cenario
    f = d.fornecedor_a_fixo
    r, (mel,) = _paga(f, d.bia, [(d.mel, 6000)], pix_em=local_(datetime.date(2026, 8, 31), 23, 50), inicio=local_(datetime.date(2026, 9, 4), 10))
    rf = _fechar(
        d, r, local_(datetime.date(2026, 9, 4), 8), valor_centavos=6000, desfecho=ReservaFechada.Desfecho.DEVOLUCAO_PEDIDA,
        decidido_em=local_(datetime.date(2026, 9, 4), 9),
    )
    _devolvido(rf, r, 6000, local_(datetime.date(2026, 9, 5), 10), d.membro_dono_a.user)

    mes, trinta = _mov(f, "mes"), _mov(f, "30")

    assert (mes.pix_centavos, mes.devolvido_centavos, mes.reservas) == (0, 0, 0)
    assert (trinta.pix_centavos, trinta.devolvido_centavos, trinta.total_centavos) == (6000, 6000, 0)


@pytest.mark.parametrize("valor, esperado", [("7", "7"), ("30", "30"), ("mes", "mes"), ("", "30"), ("90", "30"), ("x", "30")])
def test_periodo_da_url(valor, esperado):
    assert movimentado.periodo_da_url(valor) == esperado


# ─── a tela do movimentado ───


@pytest.fixture
def equipe(client, db):
    usuario = get_user_model().objects.create_superuser(username="equipe@auzza")
    client.force_login(usuario)
    return usuario


def _url_ficha(fornecedor):
    return f"/equipe/fornecedores/{fornecedor.uuid}/"


@pytest.mark.django_db
def test_ficha_mostra_o_movimentado_com_a_linha_que_explica_e_nunca_ganhos(client, equipe, cenario):
    d = cenario
    _paga(d.fornecedor_a_fixo, d.ana, [(d.thor, 18304)], pix_em=AGORA - datetime.timedelta(days=1), inicio=local_(dia_(1), 10))
    html = client.get(_url_ficha(d.fornecedor_a_fixo)).content.decode()
    assert 'data-bloco-ficha="movimentado"' in html
    assert "R$ 183,04" in html
    assert "Pix confirmado pelo pet shop, menos devoluções." in html
    assert "ganhos" not in html.lower()
    # O seletor: 30 dias é o padrão; 7 dias e Mês trocam só o próprio parâmetro.
    assert 'data-periodo="30"' in html
    assert "?movimentado=7" in html and "?movimentado=mes" in html


@pytest.mark.django_db
def test_ficha_sem_reserva_no_periodo_diz_e_nunca_mostra_zero(client, equipe, cenario):
    html = client.get(_url_ficha(cenario.fornecedor_a_fixo) + "?movimentado=7").content.decode()
    assert "Nenhuma reserva confirmada no período." in html
    assert "Movimentado pelo app · 7 dias" in html
    assert "data-movimentado-total" not in html


@pytest.mark.django_db
def test_cadastro_em_analise_nao_tem_movimentado(client, equipe, cenario):
    f = cenario.fornecedor_a_fixo
    Fornecedor.objects.filter(pk=f.pk).update(status=Fornecedor.Status.EM_ANALISE)
    html = client.get(_url_ficha(f)).content.decode()
    assert 'data-bloco-ficha="movimentado"' not in html


# ─── a porta ───


def _url_cliente(cliente):
    return f"/equipe/clientes/{cliente.uuid}/"


@pytest.mark.django_db
@pytest.mark.parametrize("quem", ["tutor", "dono", "operador", "staff"])
def test_ficha_do_cliente_e_busca_dao_403_para_quem_nao_e_da_equipe(client, cenario, quem):
    d = cenario
    usuario = {
        "tutor": d.bia.user,
        "dono": d.membro_dono_a.user,
        "operador": d.membro_operador_a_fixo.user,
        "staff": get_user_model().objects.create_user(username="staff", is_staff=True),
    }[quem]
    client.force_login(usuario)
    assert client.get(_url_cliente(d.ana)).status_code == 403
    assert client.get("/equipe/clientes/?q=ana").status_code == 403


@pytest.mark.django_db
def test_ficha_do_cliente_inexistente_e_404(client, equipe, cenario):
    assert client.get("/equipe/clientes/00000000-0000-0000-0000-000000000000/").status_code == 404


# ─── a busca (P18) ───


@pytest.mark.django_db
def test_busca_por_nome_e_por_telefone(cenario):
    d = cenario
    assert [l.cliente for l in clientes_da_equipe.buscar("ana").clientes] == [d.ana]
    assert [l.cliente for l in clientes_da_equipe.buscar("souza ana").clientes] == [d.ana]
    assert [l.cliente for l in clientes_da_equipe.buscar("5502").clientes] == [d.bia]
    assert [l.cliente for l in clientes_da_equipe.buscar("(11) 98877").clientes] == [d.ana]
    assert clientes_da_equipe.buscar("zzz").clientes == []


@pytest.mark.django_db
@pytest.mark.parametrize("termo", ["", "a", "118"])
def test_busca_curta_pede_mais(cenario, termo):
    resultado = clientes_da_equipe.buscar(termo)
    assert resultado.curto and resultado.clientes == []


@pytest.mark.django_db
def test_busca_nao_mostra_conta_excluida(cenario):
    d = cenario
    user = d.bia.user
    user.username = f"{PREFIXO_CONTA_EXCLUIDA}{user.uuid}"
    user.is_active = False
    user.save()
    assert clientes_da_equipe.buscar("bia").clientes == []
    assert clientes_da_equipe.buscar("5502").clientes == []


@pytest.mark.django_db
def test_tela_da_busca_mascara_o_telefone_e_leva_a_ficha(client, equipe, cenario):
    d = cenario
    html = client.get("/equipe/clientes/?q=ana").content.decode()
    assert "(11) •••••-1188" in html
    assert "98877-1188" not in html and "11988771188" not in html
    assert "Thor, Lulu" in html or "Lulu, Thor" in html
    # O link da ficha não leva o termo digitado (§16.3): o nome ou o celular não
    # vai para outra URL nem para o log de acesso dela.
    assert f'href="/equipe/clientes/{d.ana.uuid}/"' in html
    assert "?q=" not in html.split("data-busca-quantos", 1)[1]
    assert "Bia" not in html


@pytest.mark.django_db
def test_tela_da_busca_vazia_e_curta(client, equipe, cenario):
    assert "Nenhum cliente com esse nome ou telefone." in client.get("/equipe/clientes/?q=zzz").content.decode()
    assert "Digite pelo menos 2 letras" in client.get("/equipe/clientes/?q=a").content.decode()


@pytest.mark.django_db
def test_lista_do_periodo_continua_e_ganha_a_busca(client, equipe, cenario):
    html = client.get("/equipe/clientes/").content.decode()
    assert "data-busca-clientes" in html
    assert "Tutores com atendimento concluído" in html


@pytest.mark.parametrize("telefone, esperado", [("11988771188", "(11) •••••-1188"), ("(11) 4444-5555", "(11) •••••-5555"), ("123", "")])
def test_celular_mascarado(telefone, esperado):
    assert clientes_da_equipe.celular_mascarado(telefone) == esperado


# ─── a ficha do cliente (P19) ───


@pytest.mark.django_db
def test_ficha_do_cliente_conta_por_reserva(cenario):
    d = cenario
    f, m = d.fornecedor_a_fixo, d.fornecedor_b_fixo
    # Duas concluídas no A Fixo — uma com os dois pets (conta 1) — e uma no B Fixo.
    _paga(f, d.ana, [(d.thor, 9000), (d.lulu, 8000)], pix_em=AGORA - datetime.timedelta(days=9), inicio=local_(dia_(-8), 10), status=S.CONCLUIDO, profissionais=[d.profissional_a, d.rafael])
    _paga(f, d.ana, [(d.thor, 9000)], pix_em=AGORA - datetime.timedelta(days=5), inicio=local_(dia_(-4), 10), status=S.CONCLUIDO)
    _paga(m, d.ana, [(d.lulu, 8000)], pix_em=AGORA - datetime.timedelta(days=5), inicio=local_(dia_(-4), 10), status=S.CONCLUIDO)
    # Duas próximas: uma confirmada, uma aguardando o Pix.
    _paga(f, d.ana, [(d.thor, 9000)], pix_em=AGORA, inicio=local_(dia_(10), 10))
    aguardando = Reserva.objects.create(fornecedor=f, cliente=d.ana)
    _agendar(aguardando, d.lulu, local_(dia_(17), 10), status=S.AGUARDANDO_PAGAMENTO)
    # Uma cancelada pelo cliente (origem CLIENTE) e uma pelo pet shop (não conta).
    r, (a,) = _paga(f, d.ana, [(d.thor, 9000)], pix_em=AGORA, inicio=local_(dia_(3), 10), status=S.CANCELADO)
    _evento(a, S.AGENDADO, S.CANCELADO, origem=Origem.CLIENTE, ator=AtorTipo.CLIENTE)
    r, (b,) = _paga(f, d.ana, [(d.lulu, 9000)], pix_em=AGORA, inicio=local_(dia_(3), 11), status=S.CANCELADO)
    _evento(b, S.AGENDADO, S.CANCELADO, origem=Origem.FORNECEDOR)
    # Um não comparecimento.
    _paga(f, d.ana, [(d.thor, 9000)], pix_em=AGORA - datetime.timedelta(days=3), inicio=local_(dia_(-2), 10), status=S.NAO_COMPARECEU)

    ficha = clientes_da_equipe.ficha(d.ana)

    assert ficha.concluidas == 3
    assert [p.nome for p in ficha.pets] == ["Lulu", "Thor"]
    assert ficha.proximas == [local_(dia_(10), 10), local_(dia_(17), 10)]
    assert ficha.canceladas_pelo_cliente == 1
    assert ficha.nao_comparecimentos == 1
    assert [(p.nome, p.atendimentos) for p in ficha.pet_shops] == [("A Fixo", 2), ("B Fixo", 1)]


@pytest.mark.django_db
def test_tela_da_ficha_do_cliente_mostra_o_telefone_inteiro(client, equipe, cenario, caplog):
    with caplog.at_level("WARNING", logger="agendamentos.views_backoffice"):
        html = client.get(_url_cliente(cenario.ana)).content.decode()
    # O rastro de quem abriu (§16.6): ator e cliente pelo uuid, nunca o contato.
    assert str(cenario.ana.uuid) in caplog.text and str(equipe.uuid) in caplog.text
    assert "98877" not in caplog.text and "ana@x.test" not in caplog.text
    assert "(11) 98877-1188" in html
    assert "ana@x.test" in html
    assert "Thor" in html and "Lulu" in html
    assert "Nenhum atendimento concluído ainda." in html
    assert "Bloquear" not in html  # step 2


@pytest.mark.django_db
def test_ficha_da_conta_excluida_nao_traz_de_volta_o_que_foi_apagado(client, equipe, cenario):
    user = cenario.bia.user
    user.username = f"{PREFIXO_CONTA_EXCLUIDA}{user.uuid}"
    user.is_active = False
    user.save()
    html = client.get(_url_cliente(cenario.bia)).content.decode()
    assert "Conta excluída" in html
    assert "5502" not in html and "bia@x.test" not in html


def test_so_as_views_da_equipe_importam_os_servicos_sem_escopo():
    """`movimentado` e `clientes_da_equipe` cruzam todas as empresas e todos os
    tutores, sem `.para(membro)` — a porta é o `exige_superusuario` da view (§16.1).
    Tela de fornecedor que reaproveitar um deles mostraria a um dono o dinheiro e os
    clientes dos outros: quem precisar do número numa tela de fornecedor escreve a
    consulta com `.para(membro)`. Lê os imports pela árvore (`ast`), para pegar o
    import de várias linhas entre parênteses."""
    import ast
    import pathlib

    sem_escopo = {"movimentado", "clientes_da_equipe"}
    raiz = pathlib.Path(__file__).resolve().parent.parent
    servicos = raiz / "agendamentos" / "services"
    permitidos = {
        raiz / "agendamentos" / "views_equipe.py",
        raiz / "agendamentos" / "views_backoffice.py",
        servicos / "movimentado.py",
        servicos / "clientes_da_equipe.py",
    }

    def importa(caminho):
        for no in ast.walk(ast.parse(caminho.read_text(encoding="utf-8"))):
            if isinstance(no, ast.ImportFrom):
                nomes = {(no.module or "").rsplit(".", 1)[-1], *(a.name for a in no.names)}
            elif isinstance(no, ast.Import):
                nomes = {a.name.rsplit(".", 1)[-1] for a in no.names}
            else:
                continue
            if nomes & sem_escopo:
                return True
        return False

    importadores = {
        caminho
        for caminho in raiz.rglob("*.py")
        if ".venv" not in caminho.parts
        and "node_modules" not in caminho.parts
        and caminho.parent.name != "tests"
        and importa(caminho)
    }

    assert raiz / "agendamentos" / "views_backoffice.py" in importadores  # a cerca enxerga
    assert importadores <= permitidos, sorted(map(str, importadores - permitidos))
