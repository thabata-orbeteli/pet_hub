"""Distância da busca (T-039) — do centroide do bairro do tutor até a coordenada da loja.

`docs/arch/modelagem-dados.md` §3.8.5, §3.8.6 · `architecture.md` §4.18.

O ponto de partida é sempre o **centroide do bairro** (`Regiao.latitude/longitude`,
preenchido pela `regioes` 0007 a partir do OpenStreetMap) — nunca a coordenada real do
tutor (`docs/arch/seguranca-lgpd.md` §16.3). O número é aproximado de propósito, e o
texto diz isso (*"~2 km do seu bairro"*, no filtro `distancia_do_bairro`).

Puro, sem ORM: `regioes.services` é importado por `regioes.model_fields`, e esta conta
não precisa de nada do banco.
"""

import math

# Raio médio da Terra (IUGG), em km. A diferença para o elipsoide fica abaixo de 0,5%,
# muito menos do que o "~" do texto já admite.
RAIO_DA_TERRA_KM = 6371.0088


def distancia_km(latitude_1, longitude_1, latitude_2, longitude_2):
    """Distância em linha reta (haversine), em km, entre dois pontos em graus decimais.
    Aceita `Decimal` (o que sai do banco), `float` ou `int`."""
    lat1, lon1, lat2, lon2 = (math.radians(float(v)) for v in (latitude_1, longitude_1, latitude_2, longitude_2))
    h = math.sin((lat2 - lat1) / 2) ** 2 + math.cos(lat1) * math.cos(lat2) * math.sin((lon2 - lon1) / 2) ** 2
    return 2 * RAIO_DA_TERRA_KM * math.asin(min(1.0, math.sqrt(h)))


def centroide(regiao):
    """`(latitude, longitude)` de um `BAIRRO` que tem as duas, ou `None`.

    A cidade nunca é ponto de partida: o endereço só com a cidade (*"Meu bairro não está
    na lista"*) e o visitante que escolheu só a cidade ficam sem km (§3.8.6). Bairro com
    metade da coordenada também não conta — sem CHECK no banco, a metade é tratada como
    nenhuma."""
    if regiao is None or regiao.tipo != regiao.Tipo.BAIRRO:
        return None
    if regiao.latitude is None or regiao.longitude is None:
        return None
    return regiao.latitude, regiao.longitude
