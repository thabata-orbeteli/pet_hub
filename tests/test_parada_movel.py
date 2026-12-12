"""E2.3 — disponibilidade do fornecedor MÓVEL (§3.5.5, §10.8 D3).

`ParadaMovel`/`PadraoParadaMovel` com os CHECKs do banco, a validação entre
tabelas no serviço (§4.1.1, G39(a) — T-018), o teto Σ vagas ≤ vans com o lock do Fornecedor, o
desativar van, o Admin passando pelo serviço, e `vagas_livres_movel` — o que
a E2.4 consome para "o primeiro recurso livre, por ordem de cadastro" (D1).

Hora de PAREDE (America/Sao_Paulo) numa data fixa — 21/09/2026, segunda —
conferida em UTC (§4.3). O relógio é congelado em 16/09/2026 12:00 UTC pela
fixture `relogio`: "de hoje em diante" e "ainda não terminou", em
`desativar_van`, dependem dele.

A fixture `duas_empresas` já dá 60 min de vaga aos móveis, e `agenda` já tem
`parada_a` (cidade, 21/09 11h, 1 vaga) — ela não toca as 15h destes testes.
"""

import datetime
import threading
from types import SimpleNamespace

import pytest
from django import forms
from django.contrib import admin
from django.core.exceptions import ValidationError
from django.db import transaction
from psycopg.errors import CheckViolation, UniqueViolation

from agendamentos.admin import PadraoParadaMovelAdmin, PadraoParadaMovelForm, ParadaMovelAdmin, ParadaMovelForm
from agendamentos.models import (
    STATUS_ATIVOS,
    Agendamento,
    DiaSemana,
    PadraoParadaMovel,
    ParadaMovel,
    StatusAgendamento,
)
from agendamentos.services.parada_movel import (
    ParadaComReserva,
    TetoDeVansEstourado,
    VanComAgendamento,
    conferir_duracao_vaga,
    conferir_padrao,
    conferir_parada,
    conferir_teto,
    declarar_parada,
    desativar_van,
    editar_parada,
    salvar_duracao_vaga,
    salvar_padrao,
    vagas_livres_movel,
)
from fornecedores.admin import FornecedorAdmin, VanAdmin, VanForm
from fornecedores.models import AtendimentoRegiao, Fornecedor, Van
from fornecedores.services import TipoFornecedorInvalido
from nucleo.tempo import fuso_parede
from regioes.models import Regiao
from tests.apoio_agenda import aguardar, criar_agendamento, deve_falhar_com, em_thread, esperando_lock

DIA = datetime.date(2026, 9, 21)  # segunda-feira
T15 = datetime.time(15)


def local_(hora, minuto=0, dia=DIA):
    """Hora de parede numa data, no fuso do projeto — compara por instante."""
    return datetime.datetime.combine(dia, datetime.time(hora, minuto), tzinfo=fuso_parede())


@pytest.fixture
def movel(agenda, relogio):
    """Móvel da empresa A com TRÊS vans (`van_a` + duas), a cidade da fixture
    coberta, uma segunda cidade coberta (`outra`) e uma sem cobertura
    (`descoberta`)."""
    f = agenda.fornecedor_a_movel
    van2 = Van.objects.create(fornecedor=f, apelido="Van 2", placa="AAA0A02")
    van3 = Van.objects.create(fornecedor=f, apelido="Van 3", placa="AAA0A03")
    outra = Regiao.objects.create(nome="Outra Cidade", uf="SP", tipo=Regiao.Tipo.CIDADE)
    AtendimentoRegiao.objects.create(fornecedor=f, regiao=outra, tipo=AtendimentoRegiao.Tipo.ATENDIMENTO_MOVEL)
    descoberta = Regiao.objects.create(nome="Descoberta", uf="SP", tipo=Regiao.Tipo.CIDADE)
    return SimpleNamespace(
        **vars(agenda),
        fornecedor=f,
        vans=[agenda.van_a, van2, van3],
        cidade=agenda.regiao,
        outra=outra,
        descoberta=descoberta,
    )


def parada(movel, hora, vagas, regiao=None, minuto=0, dia=DIA, fornecedor=None):
    """Instância NÃO salva — o serviço é quem valida e salva."""
    return ParadaMovel(
        fornecedor=fornecedor or movel.fornecedor,
        regiao=regiao or movel.cidade,
        data=dia,
        horario_inicio=datetime.time(hora, minuto),
        vagas=vagas,
    )


def declarar(movel, hora, vagas, **campos):
    return declarar_parada(parada(movel, hora, vagas, **campos))


def agendar(movel, parada_, van, status=StatusAgendamento.AGENDADO, duracao_minutos=60):
    """Helper de teste: o `criar_reserva` de verdade é da E2.4."""
    inicio, fim = parada_.intervalo(duracao_minutos)
    return criar_agendamento(
        movel, inicio, fim, van=van, parada_movel=parada_, reserva=movel.reserva_a_movel, status=status
    )


def vagas_as_15h(movel):
    return sum(
        ParadaMovel.objects.filter(fornecedor=movel.fornecedor, data=DIA, horario_inicio=T15, ativa=True).values_list(
            "vagas", flat=True
        )
    )


# ─── a — o teto (3.5.5.6) ───


@pytest.mark.django_db
def test_tres_vagas_as_15h_com_tres_vans_passa(movel):
    assert declarar(movel, 15, 3).pk is not None


@pytest.mark.django_db
def test_tres_mais_uma_em_outra_cidade_as_15h_estoura_com_a_mensagem(movel):
    """3 vagas em São Bernardo + 1 em Santo André às 15h = 4 vans. Ele tem 3."""
    declarar(movel, 15, 3)

    with pytest.raises(TetoDeVansEstourado) as excinfo:
        declarar(movel, 15, 1, regiao=movel.outra)

    assert str(excinfo.value) == "Você tem 3 vans, e está abrindo 4 horários às 15h."
    assert (excinfo.value.vans, excinfo.value.horarios) == (3, 4)
    assert excinfo.value.instante == local_(15)
    assert not ParadaMovel.objects.filter(fornecedor=movel.fornecedor, regiao=movel.outra).exists()


@pytest.mark.django_db
def test_adjacencia_15h_e_16h_passa_e_15h30_estoura(movel):
    """'[)' — 15h–16h e 16h–17h não se sobrepõem. O controle (15h30) prova que
    o "passa" não é vazio: meia hora de sobreposição já derruba."""
    declarar(movel, 15, 3)

    assert declarar(movel, 16, 1, regiao=movel.outra).pk is not None

    with pytest.raises(TetoDeVansEstourado) as excinfo:
        declarar(movel, 15, 1, regiao=movel.outra, minuto=30)
    assert str(excinfo.value) == "Você tem 3 vans, e está abrindo 4 horários às 15h30."


@pytest.mark.django_db
def test_candidata_que_cobre_dois_picos_e_conferida_nos_dois(movel):
    """15h30 (1) sobre 15h (2) e 16h (2): às 15h30 dá 3, às 16h dá 3 — passa.
    Com 3 às 16h, o pico é às 16h, não no início da candidata."""
    declarar(movel, 15, 2)
    declarar(movel, 16, 2)
    assert declarar(movel, 15, 1, regiao=movel.outra, minuto=30).pk is not None

    declarar(movel, 17, 3)
    with pytest.raises(TetoDeVansEstourado) as excinfo:
        declarar(movel, 16, 1, regiao=movel.outra, minuto=30)
    assert excinfo.value.instante == local_(17)


@pytest.mark.django_db
def test_sem_van_ativa_nao_abre_horario(movel):
    """§3.9.2 — cadastrar as vans é obrigatório: é o teto."""
    Van.objects.filter(fornecedor=movel.fornecedor).update(ativa=False)

    with pytest.raises(TetoDeVansEstourado) as excinfo:
        declarar(movel, 15, 1)
    assert excinfo.value.vans == 0
    assert "Cadastre as vans" in str(excinfo.value)


# ─── b — editar ───


@pytest.mark.django_db
def test_editar_vagas_para_cima_respeita_o_teto(movel):
    p = declarar(movel, 15, 2)
    declarar(movel, 15, 1, regiao=movel.outra)

    with pytest.raises(TetoDeVansEstourado):
        editar_parada(p, vagas=3)
    p.refresh_from_db()
    assert p.vagas == 2

    assert editar_parada(p, vagas=2).vagas == 2  # a própria linha sai da conta


@pytest.mark.django_db
def test_editar_vagas_abaixo_do_reservado_falha_e_ate_o_reservado_passa(movel):
    p = declarar(movel, 15, 3)
    agendar(movel, p, movel.vans[0])
    agendar(movel, p, movel.vans[1])

    with pytest.raises(ParadaComReserva) as excinfo:
        editar_parada(p, vagas=1)
    assert excinfo.value.campo == "vagas"
    assert "2 atendimentos marcados" in str(excinfo.value)

    assert editar_parada(p, vagas=2).vagas == 2
    assert editar_parada(p, vagas=3).vagas == 3


@pytest.mark.django_db
def test_parada_desativada_soma_zero_no_teto(movel):
    p = declarar(movel, 15, 3)
    editar_parada(p, ativa=False)

    assert declarar(movel, 15, 3, regiao=movel.outra).pk is not None

    with pytest.raises(TetoDeVansEstourado):
        editar_parada(p, ativa=True)
    p.refresh_from_db()
    assert p.ativa is False


@pytest.mark.django_db
@pytest.mark.parametrize(
    "mudanca",
    [{"horario_inicio": datetime.time(16)}, {"data": DIA + datetime.timedelta(days=1)}, {"regiao": "outra"}, {"ativa": False}],
    ids=["horario", "data", "regiao", "desativar"],
)
def test_parada_com_reserva_nao_move_nem_fecha(movel, mudanca):
    """3.5.5.9 — "agenda livre, reserva travada": com atendimento marcado, só
    `vagas` muda. O controle está em `test_editar_vagas_abaixo_do_reservado…`
    (para cima passa)."""
    if "regiao" in mudanca:
        mudanca = {"regiao": movel.outra}
    p = declarar(movel, 15, 2)
    agendar(movel, p, movel.vans[0])

    with pytest.raises(ParadaComReserva) as excinfo:
        editar_parada(p, **mudanca)
    assert excinfo.value.campo is None
    assert "remarque ou cancele" in str(excinfo.value)

    p.refresh_from_db()
    assert (p.horario_inicio, p.data, p.regiao, p.ativa) == (T15, DIA, movel.cidade, True)


@pytest.mark.django_db
def test_parada_com_agendamento_cancelado_pode_mover_e_fechar(movel):
    """O controle do teste acima: agendamento inativo não trava a parada."""
    p = declarar(movel, 15, 2)
    agendar(movel, p, movel.vans[0], status=StatusAgendamento.CANCELADO)

    assert editar_parada(p, horario_inicio=datetime.time(16)).horario_inicio == datetime.time(16)
    assert editar_parada(p, ativa=False).ativa is False


@pytest.mark.django_db
def test_editar_recusa_campo_que_nao_e_editavel_e_fornecedor_nunca_muda(movel):
    p = declarar(movel, 15, 1)
    with pytest.raises(ValueError):
        editar_parada(p, fornecedor=movel.fornecedor_b_movel)

    p.fornecedor = movel.fornecedor_b_movel  # "pela instância", como o Admin
    with pytest.raises(ValueError):
        editar_parada(p)


@pytest.mark.django_db
def test_declarar_e_editar_nao_se_confundem(movel):
    p = declarar(movel, 15, 1)
    with pytest.raises(ValueError):
        declarar_parada(p)
    with pytest.raises(ValueError):
        editar_parada(parada(movel, 16, 1))


# ─── c — desativar van (§3.9.2, D3) ───


@pytest.mark.django_db
def test_desativar_van_que_quebra_o_teto_falha(movel):
    declarar(movel, 15, 3)

    with pytest.raises(TetoDeVansEstourado) as excinfo:
        desativar_van(movel.vans[2])

    assert str(excinfo.value) == "Sem a Van 3 você fica com 2 vans, e já tem 3 horários abertos às 15h de 21/09."
    movel.vans[2].refresh_from_db()
    assert movel.vans[2].ativa is True


@pytest.mark.django_db
def test_desativar_van_com_agendamento_futuro_falha_e_concluido_nao_bloqueia(movel):
    p = declarar(movel, 15, 1)
    agendamento = agendar(movel, p, movel.vans[0])

    with pytest.raises(VanComAgendamento) as excinfo:
        desativar_van(movel.vans[0])
    assert "remaneje antes" in str(excinfo.value)

    agendamento.status = StatusAgendamento.CONCLUIDO
    agendamento.save(update_fields=["status"])
    assert desativar_van(movel.vans[0]).ativa is False


@pytest.mark.django_db
def test_agendamento_ativo_que_ja_terminou_nao_bloqueia_desativar_van(movel):
    """"Futuro" = ainda não terminou (`fim > agora`). Relógio em 16/09: um
    EM_ANDAMENTO esquecido em 01/09 não segura a van."""
    p = declarar(movel, 15, 1, dia=datetime.date(2026, 9, 1))
    agendar(movel, p, movel.vans[0], status=StatusAgendamento.EM_ANDAMENTO)

    assert desativar_van(movel.vans[0]).ativa is False


@pytest.mark.django_db
def test_parada_no_passado_nao_bloqueia_desativar_van(movel):
    """As paradas de 01/09 foram atendidas com as vans de então."""
    declarar(movel, 15, 3, dia=datetime.date(2026, 9, 1))

    assert desativar_van(movel.vans[2]).ativa is False


@pytest.mark.django_db
def test_desativar_van_sem_nada_passa_e_e_idempotente(movel):
    van = desativar_van(movel.vans[1])
    assert van.ativa is False
    van.refresh_from_db()
    assert van.ativa is False
    assert desativar_van(van).ativa is False


# ─── d — concorrência real (D3) ───


@pytest.mark.django_db(transaction=True, serialized_rollback=True)
def test_concorrencia_real_a_segunda_declaracao_espera_o_lock_e_falha(movel):
    """Duas threads, duas conexões, sem mock. t1 declara 2 vagas às 15h e
    SEGURA o lock do Fornecedor (o `atomic` externo fica aberto); t2 declara 2
    em outra cidade às 15h e fica esperando — o teste vê a espera em
    pg_stat_activity. t1 comita; t2 acorda, enxerga a parada comitada e falha
    com TetoDeVansEstourado. No banco, Σ = 2 ≤ 3 vans."""
    travou = threading.Event()
    liberar = threading.Event()
    resultado = {}

    def t1():
        with transaction.atomic():
            declarar(movel, 15, 2)
            travou.set()
            liberar.wait(timeout=10)
        return "comitou"

    def t2():
        travou.wait(timeout=10)
        return declarar(movel, 15, 2, regiao=movel.outra)

    threads = [em_thread(t1, resultado, "t1"), em_thread(t2, resultado, "t2")]
    assert travou.wait(timeout=10)
    assert aguardar(lambda: esperando_lock() >= 1), "t2 deveria estar esperando o lock do Fornecedor"
    assert "t2" not in resultado  # ainda parada no FOR UPDATE

    liberar.set()
    for thread in threads:
        thread.join(timeout=10)

    assert resultado["t1"] == "comitou"
    assert isinstance(resultado["t2"], TetoDeVansEstourado), resultado["t2"]
    assert str(resultado["t2"]) == "Você tem 3 vans, e está abrindo 4 horários às 15h."
    assert vagas_as_15h(movel) == 2


@pytest.mark.demonstracao
@pytest.mark.django_db(transaction=True, serialized_rollback=True)
def test_demonstracao_sem_o_lock_as_duas_declaracoes_passam(movel):
    """O que a D3 evita. As duas threads conferem o teto SEM travar o
    Fornecedor (`conferir_teto` direto, com a instância lida sem FOR UPDATE),
    sincronizam entre conferir e inserir, e as duas passam — Σ = 4 > 3 vans no
    banco. Não protege nada: documenta o risco que o lock fecha."""
    barreira = threading.Barrier(2, timeout=10)
    resultado = {}

    def declarar_sem_lock(regiao):
        def corpo():
            with transaction.atomic():
                fornecedor = Fornecedor.objects.get(pk=movel.fornecedor.pk)  # sem select_for_update
                candidata = parada(movel, 15, 2, regiao=regiao, fornecedor=fornecedor)
                candidata.full_clean()
                conferir_teto(fornecedor, candidata)  # passa nas duas: nenhuma vê a outra
                barreira.wait()
                candidata.save()
            return candidata

        return corpo

    threads = [
        em_thread(declarar_sem_lock(movel.cidade), resultado, "a"),
        em_thread(declarar_sem_lock(movel.outra), resultado, "b"),
    ]
    for thread in threads:
        thread.join(timeout=10)

    assert all(isinstance(resultado[chave], ParadaMovel) for chave in ("a", "b")), resultado
    assert vagas_as_15h(movel) == 4 > 3


# ─── e — os CHECKs, provados pelo banco ───


def parada_no_banco(movel, **campos):
    valores = {"fornecedor": movel.fornecedor, "regiao": movel.cidade, "data": DIA, "horario_inicio": T15, "vagas": 1}
    valores.update(campos)
    return ParadaMovel.objects.create(**valores)


def padrao_no_banco(movel, **campos):
    valores = {
        "fornecedor": movel.fornecedor,
        "regiao": movel.cidade,
        "dia_semana": DiaSemana.SEGUNDA,
        "horario_inicio": T15,
        "vagas": 1,
    }
    valores.update(campos)
    return PadraoParadaMovel.objects.create(**valores)


@pytest.mark.django_db
def test_parada_com_zero_vagas_falha_no_banco(movel):
    with deve_falhar_com(CheckViolation, "parada_movel_vagas_positiva"):
        parada_no_banco(movel, vagas=0)


@pytest.mark.django_db
@pytest.mark.parametrize(
    "hora",
    [datetime.time(15, 15), datetime.time(15, 0, 30), datetime.time(15, 0, 0, 500000)],
    ids=["quinze_min", "segundo_30", "meio_segundo"],
)
def test_parada_fora_da_grade_falha_no_banco(movel, hora):
    with deve_falhar_com(CheckViolation, "parada_movel_na_grade"):
        parada_no_banco(movel, horario_inicio=hora)


@pytest.mark.django_db
def test_parada_repetida_falha_no_banco(movel):
    parada_no_banco(movel)
    with deve_falhar_com(UniqueViolation, "parada_movel_unica"):
        parada_no_banco(movel, vagas=2)
    # Outra cidade no mesmo horário é outra parada — é o caso do teto.
    assert parada_no_banco(movel, regiao=movel.outra).pk is not None


@pytest.mark.django_db
def test_padrao_com_zero_vagas_falha_no_banco(movel):
    with deve_falhar_com(CheckViolation, "padrao_parada_movel_vagas_positiva"):
        padrao_no_banco(movel, vagas=0)


@pytest.mark.django_db
def test_padrao_fora_da_grade_falha_no_banco(movel):
    with deve_falhar_com(CheckViolation, "padrao_parada_movel_na_grade"):
        padrao_no_banco(movel, horario_inicio=datetime.time(15, 15))


@pytest.mark.django_db
def test_padrao_com_dia_da_semana_fora_de_0_a_6_falha_no_banco(movel):
    with deve_falhar_com(CheckViolation, "padrao_parada_movel_dia_semana_valido"):
        padrao_no_banco(movel, dia_semana=7)


@pytest.mark.django_db
def test_padrao_repetido_falha_no_banco(movel):
    padrao_no_banco(movel)
    with deve_falhar_com(UniqueViolation, "padrao_parada_movel_unico"):
        padrao_no_banco(movel, vagas=2)


@pytest.mark.django_db
@pytest.mark.parametrize("duracao", [45, 0])
def test_duracao_da_vaga_fora_da_grade_falha_no_banco(movel, duracao):
    with deve_falhar_com(CheckViolation, "fornecedor_duracao_vaga_na_grade"):
        Fornecedor.objects.filter(pk=movel.fornecedor.pk).update(duracao_vaga_minutos=duracao)


@pytest.mark.django_db
@pytest.mark.parametrize("duracao", [30, 90, None])
def test_duracao_da_vaga_na_grade_ou_nula_passa_no_banco(movel, duracao):
    assert Fornecedor.objects.filter(pk=movel.fornecedor.pk).update(duracao_vaga_minutos=duracao) == 1


@pytest.mark.django_db
def test_agendamento_com_van_sem_parada_falha_no_banco(movel):
    with deve_falhar_com(CheckViolation, "agendamento_van_com_parada"):
        criar_agendamento(movel, local_(15), local_(16), van=movel.vans[0], reserva=movel.reserva_a_movel)


@pytest.mark.django_db
def test_agendamento_com_parada_sem_van_falha_no_banco(movel):
    """Com profissional no lugar da van, `agendamento_um_recurso` passa (um
    recurso) e só a parada fica sem par."""
    with deve_falhar_com(CheckViolation, "agendamento_van_com_parada"):
        criar_agendamento(
            movel,
            local_(15),
            local_(16),
            profissional=movel.profissional_a,
            parada_movel=movel.parada_a,
            reserva=movel.reserva_a_fixo,
        )


@pytest.mark.django_db
def test_agendamento_com_van_sem_parada_e_rejeitado_tambem_pelo_full_clean(movel):
    """O caminho do Admin da E2.4: a validação de constraint do Django precisa
    entender `Exact(IsNull, IsNull)`, senão a tela vira 500."""
    solto = Agendamento(reserva=movel.reserva_a_movel, pet=movel.pet, van=movel.vans[0], inicio=local_(15), fim=local_(16))
    with pytest.raises(ValidationError) as excinfo:
        solto.full_clean()
    assert "van e parada" in str(excinfo.value)


# ─── f — a declaração: a regra entre tabelas mora no serviço (§4.1.1, G39(a)) ───


def parada_nova(movel, fornecedor=None, regiao=None):
    return ParadaMovel(
        fornecedor=fornecedor or movel.fornecedor, regiao=regiao or movel.cidade, data=DIA, horario_inicio=T15, vagas=1
    )


def padrao_novo(movel, fornecedor=None, regiao=None):
    return PadraoParadaMovel(
        fornecedor=fornecedor or movel.fornecedor,
        regiao=regiao or movel.cidade,
        dia_semana=DiaSemana.SEGUNDA,
        horario_inicio=T15,
        vagas=1,
    )


def conferir(declaracao):
    """A porta do serviço de cada um: `conferir_parada` (com o lock do teto) e
    `conferir_padrao` (sem lock — o teto é da parada gerada)."""
    if isinstance(declaracao, ParadaMovel):
        return conferir_parada(declaracao)
    return conferir_padrao(declaracao)


CONSTRUTORES = [parada_nova, padrao_novo]
CONSTRUTORES_IDS = ["parada", "padrao"]


@pytest.mark.django_db
@pytest.mark.parametrize("construir", CONSTRUTORES, ids=CONSTRUTORES_IDS)
def test_servico_recusa_fornecedor_fixo(movel, construir):
    with pytest.raises(ValidationError) as excinfo:
        conferir(construir(movel, fornecedor=movel.fornecedor_a_fixo))
    assert list(excinfo.value.error_dict) == ["fornecedor"]
    assert "fornecedor móvel" in str(excinfo.value)


@pytest.mark.django_db
@pytest.mark.parametrize("construir", CONSTRUTORES, ids=CONSTRUTORES_IDS)
def test_servico_recusa_regiao_nao_coberta(movel, construir):
    with pytest.raises(ValidationError) as excinfo:
        conferir(construir(movel, regiao=movel.descoberta))
    assert list(excinfo.value.error_dict) == ["regiao"]
    assert "não declarou atender" in str(excinfo.value)


@pytest.mark.django_db
@pytest.mark.parametrize("construir", CONSTRUTORES, ids=CONSTRUTORES_IDS)
def test_servico_recusa_movel_sem_duracao_da_vaga(movel, construir):
    Fornecedor.objects.filter(pk=movel.fornecedor.pk).update(duracao_vaga_minutos=None)
    movel.fornecedor.refresh_from_db()

    with pytest.raises(ValidationError) as excinfo:
        conferir(construir(movel))
    assert list(excinfo.value.error_dict) == ["fornecedor"]
    assert "duração da vaga" in str(excinfo.value)


@pytest.mark.django_db
@pytest.mark.parametrize("construir", CONSTRUTORES, ids=CONSTRUTORES_IDS)
def test_servico_aceita_o_caso_certo(movel, construir):
    """O controle: a validação não rejeita o que está certo."""
    conferir(construir(movel))


def _bairro_na_area(movel, cidade, nome="Centro", ativa=True):
    """T-082 — um bairro da `cidade` na área do móvel (*"só alguns bairros"*)."""
    bairro = Regiao.objects.create(nome=nome, uf="SP", tipo=Regiao.Tipo.BAIRRO, pai=cidade, ativa=ativa)
    AtendimentoRegiao.objects.create(
        fornecedor=movel.fornecedor, regiao=bairro, tipo=AtendimentoRegiao.Tipo.ATENDIMENTO_MOVEL
    )
    return bairro


@pytest.mark.django_db
@pytest.mark.parametrize("construir", CONSTRUTORES, ids=CONSTRUTORES_IDS)
def test_servico_aceita_a_cidade_de_quem_atende_so_alguns_bairros_dela(movel, construir):
    """T-082, §3.8.3 — a vaga continua por cidade: quem declarou só um bairro
    ATIVO da cidade abre parada e roteiro na cidade. O controle negativo é a
    própria `descoberta`, recusada antes do bairro."""
    with pytest.raises(ValidationError):
        conferir(construir(movel, regiao=movel.descoberta))
    _bairro_na_area(movel, movel.descoberta)

    conferir(construir(movel, regiao=movel.descoberta))


@pytest.mark.django_db
@pytest.mark.parametrize("construir", CONSTRUTORES, ids=CONSTRUTORES_IDS)
def test_servico_recusa_a_cidade_de_quem_so_tem_bairro_inativo_nela(movel, construir):
    """Só bairro ativo conta (§3.8.3): o inativo não abre a cidade."""
    _bairro_na_area(movel, movel.descoberta, ativa=False)

    with pytest.raises(ValidationError) as excinfo:
        conferir(construir(movel, regiao=movel.descoberta))
    assert "não declarou atender" in str(excinfo.value)


@pytest.mark.django_db
@pytest.mark.parametrize("construir", CONSTRUTORES, ids=CONSTRUTORES_IDS)
def test_servico_recusa_parada_no_bairro_mesmo_declarado(movel, construir):
    """A vaga é por cidade: o bairro na área não vira lugar de parada."""
    bairro = _bairro_na_area(movel, movel.descoberta)

    with pytest.raises(ValidationError) as excinfo:
        conferir(construir(movel, regiao=bairro))
    assert list(excinfo.value.error_dict) == ["regiao"]
    assert "por cidade" in str(excinfo.value)


@pytest.mark.django_db
@pytest.mark.parametrize("construir", CONSTRUTORES, ids=CONSTRUTORES_IDS)
def test_o_model_clean_nao_carrega_mais_a_regra_entre_tabelas(movel, construir):
    """G39(a) — a regra consulta `AtendimentoRegiao`: saiu do `Model.clean()`
    para o serviço (§4.1.1). O `full_clean()` sozinho confere só a linha; é o
    serviço (acima) e o form do Admin (abaixo) que recusam."""
    construir(movel, fornecedor=movel.fornecedor_a_fixo).full_clean()
    construir(movel, regiao=movel.descoberta).full_clean()


@pytest.mark.django_db
def test_declarar_parada_passa_pela_validacao_da_declaracao(movel):
    """A porta do serviço que salva."""
    with pytest.raises(ValidationError):
        declarar_parada(parada_nova(movel, fornecedor=movel.fornecedor_a_fixo))
    with pytest.raises(ValidationError):
        declarar_parada(parada_nova(movel, regiao=movel.descoberta))
    assert not ParadaMovel.objects.filter(data=DIA, horario_inicio=T15).exists()


@pytest.mark.django_db
def test_salvar_padrao_passa_pela_validacao_da_declaracao(movel):
    with pytest.raises(ValidationError):
        salvar_padrao(padrao_novo(movel, fornecedor=movel.fornecedor_a_fixo))
    with pytest.raises(ValidationError):
        salvar_padrao(padrao_novo(movel, regiao=movel.descoberta))
    assert not PadraoParadaMovel.objects.exists()

    assert salvar_padrao(padrao_novo(movel)).pk is not None


# Admin — o ModelForm passa pela MESMA regra, e a devolve no campo certo.

FornecedorForm = forms.modelform_factory(Fornecedor, fields="__all__")


def dados_de_parada(fornecedor, regiao, vagas=1, hora="15:00", data="2026-09-21", ativa=True):
    return {
        "fornecedor": fornecedor.pk,
        "regiao": regiao.pk,
        "data": data,
        "horario_inicio": hora,
        "vagas": vagas,
        "ativa": "on" if ativa else "",
        "origem_padrao": "",
    }


def dados_de_padrao(fornecedor, regiao, vagas=1, hora="15:00"):
    return {
        "fornecedor": fornecedor.pk,
        "regiao": regiao.pk,
        "dia_semana": DiaSemana.SEGUNDA,
        "horario_inicio": hora,
        "vagas": vagas,
        "ativo": "on",
    }


FORMS = [(ParadaMovelForm, dados_de_parada), (PadraoParadaMovelForm, dados_de_padrao)]
FORMS_IDS = ["parada", "padrao"]


@pytest.mark.django_db
@pytest.mark.parametrize("Form, dados", FORMS, ids=FORMS_IDS)
def test_form_do_admin_aceita_o_caso_certo(movel, Form, dados):
    form = Form(data=dados(movel.fornecedor, movel.cidade))

    assert form.is_valid(), form.errors


@pytest.mark.django_db
@pytest.mark.parametrize("Form, dados", FORMS, ids=FORMS_IDS)
def test_form_do_admin_rejeita_fornecedor_fixo(movel, Form, dados):
    form = Form(data=dados(movel.fornecedor_a_fixo, movel.cidade))

    assert not form.is_valid()
    assert list(form.errors) == ["fornecedor"]
    assert "fornecedor móvel" in form.errors["fornecedor"][0]


@pytest.mark.django_db
@pytest.mark.parametrize("Form, dados", FORMS, ids=FORMS_IDS)
def test_form_do_admin_rejeita_regiao_nao_coberta(movel, Form, dados):
    form = Form(data=dados(movel.fornecedor, movel.descoberta))

    assert not form.is_valid()
    assert list(form.errors) == ["regiao"]


@pytest.mark.django_db
@pytest.mark.parametrize("Form, dados", FORMS, ids=FORMS_IDS)
def test_form_do_admin_rejeita_movel_sem_duracao_da_vaga(movel, Form, dados):
    Fornecedor.objects.filter(pk=movel.fornecedor.pk).update(duracao_vaga_minutos=None)
    form = Form(data=dados(movel.fornecedor, movel.cidade))

    assert not form.is_valid()
    assert list(form.errors) == ["fornecedor"]
    assert "duração da vaga" in form.errors["fornecedor"][0]


def dados_de_fornecedor(empresa, tipo, duracao=""):
    return {
        "empresa": empresa.pk,
        "nome": "Pet Shop Teste",
        "tipo": tipo,
        "status": Fornecedor.Status.RASCUNHO,
        "endereco_cep": "09000-000",
        "endereco_logradouro": "Rua Teste",
        "endereco_numero": "1",
        "buffer_minutos": 0,
        "duracao_vaga_minutos": duracao,
        # Obrigatório no móvel desde a T-026 (§3.5.4.5) — o teste da duração não é sobre ele.
        "deslocamento_medio_minutos": 15 if tipo == Fornecedor.Tipo.MOVEL else "",
        "taxi_dog_modo": Fornecedor.TaxiDogModo.NAO_OFERECE,  # o select da tela sempre manda (T-011)
    }


@pytest.mark.django_db
def test_form_do_fornecedor_exige_duracao_da_vaga_no_movel(movel):
    form = FornecedorForm(data=dados_de_fornecedor(movel.empresa_a, Fornecedor.Tipo.MOVEL))

    assert not form.is_valid()
    assert list(form.errors) == ["duracao_vaga_minutos"]
    assert "duração da vaga" in form.errors["duracao_vaga_minutos"][0]


@pytest.mark.django_db
@pytest.mark.parametrize(
    "tipo, duracao", [(Fornecedor.Tipo.MOVEL, 60), (Fornecedor.Tipo.FIXO, "")], ids=["movel_com_60", "fixo_sem"]
)
def test_form_do_fornecedor_aceita_os_casos_certos(movel, tipo, duracao):
    form = FornecedorForm(data=dados_de_fornecedor(movel.empresa_a, tipo, duracao))

    assert form.is_valid(), form.errors


@pytest.mark.django_db
def test_form_do_fornecedor_rejeita_duracao_fora_da_grade(movel):
    """O CHECK, pela validação de constraint do Django — mensagem, não 500."""
    form = FornecedorForm(data=dados_de_fornecedor(movel.empresa_a, Fornecedor.Tipo.MOVEL, 45))

    assert not form.is_valid()
    assert "blocos de 30 minutos" in str(form.errors)


# ─── g1 — a duração da vaga é um LADO do teto (§3.5.5.6) ───


def dados_para_editar(fornecedor, **mudancas):
    """O payload de edição de um fornecedor que já existe, a partir dele mesmo —
    só o que muda vem por `mudancas`."""
    dados = {
        "empresa": fornecedor.empresa_id,
        "nome": fornecedor.nome,
        "tipo": fornecedor.tipo,
        "endereco_cep": fornecedor.endereco_cep or "",
        "endereco_logradouro": fornecedor.endereco_logradouro or "",
        "endereco_numero": fornecedor.endereco_numero or "",
        "buffer_minutos": fornecedor.buffer_minutos,
        "duracao_vaga_minutos": fornecedor.duracao_vaga_minutos or "",
        # Obrigatório no móvel desde a T-026 (§3.5.4.5): o fornecedor de teste nasce sem.
        "deslocamento_medio_minutos": fornecedor.deslocamento_medio_minutos
        or (15 if fornecedor.tipo == Fornecedor.Tipo.MOVEL else ""),
        "taxi_dog_modo": fornecedor.taxi_dog_modo,
        "taxi_dog_preco_centavos": fornecedor.taxi_dog_preco_centavos or "",
    }
    return dados | mudancas


# `get_form` monta os widgets de relação e pergunta a permissão ao request —
# daí o usuário falso que responde "pode" a tudo. O que está sob teste é a
# regra do form, não a permissão.
REQUEST_FALSO = SimpleNamespace(user=SimpleNamespace(has_perm=lambda *a, **k: True))


def form_do_admin_do_fornecedor(fornecedor, **mudancas):
    """Pelo `get_form` do ModelAdmin, e não por um `modelform_factory` local: é
    o form que o Admin de verdade monta, e é ele que a tela usa."""
    Form = FornecedorAdmin(Fornecedor, admin.site).get_form(REQUEST_FALSO, obj=fornecedor, change=True)
    return Form(data=dados_para_editar(fornecedor, **mudancas), instance=fornecedor)


@pytest.mark.django_db
def test_alargar_a_duracao_da_vaga_acima_do_teto_e_recusado(movel):
    """15h e 16h com 3 vagas cada passam a 60 min — '[)' não sobrepõe. A 120 min
    viram 15h–17h e 16h–18h: Σ = 6 às 16h, e ele tem 3 vans.

    Ninguém editou parada nem van; o que mudou foi a LARGURA da janela, que é
    um lado da desigualdade tanto quanto as outras duas."""
    declarar(movel, 15, 3)
    declarar(movel, 16, 3)

    form = form_do_admin_do_fornecedor(movel.fornecedor, duracao_vaga_minutos=120)

    assert not form.is_valid()
    assert list(form.errors) == ["duracao_vaga_minutos"]
    assert form.errors["duracao_vaga_minutos"][0] == "Você tem 3 vans, e está abrindo 6 horários às 16h."


@pytest.mark.django_db
def test_alargar_a_duracao_da_vaga_dentro_do_teto_passa(movel):
    """O controle: a regra não rejeita o alargamento que cabe. Só as 15h
    abertas, então 120 min não sobrepõem nada."""
    declarar(movel, 15, 3)

    form = form_do_admin_do_fornecedor(movel.fornecedor, duracao_vaga_minutos=120)

    assert form.is_valid(), form.errors


@pytest.mark.django_db
def test_conferir_duracao_vaga_pelo_servico(movel):
    """A outra porta da mesma regra, e ela não grava nada ao recusar."""
    declarar(movel, 15, 3)
    declarar(movel, 16, 3)
    movel.fornecedor.duracao_vaga_minutos = 120

    with pytest.raises(TetoDeVansEstourado) as excinfo:
        conferir_duracao_vaga(movel.fornecedor)

    assert (excinfo.value.vans, excinfo.value.horarios) == (3, 6)
    assert excinfo.value.instante == local_(16)
    movel.fornecedor.refresh_from_db()
    assert movel.fornecedor.duracao_vaga_minutos == 60


@pytest.mark.django_db
def test_encurtar_a_duracao_da_vaga_sempre_passa(movel):
    """O outro controle: encurtar só separa o que estava junto — nunca estoura.
    Prova que a conferência olha o valor NOVO, e não simplesmente "mexeu"."""
    declarar(movel, 15, 3)
    declarar(movel, 16, 3)
    movel.fornecedor.duracao_vaga_minutos = 30

    assert salvar_duracao_vaga(movel.fornecedor).duracao_vaga_minutos == 30


@pytest.mark.django_db
def test_duracao_da_vaga_do_fixo_nao_confere_teto(movel):
    """Fornecedor FIXO não tem parada nem van — `_duracao` levantaria
    `TipoFornecedorInvalido` se a conferência não saísse antes."""
    fixo = movel.fornecedor_a_fixo
    fixo.duracao_vaga_minutos = 120

    assert conferir_duracao_vaga(fixo) is fixo


# ─── g — o Admin da parada e da van passam pelo serviço ───


@pytest.mark.django_db
def test_form_do_admin_acima_do_teto_devolve_a_mensagem_em_vagas(movel):
    declarar(movel, 15, 3)
    form = ParadaMovelForm(data=dados_de_parada(movel.fornecedor, movel.outra))

    assert not form.is_valid()
    assert list(form.errors) == ["vagas"]
    assert form.errors["vagas"][0] == "Você tem 3 vans, e está abrindo 4 horários às 15h."


@pytest.mark.django_db
def test_form_do_admin_com_reserva_devolve_o_erro_no_lugar_certo(movel):
    p = declarar(movel, 15, 2)
    agendar(movel, p, movel.vans[0])
    agendar(movel, p, movel.vans[1])

    movido = ParadaMovelForm(data=dados_de_parada(movel.fornecedor, movel.cidade, vagas=2, hora="16:00"), instance=p)
    assert not movido.is_valid()
    assert list(movido.errors) == ["__all__"]
    assert "remarque ou cancele" in movido.errors["__all__"][0]

    p.refresh_from_db()
    reduzido = ParadaMovelForm(data=dados_de_parada(movel.fornecedor, movel.cidade, vagas=1), instance=p)
    assert not reduzido.is_valid()
    assert list(reduzido.errors) == ["vagas"]
    assert "2 atendimentos marcados" in reduzido.errors["vagas"][0]


@pytest.mark.django_db
def test_save_model_do_admin_da_parada_passa_pelo_servico(movel):
    """Decisão f da 3.5.5.9: nunca `obj.save()` direto. Sem o serviço, uma
    parada acima do teto entraria."""
    declarar(movel, 15, 3)
    acima = parada(movel, 15, 1, regiao=movel.outra)

    with pytest.raises(TetoDeVansEstourado):
        ParadaMovelAdmin(ParadaMovel, admin.site).save_model(None, acima, None, change=False)
    assert acima.pk is None

    dentro = parada(movel, 16, 1, regiao=movel.outra)
    ParadaMovelAdmin(ParadaMovel, admin.site).save_model(None, dentro, None, change=False)
    assert dentro.pk is not None


@pytest.mark.django_db
def test_save_model_do_admin_do_padrao_passa_pelo_servico(movel):
    """G39(a) — o Admin do roteiro salva por `salvar_padrao`: sem o serviço, um
    roteiro de fornecedor fixo entraria (o `Model.clean()` não confere mais)."""
    errado = padrao_novo(movel, fornecedor=movel.fornecedor_a_fixo)

    with pytest.raises(ValidationError):
        PadraoParadaMovelAdmin(PadraoParadaMovel, admin.site).save_model(None, errado, None, change=False)
    assert errado.pk is None

    certo = padrao_novo(movel)
    PadraoParadaMovelAdmin(PadraoParadaMovel, admin.site).save_model(None, certo, None, change=False)
    assert certo.pk is not None


def dados_de_van(van, ativa):
    return {"fornecedor": van.fornecedor_id, "apelido": van.apelido, "placa": van.placa, "ativa": "on" if ativa else ""}


@pytest.mark.django_db
def test_form_da_van_desativando_com_agendamento_devolve_o_erro_em_ativa(movel):
    p = declarar(movel, 15, 1)
    agendar(movel, p, movel.vans[0])
    form = VanForm(data=dados_de_van(movel.vans[0], ativa=False), instance=movel.vans[0])

    assert not form.is_valid()
    assert list(form.errors) == ["ativa"]
    assert "remaneje antes" in form.errors["ativa"][0]


@pytest.mark.django_db
def test_form_da_van_desativando_acima_do_teto_devolve_o_erro_em_ativa(movel):
    declarar(movel, 15, 3)
    form = VanForm(data=dados_de_van(movel.vans[2], ativa=False), instance=movel.vans[2])

    assert not form.is_valid()
    assert list(form.errors) == ["ativa"]
    assert form.errors["ativa"][0].startswith("Sem a Van 3")


@pytest.mark.django_db
def test_form_da_van_sem_nada_passa_e_o_save_model_desativa_pelo_servico(movel):
    van = movel.vans[1]
    form = VanForm(data=dados_de_van(van, ativa=False), instance=van)

    assert form.is_valid(), form.errors
    assert form.desativando
    VanAdmin(Van, admin.site).save_model(None, form.instance, form, change=True)

    van.refresh_from_db()
    assert van.ativa is False


@pytest.mark.django_db
def test_form_da_van_que_nao_esta_desativando_nao_confere_nada(movel):
    """Renomear uma van com agendamento é edição comum — não passa pelo teto."""
    p = declarar(movel, 15, 1)
    agendar(movel, p, movel.vans[0])
    dados = dados_de_van(movel.vans[0], ativa=True) | {"apelido": "Van Azul"}
    form = VanForm(data=dados, instance=movel.vans[0])

    assert form.is_valid(), form.errors
    assert not form.desativando


# ─── h — vagas_livres_movel: o que a E2.4 consome ───


@pytest.mark.django_db
@pytest.mark.parametrize("status", list(StatusAgendamento))
def test_vagas_restantes_descontam_so_agendamento_ativo(movel, status):
    """A mesma lista `STATUS_ATIVOS` da constraint (§10.2)."""
    p = declarar(movel, 15, 2, regiao=movel.outra)
    agendar(movel, p, movel.vans[0], status=status)

    [vaga] = vagas_livres_movel(movel.fornecedor, movel.outra, DIA)

    ocupa = status in STATUS_ATIVOS
    assert vaga.parada == p
    assert (vaga.inicio, vaga.fim) == (local_(15), local_(16))
    assert vaga.vagas_restantes == (1 if ocupa else 2)
    assert vaga.vans_livres == (movel.vans[1:] if ocupa else movel.vans)
    assert vaga.disponiveis == (1 if ocupa else 2)


@pytest.mark.django_db
def test_vans_livres_por_ordem_de_cadastro_e_inativa_nunca_aparece(movel):
    """§10.8 D1 — "o primeiro livre, por ordem de cadastro". `Alfa` vem antes
    no alfabeto, mas foi cadastrada depois."""
    alfa = Van.objects.create(fornecedor=movel.fornecedor, apelido="Alfa", placa="AAA0A04")
    aposentada = Van.objects.create(fornecedor=movel.fornecedor, apelido="Aposentada", placa="AAA0A05", ativa=False)
    declarar(movel, 15, 4, regiao=movel.outra)

    [vaga] = vagas_livres_movel(movel.fornecedor, movel.outra, DIA)

    assert vaga.vans_livres == [*movel.vans, alfa]
    assert [v.id for v in vaga.vans_livres] == sorted(v.id for v in vaga.vans_livres)
    assert aposentada not in vaga.vans_livres


@pytest.mark.django_db
def test_van_presa_em_atendimento_mais_longo_nao_esta_livre_na_parada_seguinte(movel):
    """A vaga é de 60 min, mas o atendimento pode ser mais longo (tosa): a van
    que começou às 15h numa cidade não está livre às 16h na outra. Por isso
    `disponiveis` é o mínimo entre vagas e vans."""
    p15 = declarar(movel, 15, 1)
    declarar(movel, 16, 3, regiao=movel.outra)
    agendar(movel, p15, movel.vans[0], duracao_minutos=90)  # 15h–16h30

    [vaga] = vagas_livres_movel(movel.fornecedor, movel.outra, DIA)

    assert vaga.vagas_restantes == 3
    assert vaga.vans_livres == movel.vans[1:]
    assert vaga.disponiveis == 2


@pytest.mark.django_db
def test_parada_esgotada_e_parada_inativa_somem_e_dia_sem_parada_e_vazio(movel):
    esgotada = declarar(movel, 15, 1, regiao=movel.outra)
    agendar(movel, esgotada, movel.vans[0])
    fechada = declarar(movel, 17, 1, regiao=movel.outra)
    editar_parada(fechada, ativa=False)

    assert vagas_livres_movel(movel.fornecedor, movel.outra, DIA) == []
    assert vagas_livres_movel(movel.fornecedor, movel.outra, DIA + datetime.timedelta(days=1)) == []


@pytest.mark.django_db
def test_vagas_livres_em_quatro_queries_por_horario(movel, django_assert_num_queries):
    declarar(movel, 16, 2, regiao=movel.outra)
    declarar(movel, 15, 2, regiao=movel.outra)

    # paradas, vans, agendamentos e as vans escolhidas (T-028, a ordem de
    # preferência) — o resto é Python (§2.3); nunca uma por parada.
    with django_assert_num_queries(4):
        resultado = vagas_livres_movel(movel.fornecedor, movel.outra, DIA)

    assert [vaga.inicio for vaga in resultado] == [local_(15), local_(16)]


@pytest.mark.django_db
def test_vagas_livres_em_fornecedor_fixo_e_erro(movel):
    with pytest.raises(TipoFornecedorInvalido):
        vagas_livres_movel(movel.fornecedor_a_fixo, movel.cidade, DIA)


# ─── i — isolamento §16.1, padrão da E1.3 ───


@pytest.fixture
def declaracoes_nas_duas_empresas(movel):
    b = movel.fornecedor_b_movel
    return SimpleNamespace(
        parada_a=movel.parada_a,
        parada_b=ParadaMovel.objects.create(fornecedor=b, regiao=movel.regiao, data=DIA, horario_inicio=T15, vagas=1),
        padrao_a=padrao_no_banco(movel),
        padrao_b=padrao_no_banco(movel, fornecedor=b),
    )


@pytest.mark.django_db
def test_parada_movel_isolamento_por_empresa(movel, declaracoes_nas_duas_empresas):
    d = declaracoes_nas_duas_empresas

    assert set(ParadaMovel.objects.para(movel.membro_dono_a)) == {d.parada_a}
    assert set(ParadaMovel.objects.para(movel.membro_dono_b)) == {d.parada_b}


@pytest.mark.django_db
def test_parada_movel_isolamento_por_unidade(movel, declaracoes_nas_duas_empresas):
    """O operador preso ao FIXO da empresa A não vê a agenda do móvel dela."""
    assert set(ParadaMovel.objects.para(movel.membro_operador_a_fixo)) == set()


@pytest.mark.django_db
def test_padrao_parada_movel_isolamento_por_empresa(movel, declaracoes_nas_duas_empresas):
    d = declaracoes_nas_duas_empresas

    assert set(PadraoParadaMovel.objects.para(movel.membro_dono_a)) == {d.padrao_a}
    assert set(PadraoParadaMovel.objects.para(movel.membro_dono_b)) == {d.padrao_b}


@pytest.mark.django_db
def test_padrao_parada_movel_isolamento_por_unidade(movel, declaracoes_nas_duas_empresas):
    assert set(PadraoParadaMovel.objects.para(movel.membro_operador_a_fixo)) == set()
