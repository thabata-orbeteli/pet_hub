"""T-007 — a escolha de horário do Pet Shop (fornecedor FIXO) na tela: a grade de
`horarios_reservaveis_fixo` um dia por vez, em Manhã e Tarde, o multi-pet "em
sequência" (primeiro, "Mais comum") e "ao mesmo tempo", o `[17h só Thor]` quando
só cabe um (§10.5), a escolha guardada como os PASSOS que o tutor viu (decisão de
24/11/2026) e relida a cada leitura, e o `confirmar` com "Onde" = a loja.

A pergunta de fundo é a do §4.18: o que a tela oferece, o checkout aceita — por
isso a varredura clica em cada botão do dia e manda o plano relido a
`criar_reserva`. O profissional está no plano, mas nunca na tela (§3.5.6).

Relógio em 16/09/2026 (quarta) às 9h. O A Fixo abre só às segundas, 9–18, com a
Amanda (`a`, id menor) e o Rafael (`a2`); o primeiro dia com vaga é 21/09.
"""

import datetime
import re
from html import unescape
from types import SimpleNamespace

import pytest
from django.contrib.auth import get_user_model
from django.db import transaction

from agendamentos.carrinho import montar
from agendamentos.horario import escolha_vigente_fixo
from agendamentos.models import DiaSemana, StatusAgendamento
from agendamentos.services.disponibilidade import criar_regra_disponibilidade
from agendamentos.services.reserva import ItemFixo, criar_reserva
from agendamentos.views import MENSAGEM_ESCOLHA_PERDIDA, MENSAGEM_HORARIO_PERDIDO
from catalogo.models import ItemCatalogo, PrecoServico, Servico
from catalogo.services import compor_atendimento
from contas.models import PerfilCliente
from fornecedores.models import Profissional
from nucleo.parametros import parametro
from nucleo.services import ReservaInvalida
from nucleo.templatetags.apresentacao import faixa_horario
from nucleo.tempo import fuso_parede
from pets.models import Raca
from pets.services import criar_pet
from tests.apoio_agenda import criar_agendamento, ocupar

DIA = datetime.date(2026, 9, 21)  # segunda-feira


def local_(hora, minuto=0, dia=DIA):
    return datetime.datetime.combine(dia, datetime.time(hora, minuto), tzinfo=fuso_parede())


def _utc(instante):
    return instante.astimezone(datetime.UTC)


@pytest.fixture
def fixo(agenda, relogio, client):
    """Banho de 60 min para o Thor (GRANDE·CURTO) e de 90 para a Mel
    (PEQUENO·CURTO) — durações diferentes deixam a sequência visível."""
    fornecedor = agenda.fornecedor_a_fixo
    criar_regra_disponibilidade(fornecedor, DiaSemana.SEGUNDA, datetime.time(9), datetime.time(18))
    banho = Servico.objects.get(slug="banho")
    item = ItemCatalogo.objects.create(fornecedor=fornecedor, servico=banho)
    for porte, duracao in (("GRANDE", 60), ("PEQUENO", 90)):
        PrecoServico.objects.create(
            item_catalogo=item,
            especie="CAO",
            porte=porte,
            pelagem="CURTO",
            modo=PrecoServico.Modo.COBRADO,
            preco_centavos=9000,
            duracao_minutos=duracao,
        )
    mel = criar_pet(
        cliente=agenda.cliente,
        nome="Mel",
        especie="CAO",
        raca=Raca.objects.get(nome="Labrador Retriever", especie="CAO"),
        peso_kg="8.00",
        data_nascimento=datetime.date(2023, 1, 1),
    )
    client.force_login(agenda.cliente.user)
    return SimpleNamespace(
        **vars(agenda),
        client=client,
        fornecedor=fornecedor,
        banho=banho,
        a=agenda.profissional_a,
        a2=agenda.profissional_a2,
        thor=agenda.pet,
        mel=mel,
    )


@pytest.fixture
def um_banhista(fixo):
    Profissional.objects.filter(pk=fixo.a2.pk).update(ativo=False)
    return fixo


def _base(f):
    return f"/fornecedores/{f.fornecedor.uuid}"


def _url(f):
    return f"{_base(f)}/horario/"


def _pronto(f, *pets):
    for pet in pets:
        f.client.post(f"{_base(f)}/carrinho/pets/", {"pet": pet.uuid})
        f.client.post(f"{_base(f)}/carrinho/pets/{pet.uuid}/", {"servico": [f.banho.pk]})


def _pagina(f, dia=None):
    resposta = f.client.get(_url(f), {"dia": dia.isoformat()} if dia else {}, follow=True)
    assert resposta.status_code == 200
    return resposta.content.decode()


def _escolher(f, inicio, arranjo, *pets):
    return f.client.post(_url(f), {"inicio": _utc(inicio).isoformat(), "arranjo": arranjo, "pet": [p.uuid for p in pets]})


def _texto(html):
    """O texto que o tutor lê: sem tags e com as entidades (`&quot;`) desfeitas."""
    return re.sub(r"\s+", " ", unescape(re.sub(r"<[^>]+>", " ", html))).strip()


def _li(html, inicio):
    """O trecho de UM início — cada `<li>` leva `data-inicio`."""
    comeco = html.index(f'data-inicio="{_utc(inicio).isoformat()}"')
    fim = html.find('data-inicio="', comeco + 1)
    return html[comeco:] if fim == -1 else html[comeco:fim]


def _guardada(f):
    return f.client.session[f"carrinho:{f.fornecedor.uuid}"].get("escolha")


def _vigente(f):
    """A escolha relida como o `confirmar` relê — a sessão do client de teste."""
    sessao = f.client.session
    return escolha_vigente_fixo(sessao, f.fornecedor, montar(sessao, f.fornecedor, f.cliente))


class _Desfaz(Exception):
    pass


def _checkout_aceita(f, selecao):
    """`criar_reserva` aceita os passos relidos, como a T-013 vai mandar — e
    nada fica no banco."""
    itens = [ItemFixo(pet=p.pet, inicio=p.inicio, servicos=[f.banho], profissional=p.profissional) for p in selecao.passos]
    with pytest.raises(_Desfaz), transaction.atomic():
        criar_reserva(f.cliente, f.fornecedor, itens)
        raise _Desfaz


# ─── Um pet ───


@pytest.mark.django_db
def test_fixo_mostra_a_grade_no_primeiro_dia_com_vaga_em_manha_e_tarde(fixo):
    _pronto(fixo, fixo.thor)

    html = _pagina(fixo)

    assert 'href="?dia=2026-09-21" aria-current="date"' in html  # 16 a 20/09 a loja não abre
    assert "Manhã" in html and "Tarde" in html
    assert f'data-inicio="{_utc(local_(9)).isoformat()}"' in html
    assert f'data-inicio="{_utc(local_(17)).isoformat()}"' in html
    assert f'data-inicio="{_utc(local_(17, 30)).isoformat()}"' not in html  # 60 min não cabem até 18h
    assert ">9h</button>" in html and ">9h30</button>" in html
    # Nada do recurso interno nem do endereço do tutor (§3.5.6, §3.6.10).
    assert "Amanda" not in html and "Rafael" not in html
    assert "Rua do Tutor" not in html and 'name="endereco"' not in html


@pytest.mark.django_db
def test_escolher_um_pet_guarda_os_passos_e_leva_ao_confirmar_com_o_endereco_da_loja(fixo):
    _pronto(fixo, fixo.thor)

    resposta = _escolher(fixo, local_(14), "so", fixo.thor)

    assert resposta.status_code == 302
    assert resposta["Location"] == f"{_url(fixo)}?dia=2026-09-21"  # PRG no dia do início
    assert _guardada(fixo) == {
        "passos": [{"pet": fixo.thor.pk, "inicio": _utc(local_(14)).isoformat()}],
        "arranjo": "so",
    }
    for _ in range(2):  # recarregar não perde nem reenvia
        html = _pagina(fixo)
        assert 'aria-current="true"' in _li(html, local_(14))
        assert 'aria-current="true"' not in _li(html, local_(9))
        assert f"Escolhido: segunda, 21/09 · Thor · {faixa_horario(local_(14))}" in _texto(html)
        assert f'href="{_base(fixo)}/confirmar/"' in html

    confirmar = fixo.client.get(f"{_base(fixo)}/confirmar/")
    assert confirmar.status_code == 200
    texto = _texto(confirmar.content.decode())
    assert "segunda, 21/09" in texto and faixa_horario(local_(14)) in texto and "Thor" in texto
    assert "Onde Rua Teste, 1" in texto  # a loja
    assert "Rua do Tutor" not in texto
    assert "Amanda" not in texto and "Rafael" not in texto
    _checkout_aceita(fixo, _vigente(fixo))


@pytest.mark.django_db
def test_sem_escolha_nao_ha_revisar_e_o_confirmar_volta(fixo):
    _pronto(fixo, fixo.thor)

    assert "Revisar e confirmar" not in _pagina(fixo)
    resposta = fixo.client.get(f"{_base(fixo)}/confirmar/")
    assert resposta.status_code == 302 and resposta["Location"] == _url(fixo)


# ─── Dois pets: em sequência, ao mesmo tempo, só um ───


@pytest.mark.django_db
def test_amigo_fiel_a_sequencia_aparece_com_o_thor_primeiro_e_e_guardada_assim(fixo):
    """O caso da T-060: a Maria (`a`) atende até 13h, o João (`a2`) está
    ocupado das 12h às 13h; a Mel (90) primeiro no carrinho. Às 12h só cabe o
    Thor primeiro — e é essa a ordem que a tela mostra, guarda e confirma."""
    maria, joao = fixo.a, fixo.a2
    criar_regra_disponibilidade(fixo.fornecedor, DiaSemana.SEGUNDA, datetime.time(9), datetime.time(13), profissional=maria)
    ocupar(fixo, local_(12), local_(13), profissional=joao, status=StatusAgendamento.AGENDADO)
    _pronto(fixo, fixo.mel, fixo.thor)

    trecho = _texto(_li(_pagina(fixo, DIA), local_(12)))

    assert "Mais comum Em sequência, a partir das 12h" in trecho
    assert f"Thor · {faixa_horario(local_(12))} Mel · em seguida, {faixa_horario(local_(13))}" in trecho
    assert "ao mesmo tempo" not in trecho  # a Maria não faz os 90 da Mel, o João está ocupado

    _escolher(fixo, local_(12), "sequencia", fixo.mel, fixo.thor)

    assert _guardada(fixo)["passos"] == [
        {"pet": fixo.thor.pk, "inicio": _utc(local_(12)).isoformat()},
        {"pet": fixo.mel.pk, "inicio": _utc(local_(13)).isoformat()},
    ]
    texto = _texto(fixo.client.get(f"{_base(fixo)}/confirmar/").content.decode())
    assert f"Thor · {faixa_horario(local_(12))} Mel · em seguida, {faixa_horario(local_(13))}" in texto
    selecao = _vigente(fixo)
    assert [(p.pet, p.profissional) for p in selecao.passos] == [(fixo.thor, maria), (fixo.mel, joao)]
    _checkout_aceita(fixo, selecao)


@pytest.mark.django_db
def test_os_dois_ao_mesmo_tempo_so_com_dois_profissionais_livres(fixo):
    _pronto(fixo, fixo.thor, fixo.mel)

    trecho = _li(_pagina(fixo, DIA), local_(10))
    assert 'data-arranjo="sequencia"' in trecho and 'data-arranjo="juntos"' in trecho
    assert trecho.index('data-arranjo="sequencia"') < trecho.index('data-arranjo="juntos"')  # sequência primeiro
    assert f"Os dois ao mesmo tempo Thor e Mel · {faixa_horario(local_(10))}" in _texto(trecho)

    Profissional.objects.filter(pk=fixo.a2.pk).update(ativo=False)  # controle: um banhista só

    trecho = _li(_pagina(fixo, DIA), local_(10))
    assert 'data-arranjo="sequencia"' in trecho
    assert 'data-arranjo="juntos"' not in trecho and "ao mesmo tempo" not in trecho


@pytest.mark.django_db
def test_quando_so_cabe_um_oferece_so_aquele_pet_e_nunca_os_dois(um_banhista):
    """Às 17h: Thor (60) cabe até 18h; a Mel (90) não — nem junto, nem em
    sequência, em nenhuma ordem. A tela oferece `[17h só Thor]` (§10.5)."""
    f = um_banhista
    _pronto(f, f.thor, f.mel)

    trecho = _li(_pagina(f, DIA), local_(17))

    assert "Às 17h há vaga para um pet só." in _texto(trecho)
    assert ">17h só Thor</button>" in trecho
    assert "só Mel" not in trecho
    assert 'data-arranjo="sequencia"' not in trecho and 'data-arranjo="juntos"' not in trecho

    resposta = _escolher(f, local_(17), "sequencia", f.thor, f.mel)  # forjado: não está na tela
    assert resposta.status_code == 302
    assert _guardada(f) is None
    assert MENSAGEM_HORARIO_PERDIDO in _pagina(f, DIA)

    _escolher(f, local_(17), "so", f.thor)
    assert _guardada(f)["passos"] == [{"pet": f.thor.pk, "inicio": _utc(local_(17)).isoformat()}]
    texto = _texto(f.client.get(f"{_base(f)}/confirmar/").content.decode())
    assert "Para Thor Onde" in texto  # a revisão diz que é só o Thor


@pytest.mark.django_db
@pytest.mark.parametrize(("nomes", "arranjos"), [(("thor",), {"so"}), (("thor", "mel"), {"sequencia", "juntos", "so"})])
def test_tudo_o_que_a_tela_oferece_no_dia_o_checkout_aceita(fixo, nomes, arranjos):
    """A varredura do §4.18 pela tela: cada botão do dia é clicado, a escolha
    relida, e `criar_reserva` aceita os passos com o profissional da grade —
    com um pet (o caso comum, do primeiro ao último início) e com dois. O
    Rafael fecha às 17h, para o dia ter sequência, juntos e só-um."""
    criar_regra_disponibilidade(fixo.fornecedor, DiaSemana.SEGUNDA, datetime.time(9), datetime.time(17), profissional=fixo.a2)
    _pronto(fixo, *(getattr(fixo, nome) for nome in nomes))
    html = _pagina(fixo, DIA)
    formularios = re.findall(r'<form method="post"[^>]*data-arranjo="(\w+)">(.*?)</form>', html, re.S)
    assert {arranjo for arranjo, _ in formularios} == arranjos
    if len(nomes) == 1:
        assert len(formularios) == html.count('data-inicio="') == 17  # 9h a 17h, de meia em meia hora

    for arranjo, corpo in formularios:
        inicio = re.search(r'name="inicio" value="([^"]+)"', corpo).group(1)
        pets = re.findall(r'name="pet" value="([^"]+)"', corpo)
        resposta = fixo.client.post(_url(fixo), {"inicio": inicio, "arranjo": arranjo, "pet": pets})
        assert resposta.status_code == 302
        selecao = _vigente(fixo)
        assert selecao is not None, (arranjo, inicio)
        assert {str(p.pet.uuid) for p in selecao.passos} == set(pets)
        _checkout_aceita(fixo, selecao)


# ─── A escolha relida: corrida, carrinho, endereço ───


@pytest.mark.django_db
def test_escolha_cujo_horario_lotou_depois_e_descartada_com_aviso(um_banhista):
    f = um_banhista
    _pronto(f, f.thor)
    _escolher(f, local_(14), "so", f.thor)
    assert _vigente(f) is not None  # controle

    criar_agendamento(f, local_(14), local_(15), profissional=f.a, status=StatusAgendamento.AGENDADO)

    html = _pagina(f)
    assert MENSAGEM_ESCOLHA_PERDIDA in html
    assert "Revisar e confirmar" not in html
    assert _guardada(f) is None
    assert f.client.get(f"{_base(f)}/confirmar/").status_code == 302


@pytest.mark.django_db
def test_escolha_cujo_segundo_passo_mudou_e_descartada_mesmo_com_plano(um_banhista):
    """A releitura compara os PASSOS, não só "ainda há plano": em sequência,
    Thor 14h e Mel 15h. O banho do Thor passa a 90 min; às 14h continua
    cabendo em sequência, mas a Mel agora é às 15h30 — não é o que o tutor
    viu, e a escolha cai com o aviso em vez de chegar diferente ao
    `confirmar` (§4.18)."""
    f = um_banhista
    _pronto(f, f.thor, f.mel)
    _escolher(f, local_(14), "sequencia", f.thor, f.mel)
    assert [(p.pet, p.inicio) for p in _vigente(f).passos] == [(f.thor, local_(14)), (f.mel, local_(15))]  # controle

    PrecoServico.objects.filter(item_catalogo__fornecedor=f.fornecedor, porte="GRANDE").update(duracao_minutos=90)

    assert _vigente(f) is None

    html = _pagina(f, DIA)
    assert f"Mel · em seguida, {faixa_horario(local_(15, 30))}" in _texto(_li(html, local_(14)))  # há plano, outro
    assert MENSAGEM_ESCOLHA_PERDIDA in html and "Revisar e confirmar" not in html
    assert _guardada(f) is None


@pytest.mark.django_db
def test_post_de_um_inicio_que_sumiu_recarrega_sem_ele(um_banhista):
    f = um_banhista
    _pronto(f, f.thor)
    assert f'data-inicio="{_utc(local_(14)).isoformat()}"' in _pagina(f, DIA)  # controle
    criar_agendamento(f, local_(14), local_(15), profissional=f.a, status=StatusAgendamento.AGENDADO)

    resposta = _escolher(f, local_(14), "so", f.thor)

    assert resposta.status_code == 302
    assert _guardada(f) is None
    html = _pagina(f, DIA)
    assert MENSAGEM_HORARIO_PERDIDO in html
    assert f'data-inicio="{_utc(local_(14)).isoformat()}"' not in html


@pytest.mark.django_db
def test_mudar_o_carrinho_derruba_a_escolha_mas_trocar_o_endereco_nao(fixo):
    _pronto(fixo, fixo.thor)
    _escolher(fixo, local_(14), "so", fixo.thor)
    outro = fixo.cliente.enderecos.create(cep="09000001", logradouro="Rua Outra", numero="2", regiao=fixo.regiao)

    fixo.client.get(f"{_base(fixo)}/carrinho/", {"endereco": outro.uuid})  # o link da busca leva o endereço
    assert _vigente(fixo) is not None  # o Pet Shop não depende do endereço do tutor

    fixo.client.post(f"{_base(fixo)}/carrinho/pets/", {"pet": fixo.mel.uuid})
    assert _guardada(fixo) is None  # entrou pet: "só o Thor" viraria metade da reserva


# ─── Dias ───


@pytest.mark.django_db
def test_dia_sem_vaga_diz_e_leva_ao_proximo_com_vaga(fixo):
    _pronto(fixo, fixo.thor)

    html = _pagina(fixo, datetime.date(2026, 9, 26))  # sábado

    assert 'href="?dia=2026-09-26" aria-current="date"' in html
    assert "Sem vaga no sábado, 26/09" in _texto(html)
    assert "O próximo dia com vaga é segunda, 28/09." in _texto(html)
    assert 'href="?dia=2026-09-28"' in html and "Ver segunda, 28/09" in _texto(html)
    assert "data-inicio" not in html


@pytest.mark.django_db
def test_sem_nenhum_dia_com_vaga_diz_o_prazo(fixo):
    _pronto(fixo, fixo.thor)
    Profissional.objects.filter(fornecedor=fixo.fornecedor).update(ativo=False)

    html = _pagina(fixo)

    assert f"Sem vaga aberta nos próximos {parametro('ANTECEDENCIA_MAXIMA_DIAS')} dias." in html
    assert "data-inicio" not in html and 'href="/busca/"' in html


@pytest.mark.django_db
def test_dia_fora_do_prazo_abre_o_primeiro_com_vaga(fixo):
    _pronto(fixo, fixo.thor)

    for fora in (datetime.date(2026, 9, 15), datetime.date(2026, 10, 30)):
        assert 'href="?dia=2026-09-21" aria-current="date"' in _pagina(fixo, fora)
    # A faixa vai de hoje (16/09) ao último dia do prazo (16/10), as duas bordas inclusive.
    html = _pagina(fixo)
    assert 'href="?dia=2026-09-16"' in html and 'href="?dia=2026-10-16"' in html
    assert 'href="?dia=2026-09-15"' not in html and 'href="?dia=2026-10-17"' not in html


@pytest.mark.django_db
def test_composicao_recusada_na_data_vira_mensagem_e_nao_500(fixo):
    """R4: o Duque (GRANDE) faz 8 anos em 18/09 e vira IDOSO; o A Fixo não
    atende idoso. Hoje (16/09) o carrinho compõe; na segunda, 21/09, não."""
    duque = criar_pet(
        cliente=fixo.cliente,
        nome="Duque",
        especie="CAO",
        raca=Raca.objects.get(nome="Labrador Retriever", especie="CAO"),
        peso_kg="30.00",
        data_nascimento=datetime.date(2018, 9, 18),
    )
    _pronto(fixo, duque)
    with pytest.raises(ReservaInvalida) as excinfo:
        compor_atendimento(fixo.fornecedor, duque, [fixo.banho], DIA)

    html = _pagina(fixo, DIA)

    assert excinfo.value.args[0] in _texto(html)
    assert "data-inicio" not in html


# ─── Isolamento e entrada malformada ───


@pytest.mark.django_db
@pytest.mark.parametrize(
    "corpo",
    [
        {"inicio": "lixo", "arranjo": "so"},
        {"inicio": "2026-09-21T14:00:00", "arranjo": "so"},  # sem fuso
        {"inicio": None},  # sem início
        {"arranjo": "misto"},
        {"arranjo": "juntos"},  # um pet só não é "juntos"
    ],
)
def test_post_malformado_e_404_e_nada_e_guardado(fixo, corpo):
    _pronto(fixo, fixo.thor)
    dados = {"inicio": _utc(local_(14)).isoformat(), "arranjo": "so", "pet": [fixo.thor.uuid], **corpo}
    dados = {chave: valor for chave, valor in dados.items() if valor is not None}

    assert fixo.client.post(_url(fixo), dados).status_code == 404
    assert _guardada(fixo) is None


@pytest.mark.django_db
def test_pet_alheio_ou_fora_do_carrinho_e_404(fixo):
    _pronto(fixo, fixo.thor)
    alheio = criar_pet(
        cliente=PerfilCliente.objects.create(
            user=get_user_model().objects.create_user(username="outro"), telefone="11988887777"
        ),
        nome="Rex",
        especie="CAO",
        raca=Raca.objects.get(nome="Labrador Retriever", especie="CAO"),
        peso_kg="30.00",
        data_nascimento=datetime.date(2022, 1, 1),
    )

    for pet in (alheio, fixo.mel):  # alheio · do tutor, mas fora do carrinho
        assert _escolher(fixo, local_(14), "so", pet).status_code == 404
    assert _escolher(fixo, local_(14), "so", fixo.thor).status_code == 302  # controle
    assert _guardada(fixo) is not None


@pytest.mark.django_db
def test_dois_pets_juntos_exige_todos_e_so_exige_um(fixo):
    _pronto(fixo, fixo.thor, fixo.mel)

    assert _escolher(fixo, local_(10), "so", fixo.thor, fixo.mel).status_code == 404
    assert _escolher(fixo, local_(10), "juntos", fixo.thor).status_code == 404
    assert _guardada(fixo) is None
    assert _escolher(fixo, local_(10), "juntos", fixo.thor, fixo.mel).status_code == 302  # controle
    assert len(_guardada(fixo)["passos"]) == 2


@pytest.mark.django_db
def test_so_um_pet_onde_os_dois_cabem_e_escolha_explicita_e_vale(fixo):
    """Decisão registrada (revisão da T-007): a tela só OFERECE "só {o pet}"
    quando os dois não cabem, mas reservar um pet só é escolha explícita do
    tutor — não é metade em silêncio (§10.5) —, e o servidor aceita, como no
    móvel. O plano é relido e o checkout confere."""
    _pronto(fixo, fixo.thor, fixo.mel)
    assert ">10h só Thor</button>" not in _pagina(fixo, DIA)  # a tela não oferece

    assert _escolher(fixo, local_(10), "so", fixo.thor).status_code == 302

    selecao = _vigente(fixo)
    assert selecao is not None and selecao.pets == (fixo.thor,)
    _checkout_aceita(fixo, selecao)


@pytest.mark.django_db
def test_sessao_com_juntos_de_parte_do_carrinho_e_ignorada(fixo):
    """"Juntos" e "em sequência" são o carrinho inteiro: uma sessão que diga
    "juntos" para só dois de três pets não vale (o "2 de 3" é step 2, §8.9)."""
    _pronto(fixo, fixo.thor, fixo.mel)
    _escolher(fixo, local_(10), "juntos", fixo.thor, fixo.mel)
    assert _vigente(fixo) is not None  # controle
    duque = criar_pet(
        cliente=fixo.cliente,
        nome="Duque",
        especie="CAO",
        raca=Raca.objects.get(nome="Labrador Retriever", especie="CAO"),
        peso_kg="30.00",
        data_nascimento=datetime.date(2022, 1, 1),
    )
    sessao = fixo.client.session
    chave = f"carrinho:{fixo.fornecedor.uuid}"
    escolha = sessao[chave]["escolha"]
    _pronto(fixo, duque)  # entrar pet derruba a escolha — ela volta à mão, como numa sessão adulterada
    sessao = fixo.client.session
    sessao[chave] = {**sessao[chave], "escolha": escolha}
    sessao.save()

    assert _vigente(fixo) is None


@pytest.mark.django_db
def test_inicio_da_noite_que_em_utc_cai_no_dia_seguinte_fica_no_dia_local(fixo):
    """21h30 de segunda em São Paulo é 00h30 UTC de terça: a grade, o PRG e o
    resumo falam da segunda (§4.3)."""
    criar_regra_disponibilidade(fixo.fornecedor, DiaSemana.SEGUNDA, datetime.time(18), datetime.time(23))
    _pronto(fixo, fixo.thor)
    noite = local_(21, 30)
    assert _utc(noite).date() == DIA + datetime.timedelta(days=1)  # a premissa

    html = _pagina(fixo, DIA)
    assert f'data-inicio="{_utc(noite).isoformat()}"' in html
    assert ">21h30</button>" in html

    resposta = _escolher(fixo, noite, "so", fixo.thor)

    assert resposta["Location"] == f"{_url(fixo)}?dia=2026-09-21"
    assert f"Escolhido: segunda, 21/09 · Thor · {faixa_horario(noite)}" in _texto(_pagina(fixo))


@pytest.mark.django_db
def test_dia_malformado_e_404(fixo):
    _pronto(fixo, fixo.thor)

    assert fixo.client.get(_url(fixo), {"dia": "amanhã"}).status_code == 404


@pytest.mark.django_db
@pytest.mark.parametrize(
    "lixo",
    [
        {"passos": "x", "arranjo": "so"},
        {"passos": [], "arranjo": "so"},
        {"passos": [{"pet": "1", "inicio": "2026-09-21T17:00:00+00:00"}], "arranjo": "so"},
        {"passos": [{"pet": 1, "inicio": "2026-09-21T17:00:00"}], "arranjo": "so"},
        {"passos": [{"pet": 1, "inicio": 5}], "arranjo": "so"},
        {"passos": [{"pet": 1, "inicio": "2026-09-21T17:00:00+00:00"}], "arranjo": 3},
        {"passos": ["x"], "arranjo": "so"},
    ],
)
def test_lixo_na_sessao_nao_derruba_a_tela(fixo, lixo):
    _pronto(fixo, fixo.thor)
    sessao = fixo.client.session
    chave = f"carrinho:{fixo.fornecedor.uuid}"
    sessao[chave] = {**sessao[chave], "escolha": lixo}
    sessao.save()

    html = _pagina(fixo)

    assert "Revisar e confirmar" not in html
    assert fixo.client.get(f"{_base(fixo)}/confirmar/").status_code == 302


@pytest.mark.django_db
def test_escolha_de_pet_alheio_na_sessao_e_ignorada(fixo):
    _pronto(fixo, fixo.thor)
    sessao = fixo.client.session
    chave = f"carrinho:{fixo.fornecedor.uuid}"
    passos = [{"pet": fixo.mel.pk, "inicio": _utc(local_(14)).isoformat()}]  # a Mel não está no carrinho
    sessao[chave] = {**sessao[chave], "escolha": {"passos": passos, "arranjo": "so"}}
    sessao.save()

    assert _vigente(fixo) is None
    assert MENSAGEM_ESCOLHA_PERDIDA in _pagina(fixo)
