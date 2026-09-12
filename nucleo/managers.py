from django.db import models


class QuerySetComDono(models.QuerySet):
    """§16.1 — isolamento explícito, nunca automático.

    API é sempre `Modelo.objects.para(membro)`, nunca thread-local com
    middleware: o worker (§13.2) chama os mesmos serviços sem requisição
    nenhuma, e o §4.1 exige que o serviço não saiba que HTTP existe.

    Filtra por empresa sempre, e por fornecedor quando o `Membro` consultante
    está preso a uma unidade (`fornecedor_id` não nulo). `Membro.fornecedor_id`
    nulo significa "vale para todas as unidades" (§3.1) — por isso não filtra
    por fornecedor nesse caso.

    ⚠️ Esta barreira protege quem a usa — ela é opt-in, não um filtro
    automático (G39). Consulta a dado de fornecedor passa por `.para(membro)`;
    `objects.all()` só em migration, seed e Admin.
    """

    campo_empresa = "empresa_id"
    campo_fornecedor = "fornecedor_id"

    def para(self, membro):
        qs = self.filter(**{self.campo_empresa: membro.empresa_id})
        if membro.fornecedor_id is not None:
            qs = qs.filter(**{self.campo_fornecedor: membro.fornecedor_id})
        return qs


class QuerySetDoFornecedor(QuerySetComDono):
    """Para o próprio `Fornecedor` — ele não tem `fornecedor_id`, é a unidade."""

    campo_fornecedor = "pk"


class QuerySetComFornecedorComoDono(QuerySetComDono):
    """Para `Van`, `Veiculo`, `Profissional`, `AtendimentoRegiao` — só têm
    `fornecedor_id` direto; a empresa vem pela relação."""

    campo_empresa = "fornecedor__empresa_id"
