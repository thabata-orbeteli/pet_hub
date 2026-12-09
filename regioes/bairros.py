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

import re
import unicodedata

from django.db.models import F

from nucleo.tempo import agora

from .models import BairroNaoReconhecido, Regiao
from .services import cep_valido, normalizar_cep, resolver_regiao_por_cep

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


def limpar_texto_de_terceiro(texto, tamanho=_TAMANHO_DO_NOME):
    """Texto que vem do ViaCEP — terceiro. Sem caracteres de controle nem de
    formatação (categorias Unicode C*): um NUL derrubaria a gravação no Postgres
    e, com ela, o endereço; um U+202E inverteria o nome na fila de curadoria. E
    cortado no `tamanho` da coluna que o recebe."""
    limpo = "".join(c for c in texto if not unicodedata.category(c).startswith("C"))
    return limpo.strip()[:tamanho]


def registrar_bairro_nao_reconhecido(cidade, texto):
    """Conta o nome para a curadoria (§3.8.2). **Só o nome que o ViaCEP devolveu e
    não casou** (§3.8.1, T-062): bairro vazio — ou que vira vazio depois de limpo —
    não tem o que curar e não cria linha. Atômico sob concorrência: o
    `get_or_create` se apoia na unique `(cidade, nome)`, e o incremento é no banco.
    O `update` não passa pelo `auto_now`, daí o `atualizado_em` explícito — é ele
    que diz à curadoria se o nome ainda aparece."""
    nome = limpar_texto_de_terceiro(texto)
    if not nome:
        return
    registro, _ = BairroNaoReconhecido.objects.get_or_create(cidade=cidade, nome=nome)
    BairroNaoReconhecido.objects.filter(pk=registro.pk).update(
        contagem=F("contagem") + 1, atualizado_em=agora()
    )


def resolver_regiao_do_endereco(cep):
    """A `Regiao` de um endereço sem escolha de ninguém — a do FORNECEDOR
    (`fornecedores.services.derivar_regiao_do_endereco`): o bairro quando o ViaCEP o
    dá e a curadoria o conhece; senão a cidade da faixa; `None` fora das faixas
    curadas ou com CEP inválido. O tutor escolhe o bairro na lista e passa por
    `contas.services.salvar_endereco`.

    A consulta é a de `regioes.cep.preencher_por_cep` — o mesmo teto global e os
    mesmos eventos no `logger`, sem o CEP. Toda queda volta à cidade — o endereço
    nunca deixa de ser gravado por causa do bairro: ViaCEP fora do ar ou teto,
    CEP que o ViaCEP não conhece, cidade divergente da faixa (G20), bairro vazio
    (sem contar) ou desconhecido (contado)."""
    # Import local: `regioes.cep` usa `casar_bairro` e `normalizar_nome` daqui.
    from .cep import Motivo, preencher_por_cep

    cep = normalizar_cep(cep)
    if not cep_valido(cep):
        return None
    faixa = resolver_regiao_por_cep(cep)
    # Uma faixa que já aponta para bairro (curadoria manual) decide sozinha, sem ViaCEP.
    if faixa is None or faixa.tipo != Regiao.Tipo.CIDADE:
        return faixa
    preenchimento = preencher_por_cep(cep)
    if preenchimento.motivo == Motivo.INEXISTENTE:
        return preenchimento.cidade
    if preenchimento.motivo == Motivo.NAO_CASOU:
        registrar_bairro_nao_reconhecido(preenchimento.cidade, preenchimento.bairro_viacep)
    return preenchimento.regiao
