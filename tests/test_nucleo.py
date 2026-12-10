import datetime
import uuid

import pytest
from django.db import connection
from django.test.utils import isolate_apps

from nucleo.models import ModeloBase, ModeloImutavel
from nucleo.parametros import REGISTRO, ParametroDesconhecido, parametro
from nucleo.tempo import agora, hoje_parede, hora_parede, instante_local
from tests.apoio_agenda import AGORA, HOJE


@isolate_apps("nucleo")
@pytest.mark.django_db
def test_modelo_base_ganha_uuid_e_timestamps():
    class ModeloDeTeste(ModeloBase):
        class Meta:
            app_label = "nucleo"

    with connection.schema_editor() as schema_editor:
        schema_editor.create_model(ModeloDeTeste)
    try:
        instancia = ModeloDeTeste.objects.create()

        assert isinstance(instancia.uuid, uuid.UUID)
        assert instancia.criado_em is not None
        assert instancia.atualizado_em is not None
    finally:
        with connection.schema_editor() as schema_editor:
            schema_editor.delete_model(ModeloDeTeste)


@isolate_apps("nucleo")
@pytest.mark.django_db
def test_dois_objetos_nunca_compartilham_uuid():
    class ModeloDeTeste(ModeloBase):
        class Meta:
            app_label = "nucleo"

    with connection.schema_editor() as schema_editor:
        schema_editor.create_model(ModeloDeTeste)
    try:
        primeiro = ModeloDeTeste.objects.create()
        segundo = ModeloDeTeste.objects.create()

        assert primeiro.uuid != segundo.uuid
    finally:
        with connection.schema_editor() as schema_editor:
            schema_editor.delete_model(ModeloDeTeste)


def test_modelo_imutavel_nao_tem_atualizado_em():
    campos = {campo.name for campo in ModeloImutavel._meta.get_fields()}

    assert "atualizado_em" not in campos
    assert "criado_em" in campos
    assert "uuid" in campos


def test_agora_devolve_datetime_com_timezone_em_utc():
    momento = agora()

    assert momento.tzinfo is not None
    assert momento.utcoffset().total_seconds() == 0


def test_fixture_relogio_congela_agora_e_hoje_parede_juntos(relogio):
    """G42 — a armadilha era congelar a ligação `agora` que um módulo importou:
    `agora()` parava e `hoje_parede()`, que resolve `agora` dentro de
    `nucleo.tempo`, seguia no relógio de verdade. A fixture patcha a FONTE, e é
    este teste que recusa a volta — se alguém trocar o ponto de patch por um
    nome de módulo, `hoje_parede()` descongela e a segunda metade fica vermelha.
    """
    assert agora() == AGORA
    assert hoje_parede() == HOJE

    outro_dia = datetime.date(2027, 3, 4)
    relogio.momento = instante_local(outro_dia, datetime.time(9))

    assert agora() == relogio.momento
    assert hoje_parede() == outro_dia


@pytest.mark.parametrize(
    "instante_utc, texto",
    [
        (datetime.datetime(2026, 9, 21, 18, 0, tzinfo=datetime.UTC), "15h"),
        (datetime.datetime(2026, 9, 21, 18, 30, tzinfo=datetime.UTC), "15h30"),
        (datetime.datetime(2026, 9, 21, 12, 5, tzinfo=datetime.UTC), "9h05"),
    ],
)
def test_hora_parede_escreve_a_hora_local_como_o_dono_le(instante_utc, texto):
    """§4.3 — UTC no banco, America/Sao_Paulo (−3) na mensagem: 18h UTC é 15h."""
    assert hora_parede(instante_utc) == texto


# ─── Parâmetros de regra de negócio — §4.12, §10.9 (E2.4) ───


def test_parametro_devolve_o_valor_registrado():
    """3.5.7 — os dois da antecedência são os primeiros do registro; o terceiro
    é a tolerância de buraco entre pets da mesma reserva (`multiplos-pets.md`
    §3.3), e **zero é valor, não "desligado"**: encostados ou simultâneos."""
    assert parametro("ANTECEDENCIA_MINIMA_MINUTOS") == 30
    assert parametro("ANTECEDENCIA_MAXIMA_DIAS") == 30
    assert parametro("INTERVALO_MAXIMO_ENTRE_PETS_MINUTOS") == 0
    assert parametro("OBSERVACAO_MAX_CARACTERES") == 500
    assert parametro("FAIXA_HORARIO_MINUTOS") == 10
    assert parametro("CANCELAMENTO_SEM_CUSTO_HORAS") == 4  # cancelamentos.md §3 (T-016)


def test_horizonte_minimo_cabe_dentro_da_antecedencia_maxima():
    """T-018 — o alarme olha até hoje + HORIZONTE_MINIMO_DIAS, e o gerador vai
    até hoje + ANTECEDENCIA_MAXIMA_DIAS: se o mínimo alcançar o máximo, o
    alarme dispara todo dia para todo móvel. A diferença é a folga do gerador
    diário."""
    assert parametro("HORIZONTE_MINIMO_DIAS") < parametro("ANTECEDENCIA_MAXIMA_DIAS")


def test_parametro_desconhecido_e_erro_barulhento():
    """§4.23 — nome fora do registro é bug de quem chama, nunca um default."""
    with pytest.raises(ParametroDesconhecido):
        parametro("NAO_EXISTE")


def test_todo_parametro_aponta_a_secao_do_documento():
    """§4.12 — o registro é a fonte, e cada valor diz onde o documento o fecha."""
    assert REGISTRO
    for nome, registrado in REGISTRO.items():
        assert "§" in registrado.secao, nome
        assert registrado.descricao, nome
