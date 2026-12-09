# T-069 (§17.11.19 5a) — o status substituiu `Fornecedor.ativo`; os dois não
# convivem. Migration própria, e não o fim da 0006: cada migration é uma
# transação, e o backfill da 0006 deixa eventos de FK adiados que fariam o
# Postgres recusar este ALTER TABLE na mesma transação. O caminho de volta
# recria a coluna com padrão True, e a 0006 reversa a recompõe pelo status.

from django.db import migrations


class Migration(migrations.Migration):

    dependencies = [
        ("fornecedores", "0006_status_cnpj_pendentes_historico"),
    ]

    operations = [
        migrations.RemoveField(
            model_name="fornecedor",
            name="ativo",
        ),
    ]
