"""A marca que a tela mostra — configuração, nunca texto fixo
(`docs/marca-identidade.md` §2).

`{{ BRAND.name }}` sozinho não resolve a concordância: *"fale com a equipe do
Pet Hub"* vira *"da Auzza"*, e *"pelo"* vira *"pela"* (`docs/status.md` §7).
Por isso as contrações saem do `genero` declarado em `settings.BRAND`, e o
texto escreve a preposição: `{{ BRAND.de }}`, `{{ BRAND.por }}`, `{{ BRAND.em }}`.
"""

from django.conf import settings
from django.core.exceptions import ImproperlyConfigured

CONTRACOES = {
    "feminino": {"de": "da", "em": "na", "por": "pela"},
    "masculino": {"de": "do", "em": "no", "por": "pelo"},
}


def marca():
    """`settings.BRAND` mais as contrações já com o nome. Lê `settings` a cada
    chamada, para respeitar `override_settings`. `name` ausente ou gênero fora
    do mapa falha alto já no primeiro render de template (o context processor
    roda em todos) — melhor quebrar do que publicar "do Auzza"."""
    brand = settings.BRAND
    try:
        nome = brand["name"]
        contracoes = CONTRACOES[brand["genero"]]
    except KeyError as erro:
        raise ImproperlyConfigured(
            f"BRAND precisa de 'name' e de 'genero' em {sorted(CONTRACOES)}; veio {brand!r}."
        ) from erro
    return {**brand, **{preposicao: f"{forma} {nome}" for preposicao, forma in contracoes.items()}}
