# T-014 — `Usuario.uuid`, passo 2 de 3: um uuid por login que já existe. Só preenche o que
# está nulo — não apaga nem reescreve nada (migration-segura).

import uuid

from django.db import migrations


def preencher_uuid(apps, schema_editor):
    Usuario = apps.get_model("contas", "Usuario")
    for usuario in Usuario.objects.filter(uuid__isnull=True).only("pk"):
        usuario.uuid = uuid.uuid4()
        usuario.save(update_fields=["uuid"])


class Migration(migrations.Migration):

    dependencies = [
        ("contas", "0007_usuario_uuid_nulo"),
    ]

    operations = [
        migrations.RunPython(preencher_uuid, migrations.RunPython.noop),
    ]
