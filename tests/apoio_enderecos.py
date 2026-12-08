"""O ViaCEP falso dos testes do endereço do tutor (T-062).

Nenhum teste fala com o ViaCEP de verdade: o `conftest` já troca a ligação de
`regioes.cep` por um falso que responde "CEP desconhecido"; aqui cada teste põe a
resposta que precisa, e a lista devolvida prova quando o ViaCEP foi — ou não foi —
consultado. O patch é na ligação de `regioes.cep`, atrás do teto: o teto conta.
"""

from regioes.models import Regiao
from regioes.viacep import DadosCep

CEP_SA = "09111410"  # Santo André
CEP_SCS = "09520100"  # São Caetano do Sul
CEP_FORA = "01310100"  # São Paulo: fora das regiões curadas


def cidade(nome):
    return Regiao.objects.get(nome=nome, uf="SP", tipo=Regiao.Tipo.CIDADE)


def bairro(nome_cidade, nome):
    return Regiao.objects.get(nome=nome, tipo=Regiao.Tipo.BAIRRO, pai=cidade(nome_cidade))


def instalar_viacep(monkeypatch, *, bairro="", cidade_viacep="Santo André", logradouro="Rua Xingu", erro=None,
                    inexistente=False, ao_consultar=None):
    """Põe o falso em `regioes.cep.consultar_cep` e devolve a lista dos CEPs
    consultados. `ao_consultar()` roda dentro da consulta (o G80 mede ali)."""
    consultados = []

    def falso(cep):
        consultados.append(cep)
        if ao_consultar is not None:
            ao_consultar()
        if erro is not None:
            raise erro
        if inexistente:
            return None
        return DadosCep(cep=cep, logradouro=logradouro, bairro=bairro, cidade=cidade_viacep, uf="SP")

    monkeypatch.setattr("regioes.cep.consultar_cep", falso)
    return consultados
