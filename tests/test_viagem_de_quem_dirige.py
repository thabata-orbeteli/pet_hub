"""T-094 — a viagem de quem atende e dirige nas telas (G134, G144 (c), (i)).

A regra é da T-091 e mora no banco (as exclusion constraints da viagem e o trigger
`motorista_sem_banho_no_horario`, `docs/arch/concorrencia-agenda.md` §10.2). Aqui
se prova a **oferta** das telas (§4.18):

- **Montagem do taxi dog** (`taxi-dog.html` X16–X19): a lista de quem está livre na
  janela é exatamente o que `criar_viagem` e `trocar_motorista_e_veiculo` aceitam;
  quem tem banho ou outra viagem fica em *"Ocupados"*, com o motivo. A lista que
  ficou velha continua recusada, com a frase do serviço e *"Nada mudou"* (nunca 500).
- **Agenda e fila do dia** (`agenda-do-dia.html` S6–S8, `fila-do-dia.html` F23,
  F24): a coluna de quem também dirige mostra *"No taxi dog"* na janela, e não
  *"Livre"*; o horário fechado só para a pessoa é *"Fechado"*; quem só dirige não
  ganha coluna.
- **Horários › Próximas semanas** (`vagas-e-horarios.html` P8, D6): o *"até {n}
  clientes nesse horário"* é o que a grade do tutor oferece na janela.

Os dados são do mock: o Rafael (`profissional_a2`) atende e dirige; a Amanda só
atende; o Jorge só dirige. O dia é 21/09/2026 (segunda).
"""

import dataclasses
import datetime

import pytest
from django.core.exceptions import ValidationError
from django.db import transaction
from django.urls import reverse

from agendamentos.models import DiaSemana, Reserva, SentidoViagem, StatusAgendamento, ViagemTaxiDog
from agendamentos.services.agenda_do_dia import agenda_do_dia
from agendamentos.services.disponibilidade import (
    MOTIVO_DO_PERIODO,
    criar_bloqueio,
    criar_regra_disponibilidade,
    horarios_livres_fixo,
)
from agendamentos.services.montagem_taxi_dog import quem_esta_livre
from agendamentos.services.taxi_dog import criar_viagem, trocar_motorista_e_veiculo
from agendamentos.services.vagas_e_horarios import proximas_semanas_fixo
from fornecedores.models import Profissional, Veiculo
from nucleo.tempo import instante_local
from tests.apoio_agenda import criar_agendamento

DIA = datetime.date(2026, 9, 21)  # segunda-feira


def as_(hora, minuto=0, dia=DIA):
    return instante_local(dia, datetime.time(hora, minuto))


@dataclasses.dataclass
class Cena:
    a: object
    f: object
    rafael: object
    amanda: object
    jorge: object
    fusca: object
    kombi: object
    banho_rafael: object
    ida_jorge: object

    @property
    def dono(self):
        return self.a.membro_dono_a


@pytest.fixture
def cena(agenda):
    """O Pet Shop A aberto das 9h às 18h na segunda. O Rafael tem banho das 13h às
    14h30; o Jorge dirige a ida das 13h30 às 13h40 no Fusca."""
    a = agenda
    f = a.fornecedor_a_fixo
    Profissional.objects.filter(pk=a.profissional_a2.pk).update(dirige=True)
    a.profissional_a2.refresh_from_db()
    criar_regra_disponibilidade(f, DiaSemana.SEGUNDA, datetime.time(9), datetime.time(18))
    jorge = Profissional.objects.create(fornecedor=f, nome="Jorge", dirige=True)
    kombi = Veiculo.objects.create(fornecedor=f, apelido="Kombi", placa="AAA2A22", capacidade_pets=4)
    banho = criar_agendamento(a, as_(13), as_(14, 30), profissional=a.profissional_a2)
    ida = viagem(f, a.veiculo_a, jorge, as_(13, 30), as_(13, 40))
    return Cena(a, f, a.profissional_a2, a.profissional_a, jorge, a.veiculo_a, kombi, banho, ida)


def viagem(fornecedor, veiculo, motorista, inicio, fim, sentido=SentidoViagem.IDA):
    return criar_viagem(
        fornecedor=fornecedor,
        veiculo=veiculo,
        motorista=motorista,
        data=DIA,
        sentido=sentido,
        janela_inicio=inicio,
        janela_fim=fim,
    )


def aceita(funcao):
    """Roda a porta numa transação desfeita no fim: `True` se ela aceitou."""
    try:
        with transaction.atomic():
            funcao()
            transaction.set_rollback(True)
    except ValidationError:
        return False
    return True


# ─── Montagem: a oferta é o que é aceito ───

JANELAS = [
    pytest.param((13, 30), (14, 0), id="banho-e-viagem-na-janela"),
    pytest.param((12, 30), (13, 0), id="borda-termina-quando-o-banho-comeca"),
    pytest.param((14, 30), (15, 0), id="borda-comeca-quando-o-banho-termina"),
    pytest.param((13, 40), (14, 0), id="borda-comeca-quando-a-viagem-termina"),
    pytest.param((13, 0), (13, 31), id="um-minuto-dentro-da-viagem"),
    pytest.param((8, 0), (9, 0), id="tudo-livre"),
]


@pytest.mark.django_db
@pytest.mark.parametrize(("de", "ate"), JANELAS)
def test_nova_viagem_oferece_so_quem_o_servico_aceita(cena, de, ate):
    inicio, fim = as_(*de), as_(*ate)
    livres = quem_esta_livre(cena.dono, cena.f, inicio, fim)
    veiculos = {v.apelido: v for v in Veiculo.objects.filter(fornecedor=cena.f)}
    motoristas = {p.nome: p for p in Profissional.objects.filter(fornecedor=cena.f, dirige=True)}
    # Todo par livre cria a viagem.
    for motorista in livres.motoristas:
        for veiculo in livres.veiculos:
            assert aceita(lambda: viagem(cena.f, veiculo, motorista, inicio, fim)), (motorista, veiculo)
    # Todo ocupado é recusado — com um par livre do outro lado, se houver; senão
    # com qualquer um: a recusa tem de vir dele.
    for ocupado in livres.motoristas_ocupados:
        for veiculo in livres.veiculos or list(veiculos.values()):
            assert not aceita(lambda: viagem(cena.f, veiculo, motoristas[ocupado.nome], inicio, fim)), ocupado
    for ocupado in livres.veiculos_ocupados:
        for motorista in livres.motoristas or list(motoristas.values()):
            assert not aceita(lambda: viagem(cena.f, veiculos[ocupado.nome], motorista, inicio, fim)), ocupado
    # Ninguém some: livre + ocupado = todos.
    assert {p.nome for p in livres.motoristas} | {o.nome for o in livres.motoristas_ocupados} == set(motoristas)
    assert {v.apelido for v in livres.veiculos} | {o.nome for o in livres.veiculos_ocupados} == set(veiculos)


@pytest.mark.django_db
def test_os_ocupados_dizem_o_motivo(cena):
    livres = quem_esta_livre(cena.dono, cena.f, as_(13, 30), as_(14))
    assert livres.motoristas == []
    assert {o.nome: o.motivo for o in livres.motoristas_ocupados} == {
        "Jorge": "dirige a ida das 13h30 às 13h40",
        "Rafael": "tem banho das 13h às 14h30",
    }
    assert [(o.nome, o.motivo) for o in livres.veiculos_ocupados] == [("Fusca A", "na ida das 13h30 às 13h40")]
    assert [v.apelido for v in livres.veiculos] == ["Kombi"]
    assert livres.algum_banho
    assert livres.falta == "Falta: um motorista livre na janela."


@pytest.mark.django_db
def test_sem_janela_as_listas_pedem_a_janela(cena):
    livres = quem_esta_livre(cena.dono, cena.f, None, None)
    assert livres.sem_janela == "Escolha o início e o fim para ver quem está livre."
    assert livres.motoristas == livres.veiculos == [] and livres.falta == ""
    invertida = quem_esta_livre(cena.dono, cena.f, as_(14), as_(13))
    assert invertida.sem_janela == "O fim da janela vem depois do início."


@pytest.mark.django_db
@pytest.mark.parametrize(("de", "ate"), JANELAS)
def test_trocar_oferece_so_quem_o_servico_aceita(cena, de, ate):
    """A viagem trocada é a da janela; ela mesma não ocupa (o motorista e o veículo
    atuais continuam escolhas)."""
    inicio, fim = as_(*de), as_(*ate)
    ViagemTaxiDog.objects.filter(pk=cena.ida_jorge.pk).delete()
    alvo = viagem(cena.f, cena.kombi, cena.jorge, inicio, fim)
    outra = viagem(cena.f, cena.fusca, _motorista(cena, "Pedro"), as_(13, 30), as_(13, 40))
    livres = quem_esta_livre(cena.dono, cena.f, alvo.janela_inicio, alvo.janela_fim, viagem=alvo)
    assert cena.jorge in livres.motoristas and cena.kombi in livres.veiculos
    for motorista in livres.motoristas:
        for veiculo in livres.veiculos:
            assert aceita(lambda: trocar_motorista_e_veiculo(alvo, motorista=motorista, veiculo=veiculo))
    pessoas = {p.nome: p for p in Profissional.objects.filter(fornecedor=cena.f, dirige=True)}
    for ocupado in livres.motoristas_ocupados:
        assert not aceita(lambda: trocar_motorista_e_veiculo(alvo, motorista=pessoas[ocupado.nome], veiculo=cena.kombi))
    for ocupado in livres.veiculos_ocupados:
        assert ocupado.nome == outra.veiculo.apelido
        assert not aceita(lambda: trocar_motorista_e_veiculo(alvo, motorista=cena.jorge, veiculo=cena.fusca))


def _motorista(cena, nome):
    return Profissional.objects.create(fornecedor=cena.f, nome=nome, dirige=True)


# ─── Montagem: a tela ───


def _montagem(client, cena, **params):
    query = "&".join(f"{k}={v}" for k, v in {"unidade": cena.f.uuid, "dia": DIA.isoformat(), **params}.items())
    return client.get(reverse("taxi_dog") + "?" + query).content.decode()


@pytest.mark.django_db
def test_tela_da_nova_viagem_mostra_ocupados_e_o_botao_desativado(cena, client):
    client.force_login(cena.dono.user)
    sem = _montagem(client, cena, nova=1)
    assert "Escolha o início e o fim para ver quem está livre." in sem
    assert "data-criar-desativado" in sem
    pagina = _montagem(client, cena, nova=1, inicio="13:30", fim="14:00")
    assert "Ocupados das 13h30 às 14h" in pagina
    assert "tem banho das 13h às 14h30" in pagina and "dirige a ida das 13h30 às 13h40" in pagina
    assert "Ninguém que dirige está livre das 13h30 às 14h." in pagina
    assert "Falta: um motorista livre na janela." in pagina
    assert "Para liberar quem tem banho, passe o banho para outra pessoa na agenda do dia." in pagina
    assert f'name="motorista" value="{cena.rafael.uuid}"' not in pagina
    livre = _montagem(client, cena, nova=1, inicio="15:00", fim="15:30")
    assert f'name="motorista" value="{cena.rafael.uuid}"' in livre and "data-criar>" in livre


@pytest.mark.django_db
def test_lista_velha_na_troca_vira_mensagem_e_nada_muda(cena, client):
    """X19 — a troca abriu com o Rafael livre; o banho dele entra antes do salvar."""
    volta = viagem(cena.f, cena.kombi, cena.jorge, as_(16, 20), as_(17), SentidoViagem.VOLTA)
    client.force_login(cena.dono.user)
    criar_agendamento(cena.a, as_(16), as_(17), profissional=cena.rafael, pet=_outro_pet(cena))
    resposta = client.post(
        reverse("taxi_dog_trocar", args=[volta.uuid]),
        {"unidade": cena.f.uuid, "veiculo": cena.kombi.uuid, "motorista": cena.rafael.uuid},
    )
    pagina = resposta.content.decode()
    assert resposta.status_code == 200
    assert "Rafael tem banho marcado das 16h às 17h." in pagina
    assert "Nada mudou: a viagem segue com Jorge." in pagina
    volta.refresh_from_db()
    assert volta.motorista == cena.jorge
    assert "Ocupado das 16h20 às 17h" in pagina  # as listas refeitas: o Rafael passou para "Ocupado"


@pytest.mark.django_db
def test_lista_velha_na_nova_viagem_vira_mensagem_e_nada_e_gravado(cena, client):
    client.force_login(cena.dono.user)
    antes = ViagemTaxiDog.objects.count()
    resposta = client.post(
        reverse("taxi_dog_nova_viagem"),
        {
            "unidade": cena.f.uuid,
            "dia": DIA.isoformat(),
            "sentido": "IDA",
            "veiculo": cena.kombi.uuid,
            "motorista": cena.rafael.uuid,
            "inicio": "14:00",
            "fim": "14:20",
        },
    )
    pagina = resposta.content.decode()
    assert resposta.status_code == 200 and "data-erro-nova" in pagina
    assert "Rafael tem banho marcado das 13h às 14h30." in pagina
    assert ViagemTaxiDog.objects.count() == antes
    assert 'data-nova-viagem' in pagina and " open data-nova-viagem" in pagina  # o painel volta aberto


@pytest.mark.django_db
def test_ocupados_sao_so_da_empresa(cena, client):
    """O dono de B não enxerga ninguém de A — nem pelo serviço, nem pela tela."""
    de_b = quem_esta_livre(cena.a.membro_dono_b, cena.f, as_(13, 30), as_(14))
    assert de_b.motoristas == de_b.motoristas_ocupados == de_b.veiculos == de_b.veiculos_ocupados == []
    client.force_login(cena.a.membro_dono_b.user)
    pagina = _montagem(client, cena, nova=1, inicio="13:30", fim="14:00")
    assert "Rafael" not in pagina and "Jorge" not in pagina and "Fusca A" not in pagina
    assert client.post(
        reverse("taxi_dog_trocar", args=[cena.ida_jorge.uuid]),
        {"unidade": cena.a.fornecedor_b_fixo.uuid, "veiculo": cena.a.veiculo_b.uuid, "motorista": cena.jorge.uuid},
    ).status_code == 404


def _outro_pet(cena):
    from pets.models import Raca
    from pets.services import criar_pet

    return criar_pet(
        cliente=cena.a.cliente,
        nome="Bidu",
        especie="CAO",
        raca=Raca.objects.get(nome="Labrador Retriever", especie="CAO"),
        peso_kg="10.00",
        data_nascimento=datetime.date(2021, 1, 1),
    )


# ─── Agenda e fila do dia (S6–S8, F23, F24) ───


def _unidade(membro, fornecedor):
    return next(a for a in agenda_do_dia(membro, DIA) if a.fornecedor == fornecedor)


def _celula(agenda, recurso, hora, minuto=0):
    linha = next(linha for linha in agenda.linhas if linha.inicio == as_(hora, minuto))
    return linha.celulas[agenda.recursos.index(recurso)]


@pytest.fixture
def dirigindo(cena):
    """O Rafael dirige a volta das 15h às 16h na Kombi (o banho dele é 13h–14h30)."""
    return viagem(cena.f, cena.kombi, cena.rafael, as_(15), as_(16), SentidoViagem.VOLTA)


@pytest.mark.django_db
def test_coluna_de_quem_dirige_mostra_a_viagem_e_nao_livre(cena, dirigindo):
    agenda = _unidade(cena.dono, cena.f)
    assert _celula(agenda, cena.rafael, 15).tipo == "viagem"
    assert _celula(agenda, cena.rafael, 15).viagem.uuid == str(dirigindo.uuid)
    assert _celula(agenda, cena.rafael, 15, 30).tipo == "no_taxi_dog"
    assert _celula(agenda, cena.rafael, 16).tipo == "livre"  # a janela acabou
    assert _celula(agenda, cena.amanda, 15).tipo == "livre"  # só a coluna dele
    assert _celula(agenda, cena.rafael, 13).tipo == "cartao"  # o banho segue cartão
    assert cena.jorge not in agenda.recursos  # quem só dirige não ganha coluna
    assert [v.recurso for v in agenda.viagens] == [cena.rafael]  # nem a viagem dele entra


@pytest.mark.django_db
def test_controle_sem_viagem_a_coluna_volta_a_livre(cena, dirigindo):
    ViagemTaxiDog.objects.filter(pk=dirigindo.pk).delete()
    agenda = _unidade(cena.dono, cena.f)
    assert _celula(agenda, cena.rafael, 15).tipo == _celula(agenda, cena.rafael, 15, 30).tipo == "livre"
    assert agenda.viagens == ()


@pytest.mark.django_db
def test_remanejo_nao_oferece_quem_esta_no_taxi_dog(cena, dirigindo):
    """O "…" de um banho na janela da viagem não oferece o Rafael; fora dela, oferece."""
    agendado = {"status": StatusAgendamento.AGENDADO, "profissional": cena.amanda}
    na_janela = criar_agendamento(cena.a, as_(15), as_(15, 30), pet=_outro_pet(cena), **agendado)
    depois = criar_agendamento(cena.a, as_(16), as_(16, 30), **agendado)
    cartoes = {c.agendamento.pk: c for c in _unidade(cena.dono, cena.f).cartoes}
    assert cena.rafael not in cartoes[na_janela.pk].livres
    assert cena.rafael in cartoes[depois.pk].livres


@pytest.mark.django_db
def test_horario_fechado_so_da_pessoa_aparece_como_fechado(cena, dirigindo):
    criar_bloqueio(cena.f, as_(16), as_(17), motivo="Volta do taxi dog", profissional=cena.rafael)
    agenda = _unidade(cena.dono, cena.f)
    assert _celula(agenda, cena.rafael, 16).tipo == _celula(agenda, cena.rafael, 16, 30).tipo == "fechado"
    assert _celula(agenda, cena.amanda, 16).tipo == "livre"
    assert _celula(agenda, cena.rafael, 17).tipo == "livre"


@pytest.mark.django_db
def test_controle_fechamento_da_loja_inteira_nao_vira_fechado(cena):
    criar_bloqueio(cena.f, as_(16), as_(17))
    agenda = _unidade(cena.dono, cena.f)
    assert _celula(agenda, cena.rafael, 16).tipo == _celula(agenda, cena.amanda, 16).tipo == "vazio"


@pytest.mark.django_db
def test_lista_do_celular_tem_o_cartao_da_viagem_pela_hora(cena, dirigindo):
    agenda = _unidade(cena.dono, cena.f)
    itens = agenda.itens()
    assert [getattr(i, "eh_viagem", False) for i in itens] == [False, True]  # o banho das 13h, a viagem das 15h
    assert agenda.itens(cena.amanda) == []  # com o filtro, só a pessoa
    assert [i.uuid for i in agenda.itens(cena.rafael) if getattr(i, "eh_viagem", False)] == [str(dirigindo.uuid)]


@pytest.mark.django_db
def test_tela_da_agenda_dono_e_operador_veem_a_viagem(cena, dirigindo, client):
    url = reverse("agenda_do_dia") + f"?dia={DIA.isoformat()}"
    client.force_login(cena.dono.user)
    dono = client.get(url).content.decode()
    assert "No taxi dog" in dono and "↳ no taxi dog" in dono and "Volta · saída 15h" in dono
    assert "Kombi · 0 pets" in dono
    assert f"{reverse('taxi_dog')}?unidade={cena.f.uuid}&amp;dia={DIA.isoformat()}" in dono
    assert dono.count(f'data-viagem-na-agenda="{dirigindo.uuid}"') == 2  # a grade e a lista
    assert ">Jorge<" not in dono
    client.force_login(cena.a.membro_operador_a_fixo.user)
    operador = client.get(url).content.decode()
    assert "No taxi dog" in operador and reverse("motorista_viagem", args=[dirigindo.uuid]) in operador
    assert reverse("taxi_dog") + "?" not in operador


@pytest.mark.django_db
def test_viagem_de_outra_empresa_nao_aparece(cena, dirigindo):
    viagens_de_b = [v for a in agenda_do_dia(cena.a.membro_dono_b, DIA) for v in a.viagens]
    assert viagens_de_b == []


@pytest.mark.django_db
def test_pet_movel_nao_muda(cena, dirigindo):
    movel = _unidade(cena.dono, cena.a.fornecedor_a_movel)
    assert movel.viagens == ()
    assert all(c.tipo in {"cartao", "livre", "continua", "vazio"} for linha in movel.linhas for c in linha.celulas)


# ─── Horários › Próximas semanas (P8, D6) ───


@pytest.mark.django_db
def test_horarios_diz_quantos_clientes_cabem_na_janela_da_viagem(cena, dirigindo):
    dia = next(d for d in proximas_semanas_fixo(cena.f, DIA) if d.data == DIA)
    (linha,) = dia.viagens
    assert str(linha) == "Rafael dirige o taxi dog das 15h às 16h · até 1 cliente nesse horário"
    oferta = {h.inicio: len(h.profissionais) for h in horarios_livres_fixo(cena.f, DIA, 30)}
    assert linha.clientes == min(oferta[as_(15)], oferta[as_(15, 30)])  # a mesma conta da grade do tutor


@pytest.mark.django_db
def test_horarios_o_n_e_o_da_grade_com_tres_pessoas(cena, dirigindo):
    """3 atendem, 1 dirige: *"até 2 clientes"* (P8). Os agendamentos do dia não entram:
    é a capacidade do horário, como no cabeçalho."""
    Profissional.objects.create(fornecedor=cena.f, nome="João", atende=True)
    criar_agendamento(cena.a, as_(15), as_(16), profissional=cena.amanda, pet=_outro_pet(cena))
    dia = next(d for d in proximas_semanas_fixo(cena.f, DIA) if d.data == DIA)
    assert dia.viagens[0].clientes == 2
    assert dia.viagens[0].ate == "até 2 clientes"


@pytest.mark.django_db
def test_horarios_fora_da_jornada_e_nenhum_cliente_e_so_quem_atende(cena):
    viagem(cena.f, cena.kombi, cena.rafael, as_(7), as_(8))
    viagem(cena.f, cena.fusca, cena.jorge, as_(10), as_(11))  # só dirige: não tira ninguém
    dia = next(d for d in proximas_semanas_fixo(cena.f, DIA) if d.data == DIA)
    assert [str(v) for v in dia.viagens] == ["Rafael dirige o taxi dog das 7h às 8h · nenhum cliente nesse horário"]


@pytest.mark.django_db
def test_tela_de_horarios_mostra_a_linha_e_o_cabecalho_segue_contando_a_equipe(cena, dirigindo, client, relogio):
    client.force_login(cena.dono.user)
    pagina = client.get(
        reverse("vagas_e_horarios") + f"?unidade={cena.f.uuid}&aba=semanas&semana={DIA.isoformat()}"
    ).content.decode()
    assert "Rafael dirige o taxi dog das 15h às 16h · até 1 cliente nesse horário" in pagina
    assert "2 profissionais atendem · até 2 clientes ao mesmo tempo" in pagina


# ─── O que os revisores pediram (T-094) ───


def _campo_da_recusa(funcao):
    with pytest.raises(ValidationError) as erro, transaction.atomic():
        funcao()
    return set(erro.value.message_dict)


@pytest.mark.django_db
def test_ocupado_isolado_e_recusado_por_ele_mesmo(cena):
    """Par isolado: o ocupado com um livre do outro lado — a recusa vem DELE (o campo)."""
    jorge_livre = quem_esta_livre(cena.dono, cena.f, as_(13, 30), as_(13, 40))
    assert cena.kombi in jorge_livre.veiculos  # Kombi livre; Jorge e Rafael ocupados
    assert _campo_da_recusa(lambda: viagem(cena.f, cena.kombi, cena.jorge, as_(13, 30), as_(13, 40))) == {"motorista"}
    assert _campo_da_recusa(lambda: viagem(cena.f, cena.kombi, cena.rafael, as_(13, 30), as_(13, 40))) == {"motorista"}
    pedro = _motorista(cena, "Pedro")
    livres = quem_esta_livre(cena.dono, cena.f, as_(13, 30), as_(13, 40))
    assert pedro in livres.motoristas and [o.nome for o in livres.veiculos_ocupados] == ["Fusca A"]
    assert _campo_da_recusa(lambda: viagem(cena.f, cena.fusca, pedro, as_(13, 30), as_(13, 40))) == {"veiculo"}


@pytest.mark.django_db
@pytest.mark.parametrize("status", [StatusAgendamento.CANCELADO, StatusAgendamento.EXPIRADO, StatusAgendamento.CONCLUIDO])
def test_banho_que_nao_segura_nao_ocupa(cena, status):
    """O banho fora dos status ativos não segura a viagem no trigger — nem na oferta."""
    type(cena.banho_rafael).objects.filter(pk=cena.banho_rafael.pk).update(status=status)
    livres = quem_esta_livre(cena.dono, cena.f, as_(13, 30), as_(14))
    assert cena.rafael in livres.motoristas
    assert aceita(lambda: viagem(cena.f, cena.kombi, cena.rafael, as_(13, 30), as_(14)))


def _post_nova(client, cena, motorista, veiculo, inicio="13:30", fim="13:40"):
    dados = {"unidade": cena.f.uuid, "dia": DIA.isoformat(), "sentido": "IDA", "veiculo": veiculo.uuid}
    return client.post(reverse("taxi_dog_nova_viagem"), {**dados, "motorista": motorista.uuid, "inicio": inicio, "fim": fim})


@pytest.mark.django_db
def test_lista_velha_outra_viagem_pegou_motorista_ou_veiculo(cena, client):
    """Outra aba criou a viagem com o mesmo motorista (ou veículo) entre abrir e salvar:
    a exclusion constraint recusa, a tela diz por quê, nada é gravado."""
    client.force_login(cena.dono.user)
    pedro = _motorista(cena, "Pedro")
    antes = ViagemTaxiDog.objects.count()
    pagina = _post_nova(client, cena, cena.jorge, cena.kombi).content.decode()
    assert "Este motorista já está em outra viagem neste horário." in pagina
    pagina = _post_nova(client, cena, pedro, cena.fusca).content.decode()
    assert "Este veículo já está em outra viagem neste horário." in pagina
    assert ViagemTaxiDog.objects.count() == antes
    alvo = viagem(cena.f, cena.kombi, pedro, as_(13, 30), as_(13, 40))
    resposta = client.post(
        reverse("taxi_dog_trocar", args=[alvo.uuid]),
        {"unidade": cena.f.uuid, "veiculo": cena.kombi.uuid, "motorista": cena.jorge.uuid},
    )
    assert resposta.status_code == 200
    assert "Nada mudou: a viagem segue com Pedro." in resposta.content.decode()
    alvo.refresh_from_db()
    assert alvo.motorista == pedro


@pytest.mark.django_db
def test_troca_de_viagem_que_sumiu_vira_mensagem_e_nao_404(cena, client):
    client.force_login(cena.dono.user)
    url = reverse("taxi_dog_trocar", args=[cena.ida_jorge.uuid])
    original = trocar_motorista_e_veiculo

    def desfeita_no_meio(viagem, **campos):  # outra aba desfaz entre a tela e o clique
        ViagemTaxiDog.objects.filter(pk=viagem.pk).delete()
        return original(viagem, **campos)

    import agendamentos.views_taxi_dog as views

    views.trocar_motorista_e_veiculo, guardada = desfeita_no_meio, views.trocar_motorista_e_veiculo
    try:
        resposta = client.post(url, {"unidade": cena.f.uuid, "veiculo": cena.kombi.uuid, "motorista": cena.jorge.uuid}, follow=True)
    finally:
        views.trocar_motorista_e_veiculo = guardada
    assert resposta.status_code == 200
    assert "A viagem acabou de mudar. Confira a montagem de novo." in resposta.content.decode()


@pytest.mark.django_db
def test_motorista_que_saiu_da_equipe_com_a_lista_aberta_vira_mensagem(cena, client):
    Profissional.objects.filter(pk=cena.jorge.pk).update(ativo=False)
    client.force_login(cena.dono.user)
    resposta = _post_nova(client, cena, cena.jorge, cena.kombi, "08:00", "08:30")
    assert resposta.status_code == 200
    assert "Esta pessoa não está mais na equipe." in resposta.content.decode()


@pytest.mark.django_db
def test_remanejo_nas_bordas_da_viagem(cena, dirigindo):
    """Termina quando a viagem começa: oferece; pega meia janela: não oferece."""
    agendado = {"status": StatusAgendamento.AGENDADO, "profissional": cena.amanda}
    antes = criar_agendamento(cena.a, as_(14, 30), as_(15), pet=_outro_pet(cena), **agendado)
    meio = criar_agendamento(cena.a, as_(15, 30), as_(16), **agendado)
    cartoes = {c.agendamento.pk: c for c in _unidade(cena.dono, cena.f).cartoes}
    assert cena.rafael in cartoes[antes.pk].livres
    assert cena.rafael not in cartoes[meio.pk].livres


@pytest.mark.django_db
def test_viagem_fora_da_grade_de_30_min_tem_bloco(cena):
    """Janela 15h20–15h50: a linha das 15h mostra o bloco, a das 15h30 o "↳"."""
    viagem(cena.f, cena.kombi, cena.rafael, as_(15, 20), as_(15, 50))
    agenda = _unidade(cena.dono, cena.f)
    assert _celula(agenda, cena.rafael, 15).tipo == "viagem"
    assert _celula(agenda, cena.rafael, 15, 30).tipo == "no_taxi_dog"
    assert _celula(agenda, cena.rafael, 16).tipo == "livre"


@pytest.mark.django_db
def test_horarios_com_agendamento_o_n_segue_a_capacidade_da_grade(cena, dirigindo):
    """Contrato (Decisões tomadas do PR): o {n} é a capacidade do horário — a grade do
    tutor SEM os agendamentos do dia —, como o "até N clientes ao mesmo tempo"."""
    Profissional.objects.create(fornecedor=cena.f, nome="João", atende=True)
    ocupado = criar_agendamento(cena.a, as_(15), as_(16), profissional=cena.amanda, pet=_outro_pet(cena))
    dia = next(d for d in proximas_semanas_fixo(cena.f, DIA) if d.data == DIA)
    sem_os_agendamentos = {h.inicio: len(h.profissionais) for h in horarios_livres_fixo(cena.f, DIA, 30, ignorar=[ocupado.pk, cena.banho_rafael.pk])}
    assert dia.viagens[0].clientes == min(sem_os_agendamentos[as_(15)], sem_os_agendamentos[as_(15, 30)]) == 2


# ─── /code-review da busca completa (T-050) ───


@pytest.mark.django_db
def test_viagem_antes_de_abrir_nao_tira_a_grade_do_passo(cena):
    """Viagem 8h10–8h50 com a loja abrindo às 9h, e outra que passa do fechamento
    (18h10–18h50): as linhas seguem em :00 e :30, e a grade cobre as duas."""
    viagem(cena.f, cena.kombi, cena.rafael, as_(8, 10), as_(8, 50))
    viagem(cena.f, cena.kombi, cena.rafael, as_(18, 10), as_(18, 50), SentidoViagem.VOLTA)
    agenda = _unidade(cena.dono, cena.f)
    inicios = [linha.inicio for linha in agenda.linhas]
    assert inicios == [as_(h, m) for h in range(8, 19) for m in (0, 30)]
    assert _celula(agenda, cena.rafael, 8).tipo == "viagem"
    assert _celula(agenda, cena.rafael, 8, 30).tipo == "no_taxi_dog"
    assert _celula(agenda, cena.amanda, 9).tipo == _celula(agenda, cena.amanda, 17, 30).tipo == "livre"
    assert _celula(agenda, cena.rafael, 18).tipo == "viagem"


@pytest.mark.django_db
@pytest.mark.parametrize(
    ("de", "ate"),
    [
        pytest.param((17, 0), (18, 40), id="passa-do-fechamento"),
        pytest.param((8, 10), (9, 30), id="comeca-antes-de-abrir"),
    ],
)
def test_horarios_a_ponta_fora_do_expediente_nao_zera_o_n(cena, de, ate):
    """A Amanda está livre em todo o expediente que a janela pega: *"até 1 cliente"*. A
    ponta com a loja fechada não é falta de vaga."""
    viagem(cena.f, cena.kombi, cena.rafael, as_(*de), as_(*ate))
    dia = next(d for d in proximas_semanas_fixo(cena.f, DIA) if d.data == DIA)
    assert [v.clientes for v in dia.viagens] == [1]


@pytest.mark.django_db
def test_horarios_sem_ninguem_livre_no_expediente_segue_zero(cena):
    """Controle: com a Amanda fechada na última meia hora, o 0 é de verdade."""
    criar_bloqueio(cena.f, as_(17, 30), as_(18), profissional=cena.amanda)
    viagem(cena.f, cena.kombi, cena.rafael, as_(17), as_(18, 40))
    dia = next(d for d in proximas_semanas_fixo(cena.f, DIA) if d.data == DIA)
    assert [v.ate for v in dia.viagens] == ["nenhum cliente"]


@pytest.mark.django_db
def test_horarios_a_loja_fechada_no_dia_tambem_e_fora_do_expediente(cena):
    """O fechamento da loja inteira às 16h não zera a hora em que a Amanda está livre."""
    criar_bloqueio(cena.f, as_(16), as_(18))
    viagem(cena.f, cena.kombi, cena.rafael, as_(15), as_(17))
    dia = next(d for d in proximas_semanas_fixo(cena.f, DIA) if d.data == DIA)
    assert [v.clientes for v in dia.viagens] == [1]


@pytest.mark.django_db
def test_horarios_a_hora_que_o_periodo_tirou_tambem_e_fora_do_expediente(cena):
    """*"Só por um período"* fecha por pessoa, não pela loja: às 16h ninguém atende."""
    for p in cena.f.profissionais.filter(ativo=True, atende=True):
        criar_bloqueio(cena.f, as_(16), as_(18), profissional=p, motivo=MOTIVO_DO_PERIODO)
    viagem(cena.f, cena.kombi, cena.rafael, as_(15), as_(17))
    dia = next(d for d in proximas_semanas_fixo(cena.f, DIA) if d.data == DIA)
    assert [v.clientes for v in dia.viagens] == [1]


@pytest.mark.django_db
def test_no_taxi_dog_nao_conta_quem_remarcou_sem_taxi_dog(cena, dirigindo):
    """A parada da busca que falhou fica no banco (prova), mas o pet não está na viagem."""
    from agendamentos.services.taxi_dog import adicionar_pet, pets_na_viagem

    reservas = [
        Reserva.objects.create(fornecedor=cena.f, cliente=cena.a.cliente, taxi_dog=True, taxi_dog_valor_centavos=0)
        for _ in range(2)
    ]
    adicionar_pet(dirigindo, criar_agendamento(cena.a, as_(10), as_(11), reserva=reservas[0], profissional=cena.amanda))
    adicionar_pet(
        dirigindo,
        criar_agendamento(cena.a, as_(11), as_(12), reserva=reservas[1], profissional=cena.amanda, pet=_outro_pet(cena)),
    )
    assert [v.pets for v in _unidade(cena.dono, cena.f).viagens] == [2]  # controle

    Reserva.objects.filter(pk=reservas[0].pk).update(taxi_dog_encerrado_em=as_(12))

    assert [v.pets for v in _unidade(cena.dono, cena.f).viagens] == [1] == [pets_na_viagem(dirigindo)]
