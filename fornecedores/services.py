import dataclasses
from decimal import ROUND_HALF_UP, Decimal, InvalidOperation

from django.core.exceptions import ValidationError
from django.db import IntegrityError, transaction
from django.db.models import Prefetch
from django.db.models import Q

from nucleo.marca import marca
from nucleo.tempo import MINUTOS_MAXIMO, mensagem_minutos_demais
from pets.models import CondicaoPet
from regioes.bairros import resolver_regiao_do_endereco
from regioes.models import Regiao
from regioes.services import normalizar_cep, regiao_esta_em

from .models import (
    LATITUDE_MAXIMA,
    LONGITUDE_MAXIMA,
    MENSAGEM_LATITUDE_FORA_DA_FAIXA,
    MENSAGEM_LONGITUDE_FORA_DA_FAIXA,
    AcaoAdministrativa,
    AtendimentoRegiao,
    Empresa,
    Fornecedor,
    PoliticaCondicao,
    Profissional,
    Van,
    Veiculo,
)
from .validadores import MENSAGEM_CNPJ_INVALIDO, cnpj_valido, so_digitos


class TipoFornecedorInvalido(Exception):
    """§3.9.2 — Van/Veiculo e a cobertura declarada precisam bater com o tipo
    do fornecedor. Regra entre tabelas: não cabe em `CheckConstraint` (§4.19),
    então é bloqueio de serviço."""


def derivar_regiao_do_endereco(fornecedor):
    """Normaliza `endereco_cep` e deriva `endereco_regiao` dele, com o mesmo
    mecanismo do endereço do cliente (§3.8.1: cidade pela faixa, bairro pelo
    ViaCEP). Devolve a região encontrada, ou `None` se o CEP não cair em
    nenhuma região curada.

    **Só resolve de novo quando o CEP mudou** (ou a região está vazia). O Admin
    chama esta função em todo save: sem isso, editar o nome da loja com o ViaCEP
    fora do ar rebaixaria em silêncio o bairro já gravado para a cidade, e cada
    save somaria +1 na fila de curadoria (`BairroNaoReconhecido`). Bairro curado
    depois do cadastro só é pego quando o CEP muda — a região é classificada no
    cadastro (§4.7)."""
    cep = normalizar_cep(fornecedor.endereco_cep)
    fornecedor.endereco_cep = cep
    if fornecedor.pk is not None and fornecedor.endereco_regiao_id is not None:
        cep_gravado = Fornecedor.objects.filter(pk=fornecedor.pk).values_list("endereco_cep", flat=True).first()
        if cep_gravado == cep:
            return fornecedor.endereco_regiao
    fornecedor.endereco_regiao = resolver_regiao_do_endereco(cep)
    return fornecedor.endereco_regiao


# ─── Coordenada da loja (§3.8.5, `docs/arch/telas.md` §17.11.19 A9 — T-038) ───

MENSAGEM_COORDENADA_SO_PET_SHOP = "Pet Móvel não tem coordenada: só o Pet Shop tem endereço fixo."
MENSAGEM_COORDENADA_NAO_E_NUMERO = "Digite a {campo} como número, por exemplo {exemplo}."
EXEMPLOS_DE_COORDENADA = {"latitude": "-23,6639", "longitude": "-46,5383"}
# A precisão da coluna (6 casas, ~10 cm). Mais casas que isso — o que um mapa às
# vezes entrega — é arredondado, não recusado: a diferença não muda o km da busca.
CASAS_DA_COORDENADA = Decimal("0.000001")


class CoordenadaRecusada(Exception):
    """A coordenada não passou — `str(erro)` é a mensagem da tela e `campo`
    ("latitude", "longitude" ou `None`) diz onde mostrá-la (T-072)."""

    def __init__(self, mensagem, campo=None):
        super().__init__(mensagem)
        self.campo = campo


def _ler_coordenada(valor, campo, maxima, mensagem_fora_da_faixa):
    """`Decimal` com 6 casas, ou `CoordenadaRecusada`. Aceita o que a dona digita
    — texto com vírgula ou ponto decimal (`"-23,6639"`) — e `Decimal`/`int`.
    `float` não: a tela entrega texto, e o binário arredondaria a 6ª casa."""
    if isinstance(valor, (float, bool)):
        raise TypeError(f"{campo}: passe texto ou Decimal, não {type(valor).__name__}.")
    texto = "" if valor is None else str(valor).strip().replace(",", ".")
    try:
        numero = Decimal(texto)
    except InvalidOperation:
        numero = None
    if numero is None or not numero.is_finite():
        raise CoordenadaRecusada(
            MENSAGEM_COORDENADA_NAO_E_NUMERO.format(campo=campo, exemplo=EXEMPLOS_DE_COORDENADA[campo]), campo
        )
    # A faixa antes do arredondamento: um número enorme estouraria o `quantize`,
    # e o arredondamento de quem está dentro nunca sai dela.
    if not -maxima <= numero <= maxima:
        raise CoordenadaRecusada(mensagem_fora_da_faixa, campo)
    return numero.quantize(CASAS_DA_COORDENADA, rounding=ROUND_HALF_UP)


def ler_coordenadas(latitude, longitude):
    """`(latitude, longitude)` em `Decimal` de 6 casas, ou `CoordenadaRecusada`
    com o campo — a leitura única da coordenada que a dona digita, na aprovação do
    cadastro (A9) e na do endereço novo da loja (T-071)."""
    return (
        _ler_coordenada(latitude, "latitude", LATITUDE_MAXIMA, MENSAGEM_LATITUDE_FORA_DA_FAIXA),
        _ler_coordenada(longitude, "longitude", LONGITUDE_MAXIMA, MENSAGEM_LONGITUDE_FORA_DA_FAIXA),
    )


@transaction.atomic
def definir_coordenada(fornecedor, latitude, longitude):
    """Grava a coordenada da loja, digitada pela dona na aprovação (A9). A
    regra mora aqui para a tela da aprovação (T-072) e o seed não terem duas
    versões dela; o Admin, porta de emergência, segue os mesmos CHECKs e
    validadores pelo `full_clean()`.

    - **Só Pet Shop:** Pet Móvel não tem coordenada — o `tipo` é lido da linha
      gravada, travada (`FOR UPDATE`), e não da instância em memória;
    - **as duas, dentro da faixa** (latitude ±90, longitude ±180);
    - **sem rede:** sem geocodificador (step 2, `architecture.md` §6, 19/11).

    Grava só as duas colunas (`update_fields`): não regrava o `status` lido antes
    de um "Pausar" simultâneo (G111 c).

    **Serviço da equipe da plataforma, sem escopo de empresa:** quem chama (a
    view da T-072) confere que é a equipe — um dono que chegasse aqui com o `pk`
    de outra loja mudaria a distância dela na busca (§16.1)."""
    latitude, longitude = ler_coordenadas(latitude, longitude)
    atual = Fornecedor.objects.select_for_update().get(pk=fornecedor.pk)
    if atual.tipo != Fornecedor.Tipo.FIXO:
        raise CoordenadaRecusada(MENSAGEM_COORDENADA_SO_PET_SHOP)
    atual.endereco_latitude = latitude
    atual.endereco_longitude = longitude
    atual.save(update_fields=["endereco_latitude", "endereco_longitude", "atualizado_em"])
    fornecedor.endereco_latitude = latitude
    fornecedor.endereco_longitude = longitude
    return fornecedor


class AreaDeTaxiDogInvalida(Exception):
    """§3.8.3 — o fixo declara os BAIRROS onde faz taxi dog, nunca a cidade."""


def validar_van(fornecedor):
    """O form do Admin chama antes de gravar o pai (G46): Fornecedor ainda não
    gravado não tem Veiculo, e o related manager dele levantaria `ValueError`."""
    if fornecedor.tipo != Fornecedor.Tipo.MOVEL:
        raise TipoFornecedorInvalido("Van só existe em fornecedor móvel (§3.9.2).")
    if fornecedor.pk is not None and fornecedor.veiculos.exists():
        raise TipoFornecedorInvalido(
            "Fornecedor já tem Veiculo cadastrado — van e veículo nunca coexistem (§3.9.2)."
        )


def validar_veiculo(fornecedor):
    """Mesmo cuidado de `validar_van` com o Fornecedor ainda não gravado."""
    if fornecedor.tipo != Fornecedor.Tipo.FIXO:
        raise TipoFornecedorInvalido("Veiculo de taxi dog só existe em fornecedor fixo (§3.9.2).")
    if fornecedor.pk is not None and fornecedor.vans.exists():
        raise TipoFornecedorInvalido(
            "Fornecedor já tem Van cadastrada — van e veículo nunca coexistem (§3.9.2)."
        )


def validar_area_de_taxi_dog(regiao, tipo):
    if tipo == AtendimentoRegiao.Tipo.TAXI_DOG and regiao.tipo != Regiao.Tipo.BAIRRO:
        raise AreaDeTaxiDogInvalida("Taxi dog se declara por bairro, não pela cidade inteira (§3.8.3).")


def validar_atendimento_regiao(fornecedor, regiao, tipo):
    if tipo == AtendimentoRegiao.Tipo.TAXI_DOG and fornecedor.tipo != Fornecedor.Tipo.FIXO:
        raise TipoFornecedorInvalido("Taxi dog só existe em fornecedor fixo (§3.9.2).")
    if tipo == AtendimentoRegiao.Tipo.ATENDIMENTO_MOVEL and fornecedor.tipo != Fornecedor.Tipo.MOVEL:
        raise TipoFornecedorInvalido("Atendimento móvel só existe em fornecedor móvel (§3.9.2).")
    validar_area_de_taxi_dog(regiao, tipo)


def criar_van(fornecedor, apelido, placa):
    validar_van(fornecedor)
    return Van.objects.create(fornecedor=fornecedor, apelido=apelido, placa=placa)


def criar_veiculo(fornecedor, apelido, placa, capacidade_pets):
    validar_veiculo(fornecedor)
    return Veiculo.objects.create(
        fornecedor=fornecedor, apelido=apelido, placa=placa, capacidade_pets=capacidade_pets
    )


def criar_atendimento_regiao(fornecedor, regiao, tipo):
    validar_atendimento_regiao(fornecedor, regiao, tipo)
    return AtendimentoRegiao.objects.create(fornecedor=fornecedor, regiao=regiao, tipo=tipo)


# ─── O taxi dog (T-011) — a regra única de busca, carrinho e reserva ───
#
# **Oferecer é a declaração MAIS a área.** A declaração é o `taxi_dog_modo` do
# `Fornecedor` (§4.9); a área, os bairros ATIVOS da `AtendimentoRegiao` TAXI_DOG
# (`modelagem-dados.md` §3.6.10, §3.8.3). Quem declara e não tem bairro ativo não
# oferece; quem tem área e declara "não oferece" também não (G99). A busca, o
# carrinho e `criar_reserva` passam por aqui — a listagem não pode prometer o que
# o checkout recusa (§4.18).

MODOS_QUE_OFERECEM = (Fornecedor.TaxiDogModo.COM_TAXA, Fornecedor.TaxiDogModo.INCLUSO)
MENSAGEM_TAXI_DOG_SEM_MOTORISTA = "Falta quem dirige o taxi dog: cadastre a pessoa na equipe."


def declara_taxi_dog(fornecedor):
    """Só a declaração. O CHECK `fornecedor_taxi_dog_so_no_fixo_com_deslocamento`
    já garante Pet Shop; o `tipo` aqui é para a instância ainda não gravada."""
    return fornecedor.tipo == Fornecedor.Tipo.FIXO and fornecedor.taxi_dog_modo in MODOS_QUE_OFERECEM


def valor_do_taxi_dog(fornecedor):
    """O valor que a reserva congela, por reserva e não por pet (§3.5.4): o preço
    declarado com taxa, 0 no incluso (§3.6.2). Lido da instância recebida, como a
    composição lê o `Pet` (§3.4.9). Quem não declara não tem valor: chamar é bug."""
    if fornecedor.taxi_dog_modo == Fornecedor.TaxiDogModo.COM_TAXA:
        return fornecedor.taxi_dog_preco_centavos
    if fornecedor.taxi_dog_modo == Fornecedor.TaxiDogModo.INCLUSO:
        return 0
    raise ValueError(f"Fornecedor {fornecedor.pk} não oferece taxi dog — não há valor a congelar.")


def areas_de_taxi_dog(fornecedores):
    """`{id do fornecedor: frozenset(ids dos bairros ATIVOS da área)}`, numa
    consulta só. Só quem DECLARA entra, e só quem tem bairro ativo aparece: estar
    no dicionário é oferecer. Linha antiga na cidade não conta (§3.8.3)."""
    ids = [f.pk for f in fornecedores if declara_taxi_dog(f)]
    if not ids:
        return {}
    areas = {}
    linhas = AtendimentoRegiao.objects.filter(
        fornecedor__in=ids,
        tipo=AtendimentoRegiao.Tipo.TAXI_DOG,
        regiao__tipo=Regiao.Tipo.BAIRRO,
        regiao__ativa=True,
    ).values_list("fornecedor_id", "regiao_id")
    for fornecedor_id, regiao_id in linhas:
        areas.setdefault(fornecedor_id, set()).add(regiao_id)
    return {fornecedor_id: frozenset(bairros) for fornecedor_id, bairros in areas.items()}


def area_de_taxi_dog(fornecedor):
    """A área de um fornecedor só; vazia é não oferecer."""
    return areas_de_taxi_dog([fornecedor]).get(fornecedor.pk, frozenset())


def taxi_dog_cobre(area, regiao):
    """Se o endereço na `regiao` está na `area` — a regra única da G47
    (`regiao_esta_em`). Região nula (CEP fora das curadas) e a cidade (*"Meu bairro
    não está na lista"*) nunca: a área só tem bairro. Bairro inativo não está na
    área, então também não."""
    return regiao is not None and any(regiao_esta_em(regiao, bairro_id) for bairro_id in area)


# ─── A área do Pet Móvel (T-082) — a regra única de busca, horário e reserva ───
#
# Por cidade, *"a cidade inteira"* (linha `ATENDIMENTO_MOVEL` na `CIDADE`) ou *"só
# alguns bairros"* (uma linha por `BAIRRO`); o mesmo fornecedor pode misturar
# (`modelagem-dados.md` §3.8.3). Cobertura = `regiao_esta_em(região do endereço,
# área)`, a regra da T-010. Só região ATIVA conta — o bairro inativo sai da área. A
# vaga (`ParadaMovel`) continua por cidade: área não é agenda (§3.5.5.8).


def areas_do_movel(fornecedores):
    """`{id do fornecedor: frozenset(ids das regiões ATIVAS da área)}`, numa consulta
    só. A área mistura cidades (a cidade inteira) e bairros (só alguns). Quem não
    é móvel não entra; móvel sem região ativa declarada fica de fora do dicionário."""
    ids = [f.pk for f in fornecedores if f.tipo == Fornecedor.Tipo.MOVEL]
    if not ids:
        return {}
    areas = {}
    linhas = AtendimentoRegiao.objects.filter(
        fornecedor__in=ids,
        tipo=AtendimentoRegiao.Tipo.ATENDIMENTO_MOVEL,
        regiao__ativa=True,
    ).values_list("fornecedor_id", "regiao_id")
    for fornecedor_id, regiao_id in linhas:
        areas.setdefault(fornecedor_id, set()).add(regiao_id)
    return {fornecedor_id: frozenset(regioes) for fornecedor_id, regioes in areas.items()}


def area_do_movel(fornecedor):
    """A área de um móvel só; vazia é não atender lugar nenhum."""
    return areas_do_movel([fornecedor]).get(fornecedor.pk, frozenset())


def movel_cobre(area, regiao):
    """Se o endereço na `regiao` está na `area` do móvel — `regiao_esta_em` (G47).
    Cidade na área cobre a cidade e todo bairro dela; bairro na área cobre só ele.
    Por isso o endereço só com a cidade (*"Meu bairro não está na lista"*) só é
    atendido por quem declarou a cidade inteira. Região nula (CEP fora das
    curadas) nunca."""
    return regiao is not None and any(regiao_esta_em(regiao, alvo_id) for alvo_id in area)


def area_toca_a_cidade(area, cidade):
    """Se a `area` (do Pet Móvel ou do taxi dog: ids de regiões) atende ALGO na
    `cidade` — ela inteira ou um bairro dela (T-062). É o corte por cidade do
    endereço do tutor: CEP de cidade em que o fornecedor não atende nada é recusado
    no carrinho (`docs/mocks/carrinho.html` 15), e o *"Fora da área."* nomeia a
    cidade, o nível em que ele não atende (`docs/arch/telas.md` §17.11.2)."""
    return cidade.pk in area or Regiao.objects.filter(pk__in=area, pai=cidade).exists()


def criar_politicas_condicao_padrao(fornecedor):
    """§3.3.1, §4.9 — chamado por `Fornecedor.save()` na criação. Ausência de
    linha é ambígua; as três nascem com `atende=False`, o dono revisa depois."""
    PoliticaCondicao.objects.bulk_create(
        PoliticaCondicao(fornecedor=fornecedor, condicao=condicao)
        for condicao in CondicaoPet.objects.all()
    )


# ─── Empresa: CNPJ e razão social (§17.11.19 A1, A8 — T-069) ───

MENSAGEM_CNPJ_JA_CADASTRADO = (
    "Este CNPJ já está cadastrado {em}. Se a empresa já tem conta, fale com a equipe."
)
MENSAGEM_CNPJ_IGUAL_AO_ATUAL = "Esse já é o CNPJ da empresa."
MENSAGEM_RAZAO_SOCIAL_OBRIGATORIA = "Informe a razão social."


class CadastroRecusado(Exception):
    """O cadastro ou a troca não passou — `str(erro)` é a mensagem da tela."""


def conferir_cnpj(valor, empresa=None):
    """Os 14 dígitos de `valor`, ou `CadastroRecusado`. Regra única do cadastro
    (`empresa=None`) e da troca de CNPJ (`empresa` = quem troca):

    - dígitos verificadores (sem API — a Receita é step 2, G72);
    - **CNPJ já cadastrado é recusado na hora** (A8), seja o `cnpj` de outra
      empresa, seja um `cnpj_novo` que outra já espera aprovar — duas pendências
      com o mesmo CNPJ colidiriam na aprovação. Na troca, a empresa não colide
      consigo mesma, e o CNPJ igual ao atual não é troca.

    Leitura sem lock: quem fecha a corrida é o UNIQUE de `cnpj` e de
    `cnpj_novo` — os chamadores convertem o `IntegrityError` na mesma mensagem."""
    digitos = so_digitos(valor)
    if not cnpj_valido(digitos):
        raise CadastroRecusado(MENSAGEM_CNPJ_INVALIDO)
    if empresa is not None and digitos == empresa.cnpj:
        raise CadastroRecusado(MENSAGEM_CNPJ_IGUAL_AO_ATUAL)
    outras = Empresa.objects.all() if empresa is None else Empresa.objects.exclude(pk=empresa.pk)
    if outras.filter(Q(cnpj=digitos) | Q(cnpj_novo=digitos)).exists():
        raise CadastroRecusado(_mensagem_cnpj_ja_cadastrado())
    return digitos


def _mensagem_cnpj_ja_cadastrado():
    # `{em}` = "na Auzza" hoje: a marca é configuração (`nucleo.marca`), nunca texto fixo.
    return MENSAGEM_CNPJ_JA_CADASTRADO.format(**marca())


def criar_empresa(razao_social, cnpj):
    """A `Empresa` do autocadastro (A1): razão social e CNPJ obrigatórios. A
    tela é da T-070; a regra mora aqui para o Admin, o seed e a tela não terem
    três versões dela."""
    razao_social = (razao_social or "").strip()
    if not razao_social:
        raise CadastroRecusado(MENSAGEM_RAZAO_SOCIAL_OBRIGATORIA)
    digitos = conferir_cnpj(cnpj)
    try:
        with transaction.atomic():
            return Empresa.objects.create(razao_social=razao_social, cnpj=digitos)
    except IntegrityError as erro:
        # A corrida que a leitura de `conferir_cnpj` não fecha: o UNIQUE fecha.
        raise CadastroRecusado(_mensagem_cnpj_ja_cadastrado()) from erro


def pedir_troca_de_cnpj(empresa, cnpj):
    """O CNPJ novo vira mudança pendente (`Empresa.cnpj_novo`, C16) — até a
    dona aprovar, vale o atual. CNPJ já cadastrado é recusado AQUI, na hora, e
    nunca vira pendência (A8). Aprovar e recusar são da T-071."""
    digitos = conferir_cnpj(cnpj, empresa=empresa)
    empresa.cnpj_novo = digitos
    try:
        with transaction.atomic():
            empresa.save(update_fields=["cnpj_novo", "atualizado_em"])
    except IntegrityError as erro:
        empresa.cnpj_novo = None
        raise CadastroRecusado(_mensagem_cnpj_ja_cadastrado()) from erro
    return empresa


# ─── Status do fornecedor (§17.11.19 A5, D18, D20 — T-069) ───

Status = Fornecedor.Status
Acao = AcaoAdministrativa.Acao

# (de, para) → a ação administrativa que a registra no histórico, ou `None`
# quando quem muda é o próprio dono (enviar, cancelar o envio, reenviar depois
# da recusa) — o histórico é de ações ADMINISTRATIVAS (D20).
TRANSICOES_DE_STATUS = {
    (Status.RASCUNHO, Status.EM_ANALISE): None,
    (Status.EM_ANALISE, Status.RASCUNHO): None,
    (Status.RECUSADO, Status.EM_ANALISE): None,
    (Status.EM_ANALISE, Status.APROVADO): Acao.APROVAR,
    (Status.EM_ANALISE, Status.RECUSADO): Acao.RECUSAR,
    (Status.APROVADO, Status.PAUSADO): Acao.PAUSAR,
    (Status.PAUSADO, Status.APROVADO): Acao.REATIVAR,
}


class TransicaoDeStatusInvalida(Exception):
    """A transição não existe no §17.11.19 A5, ou faltou o ator/motivo dela."""


MENSAGEM_APROVAR_SEM_CHAVE_PIX = (
    "A empresa ainda não tem chave Pix aprovada: sem ela, o tutor não consegue pagar. "
    "Peça a chave ao dono antes de aprovar."
)


@transaction.atomic
def mudar_status(fornecedor, para, ator=None, motivo=""):
    """A única porta de escrita do `Fornecedor.status`. Trava a linha (FOR
    UPDATE) e confere a transição contra o status GRAVADO — dois cliques
    simultâneos ("aprovar" e "recusar") não passam os dois. Ação administrativa
    exige `ator` e grava a `AcaoAdministrativa` na mesma transação; recusar
    exige motivo (o fornecedor vê, A7).

    **Pausar não mexe em reserva nenhuma** (D18): só tira da busca e impede
    reserva nova — quem lê o status são a busca e `criar_reserva`. Cancelar pela
    plataforma é step 2 (`docs/arch/roadmap.md` §8.25)."""
    atual = Fornecedor.objects.select_for_update().get(pk=fornecedor.pk)
    chave = (atual.status, para)
    if chave not in TRANSICOES_DE_STATUS:
        raise TransicaoDeStatusInvalida(f"De {atual.get_status_display()} não se vai a {Status(para).label}.")
    acao = TRANSICOES_DE_STATUS[chave]
    motivo = (motivo or "").strip()
    if acao is not None:
        if ator is None:
            raise TransicaoDeStatusInvalida("Ação administrativa precisa de quem a fez.")
        if acao == Acao.RECUSAR and not motivo:
            raise TransicaoDeStatusInvalida("A recusa exige motivo — o fornecedor vê.")
    # A33 (`docs/status.md` §13): aprovar sem chave Pix punha na busca um pet shop
    # que recusa todo checkout no último passo (§4.18). A regra mora aqui, e não
    # na tela, para valer em toda porta (back-office, Admin, seed). Reativar não
    # passa por ela: a chave aprovada não some (a troca é mudança pendente, C16).
    if acao == Acao.APROVAR and not Empresa.objects.values_list("chave_pix", flat=True).get(pk=atual.empresa_id):
        raise TransicaoDeStatusInvalida(MENSAGEM_APROVAR_SEM_CHAVE_PIX)
    atual.status = para
    atual.save(update_fields=["status", "atualizado_em"])
    if acao is not None:
        AcaoAdministrativa.objects.create(ator=ator, acao=acao, fornecedor=atual, motivo=motivo)
    fornecedor.status = para
    return fornecedor


def enviar_para_analise(fornecedor):
    return mudar_status(fornecedor, Status.EM_ANALISE)


def cancelar_envio(fornecedor):
    """"Cancelar envio e editar" (A5): em análise o cadastro é só leitura."""
    return mudar_status(fornecedor, Status.RASCUNHO)


MENSAGEM_CADASTRO_MUDOU = "O cadastro mudou enquanto você conferia. Abra de novo e confira a chave Pix."


def aprovar(fornecedor, ator, url_base=None, *, latitude=None, longitude=None, conferido=None):
    """Aprova e, com `url_base` (o endereço do site, que só a requisição sabe),
    manda o e-mail *"Cadastro aprovado"* aos donos depois do commit (A7,
    `notificacoes.md` §10.1 — T-070). Sem `url_base` (seed, shell), nada sai.

    Com `latitude` e `longitude` (o back-office do Pet Shop, A9 — T-072), grava a
    coordenada da loja na MESMA transação: aprovação recusada não deixa
    coordenada gravada, e coordenada recusada (`CoordenadaRecusada`) não aprova.

    `conferido` (o back-office): `(chave_pix, razao_social)` que a tela mostrou à
    dona — ela digita a chave no app do banco e confere o recebedor (B13). Se o dono
    cancelou o envio, trocou a chave e reenviou no meio, a aprovação é recusada: a
    dona nunca aprova o que não viu (o mesmo `esperado` da T-071). Conferido com a
    `Empresa` travada, depois do `Fornecedor` — a ordem das escritas do cadastro."""
    with transaction.atomic():
        if latitude is not None or longitude is not None:
            definir_coordenada(fornecedor, latitude, longitude)
        mudar_status(fornecedor, Status.APROVADO, ator=ator)
        if conferido is not None:
            empresa = Empresa.objects.select_for_update().get(pk=fornecedor.empresa_id)
            if (empresa.chave_pix, empresa.razao_social) != tuple(conferido):
                raise TransicaoDeStatusInvalida(MENSAGEM_CADASTRO_MUDOU)
        if url_base:
            from .avisos import avisar_aprovacao

            transaction.on_commit(lambda: avisar_aprovacao(fornecedor, url_base))
    return fornecedor


def recusar(fornecedor, ator, motivo, url_base=None):
    """Recusa com motivo e, com `url_base`, manda o e-mail *"Cadastro recusado"*
    com o motivo, depois do commit (A7 — T-070)."""
    with transaction.atomic():
        mudar_status(fornecedor, Status.RECUSADO, ator=ator, motivo=motivo)
        if url_base:
            from .avisos import avisar_recusa

            motivo_gravado = (motivo or "").strip()
            transaction.on_commit(lambda: avisar_recusa(fornecedor, motivo_gravado, url_base))
    return fornecedor


def pausar(fornecedor, ator, motivo=""):
    return mudar_status(fornecedor, Status.PAUSADO, ator=ator, motivo=motivo)


def reativar(fornecedor, ator, motivo=""):
    return mudar_status(fornecedor, Status.APROVADO, ator=ator, motivo=motivo)


# ─── "O que atendo" (T-019, `catalogo.html` G3, G9, G12–G14) ───
#
# A tela do dono que declara onde atende. Tirar um bairro ou uma cidade vale para
# as reservas NOVAS: a já marcada congelou o endereço (§4.7) e continua valendo
# (pendência 29) — o serviço só conta quantas são, para o aviso.


class AreaIncompleta(Exception):
    """O que falta para gravar a área, uma linha por cidade (`cadastro-fornecedor.html`
    8c): `faltas` é a lista de frases que a tela mostra em cima do "Salvar"."""

    def __init__(self, faltas):
        super().__init__(" ".join(faltas))
        self.faltas = faltas


CIDADE_INTEIRA = "CIDADE_INTEIRA"
SO_ALGUNS_BAIRROS = "SO_ALGUNS_BAIRROS"


def cidades_do_piloto():
    """As cidades ativas que a plataforma atende (§3.8.2), com os bairros ativos
    de cada uma, na ordem do nome."""
    return list(
        Regiao.objects.filter(tipo=Regiao.Tipo.CIDADE, ativa=True)
        .prefetch_related(
            Prefetch(
                "filhos",
                queryset=Regiao.objects.filter(tipo=Regiao.Tipo.BAIRRO, ativa=True).order_by("nome"),
                to_attr="bairros_ativos",
            )
        )
        .order_by("nome")
    )


def area_declarada(fornecedor, tipo):
    """`{cidade_id: CIDADE_INTEIRA | frozenset(ids dos bairros)}` — a área como o
    formulário a mostra, por cidade. Lê também região inativa: a tela mostra o que
    está gravado, e quem decide se conta é `areas_do_movel`/`areas_de_taxi_dog`."""
    area = {}
    linhas = AtendimentoRegiao.objects.filter(fornecedor=fornecedor, tipo=tipo).select_related("regiao")
    for linha in linhas:
        regiao = linha.regiao
        if regiao.tipo == Regiao.Tipo.CIDADE:
            area[regiao.pk] = CIDADE_INTEIRA
        elif regiao.pai_id is not None and area.get(regiao.pai_id) != CIDADE_INTEIRA:
            area[regiao.pai_id] = frozenset(area.get(regiao.pai_id, frozenset()) | {regiao.pk})
    return area


def _regioes_da_escolha(escolhas, so_bairros):
    """Confere a escolha por cidade e devolve os ids das regiões a gravar. Cidade
    sem resposta, ou *"Só alguns bairros"* sem bairro, é falta (8c). `so_bairros`
    (o taxi dog): a cidade inteira não existe, só bairros."""
    cidades = {c.pk: c for c in Regiao.objects.filter(pk__in=escolhas, tipo=Regiao.Tipo.CIDADE, ativa=True)}
    faltas = []
    regioes = set()
    if not escolhas:
        faltas.append("Falta escolher pelo menos uma cidade.")
    for cidade_id, escolha in escolhas.items():
        cidade = cidades.get(cidade_id)
        if cidade is None:
            raise AreaIncompleta(["Cidade fora das que a plataforma atende."])
        if escolha == CIDADE_INTEIRA and not so_bairros:
            regioes.add(cidade.pk)
            continue
        if not so_bairros and escolha is None:
            faltas.append(f"Falta dizer se a van atende {cidade.nome} inteira ou só alguns bairros.")
            continue
        if escolha is None or escolha == CIDADE_INTEIRA:
            # O taxi dog é só por bairro (§3.8.3): a cidade marcada sem bairro é falta.
            faltas.append(f"Falta escolher os bairros de {cidade.nome}.")
            continue
        bairros = set(
            Regiao.objects.filter(pk__in=escolha, pai=cidade, tipo=Regiao.Tipo.BAIRRO, ativa=True).values_list(
                "pk", flat=True
            )
        )
        if not bairros:
            faltas.append(f"Falta escolher os bairros de {cidade.nome}.")
            continue
        regioes |= bairros
    if faltas:
        raise AreaIncompleta(faltas)
    return regioes


def _gravar_area(fornecedor, tipo, regioes):
    with transaction.atomic():
        AtendimentoRegiao.objects.filter(fornecedor=fornecedor, tipo=tipo).exclude(regiao__in=regioes).delete()
        ja = set(AtendimentoRegiao.objects.filter(fornecedor=fornecedor, tipo=tipo).values_list("regiao_id", flat=True))
        for regiao in Regiao.objects.filter(pk__in=regioes - ja):
            criar_atendimento_regiao(fornecedor, regiao, tipo)


@dataclasses.dataclass(frozen=True, slots=True)
class ReservasQueContinuam:
    """*"As {quantas} reservas já marcadas em {lugar} continuam valendo."*"""

    lugar: str
    quantas: int


def reservas_marcadas_fora(fornecedor, regioes, so_taxi_dog=False):
    """As reservas FUTURAS e ativas do fornecedor cujo endereço deixa de estar na
    área `regioes` (ids), agrupadas pelo lugar (o bairro, ou a cidade quando o
    endereço só tem a cidade). É só o aviso: nenhuma muda (pendência 29)."""
    from agendamentos.models import STATUS_ATIVOS, Reserva
    from nucleo.tempo import agora

    reservas = (
        Reserva.objects.filter(
            fornecedor=fornecedor,
            endereco_regiao__isnull=False,
            agendamentos__status__in=STATUS_ATIVOS,
            agendamentos__inicio__gte=agora(),
        )
        .select_related("endereco_regiao")
        .distinct()
    )
    if so_taxi_dog:
        reservas = reservas.filter(taxi_dog=True, taxi_dog_encerrado_em__isnull=True)
    por_lugar = {}
    for reserva in reservas:
        regiao = reserva.endereco_regiao
        if any(regiao_esta_em(regiao, alvo) for alvo in regioes):
            continue
        por_lugar[regiao.nome] = por_lugar.get(regiao.nome, 0) + 1
    return [ReservasQueContinuam(lugar, quantas) for lugar, quantas in sorted(por_lugar.items())]


def salvar_onde_atende(fornecedor, escolhas):
    """G12–G14 — o Pet Móvel declara, por cidade, a cidade inteira ou só alguns
    bairros (`modelagem-dados.md` §3.8.3). `escolhas`: `{cidade_id:
    CIDADE_INTEIRA | conjunto de ids de bairros | None (sem resposta)}`; a cidade
    fora do dicionário sai da área. Devolve as reservas já marcadas que ficaram
    fora — continuam valendo. As vagas continuam por cidade (§3.5.5.8)."""
    if fornecedor.tipo != Fornecedor.Tipo.MOVEL:
        raise TipoFornecedorInvalido("\"Onde atende\" é do Pet Móvel (§3.8.3).")
    regioes = _regioes_da_escolha(escolhas, so_bairros=False)
    continuam = reservas_marcadas_fora(fornecedor, regioes)
    _gravar_area(fornecedor, AtendimentoRegiao.Tipo.ATENDIMENTO_MOVEL, regioes)
    return continuam


@dataclasses.dataclass(frozen=True, slots=True)
class TaxiDogDeclarado:
    modo: str
    preco_centavos: int | None
    deslocamento_medio_minutos: int | None
    teto_tempo_fora_minutos: int | None
    bairros: dict


def salvar_taxi_dog(fornecedor, declarado):
    """G3 — o taxi dog do Pet Shop em três estados (G50, §4.9), com os bairros por
    cidade (só bairro, nunca a cidade inteira — §3.8.3), o teto de tempo fora (N8) e
    o deslocamento médio (§3.5.4.5). *"Não ofereço"* não apaga os bairros: voltar a
    oferecer os encontra (G99, oferecer é a declaração MAIS a área). Devolve as
    reservas com taxi dog já marcadas fora da área nova — continuam valendo."""
    if fornecedor.tipo != Fornecedor.Tipo.FIXO:
        raise TipoFornecedorInvalido("Taxi dog só existe no Pet Shop (§3.9.2).")
    oferece = declarado.modo in MODOS_QUE_OFERECEM
    faltas = []
    if declarado.modo == Fornecedor.TaxiDogModo.COM_TAXA and not declarado.preco_centavos:
        faltas.append("Falta o preço do taxi dog.")
    if oferece and not declarado.deslocamento_medio_minutos:
        faltas.append("Falta o deslocamento médio.")
    if oferece and not declarado.teto_tempo_fora_minutos:
        faltas.append("Falta o teto de tempo fora de casa.")
    if (declarado.deslocamento_medio_minutos or 0) > MINUTOS_MAXIMO:
        faltas.append(mensagem_minutos_demais("Deslocamento médio"))
    if (declarado.teto_tempo_fora_minutos or 0) > MINUTOS_MAXIMO:
        faltas.append(mensagem_minutos_demais("Teto de tempo fora de casa"))
    regioes = None
    if oferece:
        try:
            regioes = _regioes_da_escolha(
                {cidade: bairros or None for cidade, bairros in declarado.bairros.items()}, so_bairros=True
            )
        except AreaIncompleta as erro:
            faltas += erro.faltas
    if faltas:
        raise AreaIncompleta(faltas)
    continuam = []
    with transaction.atomic():
        if oferece:
            # G134 (Thábata, 14/12/2026): oferecer taxi dog exige alguém que dirige.
            # A trava no Fornecedor serializa com quem tira a função do último
            # motorista (`conferir_mudanca_de_funcao`, que trava o Fornecedor antes).
            Fornecedor.objects.select_for_update(no_key=True).filter(pk=fornecedor.pk).first()
            if not Profissional.objects.filter(fornecedor=fornecedor, ativo=True, dirige=True).exists():
                raise AreaIncompleta([MENSAGEM_TAXI_DOG_SEM_MOTORISTA])
        fornecedor.taxi_dog_modo = declarado.modo
        fornecedor.taxi_dog_preco_centavos = (
            declarado.preco_centavos if declarado.modo == Fornecedor.TaxiDogModo.COM_TAXA else None
        )
        if oferece or declarado.deslocamento_medio_minutos:
            fornecedor.deslocamento_medio_minutos = declarado.deslocamento_medio_minutos
        if oferece or declarado.teto_tempo_fora_minutos:
            fornecedor.teto_tempo_fora_minutos = declarado.teto_tempo_fora_minutos
        try:
            # Os CHECKs do taxi dog com a mensagem no campo (`_clean_taxi_dog`); o
            # banco continua sendo o backstop (§4.19).
            fornecedor.clean()
        except ValidationError as erro:
            raise AreaIncompleta(erro.messages) from None
        fornecedor.save(
            update_fields=[
                "taxi_dog_modo",
                "taxi_dog_preco_centavos",
                "deslocamento_medio_minutos",
                "teto_tempo_fora_minutos",
                "atualizado_em",
            ]
        )
        if regioes is not None:
            continuam = reservas_marcadas_fora(fornecedor, regioes, so_taxi_dog=True)
            _gravar_area(fornecedor, AtendimentoRegiao.Tipo.TAXI_DOG, regioes)
    return continuam


def salvar_condicoes(fornecedor, escolhas):
    """G3 — cada condição do pet: atende ou não, e quantos minutos a mais (§3.3;
    o acréscimo em dinheiro é step 2). `escolhas`: `{slug: (atende, minutos)}`.
    Minutos que não cabem são `AreaIncompleta`, com a condição pelo nome (G124 (b))."""
    with transaction.atomic():
        politicas = list(PoliticaCondicao.objects.filter(fornecedor=fornecedor).select_related("condicao"))
        faltas = [
            mensagem_minutos_demais(f"{politica.condicao.nome}, minutos a mais")
            for politica in politicas
            if politica.condicao.slug in escolhas and escolhas[politica.condicao.slug][1] > MINUTOS_MAXIMO
        ]
        if faltas:
            raise AreaIncompleta(faltas)
        for politica in politicas:
            if politica.condicao.slug not in escolhas:
                continue
            atende, minutos = escolhas[politica.condicao.slug]
            politica.atende = atende
            politica.acrescimo_minutos = minutos if atende else 0
            politica.full_clean()
            politica.save()
