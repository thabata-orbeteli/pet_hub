"""Estado do carrinho na sessão (E3.5 C3, §17.2) — camada HTTP, não serviço.

Sem model e sem migration: o carrinho é rascunho do tutor, e a reserva só nasce
no checkout. A chave é por fornecedor (`carrinho:<uuid>`, o identificador
público — §4.2), então o carrinho de um pet shop nunca vaza para o de outro. A
composição do preço NÃO mora aqui —
`montar` só chama `compor_atendimento`, como está (§17.3).

⚠️ A sessão guarda ids, e TODA leitura re-filtra: pet que não é do tutor some
(§16.1 — mesmo que a sessão tenha sido adulterada) e serviço que o fornecedor
deixou de oferecer também (o catálogo muda entre uma visita e outra).
"""

import dataclasses
import datetime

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
    return f"carrinho:{fornecedor.uuid}"


def _ids(valores):
    return [valor for valor in valores if isinstance(valor, int) and not isinstance(valor, bool)]


def _estado(sessao, fornecedor):
    """O dict do carrinho como está na sessão — `{}` se nem tem o formato."""
    bruto = sessao.get(_chave(fornecedor))
    return bruto if isinstance(bruto, dict) else {}


def _entradas(sessao, fornecedor):
    """As entradas como estão na sessão, descartando o que nem tem o formato."""
    pets = _estado(sessao, fornecedor).get("pets")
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


def _gravar(sessao, fornecedor, entradas, *, derruba_escolha=False):
    """Troca os pets e PRESERVA o resto do estado (endereço, escolha de horário).
    `derruba_escolha`: o conjunto de pets mudou — "os dois" escolhido antes de
    entrar um terceiro viraria metade da reserva em silêncio (§10.5)."""
    estado = {**_estado(sessao, fornecedor), "pets": entradas}
    if derruba_escolha:
        estado.pop("escolha", None)
    sessao[_chave(fornecedor)] = estado


def servicos_validos(fornecedor, pet, ids):
    """Os ids que o fornecedor oferece a este pet, na ordem do catálogo."""
    return [servico.pk for servico in servicos_oferecidos(fornecedor, pet) if servico.pk in ids]


def adicionar_pet(sessao, fornecedor, pet, servicos=None):
    """Põe o pet no carrinho, com a caixa pré-preenchida pelo pedido da última
    vez (§6.2) — só na entrada: depois vale o que o tutor deixou, inclusive vazio.
    `servicos` (ids já validados) substitui os marcados; `None` mantém."""
    entradas = _entradas(sessao, fornecedor)
    entrada = next((e for e in entradas if e["pet"] == pet.pk), None)
    novo = entrada is None
    if novo:
        entrada = {"pet": pet.pk, "servicos": [], "observacao": ultima_observacao(pet)}
        entradas.append(entrada)
    if servicos is not None:
        entrada["servicos"] = servicos
    _gravar(sessao, fornecedor, entradas, derruba_escolha=novo)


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
    _gravar(
        sessao,
        fornecedor,
        [e for e in _entradas(sessao, fornecedor) if e["pet"] != pet.pk],
        derruba_escolha=True,
    )


# ─── Endereço e escolha de horário (E3.5 C4) ───
#
# Mesma chave de sessão do carrinho: o endereço e o horário escolhido pertencem a
# ESTE fornecedor, e `remover`/`adicionar` pet derrubam a escolha (ver `_gravar`).
# Como o resto, é ids: toda leitura re-filtra contra o tutor (§16.1) e contra a grade.


@dataclasses.dataclass(frozen=True, slots=True)
class Escolha:
    """O que a sessão guarda de um horário escolhido. Só o formato foi conferido —
    se a parada ainda tem vaga é `horario.escolha_vigente`, a cada leitura."""

    parada_id: int
    pet_ids: tuple[int, ...]
    endereco_id: int


@dataclasses.dataclass(frozen=True, slots=True)
class EscolhaFixo:
    """O que a sessão guarda de um horário escolhido no Pet Shop (T-007): os
    passos que o tutor VIU — cada pet com o seu início, na ordem do
    atendimento — e o arranjo (`horario.ARRANJOS_FIXO`). Sem profissional e
    sem endereço: o profissional sai da grade relida a cada leitura
    (`horario.escolha_vigente_fixo`), e o fixo sem taxi dog não leva endereço
    (§3.6.10)."""

    passos: tuple[tuple[int, datetime.datetime], ...]  # (pet_id, início UTC)
    arranjo: str


def guardar_endereco(sessao, fornecedor, endereco):
    """Guarda o endereço onde a van atende. A escolha de horário do móvel que
    foi feita para OUTRO endereço cai: a parada pode nem ser da região do novo.
    A do Pet Shop fica — ela não depende do endereço do tutor."""
    estado = dict(_estado(sessao, fornecedor))
    escolha = estado.get("escolha")
    do_fixo = isinstance(escolha, dict) and "passos" in escolha
    if not do_fixo and (not isinstance(escolha, dict) or escolha.get("endereco") != endereco.pk):
        estado.pop("escolha", None)
    estado["endereco"] = endereco.pk
    sessao[_chave(fornecedor)] = estado


def endereco_guardado(sessao, fornecedor, perfil):
    """O endereço do tutor que vale agora: o guardado, se ainda é DELE (§16.1);
    senão o primeiro na ordem da busca (padrão, depois o mais antigo). `None` se
    o tutor não tem nenhum."""
    enderecos = perfil.enderecos.select_related("regiao")
    if guardado := _ids([_estado(sessao, fornecedor).get("endereco")]):
        encontrado = enderecos.filter(pk=guardado[0]).first()
        if encontrado is not None:
            return encontrado
    return enderecos.order_by("-padrao", "criado_em", "id").first()


def guardar_escolha(sessao, fornecedor, parada, pets, endereco):
    estado = dict(_estado(sessao, fornecedor))
    estado["escolha"] = {"parada": parada.pk, "pets": [pet.pk for pet in pets], "endereco": endereco.pk}
    sessao[_chave(fornecedor)] = estado


def escolha_guardada(sessao, fornecedor):
    """A `Escolha` da sessão, ou `None` se não há ou não tem o formato."""
    bruto = _estado(sessao, fornecedor).get("escolha")
    if not isinstance(bruto, dict) or not isinstance(bruto.get("pets"), list):
        return None
    parada, endereco, pets = _ids([bruto.get("parada")]), _ids([bruto.get("endereco")]), _ids(bruto["pets"])
    if not parada or not endereco or not pets or len(pets) != len(bruto["pets"]):
        return None
    return Escolha(parada_id=parada[0], pet_ids=tuple(pets), endereco_id=endereco[0])


def guardar_escolha_fixo(sessao, fornecedor, passos, arranjo):
    """`passos`: os `horarios_fixo.Passo` do plano escolhido — só o pet e o
    início entram na sessão."""
    estado = dict(_estado(sessao, fornecedor))
    estado["escolha"] = {
        "passos": [{"pet": passo.pet.pk, "inicio": passo.inicio.isoformat()} for passo in passos],
        "arranjo": arranjo,
    }
    sessao[_chave(fornecedor)] = estado


def _instante(valor):
    """O início ISO da sessão, ou `None` se não é texto, não parseia ou não
    tem fuso — sessão adulterada não vira 500 nem hora no fuso da máquina."""
    if not isinstance(valor, str):
        return None
    try:
        instante = datetime.datetime.fromisoformat(valor)
    except ValueError:
        return None
    return instante if instante.tzinfo is not None else None


def escolha_fixo_guardada(sessao, fornecedor):
    """A `EscolhaFixo` da sessão, ou `None` se não há ou não tem o formato
    (inclusive a escolha do móvel, que não tem `passos`)."""
    bruto = _estado(sessao, fornecedor).get("escolha")
    if not isinstance(bruto, dict) or not isinstance(bruto.get("passos"), list) or not bruto["passos"]:
        return None
    arranjo = bruto.get("arranjo")
    if not isinstance(arranjo, str):
        return None
    passos = []
    for passo in bruto["passos"]:
        if not isinstance(passo, dict):
            return None
        pet, inicio = _ids([passo.get("pet")]), _instante(passo.get("inicio"))
        if not pet or inicio is None:
            return None
        passos.append((pet[0], inicio.astimezone(datetime.UTC)))
    if len({pet for pet, _ in passos}) != len(passos):
        return None
    return EscolhaFixo(passos=tuple(passos), arranjo=arranjo)


def descartar_escolha(sessao, fornecedor):
    estado = dict(_estado(sessao, fornecedor))
    if estado.pop("escolha", None) is not None:
        sessao[_chave(fornecedor)] = estado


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
