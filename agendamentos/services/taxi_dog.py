"""Taxi dog — a conta da capacidade e o registro da tentativa de contato (T-029).

Sem HTTP (§4.1): a montagem das viagens (T-030), a tela do motorista (T-031) e
a busca não realizada (T-032) chamam daqui.

**A capacidade conta pets** (`multiplos-pets.md` §3.2): um tutor com três
cachorros ocupa três lugares. A parada é de um agendamento — um pet —, mas o
mesmo agendamento pode ter duas paradas na mesma viagem (a nova tentativa da
volta, `taxi-dog.html` X7). Por isso a conta é de agendamentos **distintos**,
nunca de paradas nem de endereços. Pet cancelado, expirado ou que não
compareceu não ocupa lugar (`multiplos-pets.md` §5: *"a viagem ocupa um lugar a
menos"*).

O que fazer quando não cabe — bloquear ou alertar na montagem — é da T-030
(§3.5.4.1: o sistema calcula, não compõe). Aqui fica só o número.
"""

from django.core.exceptions import ValidationError
from django.db import transaction

from agendamentos.models import StatusAgendamento
from agendamentos.models.taxi_dog import ParadaTaxiDog, ResultadoContato, TentativaContato, ViagemTaxiDog
from nucleo.tempo import agora

STATUS_FORA_DA_VIAGEM = [
    StatusAgendamento.CANCELADO,
    StatusAgendamento.EXPIRADO,
    StatusAgendamento.NAO_COMPARECEU,
]


def criar_viagem(**campos):
    """A única porta de criação: o `full_clean` confere o que o banco não vê
    numa linha só — veículo e motorista do MESMO pet shop, motorista que
    DIRIGE, só Pet Shop (`docs/arch/seguranca-lgpd.md` §16.1). Sobreposição de
    motorista ou veículo quem recusa é o banco (§10.2)."""
    viagem = ViagemTaxiDog(**campos)
    viagem.full_clean(validate_constraints=False)
    viagem.save()
    return viagem


def incluir_parada(viagem, agendamento, **campos):
    """Um pet na viagem — de uma reserva com taxi dog, do mesmo pet shop."""
    parada = ParadaTaxiDog(viagem=viagem, agendamento=agendamento, **campos)
    parada.full_clean(validate_constraints=False)
    parada.save()
    return parada


def pets_na_viagem(viagem):
    """Quantos pets a viagem leva — agendamentos distintos, não paradas."""
    return (
        viagem.paradas.exclude(agendamento__status__in=STATUS_FORA_DA_VIAGEM)
        .values("agendamento_id")
        .distinct()
        .count()
    )


def lugares_livres(viagem):
    """Capacidade do veículo menos os pets. Negativo quer dizer que passou —
    o número que a montagem mostra (§4.20), sem arredondar para zero."""
    return viagem.veiculo.capacidade_pets - pets_na_viagem(viagem)


def registrar_tentativa_contato(parada, *, por=None):
    """O pet shop ligou para o tutor — a prova nasce no toque em *"Ligar"*,
    com o horário do servidor, nunca um horário digitado (G63)."""
    return TentativaContato.objects.create(parada=parada, ligou_em=agora(), registrada_por=por)


def responder_tentativa_contato(tentativa, resultado):
    """A resposta à *"Conseguiu falar?"*, com o horário dela. Uma vez só: a
    prova não é reescrita — ligar de novo é outra tentativa."""
    if resultado not in ResultadoContato.values:
        raise ValidationError({"resultado": "Resposta desconhecida."})
    with transaction.atomic():
        travada = TentativaContato.objects.select_for_update().get(pk=tentativa.pk)
        if travada.resultado is not None:
            raise ValidationError({"resultado": "Esta ligação já tem resposta."})
        travada.resultado = resultado
        travada.resultado_em = agora()
        travada.save(update_fields=["resultado", "resultado_em", "atualizado_em"])
    return travada
