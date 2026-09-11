from django.contrib import admin

from .models import Regiao, RegiaoApelido, RegiaoFaixaCep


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
