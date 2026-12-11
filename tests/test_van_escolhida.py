"""T-028 — a van escolhida na vaga: *"Qual van vai? · opcional"*.

`docs/arch/modelagem-dados.md` §3.5.5.2, §3.5.5.4, §3.5.5.10 ·
`docs/arch/concorrencia-agenda.md` §10.8 D1, §10.9 F · mock `vagas-e-horarios.html`
2, M11, D5 · `marca-identidade.md` §7.3. O "Pronto quando" da tarefa, por risco:

- a mesma van em dois lugares sobrepostos é recusada, com a mensagem — na vaga
  do dia, no roteiro e contra atendimento em outra parada; e nunca mais vans que
  vagas;
- van escolhida ocupada → a reserva vai para outra livre (o tutor não é
  recusado); a ordem de preferência; o pet seguinte fica na van do anterior (F);
- `criar_reserva` em duas fases sem deadlock, com duas reservas na mesma vaga
  disputando a escolhida (concorrência);
- o gerador do horizonte copia as escolhas e nunca falha por causa delas;
- `desativar_van` só mexe em escolhas futuras;
- a tela: *"Qual van vai?"*, a etiqueta, o M11, e *"Previsto · Foi"* na agenda.

O relógio é o da suíte (quarta, 16/09/2026, 9h de parede); a vaga do móvel é de
60 min (`duas_empresas`). `DIA` é a segunda 21/09.
"""

import datetime
from types import SimpleNamespace

import pytest
from django.core.exceptions import ValidationError
from django.urls import reverse

from agendamentos.models import (
    DiaSemana,
    PadraoParadaMovel,
    PadraoParadaMovelVan,
    ParadaMovel,
    ParadaMovelVan,
    Reserva,
    StatusAgendamento,
)
from agendamentos.services.agenda_do_dia import agenda_do_dia
from agendamentos.services.horizonte import gerar_horizonte_do_fornecedor
from agendamentos.services.parada_movel import (
    MaisVansQueVagas,
    VanComAgendamento,
    VanEmOutroLugar,
    conferir_parada,
    declarar_parada,
    desativar_van,
    editar_parada,
    escolhidas,
    salvar_padrao,
    vagas_livres_movel,
)
from agendamentos.services.reserva import criar_reserva
from agendamentos.services.vagas_e_horarios import proximas_semanas_movel, roteiro, salvar_linha_do_roteiro
from fornecedores.models import Van
from tests.apoio_agenda import corrida, criar_agendamento, ocupar
from regioes.models import Regiao
from fornecedores.models import AtendimentoRegiao
from tests.test_reserva import DIA, _cadastrar_banho, item_movel, local_, outro_cliente, segundo_pet

URL = reverse("vagas_e_horarios")


@pytest.fixture
def movel(agenda, relogio):
    """O mesmo de `test_reserva.py`: TRÊS vans (`Van A`, `Van 2`, `Van 3`), o banho
    no catálogo e uma segunda cidade coberta (`outra`)."""
    f = agenda.fornecedor_a_movel
    _cadastrar_banho(f)
    van2 = Van.objects.create(fornecedor=f, apelido="Van 2", placa="AAA0A02")
    van3 = Van.objects.create(fornecedor=f, apelido="Van 3", placa="AAA0A03")
    outra = Regiao.objects.create(nome="Outra Cidade", uf="SP", tipo=Regiao.Tipo.CIDADE)
    AtendimentoRegiao.objects.create(fornecedor=f, regiao=outra, tipo=AtendimentoRegiao.Tipo.ATENDIMENTO_MOVEL)
    return SimpleNamespace(**vars(agenda), fornecedor=f, vans=[agenda.van_a, van2, van3], cidade=agenda.regiao, outra=outra)


def declarar(movel, hora, vagas, vans=(), regiao=None, dia=DIA, minuto=0):
    return declarar_parada(
        ParadaMovel(
            fornecedor=movel.fornecedor,
            regiao=regiao or movel.cidade,
            data=dia,
            horario_inicio=datetime.time(hora, minuto),
            vagas=vagas,
        ),
        list(vans),
    )


def linha_do_roteiro(movel, hora, vagas, vans=(), dia=DiaSemana.SEGUNDA, regiao=None, minuto=0):
    return salvar_padrao(
        PadraoParadaMovel(
            fornecedor=movel.fornecedor,
            regiao=regiao or movel.cidade,
            dia_semana=dia,
            horario_inicio=datetime.time(hora, minuto),
            vagas=vagas,
        ),
        list(vans),
    )


def reservar(cliente, pet, endereco, parada, movel):
    return criar_reserva(cliente, movel.fornecedor, [item_movel(pet, parada)], endereco=endereco)


# ═══════════════════════ A trava na declaração (3.5.5.2) ═══════════════════════


@pytest.mark.django_db
def test_a_mesma_van_em_duas_paradas_sobrepostas_e_recusada_com_a_mensagem(movel):
    """Texto de `marca-identidade.md` §7.3 — a van, a cidade e o intervalo da outra."""
    van2 = movel.vans[1]
    declarar(movel, 17, 1, vans=[van2], regiao=movel.outra)

    with pytest.raises(VanEmOutroLugar) as excinfo:
        declarar(movel, 16, 1, vans=[van2], minuto=30)

    assert excinfo.value.frase == "A Van 2 já está em Outra Cidade das 17h às 18h."
    assert excinfo.value.messages == [
        "A Van 2 já está em Outra Cidade das 17h às 18h. Escolha outra van ou deixe 'Qualquer van'."
    ]
    assert not ParadaMovel.objects.filter(data=DIA, horario_inicio=datetime.time(16, 30)).exists()
    # Encostada ('[)'), outra van ou "Qualquer van": passa.
    declarar(movel, 16, 1, vans=[van2])
    declarar(movel, 17, 1, vans=[movel.vans[2]])
    assert declarar(movel, 17, 1, regiao=movel.cidade, minuto=30) is not None


@pytest.mark.django_db
def test_parada_fechada_nao_prende_a_van(movel):
    van2 = movel.vans[1]
    fechada = declarar(movel, 17, 1, vans=[van2], regiao=movel.outra)
    editar_parada(fechada, ativa=False)

    assert declarar(movel, 17, 1, vans=[van2])


@pytest.mark.django_db
def test_van_com_atendimento_em_outra_parada_no_intervalo_e_recusada(movel):
    van2 = movel.vans[1]
    outra = declarar(movel, 15, 1, regiao=movel.outra)
    inicio, fim = outra.intervalo(60)
    criar_agendamento(movel, inicio, fim, van=van2, parada_movel=outra, reserva=movel.reserva_a_movel)

    with pytest.raises(VanEmOutroLugar, match="A Van 2 já está em Outra Cidade das 15h às 16h."):
        declarar(movel, 15, 2, vans=[van2], minuto=30)


@pytest.mark.django_db
def test_nunca_mais_vans_que_vagas_nem_ao_diminuir_as_vagas(movel):
    with pytest.raises(MaisVansQueVagas, match="Com 1 vaga, escolha no máximo 1 van — uma para cada vaga."):
        declarar(movel, 15, 1, vans=movel.vans[:2])

    parada = declarar(movel, 15, 2, vans=movel.vans[:2])
    with pytest.raises(MaisVansQueVagas):
        editar_parada(parada, vagas=1)
    # Diminuir as vagas tirando a van junto passa.
    editar_parada(parada, vans=[movel.vans[0]], vagas=1)
    assert escolhidas(parada) == [movel.vans[0]]


@pytest.mark.django_db
def test_editar_as_vagas_nao_rediscute_a_escolha_que_ja_estava(movel):
    """O remanejo no dia continua livre (§10.10 item 4): a van escolhida que o dono
    remanejou para outro lugar não trava a edição das vagas da parada dela."""
    van2 = movel.vans[1]
    parada = declarar(movel, 15, 1, vans=[van2])
    outra = declarar(movel, 15, 1, regiao=movel.outra)
    inicio, fim = outra.intervalo(60)
    criar_agendamento(movel, inicio, fim, van=van2, parada_movel=outra, reserva=movel.reserva_a_movel)

    editar_parada(parada, vagas=2)
    with pytest.raises(VanEmOutroLugar):
        editar_parada(parada, horario_inicio=datetime.time(15, 30))  # mudou de lugar: confere de novo


@pytest.mark.django_db
def test_van_inativa_ou_de_outro_fornecedor_nao_e_escolhida(movel):
    movel.vans[2].ativa = False
    movel.vans[2].save()
    with pytest.raises(ValidationError, match="A Van 3 não está ativa."):
        declarar(movel, 15, 1, vans=[movel.vans[2]])
    with pytest.raises(ValueError):
        declarar(movel, 15, 1, vans=[movel.van_b])


@pytest.mark.django_db
def test_no_roteiro_a_mesma_van_em_duas_linhas_sobrepostas_do_dia_e_recusada(movel):
    """Mock M11 — *"Segunda · novo horário"* com a Van 2 já às 17h em outra cidade."""
    van2 = movel.vans[1]
    linha_do_roteiro(movel, 17, 1, vans=[van2], regiao=movel.outra)

    with pytest.raises(VanEmOutroLugar) as excinfo:
        linha_do_roteiro(movel, 16, 2, vans=[van2], minuto=30)
    assert excinfo.value.frase == "A Van 2 já está em Outra Cidade das 17h às 18h."
    # Outro dia da semana, ou "Qualquer van": passa.
    linha_do_roteiro(movel, 17, 1, vans=[van2], dia=DiaSemana.TERCA)
    linha_do_roteiro(movel, 17, 1)


@pytest.mark.django_db
def test_a_escolha_nao_aparece_no_admin_como_contorno(movel):
    """O form do Admin da parada passa por `conferir_parada`, que agora confere a
    escolha gravada: diminuir as vagas abaixo das vans vira erro do form."""
    parada = declarar(movel, 15, 2, vans=movel.vans[:2])
    parada.vagas = 1
    with pytest.raises(MaisVansQueVagas):
        conferir_parada(parada)


# ═══════════════════════ A reserva (D1, F, duas fases) ═══════════════════════


@pytest.mark.django_db
def test_a_reserva_vai_na_van_escolhida(movel):
    parada = declarar(movel, 15, 1, vans=[movel.vans[2]])

    [agendamento] = reservar(movel.cliente, movel.pet, movel.endereco, parada, movel).agendamentos.all()

    assert agendamento.van == movel.vans[2]


@pytest.mark.django_db
def test_escolhida_ocupada_a_reserva_vai_para_outra_livre_e_o_tutor_nao_e_recusado(movel):
    """3.5.5.2 — a Van 3 escolhida está atendendo em outra cidade no horário."""
    van3 = movel.vans[2]
    parada = declarar(movel, 15, 1, vans=[van3])
    outra = declarar(movel, 15, 1, regiao=movel.outra)
    inicio, fim = outra.intervalo(60)
    ocupar(movel, inicio, fim, van=van3, parada_movel=outra, reserva=movel.reserva_a_movel)

    [agendamento] = reservar(movel.cliente, movel.pet, movel.endereco, parada, movel).agendamentos.all()

    assert agendamento.van == movel.vans[0]


@pytest.mark.django_db
def test_ordem_de_preferencia_escolhida_aqui_livre_e_por_ultimo_a_escolhida_de_outra(movel):
    """§10.8 D1: escolhidas desta parada → livres não escolhidas em parada
    sobreposta → escolhidas de outra. Sem escolha nenhuma, a ordem de cadastro."""
    van_a, van2, van3 = movel.vans
    aqui = declarar(movel, 15, 2, vans=[van3])
    declarar(movel, 15, 1, vans=[van_a], regiao=movel.outra, minuto=30)

    [vaga] = [v for v in vagas_livres_movel(movel.fornecedor, movel.cidade, DIA) if v.parada == aqui]

    assert vaga.vans_livres == [van3, van2, van_a]


@pytest.mark.django_db
def test_multi_pet_sequencial_fica_na_van_do_endereco_mesmo_com_outra_escolhida(movel):
    """§10.9 F — Thor às 15h na Van A; a vaga das 16h escolheu a Van 3, mas o pet
    seguinte fica na van que já está na porta, e o painel mostra a divergência."""
    van_a, _, van3 = movel.vans
    p15 = declarar(movel, 15, 1, vans=[van_a])
    p16 = declarar(movel, 16, 1, vans=[van3])
    mel = segundo_pet(movel.cliente)

    reserva = criar_reserva(
        movel.cliente, movel.fornecedor, [item_movel(movel.pet, p15), item_movel(mel, p16)], endereco=movel.endereco
    )

    assert {ag.pet: ag.van for ag in reserva.agendamentos.all()} == {movel.pet: van_a, mel: van_a}


@pytest.mark.django_db(transaction=True, serialized_rollback=True)
def test_concorrencia_duas_reservas_disputam_a_escolhida_sem_deadlock(movel):
    """Duas fases (3.5.5.10): as duas planejam a Van 3 primeiro. A segunda espera o
    lock da parada (D3b), acorda, tenta a Van 3 no savepoint, a constraint recusa
    e ela cai na próxima — as duas reservas saem, nenhuma vira erro."""
    van3 = movel.vans[2]
    parada = declarar(movel, 15, 2, vans=[van3])
    outro = outro_cliente(regiao=movel.cidade)

    de_t1, de_t2 = corrida(
        lambda: reservar(movel.cliente, movel.pet, movel.endereco, parada, movel),
        lambda: reservar(outro.cliente, outro.pet, outro.endereco, parada, movel),
    )

    assert isinstance(de_t1, Reserva), de_t1
    assert isinstance(de_t2, Reserva), de_t2
    assert de_t1.agendamentos.get().van == van3
    assert de_t2.agendamentos.get().van == movel.vans[0]


@pytest.mark.django_db(transaction=True, serialized_rollback=True)
def test_concorrencia_paradas_sobrepostas_com_escolhas_cruzadas_sem_deadlock(movel):
    """O cruzamento que o revisor-de-agenda apontou: P escolhe a Van 2, Q (outra
    cidade, sobreposta) escolhe a Van A — as preferências se cruzam, e as duas
    paradas não se serializam no lock da parada. A fase 2 trava as candidatas
    em ordem de id (D4): a segunda reserva espera na Van A e, acordada, fica
    com ela; nenhuma vira deadlock."""
    van_a, van2, _ = movel.vans
    p = declarar(movel, 15, 1, vans=[van2])
    q = declarar(movel, 15, 1, vans=[van_a], regiao=movel.outra, minuto=30)
    outro = outro_cliente(regiao=movel.outra)

    de_t1, de_t2 = corrida(
        lambda: reservar(movel.cliente, movel.pet, movel.endereco, p, movel),
        lambda: reservar(outro.cliente, outro.pet, outro.endereco, q, movel),
    )

    assert isinstance(de_t1, Reserva), de_t1
    assert isinstance(de_t2, Reserva), de_t2
    assert de_t1.agendamentos.get().van == van2
    assert de_t2.agendamentos.get().van == van_a


# ═══════════════════════ O gerador do horizonte ═══════════════════════


@pytest.mark.django_db
def test_o_gerador_copia_as_escolhas_e_nunca_falha_por_causa_delas(movel):
    """3.5.5.10 — a Van 2 do roteiro está, numa segunda, numa vaga extra em outra
    cidade: aquela parada nasce sem ela, as outras com ela, e a geração segue."""
    van2 = movel.vans[1]
    linha = linha_do_roteiro(movel, 15, 2, vans=[van2])
    declarar(movel, 15, 1, vans=[van2], regiao=movel.outra, minuto=30)  # só na segunda 21/09

    resultado = gerar_horizonte_do_fornecedor(movel.fornecedor.pk)

    geradas = list(ParadaMovel.objects.filter(origem_padrao=linha).order_by("data"))
    assert len(geradas) == resultado.criadas >= 3
    assert escolhidas(geradas[0]) == []  # 21/09: a Van 2 está em outro lugar
    assert all(escolhidas(p) == [van2] for p in geradas[1:])
    assert [(p.data, v) for p, v in resultado.vans_de_fora] == [(DIA, van2)]
    assert not resultado.recusas
    # A aba "Próximas semanas" mostra o alerta na vaga que ficou sem ela.
    [vaga] = [v for d in proximas_semanas_movel(movel.fornecedor, DIA) for v in d.vagas if v.parada == geradas[0]]
    assert vaga.vans == [] and vaga.vans_fora == [van2]


@pytest.mark.django_db
def test_editar_a_van_da_linha_leva_a_escolha_as_paradas_que_acompanham(movel):
    van2, van3 = movel.vans[1], movel.vans[2]
    linha = linha_do_roteiro(movel, 15, 2, vans=[van2])
    gerar_horizonte_do_fornecedor(movel.fornecedor.pk)

    salvar_linha_do_roteiro(PadraoParadaMovel.objects.get(pk=linha.pk), vans=[van3])

    assert escolhidas(linha) == [van3]
    assert {tuple(escolhidas(p)) for p in ParadaMovel.objects.filter(origem_padrao=linha)} == {(van3,)}


# ═══════════════════════ desativar_van ═══════════════════════


@pytest.mark.django_db
def test_desativar_van_so_mexe_nas_escolhas_futuras(movel, relogio):
    van2 = movel.vans[1]
    ontem = datetime.date(2026, 9, 15)
    passada = ParadaMovel.objects.create(
        fornecedor=movel.fornecedor, regiao=movel.cidade, data=ontem, horario_inicio=datetime.time(15), vagas=1
    )
    ParadaMovelVan.objects.create(parada=passada, van=van2)
    futura = declarar(movel, 15, 1, vans=[van2])
    linha = linha_do_roteiro(movel, 10, 1, vans=[van2])

    van = desativar_van(Van.objects.get(pk=van2.pk))

    assert van.ativa is False
    assert van.escolhas_retiradas == 2
    assert escolhidas(passada) == [van2]  # o "Previsto" do que já aconteceu
    assert escolhidas(futura) == []
    assert not PadraoParadaMovelVan.objects.filter(padrao=linha).exists()


@pytest.mark.django_db
def test_desativar_van_hoje_a_parada_ja_comecada_guarda_a_escolha(movel, relogio):
    """O relógio está às 9h de hoje: a parada das 8h já começou (é o "Previsto" do
    que aconteceu), a das 15h ainda não (vira "Qualquer van")."""
    van2 = movel.vans[1]
    hoje = datetime.date(2026, 9, 16)
    comecada, mais_tarde = (
        ParadaMovel.objects.create(
            fornecedor=movel.fornecedor, regiao=movel.cidade, data=hoje, horario_inicio=datetime.time(h), vagas=1
        )
        for h in (8, 15)
    )
    for parada in (comecada, mais_tarde):
        ParadaMovelVan.objects.create(parada=parada, van=van2)

    desativar_van(Van.objects.get(pk=van2.pk))

    assert escolhidas(comecada) == [van2]
    assert escolhidas(mais_tarde) == []


@pytest.mark.django_db
def test_desativar_van_com_atendimento_futuro_continua_recusado(movel):
    van2 = movel.vans[1]
    parada = declarar(movel, 15, 1, vans=[van2])
    reservar(movel.cliente, movel.pet, movel.endereco, parada, movel)

    with pytest.raises(VanComAgendamento):
        desativar_van(Van.objects.get(pk=van2.pk))
    assert escolhidas(parada) == [van2]


# ═══════════════════════ A tela ═══════════════════════


@pytest.fixture
def dono(client, duas_empresas):
    client.force_login(duas_empresas.membro_dono_a.user)
    return client


@pytest.mark.django_db
def test_a_folha_pergunta_qual_van_vai_e_salva_a_escolha(dono, movel):
    """Mock 2 e D5 — a pergunta opcional, e a etiqueta da van na grade."""
    van2 = movel.vans[1]
    folha = dono.get(URL, {"unidade": movel.fornecedor.uuid, "aba": "roteiro", "dia": DiaSemana.SEGUNDA}).text
    assert "Qual van vai?" in folha
    assert "Qualquer van" in folha

    resposta = dono.post(
        reverse("vagas_salvar_roteiro"),
        {
            "unidade": movel.fornecedor.uuid,
            "dia": DiaSemana.SEGUNDA,
            "cidade": movel.cidade.uuid,
            "horario": "17:00",
            "vagas": "1",
            "vans": [str(van2.uuid), str(movel.van_b.uuid)],  # a de outra empresa é ignorada
        },
    )

    assert resposta.status_code == 302
    linha = PadraoParadaMovel.objects.get(fornecedor=movel.fornecedor, horario_inicio=datetime.time(17))
    assert escolhidas(linha) == [van2]
    grade = dono.get(URL, {"unidade": movel.fornecedor.uuid, "aba": "roteiro"}).text
    assert "data-van-escolhida>Van 2<" in grade
    [dia] = [d for d in roteiro(movel.fornecedor) if d.dia_semana == DiaSemana.SEGUNDA]
    assert dia.linhas[0].vans == [van2]


@pytest.mark.django_db
def test_a_tela_mostra_a_van_em_outro_lugar_como_o_mock_m11(dono, movel):
    van2 = movel.vans[1]
    linha_do_roteiro(movel, 17, 1, vans=[van2], regiao=movel.outra)

    resposta = dono.post(
        reverse("vagas_salvar_roteiro"),
        {
            "unidade": movel.fornecedor.uuid,
            "dia": DiaSemana.SEGUNDA,
            "cidade": movel.cidade.uuid,
            "horario": "16:30",
            "vagas": "1",
            "vans": [str(van2.uuid)],
        },
    )

    assert resposta.status_code == 200
    assert "A Van 2 já está em Outra Cidade das 17h às 18h." in resposta.text
    assert "Escolha outra van ou deixe &#x27;Qualquer van&#x27;." in resposta.text
    assert "A Van 2 está em outro lugar nesse horário." in resposta.text
    assert not PadraoParadaMovel.objects.filter(horario_inicio=datetime.time(16, 30)).exists()


@pytest.mark.django_db
def test_a_vaga_de_um_dia_tambem_escolhe_a_van(dono, movel):
    van3 = movel.vans[2]

    resposta = dono.post(
        reverse("vagas_salvar_vaga"),
        {
            "unidade": movel.fornecedor.uuid,
            "data": DIA.isoformat(),
            "cidade": movel.cidade.uuid,
            "horario": "15:00",
            "vagas": "2",
            "vans": [str(van3.uuid)],
        },
    )

    assert resposta.status_code == 302
    parada = ParadaMovel.objects.get(fornecedor=movel.fornecedor, data=DIA, horario_inicio=datetime.time(15))
    assert escolhidas(parada) == [van3]
    semanas = dono.get(URL, {"unidade": movel.fornecedor.uuid, "aba": "semanas", "semana": DIA.isoformat()}).text
    assert "data-van-escolhida>Van 3<" in semanas


@pytest.mark.django_db
def test_a_agenda_mostra_previsto_e_foi_quando_a_escolhida_estava_ocupada(movel, duas_empresas, relogio):
    """3.5.5.4, G59 — a Van 3 escolhida estava em outra cidade; o atendimento foi
    na Van A. O tutor nunca vê a van; o painel mostra a divergência."""
    van3 = movel.vans[2]
    parada = declarar(movel, 15, 1, vans=[van3])
    outra = declarar(movel, 15, 1, regiao=movel.outra)
    inicio, fim = outra.intervalo(60)
    ocupar(movel, inicio, fim, van=van3, parada_movel=outra, reserva=movel.reserva_a_movel)
    reserva = reservar(movel.cliente, movel.pet, movel.endereco, parada, movel)
    reserva.agendamentos.update(status=StatusAgendamento.AGENDADO)

    agenda = agenda_do_dia(duas_empresas.membro_dono_a, DIA, local_(9))
    [unidade] = [u for u in agenda if u.fornecedor == movel.fornecedor]
    [cartao] = [c for c in unidade.cartoes if c.agendamento.reserva_id == reserva.pk]

    assert cartao.previsto == "Van 3"
    assert cartao.recurso == movel.vans[0]
