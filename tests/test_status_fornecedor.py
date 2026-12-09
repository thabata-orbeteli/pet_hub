"""T-069 — status do fornecedor, CNPJ e razão social, mudanças pendentes e o
histórico de ações administrativas (`docs/arch/telas.md` §17.11.19 A, C, D;
`docs/arch/modelagem-dados.md` §3.9.1).

A busca e a reserva com fornecedor fora de `APROVADO` são provadas em
`test_busca.py`, `test_reserva.py`, `test_horarios_fixo.py` e `test_tela_carrinho.py`,
ao lado dos testes de cada uma; aqui ficam o modelo, a migration, o serviço e o
Admin.
"""

import pytest
from django.contrib import admin
from django.contrib.auth import get_user_model
from django.core.exceptions import FieldDoesNotExist, ValidationError
from django.db import connection
from django.db.migrations.executor import MigrationExecutor
from django.test import override_settings
from psycopg.errors import CheckViolation, RestrictViolation, UniqueViolation

from agendamentos.services.busca import buscar_fornecedores
from fornecedores.admin import AcaoAdministrativaAdmin, FornecedorAdmin
from fornecedores.models import AcaoAdministrativa, Empresa, Fornecedor
from fornecedores.services import (
    TRANSICOES_DE_STATUS,
    apagar_texto_dos_motivos_do_cliente,
    CadastroRecusado,
    TransicaoDeStatusInvalida,
    aprovar,
    cancelar_envio,
    conferir_cnpj,
    criar_empresa,
    enviar_para_analise,
    mudar_status,
    pausar,
    pedir_troca_de_cnpj,
    reativar,
    recusar,
)
from fornecedores.validadores import cnpj_valido
from tests.apoio_agenda import deve_falhar_com

Status = Fornecedor.Status
Acao = AcaoAdministrativa.Acao
MotivoBloqueio = AcaoAdministrativa.MotivoBloqueio
TABELA_DO_HISTORICO = AcaoAdministrativa._meta.db_table

# Dígitos verificadores conferidos à mão (módulo 11).
CNPJ_VALIDO = "11222333000181"
CNPJ_VALIDO_FORMATADO = "11.222.333/0001-81"
OUTRO_CNPJ_VALIDO = "45723174000110"
TERCEIRO_CNPJ_VALIDO = "19131243000197"


@pytest.fixture
def equipe(db):
    return get_user_model().objects.create_user(username="equipe@auzza.test", is_staff=True)


@pytest.fixture
def em_analise(duas_empresas):
    fornecedor = duas_empresas.fornecedor_a_movel
    Fornecedor.objects.filter(pk=fornecedor.pk).update(status=Status.EM_ANALISE)
    fornecedor.refresh_from_db()
    return fornecedor


# ─── O status substitui `ativo` ───


def test_fornecedor_nao_tem_mais_o_campo_ativo():
    """Os dois não convivem (§17.11.19 5a): sem o campo, uma consulta do ORM que
    ainda filtrasse por `ativo` levantaria `FieldError`, e `fornecedor.ativo` em
    Python, `AttributeError`. Template e `getattr` com padrão não levantam — esses
    ficaram conferidos por varredura no PR, não por este teste."""
    with pytest.raises(FieldDoesNotExist):
        Fornecedor._meta.get_field("ativo")
    assert Fornecedor._meta.get_field("status").default == Status.RASCUNHO


@pytest.mark.django_db
def test_a_coluna_ativo_fica_no_banco_sem_leitor_ate_a_t085():
    """Expand/contract (decidido em 09/12/2026): neste deploy o modelo esquece
    `ativo`, mas a coluna fica — o código antigo, ainda no ar durante o `migrate`,
    a consulta. Ela ganha DEFAULT false para o INSERT do código novo passar o NOT
    NULL; a T-085 a tira. E `status` tem DEFAULT no banco, pelo mesmo motivo ao
    contrário: o código antigo cria fornecedor sem mandar `status`."""
    with connection.cursor() as cursor:
        cursor.execute(
            "SELECT column_name, column_default FROM information_schema.columns"
            " WHERE table_name = %s AND column_name IN ('ativo', 'status')",
            [Fornecedor._meta.db_table],
        )
        padroes = dict(cursor.fetchall())
    assert padroes["ativo"] == "false"
    assert padroes["status"].startswith("'RASCUNHO'")


@pytest.mark.django_db
def test_fornecedor_criado_pelo_codigo_novo_grava_ativo_false_na_coluna_velha(duas_empresas):
    """Se a versão antiga voltasse ao ar (rollback), o fornecedor criado depois
    deste deploy — RASCUNHO — não apareceria na busca dela: falha fechado."""
    novo = Fornecedor.objects.create(empresa=duas_empresas.empresa_a, nome="Novo", tipo=Fornecedor.Tipo.FIXO,
                                     endereco_cep="09725000", endereco_logradouro="Rua", endereco_numero="1")
    with connection.cursor() as cursor:
        cursor.execute(f"SELECT ativo FROM {Fornecedor._meta.db_table} WHERE id = %s", [novo.pk])
        assert cursor.fetchone() == (False,)


@pytest.mark.django_db
def test_fornecedor_novo_nasce_em_rascunho_e_fora_da_busca(duas_empresas):
    """A aprovação é sempre manual (A7): criado por qualquer porta, só aparece depois dela."""
    novo = Fornecedor.objects.create(
        empresa=duas_empresas.empresa_a, nome="Novo Móvel", tipo=Fornecedor.Tipo.MOVEL, duracao_vaga_minutos=60
    )
    from fornecedores.models import AtendimentoRegiao

    AtendimentoRegiao.objects.create(
        fornecedor=novo, regiao=duas_empresas.regiao, tipo=AtendimentoRegiao.Tipo.ATENDIMENTO_MOVEL
    )

    assert novo.status == Status.RASCUNHO
    assert "Novo Móvel" not in {r.fornecedor.nome for r in buscar_fornecedores(duas_empresas.regiao)}


# ─── A migration de dados ───


ANTES = [("fornecedores", "0005_taxi_dog")]
DEPOIS = [("fornecedores", "0007_ativo_sai_do_modelo")]


# `serialized_rollback`: o teardown de teste transacional é TRUNCATE em tudo,
# inclusive nos dados das migrations (raças, regiões, content types) — o mesmo
# desenho dos testes de concorrência (test_reserva.py).
@pytest.mark.django_db(transaction=True, serialized_rollback=True)
def test_migration_leva_ativo_true_a_aprovado_e_false_a_pausado_e_volta():
    try:
        _ida_e_volta_da_migration()
    finally:
        # Falhe onde falhar, o banco de teste volta ao fim do grafo — senão os
        # testes seguintes quebrariam com uma causa enganosa.
        executor = MigrationExecutor(connection)
        executor.migrate(executor.loader.graph.leaf_nodes())


def _ida_e_volta_da_migration():
    executor = MigrationExecutor(connection)
    executor.migrate(ANTES)
    apps = executor.loader.project_state(ANTES).apps
    EmpresaAntiga = apps.get_model("fornecedores", "Empresa")
    FornecedorAntigo = apps.get_model("fornecedores", "Fornecedor")
    empresa = EmpresaAntiga.objects.create(razao_social="Migração Ltda", cnpj=CNPJ_VALIDO)
    campos = {"empresa": empresa, "tipo": "FIXO", "endereco_cep": "09725000", "endereco_logradouro": "Rua", "endereco_numero": "1"}
    ligado = FornecedorAntigo.objects.create(nome="Ligado", ativo=True, **campos)
    desligado = FornecedorAntigo.objects.create(nome="Desligado", ativo=False, **campos)

    executor = MigrationExecutor(connection)
    executor.migrate(DEPOIS)

    assert Fornecedor.objects.get(pk=ligado.pk).status == Status.APROVADO
    assert Fornecedor.objects.get(pk=desligado.pk).status == Status.PAUSADO

    # O caminho de volta recompõe `ativo`: APROVADO → True, o resto → False.
    executor = MigrationExecutor(connection)
    executor.migrate(ANTES)
    apps = executor.loader.project_state(ANTES).apps
    FornecedorAntigo = apps.get_model("fornecedores", "Fornecedor")
    assert FornecedorAntigo.objects.get(pk=ligado.pk).ativo is True
    assert FornecedorAntigo.objects.get(pk=desligado.pk).ativo is False


# ─── CNPJ e razão social (A1, A8) ───


def test_cnpj_valido_confere_os_dois_digitos():
    assert cnpj_valido(CNPJ_VALIDO)
    assert cnpj_valido(OUTRO_CNPJ_VALIDO)
    assert not cnpj_valido("11222333000182")  # o último dígito errado
    assert not cnpj_valido("11222333000191")  # o penúltimo errado
    assert not cnpj_valido("11111111111111")  # passa na conta, não é CNPJ
    assert not cnpj_valido("1122233300018")  # 13 dígitos


@pytest.mark.django_db
def test_cadastro_aceita_cnpj_valido_formatado_e_guarda_so_os_digitos():
    empresa = criar_empresa("  Banho Bom Ltda  ", CNPJ_VALIDO_FORMATADO)

    assert (empresa.razao_social, empresa.cnpj) == ("Banho Bom Ltda", CNPJ_VALIDO)


@pytest.mark.django_db
@pytest.mark.parametrize("cnpj", ["11222333000182", "11.111.111/1111-11", "123", ""])
def test_cnpj_com_digito_invalido_e_recusado_no_cadastro(cnpj):
    with pytest.raises(CadastroRecusado, match="CNPJ inválido"):
        criar_empresa("Banho Bom Ltda", cnpj)
    assert not Empresa.objects.exists()


@pytest.mark.django_db
def test_cnpj_com_digito_invalido_e_recusado_no_full_clean_do_admin():
    empresa = Empresa(razao_social="Banho Bom Ltda", cnpj="11222333000182")
    with pytest.raises(ValidationError) as erro:
        empresa.full_clean()
    assert "cnpj" in erro.value.message_dict


@pytest.mark.django_db
def test_razao_social_e_obrigatoria():
    with pytest.raises(CadastroRecusado, match="razão social"):
        criar_empresa("   ", CNPJ_VALIDO)


@pytest.mark.django_db
@override_settings(BRAND={"name": "Marca Teste", "genero": "feminino"})
def test_cnpj_repetido_e_recusado_no_cadastro_com_a_mensagem_da_marca():
    criar_empresa("Primeira Ltda", CNPJ_VALIDO)

    with pytest.raises(CadastroRecusado) as erro:
        criar_empresa("Segunda Ltda", CNPJ_VALIDO_FORMATADO)

    assert str(erro.value) == (
        "Este CNPJ já está cadastrado na Marca Teste. Se a empresa já tem conta, fale com a equipe."
    )
    assert Empresa.objects.count() == 1
    # Controle: um CNPJ novo passa.
    criar_empresa("Segunda Ltda", OUTRO_CNPJ_VALIDO)
    assert Empresa.objects.count() == 2


@pytest.mark.django_db
def test_cnpj_repetido_e_recusado_na_troca_sem_virar_pendencia():
    primeira = criar_empresa("Primeira Ltda", CNPJ_VALIDO)
    segunda = criar_empresa("Segunda Ltda", OUTRO_CNPJ_VALIDO)

    with pytest.raises(CadastroRecusado, match="já está cadastrado"):
        pedir_troca_de_cnpj(segunda, CNPJ_VALIDO)

    segunda.refresh_from_db()
    assert segunda.cnpj_novo is None
    # Controle: um CNPJ novo vira pendência, e o aprovado continua valendo.
    pedir_troca_de_cnpj(segunda, TERCEIRO_CNPJ_VALIDO)
    segunda.refresh_from_db()
    assert (segunda.cnpj, segunda.cnpj_novo) == (OUTRO_CNPJ_VALIDO, TERCEIRO_CNPJ_VALIDO)
    # E o CNPJ que outra empresa já espera aprovar também está "cadastrado".
    with pytest.raises(CadastroRecusado, match="já está cadastrado"):
        pedir_troca_de_cnpj(primeira, TERCEIRO_CNPJ_VALIDO)
    with pytest.raises(CadastroRecusado, match="já está cadastrado"):
        criar_empresa("Terceira Ltda", TERCEIRO_CNPJ_VALIDO)


@pytest.mark.django_db
def test_troca_para_o_proprio_cnpj_ou_invalido_e_recusada():
    empresa = criar_empresa("Primeira Ltda", CNPJ_VALIDO)

    with pytest.raises(CadastroRecusado, match="já é o CNPJ"):
        pedir_troca_de_cnpj(empresa, CNPJ_VALIDO_FORMATADO)
    with pytest.raises(CadastroRecusado, match="CNPJ inválido"):
        pedir_troca_de_cnpj(empresa, "11222333000182")


@pytest.mark.django_db
def test_empresa_cnpj_continua_unico_no_banco():
    Empresa.objects.create(razao_social="A", cnpj=CNPJ_VALIDO)
    with deve_falhar_com(UniqueViolation, "fornecedores_empresa_cnpj_key"):
        Empresa.objects.create(razao_social="B", cnpj=CNPJ_VALIDO)


@pytest.mark.django_db
def test_conferir_cnpj_e_a_mesma_regra_do_cadastro_e_da_troca():
    empresa = criar_empresa("Primeira Ltda", CNPJ_VALIDO)
    assert conferir_cnpj(OUTRO_CNPJ_VALIDO) == OUTRO_CNPJ_VALIDO
    assert conferir_cnpj(OUTRO_CNPJ_VALIDO, empresa=empresa) == OUTRO_CNPJ_VALIDO
    with pytest.raises(CadastroRecusado):
        conferir_cnpj(CNPJ_VALIDO)


# ─── Mudanças pendentes: o espaço no modelo (C16) ───


@pytest.mark.django_db
def test_pendente_igual_ao_aprovado_e_recusado_no_banco():
    empresa = Empresa.objects.create(razao_social="A", cnpj=CNPJ_VALIDO, chave_pix="pix@a.test")

    with deve_falhar_com(CheckViolation, "empresa_cnpj_novo_diferente_do_atual"):
        Empresa.objects.filter(pk=empresa.pk).update(cnpj_novo=CNPJ_VALIDO)
    with deve_falhar_com(CheckViolation, "empresa_chave_pix_nova_diferente_da_atual"):
        Empresa.objects.filter(pk=empresa.pk).update(chave_pix_nova="pix@a.test")
    # Controle: diferentes passam.
    Empresa.objects.filter(pk=empresa.pk).update(cnpj_novo=OUTRO_CNPJ_VALIDO, chave_pix_nova="pix@b.test")


@pytest.mark.django_db
def test_endereco_novo_pendente_e_inteiro_ou_nao_existe(duas_empresas):
    fornecedor = duas_empresas.fornecedor_a_fixo

    with deve_falhar_com(CheckViolation, "fornecedor_endereco_novo_inteiro"):
        Fornecedor.objects.filter(pk=fornecedor.pk).update(endereco_novo_cep="09725000")
    with deve_falhar_com(CheckViolation, "fornecedor_endereco_novo_inteiro"):
        Fornecedor.objects.filter(pk=fornecedor.pk).update(endereco_novo_complemento="Sala 2")
    # Controle: inteiro passa, e o endereço aprovado não muda.
    Fornecedor.objects.filter(pk=fornecedor.pk).update(
        endereco_novo_cep="09725000", endereco_novo_logradouro="Rua Nova", endereco_novo_numero="10"
    )
    fornecedor.refresh_from_db()
    assert fornecedor.endereco_logradouro != "Rua Nova"


# ─── Transições de status (A5) e o histórico (D20) ───


TODOS = list(Status)
INVALIDAS = [(de, para) for de in TODOS for para in TODOS if de != para and (de, para) not in TRANSICOES_DE_STATUS]


@pytest.mark.django_db
def test_o_caminho_inteiro_do_autocadastro(duas_empresas, equipe):
    f = duas_empresas.fornecedor_a_fixo
    Fornecedor.objects.filter(pk=f.pk).update(status=Status.RASCUNHO)
    f.refresh_from_db()

    enviar_para_analise(f)
    cancelar_envio(f)
    enviar_para_analise(f)
    recusar(f, equipe, "  Falta o comprovante.  ")
    enviar_para_analise(f)
    aprovar(f, equipe)
    pausar(f, equipe)
    reativar(f, equipe)

    f.refresh_from_db()
    assert f.status == Status.APROVADO
    historico = list(AcaoAdministrativa.objects.filter(fornecedor=f).order_by("id").values_list("acao", "motivo", "ator"))
    assert historico == [
        (Acao.RECUSAR, "Falta o comprovante.", equipe.pk),
        (Acao.APROVAR, "", equipe.pk),
        (Acao.PAUSAR, "", equipe.pk),
        (Acao.REATIVAR, "", equipe.pk),
    ]


@pytest.mark.django_db
@pytest.mark.parametrize(("de", "para"), INVALIDAS)
def test_transicao_fora_do_mapa_e_recusada_e_nao_grava_nada(duas_empresas, equipe, de, para):
    f = duas_empresas.fornecedor_a_fixo
    Fornecedor.objects.filter(pk=f.pk).update(status=de)

    with pytest.raises(TransicaoDeStatusInvalida):
        mudar_status(f, para, ator=equipe, motivo="motivo")

    f.refresh_from_db()
    assert f.status == de
    assert not AcaoAdministrativa.objects.exists()


@pytest.mark.django_db
def test_transicao_confere_o_status_gravado_e_nao_o_da_instancia(em_analise, equipe):
    """Dois cliques: a instância em memória ainda diz `EM_ANALISE`, mas outra aba
    já aprovou — recusar agora é transição inválida."""
    copia = Fornecedor.objects.get(pk=em_analise.pk)
    aprovar(copia, equipe)

    with pytest.raises(TransicaoDeStatusInvalida):
        recusar(em_analise, equipe, "atrasado")

    assert AcaoAdministrativa.objects.filter(fornecedor=em_analise).count() == 1


@pytest.mark.django_db
def test_recusar_exige_motivo(em_analise, equipe):
    with pytest.raises(TransicaoDeStatusInvalida, match="motivo"):
        recusar(em_analise, equipe, "   ")
    em_analise.refresh_from_db()
    assert em_analise.status == Status.EM_ANALISE


@pytest.mark.django_db
def test_acao_administrativa_exige_ator(em_analise):
    with pytest.raises(TransicaoDeStatusInvalida, match="quem a fez"):
        mudar_status(em_analise, Status.APROVADO)


@pytest.mark.django_db
def test_enviar_e_cancelar_sao_do_dono_e_nao_entram_no_historico(duas_empresas):
    f = duas_empresas.fornecedor_a_fixo
    Fornecedor.objects.filter(pk=f.pk).update(status=Status.RASCUNHO)

    enviar_para_analise(f)
    cancelar_envio(f)

    assert not AcaoAdministrativa.objects.exists()


# ─── O histórico é só de inserção (D20) ───


@pytest.fixture
def acao(em_analise, equipe):
    recusar(em_analise, equipe, "Documento ilegível.")
    return AcaoAdministrativa.objects.get(acao=Acao.RECUSAR)


@pytest.mark.django_db
def test_historico_nao_se_edita_pelo_orm(acao):
    with deve_falhar_com(RestrictViolation, "acao_administrativa_so_insercao"):
        AcaoAdministrativa.objects.filter(pk=acao.pk).update(motivo="outro")
    acao.motivo = "outro"
    with deve_falhar_com(RestrictViolation, "acao_administrativa_so_insercao"):
        acao.save()


@pytest.mark.django_db
def test_historico_nao_se_apaga_pelo_orm(acao):
    with deve_falhar_com(RestrictViolation, "acao_administrativa_so_insercao"):
        acao.delete()
    with deve_falhar_com(RestrictViolation, "acao_administrativa_so_insercao"):
        AcaoAdministrativa.objects.all().delete()


@pytest.mark.django_db
def test_historico_nao_se_edita_nem_apaga_em_sql_cru(acao):
    with deve_falhar_com(RestrictViolation, "acao_administrativa_so_insercao"), connection.cursor() as cursor:
        cursor.execute(f"UPDATE {TABELA_DO_HISTORICO} SET motivo = 'x' WHERE id = %s", [acao.pk])
    with deve_falhar_com(RestrictViolation, "acao_administrativa_so_insercao"), connection.cursor() as cursor:
        cursor.execute(f"DELETE FROM {TABELA_DO_HISTORICO} WHERE id = %s", [acao.pk])
    assert AcaoAdministrativa.objects.get(pk=acao.pk).motivo == "Documento ilegível."


@pytest.mark.django_db
def test_fornecedor_com_historico_nao_se_apaga(acao):
    """PROTECT: CASCADE emitiria DELETE no histórico."""
    from django.db.models import ProtectedError

    with pytest.raises(ProtectedError):
        acao.fornecedor.delete()


@pytest.mark.django_db
def test_historico_recusa_no_banco_o_que_nao_faz_sentido(em_analise, equipe):
    with deve_falhar_com(CheckViolation, "acao_administrativa_motivo"):
        AcaoAdministrativa.objects.create(ator=equipe, acao=Acao.RECUSAR, fornecedor=em_analise, motivo="")
    with deve_falhar_com(CheckViolation, "acao_administrativa_um_alvo"):
        AcaoAdministrativa.objects.create(ator=equipe, acao=Acao.APROVAR)
    with deve_falhar_com(CheckViolation, "acao_administrativa_um_alvo"):
        AcaoAdministrativa.objects.create(
            ator=equipe, acao=Acao.BLOQUEAR, fornecedor=em_analise, motivo_categoria=MotivoBloqueio.FRAUDE
        )
    with deve_falhar_com(CheckViolation, "acao_administrativa_categoria_so_em_bloquear"):
        AcaoAdministrativa.objects.create(
            ator=equipe, acao=Acao.PAUSAR, fornecedor=em_analise, motivo_categoria=MotivoBloqueio.FRAUDE
        )
    with deve_falhar_com(CheckViolation, "acao_administrativa_mudanca_so_em_mudanca"):
        AcaoAdministrativa.objects.create(ator=equipe, acao=Acao.APROVAR_MUDANCA, fornecedor=em_analise)
    with deve_falhar_com(CheckViolation, "acao_administrativa_mudanca_so_em_mudanca"):
        AcaoAdministrativa.objects.create(
            ator=equipe, acao=Acao.APROVAR, fornecedor=em_analise, mudanca=AcaoAdministrativa.Mudanca.CNPJ
        )
    # Controle: a mudança aprovada, com o campo dela, passa.
    AcaoAdministrativa.objects.create(
        ator=equipe, acao=Acao.APROVAR_MUDANCA, fornecedor=em_analise, mudanca=AcaoAdministrativa.Mudanca.ENDERECO
    )


# ─── Motivo de bloqueio e LGPD (§16.4 — decidido em 09/12/2026) ───


@pytest.fixture
def bloqueio(agenda, equipe):
    """Nada grava BLOQUEAR ainda (T-072): a linha nasce direto, como a T-072 a gravará."""
    return AcaoAdministrativa.objects.create(
        ator=equipe,
        acao=Acao.BLOQUEAR,
        cliente=agenda.cliente,
        motivo_categoria=MotivoBloqueio.COMPORTAMENTO,
        motivo="Gritou com a tosadora Lúcia na loja de SBC.",
    )


@pytest.mark.django_db
def test_bloquear_exige_a_categoria_e_o_texto_e_opcional(agenda, equipe):
    with deve_falhar_com(CheckViolation, "acao_administrativa_categoria_so_em_bloquear"):
        AcaoAdministrativa.objects.create(ator=equipe, acao=Acao.BLOQUEAR, cliente=agenda.cliente, motivo="x")
    # Controle: categoria sem texto passa.
    AcaoAdministrativa.objects.create(
        ator=equipe, acao=Acao.BLOQUEAR, cliente=agenda.cliente, motivo_categoria=MotivoBloqueio.FRAUDE
    )


@pytest.mark.django_db
def test_excluir_a_conta_apaga_o_texto_do_motivo_e_guarda_o_resto(bloqueio, agenda, equipe):
    desbloqueio = AcaoAdministrativa.objects.create(
        ator=equipe, acao=Acao.DESBLOQUEAR, cliente=agenda.cliente, motivo="Pediu desculpas à Lúcia."
    )

    assert apagar_texto_dos_motivos_do_cliente(agenda.cliente) == 2

    for linha in (bloqueio, desbloqueio):
        depois = AcaoAdministrativa.objects.get(pk=linha.pk)
        assert depois.motivo == ""
        assert (depois.acao, depois.ator_id, depois.cliente_id, depois.criado_em, depois.motivo_categoria) == (
            linha.acao,
            linha.ator_id,
            linha.cliente_id,
            linha.criado_em,
            linha.motivo_categoria,
        )
    # De novo, nada a apagar: idempotente.
    assert apagar_texto_dos_motivos_do_cliente(agenda.cliente) == 0


@pytest.mark.django_db
def test_a_excecao_do_trigger_so_esvazia_o_texto_e_so_em_linha_de_cliente(bloqueio, acao):
    """O trigger aceita UM update: esvaziar o `motivo` de uma linha de cliente,
    sem mudar mais nada. Trocar o texto, a categoria ou apagar continua recusado,
    e o motivo de uma recusa de fornecedor não se esvazia."""
    tabela = TABELA_DO_HISTORICO
    recusas = [
        (f"UPDATE {tabela} SET motivo = 'outro texto' WHERE id = %s", bloqueio.pk),
        (f"UPDATE {tabela} SET motivo = '', motivo_categoria = 'OUTRO' WHERE id = %s", bloqueio.pk),
        (f"UPDATE {tabela} SET motivo_categoria = 'OUTRO' WHERE id = %s", bloqueio.pk),
        (f"DELETE FROM {tabela} WHERE id = %s", bloqueio.pk),
        (f"UPDATE {tabela} SET motivo = '' WHERE id = %s", acao.pk),
    ]
    for sql, pk in recusas:
        with deve_falhar_com(RestrictViolation, "acao_administrativa_so_insercao"), connection.cursor() as cursor:
            cursor.execute(sql, [pk])
    assert AcaoAdministrativa.objects.get(pk=bloqueio.pk).motivo.startswith("Gritou")
    assert AcaoAdministrativa.objects.get(pk=acao.pk).motivo == "Documento ilegível."


# ─── Admin ───


@pytest.mark.django_db
def test_admin_do_historico_e_so_leitura(acao, equipe, rf):
    modelo = AcaoAdministrativaAdmin(AcaoAdministrativa, admin.site)
    requisicao = rf.get("/")
    requisicao.user = equipe

    assert not modelo.has_add_permission(requisicao)
    assert not modelo.has_change_permission(requisicao, acao)
    assert not modelo.has_delete_permission(requisicao, acao)


@pytest.mark.django_db
def test_admin_do_fornecedor_nao_edita_status_nem_pendente(duas_empresas, rf, equipe):
    requisicao = rf.get("/")
    requisicao.user = equipe
    form = FornecedorAdmin(Fornecedor, admin.site).get_form(requisicao, obj=duas_empresas.fornecedor_a_fixo)

    assert "status" not in form.base_fields
    assert not [campo for campo in form.base_fields if campo.startswith("endereco_novo_")]


@pytest.mark.django_db
def test_acao_aprovar_do_admin_passa_pelo_servico_e_grava_quem_clicou(em_analise, admin_client):
    url = "/admin/fornecedores/fornecedor/"
    resposta = admin_client.post(
        url, {"action": "acao_aprovar", "_selected_action": [em_analise.pk]}, follow=True
    )

    assert resposta.status_code == 200
    em_analise.refresh_from_db()
    assert em_analise.status == Status.APROVADO
    acao = AcaoAdministrativa.objects.get(fornecedor=em_analise)
    assert (acao.acao, acao.ator.is_superuser) == (Acao.APROVAR, True)


@pytest.mark.django_db
def test_acao_do_admin_com_transicao_invalida_avisa_e_nao_muda(duas_empresas, admin_client):
    rascunho = duas_empresas.fornecedor_a_fixo
    Fornecedor.objects.filter(pk=rascunho.pk).update(status=Status.RASCUNHO)

    admin_client.post(
        "/admin/fornecedores/fornecedor/", {"action": "acao_pausar", "_selected_action": [rascunho.pk]}, follow=True
    )

    rascunho.refresh_from_db()
    assert rascunho.status == Status.RASCUNHO
    assert not AcaoAdministrativa.objects.exists()



@pytest.mark.django_db
def test_corrida_do_cnpj_no_cadastro_vira_a_mensagem_da_tela_e_nao_500(monkeypatch):
    """Dois cadastros simultâneos passam os dois pela leitura de `conferir_cnpj`;
    quem fecha é o UNIQUE, e o serviço o traduz na mesma mensagem."""
    import fornecedores.services as servicos

    criar_empresa("Primeira Ltda", CNPJ_VALIDO)
    monkeypatch.setattr(servicos, "conferir_cnpj", lambda valor, empresa=None: CNPJ_VALIDO)

    with pytest.raises(CadastroRecusado, match="já está cadastrado"):
        criar_empresa("Segunda Ltda", CNPJ_VALIDO)
    assert Empresa.objects.count() == 1


@pytest.mark.django_db
def test_corrida_do_cnpj_na_troca_nao_deixa_pendencia(monkeypatch):
    import fornecedores.services as servicos

    primeira = criar_empresa("Primeira Ltda", CNPJ_VALIDO)
    segunda = criar_empresa("Segunda Ltda", OUTRO_CNPJ_VALIDO)
    pedir_troca_de_cnpj(primeira, TERCEIRO_CNPJ_VALIDO)
    monkeypatch.setattr(servicos, "conferir_cnpj", lambda valor, empresa=None: TERCEIRO_CNPJ_VALIDO)

    with pytest.raises(CadastroRecusado, match="já está cadastrado"):
        pedir_troca_de_cnpj(segunda, TERCEIRO_CNPJ_VALIDO)

    assert segunda.cnpj_novo is None
    segunda.refresh_from_db()
    assert segunda.cnpj_novo is None


@pytest.mark.django_db
def test_historico_de_uma_empresa_nao_aparece_para_a_outra(duas_empresas, equipe):
    """§16.1 — o dono da empresa B não lê a recusa da empresa A (o motivo que a
    tela da T-070/T-071 vai mostrar), e ninguém de empresa lê linha de cliente."""
    a = duas_empresas.fornecedor_a_fixo
    b = duas_empresas.fornecedor_b_fixo
    for fornecedor, motivo in ((a, "motivo de A"), (b, "motivo de B")):
        Fornecedor.objects.filter(pk=fornecedor.pk).update(status=Status.EM_ANALISE)
        recusar(fornecedor, equipe, motivo)
    from contas.models import PerfilCliente

    cliente = PerfilCliente.objects.create(
        user=get_user_model().objects.create_user(username="bloqueado"), telefone="11955554444"
    )
    AcaoAdministrativa.objects.create(
        ator=equipe, acao=Acao.BLOQUEAR, cliente=cliente, motivo_categoria=MotivoBloqueio.OUTRO, motivo="só a equipe"
    )

    assert list(AcaoAdministrativa.objects.para(duas_empresas.membro_dono_a).values_list("motivo", flat=True)) == [
        "motivo de A"
    ]
    assert list(AcaoAdministrativa.objects.para(duas_empresas.membro_dono_b).values_list("motivo", flat=True)) == [
        "motivo de B"
    ]



@pytest.mark.django_db
def test_admin_da_empresa_so_le_cnpj_e_chave_depois_de_criada(rf, equipe):
    """Trocar CNPJ ou chave Pix é mudança pendente (C16, T-071), com histórico —
    nunca uma edição direta. Na criação o Admin ainda os digita."""
    from fornecedores.admin import EmpresaAdmin

    requisicao = rf.get("/")
    requisicao.user = equipe
    modelo = EmpresaAdmin(Empresa, admin.site)
    empresa = Empresa.objects.create(razao_social="A", cnpj=CNPJ_VALIDO)

    assert {"cnpj", "chave_pix", "cnpj_novo", "chave_pix_nova"} <= set(modelo.get_readonly_fields(requisicao, empresa))
    assert not {"cnpj", "chave_pix"} & set(modelo.get_readonly_fields(requisicao, None))


def test_acoes_de_status_do_admin_exigem_permissao_de_alterar():
    """Sem `allowed_permissions`, quem só VÊ a lista poderia aprovar."""
    for acao in FornecedorAdmin.actions:
        assert acao.allowed_permissions == ("change",), acao.__name__
