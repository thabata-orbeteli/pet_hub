"""A conta do tutor (T-014, `docs/arch/telas.md` §17.11.8, `docs/arch/seguranca-lgpd.md` §16.6).

- **Criar conta:** nome, celular com WhatsApp, e-mail e senha, os quatro obrigatórios.
- **Celular e e-mail únicos**, no serviço (a mensagem da tela) e no banco (a corrida):
  `perfil_cliente_telefone_unico` e `usuario_email_unico`.
- **Entrar** com celular, e-mail ou usuário da equipe (`contas.backends`): o servidor
  descobre qual é pelo formato do que foi digitado.
- **Trocar** nome, celular, e-mail e senha em Minha conta (T-086): os três últimos pedem
  a senha atual, conferida antes da unicidade.

A21 (`docs/status.md` §12): o `IntegrityError` de unicidade nunca sobe — vira
`ContaJaExiste` com o NOME do campo, `from None`, sem o `DETAIL` do Postgres, que
traz o celular ou o e-mail.
"""

import re
import uuid

from django.contrib.auth import get_user_model
from django.contrib.auth.forms import PasswordResetForm
from django.contrib.auth.tokens import default_token_generator
from django.contrib.auth.password_validation import (
    MinimumLengthValidator,
    get_default_password_validators,
    validate_password,
)
from django.core.exceptions import ValidationError
from django.core.validators import validate_email
from django.db import IntegrityError, transaction
from django.urls import reverse

from .models import Membro, PerfilCliente

# O nome das constraints é o que diz qual campo bateu na corrida (`contas/models.py`).
CONSTRAINT_DO_CAMPO = {
    "perfil_cliente_telefone_unico": "celular",
    "usuario_email_unico": "email",
}

# Pontuação que o tutor costuma digitar num celular: `(11) 91234-5678`, `+55 11 91234 5678`.
_PONTUACAO_DO_CELULAR = re.compile(r"[\s().+-]")
# Usuário da equipe: `{empresa}.{posto}` (`docs/arch/telas.md` §17.11.19 item 27) — sem `@`.
_USUARIO_DA_EQUIPE = re.compile(r"^[\w-]+(\.[\w-]+)+$")


class CelularInvalido(ValueError):
    """Mensagem fixa, nunca o número digitado: exceção que sobe vai ao Sentry (A21, §16.3)."""

    def __init__(self):
        super().__init__("celular fora do formato")


class ContaJaExiste(Exception):
    """Celular ou e-mail que já têm conta. `campo` é `"celular"` ou `"email"` —
    nunca o valor (A21)."""

    def __init__(self, campo):
        super().__init__(f"{campo} já tem conta")
        self.campo = campo


def normalizar_celular(texto):
    """`(11) 91234-5678` → `11912345678`: DDD + 9 + oito números, só dígitos — o
    formato que o `PerfilCliente.telefone` guarda e o filtro `telefone` lê. O `+55`
    do começo sai. Fixo (sem o 9) não é celular com WhatsApp e é recusado."""
    digitos = _PONTUACAO_DO_CELULAR.sub("", texto or "")
    if len(digitos) == 13 and digitos.startswith("55"):
        digitos = digitos[2:]
    if not (digitos.isascii() and digitos.isdigit()) or len(digitos) != 11:
        raise CelularInvalido
    if digitos[0] == "0" or digitos[1] == "0" or digitos[2] != "9":
        raise CelularInvalido
    return digitos


def normalizar_email(texto):
    """Sem espaço nas pontas e com o domínio em minúsculas — a unicidade do banco
    é sem diferença de maiúsculas (`Lower("email")`)."""
    return get_user_model().objects.normalize_email((texto or "").strip())


def tipo_do_identificador(texto):
    """O que foi digitado em *"Celular, e-mail ou usuário da equipe"*: `"email"`,
    `"celular"` ou `"usuario"`. Só pelo formato — nunca pelo banco, para a resposta
    não revelar quem tem conta (§16.6)."""
    texto = (texto or "").strip()
    if "@" in texto:
        return "email"
    try:
        normalizar_celular(texto)
    except CelularInvalido:
        return "usuario"
    return "celular"


def eh_usuario_da_equipe(texto):
    """`{empresa}.{posto}`: a recuperação responde *"Peça ao responsável pelo pet
    shop"* — pelo formato, exista ou não o login."""
    return bool(_USUARIO_DA_EQUIPE.match((texto or "").strip()))


def usuario_do_identificador(texto):
    """O `User` do celular, do e-mail ou do nome de usuário — `None` se nenhum.
    Celular e e-mail são únicos no banco; o nome de usuário também (o do Django)."""
    Usuario = get_user_model()
    texto = (texto or "").strip()
    tipo = tipo_do_identificador(texto)
    if tipo == "email":
        achados = list(Usuario.objects.filter(email__iexact=normalizar_email(texto))[:2])
        if len(achados) == 1:
            return achados[0]
    elif tipo == "celular":
        perfil = PerfilCliente.objects.select_related("user").filter(telefone=normalizar_celular(texto)).first()
        if perfil is not None:
            return perfil.user
    # O nome de usuário vale para todos: a equipe (`{empresa}.{posto}`), o Admin, e os
    # logins de demonstração, que têm o e-mail como nome de usuário.
    return Usuario.objects.filter(username=texto).first()


def campo_ja_cadastrado(celular, email):
    """`"celular"`, `"email"` ou `None`. O celular vem primeiro: é o canal inteiro
    das mensagens, e a tela do quadro 4 fala dele."""
    if PerfilCliente.objects.filter(telefone=celular).exists():
        return "celular"
    if get_user_model().objects.filter(email__iexact=email).exists():
        return "email"
    return None


def pode_recuperar_a_senha(usuario):
    """Fora da recuperação pública:
    - o `OPERADOR`: ele não recupera a senha sozinho, quem troca é o dono (§16.6,
      `docs/arch/telas.md` §17.11.19 item 27);
    - a equipe da plataforma (`is_staff`/`is_superuser`): a senha dela abre o Admin, que
      vê todas as empresas — troca por dentro (`changepassword` no terminal), nunca por
      um link que chega a uma caixa de e-mail (decisão de 10/12/2026, PR #121)."""
    if usuario.is_staff or usuario.is_superuser:
        return False
    return not Membro.objects.filter(user=usuario, papel=Membro.Papel.OPERADOR).exists()


def quem_recupera_a_senha(email):
    """As contas que recebem o link de *"Esqueci a senha"*: ativas, com senha
    utilizável e esse e-mail sem diferença de maiúsculas (`PasswordResetForm.get_users`;
    no máximo uma, pela constraint), e que podem recuperar a senha por aqui
    (`pode_recuperar_a_senha`). E-mail vazio não casa com ninguém — casaria com todo
    login sem e-mail."""
    if not email:
        return []
    return [usuario for usuario in PasswordResetForm().get_users(email) if pode_recuperar_a_senha(usuario)]


def caminho_da_senha_nova(usuario):
    """O caminho do link de *"Crie uma senha nova"* (quadro 12): o MESMO do e-mail de
    *"Esqueci a senha"* e do back-office da equipe (T-072), com o mesmo token do
    Django — vale `PASSWORD_RESET_TIMEOUT` e morre quando a senha muda. O `uuid`,
    nunca a PK (regra da T-081): o `uidb64` do Django é só a PK em base64."""
    return reverse(
        "senha_nova",
        kwargs={"uidb64": str(usuario.uuid), "token": default_token_generator.make_token(usuario)},
    )


def conta_para_link_da_equipe(texto):
    """A conta de tutor ou dono que a equipe procura pelo e-mail ou pelo celular, para
    gerar o link de senha nova e mandar pelo WhatsApp (T-072 — no teste o e-mail não
    chega a terceiros, G82) — ou `None`. As mesmas guardas do e-mail
    (`quem_recupera_a_senha`): conta ativa, com senha utilizável (a conta excluída
    não tem) e que pode recuperar a senha por aqui — nunca o `OPERADOR` (quem troca
    a senha dele é o dono) nem a equipe da plataforma (`pode_recuperar_a_senha`)."""
    usuario = usuario_do_identificador(texto)
    if usuario is None or not usuario.is_active or not usuario.has_usable_password():
        return None
    return usuario if pode_recuperar_a_senha(usuario) else None


def usuario_do_link(texto):
    """O `Usuario` do link de recuperação, pelo `uuid` — `None` se o texto não é um uuid,
    se ninguém tem esse uuid ou se a conta não pode recuperar a senha por aqui. `None`
    dá *"Este link não vale mais"*, a mesma saída do token vencido ou adulterado."""
    try:
        procurado = uuid.UUID(texto)
    except (TypeError, ValueError, AttributeError):
        return None
    usuario = get_user_model()._default_manager.filter(uuid=procurado).first()
    if usuario is None or not pode_recuperar_a_senha(usuario):
        return None
    return usuario


def validar_senha(senha, nome="", email=""):
    """Os validadores do Django (`AUTH_PASSWORD_VALIDATORS`), com nome e e-mail para
    o de semelhança. Levanta `ValidationError`."""
    Usuario = get_user_model()
    validate_password(senha, user=Usuario(first_name=nome, email=email))


def dica_da_senha():
    """*"Pelo menos {n} caracteres."* — o `n` do `MinimumLengthValidator` do
    `AUTH_PASSWORD_VALIDATORS`, para a dica nunca contradizer a regra (§4.12)."""
    for validador in get_default_password_validators():
        if isinstance(validador, MinimumLengthValidator):
            return f"Pelo menos {validador.min_length} caracteres."
    return ""


def separar_nome(nome):
    """`"Ana Souza Lima"` → `("Ana", "Souza Lima")`. O e-mail de recuperação usa só o
    primeiro nome (`marca-identidade.md` §6.9)."""
    partes = " ".join((nome or "").split()).split(" ", 1)
    return partes[0], (partes[1] if len(partes) > 1 else "")


def criar_conta_tutor(nome, celular, email, senha):
    """Cria o `User` e o `PerfilCliente` numa transação. `celular` e `email` chegam
    já normalizados (`normalizar_celular`, `normalizar_email`) e `senha` já validada.

    O nome de usuário do tutor é opaco (`tutor-{hex}`): ele entra por celular ou
    e-mail, e trocar o e-mail depois não pode bater num nome de usuário antigo. Sem
    ponto, para nunca parecer um login da equipe (`{empresa}.{posto}`).

    Levanta `ContaJaExiste(campo)` quando celular ou e-mail já têm conta — na
    conferência ou na corrida (a constraint do banco)."""
    validate_email(email)
    if campo := campo_ja_cadastrado(celular, email):
        raise ContaJaExiste(campo)
    primeiro, resto = separar_nome(nome)
    Usuario = get_user_model()
    try:
        with transaction.atomic():
            usuario = Usuario.objects.create_user(
                username=f"tutor-{uuid.uuid4().hex}",
                email=email,
                password=senha,
                first_name=primeiro[:150],
                last_name=resto[:150],
            )
            PerfilCliente.objects.create(user=usuario, telefone=celular)
    except IntegrityError as erro:
        campo = _campo_da_violacao(erro)
        if campo is None:
            # Outra violação: sobe SEM o texto do Postgres (A21) — o `DETAIL` traria
            # os valores da linha. A classe e a constraint bastam para investigar.
            raise IntegrityError(f"conta do tutor: violação em {_constraint(erro) or 'constraint desconhecida'}") from None
        raise ContaJaExiste(campo) from None
    return usuario


# ─── Trocar os dados em Minha conta (T-086, decisão de 10/12/2026) ───
#
# Trocar e-mail, celular ou senha pede a SENHA ATUAL, e ela é conferida ANTES da
# unicidade: sem a senha, a resposta nunca diz se o celular ou o e-mail tem conta
# (§16.6). O valor novo vale na hora; confirmar o e-mail novo por link é o G114.
# A regra mora aqui, e não no formulário, para valer em qualquer porta do TUTOR. O Admin
# é da equipe da plataforma e troca sem a senha do tutor, como já fazia — a unicidade lá
# é a das constraints do banco.


class SenhaAtualIncorreta(Exception):
    pass


def ja_e_de_outra_conta(campo, valor, usuario):
    """`campo` (`"celular"` ou `"email"`) já está noutra conta — a do próprio
    `usuario` não conta: salvar o mesmo valor passa."""
    if campo == "celular":
        return PerfilCliente.objects.filter(telefone=valor).exclude(user=usuario).exists()
    return get_user_model().objects.filter(email__iexact=valor).exclude(pk=usuario.pk).exists()


def _conferir_senha_atual(usuario, senha_atual):
    if not usuario.check_password(senha_atual or ""):
        raise SenhaAtualIncorreta


def _gravar_unico(gravar):
    """Grava numa transação própria; a corrida que a conferência não viu vira
    `ContaJaExiste(campo)` pela constraint — sem o `DETAIL` do Postgres (A21)."""
    try:
        with transaction.atomic():
            gravar()
    except IntegrityError as erro:
        achado = _campo_da_violacao(erro)
        if achado is None:
            raise IntegrityError(f"conta do tutor: violação em {_constraint(erro) or 'constraint desconhecida'}") from None
        raise ContaJaExiste(achado) from None


def trocar_nome(usuario, nome):
    primeiro, resto = separar_nome(nome)
    usuario.first_name, usuario.last_name = primeiro[:150], resto[:150]
    usuario.save(update_fields=["first_name", "last_name"])


def trocar_celular(usuario, senha_atual, celular):
    """Normaliza aqui também (`normalizar_celular`; levanta `CelularInvalido`): a
    porta do serviço grava só dígitos, venha de onde vier."""
    _conferir_senha_atual(usuario, senha_atual)
    celular = normalizar_celular(celular)
    if ja_e_de_outra_conta("celular", celular, usuario):
        raise ContaJaExiste("celular")
    perfil = PerfilCliente.objects.get(user=usuario)
    perfil.telefone = celular
    _gravar_unico(lambda: perfil.save(update_fields=["telefone", "atualizado_em"]))


def trocar_email(usuario, senha_atual, email):
    """Normaliza aqui também (`normalizar_email`; o formato inválido levanta
    `ValidationError`). O link de recuperação pedido antes deixa de valer: o token do
    Django leva o e-mail no hash."""
    _conferir_senha_atual(usuario, senha_atual)
    email = normalizar_email(email)
    try:
        validate_email(email)
    except ValidationError:
        # O do Django leva o e-mail em `params` — e a exceção que sobe vai ao Sentry (A21).
        raise ValidationError("e-mail fora do formato") from None
    if ja_e_de_outra_conta("email", email, usuario):
        raise ContaJaExiste("email")
    antigo = usuario.email
    usuario.email = email
    try:
        _gravar_unico(lambda: usuario.save(update_fields=["email"]))
    except ContaJaExiste:
        usuario.email = antigo
        raise


def trocar_senha(usuario, senha_atual, senha_nova):
    """Levanta `SenhaAtualIncorreta` ou o `ValidationError` dos validadores do Django.
    Quem chama mantém a própria sessão (`update_session_auth_hash`); as outras caem."""
    _conferir_senha_atual(usuario, senha_atual)
    validate_password(senha_nova, user=usuario)
    usuario.set_password(senha_nova)
    usuario.save(update_fields=["password"])


def _constraint(erro):
    diag = getattr(erro.__cause__, "diag", None)
    return getattr(diag, "constraint_name", None)


def _campo_da_violacao(erro):
    return CONSTRAINT_DO_CAMPO.get(_constraint(erro))

