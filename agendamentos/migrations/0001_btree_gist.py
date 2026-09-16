from django.contrib.postgres.operations import BtreeGistExtension
from django.db import migrations


class Migration(migrations.Migration):
    """G34 — o banco de teste (`test_<dbname>`) nasce do `template1`, sem o
    init script do Docker; a extensão precisa existir ANTES da primeira
    exclusion constraint (0002): `profissional_id WITH =` num índice GiST só
    funciona com `btree_gist`. Onde a extensão já existe (dev, produção com
    init próprio) a operação não faz nada — ela consulta `pg_extension` antes
    de rodar `CREATE EXTENSION IF NOT EXISTS`.
    """

    initial = True

    dependencies = []

    operations = [
        BtreeGistExtension(),
    ]
