"""T-061 · leitura da `docs/fila.md` para o portão de merge e o `rodar-fila.sh`.

Só biblioteca padrão. Tarefa é `### T-0xx · título` depois de `## Tarefas`, fora de
bloco de código; campo é a linha `| **Nome** | valor |`; o valor de Status e de Merge é
o primeiro trecho entre crases. O hook de abertura (`.claude/hooks/lembrete-etapa.sh`,
T-044/T-059) lê a fila e as branches remotas por aqui (04/12/2026) — sem cópia.

**A tarefa da vez (04/12/2026).** `python3 scripts/fila.py --proxima` imprime só a próxima
`a fazer`, pulando a que tem branch `origin/tarefa/T-0xx-*`, com o bloco completo dela;
`--tarefa T-0xx`, só aquela. O `/proxima-tarefa` e o `/proxima-tarefa-fila` usam isso no
lugar de ler a `docs/fila.md` inteira.

Dependência é o que a fila escreve em português: *"depois da T-0xx"* (e
*"e da T-0yy"* na mesma frase), no **Objetivo** ou no **Para se** — o mesmo
critério do `/proxima-tarefa`. *"antes da T-0xx"* não é dependência.

`python3 scripts/fila.py --conferir docs/fila.md` confere os campos da fila — a
verificação de documento do pre-commit e do `scripts/testes-da-mudanca.sh` (20/11/2026).

**A fila arquivada (04/12/2026).** Tarefa feita ou descartada sai da `docs/fila.md` para a
`docs/fila-feitas.md`, uma linha cada: `- T-0xx · título · #N` (ou `#N, #M`) ou
`- T-0xx · título · descartado: motivo`. Quem move é `--arquivar T-0xx '#N'` — a sessão não lê
nenhum dos dois arquivos. Dependência arquivada conta como terminada; id em nenhuma das listas,
não. O próximo id (`--proximo-id`) considera as duas listas: id nunca é reaproveitado.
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


# ── a fila arquivada: docs/fila-feitas.md (04/12/2026) ───────────────────────────────

CABECALHO_FEITAS = """# Fila — tarefas feitas e descartadas

> Saíram da `docs/fila.md`, uma linha cada: id · título · PR, ou `descartado: motivo`.
> Quem escreve é o `python3 scripts/fila.py --arquivar T-0xx '#N'`; nenhuma sessão precisa
> ler este arquivo. Ids nunca são reaproveitados: `python3 scripts/fila.py --proximo-id`
> lê as duas listas.

"""
# O título fica com o último " · " antes do destino (o greedy volta até o destino casar).
LINHA_FEITA = re.compile(r"^- (T-\d{3,}) · (.+) · (#\d+(?:, #\d+)*|descartado: \S.*?)\s*$")
DESTINO = re.compile(r"^(?:#\d+(?:, #\d+)*|descartado: \S.*)$")
ID = re.compile(r"\bT-(\d+)\b")
# Onde termina o bloco de uma tarefa: a próxima tarefa, o divisor de grupo, a seção, a régua.
DIVISOR = re.compile(r"^\*\*— .+ —\*\*\s*$")
FIM_DE_BLOCO = re.compile(r"^(?:### |## |---\s*$|\*\*— .+ —\*\*\s*$)")


def ler_feitas(texto):
    """`([{"id", "titulo", "destino"}], [linhas que começam com "- " e não casam])`."""
    feitas, ruins = [], []
    for linha in texto.splitlines():
        if not linha.startswith("- "):
            continue
        m = LINHA_FEITA.match(linha)
        if m:
            feitas.append({"id": m.group(1), "titulo": m.group(2), "destino": m.group(3)})
        else:
            ruins.append(linha)
    return feitas, ruins


def ids_feitos(texto):
    return {f["id"] for f in ler_feitas(texto)[0]}


def situacao_da_dependencia(tid, tarefas, arquivadas):
    """`None` se a tarefa terminou (arquivada, ou `feito`/`descartado` ainda na fila);
    senão o que falta, para a mensagem: o status entre crases, ou que o id não existe."""
    if tid in arquivadas:
        return None
    alvo = por_id(tarefas, tid)
    if alvo is None:
        return "não está na fila nem na fila-feitas"
    if status(alvo) in ("feito", "descartado"):
        return None
    return f"`{status(alvo)}`"


def proximo_id(texto_fila, texto_feitas):
    numeros = [int(t["id"][2:]) for t in ler_tarefas(texto_fila)]
    numeros += [int(f["id"][2:]) for f in ler_feitas(texto_feitas)[0]]
    return f"T-{max(numeros, default=0) + 1:03d}"


def _limites_do_bloco(linhas, tid):
    """`(início, fim)` do bloco da tarefa em `linhas` — do `### T-0xx` até a próxima tarefa,
    o divisor de grupo, a seção ou a régua —, ou None."""
    em_tarefas = em_codigo = False
    inicio = None
    for i, linha in enumerate(linhas):
        if linha.startswith("```"):
            em_codigo = not em_codigo
            continue
        if em_codigo:
            continue
        if linha.startswith("## "):
            em_tarefas = linha.strip() == "## Tarefas"
        if inicio is not None and FIM_DE_BLOCO.match(linha):
            return inicio, i
        if em_tarefas and inicio is None and (m := TAREFA.match(linha)) and m.group(1) == tid:
            inicio = i
    return None if inicio is None else (inicio, len(linhas))


def bloco(texto_fila, tid):
    """O texto inteiro da tarefa, sem as linhas em branco do fim — ou None."""
    linhas = texto_fila.split("\n")
    limites = _limites_do_bloco(linhas, tid)
    if limites is None:
        return None
    return "\n".join(linhas[limites[0]:limites[1]]).rstrip() + "\n"


# ── a tarefa da vez: só ela, não a fila inteira (04/12/2026) ─────────────────────────
#
# `--proxima` e `--tarefa T-0xx` são o que o `/proxima-tarefa`, o `/proxima-tarefa-fila` e o
# hook de abertura (`.claude/hooks/lembrete-etapa.sh`) usam no lugar de ler a `docs/fila.md`
# inteira. Branch `origin/tarefa/T-0xx-*` = tarefa em andamento noutra sessão (T-059): só
# conta para tarefa `a fazer` ou `em andamento` — branch de tarefa terminada pode sobrar.

BRANCH_TAREFA = re.compile(r"^origin/tarefa/(T-\d+)(?:-|$)")
BRANCH_ATUAL = re.compile(r"^tarefa/(T-\d+)(?:-|$)")
ABERTAS = ("a fazer", "em andamento")


def branches_remotas(prazo=10):
    """`({id: [branches]}, aviso)` das `origin/tarefa/T-0xx-*` de OUTRAS sessões, depois de
    um `git fetch --prune` com `prazo` segundos. Fetch que falha vira aviso, e a lista usa as
    refs que já tem. Fora de repositório git, ou sem `origin`: nada, e sem aviso. A branch em
    que a sessão está não conta — é a da própria tarefa (retomar, /clear)."""
    import os
    import subprocess

    def git(*args):
        # GIT_TERMINAL_PROMPT=0: credencial faltando falha em vez de esperar senha.
        return subprocess.run(["git", *args], capture_output=True, text=True, timeout=prazo,
                              env={**os.environ, "GIT_TERMINAL_PROMPT": "0"})

    try:
        if git("rev-parse", "--is-inside-work-tree").returncode != 0:
            return {}, None
        if git("remote", "get-url", "origin").returncode != 0:
            return {}, None
    except (OSError, subprocess.TimeoutExpired):
        return {}, None

    aviso = None
    try:
        fetch = git("fetch", "--quiet", "--prune", "origin")
        if fetch.returncode != 0:
            erro = (fetch.stderr.strip().splitlines() or ["sem mensagem"])[-1]
            aviso = f"⚠️ git fetch falhou ({erro}): a lista de em andamento pode estar velha."
    except subprocess.TimeoutExpired:
        aviso = (f"⚠️ git fetch falhou (passou de {prazo} s): "
                 "a lista de em andamento pode estar velha.")

    m = BRANCH_ATUAL.match(git("branch", "--show-current").stdout.strip())
    propria = m.group(1) if m else None
    por_tarefa = {}
    for linha in git("branch", "-r", "--list", "origin/tarefa/T-*").stdout.splitlines():
        nome = linha.strip()
        m = BRANCH_TAREFA.match(nome)
        if m and m.group(1) != propria:
            por_tarefa.setdefault(m.group(1), []).append(nome)
    return por_tarefa, aviso


def proxima(tarefas, remotas):
    """A primeira `a fazer` na ordem física sem branch remota, ou None."""
    return next((t for t in tarefas if status(t) == "a fazer" and t["id"] not in remotas),
                None)


def em_andamento(tarefas, remotas):
    """`[(id, [branches])]` das tarefas abertas na fila que já têm branch remota."""
    return [(t["id"], remotas[t["id"]]) for t in tarefas
            if status(t) in ABERTAS and t["id"] in remotas]


def dependencias_puladas(tarefa, remotas):
    return [d for d in dependencias(tarefa) if d in remotas]


def _avisos_da_tarefa(t, remotas):
    linhas = []
    if t["id"] in remotas:
        linhas.append(f"⚠️ {t['id']} já tem branch remota ({', '.join(remotas[t['id']])}): "
                      "em andamento noutra sessão.")
    for dep in dependencias_puladas(t, remotas):
        linhas.append(f"⚠️ {t['id']} depende da {dep}, pulada (branch remota): não comece.")
    return linhas


def _imprimir_proxima(texto, remotas, aviso, caminho=None):
    """(saída, código): 0 com a tarefa; 1 sem tarefa livre."""
    caminho = caminho or FILA
    tarefas = ler_tarefas(texto)
    linhas = [aviso] if aviso else []
    puladas = [f"{tid} ({', '.join(nomes)})" for tid, nomes in em_andamento(tarefas, remotas)]
    if puladas:
        linhas.append("Pulada (branch remota, em andamento noutra sessão): "
                      + " · ".join(puladas))
    t = proxima(tarefas, remotas)
    if t is None:
        linhas.append(f"Nenhuma tarefa `a fazer` sem branch remota em {caminho}.")
        parados = [x["id"] for x in tarefas if status(x) == "parado"]
        if parados:
            linhas.append(f"Paradas, esperando decisão: {', '.join(parados)}.")
        return "\n".join(linhas) + "\n", 1
    linhas += _avisos_da_tarefa(t, remotas)
    cabeca = "\n".join(linhas) + "\n\n" if linhas else ""
    return cabeca + bloco(texto, t["id"]), 0


def _imprimir_tarefa(texto, tid, remotas, aviso):
    """(saída, código): 0 com a tarefa; 1 se ela não está na fila."""
    t = por_id(ler_tarefas(texto), tid)
    if t is None:
        return None, 1
    linhas = ([aviso] if aviso else []) + _avisos_da_tarefa(t, remotas)
    cabeca = "\n".join(linhas) + "\n\n" if linhas else ""
    return cabeca + bloco(texto, tid), 0


def arquivar(texto_fila, texto_feitas, tid, destino):
    """(fila nova, fila-feitas nova): o bloco da tarefa sai da fila — e o divisor de grupo
    que ficar vazio sai junto —, e a linha dela entra no fim da fila-feitas."""
    if not DESTINO.match(destino):
        raise ValueError(f"destino `{destino}` — vale `#N`, `#N, #M` ou `descartado: motivo`")
    if tid in ids_feitos(texto_feitas):
        raise ValueError(f"{tid} já está na docs/fila-feitas.md")
    tarefa = por_id(ler_tarefas(texto_fila), tid)
    if tarefa is None:
        raise ValueError(f"{tid} não está na docs/fila.md")

    linhas = texto_fila.split("\n")
    limites = _limites_do_bloco(linhas, tid)
    if limites is None:  # o `ler_tarefas` achou e esta leitura não: mesma regra, não acontece
        raise ValueError(f"{tid}: bloco não encontrado na docs/fila.md")
    inicio, fim = limites
    del linhas[inicio:fim]

    # O divisor que ficou sem tarefa: só linhas em branco entre ele e o próximo fim de bloco.
    anterior = inicio - 1
    while anterior >= 0 and not linhas[anterior].strip():
        anterior -= 1
    seguinte = inicio
    while seguinte < len(linhas) and not linhas[seguinte].strip():
        seguinte += 1
    acabou = seguinte >= len(linhas) or not linhas[seguinte].startswith("### ")
    if anterior >= 0 and DIVISOR.match(linhas[anterior]) and acabou:
        del linhas[anterior:seguinte]

    nova = "\n".join(linhas).rstrip("\n") + "\n"
    feitas = texto_feitas if texto_feitas.strip() else CABECALHO_FEITAS
    if not feitas.endswith("\n"):
        feitas += "\n"
    return nova, feitas + f"- {tid} · {tarefa['titulo']} · {destino}\n"


# ── conferência da fila: a verificação de documento do pre-commit e da sessão ──────────
#
# A `docs/fila.md` é lida por código — este módulo, o `rodar-fila.sh`, o portão do merge e
# o hook de abertura. Um campo quebrado não quebra teste nenhum, só a rodada seguinte.

# `feito` e `descartado` não ficam na fila: a tarefa vai para a docs/fila-feitas.md
# (04/12/2026) — e a conferência diz como.
STATUS_VALIDOS = ("a fazer", "em andamento", "parado")
STATUS_ARQUIVADOS = ("feito", "descartado")
MERGE_VALIDOS = ("auto", "manual")
TIPO_VALIDOS = ("documento", "código")


# A fila que acabou diz que acabou: sem esta linha, zero tarefa lida segue sendo erro — é
# assim que um título `### T-0xx` fora do formato não passa por fila vazia.
FILA_VAZIA = "*Fila vazia.*"


def _fila_vazia_declarada(texto):
    _, achou, secao = texto.partition("\n## Tarefas\n")
    linhas = secao.split("\n## ")[0].splitlines()
    return bool(achou) and FILA_VAZIA in linhas and not any(li.startswith("### ") for li in linhas)


def conferir(texto, feitas=""):
    """Problemas da fila e da fila-feitas, um por linha; lista vazia = as duas são lidas
    inteiras."""
    tarefas = ler_tarefas(texto)
    if not tarefas:
        if _fila_vazia_declarada(texto):
            return []
        return ["nenhuma tarefa lida — a seção `## Tarefas` sumiu ou mudou de nome? "
                f"Se a fila acabou mesmo, escreva nela a linha `{FILA_VAZIA}`"]
    problemas = []
    vistos = {}
    for t in tarefas:
        vistos[t["id"]] = vistos.get(t["id"], 0) + 1
    problemas += [f"{tid} aparece {n} vezes" for tid, n in vistos.items() if n > 1]

    arquivadas, ruins = ler_feitas(feitas)
    problemas += [f"docs/fila-feitas.md: linha fora do formato `- T-0xx · título · #N` "
                  f"(ou `descartado: motivo`): {linha}" for linha in ruins]
    na_feitas = {}
    for f in arquivadas:
        na_feitas[f["id"]] = na_feitas.get(f["id"], 0) + 1
    problemas += [f"{tid} aparece {n} vezes na docs/fila-feitas.md"
                  for tid, n in na_feitas.items() if n > 1]
    problemas += [f"{tid} está na fila e na docs/fila-feitas.md — id não se reaproveita "
                  "(`--proximo-id`)" for tid in vistos if tid in na_feitas]

    for t in tarefas:
        valor = status(t)
        if valor in STATUS_ARQUIVADOS:
            problemas.append(f"{t['id']}: Status `{valor}` não fica na fila — "
                             f"`python3 scripts/fila.py --arquivar {t['id']} '#N'`")
        for campo, valor, validos in (("Status", valor, STATUS_VALIDOS),
                                      ("Merge", merge(t), MERGE_VALIDOS)):
            if valor is None:
                problemas.append(f"{t['id']}: {campo} sem valor entre crases")
            elif valor not in validos and valor not in STATUS_ARQUIVADOS:
                problemas.append(f"{t['id']}: {campo} `{valor}` — vale "
                                 + " · ".join(f"`{v}`" for v in validos))
        if modelo_esforco(t) is None:
            problemas.append(f"{t['id']}: Modelo / esforço sem os dois valores entre crases")
        if "Tipo" in t["campos"] and tipo(t) is None:
            problemas.append(f"{t['id']}: Tipo sem valor entre crases")
        elif "Tipo" in t["campos"] and tipo(t) not in TIPO_VALIDOS:
            problemas.append(f"{t['id']}: Tipo `{tipo(t)}` — vale "
                             + " · ".join(f"`{v}`" for v in TIPO_VALIDOS))
        for dep in dependencias(t):
            if dep not in vistos and dep not in na_feitas:
                problemas.append(f"{t['id']}: depende da {dep}, que não está em nenhuma "
                                 "das listas (fila nem fila-feitas)")
    return problemas


def _ler_feitas_do_stage():
    """A fila-feitas que vai no commit; fora de repositório ou sem ela no stage, a da
    árvore; sem nenhuma, vazia — e a dependência órfã é que acusa."""
    import subprocess
    from pathlib import Path

    try:
        r = subprocess.run(["git", "show", f":{FEITAS}"], capture_output=True, text=True)
        if r.returncode == 0:
            return r.stdout
    except OSError:
        pass
    arq = Path(FEITAS)
    return arq.read_text(encoding="utf-8") if arq.exists() else ""


FILA = "docs/fila.md"
FEITAS = "docs/fila-feitas.md"
USO = ("uso: fila.py --proxima | --tarefa T-0xx | --conferir docs/fila.md | --conferir -"
       " | --proximo-id | --arquivar T-0xx '#N' | --arquivar T-0xx 'descartado: motivo'")


def _principal(argv):
    import os
    import sys
    from pathlib import Path

    if argv == ["--proxima"] or (len(argv) == 2 and argv[0] == "--tarefa"):
        texto = Path(FILA).read_text(encoding="utf-8")
        remotas, aviso = branches_remotas(int(os.environ.get("FILA_PRAZO_FETCH", "10")))
        if argv[0] == "--proxima":
            saida, codigo = _imprimir_proxima(texto, remotas, aviso)
        else:
            saida, codigo = _imprimir_tarefa(texto, argv[1], remotas, aviso)
            if saida is None:
                print(f"{argv[1]} não está na {FILA} — terminada vai para a {FEITAS}",
                      file=sys.stderr)
                return codigo
        print(saida, end="")
        return codigo
    if argv == ["--proximo-id"]:
        feitas = Path(FEITAS)
        print(proximo_id(Path(FILA).read_text(encoding="utf-8"),
                         feitas.read_text(encoding="utf-8") if feitas.exists() else ""))
        return 0
    if len(argv) == 3 and argv[0] == "--arquivar":
        feitas = Path(FEITAS)
        try:
            nova, novas = arquivar(Path(FILA).read_text(encoding="utf-8"),
                                   feitas.read_text(encoding="utf-8") if feitas.exists() else "",
                                   argv[1], argv[2])
        except ValueError as erro:
            print(f"não arquivei: {erro}", file=sys.stderr)
            return 1
        Path(FILA).write_text(nova, encoding="utf-8")
        feitas.write_text(novas, encoding="utf-8")
        print(f"{argv[1]}: saiu da {FILA} → {FEITAS} ({argv[2]})")
        return 0
    if len(argv) != 2 or argv[0] != "--conferir":
        print(USO, file=sys.stderr)
        return 2
    # `-`: o texto vem pelo stdin — o pre-commit passa a versão do stage (`git show :…`),
    # não a da árvore. Fila que sumiu é problema: o rodar-fila e o portão a leem.
    if argv[1] == "-":
        caminho, texto = "docs/fila.md (stage)", sys.stdin.read()
        feitas = _ler_feitas_do_stage()
    else:
        caminho = Path(argv[1])
        if not caminho.exists():
            print(f"{caminho}: não existe — o rodar-fila e o portão leem a fila",
                  file=sys.stderr)
            return 1
        texto = caminho.read_text(encoding="utf-8")
        vizinha = caminho.with_name("fila-feitas.md")
        feitas = vizinha.read_text(encoding="utf-8") if vizinha.exists() else ""
    problemas = conferir(texto, feitas)
    if problemas:
        print(f"{caminho}: a fila não é lida inteira —", file=sys.stderr)
        for p in problemas:
            print(f"  - {p}", file=sys.stderr)
        return 1
    print(f"{caminho}: {len(ler_tarefas(texto))} tarefas lidas, "
          f"{len(ler_feitas(feitas)[0])} arquivadas, campos em ordem")
    return 0


if __name__ == "__main__":
    import sys

    sys.exit(_principal(sys.argv[1:]))
