import logging

from django.conf import settings
from django.core.exceptions import PermissionDenied
from django.db import DatabaseError, OperationalError, connection
from django.http import Http404, HttpResponseServerError, JsonResponse
from django.shortcuts import redirect, render
from django.template import loader

from contas.models import Membro, PerfilCliente
from nucleo.contato import contato_da_equipe
from nucleo.marca import marca
from nucleo.worker import worker_vivo
from regioes.services import cep_valido, normalizar_cep
from regioes.viacep import consultar_cep


logger = logging.getLogger(__name__)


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


def _saida_da_404(usuario):
    """Para onde a 404 manda (§17.11.20 item 1), na mesma ordem do `inicio`: membro de
    pet shop (dono ou operador) → agenda do dia; tutor → busca; a equipe da plataforma
    (superusuário, quem entra no back-office) → back-office; visitante ou conta sem vínculo
    → busca. Banco fora: a 404 não vira 500 por causa do botão — vale a busca."""
    if usuario is None or not usuario.is_authenticated:
        return "busca"
    try:
        if Membro.objects.filter(user=usuario).exists():
            return "agenda"
        if PerfilCliente.objects.filter(user=usuario).exists():
            return "busca"
    except DatabaseError:
        logger.warning("404 sem banco: a saída caiu na busca.")
        return "busca"
    return "backoffice" if usuario.is_superuser else "busca"


def nao_encontrada(request, exception=None):
    """O 404 do site (`handler404`, T-077 · `erros.html` E1–E4). A `exception` não vai
    para a tela: nem a mensagem do `Http404`, nem o endereço digitado."""
    saida = _saida_da_404(getattr(request, "user", None))
    return render(request, "erros/404.html", {"saida": saida}, status=404)


# Último recurso, se nem o template da 500 renderizar: texto puro, sem marca (a marca é
# configuração e pode ser justamente o que quebrou), com a saída para a raiz.
PAGINA_500_MINIMA = (
    '<!DOCTYPE html><html lang="pt-br"><head><meta charset="UTF-8">'
    '<meta name="viewport" content="width=device-width, initial-scale=1.0">'
    "<title>Algo deu errado</title></head><body>"
    "<h1>Algo deu errado do nosso lado.</h1><p>Tente de novo em instantes.</p>"
    '<p><a href="/">Voltar ao início</a></p></body></html>'
)


def erro_do_servidor(request):
    """O 500 do site (`handler500`, T-077 · `erros.html` E5–E7 · §17.11.20 item 2).
    Estática: renderizada SEM `request` — nenhum context processor roda, então nada de
    usuário, sessão ou banco —, só com a marca e o contato da configuração. O erro em si
    já foi para o Sentry pelo `got_request_exception` do Django; a tela não mostra nada
    técnico. Se até o template falhar (o CSS sem entrada no manifesto, a marca mal
    configurada), sai a página mínima: a 500 nunca pode virar outro 500."""
    try:
        html = loader.render_to_string("erros/500.html", {"BRAND": marca(), "contato": contato_da_equipe()})
    except Exception:  # último recurso de propósito (ver a docstring)
        logger.exception("A página 500 não renderizou; saiu a página mínima.")
        html = PAGINA_500_MINIMA
    return HttpResponseServerError(html)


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
