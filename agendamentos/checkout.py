"""O checkout (E3.5 C5, T-013) — camada HTTP, como `carrinho.py` e `horario.py`.

Monta o que o *confirmar* mostra e o que o `POST` manda a `criar_reserva`, sem
regra de domínio nova (§17.3): a composição é `compor_atendimento`, a regra B é
`cabe_na_vaga`, e quem garante vaga, recurso e preço sob lock é `criar_reserva`.

⚠️ **A prévia compõe na data do ATENDIMENTO, nunca hoje** (R4, A7): o carrinho
compõe em `hoje_parede()` para a tela de serviços, mas um pet que vira `IDOSO`
antes do dia reservado ganha minutos (ou é recusado) — e é na data do
atendimento que `criar_reserva` vai compor. O confirmar mostra o mesmo número que
vai ser gravado (§4.18), ou o motivo da recusa, antes do toque em "Confirmar".

**O preço que o tutor viu é conferido** (G103 (a), 09/12/2026): o formulário leva
a `conferencia` da prévia, e o `POST` só aceita a reserva cujo valor gravado é
exatamente o que estava na tela. Mudou no meio do caminho → nada é criado e o
confirmar volta com o valor novo. A sessão nunca é fonte de preço.
"""

import dataclasses
import datetime

from agendamentos.horario import servicos_do_bloco
from agendamentos.models import STATUS_ATIVOS
from agendamentos.services.reserva import ItemFixo, ItemMovel, cabe_na_vaga
from catalogo.services import Composicao, compor_atendimento
from fornecedores.models import Fornecedor
from nucleo.parametros import parametro
from nucleo.services import ReservaInvalida
from nucleo.tempo import agora, fuso_parede
from pets.models import Pet

# A única forma de pagamento ativa no MVP (`docs/arch/modelagem-dados.md` §3.6.5): o
# Pix direto ao pet shop. Cartão, Apple Pay e Google Pay aparecem desativados, com
# "Em breve", e não submetem — o `POST` com qualquer outro valor é recusado.
PAGAMENTO_PIX = "PIX"
PAGAMENTOS_EM_BREVE = (("CARTAO", "Cartão de crédito"), ("APPLE_PAY", "Apple Pay"), ("GOOGLE_PAY", "Google Pay"))

MENSAGEM_PRECO_MUDOU = "O preço mudou desde que você abriu esta tela. Confira o novo total e confirme de novo."
# `marca-identidade.md` §6.2 — a corrida perdida (`concorrencia-agenda.md` §10.6).
MENSAGEM_HORARIO_OCUPADO = "Esse horário acabou de ser ocupado. Escolha outro."


@dataclasses.dataclass(frozen=True, slots=True)
class LinhaDoPet:
    pet: Pet
    composicao: Composicao


@dataclasses.dataclass(frozen=True, slots=True)
class Previa:
    """O que o confirmar mostra: os pets DESTA reserva com o preço composto na data
    do atendimento, os pets do carrinho que ficam fora dela (`[Só X]`, §17.10 e)
    e o taxi dog, uma vez por reserva (§3.5.4). `recusa`: a composição na data foi
    recusada — a tela diz por quê e não oferece o botão."""

    linhas: tuple[LinhaDoPet, ...]
    fora: tuple[Pet, ...]
    taxi_dog_valor_centavos: int | None
    recusa: str | None = None

    @property
    def pets(self):
        return tuple(linha.pet for linha in self.linhas)

    @property
    def total_centavos(self):
        """Só os pets da reserva, mais o taxi dog; o pet de fora não soma (§17.10 e)."""
        return sum(linha.composicao.preco_centavos for linha in self.linhas) + (self.taxi_dog_valor_centavos or 0)

    @property
    def conferencia(self):
        """O preço que o tutor viu, num texto só — o mesmo formato de
        `conferencia_da_reserva`."""
        return _conferencia(
            [(linha.pet.uuid, linha.composicao.preco_centavos) for linha in self.linhas], self.taxi_dog_valor_centavos
        )


def _conferencia(valores, taxi_dog_valor_centavos):
    """`"<uuid>:12000;<uuid>:9000|taxi:4000"` — os pets por `uuid` (a ordem não conta) e
    o taxi dog (`-` sem taxi dog). Comparar texto com texto pega qualquer item que
    mudou, inclusive dois que mudaram em sentidos opostos e mantiveram o total."""
    pets = ";".join(f"{uuid}:{valor}" for uuid, valor in sorted(valores, key=lambda par: str(par[0])))
    taxi = "-" if taxi_dog_valor_centavos is None else str(taxi_dog_valor_centavos)
    return f"{pets}|taxi:{taxi}"


def precos_dos_pets(conferencia):
    """A parte dos pets de uma `conferencia`, sem o taxi dog. Quando o taxi dog sai (T-087),
    ele tem aviso próprio; o preço de serviço que mudou junto também precisa ser dito, senão
    a conta do tutor não fecha (§4.20)."""
    return conferencia.rpartition("|taxi:")[0]


def conferencia_da_reserva(reserva):
    """A `conferencia` do que `criar_reserva` GRAVOU — o snapshot, não uma releitura
    do catálogo (§3.6.1)."""
    agendamentos = reserva.agendamentos.select_related("pet")
    taxi = reserva.taxi_dog_valor_centavos if reserva.taxi_dog else None
    return _conferencia([(a.pet.uuid, a.valor_centavos) for a in agendamentos], taxi)


def e_o_mesmo_pedido(reserva, vista, previa, pedidos, endereco, volta_dos_pets):
    """A `reserva` que já existe é ESTE pedido, repetido (o segundo toque em
    "Confirmar")? Mesmos pets, preços e taxi dog (`vista`), e de cada pet o mesmo
    início, os mesmos serviços e a mesma observação, no mesmo endereço e com a mesma
    volta (P5). E ela tem de estar inteira: um pet cancelado depois prova que não é o
    toque repetido, e sim o tutor marcando de novo. Qualquer diferença é pedido novo: tratá-lo como repetição apagaria do carrinho, sem aviso,
    o que nunca foi agendado (G110 (d); `concorrencia-agenda.md` §10.5, *"nunca
    agendar metade em silêncio"*)."""
    if conferencia_da_reserva(reserva) != vista:
        return False
    # A volta só vale com taxi dog e 2+ pets NESTA reserva (`reserva._volta_dos_pets`);
    # o carrinho pode ter mais pets que ela (*"Só o Thor"*).
    if reserva.taxi_dog and len(pedidos) > 1 and reserva.volta_dos_pets != volta_dos_pets:
        return False
    agendamentos = list(reserva.agendamentos.prefetch_related("itens"))
    if any(a.status not in STATUS_ATIVOS for a in agendamentos):
        return False
    onde = ("cep", "logradouro", "numero", "complemento")
    if [getattr(reserva, f"endereco_{campo}") for campo in onde] != [getattr(endereco, campo, None) for campo in onde]:
        return False
    composicoes = {linha.pet.pk: linha.composicao for linha in previa.linhas}
    pedido_agora = {
        p.bloco.pet.pk: (
            p.inicio,
            {linha.servico_id for linha in composicoes[p.bloco.pet.pk].linhas},
            p.bloco.observacao.strip(),
        )
        for p in pedidos
    }
    gravado = {
        a.pet_id: (a.inicio, {item.servico_id for item in a.itens.all()}, a.observacao_atendimento)
        for a in agendamentos
    }
    return gravado == pedido_agora


@dataclasses.dataclass(frozen=True, slots=True)
class Pedido:
    """Um pet da reserva como o `POST` vai mandar: o bloco do carrinho (serviços e
    observação) e onde ele entra — a parada (móvel) ou o passo do plano (fixo)."""

    bloco: object  # carrinho.Bloco
    inicio: datetime.datetime  # UTC
    parada: object = None  # ParadaMovel — móvel
    profissional: object = None  # Profissional do plano — fixo; nunca aparece ao tutor (§3.5.6)


def pedidos_do_movel(carrinho, selecao):
    blocos = {bloco.pet.pk: bloco for bloco in carrinho.blocos}
    return [
        Pedido(bloco=blocos[pet.pk], inicio=selecao.horario.inicio, parada=selecao.horario.parada)
        for pet in selecao.pets
    ]


def pedidos_do_fixo(carrinho, selecao):
    blocos = {bloco.pet.pk: bloco for bloco in carrinho.blocos}
    return [
        Pedido(bloco=blocos[passo.pet.pk], inicio=passo.inicio, profissional=passo.profissional)
        for passo in selecao.passos
    ]


def previa(fornecedor, carrinho, pedidos):
    """A `Previa` dos `pedidos`, compostos na data LOCAL do início de cada um (R4).
    Recusa de domínio (`ReservaInvalida`) e a regra B do móvel na data viram
    `recusa`, nunca 500 — o texto é o mesmo que `criar_reserva` daria."""
    fuso = fuso_parede()
    reservados = {pedido.bloco.pet.pk for pedido in pedidos}
    fora = tuple(bloco.pet for bloco in carrinho.blocos if bloco.pet.pk not in reservados)
    taxi = carrinho.ida_e_volta.valor_centavos if carrinho.taxi_dog else None
    linhas, recusa = [], None
    for pedido in pedidos:
        pet = pedido.bloco.pet
        try:
            composicao = compor_atendimento(
                fornecedor, pet, servicos_do_bloco(pedido.bloco), pedido.inicio.astimezone(fuso).date()
            )
        except ReservaInvalida as erro:
            recusa = str(erro)
            break
        if fornecedor.tipo == Fornecedor.Tipo.MOVEL and not cabe_na_vaga(fornecedor, composicao.duracao_minutos):
            recusa = (
                f"O serviço de {pet.nome} leva {composicao.duracao_minutos} min e a vaga desse pet móvel "
                f"é de {fornecedor.duracao_vaga_minutos} min."
            )
            break
        linhas.append(LinhaDoPet(pet=pet, composicao=composicao))
    if recusa is not None:
        return Previa(linhas=(), fora=fora, taxi_dog_valor_centavos=taxi, recusa=recusa)
    return Previa(linhas=tuple(linhas), fora=fora, taxi_dog_valor_centavos=taxi)


def itens_da_reserva(fornecedor, pedidos):
    """Os `ItemFixo`/`ItemMovel` de `criar_reserva`, um por pet, com os serviços e a
    observação do carrinho. Nenhum preço nem duração: `criar_reserva` compõe (§3.4.3)."""
    itens = []
    for pedido in pedidos:
        bloco = pedido.bloco
        servicos = servicos_do_bloco(bloco)
        if fornecedor.tipo == Fornecedor.Tipo.MOVEL:
            itens.append(ItemMovel(pet=bloco.pet, parada=pedido.parada, servicos=servicos, observacao=bloco.observacao))
        else:
            itens.append(
                ItemFixo(
                    pet=bloco.pet,
                    inicio=pedido.inicio,
                    servicos=servicos,
                    profissional=pedido.profissional,
                    observacao=bloco.observacao,
                )
            )
    return itens


def prazo_sem_custo(pedidos):
    """*"Cancelamento sem custo até …"* do confirmar: o primeiro início menos
    `CANCELAMENTO_SEM_CUSTO_HORAS`, a mesma conta de Meus agendamentos
    (`minhas_reservas.prazo_sem_custo`, contra o combinado — §4.17). `None` quando o
    prazo já passou: a tela não promete o que não vale (§4.18)."""
    prazo = min(p.inicio for p in pedidos) - datetime.timedelta(hours=parametro("CANCELAMENTO_SEM_CUSTO_HORAS"))
    return prazo if prazo > agora() else None
