from django.contrib import admin

from .models import Servico


@admin.register(Servico)
class ServicoAdmin(admin.ModelAdmin):
    list_display = ("ordem", "nome", "slug", "ativo")
    list_filter = ("ativo",)
    search_fields = ("nome", "slug")

    def get_readonly_fields(self, request, obj=None):
        # Editar o slug de um serviço existente quebraria silenciosamente
        # quem referencia por slug — renomear é `nome`, e é por migration.
        return ("slug",) if obj else ()
