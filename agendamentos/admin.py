from django import forms
from django.contrib import admin

from fornecedores.services import TipoFornecedorInvalido

from .models import Bloqueio, PadraoParadaMovel, ParadaMovel, RegraDisponibilidade
from .services.disponibilidade import (
    BloqueioComReserva,
    ProfissionalInvalido,
    conferir_bloqueio,
    salvar_bloqueio,
    validar_declaracao,
)
from .services.parada_movel import (
    ParadaComReserva,
    TetoDeVansEstourado,
    conferir_parada,
    declarar_parada,
    editar_parada,
)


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
    """Além da declaração, o bloqueio passa por `conferir_bloqueio` (§10.9 E):
    trava o profissional e recusa reserva dentro do intervalo, devolvendo a
    mensagem como erro geral em vez de 500. Mesmo desenho de `ParadaMovelForm`:
    `_post_clean`, porque só aí a instância está montada; roda dentro do
    `transaction.atomic` do `changeform_view`, e o lock vale até o commit do
    `save_model`."""

    class Meta:
        model = Bloqueio
        fields = "__all__"

    def _post_clean(self):
        super()._post_clean()
        if self.errors:
            return
        try:
            conferir_bloqueio(self.instance)
        except BloqueioComReserva as erro:
            self.add_error(None, str(erro))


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

    def save_model(self, request, obj, form, change):
        # §10.9 E — salva pelo serviço, com o lock do profissional: nunca obj.save().
        salvar_bloqueio(obj)


class ParadaMovelForm(forms.ModelForm):
    """O teto (3.5.5.6) e "agenda livre, reserva travada" (§3.5.3) moram no
    serviço; o form confere pelo MESMO caminho para devolver a mensagem no
    campo, em vez de 500. É `_post_clean`, não `clean()`: só depois do
    `full_clean` do model (clean() + CHECKs + UNIQUE) a instância existe
    montada com os valores novos. Roda dentro do `transaction.atomic` do
    `changeform_view`, então o FOR UPDATE do Fornecedor (D3) vale daqui até o
    commit do `save_model`."""

    class Meta:
        model = ParadaMovel
        fields = "__all__"

    def _post_clean(self):
        super()._post_clean()
        if self.errors:
            return
        try:
            conferir_parada(self.instance)
        except TetoDeVansEstourado as erro:
            self.add_error("vagas", str(erro))
        except ParadaComReserva as erro:
            self.add_error(erro.campo, str(erro))


@admin.register(ParadaMovel)
class ParadaMovelAdmin(admin.ModelAdmin):
    form = ParadaMovelForm
    list_display = ("fornecedor", "regiao", "data", "horario_inicio", "vagas", "ativa", "origem_padrao")
    list_filter = ("ativa", "fornecedor", "regiao")
    list_select_related = ("fornecedor", "regiao", "origem_padrao")
    ordering = ("-data", "horario_inicio")
    autocomplete_fields = ["regiao"]

    def get_readonly_fields(self, request, obj=None):
        # A parada não muda de fornecedor (3.5.5.9); a origem é registro de
        # qual linha do roteiro a gerou.
        return ("fornecedor", "origem_padrao") if obj else ()

    def save_model(self, request, obj, form, change):
        # 3.5.5.9 — salva pelo serviço, com o lock do teto: nunca obj.save().
        if change:
            editar_parada(obj)
        else:
            declarar_parada(obj)


@admin.register(PadraoParadaMovel)
class PadraoParadaMovelAdmin(admin.ModelAdmin):
    """Só o model na E2.3 (3.5.5.9): o ModelForm dispara
    `PadraoParadaMovel.clean()` sozinho, e o teto é conferido em cada parada
    gerada, não aqui."""

    list_display = ("fornecedor", "regiao", "dia_semana", "horario_inicio", "vagas", "ativo")
    list_filter = ("dia_semana", "ativo", "fornecedor")
    list_select_related = ("fornecedor", "regiao")
    ordering = ("fornecedor", "dia_semana", "horario_inicio")
    autocomplete_fields = ["regiao"]
