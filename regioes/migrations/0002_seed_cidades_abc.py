from django.db import migrations

# Faixas de CEP por cidade do piloto (Grande ABC), fonte: komercialize.com.br
# ("Ceps das cidades do Grande ABC em São Paulo"), cruzada com ruacep.com.br,
# conferida em 11/09/2026.
#
# ⚠️ Cada linha é a faixa PRÓPRIA da cidade — não o bloco combinado de CEP
# 08970-000 a 09999-999, que os Correios reservam para OITO municípios
# (Salesópolis, Santo André, Mauá, Ribeirão Pires, Rio Grande da Serra, São
# Caetano do Sul, São Bernardo do Campo e Diadema). Seedar o bloco combinado
# faria CEP de Diadema ou Mauá — que não estão no piloto — resolver para uma
# das três cidades atendidas.
#
# Paranapiacaba (distrito de Santo André, fisicamente distante) foi conferido
# à parte: o CEP dela é 09150-000 a 09150-970, inteiro dentro da faixa
# principal de Santo André — não precisa de linha própria de RegiaoFaixaCep.
#
# ⚠️ Dado com validade — revisão anual (G20, `docs/architecture.md` §7).
CIDADES = [
    {
        "nome": "Santo André",
        "uf": "SP",
        "faixas": [(9_000_000, 9_299_999)],
        "apelidos": ["St. André"],
    },
    {
        "nome": "São Caetano do Sul",
        "uf": "SP",
        "faixas": [(9_500_000, 9_599_999)],
        "apelidos": ["São Caetano", "SCS"],
    },
    {
        "nome": "São Bernardo do Campo",
        "uf": "SP",
        "faixas": [(9_600_000, 9_899_999)],
        "apelidos": ["São Bernardo", "SBC"],
    },
]


def seed_cidades_abc(apps, schema_editor):
    Regiao = apps.get_model("regioes", "Regiao")
    RegiaoFaixaCep = apps.get_model("regioes", "RegiaoFaixaCep")
    RegiaoApelido = apps.get_model("regioes", "RegiaoApelido")

    for cidade in CIDADES:
        regiao = Regiao.objects.create(
            nome=cidade["nome"],
            uf=cidade["uf"],
            tipo="CIDADE",
        )
        RegiaoFaixaCep.objects.bulk_create(
            RegiaoFaixaCep(regiao=regiao, cep_inicio=inicio, cep_fim=fim)
            for inicio, fim in cidade["faixas"]
        )
        RegiaoApelido.objects.bulk_create(
            RegiaoApelido(regiao=regiao, nome=apelido)
            for apelido in cidade["apelidos"]
        )


def remover_cidades_abc(apps, schema_editor):
    Regiao = apps.get_model("regioes", "Regiao")
    Regiao.objects.filter(
        uf="SP", tipo="CIDADE", nome__in=[c["nome"] for c in CIDADES]
    ).delete()


class Migration(migrations.Migration):

    dependencies = [
        ("regioes", "0001_initial"),
    ]

    operations = [
        migrations.RunPython(seed_cidades_abc, remover_cidades_abc),
    ]
