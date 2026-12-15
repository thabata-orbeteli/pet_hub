"""`seed_demo` (E3.x6, ampliado em 27/10/2026 com o cenário de fornecedores FIXO e
MÓVEL) — dados de demonstração para olhar as telas no navegador. O comando é
ferramenta de desenvolvimento: o que se prova aqui é que ele só roda fora de
produção e contra o banco que `SEED_DEMO_BANCO` nomeia (T-005), que rodar de novo não duplica nada (com ou sem flag), que a senha única
impressa entra de fato, que a autoverificação pega o que o cenário não pode
violar, e que o cenário exercita o que só aparece na tela (§17.1): próxima vaga
pulando a parada lotada, "Incluso", móvel sem vaga aberta, fixo sem horário
livre, região sem cobertura, gigante sem fornecedor."""

import datetime
import re
from decimal import Decimal
from io import StringIO

import pytest
from django.contrib.auth import authenticate, get_user_model
from django.core.management import CommandError, call_command
from django.db import connection
from django.urls import reverse

from agendamentos.models import Agendamento, Bloqueio, ParadaMovel, RegraDisponibilidade, Reserva
from agendamentos.services.busca import buscar_fornecedores
from agendamentos.services.disponibilidade import horarios_livres_fixo
from catalogo.models import ItemCatalogo, PrecoServico, Servico
from contas.models import Endereco, Membro, PerfilCliente
from fornecedores.models import (
    AcaoAdministrativa,
    AtendimentoRegiao,
    Empresa,
    Fornecedor,
    PoliticaCondicao,
    Profissional,
    Van,
    Veiculo,
)
from nucleo.tempo import fuso_parede, instante_local
from pets.models import Pet, Porte, Sexo
from pets.services import pet_e_idoso
from regioes.models import Regiao
from tests.apoio_agenda import HOJE

# T-046: cada teste roda o comando inteiro (3–7 s); o arquivo é ~3/4 da suíte.
# Fora do pre-commit, dentro do CI.
pytestmark = pytest.mark.lento

# Tudo que o comando cria, e nada mais: a contagem de cada um antes e depois
# de rodar de novo é a prova da idempotência.
MODELOS_SEMEADOS = [
    get_user_model(),
    Empresa,
    Fornecedor,
    Van,
    Veiculo,
    Profissional,
    AtendimentoRegiao,
    PoliticaCondicao,
    RegraDisponibilidade,
    ItemCatalogo,
    PrecoServico,
    ParadaMovel,
    Reserva,
    Agendamento,
    PerfilCliente,
    Endereco,
    Pet,
    Membro,
]

BANHO_NA_PORTA = "Banho na Porta (demo)"
TOSA_ITINERANTE = "Tosa Itinerante (demo)"
FROTA_SBC = "Frota — SBC"
FROTA_SCS = "Frota — SCS"
BANHO_SOLO = "Banho Solo (demo)"
PATINHAS_SA = "Patinhas — SA"
PATINHAS_SCS = "Patinhas — SCS"
AMIGO_FIEL = "Pet Shop Amigo Fiel (demo)"
BANHO_E_CIA = "Banho & Cia (demo)"
FAMILIA_LOJA = "Família — loja"
FAMILIA_VAN = "Família — van"
VIZINHANCA = "Vizinhança Pet Móvel (demo)"
PERTINHO = "Pet Shop Pertinho (demo)"

SO_MOVEIS = {BANHO_NA_PORTA, TOSA_ITINERANTE, FROTA_SBC, FROTA_SCS, BANHO_SOLO, VIZINHANCA}
SO_FIXOS = {PATINHAS_SA, PATINHAS_SCS, AMIGO_FIEL, BANHO_E_CIA, PERTINHO}
FAMILIA = {FAMILIA_LOJA, FAMILIA_VAN}
# T-069 — um fornecedor em cada status que não é `APROVADO`, com qualquer flag.
STATUS_DO_AUTOCADASTRO = {
    "Rascunho Pet Shop (demo)": ("FIXO", "RASCUNHO"),
    "Em Análise Pet Móvel (demo)": ("MOVEL", "EM_ANALISE"),
    "Recusado Banho e Tosa (demo)": ("FIXO", "RECUSADO"),
    "Pausado Pet Móvel (demo)": ("MOVEL", "PAUSADO"),
}

# Todo login do cenário, menos o `ocupante` (sem senha, nunca impresso).
LOGINS = {
    "tutor",
    "admin",
    "dono",
    "dono.tosa",
    "dono.solo",
    "dono.frota",
    "op.frota.scs",
    "dono.patinhas",
    "dono.patinhas.sa",
    "dono.amigofiel",
    "op.amigofiel",
    "dono.banhocia",
    "dono.familia",
    "dono.vizinhanca",
    "dono.pertinho",
}

TODAS_AS_OPCOES = [{}, {"fixo": True}, {"movel": True}]


def _banco_conectado():
    """O `<host>/<banco>` do banco a que o processo está ligado — nos testes, o
    banco de teste do pytest-django (`test_<nome>`)."""
    dados = connection.settings_dict
    return f"{dados['HOST']}/{dados['NAME']}"


@pytest.fixture
def liberado(settings):
    """T-005 (A11): o seed só roda fora de produção E com `SEED_DEMO_BANCO`
    nomeando o banco conectado. O `DEBUG` não entra."""
    settings.AMBIENTE = "desenvolvimento"
    settings.SEED_DEMO_BANCO = _banco_conectado()


def _rodar(**opcoes):
    saida = StringIO()
    call_command("seed_demo", stdout=saida, **opcoes)
    return saida.getvalue()


def _senha(saida):
    """A senha única: a linha `Senha ...: <senha>` da saída."""
    [linha] = [linha for linha in saida.splitlines() if linha.strip().startswith("Senha")]
    return linha.split()[-1]


def _senha_do_admin(saida):
    """A senha própria do superusuário (T-005): a linha `Admin ...: <senha>`."""
    [linha] = [linha for linha in saida.splitlines() if linha.strip().startswith("Admin")]
    return linha.split()[-1]


ADMIN = "admin@pethub.test"


def _tabela(saida):
    """`login → (papel, empresa · unidade, cai em)` a partir da tabela impressa:
    colunas separadas por dois espaços ou mais."""
    linhas = {}
    for linha in saida.splitlines():
        partes = re.split(r"\s{2,}", linha.strip())
        if len(partes) == 4 and partes[0].endswith("@pethub.test"):
            linhas[partes[0]] = tuple(partes[1:])
    return linhas


def _contagens():
    return {modelo.__name__: modelo.objects.count() for modelo in MODELOS_SEMEADOS}


def _fornecedor(nome):
    return Fornecedor.objects.get(nome=nome)


def _cidade(nome):
    return Regiao.objects.get(nome=nome, tipo=Regiao.Tipo.CIDADE)


def _taxi_dog_em_todos_os_bairros(cidade):
    bairros = Regiao.objects.filter(pai=_cidade(cidade), tipo=Regiao.Tipo.BAIRRO, ativa=True)
    assert bairros.exists()
    return {(pk, AtendimentoRegiao.Tipo.TAXI_DOG) for pk in bairros.values_list("pk", flat=True)}


def _pet(nome):
    return Pet.objects.get(cliente__user__username="tutor@pethub.test", nome=nome)


def _banho():
    return Servico.objects.get(slug="banho")


def _nomes(resultados):
    return {r.fornecedor.nome for r in resultados}


def _cnpj_valido(cnpj):
    def digito(base, pesos):
        resto = sum(int(d) * p for d, p in zip(base, pesos, strict=True)) % 11
        return "0" if resto < 2 else str(11 - resto)

    primeiro = digito(cnpj[:12], [5, 4, 3, 2, 9, 8, 7, 6, 5, 4, 3, 2])
    segundo = digito(cnpj[:12] + primeiro, [6, 5, 4, 3, 2, 9, 8, 7, 6, 5, 4, 3, 2])
    return cnpj[12:] == primeiro + segundo


# ─── O portão ───


# T-005 (A11): a trava olha o banco conectado e o ambiente, não o DEBUG. Cada
# recusa abaixo parte do `liberado` e desfaz UMA condição — o controle positivo
# é `test_liberado_cria_o_cenario`, com as mesmas condições intactas.
OPCOES_DO_PORTAO = [*TODAS_AS_OPCOES, {"teste": True}]
NENHUMA_LINHA = {modelo.__name__: 0 for modelo in MODELOS_SEMEADOS}


@pytest.mark.parametrize("opcoes", OPCOES_DO_PORTAO)
def test_debug_ligado_sozinho_nao_libera(db, settings, liberado, opcoes):
    settings.DEBUG = True
    settings.SEED_DEMO_BANCO = ""

    with pytest.raises(CommandError, match="SEED_DEMO_BANCO"):
        _rodar(**opcoes)

    assert _contagens() == NENHUMA_LINHA


@pytest.mark.parametrize("opcoes", OPCOES_DO_PORTAO)
def test_recusa_quando_a_variavel_nomeia_outro_banco(db, settings, liberado, opcoes):
    """O caso do A11: o `.env` local liberado para o banco de dev, e o
    `DATABASE_URL` trocado para outro (o Neon de produção). A liberação não
    acompanha a troca."""
    settings.SEED_DEMO_BANCO = "localhost/pethub_de_outro_lugar"

    with pytest.raises(CommandError, match="outro banco"):
        _rodar(**opcoes)

    assert _contagens() == NENHUMA_LINHA


@pytest.mark.parametrize("opcoes", OPCOES_DO_PORTAO)
def test_nunca_roda_em_producao_nem_com_a_variavel_certa(db, settings, liberado, opcoes):
    settings.AMBIENTE = "producao"

    with pytest.raises(CommandError, match="produção"):
        _rodar(**opcoes)

    assert _contagens() == NENHUMA_LINHA


@pytest.mark.parametrize("opcoes", OPCOES_DO_PORTAO)
def test_recusa_banco_com_usuario_de_verdade(db, settings, liberado, opcoes):
    """O que a variável não pega (revisão de segurança da T-005): quem monta o
    `.env.demo` copia do Neon a string do branch errado e tira a liberação dessa
    mesma string — as duas conferem. O sinal que sobra é o próprio banco: o
    cenário só tem contas `@pethub.test`, e um banco com qualquer outra conta é
    um banco de gente de verdade."""
    get_user_model().objects.create_user("pessoa@exemplo.com.br", "pessoa@exemplo.com.br", None)
    antes = _contagens()

    with pytest.raises(CommandError, match="fora de @pethub.test"):
        _rodar(**opcoes)

    assert _contagens() == antes
    assert get_user_model().objects.count() == 1


def test_liberado_cria_o_cenario(db, relogio, settings, liberado):
    """O controle positivo das recusas acima: o mesmo comando, com ambiente fora
    de produção e a variável nomeando o banco conectado, cria — senão as recusas
    passariam com um comando que nunca cria nada. E com o DEBUG desligado, que
    é como a demonstração roda."""
    settings.DEBUG = False

    _rodar()

    contagens = _contagens()
    assert contagens["Empresa"] == 14  # 10 + as 4 do cenário de status (T-069)
    assert contagens["Fornecedor"] == 17
    assert contagens["Van"] == 12
    assert contagens["Veiculo"] == 3
    assert contagens["Profissional"] == 13
    # 7 de Pet Móvel por cidade, 4 da Vizinhança (3 bairros de SA + SCS inteira), uma
    # de taxi dog por bairro de Santo André (Banho & Cia) e 2 do Pertinho.
    # Mais 2: os dois móveis do cenário de status (T-069) cobrem São Bernardo.
    assert contagens["AtendimentoRegiao"] == 7 + 4 + len(_taxi_dog_em_todos_os_bairros("Santo André")) + 2 + 2
    assert contagens["Membro"] == 13
    # Os 10 do tutor, o Pingo (que faleceu, T-063) e os 3 do ocupante: Pipoca, Lola e Cacau.
    assert contagens["Pet"] == 14
    assert contagens["Endereco"] == 8  # 6 do tutor (2 com bairro escolhido), 2 do ocupante
    assert get_user_model().objects.count() == 16
    assert get_user_model().objects.filter(is_superuser=True).count() == 1


# ─── Idempotência e flags ───


@pytest.mark.parametrize("opcoes", TODAS_AS_OPCOES)
def test_rodar_duas_vezes_nao_duplica(db, relogio, liberado, opcoes):
    _rodar(**opcoes)
    primeira = _contagens()

    _rodar(**opcoes)

    assert _contagens() == primeira


def test_rodar_no_dia_seguinte_so_completa_a_janela(db, relogio, liberado):
    """As paradas de ontem ficam (são histórico); entra só o dia novo no fim da
    janela de 7 dias, e a "amanhã" nova ganha as reservas do ocupante."""
    _rodar()
    antes = _contagens()

    relogio.momento += datetime.timedelta(days=1)
    _rodar()
    depois = _contagens()

    # O D+7 novo: Banho na Porta 2 (9h e 14h), Banho Solo 2, Frota-SBC 1, Frota-SCS 1, Família-van 1,
    # Vizinhança 2 (10h e 15h).
    assert depois["ParadaMovel"] == antes["ParadaMovel"] + 9
    # Amanhã novo: a lotada do Banho na Porta, a vaga do ocupante na Frota-SCS
    # e os 4 horários de 1h do Banho & Cia (9h–13h, 1 profissional).
    assert depois["Reserva"] == antes["Reserva"] + 6
    assert depois["Agendamento"] == antes["Agendamento"] + 6
    tempo = ("ParadaMovel", "Reserva", "Agendamento")
    assert {k: v for k, v in depois.items() if k not in tempo} == {k: v for k, v in antes.items() if k not in tempo}


def _fornecedores_criados():
    return set(Fornecedor.objects.values_list("nome", flat=True))


def test_so_fixo_cria_os_fixos_e_a_familia_inteira(db, relogio, liberado):
    _rodar(fixo=True)

    assert _fornecedores_criados() == SO_FIXOS | FAMILIA | set(STATUS_DO_AUTOCADASTRO)


def test_so_movel_cria_os_moveis_e_a_familia_inteira(db, relogio, liberado):
    _rodar(movel=True)

    assert _fornecedores_criados() == SO_MOVEIS | FAMILIA | set(STATUS_DO_AUTOCADASTRO)


def test_as_duas_flags_juntas_sao_o_mesmo_que_nenhuma(db, relogio, liberado):
    """As duas juntas já fazem o cenário inteiro: rodar SEM flag em seguida não
    acrescenta nada, e o que existe é tudo (`test_sem_flag_cria_tudo`)."""
    _rodar(fixo=True, movel=True)
    das_duas = _contagens()

    assert _fornecedores_criados() == SO_MOVEIS | SO_FIXOS | FAMILIA | set(STATUS_DO_AUTOCADASTRO)

    _rodar()

    assert _contagens() == das_duas


def test_sem_flag_cria_tudo(db, relogio, liberado):
    _rodar()

    assert _fornecedores_criados() == SO_MOVEIS | SO_FIXOS | FAMILIA | set(STATUS_DO_AUTOCADASTRO)


@pytest.mark.parametrize("opcoes", [{"fixo": True}, {"movel": True}])
def test_flag_nunca_apaga_nada(db, relogio, liberado, opcoes):
    """Carga completa e, por cima, uma carga parcial: o que a flag não pede
    continua lá, e nada novo aparece."""
    _rodar()
    completo = _contagens()

    _rodar(**opcoes)

    assert _contagens() == completo


@pytest.mark.parametrize("opcoes", [{"fixo": True}, {"movel": True}])
def test_a_base_entra_com_qualquer_flag(db, relogio, liberado, opcoes):
    _rodar(**opcoes)

    assert PerfilCliente.objects.filter(user__username__in=["tutor@pethub.test", "ocupante@pethub.test"]).count() == 2
    assert get_user_model().objects.filter(username="admin@pethub.test", is_superuser=True).exists()
    # 10 + o Pingo, que faleceu (T-063) — no Histórico, mas o pet nunca é apagado.
    assert Pet.objects.filter(cliente__user__username="tutor@pethub.test").count() == 11
    assert Endereco.objects.filter(cliente__user__username="tutor@pethub.test").count() == 6


# ─── Senha única, logins e a tabela ───


def test_a_senha_impressa_entra_em_todos_os_logins_e_muda_a_cada_execucao(db, relogio, liberado):
    primeira = _rodar()
    senha_1 = _senha(primeira)

    assert {login.split("@")[0] for login in _tabela(primeira)} == LOGINS
    for login in _tabela(primeira):
        if login != ADMIN:
            assert authenticate(username=login, password=senha_1) is not None, login

    segunda = _rodar()
    senha_2 = _senha(segunda)

    assert senha_2 != senha_1
    for login in _tabela(segunda):
        if login != ADMIN:
            assert authenticate(username=login, password=senha_2) is not None, login
            assert authenticate(username=login, password=senha_1) is None, login


@pytest.mark.parametrize("opcoes", OPCOES_DO_PORTAO)
def test_o_admin_tem_senha_propria_fora_da_entregue_aos_testadores(db, relogio, liberado, opcoes):
    """T-005: na demonstração, a senha da tabela vai para os testadores (o dono
    do Studio, colegas). Com ela ninguém entra como superusuário — o Admin
    mostra todas as empresas, tutores e endereços."""
    saida = _rodar(**opcoes)
    senha, senha_do_admin = _senha(saida), _senha_do_admin(saida)

    assert senha_do_admin != senha
    assert authenticate(username=ADMIN, password=senha) is None
    assert authenticate(username=ADMIN, password=senha_do_admin) is not None


def test_a_senha_vale_tambem_para_os_logins_que_a_flag_nao_recriou(db, relogio, liberado):
    """`--fixo` depois de uma carga completa: o login do móvel já existe e não é
    tocado pelo cenário — mas a senha impressa precisa valer para ele também."""
    _rodar()

    senha = _senha(_rodar(fixo=True))

    assert authenticate(username="dono@pethub.test", password=senha) is not None
    assert authenticate(username="dono.frota@pethub.test", password=senha) is not None


def test_a_tabela_diz_onde_cada_login_cai(db, relogio, liberado):
    tabela = _tabela(_rodar())

    assert tabela["tutor@pethub.test"][2] == reverse("busca")
    assert tabela["admin@pethub.test"][2] == reverse("admin:index")
    assert tabela["dono.patinhas.sa@pethub.test"][2] == reverse("agenda_do_dia")
    assert tabela["op.frota.scs@pethub.test"][0] == "OPERADOR"
    assert tabela["op.frota.scs@pethub.test"][1] == f"Frota Pet Móvel (demo) · {FROTA_SCS}"
    assert tabela["dono.frota@pethub.test"][1].startswith("Frota Pet Móvel (demo)")


def test_o_ocupante_da_vaga_lotada_nao_tem_senha_utilizavel(db, relogio, liberado):
    saida = _rodar()

    ocupante = get_user_model().objects.get(username="ocupante@pethub.test")
    assert not ocupante.has_usable_password()
    assert "ocupante@pethub.test" not in saida


def _membro(login):
    return Membro.objects.get(user__username=f"{login}@pethub.test")


def test_cada_empresa_tem_um_dono_e_os_vinculos_por_unidade(db, relogio, liberado):
    _rodar()

    assert _membro("dono").empresa.razao_social.startswith("Banho na Porta")
    assert _membro("dono").fornecedor is None
    assert _membro("dono.tosa").empresa.razao_social.startswith("Tosa Itinerante")
    # Dono da Rede Patinhas vê as duas unidades; o outro, só a de Santo André.
    assert (_membro("dono.patinhas").papel, _membro("dono.patinhas").fornecedor) == (Membro.Papel.DONO, None)
    assert (_membro("dono.patinhas.sa").papel, _membro("dono.patinhas.sa").fornecedor.nome) == (
        Membro.Papel.DONO,
        PATINHAS_SA,
    )
    assert _membro("dono.patinhas").empresa == _membro("dono.patinhas.sa").empresa
    assert (_membro("op.frota.scs").papel, _membro("op.frota.scs").fornecedor.nome) == (
        Membro.Papel.OPERADOR,
        FROTA_SCS,
    )
    assert (_membro("op.amigofiel").papel, _membro("op.amigofiel").fornecedor) == (Membro.Papel.OPERADOR, None)
    assert _membro("op.amigofiel").empresa == _membro("dono.amigofiel").empresa
    # Profissional não tem login (§3.2).
    assert not Profissional.objects.filter(user__isnull=False).exists()


def test_os_cnpjs_novos_tem_digito_verificador_valido_e_os_antigos_ficam_como_estao(db, relogio, liberado):
    _rodar()

    antigos = {"99999999000101", "99999999000102"}
    cnpjs = set(Empresa.objects.values_list("cnpj", flat=True))
    assert antigos <= cnpjs
    assert len(cnpjs - antigos) == 12
    assert all(_cnpj_valido(cnpj) for cnpj in cnpjs - antigos)
    assert not any(_cnpj_valido(cnpj) for cnpj in antigos)


# ─── A autoverificação ───


def _van_e_veiculo():
    Veiculo.objects.create(fornecedor=_fornecedor(FROTA_SBC), apelido="Kombi", placa="KOM1B23", capacidade_pets=2)


def _movel_sem_van_com_veiculo():
    """Só a checagem "MOVEL tem Veiculo": sem Van, a de "Van e Veiculo" não dispara."""
    movel = Fornecedor(
        empresa=_fornecedor(FROTA_SBC).empresa,
        nome="Móvel sem van",
        tipo=Fornecedor.Tipo.MOVEL,
        endereco_cep="09725000",  # já normalizado: aqui não passa por `derivar_regiao_do_endereco`
        endereco_logradouro="Rua do Teste",
        endereco_numero="1",
        duracao_vaga_minutos=120,
    )
    movel.save()
    Veiculo.objects.create(fornecedor=movel, apelido="Kombi", placa="SVN1A23", capacidade_pets=2)


def _fixo_com_van():
    Van.objects.create(fornecedor=_fornecedor(AMIGO_FIEL), apelido="Van intrusa", placa="INT1R23")


def _motorista_atendendo():
    motorista = Profissional.objects.get(fornecedor=_fornecedor(BANHO_E_CIA), dirige=True)
    agendamento = Agendamento.objects.filter(profissional__fornecedor=_fornecedor(BANHO_E_CIA)).first()
    Agendamento.objects.filter(pk=agendamento.pk).update(profissional=motorista)
    # O horário que a Tânia perdeu fica fechado: sem isso a segunda carga o lotaria de
    # novo com a Cacau, que já está nele (com o Jorge) — e desde a T-013 o mesmo pet não
    # entra duas vezes no mesmo horário, então a carga cairia antes da autoverificação.
    Bloqueio.objects.create(
        fornecedor=agendamento.profissional.fornecedor,
        profissional=agendamento.profissional,
        inicio=agendamento.inicio,
        fim=agendamento.fim,
    )


def _preco_em_matriz_vazia():
    item = ItemCatalogo.objects.create(fornecedor=_fornecedor(PATINHAS_SCS), servico=_banho())
    PrecoServico.objects.create(
        item_catalogo=item,
        especie="CAO",
        porte="PEQUENO",
        pelagem="LONGO",
        modo=PrecoServico.Modo.COBRADO,
        preco_centavos=5000,
        duracao_minutos=60,
    )


def _paradas_acima_do_teto():
    amanha = HOJE + datetime.timedelta(days=1)
    # Frota — SCS: 2 vans, e a das 10h já abre 2. Esta, às 11h, soma 4 dentro das 10h–12h.
    ParadaMovel.objects.create(
        fornecedor=_fornecedor(FROTA_SCS),
        regiao=_cidade("São Caetano do Sul"),
        data=amanha,
        horario_inicio=datetime.time(11),
        vagas=2,
    )


@pytest.mark.parametrize(
    ("violacao", "trecho"),
    [
        pytest.param(_van_e_veiculo, "Van e Veiculo", id="van-e-veiculo"),
        pytest.param(_movel_sem_van_com_veiculo, "MOVEL e tem Veiculo", id="movel-com-veiculo"),
        pytest.param(_fixo_com_van, "FIXO e tem Van", id="fixo-com-van"),
        pytest.param(_motorista_atendendo, "não atende", id="motorista-atendendo"),
        pytest.param(_preco_em_matriz_vazia, PATINHAS_SCS, id="matriz-vazia-com-preco"),
        pytest.param(_paradas_acima_do_teto, "teto", id="paradas-acima-do-teto"),
    ],
)
def test_a_autoverificacao_pega_o_que_o_cenario_nao_pode_violar(db, relogio, liberado, violacao, trecho):
    _rodar()
    violacao()

    with pytest.raises(CommandError, match=trecho):
        _rodar()


def test_a_autoverificacao_desfaz_a_carga_inteira(db, relogio, liberado):
    """Falha barulhenta não deixa meia demonstração: num dia seguinte o comando
    teria criado paradas e reservas, e o `CommandError` leva tudo junto."""
    _rodar()
    _van_e_veiculo()
    relogio.momento += datetime.timedelta(days=1)
    antes = _contagens()

    with pytest.raises(CommandError):
        _rodar()

    assert _contagens() == antes


# ─── Os fornecedores que já existiam ficam como estão ───


def test_os_dois_moveis_antigos_nao_mudam(db, relogio, liberado):
    _rodar()

    porta, tosa = _fornecedor(BANHO_NA_PORTA), _fornecedor(TOSA_ITINERANTE)
    assert (porta.vans.count(), tosa.vans.count()) == (2, 1)
    assert (porta.duracao_vaga_minutos, tosa.duracao_vaga_minutos) == (120, 120)
    # 3 serviços × 2 células e 2 serviços × 2 células.
    assert PrecoServico.objects.filter(item_catalogo__fornecedor=porta).count() == 6
    assert PrecoServico.objects.filter(item_catalogo__fornecedor=tosa).count() == 4
    assert ParadaMovel.objects.filter(fornecedor=porta).count() == 14
    assert ParadaMovel.objects.filter(fornecedor=tosa).count() == 0
    assert porta.empresa.cnpj == "99999999000101"


# ─── Os móveis novos ───


def test_a_frota_sbc_tem_3_vans_vagas_em_sbc_e_nenhuma_parada_em_sa(db, relogio, liberado):
    _rodar()

    frota = _fornecedor(FROTA_SBC)
    assert frota.vans.count() == 3
    assert frota.duracao_vaga_minutos == 120
    assert set(frota.atendimentos_regiao.values_list("regiao__nome", flat=True)) == {
        "São Bernardo do Campo",
        "Santo André",
    }
    paradas = ParadaMovel.objects.filter(fornecedor=frota)
    assert paradas.count() == 7
    assert set(paradas.values_list("regiao__nome", "horario_inicio", "vagas")) == {
        ("São Bernardo do Campo", datetime.time(14), 3)
    }


def test_a_frota_scs_tem_uma_das_duas_vagas_de_amanha_ocupada_e_nenhum_gigante(db, relogio, liberado):
    _rodar()

    scs = _fornecedor(FROTA_SCS)
    amanha = HOJE + datetime.timedelta(days=1)
    parada = ParadaMovel.objects.get(fornecedor=scs, data=amanha, horario_inicio=datetime.time(10))
    assert parada.vagas == 2
    assert parada.agendamentos.count() == 1
    assert parada.agendamentos.get().van is not None
    assert scs.vans.count() == 2
    assert not PrecoServico.objects.filter(item_catalogo__fornecedor=scs, porte=Porte.GIGANTE).exists()
    assert PrecoServico.objects.filter(item_catalogo__fornecedor=scs, especie="GATO").exists()


def test_o_banho_solo_tem_o_banho_do_pequeno_longo_dentro_da_vaga_e_o_do_medio_duplo_fora(db, relogio, liberado):
    _rodar()

    solo = _fornecedor(BANHO_SOLO)
    assert solo.duracao_vaga_minutos == 60
    assert solo.vans.count() == 1
    assert set(ItemCatalogo.objects.filter(fornecedor=solo).values_list("servico__slug", flat=True)) == {
        "banho",
        "tosa-higienica",
    }
    celula = PrecoServico.objects.filter(item_catalogo__fornecedor=solo, item_catalogo__servico__slug="banho", especie="CAO")
    assert celula.get(porte="PEQUENO", pelagem="LONGO").duracao_minutos <= 60
    assert celula.get(porte="MEDIO", pelagem="DUPLO").duracao_minutos > 60
    horarios = set(
        ParadaMovel.objects.filter(fornecedor=solo).values_list("regiao__nome", "horario_inicio", "vagas")
    )
    assert horarios == {("Santo André", datetime.time(9), 1), ("Santo André", datetime.time(14), 1)}


def test_a_familia_van_tem_2_vans_e_vagas_as_9h_em_sbc(db, relogio, liberado):
    _rodar()

    van = _fornecedor(FAMILIA_VAN)
    assert van.empresa == _fornecedor(FAMILIA_LOJA).empresa
    assert (van.tipo, van.vans.count(), van.duracao_vaga_minutos) == (Fornecedor.Tipo.MOVEL, 2, 120)
    assert set(ParadaMovel.objects.filter(fornecedor=van).values_list("regiao__nome", "horario_inicio", "vagas")) == {
        ("São Bernardo do Campo", datetime.time(9), 2)
    }


# ─── Os fixos ───


def test_nenhum_fornecedor_mistura_van_e_veiculo(db, relogio, liberado):
    _rodar()

    for fornecedor in Fornecedor.objects.all():
        if fornecedor.tipo == Fornecedor.Tipo.MOVEL:
            assert not fornecedor.veiculos.exists(), fornecedor
        else:
            assert not fornecedor.vans.exists(), fornecedor
    assert set(Fornecedor.objects.filter(veiculos__isnull=False).values_list("nome", flat=True)) == {
        BANHO_E_CIA,
        FAMILIA_LOJA,
        PERTINHO,
    }


def test_motorista_nunca_atende(db, relogio, liberado):
    _rodar()

    assert not Agendamento.objects.filter(profissional__isnull=False, profissional__atende=False).exists()
    assert Profissional.objects.filter(dirige=True).count() == 3
    assert Profissional.objects.filter(fornecedor=_fornecedor(AMIGO_FIEL), atende=True).count() == 3


def test_as_patinhas_sa_nao_atendem_mais_gato_mas_guardam_o_preco_e_a_scs_nasce_vazia(db, relogio, liberado):
    _rodar()

    gatos = PrecoServico.objects.filter(item_catalogo__fornecedor=_fornecedor(PATINHAS_SA), especie="GATO")
    assert gatos.exists()
    assert set(gatos.values_list("modo", flat=True)) == {PrecoServico.Modo.NAO_OFERECE}
    assert not gatos.filter(preco_centavos__lte=0).exists()
    assert PrecoServico.objects.filter(item_catalogo__fornecedor=_fornecedor(PATINHAS_SA), especie="CAO").exists()
    assert not PrecoServico.objects.filter(item_catalogo__fornecedor=_fornecedor(PATINHAS_SCS)).exists()
    assert Profissional.objects.filter(fornecedor=_fornecedor(PATINHAS_SCS)).count() == 1
    assert Profissional.objects.filter(fornecedor=_fornecedor(PATINHAS_SA)).count() == 2


def test_o_cenario_tem_celula_incluso_so_no_corte_de_unhas(db, relogio, liberado):
    """É o "Incluso" que a tela mostra em vez de R$ 0,00 (`catalogo-servicos.md`
    §5.3). Preço ≤ 0 nunca chega a existir — é do CHECK do banco, não do seed (§4.19)."""
    _rodar()

    incluso = PrecoServico.objects.filter(modo=PrecoServico.Modo.INCLUSO)
    assert set(incluso.values_list("item_catalogo__servico__slug", flat=True)) == {"corte-unhas"}


def test_a_familia_loja_nao_tem_gigante_nem_gato(db, relogio, liberado):
    _rodar()

    celulas = PrecoServico.objects.filter(item_catalogo__fornecedor=_fornecedor(FAMILIA_LOJA))
    assert celulas.exists()
    assert not celulas.filter(porte=Porte.GIGANTE).exists()
    assert not celulas.filter(especie="GATO").exists()


def test_o_banho_e_cia_tem_taxi_dog_em_sa_e_amanha_sem_nenhum_horario_livre(db, relogio, liberado):
    _rodar()

    loja = _fornecedor(BANHO_E_CIA)
    assert loja.veiculos.count() == 1
    assert set(loja.atendimentos_regiao.values_list("regiao_id", "tipo")) == _taxi_dog_em_todos_os_bairros(
        "Santo André"
    )
    # T-011: o com taxa da demo — o Bom Pelo é o incluso.
    assert (loja.taxi_dog_modo, loja.taxi_dog_preco_centavos) == (Fornecedor.TaxiDogModo.COM_TAXA, 4000)
    amanha = HOJE + datetime.timedelta(days=1)
    assert horarios_livres_fixo(loja, amanha, 30) == []
    depois_de_amanha = HOJE + datetime.timedelta(days=2)
    assert horarios_livres_fixo(loja, depois_de_amanha, 30) != []


def test_o_meio_periodo_do_amigo_fiel_so_vale_a_tarde_com_dois_profissionais(db, relogio, liberado):
    """A Maria trabalha das 9h às 13h; um atendimento de 60 min só cabe nela se
    começar até as 12h. O de 12h30 já passa do fim da regra dela (§10.8 D2)."""
    _rodar()

    loja = _fornecedor(AMIGO_FIEL)
    livres = horarios_livres_fixo(loja, HOJE + datetime.timedelta(days=2), 60)
    fuso = fuso_parede()
    com_a_maria = [h for h in livres if h.inicio.astimezone(fuso).time() <= datetime.time(12)]
    sem_a_maria = [h for h in livres if h.inicio.astimezone(fuso).time() >= datetime.time(12, 30)]
    assert com_a_maria
    assert sem_a_maria
    assert {len(h.profissionais) for h in com_a_maria} == {3}
    assert {len(h.profissionais) for h in sem_a_maria} == {2}
    assert min(h.inicio.astimezone(fuso).time() for h in livres) == datetime.time(9)
    assert max(h.inicio.astimezone(fuso).time() for h in livres) == datetime.time(17)


def test_as_politicas_de_condicao_so_mudam_onde_o_cenario_pede(db, relogio, liberado):
    """As três linhas nascem com o Fornecedor (§4.9, `atende=False`); o cenário
    só liga as que o pedido nomeia."""
    _rodar()

    def politicas(nome):
        return {
            p.condicao.slug: (p.atende, p.acrescimo_minutos)
            for p in PoliticaCondicao.objects.filter(fornecedor=_fornecedor(nome)).select_related("condicao")
        }

    assert politicas(FROTA_SBC) == {
        "IDOSO": (True, 15),
        "AGRESSIVO": (False, 0),
        "NECESSIDADES_ESPECIAIS": (False, 0),
    }
    assert politicas(AMIGO_FIEL) == {
        "IDOSO": (True, 15),
        "AGRESSIVO": (True, 30),
        "NECESSIDADES_ESPECIAIS": (False, 0),
    }
    for nome in (FROTA_SCS, BANHO_SOLO, PATINHAS_SA, PATINHAS_SCS, BANHO_E_CIA, FAMILIA_LOJA, FAMILIA_VAN):
        assert {atende for atende, _ in politicas(nome).values()} == {False}, nome


def _politica_idoso(nome):
    return PoliticaCondicao.objects.filter(fornecedor=_fornecedor(nome), condicao__slug="IDOSO")


def test_fornecedor_que_ja_existia_nao_tem_a_politica_reconfigurada(db, relogio, liberado):
    """O seed só configura a `PoliticaCondicao` de um fornecedor que ELE cria
    nesta execução. Um dono que revogou ou reajustou não é revertido na próxima:
    "atende=False, 0 min" é estado padrão e também recusa declarada, e o seed
    não tem como distinguir os dois (§4.9)."""
    _rodar()
    _politica_idoso(AMIGO_FIEL).update(atende=False, acrescimo_minutos=0)  # o dono revogou
    _politica_idoso(FROTA_SBC).update(acrescimo_minutos=45)  # o dono reajustou

    _rodar()

    assert _politica_idoso(AMIGO_FIEL).values_list("atende", "acrescimo_minutos").get() == (False, 0)
    assert _politica_idoso(FROTA_SBC).values_list("atende", "acrescimo_minutos").get() == (True, 45)


def test_so_o_fornecedor_criado_agora_recebe_a_politica(db, relogio, liberado):
    """`--fixo` cria o Amigo Fiel; o dono revoga; `--movel` cria a Frota (que
    ganha a política) e não toca no Amigo Fiel."""
    _rodar(fixo=True)
    _politica_idoso(AMIGO_FIEL).update(atende=False, acrescimo_minutos=0)

    _rodar(movel=True)

    assert _politica_idoso(AMIGO_FIEL).values_list("atende", "acrescimo_minutos").get() == (False, 0)
    assert _politica_idoso(FROTA_SBC).values_list("atende", "acrescimo_minutos").get() == (True, 15)


# ─── O ocupante ───


def test_nenhuma_reserva_do_seed_e_do_tutor_e_o_ocupante_ocupa_tres_fornecedores(db, relogio, liberado):
    """O tutor da demonstração não nasce com reserva ATIVA que não fez, em nenhum
    fornecedor. A única dele é a do Pingo, que o falecimento cancelou (T-063): é o
    histórico em Meus agendamentos. O controle positivo: o ocupante tem reserva nos
    três que ocupa."""
    _rodar()

    do_ocupante = Reserva.objects.filter(cliente__user__username="ocupante@pethub.test")
    do_tutor = Agendamento.objects.filter(reserva__cliente__user__username="tutor@pethub.test")
    assert set(Reserva.objects.values_list("cliente__user__username", flat=True)) == {
        "ocupante@pethub.test",
        "tutor@pethub.test",
    }
    assert set(do_ocupante.values_list("fornecedor__nome", flat=True)) == {BANHO_NA_PORTA, FROTA_SCS, BANHO_E_CIA}
    assert {(a.pet.nome, a.status, a.reserva.fornecedor.nome) for a in do_tutor} == {("Pingo", "CANCELADO", PATINHAS_SA)}


def test_o_ocupante_usa_um_pet_por_fornecedor_que_ocupa(db, relogio, liberado):
    _rodar()

    onde = {}
    for pet, fornecedor in Agendamento.objects.values_list("pet__nome", "reserva__fornecedor__nome"):
        onde.setdefault(pet, set()).add(fornecedor)

    # E o Pingo do tutor, com a reserva cancelada pelo falecimento (T-063).
    assert onde == {"Pipoca": {BANHO_NA_PORTA}, "Lola": {FROTA_SCS}, "Cacau": {BANHO_E_CIA}, "Pingo": {PATINHAS_SA}}


def _sobreposicoes():
    achadas = []
    for pet in Pet.objects.all():
        horarios = list(Agendamento.objects.filter(pet=pet).order_by("inicio", "fim").values_list("inicio", "fim"))
        for (_, fim_anterior), (inicio, _) in zip(horarios, horarios[1:], strict=False):
            if inicio < fim_anterior:
                achadas.append(pet.nome)
    return achadas


def test_nenhum_pet_tem_agendamentos_sobrepostos(db, relogio, liberado):
    """Um pet não está em dois lugares ao mesmo tempo: o painel do ocupante, ou
    o de quem olhar o dado, não pode mostrar um cenário impossível."""
    _rodar()
    assert _sobreposicoes() == []

    relogio.momento += datetime.timedelta(days=1)
    _rodar()
    assert _sobreposicoes() == []


# ─── Os pets e os endereços do tutor ───


def test_os_pets_do_tutor_caem_nas_celulas_do_cenario(db, relogio, liberado):
    _rodar()

    esperado = {
        "Thor": ("CAO", "PEQUENO", "LONGO"),
        "Mel": ("CAO", "MEDIO", "DUPLO"),
        "Bidu": ("CAO", "MEDIO", "CURTO"),
        "Fifi": ("CAO", "PEQUENO", "ENCARACOLADO"),
        "Zeca": ("CAO", "PEQUENO", "DURO"),  # 9,99 kg
        "Beethoven": ("CAO", "GIGANTE", "DUPLO"),
        "Mingau": ("GATO", "MEDIO", "CURTO"),
        "Nina": ("GATO", "MEDIO", "LONGO"),
        "Tobias": ("CAO", "MINI", "LONGO"),
        "Rex": ("CAO", "GRANDE", "CURTO"),
    }
    # Os de Meus pets; o Pingo, no Histórico, tem o teste dele (T-063).
    pets = Pet.objects.vivos().filter(cliente__user__username="tutor@pethub.test")
    assert {p.nome: (p.especie, p.porte, p.pelagem) for p in pets} == esperado
    assert _pet("Bidu").peso_kg == Decimal("10.00")
    assert _pet("Zeca").peso_kg == Decimal("9.99")
    assert pet_e_idoso(_pet("Tobias"))
    assert not any(pet_e_idoso(_pet(nome)) for nome in ("Bidu", "Fifi", "Zeca", "Beethoven", "Mingau", "Nina", "Rex"))
    assert _pet("Rex").agressivo
    assert not any(p.agressivo for p in pets.exclude(nome="Rex"))
    assert all(p.sexo in (Sexo.MACHO, Sexo.FEMEA) for p in pets)


def test_os_enderecos_do_tutor_cobrem_as_tres_cidades_e_um_cep_de_fora(db, relogio, liberado):
    _rodar()

    tutor = PerfilCliente.objects.get(user__username="tutor@pethub.test")
    regioes = [e.regiao.nome if e.regiao else None for e in tutor.enderecos.order_by("id")]
    assert regioes == ["São Bernardo do Campo", "Santo André", "São Caetano do Sul", None, "Vila Bastos", "Utinga"]
    assert tutor.enderecos.filter(padrao=True).count() == 1


@pytest.mark.parametrize("opcoes", TODAS_AS_OPCOES)
def test_todo_fornecedor_tem_telefone_de_contato_e_toda_empresa_a_chave_pix(db, relogio, liberado, opcoes):
    """T-013 — o checkout mostra a chave Pix da `Empresa` e a reserva cancelada, o
    telefone do `Fornecedor` (§3.9.1). O seed preenche os dois em qualquer cenário."""
    _rodar(**opcoes)

    assert not Fornecedor.objects.filter(telefone_contato="").exists()
    assert not Empresa.objects.filter(chave_pix__isnull=True).exists()
    assert not Empresa.objects.filter(chave_pix="").exists()
    assert Fornecedor.objects.exists() and Empresa.objects.exists()


def test_o_seed_nao_sobrescreve_o_telefone_nem_a_chave_que_ja_existiam(db, relogio, liberado):
    _rodar()
    fornecedor = Fornecedor.objects.order_by("id").first()
    Fornecedor.objects.filter(pk=fornecedor.pk).update(telefone_contato="11999990000")
    Empresa.objects.filter(pk=fornecedor.empresa_id).update(chave_pix="pix@dono.test")

    _rodar()

    fornecedor.refresh_from_db()
    assert fornecedor.telefone_contato == "11999990000"
    assert Empresa.objects.get(pk=fornecedor.empresa_id).chave_pix == "pix@dono.test"


def test_cenario_de_desenvolvimento_tem_chave_nova_e_endereco_novo_esperando_aprovacao(db, relogio, liberado):
    """T-071 (09/12/2026, Thábata — sem montar nada no Admin): o Amigo Fiel pede uma
    chave Pix nova e o Banho & Cia, um endereço novo; os dois continuam com os dados
    aprovados. Rodar de novo, depois da decisão da equipe, não refaz o pedido."""
    from fornecedores import mudancas
    from fornecedores.models import AcaoAdministrativa

    _rodar()
    amigo = Fornecedor.objects.select_related("empresa").get(nome="Pet Shop Amigo Fiel (demo)")
    banho = Fornecedor.objects.get(nome="Banho & Cia (demo)")

    assert amigo.empresa.chave_pix and amigo.empresa.chave_pix_nova == "financeiro@amigofiel.test"
    assert banho.endereco_logradouro == "Avenida Industrial"
    assert mudancas.endereco_pendente(banho).logradouro == "Rua das Figueiras"

    admin = get_user_model().objects.get(username__startswith="admin@")
    mudancas.recusar_mudanca(amigo, AcaoAdministrativa.Mudanca.CHAVE_PIX, admin, "Chave de teste.")
    _rodar()

    assert Empresa.objects.get(pk=amigo.empresa_id).chave_pix_nova is None


# ─── O que só aparece na tela (§17.1) ───


def _sexos():
    return dict(Pet.objects.filter(nome__in=("Thor", "Mel")).values_list("nome", "sexo"))


def test_thor_e_macho_e_mel_e_femea(db, relogio, liberado):
    """E3.x7 — para a tela falar "o Thor" / "a Mel"."""
    _rodar()

    assert _sexos() == {"Thor": Sexo.MACHO, "Mel": Sexo.FEMEA}


def test_rodar_de_novo_completa_o_sexo_que_faltava_mas_nao_sobrescreve_o_declarado(db, relogio, liberado):
    """Um banco de demonstração antigo tem Thor e Mel sem sexo: rodar completa. Mas
    sexo que alguém declarou não é tocado — o mesmo "o que o dono mexeu fica"."""
    _rodar()
    Pet.objects.filter(nome="Thor").update(sexo=None)  # banco antigo: ainda não informado
    Pet.objects.filter(nome="Mel").update(sexo=Sexo.MACHO)  # alguém corrigiu à mão

    _rodar()

    assert _sexos() == {"Thor": Sexo.MACHO, "Mel": Sexo.MACHO}


def test_o_cenario_serve_a_tela_do_movel_lotado(db, relogio, liberado):
    _rodar()
    sao_bernardo = _cidade("São Bernardo do Campo")
    tutor = PerfilCliente.objects.get(user__username="tutor@pethub.test")
    thor, mel = _pet("Thor"), _pet("Mel")
    banho, higienica, unhas = (Servico.objects.get(slug=s) for s in ("banho", "tosa-higienica", "corte-unhas"))

    # O endereço padrão do tutor cai em São Bernardo pela faixa de CEP curada, e
    # os dois pets caem nas células do enunciado: cão PEQUENO/LONGO e MEDIO/DUPLO.
    assert tutor.enderecos.get(padrao=True).regiao == sao_bernardo
    assert (thor.porte, thor.pelagem) == ("PEQUENO", "LONGO")
    assert (mel.porte, mel.pelagem) == ("MEDIO", "DUPLO")
    assert thor.observacoes_permanentes

    # Thor com os três serviços no Banho na Porta: o corte de unhas vem incluso
    # no banho (R$ 60 + R$ 30, e não R$ 110). A parada das 9h de amanhã está
    # lotada — a próxima vaga é a das 14h, não a primeira do dia.
    # A lista é o conjunto inteiro: o Tosa Itinerante não oferece higiênica nem
    # unhas, e é cortado; os outros quatro de São Bernardo oferecem tudo.
    com_tres = {r.fornecedor.nome: r for r in buscar_fornecedores(sao_bernardo, thor, [banho, higienica, unhas])}
    assert set(com_tres) == {BANHO_NA_PORTA, FAMILIA_VAN, FROTA_SBC, AMIGO_FIEL}
    movel_com_van = com_tres[BANHO_NA_PORTA]
    assert movel_com_van.preco_centavos == 9000
    amanha = HOJE + datetime.timedelta(days=1)
    assert movel_com_van.proxima_vaga.inicio == instante_local(amanha, datetime.time(14))
    lotada = ParadaMovel.objects.get(fornecedor=movel_com_van.fornecedor, data=amanha, horario_inicio=datetime.time(9))
    assert lotada.agendamentos.exists()

    # Mel: unhas cobrada (R$ 75 + R$ 37,50 + R$ 25) e a duração composta (115
    # min → 120) cabe na vaga de 120 — a regra B não a tira da lista. Com os três
    # serviços o Tosa continua fora e a Frota e a Família passam dos 120 min da
    # vaga (médio de pelo duplo); sobram o Banho na Porta e o Amigo Fiel (fixo,
    # sem vaga).
    mel_com_tres = {r.fornecedor.nome: r for r in buscar_fornecedores(sao_bernardo, mel, [banho, higienica, unhas])}
    assert set(mel_com_tres) == {BANHO_NA_PORTA, AMIGO_FIEL}
    assert mel_com_tres[BANHO_NA_PORTA].preco_centavos == 13750
    # O controle positivo: só o banho, e o Tosa Itinerante aparece para a Mel — o
    # que a tirava da lista acima era o serviço que ele não oferece, não a Mel.
    mel_so_banho = _nomes(buscar_fornecedores(sao_bernardo, mel, [banho]))
    assert mel_so_banho == {BANHO_NA_PORTA, TOSA_ITINERANTE, FROTA_SBC, FAMILIA_VAN, AMIGO_FIEL}

    # O Tosa Itinerante cobre a cidade e não abriu nenhuma vaga: aparece na lista,
    # sem próxima vaga ("sem vaga aberta ainda"), e com preço próprio — comparado
    # com o Banho na Porta no MESMO carrinho (só o banho).
    so_banho = {r.fornecedor.nome: r for r in buscar_fornecedores(sao_bernardo, thor, [banho])}
    assert set(so_banho) == {BANHO_NA_PORTA, TOSA_ITINERANTE, FROTA_SBC, FAMILIA_VAN, AMIGO_FIEL}
    assert so_banho[TOSA_ITINERANTE].proxima_vaga is None
    assert so_banho[TOSA_ITINERANTE].preco_centavos != so_banho[BANHO_NA_PORTA].preco_centavos


def test_a_frota_cobre_sa_sem_nenhuma_vaga_la(db, relogio, liberado):
    _rodar()

    resultados = {r.fornecedor.nome: r for r in buscar_fornecedores(_cidade("Santo André"), _pet("Thor"), [_banho()])}

    assert resultados[FROTA_SBC].proxima_vaga is None
    assert resultados[BANHO_SOLO].proxima_vaga is not None
    assert resultados[PATINHAS_SA].proxima_vaga is None  # o fixo não traz horário na busca (G45)


def test_gato_em_sa_nao_acha_as_patinhas_nem_o_banho_e_cia(db, relogio, liberado):
    _rodar()

    nomes = _nomes(buscar_fornecedores(_cidade("Santo André"), _pet("Mingau"), [_banho()]))

    # A Vizinhança (móvel) e o Pertinho (fixo) atendem gato.
    assert nomes == {FROTA_SBC, BANHO_SOLO, VIZINHANCA, PERTINHO}


def test_gigante_em_scs_nao_acha_ninguem_e_em_sbc_so_o_amigo_fiel(db, relogio, liberado):
    _rodar()
    beethoven = _pet("Beethoven")

    assert buscar_fornecedores(_cidade("São Caetano do Sul"), beethoven, [_banho()]) == []
    # Os móveis de SBC têm célula de gigante, mas o banho dele passa dos 120 min da vaga.
    assert _nomes(buscar_fornecedores(_cidade("São Bernardo do Campo"), beethoven, [_banho()])) == {AMIGO_FIEL}


def test_scs_a_unidade_sem_catalogo_nao_aparece_nem_sem_pet(db, relogio, liberado):
    """§17.11.19 A6 (T-069): aprovado SEM catálogo não aparece — sem pet também.
    A Patinhas — SCS tem a matriz vazia de propósito, para provar isso."""
    _rodar()

    sem_pet = _nomes(buscar_fornecedores(_cidade("São Caetano do Sul")))
    com_pet = _nomes(buscar_fornecedores(_cidade("São Caetano do Sul"), _pet("Thor"), [_banho()]))

    assert sem_pet == {FROTA_SCS, FAMILIA_LOJA, VIZINHANCA}
    assert com_pet == {FROTA_SCS, FAMILIA_LOJA, VIZINHANCA}


def _endereco_do_tutor(apelido):
    return Endereco.objects.get(cliente__user__username="tutor@pethub.test", apelido=apelido)


def test_a_vizinhanca_declara_tres_bairros_em_sa_e_sao_caetano_inteira(db, relogio, liberado):
    _rodar()
    vizinhanca = _fornecedor(VIZINHANCA)

    area = set(
        vizinhanca.atendimentos_regiao.filter(tipo=AtendimentoRegiao.Tipo.ATENDIMENTO_MOVEL).values_list(
            "regiao__nome", "regiao__tipo"
        )
    )

    assert area == {
        ("Vila Bastos", Regiao.Tipo.BAIRRO),
        ("Vila Assunção", Regiao.Tipo.BAIRRO),
        ("Campestre", Regiao.Tipo.BAIRRO),
        ("São Caetano do Sul", Regiao.Tipo.CIDADE),
    }
    # A vaga continua por cidade: só em Santo André.
    assert set(ParadaMovel.objects.filter(fornecedor=vizinhanca).values_list("regiao__nome", flat=True)) == {
        "Santo André"
    }


def test_os_dois_enderecos_do_tutor_com_bairro_escolhido(db, relogio, liberado):
    _rodar()

    for apelido, bairro in [("Apê Vila Bastos", "Vila Bastos"), ("Sítio Utinga", "Utinga")]:
        endereco = _endereco_do_tutor(apelido)
        assert (endereco.regiao.tipo, endereco.regiao.nome) == (Regiao.Tipo.BAIRRO, bairro)
        assert endereco.regiao.pai == _cidade("Santo André")
        assert endereco.bairro_escolhido_pelo_tutor


def test_a_vizinhanca_atende_vila_bastos_e_nao_utinga_nem_o_endereco_so_com_a_cidade(db, relogio, liberado):
    """O que a tela mostra: com endereço, o móvel por bairro entra só se cobre o
    bairro; sem endereço (visitante só com a cidade), entra com "atende alguns
    bairros". O Banho Solo, que declara Santo André inteira, é o controle."""
    _rodar()
    santo_andre = _cidade("Santo André")
    thor, banho = _pet("Thor"), [_banho()]

    def busca(regiao_do_endereco):
        return {
            r.fornecedor.nome: r
            for r in buscar_fornecedores(santo_andre, thor, banho, regiao_do_endereco=regiao_do_endereco)
        }

    vila_bastos = busca(_endereco_do_tutor("Apê Vila Bastos").regiao)
    utinga = busca(_endereco_do_tutor("Sítio Utinga").regiao)
    so_a_cidade = busca(santo_andre)
    visitante = busca(None)

    assert vila_bastos[VIZINHANCA].proxima_vaga is not None  # a vaga é da cidade, o bairro só filtra
    assert VIZINHANCA not in utinga
    assert VIZINHANCA not in so_a_cidade  # "Meu bairro não está na lista": só quem declarou a cidade inteira
    assert visitante[VIZINHANCA].atende_alguns_bairros
    assert {BANHO_SOLO} <= set(vila_bastos) & set(utinga) & set(so_a_cidade)
    assert not visitante[BANHO_SOLO].atende_alguns_bairros

    # Em São Caetano ela declarou a cidade inteira: um bairro de lá também é coberto.
    sao_caetano = _cidade("São Caetano do Sul")
    centro_scs = Regiao.objects.get(pai=sao_caetano, tipo=Regiao.Tipo.BAIRRO, nome="Centro")
    em_scs = _nomes(buscar_fornecedores(sao_caetano, regiao_do_endereco=centro_scs))
    assert VIZINHANCA in em_scs


def test_o_pertinho_leva_de_taxi_dog_so_em_dois_bairros(db, relogio, liberado):
    """O Pertinho oferece taxi dog, mas só cobre Vila Bastos e Campestre; o Banho &
    Cia, que cobre todos os bairros de Santo André, é o controle."""
    _rodar()
    santo_andre = _cidade("Santo André")

    area = set(
        _fornecedor(PERTINHO)
        .atendimentos_regiao.filter(tipo=AtendimentoRegiao.Tipo.TAXI_DOG)
        .values_list("regiao__nome", flat=True)
    )
    assert area == {"Vila Bastos", "Campestre"}

    def busca(regiao_do_endereco):
        return {
            r.fornecedor.nome: r
            for r in buscar_fornecedores(santo_andre, _pet("Thor"), [_banho()], regiao_do_endereco=regiao_do_endereco)
        }

    vila_bastos = busca(_endereco_do_tutor("Apê Vila Bastos").regiao)
    utinga = busca(_endereco_do_tutor("Sítio Utinga").regiao)

    assert vila_bastos[PERTINHO].oferece_taxi_dog and vila_bastos[PERTINHO].taxi_dog_cobre_o_bairro
    assert utinga[PERTINHO].oferece_taxi_dog and utinga[PERTINHO].taxi_dog_cobre_o_bairro is False
    assert utinga[BANHO_E_CIA].taxi_dog_cobre_o_bairro


def test_o_banho_solo_atende_o_thor_e_recusa_a_mel_pela_regra_b(db, relogio, liberado):
    _rodar()
    santo_andre = _cidade("Santo André")

    assert BANHO_SOLO in _nomes(buscar_fornecedores(santo_andre, _pet("Thor"), [_banho()]))
    assert BANHO_SOLO not in _nomes(buscar_fornecedores(santo_andre, _pet("Mel"), [_banho()]))


def test_pet_idoso_e_agressivo_dependem_da_politica_de_cada_fornecedor(db, relogio, liberado):
    _rodar()
    sbc, santo_andre = _cidade("São Bernardo do Campo"), _cidade("Santo André")

    # Tobias é IDOSO: a Frota atende (+15 min); o Banho Solo não declarou, e ausência é recusa.
    idoso = _nomes(buscar_fornecedores(santo_andre, _pet("Tobias"), [_banho()]))
    assert FROTA_SBC in idoso
    assert BANHO_SOLO not in idoso
    # Rex é agressivo: a Frota recusa explicitamente; o Amigo Fiel atende com +30.
    agressivo = _nomes(buscar_fornecedores(sbc, _pet("Rex"), [_banho()]))
    assert AMIGO_FIEL in agressivo
    assert FROTA_SBC not in agressivo


# ─── O cenário do teste do MVP: `--teste` (T-004, 16/11/2026) ───
#
# O teste não oficial (architecture.md §6, 15/11): Studio Pet Móvel + um Pet
# Shop fixo inventado + tutores fictícios em volume. Flag própria: o cenário de
# dev continua o mesmo sem ela, e o ambiente de demonstração roda só o do teste.

STUDIO = "Studio Pet Móvel"
BOM_PELO = "Pet Shop Bom Pelo (demo)"
SERVICOS_DO_STUDIO = {
    "banho",
    "tosa-higienica",
    "tosa-maquina",
    "tosa-tesoura",
    "trimming",
    "stripping",
    "corte-unhas",
    "limpeza-ouvido",
}
LOGINS_DO_TESTE_POR_PERFIL = {
    "dono.studio": "DONO",
    "op.studio": "OPERADOR",
    "dono.bompelo": "DONO",
    "op.bompelo": "OPERADOR",
    "mot.bompelo": "OPERADOR",
}


def _tutores_do_teste():
    return PerfilCliente.objects.filter(user__username__startswith="tutor.")


# O portão do `--teste` está nos testes de "O portão", parametrizados (T-005).


@pytest.mark.parametrize("outra", ["fixo", "movel"])
def test_teste_nao_se_mistura_com_as_flags_do_cenario_de_dev(db, relogio, liberado, outra):
    with pytest.raises(CommandError, match="--teste"):
        _rodar(teste=True, **{outra: True})

    assert Fornecedor.objects.count() == 0


def test_teste_cria_so_o_cenario_do_teste(db, relogio, liberado):
    _rodar(teste=True)

    assert _fornecedores_criados() == {STUDIO, BOM_PELO}
    usuarios = set(get_user_model().objects.values_list("username", flat=True))
    assert "tutor@pethub.test" not in usuarios
    assert "ocupante@pethub.test" not in usuarios
    assert "admin@pethub.test" in usuarios


def test_sem_flag_o_cenario_de_dev_nao_ganha_o_do_teste(db, relogio, liberado):
    """O controle do teste acima: sem `--teste`, nada do Studio."""
    _rodar()

    assert not Fornecedor.objects.filter(nome__in=[STUDIO, BOM_PELO]).exists()
    assert not _tutores_do_teste().exists()


def test_teste_rodar_duas_vezes_nao_duplica(db, relogio, liberado):
    _rodar(teste=True)
    primeira = _contagens()

    _rodar(teste=True)

    assert _contagens() == primeira


def test_teste_no_dia_seguinte_so_completa_a_janela(db, relogio, liberado):
    """Quarta 16/09 → quinta 17/09: a janela ganha a quinta 24/09 (9 paradas do
    Studio) e as reservas dela; nenhuma reserva de um dia que já estava na
    janela é refeita."""
    _rodar(teste=True)
    antes = _contagens()
    reservas_antes = set(Reserva.objects.values_list("id", flat=True))

    relogio.momento += datetime.timedelta(days=1)
    _rodar(teste=True)
    depois = _contagens()

    assert depois["ParadaMovel"] == antes["ParadaMovel"] + 9
    novas = Reserva.objects.exclude(id__in=reservas_antes)
    novo_dia = HOJE + datetime.timedelta(days=8)
    assert novas.exists()
    for agendamento in Agendamento.objects.filter(reserva__in=novas):
        assert agendamento.inicio.astimezone(fuso_parede()).date() == novo_dia
    tempo = ("ParadaMovel", "Reserva", "Agendamento")
    assert {k: v for k, v in depois.items() if k not in tempo} == {k: v for k, v in antes.items() if k not in tempo}


def test_teste_e_sem_flag_no_mesmo_banco_convivem(db, relogio, liberado):
    """Um banco de dev com os dois cenários: rodar um depois do outro não quebra
    a autoverificação, e a senha da execução vale para os logins dos dois."""
    _rodar()
    saida = _rodar(teste=True)
    senha = _senha(saida)

    assert authenticate(username="tutor@pethub.test", password=senha) is not None
    assert authenticate(username="dono.studio@pethub.test", password=senha) is not None


# ─── O Studio ───


def test_o_studio_tem_3_vans_vaga_de_60_e_cobre_as_tres_cidades(db, relogio, liberado):
    _rodar(teste=True)
    studio = _fornecedor(STUDIO)

    assert studio.tipo == Fornecedor.Tipo.MOVEL
    assert studio.vans.count() == 3
    assert studio.duracao_vaga_minutos == 60
    cidades = set(
        AtendimentoRegiao.objects.filter(fornecedor=studio, tipo=AtendimentoRegiao.Tipo.ATENDIMENTO_MOVEL).values_list(
            "regiao__nome", flat=True
        )
    )
    assert cidades == {"São Bernardo do Campo", "Santo André", "São Caetano do Sul"}


def test_o_studio_so_abre_vaga_em_santo_andre_seg_a_sex_8_17_e_sab_8_15(db, relogio, liberado):
    _rodar(teste=True)
    paradas = ParadaMovel.objects.filter(fornecedor=_fornecedor(STUDIO))

    assert set(paradas.values_list("regiao__nome", flat=True)) == {"Santo André"}
    assert set(paradas.values_list("vagas", flat=True)) == {3}
    por_dia = {}
    for parada in paradas:
        por_dia.setdefault(parada.data, []).append(parada.horario_inicio.hour)
    for dia, horas in por_dia.items():
        assert dia.weekday() != 6, "domingo sem vaga"
        # Vaga de 60 min: a última começa uma hora antes de fechar.
        esperado = list(range(8, 15)) if dia.weekday() == 5 else list(range(8, 17))
        assert sorted(horas) == esperado, dia
    # Os 7 dias da janela: 5 dias úteis, 1 sábado e o domingo vazio.
    assert sorted(len(h) for h in por_dia.values()) == [7, 9, 9, 9, 9, 9]


def test_o_studio_oferece_exatamente_os_8_servicos(db, relogio, liberado):
    _rodar(teste=True)

    slugs = set(ItemCatalogo.objects.filter(fornecedor=_fornecedor(STUDIO)).values_list("servico__slug", flat=True))

    assert slugs == SERVICOS_DO_STUDIO


@pytest.mark.parametrize("opcoes", [{}, {"teste": True}])
def test_todo_movel_tem_deslocamento_medio(db, relogio, liberado, opcoes):
    _rodar(**opcoes)

    moveis = Fornecedor.objects.filter(tipo=Fornecedor.Tipo.MOVEL)
    assert moveis.exists()
    assert list(moveis.filter(deslocamento_medio_minutos__isnull=True).values_list("nome", flat=True)) == []


def test_movel_que_ja_existia_sem_deslocamento_e_completado_e_o_declarado_nao_muda(db, relogio, liberado):
    """Banco de dev de antes da T-004: o móvel sem o campo ganha o valor; o que
    o dono declarou fica como está — o mesmo princípio do `sexo` do pet."""
    _rodar()
    Fornecedor.objects.filter(nome=BANHO_NA_PORTA).update(deslocamento_medio_minutos=None)
    Fornecedor.objects.filter(nome=FROTA_SBC).update(deslocamento_medio_minutos=35)

    _rodar()

    assert _fornecedor(BANHO_NA_PORTA).deslocamento_medio_minutos is not None
    assert _fornecedor(FROTA_SBC).deslocamento_medio_minutos == 35


def test_teste_num_banco_de_dev_antigo_completa_o_deslocamento_dos_outros_moveis(db, relogio, liberado):
    """O caso que apareceu ao rodar no banco de dev: o cenário de dev já estava
    lá, de antes da T-004, com os móveis sem o campo. `--teste` não recria
    aqueles fornecedores, mas o banco inteiro tem de sair com o deslocamento."""
    _rodar()
    Fornecedor.objects.filter(tipo=Fornecedor.Tipo.MOVEL).exclude(nome=FROTA_SBC).update(
        deslocamento_medio_minutos=None
    )
    Fornecedor.objects.filter(nome=FROTA_SBC).update(deslocamento_medio_minutos=35)

    _rodar(teste=True)

    assert not Fornecedor.objects.filter(tipo=Fornecedor.Tipo.MOVEL, deslocamento_medio_minutos__isnull=True).exists()
    assert _fornecedor(FROTA_SBC).deslocamento_medio_minutos == 35


# ─── O Pet Shop fixo ───


def test_o_pet_shop_fixo_tem_taxi_dog_completo_em_santo_andre(db, relogio, liberado):
    _rodar(teste=True)
    loja = _fornecedor(BOM_PELO)

    assert loja.tipo == Fornecedor.Tipo.FIXO
    assert loja.endereco_regiao == _cidade("Santo André")
    assert loja.veiculos.count() == 1
    # G134: o Valdir só dirige; o Paulo atende e dirige — e continua o 2º por cadastro.
    assert loja.profissionais.filter(dirige=True).count() == 2
    assert loja.profissionais.filter(atende=True).count() == 3
    assert list(loja.profissionais.filter(atende=True, dirige=True).values_list("nome", flat=True)) == ["Paulo"]
    assert list(loja.profissionais.filter(atende=True).order_by("id").values_list("nome", flat=True)) == [
        "Renata",
        "Paulo",
        "Sônia",
    ]
    assert loja.deslocamento_medio_minutos
    assert loja.teto_tempo_fora_minutos
    assert set(loja.atendimentos_regiao.values_list("regiao_id", "tipo")) == _taxi_dog_em_todos_os_bairros(
        "Santo André"
    )
    assert (loja.taxi_dog_modo, loja.taxi_dog_preco_centavos) == (Fornecedor.TaxiDogModo.INCLUSO, None)
    # Seg a sáb; domingo fechado.
    assert set(RegraDisponibilidade.objects.filter(fornecedor=loja).values_list("dia_semana", flat=True)) == set(
        range(6)
    )


# ─── Tutores, pets e reservas ───


def test_ha_tutores_e_pets_em_volume_todos_com_endereco_em_santo_andre(db, relogio, liberado):
    _rodar(teste=True)
    santo_andre = _cidade("Santo André")
    tutores = _tutores_do_teste()

    assert tutores.count() >= 10
    assert Pet.objects.filter(cliente__in=tutores).count() >= 20
    for tutor in tutores:
        assert tutor.enderecos.filter(regiao=santo_andre).exists(), tutor.user.username
    especies = set(Pet.objects.filter(cliente__in=tutores).values_list("especie", flat=True))
    assert especies == {"CAO", "GATO"}
    assert Pet.objects.filter(cliente__in=tutores, agressivo=True).exists()
    assert any(pet_e_idoso(p, HOJE) for p in Pet.objects.filter(cliente__in=tutores))


def test_as_reservas_espalham_pelos_proximos_dias_nos_dois_fornecedores(db, relogio, liberado):
    _rodar(teste=True)

    for nome in (STUDIO, BOM_PELO):
        dias = {
            a.inicio.astimezone(fuso_parede()).date()
            for a in Agendamento.objects.filter(reserva__fornecedor__nome=nome)
        }
        assert len(dias) >= 4, nome
        assert all(HOJE < dia <= HOJE + datetime.timedelta(days=7) for dia in dias), nome
    # Feitas pelos próprios tutores do teste, e ainda sem o "Recebi o Pix" (T-017).
    assert set(Reserva.objects.values_list("cliente__user__username", flat=True)) <= set(
        _tutores_do_teste().values_list("user__username", flat=True)
    )
    assert set(Agendamento.objects.values_list("status", flat=True)) == {"AGUARDANDO_PAGAMENTO"}


def test_toda_reserva_do_studio_e_em_santo_andre(db, relogio, liberado):
    _rodar(teste=True)
    santo_andre = _cidade("Santo André")

    reservas = Reserva.objects.filter(fornecedor__nome=STUDIO)
    assert reservas.exists()
    for reserva in reservas:
        assert reserva.endereco_regiao == santo_andre  # o snapshot (§3.6.10)
    for agendamento in Agendamento.objects.filter(reserva__in=reservas):
        assert agendamento.parada_movel.regiao == santo_andre


def test_ha_reserva_com_dois_pets_nos_dois_fornecedores_e_uma_parada_lotada(db, relogio, liberado):
    _rodar(teste=True)

    for nome in (STUDIO, BOM_PELO):
        com_dois = [r for r in Reserva.objects.filter(fornecedor__nome=nome) if r.agendamentos.count() == 2]
        assert com_dois, nome
    lotadas = [
        p
        for p in ParadaMovel.objects.filter(fornecedor=_fornecedor(STUDIO))
        if p.agendamentos.filter(status__in=["AGUARDANDO_PAGAMENTO", "AGENDADO"]).count() == p.vagas
    ]
    assert lotadas


def test_teste_nenhum_pet_tem_agendamentos_sobrepostos(db, relogio, liberado):
    _rodar(teste=True)
    assert _sobreposicoes() == []

    relogio.momento += datetime.timedelta(days=1)
    _rodar(teste=True)
    assert _sobreposicoes() == []


def _pet_do_teste(nome):
    return Pet.objects.get(cliente__in=_tutores_do_teste(), nome=nome)


def test_o_banho_cabe_na_vaga_de_60_e_banho_com_tosa_do_porte_medio_para_cima_nao(db, relogio, liberado):
    """A vaga de 60 min do Studio (decisão de 16/11): o banho cabe em qualquer
    porte, inclusive o gigante; banho + tosa na tesoura cabe no pequeno de pelo
    longo e passa da vaga no médio de pelo longo — a regra B tira o Studio da
    lista. O banho sozinho, no mesmo pet, é o controle."""
    _rodar(teste=True)
    santo_andre = _cidade("Santo André")
    tesoura = Servico.objects.get(slug="tosa-tesoura")
    pequeno, medio, gigante = _pet_do_teste("Theo"), _pet_do_teste("Lola"), _pet_do_teste("Duque")
    assert (pequeno.porte, pequeno.pelagem) == (Porte.PEQUENO, "LONGO")
    assert (medio.porte, medio.pelagem) == (Porte.MEDIO, "LONGO")
    assert gigante.porte == Porte.GIGANTE

    for pet in (pequeno, medio, gigante):
        resultado = {r.fornecedor.nome: r for r in buscar_fornecedores(santo_andre, pet, [_banho()])}
        assert STUDIO in resultado, pet.nome
        assert resultado[STUDIO].proxima_vaga is not None, pet.nome

    assert STUDIO in _nomes(buscar_fornecedores(santo_andre, pequeno, [_banho(), tesoura]))
    assert STUDIO not in _nomes(buscar_fornecedores(santo_andre, medio, [_banho(), tesoura]))


# ─── Logins ───


def test_cada_login_do_teste_abre_a_tela_do_perfil_dele(db, relogio, liberado, client):
    senha = _senha(_rodar(teste=True))

    logins = [*LOGINS_DO_TESTE_POR_PERFIL, *(t.user.username.split("@")[0] for t in _tutores_do_teste())]
    for login in logins:
        assert client.login(username=f"{login}@pethub.test", password=senha), login
        resposta = client.get(reverse("inicio"))
        esperado = reverse("busca") if login.startswith("tutor.") else reverse("agenda_do_dia")
        assert resposta.status_code == 302, login
        assert resposta.url == esperado, login
        client.logout()


def test_os_logins_da_equipe_sao_membros_e_profissional_nao_tem_login(db, relogio, liberado):
    _rodar(teste=True)

    for login, papel in LOGINS_DO_TESTE_POR_PERFIL.items():
        membro = _membro(login)
        assert membro.papel == papel, login
        if papel == "OPERADOR":
            # O operador é da unidade dele, não da empresa inteira.
            esperado = STUDIO if login.endswith(".studio") else BOM_PELO
            assert membro.fornecedor.nome == esperado, login
    assert not Profissional.objects.filter(user__isnull=False).exists()


# ─── T-007: o Pet Shop do seed agenda pela tela ───


def test_o_pet_shop_do_seed_chega_ao_confirmar_com_horario_escolhido(db, relogio, liberado, client):
    """O fixo do seed (Amigo Fiel) vai do carrinho ao `confirmar` pela tela de
    horário, com o tutor do seed — o caminho que o `MENSAGEM_FIXO` fechava."""
    _rodar()
    loja = _fornecedor(AMIGO_FIEL)
    pet = _pet("Thor")
    client.force_login(pet.cliente.user)
    base = f"/fornecedores/{loja.uuid}"
    client.post(f"{base}/carrinho/pets/", {"pet": pet.uuid})
    client.post(f"{base}/carrinho/pets/{pet.uuid}/", {"servico": [_banho().pk]})

    html = client.get(f"{base}/horario/", follow=True).content.decode()
    inicio = re.search(r'name="inicio" value="([^"]+)"', html)
    assert inicio is not None, "o Pet Shop do seed não mostrou horário"
    resposta = client.post(f"{base}/horario/", {"inicio": inicio.group(1), "arranjo": "so", "pet": [pet.uuid]})
    assert resposta.status_code == 302

    confirmar = client.get(f"{base}/confirmar/")
    assert confirmar.status_code == 200
    assert "Rua Jurubatuba, 800" in confirmar.content.decode()


# ─── Bairro pelo ViaCEP (T-009) ───


@pytest.mark.django_db
def test_com_o_viacep_dando_bairro_o_cenario_inteiro_sobe_e_os_enderecos_ficam_nos_bairros(
    relogio, liberado, monkeypatch
):
    """Fora do pytest o seed vai ao ViaCEP de verdade, e o endereço ganha o bairro
    (§3.8.1, revisão de 24/11). O cenário não pode supor que `Endereco.regiao` é a
    cidade: o falso daqui responde "Centro" — que existe nas três cidades — na
    cidade da faixa de cada CEP."""
    from regioes import cep
    from regioes.services import resolver_regiao_por_cep
    from regioes.viacep import DadosCep

    def viacep_com_centro(cep):
        cidade = resolver_regiao_por_cep(cep)
        return DadosCep(cep=cep, logradouro="Rua X", bairro="Centro", cidade=cidade.nome, uf="SP")

    monkeypatch.setattr(cep, "consultar_cep", viacep_com_centro)

    _rodar()

    # Os dois com o bairro escolhido na lista não vão ao ViaCEP: ficam no bairro deles.
    enderecos = Endereco.objects.select_related("regiao").exclude(bairro_escolhido_pelo_tutor=True)
    assert enderecos.count() == 6
    no_piloto = [e for e in enderecos if e.regiao is not None]  # há endereço fora do piloto
    assert no_piloto
    assert {(e.regiao.tipo, e.regiao.nome) for e in no_piloto} == {(Regiao.Tipo.BAIRRO, "Centro")}
    assert Reserva.objects.exists()


# ─── Status do autocadastro (T-069) ───


def test_o_cenario_tem_um_fornecedor_em_cada_status_e_os_demais_aprovados(db, relogio, liberado):
    """09/12/2026, Thábata: fornecedores de teste em cada status sem montar nada no
    Admin; os demais nascem `APROVADO`."""
    _rodar()

    for nome, (tipo, status) in STATUS_DO_AUTOCADASTRO.items():
        fornecedor = _fornecedor(nome)
        assert (fornecedor.tipo, fornecedor.status) == (tipo, status), nome
    outros = Fornecedor.objects.exclude(nome__in=STATUS_DO_AUTOCADASTRO)
    assert outros.exists()
    assert set(outros.values_list("status", flat=True)) == {Fornecedor.Status.APROVADO}


def test_o_recusado_tem_o_motivo_e_o_pausado_o_historico_pelo_admin(db, relogio, liberado):
    _rodar()

    recusa = AcaoAdministrativa.objects.get(fornecedor=_fornecedor("Recusado Banho e Tosa (demo)"))
    assert recusa.acao == AcaoAdministrativa.Acao.RECUSAR
    assert recusa.motivo.strip()
    assert recusa.ator.is_superuser
    acoes = AcaoAdministrativa.objects.filter(fornecedor=_fornecedor("Pausado Pet Móvel (demo)"))
    assert sorted(acoes.values_list("acao", flat=True)) == ["APROVAR", "PAUSAR"]


def test_nenhum_fornecedor_fora_de_aprovado_aparece_na_busca(db, relogio, liberado):
    """O `PAUSADO` cobre São Bernardo e tem catálogo: sem o filtro do status, apareceria."""
    _rodar()

    nomes = _nomes(buscar_fornecedores(_cidade("São Bernardo do Campo")))

    assert nomes  # controle: a busca de São Bernardo traz os aprovados
    assert not nomes & set(STATUS_DO_AUTOCADASTRO)


def test_rodar_de_novo_nao_mexe_no_status_que_a_equipe_mudou(db, relogio, liberado):
    _rodar()
    pausado = _fornecedor("Pausado Pet Móvel (demo)")
    Fornecedor.objects.filter(pk=pausado.pk).update(status=Fornecedor.Status.APROVADO)

    _rodar()

    pausado.refresh_from_db()
    assert pausado.status == Fornecedor.Status.APROVADO
    assert AcaoAdministrativa.objects.filter(fornecedor=pausado).count() == 2


def test_o_teste_do_mvp_nao_ganha_o_cenario_de_status(db, relogio, liberado):
    """Lá o Studio entra pelo autocadastro (T-043)."""
    _rodar(teste=True)

    assert not Fornecedor.objects.filter(nome__in=STATUS_DO_AUTOCADASTRO).exists()
    assert set(Fornecedor.objects.values_list("status", flat=True)) == {Fornecedor.Status.APROVADO}


# ─── O pet que faleceu (T-063) ───


@pytest.mark.parametrize("opcoes, com_reserva", [({}, True), ({"movel": True}, False)])
def test_o_pingo_do_tutor_esta_no_historico(db, relogio, liberado, opcoes, com_reserva):
    """O Pingo nasce no Histórico de Minha conta; onde há Pet Shop, com a reserva que o
    falecimento cancelou pela porta de verdade — origem CLIENTE, motivo PET_FALECEU."""
    from agendamentos.models import AgendamentoEvento, StatusAgendamento
    from agendamentos.services.pet_que_faleceu import MOTIVO_PET_FALECEU

    _rodar(**opcoes)

    pingo = Pet.objects.get(cliente__user__username="tutor@pethub.test", nome="Pingo")
    assert pingo.falecido_em is not None
    agendamentos = list(pingo.agendamentos.all())
    assert [a.status for a in agendamentos] == ([StatusAgendamento.CANCELADO] if com_reserva else [])
    for agendamento in agendamentos:
        evento = AgendamentoEvento.objects.get(agendamento=agendamento, para_status=StatusAgendamento.CANCELADO)
        assert evento.dados["motivo"] == MOTIVO_PET_FALECEU


def test_o_teste_com_o_pai_nao_tem_pet_que_faleceu(db, relogio, liberado):
    _rodar(teste=True)

    assert not Pet.objects.falecidos().exists()


@pytest.mark.parametrize("opcoes", TODAS_AS_OPCOES)
def test_todo_pet_shop_tem_coordenada_e_nenhum_pet_movel(db, relogio, liberado, opcoes):
    """T-038 — a busca mede o km da coordenada do Pet Shop (T-039); a dona a digita
    na aprovação (T-072), e até lá o seed preenche. Pet Móvel não tem (§17.11.19 A9)."""
    _rodar(**opcoes)

    fixos = Fornecedor.objects.filter(tipo=Fornecedor.Tipo.FIXO)
    assert fixos.exists()
    assert not fixos.filter(endereco_latitude__isnull=True).exists()
    assert not Fornecedor.objects.filter(tipo=Fornecedor.Tipo.MOVEL, endereco_latitude__isnull=False).exists()
    # Números diferentes entre as lojas: a distância da busca tem o que ordenar.
    assert fixos.values("endereco_latitude", "endereco_longitude").distinct().count() > 1


def test_o_seed_nao_sobrescreve_a_coordenada_que_ja_existia(db, relogio, liberado):
    _rodar()
    loja = Fornecedor.objects.filter(tipo=Fornecedor.Tipo.FIXO).order_by("id").first()
    Fornecedor.objects.filter(pk=loja.pk).update(
        endereco_latitude=Decimal("-23.500000"), endereco_longitude=Decimal("-46.500000")
    )

    _rodar()

    loja.refresh_from_db()
    assert (loja.endereco_latitude, loja.endereco_longitude) == (Decimal("-23.500000"), Decimal("-46.500000"))


def test_custos_da_plataforma_e_a_permissao_do_admin(db, relogio, liberado):
    """T-074 — o `admin` faz o papel da dona: tem a permissão "ver custos da
    plataforma" (dada à pessoa) e a aba mostra um custo por categoria, com o servidor
    que mudou de valor. Rodar de novo não duplica; o `--teste` só ganha a permissão."""
    from contas.acesso import ve_custos_da_plataforma
    from financeiro.models import CustoPlataforma
    from financeiro.services.custos_plataforma import resumo, valor_no_mes
    from financeiro.services.meses import mes_atual, somar_meses

    _rodar()
    _rodar()
    admin = get_user_model().objects.get(username="admin@pethub.test")
    assert ve_custos_da_plataforma(admin)
    assert sorted(CustoPlataforma.objects.values_list("categoria", flat=True)) == [
        "INFRAESTRUTURA",
        "JURIDICO",
        "MARCA",
        "SERVICOS",
    ]
    render = CustoPlataforma.objects.get(categoria="INFRAESTRUTURA")
    atual = mes_atual()
    assert [valor_no_mes(render, somar_meses(atual, n)) for n in (-3, -2, -1, 0)] == [3900, 3900, 4200, 4200]
    assert resumo(atual).total_do_mes == 4200 + 10300 + 150000 + 14200


def test_cenario_do_teste_so_ganha_a_permissao_de_custos(db, relogio, liberado):
    from contas.acesso import ve_custos_da_plataforma
    from financeiro.models import CustoPlataforma

    _rodar(teste=True)
    assert ve_custos_da_plataforma(get_user_model().objects.get(username="admin@pethub.test"))
    assert not CustoPlataforma.objects.exists()
