"""Fila do dia — T-025 (`docs/arch/telas.md` §17.11.12 · `fila-do-dia.html` F1–F11 ·
`cancelamentos.md` §4.1, §4.2 · `docs/arch/concorrencia-agenda.md` §10.10 item 4).

O que se prova, por risco:
- **"Não compareceu" no prazo**: só depois do fim do bloco COMBINADO + 15 min e até
  o fim do dia — nem um minuto antes, nem depois da meia-noite; o "Chegou" não prende o
  agendamento, e o no banho só vira ausência no Pet Móvel; o evento tem `ator` `FORNECEDOR` e `origem` `CLIENTE` (§3.7.4);
- **a conclusão** grava os horários reais em colunas, o peso como MEDIÇÃO (o perfil
  do pet não muda) e *"O que foi feito"*; peso ilegível não conclui;
- **a ordem da fila**: Chegou → Começar banho → Pronto, só no dia do atendimento, e
  um passo dado duas vezes (dois tablets) é recusado com mensagem;
- **remanejo** só para recurso livre, registra *"Previsto · Foi"*, e recurso ocupado
  volta como mensagem, sem mudar nada;
- **isolamento** (§16.1): a empresa B não anda a fila da A;
- **sem personalizar pela pessoa logada**: dois `OPERADOR` da mesma empresa veem a
  mesma tela.

O relógio é o da suíte: quarta, 16/09/2026, 9h de parede (`tests/apoio_agenda.py`).
"""

import datetime
import re
from decimal import Decimal

import pytest
from django.contrib.auth import get_user_model
from django.contrib.messages import get_messages

from agendamentos.models import (
    Agendamento,
    AgendamentoEvento,
    AtorTipo,
    Origem,
    ParadaMovel,
    RegraDisponibilidade,
    Reserva,
    StatusAgendamento,
    TipoEvento,
)
from agendamentos.services import fila_do_dia as fila
from agendamentos.services.agenda_do_dia import agenda_do_dia
from contas.models import Membro, PerfilCliente
from fornecedores.models import Profissional, Van
from nucleo.tempo import fuso_parede
from pets.models import Raca
from pets.services import criar_pet
from tests.apoio_agenda import HOJE, corrida
from tests.apoio_celular import celular_unico

URL = "/painel/agenda/"


def local_(hora, minuto=0, dia=HOJE):
    return datetime.datetime.combine(dia, datetime.time(hora, minuto), tzinfo=fuso_parede())


def _tutor(nome, sexo=None):
    usuario = get_user_model().objects.create_user(username=nome, first_name=nome.capitalize())
    cliente = PerfilCliente.objects.create(user=usuario, telefone=celular_unico())
    pet = criar_pet(
        cliente=cliente,
        nome=nome.capitalize(),
        especie="CAO",
        raca=Raca.objects.get(nome="Labrador Retriever", especie="CAO"),
        peso_kg="30.00",
        data_nascimento=datetime.date(2022, 1, 1),
        **({"sexo": sexo} if sexo else {}),
    )
    return cliente, pet


def _agendar(fornecedor, nome, inicio, *, profissional=None, van=None, parada=None, minutos=60):
    cliente, pet = _tutor(nome)
    reserva = Reserva.objects.create(fornecedor=fornecedor, cliente=cliente)
    return Agendamento.objects.create(
        reserva=reserva,
        pet=pet,
        profissional=profissional,
        van=van,
        parada_movel=parada,
        inicio=inicio,
        fim=inicio + datetime.timedelta(minutes=minutos),
        status=StatusAgendamento.AGENDADO,
        valor_centavos=9000,
        porte=pet.porte,
        pelagem=pet.pelagem,
        peso_kg=pet.peso_kg,
        condicoes_aplicadas=[],
        buffer_minutos=0,
    )


@pytest.fixture
def d(duas_empresas, relogio):
    """A loja A abre das 9h às 12h hoje, com a Amanda e o Rafael atendendo."""
    RegraDisponibilidade.objects.create(
        fornecedor=duas_empresas.fornecedor_a_fixo,
        dia_semana=HOJE.weekday(),
        hora_inicio=datetime.time(9),
        hora_fim=datetime.time(12),
    )
    duas_empresas.rafael = Profissional.objects.create(
        fornecedor=duas_empresas.fornecedor_a_fixo, nome="Rafael", atende=True
    )
    duas_empresas.relogio = relogio
    return duas_empresas


@pytest.fixture
def bob(d):
    """Bob, 10h às 11h, com a Amanda. O prazo do cliente termina às 11h15."""
    return _agendar(d.fornecedor_a_fixo, "bob", local_(10), profissional=d.profissional_a)


def _post(client, membro, nome, agendamento, **dados):
    client.force_login(membro.user)
    resposta = client.post(f"{URL}atendimentos/{agendamento.uuid}/{nome}/", {"dia": HOJE.isoformat(), **dados})
    return resposta


def _mensagens(resposta):
    return [str(m) for m in get_messages(resposta.wsgi_request)]


def _html(client, membro, **params):
    client.force_login(membro.user)
    resposta = client.get(URL, params)
    assert resposta.status_code == 200
    return resposta.content.decode()


# ─── "Não compareceu": o prazo do cliente (cancelamentos.md §4.1, §4.2) ───


def test_nao_compareceu_nao_existe_antes_do_fim_do_bloco_mais_15_min(d, bob):
    d.relogio.momento = local_(11, 14)
    with pytest.raises(fila.AcaoRecusada, match="11h15"):
        fila.declarar_nao_comparecimento(d.membro_dono_a, bob.uuid)
    assert not fila.pode_declarar_nao_comparecimento(bob)
    bob.refresh_from_db()
    assert bob.status == StatusAgendamento.AGENDADO


def test_nao_compareceu_no_prazo_grava_ator_fornecedor_e_origem_cliente(d, bob):
    d.relogio.momento = local_(11, 15)
    assert fila.pode_declarar_nao_comparecimento(bob)

    fila.declarar_nao_comparecimento(d.membro_operador_a_fixo, bob.uuid)

    bob.refresh_from_db()
    assert bob.status == StatusAgendamento.NAO_COMPARECEU
    evento = AgendamentoEvento.objects.get(agendamento=bob, tipo=TipoEvento.TRANSICAO)
    assert (evento.ator_tipo, evento.origem) == (AtorTipo.FORNECEDOR, Origem.CLIENTE)
    assert evento.ator_user == d.membro_operador_a_fixo.user


def test_nao_compareceu_mede_contra_o_combinado_e_nao_contra_o_previsto(d, bob):
    """§4.17: a fila deslizou o Bob para 10h40 — o prazo continua 11h15."""
    bob.inicio_previsto, bob.fim_previsto = local_(10, 40), local_(11, 40)
    bob.save()
    d.relogio.momento = local_(11, 15)
    assert fila.pode_declarar_nao_comparecimento(bob)


def test_nao_compareceu_so_ate_o_fim_do_dia(d, bob):
    d.relogio.momento = local_(23, 59)
    assert fila.pode_declarar_nao_comparecimento(bob)
    d.relogio.momento = local_(0, 0, dia=HOJE + datetime.timedelta(days=1))
    assert not fila.pode_declarar_nao_comparecimento(bob)
    with pytest.raises(fila.AcaoRecusada, match="fim do dia"):
        fila.declarar_nao_comparecimento(d.membro_dono_a, bob.uuid)


def test_chegou_por_engano_ainda_deixa_declarar_a_ausencia(d, bob):
    """Um "Chegou" tocado por engano (ou a van na porta, no móvel) não pode
    prender o agendamento em AGENDADO para sempre, ocupando o recurso."""
    d.relogio.momento = local_(10)
    fila.marcar_chegada(d.membro_dono_a, bob.uuid)
    d.relogio.momento = local_(11, 30)
    bob.refresh_from_db()
    assert fila.pode_declarar_nao_comparecimento(bob)
    fila.declarar_nao_comparecimento(d.membro_dono_a, bob.uuid)
    bob.refresh_from_db()
    assert bob.status == StatusAgendamento.NAO_COMPARECEU


def test_no_banho_so_vira_ausencia_no_pet_movel(d, bob):
    """§10.10.2: a van chegou, marcou início e ninguém atendeu. No Pet Shop o pet
    no banho veio — sem botão e sem POST."""
    d.relogio.momento = local_(10)
    fila.marcar_chegada(d.membro_dono_a, bob.uuid)
    fila.comecar_atendimento(d.membro_dono_a, bob.uuid)
    d.relogio.momento = local_(11, 30)
    bob.refresh_from_db()
    assert not fila.pode_declarar_nao_comparecimento(bob)
    with pytest.raises(fila.AcaoRecusada):
        fila.declarar_nao_comparecimento(d.membro_dono_a, bob.uuid)

    parada = ParadaMovel.objects.create(
        fornecedor=d.fornecedor_a_movel, regiao=d.regiao, data=HOJE, horario_inicio=datetime.time(10), vagas=1
    )
    thor = _agendar(d.fornecedor_a_movel, "thor", local_(10), van=d.van_a, parada=parada)
    d.relogio.momento = local_(10)
    fila.marcar_chegada(d.membro_dono_a, thor.uuid)
    fila.comecar_atendimento(d.membro_dono_a, thor.uuid)
    d.relogio.momento = local_(11, 15)
    fila.declarar_nao_comparecimento(d.membro_dono_a, thor.uuid)
    thor.refresh_from_db()
    assert thor.status == StatusAgendamento.NAO_COMPARECEU


def test_pix_pendente_nao_se_remaneja_pela_fila(d, bob):
    bob.status = StatusAgendamento.AGUARDANDO_PAGAMENTO
    bob.save()
    with pytest.raises(fila.AcaoRecusada):
        fila.remanejar_na_fila(d.membro_dono_a, bob.uuid, d.rafael.uuid)
    bob.refresh_from_db()
    assert bob.profissional == d.profissional_a


def test_tela_mostra_nao_compareceu_so_no_prazo(client, d, bob):
    d.relogio.momento = local_(11, 14)
    assert "data-nao-compareceu" not in _html(client, d.membro_dono_a)
    d.relogio.momento = local_(11, 15)
    html = _html(client, d.membro_dono_a)
    assert "data-nao-compareceu" in html
    assert "Bob não compareceu?" in html
    assert "Combinado às 10h. O prazo do cliente terminou às 11h15." in html
    assert "o valor que fica com o pet shop" in html and "fica com você" not in html


def test_post_de_nao_compareceu_antes_do_prazo_volta_com_a_mensagem(client, d, bob):
    d.relogio.momento = local_(10, 30)
    resposta = _post(client, d.membro_dono_a, "nao-compareceu", bob)
    assert resposta.status_code == 302
    assert any("11h15" in m for m in _mensagens(resposta))
    bob.refresh_from_db()
    assert bob.status == StatusAgendamento.AGENDADO


# ─── a ordem da fila e a conclusão ───


def test_chegou_comecar_e_concluir_gravam_os_horarios_reais_e_o_peso_como_medicao(client, d, bob):
    d.relogio.momento = local_(9, 55)
    assert _post(client, d.membro_operador_a_fixo, "chegou", bob).status_code == 302
    d.relogio.momento = local_(10, 2)
    _post(client, d.membro_operador_a_fixo, "comecar", bob)
    d.relogio.momento = local_(10, 58)
    resposta = _post(
        client, d.membro_operador_a_fixo, "concluir", bob, peso_kg="32,5", registro_tecnico="  pente 7 no corpo  "
    )
    assert any("concluído" in m for m in _mensagens(resposta))

    bob.refresh_from_db()
    assert bob.status == StatusAgendamento.CONCLUIDO
    assert (bob.chegada_real, bob.inicio_real, bob.fim_real) == (local_(9, 55), local_(10, 2), local_(10, 58))
    assert bob.peso_aferido_kg == Decimal("32.50")
    assert bob.registro_tecnico == "pente 7 no corpo"
    # O combinado não muda (§3.6.9) e o snapshot do preço também não.
    assert (bob.inicio, bob.fim, bob.peso_kg) == (local_(10), local_(11), Decimal("30.00"))
    # Medição, não edição do perfil (§4.5): quem aplica no perfil é outra etapa.
    bob.pet.refresh_from_db()
    assert bob.pet.peso_kg == Decimal("30.00")
    # Autor e horário da medição: o evento da conclusão.
    conclusao = AgendamentoEvento.objects.get(agendamento=bob, para_status=StatusAgendamento.CONCLUIDO)
    assert conclusao.ator_user == d.membro_operador_a_fixo.user
    assert conclusao.dados == {"peso_aferido_kg": "32.50"}
    # O log conta a fila inteira: a chegada (G122 k, sem status) e as duas transições.
    assert list(
        AgendamentoEvento.objects.filter(agendamento=bob).order_by("id").values_list("tipo", "para_status")
    ) == [
        (TipoEvento.CHEGADA, None),
        (TipoEvento.TRANSICAO, StatusAgendamento.EM_ANDAMENTO),
        (TipoEvento.TRANSICAO, StatusAgendamento.CONCLUIDO),
    ]


def test_concluir_sem_preencher_nada(d, bob):
    d.relogio.momento = local_(10)
    fila.marcar_chegada(d.membro_dono_a, bob.uuid)
    fila.comecar_atendimento(d.membro_dono_a, bob.uuid)
    fila.concluir_atendimento(d.membro_dono_a, bob.uuid)
    bob.refresh_from_db()
    assert bob.status == StatusAgendamento.CONCLUIDO
    assert bob.peso_aferido_kg is None and bob.registro_tecnico == ""


@pytest.mark.parametrize("peso", ["abc", "0", "-3", "1000", "nan"])
def test_peso_ilegivel_nao_conclui(client, d, bob, peso):
    d.relogio.momento = local_(10)
    fila.marcar_chegada(d.membro_dono_a, bob.uuid)
    fila.comecar_atendimento(d.membro_dono_a, bob.uuid)
    resposta = _post(client, d.membro_dono_a, "concluir", bob, peso_kg=peso)
    assert any("peso em kg" in m for m in _mensagens(resposta))
    bob.refresh_from_db()
    assert bob.status == StatusAgendamento.EM_ANDAMENTO and bob.fim_real is None


def test_o_que_foi_feito_comprido_demais_nao_conclui(d, bob):
    d.relogio.momento = local_(10)
    fila.marcar_chegada(d.membro_dono_a, bob.uuid)
    fila.comecar_atendimento(d.membro_dono_a, bob.uuid)
    with pytest.raises(fila.AcaoRecusada):
        fila.concluir_atendimento(d.membro_dono_a, bob.uuid, registro_tecnico="x" * 501)


def test_o_que_foi_feito_conta_a_quebra_de_linha_como_o_navegador(client, d, bob):
    """G124 (a): o `maxlength` conta a quebra como 1 caractere e o envio a manda como
    CRLF (2). 500 na tela, em 8 linhas, chegam com 507 — e têm de caber."""
    d.relogio.momento = local_(10)
    fila.marcar_chegada(d.membro_dono_a, bob.uuid)
    fila.comecar_atendimento(d.membro_dono_a, bob.uuid)
    linhas = ["x" * 61] * 7 + ["x" * 66]
    na_tela = "\n".join(linhas)
    assert len(na_tela) == 500

    _post(client, d.membro_dono_a, "concluir", bob, registro_tecnico="\r\n".join(linhas))

    bob.refresh_from_db()
    assert bob.status == StatusAgendamento.CONCLUIDO
    assert bob.registro_tecnico == na_tela


def test_o_mesmo_passo_duas_vezes_e_recusado_com_mensagem(client, d, bob):
    """Dois tablets no balcão: o segundo "Chegou" não regrava a chegada."""
    d.relogio.momento = local_(9, 55)
    _post(client, d.membro_dono_a, "chegou", bob)
    d.relogio.momento = local_(9, 57)
    resposta = _post(client, d.membro_dono_a, "chegou", bob)
    assert any("já não pode" in m for m in _mensagens(resposta))
    bob.refresh_from_db()
    assert bob.chegada_real == local_(9, 55)


def test_comecar_sem_chegada_e_concluir_sem_comecar_sao_recusados(d, bob):
    d.relogio.momento = local_(10)
    with pytest.raises(fila.AcaoRecusada):
        fila.comecar_atendimento(d.membro_dono_a, bob.uuid)
    with pytest.raises(fila.AcaoRecusada):
        fila.concluir_atendimento(d.membro_dono_a, bob.uuid)


def test_a_fila_so_anda_no_dia_do_atendimento(client, d):
    amanha = _agendar(
        d.fornecedor_a_fixo, "nina", local_(10, dia=HOJE + datetime.timedelta(days=1)), profissional=d.profissional_a
    )
    with pytest.raises(fila.AcaoRecusada, match="dia do atendimento"):
        fila.marcar_chegada(d.membro_dono_a, amanha.uuid)
    html = _html(client, d.membro_dono_a, dia=(HOJE + datetime.timedelta(days=1)).isoformat())
    assert "data-passo" not in html


def test_pix_pendente_nao_entra_na_fila(d, bob):
    bob.status = StatusAgendamento.AGUARDANDO_PAGAMENTO
    bob.save()
    assert fila.status_do_atendimento(bob) is None
    assert fila.proximo_passo(bob) is None
    with pytest.raises(fila.AcaoRecusada):
        fila.marcar_chegada(d.membro_dono_a, bob.uuid)


def test_tela_mostra_o_status_e_o_proximo_passo(client, d, bob):
    mel = _agendar(d.fornecedor_a_fixo, "mel", local_(9), profissional=d.rafael)
    d.relogio.momento = local_(9, 5)
    html = _html(client, d.membro_dono_a)
    assert 'data-status="AGUARDANDO"' in html and 'data-passo="chegou"' in html

    fila.marcar_chegada(d.membro_dono_a, mel.uuid)
    fila.comecar_atendimento(d.membro_dono_a, mel.uuid)
    html = _html(client, d.membro_dono_a)
    assert 'data-status="NO_BANHO"' in html and 'data-passo="pronto"' in html
    assert 'id="concluir-' in html and "Cadastro: 30 kg" in html

    fila.concluir_atendimento(d.membro_dono_a, mel.uuid)
    html = _html(client, d.membro_dono_a)
    assert 'data-status="PRONTO"' in html
    assert "· 1 pronto" in html


# ─── remanejo (§10.10 item 4) ───


def test_menu_oferece_so_recurso_livre(d, bob):
    _agendar(d.fornecedor_a_fixo, "kiko", local_(10, 30), profissional=d.rafael)
    [unidade] = [a for a in agenda_do_dia(d.membro_dono_a, HOJE) if a.fornecedor == d.fornecedor_a_fixo]
    cartao_bob = next(c for c in unidade.cartoes if c.agendamento == bob)
    assert cartao_bob.livres == ()  # o Rafael está ocupado das 10h30 às 11h30

    bob.inicio, bob.fim = local_(9), local_(10)
    bob.save()
    [unidade] = [a for a in agenda_do_dia(d.membro_dono_a, HOJE) if a.fornecedor == d.fornecedor_a_fixo]
    cartao_bob = next(c for c in unidade.cartoes if c.agendamento == bob)
    assert cartao_bob.livres == (d.rafael,)


def test_menu_nao_oferece_quem_esta_dirigindo_o_taxi_dog(d, bob):
    """G134 (T-091) — o fio `agenda_do_dia` → `recursos_livres(..., dirigindo)`: com
    o Rafael (atende e dirige) numa viagem que cruza o banho do Bob, o menu não o
    oferece; com a viagem encostada no fim do banho (borda `[)`), oferece."""
    from agendamentos.models import SentidoViagem, ViagemTaxiDog
    from fornecedores.models import Veiculo

    Profissional.objects.filter(pk=d.rafael.pk).update(dirige=True)
    veiculo = Veiculo.objects.create(fornecedor=d.fornecedor_a_fixo, apelido="Kombi", placa="KOM1B11", capacidade_pets=4)
    viagem = ViagemTaxiDog.objects.create(
        fornecedor=d.fornecedor_a_fixo, veiculo=veiculo, motorista=d.rafael, data=HOJE,
        sentido=SentidoViagem.IDA, janela_inicio=local_(10, 59), janela_fim=local_(12),
    )

    def livres():
        [unidade] = [a for a in agenda_do_dia(d.membro_dono_a, HOJE) if a.fornecedor == d.fornecedor_a_fixo]
        return next(c for c in unidade.cartoes if c.agendamento == bob).livres

    assert livres() == ()  # um minuto de sobreposição já tira
    ViagemTaxiDog.objects.filter(pk=viagem.pk).delete()
    ViagemTaxiDog.objects.create(
        fornecedor=d.fornecedor_a_fixo, veiculo=veiculo, motorista=d.rafael, data=HOJE,
        sentido=SentidoViagem.IDA, janela_inicio=local_(11), janela_fim=local_(12),
    )
    assert livres() == (d.rafael,)


def test_remanejar_para_livre_registra_previsto_e_foi(client, d, bob):
    resposta = _post(client, d.membro_operador_a_fixo, "remanejar", bob, recurso=str(d.rafael.uuid))
    assert any("Rafael" in m for m in _mensagens(resposta))
    bob.refresh_from_db()
    assert bob.profissional == d.rafael
    assert (bob.inicio, bob.fim) == (local_(10), local_(11))
    html = _html(client, d.membro_dono_a)
    assert "Previsto: Amanda · Foi: Rafael" in html


def test_remanejar_para_ocupado_volta_com_mensagem_e_nao_muda_nada(client, d, bob):
    _agendar(d.fornecedor_a_fixo, "kiko", local_(10, 30), profissional=d.rafael)
    resposta = _post(client, d.membro_dono_a, "remanejar", bob, recurso=str(d.rafael.uuid))
    assert any("ocupado" in m for m in _mensagens(resposta))
    bob.refresh_from_db()
    assert bob.profissional == d.profissional_a
    assert not AgendamentoEvento.objects.filter(agendamento=bob, tipo=TipoEvento.REMANEJADO).exists()


def test_remanejar_a_van_no_movel(client, d):
    parada = ParadaMovel.objects.create(
        fornecedor=d.fornecedor_a_movel, regiao=d.regiao, data=HOJE, horario_inicio=datetime.time(14), vagas=2
    )
    van_2 = Van.objects.create(fornecedor=d.fornecedor_a_movel, apelido="Van A2", placa="AAA2A22")
    thor = _agendar(d.fornecedor_a_movel, "thor", local_(14), van=d.van_a, parada=parada)
    html = _html(client, d.membro_dono_a)
    assert "Trocar a van" in html and "Van A2" in html
    _post(client, d.membro_dono_a, "remanejar", thor, recurso=str(van_2.uuid))
    thor.refresh_from_db()
    assert thor.van == van_2 and thor.parada_movel == parada
    assert "Previsto: Van A · Foi: Van A2" in _html(client, d.membro_dono_a)


def test_remanejar_com_recurso_ilegivel_nao_quebra(client, d, bob):
    resposta = _post(client, d.membro_dono_a, "remanejar", bob, recurso="nao-e-uuid")
    assert resposta.status_code == 302
    bob.refresh_from_db()
    assert bob.profissional == d.profissional_a


# ─── isolamento (§16.1) ───


@pytest.mark.parametrize("acao", ["chegou", "comecar", "concluir", "nao-compareceu", "remanejar"])
def test_empresa_b_nao_anda_a_fila_da_a(client, d, bob, acao):
    d.relogio.momento = local_(11, 30)
    resposta = _post(client, d.membro_dono_b, acao, bob, recurso=str(d.profissional_b.uuid))
    assert resposta.status_code == 404
    bob.refresh_from_db()
    assert bob.status == StatusAgendamento.AGENDADO and bob.chegada_real is None
    assert bob.profissional == d.profissional_a


def test_empresa_a_nao_remaneja_para_recurso_da_b(client, d, bob):
    resposta = _post(client, d.membro_dono_a, "remanejar", bob, recurso=str(d.profissional_b.uuid))
    assert resposta.status_code == 404
    bob.refresh_from_db()
    assert bob.profissional == d.profissional_a


def test_get_nas_acoes_nao_anda_a_fila(client, d, bob):
    client.force_login(d.membro_dono_a.user)
    assert client.get(f"{URL}atendimentos/{bob.uuid}/chegou/").status_code == 405


# ─── sem personalizar pela pessoa logada (§17.11.12, pendência 6) ───


def test_dois_operadores_da_mesma_empresa_veem_a_mesma_tela(client, d, bob):
    outro = Membro.objects.create(
        user=get_user_model().objects.create_user(username="operador_a_fixo_2"),
        empresa=d.empresa_a,
        fornecedor=d.fornecedor_a_fixo,
        papel=Membro.Papel.OPERADOR,
    )
    d.relogio.momento = local_(11, 20)
    # O token CSRF é da sessão, não da pessoa: sai da comparação (formulários e `hx-headers`).
    sem_token = re.compile(r"\b[A-Za-z0-9]{64}\b")
    primeiro = sem_token.sub("", _html(client, d.membro_operador_a_fixo, recurso=str(d.profissional_a.uuid)))
    segundo = sem_token.sub("", _html(client, outro, recurso=str(d.profissional_a.uuid)))
    assert primeiro == segundo
    assert "1 atendimento de Amanda" in primeiro
    assert "seus" not in primeiro.lower() and "você está" not in primeiro.lower()


# ─── G122 (k), T-026: o "Chegou" registra quem tocou ───


def test_chegou_registra_quem_tocou(d, bob):
    """`cancelamentos.md` §4.2 item 3 — numa contestação de ausência é preciso
    saber quem marcou a chegada. Evento `CHEGADA`, sem mudar status."""
    d.relogio.momento = local_(10, 2)

    fila.marcar_chegada(d.membro_operador_a_fixo, bob.uuid)

    evento = AgendamentoEvento.objects.get(agendamento=bob, tipo=TipoEvento.CHEGADA)
    assert (evento.de_status, evento.para_status) == (None, None)
    assert evento.ator_user == d.membro_operador_a_fixo.user
    assert (evento.ator_tipo, evento.origem) == (AtorTipo.FORNECEDOR, Origem.FORNECEDOR)


# ─── G111 (b), T-026: dois toques de verdade, em duas conexões ───


@pytest.mark.django_db(transaction=True, serialized_rollback=True)
def test_concorrencia_nao_compareceu_e_chegou_tem_uma_vencedora(d, bob):
    """Dois tablets: um declara a ausência às 11h20 enquanto o outro toca
    *"Chegou"*. A linha travada serializa os dois: o "Chegou" espera, acorda com
    o NAO_COMPARECEU já gravado e é recusado com mensagem — nunca uma chegada
    gravada num atendimento que já é ausência."""
    d.relogio.momento = local_(11, 20)

    de_t1, de_t2 = corrida(
        lambda: fila.declarar_nao_comparecimento(d.membro_dono_a, bob.uuid),
        lambda: fila.marcar_chegada(d.membro_operador_a_fixo, bob.uuid),
    )

    assert isinstance(de_t1, Agendamento), de_t1
    assert isinstance(de_t2, fila.AcaoRecusada), de_t2
    bob.refresh_from_db()
    assert (bob.status, bob.chegada_real) == (StatusAgendamento.NAO_COMPARECEU, None)
