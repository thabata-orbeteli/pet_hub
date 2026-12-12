"""Horas úteis — segunda a sexta, sem feriados nacionais (`cancelamentos.md` §6.3).

É a régua da janela de contestação do não comparecimento (T-034) e, no step 2,
do repasse, que espera a janela fechar (§6.2). Mora no `nucleo` porque não é
regra de agenda: é calendário.

**Feriado nacional** é o da lei federal — 1º/1, Tiradentes, 1º/5, Independência,
Aparecida, Finados, Proclamação da República, Consciência Negra (Lei 14.759/2023),
Natal — mais a **Sexta-feira Santa**, que o calendário federal trata como
nacional. **Carnaval e Corpus Christi ficam de fora**: são ponto facultativo, não
feriado. Feriado estadual e municipal também ficam de fora — a regra fala em
*nacionais*.

A conta é em hora de PAREDE (§4.3): o dia útil é o dia de São Paulo, não o de
Greenwich.
"""

import datetime

from nucleo.tempo import fuso_parede

_FIXOS = (
    (1, 1),  # Confraternização Universal
    (4, 21),  # Tiradentes
    (5, 1),  # Dia do Trabalho
    (9, 7),  # Independência
    (10, 12),  # Nossa Senhora Aparecida
    (11, 2),  # Finados
    (11, 15),  # Proclamação da República
    (11, 20),  # Dia Nacional de Zumbi e da Consciência Negra (Lei 14.759/2023)
    (12, 25),  # Natal
)


def pascoa(ano):
    """Domingo de Páscoa (algoritmo de Meeus/Jones/Butcher, calendário gregoriano)."""
    a = ano % 19
    b, c = divmod(ano, 100)
    d, e = divmod(b, 4)
    f = (b + 8) // 25
    g = (b - f + 1) // 3
    h = (19 * a + b - d - g + 15) % 30
    i, k = divmod(c, 4)
    l = (32 + 2 * e + 2 * i - h - k) % 7  # noqa: E741 — nome do algoritmo
    m = (a + 11 * h + 22 * l) // 451
    mes, dia = divmod(h + l - 7 * m + 114, 31)
    return datetime.date(ano, mes, dia + 1)


def feriados_nacionais(ano):
    """O conjunto das datas de feriado nacional do ano."""
    datas = {datetime.date(ano, mes, dia) for mes, dia in _FIXOS}
    datas.add(pascoa(ano) - datetime.timedelta(days=2))  # Sexta-feira Santa
    return frozenset(datas)


def eh_dia_util(data):
    return data.weekday() < 5 and data not in feriados_nacionais(data.year)


def somar_horas_uteis(instante, horas):
    """O instante em que se completam `horas` horas úteis a partir de `instante`.

    Só conta o tempo que cai num dia útil; fim de semana e feriado não andam o
    relógio. Começando num dia útil, 24 horas úteis caem no **mesmo horário do
    próximo dia útil** (sexta 10h → segunda 10h). Começando num dia que não é
    útil, a conta começa à 0h do próximo dia útil (sábado 10h → terça 0h).
    Devolve no fuso de parede; o chamador compara com `agora()` (UTC) sem
    conversão — datetime aware compara pelo instante.
    """
    if instante.tzinfo is None:
        raise ValueError("somar_horas_uteis exige datetime com fuso (aware).")
    if horas < 0:
        raise ValueError("horas não pode ser negativo.")
    fuso = fuso_parede()
    cursor = instante.astimezone(fuso)
    falta = datetime.timedelta(hours=horas)
    while True:
        meia_noite = datetime.datetime.combine(
            cursor.date() + datetime.timedelta(days=1), datetime.time(0), tzinfo=fuso
        )
        if eh_dia_util(cursor.date()):
            resto_do_dia = meia_noite - cursor
            if falta <= resto_do_dia:
                return cursor + falta
            falta -= resto_do_dia
        cursor = meia_noite
