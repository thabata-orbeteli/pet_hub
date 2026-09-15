from django.db import migrations

# `catalogo-servicos.md` §5.7 — a tabela semente inteira. Nada além disto é
# bloqueado pela plataforma; o resto é NAO_OFERECE do fornecedor (§5).
BLOQUEIOS = [
    ("tosa-maquina", "CAO", "CURTO", "não há comprimento a reduzir"),
    ("tosa-maquina", "CAO", "DUPLO", "corta na raiz, atinge o subpelo e prejudica a termorregulação"),
    ("tosa-maquina", "CAO", "DURO", "amolece o pelo e desbota a cor de forma permanente"),
    ("tosa-maquina", "GATO", "CURTO", "não há comprimento a reduzir"),
    ("tosa-tesoura", "CAO", "CURTO", "não há comprimento a modelar"),
    ("tosa-tesoura", "GATO", "CURTO", "não há comprimento a modelar"),
]


def seed(apps, schema_editor):
    Servico = apps.get_model("catalogo", "Servico")
    AplicabilidadeServico = apps.get_model("catalogo", "AplicabilidadeServico")
    for slug, especie, pelagem, motivo in BLOQUEIOS:
        AplicabilidadeServico.objects.get_or_create(
            servico=Servico.objects.get(slug=slug),
            especie=especie,
            pelagem=pelagem,
            defaults={"motivo": motivo},
        )


def remover(apps, schema_editor):
    AplicabilidadeServico = apps.get_model("catalogo", "AplicabilidadeServico")
    slugs = {slug for slug, _, _, _ in BLOQUEIOS}
    AplicabilidadeServico.objects.filter(servico__slug__in=slugs).delete()


class Migration(migrations.Migration):

    dependencies = [
        ("catalogo", "0003_aplicabilidadeservico"),
    ]

    operations = [
        migrations.RunPython(seed, remover),
    ]
