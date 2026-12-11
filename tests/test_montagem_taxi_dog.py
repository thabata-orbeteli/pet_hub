"""T-030 — a montagem das viagens do taxi dog e a preferência de volta P5.

`docs/arch/telas.md` §17.11.13 · `docs/arch/modelagem-dados.md` §3.5.4.1, §3.5.4.2 ·
`notificacoes.md` §5.5, §5.6 · `multiplos-pets.md` §3.2.2 · `docs/status.md` §14 A77.

- **A conta** (`notificacoes.md` §5.5): espera na gaiolinha, tempo fora de casa e o
  alerta do teto, que alerta e não bloqueia (§4.19).
- **A tabela do P5** — as três linhas dão o alerta certo.
- **As portas** recusam o dado que mente: pet fora da agenda, de outro dia, já numa
  ida; a sobreposição de motorista volta como mensagem, não como 500.
- **Isolamento** (A77 (a)): parada e tentativa só por `.para(membro)`; o dono de B
  não alcança nada da montagem de A; o `OPERADOR` não abre a tela.

Relógio em 16/09/2026; o dia das viagens é 21/09 (segunda).
"""

import dataclasses
import datetime

import pytest
from django.core.exceptions import ValidationError
from django.urls import reverse

from agendamentos.models import (
    ParadaTaxiDog,
    Reserva,
    SentidoViagem,
    StatusAgendamento,
    TentativaContato,
    ViagemTaxiDog,
    VoltaDosPets,
)
from agendamentos.services.montagem_taxi_dog import (
    AlertaDaVolta,
    PetNaViagem,
    ViagemNaTela,
    montagem_do_dia,
    tempo_aproximado,
)
from agendamentos.services.taxi_dog import (
    adicionar_pet,
    criar_viagem,
    desfazer_viagem,
    pets_na_viagem,
    registrar_tentativa_contato,
    tirar_parada,
)
from fornecedores.models import Fornecedor, Profissional, Veiculo
from nucleo.tempo import instante_local
from pets.models import Raca
from pets.services import criar_pet
from tests.apoio_agenda import criar_agendamento

DIA = datetime.date(2026, 9, 21)
DESLOCAMENTO = 30
TETO = 240


def as_(hora, minuto=0, dia=DIA):
    return instante_local(dia, datetime.time(hora, minuto))


@pytest.fixture
def montagem(agenda):
    """O Pet Shop A com deslocamento de 30 min e teto de 4h; a reserva da Tata com
    taxi dog e dois pets (Thor 14h–15h, Mel 14h–15h), o Fusca (2 lugares), uma
    Kombi (4) e dois motoristas."""
    a = agenda
    f = a.fornecedor_a_fixo
    Fornecedor.objects.filter(pk=f.pk).update(
        taxi_dog_modo=Fornecedor.TaxiDogModo.INCLUSO,
        deslocamento_medio_minutos=DESLOCAMENTO,
        teto_tempo_fora_minutos=TETO,
    )
    f.refresh_from_db()
    a.cliente.user.first_name = "Tata"
    a.cliente.user.save(update_fields=["first_name"])
    mel = criar_pet(
        cliente=a.cliente,
        nome="Mel",
        especie="CAO",
        raca=Raca.objects.get(nome="Labrador Retriever", especie="CAO"),
        peso_kg="20.00",
        data_nascimento=datetime.date(2021, 1, 1),
    )
    reserva = Reserva.objects.create(fornecedor=f, cliente=a.cliente, taxi_dog=True, taxi_dog_valor_centavos=0)
    thor = criar_agendamento(a, as_(14), as_(15), reserva=reserva, profissional=a.profissional_a)
    mel_ag = criar_agendamento(a, as_(14), as_(15), reserva=reserva, pet=mel, profissional=a.profissional_a2)
    return dataclasses.make_dataclass("M", ["a", "f", "reserva", "thor", "mel", "kombi", "jorge", "denis"])(
        a=a,
        f=f,
        reserva=reserva,
        thor=thor,
        mel=mel_ag,
        kombi=Veiculo.objects.create(fornecedor=f, apelido="Kombi", placa="AAA2A22", capacidade_pets=4),
        jorge=Profissional.objects.create(fornecedor=f, nome="Jorge", funcao=Profissional.Funcao.DIRIGE),
        denis=Profissional.objects.create(fornecedor=f, nome="Dênis", funcao=Profissional.Funcao.DIRIGE),
    )


def viagem(m, sentido, inicio, fim, *, veiculo=None, motorista=None):
    return criar_viagem(
        fornecedor=m.f,
        veiculo=veiculo or m.kombi,
        motorista=motorista or m.jorge,
        data=DIA,
        sentido=sentido,
        janela_inicio=inicio,
        janela_fim=fim,
    )


def dono(m):
    return m.a.membro_dono_a


# ─── A conta (`notificacoes.md` §5.5) ───


def test_tempo_aproximado_e_o_texto_da_tela():
    assert tempo_aproximado(50) == "~50 min"
    assert tempo_aproximado(180) == "~3h"
    assert tempo_aproximado(260) == "~4h20"


@pytest.mark.django_db
def test_espera_na_gaiolinha_conta_da_janela_mais_o_deslocamento(montagem):
    """Busca entre 13h e 13h10, chega à loja 13h40: o atendimento das 14h espera
    20 min; o das 13h30 não espera (nunca negativo)."""
    m = montagem
    ida = viagem(m, SentidoViagem.IDA, as_(13), as_(13, 10))
    adicionar_pet(ida, m.thor)
    cedo = criar_agendamento(m.a, as_(13, 30), as_(14), reserva=m.reserva, pet=_pet(m, "Bidu"), profissional=m.a.profissional_a)
    adicionar_pet(ida, cedo)

    tela = montagem_do_dia(dono(m), m.f, DIA)
    pets = {p.pet: p for p in tela.viagens[0].pets}
    assert pets["Thor"].espera_minutos == 20
    assert pets["Bidu"].espera_minutos == 0
    assert pets["Thor"].espera == "~20 min" and pets["Bidu"].espera == "0 min"


@pytest.mark.django_db
def test_fora_de_casa_sem_volta_estima_e_com_volta_usa_a_saida(montagem):
    """Sem volta: fim (15h) + folga (0) + deslocamento (30) = 15h30; da busca às
    13h, 2h30. Com a volta saindo às 16h20: 16h50, 3h50."""
    m = montagem
    ida = viagem(m, SentidoViagem.IDA, as_(13), as_(13, 10))
    adicionar_pet(ida, m.thor)
    thor = _pet_em(montagem_do_dia(dono(m), m.f, DIA), "Thor")
    assert thor.fora_de_casa_minutos == 150 and thor.retorno == as_(15, 30)

    volta = viagem(m, SentidoViagem.VOLTA, as_(16, 20), as_(17), motorista=m.denis, veiculo=m.a.veiculo_a)
    adicionar_pet(volta, m.thor)
    tela = montagem_do_dia(dono(m), m.f, DIA)
    thor = _pet_em(tela, "Thor")
    assert thor.fora_de_casa_minutos == 230
    na_volta = next(p for p in tela.viagens[1].pets if p.pet == "Thor")
    assert na_volta.espera_minutos == 80  # pronto 15h, saída 16h20


@pytest.mark.django_db
def test_acima_do_teto_alerta_e_nao_bloqueia(montagem):
    m = montagem
    ida = viagem(m, SentidoViagem.IDA, as_(9), as_(9, 10))
    adicionar_pet(ida, m.thor)  # 9h → 15h30 = 6h30, acima de 4h
    tela = montagem_do_dia(dono(m), m.f, DIA)
    assert _pet_em(tela, "Thor").acima_do_teto
    assert tela.viagens[0].acima_do_teto == 1
    assert tela.teto == "4h"


@pytest.mark.django_db
def test_sem_teto_declarado_nao_ha_alerta(montagem):
    m = montagem
    Fornecedor.objects.filter(pk=m.f.pk).update(teto_tempo_fora_minutos=None)
    m.f.refresh_from_db()
    adicionar_pet(viagem(m, SentidoViagem.IDA, as_(9), as_(9, 10)), m.thor)
    tela = montagem_do_dia(dono(m), m.f, DIA)
    assert not _pet_em(tela, "Thor").acima_do_teto and tela.viagens[0].acima_do_teto == 0


@pytest.mark.django_db
def test_capacidade_passa_sem_bloquear(montagem):
    m = montagem
    ida = viagem(m, SentidoViagem.IDA, as_(13), as_(13, 10), veiculo=m.a.veiculo_a)  # 2 lugares
    outro = criar_agendamento(m.a, as_(15), as_(16), reserva=m.reserva, pet=_pet(m, "Bidu"), profissional=m.a.profissional_a)
    for agendamento in (m.thor, m.mel, outro):
        adicionar_pet(ida, agendamento)
    v = montagem_do_dia(dono(m), m.f, DIA).viagens[0]
    assert (v.ocupados, v.capacidade, v.passou) == (3, 2, True)


# ─── A tabela do P5 (`multiplos-pets.md` §3.2.2) ───


def _volta_separada(m, *, saida_mel=as_(18)):
    """Thor e Mel na mesma ida; Thor na volta das 16h20, Mel na das 18h."""
    ida = viagem(m, SentidoViagem.IDA, as_(13), as_(13, 10))
    adicionar_pet(ida, m.thor)
    adicionar_pet(ida, m.mel)
    v1 = viagem(m, SentidoViagem.VOLTA, as_(16, 20), as_(17), motorista=m.denis, veiculo=m.a.veiculo_a)
    v2 = viagem(m, SentidoViagem.VOLTA, saida_mel, saida_mel + datetime.timedelta(minutes=40), motorista=m.denis, veiculo=m.a.veiculo_a)
    adicionar_pet(v1, m.thor)
    adicionar_pet(v2, m.mel)
    return v1


@pytest.mark.django_db
def test_p5_juntos_nao_estoura_separar_gera_o_p3_normal(montagem):
    m = montagem
    v1 = _volta_separada(m)
    tela = montagem_do_dia(dono(m), m.f, DIA)
    (alerta,) = _alertas(tela)
    assert alerta.pets == ("Thor", "Mel") and alerta.estoura_minutos is None
    assert alerta.viagem_uuid == str(v1.uuid)


@pytest.mark.django_db
def test_p5_juntos_estoura_e_tutor_quis_juntos_o_p3_diz_que_ele_aceitou(montagem):
    m = montagem
    Fornecedor.objects.filter(pk=m.f.pk).update(teto_tempo_fora_minutos=120)  # juntos: 13h → 15h30 = 2h30
    m.f.refresh_from_db()
    _volta_separada(m)
    (alerta,) = _alertas(montagem_do_dia(dono(m), m.f, DIA))
    assert alerta.estoura_minutos == 150 and alerta.volta_dos_pets == VoltaDosPets.JUNTOS


@pytest.mark.django_db
def test_p5_juntos_estoura_e_tutor_quis_separado_nao_ha_p3(montagem):
    m = montagem
    Fornecedor.objects.filter(pk=m.f.pk).update(teto_tempo_fora_minutos=120)
    m.f.refresh_from_db()
    Reserva.objects.filter(pk=m.reserva.pk).update(volta_dos_pets=VoltaDosPets.SEPARADO)
    _volta_separada(m)
    assert _alertas(montagem_do_dia(dono(m), m.f, DIA)) == []


@pytest.mark.django_db
def test_p5_separado_sem_estourar_ainda_gera_o_p3(montagem):
    """A preferência só entra em jogo se juntos estourar o teto."""
    m = montagem
    Reserva.objects.filter(pk=m.reserva.pk).update(volta_dos_pets=VoltaDosPets.SEPARADO)
    _volta_separada(m)
    assert len(_alertas(montagem_do_dia(dono(m), m.f, DIA))) == 1


@pytest.mark.django_db
def test_p5_juntos_na_mesma_volta_nao_gera_p3(montagem):
    m = montagem
    ida = viagem(m, SentidoViagem.IDA, as_(13), as_(13, 10))
    volta = viagem(m, SentidoViagem.VOLTA, as_(16), as_(16, 40), motorista=m.denis, veiculo=m.a.veiculo_a)
    for agendamento in (m.thor, m.mel):
        adicionar_pet(ida, agendamento)
        adicionar_pet(volta, agendamento)
    assert _alertas(montagem_do_dia(dono(m), m.f, DIA)) == []


# ─── As portas (A77 (b), (c)) ───


@pytest.mark.django_db
@pytest.mark.parametrize("status", [StatusAgendamento.CANCELADO, StatusAgendamento.EXPIRADO, StatusAgendamento.NAO_COMPARECEU])
def test_pet_fora_da_agenda_nao_entra_na_viagem(montagem, status):
    m = montagem
    type(m.thor).objects.filter(pk=m.thor.pk).update(status=status)
    m.thor.refresh_from_db()
    with pytest.raises(ValidationError):
        adicionar_pet(viagem(m, SentidoViagem.IDA, as_(13), as_(13, 10)), m.thor)


@pytest.mark.django_db
@pytest.mark.parametrize("status", [StatusAgendamento.EXPIRADO, StatusAgendamento.NAO_COMPARECEU])
def test_expirado_e_nao_compareceu_liberam_o_lugar(montagem, status):
    m = montagem
    ida = viagem(m, SentidoViagem.IDA, as_(13), as_(13, 10))
    adicionar_pet(ida, m.thor)
    adicionar_pet(ida, m.mel)
    type(m.thor).objects.filter(pk=m.thor.pk).update(status=status)
    assert pets_na_viagem(ida) == 1
    pets = montagem_do_dia(dono(m), m.f, DIA).viagens[0].pets
    assert next(p for p in pets if p.pet == "Thor").fora_da_agenda


@pytest.mark.django_db
def test_pet_de_outro_dia_nao_entra(montagem):
    m = montagem
    amanha = criar_agendamento(
        m.a, as_(14, dia=DIA + datetime.timedelta(days=1)), as_(15, dia=DIA + datetime.timedelta(days=1)),
        reserva=m.reserva, pet=_pet(m, "Bidu"), profissional=m.a.profissional_a,
    )
    with pytest.raises(ValidationError) as erro:
        adicionar_pet(viagem(m, SentidoViagem.IDA, as_(13), as_(13, 10)), amanha)
    assert "outro dia" in str(erro.value)


@pytest.mark.django_db
def test_pet_ja_numa_ida_nao_entra_em_outra_e_a_ordem_cresce(montagem):
    m = montagem
    ida = viagem(m, SentidoViagem.IDA, as_(13), as_(13, 10))
    assert adicionar_pet(ida, m.thor).ordem == 1
    assert adicionar_pet(ida, m.mel).ordem == 2
    outra = viagem(m, SentidoViagem.IDA, as_(15), as_(15, 10))
    with pytest.raises(ValidationError):
        adicionar_pet(outra, m.thor)


@pytest.mark.django_db
def test_motorista_em_dois_lugares_vira_mensagem(montagem):
    m = montagem
    viagem(m, SentidoViagem.IDA, as_(13), as_(14))
    with pytest.raises(ValidationError) as erro:
        viagem(m, SentidoViagem.IDA, as_(13, 30), as_(14, 30), veiculo=m.a.veiculo_a)
    assert erro.value.message_dict == {"motorista": ["Este motorista já está em outra viagem neste horário."]}
    with pytest.raises(ValidationError) as erro:
        viagem(m, SentidoViagem.IDA, as_(14), as_(13))
    assert "janela_fim" in erro.value.message_dict


@pytest.mark.django_db
def test_parada_com_ligacao_fica_e_viagem_com_pet_nao_se_desfaz(montagem):
    m = montagem
    ida = viagem(m, SentidoViagem.IDA, as_(13), as_(13, 10))
    parada = adicionar_pet(ida, m.thor)
    with pytest.raises(ValidationError):
        desfazer_viagem(ida)
    registrar_tentativa_contato(parada)
    with pytest.raises(ValidationError):
        tirar_parada(parada)
    TentativaContato.objects.all().delete()
    tirar_parada(parada)
    desfazer_viagem(ida)
    assert not ViagemTaxiDog.objects.exists()


@pytest.mark.django_db
def test_reserva_vendida_antes_de_deixar_de_oferecer_aparece_no_dia(montagem):
    """A77 (e) — a reserva decide, não a declaração de hoje."""
    m = montagem
    Fornecedor.objects.filter(pk=m.f.pk).update(taxi_dog_modo=Fornecedor.TaxiDogModo.NAO_OFERECE)
    m.f.refresh_from_db()
    tela = montagem_do_dia(dono(m), m.f, DIA)
    assert {p.pet for p in tela.sem_viagem} == {"Thor", "Mel"}


@pytest.mark.django_db
def test_bairro_informado_pelo_cliente_mostra_o_endereco_da_reserva(montagem):
    m = montagem
    Reserva.objects.filter(pk=m.reserva.pk).update(
        endereco_bairro_escolhido_pelo_tutor=True,
        endereco_cep="09000000",
        endereco_logradouro="Av. Portugal",
        endereco_numero="1200",
        endereco_complemento="ap 82",
        endereco_bairro_texto="Vila Pires",
        endereco_regiao=m.a.regiao,
    )
    thor = next(p for p in montagem_do_dia(dono(m), m.f, DIA).sem_viagem if p.pet == "Thor")
    assert thor.bairro_do_cliente
    assert thor.endereco.startswith("Av. Portugal, 1200, ap 82 · Vila Pires")
    Reserva.objects.filter(pk=m.reserva.pk).update(endereco_bairro_escolhido_pelo_tutor=False)
    thor = next(p for p in montagem_do_dia(dono(m), m.f, DIA).sem_viagem if p.pet == "Thor")
    assert not thor.bairro_do_cliente and thor.endereco == ""


# ─── Isolamento e o que o OPERADOR não vê (A77 (a), A28) ───


@pytest.mark.django_db
def test_parada_e_tentativa_so_pela_empresa(montagem):
    m = montagem
    parada = adicionar_pet(viagem(m, SentidoViagem.IDA, as_(13), as_(13, 10)), m.thor)
    registrar_tentativa_contato(parada)
    b = m.a.membro_dono_b
    assert ParadaTaxiDog.objects.para(dono(m)).count() == 1
    assert ParadaTaxiDog.objects.para(b).count() == 0
    assert TentativaContato.objects.para(dono(m)).count() == 1
    assert TentativaContato.objects.para(b).count() == 0
    assert ViagemTaxiDog.objects.para(b).count() == 0
    assert ViagemTaxiDog.objects.para(m.a.membro_operador_a_fixo).count() == 1


def test_o_que_a_montagem_carrega_nao_alcanca_valor():
    """G105 (a) — nenhum campo da tela carrega o `Agendamento`, a `Reserva` nem `*_centavos`."""
    for classe in (PetNaViagem, ViagemNaTela, AlertaDaVolta):
        for campo in dataclasses.fields(classe):
            assert "centavos" not in campo.name and campo.name not in ("agendamento", "reserva"), campo.name


@pytest.mark.django_db
def test_tela_so_do_dono_e_de_pet_shop(montagem, client):
    m = montagem
    url = reverse("taxi_dog") + f"?dia={DIA.isoformat()}"
    client.force_login(m.a.membro_operador_a_fixo.user)
    assert client.get(url).status_code == 403
    client.force_login(dono(m).user)
    resposta = client.get(url + f"&unidade={m.f.uuid}")
    assert resposta.status_code == 200
    assert b"Sem viagem ainda" in resposta.content and b"Thor" in resposta.content
    assert client.get(url + f"&unidade={m.a.fornecedor_a_movel.uuid}").status_code == 404


@pytest.mark.django_db
def test_dono_monta_pela_tela(montagem, client):
    m = montagem
    client.force_login(dono(m).user)
    resposta = client.post(
        reverse("taxi_dog_nova_viagem"),
        {
            "unidade": m.f.uuid,
            "dia": DIA.isoformat(),
            "sentido": "IDA",
            "veiculo": m.kombi.uuid,
            "motorista": m.jorge.uuid,
            "inicio": "13:30",
            "fim": "13:40",
        },
    )
    assert resposta.status_code == 302
    v = ViagemTaxiDog.objects.get()
    assert v.janela_inicio == as_(13, 30)
    client.post(reverse("taxi_dog_adicionar_pet", args=[v.uuid]), {"unidade": m.f.uuid, "agendamento": m.thor.uuid})
    assert pets_na_viagem(v) == 1
    pagina = client.get(reverse("taxi_dog") + f"?unidade={m.f.uuid}&dia={DIA.isoformat()}")
    assert "Ida · busca entre 13h30 e 13h40" in pagina.content.decode()
    parada = ParadaTaxiDog.objects.get()
    client.post(reverse("taxi_dog_tirar_pet", args=[parada.uuid]), {"unidade": m.f.uuid})
    client.post(reverse("taxi_dog_desfazer_viagem", args=[v.uuid]), {"unidade": m.f.uuid})
    assert not ViagemTaxiDog.objects.exists()


@pytest.mark.django_db
def test_dono_de_outra_empresa_nao_alcanca_a_montagem(montagem, client):
    m = montagem
    v = viagem(m, SentidoViagem.IDA, as_(13), as_(13, 10))
    parada = adicionar_pet(v, m.thor)
    client.force_login(m.a.membro_dono_b.user)
    unidade_b = m.a.fornecedor_b_fixo.uuid
    assert client.post(reverse("taxi_dog_adicionar_pet", args=[v.uuid]), {"unidade": unidade_b, "agendamento": m.mel.uuid}).status_code == 404
    assert client.post(reverse("taxi_dog_tirar_pet", args=[parada.uuid]), {"unidade": unidade_b}).status_code == 404
    assert client.post(reverse("taxi_dog_desfazer_viagem", args=[v.uuid]), {"unidade": unidade_b}).status_code == 404
    pagina = client.get(reverse("taxi_dog") + f"?unidade={m.f.uuid}&dia={DIA.isoformat()}")
    assert b"Thor" not in pagina.content  # a unidade de fora cai na dele
    assert ParadaTaxiDog.objects.count() == 1


# ─── apoio ───


def _pet(m, nome):
    return criar_pet(
        cliente=m.a.cliente,
        nome=nome,
        especie="CAO",
        raca=Raca.objects.get(nome="Labrador Retriever", especie="CAO"),
        peso_kg="10.00",
        data_nascimento=datetime.date(2021, 1, 1),
    )


def _pet_em(tela, nome):
    return next(p for v in tela.viagens for p in v.pets if p.pet == nome)


def _alertas(tela):
    return [a for v in tela.viagens for a in v.alertas_da_volta]


# ─── O que os revisores pediram (T-030) ───


@pytest.mark.django_db(transaction=True, serialized_rollback=True)
def test_concorrencia_o_mesmo_pet_em_duas_idas_so_uma_passa(montagem):
    """t1 põe o Thor na Ida 1 e segura; t2 tenta a Ida 2 e espera o FOR UPDATE do
    agendamento; quando acorda, vê a parada comitada e recusa."""
    from tests.apoio_agenda import corrida

    m = montagem
    ida1 = viagem(m, SentidoViagem.IDA, as_(13), as_(13, 10))
    ida2 = viagem(m, SentidoViagem.IDA, as_(13, 20), as_(13, 30), motorista=m.denis, veiculo=m.a.veiculo_a)
    de_t1, de_t2 = corrida(lambda: adicionar_pet(ida1, m.thor), lambda: adicionar_pet(ida2, m.thor))
    assert isinstance(de_t1, ParadaTaxiDog)
    assert isinstance(de_t2, ValidationError), de_t2
    assert ParadaTaxiDog.objects.filter(agendamento=m.thor).count() == 1


@pytest.mark.django_db
def test_veiculo_em_dois_lugares_vira_mensagem_do_veiculo(montagem):
    m = montagem
    viagem(m, SentidoViagem.IDA, as_(13), as_(14))
    with pytest.raises(ValidationError) as erro:
        viagem(m, SentidoViagem.IDA, as_(13, 30), as_(14, 30), motorista=m.denis)
    assert erro.value.message_dict == {"veiculo": ["Este veículo já está em outra viagem neste horário."]}


@pytest.mark.django_db
def test_sobreposicao_pela_tela_mostra_a_mensagem_e_nao_500(montagem, client):
    m = montagem
    viagem(m, SentidoViagem.IDA, as_(13), as_(14))
    client.force_login(dono(m).user)
    dados = {"unidade": m.f.uuid, "dia": DIA.isoformat(), "sentido": "IDA", "veiculo": m.a.veiculo_a.uuid}
    resposta = client.post(
        reverse("taxi_dog_nova_viagem"), {**dados, "motorista": m.jorge.uuid, "inicio": "13:30", "fim": "14:30"}, follow=True
    )
    assert resposta.status_code == 200
    assert "Este motorista já está em outra viagem neste horário." in resposta.content.decode()
    assert ViagemTaxiDog.objects.count() == 1


@pytest.mark.django_db
def test_teto_na_borda_exata_nao_alerta_e_um_minuto_acima_alerta(montagem):
    """4h exatas (11h30 → 15h30) não passam do teto; 4h01 passam (`>` e não `>=`)."""
    m = montagem
    ida = viagem(m, SentidoViagem.IDA, as_(11, 30), as_(11, 40))
    adicionar_pet(ida, m.thor)
    assert _pet_em(montagem_do_dia(dono(m), m.f, DIA), "Thor").fora_de_casa_minutos == 240
    assert not _pet_em(montagem_do_dia(dono(m), m.f, DIA), "Thor").acima_do_teto
    ViagemTaxiDog.objects.filter(pk=ida.pk).update(janela_inicio=as_(11, 29))
    assert _pet_em(montagem_do_dia(dono(m), m.f, DIA), "Thor").acima_do_teto


@pytest.mark.django_db
def test_servico_recusa_pet_de_outra_empresa_na_viagem(montagem):
    m = montagem
    de_b = criar_agendamento(
        m.a, as_(14), as_(15),
        reserva=Reserva.objects.create(fornecedor=m.a.fornecedor_b_fixo, cliente=m.a.cliente, taxi_dog=True, taxi_dog_valor_centavos=0),
        pet=_pet(m, "Bidu"), profissional=m.a.profissional_b,
    )
    with pytest.raises(ValidationError):
        adicionar_pet(viagem(m, SentidoViagem.IDA, as_(13), as_(13, 10)), de_b)


@pytest.mark.django_db
def test_editar_o_endereco_do_tutor_nao_muda_a_marca_da_reserva(montagem):
    """Pendência 34 — a montagem lê o SNAPSHOT: o `Endereco` vivo muda, a reserva não."""
    from contas.models import Endereco

    m = montagem
    Reserva.objects.filter(pk=m.reserva.pk).update(
        endereco_bairro_escolhido_pelo_tutor=True, endereco_cep="09000000", endereco_logradouro="Av. Portugal",
        endereco_numero="1200", endereco_complemento="", endereco_bairro_texto="Vila Pires", endereco_regiao=m.a.regiao,
    )
    Endereco.objects.filter(cliente=m.a.cliente).update(logradouro="Rua Nova", bairro_escolhido_pelo_tutor=False)
    thor = next(p for p in montagem_do_dia(dono(m), m.f, DIA).sem_viagem if p.pet == "Thor")
    assert thor.bairro_do_cliente and thor.endereco.startswith("Av. Portugal, 1200")


@pytest.mark.django_db
def test_operador_leva_403_nas_acoes_e_a_tela_nao_mostra_valor(montagem, client):
    m = montagem
    Reserva.objects.filter(pk=m.reserva.pk).update(taxi_dog_valor_centavos=4321)
    v = viagem(m, SentidoViagem.IDA, as_(13), as_(13, 10))
    parada = adicionar_pet(v, m.thor)
    client.force_login(m.a.membro_operador_a_fixo.user)
    for url, dados in (
        (reverse("taxi_dog_nova_viagem"), {"sentido": "IDA"}),
        (reverse("taxi_dog_adicionar_pet", args=[v.uuid]), {"agendamento": m.mel.uuid}),
        (reverse("taxi_dog_tirar_pet", args=[parada.uuid]), {}),
        (reverse("taxi_dog_desfazer_viagem", args=[v.uuid]), {}),
    ):
        assert client.post(url, dados).status_code == 403, url
    client.force_login(dono(m).user)
    pagina = client.get(reverse("taxi_dog") + f"?unidade={m.f.uuid}&dia={DIA.isoformat()}").content.decode()
    assert "43,21" not in pagina and "4321" not in pagina


@pytest.mark.django_db
def test_clique_duplo_em_tirar_vira_mensagem(montagem, client):
    m = montagem
    v = viagem(m, SentidoViagem.IDA, as_(13), as_(13, 10))
    parada = adicionar_pet(v, m.thor)
    client.force_login(dono(m).user)
    url = reverse("taxi_dog_tirar_pet", args=[parada.uuid])
    assert client.post(url, {"unidade": m.f.uuid}).status_code == 302
    assert client.post(url, {"unidade": m.f.uuid}).status_code == 404  # já não existe: some, sem 500
    tirar = ParadaTaxiDog(pk=parada.pk)
    with pytest.raises(ValidationError):
        tirar_parada(tirar)


# ─── Trocar motorista ou veículo num passo só (decisão de 11/12/2026) ───


@pytest.mark.django_db
def test_trocar_motorista_e_veiculo_num_passo_so_mantem_os_pets(montagem):
    from agendamentos.services.taxi_dog import trocar_motorista_e_veiculo

    m = montagem
    v = viagem(m, SentidoViagem.IDA, as_(13), as_(13, 10))
    adicionar_pet(v, m.thor)
    trocar_motorista_e_veiculo(v, motorista=m.denis, veiculo=m.a.veiculo_a)
    v.refresh_from_db()
    assert (v.motorista, v.veiculo) == (m.denis, m.a.veiculo_a) and pets_na_viagem(v) == 1


@pytest.mark.django_db
def test_trocar_para_motorista_ocupado_vira_mensagem_e_nada_muda(montagem):
    from agendamentos.services.taxi_dog import trocar_motorista_e_veiculo

    m = montagem
    viagem(m, SentidoViagem.IDA, as_(13), as_(14), motorista=m.denis, veiculo=m.a.veiculo_a)
    v = viagem(m, SentidoViagem.IDA, as_(13, 30), as_(14, 30))
    with pytest.raises(ValidationError) as erro:
        trocar_motorista_e_veiculo(v, motorista=m.denis, veiculo=m.kombi)
    assert "motorista" in erro.value.message_dict
    v.refresh_from_db()
    assert v.motorista == m.jorge
    with pytest.raises(ValidationError):  # quem atende não dirige
        trocar_motorista_e_veiculo(v, motorista=m.a.profissional_a, veiculo=m.kombi)


@pytest.mark.django_db
def test_trocar_pela_tela_e_isolado(montagem, client):
    m = montagem
    v = viagem(m, SentidoViagem.IDA, as_(13), as_(13, 10))
    url = reverse("taxi_dog_trocar", args=[v.uuid])
    client.force_login(dono(m).user)
    resposta = client.post(url, {"unidade": m.f.uuid, "veiculo": m.a.veiculo_a.uuid, "motorista": m.denis.uuid}, follow=True)
    assert "Viagem atualizada." in resposta.content.decode()
    v.refresh_from_db()
    assert v.motorista == m.denis
    assert client.post(url, {"unidade": m.f.uuid, "veiculo": m.a.veiculo_b.uuid, "motorista": m.jorge.uuid}).status_code == 404
    client.force_login(m.a.membro_dono_b.user)
    assert client.post(url, {"unidade": m.a.fornecedor_b_fixo.uuid, "veiculo": m.a.veiculo_b.uuid, "motorista": m.jorge.uuid}).status_code == 404
    client.force_login(m.a.membro_operador_a_fixo.user)
    assert client.post(url, {"veiculo": m.kombi.uuid, "motorista": m.jorge.uuid}).status_code == 403
