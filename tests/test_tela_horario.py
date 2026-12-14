"""Tela de escolha de horário (E3.5 C4, §17.2) — o que só aparece no HTML: faixa de
~10 min e nunca o minuto cravado (§4.18), `[Só Thor]` em vez de agendar metade em
silêncio (§10.5), a parada lotada que não vira botão, o endereço que decide se há
horário, e o isolamento do tutor (§16.1). A escolha vive na sessão."""

import datetime
import logging
import re
from types import SimpleNamespace

import pytest
from django.contrib.auth import get_user_model

from agendamentos.models import DiaSemana, ParadaMovel, StatusAgendamento
from agendamentos.services.disponibilidade import criar_regra_disponibilidade
from catalogo.models import ItemCatalogo, PrecoServico, Servico
from catalogo.services import compor_atendimento
from contas.models import Endereco, PerfilCliente
from fornecedores.models import AtendimentoRegiao, Fornecedor, Van
from nucleo.parametros import parametro
from nucleo.templatetags.apresentacao import faixa_horario
from nucleo.tempo import hoje_parede
from pets.models import Pet, Raca, Sexo
from pets.services import criar_pet
from regioes.models import Regiao
from tests.apoio_agenda import HOJE, criar_agendamento, endereco_em


@pytest.fixture
def horario(agenda, relogio, client):
    """Em cima de `agenda` (relógio em 16/09, quarta, 9h): o móvel da empresa A, vaga
    de 60 min, vende banho ao Thor (CAO·GRANDE·CURTO) e à Mel (CAO·PEQUENO·LONGO),
    e tem DUAS vans — com uma só, `disponiveis` nunca passa de 1 e o multi-pet não
    teria o que provar. A parada `parada_a` (21/09, segunda, 11h, 1 vaga) vem da
    `agenda`."""
    a = agenda
    banho = Servico.objects.get(slug="banho")
    item = ItemCatalogo.objects.create(fornecedor=a.fornecedor_a_movel, servico=banho)

    def celula(item_catalogo, porte, pelagem, preco):
        return PrecoServico.objects.create(
            item_catalogo=item_catalogo,
            especie="CAO",
            porte=porte,
            pelagem=pelagem,
            modo=PrecoServico.Modo.COBRADO,
            preco_centavos=preco,
            duracao_minutos=60,
        )

    celula_thor = celula(item, "GRANDE", "CURTO", 9000)
    celula(item, "PEQUENO", "LONGO", 11000)
    mel = criar_pet(
        cliente=a.cliente,
        nome="Mel",
        especie="CAO",
        raca=Raca.objects.get(nome="Shih Tzu", especie="CAO"),
        peso_kg="8.00",
        data_nascimento=datetime.date(2022, 1, 1),
    )
    van_a2 = Van.objects.create(fornecedor=a.fornecedor_a_movel, apelido="Van A2", placa="AAA2A22")
    # Padrão explícito: com o relógio congelado, os endereços criados no teste nascem
    # "antes" do da fixture (que nasceu com o relógio real) e ganhariam a ordem por data.
    Endereco.objects.filter(pk=a.endereco.pk).update(padrao=True)
    client.force_login(a.cliente.user)
    return SimpleNamespace(
        **vars(a),
        client=client,
        banho=banho,
        item_banho=item,
        celula_thor=celula_thor,
        celula=celula,
        mel=mel,
        van_a2=van_a2,
        fornecedor=a.fornecedor_a_movel,
    )


def _base(fornecedor):
    return f"/fornecedores/{fornecedor.uuid}"


def _carrinho(fornecedor):
    return f"{_base(fornecedor)}/carrinho/"


def _url(h):
    return f"{_base(h.fornecedor)}/horario/"


def _pronto(h, *pets):
    """O carrinho como a C3 deixa: os pets dentro, cada um com o banho."""
    for pet in pets:
        h.client.post(f"{_carrinho(h.fornecedor)}pets/", {"pet": pet.uuid})
        h.client.post(f"{_carrinho(h.fornecedor)}pets/{pet.uuid}/", {"servico": [h.banho.pk]})


def _parada(h, dia, hora, minuto=0, vagas=1, fornecedor=None, regiao=None):
    return ParadaMovel.objects.create(
        fornecedor=fornecedor or h.fornecedor,
        regiao=regiao or h.regiao,
        data=dia,
        horario_inicio=datetime.time(hora, minuto),
        vagas=vagas,
    )


def _ocupar(h, parada, van=None):
    inicio, fim = parada.intervalo(60)
    return criar_agendamento(
        h,
        inicio,
        fim,
        van=van or h.van_a,
        parada_movel=parada,
        reserva=h.reserva_a_movel,
        status=StatusAgendamento.AGENDADO,
    )


def _faixa(parada):
    return faixa_horario(parada.intervalo(60)[0])


def _pagina(h, **consulta):
    resposta = h.client.get(_url(h), consulta, follow=True)
    assert resposta.status_code == 200
    return resposta.content.decode()


def _escolher(h, parada, *pets):
    return h.client.post(_url(h), {"parada": parada.uuid, "pet": [pet.uuid for pet in pets]})


def _texto(html):
    return re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", html)).strip()


def _li(html, parada):
    """O trecho do horário de UMA parada — cada `<li>` leva `data-parada`."""
    inicio = html.index(f'data-parada="{parada.uuid}"')
    fim = html.find('data-parada="', inicio + 1)
    return html[inicio:] if fim == -1 else html[inicio:fim]


@pytest.fixture
def abertas(horario):
    """Duas paradas livres além da `parada_a`: terça 10h (1 vaga) e segunda 14h (2 vagas)."""
    return SimpleNamespace(
        terca=_parada(horario, datetime.date(2026, 9, 22), 10),
        dupla=_parada(horario, datetime.date(2026, 9, 21), 14, vagas=2),
    )


# ─── A parada lotada não é selecionável ───


@pytest.mark.django_db
def test_parada_lotada_nao_aparece_e_a_livre_sim(horario, abertas):
    _ocupar(horario, horario.parada_a)
    _pronto(horario, horario.pet)

    html = _pagina(horario)

    assert f'data-parada="{abertas.terca.uuid}"' in html  # controle: a livre está lá
    assert f'data-parada="{horario.parada_a.uuid}"' not in html
    assert _faixa(horario.parada_a) not in html


@pytest.mark.django_db
def test_post_numa_parada_que_lotou_entre_a_grade_e_o_clique_recarrega_sem_ela(horario, abertas):
    _pronto(horario, horario.pet)
    assert f'data-parada="{horario.parada_a.uuid}"' in _pagina(horario)  # controle: estava na grade
    _ocupar(horario, horario.parada_a)  # alguém ganhou a corrida

    resposta = _escolher(horario, horario.parada_a, horario.pet)

    assert resposta.status_code == 302
    assert resposta["Location"] == _url(horario)
    html = _pagina(horario)
    assert "Esse horário não está mais disponível" in html
    assert f'data-parada="{horario.parada_a.uuid}"' not in html
    assert 'aria-current="true"' not in html  # nada foi guardado
    assert horario.client.get(f"{_base(horario.fornecedor)}/confirmar/").status_code == 302


# ─── A faixa, nunca o minuto cravado ───


@pytest.mark.django_db
def test_horario_renderiza_a_faixa_e_nunca_so_a_hora(horario):
    _pronto(horario, horario.pet)

    html = _pagina(horario)

    assert "11h00–11h10" in html
    assert not re.search(r"11h00(?!–)", html)
    assert "11:00" not in html
    assert "segunda, 21/09" in html


@pytest.mark.django_db
def test_horarios_agrupados_por_dia_na_ordem(horario, abertas):
    _pronto(horario, horario.pet)

    texto = _texto(_pagina(horario))

    assert texto.index("segunda, 21/09") < texto.index("terça, 22/09")
    assert texto.count("segunda, 21/09") == 1  # 11h e 14h dividem o mesmo título
    assert _faixa(horario.parada_a) in texto and _faixa(abertas.dupla) in texto


# ─── Multi-pet: tudo ou nada ───


@pytest.mark.django_db
def test_dois_pets_e_um_lugar_oferece_so_um_pet_e_nunca_os_dois(horario, abertas):
    _pronto(horario, horario.pet, horario.mel)

    html = _pagina(horario)

    um_lugar = _li(html, horario.parada_a)
    assert "Só Thor" in um_lugar and "Só Mel" in um_lugar
    assert "Cabe 1 dos 2 pets" in _texto(um_lugar)
    assert "os dois" not in um_lugar
    # controle: onde há dois lugares, é "os dois" e não há "Só"
    dois_lugares = _li(html, abertas.dupla)
    assert "os dois" in dois_lugares
    assert "Só " not in dois_lugares


@pytest.mark.django_db
def test_um_pet_so_escolhe_pela_faixa_sem_palavra_a_mais(horario):
    _pronto(horario, horario.pet)

    li = _li(_pagina(horario), horario.parada_a)

    assert "os dois" not in li and "Só " not in li and "Cabe" not in li
    assert f'name="pet" value="{horario.pet.uuid}"' in li


@pytest.mark.django_db
def test_so_o_thor_guarda_so_o_thor(horario):
    _pronto(horario, horario.pet, horario.mel)

    resposta = _escolher(horario, horario.parada_a, horario.pet)

    assert resposta.status_code == 302
    confirmar = horario.client.get(f"{_base(horario.fornecedor)}/confirmar/")
    assert confirmar.status_code == 200
    texto = _texto(confirmar.content.decode())
    # T-013 (§17.10 e): a Mel aparece só como a linha de quem fica fora, fora do total.
    assert "Para Thor Onde" in texto
    assert "Mel · fica fora desta reserva" in texto


@pytest.mark.django_db
def test_post_dos_dois_numa_parada_de_um_lugar_e_recusado_sem_agendar_metade(horario):
    _pronto(horario, horario.pet, horario.mel)

    _escolher(horario, horario.parada_a, horario.pet, horario.mel)

    html = _pagina(horario)
    assert "Esse horário não está mais disponível" in html
    assert 'aria-current="true"' not in html
    assert horario.client.get(f"{_base(horario.fornecedor)}/confirmar/").status_code == 302


@pytest.mark.django_db
def test_tres_pets_e_dois_lugares_so_oferece_um_pet_de_cada_vez(horario, abertas):
    terceiro = criar_pet(
        cliente=horario.cliente,
        nome="Bolinha",
        especie="CAO",
        raca=Raca.objects.get(nome="Shih Tzu", especie="CAO"),
        peso_kg="7.00",
        data_nascimento=datetime.date(2021, 1, 1),
    )
    _pronto(horario, horario.pet, horario.mel, terceiro)

    li = _li(_pagina(horario), abertas.dupla)

    assert "Cabem 2 dos 3 pets" in _texto(li)
    assert all(f"Só {nome}" in li for nome in ("Thor", "Mel", "Bolinha"))
    assert not re.search(r"\bos 3\b", li)  # "dos 3 pets" não conta: é a frase, não o botão


@pytest.mark.django_db
def test_botao_so_um_pet_usa_o_artigo_do_sexo_e_nao_inventa_quando_nao_ha(horario, abertas):
    """E3.x7 — macho "o", fêmea "a", não informado SEM artigo (§4.9): nunca um palpite."""
    bolinha = criar_pet(
        cliente=horario.cliente,
        nome="Bolinha",
        especie="CAO",
        raca=Raca.objects.get(nome="Shih Tzu", especie="CAO"),
        peso_kg="7.00",
        data_nascimento=datetime.date(2021, 1, 1),
    )
    Pet.objects.filter(pk=horario.pet.pk).update(sexo=Sexo.MACHO)
    Pet.objects.filter(pk=horario.mel.pk).update(sexo=Sexo.FEMEA)
    _pronto(horario, horario.pet, horario.mel, bolinha)

    li = _li(_pagina(horario), abertas.dupla)  # 3 pets, 2 lugares: só um pet por vez

    assert ">Só o Thor<" in li
    assert ">Só a Mel<" in li
    assert ">Só Bolinha<" in li  # sem sexo: sem artigo e sem espaço duplo
    assert "Só  " not in li


# ─── A janela de antecedência é a do checkout ───


@pytest.mark.django_db
def test_horario_fora_da_janela_nao_aparece(horario):
    # A grade do banco é de 30 min (`parada_movel_na_grade`): 9h < agora (9h) + 30 min, e 9h30 é a borda inclusiva.
    cedo = _parada(horario, HOJE, 9)
    dentro = _parada(horario, HOJE, 9, 30)
    ultimo_dia_dentro = _parada(horario, datetime.date(2026, 10, 16), 8)  # a janela fecha 16/10 às 9h
    ultimo_dia_fora = _parada(horario, datetime.date(2026, 10, 16), 10)
    depois = _parada(horario, datetime.date(2026, 10, 17), 9)
    _pronto(horario, horario.pet)

    html = _pagina(horario)

    for livre in (dentro, ultimo_dia_dentro):
        assert f'data-parada="{livre.uuid}"' in html  # controles: a borda de dentro aparece
    for fora in (cedo, ultimo_dia_fora, depois):
        assert f'data-parada="{fora.uuid}"' not in html


@pytest.mark.django_db
def test_teto_da_antecedencia_e_inclusivo_na_grade_e_na_escolha(horario):
    """A janela fecha em 16/10 às 9h00 em ponto (16/09 9h + 30 dias) e o `<=` é
    inclusivo: a parada das 9h00 é a última reservável; a das 9h30, o próximo bloco
    da grade, já não é."""
    assert parametro("ANTECEDENCIA_MAXIMA_DIAS") == 30  # controle: o teto é 16/10 às 9h00
    no_teto = _parada(horario, datetime.date(2026, 10, 16), 9)
    depois_do_teto = _parada(horario, datetime.date(2026, 10, 16), 9, 30)
    _pronto(horario, horario.pet)

    html = _pagina(horario)

    assert f'data-parada="{no_teto.uuid}"' in html
    assert f'data-parada="{depois_do_teto.uuid}"' not in html
    _escolher(horario, no_teto, horario.pet)  # a outra porta: a escolha relê a mesma janela
    assert 'aria-current="true"' in _li(_pagina(horario), no_teto)
    assert horario.client.get(f"{_base(horario.fornecedor)}/confirmar/").status_code == 200


# ─── Parada que não é desta grade ───


def _recusada(h, parada):
    """A porta do POST: escolher a parada recarrega a grade com o aviso, sem guardar nada."""
    resposta = _escolher(h, parada, h.pet)

    assert resposta.status_code == 302
    assert resposta["Location"] == _url(h)
    html = _pagina(h)
    assert "Esse horário não está mais disponível" in html
    assert 'aria-current="true"' not in html
    assert h.client.get(f"{_base(h.fornecedor)}/confirmar/").status_code == 302


@pytest.mark.django_db
def test_parada_de_outra_cidade_do_mesmo_fornecedor_nao_aparece_nem_e_escolhida(horario, abertas):
    """O móvel também atende a outra cidade — o que separa as paradas é a cidade do
    endereço do tutor, não a cobertura."""
    outra = Regiao.objects.create(nome="Outra Cidade", uf="SP", tipo=Regiao.Tipo.CIDADE)
    AtendimentoRegiao.objects.create(
        fornecedor=horario.fornecedor, regiao=outra, tipo=AtendimentoRegiao.Tipo.ATENDIMENTO_MOVEL
    )
    la = _parada(horario, datetime.date(2026, 9, 22), 10, regiao=outra)  # mesmo dia e hora da `terca`
    _pronto(horario, horario.pet)

    html = _pagina(horario)

    assert f'data-parada="{abertas.terca.uuid}"' in html  # controle: a da cidade do endereço está lá
    assert f'data-parada="{la.uuid}"' not in html
    _recusada(horario, la)


@pytest.mark.django_db
def test_parada_desativada_nao_aparece_nem_e_escolhida(horario, abertas):
    fechada = _parada(horario, datetime.date(2026, 9, 23), 10)
    _pronto(horario, horario.pet)
    assert f'data-parada="{fechada.uuid}"' in _pagina(horario)  # controle: ativa, aparecia
    ParadaMovel.objects.filter(pk=fechada.pk).update(ativa=False)  # "fechar horário livre" (§3.5.3)

    html = _pagina(horario)

    assert f'data-parada="{abertas.terca.uuid}"' in html  # controle: as ativas continuam
    assert f'data-parada="{fechada.uuid}"' not in html
    assert "quarta, 23/09" not in html  # o dia que só tinha ela some
    _recusada(horario, fechada)


# ─── O endereço decide se há horário ───


# ─── O endereço do atendimento é escolhido no carrinho (T-062) ───
#
# A escolha de horário do Pet Móvel não tem mais o seletor "Onde": o carrinho mostra os
# endereços na área como opção e os de fora como texto, com o motivo (`docs/arch/telas.md`
# §17.11.2). A grade usa o endereço marcado no carrinho.


def _escolher_endereco(h, endereco):
    return h.client.post(f"{_carrinho(h.fornecedor)}endereco/", {"endereco": str(endereco.uuid)})


def _pagina_do_carrinho(h):
    resposta = h.client.get(_carrinho(h.fornecedor))
    assert resposta.status_code == 200
    return resposta.content.decode()


def _onde(html):
    """O endereço que a grade usa — a linha "Onde" da escolha de horário."""
    m = re.search(r"Onde</span> <span[^>]*>([^<]*)</span>", html)
    return m.group(1) if m else None


def _opcao(html, endereco):
    return f'name="endereco" value="{endereco.uuid}"' in html


@pytest.mark.django_db
def test_endereco_de_outra_cidade_vira_texto_no_carrinho_e_nunca_e_o_da_grade(horario, abertas):
    outra = Regiao.objects.create(nome="Outra Cidade", uf="SP", tipo=Regiao.Tipo.CIDADE)
    longe = endereco_em(horario.cliente, outra, apelido="Casa da mãe")
    _pronto(horario, horario.pet)

    carrinho = _texto(_pagina_do_carrinho(horario))
    assert "Casa da mãe · Rua do Tutor, 10 · Outra Cidade Fora da área. Esse lugar não atende Outra Cidade." in carrinho
    assert not _opcao(_pagina_do_carrinho(horario), longe)
    assert _opcao(_pagina_do_carrinho(horario), horario.endereco)  # controle: o da região é opção

    _escolher_endereco(horario, longe)  # o rádio nem existe; o POST forjado não muda a grade
    html = _pagina(horario)
    assert _onde(html) == "Rua do Tutor, 10"
    assert f'data-parada="{abertas.terca.uuid}"' in html


@pytest.mark.django_db
def test_so_enderecos_fora_da_area_tira_o_botao_e_oferece_as_saidas(horario, abertas):
    """Quadro 20: sem botão de continuar (nem desativado); as saídas são "Adicionar
    endereço" e "Ver outros lugares". A escolha de horário volta ao carrinho."""
    outra = Regiao.objects.create(nome="Outra Cidade", uf="SP", tipo=Regiao.Tipo.CIDADE)
    Endereco.objects.filter(pk=horario.endereco.pk).update(regiao=outra)
    _pronto(horario, horario.pet)

    html = _pagina_do_carrinho(horario)
    assert "Nenhum endereço salvo fica na área deste pet shop." in _texto(html)
    assert "Fora da área. Esse lugar não atende Outra Cidade." in _texto(html)
    assert "Escolher horário" not in html
    assert "Ver outros lugares" in html and "Adicionar endereço" in html

    resposta = horario.client.get(_url(horario))
    assert resposta.status_code == 302 and resposta["Location"] == _carrinho(horario.fornecedor)


@pytest.mark.django_db
def test_bairro_da_cidade_e_opcao_e_bairro_de_outra_cidade_e_texto(horario, abertas):
    """G47 (T-010) — a regra única: o bairro filho da cidade atendida tem a grade
    dela; o bairro de outra cidade não, mesmo com o mesmo nome — e o texto diz a
    CIDADE, o nível em que este móvel não atende nada (§17.11.2)."""
    no_bairro = endereco_em(
        horario.cliente, Regiao.objects.create(nome="Centro", uf="SP", tipo=Regiao.Tipo.BAIRRO, pai=horario.regiao)
    )
    outra = Regiao.objects.create(nome="Outra Cidade", uf="SP", tipo=Regiao.Tipo.CIDADE)
    no_bairro_da_outra = endereco_em(
        horario.cliente, Regiao.objects.create(nome="Centro", uf="SP", tipo=Regiao.Tipo.BAIRRO, pai=outra)
    )
    _pronto(horario, horario.pet)

    carrinho = _pagina_do_carrinho(horario)
    assert _opcao(carrinho, no_bairro)
    assert not _opcao(carrinho, no_bairro_da_outra)
    assert "Fora da área. Esse lugar não atende Outra Cidade." in _texto(carrinho)

    _escolher_endereco(horario, no_bairro)
    assert f'data-parada="{abertas.terca.uuid}"' in _pagina(horario)


@pytest.mark.django_db
def test_movel_por_bairro_so_oferece_o_bairro_declarado(horario, abertas):
    """T-082 — a área do Pet Móvel é só o Centro: a Vila, da mesma cidade, e o
    endereço só com a cidade viram texto com a recusa de `criar_reserva`. As
    paradas continuam na cidade."""
    centro = Regiao.objects.create(nome="Centro", uf="SP", tipo=Regiao.Tipo.BAIRRO, pai=horario.regiao)
    vila = Regiao.objects.create(nome="Vila", uf="SP", tipo=Regiao.Tipo.BAIRRO, pai=horario.regiao)
    horario.atendimento_a.delete()
    AtendimentoRegiao.objects.create(
        fornecedor=horario.fornecedor, regiao=centro, tipo=AtendimentoRegiao.Tipo.ATENDIMENTO_MOVEL
    )
    no_centro, na_vila = endereco_em(horario.cliente, centro), endereco_em(horario.cliente, vila)
    _pronto(horario, horario.pet)

    carrinho = _pagina_do_carrinho(horario)
    assert _opcao(carrinho, no_centro)
    assert not _opcao(carrinho, na_vila) and not _opcao(carrinho, horario.endereco)
    assert "Fora da área. Esse lugar não atende Vila." in _texto(carrinho)
    assert "Fora da área. Esse lugar não atende Cidade Teste." in _texto(carrinho)  # o da `agenda`: só a cidade

    _escolher_endereco(horario, no_centro)
    assert f'data-parada="{abertas.terca.uuid}"' in _pagina(horario)


@pytest.mark.django_db
def test_outro_movel_cobrir_a_cidade_do_endereco_nao_poe_o_endereco_na_area_deste(horario, abertas):
    """A9 (T-010) — a área é a DESTE fornecedor: o B Móvel atender a cidade do
    tutor não faz o A Móvel atender."""
    outra = Regiao.objects.create(nome="Outra Cidade", uf="SP", tipo=Regiao.Tipo.CIDADE)
    AtendimentoRegiao.objects.create(
        fornecedor=horario.fornecedor_b_movel, regiao=outra, tipo=AtendimentoRegiao.Tipo.ATENDIMENTO_MOVEL
    )
    longe = endereco_em(horario.cliente, outra)
    _pronto(horario, horario.pet)

    carrinho = _pagina_do_carrinho(horario)
    assert not _opcao(carrinho, longe)
    assert "Fora da área. Esse lugar não atende Outra Cidade." in _texto(carrinho)


@pytest.mark.django_db
def test_cidade_desativada_tira_o_endereco_da_area(horario, abertas):
    """§3.8.2 — região desativada: a plataforma não sabe, então não promete. A área
    do móvel só conta região ativa (T-082)."""
    _pronto(horario, horario.pet)
    assert f'data-parada="{abertas.terca.uuid}"' in _pagina(horario)  # controle
    Regiao.objects.filter(pk=horario.regiao.pk).update(ativa=False)

    assert "Fora da área. Esse lugar não atende Cidade Teste." in _texto(_pagina_do_carrinho(horario))
    assert horario.client.get(_url(horario)).status_code == 302


@pytest.mark.django_db
def test_endereco_sem_regiao_e_texto_e_nunca_opcao(horario, abertas):
    sem_regiao = endereco_em(horario.cliente, None, cep="01001000", logradouro="Rua Sem Região")

    _pronto(horario, horario.pet)
    carrinho = _pagina_do_carrinho(horario)

    assert not _opcao(carrinho, sem_regiao)
    assert "Rua Sem Região, 10 Fora da área. Esse lugar não atende esse endereço." in _texto(carrinho)


@pytest.mark.django_db
def test_tutor_sem_endereco_ve_o_cep_no_carrinho_e_nao_ve_horario(horario, abertas):
    """Quadro 14: o endereço nasce na primeira reserva que precisa dele — o CEP
    aparece no carrinho, e o botão desativado diz o que falta."""
    horario.cliente.enderecos.all().delete()
    _pronto(horario, horario.pet)

    html = _pagina_do_carrinho(horario)
    assert 'name="cep"' in html and "A van vai até este endereço." in html
    assert "Falta o endereço do atendimento." in html
    assert f'href="{_url(horario)}"' not in html

    resposta = horario.client.get(_url(horario), follow=True)
    assert resposta.redirect_chain[-1][0] == _carrinho(horario.fornecedor)
    assert "data-parada" not in resposta.content.decode()


@pytest.mark.django_db
def test_sem_padrao_o_carrinho_nao_marca_nenhum_e_diz_o_que_falta(horario, abertas):
    """Quadro 17 (regra de 19/11): sem padrão, nada vem marcado — endereço errado
    leva a van à casa errada, e o sistema não palpita."""
    Endereco.objects.filter(pk=horario.endereco.pk).update(padrao=False)
    endereco_em(horario.cliente, horario.regiao, logradouro="Rua Dois")
    _pronto(horario, horario.pet)

    html = _pagina_do_carrinho(horario)
    assert "Escolha onde a van vai." in html
    assert 'name="endereco" value="' in html and " checked" not in html.split('id="endereco-do-atendimento"')[1].split("</form>")[0]
    assert "Falta escolher o endereço do atendimento." in html
    assert horario.client.get(_url(horario)).status_code == 302


@pytest.mark.django_db
def test_escolher_o_endereco_no_carrinho_guarda_sobrevive_a_recarregar_e_nao_muda_o_padrao(horario, abertas):
    outro = endereco_em(horario.cliente, horario.regiao, logradouro="Rua Outra")
    _pronto(horario, horario.pet)

    resposta = _escolher_endereco(horario, outro)

    assert resposta.status_code == 302
    for _ in range(2):
        assert _onde(_pagina(horario)) == "Rua Outra, 10"
    horario.endereco.refresh_from_db()
    outro.refresh_from_db()
    assert horario.endereco.padrao and not outro.padrao  # escolher no carrinho não muda o padrão


@pytest.mark.django_db
def test_endereco_da_busca_entra_na_sessao_pelo_carrinho(horario, abertas):
    outro = endereco_em(horario.cliente, horario.regiao, logradouro="Rua da Busca")

    horario.client.get(f"{_carrinho(horario.fornecedor)}?pet={horario.pet.uuid}&servico={horario.banho.pk}&endereco={outro.uuid}")

    assert _onde(_pagina(horario)) == "Rua da Busca, 10"


@pytest.mark.django_db
def test_endereco_padrao_vale_quando_nada_foi_guardado(horario):
    Endereco.objects.filter(pk=horario.endereco.pk).update(padrao=False)  # só um padrão por tutor
    endereco_em(horario.cliente, horario.regiao, logradouro="Rua Padrão", padrao=True)
    _pronto(horario, horario.pet)

    assert _onde(_pagina(horario)) == "Rua Padrão, 10"


@pytest.mark.django_db
def test_regra_b_atendimento_maior_que_a_vaga_nao_mostra_horario(horario):
    PrecoServico.objects.filter(pk=horario.celula_thor.pk).update(duracao_minutos=90)
    duracao = compor_atendimento(horario.fornecedor, horario.pet, [horario.banho], hoje_parede()).duracao_minutos
    assert duracao > 60  # controle: a composição de fato passou da vaga
    _pronto(horario, horario.pet)

    html = _pagina(horario)

    assert f"leva {duracao} min" in html and "60 min" in html
    assert "data-parada" not in html


@pytest.mark.django_db
def test_movel_sem_duracao_da_vaga_nao_mostra_horario_e_dispara_o_alarme(horario, abertas, caplog):
    """O `clean()` barra o móvel sem `duracao_vaga_minutos`, o banco não (Admin antigo,
    `update()`): a tela não promete horário e o erro não é silencioso (§4.23)."""
    _pronto(horario, horario.pet)
    assert f'data-parada="{abertas.terca.uuid}"' in _pagina(horario)  # controle: com a duração há grade
    Fornecedor.objects.filter(pk=horario.fornecedor.pk).update(duracao_vaga_minutos=None)

    with caplog.at_level(logging.ERROR, logger="agendamentos.views"):
        html = _pagina(horario)

    assert "A Móvel ainda não abriu horários." in _texto(html)
    assert "data-parada" not in html
    erros = [r for r in caplog.records if r.name == "agendamentos.views" and r.levelno == logging.ERROR]
    assert len(erros) == 1
    assert f"fornecedor id={horario.fornecedor.pk}" in erros[0].getMessage()


@pytest.mark.django_db
def test_fornecedor_fixo_tem_grade_e_nao_a_mensagem_antiga(horario):
    """Invertido na T-007 — inversão autorizada pela decisão de 14/11/2026
    (o fixo entrou na onda 1). Antes: "ainda não recebe agendamento". A
    grade do Pet Shop tem teste próprio em `tests/test_tela_horario_fixo.py`."""
    item = ItemCatalogo.objects.create(fornecedor=horario.fornecedor_a_fixo, servico=horario.banho)
    horario.celula(item, "GRANDE", "CURTO", 8000)
    criar_regra_disponibilidade(
        horario.fornecedor_a_fixo, DiaSemana.SEGUNDA, datetime.time(9), datetime.time(18)
    )
    horario.fornecedor = horario.fornecedor_a_fixo
    _pronto(horario, horario.pet)

    html = _pagina(horario)

    assert "ainda não recebe agendamento" not in html
    assert "Escolher horário" in html and "data-inicio=" in html
    assert "data-parada" not in html


@pytest.mark.django_db
def test_post_num_movel_sem_duracao_da_vaga_volta_com_a_mensagem_e_nao_500(horario, abertas):
    """Observação do revisor na T-055: o POST passa pela mesma porta do GET."""
    _pronto(horario, horario.pet)
    Fornecedor.objects.filter(pk=horario.fornecedor.pk).update(duracao_vaga_minutos=None)

    resposta = horario.client.post(_url(horario), {"parada": abertas.terca.uuid, "pet": [horario.pet.uuid]}, follow=True)

    assert resposta.status_code == 200
    assert "A Móvel ainda não abriu horários." in _texto(resposta.content.decode())
    assert "escolha" not in horario.client.session[f"carrinho:{horario.fornecedor.uuid}"]


# ─── Sem vaga no horizonte ───


@pytest.mark.django_db
def test_sem_vaga_no_horizonte_diz_o_prazo_e_volta_a_busca(horario):
    _ocupar(horario, horario.parada_a)  # a única parada lotou
    _pronto(horario, horario.pet)

    html = _pagina(horario)

    assert f"Sem vaga aberta nos próximos {parametro('ANTECEDENCIA_MAXIMA_DIAS')} dias." in html
    assert 'href="/busca/"' in html
    assert "data-parada" not in html


# ─── Carrinho incompleto ───


@pytest.mark.django_db
def test_carrinho_vazio_ou_incompleto_volta_ao_carrinho_com_mensagem(horario, abertas):
    resposta = horario.client.get(_url(horario))  # vazio
    assert resposta.status_code == 302 and resposta["Location"] == _carrinho(horario.fornecedor)

    horario.client.post(f"{_carrinho(horario.fornecedor)}pets/", {"pet": horario.pet.uuid})  # pet sem serviço
    resposta = horario.client.get(_url(horario), follow=True)
    assert resposta.redirect_chain[-1][0] == _carrinho(horario.fornecedor)
    assert "Marque ao menos um serviço" in resposta.content.decode()

    resposta = _escolher(horario, abertas.terca, horario.pet)  # o POST passa pela mesma porta
    assert resposta.status_code == 302 and resposta["Location"] == _carrinho(horario.fornecedor)


# ─── A escolha: sessão, recarregar, invalidação ───


@pytest.mark.django_db
def test_escolha_sobrevive_a_recarregar_e_leva_a_confirmar(horario, abertas):
    _pronto(horario, horario.pet)

    resposta = _escolher(horario, abertas.terca, horario.pet)

    assert resposta.status_code == 302
    assert resposta["Location"] == _url(horario)  # PRG: recarregar não reenvia o POST
    for _ in range(2):
        html = _pagina(horario)
        assert 'aria-current="true"' in _li(html, abertas.terca)
        assert 'aria-current="true"' not in _li(html, horario.parada_a)
        assert "Revisar e confirmar" in html
        assert f'href="{_base(horario.fornecedor)}/confirmar/"' in html
    confirmar = horario.client.get(f"{_base(horario.fornecedor)}/confirmar/")
    assert confirmar.status_code == 200
    texto = _texto(confirmar.content.decode())
    assert "terça, 22/09" in texto and _faixa(abertas.terca) in texto and "Thor" in texto


@pytest.mark.django_db
def test_sem_escolha_nao_ha_botao_de_revisar(horario):
    _pronto(horario, horario.pet)

    html = _pagina(horario)

    assert "Revisar e confirmar" not in html
    assert horario.client.get(f"{_base(horario.fornecedor)}/confirmar/").status_code == 302


@pytest.mark.django_db
def test_entrar_pet_no_carrinho_derruba_a_escolha(horario, abertas):
    """"Os dois" escolhido antes de o terceiro entrar viraria metade em silêncio."""
    _pronto(horario, horario.pet)
    _escolher(horario, abertas.terca, horario.pet)
    assert 'aria-current="true"' in _pagina(horario)  # controle

    _pronto(horario, horario.mel)

    assert 'aria-current="true"' not in _pagina(horario)
    assert horario.client.get(f"{_base(horario.fornecedor)}/confirmar/").status_code == 302


@pytest.mark.django_db
def test_tirar_pet_do_carrinho_derruba_a_escolha(horario, abertas):
    _pronto(horario, horario.pet, horario.mel)
    _escolher(horario, abertas.dupla, horario.pet, horario.mel)
    assert 'aria-current="true"' in _pagina(horario)  # controle

    horario.client.post(f"{_carrinho(horario.fornecedor)}pets/{horario.mel.uuid}/remover/")

    assert 'aria-current="true"' not in _pagina(horario)


@pytest.mark.django_db
def test_trocar_so_a_observacao_nao_derruba_a_escolha(horario, abertas):
    _pronto(horario, horario.pet)
    _escolher(horario, abertas.terca, horario.pet)

    horario.client.post(
        f"{_carrinho(horario.fornecedor)}pets/{horario.pet.uuid}/", {"servico": [horario.banho.pk], "observacao": "tosa"}
    )

    assert 'aria-current="true"' in _pagina(horario)


@pytest.mark.django_db
def test_trocar_o_endereco_derruba_a_escolha(horario, abertas):
    outro = endereco_em(horario.cliente, horario.regiao, logradouro="Rua Outra")
    _pronto(horario, horario.pet)
    _escolher(horario, abertas.terca, horario.pet)
    assert 'aria-current="true"' in _pagina(horario)  # controle

    _escolher_endereco(horario, outro)
    html = _pagina(horario)

    assert 'aria-current="true"' not in html
    assert _onde(html) == "Rua Outra, 10"


@pytest.mark.django_db
def test_escolha_cuja_parada_lotou_depois_e_descartada_com_aviso(horario, abertas):
    _pronto(horario, horario.pet)
    _escolher(horario, abertas.terca, horario.pet)
    _ocupar(horario, abertas.terca)

    html = _pagina(horario)

    assert "O horário escolhido não está mais disponível." in html
    assert 'aria-current="true"' not in html
    assert "Revisar e confirmar" not in html


# ─── Nada de van, profissional ou estrela ───


@pytest.mark.django_db
def test_grade_nao_mostra_van_profissional_nem_estrelas(horario, abertas):
    _pronto(horario, horario.pet, horario.mel)

    html = _pagina(horario)

    assert "data-parada" in html  # controle: há grade para não ter van
    assert not re.search(r"\b(profissional|van|vans|avalia\w*)\b|★", _texto(html).lower())
    assert "Van A" not in html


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
    return SimpleNamespace(cliente=cliente, pet=pet)


@pytest.mark.django_db
def test_endereco_alheio_e_404_na_grade_e_no_carrinho(horario, abertas, alheio):
    do_outro = endereco_em(alheio.cliente, horario.regiao)
    _pronto(horario, horario.pet)

    assert horario.client.get(_url(horario), {"endereco": do_outro.uuid}).status_code == 404
    assert horario.client.get(_url(horario), {"endereco": "abc"}).status_code == 404
    assert (
        horario.client.get(_carrinho(horario.fornecedor), {"pet": horario.pet.uuid, "endereco": do_outro.uuid}).status_code
        == 404
    )
    assert horario.client.get(_url(horario), {"endereco": horario.endereco.uuid}).status_code == 302  # controle


@pytest.mark.django_db
def test_pet_alheio_e_pet_fora_do_carrinho_sao_404_no_post(horario, abertas, alheio):
    _pronto(horario, horario.pet)

    assert _escolher(horario, abertas.terca, alheio.pet).status_code == 404
    assert _escolher(horario, abertas.terca, horario.mel).status_code == 404  # é do tutor, mas não está no carrinho
    assert _escolher(horario, abertas.terca).status_code == 404  # sem pet nenhum
    assert horario.client.post(_url(horario), {"parada": abertas.terca.uuid, "pet": "abc"}).status_code == 404
    assert _escolher(horario, abertas.terca, horario.pet).status_code == 302  # controle


@pytest.mark.django_db
def test_parada_de_outro_fornecedor_e_404_e_nada_e_guardado(horario, abertas):
    de_b = _parada(horario, datetime.date(2026, 9, 22), 15, fornecedor=horario.fornecedor_b_movel)
    _pronto(horario, horario.pet)

    assert _escolher(horario, de_b, horario.pet).status_code == 404
    assert horario.client.post(_url(horario), {"parada": "abc", "pet": horario.pet.uuid}).status_code == 404
    assert horario.client.post(_url(horario), {"pet": horario.pet.uuid}).status_code == 404

    assert 'aria-current="true"' not in _pagina(horario)
    assert f'data-parada="{abertas.terca.uuid}"' in _pagina(horario)  # controle: a do próprio fornecedor aparece


@pytest.mark.django_db
def test_sessao_com_endereco_e_escolha_alheios_e_ignorada(horario, abertas, alheio):
    do_outro = endereco_em(alheio.cliente, horario.regiao, logradouro="Rua do Outro Tutor")
    _pronto(horario, horario.pet)
    sessao = horario.client.session
    chave = f"carrinho:{horario.fornecedor.uuid}"
    sessao[chave] = {
        **sessao[chave],
        "endereco": do_outro.pk,
        "escolha": {"parada": abertas.terca.pk, "pets": [alheio.pet.pk], "endereco": do_outro.pk},
    }
    sessao.save()

    resposta = horario.client.get(_url(horario))
    html = resposta.content.decode()

    assert resposta.status_code == 200
    assert f'data-parada="{abertas.terca.uuid}"' in html  # controle: o endereço do tutor segue valendo
    assert "Rua do Outro Tutor" not in html
    assert str(do_outro.uuid) not in html  # nem pelo identificador público
    assert 'aria-current="true"' not in html
    assert "Rex" not in html


@pytest.mark.django_db
def test_sessao_com_escolha_de_parada_de_outro_fornecedor_e_ignorada(horario, abertas):
    de_b = _parada(horario, datetime.date(2026, 9, 22), 15, fornecedor=horario.fornecedor_b_movel)
    _pronto(horario, horario.pet)
    sessao = horario.client.session
    chave = f"carrinho:{horario.fornecedor.uuid}"
    sessao[chave] = {
        **sessao[chave],
        "escolha": {"parada": de_b.pk, "pets": [horario.pet.pk], "endereco": horario.endereco.pk},
    }
    sessao.save()

    assert 'aria-current="true"' not in _pagina(horario)
    assert horario.client.get(f"{_base(horario.fornecedor)}/confirmar/").status_code == 302


@pytest.mark.django_db
@pytest.mark.parametrize("lixo", ["texto", 7, None, [], {"parada": "x", "pets": "y", "endereco": []}, {"parada": True}])
def test_lixo_na_sessao_nao_derruba_a_tela(horario, abertas, lixo):
    _pronto(horario, horario.pet)
    sessao = horario.client.session
    chave = f"carrinho:{horario.fornecedor.uuid}"
    sessao[chave] = {**sessao[chave], "endereco": lixo, "escolha": lixo}
    sessao.save()

    html = _pagina(horario)

    assert f'data-parada="{abertas.terca.uuid}"' in html  # cai no endereço padrão, e a grade aparece
    assert horario.client.get(f"{_base(horario.fornecedor)}/confirmar/").status_code == 302


# ─── Acesso ───

# (método, caminho, corpo, o que a rota devolve com o fornecedor ATIVO, o pet no carrinho e uma
# escolha feita) — o controle positivo que separa o 404 do inativo de uma rota que não existe.
ROTAS = [
    ("get", "horario/", {}, 200),
    ("post", "horario/", {"parada": "{parada}", "pet": "{pet}"}, 302),
    ("get", "confirmar/", {}, 200),
]


def _chamar(h, parada, metodo, sufixo, corpo, client=None):
    url = f"{_base(h.fornecedor)}/{sufixo}"
    corpo = {
        chave: valor.format(pet=h.pet.uuid, parada=parada.uuid) if isinstance(valor, str) else valor
        for chave, valor in corpo.items()
    }
    chamada = getattr(client or h.client, metodo)
    return chamada(url, corpo) if metodo == "post" else chamada(url)


@pytest.mark.django_db
@pytest.mark.parametrize(("metodo", "sufixo", "corpo", "esperado"), ROTAS)
def test_anonimo_vai_para_o_login(horario, abertas, client, metodo, sufixo, corpo, esperado):
    _pronto(horario, horario.pet)
    _escolher(horario, abertas.terca, horario.pet)
    assert _chamar(horario, abertas.terca, metodo, sufixo, corpo).status_code == esperado  # controle

    client.logout()
    resposta = _chamar(horario, abertas.terca, metodo, sufixo, corpo, client)

    assert resposta.status_code == 302
    assert resposta["Location"].startswith("/entrar/")


@pytest.mark.django_db
@pytest.mark.parametrize(("metodo", "sufixo", "corpo", "esperado"), ROTAS)
def test_fornecedor_inativo_e_404(horario, abertas, metodo, sufixo, corpo, esperado):
    _pronto(horario, horario.pet)
    _escolher(horario, abertas.terca, horario.pet)
    assert _chamar(horario, abertas.terca, metodo, sufixo, corpo).status_code == esperado  # controle

    Fornecedor.objects.filter(pk=horario.fornecedor.pk).update(status=Fornecedor.Status.PAUSADO)

    assert _chamar(horario, abertas.terca, metodo, sufixo, corpo).status_code == 404


@pytest.mark.django_db
def test_metodo_errado_e_405(horario):
    assert horario.client.put(_url(horario)).status_code == 405
    assert horario.client.put(f"{_base(horario.fornecedor)}/confirmar/").status_code == 405
