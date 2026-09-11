import uuid

import pytest
from django.db import connection
from django.test.utils import isolate_apps

from nucleo.models import ModeloBase, ModeloImutavel
from nucleo.tempo import agora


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
