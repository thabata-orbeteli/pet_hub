from urllib.parse import urlencode

from django.http import Http404
from django.shortcuts import get_object_or_404, render
from django.utils.cache import patch_vary_headers

from agendamentos.services.busca import buscar_fornecedores
from catalogo.services import servicos_aplicaveis
from contas.acesso import exige_cliente
from contas.models import Endereco, PerfilCliente
from fornecedores.models import Fornecedor
from pets.models import Pet

MENSAGEM_SEM_ENDERECO = "Você ainda não tem endereço cadastrado. Fale com a equipe do Pet Hub."
MENSAGEM_SEM_REGIAO = "Ainda não atendemos esse endereço."


def _id_ou_404(valor):
    """Id na URL que não é número não é "sem filtro" — é URL errada."""
    try:
        return int(valor)
    except ValueError:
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


@exige_cliente
def carrinho(request, pk):
    """Placeholder — o carrinho real entra na C3 (§17.2)."""
    fornecedor = get_object_or_404(Fornecedor, pk=pk, ativo=True)
    return render(request, "carrinho/carrinho.html", {"fornecedor": fornecedor})
