"""Back-office da dona — as ações (`docs/arch/telas.md` §17.11.19 D, E; §17.11.18 —
T-072; `painel-equipe.html` P7–P14, P16, P17, T6, T7).

Aprovar e recusar o cadastro, aprovar e recusar a mudança pendente (chave Pix, CNPJ,
endereço da loja), pausar e reativar, e gerar o link de senha nova de um tutor ou
dono. **O Django Admin fica só para emergência** (E21).

- **A porta é `exige_superusuario`** — a mesma do painel da equipe: tutor, dono e
  `OPERADOR` levam 403 em toda URL daqui, GET ou POST. Os serviços chamados são
  "da equipe, sem escopo de empresa" (`fornecedores.mudancas`, `definir_coordenada`):
  esta camada é a que confere quem é.
- **Toda ação tem confirmação** (E24): o botão da ficha leva a uma página que diz o
  efeito; só o POST dela age. A página de confirmação **não** se atualiza sozinha —
  a de cada minuto apagaria o motivo no meio da digitação.
- **Quem escreve é o serviço**, que trava a linha e grava a `AcaoAdministrativa` na
  mesma transação (D20). Ação recusada pelo serviço volta à confirmação com a
  mensagem e *"Nada foi alterado"* (P13).
- **A dona aprova o que viu:** a confirmação manda de volta a chave e a razão social
  que mostrou (cadastro) ou o valor pendente (`esperado`, mudança) — se mudou no
  meio, o serviço recusa.
"""

import logging

from django.contrib import messages
from django.http import Http404
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_GET, require_http_methods

from contas import limites
from contas.acesso import exige_superusuario
from contas.conta_tutor import (
    caminho_da_senha_nova,
    conta_para_link_da_equipe,
    usuario_do_link,
)
from contas.forms import MENSAGEM_SENHA_INCORRETA, FormularioConfirmarSenha
from contas.models import PerfilCliente
from fornecedores import mudancas, services
from fornecedores.cadastro import EnderecoDaLoja, tem_catalogo, tem_horarios
from fornecedores.chave_pix import (
    ROTULOS,
    chave_para_exibir,
    cnpj_formatado,
    tipo_da_chave,
)
from fornecedores.models import AcaoAdministrativa, Fornecedor
from nucleo.tempo import agora

from .services import backoffice, clientes_da_equipe, movimentado

logger = logging.getLogger(__name__)

Status = Fornecedor.Status
Mudanca = AcaoAdministrativa.Mudanca

MENSAGEM_MOTIVO_DA_RECUSA = "Escreva o motivo para recusar."
MENSAGEM_MOTIVO_DA_PAUSA = "Escreva o motivo para pausar."
MENSAGEM_NADA_ALTERADO = "Nada foi alterado."
MENSAGEM_CONTA_NAO_ACHADA = (
    "Nenhuma conta de tutor ou dono com esse e-mail ou celular. Confira o que foi digitado. "
    "Login da equipe do pet shop não recebe link: quem troca a senha dele é o dono."
)
MOTIVO_MAX_CARACTERES = 500

_MUDANCAS_DA_URL = {
    "chave-pix": Mudanca.CHAVE_PIX,
    "cnpj": Mudanca.CNPJ,
    "endereco": Mudanca.ENDERECO,
}
_URL_DA_MUDANCA = {valor: chave for chave, valor in _MUDANCAS_DA_URL.items()}


# ─── Apoio ───


def _contexto(aba, *, atualiza=True, **extra):
    return {
        "aba": aba,
        "atualizado_em": agora(),
        "sem_atualizar": not atualiza,
        "contagens": backoffice.contagens(),
        **extra,
    }


def _fornecedor(fornecedor_uuid):
    return get_object_or_404(
        Fornecedor.objects.select_related("empresa", "endereco_regiao__pai"),
        uuid=fornecedor_uuid,
    )


def _motivo(request):
    return (request.POST.get("motivo") or "").strip()[:MOTIVO_MAX_CARACTERES]


def _chave(empresa_chave):
    if not empresa_chave:
        return None
    tipo = tipo_da_chave(empresa_chave)
    return {
        "tipo": ROTULOS[tipo] if tipo else "",
        "valor": chave_para_exibir(empresa_chave),
    }


def _ficha(fornecedor):
    """Os blocos da ficha (P9, P12, P16, P17)."""
    movel = fornecedor.tipo == Fornecedor.Tipo.MOVEL
    return {
        "fornecedor": fornecedor,
        "movel": movel,
        "cnpj": cnpj_formatado(fornecedor.empresa.cnpj),
        "donos": backoffice.donos(fornecedor),
        "cidade_da_loja": backoffice.cidade_da_loja(fornecedor),
        "cidades": backoffice.onde_atende_o_movel(fornecedor) if movel else [],
        "equipe": backoffice.equipe_e_vans(fornecedor),
        "chave": _chave(fornecedor.empresa.chave_pix),
        "tem_catalogo": tem_catalogo(fornecedor),
        "tem_horarios": tem_horarios(fornecedor),
        "historico": backoffice.historico(fornecedor),
        "aprovacao": backoffice.ultima_acao(
            fornecedor, AcaoAdministrativa.Acao.APROVAR
        ),
        "pausa": backoffice.ultima_acao(fornecedor, AcaoAdministrativa.Acao.PAUSAR)
        if fornecedor.status == Status.PAUSADO
        else None,
        "mudancas_pendentes": [
            {"m": m, "url": _URL_DA_MUDANCA[m.mudanca]}
            for m in (backoffice.mudanca_pendente(fornecedor, tipo) for tipo in Mudanca)
            if m is not None
        ],
    }


def _falta_para_a_busca(fornecedor):
    """*"Falta: catálogo, vagas."* (P12) — vaga aberta não é condição para aparecer
    (A6), mas sem ela o tutor não marca nada; o texto diz as duas coisas."""
    faltas = []
    if not tem_catalogo(fornecedor):
        faltas.append("catálogo")
    if not tem_horarios(fornecedor):
        faltas.append("vagas")
    return faltas


# ─── As listas ───


@never_cache
@exige_superusuario
@require_GET
def cadastros(request):
    """P8 — cadastros em análise, do mais antigo para o mais novo."""
    linhas = [
        {"fornecedor": f, "onde_atende": backoffice.resumo_de_onde_atende(f)}
        for f in backoffice.cadastros_em_analise()
    ]
    return render(
        request, "equipe/cadastros.html", _contexto("cadastros", linhas=linhas)
    )


@never_cache
@exige_superusuario
@require_GET
def mudancas_pendentes(request):
    """P14 · T7 — chave Pix, CNPJ e endereço da loja, o atual e o novo lado a lado."""
    linhas = [
        {"m": m, "url": _URL_DA_MUDANCA[m.mudanca], **_lado_a_lado(m)}
        for m in backoffice.mudancas_pendentes()
    ]
    return render(request, "equipe/mudancas.html", _contexto("mudancas", linhas=linhas))


@never_cache
@exige_superusuario
@require_GET
def fornecedores(request):
    """Fornecedores aprovados e pausados, cada um levando à ficha (pausar e reativar)."""
    linhas = [
        {"fornecedor": f, "onde_atende": backoffice.resumo_de_onde_atende(f)}
        for f in backoffice.fornecedores_por_status(Status.PAUSADO, Status.APROVADO)
    ]
    linhas.sort(
        key=lambda linha: (
            linha["fornecedor"].status != Status.PAUSADO,
            linha["fornecedor"].nome,
        )
    )
    return render(
        request, "equipe/fornecedores.html", _contexto("fornecedores", linhas=linhas)
    )


@never_cache
@exige_superusuario
@require_GET
def ficha(request, fornecedor_uuid):
    """P9, P12 (em análise) · P15, P17, T8 (aprovado, pausado) — a ficha com as
    ações do status atual. O *"Movimentado pelo app"* (T-073, E23) só aparece em
    quem já foi aprovado: antes disso não há reserva."""
    fornecedor = _fornecedor(fornecedor_uuid)
    aba = "cadastros" if fornecedor.status == Status.EM_ANALISE else "fornecedores"
    extra = {}
    if fornecedor.status in (Status.APROVADO, Status.PAUSADO):
        periodo = movimentado.periodo_da_url(request.GET.get("movimentado", ""))
        extra = {
            "movimentado": movimentado.movimentado(fornecedor, periodo),
            "seletor_movimentado": _seletor_do_movimentado(request, periodo),
        }
    return render(request, "equipe/ficha.html", _contexto(aba, **_ficha(fornecedor), **extra))


def _seletor_do_movimentado(request, escolhido):
    """*"7 dias · 30 dias · Mês"* (P15): cada opção troca só o próprio parâmetro."""
    opcoes = []
    for chave, rotulo in movimentado.PERIODOS.items():
        parametros = request.GET.copy()
        parametros["movimentado"] = chave
        opcoes.append({"rotulo": rotulo, "url": f"?{parametros.urlencode()}", "escolhido": chave == escolhido})
    return opcoes


# ─── A ficha do cliente (P19) ───


@never_cache
@exige_superusuario
@require_GET
def ficha_do_cliente(request, cliente_uuid):
    """P19 — pets, reservas e pet shops usados; o telefone completo só aqui (P18).
    Bloquear é step 2 (D19): a ficha não tem ação."""
    cliente = get_object_or_404(PerfilCliente.objects.select_related("user"), uuid=cliente_uuid)
    # Rastro de quem abriu o contato completo de um tutor (§16.6, como o link de
    # senha da T-072): ator e uuid, nunca o contato. WARNING: sem `LOGGING` no
    # settings, INFO não sai.
    logger.warning("Ficha do cliente aberta: cliente=%s por=%s", cliente.uuid, request.user.uuid)
    return render(request, "equipe/ficha_cliente.html", _contexto("clientes", ficha=clientes_da_equipe.ficha(cliente)))


# ─── Aprovar e recusar o cadastro (A7, A9, A13) ───


def _confirmacao(request, fornecedor, acao, **extra):
    contexto = _contexto(
        "cadastros" if fornecedor.status == Status.EM_ANALISE else "fornecedores",
        atualiza=False,
        acao=acao,
        **_ficha(fornecedor),
        **extra,
    )
    return render(request, "equipe/confirmar.html", contexto)


@never_cache
@exige_superusuario
@require_http_methods(["GET", "POST"])
def aprovar(request, fornecedor_uuid):
    """P12 — a confirmação diz o efeito (e-mail ao dono e o que falta para a busca).
    No Pet Shop, a dona digita a coordenada da loja (A9) — gravada na MESMA
    transação da aprovação."""
    fornecedor = _fornecedor(fornecedor_uuid)
    loja = fornecedor.tipo == Fornecedor.Tipo.FIXO
    valores = {
        "latitude": ""
        if fornecedor.endereco_latitude is None
        else str(fornecedor.endereco_latitude).replace(".", ","),
        "longitude": ""
        if fornecedor.endereco_longitude is None
        else str(fornecedor.endereco_longitude).replace(".", ","),
    }
    erros, erro = {}, ""
    if request.method == "POST":
        valores = {
            campo: (request.POST.get(campo) or "").strip()[:20]
            for campo in ("latitude", "longitude")
        }
        coordenada = (
            {"latitude": valores["latitude"], "longitude": valores["longitude"]}
            if loja
            else {}
        )
        try:
            services.aprovar(
                fornecedor,
                ator=request.user,
                url_base=request.build_absolute_uri("/"),
                conferido=(
                    request.POST.get("chave_conferida", ""),
                    request.POST.get("razao_conferida", ""),
                ),
                **coordenada,
            )
        except services.CoordenadaRecusada as recusa:
            erros[recusa.campo or "latitude"] = str(recusa)
        except services.TransicaoDeStatusInvalida as recusa:
            erro = str(recusa)
        else:
            messages.success(
                request,
                f"{fornecedor.nome}: cadastro aprovado. O dono recebe o aviso por e-mail.",
            )
            return redirect("equipe_ficha", fornecedor_uuid=fornecedor.uuid)
        fornecedor = _fornecedor(fornecedor_uuid)
    return _confirmacao(
        request,
        fornecedor,
        "aprovar",
        loja=loja,
        valores=valores,
        erros=erros,
        erro=erro,
        faltas_para_a_busca=_falta_para_a_busca(fornecedor),
        nada_alterado=MENSAGEM_NADA_ALTERADO if (erro or erros) else "",
    )


@never_cache
@exige_superusuario
@require_http_methods(["GET", "POST"])
def recusar(request, fornecedor_uuid):
    """P10, P11 — o motivo é obrigatório e é o texto que o dono vê, com *"Corrigir e
    reenviar"*."""
    fornecedor = _fornecedor(fornecedor_uuid)
    motivo, erros, erro = "", {}, ""
    if request.method == "POST":
        motivo = _motivo(request)
        if not motivo:
            erros["motivo"] = MENSAGEM_MOTIVO_DA_RECUSA
        else:
            try:
                services.recusar(
                    fornecedor,
                    ator=request.user,
                    motivo=motivo,
                    url_base=request.build_absolute_uri("/"),
                )
            except services.TransicaoDeStatusInvalida as recusa:
                erro = str(recusa)
            else:
                messages.success(
                    request,
                    f"{fornecedor.nome}: cadastro recusado. O dono vê o motivo no painel.",
                )
                return redirect("equipe_cadastros")
        fornecedor = _fornecedor(fornecedor_uuid)
    return _confirmacao(
        request,
        fornecedor,
        "recusar",
        motivo=motivo,
        erros=erros,
        erro=erro,
        nada_alterado=MENSAGEM_NADA_ALTERADO if erro else "",
    )


# ─── Pausar e reativar (D18) ───


@never_cache
@exige_superusuario
@require_http_methods(["GET", "POST"])
def pausar(request, fornecedor_uuid):
    """P16 — o impacto (*"{N} reservas futuras e {M} aguardando Pix continuam
    valendo"*) e o motivo, que o dono vê. Pausar não mexe em reserva nenhuma."""
    fornecedor = _fornecedor(fornecedor_uuid)
    motivo, erros, erro = "", {}, ""
    if request.method == "POST":
        motivo = _motivo(request)
        if not motivo:
            erros["motivo"] = MENSAGEM_MOTIVO_DA_PAUSA
        else:
            try:
                services.pausar(fornecedor, ator=request.user, motivo=motivo)
            except services.TransicaoDeStatusInvalida as recusa:
                erro = str(recusa)
            else:
                messages.success(
                    request,
                    f"{fornecedor.nome}: pausado. As reservas já marcadas continuam.",
                )
                return redirect("equipe_ficha", fornecedor_uuid=fornecedor.uuid)
        fornecedor = _fornecedor(fornecedor_uuid)
    return _confirmacao(
        request,
        fornecedor,
        "pausar",
        motivo=motivo,
        erros=erros,
        erro=erro,
        impacto=backoffice.impacto_da_pausa(fornecedor),
        nada_alterado=MENSAGEM_NADA_ALTERADO if erro else "",
    )


@never_cache
@exige_superusuario
@require_http_methods(["GET", "POST"])
def reativar(request, fornecedor_uuid):
    """P17 — *"Reativar"* volta a receber reservas novas."""
    fornecedor = _fornecedor(fornecedor_uuid)
    erro = ""
    if request.method == "POST":
        try:
            services.reativar(fornecedor, ator=request.user)
        except services.TransicaoDeStatusInvalida as recusa:
            erro = str(recusa)
        else:
            messages.success(
                request,
                f"{fornecedor.nome}: reativado. Volta a receber reservas novas.",
            )
            return redirect("equipe_ficha", fornecedor_uuid=fornecedor.uuid)
        fornecedor = _fornecedor(fornecedor_uuid)
    return _confirmacao(
        request,
        fornecedor,
        "reativar",
        erro=erro,
        nada_alterado=MENSAGEM_NADA_ALTERADO if erro else "",
    )


# ─── Mudança pendente (B13, B15, C16, C17) ───


def _lado_a_lado(m):
    """O atual e o novo como a dona confere: a chave legível com o tipo, o CNPJ
    formatado, o endereço numa linha."""
    if m.mudanca == Mudanca.CHAVE_PIX:
        return {"atual": _chave(m.atual), "novo": _chave(m.novo)}
    if m.mudanca == Mudanca.CNPJ:
        return {
            "atual": {"valor": cnpj_formatado(m.atual)},
            "novo": {"valor": cnpj_formatado(m.novo)},
        }
    return {
        "atual": {"valor": _endereco_em_linha(m.atual)} if m.atual else None,
        "novo": {"valor": _endereco_em_linha(m.novo)},
    }


def _endereco_em_linha(endereco):
    partes = [f"{endereco.logradouro}, {endereco.numero}"]
    if endereco.complemento:
        partes.append(endereco.complemento)
    if endereco.bairro_texto:
        partes.append(endereco.bairro_texto)
    cep = endereco.cep
    partes.append(f"{cep[:5]}-{cep[5:]}" if len(cep) == 8 else cep)
    return " · ".join(partes)


def _esperado(request, mudanca):
    """O pendente que a tela mostrou, de volta no POST (`aprovar_mudanca`)."""
    if mudanca == Mudanca.ENDERECO:
        campos = {
            campo: request.POST.get(f"esperado_{campo}")
            for campo in mudancas.CAMPOS_DO_ENDERECO
        }
        if campos["cep"] is None:
            return None
        return EnderecoDaLoja(**{campo: valor or "" for campo, valor in campos.items()})
    return request.POST.get("esperado") or None


def _mudanca_da_url(nome):
    mudanca = _MUDANCAS_DA_URL.get(nome)
    if mudanca is None:
        raise Http404
    return mudanca


@never_cache
@exige_superusuario
@require_http_methods(["GET", "POST"])
def decidir_mudanca(request, fornecedor_uuid, nome_da_mudanca, decisao):
    """Aprovar ou recusar a mudança pendente da ficha. Aprovar a chave e o CNPJ exige
    o valor conferido (`esperado`); o endereço novo pede a coordenada nova (A9).
    Recusar exige motivo — o dono vê, e o aprovado continua valendo."""
    if decisao not in ("aprovar", "recusar"):
        raise Http404
    mudanca = _mudanca_da_url(nome_da_mudanca)
    fornecedor = _fornecedor(fornecedor_uuid)
    pendente = backoffice.mudanca_pendente(fornecedor, mudanca)
    motivo, valores, erros, erro = "", {"latitude": "", "longitude": ""}, {}, ""
    if request.method == "POST":
        motivo = _motivo(request)
        valores = {
            campo: (request.POST.get(campo) or "").strip()[:20]
            for campo in ("latitude", "longitude")
        }
        esperado = _esperado(request, mudanca)
        try:
            if decisao == "recusar":
                if not motivo:
                    erros["motivo"] = MENSAGEM_MOTIVO_DA_RECUSA
                else:
                    mudancas.recusar_mudanca(
                        fornecedor,
                        mudanca,
                        ator=request.user,
                        motivo=motivo,
                        esperado=esperado,
                    )
            elif mudanca == Mudanca.ENDERECO:
                mudancas.aprovar_mudanca(
                    fornecedor, mudanca, ator=request.user, esperado=esperado, **valores
                )
            else:
                mudancas.aprovar_mudanca(
                    fornecedor, mudanca, ator=request.user, esperado=esperado
                )
        except services.CoordenadaRecusada as recusa:
            erros[recusa.campo or "latitude"] = str(recusa)
        except (mudancas.MudancaRecusada, services.TipoFornecedorInvalido) as recusa:
            erro = str(recusa)
        else:
            if not erros:
                feito = "aprovada" if decisao == "aprovar" else "recusada"
                messages.success(
                    request,
                    f"{fornecedor.nome}: {Mudanca(mudanca).label} — mudança {feito}.",
                )
                return redirect("equipe_mudancas")
        fornecedor = _fornecedor(fornecedor_uuid)
        pendente = backoffice.mudanca_pendente(fornecedor, mudanca) or pendente
    if pendente is None:
        messages.info(
            request,
            mudancas.MENSAGEM_NADA_PENDENTE.format(
                mudanca=Mudanca(mudanca).label.lower()
            ),
        )
        return redirect("equipe_mudancas")
    return _confirmacao(
        request,
        fornecedor,
        f"{decisao}_mudanca",
        m=pendente,
        nome_da_mudanca=nome_da_mudanca,
        decisao=decisao,
        lado=_lado_a_lado(pendente),
        motivo=motivo,
        valores=valores,
        erros=erros,
        erro=erro,
        nada_alterado=MENSAGEM_NADA_ALTERADO
        if (erro or erros) and request.method == "POST"
        else "",
    )


# ─── Link de senha nova (T-072, 09/12/2026) ───


@never_cache
@exige_superusuario
@require_http_methods(["GET", "POST"])
def link_de_senha(request):
    """Gerar o link de redefinição de senha de um tutor ou dono, para a dona copiar e
    mandar pelo WhatsApp — o MESMO link do e-mail da T-014, com a mesma validade
    (`PASSWORD_RESET_TIMEOUT`) e de uso único. A dona nunca vê nem define a senha.

    Dois passos, os dois por POST (o e-mail e o celular nunca vão para a URL, §16.3):
    1. **procurar** pelo e-mail ou celular → a conta achada, com *"Gerar o link"*;
    2. **gerar** pelo `uuid` da conta, com a **própria senha de quem gera** → o link na
       tela, uma vez (não fica guardado). A sessão dura 14 dias: sem a senha, um
       computador logado bastaria para entrar na conta de qualquer tutor ou dono. Todo
       POST deste passo soma no limite de Minha conta, por login (§16.6): com a sessão
       de alguém, testaria quantas senhas quisesse.
    O registro de quem gerou para quem vai ao log da aplicação (sem o token)."""
    contexto = _contexto(
        "link_de_senha", atualiza=False, conta="", achada=None, link="", erro="", form=FormularioConfirmarSenha()
    )
    status = 200
    if request.method == "POST" and request.POST.get("passo") == "gerar":
        usuario = usuario_do_link(request.POST.get("usuario", ""))
        minutos = limites.contar_tentativa(limites.Rota.MINHA_CONTA, usuario=str(request.user.uuid))
        if usuario is None or not usuario.is_active or not usuario.has_usable_password():
            contexto["erro"] = MENSAGEM_CONTA_NAO_ACHADA
        elif minutos is not None:
            contexto["achada"] = _conta(usuario)
            contexto["muitas_tentativas"] = limites.mensagem(minutos)
            status = 429
        elif not _confirmou_a_senha(request, contexto):
            contexto["achada"] = _conta(usuario)
        else:
            contexto["link"] = request.build_absolute_uri(
                caminho_da_senha_nova(usuario)
            )
            contexto["achada"] = _conta(usuario)
            # WARNING, e não INFO: sem `LOGGING` no projeto, só WARNING+ chega ao log
            # do Render — é o rastro de quem gerou link para quem (sem o token).
            logger.warning(
                "Link de senha nova gerado no back-office: ator=%s usuario=%s",
                request.user.pk,
                usuario.uuid,
            )
    elif request.method == "POST":
        contexto["conta"] = (request.POST.get("conta") or "").strip()[:254]
        usuario = conta_para_link_da_equipe(contexto["conta"])
        if usuario is None:
            contexto["erro"] = MENSAGEM_CONTA_NAO_ACHADA
        else:
            contexto["achada"] = _conta(usuario)
    return render(request, "equipe/link_de_senha.html", contexto, status=status)


def _confirmou_a_senha(request, contexto):
    """A senha de quem está na sessão, nunca a da conta do link. O formulário com o erro
    volta no `contexto`; a senha digitada nunca volta à tela."""
    formulario = contexto["form"] = FormularioConfirmarSenha(request.POST)
    if not formulario.is_valid():
        return False
    if not request.user.check_password(formulario.cleaned_data["senha"]):
        formulario.add_error("senha", MENSAGEM_SENHA_INCORRETA)
        return False
    return True


def _conta(usuario):
    """Nome e contatos MASCARADOS (§16.3): bastam para a dona conferir que é a pessoa
    que pediu, sem a tela entregar o e-mail a quem digitou o celular (ou o contrário)."""
    telefone = (
        PerfilCliente.objects.filter(user=usuario)
        .values_list("telefone", flat=True)
        .first()
        or ""
    )
    antes, _, dominio = (usuario.email or "").partition("@")
    return {
        "uuid": usuario.uuid,
        "nome": usuario.nome_de_exibicao(),
        "email": f"{antes[:2]}•••@{dominio}" if dominio else "",
        "telefone": f"({telefone[:2]}) •••••-{telefone[-4:]}" if len(telefone) >= 6 else "",
    }
