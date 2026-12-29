import datetime

from django.utils import timezone


def agora():
    """Fonte única do relógio do sistema (§4.3).

    Nenhum módulo do projeto chama `timezone.now()` nem `datetime.now()`
    direto — tudo passa por `nucleo.tempo.agora()`. As cinco regras que
    comparam o relógio (antecedência mínima de 30 min, tolerância de chegada
    de 15 min, expiração de pagamento de 20 min, deslize de fila de 20 min,
    atraso de fornecedor de 1h30) se congelam juntas num teste que faz
    `monkeypatch` só aqui, em vez de precisar congelar cada uma na mão.
    """
    return timezone.now()


def fuso_parede():
    """Fuso do horário de PAREDE (§4.3): a hora que o fornecedor declara
    ("abro às 9h") e a que o cliente lê. Um lugar só, como `agora()` — se um
    dia houver fornecedor fora do fuso do piloto, muda aqui. Hoje é o
    `TIME_ZONE` dos settings (America/Sao_Paulo, decisão de 16/09/2026); o
    banco continua em UTC, o Django fixa a conexão nele com `USE_TZ=True`.
    """
    return timezone.get_default_timezone()


def hoje_parede():
    """A data de HOJE em hora de parede (§4.3). `agora()` é sempre UTC-aware,
    então `.date()` direto devolve o dia de Greenwich — das 21h daqui em diante
    já é amanhã lá, e a conta sai um dia à frente. Nasceu privado em
    `agendamentos.services.parada_movel` (E2.3) e veio para cá quando `pets`
    precisou do mesmo dia."""
    return agora().astimezone(fuso_parede()).date()


def instante_local(data, hora):
    """Hora de PAREDE numa data local → instante em UTC (§4.3). É o passo que a
    `RegraDisponibilidade` e a `ParadaMovel` dão no fim do cálculo — a hora
    declarada vive no fuso de parede, o banco e as comparações vivem em UTC.
    """
    return datetime.datetime.combine(data, hora, tzinfo=fuso_parede()).astimezone(datetime.UTC)


def hora_parede(instante):
    """O caminho inverso, para MENSAGEM: instante (UTC) → "15h" · "15h30", em
    hora de parede, como o dono e o cliente leem (§4.3). Nasceu em
    `agendamentos.services.parada_movel` (E2.3) e veio para cá quando a reserva
    (E2.4) precisou do mesmo texto."""
    local = instante.astimezone(fuso_parede())
    return f"{local.hour}h" if local.minute == 0 else f"{local.hour}h{local.minute:02d}"


# O maior tempo em minutos que as colunas `smallint` guardam (a célula do catálogo e a
# linha do atendimento). É limite técnico, não regra de negócio (§4.12): existe para a
# recusa sair do serviço com o nome do campo, e não do banco como erro 500 (G124 (b)).
MINUTOS_MAXIMO = 32767


def mensagem_minutos_demais(rotulo):
    return f"{rotulo}: o tempo cabe em até {MINUTOS_MAXIMO} minutos."
