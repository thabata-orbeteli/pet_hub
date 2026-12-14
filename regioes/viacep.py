"""Cliente do ViaCEP — consulta feita PELO SERVIDOR (§3.8.7).

Só biblioteca padrão: a busca sem cadastro não justifica dependência nova.

⚠️ **O CEP é o dado mais sensível que o visitante digita** (§16.3). Aqui ele não
é logado, não entra em mensagem de exceção e não é guardado. As falhas viram
`ViaCepIndisponivel` com texto fixo e `from None`: a exceção original traz a URL,
e a URL leva o CEP — num traceback de Sentry ele apareceria.

O ViaCEP é um terceiro: lento ou fora do ar não pode prender o worker nem
derrubar a busca. Quem chama decide o que fazer sem ele (a faixa de CEP é nossa).
"""

import concurrent.futures
import contextvars
import http.client
import json
import urllib.error
import urllib.request
from dataclasses import dataclass

from .services import cep_valido

URL = "https://viacep.com.br/ws/{cep}/json/"
# Curto de propósito: o worker síncrono fica parado esperando o terceiro. ⚠️ É o
# prazo de CADA operação de socket, não do pedido inteiro (o DNS fica de fora) —
# `docs/architecture.md` G52.
TIMEOUT_SEGUNDOS = 3
# O prazo do pedido INTEIRO — DNS, conexão, TLS e leitura (T-041, G52). O
# `TIMEOUT_SEGUNDOS` vale por operação de socket e deixa o DNS de fora; só um
# prazo de relógio corta tudo. Limite técnico do cliente, não regra de negócio (§4.12).
PRAZO_TOTAL_SEGUNDOS = 5
LIMITE_DE_BYTES = 64 * 1024


class _SemRedirecionamento(urllib.request.HTTPRedirectHandler):
    """O host é fixo e confiável; um redirecionamento seria o ViaCEP (ou quem o
    comprometeu) mandando o NOSSO servidor fazer um GET em outro lugar. Sem ele o
    3xx vira `HTTPError` e cai em `ViaCepIndisponivel`."""

    def redirect_request(self, *_args, **_kwargs):
        return None


_ABRIDOR = urllib.request.build_opener(_SemRedirecionamento)

# A consulta roda numa thread para o prazo total valer: quem espera é o
# `result(timeout=…)`, e a thread presa no DNS termina sozinha depois, sem segurar
# o request. Poucas threads de propósito — com o ViaCEP travado, as consultas seguintes
# esperam na fila e caem no mesmo prazo, em vez de abrir uma thread cada.
_EXECUTOR = concurrent.futures.ThreadPoolExecutor(max_workers=4, thread_name_prefix="viacep")


class ViaCepIndisponivel(Exception):
    """Timeout, rede, 5xx, redirecionamento ou resposta que não é JSON — o
    terceiro não respondeu como esperado."""


@dataclass(frozen=True)
class DadosCep:
    cep: str
    logradouro: str
    bairro: str  # vazio em cidade sem codificação por logradouro (§3.8.4)
    cidade: str
    uf: str


def consultar_cep(cep):
    """`DadosCep`, ou `None` se o CEP não existe. `cep` já vem normalizado (8
    dígitos) — o que não for isso é erro de quem chama, e nem sai para a rede."""
    if not cep_valido(cep):
        raise ValueError("O CEP precisa ter 8 dígitos.")

    # O contexto de quem chamou vai junto (`copy_context`): o escopo do Sentry mora em
    # contextvars, e assim o breadcrumb da chamada continua no evento do request — e
    # passando pelo `before_breadcrumb` que tira o ViaCEP (G51) — como antes da thread.
    futuro = _EXECUTOR.submit(contextvars.copy_context().run, _consultar, cep)
    try:
        return futuro.result(timeout=PRAZO_TOTAL_SEGUNDOS)
    except concurrent.futures.TimeoutError:
        futuro.cancel()  # ainda na fila: nem sai; já saindo: termina sozinha, ninguém espera
        raise ViaCepIndisponivel("O ViaCEP não respondeu no prazo.") from None


def _consultar(cep):
    """A consulta em si, sem o prazo total — chamada só por `consultar_cep`."""
    try:
        with _ABRIDOR.open(URL.format(cep=cep), timeout=TIMEOUT_SEGUNDOS) as resposta:
            corpo = resposta.read(LIMITE_DE_BYTES)
    except urllib.error.HTTPError as erro:
        if erro.code == 400:  # o ViaCEP chama de 400 o CEP que não tem formato de CEP
            return None
        raise ViaCepIndisponivel("O ViaCEP respondeu com erro.") from None
    # URLError, timeout e queda de conexão são OSError; resposta truncada ou
    # malformada é `HTTPException`, que NÃO é — e escaparia como 500.
    except (OSError, http.client.HTTPException):
        raise ViaCepIndisponivel("O ViaCEP não respondeu.") from None

    try:
        dados = json.loads(corpo)
    except (ValueError, RecursionError):  # RecursionError: JSON aninhado demais
        raise ViaCepIndisponivel("O ViaCEP devolveu algo que não é JSON.") from None
    if not isinstance(dados, dict):
        raise ViaCepIndisponivel("O ViaCEP devolveu um formato inesperado.")

    # CEP que não existe volta 200 com {"erro": true} — antigamente {"erro": "true"}.
    if dados.get("erro") in (True, "true"):
        return None

    return DadosCep(
        cep=_texto(dados.get("cep")),
        logradouro=_texto(dados.get("logradouro")),
        bairro=_texto(dados.get("bairro")),
        cidade=_texto(dados.get("localidade")),
        uf=_texto(dados.get("uf")),
    )


def _texto(valor):
    return valor if isinstance(valor, str) else ""
