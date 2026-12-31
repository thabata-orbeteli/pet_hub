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

**O motorista que também atende** (G134, T-091): a mesma pessoa pode dar banho e
dirigir, mas não no mesmo horário. A trava é do banco (o trigger
`motorista_sem_banho_no_horario`, §10.2); antes dela, `_conferir_motorista_livre`
trava a pessoa e diz qual banho está no caminho, com o horário — a mensagem que o
dono consegue resolver. A pessoa vem ANTES da viagem na ordem de lock, como no
fechar o dia (`Profissional` → `ViagemTaxiDog`, §10.9).

As regras que leem outra linha pela FK moram aqui, não no `Model.clean()`
(`architecture.md` §4.1.1 — T-030, A77 (c)).
"""

import contextlib
import logging

from django.core.exceptions import ValidationError
from django.db import IntegrityError, OperationalError, connection, transaction
from django.db.models import Exists, OuterRef
from psycopg.errors import DeadlockDetected, ExclusionViolation

from agendamentos.models import STATUS_ATIVOS, Agendamento, StatusAgendamento
from agendamentos.models.taxi_dog import ParadaTaxiDog, ResultadoContato, SentidoViagem, TentativaContato, ViagemTaxiDog
from fornecedores.models import Fornecedor, Profissional
from nucleo.tempo import agora, fuso_parede, hora_parede

logger = logging.getLogger(__name__)

STATUS_FORA_DA_VIAGEM = [
    StatusAgendamento.CANCELADO,
    StatusAgendamento.EXPIRADO,
    StatusAgendamento.NAO_COMPARECEU,
]

# §10.2 — a mensagem de cada exclusion constraint, pelo nome (T-030, A77 (c)).
MENSAGEM_DA_SOBREPOSICAO = {
    "motorista_sem_sobreposicao": ("motorista", "Este motorista já está em outra viagem neste horário."),
    "veiculo_sem_sobreposicao": ("veiculo", "Este veículo já está em outra viagem neste horário."),
    # G134 — o trigger do banco; a mensagem com o horário vem antes, do serviço.
    "motorista_sem_banho_no_horario": ("motorista", "Este motorista tem banho marcado neste horário."),
}
MENSAGEM_PARADA_COM_HISTORICO = "Este pet já teve chegada ou ligação registrada nesta viagem: a parada fica."
MENSAGEM_VIAGEM_COM_PARADA = "Tire os pets da viagem antes de desfazê-la."
MENSAGEM_FALTA_CONFIRMAR = (
    "Falta confirmar que {nomes} no carro. Confirme na tela do motorista (ele, ou você) para poder desfazer a viagem."
)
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
        elif not viagem.motorista.dirige:
            erros["motorista"] = ["Só quem dirige pode ser motorista."]
        elif not viagem.motorista.ativo:
            erros["motorista"] = ["Esta pessoa não está mais na equipe."]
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
        elif not reserva.taxi_dog_vale:  # G132 (b): remarcou sem taxi dog
            erros["agendamento"] = ["O tutor remarcou sem taxi dog: ele leva o pet à loja."]
        elif agendamento.status in STATUS_FORA_DA_VIAGEM:
            erros["agendamento"] = ["Este pet não está mais na agenda."]
        elif agendamento.inicio.astimezone(fuso_parede()).date() != viagem.data:
            erros["agendamento"] = ["O atendimento deste pet é em outro dia."]
    if erros:
        raise ValidationError(erros)


def mensagem_banho_no_caminho(nome, banho):
    """`marca-identidade.md` §7.5, no molde de *"Van em dois lugares"*: quem, o
    horário que colide e as duas saídas."""
    return (
        f"{nome} tem banho marcado das {hora_parede(banho.inicio)} às {hora_parede(banho.fim)}. "
        "Escolha outro motorista, ou passe o banho para outra pessoa na agenda do dia."
    )


def _travar_motorista(pk):
    """`FOR UPDATE` no motorista e a linha RELIDA sob a trava: é ela que
    `validar_viagem` confere (dirige, ativo, do pet shop). Conferir a instância
    que a tela leu deixaria passar quem o Admin acabou de desativar ou tirar de
    "dirige" — `conferir_mudanca_de_funcao` trava a mesma linha (§10.7)."""
    try:
        return Profissional.objects.select_for_update().get(pk=pk)
    except Profissional.DoesNotExist:
        raise ValidationError(MENSAGEM_MUDOU) from None


def _conferir_motorista_livre(viagem):
    """G134 — com o motorista já travado (`_travar_motorista`), recusa se ele tem
    banho ativo que se sobrepõe à janela, com o horário na mensagem. Sob a trava,
    a reserva que chegar depois espera e o trigger dela enxerga esta viagem; a
    que chegou antes, esta consulta enxerga."""
    banho = (
        Agendamento.objects.filter(
            profissional_id=viagem.motorista_id,
            status__in=STATUS_ATIVOS,
            inicio__lt=viagem.janela_fim,
            fim__gt=viagem.janela_inicio,
        )
        .order_by("inicio", "id")
        .first()
    )
    if banho is not None:
        raise ValidationError({"motorista": mensagem_banho_no_caminho(viagem.motorista.nome, banho)})


def _travar_fornecedor_para_inserir(fornecedor_id):
    """`FOR KEY SHARE` no Fornecedor, ANTES de travar o motorista — o lock que a
    FK da viagem pegaria só no COMMIT (ela é `DEFERRABLE INITIALLY DEFERRED`),
    fora da ordem: o fechar o dia segura o Fornecedor (`FOR UPDATE`) e espera os
    profissionais; a viagem, segurando o motorista, esperaria o Fornecedor —
    deadlock. Pego aqui, no topo, é a mesma ordem da reserva (§10.9: *"Toda
    constraint imediata na criação"*). O Django não tem `FOR KEY SHARE`: SQL."""
    with connection.cursor() as cursor:
        cursor.execute("SET CONSTRAINTS ALL IMMEDIATE")
        cursor.execute("SELECT 1 FROM fornecedores_fornecedor WHERE id = %s FOR KEY SHARE", [fornecedor_id])


def criar_viagem(**campos):
    """A única porta de criação: `validar_viagem` confere o que o banco não vê
    numa linha só; a sobreposição de motorista ou veículo o banco recusa, e ela
    volta como mensagem (§10.2). O motorista que tem banho na janela é recusado
    antes, com o horário (G134).

    Ordem de lock (§10.9): `Fornecedor` (KEY SHARE) → `Profissional` (o motorista)
    → o INSERT da viagem — a ordem do fechar o dia."""
    viagem = ViagemTaxiDog(**campos)
    validar_viagem(viagem)  # sem trava: a resposta rápida para o formulário
    with traduzindo_sobreposicao(), transaction.atomic():
        _travar_fornecedor_para_inserir(viagem.fornecedor_id)
        viagem.motorista = _travar_motorista(viagem.motorista_id)
        validar_viagem(viagem)  # de novo, sobre a linha travada
        _conferir_motorista_livre(viagem)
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
    G128. O motorista novo que tem banho na janela é recusado (G134) — e é travado
    ANTES da viagem, na ordem do fechar o dia (`Profissional` → `ViagemTaxiDog`,
    §10.9); a janela é lida de novo sob a trava da viagem e conferida outra vez
    pelo trigger do banco."""
    with traduzindo_sobreposicao(), transaction.atomic():
        novo = _travar_motorista(motorista.pk)
        travada = _travar(ViagemTaxiDog.objects, viagem.pk)
        travada.motorista, travada.veiculo = novo, veiculo
        validar_viagem(travada)  # sobre a linha travada do motorista (§10.7)
        _conferir_motorista_livre(travada)
        travada.save(update_fields=["motorista", "veiculo", "atualizado_em"])
    return travada


MENSAGEM_PET_JA_NO_SENTIDO = {
    "IDA": "Este pet já está numa ida.",
    "VOLTA": "Este pet já está numa volta.",
}


def voltou_para_a_loja(paradas_do_pet):
    """As paradas de UM pet numa volta: sem ninguém em casa na primeira e na nova
    tentativa — uma só por volta (`modelagem-dados.md` §3.5.4)."""
    return sum(p.ninguem_em_casa_em is not None for p in paradas_do_pet) > 1


def adicionar_pet(viagem, agendamento):
    """*"Adicionar pet"* da montagem (T-030): o pet entra no fim da rota, com a
    janela da viagem — a ida tem uma janela de busca só (`notificacoes.md` §5.5).
    Um pet está numa ida e numa volta só; a nova tentativa da volta (X7) é do
    *"Ninguém em casa"* do motorista (T-096, `motorista_taxi_dog.marcar_ninguem_em_casa`), na mesma viagem.
    A parada marcada *"Ninguém em casa"* acabou e não conta: o pet que voltou para a
    loja entra em outra volta do dia (decisão da Thábata, 24/12/2026) — na mesma, só se a
    nova tentativa foi tirada (`voltou_para_a_loja`). Travar a viagem serializa duas abas
    acrescentando ao mesmo tempo: a ordem não repete. Travar o agendamento, depois
    da viagem (§10.7), serializa o mesmo pet indo para duas idas em duas abas, e
    relê o status: o pet cancelado no meio do caminho não entra."""
    with traduzindo_sobreposicao(), transaction.atomic():
        travada = _travar(ViagemTaxiDog.objects, viagem.pk)
        pet = _travar(Agendamento.objects, agendamento.pk)
        if ParadaTaxiDog.objects.filter(
            agendamento=pet,
            viagem__sentido=travada.sentido,
            viagem__data=travada.data,
            ninguem_em_casa_em__isnull=True,
        ).exists():
            raise ValidationError({"agendamento": MENSAGEM_PET_JA_NO_SENTIDO[travada.sentido]})
        if voltou_para_a_loja(travada.paradas.filter(agendamento=pet)):
            raise ValidationError(
                {"agendamento": "O motorista já tentou duas vezes nesta volta. Coloque o pet em outra."}
            )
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


def falta_confirmar(nomes):
    """Por que a volta não se desfaz, e a saída: `nomes` são os pets que mudaram de volta."""
    if len(nomes) == 1:
        return MENSAGEM_FALTA_CONFIRMAR.format(nomes=f"{nomes[0]} não está")
    return MENSAGEM_FALTA_CONFIRMAR.format(nomes=", ".join(nomes[:-1]) + f" e {nomes[-1]} não estão")


def _esperando(viagem):
    """Os pets que saíram desta volta e o motorista ainda não confirmou (G159 (m))."""
    from agendamentos.services.motorista_taxi_dog import esperando_na_viagem  # ele importa este módulo

    return esperando_na_viagem(viagem)


def desfazer_viagem(viagem):
    """Viagem desfeita é linha apagada (T-029), e só sem parada: o veículo e o
    motorista ficam livres para outra. A viagem cujos pets saíram da agenda
    (expirado, cancelado) se desfaz tirando os pets primeiro (A77 (b)). Com pet que
    mudou de volta por confirmar, também não: o alerta do motorista sumiria com ela, e o
    pet pode estar no carro. A parada é conferida antes do alerta: o *"Tirar"* apaga uma e
    grava o outro no mesmo commit."""
    with transaction.atomic():
        travada = _travar(ViagemTaxiDog.objects, viagem.pk)
        if travada.paradas.exists():
            raise ValidationError(MENSAGEM_VIAGEM_COM_PARADA)
        if esperando := _esperando(travada):
            raise ValidationError(falta_confirmar([m.pet for m in esperando]))
        travada.delete()


def tirar_das_viagens(agendamentos, *, depois_de, prova_esperada=False):
    """Os pets que acabaram de sair da agenda saem das viagens do taxi dog — senão o
    motorista iria buscar um pet que não vem (§4.23). Para quem cancela por cima da
    viagem montada: o *"Fechar o dia"* (T-035) e o pet que faleceu (T-063, A93).

    Chamada DEPOIS do commit de quem cancelou, cada passo na sua transação e sem
    desfazer o cancelamento: a parada sem história sai (`tirar_parada`), e a viagem que
    ficou vazia é desfeita. A parada com história (chegada ou ligação, G63) é prova e
    fica — a falha vai ao log como erro, para o pet shop tirá-la à mão. `depois_de`
    diz no log quem cancelou: *"do fechamento"*, *"do falecimento"*.

    Da volta de hoje o pet pode já estar no carro: sair dela grava o mesmo evento do
    *"Tirar"*, e com ele o alerta do motorista, que segura a viagem. A volta de onde o pet
    já tinha sido tirado, e que só esperava a confirmação dele, também se desfaz aqui —
    sempre pela mesma régua: só se o sistema sabe que ele não está no carro
    (`motorista_taxi_dog._podem_estar_no_carro`, G159 (p)).

    `prova_esperada`: quem sai depois de uma busca não realizada (T-096: *"Problema
    nosso"*, *"Remarcar sem taxi dog"*) TEM a parada com história — é a prova da busca,
    e fica sem ir ao log como erro."""
    from agendamentos.services.motorista_taxi_dog import registrar_saida_da_volta, voltas_que_esperavam

    viagens, paradas = set(), []
    try:
        paradas = list(
            ParadaTaxiDog.objects.filter(agendamento__in=agendamentos).select_related("viagem", "agendamento__reserva")
        )
    except Exception:
        logger.exception("Procurar as paradas do taxi dog falhou depois %s.", depois_de)
    for parada in paradas:
        viagens.add(parada.viagem)
        # O taxi dog encerrado (G132 (b)): a parada com história é a da busca que falhou.
        esperada = prova_esperada or parada.agendamento.reserva.taxi_dog_encerrado_em is not None
        if esperada and (parada.chegada_real is not None or parada.tentativas_contato.exists()):
            continue
        try:
            with transaction.atomic():
                tirar_parada(parada)
                registrar_saida_da_volta(None, parada)
        except Exception:
            logger.exception("Tirar o pet da viagem falhou depois %s (parada %s).", depois_de, parada.pk)
    try:
        viagens.update(voltas_que_esperavam(agendamentos))
    except Exception:
        logger.exception("Procurar as voltas à espera falhou depois %s.", depois_de)
    for viagem in viagens:
        try:
            # Com alerta por confirmar ela fica, sem ser erro: o dono a desfaz depois.
            if not viagem.paradas.exists() and not _esperando(viagem):
                desfazer_viagem(viagem)
        except Exception:
            logger.exception("Desfazer a viagem vazia falhou depois %s (viagem %s).", depois_de, viagem.pk)


def em_outra_volta(prefixo=""):
    """Condição: há uma parada mais nova do mesmo pet em OUTRA volta do dia. O dono o pôs
    lá depois do *"Ninguém em casa"* daqui, e a parada daqui fica só como prova.
    `prefixo`: o caminho até a parada (`"paradas__"` a partir da viagem)."""
    da_viagem = "" if prefixo else "viagem__"
    return Exists(
        ParadaTaxiDog.objects.filter(
            agendamento=OuterRef(f"{prefixo}agendamento"),
            viagem__sentido=SentidoViagem.VOLTA,
            viagem__data=OuterRef(f"{da_viagem}data"),
            pk__gt=OuterRef(f"{prefixo}pk"),
        ).exclude(viagem=OuterRef(f"{da_viagem}pk"))
    )


def pets_na_viagem(viagem):
    """Quantos pets a viagem leva — agendamentos distintos, não paradas. A mesma conta da
    montagem e da agenda do dia: o que mudou de volta segura o lugar na antiga até o
    motorista confirmar que ele não está no carro."""
    de_pe = (
        viagem.paradas.exclude(agendamento__status__in=STATUS_FORA_DA_VIAGEM)
        .exclude(agendamento__reserva__taxi_dog_encerrado_em__isnull=False)  # G132 (b)
        .exclude(em_outra_volta(), ninguem_em_casa_em__isnull=False)
        .values("agendamento_id")
        .distinct()
        .count()
    )
    return de_pe + len(_esperando(viagem))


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
