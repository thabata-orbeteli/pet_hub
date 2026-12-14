from django.db import migrations

# Centroide dos bairros das três cidades do piloto — T-039, 14/12/2026.
#
# É daqui que sai o "~N km do seu bairro" da busca: a distância parte do centroide do
# bairro do tutor, nunca da casa dele (`docs/arch/modelagem-dados.md` §3.8.5, §3.8.6;
# `docs/arch/seguranca-lgpd.md` §16.3).
#
# Fonte: OpenStreetMap, baixado pela Overpass API em 14/12/2026 (decisão da Thábata,
# 14/12/2026). O IBGE ficou de fora: a malha de bairros dele só tem os bairros oficiais
# de São Bernardo, não os nomes dos Correios que a 0004 curou. As três cidades entram
# pelo `IBGE:GEOCODIGO` da área (3547809, 3548708, 3548807). A consulta:
#
#   area["boundary"="administrative"]["admin_level"="8"]
#       ["name"~"^(Santo André|São Bernardo do Campo|São Caetano do Sul)$"]->.cidades;
#   foreach.cidades->.c(
#     ( relation(area.c)["boundary"="administrative"]["admin_level"~"^(9|10)$"];
#       node(area.c)["place"~"^(suburb|neighbourhood|quarter)$"];
#       way(area.c)["place"~"^(suburb|neighbourhood|quarter)$"];
#       relation(area.c)["place"~"^(suburb|neighbourhood|quarter)$"]; );
#     out tags center; .c out tags; );
#
# Os nomes casaram pela mesma normalização do ViaCEP (`regioes.bairros.normalizar_nome`).
#
# O ponto: o nó `place` do bairro (suburb, depois quarter, depois neighbourhood). É o ponto
# de referência que os mapeadores põem onde o bairro "é". Sem nó, o centroide de área do
# polígono (5 bairros). O centroide do polígono não é a regra porque, nos bairros rurais
# grandes (Paranapiacaba, Curucutu, Campo Grande), ele cai de 3 a 7 km de onde se mora.
#
# Conferência (decisão da Thábata, 14/12/2026): 173 dos 188 têm ponto.
# - 165 casam pelo nome.
# - 2 casam pelo nome alternativo no OSM: Jardim Marta e Jardim Maria Adelaide.
# - 6 casam por um par provável, com o nome no OSM no comentário da linha: Osvaldo Cruz,
#   Dos Casa, Dos Finco, Parque Botujuru, Vila das Valsas e Parque Terra Nova.
#
# Ficam SEM centroide (curadoria pelo Admin, G145):
# - Jardim Independência (SBC): o nome alternativo é de "Independência", que também é
#   bairro curado;
# - sem par no OSM: Utinga, Vila Elclor e Vila Prosperidade (Santo André); Alto
#   Industrial, Alvarenga, Jardim Farina, Nova Baeta, Vila Cristiane, Vila das Paineiras,
#   Vila Industrial, Vila Scopel, Vila Suzana, Vila Tupi e Vila Vianas (São Bernardo).
# O tutor desses bairros vê a busca sem km ("Ainda não sabemos a distância a partir de
# {bairro}.").
#
# Licença: os pontos são © colaboradores do OpenStreetMap, sob a Open Database License
# (ODbL 1.0, https://opendatacommons.org/licenses/odbl/). Esta lista é uma base derivada e
# fica disponível sob a mesma licença. A busca mostra o aviso junto do km
# (https://www.openstreetmap.org/copyright).
#
# ⚠️ Dado com validade — revisão anual, junto com os bairros e as faixas (G20).
CENTROIDES = {
    "Santo André": {
        "Acampamento Anchieta": ("-23.774626", "-46.448570"),  # node 4146959201 (suburb)
        "Bangú": ("-23.642448", "-46.526570"),  # node 4135957535 (suburb)
        "Campestre": ("-23.640442", "-46.545485"),  # node 4135957540 (suburb)
        "Campo Grande": ("-23.770734", "-46.344217"),  # node 368179975 (suburb)
        "Casa Branca": ("-23.661101", "-46.519542"),  # node 4135957538 (suburb)
        "Cata Preta": ("-23.717380", "-46.510198"),  # node 4136813485 (suburb)
        "Centreville": ("-23.676081", "-46.494967"),  # node 4136101117 (suburb)
        "Centro": ("-23.657919", "-46.526443"),  # node 4135957536 (suburb)
        "Cidade São Jorge": ("-23.673849", "-46.483804"),  # node 4136101115 (suburb)
        "Condomínio Maracanã": ("-23.692015", "-46.495911"),  # node 4941365941 (suburb)
        "Estância Rio Grande": ("-23.755953", "-46.369179"),  # node 4146959209 (suburb)
        "Jardim": ("-23.648519", "-46.537017"),  # node 4135957537 (suburb)
        "Jardim Alteza": ("-23.767920", "-46.439053"),  # node 10299187454 (neighbourhood)
        "Jardim Alvorada": ("-23.693577", "-46.524762"),  # node 4142791220 (suburb)
        "Jardim Alzira Franco": ("-23.652158", "-46.499801"),  # node 4135859246 (suburb)
        "Jardim Ana Maria": ("-23.627113", "-46.490286"),  # node 5923275163 (suburb)
        "Jardim Bela Vista": ("-23.664328", "-46.536515"),  # node 4142791216 (suburb)
        "Jardim Bom Pastor": ("-23.677837", "-46.552432"),  # node 6769691941 (suburb)
        "Jardim Cipreste": ("-23.714526", "-46.519375"),  # node 6914184170 (suburb)
        "Jardim Clube de Campo": ("-23.762212", "-46.470763"),  # node 4146959196 (suburb)
        "Jardim Cristiane": ("-23.686883", "-46.528843"),  # node 4142791218 (suburb)
        "Jardim das Maravilhas": ("-23.622359", "-46.516292"),  # node 4135957530 (suburb)
        "Jardim do Estádio": ("-23.693882", "-46.517611"),  # node 4136293108 (suburb)
        "Jardim Guarará": ("-23.703707", "-46.511097"),  # node 4461736882 (suburb)
        "Jardim Guaripocaba": ("-23.772819", "-46.433146"),  # node 4146959202 (suburb)
        "Jardim Ipanema": ("-23.686027", "-46.502999"),  # node 4136293105 (suburb)
        "Jardim Irene": ("-23.707602", "-46.507438"),  # node 4136813486 (suburb)
        "Jardim Itapoan": ("-23.632617", "-46.489619"),  # node 4135957527 (suburb)
        "Jardim Jamaica": ("-23.682583", "-46.532302"),  # node 4461736877 (suburb)
        "Jardim Joaquim Eugênio de Lima": ("-23.742628", "-46.357236"),  # node 4147086957 (suburb)
        "Jardim Las Vegas": ("-23.698709", "-46.530376"),  # node 4142791219 (suburb)
        "Jardim Marek": ("-23.673629", "-46.492013"),  # node 4136101116 (suburb)
        "Jardim Marta": ("-23.626162", "-46.545414"),  # node 10302846797 (neighbourhood), nome alternativo de "Jardim Martha"
        "Jardim Rina": ("-23.646628", "-46.496014"),  # node 4153571662 (suburb)
        "Jardim Santa Cristina": ("-23.700210", "-46.513519"),  # node 4136293107 (suburb)
        "Jardim Santo Alberto": ("-23.630574", "-46.494880"),  # node 4135957526 (suburb)
        "Jardim Santo André": ("-23.706560", "-46.501201"),  # node 4136813488 (suburb)
        "Jardim Santo André CDHU": ("-23.704692", "-46.493687"),  # node 6852630959 (suburb)
        "Jardim Santo Antônio": ("-23.629787", "-46.522913"),  # node 6735764662 (suburb)
        "Jardim Santo Antônio de Pádua": ("-23.675300", "-46.489448"),  # node 4461736884 (neighbourhood)
        "Jardim Stella": ("-23.682173", "-46.536344"),  # node 4136829418 (suburb)
        "Jardim Telles de Menezes": ("-23.696785", "-46.508227"),  # node 4461736881 (suburb)
        "Jardim Utinga": ("-23.618624", "-46.520350"),  # node 4135957531 (suburb)
        "Jardim Vila Rica": ("-23.713050", "-46.502436"),  # node 4461736883 (suburb)
        "Miami Riviera": ("-23.739863", "-46.494668"),  # relation 10572856, centroide do polígono
        "Novo Homero Thon": ("-23.663210", "-46.500559"),  # node 6772811944 (suburb)
        "Paranapiacaba": ("-23.777673", "-46.301294"),  # node 13524985136 (suburb)
        "Paraíso": ("-23.674513", "-46.533939"),  # node 4136293112 (suburb)
        "Parque América": ("-23.778123", "-46.407326"),  # relation 15078922, centroide do polígono
        "Parque Capuava": ("-23.643690", "-46.490880"),  # relation 9951041, centroide do polígono
        "Parque das Garças": ("-23.791633", "-46.438380"),  # node 4146959203 (suburb)
        "Parque das Nações": ("-23.636982", "-46.520729"),  # node 4135957523 (suburb)
        "Parque do Pedroso": ("-23.727379", "-46.497912"),  # node 4136814490 (suburb)
        "Parque Erasmo Assunção": ("-23.642529", "-46.501946"),  # node 4153571661 (suburb)
        "Parque Gerassi": ("-23.680426", "-46.493564"),  # node 4461736885 (suburb)
        "Parque Jaçatuba": ("-23.649873", "-46.517524"),  # node 4135862322 (suburb)
        "Parque João Ramalho": ("-23.647173", "-46.507212"),  # node 4135957539 (suburb)
        "Parque Marajoara": ("-23.668389", "-46.489948"),  # node 4136101114 (suburb)
        "Parque Novo Oratório": ("-23.635333", "-46.498561"),  # node 4135957525 (suburb)
        "Parque Oratório": ("-23.629919", "-46.506978"),  # node 4135957524 (suburb)
        "Parque Represa Billings II": ("-23.755948", "-46.463919"),  # node 4146959198 (suburb)
        "Parque Represa Billings III": ("-23.769416", "-46.466617"),  # node 4146959200 (suburb)
        "Parque Rio Grande": ("-23.776561", "-46.422870"),  # node 4146959205 (suburb)
        "Pinheirinho": ("-23.676980", "-46.540236"),  # node 4461862213 (suburb)
        "Polo Petroquímico de Capuava": ("-23.636289", "-46.485791"),  # node 4147088981 (suburb)
        "Recreio da Borda do Campo": ("-23.730792", "-46.479244"),  # node 4146959194 (suburb)
        "Rio Grande": ("-23.767634", "-46.296249"),  # node 4147086962 (suburb)
        "Santa Maria": ("-23.648137", "-46.550989"),  # node 4142791207 (suburb)
        "Santa Terezinha": ("-23.636398", "-46.532545"),  # node 5567949268 (suburb)
        "Silveira": ("-23.667323", "-46.514170"),  # node 4136293101 (suburb)
        "Sítio dos Vianas": ("-23.707964", "-46.516271"),  # node 4136813484 (suburb)
        "Sítio Taquaral": ("-23.764201", "-46.460026"),  # node 4146959197 (suburb)
        "Vila Alice": ("-23.662633", "-46.543188"),  # node 4142791215 (suburb)
        "Vila Alpina": ("-23.652371", "-46.541684"),  # node 4142914684 (suburb)
        "Vila Alto de Santo André": ("-23.629108", "-46.520432"),  # node 11254901950 (neighbourhood)
        "Vila Alzira": ("-23.674421", "-46.520553"),  # node 4136293110 (suburb)
        "Vila América": ("-23.667745", "-46.508479"),  # node 4136293099 (suburb)
        "Vila Apiaí": ("-23.678412", "-46.536004"),  # node 6543727121 (neighbourhood)
        "Vila Aquilino": ("-23.651953", "-46.552887"),  # node 4461736876 (suburb)
        "Vila Assunção": ("-23.671444", "-46.526832"),  # node 4136293111 (suburb)
        "Vila Bastos": ("-23.659432", "-46.534077"),  # node 4142791217 (suburb)
        "Vila Camilópolis": ("-23.621858", "-46.527778"),  # node 4135957532 (suburb)
        "Vila Curuçá": ("-23.644329", "-46.516619"),  # node 4133967303 (suburb)
        "Vila Floresta": ("-23.672143", "-46.546002"),  # node 4142791214 (suburb)
        "Vila Francisco Matarazzo": ("-23.632574", "-46.517340"),  # node 4135957522 (suburb)
        "Vila Gilda": ("-23.672799", "-46.538186"),  # node 4136293113 (suburb)
        "Vila Guaraciaba": ("-23.687563", "-46.496911"),  # node 4136813479 (suburb)
        "Vila Guarani": ("-23.672372", "-46.498460"),  # node 4136293098 (suburb)
        "Vila Guiomar": ("-23.657306", "-46.543542"),  # node 4142791210 (suburb)
        "Vila Helena": ("-23.680222", "-46.515073"),  # node 4136293109 (suburb)
        "Vila Homero Thon": ("-23.666627", "-46.502782"),  # node 4136101112 (suburb)
        "Vila Humaitá": ("-23.672938", "-46.503340"),  # node 4136293100 (suburb)
        "Vila João Ramalho": ("-23.711609", "-46.505321"),  # node 4136813487 (suburb)
        "Vila Junqueira": ("-23.690364", "-46.510807"),  # node 4136293103 (suburb)
        "Vila Linda": ("-23.687192", "-46.518808"),  # node 4142850189 (suburb)
        "Vila Lucinda": ("-23.626880", "-46.515094"),  # node 4770354443 (suburb)
        "Vila Lutécia": ("-23.692896", "-46.502157"),  # node 4136813482 (suburb)
        "Vila Luzita": ("-23.701310", "-46.506992"),  # node 4378146264 (suburb)
        "Vila Marina": ("-23.677902", "-46.518008"),  # node 8365204294 (neighbourhood)
        "Vila Mazzei": ("-23.693426", "-46.507770"),  # node 7188940074 (neighbourhood)
        "Vila Metalúrgica": ("-23.621278", "-46.536384"),  # node 4135957533 (suburb)
        "Vila Palmares": ("-23.649722", "-46.560430"),  # node 4142791208 (suburb)
        "Vila Pires": ("-23.678061", "-46.509764"),  # node 4136293102 (suburb)
        "Vila Progresso": ("-23.680109", "-46.499430"),  # node 4136293104 (suburb)
        "Vila Príncipe de Gales": ("-23.661689", "-46.551503"),  # node 4142791212 (suburb)
        "Vila Sacadura Cabral": ("-23.656537", "-46.556852"),  # node 4142791209 (suburb)
        "Vila Scarpelli": ("-23.677016", "-46.545933"),  # node 4136293114 (suburb)
        "Vila Suíça": ("-23.697030", "-46.500307"),  # node 4136813481 (suburb)
        "Vila Tibiriçá": ("-23.690047", "-46.504953"),  # node 4136293106 (suburb)
        "Vila Valparaíso": ("-23.667826", "-46.547344"),  # node 4142791213 (suburb)
        "Vila Vitória": ("-23.686483", "-46.509684"),  # node 4437046675 (suburb)
        "Várzea do Tamanduateí": ("-23.654769", "-46.515878"),  # node 4463196845 (suburb)
    },
    "São Bernardo do Campo": {
        "Alto da Serra": ("-23.852204", "-46.466184"),  # node 7590432889 (suburb)
        "Alves Dias": ("-23.720310", "-46.584694"),  # node 4325302584 (suburb)
        "Anchieta": ("-23.676936", "-46.560744"),  # node 2977426167 (suburb)
        "Assunção": ("-23.719136", "-46.569249"),  # node 2981930465 (suburb)
        "Baeta Neves": ("-23.690985", "-46.540679"),  # node 3146435349 (suburb)
        "Balneária": ("-23.769995", "-46.542987"),  # node 4268015045 (suburb)
        "Batistini": ("-23.768613", "-46.588332"),  # relation 4133968, centroide do polígono
        "Capivari": ("-23.861723", "-46.575063"),  # node 4268015042 (suburb)
        "Centro": ("-23.709698", "-46.550435"),  # node 10821048368 (suburb)
        "Cooperativa": ("-23.726348", "-46.596684"),  # node 2986980580 (suburb)
        "Curucutu": ("-23.869132", "-46.604029"),  # node 3077534400 (suburb)
        "Demarchi": ("-23.739544", "-46.555897"),  # node 2981930466 (suburb)
        "Dos Casa": ("-23.740333", "-46.573053"),  # node 4267969284 (suburb), no OSM "Bairro dos Casa"
        "Dos Finco": ("-23.795289", "-46.542815"),  # node 2997020841 (suburb), no OSM "Bairro dos Finco"
        "Ferrazópolis": ("-23.726422", "-46.542328"),  # node 4267969283 (suburb)
        "Independência": ("-23.703183", "-46.583522"),  # node 10014624405 (suburb)
        "Jardim do Mar": ("-23.691446", "-46.556015"),  # node 6854041588 (quarter)
        "Jardim Industrial": ("-23.708741", "-46.521177"),  # node 3140484621 (neighbourhood)
        "Jardim Jussara": ("-23.760275", "-46.536864"),  # node 3104719630 (neighbourhood)
        "Jardim Maria Adelaide": ("-23.693749", "-46.559656"),  # node 11041771745 (neighbourhood), nome alternativo de "Vila Maria Adelaide"
        "Jardim Olavo Bilac": ("-23.701325", "-46.555163"),  # way 675519910, centroide do polígono
        "Jardim Petroni": ("-23.706601", "-46.529926"),  # node 4686151162 (neighbourhood)
        "Jordanópolis": ("-23.681640", "-46.573467"),  # node 2977426168 (suburb)
        "Montanhão": ("-23.740333", "-46.525782"),  # node 4268015047 (suburb)
        "Nova Petrópolis": ("-23.708071", "-46.539629"),  # node 2981190314 (suburb)
        "Parque Botujuru": ("-23.756300", "-46.547030"),  # node 4268015046 (suburb), no OSM "Botujuru"
        "Parque dos Pássaros": ("-23.708714", "-46.580375"),  # node 11382424046 (quarter)
        "Parque São Bernardo": ("-23.707363", "-46.521240"),  # node 8858641876 (quarter)
        "Parque Terra Nova": ("-23.742128", "-46.552581"),  # node 11115143575 (neighbourhood), no OSM "Parque Terra Nova I"
        "Parque Terra Nova II": ("-23.747760", "-46.549715"),  # node 11115143574 (neighbourhood)
        "Paulicéia": ("-23.666670", "-46.585770"),  # node 2977426169 (suburb)
        "Planalto": ("-23.699857", "-46.569773"),  # node 2987004321 (suburb)
        "Rio Grande": ("-23.789245", "-46.523369"),  # node 368179766 (suburb)
        "Rudge Ramos": ("-23.659082", "-46.568259"),  # node 2978218049 (suburb)
        "Santa Cruz": ("-23.843346", "-46.598251"),  # node 4268015043 (suburb)
        "Santa Terezinha": ("-23.719002", "-46.536028"),  # node 2981190315 (suburb)
        "Taboão": ("-23.657080", "-46.596823"),  # node 2978211473 (suburb)
        "Taquacetuba": ("-23.822498", "-46.604189"),  # node 4268015044 (suburb)
        "Tatetos": ("-23.815471", "-46.576597"),  # node 2998831525 (suburb)
        "Varginha": ("-23.792678", "-46.505516"),  # node 9908399118 (suburb)
        "Vila das Valsas": ("-23.753876", "-46.555875"),  # node 1560596792 (neighbourhood), no OSM "Residencial Vila das Valsas"
        "Vila Euclides": ("-23.697154", "-46.559874"),  # node 11115178874 (quarter)
        "Vila Fênix": ("-23.696877", "-46.582560"),  # node 3252938912 (quarter)
        "Vila Gonçalves": ("-23.712581", "-46.557173"),  # node 4289624942 (neighbourhood)
        "Vila Lusitânia": ("-23.710510", "-46.555129"),  # node 11041807180 (neighbourhood)
        "Zanzala": ("-23.814619", "-46.464159"),  # node 4350325538 (suburb)
    },
    "São Caetano do Sul": {
        "Barcelona": ("-23.620348", "-46.550429"),  # node 4530873080 (suburb)
        "Boa Vista": ("-23.642686", "-46.558289"),  # node 4526490798 (suburb)
        "Centro": ("-23.611609", "-46.574773"),  # node 4535054351 (suburb)
        "Cerâmica": ("-23.624790", "-46.575601"),  # node 7139961239 (suburb)
        "Fundação": ("-23.608007", "-46.568438"),  # node 7139421435 (suburb)
        "Jardim São Caetano": ("-23.638694", "-46.578480"),  # node 4526844531 (suburb)
        "Mauá": ("-23.644173", "-46.573240"),  # node 4526887649 (suburb)
        "Nova Gerty": ("-23.641971", "-46.566075"),  # node 4526844520 (suburb)
        "Olímpico": ("-23.627480", "-46.560125"),  # node 4530820608 (suburb)
        "Osvaldo Cruz": ("-23.629222", "-46.566808"),  # node 7139961237 (suburb), no OSM "Oswaldo Cruz"
        "Prosperidade": ("-23.609640", "-46.549833"),  # node 4540154483 (suburb)
        "Santa Maria": ("-23.634172", "-46.553258"),  # node 7139421441 (suburb)
        "Santa Paula": ("-23.616954", "-46.563354"),  # node 4530873086 (suburb)
        "Santo Antônio": ("-23.617543", "-46.577523"),  # node 6577830724 (suburb)
        "São José": ("-23.632379", "-46.576673"),  # node 4526925618 (suburb)
    },
}


def _bairros(Regiao, nome_cidade):
    return Regiao.objects.filter(tipo="BAIRRO", uf="SP", pai__nome=nome_cidade, pai__tipo="CIDADE", pai__uf="SP")


def gravar_centroides(apps, schema_editor):
    """Grava só onde o centroide ainda é nulo, para não pisar no que a curadoria já pôs
    pelo Admin. Um nome que não existe derruba a migration: um bairro renomeado ficaria sem
    km sem ninguém ver (`architecture.md` §4.23)."""
    Regiao = apps.get_model("regioes", "Regiao")
    for nome_cidade, centroides in CENTROIDES.items():
        existentes = set(_bairros(Regiao, nome_cidade).values_list("nome", flat=True))
        faltando = sorted(set(centroides) - existentes)
        if faltando:
            raise RuntimeError(f"Bairros de {nome_cidade} que não existem: {', '.join(faltando)}.")
        for nome, (latitude, longitude) in centroides.items():
            _bairros(Regiao, nome_cidade).filter(nome=nome, latitude__isnull=True, longitude__isnull=True).update(
                latitude=latitude, longitude=longitude
            )


def apagar_centroides(apps, schema_editor):
    """Anula só o que ainda é o valor desta migration — um centroide que a curadoria
    corrigiu depois fica como está."""
    Regiao = apps.get_model("regioes", "Regiao")
    for nome_cidade, centroides in CENTROIDES.items():
        for nome, (latitude, longitude) in centroides.items():
            _bairros(Regiao, nome_cidade).filter(nome=nome, latitude=latitude, longitude=longitude).update(
                latitude=None, longitude=None
            )


class Migration(migrations.Migration):

    dependencies = [
        ("regioes", "0006_alter_bairronaoreconhecido_options_and_more"),
    ]

    operations = [
        migrations.RunPython(gravar_centroides, apagar_centroides),
    ]
