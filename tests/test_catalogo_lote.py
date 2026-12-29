"""T-019 — o cadastro em lote guardado e o "O que atendo" (`catalogo-servicos.md` §5.6,
§5.7; `docs/arch/modelagem-dados.md` §3.8.3; `catalogo.html` G1–G3, G9, G11–G14).

O gerador puro (`gerar_matriz`, `regerar_matriz`) tem os testes dele em
`test_catalogo.py`; aqui fica o que grava: o lote que o dono digitou, a marca
"ajustado à mão", a célula bloqueada que não se edita, e a área que sai sem mexer
na reserva já marcada.
"""

import datetime

import pytest

from agendamentos.models import STATUS_ATIVOS, Agendamento
from catalogo.models import ItemCatalogo, LoteEspecie, LoteServico, PrecoServico, Servico
from catalogo.services import (
    BLOQUEADA,
    AcrescimoPelagem,
    CelulaNaoEditavel,
    LoteInvalido,
    PrecoETempo,
    ServicoDoLote,
    ajustar_celula,
    lote_da_tela,
    salvar_lote,
    tabela_completa,
)
from fornecedores.models import AtendimentoRegiao, Fornecedor, PoliticaCondicao, Profissional
from fornecedores.services import (
    CIDADE_INTEIRA,
    AreaIncompleta,
    TaxiDogDeclarado,
    area_declarada,
    criar_politicas_condicao_padrao,
    salvar_condicoes,
    salvar_onde_atende,
    salvar_taxi_dog,
)
from nucleo.tempo import instante_local
from pets.models import Especie, Pelagem, Porte
from regioes.models import Regiao
from tests.apoio_agenda import criar_agendamento

COBRO = PrecoServico.Modo.COBRADO
INCLUSO = PrecoServico.Modo.INCLUSO
NAO_FACO = PrecoServico.Modo.NAO_OFERECE

BANHO = {
    Porte.MINI: PrecoETempo(5000, 40),
    Porte.PEQUENO: PrecoETempo(6000, 50),
    Porte.MEDIO: PrecoETempo(8000, 60),
    Porte.GRANDE: PrecoETempo(10000, 80),
    Porte.GIGANTE: PrecoETempo(14000, 100),
}
ACRESCIMOS = {
    Pelagem.CURTO: AcrescimoPelagem(0, 0),
    Pelagem.DUPLO: AcrescimoPelagem(20, 2000),
    Pelagem.LONGO: AcrescimoPelagem(15, 1500),
    Pelagem.ENCARACOLADO: AcrescimoPelagem(20, 2000),
    Pelagem.DURO: AcrescimoPelagem(15, 1500),
}


def _servico(slug):
    return Servico.objects.get(slug=slug)


def _salvar(fornecedor, linhas, *, cobra=True, recalcular=False, acrescimos=ACRESCIMOS):
    return salvar_lote(fornecedor, Especie.CAO, cobra, acrescimos, linhas, recalcular_ajustadas=recalcular)


def _celula(fornecedor, slug, porte, pelagem):
    return PrecoServico.objects.get(
        item_catalogo__fornecedor=fornecedor, item_catalogo__servico__slug=slug, especie="CAO", porte=porte, pelagem=pelagem
    )


@pytest.fixture
def loja(duas_empresas):
    return duas_empresas.fornecedor_a_fixo


# ─── O lote gravado e a tabela gerada (G1 → G2) ───


@pytest.mark.django_db
def test_salvar_lote_gera_a_tabela_e_a_tela_reabre_com_o_que_o_dono_digitou(loja):
    mantidas = _salvar(loja, [ServicoDoLote(_servico("banho"), COBRO, BANHO)])

    assert mantidas == 0
    assert PrecoServico.objects.filter(item_catalogo__fornecedor=loja).count() == 25
    mini_duplo = _celula(loja, "banho", "MINI", "DUPLO")
    assert (mini_duplo.preco_centavos, mini_duplo.duracao_minutos, mini_duplo.ajustado_a_mao) == (7000, 60, False)

    tela = lote_da_tela(loja, Especie.CAO)
    assert tela.cobra_por_pelagem is True
    assert tela.acrescimos[Pelagem.DUPLO] == AcrescimoPelagem(20, 2000)
    banho = next(linha for linha in tela.linhas if linha.servico.slug == "banho")
    assert banho.modo == COBRO
    assert banho.por_porte[Porte.GIGANTE] == PrecoETempo(14000, 100)
    tosa = next(linha for linha in tela.linhas if linha.servico.slug == "tosa-tesoura")
    assert (tosa.modo, tosa.por_porte) == (NAO_FACO, {})


@pytest.mark.django_db
def test_sem_cobro_a_mais_a_pelagem_soma_so_o_tempo_na_tabela_gravada(loja):
    _salvar(loja, [ServicoDoLote(_servico("banho"), COBRO, BANHO)], cobra=False)

    mini_duplo = _celula(loja, "banho", "MINI", "DUPLO")
    assert (mini_duplo.preco_centavos, mini_duplo.duracao_minutos) == (5000, 60)


# ─── Gerar de novo mantém o ajuste à mão (G11) ───


@pytest.mark.django_db
def test_gerar_ajustar_uma_celula_e_gerar_de_novo_mantem_o_ajuste_e_avisa(loja):
    _salvar(loja, [ServicoDoLote(_servico("banho"), COBRO, BANHO)])
    ajustar_celula(loja, _celula(loja, "banho", "GIGANTE", "DUPLO").uuid, 16000, 120)

    novo = {**BANHO, Porte.GIGANTE: PrecoETempo(15000, 110)}
    mantidas = _salvar(loja, [ServicoDoLote(_servico("banho"), COBRO, novo)])

    assert mantidas == 1
    ajustada = _celula(loja, "banho", "GIGANTE", "DUPLO")
    assert (ajustada.preco_centavos, ajustada.duracao_minutos, ajustada.ajustado_a_mao) == (16000, 120, True)
    vizinha = _celula(loja, "banho", "GIGANTE", "LONGO")
    assert (vizinha.preco_centavos, vizinha.duracao_minutos, vizinha.ajustado_a_mao) == (16500, 125, False)


@pytest.mark.django_db
def test_recalcular_esses_tambem_sobrescreve_e_tira_a_marca(loja):
    _salvar(loja, [ServicoDoLote(_servico("banho"), COBRO, BANHO)])
    ajustar_celula(loja, _celula(loja, "banho", "GIGANTE", "DUPLO").uuid, 16500, 120)

    mantidas = _salvar(loja, [ServicoDoLote(_servico("banho"), COBRO, BANHO)], recalcular=True)

    assert mantidas == 0
    celula = _celula(loja, "banho", "GIGANTE", "DUPLO")
    assert (celula.preco_centavos, celula.duracao_minutos, celula.ajustado_a_mao) == (16000, 120, False)


@pytest.mark.django_db
def test_nao_faco_desliga_ate_a_celula_ajustada_e_preserva_o_preco(loja):
    _salvar(loja, [ServicoDoLote(_servico("banho"), COBRO, BANHO)])
    ajustar_celula(loja, _celula(loja, "banho", "MINI", "CURTO").uuid, 5200, 40)

    _salvar(loja, [ServicoDoLote(_servico("banho"), NAO_FACO, BANHO)])

    celulas = PrecoServico.objects.filter(item_catalogo__fornecedor=loja)
    assert set(celulas.values_list("modo", flat=True)) == {NAO_FACO}
    assert _celula(loja, "banho", "MINI", "CURTO").preco_centavos == 5200


@pytest.mark.django_db
def test_nao_faco_em_servico_nunca_configurado_nao_cria_nada(loja):
    _salvar(loja, [ServicoDoLote(_servico("hidratacao"), NAO_FACO, {})])

    assert not ItemCatalogo.objects.filter(fornecedor=loja, servico__slug="hidratacao").exists()
    assert not LoteServico.objects.filter(item_catalogo__fornecedor=loja).exists()


@pytest.mark.django_db
def test_porte_que_sai_do_lote_deixa_de_ser_oferecido_sem_perder_o_preco(loja):
    _salvar(loja, [ServicoDoLote(_servico("banho"), COBRO, BANHO)])
    sem_gigante = {porte: valor for porte, valor in BANHO.items() if porte != Porte.GIGANTE}

    _salvar(loja, [ServicoDoLote(_servico("banho"), COBRO, sem_gigante)])

    gigante = PrecoServico.objects.filter(item_catalogo__fornecedor=loja, porte="GIGANTE")
    assert gigante.count() == 5
    assert set(gigante.values_list("modo", flat=True)) == {NAO_FACO}
    assert _celula(loja, "banho", "GIGANTE", "CURTO").preco_centavos == 14000


@pytest.mark.django_db
def test_incluso_no_banho_ancora_no_banho_do_proprio_pet_shop(loja):
    unhas = {Porte.MINI: PrecoETempo(2000, 10)}

    _salvar(loja, [ServicoDoLote(_servico("corte-unhas"), INCLUSO, unhas), ServicoDoLote(_servico("banho"), COBRO, BANHO)])

    item = ItemCatalogo.objects.get(fornecedor=loja, servico__slug="corte-unhas")
    assert item.incluido_em.slug == "banho"
    assert _celula(loja, "corte-unhas", "MINI", "CURTO").modo == INCLUSO


@pytest.mark.django_db
def test_incluso_no_banho_sem_banho_e_recusado_e_nada_e_gravado(loja):
    with pytest.raises(LoteInvalido):
        _salvar(
            loja,
            [
                ServicoDoLote(_servico("tosa-higienica"), COBRO, {Porte.MINI: PrecoETempo(2500, 15)}),
                ServicoDoLote(_servico("corte-unhas"), INCLUSO, {Porte.MINI: PrecoETempo(2000, 10)}),
            ],
        )

    assert not PrecoServico.objects.filter(item_catalogo__fornecedor=loja).exists()
    assert not LoteEspecie.objects.filter(fornecedor=loja).exists()


@pytest.mark.django_db
def test_cobro_sem_nenhum_porte_e_recusado(loja):
    with pytest.raises(LoteInvalido):
        _salvar(loja, [ServicoDoLote(_servico("banho"), COBRO, {})])


# ─── A "Tabela completa": o bloqueio não é editável (G2) ───


@pytest.mark.django_db
def test_bloqueio_da_plataforma_aparece_como_bloqueado_e_nao_e_editavel(loja):
    tosa = {Porte.MINI: PrecoETempo(7000, 50)}
    _salvar(loja, [ServicoDoLote(_servico("tosa-maquina"), COBRO, tosa)])
    # Uma célula bloqueada herdada (gravada antes do bloqueio): nem assim se edita.
    item = ItemCatalogo.objects.get(fornecedor=loja, servico__slug="tosa-maquina")
    herdada = PrecoServico.objects.create(
        item_catalogo=item, especie="CAO", porte="MINI", pelagem="CURTO", modo=COBRO, preco_centavos=7000, duracao_minutos=50
    )

    with pytest.raises(CelulaNaoEditavel):
        ajustar_celula(loja, herdada.uuid, 9000, 60)

    tabela = next(t for t in tabela_completa(loja, Especie.CAO) if t.servico.slug == "tosa-maquina")
    linhas = dict(tabela.linhas)
    assert linhas[Pelagem.CURTO] == [BLOQUEADA] * 5
    assert linhas[Pelagem.LONGO][0].preco_centavos == 8500
    herdada.refresh_from_db()
    assert (herdada.preco_centavos, herdada.ajustado_a_mao) == (7000, False)


@pytest.mark.django_db
def test_ajustar_celula_de_outro_pet_shop_nao_existe(duas_empresas):
    _salvar(duas_empresas.fornecedor_b_fixo, [ServicoDoLote(_servico("banho"), COBRO, BANHO)])
    alheia = _celula(duas_empresas.fornecedor_b_fixo, "banho", "MINI", "CURTO")

    with pytest.raises(PrecoServico.DoesNotExist):
        ajustar_celula(duas_empresas.fornecedor_a_fixo, alheia.uuid, 1000, 10)


@pytest.mark.django_db
@pytest.mark.parametrize("preco,duracao", [(0, 40), (5000, 0)])
def test_ajustar_celula_recusa_zero(loja, preco, duracao):
    _salvar(loja, [ServicoDoLote(_servico("banho"), COBRO, BANHO)])

    with pytest.raises(LoteInvalido):
        ajustar_celula(loja, _celula(loja, "banho", "MINI", "CURTO").uuid, preco, duracao)


# ─── "Onde atende" do Pet Móvel (G12–G14) ───


@pytest.fixture
def mapa(duas_empresas):
    cidade = duas_empresas.regiao
    outra = Regiao.objects.create(nome="Outra Cidade", uf="SP", tipo=Regiao.Tipo.CIDADE)

    def bairro(nome, pai=cidade):
        return Regiao.objects.create(nome=nome, uf="SP", tipo=Regiao.Tipo.BAIRRO, pai=pai)

    return {
        "cidade": cidade,
        "outra": outra,
        "gilda": bairro("Vila Gilda"),
        "bastos": bairro("Vila Bastos"),
        "centro_outra": bairro("Centro", outra),
    }


@pytest.mark.django_db
def test_onde_atende_grava_cidade_inteira_e_so_alguns_bairros(duas_empresas, mapa):
    movel = duas_empresas.fornecedor_a_movel

    salvar_onde_atende(movel, {mapa["cidade"].pk: {mapa["gilda"].pk, mapa["bastos"].pk}, mapa["outra"].pk: CIDADE_INTEIRA})

    assert area_declarada(movel, AtendimentoRegiao.Tipo.ATENDIMENTO_MOVEL) == {
        mapa["cidade"].pk: frozenset({mapa["gilda"].pk, mapa["bastos"].pk}),
        mapa["outra"].pk: CIDADE_INTEIRA,
    }


@pytest.mark.django_db
def test_onde_atende_com_falta_nao_grava_e_diz_o_que_falta_por_cidade(duas_empresas, mapa):
    movel = duas_empresas.fornecedor_a_movel

    with pytest.raises(AreaIncompleta) as erro:
        salvar_onde_atende(movel, {mapa["cidade"].pk: None, mapa["outra"].pk: set()})

    assert erro.value.faltas == [
        "Falta dizer se a van atende Cidade Teste inteira ou só alguns bairros.",
        "Falta escolher os bairros de Outra Cidade.",
    ]
    assert area_declarada(movel, AtendimentoRegiao.Tipo.ATENDIMENTO_MOVEL) == {mapa["cidade"].pk: CIDADE_INTEIRA}


@pytest.mark.django_db
def test_onde_atende_so_no_pet_movel(duas_empresas, mapa):
    from fornecedores.services import TipoFornecedorInvalido

    with pytest.raises(TipoFornecedorInvalido):
        salvar_onde_atende(duas_empresas.fornecedor_a_fixo, {mapa["cidade"].pk: CIDADE_INTEIRA})


@pytest.mark.django_db
def test_tirar_um_bairro_nao_altera_a_reserva_marcada_nele_e_avisa(agenda, mapa, relogio):
    """Pendência 29: tirar o bairro vale para as reservas novas. A já marcada em
    Vila Gilda continua com o endereço e o horário, e o aviso diz quantas e onde."""
    movel = agenda.fornecedor_a_movel
    reserva = agenda.reserva_a_movel
    reserva.endereco_cep = "09000000"
    reserva.endereco_logradouro = "Rua do Tutor"
    reserva.endereco_numero = "10"
    reserva.endereco_complemento = ""
    reserva.endereco_bairro_texto = "Vila Gilda"
    reserva.endereco_regiao = mapa["gilda"]
    reserva.save()
    inicio = instante_local(datetime.date(2026, 9, 21), datetime.time(11))
    agendamento = criar_agendamento(
        agenda, inicio, inicio + datetime.timedelta(hours=1), van=agenda.van_a, parada_movel=agenda.parada_a, reserva=reserva
    )

    antes = (agendamento.status, agendamento.inicio, agendamento.fim)

    continuam = salvar_onde_atende(movel, {mapa["cidade"].pk: {mapa["bastos"].pk}})

    assert [(c.lugar, c.quantas) for c in continuam] == [("Vila Gilda", 1)]
    agendamento = Agendamento.objects.get(pk=agendamento.pk)
    reserva.refresh_from_db()
    assert (agendamento.status, agendamento.inicio, agendamento.fim) == antes
    assert agendamento.status in STATUS_ATIVOS
    assert reserva.endereco_regiao_id == mapa["gilda"].pk


@pytest.mark.django_db
def test_reserva_que_ja_passou_nao_entra_no_aviso(agenda, mapa, relogio):
    reserva = agenda.reserva_a_movel
    reserva.endereco_cep = "09000000"
    reserva.endereco_logradouro = "Rua do Tutor"
    reserva.endereco_numero = "10"
    reserva.endereco_complemento = ""
    reserva.endereco_bairro_texto = "Vila Gilda"
    reserva.endereco_regiao = mapa["gilda"]
    reserva.save()
    parada_antiga = agenda.parada_a
    parada_antiga.data = datetime.date(2026, 9, 10)
    parada_antiga.save()
    inicio = instante_local(datetime.date(2026, 9, 10), datetime.time(11))
    criar_agendamento(
        agenda, inicio, inicio + datetime.timedelta(hours=1), van=agenda.van_a, parada_movel=parada_antiga, reserva=reserva
    )

    assert salvar_onde_atende(agenda.fornecedor_a_movel, {mapa["cidade"].pk: {mapa["bastos"].pk}}) == []


# ─── Taxi dog e condições (G3) ───


@pytest.mark.django_db
def test_taxi_dog_com_taxa_grava_preco_bairros_teto_e_deslocamento(duas_empresas, mapa):
    loja = duas_empresas.fornecedor_a_fixo
    Profissional.objects.create(fornecedor=loja, nome="Jorge", dirige=True)

    salvar_taxi_dog(
        loja,
        TaxiDogDeclarado(
            modo=Fornecedor.TaxiDogModo.COM_TAXA,
            preco_centavos=2000,
            deslocamento_medio_minutos=20,
            teto_tempo_fora_minutos=240,
            bairros={mapa["cidade"].pk: {mapa["gilda"].pk}},
        ),
    )

    loja.refresh_from_db()
    assert (loja.taxi_dog_modo, loja.taxi_dog_preco_centavos, loja.deslocamento_medio_minutos, loja.teto_tempo_fora_minutos) == (
        "COM_TAXA",
        2000,
        20,
        240,
    )
    assert area_declarada(loja, AtendimentoRegiao.Tipo.TAXI_DOG) == {mapa["cidade"].pk: frozenset({mapa["gilda"].pk})}


@pytest.mark.django_db
def test_taxi_dog_que_oferece_sem_bairro_nem_preco_e_falta(duas_empresas, mapa):
    with pytest.raises(AreaIncompleta) as erro:
        salvar_taxi_dog(
            duas_empresas.fornecedor_a_fixo,
            TaxiDogDeclarado(Fornecedor.TaxiDogModo.COM_TAXA, None, 20, 240, {mapa["cidade"].pk: set()}),
        )

    assert erro.value.faltas == ["Falta o preço do taxi dog.", "Falta escolher os bairros de Cidade Teste."]


@pytest.mark.django_db
def test_nao_ofereco_desliga_e_guarda_os_bairros(duas_empresas, mapa):
    loja = duas_empresas.fornecedor_a_fixo
    Profissional.objects.create(fornecedor=loja, nome="Jorge", dirige=True)
    salvar_taxi_dog(loja, TaxiDogDeclarado("INCLUSO", None, 20, 240, {mapa["cidade"].pk: {mapa["gilda"].pk}}))

    salvar_taxi_dog(loja, TaxiDogDeclarado("NAO_OFERECE", None, None, None, {}))

    loja.refresh_from_db()
    assert (loja.taxi_dog_modo, loja.taxi_dog_preco_centavos) == ("NAO_OFERECE", None)
    assert area_declarada(loja, AtendimentoRegiao.Tipo.TAXI_DOG) == {mapa["cidade"].pk: frozenset({mapa["gilda"].pk})}


@pytest.mark.django_db
@pytest.mark.parametrize("modo", ["COM_TAXA", "INCLUSO"])
def test_oferecer_taxi_dog_sem_ninguem_que_dirige_e_recusado(duas_empresas, mapa, modo):
    """G134/G144 (f) — Thábata, 14/12/2026: o Pet Shop com taxi dog cadastra quem
    dirige. Quem atende não conta; quem dirige e está inativo também não."""
    loja = duas_empresas.fornecedor_a_fixo
    Profissional.objects.create(fornecedor=loja, nome="Ana", atende=True)
    Profissional.objects.create(fornecedor=loja, nome="Zé", dirige=True, ativo=False)
    preco = 2000 if modo == "COM_TAXA" else None
    with pytest.raises(AreaIncompleta) as erro:
        salvar_taxi_dog(loja, TaxiDogDeclarado(modo, preco, 20, 240, {mapa["cidade"].pk: {mapa["gilda"].pk}}))
    assert erro.value.faltas == ["Falta quem dirige o taxi dog: cadastre a pessoa na equipe."]
    loja.refresh_from_db()
    assert loja.taxi_dog_modo == "NAO_OFERECE"


@pytest.mark.django_db
def test_nao_oferecer_taxi_dog_nao_pede_quem_dirige(duas_empresas):
    loja = duas_empresas.fornecedor_a_fixo
    salvar_taxi_dog(loja, TaxiDogDeclarado("NAO_OFERECE", None, None, None, {}))
    loja.refresh_from_db()
    assert loja.taxi_dog_modo == "NAO_OFERECE"


@pytest.mark.django_db
def test_condicoes_atende_e_minutos_a_mais(duas_empresas):
    loja = duas_empresas.fornecedor_a_fixo
    if not PoliticaCondicao.objects.filter(fornecedor=loja).exists():
        criar_politicas_condicao_padrao(loja)

    salvar_condicoes(loja, {"AGRESSIVO": (True, 30), "IDOSO": (False, 15)})

    politicas = {p.condicao.slug: (p.atende, p.acrescimo_minutos) for p in PoliticaCondicao.objects.filter(fornecedor=loja)}
    assert politicas["AGRESSIVO"] == (True, 30)
    assert politicas["IDOSO"] == (False, 0)


@pytest.mark.django_db
def test_incluso_com_o_banho_em_nao_faco_e_recusado(loja):
    _salvar(loja, [ServicoDoLote(_servico("banho"), COBRO, BANHO)])

    with pytest.raises(LoteInvalido):
        _salvar(
            loja,
            [
                ServicoDoLote(_servico("banho"), NAO_FACO, BANHO),
                ServicoDoLote(_servico("corte-unhas"), INCLUSO, {Porte.MINI: PrecoETempo(2000, 10)}),
            ],
        )

    assert _celula(loja, "banho", "MINI", "CURTO").modo == COBRO


# ─── Minutos que não cabem na coluna (G124 (b)) ───


def test_lote_com_minutos_demais_e_recusado_e_nada_e_gravado(loja):
    linha = ServicoDoLote(_servico("banho"), COBRO, {Porte.MINI: PrecoETempo(5000, 40000)})

    with pytest.raises(LoteInvalido, match="Banho, Mini, tempo: o tempo cabe em até 32767 minutos"):
        _salvar(loja, [linha], acrescimos={})

    assert not PrecoServico.objects.filter(item_catalogo__fornecedor=loja).exists()


def test_lote_confere_o_acrescimo_da_pelagem_a_soma_e_a_linha_em_nao_faco(loja):
    banho = _servico("banho")
    no_limite = {Porte.MINI: PrecoETempo(5000, 32767)}

    with pytest.raises(LoteInvalido, match="Longo, tempo a mais"):
        _salvar(loja, [], acrescimos={Pelagem.LONGO: AcrescimoPelagem(minutos=32768)})
    with pytest.raises(LoteInvalido, match="somado ao tempo a mais da pelagem"):
        _salvar(loja, [ServicoDoLote(banho, COBRO, no_limite)], acrescimos={Pelagem.LONGO: AcrescimoPelagem(minutos=1)})
    with pytest.raises(LoteInvalido):
        _salvar(
            loja,
            [ServicoDoLote(banho, NAO_FACO, {Porte.MINI: PrecoETempo(5000, 32768)})],
            acrescimos={},
        )

    _salvar(loja, [ServicoDoLote(banho, COBRO, no_limite)], acrescimos={})
    assert _celula(loja, "banho", "MINI", "CURTO").duracao_minutos == 32767


def test_ajuste_a_mao_com_minutos_demais_e_recusado(loja):
    _salvar(loja, [ServicoDoLote(_servico("banho"), COBRO, {Porte.MINI: PrecoETempo(5000, 40)})], acrescimos={})
    celula = _celula(loja, "banho", "MINI", "CURTO")

    with pytest.raises(LoteInvalido, match="Tempo: o tempo cabe"):
        ajustar_celula(loja, celula.uuid, 5000, 32768)

    celula.refresh_from_db()
    assert celula.duracao_minutos == 40
