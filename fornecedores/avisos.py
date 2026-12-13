"""Os e-mails de aprovação e de recusa do cadastro (`notificacoes.md` §10.1 — T-070).

Saem **por e-mail de verdade** (o WhatsApp é step 2), pelo `nucleo.email.enviar_email`,
que nunca levanta: a falha vira alerta no Sentry e a ação da dona segue. Vão a cada
DONO da empresa com e-mail — o `OPERADOR` não tem (§17.11.19 item 27).

Saem **depois do commit** (`transaction.on_commit`): uma aprovação que volta atrás
por erro no meio não manda e-mail de aprovação.

O link do e-mail é absoluto, e só a requisição sabe o endereço do site: quem aprova
ou recusa pela tela passa `url_base` (`request.build_absolute_uri("/")`). Sem ele —
o `seed_demo`, o shell —, nada sai.
"""

from django.db.models import Q
from django.template.loader import render_to_string
from django.urls import reverse

from contas.models import Membro
from nucleo.email import enviar_email
from nucleo.marca import marca

from .models import Fornecedor


def _donos(fornecedor):
    return [
        membro.user
        for membro in Membro.objects.select_related("user")
        # §16.1: o DONO preso a outra unidade não recebe o aviso desta.
        .filter(Q(fornecedor__isnull=True) | Q(fornecedor=fornecedor), empresa_id=fornecedor.empresa_id, papel=Membro.Papel.DONO)
        .order_by("id")
        if membro.user.email
    ]


def _link(url_base, nome_da_rota):
    return url_base.rstrip("/") + reverse(nome_da_rota)


def _enviar(fornecedor, assunto, template, contexto):
    for dono in _donos(fornecedor):
        dados = {"BRAND": marca(), "fornecedor": fornecedor, "primeiro_nome": dono.first_name or "", **contexto}
        enviar_email(
            assunto,
            render_to_string(f"cadastro/{template}.txt", dados),
            dono.email,
            html=render_to_string(f"cadastro/{template}.html", dados),
        )


def avisar_aprovacao(fornecedor, url_base):
    """*"Cadastro aprovado"* — e o que ainda falta para aparecer na busca: o
    catálogo (A6; vaga aberta não é condição desde 09/12/2026)."""
    from .cadastro import tem_catalogo

    fornecedor = Fornecedor.objects.select_related("empresa").get(pk=fornecedor.pk)
    _enviar(
        fornecedor,
        f"Seu pet shop foi aprovado {marca()['em']}",
        "email_aprovado",
        {"falta_catalogo": not tem_catalogo(fornecedor), "link": _link(url_base, "agenda_do_dia")},
    )


def avisar_recusa(fornecedor, motivo, url_base):
    """*"Cadastro recusado"* — o motivo que a dona escreveu (A7) e o caminho para
    corrigir e reenviar."""
    fornecedor = Fornecedor.objects.select_related("empresa").get(pk=fornecedor.pk)
    _enviar(
        fornecedor,
        "O cadastro do seu pet shop precisa de correção",
        "email_recusado",
        {"motivo": motivo, "link": _link(url_base, "cadastro_fornecedor")},
    )
