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
from catalogo.services import (
    Composicao,
    ServicoNaoOferecido,
    compor_atendimento,
    servicos_nao_oferecidos,
    servicos_oferecidos,
)
from contas.models import Endereco
from fornecedores.models import Fornecedor
from fornecedores.services import (
    area_de_taxi_dog,
    area_do_movel,
    area_toca_a_cidade,
    movel_cobre,
    taxi_dog_cobre,
    valor_do_taxi_dog,
)
from nucleo.services import ReservaInvalida
from nucleo.tempo import hoje_parede
from pets.models import Pet
from regioes.models import Regiao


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
    # G53 — o que o pet shop faz, mas não para este pet: texto com o motivo, nunca opção.
    nao_oferecidos: tuple[ServicoNaoOferecido, ...] = ()


@dataclasses.dataclass(frozen=True, slots=True)
class ForaDaArea:
    """Um endereço do tutor onde o taxi dog deste pet shop não busca — vira texto,
    nunca opção (`docs/mocks/carrinho.html` 10 e 16). `bairro` é a região do
    endereço quando ela é um bairro; `None` quando o endereço está sem bairro (a
    cidade, *"Meu bairro não está na lista"*, ou CEP fora das regiões curadas)."""

    endereco: Endereco
    bairro: Regiao | None


@dataclasses.dataclass(frozen=True, slots=True)
class IdaEVolta:
    """O "Ida e volta" do Pet Shop que oferece taxi dog (T-011, `docs/arch/telas.md`
    §17.11.2): *"Eu levo até a loja"* × *"Taxi dog · busca e entrega"*. Só existe
    quando o pet shop oferece — declaração e bairro ativo, a regra de
    `fornecedores.services` que a busca e `criar_reserva` usam.

    `escolhido`: o tutor pediu taxi dog e o controle existe. `endereco`: o marcado
    — o guardado, se está na área; senão o padrão, se está na área; senão nenhum
    (endereço errado leva o motorista à casa errada, e o sistema não palpita)."""

    valor_centavos: int  # 0 = incluso — a tela escreve "Incluso" (§4.18)
    na_area: tuple[Endereco, ...]
    fora_da_area: tuple[ForaDaArea, ...]
    escolhido: bool
    endereco: Endereco | None

    @property
    def disponivel(self):
        """O controle do taxi dog existe: há endereço na área, ou o tutor ainda não
        tem nenhum (ele nasce na primeira reserva que precisa dele — T-062). Só com
        endereços fora da área, o taxi dog vira texto e *"Eu levo até a loja"* fica."""
        return bool(self.na_area) or not self.fora_da_area


@dataclasses.dataclass(frozen=True, slots=True)
class ForaDaAreaDoMovel:
    """Um endereço do tutor fora da área do Pet Móvel — texto, nunca opção
    (`docs/mocks/carrinho.html` 12, 17, 20): *"Fora da área. Esse lugar não atende
    {região}."*. `regiao` no nível declarado (`docs/arch/telas.md` §17.11.2): a
    cidade quando o móvel não atende nada nela; senão a região do endereço (o
    bairro, ou a cidade de *"Meu bairro não está na lista"*). `None` sem região."""

    endereco: Endereco
    regiao: Regiao | None


@dataclasses.dataclass(frozen=True, slots=True)
class EnderecoDoAtendimento:
    """O *"Endereço do atendimento"* do Pet Móvel (T-062, §17.11.2): os endereços na
    área viram opção; os de fora, texto. `endereco`: o marcado — o guardado na
    sessão, se está na área; senão o padrão, se está na área; senão nenhum (endereço
    errado leva a van à casa errada, e o sistema não palpita)."""

    na_area: tuple[Endereco, ...]
    fora_da_area: tuple[ForaDaAreaDoMovel, ...]
    endereco: Endereco | None

    @property
    def sem_endereco_na_area(self):
        """Só endereços fora da área (quadro 20): sem botão de continuar; as saídas
        são *"Adicionar endereço"* e *"Ver outros lugares"*."""
        return not self.na_area and bool(self.fora_da_area)


@dataclasses.dataclass(frozen=True, slots=True)
class Carrinho:
    blocos: tuple[Bloco, ...]
    pets_fora: tuple[Pet, ...]
    ida_e_volta: IdaEVolta | None = None
    endereco_do_atendimento: EnderecoDoAtendimento | None = None  # só o Pet Móvel
    # O pet que este pet shop não atende em perfil nenhum: texto com saída, nunca o "+ Nome".
    pets_nao_atendidos: tuple[Pet, ...] = ()

    @property
    def nenhum_pet_atendido(self):
        """Nenhum pet do tutor pode ser atendido aqui (*"Nenhum dos seus pets pode ser
        atendido aqui."*, `marca-identidade.md` §6.7): não há bloco com o que escolher
        nem pet para adicionar. Sem pet cadastrado não é isto — é o outro estado."""
        com_servico = any(bloco.oferecidos for bloco in self.blocos)
        tem_pet = bool(self.blocos or self.pets_nao_atendidos)
        return tem_pet and not com_servico and not self.pets_fora

    @property
    def pronto(self):
        """Todos os pets compõem — reserva com mais de um pet é tudo ou nada, e a
        expectativa nasce certa: o total só existe quando fecha para todos."""
        return bool(self.blocos) and all(bloco.composicao is not None for bloco in self.blocos)

    @property
    def pets(self):
        return tuple(bloco.pet for bloco in self.blocos)

    @property
    def taxi_dog(self):
        """O tutor vai de taxi dog — o que a grade, o checkout e o total levam em conta."""
        return self.ida_e_volta is not None and self.ida_e_volta.escolhido

    @property
    def subtotal_centavos(self):
        """Só os pets — a linha que o total separa do taxi dog (§4.20)."""
        return sum(bloco.composicao.preco_centavos for bloco in self.blocos if bloco.composicao is not None)

    @property
    def total_centavos(self):
        """Pets mais o taxi dog, que é uma vez por reserva, não por pet (§3.5.4)."""
        taxi_dog = self.ida_e_volta.valor_centavos if self.taxi_dog else 0
        return self.subtotal_centavos + taxi_dog

    @property
    def falta(self):
        """O que falta, além dos serviços, para escolher o horário — a linha embaixo
        do botão desativado (`marca-identidade.md` §6.7). `None` se nada falta — ou se
        não há botão (`sem_saida`)."""
        if self.endereco_do_atendimento is not None:
            atendimento = self.endereco_do_atendimento
            if atendimento.endereco is not None or atendimento.sem_endereco_na_area:
                return None
            return MENSAGEM_FALTA_ESCOLHER_ENDERECO if atendimento.na_area else MENSAGEM_FALTA_ENDERECO
        if not self.taxi_dog or self.ida_e_volta.endereco is not None:
            return None
        if self.ida_e_volta.na_area:
            return MENSAGEM_FALTA_ESCOLHER_ENDERECO
        return MENSAGEM_FALTA_ENDERECO

    @property
    def sem_saida(self):
        """Pet Móvel com todos os endereços fora da área (quadro 20): não há botão de
        continuar, nem desativado — as saídas ficam no bloco do endereço."""
        return self.endereco_do_atendimento is not None and self.endereco_do_atendimento.sem_endereco_na_area

    @property
    def endereco(self):
        """O endereço do atendimento escolhido: do Pet Móvel, ou do taxi dog quando o
        tutor o escolheu; `None` no Pet Shop sem taxi dog."""
        if self.endereco_do_atendimento is not None:
            return self.endereco_do_atendimento.endereco
        return self.ida_e_volta.endereco if self.taxi_dog else None


MENSAGEM_FALTA_ESCOLHER_ENDERECO = "Falta escolher o endereço do atendimento."
MENSAGEM_FALTA_ENDERECO = "Falta o endereço do atendimento."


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
    (`horario.escolha_vigente_fixo`), e o endereço do taxi dog é o do carrinho,
    que não muda o horário (T-011)."""

    passos: tuple[tuple[int, datetime.datetime], ...]  # (pet_id, início UTC)
    arranjo: str


def guardar_endereco(sessao, fornecedor, endereco):
    """Guarda o endereço onde a van atende, ou onde o taxi dog do Pet Shop busca.
    A escolha de horário do móvel que foi feita para OUTRO endereço cai: a parada
    pode nem ser da região do novo. A do Pet Shop fica — ela não depende do
    endereço do tutor."""
    estado = dict(_estado(sessao, fornecedor))
    escolha = estado.get("escolha")
    do_fixo = isinstance(escolha, dict) and "passos" in escolha
    if not do_fixo and (not isinstance(escolha, dict) or escolha.get("endereco") != endereco.pk):
        estado.pop("escolha", None)
    estado["endereco"] = endereco.pk
    sessao[_chave(fornecedor)] = estado


def _enderecos_do_tutor(perfil):
    """Os endereços na ordem da tela: o padrão primeiro, depois o mais antigo."""
    return list(perfil.enderecos.select_related("regiao__pai").order_by("-padrao", "criado_em", "id"))


def _marcado(sessao, fornecedor, na_area):
    """O endereço que vem marcado: o guardado na sessão, se está entre `na_area`;
    senão o padrão, se está; senão nenhum — sem padrão o sistema não palpita
    (`docs/arch/telas.md` §17.11.8). O guardado é relido contra os endereços do
    tutor: id de outro tutor na sessão não entra (§16.1)."""
    guardado = _ids([_estado(sessao, fornecedor).get("endereco")])
    marcado = next((e for e in na_area if guardado and e.pk == guardado[0]), None)
    return marcado or next((e for e in na_area if e.padrao), None)


def _regiao_fora_do_movel(area, regiao):
    """A região que o texto *"Esse lugar não atende {região}."* nomeia, no nível
    declarado (§17.11.2): a cidade, quando o móvel não atende nada nela; senão a
    região do endereço (o bairro, ou a cidade sem bairro)."""
    if regiao is None:
        return None
    cidade = regiao.pai if regiao.tipo == Regiao.Tipo.BAIRRO else regiao
    if cidade is None:
        return regiao
    return regiao if area_toca_a_cidade(area, cidade) else cidade


def endereco_do_atendimento(sessao, fornecedor, perfil):
    """O `EnderecoDoAtendimento` do Pet Móvel; `None` para o Pet Shop (o endereço
    dele é o do taxi dog, em `ida_e_volta`). Na área = `movel_cobre`, a mesma regra
    da busca, da grade e de `criar_reserva` (T-082)."""
    if fornecedor.tipo != Fornecedor.Tipo.MOVEL:
        return None
    area = area_do_movel(fornecedor)
    na_area, fora_da_area = [], []
    for endereco in _enderecos_do_tutor(perfil):
        if movel_cobre(area, endereco.regiao):
            na_area.append(endereco)
        else:
            fora_da_area.append(ForaDaAreaDoMovel(endereco, _regiao_fora_do_movel(area, endereco.regiao)))
    return EnderecoDoAtendimento(
        na_area=tuple(na_area),
        fora_da_area=tuple(fora_da_area),
        endereco=_marcado(sessao, fornecedor, na_area),
    )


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


# ─── Ida e volta do Pet Shop (T-011) ───
#
# A sessão guarda só o pedido (`taxi_dog`: bool) e, no `endereco` de sempre, onde
# buscar. Se o pet shop ainda oferece, se o endereço é do tutor e está na área, e
# quanto custa, é relido a cada `montar` — nada disso é confiado à sessão.


def guardar_taxi_dog(sessao, fornecedor, taxi_dog):
    """Guarda a opção do "Ida e volta". O horário escolhido NÃO cai aqui: com
    taxi dog a antecedência muda (§3.5.7), e quem chama relê a escolha contra a
    grade nova — ela cai só se o horário não vale mais."""
    estado = dict(_estado(sessao, fornecedor))
    estado["taxi_dog"] = bool(taxi_dog)
    sessao[_chave(fornecedor)] = estado


def ida_e_volta(sessao, fornecedor, perfil):
    """O `IdaEVolta` do Pet Shop que oferece taxi dog; `None` no Pet Móvel e em
    quem não oferece (*"não oferece"* não mostra nada)."""
    if fornecedor.tipo != Fornecedor.Tipo.FIXO:
        return None
    area = area_de_taxi_dog(fornecedor)
    if not area:
        return None
    na_area, fora_da_area = [], []
    for endereco in _enderecos_do_tutor(perfil):
        if taxi_dog_cobre(area, endereco.regiao):
            na_area.append(endereco)
        else:
            regiao = endereco.regiao
            fora_da_area.append(ForaDaArea(endereco, regiao if regiao and regiao.tipo == Regiao.Tipo.BAIRRO else None))
    marcado = _marcado(sessao, fornecedor, na_area)
    disponivel = bool(na_area) or not fora_da_area
    return IdaEVolta(
        valor_centavos=valor_do_taxi_dog(fornecedor),
        na_area=tuple(na_area),
        fora_da_area=tuple(fora_da_area),
        escolhido=disponivel and _estado(sessao, fornecedor).get("taxi_dog") is True,
        endereco=marcado,
    )


def montar(sessao, fornecedor, perfil):
    """O carrinho pronto para a tela: um `Bloco` por pet do tutor que está na
    sessão (na ordem de entrada), com a composição ou a recusa dela, e o "Ida e
    volta" do Pet Shop que oferece taxi dog. Recusa de regra de domínio
    (`ReservaInvalida`, ex.: condição não atendida) é conteúdo do bloco, nunca
    erro 500; qualquer outra exceção é bug e estoura."""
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
                nao_oferecidos=tuple(servicos_nao_oferecidos(fornecedor, pet)),
            )
        )

    no_carrinho = [bloco.pet.pk for bloco in blocos]
    pets_fora, pets_nao_atendidos = [], []
    for pet in perfil.pets.exclude(pk__in=no_carrinho).order_by("nome", "id"):
        (pets_fora if servicos_oferecidos(fornecedor, pet).exists() else pets_nao_atendidos).append(pet)
    return Carrinho(
        blocos=tuple(blocos),
        pets_fora=tuple(pets_fora),
        ida_e_volta=ida_e_volta(sessao, fornecedor, perfil),
        pets_nao_atendidos=tuple(pets_nao_atendidos),
        endereco_do_atendimento=endereco_do_atendimento(sessao, fornecedor, perfil),
    )
