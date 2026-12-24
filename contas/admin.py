import copy

from django import forms
from django.contrib import admin, messages
from django.contrib.auth.admin import GroupAdmin, UserAdmin
from django.contrib.auth.forms import AdminPasswordChangeForm, AdminUserCreationForm, UserChangeForm
from django.contrib.auth.models import Group, Permission

from nucleo.email import enviar_email
from nucleo.marca import marca

from . import limites
from .acesso import PERMISSAO_CUSTOS_DA_PLATAFORMA, ve_custos_da_plataforma
from .forms import MENSAGEM_DIGITE_A_SENHA, MENSAGEM_SENHA_INCORRETA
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


def _permissao_de_custos():
    app_label, codename = PERMISSAO_CUSTOS_DA_PLATAFORMA
    return Permission.objects.filter(content_type__app_label=app_label, codename=codename).first()


def pode_dar_permissao_de_custos(usuario):
    """T-074 — "ver custos da plataforma" é só da dona (`docs/arch/telas.md`
    §17.11.19 item 25). Toda a equipe é superusuário e entra no Admin: sem esta
    trava, qualquer um marcaria a permissão na própria conta (ou entraria num grupo
    que a tem). Só quem já a tem dá ou tira — e, enquanto ninguém a tem, o primeiro
    superusuário a dá (é como a dona a recebe em produção)."""
    permissao = _permissao_de_custos()
    if permissao is None or ve_custos_da_plataforma(usuario):
        return True
    return not (permissao.user_set.exists() or permissao.group_set.filter(user__isnull=False).exists())


class _GuardaDaPermissaoDeCustos:
    """Desfaz, depois de salvar, a mudança de acesso aos custos da plataforma feita
    por quem não pode dá-la (`pode_dar_permissao_de_custos`) e avisa na tela."""

    def _fotografar(self, obj):
        raise NotImplementedError

    def _restaurar(self, obj, foto):
        raise NotImplementedError

    def save_related(self, request, form, formsets, change):
        obj = form.instance
        pode = pode_dar_permissao_de_custos(request.user)
        foto = self._fotografar(obj) if obj.pk else None
        super().save_related(request, form, formsets, change)
        if pode or foto is None:
            return
        if self._restaurar(obj, foto):
            self.message_user(
                request,
                "A permissão “ver custos da plataforma” não mudou: só quem já a tem pode dá-la ou tirá-la.",
                messages.WARNING,
            )


# ─── A senha de quem salva (24/12/2026) ───
#
# A sessão da equipe dura 14 dias. Sem isto, um computador logado bastaria para trocar
# a senha ou o e-mail de qualquer conta, ou criar outro login da equipe — e a senha
# pedida no link de senha do back-office não protegeria nada (§16.6).


def _campo_senha_de_quem_salva():
    return forms.CharField(
        label="Digite sua senha para confirmar",
        strip=False,
        max_length=128,
        help_text="A senha da sua conta, não a deste usuário.",
        error_messages={"required": MENSAGEM_DIGITE_A_SENHA},
        widget=forms.PasswordInput(attrs={"autocomplete": "current-password"}),
    )


class _ConfereSenhaDeQuemSalva:
    """Os três formulários de usuário do Admin. `quem_salva` vem do `UsuarioAdmin`, um
    formulário por request; sem ele, nada salva. Soma no limite de Minha conta."""

    quem_salva = None

    def clean_senha_de_quem_salva(self):
        senha = self.cleaned_data["senha_de_quem_salva"]
        if self.quem_salva is None:
            raise forms.ValidationError(MENSAGEM_SENHA_INCORRETA)
        minutos = limites.contar_tentativa(limites.Rota.MINHA_CONTA, usuario=str(self.quem_salva.uuid))
        if minutos is not None:
            raise forms.ValidationError(limites.mensagem(minutos))
        if not self.quem_salva.check_password(senha):
            raise forms.ValidationError(MENSAGEM_SENHA_INCORRETA)
        return ""  # a senha não segue adiante

    @property
    def changed_data(self):
        """Fora do histórico do Admin: a senha confirmada não é um dado que mudou."""
        return [campo for campo in super().changed_data if campo != "senha_de_quem_salva"]


class MudarUsuarioForm(_ConfereSenhaDeQuemSalva, UserChangeForm):
    senha_de_quem_salva = _campo_senha_de_quem_salva()


class CriarUsuarioForm(_ConfereSenhaDeQuemSalva, AdminUserCreationForm):
    senha_de_quem_salva = _campo_senha_de_quem_salva()


class TrocarSenhaDoUsuarioForm(_ConfereSenhaDeQuemSalva, AdminPasswordChangeForm):
    senha_de_quem_salva = _campo_senha_de_quem_salva()


_SECAO_DA_SENHA = ("Confirmar", {"fields": ("senha_de_quem_salva",)})


def _de(formulario, usuario):
    return type(formulario.__name__, (formulario,), {"quem_salva": usuario})


@admin.register(Usuario)
class UsuarioAdmin(_GuardaDaPermissaoDeCustos, UserAdmin):
    actions = ["mandar_email_de_teste"]
    form = MudarUsuarioForm
    add_form = CriarUsuarioForm
    change_password_form = TrocarSenhaDoUsuarioForm
    change_user_password_template = "admin/contas/trocar_senha_do_usuario.html"  # caminho de template — pragma: allowlist secret
    fieldsets = (*UserAdmin.fieldsets, _SECAO_DA_SENHA)
    add_fieldsets = (*UserAdmin.add_fieldsets, _SECAO_DA_SENHA)

    def get_form(self, request, obj=None, **kwargs):
        return _de(super().get_form(request, obj, **kwargs), request.user)

    def user_change_password(self, request, id, form_url=""):
        """O Django monta o formulário por `self.change_password_form`, sem o request. O
        `ModelAdmin` é um só para todas as threads: o de cada request vai numa cópia."""
        copia = copy.copy(self)
        copia.change_password_form = _de(self.change_password_form, request.user)
        return super(UsuarioAdmin, copia).user_change_password(request, id, form_url)

    def _fotografar(self, obj):
        permissao = _permissao_de_custos()
        direta = permissao is not None and obj.user_permissions.filter(pk=permissao.pk).exists()
        return direta, set(obj.groups.values_list("pk", flat=True)), ve_custos_da_plataforma(obj)

    def _restaurar(self, obj, foto):
        direta, grupos, acesso = foto
        permissao = _permissao_de_custos()
        mudou = permissao is not None and obj.user_permissions.filter(pk=permissao.pk).exists() != direta
        if mudou:
            (obj.user_permissions.add if direta else obj.user_permissions.remove)(permissao)
        obj = type(obj).objects.get(pk=obj.pk)
        if ve_custos_da_plataforma(obj) != acesso:
            obj.groups.set(grupos)
            mudou = True
        return mudou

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


admin.site.unregister(Group)


@admin.register(Group)
class GrupoAdmin(_GuardaDaPermissaoDeCustos, GroupAdmin):
    """T-074 — o grupo não vira atalho para a permissão dos custos da plataforma."""

    def _fotografar(self, obj):
        permissao = _permissao_de_custos()
        return permissao is not None and obj.permissions.filter(pk=permissao.pk).exists()

    def _restaurar(self, obj, tinha):
        permissao = _permissao_de_custos()
        if permissao is None or obj.permissions.filter(pk=permissao.pk).exists() == tinha:
            return False
        (obj.permissions.add if tinha else obj.permissions.remove)(permissao)
        return True
