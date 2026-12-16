"""URLconf de teste da T-077: as rotas do site mais duas que quebram de propósito, com os
mesmos `handler404`/`handler500` do `config.urls` — o Django pega os handlers do URLconf raiz."""

from django.http import Http404
from django.urls import path

from config.urls import handler403, handler404, handler500, urlpatterns as rotas_do_site

DETALHE_TECNICO = "SELECT detalhe_tecnico_que_nao_pode_vazar FROM tabela_interna"
MENSAGEM_DO_404 = "Reserva 1234 de outra empresa"


def explode(request):
    raise RuntimeError(DETALHE_TECNICO)


def nao_acha(request):
    raise Http404(MENSAGEM_DO_404)


urlpatterns = [
    path("teste/explode/", explode),
    path("teste/nao-acha/", nao_acha),
    *rotas_do_site,
]

__all__ = ["handler403", "handler404", "handler500", "urlpatterns"]
