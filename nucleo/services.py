"""Exceções de domínio compartilhadas entre apps — §4.19, §10.6.

`ErroDeReserva`/`ReservaInvalida` nasceram em `agendamentos.services.reserva`
(E2.4) e desceram para cá na E3.1: a composição de carrinho (`catalogo`)
também precisa recusar com mensagem pronta para a tela, e `catalogo` não pode
importar de `agendamentos` — a direção é sempre `agendamentos → catalogo`
(ver `fornecedores/models.py`, cabeçalho). Mesma hierarquia, sem classe nova;
`agendamentos.services.reserva` continua expondo os dois nomes, importados
daqui, para não quebrar quem já importa de lá.
"""


class ErroDeReserva(Exception):
    """Base: a mensagem é para a tela, como está."""


class ReservaInvalida(ErroDeReserva):
    """Entrada que não fecha: regra de domínio recusada com mensagem amigável
    (§4.19) — pet de outro tutor, célula ausente, condição não atendida, etc."""
