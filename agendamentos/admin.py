from django import forms
from django.contrib import admin

from fornecedores.services import TipoFornecedorInvalido

from .models import Bloqueio, RegraDisponibilidade
from .services.disponibilidade import ProfissionalInvalido, validar_declaracao


class FormComDeclaracaoValidada(forms.ModelForm):
    """A regra "só fornecedor FIXO, profissional do mesmo fornecedor e ATENDE"
    mora em `services.disponibilidade.validar_declaracao` (§3.5.3) — o Admin
    chama o mesmo caminho, para não abrir uma segunda porta por onde a regra
    é contornada (mesmo desenho de `catalogo/admin.py`). No MVP é por aqui que
    entra a regra por profissional (§10.8 D2)."""

    def clean(self):
        cleaned = super().clean()
        fornecedor = cleaned.get("fornecedor")
        if fornecedor:
            try:
                validar_declaracao(fornecedor, cleaned.get("profissional"))
            except TipoFornecedorInvalido as erro:
                raise forms.ValidationError({"fornecedor": str(erro)}) from erro
            except ProfissionalInvalido as erro:
                raise forms.ValidationError({"profissional": str(erro)}) from erro
        return cleaned


class RegraDisponibilidadeForm(FormComDeclaracaoValidada):
    class Meta:
        model = RegraDisponibilidade
        fields = "__all__"


class BloqueioForm(FormComDeclaracaoValidada):
    class Meta:
        model = Bloqueio
        fields = "__all__"


@admin.register(RegraDisponibilidade)
class RegraDisponibilidadeAdmin(admin.ModelAdmin):
    form = RegraDisponibilidadeForm
    list_display = ("fornecedor", "profissional", "dia_semana", "hora_inicio", "hora_fim")
    list_filter = ("dia_semana", "fornecedor")
    list_select_related = ("fornecedor", "profissional")
    ordering = ("fornecedor", "profissional", "dia_semana", "hora_inicio")


@admin.register(Bloqueio)
class BloqueioAdmin(admin.ModelAdmin):
    form = BloqueioForm
    list_display = ("fornecedor", "profissional", "inicio", "fim", "motivo")
    list_filter = ("fornecedor",)
    list_select_related = ("fornecedor", "profissional")
    ordering = ("-inicio",)
