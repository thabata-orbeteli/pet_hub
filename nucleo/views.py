from django.conf import settings
from django.core.exceptions import PermissionDenied
from django.db import OperationalError, connection
from django.http import Http404, JsonResponse
from django.shortcuts import redirect, render

from contas.models import Membro, PerfilCliente
from nucleo.worker import worker_vivo
from regioes.services import cep_valido, normalizar_cep
from regioes.viacep import consultar_cep


class ErroControlado(Exception):
    """O 500 de propósito da conferência do G51 (T-005)."""


def health(request):
    """O banco sempre; o sinal de vida do worker só onde `PETHUB_WORKER_ATIVO`
    está ligada (`docs/arch/hospedagem.md` §13.5, T-021) — produção e
    demonstração, sem worker, seguem 200 só com o banco."""
    try:
        with connection.cursor() as cursor:
            cursor.execute("SELECT 1")
        sem_worker = settings.PETHUB_WORKER_ATIVO and not worker_vivo()
    except OperationalError:
        return JsonResponse({"status": "erro", "banco": "indisponivel"}, status=503)
    if sem_worker:
        return JsonResponse({"status": "erro", "worker": "sem_sinal_de_vida"}, status=503)
    return JsonResponse({"status": "ok"})


def inicio(request):
    """A porta de entrada. O visitante vai para a busca, que não pede conta
    (decisão de 14/11, T-056). Logado, é o despacho por papel (E3.5 C1). Membro
    vem primeiro: dono de pet shop que também é tutor cai no painel. Sem nenhum
    vínculo, a equipe do Pet Hub (`is_staff`) vai para o Admin; o resto recebe
    403 — a conta existe, mas não há tela para ela."""
    if not request.user.is_authenticated:
        return redirect("busca")
    if Membro.objects.filter(user=request.user).exists():
        return redirect("agenda_do_dia")
    if PerfilCliente.objects.filter(user=request.user).exists():
        return redirect("busca")
    if request.user.is_staff:
        return redirect("admin:index")
    raise PermissionDenied


def sem_acesso(request, exception=None):
    """O 403 do site (`handler403`). O `OPERADOR` que abre uma tela do dono vê o
    aviso N5 com o menu dele (T-075 · `painel-navegacao.html` N5 · §16.2) — sem
    número nenhum, e a resposta continua 403. Os demais, o `403.html` de sempre. Só
    apresentação: quem decide o 403 é cada view, antes de chegar aqui."""
    usuario = getattr(request, "user", None)
    # Só no painel (um 403 de outra área não vira "só do responsável"), e pelo mesmo
    # vínculo que o menu e as views usam: o primeiro, por cadastro.
    membro = None
    if usuario is not None and usuario.is_authenticated and request.path.startswith("/painel/"):
        membro = Membro.objects.filter(user=usuario).order_by("id").first()
    operador = membro is not None and membro.papel != Membro.Papel.DONO
    return render(request, "painel/sem_acesso.html" if operador else "403.html", status=403)


def erro_controlado(request):
    """T-005 — conferência do G51 num evento REAL do Sentry: o CEP digitado não
    pode chegar lá pelo corpo do POST, pelo breadcrumb do ViaCEP nem pela
    variável local. O POST passa pelos três caminhos — lê o `cep`, chama o
    ViaCEP de verdade e levanta — e a mensagem da exceção não leva o CEP.

    Só existe no ambiente de demonstração e só para superusuário. Fora disso é
    404 para todo mundo, inclusive anônimo, sem redirecionar ao login: o
    redirecionamento revelaria que a rota existe."""
    if settings.AMBIENTE != "demonstracao" or not request.user.is_superuser:
        raise Http404
    if request.method != "POST":
        return render(request, "nucleo/erro_controlado.html")

    cep = normalizar_cep(request.POST.get("cep", ""))
    if not cep_valido(cep):
        return render(request, "nucleo/erro_controlado.html", {"cep_invalido": True})
    consultar_cep(cep)
    raise ErroControlado("Erro controlado do G51.")
