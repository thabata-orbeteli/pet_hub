"""Documentos legais: versão por documento e aceite registrado — T-079.

Regra em `docs/arch/telas.md` §17.11.21 e `docs/arch/modelagem-dados.md` §3.1.1; telas em
`termos-e-privacidade.html` L1–L6 e A1–A8; texto provisório da T-078 (`docs/legal/`).

- **O texto mora no repositório**, um template por versão em `templates/legal/versoes/`.
  `VERSOES` é o registro: tipo, número, data e o SHA-256 do template. A linha do
  `DocumentoLegal` nasce daqui na primeira vez que alguém pede a versão vigente.
- **Falha barulhenta** (`architecture.md` §4.23): o template que não bate com o hash do
  registro, ou o marcador que fica sem valor, **barra o deploy** (`contas/checks.py`, que o
  `migrate` roda antes de aplicar qualquer coisa). Se escapar, **o site continua no ar**: a
  requisição só registra o erro no log (decisão da Thábata, 24/12/2026). Mudar o texto é
  arquivo novo, versão nova.
- **Quem aceita** (§17.11.21 item 6): o tutor aceita os termos de uso; o dono aceita os
  termos para pet shops **pela empresa** (outro dono da mesma empresa não aceita de novo);
  a política é da pessoa. **O operador nunca vê o aceite.**
- **Sem o novo aceite, só o combinado** (item 7): `tutor_em_dia` e `dono_em_dia` são as
  perguntas das travas (`contas.acesso.aceite_do_tutor`, `aceite_do_dono`).
"""

import dataclasses
import datetime
import functools
import hashlib
import json
import logging
import re
from pathlib import Path

from django.core.exceptions import ImproperlyConfigured
from django.db import IntegrityError, transaction
from django.template import Context, Template
from django.template.loader import get_template
from django.utils.text import slugify

from nucleo.marca import marca
from nucleo.tempo import agora, instante_local

from .models import AceiteDocumento, DocumentoLegal, Membro, PerfilCliente

Tipo = DocumentoLegal.Tipo

logger = logging.getLogger(__name__)


@dataclasses.dataclass(frozen=True, slots=True)
class Versao:
    tipo: str
    numero: int
    data: datetime.date  # a "Versão de {data}" e o início da vigência (meia-noite, hora de parede)
    template: str
    sha256: str


# O registro das versões publicadas. **Publicar versão nova = um PR** que acrescenta o
# template novo e uma linha aqui, com a data em que passa a valer (pode ser futura). Nunca
# edite um template já publicado: o teste do hash recusa, e o deploy também.
VERSOES = (
    Versao(
        Tipo.TERMOS_USO,
        1,
        datetime.date(2026, 12, 13),
        "legal/versoes/termos_de_uso_v1.html",
        "f563cb10622832a4857c95395fa8780bf298ccecd977ae99420f13f5a754ced7",
    ),
    Versao(
        Tipo.TERMOS_PET_SHOP,
        1,
        datetime.date(2026, 12, 13),
        "legal/versoes/termos_para_pet_shops_v1.html",
        "8c311bc817f9e72a1f2d88f22280c2c4fc23a3aac0125a89d1401d8e947b1e79",
    ),
    Versao(
        Tipo.POLITICA_PRIVACIDADE,
        1,
        datetime.date(2026, 12, 13),
        "legal/versoes/politica_de_privacidade_v1.html",
        "dc15926ee05baa4e52be0cbc5fa4c6dee152ca66851443ada6ca7e7e9fa297d3",
    ),
    # v2 (19/12/2026): corrige duas frases da v1 — o pet atendido fica com o pet shop na
    # exclusão de conta (T-042) e a senha é guardada em hash. Nenhum aceite real da v1.
    Versao(
        Tipo.POLITICA_PRIVACIDADE,
        2,
        datetime.date(2026, 12, 19),
        "legal/versoes/politica_de_privacidade_v2.html",
        "5e8ac587777f80c1b9904814857d541e2cc20bc4d3725598932945ef813d0434",
    ),
    # v2 (28/12/2026, G142): o dono ainda declara, em até 7 dias, o não comparecimento
    # que esqueceu no dia.
    Versao(
        Tipo.TERMOS_PET_SHOP,
        2,
        datetime.date(2026, 12, 28),
        "legal/versoes/termos_para_pet_shops_v2.html",
        "6436dba097440b17f260447c49e860d9cf82af0c4c94aa008f6a8f06f1975314",
    ),
)

# A rota de cada documento — o rodapé, a linha do aceite e os links entre os textos.
URL_DO_TIPO = {
    Tipo.TERMOS_USO: "termos_de_uso",
    Tipo.TERMOS_PET_SHOP: "termos_para_pet_shops",
    Tipo.POLITICA_PRIVACIDADE: "politica_de_privacidade",
}

DO_TUTOR = (Tipo.TERMOS_USO, Tipo.POLITICA_PRIVACIDADE)
DO_DONO = (Tipo.TERMOS_PET_SHOP, Tipo.POLITICA_PRIVACIDADE)


class TextoForaDoRegistro(ImproperlyConfigured):
    """O template de uma versão publicada não é o que o registro diz — texto trocado sem
    versão nova, ou registro sem template."""


# ─── As versões ───


def _caminho(versao):
    return Path(get_template(versao.template).origin.name)


@functools.lru_cache(maxsize=32)
def _bytes_e_hash(caminho):
    """Lido uma vez por processo: o template publicado não muda com o servidor no ar."""
    conteudo = Path(caminho).read_bytes()
    return conteudo, hashlib.sha256(conteudo).hexdigest()


def hash_do_texto(versao):
    """O SHA-256 dos bytes do template — o texto como está no repositório."""
    return _bytes_e_hash(str(_caminho(versao)))[1]


def hash_do_texto_aceito(versao):
    """O que vai no `DocumentoLegal.hash`: o template **e os valores dos marcadores** que
    ele usa (marca, razão social, CNPJ, contatos). Trocar o nome da marca ou o contato
    muda o texto que a pessoa leu — e isso também é versão nova, não troca em silêncio."""
    conteudo = _bytes_e_hash(str(_caminho(versao)))[0]
    contexto = valores_dos_marcadores()
    usados = {nome: _valor(contexto, nome) for nome in sorted(set(_MARCADOR.findall(conteudo.decode("utf-8"))))}
    return hashlib.sha256(conteudo + json.dumps(usados, sort_keys=True, ensure_ascii=False).encode("utf-8")).hexdigest()


def conferir_texto(versao):
    """Levanta `TextoForaDoRegistro` se o template não bate com o hash registrado."""
    achado = hash_do_texto(versao)
    if achado != versao.sha256:
        raise TextoForaDoRegistro(
            f"{versao.template} mudou depois de publicado (hash {achado[:12]}…, registro "
            f"{versao.sha256[:12]}…). Texto novo é arquivo novo, com a versão seguinte."
        )


def marcadores_sem_valor(versao):
    fonte = _bytes_e_hash(str(_caminho(versao)))[0].decode("utf-8")
    contexto = valores_dos_marcadores()
    return sorted({nome for nome in _MARCADOR.findall(fonte) if _sem_valor(contexto, nome)})


def conferir_marcadores(versao):
    """Levanta `TextoForaDoRegistro` se um marcador do texto está sem valor."""
    if faltando := marcadores_sem_valor(versao):
        raise TextoForaDoRegistro(f"{versao.template}: marcador sem valor: {', '.join(faltando)}.")


def conferir_hash_do_banco(versao, hash_do_banco):
    """Levanta `TextoForaDoRegistro` se a linha do banco guarda outro texto."""
    if hash_do_banco != hash_do_texto_aceito(versao):
        raise TextoForaDoRegistro(
            f"{Tipo(versao.tipo).label} · versão {versao.numero} está no banco com outro hash: o texto publicado ou um marcador (marca, "
            "razão social, contato) mudou. Publique versão nova."
        )


def _so_registra(conferir, *args):
    """Na requisição: o texto fora do registro vai ao log como erro, e a tela segue."""
    try:
        conferir(*args)
    except TextoForaDoRegistro as erro:
        logger.error("Documento legal fora do registro: %s", erro)


def _vigencia(versao):
    return instante_local(versao.data, datetime.time(0))


def versao_vigente(tipo, momento=None):
    """A `Versao` do registro que vale em `momento`: a de maior número já em vigor. A
    versão 1 não tem anterior — antes da data dela, vale ela mesma."""
    momento = momento or agora()
    do_tipo = [v for v in VERSOES if v.tipo == tipo]
    if not do_tipo:
        raise ImproperlyConfigured(f"Nenhuma versão de {tipo} no registro.")
    validas = [v for v in do_tipo if _vigencia(v) <= momento] or [min(do_tipo, key=lambda v: v.numero)]
    return max(validas, key=lambda v: v.numero)


def documento(versao):
    """A linha do `DocumentoLegal` da `versao` — criada na primeira vez. A linha que já
    existe com outro hash é texto trocado: o deploy é barrado (`contas/checks.py`), e aqui
    só se registra o erro."""
    _so_registra(conferir_texto, versao)
    valores = {"hash": hash_do_texto_aceito(versao), "vigente_desde": _vigencia(versao)}
    linha, _ = DocumentoLegal.objects.get_or_create(tipo=versao.tipo, versao=versao.numero, defaults=valores)
    _so_registra(conferir_hash_do_banco, versao, linha.hash)
    return linha


def vigente(tipo):
    """O `DocumentoLegal` vigente do `tipo`."""
    return documento(versao_vigente(tipo))


# ─── O texto ───

# Valores do PERÍODO DE TESTE (decisão da Thábata, 13/12/2026 — `docs/legal/README.md`):
# visivelmente falsos (`.example` é domínio reservado, o CNPJ zerado não existe).
# ⚠️ TROCAR pelos reais antes do oficial — e a troca pede versão nova da política.
CNPJ_DO_TESTE = "00.000.000/0000-00"


def _dominio_do_teste():
    return f"{slugify(marca()['name'])}.example"


def valores_dos_marcadores():
    """O contexto dos marcadores do texto (`docs/legal/README.md`). `BRAND` vem da
    configuração (nunca o nome escrito à mão)."""
    brand = marca()
    dominio = _dominio_do_teste()
    return {
        "BRAND": brand,
        "LEGAL": {"razao_social": f"{brand['name']} (empresa em constituição)", "cnpj": CNPJ_DO_TESTE},
        "CONTATO_EQUIPE": f"contato@{dominio}",
        "CONTATO_PRIVACIDADE": f"privacidade@{dominio}",
    }


_MARCADOR = re.compile(r"\{\{\s*([\w.]+)\s*\}\}")


def _valor(contexto, nome):
    """O valor de `{{ A.b }}` no contexto, ou ``""``."""
    valor = contexto
    for parte in nome.split("."):
        if not isinstance(valor, dict) or not valor.get(parte):
            return ""
        valor = valor[parte]
    return str(valor)


def _sem_valor(contexto, nome):
    return not _valor(contexto, nome)


def renderizar(versao):
    """O HTML do texto da `versao`. Marcador sem valor barra o deploy
    (`docs/legal/README.md`); aqui, sai vazio e o erro vai ao log."""
    _so_registra(conferir_marcadores, versao)
    fonte = _bytes_e_hash(str(_caminho(versao)))[0].decode("utf-8")
    return Template(fonte).render(Context(valores_dos_marcadores()))


_TITULO_DE_SECAO = re.compile(r'<h2 id="(titulo-secao-\d+)">(.*?)</h2>', re.S)


def sumario(html):
    """As seções do texto renderizado, para o sumário: `[(âncora, título)]`."""
    return [(ancora.replace("titulo-", ""), re.sub(r"<[^>]+>", "", titulo)) for ancora, titulo in _TITULO_DE_SECAO.findall(html)]


# ─── Quem falta aceitar ───


@dataclasses.dataclass(frozen=True, slots=True)
class Pendencia:
    documento: DocumentoLegal
    empresa: object = None  # a `Empresa`, nos termos para pet shops

    @property
    def tipo(self):
        return self.documento.tipo


@dataclasses.dataclass(frozen=True, slots=True)
class Pendencias:
    """O que falta o usuário aceitar, por papel. A política conta para os dois papéis."""

    tutor: bool  # tem `PerfilCliente`
    dono: bool  # é DONO de alguma empresa
    lista: tuple

    def _tipos(self):
        return {p.tipo for p in self.lista}

    @property
    def tutor_em_dia(self):
        return not (self.tutor and self._tipos() & set(DO_TUTOR))

    @property
    def dono_em_dia(self):
        return not (self.dono and self._tipos() & set(DO_DONO))

    def __bool__(self):
        return bool(self.lista)


SEM_PENDENCIA = Pendencias(tutor=False, dono=False, lista=())


def _empresas_do_dono(usuario):
    return [m.empresa for m in Membro.objects.select_related("empresa").filter(user=usuario, papel=Membro.Papel.DONO).order_by("id")]


def pendencias(usuario):
    """O que `usuario` ainda não aceitou da versão vigente de cada documento que é dele.

    - tutor (`PerfilCliente`): termos de uso e política, da pessoa;
    - dono: termos para pet shops **de cada empresa** (basta um dono da empresa ter
      aceitado) e a política, da pessoa;
    - operador, superusuário e visitante: nada — o operador nunca vê o aceite."""
    if not getattr(usuario, "is_authenticated", False):
        return SEM_PENDENCIA
    tutor = PerfilCliente.objects.filter(user=usuario).exists()
    empresas = _empresas_do_dono(usuario)
    if not tutor and not empresas:
        return SEM_PENDENCIA
    lista = []
    if tutor:
        termos = vigente(Tipo.TERMOS_USO)
        if not AceiteDocumento.objects.filter(usuario=usuario, documento=termos, empresa__isnull=True).exists():
            lista.append(Pendencia(termos))
    if empresas:
        termos_pet_shop = vigente(Tipo.TERMOS_PET_SHOP)
        aceitas = set(
            AceiteDocumento.objects.filter(documento=termos_pet_shop, empresa__in=empresas).values_list("empresa_id", flat=True)
        )
        lista += [Pendencia(termos_pet_shop, empresa) for empresa in empresas if empresa.pk not in aceitas]
    politica = vigente(Tipo.POLITICA_PRIVACIDADE)
    if not AceiteDocumento.objects.filter(usuario=usuario, documento=politica, empresa__isnull=True).exists():
        lista.append(Pendencia(politica))
    return Pendencias(tutor=tutor, dono=bool(empresas), lista=tuple(lista))


# ─── O aceite ───


def _registrar(usuario, pendencia, momento):
    """Um aceite. Corrida com o outro dono da mesma empresa (ou duplo clique): a
    constraint única recusa o segundo, e o aceite que ficou vale pelos dois."""
    try:
        with transaction.atomic():
            AceiteDocumento.objects.create(
                usuario=usuario, documento=pendencia.documento, empresa=pendencia.empresa, aceito_em=momento
            )
    except IntegrityError:
        pass


def aceitar(usuario, lista):
    """Registra o aceite de cada `Pendencia` de `lista` — a tela de novo aceite passa as
    que mostrou, para a pessoa aceitar só o que leu. A empresa só entra nos termos para
    pet shops, e só se `usuario` for DONO dela."""
    momento = agora()
    donas = {e.pk for e in _empresas_do_dono(usuario)}
    for pendencia in lista:
        if (pendencia.tipo == Tipo.TERMOS_PET_SHOP) != (pendencia.empresa is not None):
            raise ValueError(f"{pendencia.tipo}: só os termos para pet shops são aceitos pela empresa.")
        if pendencia.empresa is not None and pendencia.empresa.pk not in donas:
            raise ValueError("Só o dono aceita os termos para pet shops pela empresa.")
    # O botão aceita tudo o que a tela mostrou, ou nada (§4.1: várias linhas, uma transação).
    with transaction.atomic():
        for pendencia in lista:
            _registrar(usuario, pendencia, momento)


def aceitar_na_criacao_da_conta(usuario):
    """*"Ao continuar, você aceita os termos de uso e a política de privacidade."* —
    o botão de "Criar conta" é o aceite (§17.11.21 item 4)."""
    aceitar(usuario, [Pendencia(vigente(Tipo.TERMOS_USO)), Pendencia(vigente(Tipo.POLITICA_PRIVACIDADE))])


def aceitar_no_cadastro(usuario):
    """O passo 1 do cadastro do fornecedor (*"Ao continuar, você aceita os termos para
    pet shops e a política de privacidade."*): a política, da pessoa, na hora; os termos
    para pet shops **pela empresa**, que ainda não existe — a versão aceita volta para a
    view guardar até `aceitar_termos_da_empresa`."""
    aceitar(usuario, [Pendencia(vigente(Tipo.POLITICA_PRIVACIDADE))])
    return vigente(Tipo.TERMOS_PET_SHOP).pk


def aceitar_termos_da_empresa(usuario, empresa, documento_id):
    """Os termos para pet shops aceitos no passo 1, gravados quando a empresa nasce. Só a
    versão que a pessoa viu — se outra virou vigente no meio, a tela de novo aceite pede."""
    linha = DocumentoLegal.objects.filter(pk=documento_id, tipo=Tipo.TERMOS_PET_SHOP).first()
    if linha is not None:
        aceitar(usuario, [Pendencia(linha, empresa)])
