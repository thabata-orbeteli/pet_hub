"""T-042 — todo modelo com dono tem o caso *"a empresa A não lê a B"* (§16.1).

`docs/arch/seguranca-lgpd.md` §16.1: *"Para cada modelo com dono, um caso automatizado
provando que a empresa A não lê a empresa B"* — escrito antes de existir o segundo
fornecedor de verdade. Os testes de cada etapa já provavam modelo a modelo; este junta
todos num parametrizado e **falha quando nasce modelo novo sem caso**:

- `test_todo_modelo_com_dono_tem_caso` — os modelos cujo manager é `QuerySetComDono` são
  exatamente os de `FABRICAS`;
- `test_todo_modelo_que_chega_a_uma_empresa_tem_escopo` — o modelo que alcança um
  `Fornecedor` ou uma `Empresa` pelas FKs e não tem o manager (como a `MensagemEnviada`,
  a `ParadaTaxiDog` e a `TentativaContato` nasceram, A77 e A82) falha aqui, salvo a lista
  curta de `SEM_ESCOPO_DE_PROPOSITO`, cada um com o motivo.
"""

import datetime
from types import SimpleNamespace

import pytest
from django.apps import apps

from agendamentos.models import (
    AgendamentoEvento,
    AtorTipo,
    Avaliacao,
    Bloqueio,
    BuscaNaoRealizada,
    ContestacaoNaoComparecimento,
    DevolucaoPix,
    EquipeVan,
    FechamentoAgenda,
    ItemAgendamento,
    MotivoCancelamento,
    MotivoDevolucao,
    Origem,
    PadraoParadaMovel,
    PadraoParadaMovelVan,
    ParadaMovel,
    ParadaMovelVan,
    ParadaTaxiDog,
    PedidoRemarcacao,
    RegraDisponibilidade,
    Reserva,
    ReservaFechada,
    StatusAgendamento,
    TentativaContato,
    TipoEvento,
    TransitoPesado,
    ViagemTaxiDog,
)
from agendamentos.models.fechamento import Desfecho
from catalogo.models import ItemCatalogo, LoteEspecie, LotePelagem, LotePorte, LoteServico, PrecoServico, Servico
from financeiro.models import CustoFornecedor, CustoVan, ParteDoTrecho, TrechoCusto
from fornecedores.models import AcaoAdministrativa, Empresa, Fornecedor, PoliticaCondicao, Profissional
from notificacoes.models import MensagemEnviada, StatusEntrega, TipoMensagem
from nucleo.managers import QuerySetComDono
from nucleo.tempo import instante_local
from tests.apoio_agenda import criar_agendamento

DIA = datetime.date(2026, 9, 21)

# Alcança um `Fornecedor` ou uma `Empresa` pelas FKs, mas não é dado de fornecedor que
# uma tela consulte por `.para(membro)` — cada um com o motivo.
SEM_ESCOPO_DE_PROPOSITO = {
    "fornecedores.Empresa": "é o próprio dono: o `Membro` aponta para ela",
    "contas.AceiteDocumento": (
        "prova do aceite dos termos (T-079): nenhuma tela de fornecedor lista aceites; só o "
        "serviço consulta, pelo usuário logado e as empresas em que ele é DONO"
    ),
}


def _local(hora, dia=DIA):
    return instante_local(dia, datetime.time(hora))


def _lado(agenda, x):
    """Uma linha de cada modelo com dono na empresa `x` ("a" ou "b"), em cadeia."""
    d = SimpleNamespace(**{k[:-2] if k.endswith(f"_{x}") else k: v for k, v in vars(agenda).items() if k.endswith(f"_{x}")})
    fixo = getattr(agenda, f"fornecedor_{x}_fixo")
    movel = getattr(agenda, f"fornecedor_{x}_movel")
    dono = getattr(agenda, f"membro_dono_{x}")
    hora = 9 if x == "a" else 14
    o = {}
    o["contas.Membro"] = dono
    o["fornecedores.Fornecedor"] = fixo
    o["fornecedores.Van"] = d.van
    o["fornecedores.Veiculo"] = d.veiculo
    o["fornecedores.Profissional"] = d.profissional
    o["fornecedores.AtendimentoRegiao"] = d.atendimento
    # Nasce com o fornecedor, uma por condição (`Fornecedor.save()`).
    o["fornecedores.PoliticaCondicao"] = PoliticaCondicao.objects.filter(fornecedor=fixo).order_by("id").first()
    o["fornecedores.AcaoAdministrativa"] = AcaoAdministrativa.objects.create(
        ator=dono.user, acao=AcaoAdministrativa.Acao.APROVAR, fornecedor=fixo, motivo=""
    )

    servico, _ = Servico.objects.get_or_create(slug="isolamento", defaults={"nome": "Isolamento", "ordem": 998})
    item = ItemCatalogo.objects.create(fornecedor=fixo, servico=servico)
    o["catalogo.ItemCatalogo"] = item
    o["catalogo.PrecoServico"] = PrecoServico.objects.create(
        item_catalogo=item,
        especie="CAO",
        porte="MINI",
        pelagem="CURTO",
        modo=PrecoServico.Modo.COBRADO,
        preco_centavos=5000,
        duracao_minutos=30,
    )
    lote = LoteEspecie.objects.create(fornecedor=fixo, especie="CAO")
    o["catalogo.LoteEspecie"] = lote
    o["catalogo.LotePelagem"] = LotePelagem.objects.create(lote=lote, pelagem="LONGO")
    lote_servico = LoteServico.objects.create(item_catalogo=item, especie="CAO", modo=PrecoServico.Modo.COBRADO)
    o["catalogo.LoteServico"] = lote_servico
    o["catalogo.LotePorte"] = LotePorte.objects.create(lote=lote_servico, porte="MINI", preco_centavos=5000, duracao_minutos=30)

    o["agendamentos.RegraDisponibilidade"] = RegraDisponibilidade.objects.create(
        fornecedor=fixo, dia_semana=0, hora_inicio=datetime.time(9), hora_fim=datetime.time(12)
    )
    o["agendamentos.Bloqueio"] = Bloqueio.objects.create(
        fornecedor=fixo, inicio=_local(7, DIA + datetime.timedelta(days=7)), fim=_local(8, DIA + datetime.timedelta(days=7))
    )
    reserva = Reserva.objects.create(fornecedor=fixo, cliente=agenda.cliente)
    o["agendamentos.Reserva"] = reserva
    agendamento = criar_agendamento(
        agenda, _local(hora), _local(hora + 1), reserva=reserva, profissional=d.profissional, status=StatusAgendamento.CONCLUIDO
    )
    o["agendamentos.Agendamento"] = agendamento
    o["agendamentos.ItemAgendamento"] = ItemAgendamento.objects.create(
        agendamento=agendamento,
        servico=servico,
        nome=servico.nome,
        preco_centavos=5000,
        duracao_minutos=60,
        modo=PrecoServico.Modo.COBRADO,
    )
    o["agendamentos.AgendamentoEvento"] = AgendamentoEvento.objects.create(
        agendamento=agendamento,
        tipo=TipoEvento.TRANSICAO,
        de_status=StatusAgendamento.EM_ANDAMENTO,
        para_status=StatusAgendamento.CONCLUIDO,
        ator_tipo=AtorTipo.FORNECEDOR,
        origem=Origem.FORNECEDOR,
    )
    o["agendamentos.Avaliacao"] = Avaliacao.objects.create(agendamento=agendamento, nota=5)
    o["agendamentos.ContestacaoNaoComparecimento"] = ContestacaoNaoComparecimento.objects.create(
        agendamento=agendamento, texto="Eu estava lá."
    )
    # T-073 — o "Devolvi o Pix" (a contestação acima, aceita): o Pix congelado é o teto.
    Reserva.objects.filter(pk=reserva.pk).update(pix_confirmado_centavos=100)
    o["agendamentos.DevolucaoPix"] = DevolucaoPix.objects.create(
        reserva=reserva, pix_de=reserva, motivo=MotivoDevolucao.CONTESTACAO_ACEITA,
        contestacao=o["agendamentos.ContestacaoNaoComparecimento"], valor_centavos=1, valor_calculado_centavos=1,
        devolvido_por=dono.user,
    )
    fechamento = FechamentoAgenda.objects.create(
        fornecedor=fixo,
        inicio=_local(10, DIA + datetime.timedelta(days=8)),
        fim=_local(12, DIA + datetime.timedelta(days=8)),
        dia_todo=False,
        motivo=MotivoCancelamento.SAUDE,
        feito_por=dono.user,
        remarcar_ate=_local(12, DIA + datetime.timedelta(days=30)),
        devolucao_horas=24,
    )
    o["agendamentos.FechamentoAgenda"] = fechamento
    o["agendamentos.ReservaFechada"] = ReservaFechada.objects.create(
        fechamento=fechamento, reserva=reserva, pago=False, valor_centavos=0, desfecho=Desfecho.SEM_PIX
    )
    o["agendamentos.TransitoPesado"] = TransitoPesado.objects.create(van=d.van, data=DIA, ligado_por=dono.user)
    da_van = Profissional.objects.create(fornecedor=movel, nome=f"Equipe {x}", atende=True, dirige=True)
    o["agendamentos.EquipeVan"] = EquipeVan.objects.create(
        van=d.van, data=DIA, motorista=da_van, atende=da_van, registrada_por=dono.user
    )
    padrao = PadraoParadaMovel.objects.create(
        fornecedor=movel, regiao=agenda.regiao, dia_semana=0, horario_inicio=datetime.time(hora), vagas=1
    )
    o["agendamentos.PadraoParadaMovel"] = padrao
    o["agendamentos.PadraoParadaMovelVan"] = PadraoParadaMovelVan.objects.create(padrao=padrao, van=d.van)
    parada = ParadaMovel.objects.create(
        fornecedor=movel, regiao=agenda.regiao, data=DIA + datetime.timedelta(days=1), horario_inicio=datetime.time(hora), vagas=1
    )
    o["agendamentos.ParadaMovel"] = parada
    o["agendamentos.ParadaMovelVan"] = ParadaMovelVan.objects.create(parada=parada, van=d.van)
    o["agendamentos.PedidoRemarcacao"] = PedidoRemarcacao.objects.create(
        reserva=reserva,
        pedido_por=dono.user,
        alcance=PedidoRemarcacao.Alcance.PARA_SEMPRE,
        mudanca="não atende mais às segundas",
        inicio_atingido=agendamento.inicio,
    )
    motorista = Profissional.objects.create(fornecedor=fixo, nome=f"Motorista {x}", dirige=True)
    viagem = ViagemTaxiDog.objects.create(
        fornecedor=fixo,
        veiculo=d.veiculo,
        motorista=motorista,
        data=DIA,
        sentido="IDA",
        janela_inicio=_local(hora - 1),
        janela_fim=_local(hora),
    )
    o["agendamentos.ViagemTaxiDog"] = viagem
    parada_taxi = ParadaTaxiDog.objects.create(
        viagem=viagem, ordem=1, agendamento=agendamento, janela_inicio=_local(hora - 1), janela_fim=_local(hora)
    )
    o["agendamentos.ParadaTaxiDog"] = parada_taxi
    o["agendamentos.TentativaContato"] = TentativaContato.objects.create(parada=parada_taxi, ligou_em=_local(hora - 1))
    o["agendamentos.BuscaNaoRealizada"] = BuscaNaoRealizada.objects.create(
        reserva=reserva,
        viagem=viagem,
        marcada_por=dono.user,
        marcada_em=_local(hora),
        prazo_resposta=_local(hora + 2),
    )

    custo = CustoFornecedor.objects.create(
        fornecedor=movel,
        descricao="Combustível",
        frequencia=CustoFornecedor.Frequencia.MENSAL,
        destino=CustoFornecedor.Destino.EMPRESA,
        rateio=CustoFornecedor.Rateio.VALOR_POR_VAN,
    )
    o["financeiro.CustoFornecedor"] = custo
    trecho = TrechoCusto.objects.create(custo=custo, mes_inicio=datetime.date(2026, 9, 1), valor_centavos=1000)
    o["financeiro.TrechoCusto"] = trecho
    o["financeiro.CustoVan"] = CustoVan.objects.create(custo=custo, van=d.van)
    o["financeiro.ParteDoTrecho"] = ParteDoTrecho.objects.create(trecho=trecho, van=d.van, valor_centavos=1000)
    o["notificacoes.MensagemEnviada"] = MensagemEnviada.objects.create(
        reserva=reserva, tipo=TipoMensagem.M2, status_entrega=StatusEntrega.SIMULADA
    )
    return o


FABRICAS = (
    "contas.Membro",
    "fornecedores.Fornecedor",
    "fornecedores.Van",
    "fornecedores.Veiculo",
    "fornecedores.Profissional",
    "fornecedores.AtendimentoRegiao",
    "fornecedores.PoliticaCondicao",
    "fornecedores.AcaoAdministrativa",
    "catalogo.ItemCatalogo",
    "catalogo.PrecoServico",
    "catalogo.LoteEspecie",
    "catalogo.LotePelagem",
    "catalogo.LoteServico",
    "catalogo.LotePorte",
    "agendamentos.RegraDisponibilidade",
    "agendamentos.Bloqueio",
    "agendamentos.Reserva",
    "agendamentos.Agendamento",
    "agendamentos.ItemAgendamento",
    "agendamentos.AgendamentoEvento",
    "agendamentos.Avaliacao",
    "agendamentos.ContestacaoNaoComparecimento",
    "agendamentos.FechamentoAgenda",
    "agendamentos.ReservaFechada",
    "agendamentos.DevolucaoPix",
    "agendamentos.TransitoPesado",
    "agendamentos.EquipeVan",
    "agendamentos.PadraoParadaMovel",
    "agendamentos.PadraoParadaMovelVan",
    "agendamentos.ParadaMovel",
    "agendamentos.ParadaMovelVan",
    "agendamentos.PedidoRemarcacao",
    "agendamentos.ViagemTaxiDog",
    "agendamentos.ParadaTaxiDog",
    "agendamentos.TentativaContato",
    "agendamentos.BuscaNaoRealizada",
    "financeiro.CustoFornecedor",
    "financeiro.TrechoCusto",
    "financeiro.CustoVan",
    "financeiro.ParteDoTrecho",
    "notificacoes.MensagemEnviada",
)


def _com_escopo():
    return {
        modelo._meta.label
        for modelo in apps.get_models()
        if isinstance(modelo._default_manager.get_queryset(), QuerySetComDono)
    }


def test_todo_modelo_com_dono_tem_caso():
    """Modelo novo com `QuerySetComDono` e sem caso aqui: falta escrever o caso."""
    assert _com_escopo() == set(FABRICAS)


# Até 6 FKs: o caminho mais longo de hoje é 4 (`TentativaContato` → parada → viagem →
# fornecedor → empresa). Um modelo mais longe que isso escaparia — subir junto.
_PROFUNDIDADE = 6


def _caminho_ate_uma_empresa(modelo, visitados=()):
    if modelo in (Fornecedor, Empresa):
        return True
    if len(visitados) >= _PROFUNDIDADE:
        return False
    campos = (*modelo._meta.concrete_fields, *modelo._meta.many_to_many)
    return any(
        _caminho_ate_uma_empresa(campo.related_model, (*visitados, modelo))
        for campo in campos
        if campo.is_relation and campo.related_model is not None and campo.related_model not in visitados
    )


def test_todo_modelo_que_chega_a_uma_empresa_tem_escopo():
    """Modelo que alcança um `Fornecedor` ou uma `Empresa` pelas FKs é dado de
    fornecedor: sem o manager, a próxima tela esquece o escopo (§16.1)."""
    sem_escopo = {
        modelo._meta.label
        for modelo in apps.get_models()
        if modelo._meta.app_label not in ("admin", "auth", "contenttypes", "sessions")
        and _caminho_ate_uma_empresa(modelo)
        and not isinstance(modelo._default_manager.get_queryset(), QuerySetComDono)
    }
    assert sem_escopo == set(SEM_ESCOPO_DE_PROPOSITO)


@pytest.fixture
def mundo(agenda, relogio):
    return SimpleNamespace(agenda=agenda, a=_lado(agenda, "a"), b=_lado(agenda, "b"))


@pytest.mark.django_db
@pytest.mark.parametrize("rotulo", FABRICAS)
def test_a_empresa_a_nao_le_a_b(mundo, rotulo):
    modelo = apps.get_model(rotulo)
    linha_a, linha_b = mundo.a[rotulo], mundo.b[rotulo]

    visto_por_a = set(modelo.objects.para(mundo.agenda.membro_dono_a).values_list("pk", flat=True))
    visto_por_b = set(modelo.objects.para(mundo.agenda.membro_dono_b).values_list("pk", flat=True))

    assert linha_a.pk in visto_por_a and linha_b.pk not in visto_por_a
    assert linha_b.pk in visto_por_b and linha_a.pk not in visto_por_b


# Na empresa A, as linhas que `_lado` NÃO prende ao fixo: as do móvel e o `Membro`
# dono, que vale para todas as unidades (`fornecedor` nulo). Escrito à mão, de
# propósito: é a expectativa independente do `campo_fornecedor` de cada manager.
NAO_SAO_DO_FIXO = {
    "contas.Membro",
    "fornecedores.Van",
    "fornecedores.AtendimentoRegiao",
    "agendamentos.TransitoPesado",
    "agendamentos.EquipeVan",
    "agendamentos.PadraoParadaMovel",
    "agendamentos.PadraoParadaMovelVan",
    "agendamentos.ParadaMovel",
    "agendamentos.ParadaMovelVan",
    "financeiro.CustoFornecedor",
    "financeiro.TrechoCusto",
    "financeiro.CustoVan",
    "financeiro.ParteDoTrecho",
}


@pytest.mark.django_db
@pytest.mark.parametrize("rotulo", FABRICAS)
def test_o_operador_preso_ao_fixo_le_so_o_fixo(mundo, rotulo):
    """O segundo nível do §16.1: `Membro.fornecedor_id` preso a uma unidade vê a linha
    do fixo e não vê a do móvel da mesma empresa, nem nada da B."""
    modelo = apps.get_model(rotulo)

    visto = set(modelo.objects.para(mundo.agenda.membro_operador_a_fixo).values_list("pk", flat=True))

    assert mundo.b[rotulo].pk not in visto
    assert (mundo.a[rotulo].pk in visto) is (rotulo not in NAO_SAO_DO_FIXO)
