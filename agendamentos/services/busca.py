"""Busca de fornecedores pela região do cliente — §3.8.3, §3.8.7, §3.5.5.8 (E3.3a)
· busca sem resultado, próxima vaga e regra B antecipada (E3.3b).

Mora em `agendamentos`, não em `regioes`: `regioes.services` é importado por
`regioes.model_fields`, que `contas.models` e `fornecedores.models` usam —
importar `catalogo`/`fornecedores` de lá fecharia um ciclo. Aqui a direção
`agendamentos → catalogo/fornecedores/pets` já vale, e é onde a próxima vaga
do móvel lê `ParadaMovel`.

Escopo por fornecedor explícito, não `.para(membro)`: quem chama é o fluxo do
cliente, sem `Membro` — mesmo desenho de `disponibilidade`. O isolamento do
§16.1 aqui é a correlação: toda subconsulta amarra em `OuterRef("pk")`, então
célula e política de um fornecedor nunca contam para outro.

A janela de antecedência e a regra B vêm de `reserva` — as MESMAS funções que
`criar_reserva` usa, nunca uma cópia: a listagem e o checkout não podem
discordar sobre o que dá para reservar (§4.18).

A distância, a nota e a ordem *"Distância · Preço · Nota"* são da T-039 (§3.8.6):
`buscar_fornecedores` põe o km e a nota em cada linha, sempre em ordem `(nome, id)`,
e a tela ordena com `ordenar_resultados`.
"""

import dataclasses
import datetime
import logging

from django.db import models
from django.db.models import Exists, OuterRef, Q

from agendamentos.models import BuscaSemResultado, ParadaMovel
from agendamentos.services.avaliacao import NotaDoPetShop, notas_dos_pet_shops
from agendamentos.services.parada_movel import DuracaoDaVagaAusente, vagas_livres_movel
from agendamentos.services.reserva import cabe_na_vaga, janela_de_antecedencia
from catalogo.services import celulas_oferecidas, celulas_vendaveis, compor_atendimento
from fornecedores.models import AtendimentoRegiao, Fornecedor, PoliticaCondicao
from fornecedores.services import areas_de_taxi_dog, areas_do_movel, movel_cobre, taxi_dog_cobre, valor_do_taxi_dog
from nucleo.services import ReservaInvalida
from nucleo.tempo import fuso_parede, hoje_parede
from pets.services import condicoes_do_pet
from regioes.distancia import centroide, distancia_km
from regioes.models import Regiao
from regioes.services import q_regiao_esta_em

logger = logging.getLogger(__name__)


@dataclasses.dataclass(frozen=True, slots=True)
class ProximaVaga:
    """O que a busca mostra de uma `VagaLivre`: a `parada` que
    `criar_reserva` recebe, o `inicio` (UTC) e quantos pets cabem nela —
    `disponiveis`, o menor entre vagas restantes e vans livres. As vans ficam
    de fora: o cliente nunca vê a van (§3.5.5.4). Quem precisa delas lê a
    `VagaLivre` inteira, em `vagas_livres_movel`."""

    parada: ParadaMovel
    inicio: datetime.datetime
    disponiveis: int


@dataclasses.dataclass(frozen=True, slots=True)
class ResultadoBusca:
    """Uma linha da listagem. `preco_centavos` só existe com pet E serviços, e
    é o `preco_centavos` da `Composicao` — o mesmo número do checkout
    (§4.18); `None` nunca vira "a partir de" (§3.8.7).

    `proxima_vaga` só existe no MÓVEL: é o *"vai até você · próxima vaga:
    terça, 14h"* do §3.5.5.8 — a E4 passa `proxima_vaga.parada` a
    `criar_reserva` sem reler vagas, e `disponiveis` diz quantos pets cabem
    NELA. `None` quando não há vaga reservável no horizonte — e o fornecedor
    continua na lista."""

    fornecedor: Fornecedor
    tipo: str
    selo_vai_ate_voce: bool
    preco_centavos: int | None
    proxima_vaga: ProximaVaga | None
    # Taxi dog (§3.8.6, G57). `oferece_taxi_dog`: o fixo declara que oferece (T-011,
    # G99) e tem área de taxi dog com ao menos um bairro ATIVO (§3.6.10); o móvel
    # nunca. `taxi_dog_cobre_o_bairro`: `None` quando a pergunta não existe — o visitante só com a cidade não tem
    # bairro a conferir —, ou o fornecedor não oferece; senão, se o bairro do
    # endereço está na área. Endereço sem bairro (região = a cidade, a saída
    # *"Meu bairro não está na lista"*) nunca é coberto.
    oferece_taxi_dog: bool = False
    taxi_dog_cobre_o_bairro: bool | None = None
    # Pet Móvel por bairro (T-082, §3.8.3). Só para o visitante só com a cidade: o
    # móvel que nessa cidade declarou só alguns bairros ganha *"Atende alguns bairros
    # de {cidade}"*. Com endereço a pergunta não existe — quem não cobre o bairro
    # nem entra na lista. O fixo e quem declarou a cidade inteira, sempre `False`.
    atende_alguns_bairros: bool = False
    # Distância (T-039, §3.8.5): km em linha reta do centroide do bairro do tutor até a
    # coordenada da loja. `None` quando não há o que medir: Pet Móvel (vai até você),
    # Pet Shop sem coordenada, ou sem centroide de partida (visitante só com a cidade,
    # endereço só na cidade, bairro sem centroide). Nunca zero no lugar de `None`.
    distancia_km: float | None = None
    # A nota (C10): só com a amostra mínima, e sempre com a quantidade (`NotaDoPetShop`).
    nota: NotaDoPetShop | None = None
    # O valor do taxi dog que a reserva congelaria (`valor_do_taxi_dog`): 0 no incluso,
    # `None` em quem não oferece. A ordem por preço com o filtro "Oferece taxi dog" soma
    # este valor quando o taxi dog busca no bairro (decisão de 14/12/2026).
    taxi_dog_centavos: int | None = None


def cobre_a_cidade(regiao):
    """§3.8.3 — o móvel declara a cidade inteira ou bairros ATIVOS dela
    (`AtendimentoRegiao`, T-082), o fixo tem o endereço dentro dela (a própria
    cidade ou um bairro filho — a regra única `q_regiao_esta_em`, G47), numa
    região ativa. É o primeiro corte, por cidade: quem atende só alguns bairros
    entra aqui, e o bairro do endereço é conferido depois (`movel_cobre`).
    Cobertura não é agenda: `ParadaMovel` nem é lida aqui (§3.5.5.8).
    `views._sem_grade` usa esta mesma cobertura para um fornecedor só (A9)."""
    movel_cobre_a_cidade = Exists(
        AtendimentoRegiao.objects.filter(
            q_regiao_esta_em("regiao", regiao),
            fornecedor=OuterRef("pk"),
            tipo=AtendimentoRegiao.Tipo.ATENDIMENTO_MOVEL,
            regiao__ativa=True,
        )
    )
    fixo_esta_na_cidade = q_regiao_esta_em("endereco_regiao", regiao) & Q(endereco_regiao__ativa=True)
    return (Q(tipo=Fornecedor.Tipo.MOVEL) & movel_cobre_a_cidade) | (Q(tipo=Fornecedor.Tipo.FIXO) & fixo_esta_na_cidade)


def _tem_catalogo():
    """§17.11.19 A6 (T-069) — sem nenhuma célula vendável o fornecedor não tem o
    que vender, e não aparece. Com pet, `_tem_celula_para` é o recorte mais fino."""
    return Exists(celulas_vendaveis().filter(item_catalogo__fornecedor=OuterRef("pk")))


def _tem_celula_para(pet):
    """§3.4.7 — não atende gigante = não tem célula ativa de gigante. A
    aptidão é leitura da matriz, nunca uma segunda fonte da verdade (§4.8): é
    `catalogo.services.celulas_oferecidas`, a MESMA regra do carrinho
    (`servicos_oferecidos`, E3.x4) — `NAO_OFERECE` cadastrado não conta
    (§3.4.6), e célula de serviço bloqueado (§5.7) ou desativado tampouco."""
    return Exists(celulas_oferecidas(pet).filter(item_catalogo__fornecedor=OuterRef("pk")))


def _atende_a_condicao(slug):
    """R3, §4.9 — a mesma regra de `catalogo.services._condicao_aplicada`,
    como subconsulta: só `atende=True` passa; política ausente reprova."""
    return Exists(
        PoliticaCondicao.objects.filter(fornecedor=OuterRef("pk"), condicao__slug=slug, atende=True)
    )


def _proxima_vaga(fornecedor, regiao):
    """§3.5.5.8, §4.18 — a `ProximaVaga` da primeira parada ATIVA na região
    do cliente que ainda tem vaga E van livre, dentro da janela de
    antecedência da reserva (§3.5.7). Uma vaga que o checkout recusaria não é
    "próxima vaga".

    A regra de "vaga e van livres" é `vagas_livres_movel`, reaproveitada
    inteira — leitura sem lock; quem garante é `criar_reserva`, que trava a
    parada pelo pk e reconta. Uma consulta pelas datas que têm parada e
    `vagas_livres_movel` por data, até achar a primeira: aceitável no volume
    do piloto (§3.8.8), sem otimizar."""
    primeiro, ultimo = janela_de_antecedencia()
    fuso = fuso_parede()
    datas = (
        ParadaMovel.objects.filter(
            fornecedor=fornecedor,
            regiao=regiao,
            ativa=True,
            so_quem_ja_esta=False,
            data__gte=primeiro.astimezone(fuso).date(),
            data__lte=ultimo.astimezone(fuso).date(),
        )
        .values_list("data", flat=True)
        .distinct()
        .order_by("data")
    )
    for data in datas:
        for vaga in vagas_livres_movel(fornecedor, regiao, data):
            if primeiro <= vaga.inicio <= ultimo:
                return ProximaVaga(parada=vaga.parada, inicio=vaga.inicio, disponiveis=vaga.disponiveis)
    return None


def _taxi_dog(area, regiao_do_endereco):
    """`(oferece, cobre_o_bairro)` de um fornecedor fixo, dada a área dele (ou
    `None`) e a região do endereço do tutor (ou `None`, o visitante só com a cidade).
    A área vem de `areas_de_taxi_dog` — declaração mais bairro ativo, a mesma regra
    do carrinho e de `criar_reserva` (T-011, G99)."""
    if not area:
        return False, None
    if regiao_do_endereco is None:
        return True, None
    return True, taxi_dog_cobre(area, regiao_do_endereco)


def _area_do_movel(area, regiao, regiao_do_endereco):
    """`(entra, atende_alguns_bairros)` de um móvel que passou no corte por cidade.
    Com endereço, entra só se a área cobre a região dele (`movel_cobre`, a mesma
    regra da reserva) — sem a linha. Sem endereço (o visitante só com a cidade),
    entra sempre, e a linha diz quando a cidade não foi declarada inteira."""
    if regiao_do_endereco is not None:
        return movel_cobre(area, regiao_do_endereco), False
    return True, regiao.pk not in area


def _distancia(fornecedor, origem):
    """§3.8.5 — o km da loja até o centroide de partida, ou `None`: sem partida, Pet
    Móvel (que não tem coordenada, CHECK `fornecedor_coordenada_so_no_pet_shop`) ou
    Pet Shop cuja coordenada a dona ainda não digitou (T-072)."""
    if origem is None or fornecedor.endereco_latitude is None or fornecedor.endereco_longitude is None:
        return None
    return distancia_km(*origem, fornecedor.endereco_latitude, fornecedor.endereco_longitude)


def _linha(
    fornecedor,
    regiao,
    pet,
    servicos,
    data,
    area_taxi_dog=None,
    regiao_do_endereco=None,
    area_movel=None,
    origem=None,
    nota=None,
):
    """O `ResultadoBusca` de um candidato, ou `None` se ele sai da lista: o
    móvel não cobre o bairro do endereço (T-082), recusa a composição
    (`ReservaInvalida`) ou, no móvel, o atendimento não cabe na vaga (regra B
    do §10.9, antecipada).

    No móvel a duração da vaga é conferida ANTES de tudo — a regra B e a
    próxima vaga dependem dela. Sem ela (erro de cadastro que o `clean()` já
    impede), `DuracaoDaVagaAusente` sobe para `buscar_fornecedores`, que
    decide o que fazer; `criar_reserva` levanta a mesma exceção."""
    eh_movel = fornecedor.tipo == Fornecedor.Tipo.MOVEL
    if eh_movel and fornecedor.duracao_vaga_minutos is None:
        raise DuracaoDaVagaAusente("Fornecedor móvel sem duração da vaga — é ela que dá o teto (§3.5.5.6).")
    alguns_bairros = False
    if eh_movel:
        # Depois da duração: o erro de cadastro chega ao log mesmo fora da área (§4.23).
        entra, alguns_bairros = _area_do_movel(area_movel or frozenset(), regiao, regiao_do_endereco)
        if not entra:
            return None
    preco_centavos = None
    if pet is not None and servicos:
        try:
            composicao = compor_atendimento(fornecedor, pet, servicos, data)
        except ReservaInvalida:
            return None
        if eh_movel and not cabe_na_vaga(fornecedor, composicao.duracao_minutos):
            return None
        preco_centavos = composicao.preco_centavos
    oferece, cobre = (False, None) if eh_movel else _taxi_dog(area_taxi_dog, regiao_do_endereco)
    return ResultadoBusca(
        fornecedor=fornecedor,
        tipo=fornecedor.tipo,
        selo_vai_ate_voce=eh_movel,
        preco_centavos=preco_centavos,
        proxima_vaga=_proxima_vaga(fornecedor, regiao) if eh_movel else None,
        oferece_taxi_dog=oferece,
        taxi_dog_cobre_o_bairro=cobre,
        atende_alguns_bairros=alguns_bairros,
        distancia_km=_distancia(fornecedor, origem),
        nota=nota,
        taxi_dog_centavos=valor_do_taxi_dog(fornecedor) if oferece else None,
    )


class Ordem(models.TextChoices):
    """*"Ordenar por"* da busca (§3.8.6, T-039), na ordem da tela. Ordenar por
    disponibilidade é step 2 (`docs/arch/roadmap.md` §8.16)."""

    DISTANCIA = "distancia", "Distância"
    PRECO = "preco", "Preço"
    NOTA = "nota", "Nota"


def _chave_de_distancia(resultado):
    """Os Pet Móveis no topo — vão até o tutor e não têm km —, pela próxima vaga, e o
    que não tem vaga aberta no fim deles; depois os Pet Shops pelo km, e o que não tem
    km (sem coordenada) no fim (§3.8.6)."""
    if resultado.tipo == Fornecedor.Tipo.MOVEL:
        if resultado.proxima_vaga is not None:
            return (0, resultado.proxima_vaga.inicio.timestamp())
        return (1, 0.0)
    if resultado.distancia_km is not None:
        return (2, resultado.distancia_km)
    return (3, 0.0)


def _total(resultado, com_taxi_dog):
    """O total da reserva (§3.8.6): pet e serviços — o número do cartão, que é o da
    composição (§4.18) —, mais o taxi dog só com o filtro *"Oferece taxi dog"* e só
    quando ele busca no bairro: fora do bairro a reserva não leva taxi dog (decisão de
    14/12/2026). Sem preço, a view não ofereceria "Preço": chegar aqui é bug."""
    if resultado.preco_centavos is None:
        raise ValueError(f"Ordenar por preço sem preço: {resultado.fornecedor.nome}.")
    total = resultado.preco_centavos
    if com_taxi_dog and resultado.taxi_dog_cobre_o_bairro is True:
        total += resultado.taxi_dog_centavos
    return total


def _chave_de_nota(resultado):
    """Quem tem a amostra mínima primeiro, pela média e, no empate, por quem tem mais
    avaliações; os outros no fim, na ordem de distância (`busca.html` 16)."""
    if resultado.nota is None:
        return (1, 0, 0, *_chave_de_distancia(resultado))
    return (0, -resultado.nota.media, -resultado.nota.quantidade, *_chave_de_distancia(resultado))


def ordenar_resultados(resultados, ordem, com_taxi_dog=False):
    """A lista na ordem escolhida (§3.8.6), sem tocar na de entrada. A ordenação é
    estável: no empate completo fica a ordem `(nome, id)` de `buscar_fornecedores`.
    Quem decide se a ordem está disponível (Preço sem pet e serviços, Distância sem
    centroide de partida) é a view."""
    ordem = Ordem(ordem)
    if ordem == Ordem.DISTANCIA:
        return sorted(resultados, key=_chave_de_distancia)
    if ordem == Ordem.PRECO:
        return sorted(resultados, key=lambda r: (_total(r, com_taxi_dog), *_chave_de_distancia(r)))
    return sorted(resultados, key=_chave_de_nota)


CHAVE_DEMANDA_NA_SESSAO = "demanda_registrada"


def _marcador_de_hoje(sessao, hoje):
    """Marcador na sessão do visitante: `{"dia": "AAAA-MM-DD", "regioes": [ids]}`.
    Guarda só ids de região curada e o dia — nada que identifique quem buscou
    entra na linha (§16). Dia que passou zera a lista. Limitações aceitas no
    piloto: sessão nova (cookie apagado, logout) conta de novo."""
    marcador = sessao.get(CHAVE_DEMANDA_NA_SESSAO)
    if not isinstance(marcador, dict) or marcador.get("dia") != hoje.isoformat():
        marcador = {"dia": hoje.isoformat(), "regioes": []}
    return marcador


def _registrar_ausencia(regiao, pet, servicos, sessao=None):
    """§4.13, §8.20 — a busca que não achou ninguém vira uma linha. Conta
    DEMANDA, não requisição (T-057): com `sessao`, uma linha por visitante
    (a sessão) + região + dia — recarregar a página ou trocar filtro por HTMX
    não soma. Outra região ou outro dia contam de novo. Sem `sessao` (chamada
    de serviço) grava sempre. Nada de quem buscou entra na linha (§16).
    O marcador só é gravado DEPOIS da linha: se o `create` falhar, a próxima
    busca ainda conta. `servicos` entra mesmo sem pet."""
    marcador = None
    if sessao is not None:
        marcador = _marcador_de_hoje(sessao, hoje_parede())
        if regiao.pk in marcador["regioes"]:
            return
    BuscaSemResultado.objects.create(
        regiao=regiao,
        especie=pet.especie if pet is not None else None,
        porte=pet.porte if pet is not None else None,
        pelagem=pet.pelagem if pet is not None else None,
        servicos=sorted(servico.pk for servico in servicos or []),
    )
    if marcador is not None:
        marcador["regioes"].append(regiao.pk)
        sessao[CHAVE_DEMANDA_NA_SESSAO] = marcador


def buscar_fornecedores(regiao, pet=None, servicos=None, regiao_do_endereco=None, sessao=None):
    """Quem atende a região do cliente, em ordem (nome, id) — a base estável do
    desempate. A ordem da tela, *"Distância · Preço · Nota"* (§3.8.6), é
    `ordenar_resultados`, que a view aplica depois do filtro de tipo.

    - Só `APROVADO` com catálogo (ao menos uma célula vendável), com ou sem
      vaga aberta (§17.11.19 A6, T-069).
    - Sem pet: todos esses que cobrem a cidade, sem preço (§3.8.7). `servicos` é
      ignorado — sem pet não há porte para escolher a célula.
    - Com pet: só quem tem célula para ele e atende todas as condições dele.
      `IDOSO` é derivado em `hoje_parede()`, uma vez, e essa mesma data vai
      para a composição; a reserva reconfere na data real do atendimento (R4).
    - Com pet e serviços: preço por `compor_atendimento`, uma composição por
      candidato (aceitável no volume do piloto, §3.8.8). Quem recusa a
      composição (`ReservaInvalida`) sai da lista, e o móvel cujo atendimento
      não cabe na vaga também (regra B do §10.9, antecipada).
    - Móvel ganha `proxima_vaga` (a `ProximaVaga`, reservável direto, sem as
      vans); fixo fica com `None`.
    - Móvel sem `duracao_vaga_minutos` sai da lista com `logger.error` — o
      Sentry transforma em evento. Erro de cadastro de um fornecedor não
      derruba a busca da cidade inteira; `criar_reserva` continua levantando.
      Qualquer outro erro sobe (§4.23).
    - Taxi dog (G57, §3.8.6): o fixo ganha `oferece_taxi_dog` (a declaração e a
      área com bairro ativo, T-011) e `taxi_dog_cobre_o_bairro`, conferido contra
      `regiao_do_endereco` — a região do endereço do tutor (o bairro, ou a cidade
      quando ele escolheu *"Meu bairro não está na lista"*), ou o bairro que o CEP
      da busca do visitante resolveu (T-084). Sem
      `regiao_do_endereco` (visitante só com a cidade) a cobertura é `None`: sem endereço não há bairro a conferir. O
      filtro "oferece taxi dog" é da view, sobre `oferece_taxi_dog`.
    - Pet Móvel por bairro (T-082, §3.8.3): com `regiao_do_endereco`, o móvel
      entra só se a área dele cobre essa região (`movel_cobre` — a mesma regra
      de `criar_reserva`); o endereço só com a cidade só é coberto por quem
      declarou a cidade inteira. Sem ela, entra quem cobre a cidade ou algum
      bairro ativo dela, e `atende_alguns_bairros` marca o segundo caso.
    - Distância e nota (T-039, §3.8.6): o fixo com coordenada ganha `distancia_km`
      a partir do centroide de `regiao_do_endereco` — só de um `BAIRRO` que tem
      centroide (`regioes.distancia.centroide`); cada linha ganha a `nota` (só com a
      amostra mínima, `notas_dos_pet_shops`, uma consulta para a lista) e, no fixo
      que oferece taxi dog, `taxi_dog_centavos`.
    - Lista vazia grava uma `BuscaSemResultado` (§8.20); com `sessao`, no máximo
      uma por visitante + região + dia (T-057). Sem `sessao`, grava sempre.
    """
    if regiao.tipo != Regiao.Tipo.CIDADE:
        raise ValueError(f"A busca é por CIDADE na onda 1 (§3.5.5.7) — recebeu {regiao.tipo} ({regiao}).")

    resultados = []
    if regiao.ativa:
        # §17.11.19 A6 (T-069, decidido em 09/12/2026): `APROVADO` e com catálogo,
        # COM OU SEM vaga aberta — o tutor abre a agenda e escolhe o horário; o
        # móvel sem vaga continua na lista com "sem vaga aberta ainda" (§3.5.5.8).
        # Filtrar por data é step 2.
        candidatos = Fornecedor.objects.filter(
            _tem_catalogo(), cobre_a_cidade(regiao), status=Fornecedor.Status.APROVADO
        )
        data = None
        if pet is not None:
            data = hoje_parede()
            candidatos = candidatos.filter(_tem_celula_para(pet))
            for slug in condicoes_do_pet(pet, data):
                candidatos = candidatos.filter(_atende_a_condicao(slug))

        candidatos = list(candidatos.order_by("nome", "id"))
        areas = areas_de_taxi_dog(candidatos)
        areas_movel = areas_do_movel(candidatos)
        notas = notas_dos_pet_shops(candidatos)
        origem = centroide(regiao_do_endereco)
        for fornecedor in candidatos:
            try:
                linha = _linha(
                    fornecedor,
                    regiao,
                    pet,
                    servicos,
                    data,
                    areas.get(fornecedor.pk),
                    regiao_do_endereco,
                    areas_movel.get(fornecedor.pk),
                    origem=origem,
                    nota=notas.get(fornecedor.pk),
                )
            except DuracaoDaVagaAusente:
                logger.error(
                    "Móvel sem duracao_vaga_minutos fora da busca (§3.8.8): fornecedor id=%s.", fornecedor.pk
                )
                continue
            if linha is not None:
                resultados.append(linha)

    if not resultados:
        _registrar_ausencia(regiao, pet, servicos, sessao)
    return resultados
