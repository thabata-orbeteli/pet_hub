"""O autocadastro do fornecedor (`docs/arch/telas.md` §17.11.19 A — T-070).

As etapas: conta → empresa → onde atende → equipe e vans → catálogo → horários
(vagas, no Pet Móvel) → chave Pix → revisar e enviar. **Dá para salvar como
rascunho e continuar depois** (A3): cada etapa grava na hora, no `Fornecedor` em
`RASCUNHO`, e a tela de "Continuar cadastro" leva ao primeiro passo que falta.

**Obrigatórios para enviar** (A4): empresa, onde atende, equipe e vans, chave Pix.
Catálogo e horários podem ficar para depois da aprovação — sem catálogo o
fornecedor aprovado não aparece na busca (A6).

**Em análise o cadastro é só leitura** (A5): toda escrita daqui trava a linha do
`Fornecedor` (FOR UPDATE) e confere o status GRAVADO — um "Salvar" de outra aba não
passa depois do "Enviar". Só `RASCUNHO` e `RECUSADO` editam; depois de aprovado, o
que muda é "Dados do pet shop" (T-076), com as mudanças pendentes da T-071.

Camada de serviço: a tela (`fornecedores.views_cadastro`) só lê o formulário e
mostra o resultado.
"""

import dataclasses
import enum

from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from django.db import IntegrityError, transaction
from django.db.models import ProtectedError

from agendamentos.models import PadraoParadaMovel, ParadaMovel, RegraDisponibilidade
from agendamentos.services.funcoes_do_profissional import conferir_mudanca_de_funcao
from catalogo.models import ItemCatalogo
from catalogo.services import celulas_vendaveis
from contas.models import Membro

from . import services
from .chave_pix import ChaveRecusada, normalizar_chave
from .models import AcaoAdministrativa, AtendimentoRegiao, Empresa, Fornecedor, Profissional, Van
from .validadores import so_digitos

Status = Fornecedor.Status
Tipo = Fornecedor.Tipo

STATUS_EDITAVEIS = frozenset({Status.RASCUNHO, Status.RECUSADO})


class Etapa(enum.StrEnum):
    CONTA = "conta"
    EMPRESA = "empresa"
    ONDE_ATENDE = "onde-atende"
    EQUIPE = "equipe"
    CATALOGO = "catalogo"
    HORARIOS = "horarios"
    CHAVE_PIX = "chave-pix"
    REVISAR = "revisar"


ORDEM = tuple(Etapa)
# A4 — o que trava o "Enviar para análise". A conta existe por construção (só
# quem entrou chega a ter cadastro), e "revisar" é o próprio envio.
OBRIGATORIAS = (Etapa.EMPRESA, Etapa.ONDE_ATENDE, Etapa.EQUIPE, Etapa.CHAVE_PIX)
OPCIONAIS = (Etapa.CATALOGO, Etapa.HORARIOS)


def titulo(etapa, tipo=None):
    """O nome da etapa na tela. No Pet Móvel, "Horários" é "Vagas" (mock 12)."""
    if etapa == Etapa.HORARIOS and tipo == Tipo.MOVEL:
        return "Vagas"
    return {
        Etapa.CONTA: "Conta",
        Etapa.EMPRESA: "Empresa",
        Etapa.ONDE_ATENDE: "Onde atende",
        Etapa.EQUIPE: "Equipe e vans",
        Etapa.CATALOGO: "Catálogo",
        Etapa.HORARIOS: "Horários",
        Etapa.CHAVE_PIX: "Chave Pix",
        Etapa.REVISAR: "Revisar e enviar",
    }[etapa]


class CadastroSoLeitura(Exception):
    """O cadastro não está em `RASCUNHO` nem em `RECUSADO` — em análise é só
    leitura (A5), e depois de aprovado o caminho é "Dados do pet shop"."""


class CadastroIncompleto(Exception):
    """Falta etapa obrigatória para enviar (A4). `faltas`: os títulos."""

    def __init__(self, faltas):
        super().__init__(", ".join(faltas))
        self.faltas = faltas


class DadoRecusado(Exception):
    """Um campo da etapa não passou. `erros`: `{campo: mensagem}`."""

    def __init__(self, erros):
        super().__init__("; ".join(erros.values()))
        self.erros = erros


# ─── Quem é o dono do cadastro ───


def membro_dono(usuario):
    """O `Membro` DONO do usuário, ou `None`. Uma empresa por pessoa no
    autocadastro: o segundo CNPJ da mesma pessoa (§3.1, duas linhas de `Membro`)
    não tem porta no MVP."""
    if not usuario.is_authenticated:
        return None
    return (
        Membro.objects.select_related("empresa")
        .filter(user=usuario, papel=Membro.Papel.DONO)
        .order_by("id")
        .first()
    )


def cadastro_do_usuario(usuario):
    """O `Fornecedor` do cadastro do dono — a primeira unidade da empresa dele —,
    ou `None` quando ele ainda não começou. Nunca de um id da requisição (§16.1)."""
    membro = membro_dono(usuario)
    if membro is None:
        return None
    # `.para(membro)` (§16.1): o DONO preso a uma unidade só alcança ela.
    return Fornecedor.objects.para(membro).select_related("empresa").order_by("id").first()


# Já aprovada uma vez: a empresa tem chave, CNPJ e razão social VALENDO para o
# tutor (o checkout lê `fornecedor.empresa`), e mudar qualquer um deles é mudança
# pendente (§17.11.19 C16, T-071) — nunca escrita direta pelo cadastro.
STATUS_JA_APROVADOS = frozenset({Status.APROVADO, Status.PAUSADO})


def _empresa_ja_aprovada(fornecedor):
    """Alguma unidade da MESMA empresa já foi aprovada. A empresa é dividida
    entre as unidades: uma unidade em rascunho não pode reescrever a chave que a
    outra, aprovada, usa para receber (§17.11.19 itens 15, 15a e 16)."""
    return Fornecedor.objects.filter(empresa_id=fornecedor.empresa_id, status__in=STATUS_JA_APROVADOS).exists()


def editavel(fornecedor):
    return fornecedor.status in STATUS_EDITAVEIS and not _empresa_ja_aprovada(fornecedor)


@transaction.atomic
def _travar_editavel(fornecedor):
    """A linha travada e conferida. Chame dentro de um `atomic` de quem escreve.
    Trava também a `Empresa` (a mesma ordem em toda escrita daqui: fornecedor,
    depois empresa) e confere que nenhuma unidade dela já foi aprovada."""
    atual = Fornecedor.objects.select_for_update().select_related("empresa").get(pk=fornecedor.pk)
    if atual.status not in STATUS_EDITAVEIS:
        raise CadastroSoLeitura(atual.get_status_display())
    Empresa.objects.select_for_update().filter(pk=atual.empresa_id).exists()
    if _empresa_ja_aprovada(atual):
        raise CadastroSoLeitura("A empresa já tem unidade aprovada.")
    return atual


# ─── O que está feito ───


def _tem_endereco(fornecedor):
    return bool(fornecedor.endereco_cep and fornecedor.endereco_logradouro and fornecedor.endereco_numero)


def tem_onde_atende(fornecedor):
    """Pet Shop: o endereço da loja. Pet Móvel: ao menos uma cidade ou bairro na
    área (`AtendimentoRegiao`, §3.8.3)."""
    if fornecedor.tipo == Tipo.FIXO:
        return _tem_endereco(fornecedor)
    return AtendimentoRegiao.objects.filter(
        fornecedor=fornecedor, tipo=AtendimentoRegiao.Tipo.ATENDIMENTO_MOVEL
    ).exists()


def faltas_da_equipe(fornecedor):
    """O que falta em "Equipe e vans" (mock 11): ao menos uma pessoa que atende, e
    no Pet Móvel ao menos uma van — é ela que limita os horários abertos — e ao
    menos uma pessoa que dirige: a van só chega ao tutor com alguém ao volante
    (G134, Thábata 13/12/2026) — e no Pet Shop que oferece taxi dog também
    (14/12/2026). Pode ser a mesma pessoa que atende."""
    faltas = []
    equipe = Profissional.objects.filter(fornecedor=fornecedor, ativo=True)
    if fornecedor.tipo == Tipo.MOVEL and not Van.objects.filter(fornecedor=fornecedor, ativa=True).exists():
        faltas.append("uma van")
    if not equipe.filter(atende=True).exists():
        faltas.append("uma pessoa que atende")
    if fornecedor.tipo == Tipo.MOVEL and not equipe.filter(dirige=True).exists():
        faltas.append("uma pessoa que dirige a van")
    if services.declara_taxi_dog(fornecedor) and not equipe.filter(dirige=True).exists():
        # O Pet Shop que oferece taxi dog também (Thábata, 14/12/2026 — G144 (f)).
        faltas.append("uma pessoa que dirige o taxi dog")
    return faltas


def tem_catalogo(fornecedor):
    """A6 — a mesma regra da busca: ao menos uma célula vendável."""
    return celulas_vendaveis().filter(item_catalogo__fornecedor=fornecedor).exists()


def tem_horarios(fornecedor):
    """Pet Shop: o horário da loja (`RegraDisponibilidade`). Pet Móvel: o roteiro
    ou uma vaga aberta (`PadraoParadaMovel`, `ParadaMovel`)."""
    if fornecedor.tipo == Tipo.FIXO:
        return RegraDisponibilidade.objects.filter(fornecedor=fornecedor).exists()
    return (
        PadraoParadaMovel.objects.filter(fornecedor=fornecedor).exists()
        or ParadaMovel.objects.filter(fornecedor=fornecedor).exists()
    )


def etapas_feitas(fornecedor):
    """`{Etapa: bool}`. Sem fornecedor, só a conta pode estar feita."""
    if fornecedor is None:
        return {etapa: False for etapa in ORDEM}
    return {
        Etapa.CONTA: True,
        Etapa.EMPRESA: True,
        Etapa.ONDE_ATENDE: tem_onde_atende(fornecedor),
        Etapa.EQUIPE: not faltas_da_equipe(fornecedor),
        Etapa.CATALOGO: tem_catalogo(fornecedor),
        Etapa.HORARIOS: tem_horarios(fornecedor),
        Etapa.CHAVE_PIX: bool(fornecedor.empresa.chave_pix),
        Etapa.REVISAR: fornecedor.status not in STATUS_EDITAVEIS,
    }


def faltas_para_enviar(fornecedor, feitas=None):
    """Os títulos das etapas obrigatórias que faltam (A4), na ordem."""
    feitas = feitas if feitas is not None else etapas_feitas(fornecedor)
    return [titulo(etapa, fornecedor.tipo) for etapa in OBRIGATORIAS if not feitas[etapa]]


def proxima_etapa(fornecedor, feitas=None):
    """O primeiro passo que falta (mock 17): obrigatório ou opcional, na ordem;
    tudo feito, "revisar"."""
    feitas = feitas if feitas is not None else etapas_feitas(fornecedor)
    for etapa in ORDEM:
        if etapa != Etapa.REVISAR and not feitas[etapa]:
            return etapa
    return Etapa.REVISAR


def motivo_da_recusa(fornecedor):
    """O motivo que a equipe escreveu na última recusa (A7) — o fornecedor vê."""
    return (
        AcaoAdministrativa.objects.filter(fornecedor=fornecedor, acao=AcaoAdministrativa.Acao.RECUSAR)
        .order_by("-criado_em", "-id")
        .values_list("motivo", flat=True)
        .first()
        or ""
    )


def motivo_da_pausa(fornecedor):
    """O motivo que a equipe escreveu na última pausa (D18, T-072) — o dono vê no
    aviso de pausado (`cadastro-fornecedor.html` 22). Pausa feita sem motivo (pelo
    Admin) é texto vazio: o aviso sai sem a linha do motivo."""
    return (
        AcaoAdministrativa.objects.filter(fornecedor=fornecedor, acao=AcaoAdministrativa.Acao.PAUSAR)
        .order_by("-criado_em", "-id")
        .values_list("motivo", flat=True)
        .first()
        or ""
    )


# ─── Etapa 2: empresa ───

MENSAGEM_TIPO = "Escolha Pet Shop ou Pet Móvel."
MENSAGEM_NOME = "Informe o nome do pet shop."
MENSAGEM_TELEFONE = "Confira o telefone: DDD e o número."
MENSAGEM_TIPO_TRAVADO = (
    "O tipo não muda depois de preencher onde atende, a equipe, o catálogo ou os horários."
)

_TAMANHO_DO_NOME = Fornecedor._meta.get_field("nome").max_length
_TAMANHO_DA_RAZAO = Empresa._meta.get_field("razao_social").max_length


@dataclasses.dataclass(frozen=True)
class DadosDaEmpresa:
    tipo: str
    nome: str
    razao_social: str
    cnpj: str
    telefone: str


def formatar_telefone(texto):
    """`(11) 4433-2211` ou `(11) 98765-4321` — DDD + fixo ou celular. É o número
    do botão "Ligar" do tutor (§3.9.1); `ValueError` fora do formato."""
    digitos = so_digitos(texto)
    if len(digitos) in (12, 13) and digitos.startswith("55"):
        digitos = digitos[2:]
    if len(digitos) not in (10, 11) or digitos[0] == "0" or digitos[1] == "0":
        raise ValueError(texto)
    if len(digitos) == 11 and digitos[2] != "9":
        raise ValueError(texto)
    corpo = digitos[2:]
    meio = len(corpo) - 4
    return f"({digitos[:2]}) {corpo[:meio]}-{corpo[meio:]}"


def _conferir_dados_da_empresa(dados, empresa=None):
    """`(tipo, nome, razão social, cnpj, telefone)` conferidos, ou `DadoRecusado`
    com todos os erros juntos."""
    erros = {}
    if dados.tipo not in Tipo.values:
        erros["tipo"] = MENSAGEM_TIPO
    nome = (dados.nome or "").strip()
    if not nome:
        erros["nome"] = MENSAGEM_NOME
    elif len(nome) > _TAMANHO_DO_NOME:
        erros["nome"] = f"O nome tem até {_TAMANHO_DO_NOME} caracteres."
    razao = (dados.razao_social or "").strip()
    if not razao:
        erros["razao_social"] = services.MENSAGEM_RAZAO_SOCIAL_OBRIGATORIA
    elif len(razao) > _TAMANHO_DA_RAZAO:
        erros["razao_social"] = f"A razão social tem até {_TAMANHO_DA_RAZAO} caracteres."
    cnpj = so_digitos(dados.cnpj)
    if empresa is None or cnpj != empresa.cnpj:
        try:
            cnpj = services.conferir_cnpj(dados.cnpj, empresa=empresa)
        except services.CadastroRecusado as recusa:
            erros["cnpj"] = str(recusa)
    try:
        telefone = formatar_telefone(dados.telefone)
    except ValueError:
        erros["telefone"] = MENSAGEM_TELEFONE
        telefone = ""
    if erros:
        raise DadoRecusado(erros)
    return dados.tipo, nome, razao, cnpj, telefone


def iniciar_cadastro(usuario, dados):
    """A etapa "Empresa" da primeira vez: a `Empresa`, o `Fornecedor` em
    `RASCUNHO` e o `Membro` DONO — **num passo só** (A35): uma falha no meio não
    deixa empresa sem dono nem fornecedor sem as políticas (§4.9). Quem já tem
    cadastro continua o dele (`salvar_empresa`)."""
    tipo, nome, razao, cnpj, telefone = _conferir_dados_da_empresa(dados)
    try:
        with transaction.atomic():
            # A linha do usuário travada: dois "Continuar" ao mesmo tempo não criam
            # duas empresas. Quem já é DONO continua o dele; o login da equipe
            # (`OPERADOR`) não abre empresa.
            get_user_model().objects.select_for_update().filter(pk=usuario.pk).exists()
            if Membro.objects.filter(user=usuario).exists():
                raise CadastroSoLeitura("Esta conta já tem um pet shop.")
            empresa = Empresa.objects.create(razao_social=razao, cnpj=cnpj)
            fornecedor = Fornecedor.objects.create(
                empresa=empresa,
                nome=nome,
                tipo=tipo,
                telefone_contato=telefone,
                status=Status.RASCUNHO,
                # O endereço da loja vem na etapa "Onde atende"; o Pet Móvel não tem.
                endereco_cep="",
                endereco_logradouro="",
                endereco_numero="",
            )
            Membro.objects.create(user=usuario, empresa=empresa, papel=Membro.Papel.DONO)
    except IntegrityError as erro:
        # A corrida que a leitura de `conferir_cnpj` não fecha: o UNIQUE fecha.
        raise DadoRecusado({"cnpj": services._mensagem_cnpj_ja_cadastrado()}) from erro
    return fornecedor


def tipo_pode_mudar(fornecedor):
    """O tipo muda os passos 3, 4 e 6 (mock 5): enquanto nada deles nem do
    catálogo foi preenchido, ainda dá para trocar. Depois, trocar apagaria em
    silêncio o que o dono montou — e van, área e horários de um tipo não servem
    no outro (§3.9.2)."""
    return not (
        _tem_endereco(fornecedor)
        or AtendimentoRegiao.objects.filter(fornecedor=fornecedor).exists()
        or Van.objects.filter(fornecedor=fornecedor).exists()
        or Profissional.objects.filter(fornecedor=fornecedor).exists()
        or ItemCatalogo.objects.filter(fornecedor=fornecedor).exists()
        or RegraDisponibilidade.objects.filter(fornecedor=fornecedor).exists()
        or PadraoParadaMovel.objects.filter(fornecedor=fornecedor).exists()
        or ParadaMovel.objects.filter(fornecedor=fornecedor).exists()
    )


MENSAGEM_DA_EMPRESA_INTEIRA = "Este dado é da empresa inteira. Só o dono de todas as unidades pode mudar."


def _so_de_uma_unidade(membro):
    """O dono preso a uma unidade (`Membro.fornecedor`, §16.1): CNPJ, razão social e chave
    Pix valem para todas as unidades, e não são dele para mudar (G159 (a)). `membro` é
    obrigatório em quem chama, para uma tela nova não o esquecer; `None` é chamada sem login."""
    return membro is not None and membro.fornecedor_id is not None


def salvar_empresa(fornecedor, dados, *, membro):
    """A etapa "Empresa" de quem já começou. No rascunho o CNPJ troca direto —
    a mudança pendente (C16) é de quem já foi aprovado (T-071). `membro`: quem está
    salvando; o dono de uma unidade só muda o nome, o tipo e o telefone dela."""
    with transaction.atomic():
        atual = _travar_editavel(fornecedor)
        empresa = Empresa.objects.select_for_update().get(pk=atual.empresa_id)
        tipo, nome, razao, cnpj, telefone = _conferir_dados_da_empresa(dados, empresa=empresa)
        if _so_de_uma_unidade(membro):
            mudou = {"razao_social": razao != empresa.razao_social, "cnpj": cnpj != empresa.cnpj}
            if any(mudou.values()):
                raise DadoRecusado({campo: MENSAGEM_DA_EMPRESA_INTEIRA for campo, sim in mudou.items() if sim})
        if tipo != atual.tipo and not tipo_pode_mudar(atual):
            raise DadoRecusado({"tipo": MENSAGEM_TIPO_TRAVADO})
        empresa.razao_social = razao
        empresa.cnpj = cnpj
        atual.nome = nome
        atual.tipo = tipo
        atual.telefone_contato = telefone
        try:
            with transaction.atomic():
                empresa.save(update_fields=["razao_social", "cnpj", "atualizado_em"])
                atual.save(update_fields=["nome", "tipo", "telefone_contato", "atualizado_em"])
        except IntegrityError as erro:
            raise DadoRecusado({"cnpj": services._mensagem_cnpj_ja_cadastrado()}) from erro
    return atual


# ─── Etapa 3: onde atende ───

MENSAGEM_NUMERO = "Informe o número. Sem número? Use S/N."
MENSAGEM_RUA = "Informe a rua."
_TAMANHO_DA_RUA = Fornecedor._meta.get_field("endereco_logradouro").max_length
_TAMANHO_DO_NUMERO = Fornecedor._meta.get_field("endereco_numero").max_length
_TAMANHO_DO_COMPLEMENTO = Fornecedor._meta.get_field("endereco_complemento").max_length
_TAMANHO_DO_BAIRRO = Fornecedor._meta.get_field("endereco_bairro_texto").max_length


@dataclasses.dataclass(frozen=True)
class EnderecoDaLoja:
    cep: str
    logradouro: str
    numero: str
    complemento: str
    bairro_texto: str


def conferir_endereco_da_loja(endereco):
    """Os campos digitados, limpos, num `EnderecoDaLoja` — ou `DadoRecusado` com o
    erro de cada campo. Regra única do cadastro (T-070) e do endereço novo pendente
    (T-071, `mudancas.pedir_troca_de_endereco`). O CEP sai sem conferência: quem o
    normaliza e deriva a região é `services.derivar_regiao_do_endereco`."""
    erros = {}
    logradouro = (endereco.logradouro or "").strip()[:_TAMANHO_DA_RUA]
    numero = (endereco.numero or "").strip()
    if not logradouro:
        erros["logradouro"] = MENSAGEM_RUA
    if not numero:
        erros["numero"] = MENSAGEM_NUMERO
    elif len(numero) > _TAMANHO_DO_NUMERO:
        erros["numero"] = f"O número tem até {_TAMANHO_DO_NUMERO} caracteres."
    complemento = (endereco.complemento or "").strip()
    if len(complemento) > _TAMANHO_DO_COMPLEMENTO:
        erros["complemento"] = f"O complemento tem até {_TAMANHO_DO_COMPLEMENTO} caracteres."
    if erros:
        raise DadoRecusado(erros)
    return EnderecoDaLoja(
        cep=endereco.cep,
        logradouro=logradouro,
        numero=numero.upper() if numero.lower() == "s/n" else numero,
        complemento=complemento,
        bairro_texto=(endereco.bairro_texto or "").strip()[:_TAMANHO_DO_BAIRRO],
    )


def salvar_endereco_da_loja(fornecedor, endereco):
    """Pet Shop: o endereço da loja. A região sai do CEP pelo mesmo mecanismo do
    Admin (`services.derivar_regiao_do_endereco`, §3.8.1) — e a consulta ao ViaCEP
    acontece ANTES da transação (G80). A coordenada é da dona, na aprovação (A9)."""
    if fornecedor.tipo != Tipo.FIXO:
        raise services.TipoFornecedorInvalido("O endereço da loja é do Pet Shop.")
    limpo = conferir_endereco_da_loja(endereco)
    candidato = Fornecedor(pk=fornecedor.pk, endereco_cep=endereco.cep, endereco_regiao=fornecedor.endereco_regiao)
    regiao = services.derivar_regiao_do_endereco(candidato)
    with transaction.atomic():
        atual = _travar_editavel(fornecedor)
        atual.endereco_cep = candidato.endereco_cep
        atual.endereco_logradouro = limpo.logradouro
        atual.endereco_numero = limpo.numero
        atual.endereco_complemento = limpo.complemento
        atual.endereco_bairro_texto = limpo.bairro_texto
        atual.endereco_regiao = regiao
        atual.save(
            update_fields=[
                "endereco_cep",
                "endereco_logradouro",
                "endereco_numero",
                "endereco_complemento",
                "endereco_bairro_texto",
                "endereco_regiao",
                "atualizado_em",
            ]
        )
    return atual


def salvar_area_do_movel(fornecedor, escolhas):
    """Pet Móvel: por cidade, a cidade inteira ou só alguns bairros — a mesma regra
    de "O que atendo" (`services.salvar_onde_atende`, §3.8.3). `AreaIncompleta`
    diz o que falta por cidade (mock 8c)."""
    with transaction.atomic():
        atual = _travar_editavel(fornecedor)
        services.salvar_onde_atende(atual, escolhas)
    return atual


# ─── Etapa 4: equipe e vans ───

MENSAGEM_NOME_DA_PESSOA = "Informe o nome."
MENSAGEM_FUNCAO = "Marque o que a pessoa faz: atende, dirige ou as duas coisas."
MENSAGEM_APELIDO = "Informe o apelido da van."
MENSAGEM_EM_USO = "Esta {coisa} já está nos horários. Tire-a de lá antes de remover."
_TAMANHO_DO_NOME_DA_PESSOA = Profissional._meta.get_field("nome").max_length
_TAMANHO_DO_APELIDO = Van._meta.get_field("apelido").max_length


def _conferir_pessoa(nome, atende, dirige):
    erros = {}
    nome = (nome or "").strip()
    if not nome:
        erros["nome"] = MENSAGEM_NOME_DA_PESSOA
    elif len(nome) > _TAMANHO_DO_NOME_DA_PESSOA:
        erros["nome"] = f"O nome tem até {_TAMANHO_DO_NOME_DA_PESSOA} caracteres."
    if not (atende or dirige):
        # O CHECK `profissional_tem_funcao` diria o mesmo; aqui vem no campo (§3.2, G134).
        erros["funcao"] = MENSAGEM_FUNCAO
    if erros:
        raise DadoRecusado(erros)
    return nome


def adicionar_pessoa(fornecedor, nome, *, atende, dirige):
    """A mesma pessoa pode atender e dirigir (G134) — no Pet Shop, o taxi dog;
    no Pet Móvel, a van."""
    atende, dirige = bool(atende), bool(dirige)
    with transaction.atomic():
        atual = _travar_editavel(fornecedor)
        nome = _conferir_pessoa(nome, atende, dirige)
        return Profissional.objects.create(fornecedor=atual, nome=nome, atende=atende, dirige=dirige)


def editar_pessoa(fornecedor, pessoa, nome, *, atende, dirige):
    atende, dirige = bool(atende), bool(dirige)
    with transaction.atomic():
        _travar_editavel(fornecedor)
        nome = _conferir_pessoa(nome, atende, dirige)
        pessoa.nome = nome
        pessoa.atende = atende
        pessoa.dirige = dirige
        # O cadastro em rascunho ainda não tem agenda, mas a regra é a mesma do
        # Admin: tirar a função de quem tem banho ou viagem por terminar é recusado.
        try:
            conferir_mudanca_de_funcao(pessoa)
        except ValidationError as erro:
            raise DadoRecusado({"funcao": " ".join(erro.messages)}) from erro
        pessoa.save(update_fields=["nome", "atende", "dirige", "atualizado_em"])
        return pessoa


def _conferir_apelido(apelido):
    apelido = (apelido or "").strip()
    if not apelido:
        raise DadoRecusado({"apelido": MENSAGEM_APELIDO})
    if len(apelido) > _TAMANHO_DO_APELIDO:
        raise DadoRecusado({"apelido": f"O apelido tem até {_TAMANHO_DO_APELIDO} caracteres."})
    return apelido


def adicionar_van(fornecedor, apelido):
    """Só o apelido (mock 10): a placa fica em branco até o dono a informar em
    "Dados do pet shop" (T-076). `services.criar_van` confere o tipo (§3.9.2)."""
    with transaction.atomic():
        atual = _travar_editavel(fornecedor)
        return services.criar_van(atual, _conferir_apelido(apelido), placa="")


def editar_van(fornecedor, van, apelido):
    with transaction.atomic():
        _travar_editavel(fornecedor)
        van.apelido = _conferir_apelido(apelido)
        van.save(update_fields=["apelido", "atualizado_em"])
        return van


def _remover(fornecedor, objeto, coisa):
    """No rascunho não existe reserva; o que ainda segura a linha é o horário que
    já a escolheu (PROTECT) — aí a recusa diz onde tirar."""
    with transaction.atomic():
        _travar_editavel(fornecedor)
        try:
            with transaction.atomic():
                objeto.delete()
        except ProtectedError as erro:
            raise DadoRecusado({"remover": MENSAGEM_EM_USO.format(coisa=coisa)}) from erro


def remover_pessoa(fornecedor, pessoa):
    _remover(fornecedor, pessoa, "pessoa")


def remover_van(fornecedor, van):
    _remover(fornecedor, van, "van")


# ─── Etapa 7: chave Pix ───

MENSAGEM_CONFIRMAR_CHAVE = "Confirme que a chave é da conta da empresa."


def salvar_chave_pix(fornecedor, tipo, chave, confirmou, *, membro):
    """A chave da conta da empresa, com a confirmação obrigatória (mock 13).

    No cadastro novo a chave grava direto em `Empresa.chave_pix`: ela passa pela
    análise junto com o cadastro inteiro (A13, 15a) — nada é pago a uma empresa
    antes de a dona aprovar, porque só `APROVADO` recebe reserva (A6) e
    `_travar_editavel` recusa a empresa que já tem QUALQUER unidade aprovada. A
    troca depois de aprovado é mudança pendente (T-071). `membro`: quem está salvando;
    o dono de uma unidade só não muda a chave."""
    erros = {}
    try:
        normalizada = normalizar_chave(tipo, chave)
    except ChaveRecusada as recusa:
        erros["chave"] = str(recusa)
    if not confirmou:
        erros["confirmo"] = MENSAGEM_CONFIRMAR_CHAVE
    if erros:
        raise DadoRecusado(erros)
    with transaction.atomic():
        atual = _travar_editavel(fornecedor)
        empresa = Empresa.objects.select_for_update().get(pk=atual.empresa_id)
        if _so_de_uma_unidade(membro) and normalizada != empresa.chave_pix:
            raise DadoRecusado({"chave": MENSAGEM_DA_EMPRESA_INTEIRA})
        empresa.chave_pix = normalizada
        empresa.save(update_fields=["chave_pix", "atualizado_em"])
    fornecedor.empresa = empresa
    return empresa


# ─── Etapa 8: enviar · e voltar ───


def enviar(fornecedor):
    """"Enviar para análise" (A3–A5): de `RASCUNHO` ou de `RECUSADO` (corrigido),
    só com as obrigatórias feitas. A trava é a mesma de `mudar_status`."""
    with transaction.atomic():
        atual = _travar_editavel(fornecedor)
        faltas = faltas_para_enviar(atual)
        if faltas:
            raise CadastroIncompleto(faltas)
        services.enviar_para_analise(atual)
    fornecedor.status = Status.EM_ANALISE
    return fornecedor


def cancelar_envio(fornecedor):
    """"Cancelar envio e editar" (A5): volta a `RASCUNHO` e sai da fila da equipe."""
    return services.cancelar_envio(fornecedor)

