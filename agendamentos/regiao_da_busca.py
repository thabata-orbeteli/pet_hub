"""A região da busca vive na sessão (§3.8.7) — escolhida por botão ou por CEP, e
trocável a qualquer momento.

⚠️ **Guarda só o id da `Regiao`.** O CEP que levou até ela não entra aqui nem em
lugar nenhum da sessão (§16.3): a região é dado curado e público; o CEP é do
visitante. Sobrevive ao login — `login()` só descarta a sessão quando havia outro
usuário logado.
"""

from regioes.models import Regiao

CHAVE = "busca_regiao_id"


def guardar_regiao(session, regiao):
    session[CHAVE] = regiao.pk


def regiao_guardada(session):
    """A `CIDADE` ativa guardada, ou `None`. Região que sumiu ou foi desativada
    desde a escolha não é usada — e é esquecida, em vez de voltar a cada busca."""
    pk = session.get(CHAVE)
    if pk is None:
        return None
    regiao = Regiao.objects.filter(pk=pk, tipo=Regiao.Tipo.CIDADE, ativa=True).first()
    if regiao is None:
        session.pop(CHAVE, None)
    return regiao
