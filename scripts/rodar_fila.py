"""T-061 · fila sem supervisão — roda a `docs/fila.md` uma tarefa por vez.

Uso: `scripts/rodar-fila.sh [-n N] [--seco]` (claude/ambiente-desenvolvimento.md,
"Fila sem supervisão"). Só biblioteca padrão; fala com o GitHub pelo `gh`.

Cada volta do laço abre UMA sessão `claude -p`, num processo novo, e espera ela
terminar. Nunca duas: uma trava (`flock`) em `.git/rodar-fila.lock` impede uma
segunda instância no mesmo clone. A ordem de cada volta:

1. issue `decisão` respondida pela Thábata → sessão que aplica a resposta na
   branch da tarefa e segue a tarefa; o script comenta "aplicado em {commit}" e
   fecha a issue. Resposta ambígua → o script comenta a pergunta e deixa aberta;
2. issue `aplicar` aberta pela Thábata → sessão que aplica o prompt numa branch
   `aplicar/issue-N-…` e abre o PR; o script comenta o link e fecha;
3. a próxima tarefa `a fazer` da fila da `origin/main`, pulando a que tem branch
   remota (em andamento, PR aberto ou parada) e a que depende (*"depois da
   T-0xx"*) de uma tarefa que não terminou — sempre dizendo por quê.

A sessão nunca espera resposta: tarefa que precisa de decisão vira `parado` na
branch dela e devolve a pergunta no arquivo `RODAR_FILA_RESULTADO`; o script
abre a issue `decisão`. Sessão que termina sem esse arquivo para tudo — estado
desconhecido não segue (`architecture.md` §4.23, falha barulhenta).

Para de vez sem trabalho independente, ao atingir N sessões ou no segundo CI
vermelho seguido. No fim, o log com as três listas — feitas, paradas com a
pergunta, PRs esperando merge — vai para a tela e para `.git/rodar-fila/`.

Só vira prompt texto escrito pela conta `thabata-orbeteli` (DONA) — a resposta
da issue `decisão` e o corpo da issue `aplicar` — e só se nenhuma outra conta o
editou; editado por outra, o script recusa e comenta na issue. O `gh` tem de
estar autenticado nessa conta. Os comentários do próprio script levam a marca
`<!-- rodar-fila -->`, e é ela que separa "o script perguntou" de "a Thábata
respondeu".
"""

import argparse
import datetime
import fcntl
import json
import os
import re
import subprocess
import sys
import tempfile
import unicodedata
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import fila  # noqa: E402

MARCA = "<!-- rodar-fila -->"
# A única conta cujo texto vira prompt — e a que o `gh` tem de estar usando.
DONA = "thabata-orbeteli"
ROTULOS = {
    "decisão": ("d93f0b", "Tarefa parada esperando decisão da Thábata (T-061)"),
    "aplicar": ("0e8a16", "Prompt da Thábata para o rodar-fila aplicar (T-061)"),
}
RESULTADOS = {"feito", "pr", "parado", "ambigua"}
BRANCH_TAREFA = re.compile(r"^origin/tarefa/(T-\d+)(?:-|$)")
BRANCH_APLICAR = re.compile(r"^origin/aplicar/issue-(\d+)(?:-|$)")
TITULO_DECISAO = re.compile(r"^(T-\d+) · ")
TERMINADAS = ("feito", "descartado")

PRAZO_SESSAO = int(os.environ.get("RODAR_FILA_PRAZO_SESSAO", str(4 * 3600)))
PRAZO_CI = int(os.environ.get("RODAR_FILA_PRAZO_CI", str(45 * 60)))
INTERVALO_CI = os.environ.get("RODAR_FILA_INTERVALO_CI", "30")
PRAZO_REDE = 60
CI_VERMELHO_PARA = 2
MAX_RECUSAS = 20  # trava contra laço: cada recusa comenta e tira a issue da fila


class Parar(Exception):
    """Para o laço inteiro, com o motivo no log."""


def rodar(args, cwd, timeout=PRAZO_REDE, **kw):
    try:
        r = subprocess.run(
            args, cwd=cwd, capture_output=True, text=True, timeout=timeout,
            stdin=subprocess.DEVNULL,
            env={**os.environ, "GIT_TERMINAL_PROMPT": "0", "GH_PROMPT_DISABLED": "1"},
            **kw,
        )
    except (OSError, subprocess.TimeoutExpired) as erro:
        raise Parar(f"{' '.join(args[:3])}: {type(erro).__name__}") from erro
    if r.returncode != 0:
        erro = (r.stderr.strip().splitlines() or ["sem mensagem"])[-1]
        raise Parar(f"{' '.join(args[:3])} falhou: {erro}")
    return r.stdout


def gh_json(cwd, *args):
    saida = rodar(["gh", *args], cwd)
    try:
        return json.loads(saida)
    except json.JSONDecodeError as erro:
        raise Parar(f"gh {' '.join(args[:2])}: resposta não é JSON") from erro


# ── leitura do estado ─────────────────────────────────────────────────────────


def ler_estado(cwd, login):
    """Fila da `origin/main`, branches remotas, PRs e issues abertos."""
    rodar(["git", "fetch", "--quiet", "--prune", "origin"], cwd)
    tarefas = fila.ler_tarefas(rodar(["git", "show", "origin/main:docs/fila.md"], cwd))
    branches = [
        linha.strip()
        for linha in rodar(["git", "branch", "-r"], cwd).splitlines()
        if "->" not in linha
    ]
    campos = "number,title,body,author,createdAt,url,comments"
    return {
        "tarefas": tarefas,
        "branches": branches,
        "prs": gh_json(cwd, "pr", "list", "--state", "open", "--limit", "100",
                       "--json", "number,headRefName,url"),
        "decisao": [i for i in gh_json(cwd, "issue", "list", "--label", "decisão",
                                       "--state", "open", "--limit", "100", "--json", campos)
                    if autor(i) == login],
        "aplicar": [i for i in gh_json(cwd, "issue", "list", "--label", "aplicar",
                                       "--state", "open", "--limit", "100", "--json", campos)
                    if autor(i) == login],
    }


def autor(item):
    return (item.get("author") or {}).get("login")


def depois_da_marca(issue, login):
    """Textos do login depois do último comentário do script — a resposta nova."""
    textos = []
    for c in issue.get("comments") or []:
        if autor(c) != login:
            continue
        if MARCA in (c.get("body") or ""):
            textos = []
        else:
            textos.append(c.get("body") or "")
    return textos


def script_ja_comentou(issue, login):
    return any(autor(c) == login and MARCA in (c.get("body") or "")
               for c in issue.get("comments") or [])


# ── quem escreveu e quem editou ───────────────────────────────────────────────
#
# Quem tem escrita no repositório pode editar o corpo ou o comentário de outra
# pessoa, e o autor continua o mesmo. Por isso, antes de virar prompt, o texto
# passa por uma conferência de edição (GraphQL: `editor` e `userContentEdits`):
# editado por qualquer conta que não a DONA — ou por conta apagada — é recusado.

CONSULTA_EDICOES = """
query($owner: String!, $name: String!, $numero: Int!) {
  repository(owner: $owner, name: $name) {
    issue(number: $numero) {
      author { login } body editor { login }
      userContentEdits(first: 100) { nodes { editor { login } } }
      comments(first: 100) {
        nodes {
          author { login } body editor { login }
          userContentEdits(first: 100) { nodes { editor { login } } }
        }
      }
    }
  }
}
"""


def contas_que_editaram(item):
    """Logins que editaram o item; conta apagada vira `(conta apagada)`."""
    contas = set()
    if item.get("editor") is not None:
        contas.add((item["editor"] or {}).get("login") or "(conta apagada)")
    for edicao in (item.get("userContentEdits") or {}).get("nodes") or []:
        contas.add(((edicao or {}).get("editor") or {}).get("login") or "(conta apagada)")
    return contas


def texto_conferido(cwd, trabalho):
    """(texto, None) com o texto a aplicar, lido de novo e conferido; ou
    (None, conta) quando alguma parte dele foi editada por outra conta.

    O texto que vai para a sessão sai desta mesma leitura — o que foi conferido
    é o que é aplicado."""
    numero = trabalho["issue"]["number"]
    dados = gh_json(cwd, "api", "graphql", "-F", "owner={owner}", "-F", "name={repo}",
                    "-F", f"numero={numero}", "-f", f"query={CONSULTA_EDICOES}")
    issue = (((dados.get("data") or {}).get("repository") or {}).get("issue")) or {}
    if not issue:
        raise Parar(f"issue #{numero} não veio na consulta de edições")
    comentarios = [
        {**c, "author": c.get("author") or {}}
        for c in (issue.get("comments") or {}).get("nodes") or []
    ]
    usados = []
    for c in comentarios:
        if autor(c) != DONA:
            continue
        if MARCA in (c.get("body") or ""):
            usados = []
        else:
            usados.append(c)
    if trabalho["tipo"] == "aplicar":
        if autor(issue) != DONA:
            raise Parar(f"issue aplicar #{numero} não é de {DONA}")
        usados = [issue, *usados]
    if not usados:
        raise Parar(f"issue #{numero}: a resposta sumiu entre a listagem e a conferência")
    for item in usados:
        estranhas = contas_que_editaram(item) - {DONA}
        if estranhas:
            return None, ", ".join(sorted(estranhas))
    return "\n\n".join((item.get("body") or "").strip() for item in usados).strip(), None


def recusar_editada(cwd, trabalho, conta, log):
    numero = trabalho["issue"]["number"]
    if trabalho["tipo"] == "aplicar":
        refazer = "Abra uma issue `aplicar` nova, escrita só por você."
    else:
        refazer = "Escreva a resposta de novo, num comentário novo."
    comentar(cwd, numero,
             f"Recusado: o texto que eu ia aplicar foi editado pela conta {conta}. "
             f"Só aplico texto escrito e editado só por {DONA}. {refazer}")
    log["paradas"].append(f"issue #{numero} ({trabalho['issue']['url']}): recusada — "
                          f"editada por {conta}")


def conferir_login(cwd):
    login = gh_json(cwd, "api", "user").get("login")
    if login != DONA:
        raise Parar(f"o gh está autenticado como {login}; o rodar-fila só roda com {DONA}")
    return login


def branches_por_tarefa(branches):
    por = {}
    for b in branches:
        m = BRANCH_TAREFA.match(b)
        if m:
            por.setdefault(m.group(1), []).append(b)
    return por


def bloqueios(estado):
    """{id: motivo} das tarefas que não podem andar agora."""
    prs = {p["headRefName"]: p for p in estado["prs"]}
    motivos = {}
    for tid, nomes in branches_por_tarefa(estado["branches"]).items():
        partes = []
        for nome in nomes:
            pr = prs.get(nome.removeprefix("origin/"))
            partes.append(f"{nome} (PR #{pr['number']} aberto)" if pr else nome)
        motivos[tid] = "branch remota " + ", ".join(partes)
    for issue in estado["decisao"]:
        m = TITULO_DECISAO.match(issue["title"])
        if m:
            extra = f"parada, issue decisão #{issue['number']}"
            motivos[m.group(1)] = f"{motivos[m.group(1)]} · {extra}" if m.group(1) in motivos else extra
    return motivos


def escolher(estado, login):
    """(trabalho | None, pulos). Trabalho: dict com tipo, tarefa, issue, texto."""
    pulos = []

    for issue in estado["decisao"]:
        resposta = depois_da_marca(issue, login)
        m = TITULO_DECISAO.match(issue["title"])
        if resposta and m:
            return {"tipo": "decisao", "tarefa": m.group(1), "issue": issue,
                    "texto": "\n\n".join(resposta)}, pulos

    em_curso = {int(m.group(1)) for b in estado["branches"] if (m := BRANCH_APLICAR.match(b))}
    for issue in estado["aplicar"]:
        if issue["number"] in em_curso:
            pulos.append(f"issue aplicar #{issue['number']}: já tem branch aplicar/issue-"
                         f"{issue['number']}-… (PR esperando)")
            continue
        novas = depois_da_marca(issue, login)
        if script_ja_comentou(issue, login) and not novas:
            pulos.append(f"issue aplicar #{issue['number']}: esperando sua resposta à pergunta")
            continue
        texto = "\n\n".join([issue.get("body") or "", *novas]).strip()
        return {"tipo": "aplicar", "tarefa": None, "issue": issue, "texto": texto}, pulos

    tarefas = estado["tarefas"]
    bloqueadas = bloqueios(estado)
    for t in tarefas:
        if fila.status(t) != "a fazer":
            continue
        if t["id"] in bloqueadas:
            pulos.append(f"{t['id']}: {bloqueadas[t['id']]}")
            continue
        pendentes = []
        for dep in fila.dependencias(t):
            if dep in bloqueadas:
                pendentes.append(f"{dep} ({bloqueadas[dep]})")
                continue
            alvo = fila.por_id(tarefas, dep)
            if alvo is not None and fila.status(alvo) not in TERMINADAS:
                pendentes.append(f"{dep} (`{fila.status(alvo)}`)")
        if pendentes:
            pulos.append(f"{t['id']}: depende de {', '.join(pendentes)}")
            bloqueadas[t["id"]] = "depende de tarefa que não terminou"
            continue
        return {"tipo": "tarefa", "tarefa": t["id"], "issue": None, "texto": "",
                "modelo": fila.modelo_esforco(t)}, pulos
    return None, pulos


# ── a sessão ──────────────────────────────────────────────────────────────────


def prompt_da_sessao(trabalho):
    if trabalho["tipo"] == "tarefa":
        return f"/proxima-tarefa {trabalho['tarefa']} sem-supervisao"
    n = trabalho["issue"]["number"]
    if trabalho["tipo"] == "decisao":
        return (f"/proxima-tarefa {trabalho['tarefa']} sem-supervisao decisao=#{n}\n\n"
                f"Resposta da Thábata na issue #{n}:\n\n{trabalho['texto']}")
    # Sem o título: a conferência de edição cobre corpo e comentários, não o título,
    # que outra conta com escrita poderia renomear.
    return (f"/proxima-tarefa aplicar=#{n} sem-supervisao\n\n"
            f"Prompt da Thábata na issue #{n}:\n\n{trabalho['texto']}")


def alvo_da_sessao(trabalho):
    """Prefixo da branch em que a sessão pode pedir merge (o portão confere)."""
    if trabalho["tipo"] == "aplicar":
        return f"aplicar/issue-{trabalho['issue']['number']}"
    return f"tarefa/{trabalho['tarefa']}"


def escrever_privado(arq, texto):
    """0600: a saída da sessão e o log podem ter caminho, nome de branch e erro."""
    fd = os.open(arq, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w", encoding="utf-8") as f:
        f.write(texto)


def rodar_sessao(cwd, trabalho, pasta, resultados, numero):
    # O arquivo de resultado fica fora do `.git/` (a sessão pode não ter permissão
    # de escrever lá) — numa pasta temporária só deste rodar-fila.
    arq = resultados / f"resultado-{numero}.json"
    arq.unlink(missing_ok=True)
    args = ["claude", "-p", prompt_da_sessao(trabalho),
            "--permission-mode", "auto", "--output-format", "json"]
    if trabalho.get("modelo"):
        modelo, esforco = trabalho["modelo"]
        args += ["--model", modelo, "--effort", esforco]
    env = {**os.environ, "RODAR_FILA_RESULTADO": str(arq),
           "RODAR_FILA_ALVO": alvo_da_sessao(trabalho)}
    try:
        r = subprocess.run(
            args, cwd=cwd, capture_output=True, text=True, timeout=PRAZO_SESSAO,
            stdin=subprocess.DEVNULL, env=env,
        )
        escrever_privado(pasta / f"sessao-{numero}.json", r.stdout + r.stderr)
    except subprocess.TimeoutExpired as erro:
        raise Parar(f"sessão {numero} passou de {PRAZO_SESSAO} s") from erro
    except OSError as erro:
        raise Parar(f"não consegui abrir o claude: {erro}") from erro
    if not arq.exists():
        raise Parar(f"sessão {numero} terminou sem arquivo de resultado "
                    f"(saída em {pasta}/sessao-{numero}.json)")
    try:
        resultado = json.loads(arq.read_text(encoding="utf-8"))
    except json.JSONDecodeError as erro:
        raise Parar(f"sessão {numero}: arquivo de resultado não é JSON") from erro
    if resultado.get("resultado") not in RESULTADOS:
        raise Parar(f"sessão {numero}: resultado desconhecido {resultado.get('resultado')!r}")
    return resultado


def arvore_limpa(cwd):
    sujos = rodar(["git", "status", "--porcelain"], cwd).strip()
    if sujos:
        raise Parar(f"árvore suja antes da sessão — confira à mão:\n{sujos}")


def estado_do_ci(cwd, pr):
    """'verde', 'vermelho' ou 'pendente', esperando o CI terminar."""
    try:
        r = subprocess.run(
            ["gh", "pr", "checks", pr, "--watch", "--interval", INTERVALO_CI],
            cwd=cwd, capture_output=True, text=True, timeout=PRAZO_CI,
            stdin=subprocess.DEVNULL,
        )
    except subprocess.TimeoutExpired:
        return "pendente"
    return {0: "verde", 8: "pendente"}.get(r.returncode, "vermelho")


# ── issues ────────────────────────────────────────────────────────────────────


def comentar(cwd, numero, texto):
    rodar(["gh", "issue", "comment", str(numero), "--body", f"{MARCA}\n{texto}"], cwd)


def fechar(cwd, numero):
    rodar(["gh", "issue", "close", str(numero)], cwd)


def corpo_da_pergunta(tid, pergunta):
    opcoes = "\n".join(f"{i}. {o}" for i, o in enumerate(pergunta["opcoes"], 1))
    return (
        f"{MARCA}\n**{tid}** parou esperando decisão (rodar-fila, "
        f"{datetime.date.today():%d/%m/%Y}).\n\n{pergunta.get('contexto', '').strip()}\n\n"
        f"**Opções**\n{opcoes}\n\n"
        f"**Recomendação:** {pergunta.get('recomendacao', '—')}\n\n"
        "Responda com um comentário — o número da opção ou o texto da decisão. "
        "O rodar-fila aplica na próxima rodada."
    )


def validar_pergunta(resultado):
    p = resultado.get("pergunta") or {}
    if not p.get("titulo") or not p.get("opcoes"):
        raise Parar("resultado `parado` sem pergunta (titulo e opcoes)")
    return p


def abrir_decisao(cwd, tid, pergunta):
    return rodar(["gh", "issue", "create", "--title", f"{tid} · {pergunta['titulo']}",
                  "--label", "decisão", "--body", corpo_da_pergunta(tid, pergunta)],
                 cwd).strip()


def colacao(nome):
    """Como o GitHub compara nome de label para dizer que ela já existe: sem acento e
    sem maiúscula — `decisao` e `Decisão` colidem com `decisão`."""
    sem_acento = "".join(c for c in unicodedata.normalize("NFKD", nome)
                         if not unicodedata.combining(c))
    return sem_acento.casefold()


def garantir_rotulos(cwd):
    """Lista as labels do repositório e cria só as que faltam — sem `--force`, que
    sobrescreveria cor e descrição de uma label que a Thábata já criou.

    O nome tem de ser EXATO: o script filtra e cria issue por ele. Uma label que só
    difere no acento ou na maiúscula faz o GitHub recusar a criação (já existe) e
    não serve para o filtro — para com a mensagem do que renomear. Foi a primeira
    rodada real, 19/11: existia `decisao`, e `gh label create decisão --force`
    terminou em 404 no PATCH pelo nome exato."""
    existentes = [r.get("name") or "" for r in
                  gh_json(cwd, "label", "list", "--limit", "500", "--json", "name")]
    for nome, (cor, descricao) in ROTULOS.items():
        if nome in existentes:
            continue
        parecida = next((x for x in existentes if colacao(x) == colacao(nome)), None)
        if parecida is not None:
            raise Parar(
                f"a label {nome!r} não existe, mas existe {parecida!r}, que o GitHub trata "
                f"como a mesma (ignora acento e maiúscula) — renomeie {parecida!r} para "
                f"{nome!r} no GitHub (Issues → Labels) e rode de novo"
            )
        try:
            rodar(["gh", "label", "create", nome, "--color", cor,
                   "--description", descricao], cwd)
        except Parar as erro:
            raise Parar(f"não consegui criar a label {nome!r}: {erro}") from erro


# ── o laço ────────────────────────────────────────────────────────────────────


def tratar(cwd, trabalho, resultado, log):
    """Aplica o resultado de uma sessão.

    Devolve `{"pr": url | None, "merge": bool}` — o PR que ainda espera merge
    (o laço confere o CI dele) e se houve merge nesta sessão."""
    issue = trabalho["issue"]
    tipo = resultado["resultado"]

    if tipo == "ambigua":
        if issue is None:
            raise Parar("resultado `ambigua` numa sessão sem issue")
        pergunta = (resultado.get("pergunta") or {}).get("titulo")
        if not pergunta:
            raise Parar("resultado `ambigua` sem pergunta.titulo")
        comentar(cwd, issue["number"], pergunta)
        log["paradas"].append(f"issue #{issue['number']} ({issue['url']}): {pergunta}")
        return {"pr": None, "merge": False}

    if trabalho["tipo"] == "decisao":
        commit = resultado.get("commit_decisao")
        if not commit:
            raise Parar(f"sessão da decisão #{issue['number']} sem commit_decisao")
        comentar(cwd, issue["number"], f"aplicado em {commit}")
        fechar(cwd, issue["number"])

    if trabalho["tipo"] == "aplicar":
        if not resultado.get("pr"):
            raise Parar(f"sessão da issue aplicar #{issue['number']} sem PR")
        comentar(cwd, issue["number"], f"PR: {resultado['pr']}")
        fechar(cwd, issue["number"])

    rotulo = trabalho["tarefa"] or f"issue aplicar #{issue['number']}"
    if tipo == "parado":
        pergunta = validar_pergunta(resultado)
        if trabalho["tarefa"] is None:
            raise Parar("resultado `parado` numa issue aplicar — devia ser `ambigua`")
        url = abrir_decisao(cwd, trabalho["tarefa"], pergunta)
        log["paradas"].append(f"{rotulo}: {pergunta['titulo']} — {url}")
        return {"pr": None, "merge": False}
    if not resultado.get("pr"):
        raise Parar(f"{rotulo}: resultado `{tipo}` sem PR")
    if resultado.get("merge_feito"):
        log["feitas"].append(f"{rotulo}: {resultado['pr']}")
        return {"pr": None, "merge": True}
    return {"pr": resultado["pr"], "merge": False}


def escrever_log(log, pasta, prs_abertos):
    linhas = [f"# rodar-fila — {log['inicio']}", ""]
    linhas += ["## Feitas (merge na main)", *(f"- {x}" for x in log["feitas"] or ["nenhuma"]), ""]
    linhas += ["## Paradas com a pergunta",
               *(f"- {x}" for x in log["paradas"] or ["nenhuma"]), ""]
    esperando = [f"#{p['number']} {p['headRefName']} — {p['url']}"
                 + (f" · CI {log['ci'][p['url']]}" if p["url"] in log["ci"] else "")
                 for p in prs_abertos]
    linhas += ["## PRs esperando merge", *(f"- {x}" for x in esperando or ["nenhum"]), ""]
    linhas += ["## Puladas na última escolha", *(f"- {x}" for x in log["pulos"] or ["nenhuma"]),
               "", f"**Parou:** {log['motivo']}", ""]
    texto = "\n".join(linhas)
    arq = pasta / f"{log['inicio'].replace(':', '')}.md"
    escrever_privado(arq, texto)
    return texto, arq


def laco(cwd, limite, pasta, resultados, log):
    login = conferir_login(cwd)
    garantir_rotulos(cwd)
    vermelhos = 0
    numero = recusas = 0
    while numero < limite:
        estado = ler_estado(cwd, login)
        trabalho, log["pulos"] = escolher(estado, login)
        for pulo in log["pulos"]:
            print(f"pulada — {pulo}", flush=True)
        if trabalho is None:
            log["motivo"] = "sem tarefa independente nem issue para aplicar"
            return
        if trabalho["issue"] is not None:
            texto, conta = texto_conferido(cwd, trabalho)
            if conta:
                # O comentário leva a marca: a issue sai da fila até haver texto novo.
                recusas += 1
                if recusas > MAX_RECUSAS:
                    raise Parar(f"mais de {MAX_RECUSAS} issues recusadas numa rodada")
                recusar_editada(cwd, trabalho, conta, log)
                print(f"recusada — issue #{trabalho['issue']['number']}: editada por {conta}",
                      flush=True)
                continue
            trabalho["texto"] = texto
        arvore_limpa(cwd)
        numero += 1
        alvo = trabalho["tarefa"] or f"issue aplicar #{trabalho['issue']['number']}"
        print(f"sessão {numero}/{limite}: {trabalho['tipo']} {alvo}", flush=True)
        resultado = rodar_sessao(cwd, trabalho, pasta, resultados, numero)
        saida = tratar(cwd, trabalho, resultado, log)
        if saida["merge"]:
            vermelhos = 0  # o portão só libera merge com CI verde
        pr = saida["pr"]
        if pr is None:
            continue
        ci = estado_do_ci(cwd, pr)
        log["ci"][pr] = ci
        vermelhos = vermelhos + 1 if ci == "vermelho" else 0
        if vermelhos >= CI_VERMELHO_PARA:
            log["motivo"] = f"CI vermelho {CI_VERMELHO_PARA} vezes seguidas (último: {pr})"
            return
    log["motivo"] = f"limite de {limite} sessões"


def seco(cwd):
    login = conferir_login(cwd)
    trabalho, pulos = escolher(ler_estado(cwd, login), login)
    for pulo in pulos:
        print(f"pulada — {pulo}")
    if trabalho is None:
        print("nada a fazer: sem tarefa independente nem issue para aplicar")
        return
    if trabalho["issue"] is not None:
        _, conta = texto_conferido(cwd, trabalho)
        if conta:
            print(f"recusaria — issue #{trabalho['issue']['number']}: editada por {conta}")
            return
    print(f"faria: {prompt_da_sessao(trabalho).splitlines()[0]}")


def travar(pasta_git):
    fd = os.open(pasta_git / "rodar-fila.lock", os.O_CREAT | os.O_RDWR, 0o600)
    try:
        fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except BlockingIOError:
        os.close(fd)
        return None
    return fd


def main(argv=None):
    p = argparse.ArgumentParser(description="Roda a docs/fila.md sem supervisão (T-061).")
    p.add_argument("-n", type=int, default=5, help="máximo de sessões (padrão 5)")
    p.add_argument("--seco", action="store_true", help="só diz o que faria, sem sessão")
    args = p.parse_args(argv)
    if args.n < 1:
        p.error("-n precisa ser 1 ou mais")

    cwd = os.getcwd()
    pasta_git = Path(rodar(["git", "rev-parse", "--absolute-git-dir"], cwd).strip())
    trava = travar(pasta_git)
    if trava is None:
        print("rodar-fila: já há uma instância rodando neste repositório — "
              "uma tarefa por vez, nunca duas sessões.", file=sys.stderr)
        return 3
    try:
        if args.seco:
            seco(cwd)
            return 0
        pasta = pasta_git / "rodar-fila"
        pasta.mkdir(mode=0o700, exist_ok=True)
        log = {"inicio": datetime.datetime.now().strftime("%Y-%m-%d-%H:%M"),
               "feitas": [], "paradas": [], "pulos": [], "ci": {}, "motivo": ""}
        codigo = 0
        try:
            with tempfile.TemporaryDirectory(prefix="rodar-fila-") as resultados:
                laco(cwd, args.n, pasta, Path(resultados), log)
        except Parar as erro:
            log["motivo"] = f"erro — {erro}"
            codigo = 1
        try:
            prs = gh_json(cwd, "pr", "list", "--state", "open", "--limit", "100",
                          "--json", "number,headRefName,url")
        except Parar as erro:
            prs = []
            log["motivo"] += f" · não consegui listar os PRs: {erro}"
        texto, arq = escrever_log(log, pasta, prs)
        print(texto)
        print(f"log: {arq}")
        return codigo
    finally:
        os.close(trava)


if __name__ == "__main__":
    sys.exit(main())
