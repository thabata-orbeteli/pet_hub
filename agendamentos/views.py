import datetime
import logging
import uuid
from urllib.parse import urlencode

from django.contrib import messages
from django.db import transaction
from django.http import Http404, HttpResponse, HttpResponseBadRequest
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils.cache import patch_vary_headers
from django.views.decorators.http import require_GET, require_http_methods, require_POST

from agendamentos.carrinho import (
    acertar_pedido,
    adicionar_pet,
    atualizar_pet,
    descartar_escolha,
    escolha_fixo_guardada,
    escolha_guardada,
    esquecer_origem,
    guardar_endereco,
    guardar_escolha,
    guardar_escolha_fixo,
    guardar_taxi_dog,
    guardar_volta_dos_pets,
    ida_e_volta,
    montar,
    motivo_sem_taxi_dog,
    origem_guardada,
    remover_pet,
    servicos_validos,
)
from agendamentos.checkout import (
    MENSAGEM_HORARIO_OCUPADO,
    MENSAGEM_PRECO_MUDOU,
    PAGAMENTO_PIX,
    PAGAMENTOS_EM_BREVE,
    conferencia_da_reserva,
    e_o_mesmo_pedido,
    itens_da_reserva,
    pedidos_do_fixo,
    pedidos_do_movel,
    prazo_sem_custo,
    precos_dos_pets,
    previa,
)
from agendamentos.horario import (
    ARRANJOS_FIXO,
    dia_fixo,
    dias_do_prazo,
    escolha_vigente,
    escolha_vigente_fixo,
    grade,
    horario_da_parada,
    pedidos_do_carrinho,
    plano_escolhido,
    proximo_dia_com_vaga,
    servicos_do_bloco,
)
from agendamentos.models import BuscaNaoRealizada, ParadaMovel, Reserva, StatusAgendamento, VoltaDosPets
from agendamentos.regiao_da_busca import bairro_guardado, guardar_regiao, regiao_guardada
from agendamentos.services.agenda_do_dia import pix_no_prazo, prazo_do_pix
from agendamentos.services.avaliacao import SEM_AVALIACOES, acoes_dos_pets, pets_para_avaliar
from agendamentos.services.busca import Ordem, buscar_fornecedores, cobre_a_cidade, ordenar_resultados
from agendamentos.services.busca_nao_realizada import busca_encerrada
from agendamentos.services.cancelamento import cancelaveis, foi_consultada, ultimo_cancelamento
from agendamentos.services.minhas_reservas import CANCELADA, reserva_do_tutor, reservas_do_tutor
from agendamentos.services.pix_do_fornecedor import MOTIVO_FALTA_DE_PAGAMENTO
from agendamentos.services.remarcar_pelo_tutor import situacao as situacao_da_remarcacao
from agendamentos.services.reserva import (
    HorarioIndisponivel,
    HorarioOcupado,
    PetJaAgendado,
    ReservaInvalida,
    cabe_na_vaga,
    criar_reserva,
    mensagem_movel_fora_da_area,
)
from catalogo.services import servicos_aplicaveis, servicos_oferecidos
from contas import limites
from contas.acesso import aceite_do_tutor, exige_cliente
from contas.models import Endereco, PerfilCliente
from contas.views import endereco_ou_404, formulario_de_endereco
from fornecedores.models import Fornecedor
from fornecedores.services import area_de_taxi_dog, area_do_movel, area_toca_a_cidade, movel_cobre
from nucleo.marca import marca
from nucleo.parametros import parametro
from nucleo.tempo import fuso_parede
from nucleo.texto import normalizar_quebras
from pets.models import Pet
from regioes.cep import Motivo, preencher_por_cep
from regioes.distancia import centroide
from regioes.models import Regiao
from regioes.services import (
    cep_valido,
    cidade_ativa_por_uuid,
    cidade_da_busca,
    cidades_atendidas,
    normalizar_cep,
    resolver_cidade_por_cep,
)

logger = logging.getLogger(__name__)

# `{de}` e `{por}` levam a marca com a concordância (`nucleo/marca.py`): formatar no uso.
MENSAGEM_SEM_ENDERECO = "Você ainda não tem endereço cadastrado. Fale com a equipe {de}."
MENSAGEM_SEM_REGIAO = "Ainda não atendemos esse endereço."
MENSAGEM_CEP_INVALIDO = "Digite um CEP com 8 números."
MENSAGEM_CEP_NAO_ENCONTRADO = "Não encontramos esse CEP. Confira os números."
MENSAGEM_FORA_DA_AREA = "Ainda não atendemos aqui."
MENSAGEM_CIDADE_INDISPONIVEL = "Essa cidade não está disponível. Escolha uma da lista."
MENSAGEM_HORARIO_PERDIDO = "Esse horário não está mais disponível — escolha outro."
MENSAGEM_ESCOLHA_PERDIDA = "O horário escolhido não está mais disponível."

# As opções do filtro de tipo da busca (§3.8.6), na ordem da tela. Os nomes são
# sempre "Pet Shop" e "Pet Móvel", nunca "loja" nem o rótulo do enum
# (`marca-identidade.md` §6.6). "Oferece taxi dog" não é um `Fornecedor.tipo`: filtra
# quem `oferece_taxi_dog`, mesmo sem cobrir o endereço (§3.8.6, T-012). O rótulo e a
# ordem são os dos documentos.
FILTRO_TAXI_DOG = "TAXI_DOG"
TIPOS_DO_FILTRO = (
    ("", "Todos"),
    (Fornecedor.Tipo.FIXO.value, "Pet Shop"),
    (Fornecedor.Tipo.MOVEL.value, "Pet Móvel"),
    (FILTRO_TAXI_DOG, "Oferece taxi dog"),
)

# "Ordenar por" desativado diz por quê (§3.8.6, `marca-identidade.md` §6; T-039). A
# Distância precisa do centroide do bairro de onde a conta parte; o Preço, do pet e dos
# serviços. Os dois motivos sem bairro são da decisão de 14/12/2026: digitar o CEP não
# ajuda quem tem endereço salvo, que vale primeiro.
MOTIVO_DISTANCIA_SEM_BAIRRO = "Digite o CEP para ordenar por distância."
MOTIVO_DISTANCIA_ENDERECO_SEM_BAIRRO = "Sem o bairro do endereço, não dá para ordenar por distância."
MOTIVO_DISTANCIA_BAIRRO_SEM_CENTROIDE = "Ainda não sabemos a distância a partir de {bairro}."
MOTIVO_PRECO_VISITANTE = "O preço aparece quando você entra e escolhe o pet: ele depende do peso e da pelagem."
MOTIVO_PRECO_SEM_PET_CADASTRADO = "Cadastre o pet para ordenar por preço."
MOTIVO_PRECO_SEM_PET = "Escolha o pet e os serviços para ordenar por preço."
MOTIVO_PRECO_SEM_SERVICO = "Escolha os serviços para ordenar por preço."


def _uuid_ou_404(valor):
    """O `uuid` público de pet, endereço ou parada que veio na URL ou no formulário
    (§4.2, T-081: a PK sequencial não sai no HTML). Valor que não é uuid — a PK
    antiga incluída — não é "sem filtro": é URL errada, 404."""
    try:
        return uuid.UUID(str(valor))
    except (TypeError, ValueError, AttributeError):
        raise Http404 from None


def _da_url(request, nome):
    """O valor do parâmetro, ou `None` se ausente ou vazio (o "Sem pet" do select)."""
    return request.GET.get(nome) or None


def _motivo_sem_distancia(regiao_do_endereco):
    """Por que não há de onde medir o km (§3.8.6) — ou `None`, quando há."""
    if centroide(regiao_do_endereco) is not None:
        return None
    if regiao_do_endereco is None:
        return MOTIVO_DISTANCIA_SEM_BAIRRO
    if regiao_do_endereco.tipo != Regiao.Tipo.BAIRRO:
        return MOTIVO_DISTANCIA_ENDERECO_SEM_BAIRRO
    return MOTIVO_DISTANCIA_BAIRRO_SEM_CENTROIDE.format(bairro=regiao_do_endereco.nome)


def _motivo_sem_preco(perfil, pets, pet, marcados):
    """Por que não há preço para ordenar (§3.8.7: só com pet E serviços) — ou `None`."""
    if pet is not None and marcados:
        return None
    if perfil is None:
        return MOTIVO_PRECO_VISITANTE
    if not pets:
        return MOTIVO_PRECO_SEM_PET_CADASTRADO
    if pet is None:
        return MOTIVO_PRECO_SEM_PET
    return MOTIVO_PRECO_SEM_SERVICO


def _ordem_da_busca(pedida, motivo_distancia, motivo_preco):
    """`(opções, escolhida)` do *"Ordenar por"* (§3.8.6, T-039).

    As opções são `(valor, rótulo, motivo)`, na ordem da tela; `motivo` é `None` na
    disponível e, na desativada, o texto que a tela liga só a ela. O padrão é
    Distância quando há de onde medir, e Nota quando não há (o visitante só com a
    cidade, `busca.html` 14). Uma ordem pedida que não está disponível — ou que nem
    existe — é ignorada e vale o padrão: nunca erro, nunca uma lista numa ordem que a
    tela diz não oferecer (como o `?tipo=`)."""
    motivos = {Ordem.DISTANCIA: motivo_distancia, Ordem.PRECO: motivo_preco, Ordem.NOTA: None}
    disponiveis = [ordem for ordem in Ordem if motivos[ordem] is None]
    if pedida in disponiveis:
        escolhida = Ordem(pedida)
    else:
        escolhida = Ordem.DISTANCIA if Ordem.DISTANCIA in disponiveis else Ordem.NOTA
    return [(ordem.value, ordem.label, motivos[ordem]) for ordem in Ordem], escolhida


@aceite_do_tutor
def busca(request):
    """Tela de busca (E3.5 C2, §17.2) — PÚBLICA desde 14/11/2026 (§3.8.7): o
    visitante busca pet shops sem conta; pet e login só são exigidos no
    agendamento (o carrinho e o que vem depois continuam em `exige_cliente`).

    A região vem, nesta ordem, de: (1) o `?endereco=` do tutor logado; (2) a
    sessão — onde a escolha por botão ou por CEP fica, e pode ser trocada a
    qualquer momento; (3) o endereço padrão do tutor, como conveniência para quem
    já tem cadastro. ⚠️ **GET não grava no banco, exceto o registro de demanda
    (`BuscaSemResultado`, uma por visitante + região + dia — T-057); pode guardar
    a seleção (pet, endereço) na sessão.** A escolha da região, porém, só quem a
    grava é `escolher_regiao`, por POST: um GET que a trocasse seria seguido por
    robô e embutível numa página de terceiros. O CEP também nunca passa por aqui: entra no corpo de um
    POST (§16.3).

    O filtro de pet é só de quem está logado como tutor: pet e endereço de outro
    tutor são 404, não "sem filtro" (§16.1); para o visitante o parâmetro é
    ignorado. Os serviços vêm do catálogo da plataforma (`servicos_aplicaveis`),
    que é público — id fora dele é descartado em vez de quebrar a tela. Sem região
    a busca nem roda: a plataforma não sabe, então não promete (§3.8.2)."""
    perfil = PerfilCliente.objects.filter(user=request.user).first() if request.user.is_authenticated else None
    enderecos = (
        list(perfil.enderecos.select_related("regiao__pai").order_by("-padrao", "criado_em", "id")) if perfil else []
    )
    pets = list(perfil.pets.vivos().order_by("nome", "id")) if perfil else []

    endereco = None
    if perfil is not None and (id_endereco := _da_url(request, "endereco")) is not None:
        endereco = _endereco_do_tutor(perfil, id_endereco)

    pet = None
    if perfil is not None and (id_pet := _da_url(request, "pet")) is not None:
        pet = _pet_do_tutor(perfil, id_pet)

    catalogo, marcados = [], []
    if pet is not None:
        ids = _ids_numericos(request.GET.getlist("servico"))
        catalogo = list(servicos_aplicaveis(pet.especie, pet.pelagem))
        marcados = [servico for servico in catalogo if servico.pk in ids]

    mensagem = None
    if endereco is not None:
        regiao = cidade_da_busca(endereco.regiao)
        if regiao is None:
            mensagem = MENSAGEM_SEM_REGIAO
    else:
        regiao = regiao_guardada(request.session)
        if regiao is None and enderecos:
            regiao = cidade_da_busca(enderecos[0].regiao)

    # O endereço que vai para o carrinho (o móvel precisa de um, §3.6.10) tem de
    # ser da região buscada — senão o link leva um endereço de outra cidade.
    if regiao is None:
        endereco = None
    elif perfil is not None and endereco is None:
        endereco = next((e for e in enderecos if cidade_da_busca(e.regiao) == regiao), None)

    # Sem endereço, o bairro que o CEP da busca resolveu (T-084) faz o papel do
    # bairro do endereço: o Pet Móvel e o taxi dog o conferem pela mesma regra.
    # O endereço salvo na cidade, quando existe, continua valendo — é ele que vai
    # ao carrinho.
    regiao_do_endereco = None
    if endereco is not None:
        regiao_do_endereco = endereco.regiao
    elif regiao is not None:
        regiao_do_endereco = bairro_guardado(request.session, regiao)

    resultados = (
        buscar_fornecedores(
            regiao,
            pet,
            marcados or None,
            regiao_do_endereco=regiao_do_endereco,
            sessao=request.session,
        )
        if regiao is not None
        else None
    )

    # Filtro de tipo (§3.8.6): só aparece com 2+ tipos na lista de "Todos" desta
    # busca, e só filtra por um tipo que está nela. Valor inválido, ou de um
    # filtro que nem aparece, é ignorado — nunca uma lista vazia sem saída.
    # "Oferece taxi dog" conta como mais um tipo quando alguém da lista oferece.
    tipos = {r.tipo for r in resultados or []}
    if any(r.oferece_taxi_dog for r in resultados or []):
        tipos.add(FILTRO_TAXI_DOG)
    mostrar_filtro_tipo = len(tipos) >= 2
    tipo = request.GET.get("tipo")
    if mostrar_filtro_tipo and tipo in tipos:
        if tipo == FILTRO_TAXI_DOG:
            resultados = [r for r in resultados if r.oferece_taxi_dog]
        else:
            resultados = [r for r in resultados if r.tipo == tipo]
    else:
        tipo = None

    # "Ordenar por" (§3.8.6, T-039), depois do filtro de tipo: com "Oferece taxi dog",
    # o preço soma a taxa de quem busca no bairro (decisão de 14/12/2026).
    ordens, ordem = _ordem_da_busca(
        request.GET.get("ordem"),
        _motivo_sem_distancia(regiao_do_endereco),
        _motivo_sem_preco(perfil, pets, pet, marcados),
    )
    if resultados:
        resultados = ordenar_resultados(resultados, ordem, com_taxi_dog=tipo == FILTRO_TAXI_DOG)

    # "Distância a partir de" (`busca-tablet-desktop.html` B1): o endereço de onde a
    # conta parte, e a troca entre os endereços do tutor NESTA cidade — trocar de
    # cidade é pelos botões de cima. O visitante com o bairro do CEP só vê o bairro.
    enderecos_da_cidade = [e for e in enderecos if regiao is not None and cidade_da_busca(e.regiao) == regiao]

    consulta = [("endereco", endereco.uuid)] if endereco else []
    if pet is not None:
        consulta.append(("pet", pet.uuid))
        consulta += [("servico", servico.pk) for servico in marcados]

    contexto = {
        "perfil": perfil,
        "cidades": list(cidades_atendidas()),
        "regiao": regiao,
        "sem_regiao": regiao is None and mensagem is None,
        "pets": pets,
        "pet": pet,
        "servicos_catalogo": catalogo,
        "servicos_marcados": {servico.pk for servico in marcados},
        "mensagem": mensagem,
        "resultados": resultados,
        "mostrar_filtro_tipo": mostrar_filtro_tipo,
        "tipo_escolhido": tipo or "",
        "tipos_do_filtro": [(v, r) for v, r in TIPOS_DO_FILTRO if not v or v in tipos],
        "ordens": ordens,
        "ordem_escolhida": ordem.value,
        "ha_ordem_desativada": any(motivo for _, _, motivo in ordens),
        "sem_avaliacoes": SEM_AVALIACOES,
        "endereco": endereco,
        "enderecos_da_cidade": enderecos_da_cidade,
        "bairro_da_busca": regiao_do_endereco if endereco is None else None,
        # O aviso da ODbL vai junto do número que vem do OpenStreetMap (14/12/2026).
        "mostrar_aviso_osm": any(r.distancia_km is not None for r in resultados or []),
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


@require_POST
@aceite_do_tutor
def escolher_regiao(request):
    """Escolhe a região da busca (§3.8.7) — a ÚNICA porta que grava a escolha, e
    só por POST: um botão de cidade (`cidade`, o uuid público, §4.2) ou o CEP
    digitado (`cep`). Os dois vão no CORPO — o CEP nunca na URL, que o log de
    acesso do Render grava — e daqui o CEP não sai para lugar nenhum: nem
    sessão, nem mensagem, nem log, nem `BuscaSemResultado`. Só o id da região
    curada fica (`regiao_da_busca`).

    **A nossa faixa (`RegiaoFaixaCep`) decide primeiro** — CEP é chave, nunca
    régua de região (§3.8.1) — e só o CEP que ela cobre vai ao ViaCEP, para
    confirmar que existe. CEP que não atendemos nem sai para o terceiro: menos
    dado de visitante fora do servidor (§16) e menos chamada externa por POST
    anônimo (G52). Com o ViaCEP fora do ar a faixa decide sozinha, e a falha
    vira `logger.error` — evento no Sentry, não degradação em silêncio (§4.23) —
    SEM o CEP. A consulta passa pelo teto GLOBAL de consultas (`regioes.cep`, G106
    (2)): passar dele é como o ViaCEP fora do ar. Sem região curada não há o que
    gravar em `BuscaSemResultado` (a FK é NOT NULL).

    Com o CEP, a sessão guarda também o id do **bairro** que o ViaCEP resolveu
    (T-084) — o mesmo casamento do endereço do tutor (`regioes.cep.preencher_por_cep`).
    Bairro não reconhecido ou ViaCEP fora do ar: só a cidade, e um bairro de escolha
    anterior sai. O botão de cidade também o apaga."""
    if (valor := request.POST.get("cidade")) is not None:
        regiao = cidade_ativa_por_uuid(valor)
        if regiao is None:
            messages.info(request, MENSAGEM_CIDADE_INDISPONIVEL)
        else:
            guardar_regiao(request.session, regiao)
        return redirect("busca")

    # O limite é só da busca por CEP (T-041, G52): a que pode sair para o ViaCEP. Os
    # botões das cidades, acima, continuam funcionando. Conta todo CEP, válido ou não.
    if (minutos := limites.contar_tentativa(limites.Rota.BUSCA_CEP, ip=limites.ip_do_cliente(request))) is not None:
        messages.error(request, limites.mensagem(minutos))
        resposta = busca(request)
        resposta.status_code = 429
        return resposta

    cep = normalizar_cep(request.POST.get("cep", ""))
    if not cep_valido(cep):
        messages.error(request, MENSAGEM_CEP_INVALIDO)
        return redirect("busca")

    regiao = resolver_cidade_por_cep(cep)
    if regiao is None:
        messages.info(request, MENSAGEM_FORA_DA_AREA)
        return redirect("busca")

    # O serviço de CEP de `regioes` (T-062) — o mesmo do endereço do tutor: a faixa,
    # o ViaCEP atrás do teto global (G106) e o casamento do bairro. Fora do ar ou
    # teto: ele já foi ao logger, sem o CEP, e devolve só a cidade.
    preenchimento = preencher_por_cep(cep)
    if preenchimento.motivo is Motivo.INEXISTENTE:
        messages.error(request, MENSAGEM_CEP_NAO_ENCONTRADO)
        return redirect("busca")

    guardar_regiao(request.session, regiao, _bairro_da_busca(preenchimento, regiao))
    return redirect("busca")


def _bairro_da_busca(preenchimento, cidade):
    """O bairro que o CEP resolveu (T-084), ou `None` — bairro não reconhecido,
    ViaCEP fora do ar sem faixa de bairro, ou cidade divergente: a busca segue só
    com a cidade. Só um `BAIRRO` ativo da cidade da busca serve."""
    regiao = preenchimento.regiao
    if preenchimento.motivo is not Motivo.RECONHECIDO or regiao is None:
        return None
    if regiao.tipo != Regiao.Tipo.BAIRRO or not regiao.ativa or regiao.pai_id != cidade.pk:
        return None
    return regiao


def _fornecedor_aprovado(fornecedor_uuid):
    """Pelo `uuid` público, nunca pela PK sequencial (§4.2) — o conversor da rota
    já recusa o que não é uuid. Inativo e inexistente são a mesma coisa para o
    tutor: 404. Só `APROVADO` (§17.11.19 A6, T-069): em análise, recusado ou
    pausado é o mesmo 404 — pausado não recebe reserva nova (D18)."""
    return get_object_or_404(Fornecedor, uuid=fornecedor_uuid, status=Fornecedor.Status.APROVADO)


def _perfil(request):
    return PerfilCliente.objects.get(user=request.user)


def _pet_do_tutor(perfil, valor):
    """O pet pelo `uuid` (T-081). Pet de outro tutor, valor que não é uuid ou ausente:
    404, nunca "sem pet" (§16.1). O pet que faleceu (T-063) também: ele não aparece
    para agendar."""
    return get_object_or_404(Pet.objects.vivos(), uuid=_uuid_ou_404(valor), cliente=perfil)


def _endereco_do_tutor(perfil, valor):
    """O endereço pelo `uuid` (T-081). De outro tutor, valor que não é uuid ou
    ausente: 404 (§16.1)."""
    return get_object_or_404(Endereco, uuid=_uuid_ou_404(valor), cliente=perfil)


# O maior id do `BigAutoField` é 2⁶³ − 1, de 19 dígitos. O teto de tamanho barra o texto
# gigante antes do `int()`; o teto de valor barra os 19 dígitos acima de 2⁶³ − 1, que
# virariam 500 ao serem passados a uma consulta do banco.
DIGITOS_MAXIMOS_DO_ID = 19
ID_MAXIMO = 2**63 - 1


def _ids_numericos(valores):
    """Os ids da query ou do formulário que são número; o resto é descartado, nunca
    500 (T-053). Só dígito ASCII: "²" passa no `isdigit` e quebra o `int()`; "٣" e
    "３" passam no `isdecimal` e o `int()` os converte num id que ninguém escreveu.
    E com limite de tamanho (acima de 4.300 dígitos o `int()` levanta `ValueError`) e de
    valor (acima de 2⁶³ − 1 nenhum id existe)."""
    return {
        int(valor)
        for valor in valores
        if valor.isascii()
        and valor.isdecimal()
        and len(valor) <= DIGITOS_MAXIMOS_DO_ID
        and int(valor) <= ID_MAXIMO
    }


def _montar_e_avisar(request, fornecedor, perfil):
    """`montar` para uma página cheia — carrinho, grade ou confirmar, a primeira em que
    o tutor cair: o pedido da sessão que deixou de valer sai dela com aviso (T-087,
    G103 (c), §4.23). O `Carrinho` devolvido continua dizendo o que mudou (`aviso_do_pedido`): o
    `confirmar` não cria reserva em cima do que o tutor não viu."""
    carrinho_atual = montar(request.session, fornecedor, perfil)
    if (aviso := acertar_pedido(request.session, fornecedor, carrinho_atual)) is not None:
        messages.warning(request, aviso)
    return carrinho_atual


@exige_cliente
@require_GET
@aceite_do_tutor
def carrinho(request, fornecedor_uuid):
    """O carrinho (E3.5 C3, §17.2) — um bloco por pet, o preço de cada um vindo de
    `compor_atendimento`. Nenhuma função nova na camada de serviço (§17.3).

    Com query (`?pet=…&servico=…`, o link do card da busca) o pet entra no
    carrinho com os serviços que estavam marcados no filtro e a resposta é um
    REDIRECT para a URL limpa: sem ele, recarregar a página reaplicaria o filtro
    por cima do que o tutor já mudou. O `endereco` da busca fica guardado na
    sessão junto do carrinho (C4) — é o padrão da escolha de horário, onde o
    tutor ainda pode trocá-lo. Pet e endereço são conferidos ANTES de qualquer
    escrita: um 404 não deixa o carrinho pela metade."""
    fornecedor = _fornecedor_aprovado(fornecedor_uuid)
    perfil = _perfil(request)

    if request.GET:
        pet = _pet_do_tutor(perfil, id_pet) if (id_pet := _da_url(request, "pet")) is not None else None
        endereco = (
            _endereco_do_tutor(perfil, id_endereco) if (id_endereco := _da_url(request, "endereco")) is not None else None
        )
        if pet is not None:
            marcados = servicos_validos(fornecedor, pet, _ids_numericos(request.GET.getlist("servico")))
            adicionar_pet(request.session, fornecedor, pet, marcados or None)  # sem serviço no link, mantém o que há
        if endereco is not None:
            guardar_endereco(request.session, fornecedor, endereco)
        return redirect("carrinho", fornecedor_uuid=fornecedor.uuid)

    contexto = {
        "fornecedor": fornecedor,
        "carrinho": _montar_e_avisar(request, fornecedor, perfil),
        "limite": parametro("OBSERVACAO_MAX_CARACTERES"),
    }
    return render(request, "carrinho/carrinho.html", contexto)


@exige_cliente
@require_POST
@aceite_do_tutor
def carrinho_adicionar_pet(request, fornecedor_uuid):
    fornecedor = _fornecedor_aprovado(fornecedor_uuid)
    pet = _pet_do_tutor(_perfil(request), request.POST.get("pet"))
    adicionar_pet(request.session, fornecedor, pet)
    return redirect("carrinho", fornecedor_uuid=fornecedor.uuid)


@exige_cliente
@require_POST
@aceite_do_tutor
def carrinho_pet(request, fornecedor_uuid, pet_uuid):
    """O formulário do bloco: serviços marcados e observação, juntos. Quem
    desmarca tudo manda sem `servico` — o formulário é o estado inteiro do pet.

    HTMX recebe só o preview (a caixa de texto fica fora do swap, para o que o
    tutor digita não se perder) e o rodapé por out-of-band; sem HTMX, volta ao
    carrinho. Observação acima do limite não é gravada e vira aviso no bloco."""
    fornecedor = _fornecedor_aprovado(fornecedor_uuid)
    perfil = _perfil(request)
    pet = get_object_or_404(Pet.objects.vivos(), uuid=pet_uuid, cliente=perfil)

    servicos = servicos_validos(fornecedor, pet, _ids_numericos(request.POST.getlist("servico")))
    observacao, aviso = None, None
    if "observacao" in request.POST:
        observacao = normalizar_quebras(request.POST["observacao"])
        limite = parametro("OBSERVACAO_MAX_CARACTERES")
        if len(observacao) > limite:
            observacao = None
            aviso = f"A observação passa de {limite} caracteres e não foi salva. Encurte o texto."
    if not atualizar_pet(request.session, fornecedor, pet, servicos, observacao):
        raise Http404

    if request.headers.get("HX-Request"):
        carrinho_atual = montar(request.session, fornecedor, perfil)
        if carrinho_atual.aviso_do_pedido is not None:
            # O total trocaria sem dizer por quê (T-087): o aviso precisa da página.
            return HttpResponse(headers={"HX-Redirect": reverse("carrinho", args=[fornecedor.uuid])})
        bloco = next(bloco for bloco in carrinho_atual.blocos if bloco.pet.pk == pet.pk)
        contexto = {"fornecedor": fornecedor, "carrinho": carrinho_atual, "bloco": bloco, "aviso": aviso, "oob": True}
        resposta = render(request, "carrinho/_preview.html", contexto)
        patch_vary_headers(resposta, ["HX-Request"])
        return resposta

    if aviso:
        messages.error(request, f"{pet.nome}: {aviso}")
    return redirect("carrinho", fornecedor_uuid=fornecedor.uuid)


@exige_cliente
@require_POST
@aceite_do_tutor
def carrinho_remover_pet(request, fornecedor_uuid, pet_uuid):
    fornecedor = _fornecedor_aprovado(fornecedor_uuid)
    pet = get_object_or_404(Pet, uuid=pet_uuid, cliente=_perfil(request))
    remover_pet(request.session, fornecedor, pet)
    return redirect("carrinho", fornecedor_uuid=fornecedor.uuid)


OPCOES_IDA_E_VOLTA = {"0": False, "1": True}


@exige_cliente
@require_POST
@aceite_do_tutor
def carrinho_ida_e_volta(request, fornecedor_uuid):
    """O "Ida e volta" do Pet Shop (T-011): `taxi_dog` "0" (*"Eu levo até a loja"*)
    ou "1" (taxi dog) e, com taxi dog, o `endereco` onde buscar. Opção fora dessas
    e endereço de outro tutor: 404, nada guardado (§16.1). O resto — se o pet shop
    ainda oferece, se o endereço está na área, o valor — `montar` relê a cada tela.

    Com taxi dog a antecedência soma o deslocamento (§3.5.7): o horário já
    escolhido é relido contra a grade nova e, se caiu, é descartado com o aviso de
    sempre. Relido só com o carrinho pronto: pet sem serviço não derruba o horário.
    HTMX recebe `HX-Redirect` — a opção muda o carrinho inteiro (endereços, total,
    botão), e o aviso precisa da página."""
    fornecedor = _fornecedor_aprovado(fornecedor_uuid)
    perfil = _perfil(request)
    taxi_dog = OPCOES_IDA_E_VOLTA.get(request.POST.get("taxi_dog"))
    if taxi_dog is None:
        raise Http404
    endereco = _endereco_do_tutor(perfil, valor) if (valor := request.POST.get("endereco")) else None

    # Pedido de taxi dog onde o controle não existe (não oferece, ou só endereço
    # fora da área) não fica guardado: se o pet shop passar a oferecer, o taxi dog
    # viria escolhido sem o tutor ter escolhido. Veio de uma página velha, que ainda
    # mostrava o taxi dog: o tutor sabe por quê (T-087).
    ida = ida_e_volta(request.session, fornecedor, perfil)
    motivo = motivo_sem_taxi_dog(ida)
    guardar_taxi_dog(request.session, fornecedor, taxi_dog and motivo is None)
    if taxi_dog and motivo is not None and fornecedor.tipo == Fornecedor.Tipo.FIXO:
        messages.warning(request, motivo)
    if endereco is not None:
        guardar_endereco(request.session, fornecedor, endereco)
    # P5 (T-030) — a resposta da volta vem no mesmo formulário; fora das opções: 404.
    if (volta := request.POST.get("volta_dos_pets")) is not None:
        if volta not in VoltaDosPets.values:
            raise Http404
        guardar_volta_dos_pets(request.session, fornecedor, volta)
    if fornecedor.tipo == Fornecedor.Tipo.FIXO and escolha_fixo_guardada(request.session, fornecedor) is not None:
        carrinho_atual = montar(request.session, fornecedor, perfil)
        if carrinho_atual.pronto and escolha_vigente_fixo(request.session, fornecedor, carrinho_atual) is None:
            descartar_escolha(request.session, fornecedor)
            messages.info(request, MENSAGEM_ESCOLHA_PERDIDA)

    url = reverse("carrinho", args=[fornecedor.uuid])
    if request.headers.get("HX-Request"):
        return HttpResponse(headers={"HX-Redirect": url})
    return redirect(url)


def _pede_endereco(fornecedor):
    """§3.6.10 — o endereço do atendimento só existe no Pet Móvel e no Pet Shop que
    oferece taxi dog. No Pet Shop sem taxi dog as rotas do endereço são 404: o
    atendimento é na loja, e a reserva não guarda endereço."""
    if fornecedor.tipo == Fornecedor.Tipo.MOVEL:
        return True
    return bool(area_de_taxi_dog(fornecedor))


@exige_cliente
@require_POST
@aceite_do_tutor
def carrinho_endereco(request, fornecedor_uuid):
    """Escolhe o endereço do atendimento do Pet Móvel (T-062, `carrinho.html` 12 e
    17): `endereco` é o `uuid` (§4.2, regra da T-081). Endereço de outro tutor: 404,
    nada guardado (§16.1). Escolher aqui vale só para esta reserva — **não muda o
    padrão** (`docs/arch/telas.md` §17.11.8). Se está na área, `montar` relê a cada
    tela; a escolha de horário feita para outro endereço cai (`guardar_endereco`)."""
    fornecedor = _fornecedor_aprovado(fornecedor_uuid)
    if not _pede_endereco(fornecedor):
        raise Http404
    endereco = endereco_ou_404(_perfil(request), request.POST.get("endereco"))
    guardar_endereco(request.session, fornecedor, endereco)
    url = f"{reverse('carrinho', args=[fornecedor.uuid])}#endereco-do-atendimento"
    if request.headers.get("HX-Request"):
        return HttpResponse(headers={"HX-Redirect": url})
    return redirect(url)


def _cidade_que_o_fornecedor_nao_atende(fornecedor):
    """A recusa do carrinho pelo CEP (`carrinho.html` 15, caso 1): a cidade do CEP é
    nossa, mas este fornecedor não atende NADA nela — nem a cidade inteira, nem um
    bairro (Pet Móvel), nem um bairro do taxi dog (Pet Shop). Bairro que fica fora
    não é recusado aqui: o endereço é salvo e aparece como *"Fora da área."*."""

    def recusar(preenchimento):
        cidade = preenchimento.cidade
        if fornecedor.tipo == Fornecedor.Tipo.MOVEL:
            if area_toca_a_cidade(area_do_movel(fornecedor), cidade):
                return None
            return f"{fornecedor.nome} não atende {cidade.nome}."
        if area_toca_a_cidade(area_de_taxi_dog(fornecedor), cidade):
            return None
        return f"O taxi dog deste pet shop não busca em {cidade.nome}."

    return recusar


@exige_cliente
@require_http_methods(["GET", "POST"])
@aceite_do_tutor
def carrinho_endereco_novo(request, fornecedor_uuid):
    """*"Adicionar endereço"* no carrinho (`carrinho.html` 13–15, 22–24): o mesmo
    formulário da conta, com a recusa da cidade que este fornecedor não atende. O
    endereço é sempre salvo na conta (a reserva copia o salvo) e fica escolhido para
    esta reserva; o primeiro vira o padrão, os outros não mudam o padrão."""
    fornecedor = _fornecedor_aprovado(fornecedor_uuid)
    if not _pede_endereco(fornecedor):
        raise Http404
    perfil = _perfil(request)
    salvo, contexto = formulario_de_endereco(request, perfil, recusar=_cidade_que_o_fornecedor_nao_atende(fornecedor))
    if salvo is not None:
        guardar_endereco(request.session, fornecedor, salvo)
        return redirect(f"{reverse('carrinho', args=[fornecedor.uuid])}#endereco-do-atendimento")
    return render(request, "carrinho/endereco.html", {**contexto, "fornecedor": fornecedor})


def _sem_grade(fornecedor, endereco, carrinho_atual):
    """Só do MÓVEL. Por que NÃO há grade de horários para este fornecedor, endereço e carrinho:
    `(mensagem, None)`; ou `(None, cidade)` quando há — a cidade é a região das
    paradas, que `vagas_livres_movel` pede. Nenhuma regra nova (§17.3): é
    leitura do que o domínio já declara — a cidade do endereço (`cidade_da_busca`),
    a cobertura (`busca.cobre_a_cidade`, a mesma da busca — A9), a área do Pet
    Móvel (`movel_cobre`, a mesma de `criar_reserva` — T-082) e a regra B
    (`cabe_na_vaga`, a mesma do checkout). Em todos os casos a tela não mostra
    horário: a plataforma não sabe, então não promete (§3.8.2).

    `cobre_a_cidade` não olha `Fornecedor.status` (a busca soma o filtro): aqui
    quem garante é o chamador, que recebe o fornecedor de `_fornecedor_aprovado`."""
    if fornecedor.tipo != Fornecedor.Tipo.MOVEL:
        raise ValueError("_sem_grade é do móvel; o Pet Shop tem a própria grade (T-007).")
    if endereco is None:
        return MENSAGEM_SEM_ENDERECO.format(**marca()), None
    if endereco.regiao is None:
        return MENSAGEM_SEM_REGIAO, None
    cidade = cidade_da_busca(endereco.regiao)
    cobre = cidade is not None and Fornecedor.objects.filter(cobre_a_cidade(cidade), pk=fornecedor.pk).exists()
    if not cobre:
        return f"{fornecedor.nome} não atende esse endereço.", None
    # T-082 — na cidade, mas fora dos bairros declarados: a recusa de `criar_reserva`,
    # dita antes da grade. A busca já tirou esse móvel da lista para esse endereço.
    if not movel_cobre(area_do_movel(fornecedor), endereco.regiao):
        return mensagem_movel_fora_da_area(endereco.regiao), None
    if fornecedor.duracao_vaga_minutos is None:
        logger.error("Móvel sem duracao_vaga_minutos na escolha de horário (§3.8.8): fornecedor id=%s.", fornecedor.pk)
        return f"{fornecedor.nome} ainda não abriu horários.", None
    for bloco in carrinho_atual.blocos:
        duracao = bloco.composicao.duracao_minutos
        if not cabe_na_vaga(fornecedor, duracao):
            return (
                f"O serviço de {bloco.pet.nome} leva {duracao} min e a vaga desse pet móvel "
                f"é de {fornecedor.duracao_vaga_minutos} min.",
                None,
            )
    return None, cidade


def _rotulo_todos(n_pets):
    return "os dois" if n_pets == 2 else f"os {n_pets}"


@exige_cliente
@require_http_methods(["GET", "POST"])
@aceite_do_tutor
def escolher_horario(request, fornecedor_uuid):
    """A escolha de horário (E3.5 C4, §17.2): as vagas por dia, em faixa de
    ~10 min (§4.18), e o multi-pet tudo-ou-nada (§10.5). Só abre com o carrinho
    pronto — todos os pets compondo. Nenhuma função nova na camada de serviço
    (§17.3). O Pet Shop (fixo) tem ramo próprio, `_escolher_horario_fixo`
    (T-007); o resto desta docstring é o móvel.

    GET `?endereco=` guarda o endereço (404 se não é do tutor, §16.1) e
    redireciona para a URL limpa. A escolha vive na sessão e é reconferida contra
    a grade a cada leitura: ela pode ter lotado entre uma tela e outra (§10.6)."""
    fornecedor = _fornecedor_aprovado(fornecedor_uuid)
    perfil = _perfil(request)
    carrinho_atual = _montar_e_avisar(request, fornecedor, perfil)
    if not carrinho_atual.pronto:
        messages.warning(request, "Marque ao menos um serviço para cada pet antes de escolher o horário.")
        return redirect("carrinho", fornecedor_uuid=fornecedor.uuid)
    if carrinho_atual.falta:  # sem endereço do atendimento (T-011, T-062): o botão do carrinho já dizia
        messages.warning(request, carrinho_atual.falta)
        return redirect("carrinho", fornecedor_uuid=fornecedor.uuid)
    if carrinho_atual.sem_saida:  # Pet Móvel sem endereço na área: o carrinho mostra as saídas
        return redirect("carrinho", fornecedor_uuid=fornecedor.uuid)
    if fornecedor.tipo == Fornecedor.Tipo.FIXO:
        if request.method == "POST":
            return _escolher_horario_fixo_post(request, fornecedor, carrinho_atual)
        return _escolher_horario_fixo(request, fornecedor, carrinho_atual)
    if request.method == "POST":
        return _escolher_horario_post(request, fornecedor, perfil, carrinho_atual)

    if (id_endereco := _da_url(request, "endereco")) is not None:
        guardar_endereco(request.session, fornecedor, _endereco_do_tutor(perfil, id_endereco))
        return redirect("escolher_horario", fornecedor_uuid=fornecedor.uuid)  # URL limpa: recarregar não reaplica

    endereco = carrinho_atual.endereco  # escolhido no carrinho (T-062)
    mensagem, cidade = _sem_grade(fornecedor, endereco, carrinho_atual)
    n_pets = len(carrinho_atual.blocos)
    dias, selecao = (), None
    if mensagem is None:
        dias = grade(fornecedor, cidade, n_pets)
        selecao = escolha_vigente(request.session, fornecedor, carrinho_atual, endereco, cidade)
        if selecao is None and escolha_guardada(request.session, fornecedor) is not None:
            descartar_escolha(request.session, fornecedor)
            messages.info(request, MENSAGEM_ESCOLHA_PERDIDA)

    contexto = {
        "fornecedor": fornecedor,
        "carrinho": carrinho_atual,
        "endereco": endereco,
        "mensagem": mensagem,
        "dias": dias,
        "selecao": selecao,
        "n_pets": n_pets,
        "rotulo_todos": _rotulo_todos(n_pets),
        "prazo_dias": parametro("ANTECEDENCIA_MAXIMA_DIAS"),
    }
    return render(request, "carrinho/horario.html", contexto)


def _dia_da_url(valor):
    """`?dia=AAAA-MM-DD` que não é data não é "sem filtro" — é URL errada."""
    try:
        return datetime.date.fromisoformat(valor)
    except (TypeError, ValueError):
        raise Http404 from None


def _inicio_do_post(valor):
    """O início ISO do botão. Sem fuso é recusado: viraria hora no fuso da
    máquina, e não é o que a tela mandou (§4.3)."""
    try:
        inicio = datetime.datetime.fromisoformat(valor)
    except (TypeError, ValueError):
        raise Http404 from None
    if inicio.tzinfo is None:
        raise Http404
    return inicio.astimezone(datetime.UTC)


def _escolher_horario_fixo(request, fornecedor, carrinho_atual):
    """A escolha de horário do Pet Shop (T-007): UM dia por vez (decisão de
    24/11/2026), em Manhã e Tarde, com os planos de `horarios_reservaveis_fixo`
    — a mesma grade que o checkout confere. Sem `?dia=` (ou com um dia fora do
    prazo), abre o dia da escolha guardada ou o primeiro com vaga. Sem "Onde":
    o atendimento é na loja; o endereço do taxi dog é escolhido no carrinho, e o
    taxi dog só muda a antecedência aqui (T-011)."""
    pedidos = pedidos_do_carrinho(carrinho_atual)
    taxi_dog = carrinho_atual.taxi_dog  # T-011: a antecedência soma o deslocamento (§3.5.7)
    dias = dias_do_prazo(fornecedor, taxi_dog=taxi_dog)
    selecao = escolha_vigente_fixo(request.session, fornecedor, carrinho_atual)
    if selecao is None and escolha_fixo_guardada(request.session, fornecedor) is not None:
        descartar_escolha(request.session, fornecedor)
        messages.info(request, MENSAGEM_ESCOLHA_PERDIDA)

    pedido = _dia_da_url(request.GET["dia"]) if "dia" in request.GET else None
    if pedido not in dias:
        pedido = selecao.data if selecao is not None else None
    aberto = (
        dia_fixo(fornecedor, pedidos, pedido, taxi_dog=taxi_dog)
        if pedido is not None
        else proximo_dia_com_vaga(fornecedor, pedidos, taxi_dog=taxi_dog)
    )
    # Com `recusa` a tela só mostra o motivo: varrer o prazo atrás do próximo seria leitura à toa.
    sem_vaga = aberto is not None and aberto.vazio and not aberto.recusa
    proximo = (
        proximo_dia_com_vaga(fornecedor, pedidos, depois_de=aberto.data, taxi_dog=taxi_dog) if sem_vaga else None
    )

    n_pets = len(carrinho_atual.blocos)
    contexto = {
        "fornecedor": fornecedor,
        "carrinho": carrinho_atual,
        "dias": dias,
        "aberto": aberto,
        "proximo": proximo,
        "selecao": selecao,
        "n_pets": n_pets,
        "rotulo_todos": _rotulo_todos(n_pets),
        "prazo_dias": parametro("ANTECEDENCIA_MAXIMA_DIAS"),
    }
    return render(request, "carrinho/horario.html", contexto)


def _escolher_horario_fixo_post(request, fornecedor, carrinho_atual):
    """Guarda `inicio` + `arranjo` + `pet` (repetível) do Pet Shop. Pet alheio
    ou fora do carrinho, arranjo fora da lista ou número de pets que o arranjo
    não admite: 404 (§16.1) — nada é guardado. `so` é um pet; `juntos` e
    `sequencia` são todos os do carrinho — nunca uma reserva pela metade em
    silêncio (§10.5). O plano é relido agora: o que sumiu entre a grade e o
    clique vira aviso, e a grade recarrega sem ele (§10.6)."""
    inicio = _inicio_do_post(request.POST.get("inicio"))
    arranjo = request.POST.get("arranjo")
    ids = {_uuid_ou_404(valor) for valor in request.POST.getlist("pet")}
    no_carrinho = {bloco.pet.uuid: bloco for bloco in carrinho_atual.blocos}
    if arranjo not in ARRANJOS_FIXO or not ids or not ids <= no_carrinho.keys():
        raise Http404
    if (arranjo == "so" and len(ids) != 1) or (arranjo != "so" and (len(ids) < 2 or ids != no_carrinho.keys())):
        raise Http404
    pedidos = [(bloco.pet, servicos_do_bloco(bloco)) for codigo, bloco in no_carrinho.items() if codigo in ids]

    plano = plano_escolhido(fornecedor, pedidos, inicio, arranjo, taxi_dog=carrinho_atual.taxi_dog)
    if not plano:
        messages.warning(request, MENSAGEM_HORARIO_PERDIDO)
    else:
        guardar_escolha_fixo(request.session, fornecedor, plano, arranjo)
    dia = inicio.astimezone(fuso_parede()).date()
    return redirect(f"{reverse('escolher_horario', args=[fornecedor.uuid])}?dia={dia.isoformat()}")


def _escolher_horario_post(request, fornecedor, perfil, carrinho_atual):
    """Guarda `parada` + `pet` (repetível) na sessão. Parada de outro fornecedor,
    pet alheio ou fora do carrinho: 404 (§16.1) — nada é guardado. Parada que não
    cabe mais os pets escolhidos: aviso e a grade recarrega sem ela (§10.6); nunca
    uma reserva pela metade (§10.5)."""
    endereco = carrinho_atual.endereco
    mensagem, cidade = _sem_grade(fornecedor, endereco, carrinho_atual)
    if mensagem is not None:
        return redirect("escolher_horario", fornecedor_uuid=fornecedor.uuid)  # o GET mostra o porquê

    parada = get_object_or_404(ParadaMovel, uuid=_uuid_ou_404(request.POST.get("parada")), fornecedor=fornecedor)
    ids = {_uuid_ou_404(valor) for valor in request.POST.getlist("pet")}
    no_carrinho = {bloco.pet.uuid: bloco.pet for bloco in carrinho_atual.blocos}
    if not ids or not ids <= no_carrinho.keys():
        raise Http404
    pets = [pet for codigo, pet in no_carrinho.items() if codigo in ids]  # na ordem do carrinho

    horario = horario_da_parada(fornecedor, cidade, parada, len(pets))
    if horario is None or not horario.para_todos:
        messages.warning(request, MENSAGEM_HORARIO_PERDIDO)
    else:
        guardar_escolha(request.session, fornecedor, parada, pets, endereco)
    return redirect("escolher_horario", fornecedor_uuid=fornecedor.uuid)


@exige_cliente
@require_GET
def meus_agendamentos(request):
    """Meus agendamentos (T-016, §17.11.16) — só leitura. `?aba=anteriores` troca a
    lista; qualquer outro valor é "Próximos", nunca erro."""
    anteriores = request.GET.get("aba") == "anteriores"
    perfil = _perfil(request)
    contexto = {
        "anteriores": anteriores,
        "reservas": reservas_do_tutor(perfil, anteriores=anteriores),
        # T-034 — "Para avaliar" fica em Próximos, embaixo (`tutor-agendamentos.html` A).
        "para_avaliar": [] if anteriores else pets_para_avaliar(perfil),
    }
    return render(request, "agendamentos/lista.html", contexto)


@exige_cliente
@require_GET
def meu_agendamento(request, reserva_uuid):
    """O detalhe de uma reserva, pelo `uuid` (§4.2). Reserva de outro tutor é 404,
    igual à que não existe (§16.1) — nunca 403, que confirmaria que ela existe."""
    reserva = reserva_do_tutor(_perfil(request), reserva_uuid)
    if reserva is None:
        raise Http404
    # Dentro do prazo, o detalhe leva ao Pix (§17.11.21 item 7, A27): o mesmo bloco
    # "Pague com Pix" da "Reserva criada". Fora do prazo, nada de chave — o que o
    # tutor lê ali é Dúvida da T-067 (dinheiro).
    pagar = reserva.situacao == StatusAgendamento.AGUARDANDO_PAGAMENTO and pix_no_prazo(reserva.reserva)
    para_avaliar, ausentes = acoes_dos_pets(p.agendamento for p in reserva.pets)
    contexto = {"r": reserva, "para_avaliar": para_avaliar, "ausentes": ausentes}
    # G63 (T-032) — a busca do taxi dog não realizada que ainda pede algo do tutor:
    # o caminho até a página das opções, além do botão da mensagem.
    buscas = BuscaNaoRealizada.objects.filter(reserva=reserva.reserva).exclude(
        estado__in=(BuscaNaoRealizada.Estado.SEM_RESPOSTA, BuscaNaoRealizada.Estado.VOLTA_ACEITA)
    )
    contexto["busca_nao_realizada"] = next((b for b in buscas if not busca_encerrada(b)), None)
    if pagar:
        fornecedor = reserva.reserva.fornecedor
        contexto.update(pagar_pix=True, empresa=fornecedor.empresa, pague_ate=prazo_do_pix(reserva.reserva))
    # T-033 — Remarcar vem antes de Cancelar (`cancelamentos.md` §2.1), e a reserva
    # consultada sobre o atraso leva à consulta (§7), não ao cancelar com retenção.
    em_ordem = [p.agendamento for p in reserva.pets]
    consultada = bool(cancelaveis(reserva.reserva, recusa_por_atraso=True, agendamentos=em_ordem)) and foi_consultada(
        reserva.reserva
    )
    remarcacao = situacao_da_remarcacao(reserva.reserva)
    contexto.update(
        consulta_de_atraso=consultada,
        pode_remarcar=not consultada and remarcacao.remarcavel and not remarcacao.esgotada,
        pode_cancelar=not consultada and bool(cancelaveis(reserva.reserva, agendamentos=em_ordem)),
        retencao_tardia=parametro("RETENCAO_CANCELAMENTO_TARDIO_PERCENTUAL"),
    )
    return render(request, "agendamentos/detalhe.html", contexto)


def _selecao_do_confirmar(request, fornecedor, perfil):
    """O carrinho e a escolha que ainda valem para o confirmar — ou o redirect que
    a tela devolve no lugar. `(carrinho, pedidos, contexto, None)` ou
    `(None, None, None, resposta)`. A escolha é RECONFERIDA aqui (§10.6), nunca
    confiada à sessão: no `POST`, a escolha guardada que não vale mais é a corrida
    perdida entre a grade e o toque (A17) — volta à grade com *"Esse horário acabou
    de ser ocupado"*. O pedido de taxi dog que deixou de valer avisa aqui também (T-087)."""
    carrinho_atual = _montar_e_avisar(request, fornecedor, perfil)
    if not carrinho_atual.pronto:
        messages.warning(request, "Marque ao menos um serviço para cada pet antes de escolher o horário.")
        return None, None, None, redirect("carrinho", fornecedor_uuid=fornecedor.uuid)
    if carrinho_atual.falta:
        messages.warning(request, carrinho_atual.falta)
        return None, None, None, redirect("carrinho", fornecedor_uuid=fornecedor.uuid)

    if fornecedor.tipo == Fornecedor.Tipo.FIXO:
        # "Onde" é a loja (T-007), e o profissional do plano nunca aparece
        # (§3.5.6). Com taxi dog (T-011), a linha dele e onde buscar, do carrinho.
        guardada = escolha_fixo_guardada(request.session, fornecedor) is not None
        selecao = escolha_vigente_fixo(request.session, fornecedor, carrinho_atual)
        contexto = {"fornecedor": fornecedor, "selecao_fixo": selecao, "carrinho": carrinho_atual}
        pedidos = pedidos_do_fixo(carrinho_atual, selecao) if selecao is not None else None
    else:
        if carrinho_atual.sem_saida:
            return None, None, None, redirect("carrinho", fornecedor_uuid=fornecedor.uuid)
        guardada = escolha_guardada(request.session, fornecedor) is not None
        endereco = carrinho_atual.endereco
        mensagem, cidade = _sem_grade(fornecedor, endereco, carrinho_atual)
        selecao = (
            None if mensagem else escolha_vigente(request.session, fornecedor, carrinho_atual, endereco, cidade)
        )
        contexto = {"fornecedor": fornecedor, "endereco": endereco, "selecao": selecao, "carrinho": carrinho_atual}
        pedidos = pedidos_do_movel(carrinho_atual, selecao) if selecao is not None else None

    if pedidos is None:
        if request.method == "POST" and guardada:
            descartar_escolha(request.session, fornecedor)
            messages.warning(request, MENSAGEM_HORARIO_OCUPADO)
        else:
            messages.warning(request, "Escolha um horário para continuar.")
        return None, None, None, redirect("escolher_horario", fornecedor_uuid=fornecedor.uuid)
    return carrinho_atual, pedidos, contexto, None


def _sem_chave_pix(fornecedor):
    """Sem chave Pix APROVADA o tutor não tem como pagar, e a reserva só prenderia o
    horário até expirar. A chave nova pendente nunca conta (§17.11.19 B15, 15a — T-071):
    a empresa que já existia sem chave fica aqui até a dona aprovar a primeira. É
    alarme (§4.23) — a loja aprovada não vende —, e a tela recusa como recusa o pet
    shop que não recebe."""
    if fornecedor.empresa.chave_pix:
        return False
    logger.error("Fornecedor aprovado sem chave Pix na Empresa (§3.9.1): fornecedor id=%s.", fornecedor.pk)
    return True


def _render_confirmar(request, contexto, previa_atual, pedidos, *, status=200):
    contexto = {
        **contexto,
        "previa": previa_atual,
        "prazo_sem_custo": prazo_sem_custo(pedidos),
        "pagamentos_em_breve": PAGAMENTOS_EM_BREVE,
        "pagamento_pix": PAGAMENTO_PIX,
        "sem_chave_pix": _sem_chave_pix(contexto["fornecedor"]),
        "mensagem_sem_chave": MENSAGEM_NAO_RECEBE,
    }
    return render(request, "carrinho/confirmar.html", contexto, status=status)


MENSAGEM_NAO_RECEBE = "Esse pet shop não está recebendo agendamentos."


class _PrecoMudou(Exception):
    """Sinal interno: o valor gravado não é o que o tutor viu — desfaz a reserva."""


@exige_cliente
@require_http_methods(["GET", "POST"])
@aceite_do_tutor
def confirmar(request, fornecedor_uuid):
    """A C5 (T-013): revisão, seletor de pagamento e o `POST` que cria a reserva.

    GET: só abre com carrinho pronto e escolha vigente. Mostra a prévia composta na
    data do atendimento (A7), o pet de fora num `[Só X]` (§17.10 e), o Pix ativo e
    cartão/carteiras com "Em breve".

    POST: `pagamento` tem de ser Pix (os outros não submetem — 400). A prévia é
    refeita e conferida contra a `conferencia` do formulário; a reserva é criada por
    `criar_reserva` e conferida de novo, NA MESMA TRANSAÇÃO, contra o que o tutor
    viu (G103 (a)): preço que mudou → nada é criado e o confirmar volta com o valor
    novo. Taxi dog que saiu ou endereço da busca que mudou → o mesmo, com o aviso
    próprio (T-087, G103 (c)). Corrida perdida → a grade recarregada com *"Esse horário acabou de ser
    ocupado"*, nunca 500 (§10.6). Deu certo: os pets reservados saem do carrinho, os
    de fora ficam, e a *"Reserva criada"* leva o `uuid` deles (nunca a PK, T-081)."""
    fornecedor = _fornecedor_aprovado(fornecedor_uuid)
    perfil = _perfil(request)
    carrinho_atual, pedidos, contexto, resposta = _selecao_do_confirmar(request, fornecedor, perfil)
    if resposta is not None:
        return resposta
    previa_atual = previa(fornecedor, carrinho_atual, pedidos)
    if request.method == "GET":
        return _render_confirmar(request, contexto, previa_atual, pedidos)

    if request.POST.get("pagamento") != PAGAMENTO_PIX:
        return HttpResponseBadRequest("Forma de pagamento indisponível.")
    if previa_atual.recusa or _sem_chave_pix(fornecedor):
        return _render_confirmar(request, contexto, previa_atual, pedidos)
    vista = request.POST.get("conferencia", "")
    if carrinho_atual.aviso_do_pedido is not None:
        # T-087 — o taxi dog saiu, ou a busca mudou de endereço, desde a tela: o aviso já
        # está na página (e diz o motivo, não *"o preço mudou"*), e nada é criado em cima
        # do que o tutor não viu (§4.18). Ele confirma de novo, vendo o que vale. Se o
        # preço de um serviço também mudou, isso também é dito (G103 (a)).
        if precos_dos_pets(vista) != precos_dos_pets(previa_atual.conferencia):
            messages.warning(request, MENSAGEM_PRECO_MUDOU)
        return _render_confirmar(request, contexto, previa_atual, pedidos)
    if vista != previa_atual.conferencia:
        messages.warning(request, MENSAGEM_PRECO_MUDOU)
        return _render_confirmar(request, contexto, previa_atual, pedidos)

    taxi_dog = carrinho_atual.taxi_dog
    endereco = carrinho_atual.endereco if fornecedor.tipo == Fornecedor.Tipo.MOVEL or taxi_dog else None
    try:
        with transaction.atomic():
            reserva = criar_reserva(
                perfil, fornecedor, itens_da_reserva(fornecedor, pedidos), endereco=endereco,
                taxi_dog=taxi_dog,
                volta_dos_pets=carrinho_atual.volta_dos_pets,
                originada_de=_reserva_de_origem(request.session, fornecedor, perfil),
            )
            if conferencia_da_reserva(reserva) != vista:
                raise _PrecoMudou
    except _PrecoMudou:
        # O catálogo mudou entre a prévia acima e a composição sob a transação: o
        # confirmar relê e mostra o valor que vale agora.
        messages.warning(request, MENSAGEM_PRECO_MUDOU)
        return _render_confirmar(request, contexto, previa(fornecedor, carrinho_atual, pedidos), pedidos)
    except (HorarioOcupado, HorarioIndisponivel):
        descartar_escolha(request.session, fornecedor)
        messages.warning(request, MENSAGEM_HORARIO_OCUPADO)
        return redirect("escolher_horario", fornecedor_uuid=fornecedor.uuid)
    except PetJaAgendado as erro:
        existente = erro.existente.reserva
        if (existente.cliente_id, existente.fornecedor_id, erro.existente.inicio) != (
            perfil.pk,
            fornecedor.pk,
            erro.inicio,
        ) or not e_o_mesmo_pedido(
            existente, vista, previa_atual, pedidos, endereco, carrinho_atual.volta_dos_pets
        ):
            descartar_escolha(request.session, fornecedor)
            messages.warning(request, str(erro))
            return redirect("escolher_horario", fornecedor_uuid=fornecedor.uuid)
        # T-013 (Dúvida 1) — o segundo toque em "Confirmar": a reserva já existe,
        # com este pet, neste pet shop, neste início e com o MESMO conteúdo — com um
        # pet ou serviço a mais, é outro pedido, e a recusa acima diz isso (G110 (d)). O navegador mostra a
        # resposta do último toque, então ela leva à reserva que deu certo (com
        # a chave Pix), e a sessão sai daqui como a do primeiro toque saiu.
        reserva = existente
    except ReservaInvalida as erro:
        descartar_escolha(request.session, fornecedor)
        messages.warning(request, str(erro))
        return redirect("escolher_horario", fornecedor_uuid=fornecedor.uuid)

    for pedido in pedidos:
        remover_pet(request.session, fornecedor, pedido.bloco.pet)
    esquecer_origem(request.session, fornecedor)
    url = reverse("reserva_criada", args=[reserva.uuid])
    if previa_atual.fora:
        url += "?" + urlencode([("fora", str(pet.uuid)) for pet in previa_atual.fora])
    return redirect(url)


def _reserva_de_origem(sessao, fornecedor, perfil):
    """G63 (T-032) — a reserva de que esta nasce, guardada pelo *"Remarcar com taxi
    dog"*. Só a do próprio tutor e deste pet shop (§16.1); o resto é ignorado."""
    valor = origem_guardada(sessao, fornecedor)
    try:
        chave = uuid.UUID(valor) if valor else None
    except ValueError:
        return None
    if chave is None:
        return None
    return Reserva.objects.filter(uuid=chave, cliente=perfil, fornecedor=fornecedor).first()


def _agendaveis(fornecedor, pets):
    """Os pets que este pet shop atende em algum serviço — o *"Agendar {o pet}"*
    não aparece nem recoloca pet que não teria o que escolher aqui. (Pet falecido
    entra nesta regra com a T-063.)"""
    return [pet for pet in pets if servicos_oferecidos(fornecedor, pet).exists()]


# Teto de pets por link: nenhum tutor tem mais que isso num carrinho, e um `uuid__in`
# sem teto é custo de banco que o próprio usuário controla.
PETS_POR_LINK = 20


def _uuids(valores):
    """Os valores que são uuid (`None` se algum não é, ou se passam do teto)."""
    if len(valores) > PETS_POR_LINK:
        return None
    resultado = []
    for valor in valores:
        try:
            resultado.append(uuid.UUID(valor))
        except (TypeError, ValueError, AttributeError):
            return None
    return resultado


@exige_cliente
@require_GET
def reserva_criada(request, reserva_uuid):
    """A *"Reserva criada"* (T-013, `checkout-pix.html`): Aguardando confirmação do
    Pix, Confirmado, cancelada e expirada, pelo `uuid` (§4.2). Reserva de outro tutor
    é 404, igual à que não existe (§16.1).

    `?fora=<uuid>` são os pets que ficaram fora num `[Só X]` (§17.10 a, d): só
    nesta tela, só em Aguardando Pix e Confirmado — a reserva não guarda quem ficou
    de fora. Uuid que não é pet do tutor, que está na reserva ou que este pet shop
    não atende é ignorado: a tela não oferece agendar o que não daria."""
    perfil = _perfil(request)
    r = reserva_do_tutor(perfil, reserva_uuid)
    if r is None:
        raise Http404
    situacao = r.situacao
    if situacao not in (StatusAgendamento.AGUARDANDO_PAGAMENTO, StatusAgendamento.AGENDADO, CANCELADA):
        return redirect("meu_agendamento", reserva_uuid=r.reserva.uuid)
    fornecedor = r.reserva.fornecedor
    fora = []
    if situacao != CANCELADA:
        uuids = [u for valor in request.GET.getlist("fora")[:PETS_POR_LINK] if (u := (_uuids([valor]) or [None])[0])]
        na_reserva = {pet.pk for pet in r.animais}
        candidatos = Pet.objects.vivos().filter(cliente=perfil, uuid__in=uuids).exclude(pk__in=na_reserva).order_by("nome", "id")
        fora = _agendaveis(fornecedor, candidatos)
    # A36 (T-033): o texto da reserva cancelada sai do motivo, não supõe falta de Pix.
    cancelamento = ultimo_cancelamento(r.reserva) if situacao == CANCELADA and not r.expirada else None
    contexto = {
        "r": r,
        "falta_de_pagamento": cancelamento is not None
        and (cancelamento.dados or {}).get("motivo") == MOTIVO_FALTA_DE_PAGAMENTO,
        "fornecedor": fornecedor,
        "empresa": fornecedor.empresa,
        "pague_ate": prazo_do_pix(r.reserva),
        "prazo_pix_minutos": parametro("PIX_PRAZO_MINUTOS"),
        "fora": fora,
        "agendar_de_novo": _agendaveis(fornecedor, r.animais) if r.expirada else [],
    }
    return render(request, "agendamentos/reserva_criada.html", contexto)


@exige_cliente
@require_GET
@aceite_do_tutor
def carrinho_agendar(request, fornecedor_uuid):
    """*"Agendar {o pet}"* e *"Agendar de novo"* (§17.10 c; `checkout-pix.html` S4, E1):
    recoloca os pets no carrinho DESTE pet shop. GET, como o link da busca — funciona
    com o carrinho da sessão expirado, e o login no meio do caminho volta para cá.

    `?pet=<uuid>` (regra da T-081: nunca a PK). O servidor confere de novo que TODOS
    são do tutor antes de escrever: um uuid alheio ou malformado é 404 e nada entra
    (§16.1). Pet que este pet shop não atende não entra; pet que já está no carrinho
    não duplica, e os serviços e a observação guardados voltam (`adicionar_pet`).
    Carrinho de outro pet shop não muda — a chave da sessão é por fornecedor."""
    fornecedor = _fornecedor_aprovado(fornecedor_uuid)
    perfil = _perfil(request)
    uuids = _uuids(request.GET.getlist("pet"))
    if not uuids:
        raise Http404
    pets = list(Pet.objects.vivos().filter(cliente=perfil, uuid__in=uuids))
    if len(pets) != len(set(uuids)):
        raise Http404
    por_uuid = {pet.uuid: pet for pet in pets}
    for pet in _agendaveis(fornecedor, [por_uuid[u] for u in dict.fromkeys(uuids)]):
        adicionar_pet(request.session, fornecedor, pet)
    return redirect("carrinho", fornecedor_uuid=fornecedor.uuid)
