"""As páginas legais e a tela de novo aceite — T-079 · `docs/arch/telas.md` §17.11.21 ·
`termos-e-privacidade.html` L1–L6 e A1–A8.

As páginas são públicas (o visitante lê antes de criar a conta). A tela de novo aceite é
de quem está logado e tem algo a aceitar; o operador nunca chega a ela com pendência
(`documentos_legais.pendencias`), e quem não tem nada a aceitar segue para onde ia.
"""

from urllib.parse import urlencode

from django.contrib.auth.decorators import login_required
from django.shortcuts import redirect, render
from django.urls import reverse
from django.utils.http import url_has_allowed_host_and_scheme
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_GET, require_http_methods

from nucleo.contato import contato_da_equipe
from nucleo.tempo import fuso_parede

from . import documentos_legais as legais

Tipo = legais.Tipo


def _seguro(request, url):
    if url and url_has_allowed_host_and_scheme(url, allowed_hosts={request.get_host()}, require_https=request.is_secure()):
        return url
    return ""


def _data(documento):
    """A "Versão de {data}" (§17.11.21 item 3): o dia em que a versão passou a valer."""
    return documento.vigente_desde.astimezone(fuso_parede()).date()


def com_proximo(nome, proximo):
    url = reverse(nome)
    return f"{url}?{urlencode({'next': proximo})}" if proximo else url


def _proximo(request):
    return _seguro(request, request.POST.get("next") or request.GET.get("next") or "")


def _pagina(request, tipo):
    versao = legais.versao_vigente(tipo)
    documento = legais.documento(versao)
    corpo = legais.renderizar(versao)
    return render(
        request,
        "legal/documento.html",
        {
            "titulo": legais.Tipo(tipo).label,
            "versao_de": _data(documento),
            "corpo": corpo,
            "sumario": legais.sumario(corpo),
            "voltar": _seguro(request, request.META.get("HTTP_REFERER", "")) or reverse("inicio"),
            "contato": contato_da_equipe(),
        },
    )


@require_GET
def termos_de_uso(request):
    return _pagina(request, Tipo.TERMOS_USO)


@require_GET
def termos_para_pet_shops(request):
    return _pagina(request, Tipo.TERMOS_PET_SHOP)


@require_GET
def politica_de_privacidade(request):
    return _pagina(request, Tipo.POLITICA_PRIVACIDADE)


# ─── Novo aceite (A1, A2, A5–A8) ───


def _titulo(tipos):
    """*"Atualizamos os termos de uso e a política de privacidade."* (A1) · *"…os termos e
    a política…"* (A5, os dois termos) · *"…a política de privacidade."* (A8)."""
    termos = [t for t in (Tipo.TERMOS_USO, Tipo.TERMOS_PET_SHOP) if t in tipos]
    partes = []
    if len(termos) == 2:
        partes.append("os termos")
    elif termos:
        partes.append(f"os {Tipo(termos[0]).label[0].lower()}{Tipo(termos[0]).label[1:]}")
    if Tipo.POLITICA_PRIVACIDADE in tipos:
        partes.append("a política de privacidade")
    return f"Atualizamos {' e '.join(partes)}."


def _documentos_da_tela(pendencias):
    """Um por documento, na ordem do mock (termos de uso, termos para pet shops, política),
    mesmo que o dono tenha duas empresas a aceitar o mesmo termo."""
    vistos = {}
    for pendencia in pendencias.lista:
        vistos.setdefault(pendencia.documento.pk, pendencia.documento)
    ordem = {Tipo.TERMOS_USO: 0, Tipo.TERMOS_PET_SHOP: 1, Tipo.POLITICA_PRIVACIDADE: 2}
    return sorted(vistos.values(), key=lambda d: ordem[d.tipo])


@never_cache
@login_required
@require_http_methods(["GET", "POST"])
def novo_aceite(request):
    """O botão é o aceite (item 4). Aceita só os documentos que a tela mostrou — se uma
    versão nova entrou entre o GET e o POST, a tela volta com ela."""
    proximo = _proximo(request)
    pendencias = legais.pendencias(request.user)
    if not pendencias:
        return redirect(proximo or "inicio")
    documentos = _documentos_da_tela(pendencias)
    if request.method == "POST":
        mostrados = set(request.POST.getlist("documento"))
        legais.aceitar(request.user, [p for p in pendencias.lista if str(p.documento.uuid) in mostrados])
        if legais.pendencias(request.user):
            return redirect(com_proximo("novo_aceite", proximo))
        return redirect(proximo or "inicio")
    tutor_travado = not pendencias.tutor_em_dia
    dono_travado = not pendencias.dono_em_dia
    return render(
        request,
        "legal/novo_aceite.html",
        {
            "titulo": _titulo({d.tipo for d in documentos}),
            "documentos": [
                {
                    "uuid": d.uuid,
                    "rotulo": Tipo(d.tipo).label,
                    "url": reverse(legais.URL_DO_TIPO[d.tipo]),
                    "versao_de": _data(d),
                }
                for d in documentos
            ],
            "next": proximo,
            "tutor": tutor_travado,
            "dono": dono_travado,
            "os_dois": tutor_travado and dono_travado,
            "pode_excluir": pendencias.tutor,
            "sem_faixa_de_aceite": True,
        },
    )
