from django.db import migrations

# Bairros das três cidades do piloto — SÓ O NOME (G55, T-009, 24/11/2026).
#
# ⚠️ Sem faixa de CEP por bairro: em SBC, Santo André e São Caetano o CEP é por
# logradouro e os bairros se intercalam (em São Caetano, o Centro vai de 09510 a
# 09552 e a Cerâmica de 09530 a 09581). A cidade continua pela faixa da 0002; o
# bairro vem do texto que o ViaCEP devolve, casado com estes nomes
# (`regioes/bairros.py`, `docs/arch/modelagem-dados.md` §3.8.1, revisão de 24/11).
#
# Fonte: a união das listas de bairro do cepsbrasil.com.br e do ruacep.com.br
# (nomes dos Correios), baixada em 24/11/2026. Fica um nome só quando o ViaCEP o
# devolveu, exatamente assim, para pelo menos um CEP da faixa que as listas dão
# para ele. Saíram os nomes que os Correios guardam sem logradouro (ex.: Capuava,
# "Acampamento Anchieta (Bloco A)"), os que o ViaCEP não conhece mais e
# "Área Rural de {cidade}", que é CEP genérico e não bairro. O nome que faltar
# fica na cidade e aparece em `BairroNaoReconhecido`, que é a fila de curadoria.
#
# Centroide nulo: é da T-039 (`docs/fila.md`).
# ⚠️ Dado com validade — revisão anual, junto com as faixas (G20).
BAIRROS = {
    "Santo André": [
        "Acampamento Anchieta", "Bangú", "Campestre", "Campo Grande", "Casa Branca", "Cata Preta",
        "Centreville", "Centro", "Cidade São Jorge", "Condomínio Maracanã", "Estância Rio Grande",
        "Jardim", "Jardim Alteza", "Jardim Alvorada", "Jardim Alzira Franco", "Jardim Ana Maria",
        "Jardim Bela Vista", "Jardim Bom Pastor", "Jardim Cipreste", "Jardim Clube de Campo",
        "Jardim Cristiane", "Jardim das Maravilhas", "Jardim do Estádio", "Jardim Guarará",
        "Jardim Guaripocaba", "Jardim Ipanema", "Jardim Irene", "Jardim Itapoan", "Jardim Jamaica",
        "Jardim Joaquim Eugênio de Lima", "Jardim Las Vegas", "Jardim Marek", "Jardim Marta",
        "Jardim Rina", "Jardim Santa Cristina", "Jardim Santo Alberto", "Jardim Santo André",
        "Jardim Santo André CDHU", "Jardim Santo Antônio", "Jardim Santo Antônio de Pádua",
        "Jardim Stella", "Jardim Telles de Menezes", "Jardim Utinga", "Jardim Vila Rica",
        "Miami Riviera", "Novo Homero Thon", "Paranapiacaba", "Paraíso", "Parque América",
        "Parque Capuava", "Parque das Garças", "Parque das Nações", "Parque do Pedroso",
        "Parque Erasmo Assunção", "Parque Gerassi", "Parque Jaçatuba", "Parque João Ramalho",
        "Parque Marajoara", "Parque Novo Oratório", "Parque Oratório",
        "Parque Represa Billings II", "Parque Represa Billings III", "Parque Rio Grande",
        "Pinheirinho", "Polo Petroquímico de Capuava", "Recreio da Borda do Campo", "Rio Grande",
        "Santa Maria", "Santa Terezinha", "Silveira", "Sítio dos Vianas", "Sítio Taquaral",
        "Utinga", "Vila Alice", "Vila Alpina", "Vila Alto de Santo André", "Vila Alzira",
        "Vila América", "Vila Apiaí", "Vila Aquilino", "Vila Assunção", "Vila Bastos",
        "Vila Camilópolis", "Vila Curuçá", "Vila Elclor", "Vila Floresta",
        "Vila Francisco Matarazzo", "Vila Gilda", "Vila Guaraciaba", "Vila Guarani",
        "Vila Guiomar", "Vila Helena", "Vila Homero Thon", "Vila Humaitá", "Vila João Ramalho",
        "Vila Junqueira", "Vila Linda", "Vila Lucinda", "Vila Lutécia", "Vila Luzita",
        "Vila Marina", "Vila Mazzei", "Vila Metalúrgica", "Vila Palmares", "Vila Pires",
        "Vila Progresso", "Vila Prosperidade", "Vila Príncipe de Gales", "Vila Sacadura Cabral",
        "Vila Scarpelli", "Vila Suíça", "Vila Tibiriçá", "Vila Valparaíso", "Vila Vitória",
        "Várzea do Tamanduateí",
    ],
    "São Bernardo do Campo": [
        "Alto da Serra", "Alto Industrial", "Alvarenga", "Alves Dias", "Anchieta", "Assunção",
        "Baeta Neves", "Balneária", "Batistini", "Capivari", "Centro", "Cooperativa", "Curucutu",
        "Demarchi", "Dos Casa", "Dos Finco", "Ferrazópolis", "Independência", "Jardim do Mar",
        "Jardim Farina", "Jardim Independência", "Jardim Industrial", "Jardim Jussara",
        "Jardim Maria Adelaide", "Jardim Olavo Bilac", "Jardim Petroni", "Jordanópolis",
        "Montanhão", "Nova Baeta", "Nova Petrópolis", "Parque Botujuru", "Parque dos Pássaros",
        "Parque São Bernardo", "Parque Terra Nova", "Parque Terra Nova II", "Paulicéia",
        "Planalto", "Rio Grande", "Rudge Ramos", "Santa Cruz", "Santa Terezinha", "Taboão",
        "Taquacetuba", "Tatetos", "Varginha", "Vila Cristiane", "Vila das Paineiras",
        "Vila das Valsas", "Vila Euclides", "Vila Fênix", "Vila Gonçalves", "Vila Industrial",
        "Vila Lusitânia", "Vila Scopel", "Vila Suzana", "Vila Tupi", "Vila Vianas", "Zanzala",
    ],
    "São Caetano do Sul": [
        "Barcelona", "Boa Vista", "Centro", "Cerâmica", "Fundação", "Jardim São Caetano", "Mauá",
        "Nova Gerty", "Olímpico", "Osvaldo Cruz", "Prosperidade", "Santa Maria", "Santa Paula",
        "Santo Antônio", "São José",
    ],
}


def semear_bairros(apps, schema_editor):
    Regiao = apps.get_model("regioes", "Regiao")
    for nome_cidade, bairros in BAIRROS.items():
        cidade = Regiao.objects.get(nome=nome_cidade, uf="SP", tipo="CIDADE")
        Regiao.objects.bulk_create(
            Regiao(nome=nome, uf="SP", tipo="BAIRRO", pai=cidade) for nome in bairros
        )


def remover_bairros(apps, schema_editor):
    """Só os bairros desta migration — nunca a cidade nem as faixas da 0002.

    ⚠️ Vale só antes do uso: com endereço, fornecedor ou reserva num desses
    bairros o PROTECT recusa (barulhento, de propósito); e apelido ou faixa que
    a curadoria tenha ligado a eles cai junto (CASCADE)."""
    Regiao = apps.get_model("regioes", "Regiao")
    for nome_cidade, bairros in BAIRROS.items():
        Regiao.objects.filter(
            tipo="BAIRRO", uf="SP", pai__nome=nome_cidade, pai__tipo="CIDADE", nome__in=bairros
        ).delete()


class Migration(migrations.Migration):

    dependencies = [
        ("regioes", "0003_bairro_nao_reconhecido"),
    ]

    operations = [
        migrations.RunPython(semear_bairros, remover_bairros),
    ]
