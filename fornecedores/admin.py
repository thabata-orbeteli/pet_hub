from django import forms
from django.contrib import admin

from agendamentos.services.parada_movel import (
    TetoDeVansEstourado,
    VanComAgendamento,
    conferir_desativacao_van,
    conferir_duracao_vaga,
    desativar_van,
    salvar_duracao_vaga,
)

from .models import AtendimentoRegiao, Empresa, Fornecedor, PoliticaCondicao, Profissional, Van, Veiculo
from .services import (
    AreaDeTaxiDogInvalida,
    derivar_regiao_do_endereco,
    validar_area_de_taxi_dog,
    validar_atendimento_regiao,
    validar_van,
    validar_veiculo,
)


class FornecedorForm(forms.ModelForm):
    """`duracao_vaga_minutos` é um lado do teto Σ vagas ≤ vans (§3.5.5.6):
    alargá-la alarga toda parada ativa de uma vez, e o estouro não apareceria
    em lugar nenhum — nem parada nem van mudaram. O form confere pelo MESMO
    caminho do serviço, com o mesmo lock, para devolver a mensagem no campo em
    vez de 500. Mesmo desenho de `VanForm`: `_post_clean`, porque só aí a
    instância está montada com o valor novo, e o FOR UPDATE do Fornecedor vale
    daqui até o commit do `save_model`/`save_formset`."""

    class Meta:
        model = Fornecedor
        fields = "__all__"

    @property
    def mexeu_na_duracao(self):
        # Fornecedor novo não tem parada aberta ainda, e não há linha para travar.
        return (
            self.instance.pk is not None
            and self.instance.tipo == Fornecedor.Tipo.MOVEL
            and "duracao_vaga_minutos" in self.changed_data
        )

    def _post_clean(self):
        super()._post_clean()
        if self.errors or not self.mexeu_na_duracao:
            return
        try:
            conferir_duracao_vaga(self.instance)
        except TetoDeVansEstourado as erro:
            self.add_error("duracao_vaga_minutos", str(erro))


class FornecedorInline(admin.TabularInline):
    model = Fornecedor
    form = FornecedorForm
    extra = 0
    # Fornecedor se desativa, não se apaga (§13.8): Reserva e Agendamento
    # apontam para ele com PROTECT — é histórico.
    can_delete = False
    # `duracao_vaga_minutos` entra porque `Fornecedor.clean()` a exige no MOVEL
    # (3.5.5.9) — sem o campo, criar um móvel por aqui falharia sem ter onde corrigir.
    fields = ("nome", "tipo", "ativo", "duracao_vaga_minutos", "endereco_cep", "endereco_logradouro", "endereco_numero")
    show_change_link = True


@admin.register(Empresa)
class EmpresaAdmin(admin.ModelAdmin):
    list_display = ("razao_social", "cnpj", "subconta_gateway_id")
    search_fields = ("razao_social", "cnpj")
    inlines = [FornecedorInline]

    def save_formset(self, request, form, formset, change):
        instancias = formset.save(commit=False)
        # Alargar a duração da vaga passa pelo serviço (3.5.5.6), com o lock do
        # teto — o mesmo motivo de `desativar_van` em `FornecedorAdmin`.
        alargando = {f.instance.pk for f in formset.forms if isinstance(f, FornecedorForm) and f.mexeu_na_duracao}
        for instancia in instancias:
            if isinstance(instancia, Fornecedor):
                derivar_regiao_do_endereco(instancia)
                if instancia.pk in alargando:
                    salvar_duracao_vaga(instancia)
                    continue
            instancia.save()
        formset.save_m2m()


class VanForm(forms.ModelForm):
    """Desativar van passa pelo lock do teto (§3.9.2, D3) e por "tem
    atendimento marcado?" — regras do serviço. O form confere pelo mesmo
    caminho para devolver a mensagem em `ativa`, em vez de 500; `_post_clean`
    porque só aí a instância está montada com o valor novo. Roda dentro do
    `transaction.atomic` do Admin, então o FOR UPDATE vale até o commit do
    `save_model`/`save_formset`."""

    class Meta:
        model = Van
        fields = "__all__"

    @property
    def desativando(self):
        return self.instance.pk is not None and "ativa" in self.changed_data and not self.instance.ativa

    def _post_clean(self):
        super()._post_clean()
        if self.errors or not self.desativando:
            return
        try:
            conferir_desativacao_van(self.instance)
        except (VanComAgendamento, TetoDeVansEstourado) as erro:
            self.add_error("ativa", str(erro))


class VanInline(admin.TabularInline):
    model = Van
    form = VanForm
    extra = 0
    # Van se desativa, não se apaga: `Agendamento.van_id` é o eixo do
    # relatório de custo por van (§3.9.3), com PROTECT.
    can_delete = False


class VeiculoInline(admin.TabularInline):
    model = Veiculo
    extra = 0


class ProfissionalInline(admin.TabularInline):
    model = Profissional
    extra = 0


class AtendimentoRegiaoForm(forms.ModelForm):
    """A recusa da cidade no taxi dog (§3.8.3) aparece no campo, em vez de 500 —
    na tela própria e no inline do Fornecedor."""

    class Meta:
        model = AtendimentoRegiao
        fields = "__all__"

    def clean(self):
        dados = super().clean()
        regiao, tipo = dados.get("regiao"), dados.get("tipo")
        if regiao and tipo:
            try:
                validar_area_de_taxi_dog(regiao, tipo)
            except AreaDeTaxiDogInvalida as erro:
                self.add_error("regiao", str(erro))
        return dados


class AtendimentoRegiaoInline(admin.TabularInline):
    model = AtendimentoRegiao
    form = AtendimentoRegiaoForm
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
    form = FornecedorForm
    list_display = ("nome", "empresa", "tipo", "ativo", "endereco_regiao")
    list_filter = ("tipo", "ativo")
    search_fields = ("nome",)
    inlines = [VanInline, VeiculoInline, ProfissionalInline, AtendimentoRegiaoInline, PoliticaCondicaoInline]

    def save_model(self, request, obj, form, change):
        derivar_regiao_do_endereco(obj)
        # 3.5.5.6 — alargar a vaga mexe no teto: salva pelo serviço, com o lock.
        if form.mexeu_na_duracao:
            salvar_duracao_vaga(obj)
        else:
            super().save_model(request, obj, form, change)

    def save_formset(self, request, form, formset, change):
        instancias = formset.save(commit=False)
        # `commit=False` deixa a exclusão por conta de quem chama: sem este
        # laço, marcar "apagar" num Veiculo, Profissional ou AtendimentoRegiao
        # não apagava nada, em silêncio. Van e Fornecedor não têm a opção
        # (`can_delete=False`) — se desativam.
        for apagado in formset.deleted_objects:
            apagado.delete()
        # Van saindo de ativa → inativa passa pelo serviço (3.5.5.9), nunca por
        # save() direto: é o lock do teto e a checagem de atendimento marcado.
        desativando = {f.instance.pk for f in formset.forms if isinstance(f, VanForm) and f.desativando}
        for instancia in instancias:
            if isinstance(instancia, Van):
                validar_van(instancia.fornecedor)
                if instancia.pk in desativando:
                    desativar_van(instancia)
                    continue
            elif isinstance(instancia, Veiculo):
                validar_veiculo(instancia.fornecedor)
            elif isinstance(instancia, AtendimentoRegiao):
                validar_atendimento_regiao(instancia.fornecedor, instancia.regiao, instancia.tipo)
            instancia.save()
        formset.save_m2m()


@admin.register(Van)
class VanAdmin(admin.ModelAdmin):
    form = VanForm
    list_display = ("apelido", "fornecedor", "placa", "ativa")

    def save_model(self, request, obj, form, change):
        validar_van(obj.fornecedor)
        if form.desativando:
            desativar_van(obj)  # 3.5.5.9 — lock do teto e atendimento marcado
        else:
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
    form = AtendimentoRegiaoForm
    list_display = ("fornecedor", "regiao", "tipo")
    list_filter = ("tipo",)
    autocomplete_fields = ["regiao"]

    def save_model(self, request, obj, form, change):
        validar_atendimento_regiao(obj.fornecedor, obj.regiao, obj.tipo)
        super().save_model(request, obj, form, change)
