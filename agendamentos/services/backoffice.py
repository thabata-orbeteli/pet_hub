"""Back-office da dona — leituras (`docs/arch/telas.md` §17.11.19 D, E; §17.11.18 —
T-072).

O que a equipe vê para decidir: os cadastros em análise, as mudanças pendentes
(chave Pix, CNPJ, endereço da loja), os fornecedores aprovados e pausados, a ficha
de cada um com o histórico e o impacto de uma pausa. **Só leitura:** quem escreve
são os serviços de `fornecedores` (`services.aprovar/recusar/pausar/reativar`,
`mudancas.aprovar_mudanca/recusar_mudanca`), que travam a linha e gravam o
histórico.

**Sem escopo de empresa** — cruza todas, como o painel da equipe (§17.11.18). Quem
chama é a view protegida por `exige_superusuario`; nenhuma tela de fornecedor lê
daqui (§16.1).

Mora em `agendamentos` porque conta reservas (o impacto da pausa): `fornecedores`
não importa `agendamentos`.
"""

import dataclasses

from django.db.models import Count, Q

from contas.models import Membro, PerfilCliente
from fornecedores import mudancas
from fornecedores.cadastro import STATUS_JA_APROVADOS
from fornecedores.models import (
    AcaoAdministrativa,
    AtendimentoRegiao,
    Fornecedor,
    Profissional,
    Van,
)
from fornecedores.services import CIDADE_INTEIRA, area_declarada
from notificacoes import log_da_equipe
from nucleo.tempo import agora
from regioes.models import Regiao

from ..models import Agendamento, StatusAgendamento

Status = Fornecedor.Status
Mudanca = AcaoAdministrativa.Mudanca
Acao = AcaoAdministrativa.Acao


# ─── As listas ───


def cadastros_em_analise():
    """P8 — do mais antigo para o mais novo. A ordem é a do `atualizado_em`: em
    análise o cadastro é só leitura (A5), então ele é a hora do envio — só uma
    edição pelo Admin (emergência) o move."""
    return list(
        Fornecedor.objects.filter(status=Status.EM_ANALISE)
        .select_related("empresa", "endereco_regiao__pai")
        .order_by("atualizado_em", "id")
    )


def fornecedores_por_status(*status):
    return list(
        Fornecedor.objects.filter(status__in=status)
        .select_related("empresa", "endereco_regiao__pai")
        .order_by("nome", "id")
    )


@dataclasses.dataclass(frozen=True, slots=True)
class MudancaPendente:
    """Uma mudança esperando a dona, com o antigo e o novo lado a lado (E22, P14).
    `fornecedor` é a ficha de onde ela decide — para CNPJ e chave, que são da
    empresa, a primeira unidade dela (o histórico grava esse fornecedor como alvo)."""

    fornecedor: Fornecedor
    mudanca: str
    atual: object  # o valor aprovado que continua valendo (`None` = ainda não há, 15a)
    novo: object  # o pendente — o que a dona confere
    pedido_em: object  # `atualizado_em` da linha que guarda o pendente

    @property
    def rotulo(self):
        return Mudanca(self.mudanca).label


def mudancas_pendentes():
    """Toda mudança pendente (C16): chave Pix e CNPJ da empresa, endereço da loja do
    fornecedor. Só de quem já foi aprovado — antes disso a análise é a do cadastro
    inteiro (`mudancas`, A13). A mais antiga primeiro."""
    lista = []
    empresas_com_pendente = (
        Fornecedor.objects.filter(status__in=STATUS_JA_APROVADOS)
        .filter(
            Q(empresa__chave_pix_nova__isnull=False)
            | Q(empresa__cnpj_novo__isnull=False)
        )
        .select_related("empresa")
        .order_by("empresa_id", "id")
    )
    vistas = set()
    for fornecedor in empresas_com_pendente:
        if fornecedor.empresa_id in vistas:
            continue  # uma linha por empresa: a mudança é dela, não da unidade
        vistas.add(fornecedor.empresa_id)
        empresa = fornecedor.empresa
        if empresa.chave_pix_nova is not None:
            lista.append(
                MudancaPendente(
                    fornecedor,
                    Mudanca.CHAVE_PIX,
                    empresa.chave_pix,
                    empresa.chave_pix_nova,
                    empresa.atualizado_em,
                )
            )
        if empresa.cnpj_novo is not None:
            lista.append(
                MudancaPendente(
                    fornecedor,
                    Mudanca.CNPJ,
                    empresa.cnpj,
                    empresa.cnpj_novo,
                    empresa.atualizado_em,
                )
            )
    lojas = (
        Fornecedor.objects.filter(
            status__in=STATUS_JA_APROVADOS, endereco_novo_cep__isnull=False
        )
        .select_related("empresa", "endereco_regiao__pai")
        .order_by("id")
    )
    for fornecedor in lojas:
        lista.append(
            MudancaPendente(
                fornecedor,
                Mudanca.ENDERECO,
                endereco_atual(fornecedor),
                mudancas.endereco_pendente(fornecedor),
                fornecedor.atualizado_em,
            )
        )
    return sorted(lista, key=lambda m: (m.pedido_em, m.fornecedor.pk, m.mudanca))


def mudanca_pendente(fornecedor, mudanca):
    """A mudança `mudanca` pendente na ficha de `fornecedor`, ou `None`."""
    fornecedor = Fornecedor.objects.select_related(
        "empresa", "endereco_regiao__pai"
    ).get(pk=fornecedor.pk)
    novo = mudancas.pendente(fornecedor, mudanca)
    if novo is None:
        return None
    if mudanca == Mudanca.ENDERECO:
        return MudancaPendente(
            fornecedor,
            mudanca,
            endereco_atual(fornecedor),
            novo,
            fornecedor.atualizado_em,
        )
    empresa = fornecedor.empresa
    atual = empresa.chave_pix if mudanca == Mudanca.CHAVE_PIX else empresa.cnpj
    return MudancaPendente(fornecedor, mudanca, atual, novo, empresa.atualizado_em)


# ─── A ficha ───


def endereco_atual(fornecedor):
    if not fornecedor.endereco_cep:
        return None
    return mudancas.EnderecoDaLoja(
        cep=fornecedor.endereco_cep,
        **{
            campo: getattr(fornecedor, f"endereco_{campo}") or ""
            for campo in mudancas.CAMPOS_DO_ENDERECO[1:]
        },
    )


def cidade_da_loja(fornecedor):
    regiao = fornecedor.endereco_regiao
    if regiao is None:
        return None
    return regiao.pai if regiao.pai_id else regiao


@dataclasses.dataclass(frozen=True, slots=True)
class CidadeAtendida:
    """Pendência 35 (c): cada cidade com "Cidade inteira" ou "{N} bairros"."""

    nome: str
    inteira: bool
    bairros: list  # nomes, em ordem

    @property
    def resumo(self):
        if self.inteira:
            return self.nome
        quantos = len(self.bairros)
        return f"{self.nome} ({quantos} bairro{'s' if quantos != 1 else ''})"


def onde_atende_o_movel(fornecedor):
    """A área declarada do Pet Móvel por cidade, como está gravada (§3.8.3)."""
    area = area_declarada(fornecedor, AtendimentoRegiao.Tipo.ATENDIMENTO_MOVEL)
    ids = set(area)
    for escolha in area.values():
        if escolha != CIDADE_INTEIRA:
            ids |= escolha
    nomes = dict(Regiao.objects.filter(pk__in=ids).values_list("pk", "nome"))
    cidades = [
        CidadeAtendida(
            nome=nomes.get(cidade_id, ""),
            inteira=escolha == CIDADE_INTEIRA,
            bairros=[]
            if escolha == CIDADE_INTEIRA
            else sorted(nomes.get(b, "") for b in escolha),
        )
        for cidade_id, escolha in area.items()
    ]
    return sorted(cidades, key=lambda c: c.nome)


def resumo_de_onde_atende(fornecedor):
    """A coluna "Onde atende" da lista (P8): *"Jardim · Santo André"* na loja;
    *"Santo André (8 bairros), São Bernardo"* no Pet Móvel."""
    if fornecedor.tipo == Fornecedor.Tipo.FIXO:
        cidade = cidade_da_loja(fornecedor)
        partes = [
            p
            for p in (fornecedor.endereco_bairro_texto, cidade.nome if cidade else "")
            if p
        ]
        return " · ".join(partes)
    return ", ".join(c.resumo for c in onde_atende_o_movel(fornecedor))


@dataclasses.dataclass(frozen=True, slots=True)
class GrupoDaEquipe:
    rotulo: str
    nomes: list


def equipe_e_vans(fornecedor):
    """Quem faz as mesmas coisas junto, e quem faz as duas aparece uma vez só (G134,
    P12): *"Atendem"*, *"Atendem e dirigem a van"*, *"Dirige o taxi dog"*."""
    o_que = "o taxi dog" if fornecedor.tipo == Fornecedor.Tipo.FIXO else "a van"
    pessoas = list(
        Profissional.objects.filter(fornecedor=fornecedor, ativo=True).order_by(
            "criado_em", "id"
        )
    )
    grupos = []
    if fornecedor.tipo == Fornecedor.Tipo.MOVEL:
        vans = list(
            Van.objects.filter(fornecedor=fornecedor, ativa=True).order_by(
                "criado_em", "id"
            )
        )
        grupos.append(GrupoDaEquipe("Vans", [v.apelido for v in vans]))
    for funcoes, singular, plural in (
        ((True, False), "Atende", "Atendem"),
        ((True, True), f"Atende e dirige {o_que}", f"Atendem e dirigem {o_que}"),
        ((False, True), f"Dirige {o_que}", f"Dirigem {o_que}"),
    ):
        nomes = [p.nome for p in pessoas if (p.atende, p.dirige) == funcoes]
        if nomes:
            grupos.append(GrupoDaEquipe(singular if len(nomes) == 1 else plural, nomes))
    return grupos


@dataclasses.dataclass(frozen=True, slots=True)
class Dono:
    nome: str
    celular: str  # mascarado: "(11) •••••-4321"


def donos(fornecedor):
    """A "Conta" da ficha (P9): os donos da empresa, com o celular mascarado — a
    ficha mostra quem é, o número inteiro fica na ficha do cliente (T-073)."""
    membros = Membro.objects.filter(
        empresa_id=fornecedor.empresa_id, papel=Membro.Papel.DONO
    ).select_related("user")
    telefones = dict(
        PerfilCliente.objects.filter(user__in=[m.user_id for m in membros]).values_list(
            "user_id", "telefone"
        )
    )
    lista = []
    for membro in membros.order_by("id"):
        telefone = telefones.get(membro.user_id) or ""
        mascarado = (
            f"({telefone[:2]}) •••••-{telefone[-4:]}" if len(telefone) >= 6 else ""
        )
        lista.append(Dono(nome=membro.user.nome_de_exibicao(), celular=mascarado))
    return lista


def historico(fornecedor):
    """As ações administrativas da ficha (D20), a mais nova primeiro."""
    return list(
        AcaoAdministrativa.objects.filter(fornecedor=fornecedor)
        .select_related("ator")
        .order_by("-criado_em", "-id")
    )


def ultima_acao(fornecedor, acao):
    return (
        AcaoAdministrativa.objects.filter(fornecedor=fornecedor, acao=acao)
        .select_related("ator")
        .order_by("-criado_em", "-id")
        .first()
    )


# ─── Pausar (D18) ───


@dataclasses.dataclass(frozen=True, slots=True)
class ImpactoDaPausa:
    """*"{N} reservas futuras e {M} aguardando Pix continuam valendo."* (D18, P16).
    Por reserva: dois pets na mesma reserva = 1."""

    futuras: int  # Pix confirmado, atendimento ainda por começar
    aguardando_pix: int  # dentro do prazo do Pix


def impacto_da_pausa(fornecedor, momento=None):
    momento = momento or agora()
    futuras = Agendamento.objects.filter(
        reserva__fornecedor=fornecedor,
        status=StatusAgendamento.AGENDADO,
        inicio__gte=momento,
    ).aggregate(n=Count("reserva_id", distinct=True))["n"]
    aguardando = Agendamento.objects.filter(
        reserva__fornecedor=fornecedor,
        status=StatusAgendamento.AGUARDANDO_PAGAMENTO,
        reserva__pix_expira_em__gt=momento,
    ).aggregate(n=Count("reserva_id", distinct=True))["n"]
    return ImpactoDaPausa(futuras=futuras, aguardando_pix=aguardando)


# ─── Contagens das abas (P7) ───


def contagens():
    return {
        "cadastros": Fornecedor.objects.filter(status=Status.EM_ANALISE).count(),
        "mudancas": len(mudancas_pendentes()),
        "pausados": Fornecedor.objects.filter(status=Status.PAUSADO).count(),
        # G120 — a aba "Mensagens" só existe quando o log tem o que mostrar (P2).
        "tem_mensagens": log_da_equipe.tem_mensagens(),
    }
