"""Acesso por papel nas telas (E3.5 C1, §17) — camada HTTP, não serviço.

Confere só se o usuário TEM o vínculo (Membro ou PerfilCliente). O isolamento
entre empresas e o que o OPERADOR vê continuam em `.para(membro)` e
`dados_da_empresa_para` (§16.1, §16.2) — quem consulta dado de fornecedor.
"""

import functools
import uuid

from django.contrib.auth.decorators import login_required
from django.contrib.auth.models import Permission
from django.core.exceptions import PermissionDenied
from django.db.models import Q
from django.http import Http404

from fornecedores.models import Fornecedor

from .models import Membro, PerfilCliente


def _exige(vinculo):
    def decorador(view):
        @functools.wraps(view)
        @login_required
        def envolvida(request, *args, **kwargs):
            if not vinculo.objects.filter(user=request.user).exists():
                raise PermissionDenied
            return view(request, *args, **kwargs)

        return envolvida

    return decorador


exige_membro = _exige(Membro)
exige_cliente = _exige(PerfilCliente)


def perfil_do_tutor(request):
    """O `PerfilCliente` do tutor logado — nas views com `exige_cliente`, que já
    garantiu que ele existe. Nunca de um id da requisição (§16.1)."""
    return PerfilCliente.objects.select_related("user").get(user=request.user)


def exige_superusuario(view):
    """O Painel da equipe (`docs/arch/telas.md` §17.11.18, T-065) é só do
    superusuário — a equipe da plataforma. Tutor, dono e `OPERADOR` levam 403,
    mesmo com `is_staff`: o painel cruza todas as empresas, e é isso que o
    isolamento do §16.1 nunca deixa uma tela de fornecedor fazer."""

    @functools.wraps(view)
    @login_required
    def envolvida(request, *args, **kwargs):
        if not request.user.is_superuser:
            raise PermissionDenied
        return view(request, *args, **kwargs)

    return envolvida


PERMISSAO_CUSTOS_DA_PLATAFORMA = ("financeiro", "ver_custos_da_plataforma")


def ve_custos_da_plataforma(usuario):
    """A permissão "ver custos da plataforma" (`docs/arch/telas.md` §17.11.19 item 25),
    só da dona. **Dada à pessoa** — direto ou por grupo —, e não herdada do
    superusuário: toda a equipe do back-office é superusuário (`exige_superusuario`),
    e o `has_perm` do Django diria sim a todos. Fora do back-office, ninguém."""
    if not getattr(usuario, "is_authenticated", False) or not usuario.is_active or not usuario.is_superuser:
        return False
    app_label, codename = PERMISSAO_CUSTOS_DA_PLATAFORMA
    return (
        Permission.objects.filter(content_type__app_label=app_label, codename=codename)
        .filter(Q(user=usuario) | Q(group__user=usuario))
        .exists()
    )


def unidade_do_dono(request):
    """O dono e a unidade da tela do painel que é só dele (catálogo, vagas e
    horários). `?unidade=<uuid>` escolhe entre as unidades que o `Membro`
    alcança (`.para(membro)`, §16.1); ausente ou de fora, vale a primeira — o
    seletor de unidade é step 2 (`roadmap.md` §8.19). O `OPERADOR` leva 403: ele
    vê agenda, fila e taxi dog (§16.2). Nasceu no catálogo (T-019) e veio para
    cá quando a tela de vagas (T-023) precisou do mesmo."""
    membro = Membro.objects.select_related("empresa").filter(user=request.user).order_by("id").first()
    if membro is None or membro.papel != Membro.Papel.DONO:
        raise PermissionDenied
    unidades = Fornecedor.objects.para(membro).order_by("id")
    escolhida = request.GET.get("unidade") or request.POST.get("unidade") or ""
    try:
        fornecedor = unidades.filter(uuid=uuid.UUID(escolhida)).first() if escolhida else None
    except ValueError:
        fornecedor = None
    fornecedor = fornecedor or unidades.first()
    if fornecedor is None:
        raise Http404
    return fornecedor
