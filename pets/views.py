import uuid
from decimal import Decimal, InvalidOperation
from urllib.parse import urlencode

from django.contrib import messages
from django.http import Http404
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils.text import capfirst
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_GET, require_http_methods

from agendamentos.models import AtorTipo
from agendamentos.services.pet_que_faleceu import (
    FalecimentoInvalido,
    desfazer_falecimento,
    informar_falecimento,
    reservas_afetadas,
)
from contas.acesso import aceite_do_tutor, exige_cliente, perfil_do_tutor
from contas.forms import MENSAGEM_ALTERACOES_SALVAS
from nucleo.templatetags.apresentacao import com_artigo

from .forms import MESES, FormularioPet
from .models import PELAGENS_POR_ESPECIE, Especie, Pelagem, Pet, Raca
from .services import atualizar_pet, criar_pet, faixa_vigente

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


def _contexto(post=None, formulario=None, pet=None):
    """`pet` é o *"Editar pet"* (T-086): o mesmo formulário, com o título, o destino e
    o botão da edição."""
    especie = (post.get("especie") if post else None) or ""
    peso = (post.get("peso_kg") if post else None) or ""
    return {
        "pet": pet,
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
@aceite_do_tutor  # T-079: dado novo pede a política vigente (§17.11.21 item 7)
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
    perfil = perfil_do_tutor(request)
    pet = criar_pet(cliente=perfil, **formulario.dados)
    messages.success(request, f"{pet.nome} cadastrado. Os preços já são para ele.")
    return redirect(f"{reverse('busca')}?{urlencode({'pet': pet.uuid})}")


@exige_cliente
@require_GET
def porte_do_peso(request):
    """Fragmento HTMX: o porte calculado embaixo do peso, com a faixa."""
    porte = descrever_porte(request.GET.get("especie"), request.GET.get("peso_kg"))
    return render(request, "pets/_porte.html", {"porte": porte})


def _sim_nao(valor):
    return "SIM" if valor else "NAO"


def _respostas_do_pet(pet):
    """O pet gravado como o formulário o devolveria — o *"já preenchido"* do quadro 5."""
    return {
        "especie": pet.especie,
        "nome": pet.nome,
        "sexo": pet.sexo or "",
        "raca": str(pet.raca_id),
        "peso_kg": _numero(pet.peso_kg),
        "pelagem": pet.pelagem,
        "nascimento_mes": str(pet.data_nascimento.month),
        "nascimento_ano": str(pet.data_nascimento.year),
        "agressivo": _sim_nao(pet.agressivo),
        "necessidades_especiais": _sim_nao(pet.necessidades_especiais),
        "castrado": _sim_nao(pet.castrado),
        "acostumado_banho": _sim_nao(pet.acostumado_banho),
        "problema_saude": pet.problema_saude,
        "observacoes_permanentes": pet.observacoes_permanentes,
    }


@never_cache
@exige_cliente
@require_http_methods(["GET", "POST"])
def editar_pet(request, pet_uuid):
    """*"Editar pet"* (T-086, `conta-tutor.html` 5 e 16): o cadastro do pet já
    preenchido, com *"Salvar alterações"*. O pet sai do `uuid` da rota E do tutor
    logado — o de outro tutor é 404, nunca 403 (§16.1). Salvo, volta a Minha conta."""
    perfil = perfil_do_tutor(request)
    pet = get_object_or_404(Pet.objects.vivos().select_related("raca"), uuid=pet_uuid, cliente=perfil)
    if request.method == "GET":
        return render(request, "pets/cadastro.html", _contexto(_respostas_do_pet(pet), pet=pet))
    formulario = FormularioPet(request.POST)
    if not formulario.valido:
        return render(request, "pets/cadastro.html", _contexto(request.POST, formulario, pet=pet))
    atualizar_pet(pet, **formulario.dados)
    messages.success(request, MENSAGEM_ALTERACOES_SALVAS)
    return redirect(f"{reverse('minha_conta')}#pets")


# ─── Pet que faleceu (T-063, `conta-tutor.html` 16–21, `marca-identidade.md` §6.9) ───


def _reservas_na_tela(afetadas, escolhidos):
    """Cada reserva futura como a confirmação a mostra (quadros 18 e 19): o que é
    cancelado, quem continua (o taxi dog segue o último pet ativo, P6) e o que o pet
    shop devolve pelo Pix — recalculado a cada marca, porque a devolução muda."""
    return [
        {
            "afetada": afetada,
            "reserva": afetada.reserva,
            "fornecedor": afetada.reserva.fornecedor,
            "outros": [(a, a.uuid in escolhidos) for a in afetada.outros],
            "sozinho": not afetada.outros and not afetada.seguem and not afetada.atendidos,
            "atendidos": [a.pet for a in afetada.atendidos],
            "continuam": [a.pet for a in afetada.continuam(escolhidos)],
            "devolucao": afetada.devolucao_centavos(escolhidos),
        }
        for afetada in afetadas
    ]


def _escolhidos(request):
    """Os uuids marcados — texto malformado é descartado; o serviço recusa o uuid que
    não é de uma reserva do pet."""
    escolhidos = set()
    for valor in request.POST.getlist("cancelar_tambem"):
        try:
            escolhidos.add(uuid.UUID(valor))
        except ValueError:
            continue
    return frozenset(escolhidos)


def _tela_faleceu(request, pet, escolhidos, erro=None):
    afetadas = reservas_afetadas(pet)
    return render(
        request,
        "pets/faleceu.html",
        {"pet": pet, "reservas": _reservas_na_tela(afetadas, escolhidos), "erro": erro},
    )


@never_cache
@exige_cliente
@require_http_methods(["GET", "POST"])
def pet_faleceu(request, pet_uuid):
    """*"Informar que o {pet} faleceu"* (quadros 17 a 19): a confirmação com as reservas
    futuras do pet; numa reserva com outros pets, o tutor marca quais cancelar também
    (vêm desmarcados). A marca chega por HTMX e recalcula o quadro; *"Confirmar"* é o
    POST normal. O pet sai do `uuid` da rota E do tutor logado (§16.1); o que já está
    no Histórico é 404."""
    perfil = perfil_do_tutor(request)
    pet = get_object_or_404(Pet.objects.vivos(), uuid=pet_uuid, cliente=perfil)
    if request.method == "GET":
        return _tela_faleceu(request, pet, frozenset())
    escolhidos = _escolhidos(request)
    if request.headers.get("HX-Request"):
        return _tela_faleceu(request, pet, escolhidos)
    try:
        canceladas = informar_falecimento(
            pet, ator_user=request.user, ator_tipo=AtorTipo.CLIENTE, cancelar_tambem=escolhidos
        )
    except FalecimentoInvalido as erro:
        return _tela_faleceu(request, pet, escolhidos, erro=str(erro))
    messages.success(request, _resumo_do_falecimento(pet, len(canceladas)))
    return redirect(f"{reverse('minha_conta')}#historico")


def _resumo_do_falecimento(pet, canceladas):
    """*"O Thor foi para o histórico. 2 reservas canceladas."* (quadro 20)."""
    texto = f"{capfirst(com_artigo(pet))} foi para o histórico."
    if canceladas == 1:
        texto += " 1 reserva cancelada."
    elif canceladas > 1:
        texto += f" {canceladas} reservas canceladas."
    return texto


@never_cache
@exige_cliente
@require_http_methods(["GET", "POST"])
def pet_desfazer(request, pet_uuid):
    """*"Desfazer"* do Histórico (quadro 21): *"Trazer o {pet} de volta para Meus
    pets?"*. Volta com o mesmo cadastro; as reservas canceladas não voltam."""
    perfil = perfil_do_tutor(request)
    pet = get_object_or_404(Pet.objects.falecidos(), uuid=pet_uuid, cliente=perfil)
    if request.method == "GET":
        return render(request, "pets/desfazer.html", {"pet": pet})
    try:
        desfazer_falecimento(pet)
    except FalecimentoInvalido:
        raise Http404 from None
    return redirect(f"{reverse('minha_conta')}#pets")
