"""`seed_demo` (E3.x6) — dados de demonstração para olhar as telas da E3.5 no
navegador. O comando é ferramenta de desenvolvimento: o que se prova aqui é que
ele não roda fora do DEBUG, que rodar de novo não duplica nada, que as senhas
impressas entram de fato, e que o cenário exercita o que só aparece na tela
(§17.1): próxima vaga pulando a parada lotada, "Incluso", móvel sem vaga aberta."""

import datetime
from io import StringIO

import pytest
from django.contrib.auth import authenticate, get_user_model
from django.core.management import CommandError, call_command

from agendamentos.models import Agendamento, ParadaMovel, Reserva
from agendamentos.services.busca import buscar_fornecedores
from catalogo.models import ItemCatalogo, PrecoServico, Servico
from contas.models import Endereco, Membro, PerfilCliente
from fornecedores.models import AtendimentoRegiao, Empresa, Fornecedor, Van
from nucleo.tempo import instante_local
from pets.models import Pet, Sexo
from regioes.models import Regiao
from tests.apoio_agenda import HOJE

# Tudo que o comando cria, e nada mais: a contagem de cada um antes e depois
# de rodar de novo é a prova da idempotência.
MODELOS_SEMEADOS = [
    get_user_model(),
    Empresa,
    Fornecedor,
    Van,
    AtendimentoRegiao,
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


@pytest.fixture
def em_debug(settings):
    settings.DEBUG = True


def _rodar():
    saida = StringIO()
    call_command("seed_demo", stdout=saida)
    return saida.getvalue()


def _senhas(saida):
    """`usuário → senha` a partir da tabela impressa: cada linha com um e-mail
    da demonstração termina em `usuário  senha`."""
    return {
        partes[-2]: partes[-1]
        for partes in (linha.split() for linha in saida.splitlines() if "@pethub.test" in linha)
    }


def _contagens():
    return {modelo.__name__: modelo.objects.count() for modelo in MODELOS_SEMEADOS}


def test_recusa_rodar_com_debug_desligado(db, settings):
    settings.DEBUG = False

    with pytest.raises(CommandError, match="DEBUG"):
        _rodar()

    assert _contagens() == {modelo.__name__: 0 for modelo in MODELOS_SEMEADOS}


def test_com_debug_ligado_cria_o_cenario(db, relogio, em_debug):
    """O controle positivo da recusa acima: o mesmo comando, só com o DEBUG
    ligado, cria — senão o teste anterior passaria com um comando que nunca
    cria nada."""
    _rodar()

    contagens = _contagens()
    assert contagens["Empresa"] == 2
    assert contagens["Fornecedor"] == 2
    assert contagens["Van"] == 3
    assert contagens["Membro"] == 1
    assert contagens["Pet"] == 3  # Thor, Mel e o pet do ocupante da vaga lotada
    assert get_user_model().objects.filter(is_superuser=True).count() == 1


def test_rodar_duas_vezes_nao_duplica(db, relogio, em_debug):
    _rodar()
    primeira = _contagens()

    _rodar()

    assert _contagens() == primeira


def test_rodar_no_dia_seguinte_so_completa_a_janela(db, relogio, em_debug):
    """As paradas de ontem ficam (são histórico); entra só o dia novo no fim da
    janela de 7 dias, e a parada lotada nova ganha a reserva que a lota."""
    _rodar()
    antes = _contagens()

    relogio.momento += datetime.timedelta(days=1)
    _rodar()
    depois = _contagens()

    assert depois["ParadaMovel"] == antes["ParadaMovel"] + 2  # o D+7 novo, e a lotada nova do D+1
    assert depois["Reserva"] == antes["Reserva"] + 1
    assert {k: v for k, v in depois.items() if k not in ("ParadaMovel", "Reserva", "Agendamento")} == {
        k: v for k, v in antes.items() if k not in ("ParadaMovel", "Reserva", "Agendamento")
    }


def _sexos():
    return dict(Pet.objects.filter(nome__in=("Thor", "Mel")).values_list("nome", "sexo"))


def test_thor_e_macho_e_mel_e_femea(db, relogio, em_debug):
    """E3.x7 — para a tela falar "o Thor" / "a Mel"."""
    _rodar()

    assert _sexos() == {"Thor": Sexo.MACHO, "Mel": Sexo.FEMEA}


def test_rodar_de_novo_completa_o_sexo_que_faltava_mas_nao_sobrescreve_o_declarado(db, relogio, em_debug):
    """Um banco de demonstração antigo tem Thor e Mel sem sexo: rodar completa. Mas
    sexo que alguém declarou não é tocado — o mesmo "o que o dono mexeu fica"."""
    _rodar()
    Pet.objects.filter(nome="Thor").update(sexo=None)  # banco antigo: ainda não informado
    Pet.objects.filter(nome="Mel").update(sexo=Sexo.MACHO)  # alguém corrigiu à mão

    _rodar()

    assert _sexos() == {"Thor": Sexo.MACHO, "Mel": Sexo.MACHO}


def test_as_senhas_impressas_entram_e_mudam_a_cada_execucao(db, relogio, em_debug):
    primeira = _senhas(_rodar())

    assert set(primeira) == {"tutor@pethub.test", "dono@pethub.test", "admin@pethub.test"}
    for usuario, senha in primeira.items():
        assert authenticate(username=usuario, password=senha) is not None, usuario

    segunda = _senhas(_rodar())

    for usuario, senha in segunda.items():
        assert senha != primeira[usuario], usuario
        assert authenticate(username=usuario, password=senha) is not None, usuario
        assert authenticate(username=usuario, password=primeira[usuario]) is None, usuario


def test_o_ocupante_da_vaga_lotada_nao_tem_senha_utilizavel(db, relogio, em_debug):
    saida = _rodar()

    ocupante = get_user_model().objects.get(username="ocupante@pethub.test")
    assert not ocupante.has_usable_password()
    assert "ocupante@pethub.test" not in saida


def test_o_cenario_serve_a_tela(db, relogio, em_debug):
    _rodar()
    sao_bernardo = Regiao.objects.get(nome="São Bernardo do Campo", tipo=Regiao.Tipo.CIDADE)
    tutor = PerfilCliente.objects.get(user__username="tutor@pethub.test")
    thor = Pet.objects.get(cliente=tutor, nome="Thor")
    mel = Pet.objects.get(cliente=tutor, nome="Mel")
    banho, higienica, unhas = (Servico.objects.get(slug=s) for s in ("banho", "tosa-higienica", "corte-unhas"))

    # O endereço do tutor cai em São Bernardo pela faixa de CEP curada, e os
    # dois pets caem nas células do enunciado: cão PEQUENO/LONGO e MEDIO/DUPLO.
    assert tutor.enderecos.get().regiao == sao_bernardo
    assert (thor.porte, thor.pelagem) == ("PEQUENO", "LONGO")
    assert (mel.porte, mel.pelagem) == ("MEDIO", "DUPLO")
    assert thor.observacoes_permanentes

    # Thor com os três serviços: o corte de unhas vem incluso no banho (R$ 60 +
    # R$ 30, e não R$ 110). A parada das 9h de amanhã está lotada — a próxima
    # vaga é a das 14h, não a primeira do dia.
    [movel_com_van] = buscar_fornecedores(sao_bernardo, thor, [banho, higienica, unhas])
    assert movel_com_van.fornecedor.nome.startswith("Banho na Porta")
    assert movel_com_van.preco_centavos == 9000
    amanha = HOJE + datetime.timedelta(days=1)
    assert movel_com_van.proxima_vaga.inicio == instante_local(amanha, datetime.time(14))
    lotada = ParadaMovel.objects.get(
        fornecedor=movel_com_van.fornecedor, data=amanha, horario_inicio=datetime.time(9)
    )
    assert lotada.agendamentos.exists()

    # Mel: unhas cobrada (R$ 75 + R$ 37,50 + R$ 25) e a duração composta (115
    # min → 120) cabe na vaga de 120 — a regra B não a tira da lista.
    [linha_mel] = buscar_fornecedores(sao_bernardo, mel, [banho, higienica, unhas])
    assert linha_mel.fornecedor == movel_com_van.fornecedor  # o outro móvel não oferece unhas
    assert linha_mel.preco_centavos == 13750

    # O segundo móvel cobre a cidade e não abriu nenhuma vaga: aparece na lista,
    # sem próxima vaga ("sem vaga aberta ainda"), e com preço próprio.
    por_nome = {r.fornecedor.nome: r for r in buscar_fornecedores(sao_bernardo, thor, [banho])}
    assert len(por_nome) == 2
    [sem_vaga] = [r for nome, r in por_nome.items() if not nome.startswith("Banho na Porta")]
    assert sem_vaga.proxima_vaga is None
    assert sem_vaga.preco_centavos != por_nome[movel_com_van.fornecedor.nome].preco_centavos
