"""O atendimento que ficou em aberto depois que o dia terminou — G142
(`docs/architecture.md` §4.23, §7).

O pet que não foi concluído nem declarado não comparecimento até a meia-noite fica
`AGENDADO` (ou `EM_ANDAMENTO`, se o banho começou) sem ninguém saber: a fila só anda no
dia do atendimento (`fila_do_dia`), a consulta de atraso só sai até a meia-noite
(`docs/arch/motor-notificacoes.md` §15.2) e o Resultado só conta o `CONCLUIDO`. Este
módulo é o alerta — **só leitura**: não muda status, não manda mensagem, não mexe em
dinheiro.

- **O dia é o do horário combinado**, em hora de parede (§4.3, §4.17) — a mesma âncora
  de `fila_do_dia.no_dia`: o alerta começa no instante em que os botões da fila acabam.
- **O Pix pendente não entra**: quem o encerra é a expiração (§3.7.3).
"""

import dataclasses
import datetime

from agendamentos.models import Agendamento, StatusAgendamento
from nucleo.tempo import agora, fuso_parede, instante_local

_EM_ABERTO = (StatusAgendamento.AGENDADO, StatusAgendamento.EM_ANDAMENTO)


@dataclasses.dataclass(frozen=True, slots=True)
class DiaEmAberto:
    dia: datetime.date  # o dia de PAREDE do combinado
    pets: tuple  # os nomes, pela hora


def dias_em_aberto(membro, fornecedor, momento=None):
    """Os dias já terminados da unidade que têm atendimento sem desfecho, do mais
    recente para o mais antigo. No escopo do membro (§16.1); uma consulta."""
    hoje = (momento or agora()).astimezone(fuso_parede()).date()
    dias = {}
    for inicio, pet in (
        Agendamento.objects.para(membro)
        .filter(
            reserva__fornecedor=fornecedor,
            status__in=_EM_ABERTO,
            inicio__lt=instante_local(hoje, datetime.time.min),
        )
        .order_by("inicio", "id")
        .values_list("inicio", "pet__nome")
    ):
        dias.setdefault(inicio.astimezone(fuso_parede()).date(), []).append(pet)
    return [DiaEmAberto(dia, tuple(pets)) for dia, pets in sorted(dias.items(), reverse=True)]
