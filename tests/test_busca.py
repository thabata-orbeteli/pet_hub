"""Busca de fornecedores pela região do cliente — §3.8.3, §3.8.7, §3.5.5.8 (E3.3a).

Cobertura por região (móvel: `AtendimentoRegiao`; fixo: região do endereço),
aptidão pela matriz e pela `PoliticaCondicao` quando há pet (§3.4.7, R3), e
preço pela mesma `compor_atendimento` do checkout quando há pet e serviços
(§4.18).
"""

import datetime
from types import SimpleNamespace

import pytest
from django.contrib.auth import get_user_model

from agendamentos.models import ParadaMovel
from agendamentos.services.busca import ResultadoBusca, buscar_fornecedores
from catalogo.models import ItemCatalogo, PrecoServico, Servico
from catalogo.services import compor_atendimento
from contas.models import PerfilCliente
from fornecedores.models import Fornecedor, PoliticaCondicao
from nucleo.tempo import hoje_parede
from pets.models import Raca
from pets.services import criar_pet
from regioes.models import Regiao
from tests.apoio_agenda import HOJE

COBRADO = PrecoServico.Modo.COBRADO
INCLUSO = PrecoServico.Modo.INCLUSO
NAO_OFERECE = PrecoServico.Modo.NAO_OFERECE


@pytest.fixture
def busca(duas_empresas, relogio):
    """Os dois móveis de `duas_empresas` já cobrem `regiao`; os fixos têm
    `endereco_regiao` nulo e só aparecem quando o teste o preenche. O Thor é
    Labrador de 30 kg (CAO·GRANDE·CURTO), nascido em 2020 — não é IDOSO no
    dia do relógio congelado. Catálogo vazio: cada teste cadastra o que usa."""
    d = duas_empresas
    Usuario = get_user_model()
    cliente = PerfilCliente.objects.create(
        user=Usuario.objects.create_user(username="tutor_busca"), telefone="11977776666"
    )
    pet = criar_pet(
        cliente=cliente,
        nome="Thor",
        especie="CAO",
        raca=Raca.objects.get(nome="Labrador Retriever", especie="CAO"),
        peso_kg="30.00",
        data_nascimento=datetime.date(2020, 1, 1),
    )
    assert (pet.porte, pet.pelagem) == ("GRANDE", "CURTO")

    def cadastrar(fornecedor, servico, preco_centavos=9000, duracao_minutos=60, modo=COBRADO, porte="GRANDE",
                  incluido_em=None):
        item, _ = ItemCatalogo.objects.get_or_create(fornecedor=fornecedor, servico=servico)
        if incluido_em is not None:
            item.incluido_em = incluido_em
            item.save(update_fields=["incluido_em"])
        return PrecoServico.objects.create(
            item_catalogo=item,
            especie="CAO",
            porte=porte,
            pelagem="CURTO",
            modo=modo,
            preco_centavos=preco_centavos,
            duracao_minutos=duracao_minutos,
        )

    def atender(fornecedor, slug, acrescimo_minutos=0):
        PoliticaCondicao.objects.filter(fornecedor=fornecedor, condicao__slug=slug).update(
            atende=True, acrescimo_minutos=acrescimo_minutos
        )

    return SimpleNamespace(
        **vars(d),
        pet=pet,
        banho=Servico.objects.get(slug="banho"),
        corte=Servico.objects.get(slug="corte-unhas"),
        cadastrar=cadastrar,
        atender=atender,
    )


def _nomes(resultados):
    return [resultado.fornecedor.nome for resultado in resultados]


def _situar(fornecedor, regiao):
    fornecedor.endereco_regiao = regiao
    fornecedor.save(update_fields=["endereco_regiao"])


# ─── Cobertura por região ───


@pytest.mark.django_db
def test_movel_que_cobre_a_cidade_aparece_mesmo_sem_parada_aberta(busca):
    """§3.5.5.8 — cobertura (`AtendimentoRegiao`) não é agenda (`ParadaMovel`):
    sumir da lista faria o cliente concluir que ele não atende ali."""
    assert not ParadaMovel.objects.exists()

    resultados = buscar_fornecedores(busca.regiao)

    assert _nomes(resultados) == ["A Móvel", "B Móvel"]
    assert resultados[0] == ResultadoBusca(
        fornecedor=busca.fornecedor_a_movel,
        tipo=Fornecedor.Tipo.MOVEL,
        selo_vai_ate_voce=True,
        preco_centavos=None,
    )


@pytest.mark.django_db
def test_fixo_na_cidade_ou_em_bairro_dela_aparece_sem_selo(busca):
    bairro = Regiao.objects.create(nome="Centro", uf="SP", tipo=Regiao.Tipo.BAIRRO, pai=busca.regiao)
    _situar(busca.fornecedor_a_fixo, busca.regiao)
    _situar(busca.fornecedor_b_fixo, bairro)

    resultados = buscar_fornecedores(busca.regiao)

    fixos = [resultado for resultado in resultados if resultado.tipo == Fornecedor.Tipo.FIXO]
    assert _nomes(fixos) == ["A Fixo", "B Fixo"]
    assert not any(resultado.selo_vai_ate_voce for resultado in fixos)


@pytest.mark.django_db
def test_fixo_em_outra_cidade_nao_aparece(busca):
    outra = Regiao.objects.create(nome="Outra Cidade", uf="SP", tipo=Regiao.Tipo.CIDADE)
    bairro_da_outra = Regiao.objects.create(nome="Centro", uf="SP", tipo=Regiao.Tipo.BAIRRO, pai=outra)
    _situar(busca.fornecedor_a_fixo, outra)
    _situar(busca.fornecedor_b_fixo, bairro_da_outra)

    assert _nomes(buscar_fornecedores(busca.regiao)) == ["A Móvel", "B Móvel"]
    # Controle positivo: na cidade deles, os dois aparecem.
    assert set(_nomes(buscar_fornecedores(outra))) == {"A Fixo", "B Fixo"}


@pytest.mark.django_db
def test_fornecedor_inativo_nao_aparece(busca):
    busca.fornecedor_a_movel.ativo = False
    busca.fornecedor_a_movel.save(update_fields=["ativo"])

    assert _nomes(buscar_fornecedores(busca.regiao)) == ["B Móvel"]


@pytest.mark.django_db
def test_regiao_inativa_devolve_lista_vazia(busca):
    busca.regiao.ativa = False
    busca.regiao.save(update_fields=["ativa"])

    assert buscar_fornecedores(busca.regiao) == []


@pytest.mark.django_db
def test_fixo_em_bairro_inativo_nao_aparece(busca):
    bairro = Regiao.objects.create(nome="Centro", uf="SP", tipo=Regiao.Tipo.BAIRRO, pai=busca.regiao, ativa=False)
    _situar(busca.fornecedor_a_fixo, bairro)

    assert "A Fixo" not in _nomes(buscar_fornecedores(busca.regiao))


@pytest.mark.django_db
def test_regiao_bairro_e_recusada_na_onda_1(busca):
    """§3.5.5.7 — a região do cliente é CIDADE na onda 1. Com BAIRRO a busca
    devolveria vazio em silêncio (o móvel declara cidade), e isso é pior que
    recusar (§4.23)."""
    bairro = Regiao.objects.create(nome="Centro", uf="SP", tipo=Regiao.Tipo.BAIRRO, pai=busca.regiao)

    with pytest.raises(ValueError, match="CIDADE"):
        buscar_fornecedores(bairro)


@pytest.mark.django_db
def test_ordem_e_por_nome_e_depois_por_id(busca):
    """Determinística e simples — ordenação de verdade é onda 2 (§3.8.6)."""
    Fornecedor.objects.filter(pk__in=[busca.fornecedor_a_movel.pk, busca.fornecedor_b_movel.pk]).update(nome="Mesmo")
    busca.fornecedor_a_fixo.nome = "Aaa"
    busca.fornecedor_a_fixo.endereco_regiao = busca.regiao
    busca.fornecedor_a_fixo.save(update_fields=["nome", "endereco_regiao"])

    resultados = buscar_fornecedores(busca.regiao)

    ids_mesmo = sorted([busca.fornecedor_a_movel.pk, busca.fornecedor_b_movel.pk])
    assert [resultado.fornecedor.pk for resultado in resultados] == [busca.fornecedor_a_fixo.pk, *ids_mesmo]


# ─── Aptidão pela matriz — §3.4.7 ───


@pytest.mark.django_db
def test_pet_gigante_some_de_quem_nao_tem_celula_de_gigante(busca):
    busca.pet.peso_kg = "50.00"
    busca.pet.save()
    assert busca.pet.porte == "GIGANTE"
    busca.cadastrar(busca.fornecedor_a_movel, busca.banho, porte="GIGANTE")
    busca.cadastrar(busca.fornecedor_b_movel, busca.banho, porte="GRANDE")
    celula_b = busca.cadastrar(busca.fornecedor_b_movel, busca.corte, porte="GIGANTE", modo=NAO_OFERECE)

    # NAO_OFERECE cadastrado não é aptidão (§3.4.6).
    assert _nomes(buscar_fornecedores(busca.regiao, pet=busca.pet)) == ["A Móvel"]

    # Controle positivo: a mesma célula ligada devolve o B.
    celula_b.modo = COBRADO
    celula_b.save(update_fields=["modo"])
    assert _nomes(buscar_fornecedores(busca.regiao, pet=busca.pet)) == ["A Móvel", "B Móvel"]


@pytest.mark.django_db
def test_celula_de_item_de_catalogo_inativo_nao_conta(busca):
    """Mesma leitura da composição (`_celula_do_servico` exige item ativo)."""
    busca.cadastrar(busca.fornecedor_a_movel, busca.banho)
    busca.cadastrar(busca.fornecedor_b_movel, busca.banho)
    ItemCatalogo.objects.filter(fornecedor=busca.fornecedor_b_movel).update(ativo=False)

    assert _nomes(buscar_fornecedores(busca.regiao, pet=busca.pet)) == ["A Móvel"]


# ─── Aptidão pela política de condição — R3, §4.9 ───


@pytest.mark.django_db
def test_pet_agressivo_some_de_quem_nao_atende_ou_nao_tem_politica(busca):
    busca.pet.agressivo = True
    busca.pet.save()
    for fornecedor in (busca.fornecedor_a_movel, busca.fornecedor_b_movel):
        busca.cadastrar(fornecedor, busca.banho)
    busca.atender(busca.fornecedor_a_movel, "AGRESSIVO")

    # B nasceu com atende=False (§4.9).
    assert _nomes(buscar_fornecedores(busca.regiao, pet=busca.pet)) == ["A Móvel"]

    # Política ausente é tão recusa quanto atende=False — três estados, nunca dois.
    PoliticaCondicao.objects.filter(fornecedor=busca.fornecedor_b_movel, condicao__slug="AGRESSIVO").delete()
    assert _nomes(buscar_fornecedores(busca.regiao, pet=busca.pet)) == ["A Móvel"]


@pytest.mark.django_db
def test_idoso_e_derivado_em_hoje_parede(busca):
    """GRANDE vira IDOSO aos 8 anos. No dia do relógio congelado, quem nasceu
    em HOJE−8 anos já é IDOSO; quem nasceu um dia depois ainda não."""
    for fornecedor in (busca.fornecedor_a_movel, busca.fornecedor_b_movel):
        busca.cadastrar(fornecedor, busca.banho)
    busca.atender(busca.fornecedor_a_movel, "IDOSO")

    busca.pet.data_nascimento = HOJE.replace(year=HOJE.year - 8)
    busca.pet.save()
    assert _nomes(buscar_fornecedores(busca.regiao, pet=busca.pet)) == ["A Móvel"]

    busca.pet.data_nascimento = HOJE.replace(year=HOJE.year - 8) + datetime.timedelta(days=1)
    busca.pet.save()
    assert _nomes(buscar_fornecedores(busca.regiao, pet=busca.pet)) == ["A Móvel", "B Móvel"]


@pytest.mark.django_db
def test_isolamento_celula_e_politica_de_outro_fornecedor_nunca_contam(busca):
    """§16.1 — a célula de gigante é só do A; a política de agressivo, só do B.
    Nenhum dos dois tem as duas coisas, então nenhum aparece. Se o filtro não
    fosse correlacionado por fornecedor, a célula do A e a política do B
    somariam e os dois apareceriam."""
    busca.pet.peso_kg = "50.00"
    busca.pet.agressivo = True
    busca.pet.save()
    busca.cadastrar(busca.fornecedor_a_movel, busca.banho, porte="GIGANTE")
    busca.cadastrar(busca.fornecedor_b_movel, busca.banho, porte="GRANDE")
    busca.atender(busca.fornecedor_b_movel, "AGRESSIVO")

    assert buscar_fornecedores(busca.regiao, pet=busca.pet) == []

    # Controle positivo: o A passa quando ganha a política dele.
    busca.atender(busca.fornecedor_a_movel, "AGRESSIVO")
    assert _nomes(buscar_fornecedores(busca.regiao, pet=busca.pet)) == ["A Móvel"]


# ─── Preço — §3.8.7, §4.18 ───


@pytest.mark.django_db
def test_preco_da_busca_e_o_mesmo_da_composicao(busca):
    """§4.18 — o número da listagem é o do checkout. Carrinho com INCLUSO
    ancorado e condição com minutos: o preço tem que sair de
    `compor_atendimento`, não de uma soma de células."""
    fornecedor = busca.fornecedor_a_movel
    busca.cadastrar(fornecedor, busca.banho, preco_centavos=9000, duracao_minutos=60)
    busca.cadastrar(fornecedor, busca.corte, preco_centavos=2500, duracao_minutos=15, modo=INCLUSO,
                    incluido_em=busca.banho)
    busca.pet.agressivo = True
    busca.pet.save()
    busca.atender(fornecedor, "AGRESSIVO", acrescimo_minutos=20)

    for carrinho, esperado in (([busca.banho, busca.corte], 9000), ([busca.corte], 2500)):
        resultados = buscar_fornecedores(busca.regiao, pet=busca.pet, servicos=carrinho)

        composicao = compor_atendimento(fornecedor, busca.pet, carrinho, hoje_parede())
        assert _nomes(resultados) == ["A Móvel"]
        assert resultados[0].preco_centavos == composicao.preco_centavos == esperado


@pytest.mark.django_db
def test_fornecedor_que_recusa_a_composicao_sai_so_quando_ha_servicos(busca):
    busca.cadastrar(busca.fornecedor_a_movel, busca.banho, preco_centavos=9000)
    busca.cadastrar(busca.fornecedor_a_movel, busca.corte, preco_centavos=2500)
    busca.cadastrar(busca.fornecedor_b_movel, busca.banho, preco_centavos=8000)

    com_carrinho = buscar_fornecedores(busca.regiao, pet=busca.pet, servicos=[busca.banho, busca.corte])
    assert [(r.fornecedor.nome, r.preco_centavos) for r in com_carrinho] == [("A Móvel", 11500)]

    # Sem serviços, o B tem célula para o Thor — passa na aptidão.
    assert _nomes(buscar_fornecedores(busca.regiao, pet=busca.pet)) == ["A Móvel", "B Móvel"]


@pytest.mark.django_db
def test_sem_pet_nao_ha_preco_nem_com_servicos(busca):
    """§3.8.7 — sem pet, sem preço: nada de "a partir de"."""
    busca.cadastrar(busca.fornecedor_a_movel, busca.banho)

    resultados = buscar_fornecedores(busca.regiao, servicos=[busca.banho])

    assert _nomes(resultados) == ["A Móvel", "B Móvel"]
    assert [resultado.preco_centavos for resultado in resultados] == [None, None]


@pytest.mark.django_db
@pytest.mark.parametrize("servicos", [None, []])
def test_pet_sem_servicos_filtra_aptidao_sem_preco(busca, servicos):
    busca.cadastrar(busca.fornecedor_a_movel, busca.banho)

    resultados = buscar_fornecedores(busca.regiao, pet=busca.pet, servicos=servicos)

    assert _nomes(resultados) == ["A Móvel"]
    assert resultados[0].preco_centavos is None
