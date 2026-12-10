# T-014 — `Usuario.uuid`, passo 1 de 3: o campo entra nulo, sem `unique` e SEM default. Os
# três passos são o caminho da documentação do Django para um campo único com default
# chamável numa tabela com linhas ("Migrations that add unique fields"). Sem default aqui
# porque o `AddField` calcula o `uuid4()` uma vez só e daria o mesmo uuid a todas as linhas
# que já existem; nulas, o passo 2 dá um para cada.

from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ("contas", "0006_conta_tutor_unicidade"),
    ]

    operations = [
        migrations.AddField(
            model_name="usuario",
            name="uuid",
            field=models.UUIDField(editable=False, null=True),
        ),
    ]
