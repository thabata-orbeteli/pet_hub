"""Busca de fornecedores pela região do cliente — §3.8.3, §3.8.7, §3.5.5.8 (E3.3a).

Cobertura por região (móvel: `AtendimentoRegiao`; fixo: região do endereço),
aptidão pela matriz e pela `PoliticaCondicao` quando há pet (§3.4.7, R3), e
preço pela mesma `compor_atendimento` do checkout quando há pet e serviços
(§4.18).
"""

import dataclasses
import datetime
import logging
from types import SimpleNamespace

import pytest
from django.contrib.admin.sites import site
from django.contrib.auth import get_user_model
from django.db import IntegrityError

from agendamentos.models import BuscaSemResultado, ParadaMovel, Reserva, StatusAgendamento
from agendamentos.services.busca import ResultadoBusca, buscar_fornecedores
from agendamentos.services.parada_movel import DuracaoDaVagaAusente
from agendamentos.services.reserva import ItemMovel, criar_reserva
from catalogo.models import ItemCatalogo, PrecoServico, Servico
from catalogo.services import compor_atendimento, servicos_oferecidos
from contas.models import PerfilCliente
from fornecedores.models import AtendimentoRegiao, Fornecedor, PoliticaCondicao
from fornecedores.services import criar_van
from nucleo.parametros import parametro
from nucleo.tempo import fuso_parede, hoje_parede, instante_local
from pets.models import Raca
from pets.services import criar_pet
from regioes.models import Regiao
from tests.apoio_agenda import AGORA, HOJE, criar_agendamento, endereco_em
from tests.apoio_catalogo import catalogo_minimo

COBRADO = PrecoServico.Modo.COBRADO
INCLUSO = PrecoServico.Modo.INCLUSO
NAO_OFERECE = PrecoServico.Modo.NAO_OFERECE

@pytest.fixture(autouse=True)
def _fornecedores_com_catalogo(duas_empresas):
    """T-069: a busca só mostra quem tem catálogo — ver `tests/apoio_catalogo.py`."""
    d = duas_empresas
    catalogo_minimo(d.fornecedor_a_fixo, d.fornecedor_a_movel, d.fornecedor_b_fixo, d.fornecedor_b_movel)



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
        # `criar_agendamento` (apoio_agenda) preenche o snapshot a partir de `.pet`.
        reserva_a_movel=Reserva.objects.create(fornecedor=d.fornecedor_a_movel, cliente=cliente),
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
        proxima_vaga=None,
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
@pytest.mark.parametrize("status", ["RASCUNHO", "EM_ANALISE", "RECUSADO", "PAUSADO"])
def test_fornecedor_que_nao_esta_aprovado_nao_aparece(busca, status):
    """§17.11.19 A6 (T-069) — só `APROVADO` aparece; `B Móvel` é o controle."""
    busca.fornecedor_a_movel.status = status
    busca.fornecedor_a_movel.save(update_fields=["status"])

    assert _nomes(buscar_fornecedores(busca.regiao)) == ["B Móvel"]


@pytest.mark.django_db
def test_aprovado_sem_catalogo_nao_aparece_nem_sem_pet(busca):
    """§17.11.19 A6 (T-069, 09/12/2026): sem nenhuma célula vendável o fornecedor
    não tem o que vender. Célula `NAO_OFERECE` e item desativado não contam;
    `B Móvel` é o controle."""
    PrecoServico.objects.filter(item_catalogo__fornecedor=busca.fornecedor_a_movel).update(
        modo=PrecoServico.Modo.NAO_OFERECE
    )
    assert _nomes(buscar_fornecedores(busca.regiao)) == ["B Móvel"]

    PrecoServico.objects.filter(item_catalogo__fornecedor=busca.fornecedor_a_movel).delete()
    busca.cadastrar(busca.fornecedor_a_movel, busca.banho, porte="MINI")
    busca.fornecedor_a_movel.itens_catalogo.update(ativo=False)
    assert _nomes(buscar_fornecedores(busca.regiao)) == ["B Móvel"]


@pytest.mark.django_db
def test_aprovado_com_catalogo_e_sem_vaga_aberta_aparece(busca):
    """O tutor abre a agenda e escolhe (09/12/2026): vaga aberta não é condição
    para aparecer — o móvel sem parada fica na lista, sem `proxima_vaga`
    (§3.5.5.8)."""
    ParadaMovel.objects.filter(fornecedor=busca.fornecedor_a_movel).delete()

    resultados = buscar_fornecedores(busca.regiao)

    assert _nomes(resultados) == ["A Móvel", "B Móvel"]
    assert _resultado(resultados, busca.fornecedor_a_movel).proxima_vaga is None


@pytest.mark.django_db
def test_fornecedor_nao_aprovado_some_tambem_da_busca_com_pet(busca):
    """O corte do status vale antes do filtro do pet: com célula para o Thor,
    o pausado continua fora."""
    for fornecedor in (busca.fornecedor_a_movel, busca.fornecedor_b_movel):
        busca.cadastrar(fornecedor, busca.banho)
    assert _nomes(buscar_fornecedores(busca.regiao, busca.pet, [busca.banho])) == ["A Móvel", "B Móvel"]

    Fornecedor.objects.filter(pk=busca.fornecedor_a_movel.pk).update(status=Fornecedor.Status.PAUSADO)

    assert _nomes(buscar_fornecedores(busca.regiao, busca.pet, [busca.banho])) == ["B Móvel"]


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


# ─── A mesma regra do carrinho — E3.x4 ───
#
# `servicos_oferecidos` (o que o carrinho lista) e a aptidão da busca leem a
# MESMA regra: busca que mostra o pet shop e carrinho que não tem o que vender
# é a discordância que este bloco impede.


def _slugs(servicos):
    return [servico.slug for servico in servicos]


@pytest.mark.django_db
def test_servicos_oferecidos_lista_so_o_que_o_pet_pode_comprar_na_ordem_do_catalogo(busca):
    movel = busca.fornecedor_a_movel
    # Cadastrado fora de ordem de propósito: quem ordena é o catálogo, não o cadastro.
    busca.cadastrar(movel, busca.corte, modo=INCLUSO)
    busca.cadastrar(movel, Servico.objects.get(slug="hidratacao"))
    busca.cadastrar(movel, busca.banho)
    busca.cadastrar(movel, Servico.objects.get(slug="limpeza-ouvido"), modo=NAO_OFERECE)
    busca.cadastrar(movel, Servico.objects.get(slug="escovacao-dentes"), porte="PEQUENO")  # célula de outro porte

    assert _slugs(servicos_oferecidos(movel, busca.pet)) == ["banho", "hidratacao", "corte-unhas"]


@pytest.mark.django_db
def test_servicos_oferecidos_nunca_traz_a_celula_de_outro_fornecedor(busca):
    busca.cadastrar(busca.fornecedor_a_movel, busca.banho)
    busca.cadastrar(busca.fornecedor_b_movel, busca.banho)
    busca.cadastrar(busca.fornecedor_b_movel, busca.corte)

    assert _slugs(servicos_oferecidos(busca.fornecedor_a_movel, busca.pet)) == ["banho"]
    assert _slugs(servicos_oferecidos(busca.fornecedor_b_movel, busca.pet)) == ["banho", "corte-unhas"]


@pytest.mark.django_db
def test_servicos_oferecidos_exclui_item_inativo_servico_inativo_e_servico_bloqueado(busca):
    movel = busca.fornecedor_a_movel
    busca.cadastrar(movel, busca.banho)  # o controle: continua na lista
    busca.cadastrar(movel, busca.corte)
    ItemCatalogo.objects.filter(fornecedor=movel, servico=busca.corte).update(ativo=False)
    busca.cadastrar(movel, Servico.objects.get(slug="hidratacao"))
    Servico.objects.filter(slug="hidratacao").update(ativo=False)
    # §5.7 — tosa na máquina é bloqueada em cão de pelo curto: a célula existe (criada à mão), o serviço não se vende.
    busca.cadastrar(movel, Servico.objects.get(slug="tosa-maquina"))

    assert _slugs(servicos_oferecidos(movel, busca.pet)) == ["banho"]


@pytest.mark.django_db
def test_busca_com_pet_tira_quem_so_tem_celula_de_servico_bloqueado(busca):
    busca.cadastrar(busca.fornecedor_a_movel, busca.banho)
    busca.cadastrar(busca.fornecedor_b_movel, Servico.objects.get(slug="tosa-maquina"))

    assert _nomes(buscar_fornecedores(busca.regiao, pet=busca.pet)) == ["A Móvel"]

    # Controle: com o banho, o B volta.
    busca.cadastrar(busca.fornecedor_b_movel, busca.banho)
    assert _nomes(buscar_fornecedores(busca.regiao, pet=busca.pet)) == ["A Móvel", "B Móvel"]


@pytest.mark.django_db
def test_busca_com_pet_tira_quem_so_tem_celula_de_servico_inativo(busca):
    busca.cadastrar(busca.fornecedor_a_movel, busca.banho)
    busca.cadastrar(busca.fornecedor_b_movel, busca.corte)
    Servico.objects.filter(slug="corte-unhas").update(ativo=False)

    assert _nomes(buscar_fornecedores(busca.regiao, pet=busca.pet)) == ["A Móvel"]

    # Controle: o serviço reativado devolve o B.
    Servico.objects.filter(slug="corte-unhas").update(ativo=True)
    assert _nomes(buscar_fornecedores(busca.regiao, pet=busca.pet)) == ["A Móvel", "B Móvel"]


@pytest.mark.django_db
def test_todo_fornecedor_da_busca_com_pet_tem_o_que_oferecer_no_carrinho(busca):
    """A paridade em si: quem a busca mostra para o pet tem o que vender a ele."""
    busca.cadastrar(busca.fornecedor_a_movel, busca.banho)
    busca.cadastrar(busca.fornecedor_b_movel, busca.corte, modo=INCLUSO)

    resultados = buscar_fornecedores(busca.regiao, pet=busca.pet)

    assert _nomes(resultados) == ["A Móvel", "B Móvel"]
    for resultado in resultados:
        assert servicos_oferecidos(resultado.fornecedor, busca.pet).exists()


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
    # 30 + 10 + 20 (agressivo) = 60: cabe na vaga de 60 do móvel (regra B).
    busca.cadastrar(fornecedor, busca.banho, preco_centavos=9000, duracao_minutos=30)
    busca.cadastrar(fornecedor, busca.corte, preco_centavos=2500, duracao_minutos=10, modo=INCLUSO,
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
    # 30 + 30 = 60: o carrinho do A cabe na vaga de 60 (regra B).
    busca.cadastrar(busca.fornecedor_a_movel, busca.banho, preco_centavos=9000, duracao_minutos=30)
    busca.cadastrar(busca.fornecedor_a_movel, busca.corte, preco_centavos=2500, duracao_minutos=30)
    busca.cadastrar(busca.fornecedor_b_movel, busca.banho, preco_centavos=8000, duracao_minutos=30)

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


# ─── Busca sem resultado — §4.13, §8.20 (E3.3b) ───


def _cidade_vazia():
    return Regiao.objects.create(nome="Cidade Vazia", uf="SP", tipo=Regiao.Tipo.CIDADE)


@pytest.mark.django_db
def test_lista_vazia_grava_uma_linha_sem_nada_de_quem_buscou(busca):
    """§16 — minimização: conta buscas, não pessoas. O conjunto de campos é
    fechado: um campo de cliente, pet ou endereço entrando aqui quebra o teste."""
    vazia = _cidade_vazia()

    assert buscar_fornecedores(vazia, pet=busca.pet, servicos=[busca.corte, busca.banho]) == []

    linha = BuscaSemResultado.objects.get()
    assert (linha.regiao, linha.especie, linha.porte, linha.pelagem) == (vazia, "CAO", "GRANDE", "CURTO")
    assert linha.servicos == sorted([busca.banho.pk, busca.corte.pk])
    campos = {campo.name for campo in BuscaSemResultado._meta.get_fields()}
    assert campos == {"id", "uuid", "criado_em", "regiao", "especie", "porte", "pelagem", "servicos"}


@pytest.mark.django_db
def test_lista_nao_vazia_nao_grava(busca):
    assert buscar_fornecedores(busca.regiao) != []

    assert not BuscaSemResultado.objects.exists()


@pytest.mark.django_db
def test_busca_sem_pet_grava_o_pet_nulo_e_servicos_vazio(busca):
    buscar_fornecedores(_cidade_vazia())

    linha = BuscaSemResultado.objects.get()
    assert (linha.especie, linha.porte, linha.pelagem) == (None, None, None)
    assert linha.servicos == []


@pytest.mark.django_db
def test_pet_pela_metade_falha_no_banco(busca):
    """§4.19 — espécie, porte e pelagem são o pet inteiro ou nenhum."""
    BuscaSemResultado.objects.create(regiao=busca.regiao)
    BuscaSemResultado.objects.create(regiao=busca.regiao, especie="CAO", porte="GRANDE", pelagem="CURTO")

    with pytest.raises(IntegrityError, match="busca_sem_resultado_pet_inteiro_ou_nenhum"):
        BuscaSemResultado.objects.create(regiao=busca.regiao, especie="CAO")


@pytest.mark.django_db
def test_admin_da_busca_sem_resultado_e_so_leitura(busca):
    admin_da_busca = site._registry[BuscaSemResultado]

    assert admin_da_busca.has_add_permission(None) is False
    assert admin_da_busca.has_change_permission(None) is False
    assert admin_da_busca.has_delete_permission(None) is False


# ─── Próxima vaga do móvel — §3.5.5.8, §4.18 (E3.3b) ───


def _parada(fornecedor, regiao, dia, hora, minuto=0, vagas=1):
    """Direto no ORM: o teto e o `clean()` da declaração são da E2.3 e já têm
    teste; aqui o cenário respeita o teto (1 van, nenhum instante com 2 vagas)."""
    return ParadaMovel.objects.create(
        fornecedor=fornecedor, regiao=regiao, data=dia, horario_inicio=datetime.time(hora, minuto), vagas=vagas
    )


def _agendar(busca, parada, inicio, fim):
    return criar_agendamento(
        busca,
        inicio,
        fim,
        van=busca.van_a,
        parada_movel=parada,
        reserva=busca.reserva_a_movel,
        status=StatusAgendamento.AGENDADO,
    )


def _resultado(resultados, fornecedor):
    return next(resultado for resultado in resultados if resultado.fornecedor == fornecedor)


@pytest.mark.django_db
def test_proxima_vaga_pula_o_que_nao_da_para_reservar(busca):
    """Móvel A: uma van (`van_a`), vaga de 60 min, relógio em 16/09 9h. A
    primeira parada que dá para reservar é a de amanhã às 15h."""
    f = busca.fornecedor_a_movel
    outra = Regiao.objects.create(nome="Outra Cidade", uf="SP", tipo=Regiao.Tipo.CIDADE)
    AtendimentoRegiao.objects.create(fornecedor=f, regiao=outra, tipo=AtendimentoRegiao.Tipo.ATENDIMENTO_MOVEL)
    amanha = HOJE + datetime.timedelta(days=1)

    _parada(f, busca.regiao, HOJE, 9)  # dentro da antecedência mínima
    _parada(f, outra, amanha, 10)  # outra região
    cheia = _parada(f, busca.regiao, amanha, 11)  # 1 vaga, 1 agendamento
    _agendar(busca, cheia, *cheia.intervalo(60))
    # A van fica presa das 12h às 13h30 num atendimento de outra parada, mais
    # longo que a vaga — o caso de `VagaLivre.disponiveis`.
    presa = _parada(f, outra, amanha, 12)
    _agendar(busca, presa, instante_local(amanha, datetime.time(12)), instante_local(amanha, datetime.time(13, 30)))
    _parada(f, busca.regiao, amanha, 13)  # sobra vaga, mas não van
    quinze = _parada(f, busca.regiao, amanha, 15)  # a primeira reservável

    resultado = _resultado(buscar_fornecedores(busca.regiao), f)

    assert resultado.proxima_vaga.parada == quinze
    assert resultado.proxima_vaga.inicio == instante_local(amanha, datetime.time(15))
    assert resultado.proxima_vaga.disponiveis == 1


@pytest.mark.django_db
def test_proxima_vaga_respeita_a_antecedencia_maxima(busca):
    """§3.5.7 — o último início reservável é `agora + ANTECEDENCIA_MAXIMA_DIAS`,
    inclusive, a mesma borda de `criar_reserva`."""
    f = busca.fornecedor_a_movel
    limite = AGORA + datetime.timedelta(days=parametro("ANTECEDENCIA_MAXIMA_DIAS"))
    dia_limite = limite.astimezone(fuso_parede()).date()

    _parada(f, busca.regiao, dia_limite, 9, minuto=30)  # meia hora além do limite
    assert _resultado(buscar_fornecedores(busca.regiao), f).proxima_vaga is None

    _parada(f, busca.regiao, dia_limite, 9)  # exatamente no limite
    assert _resultado(buscar_fornecedores(busca.regiao), f).proxima_vaga.inicio == limite


@pytest.mark.django_db
def test_proxima_vaga_disponiveis_desconta_o_que_ja_foi_reservado(busca):
    """E3.x1 — "cabem os dois?" sai da própria `proxima_vaga`. Duas vans e
    duas vagas às 15h: cabem dois; um agendamento depois, a mesma parada
    continua sendo a próxima, com lugar para um."""
    f = busca.fornecedor_a_movel
    criar_van(f, "Van A2", "AAA0A01")
    quinze = _parada(f, busca.regiao, HOJE + datetime.timedelta(days=1), 15, vagas=2)

    # O controle: sem nada reservado, os dois lugares aparecem.
    assert _resultado(buscar_fornecedores(busca.regiao), f).proxima_vaga.disponiveis == 2

    _agendar(busca, quinze, *quinze.intervalo(60))

    depois = _resultado(buscar_fornecedores(busca.regiao), f).proxima_vaga
    assert depois.parada == quinze
    assert depois.disponiveis == 1


@pytest.mark.django_db
def test_proxima_vaga_disponiveis_e_o_menor_entre_vagas_e_vans(busca):
    """Duas vagas às 15h e duas vans, mas a `van_a` está presa até 15h30 num
    atendimento mais longo que a vaga, de outra parada: cabe UM pet, não
    dois. É o `VagaLivre.disponiveis` — a busca não pode trocar pelo
    `vagas_restantes`."""
    f = busca.fornecedor_a_movel
    criar_van(f, "Van A2", "AAA0A01")
    amanha = HOJE + datetime.timedelta(days=1)
    presa = _parada(f, busca.regiao, amanha, 14)  # 1 vaga, ocupada: não é candidata
    _agendar(busca, presa, instante_local(amanha, datetime.time(14)), instante_local(amanha, datetime.time(15, 30)))
    quinze = _parada(f, busca.regiao, amanha, 15, vagas=2)

    proxima = _resultado(buscar_fornecedores(busca.regiao), f).proxima_vaga

    assert proxima.parada == quinze
    assert proxima.disponiveis == 1


@pytest.mark.django_db
def test_proxima_vaga_nao_expoe_a_van(busca):
    """§3.5.5.4 — o cliente nunca vê a van. A busca devolve só o que a
    listagem e o checkout usam; quem precisa das vans lê a `VagaLivre`."""
    f = busca.fornecedor_a_movel
    _parada(f, busca.regiao, HOJE + datetime.timedelta(days=1), 15)

    proxima = _resultado(buscar_fornecedores(busca.regiao), f).proxima_vaga

    assert [campo.name for campo in dataclasses.fields(proxima)] == ["parada", "inicio", "disponiveis"]


@pytest.mark.django_db
def test_movel_sem_vaga_no_horizonte_continua_na_lista(busca):
    """§3.5.5.8 — sumir faria o cliente concluir que ele não atende ali."""
    f = busca.fornecedor_a_movel
    cheia = _parada(f, busca.regiao, HOJE + datetime.timedelta(days=1), 11)
    _agendar(busca, cheia, *cheia.intervalo(60))

    resultados = buscar_fornecedores(busca.regiao)

    assert _nomes(resultados) == ["A Móvel", "B Móvel"]
    assert [resultado.proxima_vaga for resultado in resultados] == [None, None]


@pytest.mark.django_db
def test_fixo_nunca_tem_proxima_vaga(busca):
    _situar(busca.fornecedor_a_fixo, busca.regiao)
    _parada(busca.fornecedor_a_movel, busca.regiao, HOJE + datetime.timedelta(days=1), 15)

    resultados = buscar_fornecedores(busca.regiao)

    assert _resultado(resultados, busca.fornecedor_a_fixo).proxima_vaga is None
    # Controle: o móvel da mesma busca tem.
    assert _resultado(resultados, busca.fornecedor_a_movel).proxima_vaga is not None


@pytest.mark.django_db
@pytest.mark.parametrize("com_carrinho", [False, True], ids=["so-proxima-vaga", "regra-b-primeiro"])
def test_movel_sem_duracao_da_vaga_sai_da_busca_com_erro_no_log(busca, caplog, com_carrinho):
    """Erro de cadastro de UM móvel (o `clean()` já impede) não derruba a
    lista da cidade inteira: ele sai, e o `logger.error` vira evento no Sentry
    — barulhento para quem conserta, não para o cliente (§4.23). Com carrinho,
    o primeiro ponto que lê a duração é a regra B, não a próxima vaga."""
    sem_duracao = busca.fornecedor_a_movel
    Fornecedor.objects.filter(pk=sem_duracao.pk).update(duracao_vaga_minutos=None)
    pet, servicos = None, None
    if com_carrinho:
        for fornecedor in (busca.fornecedor_a_movel, busca.fornecedor_b_movel):
            busca.cadastrar(fornecedor, busca.banho)
        pet, servicos = busca.pet, [busca.banho]

    with caplog.at_level(logging.ERROR, logger="agendamentos.services.busca"):
        resultados = buscar_fornecedores(busca.regiao, pet=pet, servicos=servicos)

    assert _nomes(resultados) == ["B Móvel"]
    [erro] = [registro for registro in caplog.records if registro.levelno == logging.ERROR]
    assert f"id={sem_duracao.pk}" in erro.getMessage()


@pytest.mark.django_db
def test_criar_reserva_continua_levantando_para_movel_sem_duracao_da_vaga(busca):
    """O outro lado do teste acima: a busca tolera, o checkout não."""
    fornecedor = busca.fornecedor_a_movel
    parada = _parada(fornecedor, busca.regiao, HOJE + datetime.timedelta(days=1), 15)
    busca.cadastrar(fornecedor, busca.banho)
    Fornecedor.objects.filter(pk=fornecedor.pk).update(duracao_vaga_minutos=None)
    fornecedor.refresh_from_db()

    with pytest.raises(DuracaoDaVagaAusente):
        criar_reserva(
            busca.pet.cliente,
            fornecedor,
            [ItemMovel(pet=busca.pet, parada=parada, servicos=[busca.banho])],
            # Um endereço válido: a duração da vaga é a ÚNICA coisa errada aqui.
            endereco=endereco_em(busca.pet.cliente, busca.regiao),
        )


# ─── Regra B antecipada — §10.9 (E3.3b) ───


@pytest.mark.django_db
def test_movel_cujo_carrinho_nao_cabe_na_vaga_sai_da_lista(busca):
    """Vaga de 60 min: o banho de 90 do A não cabe; o de 60 do B cabe. O fixo
    não tem vaga — o mesmo banho de 90 continua valendo lá."""
    _situar(busca.fornecedor_a_fixo, busca.regiao)
    busca.cadastrar(busca.fornecedor_a_movel, busca.banho, duracao_minutos=90)
    busca.cadastrar(busca.fornecedor_b_movel, busca.banho, duracao_minutos=60)
    busca.cadastrar(busca.fornecedor_a_fixo, busca.banho, duracao_minutos=90)

    resultados = buscar_fornecedores(busca.regiao, pet=busca.pet, servicos=[busca.banho])

    assert _nomes(resultados) == ["A Fixo", "B Móvel"]


# ─── Pet Móvel por bairro — §3.8.3 (T-082) ───


@pytest.fixture
def por_bairro(busca):
    """O A Móvel passa a atender, na cidade da busca, só alguns bairros: o Centro
    (ativo) e o Antigo (INATIVO). A Vila é da mesma cidade e fica fora da área. O
    B Móvel continua com a cidade inteira — o controle."""
    regiao = busca.regiao

    def bairro(nome, ativa=True):
        return Regiao.objects.create(nome=nome, uf="SP", tipo=Regiao.Tipo.BAIRRO, pai=regiao, ativa=ativa)

    centro, vila, antigo = bairro("Centro"), bairro("Vila"), bairro("Antigo", ativa=False)
    busca.atendimento_a.delete()
    for area in (centro, antigo):
        AtendimentoRegiao.objects.create(
            fornecedor=busca.fornecedor_a_movel, regiao=area, tipo=AtendimentoRegiao.Tipo.ATENDIMENTO_MOVEL
        )
    return SimpleNamespace(**vars(busca), centro=centro, vila=vila, antigo=antigo)


@pytest.mark.django_db
def test_endereco_em_bairro_declarado_aparece_e_em_outro_bairro_da_cidade_nao(por_bairro):
    """Busca com endereço: cobre e aparece, ou não aparece — sem a linha. O B, que
    declarou a cidade inteira, aparece nos dois (controle)."""
    no_centro = buscar_fornecedores(por_bairro.regiao, regiao_do_endereco=por_bairro.centro)
    na_vila = buscar_fornecedores(por_bairro.regiao, regiao_do_endereco=por_bairro.vila)

    assert _nomes(no_centro) == ["A Móvel", "B Móvel"]
    assert not any(resultado.atende_alguns_bairros for resultado in no_centro)
    assert _nomes(na_vila) == ["B Móvel"]


@pytest.mark.django_db
def test_endereco_so_com_a_cidade_so_e_atendido_por_quem_declarou_a_cidade_inteira(por_bairro):
    """*"Meu bairro não está na lista"* — a região do endereço é a própria cidade
    (§3.8.1): o bairro declarado não a cobre."""
    resultados = buscar_fornecedores(por_bairro.regiao, regiao_do_endereco=por_bairro.regiao)

    assert _nomes(resultados) == ["B Móvel"]


@pytest.mark.django_db
def test_bairro_inativo_na_area_nao_conta(por_bairro):
    """Só bairro ativo conta: o endereço no Antigo, declarado mas inativo, fica
    fora; e quem só tem bairro inativo na cidade nem passa no corte por cidade."""
    assert _nomes(buscar_fornecedores(por_bairro.regiao, regiao_do_endereco=por_bairro.antigo)) == ["B Móvel"]

    AtendimentoRegiao.objects.filter(fornecedor=por_bairro.fornecedor_a_movel, regiao=por_bairro.centro).delete()

    assert _nomes(buscar_fornecedores(por_bairro.regiao)) == ["B Móvel"]


@pytest.mark.django_db
def test_visitante_so_com_a_cidade_ve_a_linha_so_de_quem_atende_alguns_bairros(por_bairro):
    """Sem endereço não há bairro a conferir: o A aparece, marcado; o B, que
    declarou a cidade inteira, sem a marca."""
    resultados = buscar_fornecedores(por_bairro.regiao)

    assert _nomes(resultados) == ["A Móvel", "B Móvel"]
    assert _resultado(resultados, por_bairro.fornecedor_a_movel).atende_alguns_bairros is True
    assert _resultado(resultados, por_bairro.fornecedor_b_movel).atende_alguns_bairros is False


@pytest.mark.django_db
def test_o_mesmo_movel_mistura_cidade_inteira_e_alguns_bairros(por_bairro):
    """A declaração é por cidade: na Outra Cidade o A atende inteira — sem a
    linha, e qualquer bairro dela é coberto; na cidade da busca, só alguns."""
    outra = Regiao.objects.create(nome="Outra Cidade", uf="SP", tipo=Regiao.Tipo.CIDADE)
    bairro_da_outra = Regiao.objects.create(nome="Jardim", uf="SP", tipo=Regiao.Tipo.BAIRRO, pai=outra)
    AtendimentoRegiao.objects.create(
        fornecedor=por_bairro.fornecedor_a_movel, regiao=outra, tipo=AtendimentoRegiao.Tipo.ATENDIMENTO_MOVEL
    )

    na_outra = buscar_fornecedores(outra)

    assert _nomes(na_outra) == ["A Móvel"]
    assert na_outra[0].atende_alguns_bairros is False
    assert _nomes(buscar_fornecedores(outra, regiao_do_endereco=bairro_da_outra)) == ["A Móvel"]
    assert _resultado(buscar_fornecedores(por_bairro.regiao), por_bairro.fornecedor_a_movel).atende_alguns_bairros


@pytest.mark.django_db
def test_cidade_inteira_mais_um_bairro_dela_e_cidade_inteira(por_bairro):
    """Com a linha na cidade, o bairro a mais não tira nada: sem a marca para o
    visitante, e a Vila (fora dos bairros) continua coberta."""
    AtendimentoRegiao.objects.create(
        fornecedor=por_bairro.fornecedor_a_movel,
        regiao=por_bairro.regiao,
        tipo=AtendimentoRegiao.Tipo.ATENDIMENTO_MOVEL,
    )

    assert _resultado(buscar_fornecedores(por_bairro.regiao), por_bairro.fornecedor_a_movel).atende_alguns_bairros is False
    assert "A Móvel" in _nomes(buscar_fornecedores(por_bairro.regiao, regiao_do_endereco=por_bairro.vila))


@pytest.mark.django_db
def test_busca_vazia_por_bairro_fora_da_area_conta_a_demanda(por_bairro):
    """Ninguém cobre a Vila (o B sai da cidade): a busca com endereço fica vazia e
    vira uma `BuscaSemResultado` da cidade — o bairro não entra na linha (§8.20)."""
    por_bairro.atendimento_b.delete()

    assert buscar_fornecedores(por_bairro.regiao, regiao_do_endereco=por_bairro.vila) == []
    assert BuscaSemResultado.objects.get().regiao == por_bairro.regiao
