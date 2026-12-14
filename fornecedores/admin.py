from django import forms
from django.core.exceptions import ValidationError
from django.contrib import admin, messages
from django.template.response import TemplateResponse
from django.forms.models import InlineForeignKeyField

from agendamentos.services.funcoes_do_profissional import conferir_mudanca_de_funcao
from agendamentos.services.parada_movel import (
    TetoDeVansEstourado,
    VanComAgendamento,
    conferir_desativacao_van,
    conferir_duracao_vaga,
    desativar_van,
    salvar_duracao_vaga,
)
from catalogo.admin import ItemCatalogoInline

from . import cadastro, mudancas
from .chave_pix import ROTULOS, ChaveRecusada, TipoDeChave, chave_para_exibir, cnpj_formatado, normalizar_chave

from .models import (
    AcaoAdministrativa,
    AtendimentoRegiao,
    Empresa,
    Fornecedor,
    PoliticaCondicao,
    Profissional,
    Van,
    Veiculo,
)
from .services import (
    AreaDeTaxiDogInvalida,
    CadastroRecusado,
    conferir_cnpj,
    TransicaoDeStatusInvalida,
    aprovar,
    pausar,
    reativar,
    TipoFornecedorInvalido,
    derivar_regiao_do_endereco,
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
        # O status muda só por `mudar_status` (histórico com ator, §17.11.19 D20) e
        # o endereço novo pendente, pelo fluxo da T-071 — nenhum dos dois por form.
        exclude = (
            "status",
            "endereco_novo_cep",
            "endereco_novo_logradouro",
            "endereco_novo_numero",
            "endereco_novo_complemento",
            "endereco_novo_bairro_texto",
        )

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
    # `duracao_vaga_minutos` e `deslocamento_medio_minutos` entram porque
    # `Fornecedor.clean()` os exige no MOVEL (3.5.5.9, 3.5.4.5) — sem o campo,
    # criar um móvel por aqui falharia sem ter onde corrigir.
    # `status` só se lê: muda pelas ações da lista de fornecedores, que passam por
    # `mudar_status` e gravam o histórico (§17.11.19 D20, T-069).
    fields = (
        "nome",
        "tipo",
        "status",
        "duracao_vaga_minutos",
        "deslocamento_medio_minutos",
        "endereco_cep",
        "endereco_logradouro",
        "endereco_numero",
    )
    readonly_fields = ("status",)
    show_change_link = True


class EmpresaForm(forms.ModelForm):
    """Na criação, o CNPJ e a chave passam pelas MESMAS regras do cadastro (§4.1.1):

    - CNPJ por `conferir_cnpj` — também recusa o CNPJ que outra empresa espera
      aprovar (`cnpj_novo`); sem isto, aprovar a troca da outra estouraria o UNIQUE
      (A34, `docs/status.md` §13);
    - chave por `normalizar_chave`, com o tipo escolhido — formato de CPF recusado
      (B12) e a chave gravada no formato do DICT.

    Na empresa que já existe os dois só se leem (`get_readonly_fields`): a troca é
    mudança pendente, e a primeira chave de quem não tem também (15a)."""

    tipo_da_chave = forms.ChoiceField(
        label="Tipo da chave Pix",
        choices=[("", "—"), *((t.value, ROTULOS[t]) for t in TipoDeChave)],
        required=False,
        help_text="Obrigatório com a chave. Chave no formato de CPF é recusada.",
    )

    class Meta:
        model = Empresa
        fields = "__all__"

    def clean_cnpj(self):
        cnpj = self.cleaned_data.get("cnpj")
        if self.instance.pk is not None or not cnpj:
            return cnpj
        try:
            return conferir_cnpj(cnpj)
        except CadastroRecusado as recusa:
            raise forms.ValidationError(str(recusa)) from recusa

    def clean(self):
        dados = super().clean()
        chave = dados.get("chave_pix")
        if self.instance.pk is None and chave:
            try:
                dados["chave_pix"] = normalizar_chave(dados.get("tipo_da_chave"), chave)
            except ChaveRecusada as recusa:
                self.add_error("chave_pix", str(recusa))
        return dados


@admin.register(Empresa)
class EmpresaAdmin(admin.ModelAdmin):
    form = EmpresaForm
    list_display = ("razao_social", "cnpj", "subconta_gateway_id")
    search_fields = ("razao_social", "cnpj")
    # Mudança pendente só se lê aqui: quem a escreve, aprova e recusa é o
    # fluxo da T-071, que grava o histórico (§17.11.19 C16).
    readonly_fields = ("cnpj_novo", "chave_pix_nova")
    inlines = [FornecedorInline]

    def get_readonly_fields(self, request, obj=None):
        """Na empresa que já existe, CNPJ e chave Pix também só se leem: a troca
        é mudança pendente, com análise e histórico (§17.11.19 C15, C16 — T-071).
        Na criação, o Admin ainda precisa digitá-los."""
        campos = super().get_readonly_fields(request, obj)
        return (*campos, "cnpj", "chave_pix") if obj is not None else campos

    def get_fields(self, request, obj=None):
        campos = list(super().get_fields(request, obj))
        # O tipo só serve para digitar a chave — na empresa que já existe, ela só se lê.
        if obj is not None and "tipo_da_chave" in campos:
            campos.remove("tipo_da_chave")
        return campos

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


def conferir_tipo_do_fornecedor(form, dados, validar):
    """G46 — `validar_van`/`validar_veiculo` (§3.9.2) rodam no `clean()` do
    form, para a recusa sair como mensagem e não como 500 no `save_model`/
    `save_formset`. É a mesma regra do serviço, chamada pelo mesmo caminho
    (§4.1.1). No form próprio o erro sai no campo `fornecedor`; no inline o
    campo é o pai, oculto, e o erro sai na linha. Roda também na linha que não
    mudou: Fornecedor que trocou de tipo com van ou veículo antigo é acusado ao
    salvar (§4.23), e o Veiculo se apaga na própria linha."""
    fornecedor = dados.get("fornecedor")
    if fornecedor is None:
        return
    try:
        validar(fornecedor)
    except TipoFornecedorInvalido as erro:
        campo = None if isinstance(form.fields.get("fornecedor"), InlineForeignKeyField) else "fornecedor"
        form.add_error(campo, str(erro))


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

    def clean(self):
        dados = super().clean()
        conferir_tipo_do_fornecedor(self, dados, validar_van)
        return dados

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


class VeiculoForm(forms.ModelForm):
    class Meta:
        model = Veiculo
        fields = "__all__"

    def clean(self):
        dados = super().clean()
        conferir_tipo_do_fornecedor(self, dados, validar_veiculo)
        return dados


class VeiculoInline(admin.TabularInline):
    model = Veiculo
    form = VeiculoForm
    extra = 0


class ProfissionalForm(forms.ModelForm):
    """G134 — tirar *"atende"* ou *"dirige"* (ou desativar) de quem tem banho ou
    viagem do taxi dog por terminar é recusado, com o que resolver antes. Mesmo
    desenho do `VanForm`: `_post_clean`, porque só aí a instância tem os valores
    novos; o FOR UPDATE vale até o commit do `save_model`."""

    class Meta:
        model = Profissional
        fields = "__all__"

    def _post_clean(self):
        super()._post_clean()
        # Só quem tira uma função ou desativa trava a pessoa: no inline do
        # Fornecedor, travar todos os profissionais a cada "Salvar", na ordem do
        # formset, inverteria a ordem com o fechar o dia (Fornecedor → Profissional).
        if self.errors or not {"atende", "dirige", "ativo"} & set(self.changed_data):
            return
        try:
            conferir_mudanca_de_funcao(self.instance)
        except ValidationError as erro:
            self.add_error(None, erro)


class ProfissionalInline(admin.TabularInline):
    model = Profissional
    form = ProfissionalForm
    extra = 0


class AtendimentoRegiaoForm(forms.ModelForm):
    """`validar_atendimento_regiao` inteira no `clean()` (G46): o tipo que não
    bate com o fornecedor (§3.9.2) sai em `tipo`, a cidade no taxi dog (§3.8.3)
    sai em `regiao` — na tela própria e no inline do Fornecedor, em vez de 500."""

    class Meta:
        model = AtendimentoRegiao
        fields = "__all__"

    def clean(self):
        dados = super().clean()
        fornecedor, regiao, tipo = dados.get("fornecedor"), dados.get("regiao"), dados.get("tipo")
        if fornecedor and regiao and tipo:
            try:
                validar_atendimento_regiao(fornecedor, regiao, tipo)
            except TipoFornecedorInvalido as erro:
                self.add_error("tipo", str(erro))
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


class AcaoAdministrativaInline(admin.TabularInline):
    """A ficha mostra o histórico (§17.11.19 D20) — só leitura: a tabela recusa
    `UPDATE` e `DELETE` no banco, e o Admin não oferece o que o banco recusaria."""

    model = AcaoAdministrativa
    fk_name = "fornecedor"
    extra = 0
    can_delete = False
    fields = ("criado_em", "acao", "mudanca", "motivo", "ator")
    readonly_fields = fields
    ordering = ("-criado_em", "-id")

    def has_add_permission(self, request, obj=None):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False


def _acao_de_status(servico, descricao, avisa=False):
    """Ação da lista de fornecedores que passa por `mudar_status` — trava, confere
    a transição e grava o histórico com quem clicou. Recusar não está aqui: exige
    motivo, e o back-office que o pede é da T-072. `avisa`: o serviço manda o
    e-mail ao dono (aprovar, T-070) e precisa do endereço do site."""

    def acao(modeladmin, request, queryset):
        extra = {"url_base": request.build_absolute_uri("/")} if avisa else {}
        for fornecedor in queryset:
            try:
                servico(fornecedor, ator=request.user, **extra)
            except TransicaoDeStatusInvalida as erro:
                modeladmin.message_user(request, f"{fornecedor.nome}: {erro}", level=messages.ERROR)
            else:
                modeladmin.message_user(request, f"{fornecedor.nome}: {fornecedor.get_status_display()}.")

    acao.short_description = descricao
    # Sem isto, o Django oferece a ação a qualquer `is_staff` que só VÊ a lista.
    acao.allowed_permissions = ("change",)
    acao.__name__ = f"acao_{servico.__name__}"
    return acao


@admin.action(description="Enviar para análise (rascunho → em análise)", permissions=("change",))
def acao_enviar_para_analise(modeladmin, request, queryset):
    """A33 (`docs/status.md` §13): o fornecedor criado no Admin nasce `RASCUNHO` e
    não tinha caminho para `EM_ANALISE` fora do `seed_demo`. Passa pela MESMA porta
    do "Enviar para análise" do cadastro (`cadastro.enviar`): só com as etapas
    obrigatórias feitas (A4), e com a trava do rascunho. Depois, a aprovação é a do
    back-office (T-072), que confere a chave Pix e pede a coordenada da loja."""
    for fornecedor in queryset:
        try:
            cadastro.enviar(fornecedor)
        except cadastro.CadastroIncompleto as falta:
            modeladmin.message_user(
                request, f"{fornecedor.nome}: falta {', '.join(falta.faltas)}.", level=messages.ERROR
            )
        except (cadastro.CadastroSoLeitura, TransicaoDeStatusInvalida) as erro:
            modeladmin.message_user(request, f"{fornecedor.nome}: {erro}", level=messages.ERROR)
        else:
            modeladmin.message_user(request, f"{fornecedor.nome}: {fornecedor.get_status_display()}.")


def _valor_para_conferir(fornecedor, mudanca):
    """O pendente como a dona confere no banco: a chave legível, o CNPJ formatado."""
    valor = mudancas.pendente(fornecedor, mudanca)
    if valor is None:
        return None
    return chave_para_exibir(valor) if mudanca == AcaoAdministrativa.Mudanca.CHAVE_PIX else cnpj_formatado(valor)


def _acao_de_aprovar_mudanca(mudanca, descricao):
    """Aprovar a mudança pendente da empresa pela ficha do fornecedor, até o
    back-office (T-072) — a porta de emergência, como `_acao_de_status`. Grava o
    histórico com quem clicou e o fornecedor como alvo (D20).

    **Em dois passos:** o primeiro clique mostra, de cada fornecedor marcado, a
    razão social, o valor atual e o pendente (B13: a dona digita a chave no app do
    banco e confere o recebedor); só o "Aprovar" dessa página aprova, e aprova o
    valor que ela viu (`esperado`). Se o dono cancelou e pediu outro no meio, o
    serviço recusa — a dona nunca aprova uma chave que não conferiu.

    Recusar não está aqui: exige motivo, e o back-office que o pede é da T-072. O
    endereço também não: a aprovação pede a coordenada nova (A9)."""

    def acao(modeladmin, request, queryset):
        fornecedores = list(queryset.select_related("empresa"))
        if request.POST.get("confirmado") != "1":
            linhas = [
                {
                    "fornecedor": f,
                    "atual": (
                        chave_para_exibir(f.empresa.chave_pix)
                        if mudanca == AcaoAdministrativa.Mudanca.CHAVE_PIX
                        else cnpj_formatado(f.empresa.cnpj)
                    ),
                    "pendente": _valor_para_conferir(f, mudanca),
                    "esperado": mudancas.pendente(f, mudanca) or "",
                }
                for f in fornecedores
            ]
            return TemplateResponse(
                request,
                "admin/fornecedores/confirmar_mudanca.html",
                {
                    **modeladmin.admin_site.each_context(request),
                    "title": descricao,
                    "linhas": linhas,
                    "acao": acao.__name__,
                    "chave": mudanca == AcaoAdministrativa.Mudanca.CHAVE_PIX,
                    "opts": modeladmin.model._meta,
                },
            )
        for fornecedor in fornecedores:
            esperado = request.POST.get(f"esperado_{fornecedor.pk}") or None
            try:
                mudancas.aprovar_mudanca(fornecedor, mudanca, ator=request.user, esperado=esperado)
            except mudancas.MudancaRecusada as erro:
                modeladmin.message_user(request, f"{fornecedor.nome}: {erro}", level=messages.ERROR)
            else:
                modeladmin.message_user(request, f"{fornecedor.nome}: {descricao.lower()} — feito.")
        return None

    acao.short_description = descricao
    acao.allowed_permissions = ("change",)
    acao.__name__ = f"acao_aprovar_{mudanca.lower()}"
    return acao


@admin.register(Fornecedor)
class FornecedorAdmin(admin.ModelAdmin):
    form = FornecedorForm
    list_display = ("nome", "empresa", "tipo", "status", "endereco_regiao")
    list_filter = ("tipo", "status")
    search_fields = ("nome", "empresa__razao_social")
    list_select_related = ("empresa", "endereco_regiao")
    # `status` muda pelas ações (histórico com ator); o endereço novo pendente,
    # pelo fluxo da T-071.
    readonly_fields = (
        "status",
        "endereco_novo_cep",
        "endereco_novo_logradouro",
        "endereco_novo_numero",
        "endereco_novo_complemento",
        "endereco_novo_bairro_texto",
    )
    actions = [
        acao_enviar_para_analise,
        _acao_de_status(aprovar, "Aprovar o cadastro (em análise → aprovado)", avisa=True),
        _acao_de_status(pausar, "Pausar (sai da busca; as reservas continuam)"),
        _acao_de_status(reativar, "Reativar (pausado → aprovado)"),
        _acao_de_aprovar_mudanca(
            AcaoAdministrativa.Mudanca.CHAVE_PIX, "Aprovar a chave Pix nova da empresa"
        ),
        _acao_de_aprovar_mudanca(AcaoAdministrativa.Mudanca.CNPJ, "Aprovar o CNPJ novo da empresa"),
    ]
    inlines = [
        VanInline,
        VeiculoInline,
        ProfissionalInline,
        AtendimentoRegiaoInline,
        ItemCatalogoInline,
        PoliticaCondicaoInline,
        AcaoAdministrativaInline,
    ]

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
        # Os `validar_*` abaixo já rodaram no `clean()` dos forms (G46), onde a
        # recusa vira mensagem; aqui ficam como última guarda de quem salva sem
        # passar pelo form.
        for instancia in instancias:
            if isinstance(instancia, Van):
                validar_van(instancia.fornecedor)
                if instancia.pk in desativando:
                    desativar_van(instancia)
                    _avisar_escolhas_retiradas(request, instancia)
                    continue
            elif isinstance(instancia, Veiculo):
                validar_veiculo(instancia.fornecedor)
            elif isinstance(instancia, AtendimentoRegiao):
                validar_atendimento_regiao(instancia.fornecedor, instancia.regiao, instancia.tipo)
            instancia.save()
        formset.save_m2m()


def _avisar_escolhas_retiradas(request, van):
    """3.5.5.10 (T-028) — `desativar_van` tirou a van das vagas futuras e do
    roteiro, que viraram "Qualquer van": o dono fica sabendo."""
    n = getattr(van, "escolhas_retiradas", 0)
    if n:
        messages.info(
            request,
            f"A {van.apelido} estava escolhida em {n} vaga{'s' if n > 1 else ''} ou linha{'s' if n > 1 else ''} "
            "do roteiro, que agora ficam com \"Qualquer van\".",
        )


@admin.register(Van)
class VanAdmin(admin.ModelAdmin):
    form = VanForm
    list_display = ("apelido", "fornecedor", "placa", "ativa")
    list_filter = ("ativa",)
    search_fields = ("apelido", "placa", "fornecedor__nome")
    list_select_related = ("fornecedor",)

    def save_model(self, request, obj, form, change):
        validar_van(obj.fornecedor)
        if form.desativando:
            desativar_van(obj)  # 3.5.5.9 — lock do teto e atendimento marcado
            _avisar_escolhas_retiradas(request, obj)
        else:
            super().save_model(request, obj, form, change)


@admin.register(Veiculo)
class VeiculoAdmin(admin.ModelAdmin):
    form = VeiculoForm
    list_display = ("apelido", "fornecedor", "placa", "capacidade_pets")
    search_fields = ("apelido", "placa", "fornecedor__nome")
    list_select_related = ("fornecedor",)

    def save_model(self, request, obj, form, change):
        validar_veiculo(obj.fornecedor)
        super().save_model(request, obj, form, change)


@admin.register(Profissional)
class ProfissionalAdmin(admin.ModelAdmin):
    form = ProfissionalForm
    list_display = ("nome", "fornecedor", "atende", "dirige", "ativo")
    list_filter = ("atende", "dirige", "ativo")
    search_fields = ("nome", "fornecedor__nome")
    list_select_related = ("fornecedor",)


@admin.register(PoliticaCondicao)
class PoliticaCondicaoAdmin(admin.ModelAdmin):
    list_display = ("fornecedor", "condicao", "atende", "acrescimo_minutos")
    list_filter = ("condicao", "atende")
    list_select_related = ("fornecedor", "condicao")


@admin.register(AtendimentoRegiao)
class AtendimentoRegiaoAdmin(admin.ModelAdmin):
    form = AtendimentoRegiaoForm
    list_display = ("fornecedor", "regiao", "tipo")
    list_filter = ("tipo",)
    search_fields = ("fornecedor__nome", "regiao__nome")
    list_select_related = ("fornecedor", "regiao")
    autocomplete_fields = ["regiao"]

    def save_model(self, request, obj, form, change):
        validar_atendimento_regiao(obj.fornecedor, obj.regiao, obj.tipo)
        super().save_model(request, obj, form, change)


@admin.register(AcaoAdministrativa)
class AcaoAdministrativaAdmin(admin.ModelAdmin):
    """Só inserção (§17.11.19 D20): o Admin lista, nunca edita nem apaga."""

    list_display = ("criado_em", "acao", "mudanca", "fornecedor", "cliente", "ator")
    list_filter = ("acao",)
    list_select_related = ("fornecedor", "cliente__user", "ator")
    readonly_fields = ("criado_em", "ator", "acao", "mudanca", "fornecedor", "cliente", "motivo")

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False
