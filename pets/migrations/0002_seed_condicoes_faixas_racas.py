import datetime

from django.db import migrations

# Fechado em 12/09/2026 (Thábata, médica-veterinária) — ver §3.3.2 do
# architecture.md e §2 do catalogo-servicos.md (fonte da verdade de porte).
VIGENCIA_INICIO = datetime.date(2026, 9, 12)

CONDICOES = [
    ("AGRESSIVO", "Agressivo"),
    ("IDOSO", "Idoso"),
    ("NECESSIDADES_ESPECIAIS", "Necessidades especiais"),
]

# Intervalo MEIO-ABERTO: peso_min_kg inclusivo, peso_max_kg exclusivo,
# None = sem teto. 9,99 é PEQUENO; 10,00 é MEDIO — sem exceção na última
# faixa. `catalogo-servicos.md` §2 é a fonte da verdade destes números.
FAIXAS_PESO_PORTE = [
    ("CAO", "MINI", 0, 5),
    ("CAO", "PEQUENO", 5, 10),
    ("CAO", "MEDIO", 10, 25),
    ("CAO", "GRANDE", 25, 45),
    ("CAO", "GIGANTE", 45, None),
    ("GATO", "PEQUENO", 0, 4),
    ("GATO", "MEDIO", 4, 7),
    ("GATO", "GRANDE", 7, None),
]

# ⚠️ MINI, PEQUENO e MEDIO de cão coincidirem em 10 anos é INTENCIONAL e
# validado clinicamente — Thábata, médica-veterinária, 12/09/2026. Cinco
# linhas de cão, três degraus (10 · 8 · 7): quem for "corrigir" isso depois
# precisa saber que foi validado assim. O gato dar 10 nos três portes é a
# mesma coisa — a idade de idoso do gato não varia por porte (AAFP).
IDADES_IDOSO = [
    ("CAO", "MINI", 10),
    ("CAO", "PEQUENO", 10),
    ("CAO", "MEDIO", 10),
    ("CAO", "GRANDE", 8),
    ("CAO", "GIGANTE", 7),
    ("GATO", "PEQUENO", 10),
    ("GATO", "MEDIO", 10),
    ("GATO", "GRANDE", 10),
]

# Lista enxuta de raças comuns no Brasil, revisada raça por raça pela Thábata
# (médica-veterinária) em 12/09/2026. `pelagem_sugerida=None` em SRD (cão e
# gato) é deliberado: a pelagem decide quais serviços existem, e a pelagem do
# vira-lata varia demais para um palpite bom — o tutor declara no cadastro.
# Ampliar com dado do piloto: gatilho §7 do architecture.md, junto do G5.
RACAS = [
    # CÃO — CURTO
    ("Labrador Retriever", "CAO", "CURTO"),
    ("Beagle", "CAO", "CURTO"),
    ("Pug", "CAO", "CURTO"),
    ("Boxer", "CAO", "CURTO"),
    ("Pinscher", "CAO", "CURTO"),
    ("Chihuahua", "CAO", "CURTO"),
    ("Dálmata", "CAO", "CURTO"),
    ("Rottweiler", "CAO", "CURTO"),
    ("Bulldog Francês", "CAO", "CURTO"),
    ("Bulldog Inglês", "CAO", "CURTO"),
    ("Dachshund", "CAO", "CURTO"),
    ("Pit Bull", "CAO", "CURTO"),
    ("Fox Paulistinha (Terrier Brasileiro)", "CAO", "CURTO"),
    # CÃO — DUPLO
    ("Pastor Alemão", "CAO", "DUPLO"),
    ("Golden Retriever", "CAO", "DUPLO"),
    ("Husky Siberiano", "CAO", "DUPLO"),
    ("Spitz Alemão (Lulu da Pomerânia)", "CAO", "DUPLO"),
    ("Chow-Chow", "CAO", "DUPLO"),
    ("Akita", "CAO", "DUPLO"),
    ("Border Collie", "CAO", "DUPLO"),
    # CÃO — LONGO
    ("Shih Tzu", "CAO", "LONGO"),
    ("Maltês", "CAO", "LONGO"),
    ("Lhasa Apso", "CAO", "LONGO"),
    ("Yorkshire Terrier", "CAO", "LONGO"),
    ("Cocker Spaniel", "CAO", "LONGO"),
    # CÃO — ENCARACOLADO
    ("Poodle", "CAO", "ENCARACOLADO"),
    ("Bichon Frisé", "CAO", "ENCARACOLADO"),
    # CÃO — DURO
    ("Schnauzer", "CAO", "DURO"),
    ("Fox Terrier", "CAO", "DURO"),
    ("West Highland White Terrier", "CAO", "DURO"),
    # CÃO — sem sugestão
    ("SRD", "CAO", None),
    ("Outro", "CAO", None),
    # GATO — CURTO
    ("Siamês", "GATO", "CURTO"),
    ("British Shorthair", "GATO", "CURTO"),
    ("Bengal", "GATO", "CURTO"),
    # GATO — LONGO
    ("Persa", "GATO", "LONGO"),
    ("Maine Coon", "GATO", "LONGO"),
    ("Ragdoll", "GATO", "LONGO"),
    ("Norueguês da Floresta", "GATO", "LONGO"),
    ("Angorá Turco", "GATO", "LONGO"),
    # GATO — sem sugestão
    ("SRD", "GATO", None),
    ("Outro", "GATO", None),
]


def seed(apps, schema_editor):
    CondicaoPet = apps.get_model("pets", "CondicaoPet")
    FaixaPesoPorte = apps.get_model("pets", "FaixaPesoPorte")
    IdadeIdosoPorPorte = apps.get_model("pets", "IdadeIdosoPorPorte")
    Raca = apps.get_model("pets", "Raca")

    CondicaoPet.objects.bulk_create(CondicaoPet(slug=slug, nome=nome) for slug, nome in CONDICOES)

    FaixaPesoPorte.objects.bulk_create(
        FaixaPesoPorte(
            especie=especie,
            porte=porte,
            peso_min_kg=peso_min,
            peso_max_kg=peso_max,
            vigencia_inicio=VIGENCIA_INICIO,
        )
        for especie, porte, peso_min, peso_max in FAIXAS_PESO_PORTE
    )

    IdadeIdosoPorPorte.objects.bulk_create(
        IdadeIdosoPorPorte(
            especie=especie,
            porte=porte,
            idade_anos=idade_anos,
            vigencia_inicio=VIGENCIA_INICIO,
        )
        for especie, porte, idade_anos in IDADES_IDOSO
    )

    Raca.objects.bulk_create(
        Raca(nome=nome, especie=especie, pelagem_sugerida=pelagem)
        for nome, especie, pelagem in RACAS
    )


def remover(apps, schema_editor):
    CondicaoPet = apps.get_model("pets", "CondicaoPet")
    FaixaPesoPorte = apps.get_model("pets", "FaixaPesoPorte")
    IdadeIdosoPorPorte = apps.get_model("pets", "IdadeIdosoPorPorte")
    Raca = apps.get_model("pets", "Raca")

    CondicaoPet.objects.filter(slug__in=[slug for slug, _ in CONDICOES]).delete()
    FaixaPesoPorte.objects.filter(vigencia_inicio=VIGENCIA_INICIO).delete()
    IdadeIdosoPorPorte.objects.filter(vigencia_inicio=VIGENCIA_INICIO).delete()
    Raca.objects.filter(nome__in=[nome for nome, _, _ in RACAS]).delete()


class Migration(migrations.Migration):

    dependencies = [
        ("pets", "0001_initial"),
    ]

    operations = [
        migrations.RunPython(seed, remover),
    ]
