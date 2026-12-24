"""T-063 — pet que faleceu.

`docs/arch/modelagem-dados.md` §3.3, §3.7.4 · `cancelamentos.md` §3 (exceção 2) ·
`multiplos-pets.md` §3.5.1 · `docs/mocks/conta-tutor.html` 16–21 · `marca-identidade.md` §6.9.

O "Pronto quando":
- marcar cancela as reservas futuras desse pet sem retenção, e as de outro pet da
  mesma reserva seguem (controle);
- −4h cancela sem retenção; desfazer não recria reserva;
- o pet não aparece para agendar; o histórico continua; o motor não gera mensagem para ele;
- origem `CLIENTE` e `dados["motivo"] = "PET_FALECEU"`.

Relógio da fixture `relogio`: quarta, 16/09/2026, 9h de parede.
"""

import datetime
import re
import uuid
from html import unescape
from types import SimpleNamespace

import pytest
from django.contrib import admin
from django.contrib.auth import get_user_model
from django.db import transaction
from django.test import RequestFactory
from django.urls import reverse

from agendamentos.models import (
    Agendamento,
    AgendamentoEvento,
    AtorTipo,
    Origem,
    Reserva,
    StatusAgendamento,
    TipoEvento,
)
from agendamentos.services.pet_que_faleceu import (
    MENSAGEM_MUDOU,
    MOTIVO_PET_FALECEU,
    FalecimentoInvalido,
    desfazer_falecimento,
    informar_falecimento,
    isento_de_retencao,
    reservas_afetadas,
)
from agendamentos.services.reserva import ReservaInvalida, _travar_pets
from notificacoes.models import MensagemEnviada
from notificacoes.services import varrer
from nucleo.tempo import instante_local
from pets.models import Pet, Raca, Sexo
from pets.services import criar_pet
from tests.apoio_agenda import AGORA, HOJE, corrida, criar_agendamento

H = datetime.time
DIA = datetime.date(2026, 9, 21)  # segunda — a parada e o horário de sempre da `agenda`


def local(dia, hora, minuto=0):
    return instante_local(dia, H(hora, minuto))


def _texto(html):
    return re.sub(r"\s+", " ", unescape(re.sub(r"<[^>]+>", " ", html))).strip()


@pytest.fixture
def casa(agenda, relogio):
    """O Thor (macho, sem sexo na fixture → informado aqui) e a Lulu (fêmea), do mesmo
    tutor, juntos numa reserva do Pet Shop com taxi dog e o Pix confirmado; o Thor
    também tem uma reserva sozinho, aguardando o Pix, no outro pet shop."""
    Pet.objects.filter(pk=agenda.pet.pk).update(sexo=Sexo.MACHO)
    agenda.pet.refresh_from_db()
    lulu = criar_pet(
        cliente=agenda.cliente,
        nome="Lulu",
        especie="CAO",
        raca=Raca.objects.get(nome="Shih Tzu", especie="CAO"),
        peso_kg="4.00",
        data_nascimento=datetime.date(2021, 1, 1),
        sexo=Sexo.FEMEA,
    )
    Reserva.objects.filter(pk=agenda.reserva_a_fixo.pk).update(taxi_dog=True, taxi_dog_valor_centavos=3000)
    agenda.reserva_a_fixo.refresh_from_db()
    thor = criar_agendamento(
        agenda,
        local(DIA, 11),
        local(DIA, 12),
        profissional=agenda.profissional_a,
        status=StatusAgendamento.AGENDADO,
        valor_centavos=12000,
    )
    da_lulu = criar_agendamento(
        agenda,
        local(DIA, 11),
        local(DIA, 12),
        pet=lulu,
        profissional=agenda.profissional_a2,
        status=StatusAgendamento.AGENDADO,
        valor_centavos=23000,
    )
    sozinho = criar_agendamento(
        agenda,
        local(DIA + datetime.timedelta(days=1), 9),
        local(DIA + datetime.timedelta(days=1), 10),
        reserva=agenda.reserva_b_fixo,
        profissional=agenda.profissional_b,
        status=StatusAgendamento.AGUARDANDO_PAGAMENTO,
    )
    return SimpleNamespace(agenda=agenda, thor=agenda.pet, lulu=lulu, ag_thor=thor, ag_lulu=da_lulu, sozinho=sozinho)


def _status(*agendamentos):
    return [Agendamento.objects.get(pk=a.pk).status for a in agendamentos]


def _cancelamento(agendamento):
    return AgendamentoEvento.objects.get(
        agendamento=agendamento, tipo=TipoEvento.TRANSICAO, para_status=StatusAgendamento.CANCELADO
    )


# ═══════════════════════ O serviço ═══════════════════════


@pytest.mark.django_db
def test_marcar_cancela_as_reservas_futuras_do_pet_e_o_outro_pet_segue(casa):
    canceladas = informar_falecimento(casa.thor, ator_user=casa.agenda.cliente.user)

    assert len(canceladas) == 2
    assert _status(casa.ag_thor, casa.sozinho) == [StatusAgendamento.CANCELADO] * 2
    assert _status(casa.ag_lulu) == [StatusAgendamento.AGENDADO]  # controle: a Lulu vai
    casa.thor.refresh_from_db()
    assert casa.thor.falecido_em == AGORA
    evento = _cancelamento(casa.ag_thor)
    assert (evento.origem, evento.ator_tipo, evento.motivo) == (Origem.CLIENTE, AtorTipo.CLIENTE, None)
    assert evento.dados["motivo"] == MOTIVO_PET_FALECEU
    assert isento_de_retencao(evento)


@pytest.mark.django_db
def test_com_menos_de_4h_tambem_nao_retem(casa):
    """A exceção vale qualquer que seja a antecedência — a antecedência fica gravada
    (é informação), e a isenção vem do motivo."""
    perto = criar_agendamento(
        casa.agenda,
        local(HOJE, 11),
        local(HOJE, 12),
        reserva=Reserva.objects.create(fornecedor=casa.agenda.fornecedor_a_fixo, cliente=casa.agenda.cliente),
        profissional=casa.agenda.profissional_a,
        status=StatusAgendamento.AGENDADO,
    )

    informar_falecimento(casa.thor, ator_user=casa.agenda.cliente.user)

    evento = _cancelamento(perto)
    assert evento.dados["antecedencia_minutos"] == 120
    assert isento_de_retencao(evento)


@pytest.mark.django_db
def test_cancelamento_comum_do_tutor_nao_e_isento(casa):
    """Controle do `isento_de_retencao`: sem o motivo, a regra de sempre decide (T-033)."""
    evento = SimpleNamespace(dados={"antecedencia_minutos": 120})

    assert not isento_de_retencao(evento)


@pytest.mark.django_db
def test_o_tutor_escolhe_cancelar_tambem_o_outro_pet(casa):
    informar_falecimento(casa.thor, ator_user=casa.agenda.cliente.user, cancelar_tambem=[casa.ag_lulu.uuid])

    assert _status(casa.ag_thor, casa.ag_lulu) == [StatusAgendamento.CANCELADO] * 2
    evento = _cancelamento(casa.ag_lulu)
    assert (evento.origem, evento.dados["motivo"]) == (Origem.CLIENTE, MOTIVO_PET_FALECEU)


@pytest.mark.django_db
def test_agendamento_de_fora_das_reservas_do_pet_e_recusado_e_nada_muda(casa):
    """Tela velha ou formulário forjado: o uuid que não é de outro pet de uma reserva
    do Thor não cancela nada — nem o próprio Thor."""
    for intruso in (uuid.uuid4(), casa.ag_thor.uuid):
        with pytest.raises(FalecimentoInvalido, match=MENSAGEM_MUDOU):
            informar_falecimento(casa.thor, ator_user=casa.agenda.cliente.user, cancelar_tambem=[intruso])

    assert _status(casa.ag_thor, casa.ag_lulu, casa.sozinho) == [
        StatusAgendamento.AGENDADO,
        StatusAgendamento.AGENDADO,
        StatusAgendamento.AGUARDANDO_PAGAMENTO,
    ]
    assert Pet.objects.get(pk=casa.thor.pk).falecido_em is None


@pytest.mark.django_db
def test_marcar_duas_vezes_e_recusado(casa):
    informar_falecimento(casa.thor, ator_user=None)

    with pytest.raises(FalecimentoInvalido):
        informar_falecimento(casa.thor, ator_user=None)


@pytest.mark.django_db
def test_o_passado_e_o_atendimento_em_curso_nao_mudam(casa):
    """O histórico continua: o atendimento concluído fica como está, e o horário que já
    passou também (não é "reserva futura") — o pet shop decide o que houve."""
    ontem = HOJE - datetime.timedelta(days=1)
    concluido = criar_agendamento(
        casa.agenda,
        local(ontem, 10),
        local(ontem, 11),
        reserva=Reserva.objects.create(fornecedor=casa.agenda.fornecedor_a_fixo, cliente=casa.agenda.cliente),
        profissional=casa.agenda.profissional_a,
        status=StatusAgendamento.CONCLUIDO,
    )
    ja_passou = criar_agendamento(
        casa.agenda,
        local(HOJE, 8),
        local(HOJE, 9),
        reserva=Reserva.objects.create(fornecedor=casa.agenda.fornecedor_a_fixo, cliente=casa.agenda.cliente),
        profissional=casa.agenda.profissional_a,
        status=StatusAgendamento.AGENDADO,
    )

    informar_falecimento(casa.thor, ator_user=None)

    assert _status(concluido, ja_passou) == [StatusAgendamento.CONCLUIDO, StatusAgendamento.AGENDADO]


@pytest.mark.django_db
def test_desfazer_devolve_o_pet_e_nao_recria_reserva(casa):
    informar_falecimento(casa.thor, ator_user=None)
    antes = Agendamento.objects.count()

    desfazer_falecimento(casa.thor)

    assert Pet.objects.get(pk=casa.thor.pk).falecido_em is None
    assert Agendamento.objects.count() == antes
    assert _status(casa.ag_thor, casa.sozinho) == [StatusAgendamento.CANCELADO] * 2
    with pytest.raises(FalecimentoInvalido):
        desfazer_falecimento(casa.thor)


@pytest.mark.django_db
def test_o_que_o_pet_shop_devolve(casa):
    """Pix confirmado: o valor de cada pet cancelado; o taxi dog só quando nenhum pet vai
    mais (P6). Sem Pix: nada a devolver (`conta-tutor.html` 18 e 19)."""
    com_lulu, sozinho = reservas_afetadas(casa.thor)

    assert com_lulu.devolucao_centavos() == 12000
    assert [a.pet for a in com_lulu.continuam()] == [casa.lulu]
    assert com_lulu.devolucao_centavos({casa.ag_lulu.uuid}) == 12000 + 23000 + 3000
    assert com_lulu.continuam({casa.ag_lulu.uuid}) == []
    assert sozinho.devolucao_centavos() is None


@pytest.mark.django_db
def test_o_pet_em_banho_segura_o_taxi_dog(casa):
    """A Lulu já começou: não dá para cancelar o banho dela, e o taxi dog continua."""
    Agendamento.objects.filter(pk=casa.ag_lulu.pk).update(status=StatusAgendamento.EM_ANDAMENTO)

    com_lulu, _ = reservas_afetadas(casa.thor)

    assert com_lulu.outros == ()
    assert [a.pet for a in com_lulu.continuam()] == [casa.lulu]
    assert com_lulu.devolucao_centavos() == 12000


@pytest.mark.django_db
def test_o_pet_ja_atendido_segura_o_taxi_dog(casa, client):
    """`multiplos-pets.md` §3.5.1 (23/12/2026): a ida aconteceu — o taxi dog fica com o
    pet shop, e o tutor lê o mesmo número do cartão *"Devolver pelo Pix"*."""
    from agendamentos.services import devolucao_pix

    a = casa.agenda
    Reserva.objects.filter(pk=a.reserva_a_fixo.pk).update(pix_confirmado_centavos=12000 + 23000 + 3000)
    Agendamento.objects.filter(pk=casa.ag_lulu.pk).update(status=StatusAgendamento.CONCLUIDO)

    com_lulu, _ = reservas_afetadas(casa.thor)

    assert com_lulu.outros == () and com_lulu.continuam() == []
    assert com_lulu.devolucao_centavos() == 12000
    client.force_login(a.cliente.user)
    texto = _texto(client.get(reverse("pet_faleceu", args=[casa.thor.uuid])).content.decode())
    assert "devolve R$ 120,00 pelo Pix" in texto
    assert "nenhum pet vai mais" not in texto and "O taxi dog fica com o" in texto

    informar_falecimento(casa.thor, ator_user=a.cliente.user)
    [linha] = devolucao_pix.linhas(a.membro_dono_a, a.fornecedor_a_fixo)
    assert linha.calculado_centavos == 12000


# ═══════════════════════ Some de tudo o que agenda ═══════════════════════


@pytest.mark.django_db
def test_a_reserva_recusa_o_pet_que_faleceu(casa):
    informar_falecimento(casa.thor, ator_user=None)

    with pytest.raises(ReservaInvalida, match="não está mais na sua conta"), transaction.atomic():
        _travar_pets(casa.agenda.cliente, [SimpleNamespace(pet=casa.thor)])
    with transaction.atomic():  # controle: a Lulu entra
        _travar_pets(casa.agenda.cliente, [SimpleNamespace(pet=casa.lulu)])


@pytest.mark.django_db
def test_a_busca_nao_oferece_o_pet_que_faleceu(casa, client):
    informar_falecimento(casa.thor, ator_user=None)
    client.force_login(casa.agenda.cliente.user)

    assert client.get(reverse("busca"), {"pet": casa.thor.uuid}).status_code == 404
    assert client.get(reverse("busca"), {"pet": casa.lulu.uuid}).status_code == 200


@pytest.mark.django_db
def test_o_motor_nao_gera_mensagem_para_o_pet_que_faleceu(casa):
    """O cancelamento com este motivo não é evento de mensagem, e a reserva que ficou
    sem pet sai da régua. Controle: a reserva da Lulu, que continua, recebe a M1."""
    informar_falecimento(casa.thor, ator_user=None)

    varrer(AGORA)
    varrer(AGORA)  # e de novo: nada aparece na segunda passada

    assert not MensagemEnviada.objects.filter(reserva=casa.agenda.reserva_b_fixo).exists()
    assert MensagemEnviada.objects.filter(reserva=casa.agenda.reserva_a_fixo).exists()
    assert not MensagemEnviada.objects.filter(agendamento__pet=casa.thor).exists()


@pytest.mark.django_db
def test_controle_sem_o_falecimento_a_mesma_reserva_recebe_mensagem(casa):
    """O alarme toca: a reserva do Thor sozinho, sem o falecimento, recebe a M1 na
    mesma passada — o teste acima não passa por o motor estar mudo."""
    varrer(AGORA)

    assert MensagemEnviada.objects.filter(reserva=casa.agenda.reserva_b_fixo).exists()


@pytest.mark.django_db(transaction=True, serialized_rollback=True)
def test_informar_espera_a_reserva_que_trava_o_pet(agenda, relogio):
    """§10.9 — a reserva trava o Pet primeiro; quem informa o falecimento trava o mesmo
    Pet e ESPERA. Sem isso, uma reserva nova do pet comitaria depois da varredura das
    futuras e ficaria de pé com o pet no Histórico."""
    pet = agenda.pet

    def segura():
        list(Pet.objects.select_for_update().filter(pk=pet.pk))

    t1, t2 = corrida(segura, lambda: informar_falecimento(pet, ator_user=None))

    assert not isinstance(t2, Exception), t2
    assert Pet.objects.get(pk=pet.pk).falecido_em is not None


# ═══════════════════════ As telas ═══════════════════════


@pytest.fixture
def logado(casa, client):
    client.force_login(casa.agenda.cliente.user)
    return client


@pytest.mark.django_db
def test_editar_pet_termina_com_o_link_sem_cor_de_alerta(casa, logado):
    html = logado.get(reverse("editar_pet", args=[casa.thor.uuid])).content.decode()

    assert "Informar que o Thor faleceu" in _texto(html)
    link = re.search(r"<a [^>]*data-faleceu[^>]*>", html).group(0)
    assert "danger" not in link and reverse("pet_faleceu", args=[casa.thor.uuid]) in link


@pytest.mark.django_db
def test_confirmacao_sem_reservas(agenda, relogio, client):
    client.force_login(agenda.cliente.user)
    Pet.objects.filter(pk=agenda.pet.pk).update(sexo=Sexo.MACHO)

    texto = _texto(client.get(reverse("pet_faleceu", args=[agenda.pet.uuid])).content.decode())

    assert "Sentimos muito pelo Thor." in texto
    assert "Ao confirmar, o Thor sai de Meus pets e não aparece mais para agendar." in texto
    assert "Ele não tem reservas marcadas." in texto
    assert "Marcou por engano? Dá para desfazer em Minha conta." in texto


@pytest.mark.django_db
def test_confirmacao_com_reservas_mostra_cada_uma_e_o_dinheiro(casa, logado):
    texto = _texto(logado.get(reverse("pet_faleceu", args=[casa.thor.uuid])).content.decode())

    assert "Reservas do Thor" in texto
    assert "o banho do Thor é cancelado" in texto
    assert "cancelar também o banho da Lulu" in texto
    assert "O taxi dog continua: a Lulu ainda vai." in texto
    assert f"O {casa.agenda.fornecedor_a_fixo.nome} devolve R$ 120,00 pelo Pix, em até 24 horas." in texto
    assert "a reserva é cancelada" in texto  # a do outro pet shop, só o Thor
    assert "Você ainda não fez o Pix desta reserva: não há nada a devolver." in texto


@pytest.mark.django_db
def test_marcar_a_lulu_recalcula_a_devolucao_e_o_taxi_dog(casa, logado):
    resposta = logado.post(
        reverse("pet_faleceu", args=[casa.thor.uuid]),
        {"cancelar_tambem": [str(casa.ag_lulu.uuid)]},
        HTTP_HX_REQUEST="true",
    )

    texto = _texto(resposta.content.decode())
    assert "o banho da Lulu também é cancelado" in texto
    assert "Taxi dog cancelado também: nenhum pet vai mais." in texto
    assert "devolve R$ 380,00 pelo Pix" in texto
    assert _status(casa.ag_thor, casa.ag_lulu) == [StatusAgendamento.AGENDADO] * 2  # prévia não grava


@pytest.mark.django_db
def test_confirmar_vai_para_o_historico_com_o_resumo(casa, logado):
    resposta = logado.post(reverse("pet_faleceu", args=[casa.thor.uuid]), follow=True)

    texto = _texto(resposta.content.decode())
    assert "O Thor foi para o histórico. 2 reservas canceladas." in texto
    assert "Histórico" in texto and "os atendimentos continuam em Meus agendamentos" in texto
    meus_pets = re.search(r'id="pets".*?</section>', resposta.content.decode(), re.S).group(0)
    assert "Lulu" in meus_pets and "Thor" not in meus_pets
    assert _status(casa.ag_thor, casa.ag_lulu) == [StatusAgendamento.CANCELADO, StatusAgendamento.AGENDADO]


@pytest.mark.django_db
def test_o_historico_continua_em_meus_agendamentos(casa, logado):
    informar_falecimento(casa.thor, ator_user=None)

    texto = _texto(logado.get(reverse("meus_agendamentos")).content.decode())

    assert "Thor" in texto


@pytest.mark.django_db
def test_desfazer_pela_tela(casa, logado):
    informar_falecimento(casa.thor, ator_user=None)
    url = reverse("pet_desfazer", args=[casa.thor.uuid])

    texto = _texto(logado.get(url).content.decode())
    assert "Trazer o Thor de volta para Meus pets?" in texto
    assert "As reservas que foram canceladas não voltam; se quiser, agende de novo." in texto

    assert logado.post(url).status_code == 302
    assert Pet.objects.get(pk=casa.thor.pk).falecido_em is None
    assert _status(casa.ag_thor) == [StatusAgendamento.CANCELADO]


@pytest.mark.django_db
def test_pet_de_outro_tutor_ou_fora_do_estado_e_404(casa, client):
    outro = get_user_model().objects.create_user(username="outro")
    from contas.models import PerfilCliente

    PerfilCliente.objects.create(user=outro, telefone="11955554444")
    client.force_login(outro)
    assert client.get(reverse("pet_faleceu", args=[casa.thor.uuid])).status_code == 404
    assert client.post(reverse("pet_faleceu", args=[casa.thor.uuid])).status_code == 404

    client.force_login(casa.agenda.cliente.user)
    assert client.get(reverse("pet_desfazer", args=[casa.thor.uuid])).status_code == 404  # ainda vivo
    informar_falecimento(casa.thor, ator_user=None)
    assert client.get(reverse("pet_faleceu", args=[casa.thor.uuid])).status_code == 404  # já no Histórico
    assert client.get(reverse("editar_pet", args=[casa.thor.uuid])).status_code == 404
    assert Pet.objects.filter(pk=casa.thor.pk).exists()  # nunca apagado


# ═══════════════════════ O Admin ═══════════════════════


@pytest.mark.django_db
def test_a_equipe_marca_pelo_admin_e_so_o_pet_e_cancelado(casa):
    equipe = get_user_model().objects.create_superuser(username="equipe")
    request = RequestFactory().post("/")
    request.user = equipe
    request._messages = SimpleNamespace(add=lambda *a, **k: None)
    modeladmin = admin.site._registry[Pet]

    modeladmin.informar_que_faleceu(request, Pet.objects.filter(pk=casa.thor.pk))

    assert _status(casa.ag_thor, casa.ag_lulu) == [StatusAgendamento.CANCELADO, StatusAgendamento.AGENDADO]
    evento = _cancelamento(casa.ag_thor)
    assert (evento.ator_tipo, evento.origem, evento.ator_user) == (AtorTipo.ADMIN, Origem.CLIENTE, equipe)

    modeladmin.desfazer_faleceu(request, Pet.objects.filter(pk=casa.thor.pk))
    assert Pet.objects.get(pk=casa.thor.pk).falecido_em is None


@pytest.mark.django_db(transaction=True, serialized_rollback=True)
def test_a_reserva_que_espera_o_falecimento_e_recusada(agenda, relogio):
    """O sentido inverso (§10.9): o falecimento segura o Pet; a reserva espera em
    `_travar_pets` e, quando ele comita, o `FOR UPDATE` reavalia o `.vivos()` e recusa —
    nenhuma reserva nova nasce para o pet que está no Histórico."""
    pet = agenda.pet

    def reservar():
        with transaction.atomic():
            _travar_pets(agenda.cliente, [SimpleNamespace(pet=pet)])

    t1, t2 = corrida(lambda: informar_falecimento(pet, ator_user=None), reservar)

    assert not isinstance(t1, Exception), t1
    assert isinstance(t2, ReservaInvalida), t2


# ═══════════════════════ Tudo ou nada, bordas e cortes ═══════════════════════


@pytest.mark.django_db
def test_a_recusa_no_meio_desfaz_tudo(casa, monkeypatch):
    """Duas reservas: a segunda transição estoura (o pet shop começou no meio). A
    primeira volta atrás e o pet não vai para o Histórico (§10.5)."""
    from agendamentos.services import pet_que_faleceu
    from agendamentos.services.eventos import TransicaoInvalida, transicionar

    chamadas = []

    def segunda_falha(*args, **kwargs):
        chamadas.append(args[0].pk)
        if len(chamadas) == 2:
            raise TransicaoInvalida("começou")
        return transicionar(*args, **kwargs)

    monkeypatch.setattr(pet_que_faleceu, "transicionar", segunda_falha)

    with pytest.raises(FalecimentoInvalido, match=MENSAGEM_MUDOU):
        informar_falecimento(casa.thor, ator_user=None)

    assert len(chamadas) == 2
    assert _status(casa.ag_thor, casa.sozinho) == [StatusAgendamento.AGENDADO, StatusAgendamento.AGUARDANDO_PAGAMENTO]
    assert not AgendamentoEvento.objects.filter(para_status=StatusAgendamento.CANCELADO).exists()
    assert Pet.objects.get(pk=casa.thor.pk).falecido_em is None


@pytest.mark.django_db
def test_borda_o_horario_de_agora_nao_e_futuro(casa):
    """`inicio > agora`: o que começa exatamente agora já é do pet shop; um minuto
    depois ainda é reserva futura."""
    reserva = Reserva.objects.create(fornecedor=casa.agenda.fornecedor_a_fixo, cliente=casa.agenda.cliente)
    agora = criar_agendamento(
        casa.agenda, AGORA, AGORA + datetime.timedelta(minutes=30), reserva=reserva,
        profissional=casa.agenda.profissional_a, status=StatusAgendamento.AGENDADO,
    )
    um_minuto = criar_agendamento(
        casa.agenda, AGORA + datetime.timedelta(minutes=31), AGORA + datetime.timedelta(minutes=60),
        reserva=Reserva.objects.create(fornecedor=casa.agenda.fornecedor_a_fixo, cliente=casa.agenda.cliente),
        profissional=casa.agenda.profissional_a, status=StatusAgendamento.AGENDADO,
    )

    informar_falecimento(casa.thor, ator_user=None)

    assert _status(agora, um_minuto) == [StatusAgendamento.AGENDADO, StatusAgendamento.CANCELADO]


@pytest.mark.django_db
def test_o_outro_pet_com_horario_passado_nao_e_cancelavel_e_segura_o_taxi_dog(casa):
    """O mesmo corte vale para os outros pets: a Lulu cujo horário já passou não entra
    na escolha (senão o motivo isento seria saída da regra da ausência) e conta como
    quem continua."""
    Agendamento.objects.filter(pk=casa.ag_lulu.pk).update(
        inicio=local(HOJE, 8), fim=local(HOJE, 9)
    )

    com_lulu, _ = reservas_afetadas(casa.thor)

    assert com_lulu.outros == ()
    assert [a.pet for a in com_lulu.continuam()] == [casa.lulu]
    with pytest.raises(FalecimentoInvalido):
        informar_falecimento(casa.thor, ator_user=None, cancelar_tambem=[casa.ag_lulu.uuid])


@pytest.mark.django_db
def test_o_pet_em_atendimento_nao_e_cancelado(casa):
    Agendamento.objects.filter(pk=casa.ag_thor.pk).update(status=StatusAgendamento.EM_ANDAMENTO)

    informar_falecimento(casa.thor, ator_user=None)

    assert _status(casa.ag_thor) == [StatusAgendamento.EM_ANDAMENTO]


@pytest.mark.django_db
def test_sem_pet_ativo_a_reserva_com_taxi_dog_sai_da_montagem(casa):
    """P6: o taxi dog é da reserva, e a viagem só conta pet ativo
    (`STATUS_FORA_DA_VIAGEM`). Cancelados os dois, nenhum agendamento da reserva fica
    para o motorista buscar; com a Lulu de pé, ela fica (controle)."""
    from agendamentos.services.taxi_dog import STATUS_FORA_DA_VIAGEM

    informar_falecimento(casa.thor, ator_user=None)
    def pra_buscar():
        return Agendamento.objects.filter(reserva=casa.agenda.reserva_a_fixo).exclude(status__in=STATUS_FORA_DA_VIAGEM)

    assert [a.pet for a in pra_buscar()] == [casa.lulu]

    Agendamento.objects.filter(pk=casa.ag_lulu.pk).update(status=StatusAgendamento.CANCELADO)
    assert not pra_buscar().exists()


# ─── A viagem do taxi dog já montada (/code-review da E4, A93, 14/12/2026) ───


def _na_ida(casa, *agendamentos):
    """Os agendamentos numa ida do taxi dog de segunda, ainda sem toque do motorista."""
    from agendamentos.models import SentidoViagem
    from agendamentos.services.taxi_dog import adicionar_pet, criar_viagem
    from fornecedores.models import Profissional

    fornecedor = casa.agenda.fornecedor_a_fixo
    jorge = Profissional.objects.create(fornecedor=fornecedor, nome="Jorge", dirige=True)
    viagem = criar_viagem(
        fornecedor=fornecedor,
        veiculo=casa.agenda.veiculo_a,
        motorista=jorge,
        data=DIA,
        sentido=SentidoViagem.IDA,
        janela_inicio=local(DIA, 10),
        janela_fim=local(DIA, 10, 30),
    )
    for agendamento in agendamentos:
        adicionar_pet(viagem, agendamento)
    return viagem


def _na_viagem(viagem):
    from agendamentos.models import ParadaTaxiDog

    return list(ParadaTaxiDog.objects.filter(viagem=viagem).values_list("agendamento_id", flat=True))


@pytest.mark.django_db
def test_o_pet_que_faleceu_sai_da_viagem_do_taxi_dog_e_o_outro_segue(casa):
    """O cancelamento do tutor recusa o pet já numa viagem montada
    (`cancelamento._na_viagem_do_taxi_dog`), mas o falecimento cancela mesmo assim: o
    pet sai da viagem, senão o motorista iria buscar um pet que não vem (§4.23). A Lulu
    segue na viagem, que não é desfeita (controle)."""
    ida = _na_ida(casa, casa.ag_thor, casa.ag_lulu)

    informar_falecimento(casa.thor, ator_user=casa.agenda.cliente.user)

    assert _na_viagem(ida) == [casa.ag_lulu.pk]
    assert _status(casa.ag_thor, casa.ag_lulu) == [StatusAgendamento.CANCELADO, StatusAgendamento.AGENDADO]


@pytest.mark.django_db
def test_sem_pet_na_viagem_do_taxi_dog_ela_e_desfeita(casa):
    """Cancelada a Lulu junto, a viagem fica vazia e é desfeita, como no fechar o dia."""
    from agendamentos.models import ViagemTaxiDog

    ida = _na_ida(casa, casa.ag_thor, casa.ag_lulu)

    informar_falecimento(casa.thor, ator_user=casa.agenda.cliente.user, cancelar_tambem=[casa.ag_lulu.uuid])

    assert not ViagemTaxiDog.objects.filter(pk=ida.pk).exists()


@pytest.mark.django_db
def test_a_parada_com_historia_fica_e_a_falha_vai_ao_log(casa, caplog):
    """A parada com chegada é prova (G63) e fica; o falecimento vale, e a parada que não
    saiu vai ao log como erro (§4.23), para o pet shop tirá-la à mão."""
    from agendamentos.models import ParadaTaxiDog

    ida = _na_ida(casa, casa.ag_thor)
    ParadaTaxiDog.objects.filter(viagem=ida).update(chegada_real=local(DIA, 10, 5))

    informar_falecimento(casa.thor, ator_user=casa.agenda.cliente.user)

    assert _na_viagem(ida) == [casa.ag_thor.pk]
    assert _status(casa.ag_thor) == [StatusAgendamento.CANCELADO]
    assert "Tirar o pet da viagem falhou depois do falecimento" in caplog.text


@pytest.mark.django_db
def test_a_falha_ao_desfazer_a_viagem_vazia_vai_ao_log(casa, caplog, monkeypatch):
    """O segundo passo da mesma rede (revisor de testes, 14/12/2026): a viagem que ficou
    vazia não se desfaz, o falecimento vale e a falha vai ao log (§4.23). O pet saiu dela
    (o primeiro passo não depende do segundo)."""
    from agendamentos.models import ViagemTaxiDog
    from agendamentos.services import taxi_dog

    def quebra(_viagem):
        raise RuntimeError("banco fora do ar")

    monkeypatch.setattr(taxi_dog, "desfazer_viagem", quebra)
    ida = _na_ida(casa, casa.ag_thor)

    informar_falecimento(casa.thor, ator_user=casa.agenda.cliente.user)

    assert _status(casa.ag_thor) == [StatusAgendamento.CANCELADO]
    assert _na_viagem(ida) == []
    assert ViagemTaxiDog.objects.filter(pk=ida.pk).exists()
    assert "Desfazer a viagem vazia falhou depois do falecimento" in caplog.text


@pytest.mark.django_db
def test_o_pet_shop_nao_ve_o_motivo(casa, client):
    """O pet shop vê o cancelamento como de qualquer tutor, sem o motivo (§3.3)."""
    informar_falecimento(casa.thor, ator_user=None)
    client.force_login(casa.agenda.membro_dono_a.user)

    html = client.get(reverse("agenda_do_dia"), {"dia": DIA.isoformat()}).content.decode()

    assert "Lulu" in html  # controle: a agenda do dia da reserva foi mesmo lida
    assert "faleceu" not in html.lower() and MOTIVO_PET_FALECEU not in html


@pytest.mark.django_db
def test_desfazer_de_outro_tutor_e_404_e_confirmar_duas_vezes_e_404(casa, client):
    from contas.models import PerfilCliente

    informar_falecimento(casa.thor, ator_user=None)
    outro = get_user_model().objects.create_user(username="outro")
    PerfilCliente.objects.create(user=outro, telefone="11955554444")
    client.force_login(outro)
    assert client.post(reverse("pet_desfazer", args=[casa.thor.uuid])).status_code == 404
    assert Pet.objects.get(pk=casa.thor.pk).falecido_em is not None

    client.force_login(casa.agenda.cliente.user)
    assert client.post(reverse("pet_faleceu", args=[casa.thor.uuid])).status_code == 404  # o segundo envio


@pytest.mark.django_db
def test_uuid_de_agendamento_de_outro_tutor_e_recusado(casa):
    """O forjamento realista: o uuid de um agendamento que existe, mas é de outro tutor."""
    from tests.apoio_agenda import ocupar

    from agendamentos.models import Reserva as R
    from tests.apoio_agenda import pet_do_ocupante

    alheia = R.objects.create(fornecedor=casa.agenda.fornecedor_a_fixo, cliente=pet_do_ocupante().cliente)
    alheio = ocupar(
        casa.agenda, local(DIA, 14), local(DIA, 15), reserva=alheia, profissional=casa.agenda.profissional_a,
        status=StatusAgendamento.AGENDADO,
    )

    with pytest.raises(FalecimentoInvalido):
        informar_falecimento(casa.thor, ator_user=None, cancelar_tambem=[alheio.uuid])

    assert _status(alheio, casa.ag_thor) == [StatusAgendamento.AGENDADO] * 2
