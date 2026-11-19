"""T-061 · leitura da `docs/fila.md` para o portão de merge e o `rodar-fila.sh`.

Só biblioteca padrão. As regras de leitura são as do hook de abertura
(`.claude/hooks/lembrete-etapa.sh`, T-044/T-059), que tem a cópia dele: tarefa
é `### T-0xx · título` depois de `## Tarefas`, fora de bloco de código; campo é
a linha `| **Nome** | valor |`; o valor de Status e de Merge é o primeiro trecho
entre crases.

Dependência é o que a fila escreve em português: *"depois da T-0xx"* (e
*"e da T-0yy"* na mesma frase), no **Objetivo** ou no **Para se** — o mesmo
critério do `/proxima-tarefa`. *"antes da T-0xx"* não é dependência.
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
