"""T-076 — "Dados do pet shop" e os logins da equipe (`docs/arch/telas.md` §17.11.19 F,
itens 26–28; `docs/arch/seguranca-lgpd.md` §16.6; `dados-do-pet-shop.html`).

- **Logins da equipe (`OPERADOR`)**: `{empresa}.{posto}`, único entre empresas; o
  dono define e troca a senha; **trocar a senha ou desativar encerra as sessões
  abertas**; **reativar exige senha nova**; a recuperação responde pelo formato.
- **A mudança vale para as reservas novas, e o que já foi vendido é cumprido**:
  remover pessoa ou van com reserva futura (ou viagem do taxi dog) é recusado; tirar
  uma função também; tirar uma cidade não altera reservas marcadas.
- **Endereço da loja aprovado** → um aviso a cada tutor com reserva futura (simulado).
- **Só o dono**: o `OPERADOR` leva 403, e a pessoa de outra empresa é 404 (§16.1).

Relógio em 16/09/2026 (quarta) às 9h de parede; a agenda é a de 21/09.
"""

import datetime
from decimal import Decimal

import pytest
from django.contrib.auth import get_user_model
from django.urls import reverse

from agendamentos.models import Reserva, SentidoViagem, StatusAgendamento, ViagemTaxiDog
from fornecedores import dados_do_pet_shop as dados
from fornecedores import logins_da_equipe as logins
from fornecedores import mudancas, services
from fornecedores.cadastro import DadoRecusado, DadosDaEmpresa, EnderecoDaLoja
from fornecedores.models import AcaoAdministrativa, AtendimentoRegiao, Empresa, Fornecedor, Profissional
from notificacoes import services as notificacoes
from notificacoes.models import MensagemEnviada, StatusEntrega, TipoMensagem
from nucleo.tempo import instante_local
from regioes.models import Regiao
from tests.apoio_agenda import criar_agendamento

DIA = datetime.date(2026, 9, 21)
SENHA = "cachorro-feliz-2026"
SENHA_NOVA = "gato-contente-2027"
Mudanca = AcaoAdministrativa.Mudanca


def as_(hora, minuto=0, dia=DIA):
    return instante_local(dia, datetime.time(hora, minuto))


def _entrar(client, usuario, senha=SENHA):
    assert client.login(username=usuario, password=senha)


def _sessao_viva(client):
    """A agenda do dia é do `Membro`: 200 com a sessão viva, 302 para o login sem ela."""
    return client.get(reverse("agenda_do_dia")).status_code == 200


# ─── Logins da equipe ───


@pytest.mark.django_db
def test_login_novo_tem_o_prefixo_da_empresa_sem_email_nem_celular(duas_empresas):
    empresa, loja = duas_empresas.empresa_a, duas_empresas.fornecedor_a_fixo
    Fornecedor.objects.filter(pk=loja.pk).update(nome="Pet Shop Amigo Fiel")
    loja.refresh_from_db()

    usuario = logins.criar_login(empresa, loja, "Ana Souza", SENHA)

    assert usuario.username == "amigofiel.ana-souza"
    assert usuario.email == "" and not hasattr(usuario, "perfil_cliente")
    membro = usuario.membros.get()
    assert (membro.empresa, membro.fornecedor, membro.papel) == (empresa, loja, "OPERADOR")
    # O prefixo fica fixo: mudar o nome do pet shop não muda o login de ninguém.
    Fornecedor.objects.filter(pk=loja.pk).update(nome="Outro Nome")
    loja.refresh_from_db()
    assert logins.criar_login(empresa, loja, "balcao", SENHA).username == "amigofiel.balcao"


@pytest.mark.django_db
def test_nome_de_usuario_e_unico_entre_empresas(duas_empresas):
    """Duas empresas com o mesmo nome ganham prefixos diferentes; o mesmo posto vale
    nas duas, e o repetido na mesma empresa é recusado sem falar da outra."""
    d = duas_empresas
    Fornecedor.objects.filter(pk__in=[d.fornecedor_a_fixo.pk, d.fornecedor_b_fixo.pk]).update(nome="Amigo Fiel")
    d.fornecedor_a_fixo.refresh_from_db()
    d.fornecedor_b_fixo.refresh_from_db()

    a = logins.criar_login(d.empresa_a, d.fornecedor_a_fixo, "balcao", SENHA)
    b = logins.criar_login(d.empresa_b, d.fornecedor_b_fixo, "balcao", SENHA)

    assert (a.username, b.username) == ("amigofiel.balcao", "amigofiel2.balcao")
    with pytest.raises(DadoRecusado) as recusa:
        logins.criar_login(d.empresa_a, d.fornecedor_a_fixo, "Balcão", SENHA)
    assert recusa.value.erros["posto"] == logins.MENSAGEM_JA_EXISTE


@pytest.mark.django_db
@pytest.mark.parametrize("posto", ["", "a", "ana.souza", "ana@x", "-ana"])
def test_posto_fora_do_formato_e_recusado(duas_empresas, posto):
    with pytest.raises(DadoRecusado) as recusa:
        logins.criar_login(duas_empresas.empresa_a, duas_empresas.fornecedor_a_fixo, posto, SENHA)
    assert recusa.value.erros == {"posto": logins.MENSAGEM_POSTO}
    assert duas_empresas.empresa_a.membros.filter(papel="OPERADOR").count() == 1  # só o da fixture


@pytest.mark.django_db
def test_senha_fraca_e_recusada_no_campo(duas_empresas):
    with pytest.raises(DadoRecusado) as recusa:
        logins.criar_login(duas_empresas.empresa_a, duas_empresas.fornecedor_a_fixo, "ana", "123")
    assert "senha" in recusa.value.erros
    assert duas_empresas.empresa_a.membros.filter(papel="OPERADOR").count() == 1  # só o da fixture


@pytest.mark.django_db
def test_trocar_a_senha_encerra_as_sessoes_abertas(client, duas_empresas):
    usuario = logins.criar_login(duas_empresas.empresa_a, duas_empresas.fornecedor_a_fixo, "ana", SENHA)
    _entrar(client, usuario.username)
    assert _sessao_viva(client)

    logins.trocar_senha(duas_empresas.empresa_a, usuario.uuid, SENHA_NOVA)

    assert not _sessao_viva(client)
    assert not client.login(username=usuario.username, password=SENHA)
    _entrar(client, usuario.username, SENHA_NOVA)


@pytest.mark.django_db
def test_desativar_encerra_as_sessoes_e_reativar_exige_senha_nova(client, duas_empresas):
    empresa = duas_empresas.empresa_a
    usuario = logins.criar_login(empresa, duas_empresas.fornecedor_a_fixo, "ana", SENHA)
    _entrar(client, usuario.username)

    logins.desativar(empresa, usuario.uuid)

    assert not _sessao_viva(client)
    assert not client.login(username=usuario.username, password=SENHA)
    with pytest.raises(DadoRecusado) as recusa:
        logins.reativar(empresa, usuario.uuid, "")
    assert recusa.value.erros == {"senha": logins.MENSAGEM_SENHA}
    usuario.refresh_from_db()
    assert not usuario.is_active

    logins.reativar(empresa, usuario.uuid, SENHA_NOVA)

    # A senha antiga não volta a valer.
    assert not client.login(username=usuario.username, password=SENHA)
    _entrar(client, usuario.username, SENHA_NOVA)


@pytest.mark.django_db
def test_login_de_outra_empresa_nao_existe_para_o_dono(duas_empresas):
    usuario = logins.criar_login(duas_empresas.empresa_b, duas_empresas.fornecedor_b_fixo, "beto", SENHA)
    for acao in (
        lambda: logins.trocar_senha(duas_empresas.empresa_a, usuario.uuid, SENHA_NOVA),
        lambda: logins.desativar(duas_empresas.empresa_a, usuario.uuid),
        lambda: logins.reativar(duas_empresas.empresa_a, usuario.uuid, SENHA_NOVA),
    ):
        with pytest.raises(logins.LoginNaoEncontrado):
            acao()
    usuario.refresh_from_db()
    assert usuario.is_active and usuario.check_password(SENHA)


@pytest.mark.django_db
def test_entrar_aceita_o_usuario_da_equipe(client, duas_empresas):
    usuario = logins.criar_login(duas_empresas.empresa_a, duas_empresas.fornecedor_a_fixo, "ana", SENHA)

    resposta = client.post(reverse("entrar"), {"username": usuario.username, "password": SENHA})

    assert resposta.status_code == 302
    assert _sessao_viva(client)


@pytest.mark.django_db
@pytest.mark.parametrize("existe", [True, False])
def test_recuperacao_com_formato_de_usuario_nunca_revela_se_existe(client, duas_empresas, existe):
    from django.core import mail

    if existe:
        usuario = logins.criar_login(duas_empresas.empresa_a, duas_empresas.fornecedor_a_fixo, "ana", SENHA)
        assert usuario.username == "fixo.ana"
    resposta = client.post(reverse("esqueci_a_senha"), {"email": "fixo.ana"})

    assert resposta.status_code == 200
    assert "Logins da equipe não recuperam a senha por aqui. Peça ao responsável pelo pet shop." in resposta.content.decode()
    assert mail.outbox == []


# ─── Equipe: tirar função, remover ───


@pytest.fixture
def equipe(agenda):
    """O Rafael (`profissional_a2`) atende e dirige o taxi dog do Pet Shop A; o
    Jorge também dirige."""
    a = agenda
    Profissional.objects.filter(pk=a.profissional_a2.pk).update(dirige=True)
    a.profissional_a2.refresh_from_db()
    a.jorge = Profissional.objects.create(fornecedor=a.fornecedor_a_fixo, nome="Jorge", dirige=True)
    return a


def _reservas_de_antes(d):
    """As reservas da fixture nasceram no relógio de verdade (depois de 2026-09): o
    aviso de endereço só vai a quem reservou ANTES da aprovação."""
    Reserva.objects.filter(fornecedor__empresa__in=[d.empresa_a, d.empresa_b]).update(
        criado_em=instante_local(datetime.date(2026, 9, 1), datetime.time(9))
    )


def _viagem(d, inicio, fim, motorista):
    return ViagemTaxiDog.objects.create(
        fornecedor=d.fornecedor_a_fixo,
        veiculo=d.veiculo_a,
        motorista=motorista,
        sentido=SentidoViagem.IDA,
        data=inicio.date(),
        janela_inicio=inicio,
        janela_fim=fim,
    )


@pytest.mark.django_db
def test_remover_pessoa_com_banho_e_viagem_futuros_e_recusado_e_lista_os_dois(equipe, relogio):
    rafael = equipe.profissional_a2
    criar_agendamento(equipe, as_(10), as_(11), profissional=rafael)
    _viagem(equipe, as_(14), as_(15), rafael)

    with pytest.raises(DadoRecusado) as recusa:
        dados.remover_pessoa(equipe.fornecedor_a_fixo, rafael)

    assert "banho marcado em 21/09 às 10h" in recusa.value.erros["remover"]
    assert "motorista do taxi dog em 21/09 às 14h" in recusa.value.erros["remover"]
    rafael.refresh_from_db()
    assert rafael.ativo
    compromissos = dados.compromissos_da_pessoa(rafael)
    assert (len(compromissos.banhos), len(compromissos.viagens)) == (1, 1)
    assert dados.frase_do_bloqueio("Rafael", compromissos) == (
        "Rafael tem 1 banho e 1 viagem do taxi dog marcados. Passe os banhos para outra pessoa "
        "e troque o motorista da viagem antes de remover."
    )


@pytest.mark.django_db
def test_controle_remover_pessoa_sem_compromisso_desativa(equipe, relogio):
    ontem = datetime.date(2026, 9, 15)
    criar_agendamento(equipe, as_(10, dia=ontem), as_(11, dia=ontem), profissional=equipe.profissional_a2)

    dados.remover_pessoa(equipe.fornecedor_a_fixo, equipe.profissional_a2)

    equipe.profissional_a2.refresh_from_db()
    assert not equipe.profissional_a2.ativo  # desativada: o histórico de quem atendeu continua


@pytest.mark.django_db
def test_tirar_funcao_de_quem_tem_viagem_e_recusado_e_nada_muda(equipe, relogio):
    rafael = equipe.profissional_a2
    _viagem(equipe, as_(14), as_(15), rafael)

    with pytest.raises(DadoRecusado) as recusa:
        dados.salvar_pessoa(equipe.fornecedor_a_fixo, rafael, "Rafael", atende=True, dirige=False)

    assert recusa.value.erros == {
        "funcao": "Rafael é motorista do taxi dog em 21/09 às 14h. Troque o motorista da viagem antes."
    }
    rafael.refresh_from_db()
    assert (rafael.atende, rafael.dirige) == (True, True)


@pytest.mark.django_db
def test_ultima_pessoa_que_dirige_do_taxi_dog_nao_sai(equipe, relogio):
    loja = equipe.fornecedor_a_fixo
    Fornecedor.objects.filter(pk=loja.pk).update(
        taxi_dog_modo=Fornecedor.TaxiDogModo.INCLUSO, deslocamento_medio_minutos=15
    )
    loja.refresh_from_db()
    dados.remover_pessoa(loja, equipe.jorge)  # sobra o Rafael

    with pytest.raises(DadoRecusado) as recusa:
        dados.remover_pessoa(loja, equipe.profissional_a2)

    frase = "Rafael é a única pessoa que dirige o taxi dog. Cadastre outra pessoa que dirige, ou deixe de oferecer o taxi dog, antes."
    assert recusa.value.erros == {"remover": frase}
    assert dados.ultima_que_dirige(loja, equipe.profissional_a2) == frase


@pytest.mark.django_db
def test_pet_movel_ganha_a_equipe_com_as_duas_funcoes(client, agenda):
    movel = agenda.fornecedor_a_movel
    pessoa = dados.salvar_pessoa(movel, None, "Paula", atende=True, dirige=True)
    client.force_login(agenda.membro_dono_a.user)

    pagina = client.get(f"{reverse('dados_do_pet_shop')}?unidade={movel.uuid}").content.decode()

    assert 'data-secao="equipe"' in pagina and 'data-secao="vans"' in pagina
    assert "Paula" in pagina and "atende e dirige a van" in pagina
    assert (pessoa.atende, pessoa.dirige, pessoa.fornecedor) == (True, True, movel)


@pytest.mark.django_db
def test_remover_van_com_atendimento_futuro_e_recusado(agenda, relogio):
    criar_agendamento(
        agenda,
        as_(11),
        as_(12),
        reserva=agenda.reserva_a_movel,
        van=agenda.van_a,
        parada_movel=agenda.parada_a,
    )

    with pytest.raises(DadoRecusado) as recusa:
        dados.remover_van(agenda.fornecedor_a_movel, agenda.van_a)

    assert "remaneje antes de desativar" in recusa.value.erros["remover"]
    agenda.van_a.refresh_from_db()
    assert agenda.van_a.ativa
    assert len(dados.compromissos_da_van(agenda.van_a)) == 1


@pytest.mark.django_db
def test_tirar_uma_cidade_nao_altera_reservas_marcadas(agenda, relogio):
    """A área é cobertura, não agenda (§3.5.5.8): o atendimento já marcado na cidade
    que saiu continua como estava."""
    movel = agenda.fornecedor_a_movel
    marcado = criar_agendamento(
        agenda, as_(11), as_(12), reserva=agenda.reserva_a_movel, van=agenda.van_a, parada_movel=agenda.parada_a
    )
    outra = Regiao.objects.create(nome="Outra Cidade", uf="SP", tipo=Regiao.Tipo.CIDADE)

    services.salvar_onde_atende(movel, {outra.pk: services.CIDADE_INTEIRA})

    assert not AtendimentoRegiao.objects.filter(fornecedor=movel, regiao=agenda.regiao).exists()
    marcado.refresh_from_db()
    assert (marcado.status, marcado.inicio, marcado.van_id) == (StatusAgendamento.AGUARDANDO_PAGAMENTO, as_(11), agenda.van_a.pk)


# ─── Empresa: CNPJ novo vai para análise ───


@pytest.mark.django_db
def test_cnpj_novo_pede_confirmacao_e_fica_pendente_os_outros_campos_gravam_direto(duas_empresas):
    loja = duas_empresas.fornecedor_a_fixo
    novo = DadosDaEmpresa(tipo="", nome="A Fixo Novo", razao_social="Razão Nova Ltda", cnpj="45.723.174/0001-10", telefone="(11) 4455-6677")

    with pytest.raises(dados.ConfirmarCnpj):
        dados.salvar_empresa(loja, novo)
    assert dados.salvar_empresa(loja, novo, confirmou_cnpj=True) is True

    loja.refresh_from_db()
    empresa = loja.empresa
    assert (loja.nome, empresa.razao_social, loja.telefone_contato) == ("A Fixo Novo", "Razão Nova Ltda", "(11) 4455-6677")
    assert (empresa.cnpj, empresa.cnpj_novo) == ("11111111000111", "45723174000110")


@pytest.mark.django_db
def test_cnpj_de_outra_empresa_e_recusado_no_campo_e_nao_vira_pendencia(duas_empresas):
    loja = duas_empresas.fornecedor_a_fixo
    Empresa.objects.filter(pk=duas_empresas.empresa_b.pk).update(cnpj="19131243000197")
    outro = DadosDaEmpresa(tipo="", nome="A Fixo", razao_social="X Ltda", cnpj="19.131.243/0001-97", telefone="(11) 4455-6677")

    with pytest.raises(DadoRecusado) as recusa:
        dados.salvar_empresa(loja, outro, confirmou_cnpj=True)

    assert "já está cadastrado" in recusa.value.erros["cnpj"]
    loja.empresa.refresh_from_db()
    assert loja.empresa.cnpj_novo is None


# ─── Endereço novo aprovado → aviso a cada tutor com reserva futura ───


@pytest.mark.django_db
def test_endereco_aprovado_avisa_cada_reserva_futura_uma_vez(agenda, relogio):
    d = agenda
    loja = d.fornecedor_a_fixo
    Fornecedor.objects.filter(pk=loja.pk).update(
        endereco_latitude=Decimal("-23.600000"), endereco_longitude=Decimal("-46.500000")
    )
    loja.refresh_from_db()
    criar_agendamento(d, as_(10), as_(11), profissional=d.profissional_a)  # reserva futura da loja
    passado = criar_agendamento(
        d, as_(10, dia=datetime.date(2026, 9, 15)), as_(11, dia=datetime.date(2026, 9, 15)),
        profissional=d.profissional_a2, reserva=Reserva.objects.create(fornecedor=loja, cliente=d.cliente),
    )
    criar_agendamento(d, as_(10), as_(11), profissional=d.profissional_b, reserva=d.reserva_b_fixo)  # outra loja
    _reservas_de_antes(d)
    equipe_da_plataforma = get_user_model().objects.create_user(username="dona", is_staff=True, is_superuser=True)
    mudancas.pedir_troca_de_endereco(
        loja, EnderecoDaLoja(cep="09040-000", logradouro="Rua das Figueiras", numero="300", complemento="", bairro_texto="")
    )

    mudancas.aprovar_mudanca(loja, Mudanca.ENDERECO, equipe_da_plataforma, latitude="-23,6650", longitude="-46,5400")
    notificacoes.varrer(relogio.momento)
    notificacoes.varrer(relogio.momento)  # a mesma aprovação nunca avisa duas vezes

    avisos = MensagemEnviada.objects.filter(tipo=TipoMensagem.ENDERECO_NOVO)
    assert list(avisos.values_list("reserva_id", "status_entrega", "faixa")) == [
        (d.reserva_a_fixo.pk, StatusEntrega.SIMULADA, 1)
    ]
    assert not avisos.filter(reserva=passado.reserva).exists()


@pytest.mark.django_db
def test_endereco_aprovado_respeita_a_janela_de_silencio(agenda, relogio):
    d = agenda
    loja = d.fornecedor_a_fixo
    criar_agendamento(d, as_(10), as_(11), profissional=d.profissional_a)
    _reservas_de_antes(d)
    dona = get_user_model().objects.create_user(username="dona", is_staff=True, is_superuser=True)
    relogio.momento = instante_local(datetime.date(2026, 9, 16), datetime.time(22))
    mudancas.pedir_troca_de_endereco(
        loja, EnderecoDaLoja(cep="09040-000", logradouro="Rua das Figueiras", numero="300", complemento="", bairro_texto="")
    )
    mudancas.aprovar_mudanca(loja, Mudanca.ENDERECO, dona, latitude="-23,6650", longitude="-46,5400")

    notificacoes.varrer(relogio.momento)
    assert not MensagemEnviada.objects.filter(tipo=TipoMensagem.ENDERECO_NOVO).exists()

    relogio.momento = instante_local(datetime.date(2026, 9, 17), datetime.time(7, 5))
    notificacoes.varrer(relogio.momento)
    assert MensagemEnviada.objects.filter(tipo=TipoMensagem.ENDERECO_NOVO, status_entrega=StatusEntrega.SIMULADA).count() == 1


# ─── As telas: só o dono, e só o que é dele ───


@pytest.mark.django_db
def test_operador_leva_403_nas_telas_do_dono(client, duas_empresas):
    client.force_login(duas_empresas.membro_operador_a_fixo.user)
    for rota in ("dados_do_pet_shop", "dados_empresa", "dados_login_novo", "dados_pessoa_nova"):
        assert client.get(reverse(rota)).status_code == 403, rota


@pytest.mark.django_db
def test_pessoa_e_login_de_outra_empresa_sao_404(client, duas_empresas):
    login_b = logins.criar_login(duas_empresas.empresa_b, duas_empresas.fornecedor_b_fixo, "beto", SENHA)
    client.force_login(duas_empresas.membro_dono_a.user)

    assert client.get(reverse("dados_pessoa", args=[duas_empresas.profissional_b.uuid])).status_code == 404
    assert client.post(reverse("dados_remover_pessoa", args=[duas_empresas.profissional_b.uuid])).status_code == 404
    assert client.post(reverse("dados_login_desativar", args=[login_b.uuid])).status_code == 404
    login_b.refresh_from_db()
    assert login_b.is_active


@pytest.mark.django_db
def test_dono_cria_login_pela_tela_e_ve_na_lista(client, duas_empresas):
    client.force_login(duas_empresas.membro_dono_a.user)

    resposta = client.post(reverse("dados_login_novo"), {"posto": "ana", "senha": SENHA})

    assert resposta.status_code == 302
    pagina = client.get(reverse("dados_do_pet_shop")).content.decode()
    assert "fixo.ana" in pagina and "Um login para cada pessoa da equipe" in pagina


@pytest.mark.django_db
def test_antes_da_aprovacao_a_tela_leva_ao_cadastro(client, duas_empresas):
    Fornecedor.objects.filter(empresa=duas_empresas.empresa_a).update(status=Fornecedor.Status.RASCUNHO)
    client.force_login(duas_empresas.membro_dono_a.user)

    assert client.get(reverse("dados_do_pet_shop")).url == reverse("cadastro_fornecedor")


@pytest.mark.django_db
def test_todas_as_telas_abrem_para_o_dono(client, equipe, relogio):
    """Cada tela de "Dados do pet shop" renderiza (fixo e móvel), com os estados que
    mudam o desenho: CNPJ e endereço em análise, bloqueio por compromisso, login
    desativado."""
    d = equipe
    rafael = d.profissional_a2
    criar_agendamento(d, as_(10), as_(11), profissional=rafael)
    _viagem(d, as_(14), as_(15), rafael)
    ana = logins.criar_login(d.empresa_a, d.fornecedor_a_fixo, "ana", SENHA)
    beto = logins.criar_login(d.empresa_a, d.fornecedor_a_fixo, "beto", SENHA)
    logins.desativar(d.empresa_a, beto.uuid)
    mudancas.pedir_troca_de_endereco(
        d.fornecedor_a_fixo,
        EnderecoDaLoja(cep="09040-000", logradouro="Rua das Figueiras", numero="300", complemento="", bairro_texto=""),
    )
    client.force_login(d.membro_dono_a.user)
    movel = f"?unidade={d.fornecedor_a_movel.uuid}"

    paginas = {
        reverse("dados_do_pet_shop"): ["O endereço novo está em análise.", "fixo.ana", "desativado", "Rafael"],
        reverse("dados_do_pet_shop") + movel: ['data-secao="vans"', "Van A"],
        reverse("dados_empresa"): ["Razão social"],
        reverse("dados_pessoa_nova"): ["Atende", "Dirige o taxi dog"],
        reverse("dados_pessoa", args=[rafael.uuid]): ["Rafael"],
        reverse("dados_remover_pessoa", args=[rafael.uuid]): ["Ainda não dá para remover Rafael", "Remanejar", "Trocar motorista"],
        reverse("dados_remover_pessoa", args=[d.profissional_a.uuid]): ["Remover Amanda?"],
        reverse("dados_van_nova") + movel: ["Apelido"],
        reverse("dados_van", args=[d.van_a.uuid]) + movel: ["Van A"],
        reverse("dados_remover_van", args=[d.van_a.uuid]) + movel: ["Remover Van A?"],
        reverse("dados_login_novo"): ["fixo."],
        reverse("dados_login_senha", args=[ana.uuid]): ["Quem estiver usando este login sai na hora"],
        reverse("dados_login_desativar", args=[ana.uuid]): ["Desativar fixo.ana?"],
        reverse("dados_login_reativar", args=[beto.uuid]): ["A senha antiga não volta a valer."],
    }
    for url, textos in paginas.items():
        resposta = client.get(url)
        assert resposta.status_code == 200, url
        pagina = resposta.content.decode()
        for texto in textos:
            assert texto in pagina, (url, texto)
    # O endereço já em análise: "Editar" leva de volta, sem um segundo pedido.
    assert client.get(reverse("dados_endereco")).url == reverse("dados_do_pet_shop")


@pytest.mark.django_db
def test_cnpj_mudado_na_tela_pede_confirmacao(client, duas_empresas):
    loja = duas_empresas.fornecedor_a_fixo
    client.force_login(duas_empresas.membro_dono_a.user)
    campos = {"nome": loja.nome, "razao_social": "Empresa A Ltda", "cnpj": "45.723.174/0001-10", "telefone": "(11) 4455-6677"}

    pagina = client.post(reverse("dados_empresa"), campos).content.decode()

    assert "Enviar o CNPJ novo para análise?" in pagina
    loja.empresa.refresh_from_db()
    assert loja.empresa.cnpj_novo is None
    assert client.post(reverse("dados_empresa"), {**campos, "confirmo_cnpj": "sim"}).status_code == 302
    pagina = client.get(reverse("dados_do_pet_shop")).content.decode()
    assert "O CNPJ novo está em análise." in pagina and "45.723.174/0001-10" in pagina


# ─── Correções dos revisores ───


@pytest.mark.django_db
def test_conta_que_nao_e_so_login_de_equipe_nao_e_mexida_pelo_dono(duas_empresas):
    """O operador da A que também é dono da B (ou tutor, ou da plataforma): trocar a
    senha valeria para a conta inteira — o dono da A não mexe (§16.1, §16.6)."""
    from contas.models import Membro, PerfilCliente

    d = duas_empresas
    usuario = logins.criar_login(d.empresa_a, d.fornecedor_a_fixo, "ana", SENHA)
    Membro.objects.create(user=usuario, empresa=d.empresa_b, papel=Membro.Papel.DONO)
    with pytest.raises(logins.LoginNaoEncontrado):
        logins.trocar_senha(d.empresa_a, usuario.uuid, SENHA_NOVA)
    with pytest.raises(logins.LoginNaoEncontrado):
        logins.desativar(d.empresa_a, usuario.uuid)

    outro = logins.criar_login(d.empresa_a, d.fornecedor_a_fixo, "bia", SENHA)
    PerfilCliente.objects.create(user=outro, telefone="11988887777")
    with pytest.raises(logins.LoginNaoEncontrado):
        logins.desativar(d.empresa_a, outro.uuid)

    staff = logins.criar_login(d.empresa_a, d.fornecedor_a_fixo, "caio", SENHA)
    get_user_model().objects.filter(pk=staff.pk).update(is_staff=True)
    with pytest.raises(logins.LoginNaoEncontrado):
        logins.trocar_senha(d.empresa_a, staff.uuid, SENHA_NOVA)
    for u in (usuario, outro, staff):
        u.refresh_from_db()
        assert u.is_active and u.check_password(SENHA)


@pytest.mark.django_db
def test_dono_preso_a_uma_unidade_so_alcanca_os_logins_dela(client, duas_empresas):
    d = duas_empresas
    da_movel = logins.criar_login(d.empresa_a, d.fornecedor_a_movel, "rui", SENHA)
    d.membro_dono_a.fornecedor = d.fornecedor_a_fixo
    d.membro_dono_a.save()
    client.force_login(d.membro_dono_a.user)

    assert client.post(reverse("dados_login_desativar", args=[da_movel.uuid])).status_code == 404
    assert client.get(reverse("dados_empresa")).status_code == 403  # razão social e CNPJ são da empresa
    da_movel.refresh_from_db()
    assert da_movel.is_active


@pytest.mark.django_db
def test_prefixo_nao_comeca_um_login_que_ja_existe(duas_empresas):
    get_user_model().objects.create_user(username="fixo.amanda")  # de antes da T-076 (seed, Admin)

    usuario = logins.criar_login(duas_empresas.empresa_a, duas_empresas.fornecedor_a_fixo, "amanda", SENHA)

    assert usuario.username == "fixo2.amanda"


def _aprovar_endereco(loja, dona, numero="300"):
    mudancas.pedir_troca_de_endereco(
        loja, EnderecoDaLoja(cep="09040-000", logradouro="Rua das Figueiras", numero=numero, complemento="", bairro_texto="")
    )
    mudancas.aprovar_mudanca(loja, Mudanca.ENDERECO, dona, latitude="-23,6650", longitude="-46,5400")


@pytest.mark.django_db
def test_reserva_criada_depois_da_aprovacao_nao_e_avisada(agenda, relogio):
    d = agenda
    dona = get_user_model().objects.create_user(username="dona", is_staff=True, is_superuser=True)
    relogio.momento = instante_local(datetime.date(2026, 9, 16), datetime.time(22))
    _aprovar_endereco(d.fornecedor_a_fixo, dona)
    relogio.momento = instante_local(datetime.date(2026, 9, 16), datetime.time(23))
    nova = Reserva.objects.create(fornecedor=d.fornecedor_a_fixo, cliente=d.cliente)  # já viu o endereço novo
    criar_agendamento(d, as_(10), as_(11), profissional=d.profissional_a, reserva=nova)

    relogio.momento = instante_local(datetime.date(2026, 9, 17), datetime.time(7, 5))
    notificacoes.varrer(relogio.momento)

    assert not MensagemEnviada.objects.filter(tipo=TipoMensagem.ENDERECO_NOVO).exists()


@pytest.mark.django_db
def test_duas_aprovacoes_seguidas_dao_um_aviso_so(agenda, relogio):
    d = agenda
    criar_agendamento(d, as_(10), as_(11), profissional=d.profissional_a)
    _reservas_de_antes(d)
    dona = get_user_model().objects.create_user(username="dona", is_staff=True, is_superuser=True)
    relogio.momento = instante_local(datetime.date(2026, 9, 16), datetime.time(21, 10))
    _aprovar_endereco(d.fornecedor_a_fixo, dona, "300")
    relogio.momento = instante_local(datetime.date(2026, 9, 16), datetime.time(21, 40))
    _aprovar_endereco(d.fornecedor_a_fixo, dona, "310")

    relogio.momento = instante_local(datetime.date(2026, 9, 17), datetime.time(7, 5))
    notificacoes.varrer(relogio.momento)

    assert list(MensagemEnviada.objects.filter(tipo=TipoMensagem.ENDERECO_NOVO).values_list("faixa", flat=True)) == [2]


@pytest.mark.django_db
@pytest.mark.parametrize("preso_a_unidade", [True, False])
def test_so_o_dono_da_empresa_inteira_cancela_a_troca_de_cnpj(client, duas_empresas, preso_a_unidade):
    """O CNPJ é da empresa inteira (§16.1): o dono preso a uma unidade vê a troca em
    análise, sem o botão, e o POST direto leva 403 sem mexer nela. O controle: o dono da
    empresa inteira cancela."""
    d = duas_empresas
    membro = d.membro_dono_a
    membro.fornecedor = d.fornecedor_a_fixo if preso_a_unidade else None
    membro.save()
    Empresa.objects.filter(pk=d.empresa_a.pk).update(cnpj_novo="45723174000110")
    client.force_login(membro.user)
    url = reverse("dados_do_pet_shop")

    pagina = client.get(url).content.decode()
    resposta = client.post(url, {"acao": "cancelar_cnpj"})

    assert "O CNPJ novo está em análise." in pagina
    assert ('value="cancelar_cnpj"' in pagina) is not preso_a_unidade
    assert resposta.status_code == (403 if preso_a_unidade else 302)
    assert Empresa.objects.get(pk=d.empresa_a.pk).cnpj_novo == ("45723174000110" if preso_a_unidade else None)


@pytest.mark.django_db
def test_dono_preso_a_unidade_ainda_cancela_a_troca_do_endereco_dela(client, duas_empresas):
    d = duas_empresas
    d.membro_dono_a.fornecedor = d.fornecedor_a_fixo
    d.membro_dono_a.save()
    Fornecedor.objects.filter(pk=d.fornecedor_a_fixo.pk).update(
        endereco_novo_cep="09090000", endereco_novo_logradouro="Rua Nova", endereco_novo_numero="10",
        endereco_novo_complemento="", endereco_novo_bairro_texto="Jardim",
    )
    client.force_login(d.membro_dono_a.user)

    resposta = client.post(reverse("dados_do_pet_shop"), {"acao": "cancelar_endereco"})

    assert resposta.status_code == 302
    assert Fornecedor.objects.get(pk=d.fornecedor_a_fixo.pk).endereco_novo_cep is None
