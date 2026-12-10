"""A conta do tutor (T-014, `docs/arch/telas.md` §17.11.8, `docs/arch/seguranca-lgpd.md` §16.6).

- **Criar conta:** nome, celular com WhatsApp, e-mail e senha, os quatro obrigatórios.
- **Celular e e-mail únicos**, no serviço (a mensagem da tela) e no banco (a corrida):
  `perfil_cliente_telefone_unico` e `usuario_email_unico`.
- **Entrar** com celular, e-mail ou usuário da equipe (`contas.backends`): o servidor
  descobre qual é pelo formato do que foi digitado.

A21 (`docs/status.md` §12): o `IntegrityError` de unicidade nunca sobe — vira
`ContaJaExiste` com o NOME do campo, `from None`, sem o `DETAIL` do Postgres, que
traz o celular ou o e-mail.
"""

import re
import uuid

from django.contrib.auth import get_user_model
from django.contrib.auth.forms import PasswordResetForm
from django.contrib.auth.password_validation import validate_password
from django.core.validators import validate_email
from django.db import IntegrityError, transaction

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
    pass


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
        raise CelularInvalido(texto)
    if digitos[0] == "0" or digitos[1] == "0" or digitos[2] != "9":
        raise CelularInvalido(texto)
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


def _constraint(erro):
    diag = getattr(erro.__cause__, "diag", None)
    return getattr(diag, "constraint_name", None)


def _campo_da_violacao(erro):
    return CONSTRAINT_DO_CAMPO.get(_constraint(erro))

