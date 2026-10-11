from urllib.parse import urlencode

from django.contrib import messages
from django.http import Http404
from django.shortcuts import get_object_or_404, redirect, render
from django.utils.cache import patch_vary_headers
from django.views.decorators.http import require_GET, require_POST

from agendamentos.carrinho import (
    adicionar_pet,
    atualizar_pet,
    montar,
    normalizar_observacao,
    remover_pet,
    servicos_validos,
)
from agendamentos.services.busca import buscar_fornecedores
from catalogo.services import servicos_aplicaveis
from contas.acesso import exige_cliente
from contas.models import Endereco, PerfilCliente
from fornecedores.models import Fornecedor
from nucleo.parametros import parametro
from pets.models import Pet

MENSAGEM_SEM_ENDERECO = "Você ainda não tem endereço cadastrado. Fale com a equipe do Pet Hub."
MENSAGEM_SEM_REGIAO = "Ainda não atendemos esse endereço."


def _id_ou_404(valor):
    """Id na URL que não é número não é "sem filtro" — é URL errada."""
    try:
        return int(valor)
    except (TypeError, ValueError):
        raise Http404 from None


def _da_url(request, nome):
    """O valor do parâmetro, ou `None` se ausente ou vazio (o "Sem pet" do select)."""
    return request.GET.get(nome) or None


@exige_cliente
def busca(request):
    """Tela de busca (E3.5 C2, §17.2) — chama `buscar_fornecedores` como está.

    Endereço e pet são SEMPRE do tutor logado (§16.1): id de outro cliente na
    URL é 404, não "sem filtro". Os serviços vêm do catálogo da plataforma
    (`servicos_aplicaveis`), que é público — id fora dele é descartado em vez de
    quebrar a tela (trocar de pet não pode deixar um serviço bloqueado marcado).
    Sem região no endereço a busca nem roda: a plataforma não sabe, então não
    promete (§3.8.2)."""
    perfil = PerfilCliente.objects.get(user=request.user)
    enderecos = list(perfil.enderecos.order_by("-padrao", "criado_em", "id"))
    pets = list(perfil.pets.order_by("nome", "id"))

    endereco = None
    if (id_endereco := _da_url(request, "endereco")) is not None:
        endereco = get_object_or_404(Endereco, pk=_id_ou_404(id_endereco), cliente=perfil)
    elif enderecos:
        endereco = enderecos[0]

    pet = None
    if (id_pet := _da_url(request, "pet")) is not None:
        pet = get_object_or_404(Pet, pk=_id_ou_404(id_pet), cliente=perfil)

    catalogo, marcados = [], []
    if pet is not None:
        ids = {int(valor) for valor in request.GET.getlist("servico") if valor.isdigit()}
        catalogo = list(servicos_aplicaveis(pet.especie, pet.pelagem))
        marcados = [servico for servico in catalogo if servico.pk in ids]

    mensagem, resultados = None, None
    if endereco is None:
        mensagem = MENSAGEM_SEM_ENDERECO
    elif endereco.regiao is None:
        mensagem = MENSAGEM_SEM_REGIAO
    else:
        resultados = buscar_fornecedores(endereco.regiao, pet, marcados or None)

    consulta = [("endereco", endereco.pk)] if endereco else []
    if pet is not None:
        consulta.append(("pet", pet.pk))
        consulta += [("servico", servico.pk) for servico in marcados]

    contexto = {
        "enderecos": enderecos,
        "endereco": endereco,
        "pets": pets,
        "pet": pet,
        "servicos_catalogo": catalogo,
        "servicos_marcados": {servico.pk for servico in marcados},
        "mensagem": mensagem,
        "resultados": resultados,
        "consulta": urlencode(consulta),
    }

    # `HX-History-Restore-Request`: o "voltar" do navegador re-pede a URL com
    # `HX-Request` também, e o fragmento sozinho deixaria a página sem casca.
    parcial = request.headers.get("HX-Request") and not request.headers.get("HX-History-Restore-Request")
    if parcial:
        resposta = render(request, "busca/_resultados.html", {**contexto, "parcial": True})
    else:
        resposta = render(request, "busca/busca.html", contexto)
    # A mesma URL devolve página ou fragmento: sem isso um cache serviria um no lugar do outro.
    patch_vary_headers(resposta, ["HX-Request"])
    return resposta


def _fornecedor_ativo(pk):
    """Inativo e inexistente são a mesma coisa para o tutor: 404."""
    return get_object_or_404(Fornecedor, pk=pk, ativo=True)


def _perfil(request):
    return PerfilCliente.objects.get(user=request.user)


def _pet_do_tutor(perfil, valor):
    """Pet de outro tutor, id que não é número ou ausente: 404, nunca "sem pet" (§16.1)."""
    return get_object_or_404(Pet, pk=_id_ou_404(valor), cliente=perfil)


def _ids_numericos(valores):
    # `isdecimal`, não `isdigit`: "²" é dígito para `isdigit` e quebra o `int()`.
    return {int(valor) for valor in valores if valor.isdecimal()}


@exige_cliente
@require_GET
def carrinho(request, pk):
    """O carrinho (E3.5 C3, §17.2) — um bloco por pet, o preço de cada um vindo de
    `compor_atendimento`. Nenhuma função nova na camada de serviço (§17.3).

    Com query (`?pet=…&servico=…`, o link do card da busca) o pet entra no
    carrinho com os serviços que estavam marcados no filtro e a resposta é um
    REDIRECT para a URL limpa: sem ele, recarregar a página reaplicaria o filtro
    por cima do que o tutor já mudou. O `endereco` da busca não entra — quem
    escolhe onde é a C4."""
    fornecedor = _fornecedor_ativo(pk)
    perfil = _perfil(request)

    if request.GET:
        if (id_pet := _da_url(request, "pet")) is not None:
            pet = _pet_do_tutor(perfil, id_pet)
            marcados = servicos_validos(fornecedor, pet, _ids_numericos(request.GET.getlist("servico")))
            adicionar_pet(request.session, fornecedor, pet, marcados or None)  # sem serviço no link, mantém o que há
        return redirect("carrinho", pk=fornecedor.pk)

    contexto = {
        "fornecedor": fornecedor,
        "carrinho": montar(request.session, fornecedor, perfil),
        "limite": parametro("OBSERVACAO_MAX_CARACTERES"),
    }
    return render(request, "carrinho/carrinho.html", contexto)


@exige_cliente
@require_POST
def carrinho_adicionar_pet(request, pk):
    fornecedor = _fornecedor_ativo(pk)
    pet = _pet_do_tutor(_perfil(request), request.POST.get("pet"))
    adicionar_pet(request.session, fornecedor, pet)
    return redirect("carrinho", pk=fornecedor.pk)


@exige_cliente
@require_POST
def carrinho_pet(request, pk, pet_pk):
    """O formulário do bloco: serviços marcados e observação, juntos. Quem
    desmarca tudo manda sem `servico` — o formulário é o estado inteiro do pet.

    HTMX recebe só o preview (a caixa de texto fica fora do swap, para o que o
    tutor digita não se perder) e o rodapé por out-of-band; sem HTMX, volta ao
    carrinho. Observação acima do limite não é gravada e vira aviso no bloco."""
    fornecedor = _fornecedor_ativo(pk)
    perfil = _perfil(request)
    pet = get_object_or_404(Pet, pk=pet_pk, cliente=perfil)

    servicos = servicos_validos(fornecedor, pet, _ids_numericos(request.POST.getlist("servico")))
    observacao, aviso = None, None
    if "observacao" in request.POST:
        observacao = normalizar_observacao(request.POST["observacao"])
        limite = parametro("OBSERVACAO_MAX_CARACTERES")
        if len(observacao) > limite:
            observacao = None
            aviso = f"A observação passa de {limite} caracteres e não foi salva. Encurte o texto."
    if not atualizar_pet(request.session, fornecedor, pet, servicos, observacao):
        raise Http404

    if request.headers.get("HX-Request"):
        carrinho_atual = montar(request.session, fornecedor, perfil)
        bloco = next(bloco for bloco in carrinho_atual.blocos if bloco.pet.pk == pet.pk)
        contexto = {"fornecedor": fornecedor, "carrinho": carrinho_atual, "bloco": bloco, "aviso": aviso, "oob": True}
        resposta = render(request, "carrinho/_preview.html", contexto)
        patch_vary_headers(resposta, ["HX-Request"])
        return resposta

    if aviso:
        messages.error(request, f"{pet.nome}: {aviso}")
    return redirect("carrinho", pk=fornecedor.pk)


@exige_cliente
@require_POST
def carrinho_remover_pet(request, pk, pet_pk):
    fornecedor = _fornecedor_ativo(pk)
    pet = get_object_or_404(Pet, pk=pet_pk, cliente=_perfil(request))
    remover_pet(request.session, fornecedor, pet)
    return redirect("carrinho", pk=fornecedor.pk)


@exige_cliente
@require_GET
def escolher_horario(request, pk):
    """Placeholder da C4. Só abre com o carrinho pronto — todos os pets compondo."""
    fornecedor = _fornecedor_ativo(pk)
    if not montar(request.session, fornecedor, _perfil(request)).pronto:
        messages.warning(request, "Marque ao menos um serviço para cada pet antes de escolher o horário.")
        return redirect("carrinho", pk=fornecedor.pk)
    return render(request, "carrinho/horario.html", {"fornecedor": fornecedor})
