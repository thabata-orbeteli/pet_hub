"""T-018 — o gerador do horizonte e o alerta de horizonte curto (§3.5.5.5,
§4.23.1 caso 4, `docs/arch/hospedagem.md` §13.5).

O relógio é o da fixture `relogio`: quarta, 16/09/2026, 9h de parede. O
horizonte é `ANTECEDENCIA_MAXIMA_DIAS` (30): as segundas dentro dele são 21/09,
28/09, 05/10 e 12/10. O móvel da empresa A tem UMA van (`van_a`) e vaga de
60 min; a "Cidade Teste" é coberta, a "Outra Cidade" é coberta aqui também.
"""

import datetime
import logging
import threading
from types import SimpleNamespace

import pytest
from django.contrib import admin
from django.core.exceptions import ValidationError
from django.db import transaction

from agendamentos.admin import PadraoParadaMovelAdmin, ParadaMovelAdmin
from agendamentos.models import DiaSemana, PadraoParadaMovel, ParadaMovel
from agendamentos.services import horizonte
from agendamentos.services.horizonte import (
    alertar_horizonte_curto,
    gerar_horizonte,
    gerar_horizonte_do_fornecedor,
    horizontes_curtos,
    tarefa_do_horizonte,
)
from agendamentos.services.parada_movel import (
    MENSAGEM_GERADA_FORA_DA_SEMANA,
    declarar_parada,
    editar_parada,
    salvar_padrao,
)
from fornecedores.models import AtendimentoRegiao, Fornecedor, Van
from nucleo.parametros import parametro
from regioes.models import Regiao
from tests.apoio_agenda import AGORA, aguardar, em_thread, esperando_lock

SEGUNDAS = [datetime.date(2026, 9, 21), datetime.date(2026, 9, 28), datetime.date(2026, 10, 5), datetime.date(2026, 10, 12)]
T15 = datetime.time(15)
LOGGER = "agendamentos.services.horizonte"


@pytest.fixture
def movel(duas_empresas, relogio):
    f = duas_empresas.fornecedor_a_movel
    outra = Regiao.objects.create(nome="Outra Cidade", uf="SP", tipo=Regiao.Tipo.CIDADE)
    AtendimentoRegiao.objects.create(fornecedor=f, regiao=outra, tipo=AtendimentoRegiao.Tipo.ATENDIMENTO_MOVEL)
    return SimpleNamespace(**vars(duas_empresas), fornecedor=f, cidade=duas_empresas.regiao, outra=outra, relogio=relogio)


def roteiro(movel, dia=DiaSemana.SEGUNDA, hora=T15, vagas=1, regiao=None, fornecedor=None):
    return salvar_padrao(
        PadraoParadaMovel(
            fornecedor=fornecedor or movel.fornecedor,
            regiao=regiao or movel.cidade,
            dia_semana=dia,
            horario_inicio=hora,
            vagas=vagas,
        )
    )


def paradas(movel, **filtro):
    return ParadaMovel.objects.filter(fornecedor=movel.fornecedor, **filtro).order_by("data", "horario_inicio", "id")


def passar_dias(movel, dias):
    movel.relogio.momento = AGORA + datetime.timedelta(days=dias)


def erros(caplog):
    return [r for r in caplog.records if r.name == LOGGER and r.levelno == logging.ERROR]


# ─── O gerador (§3.5.5.5) ───


@pytest.mark.django_db
def test_gera_as_paradas_do_horizonte_a_partir_do_roteiro(movel):
    padrao = roteiro(movel)

    resultado = gerar_horizonte()

    assert resultado.criadas == 4
    assert list(paradas(movel).values_list("data", flat=True)) == SEGUNDAS
    assert {(p.regiao_id, p.horario_inicio, p.vagas, p.ativa, p.origem_padrao_id) for p in paradas(movel)} == {
        (movel.cidade.pk, T15, 1, True, padrao.pk)
    }
    # Nada além do horizonte: a segunda seguinte (19/10) passa de 30 dias.
    assert parametro("ANTECEDENCIA_MAXIMA_DIAS") == 30


@pytest.mark.django_db
def test_gerar_duas_vezes_nao_duplica(movel):
    roteiro(movel)
    gerar_horizonte()

    segunda = gerar_horizonte()

    assert (segunda.criadas, segunda.ja_existiam, segunda.recusas) == (0, 4, [])
    assert paradas(movel).count() == 4


@pytest.mark.django_db
def test_o_horizonte_rola_com_o_relogio(movel):
    """Uma semana depois, a geração estende o horizonte em uma segunda — e só."""
    roteiro(movel)
    gerar_horizonte()
    passar_dias(movel, 7)

    resultado = gerar_horizonte()

    assert resultado.criadas == 1
    assert paradas(movel).last().data == datetime.date(2026, 10, 19)


@pytest.mark.django_db
def test_parada_cujo_inicio_ja_passou_nao_nasce(movel):
    """Hoje é quarta, 9h: a das 8h já passou; a das 10h ainda dá."""
    roteiro(movel, dia=DiaSemana.QUARTA, hora=datetime.time(8))
    roteiro(movel, dia=DiaSemana.QUARTA, hora=datetime.time(10))

    gerar_horizonte()

    hoje = datetime.date(2026, 9, 16)
    assert list(paradas(movel, data=hoje).values_list("horario_inicio", flat=True)) == [datetime.time(10)]
    assert paradas(movel, horario_inicio=datetime.time(8)).first().data == datetime.date(2026, 9, 23)


@pytest.mark.django_db
def test_roteiro_inativo_e_fornecedor_sem_roteiro_nao_geram(movel):
    padrao = roteiro(movel)
    padrao.ativo = False
    salvar_padrao(padrao)

    assert gerar_horizonte().criadas == 0
    assert not ParadaMovel.objects.exists()


# ─── Editar uma semana não mexe nas outras (§3.5.5.5) ───


@pytest.mark.django_db
def test_editar_uma_semana_nao_mexe_nas_outras(movel):
    """O dado é a vaga concreta: o dono muda 28/09 e fecha 05/10; a geração
    seguinte não desfaz nada, não recria a fechada e não encosta nas outras —
    nem quando o roteiro muda depois."""
    Van.objects.create(fornecedor=movel.fornecedor, apelido="Van 2", placa="AAA0A02")
    padrao = roteiro(movel)
    gerar_horizonte()
    editar_parada(paradas(movel, data=SEGUNDAS[1]).get(), vagas=2)
    editar_parada(paradas(movel, data=SEGUNDAS[2]).get(), ativa=False)
    padrao.vagas = 2
    salvar_padrao(padrao)

    resultado = gerar_horizonte()

    assert resultado.criadas == 0
    assert list(paradas(movel).values_list("data", "vagas", "ativa")) == [
        (SEGUNDAS[0], 1, True),
        (SEGUNDAS[1], 2, True),
        (SEGUNDAS[2], 1, False),
        (SEGUNDAS[3], 1, True),
    ]


@pytest.mark.django_db
def test_parada_movida_pelo_dono_nao_volta_no_lugar_antigo(movel):
    """"Já existe" é por semana do roteiro, não pelo lugar atual: o dono muda
    o horário de 21/09, a cidade de 28/09 e o dia de 05/10; a geração seguinte
    não recria nenhuma no lugar antigo — e o alarme não acusa buraco."""
    roteiro(movel)
    gerar_horizonte()
    editar_parada(paradas(movel, data=SEGUNDAS[0]).get(), horario_inicio=datetime.time(17))
    editar_parada(paradas(movel, data=SEGUNDAS[1]).get(), regiao=movel.outra)
    editar_parada(paradas(movel, data=SEGUNDAS[2]).get(), data=datetime.date(2026, 10, 6))
    passar_dias(movel, 2)

    resultado = gerar_horizonte()

    assert resultado.criadas == 0
    assert list(paradas(movel).values_list("data", "horario_inicio", "regiao_id")) == [
        (SEGUNDAS[0], datetime.time(17), movel.cidade.pk),
        (SEGUNDAS[1], T15, movel.outra.pk),
        (datetime.date(2026, 10, 6), T15, movel.cidade.pk),
        (SEGUNDAS[3], T15, movel.cidade.pk),
    ]
    assert horizontes_curtos() == []


@pytest.mark.django_db
def test_mudar_o_horario_do_roteiro_nao_dobra_as_semanas_ja_geradas(movel):
    """A linha muda de 15h para 16h: as semanas já geradas ficam como estão
    (mudá-las é a tela da T-023); a 16h só nasce na semana nova do horizonte."""
    padrao = roteiro(movel)
    gerar_horizonte()
    padrao.horario_inicio = datetime.time(16)
    salvar_padrao(padrao)
    passar_dias(movel, 7)

    resultado = gerar_horizonte()

    assert resultado.criadas == 1
    assert list(paradas(movel).values_list("data", "horario_inicio")) == [
        *[(data, T15) for data in SEGUNDAS],
        (datetime.date(2026, 10, 19), datetime.time(16)),
    ]


@pytest.mark.django_db
def test_parada_declarada_a_mao_no_mesmo_horario_nao_vira_duplicata(movel):
    """O dono abriu 21/09 15h antes do gerador, com 1 vaga e outra origem: o
    gerador reconhece a vaga (o UNIQUE da parada) e não mexe nela."""
    roteiro(movel)
    manual = ParadaMovel.objects.create(
        fornecedor=movel.fornecedor, regiao=movel.cidade, data=SEGUNDAS[0], horario_inicio=T15, vagas=1
    )

    resultado = gerar_horizonte()

    assert (resultado.criadas, resultado.ja_existiam) == (3, 1)
    manual.refresh_from_db()
    assert manual.origem_padrao is None


# ─── O teto, sob o lock (3.5.5.6, D3) ───


@pytest.mark.django_db
def test_roteiro_que_estoura_o_teto_e_recusado_e_o_resto_segue(movel, caplog):
    """Uma van; duas linhas às 15h de segunda, em cidades diferentes. A
    primeira (por id) fica; a segunda é recusada em cada segunda, com a
    mensagem do teto — e a geração não para por isso (3.5.5.10)."""
    primeiro = roteiro(movel)
    segundo = roteiro(movel, regiao=movel.outra)
    terca = roteiro(movel, dia=DiaSemana.TERCA)

    with caplog.at_level(logging.WARNING, logger=LOGGER):
        resultado = gerar_horizonte()

    assert {p.origem_padrao_id for p in paradas(movel)} == {primeiro.pk, terca.pk}
    assert resultado.criadas == 4 + 4
    assert [r.data for r in resultado.recusas] == SEGUNDAS
    assert {r.padrao.pk for r in resultado.recusas} == {segundo.pk}
    assert resultado.recusas[0].motivo == "Você tem 1 van, e está abrindo 2 horários às 15h."
    aviso = [r for r in caplog.records if r.name == LOGGER and r.levelno == logging.WARNING]
    assert len(aviso) == 1 and "2 horários às 15h" in aviso[0].getMessage()


@pytest.mark.django_db
def test_roteiro_que_perdeu_a_cobertura_e_recusado_sem_quebrar(movel):
    """A cobertura vem antes da agenda (3.5.5.8): se o dono tirou a cidade da
    área depois de montar o roteiro, a parada é recusada pela declaração."""
    roteiro(movel, regiao=movel.outra)
    roteiro(movel, dia=DiaSemana.TERCA)
    AtendimentoRegiao.objects.filter(fornecedor=movel.fornecedor, regiao=movel.outra).delete()

    resultado = gerar_horizonte()

    assert resultado.criadas == 4  # as terças
    assert len(resultado.recusas) == 4
    assert "não declarou atender" in resultado.recusas[0].motivo


@pytest.mark.django_db(transaction=True, serialized_rollback=True)
def test_duas_geracoes_concorrentes_nao_duplicam_nem_estouram_o_teto(movel):
    """Duas threads, duas conexões, sem mock. t1 gera só a linha da cidade e
    SEGURA o lock do Fornecedor; enquanto isso o roteiro ganha uma segunda
    linha às 15h, em outra cidade. t2 gera e fica esperando — o teste vê a
    espera. t1 comita; t2 acorda, enxerga as paradas de t1 (não duplica) e a
    linha nova estoura o teto de uma van (recusada). No banco, uma parada por
    segunda."""
    roteiro(movel)
    segundo = roteiro(movel, regiao=movel.outra)
    PadraoParadaMovel.objects.filter(pk=segundo.pk).update(ativo=False)
    travou = threading.Event()
    liberar = threading.Event()
    resultado = {}

    def t1():
        with transaction.atomic():
            gerado = gerar_horizonte_do_fornecedor(movel.fornecedor.pk)
            travou.set()
            liberar.wait(timeout=10)
        return gerado

    def t2():
        travou.wait(timeout=10)
        return gerar_horizonte_do_fornecedor(movel.fornecedor.pk)

    primeira = em_thread(t1, resultado, "t1")
    assert travou.wait(timeout=10)
    PadraoParadaMovel.objects.filter(pk=segundo.pk).update(ativo=True)
    segunda = em_thread(t2, resultado, "t2")
    assert aguardar(lambda: esperando_lock() >= 1), "t2 deveria estar esperando o lock do Fornecedor"
    assert "t2" not in resultado

    liberar.set()
    for thread in (primeira, segunda):
        thread.join(timeout=10)

    assert resultado["t1"].criadas == 4, resultado["t1"]
    assert (resultado["t2"].criadas, resultado["t2"].ja_existiam) == (0, 4), resultado["t2"]
    assert [r.data for r in resultado["t2"].recusas] == SEGUNDAS
    assert list(paradas(movel).values_list("data", flat=True)) == SEGUNDAS
    assert {p.regiao_id for p in paradas(movel)} == {movel.cidade.pk}


# ─── Um fornecedor que quebra não para os outros (§4.23) ───


@pytest.mark.django_db
def test_fornecedor_que_quebra_e_logado_e_os_outros_seguem(movel, monkeypatch, caplog):
    roteiro(movel)
    roteiro(movel, fornecedor=movel.fornecedor_b_movel)
    original = horizonte.declarar_parada

    def declarar_que_quebra_no_a(parada):
        if parada.fornecedor_id == movel.fornecedor.pk:
            raise RuntimeError("banco caiu no meio")
        return original(parada)

    monkeypatch.setattr(horizonte, "declarar_parada", declarar_que_quebra_no_a)

    with caplog.at_level(logging.ERROR, logger=LOGGER):
        resultado = gerar_horizonte()

    assert resultado.falhas == [movel.fornecedor.pk]
    assert resultado.criadas == 4
    assert ParadaMovel.objects.filter(fornecedor=movel.fornecedor_b_movel).count() == 4
    assert not ParadaMovel.objects.filter(fornecedor=movel.fornecedor).exists()
    assert any(r.exc_info for r in erros(caplog))


# ─── O alerta de horizonte curto (§4.23.1 caso 4) ───


@pytest.mark.django_db
def test_alerta_dispara_quando_o_roteiro_nunca_foi_gerado(movel, caplog):
    """Dois dias depois de montar o roteiro, sem gerador: o buraco começa na
    primeira segunda, e vira `logger.error` (evento no Sentry)."""
    padrao = roteiro(movel)
    passar_dias(movel, 2)

    with caplog.at_level(logging.ERROR, logger=LOGGER):
        curtos = alertar_horizonte_curto()

    assert [(c.padrao.pk, c.primeira_data_sem_parada) for c in curtos] == [(padrao.pk, SEGUNDAS[0])]
    assert curtos[0].fornecedor == movel.fornecedor
    assert len(erros(caplog)) == 1
    assert f"fornecedor id={movel.fornecedor.pk}" in erros(caplog)[0].getMessage()
    assert "2026-09-21" in erros(caplog)[0].getMessage()


@pytest.mark.django_db
def test_alerta_nao_dispara_com_o_horizonte_gerado(movel, caplog):
    """O controle: gerado, sem buraco — e a parada fechada pelo dono conta
    como gerada (foi decisão dele, não falha do gerador)."""
    roteiro(movel)
    passar_dias(movel, 2)
    gerar_horizonte()
    editar_parada(paradas(movel).first(), ativa=False)

    with caplog.at_level(logging.ERROR, logger=LOGGER):
        assert alertar_horizonte_curto() == []
    assert erros(caplog) == []


@pytest.mark.django_db
def test_alerta_dispara_so_abaixo_do_horizonte_minimo_quando_o_gerador_para(movel):
    """Gerado em 16/09 até 16/10 (última segunda: 12/10). O gerador para. A
    próxima segunda é 19/10: o alarme olha até hoje + 28 dias — em 20/09 vai
    até 18/10, sem buraco; em 21/09 vai até 19/10, e dispara."""
    assert parametro("HORIZONTE_MINIMO_DIAS") == 28
    roteiro(movel)
    gerar_horizonte()

    passar_dias(movel, 4)  # 20/09
    assert horizontes_curtos() == []

    passar_dias(movel, 5)  # 21/09
    assert [c.primeira_data_sem_parada for c in horizontes_curtos()] == [datetime.date(2026, 10, 19)]


@pytest.mark.django_db
def test_alerta_espera_a_carencia_do_roteiro_novo_ou_mudado(movel):
    """O gerador é diário: a linha criada ou mudada há menos de um dia ainda
    não passou por ele — o buraco dela não é alarme."""
    roteiro(movel)
    assert horizontes_curtos() == []

    passar_dias(movel, 1)
    assert len(horizontes_curtos()) == 1


@pytest.mark.django_db
def test_alerta_ignora_fornecedor_que_nao_esta_aprovado(movel):
    roteiro(movel)
    passar_dias(movel, 2)
    Fornecedor.objects.filter(pk=movel.fornecedor.pk).update(status=Fornecedor.Status.PAUSADO)

    assert horizontes_curtos() == []


@pytest.mark.django_db
def test_alerta_pega_a_linha_recusada_todo_dia(movel):
    """O roteiro que estoura o teto nunca gera — o buraco dele é o mesmo do
    gerador parado, e o alarme pega."""
    roteiro(movel)
    segundo = roteiro(movel, regiao=movel.outra)
    passar_dias(movel, 2)
    gerar_horizonte()

    assert [(c.padrao.pk, c.primeira_data_sem_parada) for c in horizontes_curtos()] == [(segundo.pk, SEGUNDAS[0])]


# ─── A tarefa diária (§10.4, agendada pela T-021) ───


@pytest.mark.django_db
def test_tarefa_gera_e_confere(movel):
    roteiro(movel)
    passar_dias(movel, 2)

    resultado, curtos = tarefa_do_horizonte()

    assert resultado.criadas == 4
    assert curtos == []


@pytest.mark.django_db
def test_tarefa_alerta_mesmo_quando_o_gerador_quebra(movel, monkeypatch, caplog):
    """O alarme existe para o dia em que o gerador quebra: ele roda assim mesmo."""
    roteiro(movel)
    passar_dias(movel, 2)

    def quebra():
        raise RuntimeError("gerador quebrou")

    monkeypatch.setattr(horizonte, "gerar_horizonte", quebra)

    with caplog.at_level(logging.ERROR, logger=LOGGER):
        # G151 (b): a passada que falhou termina com erro — depois de conferir o horizonte.
        with pytest.raises(RuntimeError, match="gerar o horizonte"):
            tarefa_do_horizonte()

    mensagens = [r.getMessage() for r in erros(caplog)]
    assert any("quebrou" in m for m in mensagens)
    assert any("Horizonte de vagas curto" in m for m in mensagens)


@pytest.mark.django_db
def test_tarefa_termina_com_erro_quando_um_fornecedor_falha(movel, monkeypatch):
    """O fornecedor que quebra é pulado e registrado em `falhas`: sem o erro no fim,
    a passada contaria como certa (G151 (b))."""
    monkeypatch.setattr(horizonte, "gerar_horizonte", lambda: horizonte.ResultadoDaGeracao(falhas=[7]))

    with pytest.raises(RuntimeError, match=r"1 fornecedor\(es\): \[7\]"):
        tarefa_do_horizonte()


# ─── Dúvida 1 (opção 1, 10/12/2026): parada gerada não muda de semana ───


@pytest.mark.django_db
def test_parada_gerada_nao_muda_de_semana_e_a_data_antiga_nao_renasce(movel):
    """Mover a gerada de segunda 21/09 para terça 29/09 (outra semana ISO) é
    recusado no campo `data`, e o banco fica como estava: a geração seguinte
    não tem buraco nem duplicata."""
    roteiro(movel)
    gerar_horizonte()
    gerada = paradas(movel, data=SEGUNDAS[0]).get()

    with pytest.raises(ValidationError) as recusa:
        editar_parada(gerada, data=datetime.date(2026, 9, 29))

    assert recusa.value.message_dict == {"data": [MENSAGEM_GERADA_FORA_DA_SEMANA]}
    gerada.refresh_from_db()
    assert gerada.data == SEGUNDAS[0]
    passar_dias(movel, 2)
    assert gerar_horizonte().criadas == 0
    assert list(paradas(movel).values_list("data", flat=True)) == SEGUNDAS
    assert horizontes_curtos() == []


@pytest.mark.django_db
def test_parada_gerada_muda_de_dia_dentro_da_semana_ate_o_domingo(movel):
    """Controle: a borda é a semana ISO (segunda a domingo), não "mudou de dia"."""
    roteiro(movel)
    gerar_horizonte()

    domingo = editar_parada(paradas(movel, data=SEGUNDAS[0]).get(), data=datetime.date(2026, 9, 27))

    domingo.refresh_from_db()
    assert domingo.data == datetime.date(2026, 9, 27)


@pytest.mark.django_db
def test_parada_declarada_a_mao_muda_de_semana(movel):
    """Controle: a regra é da parada GERADA; a declarada à mão não tem semana
    de roteiro para cobrir."""
    gerada_a_mao = declarar_parada(
        ParadaMovel(fornecedor=movel.fornecedor, regiao=movel.cidade, data=SEGUNDAS[0], horario_inicio=T15, vagas=1)
    )

    editar_parada(gerada_a_mao, data=datetime.date(2026, 9, 29))

    gerada_a_mao.refresh_from_db()
    assert gerada_a_mao.data == datetime.date(2026, 9, 29)


@pytest.mark.django_db
def test_form_do_admin_recusa_mudar_a_gerada_de_semana_no_campo_data(movel, rf, django_user_model):
    """No Admin a recusa sai no campo, não em 500 (`ParadaMovelForm._post_clean`)."""
    roteiro(movel)
    gerar_horizonte()
    gerada = paradas(movel, data=SEGUNDAS[0]).get()
    request = rf.get("/admin/")
    request.user = django_user_model.objects.create_superuser(username="equipe_t018")
    Form = ParadaMovelAdmin(ParadaMovel, admin.site).get_form(request, obj=gerada, change=True)
    dados = {"regiao": movel.cidade.pk, "horario_inicio": "15:00", "vagas": 1, "ativa": "on"}

    outra_semana = Form(data={**dados, "data": "2026-09-29"}, instance=gerada)
    assert not outra_semana.is_valid()
    assert outra_semana.errors == {"data": [MENSAGEM_GERADA_FORA_DA_SEMANA]}

    gerada.refresh_from_db()
    mesma_semana = Form(data={**dados, "data": "2026-09-22"}, instance=gerada)
    assert mesma_semana.is_valid(), mesma_semana.errors


@pytest.mark.parametrize("modelo, classe", [(ParadaMovel, ParadaMovelAdmin), (PadraoParadaMovel, PadraoParadaMovelAdmin)])
def test_admin_da_parada_e_do_roteiro_nao_oferece_apagar(rf, modelo, classe):
    """Parada se fecha (`ativa=False`) e a linha do roteiro se desliga
    (`ativo=False`), nenhuma se apaga: a parada apagada renasceria na geração
    seguinte, e o roteiro apagado deixaria as geradas sem `origem_padrao`. Sem a
    permissão, some também a ação "apagar selecionados"."""
    request = rf.get("/admin/")
    request.user = SimpleNamespace(is_active=True, is_staff=True, is_superuser=True, has_perm=lambda *a, **k: True)
    modelo_admin = classe(modelo, admin.site)

    assert modelo_admin.has_delete_permission(request) is False
    assert "delete_selected" not in modelo_admin.get_actions(request)


def test_origem_da_parada_nunca_se_escolhe_no_admin():
    """Só o gerador grava `origem_padrao`: na criação à mão ela também é
    só leitura, para não cobrir uma semana que o roteiro nunca gerou."""
    modelo_admin = ParadaMovelAdmin(ParadaMovel, admin.site)

    assert "origem_padrao" in modelo_admin.get_readonly_fields(None, obj=None)
    assert "origem_padrao" in modelo_admin.get_readonly_fields(None, obj=ParadaMovel(pk=1))
