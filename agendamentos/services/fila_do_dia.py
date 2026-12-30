"""Fila do dia — as ações da agenda (T-025, `docs/arch/telas.md` §17.11.12 ·
`fila-do-dia.html` F1–F11 · textos em `marca-identidade.md` §7.4).

A agenda do dia (T-017) vira fila: cada cartão ganha o **status do atendimento** e
um botão grande com o **próximo passo**.

```
AGENDADO ──"Chegou"──► AGENDADO + chegada_real
         ──"Começar banho"──► EM_ANDAMENTO + inicio_real
         ──"Pronto" (conclusão)──► CONCLUIDO + fim_real (+ peso, "O que foi feito")
AGENDADO (com ou sem chegada) ──"Não compareceu" (fim + 15 min, até o fim do dia)──► NAO_COMPARECEU
EM_ANDAMENTO, só no Pet Móvel ──"Não compareceu" (mesmo prazo)──► NAO_COMPARECEU
```

- **"Chegou" não é status** (§3.7.2 não tem esse estado): é `AGENDADO` com a
  chegada gravada. Os horários reais são colunas (§3.7.7); quem clicou fica no
  log (`AgendamentoEvento`): as transições, e o *"Chegou"* no evento `CHEGADA`
  (G122 k).
- **Só no dia do atendimento**, em hora de parede (§4.3): o painel navega em
  qualquer dia (T-017), mas *"Chegou"* amanhã seria um horário real que mente.
- **"Não compareceu"** só depois de `fim + TOLERANCIA_NAO_COMPARECIMENTO_MINUTOS`
  e até o fim do dia local (`cancelamentos.md` §4.1, §4.2) — contra o
  **combinado**, nunca contra o previsto (§4.17). `ator` `FORNECEDOR` (declarou),
  `origem` `CLIENTE` (§3.7.4). A chegada marcada **não** tira o botão: no móvel
  *"Chegou"* pode ser a van na porta, e no balcão um toque errado não tem outro
  desfazer. `EM_ANDAMENTO → NAO_COMPARECEU` só no Pet Móvel — é o caso que
  justifica a transição (`docs/arch/concorrencia-agenda.md` §10.10.2: a van
  chega, marca início e ninguém atende); no Pet Shop o pet no banho veio.
- **Remanejo** pelo menu *"…"*: só recursos livres no bloco, e quem decide é o
  serviço do E2.5 (`remanejo.py`), com a trava do banco (§10.2).
- **Sem personalizar pela pessoa logada** (§17.11.12): nada aqui olha quem é o
  membro além do escopo da empresa (§16.1) — o `OPERADOR` e o dono fazem o mesmo.

As mensagens ao tutor — *"Serviço concluído"*, *"Não comparecimento declarado"* e o
*"sua vez"* do seguinte na van — são do motor de notificações
(`notificacoes.services`, T-088), que lê os eventos gravados aqui.

Fica de fora, por tarefa: dinheiro da ausência (retenção, E5); aplicar o peso no
perfil com o aviso ao tutor (com o motor, §4.5);
*"Chegou"* vindo da viagem do taxi dog (T-031).

O deslize da fila — o `inicio_previsto`, *"Trânsito pesado hoje"* e *"Vai atrasar
no trajeto?"* — mora em `deslize_da_fila.py` (T-026).
"""

import datetime
import logging
from decimal import Decimal, InvalidOperation

from django.db import transaction

from agendamentos.models import STATUS_ATIVOS, Agendamento, AtorTipo, Origem, StatusAgendamento, TipoEvento
from agendamentos.services.busca_nao_realizada import ausencia_liberada_pelo_taxi_dog
from agendamentos.services.eventos import registrar_evento, transicionar
from agendamentos.services.remanejo import RemanejoInvalido, remanejar
from agendamentos.services.reserva import HorarioOcupado
from fornecedores.models import Fornecedor, Profissional, Van
from nucleo.parametros import parametro
from nucleo.tempo import agora, fuso_parede, hora_parede, instante_local
from nucleo.texto import normalizar_quebras

logger = logging.getLogger(__name__)

# O status do atendimento (§17.11.12), sempre com ícone na tela. A chave é a do
# ícone no template; "Atrasado" é da consulta de atraso (T-089).
AGUARDANDO = "AGUARDANDO"
CHEGOU = "CHEGOU"
NO_BANHO = "NO_BANHO"
PRONTO = "PRONTO"
NAO_COMPARECEU = "NAO_COMPARECEU"
# Não é estado da fila: é o *"Aguardando"* que passou do combinado + 1h (T-089,
# `consulta_de_atraso.atrasado`). A tela troca o selo; o passo continua *"Chegou"*.
ATRASADO = "ATRASADO"
ROTULO_DO_STATUS = {
    ATRASADO: "Atrasado",
    AGUARDANDO: "Aguardando",
    CHEGOU: "Chegou",
    NO_BANHO: "No banho",
    PRONTO: "Pronto",
    NAO_COMPARECEU: "Não compareceu",
}

# O próximo passo: o botão grande do cartão.
PASSO_CHEGOU = "chegou"
PASSO_COMECAR = "comecar"
PASSO_PRONTO = "pronto"

MENSAGEM_TAXI_DOG_SEM_BUSCA = (
    "{pet} tem taxi dog: a ausência só se declara depois da busca não realizada, com as provas."
)

PESO_MAXIMO_KG = Decimal("999.99")  # o teto da coluna (5,2), o mesmo do cadastro do pet


class AcaoRecusada(Exception):
    """A mensagem vai para a tela como está (§10.6: nunca "erro interno")."""


def status_do_atendimento(agendamento):
    """A chave do status do atendimento, ou `None` para o que ainda não está na
    fila — o Pix pendente tem o selo próprio, *"Pagamento pendente"*."""
    status = agendamento.status
    if status == StatusAgendamento.NAO_COMPARECEU:
        return NAO_COMPARECEU
    if status == StatusAgendamento.CONCLUIDO:
        return PRONTO
    if status == StatusAgendamento.EM_ANDAMENTO:
        return NO_BANHO
    if status == StatusAgendamento.AGENDADO:
        return CHEGOU if agendamento.chegada_real else AGUARDANDO
    return None


def dia_do_atendimento(agendamento):
    """O dia de PAREDE do horário combinado (§4.3)."""
    return agendamento.inicio.astimezone(fuso_parede()).date()


def prazo_do_cliente(agendamento):
    """Fim do bloco COMBINADO + tolerância (`cancelamentos.md` §4.1). O
    adiantamento do fornecedor não encurta este prazo, e o atraso não o move:
    a âncora é `fim`, nunca `fim_previsto` (§4.17)."""
    return agendamento.fim + datetime.timedelta(minutes=parametro("TOLERANCIA_NAO_COMPARECIMENTO_MINUTOS"))


def fim_do_dia(agendamento):
    """Até quando se declara a ausência: a meia-noite de parede que fecha o dia
    do atendimento (`cancelamentos.md` §4.2, item 2)."""
    return instante_local(dia_do_atendimento(agendamento) + datetime.timedelta(days=1), datetime.time.min)


def no_dia(agendamento, momento=None):
    return dia_do_atendimento(agendamento) == (momento or agora()).astimezone(fuso_parede()).date()


def _ausencia_cabe_no_status(agendamento):
    if agendamento.status == StatusAgendamento.AGENDADO:
        return True
    # §10.10.2 — o caso do móvel; `van_id` é o Pet Móvel (CHECK agendamento_um_recurso).
    return agendamento.status == StatusAgendamento.EM_ANDAMENTO and agendamento.van_id is not None


def pode_declarar_nao_comparecimento(agendamento, momento=None):
    """O botão só existe aqui: `AGENDADO` (ou `EM_ANDAMENTO` no móvel), depois
    do prazo do cliente e antes do fim do dia — e, com taxi dog, só com a busca não
    realizada marcada (A81, T-032: `busca_nao_realizada.ausencia_liberada_pelo_taxi_dog`)."""
    momento = momento or agora()
    return (
        _ausencia_cabe_no_status(agendamento)
        and prazo_do_cliente(agendamento) <= momento < fim_do_dia(agendamento)
        and ausencia_liberada_pelo_taxi_dog(agendamento, momento)
    )


def proximo_passo(agendamento, momento=None):
    """Chegou → Começar banho → Pronto, só no dia do atendimento."""
    if not no_dia(agendamento, momento):
        return None
    chave = status_do_atendimento(agendamento)
    if chave == AGUARDANDO:
        return PASSO_CHEGOU
    if chave == CHEGOU:
        return PASSO_COMECAR
    if chave == NO_BANHO:
        return PASSO_PRONTO
    return None


# ─── as ações ───


def _travado(membro, agendamento_uuid):
    """O agendamento do escopo do membro (§16.1 — de outra empresa é
    `DoesNotExist`, o 404 da view), travado. `of=("self",)`: o join do `.para()`
    não trava a reserva nem o fornecedor."""
    return (
        Agendamento.objects.para(membro)
        .select_for_update(of=("self",))
        .select_related("pet")
        .get(uuid=agendamento_uuid)
    )


def _conferir_dia(agendamento, momento):
    if not no_dia(agendamento, momento):
        raise AcaoRecusada("A fila só anda no dia do atendimento.")


@transaction.atomic
def marcar_chegada(membro, agendamento_uuid, momento=None):
    """*"Chegou"*: grava a chegada. O status continua `AGENDADO`."""
    momento = momento or agora()
    agendamento = _travado(membro, agendamento_uuid)
    _conferir_dia(agendamento, momento)
    if agendamento.status != StatusAgendamento.AGENDADO or agendamento.chegada_real:
        raise AcaoRecusada(f"A chegada de {agendamento.pet.nome} já não pode ser marcada.")
    agendamento.chegada_real = momento
    agendamento.save(update_fields=["chegada_real", "atualizado_em"])
    registrar_evento(
        agendamento,
        TipoEvento.CHEGADA,
        ator_user=membro.user,
        ator_tipo=AtorTipo.FORNECEDOR,
        origem=Origem.FORNECEDOR,
    )
    return agendamento


@transaction.atomic
def comecar_atendimento(membro, agendamento_uuid, momento=None):
    """*"Começar banho"*: `AGENDADO → EM_ANDAMENTO`, com o início real. Pede a
    chegada antes — é a ordem do botão, e o tempo de espera na loja é dado."""
    momento = momento or agora()
    agendamento = _travado(membro, agendamento_uuid)
    _conferir_dia(agendamento, momento)
    if agendamento.status != StatusAgendamento.AGENDADO or not agendamento.chegada_real:
        raise AcaoRecusada(f"O atendimento de {agendamento.pet.nome} já não pode começar.")
    transicionar(
        agendamento,
        StatusAgendamento.EM_ANDAMENTO,
        ator_user=membro.user,
        ator_tipo=AtorTipo.FORNECEDOR,
        origem=Origem.FORNECEDOR,
    )
    agendamento.inicio_real = momento
    agendamento.save(update_fields=["inicio_real", "atualizado_em"])
    return agendamento


def ler_peso(texto):
    """O peso da balança, como o pet shop digita ("12,5"). Vazio é `None` —
    o campo é opcional (`catalogo-servicos.md` §6.3.1)."""
    texto = (texto or "").strip().replace(",", ".")
    if not texto:
        return None
    try:
        peso = Decimal(texto).quantize(Decimal("0.01"))
    except InvalidOperation:
        raise AcaoRecusada("Informe o peso em kg, só com números.") from None
    if not peso.is_finite() or peso <= 0 or peso > PESO_MAXIMO_KG:
        raise AcaoRecusada("Informe o peso em kg, só com números.")
    return peso


def concluir_atendimento(membro, agendamento_uuid, *, peso_kg=None, registro_tecnico="", momento=None):
    """A conclusão: `EM_ANDAMENTO → CONCLUIDO`, com o fim real, o peso medido e
    *"O que foi feito"*, os dois opcionais. O peso também vai nos `dados` do
    evento: é a medição "com autor e horário" (§4.5) — o evento já tem os dois.

    Depois do commit, a rede do horário que ficou aberto só por um cliente: quem
    fica num *"Fechar o dia"* (ou num *"Só por um período"*) é quem já está no
    banho, e a saída dele é esta — terminou antes do fim combinado, o resto do
    pedaço não volta à venda (T-035). Falha vai para o log, sem desfazer (§4.23)."""
    agendamento = _concluir(membro, agendamento_uuid, peso_kg, registro_tecnico, momento)
    from agendamentos.services.pedido_remarcacao import fechar_buracos_do_periodo

    try:
        fechar_buracos_do_periodo()
    except Exception:
        logger.exception("Fechar o horário que ficou aberto falhou depois da conclusão (agendamento %s).", agendamento.pk)
    return agendamento


@transaction.atomic
def _concluir(membro, agendamento_uuid, peso_kg, registro_tecnico, momento):
    momento = momento or agora()
    registro_tecnico = normalizar_quebras(registro_tecnico or "")
    if len(registro_tecnico) > parametro("REGISTRO_TECNICO_MAX_CARACTERES"):
        raise AcaoRecusada(
            f"\"O que foi feito\" cabe em até {parametro('REGISTRO_TECNICO_MAX_CARACTERES')} caracteres."
        )
    agendamento = _travado(membro, agendamento_uuid)
    _conferir_dia(agendamento, momento)
    if agendamento.status != StatusAgendamento.EM_ANDAMENTO:
        raise AcaoRecusada(f"O atendimento de {agendamento.pet.nome} já não pode ser concluído.")
    transicionar(
        agendamento,
        StatusAgendamento.CONCLUIDO,
        ator_user=membro.user,
        ator_tipo=AtorTipo.FORNECEDOR,
        origem=Origem.FORNECEDOR,
        dados={"peso_aferido_kg": str(peso_kg)} if peso_kg is not None else None,
    )
    agendamento.fim_real = momento
    agendamento.peso_aferido_kg = peso_kg
    agendamento.registro_tecnico = registro_tecnico
    agendamento.save(update_fields=["fim_real", "peso_aferido_kg", "registro_tecnico", "atualizado_em"])
    return agendamento


@transaction.atomic
def declarar_nao_comparecimento(membro, agendamento_uuid, momento=None, *, dias_depois=0, dados=None):
    """`AGENDADO → NAO_COMPARECEU`: `ator` `FORNECEDOR` (quem declarou), `origem`
    `CLIENTE` (§3.7.4). O prazo se confere no ato, com a linha travada — a tela
    pode ter sido aberta antes do prazo, ou antes da chegada.

    `dias_depois` e `dados` são do dono que encerra um dia passado
    (`atendimento_em_aberto`, G142); pela fila, a ausência vale só no dia."""
    momento = momento or agora()
    agendamento = _travado(membro, agendamento_uuid)
    if not _ausencia_cabe_no_status(agendamento):
        raise AcaoRecusada(f"{agendamento.pet.nome} já não pode ser declarado ausente.")
    prazo = prazo_do_cliente(agendamento)
    if momento < prazo:
        raise AcaoRecusada(f"O prazo do cliente termina às {hora_parede(prazo)}. Antes disso, ele ainda pode chegar.")
    if momento >= fim_do_dia(agendamento) + datetime.timedelta(days=dias_depois):
        raise AcaoRecusada(
            f"O prazo para declarar a ausência terminou {dias_depois} dias depois do atendimento."
            if dias_depois
            else "A ausência se declara até o fim do dia do atendimento."
        )
    if not ausencia_liberada_pelo_taxi_dog(agendamento, momento):
        # A81 — sem a busca não realizada provada, o pet shop não foi buscar (ou
        # não provou): o caso é dele (`cancelamentos.md` §4.4, itens 1 e 3).
        raise AcaoRecusada(MENSAGEM_TAXI_DOG_SEM_BUSCA.format(pet=agendamento.pet.nome))
    transicionar(
        agendamento,
        StatusAgendamento.NAO_COMPARECEU,
        ator_user=membro.user,
        ator_tipo=AtorTipo.FORNECEDOR,
        origem=Origem.CLIENTE,
        # T-073 — o percentual congelado na declaração (§4.17): a devolução e a
        # contestação aceita contam com ele, mesmo que o parâmetro mude depois.
        dados={"retencao_percentual": parametro("RETENCAO_NAO_COMPARECEU_PERCENTUAL"), **(dados or {})},
    )
    return agendamento


def remanejar_na_fila(membro, agendamento_uuid, recurso_uuid):
    """Troca a van ou o profissional pelo menu *"…"*. A conferência e as travas
    são do `remanejo.remanejar` (recurso antes do agendamento, §10.9) — por isso
    nada é travado aqui antes dele. O recurso vem do escopo do membro: de outra
    empresa é `DoesNotExist`, o 404 da view."""
    agendamento = Agendamento.objects.para(membro).select_related("reserva__fornecedor").get(uuid=agendamento_uuid)
    # O mesmo recorte do menu: o Pix pendente não entra na fila (a constraint
    # aceitaria, mas a tela não oferece — o serviço não abre porta que ela não tem).
    if agendamento.status not in (StatusAgendamento.AGENDADO, StatusAgendamento.EM_ANDAMENTO):
        raise AcaoRecusada("Esse atendimento não está na fila para trocar.")
    modelo = Van if agendamento.reserva.fornecedor.tipo == Fornecedor.Tipo.MOVEL else Profissional
    recurso = modelo.objects.para(membro).get(uuid=recurso_uuid)
    try:
        return remanejar(
            agendamento,
            recurso,
            ator_user=membro.user,
            ator_tipo=AtorTipo.FORNECEDOR,
            origem=Origem.FORNECEDOR,
        )
    except (RemanejoInvalido, HorarioOcupado) as erro:
        raise AcaoRecusada(str(erro)) from None


def recursos_livres(cartao, cartoes, recursos, dirigindo=None):
    """Os recursos que o menu *"…"* oferece (F5): ativos, de atendimento, outros
    que o atual, sem atendimento ativo que se sobreponha ao bloco — o mesmo
    critério `[)` da constraint. Em memória, sobre os cartões da agenda; quem
    decide de verdade é o banco, no remanejo (§10.2).

    `dirigindo`: profissional → janelas das viagens do taxi dog em que ele é o
    motorista (G134). Quem atende e dirige não é livre durante a viagem — a
    mesma regra do trigger `motorista_sem_banho_no_horario`."""
    agendamento = cartao.agendamento
    if agendamento.status not in (StatusAgendamento.AGENDADO, StatusAgendamento.EM_ANDAMENTO):
        return []
    ocupados = {
        outro.recurso.pk
        for outro in cartoes
        if outro.agendamento.pk != agendamento.pk
        and outro.agendamento.status in STATUS_ATIVOS
        and outro.inicio < agendamento.fim
        and outro.fim > agendamento.inicio
    }
    livres = []
    for recurso in recursos:
        ativo = recurso.ativa if isinstance(recurso, Van) else (
            recurso.ativo and recurso.atende
        )
        dirige_agora = any(
            de < agendamento.fim and ate > agendamento.inicio for de, ate in (dirigindo or {}).get(recurso.pk, ())
        )
        if ativo and recurso.pk != cartao.recurso.pk and recurso.pk not in ocupados and not dirige_agora:
            livres.append(recurso)
    return livres
