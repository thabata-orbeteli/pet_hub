"""*"Dados do pet shop"* — o cadastro depois de aprovado (`docs/arch/telas.md` §17.11.19 F,
itens 26 e 28 — T-076).

**Reaproveita as regras do cadastro** (`fornecedores.cadastro`): os mesmos campos, as
mesmas mensagens. O que muda depois da aprovação:

- **CNPJ novo, chave Pix nova e endereço da loja** viram mudança pendente
  (`fornecedores.mudancas`, C16) — até a dona aprovar, vale o aprovado. Nome,
  razão social e telefone gravam direto.
- **A mudança vale para as reservas novas, e o que já foi vendido é cumprido**
  (item 28): **remover uma pessoa ou uma van com reserva futura é recusado**, e a
  tela lista o que segura (*"Remanejar"*, *"Trocar motorista"*); **tirar uma função**
  também (`agendamentos.services.funcoes_do_profissional`, G134). **Nada aqui cancela
  reserva.**
- Taxi dog e cidades se configuram só em *"O que atendo"* (§17.11.14): aqui, só o
  resumo.

Remover é **desativar** (`ativo=False`): a pessoa e a van são histórico de quem
atendeu (PROTECT no `Agendamento`, §3.2). Serviço sem HTTP (§4.1); quem chama passa
o fornecedor do login do dono (§16.1).
"""

import dataclasses

from django.core.exceptions import ValidationError
from django.db import transaction

from agendamentos.models import STATUS_ATIVOS, Agendamento
from agendamentos.models.taxi_dog import ViagemTaxiDog
from agendamentos.services import parada_movel
from agendamentos.services.funcoes_do_profissional import _mensagem_do_ultimo_que_dirige, salvar_profissional
from nucleo.tempo import agora

from . import services
from .cadastro import (
    STATUS_JA_APROVADOS,
    DadoRecusado,
    DadosDaEmpresa,
    _conferir_apelido,
    _conferir_dados_da_empresa,
    _conferir_pessoa,
)
from .models import Empresa, Fornecedor, Profissional, Van
from .mudancas import MENSAGEM_SO_DEPOIS_DE_APROVADO, MudancaRecusada

MENSAGEM_CNPJ_JA_EM_ANALISE = "Já há um CNPJ novo em análise. Cancele a troca para pedir outro."
MENSAGEM_PLACA = "A placa tem até {n} caracteres."
_TAMANHO_DA_PLACA = Van._meta.get_field("placa").max_length


class ConfirmarCnpj(Exception):
    """O CNPJ mudou e o dono ainda não confirmou o envio para análise
    (`dados-do-pet-shop.html` 4)."""


@dataclasses.dataclass(frozen=True)
class Compromissos:
    """O que segura a pessoa ou a van (`dados-do-pet-shop.html` 8): banhos por
    terminar e viagens do taxi dog em que a pessoa é motorista."""

    banhos: list
    viagens: list

    def __bool__(self):
        return bool(self.banhos or self.viagens)


def _travar_aprovado(fornecedor, *, no_key=True):
    """A linha travada e conferida: só quem já foi aprovado (ou está pausado) mexe
    por aqui; antes disso, o caminho é o próprio cadastro (A5)."""
    # `no_key`: a mesma trava de `conferir_mudanca_de_funcao` — não segura a
    # reserva nova, que só lê a chave do fornecedor (FK).
    # Remover van pede `no_key=False`: `desativar_van` trava o Fornecedor com FOR
    # UPDATE, e promover a trava no meio da transação abriria espaço para deadlock.
    atual = Fornecedor.objects.select_for_update(no_key=no_key).get(pk=fornecedor.pk)
    if atual.status not in STATUS_JA_APROVADOS:
        raise MudancaRecusada(MENSAGEM_SO_DEPOIS_DE_APROVADO)
    return atual


# ─── Empresa ───


def salvar_empresa(fornecedor, dados, *, confirmou_cnpj=False):
    """Nome, razão social e telefone gravam direto; o CNPJ diferente do aprovado vira
    mudança pendente, depois da confirmação (`dados-do-pet-shop.html` 3–5). O CNPJ já
    cadastrado é recusado na hora, no campo, e nunca vira pendência (A8, 3b). O tipo
    não muda depois de aprovado. Devolve `True` quando o CNPJ foi para análise."""
    empresa = fornecedor.empresa
    dados = dataclasses.replace(dados, tipo=fornecedor.tipo)
    _tipo, nome, razao, cnpj, telefone = _conferir_dados_da_empresa(dados, empresa=empresa)
    muda_cnpj = cnpj != empresa.cnpj
    if muda_cnpj and not confirmou_cnpj:
        raise ConfirmarCnpj(cnpj)
    with transaction.atomic():
        # A ordem do cadastro: fornecedor, depois empresa.
        atual = _travar_aprovado(fornecedor)
        empresa = Empresa.objects.select_for_update().get(pk=atual.empresa_id)
        if muda_cnpj and empresa.cnpj_novo is not None:
            raise DadoRecusado({"cnpj": MENSAGEM_CNPJ_JA_EM_ANALISE})
        atual.nome = nome
        atual.telefone_contato = telefone
        atual.save(update_fields=["nome", "telefone_contato", "atualizado_em"])
        empresa.razao_social = razao
        empresa.save(update_fields=["razao_social", "atualizado_em"])
        if muda_cnpj and cnpj != empresa.cnpj:
            try:
                services.pedir_troca_de_cnpj(empresa, cnpj)
            except services.CadastroRecusado as recusa:
                raise DadoRecusado({"cnpj": str(recusa)}) from recusa
    fornecedor.refresh_from_db()
    return muda_cnpj


# ─── Equipe ───

_CAMPO_DA_FUNCAO = {"atende": "funcao", "dirige": "funcao", "ativo": "remover"}


def _recusa_da_funcao(erro):
    """O `ValidationError` de `conferir_mudanca_de_funcao` no campo da tela."""
    erros = {}
    for campo, mensagens in erro.message_dict.items():
        destino = _CAMPO_DA_FUNCAO.get(campo, "funcao")
        erros[destino] = " ".join(filter(None, [erros.get(destino), *mensagens]))
    return DadoRecusado(erros)


def salvar_pessoa(fornecedor, pessoa, nome, *, atende, dirige):
    """Cria (`pessoa=None`) ou edita quem atende e quem dirige — as duas caixas
    (G134). Tirar uma função de quem tem banho ou viagem por terminar, ou do último
    que dirige, é recusado com a frase do serviço (`dados-do-pet-shop.html` 8b, 8c)."""
    atende, dirige = bool(atende), bool(dirige)
    nome = _conferir_pessoa(nome, atende, dirige)
    with transaction.atomic():
        atual = _travar_aprovado(fornecedor)
        if pessoa is None:
            pessoa = Profissional(fornecedor=atual)
        pessoa.nome = nome
        pessoa.atende = atende
        pessoa.dirige = dirige
        try:
            salvar_profissional(pessoa)
        except ValidationError as erro:
            raise _recusa_da_funcao(erro) from erro
    return pessoa


def compromissos_da_pessoa(pessoa):
    """Os banhos por terminar (`fim > agora`, como a regra da função) e as viagens
    do taxi dog em que ela é motorista, na ordem do relógio."""
    momento = agora()
    banhos = list(
        Agendamento.objects.filter(profissional=pessoa, status__in=STATUS_ATIVOS, fim__gt=momento)
        .select_related("pet")
        .order_by("inicio", "id")
    )
    viagens = list(
        ViagemTaxiDog.objects.filter(motorista=pessoa, janela_fim__gt=momento).select_related("veiculo").order_by("janela_inicio", "id")
    )
    return Compromissos(banhos=banhos, viagens=viagens)


def remover_pessoa(fornecedor, pessoa):
    """Desativa a pessoa. **Recusado** enquanto houver banho ou viagem por terminar
    com ela, ou se ela for a última que dirige onde precisa de motorista — a mesma
    regra de tirar a função (`conferir_mudanca_de_funcao`, sob a trava)."""
    with transaction.atomic():
        _travar_aprovado(fornecedor)
        # Relida sob a trava: a instância da tela pode estar velha (§10.7).
        atual = Profissional.objects.get(pk=pessoa.pk, fornecedor_id=fornecedor.pk)
        atual.ativo = False
        try:
            salvar_profissional(atual)
        except ValidationError as erro:
            raise _recusa_da_funcao(erro) from erro
    pessoa.ativo = False
    return atual


def _quantos(n, singular, plural):
    return f"{n} {singular if n == 1 else plural}"


def frase_do_bloqueio(nome, compromissos, *, van=False):
    """*"Rafael tem 2 banhos e 1 viagem do taxi dog marcados. Passe os banhos para
    outra pessoa e troque o motorista da viagem antes de remover."*
    (`dados-do-pet-shop.html` 8). Com um tipo só, a frase fala só dele."""
    partes, acoes = [], []
    if compromissos.banhos:
        n = len(compromissos.banhos)
        if van:
            partes.append(_quantos(n, "atendimento", "atendimentos"))
            acoes.append("passe os atendimentos para outra van")
        else:
            partes.append(_quantos(n, "banho", "banhos"))
            acoes.append("passe os banhos para outra pessoa")
    if compromissos.viagens:
        partes.append(_quantos(len(compromissos.viagens), "viagem do taxi dog", "viagens do taxi dog"))
        acoes.append("troque o motorista da viagem")
    total = len(compromissos.banhos) + len(compromissos.viagens)
    acao = " e ".join(acoes)
    return f"{nome} tem {' e '.join(partes)} marcado{'s' if total > 1 else ''}. {acao[0].upper()}{acao[1:]} antes de remover."


def ultima_que_dirige(fornecedor, pessoa):
    """A frase do quadro 8c quando a pessoa é a última que dirige onde precisa de
    motorista (Pet Móvel, Pet Shop com taxi dog — G144 (f)); vazio no resto. Só
    leitura, para a tela: quem decide é `remover_pessoa`, sob a trava."""
    if not (pessoa.ativo and pessoa.dirige):
        return ""
    return _mensagem_do_ultimo_que_dirige(fornecedor, pessoa) or ""


# ─── Vans (Pet Móvel) ───


def _conferir_van(apelido, placa):
    apelido = _conferir_apelido(apelido)
    placa = (placa or "").strip().upper()
    if len(placa) > _TAMANHO_DA_PLACA:
        raise DadoRecusado({"placa": MENSAGEM_PLACA.format(n=_TAMANHO_DA_PLACA)})
    return apelido, placa


def salvar_van(fornecedor, van, apelido, placa):
    """Cria (`van=None`) ou edita o apelido e a placa."""
    apelido, placa = _conferir_van(apelido, placa)
    with transaction.atomic():
        atual = _travar_aprovado(fornecedor)
        if van is None:
            return services.criar_van(atual, apelido, placa)
        van.apelido = apelido
        van.placa = placa
        van.save(update_fields=["apelido", "placa", "atualizado_em"])
    return van


def compromissos_da_van(van):
    return list(
        Agendamento.objects.filter(van=van, status__in=STATUS_ATIVOS, fim__gt=agora())
        .select_related("pet")
        .order_by("inicio", "id")
    )


def remover_van(fornecedor, van):
    """Desativa a van. **Recusado** com atendimento por terminar nela, ou se as vagas
    abertas não couberem nas vans que sobram (`parada_movel.desativar_van`, a regra
    do Admin)."""
    with transaction.atomic():
        _travar_aprovado(fornecedor, no_key=False)
        try:
            return parada_movel.desativar_van(Van.objects.get(pk=van.pk, fornecedor_id=fornecedor.pk))
        except (parada_movel.VanComAgendamento, parada_movel.TetoDeVansEstourado) as recusa:
            raise DadoRecusado({"remover": str(recusa)}) from recusa


__all__ = [
    "Compromissos",
    "ConfirmarCnpj",
    "DadosDaEmpresa",
    "compromissos_da_pessoa",
    "compromissos_da_van",
    "remover_pessoa",
    "remover_van",
    "salvar_empresa",
    "salvar_pessoa",
    "salvar_van",
]
