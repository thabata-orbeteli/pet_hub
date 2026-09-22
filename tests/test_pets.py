import datetime

import pytest
from django.contrib.auth import get_user_model

from contas.models import Membro, PerfilCliente
from fornecedores.models import Empresa, Fornecedor, PoliticaCondicao
from pets.models import CondicaoPet, FaixaPesoPorte, IdadeIdosoPorPorte, Pet, Raca
from pets.services import (
    FaixaPesoPorteNaoEncontrada,
    RegraIdadeIdosoNaoEncontrada,
    criar_pet,
    derivar_porte,
    pet_e_idoso,
    pets_do_cliente,
    recalcular_portes,
)


@pytest.fixture
def raca_labrador(db):
    return Raca.objects.get(nome="Labrador Retriever", especie="CAO")


@pytest.fixture
def raca_srd_cao(db):
    return Raca.objects.get(nome="SRD", especie="CAO")


@pytest.fixture
def cliente(db):
    Usuario = get_user_model()
    user = Usuario.objects.create_user(username="tutor", password="x")
    return PerfilCliente.objects.create(user=user, telefone="11999999999")


# ─── Seeds ───


@pytest.mark.django_db
def test_seed_condicoes_pet():
    slugs = set(CondicaoPet.objects.values_list("slug", flat=True))
    assert slugs == {"AGRESSIVO", "IDOSO", "NECESSIDADES_ESPECIAIS"}


@pytest.mark.django_db
def test_seed_faixa_peso_porte_conta_oito_linhas_vigentes():
    assert FaixaPesoPorte.objects.filter(vigencia_fim__isnull=True).count() == 8


@pytest.mark.django_db
def test_seed_idade_idoso_por_porte_pequeno_e_medio_e_mini_coincidem_em_dez():
    idades = {
        (r.porte): r.idade_anos
        for r in IdadeIdosoPorPorte.objects.filter(especie="CAO", vigencia_fim__isnull=True)
    }
    assert idades["MINI"] == 10
    assert idades["PEQUENO"] == 10
    assert idades["MEDIO"] == 10
    assert idades["GRANDE"] == 8
    assert idades["GIGANTE"] == 7


@pytest.mark.django_db
def test_seed_racas_srd_sem_pelagem_sugerida():
    srd_cao = Raca.objects.get(nome="SRD", especie="CAO")
    srd_gato = Raca.objects.get(nome="SRD", especie="GATO")
    assert srd_cao.pelagem_sugerida is None
    assert srd_gato.pelagem_sugerida is None


@pytest.mark.django_db
def test_seed_racas_total_quarenta_e_duas():
    assert Raca.objects.count() == 42


# ─── derivar_porte — bordas e meio das faixas ───


@pytest.mark.django_db
@pytest.mark.parametrize(
    "peso,porte_esperado",
    [
        ("2.50", "MINI"),
        ("4.99", "MINI"),
        ("5.00", "PEQUENO"),
        ("7.50", "PEQUENO"),
        ("9.99", "PEQUENO"),
        ("10.00", "MEDIO"),
        ("17.50", "MEDIO"),
        ("24.99", "MEDIO"),
        ("25.00", "GRANDE"),
        ("35.00", "GRANDE"),
        ("44.99", "GRANDE"),
        ("45.00", "GIGANTE"),
        ("60.00", "GIGANTE"),
    ],
)
def test_derivar_porte_cao_bordas_e_meio(peso, porte_esperado):
    assert derivar_porte("CAO", peso) == porte_esperado


@pytest.mark.django_db
@pytest.mark.parametrize(
    "peso,porte_esperado",
    [
        ("1.00", "PEQUENO"),
        ("3.99", "PEQUENO"),
        ("4.00", "MEDIO"),
        ("5.50", "MEDIO"),
        ("6.99", "MEDIO"),
        ("7.00", "GRANDE"),
        ("8.00", "GRANDE"),
    ],
)
def test_derivar_porte_gato_bordas_e_meio(peso, porte_esperado):
    assert derivar_porte("GATO", peso) == porte_esperado


@pytest.mark.django_db
def test_derivar_porte_gato_nao_usa_regua_de_cao():
    # 8kg num cão seria GIGANTE-adjacente (na régua de cão cairia em MEDIO);
    # a régua de gato não tem MINI/GIGANTE, e 8kg de gato é GRANDE.
    assert derivar_porte("GATO", "8.00") == "GRANDE"
    assert derivar_porte("CAO", "8.00") == "PEQUENO"


@pytest.mark.django_db
def test_derivar_porte_sem_faixa_vigente_levanta():
    FaixaPesoPorte.objects.filter(especie="CAO").update(vigencia_fim=datetime.date(2026, 9, 12))
    with pytest.raises(FaixaPesoPorteNaoEncontrada):
        derivar_porte("CAO", "10.00")


# ─── pet_e_idoso — deriva na leitura, sem save ───


def _meio_dia_em_sao_paulo(data):
    """O instante UTC do meio-dia local nessa data. Longe da virada, onde a data
    local e a UTC coincidem: estes testes falam de aniversário, não de fuso —
    quem fala de fuso é `test_pet_e_idoso_usa_o_dia_local_e_nao_o_de_utc`."""
    return datetime.datetime.combine(data, datetime.time(15, 0), tzinfo=datetime.UTC)


@pytest.mark.django_db
def test_pet_e_idoso_vira_true_ao_cruzar_aniversario_sem_save(cliente, raca_labrador, monkeypatch):
    # Labrador de 30kg -> GRANDE -> idoso aos 8 anos.
    nascimento = datetime.date(2018, 6, 15)
    pet = criar_pet(
        cliente=cliente,
        nome="Rex",
        especie="CAO",
        raca=raca_labrador,
        peso_kg="30.00",
        data_nascimento=nascimento,
    )
    assert pet.porte == "GRANDE"

    monkeypatch.setattr("nucleo.tempo.timezone.now", lambda: _meio_dia_em_sao_paulo(datetime.date(2026, 6, 14)))
    assert pet_e_idoso(pet) is False

    monkeypatch.setattr("nucleo.tempo.timezone.now", lambda: _meio_dia_em_sao_paulo(datetime.date(2026, 6, 15)))
    assert pet_e_idoso(pet) is True


@pytest.mark.django_db
def test_pet_e_idoso_respeita_o_porte(cliente, raca_labrador, monkeypatch):
    # Mesmo aniversário: um GRANDE (8 anos) já é idoso quando um MEDIO (10) não é.
    nascimento = datetime.date(2018, 1, 1)
    grande = criar_pet(
        cliente=cliente, nome="Grandão", especie="CAO", raca=raca_labrador, peso_kg="30.00", data_nascimento=nascimento
    )
    medio = criar_pet(
        cliente=cliente, nome="Mediano", especie="CAO", raca=raca_labrador, peso_kg="15.00", data_nascimento=nascimento
    )
    assert grande.porte == "GRANDE"
    assert medio.porte == "MEDIO"

    # 8 anos completos
    monkeypatch.setattr("nucleo.tempo.timezone.now", lambda: _meio_dia_em_sao_paulo(datetime.date(2026, 6, 1)))

    assert pet_e_idoso(grande) is True
    assert pet_e_idoso(medio) is False


@pytest.mark.django_db
def test_pet_e_idoso_usa_o_dia_local_e_nao_o_de_utc(cliente, raca_labrador, monkeypatch):
    """§4.3 — às 22h em São Paulo já é o dia seguinte em UTC. A idade se conta no
    dia de PAREDE: o aniversário do pet é amanhã, e amanhã só chega quando chega
    aqui.

    Congela `timezone.now` e não `agora`, de propósito: é o ponto que existe
    igual antes e depois da correção, resolvido a cada chamada. Patchar
    `"pets.services.agora"` prenderia o teste à ligação de import atual.
    """
    # Labrador de 30kg → GRANDE → idoso aos 8 anos. Faz 8 anos em 01/01/2026.
    pet = criar_pet(
        cliente=cliente,
        nome="Rex",
        especie="CAO",
        raca=raca_labrador,
        peso_kg="30.00",
        data_nascimento=datetime.date(2018, 1, 1),
    )
    assert pet.porte == "GRANDE"

    # 01/01/2026 01:00 UTC == 31/12/2025 22:00 em São Paulo.
    vespera_as_22h = datetime.datetime(2026, 1, 1, 1, 0, tzinfo=datetime.UTC)
    monkeypatch.setattr("nucleo.tempo.timezone.now", lambda: vespera_as_22h)

    # Pela data local ainda é 31/12/2025 → 7 anos → não é idoso.
    # Pela data UTC já é 01/01/2026 → 8 anos → seria idoso. É o furo.
    assert pet_e_idoso(pet) is False


@pytest.mark.django_db
def test_pet_e_idoso_sem_regra_vigente_levanta(cliente, raca_labrador):
    pet = criar_pet(
        cliente=cliente,
        nome="Rex",
        especie="CAO",
        raca=raca_labrador,
        peso_kg="30.00",
        data_nascimento=datetime.date(2018, 6, 15),
    )
    IdadeIdosoPorPorte.objects.filter(especie="CAO", porte="GRANDE").update(vigencia_fim=datetime.date(2026, 9, 12))

    with pytest.raises(RegraIdadeIdosoNaoEncontrada):
        pet_e_idoso(pet)


# ─── Mudar o peso recalcula o porte ───


@pytest.mark.django_db
def test_mudar_peso_recalcula_porte(cliente, raca_labrador):
    pet = criar_pet(
        cliente=cliente,
        nome="Rex",
        especie="CAO",
        raca=raca_labrador,
        peso_kg="8.00",
        data_nascimento=datetime.date(2020, 1, 1),
    )
    assert pet.porte == "PEQUENO"

    pet.peso_kg = "30.00"
    pet.save()

    assert pet.porte == "GRANDE"


@pytest.mark.django_db
def test_recalcular_portes_em_lote(cliente, raca_labrador):
    pet = criar_pet(
        cliente=cliente,
        nome="Rex",
        especie="CAO",
        raca=raca_labrador,
        peso_kg="8.00",
        data_nascimento=datetime.date(2020, 1, 1),
    )
    # Simula recalibração: muda a faixa direto no banco, sem passar pelo save() do Pet.
    Pet.objects.filter(pk=pet.pk).update(peso_kg="30.00")

    recalcular_portes()

    pet.refresh_from_db()
    assert pet.porte == "GRANDE"


# ─── criar_pet — pelagem sugerida / obrigatória ───


@pytest.mark.django_db
def test_criar_pet_usa_pelagem_sugerida_da_raca(cliente, raca_labrador):
    pet = criar_pet(
        cliente=cliente,
        nome="Rex",
        especie="CAO",
        raca=raca_labrador,
        peso_kg="30.00",
        data_nascimento=datetime.date(2020, 1, 1),
    )
    assert pet.pelagem == "CURTO"


@pytest.mark.django_db
def test_criar_pet_exige_pelagem_quando_raca_nao_sugere(cliente, raca_srd_cao):
    from pets.services import PelagemObrigatoria

    with pytest.raises(PelagemObrigatoria):
        criar_pet(
            cliente=cliente,
            nome="Bidu",
            especie="CAO",
            raca=raca_srd_cao,
            peso_kg="10.00",
            data_nascimento=datetime.date(2020, 1, 1),
        )


@pytest.mark.django_db
def test_criar_pet_com_pelagem_explicita_para_srd(cliente, raca_srd_cao):
    pet = criar_pet(
        cliente=cliente,
        nome="Bidu",
        especie="CAO",
        raca=raca_srd_cao,
        peso_kg="10.00",
        data_nascimento=datetime.date(2020, 1, 1),
        pelagem="DUPLO",
    )
    assert pet.pelagem == "DUPLO"


# ─── Isolamento ───


@pytest.mark.django_db
def test_pet_isolamento_por_cliente(raca_labrador):
    Usuario = get_user_model()
    cliente_a = PerfilCliente.objects.create(user=Usuario.objects.create_user(username="a", password="x"), telefone="1")
    cliente_b = PerfilCliente.objects.create(user=Usuario.objects.create_user(username="b", password="x"), telefone="2")

    pet_a = criar_pet(
        cliente=cliente_a, nome="A", especie="CAO", raca=raca_labrador, peso_kg="10.00", data_nascimento=datetime.date(2020, 1, 1)
    )
    criar_pet(
        cliente=cliente_b, nome="B", especie="CAO", raca=raca_labrador, peso_kg="10.00", data_nascimento=datetime.date(2020, 1, 1)
    )

    assert set(pets_do_cliente(cliente_a)) == {pet_a}


@pytest.mark.django_db
def test_politica_condicao_isolamento_por_empresa():
    Usuario = get_user_model()
    empresa_a = Empresa.objects.create(razao_social="A", cnpj="11111111000111")
    empresa_b = Empresa.objects.create(razao_social="B", cnpj="22222222000122")
    fornecedor_a = Fornecedor.objects.create(
        empresa=empresa_a, nome="A", tipo=Fornecedor.Tipo.FIXO,
        endereco_cep="09000000", endereco_logradouro="Rua A", endereco_numero="1",
    )
    fornecedor_b = Fornecedor.objects.create(
        empresa=empresa_b, nome="B", tipo=Fornecedor.Tipo.FIXO,
        endereco_cep="09000000", endereco_logradouro="Rua B", endereco_numero="2",
    )
    membro_a = Membro.objects.create(
        user=Usuario.objects.create_user(username="dono_a", password="x"), empresa=empresa_a, papel=Membro.Papel.DONO
    )

    visiveis = set(PoliticaCondicao.objects.para(membro_a))

    assert visiveis == set(fornecedor_a.politicas_condicao.all())
    assert not (visiveis & set(fornecedor_b.politicas_condicao.all()))


# ─── Fornecedor novo nasce com as três PoliticaCondicao ───


@pytest.mark.django_db
def test_fornecedor_novo_nasce_com_tres_politica_condicao_atende_false():
    empresa = Empresa.objects.create(razao_social="Empresa", cnpj="33333333000133")

    fornecedor = Fornecedor.objects.create(
        empresa=empresa, nome="Fornecedor", tipo=Fornecedor.Tipo.FIXO,
        endereco_cep="09000000", endereco_logradouro="Rua C", endereco_numero="3",
    )

    politicas = PoliticaCondicao.objects.filter(fornecedor=fornecedor)
    assert politicas.count() == 3
    assert set(politicas.values_list("condicao__slug", flat=True)) == {
        "AGRESSIVO", "IDOSO", "NECESSIDADES_ESPECIAIS",
    }
    assert all(p.atende is False for p in politicas)


@pytest.mark.django_db
def test_atualizar_fornecedor_nao_duplica_politica_condicao():
    empresa = Empresa.objects.create(razao_social="Empresa", cnpj="44444444000144")
    fornecedor = Fornecedor.objects.create(
        empresa=empresa, nome="Fornecedor", tipo=Fornecedor.Tipo.FIXO,
        endereco_cep="09000000", endereco_logradouro="Rua D", endereco_numero="4",
    )

    fornecedor.nome = "Fornecedor Atualizado"
    fornecedor.save()

    assert PoliticaCondicao.objects.filter(fornecedor=fornecedor).count() == 3
