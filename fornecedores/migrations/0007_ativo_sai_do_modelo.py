# T-069 (§17.11.19 5a) — o status substituiu `Fornecedor.ativo`. Expand/contract
# (decidido em 09/12/2026, migration-segura): a coluna NÃO sai neste deploy.
#
# O Render roda `migrate` com a versão antiga ainda no ar; se a coluna saísse
# aqui, entre o `migrate` e a troca o código antigo consultaria uma coluna que
# não existe mais. Então, neste deploy:
#   - o MODELO esquece `ativo` (estado) — nenhum código novo lê nem escreve;
#   - o BANCO mantém a coluna e ganha DEFAULT false, para o INSERT do código novo
#     (que não manda `ativo`) passar o NOT NULL. `false`, e não `true`: um
#     fornecedor criado daqui em diante nasce RASCUNHO, e se a versão antiga
#     voltasse ao ar (rollback) ele não apareceria na busca dela — falha fechado.
# O DROP COLUMN é a T-085 (contract), num deploy seguinte, quando nenhum código no
# ar lê a coluna. Migration própria, e não o fim da 0006: o backfill da 0006 deixa
# eventos de FK adiados, e o Postgres recusa ALTER TABLE na mesma transação.

from django.db import migrations


class Migration(migrations.Migration):

    dependencies = [
        ("fornecedores", "0006_status_cnpj_pendentes_historico"),
    ]

    operations = [
        migrations.SeparateDatabaseAndState(
            database_operations=[
                migrations.RunSQL(
                    sql='ALTER TABLE "fornecedores_fornecedor" ALTER COLUMN "ativo" SET DEFAULT false;',
                    reverse_sql='ALTER TABLE "fornecedores_fornecedor" ALTER COLUMN "ativo" DROP DEFAULT;',
                ),
            ],
            state_operations=[
                migrations.RemoveField(
                    model_name="fornecedor",
                    name="ativo",
                ),
            ],
        ),
    ]
