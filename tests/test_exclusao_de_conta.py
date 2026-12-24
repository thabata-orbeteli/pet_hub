"""T-042 — excluir a conta do tutor: anonimiza, não apaga.

`docs/arch/seguranca-lgpd.md` §16.4 e §16.4.1 · `notificacoes.md` §10.1 ·
`docs/mocks/conta-tutor.html` 22–28 · `conta-tutor-tablet-desktop.html` K20, K21 ·
`docs/status.md` A13 e A31.

O "Pronto quando":
- excluir anonimiza e mantém reservas e eventos; conta com reserva futura ativa não é
  excluída, e sem ela é (controle); aguardando Pix conta como reserva futura ativa;
- `Agendamento.observacao_atendimento` anonimizado; a marca do bairro volta a `False`
  junto com os seis campos do endereço;
- excluir exige a senha; o e-mail vai ao endereço de antes da anonimização;
- o celular apagado não colide: duas contas anonimizadas convivem (A31);
- Dúvidas do PR #170 (decisões da Thábata, 14/12/2026): o comentário da avaliação e o
  texto da contestação saem (1); o pet shop vê *"Conta excluída"*, sem "Ligar" (3).

Relógio da fixture `relogio`: quarta, 16/09/2026, 9h de parede.
"""

import datetime
import re
from html import unescape
from types import SimpleNamespace

import pytest
from psycopg.errors import UniqueViolation
from django.contrib.auth import get_user_model
from django.core import mail
from django.core.exceptions import ValidationError
from django.test import Client
from django.urls import reverse

from agendamentos.models import (
    Agendamento,
    AgendamentoEvento,
    AtorTipo,
    Avaliacao,
    ContestacaoNaoComparecimento,
    Origem,
    Reserva,
    StatusAgendamento,
    TipoEvento,
)
from agendamentos.services.contestacao import decidir
from agendamentos.services.exclusao_de_conta import (
    CAMPOS_DO_ENDERECO_DA_RESERVA,
    ContaComPendencia,
    ContaDaEquipe,
    TEXTO_DA_CONTESTACAO_EXCLUIDA,
    SenhaIncorreta,
    excluir_conta,
    reservas_que_impedem,
)
from contas import conta_tutor
from contas.models import NOME_CONTA_EXCLUIDA, Endereco, Membro, PerfilCliente
from contas.views_minha_conta import MENSAGEM_CONTA_EXCLUIDA
from nucleo.tempo import instante_local
from pets.models import Pet, Raca
from pets.services import criar_pet
from tests.apoio_agenda import AGORA, HOJE, criar_agendamento, deve_falhar_com, endereco_em

H = datetime.time
DIA = datetime.date(2026, 9, 21)  # segunda, depois de HOJE
ANTES = HOJE - datetime.timedelta(days=6)  # quinta, 10/09

SENHA = "cachorro-feliz-2026"
EMAIL = "ana.souza@email.com"
CELULAR = "11912345678"

Usuario = get_user_model()


def local(dia, hora, minuto=0):
    return instante_local(dia, H(hora, minuto))


def _texto(html):
    return re.sub(r"\s+", " ", unescape(re.sub(r"<[^>]+>", " ", html))).strip()


@pytest.fixture
def casa(relogio, agenda):
    """A Ana (tutora da `agenda`, agora com nome, e-mail, celular e senha), o Thor com um
    banho CONCLUIDO na semana passada — no móvel, com o endereço e a observação no
    snapshot —, a Lulu sem atendimento nenhum e o endereço salvo da `agenda`."""
    usuario = agenda.cliente.user
    usuario.first_name, usuario.last_name, usuario.email = "Ana", "Souza", EMAIL
    usuario.set_password(SENHA)
    usuario.save()
    PerfilCliente.objects.filter(pk=agenda.cliente.pk).update(telefone=CELULAR)
    agenda.cliente.refresh_from_db()
    Pet.objects.filter(pk=agenda.pet.pk).update(problema_saude="Alergia a xampu", observacoes_permanentes="Morde o secador")
    lulu = criar_pet(
        cliente=agenda.cliente,
        nome="Lulu",
        especie="CAO",
        raca=Raca.objects.get(nome="Shih Tzu", especie="CAO"),
        peso_kg="4.00",
        data_nascimento=datetime.date(2021, 1, 1),
    )
    Reserva.objects.filter(pk=agenda.reserva_a_movel.pk).update(
        endereco_cep="09000000",
        endereco_logradouro="Rua do Tutor",
        endereco_numero="10",
        endereco_complemento="ap 32",
        endereco_bairro_texto="Centro",
        endereco_regiao=agenda.regiao,
        endereco_bairro_escolhido_pelo_tutor=True,
    )
    # G105 (b): o teste da anonimização inclui uma reserva com taxi dog.
    Reserva.objects.filter(pk=agenda.reserva_a_fixo.pk).update(
        taxi_dog=True,
        taxi_dog_valor_centavos=3000,
        endereco_cep="09000000",
        endereco_logradouro="Rua do Tutor",
        endereco_numero="10",
        endereco_complemento="",
        endereco_bairro_texto="Centro",
        endereco_regiao=agenda.regiao,
    )
    passado = criar_agendamento(
        agenda,
        local(ANTES, 11),
        local(ANTES, 12),
        reserva=agenda.reserva_a_fixo,
        profissional=agenda.profissional_a,
        status=StatusAgendamento.CONCLUIDO,
        observacao_atendimento="Portão azul, interfone 32",
    )
    evento = AgendamentoEvento.objects.create(
        agendamento=passado,
        tipo=TipoEvento.TRANSICAO,
        de_status=StatusAgendamento.EM_ANDAMENTO,
        para_status=StatusAgendamento.CONCLUIDO,
        ator_tipo=AtorTipo.FORNECEDOR,
        origem=Origem.FORNECEDOR,
    )
    return SimpleNamespace(agenda=agenda, cliente=agenda.cliente, usuario=usuario, lulu=lulu, passado=passado, evento=evento)


def _futuro(casa, status, **campos):
    """Um banho do Thor na segunda, no fixo da empresa B — com o horário por vir."""
    campos.setdefault("reserva", casa.agenda.reserva_b_fixo)
    return criar_agendamento(
        casa.agenda,
        local(DIA, 9),
        local(DIA, 10),
        profissional=casa.agenda.profissional_b,
        status=status,
        **campos,
    )


def _da_equipe(casa, vinculo):
    if vinculo == "membro":
        Membro.objects.create(user=casa.usuario, empresa=casa.agenda.empresa_a, papel=Membro.Papel.DONO)
    else:
        Usuario.objects.filter(pk=casa.usuario.pk).update(**{vinculo: True})
        casa.cliente.user.refresh_from_db()


def _usuario(casa):
    return Usuario.objects.get(pk=casa.usuario.pk)


def _intacta(casa):
    """Nada foi anonimizado."""
    usuario = _usuario(casa)
    assert (usuario.first_name, usuario.email, usuario.is_active) == ("Ana", EMAIL, True)
    assert usuario.check_password(SENHA)
    assert PerfilCliente.objects.get(pk=casa.cliente.pk).telefone == CELULAR
    assert Endereco.objects.filter(cliente=casa.cliente).exists()
    assert Pet.objects.filter(pk=casa.lulu.pk).exists()
    assert Reserva.objects.get(pk=casa.agenda.reserva_a_movel.pk).endereco_cep == "09000000"


# ═══════════════════════ O serviço ═══════════════════════


@pytest.mark.django_db
def test_excluir_anonimiza_e_mantem_reservas_agendamentos_e_eventos(casa):
    reservas, agendamentos, eventos = Reserva.objects.count(), Agendamento.objects.count(), AgendamentoEvento.objects.count()

    excluir_conta(casa.cliente, SENHA)

    usuario = _usuario(casa)
    assert (usuario.first_name, usuario.last_name, usuario.email) == ("", "", "")
    assert usuario.username == f"conta-excluida-{usuario.uuid.hex}"
    assert not usuario.is_active
    assert not usuario.has_usable_password()
    assert PerfilCliente.objects.get(pk=casa.cliente.pk).telefone == ""
    assert not Endereco.objects.filter(cliente=casa.cliente).exists()
    # O registro fica (§16.4): a reserva, o agendamento e o log.
    assert (Reserva.objects.count(), Agendamento.objects.count(), AgendamentoEvento.objects.count()) == (
        reservas,
        agendamentos,
        eventos,
    )
    assert Agendamento.objects.get(pk=casa.passado.pk).status == StatusAgendamento.CONCLUIDO


@pytest.mark.django_db
@pytest.mark.parametrize("qual", ["reserva_a_movel", "reserva_a_fixo"])
def test_o_endereco_da_reserva_sai_inteiro_e_a_marca_volta_a_false(casa, qual):
    """O móvel e o Pet Shop com taxi dog (G105 b): os seis campos juntos, e o taxi dog
    e o valor dele ficam — são da transação, não do tutor."""
    excluir_conta(casa.cliente, SENHA)

    reserva = Reserva.objects.get(pk=getattr(casa.agenda, qual).pk)
    assert all(getattr(reserva, campo) is None for campo in CAMPOS_DO_ENDERECO_DA_RESERVA)
    assert reserva.endereco_bairro_escolhido_pelo_tutor is False
    if qual == "reserva_a_fixo":
        assert (reserva.taxi_dog, reserva.taxi_dog_valor_centavos) == (True, 3000)


@pytest.mark.django_db
def test_excluir_a_ana_nao_toca_nada_da_bia(casa):
    """O risco central: os UPDATEs e o DELETE em massa filtram pelo tutor. A Bia, com
    pet, endereço salvo, reserva com endereço e observação, segue inteira e entra."""
    bia = PerfilCliente.objects.get(
        user=conta_tutor.criar_conta_tutor("Bia Lima", "11987654321", "bia.lima@email.com", SENHA)
    )
    endereco_em(bia, casa.agenda.regiao)
    pet_da_bia = criar_pet(
        cliente=bia,
        nome="Mel",
        especie="CAO",
        raca=Raca.objects.get(nome="Shih Tzu", especie="CAO"),
        peso_kg="4.00",
        data_nascimento=datetime.date(2021, 1, 1),
        problema_saude="Otite",
    )
    reserva_da_bia = Reserva.objects.create(
        fornecedor=casa.agenda.fornecedor_b_fixo,
        cliente=bia,
        endereco_cep="09000001",
        endereco_logradouro="Rua da Bia",
        endereco_numero="5",
        endereco_complemento="",
        endereco_bairro_texto="Centro",
        endereco_regiao=casa.agenda.regiao,
        endereco_bairro_escolhido_pelo_tutor=True,
        taxi_dog=True,
        taxi_dog_valor_centavos=0,
    )
    da_bia = criar_agendamento(
        casa.agenda,
        local(ANTES, 14),
        local(ANTES, 15),
        reserva=reserva_da_bia,
        pet=pet_da_bia,
        profissional=casa.agenda.profissional_b,
        status=StatusAgendamento.CONCLUIDO,
        observacao_atendimento="Casa amarela",
    )

    excluir_conta(casa.cliente, SENHA)

    bia.refresh_from_db()
    assert (bia.telefone, bia.user.email, bia.user.is_active) == ("11987654321", "bia.lima@email.com", True)
    assert bia.enderecos.count() == 1
    assert Pet.objects.get(pk=pet_da_bia.pk).problema_saude == "Otite"
    reserva_da_bia.refresh_from_db()
    assert (reserva_da_bia.endereco_logradouro, reserva_da_bia.endereco_bairro_escolhido_pelo_tutor) == ("Rua da Bia", True)
    assert Agendamento.objects.get(pk=da_bia.pk).observacao_atendimento == "Casa amarela"
    resposta = Client().post(reverse("entrar"), {"username": "bia.lima@email.com", "password": SENHA})
    assert resposta.client.session["_auth_user_id"] == str(bia.user_id)


@pytest.mark.django_db
def test_a_observacao_do_atendimento_e_os_textos_do_pet_sao_apagados(casa):
    """A13: *"portão azul, interfone 32"* é texto livre do tutor. O pet com atendimento
    fica com o pet shop (PROTECT), sem o problema de saúde e as observações; o pet sem
    atendimento sai."""
    excluir_conta(casa.cliente, SENHA)

    assert Agendamento.objects.get(pk=casa.passado.pk).observacao_atendimento == ""
    thor = Pet.objects.get(pk=casa.agenda.pet.pk)
    assert (thor.problema_saude, thor.observacoes_permanentes) == ("", "")
    assert not Pet.objects.filter(pk=casa.lulu.pk).exists()


@pytest.mark.django_db
def test_o_que_o_tutor_escreveu_ao_pet_shop_sai_e_o_que_o_pet_shop_anotou_fica(casa):
    """Dúvida 1 (decisão da Thábata, 14/12/2026): o comentário da avaliação vai a vazio e
    a contestação fica com o texto fixo — o CHECK `contestacao_com_texto` não aceita
    vazio. A nota, o estado da contestação, o registro técnico e o peso aferido ficam."""
    Agendamento.objects.filter(pk=casa.passado.pk).update(registro_tecnico="Nós no pelo", peso_aferido_kg="31.50")
    avaliacao = Avaliacao.objects.create(agendamento=casa.passado, nota=4, comentario="Ana, Rua do Tutor 10, 11912345678")
    ausente = criar_agendamento(
        casa.agenda,
        local(ANTES, 14),
        local(ANTES, 15),
        reserva=casa.agenda.reserva_a_fixo,
        profissional=casa.agenda.profissional_a,
        status=StatusAgendamento.NAO_COMPARECEU,
    )
    contestacao = ContestacaoNaoComparecimento.objects.create(agendamento=ausente, texto="Eu estava em casa, Rua do Tutor 10")
    # Já respondida: a aberta impede a exclusão (T-097).
    decidir(contestacao.pk, ContestacaoNaoComparecimento.Estado.RECUSADA, decidida_por=casa.agenda.membro_dono_a.user)

    excluir_conta(casa.cliente, SENHA)

    avaliacao.refresh_from_db()
    assert (avaliacao.comentario, avaliacao.nota) == ("", 4)
    contestacao.refresh_from_db()
    assert (contestacao.texto, contestacao.estado) == (
        TEXTO_DA_CONTESTACAO_EXCLUIDA,
        ContestacaoNaoComparecimento.Estado.RECUSADA,
    )
    passado = Agendamento.objects.get(pk=casa.passado.pk)
    assert (passado.registro_tecnico, str(passado.peso_aferido_kg)) == ("Nós no pelo", "31.50")


@pytest.mark.django_db
def test_os_textos_da_bia_ficam_quando_a_ana_exclui(casa):
    """O UPDATE da avaliação e o da contestação filtram pelo tutor."""
    bia = PerfilCliente.objects.get(
        user=conta_tutor.criar_conta_tutor("Bia Lima", "11987654321", "bia.lima@email.com", SENHA)
    )
    pet_da_bia = criar_pet(
        cliente=bia,
        nome="Mel",
        especie="CAO",
        raca=Raca.objects.get(nome="Shih Tzu", especie="CAO"),
        peso_kg="4.00",
        data_nascimento=datetime.date(2021, 1, 1),
    )
    reserva_da_bia = Reserva.objects.create(fornecedor=casa.agenda.fornecedor_b_fixo, cliente=bia)

    def _da_bia(hora, status):
        return criar_agendamento(
            casa.agenda,
            local(ANTES, hora),
            local(ANTES, hora + 1),
            reserva=reserva_da_bia,
            pet=pet_da_bia,
            profissional=casa.agenda.profissional_b,
            status=status,
        )

    avaliacao = Avaliacao.objects.create(agendamento=_da_bia(14, StatusAgendamento.CONCLUIDO), nota=5, comentario="Ótimo")
    contestacao = ContestacaoNaoComparecimento.objects.create(
        agendamento=_da_bia(16, StatusAgendamento.NAO_COMPARECEU), texto="Cheguei às 16h"
    )

    excluir_conta(casa.cliente, SENHA)

    assert Avaliacao.objects.get(pk=avaliacao.pk).comentario == "Ótimo"
    assert ContestacaoNaoComparecimento.objects.get(pk=contestacao.pk).texto == "Cheguei às 16h"


@pytest.mark.django_db
@pytest.mark.parametrize("status", [StatusAgendamento.AGENDADO, StatusAgendamento.AGUARDANDO_PAGAMENTO])
def test_reserva_futura_ativa_impede_a_exclusao(casa, status):
    """§16.4.1 item 3: aguardando Pix conta como reserva futura ativa."""
    futuro = _futuro(casa, status)

    with pytest.raises(ContaComPendencia) as recusa:
        excluir_conta(casa.cliente, SENHA)

    assert [r.reserva.pk for r in recusa.value.impedimentos.reservas] == [futuro.reserva_id]
    _intacta(casa)
    assert mail.outbox == []


@pytest.mark.django_db
@pytest.mark.parametrize(
    "status",
    [StatusAgendamento.CANCELADO, StatusAgendamento.EXPIRADO, StatusAgendamento.CONCLUIDO, StatusAgendamento.NAO_COMPARECEU],
)
def test_sem_reserva_futura_ativa_a_conta_e_excluida(casa, status):
    """O controle: a mesma reserva no futuro, mas cancelada ou já encerrada, não impede."""
    _futuro(casa, status)

    excluir_conta(casa.cliente, SENHA)

    assert _usuario(casa).email == ""


@pytest.mark.django_db
def test_o_horario_que_ja_passou_nao_e_reserva_futura(casa):
    """O corte da T-063: *"futura"* é o horário combinado por vir (`inicio > agora`). O
    de ontem, esquecido em `AGENDADO`, não impede (o de hoje impede até a meia-noite —
    A94, `test_o_atendimento_de_hoje_impede_ate_a_meia_noite`)."""
    criar_agendamento(
        casa.agenda,
        AGORA - datetime.timedelta(days=1, hours=1),
        AGORA - datetime.timedelta(days=1),
        reserva=casa.agenda.reserva_b_fixo,
        profissional=casa.agenda.profissional_b,
        status=StatusAgendamento.AGENDADO,
    )

    assert reservas_que_impedem(casa.cliente) == []


@pytest.mark.django_db
@pytest.mark.parametrize(("deslocamento", "de_hoje"), [(datetime.timedelta(0), True), (datetime.timedelta(seconds=1), False)])
def test_a_borda_do_horario_combinado(casa, relogio, deslocamento, de_hoje):
    """`inicio > agora`: um segundo antes do horário, é reserva futura (cancela-se); no
    instante dele, já não é — e impede como o atendimento de hoje, até a meia-noite (A94)."""
    futuro = _futuro(casa, StatusAgendamento.AGENDADO)
    relogio.momento = futuro.inicio - deslocamento

    assert [r.de_hoje for r in reservas_que_impedem(casa.cliente)] == [de_hoje]


@pytest.mark.django_db
def test_aguardando_pix_um_segundo_antes_do_prazo_ainda_impede(casa, relogio):
    futuro = _futuro(casa, StatusAgendamento.AGUARDANDO_PAGAMENTO)
    relogio.momento = Reserva.objects.get(pk=futuro.reserva_id).pix_expira_em - datetime.timedelta(seconds=1)

    assert [r.reserva.pk for r in reservas_que_impedem(casa.cliente)] == [futuro.reserva_id]


@pytest.mark.django_db
def test_aguardando_pix_com_o_prazo_vencido_nao_impede(casa, relogio):
    """Para o tutor ela já é *"Reserva expirada"* (T-067): não é reserva que ele
    precise cancelar. No instante do prazo já expirou (`pix_no_prazo`)."""
    futuro = _futuro(casa, StatusAgendamento.AGUARDANDO_PAGAMENTO)
    relogio.momento = Reserva.objects.get(pk=futuro.reserva_id).pix_expira_em

    assert reservas_que_impedem(casa.cliente) == []
    excluir_conta(casa.cliente, SENHA)
    assert _usuario(casa).email == ""


# ─── O atendimento de hoje e o pet no taxi dog (/code-review da E4, A94, 14/12/2026) ───


def _hoje(casa, status, hora=8, **campos):
    """Um banho do Thor hoje, com o horário já passado (o relógio está nas 9h)."""
    campos.setdefault("reserva", casa.agenda.reserva_b_fixo)
    campos.setdefault("profissional", casa.agenda.profissional_b)
    return criar_agendamento(casa.agenda, local(HOJE, hora), local(HOJE, hora + 1), status=status, **campos)


@pytest.mark.django_db
@pytest.mark.parametrize(
    ("status", "campos"),
    [
        (StatusAgendamento.EM_ANDAMENTO, {}),
        (StatusAgendamento.AGENDADO, {"chegada_real": AGORA - datetime.timedelta(minutes=50)}),
        (StatusAgendamento.AGENDADO, {}),
        (StatusAgendamento.CONCLUIDO, {}),
    ],
    ids=["em-andamento", "chegou", "sem-chegou", "concluido"],
)
def test_o_atendimento_de_hoje_impede_ate_a_meia_noite(casa, status, campos):
    """O horário combinado já passou (não é reserva futura), mas o pet pode estar com o
    pet shop: o celular e o endereço da reserva ainda servem para devolvê-lo. Sem *"Chegou"*,
    o tutor pode entregar o pet logo depois; concluído, pode não ter buscado ainda — o
    sistema não sabe. Todo atendimento de hoje impede, até a meia-noite. Decisões da
    Thábata, 14/12/2026 (A94 e a revisão de segurança). O controle está em
    `test_o_atendimento_de_hoje_sem_pet_no_pet_shop_nao_impede`."""
    hoje = _hoje(casa, status, **campos)

    with pytest.raises(ContaComPendencia) as recusa:
        excluir_conta(casa.cliente, SENHA)

    assert [(r.reserva.pk, r.de_hoje) for r in recusa.value.impedimentos.reservas] == [(hoje.reserva_id, True)]
    _intacta(casa)


@pytest.mark.django_db
@pytest.mark.parametrize(
    "status", [StatusAgendamento.CANCELADO, StatusAgendamento.EXPIRADO, StatusAgendamento.NAO_COMPARECEU]
)
def test_o_atendimento_de_hoje_sem_pet_no_pet_shop_nao_impede(casa, status):
    """O controle: cancelado, expirado ou não compareceu — o pet não foi ao pet shop."""
    _hoje(casa, status)

    excluir_conta(casa.cliente, SENHA)

    assert _usuario(casa).email == ""


@pytest.mark.django_db
@pytest.mark.parametrize("entregue", [False, True], ids=["esperando-a-volta", "entregue"])
def test_pet_buscado_pelo_taxi_dog_impede_ate_a_entrega(casa, entregue):
    """Buscado pelo taxi dog e cancelado depois (o pet shop fechou o dia, ou o pet
    faleceu): o pet ainda está com o pet shop, e o endereço da reserva é o da entrega.
    Com o *"Entregue"* do motorista na volta, não impede mais (o controle) — o cancelado
    não é atendimento de hoje que impeça por si."""
    from agendamentos.models import ParadaTaxiDog, SentidoViagem, ViagemTaxiDog
    from fornecedores.models import Profissional

    fornecedor = casa.agenda.fornecedor_a_fixo
    reserva = Reserva.objects.create(fornecedor=fornecedor, cliente=casa.cliente, taxi_dog=True, taxi_dog_valor_centavos=0)
    concluido = _hoje(
        casa, StatusAgendamento.CANCELADO, hora=7, reserva=reserva, profissional=casa.agenda.profissional_a
    )
    jorge = Profissional.objects.create(fornecedor=fornecedor, nome="Jorge", dirige=True)

    def parada(sentido, inicio, chegada, saida):
        viagem = ViagemTaxiDog.objects.create(
            fornecedor=fornecedor,
            veiculo=casa.agenda.veiculo_a,
            motorista=jorge,
            data=HOJE,
            sentido=sentido,
            janela_inicio=local(HOJE, *inicio),
            janela_fim=local(HOJE, *inicio) + datetime.timedelta(minutes=30),
        )
        return ParadaTaxiDog.objects.create(
            viagem=viagem,
            ordem=1,
            agendamento=concluido,
            janela_inicio=viagem.janela_inicio,
            janela_fim=viagem.janela_fim,
            chegada_real=chegada,
            saida_real=saida,
        )

    parada(SentidoViagem.IDA, (6, 0), local(HOJE, 6, 10), local(HOJE, 6, 15))  # "Com o pet"
    parada(SentidoViagem.VOLTA, (8, 30), local(HOJE, 8, 50) if entregue else None, local(HOJE, 8, 55) if entregue else None)

    if entregue:
        excluir_conta(casa.cliente, SENHA)
        assert _usuario(casa).email == ""
    else:
        with pytest.raises(ContaComPendencia) as recusa:
            excluir_conta(casa.cliente, SENHA)
        assert [r.reserva.pk for r in recusa.value.impedimentos.reservas] == [reserva.pk]
        _intacta(casa)


@pytest.mark.django_db
def test_o_atendimento_de_ontem_esquecido_em_andamento_nao_prende_a_conta(casa):
    """O corte é o dia do atendimento: depois da meia-noite, o pet esquecido em andamento
    é assunto do G142, e não prende a conta para sempre."""
    ontem = HOJE - datetime.timedelta(days=1)
    criar_agendamento(
        casa.agenda,
        local(ontem, 15),
        local(ontem, 16),
        reserva=casa.agenda.reserva_b_fixo,
        profissional=casa.agenda.profissional_b,
        status=StatusAgendamento.EM_ANDAMENTO,
    )

    assert reservas_que_impedem(casa.cliente) == []


@pytest.mark.django_db
@pytest.mark.parametrize(
    ("dia", "hora", "impede"),
    [(HOJE - datetime.timedelta(days=1), 23, False), (HOJE, 0, True)],
    ids=["ontem-23h", "hoje-0h"],
)
def test_a_borda_da_meia_noite(casa, dia, hora, impede):
    """O dia de parede do horário combinado: a meia-noite de hoje entra; as 23h de ontem,
    não (revisor de testes, 14/12/2026)."""
    criar_agendamento(
        casa.agenda,
        local(dia, hora),
        local(dia, hora, 59),
        reserva=casa.agenda.reserva_b_fixo,
        profissional=casa.agenda.profissional_b,
        status=StatusAgendamento.EM_ANDAMENTO,
    )

    assert bool(reservas_que_impedem(casa.cliente)) is impede


@pytest.mark.django_db
def test_o_dia_e_o_de_parede_e_nao_o_do_utc(casa, relogio):
    """Às 22h30 de parede já é amanhã em UTC: o atendimento das 21h de hoje, ainda em
    andamento, impede — o dia é o de parede (§4.3), não a data UTC do relógio."""
    relogio.momento = local(HOJE, 22, 30)
    hoje = _hoje(casa, StatusAgendamento.EM_ANDAMENTO, hora=21)

    assert [r.reserva.pk for r in reservas_que_impedem(casa.cliente)] == [hoje.reserva_id]


def _taxi_dog_de_hoje(casa, status, *, ida, volta=None):
    """Um banho de hoje com taxi dog: `ida` e `volta` são `(chegada, saida)` de cada
    parada (`None` = a parada não existe)."""
    from agendamentos.models import ParadaTaxiDog, SentidoViagem, ViagemTaxiDog
    from fornecedores.models import Profissional

    fornecedor = casa.agenda.fornecedor_a_fixo
    reserva = Reserva.objects.create(fornecedor=fornecedor, cliente=casa.cliente, taxi_dog=True, taxi_dog_valor_centavos=0)
    agendamento = _hoje(casa, status, hora=7, reserva=reserva, profissional=casa.agenda.profissional_a)
    jorge = Profissional.objects.create(fornecedor=fornecedor, nome="Jorge", dirige=True)
    for sentido, hora, marcas in ((SentidoViagem.IDA, 6, ida), (SentidoViagem.VOLTA, 8, volta)):
        if marcas is None:
            continue
        viagem = ViagemTaxiDog.objects.create(
            fornecedor=fornecedor,
            veiculo=casa.agenda.veiculo_a,
            motorista=jorge,
            data=HOJE,
            sentido=sentido,
            janela_inicio=local(HOJE, hora),
            janela_fim=local(HOJE, hora, 30),
        )
        ParadaTaxiDog.objects.create(
            viagem=viagem,
            ordem=1,
            agendamento=agendamento,
            janela_inicio=viagem.janela_inicio,
            janela_fim=viagem.janela_fim,
            chegada_real=marcas[0],
            saida_real=marcas[1],
        )
    return agendamento


@pytest.mark.django_db
@pytest.mark.parametrize(
    ("status", "ida", "volta", "impede"),
    [
        # Buscado e cancelado depois (o pet shop fechou o dia, o pet faleceu): o pet
        # ainda está com o pet shop até a volta — "buscado e não entregue", sem olhar o
        # status (G147 (f)).
        (StatusAgendamento.CANCELADO, (6, 6), None, True),
        # O motorista chegou na volta, mas ainda não entregou.
        (StatusAgendamento.CANCELADO, (6, 6), (8, None), True),
        # A ida ainda não saiu: o pet está em casa (o controle).
        (StatusAgendamento.CANCELADO, (None, None), (None, None), False),
    ],
    ids=["cancelado-depois-de-buscado", "volta-chegou-sem-entregar", "ida-sem-busca"],
)
def test_o_taxi_dog_impede_so_com_o_pet_fora_de_casa(casa, relogio, status, ida, volta, impede):
    relogio.momento = local(HOJE, 9)

    def marca(hora):
        return None if hora is None else local(HOJE, hora, 10)

    agendamento = _taxi_dog_de_hoje(
        casa,
        status,
        ida=tuple(marca(h) for h in ida),
        volta=None if volta is None else tuple(marca(h) for h in volta),
    )

    assert [r.reserva.pk for r in reservas_que_impedem(casa.cliente)] == ([agendamento.reserva_id] if impede else [])


@pytest.mark.django_db
def test_excluir_exige_a_senha(casa):
    with pytest.raises(SenhaIncorreta):
        excluir_conta(casa.cliente, "senha-errada")

    _intacta(casa)
    assert mail.outbox == []


@pytest.mark.django_db
@pytest.mark.parametrize("vinculo", ["membro", "is_staff", "is_superuser"])
def test_a_conta_que_tambem_e_da_equipe_nao_se_exclui_por_aqui(casa, vinculo):
    """Todo dono é também tutor (§17.11.19), e a equipe da plataforma entra no Admin com
    o mesmo `Usuario`: anonimizá-lo tiraria esse acesso."""
    _da_equipe(casa, vinculo)

    with pytest.raises(ContaDaEquipe):
        excluir_conta(casa.cliente, SENHA)

    _intacta(casa)


@pytest.mark.django_db
def test_o_email_vai_ao_endereco_de_antes_da_anonimizacao(casa, django_capture_on_commit_callbacks):
    """§16.4.1 item 2: lido antes de apagar; sai depois do commit — e só uma vez."""
    with django_capture_on_commit_callbacks(execute=True):
        excluir_conta(casa.cliente, SENHA)

    assert len(mail.outbox) == 1
    email = mail.outbox[0]
    assert email.to == [EMAIL]
    assert email.subject == "Sua conta foi excluída"
    texto = email.body
    assert "foi excluída em 16/09/2026" in texto
    assert "Se não foi você que pediu, fale com a equipe" in texto
    assert "recuper" not in texto.lower()  # sem prometer recuperação
    assert "Ana" not in texto and EMAIL not in texto


@pytest.mark.django_db
def test_o_email_nao_sai_antes_do_commit(casa, django_capture_on_commit_callbacks):
    """Uma exclusão que volta atrás não diz que excluiu: o e-mail espera o commit."""
    with django_capture_on_commit_callbacks(execute=False) as pendentes:
        excluir_conta(casa.cliente, SENHA)

    assert mail.outbox == [] and len(pendentes) == 1


@pytest.mark.django_db
def test_o_e_mail_que_falha_depois_do_commit_nao_derruba_a_tela(casa, logada, monkeypatch, django_capture_on_commit_callbacks):
    """§4.23: a conta já foi; a pessoa ainda precisa sair dela e ver o aviso. A falha
    vira log de erro (o `on_commit` robusto), não 500."""

    def quebrado(*args, **kwargs):
        raise RuntimeError("template quebrado")

    monkeypatch.setattr("agendamentos.services.exclusao_de_conta.render_to_string", quebrado)
    with django_capture_on_commit_callbacks(execute=True):
        resposta = logada.post(reverse("excluir_conta"), {"senha": SENHA}, follow=True)

    assert MENSAGEM_CONTA_EXCLUIDA in resposta.content.decode()
    assert "_auth_user_id" not in logada.session
    assert _usuario(casa).email == ""


@pytest.mark.django_db
def test_pela_tela_o_e_mail_sai_uma_vez(casa, logada, django_capture_on_commit_callbacks):
    with django_capture_on_commit_callbacks(execute=True):
        logada.post(reverse("excluir_conta"), {"senha": SENHA})

    assert [m.to for m in mail.outbox] == [[EMAIL]]


@pytest.mark.django_db
def test_excluir_de_novo_nao_faz_nada(casa, django_capture_on_commit_callbacks):
    """O duplo toque: a segunda vez a senha já não confere, e nada sai de novo."""
    with django_capture_on_commit_callbacks(execute=True):
        excluir_conta(casa.cliente, SENHA)
        with pytest.raises(SenhaIncorreta):
            excluir_conta(PerfilCliente.objects.select_related("user").get(pk=casa.cliente.pk), SENHA)

    assert len(mail.outbox) == 1


@pytest.mark.django_db
def test_conta_sem_email_e_excluida_sem_aviso(casa, django_capture_on_commit_callbacks):
    Usuario.objects.filter(pk=casa.usuario.pk).update(email="")
    casa.cliente.user.refresh_from_db()

    with django_capture_on_commit_callbacks(execute=True):
        excluir_conta(casa.cliente, SENHA)

    assert mail.outbox == []
    assert PerfilCliente.objects.get(pk=casa.cliente.pk).telefone == ""


@pytest.mark.django_db
def test_anonimizar_duas_contas_nao_colide(casa):
    """A31: a unicidade do celular é parcial — duas contas com `telefone=""` convivem, e
    o celular de verdade continua único (controle)."""
    bia = conta_tutor.criar_conta_tutor("Bia Lima", "11987654321", "bia.lima@email.com", SENHA)

    excluir_conta(casa.cliente, SENHA)
    excluir_conta(PerfilCliente.objects.get(user=bia), SENHA)

    assert PerfilCliente.objects.filter(telefone="").count() == 2
    PerfilCliente.objects.create(user=Usuario.objects.create_user(username="carla"), telefone="11955554444")
    with deve_falhar_com(UniqueViolation, "perfil_cliente_telefone_unico"):
        PerfilCliente.objects.create(user=Usuario.objects.create_user(username="duda"), telefone="11955554444")


@pytest.mark.django_db
def test_o_celular_e_o_email_ficam_livres_para_uma_conta_nova(casa):
    excluir_conta(casa.cliente, SENHA)

    nova = conta_tutor.criar_conta_tutor("Ana Souza", CELULAR, EMAIL, SENHA)

    assert PerfilCliente.objects.get(user=nova).telefone == CELULAR


@pytest.mark.django_db
@pytest.mark.parametrize("identificador", [EMAIL, CELULAR, "tutor"])
def test_a_conta_excluida_nao_entra_mais(casa, identificador):
    excluir_conta(casa.cliente, SENHA)

    resposta = Client().post(reverse("entrar"), {"username": identificador, "password": SENHA})

    assert "_auth_user_id" not in resposta.client.session


# ═══════════════════════ A tela ═══════════════════════


@pytest.fixture
def logada(casa, client):
    client.force_login(casa.usuario)
    return client


@pytest.mark.django_db
def test_minha_conta_tem_excluir_conta_no_fim(logada):
    html = logada.get(reverse("minha_conta")).content.decode()

    assert html.index("Sair") < html.index("Excluir conta")
    assert reverse("excluir_conta") in html
    assert "Apaga seus dados pessoais. Não dá para desfazer." in html


@pytest.mark.django_db
def test_a_confirmacao_diz_o_que_acontece_e_pede_a_senha(logada):
    texto = _texto(logada.get(reverse("excluir_conta")).content.decode())

    assert "Excluir sua conta?" in texto
    assert "Seus dados pessoais serão apagados: nome, celular, e-mail, endereços, observações e os pets que nunca foram atendidos." in texto
    assert "O histórico dos atendimentos fica com os pet shops, sem o seu nome. O pet que já foi atendido continua com o pet shop, sem as observações." in texto
    assert "Não dá para desfazer." in texto
    assert "Digite sua senha para confirmar" in texto
    assert "Excluir minha conta" in texto


@pytest.mark.django_db
def test_senha_errada_na_tela_nao_exclui(casa, logada):
    resposta = logada.post(reverse("excluir_conta"), {"senha": "senha-errada"})

    assert resposta.status_code == 200
    assert "Senha incorreta." in resposta.content.decode()
    _intacta(casa)


@pytest.mark.django_db
def test_excluida_a_pessoa_sai_da_conta_na_hora_e_ve_o_aviso(casa, logada):
    resposta = logada.post(reverse("excluir_conta"), {"senha": SENHA}, follow=True)

    assert resposta.redirect_chain[0][0] == reverse("inicio")  # a tela inicial (que leva à busca)
    assert MENSAGEM_CONTA_EXCLUIDA in resposta.content.decode()
    assert "_auth_user_id" not in logada.session
    assert _usuario(casa).email == ""


@pytest.mark.django_db
def test_a_outra_sessao_aberta_da_conta_cai_junto(casa, logada):
    """A senha inutilizável muda o hash que a sessão guarda (`get_session_auth_hash`)."""
    outro_aparelho = Client()
    outro_aparelho.force_login(casa.usuario)

    excluir_conta(casa.cliente, SENHA)

    assert outro_aparelho.get(reverse("minha_conta")).status_code == 302


@pytest.mark.django_db
def test_as_reservas_que_impedem_aparecem_com_a_saida_de_cada_uma(casa, logada):
    """Quadro 25: confirmada → *"Cancelar ou remarcar"*; aguardando Pix → *"Cancelar
    (sem custo)"*, com o prazo do Pix. Nada é excluído, nem pelo POST."""
    confirmada = _futuro(casa, StatusAgendamento.AGENDADO)
    no_pix = _futuro(
        casa,
        StatusAgendamento.AGUARDANDO_PAGAMENTO,
        reserva=Reserva.objects.create(fornecedor=casa.agenda.fornecedor_a_fixo, cliente=casa.cliente),
    )
    no_pix.inicio, no_pix.fim = local(DIA + datetime.timedelta(days=2), 9), local(DIA + datetime.timedelta(days=2), 10)
    Agendamento.objects.filter(pk=no_pix.pk).update(inicio=no_pix.inicio, fim=no_pix.fim, profissional=casa.agenda.profissional_a)

    html = logada.get(reverse("excluir_conta")).content.decode()
    texto = _texto(html)

    assert "Ainda não dá para excluir a conta" in texto
    assert "Você tem 2 reservas marcadas. Cancele antes de excluir a conta." in texto
    assert reverse("meu_agendamento", args=[confirmada.reserva.uuid]) in html
    assert reverse("cancelar_reserva", args=[no_pix.reserva.uuid]) in html
    assert texto.index("Cancelar ou remarcar") < texto.index("Cancelar (sem custo)")
    assert "pague até as 9h20" in texto  # 9h + PIX_PRAZO_MINUTOS (20)
    assert "Digite sua senha" not in texto

    logada.post(reverse("excluir_conta"), {"senha": SENHA})
    _intacta(casa)


@pytest.mark.django_db
def test_com_atendimento_hoje_a_tela_diz_a_partir_de_quando(casa, logada):
    """A94 — o atendimento de hoje não se cancela: a tela diz até quando espera (a
    meia-noite, nunca *"quando o pet voltar"*, que o sistema não sabe) e leva ao
    agendamento; a reserva futura, ao lado, segue com o *"Cancele antes"* (o controle).
    Texto provisório, sem mock (G147 (b))."""
    hoje = _hoje(casa, StatusAgendamento.EM_ANDAMENTO)
    futura = _futuro(casa, StatusAgendamento.AGENDADO, reserva=Reserva.objects.create(fornecedor=casa.agenda.fornecedor_b_fixo, cliente=casa.cliente))

    html = logada.get(reverse("excluir_conta")).content.decode()
    texto = _texto(html)

    assert "Ainda não dá para excluir a conta" in texto
    assert "Você tem um atendimento hoje. Dá para excluir a conta a partir de amanhã." in texto
    assert "Você tem uma reserva marcada. Cancele antes de excluir a conta." in texto
    assert texto.count("Ver o agendamento") == 1 and texto.count("Cancelar ou remarcar") == 1
    assert reverse("meu_agendamento", args=[hoje.reserva.uuid]) in html
    assert reverse("meu_agendamento", args=[futura.reserva.uuid]) in html
    assert "Digite sua senha" not in texto


@pytest.mark.django_db
def test_no_limite_de_tentativas_a_tela_com_reserva_diz_por_que(casa, logada, monkeypatch):
    """A95 — o 429 da tela com reserva que impede também traz a linha do limite (revisor
    de código, 14/12/2026): sem ela, a tela parece a de sempre e o status é 429. O GET não
    conta (o controle): três aberturas seguidas, e o primeiro POST ainda passa."""
    from nucleo.parametros import REGISTRO, Parametro

    monkeypatch.setitem(REGISTRO, "LIMITE_MINHA_CONTA_POR_USUARIO", Parametro(1, "teste", "teste"))
    _futuro(casa, StatusAgendamento.AGENDADO)
    for _ in range(3):
        assert logada.get(reverse("excluir_conta")).status_code == 200
    assert logada.post(reverse("excluir_conta"), {"senha": SENHA}).status_code == 200

    resposta = logada.post(reverse("excluir_conta"), {"senha": SENHA})

    assert resposta.status_code == 429
    texto = _texto(resposta.content.decode())
    assert "Muitas tentativas. Tente de novo em" in texto
    assert "Você tem uma reserva marcada. Cancele antes de excluir a conta." in texto
    _intacta(casa)


@pytest.mark.django_db
def test_uma_reserva_so_fica_no_singular(casa, logada):
    _futuro(casa, StatusAgendamento.AGENDADO)

    assert "Você tem uma reserva marcada." in _texto(logada.get(reverse("excluir_conta")).content.decode())


@pytest.mark.django_db
@pytest.mark.parametrize("vinculo", ["membro", "is_staff", "is_superuser"])
def test_a_tela_da_conta_da_equipe_manda_falar_com_a_equipe(casa, logada, vinculo):
    _da_equipe(casa, vinculo)

    texto = _texto(logada.get(reverse("excluir_conta")).content.decode())

    assert "Este login também entra no painel de um pet shop." in texto
    assert "Digite sua senha" not in texto
    logada.post(reverse("excluir_conta"), {"senha": SENHA})
    _intacta(casa)


@pytest.mark.django_db
def test_quem_nao_e_tutor_nao_abre_a_tela(casa, client):
    client.force_login(Usuario.objects.create_user(username="visitante"))

    assert client.get(reverse("excluir_conta")).status_code == 403


# ═══════════════════════ G39 (b): o número no `Endereco.clean()` ═══════════════════════


@pytest.mark.django_db
@pytest.mark.parametrize("numero", ["", "   "])
def test_endereco_sem_numero_e_recusado_pelo_clean_da_linha(casa, numero):
    """§4.1.1: regra da própria linha, sem consulta — mora no `Model.clean()`."""
    endereco = Endereco(cliente=casa.cliente, cep="09000000", logradouro="Rua", numero=numero)

    with pytest.raises(ValidationError) as erro:
        endereco.full_clean()

    assert "numero" in erro.value.message_dict


@pytest.mark.django_db
def test_s_n_passa_pelo_clean_da_linha(casa):
    Endereco(cliente=casa.cliente, cep="09000000", logradouro="Rua", numero="S/N").full_clean()


@pytest.mark.django_db
def test_o_servico_e_o_admin_usam_o_mesmo_clean(casa):
    """As duas portas: o serviço recusa pelo mesmo `clean()` (`validar_numero`), e o
    formulário do Admin pelo `full_clean()`, com a mesma mensagem."""
    from contas.admin import EnderecoForm
    from contas.models import MENSAGEM_NUMERO_OBRIGATORIO
    from contas.services import NumeroObrigatorio, validar_numero

    with pytest.raises(NumeroObrigatorio, match="S/N"):
        validar_numero("  ")
    formulario = EnderecoForm(
        data={"cliente": casa.cliente.pk, "cep": "09000000", "logradouro": "Rua", "numero": "  ", "padrao": False}
    )
    assert not formulario.is_valid()
    assert formulario.errors["numero"] == [MENSAGEM_NUMERO_OBRIGATORIO]



# ═══════════════════════ Como o pet shop vê a conta excluída ═══════════════════════


@pytest.mark.django_db
def test_o_nome_de_exibicao_da_conta_excluida(casa):
    """Dúvida 3 (decisão da Thábata, 14/12/2026): *"Conta excluída"*, nunca o
    `conta-excluida-…`. A conta só inativa (sem exclusão) segue com o nome."""
    assert _usuario(casa).nome_de_exibicao() == "Ana Souza"
    Usuario.objects.filter(pk=casa.usuario.pk).update(is_active=False)
    assert _usuario(casa).primeiro_nome_de_exibicao() == "Ana"
    Usuario.objects.filter(pk=casa.usuario.pk).update(is_active=True)

    excluir_conta(casa.cliente, SENHA)

    usuario = _usuario(casa)
    assert usuario.nome_de_exibicao() == usuario.primeiro_nome_de_exibicao() == NOME_CONTA_EXCLUIDA
    assert str(PerfilCliente.objects.get(pk=casa.cliente.pk)) == NOME_CONTA_EXCLUIDA


@pytest.mark.django_db
def test_a_agenda_do_pet_shop_mostra_conta_excluida_sem_ligar(casa, client):
    """O pet da conta excluída ainda na agenda — o de ontem, esquecido em `AGENDADO`
    (o de hoje impede a exclusão até a meia-noite, A94): o cartão diz *"Conta
    excluída"* e não tem o "Ligar"."""
    ontem = HOJE - datetime.timedelta(days=1)
    criar_agendamento(
        casa.agenda,
        AGORA - datetime.timedelta(days=1, hours=1),
        AGORA - datetime.timedelta(days=1, minutes=30),
        reserva=casa.agenda.reserva_a_fixo,
        profissional=casa.agenda.profissional_a,
        status=StatusAgendamento.AGENDADO,
    )
    client.force_login(casa.agenda.membro_dono_a.user)
    antes = client.get("/painel/agenda/", {"dia": ontem.isoformat()}).content.decode()
    assert "Ana" in antes and "data-ligar" in antes

    excluir_conta(casa.cliente, SENHA)

    html = client.get("/painel/agenda/", {"dia": ontem.isoformat()}).content.decode()
    assert NOME_CONTA_EXCLUIDA in html
    assert "conta-excluida-" not in html
    assert "data-ligar" not in html
