# T-085 — contract do expand/contract da T-069 (decidido em 09/12/2026, Dúvida 2
# do PR #117): a coluna `ativo` sai do banco.
#
# A 0007 (T-069) já tirou `ativo` do ESTADO do modelo e deixou a coluna no banco,
# com DEFAULT false e sem leitor, porque o Render roda `migrate` com a versão
# antiga ainda no ar. Esta migration só pode ir ao ar num deploy DEPOIS do da
# T-069 — nunca no mesmo: aí nenhum código no ar lê a coluna.
#
# Só banco, sem `state_operations`: o estado já não tem o campo desde a 0007.
#
# Volta: recria a coluna como ela era depois da 0007 (`boolean NOT NULL DEFAULT
# false`) e a recompõe pelo status — `APROVADO` → true, o resto → false —, a
# mesma regra do caminho de volta da 0006. A 0007, voltando, tira o DEFAULT.

from django.db import migrations

TABELA = '"fornecedores_fornecedor"'


class Migration(migrations.Migration):

    dependencies = [
        ("fornecedores", "0007_ativo_sai_do_modelo"),
    ]

    operations = [
        migrations.RunSQL(
            sql=f'ALTER TABLE {TABELA} DROP COLUMN "ativo";',
            reverse_sql=[
                f'ALTER TABLE {TABELA} ADD COLUMN "ativo" boolean NOT NULL DEFAULT false;',
                f"UPDATE {TABELA} SET \"ativo\" = (\"status\" = 'APROVADO');",
            ],
        ),
    ]
