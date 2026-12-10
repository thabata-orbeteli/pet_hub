from django.contrib import admin

from .models import CondicaoPet, FaixaPesoPorte, IdadeIdosoPorPorte, Pet, Raca


@admin.register(Raca)
class RacaAdmin(admin.ModelAdmin):
    list_display = ("nome", "especie", "pelagem_sugerida", "ativa")
    list_filter = ("especie", "pelagem_sugerida", "ativa")
    search_fields = ("nome",)


@admin.register(CondicaoPet)
class CondicaoPetAdmin(admin.ModelAdmin):
    list_display = ("nome", "slug")
    search_fields = ("nome", "slug")


@admin.register(Pet)
class PetAdmin(admin.ModelAdmin):
    list_display = ("nome", "cliente", "especie", "sexo", "raca", "peso_kg", "porte", "pelagem", "data_nascimento")
    list_filter = ("especie", "sexo", "porte", "pelagem")
    search_fields = ("nome", "cliente__user__username")
    list_select_related = ("cliente__user", "raca")
    autocomplete_fields = ["raca"]
    # `porte` é derivado e recalculado no save() — editar direto no Admin
    # mentiria assim que o registro fosse salvo de novo.
    readonly_fields = ("porte",)


@admin.register(FaixaPesoPorte)
class FaixaPesoPorteAdmin(admin.ModelAdmin):
    list_display = ("especie", "porte", "peso_min_kg", "peso_max_kg", "vigencia_inicio", "vigencia_fim")
    list_filter = ("especie", "porte")


@admin.register(IdadeIdosoPorPorte)
class IdadeIdosoPorPorteAdmin(admin.ModelAdmin):
    list_display = ("especie", "porte", "idade_anos", "vigencia_inicio", "vigencia_fim")
    list_filter = ("especie", "porte")
