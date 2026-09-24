"""E3.4 — aceite da E3: o caminho em que a E4 vai pôr tela, ponta a ponta —
busca → composição → reserva (§3.4.9, §3.6.2, §3.8.7, §3.8.8, §4.18).

A pergunta de todo teste aqui é a do §4.18: o que a busca mostrou é o que a
reserva gravou? A próxima vaga que a listagem mostra tem que ser reservável, e
pelo preço que ela mostrou.

O que o CLIENTE faz passa só por serviço: endereço, pet, busca e reserva. O que
o onboarding concierge faz — catálogo, política de condição, buffer — vai por
ORM, como nos outros arquivos. O que o DONO declara (cobertura,
paradas, regra do fixo, van) vai pelos serviços dele, com o teto no caminho.
As cidades são as do piloto, semeadas com a faixa de CEP real.

⚠️ Pontes que a E4 vai ter de repetir, escritas aqui com serviços públicos —
atrito, não falta (decidido na E3.4):
- `ResultadoBusca.proxima_vaga` é um instante, e `criar_reserva` pede a
  `ParadaMovel`: a ponte é `vagas_livres_movel` + igualdade de início
  (`_vaga_da_proxima`).
- No fixo a busca não traz horário: compõe-se NA DATA escolhida (R4), pedem-se
  os `horarios_livres_fixo` com essa duração e filtra-se pela
  `janela_de_antecedencia()` — que `horarios_livres_fixo` não aplica.
"""

import datetime
from decimal import Decimal
from types import SimpleNamespace

import pytest
from django.apps import apps
from django.contrib.auth import get_user_model

from agendamentos.models import BuscaSemResultado, DiaSemana, ParadaMovel, StatusAgendamento
from agendamentos.services.busca import buscar_fornecedores
from agendamentos.services.disponibilidade import criar_regra_disponibilidade, horarios_livres_fixo
from agendamentos.services.parada_movel import declarar_parada, vagas_livres_movel
from agendamentos.services.reserva import ItemFixo, ItemMovel, criar_reserva, janela_de_antecedencia
from catalogo.models import ItemCatalogo, PrecoServico, Servico
from catalogo.services import compor_atendimento
from contas.models import Endereco, PerfilCliente
from contas.services import criar_endereco
from fornecedores.models import AtendimentoRegiao, PoliticaCondicao
from fornecedores.services import criar_atendimento_regiao, criar_van, derivar_regiao_do_endereco
from nucleo.tempo import fuso_parede, hoje_parede, instante_local
from pets.models import Raca
from pets.services import condicoes_do_pet, criar_pet
from regioes.models import Regiao
from tests.apoio_agenda import HOJE

AMANHA = HOJE + datetime.timedelta(days=1)  # quinta, 17/09 — o dia das paradas do móvel
SEGUNDA = datetime.date(2026, 9, 21)  # o dia do fixo


# ─── O onboarding concierge ───


def _labrador(cliente, nome, peso_kg, data_nascimento, **campos):
    """Labrador sugere CURTO; o porte sai do peso (§3.3)."""
    return criar_pet(
        cliente=cliente,
        nome=nome,
        especie="CAO",
        raca=Raca.objects.get(nome="Labrador Retriever", especie="CAO"),
        peso_kg=peso_kg,
        data_nascimento=data_nascimento,
        **campos,
    )


def _cadastrar(fornecedor, servico, porte, preco_centavos, duracao_minutos):
    """Uma célula COBRADO de CAO·CURTO — não há serviço que persista catálogo;
    no MVP quem cadastra é o concierge (§5.6)."""
    item, _ = ItemCatalogo.objects.get_or_create(fornecedor=fornecedor, servico=servico)
    return PrecoServico.objects.create(
        item_catalogo=item,
        especie="CAO",
        porte=porte,
        pelagem="CURTO",
        modo=PrecoServico.Modo.COBRADO,
        preco_centavos=preco_centavos,
        duracao_minutos=duracao_minutos,
    )


def _atender(fornecedor, slug, acrescimo_minutos):
    """A política nasce `atende=False` (§4.9); o concierge liga."""
    PoliticaCondicao.objects.filter(fornecedor=fornecedor, condicao__slug=slug).update(
        atende=True, acrescimo_minutos=acrescimo_minutos
    )


@pytest.fixture
def aceite(duas_empresas, relogio):
    """Relógio em 16/09 9h. O tutor mora em Santo André, uma das cidades do
    piloto já semeadas com a faixa de CEP real (`regioes` 0002), e chega a
    ela pelo próprio endereço: a busca da E4 parte daí, não de uma `Regiao`
    escolhida.

    Móvel A: declara atender Santo André; vaga de 60 min, uma van (`van_a`),
    buffer de 10 e AGRESSIVO com +15. O carrinho do Thor (banho 20 + corte 10)
    dá 20 + 10 + 15 + 10 = 55 → 60: cabe na vaga (regra B) e custa 11500. Os
    outros fornecedores de `duas_empresas` não cobrem Santo André."""
    d = duas_empresas
    cliente = PerfilCliente.objects.create(
        user=get_user_model().objects.create_user(username="tutor_aceite"), telefone="11955554444"
    )
    casa = criar_endereco(cliente, "09010-000", "Rua do Tutor", "10", apelido="casa", padrao=True)
    assert (casa.regiao.nome, casa.regiao.tipo) == ("Santo André", Regiao.Tipo.CIDADE)
    thor = _labrador(cliente, "Thor", "30.00", datetime.date(2022, 1, 1), agressivo=True)
    assert (thor.porte, thor.pelagem) == ("GRANDE", "CURTO")

    movel = d.fornecedor_a_movel
    criar_atendimento_regiao(movel, casa.regiao, AtendimentoRegiao.Tipo.ATENDIMENTO_MOVEL)
    type(movel).objects.filter(pk=movel.pk).update(buffer_minutos=10)
    movel.refresh_from_db()
    banho = Servico.objects.get(slug="banho")
    corte = Servico.objects.get(slug="corte-unhas")
    for porte, preco_banho, preco_corte in (("GRANDE", 9000, 2500), ("PEQUENO", 5000, 2000)):
        _cadastrar(movel, banho, porte, preco_banho, 20)
        _cadastrar(movel, corte, porte, preco_corte, 10)
    _atender(movel, "AGRESSIVO", 15)

    return SimpleNamespace(
        **vars(d),
        cliente=cliente,
        casa=casa,
        cidade=casa.regiao,
        thor=thor,
        movel=movel,
        banho=banho,
        corte=corte,
        carrinho=[banho, corte],
    )


# ─── As pontes e o apoio ───


def _declarar(fornecedor, regiao, dia, hora, vagas):
    """O dono abre o horário pelo serviço dele — o teto de vans no caminho (3.5.5.6)."""
    return declarar_parada(
        ParadaMovel(fornecedor=fornecedor, regiao=regiao, data=dia, horario_inicio=datetime.time(hora), vagas=vagas)
    )


def _vaga_da_proxima(resultado, regiao):
    """A PONTE da E4: a busca devolve o instante da próxima vaga, e
    `criar_reserva` pede a `ParadaMovel`. Relê as vagas livres do dia e fica
    com a de mesmo início — exatamente uma, pela `parada_movel_unica`
    (fornecedor, região, data, horário). Atrito registrado na E3.4: a busca
    poderia devolver a `VagaLivre` direto."""
    data_local = resultado.proxima_vaga.astimezone(fuso_parede()).date()
    [vaga] = [
        vaga
        for vaga in vagas_livres_movel(resultado.fornecedor, regiao, data_local)
        if vaga.inicio == resultado.proxima_vaga
    ]
    return vaga


def _do(resultados, fornecedor):
    [resultado] = [resultado for resultado in resultados if resultado.fornecedor == fornecedor]
    return resultado


def _soma_dos_itens(agendamento):
    return sum(agendamento.itens.values_list("preco_centavos", flat=True))


def _endereco_da(reserva):
    """O snapshot do endereço (§3.6.10, E3.5), relido do banco."""
    reserva.refresh_from_db()
    return (
        reserva.endereco_cep,
        reserva.endereco_logradouro,
        reserva.endereco_numero,
        reserva.endereco_complemento,
        reserva.endereco_bairro_texto,
        reserva.endereco_regiao,
    )


def _linhas_por_tabela():
    """Todas as tabelas, não só as que se espera que mudem — é o que dá
    sentido a "e nada mais"."""
    return {model._meta.label: model._base_manager.count() for model in apps.get_models()}


# ─── Móvel (onda 1) ───


@pytest.mark.django_db
def test_movel_a_proxima_vaga_da_busca_e_reservavel_pelo_preco_mostrado(aceite):
    """O teste central da E3: o que a listagem mostra — *"vai até você ·
    próxima vaga: quinta, 15h · R$ 115"* — é o que a reserva grava. A isca de
    hoje às 9h está aberta, mas dentro da antecedência mínima: a busca tem que
    pular, senão a E4 mostraria uma vaga que o checkout recusa."""
    a = aceite
    _declarar(a.movel, a.cidade, HOJE, 9, vagas=1)  # a isca
    _declarar(a.movel, a.cidade, AMANHA, 15, vagas=1)

    [resultado] = buscar_fornecedores(a.cidade, pet=a.thor, servicos=a.carrinho)
    assert resultado.fornecedor == a.movel
    assert resultado.proxima_vaga == instante_local(AMANHA, datetime.time(15))

    vaga = _vaga_da_proxima(resultado, a.cidade)
    reserva = criar_reserva(
        a.cliente,
        resultado.fornecedor,
        [ItemMovel(pet=a.thor, parada=vaga.parada, servicos=a.carrinho)],
        endereco=a.casa,
    )

    # A van sabe aonde ir: a casa de onde a busca partiu, copiada (§3.6.10, §4.7).
    assert _endereco_da(reserva) == ("09010000", "Rua do Tutor", "10", "", "", a.cidade)
    [agendamento] = reserva.agendamentos.all()
    assert agendamento.inicio == resultado.proxima_vaga
    assert agendamento.valor_centavos == resultado.preco_centavos == _soma_dos_itens(agendamento) == 11500
    snapshot = (
        agendamento.porte,
        agendamento.pelagem,
        agendamento.peso_kg,
        agendamento.condicoes_aplicadas,
        agendamento.buffer_minutos,
    )
    assert snapshot == ("GRANDE", "CURTO", Decimal("30.00"), [{"slug": "AGRESSIVO", "acrescimo_minutos": 15}], 10)
    # "Do pet naquele dia": as condições são as da data do atendimento (R4).
    assert [condicao["slug"] for condicao in agendamento.condicoes_aplicadas] == condicoes_do_pet(a.thor, AMANHA)
    assert (agendamento.van, agendamento.parada_movel) == (a.van_a, vaga.parada)
    assert agendamento.status == StatusAgendamento.AGUARDANDO_PAGAMENTO


@pytest.mark.django_db
def test_movel_dois_pets_em_paralelo_na_mesma_parada(aceite):
    """§10.5 — "duas vagas às 15h" são duas vans no mesmo endereço. A busca é
    por pet (§3.8.7): cada agendamento grava o preço que a busca mostrou para
    ELE, e o snapshot DELE. A G43 aceita — mesmo início, união contínua.

    "Cabem os dois?" não sai do `ResultadoBusca`, e sim de
    `VagaLivre.disponiveis`, do outro lado da ponte."""
    a = aceite
    van2 = criar_van(a.movel, "Van 2", "AAA0A02")
    mel = _labrador(a.cliente, "Mel", "8.00", datetime.date(2023, 1, 1))
    assert (mel.porte, mel.pelagem) == ("PEQUENO", "CURTO")
    _declarar(a.movel, a.cidade, AMANHA, 15, vagas=2)

    [do_thor] = buscar_fornecedores(a.cidade, pet=a.thor, servicos=a.carrinho)
    [da_mel] = buscar_fornecedores(a.cidade, pet=mel, servicos=a.carrinho)
    assert do_thor.proxima_vaga == da_mel.proxima_vaga
    vaga = _vaga_da_proxima(do_thor, a.cidade)
    assert vaga.disponiveis == 2

    reserva = criar_reserva(
        a.cliente,
        a.movel,
        [
            ItemMovel(pet=a.thor, parada=vaga.parada, servicos=a.carrinho),
            ItemMovel(pet=mel, parada=vaga.parada, servicos=a.carrinho),
        ],
        endereco=a.casa,
    )

    # Um endereço por RESERVA, não por pet: as duas vans vão à mesma casa (§3.6.4).
    assert _endereco_da(reserva) == ("09010000", "Rua do Tutor", "10", "", "", a.cidade)
    por_pet = {agendamento.pet: agendamento for agendamento in reserva.agendamentos.all()}
    assert set(por_pet) == {a.thor, mel}
    assert {agendamento.inicio for agendamento in por_pet.values()} == {do_thor.proxima_vaga}
    assert {agendamento.van for agendamento in por_pet.values()} == {a.van_a, van2}

    ag_thor, ag_mel = por_pet[a.thor], por_pet[mel]
    assert ag_thor.valor_centavos == do_thor.preco_centavos == _soma_dos_itens(ag_thor) == 11500
    assert ag_mel.valor_centavos == da_mel.preco_centavos == _soma_dos_itens(ag_mel) == 7000
    assert (ag_thor.porte, ag_thor.peso_kg, ag_thor.condicoes_aplicadas) == (
        "GRANDE",
        Decimal("30.00"),
        [{"slug": "AGRESSIVO", "acrescimo_minutos": 15}],
    )
    assert (ag_mel.porte, ag_mel.peso_kg, ag_mel.condicoes_aplicadas) == ("PEQUENO", Decimal("8.00"), [])


# ─── Fixo ───


@pytest.mark.django_db
def test_fixo_pet_que_vira_idoso_ate_a_data_tem_o_acrescimo_e_o_preco_da_busca(aceite):
    """R4 — o Duque (GRANDE, IDOSO aos 8) faz 8 anos entre a busca e o
    atendimento. A busca afere em `hoje_parede()` e não vê IDOSO; a reserva
    afere na data e vê. O preço concorda mesmo assim — o acréscimo é minuto,
    não dinheiro (R5) — e o `fim` carrega o acréscimo.

    O fluxo é o que a E4 fará no fixo, que não tem próxima vaga: compor NA DATA
    escolhida, pedir os horários com essa duração e filtrar pela janela de
    antecedência. Composto em hoje (60 min), a grade ofereceria 17h, e a
    reserva recusaria."""
    a = aceite
    fixo = a.fornecedor_a_fixo
    # O CEP do fixo (09000-000) é de Santo André: a região sai dele (§3.8.1).
    derivar_regiao_do_endereco(fixo)
    fixo.save(update_fields=["endereco_cep", "endereco_regiao"])
    assert fixo.endereco_regiao == a.cidade
    criar_regra_disponibilidade(fixo, DiaSemana.SEGUNDA, datetime.time(9), datetime.time(18))
    _cadastrar(fixo, a.banho, "GRANDE", 9000, 60)
    _atender(fixo, "IDOSO", 15)
    duque = _labrador(a.cliente, "Duque", "30.00", datetime.date(2018, 9, 18))
    # A premissa, guardada: se a semente de IDOSO mudar, o cenário não vira em
    # silêncio o caso "já idoso hoje".
    assert "IDOSO" not in condicoes_do_pet(duque, hoje_parede())
    assert "IDOSO" in condicoes_do_pet(duque, SEGUNDA)

    resultado = _do(buscar_fornecedores(a.cidade, pet=duque, servicos=[a.banho]), fixo)
    assert resultado.proxima_vaga is None

    composicao = compor_atendimento(fixo, duque, [a.banho], SEGUNDA)
    primeiro, ultimo = janela_de_antecedencia()
    horarios = [
        horario
        for horario in horarios_livres_fixo(fixo, SEGUNDA, composicao.duracao_minutos)
        if primeiro <= horario.inicio <= ultimo
    ]
    # A grade é a dos 90 min compostos na data: o último início é 16h30, não 17h.
    assert horarios[-1].inicio == instante_local(SEGUNDA, datetime.time(16, 30))
    escolhido = horarios[0]
    reserva = criar_reserva(
        a.cliente, resultado.fornecedor, [ItemFixo(pet=duque, inicio=escolhido.inicio, servicos=[a.banho])]
    )

    # Fixo sem taxi dog: ninguém vai até o tutor, e nada do endereço dele é guardado (§16.3).
    assert _endereco_da(reserva) == (None,) * 6
    [agendamento] = reserva.agendamentos.all()
    assert agendamento.inicio == instante_local(SEGUNDA, datetime.time(9))
    assert agendamento.fim - agendamento.inicio == datetime.timedelta(minutes=90)  # 60 + 15 = 75 → 90 na grade
    assert agendamento.condicoes_aplicadas == [{"slug": "IDOSO", "acrescimo_minutos": 15}]
    assert agendamento.valor_centavos == resultado.preco_centavos == _soma_dos_itens(agendamento) == 9000
    assert agendamento.profissional == escolhido.profissionais[0] == a.profissional_a


# ─── Busca vazia ───


@pytest.mark.django_db
def test_busca_vazia_grava_uma_busca_sem_resultado_e_nada_mais(aceite):
    """§4.13, §8.20 — a busca que não acha ninguém vira UMA linha de demanda,
    e só: olhar a vitrine não cria reserva, trava nem evento. O tutor busca a
    partir do endereço do trabalho, em São Caetano — curada, e ninguém cobre."""
    a = aceite
    trabalho = criar_endereco(a.cliente, "09510-000", "Avenida do Trabalho", "200", apelido="trabalho")
    vazia = trabalho.regiao
    assert (vazia.nome, vazia.tipo) == ("São Caetano do Sul", Regiao.Tipo.CIDADE)
    antes = _linhas_por_tabela()

    assert buscar_fornecedores(trabalho.regiao, pet=a.thor, servicos=a.carrinho) == []

    depois = _linhas_por_tabela()
    mudou = {tabela: depois[tabela] - antes[tabela] for tabela in antes if depois[tabela] != antes[tabela]}
    assert mudou == {"agendamentos.BuscaSemResultado": 1}
    linha = BuscaSemResultado.objects.get()
    assert (linha.regiao, linha.especie, linha.porte, linha.pelagem, linha.servicos) == (
        vazia,
        "CAO",
        "GRANDE",
        "CURTO",
        sorted([a.banho.pk, a.corte.pk]),
    )


# ─── O catálogo é presente, o agendamento é passado ───


@pytest.mark.django_db
def test_preco_novo_na_celula_muda_a_busca_e_nao_o_agendamento(aceite):
    """§3.6.1 — o dono sobe o banho depois da reserva. A vitrine seguinte
    mostra o preço novo, o mesmo da composição de agora; o agendamento
    continua com o que foi mostrado — é ele que vira prova numa contestação."""
    a = aceite
    _declarar(a.movel, a.cidade, AMANHA, 15, vagas=1)
    [antes] = buscar_fornecedores(a.cidade, pet=a.thor, servicos=a.carrinho)
    vaga = _vaga_da_proxima(antes, a.cidade)
    reserva = criar_reserva(
        a.cliente, a.movel, [ItemMovel(pet=a.thor, parada=vaga.parada, servicos=a.carrinho)], endereco=a.casa
    )
    [agendamento] = reserva.agendamentos.all()

    # O concierge edita a célula — `PrecoServicoAdmin` não tem regra além do save.
    celula = PrecoServico.objects.get(item_catalogo__fornecedor=a.movel, item_catalogo__servico=a.banho, porte="GRANDE")
    celula.preco_centavos = 9900
    celula.save()

    [depois] = buscar_fornecedores(a.cidade, pet=a.thor, servicos=a.carrinho)
    agora = compor_atendimento(a.movel, a.thor, a.carrinho, hoje_parede())
    assert depois.preco_centavos == agora.preco_centavos == 12400
    # A única vaga foi consumida: sem próxima vaga, e ele continua na lista (§3.5.5.8).
    assert depois.proxima_vaga is None

    agendamento.refresh_from_db()
    assert agendamento.valor_centavos == antes.preco_centavos == 11500
    assert agendamento.itens.get(servico=a.banho).preco_centavos == 9000
    # O endereço também é passado: o tutor muda a casa, a ida marcada não muda.
    Endereco.objects.filter(pk=a.casa.pk).update(logradouro="Rua Nova", numero="99")
    assert _endereco_da(reserva) == ("09010000", "Rua do Tutor", "10", "", "", a.cidade)
