"""E2.2 — disponibilidade do fornecedor FIXO (§3.5.3, §10.8 D2).

`RegraDisponibilidade` e `Bloqueio` com os CHECKs do banco, a validação entre
tabelas no serviço, e `horarios_livres_fixo` — o cálculo que a E2.4 vai
consumir para escolher "o primeiro profissional livre, por ordem de cadastro"
(§10.8 D1).

Tudo em hora de PAREDE (America/Sao_Paulo, `nucleo.tempo.fuso_parede`) numa
data fixa — 21/09/2026, segunda-feira — e conferido em UTC (§4.3).
"""

import datetime
from types import SimpleNamespace

import pytest
from django.core.exceptions import ValidationError
from django.db import transaction
from psycopg.errors import CheckViolation, ExclusionViolation

from django.contrib import admin

from agendamentos.admin import BloqueioAdmin, BloqueioForm, RegraDisponibilidadeForm
from agendamentos.models import STATUS_ATIVOS, Bloqueio, DiaSemana, RegraDisponibilidade, StatusAgendamento
from agendamentos.services.disponibilidade import (
    BloqueioComReserva,
    DuracaoForaDaGrade,
    ProfissionalInvalido,
    criar_bloqueio,
    criar_regra_disponibilidade,
    horarios_livres_fixo,
)
from fornecedores.models import Profissional
from fornecedores.services import TipoFornecedorInvalido
from nucleo.tempo import fuso_parede
from tests.apoio_agenda import constraints_imediatas, criar_agendamento, deve_falhar_com, travado_por_outra_conexao

DIA = datetime.date(2026, 9, 21)  # segunda-feira → DiaSemana.SEGUNDA
UMA_HORA = datetime.timedelta(hours=1)


def local_(hora, minuto=0):
    """Hora de parede em 21/09/2026, no fuso do projeto. Compara igual ao
    instante UTC correspondente — `==` entre aware datetimes é por instante."""
    return datetime.datetime.combine(DIA, datetime.time(hora, minuto), tzinfo=fuso_parede())


def regra(fornecedor, hora_inicio, hora_fim, profissional=None, dia_semana=DiaSemana.SEGUNDA):
    return criar_regra_disponibilidade(
        fornecedor,
        dia_semana,
        datetime.time(hora_inicio),
        datetime.time(hora_fim),
        profissional=profissional,
    )


def inicios(resultado):
    return [horario.inicio for horario in resultado]


def livres_em(resultado, inicio):
    """Profissionais livres num início — `[]` se o início não está na lista."""
    return next((horario.profissionais for horario in resultado if horario.inicio == inicio), [])


@pytest.fixture
def loja(agenda):
    """Fixo da empresa A com a loja aberta 9–18 na segunda. `a` (Amanda) foi
    cadastrada antes de `a2` (Rafael) — id menor, e é isso que a D1 usa."""
    regra(agenda.fornecedor_a_fixo, 9, 18)
    return SimpleNamespace(**vars(agenda), fornecedor=agenda.fornecedor_a_fixo, a=agenda.profissional_a, a2=agenda.profissional_a2)


# ─── a, b — a grade e a regra ───


@pytest.mark.django_db
def test_so_regra_da_loja_9_18_com_60_min_da_inicios_de_9_a_17(loja, django_assert_num_queries):
    with django_assert_num_queries(4):  # §2.3: regras, bloqueios, agendamentos, profissionais — o resto é Python
        resultado = horarios_livres_fixo(loja.fornecedor, DIA, 60)

    assert inicios(resultado) == [local_(9) + i * datetime.timedelta(minutes=30) for i in range(17)]
    assert all(horario.profissionais == [loja.a, loja.a2] for horario in resultado)


@pytest.mark.django_db
def test_regra_com_intervalo_nao_deixa_o_atendimento_atravessar(agenda):
    """9–12 e 13–18: 11:30 + 60 min estouraria as 12h e não cabe em regra
    nenhuma; 12:00 e 12:30 não estão em regra nenhuma."""
    regra(agenda.fornecedor_a_fixo, 9, 12)
    regra(agenda.fornecedor_a_fixo, 13, 18)

    quando = inicios(horarios_livres_fixo(agenda.fornecedor_a_fixo, DIA, 60))

    assert local_(11) in quando
    assert local_(11, 30) not in quando
    assert local_(12) not in quando
    assert local_(12, 30) not in quando
    assert local_(13) in quando
    assert quando[-1] == local_(17)


# ─── c — regra própria do profissional (D2) ───


@pytest.mark.django_db
def test_profissional_com_regra_propria_usa_so_a_dele_e_o_outro_usa_a_da_loja(loja):
    regra(loja.fornecedor, 9, 13, profissional=loja.a)

    resultado = horarios_livres_fixo(loja.fornecedor, DIA, 60)

    assert livres_em(resultado, local_(10)) == [loja.a, loja.a2]
    assert livres_em(resultado, local_(12, 30)) == [loja.a2]  # 12:30 + 60 passa das 13h da regra de `a`
    assert livres_em(resultado, local_(14)) == [loja.a2]


# ─── d — bloqueio ───


@pytest.mark.django_db
def test_bloqueio_do_profissional_tira_so_ele_e_bloqueio_da_loja_tira_todos(loja):
    criar_bloqueio(loja.fornecedor, local_(10), local_(11), motivo="dentista", profissional=loja.a)
    criar_bloqueio(loja.fornecedor, local_(14), local_(15), motivo="reunião")

    resultado = horarios_livres_fixo(loja.fornecedor, DIA, 60)

    assert livres_em(resultado, local_(9, 30)) == [loja.a2]  # 9:30–10:30 encosta no bloqueio de `a`
    assert livres_em(resultado, local_(10)) == [loja.a2]
    assert livres_em(resultado, local_(10, 30)) == [loja.a2]
    assert livres_em(resultado, local_(11)) == [loja.a, loja.a2]
    # Bloqueio da loja: 13:30, 14:00 e 14:30 somem da LISTA — nunca um início
    # com lista vazia (o contrato é "pelo menos um profissional livre").
    for hora, minuto in [(13, 30), (14, 0), (14, 30)]:
        assert local_(hora, minuto) not in inicios(resultado)
    assert all(horario.profissionais for horario in resultado)
    assert livres_em(resultado, local_(15)) == [loja.a, loja.a2]


# ─── e, f — agendamento ativo ocupa; inativo não; adjacência ───


@pytest.mark.django_db
@pytest.mark.parametrize("status", list(StatusAgendamento))
def test_agendamento_ocupa_o_profissional_so_quando_ativo(loja, status):
    """A mesma lista `STATUS_ATIVOS` da constraint (§10.2) — um status novo
    fora das duas listas quebra em `test_agendamentos`, e aqui."""
    criar_agendamento(loja, local_(10), local_(11), profissional=loja.a, status=status)

    resultado = horarios_livres_fixo(loja.fornecedor, DIA, 60)

    esperado = [loja.a2] if status in STATUS_ATIVOS else [loja.a, loja.a2]
    assert livres_em(resultado, local_(10)) == esperado
    assert livres_em(resultado, local_(10, 30)) == esperado


@pytest.mark.django_db
def test_adjacencia_agendamento_10_11_nao_bloqueia_o_inicio_11(loja):
    """`[)` — 11:00 é fim EXCLUSIVO do agendamento e início INCLUSIVO do
    próximo, a mesma semântica da constraint. O controle (10:30) prova que o
    "livre" não é vazio."""
    criar_agendamento(loja, local_(10), local_(11), profissional=loja.a, status=StatusAgendamento.AGENDADO)

    resultado = horarios_livres_fixo(loja.fornecedor, DIA, 60)

    assert livres_em(resultado, local_(11)) == [loja.a, loja.a2]
    assert livres_em(resultado, local_(9)) == [loja.a, loja.a2]
    assert livres_em(resultado, local_(9, 30)) == [loja.a2]
    assert livres_em(resultado, local_(10, 30)) == [loja.a2]


# ─── g, h — quem entra, e em que ordem ───


@pytest.mark.django_db
def test_profissional_inativo_e_motorista_nunca_aparecem(loja):
    inativo = Profissional.objects.create(
        fornecedor=loja.fornecedor, nome="Saiu", funcao=Profissional.Funcao.ATENDE, ativo=False
    )
    motorista = Profissional.objects.create(fornecedor=loja.fornecedor, nome="Zeca", funcao=Profissional.Funcao.DIRIGE)

    resultado = horarios_livres_fixo(loja.fornecedor, DIA, 60)

    assert resultado
    for horario in resultado:
        assert inativo not in horario.profissionais
        assert motorista not in horario.profissionais
        assert set(horario.profissionais) == {loja.a, loja.a2}


@pytest.mark.django_db
def test_profissionais_livres_vem_por_ordem_de_cadastro_e_nao_por_nome(loja):
    """§10.8 D1 — "o primeiro livre, por ordem de cadastro". `Beto` vem antes
    de `Rafael` no alfabeto, mas foi cadastrado depois."""
    beto = Profissional.objects.create(fornecedor=loja.fornecedor, nome="Beto", funcao=Profissional.Funcao.ATENDE)

    resultado = horarios_livres_fixo(loja.fornecedor, DIA, 60)

    assert resultado
    for horario in resultado:
        assert horario.profissionais == [loja.a, loja.a2, beto]
        assert [p.id for p in horario.profissionais] == sorted(p.id for p in horario.profissionais)


# ─── i — fuso ───


@pytest.mark.django_db
def test_regra_9h_local_vira_12h_utc(loja):
    """§4.3 — a regra é hora de parede (America/Sao_Paulo, decisão de
    16/09/2026); o que sai é UTC, e é UTC de verdade, não só instante igual."""
    assert str(fuso_parede()) == "America/Sao_Paulo"

    primeiro = horarios_livres_fixo(loja.fornecedor, DIA, 60)[0].inicio

    assert primeiro == datetime.datetime(2026, 9, 21, 12, 0, tzinfo=datetime.UTC)
    assert primeiro.utcoffset() == datetime.timedelta(0)


# ─── j — vazio e erros ───


@pytest.mark.django_db
def test_dia_sem_regra_e_vazio(loja):
    terca = DIA + datetime.timedelta(days=1)

    assert horarios_livres_fixo(loja.fornecedor, terca, 60) == []


@pytest.mark.django_db
@pytest.mark.parametrize("duracao", [45, 20, 0, -30])
def test_duracao_fora_da_grade_e_erro(loja, duracao):
    with pytest.raises(DuracaoForaDaGrade):
        horarios_livres_fixo(loja.fornecedor, DIA, duracao)


@pytest.mark.django_db
def test_fornecedor_movel_e_erro(loja):
    with pytest.raises(TipoFornecedorInvalido):
        horarios_livres_fixo(loja.fornecedor_a_movel, DIA, 60)


# ─── k — validação entre tabelas, no serviço (§4.19) ───


def criar_regra(fornecedor, profissional=None):
    return criar_regra_disponibilidade(
        fornecedor, DiaSemana.SEGUNDA, datetime.time(9), datetime.time(18), profissional=profissional
    )


def criar_bloqueio_(fornecedor, profissional=None):
    return criar_bloqueio(fornecedor, local_(10), local_(11), profissional=profissional)


@pytest.mark.django_db
@pytest.mark.parametrize("criar", [criar_regra, criar_bloqueio_], ids=["regra", "bloqueio"])
def test_profissional_de_outro_fornecedor_e_erro(agenda, criar):
    with pytest.raises(ProfissionalInvalido):
        criar(agenda.fornecedor_a_fixo, profissional=agenda.profissional_b)


@pytest.mark.django_db
@pytest.mark.parametrize("criar", [criar_regra, criar_bloqueio_], ids=["regra", "bloqueio"])
def test_profissional_que_dirige_e_erro(agenda, criar):
    motorista = Profissional.objects.create(
        fornecedor=agenda.fornecedor_a_fixo, nome="Zeca", funcao=Profissional.Funcao.DIRIGE
    )
    with pytest.raises(ProfissionalInvalido):
        criar(agenda.fornecedor_a_fixo, profissional=motorista)


@pytest.mark.django_db
@pytest.mark.parametrize("criar", [criar_regra, criar_bloqueio_], ids=["regra", "bloqueio"])
def test_fornecedor_movel_nao_tem_regra_nem_bloqueio(agenda, criar):
    with pytest.raises(TipoFornecedorInvalido):
        criar(agenda.fornecedor_a_movel)


@pytest.mark.django_db
@pytest.mark.parametrize("criar", [criar_regra, criar_bloqueio_], ids=["regra", "bloqueio"])
def test_profissional_atende_do_mesmo_fornecedor_passa(agenda, criar):
    """O controle: a validação não rejeita o caso certo."""
    assert criar(agenda.fornecedor_a_fixo, profissional=agenda.profissional_a).pk is not None


# ─── Admin — o ModelForm passa pela MESMA regra, e a devolve no campo certo ───


def dados_de_regra(fornecedor, profissional=None):
    return {
        "fornecedor": fornecedor.pk,
        "profissional": profissional.pk if profissional else "",
        "dia_semana": DiaSemana.SEGUNDA,
        "hora_inicio": "09:00",
        "hora_fim": "18:00",
    }


def dados_de_bloqueio(fornecedor, profissional=None):
    return {
        "fornecedor": fornecedor.pk,
        "profissional": profissional.pk if profissional else "",
        "inicio": "2026-09-21 10:00",
        "fim": "2026-09-21 11:00",
        "motivo": "",
    }


FORMS = [(RegraDisponibilidadeForm, dados_de_regra), (BloqueioForm, dados_de_bloqueio)]
FORMS_IDS = ["regra", "bloqueio"]


@pytest.mark.django_db
@pytest.mark.parametrize("Form, dados", FORMS, ids=FORMS_IDS)
def test_form_do_admin_aceita_profissional_atende_do_mesmo_fornecedor(agenda, Form, dados):
    """O controle: se este falhasse por campo obrigatório mal preenchido, os
    três abaixo "passariam" pelo motivo errado."""
    form = Form(data=dados(agenda.fornecedor_a_fixo, agenda.profissional_a))

    assert form.is_valid(), form.errors


@pytest.mark.django_db
@pytest.mark.parametrize("Form, dados", FORMS, ids=FORMS_IDS)
def test_form_do_admin_rejeita_profissional_de_outro_fornecedor(agenda, Form, dados):
    form = Form(data=dados(agenda.fornecedor_a_fixo, agenda.profissional_b))

    assert not form.is_valid()
    assert list(form.errors) == ["profissional"]
    assert "outro fornecedor" in form.errors["profissional"][0]


@pytest.mark.django_db
@pytest.mark.parametrize("Form, dados", FORMS, ids=FORMS_IDS)
def test_form_do_admin_rejeita_profissional_que_dirige(agenda, Form, dados):
    motorista = Profissional.objects.create(
        fornecedor=agenda.fornecedor_a_fixo, nome="Zeca", funcao=Profissional.Funcao.DIRIGE
    )
    form = Form(data=dados(agenda.fornecedor_a_fixo, motorista))

    assert not form.is_valid()
    assert list(form.errors) == ["profissional"]
    assert "ATENDE" in form.errors["profissional"][0]


@pytest.mark.django_db
@pytest.mark.parametrize("Form, dados", FORMS, ids=FORMS_IDS)
def test_form_do_admin_rejeita_fornecedor_movel(agenda, Form, dados):
    form = Form(data=dados(agenda.fornecedor_a_movel))

    assert not form.is_valid()
    assert list(form.errors) == ["fornecedor"]
    assert "fornecedor fixo" in form.errors["fornecedor"][0]


# ─── l — os CHECKs, provados pelo banco ───


@pytest.mark.django_db
@pytest.mark.parametrize(
    "hora_inicio, hora_fim", [(datetime.time(10), datetime.time(9)), (datetime.time(10), datetime.time(10))]
)
def test_regra_com_fim_nao_depois_do_inicio_falha_no_banco(agenda, hora_inicio, hora_fim):
    with deve_falhar_com(CheckViolation, "regra_disponibilidade_fim_depois_inicio"):
        RegraDisponibilidade.objects.create(
            fornecedor=agenda.fornecedor_a_fixo, dia_semana=0, hora_inicio=hora_inicio, hora_fim=hora_fim
        )


@pytest.mark.django_db
@pytest.mark.parametrize(
    "hora_inicio, hora_fim",
    [
        (datetime.time(9, 15), datetime.time(18)),
        (datetime.time(9), datetime.time(18, 15)),
        (datetime.time(9, 0, 30), datetime.time(18)),
        (datetime.time(9, 0, 0, 500000), datetime.time(18)),  # a fração que `__second` truncaria
    ],
    ids=["inicio_15", "fim_15", "segundo_30", "meio_segundo"],
)
def test_regra_fora_da_grade_de_30_min_falha_no_banco(agenda, hora_inicio, hora_fim):
    with deve_falhar_com(CheckViolation, "regra_disponibilidade_na_grade"):
        RegraDisponibilidade.objects.create(
            fornecedor=agenda.fornecedor_a_fixo, dia_semana=0, hora_inicio=hora_inicio, hora_fim=hora_fim
        )


@pytest.mark.django_db
def test_regra_fora_da_grade_e_rejeitada_tambem_pelo_full_clean(agenda):
    """O caminho do Admin: a validação de constraint do Django precisa
    entender a expressão nova, senão a tela vira 500 em vez de mensagem."""
    fora = RegraDisponibilidade(
        fornecedor=agenda.fornecedor_a_fixo, dia_semana=0, hora_inicio=datetime.time(9, 15), hora_fim=datetime.time(18)
    )
    with pytest.raises(ValidationError) as excinfo:
        fora.full_clean()
    assert "grade de 30 minutos" in str(excinfo.value)


@pytest.mark.django_db
def test_dia_da_semana_fora_de_0_a_6_falha_no_banco(agenda):
    with deve_falhar_com(CheckViolation, "regra_disponibilidade_dia_semana_valido"):
        RegraDisponibilidade.objects.create(
            fornecedor=agenda.fornecedor_a_fixo, dia_semana=7, hora_inicio=datetime.time(9), hora_fim=datetime.time(18)
        )


@pytest.mark.django_db
@pytest.mark.parametrize("fim", [local_(9), local_(10)], ids=["fim_antes", "fim_igual"])
def test_bloqueio_com_fim_nao_depois_do_inicio_falha_no_banco(agenda, fim):
    with deve_falhar_com(CheckViolation, "bloqueio_fim_depois_inicio"):
        Bloqueio.objects.create(fornecedor=agenda.fornecedor_a_fixo, inicio=local_(10), fim=fim)


# ─── m — isolamento §16.1, padrão da E1.3 ───


@pytest.fixture
def declaracoes_nas_duas_empresas(agenda):
    return SimpleNamespace(
        regra_a=criar_regra(agenda.fornecedor_a_fixo),
        regra_b=criar_regra(agenda.fornecedor_b_fixo),
        bloqueio_a=criar_bloqueio_(agenda.fornecedor_a_fixo),
        bloqueio_b=criar_bloqueio_(agenda.fornecedor_b_fixo),
    )


@pytest.mark.django_db
def test_regra_disponibilidade_isolamento_por_empresa(agenda, declaracoes_nas_duas_empresas):
    d = declaracoes_nas_duas_empresas

    assert set(RegraDisponibilidade.objects.para(agenda.membro_dono_a)) == {d.regra_a}
    assert set(RegraDisponibilidade.objects.para(agenda.membro_dono_b)) == {d.regra_b}


@pytest.mark.django_db
def test_regra_disponibilidade_isolamento_por_unidade(agenda, declaracoes_nas_duas_empresas):
    assert set(RegraDisponibilidade.objects.para(agenda.membro_operador_a_fixo)) == {
        declaracoes_nas_duas_empresas.regra_a
    }


@pytest.mark.django_db
def test_bloqueio_isolamento_por_empresa(agenda, declaracoes_nas_duas_empresas):
    d = declaracoes_nas_duas_empresas

    assert set(Bloqueio.objects.para(agenda.membro_dono_a)) == {d.bloqueio_a}
    assert set(Bloqueio.objects.para(agenda.membro_dono_b)) == {d.bloqueio_b}


@pytest.mark.django_db
def test_bloqueio_isolamento_por_unidade(agenda, declaracoes_nas_duas_empresas):
    assert set(Bloqueio.objects.para(agenda.membro_operador_a_fixo)) == {declaracoes_nas_duas_empresas.bloqueio_a}


# ─── n — consistência com a constraint do §10.2 ───


@pytest.mark.django_db
def test_todo_profissional_devolvido_como_livre_cabe_na_constraint(loja):
    """O que o cálculo chama de livre, o banco aceita — com a constraint
    IMMEDIATE, como na criação (§10.8 D1). Cada tentativa vive num savepoint
    desfeito em seguida, para não ocupar o horário seguinte. O controle: um
    par que o cálculo NÃO devolveu colide na constraint."""
    constraints_imediatas()
    criar_agendamento(loja, local_(10), local_(11), profissional=loja.a, status=StatusAgendamento.AGENDADO)
    criar_agendamento(loja, local_(11), local_(12), profissional=loja.a2)  # AGUARDANDO_PAGAMENTO ocupa
    criar_bloqueio(loja.fornecedor, local_(14), local_(15), profissional=loja.a)

    resultado = horarios_livres_fixo(loja.fornecedor, DIA, 60)

    tentativas = 0
    for horario in resultado:
        for profissional in horario.profissionais:
            savepoint = transaction.savepoint()
            criar_agendamento(
                loja, horario.inicio, horario.inicio + UMA_HORA, profissional=profissional, status=StatusAgendamento.AGENDADO
            )
            transaction.savepoint_rollback(savepoint)
            tentativas += 1
    # 17 inícios × 2 profissionais. Uma ocupação de 1h tira TRÊS inícios de
    # 60 min do seu profissional (10–11 tira 9:30, 10:00 e 10:30) — dois
    # agendamentos e um bloqueio, 3 cada.
    assert tentativas == 17 * 2 - 3 - 3 - 3

    assert loja.a not in livres_em(resultado, local_(10))
    with deve_falhar_com(ExclusionViolation, "profissional_sem_sobreposicao"):
        criar_agendamento(loja, local_(10), local_(11), profissional=loja.a, status=StatusAgendamento.AGENDADO)


# ─── o — bloqueio × reserva (E2.4, §10.9 E): "agenda livre, reserva travada" ───


@pytest.mark.django_db
def test_bloqueio_em_cima_de_agendamento_ativo_e_recusado(loja):
    """Fechar horário COM reserva é "fechar o dia" (cancelamentos.md §5.1), não
    bloqueio. Os controles provam que o "recusa" não é vazio: adjacente ('[)'),
    outro profissional e agendamento inativo passam."""
    criar_agendamento(loja, local_(10), local_(11), profissional=loja.a, status=StatusAgendamento.AGENDADO)
    criar_agendamento(loja, local_(14), local_(15), profissional=loja.a, status=StatusAgendamento.CANCELADO)

    with pytest.raises(BloqueioComReserva) as excinfo:
        criar_bloqueio(loja.fornecedor, local_(10, 30), local_(11, 30), profissional=loja.a)
    assert "remarque ou cancele" in str(excinfo.value)
    assert Bloqueio.objects.count() == 0

    assert criar_bloqueio(loja.fornecedor, local_(11), local_(12), profissional=loja.a).pk is not None
    assert criar_bloqueio(loja.fornecedor, local_(10), local_(11), profissional=loja.a2).pk is not None
    assert criar_bloqueio(loja.fornecedor, local_(14), local_(15), profissional=loja.a).pk is not None


@pytest.mark.django_db
def test_bloqueio_da_loja_ve_agendamento_de_qualquer_profissional(loja):
    criar_agendamento(loja, local_(10), local_(11), profissional=loja.a2)  # AGUARDANDO_PAGAMENTO ocupa

    with pytest.raises(BloqueioComReserva):
        criar_bloqueio(loja.fornecedor, local_(10), local_(11))
    assert Bloqueio.objects.count() == 0

    assert criar_bloqueio(loja.fornecedor, local_(11), local_(12)).pk is not None


@pytest.mark.django_db
def test_form_do_admin_com_reserva_dentro_devolve_o_erro_geral(loja):
    """A porta do Admin passa pela MESMA regra e devolve mensagem, não 500."""
    criar_agendamento(loja, local_(10), local_(11), profissional=loja.a, status=StatusAgendamento.AGENDADO)
    form = BloqueioForm(data=dados_de_bloqueio(loja.fornecedor, loja.a))

    assert not form.is_valid()
    assert list(form.errors) == ["__all__"]
    assert "remarque ou cancele" in form.errors["__all__"][0]


@pytest.mark.django_db
def test_save_model_do_admin_do_bloqueio_passa_pelo_servico(loja):
    """Nunca `obj.save()` direto: sem o serviço, o bloqueio entraria em cima da
    reserva sem travar nada."""
    criar_agendamento(loja, local_(10), local_(11), profissional=loja.a, status=StatusAgendamento.AGENDADO)
    colidindo = Bloqueio(fornecedor=loja.fornecedor, profissional=loja.a, inicio=local_(10), fim=local_(11))

    with pytest.raises(BloqueioComReserva):
        BloqueioAdmin(Bloqueio, admin.site).save_model(None, colidindo, None, change=False)
    assert colidindo.pk is None

    limpo = Bloqueio(fornecedor=loja.fornecedor, profissional=loja.a, inicio=local_(11), fim=local_(12))
    BloqueioAdmin(Bloqueio, admin.site).save_model(None, limpo, None, change=False)
    assert limpo.pk is not None


@pytest.mark.django_db(transaction=True, serialized_rollback=True)
def test_criar_bloqueio_trava_o_profissional_e_o_da_loja_trava_todos(loja):
    """§10.9 E — o lock que serializa com `criar_reserva`, provado por outra
    conexão (FOR UPDATE NOWAIT). Bloqueio de UM profissional trava só ele;
    bloqueio da loja trava todos os ATENDE ativos. Fora da transação, ninguém
    fica travado (controle)."""
    with transaction.atomic():
        criar_bloqueio(loja.fornecedor, local_(10), local_(11), profissional=loja.a)
        assert travado_por_outra_conexao(Profissional, loja.a.pk)
        assert not travado_por_outra_conexao(Profissional, loja.a2.pk)
    assert not travado_por_outra_conexao(Profissional, loja.a.pk)

    with transaction.atomic():
        criar_bloqueio(loja.fornecedor, local_(14), local_(15))
        assert travado_por_outra_conexao(Profissional, loja.a.pk)
        assert travado_por_outra_conexao(Profissional, loja.a2.pk)
