"""Tirar uma função de quem já tem compromisso — G134, T-091.

Com as funções não exclusivas (`docs/arch/modelagem-dados.md` §3.2), tirar
*"atende"* ou *"dirige"* de alguém é uma mudança como desativar a pessoa: se ela
tem banho ou viagem do taxi dog ainda por terminar, quem fica sem atendimento é
o cliente. A regra é a mesma da van (`conferir_desativacao_van`, §3.5.5.9) e da
pessoa removida (`docs/arch/telas.md` §17.11.19 item 28): **recusa, e diz o que
resolver antes** — passar o banho para outra pessoa na agenda do dia, ou trocar
o motorista da viagem. Não remaneja sozinho: a agenda é do dono (§4.21).

"Por terminar" é `fim > agora()`, como na van: inclui o que está em andamento.

Concorrência: trava o `Profissional` (`FOR UPDATE`) — a mesma linha que a
reserva do fixo, o remanejo, a remarcação e a montagem da viagem travam antes
de gravar (§10.9, G134). Quem chega depois espera, e enxerga o que este gravou.

Sem HTTP (§4.1): o Admin chama `conferir_mudanca_de_funcao` no form (a mensagem
no campo, sem 500) e a seção *"Equipe"* (T-076) chamará `salvar_profissional`.
"""

from django.core.exceptions import ValidationError
from django.db import transaction

from agendamentos.models import STATUS_ATIVOS, Agendamento
from agendamentos.models.taxi_dog import ViagemTaxiDog
from fornecedores.models import Profissional
from nucleo.tempo import agora, fuso_parede, hora_parede


def _quando(instante):
    return f"{instante.astimezone(fuso_parede()):%d/%m} às {hora_parede(instante)}"


def conferir_mudanca_de_funcao(profissional):
    """Sem salvar: trava a linha e confere o que muda entre ela (o banco) e
    `profissional` (a instância com os valores novos). Pessoa nova não tem o que
    conferir. Levanta `ValidationError` com o campo que não pode mudar."""
    if profissional.pk is None:
        return
    atual = Profissional.objects.select_for_update().get(pk=profissional.pk)
    deixa_de_atender = atual.ativo and atual.atende and not (profissional.ativo and profissional.atende)
    deixa_de_dirigir = atual.ativo and atual.dirige and not (profissional.ativo and profissional.dirige)
    momento = agora()
    erros = {}
    if deixa_de_atender:
        banho = (
            Agendamento.objects.filter(profissional_id=atual.pk, status__in=STATUS_ATIVOS, fim__gt=momento)
            .order_by("inicio", "id")
            .first()
        )
        if banho is not None:
            campo = "atende" if profissional.ativo else "ativo"
            erros[campo] = (
                f"{atual.nome} tem banho marcado em {_quando(banho.inicio)}. "
                "Passe os banhos para outra pessoa na agenda do dia antes."
            )
    if deixa_de_dirigir:
        viagem = (
            ViagemTaxiDog.objects.filter(motorista_id=atual.pk, janela_fim__gt=momento)
            .order_by("janela_inicio", "id")
            .first()
        )
        if viagem is not None:
            campo = "dirige" if profissional.ativo else "ativo"
            mensagem = (
                f"{atual.nome} é motorista do taxi dog em {_quando(viagem.janela_inicio)}. "
                "Troque o motorista da viagem antes."
            )
            erros[campo] = f"{erros[campo]} {mensagem}" if campo in erros else mensagem
    if erros:
        raise ValidationError(erros)


@transaction.atomic
def salvar_profissional(profissional):
    """Criação e edição da pessoa: o CHECK de "pelo menos uma função" é do
    banco, e o `full_clean` o devolve como mensagem; o que lê outra tabela é
    `conferir_mudanca_de_funcao`, sob a trava."""
    profissional.full_clean()
    conferir_mudanca_de_funcao(profissional)
    profissional.save()
    return profissional
