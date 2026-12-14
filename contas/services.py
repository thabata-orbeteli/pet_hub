import dataclasses
import uuid

from django.core.exceptions import ValidationError
from django.db import transaction

from regioes.bairros import registrar_bairro_nao_reconhecido, resolver_regiao_do_endereco
from regioes.cep import Motivo
from regioes.services import normalizar_cep

from .models import MENSAGEM_NUMERO_OBRIGATORIO, Endereco, Membro, PerfilCliente



class NumeroObrigatorio(Exception):
    """§3.8.4 — endereço sem número é `S/N`, nunca vazio: a van precisa achar
    a casa, e o snapshot da reserva recusa `''` no banco. Aqui a recusa chega
    antes, com mensagem que orienta."""


def validar_numero(numero):
    """Vazio ou só espaços é recusado; `S/N` passa (§3.8.4). A regra mora no
    `Endereco.clean()` (G39 (b), §4.1.1): aqui só se chama o mesmo `clean()` antes de
    qualquer escrita, e a recusa vira a exceção que os formulários já tratam."""
    try:
        Endereco(numero=numero).clean()
    except ValidationError as erro:
        raise NumeroObrigatorio(MENSAGEM_NUMERO_OBRIGATORIO) from erro


def criar_endereco(cliente, cep, logradouro, numero, complemento="", bairro_texto="", apelido="", padrao=False):
    """Endereço SEM escolha de bairro — a porta do seed e dos testes. O tutor grava
    pelo formulário, por `salvar_endereco`, que tem a lista de bairros (§3.8.1).

    Deriva `regiao` do CEP (§3.8.1) — a cidade pela faixa, o bairro pelo ViaCEP
    (revisão de 24/11), o mesmo mecanismo do endereço do Fornecedor. `regiao=None`
    quando o CEP não cai em nenhuma região curada. O `bairro_texto` digitado não
    decide a região. O primeiro endereço do tutor vira o padrão (§3.8.4)."""
    validar_numero(numero)
    cep = normalizar_cep(cep)
    regiao = resolver_regiao_do_endereco(cep)  # G80: a consulta antes de qualquer escrita
    return Endereco.objects.create(
        cliente=cliente,
        cep=cep,
        logradouro=logradouro,
        numero=numero,
        complemento=complemento,
        bairro_texto=bairro_texto,
        regiao=regiao,
        apelido=apelido,
        padrao=padrao or not cliente.enderecos.exists(),
    )


# ─── O endereço do tutor pelo formulário (T-062) ───
#
# O formulário (carrinho e `/conta/enderecos/`) tem dois passos: o CEP, que vira um
# `regioes.cep.Preenchimento`, e o resto. O preenchimento é resolvido ANTES de
# qualquer `transaction.atomic` (G80): a consulta ao ViaCEP leva até segundos, e com
# a transação aberta seguraria a trava da linha do tutor esse tempo todo.

# O valor do rádio *"Meu bairro não está na lista"* (§3.8.1).
NAO_ESTA_NA_LISTA = "fora-da-lista"

MENSAGEM_FALTA_BAIRRO = "Falta escolher o bairro."
MENSAGEM_FALTA_RUA = "Falta a rua."


class EnderecoRecusado(Exception):
    """O formulário volta com as mensagens, por campo. Nada foi gravado."""

    def __init__(self, erros):
        super().__init__("; ".join(erros.values()))
        self.erros = erros


@dataclasses.dataclass(frozen=True)
class DadosDoEndereco:
    """O que o tutor digitou ou escolheu, além do CEP. `logradouro` só vale quando o
    CEP não trouxe a rua; `bairro` é o `uuid` de um bairro da lista,
    `NAO_ESTA_NA_LISTA`, ou vazio."""

    numero: str
    complemento: str = ""
    apelido: str = ""
    logradouro: str = ""
    bairro: str = ""


def _bairro_da_lista(preenchimento, valor):
    """O bairro escolhido, se é um dos OFERECIDOS — os ativos da cidade do CEP. Valor
    que não é uuid, bairro de outra cidade ou inativo: `None` (§3.8.1)."""
    try:
        codigo = uuid.UUID(str(valor))
    except ValueError:
        return None
    return preenchimento.bairros().filter(uuid=codigo).first()


def _campos_do_cep(preenchimento, dados):
    """As colunas que o CEP decide, mais a escolha do tutor: `(campos, nome a contar
    na curadoria ou None)`. Levanta `EnderecoRecusado` com o que falta."""
    if not preenchimento.encontrado:
        raise ValueError("Preenchimento sem endereço: quem chama recusa o CEP antes (T-062).")
    erros = {}
    logradouro = preenchimento.logradouro or dados.logradouro.strip()
    if not logradouro:
        erros["logradouro"] = MENSAGEM_FALTA_RUA

    regiao, marca, escolhido, curadoria = preenchimento.regiao, False, None, None
    if preenchimento.pede_bairro:
        if dados.bairro == NAO_ESTA_NA_LISTA:
            regiao = preenchimento.cidade  # a regra da T-009: a cidade, sem bairro e sem marca
        elif (escolhido := _bairro_da_lista(preenchimento, dados.bairro)) is not None:
            regiao, marca = escolhido, True
            if preenchimento.motivo == Motivo.NAO_CASOU:
                curadoria = preenchimento.bairro_viacep
        else:
            erros["bairro"] = MENSAGEM_FALTA_BAIRRO
    if erros:
        raise EnderecoRecusado(erros)
    campos = {
        "cep": preenchimento.cep,
        "logradouro": logradouro,
        "bairro_texto": preenchimento.bairro_viacep or (escolhido.nome if escolhido else ""),
        "regiao": regiao,
        "bairro_escolhido_pelo_tutor": marca,
    }
    return campos, curadoria


def salvar_endereco(cliente, preenchimento, dados, *, endereco=None):
    """Cria (`endereco=None`) ou edita um endereço do tutor (§3.8.4, §17.11.8).

    `preenchimento`: o `regioes.cep.Preenchimento` do CEP, já resolvido (G80); `None`
    só na edição que não trocou o CEP — a região, a rua e a marca ficam como estão,
    sem consulta. **O primeiro endereço salvo vira o padrão**; editar não mexe no
    padrão. Só o nome que o ViaCEP devolveu e não casou é contado na curadoria, e só
    quando o tutor escolhe um bairro da lista (§3.8.1).

    Recusa com `EnderecoRecusado` (número vazio, rua ou bairro que faltam, bairro
    fora da lista oferecida) antes de escrever qualquer coisa."""
    if endereco is not None and endereco.cliente_id != cliente.pk:
        raise ValueError("O endereço é de outro tutor (§16.1).")
    erros = {}
    try:
        validar_numero(dados.numero)
    except NumeroObrigatorio as erro:
        erros["numero"] = str(erro)
    campos, curadoria = {}, None
    if preenchimento is not None:
        try:
            campos, curadoria = _campos_do_cep(preenchimento, dados)
        except EnderecoRecusado as recusa:
            erros.update(recusa.erros)
    elif endereco is None:
        raise ValueError("Endereço novo precisa do preenchimento do CEP.")
    if erros:
        raise EnderecoRecusado(erros)
    campos.update(numero=dados.numero.strip(), complemento=dados.complemento.strip(), apelido=dados.apelido.strip())

    with transaction.atomic():
        # Trava o tutor: dois endereços salvos ao mesmo tempo não nascem os dois padrão
        # (a constraint parcial recusaria o segundo com 500) nem os dois não-padrão.
        PerfilCliente.objects.select_for_update().get(pk=cliente.pk)
        if endereco is None:
            endereco = Endereco.objects.create(cliente=cliente, padrao=not cliente.enderecos.exists(), **campos)
        else:
            for campo, valor in campos.items():
                setattr(endereco, campo, valor)
            endereco.save()
        if curadoria:
            registrar_bairro_nao_reconhecido(preenchimento.cidade, curadoria)
    return endereco


def apagar_endereco(cliente, endereco):
    """Apaga um endereço do tutor. A reserva guarda a própria cópia (§3.6.10, sem FK
    para o `Endereco`): apagar não mexe em reserva nenhuma. **Apagado o padrão:**
    sobra um → ele vira o padrão; sobram dois ou mais → nenhum, e o próximo carrinho
    pede para escolher (`docs/arch/telas.md` §17.11.8)."""
    if endereco.cliente_id != cliente.pk:
        raise ValueError("O endereço é de outro tutor (§16.1).")
    with transaction.atomic():
        PerfilCliente.objects.select_for_update().get(pk=cliente.pk)
        era_padrao = Endereco.objects.filter(pk=endereco.pk, padrao=True).exists()
        Endereco.objects.filter(pk=endereco.pk).delete()
        if era_padrao:
            restantes = list(cliente.enderecos.values_list("pk", flat=True)[:2])
            if len(restantes) == 1:
                Endereco.objects.filter(pk=restantes[0]).update(padrao=True)


def usar_como_padrao(cliente, endereco):
    """*"Usar como padrão"* — a ÚNICA porta que troca o padrão (escolher outro no
    carrinho vale só para aquela reserva). Duas instruções, nessa ordem: tira o
    antigo, marca o novo — a constraint `endereco_padrao_unico_por_cliente` não é
    DEFERRABLE (`contas/models.py`)."""
    if endereco.cliente_id != cliente.pk:
        raise ValueError("O endereço é de outro tutor (§16.1).")
    with transaction.atomic():
        PerfilCliente.objects.select_for_update().get(pk=cliente.pk)
        cliente.enderecos.filter(padrao=True).exclude(pk=endereco.pk).update(padrao=False)
        Endereco.objects.filter(pk=endereco.pk).update(padrao=True)


# §16.2 — o OPERADOR não vê dado financeiro. Nasce pequeno (só a subconta do
# gateway existe hoje) e cresce junto com o modelo.
CAMPOS_FINANCEIROS_EMPRESA = ("subconta_gateway_id",)


def dados_da_empresa_para(membro):
    """Devolve os dados da empresa do `membro`, sem os campos financeiros
    quando o papel é OPERADOR (§16.2)."""
    empresa = membro.empresa
    dados = {"razao_social": empresa.razao_social, "cnpj": empresa.cnpj}
    if membro.papel == Membro.Papel.DONO:
        for campo in CAMPOS_FINANCEIROS_EMPRESA:
            dados[campo] = getattr(empresa, campo)
    return dados
