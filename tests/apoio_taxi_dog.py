"""O cenário do taxi dog (T-011), compartilhado pelos testes do domínio
(`test_taxi_dog.py`) e da tela (`test_tela_taxi_dog.py`)."""

import datetime
from types import SimpleNamespace

import pytest

from agendamentos.carrinho import MENSAGEM_TAXI_DOG_NAO_OFERECE, MENSAGEM_TAXI_DOG_SEM_ENDERECO_NA_AREA
from agendamentos.models import DiaSemana
from agendamentos.services.disponibilidade import criar_regra_disponibilidade
from catalogo.models import ItemCatalogo, PrecoServico, Servico
from contas.models import Endereco
from fornecedores.models import AtendimentoRegiao, Fornecedor
from pets.models import Raca
from pets.services import criar_pet
from regioes.models import Regiao
from tests.apoio_agenda import endereco_em

PRECO_DO_TAXI_DOG = 4000
DESLOCAMENTO = 20


def bairro(cidade, nome):
    return Regiao.objects.create(nome=nome, uf="SP", tipo=Regiao.Tipo.BAIRRO, pai=cidade)


def declarar(fornecedor, modo, preco=None, deslocamento=DESLOCAMENTO):
    """A declaração pelo ORM, numa instrução só — os CHECKs valem no fim dela."""
    Fornecedor.objects.filter(pk=fornecedor.pk).update(
        taxi_dog_modo=modo, taxi_dog_preco_centavos=preco, deslocamento_medio_minutos=deslocamento
    )
    fornecedor.refresh_from_db()


# T-087 (G103 (c)) — cada jeito de o taxi dog pedido deixar de valer, com o aviso dele
# (para `parametrize("caso, aviso", ...)`; o id do teste é o caso).
CASOS_QUE_DEIXAM_DE_VALER = [
    pytest.param(caso, aviso, id=caso)
    for caso, aviso in (
        ("deixou_de_oferecer", MENSAGEM_TAXI_DOG_NAO_OFERECE),
        ("bairros_inativos", MENSAGEM_TAXI_DOG_NAO_OFERECE),
        ("endereco_da_area_apagado", MENSAGEM_TAXI_DOG_SEM_ENDERECO_NA_AREA),
    )
]


def deixar_de_valer(loja, caso):
    """O taxi dog pedido na loja de `montar_loja` deixa de valer: o pet shop deixa de
    oferecer; os bairros da área ficam inativos (área vazia é não oferecer); ou a Casa, o
    único endereço do tutor na área, é apagada (sobram os de fora)."""
    if caso == "deixou_de_oferecer":
        declarar(loja.fornecedor, Fornecedor.TaxiDogModo.NAO_OFERECE)
    elif caso == "bairros_inativos":
        Regiao.objects.filter(pk__in=[loja.centro.pk, loja.jardim.pk]).update(ativa=False)
    elif caso == "endereco_da_area_apagado":
        Endereco.objects.filter(pk=loja.casa.pk).delete()
    else:
        raise ValueError(caso)


def montar_loja(agenda):
    """O A Fixo da `agenda` com taxi dog a R$ 40,00 no Centro e no Jardim da cidade,
    deslocamento de 20 min, aberto 9h–18h na segunda e na quarta (o dia do relógio),
    banho de 60 min a R$ 90,00. O tutor tem a Casa no Centro (padrão), a Vila na Vila
    Assunção — bairro da cidade fora da área — e o endereço da `agenda`, só com a
    cidade (*"Meu bairro não está na lista"*). A Mel é o segundo pet."""
    a = agenda
    f = a.fornecedor_a_fixo
    centro, jardim, vila = (bairro(a.regiao, nome) for nome in ("Centro", "Jardim", "Vila Assunção"))
    for coberto in (centro, jardim):
        AtendimentoRegiao.objects.create(fornecedor=f, regiao=coberto, tipo=AtendimentoRegiao.Tipo.TAXI_DOG)
    declarar(f, Fornecedor.TaxiDogModo.COM_TAXA, PRECO_DO_TAXI_DOG)
    for dia in (DiaSemana.SEGUNDA, DiaSemana.QUARTA):
        criar_regra_disponibilidade(f, dia, datetime.time(9), datetime.time(18))
    banho = Servico.objects.get(slug="banho")
    item = ItemCatalogo.objects.create(fornecedor=f, servico=banho)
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
    mel = criar_pet(
        cliente=a.cliente,
        nome="Mel",
        especie="CAO",
        raca=Raca.objects.get(nome="Labrador Retriever", especie="CAO"),
        peso_kg="8.00",
        data_nascimento=datetime.date(2023, 1, 1),
    )
    return SimpleNamespace(
        **vars(a),
        fornecedor=f,
        banho=banho,
        mel=mel,
        centro=centro,
        jardim=jardim,
        vila=vila,
        casa=endereco_em(a.cliente, centro, apelido="Casa", padrao=True, bairro_texto="Centro"),
        na_vila=endereco_em(a.cliente, vila, apelido="Vila", logradouro="Rua da Vila", numero="7"),
        sem_bairro=a.endereco,
    )
