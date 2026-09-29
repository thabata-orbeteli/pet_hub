"""Composição de duração e preço do carrinho — §3.4.3, §3.4.9 (E3.1).

Núcleo puro (`compor`) sem banco; wrapper (`compor_atendimento`) com as queries
de escopo de fornecedor (§3.4.8) e a derivação de condições do pet (§3.3.1).
"""

import datetime
from decimal import Decimal
from types import SimpleNamespace

import pytest
from django.contrib.auth import get_user_model

from catalogo.models import AplicabilidadeServico, ItemCatalogo, PrecoServico, Servico
from catalogo.services import CelulaEscolhida, CondicaoAplicada, compor, compor_atendimento, servicos_oferecidos
from contas.models import PerfilCliente
from fornecedores.models import PoliticaCondicao
from nucleo.services import ReservaInvalida
from pets.models import Raca
from pets.services import criar_pet

COBRADO = PrecoServico.Modo.COBRADO
INCLUSO = PrecoServico.Modo.INCLUSO
NAO_OFERECE = PrecoServico.Modo.NAO_OFERECE


def _celula(servico_id, nome="Serviço", modo=COBRADO, preco_centavos=1000, duracao_minutos=30, ancora_servico_id=None):
    return CelulaEscolhida(
        servico_id=servico_id,
        nome=nome,
        modo=modo,
        preco_centavos=preco_centavos,
        duracao_minutos=duracao_minutos,
        ancora_servico_id=ancora_servico_id,
    )


# ─── Núcleo — compor() — sem banco ───


def test_soma_duracao_condicao_buffer_e_arredonda_para_cima_na_grade():
    celulas = [_celula(1, duracao_minutos=50, preco_centavos=9000)]
    condicoes = [CondicaoAplicada(slug="IDOSO", acrescimo_minutos=30)]

    composicao = compor(celulas, condicoes, buffer_minutos=15)

    # 50 + 30 + 15 = 95 → sobe para 120 (múltiplo de 30).
    assert composicao.duracao_minutos == 120
    assert composicao.preco_centavos == 9000
    assert composicao.buffer_minutos == 15
    assert composicao.condicoes_aplicadas == (CondicaoAplicada(slug="IDOSO", acrescimo_minutos=30),)


def test_nao_arredonda_quando_o_total_ja_bate_na_grade():
    celulas = [_celula(1, duracao_minutos=60)]
    condicoes = [CondicaoAplicada(slug="AGRESSIVO", acrescimo_minutos=20)]

    composicao = compor(celulas, condicoes, buffer_minutos=10)

    # 60 + 20 + 10 = 90 → já é múltiplo de 30, fica.
    assert composicao.duracao_minutos == 90


def test_incluso_com_ancora_no_carrinho_zera_preco_mas_soma_duracao():
    banho = _celula(1, nome="Banho", modo=COBRADO, preco_centavos=9000, duracao_minutos=60)
    corte = _celula(2, nome="Corte de unhas", modo=INCLUSO, preco_centavos=2500, duracao_minutos=15, ancora_servico_id=1)

    composicao = compor([banho, corte], [], buffer_minutos=0)

    linha_corte = next(linha for linha in composicao.linhas if linha.servico_id == 2)
    assert linha_corte.preco_centavos == 0
    assert linha_corte.modo == INCLUSO
    assert composicao.preco_centavos == 9000  # só o banho
    assert composicao.duracao_minutos == 90  # 60 + 15 = 75 → sobe para 90


def test_incluso_sem_ancora_no_carrinho_cobra_avulso():
    corte = _celula(2, nome="Corte de unhas", modo=INCLUSO, preco_centavos=2500, duracao_minutos=15, ancora_servico_id=1)

    composicao = compor([corte], [], buffer_minutos=0)

    linha_corte = composicao.linhas[0]
    assert linha_corte.preco_centavos == 2500
    assert linha_corte.modo == COBRADO
    assert composicao.preco_centavos == 2500


def test_incluso_com_ancora_nula_trata_como_ancora_ausente():
    corte = _celula(2, nome="Corte de unhas", modo=INCLUSO, preco_centavos=2500, duracao_minutos=15, ancora_servico_id=None)

    composicao = compor([corte], [], buffer_minutos=0)

    assert composicao.linhas[0].preco_centavos == 2500
    assert composicao.linhas[0].modo == COBRADO


def test_celula_nao_oferece_recusa_nomeando_o_servico():
    celula = _celula(1, nome="Hidratação", modo=NAO_OFERECE)

    with pytest.raises(ReservaInvalida, match="Hidratação"):
        compor([celula], [], buffer_minutos=0)


def test_carrinho_vazio_recusa():
    with pytest.raises(ReservaInvalida):
        compor([], [], buffer_minutos=0)


def test_servico_repetido_no_carrinho_recusa():
    celula = _celula(1, nome="Banho")
    with pytest.raises(ReservaInvalida, match="Banho"):
        compor([celula, celula], [], buffer_minutos=0)


def test_linhas_saem_no_formato_e_na_ordem_do_carrinho():
    banho = _celula(1, nome="Banho", preco_centavos=9000, duracao_minutos=60)
    corte = _celula(2, nome="Corte de unhas", preco_centavos=2500, duracao_minutos=15)

    composicao = compor([banho, corte], [], buffer_minutos=0)

    assert [linha.servico_id for linha in composicao.linhas] == [1, 2]
    assert composicao.linhas[0].nome == "Banho"
    assert composicao.linhas[0].preco_centavos == 9000
    assert composicao.linhas[0].duracao_minutos == 60
    assert composicao.linhas[0].modo == COBRADO


# ─── Wrapper — compor_atendimento() — com banco ───


@pytest.fixture
def cenario(duas_empresas):
    """Um fornecedor fixo com banho cadastrado para CAO·GRANDE·CURTO, e um
    tutor com o Thor (Labrador 30kg → GRANDE, pelagem CURTO)."""
    d = duas_empresas
    fornecedor = d.fornecedor_a_fixo
    fornecedor.buffer_minutos = 10
    fornecedor.save(update_fields=["buffer_minutos"])

    Usuario = get_user_model()
    cliente = PerfilCliente.objects.create(
        user=Usuario.objects.create_user(username="tutor_composicao"), telefone="11988887777"
    )
    pet = criar_pet(
        cliente=cliente,
        nome="Thor",
        especie="CAO",
        raca=Raca.objects.get(nome="Labrador Retriever", especie="CAO"),
        peso_kg="30.00",
        data_nascimento=datetime.date(2020, 1, 1),
    )
    assert pet.porte == "GRANDE"
    assert pet.pelagem == "CURTO"

    banho = Servico.objects.get(slug="banho")
    hidratacao = Servico.objects.get(slug="hidratacao")

    def cadastrar(fornecedor, servico, preco_centavos, duracao_minutos, modo=COBRADO, incluido_em=None):
        item, _ = ItemCatalogo.objects.get_or_create(fornecedor=fornecedor, servico=servico)
        if incluido_em is not None:
            item.incluido_em = incluido_em
            item.save(update_fields=["incluido_em"])
        PrecoServico.objects.create(
            item_catalogo=item,
            especie="CAO",
            porte="GRANDE",
            pelagem="CURTO",
            modo=modo,
            preco_centavos=preco_centavos,
            duracao_minutos=duracao_minutos,
        )
        return item

    cadastrar(fornecedor, banho, 9000, 60)

    return SimpleNamespace(
        fornecedor=fornecedor,
        fornecedor_b=d.fornecedor_b_fixo,
        cliente=cliente,
        pet=pet,
        banho=banho,
        hidratacao=hidratacao,
        cadastrar=cadastrar,
    )


@pytest.mark.django_db
def test_compor_atendimento_caminho_feliz(cenario):
    hoje = datetime.date(2026, 9, 22)

    composicao = compor_atendimento(cenario.fornecedor, cenario.pet, [cenario.banho], hoje)

    # 60 min de banho + 10 de buffer = 70 → sobe para 90.
    assert composicao.duracao_minutos == 90
    assert composicao.preco_centavos == 9000
    assert composicao.buffer_minutos == 10
    # Snapshot do pet NO MOMENTO da composição (E3.2a) — a E3.2b congela
    # Agendamento a partir daqui, nunca re-derivando do Pet ao vivo.
    assert composicao.especie == "CAO"
    assert composicao.porte == "GRANDE"
    assert composicao.pelagem == "CURTO"
    assert composicao.peso_kg == cenario.pet.peso_kg  # o que foi usado para compor, não um literal


def test_compor_nucleo_nao_preenche_snapshot_do_pet():
    """O núcleo puro não vê `Pet` — só o wrapper `compor_atendimento` sabe
    quem é o pet e preenche o snapshot (E3.2a)."""
    composicao = compor([_celula(1, duracao_minutos=30)], [], buffer_minutos=0)

    assert (composicao.especie, composicao.porte, composicao.pelagem, composicao.peso_kg) == (None, None, None, None)


@pytest.mark.django_db
def test_compor_atendimento_celula_ausente_recusa_nomeando_o_servico(cenario):
    """R1 — hidratação não foi cadastrada para esse fornecedor: ausência de
    linha, não NAO_OFERECE explícito."""
    hoje = datetime.date(2026, 9, 22)

    with pytest.raises(ReservaInvalida, match="[Hh]idrata"):
        compor_atendimento(cenario.fornecedor, cenario.pet, [cenario.hidratacao], hoje)


@pytest.mark.django_db
def test_compor_atendimento_condicao_nao_atendida_recusa(cenario):
    """R3 — a política nasce com atende=False (§4.9); pet agressivo sem que o
    fornecedor tenha revisado a política recusa nomeando a condição."""
    cenario.pet.agressivo = True
    cenario.pet.save()
    hoje = datetime.date(2026, 9, 22)

    with pytest.raises(ReservaInvalida, match="[Aa]gressivo"):
        compor_atendimento(cenario.fornecedor, cenario.pet, [cenario.banho], hoje)


@pytest.mark.django_db
def test_compor_atendimento_politica_apagada_e_tratada_como_nao_atende(cenario):
    """R3 — ausência de PoliticaCondicao é tão recusa quanto atende=False
    explícito (§4.9: nunca dois estados, sempre três)."""
    cenario.pet.agressivo = True
    cenario.pet.save()
    PoliticaCondicao.objects.filter(fornecedor=cenario.fornecedor, condicao__slug="AGRESSIVO").delete()
    hoje = datetime.date(2026, 9, 22)

    with pytest.raises(ReservaInvalida, match="[Aa]gressivo"):
        compor_atendimento(cenario.fornecedor, cenario.pet, [cenario.banho], hoje)


@pytest.mark.django_db
def test_compor_atendimento_condicao_atendida_soma_minutos_e_e_controle_positivo(cenario):
    """Controle positivo do teste acima: com atende=True a mesma condição
    passa e entra na composição."""
    cenario.pet.agressivo = True
    cenario.pet.save()
    PoliticaCondicao.objects.filter(fornecedor=cenario.fornecedor, condicao__slug="AGRESSIVO").update(
        atende=True, acrescimo_minutos=20
    )
    hoje = datetime.date(2026, 9, 22)

    composicao = compor_atendimento(cenario.fornecedor, cenario.pet, [cenario.banho], hoje)

    assert composicao.condicoes_aplicadas == (CondicaoAplicada(slug="AGRESSIVO", acrescimo_minutos=20),)
    # 60 (banho) + 20 (condição) + 10 (buffer) = 90 → já bate na grade.
    assert composicao.duracao_minutos == 90


@pytest.mark.django_db
def test_compor_atendimento_idoso_e_derivado_na_data_do_atendimento_nao_em_hoje(cenario):
    """R4 — o Thor (GRANDE, vira IDOSO aos 8 anos) nasceu em 15/06/2018:
    em 14/06/2026 tem 7 anos, em 15/06/2026 completa 8. A composição usa a
    DATA DO ATENDIMENTO, não `hoje_parede()`."""
    cenario.pet.data_nascimento = datetime.date(2018, 6, 15)
    cenario.pet.save()
    PoliticaCondicao.objects.filter(fornecedor=cenario.fornecedor, condicao__slug="IDOSO").update(
        atende=True, acrescimo_minutos=15
    )

    antes = compor_atendimento(cenario.fornecedor, cenario.pet, [cenario.banho], datetime.date(2026, 6, 14))
    depois = compor_atendimento(cenario.fornecedor, cenario.pet, [cenario.banho], datetime.date(2026, 6, 15))

    assert antes.condicoes_aplicadas == ()
    assert depois.condicoes_aplicadas == (CondicaoAplicada(slug="IDOSO", acrescimo_minutos=15),)


@pytest.mark.django_db
def test_compor_atendimento_acrescimo_valor_da_politica_nao_altera_preco(cenario):
    """R5 — acrescimo_tipo/acrescimo_valor são step 2 e nem são lidos: o
    preço não muda mesmo com a política preenchida."""
    cenario.pet.agressivo = True
    cenario.pet.save()
    PoliticaCondicao.objects.filter(fornecedor=cenario.fornecedor, condicao__slug="AGRESSIVO").update(
        atende=True,
        acrescimo_minutos=20,
        acrescimo_tipo=PoliticaCondicao.AcrescimoTipo.VALOR,
        acrescimo_valor=Decimal("15.00"),
    )
    hoje = datetime.date(2026, 9, 22)

    composicao = compor_atendimento(cenario.fornecedor, cenario.pet, [cenario.banho], hoje)

    assert composicao.preco_centavos == 9000  # só o preço da célula do banho


@pytest.mark.django_db
def test_compor_atendimento_isolamento_por_fornecedor(cenario):
    """§3.4.8, §16.1 — o mesmo serviço cadastrado em dois fornecedores com
    preços diferentes: a célula do outro fornecedor nunca entra."""
    cenario.cadastrar(cenario.fornecedor_b, cenario.banho, 12000, 45)
    hoje = datetime.date(2026, 9, 22)

    composicao_a = compor_atendimento(cenario.fornecedor, cenario.pet, [cenario.banho], hoje)
    composicao_b = compor_atendimento(cenario.fornecedor_b, cenario.pet, [cenario.banho], hoje)

    assert composicao_a.preco_centavos == 9000
    assert composicao_b.preco_centavos == 12000


# ─── Aplicabilidade e serviço ativo — G48 (E3.x5) ───
#
# A oferta é `celulas_oferecidas`, a mesma de `servicos_oferecidos` (o carrinho)
# e da busca: célula de serviço bloqueado (§5.7) ou desativado, criada à mão no
# Admin, não pode ser vendida por quem chamar o serviço direto.

HOJE = datetime.date(2026, 9, 22)


def _bloqueio(servico):
    """§5.7 — a linha que impede `servico` em cão de pelo curto (o Thor)."""
    return AplicabilidadeServico.objects.filter(servico=servico, especie="CAO", pelagem="CURTO")


@pytest.mark.django_db
def test_compor_atendimento_servico_bloqueado_recusa_e_e_o_bloqueio_que_recusa(cenario):
    """Tosa na máquina é bloqueada em cão de pelo curto: a célula existe (alguém
    a criou à mão), o serviço não se vende."""
    maquina = Servico.objects.get(slug="tosa-maquina")
    cenario.cadastrar(cenario.fornecedor, maquina, 5000, 30)
    assert _bloqueio(maquina).exists()

    with pytest.raises(ReservaInvalida) as excinfo:
        compor_atendimento(cenario.fornecedor, cenario.pet, [maquina], HOJE)

    assert str(excinfo.value) == f'Esse fornecedor não oferece "{maquina.nome}" para o Thor.'

    # Controle: sem a linha de bloqueio, a MESMA célula compõe — é o bloqueio que recusa.
    _bloqueio(maquina).delete()
    assert compor_atendimento(cenario.fornecedor, cenario.pet, [maquina], HOJE).preco_centavos == 5000


@pytest.mark.django_db
def test_compor_atendimento_servico_inativo_recusa_e_reativado_passa(cenario):
    cenario.cadastrar(cenario.fornecedor, cenario.hidratacao, 3000, 30)
    Servico.objects.filter(pk=cenario.hidratacao.pk).update(ativo=False)

    with pytest.raises(ReservaInvalida) as excinfo:
        compor_atendimento(cenario.fornecedor, cenario.pet, [cenario.hidratacao], HOJE)

    assert str(excinfo.value) == 'Esse fornecedor não oferece "Hidratação" para o Thor.'

    # Controle: reativado, a mesma célula compõe.
    Servico.objects.filter(pk=cenario.hidratacao.pk).update(ativo=True)
    assert compor_atendimento(cenario.fornecedor, cenario.pet, [cenario.hidratacao], HOJE).preco_centavos == 3000


@pytest.mark.django_db
def test_compor_atendimento_carrinho_com_um_servico_bloqueado_recusa_tudo(cenario):
    """O banho está certo e não salva o carrinho: composição não sai pela metade."""
    maquina = Servico.objects.get(slug="tosa-maquina")
    cenario.cadastrar(cenario.fornecedor, maquina, 5000, 30)

    with pytest.raises(ReservaInvalida, match=maquina.nome):
        compor_atendimento(cenario.fornecedor, cenario.pet, [cenario.banho, maquina], HOJE)


def _cadastrada(cenario, servico, modo=COBRADO):
    cenario.cadastrar(cenario.fornecedor, servico, 3000, 30, modo=modo)


def _com_item_inativo(cenario, servico):
    _cadastrada(cenario, servico)
    ItemCatalogo.objects.filter(fornecedor=cenario.fornecedor, servico=servico).update(ativo=False)


def _com_servico_inativo(cenario, servico):
    _cadastrada(cenario, servico)
    Servico.objects.filter(pk=servico.pk).update(ativo=False)


def _so_de_outro_porte(cenario, servico):
    item = ItemCatalogo.objects.create(fornecedor=cenario.fornecedor, servico=servico)
    PrecoServico.objects.create(
        item_catalogo=item,
        especie="CAO",
        porte="PEQUENO",
        pelagem="CURTO",
        modo=COBRADO,
        preco_centavos=3000,
        duracao_minutos=30,
    )


@pytest.mark.django_db
@pytest.mark.parametrize(
    ("slug", "preparar", "esperado"),
    [
        ("hidratacao", lambda c, s: _cadastrada(c, s), True),
        ("hidratacao", lambda c, s: _cadastrada(c, s, INCLUSO), True),
        ("hidratacao", lambda c, s: _cadastrada(c, s, NAO_OFERECE), False),
        ("hidratacao", _com_item_inativo, False),
        ("hidratacao", _com_servico_inativo, False),
        ("tosa-maquina", lambda c, s: _cadastrada(c, s), False),  # bloqueada em CAO·CURTO (§5.7)
        ("hidratacao", _so_de_outro_porte, False),
        ("hidratacao", lambda c, s: None, False),  # sem célula nenhuma
    ],
    ids=[
        "cobrado",
        "incluso",
        "nao_oferece",
        "item_inativo",
        "servico_inativo",
        "servico_bloqueado",
        "so_de_outro_porte",
        "sem_celula",
    ],
)
def test_o_que_o_carrinho_oferece_e_o_que_a_composicao_aceita(cenario, slug, preparar, esperado):
    """A trava estrutural do G48: `servicos_oferecidos` e `compor_atendimento`
    respondem o MESMO para todo estado de célula, item e serviço. Se as duas
    portas divergirem de novo, um destes oito cenários quebra."""
    servico = Servico.objects.get(slug=slug)
    preparar(cenario, servico)

    oferecido = servico in servicos_oferecidos(cenario.fornecedor, cenario.pet)
    try:
        compor_atendimento(cenario.fornecedor, cenario.pet, [servico], HOJE)
        compoe = True
    except ReservaInvalida:
        compoe = False

    assert oferecido is esperado
    assert compoe is oferecido
