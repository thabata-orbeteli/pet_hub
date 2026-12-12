from django.contrib import admin, messages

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


class FaleceuFiltro(admin.SimpleListFilter):
    title = "faleceu"
    parameter_name = "faleceu"

    def lookups(self, request, model_admin):
        return [("sim", "Sim (Histórico)"), ("nao", "Não")]

    def queryset(self, request, queryset):
        if self.value() == "sim":
            return queryset.falecidos()
        if self.value() == "nao":
            return queryset.vivos()
        return queryset


@admin.register(Pet)
class PetAdmin(admin.ModelAdmin):
    list_display = (
        "nome", "cliente", "especie", "sexo", "raca", "peso_kg", "porte", "pelagem", "data_nascimento", "falecido_em"
    )
    list_filter = ("especie", "sexo", "porte", "pelagem", FaleceuFiltro)
    search_fields = ("nome", "cliente__user__username")
    list_select_related = ("cliente__user", "raca")
    autocomplete_fields = ["raca"]
    # `porte` é derivado e recalculado no save() — editar direto no Admin
    # mentiria assim que o registro fosse salvo de novo. `falecido_em` só muda pelas
    # ações abaixo: marcar à mão deixaria as reservas futuras de pé (T-063).
    readonly_fields = ("porte", "falecido_em")
    actions = ["informar_que_faleceu", "desfazer_faleceu"]

    @admin.action(description="Informar que faleceu (cancela as reservas futuras dele, sem custo)")
    def informar_que_faleceu(self, request, queryset):
        """T-063 — a equipe também pode marcar (`docs/arch/modelagem-dados.md` §3.3).
        Pelo Admin só as reservas DO PET são canceladas: os outros pets da mesma
        reserva são escolha do tutor, e ficam de pé. Ator ADMIN, origem CLIENTE."""
        from agendamentos.models import AtorTipo
        from agendamentos.services.pet_que_faleceu import FalecimentoInvalido, informar_falecimento

        for pet in queryset.vivos():
            try:
                canceladas = informar_falecimento(pet, ator_user=request.user, ator_tipo=AtorTipo.ADMIN)
            except FalecimentoInvalido as erro:
                self.message_user(request, f"{pet.nome}: {erro}", messages.ERROR)
                continue
            self.message_user(request, f"{pet.nome} foi para o Histórico. Reservas canceladas: {len(canceladas)}.")

    @admin.action(description="Desfazer: trazer de volta para Meus pets (as reservas canceladas não voltam)")
    def desfazer_faleceu(self, request, queryset):
        from agendamentos.services.pet_que_faleceu import desfazer_falecimento

        for pet in queryset.falecidos():
            desfazer_falecimento(pet)
            self.message_user(request, f"{pet.nome} voltou para Meus pets.")


@admin.register(FaixaPesoPorte)
class FaixaPesoPorteAdmin(admin.ModelAdmin):
    list_display = ("especie", "porte", "peso_min_kg", "peso_max_kg", "vigencia_inicio", "vigencia_fim")
    list_filter = ("especie", "porte")


@admin.register(IdadeIdosoPorPorte)
class IdadeIdosoPorPorteAdmin(admin.ModelAdmin):
    list_display = ("especie", "porte", "idade_anos", "vigencia_inicio", "vigencia_fim")
    list_filter = ("especie", "porte")
