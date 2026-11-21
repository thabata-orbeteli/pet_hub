"""T-061 · leitura da `docs/fila.md` para o portão de merge e o `rodar-fila.sh`.

Só biblioteca padrão. As regras de leitura são as do hook de abertura
(`.claude/hooks/lembrete-etapa.sh`, T-044/T-059), que tem a cópia dele: tarefa
é `### T-0xx · título` depois de `## Tarefas`, fora de bloco de código; campo é
a linha `| **Nome** | valor |`; o valor de Status e de Merge é o primeiro trecho
entre crases.

Dependência é o que a fila escreve em português: *"depois da T-0xx"* (e
*"e da T-0yy"* na mesma frase), no **Objetivo** ou no **Para se** — o mesmo
critério do `/proxima-tarefa`. *"antes da T-0xx"* não é dependência.

`python3 scripts/fila.py --conferir docs/fila.md` confere os campos da fila — a
verificação de documento do pre-commit e do `scripts/testes-da-mudanca.sh` (20/11/2026).
"""

import re

TAREFA = re.compile(r"^### (T-\d+) · (.+?)\s*$")
CAMPO = re.compile(r"^\|\s*\*\*(.+?)\*\*\s*\|(.*)\|\s*$")
CRASE = re.compile(r"`([^`]+)`")
SECAO = re.compile(r"^\*\*([^*]+?)\.\*\*")
# Da palavra "depois" até o fim da frase (". ", " · " ou fim do trecho).
FRASE_DEPOIS = re.compile(r"\bdepois d[ao] .*?(?:\.\s|\s·\s|$)", re.DOTALL)
ID_NA_FRASE = re.compile(r"\b(?:depois|e) d[ao] (T-\d+)")
SECOES_DE_DEPENDENCIA = ("Objetivo", "Para se")


def ler_tarefas(texto):
    """Tarefas na ordem física: `{"id", "titulo", "campos", "secoes"}`.

    `secoes` guarda o texto de cada parágrafo que começa com `**Nome.**`, até o
    próximo `**Outro.**` ou a próxima tarefa."""
    tarefas = []
    em_tarefas = em_codigo = False
    atual = None
    secao = None
    for linha in texto.splitlines():
        if linha.startswith("```"):
            em_codigo = not em_codigo
            continue
        if em_codigo:
            continue
        if linha.startswith("## "):
            em_tarefas = linha.strip() == "## Tarefas"
            atual = secao = None
            continue
        if not em_tarefas:
            continue
        m = TAREFA.match(linha)
        if m:
            atual = {"id": m.group(1), "titulo": m.group(2), "campos": {}, "secoes": {}}
            tarefas.append(atual)
            secao = None
            continue
        if atual is None:
            continue
        m = CAMPO.match(linha)
        if m:
            atual["campos"].setdefault(m.group(1).strip(), m.group(2).strip())
            continue
        m = SECAO.match(linha)
        if m:
            secao = m.group(1).strip()
            atual["secoes"].setdefault(secao, "")
        if secao is not None:
            atual["secoes"][secao] += linha + "\n"
    return tarefas


def _primeira_crase(tarefa, campo):
    m = CRASE.search(tarefa["campos"].get(campo, ""))
    return m.group(1).strip() if m else None


def status(tarefa):
    """`parado` — motivo vale como `parado`."""
    return _primeira_crase(tarefa, "Status")


def merge(tarefa):
    """`auto` ou `manual`; qualquer outra coisa (ou nada) volta como está."""
    return _primeira_crase(tarefa, "Merge")


def modelo_esforco(tarefa):
    valores = CRASE.findall(tarefa["campos"].get("Modelo / esforço", ""))
    if len(valores) < 2:
        return None
    return valores[0].strip(), valores[1].strip()


def dependencias(tarefa):
    """Ids citados como *"depois da T-0xx"* no Objetivo ou no Para se, na ordem."""
    ids = []
    for nome in SECOES_DE_DEPENDENCIA:
        texto = " ".join(tarefa["secoes"].get(nome, "").split())
        for frase in FRASE_DEPOIS.findall(texto):
            for tid in ID_NA_FRASE.findall(frase):
                if tid != tarefa["id"] and tid not in ids:
                    ids.append(tid)
    return ids


def por_id(tarefas, tid):
    return next((t for t in tarefas if t["id"] == tid), None)


def tipo(tarefa):
    """`documento` ou `código` (20/11/2026); `None` sem o campo."""
    return _primeira_crase(tarefa, "Tipo")


# ── conferência da fila: a verificação de documento do pre-commit e da sessão ──────────
#
# A `docs/fila.md` é lida por código — este módulo, o `rodar-fila.sh`, o portão do merge e
# o hook de abertura. Um campo quebrado não quebra teste nenhum, só a rodada seguinte.

STATUS_VALIDOS = ("a fazer", "em andamento", "feito", "parado", "descartado")
MERGE_VALIDOS = ("auto", "manual")
TIPO_VALIDOS = ("documento", "código")


def conferir(texto):
    """Problemas da fila, um por linha; lista vazia = a fila é lida inteira."""
    tarefas = ler_tarefas(texto)
    if not tarefas:
        return ["nenhuma tarefa lida — a seção `## Tarefas` sumiu ou mudou de nome?"]
    problemas = []
    vistos = {}
    for t in tarefas:
        vistos[t["id"]] = vistos.get(t["id"], 0) + 1
    problemas += [f"{tid} aparece {n} vezes" for tid, n in vistos.items() if n > 1]
    for t in tarefas:
        for campo, valor, validos in (("Status", status(t), STATUS_VALIDOS),
                                      ("Merge", merge(t), MERGE_VALIDOS)):
            if valor is None:
                problemas.append(f"{t['id']}: {campo} sem valor entre crases")
            elif valor not in validos:
                problemas.append(f"{t['id']}: {campo} `{valor}` — vale "
                                 + " · ".join(f"`{v}`" for v in validos))
        if modelo_esforco(t) is None:
            problemas.append(f"{t['id']}: Modelo / esforço sem os dois valores entre crases")
        if "Tipo" in t["campos"] and tipo(t) is None:
            problemas.append(f"{t['id']}: Tipo sem valor entre crases")
        elif "Tipo" in t["campos"] and tipo(t) not in TIPO_VALIDOS:
            problemas.append(f"{t['id']}: Tipo `{tipo(t)}` — vale "
                             + " · ".join(f"`{v}`" for v in TIPO_VALIDOS))
    return problemas


def _principal(argv):
    import sys
    from pathlib import Path

    if len(argv) != 2 or argv[0] != "--conferir":
        print("uso: fila.py --conferir docs/fila.md", file=sys.stderr)
        return 2
    # `-`: o texto vem pelo stdin — o pre-commit passa a versão do stage (`git show :…`),
    # não a da árvore. Fila que sumiu é problema: o rodar-fila e o portão a leem.
    if argv[1] == "-":
        caminho, texto = "docs/fila.md (stage)", sys.stdin.read()
    else:
        caminho = Path(argv[1])
        if not caminho.exists():
            print(f"{caminho}: não existe — o rodar-fila e o portão leem a fila",
                  file=sys.stderr)
            return 1
        texto = caminho.read_text(encoding="utf-8")
    problemas = conferir(texto)
    if problemas:
        print(f"{caminho}: a fila não é lida inteira —", file=sys.stderr)
        for p in problemas:
            print(f"  - {p}", file=sys.stderr)
        return 1
    print(f"{caminho}: {len(ler_tarefas(texto))} tarefas lidas, campos em ordem")
    return 0


if __name__ == "__main__":
    import sys

    sys.exit(_principal(sys.argv[1:]))
