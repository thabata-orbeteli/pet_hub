"""T-036 — resultado do mês + custos lançados pelo dono.

`docs/arch/modelagem-dados.md` §3.9.3–3.9.6 · `docs/arch/telas.md` §17.11.15 · mocks
`resultado-do-mes.html` e `custos-pet-shop.html`. O "Pronto quando" da tarefa:

- a margem usa a van que atendeu; o rateio nos três estados fecha com o total; o
  custo recorrente repete no mês; o `OPERADOR` não vê (403);
- rateio só entre as vans escolhidas (Igual e Pelo faturamento); *"Não dividir"*
  fica fora da margem das vans; Σ resultado com rateio − custos sem divisão =
  resultado da empresa (o exemplo do §3.9.5 fecha em R$ 7.500); sem categoria, grava
  `OUTRO`; editar um trecho não altera meses anteriores nem apaga mudança
  posterior; encerrar remove as mudanças depois do encerramento e mantém as
  anteriores; começo retroativo limitado ao mês de entrada do pet shop; mudança no
  passado pede confirmação listando os meses afetados.

O relógio é o da fixture `relogio`: quarta, 16/09/2026, 9h de parede — o mês aberto
é setembro de 2026.
"""

import datetime
from types import SimpleNamespace

import pytest
from django.db import IntegrityError, transaction
from django.urls import reverse

from agendamentos.models import ParadaMovel, Reserva, StatusAgendamento
from financeiro.models import CategoriaCusto, CustoFornecedor, CustoVan, ParteDoTrecho, TrechoCusto
from financeiro.services.custos import (
    DadosDoCusto,
    PedeConfirmacao,
    RespostasFaltando,
    apagar_avulso,
    criar_custo,
    editar_avulso,
    editar_mensal,
    parar_de_repetir,
    partes_do_trecho,
    trecho_no_mes,
    valor_no_mes,
)
from financeiro.services.lista import lista_do_mes
from financeiro.services.meses import lista_de_meses
from financeiro.services.resultado import (
    LinhaDoMes,
    dividir,
    montar_movel,
    receita_da_loja,
    receita_por_van,
    resultado_do_mes,
)
from financeiro.views import centavos
from fornecedores.models import Fornecedor, Van
from nucleo.tempo import instante_local
from tests.apoio_agenda import criar_agendamento, pet_do_ocupante

Destino = CustoFornecedor.Destino
Rateio = CustoFornecedor.Rateio
MENSAL = CustoFornecedor.Frequencia.MENSAL
AVULSO = CustoFornecedor.Frequencia.AVULSO


def m(ano, mes):
    return datetime.date(ano, mes, 1)


AGO, SET, OUT, NOV, DEZ = m(2026, 8), m(2026, 9), m(2026, 10), m(2026, 11), m(2026, 12)


@pytest.fixture
def movel(relogio, agenda):
    """O móvel da empresa A com três vans (a `van_a` da fixture + Van 2 + Van 3),
    no ar desde julho de 2026."""
    f = agenda.fornecedor_a_movel
    Fornecedor.objects.filter(pk=f.pk).update(criado_em=instante_local(datetime.date(2026, 7, 10), datetime.time(10)))
    f.refresh_from_db()
    van2 = Van.objects.create(fornecedor=f, apelido="Van 2", placa="AAA0A02")
    van3 = Van.objects.create(fornecedor=f, apelido="Van 3", placa="AAA0A03")
    return SimpleNamespace(**vars(agenda), f=f, van1=agenda.van_a, van2=van2, van3=van3)


def lancar(f, valor, *, frequencia=MENSAL, mes=SET, destino=None, vans=(), dividir=None, rateio=None, **kw):
    """`todas` (Entre quais vans?): sem dizer, quem divide marcou as vans."""
    todas = kw.pop("todas", False if dividir else None)
    partes = kw.pop("partes", {})
    return criar_custo(
        f,
        DadosDoCusto(
            descricao=kw.pop("descricao", "Custo"),
            valor_centavos=valor,
            frequencia=frequencia,
            mes=mes,
            destino=destino,
            vans=list(vans),
            dividir=dividir,
            rateio=rateio,
            categoria=kw.pop("categoria", None),
            todas=todas,
            partes=partes,
        ),
        confirmado=kw.pop("confirmado", False),
    )


def linha(custo_kw, valor, vans, partes=None):
    return LinhaDoMes(custo=CustoFornecedor(**custo_kw), valor_centavos=valor, vans=vans, partes=partes or {})


# ═══════════════════════ A conta pura ═══════════════════════


def test_dividir_fecha_com_o_total():
    """R$ 100 em três partes iguais: 33,34 + 33,33 + 33,33 — nunca some um centavo."""
    partes = dividir(10000, {1: 1, 2: 1, 3: 1})
    assert sum(partes.values()) == 10000
    assert sorted(partes.values()) == [3333, 3333, 3334]


def test_dividir_pelo_faturamento_e_proporcional():
    assert dividir(1000, {1: 300, 2: 100}) == {1: 750, 2: 250}


def test_dividir_pelo_faturamento_sem_faturamento_divide_igual():
    """Nenhuma das vans escolhidas faturou no mês — divide igual, para o custo não sumir."""
    assert dividir(1000, {1: 0, 2: 0}) == {1: 500, 2: 500}


def test_exemplo_do_3_9_5_fecha_em_7500():
    """§3.9.5: seguro da frota (R$ 1.500) dividido igual entre as três vans e o
    contador (R$ 900) sem divisão. A margem não muda; o lucro fecha em R$ 7.500."""
    vans = [SimpleNamespace(pk=i) for i in (1, 2, 3)]
    receita = {1: 840000, 2: 610000, 3: 920000}
    linhas = [
        linha({"destino": Destino.VAN, "rateio": Rateio.NENHUM}, 390000, [1]),
        linha({"destino": Destino.VAN, "rateio": Rateio.NENHUM}, 580000, [2]),
        linha({"destino": Destino.VAN, "rateio": Rateio.NENHUM}, 410000, [3]),
        linha({"destino": Destino.EMPRESA, "rateio": Rateio.IGUAL}, 150000, [1, 2, 3]),
        linha({"destino": Destino.EMPRESA, "rateio": Rateio.NENHUM, "descricao": "Contador"}, 90000, []),
    ]
    r = montar_movel(SET, vans, receita, linhas)

    assert [c.margem for c in r.colunas] == [450000, 30000, 510000]
    assert [c.resultado_com_rateio for c in r.colunas] == [400000, -20000, 460000]
    assert r.custos_sem_divisao == 90000
    # A conta do teste da T-036: Σ resultado com rateio − custos sem divisão = lucro.
    assert sum(c.resultado_com_rateio for c in r.colunas) - r.custos_sem_divisao == r.lucro == 750000


@pytest.mark.parametrize("rateio", [Rateio.NENHUM, Rateio.IGUAL, Rateio.POR_FATURAMENTO])
def test_rateio_nos_tres_estados_fecha_com_o_total(rateio):
    """Qualquer estado: o lucro é receita − custos, centavo por centavo."""
    vans = [SimpleNamespace(pk=i) for i in (1, 2, 3)]
    receita = {1: 100001, 2: 33333, 3: 7}
    vans_do_custo = [] if rateio == Rateio.NENHUM else [1, 2, 3]
    linhas = [linha({"destino": Destino.EMPRESA, "rateio": rateio}, 100001, vans_do_custo)]
    r = montar_movel(SET, vans, receita, linhas)

    assert r.lucro == sum(receita.values()) - 100001
    assert sum(c.parte_dividida for c in r.colunas) + r.custos_sem_divisao == 100001


@pytest.mark.parametrize("rateio", [Rateio.IGUAL, Rateio.POR_FATURAMENTO])
def test_rateio_so_entre_as_vans_escolhidas(rateio):
    """Mock 17: o shampoo da Van 1 e da Van 3 — a Van 2 não recebe nada, mesmo
    faturando mais."""
    vans = [SimpleNamespace(pk=i) for i in (1, 2, 3)]
    receita = {1: 1000, 2: 900000, 3: 3000}
    r = montar_movel(SET, vans, receita, [linha({"destino": Destino.EMPRESA, "rateio": rateio}, 60000, [1, 3])])

    partes = [c.parte_dividida for c in r.colunas]
    assert partes[1] == 0
    assert partes[0] + partes[2] == 60000
    if rateio == Rateio.POR_FATURAMENTO:
        assert partes == [15000, 0, 45000]
    else:
        assert partes == [30000, 0, 30000]


def test_nao_dividir_fica_fora_da_margem_das_vans():
    vans = [SimpleNamespace(pk=1), SimpleNamespace(pk=2)]
    r = montar_movel(SET, vans, {1: 5000, 2: 5000}, [linha({"destino": Destino.EMPRESA, "rateio": Rateio.NENHUM}, 900, [])])

    assert [c.margem for c in r.colunas] == [5000, 5000]
    assert [c.resultado_com_rateio for c in r.colunas] == [5000, 5000]
    assert r.lucro == 9100


# ═══════════════════════ Receita ═══════════════════════


def _parada(movel, dia, hora):
    return ParadaMovel.objects.create(
        fornecedor=movel.f, regiao=movel.regiao, data=dia, horario_inicio=datetime.time(hora), vagas=3
    )


@pytest.mark.django_db
def test_a_margem_usa_a_van_que_atendeu(movel):
    """§3.9.3 — `GROUP BY agendamento.van_id`: o atendimento remanejado para a Van 2
    conta na Van 2. Só o concluído entra; o do mês seguinte, não."""
    dia = datetime.date(2026, 9, 21)
    parada = _parada(movel, dia, 14)
    inicio = instante_local(dia, datetime.time(14))
    fim = instante_local(dia, datetime.time(15))
    concluido = StatusAgendamento.CONCLUIDO
    criar_agendamento(movel, inicio, fim, reserva=movel.reserva_a_movel, van=movel.van1, parada_movel=parada,
                      status=concluido, valor_centavos=8000)
    remanejado = criar_agendamento(movel, inicio, fim, reserva=movel.reserva_a_movel, van=movel.van2,
                                   parada_movel=parada, status=concluido, valor_centavos=5000,
                                   pet=pet_do_ocupante())
    outubro = _parada(movel, datetime.date(2026, 10, 5), 9)
    criar_agendamento(movel, instante_local(outubro.data, datetime.time(9)), instante_local(outubro.data, datetime.time(10)),
                      reserva=movel.reserva_a_movel, van=movel.van1, parada_movel=outubro, status=concluido,
                      valor_centavos=7000)
    criar_agendamento(movel, instante_local(dia, datetime.time(16)), instante_local(dia, datetime.time(17)),
                      reserva=movel.reserva_a_movel, van=movel.van3, parada_movel=_parada(movel, dia, 16),
                      status=StatusAgendamento.CANCELADO, valor_centavos=9900)

    assert remanejado.van_id == movel.van2.pk
    assert receita_por_van(movel.f, SET) == {movel.van1.pk: 8000, movel.van2.pk: 5000}
    lancar(movel.f, 1000, destino=Destino.VAN, vans=[movel.van2])
    r = resultado_do_mes(movel.f, SET)
    assert {c.van.apelido: c.margem for c in r.colunas} == {"Van A": 8000, "Van 2": 4000, "Van 3": 0}


@pytest.mark.django_db
def test_receita_da_loja_soma_o_taxi_dog_uma_vez_por_reserva(relogio, agenda):
    f = agenda.fornecedor_a_fixo
    reserva = Reserva.objects.create(fornecedor=f, cliente=agenda.cliente, taxi_dog=True, taxi_dog_valor_centavos=2500)
    dia = datetime.date(2026, 9, 22)
    criar_agendamento(agenda, instante_local(dia, datetime.time(9)), instante_local(dia, datetime.time(10)),
                      reserva=reserva, profissional=agenda.profissional_a, status=StatusAgendamento.CONCLUIDO,
                      valor_centavos=9000)
    criar_agendamento(agenda, instante_local(dia, datetime.time(9)), instante_local(dia, datetime.time(10)),
                      reserva=reserva, profissional=agenda.profissional_a2, pet=pet_do_ocupante(),
                      status=StatusAgendamento.CONCLUIDO, valor_centavos=6000)

    assert receita_da_loja(f, SET) == 9000 + 6000 + 2500


@pytest.mark.django_db
def test_taxi_dog_entra_so_no_mes_do_primeiro_atendimento(relogio, agenda):
    """Um pet às 23h30 de 30/09, outro à meia-noite de 01/10: o taxi dog entra em
    setembro, e outubro leva só o serviço."""
    f = agenda.fornecedor_a_fixo
    reserva = Reserva.objects.create(fornecedor=f, cliente=agenda.cliente, taxi_dog=True, taxi_dog_valor_centavos=2500)
    a, b = datetime.date(2026, 9, 30), datetime.date(2026, 10, 1)
    criar_agendamento(agenda, instante_local(a, datetime.time(23, 30)), instante_local(b, datetime.time(0, 30)),
                      reserva=reserva, profissional=agenda.profissional_a, status=StatusAgendamento.CONCLUIDO,
                      valor_centavos=9000)
    criar_agendamento(agenda, instante_local(b, datetime.time(1)), instante_local(b, datetime.time(2)),
                      reserva=reserva, profissional=agenda.profissional_a2, pet=pet_do_ocupante(),
                      status=StatusAgendamento.CONCLUIDO, valor_centavos=6000)

    assert (receita_da_loja(f, SET), receita_da_loja(f, OUT)) == (9000 + 2500, 6000)


@pytest.mark.django_db
def test_receita_respeita_a_virada_do_mes_em_hora_de_parede(movel):
    """30/09 às 23h30 de parede já é 01/10 em UTC — e conta em setembro; 01/10 à
    meia-noite conta em outubro."""
    concluido = StatusAgendamento.CONCLUIDO
    p1 = _parada(movel, datetime.date(2026, 9, 30), 23)
    criar_agendamento(movel, instante_local(p1.data, datetime.time(23, 30)), instante_local(datetime.date(2026, 10, 1), datetime.time(0, 30)),
                      reserva=movel.reserva_a_movel, van=movel.van1, parada_movel=p1, status=concluido, valor_centavos=1000)
    p2 = _parada(movel, datetime.date(2026, 10, 1), 0)
    criar_agendamento(movel, instante_local(p2.data, datetime.time(0)), instante_local(p2.data, datetime.time(1)),
                      reserva=movel.reserva_a_movel, van=movel.van2, parada_movel=p2, status=concluido, valor_centavos=2000)

    assert receita_por_van(movel.f, SET) == {movel.van1.pk: 1000}
    assert receita_por_van(movel.f, OUT) == {movel.van2.pk: 2000}


def test_receita_sem_van_nao_some_do_lucro():
    """§4.23 — receita sem van (chave `None`; o CHECK `agendamento_um_recurso` hoje
    impede, mas a conta não depende disso) vira a coluna "Sem van"."""
    from financeiro.services.resultado import SEM_VAN

    r = montar_movel(SET, [SimpleNamespace(pk=1), SEM_VAN], {1: 1000, None: 8000},
                     [linha({"destino": Destino.VAN, "rateio": Rateio.NENHUM}, 1000, [1])])
    assert r.colunas[-1].van.apelido == "Sem van" and r.colunas[-1].receita == 8000
    assert r.lucro == 8000


def test_custo_sem_as_vans_cai_em_sem_divisao():
    """Linha de `CustoVan` faltando (o serviço não grava assim): o custo não some."""
    vans = [SimpleNamespace(pk=1)]
    r = montar_movel(SET, vans, {1: 5000}, [
        linha({"destino": Destino.VAN, "rateio": Rateio.NENHUM}, 100, []),
        linha({"destino": Destino.EMPRESA, "rateio": Rateio.IGUAL}, 200, []),
    ])
    assert r.custos_sem_divisao == 300 and r.lucro == 4700


# ═══════════════════════ Lançar ═══════════════════════


@pytest.mark.django_db
def test_sem_categoria_grava_outro(movel):
    custo = lancar(movel.f, 1000, destino=Destino.VAN, vans=[movel.van1])
    assert custo.categoria == CategoriaCusto.OUTRO


@pytest.mark.django_db
def test_custo_recorrente_repete_no_mes(movel):
    custo = lancar(movel.f, 240000, destino=Destino.VAN, vans=[movel.van1])

    assert [valor_no_mes(custo, mes) for mes in (AGO, SET, OUT, m(2027, 3))] == [None, 240000, 240000, 240000]
    assert resultado_do_mes(movel.f, NOV).colunas[0].custos_da_van == 240000


@pytest.mark.django_db
def test_avulso_vale_so_no_mes_dele(movel):
    custo = lancar(movel.f, 80000, frequencia=AVULSO, destino=Destino.VAN, vans=[movel.van2])
    assert [valor_no_mes(custo, mes) for mes in (AGO, SET, OUT)] == [None, 80000, None]


@pytest.mark.django_db
def test_faltou_responder_lista_cada_campo(movel):
    """Mock 5: valor zero conta como vazio; sem frequência e sem van, cada campo diz."""
    with pytest.raises(RespostasFaltando) as e:
        criar_custo(movel.f, DadosDoCusto(descricao="Seguro", valor_centavos=0))
    assert set(e.value.erros) == {"valor", "frequencia", "destino"}


@pytest.mark.django_db
def test_da_empresa_pede_dividir_e_dividir_pede_duas_vans(movel):
    with pytest.raises(RespostasFaltando) as e:
        lancar(movel.f, 1000, destino=Destino.EMPRESA)
    assert set(e.value.erros) == {"dividir"}
    with pytest.raises(RespostasFaltando) as e:
        lancar(movel.f, 1000, destino=Destino.EMPRESA, dividir=True, vans=[movel.van1], rateio=Rateio.IGUAL)
    assert set(e.value.erros) == {"vans"}

    custo = lancar(movel.f, 60000, destino=Destino.EMPRESA, dividir=True, vans=[movel.van1, movel.van3],
                   rateio=Rateio.IGUAL)
    assert sorted(CustoVan.objects.filter(custo=custo).values_list("van_id", flat=True)) == [movel.van1.pk, movel.van3.pk]


@pytest.mark.django_db
def test_van_de_outra_unidade_nao_entra(movel):
    """§16.1 — o serviço ignora a van de outra empresa, mesmo que chegue até ele."""
    with pytest.raises(RespostasFaltando):
        lancar(movel.f, 1000, destino=Destino.VAN, vans=[movel.van_b])


@pytest.mark.django_db
def test_com_uma_van_so_o_custo_vai_direto_nela(relogio, agenda):
    custo = lancar(agenda.fornecedor_a_movel, 1000)
    assert custo.destino == Destino.VAN
    assert list(custo.vans.all()) == [agenda.van_a]


@pytest.mark.django_db
def test_pet_shop_com_taxi_dog_pergunta_de_onde(relogio, agenda):
    f = agenda.fornecedor_a_fixo
    assert lancar(f, 1000).destino == Destino.LOJA
    f.taxi_dog_modo = Fornecedor.TaxiDogModo.INCLUSO
    f.deslocamento_medio_minutos = 20
    f.save()
    with pytest.raises(RespostasFaltando) as e:
        lancar(f, 1000)
    assert set(e.value.erros) == {"destino"}
    lancar(f, 160000, destino=Destino.TAXI_DOG)
    r = resultado_do_mes(f, SET)
    assert (r.custos_da_loja, r.custos_do_taxi_dog, r.tem_custo_de_taxi_dog) == (1000, 160000, True)


@pytest.mark.django_db
def test_comeco_retroativo_limitado_ao_mes_de_entrada(movel):
    """O pet shop entrou em julho de 2026: junho é recusado, julho passa (com confirmação)."""
    with pytest.raises(RespostasFaltando) as e:
        lancar(movel.f, 1000, mes=m(2026, 6), destino=Destino.VAN, vans=[movel.van1], confirmado=True)
    assert "julho de 2026" in e.value.erros["mes"]
    lancar(movel.f, 1000, mes=m(2026, 7), destino=Destino.VAN, vans=[movel.van1], confirmado=True)


@pytest.mark.django_db
def test_custo_no_passado_pede_confirmacao_com_os_meses(movel):
    """Quadros 15 e 16: mensal a partir de julho muda julho e agosto (setembro é o
    mês aberto); avulso de agosto muda agosto. Nada grava antes de confirmar."""
    with pytest.raises(PedeConfirmacao) as e:
        lancar(movel.f, 150000, mes=m(2026, 7), destino=Destino.VAN, vans=[movel.van1])
    assert e.value.meses == [m(2026, 7), AGO]
    assert lista_de_meses(e.value.meses) == "julho e agosto"
    with pytest.raises(PedeConfirmacao) as e:
        lancar(movel.f, 15000, frequencia=AVULSO, mes=AGO, destino=Destino.VAN, vans=[movel.van1])
    assert e.value.meses == [AGO]
    assert not CustoFornecedor.objects.exists()

    lancar(movel.f, 1000, mes=SET, destino=Destino.VAN, vans=[movel.van1])  # mês aberto: não pede
    lancar(movel.f, 1000, mes=OUT, destino=Destino.VAN, vans=[movel.van1])  # futuro: não pede


# ═══════════════════════ Trechos de valor ═══════════════════════


@pytest.fixture
def combustivel(movel, relogio):
    """Mock 19: R$ 1.200 desde julho, R$ 1.380 desde setembro, R$ 1.250 a partir de novembro."""
    custo = lancar(movel.f, 120000, mes=m(2026, 7), destino=Destino.VAN, vans=[movel.van1], confirmado=True,
                   descricao="Combustível")
    TrechoCusto.objects.create(custo=custo, mes_inicio=SET, valor_centavos=138000)
    TrechoCusto.objects.create(custo=custo, mes_inicio=NOV, valor_centavos=125000)
    return custo


def valores(custo, meses):
    custo.refresh_from_db()
    return [valor_no_mes(custo, mes) for mes in meses]


@pytest.mark.django_db
def test_editar_um_trecho_nao_altera_os_anteriores_nem_apaga_mudanca_posterior(combustivel):
    """Mock 19, 20: corrigir agosto para R$ 1.300 muda só agosto — julho fica, e
    setembro já tinha o seu valor."""
    with pytest.raises(PedeConfirmacao) as e:
        editar_mensal(combustivel, descricao="Combustível", categoria=None, valor_centavos=130000, a_partir_de=AGO)
    assert e.value.meses == [AGO]
    editar_mensal(combustivel, descricao="Combustível", categoria=None, valor_centavos=130000, a_partir_de=AGO,
                  confirmado=True)

    meses = [m(2026, 7), AGO, SET, OUT, NOV, DEZ]
    assert valores(combustivel, meses) == [120000, 130000, 138000, 138000, 125000, 125000]


@pytest.mark.django_db
def test_editar_no_mes_aberto_nao_pede_confirmacao_e_para_na_proxima_mudanca(combustivel):
    editar_mensal(combustivel, descricao="Combustível", categoria="COMBUSTIVEL", valor_centavos=140000, a_partir_de=SET)
    assert valores(combustivel, [AGO, SET, OUT, NOV]) == [120000, 140000, 140000, 125000]
    assert combustivel.categoria == CategoriaCusto.COMBUSTIVEL


@pytest.mark.django_db
def test_editar_antes_do_comeco_do_custo_e_recusado(combustivel):
    with pytest.raises(RespostasFaltando):
        editar_mensal(combustivel, descricao="X", categoria=None, valor_centavos=1, a_partir_de=m(2026, 6), confirmado=True)


@pytest.mark.django_db
def test_encerrar_remove_as_mudancas_depois_e_mantem_as_anteriores(combustivel):
    """Mock 21: parar a partir de outubro — setembro fica com R$ 1.380, a mudança de
    novembro sai junto. Parar pede confirmação sempre."""
    with pytest.raises(PedeConfirmacao) as e:
        parar_de_repetir(combustivel, OUT)
    assert e.value.meses == []  # outubro ainda não passou
    assert [t.mes_inicio for t in e.value.removidos] == [NOV]

    parar_de_repetir(combustivel, OUT, confirmado=True)

    assert valores(combustivel, [m(2026, 7), SET, OUT, NOV, DEZ]) == [120000, 138000, None, None, None]
    assert list(combustivel.trechos.values_list("mes_inicio", flat=True)) == [m(2026, 7), SET]
    assert combustivel.mes_encerramento == OUT


@pytest.mark.django_db
def test_parar_no_passado_lista_os_meses_que_mudam(combustivel):
    with pytest.raises(PedeConfirmacao) as e:
        parar_de_repetir(combustivel, AGO)
    assert e.value.meses == [AGO]
    parar_de_repetir(combustivel, AGO, confirmado=True)
    assert valores(combustivel, [m(2026, 7), AGO, SET]) == [120000, None, None]


@pytest.mark.django_db
def test_editar_depois_de_parar_e_recusado(combustivel):
    parar_de_repetir(combustivel, OUT, confirmado=True)
    with pytest.raises(RespostasFaltando):
        editar_mensal(combustivel, descricao="X", categoria=None, valor_centavos=1, a_partir_de=OUT, confirmado=True)


@pytest.mark.django_db
def test_avulso_editado_de_mes_passado_pede_confirmacao_dos_dois_meses(movel):
    custo = lancar(movel.f, 15000, frequencia=AVULSO, mes=AGO, destino=Destino.VAN, vans=[movel.van1], confirmado=True)
    dados = DadosDoCusto(descricao="Lavagem", valor_centavos=15000, mes=m(2026, 7), destino=Destino.VAN, vans=[movel.van1])
    with pytest.raises(PedeConfirmacao) as e:
        editar_avulso(custo, dados)
    assert e.value.meses == [m(2026, 7), AGO]
    editar_avulso(custo, dados, confirmado=True)
    assert valores(custo, [m(2026, 7), AGO]) == [15000, None]

    with pytest.raises(PedeConfirmacao):
        apagar_avulso(custo)
    apagar_avulso(custo, confirmado=True)
    assert not CustoFornecedor.objects.filter(pk=custo.pk).exists()
    assert not TrechoCusto.objects.filter(custo_id=custo.pk).exists()


@pytest.mark.django_db
def test_avulso_so_descricao_nao_pede_confirmacao(movel):
    custo = lancar(movel.f, 15000, frequencia=AVULSO, mes=AGO, destino=Destino.VAN, vans=[movel.van1], confirmado=True)
    editar_avulso(custo, DadosDoCusto(descricao="Lavagem da van", valor_centavos=15000, mes=AGO,
                                      destino=Destino.VAN, vans=[movel.van1], categoria="VEICULO"))
    custo.refresh_from_db()
    assert (custo.descricao, custo.categoria) == ("Lavagem da van", "VEICULO")


# ═══════════════════════ O banco ═══════════════════════


@pytest.mark.django_db
def test_banco_recusa_rateio_fora_do_custo_da_empresa(movel):
    with pytest.raises(IntegrityError), transaction.atomic():
        CustoFornecedor.objects.create(fornecedor=movel.f, descricao="X", frequencia=MENSAL, destino=Destino.VAN,
                                       rateio=Rateio.IGUAL)


@pytest.mark.django_db
def test_banco_recusa_valor_zero_e_mes_fora_do_dia_1(movel):
    custo = lancar(movel.f, 1000, destino=Destino.VAN, vans=[movel.van1])
    with pytest.raises(IntegrityError), transaction.atomic():
        TrechoCusto.objects.create(custo=custo, mes_inicio=OUT, valor_centavos=0)
    with pytest.raises(IntegrityError), transaction.atomic():
        TrechoCusto.objects.create(custo=custo, mes_inicio=datetime.date(2026, 10, 2), valor_centavos=10)


@pytest.mark.django_db
def test_banco_recusa_encerramento_no_avulso(movel):
    custo = lancar(movel.f, 1000, frequencia=AVULSO, destino=Destino.VAN, vans=[movel.van1])
    with pytest.raises(IntegrityError), transaction.atomic():
        CustoFornecedor.objects.filter(pk=custo.pk).update(mes_encerramento=OUT)


# ═══════════════════════ A lista ═══════════════════════


@pytest.mark.django_db
def test_lista_agrupa_como_o_resultado(movel, combustivel):
    lancar(movel.f, 150000, destino=Destino.EMPRESA, dividir=True, vans=[movel.van1, movel.van2, movel.van3],
           rateio=Rateio.IGUAL, descricao="Seguro das vans")
    lancar(movel.f, 60000, frequencia=AVULSO, destino=Destino.EMPRESA, dividir=True, vans=[movel.van1, movel.van3],
           rateio=Rateio.POR_FATURAMENTO, descricao="Shampoo")
    lancar(movel.f, 90000, destino=Destino.EMPRESA, dividir=False, descricao="Contador")

    grupos = lista_do_mes(movel.f, OUT)
    assert [g.titulo for g in grupos] == ["Van A", "Da empresa"]
    empresa = grupos[1]
    assert [(linha.custo.descricao, linha.divisao) for linha in empresa.linhas] == [
        ("Seguro das vans", "Van A, Van 2 e Van 3 · igual"),
        ("Contador", "Não dividido"),
    ]
    combustivel_out = grupos[0].linhas[0]
    assert (combustivel_out.trecho_atual.valor_centavos, combustivel_out.trecho_anterior.valor_centavos) == (138000, 120000)
    assert combustivel_out.proximo_trecho.mes_inicio == NOV
    shampoo = [linha for linha in lista_do_mes(movel.f, SET)[1].linhas if linha.custo.descricao == "Shampoo"][0]
    assert (shampoo.frequencia, shampoo.divisao) == ("Só em setembro", "Van A e Van 3 · pelo faturamento")


# ═══════════════════════ As telas ═══════════════════════


def test_valor_digitado_aceita_milhar():
    assert [centavos(t) for t in ("1.500", "R$ 1.500,00", "49,90", "49.9", "1500", "", "abc", "1,234,5")] == [
        150000, 150000, 4990, 4990, 150000, None, None, None,
    ]


@pytest.mark.django_db
def test_operador_nao_ve_nem_mexe(client, relogio, duas_empresas):
    """§16.2 — o `OPERADOR` não vê dinheiro: 403 em toda rota, GET e POST, mesmo com
    o uuid de um custo da unidade dele — e o banco não muda."""
    f = duas_empresas.fornecedor_a_fixo
    mensal = lancar(f, 1000)
    avulso = lancar(f, 2000, frequencia=AVULSO)
    client.force_login(duas_empresas.membro_operador_a_fixo.user)
    rotas = [
        ("resultado_do_mes", []), ("custos", []), ("custo_novo", []),
        ("custo_editar", [mensal.uuid]), ("custo_parar", [mensal.uuid]), ("custo_apagar", [avulso.uuid]),
    ]
    post = {"descricao": "X", "valor": "10", "frequencia": "MENSAL", "mes": "2026-09", "a_partir_de": "2026-10",
            "confirmado": "sim"}
    for nome, args in rotas:
        assert client.get(reverse(nome, args=args)).status_code == 403, nome
        assert client.post(reverse(nome, args=args), post).status_code in (403, 405), nome
    assert CustoFornecedor.objects.count() == 2
    assert CustoFornecedor.objects.get(pk=mensal.pk).mes_encerramento is None
    assert TrechoCusto.objects.get(custo=mensal).valor_centavos == 1000


@pytest.mark.django_db
def test_custo_de_outra_empresa_e_404(client, movel):
    custo = lancar(movel.f, 1000, destino=Destino.VAN, vans=[movel.van1])
    avulso = lancar(movel.f, 2000, frequencia=AVULSO, destino=Destino.VAN, vans=[movel.van1])
    client.force_login(movel.membro_dono_b.user)
    for nome in ("custo_editar", "custo_parar"):
        assert client.get(reverse(nome, args=[custo.uuid])).status_code == 404
    assert client.get(reverse("custo_apagar", args=[avulso.uuid])).status_code == 404
    assert client.post(reverse("custo_parar", args=[custo.uuid]), {"a_partir_de": "2026-10", "confirmado": "sim"}).status_code == 404
    assert client.post(reverse("custo_apagar", args=[avulso.uuid]), {"confirmado": "sim"}).status_code == 404
    assert client.post(reverse("custo_editar", args=[custo.uuid]), {"valor": "1", "mes": "2026-09", "confirmado": "sim"}).status_code == 404
    assert CustoFornecedor.objects.get(pk=custo.pk).mes_encerramento is None
    assert CustoFornecedor.objects.filter(pk=avulso.pk).exists()
    assert TrechoCusto.objects.get(custo=custo).valor_centavos == 1000


@pytest.mark.django_db
def test_custos_isolados_por_empresa(movel):
    """§16.1 — os três managers: a empresa B não lê o custo da A, nem pelo resultado."""
    custo = lancar(movel.f, 60000, destino=Destino.EMPRESA, dividir=True, vans=[movel.van1, movel.van2],
                   rateio=Rateio.IGUAL)
    b = movel.membro_dono_b
    assert not CustoFornecedor.objects.para(b).exists()
    assert not TrechoCusto.objects.para(b).exists()
    assert not CustoVan.objects.para(b).exists()
    a = movel.membro_dono_a
    assert list(CustoFornecedor.objects.para(a)) == [custo]
    assert TrechoCusto.objects.para(a).count() == 1 and CustoVan.objects.para(a).count() == 2
    assert not resultado_do_mes(movel.fornecedor_b_movel, SET).tem_custo


@pytest.mark.django_db
def test_tela_do_resultado_sem_custo_mostra_so_a_receita(client, movel):
    """R7 — sem custo, nem margem nem lucro."""
    client.force_login(movel.membro_dono_a.user)
    html = client.get(reverse("resultado_do_mes"), {"unidade": movel.f.uuid, "mes": "2026-09"}).content.decode()
    assert "data-sem-custo" in html and "Nenhum custo lançado em setembro." in html
    assert "data-lucro" not in html


@pytest.mark.django_db
def test_tela_do_resultado_movel(client, movel):
    lancar(movel.f, 50000, destino=Destino.VAN, vans=[movel.van2])
    lancar(movel.f, 90000, destino=Destino.EMPRESA, dividir=False, descricao="Contador")
    client.force_login(movel.membro_dono_a.user)
    html = client.get(reverse("resultado_do_mes"), {"unidade": movel.f.uuid, "mes": "2026-09"}).content.decode()
    assert "Margem da van" in html
    assert "−R$ 500,00" in html  # a Van 2, sem receita
    assert "Custos da empresa, sem dividir" in html and "Contador" in html
    assert "−R$ 1.400,00" in html  # o lucro


@pytest.mark.django_db
def test_tela_lanca_custo_e_pede_confirmacao_no_passado(client, movel):
    client.force_login(movel.membro_dono_a.user)
    url = reverse("custo_novo") + f"?unidade={movel.f.uuid}"
    post = {"descricao": "Seguro das vans", "valor": "1.500", "frequencia": "MENSAL", "mes": "2026-07",
            "onde": "EMPRESA", "dividir": "sim", "quem": "marcadas", "vans": [str(movel.van1.uuid), str(movel.van2.uuid)],
            "rateio": "IGUAL"}

    html = client.post(url, post).content.decode()
    assert "Isso muda o resultado de julho e agosto." in html
    assert not CustoFornecedor.objects.exists()

    resposta = client.post(url, {**post, "confirmado": "sim"})
    assert resposta.status_code == 302
    custo = CustoFornecedor.objects.get()
    assert (custo.destino, custo.rateio, custo.categoria) == (Destino.EMPRESA, Rateio.IGUAL, CategoriaCusto.OUTRO)
    assert custo.trechos.get().valor_centavos == 150000


@pytest.mark.django_db
def test_tela_marca_cada_resposta_que_falta(client, movel):
    client.force_login(movel.membro_dono_a.user)
    html = client.post(reverse("custo_novo") + f"?unidade={movel.f.uuid}", {"descricao": "Seguro", "valor": "0"}).content.decode()
    assert "Faltam 3 respostas. Elas estão marcadas abaixo." in html


@pytest.mark.django_db
def test_telas_de_custo_abrem(client, movel, combustivel):
    avulso = lancar(movel.f, 80000, frequencia=AVULSO, destino=Destino.VAN, vans=[movel.van2], descricao="Pneu")
    client.force_login(movel.membro_dono_a.user)
    q = {"unidade": movel.f.uuid, "mes": "2026-10"}
    lista = client.get(reverse("custos"), q).content.decode()
    assert "Combustível" in lista and "R$ 1.380,00 desde setembro · antes R$ 1.200,00" in lista
    assert "R$ 1.250,00 a partir de novembro" in lista
    editar = client.get(reverse("custo_editar", args=[combustivel.uuid]), q).content.decode()
    assert "Valores deste custo" in editar and "Parar de repetir" in editar
    parar = client.get(reverse("custo_parar", args=[combustivel.uuid]), {**q, "a_partir_de": "2026-10"}).content.decode()
    assert "A mudança marcada para novembro de 2026 (R$ 1.250,00) também sai." in parar
    apagar = client.get(reverse("custo_apagar", args=[avulso.uuid]), q).content.decode()
    assert "Os R$ 800,00 saem do resultado de setembro." in apagar


# ═══════════════════════ As quatro formas de dividir (decisão da Tata, 12/12) ═══════════════════════
#
# Todas as vans ativas (igual ou pelo faturamento, resolvidas no mês) · uma van ·
# as vans marcadas (igual ou pelo faturamento) · valor por van (soma = o valor).
# Pelo faturamento num mês sem faturamento usa o do mês anterior; sem ele, igual.


def test_pelo_faturamento_sem_faturamento_usa_o_mes_anterior():
    """O DAS do sistema de referência: proporcional ao faturamento do mês anterior."""
    seguro = linha({"destino": Destino.EMPRESA, "rateio": Rateio.POR_FATURAMENTO}, 1000, [1, 2])
    vans = [SimpleNamespace(pk=1), SimpleNamespace(pk=2)]
    r = montar_movel(SET, vans, {}, [seguro], receita_anterior={1: 300, 2: 100})
    assert [c.parte_dividida for c in r.colunas] == [750, 250]


def test_pelo_faturamento_sem_faturamento_nem_no_mes_anterior_divide_igual():
    seguro = linha({"destino": Destino.EMPRESA, "rateio": Rateio.POR_FATURAMENTO}, 1000, [1, 2])
    vans = [SimpleNamespace(pk=1), SimpleNamespace(pk=2)]
    r = montar_movel(SET, vans, {}, [seguro], receita_anterior={})
    assert [c.parte_dividida for c in r.colunas] == [500, 500]


def test_valor_por_van_usa_as_partes_e_fecha_com_o_total():
    aluguel = linha({"destino": Destino.EMPRESA, "rateio": Rateio.VALOR_POR_VAN}, 1000, [1, 2], {1: 700, 2: 300})
    vans = [SimpleNamespace(pk=1), SimpleNamespace(pk=2)]
    r = montar_movel(SET, vans, {1: 5000, 2: 5000}, [aluguel])
    assert [c.parte_dividida for c in r.colunas] == [700, 300]
    assert r.lucro == 10000 - 1000


def test_valor_por_van_que_nao_soma_cai_em_sem_divisao():
    """O serviço não grava assim; se acontecer, o custo não some nem dobra (§4.23)."""
    aluguel = linha({"destino": Destino.EMPRESA, "rateio": Rateio.VALOR_POR_VAN}, 1000, [1, 2], {1: 700, 2: 200})
    vans = [SimpleNamespace(pk=1), SimpleNamespace(pk=2)]
    r = montar_movel(SET, vans, {}, [aluguel])
    assert r.custos_sem_divisao == 1000 and not r.tem_divisao


@pytest.mark.django_db
def test_todas_as_vans_ativas_divide_entre_as_do_mes_e_a_van_nova_entra_sozinha(movel):
    seguro = lancar(movel.f, 90000, destino=Destino.EMPRESA, dividir=True, todas=True, rateio=Rateio.IGUAL)
    assert not CustoVan.objects.filter(custo=seguro).exists() and seguro.todas_as_vans
    r = resultado_do_mes(movel.f, SET)
    assert {c.van.pk: c.parte_dividida for c in r.colunas} == {movel.van1.pk: 30000, movel.van2.pk: 30000, movel.van3.pk: 30000}

    # Van 4 entra em outubro: setembro não muda, outubro divide por quatro.
    van4 = Van.objects.create(fornecedor=movel.f, apelido="Van 4", placa="AAA0A04")
    Van.objects.filter(pk=van4.pk).update(criado_em=instante_local(datetime.date(2026, 10, 5), datetime.time(9)))
    set_ = {c.van.pk: c.parte_dividida for c in resultado_do_mes(movel.f, SET).colunas if c.parte_dividida}
    assert set_ == {movel.van1.pk: 30000, movel.van2.pk: 30000, movel.van3.pk: 30000}
    out = {c.van.pk: c.parte_dividida for c in resultado_do_mes(movel.f, OUT).colunas}
    assert out == {movel.van1.pk: 22500, movel.van2.pk: 22500, movel.van3.pk: 22500, van4.pk: 22500}


@pytest.mark.django_db
def test_todas_as_vans_mantem_a_desativada_no_mes_em_que_faturou(movel):
    """A van desativada sai da divisão, menos no mês em que ainda faturou."""
    seguro = lancar(movel.f, 90000, destino=Destino.EMPRESA, dividir=True, todas=True, rateio=Rateio.IGUAL)
    assert seguro.todas_as_vans
    dia = datetime.date(2026, 9, 10)
    criar_agendamento(movel, instante_local(dia, datetime.time(10)), instante_local(dia, datetime.time(11)),
                      reserva=movel.reserva_a_movel, van=movel.van3, parada_movel=_parada(movel, dia, 10),
                      status=StatusAgendamento.CONCLUIDO, valor_centavos=8000)
    Van.objects.filter(pk=movel.van3.pk).update(ativa=False)
    assert movel.van3.pk in {c.van.pk for c in resultado_do_mes(movel.f, SET).colunas if c.parte_dividida == 30000}
    out = {c.van.pk: c.parte_dividida for c in resultado_do_mes(movel.f, OUT).colunas}
    assert out == {movel.van1.pk: 45000, movel.van2.pk: 45000}


@pytest.mark.django_db
def test_todas_as_vans_nao_aceita_valor_por_van(movel):
    with pytest.raises(RespostasFaltando) as e:
        lancar(movel.f, 1000, destino=Destino.EMPRESA, dividir=True, todas=True, rateio=Rateio.VALOR_POR_VAN)
    assert set(e.value.erros) == {"rateio"}


@pytest.mark.django_db
def test_dividir_pede_entre_quais_vans(movel):
    with pytest.raises(RespostasFaltando) as e:
        lancar(movel.f, 1000, destino=Destino.EMPRESA, dividir=True, todas=None, rateio=Rateio.IGUAL)
    assert set(e.value.erros) == {"quem"}


@pytest.mark.django_db
def test_valor_por_van_grava_as_partes_e_elas_tem_que_somar(movel):
    with pytest.raises(RespostasFaltando) as e:
        lancar(movel.f, 100000, destino=Destino.EMPRESA, dividir=True, vans=[movel.van1, movel.van2],
               rateio=Rateio.VALOR_POR_VAN, partes={movel.van1.pk: 60000, movel.van2.pk: 30000})
    assert set(e.value.erros) == {"partes"}
    assert "As vans somam R$ 900,00, e o valor do custo é R$ 1.000,00." in e.value.erros["partes"]
    with pytest.raises(RespostasFaltando) as e:
        lancar(movel.f, 100000, destino=Destino.EMPRESA, dividir=True, vans=[movel.van1, movel.van2],
               rateio=Rateio.VALOR_POR_VAN, partes={movel.van1.pk: 100000})
    assert set(e.value.erros) == {"partes"}

    aluguel = lancar(movel.f, 100000, destino=Destino.EMPRESA, dividir=True, vans=[movel.van1, movel.van2],
                     rateio=Rateio.VALOR_POR_VAN, partes={movel.van1.pk: 60000, movel.van2.pk: 40000})
    assert partes_do_trecho(aluguel.trechos.get()) == {movel.van1.pk: 60000, movel.van2.pk: 40000}
    colunas = {c.van.pk: c.parte_dividida for c in resultado_do_mes(movel.f, SET).colunas}
    assert colunas == {movel.van1.pk: 60000, movel.van2.pk: 40000, movel.van3.pk: 0}


@pytest.mark.django_db
def test_valor_por_van_editado_a_partir_de_um_mes_nao_muda_os_anteriores(movel):
    aluguel = lancar(movel.f, 100000, destino=Destino.EMPRESA, dividir=True, vans=[movel.van1, movel.van2],
                     rateio=Rateio.VALOR_POR_VAN, partes={movel.van1.pk: 60000, movel.van2.pk: 40000})
    with pytest.raises(RespostasFaltando) as e:
        editar_mensal(aluguel, descricao="Aluguel", categoria=None, valor_centavos=120000, a_partir_de=NOV,
                      partes={movel.van1.pk: 60000, movel.van2.pk: 40000})
    assert set(e.value.erros) == {"partes"}
    editar_mensal(aluguel, descricao="Aluguel", categoria=None, valor_centavos=120000, a_partir_de=NOV,
                  partes={movel.van1.pk: 70000, movel.van2.pk: 50000})
    assert partes_do_trecho(trecho_no_mes(aluguel, OUT)) == {movel.van1.pk: 60000, movel.van2.pk: 40000}
    assert partes_do_trecho(trecho_no_mes(aluguel, DEZ)) == {movel.van1.pk: 70000, movel.van2.pk: 50000}


@pytest.mark.django_db
def test_valor_por_van_so_partes_diferentes_no_passado_pede_confirmacao(movel):
    """O total igual não basta: mudar só a parte de uma van muda o resultado dela."""
    aluguel = lancar(movel.f, 100000, mes=AGO, destino=Destino.EMPRESA, dividir=True, vans=[movel.van1, movel.van2],
                     rateio=Rateio.VALOR_POR_VAN, partes={movel.van1.pk: 60000, movel.van2.pk: 40000}, confirmado=True)
    with pytest.raises(PedeConfirmacao) as e:
        editar_mensal(aluguel, descricao="Aluguel", categoria=None, valor_centavos=100000, a_partir_de=AGO,
                      partes={movel.van1.pk: 50000, movel.van2.pk: 50000})
    assert e.value.meses == [AGO]


@pytest.mark.django_db
def test_banco_recusa_todas_as_vans_com_valor_por_van_e_parte_zero(movel):
    custo = lancar(movel.f, 100000, destino=Destino.EMPRESA, dividir=True, vans=[movel.van1, movel.van2],
                   rateio=Rateio.VALOR_POR_VAN, partes={movel.van1.pk: 60000, movel.van2.pk: 40000})
    with pytest.raises(IntegrityError), transaction.atomic():
        CustoFornecedor.objects.filter(pk=custo.pk).update(todas_as_vans=True)
    with pytest.raises(IntegrityError), transaction.atomic():
        ParteDoTrecho.objects.filter(trecho__custo=custo, van=movel.van1).update(valor_centavos=0)


@pytest.mark.django_db
def test_lista_diz_como_divide(movel):
    lancar(movel.f, 90000, destino=Destino.EMPRESA, dividir=True, todas=True, rateio=Rateio.POR_FATURAMENTO,
           descricao="DAS")
    lancar(movel.f, 100000, destino=Destino.EMPRESA, dividir=True, vans=[movel.van1, movel.van2],
           rateio=Rateio.VALOR_POR_VAN, partes={movel.van1.pk: 60000, movel.van2.pk: 40000}, descricao="Garagem")
    empresa = [g for g in lista_do_mes(movel.f, SET) if g.titulo == "Da empresa"][0]
    assert [(linha.custo.descricao, linha.divisao) for linha in empresa.linhas] == [
        ("DAS", "Todas as vans ativas · pelo faturamento"),
        ("Garagem", "Van A R$ 600,00 · Van 2 R$ 400,00"),
    ]


@pytest.mark.django_db
def test_tela_lanca_valor_por_van_e_volta_com_o_erro_da_soma(client, movel):
    client.force_login(movel.membro_dono_a.user)
    url = reverse("custo_novo") + f"?unidade={movel.f.uuid}"
    post = {"descricao": "Garagem", "valor": "1.000", "frequencia": "MENSAL", "mes": "2026-09", "onde": "EMPRESA",
            "dividir": "sim", "quem": "marcadas", "vans": [str(movel.van1.uuid), str(movel.van2.uuid)],
            "rateio": "VALOR_POR_VAN", f"parte_{movel.van1.uuid}": "600", f"parte_{movel.van2.uuid}": "300"}
    html = client.post(url, post).content.decode()
    assert "data-erro-partes" in html and "As vans somam R$ 900,00" in html
    assert 'value="300"' in html  # o formulário volta preenchido

    resposta = client.post(url, {**post, f"parte_{movel.van2.uuid}": "400"})
    assert resposta.status_code == 302
    custo = CustoFornecedor.objects.get()
    assert partes_do_trecho(custo.trechos.get()) == {movel.van1.pk: 60000, movel.van2.pk: 40000}

    editar = client.get(reverse("custo_editar", args=[custo.uuid]), {"unidade": movel.f.uuid, "mes": "2026-09"})
    html = editar.content.decode()
    assert "data-partes-do-mensal" in html and 'value="600"' in html


@pytest.mark.django_db
def test_tela_lanca_todas_as_vans_ativas(client, movel):
    client.force_login(movel.membro_dono_a.user)
    url = reverse("custo_novo") + f"?unidade={movel.f.uuid}"
    post = {"descricao": "Seguro", "valor": "900", "frequencia": "MENSAL", "mes": "2026-09", "onde": "EMPRESA",
            "dividir": "sim", "quem": "todas", "rateio": "IGUAL"}
    assert client.post(url, post).status_code == 302
    custo = CustoFornecedor.objects.get()
    assert custo.todas_as_vans and not custo.divisao.exists()
