# T-092 — contract do expand/contract da T-091 (G134): a coluna `funcao` sai do
# banco.
#
# A 0013 (T-091) já tirou `funcao` do ESTADO do modelo e deixou a coluna no
# banco, nula e sem leitor, porque o Render roda `migrate` com a versão antiga
# ainda no ar. Esta migration só pode ir ao ar num deploy DEPOIS do da T-091 —
# nunca no mesmo: aí nenhum código no ar lê a coluna. (Como a 0008 fez para a
# `ativo` da T-069/T-085.)
#
# Só banco, sem `state_operations`: o estado já não tem o campo desde a 0013.
# A coluna não tem índice nem CHECK próprios (0001: CharField com choices), e
# nenhum SQL cru (trigger, view) a lê — o DROP não leva nada junto.
#
# Volta: recria a coluna como a 0013 a deixou (`varchar(6)`, nula, sem DEFAULT)
# e a recompõe pelos booleanos — quem atende → ATENDE; o resto → DIRIGE —, a
# mesma regra do caminho de volta da 0013. Quem tem as duas funções volta como
# ATENDE: a versão antiga não sabe representar as duas. A 0013, voltando,
# recompõe de novo e devolve o NOT NULL.

from django.db import migrations

TABELA = '"fornecedores_profissional"'


class Migration(migrations.Migration):

    dependencies = [
        ("fornecedores", "0013_profissional_funcoes_nao_exclusivas"),
    ]

    operations = [
        migrations.RunSQL(
            sql=f'ALTER TABLE {TABELA} DROP COLUMN "funcao";',
            reverse_sql=[
                f'ALTER TABLE {TABELA} ADD COLUMN "funcao" varchar(6) NULL;',
                f"UPDATE {TABELA} SET \"funcao\" = CASE WHEN \"atende\" THEN 'ATENDE' ELSE 'DIRIGE' END;",
            ],
        ),
    ]
