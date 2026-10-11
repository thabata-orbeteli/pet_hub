"""Estado do carrinho na sessão (E3.5 C3, §17.2) — camada HTTP, não serviço.

Sem model e sem migration: o carrinho é rascunho do tutor, e a reserva só nasce
no checkout. A chave é por fornecedor (`carrinho:<id>`), então o carrinho de um
pet shop nunca vaza para o de outro. A composição do preço NÃO mora aqui —
`montar` só chama `compor_atendimento`, como está (§17.3).

⚠️ A sessão guarda ids, e TODA leitura re-filtra: pet que não é do tutor some
(§16.1 — mesmo que a sessão tenha sido adulterada) e serviço que o fornecedor
deixou de oferecer também (o catálogo muda entre uma visita e outra).
"""

import dataclasses

from agendamentos.services.reserva import ultima_observacao
from catalogo.models import Servico
from catalogo.services import Composicao, compor_atendimento, servicos_oferecidos
from nucleo.services import ReservaInvalida
from nucleo.tempo import hoje_parede
from pets.models import Pet


@dataclasses.dataclass(frozen=True, slots=True)
class Bloco:
    """Um pet no carrinho. `composicao` e `recusa` são excludentes; os dois
    `None` significam "ainda sem serviço marcado"."""

    pet: Pet
    oferecidos: tuple[Servico, ...]
    marcados: frozenset[int]
    observacao: str
    composicao: Composicao | None
    recusa: str | None


@dataclasses.dataclass(frozen=True, slots=True)
class Carrinho:
    blocos: tuple[Bloco, ...]
    pets_fora: tuple[Pet, ...]

    @property
    def pronto(self):
        """Todos os pets compõem — reserva com mais de um pet é tudo ou nada, e a
        expectativa nasce certa: o total só existe quando fecha para todos."""
        return bool(self.blocos) and all(bloco.composicao is not None for bloco in self.blocos)

    @property
    def total_centavos(self):
        return sum(bloco.composicao.preco_centavos for bloco in self.blocos if bloco.composicao is not None)


def normalizar_observacao(texto):
    """O navegador conta a quebra de linha como 1 caractere no `maxlength` e a
    envia como CRLF (2): sem normalizar, o limite recusaria o que ele deixou
    digitar."""
    return texto.replace("\r\n", "\n").replace("\r", "\n").strip()


def _chave(fornecedor):
    return f"carrinho:{fornecedor.pk}"


def _ids(valores):
    return [valor for valor in valores if isinstance(valor, int) and not isinstance(valor, bool)]


def _entradas(sessao, fornecedor):
    """As entradas como estão na sessão, descartando o que nem tem o formato."""
    bruto = sessao.get(_chave(fornecedor))
    pets = bruto.get("pets") if isinstance(bruto, dict) else None
    if not isinstance(pets, list):
        return []
    return [
        {
            "pet": entrada["pet"],
            "servicos": _ids(entrada["servicos"]) if isinstance(entrada.get("servicos"), list) else [],
            "observacao": entrada["observacao"] if isinstance(entrada.get("observacao"), str) else "",
        }
        for entrada in pets
        if isinstance(entrada, dict) and _ids([entrada.get("pet")])
    ]


def _gravar(sessao, fornecedor, entradas):
    sessao[_chave(fornecedor)] = {"pets": entradas}


def servicos_validos(fornecedor, pet, ids):
    """Os ids que o fornecedor oferece a este pet, na ordem do catálogo."""
    return [servico.pk for servico in servicos_oferecidos(fornecedor, pet) if servico.pk in ids]


def adicionar_pet(sessao, fornecedor, pet, servicos=None):
    """Põe o pet no carrinho, com a caixa pré-preenchida pelo pedido da última
    vez (§6.2) — só na entrada: depois vale o que o tutor deixou, inclusive vazio.
    `servicos` (ids já validados) substitui os marcados; `None` mantém."""
    entradas = _entradas(sessao, fornecedor)
    entrada = next((e for e in entradas if e["pet"] == pet.pk), None)
    if entrada is None:
        entrada = {"pet": pet.pk, "servicos": [], "observacao": ultima_observacao(pet)}
        entradas.append(entrada)
    if servicos is not None:
        entrada["servicos"] = servicos
    _gravar(sessao, fornecedor, entradas)


def atualizar_pet(sessao, fornecedor, pet, servicos, observacao=None):
    """Troca os serviços marcados (e a observação, se vier). `False` se o pet
    não está no carrinho — quem chama decide o que fazer."""
    entradas = _entradas(sessao, fornecedor)
    entrada = next((e for e in entradas if e["pet"] == pet.pk), None)
    if entrada is None:
        return False
    entrada["servicos"] = servicos
    if observacao is not None:
        entrada["observacao"] = observacao
    _gravar(sessao, fornecedor, entradas)
    return True


def remover_pet(sessao, fornecedor, pet):
    _gravar(sessao, fornecedor, [e for e in _entradas(sessao, fornecedor) if e["pet"] != pet.pk])


def montar(sessao, fornecedor, perfil):
    """O carrinho pronto para a tela: um `Bloco` por pet do tutor que está na
    sessão (na ordem de entrada), com a composição ou a recusa dela. Recusa de
    regra de domínio (`ReservaInvalida`, ex.: condição não atendida) é conteúdo
    do bloco, nunca erro 500; qualquer outra exceção é bug e estoura."""
    entradas = _entradas(sessao, fornecedor)
    do_tutor = {pet.pk: pet for pet in perfil.pets.select_related("raca").filter(pk__in=[e["pet"] for e in entradas])}
    data = hoje_parede()  # a reserva reconfere na data real do atendimento (R4)

    blocos = []
    for entrada in entradas:
        pet = do_tutor.pop(entrada["pet"], None)  # pop: sessão repetida não duplica o bloco
        if pet is None:
            continue
        oferecidos = tuple(servicos_oferecidos(fornecedor, pet))
        marcados = [servico for servico in oferecidos if servico.pk in entrada["servicos"]]
        composicao, recusa = None, None
        if marcados:
            try:
                composicao = compor_atendimento(fornecedor, pet, marcados, data)
            except ReservaInvalida as erro:
                recusa = str(erro)
        blocos.append(
            Bloco(
                pet=pet,
                oferecidos=oferecidos,
                marcados=frozenset(servico.pk for servico in marcados),
                observacao=entrada["observacao"],
                composicao=composicao,
                recusa=recusa,
            )
        )

    no_carrinho = [bloco.pet.pk for bloco in blocos]
    pets_fora = tuple(perfil.pets.exclude(pk__in=no_carrinho).order_by("nome", "id"))
    return Carrinho(blocos=tuple(blocos), pets_fora=pets_fora)
