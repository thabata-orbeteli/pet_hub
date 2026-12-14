"""Busca: distância em km, nota e ordenação — o serviço e o dado (T-039).

`docs/arch/modelagem-dados.md` §3.8.5, §3.8.6 · `cancelamentos.md` §8.1 ·
`architecture.md` §4.18 · `busca.html` 1, 10, 15, 16 · `busca-tablet-desktop.html` B1–B4.

O que se prova, por risco:
- **o km parte do centroide do bairro do tutor**, nunca de outro lugar: sem bairro, com
  bairro sem centroide, no Pet Móvel e no Pet Shop sem coordenada, o km não existe —
  e não vira zero;
- **o texto do km na borda**: abaixo de 1,0 é *"menos de 1 km"*, a partir de 1,0 é o km
  inteiro arredondado;
- **a nota só existe com a amostra mínima** e cada fornecedor só conta as próprias
  avaliações (§16.1), numa consulta só;
- **a ordem**: móveis no topo pela próxima vaga; preço pelo total, com a taxa do taxi dog
  só com o filtro e só quando ele busca no bairro; nota com 10+ primeiro;
- **o dado da `regioes` 0007**: 173 bairros com centroide, os 15 sem par nulos, cada
  ponto dentro da própria cidade, e a migration não pisa na curadoria.
"""

import datetime
import decimal
import importlib
import math

import pytest
from django.apps import apps

from agendamentos.models import Agendamento, Avaliacao, StatusAgendamento
from agendamentos.services.avaliacao import NotaDoPetShop, nota_do_pet_shop, notas_dos_pet_shops
from agendamentos.services.busca import Ordem, ProximaVaga, ResultadoBusca, buscar_fornecedores, ordenar_resultados
from fornecedores.models import AtendimentoRegiao, Fornecedor
from nucleo.templatetags.apresentacao import distancia_do_bairro
from nucleo.tempo import fuso_parede
from regioes.distancia import centroide, distancia_km
from regioes.models import Regiao
from tests.apoio_catalogo import catalogo_minimo

MIGRATION = importlib.import_module("regioes.migrations.0007_centroide_dos_bairros")


@pytest.fixture(autouse=True)
def _fornecedores_com_catalogo(duas_empresas):
    """T-069: a busca só mostra quem tem catálogo — ver `tests/apoio_catalogo.py`."""
    d = duas_empresas
    catalogo_minimo(d.fornecedor_a_fixo, d.fornecedor_a_movel, d.fornecedor_b_fixo, d.fornecedor_b_movel)


# ─── A conta ───


def test_distancia_de_um_ponto_a_ele_mesmo_e_zero():
    assert distancia_km("-23.660000", "-46.530000", "-23.660000", "-46.530000") == 0


def test_distancia_conhecida_um_grau_de_latitude():
    """Um grau de latitude no raio médio é π/180 · 6371,0088 ≈ 111,195 km."""
    assert distancia_km(0, 0, 1, 0) == pytest.approx(111.195, abs=0.001)
    assert distancia_km(decimal.Decimal("-23.5"), decimal.Decimal("-46.5"), -23.5, -46.5) == 0


def test_distancia_conhecida_um_grau_de_longitude_a_60_graus():
    """A 60° de latitude o grau de longitude encolhe pela metade (cos 60° = 0,5): ≈ 55,597
    km. Sem o `cos` da latitude no termo da longitude, a conta daria os 111 km de um grau de
    latitude — no ABC (−23,6°), um erro de ~9% no leste-oeste."""
    assert distancia_km(60, 0, 60, 1) == pytest.approx(55.597, abs=0.001)


def test_distancia_entre_dois_pontos_do_piloto_bate_com_outra_formula():
    """Latitude e longitude mudando juntas — o Centro de Santo André até o de São Bernardo
    (os pontos da `regioes` 0007) —, conferidos pela lei esférica dos cossenos, outra
    fórmula para a mesma distância no mesmo raio. Pega eixo trocado e termo faltando."""
    santo_andre, sao_bernardo = (-23.657919, -46.526443), (-23.709698, -46.550435)
    f1, l1, f2, l2 = map(math.radians, (*santo_andre, *sao_bernardo))
    lei_dos_cossenos = 6371.0088 * math.acos(
        math.sin(f1) * math.sin(f2) + math.cos(f1) * math.cos(f2) * math.cos(l2 - l1)
    )

    assert distancia_km(*santo_andre, *sao_bernardo) == pytest.approx(lei_dos_cossenos, abs=1e-6)
    assert lei_dos_cossenos == pytest.approx(6.2545, abs=0.0001)  # controle do valor de referência


@pytest.mark.parametrize(
    ("km", "texto"),
    [
        (0.0, "menos de 1 km do seu bairro"),
        (0.99, "menos de 1 km do seu bairro"),
        (1.0, "~1 km do seu bairro"),
        (1.49, "~1 km do seu bairro"),
        (1.5, "~2 km do seu bairro"),
        (2.5, "~3 km do seu bairro"),  # meio-para-cima; o arredondamento bancário daria 2
        (12.4, "~12 km do seu bairro"),
    ],
)
def test_texto_do_km_na_borda(km, texto):
    """`architecture.md` §4.18: km inteiro; abaixo de 1 km, *"menos de 1 km"* — a borda
    é o valor bruto, não o arredondado (0,99 não vira "~1 km")."""
    assert distancia_do_bairro(km) == texto


@pytest.mark.django_db
def test_centroide_so_de_bairro_com_as_duas_coordenadas(duas_empresas):
    cidade = duas_empresas.regiao
    Regiao.objects.filter(pk=cidade.pk).update(latitude="-23.600000", longitude="-46.500000")
    cidade.refresh_from_db()
    bairro = Regiao.objects.create(
        nome="Centro", uf="SP", tipo=Regiao.Tipo.BAIRRO, pai=cidade, latitude="-23.66", longitude="-46.53"
    )
    metade = Regiao.objects.create(nome="Metade", uf="SP", tipo=Regiao.Tipo.BAIRRO, pai=cidade, latitude="-23.6")
    bairro.refresh_from_db()  # o que sai do banco é `Decimal`

    assert centroide(bairro) == (decimal.Decimal("-23.660000"), decimal.Decimal("-46.530000"))
    assert centroide(cidade) is None  # a cidade nunca é ponto de partida, mesmo com coordenada
    assert centroide(metade) is None
    assert centroide(None) is None


# ─── O km no resultado da busca ───


@pytest.fixture
def com_km(duas_empresas, relogio):
    """A cidade de `duas_empresas` com o bairro "Centro" (com centroide) e o "Jardim"
    (sem). Dentro dela, três Pet Shops: "A Fixo" a ~5,56 km do centroide do Centro (0,05°
    de latitude), "C Perto" a ~0,56 km (0,005°) e "D Sem Coordenada"."""
    d = duas_empresas
    d.centro = Regiao.objects.create(
        nome="Centro", uf="SP", tipo=Regiao.Tipo.BAIRRO, pai=d.regiao, latitude="-23.000000", longitude="-46.000000"
    )
    d.jardim = Regiao.objects.create(nome="Jardim", uf="SP", tipo=Regiao.Tipo.BAIRRO, pai=d.regiao)
    empresa = d.fornecedor_a_fixo.empresa
    d.perto = Fornecedor.objects.create(
        status=Fornecedor.Status.APROVADO, empresa=empresa, tipo=Fornecedor.Tipo.FIXO, nome="C Perto"
    )
    d.sem_coordenada = Fornecedor.objects.create(
        status=Fornecedor.Status.APROVADO, empresa=empresa, tipo=Fornecedor.Tipo.FIXO, nome="D Sem Coordenada"
    )
    catalogo_minimo(d.perto, d.sem_coordenada)
    Fornecedor.objects.filter(pk__in=[d.fornecedor_a_fixo.pk, d.perto.pk, d.sem_coordenada.pk]).update(
        endereco_regiao=d.regiao
    )
    Fornecedor.objects.filter(pk=d.fornecedor_a_fixo.pk).update(
        endereco_latitude="-23.050000", endereco_longitude="-46.000000"
    )
    Fornecedor.objects.filter(pk=d.perto.pk).update(endereco_latitude="-23.005000", endereco_longitude="-46.000000")
    return d


def _por_nome(resultados):
    return {r.fornecedor.nome: r for r in resultados}


@pytest.mark.django_db
def test_km_sai_do_centroide_do_bairro_ate_a_coordenada_da_loja(com_km):
    r = _por_nome(buscar_fornecedores(com_km.regiao, regiao_do_endereco=com_km.centro))

    assert r["A Fixo"].distancia_km == pytest.approx(5.5598, abs=0.001)
    assert r["C Perto"].distancia_km == pytest.approx(0.5560, abs=0.001)


@pytest.mark.django_db
def test_km_da_loja_deslocada_so_na_longitude(com_km):
    """0,05° a leste do centroide, na mesma latitude: ≈ 5,118 km (o grau de longitude
    encolhe por cos 23°). Pega a latitude e a longitude da loja trocadas, e o termo da
    longitude sem o `cos` (daria os 5,56 km do teste acima)."""
    Fornecedor.objects.filter(pk=com_km.fornecedor_a_fixo.pk).update(
        endereco_latitude="-23.000000", endereco_longitude="-45.950000"
    )
    r = _por_nome(buscar_fornecedores(com_km.regiao, regiao_do_endereco=com_km.centro))

    assert r["A Fixo"].distancia_km == pytest.approx(5.1178, abs=0.001)


@pytest.mark.django_db
def test_pet_movel_e_pet_shop_sem_coordenada_nao_tem_km(com_km):
    r = _por_nome(buscar_fornecedores(com_km.regiao, regiao_do_endereco=com_km.centro))

    assert r["A Fixo"].distancia_km is not None  # controle: o mesmo bairro dá km ao Pet Shop com coordenada
    assert r["A Móvel"].distancia_km is None
    assert r["B Móvel"].distancia_km is None
    assert r["D Sem Coordenada"].distancia_km is None


@pytest.mark.django_db
@pytest.mark.parametrize("origem", ["nenhuma", "cidade", "jardim"])
def test_sem_centroide_de_partida_nao_ha_km(com_km, origem):
    """Visitante só com a cidade, endereço só na cidade (*"Meu bairro não está na
    lista"*) e bairro sem centroide: o km não existe — nunca vira zero."""
    regiao_do_endereco = {"nenhuma": None, "cidade": com_km.regiao, "jardim": com_km.jardim}[origem]
    r = _por_nome(buscar_fornecedores(com_km.regiao, regiao_do_endereco=regiao_do_endereco))

    assert r["A Fixo"].distancia_km is None
    assert r["C Perto"].distancia_km is None


@pytest.mark.django_db
def test_a_ordem_do_servico_continua_nome_e_id(com_km):
    """A ordem da tela é `ordenar_resultados`; o serviço segue `(nome, id)` — a lista
    que ele devolve é a base estável do desempate."""
    nomes = [r.fornecedor.nome for r in buscar_fornecedores(com_km.regiao, regiao_do_endereco=com_km.centro)]
    assert nomes == ["A Fixo", "A Móvel", "B Móvel", "C Perto", "D Sem Coordenada"]


@pytest.mark.django_db
def test_taxa_do_taxi_dog_vai_no_resultado_de_quem_oferece(com_km):
    Fornecedor.objects.filter(pk=com_km.fornecedor_a_fixo.pk).update(
        taxi_dog_modo=Fornecedor.TaxiDogModo.COM_TAXA, taxi_dog_preco_centavos=2000, deslocamento_medio_minutos=20
    )
    Fornecedor.objects.filter(pk=com_km.perto.pk).update(
        taxi_dog_modo=Fornecedor.TaxiDogModo.INCLUSO, deslocamento_medio_minutos=20
    )
    for fornecedor in (com_km.fornecedor_a_fixo, com_km.perto):
        AtendimentoRegiao.objects.create(fornecedor=fornecedor, regiao=com_km.centro, tipo=AtendimentoRegiao.Tipo.TAXI_DOG)

    r = _por_nome(buscar_fornecedores(com_km.regiao, regiao_do_endereco=com_km.centro))

    assert r["A Fixo"].taxi_dog_centavos == 2000
    assert r["C Perto"].taxi_dog_centavos == 0  # incluso: 0, nunca `None`
    assert r["D Sem Coordenada"].taxi_dog_centavos is None
    assert r["A Móvel"].taxi_dog_centavos is None


# ─── A nota ───


def _avaliacoes(reserva, pet, profissional, notas, hora):
    """Uma avaliação por pet atendido — um agendamento concluído por nota, um por dia,
    na `hora` dada (nem o profissional nem o pet sobrepõem)."""
    for indice, nota in enumerate(notas):
        inicio = datetime.datetime(2026, 8, 3, hora, tzinfo=fuso_parede()) + datetime.timedelta(days=indice)
        agendamento = Agendamento.objects.create(
            reserva=reserva,
            pet=pet,
            profissional=profissional,
            inicio=inicio,
            fim=inicio + datetime.timedelta(hours=1),
            status=StatusAgendamento.CONCLUIDO,
            valor_centavos=9000,
            porte=pet.porte,
            pelagem=pet.pelagem,
            peso_kg=pet.peso_kg,
            condicoes_aplicadas=[],
            buffer_minutos=0,
        )
        Avaliacao.objects.create(agendamento=agendamento, nota=nota)


@pytest.fixture
def com_notas(agenda, relogio):
    """O Pet Shop A com 10 avaliações (média 4,6) e o B com 9, os dois na cidade."""
    Fornecedor.objects.filter(pk=agenda.fornecedor_b_fixo.pk).update(endereco_regiao=agenda.regiao)
    Fornecedor.objects.filter(pk=agenda.fornecedor_a_fixo.pk).update(endereco_regiao=agenda.regiao)
    _avaliacoes(agenda.reserva_a_fixo, agenda.pet, agenda.profissional_a, [5] * 7 + [4] * 2 + [3], hora=10)
    _avaliacoes(agenda.reserva_b_fixo, agenda.pet, agenda.profissional_b, [5] * 9, hora=14)
    return agenda


@pytest.mark.django_db
def test_notas_numa_consulta_so_e_cada_um_com_as_suas(com_notas, django_assert_num_queries):
    with django_assert_num_queries(1):
        notas = notas_dos_pet_shops([com_notas.fornecedor_a_fixo, com_notas.fornecedor_b_fixo])

    assert notas == {com_notas.fornecedor_a_fixo.pk: NotaDoPetShop(decimal.Decimal("4.6"), 10)}
    assert nota_do_pet_shop(com_notas.fornecedor_a_fixo) == notas[com_notas.fornecedor_a_fixo.pk]
    assert nota_do_pet_shop(com_notas.fornecedor_b_fixo) is None  # 9: abaixo da amostra mínima


@pytest.mark.django_db
def test_media_arredonda_meio_para_cima(agenda, relogio):
    """12 avaliações somando 51: média 4,25 → 4,3 (meio-para-cima, como o `quantize`
    promete); o bancário daria 4,2."""
    _avaliacoes(agenda.reserva_a_fixo, agenda.pet, agenda.profissional_a, [4] * 9 + [5] * 3, hora=10)

    nota = notas_dos_pet_shops([agenda.fornecedor_a_fixo])[agenda.fornecedor_a_fixo.pk]

    assert nota == NotaDoPetShop(decimal.Decimal("4.3"), 12)
    assert nota.texto == "★ 4,3 · 12 avaliações"


@pytest.mark.django_db
def test_resultado_da_busca_leva_a_nota_so_com_a_amostra_minima(com_notas):
    r = _por_nome(buscar_fornecedores(com_notas.regiao))

    assert r["A Fixo"].nota == NotaDoPetShop(decimal.Decimal("4.6"), 10)
    assert r["B Fixo"].nota is None
    assert r["A Móvel"].nota is None


# ─── A ordem ───


def _r(nome, tipo=Fornecedor.Tipo.FIXO, *, km=None, vaga_em=None, preco=None, nota=None, taxa=None, cobre=None):
    """Um `ResultadoBusca` de mentira — a ordem é pura, não precisa de banco."""
    proxima = None
    if vaga_em is not None:
        proxima = ProximaVaga(parada=None, inicio=datetime.datetime(2026, 9, vaga_em, 14, tzinfo=fuso_parede()), disponiveis=1)
    return ResultadoBusca(
        fornecedor=Fornecedor(nome=nome, tipo=tipo),
        tipo=tipo,
        selo_vai_ate_voce=tipo == Fornecedor.Tipo.MOVEL,
        preco_centavos=preco,
        proxima_vaga=proxima,
        oferece_taxi_dog=taxa is not None,
        taxi_dog_cobre_o_bairro=cobre,
        distancia_km=km,
        nota=None if nota is None else NotaDoPetShop(decimal.Decimal(nota[0]), nota[1]),
        taxi_dog_centavos=taxa,
    )


def _nomes(resultados):
    return [r.fornecedor.nome for r in resultados]


MOVEL = Fornecedor.Tipo.MOVEL


def test_por_distancia_os_moveis_vem_primeiro_pela_proxima_vaga():
    lista = [
        _r("Loja Longe", km=4.2),
        _r("Van Sem Vaga", MOVEL),
        _r("Loja Sem Coordenada"),
        _r("Van Quarta", MOVEL, vaga_em=23),
        _r("Loja Perto", km=0.4),
        _r("Van Segunda", MOVEL, vaga_em=21),
    ]
    assert _nomes(ordenar_resultados(lista, Ordem.DISTANCIA)) == [
        "Van Segunda",
        "Van Quarta",
        "Van Sem Vaga",
        "Loja Perto",
        "Loja Longe",
        "Loja Sem Coordenada",
    ]


def test_empate_mantem_a_ordem_que_o_servico_deu():
    lista = [_r("B", km=2.0), _r("A", km=2.0)]
    assert _nomes(ordenar_resultados(lista, Ordem.DISTANCIA)) == ["B", "A"]


def test_a_ordem_usa_o_km_bruto_nao_o_do_texto():
    """Os dois aparecem como "~1 km"; ordenar pelo arredondado deixaria a ordem do serviço."""
    lista = [_r("Um e Quatro", km=1.4), _r("Um e Dois", km=1.2)]
    assert _nomes(ordenar_resultados(lista, Ordem.DISTANCIA)) == ["Um e Dois", "Um e Quatro"]


def test_por_preco_o_total_e_no_empate_o_mais_perto():
    lista = [
        _r("Cara", km=0.5, preco=13500),
        _r("Barata Longe", km=4.0, preco=7500),
        _r("Van", MOVEL, vaga_em=22, preco=7500),
        _r("Barata Perto", km=1.0, preco=7500),
    ]
    assert _nomes(ordenar_resultados(lista, Ordem.PRECO)) == ["Van", "Barata Perto", "Barata Longe", "Cara"]


def test_preco_soma_a_taxa_do_taxi_dog_so_com_o_filtro_e_so_quando_busca_no_bairro():
    lista = [
        _r("Com Taxa", km=1.0, preco=9000, taxa=2000, cobre=True),  # 11000 com o filtro
        _r("Incluso", km=2.0, preco=9500, taxa=0, cobre=True),  # 9500
        _r("Fora do Bairro", km=3.0, preco=10000, taxa=500, cobre=False),  # 10000: a taxa não entra
        # Sem bairro a conferir (`None`): também não entra — somada, daria 11200 e iria para o fim.
        _r("Sem Bairro", km=4.0, preco=10200, taxa=1000, cobre=None),
    ]
    assert _nomes(ordenar_resultados(lista, Ordem.PRECO, com_taxi_dog=True)) == [
        "Incluso",
        "Fora do Bairro",
        "Sem Bairro",
        "Com Taxa",
    ]
    # Controle: sem o filtro, o total é só pet e serviços.
    assert _nomes(ordenar_resultados(lista, Ordem.PRECO)) == ["Com Taxa", "Incluso", "Fora do Bairro", "Sem Bairro"]


def test_ordenar_por_preco_sem_preco_e_bug_barulhento():
    """A view só oferece "Preço" com pet e serviços — chegar aqui sem preço é bug a
    montante, não uma lista em ordem qualquer (§4.23)."""
    with pytest.raises(ValueError, match="preço"):
        ordenar_resultados([_r("Sem Preço", km=1.0)], Ordem.PRECO)


def test_por_nota_10_mais_primeiro_e_o_resto_na_ordem_de_distancia():
    lista = [
        _r("Sem Nota Longe", km=4.0),
        _r("Nota 4,5", km=3.0, nota=("4.5", 12)),
        _r("Van Sem Nota", MOVEL, vaga_em=22),
        _r("Nota 4,9", MOVEL, vaga_em=25, nota=("4.9", 31)),
        _r("Nota 4,7 Poucas", km=2.0, nota=("4.7", 18)),
        _r("Nota 4,7 Muitas", km=5.0, nota=("4.7", 40)),
        _r("Sem Nota Perto", km=0.5),
    ]
    assert _nomes(ordenar_resultados(lista, Ordem.NOTA)) == [
        "Nota 4,9",
        "Nota 4,7 Muitas",
        "Nota 4,7 Poucas",
        "Nota 4,5",
        "Van Sem Nota",
        "Sem Nota Perto",
        "Sem Nota Longe",
    ]


# ─── O dado: `regioes` 0007 ───

CIDADES_DO_PILOTO = ("Santo André", "São Bernardo do Campo", "São Caetano do Sul")

# A caixa de cada cidade no OpenStreetMap (relações 298086, 297968, 298170), arredondada
# para fora. Um ponto fora da própria cidade é latitude e longitude trocadas, ou o bairro
# homônimo de outra cidade.
CAIXA = {
    "Santo André": (-23.816, -23.605, -46.568, -46.278),
    "São Bernardo do Campo": (-23.970, -23.641, -46.653, -46.410),
    "São Caetano do Sul": (-23.651, -23.599, -46.585, -46.544),
}

SEM_CENTROIDE = {
    ("Santo André", "Utinga"),
    ("Santo André", "Vila Elclor"),
    ("Santo André", "Vila Prosperidade"),
    ("São Bernardo do Campo", "Alto Industrial"),
    ("São Bernardo do Campo", "Alvarenga"),
    ("São Bernardo do Campo", "Jardim Farina"),
    ("São Bernardo do Campo", "Jardim Independência"),
    ("São Bernardo do Campo", "Nova Baeta"),
    ("São Bernardo do Campo", "Vila Cristiane"),
    ("São Bernardo do Campo", "Vila das Paineiras"),
    ("São Bernardo do Campo", "Vila Industrial"),
    ("São Bernardo do Campo", "Vila Scopel"),
    ("São Bernardo do Campo", "Vila Suzana"),
    ("São Bernardo do Campo", "Vila Tupi"),
    ("São Bernardo do Campo", "Vila Vianas"),
}


def _bairros_do_piloto():
    return Regiao.objects.filter(tipo=Regiao.Tipo.BAIRRO, pai__nome__in=CIDADES_DO_PILOTO, pai__uf="SP").select_related(
        "pai"
    )


@pytest.mark.django_db
def test_173_bairros_com_centroide_e_os_15_sem_par_nulos():
    bairros = list(_bairros_do_piloto())
    nulos = {(b.pai.nome, b.nome) for b in bairros if b.latitude is None and b.longitude is None}

    assert len(bairros) == 188
    assert nulos == SEM_CENTROIDE
    assert sum(1 for b in bairros if b.latitude is not None and b.longitude is not None) == 173


@pytest.mark.django_db
def test_todo_centroide_cai_dentro_da_propria_cidade():
    fora = []
    for b in _bairros_do_piloto().exclude(latitude=None):
        lat_min, lat_max, lon_min, lon_max = CAIXA[b.pai.nome]
        if not (lat_min <= b.latitude <= lat_max and lon_min <= b.longitude <= lon_max):
            fora.append((b.pai.nome, b.nome, b.latitude, b.longitude))
    assert fora == []


@pytest.mark.django_db
def test_o_par_conferido_tem_ponto_e_o_homonimo_de_outra_cidade_tem_outro():
    """Os pares não exatos da conferência entraram, e o "Centro" de cada cidade tem o
    próprio ponto (o casamento é por cidade, nunca só pelo nome)."""
    osvaldo = _bairros_do_piloto().get(pai__nome="São Caetano do Sul", nome="Osvaldo Cruz")
    centros = {b.pai.nome: (b.latitude, b.longitude) for b in _bairros_do_piloto().filter(nome="Centro")}

    assert (osvaldo.latitude, osvaldo.longitude) == (decimal.Decimal("-23.629222"), decimal.Decimal("-46.566808"))
    assert len(set(centros.values())) == 3


@pytest.mark.django_db
def test_migration_nao_pisa_na_curadoria_na_ida_nem_na_volta():
    vila_bastos = _bairros_do_piloto().get(pai__nome="Santo André", nome="Vila Bastos")
    centro_sa = _bairros_do_piloto().get(pai__nome="Santo André", nome="Centro")
    Regiao.objects.filter(pk=vila_bastos.pk).update(latitude="-23.600000", longitude="-46.500000")  # a curadoria corrigiu

    MIGRATION.apagar_centroides(apps, None)
    vila_bastos.refresh_from_db()
    centro_sa.refresh_from_db()
    assert (vila_bastos.latitude, vila_bastos.longitude) == (decimal.Decimal("-23.6"), decimal.Decimal("-46.5"))
    assert (centro_sa.latitude, centro_sa.longitude) == (None, None)  # controle: o valor da migration sai

    MIGRATION.gravar_centroides(apps, None)
    vila_bastos.refresh_from_db()
    centro_sa.refresh_from_db()
    assert (vila_bastos.latitude, vila_bastos.longitude) == (decimal.Decimal("-23.6"), decimal.Decimal("-46.5"))
    assert centro_sa.latitude == decimal.Decimal("-23.657919")


@pytest.mark.django_db
def test_migration_com_bairro_que_sumiu_falha_barulhenta():
    Regiao.objects.filter(tipo=Regiao.Tipo.BAIRRO, pai__nome="Santo André", nome="Vila Bastos").update(nome="Vila Bastos X")

    with pytest.raises(RuntimeError, match="Vila Bastos"):
        MIGRATION.gravar_centroides(apps, None)
