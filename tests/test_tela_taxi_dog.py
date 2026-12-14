"""T-011 — o taxi dog no carrinho do Pet Shop (`docs/arch/telas.md` §17.11.2,
`marca-identidade.md` §6.7, `docs/mocks/carrinho.html` 9–11 e 16).

- **"Ida e volta"**: *"Eu levo até a loja"* × *"Taxi dog · busca e entrega"*, com o
  valor ou *"Incluso"* — nunca "R$ 0,00" (§4.18). *"Não oferece"* não mostra nada.
- O taxi dog entra numa **linha própria do total, uma vez por reserva**.
- **Endereço fora da área vira texto, sem controle**, e *"Eu levo até a loja"*
  continua disponível: bairro fora → *"Taxi dog fora do seu bairro."* com o bairro e
  o endereço; sem bairro → *"Fora da área."* (decisão de 07/12/2026). **Sem nenhum
  endereço na área, a opção do taxi dog aparece desativada**, com o motivo embaixo
  (decisão de 10/12/2026).
- **Sem endereço**, o botão fica desativado com *"Falta o endereço do atendimento."*.
- **A antecedência soma o deslocamento** na grade, e trocar a opção revalida o
  horário escolhido.
- **O pedido que deixa de valer avisa** (T-087, G103 (c)): o taxi dog sai com o
  motivo, uma vez, e o endereço marcado que sai da área troca para o padrão com aviso.

Relógio em 16/09/2026 (quarta) às 9h de parede.
"""

import datetime
import re
from html import unescape
from types import SimpleNamespace

import pytest
from django.contrib.auth import get_user_model

from agendamentos.carrinho import MENSAGEM_TAXI_DOG_NAO_OFERECE, MENSAGEM_TAXI_DOG_SEM_ENDERECO_NA_AREA
from agendamentos.views import MENSAGEM_ESCOLHA_PERDIDA, MENSAGEM_HORARIO_PERDIDO
from contas.models import Endereco, PerfilCliente
from fornecedores.models import AtendimentoRegiao, Fornecedor
from fornecedores.services import area_de_taxi_dog
from nucleo.tempo import fuso_parede
from regioes.models import Regiao
from tests.apoio_agenda import HOJE, endereco_em
from tests.apoio_taxi_dog import CASOS_QUE_DEIXAM_DE_VALER, declarar, deixar_de_valer, montar_loja

COM_TAXA = Fornecedor.TaxiDogModo.COM_TAXA
INCLUSO = Fornecedor.TaxiDogModo.INCLUSO
NAO_OFERECE = Fornecedor.TaxiDogModo.NAO_OFERECE


@pytest.fixture
def loja(agenda, relogio, client):
    client.force_login(agenda.cliente.user)
    return SimpleNamespace(**vars(montar_loja(agenda)), client=client, relogio=relogio)


def _base(loja, fornecedor=None):
    return f"/fornecedores/{(fornecedor or loja.fornecedor).uuid}"


def _no_carrinho(loja, *pets):
    for pet in pets:
        loja.client.post(f"{_base(loja)}/carrinho/pets/", {"pet": pet.uuid})
        loja.client.post(f"{_base(loja)}/carrinho/pets/{pet.uuid}/", {"servico": [loja.banho.pk]})


def _ida_e_volta(loja, taxi_dog, endereco=None):
    dados = {"taxi_dog": "1" if taxi_dog else "0"}
    if endereco is not None:
        dados["endereco"] = str(endereco.uuid)
    return loja.client.post(f"{_base(loja)}/carrinho/ida-e-volta/", dados)


def _pagina(loja, fornecedor=None):
    resposta = loja.client.get(f"{_base(loja, fornecedor)}/carrinho/")
    assert resposta.status_code == 200
    return resposta.content.decode()


def _texto(html):
    """O que o tutor lê: sem tags, com as entidades desfeitas e os espaços colapsados."""
    return re.sub(r"\s+", " ", unescape(re.sub(r"<[^>]+>", " ", html))).strip()


def _secao(html):
    """O trecho do "Ida e volta" (`id="ida-e-volta"`) até o rodapé."""
    inicio = html.index('id="ida-e-volta"')
    return html[inicio : html.index('id="rodape"', inicio)]


def _rodape(html):
    """O texto do rodapé, do fim da tag de abertura até o "Voltar à busca"."""
    depois_da_tag = html.split('id="rodape"', 1)[1].split(">", 1)[1]
    return _texto(depois_da_tag.split("Voltar à busca", 1)[0])


def _taxi_dog_desativado(secao):
    """A opção do taxi dog desativada (decisão de 10/12/2026): o `<label>` com
    `data-taxi-dog-desativado` e `aria-disabled="true"`, com o rádio desligado e
    ligado ao motivo (`aria-describedby`, para o leitor de tela dizer o porquê);
    *"Eu levo até a loja"* marcado e nenhum formulário (não há o que mandar)."""
    achado = re.search(r"<label[^>]*data-taxi-dog-desativado[^>]*>.*?</label>", secao, re.S)
    assert achado, "a opção desativada do taxi dog não está na seção"
    opcao = achado.group(0)
    assert 'aria-disabled="true"' in opcao.split(">", 1)[0]
    radio = re.search(r'<input[^>]*name="taxi_dog"[^>]*value="1"[^>]*>', opcao)
    assert radio and " disabled" in radio.group(0)
    motivo = re.search(r'aria-describedby="([^"]+)"', radio.group(0))
    assert motivo and re.search(rf'<ul[^>]*id="{motivo.group(1)}"', secao)
    assert re.search(r'name="taxi_dog" value="0"[^>]*checked', secao)
    assert "<form" not in secao
    return opcao


def _so_com(loja, *enderecos):
    """O tutor fica só com estes endereços — os outros do cenário saem."""
    Endereco.objects.filter(cliente=loja.cliente).exclude(pk__in=[e.pk for e in enderecos]).delete()


def _local(hora, minuto=0, dia=HOJE):
    return datetime.datetime.combine(dia, datetime.time(hora, minuto), tzinfo=fuso_parede())


def _utc(instante):
    return instante.astimezone(datetime.UTC).isoformat()


# ─── Quem não oferece não mostra nada ───


@pytest.mark.django_db
@pytest.mark.parametrize("caso", ["nao_oferece", "sem_area_ativa"])
def test_pet_shop_sem_taxi_dog_nao_mostra_a_opcao(loja, caso):
    if caso == "nao_oferece":
        declarar(loja.fornecedor, NAO_OFERECE)
    else:
        Regiao.objects.filter(pk__in=[loja.centro.pk, loja.jardim.pk]).update(ativa=False)
    _no_carrinho(loja, loja.pet)

    html = _pagina(loja)

    assert "Ida e volta" not in html
    assert "taxi dog" not in _texto(html).lower()
    assert "Escolher horário" in html  # controle: o carrinho está pronto


@pytest.mark.django_db
def test_pet_movel_nao_tem_ida_e_volta(loja):
    html = _pagina(loja, loja.fornecedor_a_movel)

    assert "Ida e volta" not in html


# ─── As duas opções e o total ───


@pytest.mark.django_db
def test_oferece_mostra_as_duas_opcoes_com_a_loja_marcada(loja):
    """Ninguém paga taxi dog sem escolher: *"Eu levo até a loja"* vem marcado."""
    _no_carrinho(loja, loja.pet)

    html = _pagina(loja)

    secao = _secao(html)
    assert "Ida e volta" in _texto(secao)
    assert "Eu levo até a loja Rua Teste, 1" in _texto(secao)
    assert "Taxi dog · busca e entrega Em Casa · Rua do Tutor, 10 R$ 40,00" in _texto(secao)  # mock 8
    assert re.search(r'name="taxi_dog" value="0"[^>]*checked', secao)
    assert not re.search(r'name="taxi_dog" value="1"[^>]*checked', secao)
    assert "Buscar e entregar em" not in secao  # o bloco do endereço só abre com o taxi dog
    assert "data-taxi-dog-desativado" not in secao  # com endereço na área, a opção vale
    assert _rodape(html).startswith("Total R$ 90,00")


@pytest.mark.django_db
def test_taxi_dog_entra_numa_linha_propria_uma_vez_por_reserva(loja):
    """Dois pets, um taxi dog: R$ 40,00 uma vez, e o total soma os dois (§3.5.4, §4.20)."""
    _no_carrinho(loja, loja.pet, loja.mel)

    resposta = _ida_e_volta(loja, True)
    html = _pagina(loja)

    assert resposta.status_code == 302
    assert re.search(r'name="taxi_dog" value="1"[^>]*checked', _secao(html))
    assert _rodape(html).startswith("Subtotal · Thor e Mel R$ 180,00 Taxi dog (busca e entrega) R$ 40,00 Total R$ 220,00")
    assert "R$ 80,00" not in html


@pytest.mark.django_db
def test_taxi_dog_incluso_mostra_incluso_e_nunca_zero(loja):
    declarar(loja.fornecedor, INCLUSO)
    _no_carrinho(loja, loja.pet)

    antes = _pagina(loja)
    _ida_e_volta(loja, True)
    depois = _pagina(loja)

    assert "Taxi dog · busca e entrega Em Casa · Rua do Tutor, 10 Incluso" in _texto(_secao(antes))
    assert "Taxi dog · busca e entrega Busca e entrega no endereço abaixo Incluso" in _texto(_secao(depois))
    assert _rodape(depois).startswith("Subtotal · Thor R$ 90,00 Taxi dog (busca e entrega) Incluso Total R$ 90,00")
    assert "R$ 0,00" not in antes + depois


@pytest.mark.django_db
def test_voltar_para_a_loja_tira_o_taxi_dog_do_total(loja):
    _no_carrinho(loja, loja.pet)
    _ida_e_volta(loja, True)

    _ida_e_volta(loja, False)

    assert _rodape(_pagina(loja)).startswith("Total R$ 90,00")


# ─── O endereço ───


@pytest.mark.django_db
def test_com_taxi_dog_o_endereco_padrao_da_area_vem_marcado(loja):
    _no_carrinho(loja, loja.pet)
    _ida_e_volta(loja, True)

    secao = _secao(_pagina(loja))

    assert "Buscar e entregar em" in secao
    assert re.search(rf'name="endereco" value="{loja.casa.uuid}"[^>]*checked', secao)
    assert "Casa Padrão Rua do Tutor, 10 · Cidade Teste" in _texto(secao)  # mock 16


@pytest.mark.django_db
def test_endereco_fora_do_bairro_sai_da_lista_e_vira_texto(loja):
    """Mock 16: o endereço fora da área não é opção — é texto, com o motivo."""
    _no_carrinho(loja, loja.pet)
    _ida_e_volta(loja, True)

    secao = _secao(_pagina(loja))

    assert f'value="{loja.na_vila.uuid}"' not in secao
    assert f'value="{loja.sem_bairro.uuid}"' not in secao
    texto = _texto(secao)
    assert (
        "Taxi dog fora do seu bairro. O taxi dog deste pet shop não busca no bairro Vila Assunção, "
        "onde fica o endereço Vila." in texto
    )
    assert (
        "Fora da área. O taxi dog deste pet shop busca por bairro, e o endereço Rua do Tutor, 10 está sem bairro."
        in texto
    )


@pytest.mark.django_db
def test_so_com_endereco_fora_do_bairro_o_taxi_dog_aparece_desativado_e_a_loja_continua(loja):
    """Mock 10, decisão de 10/12/2026: sem endereço na área, a opção do taxi dog
    aparece desativada — o padrão do `marca-identidade.md` §7.5 (cadeado, borda
    tracejada em `text-muted`, fundo `surface`, texto em `text-main`, nunca
    esmaecer) —, o motivo vem embaixo e *"Eu levo até a loja"* continua marcado."""
    _so_com(loja, loja.na_vila)
    _no_carrinho(loja, loja.pet)

    html = _pagina(loja)

    secao = _secao(html)
    opcao = _taxi_dog_desativado(secao)
    assert "Taxi dog · busca e entrega R$ 40,00" in _texto(opcao)
    classes = re.search(r'class="([^"]*)"', opcao).group(1).split()
    for classe in ("border-dashed", "border-text-muted", "bg-surface", "text-text-main"):
        assert classe in classes
    assert "data-cadeado" in opcao
    assert "opacity" not in secao and "bg-border" not in secao  # §7.5: nunca esmaecer
    texto = _texto(secao)
    assert "Eu levo até a loja" in texto
    motivo = (
        "Taxi dog fora do seu bairro. O taxi dog deste pet shop não busca no bairro Vila Assunção, "
        "onde fica o endereço Vila."
    )
    assert motivo in texto
    assert texto.index("Taxi dog · busca e entrega") < texto.index(motivo)  # o motivo vem embaixo
    # Para finalizar, o tutor preenche o endereço onde quer o atendimento — a saída
    # vem depois do motivo (decisão de 10/12/2026, G118).
    assert f'href="{_base(loja)}/carrinho/endereco/novo/"' in secao
    assert texto.index(motivo) < texto.index("Adicionar endereço")
    assert "Escolher horário" in html


@pytest.mark.django_db
def test_so_com_endereco_sem_bairro_mostra_fora_da_area_e_a_loja_continua(loja):
    """*"Meu bairro não está na lista"* (T-062): a região é a cidade, e o taxi dog
    busca por bairro (`modelagem-dados.md` §3.8.1)."""
    _so_com(loja, loja.sem_bairro)
    _no_carrinho(loja, loja.pet)

    secao = _secao(_pagina(loja))

    _taxi_dog_desativado(secao)
    texto = _texto(secao)
    assert "Eu levo até a loja" in texto
    assert "Fora da área. O taxi dog deste pet shop busca por bairro, e o endereço Rua do Tutor, 10 está sem bairro." in texto


@pytest.mark.django_db
def test_endereco_em_bairro_inativo_da_area_conta_como_fora(loja):
    """O Centro saiu (desativado); o Jardim segue na área, então o pet shop oferece."""
    _so_com(loja, loja.casa)
    Regiao.objects.filter(pk=loja.centro.pk).update(ativa=False)
    _no_carrinho(loja, loja.pet)

    secao = _secao(_pagina(loja))

    _taxi_dog_desativado(secao)
    assert "não busca no bairro Centro, onde fica o endereço Casa." in _texto(secao)


@pytest.mark.django_db
def test_sem_endereco_o_taxi_dog_existe_e_o_botao_fica_desativado(loja):
    """Primeira reserva sem endereço (§17.11.2): o taxi dog pode ser escolhido, e o
    botão diz o que falta. *"Adicionar endereço"* é a T-062."""
    _so_com(loja)
    _no_carrinho(loja, loja.pet)
    secao = _secao(_pagina(loja))
    assert 'name="taxi_dog" value="1"' in secao
    assert "data-taxi-dog-desativado" not in secao  # sem endereço nenhum, a opção vale
    assert "<form" in secao

    _ida_e_volta(loja, True)
    html = _pagina(loja)

    rodape = html.split('id="rodape"', 1)[1]
    assert "Falta o endereço do atendimento." in _texto(rodape)
    assert f'href="{_base(loja)}/horario/"' not in html
    assert re.search(r"<button[^>]*disabled[^>]*>", rodape)


@pytest.mark.django_db
def test_sem_endereco_padrao_na_area_nada_vem_marcado(loja):
    """Endereço errado leva o motorista à casa errada: sem padrão na área, o
    tutor escolhe (`docs/mocks/carrinho.html` 17)."""
    Endereco.objects.filter(pk=loja.casa.pk).update(padrao=False)
    _no_carrinho(loja, loja.pet)
    _ida_e_volta(loja, True)

    html = _pagina(loja)
    assert not re.search(r'name="endereco"[^>]*checked', _secao(html))
    assert "Falta escolher o endereço do atendimento." in _texto(html.split('id="rodape"', 1)[1])

    _ida_e_volta(loja, True, loja.casa)
    html = _pagina(loja)
    assert re.search(rf'name="endereco" value="{loja.casa.uuid}"[^>]*checked', _secao(html))
    assert f'href="{_base(loja)}/horario/"' in html


@pytest.mark.django_db
def test_endereco_de_outro_tutor_e_404_e_nada_muda(loja):
    """§16.1 — o id do endereço de outra pessoa não entra na sessão."""
    outro = PerfilCliente.objects.create(
        user=get_user_model().objects.create_user(username="vizinha"), telefone="11977776666"
    )
    da_vizinha = endereco_em(outro, loja.centro, apelido="Casa da vizinha")
    _no_carrinho(loja, loja.pet)

    resposta = _ida_e_volta(loja, True, da_vizinha)

    assert resposta.status_code == 404
    estado = loja.client.session[f"carrinho:{loja.fornecedor.uuid}"]
    assert "endereco" not in estado and not estado.get("taxi_dog")
    html = _pagina(loja)
    assert re.search(r'name="taxi_dog" value="0"[^>]*checked', _secao(html))
    assert "Casa da vizinha" not in html


@pytest.mark.django_db
def test_htmx_recebe_hx_redirect_para_o_carrinho_inteiro(loja):
    """A opção muda endereços, total e botão — e o aviso de horário perdido precisa
    da página: o HTMX navega para o carrinho, em vez de trocar um pedaço."""
    _no_carrinho(loja, loja.pet)

    resposta = loja.client.post(f"{_base(loja)}/carrinho/ida-e-volta/", {"taxi_dog": "1"}, HTTP_HX_REQUEST="true")

    assert resposta.status_code == 200
    assert resposta["HX-Redirect"] == f"{_base(loja)}/carrinho/"
    assert loja.client.session[f"carrinho:{loja.fornecedor.uuid}"]["taxi_dog"] is True


@pytest.mark.django_db
def test_o_formulario_dispara_ao_mudar_e_tem_saida_sem_javascript(loja):
    _no_carrinho(loja, loja.pet)

    secao = _secao(_pagina(loja))

    assert f'hx-post="{_base(loja)}/carrinho/ida-e-volta/"' in secao
    assert 'hx-trigger="change"' in secao
    assert "<noscript>" in secao


@pytest.mark.django_db
@pytest.mark.parametrize("valor", ["", "2", "sim", None])
def test_opcao_que_nao_e_zero_nem_um_e_404(loja, valor):
    dados = {} if valor is None else {"taxi_dog": valor}

    resposta = loja.client.post(f"{_base(loja)}/carrinho/ida-e-volta/", dados)

    assert resposta.status_code == 404


# ─── O total que o HTMX troca ───


@pytest.mark.django_db
def test_o_rodape_do_htmx_traz_a_linha_do_taxi_dog(loja):
    _no_carrinho(loja, loja.pet)
    _ida_e_volta(loja, True)

    resposta = loja.client.post(
        f"{_base(loja)}/carrinho/pets/{loja.pet.uuid}/", {"servico": [loja.banho.pk]}, HTTP_HX_REQUEST="true"
    )

    assert "Taxi dog (busca e entrega) R$ 40,00 Total R$ 130,00" in _texto(resposta.content.decode())


# ─── A antecedência na grade e o horário escolhido ───


def _horario(loja, dia=HOJE):
    resposta = loja.client.get(f"{_base(loja)}/horario/", {"dia": dia.isoformat()}, follow=True)
    assert resposta.status_code == 200
    return resposta.content.decode()


def _escolher(loja, inicio):
    return loja.client.post(
        f"{_base(loja)}/horario/", {"inicio": _utc(inicio), "arranjo": "so", "pet": [loja.pet.uuid]}
    )


@pytest.mark.django_db
def test_a_grade_com_taxi_dog_comeca_depois_do_deslocamento(loja):
    """Às 9h: sem taxi dog, 9h30; com taxi dog, 30 + 20 min → 10h (§3.5.7)."""
    _no_carrinho(loja, loja.pet)

    sem = _horario(loja)
    _ida_e_volta(loja, True)
    com = _horario(loja)

    assert f'data-inicio="{_utc(_local(9, 30))}"' in sem
    assert f'data-inicio="{_utc(_local(9, 30))}"' not in com
    assert f'data-inicio="{_utc(_local(10))}"' in com


@pytest.mark.django_db
def test_trocar_para_taxi_dog_derruba_o_horario_que_ficou_dentro_da_antecedencia(loja):
    _no_carrinho(loja, loja.pet)
    _escolher(loja, _local(9, 30))
    assert loja.client.session[f"carrinho:{loja.fornecedor.uuid}"].get("escolha")

    resposta = _ida_e_volta(loja, True)

    assert "escolha" not in loja.client.session[f"carrinho:{loja.fornecedor.uuid}"]
    mensagens = [str(m) for m in resposta.wsgi_request._messages]
    assert MENSAGEM_ESCOLHA_PERDIDA in mensagens


@pytest.mark.django_db
def test_controle_trocar_para_taxi_dog_mantem_o_horario_que_continua_valendo(loja):
    _no_carrinho(loja, loja.pet)
    _escolher(loja, _local(10))

    _ida_e_volta(loja, True)

    assert loja.client.session[f"carrinho:{loja.fornecedor.uuid}"].get("escolha")


@pytest.mark.django_db
def test_horario_com_taxi_dog_sem_endereco_volta_ao_carrinho(loja):
    _so_com(loja)
    _no_carrinho(loja, loja.pet)
    _ida_e_volta(loja, True)

    resposta = loja.client.get(f"{_base(loja)}/horario/")

    assert resposta.status_code == 302
    assert resposta["Location"] == f"{_base(loja)}/carrinho/"


@pytest.mark.django_db
def test_confirmar_mostra_o_taxi_dog_e_onde_buscar(loja):
    _no_carrinho(loja, loja.pet)
    _ida_e_volta(loja, True)
    _escolher(loja, _local(10))

    resposta = loja.client.get(f"{_base(loja)}/confirmar/")

    assert resposta.status_code == 200
    texto = _texto(resposta.content.decode())
    assert "Taxi dog (busca e entrega) R$ 40,00" in texto
    assert "Buscar e entregar em Casa · Rua do Tutor, 10" in texto


@pytest.mark.django_db
def test_controle_confirmar_sem_taxi_dog_nao_fala_em_taxi_dog(loja):
    _no_carrinho(loja, loja.pet)
    _escolher(loja, _local(10))

    resposta = loja.client.get(f"{_base(loja)}/confirmar/")

    assert resposta.status_code == 200
    assert "taxi dog" not in _texto(resposta.content.decode()).lower()


@pytest.mark.django_db
@pytest.mark.parametrize("taxi_dog, guarda", [(True, False), (False, True)])
def test_post_de_horario_dentro_da_antecedencia_do_taxi_dog_e_recusado(loja, taxi_dog, guarda):
    """Grade velha em outra aba: o 9h30 que a grade sem taxi dog mostrava chega por
    POST depois de o taxi dog ser ligado — recusado com aviso. Controle: sem taxi
    dog, o mesmo POST guarda."""
    _no_carrinho(loja, loja.pet)
    _ida_e_volta(loja, taxi_dog)

    resposta = _escolher(loja, _local(9, 30))

    assert bool(loja.client.session[f"carrinho:{loja.fornecedor.uuid}"].get("escolha")) is guarda
    mensagens = [str(m) for m in resposta.wsgi_request._messages]
    assert (MENSAGEM_HORARIO_PERDIDO in mensagens) is not guarda


@pytest.mark.django_db
def test_confirmar_com_taxi_dog_incluso_diz_incluso(loja):
    declarar(loja.fornecedor, INCLUSO)
    _no_carrinho(loja, loja.pet)
    _ida_e_volta(loja, True)
    _escolher(loja, _local(10))

    html = loja.client.get(f"{_base(loja)}/confirmar/").content.decode()

    assert "Taxi dog (busca e entrega) Incluso" in _texto(html)
    assert "R$ 0,00" not in html


@pytest.mark.django_db
@pytest.mark.parametrize("taxi_dog, ultimo_minuto", [(True, 10), (False, 30)])
def test_a_grade_tem_a_borda_inclusiva_do_checkout(loja, taxi_dog, ultimo_minuto):
    """A borda da grade, de minuto a minuto, para o início das 10h: com taxi dog (30 +
    20 min) ele está na grade até 9h10 e sai às 9h11; sem taxi dog, até 9h30 e sai às
    9h31. É a mesma borda do checkout (`test_taxi_dog.py`)."""
    _no_carrinho(loja, loja.pet)
    _ida_e_volta(loja, taxi_dog)
    dez_horas = f'data-inicio="{_utc(_local(10))}"'

    loja.relogio.momento = _local(9, ultimo_minuto)
    assert dez_horas in _horario(loja)

    loja.relogio.momento = _local(9, ultimo_minuto + 1)
    assert dez_horas not in _horario(loja)


@pytest.mark.django_db
def test_confirmar_relê_o_horario_com_a_antecedencia_do_taxi_dog(loja):
    """O horário de 10h escolhido às 9h, com taxi dog, cai às 9h11 — o `confirmar`
    relê com o deslocamento e não mostra mais a escolha."""
    _no_carrinho(loja, loja.pet)
    _ida_e_volta(loja, True)
    _escolher(loja, _local(10))
    assert loja.client.get(f"{_base(loja)}/confirmar/").status_code == 200

    loja.relogio.momento = _local(9, 11)
    resposta = loja.client.get(f"{_base(loja)}/confirmar/")

    assert resposta.status_code == 302
    assert resposta["Location"] == f"{_base(loja)}/horario/"


@pytest.mark.django_db
def test_controle_sem_taxi_dog_o_horario_de_10h_continua_valendo_as_9h11(loja):
    _no_carrinho(loja, loja.pet)
    _escolher(loja, _local(10))

    loja.relogio.momento = _local(9, 11)

    assert loja.client.get(f"{_base(loja)}/confirmar/").status_code == 200


@pytest.mark.django_db
def test_com_taxi_dog_e_sem_endereco_post_do_horario_e_confirmar_voltam_ao_carrinho(loja):
    _so_com(loja)
    _no_carrinho(loja, loja.pet)
    _ida_e_volta(loja, True)

    post = _escolher(loja, _local(10))
    confirmar = loja.client.get(f"{_base(loja)}/confirmar/")

    assert post.status_code == 302 and post["Location"] == f"{_base(loja)}/carrinho/"
    assert "escolha" not in loja.client.session[f"carrinho:{loja.fornecedor.uuid}"]
    assert confirmar.status_code == 302 and confirmar["Location"] == f"{_base(loja)}/carrinho/"


@pytest.mark.django_db
def test_o_proximo_dia_com_vaga_usa_a_antecedencia_do_taxi_dog(loja):
    """Às 16h20 de hoje: sem taxi dog ainda cabe o banho das 17h (mínima 16h50); com
    taxi dog a mínima é 17h10, hoje não tem mais vaga, e a grade abre em 21/09."""
    _no_carrinho(loja, loja.pet)
    loja.relogio.momento = _local(16, 20)

    sem = loja.client.get(f"{_base(loja)}/horario/", follow=True).content.decode()
    _ida_e_volta(loja, True)
    com = loja.client.get(f"{_base(loja)}/horario/", follow=True).content.decode()

    assert f'data-inicio="{_utc(_local(17))}"' in sem
    assert f'data-inicio="{_utc(_local(17))}"' not in com
    assert f'data-inicio="{_utc(_local(9, dia=datetime.date(2026, 9, 21)))}"' in com


# ─── O pedido guardado deixa de valer (T-087, G103 (c)) ───
#
# Perder o taxi dog está certo — carrinho em curso é reserva nova (§17.11.19 item 28);
# calado, não (§4.23): com o checkout ligado, a reserva nasceria sem taxi dog e o tutor
# ficaria esperando em casa. O aviso diz o motivo, uma vez, e o pedido sai da sessão.

def _sessao(loja):
    return loja.client.session.get(f"carrinho:{loja.fornecedor.uuid}", {})


@pytest.mark.django_db
@pytest.mark.parametrize("caso, aviso", CASOS_QUE_DEIXAM_DE_VALER)
def test_taxi_dog_que_deixou_de_valer_sai_do_total_e_da_grade(loja, caso, aviso):
    """O carrinho relê tudo: sem taxi dog de verdade, nada de R$ 40,00 no total, e a
    grade volta à antecedência de 30 min — com o aviso do motivo, e o pedido sai da
    sessão (se o pet shop voltar a oferecer, o taxi dog não volta escolhido)."""
    _no_carrinho(loja, loja.pet)
    _ida_e_volta(loja, True)
    controle = _pagina(loja)
    assert "Taxi dog (busca e entrega)" in _rodape(controle)  # controle
    assert "O taxi dog saiu" not in _texto(controle)

    deixar_de_valer(loja, caso)

    html = _pagina(loja)
    assert aviso in _texto(html)
    assert _sessao(loja).get("taxi_dog") is False
    assert _rodape(html).startswith("Total R$ 90,00 Escolher horário")
    assert f'data-inicio="{_utc(_local(9, 30))}"' in _horario(loja)
    assert "O taxi dog saiu" not in _texto(_pagina(loja))  # uma vez só


@pytest.mark.django_db
def test_com_o_endereco_da_area_apagado_o_aviso_vem_com_o_taxi_dog_desativado(loja):
    """Decisão de 10/12/2026: o pet shop segue oferecendo, e só o endereço saiu —
    junto com o aviso da T-087, a opção do taxi dog fica na tela, desativada, com o
    motivo do endereço que sobrou embaixo."""
    _no_carrinho(loja, loja.pet)
    _ida_e_volta(loja, True)

    deixar_de_valer(loja, "endereco_da_area_apagado")

    html = _pagina(loja)
    assert MENSAGEM_TAXI_DOG_SEM_ENDERECO_NA_AREA in _texto(html)
    secao = _secao(html)
    _taxi_dog_desativado(secao)
    assert "não busca no bairro Vila Assunção, onde fica o endereço Vila." in _texto(secao)


@pytest.mark.django_db
@pytest.mark.parametrize("caso, aviso", CASOS_QUE_DEIXAM_DE_VALER)
def test_a_grade_tambem_avisa_quando_e_a_primeira_pagina_depois_da_mudanca(loja, caso, aviso):
    """Quem cai direto na grade (aba aberta, botão de voltar) não perde o aviso: a
    página cheia em que ele chegar primeiro diz o motivo e zera o pedido."""
    _no_carrinho(loja, loja.pet)
    _ida_e_volta(loja, True)

    deixar_de_valer(loja, caso)

    html = _horario(loja)
    assert aviso in _texto(html)
    assert f'data-inicio="{_utc(_local(9, 30))}"' in html
    assert _sessao(loja).get("taxi_dog") is False
    assert aviso not in _texto(_horario(loja))  # uma vez só


@pytest.mark.django_db
@pytest.mark.parametrize("caso, aviso", CASOS_QUE_DEIXAM_DE_VALER)
def test_confirmar_com_taxi_dog_que_deixou_de_valer_avisa_e_mostra_o_total_sem_ele(loja, caso, aviso):
    _no_carrinho(loja, loja.pet)
    _ida_e_volta(loja, True)
    _escolher(loja, _local(10))
    antes = _texto(loja.client.get(f"{_base(loja)}/confirmar/").content.decode())
    assert "Taxi dog (busca e entrega) R$ 40,00" in antes  # controle
    assert "O taxi dog saiu" not in antes

    deixar_de_valer(loja, caso)
    resposta = loja.client.get(f"{_base(loja)}/confirmar/")

    assert resposta.status_code == 200
    texto = _texto(resposta.content.decode())
    assert aviso in texto
    assert "Taxi dog (busca e entrega)" not in texto
    assert "Buscar e entregar em" not in texto
    assert "Total R$ 90,00" in texto
    assert _sessao(loja).get("taxi_dog") is False
    assert aviso not in _texto(loja.client.get(f"{_base(loja)}/confirmar/").content.decode())  # uma vez só


@pytest.mark.django_db
def test_htmx_do_bloco_com_taxi_dog_que_deixou_de_valer_recarrega_a_pagina(loja):
    """O total que o HTMX troca perderia os R$ 40,00 sem dizer por quê: o aviso precisa
    da página, como na troca da opção."""
    _no_carrinho(loja, loja.pet)
    _ida_e_volta(loja, True)
    declarar(loja.fornecedor, NAO_OFERECE)

    resposta = loja.client.post(
        f"{_base(loja)}/carrinho/pets/{loja.pet.uuid}/", {"servico": [loja.banho.pk]}, HTTP_HX_REQUEST="true"
    )

    assert resposta["HX-Redirect"] == f"{_base(loja)}/carrinho/"
    assert MENSAGEM_TAXI_DOG_NAO_OFERECE in _texto(_pagina(loja))


@pytest.mark.django_db
def test_htmx_do_bloco_com_endereco_que_saiu_da_area_tambem_recarrega_a_pagina(loja):
    """O endereço da busca trocaria calado no próximo carrinho inteiro: o HTMX navega para
    ele, e o aviso sai lá. Controle do HTMX que devolve o fragmento:
    `test_o_rodape_do_htmx_traz_a_linha_do_taxi_dog`."""
    trabalho = _trabalho(loja)
    _no_carrinho(loja, loja.pet)
    _ida_e_volta(loja, True, trabalho)
    Regiao.objects.filter(pk=loja.jardim.pk).update(ativa=False)

    resposta = loja.client.post(
        f"{_base(loja)}/carrinho/pets/{loja.pet.uuid}/", {"servico": [loja.banho.pk]}, HTTP_HX_REQUEST="true"
    )

    assert resposta["HX-Redirect"] == f"{_base(loja)}/carrinho/"
    assert "não busca no endereço Trabalho" in _texto(_pagina(loja))


@pytest.mark.django_db
@pytest.mark.parametrize("taxi_dog, avisa", [(True, True), (False, False)])
def test_pedir_taxi_dog_numa_pagina_velha_avisa_o_motivo(loja, taxi_dog, avisa):
    """A página ainda mostrava o taxi dog; o pet shop deixou de oferecer antes do toque.
    O pedido não fica guardado (T-011) e o tutor sabe por quê. Controle: quem escolhe
    *"Eu levo até a loja"* não recebe aviso nenhum."""
    _no_carrinho(loja, loja.pet)
    declarar(loja.fornecedor, NAO_OFERECE)

    resposta = _ida_e_volta(loja, taxi_dog)

    mensagens = [str(m) for m in resposta.wsgi_request._messages]
    assert (MENSAGEM_TAXI_DOG_NAO_OFERECE in mensagens) is avisa
    assert _sessao(loja).get("taxi_dog") is False


@pytest.mark.django_db
def test_pedir_taxi_dog_numa_pagina_velha_sem_endereco_na_area_diz_esse_motivo(loja):
    """O outro motivo: o tutor apagou a Casa noutra aba e sobraram só endereços fora."""
    _no_carrinho(loja, loja.pet)
    _so_com(loja, loja.na_vila)

    resposta = _ida_e_volta(loja, True)

    mensagens = [str(m) for m in resposta.wsgi_request._messages]
    assert mensagens == [MENSAGEM_TAXI_DOG_SEM_ENDERECO_NA_AREA]
    assert _sessao(loja).get("taxi_dog") is False


@pytest.mark.django_db
def test_pet_movel_nao_recebe_aviso_de_taxi_dog(loja):
    """O Pet Móvel não tem taxi dog: nem o POST forjado nem um pedido velho na sessão
    viram o texto do pet shop (o endereço que sai da área do móvel é a G117)."""
    movel = loja.fornecedor_a_movel
    sessao = loja.client.session
    sessao[f"carrinho:{movel.uuid}"] = {"pets": [], "taxi_dog": True}
    sessao.save()

    pagina = _texto(_pagina(loja, movel))
    post = loja.client.post(f"{_base(loja, movel)}/carrinho/ida-e-volta/", {"taxi_dog": "1"})

    assert "O taxi dog saiu" not in pagina
    assert [str(m) for m in post.wsgi_request._messages] == []
    # Controle: o mesmo pedido velho na sessão do Pet Shop avisa.
    deixar_de_valer(loja, "deixou_de_oferecer")
    sessao = loja.client.session
    sessao[f"carrinho:{loja.fornecedor.uuid}"] = {"pets": [], "taxi_dog": True}
    sessao.save()
    assert MENSAGEM_TAXI_DOG_NAO_OFERECE in _texto(_pagina(loja))


# ─── O endereço marcado sai da área, e o taxi dog continua (T-087) ───


def _trabalho(loja):
    """Um segundo endereço na área — no Jardim, sem ser o padrão."""
    return endereco_em(loja.cliente, loja.jardim, apelido="Trabalho", logradouro="Rua do Trabalho", numero="20")


def _marcado(secao, endereco):
    return re.search(rf'name="endereco" value="{endereco.uuid}"[^>]*checked', secao) is not None


@pytest.mark.django_db
def test_endereco_marcado_que_sai_da_area_troca_para_o_padrao_com_aviso(loja):
    trabalho = _trabalho(loja)
    _no_carrinho(loja, loja.pet)
    _ida_e_volta(loja, True, trabalho)
    controle = _pagina(loja)
    assert _marcado(_secao(controle), trabalho)  # controle: no Jardim, ainda na área
    assert "não busca no endereço" not in _texto(controle)

    Regiao.objects.filter(pk=loja.jardim.pk).update(ativa=False)

    html = _pagina(loja)
    aviso = "O taxi dog deste pet shop não busca no endereço Trabalho. A busca e entrega fica no endereço Casa."
    assert aviso in _texto(html)
    assert _marcado(_secao(html), loja.casa)
    assert _sessao(loja).get("endereco") == loja.casa.pk
    assert _sessao(loja).get("taxi_dog") is True  # o taxi dog continua
    assert "não busca no endereço Trabalho" not in _texto(_pagina(loja))  # uma vez só


@pytest.mark.django_db
def test_endereco_marcado_que_sai_da_area_sem_padrao_na_area_pede_para_escolher(loja):
    trabalho = _trabalho(loja)
    Endereco.objects.filter(pk=loja.casa.pk).update(padrao=False)
    _no_carrinho(loja, loja.pet)
    _ida_e_volta(loja, True, trabalho)

    Regiao.objects.filter(pk=loja.jardim.pk).update(ativa=False)

    html = _pagina(loja)
    texto = _texto(html)
    assert (
        "O taxi dog deste pet shop não busca no endereço Trabalho. Escolha outro endereço para a busca e entrega."
        in texto
    )
    assert not _marcado(_secao(html), loja.casa)
    assert "Falta escolher o endereço do atendimento." in _rodape(html)
    assert "endereco" not in _sessao(loja)


@pytest.mark.django_db
def test_endereco_marcado_apagado_pelo_tutor_cai_no_padrao_sem_aviso(loja):
    """Foi o próprio tutor que apagou, e não há mais nome para dizer: vale o padrão."""
    trabalho = _trabalho(loja)
    _no_carrinho(loja, loja.pet)
    _ida_e_volta(loja, True, trabalho)

    Endereco.objects.filter(pk=trabalho.pk).delete()

    html = _pagina(loja)
    assert _marcado(_secao(html), loja.casa)
    assert "não busca no endereço" not in _texto(html)


@pytest.mark.django_db
def test_endereco_fora_guardado_sem_taxi_dog_nao_avisa(loja):
    """Quem vai levar até a loja não precisa saber onde o taxi dog buscaria: o endereço
    guardado fora da área (o da busca, por exemplo) não dá aviso. Controle: o mesmo
    endereço, com o taxi dog escolhido, avisa e a busca fica na Casa."""
    _no_carrinho(loja, loja.pet)
    _ida_e_volta(loja, False, loja.na_vila)

    assert "não busca no endereço" not in _texto(_pagina(loja))
    assert _sessao(loja).get("endereco") == loja.na_vila.pk

    _ida_e_volta(loja, True)
    html = _pagina(loja)
    assert "O taxi dog deste pet shop não busca no endereço Vila. A busca e entrega fica no endereço Casa." in _texto(
        html
    )
    assert _marcado(_secao(html), loja.casa)


@pytest.mark.django_db
def test_endereco_fora_da_area_mandado_no_post_nao_vira_o_endereco_do_taxi_dog(loja):
    """Formulário forjado ou velho: o endereço é do tutor (não é 404), mas fora da
    área não é marcado — vale o padrão da área."""
    _no_carrinho(loja, loja.pet)

    resposta = _ida_e_volta(loja, True, loja.na_vila)

    assert resposta.status_code == 302
    secao = _secao(_pagina(loja))
    assert f'name="endereco" value="{loja.na_vila.uuid}"' not in secao
    assert re.search(rf'name="endereco" value="{loja.casa.uuid}"[^>]*checked', secao)


@pytest.mark.django_db
def test_pedir_taxi_dog_a_quem_nao_oferece_nao_fica_guardado(loja):
    """Se o pet shop passar a oferecer depois, o taxi dog não pode vir escolhido sem o
    tutor ter escolhido."""
    declarar(loja.fornecedor, NAO_OFERECE)
    _no_carrinho(loja, loja.pet)

    _ida_e_volta(loja, True)
    declarar(loja.fornecedor, COM_TAXA, 4000)

    secao = _secao(_pagina(loja))
    assert re.search(r'name="taxi_dog" value="0"[^>]*checked', secao)


@pytest.mark.django_db
def test_area_de_outro_pet_shop_nao_faz_este_oferecer(loja):
    """Isolamento: o bairro declarado pelo B Fixo não vale para o A Fixo."""
    AtendimentoRegiao.objects.filter(fornecedor=loja.fornecedor).delete()
    declarar(loja.fornecedor_b_fixo, COM_TAXA, 5000)
    AtendimentoRegiao.objects.create(
        fornecedor=loja.fornecedor_b_fixo, regiao=loja.centro, tipo=AtendimentoRegiao.Tipo.TAXI_DOG
    )
    _no_carrinho(loja, loja.pet)

    html = _pagina(loja)
    assert "Ida e volta" not in html
    # Controle: o carrinho do A está montado, e a área do B é válida — o B oferece.
    assert _rodape(html).startswith("Total R$ 90,00")
    assert area_de_taxi_dog(loja.fornecedor_b_fixo) == {loja.centro.pk}


# ─── P5 — a pergunta da volta (G58, T-030 · `carrinho.html` 9 e 11) ───


@pytest.mark.django_db
def test_p5_a_pergunta_so_aparece_com_dois_pets_e_taxi_dog(loja):
    _no_carrinho(loja, loja.pet)
    _ida_e_volta(loja, True)
    assert "data-volta-dos-pets" not in _pagina(loja)  # um pet só

    _no_carrinho(loja, loja.mel)
    secao = _secao(_pagina(loja))
    assert "Na volta, se um pet ficar pronto muito antes do outro" in _texto(secao)
    assert re.search(r'name="volta_dos_pets" value="JUNTOS"[^>]*checked', secao)  # o padrão vem marcado

    _ida_e_volta(loja, False)
    assert "data-volta-dos-pets" not in _pagina(loja)  # sem taxi dog


@pytest.mark.django_db
def test_p5_a_resposta_fica_guardada_e_vai_para_a_reserva(loja):
    from agendamentos.carrinho import montar
    from agendamentos.models import VoltaDosPets

    _no_carrinho(loja, loja.pet, loja.mel)
    resposta = loja.client.post(
        f"{_base(loja)}/carrinho/ida-e-volta/", {"taxi_dog": "1", "volta_dos_pets": "SEPARADO"}
    )
    assert resposta.status_code == 302
    assert re.search(r'name="volta_dos_pets" value="SEPARADO"[^>]*checked', _secao(_pagina(loja)))
    sessao = loja.client.session
    perfil = PerfilCliente.objects.get(user=loja.cliente.user)
    assert montar(sessao, loja.fornecedor, perfil).volta_dos_pets == VoltaDosPets.SEPARADO

    assert loja.client.post(f"{_base(loja)}/carrinho/ida-e-volta/", {"taxi_dog": "1", "volta_dos_pets": "X"}).status_code == 404
