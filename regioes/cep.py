"""O preenchimento pelo CEP e o teto de consultas ao ViaCEP (T-062; G106 (2) e (3)).

É o ponto ÚNICO de consulta ao ViaCEP das três portas — o endereço do tutor, o do
fornecedor (`bairros.resolver_regiao_do_endereco`) e a busca anônima
(`/busca/regiao/`). Serviço, não HTTP: a rota é de quem usa (a do tutor está em
`contas.views`; a T-070 escreve a do fornecedor sobre o mesmo serviço).

⚠️ **O CEP não sai daqui** (§16.3): nem em log, nem em `ConsultaViaCep`, nem em
mensagem de exceção. E o CEP que a nossa faixa não cobre nem vai ao ViaCEP — a
faixa decide primeiro (§3.8.1).
"""

import dataclasses
import datetime
import enum
import logging

from django.core.cache import cache
from django.db.models.functions import Collate

from nucleo.parametros import parametro
from nucleo.tempo import agora

from .bairros import casar_bairro, limpar_texto_de_terceiro, normalizar_nome
from .models import ConsultaViaCep, Regiao
from .services import cep_valido, normalizar_cep, resolver_regiao_por_cep
from .viacep import ViaCepIndisponivel, consultar_cep

# Collation ICU neutra de idioma: existe em todo Postgres compilado com ICU (local, CI, Neon).
ORDEM_ALFABETICA = "und-x-icu"

logger = logging.getLogger(__name__)

JANELA_DO_TETO = datetime.timedelta(hours=1)
# As colunas do `contas.Endereco` que recebem o texto do ViaCEP (sem importar `contas`).
_TAMANHO_DA_RUA = 200
_TAMANHO_DO_BAIRRO = 100


class TetoDeConsultas(ViaCepIndisponivel):
    """Passou de um dos tetos: a consulta NÃO saiu. Subclasse de propósito — quem
    chama segue como com o ViaCEP fora do ar (G106 (2)): lista de bairros + rua à
    mão no tutor, a faixa sozinha na busca anônima. O evento já foi ao `logger`."""


class CepInvalido(ValueError):
    """Não tem oito dígitos. Quem chama recusa com mensagem; nada sai para a rede."""


def _avisar_uma_vez(chave, mensagem, *args):
    """O `logger.error` do teto (§4.23), UMA vez por janela e por processo: quem
    passou do teto repete o POST, e um evento por tentativa gastaria a cota do
    Sentry e esconderia os erros de verdade. O cache é o padrão do Django (memória
    local); com vários processos, chega um aviso de cada — o suficiente."""
    if cache.add(chave, True, timeout=int(JANELA_DO_TETO.total_seconds())):
        logger.error(mensagem, *args)


def consultar_com_teto(cep, cliente=None):
    """`viacep.consultar_cep` atrás dos dois tetos da última hora: o do `cliente`
    (o `PerfilCliente`, quando a consulta é do tutor) e o global. Conta SÓ a consulta
    que sai — a linha é gravada antes da chamada, então timeout e erro do ViaCEP
    também contam (saíram do nosso IP).

    Sem trava: duas consultas ao mesmo tempo podem passar do teto por uma. É um teto
    alto de proteção, não cobrança — o custo de um `SELECT ... FOR UPDATE` global em
    toda consulta não se paga."""
    desde = agora() - JANELA_DO_TETO
    if cliente is not None:
        do_tutor = ConsultaViaCep.objects.filter(cliente=cliente, criado_em__gte=desde).count()
        if do_tutor >= parametro("VIACEP_CONSULTAS_POR_TUTOR_POR_HORA"):
            _avisar_uma_vez(
                f"teto-viacep:tutor:{cliente.pk}",
                "Teto de consultas ao ViaCEP do tutor atingido (perfil id=%s): a consulta não saiu (G106).",
                cliente.pk,
            )
            raise TetoDeConsultas("Teto de consultas do tutor.")
    if ConsultaViaCep.objects.filter(criado_em__gte=desde).count() >= parametro("VIACEP_CONSULTAS_POR_HORA"):
        _avisar_uma_vez("teto-viacep:global", "Teto global de consultas ao ViaCEP atingido: a consulta não saiu (G106, G52).")
        raise TetoDeConsultas("Teto global de consultas.")
    ConsultaViaCep.objects.create(cliente=cliente)
    return consultar_cep(cep)


class Motivo(enum.Enum):
    """Por que o endereço tem (ou não tem) bairro — o que o formulário faz com ele."""

    RECONHECIDO = "reconhecido"  # o ViaCEP deu um bairro curado (ou a faixa já é do bairro)
    NAO_CASOU = "nao_casou"  # o ViaCEP deu um nome que a curadoria não tem
    VAZIO = "vazio"  # o ViaCEP respondeu sem bairro
    INDISPONIVEL = "indisponivel"  # fora do ar, ou o teto de consultas
    DIVERGENTE = "divergente"  # a cidade do ViaCEP não é a da nossa faixa (G20)
    INEXISTENTE = "inexistente"  # a faixa cobre, mas o ViaCEP diz que o CEP não existe
    FORA_DAS_FAIXAS = "fora_das_faixas"  # nenhuma região curada: não sai para o ViaCEP


# Os motivos em que o tutor escolhe o bairro na lista da cidade (§3.8.1).
MOTIVOS_COM_LISTA = frozenset({Motivo.NAO_CASOU, Motivo.VAZIO, Motivo.INDISPONIVEL, Motivo.DIVERGENTE})


@dataclasses.dataclass(frozen=True)
class Preenchimento:
    """O que o CEP diz do endereço. Só leitura: nada foi gravado.

    `regiao`: o bairro reconhecido, ou a cidade da faixa quando não há; `None` fora
    das faixas. `cidade`: a `CIDADE` da faixa. `logradouro`: o do ViaCEP, `""` quando
    ele não deu (CEP geral da cidade, fora do ar, teto). `bairro_viacep`: o texto do
    ViaCEP, para o `bairro_texto` e para a curadoria — nunca decide a região."""

    cep: str
    motivo: Motivo
    cidade: Regiao | None = None
    regiao: Regiao | None = None
    logradouro: str = ""
    bairro_viacep: str = ""

    @property
    def encontrado(self):
        """O endereço pode seguir: a faixa cobre e o CEP existe (ou o ViaCEP não
        pôde dizer — aí a faixa decide sozinha)."""
        return self.motivo not in (Motivo.INEXISTENTE, Motivo.FORA_DAS_FAIXAS)

    @property
    def pede_bairro(self):
        """Sem bairro reconhecido: o tutor escolhe na lista da cidade (§3.8.1)."""
        return self.motivo in MOTIVOS_COM_LISTA

    @property
    def pede_rua(self):
        """O CEP não trouxe a rua: CEP geral da cidade, ou ViaCEP fora do ar/teto."""
        return self.encontrado and not self.logradouro

    def bairros(self):
        """Os bairros ATIVOS da cidade da faixa, em ordem alfabética — nunca de outra
        cidade. Vazio quando o motivo não pede lista.

        A ordem usa a collation ICU `und-x-icu` (maiúscula e acento não separam os nomes:
        "Jardim das Maravilhas" antes de "Jardim Guarará"), e não a do banco: com `C.UTF-8`
        a maiúscula vinha antes, e cada ambiente ordenava de um jeito."""
        if not self.pede_bairro or self.cidade is None:
            return Regiao.objects.none()
        return Regiao.objects.filter(pai=self.cidade, tipo=Regiao.Tipo.BAIRRO, ativa=True).order_by(
            Collate("nome", ORDEM_ALFABETICA), "id"
        )


def preencher_por_cep(cep, cliente=None):
    """CEP → rua, cidade, região, bairros da cidade e o motivo (G106 (3)).

    A cidade sai da nossa faixa (`RegiaoFaixaCep`); só o CEP que ela cobre vai ao
    ViaCEP, pelo teto (`consultar_com_teto`). Fora do ar e teto: `logger.error` sem o
    CEP (§4.23), e a faixa decide sozinha. Não grava nada — nem o endereço, nem a
    curadoria: quem grava decide (`contas.services.salvar_endereco`, `bairros`)."""
    cep = normalizar_cep(cep or "")
    if not cep_valido(cep):
        raise CepInvalido("O CEP precisa ter 8 dígitos.")
    faixa = resolver_regiao_por_cep(cep)
    if faixa is None:
        return Preenchimento(cep=cep, motivo=Motivo.FORA_DAS_FAIXAS)
    # Uma faixa que já aponta para bairro (curadoria manual) decide o bairro sozinha;
    # o ViaCEP ainda é consultado pela rua e para saber se o CEP existe.
    cidade = faixa if faixa.tipo == Regiao.Tipo.CIDADE else faixa.pai

    try:
        dados = consultar_com_teto(cep, cliente)
    except TetoDeConsultas:
        motivo = Motivo.RECONHECIDO if faixa != cidade else Motivo.INDISPONIVEL
        return Preenchimento(cep=cep, motivo=motivo, cidade=cidade, regiao=faixa)
    except ViaCepIndisponivel:
        # Sem "endereço" no texto: a busca anônima também passa por aqui (T-084).
        logger.error("ViaCEP indisponível: o CEP seguiu só pela faixa de CEP (§3.8.1, G52).")
        motivo = Motivo.RECONHECIDO if faixa != cidade else Motivo.INDISPONIVEL
        return Preenchimento(cep=cep, motivo=motivo, cidade=cidade, regiao=faixa)
    if dados is None:
        return Preenchimento(cep=cep, motivo=Motivo.INEXISTENTE, cidade=cidade)

    # Texto de terceiro: sem caractere de controle e no tamanho da coluna que o recebe —
    # um NUL ou uma rua de 64 KB derrubariam a gravação do endereço com 500.
    base = {
        "cep": cep,
        "cidade": cidade,
        "logradouro": limpar_texto_de_terceiro(dados.logradouro, _TAMANHO_DA_RUA),
        "bairro_viacep": limpar_texto_de_terceiro(dados.bairro, _TAMANHO_DO_BAIRRO),
    }
    if faixa != cidade:
        return Preenchimento(motivo=Motivo.RECONHECIDO, regiao=faixa, **base)
    if cidade is None or normalizar_nome(dados.cidade) != normalizar_nome(cidade.nome):
        # Uma vez por janela e por cidade: a busca anônima (T-084) também passa por aqui,
        # e um POST repetido não pode gastar a cota do Sentry (§4.23, como o teto).
        nome = cidade.nome if cidade else "-"
        _avisar_uma_vez(
            f"viacep-divergente:{cidade.pk if cidade else '-'}",
            "A cidade do ViaCEP não é a da nossa faixa de CEP (%s): o CEP ficou na cidade, "
            "sem bairro. Conferir a faixa (G20).",
            nome,
        )
        return Preenchimento(motivo=Motivo.DIVERGENTE, regiao=cidade, **base)

    bairro = casar_bairro(cidade, dados.bairro)
    if bairro is not None:
        return Preenchimento(motivo=Motivo.RECONHECIDO, regiao=bairro, **base)
    motivo = Motivo.NAO_CASOU if normalizar_nome(dados.bairro) else Motivo.VAZIO
    return Preenchimento(motivo=motivo, regiao=cidade, **base)
