"""O mês como o resultado e os custos o enxergam: uma `date` no dia 1, em hora de
parede (§4.3). Funções puras, sem banco."""

import datetime

from nucleo.tempo import hoje_parede

NOMES_DOS_MESES = (
    "janeiro",
    "fevereiro",
    "março",
    "abril",
    "maio",
    "junho",
    "julho",
    "agosto",
    "setembro",
    "outubro",
    "novembro",
    "dezembro",
)


def mes_de(data):
    """Qualquer dia → o dia 1 do mês dele."""
    return data.replace(day=1)


def mes_atual():
    return mes_de(hoje_parede())


def somar_meses(mes, n):
    total = mes.year * 12 + (mes.month - 1) + n
    return datetime.date(total // 12, total % 12 + 1, 1)


def proximo_mes(mes):
    return somar_meses(mes, 1)


def meses_entre(inicio, fim):
    """Os meses de `inicio` (incluso) a `fim` (excluso)."""
    meses = []
    mes = inicio
    while mes < fim:
        meses.append(mes)
        mes = proximo_mes(mes)
    return meses


def nome_do_mes(mes):
    """`date(2026, 10, 1)` → *"outubro de 2026"*."""
    return f"{NOMES_DOS_MESES[mes.month - 1]} de {mes.year}"


def nome_curto(mes):
    """Só o nome — *"outubro"* —, para as listas de meses da confirmação."""
    return NOMES_DOS_MESES[mes.month - 1]


def lista_de_meses(meses):
    """*"setembro, outubro e novembro"*. Meses de anos diferentes levam o ano."""
    if not meses:
        return ""
    anos = {m.year for m in meses}
    nomes = [nome_curto(m) if len(anos) == 1 else nome_do_mes(m) for m in meses]
    if len(nomes) == 1:
        return nomes[0]
    return ", ".join(nomes[:-1]) + " e " + nomes[-1]


def ler_mes(texto):
    """`"2026-10"` → `date(2026, 10, 1)`; qualquer outra coisa → `None`."""
    try:
        ano, mes = (int(p) for p in (texto or "").split("-"))
        return datetime.date(ano, mes, 1)
    except ValueError:
        return None
