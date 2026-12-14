# G134 (13/12/2026) — a função do profissional deixa de ser exclusiva: a mesma
# pessoa pode atender e dirigir. `funcao` (ATENDE | DIRIGE) vira dois booleanos,
# `atende` e `dirige`, com o CHECK de "pelo menos uma".
#
# Expand/contract, como a T-069/T-085 (skill `migration-segura`): o Render roda
# `migrate` com a versão antiga ainda no ar, e nenhuma coluna sai neste deploy.
#   1. as duas colunas novas entram com `false` e são preenchidas pela `funcao`;
#   2. o CHECK entra depois do preenchimento (toda linha antiga tem uma função);
#   3. o MODELO esquece `funcao` (estado); o BANCO mantém a coluna, sem leitor,
#      e ela perde o NOT NULL — o INSERT do código novo não a manda. Uma pessoa
#      nova fica com `funcao` NULL: se a versão antiga voltasse ao ar (rollback),
#      `funcao = 'ATENDE'` não a acharia, e ela não entraria na capacidade — falha
#      fechado, a loja oferece menos, nunca um banhista que não existe.
# O DROP COLUMN é a T-092 (contract), num deploy seguinte.
#
# Janela conhecida: entre o `migrate` e a troca de versão, um profissional
# criado pelo código antigo (só o Admin, hoje) não manda `atende` nem `dirige` —
# o `AddField` tira o DEFAULT do banco depois de preencher as linhas — e o NOT
# NULL recusa: erro na tela, nunca dado errado. São minutos.
#
# Volta: a 3 recompõe `funcao` pelos booleanos (quem atende → ATENDE; o resto →
# DIRIGE) antes de devolver o NOT NULL. Quem tinha as duas funções volta como
# ATENDE — a única perda possível, e de um dado que a versão antiga não sabe
# representar.

from django.db import migrations, models

TABELA = '"fornecedores_profissional"'


class Migration(migrations.Migration):

    dependencies = [
        ("fornecedores", "0012_coordenada_da_loja"),
    ]

    operations = [
        migrations.AddField(
            model_name="profissional",
            name="atende",
            field=models.BooleanField(default=False, help_text="Dá banho e tosa.", verbose_name="atende"),
        ),
        migrations.AddField(
            model_name="profissional",
            name="dirige",
            field=models.BooleanField(
                default=False,
                help_text="Dirige o taxi dog (Pet Shop) ou a van (Pet Móvel).",
                verbose_name="dirige",
            ),
        ),
        migrations.RunSQL(
            sql=f"UPDATE {TABELA} SET \"atende\" = (\"funcao\" = 'ATENDE'), \"dirige\" = (\"funcao\" = 'DIRIGE');",
            reverse_sql=migrations.RunSQL.noop,
        ),
        migrations.AddConstraint(
            model_name="profissional",
            constraint=models.CheckConstraint(
                condition=models.Q(("atende", True), ("dirige", True), _connector="OR"),
                name="profissional_tem_funcao",
                violation_error_message="Marque o que a pessoa faz: atende, dirige ou as duas coisas.",
            ),
        ),
        migrations.SeparateDatabaseAndState(
            database_operations=[
                migrations.RunSQL(
                    sql=f'ALTER TABLE {TABELA} ALTER COLUMN "funcao" DROP NOT NULL;',
                    reverse_sql=[
                        f"UPDATE {TABELA} SET \"funcao\" = CASE WHEN \"atende\" THEN 'ATENDE' ELSE 'DIRIGE' END;",
                        f'ALTER TABLE {TABELA} ALTER COLUMN "funcao" SET NOT NULL;',
                    ],
                ),
            ],
            state_operations=[
                migrations.RemoveField(model_name="profissional", name="funcao"),
            ],
        ),
    ]
