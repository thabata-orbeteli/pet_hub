from django.contrib import admin

from .models import BairroNaoReconhecido, ConsultaViaCep, Regiao, RegiaoApelido, RegiaoFaixaCep


class RegiaoFaixaCepInline(admin.TabularInline):
    model = RegiaoFaixaCep
    extra = 0


class RegiaoApelidoInline(admin.TabularInline):
    model = RegiaoApelido
    extra = 0


@admin.register(Regiao)
class RegiaoAdmin(admin.ModelAdmin):
    list_display = ("nome", "uf", "tipo", "pai", "ativa")
    list_filter = ("tipo", "uf", "ativa")
    search_fields = ("nome",)
    inlines = [RegiaoFaixaCepInline, RegiaoApelidoInline]


@admin.register(BairroNaoReconhecido)
class BairroNaoReconhecidoAdmin(admin.ModelAdmin):
    """Fila de curadoria (§3.8.1, T-009): sem criar nem editar. Quem cura cria a
    `Regiao` `BAIRRO` ou o `RegiaoApelido` na tela da cidade; a contagem é do
    sistema. **Apagar fica liberado de propósito:** é como a curadoria tira da
    fila o nome que já resolveu (se ele voltar, volta com contagem nova)."""

    list_display = ("nome", "cidade", "contagem", "atualizado_em")
    list_filter = ("cidade",)
    search_fields = ("nome",)

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False


@admin.register(ConsultaViaCep)
class ConsultaViaCepAdmin(admin.ModelAdmin):
    """A contagem dos tetos de consulta ao ViaCEP (G106 (2), T-062) — só leitura:
    para a equipe ver se o teto está perto, nunca para mexer. Sem o CEP (§16.3)."""

    list_display = ("criado_em", "cliente")
    date_hierarchy = "criado_em"

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False
