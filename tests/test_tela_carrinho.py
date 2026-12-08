"""Tela do carrinho (E3.5 C3, §17.2) — o que só aparece no HTML: "Incluso" e nunca
"R$ 0,00" (`catalogo-servicos.md` §5.3), total que bate com a composição, caixa
de observação pré-preenchida (§6.2), recusa da composição como mensagem no bloco
e nunca 500, pet de outro tutor como 404 (§16.1). O estado vive na sessão."""

import datetime
import html as html_stdlib
import re
from types import SimpleNamespace

import pytest
from django.contrib.auth import get_user_model
from django.utils.html import escape

from catalogo.models import ItemCatalogo, PrecoServico, Servico
from catalogo.services import compor_atendimento
from contas.models import PerfilCliente
from fornecedores.models import Fornecedor
from nucleo.parametros import parametro
from nucleo.services import ReservaInvalida
from nucleo.templatetags.apresentacao import reais
from nucleo.tempo import hoje_parede, instante_local
from pets.models import Pet, Raca
from pets.services import criar_pet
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
    return cesta.client.post(f"{_carrinho(fornecedor)}pets/", {"pet": pet.pk})


def _marcar(cesta, pet, servicos=(), observacao=None, fornecedor=None, **extra):
    """O POST do bloco — o que o formulário envia ao mudar uma caixa."""
    fornecedor = fornecedor or cesta.fornecedor
    dados = {"servico": [s.pk for s in servicos]}
    if observacao is not None:
        dados["observacao"] = observacao
    return cesta.client.post(f"{_carrinho(fornecedor)}pets/{pet.pk}/", dados, **extra)


def _pagina(cesta, fornecedor=None):
    resposta = cesta.client.get(_carrinho(fornecedor or cesta.fornecedor))
    assert resposta.status_code == 200
    return resposta.content.decode()


def _bloco(html, pet):
    """O trecho do bloco de UM pet — cada bloco leva `id="bloco-<pk>"`."""
    inicio = html.index(f'id="bloco-{pet.pk}"')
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

    assert "Do perfil do Thor: fica nervoso com secador" in bloco
    assert 'name="observacoes_permanentes"' not in bloco


@pytest.mark.django_db
def test_bloco_nao_tem_profissional_van_nem_estrelas(cesta):
    _adicionar(cesta, cesta.pet)
    _marcar(cesta, cesta.pet, [cesta.banho])
    html = _pagina(cesta)

    assert f'id="bloco-{cesta.pet.pk}"' in html  # controle: há bloco para não ter profissional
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

    assert f'hx-post="{_carrinho(cesta.fornecedor)}pets/{cesta.pet.pk}/"' in bloco
    assert 'hx-trigger="change"' in bloco
    assert f'hx-target="#preview-{cesta.pet.pk}"' in bloco
    assert f'id="preview-{cesta.pet.pk}"' in bloco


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
        assert f'id="bloco-{cesta.mel.pk}"' in html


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

    resposta = cesta.client.post(f"{_carrinho(cesta.fornecedor)}pets/{cesta.pet.pk}/remover/")

    html = _pagina(cesta)
    assert resposta.status_code == 302
    assert f'id="bloco-{cesta.pet.pk}"' not in html
    assert f'id="bloco-{cesta.mel.pk}"' in html


@pytest.mark.django_db
def test_carrinho_de_um_fornecedor_nao_aparece_no_de_outro(cesta):
    _adicionar(cesta, cesta.pet)

    assert f'id="bloco-{cesta.pet.pk}"' in _pagina(cesta)  # controle: no próprio fornecedor ele está
    assert f'id="bloco-{cesta.pet.pk}"' not in _pagina(cesta, cesta.fornecedor_b_movel)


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
    pagina_busca = cesta.client.get("/busca/", {"pet": cesta.pet.pk, "servico": [cesta.banho.pk]})
    card = pagina_busca.content.decode()
    link = html_stdlib.unescape(re.search(r'href="([^"]*/carrinho/\?[^"]*)"', card).group(1))

    resposta = cesta.client.get(link, follow=True)

    assert resposta.redirect_chain[-1][0] == _carrinho(cesta.fornecedor)  # URL limpa: recarregar não reaplica a busca
    bloco = _bloco(resposta.content.decode(), cesta.pet)
    assert f'value="{cesta.banho.pk}" checked' in bloco
    assert reais(9000) in bloco


@pytest.mark.django_db
def test_recarregar_depois_de_mudar_nao_reaplica_o_filtro_da_busca(cesta):
    cesta.client.get(f"{_carrinho(cesta.fornecedor)}?pet={cesta.pet.pk}&servico={cesta.banho.pk}")
    _marcar(cesta, cesta.pet, [cesta.banho, cesta.unhas])

    bloco = _bloco(_pagina(cesta), cesta.pet)

    assert f'value="{cesta.unhas.pk}" checked' in bloco


@pytest.mark.django_db
def test_link_sem_servicos_nao_apaga_o_que_ja_estava_marcado(cesta):
    _adicionar(cesta, cesta.pet)
    _marcar(cesta, cesta.pet, [cesta.banho])

    cesta.client.get(f"{_carrinho(cesta.fornecedor)}?pet={cesta.pet.pk}")

    assert f'value="{cesta.banho.pk}" checked' in _bloco(_pagina(cesta), cesta.pet)


@pytest.mark.django_db
def test_servico_da_busca_que_o_fornecedor_nao_oferece_e_descartado(cesta):
    higienica = Servico.objects.get(slug="tosa-higienica")

    resposta = cesta.client.get(
        f"{_carrinho(cesta.fornecedor)}?pet={cesta.pet.pk}&servico={cesta.banho.pk}&servico={higienica.pk}",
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
        _carrinho(cesta.fornecedor), {"pet": cesta.pet.pk, "servico": escrever(cesta.banho.pk)}, follow=True
    )

    assert resposta.status_code == 200
    bloco = _bloco(resposta.content.decode(), cesta.pet)
    assert (f'value="{cesta.banho.pk}" checked' in bloco) is marca


@pytest.mark.django_db
@pytest.mark.parametrize(("como", "escrever", "marca"), CASOS_DO_ID, ids=[c[0] for c in CASOS_DO_ID])
def test_id_de_servico_no_formulario_do_bloco_que_nao_e_numero_ascii_e_ignorado(cesta, como, escrever, marca):
    _adicionar(cesta, cesta.pet)

    resposta = cesta.client.post(f"{_carrinho(cesta.fornecedor)}pets/{cesta.pet.pk}/", {"servico": escrever(cesta.banho.pk)})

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

    assert cesta.client.post(f"{base}pets/", {"pet": alheio.pk}).status_code == 404
    assert cesta.client.post(f"{base}pets/{alheio.pk}/", {"servico": [cesta.banho.pk]}).status_code == 404
    assert cesta.client.post(f"{base}pets/{alheio.pk}/remover/").status_code == 404
    assert cesta.client.get(base, {"pet": alheio.pk}).status_code == 404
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

    assert f'id="bloco-{cesta.pet.pk}"' in html  # controle positivo: o pet do tutor continua
    assert f'id="bloco-{alheio.pk}"' not in html
    assert "SEGREDO DO OUTRO TUTOR" not in html
    assert "Rex" not in html
    assert f"Total {reais(9000)}" in _texto(html)  # nem entra na conta


@pytest.mark.django_db
def test_sessao_adulterada_com_lixo_nao_derruba_a_tela(cesta):
    sessao = cesta.client.session
    sessao[f"carrinho:{cesta.fornecedor.uuid}"] = {"pets": [{"pet": "x"}, {"pet": cesta.pet.pk, "servicos": ["a", 99999999]}]}
    sessao.save()

    html = _pagina(cesta)

    assert f'id="bloco-{cesta.pet.pk}"' in html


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
    url = f"{_base(cesta.fornecedor)}/{sufixo.format(pet=cesta.pet.pk)}"
    corpo = {chave: valor.format(pet=cesta.pet.pk) if isinstance(valor, str) else valor for chave, valor in corpo.items()}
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

    Fornecedor.objects.filter(pk=cesta.fornecedor.pk).update(ativo=False)

    assert _chamar(cesta, metodo, sufixo, corpo).status_code == 404


@pytest.mark.django_db
def test_get_nas_rotas_de_escrita_e_405(cesta):
    assert cesta.client.get(f"{_carrinho(cesta.fornecedor)}pets/").status_code == 405
