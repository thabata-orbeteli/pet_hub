from django.contrib import admin
from django.contrib.auth.admin import UserAdmin

from .models import Endereco, Membro, PerfilCliente, Usuario


class EnderecoInline(admin.TabularInline):
    model = Endereco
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
    list_display = ("cliente", "logradouro", "numero", "regiao", "padrao")
    list_filter = ("padrao",)
    autocomplete_fields = ["regiao"]
