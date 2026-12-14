"""T-091 — a função do profissional não é exclusiva (G134, decisão de 13/12/2026).

A mesma pessoa pode atender e dirigir, no Pet Shop e no Pet Móvel; só não está
num banho e numa viagem do taxi dog no mesmo horário.

- **O modelo**: dois booleanos com o CHECK `profissional_tem_funcao` (pelo menos
  uma) — `docs/arch/modelagem-dados.md` §3.2.
- **A trava do banco**: o trigger `motorista_sem_banho_no_horario`
  (`docs/arch/concorrencia-agenda.md` §10.2) recusa, dos DOIS lados, banho ativo ×
  viagem do mesmo profissional com janelas sobrepostas, com a borda `[)` da
  agenda. Chega como `ExclusionViolation` com o nome da trava.
- **As portas** dizem por quê, com o horário: a montagem (`criar_viagem`,
  `trocar_motorista_e_veiculo`) e o remanejo.
- **A oferta**: `horarios_livres_fixo` tira a pessoa da grade na janela da
  viagem dela (§4.18, §4.22), e o menu "…" da agenda não a oferece.
- **Tirar uma função** (ou desativar) de quem tem banho ou viagem por terminar é
  recusado, com o que resolver antes.

Relógio em 16/09/2026 (quarta) às 9h de parede; a agenda é a de 21/09.
"""

import datetime
from types import SimpleNamespace

import pytest
from django.core.exceptions import ValidationError
from django.db import connection
from psycopg.errors import CheckViolation, ExclusionViolation

from agendamentos.models import (
    AtorTipo,
    DiaSemana,
    Origem,
    Reserva,
    SentidoViagem,
    StatusAgendamento,
    ViagemTaxiDog,
)
from agendamentos.services import fila_do_dia as fila
from agendamentos.services.disponibilidade import criar_regra_disponibilidade, horarios_livres_fixo
from agendamentos.services.funcoes_do_profissional import conferir_mudanca_de_funcao, salvar_profissional
from agendamentos.services.remanejo import RemanejoInvalido, remanejar
from agendamentos.services.taxi_dog import criar_viagem, trocar_motorista_e_veiculo, validar_viagem
from fornecedores.models import Fornecedor, Profissional, Veiculo
from nucleo.tempo import instante_local
from tests.apoio_agenda import constraints_imediatas, corrida, criar_agendamento, deve_falhar_com

DIA = datetime.date(2026, 9, 21)  # segunda-feira
TRAVA = "motorista_sem_banho_no_horario"


def as_(hora, minuto=0, dia=DIA):
    return instante_local(dia, datetime.time(hora, minuto))


@pytest.fixture
def duas(agenda):
    """O Pet Shop A com o Rafael (`profissional_a2`) atendendo E dirigindo, um
    motorista só (Jorge), um segundo veículo, e uma reserva com taxi dog."""
    a = agenda
    Profissional.objects.filter(pk=a.profissional_a2.pk).update(dirige=True)
    a.profissional_a2.refresh_from_db()
    return SimpleNamespace(
        **vars(a),
        rafael=a.profissional_a2,
        amanda=a.profissional_a,
        jorge=Profissional.objects.create(fornecedor=a.fornecedor_a_fixo, nome="Jorge", dirige=True),
        veiculo2=Veiculo.objects.create(
            fornecedor=a.fornecedor_a_fixo, apelido="Kombi", placa="AAA2A22", capacidade_pets=4
        ),
        reserva_taxi=Reserva.objects.create(
            fornecedor=a.fornecedor_a_fixo, cliente=a.cliente, taxi_dog=True, taxi_dog_valor_centavos=0
        ),
    )


def viagem(d, inicio, fim, *, motorista=None, veiculo=None, **campos):
    """Pelo ORM, sem o serviço: é o banco que se testa."""
    campos.setdefault("sentido", SentidoViagem.IDA)
    return ViagemTaxiDog.objects.create(
        fornecedor=d.fornecedor_a_fixo,
        veiculo=veiculo or d.veiculo_a,
        motorista=motorista or d.rafael,
        data=DIA,
        janela_inicio=inicio,
        janela_fim=fim,
        **campos,
    )


def banho(d, inicio, fim, profissional=None, **campos):
    return criar_agendamento(d, inicio, fim, profissional=profissional or d.rafael, **campos)


# ─── O modelo: dois booleanos, pelo menos um ───


@pytest.mark.django_db
def test_pessoa_sem_funcao_nenhuma_e_recusada_pelo_banco(agenda):
    with deve_falhar_com(CheckViolation, "profissional_tem_funcao"):
        Profissional.objects.create(fornecedor=agenda.fornecedor_a_fixo, nome="Ninguém")


@pytest.mark.django_db
@pytest.mark.parametrize(
    ("atende", "dirige", "rotulo"),
    [(True, False, "Atende"), (False, True, "Dirige"), (True, True, "Atende e dirige")],
)
def test_as_tres_combinacoes_validas_existem_no_fixo_e_no_movel(agenda, atende, dirige, rotulo):
    """G134 — vale no Pet Shop e no Pet Móvel (no móvel, quem dirige a van)."""
    for fornecedor in (agenda.fornecedor_a_fixo, agenda.fornecedor_a_movel):
        pessoa = Profissional.objects.create(fornecedor=fornecedor, nome="Lia", atende=atende, dirige=dirige)
        assert pessoa.funcoes_display == rotulo


@pytest.mark.django_db
def test_salvar_profissional_devolve_o_check_como_mensagem(agenda):
    with pytest.raises(ValidationError) as erro:
        salvar_profissional(Profissional(fornecedor=agenda.fornecedor_a_fixo, nome="Ninguém"))
    assert "atende, dirige ou as duas coisas" in str(erro.value)


# ─── O banco: banho × viagem da mesma pessoa ───


@pytest.mark.django_db
def test_viagem_por_cima_de_um_banho_da_mesma_pessoa_e_recusada_pelo_banco(duas):
    constraints_imediatas()
    banho(duas, as_(14), as_(15))
    with deve_falhar_com(ExclusionViolation, TRAVA):
        viagem(duas, as_(14, 30), as_(15, 30))


@pytest.mark.django_db
def test_banho_por_cima_de_uma_viagem_da_mesma_pessoa_e_recusado_pelo_banco(duas):
    constraints_imediatas()
    viagem(duas, as_(14), as_(15))
    with deve_falhar_com(ExclusionViolation, TRAVA):
        banho(duas, as_(14, 30), as_(15, 30))


@pytest.mark.django_db
def test_controle_borda_meio_aberta_banho_que_comeca_quando_a_viagem_termina_passa(duas):
    """Borda `[)`, a mesma da `profissional_sem_sobreposicao`: 14h–15h e 15h–16h não
    se tocam — dos dois lados."""
    constraints_imediatas()
    viagem(duas, as_(14), as_(15))
    banho(duas, as_(15), as_(16))
    viagem(duas, as_(16), as_(17), sentido=SentidoViagem.VOLTA, veiculo=duas.veiculo2)
    assert ViagemTaxiDog.objects.count() == 2


@pytest.mark.django_db
def test_controle_outra_pessoa_no_mesmo_horario_passa(duas):
    """A trava é por pessoa: a Amanda dá banho enquanto o Rafael dirige."""
    constraints_imediatas()
    viagem(duas, as_(14), as_(15))
    banho(duas, as_(14), as_(15), profissional=duas.amanda)


@pytest.mark.django_db
@pytest.mark.parametrize(
    "status", [StatusAgendamento.CANCELADO, StatusAgendamento.EXPIRADO, StatusAgendamento.NAO_COMPARECEU]
)
def test_controle_banho_que_saiu_da_agenda_nao_segura_a_viagem(duas, status):
    constraints_imediatas()
    banho(duas, as_(14), as_(15), status=status)
    viagem(duas, as_(14), as_(15))


@pytest.mark.django_db
@pytest.mark.parametrize(
    "status", [StatusAgendamento.AGUARDANDO_PAGAMENTO, StatusAgendamento.AGENDADO, StatusAgendamento.EM_ANDAMENTO]
)
def test_todo_status_ativo_segura_a_viagem(duas, status):
    """`AGUARDANDO_PAGAMENTO` inclusive: é o que segura o horário nos 20 min do Pix."""
    constraints_imediatas()
    banho(duas, as_(14), as_(15), status=status)
    with deve_falhar_com(ExclusionViolation, TRAVA):
        viagem(duas, as_(14, 59), as_(16))  # um minuto de sobreposição basta


@pytest.mark.django_db
def test_controle_banho_concluido_nao_segura_a_viagem(duas):
    constraints_imediatas()
    banho(duas, as_(14), as_(15), status=StatusAgendamento.CONCLUIDO)
    viagem(duas, as_(14), as_(15))


@pytest.mark.django_db
def test_trocar_o_motorista_pelo_banco_para_quem_tem_banho_e_recusado(duas):
    """O lado da viagem no UPDATE: `motorista_id` e a janela também disparam."""
    constraints_imediatas()
    v = viagem(duas, as_(14), as_(15), motorista=duas.jorge)
    banho(duas, as_(14), as_(15))
    with deve_falhar_com(ExclusionViolation, TRAVA):
        ViagemTaxiDog.objects.filter(pk=v.pk).update(motorista=duas.rafael)
    outra = viagem(duas, as_(16), as_(17), veiculo=duas.veiculo2)
    with deve_falhar_com(ExclusionViolation, TRAVA):
        ViagemTaxiDog.objects.filter(pk=outra.pk).update(janela_inicio=as_(14, 30))


@pytest.mark.django_db
def test_so_o_fim_do_banho_crescendo_para_dentro_da_viagem_e_recusado(duas):
    constraints_imediatas()
    viagem(duas, as_(14), as_(15))
    ag = banho(duas, as_(13), as_(14))
    with deve_falhar_com(ExclusionViolation, TRAVA):
        type(ag).objects.filter(pk=ag.pk).update(fim=as_(14, 30))


@pytest.mark.django_db
def test_remanejar_pelo_banco_para_quem_esta_dirigindo_e_recusado(duas):
    """O UPDATE do `profissional_id` também dispara — e é o que pega uma porta
    que esqueça a conferência do serviço."""
    constraints_imediatas()
    viagem(duas, as_(14), as_(15))
    ag = banho(duas, as_(14), as_(15), profissional=duas.amanda)
    with deve_falhar_com(ExclusionViolation, TRAVA):
        type(ag).objects.filter(pk=ag.pk).update(profissional=duas.rafael)


@pytest.mark.django_db
def test_mudar_o_horario_do_banho_para_dentro_da_viagem_e_recusado(duas):
    """A remarcação grava `inicio`/`fim`: o UPDATE deles dispara a trava."""
    constraints_imediatas()
    viagem(duas, as_(14), as_(15))
    ag = banho(duas, as_(10), as_(11))
    with deve_falhar_com(ExclusionViolation, TRAVA):
        type(ag).objects.filter(pk=ag.pk).update(inicio=as_(14), fim=as_(15))


@pytest.mark.django_db
def test_reativar_um_banho_dentro_da_viagem_e_recusado(duas):
    """Um status que VOLTA a ser ativo ocupa de novo (o pedido de remarcação reativa)."""
    constraints_imediatas()
    ag = banho(duas, as_(14), as_(15), status=StatusAgendamento.CANCELADO)
    viagem(duas, as_(14), as_(15))
    with deve_falhar_com(ExclusionViolation, TRAVA):
        type(ag).objects.filter(pk=ag.pk).update(status=StatusAgendamento.AGENDADO)


@pytest.mark.django_db
def test_controle_transicao_que_continua_ativa_nao_dispara(duas):
    """`AGENDADO → EM_ANDAMENTO` não muda o que ocupa — o trigger nem roda (o
    `WHEN` filtra), e por isso não trava o Profissional depois do Agendamento,
    contra a ordem do §10.9. Prova: com uma sobreposição já gravada à força (o
    trigger desligado só para montar o caso), a transição passa."""
    constraints_imediatas()
    ag = banho(duas, as_(14), as_(15))
    with connection.cursor() as cursor:
        # As FKs adiadas da viagem deixam eventos pendentes, e o Postgres recusa
        # ALTER TABLE com eles: imediatas, disparam no INSERT.
        cursor.execute("SET CONSTRAINTS ALL IMMEDIATE")
        cursor.execute("ALTER TABLE agendamentos_viagemtaxidog DISABLE TRIGGER motorista_sem_banho_no_horario_viagem")
        viagem(duas, as_(14), as_(15))
        cursor.execute("ALTER TABLE agendamentos_viagemtaxidog ENABLE TRIGGER motorista_sem_banho_no_horario_viagem")
    type(ag).objects.filter(pk=ag.pk).update(status=StatusAgendamento.EM_ANDAMENTO)


# ─── As portas dizem por quê ───


@pytest.mark.django_db
def test_montar_viagem_com_motorista_que_tem_banho_diz_o_horario(duas):
    banho(duas, as_(14), as_(15))
    with pytest.raises(ValidationError) as erro:
        criar_viagem(
            fornecedor=duas.fornecedor_a_fixo,
            veiculo=duas.veiculo_a,
            motorista=duas.rafael,
            data=DIA,
            sentido=SentidoViagem.IDA,
            janela_inicio=as_(14, 30),
            janela_fim=as_(15, 30),
        )
    assert erro.value.message_dict["motorista"] == [
        "Rafael tem banho marcado das 14h às 15h. "
        "Escolha outro motorista, ou passe o banho para outra pessoa na agenda do dia."
    ]
    assert not ViagemTaxiDog.objects.exists()


@pytest.mark.django_db
def test_controle_montar_viagem_com_quem_atende_e_dirige_e_esta_livre_passa(duas):
    banho(duas, as_(10), as_(11))
    v = criar_viagem(
        fornecedor=duas.fornecedor_a_fixo,
        veiculo=duas.veiculo_a,
        motorista=duas.rafael,
        data=DIA,
        sentido=SentidoViagem.IDA,
        janela_inicio=as_(14),
        janela_fim=as_(15),
    )
    assert v.motorista == duas.rafael


@pytest.mark.django_db
def test_trocar_para_motorista_que_tem_banho_e_recusado_e_nada_muda(duas):
    v = viagem(duas, as_(14), as_(15), motorista=duas.jorge)
    banho(duas, as_(14), as_(15))
    with pytest.raises(ValidationError) as erro:
        trocar_motorista_e_veiculo(v, motorista=duas.rafael, veiculo=duas.veiculo_a)
    assert "Rafael tem banho marcado das 14h às 15h" in erro.value.message_dict["motorista"][0]
    v.refresh_from_db()
    assert v.motorista == duas.jorge


@pytest.mark.django_db
@pytest.mark.parametrize("mudanca", [{"dirige": False, "atende": True}, {"ativo": False}], ids=["tirou-dirige", "desativou"])
def test_montar_viagem_confere_o_motorista_relido_sob_a_trava(duas, mudanca):
    """A instância que a tela leu ainda diz "dirige, ativo"; o banco já não (o
    Admin acabou de mudar). A montagem confere a linha travada, não a da tela."""
    lido_pela_tela = Profissional.objects.get(pk=duas.jorge.pk)
    Profissional.objects.filter(pk=duas.jorge.pk).update(**mudanca)
    with pytest.raises(ValidationError) as erro:
        criar_viagem(
            fornecedor=duas.fornecedor_a_fixo,
            veiculo=duas.veiculo_a,
            motorista=lido_pela_tela,
            data=DIA,
            sentido=SentidoViagem.IDA,
            janela_inicio=as_(14),
            janela_fim=as_(15),
        )
    assert "motorista" in erro.value.message_dict
    assert not ViagemTaxiDog.objects.exists()


@pytest.mark.django_db
def test_trocar_so_o_veiculo_mantendo_o_motorista_passa(duas):
    """Controle: reconferir o motorista não inventa conflito com a própria viagem."""
    v = viagem(duas, as_(14), as_(15))
    trocada = trocar_motorista_e_veiculo(v, motorista=duas.rafael, veiculo=duas.veiculo2)
    assert trocada.veiculo == duas.veiculo2


@pytest.mark.django_db
def test_so_quem_dirige_pode_ser_motorista(duas):
    v = ViagemTaxiDog(
        fornecedor=duas.fornecedor_a_fixo,
        veiculo=duas.veiculo_a,
        motorista=duas.amanda,  # só atende
        data=DIA,
        sentido=SentidoViagem.IDA,
        janela_inicio=as_(14),
        janela_fim=as_(15),
    )
    with pytest.raises(ValidationError) as erro:
        validar_viagem(v)
    assert erro.value.message_dict["motorista"] == ["Só quem dirige pode ser motorista."]


@pytest.mark.django_db
def test_remanejar_para_quem_esta_dirigindo_diz_o_horario(duas):
    viagem(duas, as_(14), as_(15))
    ag = banho(duas, as_(14), as_(15), profissional=duas.amanda, status=StatusAgendamento.AGENDADO)
    with pytest.raises(RemanejoInvalido) as erro:
        remanejar(ag, duas.rafael, ator_user=None, ator_tipo=AtorTipo.FORNECEDOR, origem=Origem.FORNECEDOR)
    assert str(erro.value) == "Rafael está dirigindo o taxi dog das 14h às 15h."
    ag.refresh_from_db()
    assert ag.profissional == duas.amanda


@pytest.mark.django_db
def test_remanejar_para_quem_so_dirige_e_recusado(duas):
    ag = banho(duas, as_(14), as_(15), profissional=duas.amanda, status=StatusAgendamento.AGENDADO)
    with pytest.raises(RemanejoInvalido, match="Jorge só dirige"):
        remanejar(ag, duas.jorge, ator_user=None, ator_tipo=AtorTipo.FORNECEDOR, origem=Origem.FORNECEDOR)


# ─── A oferta: a grade e o menu "…" ───


@pytest.mark.django_db
def test_a_grade_tira_quem_dirige_da_janela_da_viagem_e_devolve_depois(duas):
    """§4.18 — o que a grade mostra, a reserva aceita: com a viagem do Rafael das
    14h às 15h, às 14h só a Amanda está livre; às 15h os dois."""
    criar_regra_disponibilidade(duas.fornecedor_a_fixo, DiaSemana.SEGUNDA, datetime.time(9), datetime.time(18))
    viagem(duas, as_(14), as_(15))
    livres = {h.inicio: h.profissionais for h in horarios_livres_fixo(duas.fornecedor_a_fixo, DIA, 60)}
    assert livres[as_(14)] == [duas.amanda]
    assert livres[as_(13, 30)] == [duas.amanda]  # 13h30–14h30 encosta na viagem
    assert livres[as_(15)] == [duas.amanda, duas.rafael]


@pytest.mark.django_db
def test_a_grade_nao_oferece_atendimento_longo_que_engole_a_viagem(duas):
    """Um serviço de 3h das 13h às 16h contém a viagem das 14h às 14h30 inteira:
    nem o início nem o fim caem dentro dela, e mesmo assim o Rafael não está livre."""
    criar_regra_disponibilidade(duas.fornecedor_a_fixo, DiaSemana.SEGUNDA, datetime.time(9), datetime.time(18))
    viagem(duas, as_(14), as_(14, 30))
    livres = {h.inicio: h.profissionais for h in horarios_livres_fixo(duas.fornecedor_a_fixo, DIA, 180)}
    assert livres[as_(13)] == [duas.amanda]
    assert livres[as_(14, 30)] == [duas.amanda, duas.rafael]


@pytest.mark.django_db
def test_controle_quem_so_dirige_nunca_entra_na_grade(duas):
    criar_regra_disponibilidade(duas.fornecedor_a_fixo, DiaSemana.SEGUNDA, datetime.time(9), datetime.time(18))
    for horario in horarios_livres_fixo(duas.fornecedor_a_fixo, DIA, 60):
        assert duas.jorge not in horario.profissionais


@pytest.mark.django_db
def test_menu_da_agenda_nao_oferece_quem_esta_dirigindo(duas):
    ag = banho(duas, as_(14), as_(15), profissional=duas.amanda, status=StatusAgendamento.AGENDADO)
    cartao = SimpleNamespace(agendamento=ag, recurso=duas.amanda, inicio=ag.inicio, fim=ag.fim)
    recursos = [duas.amanda, duas.rafael]
    assert fila.recursos_livres(cartao, [cartao], recursos) == [duas.rafael]
    dirigindo = {duas.rafael.pk: [(as_(14, 30), as_(15, 30))]}
    assert fila.recursos_livres(cartao, [cartao], recursos, dirigindo) == []


# ─── Tirar uma função de quem tem compromisso ───


def _com(pessoa, **mudancas):
    copia = Profissional.objects.get(pk=pessoa.pk)
    for campo, valor in mudancas.items():
        setattr(copia, campo, valor)
    return copia


@pytest.mark.django_db
def test_tirar_atende_de_quem_tem_banho_por_terminar_e_recusado(duas, relogio):
    banho(duas, as_(14), as_(15))
    with pytest.raises(ValidationError) as erro:
        conferir_mudanca_de_funcao(_com(duas.rafael, atende=False))
    assert erro.value.message_dict["atende"] == [
        "Rafael tem banho marcado em 21/09 às 14h. Passe os banhos para outra pessoa na agenda do dia antes."
    ]


@pytest.mark.django_db
def test_tirar_dirige_de_quem_tem_viagem_por_terminar_e_recusado(duas, relogio):
    viagem(duas, as_(14), as_(15))
    with pytest.raises(ValidationError) as erro:
        conferir_mudanca_de_funcao(_com(duas.rafael, dirige=False))
    assert erro.value.message_dict["dirige"] == [
        "Rafael é motorista do taxi dog em 21/09 às 14h. Troque o motorista da viagem antes."
    ]


@pytest.mark.django_db
def test_desativar_quem_tem_banho_e_viagem_junta_as_duas_mensagens_no_ativo(duas, relogio):
    viagem(duas, as_(14), as_(15))
    banho(duas, as_(10), as_(11))
    with pytest.raises(ValidationError) as erro:
        conferir_mudanca_de_funcao(_com(duas.rafael, ativo=False))
    [mensagem] = erro.value.message_dict["ativo"]
    assert "banho marcado em 21/09 às 10h" in mensagem
    assert "motorista do taxi dog em 21/09 às 14h" in mensagem


@pytest.mark.django_db
def test_controle_tirar_a_funcao_sem_compromisso_futuro_passa(duas, relogio):
    """O que já terminou (antes do relógio, 16/09 9h) não segura ninguém; e
    acrescentar uma função nunca é recusado."""
    ontem = datetime.date(2026, 9, 15)
    banho(duas, as_(14, dia=ontem), as_(15, dia=ontem))
    ViagemTaxiDog.objects.create(
        fornecedor=duas.fornecedor_a_fixo,
        veiculo=duas.veiculo_a,
        motorista=duas.rafael,
        data=ontem,
        sentido=SentidoViagem.IDA,
        janela_inicio=as_(8, dia=ontem),
        janela_fim=as_(9, dia=ontem),
    )
    salvar_profissional(_com(duas.rafael, dirige=False))
    salvar_profissional(_com(duas.amanda, dirige=True))
    duas.rafael.refresh_from_db()
    duas.amanda.refresh_from_db()
    assert (duas.rafael.atende, duas.rafael.dirige) == (True, False)
    assert (duas.amanda.atende, duas.amanda.dirige) == (True, True)


def _oferece_taxi_dog(fornecedor):
    Fornecedor.objects.filter(pk=fornecedor.pk).update(
        taxi_dog_modo=Fornecedor.TaxiDogModo.INCLUSO, taxi_dog_preco_centavos=None, deslocamento_medio_minutos=20
    )


@pytest.mark.django_db
@pytest.mark.parametrize("mudanca", [{"dirige": False, "atende": True}, {"ativo": False}])
def test_pet_shop_com_taxi_dog_nao_fica_sem_ninguem_que_dirige(duas, relogio, mudanca):
    """Thábata, 14/12/2026 (G144 (f)): o Pet Shop que oferece taxi dog precisa
    de quem dirige — tirar o último motorista é recusado, como no autocadastro."""
    _oferece_taxi_dog(duas.fornecedor_a_fixo)
    salvar_profissional(_com(duas.rafael, dirige=False))  # ainda sobra o Jorge
    with pytest.raises(ValidationError) as erro:
        conferir_mudanca_de_funcao(_com(duas.jorge, **mudanca))
    campo = "ativo" if "ativo" in mudanca else "dirige"
    assert erro.value.message_dict[campo] == [
        "Jorge é a única pessoa que dirige o taxi dog. "
        "Cadastre outra pessoa que dirige, ou deixe de oferecer o taxi dog, antes."
    ]


@pytest.mark.django_db
def test_controle_pet_shop_sem_taxi_dog_pode_ficar_sem_quem_dirige(duas, relogio):
    Fornecedor.objects.filter(pk=duas.fornecedor_a_fixo.pk).update(
        taxi_dog_modo=Fornecedor.TaxiDogModo.NAO_OFERECE, taxi_dog_preco_centavos=None
    )
    salvar_profissional(_com(duas.rafael, dirige=False))
    salvar_profissional(_com(duas.jorge, ativo=False))
    assert not Profissional.objects.filter(fornecedor=duas.fornecedor_a_fixo, ativo=True, dirige=True).exists()


@pytest.mark.django_db
def test_pet_movel_nao_fica_sem_ninguem_que_dirige(agenda, relogio):
    movel = agenda.fornecedor_a_movel
    paula = Profissional.objects.create(fornecedor=movel, nome="Paula", atende=True, dirige=True)
    with pytest.raises(ValidationError) as erro:
        conferir_mudanca_de_funcao(_com(paula, dirige=False))
    assert erro.value.message_dict["dirige"] == [
        "Paula é a única pessoa que dirige a van. Cadastre outra pessoa que dirige antes."
    ]
    Profissional.objects.create(fornecedor=movel, nome="Bruno", dirige=True)
    salvar_profissional(_com(paula, dirige=False))


@pytest.mark.django_db
def test_por_terminar_e_fim_depois_de_agora_na_borda(duas, relogio):
    """O banho que terminou exatamente agora não segura; o que termina um minuto
    depois, sim (inclui o que está em andamento)."""
    from tests.apoio_agenda import AGORA

    um_minuto = datetime.timedelta(minutes=1)
    ag = banho(duas, AGORA - datetime.timedelta(hours=1), AGORA, status=StatusAgendamento.EM_ANDAMENTO)
    conferir_mudanca_de_funcao(_com(duas.rafael, atende=False))
    type(ag).objects.filter(pk=ag.pk).update(fim=AGORA + um_minuto)
    with pytest.raises(ValidationError):
        conferir_mudanca_de_funcao(_com(duas.rafael, atende=False))


@pytest.mark.django_db
def test_quem_ja_estava_inativo_nao_e_conferido(duas, relogio):
    banho(duas, as_(14), as_(15))
    Profissional.objects.filter(pk=duas.rafael.pk).update(ativo=False)
    conferir_mudanca_de_funcao(_com(duas.rafael, atende=False))


@pytest.mark.django_db
def test_controle_cancelado_nao_segura_a_funcao(duas, relogio):
    banho(duas, as_(14), as_(15), status=StatusAgendamento.CANCELADO)
    salvar_profissional(_com(duas.rafael, atende=False))


# ─── O Admin passa pela mesma regra, e a devolve no formulário ───


def _dados_do_admin(pessoa, **mudancas):
    dados = {
        "fornecedor": str(pessoa.fornecedor_id),
        "nome": pessoa.nome,
        "atende": "on" if pessoa.atende else "",
        "dirige": "on" if pessoa.dirige else "",
        "ativo": "on" if pessoa.ativo else "",
    }
    dados.update(mudancas)
    return {k: v for k, v in dados.items() if v != ""}


@pytest.mark.django_db
def test_admin_recusa_tirar_atende_de_quem_tem_banho_e_nada_muda(duas, relogio, admin_client):
    from django.urls import reverse

    banho(duas, as_(14), as_(15))
    url = reverse("admin:fornecedores_profissional_change", args=[duas.rafael.pk])
    resposta = admin_client.post(url, _dados_do_admin(duas.rafael, atende=""))

    assert resposta.status_code == 200  # o formulário volta, sem 500
    assert "Rafael tem banho marcado em 21/09 às 14h." in resposta.content.decode()
    duas.rafael.refresh_from_db()
    assert duas.rafael.atende


@pytest.mark.django_db
def test_admin_sem_funcao_nenhuma_volta_a_mensagem_do_check(duas, admin_client):
    from django.urls import reverse

    url = reverse("admin:fornecedores_profissional_change", args=[duas.amanda.pk])
    resposta = admin_client.post(url, _dados_do_admin(duas.amanda, atende=""))

    assert resposta.status_code == 200
    assert "atende, dirige ou as duas coisas" in resposta.content.decode()


@pytest.mark.django_db
def test_admin_acrescentar_dirige_passa(duas, admin_client):
    from django.urls import reverse

    url = reverse("admin:fornecedores_profissional_change", args=[duas.amanda.pk])
    resposta = admin_client.post(url, _dados_do_admin(duas.amanda, dirige="on"))

    assert resposta.status_code == 302
    duas.amanda.refresh_from_db()
    assert (duas.amanda.atende, duas.amanda.dirige) == (True, True)


# ─── Concorrência real: a reserva e a montagem se serializam no Profissional ───


@pytest.mark.django_db(transaction=True, serialized_rollback=True)
def test_banho_e_viagem_simultaneos_da_mesma_pessoa_um_so_entra(duas):
    """t1 trava o Rafael e grava o banho (como `criar_reserva`, §10.9 E) e segura;
    t2 monta a viagem dele no mesmo horário e ESPERA o Profissional. Quando t1
    comita, t2 enxerga o banho — a mensagem com o horário, nada gravado."""

    def reserva():
        Profissional.objects.select_for_update().get(pk=duas.rafael.pk)
        constraints_imediatas()
        return banho(duas, as_(14), as_(15))

    def montagem():
        return criar_viagem(
            fornecedor=duas.fornecedor_a_fixo,
            veiculo=duas.veiculo_a,
            motorista=duas.rafael,
            data=DIA,
            sentido=SentidoViagem.IDA,
            janela_inicio=as_(14),
            janela_fim=as_(15),
        )

    primeiro, segundo = corrida(reserva, montagem)
    assert primeiro.pk is not None
    assert isinstance(segundo, ValidationError), segundo
    assert "Rafael tem banho marcado das 14h às 15h" in segundo.message_dict["motorista"][0]
    assert not ViagemTaxiDog.objects.exists()


@pytest.mark.django_db(transaction=True, serialized_rollback=True)
def test_viagem_e_banho_simultaneos_pelo_orm_o_trigger_serializa(duas):
    """Sem serviço nenhum dos dois lados: t1 grava a viagem pelo ORM (o trigger
    trava o Rafael) e segura; t2 grava o banho pelo ORM e espera no trigger. É a
    prova de que a trava vale para a porta que esquecer o lock."""

    def so_viagem():
        return viagem(duas, as_(14), as_(15))

    def so_banho():
        constraints_imediatas()
        return banho(duas, as_(14, 30), as_(15, 30))

    primeiro, segundo = corrida(so_viagem, so_banho)
    assert primeiro.pk is not None
    assert isinstance(segundo.__cause__, ExclusionViolation), segundo
    assert segundo.__cause__.diag.constraint_name == TRAVA


@pytest.mark.django_db(transaction=True, serialized_rollback=True)
def test_montagem_espera_o_fornecedor_antes_de_travar_o_motorista(duas):
    """§10.9 — o fechar o dia trava o Fornecedor e depois as pessoas. Com o
    Fornecedor preso, a montagem espera NELE, sem ter travado o motorista ainda:
    se travasse a pessoa antes (e pegasse o Fornecedor só no COMMIT, pela FK
    adiada), os dois se travariam um ao outro."""
    import threading

    from django.db import transaction

    from fornecedores.models import Fornecedor
    from tests.apoio_agenda import aguardar, em_thread, esperando_lock, travado_por_outra_conexao

    travou, liberar, resultado = threading.Event(), threading.Event(), {}

    def fechamento():
        with transaction.atomic():
            Fornecedor.objects.select_for_update().get(pk=duas.fornecedor_a_fixo.pk)
            travou.set()
            liberar.wait(timeout=10)

    def montagem():
        travou.wait(timeout=10)
        return criar_viagem(
            fornecedor=duas.fornecedor_a_fixo,
            veiculo=duas.veiculo_a,
            motorista=duas.rafael,
            data=DIA,
            sentido=SentidoViagem.IDA,
            janela_inicio=as_(14),
            janela_fim=as_(15),
        )

    threads = [em_thread(fechamento, resultado, "t1"), em_thread(montagem, resultado, "t2")]
    assert travou.wait(timeout=10)
    assert aguardar(lambda: esperando_lock() >= 1), "a montagem deveria esperar o Fornecedor"
    assert not travado_por_outra_conexao(Profissional, duas.rafael.pk)  # o motorista ainda livre
    liberar.set()
    for thread in threads:
        thread.join(timeout=10)
    assert isinstance(resultado["t2"], ViagemTaxiDog), resultado


# ─── A migration: `funcao` vira os dois booleanos, e volta ───

ANTES = [("fornecedores", "0012_coordenada_da_loja")]
DEPOIS = [("fornecedores", "0013_profissional_funcoes_nao_exclusivas")]


@pytest.mark.django_db(transaction=True, serialized_rollback=True)
def test_migration_leva_funcao_aos_booleanos_e_volta():
    """Expand/contract (skill `migration-segura`): ATENDE → só `atende`, DIRIGE →
    só `dirige`; o código novo insere sem `funcao` (a coluna fica nula); a volta
    recompõe `funcao` pelos booleanos — quem tem as duas volta como ATENDE."""
    from django.db.migrations.executor import MigrationExecutor

    try:
        executor = MigrationExecutor(connection)
        executor.migrate(ANTES)
        apps = executor.loader.project_state(ANTES).apps
        Fornecedor = apps.get_model("fornecedores", "Fornecedor")
        Empresa = apps.get_model("fornecedores", "Empresa")
        ProfissionalAntigo = apps.get_model("fornecedores", "Profissional")
        empresa = Empresa.objects.create(razao_social="Migração Ltda", cnpj="11222333000181")
        loja = Fornecedor.objects.create(
            empresa=empresa, nome="Loja", tipo="FIXO", endereco_cep="09725000",
            endereco_logradouro="Rua", endereco_numero="1",
        )
        banhista = ProfissionalAntigo.objects.create(fornecedor=loja, nome="Ana", funcao="ATENDE").pk
        motorista = ProfissionalAntigo.objects.create(fornecedor=loja, nome="Zé", funcao="DIRIGE").pk

        executor = MigrationExecutor(connection)
        executor.migrate(DEPOIS)
        Novo = executor.loader.project_state(DEPOIS).apps.get_model("fornecedores", "Profissional")
        assert (Novo.objects.get(pk=banhista).atende, Novo.objects.get(pk=banhista).dirige) == (True, False)
        assert (Novo.objects.get(pk=motorista).atende, Novo.objects.get(pk=motorista).dirige) == (False, True)
        as_duas = Novo.objects.create(fornecedor_id=loja.pk, nome="Lia", atende=True, dirige=True).pk
        with connection.cursor() as cursor:
            cursor.execute("SELECT funcao FROM fornecedores_profissional WHERE id = %s", [as_duas])
            assert cursor.fetchone() == (None,)

        executor = MigrationExecutor(connection)
        executor.migrate(ANTES)
        with connection.cursor() as cursor:
            cursor.execute(
                "SELECT id, funcao FROM fornecedores_profissional WHERE id IN (%s, %s, %s)",
                [banhista, motorista, as_duas],
            )
            assert dict(cursor.fetchall()) == {banhista: "ATENDE", motorista: "DIRIGE", as_duas: "ATENDE"}
    finally:
        executor = MigrationExecutor(connection)
        executor.migrate(executor.loader.graph.leaf_nodes())


# ─── O contract (T-092): a coluna `funcao` sai do banco, e volta ───

DROP_DA_FUNCAO = [("fornecedores", "0014_drop_coluna_funcao")]


def _coluna_funcao():
    """`(tipo, aceita nulo)` da coluna `funcao`, ou None se ela não existe."""
    with connection.cursor() as cursor:
        cursor.execute(
            "SELECT data_type, is_nullable FROM information_schema.columns "
            "WHERE table_name = 'fornecedores_profissional' AND column_name = 'funcao'"
        )
        return cursor.fetchone()


@pytest.mark.django_db(transaction=True, serialized_rollback=True)
def test_migration_do_drop_tira_funcao_e_a_volta_recompoe_pelos_booleanos():
    """T-092: a ida tira a coluna e não toca nas pessoas; a volta a recria nula,
    como a 0013 a deixou, com ATENDE para quem atende e DIRIGE para o resto — quem
    tem as duas volta como ATENDE —, e a 0013, voltando, devolve o NOT NULL."""
    from django.db.migrations.executor import MigrationExecutor

    try:
        executor = MigrationExecutor(connection)
        executor.migrate(DEPOIS)
        apps = executor.loader.project_state(DEPOIS).apps
        Empresa = apps.get_model("fornecedores", "Empresa")
        Fornecedor = apps.get_model("fornecedores", "Fornecedor")
        Pessoa = apps.get_model("fornecedores", "Profissional")
        empresa = Empresa.objects.create(razao_social="Migração Ltda", cnpj="11222333000181")
        loja = Fornecedor.objects.create(
            empresa=empresa, nome="Loja", tipo="FIXO", endereco_cep="09725000",
            endereco_logradouro="Rua", endereco_numero="1",
        )
        pessoas = {
            (atende, dirige): Pessoa.objects.create(fornecedor=loja, nome=nome, atende=atende, dirige=dirige).pk
            for nome, atende, dirige in (("Ana", True, False), ("Zé", False, True), ("Lia", True, True))
        }
        assert _coluna_funcao() == ("character varying", "YES")  # a 0013 deixou a coluna, nula

        executor = MigrationExecutor(connection)
        executor.migrate(DROP_DA_FUNCAO)
        assert _coluna_funcao() is None
        Depois = executor.loader.project_state(DROP_DA_FUNCAO).apps.get_model("fornecedores", "Profissional")
        assert {
            (p.atende, p.dirige): p.pk for p in Depois.objects.filter(pk__in=pessoas.values())
        } == pessoas

        executor = MigrationExecutor(connection)
        executor.migrate(DEPOIS)
        assert _coluna_funcao() == ("character varying", "YES")
        with connection.cursor() as cursor:
            cursor.execute(
                "SELECT id, funcao FROM fornecedores_profissional WHERE id = ANY(%s)", [list(pessoas.values())]
            )
            funcao_por_pessoa = dict(cursor.fetchall())
        assert funcao_por_pessoa == {
            pessoas[(True, False)]: "ATENDE",
            pessoas[(False, True)]: "DIRIGE",
            pessoas[(True, True)]: "ATENDE",
        }

        executor = MigrationExecutor(connection)
        executor.migrate(ANTES)
        assert _coluna_funcao() == ("character varying", "NO")
    finally:
        executor = MigrationExecutor(connection)
        executor.migrate(executor.loader.graph.leaf_nodes())
