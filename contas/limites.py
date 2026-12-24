"""Limite de tentativas (T-041, `docs/arch/seguranca-lgpd.md` §16.6, G52).

Onde vale: o *"Entrar"* (o do site e o `/admin/login/`, que usam o mesmo backend e
somam no mesmo contador), o *"Criar conta"*, o *"Esqueci a senha"* (o *"Mandar de
novo"* é o mesmo POST), Minha conta (celular, e-mail e senha; soma com ela a
senha que a equipe confirma ao gerar um link de senha e ao salvar um usuário no Admin) e a busca por CEP.
Passou do limite: 429 com *"Muitas tentativas. Tente de novo em {minutos} min."*
(`docs/mocks/conta-tutor.html` 3, `busca.html` 17).

Como conta: **janela fixa** — o contador de uma janela de N minutos começa no
múltiplo de N e zera na seguinte. Todo POST conta, certo ou errado (o limite é de
tentativas). Cada rota conta por uma ou mais chaves (o IP, o identificador digitado,
o login), e passar de QUALQUER uma recusa. O número de cada limite é parâmetro
(`nucleo/parametros.py`, §4.12).

O contador é próprio, no Postgres (decisão da Thábata, 13/12/2026): um `INSERT …
ON CONFLICT … DO UPDATE … RETURNING` por chave — atômico, sem Redis e sem dependência
nova. ⚠️ Nada de IP, celular ou e-mail em claro no banco nem no log: a chave é um
HMAC (§16.3).
"""

import dataclasses
import datetime
import enum
import ipaddress
import math

from django.db import connection
from django.utils.crypto import salted_hmac

from nucleo.parametros import parametro
from nucleo.tempo import agora

from .conta_tutor import CelularInvalido, normalizar_celular, normalizar_email, tipo_do_identificador
from .models import ContadorDeTentativas

MENSAGEM_MUITAS_TENTATIVAS = "Muitas tentativas. Tente de novo em {minutos} min."

# Quanto tempo a linha de uma janela vencida ainda fica (a limpeza do worker é diária).
GUARDA_DOS_CONTADORES = datetime.timedelta(days=1)

_SAL = "contas.limites"
_EPOCA = datetime.datetime(2000, 1, 1, tzinfo=datetime.UTC)


class Rota(enum.Enum):
    """O valor é o que vai na coluna `rota`."""

    ENTRAR = "entrar"
    CRIAR_CONTA = "criar_conta"
    LINK_SENHA = "link_senha"
    MINHA_CONTA = "minha_conta"
    BUSCA_CEP = "busca_cep"


@dataclasses.dataclass(frozen=True)
class _Regra:
    janela: str  # o parâmetro da janela, em minutos
    limites: dict  # tipo de chave → parâmetro do limite


_REGRAS = {
    Rota.ENTRAR: _Regra(
        "LIMITE_ENTRAR_JANELA_MINUTOS", {"ip": "LIMITE_ENTRAR_POR_IP", "identificador": "LIMITE_ENTRAR_POR_IDENTIFICADOR"}
    ),
    Rota.CRIAR_CONTA: _Regra("LIMITE_CRIAR_CONTA_JANELA_MINUTOS", {"ip": "LIMITE_CRIAR_CONTA_POR_IP"}),
    Rota.LINK_SENHA: _Regra(
        "LIMITE_LINK_SENHA_JANELA_MINUTOS", {"ip": "LIMITE_LINK_SENHA_POR_IP", "identificador": "LIMITE_LINK_SENHA_POR_EMAIL"}
    ),
    Rota.MINHA_CONTA: _Regra("LIMITE_MINHA_CONTA_JANELA_MINUTOS", {"usuario": "LIMITE_MINHA_CONTA_POR_USUARIO"}),
    Rota.BUSCA_CEP: _Regra("LIMITE_BUSCA_CEP_JANELA_MINUTOS", {"ip": "LIMITE_BUSCA_CEP_POR_IP"}),
}


def ip_do_cliente(request):
    """O IP de quem pediu. Em produção o Cloudflare do Render fica na frente e grava o
    `CF-Connecting-IP` (sobrescreve o que o cliente mandar); o `REMOTE_ADDR` lá é o
    proxy, igual para todo mundo — por isso o cabeçalho vem primeiro. O `X-Forwarded-For`
    não é usado: o primeiro item dele é o que o cliente escreveu.

    IPv6 conta pelo /64: um acesso doméstico recebe o /64 inteiro e trocaria de
    endereço a cada tentativa. Valor que não é IP cai no `REMOTE_ADDR`."""
    for valor in (request.META.get("HTTP_CF_CONNECTING_IP"), request.META.get("REMOTE_ADDR")):
        try:
            ip = ipaddress.ip_address((valor or "").strip())
        except ValueError:
            continue
        if ip.version == 6:
            return str(ipaddress.ip_network(f"{ip}/64", strict=False))
        return str(ip)
    return "-"


def identificador_canonico(texto):
    """O mesmo celular, e-mail ou usuário vira a mesma chave, digitado de qualquer jeito:
    `(11) 91234-5678` e `11912345678`; `Ana@Email.com` e `ana@email.com`."""
    texto = (texto or "").strip()
    if not texto:
        return ""
    tipo = tipo_do_identificador(texto)
    if tipo == "email":
        return "email:" + normalizar_email(texto).lower()
    if tipo == "celular":
        try:
            return "celular:" + normalizar_celular(texto)
        except CelularInvalido:  # pragma: no cover — o tipo já garantiu o formato
            pass
    return "usuario:" + texto.lower()


def _inicio_da_janela(instante, minutos):
    segundos = minutos * 60
    decorridos = int((instante - _EPOCA).total_seconds())
    return _EPOCA + datetime.timedelta(seconds=decorridos - decorridos % segundos)


def _chave(rota, tipo, valor):
    return salted_hmac(_SAL, f"{rota.value}:{tipo}:{valor}", algorithm="sha256").hexdigest()


def _incrementar(rota, chave, janela_inicio, instante):
    """+1 no contador e devolve o valor novo — numa instrução só, atômica no Postgres."""
    tabela = connection.ops.quote_name(ContadorDeTentativas._meta.db_table)
    with connection.cursor() as cursor:
        cursor.execute(
            f"""
            INSERT INTO {tabela} (uuid, criado_em, atualizado_em, rota, chave, janela_inicio, contagem)
            VALUES (gen_random_uuid(), %s, %s, %s, %s, %s, 1)
            ON CONFLICT (rota, chave, janela_inicio)
            DO UPDATE SET contagem = {tabela}.contagem + 1, atualizado_em = EXCLUDED.atualizado_em
            RETURNING contagem
            """,
            [instante, instante, rota.value, chave, janela_inicio],
        )
        return cursor.fetchone()[0]


def contar_tentativa(rota, **chaves):
    """Conta uma tentativa em `rota` para cada chave dada (`ip=`, `identificador=`,
    `usuario=`; as que a regra da rota não usa são ignoradas, e uma vazia não conta).
    Devolve `None` se todas estão dentro do limite, ou os minutos até a janela virar
    (pelo menos 1) se alguma passou — a tentativa já foi contada nos dois casos."""
    regra = _REGRAS[rota]
    minutos = parametro(regra.janela)
    instante = agora()
    inicio = _inicio_da_janela(instante, minutos)
    passou = False
    for tipo, nome_do_limite in regra.limites.items():
        valor = chaves.get(tipo)
        if not valor:
            continue
        contagem = _incrementar(rota, _chave(rota, tipo, valor), inicio, instante)
        if contagem > parametro(nome_do_limite):
            passou = True
    if not passou:
        return None
    falta = inicio + datetime.timedelta(minutes=minutos) - instante
    return max(1, math.ceil(falta.total_seconds() / 60))


def mensagem(minutos):
    return MENSAGEM_MUITAS_TENTATIVAS.format(minutos=minutos)


def limpar_contadores():
    """Agendada diária no worker: as janelas vencidas há mais de um dia saem.
    Devolve quantas linhas saíram."""
    apagadas, _ = ContadorDeTentativas.objects.filter(janela_inicio__lt=agora() - GUARDA_DOS_CONTADORES).delete()
    return apagadas
