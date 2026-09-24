"""Busca de fornecedores pela região do cliente — §3.8.3, §3.8.7, §3.5.5.8 (E3.3a).

Mora em `agendamentos`, não em `regioes`: `regioes.services` é importado por
`regioes.model_fields`, que `contas.models` e `fornecedores.models` usam —
importar `catalogo`/`fornecedores` de lá fecharia um ciclo. Aqui a direção
`agendamentos → catalogo/fornecedores/pets` já vale, e é onde a próxima vaga
do móvel (E3.3b) vai ler `ParadaMovel`.

Escopo por fornecedor explícito, não `.para(membro)`: quem chama é o fluxo do
cliente, sem `Membro` — mesmo desenho de `disponibilidade`. O isolamento do
§16.1 aqui é a correlação: toda subconsulta amarra em `OuterRef("pk")`, então
célula e política de um fornecedor nunca contam para outro.
"""

import dataclasses

from django.db.models import Exists, OuterRef, Q

from catalogo.models import PrecoServico
from catalogo.services import compor_atendimento
from fornecedores.models import AtendimentoRegiao, Fornecedor, PoliticaCondicao
from nucleo.services import ReservaInvalida
from nucleo.tempo import hoje_parede
from pets.services import condicoes_do_pet
from regioes.models import Regiao


@dataclasses.dataclass(frozen=True, slots=True)
class ResultadoBusca:
    """Uma linha da listagem. `preco_centavos` só existe com pet E serviços, e
    é o `preco_centavos` da `Composicao` — o mesmo número do checkout
    (§4.18); `None` nunca vira "a partir de" (§3.8.7)."""

    fornecedor: Fornecedor
    tipo: str
    selo_vai_ate_voce: bool
    preco_centavos: int | None


def _cobre_a_cidade(regiao):
    """§3.8.3 — o móvel declara as cidades (`AtendimentoRegiao`), o fixo tem
    o endereço dentro dela (a própria cidade ou um bairro filho). Cobertura
    não é agenda: `ParadaMovel` nem é lida (§3.5.5.8)."""
    movel_cobre = Exists(
        AtendimentoRegiao.objects.filter(
            fornecedor=OuterRef("pk"),
            regiao=regiao,
            tipo=AtendimentoRegiao.Tipo.ATENDIMENTO_MOVEL,
        )
    )
    fixo_esta_na_cidade = (Q(endereco_regiao=regiao) | Q(endereco_regiao__pai=regiao)) & Q(
        endereco_regiao__ativa=True
    )
    return (Q(tipo=Fornecedor.Tipo.MOVEL) & movel_cobre) | (Q(tipo=Fornecedor.Tipo.FIXO) & fixo_esta_na_cidade)


def _tem_celula_para(pet):
    """§3.4.7 — não atende gigante = não tem célula ativa de gigante. A
    aptidão é leitura da matriz, nunca uma segunda fonte da verdade (§4.8);
    `NAO_OFERECE` cadastrado não conta (§3.4.6)."""
    return Exists(
        PrecoServico.objects.filter(
            item_catalogo__fornecedor=OuterRef("pk"),
            item_catalogo__ativo=True,
            especie=pet.especie,
            porte=pet.porte,
            pelagem=pet.pelagem,
            modo__in=[PrecoServico.Modo.COBRADO, PrecoServico.Modo.INCLUSO],
        )
    )


def _atende_a_condicao(slug):
    """R3, §4.9 — a mesma regra de `catalogo.services._condicao_aplicada`,
    como subconsulta: só `atende=True` passa; política ausente reprova."""
    return Exists(
        PoliticaCondicao.objects.filter(fornecedor=OuterRef("pk"), condicao__slug=slug, atende=True)
    )


def buscar_fornecedores(regiao, pet=None, servicos=None):
    """Quem atende a região do cliente, em ordem (nome, id) — a ordenação de
    verdade é onda 2 (§3.8.6).

    - Sem pet: todos que cobrem a cidade, sem preço (§3.8.7). `servicos` é
      ignorado — sem pet não há porte para escolher a célula.
    - Com pet: só quem tem célula para ele e atende todas as condições dele.
      `IDOSO` é derivado em `hoje_parede()`, uma vez, e essa mesma data vai
      para a composição; a reserva reconfere na data real do atendimento (R4).
    - Com pet e serviços: preço por `compor_atendimento`, uma composição por
      candidato (aceitável no volume do piloto, §3.8.8). Quem recusa a
      composição (`ReservaInvalida`) sai da lista; qualquer outro erro sobe
      (§4.23).
    """
    if regiao.tipo != Regiao.Tipo.CIDADE:
        raise ValueError(f"A busca é por CIDADE na onda 1 (§3.5.5.7) — recebeu {regiao.tipo} ({regiao}).")
    if not regiao.ativa:
        return []

    candidatos = Fornecedor.objects.filter(_cobre_a_cidade(regiao), ativo=True)

    if pet is not None:
        data = hoje_parede()
        candidatos = candidatos.filter(_tem_celula_para(pet))
        for slug in condicoes_do_pet(pet, data):
            candidatos = candidatos.filter(_atende_a_condicao(slug))

    resultados = []
    for fornecedor in candidatos.order_by("nome", "id"):
        preco_centavos = None
        if pet is not None and servicos:
            try:
                preco_centavos = compor_atendimento(fornecedor, pet, servicos, data).preco_centavos
            except ReservaInvalida:
                continue
        resultados.append(
            ResultadoBusca(
                fornecedor=fornecedor,
                tipo=fornecedor.tipo,
                selo_vai_ate_voce=fornecedor.tipo == Fornecedor.Tipo.MOVEL,
                preco_centavos=preco_centavos,
            )
        )
    return resultados
