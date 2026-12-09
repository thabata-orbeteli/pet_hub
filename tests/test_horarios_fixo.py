"""T-006 · G45 (a)(b)(c) — `horarios_reservaveis_fixo`, o serviço único dos
horários reserváveis do fornecedor FIXO (`docs/arch/modelagem-dados.md` §3.5.7, `docs/arch/concorrencia-agenda.md` §10.8 D1;
`multiplos-pets.md` §3.1, §3.3). T-060 · G66, G67 (b) — a grade procura a
melhor distribuição e devolve um PLANO (pet, início, profissional); o
checkout confere o plano exato.

A pergunta de todo teste aqui é a do §4.18: o que o serviço oferece,
`criar_reserva` aceita — por isso cada cenário termina chamando a reserva com
o plano oferecido, e o caminho recusado ganha o controle do lado de lá. As
varreduras perguntam ao checkout por TODOS os planos possíveis (toda
atribuição de profissional, toda ordem): a grade oferece se e só se algum
deles passa. Promessa a mais engana o tutor; promessa a menos esconde horário.

(b), a composição NA DATA (R4), tem teste aqui com dois pets e é provada
ponta a ponta no aceite do fixo em `tests/test_aceite_e3.py`, que deixou de
ser ponte e chama este serviço.

Relógio congelado em 16/09/2026 (quarta) às 9h de parede (`relogio`). O dia
padrão é 21/09 (segunda), com a loja aberta 9–18, Amanda (`a`, id menor) e
Rafael (`a2`).
"""

import datetime
import itertools
from types import SimpleNamespace

import pytest
from django.db import transaction

from agendamentos.models import Agendamento, DiaSemana, Reserva, StatusAgendamento
from agendamentos.services.disponibilidade import criar_bloqueio, criar_regra_disponibilidade, horarios_livres_fixo
from agendamentos.services.horarios_fixo import horarios_reservaveis_fixo
from agendamentos.services.reserva import (
    MENSAGEM_HORARIO_OCUPADO,
    HorarioOcupado,
    ItemFixo,
    ReservaInvalida,
    criar_reserva,
)
from catalogo.models import ItemCatalogo, PrecoServico, Servico
from fornecedores.models import Fornecedor, PoliticaCondicao, Profissional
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


def _meias_horas(dia, de, ate):
    """Os inícios da grade de 30 min de `de` até `ate` (horas, inclusivas)."""
    return [local_(meia_hora // 2, 30 * (meia_hora % 2), dia) for meia_hora in range(2 * de, 2 * ate + 1)]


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
    o paralelo tenta os pets."""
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


def _pets(passos):
    return tuple(passo.pet for passo in passos)


def _plano(passos):
    """O plano como `(pet, inicio, profissional)` — o que a T-007 guarda e o
    checkout confere."""
    return tuple((passo.pet, passo.inicio, passo.profissional) for passo in passos)


def _item(pet, inicio, banho, profissional):
    return ItemFixo(pet=pet, inicio=inicio, servicos=[banho], profissional=profissional)


def _itens_do(passos, banho):
    """O que a T-007 mandará ao checkout quando o tutor escolher este plano."""
    return [_item(passo.pet, passo.inicio, banho, passo.profissional) for passo in passos]


class _Desfaz(Exception):
    """Desfaz a reserva de prova: cada horário oferecido é conferido sozinho,
    sem ocupar o seguinte."""


def _aceita_itens(fixo, itens):
    """`criar_reserva` aceita `itens` como vieram — cada pet no início e com o
    profissional dele — e nada fica no banco. Devolve o que ela gravou,
    `(pet, profissional, inicio, fim)` por agendamento em ordem de início, lido
    antes do rollback. Recusa estoura como está e derruba o teste."""
    with pytest.raises(_Desfaz), transaction.atomic():
        reserva = criar_reserva(fixo.cliente, fixo.fornecedor, itens)
        gravados = [
            (agendamento.pet, agendamento.profissional, agendamento.inicio, agendamento.fim)
            for agendamento in reserva.agendamentos.select_related("pet", "profissional").order_by("inicio", "pet_id")
        ]
        raise _Desfaz
    return gravados


def _aceita_plano(fixo, banho, passos):
    """O plano oferecido passa no checkout E é gravado tal qual: o mesmo pet,
    no mesmo início, com o mesmo profissional — o checkout não reatribui."""
    gravados = _aceita_itens(fixo, _itens_do(passos, banho))
    assert {(pet, inicio, profissional) for pet, profissional, inicio, _ in gravados} == set(_plano(passos))
    return gravados


def _checkout_aceita_itens(fixo, itens):
    """O que `criar_reserva` responde, sem deixar nada no banco: `True` se
    aceitou, `False` se recusou com mensagem para a tela (`ErroDeReserva`)."""
    try:
        _aceita_itens(fixo, itens)
    except ErroDeReserva:
        return False
    return True


def _algum_plano_aceito(fixo, banho, arranjos):
    """Força bruta do lado do checkout: para cada arranjo `[(pet, inicio)]`,
    TODA atribuição de profissional do fornecedor (ativos ou não, repetidos ou
    não). `True` se alguma passa. É a pergunta que a grade precisa responder
    igual — sem depender de como ela procura."""
    profissionais = list(
        Profissional.objects.filter(fornecedor=fixo.fornecedor, funcao=Profissional.Funcao.ATENDE).order_by("id")
    )
    for arranjo in arranjos:
        for escolha in itertools.product(profissionais, repeat=len(arranjo)):
            itens = [_item(pet, inicio, banho, profissional) for (pet, inicio), profissional in zip(arranjo, escolha)]
            if _checkout_aceita_itens(fixo, itens):
                return True
    return False


def _juntos(pets, inicio):
    """O arranjo paralelo: todos no mesmo início."""
    return [[(pet, inicio) for pet in pets]]


def _em_fila(inicio, pets_e_duracoes):
    """O arranjo em sequência numa ordem dada: cada pet começa quando o
    anterior termina."""
    arranjo = []
    for pet, minutos in pets_e_duracoes:
        arranjo.append((pet, inicio))
        inicio += datetime.timedelta(minutes=minutos)
    return arranjo


def _todas_as_filas(inicio, pets_e_duracoes):
    """Toda ordem dos pets, um logo depois do outro a partir de `inicio`."""
    return [_em_fila(inicio, list(ordem)) for ordem in itertools.permutations(pets_e_duracoes)]


def _varrer_paralelo(fixo, banho, pets, dia, inicios):
    """Em cada início: cada pet sozinho é aceito pelo checkout ⇔ está em
    `cabem`, todos juntos ⇔ `para_todos` — e o que é oferecido passa tal qual.
    Devolve os desenhos vistos, para o teste provar que exercitou todos."""
    reservaveis = {horario.inicio: horario for horario in _reservaveis(fixo, banho, pets, dia=dia)}
    vistos = set()
    for inicio in inicios:
        horario = reservaveis.get(inicio)
        cabem = horario.cabem if horario else ()
        para_todos = horario.para_todos if horario else ()
        for pet in pets:
            sozinho = tuple(passo for passo in cabem if passo.pet == pet)
            assert _algum_plano_aceito(fixo, banho, _juntos([pet], inicio)) == bool(sozinho), (inicio, pet)
            if sozinho:
                _aceita_plano(fixo, banho, sozinho)
        assert _algum_plano_aceito(fixo, banho, _juntos(pets, inicio)) == bool(para_todos), inicio
        if para_todos:
            _aceita_plano(fixo, banho, para_todos)
        vistos.add((_pets(cabem), bool(para_todos)))
    return vistos


def _varrer_sequencia(fixo, banho, pets_e_duracoes, dia, inicios):
    """Em cada início: alguma ordem e alguma atribuição em sequência é aceita
    pelo checkout ⇔ `em_sequencia` — e o que é oferecido passa tal qual.
    Devolve, por início, a ordem oferecida (`()` se nenhuma)."""
    pets = [pet for pet, _ in pets_e_duracoes]
    reservaveis = {horario.inicio: horario for horario in _reservaveis(fixo, banho, pets, dia=dia)}
    ofertas = {}
    for inicio in inicios:
        horario = reservaveis.get(inicio)
        em_sequencia = horario.em_sequencia if horario else ()
        aceita = _algum_plano_aceito(fixo, banho, _todas_as_filas(inicio, pets_e_duracoes))
        assert aceita == bool(em_sequencia), inicio
        if em_sequencia:
            _aceita_plano(fixo, banho, em_sequencia)
        ofertas[inicio] = _pets(em_sequencia)
    return ofertas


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
        criar_reserva(fixo.cliente, fixo.fornecedor, [_item(fixo.thor, local_(9, dia=HOJE), banho, fixo.a)])
    _aceita_plano(fixo, banho, reservaveis[0].cabem)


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
    _aceita_plano(fixo, banho, reservaveis[-1].cabem)
    with pytest.raises(ReservaInvalida, match="30 dias"):
        criar_reserva(fixo.cliente, fixo.fornecedor, [_item(fixo.thor, local_(9, 30, ULTIMO_DIA), banho, fixo.a)])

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


@pytest.mark.django_db
def test_o_servico_e_o_checkout_respondem_igual_em_todo_inicio_do_dia(fixo):
    """O critério da T-006, varrido nas DUAS direções no dia em que a
    antecedência morde: em cada início da grade de 30 min — dentro e fora da
    regra, antes e depois da antecedência —, cada pet sozinho é aceito se e
    só se está em `cabem`, e os dois juntos se e só se `para_todos`.

    Thor 90 min, Mel 60, loja 8–12, o Rafael ocupado das 10h30 às 11h30: às
    9h30 cabem os dois; das 10h às 10h30, cada um sozinho; às 11h, só a Mel;
    antes da antecedência e depois, nenhum."""
    banho = _cadastrar_banho(fixo.fornecedor, grande=90, pequeno=60)
    _regra(fixo.fornecedor, DiaSemana.QUARTA, 8, 12)
    criar_agendamento(
        fixo, local_(10, 30, HOJE), local_(11, 30, HOJE), profissional=fixo.a2, status=StatusAgendamento.AGENDADO
    )

    vistos = _varrer_paralelo(fixo, banho, [fixo.thor, fixo.mel], HOJE, _meias_horas(HOJE, 7, 12)[1:])

    # O cenário exercita os quatro desenhos, não só o caminho feliz.
    assert vistos == {((), False), ((fixo.mel,), False), ((fixo.thor, fixo.mel), False), ((fixo.thor, fixo.mel), True)}


# ─── (c) multi-pet — "cabem os dois?" em paralelo ───


@pytest.mark.django_db
def test_dois_profissionais_livres_cabem_os_dois(fixo):
    banho = _cadastrar_banho(fixo.fornecedor)

    horario = _no(_reservaveis(fixo, banho, [fixo.thor, fixo.mel]), local_(10))

    assert _plano(horario.cabem) == ((fixo.thor, local_(10), fixo.a), (fixo.mel, local_(10), fixo.a))
    assert _plano(horario.para_todos) == ((fixo.thor, local_(10), fixo.a), (fixo.mel, local_(10), fixo.a2))
    _aceita_plano(fixo, banho, horario.para_todos)


@pytest.mark.django_db
def test_um_profissional_ocupado_cabe_cada_um_sozinho_e_nao_os_dois(fixo):
    """§10.5 — às 14h só há um recurso: a tela oferece `[Só o Thor]` e
    `[Só a Mel]`, nunca os dois. O checkout concorda nas três respostas."""
    banho = _cadastrar_banho(fixo.fornecedor)
    criar_agendamento(fixo, local_(14), local_(15), profissional=fixo.a2, status=StatusAgendamento.AGENDADO)

    horario = _no(_reservaveis(fixo, banho, [fixo.thor, fixo.mel]), local_(14))

    assert _pets(horario.cabem) == (fixo.thor, fixo.mel)
    assert horario.para_todos == ()
    assert _algum_plano_aceito(fixo, banho, _juntos([fixo.thor, fixo.mel], local_(14))) is False
    for sozinho in horario.cabem:
        _aceita_plano(fixo, banho, (sozinho,))


@pytest.mark.django_db
def test_duracoes_diferentes_o_pet_longo_sai_antes_do_fim_do_dia(fixo):
    """Thor 90 min, Mel 60, loja até 18h: às 17h só a Mel cabe; às 16h30 os
    dois. Cada pet com a duração dele, não a do maior."""
    banho = _cadastrar_banho(fixo.fornecedor, grande=90, pequeno=60)

    reservaveis = _reservaveis(fixo, banho, [fixo.thor, fixo.mel])

    as_17 = _no(reservaveis, local_(17))
    assert (_pets(as_17.cabem), as_17.para_todos) == ((fixo.mel,), ())
    as_16_30 = _no(reservaveis, local_(16, 30))
    assert _pets(as_16_30.cabem) == (fixo.thor, fixo.mel)
    assert _pets(as_16_30.para_todos) == (fixo.thor, fixo.mel)
    assert _no(reservaveis, local_(17, 30)) is None  # nenhum pet cabe: o início não entra
    assert _algum_plano_aceito(fixo, banho, _juntos([fixo.thor], local_(17))) is False
    _aceita_plano(fixo, banho, as_17.cabem)
    _aceita_plano(fixo, banho, as_16_30.para_todos)


@pytest.mark.django_db
def test_para_todos_procura_o_emparelhamento_que_cabe(fixo):
    """G66 — invertido pela decisão de 18/11/2026 (*"a grade procura a melhor
    distribuição; o checkout confere o plano escolhido"*). Thor (60) e Mel
    (90) às 16h; o Rafael fecha às 17h, então a Mel só cabe com a Amanda. A
    atribuição antiga (Thor, pk menor, com a Amanda, id menor) deixava a Mel
    sem ninguém e a grade dizia "não cabem os dois". O emparelhamento que cabe
    é Thor com o Rafael e Mel com a Amanda — e o checkout grava esse plano."""
    banho = _cadastrar_banho(fixo.fornecedor, grande=60, pequeno=90)
    _regra(fixo.fornecedor, DiaSemana.SEGUNDA, 9, 17, profissional=fixo.a2)

    horario = _no(_reservaveis(fixo, banho, [fixo.thor, fixo.mel]), local_(16))

    assert _pets(horario.cabem) == (fixo.thor, fixo.mel)
    assert _plano(horario.para_todos) == ((fixo.thor, local_(16), fixo.a2), (fixo.mel, local_(16), fixo.a))
    _aceita_plano(fixo, banho, horario.para_todos)


@pytest.mark.django_db
def test_o_emparelhamento_e_o_checkout_respondem_igual_em_todo_inicio(fixo):
    """A varredura do §4.18 no cenário do G66 (Rafael até 17h, Thor 60, Mel
    90): às 16h só o emparelhamento trocado cabe; às 16h30 só a Amanda serve
    aos dois e não cabem juntos; antes, qualquer um. Em todo início a grade e
    a força bruta do checkout concordam."""
    banho = _cadastrar_banho(fixo.fornecedor, grande=60, pequeno=90)
    _regra(fixo.fornecedor, DiaSemana.SEGUNDA, 9, 17, profissional=fixo.a2)

    vistos = _varrer_paralelo(fixo, banho, [fixo.thor, fixo.mel], DIA, _meias_horas(DIA, 15, 18))

    assert ((fixo.thor, fixo.mel), True) in vistos
    assert ((fixo.thor, fixo.mel), False) in vistos


@pytest.mark.django_db
def test_onde_a_atribuicao_antiga_ja_cabia_o_plano_e_o_mesmo(fixo):
    """Controle: com os dois livres, o paralelo continua dando o pet de `pk`
    menor ao profissional de id menor — o primeiro ramo da busca é a
    atribuição de antes (§10.8 D1)."""
    banho = _cadastrar_banho(fixo.fornecedor, grande=60, pequeno=90)

    horario = _no(_reservaveis(fixo, banho, [fixo.mel, fixo.thor]), local_(10))

    assert _plano(horario.para_todos) == ((fixo.thor, local_(10), fixo.a), (fixo.mel, local_(10), fixo.a2))


@pytest.mark.django_db
def test_a_ordem_dos_pedidos_nao_muda_o_paralelo(fixo):
    """No paralelo o serviço ordena por pet — quem chama não precisa saber
    disso. A sequência, essa sim, começa pela ordem do carrinho (G67):
    `test_a_sequencia_prefere_a_ordem_do_carrinho`."""
    banho = _cadastrar_banho(fixo.fornecedor, grande=60, pequeno=90)
    _regra(fixo.fornecedor, DiaSemana.SEGUNDA, 9, 17, profissional=fixo.a2)

    def paralelo(pets):
        return [(h.inicio, _plano(h.cabem), _plano(h.para_todos)) for h in _reservaveis(fixo, banho, pets)]

    assert paralelo([fixo.mel, fixo.thor]) == paralelo([fixo.thor, fixo.mel])


def _grande(cliente, nome):
    """Um segundo GRANDE do mesmo tutor (30 kg), pk maior que Thor e Mel."""
    return criar_pet(
        cliente=cliente,
        nome=nome,
        especie="CAO",
        raca=Raca.objects.get(nome="Labrador Retriever", especie="CAO"),
        peso_kg="30.00",
        data_nascimento=datetime.date(2022, 1, 1),
    )


@pytest.mark.django_db
def test_tres_pets_o_emparelhamento_volta_no_segundo_pet(fixo):
    """O retrocesso em profundidade, não só uma troca do primeiro: Thor e Rex
    levam 90, a Mel 60; a Bia sai às 17h e às 16h só faz os 60 da Mel. A
    gulosa dá Thor→Amanda, Mel→Rafael e deixa o Rex sem ninguém. O Thor fica
    com a Amanda; é a MEL que volta e vai para a Bia, e o Rex fica com o
    Rafael. A varredura de 15h a 18h confere com a força bruta do checkout."""
    banho = _cadastrar_banho(fixo.fornecedor, grande=90, pequeno=60)
    bia = Profissional.objects.create(fornecedor=fixo.fornecedor, nome="Bia", funcao=Profissional.Funcao.ATENDE)
    _regra(fixo.fornecedor, DiaSemana.SEGUNDA, 9, 17, profissional=bia)
    rex = _grande(fixo.cliente, "Rex")
    pets = [fixo.thor, fixo.mel, rex]

    horario = _no(_reservaveis(fixo, banho, pets), local_(16))

    assert _plano(horario.para_todos) == (
        (fixo.thor, local_(16), fixo.a),
        (fixo.mel, local_(16), bia),
        (rex, local_(16), fixo.a2),
    )
    vistos = _varrer_paralelo(fixo, banho, pets, DIA, _meias_horas(DIA, 15, 18))
    assert ((fixo.thor, fixo.mel, rex), True) in vistos


# ─── T-060 — o checkout confere o plano exato ───


@pytest.mark.django_db
def test_plano_cujo_profissional_foi_ocupado_e_recusado_mesmo_com_outro_livre(fixo):
    """Decisão de 18/11: se o plano não vale mais, *"Esse horário acabou de ser
    ocupado"* — o checkout NÃO cai no próximo profissional. Às 10h a grade
    deu o Thor à Amanda; outro tutor a ocupa antes do checkout. O Rafael
    segue livre, e mesmo assim o plano é recusado, sozinho ou com a Mel, sem
    deixar nada. Relida, a grade oferece o Thor com o Rafael, e esse passa."""
    banho = _cadastrar_banho(fixo.fornecedor)
    horario = _no(_reservaveis(fixo, banho, [fixo.thor, fixo.mel]), local_(10))
    sozinho = tuple(passo for passo in horario.cabem if passo.pet == fixo.thor)
    assert _plano(sozinho) == ((fixo.thor, local_(10), fixo.a),)
    assert _plano(horario.para_todos) == ((fixo.thor, local_(10), fixo.a), (fixo.mel, local_(10), fixo.a2))

    criar_agendamento(fixo, local_(10), local_(11), profissional=fixo.a, status=StatusAgendamento.AGENDADO)
    antes = (Reserva.objects.count(), Agendamento.objects.count())

    for plano in (sozinho, horario.para_todos):
        with pytest.raises(HorarioOcupado) as excinfo:
            criar_reserva(fixo.cliente, fixo.fornecedor, _itens_do(plano, banho))
        assert str(excinfo.value) == MENSAGEM_HORARIO_OCUPADO
    assert (Reserva.objects.count(), Agendamento.objects.count()) == antes

    relido = _no(_reservaveis(fixo, banho, [fixo.thor]), local_(10))
    assert _plano(relido.cabem) == ((fixo.thor, local_(10), fixo.a2),)
    _aceita_plano(fixo, banho, relido.cabem)


# ─── G67 · T-058 — em sequência: um pet logo depois do outro ───


@pytest.fixture
def um_banhista(fixo):
    """O caso comum do fixo informal: só a Amanda atende. O Rafael sai de
    cena desativado — `horarios_livres_fixo` só lê quem está ativo."""
    Profissional.objects.filter(pk=fixo.a2.pk).update(ativo=False)
    return fixo


@pytest.mark.django_db
def test_um_banhista_oferece_os_dois_em_sequencia_e_o_checkout_aceita(um_banhista):
    """O critério da T-058: um profissional só, Thor 60 e Mel 90. Às 14h não
    cabem os dois juntos, mas cabem em sequência — Thor às 14h, Mel às 15h —,
    e `criar_reserva` aceita o mesmo plano, com a Amanda nos dois, encostados."""
    fixo = um_banhista
    banho = _cadastrar_banho(fixo.fornecedor, grande=60, pequeno=90)

    horario = _no(_reservaveis(fixo, banho, [fixo.thor, fixo.mel]), local_(14))

    assert _pets(horario.cabem) == (fixo.thor, fixo.mel)
    assert horario.para_todos == ()
    assert _plano(horario.em_sequencia) == ((fixo.thor, local_(14), fixo.a), (fixo.mel, local_(15), fixo.a))
    assert _aceita_plano(fixo, banho, horario.em_sequencia) == [
        (fixo.thor, fixo.a, local_(14), local_(15)),
        (fixo.mel, fixo.a, local_(15), local_(16, 30)),
    ]


@pytest.mark.django_db
def test_com_dois_profissionais_o_paralelo_continua_e_a_sequencia_tambem_aparece(fixo):
    """Controle: o paralelo não muda — às 10h cabem os dois juntos e o
    checkout aceita. A sequência vem junto: a tela mostra as duas (§17.11.3)."""
    banho = _cadastrar_banho(fixo.fornecedor)

    horario = _no(_reservaveis(fixo, banho, [fixo.thor, fixo.mel]), local_(10))

    assert horario.para_todos
    _aceita_plano(fixo, banho, horario.para_todos)
    assert _plano(horario.em_sequencia) == ((fixo.thor, local_(10), fixo.a), (fixo.mel, local_(11), fixo.a))
    _aceita_plano(fixo, banho, horario.em_sequencia)


@pytest.mark.django_db
def test_com_dois_profissionais_ocupados_em_turnos_a_sequencia_troca_de_profissional(fixo):
    """A sequência pede alguém livre a cada passo, não o mesmo profissional:
    a Amanda ocupada às 14h e o Rafael às 15h — nenhum faz os dois, juntos
    não cabem, mas Thor com o Rafael e Mel com a Amanda cabem, e é esse o
    plano. Exigir o mesmo esconderia o que o checkout aceita."""
    banho = _cadastrar_banho(fixo.fornecedor, grande=60, pequeno=90)
    criar_agendamento(fixo, local_(14), local_(15), profissional=fixo.a, status=StatusAgendamento.AGENDADO)
    criar_agendamento(fixo, local_(15), local_(16, 30), profissional=fixo.a2, status=StatusAgendamento.AGENDADO)

    horario = _no(_reservaveis(fixo, banho, [fixo.thor, fixo.mel]), local_(14))

    assert horario.para_todos == ()
    assert _plano(horario.em_sequencia) == ((fixo.thor, local_(14), fixo.a2), (fixo.mel, local_(15), fixo.a))
    assert _aceita_plano(fixo, banho, horario.em_sequencia) == [
        (fixo.thor, fixo.a2, local_(14), local_(15)),
        (fixo.mel, fixo.a, local_(15), local_(16, 30)),
    ]


@pytest.mark.django_db
def test_o_buffer_entra_no_passo_e_a_sequencia_continua_encostada(um_banhista):
    """Célula de 45 + buffer de 15 = 60 por pet: o próximo começa no `fim`
    gravado do anterior, buffer incluído. Se o buffer virasse folga DEPOIS do
    `fim`, a grade ofereceria a Mel às 15h e o checkout a recusaria."""
    fixo = um_banhista
    banho = _cadastrar_banho(fixo.fornecedor, grande=45, pequeno=45)
    fixo.fornecedor.buffer_minutos = 15
    fixo.fornecedor.save(update_fields=["buffer_minutos"])

    horario = _no(_reservaveis(fixo, banho, [fixo.thor, fixo.mel]), local_(14))

    assert _pets(horario.em_sequencia) == (fixo.thor, fixo.mel)
    assert _aceita_plano(fixo, banho, horario.em_sequencia) == [
        (fixo.thor, fixo.a, local_(14), local_(15)),
        (fixo.mel, fixo.a, local_(15), local_(16)),
    ]


@pytest.mark.django_db
def test_a_antecedencia_vale_para_o_inicio_do_primeiro_pet(um_banhista):
    """Relógio às 9h: a sequência das 9h não é oferecida, mesmo com a Mel às
    10h dentro da janela — o checkout recusa pelo primeiro. Às 9h30 entra."""
    fixo = um_banhista
    banho = _cadastrar_banho(fixo.fornecedor)
    _regra(fixo.fornecedor, DiaSemana.QUARTA, 8, 18)

    reservaveis = _reservaveis(fixo, banho, [fixo.thor, fixo.mel], dia=HOJE)

    assert _no(reservaveis, local_(9, dia=HOJE)) is None
    with pytest.raises(ReservaInvalida, match="30 minutos"):
        criar_reserva(
            fixo.cliente,
            fixo.fornecedor,
            [
                _item(pet, inicio, banho, fixo.a)
                for pet, inicio in _em_fila(local_(9, dia=HOJE), [(fixo.thor, 60), (fixo.mel, 60)])
            ],
        )
    as_9_30 = _no(reservaveis, local_(9, 30, HOJE))
    assert _plano(as_9_30.em_sequencia) == (
        (fixo.thor, local_(9, 30, HOJE), fixo.a),
        (fixo.mel, local_(10, 30, HOJE), fixo.a),
    )
    _aceita_plano(fixo, banho, as_9_30.em_sequencia)


@pytest.mark.django_db
def test_no_ultimo_dia_a_sequencia_nao_passa_do_ultimo_inicio(um_banhista):
    """16/10 9h é o último início reservável. Às 8h a Mel cai às 9h e entra;
    às 9h o Thor cabe sozinho, mas o segundo pet cairia às 10h em qualquer
    ordem — o checkout recusa pelos 30 dias, então a sequência não é oferecida."""
    fixo = um_banhista
    banho = _cadastrar_banho(fixo.fornecedor)
    _regra(fixo.fornecedor, DiaSemana.SEXTA, 8, 18)

    reservaveis = _reservaveis(fixo, banho, [fixo.thor, fixo.mel], dia=ULTIMO_DIA)

    as_8 = _no(reservaveis, local_(8, dia=ULTIMO_DIA))
    assert _plano(as_8.em_sequencia) == (
        (fixo.thor, local_(8, dia=ULTIMO_DIA), fixo.a),
        (fixo.mel, local_(9, dia=ULTIMO_DIA), fixo.a),
    )
    _aceita_plano(fixo, banho, as_8.em_sequencia)
    as_9 = _no(reservaveis, local_(9, dia=ULTIMO_DIA))
    assert _pets(as_9.cabem) == (fixo.thor, fixo.mel)
    assert as_9.em_sequencia == ()
    with pytest.raises(ReservaInvalida, match="30 dias"):
        criar_reserva(
            fixo.cliente,
            fixo.fornecedor,
            [
                _item(pet, inicio, banho, fixo.a)
                for pet, inicio in _em_fila(local_(9, dia=ULTIMO_DIA), [(fixo.thor, 60), (fixo.mel, 60)])
            ],
        )


@pytest.mark.django_db
def test_sequencia_que_passa_do_fim_do_expediente_nao_aparece(um_banhista):
    """Loja até 18h, Thor 60 e Mel 90: às 16h30 o segundo pet passaria das
    18h em qualquer ordem — não aparece, e o checkout recusa todas; às 15h30
    a Mel termina às 18h e entra."""
    fixo = um_banhista
    banho = _cadastrar_banho(fixo.fornecedor, grande=60, pequeno=90)
    pets_e_duracoes = [(fixo.thor, 60), (fixo.mel, 90)]

    reservaveis = _reservaveis(fixo, banho, [fixo.thor, fixo.mel])

    as_16_30 = _no(reservaveis, local_(16, 30))
    assert _pets(as_16_30.cabem) == (fixo.thor, fixo.mel)  # cada um sozinho cabe
    assert as_16_30.em_sequencia == ()
    assert _algum_plano_aceito(fixo, banho, _todas_as_filas(local_(16, 30), pets_e_duracoes)) is False
    as_15_30 = _no(reservaveis, local_(15, 30))
    assert _plano(as_15_30.em_sequencia) == ((fixo.thor, local_(15, 30), fixo.a), (fixo.mel, local_(16, 30), fixo.a))
    _aceita_plano(fixo, banho, as_15_30.em_sequencia)


@pytest.mark.django_db
def test_a_sequencia_prefere_a_ordem_do_carrinho(um_banhista):
    """Controle do G67 (b) revisto: quando as duas ordens cabem, vale a do
    carrinho — quem vem primeiro nos pedidos começa no horário escolhido."""
    fixo = um_banhista
    banho = _cadastrar_banho(fixo.fornecedor, grande=60, pequeno=90)

    thor_primeiro = _no(_reservaveis(fixo, banho, [fixo.thor, fixo.mel]), local_(14))
    mel_primeiro = _no(_reservaveis(fixo, banho, [fixo.mel, fixo.thor]), local_(14))

    assert _plano(thor_primeiro.em_sequencia) == ((fixo.thor, local_(14), fixo.a), (fixo.mel, local_(15), fixo.a))
    assert _plano(mel_primeiro.em_sequencia) == ((fixo.mel, local_(14), fixo.a), (fixo.thor, local_(15, 30), fixo.a))
    _aceita_plano(fixo, banho, thor_primeiro.em_sequencia)
    _aceita_plano(fixo, banho, mel_primeiro.em_sequencia)


@pytest.mark.django_db
def test_amigo_fiel_a_sequencia_procura_a_ordem_que_cabe(fixo):
    """O caso da T-060 (G66, G67 b): a Maria atende até 13h, o João está
    ocupado das 12h às 13h; Mel 90 e Thor 60, a Mel primeiro no carrinho. Às
    12h, a Mel primeiro não cabe com ninguém (a Maria sai às 13h, o João está
    ocupado) — a ordem do carrinho falha. Thor primeiro cabe: Thor 12h com a
    Maria, Mel 13h com o João. A grade oferece essa ordem, e o checkout grava
    exatamente esse plano."""
    banho = _cadastrar_banho(fixo.fornecedor, grande=60, pequeno=90)
    maria, joao = fixo.a, fixo.a2
    _regra(fixo.fornecedor, DiaSemana.SEGUNDA, 9, 13, profissional=maria)
    criar_agendamento(fixo, local_(12), local_(13), profissional=joao, status=StatusAgendamento.AGENDADO)

    horario = _no(_reservaveis(fixo, banho, [fixo.mel, fixo.thor]), local_(12))

    assert _plano(horario.em_sequencia) == ((fixo.thor, local_(12), maria), (fixo.mel, local_(13), joao))
    _aceita_plano(fixo, banho, horario.em_sequencia)
    # Juntos não cabem: a Maria não faz os 90 da Mel, e o João está ocupado.
    assert horario.para_todos == ()
    assert _algum_plano_aceito(fixo, banho, _juntos([fixo.mel, fixo.thor], local_(12))) is False
    # A ordem do carrinho, com quem quer que seja, o checkout recusa.
    assert _algum_plano_aceito(fixo, banho, [_em_fila(local_(12), [(fixo.mel, 90), (fixo.thor, 60)])]) is False


@pytest.mark.django_db
def test_tres_pets_a_sequencia_acha_uma_ordem_do_meio(fixo):
    """Nem a ordem do carrinho nem a inversa: a Amanda só atende 9h–10h30, o
    Rafael está ocupado até 10h30. Às 9h o primeiro passo tem de ser o Thor
    (90, com a Amanda) — Mel e Rex (60) deixariam o segundo passo às 10h sem
    ninguém. Carrinho `[Mel, Thor, Rex]`: a inversa é Rex primeiro e também
    falha. Cabe `Thor → Mel → Rex`, os dois últimos com o Rafael."""
    banho = _cadastrar_banho(fixo.fornecedor, grande=90, pequeno=60)
    criar_regra_disponibilidade(
        fixo.fornecedor, DiaSemana.SEGUNDA, datetime.time(9), datetime.time(10, 30), profissional=fixo.a
    )
    criar_agendamento(fixo, local_(9), local_(10, 30), profissional=fixo.a2, status=StatusAgendamento.AGENDADO)
    rex = _mel(fixo.cliente)
    carrinho = [(fixo.mel, 60), (fixo.thor, 90), (rex, 60)]

    horario = _no(_reservaveis(fixo, banho, [pet for pet, _ in carrinho]), local_(9))

    assert _plano(horario.em_sequencia) == (
        (fixo.thor, local_(9), fixo.a),
        (fixo.mel, local_(10, 30), fixo.a2),
        (rex, local_(11, 30), fixo.a2),
    )
    _aceita_plano(fixo, banho, horario.em_sequencia)
    assert _algum_plano_aceito(fixo, banho, [_em_fila(local_(9), carrinho)]) is False
    assert _algum_plano_aceito(fixo, banho, [_em_fila(local_(9), carrinho[::-1])]) is False


@pytest.mark.django_db
def test_no_ultimo_dia_so_a_ordem_trocada_fica_dentro_do_ultimo_inicio(um_banhista):
    """A borda de cima com durações diferentes: o início do último passo
    depende da ordem. Às 8h do último dia, Mel (90) primeiro poria o Thor às
    9h30 — depois do último início (9h) —; Thor (60) primeiro põe a Mel às 9h
    em ponto, que é inclusivo. A grade oferece a ordem trocada, e a força
    bruta do checkout concorda nas duas."""
    fixo = um_banhista
    banho = _cadastrar_banho(fixo.fornecedor, grande=60, pequeno=90)
    _regra(fixo.fornecedor, DiaSemana.SEXTA, 7, 18)
    carrinho = [(fixo.mel, 90), (fixo.thor, 60)]

    horario = _no(_reservaveis(fixo, banho, [fixo.mel, fixo.thor], dia=ULTIMO_DIA), local_(8, dia=ULTIMO_DIA))

    assert _plano(horario.em_sequencia) == (
        (fixo.thor, local_(8, dia=ULTIMO_DIA), fixo.a),
        (fixo.mel, local_(9, dia=ULTIMO_DIA), fixo.a),
    )
    _aceita_plano(fixo, banho, horario.em_sequencia)
    assert _algum_plano_aceito(fixo, banho, [_em_fila(local_(8, dia=ULTIMO_DIA), carrinho)]) is False


@pytest.mark.django_db
def test_a_sequencia_e_o_checkout_respondem_igual_em_todo_inicio_do_dia(um_banhista):
    """O §4.18 varrido nas DUAS direções, como no paralelo: em cada início da
    grade, alguma ordem dos dois pets é aceita pelo checkout se e só se o
    serviço oferece a sequência.

    Relógio às 9h, loja 8–14, Thor 60, Mel 90, a Amanda ocupada das 12h às
    12h30: às 9h30 cabe (a Mel termina às 12h, encostada); às 10h e às 10h30
    nenhuma ordem escapa do 12h; às 12h30 o segundo passaria das 14h; antes
    das 9h30, a janela."""
    fixo = um_banhista
    banho = _cadastrar_banho(fixo.fornecedor, grande=60, pequeno=90)
    _regra(fixo.fornecedor, DiaSemana.QUARTA, 8, 14)
    criar_agendamento(
        fixo, local_(12, dia=HOJE), local_(12, 30, HOJE), profissional=fixo.a, status=StatusAgendamento.AGENDADO
    )

    ofertas = _varrer_sequencia(fixo, banho, [(fixo.thor, 60), (fixo.mel, 90)], HOJE, _meias_horas(HOJE, 7, 14)[1:-1])

    assert set(ofertas.values()) == {(), (fixo.thor, fixo.mel)}


@pytest.mark.django_db
def test_amigo_fiel_a_sequencia_e_o_checkout_respondem_igual_em_todo_inicio(fixo):
    """A varredura no cenário do Amigo Fiel, com a Mel primeiro no carrinho:
    há início em que a ordem do carrinho vale e início em que só a trocada
    cabe — e em todos a grade e a força bruta do checkout concordam."""
    banho = _cadastrar_banho(fixo.fornecedor, grande=60, pequeno=90)
    _regra(fixo.fornecedor, DiaSemana.SEGUNDA, 9, 13, profissional=fixo.a)
    criar_agendamento(fixo, local_(12), local_(13), profissional=fixo.a2, status=StatusAgendamento.AGENDADO)

    ofertas = _varrer_sequencia(fixo, banho, [(fixo.mel, 90), (fixo.thor, 60)], DIA, _meias_horas(DIA, 9, 16))

    assert ofertas[local_(9)] == (fixo.mel, fixo.thor)
    assert ofertas[local_(12)] == (fixo.thor, fixo.mel)


@pytest.mark.django_db
def test_tres_pets_em_sequencia_com_um_banhista(um_banhista):
    """"Dois ou mais": às 9h, Thor, Mel e Rex um atrás do outro até 12h; às 16h
    o terceiro cairia às 18h, fora da loja, em qualquer ordem — não há sequência."""
    fixo = um_banhista
    banho = _cadastrar_banho(fixo.fornecedor)
    rex = _mel(fixo.cliente)
    pets = [fixo.thor, fixo.mel, rex]

    reservaveis = _reservaveis(fixo, banho, pets)

    as_9 = _no(reservaveis, local_(9))
    assert _plano(as_9.em_sequencia) == (
        (fixo.thor, local_(9), fixo.a),
        (fixo.mel, local_(10), fixo.a),
        (rex, local_(11), fixo.a),
    )
    _aceita_plano(fixo, banho, as_9.em_sequencia)
    assert _no(reservaveis, local_(16)).em_sequencia == ()


@pytest.mark.django_db
def test_um_pet_so_nao_tem_sequencia(um_banhista):
    """Sequência de um é o próprio `cabem` — a tela não a mostra à parte."""
    fixo = um_banhista
    banho = _cadastrar_banho(fixo.fornecedor)

    horario = _no(_reservaveis(fixo, banho, [fixo.thor]), local_(10))

    assert _plano(horario.cabem) == ((fixo.thor, local_(10), fixo.a),)
    assert horario.em_sequencia == ()


# ─── O que não é horário ───


@pytest.mark.django_db
def test_fornecedor_inativo_nao_tem_horario(fixo):
    banho = _cadastrar_banho(fixo.fornecedor)
    assert _reservaveis(fixo, banho, [fixo.thor]) != ()  # controle positivo

    fixo.fornecedor.status = Fornecedor.Status.PAUSADO
    fixo.fornecedor.save(update_fields=["status"])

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
        criar_reserva(fixo.cliente, fixo.fornecedor, [_item(fixo.thor, local_(10), outro, fixo.a)])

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
    assert (_pets(as_17.cabem), as_17.para_todos) == ((fixo.mel,), ())
    as_16_30 = _no(reservaveis, local_(16, 30))
    assert (_pets(as_16_30.cabem), _pets(as_16_30.para_todos)) == ((fixo.mel, duque), (fixo.mel, duque))
    assert _algum_plano_aceito(fixo, banho, _juntos([duque], local_(17))) is False
    _aceita_plano(fixo, banho, as_16_30.para_todos)


# ─── Três pets e isolamento ───


@pytest.mark.django_db
def test_tres_pets_e_dois_profissionais_cabe_cada_um_e_nao_os_tres(fixo):
    """O terceiro pet não pode reaproveitar o profissional do primeiro: todos
    os já usados ficam de fora, não só o do pet anterior."""
    banho = _cadastrar_banho(fixo.fornecedor)
    rex = _mel(fixo.cliente)  # outro PEQUENO do mesmo tutor, pk maior
    pets = [fixo.thor, fixo.mel, rex]

    horario = _no(_reservaveis(fixo, banho, pets), local_(10))

    assert (_pets(horario.cabem), horario.para_todos) == ((fixo.thor, fixo.mel, rex), ())
    assert _algum_plano_aceito(fixo, banho, _juntos(pets, local_(10))) is False
    _aceita_plano(fixo, banho, _no(_reservaveis(fixo, banho, [fixo.thor, fixo.mel]), local_(10)).para_todos)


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
