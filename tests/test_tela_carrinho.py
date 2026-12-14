"""Tela do carrinho (E3.5 C3, §17.2) — o que só aparece no HTML: "Incluso" e nunca
"R$ 0,00" (`catalogo-servicos.md` §5.3), total que bate com a composição, caixa
de observação pré-preenchida (§6.2), recusa da composição como mensagem no bloco
e nunca 500, pet de outro tutor como 404 (§16.1). O estado vive na sessão."""

import datetime
import html as html_stdlib
import re
from importlib import import_module
from types import SimpleNamespace

import pytest
from django.apps import apps
from django.contrib.auth import get_user_model
from django.utils.html import escape

from catalogo.models import AplicabilidadeServico, ItemCatalogo, PrecoServico, Servico
from catalogo.services import compor_atendimento, servicos_nao_oferecidos, servicos_oferecidos
from contas.models import PerfilCliente
from fornecedores.models import Fornecedor
from nucleo.parametros import parametro
from nucleo.services import ReservaInvalida
from nucleo.templatetags.apresentacao import reais
from nucleo.tempo import hoje_parede, instante_local
from pets.models import Pet, Raca
from pets.services import SexoInvalido, criar_pet
from tests.apoio_agenda import criar_agendamento
from tests.apoio_ids import IDS_INVALIDOS


@pytest.fixture
def cesta(agenda, relogio, client):
    """Em cima de `agenda`: o tutor com o Thor (Labrador, CAO·GRANDE·CURTO) e a
    Mel (Shih Tzu, 8 kg, CAO·PEQUENO·LONGO). O móvel da empresa A vende banho e
    corte de unhas — o corte é INCLUSO no banho para o Thor, com preço avulso
    de R$ 30 quando vem sozinho (§5.2); a Mel só tem banho."""
    a = agenda
    banho = Servico.objects.get(slug="banho")
    unhas = Servico.objects.get(slug="corte-unhas")
    item_banho = ItemCatalogo.objects.create(fornecedor=a.fornecedor_a_movel, servico=banho)
    item_unhas = ItemCatalogo.objects.create(fornecedor=a.fornecedor_a_movel, servico=unhas, incluido_em=banho)

    def celula(item, porte, pelagem, modo, preco):
        PrecoServico.objects.create(
            item_catalogo=item,
            especie="CAO",
            porte=porte,
            pelagem=pelagem,
            modo=modo,
            preco_centavos=preco,
            duracao_minutos=60,
        )

    celula(item_banho, "GRANDE", "CURTO", PrecoServico.Modo.COBRADO, 9000)
    celula(item_unhas, "GRANDE", "CURTO", PrecoServico.Modo.INCLUSO, 3000)
    celula(item_banho, "PEQUENO", "LONGO", PrecoServico.Modo.COBRADO, 11000)

    mel = criar_pet(
        cliente=a.cliente,
        nome="Mel",
        especie="CAO",
        raca=Raca.objects.get(nome="Shih Tzu", especie="CAO"),
        peso_kg="8.00",
        data_nascimento=datetime.date(2022, 1, 1),
    )
    # O endereço do tutor é o padrão — o primeiro endereço salvo vira o padrão (T-062), e
    # sem padrão o carrinho do Pet Móvel não marca nenhum (`docs/arch/telas.md` §17.11.8).
    a.endereco.padrao = True
    a.endereco.save(update_fields=["padrao"])
    client.force_login(a.cliente.user)
    return SimpleNamespace(**vars(a), client=client, banho=banho, unhas=unhas, mel=mel, fornecedor=a.fornecedor_a_movel)


def _base(fornecedor):
    return f"/fornecedores/{fornecedor.uuid}"


def _carrinho(fornecedor):
    return f"{_base(fornecedor)}/carrinho/"


def _adicionar(cesta, pet, fornecedor=None):
    fornecedor = fornecedor or cesta.fornecedor
    return cesta.client.post(f"{_carrinho(fornecedor)}pets/", {"pet": pet.uuid})


def _marcar(cesta, pet, servicos=(), observacao=None, fornecedor=None, **extra):
    """O POST do bloco — o que o formulário envia ao mudar uma caixa."""
    fornecedor = fornecedor or cesta.fornecedor
    dados = {"servico": [s.pk for s in servicos]}
    if observacao is not None:
        dados["observacao"] = observacao
    return cesta.client.post(f"{_carrinho(fornecedor)}pets/{pet.uuid}/", dados, **extra)


def _pagina(cesta, fornecedor=None):
    resposta = cesta.client.get(_carrinho(fornecedor or cesta.fornecedor))
    assert resposta.status_code == 200
    return resposta.content.decode()


def _bloco(html, pet):
    """O trecho do bloco de UM pet — cada bloco leva `id="bloco-<uuid>"` (T-081)."""
    inicio = html.index(f'id="bloco-{pet.uuid}"')
    fim = html.find('id="bloco-', inicio + 1)
    return html[inicio:] if fim == -1 else html[inicio:fim]


def _texto(html):
    """O que o tutor lê: sem tags, espaços colapsados."""
    return re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", html)).strip()


def _composicao(cesta, pet, servicos):
    return compor_atendimento(cesta.fornecedor, pet, servicos, hoje_parede())


# ─── "Incluso", nunca "R$ 0,00" ───


@pytest.mark.django_db
def test_incluso_com_o_ancora_no_carrinho_renderiza_incluso_e_nunca_zero(cesta):
    _adicionar(cesta, cesta.pet)
    _marcar(cesta, cesta.pet, [cesta.banho, cesta.unhas])

    html = _pagina(cesta)

    bloco = _bloco(html, cesta.pet)
    assert "Incluso" in bloco
    assert reais(9000) in bloco
    assert "R$ 0,00" not in html


@pytest.mark.django_db
def test_sem_o_ancora_o_mesmo_servico_sai_com_o_preco_avulso(cesta):
    _adicionar(cesta, cesta.pet)
    _marcar(cesta, cesta.pet, [cesta.unhas])

    bloco = _bloco(_pagina(cesta), cesta.pet)

    assert reais(3000) in bloco
    assert "Incluso" not in bloco


# ─── Total ───


@pytest.mark.django_db
def test_total_e_a_soma_das_composicoes_dos_pets(cesta):
    _adicionar(cesta, cesta.pet)
    _adicionar(cesta, cesta.mel)
    _marcar(cesta, cesta.pet, [cesta.banho, cesta.unhas])
    _marcar(cesta, cesta.mel, [cesta.banho])

    esperado = (
        _composicao(cesta, cesta.pet, [cesta.banho, cesta.unhas]).preco_centavos
        + _composicao(cesta, cesta.mel, [cesta.banho]).preco_centavos
    )
    html = _pagina(cesta)

    assert esperado == 9000 + 11000  # o corte do Thor é incluso: não soma
    assert f"Total {reais(esperado)}" in _texto(html.split('id="rodape"')[1])


# ─── Cabeçalho do bloco e caixa de observação ───


@pytest.mark.django_db
def test_cabecalho_do_bloco_leva_nome_raca_porte_com_peso_e_pelagem(cesta):
    _adicionar(cesta, cesta.mel)

    assert "Mel · Shih Tzu · Pequeno (8 kg) · pelo longo" in _texto(_bloco(_pagina(cesta), cesta.mel))


@pytest.mark.django_db
def test_caixa_vem_preenchida_com_a_ultima_observacao_e_ensina_pelo_exemplo(cesta):
    criar_agendamento(
        cesta,
        instante_local(datetime.date(2026, 8, 2), datetime.time(10)),
        instante_local(datetime.date(2026, 8, 2), datetime.time(11)),
        profissional=cesta.profissional_a,
        observacao_atendimento="tosa bem baixinha",
    )
    _adicionar(cesta, cesta.pet)

    bloco = _bloco(_pagina(cesta), cesta.pet)

    assert "Algo para este atendimento?" in bloco
    assert ">tosa bem baixinha</textarea>" in bloco
    assert 'placeholder="Ex: tosa bem baixinha, deixar a orelha comprida"' in bloco
    assert f'maxlength="{parametro("OBSERVACAO_MAX_CARACTERES")}"' in bloco


@pytest.mark.django_db
def test_caixa_sem_historico_vem_vazia_e_a_linha_da_data_nao_existe_ainda(cesta):
    _adicionar(cesta, cesta.pet)

    bloco = _bloco(_pagina(cesta), cesta.pet)

    assert "></textarea>" in bloco
    assert "repetido" not in bloco  # §6.2: adiada até a data e o status serem fechados


@pytest.mark.django_db
def test_observacao_permanente_aparece_so_para_leitura(cesta):
    Pet.objects.filter(pk=cesta.pet.pk).update(observacoes_permanentes="fica nervoso com secador")
    _adicionar(cesta, cesta.pet)

    bloco = _bloco(_pagina(cesta), cesta.pet)

    assert "Do perfil de Thor: fica nervoso com secador" in bloco
    assert 'name="observacoes_permanentes"' not in bloco


@pytest.mark.django_db
def test_bloco_nao_tem_profissional_van_nem_estrelas(cesta):
    _adicionar(cesta, cesta.pet)
    _marcar(cesta, cesta.pet, [cesta.banho])
    html = _pagina(cesta)

    assert f'id="bloco-{cesta.pet.uuid}"' in html  # controle: há bloco para não ter profissional
    # "A van vai até este endereço." é o texto do endereço do atendimento (T-062,
    # `marca-identidade.md` §6.7) — fala do atendimento, não de qual van atende.
    texto = _texto(html).lower().replace("a van vai até este endereço.", "")
    assert not re.search(r"\b(profissional|van|avalia\w*)\b|★", texto)


@pytest.mark.django_db
def test_observacao_acima_do_limite_nao_e_gravada_e_avisa(cesta):
    limite = parametro("OBSERVACAO_MAX_CARACTERES")
    _adicionar(cesta, cesta.pet)
    _marcar(cesta, cesta.pet, [cesta.banho], observacao="tosa ursinho")

    resposta = _marcar(cesta, cesta.pet, [cesta.banho], observacao="x" * (limite + 1), HTTP_HX_REQUEST="true")

    assert resposta.status_code == 200
    assert str(limite) in resposta.content.decode()
    assert ">tosa ursinho</textarea>" in _bloco(_pagina(cesta), cesta.pet)


@pytest.mark.django_db
def test_quebra_de_linha_do_formulario_conta_como_um_caractere(cesta):
    """O navegador conta a quebra como 1 no `maxlength` mas envia CRLF (2). O que
    ele deixou digitar não pode ser recusado aqui."""
    limite = parametro("OBSERVACAO_MAX_CARACTERES")
    _adicionar(cesta, cesta.pet)
    texto = "a" * (limite // 2 - 1) + "\r\n" + "b" * (limite // 2 - 2) + "\r\n" + "c"

    _marcar(cesta, cesta.pet, [cesta.banho], observacao=texto)

    assert len(texto) > limite >= len(texto.replace("\r\n", "\n"))
    assert "c</textarea>" in _bloco(_pagina(cesta), cesta.pet)


# ─── Recusa da composição: mensagem no bloco, nunca 500 ───


@pytest.mark.django_db
def test_recusa_da_composicao_vira_mensagem_no_bloco(cesta):
    Pet.objects.filter(pk=cesta.pet.pk).update(agressivo=True)
    cesta.pet.refresh_from_db()
    with pytest.raises(ReservaInvalida) as recusa:
        _composicao(cesta, cesta.pet, [cesta.banho])
    _adicionar(cesta, cesta.pet)

    resposta = _marcar(cesta, cesta.pet, [cesta.banho], HTTP_HX_REQUEST="true")
    html = _pagina(cesta)

    assert resposta.status_code == 200
    assert escape(str(recusa.value)) in resposta.content.decode()
    assert escape(str(recusa.value)) in _bloco(html, cesta.pet)
    assert "Escolher horário" not in html


# ─── Fragmento HTMX ───


@pytest.mark.django_db
def test_requisicao_htmx_devolve_so_o_preview_com_o_rodape_fora_de_banda(cesta):
    _adicionar(cesta, cesta.pet)

    resposta = _marcar(cesta, cesta.pet, [cesta.banho, cesta.unhas], HTTP_HX_REQUEST="true")

    corpo = resposta.content.decode()
    assert resposta.status_code == 200
    assert "<html" not in corpo
    assert "Incluso" in corpo
    assert "<textarea" not in corpo  # a caixa fica fora do swap: o que o tutor digita não se perde
    assert 'id="rodape"' in corpo and 'hx-swap-oob="true"' in corpo
    assert "HX-Request" in resposta["Vary"]


@pytest.mark.django_db
def test_formulario_sem_htmx_volta_para_o_carrinho(cesta):
    _adicionar(cesta, cesta.pet)

    resposta = _marcar(cesta, cesta.pet, [cesta.banho])

    assert resposta.status_code == 302
    assert resposta["Location"] == _carrinho(cesta.fornecedor)


@pytest.mark.django_db
def test_bloco_dispara_o_post_ao_mudar_e_a_caixa_fica_fora_do_alvo_do_swap(cesta):
    _adicionar(cesta, cesta.pet)

    bloco = _bloco(_pagina(cesta), cesta.pet)

    assert f'hx-post="{_carrinho(cesta.fornecedor)}pets/{cesta.pet.uuid}/"' in bloco
    assert 'hx-trigger="change"' in bloco
    assert f'hx-target="#preview-{cesta.pet.uuid}"' in bloco
    assert f'id="preview-{cesta.pet.uuid}"' in bloco


# ─── Sobrevive a recarregar ───


@pytest.mark.django_db
def test_carrinho_sobrevive_a_recarregar_a_pagina(cesta):
    _adicionar(cesta, cesta.pet)
    _adicionar(cesta, cesta.mel)
    _marcar(cesta, cesta.pet, [cesta.banho], observacao="deixar a orelha comprida")

    for _ in range(2):
        html = _pagina(cesta)
        assert f'value="{cesta.banho.pk}" checked' in _bloco(html, cesta.pet)
        assert ">deixar a orelha comprida</textarea>" in _bloco(html, cesta.pet)
        assert f'id="bloco-{cesta.mel.uuid}"' in html


@pytest.mark.django_db
def test_carrinho_e_escolha_guardados_continuam_depois_do_login(cesta):
    """A chave da sessão é o `uuid` público (`carrinho:<uuid>`, §4.2) — e o
    login de quem chega anônimo troca a chave da SESSÃO (`cycle_key`), não o
    que ela guarda: carrinho e horário escolhido seguem lá."""
    user = cesta.cliente.user
    user.set_password("senha-de-teste-1")
    user.save()
    cesta.client.logout()
    chave = f"carrinho:{cesta.fornecedor.uuid}"
    escolha = {"parada": 1, "pets": [cesta.pet.pk], "endereco": 1}
    sessao = cesta.client.session
    sessao[chave] = {"pets": [{"pet": cesta.pet.pk, "servicos": [cesta.banho.pk], "observacao": ""}], "escolha": escolha}
    sessao.save()
    antes = cesta.client.session.session_key

    resposta = cesta.client.post("/entrar/", {"username": user.username, "password": "senha-de-teste-1"})

    assert resposta.status_code == 302
    assert cesta.client.session.session_key != antes  # controle: houve login de verdade
    assert cesta.client.session[chave]["escolha"] == escolha
    assert f'value="{cesta.banho.pk}" checked' in _bloco(_pagina(cesta), cesta.pet)


@pytest.mark.django_db
def test_remover_pet_tira_so_aquele_bloco(cesta):
    _adicionar(cesta, cesta.pet)
    _adicionar(cesta, cesta.mel)

    resposta = cesta.client.post(f"{_carrinho(cesta.fornecedor)}pets/{cesta.pet.uuid}/remover/")

    html = _pagina(cesta)
    assert resposta.status_code == 302
    assert f'id="bloco-{cesta.pet.uuid}"' not in html
    assert f'id="bloco-{cesta.mel.uuid}"' in html


@pytest.mark.django_db
def test_carrinho_de_um_fornecedor_nao_aparece_no_de_outro(cesta):
    _adicionar(cesta, cesta.pet)

    assert f'id="bloco-{cesta.pet.uuid}"' in _pagina(cesta)  # controle: no próprio fornecedor ele está
    assert f'id="bloco-{cesta.pet.uuid}"' not in _pagina(cesta, cesta.fornecedor_b_movel)


@pytest.mark.django_db
def test_servico_que_o_fornecedor_nao_oferece_e_descartado(cesta):
    higienica = Servico.objects.get(slug="tosa-higienica")
    _adicionar(cesta, cesta.pet)

    resposta = _marcar(cesta, cesta.pet, [cesta.banho, higienica])

    assert resposta.status_code == 302
    bloco = _bloco(_pagina(cesta), cesta.pet)
    assert f'value="{cesta.banho.pk}" checked' in bloco
    assert f'value="{higienica.pk}"' not in bloco


# ─── Botão "Escolher horário" ───


@pytest.mark.django_db
def test_botao_so_aparece_com_todos_os_pets_compondo(cesta):
    _adicionar(cesta, cesta.pet)
    _adicionar(cesta, cesta.mel)
    _marcar(cesta, cesta.pet, [cesta.banho])

    html = _pagina(cesta)
    assert "Escolher horário" not in html  # a Mel está sem serviço
    assert "Marque pelo menos um serviço" in _bloco(html, cesta.mel)
    assert "Total" not in html

    _marcar(cesta, cesta.mel, [cesta.banho])
    html = _pagina(cesta)
    assert "Escolher horário" in html
    assert f'href="{_base(cesta.fornecedor)}/horario/"' in html


@pytest.mark.django_db
def test_carrinho_vazio_nao_tem_botao_nem_total(cesta):
    html = _pagina(cesta)

    assert "Escolher horário" not in html
    assert "Total" not in html


@pytest.mark.django_db
def test_escolher_horario_com_carrinho_nao_pronto_volta_ao_carrinho(cesta):
    _adicionar(cesta, cesta.pet)

    resposta = cesta.client.get(f"{_base(cesta.fornecedor)}/horario/")

    assert resposta.status_code == 302
    assert resposta["Location"] == _carrinho(cesta.fornecedor)


@pytest.mark.django_db
def test_escolher_horario_com_carrinho_pronto_abre(cesta):
    _adicionar(cesta, cesta.pet)
    _marcar(cesta, cesta.pet, [cesta.banho])

    assert cesta.client.get(f"{_base(cesta.fornecedor)}/horario/").status_code == 200


# ─── Da busca para o carrinho ───


@pytest.mark.django_db
def test_busca_leva_o_pet_e_os_servicos_marcados_para_o_carrinho(cesta):
    pagina_busca = cesta.client.get("/busca/", {"pet": cesta.pet.uuid, "servico": [cesta.banho.pk]})
    card = pagina_busca.content.decode()
    link = html_stdlib.unescape(re.search(r'href="([^"]*/carrinho/\?[^"]*)"', card).group(1))

    resposta = cesta.client.get(link, follow=True)

    assert resposta.redirect_chain[-1][0] == _carrinho(cesta.fornecedor)  # URL limpa: recarregar não reaplica a busca
    bloco = _bloco(resposta.content.decode(), cesta.pet)
    assert f'value="{cesta.banho.pk}" checked' in bloco
    assert reais(9000) in bloco


@pytest.mark.django_db
def test_recarregar_depois_de_mudar_nao_reaplica_o_filtro_da_busca(cesta):
    cesta.client.get(f"{_carrinho(cesta.fornecedor)}?pet={cesta.pet.uuid}&servico={cesta.banho.pk}")
    _marcar(cesta, cesta.pet, [cesta.banho, cesta.unhas])

    bloco = _bloco(_pagina(cesta), cesta.pet)

    assert f'value="{cesta.unhas.pk}" checked' in bloco


@pytest.mark.django_db
def test_link_sem_servicos_nao_apaga_o_que_ja_estava_marcado(cesta):
    _adicionar(cesta, cesta.pet)
    _marcar(cesta, cesta.pet, [cesta.banho])

    cesta.client.get(f"{_carrinho(cesta.fornecedor)}?pet={cesta.pet.uuid}")

    assert f'value="{cesta.banho.pk}" checked' in _bloco(_pagina(cesta), cesta.pet)


@pytest.mark.django_db
def test_servico_da_busca_que_o_fornecedor_nao_oferece_e_descartado(cesta):
    higienica = Servico.objects.get(slug="tosa-higienica")

    resposta = cesta.client.get(
        f"{_carrinho(cesta.fornecedor)}?pet={cesta.pet.uuid}&servico={cesta.banho.pk}&servico={higienica.pk}",
        follow=True,
    )

    bloco = _bloco(resposta.content.decode(), cesta.pet)
    assert f'value="{cesta.banho.pk}" checked' in bloco
    assert f'value="{higienica.pk}"' not in bloco


# T-053 — as duas portas do carrinho que leem `servico`: o link da busca (GET) e o
# formulário do bloco (POST). O último caso de cada lista é o controle: o mesmo pk,
# em dígitos ASCII, marca o banho — sem ele, "não marcado" passaria com qualquer view.
CASOS_DO_ID = [*((como, IDS_INVALIDOS[como], False) for como in IDS_INVALIDOS), ("ascii", str, True)]


@pytest.mark.django_db
@pytest.mark.parametrize(("como", "escrever", "marca"), CASOS_DO_ID, ids=[c[0] for c in CASOS_DO_ID])
def test_id_de_servico_no_link_da_busca_que_nao_e_numero_ascii_e_ignorado(cesta, como, escrever, marca):
    resposta = cesta.client.get(
        _carrinho(cesta.fornecedor), {"pet": cesta.pet.uuid, "servico": escrever(cesta.banho.pk)}, follow=True
    )

    assert resposta.status_code == 200
    bloco = _bloco(resposta.content.decode(), cesta.pet)
    assert (f'value="{cesta.banho.pk}" checked' in bloco) is marca


@pytest.mark.django_db
@pytest.mark.parametrize(("como", "escrever", "marca"), CASOS_DO_ID, ids=[c[0] for c in CASOS_DO_ID])
def test_id_de_servico_no_formulario_do_bloco_que_nao_e_numero_ascii_e_ignorado(cesta, como, escrever, marca):
    _adicionar(cesta, cesta.pet)

    resposta = cesta.client.post(f"{_carrinho(cesta.fornecedor)}pets/{cesta.pet.uuid}/", {"servico": escrever(cesta.banho.pk)})

    assert resposta.status_code == 302
    assert (f'value="{cesta.banho.pk}" checked' in _bloco(_pagina(cesta), cesta.pet)) is marca


# ─── Isolamento (§16.1) ───


@pytest.fixture
def alheio(db):
    user = get_user_model().objects.create_user(username="outro_tutor")
    cliente = PerfilCliente.objects.create(user=user, telefone="11955554444")
    pet = criar_pet(
        cliente=cliente,
        nome="Rex",
        especie="CAO",
        raca=Raca.objects.get(nome="Labrador Retriever", especie="CAO"),
        peso_kg="30.00",
        data_nascimento=datetime.date(2021, 1, 1),
    )
    return pet


@pytest.mark.django_db
def test_pet_alheio_e_404_em_todas_as_portas(cesta, alheio):
    base = _carrinho(cesta.fornecedor)

    assert cesta.client.post(f"{base}pets/", {"pet": alheio.uuid}).status_code == 404
    assert cesta.client.post(f"{base}pets/{alheio.uuid}/", {"servico": [cesta.banho.pk]}).status_code == 404
    assert cesta.client.post(f"{base}pets/{alheio.uuid}/remover/").status_code == 404
    assert cesta.client.get(base, {"pet": alheio.uuid}).status_code == 404
    assert cesta.client.get(base, {"pet": "abc"}).status_code == 404


@pytest.mark.django_db
def test_pet_proprio_fora_do_carrinho_e_404_no_post_do_bloco(cesta):
    assert _marcar(cesta, cesta.pet, [cesta.banho]).status_code == 404

    _adicionar(cesta, cesta.pet)  # controle: o mesmo POST, com o pet no carrinho, passa
    assert _marcar(cesta, cesta.pet, [cesta.banho]).status_code == 302


@pytest.mark.django_db
def test_sessao_com_pet_alheio_e_ignorada(cesta, alheio):
    sessao = cesta.client.session
    sessao[f"carrinho:{cesta.fornecedor.uuid}"] = {
        "pets": [
            {"pet": alheio.pk, "servicos": [cesta.banho.pk], "observacao": "SEGREDO DO OUTRO TUTOR"},
            {"pet": cesta.pet.pk, "servicos": [cesta.banho.pk], "observacao": "meu pedido"},
        ]
    }
    sessao.save()

    html = _pagina(cesta)

    assert f'id="bloco-{cesta.pet.uuid}"' in html  # controle positivo: o pet do tutor continua
    assert f'id="bloco-{alheio.uuid}"' not in html
    assert "SEGREDO DO OUTRO TUTOR" not in html
    assert "Rex" not in html
    assert f"Total {reais(9000)}" in _texto(html)  # nem entra na conta


@pytest.mark.django_db
def test_sessao_adulterada_com_lixo_nao_derruba_a_tela(cesta):
    sessao = cesta.client.session
    sessao[f"carrinho:{cesta.fornecedor.uuid}"] = {"pets": [{"pet": "x"}, {"pet": cesta.pet.pk, "servicos": ["a", 99999999]}]}
    sessao.save()

    html = _pagina(cesta)

    assert f'id="bloco-{cesta.pet.uuid}"' in html


# ─── Acesso ───


# (método, caminho a partir do fornecedor, corpo, o que a rota devolve com o fornecedor ATIVO e o pet
# no carrinho). O terceiro item é o controle positivo: sem ele, o 404 do inativo seria indistinguível
# de uma rota que não existe ou de um pet que não é do tutor.
ROTAS = [
    ("get", "carrinho/", {}, 200),
    ("post", "carrinho/pets/", {"pet": "{pet}"}, 302),
    ("post", "carrinho/pets/{pet}/", {"servico": []}, 302),
    ("post", "carrinho/pets/{pet}/remover/", {}, 302),
    ("get", "horario/", {}, 302),  # carrinho ainda não pronto: volta ao carrinho
]


def _chamar(cesta, metodo, sufixo, corpo, client=None):
    url = f"{_base(cesta.fornecedor)}/{sufixo.format(pet=cesta.pet.uuid)}"
    corpo = {chave: valor.format(pet=cesta.pet.uuid) if isinstance(valor, str) else valor for chave, valor in corpo.items()}
    chamada = getattr(client or cesta.client, metodo)
    return chamada(url, corpo) if metodo == "post" else chamada(url)


@pytest.mark.django_db
@pytest.mark.parametrize(("metodo", "sufixo", "corpo", "esperado"), ROTAS)
def test_anonimo_vai_para_o_login(cesta, client, metodo, sufixo, corpo, esperado):
    _adicionar(cesta, cesta.pet)
    assert _chamar(cesta, metodo, sufixo, corpo).status_code == esperado  # controle: logado, a rota responde

    client.logout()
    resposta = _chamar(cesta, metodo, sufixo, corpo, client)

    assert resposta.status_code == 302
    assert resposta["Location"].startswith("/entrar/")


@pytest.mark.django_db
@pytest.mark.parametrize(("metodo", "sufixo", "corpo", "esperado"), ROTAS)
def test_fornecedor_inativo_e_404(cesta, metodo, sufixo, corpo, esperado):
    _adicionar(cesta, cesta.pet)
    assert _chamar(cesta, metodo, sufixo, corpo).status_code == esperado  # controle: ativo, a rota responde

    Fornecedor.objects.filter(pk=cesta.fornecedor.pk).update(status=Fornecedor.Status.PAUSADO)

    assert _chamar(cesta, metodo, sufixo, corpo).status_code == 404


@pytest.mark.django_db
def test_get_nas_rotas_de_escrita_e_405(cesta):
    assert cesta.client.get(f"{_carrinho(cesta.fornecedor)}pets/").status_code == 405


# ─── T-037 — G53 (bloqueado e indisponível com o motivo) e G54 (artigo do pet) ───

MOTIVOS_DO_SEED = {
    ("tosa-maquina", "CURTO"): "Pelo curto não tem comprimento para cortar na máquina.",
    ("tosa-maquina", "DUPLO"): "A máquina corta o subpelo e prejudica o pelo e a regulação de temperatura.",
    ("tosa-maquina", "DURO"): "A máquina amolece e desbota o pelo duro de forma permanente.",
    ("tosa-tesoura", "CURTO"): "Pelo curto não tem comprimento para modelar na tesoura.",
}


def _oferecer(fornecedor, slug, especie="CAO", porte="PEQUENO", pelagem="LONGO", modo=PrecoServico.Modo.COBRADO):
    """O pet shop passa a oferecer `slug` na célula dada (por padrão a da Mel)."""
    item, _ = ItemCatalogo.objects.get_or_create(fornecedor=fornecedor, servico=Servico.objects.get(slug=slug))
    PrecoServico.objects.create(
        item_catalogo=item, especie=especie, porte=porte, pelagem=pelagem, modo=modo, preco_centavos=5000, duracao_minutos=30
    )


@pytest.mark.django_db
def test_seed_do_motivo_tem_os_quatro_textos_e_pontuacao(cesta):
    """§5.7 — o seed é reescrito: maiúscula no começo, ponto no fim, e as duas linhas de gato
    (CURTO, máquina e tesoura) usam os textos do cão curto."""
    linhas = AplicabilidadeServico.objects.select_related("servico")
    assert linhas.count() == 6
    for linha in linhas:
        assert linha.motivo == MOTIVOS_DO_SEED[(linha.servico.slug, linha.pelagem)]
        assert linha.motivo[0].isupper()
        assert linha.motivo.endswith(".")
    assert {(linha.servico.slug, linha.especie) for linha in linhas.filter(especie="GATO")} == {
        ("tosa-maquina", "GATO"),
        ("tosa-tesoura", "GATO"),
    }


@pytest.mark.django_db
def test_migration_do_motivo_reescreve_o_texto_antigo_e_volta(cesta):
    migration = import_module("catalogo.migrations.0007_motivos_completos_do_bloqueio")
    AplicabilidadeServico.objects.filter(servico__slug="tosa-tesoura").update(motivo="não há comprimento a modelar")

    migration.reescrever(apps, None)

    assert {l.motivo for l in AplicabilidadeServico.objects.filter(servico__slug="tosa-tesoura")} == {
        MOTIVOS_DO_SEED[("tosa-tesoura", "CURTO")]
    }
    migration.restaurar(apps, None)
    assert {l.motivo for l in AplicabilidadeServico.objects.filter(servico__slug="tosa-tesoura")} == {
        "não há comprimento a modelar"
    }


@pytest.mark.django_db
def test_nao_oferecidos_traz_tipo_e_texto_e_servicos_oferecidos_nao_muda(cesta):
    fornecedor = cesta.fornecedor
    _oferecer(fornecedor, "tosa-maquina")  # Thor é CAO·CURTO: bloqueado pela plataforma
    _oferecer(fornecedor, "hidratacao")  # só na célula da Mel: o Thor não tem
    antes = list(servicos_oferecidos(fornecedor, cesta.pet).values_list("slug", flat=True))

    nao = {n.servico.slug: n for n in servicos_nao_oferecidos(fornecedor, cesta.pet)}

    assert nao["tosa-maquina"].tipo == "bloqueado"
    assert nao["tosa-maquina"].texto == MOTIVOS_DO_SEED[("tosa-maquina", "CURTO")]
    assert nao["hidratacao"].tipo == "indisponível"
    assert nao["hidratacao"].texto == "Esse lugar não faz para o perfil de Thor."
    assert list(servicos_oferecidos(fornecedor, cesta.pet).values_list("slug", flat=True)) == antes
    assert "tosa-maquina" not in antes
    assert "hidratacao" not in antes


@pytest.mark.django_db
def test_nao_oferecido_com_celula_no_nao_oferece_e_indisponivel(cesta):
    _oferecer(cesta.fornecedor, "hidratacao")
    _oferecer(cesta.fornecedor, "hidratacao", porte="GRANDE", pelagem="CURTO", modo=PrecoServico.Modo.NAO_OFERECE)

    nao = servicos_nao_oferecidos(cesta.fornecedor, cesta.pet)

    assert [(n.servico.slug, n.tipo) for n in nao] == [("hidratacao", "indisponível")]


@pytest.mark.django_db
def test_sem_oferta_em_perfil_nenhum_o_servico_nem_aparece(cesta):
    """"Nem aparece" vale só para o que o pet shop não faz em perfil nenhum — mesmo o
    que a plataforma bloquearia, e mesmo uma célula só `NAO_OFERECE`."""
    _oferecer(cesta.fornecedor, "stripping", modo=PrecoServico.Modo.NAO_OFERECE)

    assert [n.servico.slug for n in servicos_nao_oferecidos(cesta.fornecedor, cesta.pet)] == []


@pytest.mark.django_db
def test_servico_inativo_nao_aparece(cesta):
    _oferecer(cesta.fornecedor, "hidratacao")
    _oferecer(cesta.fornecedor, "tosa-maquina")
    Servico.objects.filter(slug__in=["hidratacao", "tosa-maquina"]).update(ativo=False)

    assert servicos_nao_oferecidos(cesta.fornecedor, cesta.pet) == []


@pytest.mark.django_db
def test_ordem_indisponivel_antes_de_bloqueado_cada_grupo_na_ordem_do_catalogo(cesta):
    for slug in ("tosa-tesoura", "tosa-maquina", "trimming", "hidratacao"):
        _oferecer(cesta.fornecedor, slug)
    ordem = list(Servico.objects.values_list("slug", flat=True))  # `Servico.Meta.ordering`

    nao = servicos_nao_oferecidos(cesta.fornecedor, cesta.pet)

    indisponiveis = [n.servico.slug for n in nao if n.tipo == "indisponível"]
    bloqueados = [n.servico.slug for n in nao if n.tipo == "bloqueado"]
    assert [n.tipo for n in nao] == ["indisponível"] * len(indisponiveis) + ["bloqueado"] * len(bloqueados)
    assert indisponiveis == [s for s in ordem if s in ("trimming", "hidratacao")]
    assert bloqueados == [s for s in ordem if s in ("tosa-tesoura", "tosa-maquina")]


@pytest.mark.django_db
@pytest.mark.parametrize(
    ("sexo", "esperado"),
    [("MACHO", "do Thor"), ("FEMEA", "da Thor"), (None, "de Thor"), ("X", "de Thor")],
)
def test_texto_do_indisponivel_leva_o_do_da_de_do_sexo_e_sexo_invalido_nao_estoura(cesta, sexo, esperado):
    """A12 — sexo fora das opções vira "de" (sem artigo), nunca um erro no meio da tela."""
    _oferecer(cesta.fornecedor, "hidratacao")
    Pet.objects.filter(pk=cesta.pet.pk).update(sexo=sexo)
    pet = Pet.objects.get(pk=cesta.pet.pk)

    (n,) = servicos_nao_oferecidos(cesta.fornecedor, pet)

    assert n.texto == f"Esse lugar não faz para o perfil {esperado}."


@pytest.mark.django_db
def test_criar_pet_recusa_sexo_fora_das_opcoes_na_porta_do_servico(cesta):
    """A12 — a porta que grava é quem barra: o valor impossível nunca chega ao banco."""
    antes = Pet.objects.count()

    with pytest.raises(SexoInvalido):
        criar_pet(
            cliente=cesta.cliente,
            nome="Rex",
            especie="CAO",
            raca=Raca.objects.get(nome="Shih Tzu", especie="CAO"),
            peso_kg="8.00",
            data_nascimento=datetime.date(2022, 1, 1),
            sexo="X",
        )

    assert Pet.objects.count() == antes


@pytest.mark.django_db
def test_bloco_mostra_bloqueado_e_indisponivel_em_texto_sem_esmaecer(cesta):
    _oferecer(cesta.fornecedor, "tosa-maquina")
    _oferecer(cesta.fornecedor, "hidratacao")
    _adicionar(cesta, cesta.pet)

    bloco = _bloco(_pagina(cesta), cesta.pet)
    texto = _texto(bloco)

    assert "Hidratação · Não disponível. Esse lugar não faz para o perfil de Thor." in texto
    assert f"Tosa na máquina · Não indicado. {MOTIVOS_DO_SEED[('tosa-maquina', 'CURTO')]}" in texto
    assert texto.index("Hidratação") < texto.index("Tosa na máquina")  # indisponível antes de bloqueado
    assert "<svg" in bloco  # o ícone
    assert "opacity" not in bloco  # G53: nunca esmaecido
    assert 'value="' + str(Servico.objects.get(slug="tosa-maquina").pk) + '"' not in bloco  # texto, nunca opção
    assert bloco.count("disabled") == 0


@pytest.mark.django_db
@pytest.mark.parametrize(("sexo", "artigo"), [("MACHO", "o"), ("FEMEA", "a"), (None, "")])
def test_o_texto_do_bloco_usa_o_artigo_do_sexo_do_pet(cesta, sexo, artigo):
    Pet.objects.filter(pk=cesta.mel.pk).update(sexo=sexo, observacoes_permanentes="tem medo de secador")
    _adicionar(cesta, cesta.mel)

    texto = _texto(_bloco(_pagina(cesta), cesta.mel))

    assert f"O que {artigo + ' ' if artigo else ''}Mel precisa?" in texto
    assert f"Do perfil {({'o': 'do', 'a': 'da', '': 'de'})[artigo]} Mel: tem medo de secador" in texto


@pytest.mark.django_db
def test_pet_nao_atendido_vira_texto_com_o_perfil_e_nunca_o_botao_de_adicionar(cesta):
    criar_pet(
        cliente=cesta.cliente,
        nome="Luna",
        especie="GATO",
        raca=Raca.objects.filter(especie="GATO").first(),
        peso_kg="4.00",
        data_nascimento=datetime.date(2022, 1, 1),
        pelagem="CURTO",
        sexo="FEMEA",
    )

    html = _pagina(cesta)
    texto = _texto(html)

    assert "Não disponível. Esse lugar não atende o perfil da Luna." in texto
    assert "+ Luna" not in texto
    assert "+ Mel" in texto  # controle: o pet atendido segue com o botão
    assert "Nenhum dos seus pets pode ser atendido aqui." not in texto


@pytest.mark.django_db
def test_nenhum_pet_atendido_troca_o_continuar_pelas_saidas(cesta):
    """O pet shop fixo sem catálogo não atende pet nenhum: sem "Escolher horário" nem
    botão de adicionar — só o texto de cada pet e a saída *"Ver outros lugares"*."""
    html = _pagina(cesta, cesta.fornecedor_a_fixo)
    texto = _texto(html)

    assert "Nenhum dos seus pets pode ser atendido aqui." in texto
    assert "Não disponível. Esse lugar não atende o perfil de Thor." in texto
    assert "Não disponível. Esse lugar não atende o perfil de Mel." in texto
    assert "Ver outros lugares" in texto
    assert "Escolher horário" not in texto
    assert "Você ainda não tem pet cadastrado" not in texto
    assert 'href="/busca/"' in html


@pytest.mark.django_db
def test_pet_nao_atendido_que_entrou_no_carrinho_tem_saida_e_nenhum_continuar(cesta):
    """O link de um card ou o POST podem pôr no carrinho um pet que este lugar não atende
    (o bloco existe, sem nada a escolher): o estado *"nenhum pet atendido"* aparece mesmo
    assim — com a saída — e nem "Escolher horário" nem o aviso de "todos os pets" ficam."""
    luna = criar_pet(
        cliente=cesta.cliente,
        nome="Luna",
        especie="GATO",
        raca=Raca.objects.filter(especie="GATO").first(),
        peso_kg="4.00",
        data_nascimento=datetime.date(2022, 1, 1),
        pelagem="CURTO",
        sexo="FEMEA",
    )
    Pet.objects.filter(pk__in=[cesta.pet.pk, cesta.mel.pk]).update(especie="GATO", pelagem="CURTO")  # nenhum é atendido
    assert _adicionar(cesta, luna).status_code == 302

    html = _pagina(cesta)
    texto = _texto(html)

    assert "Não disponível. Esse lugar não atende o perfil da Luna." in _texto(_bloco(html, luna))
    assert "Nenhum dos seus pets pode ser atendido aqui." in texto
    assert "Ver outros lugares" in texto
    assert "Escolher horário" not in texto
    assert "quando todos os pets tiverem" not in texto
    assert "+ Thor" not in texto and "+ Mel" not in texto


@pytest.mark.django_db
def test_nao_oferecidos_respeita_o_fornecedor_e_o_item_ativo(cesta):
    """§16.1 — a leitura é do pet shop pedido: a oferta de OUTRO fornecedor, ou de um item
    que o próprio desativou, não vira "Não disponível"."""
    _oferecer(cesta.fornecedor_b_movel, "hidratacao")
    assert servicos_nao_oferecidos(cesta.fornecedor, cesta.pet) == []

    _oferecer(cesta.fornecedor, "hidratacao")
    assert [n.servico.slug for n in servicos_nao_oferecidos(cesta.fornecedor, cesta.pet)] == ["hidratacao"]

    ItemCatalogo.objects.filter(fornecedor=cesta.fornecedor, servico__slug="hidratacao").update(ativo=False)
    assert servicos_nao_oferecidos(cesta.fornecedor, cesta.pet) == []


@pytest.mark.django_db
def test_bloqueado_sem_oferta_nem_aparece_e_bloqueado_ganha_de_nao_oferece(cesta):
    """Sem célula COBRADO/INCLUSO em perfil nenhum, nem o que a plataforma bloqueia aparece. E
    com a célula do próprio pet em `NAO_OFERECE` ou até `COBRADO` num serviço bloqueado
    (o pet shop vendia, a plataforma passou a barrar), o tipo é `bloqueado`."""
    assert servicos_nao_oferecidos(cesta.fornecedor, cesta.pet) == []  # tosa-maquina bloqueada, mas ninguém oferece

    _oferecer(cesta.fornecedor, "tosa-maquina")  # perfil da Mel
    _oferecer(cesta.fornecedor, "tosa-maquina", porte="GRANDE", pelagem="CURTO", modo=PrecoServico.Modo.NAO_OFERECE)
    assert [(n.servico.slug, n.tipo) for n in servicos_nao_oferecidos(cesta.fornecedor, cesta.pet)] == [
        ("tosa-maquina", "bloqueado")
    ]

    PrecoServico.objects.filter(
        item_catalogo__fornecedor=cesta.fornecedor, item_catalogo__servico__slug="tosa-maquina", porte="GRANDE"
    ).update(modo=PrecoServico.Modo.COBRADO)
    assert [(n.servico.slug, n.tipo) for n in servicos_nao_oferecidos(cesta.fornecedor, cesta.pet)] == [
        ("tosa-maquina", "bloqueado")
    ]
    assert "tosa-maquina" not in servicos_oferecidos(cesta.fornecedor, cesta.pet).values_list("slug", flat=True)
