"""Os logins da equipe do pet shop — `OPERADOR` (`docs/arch/telas.md` §17.11.19 item 27,
`docs/arch/seguranca-lgpd.md` §16.6 — T-076).

- Nome de usuário **`{empresa}.{posto}`**: o começo é da empresa, preenchido pelo
  sistema no primeiro login e fixo depois (`Empresa.prefixo_login`, único); o dono
  completa o resto. **Sem e-mail nem celular**, sem limite de quantidade.
  *(12/12/2026, Thábata: a orientação é **um login por pessoa**, para o histórico
  diferenciar quem fez o quê — o "posto" é o nome de quem usa.)*
- **O dono define e troca a senha**; o operador não recupera sozinho
  (`contas.conta_tutor.pode_recuperar_a_senha`).
- **Trocar a senha ou desativar encerra as sessões abertas daquele login**: a
  sessão do Django guarda o hash da senha (`get_session_auth_hash`), e trocar a senha
  invalida toda sessão que guardou o antigo; o login inativo não é aceito pelo
  `ModelBackend.get_user`. Desativar também inutiliza a senha — **reativar exige
  senha nova**, e a antiga nunca volta a valer.

Serviço sem HTTP (§4.1). A empresa é sempre a do login do dono, nunca um id da
requisição (§16.1): o login a mexer se acha pelo `uuid` DENTRO da empresa — o de
outra empresa é "não existe".
"""

import re
import unicodedata

from django.contrib.auth import get_user_model
from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError
from django.db import IntegrityError, transaction

from contas.models import Membro

from .cadastro import DadoRecusado
from .models import Empresa

MENSAGEM_POSTO = "Use de 2 a 30 letras, números ou hífen. Ex.: ana, balcao-2."
MENSAGEM_JA_EXISTE = "Já existe um login com esse nome na equipe."
MENSAGEM_SENHA = "Informe a senha."

# O começo do login: o nome do pet shop sem as palavras que todo pet shop tem
# ("Pet Shop Amigo Fiel" → `amigofiel`, "Bicho Feliz Móvel" → `bichofeliz`,
# `dados-do-pet-shop.html` 1, 2). Só se sobrar nada, o nome inteiro.
_PALAVRAS_GENERICAS = frozenset(
    {"pet", "pets", "shop", "petshop", "movel", "banho", "tosa", "e", "de", "da", "do", "das", "dos", "o", "a"}
)
TAMANHO_DO_PREFIXO = 20
_POSTO = re.compile(r"^[a-z0-9][a-z0-9-]{0,28}[a-z0-9]$")


class LoginNaoEncontrado(Exception):
    """O login não é desta empresa — a tela responde 404 (§16.1)."""


def _sem_acento(texto):
    return unicodedata.normalize("NFKD", texto).encode("ascii", "ignore").decode("ascii")


def sugerir_prefixo(nome):
    """`Pet Shop Amigo Fiel` → `amigofiel`. Só letras e números, até 20."""
    palavras = re.findall(r"[a-z0-9]+", _sem_acento(nome or "").lower())
    proprias = [p for p in palavras if p not in _PALAVRAS_GENERICAS] or palavras or ["equipe"]
    return "".join(proprias)[:TAMANHO_DO_PREFIXO]


def normalizar_posto(texto):
    """O que o dono digitou depois do ponto: minúsculo, sem acento, espaço vira
    hífen. `DadoRecusado` fora do formato."""
    posto = re.sub(r"\s+", "-", _sem_acento((texto or "").strip()).lower())
    if not _POSTO.match(posto):
        raise DadoRecusado({"posto": MENSAGEM_POSTO})
    return posto


def prefixo_da_empresa(empresa, fornecedor):
    """O `{empresa}` dos logins — fixado no primeiro login. Na colisão com outra
    empresa, um número no fim (`amigofiel2`). Trava a `Empresa`: dois "Criar login"
    ao mesmo tempo fixam o mesmo prefixo."""
    with transaction.atomic():
        atual = Empresa.objects.select_for_update().get(pk=empresa.pk)
        if atual.prefixo_login:
            return atual.prefixo_login
        base = sugerir_prefixo(fornecedor.nome)
        candidato, numero = base, 1
        Usuario = get_user_model()
        # Nem o prefixo de outra empresa, nem o começo de um login que já existe
        # (os do seed, os criados no Admin): o "já existe" da tela só fala desta.
        while (
            Empresa.objects.filter(prefixo_login=candidato).exclude(pk=atual.pk).exists()
            or Usuario.objects.filter(username__startswith=f"{candidato}.").exists()
        ):
            numero += 1
            sufixo = str(numero)
            candidato = f"{base[: TAMANHO_DO_PREFIXO - len(sufixo)]}{sufixo}"
        atual.prefixo_login = candidato
        # O UNIQUE parcial fecha a corrida com outra empresa no mesmo nome: o
        # segundo "Criar login" leva erro de campo (nunca 500) e passa ao tentar de novo.
        atual.save(update_fields=["prefixo_login", "atualizado_em"])
    empresa.prefixo_login = candidato
    return candidato


def _conferir_senha(senha, usuario, campo="senha"):
    if not senha:
        raise DadoRecusado({campo: MENSAGEM_SENHA})
    try:
        validate_password(senha, usuario)
    except ValidationError as erro:
        raise DadoRecusado({campo: " ".join(erro.messages)}) from erro


def logins(empresa, unidade=None):
    """Os `Membro` `OPERADOR` da empresa, com o usuário, na ordem do nome. Com
    `unidade` (o dono preso a uma unidade, §16.1), só os dela."""
    membros = Membro.objects.filter(empresa=empresa, papel=Membro.Papel.OPERADOR)
    if unidade is not None:
        membros = membros.filter(fornecedor=unidade)
    return membros.select_related("user").order_by("user__username")


def _so_login_da_equipe(usuario):
    """A conta é SÓ este login de equipe: sem outro vínculo (dono ou operador de
    outra empresa), sem conta de tutor, fora da equipe da plataforma. Trocar a senha
    ou desativar vale para a conta inteira — o dono de uma empresa nunca mexe no
    acesso de outra (§16.1) nem no Admin (§16.6)."""
    if usuario.is_staff or usuario.is_superuser:
        return False
    if Membro.objects.filter(user=usuario).count() != 1:
        return False
    return not hasattr(usuario, "perfil_cliente")


def _login(empresa, usuario_uuid, unidade=None):
    membro = logins(empresa, unidade).filter(user__uuid=usuario_uuid).first()
    if membro is None or not _so_login_da_equipe(membro.user):
        raise LoginNaoEncontrado(usuario_uuid)
    return membro.user


def criar_login(empresa, fornecedor, posto, senha):
    """Cria o login `{prefixo}.{posto}` com a senha que o dono definiu, preso à
    unidade (`Membro.fornecedor`). Sem e-mail nem celular."""
    posto = normalizar_posto(posto)
    Usuario = get_user_model()
    try:
        with transaction.atomic():
            prefixo = prefixo_da_empresa(empresa, fornecedor)
            usuario = Usuario(username=f"{prefixo}.{posto}")
            _conferir_senha(senha, usuario)
            if Usuario.objects.filter(username=usuario.username).exists():
                raise DadoRecusado({"posto": MENSAGEM_JA_EXISTE})
            usuario.set_password(senha)
            usuario.save()
            Membro.objects.create(user=usuario, empresa=empresa, fornecedor=fornecedor, papel=Membro.Papel.OPERADOR)
    except IntegrityError as erro:
        # Dois "Criar login" com o mesmo nome ao mesmo tempo: o UNIQUE do
        # `username` fecha (e o do prefixo, na corrida rara de duas empresas com o
        # mesmo nome: a mensagem pede outro nome, e tentar de novo passa). O prefixo
        # é desta empresa, então o "já existe" não revela nada de outra.
        raise DadoRecusado({"posto": MENSAGEM_JA_EXISTE}) from erro
    return usuario


@transaction.atomic
def trocar_senha(empresa, usuario_uuid, senha, unidade=None):
    """A senha nova encerra as sessões abertas do login (o hash muda)."""
    usuario = _login(empresa, usuario_uuid, unidade)
    usuario = get_user_model().objects.select_for_update().get(pk=usuario.pk)
    if not usuario.is_active:
        # Login desativado volta pelo "Reativar", que também pede senha nova.
        raise LoginNaoEncontrado(usuario_uuid)
    _conferir_senha(senha, usuario)
    usuario.set_password(senha)
    usuario.save(update_fields=["password"])
    return usuario


@transaction.atomic
def desativar(empresa, usuario_uuid, unidade=None):
    """Quem estiver usando sai na hora. A senha fica inutilizável: reativar pede
    outra. Idempotente."""
    usuario = _login(empresa, usuario_uuid, unidade)
    usuario = get_user_model().objects.select_for_update().get(pk=usuario.pk)
    usuario.is_active = False
    usuario.set_unusable_password()
    usuario.save(update_fields=["is_active", "password"])
    return usuario


@transaction.atomic
def reativar(empresa, usuario_uuid, senha, unidade=None):
    """Reativar exige senha nova (§17.11.19 item 27)."""
    usuario = _login(empresa, usuario_uuid, unidade)
    usuario = get_user_model().objects.select_for_update().get(pk=usuario.pk)
    _conferir_senha(senha, usuario)
    usuario.set_password(senha)
    usuario.is_active = True
    usuario.save(update_fields=["is_active", "password"])
    return usuario
