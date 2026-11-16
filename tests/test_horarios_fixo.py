"""T-006 · G45 (a)(b)(c) — `horarios_reservaveis_fixo`, o serviço único dos
horários reserváveis do fornecedor FIXO (`architecture.md` §3.5.7, §10.8 D1;
`multiplos-pets.md` §3.1, §3.3).

A pergunta de todo teste aqui é a do §4.18: o que o serviço oferece,
`criar_reserva` aceita — por isso cada cenário termina chamando a reserva no
mesmo horário, e o caminho recusado ganha o controle do lado de lá.

(b), a composição NA DATA (R4), tem teste aqui com dois pets e é provada
ponta a ponta no aceite do fixo em `tests/test_aceite_e3.py`, que deixou de
ser ponte e chama este serviço.

Relógio congelado em 16/09/2026 (quarta) às 9h de parede (`relogio`). O dia
padrão é 21/09 (segunda), com a loja aberta 9–18, Amanda (`a`, id menor) e
Rafael (`a2`).
"""

import datetime
from types import SimpleNamespace

import pytest
from django.db import transaction

from agendamentos.models import DiaSemana, StatusAgendamento
from agendamentos.services.disponibilidade import criar_bloqueio, criar_regra_disponibilidade, horarios_livres_fixo
from agendamentos.services.horarios_fixo import horarios_reservaveis_fixo
from agendamentos.services.reserva import HorarioIndisponivel, ItemFixo, ReservaInvalida, criar_reserva
from catalogo.models import ItemCatalogo, PrecoServico, Servico
from fornecedores.models import PoliticaCondicao
from fornecedores.services import TipoFornecedorInvalido
from nucleo.services import ErroDeReserva
from nucleo.tempo import fuso_parede, hoje_parede
from pets.models import Raca
from pets.services import condicoes_do_pet, criar_pet
from tests.apoio_agenda import HOJE, criar_agendamento

DIA = datetime.date(2026, 9, 21)  # segunda-feira
ULTIMO_DIA = HOJE + datetime.timedelta(days=30)  # 16/10, sexta — ANTECEDENCIA_MAXIMA_DIAS


def local_(hora, minuto=0, dia=DIA):
    """Hora de parede numa data, no fuso do projeto — compara por instante."""
    return datetime.datetime.combine(dia, datetime.time(hora, minuto), tzinfo=fuso_parede())


def _cadastrar_banho(fornecedor, grande=60, pequeno=60):
    """Banho nos dois portes dos pets deste arquivo — Thor (30 kg → GRANDE) e
    Mel (8 kg → PEQUENO), CURTO. Buffer 0 (default): a duração composta é a
    da célula. Durações diferentes por porte dão pets de durações diferentes
    na mesma reserva."""
    banho = Servico.objects.get(slug="banho")
    item = ItemCatalogo.objects.create(fornecedor=fornecedor, servico=banho)
    for porte, duracao in (("GRANDE", grande), ("PEQUENO", pequeno)):
        PrecoServico.objects.create(
            item_catalogo=item,
            especie="CAO",
            porte=porte,
            pelagem="CURTO",
            modo=PrecoServico.Modo.COBRADO,
            preco_centavos=9000,
            duracao_minutos=duracao,
        )
    return banho


def _mel(cliente):
    return criar_pet(
        cliente=cliente,
        nome="Mel",
        especie="CAO",
        raca=Raca.objects.get(nome="Labrador Retriever", especie="CAO"),
        peso_kg="8.00",
        data_nascimento=datetime.date(2023, 1, 1),
    )


def _regra(fornecedor, dia, hora_inicio, hora_fim, profissional=None):
    criar_regra_disponibilidade(
        fornecedor, dia, datetime.time(hora_inicio), datetime.time(hora_fim), profissional=profissional
    )


@pytest.fixture
def fixo(agenda, relogio):
    """O `agenda` cria Thor antes de Mel: `thor.pk < mel.pk` — a ordem em que
    `criar_reserva` atribui profissional aos pets."""
    _regra(agenda.fornecedor_a_fixo, DiaSemana.SEGUNDA, 9, 18)
    mel = _mel(agenda.cliente)
    assert agenda.pet.pk < mel.pk
    return SimpleNamespace(
        **vars(agenda),
        fornecedor=agenda.fornecedor_a_fixo,
        a=agenda.profissional_a,
        a2=agenda.profissional_a2,
        thor=agenda.pet,
        mel=mel,
    )


def _reservaveis(fixo, banho, pets, dia=DIA):
    return horarios_reservaveis_fixo(fixo.fornecedor, dia, [(pet, [banho]) for pet in pets])


def _no(horarios, inicio):
    return next((horario for horario in horarios if horario.inicio == inicio), None)


def _item(pet, inicio, banho):
    return ItemFixo(pet=pet, inicio=inicio, servicos=[banho])


class _Desfaz(Exception):
    """Desfaz a reserva de prova: cada horário oferecido é conferido sozinho,
    sem ocupar o seguinte."""


def _aceita(fixo, banho, pets, inicio):
    """`criar_reserva` aceita `pets` em paralelo em `inicio` — e nada fica no
    banco. Recusa estoura como está e derruba o teste."""
    with pytest.raises(_Desfaz), transaction.atomic():
        criar_reserva(fixo.cliente, fixo.fornecedor, [_item(pet, inicio, banho) for pet in pets])
        raise _Desfaz


# ─── (a) antecedência — a janela que `horarios_livres_fixo` não aplica ───


@pytest.mark.django_db
def test_hoje_o_primeiro_horario_e_o_da_antecedencia_minima_e_o_anterior_o_checkout_recusa(fixo):
    """9h de parede + 30 min: 9h30 é o primeiro início, borda INCLUSIVA (a
    mesma de `_conferir_antecedencia`). A grade crua oferece 8h, 8h30 e 9h —
    é o G45 (a): o checkout recusaria os três."""
    banho = _cadastrar_banho(fixo.fornecedor)
    _regra(fixo.fornecedor, DiaSemana.QUARTA, 8, 18)

    crua = [horario.inicio for horario in horarios_livres_fixo(fixo.fornecedor, HOJE, 60)]
    assert crua[:4] == [local_(8, dia=HOJE), local_(8, 30, HOJE), local_(9, dia=HOJE), local_(9, 30, HOJE)]

    reservaveis = _reservaveis(fixo, banho, [fixo.thor], dia=HOJE)

    assert reservaveis[0].inicio == local_(9, 30, HOJE)
    assert local_(9, dia=HOJE) not in [horario.inicio for horario in reservaveis]
    with pytest.raises(ReservaInvalida, match="30 minutos"):
        criar_reserva(fixo.cliente, fixo.fornecedor, [_item(fixo.thor, local_(9, dia=HOJE), banho)])
    _aceita(fixo, banho, [fixo.thor], local_(9, 30, HOJE))


@pytest.mark.django_db
def test_no_ultimo_dia_da_janela_o_ultimo_inicio_e_o_limite_e_o_dia_seguinte_vem_vazio(fixo, django_assert_num_queries):
    """16/10 9h é o último instante reservável (30 dias, inclusivo): 9h entra,
    9h30 não. O dia seguinte está inteiro fora da janela — volta vazio sem
    compor e sem ler a agenda, que é o que deixa a T-007 percorrer dias."""
    banho = _cadastrar_banho(fixo.fornecedor)
    _regra(fixo.fornecedor, DiaSemana.SEXTA, 8, 18)
    _regra(fixo.fornecedor, DiaSemana.SABADO, 8, 18)

    reservaveis = _reservaveis(fixo, banho, [fixo.thor], dia=ULTIMO_DIA)

    assert [horario.inicio for horario in reservaveis] == [
        local_(8, dia=ULTIMO_DIA),
        local_(8, 30, ULTIMO_DIA),
        local_(9, dia=ULTIMO_DIA),
    ]
    _aceita(fixo, banho, [fixo.thor], local_(9, dia=ULTIMO_DIA))
    with pytest.raises(ReservaInvalida, match="30 dias"):
        criar_reserva(fixo.cliente, fixo.fornecedor, [_item(fixo.thor, local_(9, 30, ULTIMO_DIA), banho)])

    dia_seguinte = ULTIMO_DIA + datetime.timedelta(days=1)
    assert horarios_livres_fixo(fixo.fornecedor, dia_seguinte, 60) != []  # a loja abre; a janela é que fecha
    with django_assert_num_queries(0):
        assert _reservaveis(fixo, banho, [fixo.thor], dia=dia_seguinte) == ()


@pytest.mark.django_db
def test_perto_da_meia_noite_o_dia_de_hoje_ja_saiu_da_janela(fixo, relogio, django_assert_num_queries):
    """A borda de baixo do atalho: às 23h40 de parede (02h40 UTC do dia
    seguinte), o primeiro instante reservável é 00h10 de amanhã — hoje volta
    vazio sem ler nada, e amanhã começa na primeira meia hora depois disso."""
    banho = _cadastrar_banho(fixo.fornecedor)
    for dia in DiaSemana:
        _regra(fixo.fornecedor, dia, 0, 2)
    relogio.momento = local_(23, 40, HOJE)
    amanha = HOJE + datetime.timedelta(days=1)

    with django_assert_num_queries(0):
        assert _reservaveis(fixo, banho, [fixo.thor], dia=HOJE) == ()
    assert _reservaveis(fixo, banho, [fixo.thor], dia=amanha)[0].inicio == local_(0, 30, amanha)


def _checkout_aceita(fixo, banho, pets, inicio):
    """O que `criar_reserva` responde, sem deixar nada no banco: `True` se
    aceitou, `False` se recusou com mensagem para a tela (`ErroDeReserva`)."""
    try:
        _aceita(fixo, banho, pets, inicio)
    except ErroDeReserva:
        return False
    return True


@pytest.mark.django_db
def test_o_servico_e_o_checkout_respondem_igual_em_todo_inicio_do_dia(fixo):
    """O critério da T-006, varrido nas DUAS direções no dia em que a
    antecedência morde: em cada início da grade de 30 min — dentro e fora da
    regra, antes e depois da antecedência —, cada pet sozinho é aceito se e
    só se está em `cabem`, e os dois juntos se e só se `para_todos`. Promessa
    a mais engana o tutor; promessa a menos esconde horário (§4.18).

    Thor 90 min, Mel 60, loja 8–12, o Rafael ocupado das 10h30 às 11h30: às
    9h30 cabem os dois; das 10h às 10h30, cada um sozinho; às 11h, só a Mel;
    antes da antecedência e depois, nenhum."""
    banho = _cadastrar_banho(fixo.fornecedor, grande=90, pequeno=60)
    _regra(fixo.fornecedor, DiaSemana.QUARTA, 8, 12)
    criar_agendamento(
        fixo, local_(10, 30, HOJE), local_(11, 30, HOJE), profissional=fixo.a2, status=StatusAgendamento.AGENDADO
    )
    pets = [fixo.thor, fixo.mel]
    reservaveis = {horario.inicio: horario for horario in _reservaveis(fixo, banho, pets, dia=HOJE)}

    vistos = set()
    for meia_hora in range(15, 25):  # 7h30 … 12h
        inicio = local_(meia_hora // 2, 30 * (meia_hora % 2), HOJE)
        horario = reservaveis.get(inicio)
        cabem = horario.cabem if horario else ()
        para_todos = horario.para_todos if horario else False
        for pet in pets:
            assert _checkout_aceita(fixo, banho, [pet], inicio) == (pet in cabem), (inicio, pet)
        assert _checkout_aceita(fixo, banho, pets, inicio) == para_todos, inicio
        vistos.add((cabem, para_todos))
    # O cenário exercita os quatro desenhos, não só o caminho feliz.
    assert vistos == {((), False), ((fixo.mel,), False), ((fixo.thor, fixo.mel), False), ((fixo.thor, fixo.mel), True)}


# ─── (c) multi-pet — "cabem os dois?", só em paralelo ───


@pytest.mark.django_db
def test_dois_profissionais_livres_cabem_os_dois(fixo):
    banho = _cadastrar_banho(fixo.fornecedor)

    horario = _no(_reservaveis(fixo, banho, [fixo.thor, fixo.mel]), local_(10))

    assert horario.cabem == (fixo.thor, fixo.mel)
    assert horario.para_todos is True
    _aceita(fixo, banho, [fixo.thor, fixo.mel], local_(10))


@pytest.mark.django_db
def test_um_profissional_ocupado_cabe_cada_um_sozinho_e_nao_os_dois(fixo):
    """§10.5 — às 14h só há um recurso: a tela oferece `[Só o Thor]` e
    `[Só a Mel]`, nunca os dois. O checkout concorda nas três respostas."""
    banho = _cadastrar_banho(fixo.fornecedor)
    criar_agendamento(fixo, local_(14), local_(15), profissional=fixo.a2, status=StatusAgendamento.AGENDADO)

    horario = _no(_reservaveis(fixo, banho, [fixo.thor, fixo.mel]), local_(14))

    assert horario.cabem == (fixo.thor, fixo.mel)
    assert horario.para_todos is False
    with pytest.raises(HorarioIndisponivel):
        criar_reserva(
            fixo.cliente,
            fixo.fornecedor,
            [ItemFixo(pet=pet, inicio=local_(14), servicos=[banho]) for pet in (fixo.thor, fixo.mel)],
        )
    _aceita(fixo, banho, [fixo.thor], local_(14))
    _aceita(fixo, banho, [fixo.mel], local_(14))


@pytest.mark.django_db
def test_duracoes_diferentes_o_pet_longo_sai_antes_do_fim_do_dia(fixo):
    """Thor 90 min, Mel 60, loja até 18h: às 17h só a Mel cabe; às 16h30 os
    dois. Cada pet com a duração dele, não a do maior."""
    banho = _cadastrar_banho(fixo.fornecedor, grande=90, pequeno=60)

    reservaveis = _reservaveis(fixo, banho, [fixo.thor, fixo.mel])

    as_17 = _no(reservaveis, local_(17))
    assert (as_17.cabem, as_17.para_todos) == ((fixo.mel,), False)
    as_16_30 = _no(reservaveis, local_(16, 30))
    assert (as_16_30.cabem, as_16_30.para_todos) == ((fixo.thor, fixo.mel), True)
    assert _no(reservaveis, local_(17, 30)) is None  # nenhum pet cabe: o início não entra
    with pytest.raises(HorarioIndisponivel):
        criar_reserva(fixo.cliente, fixo.fornecedor, [ItemFixo(pet=fixo.thor, inicio=local_(17), servicos=[banho])])
    _aceita(fixo, banho, [fixo.mel], local_(17))
    _aceita(fixo, banho, [fixo.thor, fixo.mel], local_(16, 30))


@pytest.mark.django_db
def test_para_todos_segue_a_ordem_de_criar_reserva_e_nao_um_arranjo_melhor(fixo):
    """G66 — Thor (60) é atribuído primeiro (pk menor) e pega a Amanda (id
    menor). A Mel (90) só caberia com a Amanda: o Rafael fecha às 17h. Outro
    arranjo (Thor com o Rafael) caberia, mas `criar_reserva` não o procura —
    e o serviço não pode oferecer o que o checkout recusa (§4.18). Achar o
    melhor arranjo é §8.9, step 2."""
    banho = _cadastrar_banho(fixo.fornecedor, grande=60, pequeno=90)
    _regra(fixo.fornecedor, DiaSemana.SEGUNDA, 9, 17, profissional=fixo.a2)

    horario = _no(_reservaveis(fixo, banho, [fixo.thor, fixo.mel]), local_(16))

    assert horario.cabem == (fixo.thor, fixo.mel)
    assert horario.para_todos is False
    with pytest.raises(HorarioIndisponivel) as excinfo:
        criar_reserva(
            fixo.cliente,
            fixo.fornecedor,
            [ItemFixo(pet=pet, inicio=local_(16), servicos=[banho]) for pet in (fixo.mel, fixo.thor)],
        )
    assert excinfo.value.pet == fixo.mel


@pytest.mark.django_db
def test_a_ordem_dos_pedidos_nao_muda_a_resposta(fixo):
    """`criar_reserva` ordena por pet; o serviço também — quem chama não
    precisa saber disso."""
    banho = _cadastrar_banho(fixo.fornecedor, grande=60, pequeno=90)
    _regra(fixo.fornecedor, DiaSemana.SEGUNDA, 9, 17, profissional=fixo.a2)

    assert _reservaveis(fixo, banho, [fixo.mel, fixo.thor]) == _reservaveis(fixo, banho, [fixo.thor, fixo.mel])


# ─── O que não é horário ───


@pytest.mark.django_db
def test_fornecedor_inativo_nao_tem_horario(fixo):
    banho = _cadastrar_banho(fixo.fornecedor)
    assert _reservaveis(fixo, banho, [fixo.thor]) != ()  # controle positivo

    fixo.fornecedor.ativo = False
    fixo.fornecedor.save(update_fields=["ativo"])

    assert _reservaveis(fixo, banho, [fixo.thor]) == ()


@pytest.mark.django_db
def test_fornecedor_movel_e_erro_de_quem_chama(fixo):
    with pytest.raises(TipoFornecedorInvalido):
        horarios_reservaveis_fixo(fixo.fornecedor_a_movel, DIA, [(fixo.thor, [])])


@pytest.mark.django_db
@pytest.mark.parametrize("pedidos", ["vazio", "repetido"])
def test_pedidos_vazios_ou_com_pet_repetido_sao_erro_de_quem_chama(fixo, pedidos):
    banho = _cadastrar_banho(fixo.fornecedor)
    lista = [] if pedidos == "vazio" else [(fixo.thor, [banho]), (fixo.thor, [banho])]
    with pytest.raises(ValueError):
        horarios_reservaveis_fixo(fixo.fornecedor, DIA, lista)


@pytest.mark.django_db
def test_servico_que_o_fornecedor_nao_oferece_traz_a_mensagem_do_checkout(fixo):
    """Com catálogo (o banho), pedir outro serviço recusa na composição — com
    a MESMA mensagem que o checkout daria para o mesmo pedido."""
    banho = _cadastrar_banho(fixo.fornecedor)
    assert _reservaveis(fixo, banho, [fixo.thor]) != ()  # controle: o banho tem horário
    outro = Servico.objects.exclude(slug="banho").first()

    with pytest.raises(ReservaInvalida) as do_servico:
        horarios_reservaveis_fixo(fixo.fornecedor, DIA, [(fixo.thor, [outro])])
    with pytest.raises(ReservaInvalida) as do_checkout:
        criar_reserva(fixo.cliente, fixo.fornecedor, [_item(fixo.thor, local_(10), outro)])

    assert "não oferece" in str(do_servico.value)
    assert str(do_servico.value) == str(do_checkout.value)


# ─── (b) composição na data, com dois pets ───


@pytest.mark.django_db
def test_so_o_pet_que_vira_idoso_ate_a_data_ganha_o_acrescimo(fixo):
    """R4, §3.4.9 — o Duque (GRANDE, IDOSO aos 8) faz 8 anos em 18/09, entre
    hoje e a segunda; a Mel não muda. Composto na data, o Duque leva 60 + 15
    → 90 e a Mel 60: às 17h só a Mel cabe, às 16h30 os dois. Composto em
    hoje, o Duque caberia às 17h — e o checkout recusaria."""
    banho = _cadastrar_banho(fixo.fornecedor)
    PoliticaCondicao.objects.filter(fornecedor=fixo.fornecedor, condicao__slug="IDOSO").update(
        atende=True, acrescimo_minutos=15
    )
    duque = criar_pet(
        cliente=fixo.cliente,
        nome="Duque",
        especie="CAO",
        raca=Raca.objects.get(nome="Labrador Retriever", especie="CAO"),
        peso_kg="30.00",
        data_nascimento=datetime.date(2018, 9, 18),
    )
    # A premissa, guardada: se a semente de IDOSO mudar, o teste não vira em
    # silêncio o caso "já idoso hoje".
    assert "IDOSO" not in condicoes_do_pet(duque, hoje_parede())
    assert "IDOSO" in condicoes_do_pet(duque, DIA)
    assert "IDOSO" not in condicoes_do_pet(fixo.mel, DIA)

    reservaveis = _reservaveis(fixo, banho, [duque, fixo.mel])

    as_17 = _no(reservaveis, local_(17))
    assert (as_17.cabem, as_17.para_todos) == ((fixo.mel,), False)
    as_16_30 = _no(reservaveis, local_(16, 30))
    assert (as_16_30.cabem, as_16_30.para_todos) == ((fixo.mel, duque), True)
    assert _checkout_aceita(fixo, banho, [duque], local_(17)) is False
    _aceita(fixo, banho, [duque, fixo.mel], local_(16, 30))


# ─── Três pets e isolamento ───


@pytest.mark.django_db
def test_tres_pets_e_dois_profissionais_cabe_cada_um_e_nao_os_tres(fixo):
    """O terceiro pet não pode reaproveitar o profissional do primeiro: todos
    os já usados ficam de fora, não só o do pet anterior."""
    banho = _cadastrar_banho(fixo.fornecedor)
    rex = _mel(fixo.cliente)  # outro PEQUENO do mesmo tutor, pk maior
    pets = [fixo.thor, fixo.mel, rex]

    horario = _no(_reservaveis(fixo, banho, pets), local_(10))

    assert (horario.cabem, horario.para_todos) == ((fixo.thor, fixo.mel, rex), False)
    assert _checkout_aceita(fixo, banho, pets, local_(10)) is False
    _aceita(fixo, banho, [fixo.thor, fixo.mel], local_(10))


@pytest.mark.django_db
def test_a_agenda_de_outro_pet_shop_nao_muda_a_resposta(fixo):
    """§16.1 — agendamento e bloqueio do fixo da empresa B, no mesmo dia e
    horário, não tiram lugar do fixo da A."""
    banho = _cadastrar_banho(fixo.fornecedor)
    antes = _reservaveis(fixo, banho, [fixo.thor, fixo.mel])

    criar_agendamento(
        fixo,
        local_(10),
        local_(11),
        reserva=fixo.reserva_b_fixo,
        profissional=fixo.profissional_b,
        status=StatusAgendamento.AGENDADO,
    )
    criar_bloqueio(fixo.fornecedor_b_fixo, local_(14), local_(16))

    assert _reservaveis(fixo, banho, [fixo.thor, fixo.mel]) == antes
    # Controle: o mesmo bloqueio na loja A muda a resposta.
    criar_bloqueio(fixo.fornecedor, local_(14), local_(16))
    assert _reservaveis(fixo, banho, [fixo.thor, fixo.mel]) != antes
