# T-014 — `Usuario.uuid`, passo 3 de 3: com todas as linhas preenchidas, o campo vira
# `NOT NULL` e único — a mesma definição do `ModeloBase.uuid`.

import uuid

from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ("contas", "0008_usuario_uuid_preencher"),
    ]

    operations = [
        migrations.AlterField(
            model_name="usuario",
            name="uuid",
            field=models.UUIDField(default=uuid.uuid4, editable=False, unique=True),
        ),
    ]
