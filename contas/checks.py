"""System checks dos documentos legais — barram o deploy (G148 (b); decisão da Thábata,
24/12/2026).

O `migrate` do `buildCommand` (`render.yaml`) roda os checks antes de aplicar qualquer coisa:
texto publicado sem versão nova não chega ao ar. Na requisição, `documentos_legais` só
registra o erro — o site continua no ar.
"""

from django.core.checks import Error, Tags, register
from django.db import connections
from django.template import TemplateDoesNotExist


@register(Tags.templates)
def textos_legais_no_registro(app_configs, **kwargs):
    """Cada template publicado existe e bate com o SHA-256 do registro, e a versão
    vigente, ou a que ainda vai valer, não tem marcador sem valor."""
    from . import documentos_legais as legais

    vigente = {tipo: legais.versao_vigente(tipo).numero for tipo in legais.Tipo.values}
    erros = []
    for versao in legais.VERSOES:
        try:
            legais.conferir_texto(versao)
            if versao.numero >= vigente[versao.tipo]:
                legais.conferir_marcadores(versao)
        except (legais.TextoForaDoRegistro, TemplateDoesNotExist) as erro:
            erros.append(Error(f"{versao.template}: {erro}", id="contas.E001"))
    return erros


@register(Tags.database)
def textos_legais_no_banco(app_configs, databases=None, **kwargs):
    """O texto vigente, com os marcadores de hoje, é o que está no banco. Só a versão
    vigente: a anterior guarda o texto que valia, e a marca pode ter mudado desde então.
    Sem a tabela (o primeiro `migrate`) ou sem a linha, não há o que comparar."""
    from . import documentos_legais as legais

    erros = []
    for alias in databases or ():
        conexao = connections[alias]
        if legais.DocumentoLegal._meta.db_table not in conexao.introspection.table_names():
            continue
        for tipo in legais.Tipo.values:
            versao = legais.versao_vigente(tipo)
            # Só a coluna `hash`: o check roda ANTES das migrations do próprio deploy.
            no_banco = (
                legais.DocumentoLegal.objects.using(alias)
                .filter(tipo=tipo, versao=versao.numero)
                .values_list("hash", flat=True)
                .first()
            )
            if no_banco is None:
                continue
            try:
                legais.conferir_hash_do_banco(versao, no_banco)
            except legais.TextoForaDoRegistro as erro:
                erros.append(Error(str(erro), id="contas.E002"))
            except TemplateDoesNotExist:
                pass  # o contas.E001 já diz
    return erros
