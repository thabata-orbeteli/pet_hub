from django import forms
from django.contrib import admin

from .models import AplicabilidadeServico, ItemCatalogo, PrecoServico, Servico
from .services import AncoraInvalida, validar_ancora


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


class ItemCatalogoForm(forms.ModelForm):
    """A coerência de `incluido_em` mora em `services.validar_ancora` (§5.4) —
    esta validação chama o mesmo caminho, para o Admin não abrir uma segunda
    porta (sem essa checagem) por onde a regra é contornada."""

    class Meta:
        model = ItemCatalogo
        fields = "__all__"

    def clean(self):
        cleaned = super().clean()
        fornecedor = cleaned.get("fornecedor")
        servico = cleaned.get("servico")
        incluido_em = cleaned.get("incluido_em")
        if fornecedor and servico and incluido_em:
            try:
                validar_ancora(fornecedor, servico, incluido_em)
            except AncoraInvalida as erro:
                raise forms.ValidationError({"incluido_em": str(erro)}) from erro
        return cleaned


@admin.register(ItemCatalogo)
class ItemCatalogoAdmin(admin.ModelAdmin):
    form = ItemCatalogoForm
    list_display = ("fornecedor", "servico", "incluido_em", "ativo")
    list_filter = ("ativo", "servico")
    search_fields = ("fornecedor__nome",)
    list_select_related = ("fornecedor", "servico", "incluido_em")


@admin.register(PrecoServico)
class PrecoServicoAdmin(admin.ModelAdmin):
    list_display = ("item_catalogo", "especie", "porte", "pelagem", "modo", "preco_centavos", "duracao_minutos")
    list_filter = ("especie", "porte", "pelagem", "modo")
    search_fields = ("item_catalogo__fornecedor__nome",)
    list_select_related = ("item_catalogo__fornecedor", "item_catalogo__servico")
