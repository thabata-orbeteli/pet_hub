"""O Pix que expira sozinho — T-067 (`docs/arch/modelagem-dados.md` §3.7.3,
`docs/arch/concorrencia-agenda.md` §10.4, §10.7).

O que se prova, por risco:
- **o prazo**: 19 min não expira (controle), 20 min em ponto e 21 min expiram —
  a mesma borda de `pix_no_prazo`, que as ações do dono usam; o prazo é
  parâmetro (§4.12);
- **o evento**: `ator` e `origem` `SISTEMA`, sem usuário, a reserva inteira;
- **idempotência**: duas varreduras gravam um evento só;
- **o que não se toca**: reserva já `AGENDADO` ou `CANCELADO` (controle);
- **o horário volta**: na grade do Pet Shop e na vaga do Pet Móvel, e o
  `criar_reserva` do fixo aceita o horário — com o controle em
  `AGUARDANDO_PAGAMENTO` (A38: `EXPIRADO` e `CANCELADO` no fixo);
- **a corrida com "Recebi o Pix"**, com duas conexões e lock de verdade:
  termina com um dos dois, nunca os dois;
- **uma reserva que quebra não segura as outras**, e a falha vai ao log;
- **o worker agenda a varredura** a cada minuto.

O relógio é o da suíte: quarta, 16/09/2026, 9h de parede (`tests/apoio_agenda.py`);
o atendimento é na segunda, 21/09.
"""

import datetime
import logging
from types import SimpleNamespace

import pytest
from django_q.models import Schedule

import agendamentos.services.expiracao_pix as expiracao
from agendamentos.models import (
    STATUS_ATIVOS,
    Agendamento,
    AgendamentoEvento,
    AtorTipo,
    DiaSemana,
    Origem,
    ParadaMovel,
    Reserva,
    StatusAgendamento,
    TipoEvento,
)
from agendamentos.services.disponibilidade import criar_regra_disponibilidade, horarios_livres_fixo
from agendamentos.services.eventos import transicionar
from agendamentos.services.expiracao_pix import expirar_pix_vencidos, tarefa_de_expirar_pix
from agendamentos.services.painel_equipe import pix_aguardando
from agendamentos.services.parada_movel import declarar_parada, vagas_livres_movel
from agendamentos.services.pix_do_fornecedor import PixRecusado, receber_pix
from agendamentos.services.reserva import HorarioOcupado, ItemFixo, ItemMovel, criar_reserva
from catalogo.models import ItemCatalogo, PrecoServico, Servico
from contas.models import PerfilCliente
from nucleo.parametros import REGISTRO, Parametro
from nucleo.tempo import fuso_parede
from nucleo.worker import garantir_agendamentos
from pets.models import Raca
from pets.services import criar_pet
from tests.apoio_agenda import AGORA, corrida, endereco_em
from tests.apoio_celular import celular_unico

DIA = datetime.date(2026, 9, 21)  # segunda-feira
MINUTO = datetime.timedelta(minutes=1)


def local_(hora, minuto=0):
    return datetime.datetime.combine(DIA, datetime.time(hora, minuto), tzinfo=fuso_parede())


def _cadastrar_banho(fornecedor):
    """O mínimo de catálogo para `criar_reserva` compor o atendimento: banho de
    60 min nos portes dos pets deste arquivo, pelagem curta (Labrador)."""
    item = ItemCatalogo.objects.create(fornecedor=fornecedor, servico=Servico.objects.get(slug="banho"))
    for porte in ("GRANDE", "PEQUENO"):
        PrecoServico.objects.create(
            item_catalogo=item, especie="CAO", porte=porte, pelagem="CURTO",
            modo=PrecoServico.Modo.COBRADO, preco_centavos=9000, duracao_minutos=60,
        )


def _tutor(username, regiao=None):
    from django.contrib.auth import get_user_model

    cliente = PerfilCliente.objects.create(
        user=get_user_model().objects.create_user(username=username), telefone=celular_unico()
    )
    pet = criar_pet(
        cliente=cliente, nome=username.capitalize(), especie="CAO",
        raca=Raca.objects.get(nome="Labrador Retriever", especie="CAO"),
        peso_kg="8.00", data_nascimento=datetime.date(2023, 1, 1),
    )
    endereco = endereco_em(cliente, regiao) if regiao is not None else None
    return SimpleNamespace(cliente=cliente, pet=pet, endereco=endereco)


@pytest.fixture
def fixo(relogio, agenda):
    """Fixo da empresa A aberto 9–18 na segunda, com Amanda (`a`) e Rafael (`a2`).
    O relógio vem ANTES de `agenda`: o prazo conta do `criado_em`."""
    criar_regra_disponibilidade(agenda.fornecedor_a_fixo, DiaSemana.SEGUNDA, datetime.time(9), datetime.time(18))
    _cadastrar_banho(agenda.fornecedor_a_fixo)
    return SimpleNamespace(**vars(agenda), relogio=relogio, fornecedor=agenda.fornecedor_a_fixo)


@pytest.fixture
def movel(relogio, agenda):
    _cadastrar_banho(agenda.fornecedor_a_movel)
    return SimpleNamespace(**vars(agenda), relogio=relogio, fornecedor=agenda.fornecedor_a_movel)


def _banho():
    return [Servico.objects.get(slug="banho")]


def _reservar_fixo(f, tutor=None, hora=10, profissional=None):
    tutor = tutor or SimpleNamespace(cliente=f.cliente, pet=f.pet)
    item = ItemFixo(pet=tutor.pet, inicio=local_(hora), servicos=_banho(), profissional=profissional or f.profissional_a)
    return criar_reserva(tutor.cliente, f.fornecedor, [item])


def _status(reserva):
    return set(reserva.agendamentos.values_list("status", flat=True))


def _no_relogio(f, minutos):
    f.relogio.momento = AGORA + datetime.timedelta(minutes=minutos)


# ─── o prazo ───


@pytest.mark.django_db
def test_aos_19_minutos_nao_expira_e_aos_21_expira(fixo):
    reserva = _reservar_fixo(fixo)

    _no_relogio(fixo, 19)
    assert expirar_pix_vencidos() == []
    assert _status(reserva) == {StatusAgendamento.AGUARDANDO_PAGAMENTO}

    _no_relogio(fixo, 21)
    (expirado,) = expirar_pix_vencidos()

    assert expirado.reserva_id == reserva.pk
    assert _status(reserva) == {StatusAgendamento.EXPIRADO}


@pytest.mark.django_db
def test_aos_20_minutos_em_ponto_expira_a_mesma_borda_das_acoes_do_dono(fixo):
    """No instante do prazo o dono já é recusado (`pix_no_prazo`); o motor tem
    de expirar no mesmo instante — senão sobra um minuto em que ninguém age."""
    reserva = _reservar_fixo(fixo)
    _no_relogio(fixo, 20)

    with pytest.raises(PixRecusado):
        receber_pix(fixo.membro_dono_a, reserva.uuid)
    expirar_pix_vencidos()

    assert _status(reserva) == {StatusAgendamento.EXPIRADO}


@pytest.mark.django_db
def test_o_prazo_e_parametro(fixo, monkeypatch):
    """§4.12: com o prazo em 30 min, aos 21 não expira e aos 30 expira."""
    monkeypatch.setitem(REGISTRO, "PIX_PRAZO_MINUTOS", Parametro(30, "teste", "prazo deste teste"))
    reserva = _reservar_fixo(fixo)

    _no_relogio(fixo, 21)
    expirar_pix_vencidos()
    assert _status(reserva) == {StatusAgendamento.AGUARDANDO_PAGAMENTO}

    _no_relogio(fixo, 30)
    expirar_pix_vencidos()
    assert _status(reserva) == {StatusAgendamento.EXPIRADO}


@pytest.mark.django_db
def test_o_prazo_fica_congelado_na_reserva(fixo, monkeypatch):
    """A37 (decisão da Thábata, 11/12/2026): o tutor leu "Pague até as {hora}" na
    criação, e é isso que vale. O parâmetro mudar depois (um deploy) não encurta
    nem estica o prazo de quem já reservou — nem na varredura, nem no Painel."""
    reserva = _reservar_fixo(fixo)
    assert reserva.pix_expira_em == AGORA + 20 * MINUTO
    monkeypatch.setitem(REGISTRO, "PIX_PRAZO_MINUTOS", Parametro(15, "teste", "prazo encurtado depois"))

    _no_relogio(fixo, 16)
    assert expirar_pix_vencidos() == []
    assert [p.reserva.pk for p in pix_aguardando()] == [reserva.pk]

    _no_relogio(fixo, 20)
    expirar_pix_vencidos()
    assert _status(reserva) == {StatusAgendamento.EXPIRADO}


@pytest.mark.django_db
def test_sob_o_lock_o_prazo_e_conferido_de_novo(fixo):
    """A releitura sob o lock decide, não a lista de candidatas: reserva ainda
    no prazo, entregue direto à transação, não expira."""
    reserva = _reservar_fixo(fixo)

    assert expiracao._expirar_reserva(reserva.pk, AGORA + 19 * MINUTO) == []
    assert _status(reserva) == {StatusAgendamento.AGUARDANDO_PAGAMENTO}


# ─── o evento e a reserva inteira ───


@pytest.mark.django_db
def test_expira_a_reserva_inteira_com_evento_de_ator_e_origem_sistema(fixo):
    mel = criar_pet(
        cliente=fixo.cliente, nome="Mel", especie="CAO", raca=Raca.objects.get(nome="Labrador Retriever", especie="CAO"),
        peso_kg="8.00", data_nascimento=datetime.date(2023, 1, 1),
    )
    reserva = criar_reserva(
        fixo.cliente,
        fixo.fornecedor,
        [
            ItemFixo(pet=fixo.pet, inicio=local_(10), servicos=_banho(), profissional=fixo.profissional_a),
            ItemFixo(pet=mel, inicio=local_(10), servicos=_banho(), profissional=fixo.profissional_a2),
        ],
    )
    _no_relogio(fixo, 21)

    assert len(expirar_pix_vencidos()) == 2

    assert _status(reserva) == {StatusAgendamento.EXPIRADO}
    eventos = AgendamentoEvento.objects.filter(agendamento__reserva=reserva, tipo=TipoEvento.TRANSICAO)
    assert eventos.count() == 2
    for evento in eventos:
        assert (evento.de_status, evento.para_status) == (
            StatusAgendamento.AGUARDANDO_PAGAMENTO,
            StatusAgendamento.EXPIRADO,
        )
        assert (evento.ator_tipo, evento.origem, evento.ator_user_id) == (AtorTipo.SISTEMA, Origem.SISTEMA, None)
        assert evento.dados["prazo_do_pix"] == (AGORA + 20 * MINUTO).isoformat()


@pytest.mark.django_db
def test_duas_varreduras_seguidas_gravam_um_evento_so(fixo):
    reserva = _reservar_fixo(fixo)
    _no_relogio(fixo, 21)

    assert len(expirar_pix_vencidos()) == 1
    assert expirar_pix_vencidos() == []

    transicoes = AgendamentoEvento.objects.filter(agendamento__reserva=reserva, tipo=TipoEvento.TRANSICAO)
    assert transicoes.count() == 1


@pytest.mark.django_db
def test_reserva_agendada_ou_cancelada_nao_e_tocada(fixo):
    """O controle: só `AGUARDANDO_PAGAMENTO` expira."""
    confirmada = _reservar_fixo(fixo, hora=10)
    receber_pix(fixo.membro_dono_a, confirmada.uuid)
    cancelada = _reservar_fixo(fixo, tutor=_tutor("bia"), hora=12)
    (agendamento,) = cancelada.agendamentos.all()
    transicionar(
        agendamento, StatusAgendamento.CANCELADO, ator_user=None, ator_tipo=AtorTipo.FORNECEDOR, origem=Origem.CLIENTE
    )
    eventos_antes = AgendamentoEvento.objects.count()
    _no_relogio(fixo, 60)

    assert expirar_pix_vencidos() == []

    assert _status(confirmada) == {StatusAgendamento.AGENDADO}
    assert _status(cancelada) == {StatusAgendamento.CANCELADO}
    assert AgendamentoEvento.objects.count() == eventos_antes


# ─── o horário volta (Pet Shop e Pet Móvel) ───


def _livre_para(f, profissional, hora=10):
    livres = {h.inicio: h.profissionais for h in horarios_livres_fixo(f.fornecedor, DIA, 60)}
    return profissional in livres.get(local_(hora), [])


@pytest.mark.django_db
def test_o_horario_expirado_volta_a_grade_do_pet_shop_e_aceita_outra_reserva(fixo):
    _reservar_fixo(fixo)
    outro = _tutor("rex")

    # Controle: em AGUARDANDO_PAGAMENTO a Amanda das 10h está ocupada.
    assert not _livre_para(fixo, fixo.profissional_a)
    with pytest.raises(HorarioOcupado):
        _reservar_fixo(fixo, tutor=outro)

    _no_relogio(fixo, 21)
    expirar_pix_vencidos()

    assert _livre_para(fixo, fixo.profissional_a)
    nova = _reservar_fixo(fixo, tutor=outro)
    assert _status(nova) == {StatusAgendamento.AGUARDANDO_PAGAMENTO}


@pytest.mark.django_db
@pytest.mark.parametrize("status", [StatusAgendamento.EXPIRADO, StatusAgendamento.CANCELADO])
def test_expirado_e_cancelado_liberam_a_grade_e_o_criar_reserva_do_pet_shop(fixo, status):
    """A38: o móvel e a constraint já tinham teste; o fixo não."""
    reserva = _reservar_fixo(fixo)
    assert not _livre_para(fixo, fixo.profissional_a)

    for agendamento in reserva.agendamentos.all():
        transicionar(agendamento, status, ator_user=None, ator_tipo=AtorTipo.SISTEMA, origem=Origem.SISTEMA)

    assert _livre_para(fixo, fixo.profissional_a)
    assert _status(_reservar_fixo(fixo, tutor=_tutor("rex"))) == {StatusAgendamento.AGUARDANDO_PAGAMENTO}


@pytest.mark.django_db
def test_a_vaga_expirada_volta_no_pet_movel(movel):
    parada = declarar_parada(
        ParadaMovel(fornecedor=movel.fornecedor, regiao=movel.regiao, data=DIA, horario_inicio=datetime.time(15), vagas=1)
    )
    reserva = criar_reserva(
        movel.cliente, movel.fornecedor, [ItemMovel(pet=movel.pet, parada=parada, servicos=_banho())],
        endereco=movel.endereco,
    )

    def vaga_das_15h():
        return [v for v in vagas_livres_movel(movel.fornecedor, movel.regiao, DIA) if v.parada.pk == parada.pk]

    assert vaga_das_15h() == []  # controle: a única vaga está presa no Pix

    _no_relogio(movel, 21)
    expirar_pix_vencidos()

    assert _status(reserva) == {StatusAgendamento.EXPIRADO}
    (vaga,) = vaga_das_15h()
    assert vaga.vagas_restantes == 1


# ─── falha de uma reserva não segura as outras (§4.23) ───


@pytest.mark.django_db
def test_reserva_que_quebra_vai_ao_log_e_as_outras_expiram(fixo, monkeypatch, caplog):
    primeira = _reservar_fixo(fixo, hora=10)
    segunda = _reservar_fixo(fixo, tutor=_tutor("rex"), hora=12)
    original = expiracao._expirar_reserva

    def quebra_na_primeira(reserva_id, momento):
        if reserva_id == primeira.pk:
            raise RuntimeError("quebrou")
        return original(reserva_id, momento)

    monkeypatch.setattr(expiracao, "_expirar_reserva", quebra_na_primeira)
    _no_relogio(fixo, 21)

    with caplog.at_level(logging.ERROR, logger="agendamentos.services.expiracao_pix"):
        expirados = expirar_pix_vencidos()

    assert [a.reserva_id for a in expirados] == [segunda.pk]
    assert _status(primeira) == {StatusAgendamento.AGUARDANDO_PAGAMENTO}
    assert any(str(primeira.pk) in r.getMessage() and r.exc_info for r in caplog.records)


@pytest.mark.django_db
def test_a_tarefa_do_worker_termina_com_erro_se_uma_reserva_falhou(fixo, monkeypatch):
    """G127 (a): sem o erro no fim, o worker marcaria sucesso numa passada que falhou
    e o bloco "Saúde" não a contaria. As outras reservas expiram assim mesmo."""
    primeira = _reservar_fixo(fixo, hora=10)
    segunda = _reservar_fixo(fixo, tutor=_tutor("rex"), hora=12)
    original = expiracao._expirar_reserva

    def quebra_na_primeira(reserva_id, momento):
        if reserva_id == primeira.pk:
            raise RuntimeError("quebrou")
        return original(reserva_id, momento)

    monkeypatch.setattr(expiracao, "_expirar_reserva", quebra_na_primeira)
    _no_relogio(fixo, 21)

    with pytest.raises(RuntimeError, match=rf"1 reserva\(s\): \[{primeira.pk}\]"):
        tarefa_de_expirar_pix()

    assert _status(segunda) == {StatusAgendamento.EXPIRADO}


# ─── o worker ───


@pytest.mark.django_db
def test_a_varredura_esta_agendada_no_worker_a_cada_minuto(relogio):
    garantir_agendamentos()

    agendado = Schedule.objects.get(name="Expirar o Pix vencido")
    assert agendado.func == "agendamentos.services.expiracao_pix.tarefa_de_expirar_pix"
    assert (agendado.schedule_type, agendado.minutes, agendado.repeats) == (Schedule.MINUTES, 1, -1)


@pytest.mark.django_db
def test_a_tarefa_do_worker_devolve_quantos_expiraram(fixo):
    _reservar_fixo(fixo)
    _no_relogio(fixo, 21)

    assert tarefa_de_expirar_pix() == 1
    assert tarefa_de_expirar_pix() == 0


# ─── a corrida com "Recebi o Pix" (§10.7) — duas conexões, lock de verdade ───


@pytest.mark.django_db(transaction=True, serialized_rollback=True)
def test_corrida_recebi_o_pix_primeiro_e_a_expiracao_nao_acha_nada(fixo, caplog):
    """O dono clica aos 19 min e segura o lock; a varredura das 21 min espera
    na mesma `Reserva` e, ao acordar, relê: nada mais aguarda o Pix. Sem log de
    erro: "não achou nada" não pode ser uma `TransicaoInvalida` engolida (o que
    aconteceria sem o `FOR UPDATE` da `Reserva`)."""
    reserva = _reservar_fixo(fixo)
    _no_relogio(fixo, 19)

    with caplog.at_level(logging.ERROR, logger="agendamentos.services.expiracao_pix"):
        de_t1, de_t2 = corrida(
            lambda: receber_pix(fixo.membro_dono_a, reserva.uuid),
            lambda: expirar_pix_vencidos(momento=AGORA + 21 * MINUTO),
        )

    assert not caplog.records, [r.getMessage() for r in caplog.records]

    assert isinstance(de_t1, list) and len(de_t1) == 1
    assert de_t2 == []
    assert _status(reserva) == {StatusAgendamento.AGENDADO}
    para = set(AgendamentoEvento.objects.filter(agendamento__reserva=reserva).values_list("para_status", flat=True))
    assert StatusAgendamento.EXPIRADO not in para


@pytest.mark.django_db(transaction=True, serialized_rollback=True)
def test_corrida_expiracao_primeiro_e_o_recebi_o_pix_e_recusado(fixo):
    """A varredura segura o lock; o "Recebi o Pix" (ainda dentro do prazo pelo
    relógio dele) espera e, ao acordar, não acha nada aguardando — recusa, e
    o horário segue livre."""
    reserva = _reservar_fixo(fixo)
    _no_relogio(fixo, 19)

    de_t1, de_t2 = corrida(
        lambda: expirar_pix_vencidos(momento=AGORA + 21 * MINUTO),
        lambda: receber_pix(fixo.membro_dono_a, reserva.uuid),
    )

    assert len(de_t1) == 1
    assert isinstance(de_t2, PixRecusado), de_t2
    assert "não está mais aguardando" in str(de_t2)
    assert _status(reserva) == {StatusAgendamento.EXPIRADO}
    assert not Agendamento.objects.filter(reserva=reserva, status__in=STATUS_ATIVOS).exists()
    assert Reserva.objects.filter(pk=reserva.pk).exists()
