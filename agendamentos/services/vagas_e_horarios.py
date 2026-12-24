"""Vagas (Pet Móvel) e Horários (Pet Shop) — a tela do dono (T-023, E4).

`docs/arch/telas.md` §17.11.10 · `docs/arch/modelagem-dados.md` §3.5.3, §3.5.5 ·
`marca-identidade.md` §7.3 · mock `vagas-e-horarios.html`.

O que esta camada acrescenta ao que já existia (`parada_movel`, `disponibilidade`,
`horizonte`) é o que só a tela pede:

- **Editar o roteiro vale na hora** para as semanas já geradas **onde não há
  reserva** (§17.11.10). A parada gerada pela linha (`origem_padrao`) que ainda
  está como a linha a deixou acompanha a linha nova; a que tem cliente fica como
  está e volta na lista `continuam` (mock 4); a que o dono mudou só naquele dia
  (exceção de um dia) também fica — editar o roteiro não desfaz feriado.
- **O teto com a linha da colisão** (mock 3): a `TetoDeVansEstourado` do serviço
  ganha as paradas que já ocupavam o instante, ditas como o dono as leu.
- **Fechar horário do Pet Shop com cliente no meio** (mock P5): o `Bloqueio` por
  cima de agendamento continua recusado (§3.5.3, §10.9 E), e a recusa diz qual
  cliente e oferece só os pedaços livres em volta dele.
- **O horário da loja por dia da semana** (P1–P3): troca as
  `RegraDisponibilidade` da loja (`profissional` nulo) de um dia. Regra por
  profissional segue pelo Admin (§10.8 D2).

Pedido de remarcação (§17.11.11) é a T-024. **A van escolhida na vaga (T-028,
§3.5.5.10):** *"Qual van vai? · opcional"* na linha do roteiro e na vaga de um
dia; a linha leva a escolha às paradas que acompanham a linha (como faz com as
vagas), e a van que não cabe numa delas fica de fora sem recusar — a aba
*"Próximas semanas"* mostra o alerta.
Sem HTTP (§4.1): a view lê o formulário, chama daqui e desenha.
"""

import dataclasses
import datetime

from django.core.exceptions import ValidationError
from django.db import transaction
from django.db.models import Count, Q

from agendamentos.models import (
    STATUS_ATIVOS,
    Agendamento,
    Bloqueio,
    DiaSemana,
    PadraoParadaMovel,
    PadraoParadaMovelVan,
    ParadaMovel,
    ParadaMovelVan,
    PedidoRemarcacao,
    RegraDisponibilidade,
)
from agendamentos.models.taxi_dog import ViagemTaxiDog
from agendamentos.services.disponibilidade import (
    _travar_profissionais,
    horarios_livres_fixo,
    inicio_da_linha,
    inicios_do_expediente,
    salvar_bloqueio,
    validar_declaracao,
)
from agendamentos.services.pedido_remarcacao import (
    MOTIVO_DO_PERIODO,
    agendamentos_nas_paradas,
    atingidos,
    avisar_atingidos,
    frase_da_mudanca_fixo,
    frase_da_mudanca_movel,
    retirar_pedidos,
)
from agendamentos.services.reserva import traduzindo_concorrencia
from agendamentos.services.parada_movel import (
    MaisVansQueVagas,
    TetoDeVansEstourado,
    _gravar_escolhas,
    conferir_padrao,
    copiar_escolhas,
    declarar_parada,
    editar_parada,
    escolhidas,
)
from fornecedores.models import MINUTOS_DA_GRADE, AtendimentoRegiao, Fornecedor, Profissional
from nucleo.parametros import parametro
from nucleo.tempo import agora, fuso_parede, hoje_parede, hora_parede, instante_local
from regioes.models import Regiao

PARA_SEMPRE = PedidoRemarcacao.Alcance.PARA_SEMPRE
PERIODO = PedidoRemarcacao.Alcance.PERIODO

# `weekday()` começa na segunda — a mesma convenção de `DiaSemana`.
_DIAS = ("segunda", "terça", "quarta", "quinta", "sexta", "sábado", "domingo")
_MESES = (
    "janeiro",
    "fevereiro",
    "março",
    "abril",
    "maio",
    "junho",
    "julho",
    "agosto",
    "setembro",
    "outubro",
    "novembro",
    "dezembro",
)


def nome_do_dia(dia_semana):
    return _DIAS[dia_semana]


def no_dia_da_semana(dia_semana):
    """"na segunda" · "no sábado" — segunda a sexta são femininos."""
    return f"{'no' if dia_semana >= 5 else 'na'} {_DIAS[dia_semana]}"


def hora_curta(hora):
    """`datetime.time` de parede → "15h" · "14h30" (o `hora_parede` é de instante)."""
    return f"{hora.hour}h" if hora.minute == 0 else f"{hora.hour}h{hora.minute:02d}"


def _plural(n, singular, plural):
    return f"{n} {singular if n == 1 else plural}"


def _datas(datas):
    """"23/11" · "23/11 e 30/11" · "23/11, 30/11 e 07/12"."""
    textos = [f"{d:%d/%m}" for d in sorted(datas)]
    return textos[0] if len(textos) == 1 else f"{', '.join(textos[:-1])} e {textos[-1]}"


def grade_de_horarios():
    """Os inícios possíveis na grade de 30 min (§3.5.1), de 0h a 23h30."""
    return [datetime.time(m // 60, m % 60) for m in range(0, 24 * 60, MINUTOS_DA_GRADE)]


def titulo_da_semana(segunda):
    """"23 a 29 de novembro" · "30 de novembro a 6 de dezembro" · com o ano só na
    virada (`28 de dezembro de 2026 a 3 de janeiro de 2027`)."""
    domingo = segunda + datetime.timedelta(days=6)
    if segunda.month == domingo.month:
        return f"{segunda.day} a {domingo.day} de {_MESES[domingo.month - 1]}"
    if segunda.year == domingo.year:
        return f"{segunda.day} de {_MESES[segunda.month - 1]} a {domingo.day} de {_MESES[domingo.month - 1]}"
    return (
        f"{segunda.day} de {_MESES[segunda.month - 1]} de {segunda.year} a "
        f"{domingo.day} de {_MESES[domingo.month - 1]} de {domingo.year}"
    )


def segunda_da_semana(data):
    return data - datetime.timedelta(days=data.weekday())


def ultimo_dia_do_horizonte():
    """Hoje + `ANTECEDENCIA_MAXIMA_DIAS` (3.5.7): além disso ninguém reserva."""
    return hoje_parede() + datetime.timedelta(days=parametro("ANTECEDENCIA_MAXIMA_DIAS"))


def semanas_navegaveis(segunda_pedida):
    """A semana da tela, presa entre a desta semana e a do fim do horizonte —
    URL editada à mão não abre semana que a tela não tem. Devolve
    `(segunda, anterior | None, seguinte | None)`."""
    primeira = segunda_da_semana(hoje_parede())
    ultima = segunda_da_semana(ultimo_dia_do_horizonte())
    segunda = min(max(segunda_da_semana(segunda_pedida), primeira), ultima)
    semana = datetime.timedelta(days=7)
    return (
        segunda,
        segunda - semana if segunda > primeira else None,
        segunda + semana if segunda < ultima else None,
    )


# ═══════════════════════════ Pet Móvel ═══════════════════════════


class TetoNaTela(Exception):
    """A `TetoDeVansEstourado` com a linha com que colidiu (mock 3): a primeira
    linha é a do serviço (*"Você tem 3 vans, e está abrindo 4 horários às 15h."*),
    a segunda diz o que já ocupava aquele instante."""

    def __init__(self, mensagem, colisao):
        super().__init__(mensagem)
        self.mensagem = mensagem
        self.colisao = colisao


def cidades_do_movel(fornecedor):
    """As cidades em que o Pet Móvel pode abrir vaga: a cidade inteira declarada
    ou com algum bairro ativo dela (T-082, `parada_movel._declarou_a_cidade`)."""
    linhas = AtendimentoRegiao.objects.filter(
        fornecedor=fornecedor, tipo=AtendimentoRegiao.Tipo.ATENDIMENTO_MOVEL
    ).select_related("regiao__pai")
    ids = set()
    for linha in linhas:
        regiao = linha.regiao
        if regiao.tipo == Regiao.Tipo.CIDADE:
            ids.add(regiao.pk)
        elif regiao.ativa and regiao.pai_id is not None:
            ids.add(regiao.pai_id)
    return list(Regiao.objects.filter(pk__in=ids).order_by("nome"))


def _colisao(fornecedor, instante, excluir, por_dia_da_semana):
    """A segunda linha do teto: as paradas ativas que já cobriam `instante`
    (menos as de `excluir`, a versão salva de quem está sendo conferido).
    *"Na segunda às 15h já há 3 vagas em São Bernardo."* — com o horário de
    início de cada uma, que pode não ser o do instante (uma das 14h30 também
    cruza as 15h). No roteiro, a parada gerada é dita pelo dia da semana; a
    declarada à mão, pela data."""
    minutos = fornecedor.duracao_vaga_minutos
    local = instante.astimezone(fuso_parede()).date()
    candidatas = (
        ParadaMovel.objects.filter(
            fornecedor=fornecedor,
            ativa=True,
            data__gte=local - datetime.timedelta(days=1),
            data__lte=local,
        )
        .exclude(pk__in=excluir)
        .select_related("regiao")
        .order_by("horario_inicio", "id")
    )
    cobrem = []
    for parada in candidatas:
        inicio, fim = parada.intervalo(minutos)
        if inicio <= instante < fim:
            cobrem.append(parada)
    if not cobrem:
        return ""
    primeira = cobrem[0]
    if por_dia_da_semana and primeira.origem_padrao_id is not None:
        quando = no_dia_da_semana(primeira.data.weekday()).capitalize()
    else:
        quando = f"Em {primeira.data:%d/%m}"
    partes = [
        f"às {hora_curta(p.horario_inicio)} já há {_plural(p.vagas, 'vaga', 'vagas')} em {p.regiao.nome}"
        for p in cobrem
    ]
    return f"{quando} {' e '.join(partes)}. Diminua uma delas ou cadastre outra van."


# ─── Leitura ───


@dataclasses.dataclass(frozen=True, slots=True)
class DiaDoRoteiro:
    dia_semana: int
    nome: str
    linhas: list

    @property
    def no_dia(self):
        """*"Sem vagas na quarta."*"""
        return no_dia_da_semana(self.dia_semana)


def roteiro(fornecedor):
    """As 7 linhas da aba Roteiro (mock 1): as linhas ATIVAS de cada dia, por
    horário. Dia sem linha é dia sem agenda (*"Sem vagas na quarta."*)."""
    linhas = list(
        PadraoParadaMovel.objects.filter(fornecedor=fornecedor, ativo=True)
        .select_related("regiao")
        .order_by("dia_semana", "horario_inicio", "id")
    )
    vans = _vans_escolhidas(PadraoParadaMovelVan, "padrao", linhas)
    for linha in linhas:
        # A etiqueta da van no cartão da grade (D5, `marca-identidade.md` §7.3).
        linha.vans = vans.get(linha.pk, [])
    return [
        DiaDoRoteiro(dia, _DIAS[dia], [linha for linha in linhas if linha.dia_semana == dia])
        for dia in DiaSemana.values
    ]


def _vans_escolhidas(modelo, campo, donos):
    """`{dono.pk: [Van, …]}` por ordem de cadastro — uma consulta para a grade
    inteira, nunca uma por cartão."""
    por_dono = {}
    for escolha in (
        modelo.objects.filter(**{f"{campo}__in": [d.pk for d in donos]}).select_related("van").order_by("van_id")
    ):
        por_dono.setdefault(getattr(escolha, f"{campo}_id"), []).append(escolha.van)
    return por_dono


@dataclasses.dataclass(frozen=True, slots=True)
class VagaDoDia:
    parada: ParadaMovel
    reservados: int
    # T-028 — as vans escolhidas nesta vaga (a etiqueta) e as que a linha do
    # roteiro escolheu e não estão nela (o alerta: o gerador a deixou de fora
    # porque estava em outro lugar, ou o dono a tirou só neste dia).
    vans: list = dataclasses.field(default_factory=list)
    vans_fora: list = dataclasses.field(default_factory=list)

    @property
    def so_nesta_semana(self):
        """Selo *"Só nesta semana"* — a vaga que o roteiro não gerou."""
        return self.parada.origem_padrao_id is None


@dataclasses.dataclass(frozen=True, slots=True)
class DiaDasVagas:
    data: datetime.date
    vagas: list
    passado: bool

    @property
    def com_cliente(self):
        """Algum cliente marcado no dia — o *"Fechar o dia"* (T-035) aparece."""
        return any(v.reservados for v in self.vagas)


def proximas_semanas_movel(fornecedor, segunda):
    """A aba Próximas semanas (mock 5): as paradas ATIVAS da semana, cada uma com
    quantas já têm cliente (agendamento em `STATUS_ATIVOS`)."""
    domingo = segunda + datetime.timedelta(days=6)
    paradas = list(
        ParadaMovel.objects.filter(fornecedor=fornecedor, ativa=True, data__gte=segunda, data__lte=domingo)
        .annotate(reservados=Count("agendamentos", filter=Q(agendamentos__status__in=STATUS_ATIVOS)))
        .select_related("regiao")
        .order_by("data", "horario_inicio", "id")
    )
    hoje = hoje_parede()
    vans = _vans_escolhidas(ParadaMovelVan, "parada", paradas)
    linhas = {p.origem_padrao_id for p in paradas if p.origem_padrao_id is not None}
    vans_da_linha = _vans_escolhidas(PadraoParadaMovelVan, "padrao", [PadraoParadaMovel(pk=pk) for pk in linhas])

    def vaga(parada):
        aqui = vans.get(parada.pk, [])
        fora = [van for van in vans_da_linha.get(parada.origem_padrao_id, []) if van not in aqui]
        return VagaDoDia(parada, parada.reservados, aqui, fora)

    dias = []
    for n in range(7):
        data = segunda + datetime.timedelta(days=n)
        dias.append(
            DiaDasVagas(
                data,
                [vaga(p) for p in paradas if p.data == data],
                data < hoje,
            )
        )
    return dias


def vagas_abertas_ate(fornecedor):
    """*"Vagas abertas até {data}"* — o último dia com parada ativa de hoje em
    diante, ou None. É o horizonte que o dono enxerga; o alerta de horizonte
    curto é da plataforma (§17.11.10)."""
    return (
        ParadaMovel.objects.filter(fornecedor=fornecedor, ativa=True, data__gte=hoje_parede())
        .order_by("-data")
        .values_list("data", flat=True)
        .first()
    )


def reservados_na_parada(parada):
    return parada.agendamentos.filter(status__in=STATUS_ATIVOS).count()


# ─── O roteiro (mock 2–4) ───


@dataclasses.dataclass(slots=True)
class ResultadoDoRoteiro:
    """O que o aviso do mock 4 precisa: os dias que ficaram como estavam porque
    têm cliente agendado. `ficaram`: as paradas que a mudança tirou do lugar e que
    seguem de pé só para quem já está (G122 (b), T-024) — os clientes delas
    recebem o pedido de remarcação. `avisados`: quantas reservas receberam.
    `aviso` e `retirar`: o que fazer DEPOIS do commit da mudança (o pedido
    nasce fora da transação do dono — ordem de lock, `pedido_remarcacao`)."""

    continuam: list = dataclasses.field(default_factory=list)
    ficaram: list = dataclasses.field(default_factory=list)
    avisados: int = 0
    aviso: dict | None = None
    retirar: list = dataclasses.field(default_factory=list)


def _como_a_linha_deixou(parada, foto):
    """A parada gerada ainda está exatamente como a linha do roteiro a deixou?
    `foto` é a linha ANTES da edição. Se não está, o dono mudou aquele dia
    (exceção de um dia) e editar o roteiro não passa por cima."""
    return (
        parada.regiao_id == foto["regiao_id"]
        and parada.horario_inicio == foto["horario_inicio"]
        and parada.vagas == foto["vagas"]
        and parada.data.weekday() == foto["dia_semana"]
        and parada.ativa == foto["ativo"]
    )


def _foto(padrao):
    return {
        "regiao_id": padrao.regiao_id,
        "horario_inicio": padrao.horario_inicio,
        "vagas": padrao.vagas,
        "dia_semana": padrao.dia_semana,
        "ativo": padrao.ativo,
        # T-028 — fora do `_como_a_linha_deixou`: a escolha é preferência, e a
        # parada que o gerador fez sem uma van (em outro lugar) continua sendo
        # "como a linha deixou".
        "vans": frozenset(van.pk for van in escolhidas(padrao)),
    }


def _levar_a_linha(parada, vans_da_linha, *, recopiar=True, **mudancas):
    """A parada acompanha a linha do roteiro, com a van escolhida dela
    (T-028): as escolhas saem antes da mudança — a de antes poderia estar em
    outro lugar no horário novo — e a da linha é copiada depois, deixando de
    fora a que não cabe (`copiar_escolhas`: alerta, nunca recusa).
    `recopiar=False` (a linha não mudou de lugar nem de van): a escolha da
    parada fica como está, se ainda couber nas vagas."""
    if not recopiar and len(escolhidas(parada)) <= mudancas.get("vagas", parada.vagas):
        editar_parada(parada, **mudancas)
        return
    editar_parada(parada, vans=[], **mudancas)
    if vans_da_linha and parada.ativa:
        copiar_escolhas(parada, vans_da_linha)


def _na_mesma_semana(data, dia_semana):
    return data + datetime.timedelta(days=dia_semana - data.weekday())


def _aplicar_nas_semanas(padrao, foto, resultado):
    """Leva a linha (já salva) às paradas que ela gerou, de agora em diante.
    Sem reserva e ainda como a linha deixou: acompanha. Com reserva: fica, e
    entra em `continuam` (só o nº de vagas acompanha, se for a única mudança e
    couber no reservado — "com cliente, só muda o nº de vagas", §3.5.5.9).
    Depois, cria as paradas que faltam no horizonte."""
    momento = agora()
    hoje = hoje_parede()
    vans_da_linha = escolhidas(padrao)
    mudou_as_vans = foto["vans"] != {van.pk for van in vans_da_linha}
    mudou_o_lugar = (foto["regiao_id"], foto["horario_inicio"], foto["dia_semana"], foto["ativo"]) != (
        padrao.regiao_id,
        padrao.horario_inicio,
        padrao.dia_semana,
        padrao.ativo,
    )
    geradas = list(
        ParadaMovel.objects.select_for_update()
        .filter(origem_padrao=padrao, data__gte=hoje - datetime.timedelta(days=6))
        .order_by("data", "horario_inicio", "id")  # D4: (início, id)
    )
    semanas_cobertas = set()
    for parada in geradas:
        semanas_cobertas.add(parada.data.isocalendar()[:2])
        if parada.intervalo(0)[0] <= momento:
            continue  # já começou: o passado não se reescreve
        if not _como_a_linha_deixou(parada, foto):
            continue
        reservados = reservados_na_parada(parada)
        if reservados:
            if not mudou_o_lugar and padrao.vagas != parada.vagas and padrao.vagas >= reservados:
                _levar_a_linha(parada, vans_da_linha, recopiar=mudou_as_vans, vagas=padrao.vagas)
            elif not mudou_o_lugar and padrao.vagas == parada.vagas and mudou_as_vans:
                _levar_a_linha(parada, vans_da_linha)
            elif mudou_o_lugar or padrao.vagas != parada.vagas:
                resultado.continuam.append(parada.data)
                if mudou_o_lugar:
                    # G122 (b), T-024: fica de pé só para quem já está. Mudada (a
                    # linha segue ativa), solta-se da linha — a semana dela ganha a
                    # parada no lugar novo, que é onde as sugestões vão buscar.
                    soltar = padrao.ativo
                    _so_para_quem_ja_esta(parada, reservados, soltar_da_linha=soltar)
                    resultado.ficaram.append(parada)
                    if soltar:
                        semanas_cobertas.discard(parada.data.isocalendar()[:2])
            continue
        nova_data = _na_mesma_semana(parada.data, padrao.dia_semana)
        if padrao.ativo and instante_local(nova_data, padrao.horario_inicio) <= momento:
            # Mudou para um dia desta semana que já passou: esta semana fica sem.
            editar_parada(parada, ativa=False)
            continue
        # Fechada pelo "Tirar do roteiro": a linha que volta a reabre.
        parada.fechada_pelo_roteiro = not padrao.ativo
        _levar_a_linha(
            parada,
            vans_da_linha,
            recopiar=mudou_o_lugar or mudou_as_vans,
            regiao=padrao.regiao,
            horario_inicio=padrao.horario_inicio,
            data=nova_data,
            vagas=padrao.vagas,
            ativa=padrao.ativo,
        )
    if padrao.ativo:
        _gerar_o_que_falta(padrao, semanas_cobertas, hoje, momento)


def _so_para_quem_ja_esta(parada, reservados, *, soltar_da_linha):
    """A parada que a mudança tirou do lugar e que tem cliente: sai da venda
    (`so_quem_ja_esta`) e fica com as vagas que os clientes usam — o teto não
    conta vaga que ninguém mais pode ocupar. Fecha sozinha quando esvazia
    (`pedido_remarcacao.fechar_esvaziadas`). A van escolhida desce junto
    (T-028: vans ≤ vagas), ficando primeiro as que atendem os clientes dela —
    é o *"Previsto"* deles."""
    parada.so_quem_ja_esta = True
    if soltar_da_linha:
        parada.origem_padrao = None
    usadas = set(parada.agendamentos.filter(status__in=STATUS_ATIVOS).values_list("van_id", flat=True))
    vans = sorted(escolhidas(parada), key=lambda van: (van.pk not in usadas, van.pk))[:reservados]
    editar_parada(parada, vans=vans, vagas=reservados)


def _gerar_o_que_falta(padrao, semanas_cobertas, hoje, momento):
    """As datas do horizonte que a linha ainda não gerou — o mesmo critério do
    gerador (`horizonte._coberta`: semana já gerada pela linha, ou parada com a
    chave do UNIQUE). Aqui o teto RECUSA a linha inteira, porque o dono está na
    tela para decidir; no gerador ele só pula a data (§4.23.1 caso 4)."""
    ultima = ultimo_dia_do_horizonte()
    vans_da_linha = escolhidas(padrao)
    data = hoje + datetime.timedelta(days=(padrao.dia_semana - hoje.weekday()) % 7)
    while data <= ultima:
        if data.isocalendar()[:2] not in semanas_cobertas and instante_local(data, padrao.horario_inicio) > momento:
            ocupada = ParadaMovel.objects.filter(
                fornecedor_id=padrao.fornecedor_id,
                regiao_id=padrao.regiao_id,
                data=data,
                horario_inicio=padrao.horario_inicio,
            ).exists()
            if not ocupada:
                parada = declarar_parada(
                    ParadaMovel(
                        fornecedor_id=padrao.fornecedor_id,
                        regiao=padrao.regiao,
                        data=data,
                        horario_inicio=padrao.horario_inicio,
                        vagas=padrao.vagas,
                        origem_padrao=padrao,
                    )
                )
                if vans_da_linha:
                    # Como o gerador (3.5.5.10): a van que não cabe fica de fora.
                    copiar_escolhas(parada, vans_da_linha)
        data += datetime.timedelta(days=7)


def _reabrir_o_que_o_roteiro_fechou(padrao, resultado):
    """A linha tirada que volta: reabre, daqui em diante, as paradas que o
    *"Tirar do roteiro"* fechou, com as vagas da linha. O teto é conferido em
    cada uma (`editar_parada`, sob o lock da D3): estourou, nada é salvo e a
    tela mostra a colisão (mock 3)."""
    momento = agora()
    fechadas = (
        ParadaMovel.objects.select_for_update()
        .filter(origem_padrao=padrao, fechada_pelo_roteiro=True, ativa=False, data__gte=hoje_parede())
        .order_by("data", "horario_inicio", "id")  # D4: (início, id)
    )
    vans_da_linha = escolhidas(padrao)
    for parada in fechadas:
        if parada.intervalo(0)[0] <= momento:
            continue  # já começou: o passado não se reescreve
        _levar_a_linha(parada, vans_da_linha, ativa=True, vagas=padrao.vagas)
    # A que ainda estava de pé só para quem já estava (G122 (b)) volta a vender.
    for parada in (
        ParadaMovel.objects.select_for_update()
        .filter(origem_padrao=padrao, so_quem_ja_esta=True, ativa=True, data__gte=hoje_parede())
        .order_by("data", "horario_inicio", "id")
    ):
        parada.so_quem_ja_esta = False
        editar_parada(parada, vagas=max(parada.vagas, padrao.vagas))
        # O horário dos clientes dela voltou a ser o de sempre: o pedido de
        # remarcação aberto perde o efeito (depois do commit).
        resultado.retirar.extend(
            parada.agendamentos.filter(status__in=STATUS_ATIVOS).values_list("reserva_id", flat=True)
        )


def _com_colisao(fornecedor, funcao, *, excluir_do_padrao=None, excluir=(), por_dia_da_semana):
    """Roda `funcao` numa transação; a `TetoDeVansEstourado` vira `TetoNaTela`
    com a linha da colisão, lida ANTES do rollback (ainda sob o lock)."""
    with transaction.atomic():
        try:
            return funcao()
        except TetoDeVansEstourado as erro:
            excluidas = set(excluir)
            # `excluir_do_padrao`: os pks das linhas salvas nesta transação (a
            # lista é preenchida por `funcao`) — a colisão nunca cita a própria linha.
            ids = [pk for pk in (excluir_do_padrao or []) if pk is not None]
            if ids:
                excluidas |= set(ParadaMovel.objects.filter(origem_padrao_id__in=ids).values_list("pk", flat=True))
            raise TetoNaTela(str(erro), _colisao(fornecedor, erro.instante, excluidas, por_dia_da_semana)) from erro


def _travar(fornecedor_id):
    """D3 — o mesmo `FOR UPDATE` no `Fornecedor` de `parada_movel.conferir_parada`,
    tomado ANTES de ler a linha do roteiro e as paradas dela: duas edições do
    roteiro (ou a edição e o gerador do horizonte) se serializam aqui."""
    return Fornecedor.objects.select_for_update().get(pk=fornecedor_id)


def salvar_linha_do_roteiro(padrao, *, vans=None, pedido_por=None, alcance=PARA_SEMPRE, de=None, ate=None):
    """Linha nova ou editada (mock 2 e 4). `vans`: *"Qual van vai?"* (T-028) —
    vazio = *"Qualquer van"*; `None` mantém a escolha que a linha tem.

    T-024 (§17.11.11): com `pedido_por` (o dono que salvou), os clientes da
    parada que a mudança tirou do lugar recebem o pedido de remarcação.
    `alcance=PERIODO` (*"Só por um período"*, de/até): a linha NÃO muda — só as
    paradas dela no período (`_aplicar_no_periodo`).

    Tudo numa transação, sob o lock do
    teto (D3 — `declarar_parada`/`editar_parada` travam o `Fornecedor`): se uma
    parada das semanas abertas estourar o teto, nada é salvo e a tela mostra a
    colisão (mock 3). Linha nova com a chave de uma linha tirada do roteiro
    reativa aquela linha — o UNIQUE do roteiro não olha `ativo`."""
    fornecedor = padrao.fornecedor
    alvos = []
    if alcance == PERIODO:
        if padrao.pk is None:
            raise HorarioInvalido("Por um período, mude um horário que já está no roteiro.")
        alvos.append(padrao.pk)
        resultado = _com_colisao(
            fornecedor,
            lambda: _aplicar_no_periodo(padrao, de, ate, tirar=False, vans=vans),
            excluir_do_padrao=alvos,
            por_dia_da_semana=False,
        )
        return _depois_do_commit(resultado, pedido_por)

    def salvar():
        _travar(fornecedor.pk)
        alvo = padrao
        if padrao.pk is None:
            tirada = (
                PadraoParadaMovel.objects.select_for_update()
                .filter(
                    fornecedor=fornecedor,
                    regiao_id=padrao.regiao_id,
                    dia_semana=padrao.dia_semana,
                    horario_inicio=padrao.horario_inicio,
                    ativo=False,
                )
                .first()
            )
            if tirada is not None:
                tirada.vagas = padrao.vagas
                tirada.ativo = True
                alvo = tirada
            foto = None
        else:
            tirada = None
            antes = PadraoParadaMovel.objects.select_for_update().get(pk=padrao.pk)
            if antes.fornecedor_id != fornecedor.pk:
                raise ValueError("A linha do roteiro não muda de fornecedor.")
            if not antes.ativo:
                # Outra aba tirou a linha enquanto esta editava: salvar aqui a
                # reativaria sem o dono pedir.
                raise ValidationError(MENSAGEM_LINHA_TIRADA)
            foto = _foto(antes)
        alvos.append(alvo.pk)
        if tirada is not None and vans is None:
            vans_do_alvo = []  # a tirada volta "Qualquer van", a menos que a tela escolha
        else:
            vans_do_alvo = vans
        conferir_padrao(alvo, vans_do_alvo)
        alvo.save()
        if vans_do_alvo is not None:
            _gravar_escolhas(PadraoParadaMovelVan, "padrao", alvo, vans_do_alvo)
        resultado = ResultadoDoRoteiro()
        if foto is None:
            # Linha nova, ou a tirada que volta. A que volta reabre as paradas
            # que o "Tirar do roteiro" fechou (com as vagas de agora); a fechada
            # à mão — o feriado — continua fechada, senão venderia um dia em que
            # a van não sai (decisão da Thábata, 11/12/2026). Depois, cria as
            # semanas que a linha ainda não cobre.
            if tirada is not None:
                _reabrir_o_que_o_roteiro_fechou(alvo, resultado)
            semanas = {
                p.isocalendar()[:2]
                for p in ParadaMovel.objects.filter(origem_padrao_id=alvo.pk).values_list("data", flat=True)
            }
            _gerar_o_que_falta(alvo, semanas, hoje_parede(), agora())
        else:
            _aplicar_nas_semanas(alvo, foto, resultado)
            _preparar_aviso(resultado, foto, PARA_SEMPRE, None, None)
        return resultado

    resultado = _com_colisao(fornecedor, salvar, excluir_do_padrao=alvos, por_dia_da_semana=True)
    return _depois_do_commit(resultado, pedido_por)


MENSAGEM_LINHA_TIRADA = "Essa linha saiu do roteiro. Abra o roteiro de novo para ver como ele está."



def tirar_do_roteiro(padrao, *, pedido_por=None, alcance=PARA_SEMPRE, de=None, ate=None):
    """*"Tirar do roteiro"* (mock 2, 4): a linha se desliga (`ativo=False` — não
    se apaga, senão a parada dela renasceria, T-018) e fecha as paradas que ela
    gerou de agora em diante, menos as que têm cliente — essas voltam em
    `continuam`, saem da venda (`so_quem_ja_esta`, G122 (b)) e, com
    `pedido_por`, os clientes delas recebem o pedido de remarcação (T-024).
    `alcance=PERIODO`: a linha fica; só as paradas do período fecham."""
    if alcance == PERIODO:
        resultado = _com_colisao(
            padrao.fornecedor,
            lambda: _aplicar_no_periodo(padrao, de, ate, tirar=True),
            por_dia_da_semana=False,
        )
        return _depois_do_commit(resultado, pedido_por)
    with transaction.atomic():
        _travar(padrao.fornecedor_id)
        antes = PadraoParadaMovel.objects.select_for_update().get(pk=padrao.pk)
        foto = _foto(antes)
        antes.ativo = False
        antes.save()
        resultado = ResultadoDoRoteiro()
        _aplicar_nas_semanas(antes, foto, resultado)
        # Com cliente, a parada não fecha — está em `continuam` mesmo sem mudar vagas.
        _preparar_aviso(resultado, foto, PARA_SEMPRE, None, None)
    return _depois_do_commit(resultado, pedido_por)


def _preparar_aviso(resultado, foto, alcance, de, ate):
    """Dentro da transação da mudança: QUEM recebe o pedido de remarcação
    (T-024) — as reservas das paradas que ficaram só para quem já está — e o
    texto da mudança. O pedido em si nasce depois do commit (`_depois_do_commit`)."""
    if not resultado.ficaram:
        return
    regiao = Regiao.objects.get(pk=foto["regiao_id"])
    resultado.aviso = {
        "reservas": [(a.reserva.pk, a.inicio) for a in atingidos(agendamentos_nas_paradas(resultado.ficaram))],
        "alcance": alcance,
        "mudanca": frase_da_mudanca_movel(regiao, foto["dia_semana"], foto["horario_inicio"], alcance, de, ate),
        "de": de,
        "ate": ate,
    }


def _depois_do_commit(resultado, pedido_por):
    """Já fora da transação do dono (ordem de lock: o pedido trava a Reserva
    primeiro, `pedido_remarcacao.pedir_remarcacao`): os pedidos que perderam o
    efeito saem, e os clientes atingidos recebem o pedido — com `pedido_por`
    (sem ele, quem chamou não é a tela do dono e ninguém é avisado)."""
    if resultado.retirar:
        retirar_pedidos(sorted(set(resultado.retirar)))
    if pedido_por is not None and resultado.aviso:
        aviso = resultado.aviso
        resultado.avisados = avisar_atingidos(
            aviso["reservas"],
            pedido_por=pedido_por,
            alcance=aviso["alcance"],
            mudanca=aviso["mudanca"],
            de=aviso["de"],
            ate=aviso["ate"],
            fechar_ao_sair=aviso.get("fechar_ao_sair"),
        )
    return resultado


def atingidos_pelo_roteiro(padrao, *, tirar, alcance=PARA_SEMPRE, de=None, ate=None):
    """Quem a mudança da linha atinge (*"2 clientes agendados no que saiu"*,
    mock) — a folha mostra ANTES de salvar, sem lock: o que vale é o que o
    serviço decide ao salvar. `padrao` traz os valores novos (ou a linha, no
    *"Tirar"*); a linha salva é relida do banco."""
    antes = PadraoParadaMovel.objects.get(pk=padrao.pk)
    foto = _foto(antes)
    mudou = tirar or (antes.regiao_id, antes.horario_inicio, antes.dia_semana) != (
        padrao.regiao_id,
        padrao.horario_inicio,
        padrao.dia_semana,
    )
    if not mudou:
        return []
    paradas = ParadaMovel.objects.filter(origem_padrao=antes, ativa=True, data__gte=hoje_parede())
    if alcance == PERIODO and de is not None and ate is not None:
        paradas = paradas.filter(data__gte=de, data__lte=ate)
    momento = agora()
    alvo = [p for p in paradas if p.intervalo(0)[0] > momento and _como_a_linha_deixou(p, foto)]
    return atingidos(agendamentos_nas_paradas(alvo))


def _conferir_periodo(de, ate):
    if de is None or ate is None:
        raise HorarioInvalido("Diga de quando até quando.")
    if ate < de:
        raise HorarioInvalido("O fim do período precisa ser depois do começo.")
    if ate < hoje_parede():
        raise HorarioInvalido("Esse período já passou.")


def _paradas_do_periodo(padrao, de, ate):
    return list(
        ParadaMovel.objects.select_for_update()
        .filter(origem_padrao=padrao, ativa=True, data__gte=max(de, hoje_parede()), data__lte=ate)
        .order_by("data", "horario_inicio", "id")  # D4: (início, id)
    )


def _aplicar_no_periodo(padrao, de, ate, *, tirar, vans=None):
    """*"Só por um período"* no Pet Móvel (§17.11.11): a linha do roteiro fica
    como está — *"Depois de {até} volta o horário de sempre"* — e só as paradas
    que ela gerou no período mudam, como a exceção de um dia, em lote.

    Sem cliente: fecha (`tirar`) ou vai para o lugar novo. Com cliente: fica de
    pé só para quem já está (G122 (b)) e, na mudança, o lugar novo daquele dia
    nasce como vaga *"Só nesta semana"* — onde as sugestões vão buscar."""
    _conferir_periodo(de, ate)
    _travar(padrao.fornecedor_id)
    antes = PadraoParadaMovel.objects.select_for_update().get(pk=padrao.pk)
    if antes.fornecedor_id != padrao.fornecedor_id:
        raise ValueError("A linha do roteiro não muda de fornecedor.")
    if not antes.ativo:
        raise ValidationError(MENSAGEM_LINHA_TIRADA)
    foto = _foto(antes)
    # T-028 — no período a linha não muda: a van que vai às paradas mudadas é a
    # da folha, ou a da linha se a folha não disse. Ela é conferida em cada
    # parada (`editar_parada`/`declarar_parada` — o dono está na tela, e a van em
    # outro lugar RECUSA, como no M11), nunca contra as outras linhas do roteiro.
    vans_do_periodo = escolhidas(antes) if vans is None else list(vans)
    if not tirar:
        conferir_padrao(padrao, [])  # a cidade nova é coberta, o horário está na grade
        if len(vans_do_periodo) > padrao.vagas:
            raise MaisVansQueVagas(padrao.vagas)
    resultado = ResultadoDoRoteiro()
    momento = agora()
    for parada in _paradas_do_periodo(antes, de, ate):
        if parada.intervalo(0)[0] <= momento or not _como_a_linha_deixou(parada, foto):
            continue  # já começou, ou o dono já mexeu naquele dia
        nova_data = _na_mesma_semana(parada.data, padrao.dia_semana)
        reservados = reservados_na_parada(parada)
        if not reservados:
            if tirar:
                editar_parada(parada, ativa=False)
            elif instante_local(nova_data, padrao.horario_inicio) <= momento:
                editar_parada(parada, ativa=False)
            else:
                editar_parada(
                    parada,
                    vans=[],
                    regiao=padrao.regiao,
                    horario_inicio=padrao.horario_inicio,
                    data=nova_data,
                    vagas=padrao.vagas,
                )
                if vans_do_periodo:
                    editar_parada(parada, vans=vans_do_periodo)
            continue
        resultado.continuam.append(parada.data)
        _so_para_quem_ja_esta(parada, reservados, soltar_da_linha=not tirar)
        resultado.ficaram.append(parada)
        if not tirar and instante_local(nova_data, padrao.horario_inicio) > momento:
            declarar_parada(
                ParadaMovel(
                    fornecedor_id=padrao.fornecedor_id,
                    regiao=padrao.regiao,
                    data=nova_data,
                    horario_inicio=padrao.horario_inicio,
                    vagas=padrao.vagas,
                ),
                vans_do_periodo,
            )
    _preparar_aviso(resultado, foto, PERIODO, de, ate)
    return resultado


# ─── Um dia só (mock 5–7) ───


def salvar_vaga_do_dia(parada, vans=None):
    """Vaga extra (parada nova, sem `origem_padrao` → *"Só nesta semana"*) ou a
    edição de um dia. A regra de *"com cliente, só muda o nº de vagas"*, o teto e
    a van escolhida (T-028 — `VanEmOutroLugar`, que a tela mostra como no mock
    M11) são do `conferir_parada`; aqui só se acrescenta a linha da colisão."""
    fornecedor = parada.fornecedor
    if parada.pk is None:
        return _com_colisao(fornecedor, lambda: declarar_parada(parada, vans), por_dia_da_semana=False)
    return _com_colisao(
        fornecedor, lambda: editar_parada(parada, vans), excluir=[parada.pk], por_dia_da_semana=False
    )


def fechar_vaga_do_dia(parada):
    """*"Fechar este horário"* — só sem cliente (`ParadaComReserva` do serviço)."""
    return editar_parada(parada, ativa=False)


# ═══════════════════════════ Pet Shop ═══════════════════════════


@dataclasses.dataclass(frozen=True, slots=True)
class Intervalo:
    inicio: datetime.time
    fim: datetime.time

    def __str__(self):
        return f"{hora_curta(self.inicio)} às {hora_curta(self.fim)}"


@dataclasses.dataclass(frozen=True, slots=True)
class DiaDaLoja:
    dia_semana: int
    nome: str
    intervalos: list

    @property
    def fechado(self):
        return not self.intervalos


def _intervalos_da_loja(fornecedor):
    por_dia = {dia: [] for dia in DiaSemana.values}
    for regra in RegraDisponibilidade.objects.filter(fornecedor=fornecedor, profissional__isnull=True).order_by(
        "dia_semana", "hora_inicio"
    ):
        por_dia[regra.dia_semana].append(Intervalo(regra.hora_inicio, regra.hora_fim))
    return por_dia


def horario_da_loja(fornecedor):
    """As 7 linhas da aba Horário da loja (P1): os intervalos da loja por dia da
    semana. Sem intervalo = *"Fechado"*."""
    por_dia = _intervalos_da_loja(fornecedor)
    return [DiaDaLoja(dia, _DIAS[dia], por_dia[dia]) for dia in DiaSemana.values]


def profissionais_que_atendem(fornecedor):
    """*"3 profissionais atendem · até 3 clientes ao mesmo tempo"* — a capacidade
    do Pet Shop é DERIVADA (§3.5.5.1, §10.8 D2): um cliente por profissional."""
    return Profissional.objects.filter(fornecedor=fornecedor, atende=True, ativo=True).count()


class HorarioInvalido(Exception):
    """O que o dono digitou não forma um horário (fora da grade, fim antes do
    início, intervalos que se cruzam) — volta para a tela com o motivo."""


def _conferir_intervalos(intervalos):
    ordenados = sorted(intervalos, key=lambda i: i.inicio)
    for intervalo in ordenados:
        if intervalo.fim <= intervalo.inicio:
            raise HorarioInvalido(f"{intervalo}: o fim precisa ser depois do início.")
        for hora in (intervalo.inicio, intervalo.fim):
            if hora.minute % MINUTOS_DA_GRADE or hora.second:
                raise HorarioInvalido("Horários de 30 em 30 minutos.")
    for anterior, seguinte in zip(ordenados, ordenados[1:], strict=False):
        if seguinte.inicio < anterior.fim:
            raise HorarioInvalido(f"{anterior} e {seguinte} se cruzam — junte num intervalo só.")
    return ordenados


def _agendamentos_da_loja(fornecedor):
    return Agendamento.objects.filter(profissional__fornecedor=fornecedor, status__in=STATUS_ATIVOS)


def _dentro(inicio_local, fim_local, intervalos):
    return any(i.inicio <= inicio_local and fim_local <= i.fim for i in intervalos)


def _fora_do_horario(agendamento, dia_semana, intervalos, fuso):
    inicio = agendamento.inicio.astimezone(fuso)
    fim = agendamento.fim.astimezone(fuso)
    if inicio.weekday() != dia_semana:
        return False
    # Atendimento que atravessa a meia-noite fica fora de qualquer intervalo do dia.
    fim_hora = fim.time() if fim.date() == inicio.date() else datetime.time.max
    return not _dentro(inicio.time(), fim_hora, intervalos)


def atingidos_pelo_horario(fornecedor, dia_semana, intervalos, alcance=None, de=None, ate=None):
    """Quem fica fora do horário novo (*"3 clientes agendados no que saiu"*) — a
    folha mostra antes de salvar. No período, só as datas de `de` a `ate`."""
    ordenados = _conferir_intervalos(intervalos)
    fuso = fuso_parede()
    fora = []
    for agendamento in _agendamentos_da_loja(fornecedor).filter(inicio__gt=agora()).select_related(
        "reserva__cliente__user", "reserva__fornecedor", "pet"
    ):
        if alcance == PERIODO and not (de <= agendamento.inicio.astimezone(fuso).date() <= ate):
            continue
        if _fora_do_horario(agendamento, dia_semana, ordenados, fuso):
            fora.append(agendamento)
    return atingidos(fora)


def salvar_horario_do_dia(fornecedor, dia_semana, intervalos, *, pedido_por=None, alcance=PARA_SEMPRE, de=None, ate=None):
    """P2 — troca as regras da LOJA de um dia da semana. Lista vazia = *"Fechado
    às segundas"*. A mudança vale para as reservas novas na hora; o agendamento
    já marcado nunca é tocado — volta em `continuam` a data de quem ficou fora do
    horário novo (P3) e, com `pedido_por`, recebe o pedido de remarcação (T-024).

    `alcance=PERIODO` (decisão da Thábata, 11/12/2026): a regra da loja fica, e em
    cada dia do período as horas que saíram FECHAM (`Bloqueio` da loja, em volta
    de quem já está agendado). Abrir hora nova só por um período é step 2."""
    validar_declaracao(fornecedor)
    ordenados = _conferir_intervalos(intervalos)
    if alcance == PERIODO:
        continuam, aviso = _horario_no_periodo(fornecedor, dia_semana, ordenados, de, ate)
        _depois_do_commit(ResultadoDoRoteiro(aviso=aviso), pedido_por)
        return continuam
    # G122 (c) — a reserva trava os profissionais na ordem do plano, e aqui é por
    # id: o deadlock possível vira a mensagem do §10.6, nunca 500 (§10.8).
    with traduzindo_concorrencia(), transaction.atomic():
        # §10.9 E — o mesmo FOR UPDATE nos ATENDE da loja que `criar_reserva` e o
        # bloqueio da loja tomam: a reserva que leu o horário antigo comita antes
        # e entra em `continuam`, ou espera e lê o horário novo. Nunca some.
        _travar_profissionais(fornecedor, None)
        RegraDisponibilidade.objects.filter(
            fornecedor=fornecedor, profissional__isnull=True, dia_semana=dia_semana
        ).delete()
        for intervalo in ordenados:
            regra = RegraDisponibilidade(
                fornecedor=fornecedor,
                dia_semana=dia_semana,
                hora_inicio=intervalo.inicio,
                hora_fim=intervalo.fim,
            )
            regra.full_clean()
            regra.save()
        fuso = fuso_parede()
        continuam = set()
        fora = []
        dentro = set()
        for agendamento in _agendamentos_da_loja(fornecedor).filter(fim__gt=agora()).select_related(
            "reserva__cliente__user", "reserva__fornecedor", "pet"
        ):
            if _fora_do_horario(agendamento, dia_semana, ordenados, fuso):
                continuam.add(agendamento.inicio.astimezone(fuso).date())
                if agendamento.inicio > agora():
                    fora.append(agendamento)
            elif agendamento.inicio.astimezone(fuso).weekday() == dia_semana:
                dentro.add(agendamento.reserva_id)
        # O dono devolveu as horas: quem estava fora e voltou a caber no horário
        # de sempre não precisa mais remarcar — o pedido "de vez" perde o efeito.
        dentro -= {a.reserva_id for a in fora}
        retirar = list(
            PedidoRemarcacao.objects.filter(
                reserva_id__in=dentro,
                estado=PedidoRemarcacao.Estado.ABERTO,
                alcance=PARA_SEMPRE,
            ).values_list("reserva_id", flat=True)
        )
    aviso = {
        "reservas": [(a.reserva.pk, a.inicio) for a in atingidos(fora)],
        "alcance": PARA_SEMPRE,
        "mudanca": frase_da_mudanca_fixo(PARA_SEMPRE),
        "de": None,
        "ate": None,
    }
    _depois_do_commit(ResultadoDoRoteiro(aviso=aviso, retirar=retirar), pedido_por)
    return sorted(continuam)


def _sem(intervalos, menos):
    """Os pedaços de `intervalos` (hora de parede) que `menos` não cobre."""
    pedacos = []
    for intervalo in intervalos:
        cursor = intervalo.inicio
        for outro in sorted(menos, key=lambda i: i.inicio):
            if outro.fim <= cursor or outro.inicio >= intervalo.fim:
                continue
            if outro.inicio > cursor:
                pedacos.append(Intervalo(cursor, outro.inicio))
            cursor = max(cursor, outro.fim)
        if cursor < intervalo.fim:
            pedacos.append(Intervalo(cursor, intervalo.fim))
    return pedacos


MENSAGEM_PERIODO_SO_FECHA = (
    "Só por um período, dá para diminuir o horário, não aumentar. Para abrir mais horas, use “Para sempre”."
)


def _horario_no_periodo(fornecedor, dia_semana, novos, de, ate):
    """O horário da loja *"Só por um período"*: em cada {dia} de `de` a `ate`,
    as horas do horário de sempre que não estão em `novos` fecham.

    Por PROFISSIONAL (revisor de agenda): um `Bloqueio` da loja em volta de um
    cliente deixaria aberto, para todos os outros profissionais, o buraco que
    só o profissional dele ocupa. Então cada profissional que segue o horário da
    loja naquele dia ganha `Bloqueio` próprio nos pedaços em que está livre; o
    pedaço em que ele atende fica aberto só por esse cliente e fecha quando ele
    sai pelo pedido (`fechar_ao_sair`, `pedido_remarcacao._depois_da_resposta`).
    O profissional com regra própria naquele dia (D2) não segue o horário da
    loja e fica de fora (G129).

    Devolve as datas com cliente fora (`continuam`) e o aviso a fazer depois do
    commit."""
    _conferir_periodo(de, ate)
    de = max(de, hoje_parede())
    fuso = fuso_parede()
    continuam = set()
    fora = {}
    fechar_ao_sair = {}
    with traduzindo_concorrencia(), transaction.atomic():
        # §10.9 E, como o horário de sempre — e a regra da loja só é lida DEPOIS
        # do lock: o "Para sempre" de outra aba já comitou ou espera.
        travados = _travar_profissionais(fornecedor, None)
        atuais = _intervalos_da_loja(fornecedor)[dia_semana]
        if _sem(novos, atuais):
            raise HorarioInvalido(MENSAGEM_PERIODO_SO_FECHA)
        saem = _sem(atuais, novos)
        com_regra_propria = set(
            RegraDisponibilidade.objects.filter(
                fornecedor=fornecedor, profissional__isnull=False, dia_semana=dia_semana
            ).values_list("profissional_id", flat=True)
        )
        profissionais = [p for p in travados if p.pk not in com_regra_propria]
        data = de + datetime.timedelta(days=(dia_semana - de.weekday()) % 7)
        while data <= ate:
            for pedaco in saem:
                inicio = max(instante_local(data, pedaco.inicio), _agora_na_grade())
                fim = instante_local(data, pedaco.fim)
                if fim <= inicio:
                    continue
                for profissional in profissionais:
                    ocupados = list(
                        _agendamentos_da_loja(fornecedor)
                        .filter(profissional=profissional, inicio__lt=fim, fim__gt=inicio)
                        .select_related("reserva__cliente__user", "reserva__fornecedor", "pet")
                    )
                    for agendamento in ocupados:
                        continuam.add(agendamento.inicio.astimezone(fuso).date())
                        if agendamento.inicio > agora():
                            fora[agendamento.pk] = agendamento
                            fechar_ao_sair.setdefault(agendamento.reserva_id, []).append(
                                {
                                    "profissional": profissional.pk,
                                    "inicio": max(agendamento.inicio, inicio).isoformat(),
                                    "fim": min(agendamento.fim, fim).isoformat(),
                                }
                            )
                    for livre_inicio, livre_fim in _livres(inicio, fim, [(a.inicio, a.fim) for a in ocupados]):
                        salvar_bloqueio(
                            Bloqueio(
                                fornecedor=fornecedor,
                                profissional=profissional,
                                inicio=livre_inicio,
                                fim=livre_fim,
                                motivo=MOTIVO_DO_PERIODO,
                            )
                        )
            data += datetime.timedelta(days=7)
    aviso = {
        "reservas": [(a.reserva.pk, a.inicio) for a in atingidos(fora.values())],
        "alcance": PERIODO,
        "mudanca": frase_da_mudanca_fixo(PERIODO, de, ate),
        "de": de,
        "ate": ate,
        "fechar_ao_sair": fechar_ao_sair,
    }
    return sorted(continuam), aviso


@dataclasses.dataclass(frozen=True, slots=True)
class FechadoNoDia:
    """Um `Bloqueio` recortado ao dia da tela — da loja, ou de uma pessoa
    (`quem`, G134): *"Paulo · fechado das 8h às 9h"*."""

    inicio: datetime.datetime
    fim: datetime.datetime
    motivo: str
    dia_todo: bool
    quem: str = ""

    def __str__(self):
        if self.dia_todo:
            texto = "Fechado o dia todo"
        else:
            texto = f"Fechado das {hora_parede(self.inicio)} às {hora_parede(self.fim)}"
        return f"{self.quem} · {texto[0].lower()}{texto[1:]}" if self.quem else texto


@dataclasses.dataclass(frozen=True, slots=True)
class ViagemNoDia:
    """A viagem do taxi dog de quem também atende, num dia de Próximas semanas
    (T-094, G144 (c) · `vagas-e-horarios.html` P8, D6): a queda da capacidade
    naquele horário, com o número que o tutor consegue reservar (§4.18)."""

    nome: str
    inicio: datetime.datetime
    fim: datetime.datetime
    clientes: int

    @property
    def janela(self):
        return f"{hora_parede(self.inicio)}–{hora_parede(self.fim)}"

    @property
    def ate(self):
        return f"até {self.clientes} cliente{'' if self.clientes == 1 else 's'}" if self.clientes else "nenhum cliente"

    def __str__(self):
        return (
            f"{self.nome} dirige o taxi dog das {hora_parede(self.inicio)} às {hora_parede(self.fim)}"
            f" · {self.ate} nesse horário"
        )


@dataclasses.dataclass(frozen=True, slots=True)
class DiaDaSemanaDaLoja:
    data: datetime.date
    intervalos: list
    agendamentos: int
    fechados: list
    passado: bool
    viagens: tuple = ()  # `ViagemNoDia`, pela hora


def _capacidade_do_dia(fornecedor, data, agendamentos):
    """Início (UTC) → quantas pessoas a grade do tutor oferece, sem os agendamentos
    do dia (`ignorar`): uma conta por dia, não por viagem."""
    return {
        h.inicio: len(h.profissionais)
        for h in horarios_livres_fixo(fornecedor, data, MINUTOS_DA_GRADE, ignorar=agendamentos)
    }


def _clientes_na_janela(livres, expediente, inicio, fim):
    """O {n} do *"até {n} clientes nesse horário"*: quantas pessoas a grade do tutor
    oferece em cada início de 30 min que a janela pega, o menor deles — a MESMA
    conta da grade (`horarios_livres_fixo`, §10.8 D2), que já tira quem dirige na
    janela da viagem e desconta os bloqueios. É a capacidade do horário: os
    agendamentos do dia não entram (`ignorar`), como no *"até 3 clientes ao mesmo
    tempo"* do cabeçalho; o que já está vendido a agenda mostra. Só conta a linha do
    `expediente`: a ponta da viagem com a loja fechada não é falta de vaga."""
    linha = inicio_da_linha(inicio)
    contagens = []
    while linha < fim:
        if linha in expediente:
            contagens.append(livres.get(linha, 0))
        linha += datetime.timedelta(minutes=MINUTOS_DA_GRADE)
    return min(contagens) if contagens else 0


def _limites_do_dia(data):
    return instante_local(data, datetime.time(0)), instante_local(data + datetime.timedelta(days=1), datetime.time(0))


def proximas_semanas_fixo(fornecedor, segunda):
    """P4 — cada dia com o horário que vale, quantos agendamentos já tem e o que
    está fechado só naquele dia (o `Bloqueio` da loja, com o motivo que só o
    dono vê; e o de cada pessoa, com o nome dela — G134)."""
    por_dia = _intervalos_da_loja(fornecedor)
    inicio_semana = _limites_do_dia(segunda)[0]
    fim_semana = _limites_do_dia(segunda + datetime.timedelta(days=6))[1]
    bloqueios = list(
        Bloqueio.objects.filter(fornecedor=fornecedor, inicio__lt=fim_semana, fim__gt=inicio_semana)
        # Os de uma pessoa que o "Só por um período" cria em volta dos clientes
        # são a mecânica do horário novo, não um fechamento que o dono pediu: o
        # dia já mostra o horário do período.
        .exclude(profissional__isnull=False, motivo=MOTIVO_DO_PERIODO)
        .select_related("profissional")
        .order_by("inicio", "profissional_id")
    )
    fuso = fuso_parede()
    contagem = {}
    for inicio in _agendamentos_da_loja(fornecedor).filter(
        inicio__gte=inicio_semana, inicio__lt=fim_semana
    ).values_list("inicio", flat=True):
        dia = inicio.astimezone(fuso).date()
        contagem[dia] = contagem.get(dia, 0) + 1
    # T-094 — as viagens de quem também atende (quem só dirige não tira ninguém da grade).
    viagens_do_dia = {}
    for viagem in (
        ViagemTaxiDog.objects.filter(
            fornecedor=fornecedor,
            motorista__atende=True,
            motorista__ativo=True,
            janela_inicio__lt=fim_semana,
            janela_fim__gt=inicio_semana,
        )
        .select_related("motorista")
        .order_by("janela_inicio", "id")
    ):
        viagens_do_dia.setdefault(viagem.janela_inicio.astimezone(fuso).date(), []).append(viagem)
    hoje = hoje_parede()
    dias = []
    for n in range(7):
        data = segunda + datetime.timedelta(days=n)
        comeco, fim = _limites_do_dia(data)
        viagens = viagens_do_dia.get(data, [])
        if viagens:
            do_dia = list(
                _agendamentos_da_loja(fornecedor).filter(inicio__lt=fim, fim__gt=comeco).values_list("pk", flat=True)
            )
            capacidade = _capacidade_do_dia(fornecedor, data, do_dia)
            expediente = inicios_do_expediente(fornecedor, data)
            viagens = tuple(
                ViagemNoDia(
                    v.motorista.nome,
                    v.janela_inicio,
                    v.janela_fim,
                    _clientes_na_janela(capacidade, expediente, v.janela_inicio, v.janela_fim),
                )
                for v in viagens
            )
        dias.append(
            DiaDaSemanaDaLoja(
                data,
                por_dia[data.weekday()],
                contagem.get(data, 0),
                [
                    FechadoNoDia(
                        max(b.inicio, comeco),
                        min(b.fim, fim),
                        b.motivo,
                        b.inicio <= comeco and b.fim >= fim,
                        b.profissional.nome if b.profissional_id else "",
                    )
                    for b in bloqueios
                    if b.inicio < fim and b.fim > comeco
                ],
                data < hoje,
                tuple(viagens),
            )
        )
    return dias


# O `max_length` de `Bloqueio.motivo` — a tela recusa em vez de cortar calada (§4.23).
MOTIVO_MAX = Bloqueio._meta.get_field("motivo").max_length


class FechamentoComCliente(Exception):
    """P5 — o período pega agendamento: fechar por cima de cliente é o
    cancelamento pelo fornecedor (`cancelamentos.md` §5.1), não esta tela. Leva
    os agendamentos e os pedaços livres em volta deles, para o botão *"Fechar
    das 14h às 15h e das 16h às 18h"*."""

    def __init__(self, mensagem, agendamentos, livres):
        super().__init__(mensagem)
        self.mensagem = mensagem
        self.agendamentos = agendamentos
        self.livres = livres

    @property
    def texto_dos_livres(self):
        partes = [f"das {hora_parede(i)} às {hora_parede(f)}" for i, f in self.livres]
        if not partes:
            return ""
        return partes[0] if len(partes) == 1 else f"{', '.join(partes[:-1])} e {partes[-1]}"


def _agora_na_grade():
    """`agora()` arredondado para cima na grade (§3.5.1): nenhum início de
    atendimento cabe entre os dois, e a tela diz *"das 9h30"*, não *"das 9h07"*."""
    momento = agora().replace(second=0, microsecond=0)
    resto = momento.minute % MINUTOS_DA_GRADE
    if resto or agora() > momento:
        momento += datetime.timedelta(minutes=MINUTOS_DA_GRADE - resto)
    return momento


def _livres(inicio, fim, ocupados):
    """`[inicio, fim)` menos a união dos ocupados — os pedaços livres, em ordem.
    Só de agora em diante (G122 (d)): com cliente em andamento, o pedaço que já
    passou não é oferecido, e fechar os livres não falha por causa dele."""
    inicio = max(inicio, _agora_na_grade())
    pedacos = []
    cursor = inicio
    for o_inicio, o_fim in sorted(ocupados):
        if o_inicio > cursor:
            pedacos.append((cursor, min(o_inicio, fim)))
        cursor = max(cursor, o_fim)
        if cursor >= fim:
            break
    if cursor < fim:
        pedacos.append((cursor, fim))
    return [(i, f) for i, f in pedacos if f > i]


def _mensagem_de_cliente(agendamentos, profissional=None):
    if len(agendamentos) == 1:
        a = agendamentos[0]
        abertura = f"Às {hora_parede(a.inicio)} tem cliente agendado ({a.pet.nome})."
    else:
        horarios = " e ".join(
            [", ".join(f"às {hora_parede(a.inicio)} ({a.pet.nome})" for a in agendamentos[:-1])]
            + [f"às {hora_parede(agendamentos[-1].inicio)} ({agendamentos[-1].pet.nome})"]
        )
        abertura = f"Tem cliente agendado {horarios}."
    if profissional is not None:
        abertura = abertura.replace("tem cliente agendado", f"{profissional.nome} tem cliente agendado", 1).replace(
            "Tem cliente agendado", f"{profissional.nome} tem cliente agendado", 1
        )
        return f"{abertura} Feche só os horários livres, ou passe o banho para outra pessoa na agenda do dia."
    return f"{abertura} Feche só os horários livres, ou cancele com o cliente pelo agendamento."


def _agendamentos_de(fornecedor, profissional):
    """Os agendamentos ativos da loja inteira, ou só os de uma pessoa."""
    if profissional is None:
        return _agendamentos_da_loja(fornecedor)
    return Agendamento.objects.filter(profissional=profissional, status__in=STATUS_ATIVOS)


def fechar_horarios(fornecedor, inicio, fim, motivo="", profissional=None):
    """P5 — fecha `[inicio, fim)` só naquele dia (o `Bloqueio` da loja). Com
    agendamento no meio, recusa com `FechamentoComCliente`. A trava contra a
    reserva simultânea é a do `salvar_bloqueio` (§10.9 E); a leitura daqui é só
    para a mensagem, e ele confere de novo sob o lock.

    `profissional` (G134, T-091): fecha a agenda de UMA pessoa — o `Bloqueio`
    dela, o mesmo que o Admin já sabia criar (§10.8 D2). É como o dono tira do
    banho quem vai dirigir o taxi dog naquele horário; só os clientes DELA
    contam como "com cliente". A loja continua vendendo com os outros."""
    validar_declaracao(fornecedor, profissional)
    if fim <= inicio:
        raise HorarioInvalido("O fim precisa ser depois do início.")
    if fim <= agora():
        raise HorarioInvalido("Esse horário já passou.")
    ocupados = list(
        _agendamentos_de(fornecedor, profissional)
        .filter(inicio__lt=fim, fim__gt=inicio)
        .select_related("pet")
        .order_by("inicio", "id")
    )
    if ocupados:
        raise FechamentoComCliente(
            _mensagem_de_cliente(ocupados, profissional),
            ocupados,
            _livres(inicio, fim, [(a.inicio, a.fim) for a in ocupados]),
        )
    motivo = motivo.strip()
    if len(motivo) > MOTIVO_MAX:
        raise HorarioInvalido(f"O motivo tem no máximo {MOTIVO_MAX} letras.")
    # G122 (c) — o deadlock com a reserva do tutor vira a mensagem (§10.8).
    with traduzindo_concorrencia():
        return salvar_bloqueio(
            Bloqueio(fornecedor=fornecedor, profissional=profissional, inicio=inicio, fim=fim, motivo=motivo)
        )


def fechar_pedacos_livres(fornecedor, inicio, fim, motivo="", profissional=None):
    """*"Fechar das 14h às 15h e das 16h às 18h"* — um `Bloqueio` por pedaço
    livre, numa transação: se um cliente entrou no meio, nada fecha."""
    with transaction.atomic():
        ocupados = list(_agendamentos_de(fornecedor, profissional).filter(inicio__lt=fim, fim__gt=inicio))
        pedacos = _livres(inicio, fim, [(a.inicio, a.fim) for a in ocupados])
        if not pedacos:
            raise HorarioInvalido("Não sobrou horário livre nesse período.")
        return [fechar_horarios(fornecedor, i, f, motivo, profissional=profissional) for i, f in pedacos]


def quem_pode_ser_fechado(fornecedor):
    """As pessoas que a folha *"Fechar"* (P5) oferece além da loja inteira — quem
    atende e está ativo, por ordem de cadastro. Com uma só, a loja inteira é ela:
    a escolha não aparece."""
    pessoas = list(Profissional.objects.filter(fornecedor=fornecedor, atende=True, ativo=True).order_by("id"))
    return pessoas if len(pessoas) > 1 else []

