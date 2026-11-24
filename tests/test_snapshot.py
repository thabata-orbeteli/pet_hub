"""E3.2b — o congelamento: o snapshot do atendimento no `Agendamento` e as
linhas do carrinho em `ItemAgendamento` (§3.6.1–3.6.3, §3.4.9, §4.7).

Duas metades.

A primeira prova as TRAVAS DO BANCO, cada uma com um INSERT que viola — nunca
`full_clean()`. O que se prova aqui é a constraint, e é ela que continua valendo
quando a escrita vier de outro lugar (§4.19); validação em Python cai fora com o
primeiro `.objects.create()` de um caminho novo. Cada trava vem com o controle
positivo ao lado: sem ele, uma constraint escrita larga demais "passaria" no
teste de violação e recusaria o INSERT legítimo em silêncio.

A segunda prova que `criar_reserva` congela A PARTIR DA `Composicao`, e que o
congelado não se mexe quando o pet ou o catálogo mudam depois — §3.6.1, o
princípio inteiro desta etapa.
"""

import datetime
from decimal import Decimal
from types import SimpleNamespace

import pytest
from django.contrib import admin
from django.contrib.auth import get_user_model
from django.db import DataError, connection
from django.test import RequestFactory
from psycopg.errors import CheckViolation, UniqueViolation

from agendamentos.admin import CAMPOS_DO_AGENDAMENTO, AgendamentoAdmin, ItemAgendamentoInline
from agendamentos.models import Agendamento, ItemAgendamento, StatusAgendamento
from agendamentos.services.disponibilidade import criar_regra_disponibilidade
from agendamentos.services.reserva import HorarioOcupado, ItemFixo, ItemMovel, criar_reserva, ultima_observacao
from catalogo.models import ItemCatalogo, PrecoServico, Servico
from catalogo.services import definir_ancora
from fornecedores.models import PoliticaCondicao, Profissional
from nucleo.tempo import fuso_parede
from pets.models import CondicaoPet, Raca
from pets.services import criar_pet
from tests.apoio_agenda import criar_agendamento, deve_falhar_com

COBRADO = PrecoServico.Modo.COBRADO
INCLUSO = PrecoServico.Modo.INCLUSO

DIA = datetime.date(2026, 9, 21)  # segunda-feira

PRECO_BANHO = {"GRANDE": 9000, "PEQUENO": 5000}
PRECO_HIDRATACAO = {"GRANDE": 3000, "PEQUENO": 2000}


def local_(hora, minuto=0, dia=DIA):
    return datetime.datetime.combine(dia, datetime.time(hora, minuto), tzinfo=fuso_parede())


def _servico(slug):
    return Servico.objects.get(slug=slug)


def _cadastrar(fornecedor, slug, precos, duracao_minutos=60, modo=COBRADO):
    """Um serviço no catálogo do fornecedor, nos dois portes que os pets deste
    arquivo assumem — Thor (30 kg → GRANDE) e Mel (8 kg → PEQUENO)."""
    item = ItemCatalogo.objects.create(fornecedor=fornecedor, servico=_servico(slug))
    for porte, preco in precos.items():
        PrecoServico.objects.create(
            item_catalogo=item,
            especie="CAO",
            porte=porte,
            pelagem="CURTO",
            modo=modo,
            preco_centavos=preco,
            duracao_minutos=duracao_minutos,
        )
    return item


@pytest.fixture
def catalogo(agenda):
    """Banho e hidratação nos dois portes. A hidratação nasce `INCLUSO` SEM
    âncora — quem define a âncora é cada teste, porque é exatamente a diferença
    entre "congela 0/INCLUSO" e "congela avulso/COBRADO" (§3.4.9, R2).

    No móvel os serviços são mais CURTOS que a vaga de 60 min, de propósito: é
    o que deixa visível que o `fim` é a vaga inteira (regra A) enquanto os itens
    congelam a duração da célula."""
    _cadastrar(agenda.fornecedor_a_fixo, "banho", PRECO_BANHO)
    _cadastrar(agenda.fornecedor_a_fixo, "hidratacao", PRECO_HIDRATACAO, duracao_minutos=30, modo=INCLUSO)
    _cadastrar(agenda.fornecedor_a_movel, "banho", PRECO_BANHO, duracao_minutos=30)
    _cadastrar(agenda.fornecedor_a_movel, "hidratacao", PRECO_HIDRATACAO, duracao_minutos=15, modo=INCLUSO)
    return agenda


@pytest.fixture
def fixo(catalogo, relogio):
    criar_regra_disponibilidade(catalogo.fornecedor_a_fixo, 0, datetime.time(9), datetime.time(18))
    return catalogo


@pytest.fixture
def movel(catalogo, relogio):
    return catalogo


def segundo_pet(cliente, nome="Mel", **campos):
    return criar_pet(
        cliente=cliente,
        nome=nome,
        especie="CAO",
        raca=Raca.objects.get(nome="Labrador Retriever", especie="CAO"),
        peso_kg="8.00",
        data_nascimento=datetime.date(2023, 1, 1),
        **campos,
    )


def item_fixo(pet, hora, slugs=("banho",), profissional=None, **campos):
    """O plano mais comum: a Amanda. O segundo pet do paralelo passa o
    Rafael — desde a T-060 o checkout confere o plano, não atribui (G66)."""
    return ItemFixo(
        pet=pet,
        inicio=local_(hora),
        servicos=[_servico(slug) for slug in slugs],
        profissional=profissional or Profissional.objects.get(nome="Amanda"),
        **campos,
    )


def item_movel(pet, parada, slugs=("banho",), **campos):
    return ItemMovel(pet=pet, parada=parada, servicos=[_servico(slug) for slug in slugs], **campos)


def _item(agendamento, **campos):
    """Um `ItemAgendamento` plausível, para o teste mexer só no campo que quer
    provar. Passa por `objects.create` de propósito: é INSERT de verdade no
    banco, sem `full_clean` no caminho."""
    campos.setdefault("servico", _servico("banho"))
    campos.setdefault("nome", "Banho")
    campos.setdefault("modo", COBRADO)
    campos.setdefault("preco_centavos", 9000)
    campos.setdefault("duracao_minutos", 60)
    return ItemAgendamento.objects.create(agendamento=agendamento, **campos)


@pytest.fixture
def agendado(agenda):
    """Um `Agendamento` qualquer, só para pendurar itens."""
    return criar_agendamento(agenda, local_(10), local_(11), profissional=agenda.profissional_a)


# ─── 1. As travas do banco — INSERT que viola, e o controle ao lado ───


@pytest.mark.django_db
def test_modo_fora_da_lista_e_recusado_pelo_banco(agendado):
    """R1 — `compor()` recusa carrinho com célula `NAO_OFERECE`, então ela nunca
    vira linha. O que nunca deve existir na tabela tem trava, não convenção."""
    with deve_falhar_com(CheckViolation, "item_agendamento_modo_valido"):
        _item(agendado, modo="AVULSO")


@pytest.mark.django_db
def test_nao_oferece_nem_cabe_na_coluna(agendado):
    """A segunda trava do mesmo fato, e a que pega ANTES do CHECK: `modo` é
    `varchar(7)`, e `NAO_OFERECE` tem 11 caracteres. Duas camadas para o mesmo
    valor é de graça — a largura da coluna já era decisão, e este teste é o que
    impede alguém de alargá-la sem perceber o que estava segurando."""
    with pytest.raises(DataError):
        _item(agendado, modo=PrecoServico.Modo.NAO_OFERECE)


@pytest.mark.django_db
def test_cobrado_com_preco_zero_e_recusado_pelo_banco(agendado):
    """Metade da invariante do §3.4.9: se o preço zerou, o modo é INCLUSO — sem
    isso a tela mostraria "Cobrado · R$ 0,00"."""
    with deve_falhar_com(CheckViolation, "item_agendamento_incluso_e_preco_zero"):
        _item(agendado, modo=COBRADO, preco_centavos=0)


@pytest.mark.django_db
def test_incluso_com_preco_e_recusado_pelo_banco(agendado):
    """A outra metade, e a que o §3.4.9 nomeia: a tela nunca escreve "Incluso"
    em cima de um preço."""
    with deve_falhar_com(CheckViolation, "item_agendamento_incluso_e_preco_zero"):
        _item(agendado, modo=INCLUSO, preco_centavos=500)


@pytest.mark.django_db
def test_controle_as_duas_combinacoes_legitimas_entram(agendado):
    """O controle positivo da invariante: escrita larga demais recusaria estes
    dois, e os testes acima passariam do mesmo jeito."""
    _item(agendado, modo=COBRADO, preco_centavos=9000)
    _item(agendado, servico=_servico("hidratacao"), nome="Hidratação", modo=INCLUSO, preco_centavos=0)

    assert agendado.itens.count() == 2


@pytest.mark.django_db
def test_preco_negativo_e_recusado_pelo_banco(agendado):
    """`>= 0` vem do próprio `PositiveIntegerField` — o CHECK inline que o
    Postgres batiza de `<tabela>_<coluna>_check`. Sem ele, `COBRADO` com −500
    passaria pela invariante do INCLUSO (falso = falso)."""
    with deve_falhar_com(CheckViolation, "agendamentos_itemagendamento_preco_centavos_check"):
        _item(agendado, preco_centavos=-500)


@pytest.mark.django_db
def test_duracao_zero_e_recusada_pelo_banco(agendado):
    """Duração zero ocuparia agenda nenhuma — e a duração de toda célula soma,
    inclusive a da linha INCLUSA (§3.4.9)."""
    with deve_falhar_com(CheckViolation, "item_agendamento_duracao_positiva"):
        _item(agendado, duracao_minutos=0)


@pytest.mark.django_db
def test_mesmo_servico_duas_vezes_no_agendamento_e_recusado_pelo_banco(agendado):
    """O backstop de R6 ("entrou duas vezes no carrinho"): a recusa amigável
    está em `compor()`, e a trava impede que outro caminho a contorne."""
    _item(agendado)

    with deve_falhar_com(UniqueViolation, "item_agendamento_servico_unico"):
        _item(agendado)


@pytest.mark.django_db
def test_controle_mesmo_servico_em_dois_agendamentos_e_permitido(agenda, agendado):
    """Dois pets da mesma reserva tomam banho: a unicidade é POR agendamento,
    não por serviço."""
    outro = criar_agendamento(agenda, local_(10), local_(11), profissional=agenda.profissional_a2)
    _item(agendado)
    _item(outro)

    assert ItemAgendamento.objects.count() == 2


@pytest.mark.django_db
@pytest.mark.parametrize(
    ("campo", "constraint"),
    [
        ("valor_centavos", "agendamentos_agendamento_valor_centavos_check"),
        ("buffer_minutos", "agendamentos_agendamento_buffer_minutos_check"),
    ],
)
def test_snapshot_negativo_no_agendamento_e_recusado_pelo_banco(agenda, campo, constraint):
    with deve_falhar_com(CheckViolation, constraint):
        criar_agendamento(agenda, local_(10), local_(11), profissional=agenda.profissional_a, **{campo: -1})


@pytest.mark.django_db
def test_os_seis_campos_do_snapshot_sao_not_null(agenda):
    """§4.23 — nenhum tem default: snapshot esquecido estoura, não nasce vazio.
    A prova é do BANCO (`information_schema`), não do model: default de model
    some do `Meta`, `NOT NULL` da coluna não."""
    with connection.cursor() as cursor:
        cursor.execute(
            """SELECT column_name, is_nullable, column_default
               FROM information_schema.columns
               WHERE table_name = 'agendamentos_agendamento'
                 AND column_name IN ('valor_centavos', 'porte', 'pelagem', 'peso_kg',
                                     'condicoes_aplicadas', 'buffer_minutos')""",
        )
        colunas = {nome: (nulavel, padrao) for nome, nulavel, padrao in cursor.fetchall()}

    assert len(colunas) == 6
    assert all(valor == ("NO", None) for valor in colunas.values()), colunas


# ─── 2. `criar_reserva` congela a partir da Composicao ───


@pytest.mark.django_db
def test_fixo_multi_pet_congela_um_snapshot_por_pet(fixo):
    """§3.6.2, §3.6.4 — o snapshot é do `Agendamento`, não da `Reserva`: é ele
    que responde "por que o do Thor custou 90 e o da Mel, 50?"."""
    mel = segundo_pet(fixo.cliente)

    reserva = criar_reserva(fixo.cliente, fixo.fornecedor_a_fixo, [item_fixo(fixo.pet, 10), item_fixo(mel, 10, profissional=fixo.profissional_a2)])

    por_pet = {agendamento.pet: agendamento for agendamento in reserva.agendamentos.all()}
    thor, mel_ag = por_pet[fixo.pet], por_pet[mel]
    assert (thor.porte, thor.pelagem, thor.peso_kg) == ("GRANDE", "CURTO", Decimal("30.00"))
    assert (mel_ag.porte, mel_ag.pelagem, mel_ag.peso_kg) == ("PEQUENO", "CURTO", Decimal("8.00"))
    assert (thor.valor_centavos, mel_ag.valor_centavos) == (9000, 5000)
    assert (thor.condicoes_aplicadas, mel_ag.condicoes_aplicadas) == ([], [])
    assert (thor.buffer_minutos, mel_ag.buffer_minutos) == (0, 0)


@pytest.mark.django_db
def test_fixo_multi_pet_congela_os_itens_de_cada_pet_e_o_total_fecha(fixo):
    """§3.6.3 — congela-se linha a linha. E `valor_centavos` é a SOMA das
    linhas daquele pet: se um dia divergirem, o comprovante mente."""
    mel = segundo_pet(fixo.cliente)
    definir_ancora(ItemCatalogo.objects.get(fornecedor=fixo.fornecedor_a_fixo, servico__slug="hidratacao"), _servico("banho"))

    reserva = criar_reserva(
        fixo.cliente,
        fixo.fornecedor_a_fixo,
        [item_fixo(fixo.pet, 10, ("banho", "hidratacao")), item_fixo(mel, 10, profissional=fixo.profissional_a2)],
    )

    por_pet = {agendamento.pet: agendamento for agendamento in reserva.agendamentos.all()}
    assert [(i.nome, i.modo, i.preco_centavos, i.duracao_minutos) for i in por_pet[fixo.pet].itens.all()] == [
        ("Banho", COBRADO, 9000, 60),
        ("Hidratação", INCLUSO, 0, 30),
    ]
    assert [(i.nome, i.modo, i.preco_centavos) for i in por_pet[mel].itens.all()] == [("Banho", COBRADO, 5000)]
    for agendamento in reserva.agendamentos.all():
        assert agendamento.valor_centavos == sum(item.preco_centavos for item in agendamento.itens.all())


@pytest.mark.django_db
def test_movel_congela_o_mesmo_snapshot_embora_o_fim_seja_a_vaga_inteira(movel, relogio):
    """Regra A: no móvel o `fim` é o fim da vaga, não a duração composta. O
    snapshot não segue essa regra — ele é o que decidiu o preço."""
    reserva = criar_reserva(
        movel.cliente,
        movel.fornecedor_a_movel,
        [item_movel(movel.pet, movel.parada_a, ("banho", "hidratacao"))],
        endereco=movel.endereco,
    )

    [agendamento] = reserva.agendamentos.all()
    assert (agendamento.inicio, agendamento.fim) == (local_(11), local_(12))  # a vaga de 60 min
    assert agendamento.valor_centavos == 12000  # 9000 + 3000: hidratação sem âncora é COBRADA
    assert [(i.nome, i.modo, i.preco_centavos, i.duracao_minutos) for i in agendamento.itens.all()] == [
        ("Banho", COBRADO, 9000, 30),
        ("Hidratação", COBRADO, 3000, 15),
    ]
    # O bloco tem 60 min (a vaga); os serviços somam 45. O item congela a
    # duração da célula, o `fim` continua sendo a vaga — regra A intacta.
    assert sum(item.duracao_minutos for item in agendamento.itens.all()) == 45
    assert agendamento.valor_centavos == sum(item.preco_centavos for item in agendamento.itens.all())


@pytest.mark.django_db
def test_incluso_com_ancora_no_carrinho_congela_zero_e_incluso(fixo):
    """§3.4.9, R2 — o modo gravado é o EFETIVO. Com o banho no carrinho, a
    hidratação é cortesia: 0 e INCLUSO."""
    definir_ancora(ItemCatalogo.objects.get(fornecedor=fixo.fornecedor_a_fixo, servico__slug="hidratacao"), _servico("banho"))

    reserva = criar_reserva(fixo.cliente, fixo.fornecedor_a_fixo, [item_fixo(fixo.pet, 10, ("banho", "hidratacao"))])

    [agendamento] = reserva.agendamentos.all()
    hidratacao = agendamento.itens.get(servico__slug="hidratacao")
    assert (hidratacao.modo, hidratacao.preco_centavos) == (INCLUSO, 0)
    assert agendamento.valor_centavos == 9000  # só o banho


@pytest.mark.django_db
def test_incluso_sem_ancora_no_carrinho_congela_cobrado_com_o_preco_avulso(fixo):
    """O mesmo serviço, sem o banho junto: vira venda avulsa, COBRADO — e o
    preço congelado é o da célula, não zero."""
    definir_ancora(ItemCatalogo.objects.get(fornecedor=fixo.fornecedor_a_fixo, servico__slug="hidratacao"), _servico("banho"))

    reserva = criar_reserva(fixo.cliente, fixo.fornecedor_a_fixo, [item_fixo(fixo.pet, 10, ("hidratacao",))])

    [agendamento] = reserva.agendamentos.all()
    [hidratacao] = agendamento.itens.all()
    assert (hidratacao.modo, hidratacao.preco_centavos) == (COBRADO, 3000)
    assert agendamento.valor_centavos == 3000


@pytest.mark.django_db
def test_condicao_do_pet_e_congelada_com_slug_e_minutos(fixo):
    """§3.3.1 — lista de `{slug, acrescimo_minutos}`, e não FK para
    `CondicaoPet`: o acréscimo é o do fornecedor NAQUELE dia, e `IDOSO` é
    derivado na data do atendimento (R4). Nada disso sobrevive numa FK ao vivo.
    """
    PoliticaCondicao.objects.filter(
        fornecedor=fixo.fornecedor_a_fixo, condicao__slug=CondicaoPet.Slug.IDOSO
    ).update(atende=True, acrescimo_minutos=30)
    idoso = segundo_pet(fixo.cliente, nome="Bidu")
    idoso.data_nascimento = datetime.date(2014, 1, 1)  # 12 anos, PEQUENO → idoso aos 10
    idoso.save()

    reserva = criar_reserva(fixo.cliente, fixo.fornecedor_a_fixo, [item_fixo(idoso, 10)])

    [agendamento] = reserva.agendamentos.all()
    assert agendamento.condicoes_aplicadas == [{"slug": "IDOSO", "acrescimo_minutos": 30}]
    # 60 (banho) + 30 (condição) = 90, já na grade de 30 — o fim confirma que os
    # minutos congelados são os mesmos que ocuparam a agenda.
    assert agendamento.fim == local_(11, 30)


@pytest.mark.django_db
def test_buffer_do_fornecedor_e_congelado_e_nao_segue_o_fornecedor_depois(fixo):
    fixo.fornecedor_a_fixo.buffer_minutos = 15
    fixo.fornecedor_a_fixo.save()

    reserva = criar_reserva(fixo.cliente, fixo.fornecedor_a_fixo, [item_fixo(fixo.pet, 10)])

    fixo.fornecedor_a_fixo.buffer_minutos = 45
    fixo.fornecedor_a_fixo.save()

    [agendamento] = reserva.agendamentos.all()
    agendamento.refresh_from_db()
    assert agendamento.buffer_minutos == 15


@pytest.mark.django_db
def test_o_passado_nao_se_recalcula_quando_o_pet_e_a_celula_mudam_depois(fixo):
    """§3.6.1 — o coração desta etapa. O tutor corrige o peso (e o Thor muda de
    porte) e o fornecedor reajusta a tabela: o atendimento de ontem continua
    valendo o que valia, e é ele que vira prova numa contestação."""
    reserva = criar_reserva(fixo.cliente, fixo.fornecedor_a_fixo, [item_fixo(fixo.pet, 10)])
    [agendamento] = reserva.agendamentos.all()

    fixo.pet.peso_kg = Decimal("6.00")  # GRANDE → PEQUENO
    fixo.pet.save()
    PrecoServico.objects.filter(item_catalogo__fornecedor=fixo.fornecedor_a_fixo).update(preco_centavos=99900)

    agendamento.refresh_from_db()
    assert (agendamento.porte, agendamento.peso_kg) == ("GRANDE", Decimal("30.00"))
    assert agendamento.valor_centavos == 9000
    assert [(i.nome, i.preco_centavos) for i in agendamento.itens.all()] == [("Banho", 9000)]
    # E a FK continua viva ao lado do snapshot (§4.7): é ela que sustenta
    # relatório por serviço e "repetir o último atendimento".
    assert agendamento.itens.get().servico == _servico("banho")
    assert agendamento.pet == fixo.pet


@pytest.mark.django_db
def test_reserva_desfeita_no_meio_nao_deixa_item_nenhum(fixo):
    """§10.5 — tudo ou nada vale para os itens também: o Rafael do plano está
    ocupado às 14h, e a reserva de dois pets cai inteira — inclusive o Thor,
    que a Amanda chegou a receber."""
    mel = segundo_pet(fixo.cliente)
    criar_agendamento(fixo, local_(14), local_(15), profissional=fixo.profissional_a2, status=StatusAgendamento.AGENDADO)

    with pytest.raises(HorarioOcupado):
        criar_reserva(
            fixo.cliente,
            fixo.fornecedor_a_fixo,
            [item_fixo(fixo.pet, 14), item_fixo(mel, 14, profissional=fixo.profissional_a2)],
        )

    assert ItemAgendamento.objects.count() == 0
    assert Agendamento.objects.filter(reserva__cliente=fixo.cliente).count() == 1  # só o que o teste plantou


# ─── 2b. A observação do atendimento (E3.x4, catalogo-servicos.md §6.2) ───


def _criado_em(agendamento, dia):
    """`criado_em` é `auto_now_add` e o relógio congelado empataria tudo: quem
    decide "a mais recente" precisa de instantes diferentes, então o teste os
    fixa por UPDATE."""
    Agendamento.objects.filter(pk=agendamento.pk).update(
        criado_em=datetime.datetime(2026, 9, dia, 12, tzinfo=datetime.timezone.utc)
    )


@pytest.mark.django_db
def test_fixo_multi_pet_grava_a_observacao_de_cada_pet_sem_as_bordas(fixo):
    mel = segundo_pet(fixo.cliente)

    reserva = criar_reserva(
        fixo.cliente,
        fixo.fornecedor_a_fixo,
        [
            item_fixo(fixo.pet, 10, observacao="  tosa bem baixinha  "),
            item_fixo(mel, 10, profissional=fixo.profissional_a2, observacao="deixar a orelha comprida"),
        ],
    )

    por_pet = {agendamento.pet: agendamento.observacao_atendimento for agendamento in reserva.agendamentos.all()}
    assert por_pet == {fixo.pet: "tosa bem baixinha", mel: "deixar a orelha comprida"}


@pytest.mark.django_db
def test_movel_grava_a_observacao(movel):
    reserva = criar_reserva(
        movel.cliente,
        movel.fornecedor_a_movel,
        [item_movel(movel.pet, movel.parada_a, observacao="tosa ursinho")],
        endereco=movel.endereco,
    )

    [agendamento] = reserva.agendamentos.all()
    assert agendamento.observacao_atendimento == "tosa ursinho"


@pytest.mark.django_db
def test_sem_observacao_o_agendamento_nasce_com_texto_vazio(fixo):
    """Controle: quem não escreve nada não grava `None` nem espaço."""
    reserva = criar_reserva(
        fixo.cliente,
        fixo.fornecedor_a_fixo,
        [
            item_fixo(fixo.pet, 10),
            item_fixo(segundo_pet(fixo.cliente), 10, profissional=fixo.profissional_a2, observacao="   "),
        ],
    )

    assert {agendamento.observacao_atendimento for agendamento in reserva.agendamentos.all()} == {""}


@pytest.mark.django_db
def test_ultima_observacao_e_a_mais_recente_com_texto(agenda):
    velha = criar_agendamento(
        agenda, local_(9), local_(10), profissional=agenda.profissional_a, observacao_atendimento="tosa ursinho"
    )
    recente = criar_agendamento(
        agenda, local_(10), local_(11), profissional=agenda.profissional_a, observacao_atendimento="tosa bem baixinha"
    )
    sem_texto = criar_agendamento(agenda, local_(11), local_(12), profissional=agenda.profissional_a)
    _criado_em(velha, 1)
    _criado_em(recente, 2)
    _criado_em(sem_texto, 3)  # a mais nova não tem texto: pedido vazio não apaga o anterior

    assert ultima_observacao(agenda.pet) == "tosa bem baixinha"


@pytest.mark.django_db
def test_ultima_observacao_vale_qualquer_status_e_qualquer_fornecedor(agenda):
    """É o último desejo do tutor, mesmo que aquela reserva tenha expirado ou
    tenha sido em outro pet shop."""
    expirado = criar_agendamento(
        agenda,
        local_(9),
        local_(10),
        reserva=agenda.reserva_b_fixo,
        profissional=agenda.profissional_b,
        status=StatusAgendamento.EXPIRADO,
        observacao_atendimento="deixar a orelha comprida",
    )
    _criado_em(expirado, 1)

    assert ultima_observacao(agenda.pet) == "deixar a orelha comprida"


@pytest.mark.django_db
def test_ultima_observacao_nao_mistura_os_pets_do_mesmo_tutor(agenda):
    mel = segundo_pet(agenda.cliente)
    da_mel = criar_agendamento(
        SimpleNamespace(**{**vars(agenda), "pet": mel}),
        local_(9),
        local_(10),
        profissional=agenda.profissional_a,
        observacao_atendimento="tosa da Mel",
    )
    _criado_em(da_mel, 1)

    assert ultima_observacao(mel) == "tosa da Mel"
    assert ultima_observacao(agenda.pet) == ""  # o Thor não herda a da Mel


@pytest.mark.django_db
def test_ultima_observacao_sem_historico_e_texto_vazio(agenda):
    assert ultima_observacao(agenda.pet) == ""


# ─── 3. Admin: o congelado é só leitura ───


@pytest.mark.django_db
def test_admin_deixa_o_snapshot_readonly(agenda, agendado):
    """A mesma regra do horário (§10.10, decisão 4), dita na camada onde a
    pessoa clica: congelado é congelado, e a única porta é `criar_reserva`."""
    readonly = AgendamentoAdmin(Agendamento, admin.site).get_readonly_fields(None, agendado)

    snapshot = ("valor_centavos", "porte", "pelagem", "peso_kg", "condicoes_aplicadas", "buffer_minutos")
    assert set(snapshot) <= set(CAMPOS_DO_AGENDAMENTO)
    assert set(snapshot) <= set(readonly)


@pytest.mark.django_db
def test_admin_nao_deixa_criar_editar_nem_apagar_item(agendado):
    inline = ItemAgendamentoInline(Agendamento, admin.site)

    assert inline.has_add_permission(None, agendado) is False
    assert inline.has_change_permission(None, agendado) is False
    assert inline.has_delete_permission(None, agendado) is False
    assert set(inline.readonly_fields) == set(inline.fields)


@pytest.mark.django_db
def test_admin_nao_abre_a_observacao_para_edicao(agenda, agendado):
    """A porta é o form, não a lista: `save_model` só chama `remanejar`, que
    grava o recurso. Campo editável aqui seria edição que some em silêncio
    (§4.23) — e a única porta de escrita da observação é `criar_reserva`."""
    modeladmin = AgendamentoAdmin(Agendamento, admin.site)
    request = RequestFactory().get("/")
    request.user = get_user_model().objects.create_user(username="admin_obs", is_staff=True, is_superuser=True)

    assert "observacao_atendimento" in CAMPOS_DO_AGENDAMENTO
    assert "observacao_atendimento" in modeladmin.get_readonly_fields(request, agendado)
    assert "observacao_atendimento" not in modeladmin.get_form(request, agendado).base_fields
    # Controle: o recurso continua sendo a única coisa editável.
    assert "profissional" in modeladmin.get_form(request, agendado).base_fields
