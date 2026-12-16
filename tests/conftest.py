import datetime
import os
from types import SimpleNamespace

import pytest
from django.contrib.auth import get_user_model

from agendamentos.models import ParadaMovel, Reserva
from contas.models import Membro, PerfilCliente
from fornecedores.models import AtendimentoRegiao, Empresa, Fornecedor, Profissional, Van, Veiculo
from pets.models import Raca
from pets.services import criar_pet
from regioes.models import Regiao
from tests.apoio_agenda import AGORA, endereco_em


@pytest.hookimpl(tryfirst=True)
def pytest_collection_modifyitems(items):
    """T-046: todo `django_db(transaction=True)` é `lento` — fica fora do
    pre-commit e roda no CI. Cada um custa ~1,2 s (flush do banco +
    `serialized_rollback`), contra ~0,07 s de um teste comum.

    Marcado aqui, e não no decorator, para que transacional novo já nasça
    lento sem ninguém lembrar. `tryfirst`: a marca tem que existir antes de o
    `-m "not lento"` do hook deselecionar. `tests/test_marcador_lento.py`."""
    for item in items:
        marcador = item.get_closest_marker("django_db")
        if marcador is not None and marcador.kwargs.get("transaction", False):
            item.add_marker(pytest.mark.lento)


@pytest.fixture(autouse=True)
def sem_variaveis_do_rodar_fila(monkeypatch):
    """Dentro de uma sessão do `rodar-fila`, o ambiente traz `RODAR_FILA_ALVO` e
    `RODAR_FILA_RESULTADO` — e o portão do merge lê o alvo. Nenhum teste herda: quem
    precisa da variável põe a sua. `tests/test_isolamento_rodar_fila.py`."""
    for nome in [k for k in os.environ if k.startswith("RODAR_FILA_")]:
        monkeypatch.delenv(nome)


@pytest.fixture(autouse=True)
def _worker_desligado(settings):
    """`PETHUB_WORKER_ATIVO` ligada no `.env` de quem roda o worker local (T-021)
    deixaria todo `/health/` da suíte em 503. Nenhum teste herda: quem testa o
    sinal de vida liga a sua (`tests/test_worker.py`)."""
    settings.PETHUB_WORKER_ATIVO = False


@pytest.fixture
def aceite_de_verdade():
    """Pede as travas do aceite (T-079) de verdade — os testes de
    `tests/test_documentos_legais.py` e quem mais provar o aceite."""


@pytest.fixture(autouse=True)
def _documentos_legais_aceitos(request, monkeypatch):
    """T-079: sem o novo aceite, o tutor não reserva e o dono não edita o catálogo. Os
    tutores e donos da suíte nascem sem aceite (são criados direto no ORM), e a trava
    os mandaria todos à tela de aceite. Aqui todos estão em dia — salvo quem pede
    `aceite_de_verdade`, onde a regra roda inteira.

    O patch é no ponto único que as travas, a faixa e o menu perguntam
    (`documentos_legais.pendencias`); o login também pergunta a ele."""
    if "aceite_de_verdade" in request.fixturenames:
        return
    from contas import documentos_legais

    monkeypatch.setattr(documentos_legais, "pendencias", lambda usuario: documentos_legais.SEM_PENDENCIA)


@pytest.fixture(autouse=True)
def _viacep_do_endereco_sem_rede(monkeypatch):
    """Gravar endereço consulta o ViaCEP pelo bairro (§3.8.1, T-009). Nenhum teste
    vai à rede: o falso responde "CEP desconhecido", e o endereço fica na cidade
    da faixa — o comportamento de antes dos bairros. Quem precisa de bairro põe a
    própria resposta (`tests/test_bairros.py`).

    O patch é na ligação de `regioes.cep` — o ponto único de consulta, atrás do
    teto (T-062) —, não em `regioes.viacep`: os testes do cliente do ViaCEP
    continuam exercendo o `consultar_cep` de verdade."""
    monkeypatch.setattr("regioes.cep.consultar_cep", lambda cep: None)


class Relogio:
    """`agora()` congelado e ajustável dentro do teste: `relogio.momento = ...`."""

    def __init__(self, momento):
        self.momento = momento

    def __call__(self):
        return self.momento


@pytest.fixture
def relogio(monkeypatch):
    """Congela `nucleo.tempo.agora()` na FONTE — em `timezone.now`, nunca na
    ligação `agora` que cada módulo importou (§4.3, G42).

    É o único lugar do repositório que nomeia o ponto de patch. Patchar a
    ligação do módulo congela um caminho e deixa o outro solto: o serviço da
    parada lê o relógio por `agora()`, que ele importou, E por `hoje_parede()`,
    que resolve `agora` dentro de `nucleo.tempo` — com o patch por módulo o
    filtro de data de `_pico_de_vagas` ficava no relógio de verdade, verde ou
    vermelho conforme o dia em que a suíte rodasse.

    ⚠️ `nucleo.tempo` faz `from django.utils import timezone`, então o patch
    alcança `django.utils.timezone.now`: o congelamento é global, `auto_now` e
    `auto_now_add` inclusive. É de propósito — um relógio só para o teste
    inteiro."""
    relogio = Relogio(AGORA)
    monkeypatch.setattr("nucleo.tempo.timezone.now", relogio)
    return relogio


@pytest.fixture(autouse=True)
def _hasher_rapido(settings):
    """Só em teste, e hoje é proteção: desde o G41 nenhum teste cria usuário
    com senha — `create_user(username=...)` e, quando precisa de sessão,
    `force_login`. Quando `duas_empresas` criava três usuários com senha, o
    PBKDF2 de produção custava ~2 s de setup por teste — 352 testes em
    ~10 min, também no hook de pre-commit. O que se testa aqui é permissão e
    isolamento (§16.1), nunca a força do hash; produção continua com o
    padrão do Django."""
    settings.PASSWORD_HASHERS = ["django.contrib.auth.hashers.MD5PasswordHasher"]


@pytest.fixture(autouse=True)
def _sem_redirect_https(settings):
    """Só em teste: com `DEBUG=False` (CI, e qualquer ambiente sem
    `DJANGO_DEBUG=True`) o §16.6 liga `SECURE_SSL_REDIRECT`, e o Django
    `test client` fala HTTP puro — nunca HTTPS. Toda `client.get(...)` levaria
    301 antes de chegar na view, o que não testaria a view, só o redirect.

    O redirect é de INFRAESTRUTURA (o proxy do Render entrega HTTPS ao
    navegador e HTTP ao Django, via `SECURE_PROXY_SSL_HEADER`), não algo
    que o Django precise reforçar de novo em cima. `test_settings.py`
    é quem garante que a config de produção continua ligada — aqui só se
    desliga o efeito dela sobre o test client."""
    settings.SECURE_SSL_REDIRECT = False


@pytest.fixture
def duas_empresas(db):
    """Duas empresas de mentira, cada uma com um fornecedor fixo e um móvel,
    para provar o isolamento do §16.1 — "com n=1 no piloto isso não é
    testável na prática" — este é o teste escrito antes de existir o
    segundo fornecedor de verdade."""
    Usuario = get_user_model()
    regiao = Regiao.objects.create(nome="Cidade Teste", uf="SP", tipo=Regiao.Tipo.CIDADE)

    def criar_fornecedor(empresa, tipo, nome):
        return Fornecedor.objects.create(
            status=Fornecedor.Status.APROVADO,
            empresa=empresa,
            nome=nome,
            tipo=tipo,
            endereco_cep="09000000",
            endereco_logradouro="Rua Teste",
            endereco_numero="1",
            # Obrigatória no MOVEL (3.5.5.9): é o que dá o teto de vagas. 60 min
            # = duas grades, para a adjacência '[)' ser testável em hora cheia.
            duracao_vaga_minutos=60 if tipo == Fornecedor.Tipo.MOVEL else None,
        )

    # A chave Pix é o que o checkout mostra (T-013): sem ela o confirmar recusa.
    empresa_a = Empresa.objects.create(
        razao_social="Empresa A Banho e Tosa Ltda", cnpj="11111111000111", chave_pix="11.111.111/0001-11"
    )
    empresa_b = Empresa.objects.create(
        razao_social="Empresa B Ltda", cnpj="22222222000122", chave_pix="pix@empresa-b.test"
    )

    fornecedor_a_fixo = criar_fornecedor(empresa_a, Fornecedor.Tipo.FIXO, "A Fixo")
    fornecedor_a_movel = criar_fornecedor(empresa_a, Fornecedor.Tipo.MOVEL, "A Móvel")
    fornecedor_b_fixo = criar_fornecedor(empresa_b, Fornecedor.Tipo.FIXO, "B Fixo")
    fornecedor_b_movel = criar_fornecedor(empresa_b, Fornecedor.Tipo.MOVEL, "B Móvel")

    van_a = Van.objects.create(fornecedor=fornecedor_a_movel, apelido="Van A", placa="AAA0A00")
    van_b = Van.objects.create(fornecedor=fornecedor_b_movel, apelido="Van B", placa="BBB0B00")

    veiculo_a = Veiculo.objects.create(
        fornecedor=fornecedor_a_fixo, apelido="Fusca A", placa="AAA1A11", capacidade_pets=2
    )
    veiculo_b = Veiculo.objects.create(
        fornecedor=fornecedor_b_fixo, apelido="Fusca B", placa="BBB1B11", capacidade_pets=2
    )

    profissional_a = Profissional.objects.create(
        fornecedor=fornecedor_a_fixo, nome="Amanda", atende=True
    )
    profissional_b = Profissional.objects.create(
        fornecedor=fornecedor_b_fixo, nome="Beto", atende=True
    )

    atendimento_a = AtendimentoRegiao.objects.create(
        fornecedor=fornecedor_a_movel, regiao=regiao, tipo=AtendimentoRegiao.Tipo.ATENDIMENTO_MOVEL
    )
    atendimento_b = AtendimentoRegiao.objects.create(
        fornecedor=fornecedor_b_movel, regiao=regiao, tipo=AtendimentoRegiao.Tipo.ATENDIMENTO_MOVEL
    )

    user_dono_a = Usuario.objects.create_user(username="dono_a")
    user_operador_a_fixo = Usuario.objects.create_user(username="operador_a_fixo")
    user_dono_b = Usuario.objects.create_user(username="dono_b")

    membro_dono_a = Membro.objects.create(user=user_dono_a, empresa=empresa_a, papel=Membro.Papel.DONO)
    membro_operador_a_fixo = Membro.objects.create(
        user=user_operador_a_fixo,
        empresa=empresa_a,
        fornecedor=fornecedor_a_fixo,
        papel=Membro.Papel.OPERADOR,
    )
    membro_dono_b = Membro.objects.create(user=user_dono_b, empresa=empresa_b, papel=Membro.Papel.DONO)

    return SimpleNamespace(
        regiao=regiao,
        empresa_a=empresa_a,
        empresa_b=empresa_b,
        fornecedor_a_fixo=fornecedor_a_fixo,
        fornecedor_a_movel=fornecedor_a_movel,
        fornecedor_b_fixo=fornecedor_b_fixo,
        fornecedor_b_movel=fornecedor_b_movel,
        van_a=van_a,
        van_b=van_b,
        veiculo_a=veiculo_a,
        veiculo_b=veiculo_b,
        profissional_a=profissional_a,
        profissional_b=profissional_b,
        atendimento_a=atendimento_a,
        atendimento_b=atendimento_b,
        membro_dono_a=membro_dono_a,
        membro_operador_a_fixo=membro_operador_a_fixo,
        membro_dono_b=membro_dono_b,
    )


@pytest.fixture
def agenda(duas_empresas):
    """Em cima de `duas_empresas`: um tutor com um pet, um segundo profissional
    ATENDE no fixo da empresa A (multi-pet paralelo e remanejo), uma reserva
    em cada fornecedor que os testes usam, e uma parada no móvel da A — desde
    a E2.3 agendamento com van exige parada (CHECK `agendamento_van_com_parada`).
    21/09 11h local = 14h UTC, o `as_(14)` da E2.1. O tutor tem um endereço na
    cidade das paradas — a reserva do móvel exige (§3.6.10, E3.5). Nasceu em
    `test_agendamentos.py` (E2.1); é compartilhada pelos testes da agenda desde
    a E2.2."""
    d = duas_empresas
    Usuario = get_user_model()
    cliente = PerfilCliente.objects.create(
        user=Usuario.objects.create_user(username="tutor"), telefone="11999999999"
    )
    pet = criar_pet(
        cliente=cliente,
        nome="Thor",
        especie="CAO",
        raca=Raca.objects.get(nome="Labrador Retriever", especie="CAO"),
        peso_kg="30.00",
        data_nascimento=datetime.date(2022, 1, 1),
    )
    profissional_a2 = Profissional.objects.create(
        fornecedor=d.fornecedor_a_fixo, nome="Rafael", atende=True
    )
    return SimpleNamespace(
        **vars(d),
        cliente=cliente,
        pet=pet,
        endereco=endereco_em(cliente, d.regiao),
        profissional_a2=profissional_a2,
        parada_a=ParadaMovel.objects.create(
            fornecedor=d.fornecedor_a_movel,
            regiao=d.regiao,
            data=datetime.date(2026, 9, 21),
            horario_inicio=datetime.time(11),
            vagas=1,
        ),
        reserva_a_fixo=Reserva.objects.create(fornecedor=d.fornecedor_a_fixo, cliente=cliente),
        reserva_a_movel=Reserva.objects.create(fornecedor=d.fornecedor_a_movel, cliente=cliente),
        reserva_b_fixo=Reserva.objects.create(fornecedor=d.fornecedor_b_fixo, cliente=cliente),
    )
