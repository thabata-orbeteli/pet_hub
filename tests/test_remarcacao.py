"""T-027 — remarcação que reconfere a contiguidade da reserva (G44,
`docs/arch/modelagem-dados.md` §3.7.6, `multiplos-pets.md` §3.3, `cancelamentos.md` §2.4).

O relógio começa congelado em 16/09/2026 9h local (`relogio`); as reservas são
de 21/09, segunda, criadas pelo `criar_reserva` de verdade e pagas por
`transicionar` — a remarcação só vale para `AGENDADO`.
"""

import datetime

import pytest

from agendamentos.models import (
    Agendamento,
    AgendamentoEvento,
    AtorTipo,
    ItemAgendamento,
    Origem,
    StatusAgendamento,
    TipoEvento,
)
from agendamentos.services.eventos import transicionar
from agendamentos.services.remarcacao import (
    MovimentoFixo,
    MovimentoMovel,
    RemarcacaoInvalida,
    limite_da_remarcacao_tardia,
    remarcacoes_tardias,
    remarcar,
)
from agendamentos.services.reserva import (
    HorarioIndisponivel,
    HorarioOcupado,
    PetJaAgendado,
    ReservaInvalida,
    criar_reserva,
)
from tests import test_reserva as base
from tests.apoio_agenda import corrida, criar_agendamento, ocupar
from tests.test_reserva import DIA, declarar, item_fixo, item_movel, local_, outro_cliente, segundo_pet

# As fixtures `fixo` e `movel` da E2.4 — o mesmo pet shop, os mesmos pets.
fixo = base.fixo
movel = base.movel


def pagar(reserva):
    """O *"Recebi o Pix"* sem o dono: as transições e o Pix congelado (T-073)."""
    from agendamentos.services.cancelamento import valor_do_pix

    for agendamento in reserva.agendamentos.all():
        transicionar(
            agendamento,
            StatusAgendamento.AGENDADO,
            ator_user=None,
            ator_tipo=AtorTipo.FORNECEDOR,
            origem=Origem.FORNECEDOR,
        )
    reserva.pix_confirmado_centavos = valor_do_pix(reserva)
    reserva.save(update_fields=["pix_confirmado_centavos", "atualizado_em"])
    return reserva


def do_pet(reserva, pet):
    return reserva.agendamentos.get(pet=pet)


def pelo_tutor(reserva, movimentos, origem=Origem.CLIENTE):
    return remarcar(
        reserva, movimentos, ator_user=reserva.cliente.user, ator_tipo=AtorTipo.CLIENTE, origem=origem
    )


def mover(agendamento, hora, profissional, minuto=0, dia=DIA):
    return MovimentoFixo(agendamento=agendamento, inicio=local_(hora, minuto, dia), profissional=profissional)


@pytest.fixture
def thor_e_mel(fixo):
    """Thor às 10h e Mel às 11h, os dois com a Amanda — em sequência, pagos."""
    mel = segundo_pet(fixo.cliente)
    reserva = pagar(criar_reserva(fixo.cliente, fixo.fornecedor, [item_fixo(fixo.pet, 10), item_fixo(mel, 11)]))
    return reserva, do_pet(reserva, fixo.pet), do_pet(reserva, mel)


# ─── A contiguidade (G44) ───


@pytest.mark.django_db
def test_mover_um_pet_para_longe_dos_outros_e_recusado_sem_mudar_nada(fixo, thor_e_mel):
    """G44 — mover é criar horário novo: o Thor às 14h deixaria a Mel sozinha
    às 11h, e o tutor teria de estar lá duas vezes."""
    reserva, thor, mel = thor_e_mel

    with pytest.raises(ReservaInvalida, match="juntos ou em seguida"):
        pelo_tutor(reserva, [mover(thor, 14, fixo.a)])

    thor.refresh_from_db()
    assert (thor.inicio, thor.fim) == (local_(10), local_(11))
    assert not AgendamentoEvento.objects.filter(tipo=TipoEvento.REAGENDADO).exists()


@pytest.mark.django_db
def test_mover_os_dois_juntos_passa(fixo, thor_e_mel):
    reserva, thor, mel = thor_e_mel

    pelo_tutor(reserva, [mover(thor, 14, fixo.a), mover(mel, 15, fixo.a)])

    thor.refresh_from_db()
    mel.refresh_from_db()
    assert (thor.inicio, thor.fim, mel.inicio, mel.fim) == (local_(14), local_(15), local_(15), local_(16))


@pytest.mark.django_db
def test_os_dois_trocam_de_lugar_com_o_mesmo_profissional(fixo, thor_e_mel):
    """O estado intermediário se sobrepõe (a Amanda com dois às 10h): a trava
    adiada é conferida só no fim, como no remanejo."""
    reserva, thor, mel = thor_e_mel

    pelo_tutor(reserva, [mover(thor, 11, fixo.a), mover(mel, 10, fixo.a)])

    thor.refresh_from_db()
    mel.refresh_from_db()
    assert (thor.inicio, mel.inicio) == (local_(11), local_(10))


@pytest.mark.django_db
def test_mover_para_um_horario_que_cruza_o_proprio_horario_velho_passa(fixo):
    """10h → 10h30 com a Amanda: o lugar velho do próprio Thor não o bloqueia."""
    reserva = pagar(criar_reserva(fixo.cliente, fixo.fornecedor, [item_fixo(fixo.pet, 10)]))

    [movido] = pelo_tutor(reserva, [mover(do_pet(reserva, fixo.pet), 10, fixo.a, minuto=30)])

    assert (movido.inicio, movido.fim) == (local_(10, 30), local_(11, 30))


@pytest.mark.django_db
def test_o_pet_cancelado_nao_prende_o_que_ficou(fixo, thor_e_mel):
    """A contiguidade é contra os ATIVOS: com a Mel cancelada, o Thor vai
    sozinho para as 14h."""
    reserva, thor, mel = thor_e_mel
    transicionar(
        mel, StatusAgendamento.CANCELADO, ator_user=None, ator_tipo=AtorTipo.CLIENTE, origem=Origem.CLIENTE
    )

    [movido] = pelo_tutor(reserva, [mover(thor, 14, fixo.a)])

    assert movido.inicio == local_(14)


@pytest.mark.django_db
def test_mudar_o_dia_de_um_pet_so_e_recusado(fixo, thor_e_mel):
    reserva, thor, _ = thor_e_mel

    with pytest.raises(RemarcacaoInvalida, match="uma ida só"):
        pelo_tutor(reserva, [mover(thor, 10, fixo.a, dia=DIA + datetime.timedelta(days=7))])


# ─── Move a mesma linha, não recria (§3.7.6) ───


@pytest.mark.django_db
def test_move_a_mesma_linha_e_grava_o_reagendado(fixo):
    reserva = pagar(criar_reserva(fixo.cliente, fixo.fornecedor, [item_fixo(fixo.pet, 10)]))
    antes = do_pet(reserva, fixo.pet)
    itens = list(ItemAgendamento.objects.filter(agendamento=antes).values_list("id", "preco_centavos"))
    total = Agendamento.objects.count()

    [movido] = pelo_tutor(reserva, [mover(antes, 15, fixo.a2)])

    assert movido.pk == antes.pk
    assert Agendamento.objects.count() == total
    assert (movido.inicio, movido.fim, movido.profissional) == (local_(15), local_(16), fixo.a2)
    assert movido.status == StatusAgendamento.AGENDADO
    # O snapshot não é recalculado (§3.6.1, §4.7).
    assert movido.valor_centavos == antes.valor_centavos
    assert list(ItemAgendamento.objects.filter(agendamento=movido).values_list("id", "preco_centavos")) == itens
    evento = AgendamentoEvento.objects.get(agendamento=movido, tipo=TipoEvento.REAGENDADO)
    assert (evento.de_status, evento.para_status, evento.origem, evento.ator_tipo) == (
        None,
        None,
        Origem.CLIENTE,
        AtorTipo.CLIENTE,
    )
    assert datetime.datetime.fromisoformat(evento.dados["de"]["inicio"]) == local_(10)
    assert datetime.datetime.fromisoformat(evento.dados["para"]["inicio"]) == local_(15)
    assert evento.dados["para"]["profissional"] == fixo.a2.pk
    # 16/09 9h → 21/09 10h: 5 dias e 1h, a antecedência contra o combinado velho.
    assert evento.dados["antecedencia_minutos"] == 5 * 24 * 60 + 60
    assert evento.dados["tardia"] is False


@pytest.mark.django_db
def test_aguardando_o_pix_nao_se_remarca(fixo):
    """Mock C4b: antes do Pix "não há o que remarcar ainda"."""
    reserva = criar_reserva(fixo.cliente, fixo.fornecedor, [item_fixo(fixo.pet, 10)])

    with pytest.raises(RemarcacaoInvalida, match="não há o que remarcar ainda"):
        pelo_tutor(reserva, [mover(do_pet(reserva, fixo.pet), 15, fixo.a)])


@pytest.mark.django_db
def test_profissional_ocupado_no_horario_novo_e_a_mensagem_do_10_6(fixo):
    reserva = pagar(criar_reserva(fixo.cliente, fixo.fornecedor, [item_fixo(fixo.pet, 10)]))
    ocupar(fixo, local_(15), local_(16), profissional=fixo.a)

    with pytest.raises(HorarioOcupado):
        pelo_tutor(reserva, [mover(do_pet(reserva, fixo.pet), 15, fixo.a)])


@pytest.mark.django_db
def test_o_pet_agendado_em_outro_pet_shop_no_horario_novo_e_recusado(fixo):
    """§10.9 — toda porta que grava `inicio`/`fim` confere o pet livre."""
    reserva = pagar(criar_reserva(fixo.cliente, fixo.fornecedor, [item_fixo(fixo.pet, 10)]))
    criar_agendamento(fixo, local_(15), local_(16), reserva=fixo.reserva_b_fixo, profissional=fixo.profissional_b)

    with pytest.raises(PetJaAgendado):
        pelo_tutor(reserva, [mover(do_pet(reserva, fixo.pet), 15, fixo.a)])


@pytest.mark.django_db
def test_agendamento_de_outra_reserva_e_recusado(fixo, thor_e_mel):
    reserva, _, _ = thor_e_mel
    outro = outro_cliente()
    alheia = pagar(criar_reserva(outro.cliente, fixo.fornecedor, [item_fixo(outro.pet, 14)]))

    with pytest.raises(RemarcacaoInvalida, match="outra reserva"):
        pelo_tutor(reserva, [mover(do_pet(alheia, outro.pet), 15, fixo.a)])


# ─── A tardia conta 1 de 2 e respeita os 30 dias (cancelamentos.md §2.4) ───


@pytest.mark.django_db
def test_a_tardia_conta_1_de_2_por_remarcacao_e_a_terceira_e_recusada(fixo, thor_e_mel, relogio):
    """Às 8h do dia, o Thor (10h) e a Mel (11h) estão a menos de 4h: mover os
    dois juntos é UMA remarcação tardia, não duas."""
    reserva, thor, mel = thor_e_mel
    relogio.momento = local_(8)

    pelo_tutor(reserva, [mover(thor, 12, fixo.a), mover(mel, 13, fixo.a)])
    assert remarcacoes_tardias(reserva) == 1
    assert AgendamentoEvento.objects.filter(tipo=TipoEvento.REAGENDADO, dados__tardia=True).count() == 2

    relogio.momento = local_(9)  # o Thor agora é às 12h: 3h antes
    pelo_tutor(reserva, [mover(do_pet(reserva, fixo.pet), 13, fixo.a), mover(do_pet(reserva, mel.pet), 14, fixo.a)])
    assert remarcacoes_tardias(reserva) == 2

    relogio.momento = local_(10)
    with pytest.raises(RemarcacaoInvalida, match="já usou as 2 remarcações em cima da hora"):
        pelo_tutor(reserva, [mover(do_pet(reserva, fixo.pet), 14, fixo.a), mover(do_pet(reserva, mel.pet), 15, fixo.a)])


@pytest.mark.django_db
def test_remarcar_com_mais_de_4h_nao_conta(fixo, relogio):
    reserva = pagar(criar_reserva(fixo.cliente, fixo.fornecedor, [item_fixo(fixo.pet, 14)]))
    relogio.momento = local_(9, 59)  # 4h01 antes das 14h

    pelo_tutor(reserva, [mover(do_pet(reserva, fixo.pet), 15, fixo.a)])

    assert remarcacoes_tardias(reserva) == 0


@pytest.mark.django_db
@pytest.mark.parametrize("origem", [Origem.FORNECEDOR, "MUDANCA_AGENDA_FORNECEDOR"])
def test_em_cima_da_hora_por_outra_origem_nao_consome_o_limite(fixo, relogio, origem):
    """G61 e §7.3 — o pedido de remarcação do dono (origem própria
    `MUDANCA_AGENDA_FORNECEDOR`, T-024) e a recusa por atraso não são do tutor:
    não consomem as 2."""
    reserva = pagar(criar_reserva(fixo.cliente, fixo.fornecedor, [item_fixo(fixo.pet, 10)]))
    relogio.momento = local_(8)

    pelo_tutor(reserva, [mover(do_pet(reserva, fixo.pet), 12, fixo.a)], origem=Origem(origem))

    assert remarcacoes_tardias(reserva) == 0
    evento = AgendamentoEvento.objects.get(tipo=TipoEvento.REAGENDADO)
    assert evento.dados["tardia"] is False
    evento.full_clean()  # o valor cabe na coluna e está nas choices


@pytest.mark.django_db
def test_a_tardia_respeita_os_30_dias_da_data_original(fixo, relogio):
    """O horizonte conta da data ORIGINAL (21/09 → até 21/10), não da última
    remarcação: o Thor foi para 12/10 sem pressa, e em cima da hora de 12/10 dá
    para ir a 19/10, mas não a 26/10 — que a antecedência máxima (12/10 + 30
    dias) ainda deixaria."""
    reserva = pagar(criar_reserva(fixo.cliente, fixo.fornecedor, [item_fixo(fixo.pet, 10)]))
    relogio.momento = local_(9, dia=datetime.date(2026, 9, 19))
    pelo_tutor(reserva, [mover(do_pet(reserva, fixo.pet), 10, fixo.a, dia=datetime.date(2026, 10, 12))])
    assert remarcacoes_tardias(reserva) == 0

    relogio.momento = local_(8, dia=datetime.date(2026, 10, 12))
    assert limite_da_remarcacao_tardia(reserva) == datetime.date(2026, 10, 21)
    with pytest.raises(RemarcacaoInvalida, match="até 21/10"):
        pelo_tutor(reserva, [mover(do_pet(reserva, fixo.pet), 10, fixo.a, dia=datetime.date(2026, 10, 26))])

    [movido] = pelo_tutor(reserva, [mover(do_pet(reserva, fixo.pet), 10, fixo.a, dia=datetime.date(2026, 10, 19))])
    assert movido.inicio == local_(10, dia=datetime.date(2026, 10, 19))
    assert remarcacoes_tardias(reserva) == 1
    assert limite_da_remarcacao_tardia(reserva) == datetime.date(2026, 10, 21)


@pytest.mark.django_db
def test_a_antecedencia_minima_vale_para_o_horario_novo(fixo, relogio):
    reserva = pagar(criar_reserva(fixo.cliente, fixo.fornecedor, [item_fixo(fixo.pet, 14)]))
    relogio.momento = local_(9, 45)

    with pytest.raises(ReservaInvalida, match="30 minutos de antecedência"):
        pelo_tutor(reserva, [mover(do_pet(reserva, fixo.pet), 10, fixo.a)])


# ─── Móvel: a vaga inteira, a van, a região ───


@pytest.fixture
def dois_na_van(movel):
    """Thor e Mel juntos na parada das 10h (2 vagas)."""
    mel = segundo_pet(movel.cliente)
    parada = declarar(movel, 10, vagas=2)
    reserva = pagar(
        criar_reserva(
            movel.cliente,
            movel.fornecedor,
            [item_movel(movel.pet, parada), item_movel(mel, parada)],
            endereco=movel.endereco,
        )
    )
    return reserva, do_pet(reserva, movel.pet), do_pet(reserva, mel)


@pytest.mark.django_db
def test_movel_um_pet_para_longe_e_recusado_e_os_dois_juntos_passam(movel, dois_na_van):
    reserva, thor, mel = dois_na_van
    tarde = declarar(movel, 14, vagas=2)

    with pytest.raises(ReservaInvalida, match="juntos ou em seguida"):
        pelo_tutor(reserva, [MovimentoMovel(thor, tarde)])

    movidos = pelo_tutor(reserva, [MovimentoMovel(thor, tarde), MovimentoMovel(mel, tarde)])

    assert {ag.pk for ag in movidos} == {thor.pk, mel.pk}
    for ag in movidos:
        assert (ag.parada_movel, ag.inicio, ag.fim) == (tarde, local_(14), local_(15))
    # Cada um fica com a própria van, livre às 14h.
    assert {ag.pk: ag.van_id for ag in movidos} == {thor.pk: thor.van_id, mel.pk: mel.van_id}


@pytest.mark.django_db
def test_movel_sem_vaga_para_os_dois_e_recusado(movel, dois_na_van):
    reserva, thor, mel = dois_na_van
    tarde = declarar(movel, 14, vagas=1)

    with pytest.raises(HorarioIndisponivel, match="Não há mais vaga às 14h"):
        pelo_tutor(reserva, [MovimentoMovel(thor, tarde), MovimentoMovel(mel, tarde)])


@pytest.mark.django_db
def test_movel_um_pet_para_a_parada_seguinte_encostada_passa(movel, dois_na_van):
    """Vaga de 60 min: 10h e 11h se encostam (§3.3) — o tutor espera ali."""
    reserva, _, mel = dois_na_van
    seguinte = movel.parada_a  # 11h, 1 vaga

    [movido] = pelo_tutor(reserva, [MovimentoMovel(mel, seguinte)])

    assert (movido.inicio, movido.parada_movel) == (local_(11), seguinte)


@pytest.mark.django_db
def test_movel_vaga_fora_da_regiao_do_endereco_e_recusada(movel, dois_na_van):
    reserva, thor, mel = dois_na_van
    longe = declarar(movel, 14, vagas=2, regiao=movel.outra)

    with pytest.raises(RemarcacaoInvalida, match="fica fora de lá"):
        pelo_tutor(reserva, [MovimentoMovel(thor, longe), MovimentoMovel(mel, longe)])


# ─── Concorrência: duas remarcações da mesma reserva se serializam ───


@pytest.mark.django_db(transaction=True, serialized_rollback=True)
def test_concorrencia_thor_e_mel_movidos_em_duas_abas_nao_espalham_a_reserva(fixo, thor_e_mel):
    """Sozinho, cada movimento passa: o Thor às 12h encosta na Mel (11h–12h); a
    Mel às 9h encosta no Thor (10h–11h). Juntos, espalhariam a reserva. A
    segunda espera o lock da `Reserva` e, ao acordar, vê o Thor já às 12h."""
    reserva, thor, mel = thor_e_mel

    de_t1, de_t2 = corrida(
        lambda: pelo_tutor(reserva, [mover(thor, 12, fixo.a)]),
        lambda: pelo_tutor(reserva, [mover(mel, 9, fixo.a)]),
    )

    assert isinstance(de_t1, list), de_t1
    assert isinstance(de_t2, ReservaInvalida), de_t2
    mel.refresh_from_db()
    assert mel.inicio == local_(11)


@pytest.mark.django_db
def test_dois_pets_no_mesmo_profissional_ao_mesmo_tempo_e_recusado_com_o_motivo(fixo, thor_e_mel):
    """O pedido que colide consigo mesmo não é "acabou de ser ocupado" (§10.6)."""
    reserva, thor, mel = thor_e_mel

    with pytest.raises(RemarcacaoInvalida, match="não atende dois pets ao mesmo tempo"):
        pelo_tutor(reserva, [mover(thor, 14, fixo.a), mover(mel, 14, fixo.a, minuto=30)])


@pytest.mark.django_db
def test_pet_ja_numa_viagem_do_taxi_dog_nao_se_remarca_pelo_tutor(fixo):
    """Revisor de agenda — a parada do taxi dog guarda a janela velha: mover só
    o atendimento mandaria o motorista no horário errado (§4.23)."""
    from agendamentos.models import ParadaTaxiDog, ViagemTaxiDog
    from fornecedores.models import Profissional, Veiculo

    reserva = pagar(criar_reserva(fixo.cliente, fixo.fornecedor, [item_fixo(fixo.pet, 10)]))
    thor = do_pet(reserva, fixo.pet)
    motorista = Profissional.objects.create(
        fornecedor=fixo.fornecedor, nome="Zé", dirige=True
    )
    veiculo = Veiculo.objects.create(
        fornecedor=fixo.fornecedor, apelido="Kombi", placa="TXD0A01", capacidade_pets=4
    )
    viagem = ViagemTaxiDog.objects.create(
        fornecedor=fixo.fornecedor,
        veiculo=veiculo,
        sentido="IDA",
        data=DIA,
        janela_inicio=local_(9),
        janela_fim=local_(10),
        motorista=motorista,
    )
    ParadaTaxiDog.objects.create(
        viagem=viagem, ordem=1, agendamento=thor, janela_inicio=local_(9), janela_fim=local_(9, 30)
    )

    with pytest.raises(RemarcacaoInvalida, match="viagem do taxi dog"):
        pelo_tutor(reserva, [mover(thor, 15, fixo.a)])
