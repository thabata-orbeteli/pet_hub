"""A navegação do painel do pet shop — T-075 · `docs/arch/telas.md` §17.11.19 G
(itens 29–32) · `docs/arch/seguranca-lgpd.md` §16.2 · `painel-navegacao.html` N1–N10.

Camada de apresentação: decide **quais itens o menu mostra**, nunca quem entra numa
tela — isso continua em cada view (`unidade_do_dono`, o 403 de cada tela do dono).
Tirar um item do menu do `OPERADOR` sem o 403 da tela seria segurança pela
aparência; por isso os testes provam as duas coisas separadas.

- **Dono:** Agenda do dia · Vagas/Horários · Catálogo · Taxi dog (só Pet Shop
  que oferece) · Resultado (com a aba Relatório) · Custos · Confiabilidade · Dados do
  pet shop; no fim, *"Fale com a equipe"* (Termos e Política entram com a T-079).
- **Sem item "Fila"** *(15/12/2026, Thábata — Dúvida da T-075)*: a agenda do dia e a fila
  do dia são a mesma tela (C6, `/painel/agenda/`); dois itens para o mesmo lugar confundiam.
- **Operador:** só Agenda e Taxi dog (§16.2; a fila do dia é a própria agenda) — o Taxi dog dele é a tela do
  motorista (T-031); o do dono é a montagem (T-030).
- **A troca *"Meus pets · Meu pet shop"*** só para quem é dono **e** tutor
  (§17.11.19 item 11).
- **Sem o novo aceite** (T-079, `docs/arch/telas.md` §17.11.21 item 7 · A4): os itens
  fechados continuam no menu, tocáveis, com cadeado e *"aceite os termos"* — e levam à
  tela de novo aceite. A trava de verdade é a da view (`contas.acesso.aceite_do_dono`).
"""

import dataclasses
from urllib.parse import urlencode

from django.urls import reverse

from contas.acesso import pendencias_do_pedido
from contas.models import Membro, PerfilCliente
from fornecedores.cadastro import tem_catalogo
from fornecedores.models import Fornecedor
from nucleo.contato import contato_da_equipe

# A tela de cada `url_name` acende qual item do menu. O que não está aqui (o cadastro,
# a conta do tutor) não acende nenhum.
_ITEM_DA_TELA = {
    "agenda_do_dia": "agenda",
    "vagas_e_horarios": "vagas",
    "fechar_o_dia": "vagas",  # §17.11.19 item 31: "Fechar o dia" fica em Vagas/Horários
    "fechamento": "vagas",
    "taxi_dog": "taxi_dog",
    "motorista": "taxi_dog",
    "motorista_viagem": "taxi_dog",
    "resultado_do_mes": "resultado",
    "relatorio": "resultado",
    "custos": "custos",
    "custo_novo": "custos",
    "custo_editar": "custos",
    "custo_parar": "custos",
    "custo_apagar": "custos",
    "minha_confiabilidade": "confiabilidade",
    "configuracoes": "dados",
    "painel_chave_pix": "dados",
}
_PREFIXOS = (("catalogo_", "catalogo"), ("dados_", "dados"), ("fila_", "agenda"))

# O que fica fechado para o dono sem o novo aceite (A4): o resto — agenda, fila, taxi
# dog, "Recebi o Pix", fechar o dia — continua.
TRAVADOS_SEM_ACEITE = frozenset({"vagas", "catalogo", "resultado", "custos", "confiabilidade", "dados"})

# Quantos itens cabem na barra de baixo do celular antes do "Mais" (N1–N4).
ITENS_NA_BARRA = 2


@dataclasses.dataclass(frozen=True, slots=True)
class Item:
    chave: str
    rotulo: str  # o do desktop (N8): "Agenda do dia", "Dados do pet shop"
    curto: str  # o da barra do celular e do tablet (N1, N6): "Agenda", "Dados"
    url_name: str
    atual: bool = False
    travado: bool = False  # T-079: sem o novo aceite, leva à tela de aceite (A4)

    @property
    def href(self):
        url = reverse(self.url_name)
        if self.travado:
            return f"{reverse('novo_aceite')}?{urlencode({'next': url})}"
        return url


@dataclasses.dataclass(frozen=True, slots=True)
class Menu:
    dono: bool
    nome: str  # o nome da unidade no topo (N1); vazio sem unidade
    itens: tuple
    troca: bool  # "Meus pets · Meu pet shop" (N2, N9)
    falta_catalogo: object  # a unidade sem catálogo (faixa N1, item 6), ou None
    contato: object
    aceite_pendente: bool = False  # T-079: a faixa "aceite os termos atualizados" (A4)

    @property
    def barra(self):
        """Celular: os dois primeiros (Agenda e Vagas/Horários — ou Agenda e Taxi dog, no
        Pet Shop que oferece, N3); o resto vai para o "Mais" (N2). O operador não tem
        "Mais" (N4): a barra é o menu inteiro."""
        return self.itens if not self.dono else self.itens[:ITENS_NA_BARRA]

    @property
    def mais(self):
        return () if not self.dono else self.itens[ITENS_NA_BARRA:]

    @property
    def mais_atual(self):
        return any(item.atual for item in self.mais)


def item_da_tela(url_name):
    """A chave do item que a tela `url_name` acende, ou ``""``."""
    if url_name in _ITEM_DA_TELA:
        return _ITEM_DA_TELA[url_name]
    for prefixo, chave in _PREFIXOS:
        if url_name.startswith(prefixo):
            return chave
    return ""


def _oferece_taxi_dog(unidade):
    return unidade.tipo == Fornecedor.Tipo.FIXO and unidade.taxi_dog_modo != Fornecedor.TaxiDogModo.NAO_OFERECE


def montar_menu(request):
    """O menu de quem está logado, ou ``None`` para quem não é `Membro`. A empresa e as
    unidades vêm do login (`.para(membro)`, §16.1), nunca da URL. Um login em duas
    empresas não existe no piloto: vale o primeiro vínculo, como na agenda do dia."""
    usuario = request.user
    if not usuario.is_authenticated:
        return None
    membro = Membro.objects.select_related("empresa").filter(user=usuario).order_by("id").first()
    if membro is None:
        return None
    dono = membro.papel == Membro.Papel.DONO
    unidades = list(Fornecedor.objects.para(membro).order_by("id"))
    principal = unidades[0] if unidades else None
    movel = principal is not None and principal.tipo == Fornecedor.Tipo.MOVEL
    taxi_dog = any(_oferece_taxi_dog(u) for u in unidades)
    atual = item_da_tela(getattr(getattr(request, "resolver_match", None), "url_name", "") or "")

    vagas = "Vagas" if movel else "Horários"
    if dono:
        lista = [("agenda", "Agenda do dia", "Agenda", "agenda_do_dia")]
        terceiro = [("taxi_dog", "Taxi dog", "Taxi dog", "taxi_dog")] if taxi_dog else []
        vagas_item = [("vagas", vagas, vagas, "vagas_e_horarios")]
        # N3: no Pet Shop com taxi dog, o segundo da barra é o Taxi dog e Horários vai
        # para o "Mais"; no desktop (N8) a ordem é a do item 29.
        lista += terceiro + vagas_item if taxi_dog else vagas_item
        lista += [
            ("catalogo", "Catálogo", "Catálogo", "catalogo_servicos"),
            ("resultado", "Resultado", "Resultado", "resultado_do_mes"),
            ("custos", "Custos", "Custos", "custos"),
            ("confiabilidade", "Confiabilidade", "Confiabilidade", "minha_confiabilidade"),
            ("dados", "Dados do pet shop", "Dados", "dados_do_pet_shop"),
        ]
    else:
        lista = [("agenda", "Agenda do dia", "Agenda", "agenda_do_dia")]
        if taxi_dog:
            lista.append(("taxi_dog", "Taxi dog", "Taxi dog", "motorista"))

    aceite_pendente = dono and not pendencias_do_pedido(request).dono_em_dia
    itens = tuple(
        Item(chave, rotulo, curto, url_name, atual=chave == atual, travado=aceite_pendente and chave in TRAVADOS_SEM_ACEITE)
        for chave, rotulo, curto, url_name in lista
    )
    falta = None
    if dono:
        falta = next((u for u in unidades if not tem_catalogo(u)), None)
    return Menu(
        dono=dono,
        nome=principal.nome if principal else membro.empresa.razao_social,
        itens=itens,
        troca=dono and PerfilCliente.objects.filter(user=usuario).exists(),
        falta_catalogo=falta,
        contato=contato_da_equipe(),
        aceite_pendente=aceite_pendente,
    )
