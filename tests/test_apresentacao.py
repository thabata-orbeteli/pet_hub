"""Filtros de apresentação (E3.5 C1, §17) — as regras de tela do §4.18 que passam
num domínio perfeito e só aparecem no olho: "Incluso" em vez de "R$ 0,00", faixa
de ~10 min em vez de minuto cravado."""

import datetime
from types import SimpleNamespace

import pytest
from django.template import Context, Template

from catalogo.models import PrecoServico
from catalogo.services import LinhaComposta
from nucleo.parametros import REGISTRO, Parametro, parametro
from pets.models import Sexo
from nucleo.templatetags.apresentacao import (
    artigo,
    ate_o_dia,
    com_artigo,
    com_de,
    dia,
    entre,
    faixa_horario,
    preco_item,
    proxima_vaga,
    reais,
)

UTC = datetime.UTC


def _linha(modo, preco_centavos):
    return LinhaComposta(servico_id=1, nome="Banho", preco_centavos=preco_centavos, duracao_minutos=60, modo=modo)


def _local(hora, minuto):
    """Um instante que, em hora de PAREDE, é `hora:minuto` de 2026-09-29 — o
    fuso do piloto é UTC−3 (sem horário de verão desde 2019)."""
    return datetime.datetime(2026, 9, 29, hora + 3, minuto, tzinfo=UTC) if hora + 3 < 24 else (
        datetime.datetime(2026, 9, 30, hora + 3 - 24, minuto, tzinfo=UTC)
    )


# ─── reais ───


@pytest.mark.parametrize(
    "centavos, texto",
    [
        (0, "R$ 0,00"),
        (5, "R$ 0,05"),
        (99, "R$ 0,99"),
        (100, "R$ 1,00"),
        (123450, "R$ 1.234,50"),
        (100000000, "R$ 1.000.000,00"),
    ],
)
def test_reais_formata_centavos(centavos, texto):
    assert reais(centavos) == texto


def test_reais_recusa_negativo():
    """`divmod` daria "R$ -1,99" em silêncio; o formato do negativo é decisão de
    quem precisar dele (extrato, E5), não um acidente do filtro."""
    with pytest.raises(ValueError):
        reais(-1)


# ─── preco_item ───


def test_preco_item_incluso_nunca_mostra_zero():
    """catalogo-servicos §5.3 — 'Incluso', nunca 'R$ 0,00'."""
    assert preco_item(_linha(PrecoServico.Modo.INCLUSO, 0)) == "Incluso"


def test_preco_item_cobrado_mostra_o_valor():
    assert preco_item(_linha(PrecoServico.Modo.COBRADO, 123450)) == "R$ 1.234,50"


def test_preco_item_cobrado_com_zero_centavos_e_bug_a_montante():
    """§3.4.9 — `(modo = INCLUSO) = (preco = 0)` no banco: COBRADO a 0 centavos
    não existe. Se chegar à tela, é bug de quem montou — falha barulhenta
    (§4.23), nunca 'R$ 0,00' em silêncio."""
    with pytest.raises(ValueError):
        preco_item(_linha(PrecoServico.Modo.COBRADO, 0))


def test_preco_item_incluso_com_preco_e_a_celula_crua_nao_o_modo_efetivo():
    """A célula de `PrecoServico` guarda o preço avulso de um INCLUSO (>0). O
    filtro recebe o modo EFETIVO (`compor()`, R2) — a célula crua na tela
    diria 'Incluso' para algo que cobra."""
    with pytest.raises(ValueError):
        preco_item(_linha(PrecoServico.Modo.INCLUSO, 1500))


def test_preco_item_nao_oferece_nao_chega_a_tela():
    with pytest.raises(ValueError):
        preco_item(_linha(PrecoServico.Modo.NAO_OFERECE, 1500))


# ─── faixa_horario ───


@pytest.mark.parametrize(
    "hora, minuto, texto",
    [
        (15, 0, "15h00–15h10"),
        (14, 55, "14h55–15h05"),  # virada de hora
        (23, 55, "23h55–0h05"),  # virada de dia
        (0, 0, "0h00–0h10"),  # meia-noite
        (9, 0, "9h00–9h10"),  # sem zero à esquerda, como `hora_parede`
    ],
)
def test_faixa_horario_em_hora_de_parede(hora, minuto, texto):
    assert faixa_horario(_local(hora, minuto)) == texto


def test_faixa_horario_converte_do_utc_para_o_fuso_de_parede():
    """18h UTC é 15h em São Paulo — sem a conversão sairia '18h00–18h10'."""
    assert faixa_horario(datetime.datetime(2026, 9, 29, 18, 0, tzinfo=UTC)) == "15h00–15h10"


def test_faixa_horario_recusa_datetime_naive():
    """`astimezone` num naive assume o fuso da MÁQUINA — o CI em UTC e o
    notebook em São Paulo mostrariam horas diferentes."""
    with pytest.raises(ValueError):
        faixa_horario(datetime.datetime(2026, 9, 29, 15, 0))


def test_faixa_horario_le_a_largura_do_parametro(monkeypatch):
    monkeypatch.setitem(
        REGISTRO, "FAIXA_HORARIO_MINUTOS", Parametro(15, "architecture.md §4.18", "teste")
    )

    assert faixa_horario(_local(15, 0)) == "15h00–15h15"


def test_faixa_horario_minutos_e_10_no_registro():
    assert parametro("FAIXA_HORARIO_MINUTOS") == 10


# ─── entre e ate_o_dia (Meus agendamentos, T-016) ───


@pytest.mark.parametrize(
    "hora, minuto, texto",
    [(14, 0, "entre 14h e 14h10"), (9, 55, "entre 9h55 e 10h05"), (23, 55, "entre 23h55 e 0h05")],
)
def test_entre_em_hora_de_parede(hora, minuto, texto):
    assert entre(_local(hora, minuto)) == texto


def test_entre_le_a_largura_do_parametro(monkeypatch):
    monkeypatch.setitem(REGISTRO, "FAIXA_HORARIO_MINUTOS", Parametro(15, "architecture.md §4.18", "teste"))

    assert entre(_local(15, 0)) == "entre 15h e 15h15"


def test_ate_o_dia_tem_a_data_local_e_a_hora():
    """22h de parede de terça é quarta em UTC: o dia é o de quem lê."""
    assert ate_o_dia(_local(10, 0)) == "terça, 29/09, às 10h"
    assert ate_o_dia(_local(22, 30)) == "terça, 29/09, às 22h30"


@pytest.mark.parametrize("filtro", [entre, ate_o_dia])
def test_entre_e_ate_o_dia_recusam_datetime_naive(filtro):
    with pytest.raises(ValueError):
        filtro(datetime.datetime(2026, 9, 29, 15, 0))


# ─── proxima_vaga ───


@pytest.mark.parametrize(
    "instante, texto",
    [
        (datetime.datetime(2026, 10, 13, 17, 0, tzinfo=UTC), "terça, 13/10, 14h"),
        (datetime.datetime(2026, 10, 13, 17, 30, tzinfo=UTC), "terça, 13/10, 14h30"),
        # 01h UTC de quarta ainda é terça à noite em São Paulo — o dia vem do fuso de parede.
        (datetime.datetime(2026, 10, 14, 1, 0, tzinfo=UTC), "terça, 13/10, 22h"),
        (datetime.datetime(2026, 10, 18, 12, 0, tzinfo=UTC), "domingo, 18/10, 9h"),
        (datetime.datetime(2026, 10, 17, 15, 0, tzinfo=UTC), "sábado, 17/10, 12h"),
    ],
)
def test_proxima_vaga_traz_dia_da_semana_e_data_em_hora_de_parede(instante, texto):
    """O horizonte é de 30 dias: 'terça, 14h' sozinho seria lido como 'esta terça'."""
    assert proxima_vaga(instante) == texto


def test_proxima_vaga_recusa_datetime_naive():
    with pytest.raises(ValueError):
        proxima_vaga(datetime.datetime(2026, 10, 13, 14, 0))


@pytest.mark.parametrize(
    "data, texto",
    [
        (datetime.date(2026, 9, 17), "quinta, 17/09"),
        (datetime.date(2026, 9, 21), "segunda, 21/09"),
        (datetime.date(2026, 10, 18), "domingo, 18/10"),
    ],
)
def test_dia_traz_dia_da_semana_e_data(data, texto):
    assert dia(data) == texto


def test_dia_recusa_datetime_porque_o_fuso_decide_o_dia():
    """Um instante UTC às 01h de quarta é terça à noite em São Paulo: quem passa
    datetime está pedindo o dia errado em silêncio."""
    with pytest.raises(ValueError):
        dia(datetime.datetime(2026, 10, 14, 1, 0, tzinfo=UTC))


def _pet(sexo, nome="Thor"):
    """O filtro só lê `.sexo` e `.nome` — sem banco."""
    return SimpleNamespace(sexo=sexo, nome=nome)


@pytest.mark.parametrize(
    "sexo, esperado",
    [
        (Sexo.MACHO, "o"),
        (Sexo.FEMEA, "a"),
        (None, ""),  # não informado: sem artigo, nunca um palpite (§4.9)
    ],
)
def test_artigo_nos_tres_estados(sexo, esperado):
    assert artigo(_pet(sexo)) == esperado


@pytest.mark.parametrize("sexo", ["", "X", "macho", 1, True])
def test_artigo_recusa_valor_impossivel(sexo):
    """O banco não tem CHECK de choices (como `especie` e `pelagem`): quem denuncia
    é o filtro, na tela — `""` inclusive, porque o "não informado" é só `None`."""
    with pytest.raises(ValueError):
        artigo(_pet(sexo))


@pytest.mark.parametrize(
    "sexo, nome, esperado",
    [
        (Sexo.MACHO, "Thor", "o Thor"),
        (Sexo.FEMEA, "Mel", "a Mel"),
        (None, "Bolinha", "Bolinha"),  # sem espaço sobrando na frente
    ],
)
def test_com_artigo_junta_o_artigo_ao_nome_sem_espaco_sobrando(sexo, nome, esperado):
    assert com_artigo(_pet(sexo, nome)) == esperado


def test_com_artigo_recusa_valor_impossivel():
    with pytest.raises(ValueError):
        com_artigo(_pet("X"))


# ─── registro no Django ───


def test_artigo_e_com_artigo_estao_registrados_no_template():
    template = Template("{% load apresentacao %}[{{ macho|artigo }}][{{ femea|artigo }}][{{ nulo|artigo }}]|{{ femea|com_artigo }}")

    html = template.render(Context({"macho": _pet("MACHO"), "femea": _pet("FEMEA", "Mel"), "nulo": _pet(None)}))

    assert html == "[o][a][]|a Mel"


def test_os_tres_filtros_estao_registrados_no_template():
    template = Template(
        "{% load apresentacao %}{{ valor|reais }}|{{ linha|preco_item }}|{{ inicio|faixa_horario }}"
    )

    html = template.render(
        Context(
            {
                "valor": 123450,
                "linha": _linha(PrecoServico.Modo.INCLUSO, 0),
                "inicio": datetime.datetime(2026, 9, 29, 18, 0, tzinfo=UTC),
            }
        )
    )

    assert html == "R$ 1.234,50|Incluso|15h00–15h10"


@pytest.mark.parametrize(
    ("sexo", "esperado"),
    [(Sexo.MACHO, "do Thor"), (Sexo.FEMEA, "da Thor"), (None, "de Thor"), ("X", "de Thor")],
)
def test_com_de_junta_do_da_de_ao_nome_e_sexo_impossivel_cai_em_de(sexo, esperado):
    """G54 — "o banho do Thor" · "da Lulu" · "de Mel" (`marca-identidade.md` §5.2.1)."""
    assert com_de(_pet(sexo)) == esperado
