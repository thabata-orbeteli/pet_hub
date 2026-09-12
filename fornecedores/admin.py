from django.contrib import admin

from .models import AtendimentoRegiao, Empresa, Fornecedor, PoliticaCondicao, Profissional, Van, Veiculo
from .services import derivar_regiao_do_endereco, validar_atendimento_regiao, validar_van, validar_veiculo


class FornecedorInline(admin.TabularInline):
    model = Fornecedor
    extra = 0
    fields = ("nome", "tipo", "ativo", "endereco_cep", "endereco_logradouro", "endereco_numero")
    show_change_link = True


@admin.register(Empresa)
class EmpresaAdmin(admin.ModelAdmin):
    list_display = ("razao_social", "cnpj", "subconta_gateway_id")
    search_fields = ("razao_social", "cnpj")
    inlines = [FornecedorInline]

    def save_formset(self, request, form, formset, change):
        instancias = formset.save(commit=False)
        for instancia in instancias:
            if isinstance(instancia, Fornecedor):
                derivar_regiao_do_endereco(instancia)
            instancia.save()
        formset.save_m2m()


class VanInline(admin.TabularInline):
    model = Van
    extra = 0


class VeiculoInline(admin.TabularInline):
    model = Veiculo
    extra = 0


class ProfissionalInline(admin.TabularInline):
    model = Profissional
    extra = 0


class AtendimentoRegiaoInline(admin.TabularInline):
    model = AtendimentoRegiao
    extra = 0
    autocomplete_fields = ["regiao"]


class PoliticaCondicaoInline(admin.TabularInline):
    model = PoliticaCondicao
    extra = 0
    max_num = 3
    can_delete = False
    fields = ("condicao", "atende", "acrescimo_minutos")


@admin.register(Fornecedor)
class FornecedorAdmin(admin.ModelAdmin):
    list_display = ("nome", "empresa", "tipo", "ativo", "endereco_regiao")
    list_filter = ("tipo", "ativo")
    search_fields = ("nome",)
    inlines = [VanInline, VeiculoInline, ProfissionalInline, AtendimentoRegiaoInline, PoliticaCondicaoInline]

    def save_model(self, request, obj, form, change):
        derivar_regiao_do_endereco(obj)
        super().save_model(request, obj, form, change)

    def save_formset(self, request, form, formset, change):
        instancias = formset.save(commit=False)
        for instancia in instancias:
            if isinstance(instancia, Van):
                validar_van(instancia.fornecedor)
            elif isinstance(instancia, Veiculo):
                validar_veiculo(instancia.fornecedor)
            elif isinstance(instancia, AtendimentoRegiao):
                validar_atendimento_regiao(instancia.fornecedor, instancia.tipo)
            instancia.save()
        formset.save_m2m()


@admin.register(Van)
class VanAdmin(admin.ModelAdmin):
    list_display = ("apelido", "fornecedor", "placa", "ativa")

    def save_model(self, request, obj, form, change):
        validar_van(obj.fornecedor)
        super().save_model(request, obj, form, change)


@admin.register(Veiculo)
class VeiculoAdmin(admin.ModelAdmin):
    list_display = ("apelido", "fornecedor", "placa", "capacidade_pets")

    def save_model(self, request, obj, form, change):
        validar_veiculo(obj.fornecedor)
        super().save_model(request, obj, form, change)


@admin.register(Profissional)
class ProfissionalAdmin(admin.ModelAdmin):
    list_display = ("nome", "fornecedor", "funcao", "ativo")
    list_filter = ("funcao", "ativo")


@admin.register(PoliticaCondicao)
class PoliticaCondicaoAdmin(admin.ModelAdmin):
    list_display = ("fornecedor", "condicao", "atende", "acrescimo_minutos")
    list_filter = ("condicao", "atende")


@admin.register(AtendimentoRegiao)
class AtendimentoRegiaoAdmin(admin.ModelAdmin):
    list_display = ("fornecedor", "regiao", "tipo")
    list_filter = ("tipo",)
    autocomplete_fields = ["regiao"]

    def save_model(self, request, obj, form, change):
        validar_atendimento_regiao(obj.fornecedor, obj.tipo)
        super().save_model(request, obj, form, change)
