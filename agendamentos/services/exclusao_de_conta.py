"""Excluir a conta do tutor — **anonimiza, não apaga** (T-042, `docs/arch/seguranca-lgpd.md`
§16.4 e §16.4.1; telas em `conta-tutor.html` 22–28 e `conta-tutor-tablet-desktop.html` K20, K21).

A LGPD dá direito à eliminação, e o registro da transação precisa ficar: `Reserva`,
`Agendamento` e os eventos **permanecem**, com o tutor anonimizado. O que sai:

- **nome, e-mail e celular** — o `Usuario` fica sem nome e sem e-mail, com um nome de
  usuário neutro, senha inutilizável e inativo; o `PerfilCliente` fica com `telefone=""`
  (a unicidade do celular é parcial desde esta tarefa, A31);
- **os endereços salvos** — apagados (a reserva guarda a própria cópia, §3.6.10);
- **o endereço de cada reserva** — os seis campos do snapshot a NULL, juntos, porque o
  CHECK `reserva_endereco_inteiro_ou_nenhum` não aceita meio endereço, e a marca
  `endereco_bairro_escolhido_pelo_tutor` de volta a `False` (T-062);
- **as observações** — `Agendamento.observacao_atendimento` (A13), e o problema de saúde e
  as observações permanentes do pet;
- **o que o tutor escreveu ao pet shop** — o comentário da avaliação vai a vazio, e o texto
  da contestação do não comparecimento vira `TEXTO_DA_CONTESTACAO_EXCLUIDA`, porque o banco
  exige texto (CHECK `contestacao_com_texto`). A nota, o estado e a decisão da equipe ficam
  (Dúvida 1 da T-042, decisão da Thábata, 14/12/2026). O registro técnico e o peso
  aferido são do pet shop e ficam;
- **os pets sem atendimento** — apagados. O pet que tem atendimento não pode sair
  (`Agendamento.pet` é `PROTECT`): fica com o pet shop, sem os textos livres.

**Só exclui conta sem reserva futura ativa** (§16.4.1 item 3): um pet ainda por atender,
`AGENDADO` ou `AGUARDANDO_PAGAMENTO` com o Pix no prazo, com o horário combinado por vir —
o mesmo corte de *"reserva futura"* da T-063 (`inicio > agora`). A recusa lista cada
reserva com a saída dela.

**Nem no dia de um atendimento** (§16.4.1 item 3; `/code-review` da E4, A94 — decisões
da Thábata, 14/12/2026): a anonimização zera o endereço de toda reserva, e o endereço e o
celular ainda servem para devolver o pet. O sistema não sabe quando o pet volta para casa
(sem *"Chegou"* o tutor pode entregá-lo minutos depois; concluído no balcão, pode não ter
buscado ainda), então **todo atendimento de hoje impede, até a meia-noite**: o horário
combinado já começou ou passou e o pet não foi cancelado, não expirou nem deixou de
comparecer (`AGENDADO`, `EM_ANDAMENTO`, `CONCLUIDO`; o `AGENDADO` com *"Chegou"* antes do
horário também). E o pet **buscado pelo taxi dog** (*"Com o pet"*, a `saida_real` da
parada de ida) e **ainda não entregue** (sem a `saida_real` de uma parada de volta, o
*"Entregue"*) impede qualquer que seja o status — cancelado depois da busca, ele ainda
está com o pet shop. O corte é o dia de parede do horário combinado: o pet esquecido
depois da meia-noite é do G142, e não prende a conta para sempre. Na recusa, essa
reserva não se cancela — a tela leva ao agendamento.

**Nem com Pix a devolver** (§16.4.1 item 3; T-097, A103 — decisão da Thábata,
19/12/2026): enquanto um pet shop tiver uma linha no cartão *"Devolver pelo Pix"* para uma
reserva do tutor, dentro do prazo, a conta fica — sem o nome e o celular, o dono não tem
para quem devolver. As linhas são as do próprio cartão
(`devolucao_pix.pendentes_do_tutor`): fechar o dia, cancelamento, não comparecimento e
contestação aceita. Libera no *"Devolvi o Pix"* ou no fim do prazo.

**Nem com o Pix ainda sem decisão** (decisão da Thábata, 23/12/2026): a contestação que a
equipe não respondeu, e o dia fechado em que o tutor ainda pode escolher outro horário. Os
dois podem virar devolução depois, quando o dono já não teria o contato.

**Conta da equipe não se exclui por aqui:** quem também é `Membro` de um pet shop, ou da
equipe da plataforma, usa o mesmo `Usuario` para entrar no painel, e anonimizá-lo tiraria
esse acesso junto.

O e-mail *"Sua conta foi excluída"* vai ao endereço lido ANTES da anonimização e sai
**depois do commit** (`transaction.on_commit`, como os avisos do cadastro): uma exclusão
que volta atrás no meio não manda e-mail dizendo que excluiu.

Ordem de lock (`docs/arch/concorrencia-agenda.md` §10.9): **Pet → PerfilCliente →
Reserva → Agendamento**. Os pets do tutor vêm primeiro, por pk — o topo da cadeia da
reserva (`reserva._travar_pets`): a reserva concorrente com estes pets já comitou (e
a conferência a vê) ou espera esta transação terminar — e, depois de esperar, relê a
conta e recusa a que foi excluída (`criar_reserva`).
"""

import dataclasses
import datetime

from django.contrib.auth import get_user_model
from django.db import transaction
from django.db.models import Exists, OuterRef, Q
from django.template.loader import render_to_string

from agendamentos.models import (
    Agendamento,
    Avaliacao,
    ContestacaoNaoComparecimento,
    ParadaTaxiDog,
    Reserva,
    ReservaFechada,
    SentidoViagem,
    StatusAgendamento,
)
from agendamentos.services.agenda_do_dia import pix_no_prazo
from agendamentos.services.devolucao_pix import pendentes_do_tutor
from agendamentos.services.fechamento import ainda_pode_remarcar, devolucoes
from agendamentos.services.minhas_reservas import ReservaDoTutor, reserva_do_tutor
from contas.models import Endereco, Membro, PerfilCliente
from nucleo.email import enviar_email
from nucleo.marca import marca
from nucleo.tempo import agora, fuso_parede, hoje_parede, instante_local
from pets.models import Pet

# O pet ainda não começou: `EM_ANDAMENTO` já é o atendimento acontecendo, e o horário
# combinado dele passou — o corte de "futura" o deixa de fora, como na T-063.
_ATIVOS = (StatusAgendamento.AGUARDANDO_PAGAMENTO, StatusAgendamento.AGENDADO)

# Os seis campos do snapshot do endereço — sempre juntos (§16.4).
CAMPOS_DO_ENDERECO_DA_RESERVA = (
    "endereco_cep",
    "endereco_logradouro",
    "endereco_numero",
    "endereco_complemento",
    "endereco_bairro_texto",
    "endereco_regiao",
)

ASSUNTO_CONTA_EXCLUIDA = "Sua conta foi excluída"

# O que fica no lugar do texto da contestação: o CHECK `contestacao_com_texto` não aceita
# vazio, e o que o tutor escreveu pode ter nome, endereço ou celular (T-042, Dúvida 1).
TEXTO_DA_CONTESTACAO_EXCLUIDA = "Texto apagado: o tutor excluiu a conta."


class SenhaIncorreta(Exception):
    """A senha digitada não confere — nada foi excluído."""


class ContaDaEquipe(Exception):
    """O mesmo login entra num pet shop ou na equipe da plataforma — nada foi excluído."""


class ContaComPendencia(Exception):
    """Há reserva futura ativa, atendimento de hoje, ou Pix a devolver ou sem decisão
    (§16.4.1 item 3) — nada foi excluído. `impedimentos` é o que a tela mostra (`o_que_impede`)."""

    def __init__(self, impedimentos):
        super().__init__("Há reserva ativa ou Pix a devolver.")
        self.impedimentos = impedimentos


def conta_da_equipe(usuario):
    """O login também é de um pet shop (`Membro`) ou da equipe da plataforma."""
    return usuario.is_staff or usuario.is_superuser or Membro.objects.filter(user=usuario).exists()


@dataclasses.dataclass(frozen=True, slots=True)
class ReservaQueImpede:
    """Uma linha da recusa: a reserva como o tutor a lê em Meus agendamentos, e se ela
    tem atendimento de hoje — essa não se cancela, espera a meia-noite."""

    detalhe: ReservaDoTutor
    de_hoje: bool

    @property
    def reserva(self):
        return self.detalhe.reserva


def _atendimentos_de_hoje(cliente, momento):
    """Os agendamentos do tutor que prendem a conta até a meia-noite (A94): no dia de
    parede do horário combinado, o atendimento que já começou ou passou (ou com *"Chegou"*
    antes do horário), e o pet buscado pelo taxi dog e ainda não entregue."""
    hoje = momento.astimezone(fuso_parede()).date()
    buscado = ParadaTaxiDog.objects.filter(
        agendamento=OuterRef("pk"), viagem__sentido=SentidoViagem.IDA, saida_real__isnull=False
    )
    entregue = ParadaTaxiDog.objects.filter(
        agendamento=OuterRef("pk"), viagem__sentido=SentidoViagem.VOLTA, saida_real__isnull=False
    )
    return Agendamento.objects.filter(
        Q(status__in=(StatusAgendamento.EM_ANDAMENTO, StatusAgendamento.CONCLUIDO))
        | Q(status=StatusAgendamento.AGENDADO, inicio__lte=momento)
        | Q(status=StatusAgendamento.AGENDADO, chegada_real__isnull=False)
        | (Exists(buscado) & ~Exists(entregue)),
        reserva__cliente=cliente,
        inicio__gte=instante_local(hoje, datetime.time.min),
        inicio__lt=instante_local(hoje + datetime.timedelta(days=1), datetime.time.min),
    )


def reservas_que_impedem(cliente, momento=None):
    """As reservas com atendimento de hoje ou com algum pet ainda por atender, da mais
    perto à mais longe, como o tutor as lê em Meus agendamentos (`ReservaQueImpede`).
    Aguardando Pix com o prazo vencido já é *"expirada"* para o tutor (T-067) e não
    impede. Só lê."""
    momento = momento or agora()
    de_hoje = list(_atendimentos_de_hoje(cliente, momento).select_related("reserva"))
    futuros = Agendamento.objects.filter(
        reserva__cliente=cliente, status__in=_ATIVOS, inicio__gt=momento
    ).select_related("reserva")
    reservas_de_hoje = {a.reserva_id for a in de_hoje}
    vistas = {}
    for agendamento in sorted([*de_hoje, *futuros], key=lambda a: (a.inicio, a.pk)):
        reserva = agendamento.reserva
        if reserva.uuid in vistas:
            continue
        if reserva.pk not in reservas_de_hoje and (
            agendamento.status == StatusAgendamento.AGUARDANDO_PAGAMENTO and not pix_no_prazo(reserva, momento)
        ):
            continue
        vistas[reserva.uuid] = reserva.pk in reservas_de_hoje
    linhas = []
    for uuid, hoje in vistas.items():
        detalhe = reserva_do_tutor(cliente, uuid)
        if detalhe is not None:
            linhas.append(ReservaQueImpede(detalhe=detalhe, de_hoje=hoje))
    return linhas


@dataclasses.dataclass(frozen=True, slots=True)
class Impedimentos:
    """O que segura a exclusão: as reservas (`ReservaQueImpede`), as contestações abertas
    (`ContestacaoNaoComparecimento`), as reservas fechadas à espera do tutor
    (`fechamento.Devolucao`) e os Pix a devolver (`devolucao_pix.Linha`). Falso quando
    nada impede."""

    reservas: list = dataclasses.field(default_factory=list)
    contestacoes: list = dataclasses.field(default_factory=list)
    fechadas: list = dataclasses.field(default_factory=list)
    devolucoes: list = dataclasses.field(default_factory=list)

    def __bool__(self):
        return bool(self.reservas or self.contestacoes or self.fechadas or self.devolucoes)


def _contestacoes_abertas(cliente):
    return list(
        ContestacaoNaoComparecimento.objects.filter(
            agendamento__reserva__cliente=cliente, estado=ContestacaoNaoComparecimento.Estado.ABERTA
        )
        .select_related("agendamento__pet", "agendamento__reserva__fornecedor")
        .order_by("criado_em", "id")
    )


def _fechadas_a_escolher(cliente):
    """O dia fechado, com o Pix pago, em que o tutor ainda pode escolher outro horário.
    Passado o prazo de remarcar, a reserva já é linha do cartão (`pendentes_do_tutor`)."""
    consulta = ReservaFechada.objects.filter(
        reserva__cliente=cliente, pago=True, desfecho=ReservaFechada.Desfecho.AGUARDANDO
    ).select_related("fechamento", "reserva__fornecedor", "reserva__cliente__user")
    momento = agora()
    escolher = [rf for rf in consulta if ainda_pode_remarcar(rf, momento)]
    return sorted(devolucoes(escolher), key=lambda x: (x.rf.fechamento.remarcar_ate, x.rf.pk))


def o_que_impede(cliente):
    """A conferência inteira do §16.4.1 item 3. Só lê.

    **A ordem importa:** o pet shop e a equipe não esperam a trava da exclusão, e cada
    consulta vê o que já comitou. Lê-se na ordem em que um fato vira o outro — a reserva
    ativa, o Pix sem decisão, a devolução certa —, e quem mudou entre duas leituras
    aparece na seguinte. Na ordem inversa, passaria por entre elas."""
    reservas = reservas_que_impedem(cliente)
    contestacoes = _contestacoes_abertas(cliente)
    fechadas = _fechadas_a_escolher(cliente)
    return Impedimentos(
        reservas=reservas, contestacoes=contestacoes, fechadas=fechadas, devolucoes=pendentes_do_tutor(cliente)
    )


def excluir_conta(cliente, senha):
    """Confere a senha, recusa a conta da equipe e a que tem reserva futura ativa,
    atendimento de hoje, ou Pix a devolver ou sem decisão, e anonimiza — numa transação. Levanta `SenhaIncorreta`, `ContaDaEquipe` ou
    `ContaComPendencia` sem escrever nada. Quem chama tira a pessoa da conta."""
    usuario = cliente.user
    if not usuario.check_password(senha):
        raise SenhaIncorreta
    if conta_da_equipe(usuario):
        raise ContaDaEquipe
    with transaction.atomic():
        list(Pet.objects.select_for_update().filter(cliente_id=cliente.pk).order_by("pk").values_list("pk", flat=True))
        PerfilCliente.objects.select_for_update().get(pk=cliente.pk)
        if impedem := o_que_impede(cliente):
            raise ContaComPendencia(impedem)
        email = usuario.email
        _anonimizar(cliente)
        if email:
            # `robust`: o aviso que falha depois do commit não derruba a tela de quem
            # acabou de excluir (a conta já foi; a pessoa ainda precisa sair dela).
            transaction.on_commit(lambda: _avisar(email), robust=True)


def _anonimizar(cliente):
    Reserva.objects.filter(cliente_id=cliente.pk).update(
        **dict.fromkeys(CAMPOS_DO_ENDERECO_DA_RESERVA), endereco_bairro_escolhido_pelo_tutor=False
    )
    Agendamento.objects.filter(reserva__cliente_id=cliente.pk).exclude(observacao_atendimento="").update(
        observacao_atendimento=""
    )
    Avaliacao.objects.filter(agendamento__reserva__cliente_id=cliente.pk).exclude(comentario="").update(
        comentario=""
    )
    ContestacaoNaoComparecimento.objects.filter(agendamento__reserva__cliente_id=cliente.pk).update(
        texto=TEXTO_DA_CONTESTACAO_EXCLUIDA
    )
    pets = Pet.objects.filter(cliente_id=cliente.pk)
    com_atendimento = Exists(Agendamento.objects.filter(pet_id=OuterRef("pk")))
    pets.filter(~com_atendimento).delete()
    pets.update(problema_saude="", observacoes_permanentes="")
    Endereco.objects.filter(cliente_id=cliente.pk).delete()
    PerfilCliente.objects.filter(pk=cliente.pk).update(telefone="")

    usuario = get_user_model().objects.get(pk=cliente.user_id)
    usuario.first_name = ""
    usuario.last_name = ""
    usuario.email = ""
    # O nome de usuário do tutor pode ser o e-mail ou o celular (logins de demonstração):
    # sai também. Único pelo `uuid` público, nunca pela PK (§4.2).
    usuario.username = f"conta-excluida-{usuario.uuid.hex}"
    usuario.is_active = False
    # Senha inutilizável: o hash muda, e toda sessão aberta da conta cai junto
    # (`get_session_auth_hash`).
    usuario.set_unusable_password()
    usuario.save()


def _avisar(email):
    """*"Sua conta foi excluída"* (`notificacoes.md` §10.1, `conta-tutor.html` 28). Sem
    prometer recuperação. O `enviar_email` nunca levanta: a falha vira alerta."""
    dados = {"BRAND": marca(), "data": hoje_parede()}
    enviar_email(
        ASSUNTO_CONTA_EXCLUIDA,
        render_to_string("contas/email_conta_excluida.txt", dados),
        email,
        html=render_to_string("contas/email_conta_excluida.html", dados),
    )
