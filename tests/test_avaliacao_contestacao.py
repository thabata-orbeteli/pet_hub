"""Avaliação do pet shop e contestação do não comparecimento (T-034).

`docs/arch/telas.md` §17.11.7, §17.11.16 · `cancelamentos.md` §4.2, §6.3, §8.1 ·
`tutor-agendamentos.html` A, F, G.

O que se prova, por risco:
- **uma avaliação por pet atendido** — no serviço e no banco (o duplo toque); só
  `CONCLUIDO`; agendamento de outro tutor é 404;
- **a nota nunca aparece sem a quantidade e some abaixo de 10** (C10, §4.20);
- **a contestação fora das 24 horas úteis é recusada** — no serviço, não só na
  tela —, contadas da DECLARAÇÃO, sem fim de semana nem feriado nacional;
- **a tela começa pelo total**, e retido + devolvido fecham o total;
- a decisão da equipe grava autor e horário, uma vez só.

O relógio é o da suíte: quarta, 16/09/2026, 9h de parede (`tests/apoio_agenda.py`).
"""

import datetime

import pytest
from django.contrib.auth import get_user_model
from django.db import IntegrityError, transaction

from agendamentos.models import (
    Agendamento,
    AtorTipo,
    Avaliacao,
    ContestacaoNaoComparecimento,
    ItemAgendamento,
    Origem,
    Reserva,
    StatusAgendamento,
)
from agendamentos.services import avaliacao as servico_avaliacao
from agendamentos.services import contestacao as servico_contestacao
from agendamentos.services.avaliacao import (
    AvaliacaoInvalida,
    nota_do_pet_shop,
    texto_da_nota,
)
from agendamentos.services.contestacao import ContestacaoInvalida, prazo_para_contestar
from agendamentos.services.eventos import transicionar
from catalogo.models import PrecoServico, Servico
from contas.models import PerfilCliente
from nucleo.dias_uteis import eh_dia_util, feriados_nacionais, pascoa, somar_horas_uteis
from nucleo.parametros import REGISTRO, Parametro
from nucleo.tempo import fuso_parede
from pets.models import Raca
from pets.services import criar_pet


def local_(ano, mes, dia, hora=0, minuto=0):
    return datetime.datetime(ano, mes, dia, hora, minuto, tzinfo=fuso_parede())


# ─── 1. Horas úteis (`cancelamentos.md` §6.3) ───


def test_pascoa_e_sexta_feira_santa():
    assert pascoa(2026) == datetime.date(2026, 4, 5)
    assert pascoa(2027) == datetime.date(2027, 3, 28)
    assert datetime.date(2026, 4, 3) in feriados_nacionais(2026)


@pytest.mark.parametrize(
    "data, util",
    [
        (datetime.date(2026, 9, 16), True),  # quarta comum
        (datetime.date(2026, 9, 19), False),  # sábado
        (datetime.date(2026, 9, 20), False),  # domingo
        (datetime.date(2026, 9, 7), False),  # Independência
        (datetime.date(2026, 11, 20), False),  # Consciência Negra (sexta)
        (datetime.date(2027, 2, 9), True),  # terça de Carnaval: ponto facultativo, não feriado
    ],
)
def test_dia_util(data, util):
    assert eh_dia_util(data) is util


@pytest.mark.parametrize(
    "inicio, fim",
    [
        # Dia útil comum: o mesmo horário do dia seguinte.
        (local_(2026, 9, 15, 15, 30), local_(2026, 9, 16, 15, 30)),
        # Sexta: o fim de semana não conta — segunda, mesmo horário.
        (local_(2026, 9, 18, 16), local_(2026, 9, 21, 16)),
        # Quinta antes do feriado de sexta (19/11 → 20/11): pula feriado e fim de semana.
        (local_(2026, 11, 19, 10), local_(2026, 11, 23, 10)),
        # Sábado: o relógio só anda a partir de segunda, 0h — termina terça, 0h.
        (local_(2026, 9, 19, 10), local_(2026, 9, 22, 0)),
    ],
)
def test_24_horas_uteis(inicio, fim):
    assert somar_horas_uteis(inicio, 24) == fim


def test_horas_uteis_recusa_datetime_naive():
    with pytest.raises(ValueError):
        somar_horas_uteis(datetime.datetime(2026, 9, 16, 9), 24)


# ─── Montagem ───


def _agendar(reserva, pet, inicio, *, profissional, valor=9000):
    agendamento = Agendamento.objects.create(
        reserva=reserva,
        pet=pet,
        profissional=profissional,
        inicio=inicio,
        fim=inicio + datetime.timedelta(hours=1),
        status=StatusAgendamento.AGENDADO,
        valor_centavos=valor,
        porte=pet.porte,
        pelagem=pet.pelagem,
        peso_kg=pet.peso_kg,
        condicoes_aplicadas=[],
        buffer_minutos=0,
    )
    servico = Servico.objects.get(slug="banho")
    ItemAgendamento.objects.create(
        agendamento=agendamento,
        servico=servico,
        nome=servico.nome,
        preco_centavos=valor,
        duracao_minutos=60,
        modo=PrecoServico.Modo.COBRADO,
    )
    return agendamento


def _concluir(agendamento, dono):
    for status in (StatusAgendamento.EM_ANDAMENTO, StatusAgendamento.CONCLUIDO):
        transicionar(agendamento, status, ator_user=dono, ator_tipo=AtorTipo.FORNECEDOR, origem=Origem.FORNECEDOR)
    agendamento.refresh_from_db()
    return agendamento


def _declarar_ausente(agendamento, dono, relogio, momento):
    antes = relogio.momento
    relogio.momento = momento
    transicionar(
        agendamento, StatusAgendamento.NAO_COMPARECEU, ator_user=dono, ator_tipo=AtorTipo.FORNECEDOR, origem=Origem.CLIENTE
    )
    relogio.momento = antes
    agendamento.refresh_from_db()
    return agendamento


def _outro_tutor():
    cliente = PerfilCliente.objects.create(
        user=get_user_model().objects.create_user(username="outro_tutor"), telefone="11988887777"
    )
    pet = criar_pet(
        cliente=cliente,
        nome="Rex",
        especie="CAO",
        raca=Raca.objects.get(nome="Labrador Retriever", especie="CAO"),
        peso_kg="30.00",
        data_nascimento=datetime.date(2022, 1, 1),
    )
    return cliente, pet


@pytest.fixture
def cena(agenda, relogio):
    """Uma reserva passada (segunda, 14/09, 14h) no Pet Shop A com o Thor."""
    reserva = Reserva.objects.create(fornecedor=agenda.fornecedor_a_fixo, cliente=agenda.cliente)
    agenda.passado = _agendar(reserva, agenda.pet, local_(2026, 9, 14, 14), profissional=agenda.profissional_a)
    agenda.reserva_passada = reserva
    agenda.dono = agenda.membro_dono_a.user
    return agenda


# ─── 2. Avaliação: uma por pet atendido ───


@pytest.mark.django_db
def test_avalia_uma_vez_por_pet_atendido(cena):
    _concluir(cena.passado, cena.dono)

    avaliacao = servico_avaliacao.avaliar(cena.cliente, cena.passado.uuid, "4", "  Ficou linda.  ")
    assert (avaliacao.nota, avaliacao.comentario, avaliacao.alvo) == (4, "Ficou linda.", Avaliacao.Alvo.PET_SHOP)

    with pytest.raises(AvaliacaoInvalida, match="já avaliou"):
        servico_avaliacao.avaliar(cena.cliente, cena.passado.uuid, 5)
    assert Avaliacao.objects.count() == 1


@pytest.mark.django_db
def test_o_banco_recusa_a_segunda_avaliacao_do_mesmo_pet(cena):
    """O duplo toque que passa pela conferência ao mesmo tempo bate na constraint."""
    _concluir(cena.passado, cena.dono)
    Avaliacao.objects.create(agendamento=cena.passado, nota=5)
    with pytest.raises(IntegrityError), transaction.atomic():
        Avaliacao.objects.create(agendamento=cena.passado, nota=3)


@pytest.mark.django_db
def test_o_banco_recusa_nota_fora_de_1_a_5(cena):
    _concluir(cena.passado, cena.dono)
    with pytest.raises(IntegrityError), transaction.atomic():
        Avaliacao.objects.create(agendamento=cena.passado, nota=6)


@pytest.mark.django_db
def test_dois_pets_na_mesma_reserva_sao_duas_avaliacoes(cena):
    lulu = criar_pet(
        cliente=cena.cliente,
        nome="Lulu",
        especie="CAO",
        raca=Raca.objects.get(nome="Labrador Retriever", especie="CAO"),
        peso_kg="10.00",
        data_nascimento=datetime.date(2021, 1, 1),
    )
    segundo = _agendar(cena.reserva_passada, lulu, local_(2026, 9, 14, 14), profissional=cena.profissional_a2)
    _concluir(cena.passado, cena.dono)
    _concluir(segundo, cena.dono)

    servico_avaliacao.avaliar(cena.cliente, cena.passado.uuid, 5)
    servico_avaliacao.avaliar(cena.cliente, segundo.uuid, 3)

    assert Avaliacao.objects.filter(agendamento__reserva=cena.reserva_passada).count() == 2


@pytest.mark.django_db
@pytest.mark.parametrize("status", [StatusAgendamento.AGENDADO, StatusAgendamento.NAO_COMPARECEU])
def test_so_avalia_atendimento_concluido(cena, relogio, status):
    if status == StatusAgendamento.NAO_COMPARECEU:
        _declarar_ausente(cena.passado, cena.dono, relogio, local_(2026, 9, 14, 15, 30))
    with pytest.raises(AvaliacaoInvalida, match="depois do atendimento"):
        servico_avaliacao.avaliar(cena.cliente, cena.passado.uuid, 5)


@pytest.mark.django_db
@pytest.mark.parametrize("nota", ["0", "6", "", None, "cinco"])
def test_nota_invalida_e_recusada(cena, nota):
    _concluir(cena.passado, cena.dono)
    with pytest.raises(AvaliacaoInvalida, match="1 a 5"):
        servico_avaliacao.avaliar(cena.cliente, cena.passado.uuid, nota)


@pytest.mark.django_db
def test_comentario_acima_do_teto_e_recusado(cena):
    _concluir(cena.passado, cena.dono)
    with pytest.raises(AvaliacaoInvalida, match="até 500"):
        servico_avaliacao.avaliar(cena.cliente, cena.passado.uuid, 5, "x" * 501)


@pytest.mark.django_db
def test_para_avaliar_so_lista_os_pets_do_tutor(cena):
    """§16.1 — o atendido de um tutor não aparece no "Para avaliar" de outro."""
    _concluir(cena.passado, cena.dono)
    outro, _ = _outro_tutor()
    assert servico_avaliacao.pets_para_avaliar(outro) == []
    assert [p.agendamento for p in servico_avaliacao.pets_para_avaliar(cena.cliente)] == [cena.passado]


@pytest.mark.django_db
def test_amostra_minima_zero_sem_avaliacao_nao_quebra(cena, monkeypatch):
    monkeypatch.setitem(
        REGISTRO, "AVALIACAO_AMOSTRA_MINIMA", Parametro(0, REGISTRO["AVALIACAO_AMOSTRA_MINIMA"].secao, "teste")
    )
    assert texto_da_nota(cena.fornecedor_a_fixo) == "Sem avaliações ainda"


@pytest.mark.django_db
def test_outro_tutor_nao_avalia(cena):
    _concluir(cena.passado, cena.dono)
    outro, _ = _outro_tutor()
    assert servico_avaliacao.avaliar(outro, cena.passado.uuid, 5) is None
    assert not Avaliacao.objects.exists()


# ─── 3. A nota: nunca sem a quantidade, e só com 10+ (C10) ───


def _avaliacoes(cena, notas):
    """Uma avaliação por pet atendido — um agendamento concluído para cada nota,
    em horas diferentes (o mesmo profissional não sobrepõe)."""
    for indice, nota in enumerate(notas):
        agendamento = _agendar(
            cena.reserva_passada, cena.pet, local_(2026, 8, 3 + indice, 10), profissional=cena.profissional_a
        )
        _concluir(agendamento, cena.dono)
        Avaliacao.objects.create(agendamento=agendamento, nota=nota)


@pytest.mark.django_db
def test_nota_some_abaixo_de_10_avaliacoes(cena):
    _avaliacoes(cena, [5] * 9)
    assert nota_do_pet_shop(cena.fornecedor_a_fixo) is None
    assert texto_da_nota(cena.fornecedor_a_fixo) == "Sem avaliações ainda"


@pytest.mark.django_db
def test_nota_aparece_com_10_e_sempre_com_a_quantidade(cena):
    _avaliacoes(cena, [5] * 7 + [4] * 2 + [3])  # 46 / 10 = 4,6
    nota = nota_do_pet_shop(cena.fornecedor_a_fixo)
    assert (str(nota.media), nota.quantidade) == ("4.6", 10)
    assert texto_da_nota(cena.fornecedor_a_fixo) == "★ 4,6 · 10 avaliações"


@pytest.mark.django_db
def test_media_arredonda_meio_para_cima(cena):
    _avaliacoes(cena, [5] * 3 + [4] * 9)  # 51 / 12 = 4,25 → 4,3
    assert texto_da_nota(cena.fornecedor_a_fixo) == "★ 4,3 · 12 avaliações"


@pytest.mark.django_db
def test_nota_de_um_pet_shop_nao_conta_a_do_outro(cena):
    _avaliacoes(cena, [5] * 10)
    assert nota_do_pet_shop(cena.fornecedor_b_fixo) is None


# ─── 4. Contestação: 24 horas úteis da declaração ───


@pytest.mark.django_db
def test_contesta_dentro_do_prazo(cena, relogio):
    _declarar_ausente(cena.passado, cena.dono, relogio, local_(2026, 9, 14, 15, 30))
    assert prazo_para_contestar(cena.passado) == local_(2026, 9, 15, 15, 30)

    relogio.momento = local_(2026, 9, 15, 15, 30)  # o último instante ainda vale
    contestacao = servico_contestacao.contestar(cena.cliente, cena.passado.uuid, " Eu estava em casa. ")
    assert (contestacao.texto, contestacao.estado) == ("Eu estava em casa.", ContestacaoNaoComparecimento.Estado.ABERTA)


@pytest.mark.django_db
def test_contestacao_fora_das_24h_uteis_e_recusada(cena, relogio):
    _declarar_ausente(cena.passado, cena.dono, relogio, local_(2026, 9, 14, 15, 30))
    relogio.momento = local_(2026, 9, 15, 15, 31)
    with pytest.raises(ContestacaoInvalida, match="prazo"):
        servico_contestacao.contestar(cena.cliente, cena.passado.uuid, "Eu estava em casa.")
    assert not ContestacaoNaoComparecimento.objects.exists()


@pytest.mark.django_db
def test_declarado_na_sexta_contesta_na_segunda(cena, relogio):
    """O fim de semana não come o prazo do tutor."""
    sexta = Reserva.objects.create(fornecedor=cena.fornecedor_a_fixo, cliente=cena.cliente)
    agendamento = _agendar(sexta, cena.pet, local_(2026, 9, 11, 14), profissional=cena.profissional_a)
    _declarar_ausente(agendamento, cena.dono, relogio, local_(2026, 9, 11, 16))
    relogio.momento = local_(2026, 9, 14, 15, 59)  # segunda
    assert servico_contestacao.contestar(cena.cliente, agendamento.uuid, "A van não apareceu.") is not None


@pytest.mark.django_db
def test_uma_contestacao_por_pet(cena, relogio):
    _declarar_ausente(cena.passado, cena.dono, relogio, local_(2026, 9, 14, 15, 30))
    relogio.momento = local_(2026, 9, 14, 18)
    servico_contestacao.contestar(cena.cliente, cena.passado.uuid, "Eu estava em casa.")
    with pytest.raises(ContestacaoInvalida, match="já contestou"):
        servico_contestacao.contestar(cena.cliente, cena.passado.uuid, "De novo.")
    assert ContestacaoNaoComparecimento.objects.count() == 1


@pytest.mark.django_db
def test_contestacao_sem_texto_e_recusada(cena, relogio):
    _declarar_ausente(cena.passado, cena.dono, relogio, local_(2026, 9, 14, 15, 30))
    relogio.momento = local_(2026, 9, 14, 18)
    with pytest.raises(ContestacaoInvalida, match="Conte o que houve"):
        servico_contestacao.contestar(cena.cliente, cena.passado.uuid, "   ")


@pytest.mark.django_db
def test_so_contesta_o_nao_comparecimento_do_proprio_pet(cena, relogio):
    outro, _ = _outro_tutor()
    # Ainda AGENDADO: não há o que contestar.
    assert servico_contestacao.contestar(cena.cliente, cena.passado.uuid, "x") is None
    _declarar_ausente(cena.passado, cena.dono, relogio, local_(2026, 9, 14, 15, 30))
    relogio.momento = local_(2026, 9, 14, 18)
    assert servico_contestacao.contestar(outro, cena.passado.uuid, "x") is None


@pytest.mark.django_db
def test_sem_o_evento_da_declaracao_nao_ha_prazo(cena, client, caplog):
    """`NAO_COMPARECEU` posto por fora do serviço: falha barulhenta, sem contestar
    com um prazo inventado (§4.23) — e a tela não quebra."""
    Agendamento.objects.filter(pk=cena.passado.pk).update(status=StatusAgendamento.NAO_COMPARECEU)
    with caplog.at_level("ERROR", logger="agendamentos.services.contestacao"):
        situacao = servico_contestacao.situacao_da_contestacao(cena.cliente, cena.passado.uuid)
    assert situacao.prazo is None and not situacao.pode_contestar
    assert any(r.levelname == "ERROR" and str(cena.passado.uuid) in r.getMessage() for r in caplog.records)

    client.force_login(cena.cliente.user)
    url = f"/meus-agendamentos/pets/{cena.passado.uuid}/nao-comparecimento/"
    pagina = client.get(url)
    assert pagina.status_code == 200 and "data-sem-prazo" in pagina.content.decode()
    assert client.post(url, {"texto": "x"}).status_code == 422
    assert not ContestacaoNaoComparecimento.objects.exists()


@pytest.mark.django_db
def test_corrida_na_contestacao_vira_mensagem(cena, relogio, monkeypatch):
    """Duas requisições passam juntas pela conferência: a segunda bate na
    OneToOne e recebe a mensagem, não um 500."""
    _declarar_ausente(cena.passado, cena.dono, relogio, local_(2026, 9, 14, 15, 30))
    relogio.momento = local_(2026, 9, 14, 18)
    ContestacaoNaoComparecimento.objects.create(agendamento=cena.passado, texto="A primeira.")
    original = servico_contestacao.situacao_da_contestacao

    def sem_ver_a_primeira(*args, **kwargs):
        situacao = original(*args, **kwargs)
        return servico_contestacao.SituacaoDaContestacao(
            agendamento=situacao.agendamento, valores=situacao.valores, prazo=situacao.prazo, contestacao=None
        )

    monkeypatch.setattr(servico_contestacao, "situacao_da_contestacao", sem_ver_a_primeira)
    with pytest.raises(ContestacaoInvalida, match="já contestou"):
        servico_contestacao.contestar(cena.cliente, cena.passado.uuid, "A segunda.")
    assert ContestacaoNaoComparecimento.objects.count() == 1


@pytest.mark.django_db
def test_contestacao_acima_do_teto_e_recusada(cena, relogio):
    _declarar_ausente(cena.passado, cena.dono, relogio, local_(2026, 9, 14, 15, 30))
    relogio.momento = local_(2026, 9, 14, 18)
    with pytest.raises(ContestacaoInvalida, match="até 1000"):
        servico_contestacao.contestar(cena.cliente, cena.passado.uuid, "x" * 1001)
    assert servico_contestacao.contestar(cena.cliente, cena.passado.uuid, "x" * 1000) is not None


@pytest.mark.django_db
def test_declarado_na_vespera_do_feriado_vale_ate_o_proximo_dia_util(cena, relogio):
    """Quinta, 19/11: sexta é feriado (Consciência Negra) — vale até segunda, 23/11."""
    reserva = Reserva.objects.create(fornecedor=cena.fornecedor_a_fixo, cliente=cena.cliente)
    agendamento = _agendar(reserva, cena.pet, local_(2026, 11, 19, 9), profissional=cena.profissional_a)
    _declarar_ausente(agendamento, cena.dono, relogio, local_(2026, 11, 19, 10))
    relogio.momento = local_(2026, 11, 23, 10, 1)
    with pytest.raises(ContestacaoInvalida, match="prazo"):
        servico_contestacao.contestar(cena.cliente, agendamento.uuid, "Eu estava em casa.")
    relogio.momento = local_(2026, 11, 23, 10)
    assert servico_contestacao.contestar(cena.cliente, agendamento.uuid, "Eu estava em casa.") is not None


@pytest.mark.parametrize("total, retido, devolvido", [(12000, 6000, 6000), (9001, 4500, 4501), (0, 0, 0)])
def test_valores_comecam_pelo_total_e_fecham(total, retido, devolvido):
    valores = servico_contestacao.valores_do_nao_comparecimento(Agendamento(valor_centavos=total))
    assert (valores.total_centavos, valores.retido_centavos, valores.devolvido_centavos) == (total, retido, devolvido)
    assert valores.retido_centavos + valores.devolvido_centavos == valores.total_centavos
    assert valores.percentual == 50


# ─── 5. A decisão da equipe ───


@pytest.mark.django_db
def test_a_equipe_decide_uma_vez_com_autor_e_horario(cena, relogio):
    _declarar_ausente(cena.passado, cena.dono, relogio, local_(2026, 9, 14, 15, 30))
    relogio.momento = local_(2026, 9, 14, 18)
    contestacao = servico_contestacao.contestar(cena.cliente, cena.passado.uuid, "Eu estava em casa.")
    equipe = get_user_model().objects.create_superuser(username="equipe")

    assert servico_contestacao.decidir(contestacao.pk, ContestacaoNaoComparecimento.Estado.ACEITA, decidida_por=equipe)
    assert not servico_contestacao.decidir(contestacao.pk, ContestacaoNaoComparecimento.Estado.RECUSADA, decidida_por=equipe)

    contestacao.refresh_from_db()
    assert (contestacao.estado, contestacao.decidida_por, contestacao.decidida_em) == (
        ContestacaoNaoComparecimento.Estado.ACEITA,
        equipe,
        local_(2026, 9, 14, 18),
    )
    cena.passado.refresh_from_db()
    assert cena.passado.status == StatusAgendamento.NAO_COMPARECEU


@pytest.mark.django_db
def test_o_banco_recusa_decisao_sem_autor(cena, relogio):
    _declarar_ausente(cena.passado, cena.dono, relogio, local_(2026, 9, 14, 15, 30))
    with pytest.raises(IntegrityError), transaction.atomic():
        ContestacaoNaoComparecimento.objects.create(
            agendamento=cena.passado, texto="x", estado=ContestacaoNaoComparecimento.Estado.ACEITA
        )


# ─── 6. As telas ───


@pytest.mark.django_db
def test_lista_mostra_para_avaliar_e_some_depois_de_avaliar(cena, client):
    _concluir(cena.passado, cena.dono)
    client.force_login(cena.cliente.user)

    pagina = client.get("/meus-agendamentos/").content.decode()
    assert "Para avaliar" in pagina and f'data-avaliar="{cena.passado.uuid}"' in pagina

    resposta = client.post(f"/meus-agendamentos/pets/{cena.passado.uuid}/avaliar/", {"nota": "5", "comentario": ""})
    assert resposta.status_code == 302 and resposta.url == f"/meus-agendamentos/{cena.reserva_passada.uuid}/"
    assert "Para avaliar" not in client.get("/meus-agendamentos/").content.decode()


@pytest.mark.django_db
def test_tela_de_avaliar(cena, client):
    _concluir(cena.passado, cena.dono)
    client.force_login(cena.cliente.user)
    url = f"/meus-agendamentos/pets/{cena.passado.uuid}/avaliar/"

    pagina = client.get(url).content.decode()
    assert "Como foi o atendimento de Thor no A Fixo?" in pagina  # sexo não informado: sem artigo
    assert pagina.count('name="nota"') == 5

    sem_nota = client.post(url, {"comentario": "oi"})
    assert sem_nota.status_code == 422 and "Escolha de 1 a 5 estrelas." in sem_nota.content.decode()

    client.post(url, {"nota": "4"})
    de_novo = client.get(url)
    assert de_novo.status_code == 302  # já avaliou: volta ao detalhe


@pytest.mark.django_db
def test_avaliar_pet_de_outro_tutor_e_404(cena, client):
    _concluir(cena.passado, cena.dono)
    outro, _ = _outro_tutor()
    client.force_login(outro.user)
    assert client.get(f"/meus-agendamentos/pets/{cena.passado.uuid}/avaliar/").status_code == 404
    assert client.post(f"/meus-agendamentos/pets/{cena.passado.uuid}/avaliar/", {"nota": "1"}).status_code == 404


@pytest.mark.django_db
def test_tela_de_contestar_comeca_pelo_total(cena, client, relogio):
    _declarar_ausente(cena.passado, cena.dono, relogio, local_(2026, 9, 14, 15, 30))
    relogio.momento = local_(2026, 9, 14, 18)
    client.force_login(cena.cliente.user)

    detalhe = client.get(f"/meus-agendamentos/{cena.reserva_passada.uuid}/").content.decode()
    assert f'data-nao-comparecimento="{cena.passado.uuid}"' in detalhe

    url = f"/meus-agendamentos/pets/{cena.passado.uuid}/nao-comparecimento/"
    pagina = client.get(url).content.decode()
    assert "O pet shop informou que Thor não compareceu" in pagina
    assert (
        "Do total de R$ 90,00, R$ 45,00 (50%) ficam com o pet shop e o A Fixo devolve R$ 45,00 pelo Pix" in pagina
    )
    assert "terça, 15/09, às 15h30" in pagina and "24 horas úteis" in pagina

    resposta = client.post(url, {"texto": "Eu estava em casa."})
    assert resposta.status_code == 302
    depois = client.get(url).content.decode()
    assert 'data-contestacao="ABERTA"' in depois and "data-contestar" not in depois


@pytest.mark.django_db
def test_tela_de_contestar_fora_do_prazo(cena, client, relogio):
    _declarar_ausente(cena.passado, cena.dono, relogio, local_(2026, 9, 14, 15, 30))
    relogio.momento = local_(2026, 9, 16, 9)
    client.force_login(cena.cliente.user)
    url = f"/meus-agendamentos/pets/{cena.passado.uuid}/nao-comparecimento/"

    pagina = client.get(url).content.decode()
    assert "data-contestar" not in pagina and "O prazo para contestar terminou" in pagina

    recusada = client.post(url, {"texto": "Eu estava em casa."})
    assert recusada.status_code == 422 and "O prazo para contestar já terminou." in recusada.content.decode()
    assert not ContestacaoNaoComparecimento.objects.exists()


@pytest.mark.django_db
def test_contestar_pet_de_outro_tutor_e_404(cena, client, relogio):
    _declarar_ausente(cena.passado, cena.dono, relogio, local_(2026, 9, 14, 15, 30))
    relogio.momento = local_(2026, 9, 14, 18)
    outro, _ = _outro_tutor()
    client.force_login(outro.user)
    url = f"/meus-agendamentos/pets/{cena.passado.uuid}/nao-comparecimento/"
    assert client.get(url).status_code == 404
    assert client.post(url, {"texto": "x"}).status_code == 404
