"""Endereços do tutor — serviço (T-062, `docs/arch/modelagem-dados.md` §3.8.1 e §3.8.4,
`docs/arch/telas.md` §17.11.8).

O padrão (o primeiro vira padrão; os três casos de apagar o padrão; só *"Usar como
padrão"* troca), o bairro escolhido na lista quando o ViaCEP não dá um bairro curado
(fora da lista, vazio, fora do ar), a marca que isso grava, a curadoria que só conta o
nome não casado, e o G80: a consulta ao ViaCEP acontece com a transação FECHADA.
"""

import unicodedata

import pytest
from django.contrib.auth import get_user_model
from django.db import connection, transaction

from contas.models import Endereco, PerfilCliente
from contas.services import (
    MENSAGEM_FALTA_BAIRRO,
    MENSAGEM_FALTA_RUA,
    NAO_ESTA_NA_LISTA,
    DadosDoEndereco,
    EnderecoRecusado,
    apagar_endereco,
    salvar_endereco,
    usar_como_padrao,
)
from regioes.cep import Motivo, preencher_por_cep
from regioes.models import BairroNaoReconhecido, Regiao
from regioes.viacep import ViaCepIndisponivel
from tests.apoio_enderecos import CEP_SA, CEP_SCS, bairro, cidade, instalar_viacep
from tests.apoio_celular import celular_unico


def _tutor(nome):
    user = get_user_model().objects.create_user(username=nome)
    return PerfilCliente.objects.create(user=user, telefone=celular_unico())


@pytest.fixture
def tutor(db):
    return _tutor("tutor")


def _salvar(tutor, monkeypatch, *, numero="10", bairro_escolhido="", logradouro="", apelido="", cep=CEP_SA, **viacep):
    instalar_viacep(monkeypatch, **viacep)
    preenchimento = preencher_por_cep(cep, tutor)
    dados = DadosDoEndereco(numero=numero, apelido=apelido, logradouro=logradouro, bairro=bairro_escolhido)
    return salvar_endereco(tutor, preenchimento, dados)


def _reconhecido(tutor, monkeypatch, **campos):
    return _salvar(tutor, monkeypatch, bairro="Vila Pires", **campos)


def _desativado(nome):
    """O `uuid` de um bairro de Santo André que acabou de ser desativado."""
    regiao = bairro("Santo André", nome)
    Regiao.objects.filter(pk=regiao.pk).update(ativa=False)
    return str(regiao.uuid)


def _padroes(tutor):
    return list(tutor.enderecos.filter(padrao=True))


# ─── O padrão (§3.8.4, §17.11.8) ───


@pytest.mark.django_db
def test_o_primeiro_endereco_salvo_vira_o_padrao_e_o_segundo_nao(tutor, monkeypatch):
    primeiro = _reconhecido(tutor, monkeypatch, apelido="Casa")
    segundo = _reconhecido(tutor, monkeypatch, apelido="Trabalho")

    assert _padroes(tutor) == [primeiro]
    segundo.refresh_from_db()
    assert not segundo.padrao


@pytest.mark.django_db
def test_apagar_o_padrao_que_era_o_unico_deixa_o_tutor_sem_endereco(tutor, monkeypatch):
    casa = _reconhecido(tutor, monkeypatch)

    apagar_endereco(tutor, casa)

    assert not tutor.enderecos.exists()


@pytest.mark.django_db
def test_apagar_o_padrao_com_um_sobrando_faz_dele_o_padrao(tutor, monkeypatch):
    casa = _reconhecido(tutor, monkeypatch, apelido="Casa")
    trabalho = _reconhecido(tutor, monkeypatch, apelido="Trabalho")

    apagar_endereco(tutor, casa)

    assert _padroes(tutor) == [trabalho]


@pytest.mark.django_db
def test_apagar_o_padrao_com_dois_ou_mais_sobrando_deixa_sem_padrao(tutor, monkeypatch):
    """Endereço errado leva a van à casa errada: o sistema não palpita, e o próximo
    carrinho pede para escolher (`docs/arch/telas.md` §17.11.8)."""
    casa = _reconhecido(tutor, monkeypatch, apelido="Casa")
    _reconhecido(tutor, monkeypatch, apelido="Trabalho")
    _reconhecido(tutor, monkeypatch, apelido="Casa da mãe")

    apagar_endereco(tutor, casa)

    assert tutor.enderecos.count() == 2
    assert _padroes(tutor) == []


@pytest.mark.django_db
def test_apagar_um_que_nao_e_o_padrao_mantem_o_padrao(tutor, monkeypatch):
    casa = _reconhecido(tutor, monkeypatch, apelido="Casa")
    trabalho = _reconhecido(tutor, monkeypatch, apelido="Trabalho")
    _reconhecido(tutor, monkeypatch, apelido="Casa da mãe")

    apagar_endereco(tutor, trabalho)

    assert _padroes(tutor) == [casa]


@pytest.mark.django_db
def test_usar_como_padrao_troca_o_padrao(tutor, monkeypatch):
    casa = _reconhecido(tutor, monkeypatch, apelido="Casa")
    trabalho = _reconhecido(tutor, monkeypatch, apelido="Trabalho")

    usar_como_padrao(tutor, trabalho)

    assert _padroes(tutor) == [trabalho]
    usar_como_padrao(tutor, casa)
    assert _padroes(tutor) == [casa]


@pytest.mark.django_db
def test_editar_sem_trocar_o_cep_nao_consulta_e_nao_mexe_no_padrao_nem_na_regiao(tutor, monkeypatch):
    casa = _reconhecido(tutor, monkeypatch, apelido="Casa")
    trabalho = _reconhecido(tutor, monkeypatch, apelido="Trabalho")
    consultados = instalar_viacep(monkeypatch, bairro="Centro")

    salvar_endereco(tutor, None, DadosDoEndereco(numero="S/N", apelido="Escritório"), endereco=trabalho)

    trabalho.refresh_from_db()
    assert (trabalho.numero, trabalho.apelido, trabalho.padrao) == ("S/N", "Escritório", False)
    assert trabalho.regiao == bairro("Santo André", "Vila Pires")
    assert consultados == []
    assert _padroes(tutor) == [casa]


@pytest.mark.django_db
def test_endereco_de_outro_tutor_nao_e_editado_apagado_nem_vira_padrao(tutor, monkeypatch):
    alheio = _reconhecido(_tutor("outro"), monkeypatch)

    for acao in (
        lambda: salvar_endereco(tutor, None, DadosDoEndereco(numero="1"), endereco=alheio),
        lambda: apagar_endereco(tutor, alheio),
        lambda: usar_como_padrao(tutor, alheio),
    ):
        with pytest.raises(ValueError):
            acao()
    assert Endereco.objects.filter(pk=alheio.pk, numero="10").exists()


@pytest.mark.django_db
@pytest.mark.parametrize("numero", ["", "   "], ids=["vazio", "so-espacos"])
def test_numero_vazio_e_recusado_orientando_s_n(tutor, monkeypatch, numero):
    with pytest.raises(EnderecoRecusado) as recusa:
        _reconhecido(tutor, monkeypatch, numero=numero)

    assert "S/N" in recusa.value.erros["numero"]
    assert not Endereco.objects.exists()


# ─── Bairro reconhecido × lista de bairros (§3.8.1) ───


@pytest.mark.django_db
def test_bairro_reconhecido_e_automatico_sem_lista_e_sem_marca(tutor, monkeypatch):
    instalar_viacep(monkeypatch, bairro="Vila Pires")
    preenchimento = preencher_por_cep(CEP_SA, tutor)

    assert preenchimento.motivo == Motivo.RECONHECIDO
    assert not preenchimento.pede_bairro and not preenchimento.bairros().exists()

    endereco = salvar_endereco(tutor, preenchimento, DadosDoEndereco(numero="10"))
    assert endereco.regiao == bairro("Santo André", "Vila Pires")
    assert endereco.logradouro == "Rua Xingu"
    assert not endereco.bairro_escolhido_pelo_tutor



def _sem_caixa_nem_acento(nome):
    """A ordem alfabética que o tutor espera: maiúscula e acento não separam."""
    sem_acento = "".join(c for c in unicodedata.normalize("NFKD", nome) if not unicodedata.combining(c))
    return sem_acento.casefold()


SEM_BAIRRO_CURADO = pytest.mark.parametrize(
    ("viacep", "motivo"),
    [
        ({"bairro": "Bairro Que Não Existe"}, Motivo.NAO_CASOU),
        ({"bairro": ""}, Motivo.VAZIO),
        ({"erro": ViaCepIndisponivel("fora")}, Motivo.INDISPONIVEL),
    ],
    ids=["fora-da-lista", "vazio", "viacep-fora-do-ar"],
)


@pytest.mark.django_db
@SEM_BAIRRO_CURADO
def test_sem_bairro_curado_a_lista_e_dos_bairros_ativos_da_cidade_do_cep(tutor, monkeypatch, viacep, motivo):
    instalar_viacep(monkeypatch, **viacep)
    Regiao.objects.filter(pk=bairro("Santo André", "Vila Palmares").pk).update(ativa=False)

    preenchimento = preencher_por_cep(CEP_SA, tutor)

    assert preenchimento.motivo == motivo and preenchimento.pede_bairro
    lista = list(preenchimento.bairros())
    assert bairro("Santo André", "Vila Pires") in lista
    assert {b.pai for b in lista} == {cidade("Santo André")}  # nunca bairro de outra cidade
    assert bairro("São Caetano do Sul", "Fundação") not in lista
    assert bairro("Santo André", "Vila Palmares") not in lista  # inativo não aparece
    assert [b.nome for b in lista] == sorted((b.nome for b in lista), key=_sem_caixa_nem_acento)


@pytest.mark.django_db
@SEM_BAIRRO_CURADO
def test_o_bairro_escolhido_vira_a_regiao_e_grava_a_marca(tutor, monkeypatch, viacep, motivo):
    vila_pires = bairro("Santo André", "Vila Pires")

    endereco = _salvar(tutor, monkeypatch, bairro_escolhido=str(vila_pires.uuid), logradouro="Rua Xingu", **viacep)

    assert endereco.regiao == vila_pires
    assert endereco.bairro_escolhido_pelo_tutor


@pytest.mark.django_db
@SEM_BAIRRO_CURADO
def test_sem_escolha_o_endereco_e_recusado_com_o_que_falta(tutor, monkeypatch, viacep, motivo):
    with pytest.raises(EnderecoRecusado) as recusa:
        _salvar(tutor, monkeypatch, logradouro="Rua Xingu", **viacep)

    assert recusa.value.erros == {"bairro": MENSAGEM_FALTA_BAIRRO}
    assert not Endereco.objects.exists()


@pytest.mark.django_db
def test_viacep_fora_do_ar_pede_a_rua_a_mao(tutor, monkeypatch):
    vila_pires = str(bairro("Santo André", "Vila Pires").uuid)
    instalar_viacep(monkeypatch, erro=ViaCepIndisponivel("fora"))
    preenchimento = preencher_por_cep(CEP_SA, tutor)
    assert preenchimento.pede_rua and preenchimento.logradouro == ""

    with pytest.raises(EnderecoRecusado) as recusa:
        salvar_endereco(tutor, preenchimento, DadosDoEndereco(numero="10", bairro=vila_pires))
    assert recusa.value.erros == {"logradouro": MENSAGEM_FALTA_RUA}

    endereco = salvar_endereco(tutor, preenchimento, DadosDoEndereco(numero="10", bairro=vila_pires, logradouro=" Rua Xingu "))
    assert endereco.logradouro == "Rua Xingu"


@pytest.mark.django_db
def test_cep_geral_da_cidade_sem_rua_tambem_pede_a_rua(tutor, monkeypatch):
    instalar_viacep(monkeypatch, bairro="Vila Pires", logradouro="")

    assert preencher_por_cep(CEP_SA, tutor).pede_rua


@pytest.mark.django_db
def test_bairro_reconhecido_nao_mostra_a_lista_nem_pede_a_rua(tutor, monkeypatch):
    instalar_viacep(monkeypatch, bairro="Vila Pires")
    preenchimento = preencher_por_cep(CEP_SA, tutor)

    assert not preenchimento.pede_rua and not preenchimento.pede_bairro


@pytest.mark.django_db
@pytest.mark.parametrize(
    "escolha",
    [
        lambda: str(bairro("São Caetano do Sul", "Fundação").uuid),  # de outra cidade
        lambda: _desativado("Vila Pires"),
        lambda: str(cidade("Santo André").uuid),  # a cidade não é bairro da lista
        lambda: "não-é-uuid",
    ],
    ids=["outra-cidade", "inativo", "cidade", "lixo"],
)
def test_bairro_fora_da_lista_oferecida_e_recusado(tutor, monkeypatch, escolha):
    with pytest.raises(EnderecoRecusado) as recusa:
        _salvar(tutor, monkeypatch, bairro="", bairro_escolhido=escolha())

    assert recusa.value.erros == {"bairro": MENSAGEM_FALTA_BAIRRO}
    assert not Endereco.objects.exists()


@pytest.mark.django_db
def test_bairro_reconhecido_ignora_a_escolha_que_o_navegador_mandar(tutor, monkeypatch):
    """O servidor decide: com bairro reconhecido não há lista, e um `bairro` forjado
    não troca a região nem grava a marca."""
    endereco = _salvar(
        tutor, monkeypatch, bairro="Vila Pires", bairro_escolhido=str(bairro("Santo André", "Centro").uuid)
    )

    assert endereco.regiao == bairro("Santo André", "Vila Pires")
    assert not endereco.bairro_escolhido_pelo_tutor


@pytest.mark.django_db
@pytest.mark.parametrize(
    "viacep",
    [{"bairro": "Bairro Que Não Existe"}, {"bairro": ""}, {"erro": ViaCepIndisponivel("fora")}],
    ids=["fora-da-lista", "vazio", "viacep-fora-do-ar"],
)
def test_meu_bairro_nao_esta_na_lista_grava_a_cidade_sem_marca_e_sem_curadoria(tutor, monkeypatch, viacep):
    endereco = _salvar(tutor, monkeypatch, bairro_escolhido=NAO_ESTA_NA_LISTA, logradouro="Rua Xingu", **viacep)

    assert endereco.regiao == cidade("Santo André")
    assert not endereco.bairro_escolhido_pelo_tutor
    assert not BairroNaoReconhecido.objects.exists()


# ─── Curadoria: só o nome que o ViaCEP devolveu e não casou (§3.8.1) ───


@pytest.mark.django_db
def test_so_o_nome_nao_casado_e_contado_na_curadoria(tutor, monkeypatch):
    vila_pires = str(bairro("Santo André", "Vila Pires").uuid)

    _salvar(tutor, monkeypatch, bairro="Bairro Que Não Existe", bairro_escolhido=vila_pires)
    _salvar(tutor, monkeypatch, bairro="", bairro_escolhido=vila_pires)
    _salvar(tutor, monkeypatch, erro=ViaCepIndisponivel("fora"), bairro_escolhido=vila_pires, logradouro="Rua X")

    registro = BairroNaoReconhecido.objects.get()  # vazio e fora do ar não criaram linha
    assert (registro.cidade, registro.nome, registro.contagem) == (cidade("Santo André"), "Bairro Que Não Existe", 1)


@pytest.mark.django_db
def test_so_consultar_o_cep_nao_conta_na_curadoria(tutor, monkeypatch):
    """A consulta do primeiro passo não grava nada: a contagem é na gravação."""
    instalar_viacep(monkeypatch, bairro="Bairro Que Não Existe")

    preencher_por_cep(CEP_SA, tutor)

    assert not BairroNaoReconhecido.objects.exists()


@pytest.mark.django_db
def test_cidade_do_viacep_diferente_da_faixa_pede_a_lista_da_cidade_da_faixa(tutor, monkeypatch):
    """G20 — a faixa é nossa; o ViaCEP dizer outra cidade é evento, e o tutor escolhe
    na lista da cidade da faixa (nunca na de outra)."""
    instalar_viacep(monkeypatch, bairro="Fundação", cidade_viacep="Diadema")

    preenchimento = preencher_por_cep(CEP_SCS, tutor)

    assert preenchimento.motivo == Motivo.DIVERGENTE and preenchimento.pede_bairro
    assert {b.pai for b in preenchimento.bairros()} == {cidade("São Caetano do Sul")}


# ─── G80: a consulta ao ViaCEP com a transação FECHADA ───


@pytest.mark.django_db
def test_g80_a_consulta_ao_viacep_nao_acontece_com_transacao_aberta(tutor, client, monkeypatch):
    """O teste já roda dentro do `atomic` do pytest-django: a medida é quantos
    blocos `atomic` estão abertos NA HORA da consulta, contra os do próprio teste.
    O POST de gravar consulta o CEP de novo (o servidor decide a região) e só
    depois abre a transação de `salvar_endereco`."""
    base = len(connection.atomic_blocks)
    abertos = []
    instalar_viacep(monkeypatch, bairro="Vila Pires", ao_consultar=lambda: abertos.append(len(connection.atomic_blocks)))
    client.force_login(tutor.user)

    resposta = client.post("/conta/enderecos/novo/", {"etapa": "salvar", "cep": CEP_SA, "cep_consultado": CEP_SA, "numero": "10"})

    assert resposta.status_code == 302
    assert tutor.enderecos.count() == 1
    assert abertos == [base]


@pytest.mark.django_db
def test_g80_controle_a_medida_enxerga_a_transacao_aberta(tutor, monkeypatch):
    """Controle: dentro de um `atomic`, a mesma medida acusa um bloco a mais."""
    base = len(connection.atomic_blocks)
    abertos = []
    instalar_viacep(monkeypatch, bairro="Vila Pires", ao_consultar=lambda: abertos.append(len(connection.atomic_blocks)))

    with transaction.atomic():
        preencher_por_cep(CEP_SA, tutor)

    assert abertos == [base + 1]


@pytest.mark.django_db
def test_rua_e_bairro_longos_ou_com_controle_do_viacep_nao_derrubam_a_gravacao(tutor, monkeypatch):
    """O ViaCEP é terceiro: texto maior que a coluna, ou com NUL, seria 500 no INSERT."""
    instalar_viacep(monkeypatch, bairro="Bairro\x00 " + "B" * 300, logradouro="Rua\x00 " + "R" * 300)
    preenchimento = preencher_por_cep(CEP_SA, tutor)

    endereco = salvar_endereco(tutor, preenchimento, DadosDoEndereco(numero="10", bairro=NAO_ESTA_NA_LISTA))

    assert len(endereco.logradouro) == 200 and "\x00" not in endereco.logradouro
    assert len(endereco.bairro_texto) == 100 and "\x00" not in endereco.bairro_texto
