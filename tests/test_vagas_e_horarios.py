"""T-023 — Vagas (Pet Móvel) e Horários (Pet Shop): a tela do dono.

`docs/arch/telas.md` §17.11.10 · mock `vagas-e-horarios.html` · `marca-identidade.md`
§7.3. O "Pronto quando" da tarefa:

- o teto bloqueia com a mensagem e a linha da colisão (mock 3);
- sem van → *"Cadastre suas vans primeiro"* (mock 8);
- exceção de um dia só onde não há reserva (mock 6, 7);
- com cliente só muda o nº de vagas (mock 7, §3.5.5.9).

E o que a tela acrescenta aos serviços: editar o roteiro vale na hora para as
semanas já geradas onde não há reserva (mock 4); o Pet Shop troca o horário da
loja de um dia (P2, P3) e fecha horários só num dia, sem passar por cima de
cliente (P5).

O relógio é o da fixture `relogio`: quarta, 16/09/2026, 9h de parede. A fixture
`agenda` já tem `parada_a` (segunda 21/09, 11h, 1 vaga, à mão) — ela não toca as
15h destes testes.
"""

import datetime
from types import SimpleNamespace

import pytest
from django.core.exceptions import ValidationError
from django.db import IntegrityError, transaction
from django.urls import reverse

from agendamentos.models import (
    Bloqueio,
    DiaSemana,
    PadraoParadaMovel,
    ParadaMovel,
    RegraDisponibilidade,
)
from agendamentos.services.parada_movel import ParadaComReserva
from agendamentos.services.vagas_e_horarios import (
    FechamentoComCliente,
    HorarioInvalido,
    Intervalo,
    TetoNaTela,
    fechar_horarios,
    fechar_pedacos_livres,
    fechar_vaga_do_dia,
    proximas_semanas_fixo,
    proximas_semanas_movel,
    salvar_horario_do_dia,
    salvar_linha_do_roteiro,
    salvar_vaga_do_dia,
    tirar_do_roteiro,
    titulo_da_semana,
)
from fornecedores.models import AtendimentoRegiao, Profissional, Van
from nucleo.tempo import instante_local
from regioes.models import Regiao
from tests.apoio_agenda import criar_agendamento, travado_por_outra_conexao

URL = reverse("vagas_e_horarios")
SEGUNDA = datetime.date(2026, 9, 21)
SEGUNDA_2 = datetime.date(2026, 9, 28)
T15 = datetime.time(15)


@pytest.fixture
def movel(agenda, relogio):
    """O móvel da empresa A com TRÊS vans, a cidade da fixture e uma segunda
    cidade coberta. Vaga de 60 min (`duas_empresas`)."""
    f = agenda.fornecedor_a_movel
    Van.objects.create(fornecedor=f, apelido="Van 2", placa="AAA0A02")
    Van.objects.create(fornecedor=f, apelido="Van 3", placa="AAA0A03")
    outra = Regiao.objects.create(nome="Santo André", uf="SP", tipo=Regiao.Tipo.CIDADE)
    AtendimentoRegiao.objects.create(fornecedor=f, regiao=outra, tipo=AtendimentoRegiao.Tipo.ATENDIMENTO_MOVEL)
    return SimpleNamespace(**vars(agenda), fornecedor=f, cidade=agenda.regiao, outra=outra)


def linha(movel, vagas=3, hora=T15, regiao=None, dia=DiaSemana.SEGUNDA):
    return salvar_linha_do_roteiro(
        PadraoParadaMovel(
            fornecedor=movel.fornecedor,
            regiao=regiao or movel.cidade,
            dia_semana=dia,
            horario_inicio=hora,
            vagas=vagas,
        )
    )


def padrao(movel, hora=T15):
    return PadraoParadaMovel.objects.get(fornecedor=movel.fornecedor, horario_inicio=hora)


def parada_em(movel, data, hora=T15):
    return ParadaMovel.objects.get(fornecedor=movel.fornecedor, data=data, horario_inicio=hora)


def agendar(movel, parada):
    inicio, fim = parada.intervalo(60)
    return criar_agendamento(
        movel, inicio, fim, van=movel.van_a, parada_movel=parada, reserva=movel.reserva_a_movel
    )


# ═══════════════════════ Pet Móvel — o roteiro ═══════════════════════


@pytest.mark.django_db
def test_linha_nova_ja_vale_para_as_proximas_semanas(movel):
    """Mock 4: *"Já vale para as próximas semanas"* — a linha gera as paradas do
    horizonte na hora, sem esperar o gerador diário."""
    linha(movel)

    datas = list(
        ParadaMovel.objects.filter(origem_padrao=padrao(movel), ativa=True).values_list("data", flat=True)
    )
    assert datas[:2] == [SEGUNDA, SEGUNDA_2]
    assert all(d.weekday() == 0 for d in datas)


@pytest.mark.django_db
def test_o_teto_bloqueia_o_roteiro_com_a_mensagem_e_a_linha_da_colisao(movel):
    """Mock 3 — a primeira linha é a do documento; a segunda, com o que colidiu.
    E nada é salvo: nem a linha, nem parada nenhuma."""
    linha(movel, vagas=3)

    with pytest.raises(TetoNaTela) as erro:
        linha(movel, vagas=1, regiao=movel.outra)

    assert erro.value.mensagem == "Você tem 3 vans, e está abrindo 4 horários às 15h."
    assert erro.value.colisao == (
        "Na segunda às 15h já há 3 vagas em Cidade Teste. Diminua uma delas ou cadastre outra van."
    )
    assert not PadraoParadaMovel.objects.filter(regiao=movel.outra).exists()
    assert not ParadaMovel.objects.filter(regiao=movel.outra).exists()


@pytest.mark.django_db
def test_a_colisao_cita_a_linha_que_cruzou_de_verdade(movel):
    """Mock 3, nota: com vaga de 60 min, a parada das 14h30 também cruza as 15h
    — a mensagem cita as 14h30, não as 15h."""
    linha(movel, vagas=3, hora=datetime.time(14, 30))

    with pytest.raises(TetoNaTela) as erro:
        linha(movel, vagas=1, regiao=movel.outra)

    assert "Na segunda às 14h30 já há 3 vagas em Cidade Teste." in erro.value.colisao


@pytest.mark.django_db
def test_editar_o_roteiro_vale_na_hora_onde_nao_ha_reserva(movel):
    """§17.11.10 — a semana sem cliente acompanha a linha; a com cliente fica
    como estava e volta em `continuam` (mock 4)."""
    linha(movel, vagas=2)
    agendar(movel, parada_em(movel, SEGUNDA))
    editada = padrao(movel)
    editada.horario_inicio = datetime.time(16)

    resultado = salvar_linha_do_roteiro(editada)

    assert resultado.continuam == [SEGUNDA]
    assert parada_em(movel, SEGUNDA).horario_inicio == T15  # com cliente: intocada
    assert parada_em(movel, SEGUNDA_2, datetime.time(16)).vagas == 2
    assert not ParadaMovel.objects.filter(data=SEGUNDA_2, horario_inicio=T15).exists()


@pytest.mark.django_db
def test_editar_o_roteiro_nao_desfaz_a_excecao_de_um_dia(movel):
    """O dia que o dono mudou só naquela semana (feriado fechado, vagas a mais)
    não volta a ser o roteiro quando a linha muda."""
    linha(movel, vagas=2)
    fechar_vaga_do_dia(parada_em(movel, SEGUNDA))
    editada = padrao(movel)
    editada.vagas = 3

    salvar_linha_do_roteiro(editada)

    feriado = parada_em(movel, SEGUNDA)
    assert (feriado.ativa, feriado.vagas) == (False, 2)
    assert parada_em(movel, SEGUNDA_2).vagas == 3


@pytest.mark.django_db
def test_com_cliente_o_roteiro_so_leva_o_numero_de_vagas(movel):
    """§3.5.5.9 — com reserva, só `vagas` muda, e nunca abaixo do reservado."""
    linha(movel, vagas=2)
    agendar(movel, parada_em(movel, SEGUNDA))
    editada = padrao(movel)
    editada.vagas = 3

    resultado = salvar_linha_do_roteiro(editada)

    assert parada_em(movel, SEGUNDA).vagas == 3
    assert resultado.continuam == []


@pytest.mark.django_db
def test_tirar_do_roteiro_fecha_o_que_esta_livre_e_mantem_o_que_tem_cliente(movel):
    """Mock 4: *"saiu do roteiro, mas continua aberta em 1 dia com cliente
    agendado"*. A linha se desliga — não se apaga (T-018)."""
    linha(movel, vagas=2)
    agendar(movel, parada_em(movel, SEGUNDA))

    resultado = tirar_do_roteiro(padrao(movel))

    assert resultado.continuam == [SEGUNDA]
    assert parada_em(movel, SEGUNDA).ativa is True
    assert parada_em(movel, SEGUNDA_2).ativa is False
    assert padrao(movel).ativo is False


@pytest.mark.django_db
def test_a_linha_tirada_volta_e_reabre_o_que_o_roteiro_fechou(movel):
    """Tirar e devolver a linha não é "big deal" (Thábata, 11/12/2026): o UNIQUE
    do roteiro não olha `ativo`, então adicionar de novo a mesma linha reativa a
    tirada e REABRE as semanas que o "Tirar" fechou, com as vagas de agora. O
    feriado fechado à mão continua fechado — reabri-lo venderia um dia sem van
    (revisor de agenda). As semanas sem parada nascem."""
    linha(movel, vagas=2)
    fechar_vaga_do_dia(parada_em(movel, SEGUNDA))  # o "feriado"
    ultima = ParadaMovel.objects.filter(origem_padrao=padrao(movel)).order_by("-data").first()
    ultima.delete()  # uma semana que a linha ainda não tinha gerado
    tirar_do_roteiro(padrao(movel))
    assert parada_em(movel, SEGUNDA_2).fechada_pelo_roteiro is True
    assert parada_em(movel, SEGUNDA).fechada_pelo_roteiro is False

    linha(movel, vagas=1)

    assert PadraoParadaMovel.objects.filter(fornecedor=movel.fornecedor).count() == 1
    assert padrao(movel).ativo is True
    feriado = parada_em(movel, SEGUNDA)
    assert (feriado.ativa, feriado.fechada_pelo_roteiro) == (False, False)
    reaberta = parada_em(movel, SEGUNDA_2)
    assert (reaberta.ativa, reaberta.vagas, reaberta.fechada_pelo_roteiro) == (True, 1, False)
    renascida = parada_em(movel, ultima.data)
    assert (renascida.ativa, renascida.vagas) == (True, 1)
    assert not ParadaMovel.objects.filter(origem_padrao=padrao(movel), fechada_pelo_roteiro=True).exists()


@pytest.mark.django_db
def test_a_linha_que_volta_bate_no_teto_e_nada_reabre(movel):
    """Reabrir passa pelo teto (D3): se, enquanto a linha estava fora, o dono
    abriu o mesmo horário em outra cidade com as vans todas, a linha que volta é
    recusada inteira com a colisão — nada reabre, e o marcador fica."""
    linha(movel, vagas=2)
    tirar_do_roteiro(padrao(movel))
    linha(movel, vagas=3, regiao=movel.outra)

    with pytest.raises(TetoNaTela):
        linha(movel, vagas=2)

    tirada = PadraoParadaMovel.objects.get(fornecedor=movel.fornecedor, regiao=movel.cidade)
    assert tirada.ativo is False
    fechada = ParadaMovel.objects.get(fornecedor=movel.fornecedor, regiao=movel.cidade, data=SEGUNDA_2)
    assert (fechada.ativa, fechada.fechada_pelo_roteiro) == (False, True)


@pytest.mark.django_db
def test_reabrir_a_parada_a_mao_apaga_o_marcador(movel):
    """O marcador é só da fechada pelo "Tirar": reaberta por qualquer caminho
    (a folha do dia, o Admin), deixa de ser — e o CHECK do banco garante que
    parada aberta nunca está "fechada pelo roteiro"."""
    linha(movel, vagas=2)
    tirar_do_roteiro(padrao(movel))
    parada = parada_em(movel, SEGUNDA_2)

    salvar_vaga_do_dia(_com(parada, ativa=True))

    assert parada_em(movel, SEGUNDA_2).fechada_pelo_roteiro is False
    with pytest.raises(IntegrityError), transaction.atomic():
        ParadaMovel.objects.filter(pk=parada.pk).update(fechada_pelo_roteiro=True)


def _com(parada, **mudancas):
    for campo, valor in mudancas.items():
        setattr(parada, campo, valor)
    return parada


@pytest.mark.django_db
def test_editar_linha_que_outra_aba_tirou_e_recusado(movel):
    """Duas abas: uma tira a linha, a outra salva a edição — salvar não a reativa."""
    linha(movel, vagas=2)
    na_outra_aba = padrao(movel)
    tirar_do_roteiro(padrao(movel))
    na_outra_aba.vagas = 3

    with pytest.raises(ValidationError):
        salvar_linha_do_roteiro(na_outra_aba)

    assert padrao(movel).ativo is False


# ═══════════════════════ Pet Móvel — um dia só ═══════════════════════


@pytest.mark.django_db
def test_vaga_extra_no_dia_e_so_nesta_semana(movel):
    salvar_vaga_do_dia(
        ParadaMovel(fornecedor=movel.fornecedor, regiao=movel.cidade, data=SEGUNDA, horario_inicio=T15, vagas=1)
    )

    dia = proximas_semanas_movel(movel.fornecedor, SEGUNDA)[0]
    extra = next(v for v in dia.vagas if v.parada.horario_inicio == T15)
    assert extra.so_nesta_semana
    assert not PadraoParadaMovel.objects.filter(fornecedor=movel.fornecedor).exists()


@pytest.mark.django_db
def test_vaga_extra_tambem_bate_no_teto_com_a_data(movel):
    linha(movel, vagas=3)

    with pytest.raises(TetoNaTela) as erro:
        salvar_vaga_do_dia(
            ParadaMovel(fornecedor=movel.fornecedor, regiao=movel.outra, data=SEGUNDA, horario_inicio=T15, vagas=1)
        )

    assert erro.value.mensagem == "Você tem 3 vans, e está abrindo 4 horários às 15h."
    assert erro.value.colisao.startswith("Em 21/09 às 15h já há 3 vagas em Cidade Teste.")


@pytest.mark.django_db
def test_excecao_de_um_dia_so_onde_nao_ha_reserva(movel):
    """Mock 6 e 7 — fechar o dia sem cliente fecha só ele, e o roteiro não muda;
    com cliente, é recusado."""
    linha(movel, vagas=2)
    agendar(movel, parada_em(movel, SEGUNDA))

    with pytest.raises(ParadaComReserva):
        fechar_vaga_do_dia(parada_em(movel, SEGUNDA))
    fechar_vaga_do_dia(parada_em(movel, SEGUNDA_2))

    assert parada_em(movel, SEGUNDA).ativa is True
    assert parada_em(movel, SEGUNDA_2).ativa is False
    assert padrao(movel).ativo is True
    assert parada_em(movel, SEGUNDA_2 + datetime.timedelta(days=7)).ativa is True


@pytest.mark.django_db
def test_com_cliente_so_muda_o_numero_de_vagas(movel):
    """Mock 7 · §3.5.5.9 — mais vagas, ou menos até o reservado; horário e
    cidade, nunca."""
    linha(movel, vagas=2)
    com_cliente = parada_em(movel, SEGUNDA)
    agendar(movel, com_cliente)

    com_cliente.horario_inicio = datetime.time(16)
    with pytest.raises(ParadaComReserva):
        salvar_vaga_do_dia(com_cliente)
    com_cliente = parada_em(movel, SEGUNDA)
    com_cliente.vagas = 0
    with pytest.raises(Exception):  # noqa: B017 — o CHECK e o reservado recusam juntos
        salvar_vaga_do_dia(com_cliente)
    com_cliente = parada_em(movel, SEGUNDA)
    com_cliente.vagas = 3
    salvar_vaga_do_dia(com_cliente)

    assert (parada_em(movel, SEGUNDA).vagas, parada_em(movel, SEGUNDA).horario_inicio) == (3, T15)


@pytest.mark.django_db
def test_proximas_semanas_dizem_quantas_tem_cliente(movel):
    """Mock 5: *"2 de 3 com cliente"*."""
    linha(movel, vagas=3)
    agendar(movel, parada_em(movel, SEGUNDA))

    dia = proximas_semanas_movel(movel.fornecedor, SEGUNDA)[0]
    vaga = next(v for v in dia.vagas if v.parada.horario_inicio == T15)
    assert (vaga.reservados, vaga.parada.vagas, vaga.so_nesta_semana) == (1, 3, False)


def test_titulo_da_semana():
    assert titulo_da_semana(datetime.date(2026, 11, 23)) == "23 a 29 de novembro"
    assert titulo_da_semana(datetime.date(2026, 11, 30)) == "30 de novembro a 6 de dezembro"
    assert titulo_da_semana(datetime.date(2026, 12, 28)) == "28 de dezembro de 2026 a 3 de janeiro de 2027"


# ═══════════════════════ Pet Shop ═══════════════════════


@pytest.fixture
def loja(agenda, relogio):
    f = agenda.fornecedor_a_fixo
    for dia in DiaSemana.values[:6]:
        RegraDisponibilidade.objects.create(
            fornecedor=f, dia_semana=dia, hora_inicio=datetime.time(9), hora_fim=datetime.time(18)
        )
    return SimpleNamespace(**vars(agenda), fornecedor=f)


def local(hora, minuto=0, dia=SEGUNDA):
    return instante_local(dia, datetime.time(hora, minuto))


def agendar_na_loja(loja, inicio, fim):
    return criar_agendamento(loja, inicio, fim, profissional=loja.profissional_a, reserva=loja.reserva_a_fixo)


@pytest.mark.django_db
def test_horario_da_loja_troca_o_dia_e_lista_quem_ficou_fora(loja):
    """P2, P3 — os intervalos do dia trocam na hora; o agendamento fora do
    horário novo não é tocado e a data volta em `continuam`."""
    agendar_na_loja(loja, local(16), local(17))

    continuam = salvar_horario_do_dia(
        loja.fornecedor,
        DiaSemana.SEGUNDA,
        [Intervalo(datetime.time(9), datetime.time(12)), Intervalo(datetime.time(13), datetime.time(15))],
    )

    assert continuam == [SEGUNDA]
    regras = RegraDisponibilidade.objects.filter(fornecedor=loja.fornecedor, dia_semana=DiaSemana.SEGUNDA)
    assert sorted((r.hora_inicio.hour, r.hora_fim.hour) for r in regras) == [(9, 12), (13, 15)]


@pytest.mark.django_db(transaction=True, serialized_rollback=True)
def test_horario_da_loja_trava_os_profissionais_como_a_reserva(loja):
    """§10.9 E — trocar o horário da loja toma o mesmo FOR UPDATE nos ATENDE
    que `criar_reserva`: a reserva que leu o horário antigo não comita depois
    do `continuam` calculado sem ela (revisor de agenda)."""
    with transaction.atomic():
        salvar_horario_do_dia(loja.fornecedor, DiaSemana.SEGUNDA, [Intervalo(datetime.time(9), datetime.time(16))])
        assert travado_por_outra_conexao(Profissional, loja.profissional_a.pk)
        assert travado_por_outra_conexao(Profissional, loja.profissional_a2.pk)


@pytest.mark.django_db
def test_horario_da_loja_recusa_intervalos_que_se_cruzam(loja):
    with pytest.raises(HorarioInvalido):
        salvar_horario_do_dia(
            loja.fornecedor,
            DiaSemana.SEGUNDA,
            [Intervalo(datetime.time(9), datetime.time(12)), Intervalo(datetime.time(11), datetime.time(15))],
        )

    assert RegraDisponibilidade.objects.filter(fornecedor=loja.fornecedor, dia_semana=DiaSemana.SEGUNDA).count() == 1


@pytest.mark.django_db
def test_fechado_o_dia_inteiro(loja):
    salvar_horario_do_dia(loja.fornecedor, DiaSemana.SABADO, [])

    assert not RegraDisponibilidade.objects.filter(fornecedor=loja.fornecedor, dia_semana=DiaSemana.SABADO).exists()


@pytest.mark.django_db
def test_fechar_horario_com_cliente_no_meio_diz_quem_e_oferece_os_livres(loja):
    """P5: *"Às 15h tem cliente agendado (Thor). Feche só os horários livres, ou
    cancele com o cliente pelo agendamento."*"""
    agendar_na_loja(loja, local(15), local(16))

    with pytest.raises(FechamentoComCliente) as erro:
        fechar_horarios(loja.fornecedor, local(14), local(18), "consulta médica")

    assert erro.value.mensagem == (
        "Às 15h tem cliente agendado (Thor). Feche só os horários livres, ou cancele com o cliente pelo agendamento."
    )
    assert erro.value.texto_dos_livres == "das 14h às 15h e das 16h às 18h"
    assert not Bloqueio.objects.exists()

    fechar_pedacos_livres(loja.fornecedor, local(14), local(18), "consulta médica")

    fechados = sorted((b.inicio, b.fim) for b in Bloqueio.objects.all())
    assert fechados == [(local(14), local(15)), (local(16), local(18))]


@pytest.mark.django_db
def test_fechar_so_neste_dia_aparece_nas_proximas_semanas_com_o_motivo(loja):
    fechar_horarios(loja.fornecedor, local(15), local(18), "consulta médica")

    segunda = proximas_semanas_fixo(loja.fornecedor, SEGUNDA)[0]
    assert [str(f) for f in segunda.fechados] == ["Fechado das 15h às 18h"]
    assert segunda.fechados[0].motivo == "consulta médica"


# ─── G134 (T-091): fechar a agenda de uma pessoa só ───


@pytest.mark.django_db
def test_fechar_a_agenda_de_uma_pessoa_tira_so_ela_da_grade(loja):
    """O dono fecha o Rafael das 8h às 9h (ele vai dirigir o taxi dog): a loja
    continua vendendo com a Amanda, e o `Bloqueio` é dele, não da loja."""
    from agendamentos.services.disponibilidade import horarios_livres_fixo

    fechar_horarios(loja.fornecedor, local(9), local(11), "taxi dog", profissional=loja.profissional_a2)

    [bloqueio] = Bloqueio.objects.all()
    assert bloqueio.profissional == loja.profissional_a2
    livres = {h.inicio: h.profissionais for h in horarios_livres_fixo(loja.fornecedor, SEGUNDA, 60)}
    assert livres[local(9)] == [loja.profissional_a]
    assert livres[local(11)] == [loja.profissional_a, loja.profissional_a2]


@pytest.mark.django_db
def test_fechar_a_agenda_de_uma_pessoa_so_conta_os_clientes_dela(loja):
    """O cliente da Amanda não impede fechar o Rafael; o do Rafael impede, com a
    saída de passar o banho para outra pessoa — não a de cancelar."""
    agendar_na_loja(loja, local(15), local(16))  # da Amanda
    fechar_horarios(loja.fornecedor, local(14), local(16), profissional=loja.profissional_a2)
    criar_agendamento(
        loja, local(10), local(11), profissional=loja.profissional_a2, reserva=loja.reserva_a_fixo
    )

    with pytest.raises(FechamentoComCliente) as erro:
        fechar_horarios(loja.fornecedor, local(9), local(12), profissional=loja.profissional_a2)

    assert erro.value.mensagem == (
        "Às 10h Rafael tem cliente agendado (Thor). Feche só os horários livres, "
        "ou passe o banho para outra pessoa na agenda do dia."
    )
    fechar_pedacos_livres(loja.fornecedor, local(9), local(12), profissional=loja.profissional_a2)
    assert sorted((b.inicio, b.fim) for b in Bloqueio.objects.filter(profissional=loja.profissional_a2)) == [
        (local(9), local(10)),
        (local(11), local(12)),
        (local(14), local(16)),
    ]


@pytest.mark.django_db
def test_a_agenda_fechada_de_uma_pessoa_aparece_com_o_nome_nas_proximas_semanas(loja):
    fechar_horarios(loja.fornecedor, local(8), local(9), "taxi dog", profissional=loja.profissional_a2)

    segunda = proximas_semanas_fixo(loja.fornecedor, SEGUNDA)[0]
    assert [str(f) for f in segunda.fechados] == ["Rafael · fechado das 8h às 9h"]


@pytest.mark.django_db
def test_so_quem_atende_entra_na_escolha_e_com_uma_pessoa_so_ela_some(loja):
    from agendamentos.services.vagas_e_horarios import quem_pode_ser_fechado

    Profissional.objects.create(fornecedor=loja.fornecedor, nome="Jorge", dirige=True)
    assert quem_pode_ser_fechado(loja.fornecedor) == [loja.profissional_a, loja.profissional_a2]
    Profissional.objects.filter(pk=loja.profissional_a2.pk).update(ativo=False)
    assert quem_pode_ser_fechado(loja.fornecedor) == []


@pytest.mark.django_db
def test_fechar_horario_que_ja_passou_e_recusado(loja):
    with pytest.raises(HorarioInvalido):
        fechar_horarios(loja.fornecedor, instante_local(datetime.date(2026, 9, 16), datetime.time(7)),
                        instante_local(datetime.date(2026, 9, 16), datetime.time(8)))


# ═══════════════════════ A tela ═══════════════════════


@pytest.fixture
def dono(client, duas_empresas):
    client.force_login(duas_empresas.membro_dono_a.user)
    return client


@pytest.mark.django_db
def test_operador_nao_entra(client, duas_empresas):
    """§16.2 — vagas e horários são do dono."""
    client.force_login(duas_empresas.membro_operador_a_fixo.user)

    assert client.get(URL).status_code == 403


@pytest.mark.django_db
def test_sem_van_a_tela_pede_as_vans_primeiro(dono, movel):
    """Mock 8 — sem van o teto é zero."""
    Van.objects.filter(fornecedor=movel.fornecedor).delete()

    resposta = dono.get(URL, {"unidade": movel.fornecedor.uuid})

    assert "Cadastre suas vans primeiro" in resposta.text
    assert "Adicionar horário" not in resposta.text


@pytest.mark.django_db
def test_movel_mostra_o_roteiro_e_as_proximas_semanas(dono, movel):
    linha(movel, vagas=3)

    roteiro = dono.get(URL, {"unidade": movel.fornecedor.uuid}).text
    semanas = dono.get(URL, {"unidade": movel.fornecedor.uuid, "aba": "semanas", "semana": "2026-09-21"}).text

    assert "3 vans · cada vaga ocupa 1h" in roteiro
    assert "Sem vagas na terça." in roteiro
    assert "Vagas abertas até" in semanas
    assert "nenhum cliente ainda" in semanas
    assert "Só nesta semana" in semanas  # a `parada_a` da fixture, declarada à mão


@pytest.mark.django_db
def test_a_tela_mostra_o_teto_com_a_linha_da_colisao(dono, movel):
    linha(movel, vagas=3)

    resposta = dono.post(
        reverse("vagas_salvar_roteiro"),
        {
            "unidade": movel.fornecedor.uuid,
            "dia": DiaSemana.SEGUNDA,
            "cidade": movel.outra.uuid,
            "horario": "15:00",
            "vagas": "1",
        },
    )

    assert resposta.status_code == 200
    assert "Você tem 3 vans, e está abrindo 4 horários às 15h." in resposta.text
    assert "Na segunda às 15h já há 3 vagas em Cidade Teste." in resposta.text


@pytest.mark.django_db
def test_a_tela_com_cliente_so_muda_as_vagas(dono, movel):
    """Mock 7 — cidade e horário nem aparecem; mandados à mão, são ignorados."""
    linha(movel, vagas=2)
    com_cliente = parada_em(movel, SEGUNDA)
    agendar(movel, com_cliente)

    folha = dono.get(URL, {"unidade": movel.fornecedor.uuid, "aba": "semanas", "vaga": com_cliente.uuid}).text
    resposta = dono.post(
        reverse("vagas_salvar_vaga"),
        {
            "unidade": movel.fornecedor.uuid,
            "vaga": com_cliente.uuid,
            "cidade": movel.outra.uuid,
            "horario": "17:00",
            "vagas": "3",
        },
    )

    assert "1 cliente agendado neste horário." in folha
    assert 'name="horario"' not in folha
    assert "Fechar este horário" not in folha
    assert resposta.status_code == 302
    salva = parada_em(movel, SEGUNDA)
    assert (salva.vagas, salva.horario_inicio, salva.regiao) == (3, T15, movel.cidade)


@pytest.mark.django_db
def test_a_vaga_de_outra_empresa_nao_abre(client, movel):
    """§16.1 — a parada da empresa A não abre nem se mexe pelo dono da B."""
    linha(movel, vagas=2)
    alvo = parada_em(movel, SEGUNDA_2)
    client.force_login(movel.membro_dono_b.user)

    unidade_b = movel.fornecedor_b_movel.uuid
    folha = client.get(URL, {"unidade": unidade_b, "aba": "semanas", "vaga": alvo.uuid})
    resposta = client.post(reverse("vagas_salvar_vaga"), {"unidade": unidade_b, "vaga": alvo.uuid, "acao": "fechar"})

    assert folha.status_code == 200 and 'data-painel' not in folha.text
    assert resposta.status_code == 404
    assert parada_em(movel, SEGUNDA_2).ativa is True


@pytest.mark.django_db
def test_pet_shop_mostra_a_capacidade_e_o_horario_da_loja(dono, loja):
    resposta = dono.get(URL, {"unidade": loja.fornecedor.uuid}).text

    assert "2 profissionais atendem · até 2 clientes ao mesmo tempo" in resposta
    assert "9h às 18h" in resposta
    assert "Fechado" in resposta  # domingo


@pytest.mark.django_db
def test_pet_shop_fecha_horario_pela_tela_e_avisa_o_cliente_no_meio(dono, loja):
    agendar_na_loja(loja, local(15), local(16))
    dados = {"unidade": loja.fornecedor.uuid, "data": "2026-09-21", "modo": "horarios", "de": "14:00", "ate": "18:00"}

    conflito = dono.post(reverse("horarios_fechar"), dados)
    livres = dono.post(reverse("horarios_fechar"), {**dados, "acao": "livres"})

    assert "Às 15h tem cliente agendado (Thor)." in conflito.text
    assert "Fechar das 14h às 15h e das 16h às 18h" in conflito.text
    assert livres.status_code == 302
    assert Bloqueio.objects.count() == 2


@pytest.mark.django_db
def test_pet_shop_fecha_a_agenda_de_uma_pessoa_pela_tela(dono, loja):
    """G134 — a folha P5 pergunta *"De quem"*; escolhida uma pessoa, só ela fecha."""
    folha = dono.get(URL, {"unidade": loja.fornecedor.uuid, "aba": "semanas", "data": "2026-09-21"}).text
    assert "De quem" in folha and "A loja inteira" in folha and "Rafael" in folha

    resposta = dono.post(
        reverse("horarios_fechar"),
        {
            "unidade": loja.fornecedor.uuid,
            "data": "2026-09-21",
            "quem": str(loja.profissional_a2.uuid),
            "modo": "horarios",
            "de": "09:00",
            "ate": "10:00",
        },
        follow=True,
    )

    assert "Agenda de Rafael fechada em 21/09. A loja segue com os outros." in resposta.text
    [bloqueio] = Bloqueio.objects.all()
    assert bloqueio.profissional == loja.profissional_a2


@pytest.mark.django_db
def test_pet_shop_recusa_pessoa_que_nao_e_da_unidade(dono, loja):
    resposta = dono.post(
        reverse("horarios_fechar"),
        {
            "unidade": loja.fornecedor.uuid,
            "data": "2026-09-21",
            "quem": str(loja.profissional_b.uuid),
            "modo": "horarios",
            "de": "09:00",
            "ate": "10:00",
        },
    )

    assert "Essa pessoa não está mais na equipe que atende." in resposta.text
    assert not Bloqueio.objects.exists()


@pytest.mark.django_db
def test_pet_shop_recusa_fechar_a_agenda_de_quem_so_dirige(dono, loja):
    jorge = Profissional.objects.create(fornecedor=loja.fornecedor, nome="Jorge", dirige=True)
    resposta = dono.post(
        reverse("horarios_fechar"),
        {"unidade": loja.fornecedor.uuid, "data": "2026-09-21", "quem": str(jorge.uuid), "modo": "dia"},
    )

    assert "Essa pessoa não está mais na equipe que atende." in resposta.text
    assert not Bloqueio.objects.exists()


@pytest.mark.django_db
def test_fechar_os_livres_de_uma_pessoa_pela_tela(dono, loja):
    criar_agendamento(loja, local(10), local(11), profissional=loja.profissional_a2, reserva=loja.reserva_a_fixo)
    dados = {
        "unidade": loja.fornecedor.uuid,
        "data": "2026-09-21",
        "quem": str(loja.profissional_a2.uuid),
        "modo": "horarios",
        "de": "09:00",
        "ate": "12:00",
    }

    conflito = dono.post(reverse("horarios_fechar"), dados)
    assert "Às 10h Rafael tem cliente agendado (Thor)." in conflito.text
    assert "Fechar com os clientes" not in conflito.text  # é da loja inteira
    livres = dono.post(reverse("horarios_fechar"), {**dados, "acao": "livres"})

    assert livres.status_code == 302
    assert sorted((b.inicio, b.fim) for b in Bloqueio.objects.filter(profissional=loja.profissional_a2)) == [
        (local(9), local(10)),
        (local(11), local(12)),
    ]


@pytest.mark.django_db
def test_pet_shop_salva_o_horario_do_dia_pela_tela(dono, loja):
    resposta = dono.post(
        reverse("horarios_salvar_loja"),
        {"unidade": loja.fornecedor.uuid, "dia": DiaSemana.SABADO, "inicio": ["08:00", ""], "fim": ["12:00", ""]},
        follow=True,
    )

    assert "Horário salvo. Já vale para as próximas semanas." in resposta.text
    regra = RegraDisponibilidade.objects.get(fornecedor=loja.fornecedor, dia_semana=DiaSemana.SABADO)
    assert (regra.hora_inicio, regra.hora_fim) == (datetime.time(8), datetime.time(12))


# ═══════════════════════ T-024 — G122 (a)–(d) ═══════════════════════


def _sai_de_onde_atende(movel, regiao):
    AtendimentoRegiao.objects.filter(fornecedor=movel.fornecedor, regiao=regiao).delete()


@pytest.mark.django_db
def test_tirar_do_roteiro_de_cidade_que_saiu_de_onde_atende(movel):
    """G122 (a) — fechar não confere a cobertura: a cidade que saiu de *"Onde
    atende"* deixava a linha e as paradas presas, e *"Tirar do roteiro"* dava
    `ValidationError` (500 na tela). Fechar é sempre possível."""
    linha(movel, vagas=1, regiao=movel.outra)
    _sai_de_onde_atende(movel, movel.outra)
    tirada = PadraoParadaMovel.objects.get(fornecedor=movel.fornecedor, regiao=movel.outra)

    tirar_do_roteiro(tirada)

    assert not ParadaMovel.objects.filter(regiao=movel.outra, ativa=True).exists()


@pytest.mark.django_db
def test_fechar_vaga_de_cidade_que_saiu_de_onde_atende(movel):
    """G122 (a) — *"Fechar este horário"* da cidade que saiu fecha."""
    linha(movel, vagas=1, regiao=movel.outra)
    _sai_de_onde_atende(movel, movel.outra)
    parada = ParadaMovel.objects.filter(regiao=movel.outra).order_by("data").first()

    fechar_vaga_do_dia(parada)

    parada.refresh_from_db()
    assert parada.ativa is False


@pytest.mark.django_db
def test_abrir_vaga_em_cidade_que_saiu_continua_recusado(movel):
    """O outro lado do G122 (a): só FECHAR deixa de conferir a cobertura —
    reabrir em cidade que o móvel não atende continua recusado."""
    linha(movel, vagas=1, regiao=movel.outra)
    parada = ParadaMovel.objects.filter(regiao=movel.outra).order_by("data").first()
    fechar_vaga_do_dia(parada)
    _sai_de_onde_atende(movel, movel.outra)

    with pytest.raises(ValidationError):
        salvar_vaga_do_dia(_com(ParadaMovel.objects.get(pk=parada.pk), ativa=True))


@pytest.mark.django_db
def test_a_tela_tira_do_roteiro_a_cidade_que_saiu(dono, movel):
    """G122 (a), pela tela: antes, 500."""
    linha(movel, vagas=1, regiao=movel.outra)
    _sai_de_onde_atende(movel, movel.outra)
    tirada = PadraoParadaMovel.objects.get(fornecedor=movel.fornecedor, regiao=movel.outra)

    resposta = dono.post(
        reverse("vagas_salvar_roteiro"),
        {"unidade": movel.fornecedor.uuid, "linha": tirada.uuid, "acao": "tirar"},
    )

    assert resposta.status_code == 302
    assert PadraoParadaMovel.objects.get(pk=tirada.pk).ativo is False


def _deadlock(*args, **kwargs):
    from django.db import OperationalError
    from psycopg.errors import DeadlockDetected

    try:
        raise DeadlockDetected("deadlock detected")
    except DeadlockDetected as causa:
        raise OperationalError("deadlock detected") from causa


@pytest.mark.django_db
def test_deadlock_no_horario_da_loja_vira_a_mensagem(dono, loja, monkeypatch):
    """G122 (c), §10.6/§10.8 — a reserva do tutor e o *"Horário da loja"* travam
    os profissionais em ordens diferentes; o deadlock chega à tela como a
    mensagem, nunca 500."""
    monkeypatch.setattr("agendamentos.services.vagas_e_horarios._travar_profissionais", _deadlock)

    resposta = dono.post(
        reverse("horarios_salvar_loja"),
        {"unidade": loja.fornecedor.uuid, "dia": DiaSemana.SABADO, "inicio": ["08:00"], "fim": ["12:00"]},
    )

    assert resposta.status_code == 200
    assert "Esse horário acabou de ser ocupado." in resposta.text


@pytest.mark.django_db
def test_deadlock_no_fechar_horario_vira_a_mensagem(dono, loja, monkeypatch):
    """G122 (c) — o mesmo no *"Fechar horário"* (o `salvar_bloqueio`)."""
    monkeypatch.setattr("agendamentos.services.vagas_e_horarios.salvar_bloqueio", _deadlock)

    resposta = dono.post(
        reverse("horarios_fechar"),
        {"unidade": loja.fornecedor.uuid, "data": "2026-09-21", "modo": "horarios", "de": "14:00", "ate": "18:00"},
    )

    assert resposta.status_code == 200
    assert "Esse horário acabou de ser ocupado." in resposta.text
    assert not Bloqueio.objects.exists()


HOJE = datetime.date(2026, 9, 16)  # a quarta do `relogio`, 9h


@pytest.mark.django_db
def test_fechar_o_dia_todo_com_cliente_em_andamento_nao_oferece_o_que_passou(loja):
    """G122 (d) — às 9h, com cliente das 8h30 às 9h30 (em andamento), *"Fechar o
    dia todo"* oferecia *"das 0h às 8h30"*, que já passou, e fechar os livres
    falhava inteiro. Os livres começam de agora para a frente."""
    agendar_na_loja(loja, local(8, 30, dia=HOJE), local(9, 30, dia=HOJE))
    inicio, fim = local(0, dia=HOJE), instante_local(HOJE + datetime.timedelta(days=1), datetime.time(0))

    with pytest.raises(FechamentoComCliente) as erro:
        fechar_horarios(loja.fornecedor, inicio, fim)
    assert erro.value.texto_dos_livres == "das 9h30 às 0h"

    fechar_pedacos_livres(loja.fornecedor, inicio, fim)

    assert [(b.inicio, b.fim) for b in Bloqueio.objects.all()] == [(local(9, 30, dia=HOJE), fim)]


@pytest.mark.django_db
def test_fechar_o_dia_todo_com_cliente_mais_tarde_comeca_agora(loja):
    """G122 (d) — o pedaço antes do cliente começa agora (na grade), não à 0h."""
    agendar_na_loja(loja, local(15, dia=HOJE), local(16, dia=HOJE))
    inicio, fim = local(0, dia=HOJE), instante_local(HOJE + datetime.timedelta(days=1), datetime.time(0))

    with pytest.raises(FechamentoComCliente) as erro:
        fechar_horarios(loja.fornecedor, inicio, fim)

    assert erro.value.texto_dos_livres == "das 9h às 15h e das 16h às 0h"
