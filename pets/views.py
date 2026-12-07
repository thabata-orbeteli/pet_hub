from decimal import Decimal, InvalidOperation
from urllib.parse import urlencode

from django.contrib import messages
from django.shortcuts import redirect, render
from django.urls import reverse
from django.views.decorators.http import require_GET, require_http_methods

from contas.acesso import exige_cliente
from contas.models import PerfilCliente

from .forms import MESES, FormularioPet
from .models import PELAGENS_POR_ESPECIE, Especie, Pelagem, Raca
from .services import criar_pet, faixa_vigente

EXEMPLOS_DE_PELAGEM = {
    Pelagem.CURTO: ("Curto", "rente ao corpo · Labrador, Pug, Beagle"),
    Pelagem.DUPLO: ("Duplo", "com subpelo, solta muito · Spitz, Husky, Golden"),
    Pelagem.LONGO: ("Longo", "cresce e embaraça · Shih Tzu, Maltês, Yorkshire"),
    Pelagem.ENCARACOLADO: ("Encaracolado", "cacheado · Poodle, Bichon, Maltipoo"),
    Pelagem.DURO: ("Duro", "áspero · Schnauzer, Westie, Fox Terrier"),
}
EXEMPLOS_DE_PELAGEM_GATO = {
    Pelagem.CURTO: ("Curto", "SRD, Siamês, Bengal"),
    Pelagem.LONGO: ("Longo", "Persa, Maine Coon, Ragdoll"),
}


def _numero(valor):
    """"8" · "4,5" — vírgula decimal e sem zero à direita, como o tutor escreve."""
    texto = f"{valor:f}".rstrip("0").rstrip(".") if "." in f"{valor:f}" else f"{valor:f}"
    return texto.replace(".", ",")


def descrever_porte(especie, peso_texto):
    """`"pequeno (5 a 10 kg)"` para o peso digitado, ou `None` se o peso não vale
    (vazio, texto, zero, fora de faixa). Só leitura: nada é gravado."""
    if especie not in Especie.values:
        return None
    try:
        peso = Decimal((peso_texto or "").strip().replace(",", ".")).quantize(Decimal("0.01"))
    except (InvalidOperation, ValueError):
        return None
    if not peso.is_finite() or peso <= 0 or peso >= 1000:
        return None
    faixa = faixa_vigente(especie, peso)
    if faixa is None:
        return None
    rotulo = faixa.get_porte_display().lower()
    if faixa.peso_max_kg is None:
        return f"{rotulo} (acima de {_numero(faixa.peso_min_kg)} kg)"
    if faixa.peso_min_kg == 0:
        return f"{rotulo} (até {_numero(faixa.peso_max_kg)} kg)"
    return f"{rotulo} ({_numero(faixa.peso_min_kg)} a {_numero(faixa.peso_max_kg)} kg)"


def _opcoes_de_pelagem(especie):
    exemplos = EXEMPLOS_DE_PELAGEM_GATO if especie == Especie.GATO else EXEMPLOS_DE_PELAGEM
    return [(p.value, *exemplos[p]) for p in PELAGENS_POR_ESPECIE[Especie(especie)]]


def _contexto(post=None, formulario=None):
    especie = (post.get("especie") if post else None) or ""
    peso = (post.get("peso_kg") if post else None) or ""
    return {
        "post": post or {},
        "form": formulario,
        "erros": formulario.erros if formulario else {},
        "racas": list(Raca.objects.filter(ativa=True).order_by("especie", "nome")),
        "meses": MESES,
        "especies": Especie.choices,
        "opcoes_sexo": [("MACHO", "Macho"), ("FEMEA", "Fêmea")],
        "opcoes_sim_nao": [("SIM", "Sim"), ("NAO", "Não")],
        "pelagens": {e: _opcoes_de_pelagem(e) for e in Especie.values},
        "porte": descrever_porte(especie, peso),
    }


@exige_cliente
@require_http_methods(["GET", "POST"])
def cadastro_pet(request):
    """Cadastro do pet (E3.5, `docs/arch/telas.md` §17.11.9) — uma página, três
    blocos. O botão fica sempre ativo; a validação é do servidor e devolve o que o
    tutor já preencheu. Salvo, volta à busca com o pet escolhido (preços já são para
    ele). O pet nasce do `PerfilCliente` logado — nunca de um id do formulário (§16.1)."""
    if request.method == "GET":
        return render(request, "pets/cadastro.html", _contexto())
    formulario = FormularioPet(request.POST)
    if not formulario.valido:
        return render(request, "pets/cadastro.html", _contexto(request.POST, formulario))
    perfil = PerfilCliente.objects.get(user=request.user)
    pet = criar_pet(cliente=perfil, **formulario.dados)
    messages.success(request, f"{pet.nome} cadastrado. Os preços já são para ele.")
    return redirect(f"{reverse('busca')}?{urlencode({'pet': pet.pk})}")


@exige_cliente
@require_GET
def porte_do_peso(request):
    """Fragmento HTMX: o porte calculado embaixo do peso, com a faixa."""
    porte = descrever_porte(request.GET.get("especie"), request.GET.get("peso_kg"))
    return render(request, "pets/_porte.html", {"porte": porte})
