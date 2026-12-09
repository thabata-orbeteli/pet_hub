from django.db import IntegrityError, transaction
from django.db.models import Q

from nucleo.marca import marca
from pets.models import CondicaoPet
from regioes.bairros import resolver_regiao_do_endereco
from regioes.models import Regiao
from regioes.services import normalizar_cep, regiao_esta_em

from .models import AcaoAdministrativa, AtendimentoRegiao, Empresa, Fornecedor, PoliticaCondicao, Van, Veiculo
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


class AreaDeTaxiDogInvalida(Exception):
    """§3.8.3 — o fixo declara os BAIRROS onde faz taxi dog, nunca a cidade."""


def validar_van(fornecedor):
    if fornecedor.tipo != Fornecedor.Tipo.MOVEL:
        raise TipoFornecedorInvalido("Van só existe em fornecedor móvel (§3.9.2).")
    if fornecedor.veiculos.exists():
        raise TipoFornecedorInvalido(
            "Fornecedor já tem Veiculo cadastrado — van e veículo nunca coexistem (§3.9.2)."
        )


def validar_veiculo(fornecedor):
    if fornecedor.tipo != Fornecedor.Tipo.FIXO:
        raise TipoFornecedorInvalido("Veiculo de taxi dog só existe em fornecedor fixo (§3.9.2).")
    if fornecedor.vans.exists():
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


def aprovar(fornecedor, ator):
    return mudar_status(fornecedor, Status.APROVADO, ator=ator)


def recusar(fornecedor, ator, motivo):
    return mudar_status(fornecedor, Status.RECUSADO, ator=ator, motivo=motivo)


def pausar(fornecedor, ator, motivo=""):
    return mudar_status(fornecedor, Status.PAUSADO, ator=ator, motivo=motivo)


def reativar(fornecedor, ator, motivo=""):
    return mudar_status(fornecedor, Status.APROVADO, ator=ator, motivo=motivo)


# ─── Histórico e LGPD (§16.4 — T-069, decidido em 09/12/2026) ───


def apagar_texto_dos_motivos_do_cliente(cliente):
    """Esvazia o texto livre do motivo nas linhas de bloquear/desbloquear deste
    cliente — o texto pode trazer dado pessoal, e a conta excluída não deixa
    rastro dele. A linha continua: ação, data, ator e `motivo_categoria` (que
    nunca tem dado pessoal). É a única escrita que o trigger do histórico aceita
    depois do INSERT. Quem chama é a exclusão de conta (T-042). Devolve quantas
    linhas mudaram."""
    return AcaoAdministrativa.objects.filter(cliente=cliente).exclude(motivo="").update(motivo="")
