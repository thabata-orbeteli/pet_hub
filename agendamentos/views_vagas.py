"""Vagas (Pet Móvel) e Horários (Pet Shop) — a tela do dono (T-023).

`docs/arch/telas.md` §17.11.10 · mock `vagas-e-horarios.html` (1–8, T1–T2, D1–D2;
P1–P5, T3, D3) · textos em `marca-identidade.md` §7.3. Uma URL, duas telas: o tipo
do fornecedor decide. Só o dono (§16.2). Cada tela tem duas abas e um painel de
edição que, no celular, é a folha que cobre a grade e, no tablet e no desktop,
abre à direita com a semana visível.

As regras moram em `agendamentos.services.vagas_e_horarios` e nos serviços que ele
chama (`parada_movel`, `disponibilidade`); a view lê o formulário, chama e
desenha (§4.1). O pedido de remarcação (*"Salvar e avisar {n} clientes"*,
§17.11.11) é da T-024. *"Qual van vai? · opcional"* (T-028, §3.5.5.2, mock 2,
M11, D5): botões por van, até o nº de vagas; nenhum marcado = *"Qualquer van"*.
"""

import datetime
import uuid

from django.contrib import messages
from django.core.exceptions import ValidationError
from django.http import Http404
from django.shortcuts import redirect, render
from django.urls import reverse
from django.views.decorators.http import require_GET, require_POST

from agendamentos.models import DiaSemana, PadraoParadaMovel, ParadaMovel
from agendamentos.services.disponibilidade import BloqueioComReserva
from agendamentos.services.parada_movel import (
    ORIENTACAO_VAN_EM_OUTRO_LUGAR,
    ParadaComReserva,
    VanEmOutroLugar,
    escolhidas,
)
from agendamentos.services.reserva import HorarioOcupado
from agendamentos.services.pedido_remarcacao import (
    frase_da_mudanca_fixo,
    frase_da_mudanca_movel,
    previa_do_texto,
)
from agendamentos.services.vagas_e_horarios import (
    MOTIVO_MAX,
    PARA_SEMPRE,
    PERIODO,
    atingidos_pelo_horario,
    atingidos_pelo_roteiro,
    FechamentoComCliente,
    HorarioInvalido,
    Intervalo,
    TetoNaTela,
    cidades_do_movel,
    fechar_horarios,
    fechar_pedacos_livres,
    quem_pode_ser_fechado,
    fechar_vaga_do_dia,
    grade_de_horarios,
    hora_curta,
    horario_da_loja,
    no_dia_da_semana,
    nome_do_dia,
    profissionais_que_atendem,
    proximas_semanas_fixo,
    proximas_semanas_movel,
    reservados_na_parada,
    roteiro,
    salvar_horario_do_dia,
    salvar_linha_do_roteiro,
    salvar_vaga_do_dia,
    semanas_navegaveis,
    tirar_do_roteiro,
    titulo_da_semana,
    ultimo_dia_do_horizonte,
    vagas_abertas_ate,
)
from contas.acesso import aceite_do_dono, exige_membro, unidade_do_dono
from fornecedores.models import Fornecedor
from nucleo.tempo import agora, hoje_parede, instante_local

VAGAS_MAX = 99
# Linhas de intervalo na folha do dia (P2): as que existem + uma em branco, até
# este teto. *"Adicionar intervalo"* abre mais uma.
INTERVALOS_MAX = 6


class CampoInvalido(Exception):
    pass


# ─── Leitura do formulário ───


def _hora(valor, rotulo):
    try:
        hora = datetime.time.fromisoformat(valor or "")
    except ValueError:
        raise CampoInvalido(f"Escolha {rotulo}.") from None
    if hora not in grade_de_horarios():
        raise CampoInvalido("Horários de 30 em 30 minutos.")
    return hora


def _vagas(valor):
    try:
        vagas = int(valor)
    except (TypeError, ValueError):
        raise CampoInvalido("Diga quantas vagas.") from None
    if not 1 <= vagas <= VAGAS_MAX:
        raise CampoInvalido("Abra pelo menos uma vaga.")
    return vagas


def _vans(fornecedor, post):
    """*"Qual van vai?"*: as vans ATIVAS desta unidade marcadas na folha (§16.1:
    uuid de outra unidade é ignorado, como a cidade). Nenhuma = *"Qualquer van"*."""
    pedidas = {u for u in (_uuid(v) for v in post.getlist("vans")) if u is not None}
    if not pedidas:
        return []
    return list(fornecedor.vans.filter(ativa=True, uuid__in=pedidas).order_by("id"))


def _erro_da_van(erro):
    """Mock M11: a frase em cima, a orientação embaixo, e o aviso no campo."""
    return {
        "erro": erro.frase,
        "colisao": ORIENTACAO_VAN_EM_OUTRO_LUGAR,
        "erro_van": erro.van.pk,
    }


def _uuid(valor):
    try:
        return uuid.UUID(valor or "")
    except ValueError:
        return None


def _data(valor):
    try:
        return datetime.date.fromisoformat(valor or "")
    except ValueError:
        return None


def _data_da_tela(valor):
    """Data de um dia da aba Próximas semanas: de hoje até o fim do horizonte —
    fora disso, a URL foi editada à mão e não abre a folha."""
    data = _data(valor)
    if data is None or not hoje_parede() <= data <= ultimo_dia_do_horizonte():
        return None
    return data


def _dia_semana(valor):
    try:
        dia = int(valor)
    except (TypeError, ValueError):
        return None
    return dia if dia in DiaSemana.values else None


def _cidade(fornecedor, valor):
    procurado = _uuid(valor)
    cidade = next((c for c in cidades_do_movel(fornecedor) if c.uuid == procurado), None)
    if cidade is None:
        raise CampoInvalido("Escolha a cidade.")
    return cidade


def _url(fornecedor, **parametros):
    query = "&".join(f"{chave}={valor}" for chave, valor in {"unidade": fornecedor.uuid, **parametros}.items())
    return f"{reverse('vagas_e_horarios')}?{query}"


def _semana_pedida(request, padrao=None):
    data = _data(request.GET.get("semana") or request.POST.get("semana")) or padrao or hoje_parede()
    return semanas_navegaveis(data)


def _duracao(minutos):
    """*"cada vaga ocupa 1h30"*."""
    horas, resto = divmod(minutos, 60)
    if not horas:
        return f"{resto} min"
    return f"{horas}h" if not resto else f"{horas}h{resto:02d}"


# ═══════════════════════════ A tela ═══════════════════════════


@require_GET
@exige_membro
@aceite_do_dono
def vagas_e_horarios(request):
    fornecedor = unidade_do_dono(request)
    if fornecedor.tipo == Fornecedor.Tipo.MOVEL:
        return _tela_movel(request, fornecedor, _painel_movel_do_get(request, fornecedor))
    return _tela_fixo(request, fornecedor, _painel_fixo_do_get(request, fornecedor))


def _comum(request, fornecedor, aba, painel, segunda=None):
    segunda, anterior, seguinte = _semana_pedida(request, segunda)
    return {
        "fornecedor": fornecedor,
        "aba": aba,
        "painel": painel,
        "segunda": segunda,
        "semana_anterior": anterior,
        "semana_seguinte": seguinte,
        "titulo_semana": titulo_da_semana(segunda),
        "grade": [(h.strftime("%H:%M"), hora_curta(h)) for h in grade_de_horarios()],
        "horizonte": ultimo_dia_do_horizonte(),
    }


# ─── Pet Móvel ───


def _aba_movel(request):
    aba = request.GET.get("aba") or request.POST.get("aba")
    return aba if aba in ("roteiro", "semanas") else "roteiro"


def _tela_movel(request, fornecedor, painel, *, status=200):
    aba = painel["aba"] if painel else _aba_movel(request)
    segunda = painel.get("segunda") if painel else None
    contexto = _comum(request, fornecedor, aba, painel, segunda)
    lista_de_vans = list(fornecedor.vans.filter(ativa=True).order_by("id"))
    vans = len(lista_de_vans)
    contexto.update(
        movel=True,
        vans=vans,
        lista_de_vans=lista_de_vans,
        duracao=_duracao(fornecedor.duracao_vaga_minutos) if fornecedor.duracao_vaga_minutos else None,
        cidades=cidades_do_movel(fornecedor),
    )
    if vans and fornecedor.duracao_vaga_minutos:
        if aba == "roteiro":
            contexto["dias"] = roteiro(fornecedor)
        else:
            contexto["dias"] = proximas_semanas_movel(fornecedor, contexto["segunda"])
            contexto["vagas_abertas_ate"] = vagas_abertas_ate(fornecedor)
    return render(request, "vagas/vagas.html", contexto, status=status)


def _painel_linha(fornecedor, dia_semana, linha=None, valores=None, **extra):
    """A folha *"Segunda · novo horário"* (mock 2) ou a da linha (D5)."""
    if valores is None:
        valores = {
            "cidade": str(linha.regiao.uuid) if linha else "",
            "horario": linha.horario_inicio.strftime("%H:%M") if linha else "",
            "vagas": str(linha.vagas) if linha else "1",
            "vans": [str(van.uuid) for van in escolhidas(linha)] if linha else [],
        }
    titulo = nome_do_dia(dia_semana).capitalize()
    titulo += f" · {hora_curta(linha.horario_inicio)} · {linha.regiao.nome}" if linha else " · novo horário"
    return {
        "aba": "roteiro",
        "tipo": "linha",
        "titulo": titulo,
        "dia_semana": dia_semana,
        "linha": linha,
        "valores": valores,
        **extra,
    }


def _painel_vaga(fornecedor, data, parada=None, valores=None, **extra):
    """A folha de um dia (mock 6, 7) ou da vaga extra."""
    reservados = reservados_na_parada(parada) if parada else 0
    if valores is None:
        valores = {
            "cidade": str(parada.regiao.uuid) if parada else "",
            "horario": parada.horario_inicio.strftime("%H:%M") if parada else "",
            "vagas": str(parada.vagas) if parada else "1",
            "vans": [str(van.uuid) for van in escolhidas(parada)] if parada else [],
        }
    titulo = f"{nome_do_dia(data.weekday()).capitalize()}, {data:%d/%m}"
    titulo += f" · {hora_curta(parada.horario_inicio)} · {parada.regiao.nome}" if parada else " · vaga extra"
    return {
        "aba": "semanas",
        "tipo": "vaga",
        "titulo": titulo,
        "data": data,
        "segunda": data - datetime.timedelta(days=data.weekday()),
        "parada": parada,
        "reservados": reservados,
        "valores": valores,
        **extra,
    }


def _linha_do_fornecedor(fornecedor, valor):
    procurado = _uuid(valor)
    if procurado is None:
        return None
    return (
        PadraoParadaMovel.objects.filter(fornecedor=fornecedor, ativo=True, uuid=procurado)
        .select_related("regiao")
        .first()
    )


def _parada_do_fornecedor(fornecedor, valor):
    procurado = _uuid(valor)
    if procurado is None:
        return None
    return (
        ParadaMovel.objects.filter(fornecedor=fornecedor, ativa=True, uuid=procurado, data__gte=hoje_parede())
        .select_related("regiao")
        .first()
    )


def _painel_movel_do_get(request, fornecedor):
    """`?linha=<uuid>` ou `?dia=<0..6>` abrem a folha do roteiro; `?vaga=<uuid>`
    ou `?data=<aaaa-mm-dd>`, a de um dia. Valor que não é desta unidade não abre
    nada (§16.1)."""
    if "linha" in request.GET:
        linha = _linha_do_fornecedor(fornecedor, request.GET["linha"])
        return _painel_linha(fornecedor, linha.dia_semana, linha) if linha else None
    if "dia" in request.GET:
        dia = _dia_semana(request.GET["dia"])
        return _painel_linha(fornecedor, dia) if dia is not None else None
    if "vaga" in request.GET:
        parada = _parada_do_fornecedor(fornecedor, request.GET["vaga"])
        return _painel_vaga(fornecedor, parada.data, parada) if parada else None
    if "data" in request.GET:
        data = _data_da_tela(request.GET["data"])
        return _painel_vaga(fornecedor, data) if data else None
    return None


def _aviso_do_roteiro(request, linha, resultado, saiu):
    messages.success(request, "Roteiro salvo. Já vale para as próximas semanas.")
    if resultado.continuam:
        n = len(resultado.continuam)
        datas = [f"{d:%d/%m}" for d in sorted(resultado.continuam)]
        lista = datas[0] if n == 1 else f"{', '.join(datas[:-1])} e {datas[-1]}"
        quando = f"{nome_do_dia(linha.dia_semana).capitalize()} às {hora_curta(linha.horario_inicio)} em {linha.regiao.nome}"
        if saiu:
            texto = f"{quando} saiu do roteiro, mas continua aberta em {n} dia{'s' if n > 1 else ''} com cliente agendado: {lista}."
        else:
            texto = f"{quando} continua como estava em {n} dia{'s' if n > 1 else ''} com cliente agendado: {lista}."
        messages.info(request, texto)


@require_POST
@exige_membro
@aceite_do_dono
def salvar_roteiro(request):
    """Mock 2–4: salvar a linha (nova ou editada) ou *"Tirar do roteiro"*."""
    fornecedor = unidade_do_dono(request)
    if fornecedor.tipo != Fornecedor.Tipo.MOVEL:
        raise Http404
    linha = None
    if request.POST.get("linha"):
        linha = _linha_do_fornecedor(fornecedor, request.POST["linha"])
        if linha is None:
            raise Http404
    dia = linha.dia_semana if linha else _dia_semana(request.POST.get("dia"))
    if dia is None:
        raise Http404
    confirmado = request.POST.get("confirmar") == "1"
    try:
        alcance, de, ate = _alcance(request.POST)
    except CampoInvalido as erro:
        valores = {k: request.POST.get(k, "") for k in ("cidade", "horario", "vagas")}
        return _tela_movel(request, fornecedor, _painel_linha(fornecedor, dia, linha, valores, erro=str(erro)))
    if request.POST.get("acao") == "tirar" and linha is not None:
        if not confirmado:
            lista = atingidos_pelo_roteiro(linha, tirar=True, alcance=alcance, de=de, ate=ate)
            if lista:
                mudanca = frase_da_mudanca_movel(linha.regiao, linha.dia_semana, linha.horario_inicio, alcance, de, ate)
                painel = _painel_avisar(request, _painel_linha(fornecedor, dia, linha), lista, mudanca)
                return _tela_movel(request, fornecedor, painel)
        try:
            resultado = tirar_do_roteiro(linha, pedido_por=request.user, alcance=alcance, de=de, ate=ate)
        except (TetoNaTela, HorarioInvalido, ValidationError, ParadaComReserva) as erro:
            texto = erro.mensagem if isinstance(erro, TetoNaTela) else _texto(erro)
            return _tela_movel(request, fornecedor, _painel_linha(fornecedor, dia, linha, erro=texto))
        _aviso_do_roteiro(request, linha, resultado, saiu=alcance == PARA_SEMPRE)
        _avisados(request, resultado.avisados)
        return redirect(_url(fornecedor, aba="roteiro"))
    valores = {k: request.POST.get(k, "") for k in ("cidade", "horario", "vagas", "alcance", "periodo_de", "periodo_ate")}
    valores["vans"] = request.POST.getlist("vans")
    vans = _vans(fornecedor, request.POST)
    try:
        cidade = _cidade(fornecedor, valores["cidade"])
        horario = _hora(valores["horario"], "o horário")
        vagas = _vagas(valores["vagas"])
    except CampoInvalido as erro:
        return _tela_movel(request, fornecedor, _painel_linha(fornecedor, dia, linha, valores, erro=str(erro)))
    # Cópia: em caso de recusa, a folha volta com o título da linha como está salva.
    alvo = PadraoParadaMovel.objects.get(pk=linha.pk) if linha else PadraoParadaMovel(fornecedor=fornecedor, dia_semana=dia)
    alvo.regiao, alvo.horario_inicio, alvo.vagas = cidade, horario, vagas
    if alvo.pk is not None and not confirmado:
        lista = atingidos_pelo_roteiro(alvo, tirar=False, alcance=alcance, de=de, ate=ate)
        if lista:
            mudanca = frase_da_mudanca_movel(linha.regiao, linha.dia_semana, linha.horario_inicio, alcance, de, ate)
            painel = _painel_avisar(request, _painel_linha(fornecedor, dia, linha, valores), lista, mudanca)
            return _tela_movel(request, fornecedor, painel)
    try:
        resultado = salvar_linha_do_roteiro(alvo, vans=vans, pedido_por=request.user, alcance=alcance, de=de, ate=ate)
    except TetoNaTela as erro:
        painel = _painel_linha(fornecedor, dia, linha, valores, erro=erro.mensagem, colisao=erro.colisao, teto=True)
        return _tela_movel(request, fornecedor, painel)
    except VanEmOutroLugar as erro:
        return _tela_movel(request, fornecedor, _painel_linha(fornecedor, dia, linha, valores, **_erro_da_van(erro)))
    except (HorarioInvalido, ValidationError, ParadaComReserva) as erro:
        painel = _painel_linha(fornecedor, dia, linha, valores, erro=_texto(erro))
        return _tela_movel(request, fornecedor, painel)
    _aviso_do_roteiro(request, alvo, resultado, saiu=False)
    _avisados(request, resultado.avisados)
    return redirect(_url(fornecedor, aba="roteiro"))


def _alcance(post):
    """*"Essa mudança vale"* (§17.11.11): `("PARA_SEMPRE", None, None)` ou
    `("PERIODO", de, até)`."""
    if post.get("alcance") != PERIODO:
        return PARA_SEMPRE, None, None
    de, ate = _data(post.get("periodo_de")), _data(post.get("periodo_ate"))
    if de is None or ate is None:
        raise CampoInvalido("Diga de quando até quando.")
    if ate < de:
        raise CampoInvalido("O fim do período precisa ser depois do começo.")
    return PERIODO, de, ate


def _painel_avisar(request, painel, lista, mudanca):
    """A folha de *"Salvar e avisar {n} clientes"* (mock: o roteiro e o horário
    da loja): quem foi atingido, a mensagem exata, e o mesmo formulário de volta
    com `confirmar=1`. Nada foi salvo ainda."""
    campos = [(k, v) for k in request.POST for v in request.POST.getlist(k) if k not in ("csrfmiddlewaretoken", "confirmar")]
    return {
        **painel,
        "tipo": "avisar",
        "acao_url": request.path,
        "campos": campos,
        "atingidos": lista,
        "previa": previa_do_texto(lista[0], mudanca),
        "periodo": request.POST.get("alcance") == PERIODO,
    }


def _avisados(request, n):
    if n:
        messages.info(request, f"{n} cliente{'s' if n > 1 else ''} avisado{'s' if n > 1 else ''}. Até responderem, o agendamento continua valendo.")


def _texto(erro):
    if isinstance(erro, ValidationError):
        return " ".join(erro.messages)
    return str(erro)


@require_POST
@exige_membro
@aceite_do_dono
def salvar_vaga(request):
    """Mock 5–7: vaga extra num dia, mudar as vagas de um dia, ou *"Fechar este
    horário"*. Com cliente, só o número de vagas (o serviço recusa o resto)."""
    fornecedor = unidade_do_dono(request)
    if fornecedor.tipo != Fornecedor.Tipo.MOVEL:
        raise Http404
    parada = None
    if request.POST.get("vaga"):
        parada = _parada_do_fornecedor(fornecedor, request.POST["vaga"])
        if parada is None:
            raise Http404
        data = parada.data
    else:
        data = _data_da_tela(request.POST.get("data"))
        if data is None:
            raise Http404
    semana = data - datetime.timedelta(days=data.weekday())
    voltar = _url(fornecedor, aba="semanas", semana=semana.isoformat())
    if request.POST.get("acao") == "fechar" and parada is not None:
        try:
            fechar_vaga_do_dia(parada)
        except (ParadaComReserva, ValidationError) as erro:
            return _tela_movel(request, fornecedor, _painel_vaga(fornecedor, data, parada, erro=_texto(erro)))
        messages.success(request, f"Horário das {hora_curta(parada.horario_inicio)} fechado em {data:%d/%m}.")
        return redirect(voltar)
    valores = {k: request.POST.get(k, "") for k in ("cidade", "horario", "vagas")}
    valores["vans"] = request.POST.getlist("vans")
    vans = _vans(fornecedor, request.POST)
    try:
        vagas = _vagas(valores["vagas"])
        if parada is not None and reservados_na_parada(parada):
            # Com cliente, só o nº de vagas muda (§3.5.5.9): o resto nem vem.
            cidade, horario = parada.regiao, parada.horario_inicio
        else:
            cidade = _cidade(fornecedor, valores["cidade"])
            horario = _hora(valores["horario"], "o horário")
        if instante_local(data, horario) <= agora():
            raise CampoInvalido("Esse horário já passou.")
    except CampoInvalido as erro:
        return _tela_movel(request, fornecedor, _painel_vaga(fornecedor, data, parada, valores, erro=str(erro)))
    alvo = ParadaMovel.objects.get(pk=parada.pk) if parada else ParadaMovel(fornecedor=fornecedor, data=data)
    alvo.regiao, alvo.horario_inicio, alvo.vagas = cidade, horario, vagas
    try:
        salvar_vaga_do_dia(alvo, vans)
    except TetoNaTela as erro:
        painel = _painel_vaga(fornecedor, data, parada, valores, erro=erro.mensagem, colisao=erro.colisao, teto=True)
        return _tela_movel(request, fornecedor, painel)
    except VanEmOutroLugar as erro:
        return _tela_movel(request, fornecedor, _painel_vaga(fornecedor, data, parada, valores, **_erro_da_van(erro)))
    except (ValidationError, ParadaComReserva) as erro:
        return _tela_movel(request, fornecedor, _painel_vaga(fornecedor, data, parada, valores, erro=_texto(erro)))
    messages.success(request, f"Vagas de {data:%d/%m} salvas. O roteiro não mudou.")
    return redirect(voltar)


# ─── Pet Shop ───


def _aba_fixo(request):
    aba = request.GET.get("aba") or request.POST.get("aba")
    return aba if aba in ("loja", "semanas") else "loja"


def _tela_fixo(request, fornecedor, painel, *, status=200):
    aba = painel["aba"] if painel else _aba_fixo(request)
    segunda = painel.get("segunda") if painel else None
    contexto = _comum(request, fornecedor, aba, painel, segunda)
    contexto.update(movel=False, profissionais=profissionais_que_atendem(fornecedor))
    if aba == "loja":
        contexto["dias"] = horario_da_loja(fornecedor)
    else:
        contexto["dias"] = proximas_semanas_fixo(fornecedor, contexto["segunda"])
    return render(request, "vagas/vagas.html", contexto, status=status)


def _painel_dia_da_loja(fornecedor, dia_semana, linhas=None, n_linhas=None, **extra):
    """A folha *"Segunda"* (P2): os intervalos do dia + linhas em branco."""
    if linhas is None:
        linhas = [
            (i.inicio.strftime("%H:%M"), i.fim.strftime("%H:%M")) for i in horario_da_loja(fornecedor)[dia_semana].intervalos
        ]
    total = min(max(n_linhas or 0, len(linhas) + 1, 2), INTERVALOS_MAX)
    linhas = list(linhas) + [("", "")] * (total - len(linhas))
    return {
        "aba": "loja",
        "tipo": "dia_da_loja",
        "titulo": nome_do_dia(dia_semana).capitalize(),
        "dia_semana": dia_semana,
        "fechado_no": no_dia_da_semana(dia_semana).split(" ", 1)[0],
        "nome_plural": _plural_do_dia(dia_semana),
        "linhas": linhas,
        "pode_adicionar": total < INTERVALOS_MAX,
        "n_linhas": total,
        **extra,
    }


def _plural_do_dia(dia_semana):
    """*"Fechado às segundas"* · *"aos sábados"*."""
    return {5: "aos sábados", 6: "aos domingos"}.get(dia_semana, f"às {nome_do_dia(dia_semana)}s")


def _painel_fechar(fornecedor, data, valores=None, **extra):
    """A folha de um dia (P5): fechar o dia todo ou só alguns horários — da loja
    inteira ou de uma pessoa (G134: o dono tira do banho quem vai dirigir)."""
    return {
        "aba": "semanas",
        "tipo": "fechar",
        "titulo": f"{nome_do_dia(data.weekday()).capitalize()}, {data:%d/%m}",
        "data": data,
        "segunda": data - datetime.timedelta(days=data.weekday()),
        "pessoas": quem_pode_ser_fechado(fornecedor),
        "valores": valores or {"quem": "", "modo": "horarios", "de": "", "ate": "", "motivo": ""},
        "motivo_max": MOTIVO_MAX,
        **extra,
    }


def _painel_fixo_do_get(request, fornecedor):
    if "dia" in request.GET:
        dia = _dia_semana(request.GET["dia"])
        if dia is None:
            return None
        try:
            n_linhas = int(request.GET.get("linhas", 0))
        except ValueError:
            n_linhas = 0
        return _painel_dia_da_loja(fornecedor, dia, n_linhas=n_linhas)
    if "data" in request.GET:
        data = _data_da_tela(request.GET["data"])
        return _painel_fechar(fornecedor, data) if data else None
    return None


@require_POST
@exige_membro
@aceite_do_dono
def salvar_horario_da_loja(request):
    """P2–P3: os intervalos de um dia da semana, ou *"Fechado às segundas"*."""
    fornecedor = unidade_do_dono(request)
    if fornecedor.tipo != Fornecedor.Tipo.FIXO:
        raise Http404
    dia = _dia_semana(request.POST.get("dia"))
    if dia is None:
        raise Http404
    inicios = request.POST.getlist("inicio")[:INTERVALOS_MAX]
    fins = request.POST.getlist("fim")[:INTERVALOS_MAX]
    linhas = list(zip(inicios, fins, strict=False))
    intervalos = []
    if request.POST.get("acao") != "fechado":
        try:
            for inicio, fim in linhas:
                if not inicio and not fim:
                    continue
                intervalos.append(Intervalo(_hora(inicio, "o início"), _hora(fim, "o fim")))
            if not intervalos:
                raise CampoInvalido(f"Diga o horário, ou toque em “Fechado {_plural_do_dia(dia)}”.")
        except CampoInvalido as erro:
            return _tela_fixo(request, fornecedor, _painel_dia_da_loja(fornecedor, dia, linhas, erro=str(erro)))
    try:
        alcance, de, ate = _alcance(request.POST)
        lista = atingidos_pelo_horario(fornecedor, dia, intervalos, alcance, de, ate)
    except (CampoInvalido, HorarioInvalido) as erro:
        return _tela_fixo(request, fornecedor, _painel_dia_da_loja(fornecedor, dia, linhas, erro=str(erro)))
    if lista and request.POST.get("confirmar") != "1":
        painel = _painel_avisar(request, _painel_dia_da_loja(fornecedor, dia, linhas), lista, frase_da_mudanca_fixo(alcance, de, ate))
        return _tela_fixo(request, fornecedor, painel)
    try:
        continuam = salvar_horario_do_dia(fornecedor, dia, intervalos, pedido_por=request.user, alcance=alcance, de=de, ate=ate)
    except (HorarioInvalido, HorarioOcupado, ValidationError) as erro:
        return _tela_fixo(request, fornecedor, _painel_dia_da_loja(fornecedor, dia, linhas, erro=_texto(erro)))
    if alcance == PERIODO:
        messages.success(request, f"Horário salvo de {de:%d/%m} a {ate:%d/%m}. Depois, volta o horário de sempre.")
        _avisados(request, len(lista))
        return redirect(_url(fornecedor, aba="loja"))
    _avisados(request, len(lista))
    messages.success(request, "Horário salvo. Já vale para as próximas semanas.")
    if continuam:
        datas = [f"{d:%d/%m}" for d in continuam]
        lista = datas[0] if len(datas) == 1 else f"{', '.join(datas[:-1])} e {datas[-1]}"
        messages.info(request, f"Os dias com cliente agendado fora do horário novo continuam como estavam: {lista}.")
    return redirect(_url(fornecedor, aba="loja"))


@require_POST
@exige_membro
@aceite_do_dono
def fechar_horario(request):
    """P5: fecha o dia todo ou de/até, só naquele dia. Com cliente no meio, a
    folha diz quem e oferece *"Fechar das 14h às 15h e das 16h às 18h"*
    (`acao=livres`)."""
    fornecedor = unidade_do_dono(request)
    if fornecedor.tipo != Fornecedor.Tipo.FIXO:
        raise Http404
    data = _data_da_tela(request.POST.get("data"))
    if data is None:
        raise Http404
    valores = {k: request.POST.get(k, "") for k in ("quem", "modo", "de", "ate", "motivo")}
    profissional = None
    if valores["quem"]:
        # Só quem a folha oferece: atende, ativo, desta unidade. Outro valor é
        # formulário adulterado ou pessoa que saiu entre a tela e o clique.
        profissional = next((p for p in quem_pode_ser_fechado(fornecedor) if str(p.uuid) == valores["quem"]), None)
        if profissional is None:
            erro = "Essa pessoa não está mais na equipe que atende. Escolha de novo."
            return _tela_fixo(request, fornecedor, _painel_fechar(fornecedor, data, valores, erro=erro))
    try:
        if valores["modo"] == "dia":
            inicio = instante_local(data, datetime.time(0))
            fim = instante_local(data + datetime.timedelta(days=1), datetime.time(0))
        else:
            inicio = instante_local(data, _hora(valores["de"], "de que horas"))
            fim = instante_local(data, _hora(valores["ate"], "até que horas"))
    except CampoInvalido as erro:
        return _tela_fixo(request, fornecedor, _painel_fechar(fornecedor, data, valores, erro=str(erro)))
    try:
        if request.POST.get("acao") == "livres":
            fechar_pedacos_livres(fornecedor, inicio, fim, valores["motivo"], profissional=profissional)
        else:
            fechar_horarios(fornecedor, inicio, fim, valores["motivo"], profissional=profissional)
    except FechamentoComCliente as erro:
        painel = _painel_fechar(
            fornecedor, data, valores, erro=erro.mensagem, livres=erro.texto_dos_livres, com_cliente=True
        )
        return _tela_fixo(request, fornecedor, painel)
    except (HorarioInvalido, HorarioOcupado, BloqueioComReserva, ValidationError) as erro:
        return _tela_fixo(request, fornecedor, _painel_fechar(fornecedor, data, valores, erro=_texto(erro)))
    if profissional is not None:
        messages.success(request, f"Agenda de {profissional.nome} fechada em {data:%d/%m}. A loja segue com os outros.")
    else:
        messages.success(request, f"Horário fechado em {data:%d/%m}.")
    semana = data - datetime.timedelta(days=data.weekday())
    return redirect(_url(fornecedor, aba="semanas", semana=semana.isoformat()))
