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
            if fornecedor.pk is None:
                # No inline da página do fornecedor novo ainda não existe item
                # nenhum para servir de âncora (e o filtro com instância não
                # salva levanta ValueError): a regra recusa, com a saída.
                raise forms.ValidationError(
                    {"incluido_em": "Salve o fornecedor com o catálogo antes de escolher a âncora."}
                )
            try:
                validar_ancora(fornecedor, servico, incluido_em)
            except AncoraInvalida as erro:
                raise forms.ValidationError({"incluido_em": str(erro)}) from erro
        return cleaned


class ItemCatalogoInline(admin.TabularInline):
    """O catálogo na página do fornecedor (T-064). Mesmo form da tela própria —
    a âncora passa por `validar_ancora`. Sem apagar: o item sai de circulação
    por `ativo` (os preços dele vão junto no CASCADE). Os preços se editam na
    página do item (o link da linha)."""

    model = ItemCatalogo
    form = ItemCatalogoForm
    extra = 0
    can_delete = False
    fields = ("servico", "incluido_em", "ativo")
    show_change_link = True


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
