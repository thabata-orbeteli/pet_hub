"""T-029 — `ViagemTaxiDog`, `ParadaTaxiDog` e a tentativa de contato (§3.5.4,
`docs/arch/concorrencia-agenda.md` §10.2, G34, G63).

- **Motorista e veículo** não estão em duas viagens sobrepostas: quem recusa é o
  banco (exclusion constraint), com a borda '[)' — viagem que começa quando a
  outra termina passa. As duas são NOT DEFERRABLE (skill `migration-segura`):
  rejeitam no INSERT, não no COMMIT.
- **A capacidade conta pets** — agendamentos distintos, não paradas nem
  endereços (`multiplos-pets.md` §3.2).
- **A tentativa de contato fica gravada**, com o horário do servidor e a
  resposta com o horário dela — é prova do G63 (`cancelamentos.md` §4.4).

Relógio em 16/09/2026 (quarta) às 9h de parede.
"""

import datetime

import pytest
from django.core.exceptions import ValidationError
from django.db import connection
from psycopg.errors import CheckViolation, ExclusionViolation

from agendamentos.models import (
    ParadaTaxiDog,
    Reserva,
    ResultadoContato,
    SentidoViagem,
    StatusAgendamento,
    TentativaContato,
    ViagemTaxiDog,
)
from agendamentos.services.taxi_dog import (
    criar_viagem,
    incluir_parada,
    lugares_livres,
    pets_na_viagem,
    registrar_tentativa_contato,
    responder_tentativa_contato,
    validar_parada,
    validar_viagem,
)
from fornecedores.models import Profissional, Veiculo
from nucleo.tempo import instante_local
from pets.models import Raca
from pets.services import criar_pet
from tests.apoio_agenda import AGORA, criar_agendamento, deve_falhar_com

DIA = datetime.date(2026, 9, 21)


def as_(hora, minuto=0):
    return instante_local(DIA, datetime.time(hora, minuto))


@pytest.fixture
def taxi(agenda):
    """O Pet Shop A com um segundo veículo, dois motoristas, e uma reserva com
    taxi dog de dois pets (Thor e Mel), cada um com o seu agendamento."""
    a = agenda
    mel = criar_pet(
        cliente=a.cliente,
        nome="Mel",
        especie="CAO",
        raca=Raca.objects.get(nome="Labrador Retriever", especie="CAO"),
        peso_kg="20.00",
        data_nascimento=datetime.date(2021, 1, 1),
    )
    reserva = Reserva.objects.create(
        fornecedor=a.fornecedor_a_fixo, cliente=a.cliente, taxi_dog=True, taxi_dog_valor_centavos=0
    )
    thor_ag = criar_agendamento(a, as_(14), as_(15), reserva=reserva, profissional=a.profissional_a)
    mel_ag = criar_agendamento(a, as_(14), as_(15), reserva=reserva, pet=mel, profissional=a.profissional_a2)
    return {
        "agenda": a,
        "reserva": reserva,
        "thor": thor_ag,
        "mel": mel_ag,
        "veiculo2": Veiculo.objects.create(
            fornecedor=a.fornecedor_a_fixo, apelido="Kombi", placa="AAA2A22", capacidade_pets=4
        ),
        "jorge": Profissional.objects.create(
            fornecedor=a.fornecedor_a_fixo, nome="Jorge", funcao=Profissional.Funcao.DIRIGE
        ),
        "denis": Profissional.objects.create(
            fornecedor=a.fornecedor_a_fixo, nome="Dênis", funcao=Profissional.Funcao.DIRIGE
        ),
    }


def viagem(taxi, inicio, fim, *, veiculo=None, motorista=None, **campos):
    campos.setdefault("sentido", SentidoViagem.IDA)
    return ViagemTaxiDog.objects.create(
        fornecedor=taxi["agenda"].fornecedor_a_fixo,
        veiculo=veiculo or taxi["agenda"].veiculo_a,
        motorista=motorista or taxi["jorge"],
        data=DIA,
        janela_inicio=inicio,
        janela_fim=fim,
        **campos,
    )


def parada(v, agendamento, ordem=1, **campos):
    campos.setdefault("janela_inicio", v.janela_inicio)
    campos.setdefault("janela_fim", v.janela_inicio + datetime.timedelta(minutes=10))
    return ParadaTaxiDog.objects.create(viagem=v, agendamento=agendamento, ordem=ordem, **campos)


# ─── O banco recusa motorista e veículo em dois lugares ───


@pytest.mark.django_db
def test_motorista_em_duas_viagens_sobrepostas_e_recusado_pelo_banco(taxi):
    viagem(taxi, as_(13), as_(14))
    with deve_falhar_com(ExclusionViolation, "motorista_sem_sobreposicao"):
        viagem(taxi, as_(13, 30), as_(14, 30), veiculo=taxi["veiculo2"])


@pytest.mark.django_db
def test_veiculo_em_duas_viagens_sobrepostas_e_recusado_pelo_banco(taxi):
    viagem(taxi, as_(13), as_(14))
    with deve_falhar_com(ExclusionViolation, "veiculo_sem_sobreposicao"):
        viagem(taxi, as_(13, 30), as_(14, 30), motorista=taxi["denis"])


@pytest.mark.django_db
def test_controle_outro_motorista_e_outro_veiculo_no_mesmo_horario_passam(taxi):
    """Controle: a trava é por recurso, não pelo horário do pet shop."""
    viagem(taxi, as_(13), as_(14))
    viagem(taxi, as_(13), as_(14), veiculo=taxi["veiculo2"], motorista=taxi["denis"])
    assert ViagemTaxiDog.objects.count() == 2


@pytest.mark.django_db
def test_controle_viagem_que_comeca_quando_a_outra_termina_passa(taxi):
    """Borda '[)', a mesma da agenda (§10.2): 13h–14h e 14h–15h não se tocam."""
    viagem(taxi, as_(13), as_(14))
    viagem(taxi, as_(14), as_(15), sentido=SentidoViagem.VOLTA)
    assert ViagemTaxiDog.objects.count() == 2


@pytest.mark.django_db
def test_as_duas_travas_rejeitam_no_insert_e_nao_no_commit():
    """NOT DEFERRABLE (skill `migration-segura`): não há remanejo de motorista
    nem de veículo, e adiada a colisão só apareceria no COMMIT. É também por
    isso que os testes acima pegam o erro sem `SET CONSTRAINTS … IMMEDIATE`:
    num teste `django_db` nada comita, e uma trava adiada passaria calada."""
    with connection.cursor() as cursor:
        cursor.execute(
            "SELECT conname, condeferrable FROM pg_constraint WHERE conname IN "
            "('motorista_sem_sobreposicao', 'veiculo_sem_sobreposicao') ORDER BY conname"
        )
        assert cursor.fetchall() == [("motorista_sem_sobreposicao", False), ("veiculo_sem_sobreposicao", False)]


@pytest.mark.django_db
def test_janela_ao_contrario_e_recusada_pelo_banco(taxi):
    with deve_falhar_com(CheckViolation, "viagem_taxi_dog_fim_depois_inicio"):
        viagem(taxi, as_(14), as_(13))


@pytest.mark.django_db
def test_saida_sem_chegada_e_recusada_pelo_banco(taxi):
    v = viagem(taxi, as_(13), as_(14))
    with deve_falhar_com(CheckViolation, "parada_taxi_dog_saida_depois_chegada"):
        parada(v, taxi["thor"], saida_real=as_(13, 5))
    with deve_falhar_com(CheckViolation, "parada_taxi_dog_saida_depois_chegada"):
        parada(v, taxi["thor"], chegada_real=as_(13, 10), saida_real=as_(13, 5))
    feita = parada(v, taxi["thor"], chegada_real=as_(13, 5), saida_real=as_(13, 10))
    assert feita.saida_real > feita.chegada_real


# ─── A capacidade conta pets ───


@pytest.mark.django_db
def test_capacidade_conta_pets_e_nao_paradas_nem_enderecos(taxi):
    """Thor e Mel saem do mesmo endereço, na mesma parada da rota: são dois
    lugares no carro (capacidade 2) — contado por endereço, o motorista
    chegaria e não caberia."""
    v = viagem(taxi, as_(13), as_(14))
    parada(v, taxi["thor"], ordem=1)
    parada(v, taxi["mel"], ordem=1)
    assert pets_na_viagem(v) == 2
    assert lugares_livres(v) == 0


@pytest.mark.django_db
def test_nova_tentativa_na_volta_nao_ocupa_outro_lugar(taxi):
    """`taxi-dog.html` X7: *"Ninguém em casa"* manda o Thor para o fim da rota.
    Duas paradas, um pet."""
    v = viagem(taxi, as_(16), as_(17), sentido=SentidoViagem.VOLTA)
    parada(v, taxi["thor"], ordem=1)
    parada(v, taxi["mel"], ordem=2)
    parada(v, taxi["thor"], ordem=3)
    assert pets_na_viagem(v) == 2


@pytest.mark.django_db
def test_pet_cancelado_libera_o_lugar_e_o_numero_passa_do_teto_sem_arredondar(taxi):
    v = viagem(taxi, as_(13), as_(14))
    parada(v, taxi["thor"])
    parada(v, taxi["mel"])
    outro = criar_agendamento(
        taxi["agenda"], as_(15), as_(16), reserva=taxi["reserva"], profissional=taxi["agenda"].profissional_a
    )
    parada(v, outro)
    assert lugares_livres(v) == -1  # passou: a montagem (T-030) mostra o número
    type(outro).objects.filter(pk=outro.pk).update(status=StatusAgendamento.CANCELADO)
    assert pets_na_viagem(v) == 2
    assert lugares_livres(v) == 0


# ─── A tentativa de contato fica gravada ───


@pytest.mark.django_db
def test_tentativa_de_contato_fica_gravada_com_horario_e_resposta(taxi, relogio):
    v = viagem(taxi, as_(13), as_(14))
    p = parada(v, taxi["thor"])
    operador = taxi["agenda"].membro_operador_a_fixo.user

    tentativa = registrar_tentativa_contato(p, por=operador)
    assert (tentativa.ligou_em, tentativa.resultado, tentativa.registrada_por) == (AGORA, None, operador)

    relogio.momento = AGORA + datetime.timedelta(minutes=2)
    responder_tentativa_contato(tentativa, ResultadoContato.NAO_ATENDEU)
    tentativa.refresh_from_db()
    assert (tentativa.resultado, tentativa.resultado_em) == (ResultadoContato.NAO_ATENDEU, relogio.momento)


@pytest.mark.django_db
def test_segunda_ligacao_e_outra_tentativa_e_a_resposta_nao_se_reescreve(taxi, relogio):
    """A prova não é reescrita: responder de novo é recusado, e ligar de novo
    guarda as duas ligações."""
    p = parada(viagem(taxi, as_(13), as_(14)), taxi["thor"])
    primeira = responder_tentativa_contato(registrar_tentativa_contato(p), ResultadoContato.NAO_ATENDEU)
    with pytest.raises(ValidationError):
        responder_tentativa_contato(primeira, ResultadoContato.ATENDEU)
    registrar_tentativa_contato(p)
    assert list(p.tentativas_contato.values_list("resultado", flat=True)) == [ResultadoContato.NAO_ATENDEU, None]


@pytest.mark.django_db
def test_resposta_desconhecida_e_recusada(taxi, relogio):
    tentativa = registrar_tentativa_contato(parada(viagem(taxi, as_(13), as_(14)), taxi["thor"]))
    with pytest.raises(ValidationError):
        responder_tentativa_contato(tentativa, "TALVEZ")


@pytest.mark.django_db
def test_resposta_sem_horario_ou_antes_da_ligacao_e_recusada_pelo_banco(taxi):
    p = parada(viagem(taxi, as_(13), as_(14)), taxi["thor"])
    with deve_falhar_com(CheckViolation, "tentativa_contato_resultado_com_horario"):
        TentativaContato.objects.create(parada=p, ligou_em=as_(13, 5), resultado=ResultadoContato.ATENDEU)
    with deve_falhar_com(CheckViolation, "tentativa_contato_resultado_com_horario"):
        TentativaContato.objects.create(
            parada=p, ligou_em=as_(13, 5), resultado=ResultadoContato.ATENDEU, resultado_em=as_(13)
        )


# ─── O que o banco não enxerga numa linha: o serviço (§4.1.1, T-030 A77 (c)) ───


@pytest.mark.django_db
def test_clean_recusa_motorista_que_atende_e_recurso_de_outro_pet_shop(taxi):
    a = taxi["agenda"]
    v = ViagemTaxiDog(
        fornecedor=a.fornecedor_a_fixo,
        veiculo=a.veiculo_b,
        motorista=a.profissional_a,
        data=DIA,
        sentido=SentidoViagem.IDA,
        janela_inicio=as_(13),
        janela_fim=as_(14),
    )
    with pytest.raises(ValidationError) as erro:
        validar_viagem(v)
    assert set(erro.value.message_dict) == {"veiculo", "motorista"}

    v.veiculo, v.motorista = a.veiculo_a, Profissional.objects.create(
        fornecedor=a.fornecedor_b_fixo, nome="Zé", funcao=Profissional.Funcao.DIRIGE
    )
    with pytest.raises(ValidationError) as erro:
        validar_viagem(v)
    assert set(erro.value.message_dict) == {"motorista"}

    v.motorista = taxi["jorge"]
    validar_viagem(v)  # controle: tudo do mesmo pet shop passa


@pytest.mark.django_db
def test_clean_recusa_data_de_outro_dia_e_pet_movel(taxi):
    a = taxi["agenda"]
    v = ViagemTaxiDog(
        fornecedor=a.fornecedor_a_fixo,
        veiculo=a.veiculo_a,
        motorista=taxi["jorge"],
        data=DIA + datetime.timedelta(days=1),
        sentido=SentidoViagem.IDA,
        janela_inicio=as_(13),
        janela_fim=as_(14),
    )
    with pytest.raises(ValidationError) as erro:
        validar_viagem(v)
    assert set(erro.value.message_dict) == {"data"}

    v.data, v.fornecedor = DIA, a.fornecedor_a_movel
    with pytest.raises(ValidationError) as erro:
        validar_viagem(v)
    assert "fornecedor" in erro.value.message_dict


@pytest.mark.django_db
def test_clean_da_parada_exige_reserva_com_taxi_dog_do_mesmo_pet_shop(taxi):
    a = taxi["agenda"]
    v = viagem(taxi, as_(13), as_(14))
    sem_taxi = criar_agendamento(a, as_(15), as_(16), reserva=a.reserva_a_fixo, profissional=a.profissional_a)
    de_outro = criar_agendamento(
        a,
        as_(15),
        as_(16),
        reserva=Reserva.objects.create(
            fornecedor=a.fornecedor_b_fixo, cliente=a.cliente, taxi_dog=True, taxi_dog_valor_centavos=0
        ),
        profissional=a.profissional_b,
    )
    for agendamento in (sem_taxi, de_outro):
        p = ParadaTaxiDog(viagem=v, agendamento=agendamento, ordem=1, janela_inicio=as_(13), janela_fim=as_(13, 10))
        with pytest.raises(ValidationError) as erro:
            validar_parada(p)
        assert set(erro.value.message_dict) == {"agendamento"}

    validar_parada(
        ParadaTaxiDog(viagem=v, agendamento=taxi["thor"], ordem=1, janela_inicio=as_(13), janela_fim=as_(13, 10))
    )


@pytest.mark.django_db
def test_as_portas_de_criacao_passam_pelo_clean(taxi):
    """`criar_viagem` e `incluir_parada` são o caminho da montagem (T-030):
    o veículo de outro pet shop não entra, nem o pet sem taxi dog."""
    a = taxi["agenda"]
    campos = dict(
        fornecedor=a.fornecedor_a_fixo,
        motorista=taxi["jorge"],
        data=DIA,
        sentido=SentidoViagem.IDA,
        janela_inicio=as_(13),
        janela_fim=as_(14),
    )
    with pytest.raises(ValidationError):
        criar_viagem(veiculo=a.veiculo_b, **campos)
    assert not ViagemTaxiDog.objects.exists()

    v = criar_viagem(veiculo=a.veiculo_a, **campos)
    sem_taxi = criar_agendamento(a, as_(15), as_(16), reserva=a.reserva_a_fixo, profissional=a.profissional_a)
    janela = dict(ordem=1, janela_inicio=as_(13), janela_fim=as_(13, 10))
    with pytest.raises(ValidationError):
        incluir_parada(v, sem_taxi, **janela)
    incluir_parada(v, taxi["thor"], **janela)
    assert pets_na_viagem(v) == 1
