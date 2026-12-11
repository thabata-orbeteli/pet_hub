"""T-011 — o taxi dog na declaração do `Fornecedor` e na `Reserva` (§3.5.4, §3.6.2,
§3.6.10, §3.5.7, `architecture.md` §4.9, §4.18).

- **Três estados** no Pet Shop: não oferece · com taxa · incluso. O preço existe
  só com taxa, e é maior que zero; oferecer exige Pet Shop e deslocamento médio.
  Os dois são CHECK no banco, com a mensagem no campo nas duas portas do Admin.
- **Na reserva**, `taxi_dog` e o valor congelado, **por reserva, não por pet**;
  0 é incluso. Valor preenchido se e só se há taxi dog.
- **A área** é a dos bairros ATIVOS que o Pet Shop declarou, a mesma regra da
  busca: endereço fora deles, em bairro inativo ou sem bairro não é buscado.
- **A antecedência** soma o deslocamento médio quando há taxi dog — na grade e no
  checkout, o mesmo número.

Relógio em 16/09/2026 (quarta) às 9h de parede.
"""

import datetime

import pytest
from django.contrib import admin
from django.contrib.auth import get_user_model
from django.db import connection, transaction
from django.forms.models import model_to_dict
from django.test import RequestFactory
from django.test.utils import CaptureQueriesContext
from psycopg.errors import CheckViolation

from agendamentos.models import Agendamento, Reserva
from agendamentos.services.horarios_fixo import horarios_reservaveis_fixo
from agendamentos.services.reserva import ItemFixo, ItemMovel, ReservaInvalida, criar_reserva, janela_de_antecedencia
from catalogo.models import Servico
from contas.models import PerfilCliente
from fornecedores.admin import FornecedorInline
from fornecedores.models import AtendimentoRegiao, Empresa, Fornecedor
from fornecedores.services import areas_de_taxi_dog, taxi_dog_cobre, valor_do_taxi_dog
from nucleo.tempo import fuso_parede
from regioes.models import Regiao
from tests.apoio_agenda import HOJE, deve_falhar_com, endereco_em
from tests.apoio_taxi_dog import declarar, montar_loja

DIA = datetime.date(2026, 9, 21)  # segunda-feira
COM_TAXA = Fornecedor.TaxiDogModo.COM_TAXA
INCLUSO = Fornecedor.TaxiDogModo.INCLUSO
NAO_OFERECE = Fornecedor.TaxiDogModo.NAO_OFERECE


def local_(hora, minuto=0, dia=DIA):
    return datetime.datetime.combine(dia, datetime.time(hora, minuto), tzinfo=fuso_parede())



@pytest.fixture
def loja(agenda, relogio):
    """`tests/apoio_taxi_dog.py`: o A Fixo com taxi dog a R$ 40,00 no Centro e no
    Jardim; a Casa do tutor no Centro, a Vila fora da área e um endereço sem bairro."""
    return montar_loja(agenda)


def _item(loja, pet, hora, minuto=0, dia=DIA, profissional=None):
    return ItemFixo(
        pet=pet,
        inicio=local_(hora, minuto, dia),
        servicos=[loja.banho],
        profissional=profissional or loja.profissional_a,
    )


def _contagem():
    return Reserva.objects.count(), Agendamento.objects.count()


# ─── A declaração: CHECKs no banco ───


@pytest.mark.django_db
@pytest.mark.parametrize(
    "modo, preco",
    [(COM_TAXA, None), (COM_TAXA, 0), (INCLUSO, 4000), (INCLUSO, 0), (NAO_OFERECE, 4000)],
    ids=["com_taxa_sem_preco", "com_taxa_a_zero", "incluso_com_preco", "incluso_a_zero", "nao_oferece_com_preco"],
)
def test_preco_do_taxi_dog_existe_so_com_taxa_e_maior_que_zero(duas_empresas, modo, preco):
    """§4.9 — três estados, cada um com uma forma só: "incluso" nunca é "com taxa a
    R$ 0,00", e preço esquecido em quem não cobra não vira cobrança depois."""
    f = duas_empresas.fornecedor_a_fixo

    with deve_falhar_com(CheckViolation, "fornecedor_taxi_dog_preco_so_com_taxa"):
        Fornecedor.objects.filter(pk=f.pk).update(
            taxi_dog_modo=modo, taxi_dog_preco_centavos=preco, deslocamento_medio_minutos=20
        )


@pytest.mark.django_db
@pytest.mark.parametrize("modo, preco", [(COM_TAXA, 4000), (INCLUSO, None), (NAO_OFERECE, None)])
def test_controle_as_tres_formas_validas_da_declaracao(duas_empresas, modo, preco):
    f = duas_empresas.fornecedor_a_fixo

    declarar(f, modo, preco)

    assert (f.taxi_dog_modo, f.taxi_dog_preco_centavos) == (modo, preco)


@pytest.mark.django_db
def test_pet_shop_existente_nasce_sem_taxi_dog(duas_empresas):
    """Coluna nova com padrão, sem backfill: ninguém passa a oferecer sem declarar."""
    f = Fornecedor.objects.get(pk=duas_empresas.fornecedor_a_fixo.pk)

    assert (f.taxi_dog_modo, f.taxi_dog_preco_centavos) == (NAO_OFERECE, None)


@pytest.mark.django_db
def test_oferecer_taxi_dog_exige_pet_shop(duas_empresas):
    """O Pet Móvel não tem taxi dog: a van é o pet shop (§3.9.2)."""
    with deve_falhar_com(CheckViolation, "fornecedor_taxi_dog_so_no_fixo_com_deslocamento"):
        Fornecedor.objects.filter(pk=duas_empresas.fornecedor_a_movel.pk).update(
            taxi_dog_modo=INCLUSO, deslocamento_medio_minutos=20
        )


@pytest.mark.django_db
def test_oferecer_taxi_dog_exige_o_deslocamento_medio(duas_empresas):
    """Sem o deslocamento, a antecedência com taxi dog não tem como somar (§3.5.7)."""
    with deve_falhar_com(CheckViolation, "fornecedor_taxi_dog_so_no_fixo_com_deslocamento"):
        Fornecedor.objects.filter(pk=duas_empresas.fornecedor_a_fixo.pk).update(
            taxi_dog_modo=INCLUSO, deslocamento_medio_minutos=None
        )


# ─── A declaração: as duas portas do Admin ───


@pytest.fixture
def request_de_superuser(db):
    request = RequestFactory().get("/admin/")
    request.user = get_user_model().objects.create_superuser(username="root")  # sem senha: ninguém loga aqui
    return request


def _dados_do_fornecedor(fornecedor, **mudancas):
    """O POST do formulário do Admin com o que está no banco, mais as mudanças —
    `None` vira campo vazio, como o navegador manda."""
    dados = {**model_to_dict(fornecedor), **mudancas}
    dados.pop("id", None)
    return {campo: ("" if valor is None else valor) for campo, valor in dados.items()}


@pytest.mark.django_db
@pytest.mark.parametrize(
    "mudancas, campo",
    [
        ({"taxi_dog_modo": COM_TAXA, "taxi_dog_preco_centavos": None}, "taxi_dog_preco_centavos"),
        ({"taxi_dog_modo": COM_TAXA, "taxi_dog_preco_centavos": 0}, "taxi_dog_preco_centavos"),
        ({"taxi_dog_modo": INCLUSO, "taxi_dog_preco_centavos": 4000}, "taxi_dog_preco_centavos"),
        ({"taxi_dog_modo": NAO_OFERECE, "taxi_dog_preco_centavos": 4000}, "taxi_dog_preco_centavos"),
        ({"taxi_dog_modo": INCLUSO, "deslocamento_medio_minutos": None}, "deslocamento_medio_minutos"),
    ],
    ids=["com_taxa_sem_preco", "com_taxa_a_zero", "incluso_com_preco", "nao_oferece_com_preco", "sem_deslocamento"],
)
def test_tela_do_fornecedor_no_admin_acusa_a_declaracao_no_campo(duas_empresas, request_de_superuser, mudancas, campo):
    f = duas_empresas.fornecedor_a_fixo
    declarar(f, NAO_OFERECE, deslocamento=20)
    Form = admin.site._registry[Fornecedor].get_form(request_de_superuser, f)

    form = Form(_dados_do_fornecedor(f, **mudancas), instance=f)

    assert not form.is_valid()
    assert campo in form.errors, form.errors


@pytest.mark.django_db
def test_tela_do_fornecedor_no_admin_acusa_pet_movel_com_taxi_dog(duas_empresas, request_de_superuser):
    f = duas_empresas.fornecedor_a_movel
    Form = admin.site._registry[Fornecedor].get_form(request_de_superuser, f)

    form = Form(
        _dados_do_fornecedor(f, taxi_dog_modo=INCLUSO, deslocamento_medio_minutos=20), instance=f
    )

    assert not form.is_valid()
    assert "tipo" in form.errors, form.errors


@pytest.mark.django_db
@pytest.mark.parametrize("modo, preco", [(COM_TAXA, 4000), (INCLUSO, None)])
def test_controle_tela_do_fornecedor_no_admin_grava_a_declaracao_valida(
    duas_empresas, request_de_superuser, modo, preco
):
    f = duas_empresas.fornecedor_a_fixo
    tela = admin.site._registry[Fornecedor]
    form = tela.get_form(request_de_superuser, f)(
        _dados_do_fornecedor(f, taxi_dog_modo=modo, taxi_dog_preco_centavos=preco, deslocamento_medio_minutos=20),
        instance=f,
    )
    assert form.is_valid(), form.errors

    tela.save_model(request_de_superuser, form.save(commit=False), form, change=True)

    f.refresh_from_db()
    assert (f.taxi_dog_modo, f.taxi_dog_preco_centavos) == (modo, preco)


def _formset_da_empresa(request, empresa, fornecedor, **mudancas):
    """O inline de fornecedores da tela da Empresa — só os campos que ele mostra."""
    FormSet = FornecedorInline(Empresa, admin.site).get_formset(request, empresa)
    prefixo = FormSet.get_default_prefix()
    dados = {
        f"{prefixo}-TOTAL_FORMS": "1",
        f"{prefixo}-INITIAL_FORMS": "1",
        f"{prefixo}-MIN_NUM_FORMS": "0",
        f"{prefixo}-MAX_NUM_FORMS": "1000",
        f"{prefixo}-0-id": str(fornecedor.pk),
        f"{prefixo}-0-empresa": str(empresa.pk),
    }
    for campo in FornecedorInline.fields:
        valor = mudancas.get(campo, getattr(fornecedor, campo))
        if isinstance(valor, bool):
            if valor:
                dados[f"{prefixo}-0-{campo}"] = "on"
            continue
        dados[f"{prefixo}-0-{campo}"] = "" if valor is None else str(valor)
    return FormSet(dados, instance=empresa)


@pytest.mark.django_db
def test_inline_da_empresa_acusa_virar_pet_movel_com_taxi_dog_e_nao_da_500(duas_empresas, request_de_superuser):
    """A outra porta: a tela da Empresa não mostra o taxi dog, mas mostra o `tipo`.
    Trocar para Pet Móvel um Pet Shop que oferece taxi dog é recusado no campo —
    sem a mensagem, o CHECK estouraria no `save()` (500). Controle: sem taxi dog, a
    mesma troca passa."""
    d = duas_empresas
    declarar(d.fornecedor_a_fixo, INCLUSO)

    com_taxi_dog = _formset_da_empresa(
        request_de_superuser, d.empresa_a, d.fornecedor_a_fixo, tipo=Fornecedor.Tipo.MOVEL, duracao_vaga_minutos=60
    )
    assert not com_taxi_dog.is_valid()
    assert "tipo" in com_taxi_dog.errors[0], com_taxi_dog.errors

    declarar(d.fornecedor_a_fixo, NAO_OFERECE)
    sem_taxi_dog = _formset_da_empresa(
        request_de_superuser, d.empresa_a, d.fornecedor_a_fixo, tipo=Fornecedor.Tipo.MOVEL, duracao_vaga_minutos=60
    )
    assert sem_taxi_dog.is_valid(), sem_taxi_dog.errors


# ─── A reserva: CHECK ───


@pytest.mark.django_db
@pytest.mark.parametrize("taxi_dog, valor", [(True, None), (False, 0), (False, 4000)])
def test_valor_do_taxi_dog_na_reserva_existe_se_e_so_se_ha_taxi_dog(agenda, taxi_dog, valor):
    with deve_falhar_com(CheckViolation, "reserva_taxi_dog_com_valor"):
        Reserva.objects.filter(pk=agenda.reserva_a_fixo.pk).update(taxi_dog=taxi_dog, taxi_dog_valor_centavos=valor)


@pytest.mark.django_db
@pytest.mark.parametrize("taxi_dog, valor", [(True, 0), (True, 4000), (False, None)])
def test_controle_reserva_com_e_sem_taxi_dog(agenda, taxi_dog, valor):
    Reserva.objects.filter(pk=agenda.reserva_a_fixo.pk).update(taxi_dog=taxi_dog, taxi_dog_valor_centavos=valor)

    agenda.reserva_a_fixo.refresh_from_db()
    assert (agenda.reserva_a_fixo.taxi_dog, agenda.reserva_a_fixo.taxi_dog_valor_centavos) == (taxi_dog, valor)


# ─── A área: a regra única de busca, carrinho e reserva ───


@pytest.mark.django_db
def test_area_tem_so_bairro_ativo_de_quem_declara_taxi_dog(loja):
    """`modelagem-dados.md` §3.6.10: bairro ativo da `AtendimentoRegiao` TAXI_DOG, e
    a declaração no `Fornecedor` (G99). Linha antiga na cidade não conta (§3.8.3)."""
    AtendimentoRegiao.objects.create(fornecedor=loja.fornecedor, regiao=loja.regiao, tipo=AtendimentoRegiao.Tipo.TAXI_DOG)
    assert areas_de_taxi_dog([loja.fornecedor]) == {loja.fornecedor.pk: frozenset({loja.centro.pk, loja.jardim.pk})}

    Regiao.objects.filter(pk=loja.centro.pk).update(ativa=False)
    assert areas_de_taxi_dog([loja.fornecedor]) == {loja.fornecedor.pk: frozenset({loja.jardim.pk})}

    declarar(loja.fornecedor, NAO_OFERECE)
    assert areas_de_taxi_dog([loja.fornecedor]) == {}


@pytest.mark.django_db
def test_area_cobre_o_bairro_dela_e_nunca_a_cidade_nem_o_vizinho(loja):
    area = areas_de_taxi_dog([loja.fornecedor])[loja.fornecedor.pk]

    assert taxi_dog_cobre(area, loja.centro) is True
    assert taxi_dog_cobre(area, loja.vila) is False
    assert taxi_dog_cobre(area, loja.regiao) is False  # sem bairro
    assert taxi_dog_cobre(area, None) is False  # CEP fora das regiões curadas
    assert taxi_dog_cobre(frozenset(), loja.centro) is False


@pytest.mark.django_db
def test_valor_do_taxi_dog_e_o_preco_ou_zero_no_incluso(loja):
    assert valor_do_taxi_dog(loja.fornecedor) == 4000

    declarar(loja.fornecedor, INCLUSO)
    assert valor_do_taxi_dog(loja.fornecedor) == 0

    declarar(loja.fornecedor, NAO_OFERECE)
    with pytest.raises(ValueError):
        valor_do_taxi_dog(loja.fornecedor)


# ─── A reserva com taxi dog ───


@pytest.mark.django_db
def test_taxi_dog_e_cobrado_por_reserva_e_nao_por_pet(loja):
    """Dois pets, um taxi dog: R$ 40,00 uma vez, na `Reserva`. O valor de cada pet
    continua sendo só o dos serviços (§3.5.4)."""
    reserva = criar_reserva(
        loja.cliente,
        loja.fornecedor,
        [_item(loja, loja.pet, 10), _item(loja, loja.mel, 10, profissional=loja.profissional_a2)],
        endereco=loja.casa,
        taxi_dog=True,
    )

    reserva.refresh_from_db()
    assert (reserva.taxi_dog, reserva.taxi_dog_valor_centavos) == (True, 4000)
    assert sorted(reserva.agendamentos.values_list("valor_centavos", flat=True)) == [9000, 9000]


@pytest.mark.django_db
def test_taxi_dog_incluso_congela_zero(loja):
    declarar(loja.fornecedor, INCLUSO)

    reserva = criar_reserva(loja.cliente, loja.fornecedor, [_item(loja, loja.pet, 10)], endereco=loja.casa, taxi_dog=True)

    reserva.refresh_from_db()
    assert (reserva.taxi_dog, reserva.taxi_dog_valor_centavos) == (True, 0)


@pytest.mark.django_db
def test_taxi_dog_congela_o_valor_e_copia_o_endereco(loja):
    """§3.6.1, §4.7 — o preço novo do pet shop não muda a reserva já feita."""
    reserva = criar_reserva(loja.cliente, loja.fornecedor, [_item(loja, loja.pet, 10)], endereco=loja.casa, taxi_dog=True)

    declarar(loja.fornecedor, COM_TAXA, 6000)

    reserva.refresh_from_db()
    assert reserva.taxi_dog_valor_centavos == 4000
    assert (reserva.endereco_logradouro, reserva.endereco_numero, reserva.endereco_regiao) == (
        "Rua do Tutor",
        "10",
        loja.centro,
    )


@pytest.mark.django_db
def test_controle_sem_taxi_dog_a_reserva_nao_tem_valor_nem_endereco(loja):
    reserva = criar_reserva(loja.cliente, loja.fornecedor, [_item(loja, loja.pet, 10)])

    reserva.refresh_from_db()
    assert (reserva.taxi_dog, reserva.taxi_dog_valor_centavos, reserva.endereco_regiao) == (False, None, None)


def _recusa(loja, mensagem, **kwargs):
    """`criar_reserva` recusa com a mensagem, antes de qualquer lock e de qualquer
    INSERT: nada fica no banco."""
    antes = _contagem()
    with CaptureQueriesContext(connection) as capturadas, pytest.raises(ReservaInvalida) as excinfo:
        criar_reserva(loja.cliente, loja.fornecedor, [_item(loja, loja.pet, 10)], **kwargs)
    assert str(excinfo.value) == mensagem
    sqls = [consulta["sql"] for consulta in capturadas.captured_queries]
    assert not any("FOR UPDATE" in sql for sql in sqls)
    assert not any(sql.startswith("INSERT") for sql in sqls)
    assert _contagem() == antes


FORA_DA_AREA = "O taxi dog deste pet shop não busca no endereço escolhido."


@pytest.mark.django_db
def test_endereco_em_bairro_fora_da_area_e_recusado(loja):
    _recusa(loja, FORA_DA_AREA, endereco=loja.na_vila, taxi_dog=True)


@pytest.mark.django_db
def test_endereco_em_bairro_inativo_da_area_nao_conta_como_coberto(loja):
    """O Centro está na área, mas desativado: não conta (§3.6.10). O Jardim segue
    ativo, então o pet shop continua oferecendo."""
    Regiao.objects.filter(pk=loja.centro.pk).update(ativa=False)
    loja.casa.regiao.refresh_from_db()

    _recusa(loja, FORA_DA_AREA, endereco=loja.casa, taxi_dog=True)


@pytest.mark.django_db
def test_bairro_da_area_de_outro_pet_shop_nao_vale_aqui(loja):
    """§16.1 — o Centro saiu da área do A Fixo e entrou na do B Fixo: a reserva no A
    recusa. O A continua oferecendo pelo Jardim."""
    AtendimentoRegiao.objects.filter(fornecedor=loja.fornecedor, regiao=loja.centro).delete()
    declarar(loja.fornecedor_b_fixo, COM_TAXA, 5000)
    AtendimentoRegiao.objects.create(
        fornecedor=loja.fornecedor_b_fixo, regiao=loja.centro, tipo=AtendimentoRegiao.Tipo.TAXI_DOG
    )

    _recusa(loja, FORA_DA_AREA, endereco=loja.casa, taxi_dog=True)


@pytest.mark.django_db
def test_endereco_sem_bairro_fica_fora_da_area(loja):
    """*"Meu bairro não está na lista"* (T-062): a região do endereço é a cidade."""
    _recusa(loja, FORA_DA_AREA, endereco=loja.sem_bairro, taxi_dog=True)


@pytest.mark.django_db
def test_taxi_dog_sem_endereco_e_recusado(loja):
    _recusa(loja, "Escolha o endereço onde o taxi dog vai buscar.", taxi_dog=True)


@pytest.mark.django_db
def test_endereco_de_outro_tutor_e_recusado_mesmo_dentro_da_area(loja):
    """§16.3 — o motorista iria à casa de outra pessoa, e o endereço dela ficaria
    copiado numa reserva que não é dela."""
    outro = PerfilCliente.objects.create(
        user=get_user_model().objects.create_user(username="vizinha"), telefone="11977776666"
    )
    endereco_da_vizinha = endereco_em(outro, loja.centro)

    _recusa(loja, "Esse endereço não é seu.", endereco=endereco_da_vizinha, taxi_dog=True)


@pytest.mark.django_db
def test_pet_shop_que_nao_oferece_recusa_o_taxi_dog_mesmo_com_area(loja):
    """A área sobrou, mas a declaração diz que não oferece (G99)."""
    declarar(loja.fornecedor, NAO_OFERECE)

    _recusa(loja, "Esse pet shop não faz taxi dog.", endereco=loja.casa, taxi_dog=True)


@pytest.mark.django_db
def test_pet_movel_recusa_o_taxi_dog(agenda, relogio):
    """O Pet Móvel não tem taxi dog: a van já vai até o tutor (§3.9.2)."""
    item = ItemMovel(pet=agenda.pet, parada=agenda.parada_a, servicos=[Servico.objects.get(slug="banho")])
    antes = _contagem()

    with pytest.raises(ReservaInvalida) as excinfo:
        criar_reserva(agenda.cliente, agenda.fornecedor_a_movel, [item], endereco=agenda.endereco, taxi_dog=True)

    assert str(excinfo.value) == "Esse pet shop não faz taxi dog."
    assert _contagem() == antes


@pytest.mark.django_db
def test_controle_fixo_sem_taxi_dog_continua_recusando_endereco(loja):
    """Sem taxi dog ninguém vai até o tutor: receber endereço segue sendo bug de quem chama."""
    with pytest.raises(ValueError, match="fixo"):
        criar_reserva(loja.cliente, loja.fornecedor, [_item(loja, loja.pet, 10)], endereco=loja.casa)


# ─── A antecedência soma o deslocamento (§3.5.7) ───


@pytest.mark.django_db
def test_antecedencia_com_taxi_dog_dentro_recusa_e_logo_depois_aceita(loja, relogio):
    """30 min + 20 de deslocamento: às 9h10 o primeiro início é 10h00, borda
    INCLUSIVA. Às 9h11 o mesmo 10h00 cai dentro da antecedência e é recusado."""
    relogio.momento = local_(9, 11, HOJE)
    antes = _contagem()
    with pytest.raises(ReservaInvalida) as excinfo:
        criar_reserva(
            loja.cliente, loja.fornecedor, [_item(loja, loja.pet, 10, dia=HOJE)], endereco=loja.casa, taxi_dog=True
        )
    assert str(excinfo.value) == "O agendamento com taxi dog precisa de pelo menos 50 minutos de antecedência."
    assert _contagem() == antes

    relogio.momento = local_(9, 10, HOJE)
    reserva = criar_reserva(
        loja.cliente, loja.fornecedor, [_item(loja, loja.pet, 10, dia=HOJE)], endereco=loja.casa, taxi_dog=True
    )
    assert reserva.agendamentos.get().inicio == local_(10, dia=HOJE)


@pytest.mark.django_db
def test_controle_sem_taxi_dog_a_antecedencia_continua_de_30_minutos(loja, relogio):
    relogio.momento = local_(9, 11, HOJE)

    assert criar_reserva(loja.cliente, loja.fornecedor, [_item(loja, loja.pet, 10, dia=HOJE)]).pk is not None


@pytest.mark.django_db
def test_antecedencia_com_taxi_dog_sem_deslocamento_e_bug_de_quem_chama(loja, relogio):
    """O CHECK garante o deslocamento em quem oferece; chegar aqui sem ele é bug, e
    levanta em vez de somar zero em silêncio (§4.23)."""
    loja.fornecedor.deslocamento_medio_minutos = None

    with pytest.raises(ValueError, match="deslocamento"):
        janela_de_antecedencia(loja.fornecedor, taxi_dog=True)
    with pytest.raises(ValueError, match="deslocamento"):
        janela_de_antecedencia(None, taxi_dog=True)


@pytest.mark.django_db
def test_janela_com_taxi_dog_soma_o_deslocamento_do_pet_shop(loja, relogio):
    sem, ultimo_sem = janela_de_antecedencia()
    com, ultimo_com = janela_de_antecedencia(loja.fornecedor, taxi_dog=True)

    assert com - sem == datetime.timedelta(minutes=20)
    assert ultimo_com == ultimo_sem  # o horizonte não muda


@pytest.mark.django_db
def test_a_grade_com_taxi_dog_comeca_onde_o_checkout_aceita(loja):
    """§4.18 — o mesmo número na grade e no checkout. Às 9h, sem taxi dog o primeiro
    início de hoje é 9h30; com taxi dog, 10h (9h50 arredondado à grade)."""
    pedidos = [(loja.pet, [loja.banho])]

    sem = horarios_reservaveis_fixo(loja.fornecedor, HOJE, pedidos)
    com = horarios_reservaveis_fixo(loja.fornecedor, HOJE, pedidos, taxi_dog=True)

    assert sem[0].inicio == local_(9, 30, HOJE)
    assert com[0].inicio == local_(10, dia=HOJE)
    passo = com[0].cabem[0]
    with pytest.raises(_Desfaz), transaction.atomic():
        criar_reserva(
            loja.cliente,
            loja.fornecedor,
            [ItemFixo(pet=passo.pet, inicio=passo.inicio, servicos=[loja.banho], profissional=passo.profissional)],
            endereco=loja.casa,
            taxi_dog=True,
        )
        raise _Desfaz
    with pytest.raises(ReservaInvalida, match="50 minutos"):
        criar_reserva(
            loja.cliente, loja.fornecedor, [_item(loja, loja.pet, 9, 30, dia=HOJE)], endereco=loja.casa, taxi_dog=True
        )


class _Desfaz(Exception):
    pass


# ─── O Admin da reserva: só leitura ───


@pytest.mark.django_db
def test_reserva_no_admin_mostra_o_taxi_dog_so_para_leitura(loja, client):
    reserva = criar_reserva(loja.cliente, loja.fornecedor, [_item(loja, loja.pet, 10)], endereco=loja.casa, taxi_dog=True)
    tela = admin.site._registry[Reserva]
    request = RequestFactory().get("/admin/")
    request.user = get_user_model().objects.create_superuser(username="root")

    assert not tela.has_add_permission(request)
    assert not tela.has_change_permission(request, reserva)
    assert not tela.has_delete_permission(request, reserva)
    assert {"taxi_dog", "taxi_dog_valor_centavos"} <= set(tela.get_readonly_fields(request, reserva))

    client.force_login(request.user)
    resposta = client.get(f"/admin/agendamentos/reserva/{reserva.pk}/change/")
    assert resposta.status_code == 200
    assert "4000" in resposta.content.decode()

    # Nem o superusuário grava pela tela: o POST é recusado e o valor não muda.
    post = client.post(
        f"/admin/agendamentos/reserva/{reserva.pk}/change/", {"taxi_dog": "on", "taxi_dog_valor_centavos": "1"}
    )
    assert post.status_code == 403
    reserva.refresh_from_db()
    assert reserva.taxi_dog_valor_centavos == 4000


# ─── P5 — a preferência de volta na reserva (G58, T-030) ───


@pytest.mark.django_db
def test_p5_a_volta_escolhida_fica_na_reserva_com_taxi_dog_e_dois_pets(loja):
    from agendamentos.models import VoltaDosPets

    dois = [_item(loja, loja.pet, 10), _item(loja, loja.mel, 10, profissional=loja.profissional_a2)]
    reserva = criar_reserva(
        loja.cliente, loja.fornecedor, dois, endereco=loja.casa, taxi_dog=True, volta_dos_pets=VoltaDosPets.SEPARADO
    )
    reserva.refresh_from_db()
    assert reserva.volta_dos_pets == VoltaDosPets.SEPARADO


@pytest.mark.django_db
def test_p5_sem_a_pergunta_fica_o_padrao_juntos(loja):
    """Um pet só, ou sem taxi dog, a pergunta não existe: vale *"juntos"*."""
    from agendamentos.models import VoltaDosPets

    um = criar_reserva(
        loja.cliente,
        loja.fornecedor,
        [_item(loja, loja.pet, 10)],
        endereco=loja.casa,
        taxi_dog=True,
        volta_dos_pets=VoltaDosPets.SEPARADO,
    )
    sem_taxi = criar_reserva(
        loja.cliente,
        loja.fornecedor,
        [_item(loja, loja.pet, 14), _item(loja, loja.mel, 14, profissional=loja.profissional_a2)],
        volta_dos_pets=VoltaDosPets.SEPARADO,
    )
    for reserva in (um, sem_taxi):
        reserva.refresh_from_db()
        assert reserva.volta_dos_pets == VoltaDosPets.JUNTOS
    with pytest.raises(ValueError):
        criar_reserva(loja.cliente, loja.fornecedor, [_item(loja, loja.pet, 16)], volta_dos_pets="TALVEZ")
