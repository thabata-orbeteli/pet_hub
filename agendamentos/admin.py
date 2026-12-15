from django import forms
from django.contrib import admin
from django.core.exceptions import ValidationError
from django.utils.formats import date_format
from django.utils.html import format_html, format_html_join
from django.utils.timezone import localtime

from fornecedores.models import Fornecedor
from fornecedores.services import TipoFornecedorInvalido

from .models import (
    Agendamento,
    AgendamentoEvento,
    DevolucaoPix,
    AtorTipo,
    Avaliacao,
    Bloqueio,
    BuscaSemResultado,
    ContestacaoNaoComparecimento,
    FechamentoAgenda,
    ItemAgendamento,
    Origem,
    PadraoParadaMovel,
    ParadaMovel,
    RegraDisponibilidade,
    Reserva,
    ReservaFechada,
    TipoEvento,
)
from .services import contestacao as servico_contestacao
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
    conferir_vans_do_padrao,
    declarar_parada,
    editar_parada,
    salvar_padrao,
    validar_declaracao_movel,
)
from .services.remanejo import RemanejoInvalido, conferir_remanejo, remanejar
from .services.reserva import HorarioOcupado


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
    """A declaração (só móvel, com duração, região coberta — §4.1.1, G39(a)),
    o teto (3.5.5.6) e "agenda livre, reserva travada" (§3.5.3) moram no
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
        except ValidationError as erro:
            # Campo que não está no form (o `fornecedor` é readonly na edição)
            # vai para o erro geral — `add_error` recusaria e a tela viraria 500.
            if not hasattr(erro, "error_dict"):
                self.add_error(None, erro)
                return
            for campo, mensagens in erro.message_dict.items():
                for mensagem in mensagens:
                    self.add_error(campo if campo in self.fields else None, mensagem)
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
        # A parada não muda de fornecedor (3.5.5.9). A origem é registro de
        # qual linha do roteiro a gerou, e só o gerador a escreve: escolhida à
        # mão, cobriria uma semana que o roteiro nunca gerou e o alarme do
        # horizonte não veria o buraco (§4.23.1 caso 4).
        # `fechada_pelo_roteiro` é do "Tirar do roteiro": reabrir a parada o apaga.
        return ("fornecedor", "origem_padrao", "fechada_pelo_roteiro") if obj else ("origem_padrao", "fechada_pelo_roteiro")

    def save_model(self, request, obj, form, change):
        # 3.5.5.9 — salva pelo serviço, com o lock do teto: nunca obj.save().
        if change:
            editar_parada(obj)
        else:
            declarar_parada(obj)

    def has_delete_permission(self, request, obj=None):
        # Parada se fecha (`ativa=False`, §3.5.3), não se apaga: a apagada
        # renasceria na geração seguinte do roteiro (T-018, Dúvida 1).
        return False


# §10.10, decisão 4 — a ordem em que a tela mostra; tudo menos o recurso é
# readonly, e é isso que garante, estruturalmente, "remanejo nunca muda
# horário". `status` também: a máquina de estados do §3.7.2 tem uma porta só,
# que é `services.eventos.transicionar`.
CAMPOS_DO_AGENDAMENTO = (
    "uuid",
    "reserva",
    "pet",
    "profissional",
    "van",
    "parada_movel",
    "inicio",
    "fim",
    "inicio_previsto",
    "fim_previsto",
    "status",
    "confirmacao",
    # O snapshot do §3.6.2 — readonly pela mesma razão do horário: congelado é
    # congelado (§3.6.1). A única porta de escrita é `criar_reserva`.
    "valor_centavos",
    "porte",
    "pelagem",
    "peso_kg",
    "condicoes_aplicadas",
    "buffer_minutos",
    # E3.x4 — a instrução do tutor para esta vez. Readonly porque `save_model` só
    # chama `remanejar`: campo editável aqui seria edição que some em silêncio
    # (§4.23). A única porta de escrita é `criar_reserva`.
    "observacao_atendimento",
    # T-026 — o "Vai atrasar no trajeto?" do operador: só a fila do dia escreve.
    "atraso_trajeto_minutos",
    "criado_em",
)

CAMPOS_DO_ITEM = ("servico", "nome", "modo", "preco_centavos", "duracao_minutos")


class ItemAgendamentoInline(admin.TabularInline):
    """§3.6.3 — o carrinho congelado, só leitura. Mesma regra do
    `AgendamentoEventoAdmin`: o que o banco recusaria (ou, aqui, o que nenhum
    caminho de escrita deveria tocar) é dito na camada onde a pessoa clica, em
    vez de deixá-la descobrir por erro."""

    model = ItemAgendamento
    extra = 0
    can_delete = False
    fields = CAMPOS_DO_ITEM
    readonly_fields = CAMPOS_DO_ITEM

    def has_add_permission(self, request, obj=None):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False


def _campo_do_recurso(agendamento):
    """§3.5.5.4 — profissional e van são o mesmo papel em tipos diferentes de
    fornecedor. Mostrar só o que se aplica evita o furo de preencher os dois
    (ou nenhum) e bater no CHECK `agendamento_um_recurso`."""
    if agendamento.reserva.fornecedor.tipo == Fornecedor.Tipo.FIXO:
        return "profissional"
    return "van"


class AgendamentoForm(forms.ModelForm):
    """O único campo editável é o recurso, e ele passa por `conferir_remanejo`
    — mesmo caminho do serviço, com o mesmo lock — para a colisão virar a
    mensagem do §10.6 no campo, em vez de 500. É `_post_clean` e não `clean()`
    pelo motivo de sempre: só depois do `full_clean` do model a instância
    existe montada com o valor novo. Roda dentro do `transaction.atomic` do
    `changeform_view`, então o FOR UPDATE do recurso vale até o commit do
    `save_model`."""

    class Meta:
        model = Agendamento
        fields = "__all__"

    def _post_clean(self):
        super()._post_clean()
        if self.errors:
            return
        campo = _campo_do_recurso(self.instance)
        recurso = getattr(self.instance, campo)
        if recurso is None:
            self.add_error(campo, "O atendimento precisa de um recurso — remanejar não é esvaziar.")
            return
        try:
            conferir_remanejo(self.instance, recurso)
        except (RemanejoInvalido, HorarioOcupado) as erro:
            self.add_error(campo, str(erro))


class SoLeituraInline(admin.TabularInline):
    """Inline de registro: mostra, nunca cria, edita nem apaga — o que o banco
    recusaria (ou o que só o serviço escreve) não aparece como opção."""

    extra = 0
    can_delete = False

    def get_readonly_fields(self, request, obj=None):
        return self.fields

    def has_add_permission(self, request, obj=None):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False


class AgendamentoEventoInline(SoLeituraInline):
    """O histórico do atendimento na página dele (T-064) — §3.7.5, só leitura
    como o `AgendamentoEventoAdmin`."""

    model = AgendamentoEvento
    fields = ("criado_em", "tipo", "de_status", "para_status", "ator_tipo", "ator_user", "origem", "motivo")
    ordering = ("criado_em", "id")


@admin.register(Agendamento)
class AgendamentoAdmin(admin.ModelAdmin):
    """A tela de remanejo do MVP (§3.9.3: "o remanejo no painel do dia tem que
    ser fácil"). Não cria e não apaga: criar por aqui seria uma segunda porta
    em volta de `criar_reserva` e das travas da E2.4, e apagar contraria §16.4
    — `Agendamento` é registro financeiro e permanece."""

    form = AgendamentoForm
    inlines = [ItemAgendamentoInline, AgendamentoEventoInline]
    list_display = ("pet", "inicio", "status", "confirmacao", "profissional", "van")
    list_filter = ("status", "confirmacao", "reserva__fornecedor")
    list_select_related = ("pet", "profissional", "van", "reserva__fornecedor")
    ordering = ("-inicio",)
    date_hierarchy = "inicio"

    def has_add_permission(self, request):
        return False

    def has_delete_permission(self, request, obj=None):
        return False

    def get_readonly_fields(self, request, obj=None):
        editavel = _campo_do_recurso(obj) if obj is not None else None
        return tuple(campo for campo in CAMPOS_DO_AGENDAMENTO if campo != editavel)

    def save_model(self, request, obj, form, change):
        # §10.10 — salva pelo serviço, com os locks e o evento: nunca obj.save().
        # `ator_tipo=ADMIN` com `origem=PLATAFORMA` é a linha do §3.7.4: quem
        # clicou foi a equipe, e é a plataforma que responde por isso.
        remanejar(
            obj,
            getattr(obj, _campo_do_recurso(obj)),
            ator_user=request.user,
            ator_tipo=AtorTipo.ADMIN,
            origem=Origem.PLATAFORMA,
        )


CAMPOS_DA_RESERVA = (
    "uuid",
    "fornecedor",
    "cliente",
    "taxi_dog",
    "taxi_dog_valor_centavos",
    "endereco_cep",
    "endereco_logradouro",
    "endereco_numero",
    "endereco_complemento",
    "endereco_bairro_texto",
    "endereco_regiao",
    "criado_em",
)


class AgendamentoNaReservaInline(SoLeituraInline):
    """Os atendimentos da reserva, um por pet (T-064). Só leitura: o remanejo é
    na página do atendimento — o link da linha —, que passa por `remanejar`."""

    model = Agendamento
    fields = ("pet", "inicio", "fim", "status", "confirmacao", "profissional", "van")
    ordering = ("inicio", "id")
    show_change_link = True


def _descricao_do_evento(evento):
    if evento.tipo == TipoEvento.TRANSICAO:
        o_que = f"{evento.get_de_status_display()} → {evento.get_para_status_display()}"
    elif evento.tipo == TipoEvento.CRIADO:
        o_que = f"{evento.get_tipo_display()} ({evento.get_para_status_display()})"
    else:
        o_que = evento.get_tipo_display()
    partes = [o_que, f"{evento.get_ator_tipo_display()} / {evento.get_origem_display()}"]
    if evento.motivo:
        partes.append(evento.get_motivo_display())
    return " · ".join(partes)


@admin.register(Reserva)
class ReservaAdmin(admin.ModelAdmin):
    """A reserva só para leitura (T-011): o taxi dog e o valor congelado, o
    endereço onde buscar. É snapshot (§3.6.1, §4.7) — a única porta de escrita é
    `criar_reserva`; editar aqui seria mudar o que o tutor comprou, e apagar
    contraria §16.4."""

    list_display = ("uuid", "fornecedor", "cliente", "taxi_dog", "criado_em")
    list_filter = ("taxi_dog", "fornecedor")
    search_fields = ("uuid", "cliente__user__username", "fornecedor__nome")
    list_select_related = ("fornecedor", "cliente__user")
    ordering = ("-criado_em",)
    date_hierarchy = "criado_em"
    fields = (*CAMPOS_DA_RESERVA, "eventos")
    readonly_fields = (*CAMPOS_DA_RESERVA, "eventos")
    inlines = [AgendamentoNaReservaInline]

    @admin.display(description="eventos dos atendimentos")
    def eventos(self, reserva):
        """Os eventos de todos os atendimentos da reserva numa linha do tempo só
        (T-064). O evento pertence ao atendimento, não à reserva (§3.7.5), e o
        Django não aninha inline — por isso a lista, e não um inline."""
        eventos = (
            AgendamentoEvento.objects.filter(agendamento__reserva=reserva)
            .select_related("agendamento__pet")
            .order_by("criado_em", "id")
        )
        if not eventos:
            return "—"
        linhas = format_html_join(
            "",
            "<li>{} · {} · {}</li>",
            (
                (date_format(localtime(evento.criado_em), "d/m/Y H:i"), evento.agendamento.pet, _descricao_do_evento(evento))
                for evento in eventos
            ),
        )
        return format_html("<ul>{}</ul>", linhas)

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False


@admin.register(AgendamentoEvento)
class AgendamentoEventoAdmin(admin.ModelAdmin):
    """§3.7.5 — a superfície de auditoria, e só isso. O banco já recusa UPDATE
    e DELETE (§10.10, decisão 1); desligar as três permissões é a mesma regra
    dita na camada onde a pessoa clica, em vez de deixá-la descobrir por erro
    de banco."""

    list_display = ("criado_em", "agendamento", "tipo", "de_status", "para_status", "ator_tipo", "origem", "motivo")
    list_filter = ("tipo", "ator_tipo", "origem", "motivo")
    list_select_related = ("agendamento__pet", "ator_user")
    ordering = ("-criado_em",)
    date_hierarchy = "criado_em"

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False


class PadraoParadaMovelForm(forms.ModelForm):
    """A declaração do roteiro passa pela MESMA regra do serviço
    (`validar_declaracao_movel`, §4.1.1, G39(a)). No `clean()`, porque não
    trava: o teto é conferido em cada parada gerada, não aqui (3.5.5.9)."""

    class Meta:
        model = PadraoParadaMovel
        fields = "__all__"

    def clean(self):
        cleaned = super().clean()
        fornecedor = cleaned.get("fornecedor")
        if fornecedor is not None:
            validar_declaracao_movel(fornecedor, cleaned.get("regiao"))
        return cleaned

    def _post_clean(self):
        # T-028 — a van escolhida na linha (3.5.5.10): diminuir as vagas abaixo
        # das vans, ou mudar o dia ou o horário para cima de outra linha da
        # mesma van, vira erro do form, nunca 500 no `save_model`.
        super()._post_clean()
        if self.errors or self.instance.fornecedor_id is None:
            return
        try:
            conferir_vans_do_padrao(self.instance)
        except ValidationError as erro:
            for campo, mensagens in erro.message_dict.items():
                for mensagem in mensagens:
                    self.add_error(campo if campo in self.fields else None, mensagem)


@admin.register(PadraoParadaMovel)
class PadraoParadaMovelAdmin(admin.ModelAdmin):
    """O roteiro semanal (3.5.5.5). O gerador do horizonte
    (`services.horizonte`, T-018) cria as paradas a partir dele."""

    form = PadraoParadaMovelForm
    list_display = ("fornecedor", "regiao", "dia_semana", "horario_inicio", "vagas", "ativo")
    list_filter = ("dia_semana", "ativo", "fornecedor")
    list_select_related = ("fornecedor", "regiao")
    ordering = ("fornecedor", "dia_semana", "horario_inicio")
    autocomplete_fields = ["regiao"]

    def save_model(self, request, obj, form, change):
        # §4.1.1 — salva pelo serviço: nunca obj.save().
        salvar_padrao(obj)

    def has_delete_permission(self, request, obj=None):
        # A linha do roteiro se desliga (`ativo=False`), não se apaga: apagada,
        # as paradas que gerou perdem a `origem_padrao` (SET_NULL) e a semana
        # que o dono mexeu volta a ser gerada no lugar antigo.
        return False


@admin.register(BuscaSemResultado)
class BuscaSemResultadoAdmin(admin.ModelAdmin):
    """§8.20 — só leitura: a linha nasce da busca (E3.3b) e não tem quem a
    edite. O relatório de verdade é step 2; aqui é conferência."""

    list_display = ("criado_em", "regiao", "especie", "porte", "pelagem", "servicos")
    list_filter = ("regiao", "especie", "porte")
    list_select_related = ("regiao",)
    ordering = ("-criado_em",)
    date_hierarchy = "criado_em"

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False


@admin.register(Avaliacao)
class AvaliacaoAdmin(admin.ModelAdmin):
    """T-034 — só leitura: a avaliação é do tutor (*"Avaliar"*, uma por pet
    atendido). A nota pública só aparece com 10+ e com a quantidade (§8.1)."""

    list_display = ("criado_em", "agendamento", "fornecedor", "nota", "comentario")
    list_filter = ("nota", "alvo")
    list_select_related = ("agendamento__pet", "agendamento__reserva__fornecedor")
    ordering = ("-criado_em",)
    date_hierarchy = "criado_em"

    @admin.display(description="pet shop")
    def fornecedor(self, obj):
        return obj.agendamento.reserva.fornecedor

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False


@admin.register(ContestacaoNaoComparecimento)
class ContestacaoNaoComparecimentoAdmin(admin.ModelAdmin):
    """T-034 — a equipe resolve a contestação (`cancelamentos.md` §6.3), pelas
    duas ações. Nada se edita à mão: a decisão grava autor e horário (o CHECK
    `contestacao_decidida_com_autor`), e o agendamento não muda de status. A
    resposta ao tutor sai pelo WhatsApp, fora daqui, no MVP."""

    list_display = ("criado_em", "agendamento", "estado", "decidida_em", "decidida_por")
    list_filter = ("estado",)
    list_select_related = ("agendamento__pet", "decidida_por")
    ordering = ("-criado_em",)
    date_hierarchy = "criado_em"
    actions = ("aceitar", "recusar")

    def _decidir(self, request, queryset, estado):
        feitas = sum(
            servico_contestacao.decidir(c.pk, estado, decidida_por=request.user) for c in queryset.only("pk")
        )
        self.message_user(request, f"{feitas} contestação(ões) decidida(s); as já decididas ficaram como estavam.")

    @admin.action(description="Aceitar a contestação (o pet shop devolve o restante pelo Pix)")
    def aceitar(self, request, queryset):
        self._decidir(request, queryset, ContestacaoNaoComparecimento.Estado.ACEITA)

    @admin.action(description="Recusar a contestação (o não comparecimento fica)")
    def recusar(self, request, queryset):
        self._decidir(request, queryset, ContestacaoNaoComparecimento.Estado.RECUSADA)

    def has_add_permission(self, request):
        return False

    # Sem "Salvar": um save() do formulário regravaria a linha inteira por cima de
    # uma decisão que a ação acabou de gravar — e a decisão sumiria em silêncio
    # (§4.23). As ações só pedem a permissão de ver.
    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False


class ReservaFechadaInline(SoLeituraInline):
    model = ReservaFechada
    fk_name = "fechamento"
    fields = ("reserva", "pago", "valor_centavos", "desfecho", "reserva_nova", "decidido_em", "devolvido_em")


@admin.register(FechamentoAgenda)
class FechamentoAgendaAdmin(admin.ModelAdmin):
    """T-035 — só leitura: o fechamento nasce do *"Fechar o dia"* do painel, que
    cancela os agendamentos, fecha o período e avisa os clientes numa transação
    (`agendamentos/services/fechamento.py`). Criar ou editar aqui pularia tudo isso."""

    list_display = ("criado_em", "fornecedor", "inicio", "fim", "dia_todo", "motivo", "feito_por")
    list_filter = ("motivo", "dia_todo")
    list_select_related = ("fornecedor", "feito_por")
    ordering = ("-criado_em",)
    date_hierarchy = "criado_em"
    inlines = (ReservaFechadaInline,)

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False


@admin.register(ReservaFechada)
class ReservaFechadaAdmin(admin.ModelAdmin):
    """T-035 — só leitura: o desfecho muda pelas portas do serviço (o tutor
    remarca levando o Pix ou pede a devolução; o dono registra *"Devolvi o Pix"*)."""

    list_display = ("criado_em", "reserva", "pago", "valor_centavos", "desfecho", "decidido_em", "devolvido_em")
    list_filter = ("desfecho", "pago")
    list_select_related = ("reserva__fornecedor",)
    ordering = ("-criado_em",)

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False


@admin.register(DevolucaoPix)
class DevolucaoPixAdmin(admin.ModelAdmin):
    """T-073 — só leitura: o *"Devolvi o Pix"* do dono, com o valor que ele digitou.
    Append-only, como o log: devolução registrada não se desfaz (§3.7.3)."""

    list_display = ("criado_em", "reserva", "motivo", "valor_centavos", "valor_calculado_centavos", "devolvido_por")
    list_filter = ("motivo",)
    list_select_related = ("reserva__fornecedor", "devolvido_por")
    ordering = ("-criado_em",)

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False
