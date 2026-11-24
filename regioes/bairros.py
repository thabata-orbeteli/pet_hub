"""Bairro pelo texto do ViaCEP, cidade pela faixa de CEP (§3.8.1, revisão de
24/11/2026 — T-009).

Em SBC, Santo André e São Caetano o CEP é por logradouro, e os bairros se
intercalam: não há faixa de CEP por bairro. A cidade continua saindo da nossa
`RegiaoFaixaCep`; o bairro vem do texto que o ViaCEP devolve, casado com os
`BAIRRO` curados daquela cidade e com os apelidos deles.

⚠️ **O texto é o do ViaCEP, consultado pelo servidor — nunca o `bairro_texto`
digitado.** Se fosse o digitado, editar o texto bastaria para o endereço cair
num bairro que o taxi dog cobre.

⚠️ **O CEP não sai daqui** (§16.3): nem em log, nem em `BairroNaoReconhecido`,
nem em mensagem de exceção. E CEP que a nossa faixa não cobre nem vai ao ViaCEP —
o mesmo critério da busca por CEP (`agendamentos.views.escolher_regiao`).
"""

import logging
import re
import unicodedata

from django.db.models import F

from nucleo.tempo import agora

from .models import BairroNaoReconhecido, Regiao
from .services import cep_valido, normalizar_cep, resolver_regiao_por_cep
from .viacep import ViaCepIndisponivel, consultar_cep

logger = logging.getLogger(__name__)

_NAO_ALFANUMERICO = re.compile(r"[^0-9a-z]+")
_TAMANHO_DO_NOME = BairroNaoReconhecido._meta.get_field("nome").max_length


def normalizar_nome(texto):
    """Sem acento, sem caixa, pontuação vira espaço, espaços colapsados — o que
    o ViaCEP e a curadoria escrevem diferente não impede o casamento."""
    sem_acento = "".join(
        c for c in unicodedata.normalize("NFKD", texto) if not unicodedata.combining(c)
    )
    return " ".join(_NAO_ALFANUMERICO.sub(" ", sem_acento.casefold()).split())


def casar_bairro(cidade, texto):
    """O `BAIRRO` ativo filho de `cidade` cujo nome, ou um apelido, casa com
    `texto`; `None` se nenhum casa. Só os filhos da cidade da faixa: o mesmo nome
    em outra cidade não conta."""
    chave = normalizar_nome(texto)
    if not chave:
        return None
    filhos = Regiao.objects.filter(pai=cidade, tipo=Regiao.Tipo.BAIRRO, ativa=True).prefetch_related("apelidos")
    for bairro in filhos:
        nomes = [bairro.nome, *(apelido.nome for apelido in bairro.apelidos.all())]
        if any(normalizar_nome(nome) == chave for nome in nomes):
            return bairro
    return None


def _limpar_texto_de_terceiro(texto):
    """O nome vem do ViaCEP — terceiro. Sem caracteres de controle nem de
    formatação (categorias Unicode C*): um NUL derrubaria a gravação no Postgres
    e, com ela, o endereço; um U+202E inverteria o nome na fila de curadoria."""
    limpo = "".join(c for c in texto if not unicodedata.category(c).startswith("C"))
    return limpo.strip()[:_TAMANHO_DO_NOME]


def registrar_bairro_nao_reconhecido(cidade, texto):
    """Conta o nome para a curadoria (§3.8.2). Atômico sob concorrência: o
    `get_or_create` se apoia na unique `(cidade, nome)`, e o incremento é no
    banco. O `update` não passa pelo `auto_now`, daí o `atualizado_em` explícito
    — é ele que diz à curadoria se o nome ainda aparece."""
    nome = _limpar_texto_de_terceiro(texto)
    registro, _ = BairroNaoReconhecido.objects.get_or_create(cidade=cidade, nome=nome)
    BairroNaoReconhecido.objects.filter(pk=registro.pk).update(
        contagem=F("contagem") + 1, atualizado_em=agora()
    )


def resolver_regiao_do_endereco(cep):
    """A `Regiao` de um endereço: o bairro quando o ViaCEP o dá e a curadoria o
    conhece; senão a cidade da faixa; `None` fora das faixas curadas.

    Toda queda volta à cidade — o endereço nunca deixa de ser gravado por causa
    do bairro:
    - ViaCEP fora do ar → `logger.error` (evento no Sentry, §4.23);
    - CEP que o ViaCEP não conhece → cidade, sem registro;
    - localidade do ViaCEP diferente da cidade da faixa → `logger.error`: a
      faixa é NOSSA e está errada (G20) — evento, não aviso que ninguém lê; e
      casar bairro ali seria casar no lugar errado;
    - bairro vazio ou desconhecido → cidade, e o nome é contado."""
    cep = normalizar_cep(cep)
    if not cep_valido(cep):
        return None
    regiao = resolver_regiao_por_cep(cep)
    # Uma faixa que já aponta para bairro (curadoria manual) decide sozinha.
    if regiao is None or regiao.tipo != Regiao.Tipo.CIDADE:
        return regiao

    try:
        dados = consultar_cep(cep)
    except ViaCepIndisponivel:
        logger.error("ViaCEP indisponível: o endereço ficou na cidade, sem bairro (§3.8.1).")
        return regiao
    if dados is None:
        return regiao
    if normalizar_nome(dados.cidade) != normalizar_nome(regiao.nome):
        logger.error(
            "A cidade do ViaCEP não é a da nossa faixa de CEP (%s): o endereço ficou na cidade, "
            "sem bairro. Conferir a faixa (G20).",
            regiao.nome,
        )
        return regiao

    bairro = casar_bairro(regiao, dados.bairro)
    if bairro is None:
        registrar_bairro_nao_reconhecido(regiao, dados.bairro)
        return regiao
    return bairro
