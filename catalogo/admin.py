from django.contrib import admin

from .models import AplicabilidadeServico, ItemCatalogo, PrecoServico, Servico


@admin.register(Servico)
class ServicoAdmin(admin.ModelAdmin):
    list_display = ("ordem", "nome", "slug", "ativo")
    list_filter = ("ativo",)
    search_fields = ("nome", "slug")

    def get_readonly_fields(self, request, obj=None):
        # Editar o slug de um serviço existente quebraria silenciosamente
        # quem referencia por slug — renomear é `nome`, e é por migration.
        return ("slug",) if obj else ()


@admin.register(AplicabilidadeServico)
class AplicabilidadeServicoAdmin(admin.ModelAdmin):
    list_display = ("servico", "especie", "pelagem", "motivo")
    list_filter = ("especie", "pelagem", "servico")


@admin.register(ItemCatalogo)
class ItemCatalogoAdmin(admin.ModelAdmin):
    list_display = ("fornecedor", "servico", "incluido_em", "ativo")
    list_filter = ("ativo", "servico")
    search_fields = ("fornecedor__nome",)


@admin.register(PrecoServico)
class PrecoServicoAdmin(admin.ModelAdmin):
    list_display = ("item_catalogo", "especie", "porte", "pelagem", "modo", "preco_centavos", "duracao_minutos")
    list_filter = ("especie", "porte", "pelagem", "modo")
    search_fields = ("item_catalogo__fornecedor__nome",)
