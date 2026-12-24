"""Os formulários de `contas`: o endereço do tutor (T-062) e a conta do tutor (T-014).

O endereço — o MESMO no carrinho e em
`/conta/enderecos/` (`docs/arch/telas.md` §17.11.2, §17.11.8).

Só tamanho e formato. A regra — número `S/N`, rua e bairro que faltam, bairro da
lista oferecida, o padrão — é de `contas.services.salvar_endereco`.
"""

from django import forms
from django.contrib.auth.forms import AuthenticationForm, SetPasswordForm
from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError
from django.core.validators import validate_email

from . import conta_tutor
from .models import Endereco

# "Salvar como" (`marca-identidade.md` §6.7): o apelido gravado é o rótulo; "Outro"
# grava o "Nome do endereço" que o tutor deu.
SALVAR_COMO = (("casa", "Casa"), ("trabalho", "Trabalho"), ("outro", "Outro"))
APELIDOS = {valor: rotulo for valor, rotulo in SALVAR_COMO if valor != "outro"}


def _tamanho(campo):
    return Endereco._meta.get_field(campo).max_length


class FormularioEndereco(forms.Form):
    """O segundo passo do formulário, depois do CEP. O CEP vem junto, escondido,
    e é consultado de novo pelo servidor: nada do que o navegador manda decide a
    região."""

    cep = forms.CharField(max_length=9)
    logradouro = forms.CharField(max_length=_tamanho("logradouro"), required=False)
    bairro = forms.CharField(max_length=64, required=False)
    numero = forms.CharField(max_length=_tamanho("numero"), required=False, strip=False)
    complemento = forms.CharField(max_length=_tamanho("complemento"), required=False)
    salvar_como = forms.ChoiceField(choices=SALVAR_COMO, required=False)
    nome = forms.CharField(max_length=_tamanho("apelido"), required=False)

    @property
    def apelido(self):
        """Casa · Trabalho · o nome de "Outro"; vazio quando nada foi escolhido."""
        salvar_como = self.cleaned_data.get("salvar_como")
        if salvar_como == "outro":
            return self.cleaned_data.get("nome", "").strip()
        return APELIDOS.get(salvar_como, "")


def salvar_como_do_apelido(apelido):
    """O inverso, para abrir a edição: `(salvar_como, nome)`."""
    for valor, rotulo in APELIDOS.items():
        if apelido == rotulo:
            return valor, ""
    return ("outro", apelido) if apelido else ("", "")


# ─── Conta do tutor (T-014, `docs/arch/telas.md` §17.11.8, `marca-identidade.md` §6.9) ───

MENSAGEM_ENTRAR_INCORRETO = "Celular, e-mail, usuário ou senha incorretos."
MENSAGEM_CELULAR_INVALIDO = "Confira o celular digitado."
MENSAGEM_EMAIL_INVALIDO = "Confira o e-mail digitado."
# `dados-do-pet-shop.html` 13 (T-076).
MENSAGEM_EQUIPE_SEM_RECUPERACAO = "Logins da equipe não recuperam a senha por aqui. Peça ao responsável pelo pet shop."
MENSAGEM_JA_TEM_CONTA = {"celular": "Este celular já tem conta.", "email": "Este e-mail já tem conta."}


class FormularioEntrar(AuthenticationForm):
    """*"Celular, e-mail ou usuário da equipe"* + senha. A recusa nunca diz qual dos
    dois errou (§16.6) — conta inativa recebe a mesma (o backend nem a devolve)."""

    error_messages = {
        "invalid_login": MENSAGEM_ENTRAR_INCORRETO,
        "inactive": MENSAGEM_ENTRAR_INCORRETO,
    }

    def __init__(self, request=None, *args, **kwargs):
        super().__init__(request, *args, **kwargs)
        self.fields["username"].label = "Celular, e-mail ou usuário da equipe"
        self.fields["username"].max_length = 254


class _FormatoDaConta:
    """O formato de nome, celular e e-mail — o mesmo no "Criar conta" e em Minha conta.
    Cada formulário declara só os campos que usa; o Django chama só os `clean_` deles."""

    def clean_nome(self):
        nome = " ".join(self.cleaned_data["nome"].split())
        if not nome:
            raise ValidationError("Digite seu nome.")
        return nome

    def clean_celular(self):
        try:
            return conta_tutor.normalizar_celular(self.cleaned_data["celular"])
        except conta_tutor.CelularInvalido:
            raise ValidationError(MENSAGEM_CELULAR_INVALIDO) from None

    def clean_email(self):
        email = conta_tutor.normalizar_email(self.cleaned_data["email"])
        try:
            validate_email(email)
        except ValidationError:
            raise ValidationError(MENSAGEM_EMAIL_INVALIDO) from None
        return email


def _campo_nome(rotulo):
    return forms.CharField(label=rotulo, max_length=150, error_messages={"required": "Digite seu nome."})


def _campo_celular():
    return forms.CharField(
        label="Celular com WhatsApp", max_length=20, error_messages={"required": "Digite seu celular."}
    )


def _campo_email():
    return forms.CharField(label="E-mail", max_length=254, error_messages={"required": "Digite seu e-mail."})


class FormularioCriarConta(_FormatoDaConta, forms.Form):
    """Os quatro obrigatórios (§17.11.8). A unicidade é do serviço
    (`conta_tutor.criar_conta_tutor`) — aqui, só formato e a senha. Rótulos do quadro 2."""

    nome = _campo_nome("Seu nome")
    celular = _campo_celular()
    email = _campo_email()
    senha = forms.CharField(
        label="Senha", strip=False, max_length=128, error_messages={"required": "Crie uma senha."}
    )

    def clean(self):
        dados = super().clean()
        senha = dados.get("senha")
        if senha:
            try:
                conta_tutor.validar_senha(senha, nome=dados.get("nome", ""), email=dados.get("email", ""))
            except ValidationError as erro:
                self.add_error("senha", erro)
        return dados


class FormularioPedirLink(forms.Form):
    """*"Esqueci a senha"*: só e-mail, porque o link vai por e-mail. A resposta sai
    pelo FORMATO do que foi digitado, nunca pelo banco (§16.6, §17.11.19 item 27)."""

    email = forms.CharField(max_length=254, error_messages={"required": MENSAGEM_EMAIL_INVALIDO})

    def clean_email(self):
        texto = self.cleaned_data["email"].strip()
        if "@" not in texto and conta_tutor.eh_usuario_da_equipe(texto):
            raise ValidationError(MENSAGEM_EQUIPE_SEM_RECUPERACAO)
        email = conta_tutor.normalizar_email(texto)
        try:
            validate_email(email)
        except ValidationError:
            raise ValidationError(MENSAGEM_EMAIL_INVALIDO) from None
        return email


class FormularioSenhaNova(SetPasswordForm):
    """Um campo só, com *"mostrar"* (quadro 12) — sem digitar duas vezes."""

    new_password2 = None

    def clean_new_password1(self):
        senha = self.cleaned_data["new_password1"]
        validate_password(senha, self.user)
        return senha

    def clean_new_password2(self):  # o campo não existe; o Django ainda chama o `clean`
        return None

    def clean(self):
        return self.cleaned_data

    def save(self, commit=True):
        self.user.set_password(self.cleaned_data["new_password1"])
        if commit:
            self.user.save()
        return self.user


# ─── Minha conta (T-086, `docs/arch/telas.md` §17.11.8, `marca-identidade.md` §6.9) ───
#
# Só o formato. A senha atual e a unicidade são do serviço (`conta_tutor.trocar_*`),
# que confere a senha ANTES da unicidade.

MENSAGEM_DIGITE_A_SENHA_ATUAL = "Digite sua senha atual."
# Salvo em Minha conta: um dado, um endereço ou "Editar pet" (`pets.views`).
MENSAGEM_ALTERACOES_SALVAS = "Alterações salvas."
MENSAGEM_SENHA_ATUAL_INCORRETA = "Senha atual incorreta."


def _campo_senha_atual():
    return forms.CharField(
        label="Senha atual",
        strip=False,
        max_length=128,
        error_messages={"required": MENSAGEM_DIGITE_A_SENHA_ATUAL},
    )


class FormularioNome(_FormatoDaConta, forms.Form):
    nome = _campo_nome("Nome")


class FormularioCelular(_FormatoDaConta, forms.Form):
    celular = _campo_celular()
    senha_atual = _campo_senha_atual()


class FormularioEmail(_FormatoDaConta, forms.Form):
    email = _campo_email()
    senha_atual = _campo_senha_atual()


class FormularioTrocarSenha(forms.Form):
    """Senha atual + senha nova, um campo só, com *"mostrar"* (como o quadro 12). Os
    validadores do Django rodam no serviço, com o usuário (`conta_tutor.trocar_senha`)."""

    senha_atual = _campo_senha_atual()
    senha_nova = forms.CharField(
        label="Senha nova", strip=False, max_length=128, error_messages={"required": "Crie uma senha nova."}
    )


# ─── Excluir conta (T-042, `docs/arch/seguranca-lgpd.md` §16.4.1, `conta-tutor.html` 23–24) ───

MENSAGEM_SENHA_INCORRETA = "Senha incorreta."
MENSAGEM_DIGITE_A_SENHA = "Digite sua senha para confirmar."


class FormularioConfirmarSenha(forms.Form):
    """Só a senha de quem está na sessão, com *"mostrar"*, antes de uma ação sensível: a
    equipe ao gerar um link de senha (`agendamentos.views_backoffice`) e o tutor ao
    excluir a conta. Aqui só o formato; quem confere a senha é quem chama."""

    senha = forms.CharField(
        label="Digite sua senha para confirmar",
        strip=False,
        max_length=128,
        error_messages={"required": MENSAGEM_DIGITE_A_SENHA},
    )


class FormularioExcluirConta(FormularioConfirmarSenha):
    """Quem confere a senha é o serviço (`exclusao_de_conta`)."""
