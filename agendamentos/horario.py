"""A grade de horários do móvel para a tela (E3.5 C4, §17.2) — camada HTTP, não serviço.

Só LÊ o que já existe: `vagas_livres_movel` (vaga e van livres, sem lock) e
`janela_de_antecedencia` (a MESMA janela que `criar_reserva` confere — uma vaga
que o checkout recusaria não é horário, §4.18). Nenhuma regra de domínio nova
(§17.3): a van nunca sai daqui, o cliente não a vê (§3.5.5.4), e quem garante a
vaga de verdade é `criar_reserva`, sob lock, na C5.

⚠️ Duas pessoas podem clicar no mesmo horário (§10.6): por isso a escolha guardada
na sessão é reconferida contra a grade a CADA leitura (`escolha_vigente`), e não
confiada.
"""

import dataclasses
import datetime

from agendamentos.carrinho import Carrinho, escolha_guardada
from agendamentos.models import ParadaMovel
from agendamentos.services.parada_movel import vagas_livres_movel
from agendamentos.services.reserva import janela_de_antecedencia
from nucleo.tempo import fuso_parede
from pets.models import Pet


@dataclasses.dataclass(frozen=True, slots=True)
class Horario:
    """Uma parada reservável. `disponiveis` é quantos pets cabem NELA (vagas
    restantes e vans livres, o menor); `para_todos`, se cabem os `n_pets` com que
    a grade foi montada. Sem van, sem profissional."""

    parada: ParadaMovel
    inicio: datetime.datetime  # UTC (§4.3)
    disponiveis: int
    para_todos: bool


@dataclasses.dataclass(frozen=True, slots=True)
class Dia:
    data: datetime.date  # dia LOCAL
    horarios: tuple[Horario, ...]


@dataclasses.dataclass(frozen=True, slots=True)
class Selecao:
    """Uma escolha da sessão que ainda vale: o horário (lido agora) e os pets."""

    horario: Horario
    pets: tuple[Pet, ...]


def _do_dia(fornecedor, cidade, data, n_pets, primeiro, ultimo):
    return tuple(
        Horario(vaga.parada, vaga.inicio, vaga.disponiveis, vaga.disponiveis >= n_pets)
        for vaga in vagas_livres_movel(fornecedor, cidade, data)
        if primeiro <= vaga.inicio <= ultimo
    )


def grade(fornecedor, cidade, n_pets):
    """Os dias com horário reservável, em ordem, dentro de `janela_de_antecedencia()`.
    As datas candidatas são as que têm parada ativa na cidade (a mesma consulta de
    `busca._proxima_vaga`); parada lotada não está em `vagas_livres_movel` e dia
    sem horário não entra."""
    primeiro, ultimo = janela_de_antecedencia()
    fuso = fuso_parede()
    datas = (
        ParadaMovel.objects.filter(
            fornecedor=fornecedor,
            regiao=cidade,
            ativa=True,
            data__gte=primeiro.astimezone(fuso).date(),
            data__lte=ultimo.astimezone(fuso).date(),
        )
        .values_list("data", flat=True)
        .distinct()
        .order_by("data")
    )
    dias = []
    for data in datas:
        if horarios := _do_dia(fornecedor, cidade, data, n_pets, primeiro, ultimo):
            dias.append(Dia(data, horarios))
    return tuple(dias)


def horario_da_parada(fornecedor, cidade, parada, n_pets):
    """O `Horario` desta parada, lido agora — `None` se ela não está na grade
    (lotou, saiu da janela, é de outra cidade). O POST e a leitura da escolha
    passam por aqui: a tela e a escolha nunca discordam."""
    primeiro, ultimo = janela_de_antecedencia()
    horarios = _do_dia(fornecedor, cidade, parada.data, n_pets, primeiro, ultimo)
    return next((horario for horario in horarios if horario.parada.pk == parada.pk), None)


def escolha_vigente(sessao, fornecedor, carrinho: Carrinho, endereco, cidade):
    """A escolha guardada na sessão, SE ainda vale: foi feita para este endereço,
    a parada é DESTE fornecedor (§16.1), os pets continuam no carrinho do tutor e
    ainda cabem. `None` caso contrário — sem efeito colateral; quem chama decide
    se avisa e descarta."""
    guardada = escolha_guardada(sessao, fornecedor)
    if guardada is None or endereco is None or guardada.endereco_id != endereco.pk:
        return None
    do_carrinho = {bloco.pet.pk: bloco.pet for bloco in carrinho.blocos}
    if not set(guardada.pet_ids) <= do_carrinho.keys():
        return None
    parada = ParadaMovel.objects.filter(pk=guardada.parada_id, fornecedor=fornecedor).first()
    if parada is None:
        return None
    pets = tuple(pet for pk, pet in do_carrinho.items() if pk in guardada.pet_ids)
    horario = horario_da_parada(fornecedor, cidade, parada, len(pets))
    if horario is None or not horario.para_todos:
        return None
    return Selecao(horario=horario, pets=pets)
