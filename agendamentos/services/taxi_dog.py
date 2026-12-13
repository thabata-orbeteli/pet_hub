"""Taxi dog — as portas da viagem e da parada, a capacidade e a tentativa de
contato (T-029, T-030).

Sem HTTP (§4.1): a montagem das viagens (T-030), a tela do motorista (T-031) e
a busca não realizada (T-032) chamam daqui.

**A capacidade conta pets** (`multiplos-pets.md` §3.2): um tutor com três
cachorros ocupa três lugares. A parada é de um agendamento — um pet —, mas o
mesmo agendamento pode ter duas paradas na mesma viagem (a nova tentativa da
volta, `taxi-dog.html` X7). Por isso a conta é de agendamentos **distintos**,
nunca de paradas nem de endereços. Pet cancelado, expirado ou que não
compareceu não ocupa lugar (`multiplos-pets.md` §5: *"a viagem ocupa um lugar a
menos"*).

**Nada é bloqueado na composição** (§3.5.4.1, `architecture.md` §4.19): passar
da capacidade, do teto ou separar a volta é alerta, na montagem
(`services.montagem_taxi_dog`). O que estas portas recusam é o dado que mente —
o veículo de outro pet shop, o pet sem taxi dog, o pet que já saiu da agenda, o
pet de outro dia — e o motorista ou o veículo em dois lugares (quem recusa é o
banco, §10.2; aqui só vira mensagem).

As regras que leem outra linha pela FK moram aqui, não no `Model.clean()`
(`architecture.md` §4.1.1 — T-030, A77 (c)).
"""

import contextlib

from django.core.exceptions import ValidationError
from django.db import IntegrityError, OperationalError, transaction
from psycopg.errors import DeadlockDetected, ExclusionViolation

from agendamentos.models import Agendamento, StatusAgendamento
from agendamentos.models.taxi_dog import ParadaTaxiDog, ResultadoContato, TentativaContato, ViagemTaxiDog
from fornecedores.models import Fornecedor, Profissional
from nucleo.tempo import agora, fuso_parede

STATUS_FORA_DA_VIAGEM = [
    StatusAgendamento.CANCELADO,
    StatusAgendamento.EXPIRADO,
    StatusAgendamento.NAO_COMPARECEU,
]

# §10.2 — a mensagem de cada exclusion constraint, pelo nome (T-030, A77 (c)).
MENSAGEM_DA_SOBREPOSICAO = {
    "motorista_sem_sobreposicao": ("motorista", "Este motorista já está em outra viagem neste horário."),
    "veiculo_sem_sobreposicao": ("veiculo", "Este veículo já está em outra viagem neste horário."),
}
MENSAGEM_PARADA_COM_HISTORICO = "Este pet já teve chegada ou ligação registrada nesta viagem: a parada fica."
MENSAGEM_VIAGEM_COM_PARADA = "Tire os pets da viagem antes de desfazê-la."
MENSAGEM_MUDOU = "A viagem acabou de mudar. Confira a montagem de novo."
MENSAGEM_PET_SAIU_DA_AGENDA = "Este pet saiu da agenda (cancelado ou sem Pix). Não há o que ligar."


@contextlib.contextmanager
def traduzindo_sobreposicao():
    """O `ExclusionViolation` do motorista ou do veículo vira `ValidationError`
    com o campo e a mensagem; outra `IntegrityError` é bug e estoura."""
    try:
        yield
    except IntegrityError as erro:
        causa = erro.__cause__
        if isinstance(causa, ExclusionViolation):
            nome = getattr(causa.diag, "constraint_name", None)
            if nome in MENSAGEM_DA_SOBREPOSICAO:
                campo, mensagem = MENSAGEM_DA_SOBREPOSICAO[nome]
                raise ValidationError({campo: mensagem}) from erro
        raise
    except OperationalError as erro:  # §10.6 — a corrida vira mensagem, nunca 500
        if isinstance(erro.__cause__, DeadlockDetected):
            raise ValidationError(MENSAGEM_MUDOU) from erro
        raise


def _travar(queryset, pk):
    """`select_for_update` que devolve mensagem, não 500, quando a linha sumiu
    entre a tela e o clique (clique duplo, outra aba desfez) — §10.6."""
    try:
        return queryset.select_for_update(of=("self",)).get(pk=pk)
    except queryset.model.DoesNotExist:
        raise ValidationError(MENSAGEM_MUDOU) from None


def validar_viagem(viagem):
    """O que o banco não enxerga numa linha só: o veículo e o motorista são do
    MESMO fornecedor da viagem (isolamento, `docs/arch/seguranca-lgpd.md` §16.1),
    o motorista é quem DIRIGE (§3.2) e só Pet Shop tem taxi dog. Junta com o
    `full_clean` (a data é o dia da janela) e levanta tudo de uma vez."""
    erros = {}
    try:
        viagem.full_clean(validate_constraints=False)
    except ValidationError as erro:
        erros.update(erro.message_dict)
    if viagem.janela_inicio and viagem.janela_fim and viagem.janela_fim <= viagem.janela_inicio:
        erros["janela_fim"] = ["O fim da janela vem depois do início."]
    if viagem.fornecedor_id and viagem.fornecedor.tipo != Fornecedor.Tipo.FIXO:
        erros["fornecedor"] = ["Taxi dog é só do Pet Shop."]
    if viagem.veiculo_id and viagem.veiculo.fornecedor_id != viagem.fornecedor_id:
        erros["veiculo"] = ["O veículo é de outro pet shop."]
    if viagem.motorista_id:
        if viagem.motorista.fornecedor_id != viagem.fornecedor_id:
            erros["motorista"] = ["O motorista é de outro pet shop."]
        elif viagem.motorista.funcao != Profissional.Funcao.DIRIGE:
            erros["motorista"] = ["Só quem dirige pode ser motorista."]
    if erros:
        raise ValidationError(erros)


def validar_parada(parada):
    """O pet é de uma reserva COM taxi dog, do mesmo pet shop da viagem, do dia
    da viagem, e ainda está na agenda — pet cancelado, expirado ou que não
    compareceu não entra numa viagem (T-030, A77 (b))."""
    erros = {}
    try:
        parada.full_clean(validate_constraints=False)
    except ValidationError as erro:
        erros.update(erro.message_dict)
    if parada.viagem_id and parada.agendamento_id:
        agendamento, viagem = parada.agendamento, parada.viagem
        reserva = agendamento.reserva
        if reserva.fornecedor_id != viagem.fornecedor_id:
            erros["agendamento"] = ["O agendamento é de outro pet shop."]
        elif not reserva.taxi_dog:
            erros["agendamento"] = ["A reserva deste pet não tem taxi dog."]
        elif agendamento.status in STATUS_FORA_DA_VIAGEM:
            erros["agendamento"] = ["Este pet não está mais na agenda."]
        elif agendamento.inicio.astimezone(fuso_parede()).date() != viagem.data:
            erros["agendamento"] = ["O atendimento deste pet é em outro dia."]
    if erros:
        raise ValidationError(erros)


def criar_viagem(**campos):
    """A única porta de criação: `validar_viagem` confere o que o banco não vê
    numa linha só; a sobreposição de motorista ou veículo o banco recusa, e ela
    volta como mensagem (§10.2)."""
    viagem = ViagemTaxiDog(**campos)
    validar_viagem(viagem)
    with traduzindo_sobreposicao(), transaction.atomic():
        viagem.save()
    return viagem


def incluir_parada(viagem, agendamento, **campos):
    """Um pet na viagem — de uma reserva com taxi dog, do mesmo pet shop."""
    parada = ParadaTaxiDog(viagem=viagem, agendamento=agendamento, **campos)
    validar_parada(parada)
    parada.save()
    return parada


def trocar_motorista_e_veiculo(viagem, *, motorista, veiculo):
    """*"Trocar motorista ou veículo"* (decisão da Thábata, 11/12/2026): num passo só,
    sem desfazer a viagem nem tirar os pets. As travas do banco continuam rígidas
    (NOT DEFERRABLE, A77 (d)): se o motorista ou o veículo novo já está noutra viagem
    na mesma janela, volta a mensagem de sempre e nada muda. Trocar os dois ENTRE
    duas viagens sobrepostas (o João passa para a viagem do Paulo e vice-versa) é o
    G128."""
    with traduzindo_sobreposicao(), transaction.atomic():
        travada = _travar(ViagemTaxiDog.objects, viagem.pk)
        travada.motorista, travada.veiculo = motorista, veiculo
        validar_viagem(travada)
        travada.save(update_fields=["motorista", "veiculo", "atualizado_em"])
    return travada


MENSAGEM_PET_JA_NO_SENTIDO = {
    "IDA": "Este pet já está numa ida.",
    "VOLTA": "Este pet já está numa volta.",
}


def adicionar_pet(viagem, agendamento):
    """*"Adicionar pet"* da montagem (T-030): o pet entra no fim da rota, com a
    janela da viagem — a ida tem uma janela de busca só (`notificacoes.md` §5.5).
    Um pet está numa ida e numa volta só; a nova tentativa da volta (X7) é da tela
    do motorista (T-031), na mesma viagem. Travar a viagem serializa duas abas
    acrescentando ao mesmo tempo: a ordem não repete. Travar o agendamento, depois
    da viagem (§10.7), serializa o mesmo pet indo para duas idas em duas abas, e
    relê o status: o pet cancelado no meio do caminho não entra."""
    with traduzindo_sobreposicao(), transaction.atomic():
        travada = _travar(ViagemTaxiDog.objects, viagem.pk)
        pet = _travar(Agendamento.objects, agendamento.pk)
        if ParadaTaxiDog.objects.filter(
            agendamento=pet, viagem__sentido=travada.sentido, viagem__data=travada.data
        ).exists():
            raise ValidationError({"agendamento": MENSAGEM_PET_JA_NO_SENTIDO[travada.sentido]})
        ultima = travada.paradas.order_by("-ordem").values_list("ordem", flat=True).first() or 0
        return incluir_parada(
            travada,
            pet,
            ordem=ultima + 1,
            janela_inicio=travada.janela_inicio,
            janela_fim=travada.janela_fim,
        )


def tirar_parada(parada):
    """O dono tira o pet da viagem. Só a parada sem história: com chegada ou
    ligação registrada ela é prova (G63, `cancelamentos.md` §4.4) e fica."""
    with transaction.atomic():
        travada = _travar(ParadaTaxiDog.objects, parada.pk)
        if travada.chegada_real is not None or travada.tentativas_contato.exists():
            raise ValidationError(MENSAGEM_PARADA_COM_HISTORICO)
        travada.delete()


def desfazer_viagem(viagem):
    """Viagem desfeita é linha apagada (T-029), e só sem parada: o veículo e o
    motorista ficam livres para outra. A viagem cujos pets saíram da agenda
    (expirado, cancelado) se desfaz tirando os pets primeiro (A77 (b))."""
    with transaction.atomic():
        travada = _travar(ViagemTaxiDog.objects, viagem.pk)
        if travada.paradas.exists():
            raise ValidationError(MENSAGEM_VIAGEM_COM_PARADA)
        travada.delete()


def pets_na_viagem(viagem):
    """Quantos pets a viagem leva — agendamentos distintos, não paradas."""
    return (
        viagem.paradas.exclude(agendamento__status__in=STATUS_FORA_DA_VIAGEM)
        .values("agendamento_id")
        .distinct()
        .count()
    )


def lugares_livres(viagem):
    """Capacidade do veículo menos os pets. Negativo quer dizer que passou —
    o número que a montagem mostra (§4.20), sem arredondar para zero."""
    return viagem.veiculo.capacidade_pets - pets_na_viagem(viagem)


def registrar_tentativa_contato(parada, *, por=None):
    """O pet shop ligou para o tutor — a prova nasce no toque em *"Ligar"*,
    com o horário do servidor, nunca um horário digitado (G63). Trava a parada e
    relê o pet: o *"Fechar o dia"* trava a mesma parada antes de decidir se ela
    segura a reserva (T-035, §10.9), e o pet que ele cancelou não ganha prova."""
    with transaction.atomic():
        travada = _travar(ParadaTaxiDog.objects, parada.pk)
        # Releitura numa consulta NOVA, depois da trava: um JOIN na própria trava
        # viria do retrato de antes da espera, com o pet ainda AGENDADO (§10.7).
        status = Agendamento.objects.filter(pk=travada.agendamento_id).values_list("status", flat=True).get()
        if status in (StatusAgendamento.CANCELADO, StatusAgendamento.EXPIRADO):
            raise ValidationError(MENSAGEM_PET_SAIU_DA_AGENDA)
        return TentativaContato.objects.create(parada=travada, ligou_em=agora(), registrada_por=por)


def responder_tentativa_contato(tentativa, resultado):
    """A resposta à *"Conseguiu falar?"*, com o horário dela. Uma vez só: a
    prova não é reescrita — ligar de novo é outra tentativa."""
    if resultado not in ResultadoContato.values:
        raise ValidationError({"resultado": "Resposta desconhecida."})
    with transaction.atomic():
        travada = TentativaContato.objects.select_for_update().get(pk=tentativa.pk)
        if travada.resultado is not None:
            raise ValidationError({"resultado": "Esta ligação já tem resposta."})
        travada.resultado = resultado
        travada.resultado_em = agora()
        travada.save(update_fields=["resultado", "resultado_em", "atualizado_em"])
    return travada
