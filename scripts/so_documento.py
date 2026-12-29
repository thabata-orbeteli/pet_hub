"""A mudança é só de documento? — o critério que decide se o pytest roda (20/11/2026).

Documento é **só** `.md` em `docs/` ou `claude/`. Qualquer outro arquivo — código,
`tests/`, `scripts/`, `.claude/`, `.githooks/`, config, um `.html` em `docs/mocks/`, o
`CLAUDE.md` da raiz — chama o pytest (na sessão, só os testes afetados:
`scripts/testes_afetados.py`). Nada mudou também chama: "só documento" com zero arquivos
seria verdade por vacuidade.

Quem usa: o `scripts/testes-da-mudanca.sh` (a sessão), com `--mudanca`, e o
`.githooks/pre-commit`, com `--stage`. O CI não usa: roda a suíte inteira sempre.
O portão do merge (`.claude/hooks/portao-merge.py`) tem uma cópia da regra, porque
não importa nada do repositório — `tests/test_testes_da_mudanca.py` confere as duas.

Uso: `python3 scripts/so_documento.py --mudanca | --stage`
Saída 0 = só documento · 1 = suíte · 2 = não deu para saber (quem chama roda a suíte).
Só biblioteca padrão.
"""

import os
import re
import subprocess
import sys

DOCUMENTO = re.compile(r"^(?:docs|claude)/.+\.md$")


def e_documento(arquivos):
    arquivos = list(arquivos)
    return bool(arquivos) and all(DOCUMENTO.match(a) for a in arquivos)


def _nomes(*args):
    # -z: nome com acento não vem entre aspas (core.quotePath). --no-renames: mover
    # código para docs/ aparece como remoção fora de docs/ — e chama a suíte.
    saida = subprocess.run(["git", *args, "-z"], capture_output=True, check=True).stdout
    return [n.decode("utf-8") for n in saida.split(b"\0") if n]


def arquivos_em_stage():
    return _nomes("diff", "--cached", "--name-only", "--no-renames")


def arquivos_da_mudanca(base="origin/main"):
    """A branch inteira contra a base, mais o que ainda não foi commitado (stage, árvore
    e arquivo novo) — não só o último commit."""
    nomes = set(_nomes("diff", "--name-only", "--no-renames", f"{base}...HEAD"))
    nomes |= set(_nomes("diff", "--name-only", "--no-renames", "HEAD"))
    nomes |= set(_nomes("ls-files", "--others", "--exclude-standard"))
    return sorted(nomes)


def main(argv):
    if argv not in (["--mudanca"], ["--stage"]):
        print("uso: so_documento.py --mudanca | --stage", file=sys.stderr)
        return 2
    try:
        # Da raiz: chamado de uma subpasta, o `ls-files --others` só veria a subpasta.
        os.chdir(subprocess.run(["git", "rev-parse", "--show-toplevel"], capture_output=True,
                                check=True, text=True).stdout.strip())
        arquivos = arquivos_em_stage() if argv == ["--stage"] else arquivos_da_mudanca()
    except (OSError, subprocess.CalledProcessError, UnicodeDecodeError) as erro:
        print(f"so_documento: não deu para ler o diff ({type(erro).__name__})",
              file=sys.stderr)
        return 2
    return 0 if e_documento(arquivos) else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
