"""Quais testes a mudança afeta? — a sessão roda só esses (29/12/2026).

A rede continua a mesma: o pre-commit roda a suíte sem os `lento`, e o CI roda tudo em
todo PR. Aqui o objetivo é a resposta rápida durante a tarefa, por isso a busca é por
texto, simples: um teste é afetado quando ele mesmo mudou ou quando cita o arquivo que
mudou. O que muda o ambiente de todos os testes chama a suíte completa, e também a
mudança de que nenhum teste fala. Arquivo sem teste que o cite, no meio de outros, vira
aviso no stderr: a sessão acrescenta o teste certo como argumento.

Uso: `python3 scripts/testes_afetados.py` — imprime um arquivo de teste por linha e sai
com 0; sai com 1 quando é a suíte completa, dizendo o motivo no stderr.
`claude/orquestracao-e-modelos.md` §10.1.1. Só biblioteca padrão.
"""

import os
import re
import subprocess
import sys
from pathlib import Path

import so_documento

# Muda o ambiente de todos os testes.
SUITE = re.compile(
    r"^(?:config/settings\.py$|requirements[^/]*\.txt$|pyproject\.toml$|\.python-version$"
    r"|tests/(?:conftest|__init__)\.py$)")
# Nenhum teste os cita pelo nome: a migration roda ao criar o banco de teste, a rota vem
# junto da view, e o mock não é código.
SEM_TESTE_PROPRIO = re.compile(r"/migrations/|(?:^|/)urls\.py$|^docs/")
# Nome que se repete entre os apps: só vale acompanhado do app (`agendamentos.views`).
GENERICOS = {"views", "services", "models", "forms", "admin", "urls", "apps", "managers"}
# Regras de interface: olham os templates e o CSS inteiros, sem citar arquivo.
DE_INTERFACE = ("tests/test_frontend.py", "tests/test_marca.py")


class SuiteCompleta(Exception):
    pass


def _padrao(arquivo):
    caminho = Path(arquivo)
    if caminho.suffix != ".py":
        return re.compile(re.escape(caminho.name))
    partes = list(caminho.with_suffix("").parts)
    if partes[-1] == "__init__":
        partes.pop()
    nome = partes[-1]
    if nome in GENERICOS and len(partes) > 1:
        app = re.escape(partes[-2])
        return re.compile(rf"\b{app}\.{nome}\b|\bfrom {app} import [^\n]*\b{nome}\b"
                          rf"|\bfrom {app} import \([^)]*\b{nome}\b")
    return re.compile(rf"\b{re.escape(nome)}\b")


def afetados(arquivos, raiz):
    """(testes da mudança, arquivos que nenhum teste cita). Levanta `SuiteCompleta` com o
    motivo."""
    raiz = Path(raiz)
    testes = {f"tests/{p.name}": p.read_text(encoding="utf-8")
              for p in sorted((raiz / "tests").glob("test_*.py"))}
    escolhidos, sem_teste = set(), []
    for arquivo in arquivos:
        if SEM_TESTE_PROPRIO.search(arquivo) or so_documento.DOCUMENTO.match(arquivo):
            continue
        if SUITE.match(arquivo):
            raise SuiteCompleta(f"{arquivo} afeta todos os testes")
        if arquivo.startswith("tests/test_"):
            if arquivo in testes:  # apagado não tem o que rodar
                escolhidos.add(arquivo)
            continue
        padrao = _padrao(arquivo)
        achados = {t for t, texto in testes.items() if padrao.search(texto)}
        if arquivo.startswith(("templates/", "static/")):
            achados |= {t for t in DE_INTERFACE if t in testes}
        if not achados:
            sem_teste.append(arquivo)
        escolhidos |= achados
    if not escolhidos:
        raise SuiteCompleta("nenhum teste cita o que mudou")
    return sorted(escolhidos), sem_teste


def main():
    try:
        os.chdir(subprocess.run(["git", "rev-parse", "--show-toplevel"], capture_output=True,
                                check=True, text=True).stdout.strip())
        testes, sem_teste = afetados(so_documento.arquivos_da_mudanca(), ".")
    except SuiteCompleta as motivo:
        print(f"testes_afetados: {motivo}", file=sys.stderr)
        return 1
    except (OSError, subprocess.CalledProcessError, UnicodeDecodeError) as erro:
        print(f"testes_afetados: não deu para ler a mudança ({type(erro).__name__})",
              file=sys.stderr)
        return 1
    for arquivo in sem_teste:
        print(f"testes_afetados: nenhum teste cita {arquivo} — se há um que o cobre, passe-o"
              " como argumento", file=sys.stderr)
    print("\n".join(testes))
    return 0


if __name__ == "__main__":
    sys.exit(main())
