from django.db import migrations

# `catalogo-servicos.md` §5.7 — os quatro textos exibidos ao tutor (T-037). Todo
# motivo começa com maiúscula e termina com ponto; a 0004 guardava frases curtas
# em minúscula. As duas linhas de gato (`CURTO`, máquina e tesoura) usam os mesmos
# textos do cão curto. Só o texto muda: nenhuma linha nasce nem some.
MOTIVOS = {
    ("tosa-maquina", "CURTO"): "Pelo curto não tem comprimento para cortar na máquina.",
    ("tosa-maquina", "DUPLO"): "A máquina corta o subpelo e prejudica o pelo e a regulação de temperatura.",
    ("tosa-maquina", "DURO"): "A máquina amolece e desbota o pelo duro de forma permanente.",
    ("tosa-tesoura", "CURTO"): "Pelo curto não tem comprimento para modelar na tesoura.",
}

# O texto que a 0004 gravou, para `reverse` — o mesmo por (serviço, pelagem) em cão e gato.
MOTIVOS_ANTIGOS = {
    ("tosa-maquina", "CURTO"): "não há comprimento a reduzir",
    ("tosa-maquina", "DUPLO"): "corta na raiz, atinge o subpelo e prejudica a termorregulação",
    ("tosa-maquina", "DURO"): "amolece o pelo e desbota a cor de forma permanente",
    ("tosa-tesoura", "CURTO"): "não há comprimento a modelar",
}


def _trocar(textos, apps):
    AplicabilidadeServico = apps.get_model("catalogo", "AplicabilidadeServico")
    for (slug, pelagem), motivo in textos.items():
        AplicabilidadeServico.objects.filter(servico__slug=slug, pelagem=pelagem).update(motivo=motivo)


def reescrever(apps, schema_editor):
    _trocar(MOTIVOS, apps)


def restaurar(apps, schema_editor):
    _trocar(MOTIVOS_ANTIGOS, apps)


class Migration(migrations.Migration):

    dependencies = [
        ("catalogo", "0006_precoservico"),
    ]

    operations = [
        migrations.RunPython(reescrever, restaurar),
    ]
