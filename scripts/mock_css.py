"""Recompila o CSS embutido de um ou mais mocks de `docs/mocks/`.

Cada mock abre sozinho no navegador porque leva o CSS do Tailwind dentro de um
`<style>` no `<head>`. Ao mudar classes num mock, rode este script para gerar de
novo esse `<style>`, só com as classes que o próprio arquivo usa.

Uso (na raiz do repositório, depois de `npm ci`):

    python3 scripts/mock_css.py docs/mocks/checkout-pix.html [outros.html ...]

Os tokens vêm de `static/css/input.css` (o bloco `@theme`), que espelha
`docs/marca-identidade.md` §3.1 — nunca cor ou fonte fora deles.
"""

import re
import subprocess
import sys
import tempfile
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
ENTRADA_DO_APP = RAIZ / "static/css/input.css"
TAILWIND = RAIZ / "node_modules/.bin/tailwindcss"


def tokens_da_marca() -> str:
    """Devolve as linhas `--color-*` e `--font-*` do `@theme` do app."""
    css = ENTRADA_DO_APP.read_text(encoding="utf-8")
    bloco = re.search(r"@theme[^{]*\{(.*?)\n\}", css, re.S)
    if not bloco:
        sys.exit("Não achei o @theme em static/css/input.css.")
    linhas = re.findall(r"--(?:color|font)-[\w-]+:\s*[^;]+;", bloco.group(1))
    return "\n".join(f"  {linha}" for linha in linhas)


def recompilar(mock: Path) -> None:
    html = mock.read_text(encoding="utf-8")
    inicio = html.find("<style>")
    fim = html.find("</style>")
    if inicio == -1 or fim == -1:
        sys.exit(f"{mock}: sem <style> no <head>.")
    # Dentro de node_modules: o `@import "tailwindcss"` precisa achar o pacote, e
    # a pasta já fica fora do Git.
    with tempfile.TemporaryDirectory(dir=RAIZ / "node_modules") as pasta:
        pasta = Path(pasta)
        # O Tailwind lê as classes do HTML sem o CSS antigo, senão o CSS velho
        # vira fonte de classes que o mock não usa mais.
        fonte = pasta / "mock.html"
        fonte.write_text(
            html[:inicio] + html[fim + len("</style>") :], encoding="utf-8"
        )
        entrada = pasta / "input.css"
        entrada.write_text(
            '@import "tailwindcss" source(none);\n'
            f'@source "{fonte}";\n'
            "@theme {\n" + tokens_da_marca() + "\n}\n",
            encoding="utf-8",
        )
        saida = pasta / "output.css"
        subprocess.run(
            [str(TAILWIND), "-i", str(entrada), "-o", str(saida), "--minify"],
            check=True,
            capture_output=True,
        )
        css = saida.read_text(encoding="utf-8").strip()
    mock.write_text(
        html[: inicio + len("<style>")] + css + html[fim:], encoding="utf-8"
    )
    print(f"{mock}: CSS recompilado ({len(css):,} bytes)")


if __name__ == "__main__":
    if len(sys.argv) < 2:
        sys.exit(__doc__)
    if not TAILWIND.exists():
        sys.exit("Falta o Tailwind: rode `npm ci` na raiz.")
    for caminho in sys.argv[1:]:
        recompilar(Path(caminho))
