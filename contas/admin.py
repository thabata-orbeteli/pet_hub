from django import forms
from django.contrib import admin
from django.contrib.auth.admin import UserAdmin

from .models import Endereco, Membro, PerfilCliente, Usuario
from .services import MENSAGEM_NUMERO_OBRIGATORIO


class EnderecoForm(forms.ModelForm):
    """§3.8.4 — sem número é `S/N`. O campo do form já tira os espaços, então
    vazio e só-espaços caem os dois no `required`; aqui ele só ganha a mesma
    mensagem de `criar_endereco`, que ensina a convenção."""

    class Meta:
        model = Endereco
        fields = "__all__"
        error_messages = {"numero": {"required": MENSAGEM_NUMERO_OBRIGATORIO}}


class EnderecoInline(admin.TabularInline):
    model = Endereco
    form = EnderecoForm
    extra = 0
    autocomplete_fields = ["regiao"]


@admin.register(Usuario)
class UsuarioAdmin(UserAdmin):
    pass


@admin.register(PerfilCliente)
class PerfilClienteAdmin(admin.ModelAdmin):
    list_display = ("user", "telefone")
    search_fields = ("user__username", "user__email", "telefone")
    inlines = [EnderecoInline]


@admin.register(Membro)
class MembroAdmin(admin.ModelAdmin):
    list_display = ("user", "empresa", "fornecedor", "papel")
    list_filter = ("papel",)
    autocomplete_fields = ["empresa", "fornecedor"]


@admin.register(Endereco)
class EnderecoAdmin(admin.ModelAdmin):
    form = EnderecoForm
    list_display = ("cliente", "logradouro", "numero", "regiao", "padrao")
    list_filter = ("padrao",)
    autocomplete_fields = ["regiao"]
