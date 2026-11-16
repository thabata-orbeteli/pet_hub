"""Acesso por papel nas telas (E3.5 C1, §17) — camada HTTP, não serviço.

Confere só se o usuário TEM o vínculo (Membro ou PerfilCliente). O isolamento
entre empresas e o que o OPERADOR vê continuam em `.para(membro)` e
`dados_da_empresa_para` (§16.1, §16.2) — quem consulta dado de fornecedor.
"""

import functools

from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied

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
