from django.db import migrations

# `catalogo-servicos.md` §1 — catálogo fechado da plataforma.
# Ordem em múltiplos de 10 para caber serviço novo no meio sem renumerar.
SERVICOS = [
    (
        10,
        "banho",
        "Banho",
        "Lavagem completa: shampoo, condicionador quando aplicável, secagem e "
        "escovação. É o serviço-base — a maioria dos outros é vendida junto com ele.",
    ),
    (
        20,
        "tosa-higienica",
        "Tosa higiênica",
        "Apara apenas as regiões íntimas: barriga, região genital e anal e entre os "
        "coxins das patas. Não altera o comprimento geral do pelo.",
    ),
    (
        30,
        "tosa-maquina",
        "Tosa na máquina",
        "Reduz o comprimento de todo o pelo com máquina, em altura uniforme definida "
        "pelo pente. É o que o mercado chama de tosa bebê, tosa verão ou tosa máquina.",
    ),
    (
        40,
        "tosa-tesoura",
        "Tosa na tesoura",
        "Corte executado majoritariamente à tesoura, preservando a estrutura do pelo. "
        "Cobre tanto o padrão estético da raça quanto o corte sem padrão de raça, como "
        "o ursinho do Spitz.",
    ),
    (
        50,
        "hidratacao",
        "Hidratação",
        "Máscara ou produto aplicado após o banho para repor lipídios e umidade do "
        "pelo. É adicional — praticamente nunca vendido sem banho.",
    ),
    (
        60,
        "desembolo",
        "Desembolo",
        "Remoção de nós e pelos embaraçados. Cobrado à parte porque o tempo depende de "
        "há quanto tempo o pet não é escovado, não do porte nem da raça.",
    ),
    (
        70,
        "trimming",
        "Trimming",
        "Aparo e desbaste manual, com tesoura de desbaste ou faca, afinando o volume "
        "sem cortar o pelo na raiz. Remove subpelo em pelagem dupla e preserva textura "
        "e cor em pelagem dura.",
    ),
    (
        80,
        "stripping",
        "Stripping",
        "Arranca o pelo morto pela raiz, à mão ou com faca de stripping. É o método "
        "correto para pelagem dura, onde a máquina amolece o pelo e desbota a cor de "
        "forma permanente.",
    ),
    (
        90,
        "corte-unhas",
        "Corte de unhas",
        "Corte das unhas, incluindo as ergôs quando existem. Aplica-se a qualquer "
        "porte e pelagem.",
    ),
    (
        100,
        "limpeza-ouvido",
        "Limpeza de ouvido",
        "Limpeza do canal auditivo externo com solução própria. Raças de orelha caída "
        "demandam muito mais essa limpeza que as de orelha em pé.",
    ),
    (
        110,
        "escovacao-dentes",
        "Escovação de dentes",
        "Escovação com creme dental próprio para pets, como adicional cosmético ao "
        "banho. Não é remoção de tártaro, que é procedimento veterinário sob anestesia.",
    ),
]


def seed(apps, schema_editor):
    Servico = apps.get_model("catalogo", "Servico")
    for ordem, slug, nome, descricao in SERVICOS:
        Servico.objects.get_or_create(
            slug=slug,
            defaults={"nome": nome, "descricao": descricao, "ordem": ordem},
        )


def remover(apps, schema_editor):
    Servico = apps.get_model("catalogo", "Servico")
    Servico.objects.filter(slug__in=[slug for _, slug, _, _ in SERVICOS]).delete()


class Migration(migrations.Migration):

    dependencies = [
        ("catalogo", "0001_initial"),
    ]

    operations = [
        migrations.RunPython(seed, remover),
    ]
