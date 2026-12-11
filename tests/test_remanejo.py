"""E2.5 — remanejo do recurso (§10.2, §10.7, §10.10 decisão 4).

Duas garantias, e as duas têm controle: o `DEFERRABLE` do §10.2 é o que compra
a TROCA de dois recursos sobrepostos (e o controle mostra que, conferindo a
cada passo, ela seria recusada); e o remanejo mexe no recurso e em mais nada —
`inicio`, `fim` e `parada_movel` saem de lá como entraram.

⚠️ A conferência acontece DENTRO do serviço (`SET CONSTRAINTS … IMMEDIATE` no
fim do lote). É isso que faz a colisão virar a mensagem do §10.6 em vez de
estourar no COMMIT de quem chama — no Admin, um 500.
"""

import datetime

import pytest
from django.contrib import admin
from django.contrib.auth import get_user_model
from django.db import transaction
from django.urls import reverse

from agendamentos.admin import AgendamentoAdmin, CAMPOS_DO_AGENDAMENTO
from agendamentos.models import Agendamento, AgendamentoEvento, AtorTipo, Origem, Reserva, StatusAgendamento, TipoEvento
from agendamentos.services.eventos import transicionar
from agendamentos.services.parada_movel import desativar_van
from agendamentos.services.pix_do_fornecedor import receber_pix
from agendamentos.services.remanejo import RemanejoInvalido, conferir_remanejo, remanejar, remanejar_em_lote
from agendamentos.services.reserva import MENSAGEM_HORARIO_OCUPADO, HorarioOcupado
from fornecedores.models import Fornecedor, Profissional, Van
from tests.apoio_agenda import corrida, criar_agendamento, travado_por_outra_conexao


def as_(hora, minuto=0):
    """Um instante fixo em UTC (§4.3) — 21/09/2026, uma segunda-feira."""
    return datetime.datetime(2026, 9, 21, hora, minuto, tzinfo=datetime.UTC)


def mover(agendamento, recurso):
    """O ator padrão: o dono, remanejando a própria agenda."""
    return remanejar(agendamento, recurso, ator_user=None, ator_tipo=AtorTipo.FORNECEDOR, origem=Origem.FORNECEDOR)


def mover_em_lote(pares):
    return remanejar_em_lote(pares, ator_user=None, ator_tipo=AtorTipo.FORNECEDOR, origem=Origem.FORNECEDOR)


@pytest.fixture
def no_fixo(agenda):
    """Um atendimento AGENDADO com a Amanda, das 14h às 15h."""
    return criar_agendamento(
        agenda, as_(14), as_(15), profissional=agenda.profissional_a, status=StatusAgendamento.AGENDADO
    )


@pytest.fixture
def van2(agenda):
    return Van.objects.create(fornecedor=agenda.fornecedor_a_movel, apelido="Van 2", placa="AAA0A02")


@pytest.fixture
def no_movel(agenda):
    """Um atendimento na van A, preso à parada da fixture `agenda`."""
    return criar_agendamento(
        agenda,
        as_(14),
        as_(15),
        van=agenda.van_a,
        parada_movel=agenda.parada_a,
        reserva=agenda.reserva_a_movel,
        status=StatusAgendamento.AGENDADO,
    )


# ─── O caminho certo ───


@pytest.mark.django_db
def test_remanejar_troca_o_profissional_e_grava_o_evento(agenda, no_fixo):
    mover(no_fixo, agenda.profissional_a2)

    no_fixo.refresh_from_db()
    assert no_fixo.profissional == agenda.profissional_a2
    [evento] = no_fixo.eventos.all()
    assert (evento.tipo, evento.de_status, evento.para_status) == (TipoEvento.REMANEJADO, None, None)
    assert evento.dados == {
        "recurso": "profissional",
        "de": agenda.profissional_a.pk,
        "para": agenda.profissional_a2.pk,
    }


@pytest.mark.django_db
def test_remanejar_troca_a_van_e_grava_o_evento(agenda, no_movel, van2):
    mover(no_movel, van2)

    no_movel.refresh_from_db()
    assert no_movel.van == van2
    assert no_movel.eventos.get().dados == {"recurso": "van", "de": agenda.van_a.pk, "para": van2.pk}


@pytest.mark.django_db
def test_remanejo_nao_altera_inicio_fim_nem_parada(agenda, no_movel, van2):
    """§10.10, decisão 4 — mudar o horário combinado é REMARCAÇÃO (§3.7.6), e
    fica fora da E2. Aqui a garantia é estrutural: esses campos não entram no
    `update_fields`."""
    antes = (no_movel.inicio, no_movel.fim, no_movel.parada_movel_id, no_movel.status)

    mover(no_movel, van2)

    no_movel.refresh_from_db()
    assert (no_movel.inicio, no_movel.fim, no_movel.parada_movel_id, no_movel.status) == antes


@pytest.mark.django_db
def test_remanejo_de_van_zera_o_atraso_de_trajeto(agenda, no_movel, van2):
    """T-026, Dúvida 4 — o "+15/+30/+45" é o trajeto da van antiga; na van nova
    ele não vale, e a previsão do pet não pode carregar o atraso de outra rota."""
    Agendamento.objects.filter(pk=no_movel.pk).update(atraso_trajeto_minutos=30)

    mover(no_movel, van2)

    no_movel.refresh_from_db()
    assert (no_movel.van, no_movel.atraso_trajeto_minutos) == (van2, 0)


@pytest.mark.django_db
def test_remanejar_para_o_mesmo_recurso_e_no_op_sem_evento(agenda, no_fixo):
    """Salvar o form do Admin sem tocar no campo não é erro — e não é mudança,
    então não vira linha no log."""
    mover(no_fixo, agenda.profissional_a)

    assert no_fixo.eventos.count() == 0


# ─── d — é o DEFERRED que compra a troca, e o controle prova ───


@pytest.fixture
def dois_sobrepostos(agenda):
    """Dois atendimentos às 14h, um em cada profissional: trocá-los passa por
    um estado intermediário em que os dois estão no mesmo."""
    a = criar_agendamento(
        agenda, as_(14), as_(15), profissional=agenda.profissional_a, status=StatusAgendamento.AGENDADO
    )
    b = criar_agendamento(
        agenda, as_(14), as_(15), profissional=agenda.profissional_a2, status=StatusAgendamento.AGENDADO
    )
    return a, b


@pytest.mark.django_db
def test_troca_de_dois_sobrepostos_num_lote_passa(agenda, dois_sobrepostos):
    """§10.2 "Por que DEFERRABLE" — a conferência espera o fim do lote, e o
    estado final é válido. Dois eventos, um por agendamento."""
    a, b = dois_sobrepostos

    mover_em_lote([(a, agenda.profissional_a2), (b, agenda.profissional_a)])

    a.refresh_from_db()
    b.refresh_from_db()
    assert (a.profissional, b.profissional) == (agenda.profissional_a2, agenda.profissional_a)
    assert AgendamentoEvento.objects.filter(tipo=TipoEvento.REMANEJADO).count() == 2


@pytest.mark.django_db
def test_controle_a_mesma_troca_em_duas_chamadas_e_recusada(agenda, dois_sobrepostos):
    """O controle do teste acima: fora do lote, cada `remanejar` confere no fim
    de si mesmo — e o primeiro passo já é a colisão. Sem ele, "a troca passa"
    passaria mesmo que a conferência nunca acontecesse."""
    a, b = dois_sobrepostos

    with pytest.raises(HorarioOcupado) as excinfo:
        mover(a, agenda.profissional_a2)

    assert str(excinfo.value) == MENSAGEM_HORARIO_OCUPADO
    a.refresh_from_db()
    assert a.profissional == agenda.profissional_a
    assert AgendamentoEvento.objects.count() == 0


@pytest.mark.django_db
def test_remanejar_para_recurso_ocupado_da_a_mensagem_do_10_6(agenda, no_fixo):
    """§10.6 — nunca "erro interno"; a tela recarrega a grade."""
    criar_agendamento(
        agenda, as_(14, 30), as_(15, 30), profissional=agenda.profissional_a2, status=StatusAgendamento.AGENDADO
    )

    with pytest.raises(HorarioOcupado) as excinfo:
        mover(no_fixo, agenda.profissional_a2)

    assert str(excinfo.value) == MENSAGEM_HORARIO_OCUPADO


@pytest.mark.django_db
def test_recurso_livre_na_borda_adjacente_e_aceito(agenda, no_fixo):
    """Controle da borda `[)` (§10.2): 15h–16h encosta em 14h–15h e não
    sobrepõe — a trava não pode ser mais rígida que a grade."""
    criar_agendamento(
        agenda, as_(15), as_(16), profissional=agenda.profissional_a2, status=StatusAgendamento.AGENDADO
    )

    mover(no_fixo, agenda.profissional_a2)

    no_fixo.refresh_from_db()
    assert no_fixo.profissional == agenda.profissional_a2


# ─── d — aptidão do recurso ───


@pytest.mark.django_db
def test_van_inativa_e_recusada(agenda, no_movel, van2):
    Van.objects.filter(pk=van2.pk).update(ativa=False)

    with pytest.raises(RemanejoInvalido) as excinfo:
        mover(no_movel, van2)

    assert "desativada" in str(excinfo.value)


@pytest.mark.django_db
def test_van_de_outro_fornecedor_e_recusada(agenda, no_movel):
    with pytest.raises(RemanejoInvalido) as excinfo:
        mover(no_movel, agenda.van_b)

    assert "outro pet shop" in str(excinfo.value)


@pytest.mark.django_db
def test_profissional_de_outro_fornecedor_e_recusado(agenda, no_fixo):
    with pytest.raises(RemanejoInvalido) as excinfo:
        mover(no_fixo, agenda.profissional_b)

    assert "outro pet shop" in str(excinfo.value)


@pytest.mark.django_db
def test_profissional_inativo_e_recusado(agenda, no_fixo):
    Profissional.objects.filter(pk=agenda.profissional_a2.pk).update(ativo=False)

    with pytest.raises(RemanejoInvalido):
        mover(no_fixo, agenda.profissional_a2)


@pytest.mark.django_db
def test_motorista_e_recusado(agenda, no_fixo):
    """§3.2 — a função é exclusiva: quem dirige não dá banho."""
    motorista = Profissional.objects.create(
        fornecedor=agenda.fornecedor_a_fixo, nome="Carlos", funcao=Profissional.Funcao.DIRIGE
    )

    with pytest.raises(RemanejoInvalido) as excinfo:
        mover(no_fixo, motorista)

    assert "motorista" in str(excinfo.value)


@pytest.mark.django_db
def test_van_num_fornecedor_fixo_e_recusada(agenda, no_fixo):
    """§3.5.5.4 — profissional e van são o mesmo papel em tipos diferentes de
    fornecedor; trocar um pelo outro bateria no CHECK `agendamento_um_recurso`."""
    with pytest.raises(RemanejoInvalido) as excinfo:
        mover(no_fixo, agenda.van_a)

    assert "não bate com o pet shop" in str(excinfo.value)


@pytest.mark.django_db
def test_profissional_num_fornecedor_movel_e_recusado(agenda, no_movel):
    with pytest.raises(RemanejoInvalido):
        mover(no_movel, agenda.profissional_a)


@pytest.mark.django_db
def test_recurso_que_nao_e_nem_van_nem_profissional_e_recusado(agenda, no_fixo):
    with pytest.raises(RemanejoInvalido):
        mover(no_fixo, agenda.pet)


@pytest.mark.django_db
@pytest.mark.parametrize(
    "status", [StatusAgendamento.CANCELADO, StatusAgendamento.CONCLUIDO, StatusAgendamento.NAO_COMPARECEU]
)
def test_agendamento_fora_de_pe_nao_se_remaneja(agenda, no_fixo, status):
    Agendamento.objects.filter(pk=no_fixo.pk).update(status=status)

    with pytest.raises(RemanejoInvalido) as excinfo:
        mover(no_fixo, agenda.profissional_a2)

    assert "não está mais de pé" in str(excinfo.value)


# ─── Admin: as duas portas passam pelo serviço ───


class _Requisicao:
    """O que o Admin usa daqui: `request.user`, para as permissões dos widgets
    de relação e para o ator do evento."""

    def __init__(self, user):
        self.user = user


@pytest.fixture
def requisicao(db):
    """Um admin de verdade: o `ator_user` do evento é FK, não pode ser dublê.

    Sem senha nenhuma, de propósito — o teste entra por `force_login`, e
    literal de senha em código é o que o `.githooks/grep-segredo.py` (§4.1)
    barra no commit, com razão."""
    return _Requisicao(get_user_model().objects.create_superuser(username="admin_teste"))


def form_do_admin(requisicao, agendamento, data):
    """O form como o Admin o monta — com os readonly já fora dele."""
    site = AgendamentoAdmin(Agendamento, admin.site)
    Form = site.get_form(requisicao, obj=agendamento, change=True)
    return Form(data=data, instance=agendamento)


@pytest.mark.django_db
def test_admin_nao_cria_e_nao_apaga_agendamento(agenda):
    """Criar por aqui seria uma segunda porta em volta de `criar_reserva` e das
    travas da E2.4; apagar contraria §16.4."""
    site = AgendamentoAdmin(Agendamento, admin.site)

    assert site.has_add_permission(None) is False
    assert site.has_delete_permission(None) is False


@pytest.mark.django_db
def test_admin_deixa_editar_so_o_recurso(agenda, no_fixo, no_movel):
    """É o readonly que garante estruturalmente "remanejo nunca muda horário" —
    e que `status` tem uma porta só, que é `transicionar`."""
    site = AgendamentoAdmin(Agendamento, admin.site)

    no_fixo_readonly = site.get_readonly_fields(None, no_fixo)
    assert "profissional" not in no_fixo_readonly
    assert {"inicio", "fim", "parada_movel", "status", "confirmacao", "van"} <= set(no_fixo_readonly)

    assert "van" not in site.get_readonly_fields(None, no_movel)
    assert set(CAMPOS_DO_AGENDAMENTO) - {"van"} == set(site.get_readonly_fields(None, no_movel))


@pytest.mark.django_db
def test_form_do_admin_aceita_o_recurso_livre(agenda, no_fixo, requisicao):
    form = form_do_admin(requisicao, no_fixo, {"profissional": agenda.profissional_a2.pk})

    assert form.is_valid(), form.errors


@pytest.mark.django_db
def test_form_do_admin_devolve_o_10_6_no_campo_em_vez_de_500(agenda, no_fixo, requisicao):
    criar_agendamento(
        agenda, as_(14), as_(15), profissional=agenda.profissional_a2, status=StatusAgendamento.AGENDADO
    )

    form = form_do_admin(requisicao, no_fixo, {"profissional": agenda.profissional_a2.pk})

    assert not form.is_valid()
    assert form.errors["profissional"] == [MENSAGEM_HORARIO_OCUPADO]


@pytest.mark.django_db
def test_form_do_admin_recusa_motorista_no_campo(agenda, no_fixo, requisicao):
    motorista = Profissional.objects.create(
        fornecedor=agenda.fornecedor_a_fixo, nome="Carlos", funcao=Profissional.Funcao.DIRIGE
    )

    form = form_do_admin(requisicao, no_fixo, {"profissional": motorista.pk})

    assert not form.is_valid()
    assert "motorista" in form.errors["profissional"][0]


@pytest.mark.django_db
def test_form_do_admin_recusa_esvaziar_o_recurso(agenda, no_fixo, requisicao):
    form = form_do_admin(requisicao, no_fixo, {"profissional": ""})

    assert not form.is_valid()
    assert "remanejar não é esvaziar" in form.errors["profissional"][0]


@pytest.mark.django_db
def test_save_model_do_admin_passa_pelo_servico(agenda, no_fixo, requisicao):
    """Nunca `obj.save()`: é pelo serviço que vêm os locks e o evento — e o
    `ator_tipo=ADMIN` com `origem=PLATAFORMA` é a linha do §3.7.4."""
    form = form_do_admin(requisicao, no_fixo, {"profissional": agenda.profissional_a2.pk})
    assert form.is_valid(), form.errors

    AgendamentoAdmin(Agendamento, admin.site).save_model(requisicao, form.instance, form, change=True)

    no_fixo.refresh_from_db()
    assert no_fixo.profissional == agenda.profissional_a2
    evento = no_fixo.eventos.get()
    assert (evento.tipo, evento.ator_tipo, evento.origem) == (TipoEvento.REMANEJADO, AtorTipo.ADMIN, Origem.PLATAFORMA)
    assert evento.ator_user == requisicao.user


# ─── Concorrência real: a van não some debaixo de um atendimento ───


@pytest.mark.django_db(transaction=True, serialized_rollback=True)
def test_concorrencia_remanejo_espera_o_lock_de_desativar_van(agenda, no_movel, van2):
    """§10.9 — `desativar_van` trava Fornecedor → Van; o remanejo trava a mesma
    Van. t2 ESPERA e, quando acorda, lê a linha fresca: inativa. Sem o lock ele
    leria `ativa=True` e mandaria um atendimento para uma van desativada."""
    de_t1, de_t2 = corrida(lambda: desativar_van(van2), lambda: mover(no_movel, van2))

    assert isinstance(de_t1, Van)
    assert isinstance(de_t2, RemanejoInvalido), de_t2
    no_movel.refresh_from_db()
    assert no_movel.van == agenda.van_a


@pytest.mark.django_db
def test_conferir_remanejo_nao_escreve_nada(agenda, no_fixo):
    """A conferência do form é só leitura — quem escreve é `remanejar`."""
    conferir_remanejo(no_fixo, agenda.profissional_a2)

    no_fixo.refresh_from_db()
    assert no_fixo.profissional == agenda.profissional_a
    assert AgendamentoEvento.objects.count() == 0


@pytest.mark.django_db
def test_telas_do_admin_abrem(client, agenda, no_fixo, requisicao):
    """Fumaça: `list_display`, `list_select_related` e o readonly dinâmico só
    quebram quando alguém abre a tela — e ninguém abre o Admin num teste
    unitário. O log entra como leitura pura, sem botão de adicionar."""
    client.force_login(requisicao.user)

    for nome in ("agendamentos_agendamento", "agendamentos_agendamentoevento"):
        assert client.get(reverse(f"admin:{nome}_changelist")).status_code == 200

    mudanca = client.get(reverse("admin:agendamentos_agendamento_change", args=[no_fixo.pk]))
    assert mudanca.status_code == 200


@pytest.mark.django_db(transaction=True, serialized_rollback=True)
def test_conferir_remanejo_segura_o_agendamento_contra_transicao_concorrente(agenda, no_fixo):
    """§10.9, §10.6 — o furo que a ultrareview da E2 apontou.

    `_post_clean` do `AgendamentoForm` chama `conferir_remanejo` e o lock
    obtido ali tem que valer até o commit do `save_model`. Se ele travar apenas
    o RECURSO, a linha do `Agendamento` fica solta: uma transição concorrente
    (cliente cancela, worker marca `NAO_COMPARECEU`, outro admin) comita no
    intervalo, e `_remanejar_um` relê a linha fresca, vê o status fora de
    `STATUS_ATIVOS` e levanta `RemanejoInvalido` DE DENTRO do `save_model` —
    onde ninguém pega, e o Admin devolve 500 contra §10.6.

    É o contraste com `ParadaMovelForm` e `VanForm`, seguros porque
    `conferir_parada`/`conferir_desativacao_van` travam a MESMA linha que vai
    ser salva, desde o `clean()`.

    `corrida` já exige que t2 esteje parada num lock: se a conferência não
    segurar o agendamento, `transicionar` passa reto e o teste falha ali.
    """
    de_t1, de_t2 = corrida(
        lambda: conferir_remanejo(no_fixo, agenda.profissional_a2),
        lambda: transicionar(
            no_fixo,
            StatusAgendamento.CANCELADO,
            ator_user=None,
            ator_tipo=AtorTipo.CLIENTE,
            origem=Origem.CLIENTE,
        ),
    )

    assert de_t1 == "profissional"  # a conferência passou, e segurou
    assert isinstance(de_t2, Agendamento)  # o cancelamento entrou DEPOIS, na fila
    no_fixo.refresh_from_db()
    assert no_fixo.status == StatusAgendamento.CANCELADO


# ─── G111 (b), T-026: o remanejo trava só o agendamento ───


@pytest.mark.django_db(transaction=True, serialized_rollback=True)
def test_remanejo_nao_trava_a_reserva_nem_o_fornecedor(agenda, no_movel, van2):
    """§10.7 — o *"Recebi o Pix"* trava Reserva → Agendamento. Se o remanejo
    travasse a reserva pelo join do `select_related` (Van → Agendamento →
    Reserva), a ordem ficaria invertida e os dois se travariam um ao outro.
    `of=("self",)`: com o remanejo em curso, a reserva e o fornecedor seguem
    livres para outra conexão."""
    with transaction.atomic():
        conferir_remanejo(no_movel, van2)
        assert travado_por_outra_conexao(Agendamento, no_movel.pk)
        assert not travado_por_outra_conexao(Reserva, no_movel.reserva_id)
        assert not travado_por_outra_conexao(Fornecedor, agenda.fornecedor_a_movel.pk)

    with transaction.atomic():
        mover(no_movel, van2)
        assert not travado_por_outra_conexao(Reserva, no_movel.reserva_id)
        assert not travado_por_outra_conexao(Fornecedor, agenda.fornecedor_a_movel.pk)


@pytest.mark.django_db(transaction=True, serialized_rollback=True)
def test_concorrencia_recebi_o_pix_e_remanejo_terminam_os_dois(agenda, van2):
    """O dono confirma o Pix enquanto outro toque remaneja o mesmo pet. O Pix
    trava a reserva e o agendamento; o remanejo espera o agendamento e, quando
    acorda, troca a van do atendimento já AGENDADO. Sem deadlock, sem 500."""
    pendente = criar_agendamento(
        agenda,
        as_(14),
        as_(15),
        van=agenda.van_a,
        parada_movel=agenda.parada_a,
        reserva=agenda.reserva_a_movel,
        status=StatusAgendamento.AGUARDANDO_PAGAMENTO,
    )

    de_t1, de_t2 = corrida(
        lambda: receber_pix(agenda.membro_dono_a, agenda.reserva_a_movel.uuid),
        lambda: mover(pendente, van2),
    )

    assert isinstance(de_t1, list), de_t1
    assert isinstance(de_t2, Agendamento), de_t2
    pendente.refresh_from_db()
    assert (pendente.status, pendente.van) == (StatusAgendamento.AGENDADO, van2)
