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

from django.contrib.auth import get_user_model
from django.db import transaction
from django.db.models import Exists, OuterRef
from django.template.loader import render_to_string

from agendamentos.models import Agendamento, Avaliacao, ContestacaoNaoComparecimento, Reserva, StatusAgendamento
from agendamentos.services.agenda_do_dia import pix_no_prazo
from agendamentos.services.minhas_reservas import reserva_do_tutor
from contas.models import Endereco, Membro, PerfilCliente
from nucleo.email import enviar_email
from nucleo.marca import marca
from nucleo.tempo import agora, hoje_parede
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


class ContaComReservaAtiva(Exception):
    """Há reserva futura ativa (§16.4.1 item 3) — nada foi excluído. `reservas` é a
    lista que a tela mostra, como `reservas_que_impedem` devolve."""

    def __init__(self, reservas):
        super().__init__("Há reserva futura ativa.")
        self.reservas = reservas


def conta_da_equipe(usuario):
    """O login também é de um pet shop (`Membro`) ou da equipe da plataforma."""
    return usuario.is_staff or usuario.is_superuser or Membro.objects.filter(user=usuario).exists()


def reservas_que_impedem(cliente, momento=None):
    """As reservas com algum pet ainda por atender, da mais perto à mais longe, como o
    tutor as lê em Meus agendamentos (`ReservaDoTutor`). Aguardando Pix com o prazo
    vencido já é *"expirada"* para o tutor (T-067) e não impede. Só lê."""
    momento = momento or agora()
    candidatos = (
        Agendamento.objects.filter(reserva__cliente=cliente, status__in=_ATIVOS, inicio__gt=momento)
        .select_related("reserva")
        .order_by("inicio", "id")
    )
    vistas = []
    for agendamento in candidatos:
        reserva = agendamento.reserva
        if reserva.uuid in vistas:
            continue
        if agendamento.status == StatusAgendamento.AGUARDANDO_PAGAMENTO and not pix_no_prazo(reserva, momento):
            continue
        vistas.append(reserva.uuid)
    return [r for r in (reserva_do_tutor(cliente, uuid) for uuid in vistas) if r is not None]


def excluir_conta(cliente, senha):
    """Confere a senha, recusa a conta da equipe e a que tem reserva futura ativa, e
    anonimiza — numa transação. Levanta `SenhaIncorreta`, `ContaDaEquipe` ou
    `ContaComReservaAtiva` sem escrever nada. Quem chama tira a pessoa da conta."""
    usuario = cliente.user
    if not usuario.check_password(senha):
        raise SenhaIncorreta
    if conta_da_equipe(usuario):
        raise ContaDaEquipe
    with transaction.atomic():
        list(Pet.objects.select_for_update().filter(cliente_id=cliente.pk).order_by("pk").values_list("pk", flat=True))
        PerfilCliente.objects.select_for_update().get(pk=cliente.pk)
        if impedem := reservas_que_impedem(cliente):
            raise ContaComReservaAtiva(impedem)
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
