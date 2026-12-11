from django.contrib import admin

from .models import MensagemEnviada


@admin.register(MensagemEnviada)
class MensagemEnviadaAdmin(admin.ModelAdmin):
    """§15.2 — o log do motor, consultável (T-022). Só leitura: quem grava é a
    varredura, e o `status_entrega` real chega pelo webhook da Meta no step 2.
    No MVP é aqui (e no Painel da equipe) que se vê o que o motor teria enviado."""

    list_display = (
        "criado_em",
        "reserva",
        "agendamento",
        "tipo",
        "template",
        "status_entrega",
        "motivo_supressao",
        "enviada_em",
    )
    list_filter = ("tipo", "status_entrega", "motivo_supressao")
    search_fields = ("reserva__uuid",)
    list_select_related = ("reserva__fornecedor", "agendamento__pet")
    ordering = ("-criado_em",)
    date_hierarchy = "criado_em"

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False
