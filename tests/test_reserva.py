"""E2.4 — `criar_reserva`: criação da reserva, atribuição do recurso e locks
(§3.5.6, §10.2, §10.5–10.9).

Uma transação, tudo ou nada; recurso atribuído na criação, em
AGUARDANDO_PAGAMENTO — no fixo, o profissional do plano, conferido exato
(G66, T-060); no móvel, a primeira van livre por ordem de cadastro (D1); parada
travada antes de contar (D3b); profissional/van travados antes de inserir
(§10.9 E); ExclusionViolation e DeadlockDetected viram a mensagem do §10.6.

Hora de PAREDE (America/Sao_Paulo) numa data fixa — 21/09/2026, segunda —
conferida em UTC (§4.3). O relógio é congelado em 16/09/2026 12:00 UTC
(9h local) pela fixture `relogio`: a antecedência (D) compara com ele.
"""

import datetime
import threading
from types import SimpleNamespace

import pytest
from django.contrib.auth import get_user_model
from django.db import IntegrityError, OperationalError, connection
from django.db.models import Q
from django.test.utils import CaptureQueriesContext
from psycopg.errors import CheckViolation, DeadlockDetected, ExclusionViolation

import agendamentos.services.reserva as servico
from agendamentos.models import (
    STATUS_ATIVOS,
    Agendamento,
    AgendamentoEvento,
    AtorTipo,
    Bloqueio,
    DiaSemana,
    Origem,
    ParadaMovel,
    Reserva,
    StatusAgendamento,
    TipoEvento,
)
from agendamentos.services.disponibilidade import BloqueioComReserva, criar_bloqueio, criar_regra_disponibilidade
from agendamentos.services.eventos import transicionar
from agendamentos.services.parada_movel import VanComAgendamento, declarar_parada, desativar_van, editar_parada
from agendamentos.services.reserva import (
    HorarioIndisponivel,
    HorarioOcupado,
    ItemFixo,
    ItemMovel,
    PetJaAgendado,
    ReservaInvalida,
    criar_reserva,
)
from catalogo.models import AplicabilidadeServico, ItemCatalogo, PrecoServico, Servico
from contas.models import PerfilCliente
from fornecedores.models import AtendimentoRegiao, Fornecedor, PoliticaCondicao, Profissional, Van
from nucleo.parametros import REGISTRO, Parametro, parametro
from nucleo.tempo import fuso_parede
from pets.models import Raca
from pets.services import criar_pet, pet_e_idoso
from regioes.models import Regiao
from tests.apoio_agenda import HOJE, corrida, em_thread, endereco_em, ocupar
from tests.apoio_celular import celular_unico

DIA = datetime.date(2026, 9, 21)  # segunda-feira


def local_(hora, minuto=0, dia=DIA):
    """Hora de parede numa data, no fuso do projeto — compara por instante."""
    return datetime.datetime.combine(dia, datetime.time(hora, minuto), tzinfo=fuso_parede())


def _banho():
    """Buscado sob demanda — não há banco na hora da coleção dos testes."""
    return Servico.objects.get(slug="banho")


def _cadastrar_servico(fornecedor, slug="banho"):
    """§3.4.3 (E3.2a) — o mínimo de catálogo para `compor_atendimento` achar
    célula em todo teste que usa o helper `item_fixo`/`item_movel` padrão:
    banho (ou o `slug` pedido — G48, E3.x5), 60 min, nos dois portes que os pets deste arquivo assumem — Thor
    (30kg → GRANDE) e Mel/Rex/segundo_pet (8kg → PEQUENO), sempre CURTO
    (Labrador). Buffer do fornecedor fica 0 (default do model), então o
    composto bate exatamente com o antigo `duracao=60`."""
    item = ItemCatalogo.objects.create(fornecedor=fornecedor, servico=Servico.objects.get(slug=slug))
    for porte in ("GRANDE", "PEQUENO"):
        PrecoServico.objects.create(
            item_catalogo=item,
            especie="CAO",
            porte=porte,
            pelagem="CURTO",
            modo=PrecoServico.Modo.COBRADO,
            preco_centavos=9000,
            duracao_minutos=60,
        )
    return item


def _cadastrar_banho(fornecedor):
    return _cadastrar_servico(fornecedor, "banho")


@pytest.fixture
def fixo(agenda, relogio):
    """Fixo da empresa A aberto 9–18 na segunda, com `a` (Amanda, id menor) e
    `a2` (Rafael) — a D1 escolhe pelo id."""
    criar_regra_disponibilidade(agenda.fornecedor_a_fixo, DiaSemana.SEGUNDA, datetime.time(9), datetime.time(18))
    _cadastrar_banho(agenda.fornecedor_a_fixo)
    return SimpleNamespace(
        **vars(agenda), fornecedor=agenda.fornecedor_a_fixo, a=agenda.profissional_a, a2=agenda.profissional_a2
    )


@pytest.fixture
def movel(agenda, relogio):
    """Móvel da empresa A com TRÊS vans (`van_a` + duas) e uma segunda cidade
    coberta (`outra`) — a mesma da E2.3."""
    f = agenda.fornecedor_a_movel
    _cadastrar_banho(f)
    van2 = Van.objects.create(fornecedor=f, apelido="Van 2", placa="AAA0A02")
    van3 = Van.objects.create(fornecedor=f, apelido="Van 3", placa="AAA0A03")
    outra = Regiao.objects.create(nome="Outra Cidade", uf="SP", tipo=Regiao.Tipo.CIDADE)
    AtendimentoRegiao.objects.create(fornecedor=f, regiao=outra, tipo=AtendimentoRegiao.Tipo.ATENDIMENTO_MOVEL)
    return SimpleNamespace(**vars(agenda), fornecedor=f, vans=[agenda.van_a, van2, van3], cidade=agenda.regiao, outra=outra)


def segundo_pet(cliente, nome="Mel"):
    return criar_pet(
        cliente=cliente,
        nome=nome,
        especie="CAO",
        raca=Raca.objects.get(nome="Labrador Retriever", especie="CAO"),
        peso_kg="8.00",
        data_nascimento=datetime.date(2023, 1, 1),
    )


def outro_cliente(username="tutor2", regiao=None):
    """Um segundo tutor com um pet — o "outro cliente" das corridas. Com
    `regiao`, ganha também um endereço nela: é o que a reserva do móvel pede
    (§3.6.10); no fixo o endereço não existe."""
    cliente = PerfilCliente.objects.create(
        user=get_user_model().objects.create_user(username=username), telefone=celular_unico()
    )
    endereco = endereco_em(cliente, regiao) if regiao is not None else None
    return SimpleNamespace(cliente=cliente, pet=segundo_pet(cliente, nome="Rex"), endereco=endereco)


def item_fixo(pet, hora, minuto=0, servicos=None, dia=DIA, profissional=None, **campos):
    """O plano mais comum dos testes deste arquivo: a Amanda (`fixo.a`). Quem
    precisa de outro profissional — paralelo, corrida — passa `profissional=`.
    Desde a T-060 o checkout do fixo não atribui: confere o plano (G66)."""
    return ItemFixo(
        pet=pet,
        inicio=local_(hora, minuto, dia),
        servicos=servicos or [_banho()],
        profissional=profissional or Profissional.objects.get(nome="Amanda"),
        **campos,
    )


def item_movel(pet, parada, servicos=None, **campos):
    return ItemMovel(pet=pet, parada=parada, servicos=servicos or [_banho()], **campos)


def declarar(movel, hora, vagas, regiao=None, dia=DIA, minuto=0):
    return declarar_parada(
        ParadaMovel(
            fornecedor=movel.fornecedor,
            regiao=regiao or movel.cidade,
            data=dia,
            horario_inicio=datetime.time(hora, minuto),
            vagas=vagas,
        )
    )


def contagem():
    return Reserva.objects.count(), Agendamento.objects.count()


# ─── a–d — fixo: o plano (G66, T-060), multi-pet paralelo e sequencial ───


@pytest.mark.django_db
def test_fixo_um_pet_fica_com_o_profissional_do_plano_e_o_segundo_cliente_no_mesmo_e_recusado(fixo):
    """O checkout confere o plano, não atribui: o segundo tutor com a Amanda
    no plano recebe a mensagem do §10.6 — mesmo com o Rafael livre — e com o
    Rafael no plano passa."""
    reserva = criar_reserva(fixo.cliente, fixo.fornecedor, [item_fixo(fixo.pet, 10)])

    assert (reserva.fornecedor, reserva.cliente) == (fixo.fornecedor, fixo.cliente)
    [agendamento] = reserva.agendamentos.all()
    assert agendamento.status == StatusAgendamento.AGUARDANDO_PAGAMENTO
    assert agendamento.pet == fixo.pet
    assert agendamento.profissional == fixo.a
    assert (agendamento.van, agendamento.parada_movel) == (None, None)
    assert (agendamento.inicio, agendamento.fim) == (local_(10), local_(11))

    outro = outro_cliente()
    antes = contagem()
    with pytest.raises(HorarioOcupado) as excinfo:
        criar_reserva(outro.cliente, fixo.fornecedor, [item_fixo(outro.pet, 10)])
    assert str(excinfo.value) == "Esse horário acabou de ser ocupado."
    assert contagem() == antes
    [do_outro] = criar_reserva(
        outro.cliente, fixo.fornecedor, [item_fixo(outro.pet, 10, profissional=fixo.a2)]
    ).agendamentos.all()
    assert do_outro.profissional == fixo.a2


@pytest.mark.django_db
def test_fixo_profissional_do_plano_ocupado_e_a_mensagem_do_10_6_sem_nada_criado(fixo):
    ocupar(fixo, local_(10), local_(11), profissional=fixo.a2)  # AGUARDANDO_PAGAMENTO ocupa
    antes = contagem()

    with pytest.raises(HorarioOcupado) as excinfo:
        criar_reserva(fixo.cliente, fixo.fornecedor, [item_fixo(fixo.pet, 10, profissional=fixo.a2)])

    assert str(excinfo.value) == "Esse horário acabou de ser ocupado."
    assert contagem() == antes


@pytest.mark.django_db
def test_fixo_multi_pet_paralelo_dois_profissionais_e_tudo_ou_nada(fixo):
    """`multiplos-pets.md` §3.1 — dois recursos livres às 10h. Às 14h o
    Rafael do plano está ocupado: o Thor, com a Amanda, entra primeiro (D4) e
    é desfeito junto — nem o primeiro pet fica agendado (§10.5)."""
    mel = segundo_pet(fixo.cliente)

    reserva = criar_reserva(
        fixo.cliente, fixo.fornecedor, [item_fixo(fixo.pet, 10), item_fixo(mel, 10, profissional=fixo.a2)]
    )
    assert {ag.pet: ag.profissional for ag in reserva.agendamentos.all()} == {fixo.pet: fixo.a, mel: fixo.a2}

    ocupar(fixo, local_(14), local_(15), profissional=fixo.a2, status=StatusAgendamento.AGENDADO)
    antes = contagem()
    with pytest.raises(HorarioOcupado):
        criar_reserva(
            fixo.cliente, fixo.fornecedor, [item_fixo(fixo.pet, 14), item_fixo(mel, 14, profissional=fixo.a2)]
        )
    assert contagem() == antes


@pytest.mark.django_db
def test_fixo_plano_com_o_mesmo_profissional_em_dois_pets_ao_mesmo_tempo_e_recusado(fixo):
    """Um plano que a grade não ofereceria (a Amanda nos dois, às 10h): a
    releitura sob o lock enxerga o agendamento que esta reserva acabou de
    inserir, e a reserva inteira cai com a mensagem — sem 500, sem metade."""
    mel = segundo_pet(fixo.cliente)
    antes = contagem()

    with pytest.raises(HorarioOcupado):
        criar_reserva(fixo.cliente, fixo.fornecedor, [item_fixo(fixo.pet, 10), item_fixo(mel, 10)])

    assert contagem() == antes


@pytest.mark.django_db
@pytest.mark.parametrize("qual", ["de_outro_pet_shop", "nenhum"])
def test_fixo_plano_sem_profissional_desta_loja_e_recusado_antes_de_qualquer_lock(fixo, monkeypatch, qual):
    """§16.1 — o plano nomeia o profissional; o de outra empresa (ou nenhum)
    é recusado em `_validar`, com mensagem e não 500, sem `FOR UPDATE` e sem
    gravar nada."""
    travados = _registrando_travas(monkeypatch)
    profissional = fixo.profissional_b if qual == "de_outro_pet_shop" else None
    item = ItemFixo(pet=fixo.pet, inicio=local_(10), servicos=[_banho()], profissional=profissional)
    antes = contagem()

    with pytest.raises(ReservaInvalida, match="não está mais aberto"):
        criar_reserva(fixo.cliente, fixo.fornecedor, [item])

    assert (contagem(), travados) == (antes, [])
    # Controle: o mesmo pedido com a Amanda, desta loja, trava a Amanda e passa.
    assert criar_reserva(fixo.cliente, fixo.fornecedor, [item_fixo(fixo.pet, 10)]).pk is not None
    assert travados == [fixo.a]


def _registrando_travas(monkeypatch):
    """Embrulha `_travar_profissional`: a lista devolvida guarda, na ordem,
    quem a criação tentou travar."""
    travar = servico._travar_profissional
    travados = []

    def registra_e_trava(profissional, fornecedor):
        travados.append(profissional)
        return travar(profissional, fornecedor)

    monkeypatch.setattr(servico, "_travar_profissional", registra_e_trava)
    return travados


@pytest.mark.django_db
@pytest.mark.parametrize("o_que_mudou", ["apagado", "movido_para_outra_loja"])
def test_fixo_profissional_do_plano_que_sumiu_da_loja_e_a_mensagem_e_nao_500(fixo, o_que_mudou):
    """Entre a grade e o checkout o dono apaga a Bia (sem agendamento, o
    Admin deixa) ou a move para a loja da empresa B. O plano chega com o
    objeto velho — `_validar` não percebe —, e a trava, escopada nesta loja,
    não acha a linha: *"Esse horário acabou de ser ocupado"*, nada gravado, e
    nenhum `FOR UPDATE` na linha de outra empresa."""
    bia = Profissional.objects.create(fornecedor=fixo.fornecedor, nome="Bia", funcao=Profissional.Funcao.ATENDE)
    item = item_fixo(fixo.pet, 10, profissional=bia)
    if o_que_mudou == "apagado":
        Profissional.objects.filter(pk=bia.pk).delete()
    else:
        Profissional.objects.filter(pk=bia.pk).update(fornecedor=fixo.fornecedor_b_fixo)
    antes = contagem()

    with pytest.raises(HorarioOcupado):
        criar_reserva(fixo.cliente, fixo.fornecedor, [item])

    assert contagem() == antes


@pytest.mark.django_db
def test_fixo_motorista_no_plano_e_recusado(fixo):
    """Quem DIRIGE não dá banho (§3.2): mesmo desta loja, ele não está entre
    os livres da grade, e o plano com ele é recusado — o controle é a Amanda,
    no mesmo horário."""
    motorista = Profissional.objects.create(
        fornecedor=fixo.fornecedor, nome="Zé", funcao=Profissional.Funcao.DIRIGE
    )
    antes = contagem()

    with pytest.raises(HorarioOcupado):
        criar_reserva(fixo.cliente, fixo.fornecedor, [item_fixo(fixo.pet, 10, profissional=motorista)])

    assert contagem() == antes
    assert criar_reserva(fixo.cliente, fixo.fornecedor, [item_fixo(fixo.pet, 10)]).pk is not None


@pytest.mark.django_db
def test_fixo_plano_trocado_trava_em_ordem_de_profissional_d4(fixo, monkeypatch):
    """§10.8 D4 — inserções em `(inicio, recurso_id)`. O plano trocado do G66
    (Thor, pk menor, com o Rafael; Mel com a Amanda, no mesmo início) trava a
    Amanda primeiro: a ordem é a do recurso, não a do pet — a mesma do
    bloqueio da loja, que trava todos por id."""
    travados = _registrando_travas(monkeypatch)
    mel = segundo_pet(fixo.cliente)

    criar_reserva(
        fixo.cliente, fixo.fornecedor, [item_fixo(fixo.pet, 10, profissional=fixo.a2), item_fixo(mel, 10)]
    )

    assert fixo.pet.pk < mel.pk and fixo.a.pk < fixo.a2.pk  # a premissa do cenário
    assert travados == [fixo.a, fixo.a2]


@pytest.mark.django_db
def test_fixo_colisao_que_escapa_a_releitura_cai_na_constraint_e_vira_a_mensagem(fixo, monkeypatch):
    """Sem o savepoint por candidato, a `ExclusionViolation` do INSERT sobe:
    a releitura é forçada a dizer que o Rafael está livre, a constraint
    IMMEDIATE recusa o INSERT, e a tradução dá a mensagem do §10.6 — sem 500
    e sem nada gravado. É o backstop da §4.19 com prova."""
    ocupar(fixo, local_(10), local_(11), profissional=fixo.a2, status=StatusAgendamento.AGENDADO)
    monkeypatch.setattr(servico, "_profissionais_livres", lambda *_: [fixo.a2])
    antes = contagem()

    with pytest.raises(HorarioOcupado) as excinfo:
        criar_reserva(fixo.cliente, fixo.fornecedor, [item_fixo(fixo.pet, 10, profissional=fixo.a2)])

    assert str(excinfo.value) == "Esse horário acabou de ser ocupado."
    assert isinstance(excinfo.value.__cause__.__cause__, ExclusionViolation)
    assert contagem() == antes


@pytest.mark.django_db
def test_fixo_multi_pet_sequencial_pode_ser_o_mesmo_profissional(fixo):
    """Itens fora de ordem de propósito: o serviço ordena por (inicio, profissional, pet)."""
    mel = segundo_pet(fixo.cliente)

    reserva = criar_reserva(fixo.cliente, fixo.fornecedor, [item_fixo(mel, 11), item_fixo(fixo.pet, 10)])

    por_pet = {ag.pet: ag for ag in reserva.agendamentos.all()}
    assert por_pet[fixo.pet].profissional == por_pet[mel].profissional == fixo.a
    assert por_pet[fixo.pet].fim == por_pet[mel].inicio == local_(11)


# ─── h — antecedência (3.5.7, §10.9 D) ───


@pytest.mark.django_db
def test_antecedencia_29_min_recusa_30_passa_e_31_dias_recusa(fixo, relogio):
    for dia in DiaSemana:
        if dia != DiaSemana.SEGUNDA:
            criar_regra_disponibilidade(fixo.fornecedor, dia, datetime.time(9), datetime.time(18))

    antes = contagem()
    relogio.momento = local_(9, 1, HOJE)
    with pytest.raises(ReservaInvalida) as excinfo:
        criar_reserva(fixo.cliente, fixo.fornecedor, [item_fixo(fixo.pet, 9, 30, dia=HOJE)])
    assert "30 minutos" in str(excinfo.value)
    assert contagem() == antes

    relogio.momento = local_(9, 0, HOJE)
    assert criar_reserva(fixo.cliente, fixo.fornecedor, [item_fixo(fixo.pet, 9, 30, dia=HOJE)]).pk is not None

    daqui_a_31_dias = HOJE + datetime.timedelta(days=31)
    with pytest.raises(ReservaInvalida) as excinfo:
        criar_reserva(fixo.cliente, fixo.fornecedor, [item_fixo(fixo.pet, 9, 30, dia=daqui_a_31_dias)])
    assert "30 dias" in str(excinfo.value)

    daqui_a_30_dias = HOJE + datetime.timedelta(days=30)
    assert criar_reserva(fixo.cliente, fixo.fornecedor, [item_fixo(fixo.pet, 9, dia=daqui_a_30_dias)]).pk is not None


# ─── i — desativado entre a leitura e o lock ───


@pytest.mark.django_db
def test_profissional_do_plano_desativado_entre_a_leitura_e_o_lock_e_recusado(fixo, monkeypatch):
    """A reconferência depois do FOR UPDATE (§10.9 E) é o que pega: a grade
    tinha posto a Amanda no plano. Desde a T-060 a reserva não cai no Rafael —
    o plano não vale mais, e o tutor relê a grade."""
    travar = servico._travar_profissional

    def desativa_e_trava(profissional, fornecedor):
        Profissional.objects.filter(pk=fixo.a.pk).update(ativo=False)
        return travar(profissional, fornecedor)

    monkeypatch.setattr(servico, "_travar_profissional", desativa_e_trava)
    antes = contagem()

    with pytest.raises(HorarioOcupado):
        criar_reserva(fixo.cliente, fixo.fornecedor, [item_fixo(fixo.pet, 10)])

    assert contagem() == antes
    assert not Agendamento.objects.filter(profissional__ativo=False, status__in=STATUS_ATIVOS).exists()


# ─── k — tradução (§10.6) ───


@pytest.mark.django_db
@pytest.mark.parametrize(
    "erro_django, causa",
    [(IntegrityError, ExclusionViolation), (OperationalError, DeadlockDetected)],
    ids=["exclusion", "deadlock"],
)
def test_traducao_exclusion_e_deadlock_viram_a_mensagem_do_10_6(fixo, monkeypatch, erro_django, causa):
    def estoura():
        raise erro_django("simulado") from causa("simulado")

    monkeypatch.setattr(servico, "constraints_imediatas", estoura)
    antes = contagem()

    with pytest.raises(HorarioOcupado) as excinfo:
        criar_reserva(fixo.cliente, fixo.fornecedor, [item_fixo(fixo.pet, 10)])

    assert str(excinfo.value) == "Esse horário acabou de ser ocupado."
    assert isinstance(excinfo.value.__cause__.__cause__, causa)  # a causa crua fica no log
    assert contagem() == antes


@pytest.mark.django_db
def test_outra_integrity_error_nao_e_traduzida(fixo, monkeypatch):
    """O controle: bug de programação (CHECK) não se esconde atrás de mensagem amigável."""

    def estoura():
        raise IntegrityError("simulado") from CheckViolation("simulado")

    monkeypatch.setattr(servico, "constraints_imediatas", estoura)

    with pytest.raises(IntegrityError):
        criar_reserva(fixo.cliente, fixo.fornecedor, [item_fixo(fixo.pet, 10)])


# ─── validações amigáveis (§4.19) ───


def _pet_de_outro(fixo):
    return outro_cliente().cliente, fixo.fornecedor, [item_fixo(fixo.pet, 10)], "não é um pet seu"


def _item_movel_em_fixo(fixo):
    return fixo.cliente, fixo.fornecedor, [item_movel(fixo.pet, fixo.parada_a)], "não bate"


def _fornecedor_inativo(fixo):
    Fornecedor.objects.filter(pk=fixo.fornecedor.pk).update(status=Fornecedor.Status.PAUSADO)
    fixo.fornecedor.refresh_from_db()
    return fixo.cliente, fixo.fornecedor, [item_fixo(fixo.pet, 10)], "não está recebendo"


def _pet_repetido(fixo):
    return fixo.cliente, fixo.fornecedor, [item_fixo(fixo.pet, 10), item_fixo(fixo.pet, 11)], "uma vez"


def _dois_dias(fixo):
    mel = segundo_pet(fixo.cliente)
    terca = DIA + datetime.timedelta(days=1)
    return fixo.cliente, fixo.fornecedor, [item_fixo(fixo.pet, 10), item_fixo(mel, 10, dia=terca)], "mesmo dia"


def _sem_itens(fixo):
    return fixo.cliente, fixo.fornecedor, [], "pelo menos um pet"


def _composicao_celula_ausente(fixo):
    """R1, §3.4.9 — hidratação nunca foi cadastrada no fornecedor: a recusa
    de `compor_atendimento` sobe como `ReservaInvalida` antes de qualquer
    lock, pela mesma porta das outras validações amigáveis."""
    hidratacao = Servico.objects.get(slug="hidratacao")
    return fixo.cliente, fixo.fornecedor, [item_fixo(fixo.pet, 10, servicos=[hidratacao])], "não oferece"


def _composicao_servico_bloqueado(fixo):
    """G48 (E3.x5) — tosa na máquina é bloqueada em cão de pelo curto (§5.7): a
    célula existe, criada à mão, e o serviço não se vende."""
    maquina = Servico.objects.get(slug="tosa-maquina")
    _cadastrar_servico(fixo.fornecedor, "tosa-maquina")
    return fixo.cliente, fixo.fornecedor, [item_fixo(fixo.pet, 10, servicos=[maquina])], "não oferece"


def _composicao_servico_inativo(fixo):
    """G48 (E3.x5) — serviço desativado pela plataforma com célula ainda viva."""
    hidratacao = Servico.objects.get(slug="hidratacao")
    _cadastrar_servico(fixo.fornecedor, "hidratacao")
    Servico.objects.filter(pk=hidratacao.pk).update(ativo=False)
    return fixo.cliente, fixo.fornecedor, [item_fixo(fixo.pet, 10, servicos=[hidratacao])], "não oferece"


def _composicao_condicao_nao_atendida(fixo):
    """R3 — a política nasce com `atende=False` (§4.9); pet agressivo sem
    que o fornecedor tenha revisado a política recusa nomeando a condição."""
    fixo.pet.agressivo = True
    fixo.pet.save()
    return fixo.cliente, fixo.fornecedor, [item_fixo(fixo.pet, 10)], "condição"


@pytest.mark.django_db
@pytest.mark.parametrize(
    "montar",
    [
        _pet_de_outro,
        _item_movel_em_fixo,
        _fornecedor_inativo,
        _pet_repetido,
        _dois_dias,
        _sem_itens,
        _composicao_celula_ausente,
        _composicao_servico_bloqueado,
        _composicao_servico_inativo,
        _composicao_condicao_nao_atendida,
    ],
    ids=[
        "pet_de_outro",
        "item_movel_em_fixo",
        "fornecedor_inativo",
        "pet_repetido",
        "dois_dias",
        "sem_itens",
        "composicao_celula_ausente",
        "composicao_servico_bloqueado",
        "composicao_servico_inativo",
        "composicao_condicao_nao_atendida",
    ],
)
def test_validacao_amigavel_nao_cria_nada(fixo, montar):
    cliente, fornecedor, itens, trecho = montar(fixo)
    antes = contagem()

    with pytest.raises(ReservaInvalida) as excinfo:
        criar_reserva(cliente, fornecedor, itens)

    assert trecho in str(excinfo.value)
    assert contagem() == antes


@pytest.mark.django_db
@pytest.mark.parametrize("status", ["RASCUNHO", "EM_ANALISE", "RECUSADO", "PAUSADO"])
def test_fornecedor_que_nao_esta_aprovado_nao_recebe_reserva(fixo, status):
    """§17.11.19 A6, D18 (T-069) — só `APROVADO` recebe reserva nova."""
    Fornecedor.objects.filter(pk=fixo.fornecedor.pk).update(status=status)
    fixo.fornecedor.refresh_from_db()
    antes = contagem()

    with pytest.raises(ReservaInvalida, match="não está recebendo"):
        criar_reserva(fixo.cliente, fixo.fornecedor, [item_fixo(fixo.pet, 10)])

    assert contagem() == antes


@pytest.mark.django_db
def test_pausar_nao_altera_a_reserva_existente(fixo):
    """§17.11.19 D18 — pausar só tira da busca e impede reserva NOVA: a reserva
    marcada, os agendamentos dela e o horário continuam como estavam. E voltar a
    `APROVADO` reabre a reserva nova (controle)."""
    from fornecedores.services import pausar, reativar

    reserva = criar_reserva(fixo.cliente, fixo.fornecedor, [item_fixo(fixo.pet, 10)])
    agendamentos = list(reserva.agendamentos.order_by("pk").values("pk", "status", "inicio", "fim", "profissional_id"))
    reserva_antes = Reserva.objects.filter(pk=reserva.pk).values().get()
    equipe = get_user_model().objects.create_user(username="equipe_pausa", is_staff=True)

    pausar(fixo.fornecedor, equipe)

    assert list(reserva.agendamentos.order_by("pk").values("pk", "status", "inicio", "fim", "profissional_id")) == agendamentos
    assert Reserva.objects.filter(pk=reserva.pk).values().get() == reserva_antes
    mel = segundo_pet(fixo.cliente)
    with pytest.raises(ReservaInvalida, match="não está recebendo"):
        criar_reserva(fixo.cliente, fixo.fornecedor, [item_fixo(mel, 14)])

    reativar(fixo.fornecedor, equipe)
    criar_reserva(fixo.cliente, fixo.fornecedor, [item_fixo(mel, 14)])


@pytest.mark.django_db
def test_reserva_com_instancia_de_antes_da_pausa_e_recusada(fixo):
    """T-069 — a instância em memória ainda diz `APROVADO` (a view a leu antes),
    mas a equipe já pausou: `criar_reserva` relê o status gravado na transação."""
    from fornecedores.services import pausar

    copia_antiga = Fornecedor.objects.get(pk=fixo.fornecedor.pk)
    pausar(fixo.fornecedor, get_user_model().objects.create_user(username="equipe_corrida", is_staff=True))
    assert copia_antiga.aprovado  # a instância desatualizada passaria em `_validar`
    antes = contagem()

    with pytest.raises(ReservaInvalida, match="não está recebendo"):
        criar_reserva(fixo.cliente, copia_antiga, [item_fixo(fixo.pet, 10)])

    assert contagem() == antes


@pytest.mark.django_db
def test_criacao_roda_set_constraints_all_immediate_antes_do_primeiro_insert(fixo):
    """§10.8 D1 e §10.9 — TODAS imediatas, não só as duas de §10.2: adiada, a
    colisão só apareceria no COMMIT, sem chance de tentar o próximo candidato;
    e a FK adiada (o padrão do Django) pegaria o KEY SHARE do Fornecedor no
    COMMIT, fora da ordem da cadeia — deadlock com quem segura FOR UPDATE nele.
    O primeiro INSERT é a Reserva: é ela que põe a FK do Fornecedor no topo."""
    with CaptureQueriesContext(connection) as capturadas:
        criar_reserva(fixo.cliente, fixo.fornecedor, [item_fixo(fixo.pet, 10)])

    sqls = [consulta["sql"] for consulta in capturadas.captured_queries]
    posicao_set = sqls.index("SET CONSTRAINTS ALL IMMEDIATE")
    posicao_insert = next(i for i, sql in enumerate(sqls) if sql.startswith("INSERT"))
    assert posicao_set < posicao_insert
    assert sqls[posicao_insert].startswith('INSERT INTO "agendamentos_reserva"')


@pytest.mark.django_db
def test_composicao_recusada_nao_bloqueia_nem_grava_nada(fixo):
    """§3.4.9, §10.7 (E3.2a) — a recusa de `compor_atendimento` (R1) sobe
    ANTES do primeiro `FOR UPDATE`: nenhum lock aparece no SQL capturado, e
    nada fica no banco. Não basta provar "nada foi criado" (isso já vale
    para qualquer `ReservaInvalida`) — aqui a prova é que a composição roda
    fora da janela do lock, como o §10.7 exige."""
    hidratacao = Servico.objects.get(slug="hidratacao")
    antes = contagem()

    with CaptureQueriesContext(connection) as capturadas:
        with pytest.raises(ReservaInvalida, match="[Hh]idrata"):
            criar_reserva(fixo.cliente, fixo.fornecedor, [item_fixo(fixo.pet, 10, servicos=[hidratacao])])

    sqls = [consulta["sql"] for consulta in capturadas.captured_queries]
    assert not any("FOR UPDATE" in sql for sql in sqls)
    assert not any(sql.startswith('INSERT INTO "agendamentos_reserva"') for sql in sqls)
    assert contagem() == antes


# ─── G48 — serviço bloqueado ou desativado (E3.x5) ───


def _sem_bloqueio(servico):
    AplicabilidadeServico.objects.filter(servico=servico, especie="CAO", pelagem="CURTO").delete()


@pytest.mark.django_db
def test_servico_bloqueado_recusa_antes_do_lock_e_sem_o_bloqueio_a_mesma_reserva_conclui(fixo):
    """A recusa de `compor_atendimento` sobe antes do primeiro `FOR UPDATE`
    (§10.7): serviço bloqueado não trava recurso nenhum. O controle prova que é
    o bloqueio que recusa — tirado ele, a MESMA reserva sai, congelada normal."""
    maquina = Servico.objects.get(slug="tosa-maquina")
    _cadastrar_servico(fixo.fornecedor, "tosa-maquina")
    antes = contagem()

    with CaptureQueriesContext(connection) as capturadas:
        with pytest.raises(ReservaInvalida, match=maquina.nome):
            criar_reserva(fixo.cliente, fixo.fornecedor, [item_fixo(fixo.pet, 10, servicos=[maquina])])

    sqls = [consulta["sql"] for consulta in capturadas.captured_queries]
    assert not any("FOR UPDATE" in sql for sql in sqls)
    assert not any(sql.startswith("INSERT") for sql in sqls)
    assert contagem() == antes

    _sem_bloqueio(maquina)
    reserva = criar_reserva(fixo.cliente, fixo.fornecedor, [item_fixo(fixo.pet, 10, servicos=[maquina])])
    [agendamento] = reserva.agendamentos.all()
    assert agendamento.valor_centavos == 9000
    assert [item.nome for item in agendamento.itens.all()] == [maquina.nome]


@pytest.mark.django_db
def test_movel_tambem_recusa_servico_bloqueado_e_sem_o_bloqueio_conclui(movel):
    maquina = Servico.objects.get(slug="tosa-maquina")
    _cadastrar_servico(movel.fornecedor, "tosa-maquina")
    itens = [item_movel(movel.pet, movel.parada_a, servicos=[maquina])]
    antes = contagem()

    with pytest.raises(ReservaInvalida, match=maquina.nome):
        criar_reserva(movel.cliente, movel.fornecedor, itens, endereco=movel.endereco)

    assert contagem() == antes

    _sem_bloqueio(maquina)
    reserva = criar_reserva(movel.cliente, movel.fornecedor, itens, endereco=movel.endereco)
    assert reserva.agendamentos.count() == 1


# ─── j — o tamanho da observação (E3.x4, §4.19: regra de entrada, sem CHECK) ───


@pytest.mark.django_db
def test_observacao_no_limite_passa_e_um_caractere_acima_e_recusado_sem_nada_criado(fixo):
    limite = parametro("OBSERVACAO_MAX_CARACTERES")
    antes = contagem()

    with CaptureQueriesContext(connection) as capturadas:
        with pytest.raises(ReservaInvalida) as excinfo:
            criar_reserva(fixo.cliente, fixo.fornecedor, [item_fixo(fixo.pet, 10, observacao="a" * (limite + 1))])

    assert str(excinfo.value) == f"A observação de Thor tem {limite + 1} caracteres; o máximo é {limite}."
    # Recusa de entrada: sobe antes de qualquer lock e de qualquer INSERT (§10.7).
    sqls = [consulta["sql"] for consulta in capturadas.captured_queries]
    assert not any("FOR UPDATE" in sql for sql in sqls)
    assert not any(sql.startswith("INSERT") for sql in sqls)
    assert contagem() == antes

    # Controle: exatamente no limite passa, e o texto chega inteiro.
    reserva = criar_reserva(fixo.cliente, fixo.fornecedor, [item_fixo(fixo.pet, 10, observacao="a" * limite)])
    [agendamento] = reserva.agendamentos.all()
    assert len(agendamento.observacao_atendimento) == limite


@pytest.mark.django_db
def test_o_limite_da_observacao_conta_depois_do_strip(fixo):
    """O que se grava é o texto sem as bordas; espaço em volta não pode
    recusar quem escreveu exatamente o máximo."""
    limite = parametro("OBSERVACAO_MAX_CARACTERES")

    reserva = criar_reserva(
        fixo.cliente, fixo.fornecedor, [item_fixo(fixo.pet, 10, observacao="  " + "a" * limite + "  ")]
    )

    [agendamento] = reserva.agendamentos.all()
    assert agendamento.observacao_atendimento == "a" * limite


@pytest.mark.django_db
def test_observacao_grande_de_um_pet_recusa_a_reserva_inteira_e_nomeia_o_pet(fixo):
    """Tudo ou nada (§10.5): a observação boa do Thor não faz a reserva
    nascer pela metade, e a mensagem diz de quem é o texto grande."""
    mel = segundo_pet(fixo.cliente)
    limite = parametro("OBSERVACAO_MAX_CARACTERES")
    antes = contagem()

    with pytest.raises(ReservaInvalida, match="observação de Mel"):
        criar_reserva(
            fixo.cliente,
            fixo.fornecedor,
            [item_fixo(fixo.pet, 10, observacao="tosa bem baixinha"), item_fixo(mel, 10, observacao="a" * (limite + 1))],
        )

    assert contagem() == antes


@pytest.mark.django_db
def test_movel_tambem_recusa_observacao_acima_do_limite(movel):
    limite = parametro("OBSERVACAO_MAX_CARACTERES")
    antes = contagem()

    with pytest.raises(ReservaInvalida, match="observação de Thor"):
        criar_reserva(
            movel.cliente,
            movel.fornecedor,
            [item_movel(movel.pet, movel.parada_a, observacao="a" * (limite + 1))],
            endereco=movel.endereco,
        )

    assert contagem() == antes


@pytest.mark.django_db
def test_pet_idoso_na_data_do_atendimento_tem_o_acrescimo_no_fim(fixo):
    """R4, §3.4.9 — o fornecedor passa a atender IDOSO com acréscimo; um cão
    GRANDE nascido em 2015 já é idoso em 21/09/2026 (limiar de 8 anos,
    §3.3.2). `fim` reflete a duração composta: 60 (banho) + 15 (acréscimo) =
    75 → sobe para 90 na grade — a prova de que `criar_reserva` usa a
    composição de ponta a ponta, não só valida com ela."""
    PoliticaCondicao.objects.filter(fornecedor=fixo.fornecedor, condicao__slug="IDOSO").update(
        atende=True, acrescimo_minutos=15
    )
    idoso = criar_pet(
        cliente=fixo.cliente,
        nome="Duque",
        especie="CAO",
        raca=Raca.objects.get(nome="Labrador Retriever", especie="CAO"),
        peso_kg="30.00",
        data_nascimento=datetime.date(2015, 1, 1),
    )
    assert idoso.porte == "GRANDE"

    [agendamento] = criar_reserva(fixo.cliente, fixo.fornecedor, [item_fixo(idoso, 10)]).agendamentos.all()

    assert (agendamento.inicio, agendamento.fim) == (local_(10), local_(10) + datetime.timedelta(minutes=90))


# ─── e–g — móvel: D1, A, B, D3b, F ───


@pytest.mark.django_db
def test_movel_um_pet_pega_a_van_de_menor_id_com_parada_e_fim_da_vaga(movel):
    """A — o agendamento ocupa a vaga inteira (60 min na fixture), não a
    duração composta do serviço. B — serviço maior que a vaga é recusado,
    com a duração COMPOSTA (banho + corte de unhas = 90 min)."""
    p = declarar(movel, 15, 2)

    [agendamento] = criar_reserva(
        movel.cliente, movel.fornecedor, [item_movel(movel.pet, p)], endereco=movel.endereco
    ).agendamentos.all()

    assert agendamento.status == StatusAgendamento.AGUARDANDO_PAGAMENTO
    assert agendamento.van == movel.vans[0]
    assert agendamento.parada_movel == p
    assert agendamento.profissional is None
    assert (agendamento.inicio, agendamento.fim) == (local_(15), local_(16))

    corte_unhas = Servico.objects.get(slug="corte-unhas")
    item_corte = ItemCatalogo.objects.create(fornecedor=movel.fornecedor, servico=corte_unhas)
    PrecoServico.objects.create(
        item_catalogo=item_corte,
        especie="CAO",
        porte="PEQUENO",
        pelagem="CURTO",
        modo=PrecoServico.Modo.COBRADO,
        preco_centavos=2500,
        duracao_minutos=30,
    )
    antes = contagem()
    with pytest.raises(ReservaInvalida) as excinfo:
        criar_reserva(
            movel.cliente,
            movel.fornecedor,
            [item_movel(segundo_pet(movel.cliente), p, servicos=[_banho(), corte_unhas])],
            endereco=movel.endereco,
        )
    assert "90 min" in str(excinfo.value) and "60 min" in str(excinfo.value)
    assert contagem() == antes


@pytest.mark.django_db
def test_movel_terceira_reserva_numa_parada_de_duas_vagas_e_recusada(movel):
    """D3b — vagas ocupadas ≤ vagas da parada, mesmo com uma terceira van
    livre. Multi-pet conta +N: 2 pets numa parada com 1 vaga restante não
    entra nem pela metade (§10.5)."""
    p = declarar(movel, 15, 2)
    primeiro = outro_cliente("tutor2", regiao=movel.cidade)
    [ag1] = criar_reserva(
        primeiro.cliente, movel.fornecedor, [item_movel(primeiro.pet, p)], endereco=primeiro.endereco
    ).agendamentos.all()
    assert ag1.van == movel.vans[0]

    antes = contagem()
    mel = segundo_pet(movel.cliente)
    with pytest.raises(HorarioIndisponivel) as excinfo:
        criar_reserva(
            movel.cliente, movel.fornecedor, [item_movel(movel.pet, p), item_movel(mel, p)], endereco=movel.endereco
        )
    assert excinfo.value.pet == mel
    assert "só há vaga para 1 de 2 pets" in str(excinfo.value)
    assert contagem() == antes

    [ag2] = criar_reserva(
        movel.cliente, movel.fornecedor, [item_movel(movel.pet, p)], endereco=movel.endereco
    ).agendamentos.all()
    assert ag2.van == movel.vans[1]

    terceiro = outro_cliente("tutor3", regiao=movel.cidade)
    antes = contagem()
    with pytest.raises(HorarioIndisponivel) as excinfo:
        criar_reserva(terceiro.cliente, movel.fornecedor, [item_movel(terceiro.pet, p)], endereco=terceiro.endereco)
    assert str(excinfo.value) == "Não há mais horário às 15h para Rex."
    assert contagem() == antes


@pytest.mark.django_db
def test_movel_multi_pet_paralelo_na_mesma_parada_vai_em_duas_vans(movel):
    """§10.5 — "duas vagas às 14h" são duas vans, no mesmo endereço."""
    p = declarar(movel, 15, 2)
    mel = segundo_pet(movel.cliente)

    reserva = criar_reserva(
        movel.cliente, movel.fornecedor, [item_movel(movel.pet, p), item_movel(mel, p)], endereco=movel.endereco
    )

    assert {ag.pet: ag.van for ag in reserva.agendamentos.all()} == {movel.pet: movel.vans[0], mel: movel.vans[1]}


@pytest.mark.django_db
def test_movel_sequencial_segundo_pet_fica_na_mesma_van_quando_livre(movel):
    """F — Thor às 15h, Mel às 16h: a van do Thor primeiro. Quando ela está
    presa às 16h (outra reserva), Mel vai para a próxima por id."""
    p15 = declarar(movel, 15, 1, regiao=movel.outra)
    p16 = declarar(movel, 16, 2, regiao=movel.outra)
    mel = segundo_pet(movel.cliente)
    na_outra = endereco_em(movel.cliente, movel.outra)  # as paradas são na outra cidade (§3.6.10)

    reserva = criar_reserva(
        movel.cliente, movel.fornecedor, [item_movel(mel, p16), item_movel(movel.pet, p15)], endereco=na_outra
    )
    por_pet = {ag.pet: ag for ag in reserva.agendamentos.all()}
    assert por_pet[movel.pet].van == por_pet[mel].van == movel.vans[0]
    assert (por_pet[movel.pet].parada_movel, por_pet[mel].parada_movel) == (p15, p16)

    # Outro dia, mesma coisa, mas a van 0 já está tomada às 16h por outra reserva.
    amanha = DIA + datetime.timedelta(days=1)
    q15 = declarar(movel, 15, 1, regiao=movel.outra, dia=amanha)
    q16 = declarar(movel, 16, 2, regiao=movel.outra, dia=amanha)
    outro = outro_cliente(regiao=movel.outra)
    [do_outro] = criar_reserva(
        outro.cliente, movel.fornecedor, [item_movel(outro.pet, q16)], endereco=outro.endereco
    ).agendamentos.all()
    assert do_outro.van == movel.vans[0]

    reserva = criar_reserva(
        movel.cliente, movel.fornecedor, [item_movel(movel.pet, q15), item_movel(mel, q16)], endereco=na_outra
    )
    por_pet = {ag.pet: ag for ag in reserva.agendamentos.all()}
    assert por_pet[movel.pet].van == movel.vans[0]
    assert por_pet[mel].van == movel.vans[1]


@pytest.mark.django_db
def test_van_desativada_entre_a_leitura_e_o_lock_nao_e_atribuida(movel, monkeypatch):
    """A reconferência de `ativa` depois do FOR UPDATE (hand-off da E2.3)."""
    p = declarar(movel, 15, 2)
    travar = servico._travar_vans

    def desativa_e_trava(vans):
        Van.objects.filter(pk=movel.vans[0].pk).update(ativa=False)
        return travar(vans)

    monkeypatch.setattr(servico, "_travar_vans", desativa_e_trava)

    [agendamento] = criar_reserva(
        movel.cliente, movel.fornecedor, [item_movel(movel.pet, p)], endereco=movel.endereco
    ).agendamentos.all()

    assert agendamento.van == movel.vans[1]
    assert not Agendamento.objects.filter(van__ativa=False, status__in=STATUS_ATIVOS).exists()


@pytest.mark.django_db
def test_movel_parada_fechada_ou_de_outro_fornecedor_e_erro_amigavel(movel):
    fechada = declarar(movel, 15, 1)
    editar_parada(fechada, ativa=False)
    de_outro = ParadaMovel.objects.create(
        fornecedor=movel.fornecedor_b_movel, regiao=movel.cidade, data=DIA, horario_inicio=datetime.time(15), vagas=1
    )
    antes = contagem()

    for parada in (fechada, de_outro):
        with pytest.raises(ReservaInvalida) as excinfo:
            criar_reserva(movel.cliente, movel.fornecedor, [item_movel(movel.pet, parada)], endereco=movel.endereco)
        assert "não está mais aberto" in str(excinfo.value)
    assert contagem() == antes


# ─── j — concorrência real (D3b, E, hand-off da E2.3), sem mock ───
# `serialized_rollback`: o teardown de teste transacional é TRUNCATE em tudo,
# seeds de migration inclusive; a flag restaura o pós-migration antes de cada um.


def agendamento_ativo_dentro_de_bloqueio():
    """Alguma reserva viva sobreposta a bloqueio do seu profissional ou da loja?"""
    return any(
        Bloqueio.objects.filter(fornecedor=ag.reserva.fornecedor, inicio__lt=ag.fim, fim__gt=ag.inicio)
        .filter(Q(profissional=ag.profissional) | Q(profissional__isnull=True))
        .exists()
        for ag in Agendamento.objects.filter(status__in=STATUS_ATIVOS).select_related("reserva")
    )


def agendamento_ativo_em_van_inativa():
    return Agendamento.objects.filter(status__in=STATUS_ATIVOS, van__ativa=False).exists()


@pytest.mark.django_db(transaction=True, serialized_rollback=True)
def test_concorrencia_movel_parada_de_uma_vaga_so_uma_reserva_passa(movel):
    """D3b — t2 espera o FOR UPDATE da parada; quando acorda, conta a reserva
    comitada de t1 e recusa. No banco, 1 agendamento numa parada de 1 vaga."""
    p = declarar(movel, 15, 1)
    outro = outro_cliente(regiao=movel.cidade)

    de_t1, de_t2 = corrida(
        lambda: criar_reserva(movel.cliente, movel.fornecedor, [item_movel(movel.pet, p)], endereco=movel.endereco),
        lambda: criar_reserva(outro.cliente, movel.fornecedor, [item_movel(outro.pet, p)], endereco=outro.endereco),
    )

    assert isinstance(de_t1, Reserva)
    assert isinstance(de_t2, HorarioIndisponivel), de_t2
    assert p.agendamentos.filter(status__in=STATUS_ATIVOS).count() == 1


@pytest.mark.django_db(transaction=True, serialized_rollback=True)
def test_concorrencia_fixo_um_profissional_livre_so_uma_reserva_passa(fixo):
    """§10.9 E — t2 espera o FOR UPDATE de `a`; quando acorda, a reconferência
    enxerga o agendamento comitado e ninguém sobra."""
    Profissional.objects.filter(pk=fixo.a2.pk).update(ativo=False)
    outro = outro_cliente()

    de_t1, de_t2 = corrida(
        lambda: criar_reserva(fixo.cliente, fixo.fornecedor, [item_fixo(fixo.pet, 10)]),
        lambda: criar_reserva(outro.cliente, fixo.fornecedor, [item_fixo(outro.pet, 10)]),
    )

    assert isinstance(de_t1, Reserva)
    assert isinstance(de_t2, HorarioOcupado), de_t2
    assert Agendamento.objects.filter(profissional=fixo.a, inicio=local_(10), status__in=STATUS_ATIVOS).count() == 1


@pytest.mark.django_db(transaction=True, serialized_rollback=True)
def test_concorrencia_exclusao_de_conta_trava_os_pets_e_a_reserva_que_espera_recusa(fixo):
    """T-042: a exclusão trava os pets do tutor primeiro; a reserva do mesmo tutor
    espera em `_travar_pets` e, ao acordar, relê a conta — sem isso nasceria uma
    reserva ativa numa conta já anonimizada. O Thor tem atendimento, então fica
    (PROTECT) e o lock não falha por pet sumido: quem recusa é a releitura."""
    from agendamentos.services.exclusao_de_conta import excluir_conta

    senha = "cachorro-feliz-2026"
    usuario = fixo.cliente.user
    usuario.set_password(senha)
    usuario.save()
    Agendamento.objects.create(
        reserva=fixo.reserva_a_fixo,
        pet=fixo.pet,
        inicio=local_(9, dia=HOJE - datetime.timedelta(days=3)),
        fim=local_(10, dia=HOJE - datetime.timedelta(days=3)),
        valor_centavos=9000,
        porte=fixo.pet.porte,
        pelagem=fixo.pet.pelagem,
        peso_kg=fixo.pet.peso_kg,
        condicoes_aplicadas=[],
        buffer_minutos=0,
        profissional=fixo.a2,
        status=StatusAgendamento.CONCLUIDO,
    )

    de_t1, de_t2 = corrida(
        lambda: excluir_conta(PerfilCliente.objects.select_related("user").get(pk=fixo.cliente.pk), senha),
        lambda: criar_reserva(fixo.cliente, fixo.fornecedor, [item_fixo(fixo.pet, 10)]),
    )

    assert de_t1 is None
    assert isinstance(de_t2, ReservaInvalida) and str(de_t2) == servico.MENSAGEM_CONTA_EXCLUIDA, de_t2
    assert not Agendamento.objects.filter(pet=fixo.pet, inicio=local_(10)).exists()


@pytest.mark.django_db(transaction=True, serialized_rollback=True)
def test_concorrencia_reserva_segura_e_desativar_van_espera_e_recusa(movel):
    """Hand-off da E2.3: a reserva trava a van; `desativar_van` espera nela e,
    ao acordar, vê o atendimento marcado."""
    p = declarar(movel, 15, 1)

    de_t1, de_t2 = corrida(
        lambda: criar_reserva(movel.cliente, movel.fornecedor, [item_movel(movel.pet, p)], endereco=movel.endereco),
        lambda: desativar_van(movel.vans[0]),
    )

    assert isinstance(de_t1, Reserva)
    assert isinstance(de_t2, VanComAgendamento), de_t2
    movel.vans[0].refresh_from_db()
    assert movel.vans[0].ativa is True
    assert not agendamento_ativo_em_van_inativa()


@pytest.mark.django_db(transaction=True, serialized_rollback=True)
def test_concorrencia_desativar_van_segura_e_a_reserva_cai_na_proxima(movel):
    """O outro lado: a reserva leu a van 0 como ativa, espera o lock dela e,
    ao acordar, a reconferência vê `ativa=False` — vai para a van 1."""
    p = declarar(movel, 15, 1)

    de_t1, de_t2 = corrida(
        lambda: desativar_van(movel.vans[0]),
        lambda: criar_reserva(movel.cliente, movel.fornecedor, [item_movel(movel.pet, p)], endereco=movel.endereco),
    )

    assert isinstance(de_t1, Van) and de_t1.ativa is False
    assert isinstance(de_t2, Reserva), de_t2
    [agendamento] = de_t2.agendamentos.all()
    assert agendamento.van == movel.vans[1]
    assert not agendamento_ativo_em_van_inativa()


@pytest.mark.django_db(transaction=True, serialized_rollback=True)
def test_concorrencia_reserva_segura_e_bloqueio_do_profissional_e_recusado(fixo):
    """§10.9 E — o bloqueio espera o lock de `a` e, ao acordar, vê a reserva."""
    de_t1, de_t2 = corrida(
        lambda: criar_reserva(fixo.cliente, fixo.fornecedor, [item_fixo(fixo.pet, 10)]),
        lambda: criar_bloqueio(fixo.fornecedor, local_(10), local_(11), profissional=fixo.a),
    )

    assert isinstance(de_t1, Reserva)
    assert isinstance(de_t2, BloqueioComReserva), de_t2
    assert Bloqueio.objects.count() == 0
    assert not agendamento_ativo_dentro_de_bloqueio()


@pytest.mark.django_db(transaction=True, serialized_rollback=True)
def test_concorrencia_bloqueio_do_profissional_segura_e_a_reserva_do_plano_e_recusada(fixo):
    """A reserva espera o lock da Amanda, acorda e vê o bloqueio: o plano não
    vale mais, e ela NÃO cai no Rafael (T-060) — mensagem do §10.6."""
    de_t1, de_t2 = corrida(
        lambda: criar_bloqueio(fixo.fornecedor, local_(10), local_(11), profissional=fixo.a),
        lambda: criar_reserva(fixo.cliente, fixo.fornecedor, [item_fixo(fixo.pet, 10)]),
    )

    assert isinstance(de_t1, Bloqueio)
    assert isinstance(de_t2, HorarioOcupado), de_t2
    assert not Agendamento.objects.filter(status__in=STATUS_ATIVOS, profissional=fixo.a2, inicio=local_(10)).exists()
    assert not agendamento_ativo_dentro_de_bloqueio()


@pytest.mark.django_db(transaction=True, serialized_rollback=True)
def test_concorrencia_bloqueio_da_loja_segura_todos_e_a_reserva_e_recusada(fixo):
    """Bloqueio da loja trava `a` E `a2`: a reserva espera, acorda, e não
    sobra ninguém."""
    de_t1, de_t2 = corrida(
        lambda: criar_bloqueio(fixo.fornecedor, local_(10), local_(11)),
        lambda: criar_reserva(fixo.cliente, fixo.fornecedor, [item_fixo(fixo.pet, 10)]),
    )

    assert isinstance(de_t1, Bloqueio)
    assert isinstance(de_t2, HorarioOcupado), de_t2
    assert not agendamento_ativo_dentro_de_bloqueio()


@pytest.mark.demonstracao
@pytest.mark.django_db(transaction=True, serialized_rollback=True)
def test_demonstracao_sem_o_for_update_da_parada_duas_reservas_passam_da_capacidade(movel, monkeypatch):
    """O que a D3b evita. Sem o lock da parada, as duas reservas contam zero
    reservados, sincronizam antes de inserir, e as duas entram: a segunda leva
    ExclusionViolation na van 0 (constraint IMMEDIATE) e cai na van 1 — o
    lock da van e a constraint impedem a MESMA van duas vezes, não a parada
    acima da capacidade. Não protege nada: documenta o risco que o lock fecha."""
    p = declarar(movel, 15, 1)
    outro = outro_cliente(regiao=movel.cidade)
    barreira = threading.Barrier(2, timeout=10)
    conferir = servico._conferir_vagas

    def conta_e_espera(parada, pets):
        conferir(parada, pets)  # as duas contam 0 reservados…
        barreira.wait()  # …antes de qualquer uma inserir

    monkeypatch.setattr(servico, "_travar_parada", lambda parada: ParadaMovel.objects.get(pk=parada.pk))
    monkeypatch.setattr(servico, "_conferir_vagas", conta_e_espera)
    resultado = {}
    threads = [
        em_thread(
            lambda: criar_reserva(
                movel.cliente, movel.fornecedor, [item_movel(movel.pet, p)], endereco=movel.endereco
            ),
            resultado,
            "a",
        ),
        em_thread(
            lambda: criar_reserva(
                outro.cliente, movel.fornecedor, [item_movel(outro.pet, p)], endereco=outro.endereco
            ),
            resultado,
            "b",
        ),
    ]
    for thread in threads:
        thread.join(timeout=10)

    assert all(isinstance(resultado[chave], Reserva) for chave in ("a", "b")), resultado
    assert p.agendamentos.filter(status__in=STATUS_ATIVOS).count() == 2 > p.vagas
    assert {ag.van for ag in p.agendamentos.all()} == {movel.vans[0], movel.vans[1]}


# ─── Evento de criação (E2.5, §3.7.5) ───


@pytest.mark.django_db
def test_criacao_grava_um_evento_criado_por_agendamento(fixo):
    """O log começa no nascimento: `de_status` nulo, `para_status` igual ao
    status em que o agendamento nasce, e o ator é o tutor."""
    reserva = criar_reserva(
        fixo.cliente,
        fixo.fornecedor,
        [item_fixo(fixo.pet, 10), item_fixo(segundo_pet(fixo.cliente), 10, profissional=fixo.a2)],
    )

    eventos = AgendamentoEvento.objects.filter(agendamento__reserva=reserva)
    assert eventos.count() == reserva.agendamentos.count() == 2
    for evento in eventos:
        assert (evento.tipo, evento.de_status) == (TipoEvento.CRIADO, None)
        assert evento.para_status == StatusAgendamento.AGUARDANDO_PAGAMENTO
        assert (evento.ator_tipo, evento.origem) == (AtorTipo.CLIENTE, Origem.CLIENTE)
        assert evento.ator_user == fixo.cliente.user


@pytest.mark.django_db
def test_reserva_desfeita_nao_deixa_evento(fixo):
    """§10.5 tudo ou nada: se um pet fica sem horário, a reserva inteira some —
    e o log não pode guardar o nascimento de um agendamento que não existe.
    O Thor, com a Amanda livre, chega a ser inserido (D4: ela vem antes); o
    Rafael da Mel está ocupado, e a reserva cai inteira."""
    ocupar(fixo, local_(10), local_(11), profissional=fixo.a2, reserva=fixo.reserva_a_fixo)
    mel = segundo_pet(fixo.cliente)

    with pytest.raises(HorarioOcupado):
        criar_reserva(
            fixo.cliente, fixo.fornecedor, [item_fixo(fixo.pet, 10), item_fixo(mel, 10, profissional=fixo.a2)]
        )

    assert AgendamentoEvento.objects.count() == 0


@pytest.mark.django_db
def test_parada_movida_entre_a_leitura_e_o_lock_reconfere_a_antecedencia(movel, monkeypatch):
    """§3.5.7, §4.23 — o furo que a ultrareview da E2 apontou.

    `_validar` confere a antecedência com `item.parada`, o objeto que o chamador
    trouxe, buscado antes da transação e sem lock. `_agendar_movel` relê a
    parada sob `FOR UPDATE` e insere com o horário DELA. Entre um e outro, um
    admin pode mover a parada — `editar_parada` só recusa mover depois que há
    reserva, e aqui ainda não há.

    O resultado seria um agendamento a 10 minutos do relógio, com a antecedência
    mínima de 30 nunca conferida contra o horário real. Nada estoura: é falha
    silenciosa, e por isso a reconferência sob lock.
    """
    p = declarar(movel, 15, 1)  # 21/09 15h — passa folgado na validação
    travar = servico._travar_parada

    def move_e_trava(parada):
        # O que a edição concorrente faria: puxa a parada para trás do relógio.
        # Na grade de 30 min (CHECK `parada_movel_na_grade`) — o que se testa é
        # a antecedência, não a grade.
        ParadaMovel.objects.filter(pk=parada.pk).update(
            data=HOJE - datetime.timedelta(days=1), horario_inicio=datetime.time(9)
        )
        return travar(parada)

    monkeypatch.setattr(servico, "_travar_parada", move_e_trava)

    with pytest.raises(ReservaInvalida) as excinfo:
        criar_reserva(movel.cliente, movel.fornecedor, [item_movel(movel.pet, p)], endereco=movel.endereco)

    assert "30 minutos de antecedência" in str(excinfo.value)
    assert not p.agendamentos.exists()  # §10.5 — ou tudo, ou nada


@pytest.mark.django_db
def test_parada_movida_para_horario_valido_entre_a_leitura_e_o_lock_passa(movel, monkeypatch):
    """O controle: a reconferência olha o horário NOVO, não "mexeu". Movida para
    12h do mesmo dia — ainda com antecedência de sobra —, a reserva entra, e
    entra no horário para onde a parada foi."""
    p = declarar(movel, 15, 1)
    travar = servico._travar_parada

    def move_e_trava(parada):
        ParadaMovel.objects.filter(pk=parada.pk).update(horario_inicio=datetime.time(12))
        return travar(parada)

    monkeypatch.setattr(servico, "_travar_parada", move_e_trava)

    reserva = criar_reserva(movel.cliente, movel.fornecedor, [item_movel(movel.pet, p)], endereco=movel.endereco)

    [agendamento] = reserva.agendamentos.all()
    assert agendamento.inicio == local_(12)


# A mesma corrida, na composição (R4, §3.4.9): `_compor_atendimentos` deriva
# `IDOSO` na data da parada do CHAMADOR, antes do lock (§10.7). Se a parada
# travada mudou de dia, a condição pode ter mudado junto.

DIA_DO_IDOSO = DIA + datetime.timedelta(days=7)  # 28/09 — o Duque já fez 8 anos


def _quase_idoso(cliente):
    """Cão GRANDE (limiar de 8 anos, §3.3.2) que faz 8 anos em 25/09/2026:
    não é IDOSO em DIA e já é em DIA_DO_IDOSO. A guarda abaixo impede que o
    cenário deixe de atravessar o aniversário sem ninguém perceber."""
    duque = criar_pet(
        cliente=cliente,
        nome="Duque",
        especie="CAO",
        raca=Raca.objects.get(nome="Labrador Retriever", especie="CAO"),
        peso_kg="30.00",
        data_nascimento=datetime.date(2018, 9, 25),
    )
    assert duque.porte == "GRANDE"
    assert not pet_e_idoso(duque, DIA) and pet_e_idoso(duque, DIA_DO_IDOSO)
    return duque


def _mover_antes_do_lock(monkeypatch, movimentos):
    """O que a edição concorrente faria entre a leitura e o `FOR UPDATE`:
    `movimentos` é `{parada.pk: campos}`, aplicado a cada parada no instante em
    que ela é travada; parada fora do dicionário não se mexe. Devolve os pks
    que chegaram ao lock, em ordem — a prova de que uma recusa veio da
    reconferência sob lock, e não da validação de antes dele."""
    travar = servico._travar_parada
    travadas = []

    def move_e_trava(parada):
        travadas.append(parada.pk)
        if parada.pk in movimentos:
            ParadaMovel.objects.filter(pk=parada.pk).update(**movimentos[parada.pk])
        return travar(parada)

    monkeypatch.setattr(servico, "_travar_parada", move_e_trava)
    return travadas


@pytest.mark.django_db
def test_parada_movida_para_o_dia_em_que_o_pet_ja_e_idoso_recompoe_e_recusa(movel, monkeypatch):
    """Movida de 21/09 para 28/09, a parada passa do aniversário do Duque: na
    data real ele é IDOSO, e este fornecedor não atende IDOSO (política padrão,
    `atende=False`). Composta só com a data de antes do lock, a reserva nasceria
    fora da política, com o snapshot sem a condição — e nada estoura."""
    duque = _quase_idoso(movel.cliente)
    p = declarar(movel, 15, 1)
    _mover_antes_do_lock(monkeypatch, {p.pk: {"data": DIA_DO_IDOSO}})

    with pytest.raises(ReservaInvalida) as excinfo:
        criar_reserva(movel.cliente, movel.fornecedor, [item_movel(duque, p)], endereco=movel.endereco)

    assert str(excinfo.value) == 'Esse fornecedor não atende pets com a condição "Idoso".'
    assert not p.agendamentos.exists()  # §10.5 — ou tudo, ou nada


@pytest.mark.django_db
def test_parada_movida_para_o_dia_em_que_o_pet_ja_e_idoso_congela_a_condicao(movel, monkeypatch):
    """O controle: com o fornecedor atendendo IDOSO sem minuto a mais, a reserva
    entra no dia para onde a parada foi — e o snapshot traz a condição da data
    REAL. É a prova de que recompõe, e não só de que recusa."""
    PoliticaCondicao.objects.filter(fornecedor=movel.fornecedor, condicao__slug="IDOSO").update(
        atende=True, acrescimo_minutos=0
    )
    duque = _quase_idoso(movel.cliente)
    p = declarar(movel, 15, 1)
    _mover_antes_do_lock(monkeypatch, {p.pk: {"data": DIA_DO_IDOSO}})

    reserva = criar_reserva(movel.cliente, movel.fornecedor, [item_movel(duque, p)], endereco=movel.endereco)

    [agendamento] = reserva.agendamentos.all()
    assert agendamento.inicio == local_(15, dia=DIA_DO_IDOSO)
    assert agendamento.condicoes_aplicadas == [{"slug": "IDOSO", "acrescimo_minutos": 0}]


@pytest.mark.django_db
def test_parada_movida_para_o_dia_em_que_o_pet_ja_e_idoso_reconfere_a_vaga(movel, monkeypatch):
    """B (§10.9-B) com a duração RECOMPOSTA: IDOSO com 15 min a mais faz o
    banho de 60 virar 75, arredondado para 90 na grade — e a vaga do móvel é
    de 60. Recompor sem reconferir a vaga deixaria o atendimento maior que o
    bloco da van."""
    PoliticaCondicao.objects.filter(fornecedor=movel.fornecedor, condicao__slug="IDOSO").update(
        atende=True, acrescimo_minutos=15
    )
    duque = _quase_idoso(movel.cliente)
    p = declarar(movel, 15, 1)
    _mover_antes_do_lock(monkeypatch, {p.pk: {"data": DIA_DO_IDOSO}})

    with pytest.raises(ReservaInvalida) as excinfo:
        criar_reserva(movel.cliente, movel.fornecedor, [item_movel(duque, p)], endereco=movel.endereco)

    assert str(excinfo.value) == "O serviço de Duque leva 90 min e a vaga desse pet móvel é de 60 min."
    assert not p.agendamentos.exists()


# ─── G43 — a reserva é contígua (`multiplos-pets.md` §3.3) ───
#
# A união dos `[inicio, fim)` da reserva é UM intervalo contínuo: os pets são
# atendidos ao mesmo tempo ou em seguida, nunca espalhados pelo dia — o tutor
# precisa estar disponível uma vez, não duas. É §4.19 camada de SERVIÇO: a regra
# cruza N linhas da mesma reserva, e o banco não a expressa numa tabela só.


MENSAGEM_ESPALHADA = (
    "Numa mesma reserva os pets são atendidos juntos ou em seguida: "
    "o anterior termina às {fim} e {pet} só começaria às {inicio}. "
    "Agende {pet} em outra reserva."
)


def _cadastrar_servico_longo(fornecedor, minutos=150):
    """Tosa higiênica esticada — o serviço que faz um pet passar por cima dos
    outros, para o teste do "maior fim" ter o que provar. Não é bloqueada em
    CAO·CURTO (`catalogo-servicos.md` §5.7), ao contrário das duas tosas."""
    servico = Servico.objects.get(slug="tosa-higienica")
    item = ItemCatalogo.objects.create(fornecedor=fornecedor, servico=servico)
    for porte in ("GRANDE", "PEQUENO"):
        PrecoServico.objects.create(
            item_catalogo=item,
            especie="CAO",
            porte=porte,
            pelagem="CURTO",
            modo=PrecoServico.Modo.COBRADO,
            preco_centavos=12000,
            duracao_minutos=minutos,
        )
    return servico


@pytest.mark.django_db
@pytest.mark.parametrize(
    "horas",
    [(10, 10), (10, 11), (10, 10, 11)],
    ids=["paralelo", "sequencial_encostado", "misto"],
)
def test_reserva_contigua_e_aceita(fixo, horas):
    """Os três arranjos do §3.1 passam sem caso especial no algoritmo: mesmo
    início (paralelo), encostado (sequencial) e os dois juntos."""
    pets = [fixo.pet] + [segundo_pet(fixo.cliente, nome=f"Pet {i}") for i in range(1, len(horas))]
    # O plano: a Amanda, e o Rafael para quem divide o início com alguém antes.
    profissionais = [fixo.a2 if hora in horas[:i] else fixo.a for i, hora in enumerate(horas)]

    reserva = criar_reserva(
        fixo.cliente,
        fixo.fornecedor,
        [item_fixo(pet, hora, profissional=p) for pet, hora, p in zip(pets, horas, profissionais, strict=True)],
    )

    assert reserva.agendamentos.count() == len(horas)


@pytest.mark.django_db
def test_um_pet_so_nunca_e_recusado_por_contiguidade(fixo):
    """O controle de borda: com um intervalo só não há par para comparar, e o
    laço não roda. Uma regra de contiguidade que recusasse o caso trivial
    quebraria o fluxo mais comum do produto."""
    reserva = criar_reserva(fixo.cliente, fixo.fornecedor, [item_fixo(fixo.pet, 10)])

    assert reserva.agendamentos.count() == 1


@pytest.mark.django_db
def test_a_uniao_usa_o_maior_fim_ja_visto_e_nao_o_do_vizinho(fixo):
    """O teste que morre se alguém trocar `max(maior_fim, fim)` por `fim`.

    Thor 9h30–12h (serviço de 150 min), Mel 10h–11h, Rex 11h30–12h30. Na ordem
    de início, o vizinho imediato do Rex é a Mel, que termina às 11h — comparar
    com ELA acusaria um buraco de 30 min que não existe, porque o Thor ainda
    está sendo atendido até meio-dia. A união é contínua e a reserva entra."""
    longo = _cadastrar_servico_longo(fixo.fornecedor)
    mel, rex = segundo_pet(fixo.cliente, "Mel"), segundo_pet(fixo.cliente, "Rex")

    reserva = criar_reserva(
        fixo.cliente,
        fixo.fornecedor,
        [
            item_fixo(fixo.pet, 9, 30, servicos=[longo]),
            item_fixo(mel, 10, profissional=fixo.a2),
            item_fixo(rex, 11, 30, profissional=fixo.a2),
        ],
    )

    assert reserva.agendamentos.count() == 3
    assert reserva.agendamentos.get(pet=fixo.pet).fim == local_(12)


@pytest.mark.django_db
def test_nove_e_vinte_horas_no_mesmo_dia_e_recusado(fixo):
    """O caso que o G43 nomeia: a validação de "mesmo dia" deixava passar. E a
    recusa é `ReservaInvalida`, não `HorarioOcupado` — a contiguidade é
    conferida ANTES de o sistema travar o profissional das 20h."""
    mel = segundo_pet(fixo.cliente)

    with pytest.raises(ReservaInvalida) as excinfo:
        criar_reserva(fixo.cliente, fixo.fornecedor, [item_fixo(fixo.pet, 9), item_fixo(mel, 20)])

    assert str(excinfo.value) == MENSAGEM_ESPALHADA.format(fim="10h", inicio="20h", pet="Mel")


@pytest.mark.django_db
def test_buraco_de_trinta_minutos_e_recusado_com_a_tolerancia_em_zero(fixo):
    mel = segundo_pet(fixo.cliente)

    with pytest.raises(ReservaInvalida) as excinfo:
        criar_reserva(fixo.cliente, fixo.fornecedor, [item_fixo(fixo.pet, 10), item_fixo(mel, 11, 30)])

    assert str(excinfo.value) == MENSAGEM_ESPALHADA.format(fim="11h", inicio="11h30", pet="Mel")


@pytest.mark.django_db
def test_o_mesmo_buraco_passa_com_a_tolerancia_em_trinta(fixo, monkeypatch):
    """§4.12 — a tolerância é parâmetro, não constante. O patch é no REGISTRO,
    de onde `parametro()` lê: o acessor continua sendo o caminho, e não se
    rebinda o símbolo que `agendamentos.services.reserva` importou (G42)."""
    monkeypatch.setitem(
        REGISTRO,
        "INTERVALO_MAXIMO_ENTRE_PETS_MINUTOS",
        Parametro(30, "multiplos-pets.md §3.3", "tolerância deste teste"),
    )
    mel = segundo_pet(fixo.cliente)

    reserva = criar_reserva(fixo.cliente, fixo.fornecedor, [item_fixo(fixo.pet, 10), item_fixo(mel, 11, 30)])

    assert reserva.agendamentos.count() == 2


@pytest.mark.django_db
def test_movel_paradas_com_buraco_entre_as_vagas_e_recusado(movel):
    """⚠️ Comportamento DECIDIDO, não bug. No móvel o `fim` é a vaga inteira
    (regra A, §10.9): a vaga das 15h termina às 16h, e a parada das 16h30 deixa
    meia hora de buraco. O tutor ficaria esperando com a van parada em outro
    lugar — é exatamente o que o §3.3 proíbe."""
    quinze = declarar(movel, 15, 1)
    dezesseis_e_meia = declarar(movel, 16, 1, minuto=30)
    mel = segundo_pet(movel.cliente)

    with pytest.raises(ReservaInvalida) as excinfo:
        criar_reserva(
            movel.cliente,
            movel.fornecedor,
            [item_movel(movel.pet, quinze), item_movel(mel, dezesseis_e_meia)],
            endereco=movel.endereco,
        )

    assert str(excinfo.value) == MENSAGEM_ESPALHADA.format(fim="16h", inicio="16h30", pet="Mel")


@pytest.mark.django_db
def test_movel_paradas_encostadas_passam(movel):
    """O controle do anterior: 15h e 16h, com vaga de 60 min, se encostam."""
    quinze, dezesseis = declarar(movel, 15, 1), declarar(movel, 16, 1)
    mel = segundo_pet(movel.cliente)

    reserva = criar_reserva(
        movel.cliente,
        movel.fornecedor,
        [item_movel(movel.pet, quinze), item_movel(mel, dezesseis)],
        endereco=movel.endereco,
    )

    assert reserva.agendamentos.count() == 2


# A parada que muda de dia sob o lock (§3.5.7, §4.23): antes do lock as duas
# paradas são as do controle acima — 15h e 16h do DIA, encostadas —, e
# `_validar` as aceita. O que recusa é o passo 1b de `_agendar_movel`, que
# reconfere contra as linhas TRAVADAS; `travadas` prova que o lock foi alcançado.


@pytest.mark.django_db
def test_paradas_movidas_de_dia_com_buraco_sob_o_lock_sao_recusadas_pela_contiguidade(movel, monkeypatch):
    """G43 na data nova: as duas paradas vão para terça, e a das 16h vira 17h.
    No mesmo dia, então a ida única passa — mas com uma hora de buraco."""
    quinze, dezesseis = declarar(movel, 15, 1), declarar(movel, 16, 1)
    mel = segundo_pet(movel.cliente)
    terca = DIA + datetime.timedelta(days=1)
    travadas = _mover_antes_do_lock(
        monkeypatch,
        {quinze.pk: {"data": terca}, dezesseis.pk: {"data": terca, "horario_inicio": datetime.time(17)}},
    )

    with pytest.raises(ReservaInvalida) as excinfo:
        criar_reserva(
            movel.cliente,
            movel.fornecedor,
            [item_movel(movel.pet, quinze), item_movel(mel, dezesseis)],
            endereco=movel.endereco,
        )

    assert str(excinfo.value) == MENSAGEM_ESPALHADA.format(fim="16h", inicio="17h", pet="Mel")
    assert travadas == [quinze.pk, dezesseis.pk]
    assert not Agendamento.objects.filter(parada_movel__in=[quinze, dezesseis]).exists()  # §10.5


@pytest.mark.django_db
def test_parada_movida_de_dia_sob_o_lock_e_recusada_pela_ida_unica(movel, monkeypatch):
    """Só a parada das 16h vai para terça: a reserva ficaria com um pet em cada
    dia — duas idas da van ao mesmo tutor."""
    quinze, dezesseis = declarar(movel, 15, 1), declarar(movel, 16, 1)
    mel = segundo_pet(movel.cliente)
    travadas = _mover_antes_do_lock(monkeypatch, {dezesseis.pk: {"data": DIA + datetime.timedelta(days=1)}})

    with pytest.raises(ReservaInvalida) as excinfo:
        criar_reserva(
            movel.cliente,
            movel.fornecedor,
            [item_movel(movel.pet, quinze), item_movel(mel, dezesseis)],
            endereco=movel.endereco,
        )

    assert str(excinfo.value) == "Uma reserva é uma ida só — todos os pets no mesmo dia."
    assert travadas == [quinze.pk, dezesseis.pk]
    assert not Agendamento.objects.filter(parada_movel__in=[quinze, dezesseis]).exists()  # §10.5


@pytest.mark.django_db
def test_recusa_por_contiguidade_nao_bloqueia_nem_grava_nada(fixo):
    """§10.7 — a recusa sobe ANTES do primeiro `FOR UPDATE`: nenhum lock no SQL
    capturado e nada no banco. Mesma prova de
    `test_composicao_recusada_nao_bloqueia_nem_grava_nada` — não basta "nada foi
    criado", que vale para qualquer `ReservaInvalida`."""
    mel = segundo_pet(fixo.cliente)
    antes = contagem()

    with CaptureQueriesContext(connection) as capturadas:
        with pytest.raises(ReservaInvalida):
            criar_reserva(fixo.cliente, fixo.fornecedor, [item_fixo(fixo.pet, 10), item_fixo(mel, 20)])

    sqls = [consulta["sql"] for consulta in capturadas.captured_queries]
    assert not any("FOR UPDATE" in sql for sql in sqls)
    assert not any(sql.startswith('INSERT INTO "agendamentos_reserva"') for sql in sqls)
    assert contagem() == antes


@pytest.mark.django_db
def test_cancelar_o_pet_do_meio_de_uma_reserva_de_tres_e_permitido(fixo):
    """⚠️ A contiguidade governa o que NASCE, nunca o que sobra. Cancelar a Mel
    deixa um buraco das 11h às 12h, e está certo: reconferir aqui prenderia o
    tutor na reserva inteira — cancelamento é por agendamento (§3.5 do
    `multiplos-pets.md`)."""
    mel, rex = segundo_pet(fixo.cliente, "Mel"), segundo_pet(fixo.cliente, "Rex")
    reserva = criar_reserva(
        fixo.cliente,
        fixo.fornecedor,
        [item_fixo(fixo.pet, 10), item_fixo(mel, 11), item_fixo(rex, 12)],
    )
    do_meio = reserva.agendamentos.get(pet=mel)

    def mover(agendamento, para):
        return transicionar(
            agendamento,
            para,
            ator_user=fixo.membro_dono_a.user,
            ator_tipo=AtorTipo.FORNECEDOR,
            origem=Origem.FORNECEDOR,
        )

    mover(do_meio, StatusAgendamento.AGENDADO)
    mover(do_meio, StatusAgendamento.CANCELADO)

    do_meio.refresh_from_db()
    assert do_meio.status == StatusAgendamento.CANCELADO
    outros = reserva.agendamentos.exclude(pk=do_meio.pk)
    assert {agendamento.status for agendamento in outros} == {StatusAgendamento.AGUARDANDO_PAGAMENTO}


# ─── E3.5 — o endereço do atendimento (§3.6.10, §4.7) ───
#
# A van precisa saber aonde ir. No móvel a reserva exige um endereço DO tutor,
# dentro da região de cada parada — a cidade, ou um bairro filho dela, a mesma
# regra da busca —, e guarda uma CÓPIA dele: nunca uma FK para o `Endereco`,
# que é dado pessoal e a E7 anonimiza (§16.4). No fixo sem taxi dog ninguém vai
# até o cliente, e não se guarda endereço nenhum.


def snapshot_do_endereco(reserva):
    """As seis colunas do snapshot, relidas do banco."""
    reserva.refresh_from_db()
    return (
        reserva.endereco_cep,
        reserva.endereco_logradouro,
        reserva.endereco_numero,
        reserva.endereco_complemento,
        reserva.endereco_bairro_texto,
        reserva.endereco_regiao,
    )


def fora_da_vaga(pet, regiao):
    return f"A vaga de {pet.nome} é em {regiao.nome}, e o endereço escolhido fica fora de lá."


@pytest.mark.django_db
def test_movel_sem_endereco_e_recusado_sem_travar_nem_gravar(movel):
    """§3.6.10 — sem endereço a van não tem aonde ir. A recusa sobe ANTES do
    primeiro `FOR UPDATE` e do primeiro INSERT: nenhuma parada fica travada por
    uma reserva que não pode existir."""
    p = declarar(movel, 15, 1)
    antes = contagem()

    with CaptureQueriesContext(connection) as capturadas:
        with pytest.raises(ReservaInvalida) as excinfo:
            criar_reserva(movel.cliente, movel.fornecedor, [item_movel(movel.pet, p)])

    assert str(excinfo.value) == "Escolha o endereço onde a van vai atender."
    sqls = [consulta["sql"] for consulta in capturadas.captured_queries]
    assert not any("FOR UPDATE" in sql for sql in sqls)
    assert not any(sql.startswith("INSERT") for sql in sqls)
    assert contagem() == antes


@pytest.mark.django_db
def test_endereco_de_outro_cliente_e_recusado(movel):
    """O endereço é do tutor da reserva — senão a van iria à casa de outra
    pessoa, e o endereço dela ficaria copiado numa reserva que não é dela
    (§16.3). Na mesma cidade da parada: a recusa é pelo dono, não pela região."""
    p = declarar(movel, 15, 1)
    outro = outro_cliente(regiao=movel.cidade)
    antes = contagem()

    with pytest.raises(ReservaInvalida) as excinfo:
        criar_reserva(movel.cliente, movel.fornecedor, [item_movel(movel.pet, p)], endereco=outro.endereco)

    assert str(excinfo.value) == "Esse endereço não é seu."
    assert contagem() == antes


def _endereco_na_outra_cidade(movel):
    p = declarar(movel, 15, 1)
    return [item_movel(movel.pet, p)], endereco_em(movel.cliente, movel.outra), movel.pet, movel.cidade


def _endereco_sem_regiao(movel):
    """CEP fora das regiões curadas: a plataforma não sabe onde é, então não
    promete (§3.8.2)."""
    p = declarar(movel, 15, 1)
    return [item_movel(movel.pet, p)], endereco_em(movel.cliente, None), movel.pet, movel.cidade


def _endereco_em_bairro_de_outra_cidade(movel):
    """Ser bairro não basta: o pai tem que ser a cidade da parada."""
    bairro = Regiao.objects.create(nome="Bairro da Outra", uf="SP", tipo=Regiao.Tipo.BAIRRO, pai=movel.outra)
    p = declarar(movel, 15, 1)
    return [item_movel(movel.pet, p)], endereco_em(movel.cliente, bairro), movel.pet, movel.cidade


def _um_dos_pets_em_parada_de_outra_cidade(movel):
    """"De TODOS os pets": Thor às 15h na cidade do endereço, Mel às 16h na
    outra. As vagas se encostam — a G43 passaria —, e é a da Mel que fica fora."""
    quinze = declarar(movel, 15, 1)
    dezesseis = declarar(movel, 16, 1, regiao=movel.outra)
    mel = segundo_pet(movel.cliente)
    return [item_movel(movel.pet, quinze), item_movel(mel, dezesseis)], movel.endereco, mel, movel.outra


@pytest.mark.django_db
@pytest.mark.parametrize(
    "montar",
    [
        _endereco_na_outra_cidade,
        _endereco_sem_regiao,
        _endereco_em_bairro_de_outra_cidade,
        _um_dos_pets_em_parada_de_outra_cidade,
    ],
    ids=["outra_cidade", "sem_regiao", "bairro_de_outra_cidade", "um_dos_pets_fora"],
)
def test_endereco_fora_da_regiao_da_parada_e_recusado(movel, montar):
    """§3.6.10 — o endereço precisa cair na região da vaga escolhida; com a
    vaga por cidade, é uma comparação de cidade."""
    itens, endereco, pet_fora, regiao_da_parada = montar(movel)
    antes = contagem()

    with pytest.raises(ReservaInvalida) as excinfo:
        criar_reserva(movel.cliente, movel.fornecedor, itens, endereco=endereco)

    assert str(excinfo.value) == fora_da_vaga(pet_fora, regiao_da_parada)
    assert contagem() == antes


@pytest.mark.django_db
def test_endereco_em_bairro_filho_da_cidade_da_parada_e_aceito_e_guarda_o_bairro(movel):
    """A mesma regra da busca (`regioes.services.regiao_esta_em`, G47): a cidade, ou um bairro
    filho dela. O snapshot guarda a região DO ENDEREÇO — o bairro —, não a da
    parada; e complemento e bairro digitado vão junto."""
    bairro = Regiao.objects.create(nome="Centro", uf="SP", tipo=Regiao.Tipo.BAIRRO, pai=movel.cidade)
    no_bairro = endereco_em(movel.cliente, bairro, complemento="apto 12", bairro_texto="Centro")
    p = declarar(movel, 15, 1)

    reserva = criar_reserva(movel.cliente, movel.fornecedor, [item_movel(movel.pet, p)], endereco=no_bairro)

    assert snapshot_do_endereco(reserva) == ("09000000", "Rua do Tutor", "10", "apto 12", "Centro", bairro)
    assert reserva.agendamentos.get().parada_movel == p


# ─── Pet Móvel por bairro — §3.8.3 (T-082) ───


@pytest.fixture
def por_bairro(movel):
    """Na cidade da parada, o móvel atende só o Centro (ativo) e o Antigo
    (INATIVO); a Vila é da mesma cidade e fica fora. A vaga continua na cidade —
    a parada é declarada depois de trocar a área, pelo serviço (com o `clean()`)."""

    def bairro(nome, ativa=True):
        return Regiao.objects.create(nome=nome, uf="SP", tipo=Regiao.Tipo.BAIRRO, pai=movel.cidade, ativa=ativa)

    centro, vila, antigo = bairro("Centro"), bairro("Vila"), bairro("Antigo", ativa=False)
    movel.atendimento_a.delete()
    for area in (centro, antigo):
        AtendimentoRegiao.objects.create(
            fornecedor=movel.fornecedor, regiao=area, tipo=AtendimentoRegiao.Tipo.ATENDIMENTO_MOVEL
        )
    return SimpleNamespace(**vars(movel), centro=centro, vila=vila, antigo=antigo, parada=declarar(movel, 15, 1))


@pytest.mark.django_db
def test_movel_por_bairro_aceita_endereco_no_bairro_declarado(por_bairro):
    no_centro = endereco_em(por_bairro.cliente, por_bairro.centro)

    reserva = criar_reserva(
        por_bairro.cliente, por_bairro.fornecedor, [item_movel(por_bairro.pet, por_bairro.parada)], endereco=no_centro
    )

    assert reserva.endereco_regiao == por_bairro.centro
    assert reserva.agendamentos.get().parada_movel == por_bairro.parada


@pytest.mark.django_db
@pytest.mark.parametrize(
    ("onde", "regiao_do_texto"),
    [("vila", "vila"), ("cidade", "cidade"), ("antigo", "antigo")],
    ids=["outro_bairro_da_cidade", "so_com_a_cidade", "bairro_inativo_da_area"],
)
def test_movel_por_bairro_recusa_endereco_fora_da_area_sem_travar_nem_gravar(por_bairro, onde, regiao_do_texto):
    """Fora da área, mesmo na cidade da parada: outro bairro, o endereço só com a
    cidade (*"Meu bairro não está na lista"*) e o bairro declarado mas inativo. O
    texto é o da T-037, com a região do endereço; a recusa sobe antes de qualquer
    `FOR UPDATE` e de qualquer INSERT."""
    endereco = endereco_em(por_bairro.cliente, getattr(por_bairro, onde))
    antes = contagem()

    with CaptureQueriesContext(connection) as capturadas:
        with pytest.raises(ReservaInvalida) as excinfo:
            criar_reserva(
                por_bairro.cliente,
                por_bairro.fornecedor,
                [item_movel(por_bairro.pet, por_bairro.parada)],
                endereco=endereco,
            )

    regiao = getattr(por_bairro, regiao_do_texto)
    assert str(excinfo.value) == f"Fora da área. Esse lugar não atende {regiao.nome}."
    sqls = [consulta["sql"] for consulta in capturadas.captured_queries]
    assert not any("FOR UPDATE" in sql for sql in sqls)
    assert not any(sql.startswith("INSERT") for sql in sqls)
    assert contagem() == antes


@pytest.mark.django_db
@pytest.mark.parametrize("no_bairro", [True, False], ids=["bairro_qualquer", "so_com_a_cidade"])
def test_movel_que_declarou_a_cidade_inteira_aceita_qualquer_bairro_e_a_cidade(movel, no_bairro):
    """O controle: com a linha na cidade, um bairro qualquer e o endereço só com
    a cidade passam — nada muda para quem atende a cidade inteira."""
    regiao = (
        Regiao.objects.create(nome="Vila", uf="SP", tipo=Regiao.Tipo.BAIRRO, pai=movel.cidade)
        if no_bairro
        else movel.cidade
    )
    endereco = endereco_em(movel.cliente, regiao)

    reserva = criar_reserva(
        movel.cliente, movel.fornecedor, [item_movel(movel.pet, declarar(movel, 15, 1))], endereco=endereco
    )

    assert reserva.endereco_regiao == regiao


@pytest.mark.django_db
def test_fixo_com_endereco_e_erro_de_programacao_e_sem_endereco_nasce_nulo(fixo):
    """No fixo sem taxi dog ninguém vai até o cliente: receber endereço é bug de
    quem chama, e guardá-lo seria dado pessoal à toa (§16.3). Estoura como está —
    não é mensagem para a tela. O controle: sem endereço, as seis colunas nascem
    nulas."""
    antes = contagem()

    with pytest.raises(ValueError, match="fixo"):
        criar_reserva(fixo.cliente, fixo.fornecedor, [item_fixo(fixo.pet, 10)], endereco=fixo.endereco)

    assert contagem() == antes
    reserva = criar_reserva(fixo.cliente, fixo.fornecedor, [item_fixo(fixo.pet, 10)])
    assert snapshot_do_endereco(reserva) == (None,) * 6


@pytest.mark.django_db
def test_o_snapshot_nao_muda_quando_o_endereco_e_editado_ou_apagado_depois(movel):
    """§3.6.1, §4.7 — o tutor se muda depois da reserva: edita a casa e, mais
    tarde, apaga. A ida já marcada continua com o endereço de quando foi
    marcada. O `delete()` passar é a prova de que não há FK para o `Endereco`
    (§16.4): nem PROTECT segurando a linha, nem SET_NULL esvaziando a reserva."""
    p = declarar(movel, 15, 1)
    reserva = criar_reserva(movel.cliente, movel.fornecedor, [item_movel(movel.pet, p)], endereco=movel.endereco)
    congelado = ("09000000", "Rua do Tutor", "10", "", "", movel.cidade)
    assert snapshot_do_endereco(reserva) == congelado

    casa = movel.endereco
    casa.cep, casa.logradouro, casa.numero = "09999999", "Rua Nova", "99"
    casa.complemento, casa.bairro_texto, casa.regiao = "fundos", "Vila Nova", movel.outra
    casa.save()
    assert snapshot_do_endereco(reserva) == congelado

    casa.delete()
    assert snapshot_do_endereco(reserva) == congelado


@pytest.mark.django_db
def test_a_marca_do_bairro_escolhido_pelo_tutor_vai_para_o_snapshot(movel):
    """§3.8.1, §3.8.4 (T-062) — a reserva copia a marca junto do endereço: a
    montagem do taxi dog (T-030) continua verdadeira se o tutor editar depois."""
    p = declarar(movel, 15, 1)
    centro = Regiao.objects.create(nome="Centro", uf="SP", tipo=Regiao.Tipo.BAIRRO, pai=movel.cidade)
    casa = endereco_em(movel.cliente, centro, logradouro="Rua Marcada", bairro_escolhido_pelo_tutor=True)

    reserva = criar_reserva(movel.cliente, movel.fornecedor, [item_movel(movel.pet, p)], endereco=casa)

    reserva.refresh_from_db()
    assert reserva.endereco_bairro_escolhido_pelo_tutor is True
    casa.bairro_escolhido_pelo_tutor = False
    casa.save()
    reserva.refresh_from_db()
    assert reserva.endereco_bairro_escolhido_pelo_tutor is True  # a cópia, não a linha viva


@pytest.mark.django_db
def test_sem_marca_no_endereco_o_snapshot_fica_sem_marca_e_sem_endereco_tambem(movel, fixo):
    """Controle e o ramo "nenhum": endereço reconhecido pelo ViaCEP não tem marca, e
    a reserva sem endereço (Pet Shop sem taxi dog) também não."""
    p = declarar(movel, 15, 1)
    com_endereco = criar_reserva(movel.cliente, movel.fornecedor, [item_movel(movel.pet, p)], endereco=movel.endereco)
    sem_endereco = criar_reserva(fixo.cliente, fixo.fornecedor, [item_fixo(fixo.pet, 10)])

    for reserva in (com_endereco, sem_endereco):
        reserva.refresh_from_db()
        assert reserva.endereco_bairro_escolhido_pelo_tutor is False
    assert snapshot_do_endereco(sem_endereco) == (None,) * 6


@pytest.mark.django_db
def test_parada_movida_para_outra_cidade_entre_a_leitura_e_o_lock_e_recusada(movel, monkeypatch):
    """§3.6.10, §4.23 — o furo da antecedência, agora na região. `editar_parada`
    troca a `regiao` enquanto não há reserva; entre a validação (sem lock) e o
    `FOR UPDATE`, a parada vai para a outra cidade. Sem reconferir na linha
    travada, a van seria mandada a um endereço fora da vaga, e nada estouraria."""
    p = declarar(movel, 15, 1)
    travar = servico._travar_parada

    def muda_de_cidade_e_trava(parada):
        ParadaMovel.objects.filter(pk=parada.pk).update(regiao=movel.outra)
        return travar(parada)

    monkeypatch.setattr(servico, "_travar_parada", muda_de_cidade_e_trava)
    antes = contagem()

    with pytest.raises(ReservaInvalida) as excinfo:
        criar_reserva(movel.cliente, movel.fornecedor, [item_movel(movel.pet, p)], endereco=movel.endereco)

    assert str(excinfo.value) == fora_da_vaga(movel.pet, movel.outra)
    assert contagem() == antes  # §10.5 — a Reserva já inserida some junto


# ─── O pet não está em dois lugares (T-013, Dúvida 1) ───
# `criar_reserva` trava os `Pet` no topo da cadeia (§10.9) e recusa pet com
# agendamento ativo sobreposto, em qualquer pet shop.


@pytest.mark.django_db
def test_movel_o_mesmo_pet_nao_entra_de_novo_na_parada_de_duas_vagas(movel):
    """O furo do revisor-de-agenda: parada de 2 vagas e vans livres — sem a
    regra, o Thor ia para a van 1 e de novo para a van 2, recursos diferentes
    que nenhuma exclusion constraint compara."""
    p = declarar(movel, 15, 2)
    criar_reserva(movel.cliente, movel.fornecedor, [item_movel(movel.pet, p)], endereco=movel.endereco)
    antes = contagem()

    with pytest.raises(PetJaAgendado) as excinfo:
        criar_reserva(movel.cliente, movel.fornecedor, [item_movel(movel.pet, p)], endereco=movel.endereco)

    assert str(excinfo.value) == f"{movel.pet.nome} já tem um agendamento às 15h nesse dia. Confira em Meus agendamentos."
    assert contagem() == antes
    assert p.agendamentos.filter(pet=movel.pet, status__in=STATUS_ATIVOS).count() == 1


@pytest.mark.django_db
def test_fixo_o_mesmo_pet_sobreposto_com_outro_profissional_e_recusado_e_nada_fica(fixo):
    """Thor com a Amanda às 10h; a nova reserva põe a Mel às 11h com a Amanda e
    o Thor às 10h30 com o Rafael, que está livre — o Thor cai, e a Mel junto
    (§10.5, tudo ou nada)."""
    criar_reserva(fixo.cliente, fixo.fornecedor, [item_fixo(fixo.pet, 10)])
    mel = segundo_pet(fixo.cliente)
    antes = contagem()

    with pytest.raises(PetJaAgendado, match="já tem um agendamento às 10h"):
        criar_reserva(
            fixo.cliente,
            fixo.fornecedor,
            [item_fixo(fixo.pet, 10, 30, profissional=fixo.a2), item_fixo(mel, 11)],
        )

    assert contagem() == antes
    assert not Agendamento.objects.filter(pet=mel).exists()


@pytest.mark.django_db
def test_o_mesmo_pet_em_outro_pet_shop_no_mesmo_horario_e_recusado(fixo, movel):
    """A regra é do pet, não do pet shop: o Thor na van às 15h não vai ao fixo
    às 15h30."""
    p = declarar(movel, 15, 1)
    criar_reserva(movel.cliente, movel.fornecedor, [item_movel(movel.pet, p)], endereco=movel.endereco)

    with pytest.raises(PetJaAgendado, match="já tem um agendamento às 15h"):
        criar_reserva(fixo.cliente, fixo.fornecedor, [item_fixo(fixo.pet, 15, 30)])


@pytest.mark.django_db
def test_o_mesmo_pet_encostado_ou_com_reserva_que_nao_ocupa_passa(fixo):
    """Sobreposição é `[inicio, fim)`: 11h encosta em 10h–11h e passa. E o que
    não está em `STATUS_ATIVOS` (expirado, cancelado) não prende o pet."""
    primeira = criar_reserva(fixo.cliente, fixo.fornecedor, [item_fixo(fixo.pet, 10)])
    criar_reserva(fixo.cliente, fixo.fornecedor, [item_fixo(fixo.pet, 11)])

    Agendamento.objects.filter(reserva=primeira).update(status=StatusAgendamento.EXPIRADO)
    [de_novo] = criar_reserva(
        fixo.cliente, fixo.fornecedor, [item_fixo(fixo.pet, 10, profissional=fixo.a2)]
    ).agendamentos.all()

    assert de_novo.inicio == local_(10)


@pytest.mark.django_db
def test_pet_apagado_entre_o_carrinho_e_o_confirmar_e_recusado(fixo):
    """O lock relê a linha: pet que não existe mais não vira 500 de FK."""
    mel = segundo_pet(fixo.cliente)
    item = item_fixo(mel, 10)
    type(mel).objects.filter(pk=mel.pk).delete()
    antes = contagem()

    with pytest.raises(ReservaInvalida, match="não está mais na sua conta"):
        criar_reserva(fixo.cliente, fixo.fornecedor, [item])
    assert contagem() == antes


@pytest.mark.django_db
def test_segundo_toque_numa_parada_de_uma_vaga_e_recusa_do_pet_e_nao_da_vaga(movel):
    """A ordem das conferências: com a parada já cheia pelo próprio Thor, quem
    responde é o pet — é isso que deixa a view levar à reserva que deu certo."""
    p = declarar(movel, 15, 1)
    primeira = criar_reserva(movel.cliente, movel.fornecedor, [item_movel(movel.pet, p)], endereco=movel.endereco)

    with pytest.raises(PetJaAgendado) as excinfo:
        criar_reserva(movel.cliente, movel.fornecedor, [item_movel(movel.pet, p)], endereco=movel.endereco)

    assert excinfo.value.existente.reserva == primeira


@pytest.mark.django_db
def test_a_reserva_trava_os_pets_em_ordem_de_id_antes_do_primeiro_insert(fixo):
    """§10.9 — o topo da cadeia: o FOR UPDATE dos pets vem antes do INSERT da
    `Reserva` (que pega o Fornecedor), ordenado, para duas reservas com pets em
    comum travarem na mesma ordem."""
    mel = segundo_pet(fixo.cliente)
    with CaptureQueriesContext(connection) as consultas:
        criar_reserva(
            fixo.cliente, fixo.fornecedor, [item_fixo(mel, 10), item_fixo(fixo.pet, 10, profissional=fixo.a2)]
        )

    sqls = [q["sql"] for q in consultas.captured_queries]
    trava_pets = next(i for i, sql in enumerate(sqls) if 'FROM "pets_pet"' in sql and "FOR UPDATE" in sql)
    insere_reserva = next(i for i, sql in enumerate(sqls) if sql.startswith('INSERT INTO "agendamentos_reserva"'))
    assert trava_pets < insere_reserva
    assert "ORDER BY" in sqls[trava_pets]


@pytest.mark.django_db(transaction=True, serialized_rollback=True)
def test_concorrencia_dois_toques_em_confirmar_so_uma_reserva_do_mesmo_pet(movel):
    """Dois toques: as duas requisições levam o mesmo carrinho. t2 espera; quando
    acorda, vê o agendamento comitado de t1 e recusa pelo pet — numa parada de 2
    vagas, onde vaga e van ainda sobram."""
    p = declarar(movel, 15, 2)

    def reservar():
        return criar_reserva(movel.cliente, movel.fornecedor, [item_movel(movel.pet, p)], endereco=movel.endereco)

    de_t1, de_t2 = corrida(reservar, reservar)

    assert isinstance(de_t1, Reserva)
    assert isinstance(de_t2, PetJaAgendado), de_t2
    assert Agendamento.objects.filter(pet=movel.pet, status__in=STATUS_ATIVOS).count() == 1


@pytest.mark.django_db(transaction=True, serialized_rollback=True)
def test_concorrencia_o_mesmo_pet_com_profissionais_diferentes_so_o_lock_do_pet_segura(fixo):
    """A corrida que SÓ o lock do pet fecha (revisor-de-agenda, R1): duas abas,
    o Thor às 10h com a Amanda e às 10h com o Rafael — nenhum recurso em comum.
    Sem `_travar_pets`, t2 nem esperaria (o `corrida` exige a espera) e as duas
    gravariam o Thor em dois lugares."""
    de_t1, de_t2 = corrida(
        lambda: criar_reserva(fixo.cliente, fixo.fornecedor, [item_fixo(fixo.pet, 10)]),
        lambda: criar_reserva(fixo.cliente, fixo.fornecedor, [item_fixo(fixo.pet, 10, profissional=fixo.a2)]),
    )

    assert isinstance(de_t1, Reserva)
    assert isinstance(de_t2, PetJaAgendado), de_t2
    assert Agendamento.objects.filter(pet=fixo.pet, status__in=STATUS_ATIVOS).count() == 1


@pytest.mark.django_db(transaction=True, serialized_rollback=True)
def test_concorrencia_pets_em_ordem_cruzada_nao_dao_deadlock(fixo):
    """[Mel, Thor] contra [Thor, Mel]: os dois travam em ordem de id, então t2
    espera e acorda com a recusa do pet — nunca `HorarioOcupado`, que é a
    tradução de um `DeadlockDetected` (§10.6) e esconderia a volta do risco."""
    mel = segundo_pet(fixo.cliente)

    de_t1, de_t2 = corrida(
        lambda: criar_reserva(
            fixo.cliente, fixo.fornecedor, [item_fixo(mel, 10), item_fixo(fixo.pet, 10, profissional=fixo.a2)]
        ),
        lambda: criar_reserva(
            fixo.cliente, fixo.fornecedor, [item_fixo(fixo.pet, 10), item_fixo(mel, 10, profissional=fixo.a2)]
        ),
    )

    assert isinstance(de_t1, Reserva)
    assert isinstance(de_t2, PetJaAgendado), de_t2
