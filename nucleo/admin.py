"""O índice do Admin agrupado por assunto (T-064), e não por app do código.

O Django monta o índice (e a barra lateral) por app: `contas` junta tutor e
membro da equipe, `pets` junta o pet do tutor e a tabela de raças. Quem opera
pensa por assunto — por isso o índice troca os apps pelos grupos de
`GRUPOS_DO_ADMIN`, na ordem escrita aqui. A página de cada app
(`/admin/<app>/`) continua a do Django.

Todo modelo registrado no Admin tem de estar num grupo: o que ficar de fora cai
em "Outros", e `tests/test_admin_legivel.py` falha até alguém escolher o grupo.
"""

from django.contrib import admin

GRUPOS_DO_ADMIN = (
    (
        "Fornecedores",
        (
            "fornecedores.Empresa",
            "fornecedores.Fornecedor",
            "fornecedores.Van",
            "fornecedores.Veiculo",
            "fornecedores.Profissional",
            "fornecedores.AtendimentoRegiao",
            "fornecedores.PoliticaCondicao",
            "contas.Membro",
        ),
    ),
    (
        "Clientes e pets",
        (
            "contas.PerfilCliente",
            "contas.Endereco",
            "pets.Pet",
        ),
    ),
    (
        "Agenda",
        (
            "agendamentos.Reserva",
            "agendamentos.Agendamento",
            "agendamentos.AgendamentoEvento",
            "agendamentos.ContestacaoNaoComparecimento",
            "agendamentos.Avaliacao",
            "agendamentos.RegraDisponibilidade",
            "agendamentos.Bloqueio",
            "agendamentos.FechamentoAgenda",
            "agendamentos.ReservaFechada",
            "agendamentos.DevolucaoPix",
            "agendamentos.PadraoParadaMovel",
            "agendamentos.ParadaMovel",
            "notificacoes.MensagemEnviada",
        ),
    ),
    (
        "Catálogo",
        (
            "catalogo.Servico",
            "catalogo.AplicabilidadeServico",
            "catalogo.ItemCatalogo",
            "catalogo.PrecoServico",
            "pets.Raca",
            "pets.CondicaoPet",
            "pets.FaixaPesoPorte",
            "pets.IdadeIdosoPorPorte",
        ),
    ),
    (
        "Plataforma",
        (
            "contas.Usuario",
            "auth.Group",
            "fornecedores.AcaoAdministrativa",
            "regioes.Regiao",
            "regioes.BairroNaoReconhecido",
            "regioes.ConsultaViaCep",
            "contas.ContadorDeTentativas",
            "agendamentos.BuscaSemResultado",
        ),
    ),
    (
        # T-021 — as telas do django-q2: agendamentos, tarefas que falharam ou deram
        # certo (o sinal de vida do worker é a última "Sinal de vida do worker" aqui)
        # e a fila.
        "Worker",
        (
            "django_q.Schedule",
            "django_q.Failure",
            "django_q.Success",
            "django_q.OrmQ",
        ),
    ),
)

GRUPO_SEM_ASSUNTO = "Outros"


def _rotulo_do_grupo(nome):
    """Vira a classe CSS `app-<rótulo>` e o id das linhas no template do Admin."""
    return "grupo-" + nome.lower().replace(" ", "-").replace("á", "a")


def agrupar_por_assunto(app_list):
    """Recebe a lista do `AdminSite.get_app_list` (um item por app, cada um com os
    modelos que a pessoa pode ver) e devolve um item por grupo de
    `GRUPOS_DO_ADMIN`, no mesmo formato. Grupo sem modelo visível some — o
    `OPERADOR` sem permissão não vê título vazio. O modelo sem grupo vai para
    "Outros", no fim."""
    modelos = {modelo["model"]._meta.label: modelo for app in app_list for modelo in app["models"]}
    grupos = []
    for nome, rotulos in GRUPOS_DO_ADMIN:
        do_grupo = [modelos.pop(rotulo) for rotulo in rotulos if rotulo in modelos]
        if do_grupo:
            grupos.append(_grupo(nome, do_grupo))
    if modelos:
        grupos.append(_grupo(GRUPO_SEM_ASSUNTO, sorted(modelos.values(), key=lambda modelo: modelo["name"])))
    return grupos


def _grupo(nome, modelos):
    # `app_url` vazio: o grupo não tem página própria — os modelos dele vêm de
    # apps diferentes. O template do Django marca o grupo como "atual" quando
    # `app_url` está no caminho; com um link de âncora, nenhum caminho o contém.
    rotulo = _rotulo_do_grupo(nome)
    return {
        "name": nome,
        "app_label": rotulo,
        "app_url": f"#{rotulo}",
        "has_module_perms": True,
        "models": modelos,
    }


_get_app_list_do_django = admin.site.get_app_list


def _get_app_list_por_assunto(request, app_label=None):
    """Troca só o índice e a barra lateral (sem `app_label`). A página de um app
    (`app_label` preenchido) segue a do Django: ela mostra os modelos daquele app."""
    if app_label is not None:
        return _get_app_list_do_django(request, app_label)
    return agrupar_por_assunto(_get_app_list_do_django(request))


# O `AdminSite` próprio pediria trocar `django.contrib.admin` no `INSTALLED_APPS`
# (`settings.py`, lista de parada do CLAUDE.md). Trocar o método na instância do
# site padrão chega ao mesmo resultado sem mexer na configuração: o `index` e o
# `each_context` (barra lateral) chamam `self.get_app_list`.
admin.site.get_app_list = _get_app_list_por_assunto
