from django import forms
from django.contrib import admin, messages
from django.contrib.auth.admin import UserAdmin

from nucleo.email import enviar_email
from nucleo.marca import marca

from .models import ContadorDeTentativas, Endereco, Membro, PerfilCliente, Usuario


class EnderecoForm(forms.ModelForm):
    """§3.8.4 — sem número é `S/N`. A regra mora no `Endereco.clean()` (G39 (b),
    `architecture.md` §4.1.1), que o `full_clean()` do form roda: o campo deixa de
    ser `required` aqui para a recusa vir de um lugar só, com a mensagem que ensina a
    convenção (senão o `required` do Django e o `clean()` dariam a mensagem duas vezes).

    Sem `latitude` e `longitude`: a coordenada real do tutor nunca se guarda
    (`docs/arch/seguranca-lgpd.md` §16.3; G111 f, T-038) — o sistema usa o
    centroide da região. As colunas ficam nulas, e nenhuma porta as escreve."""

    class Meta:
        model = Endereco
        exclude = ("latitude", "longitude")

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["numero"].required = False


class EnderecoInline(admin.TabularInline):
    model = Endereco
    form = EnderecoForm
    extra = 0
    autocomplete_fields = ["regiao"]


@admin.register(Usuario)
class UsuarioAdmin(UserAdmin):
    actions = ["mandar_email_de_teste"]

    def get_actions(self, request):
        """O teste de e-mail é só do superusuário: o Render Free não tem Shell, e é
        por aqui que a conferência da T-080 dispara um e-mail real pela aplicação."""
        acoes = super().get_actions(request)
        if not request.user.is_superuser:
            acoes.pop("mandar_email_de_teste", None)
        return acoes

    @admin.action(description="Mandar e-mail de teste ao meu e-mail")
    def mandar_email_de_teste(self, request, queryset):
        """T-080 — prova o envio real (Resend). Vai sempre ao e-mail de quem clicou,
        seja qual for a seleção: um teste não pode chegar a um tutor real quando o
        domínio for verificado (§16.3, minimização). Sem domínio (G82), só o e-mail da
        conta do Resend recebe; os outros falham e o erro vai ao Sentry."""
        if not request.user.is_superuser:
            return
        if not request.user.email:
            self.message_user(request, "Sua conta não tem e-mail.", messages.WARNING)
            return
        a_marca = marca()
        enviado = enviar_email(
            assunto=f"Teste de e-mail — {a_marca['name']}",
            texto=f"Este é um e-mail de teste {a_marca['de']}. Se ele chegou, o envio está funcionando.",
            para=request.user.email,
        )
        if enviado:
            self.message_user(request, "E-mail de teste enviado. Confira a caixa de entrada e o painel do Resend.")
        else:
            self.message_user(request, "O e-mail não saiu — o erro foi ao Sentry.", messages.ERROR)


@admin.register(PerfilCliente)
class PerfilClienteAdmin(admin.ModelAdmin):
    list_display = ("user", "telefone")
    list_select_related = ("user",)
    search_fields = ("user__username", "user__email", "telefone")
    inlines = [EnderecoInline]


@admin.register(Membro)
class MembroAdmin(admin.ModelAdmin):
    list_display = ("user", "empresa", "fornecedor", "papel")
    list_filter = ("papel",)
    search_fields = ("user__username", "empresa__razao_social", "fornecedor__nome")
    list_select_related = ("user", "empresa", "fornecedor")
    autocomplete_fields = ["empresa", "fornecedor"]


@admin.register(Endereco)
class EnderecoAdmin(admin.ModelAdmin):
    form = EnderecoForm
    list_display = ("cliente", "logradouro", "numero", "regiao", "padrao")
    list_filter = ("padrao",)
    search_fields = ("cliente__user__username",)
    list_select_related = ("cliente__user", "regiao")
    autocomplete_fields = ["regiao"]


@admin.register(ContadorDeTentativas)
class ContadorDeTentativasAdmin(admin.ModelAdmin):
    """O limite de tentativas (T-041) — para a equipe ver se uma rota está sendo
    forçada. A chave é um HMAC: não diz de quem é (§16.3). Apagar a linha destrava
    na hora (o suporte de quem ficou preso); criar e editar, não."""

    list_display = ("rota", "contagem", "janela_inicio")
    list_filter = ("rota",)
    date_hierarchy = "janela_inicio"
    ordering = ("-janela_inicio", "-contagem")

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False
