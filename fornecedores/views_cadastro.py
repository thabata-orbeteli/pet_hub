"""As telas do autocadastro do fornecedor (`docs/arch/telas.md` §17.11.19 A — T-070).

`cadastro-fornecedor.html` 1–20 e `cadastro-fornecedor-tablet-desktop.html` CT1–CT5,
CD1–CD6. Camada HTTP: a regra mora em `fornecedores.cadastro`.

- **O cadastro é sempre o do usuário logado** (`cadastro.cadastro_do_usuario`) —
  nenhuma rota leva o id do fornecedor (§16.1). Pessoa e van entram pelo `uuid`,
  e só as do próprio cadastro (§4.2; de outro, 404).
- **Em análise é só leitura** (A5): toda etapa que escreve devolve à tela do
  status quando o cadastro não está em `RASCUNHO` nem em `RECUSADO`; o serviço
  confere de novo, com a linha travada.
- **Aprovado ou pausado**, o cadastro acabou: a tela leva ao painel (agenda do dia).
"""

import functools
import uuid

from django.contrib import messages
from django.contrib.auth import login
from django.core.exceptions import PermissionDenied
from django.http import Http404
from django.shortcuts import redirect, render
from django.urls import reverse
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_GET, require_http_methods

from catalogo.views import _cidades_com_escolha, _ler_bairros
from contas import documentos_legais, limites
from contas.conta_tutor import ContaJaExiste, criar_conta_tutor, dica_da_senha
from contas.forms import MENSAGEM_JA_TEM_CONTA, FormularioCriarConta
from contas.models import Membro, PerfilCliente
from contas.views_conta import BACKEND, SESSAO_ENTRAR_COM
from regioes.cep import CepInvalido, Motivo, preencher_por_cep
from regioes.services import normalizar_cep

from . import cadastro
from .cadastro import Etapa
from .chave_pix import ROTULOS, TipoDeChave, chave_para_exibir, cnpj_formatado, tipo_da_chave
from .models import AtendimentoRegiao, Fornecedor, Profissional, Van
from .services import AreaIncompleta, area_declarada

Status = Fornecedor.Status

MENSAGEM_CEP_INVALIDO = "Digite um CEP com 8 números."
MENSAGEM_CEP_FORA_DAS_REGIOES = "Ainda não atendemos aqui."
MENSAGEM_CEP_NAO_ENCONTRADO = "CEP não encontrado. Confira os números."


def _url(etapa):
    return reverse(f"cadastro_{etapa.value.replace('-', '_')}")


def _depois_de(etapa):
    indice = cadastro.ORDEM.index(etapa)
    return cadastro.ORDEM[min(indice + 1, len(cadastro.ORDEM) - 1)]


def _seguir(request, etapa):
    """"Continuar" vai ao passo seguinte; "Salvar e sair", à tela de continuar
    depois (mock 17)."""
    if request.POST.get("sair"):
        return redirect("cadastro_fornecedor")
    return redirect(_url(_depois_de(etapa)))


def _etapas(fornecedor, atual):
    """A lista de "Ver todas as etapas" (mock 4): cada uma com o estado em
    palavra — Feito, Agora, Falta, Depois."""
    feitas = cadastro.etapas_feitas(fornecedor)
    tipo = fornecedor.tipo if fornecedor else None
    linhas = []
    for numero, etapa in enumerate(cadastro.ORDEM, start=1):
        if etapa == atual:
            estado = "Agora"
        elif feitas[etapa]:
            estado = "Feito"
        elif etapa in cadastro.OPCIONAIS:
            estado = "Depois"
        else:
            estado = "Falta"
        linhas.append({"numero": numero, "titulo": cadastro.titulo(etapa, tipo), "estado": estado, "url": _url(etapa)})
    return linhas, feitas


def _contexto(fornecedor, etapa, **extra):
    linhas, feitas = _etapas(fornecedor, etapa)
    numero = cadastro.ORDEM.index(etapa) + 1
    return {
        "fornecedor": fornecedor,
        "movel": fornecedor is not None and fornecedor.tipo == Fornecedor.Tipo.MOVEL,
        "etapa": etapa.value,
        "numero": numero,
        "total": len(cadastro.ORDEM),
        "titulo_etapa": cadastro.titulo(etapa, fornecedor.tipo if fornecedor else None),
        "etapas": linhas,
        "feitas": feitas,
        "progresso": round(100 * sum(1 for e in cadastro.ORDEM if feitas[e]) / len(cadastro.ORDEM)),
        "url_voltar": _url(cadastro.ORDEM[max(numero - 2, 0)]) if numero > 1 else reverse("para_pet_shops"),
        **extra,
    }


def _sem_operador(usuario):
    """Login da equipe do pet shop (`OPERADOR`) não abre cadastro: ele não tem
    celular nem e-mail, e a empresa dele já existe (§17.11.19 item 27)."""
    if usuario.is_authenticated and Membro.objects.filter(user=usuario).exclude(papel=Membro.Papel.DONO).exists():
        raise PermissionDenied


def _etapa_do_cadastro(view):
    """As etapas 3 a 8: o usuário logado, com cadastro, editável. Sem login, a
    conta; sem cadastro, a empresa; fora de `RASCUNHO`/`RECUSADO`, a tela do status."""

    @functools.wraps(view)
    def envolvida(request, *args, **kwargs):
        if not request.user.is_authenticated:
            return redirect("cadastro_conta")
        _sem_operador(request.user)
        fornecedor = cadastro.cadastro_do_usuario(request.user)
        if fornecedor is None:
            return redirect("cadastro_empresa")
        if not cadastro.editavel(fornecedor):
            return redirect("cadastro_fornecedor")
        return view(request, fornecedor, *args, **kwargs)

    return envolvida


# ─── Entrada e status ───


@require_GET
def para_pet_shops(request):
    """Mock 1 — o endereço próprio, enviado pela equipe. Não aparece na busca."""
    return render(request, "cadastro/entrada.html", {"ja_tem_cadastro": cadastro.cadastro_do_usuario(request.user)})


@never_cache
@require_GET
def cadastro_fornecedor(request):
    """A porta de "Começar cadastro" e de quem volta: a etapa certa, ou o status —
    rascunho pela metade (17), em análise (18), recusado (20)."""
    if not request.user.is_authenticated:
        return redirect("cadastro_conta")
    _sem_operador(request.user)
    fornecedor = cadastro.cadastro_do_usuario(request.user)
    if fornecedor is None:
        return redirect("cadastro_conta")
    if fornecedor.status in (Status.APROVADO, Status.PAUSADO):
        return redirect("agenda_do_dia")
    linhas, feitas = _etapas(fornecedor, None)
    contexto = {"fornecedor": fornecedor, "etapas": linhas}
    if fornecedor.status == Status.EM_ANALISE:
        return render(request, "cadastro/em_analise.html", {**contexto, "chave": _chave(fornecedor)})
    if fornecedor.status == Status.RECUSADO:
        return render(request, "cadastro/recusado.html", {**contexto, "motivo": cadastro.motivo_da_recusa(fornecedor)})
    proxima = cadastro.proxima_etapa(fornecedor, feitas)
    return render(
        request,
        "cadastro/continuar.html",
        {
            **contexto,
            "proxima_url": _url(proxima),
            "proxima_numero": cadastro.ORDEM.index(proxima) + 1,
            "proxima_titulo": cadastro.titulo(proxima, fornecedor.tipo),
        },
    )


@never_cache
@require_http_methods(["GET", "POST"])
def cadastro_cancelar_envio(request):
    """Mock 19 — a confirmação diz o que acontece (sai da fila da equipe)."""
    if not request.user.is_authenticated:
        return redirect("cadastro_conta")
    _sem_operador(request.user)
    fornecedor = cadastro.cadastro_do_usuario(request.user)
    if fornecedor is None or fornecedor.status != Status.EM_ANALISE:
        return redirect("cadastro_fornecedor")
    if request.method == "POST":
        try:
            cadastro.cancelar_envio(fornecedor)
        except cadastro.services.TransicaoDeStatusInvalida:
            return redirect("cadastro_fornecedor")
        messages.success(request, "O cadastro voltou a ser rascunho. Depois de editar, é só enviar de novo.")
        return redirect("cadastro_revisar")
    return render(request, "cadastro/cancelar_envio.html", {"fornecedor": fornecedor})


# ─── Passo 1: conta ───

# T-079: os termos para pet shops aceitos no passo 1 — a versão que a pessoa viu, até a
# empresa nascer no passo 2. Pela sessão, como o resto do que vai de uma tela à outra.
SESSAO_TERMOS_PET_SHOP = "cadastro_termos_pet_shop"


def _aceitar_no_passo_1(request):
    """"Ao continuar, você aceita os termos para pet shops e a política de privacidade."
    (§17.11.21 item 4, quadros 2 e 3): a política na hora; os termos, pela empresa — já,
    se o cadastro existe; senão, quando o passo 2 criar a empresa."""
    documento_id = documentos_legais.aceitar_no_cadastro(request.user)
    fornecedor = cadastro.cadastro_do_usuario(request.user)
    if fornecedor is not None:
        documentos_legais.aceitar_termos_da_empresa(request.user, fornecedor.empresa, documento_id)
    else:
        request.session[SESSAO_TERMOS_PET_SHOP] = documento_id



def _celular_mascarado(usuario):
    telefone = PerfilCliente.objects.filter(user=usuario).values_list("telefone", flat=True).first()
    if not telefone or len(telefone) < 4:
        return ""
    return f"({telefone[:2]}) •••••-{telefone[-4:]}"


@never_cache
@require_http_methods(["GET", "POST"])
def cadastro_conta(request):
    """Mocks 2 e 3. Os mesmos campos e erros de "Criar conta" do tutor; uma conta
    por celular — quem já tem conta entra com ela, e o pet shop fica na mesma conta
    (A11). Nenhuma tela revela se o celular ou o e-mail têm conta além do que o
    "Criar conta" do tutor já diz."""
    proximo = reverse("cadastro_fornecedor")
    if request.user.is_authenticated:
        _sem_operador(request.user)
        if request.method == "POST":
            _aceitar_no_passo_1(request)
            return redirect("cadastro_fornecedor" if cadastro.cadastro_do_usuario(request.user) else "cadastro_empresa")
        return render(
            request,
            "cadastro/conta_logado.html",
            _contexto(
                cadastro.cadastro_do_usuario(request.user),
                Etapa.CONTA,
                nome=request.user.get_full_name() or request.user.email,
                celular=_celular_mascarado(request.user),
            ),
        )
    # O mesmo limite do *"Criar conta"* do tutor, no MESMO contador (T-041, §16.6): o
    # formulário e o *"já tem conta"* são os mesmos, e uma porta irmã sem limite
    # contornaria o de lá.
    if request.method == "POST" and (
        minutos := limites.contar_tentativa(limites.Rota.CRIAR_CONTA, ip=limites.ip_do_cliente(request))
    ) is not None:
        formulario = FormularioCriarConta(initial={c: request.POST.get(c, "") for c in ("nome", "celular", "email")})
        contexto = _contexto(None, Etapa.CONTA, form=formulario, dica_senha=dica_da_senha(), next=proximo)
        contexto["muitas_tentativas"] = limites.mensagem(minutos)
        return render(request, "cadastro/conta.html", contexto, status=429)
    formulario = FormularioCriarConta(request.POST or None)
    ja_tem_conta = None
    if request.method == "POST" and formulario.is_valid():
        dados = formulario.cleaned_data
        try:
            usuario = criar_conta_tutor(dados["nome"], dados["celular"], dados["email"], dados["senha"])
        except ContaJaExiste as erro:
            ja_tem_conta = erro.campo
            request.session[SESSAO_ENTRAR_COM] = dados[erro.campo]
            formulario.add_error(erro.campo, MENSAGEM_JA_TEM_CONTA[erro.campo])
        else:
            login(request, usuario, backend=BACKEND)
            _aceitar_no_passo_1(request)
            return redirect("cadastro_empresa")
    return render(
        request,
        "cadastro/conta.html",
        _contexto(None, Etapa.CONTA, form=formulario, ja_tem_conta=ja_tem_conta, dica_senha=dica_da_senha(), next=proximo),
    )


# ─── Passo 2: empresa ───


def _valores_da_empresa(fornecedor):
    if fornecedor is None:
        return {}
    return {
        "tipo": fornecedor.tipo,
        "nome": fornecedor.nome,
        "razao_social": fornecedor.empresa.razao_social,
        "cnpj": cnpj_formatado(fornecedor.empresa.cnpj),
        "telefone": fornecedor.telefone_contato,
    }


@never_cache
@require_http_methods(["GET", "POST"])
def cadastro_empresa(request):
    """Mocks 5, 6 e 6b. Tipo primeiro, porque muda os passos 3, 4 e 6. CNPJ inválido
    ou já cadastrado é recusado no campo (A8)."""
    if not request.user.is_authenticated:
        return redirect("cadastro_conta")
    _sem_operador(request.user)
    fornecedor = cadastro.cadastro_do_usuario(request.user)
    if fornecedor is not None and not cadastro.editavel(fornecedor):
        return redirect("cadastro_fornecedor")
    erros = {}
    valores = _valores_da_empresa(fornecedor)
    if request.method == "POST":
        valores = {campo: request.POST.get(campo, "")[:300] for campo in ("tipo", "nome", "razao_social", "cnpj", "telefone")}
        if fornecedor is not None and not cadastro.tipo_pode_mudar(fornecedor):
            valores["tipo"] = request.POST.get("tipo") or fornecedor.tipo
        dados = cadastro.DadosDaEmpresa(**valores)
        try:
            if fornecedor is None:
                novo = cadastro.iniciar_cadastro(request.user, dados)
                if (documento_id := request.session.pop(SESSAO_TERMOS_PET_SHOP, None)) is not None:
                    documentos_legais.aceitar_termos_da_empresa(request.user, novo.empresa, documento_id)
            else:
                cadastro.salvar_empresa(fornecedor, dados, membro=cadastro.membro_dono(request.user))
        except cadastro.DadoRecusado as recusa:
            erros = recusa.erros
        except cadastro.CadastroSoLeitura:
            return redirect("cadastro_fornecedor")
        else:
            return _seguir(request, Etapa.EMPRESA)
    return render(
        request,
        "cadastro/empresa.html",
        _contexto(
            fornecedor,
            Etapa.EMPRESA,
            valores=valores,
            erros=erros,
            tipos=Fornecedor.Tipo.choices,
            tipo_travado=fornecedor is not None and not cadastro.tipo_pode_mudar(fornecedor),
            mensagem_tipo_travado=cadastro.MENSAGEM_TIPO_TRAVADO,
        ),
    )


# ─── Passo 3: onde atende ───


def _resumo_do_cep(preenchimento):
    cidade = preenchimento.cidade
    bairro = preenchimento.regiao.nome if preenchimento.motivo == Motivo.RECONHECIDO and preenchimento.regiao else ""
    return {
        "rua": preenchimento.logradouro,
        "bairro": bairro or preenchimento.bairro_viacep,
        "cidade": cidade.nome if cidade else "",
        "uf": cidade.uf if cidade else "",
    }


def _consultar_cep(cep):
    """`(preenchimento, None)` ou `(None, mensagem)` — as recusas do CEP do tutor
    (`marca-identidade.md` §6.7). A loja fora das cidades atendidas não entra: o
    tutor de lá não existe na busca."""
    try:
        preenchimento = preencher_por_cep(cep)
    except CepInvalido:
        return None, MENSAGEM_CEP_INVALIDO
    if preenchimento.motivo == Motivo.FORA_DAS_FAIXAS:
        return None, MENSAGEM_CEP_FORA_DAS_REGIOES
    if preenchimento.motivo == Motivo.INEXISTENTE:
        return None, MENSAGEM_CEP_NAO_ENCONTRADO
    return preenchimento, None


def _cep_formatado(cep):
    return f"{cep[:5]}-{cep[5:]}" if len(cep) == 8 else cep


def _onde_atende_loja(request, fornecedor):
    """Mock 7 — o endereço da loja pelo CEP, em dois passos como o do tutor: o CEP
    consulta e abre o resto; salvar consulta de novo (o servidor decide a região,
    nunca o navegador). O CEP vai no corpo do POST, nunca na URL (§16.3)."""
    contexto = {"loja": True, "erros": {}}
    if request.method != "POST":
        if fornecedor.endereco_cep:
            contexto.update(
                etapa_cep=False,
                cep=_cep_formatado(fornecedor.endereco_cep),
                resumo={"rua": "", "bairro": fornecedor.endereco_bairro_texto, "cidade": "", "uf": ""},
                pede_rua=True,
                valores={
                    "logradouro": fornecedor.endereco_logradouro,
                    "numero": fornecedor.endereco_numero,
                    "complemento": fornecedor.endereco_complemento,
                },
                ja_salvo=True,
            )
        else:
            contexto.update(etapa_cep=True, cep="")
        return None, contexto
    cep = request.POST.get("cep", "")[:32]
    trocou = normalizar_cep(cep) != normalizar_cep(request.POST.get("cep_consultado", "")[:32])
    preenchimento, erro = _consultar_cep(cep)
    if erro:
        return None, {**contexto, "etapa_cep": True, "cep": cep, "erro_cep": erro}
    valores = {campo: request.POST.get(campo, "")[:300] for campo in ("logradouro", "numero", "complemento")}
    if preenchimento.logradouro and not valores["logradouro"]:
        valores["logradouro"] = preenchimento.logradouro
    contexto.update(
        etapa_cep=False,
        cep=_cep_formatado(preenchimento.cep),
        resumo=_resumo_do_cep(preenchimento),
        pede_rua=preenchimento.pede_rua,
        valores=valores,
    )
    if request.POST.get("passo") != "salvar" or trocou:
        return None, contexto
    endereco = cadastro.EnderecoDaLoja(
        cep=preenchimento.cep,
        logradouro=preenchimento.logradouro or valores["logradouro"],
        numero=valores["numero"],
        complemento=valores["complemento"],
        bairro_texto=preenchimento.bairro_viacep,
    )
    try:
        cadastro.salvar_endereco_da_loja(fornecedor, endereco)
    except cadastro.DadoRecusado as recusa:
        contexto["erros"] = recusa.erros
        return None, contexto
    return True, contexto


def _onde_atende_movel(request, fornecedor):
    """Mocks 8, 8b e 8c — por cidade, a cidade inteira ou só alguns bairros; o
    formulário é o mesmo de "O que atendo" (`catalogo/_cidades.html`)."""
    faltas = []
    area = area_declarada(fornecedor, AtendimentoRegiao.Tipo.ATENDIMENTO_MOVEL)
    if request.method == "POST":
        escolhas = _ler_bairros(request.POST, "movel")
        try:
            cadastro.salvar_area_do_movel(fornecedor, escolhas)
        except AreaIncompleta as erro:
            faltas = erro.faltas
            area = escolhas
        else:
            return True, {}
    return None, {"loja": False, "faltas": faltas, "cidades": _cidades_com_escolha(area)}


@never_cache
@require_http_methods(["GET", "POST"])
@_etapa_do_cadastro
def cadastro_onde_atende(request, fornecedor):
    try:
        if fornecedor.tipo == Fornecedor.Tipo.FIXO:
            salvo, extra = _onde_atende_loja(request, fornecedor)
        else:
            salvo, extra = _onde_atende_movel(request, fornecedor)
    except cadastro.CadastroSoLeitura:
        return redirect("cadastro_fornecedor")
    if salvo:
        return _seguir(request, Etapa.ONDE_ATENDE)
    return render(request, "cadastro/onde_atende.html", _contexto(fornecedor, Etapa.ONDE_ATENDE, **extra))


# ─── Passo 4: equipe e vans ───


def _rotulo_de_dirige(fornecedor):
    """No Pet Shop quem dirige é do taxi dog; no Pet Móvel, da van (G134)."""
    return "Dirige o taxi dog" if fornecedor.tipo == Fornecedor.Tipo.FIXO else "Dirige a van"


def _rotulo_da_funcao(fornecedor, pessoa):
    partes = []
    if pessoa.atende:
        partes.append("Atende")
    if pessoa.dirige:
        dirige = _rotulo_de_dirige(fornecedor)
        partes.append(dirige[0].lower() + dirige[1:] if partes else dirige)
    return " e ".join(partes)


def _equipe(fornecedor):
    pessoas = [
        {"obj": p, "funcao": _rotulo_da_funcao(fornecedor, p)}
        for p in Profissional.objects.filter(fornecedor=fornecedor, ativo=True).order_by("criado_em", "id")
    ]
    vans = list(Van.objects.filter(fornecedor=fornecedor, ativa=True).order_by("criado_em", "id"))
    return pessoas, vans


def _funcoes(fornecedor, valores):
    """As caixas da pessoa — pode marcar as duas (G134): `(campo, rótulo, marcada)`.
    Pessoa nova começa com "Atende" marcado."""
    def marcada(campo):
        return valores.get(campo, False) if "atende" in valores else campo == "atende"

    return [(campo, rotulo, marcada(campo)) for campo, rotulo in (("atende", "Atende"), ("dirige", _rotulo_de_dirige(fornecedor)))]


def _valores_da_pessoa(post, campos=("nome",)):
    valores = {campo: post.get(campo, "")[:200] for campo in campos}
    valores["atende"] = post.get("atende") == "on"
    valores["dirige"] = post.get("dirige") == "on"
    return valores


@never_cache
@require_http_methods(["GET", "POST"])
@_etapa_do_cadastro
def cadastro_equipe(request, fornecedor):
    """Mocks 9, 10 e 11. A pessoa atende, dirige ou as duas coisas (§3.2, G134);
    no Pet Móvel, vans (só o apelido), quem atende e quem dirige. "Continuar"
    trava até ter o mínimo."""
    erros = {}
    valores = {}
    if request.method == "POST":
        acao = request.POST.get("acao")
        valores = _valores_da_pessoa(request.POST, ("nome", "apelido"))
        if acao != "pessoa":  # as caixas só valem para o formulário da pessoa
            del valores["atende"], valores["dirige"]
        try:
            if acao == "pessoa":
                cadastro.adicionar_pessoa(
                    fornecedor, valores["nome"], atende=valores["atende"], dirige=valores["dirige"]
                )
                messages.success(request, f"{valores['nome'].strip()} entrou na equipe.")
            elif acao == "van":
                cadastro.adicionar_van(fornecedor, valores["apelido"])
                messages.success(request, f"{valores['apelido'].strip()} cadastrada.")
            elif acao == "continuar":
                if not cadastro.faltas_da_equipe(fornecedor):
                    return _seguir(request, Etapa.EQUIPE)
            else:
                raise Http404
        except cadastro.DadoRecusado as recusa:
            erros = {f"{acao}_{campo}": mensagem for campo, mensagem in recusa.erros.items()}
        except cadastro.CadastroSoLeitura:
            return redirect("cadastro_fornecedor")
        else:
            if acao != "continuar":
                return redirect("cadastro_equipe")
    pessoas, vans = _equipe(fornecedor)
    return render(
        request,
        "cadastro/equipe.html",
        _contexto(
            fornecedor,
            Etapa.EQUIPE,
            pessoas=pessoas,
            vans=vans,
            funcoes=_funcoes(fornecedor, valores),
            faltas=cadastro.faltas_da_equipe(fornecedor),
            erros=erros,
            valores=valores,
        ),
    )


def _do_cadastro(modelo, fornecedor, valor):
    """A pessoa ou a van do PRÓPRIO cadastro, pelo `uuid` (§4.2); de outro, 404 (§16.1)."""
    try:
        chave = uuid.UUID(str(valor))
    except ValueError:
        raise Http404 from None
    objeto = modelo.objects.filter(fornecedor=fornecedor, uuid=chave).first()
    if objeto is None:
        raise Http404
    return objeto


@never_cache
@require_http_methods(["GET", "POST"])
@_etapa_do_cadastro
def cadastro_editar_pessoa(request, fornecedor, pessoa_uuid):
    pessoa = _do_cadastro(Profissional, fornecedor, pessoa_uuid)
    erros = {}
    valores = {"nome": pessoa.nome, "atende": pessoa.atende, "dirige": pessoa.dirige}
    if request.method == "POST":
        try:
            if request.POST.get("acao") == "remover":
                cadastro.remover_pessoa(fornecedor, pessoa)
                messages.success(request, f"{pessoa.nome} saiu da equipe.")
            else:
                valores = _valores_da_pessoa(request.POST)
                cadastro.editar_pessoa(
                    fornecedor, pessoa, valores["nome"], atende=valores["atende"], dirige=valores["dirige"]
                )
        except cadastro.DadoRecusado as recusa:
            erros = recusa.erros
        except cadastro.CadastroSoLeitura:
            return redirect("cadastro_fornecedor")
        else:
            return redirect("cadastro_equipe")
    return render(
        request,
        "cadastro/editar_pessoa.html",
        _contexto(fornecedor, Etapa.EQUIPE, pessoa=pessoa, valores=valores, erros=erros, funcoes=_funcoes(fornecedor, valores)),
    )


@never_cache
@require_http_methods(["GET", "POST"])
@_etapa_do_cadastro
def cadastro_editar_van(request, fornecedor, van_uuid):
    van = _do_cadastro(Van, fornecedor, van_uuid)
    erros = {}
    valores = {"apelido": van.apelido}
    if request.method == "POST":
        try:
            if request.POST.get("acao") == "remover":
                cadastro.remover_van(fornecedor, van)
                messages.success(request, f"{van.apelido} removida.")
            else:
                valores = {"apelido": request.POST.get("apelido", "")[:200]}
                cadastro.editar_van(fornecedor, van, valores["apelido"])
        except cadastro.DadoRecusado as recusa:
            erros = recusa.erros
        except cadastro.CadastroSoLeitura:
            return redirect("cadastro_fornecedor")
        else:
            return redirect("cadastro_equipe")
    return render(request, "cadastro/editar_van.html", _contexto(fornecedor, Etapa.EQUIPE, van=van, valores=valores, erros=erros))


# ─── Passos 5 e 6: catálogo e horários (podem ficar para depois) ───


@never_cache
@require_GET
@_etapa_do_cadastro
def cadastro_catalogo(request, fornecedor):
    """Mock 12 — "Montar o catálogo agora" abre o catálogo do painel; "Fazer
    depois da aprovação" segue."""
    return render(
        request,
        "cadastro/depois.html",
        _contexto(
            fornecedor,
            Etapa.CATALOGO,
            feito=cadastro.tem_catalogo(fornecedor),
            url_agora=f"{reverse('catalogo_servicos')}?unidade={fornecedor.uuid}",
            url_seguir=_url(Etapa.HORARIOS),
        ),
    )


@never_cache
@require_GET
@_etapa_do_cadastro
def cadastro_horarios(request, fornecedor):
    """O passo 6 é igual ao 5, abrindo Vagas e horários."""
    return render(
        request,
        "cadastro/depois.html",
        _contexto(
            fornecedor,
            Etapa.HORARIOS,
            feito=cadastro.tem_horarios(fornecedor),
            url_agora=f"{reverse('vagas_e_horarios')}?unidade={fornecedor.uuid}",
            url_seguir=_url(Etapa.CHAVE_PIX),
        ),
    )


# ─── Passo 7: chave Pix ───


def _chave(fornecedor):
    chave = fornecedor.empresa.chave_pix
    if not chave:
        return None
    return {"tipo": ROTULOS[tipo_da_chave(chave)], "valor": chave_para_exibir(chave)}


@never_cache
@require_http_methods(["GET", "POST"])
@_etapa_do_cadastro
def cadastro_chave_pix(request, fornecedor):
    """Mocks 13 e 14 — tipos aceitos: CNPJ, e-mail, celular e aleatória; chave de
    CPF é recusada no campo. A confirmação é obrigatória."""
    chave = fornecedor.empresa.chave_pix
    tipo = tipo_da_chave(chave)
    valores = {"tipo": tipo.value if tipo else "", "chave": chave_para_exibir(chave), "confirmo": bool(chave)}
    erros = {}
    if request.method == "POST":
        valores = {
            "tipo": request.POST.get("tipo", "")[:20],
            "chave": request.POST.get("chave", "")[:120],
            "confirmo": request.POST.get("confirmo") == "sim",
        }
        try:
            cadastro.salvar_chave_pix(
                fornecedor,
                valores["tipo"],
                valores["chave"],
                valores["confirmo"],
                membro=cadastro.membro_dono(request.user),
            )
        except cadastro.DadoRecusado as recusa:
            erros = recusa.erros
        except cadastro.CadastroSoLeitura:
            return redirect("cadastro_fornecedor")
        else:
            return _seguir(request, Etapa.CHAVE_PIX)
    return render(
        request,
        "cadastro/chave_pix.html",
        _contexto(
            fornecedor,
            Etapa.CHAVE_PIX,
            valores=valores,
            erros=erros,
            tipos=[(t.value, ROTULOS[t]) for t in TipoDeChave],
        ),
    )


# ─── Passo 8: revisar e enviar ───


def _resumo_onde_atende(fornecedor):
    if fornecedor.tipo == Fornecedor.Tipo.FIXO:
        if not fornecedor.endereco_logradouro:
            return ""
        partes = [f"{fornecedor.endereco_logradouro}, {fornecedor.endereco_numero}"]
        if fornecedor.endereco_bairro_texto:
            partes.append(fornecedor.endereco_bairro_texto)
        if fornecedor.endereco_regiao_id:
            regiao = fornecedor.endereco_regiao
            cidade = regiao.pai if regiao.pai_id else regiao
            partes.append(cidade.nome)
        return " · ".join(partes)
    linhas = []
    area = area_declarada(fornecedor, AtendimentoRegiao.Tipo.ATENDIMENTO_MOVEL)
    for linha in _cidades_com_escolha(area):
        if linha["inteira"]:
            linhas.append(f"{linha['cidade'].nome} inteira")
        elif linha["bairros"]:
            quantos = len(linha["bairros"])
            linhas.append(f"{linha['cidade'].nome}: {quantos} bairro{'s' if quantos != 1 else ''}")
    return " · ".join(linhas)


def _resumo_equipe(fornecedor):
    pessoas, vans = _equipe(fornecedor)
    partes = []
    if vans:
        partes.append(", ".join(v.apelido for v in vans))
    o_que = "o taxi dog" if fornecedor.tipo == Fornecedor.Tipo.FIXO else "a van"
    grupos = (
        ((True, False), "atende", "atendem"),
        ((True, True), f"atende e dirige {o_que}", f"atendem e dirigem {o_que}"),
        ((False, True), f"dirige {o_que}", f"dirigem {o_que}"),
    )
    for funcoes, singular, plural in grupos:
        nomes = [p["obj"].nome for p in pessoas if (p["obj"].atende, p["obj"].dirige) == funcoes]
        if nomes:
            partes.append(f"{_lista(nomes)} ({singular if len(nomes) == 1 else plural})")
    return " · ".join(partes)


def _lista(nomes):
    return nomes[0] if len(nomes) == 1 else f"{', '.join(nomes[:-1])} e {nomes[-1]}"


@never_cache
@require_http_methods(["GET", "POST"])
@_etapa_do_cadastro
def cadastro_revisar(request, fornecedor):
    """Mocks 15 e 16 — cada bloco com o estado e "Editar". Faltando obrigatória, o
    "Enviar para análise" fica desativado e diz o que falta."""
    if request.method == "POST":
        try:
            cadastro.enviar(fornecedor)
        except cadastro.CadastroIncompleto:
            pass
        except cadastro.CadastroSoLeitura:
            return redirect("cadastro_fornecedor")
        else:
            return redirect("cadastro_fornecedor")
    feitas = cadastro.etapas_feitas(fornecedor)
    return render(
        request,
        "cadastro/revisar.html",
        _contexto(
            fornecedor,
            Etapa.REVISAR,
            faltas=cadastro.faltas_para_enviar(fornecedor, feitas),
            blocos=_blocos_da_revisao(fornecedor, feitas),
            motivo=cadastro.motivo_da_recusa(fornecedor) if fornecedor.status == Status.RECUSADO else "",
        ),
    )


def _blocos_da_revisao(fornecedor, feitas):
    """Um bloco por etapa (mocks 15, 16): título, estado, resumo e o link de editar."""
    empresa = fornecedor.empresa
    chave = _chave(fornecedor)
    faltas_equipe = cadastro.faltas_da_equipe(fornecedor)

    def bloco(etapa, feito, conteudo, sem):
        if feito:
            estado = "Feito"
        else:
            estado = "Depois" if etapa in cadastro.OPCIONAIS else "Falta"
        return {
            "titulo": cadastro.titulo(etapa, fornecedor.tipo),
            "estado": estado,
            "url": _url(etapa),
            "conteudo": conteudo if feito else sem,
        }

    return [
        bloco(
            Etapa.EMPRESA,
            True,
            f"{fornecedor.nome} · {'Pet Móvel' if fornecedor.tipo == Fornecedor.Tipo.MOVEL else 'Pet Shop'} · "
            f"{empresa.razao_social} · CNPJ {cnpj_formatado(empresa.cnpj)} · Contato {fornecedor.telefone_contato}",
            "",
        ),
        bloco(Etapa.ONDE_ATENDE, feitas[Etapa.ONDE_ATENDE], _resumo_onde_atende(fornecedor), "Ainda não informado."),
        bloco(
            Etapa.EQUIPE,
            feitas[Etapa.EQUIPE],
            _resumo_equipe(fornecedor),
            "Falta: " + " e ".join(faltas_equipe) + ".",
        ),
        bloco(
            Etapa.CATALOGO,
            feitas[Etapa.CATALOGO],
            "Catálogo montado.",
            "Fica para depois da aprovação. Sem catálogo, o pet shop não aparece na busca.",
        ),
        bloco(Etapa.HORARIOS, feitas[Etapa.HORARIOS], "Abertos.", "Ficam para depois da aprovação."),
        bloco(
            Etapa.CHAVE_PIX,
            feitas[Etapa.CHAVE_PIX],
            f"{chave['tipo']} · {chave['valor']} · Conta da empresa {empresa.razao_social} · confirmada" if chave else "",
            "Ainda não informada.",
        ),
    ]
