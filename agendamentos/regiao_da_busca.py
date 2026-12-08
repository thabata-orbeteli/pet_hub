"""A região da busca vive na sessão (§3.8.7) — escolhida por botão ou por CEP, e
trocável a qualquer momento.

⚠️ **Guarda só ids de `Regiao`.** O CEP que levou até ela não entra aqui nem em
lugar nenhum da sessão (§16.3): a região é dado curado e público; o CEP é do
visitante. Sobrevive ao login — `login()` só descarta a sessão quando havia outro
usuário logado.

Com o CEP, a sessão guarda também o **bairro** que ele resolveu (T-084), ao lado da
cidade: a busca do visitante o usa como usa o bairro do endereço salvo. O bairro só
existe junto com a sua cidade — escolher outra cidade, por botão ou por CEP sem
bairro reconhecido, o apaga.
"""

from regioes.models import Regiao

CHAVE = "busca_regiao_id"
CHAVE_BAIRRO = "busca_bairro_id"


def guardar_regiao(session, regiao, bairro=None):
    """Grava a cidade e, quando o CEP o resolveu, o bairro dela. Sem `bairro` a
    chave sai: um bairro de uma escolha anterior nunca sobrevive à troca."""
    session[CHAVE] = regiao.pk
    if bairro is None:
        session.pop(CHAVE_BAIRRO, None)
    else:
        session[CHAVE_BAIRRO] = bairro.pk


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


def bairro_guardado(session, cidade):
    """O `BAIRRO` ativo guardado, filho de `cidade`, ou `None`. Bairro desativado
    desde a escolha, ou que não é da cidade da busca, é esquecido: a busca segue só
    com a cidade, como o visitante sem CEP."""
    pk = session.get(CHAVE_BAIRRO)
    if pk is None:
        return None
    bairro = None
    if cidade is not None:
        bairro = Regiao.objects.filter(pk=pk, tipo=Regiao.Tipo.BAIRRO, ativa=True, pai=cidade).first()
    if bairro is None:
        session.pop(CHAVE_BAIRRO, None)
    return bairro
