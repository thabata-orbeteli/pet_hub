from django import forms
from django.contrib import admin

from .models import BairroNaoReconhecido, ConsultaViaCep, Regiao, RegiaoApelido, RegiaoFaixaCep
from .services import BairroEmUso, conferir_desativacao_regiao, desativar_regiao


class RegiaoFaixaCepInline(admin.TabularInline):
    model = RegiaoFaixaCep
    extra = 0


class RegiaoApelidoInline(admin.TabularInline):
    model = RegiaoApelido
    extra = 0


class RegiaoForm(forms.ModelForm):
    """G79 (T-083) — desativar um bairro em uso é recusado, com o motivo em
    `ativa`, em vez de 500. A regra consulta outras linhas e não trava, então o
    form a chama no `clean()` (`architecture.md` §4.1.1); o `save_model` confere
    de novo pelo serviço. Reativar não passa por aqui."""

    class Meta:
        model = Regiao
        fields = "__all__"

    @property
    def desativando(self):
        return (
            self.instance.pk is not None
            and "ativa" in self.changed_data
            and self.cleaned_data.get("ativa") is False
        )

    def clean(self):
        dados = super().clean()
        if self.desativando:
            try:
                conferir_desativacao_regiao(self.instance)
            except BairroEmUso as erro:
                self.add_error("ativa", str(erro))
        return dados


@admin.register(Regiao)
class RegiaoAdmin(admin.ModelAdmin):
    """⚠️ A única porta do Admin que muda `ativa` é o formulário (G79). Edição na
    lista (`list_editable`) e ação em lote que mexa em `ativa` passariam por fora
    do `RegiaoForm` — quem criar uma precisa passar pelo serviço, e o teste das
    portas (`tests/test_bairro_em_uso.py`) falha até lá."""

    form = RegiaoForm
    list_display = ("nome", "uf", "tipo", "pai", "ativa")
    list_filter = ("tipo", "uf", "ativa")
    search_fields = ("nome",)
    list_select_related = ("pai",)
    inlines = [RegiaoFaixaCepInline, RegiaoApelidoInline]

    def save_model(self, request, obj, form, change):
        if form.desativando:
            # G79 — bairro em uso nunca é desativado. Uma fonte gravada entre o
            # `clean()` e aqui faz o serviço levantar `BairroEmUso` sem form para
            # mostrar: o Admin devolve 500 e nada muda (G109 a).
            desativar_regiao(obj)
        else:
            super().save_model(request, obj, form, change)


@admin.register(BairroNaoReconhecido)
class BairroNaoReconhecidoAdmin(admin.ModelAdmin):
    """Fila de curadoria (§3.8.1, T-009): sem criar nem editar. Quem cura cria a
    `Regiao` `BAIRRO` ou o `RegiaoApelido` na tela da cidade; a contagem é do
    sistema. **Apagar fica liberado de propósito:** é como a curadoria tira da
    fila o nome que já resolveu (se ele voltar, volta com contagem nova)."""

    list_display = ("nome", "cidade", "contagem", "atualizado_em")
    list_filter = ("cidade",)
    list_select_related = ("cidade",)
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
    list_filter = (("criado_em", admin.DateFieldListFilter),)
    list_select_related = ("cliente__user",)
    date_hierarchy = "criado_em"

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False
