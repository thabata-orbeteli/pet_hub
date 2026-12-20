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
   `aplicar/issue-N-…` e abre o PR com `Closes #N` no corpo. O script comenta na
   issue no começo ("rodando") e no fim (PR, merge ou parada, com o motivo); quem
   fecha a issue é o merge, pela palavra-chave — o script confere e, se o merge
   não fechou, fecha ele. Parada de issue `aplicar` é a pergunta comentada nela
   mesma (`ambigua`), e a issue fica aberta;
3. a próxima tarefa `a fazer` da fila da `origin/main`, pulando a que tem branch
   remota (em andamento, PR aberto ou parada) e a que depende (*"depois da
   T-0xx"*) de uma tarefa que não terminou — sempre dizendo por quê. Terminou a que
   está na `docs/fila-feitas.md` (04/12/2026); id em nenhuma das listas não terminou.

A sessão nunca espera resposta: tarefa que precisa de decisão vira `parado` na
branch dela e devolve a pergunta no arquivo `RODAR_FILA_RESULTADO`; o script
abre a issue `decisão`. Sessão que termina sem esse arquivo para tudo — estado
desconhecido não segue (`architecture.md` §4.23, falha barulhenta).

Para de vez sem trabalho independente, ao atingir N sessões ou no segundo CI
vermelho seguido. Durante a rodada, uma linha curta por etapa, com a hora — da
sessão (lida do `stream-json`: arquivo editado, testes, commit, PR, CI, portão)
e do script —, vai para a tela e para o log em `.git/rodar-fila/` na mesma hora;
interrompida (Ctrl+C, SIGTERM, SIGHUP), a última linha diz isso. No fim, o mesmo
log ganha as três listas — feitas, paradas com a pergunta, PRs esperando merge.

Só vira prompt texto escrito pela conta `thabata-orbeteli` (DONA) — a resposta
da issue `decisão` e o corpo da issue `aplicar` — e só se nenhuma outra conta o
editou; editado por outra, o script recusa e comenta na issue. O `gh` tem de
estar autenticado nessa conta. Os comentários do próprio script levam a marca
`<!-- rodar-fila -->`, e é ela que separa "o script perguntou" de "a Thábata
respondeu". Os de andamento ("rodando", "PR aberto", "parada") levam outra marca,
`<!-- rodar-fila andamento -->`, e não contam nem como pergunta nem como resposta.
"""

import argparse
import datetime
import fcntl
import json
import os
import re
import signal
import subprocess
import sys
import tempfile
import threading
import time
import unicodedata
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import fila  # noqa: E402

MARCA = "<!-- rodar-fila -->"
# Comentário de andamento: informa, não pergunta — fica fora da leitura das respostas.
MARCA_ANDAMENTO = "<!-- rodar-fila andamento -->"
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

PRAZO_SESSAO = int(os.environ.get("RODAR_FILA_PRAZO_SESSAO", str(4 * 3600)))
PRAZO_CI = int(os.environ.get("RODAR_FILA_PRAZO_CI", str(45 * 60)))
INTERVALO_CI = os.environ.get("RODAR_FILA_INTERVALO_CI", "30")
PRAZO_REDE = 60
# Prazo de um comando Bash da sessão, em primeiro plano: a suíte levou 11 min em 20/11, e
# o pre-commit a roda de novo dentro do `git commit`.
PRAZO_COMANDO = int(os.environ.get("RODAR_FILA_PRAZO_COMANDO", str(40 * 60)))
# Ferramentas que fazem a sessão encerrar a vez esperando algo voltar — no `claude -p`
# ninguém volta (issue #36: a sessão parou num Monitor que nunca disparou).
SEM_SEGUNDO_PLANO = ("Monitor", "ScheduleWakeup", "CronCreate")
# Vai no system prompt (não no prompt da tarefa): o prazo do Bash é teto e padrão, mas um
# `timeout` explícito menor ainda vale — em 20/11 a sessão passou 600000 ao pytest de 11 min.
AVISO_PRIMEIRO_PLANO = (
    "Rodar-fila: esta sessão não tem segundo plano. Rode cada comando em primeiro plano e "
    "espere ele terminar antes de encerrar a vez. No Bash, não passe `timeout`: o padrão "
    "já é de {minutos} min, o bastante para a suíte e o pre-commit. Para esperar o CI, "
    "`gh pr checks <número> --watch --interval 30`. Para os testes, rode "
    "`scripts/testes-da-mudanca.sh`, não o pytest direto: ele decide, pelo diff, entre a "
    "suíte completa e as verificações de documento."
)
# Depois do merge, o GitHub fecha a issue do `Closes #N` em alguns segundos.
ESPERA_FECHAR = float(os.environ.get("RODAR_FILA_ESPERA_FECHAR", "5"))
TENTATIVAS_FECHAR = 3
CI_VERMELHO_PARA = 2
MAX_RECUSAS = 20  # trava contra laço: cada recusa comenta e tira a issue da fila


class Parar(Exception):
    """Para o laço inteiro, com o motivo no log."""


class Interrompida(BaseException):
    """Sinal de fora (Ctrl+C, SIGTERM, SIGHUP). BaseException: nada a engole no caminho."""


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
    # A fila arquivada (04/12/2026). Sem ela na main, nada é dado como terminado por
    # omissão: a dependência que estaria lá fica pendente, e a tarefa é pulada.
    try:
        feitas = rodar(["git", "show", "origin/main:docs/fila-feitas.md"], cwd)
    except Parar:
        feitas = ""
    branches = [
        linha.strip()
        for linha in rodar(["git", "branch", "-r"], cwd).splitlines()
        if "->" not in linha
    ]
    campos = "number,title,body,author,createdAt,url,comments"
    return {
        "tarefas": tarefas,
        "arquivadas": fila.ids_feitos(feitas),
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
        if autor(c) != login or e_andamento(c):
            continue
        if MARCA in (c.get("body") or ""):
            textos = []
        else:
            textos.append(c.get("body") or "")
    return textos


def script_ja_comentou(issue, login):
    return any(autor(c) == login and not e_andamento(c) and MARCA in (c.get("body") or "")
               for c in issue.get("comments") or [])


def e_andamento(comentario):
    return MARCA_ANDAMENTO in (comentario.get("body") or "")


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
      author { login } body editor { login } lastEditedAt
      userContentEdits(first: 100) { totalCount nodes { editor { login } } }
      comments(first: 100) {
        totalCount
        nodes {
          author { login } body editor { login } lastEditedAt
          userContentEdits(first: 100) { totalCount nodes { editor { login } } }
        }
      }
    }
  }
}
"""


def nos_da_conexao(item, campo, numero):
    """Os `nodes` de uma conexão do GraphQL — só se vieram inteiros. Campo ausente ou
    nulo, `nodes` que não é lista ou `totalCount` diferente do que veio (mais de 100:
    a consulta não pagina) param: "ninguém editou" só vale quando o GitHub disse isso
    (21/11/2026)."""
    conexao = item.get(campo) if isinstance(item, dict) else None
    nos = conexao.get("nodes") if isinstance(conexao, dict) else None
    total = conexao.get("totalCount") if isinstance(conexao, dict) else None
    if not isinstance(nos, list) or not isinstance(total, int) or total != len(nos):
        raise Parar(f"issue #{numero}: consulta de edições sem `{campo}` completo "
                    f"(veio {total!r} no total, {len(nos) if isinstance(nos, list) else 0}"
                    " na lista)")
    if not all(isinstance(no, dict) for no in nos):
        raise Parar(f"issue #{numero}: consulta de edições com item nulo em `{campo}`")
    return nos


def contas_que_editaram(item, numero):
    """Logins que editaram o item; conta apagada vira `(conta apagada)`. Resposta sem os
    campos `editor` e `lastEditedAt`, ou sem a lista de edições inteira, para a rodada.

    `userContentEdits` nulo só passa em item que o GitHub diz nunca editado
    (`lastEditedAt` nulo e sem `editor`): a API pode devolver a conexão nula aí, e isso não
    é "ninguém editou" por omissão — é o próprio GitHub dizendo."""
    if not isinstance(item, dict) or "editor" not in item or "lastEditedAt" not in item:
        raise Parar(f"issue #{numero}: consulta de edições sem `editor` ou `lastEditedAt`")
    nunca_editado = item["lastEditedAt"] is None and item["editor"] is None
    # O campo tem de ter vindo: ausente é resposta incompleta, não "nunca editado".
    if nunca_editado and "userContentEdits" in item and item["userContentEdits"] is None:
        return set()
    contas = set()
    if item["editor"] is not None or item["lastEditedAt"] is not None:
        # Editado: o editor vem nulo quando a conta foi apagada.
        contas.add((item["editor"] or {}).get("login") or "(conta apagada)")
    for edicao in nos_da_conexao(item, "userContentEdits", numero):
        contas.add((edicao.get("editor") or {}).get("login") or "(conta apagada)")
    return contas


def texto_conferido(cwd, trabalho):
    """(texto, None) com o texto a aplicar, lido de novo e conferido; ou
    (None, conta) quando alguma parte dele foi editada por outra conta.

    O texto que vai para a sessão sai desta mesma leitura — o que foi conferido
    é o que é aplicado."""
    numero = trabalho["issue"]["number"]
    dados = gh_json(cwd, "api", "graphql", "-F", "owner={owner}", "-F", "name={repo}",
                    "-F", f"numero={numero}", "-f", f"query={CONSULTA_EDICOES}")
    if not isinstance(dados, dict) or dados.get("errors"):
        raise Parar(f"issue #{numero}: a consulta de edições voltou com erro")
    issue = (((dados.get("data") or {}).get("repository") or {}).get("issue")) or {}
    if not issue:
        raise Parar(f"issue #{numero} não veio na consulta de edições")
    # Todos os itens — mesmo os que não viram texto — passam pela conferência da resposta.
    nos = nos_da_conexao(issue, "comments", numero)
    for item in (issue, *nos):
        contas_que_editaram(item, numero)
    comentarios = [{**c, "author": c.get("author") or {}} for c in nos]
    usados = []
    for c in comentarios:
        if autor(c) != DONA or e_andamento(c):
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
        estranhas = contas_que_editaram(item, numero) - {DONA}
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

    em_curso = {}
    for b in estado["branches"]:
        if m := BRANCH_APLICAR.match(b):
            em_curso.setdefault(int(m.group(1)), []).append(b.removeprefix("origin/"))
    prs = {p["headRefName"]: p for p in estado["prs"]}
    for issue in estado["aplicar"]:
        if issue["number"] in em_curso:
            nomes = em_curso[issue["number"]]
            abertos = [prs[n] for n in nomes if n in prs]
            if abertos:
                pulos.append(f"issue aplicar #{issue['number']}: "
                             + ", ".join(f"PR #{p['number']}" for p in abertos)
                             + " esperando merge (fecha pelo `Closes`)")
            else:
                pulos.append(f"issue aplicar #{issue['number']}: branch {', '.join(nomes)} "
                             "sem PR aberto — confira à mão")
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
            falta = fila.situacao_da_dependencia(dep, tarefas, estado["arquivadas"])
            if falta is not None:
                pendentes.append(f"{dep} ({falta})")
        if pendentes:
            pulos.append(f"{t['id']}: depende de {', '.join(pendentes)}")
            bloqueadas[t["id"]] = "depende de tarefa que não terminou"
            continue
        return {"tipo": "tarefa", "tarefa": t["id"], "issue": None, "texto": ""}, pulos
    return None, pulos


# ── o modelo da sessão ──────────────────────────────────────────────────────────
#
# 20/11/2026, revisto em 21/11 (`orquestracao-e-modelos.md` §10.1): o padrão é o mais
# econômico que for seguro, decidido aqui pelas regras — nunca pela sessão. Na dúvida, o
# mais restritivo. O script nunca passa `opusplan` (no `claude -p` não há plan mode: seria
# Sonnet sem ninguém saber).
#
# | Trabalho                                              | Modelo | Esforço         | Trava |
# |-------------------------------------------------------|--------|-----------------|-------|
# | tarefa sem Tipo, ou com Tipo que não existe           | opus   | high; `xhigh`/  | não   |
# |                                                       |        | `max` se o campo|       |
# |                                                       |        | pede (04/12)    |       |
# | tarefa com Merge `manual`, ou revisor de agenda,      | opus   | idem            | se    |
# |   financeiro, notificações ou segurança               |        |                 | doc.  |
# | tarefa com `opus` no campo *Modelo / esforço* (22/11) | opus   | idem            | se    |
# |                                                       |        |                 | doc.  |
# | tarefa `auto` · Tipo `documento`                      | sonnet | medium          | sim   |
# | tarefa `auto` · Tipo `código`                         | sonnet | medium; `high`  | não   |
# |                                                       |        | se o campo pede |       |
# | issue `aplicar` sem linha `Tipo:` ou `Tipo: documento`| sonnet | medium          | sim   |
# | issue `aplicar` · `Tipo: código`                      | sonnet | medium          | não   |
# | issue `aplicar` · `Tipo:` agenda, financeiro,         | opus   | high            | não   |
# |   notificações ou segurança                           |        |                 |       |
# | issue `aplicar` · `Tipo:` que não existe, ou com      | — não roda: comenta pedindo   |
# |   texto a mais (`código — agendamento`)               |                               |
# |                                                       |   a correção (recusa)         |
# | issue `decisão`                                       | a regra da tarefa              |
#
# Na `aplicar`, a linha mais restritiva vence: área > código > documento.
# O merge manual dessas linhas Opus é o PORTÃO que garante (`.claude/hooks/portao-merge.py`
# lê Tipo e Revisores na fila da main e o Tipo da issue), não o modelo; e toda sessão Opus
# abre com RODAR_FILA_MERGE_MANUAL=1, que o portão respeita. A trava (RODAR_FILA_SO_DOCUMENTO=1) faz o
# portão não liberar sem toque PR de tarefa documento que traga código.
# Sessão em Sonnet que para ou falha não é repetida em Opus: a rodada para e registra.
#
# O campo *Modelo / esforço* só sobe, nunca desce (22/11/2026): `opus` leva a tarefa para
# Opus; `sonnet` declarado onde a regra manda Opus continua Opus. Desde 04/12 ele sobe também
# o esforço do Opus: `xhigh` ou `max` no campo valem (E2, E5, E6, `orquestracao-e-modelos.md`
# §6.2); abaixo disso, `high`. O hook de abertura de sessão (`.claude/hooks/lembrete-etapa.sh`)
# imprime o que esta função decide: a regra é uma só, interativa e sem supervisão. `opusplan` não é
# `opus` — no `claude -p` ele seria Sonnet, e é o valor comum da fila. Como toda sessão
# Opus, abre com RODAR_FILA_MERGE_MANUAL=1: `opus` no campo implica merge manual, que aqui
# só a env garante (o portão não lê o campo).

ESFORCO_SONNET = "medium"
ESFORCO_OPUS = "high"
# O campo *Modelo / esforço* só sobe o Sonnet — até `high`, nunca acima nem abaixo.
CAMPO_QUE_SOBE = {"high", "xhigh", "max"}
# ...e o Opus — até o que o campo pedir, nunca abaixo de `high` (04/12/2026).
CAMPO_QUE_SOBE_O_OPUS = {"xhigh", "max"}
# O modelo do campo que leva a tarefa para Opus (22/11/2026): o valor inteiro, sem
# diferença de maiúscula — `opusplan` não casa.
MODELO_QUE_SOBE = "opus"
# 09/12/2026 (Thábata) — até o piloto, a sessão em Opus não é mais merge manual por ser
# Opus: o merge sem toque vale para agenda, notificações e segurança com CI verde e revisor
# sem achado bloqueante; continuam manuais Merge `manual` na fila, `revisor-financeiro`,
# tarefa sem Tipo válido e issue `aplicar` com área. Cópia do `PRE_PILOTO` do portão
# (`tests/test_portao_merge.py` confere). Desligado na T-043 (19/12/2026), antes do teste
# com o Studio: toda sessão em Opus volta a ser merge manual.
PRE_PILOTO = False
REVISORES_QUE_TRAVAM_NO_PRE_PILOTO = ("revisor-financeiro",)
REVISORES_SENSIVEIS = ("revisor-de-agenda", "revisor-financeiro", "revisor-de-notificacoes",
                       "revisor-de-seguranca")
# Linha `Tipo` da issue `aplicar`: no começo da linha, depois de marcação de markdown
# (citação, negrito, item de lista, título, crase, célula de tabela), com `:`, `|` ou
# travessão — `Tipo: x`, `- Tipo: x`, `## Tipos — x`, `| Tipo | x |`. O portão tem a cópia
# (tests/test_portao_merge.py confere as duas).
TIPO_NA_LINHA = re.compile(
    r"(?im)^[\s>*_#`|+\-]*(?:\d+[.)][\s*_`]*)?tipos?[\s*_`]*[:|—–-][\s*_`|:—–-]*(.*)$")
# A marcação de markdown em volta do valor (espaço, negrito, itálico, crase, célula).
BORDA_DO_VALOR = re.compile(r"^[\s*_`|]+|[\s*_`|]+$")
AREAS = ("agenda", "financeiro", "notificacoes", "seguranca")


def valores_de_tipo(texto):
    """O valor de cada linha `Tipo` do texto, inteiro, sem a marcação de markdown em volta;
    `""` se a linha não tiver valor. Texto a mais não é ignorado (21/11/2026): `código —
    agendamento` volta assim — e não existe, então a issue para e pede a correção."""
    return [BORDA_DO_VALOR.sub("", m.group(1)) for m in TIPO_NA_LINHA.finditer(texto or "")]
TIPOS_DA_ISSUE = ("documento", "codigo", *AREAS)
TIPOS_DA_ISSUE_TEXTO = "`documento` · `código` · `agenda` · `financeiro` · `notificações` · " \
                       "`segurança`"


def _esforco_sonnet(t):
    campo = fila.modelo_esforco(t)
    return "high" if campo and campo[1] in CAMPO_QUE_SOBE else ESFORCO_SONNET


def _esforco_opus(t):
    campo = fila.modelo_esforco(t)
    return campo[1] if campo and campo[1] in CAMPO_QUE_SOBE_O_OPUS else ESFORCO_OPUS


def tipo_na_fila(t):
    """(`documento` | `codigo` | None, motivo). None: sem Tipo, ou um que não existe —
    roda em Opus, e o portão não faz merge sem toque."""
    if "Tipo" not in t["campos"]:
        return None, "sem Tipo — merge manual"
    bruto = fila.tipo(t)
    if bruto and colacao(bruto) in ("codigo", "documento"):
        return colacao(bruto), f"Tipo `{bruto}`"
    return None, f"Tipo `{bruto or 'sem crase'}` não existe — merge manual"


def tipo_na_issue(texto):
    """(classe, motivo) de uma issue `aplicar`, pelas linhas `Tipo:` do texto conferido
    (corpo e respostas da DONA). Classe: `invalido`, `area`, `codigo` ou `documento` — a
    mais restritiva vence, e sem a linha vale `documento`."""
    valores = valores_de_tipo(texto)
    if not valores:
        return "documento", "issue sem `Tipo:` — documento"
    estranho = next((v for v in valores if colacao(v) not in TIPOS_DA_ISSUE), None)
    if estranho is not None:
        return "invalido", (f"Tipo `{estranho}` não existe" if estranho
                            else "linha do Tipo sem valor")
    if area := next((v for v in valores if colacao(v) in AREAS), None):
        return "area", f"`Tipo: {area}` — merge manual"
    if any(colacao(v) == "codigo" for v in valores):
        return "codigo", "`Tipo: código`"
    return "documento", "`Tipo: documento`"


def escolher_modelo(trabalho, tarefas):
    """(modelo, esforço, documento, motivo)."""
    if trabalho["tipo"] == "aplicar":
        classe, motivo = tipo_na_issue(trabalho["texto"])
        if classe == "invalido":  # o laço recusa antes; aqui é a rede de baixo
            raise Parar(f"issue #{trabalho['issue']['number']}: {motivo}")
        if classe == "area":
            return "opus", ESFORCO_OPUS, False, motivo
        return "sonnet", ESFORCO_SONNET, classe == "documento", motivo
    t = fila.por_id(tarefas, trabalho["tarefa"])
    if t is None:  # decisão de tarefa que saiu da fila: o seguro
        return "opus", ESFORCO_OPUS, False, f"{trabalho['tarefa']} não está na fila da main"
    tipo, motivo_tipo = tipo_na_fila(t)
    if tipo is None:
        return "opus", _esforco_opus(t), False, motivo_tipo
    documento = tipo == "documento"
    if fila.merge(t) != "auto":
        return "opus", _esforco_opus(t), documento, f"Merge `manual` · {motivo_tipo}"
    sensiveis = [r for r in REVISORES_SENSIVEIS if r in t["campos"].get("Revisores", "")]
    if sensiveis:
        return "opus", _esforco_opus(t), documento, f"{', '.join(sensiveis)} · {motivo_tipo}"
    campo = fila.modelo_esforco(t)
    if campo and campo[0].lower() == MODELO_QUE_SOBE:
        return "opus", _esforco_opus(t), documento, f"`opus` no campo · {motivo_tipo}"
    if documento:
        return "sonnet", ESFORCO_SONNET, True, f"`auto` · {motivo_tipo}"
    return "sonnet", _esforco_sonnet(t), False, f"`auto` · {motivo_tipo}"


def merge_manual(trabalho, tarefas, modelo):
    """A sessão abre como merge manual (`RODAR_FILA_MERGE_MANUAL=1`)? Fora do pré-piloto,
    toda sessão em Opus. Até o piloto (09/12/2026), só o que continua manual pela regra:
    Merge `manual` na fila, `revisor-financeiro`, tarefa sem Tipo válido ou fora da fila, e
    issue `aplicar` com área no `Tipo:`. O portão confere de novo a fila da main."""
    if not PRE_PILOTO:
        return modelo == "opus"
    if trabalho["tipo"] == "aplicar":
        return tipo_na_issue(trabalho["texto"])[0] == "area"
    t = fila.por_id(tarefas, trabalho["tarefa"])
    if t is None or tipo_na_fila(t)[0] is None or fila.merge(t) != "auto":
        return True
    revisores = t["campos"].get("Revisores", "")
    return any(r in revisores for r in REVISORES_QUE_TRAVAM_NO_PRE_PILOTO)


def nota_do_modelo(log):
    """Sessão em Sonnet que parou: diz que não repete em Opus, e quando o Opus vale."""
    modelo = log.get("modelo")
    if not modelo or modelo[0] != "sonnet":
        return ""
    return (f" · rodou em {modelo[0]} · {modelo[1]} — não repete em Opus (Opus só com Merge "
            "`manual`, revisor de agenda, financeiro, notificações ou segurança, `opus` no "
            "campo Modelo / esforço, tarefa sem Tipo válido ou issue com área no `Tipo:`)")


def recusar_tipo(cwd, trabalho, motivo, log):
    """Issue `aplicar` com `Tipo:` que não existe: não roda, pede a correção. O comentário
    leva a marca — a issue sai da fila até haver resposta nova. Ele não pode ter linha
    começando por `Tipo:`: o portão lê os comentários da issue."""
    numero = trabalho["issue"]["number"]
    comentar(cwd, numero,
             f"Não apliquei: {motivo}. A linha do Tipo leva exatamente um destes valores, "
             f"sem texto a mais: {TIPOS_DA_ISSUE_TEXTO}. Corrija a linha no corpo da issue e responda aqui "
             "para eu tentar de novo — uma resposta com o valor certo não basta, porque o "
             "valor que não existe continua no corpo.")
    log["paradas"].append(f"issue #{numero} ({trabalho['issue']['url']}): recusada — "
                          f"{motivo}")


# ── a sessão ──────────────────────────────────────────────────────────────────


def prompt_da_sessao(trabalho):
    if trabalho["tipo"] == "tarefa":
        return f"/proxima-tarefa-fila {trabalho['tarefa']}"
    n = trabalho["issue"]["number"]
    if trabalho["tipo"] == "decisao":
        return (f"/proxima-tarefa-fila {trabalho['tarefa']} decisao=#{n}\n\n"
                f"Resposta da Thábata na issue #{n}:\n\n{trabalho['texto']}")
    # Sem o título: a conferência de edição cobre corpo e comentários, não o título,
    # que outra conta com escrita poderia renomear.
    return (f"/proxima-tarefa-fila aplicar=#{n}\n\n"
            f"O corpo do PR leva a linha `Closes #{n}`: a issue fecha quando o merge sai.\n\n"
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


def anexar_privado(arq, texto):
    """Acrescenta e fecha na hora: o que já foi escrito sobrevive a um kill."""
    fd = os.open(arq, os.O_WRONLY | os.O_CREAT | os.O_APPEND, 0o600)
    with os.fdopen(fd, "a", encoding="utf-8") as f:
        f.write(texto)


class Andamento:
    """Uma linha curta por etapa, com a hora: na tela e no log, no momento em que
    acontece — interrompida a rodada, a última linha do log é a última etapa."""

    def __init__(self, arq=None):
        self.arq = arq
        self.ultima = None

    def __call__(self, texto):
        linha = f"{datetime.datetime.now():%H:%M:%S} {texto}"
        self.ultima = texto
        # O log primeiro: com o terminal fechado (SIGHUP), a tela some e o print falha —
        # a linha tem de já estar no arquivo, e a falha da tela não para a rodada.
        if self.arq is not None:
            anexar_privado(self.arq, f"- {linha}\n")
        try:
            print(linha, flush=True)
        except (OSError, ValueError):
            pass


# ── o stream da sessão ────────────────────────────────────────────────────────
#
# `claude -p --output-format stream-json` escreve um evento JSON por linha: `system`
# (init), `assistant` (com os `tool_use`), `user` (com os `tool_result`) e `result`.
# Daqui sai só o que muda a etapa; o stream inteiro vai para `{início}-sessao-N.jsonl`.

EDITA = {"Edit", "Write", "MultiEdit", "NotebookEdit"}
PR_MCP = "mcp__github__create_pull_request"
MERGE_MCP = "mcp__github__merge_pull_request"
COMANDOS = (  # (tipo, padrão no comando do Bash) — o primeiro que casa
    ("testes", re.compile(r"\bpytest\b")),
    ("commit", re.compile(r"\bgit\b[^|;&\n]*\bcommit\b")),
    ("pr", re.compile(r"\bgh\s+pr\s+create\b")),
    ("ci", re.compile(r"\bgh\s+(?:pr\s+checks|run\s+watch)\b")),
)
RESUMO_PYTEST = re.compile(r"\d+ (?:passed|failed|errors?)\b.*")
# O claude devolve isto quando o comando vai para o segundo plano (passou do prazo do
# Bash, ou `run_in_background`): o comando não terminou, não é "ok".
# Âncora no começo da linha: um `git diff` deste script, na mesma saída, traz a frase
# depois de um `+` e não pode virar "foi para o segundo plano".
FOI_PARA_SEGUNDO_PLANO = re.compile(
    r"^(?:Command did not complete within its \d+s timeout and was moved to the background"
    r"|Command running in background with ID)", re.MULTILINE)
# Comando morto no prazo do Bash (sem segundo plano, o que passa do prazo morre).
PASSOU_DO_PRAZO = re.compile(r"^Command timed out after (\S+)", re.MULTILINE)
# Linha (fora do JSON) do `claude -p` quando desiste de esperar o segundo plano.
DERRUBOU_SEGUNDO_PLANO = "Background tasks still running"
FOI_PARA = {"testes": "testes foram", "commit": "commit foi", "pr": "abrir o PR foi",
            "ci": "a espera do CI foi", "merge": "o merge foi"}
NOME_DA_ETAPA = {"testes": "testes", "commit": "commit", "pr": "abrir o PR",
                 "ci": "espera do CI", "merge": "merge"}


def curto(texto, limite=100):
    linha = next((x.strip() for x in (texto or "").splitlines() if x.strip()), "")
    return linha if len(linha) <= limite else linha[: limite - 1] + "…"


def texto_do_resultado(bloco):
    conteudo = bloco.get("content")
    if isinstance(conteudo, list):
        return "\n".join(c.get("text") or "" for c in conteudo if isinstance(c, dict))
    return conteudo if isinstance(conteudo, str) else ""


class LeitorDaSessao:
    def __init__(self, etapa, cwd):
        self.etapa = etapa
        self.cwd = Path(cwd)
        self.pendentes = {}  # id do tool_use → tipo da etapa
        self.editados = set()
        self.iniciada = False
        self.segundo_plano = []  # descrições do que roda em segundo plano agora
        self.esperava = []  # o que rodava em segundo plano quando a última vez encerrou
        self.derrubou = False  # o claude desistiu de esperar e derrubou o segundo plano

    def diagnostico(self):
        """Por que a sessão pode ter saído sem resultado — vazio se o stream não diz."""
        if not self.esperava:
            return "o claude derrubou tarefas em segundo plano ao sair" if self.derrubou else ""
        texto = f"encerrou a vez esperando em segundo plano ({', '.join(self.esperava)})"
        if self.derrubou:
            texto += " e o claude derrubou o que esperava sem voltar à sessão"
        return texto

    def linha(self, texto):
        try:
            evento = json.loads(texto)
        except json.JSONDecodeError:
            # stderr do claude ou linha partida: fica só no .jsonl — menos a desistência
            # do segundo plano, que explica uma sessão sem resultado.
            if DERRUBOU_SEGUNDO_PLANO in texto:
                self.derrubou = True
                self.etapa(f"o claude derrubou o segundo plano: {curto(texto)}")
            return
        if not isinstance(evento, dict):
            return
        tipo = evento.get("type")
        if tipo == "system" and evento.get("subtype") == "init":
            # O `claude -p` emite outro init no mesmo processo quando abre outra vez da
            # sessão (em 20/11, ao terminar uma tarefa em segundo plano): não é sessão nova.
            if self.iniciada:
                self.etapa("sessão retomada — outra vez no mesmo processo")
            else:
                self.iniciada = True
                self.etapa(f"sessão iniciada ({evento.get('model') or '?'})")
            ferramentas = evento.get("tools")
            ativas = [f for f in SEM_SEGUNDO_PLANO
                      if isinstance(ferramentas, list) and f in ferramentas]
            if ativas:
                self.etapa(f"aviso: {', '.join(ativas)} ativo na sessão — devia estar negado")
        elif tipo == "system" and evento.get("subtype") == "background_tasks_changed":
            tarefas = evento.get("tasks")
            self.segundo_plano = [
                str(t.get("description") or t.get("task_id") or "?")
                for t in (tarefas if isinstance(tarefas, list) else [])
                if isinstance(t, dict)
            ]
        elif tipo in ("assistant", "user"):
            for bloco in (evento.get("message") or {}).get("content") or []:
                if not isinstance(bloco, dict):
                    continue
                if bloco.get("type") == "tool_use":
                    self.uso(bloco)
                elif bloco.get("type") == "tool_result":
                    self.resultado(bloco)
        elif tipo == "result":
            # `result` fecha uma VEZ da sessão, não a tarefa: "success" quer dizer que a
            # vez acabou sem erro de API. Com algo em segundo plano, o claude -p segue vivo.
            duracao = evento.get("duration_ms")
            minutos = duracao / 60000 if isinstance(duracao, (int, float)) else 0
            resumo = (f"({evento.get('subtype') or '?'}, {evento.get('num_turns') or 0} "
                      f"turnos, {minutos:.1f} min)")
            self.esperava = list(self.segundo_plano)
            if self.esperava:
                self.etapa(f"sessão encerrou a vez {resumo} — esperando em segundo plano: "
                           f"{curto(', '.join(self.esperava))}")
            else:
                self.etapa(f"sessão terminou {resumo}")

    def uso(self, bloco):
        nome, entrada = bloco.get("name"), bloco.get("input")
        if not isinstance(entrada, dict):
            entrada = {}
        if nome in EDITA:
            caminho = str(entrada.get("file_path") or entrada.get("notebook_path") or "?")
            try:
                caminho = str(Path(caminho).relative_to(self.cwd))
            except ValueError:
                pass
            if caminho not in self.editados:
                self.editados.add(caminho)
                self.etapa(f"arquivo editado: {caminho}")
            return
        if nome == "Bash":
            comando = str(entrada.get("command") or "")
            tipo = next((t for t, padrao in COMANDOS if padrao.search(comando)), None)
        elif nome == PR_MCP:
            tipo = "pr"
        elif nome == MERGE_MCP:
            tipo = "merge"
            self.etapa(f"merge pedido ao portão (PR #{entrada.get('pullNumber', '?')})")
        else:
            tipo = None
        if tipo == "testes":
            self.etapa("testes rodando")
        if tipo:
            self.pendentes[bloco.get("id")] = tipo

    def resultado(self, bloco):
        tipo = self.pendentes.pop(bloco.get("tool_use_id"), None)
        if tipo is None:
            return
        ok = not bloco.get("is_error")
        texto = texto_do_resultado(bloco)
        if ok and FOI_PARA_SEGUNDO_PLANO.search(texto):
            self.etapa(f"{FOI_PARA[tipo]} para o segundo plano — sem resultado ainda")
            return
        if not ok and (prazo := PASSOU_DO_PRAZO.search(texto)):
            self.etapa(f"{NOME_DA_ETAPA[tipo]}: passou do prazo do Bash ({prazo.group(1)}) "
                       "e foi interrompido — sem resultado")
            return
        if tipo == "testes":
            resumo = [m.group(0).strip(" =") for x in texto.splitlines()
                      if (m := RESUMO_PYTEST.search(x))]
            detalhe = f" — {curto(resumo[-1])}" if resumo else ""
            # `pytest | tail` sai com 0 mesmo vermelho: o resumo do pytest também decide.
            vermelho = not ok or (resumo and re.search(r"\b\d+ (?:failed|errors?)\b", resumo[-1]))
            self.etapa(f"testes falharam{detalhe}" if vermelho else f"testes ok{detalhe}")
        elif tipo == "commit":
            m = re.search(r"\[[^\]\s]+ ([0-9a-f]{7,40})\]", texto)
            if ok:
                self.etapa(f"commit {m.group(1)}" if m else "commit")
            else:
                self.etapa(f"commit falhou: {curto(texto)}")
        elif tipo == "pr":
            m = re.search(r"/pull/(\d+)", texto)
            if ok:
                self.etapa(f"PR aberto: #{m.group(1)}" if m else "PR aberto")
            else:
                self.etapa(f"abrir o PR falhou: {curto(texto)}")
        elif tipo == "ci":
            self.etapa("CI verde" if ok else f"CI não verde: {curto(texto)}")
        elif tipo == "merge":
            self.etapa("portão liberou — merge feito" if ok
                       else f"portão não liberou: {curto(texto)}")


FOLGA_FIM = 5  # s entre o fim do claude e a derrubada do que ele deixou rodando


def encerrar(proc):
    """Derruba o grupo de processos da sessão: o claude e o que ele abriu. Sempre o
    grupo, mesmo com o claude já morto — um filho que ignora SIGTERM leva o SIGKILL."""
    for sinal in (signal.SIGTERM, signal.SIGKILL):
        try:
            os.killpg(proc.pid, sinal)
        except (ProcessLookupError, PermissionError):
            return  # grupo vazio
        try:
            proc.wait(timeout=10)
        except subprocess.TimeoutExpired:
            pass


def rodar_sessao(cwd, trabalho, bruto, resultados, numero, etapa):
    # O arquivo de resultado fica fora do `.git/` (a sessão pode não ter permissão
    # de escrever lá) — numa pasta temporária só deste rodar-fila.
    arq = resultados / f"resultado-{numero}.json"
    arq.unlink(missing_ok=True)
    # Sem segundo plano: no `claude -p`, a sessão que encerra a vez esperando um comando
    # em segundo plano depende de ele voltar — e, se não volta, o claude espera 10 min e
    # sai sem o arquivo de resultado (issue #36). Tudo em primeiro plano, com um prazo de
    # comando que cabe a suíte.
    args = ["claude", "-p", prompt_da_sessao(trabalho), "--permission-mode", "auto",
            "--output-format", "stream-json", "--verbose",
            "--disallowedTools", ",".join(SEM_SEGUNDO_PLANO),
            "--append-system-prompt", AVISO_PRIMEIRO_PLANO.format(minutos=PRAZO_COMANDO // 60)]
    modelo, esforco = trabalho["modelo"]
    args += ["--model", modelo, "--effort", esforco]
    prazo_ms = str(PRAZO_COMANDO * 1000)
    env = {**os.environ, "RODAR_FILA_RESULTADO": str(arq),
           "RODAR_FILA_ALVO": alvo_da_sessao(trabalho),
           "CLAUDE_CODE_DISABLE_BACKGROUND_TASKS": "1",
           "BASH_DEFAULT_TIMEOUT_MS": prazo_ms, "BASH_MAX_TIMEOUT_MS": prazo_ms}
    # Tarefa declarada documento: o portão não libera sem toque PR que traga código.
    env.pop("RODAR_FILA_SO_DOCUMENTO", None)
    if trabalho.get("documento"):
        env["RODAR_FILA_SO_DOCUMENTO"] = "1"
    # Merge manual decidido no começo da sessão (`merge_manual`): o portão pergunta, mesmo
    # que o texto da issue ou a fila mudem durante a sessão. Fora do pré-piloto, toda sessão
    # em Opus é manual (tabela de `escolher_modelo`).
    env.pop("RODAR_FILA_MERGE_MANUAL", None)
    if trabalho.get("merge_manual", modelo == "opus"):
        env["RODAR_FILA_MERGE_MANUAL"] = "1"
    escrever_privado(bruto, "")
    leitor = LeitorDaSessao(etapa, cwd)
    try:
        # Grupo de processos próprio: o script derruba a sessão inteira (e os comandos
        # que ela abriu) no prazo ou quando é interrompido — nada fica órfão.
        proc = subprocess.Popen(
            args, cwd=cwd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
            stdin=subprocess.DEVNULL, env=env, text=True, encoding="utf-8",
            errors="replace", start_new_session=True,
        )
    except OSError as erro:
        raise Parar(f"não consegui abrir o claude: {erro}") from erro
    relogio = None
    try:
        estourou = threading.Event()

        def estourar():
            if proc.poll() is None:  # já terminou sozinho: não é estouro
                estourou.set()
                encerrar(proc)

        def vigiar():
            # Um filho deixado em background (`runserver &`) herda o stdout e seguraria
            # a leitura até o prazo: terminado o claude, o grupo cai depois da folga.
            proc.wait()
            time.sleep(FOLGA_FIM)
            encerrar(proc)

        relogio = threading.Timer(PRAZO_SESSAO, estourar)
        relogio.daemon = True
        relogio.start()
        threading.Thread(target=vigiar, daemon=True).start()
        estranhas = 0
        for linha in proc.stdout:
            anexar_privado(bruto, linha)
            try:
                leitor.linha(linha)
            except Exception as erro:  # só exibição: não derruba a sessão no meio
                estranhas += 1
                if estranhas == 1:
                    etapa(f"aviso: evento do stream não lido ({type(erro).__name__}) — "
                          f"fica no {bruto.name}")
        proc.wait()
    finally:
        if relogio is not None:
            relogio.cancel()
        encerrar(proc)
        proc.stdout.close()
    if estourou.is_set():
        raise Parar(f"sessão {numero} passou de {PRAZO_SESSAO} s")
    if not arq.exists():
        porque = leitor.diagnostico()
        raise Parar(f"sessão {numero} terminou sem arquivo de resultado"
                    + (f" — {porque}" if porque else "") + f" (saída em {bruto})")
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


def comentar(cwd, numero, texto, marca=MARCA):
    rodar(["gh", "issue", "comment", str(numero), "--body", f"{marca}\n{texto}"], cwd)


def informar(cwd, numero, texto):
    """Comentário de andamento: não pergunta nada e não zera a leitura das respostas."""
    comentar(cwd, numero, texto, marca=MARCA_ANDAMENTO)


def fechar(cwd, numero):
    rodar(["gh", "issue", "close", str(numero)], cwd)


# ── `Closes #N` — a issue `aplicar` fecha no merge, automático ou manual ─────────

def fecha_a_issue(corpo, numero):
    """Palavra-chave do GitHub que fecha a issue no merge (`Refs` não fecha)."""
    return re.search(rf"(?i)\b(?:close[sd]?|fix(?:e[sd])?|resolve[sd]?):?\s+#{numero}\b",
                     corpo or "") is not None


def garantir_closes(cwd, pr, numero, etapa):
    """PR que ainda espera merge: põe `Closes #N` no fim do corpo, se a sessão não pôs.
    Devolve True se precisou acrescentar."""
    try:
        corpo = gh_json(cwd, "pr", "view", pr, "--json", "body").get("body") or ""
        if fecha_a_issue(corpo, numero):
            return False
        rodar(["gh", "pr", "edit", pr, "--body", f"{corpo.rstrip()}\n\nCloses #{numero}\n"],
              cwd)
    except Parar as erro:
        # Não para a rodada: o PR existe e o CI ainda vale conferir. O comentário de fim
        # na issue diz que ela não vai fechar sozinha.
        etapa(f"não consegui pôr Closes #{numero} no PR: {erro}")
        return None
    etapa(f"Closes #{numero} acrescentado ao corpo do PR")
    return True


def conferir_mergeado(cwd, pr):
    """`merge_feito` é o que a sessão diz; antes de fechar a issue, o GitHub confirma."""
    estado = (gh_json(cwd, "pr", "view", pr, "--json", "state").get("state") or "").upper()
    if estado != "MERGED":
        raise Parar(f"a sessão disse merge feito, mas o PR {pr} não está mergeado "
                    f"({estado or 'sem estado'})")


def garantir_fechada(cwd, numero, pr, etapa):
    """Depois do merge, a issue tem de estar fechada. O GitHub fecha pelo `Closes #N`
    em segundos; se não fechou (corpo sem a palavra-chave), o script fecha e diz por
    quê — merge feito com a issue aberta seria falha silenciosa (§4.23)."""
    for tentativa in range(TENTATIVAS_FECHAR):
        estado = gh_json(cwd, "issue", "view", str(numero), "--json", "state")
        if (estado.get("state") or "").upper() == "CLOSED":
            etapa(f"issue #{numero} fechada pelo merge")
            return
        if tentativa + 1 < TENTATIVAS_FECHAR:
            time.sleep(ESPERA_FECHAR)
    informar(cwd, numero, f"O merge de {pr} não fechou esta issue (o corpo do PR não tinha "
                          f"`Closes #{numero}`). Fechada pelo rodar-fila.")
    fechar(cwd, numero)
    etapa(f"issue #{numero} não fechou pelo merge — fechada pelo script")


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


def tratar(cwd, trabalho, resultado, log, etapa):
    """Aplica o resultado de uma sessão.

    Devolve `{"pr": url | None, "merge": url | None}` — o PR que ainda espera merge
    (o laço confere o CI dele) e o PR mergeado nesta sessão."""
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
        etapa(f"parada: issue #{issue['number']} — pergunta comentada nela: {curto(pergunta)}")
        return {"pr": None, "merge": None}

    if trabalho["tipo"] == "decisao":
        commit = resultado.get("commit_decisao")
        if not commit:
            raise Parar(f"sessão da decisão #{issue['number']} sem commit_decisao")
        comentar(cwd, issue["number"], f"aplicado em {commit}")
        fechar(cwd, issue["number"])
        etapa(f"decisão #{issue['number']} aplicada em {commit} — issue fechada")

    if trabalho["tipo"] == "aplicar":
        # A parada de uma `aplicar` é a pergunta na própria issue (`ambigua`); a issue
        # nunca é fechada aqui — quem fecha é o merge, pelo `Closes #N`.
        if tipo == "parado":
            raise Parar("resultado `parado` numa issue aplicar — devia ser `ambigua` "
                        "(a pergunta vai na própria issue)")
        if not resultado.get("pr"):
            raise Parar(f"sessão da issue aplicar #{issue['number']} sem PR")

    rotulo = trabalho["tarefa"] or f"issue aplicar #{issue['number']}"
    if tipo == "parado":
        pergunta = validar_pergunta(resultado)
        url = abrir_decisao(cwd, trabalho["tarefa"], pergunta)
        log["paradas"].append(f"{rotulo}: {pergunta['titulo']} — {url}")
        etapa(f"parada: {trabalho['tarefa']} · {curto(pergunta['titulo'])} — {url}")
        return {"pr": None, "merge": None}
    if not resultado.get("pr"):
        raise Parar(f"{rotulo}: resultado `{tipo}` sem PR")
    if resultado.get("merge_feito"):
        log["feitas"].append(f"{rotulo}: {resultado['pr']}")
        etapa(f"merge feito: {resultado['pr']}")
        return {"pr": None, "merge": resultado["pr"]}
    etapa(f"PR esperando merge: {resultado['pr']}")
    return {"pr": resultado["pr"], "merge": None}


def escrever_log(log, arq, prs_abertos):
    """Acrescenta o resumo ao log da rodada, depois das linhas de andamento."""
    linhas = ["", "## Feitas (merge na main)",
              *(f"- {x}" for x in log["feitas"] or ["nenhuma"]), ""]
    linhas += ["## Paradas com a pergunta",
               *(f"- {x}" for x in log["paradas"] or ["nenhuma"]), ""]
    esperando = [f"#{p['number']} {p['headRefName']} — {p['url']}"
                 + (f" · CI {log['ci'][p['url']]}" if p["url"] in log["ci"] else "")
                 for p in prs_abertos]
    linhas += ["## PRs esperando merge", *(f"- {x}" for x in esperando or ["nenhum"]), ""]
    linhas += ["## Puladas na última escolha", *(f"- {x}" for x in log["pulos"] or ["nenhuma"]),
               "", f"**Parou:** {log['motivo']}", ""]
    texto = "\n".join(linhas)
    anexar_privado(arq, texto)
    return texto


def laco(cwd, limite, pasta, resultados, log, etapa):
    login = conferir_login(cwd)
    garantir_rotulos(cwd)
    vermelhos = 0
    numero = recusas = 0
    while numero < limite:
        estado = ler_estado(cwd, login)
        trabalho, log["pulos"] = escolher(estado, login)
        for pulo in log["pulos"]:
            etapa(f"pulada — {pulo}")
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
                etapa(f"recusada — issue #{trabalho['issue']['number']}: editada por {conta}")
                continue
            trabalho["texto"] = texto
            if trabalho["tipo"] == "aplicar":
                classe, motivo = tipo_na_issue(texto)
                if classe == "invalido":
                    recusas += 1
                    if recusas > MAX_RECUSAS:
                        raise Parar(f"mais de {MAX_RECUSAS} issues recusadas numa rodada")
                    recusar_tipo(cwd, trabalho, motivo, log)
                    etapa(f"recusada — issue #{trabalho['issue']['number']}: {motivo}")
                    continue
        arvore_limpa(cwd)
        numero += 1
        alvo = trabalho["tarefa"] or f"issue #{trabalho['issue']['number']}"
        etapa(f"sessão {numero}/{limite}: {trabalho['tipo']} {alvo}")
        modelo, esforco, documento, motivo = escolher_modelo(trabalho, estado["tarefas"])
        trabalho["modelo"], trabalho["documento"] = (modelo, esforco), documento
        trabalho["merge_manual"] = merge_manual(trabalho, estado["tarefas"], modelo)
        log["modelo"] = (modelo, esforco)  # a parada desta sessão diz em que modelo rodou
        trava = " · trava de documento no portão" if documento else ""
        etapa(f"modelo: {modelo} · {esforco} — {motivo}{trava}")
        origem = trabalho["issue"]["number"] if trabalho["tipo"] == "aplicar" else None
        if origem is not None:
            log["origem"] = origem  # antes do comentário: interrompida aqui, ainda avisa
            informar(cwd, origem, f"rodando — sessão {numero} do rodar-fila começou às "
                                  f"{datetime.datetime.now():%H:%M}, em {modelo} · {esforco} "
                                  f"({motivo}).")
        bruto = pasta / f"{log['inicio'].replace(':', '')}-sessao-{numero}.jsonl"
        resultado = rodar_sessao(cwd, trabalho, bruto, resultados, numero, etapa)
        saida = tratar(cwd, trabalho, resultado, log, etapa)
        if resultado["resultado"] in ("parado", "ambigua") and (nota := nota_do_modelo(log)):
            etapa(nota.removeprefix(" · "))  # parou em Sonnet: registra, não repete em Opus
        log["modelo"] = None  # a sessão acabou com resultado: o que vier depois é do script
        if saida["merge"]:
            vermelhos = 0  # o portão só libera merge com CI verde
            if origem is not None:
                conferir_mergeado(cwd, saida["merge"])
                informar(cwd, origem, f"merge feito: {saida['merge']}. A issue fecha pelo "
                                      f"`Closes #{origem}` do PR.")
                garantir_fechada(cwd, origem, saida["merge"], etapa)
        pr = saida["pr"]
        if pr is None:
            log["origem"] = None  # merge, ou a pergunta já comentada na issue
            continue
        acrescentado = garantir_closes(cwd, pr, origem, etapa) if origem is not None else False
        ci = estado_do_ci(cwd, pr)
        etapa(f"CI do PR: {ci}")
        log["ci"][pr] = ci
        if origem is not None:
            if acrescentado is None:
                fecha = (f"O rodar-fila não conseguiu pôr `Closes #{origem}` no PR: feche "
                         "esta issue à mão depois do merge.")
            else:
                nota = " (acrescentado pelo rodar-fila)" if acrescentado else ""
                fecha = (f"A issue fecha quando o merge sair, pelo `Closes #{origem}` do "
                         f"PR{nota}.")
            informar(cwd, origem, f"PR aberto, esperando merge: {pr} · CI {ci}. Merge "
                                  f"manual, ou o portão não liberou. {fecha}")
            log["origem"] = None
        vermelhos = vermelhos + 1 if ci == "vermelho" else 0
        if vermelhos >= CI_VERMELHO_PARA:
            log["motivo"] = f"CI vermelho {CI_VERMELHO_PARA} vezes seguidas (último: {pr})"
            return
    log["motivo"] = f"limite de {limite} sessões"


def avisar_origem(cwd, log, texto, etapa):
    """A rodada parou com uma issue `aplicar` em curso: o fim vai na issue, que fica
    aberta. Sem rede, só o log registra — o erro original não é trocado por este."""
    origem = log.get("origem")
    if origem is None:
        return
    try:
        informar(cwd, origem, f"{texto} A issue continua aberta.")
    except Parar as erro:
        etapa(f"não consegui comentar na issue #{origem}: {erro}")


def seco(cwd):
    login = conferir_login(cwd)
    estado = ler_estado(cwd, login)
    trabalho, pulos = escolher(estado, login)
    for pulo in pulos:
        print(f"pulada — {pulo}")
    if trabalho is None:
        print("nada a fazer: sem tarefa independente nem issue para aplicar")
        return
    if trabalho["issue"] is not None:
        texto, conta = texto_conferido(cwd, trabalho)
        if conta:
            print(f"recusaria — issue #{trabalho['issue']['number']}: editada por {conta}")
            return
        trabalho["texto"] = texto
        if trabalho["tipo"] == "aplicar":
            classe, motivo = tipo_na_issue(texto)
            if classe == "invalido":
                print(f"recusaria — issue #{trabalho['issue']['number']}: {motivo}")
                return
    modelo, esforco, documento, motivo = escolher_modelo(trabalho, estado["tarefas"])
    print(f"faria: {prompt_da_sessao(trabalho).splitlines()[0]}")
    trava = " · trava de documento no portão" if documento else ""
    print(f"modelo: {modelo} · {esforco} — {motivo}{trava}")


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
    p.add_argument("-n", type=int, default=4, help="máximo de sessões (padrão 4, 09/12/2026)")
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
        return rodada(cwd, args.n, pasta_git)
    finally:
        os.close(trava)


def interromper(sinal, _quadro):
    raise Interrompida(signal.Signals(sinal).name)


def rodada(cwd, limite, pasta_git):
    pasta = pasta_git / "rodar-fila"
    pasta.mkdir(mode=0o700, exist_ok=True)
    inicio = datetime.datetime.now().strftime("%Y-%m-%d-%H:%M:%S")
    arq = pasta / f"{inicio.replace(':', '')}.md"
    escrever_privado(arq, f"# rodar-fila — {inicio}\n\n## Andamento\n\n")
    etapa = Andamento(arq)
    log = {"inicio": inicio, "feitas": [], "paradas": [], "pulos": [], "ci": {},
           "motivo": "", "origem": None, "modelo": None}
    # Ctrl+C, kill e o terminal fechado viram uma linha no log, não silêncio.
    for sinal in (signal.SIGINT, signal.SIGTERM, signal.SIGHUP):
        signal.signal(sinal, interromper)
    codigo = 0
    try:
        with tempfile.TemporaryDirectory(prefix="rodar-fila-") as resultados:
            laco(cwd, limite, pasta, Path(resultados), log, etapa)
    except Parar as erro:
        nota = nota_do_modelo(log)
        log["motivo"] = f"erro — {erro}{nota}"
        codigo = 1
        etapa(f"parada: {erro}{nota}")
        avisar_origem(cwd, log, f"parada — {erro}{nota}.", etapa)
    except Exception as erro:  # bug do script: falha barulhenta, com o fim na issue
        log["motivo"] = (f"erro inesperado — {type(erro).__name__}: {erro}"
                         f"{nota_do_modelo(log)}")
        codigo = 1
        etapa(f"parada: {log['motivo']}")
        avisar_origem(cwd, log, f"parada — {log['motivo']}.", etapa)
    except Interrompida as sinal:
        ultima = etapa.ultima or "nenhuma"
        log["motivo"] = f"interrompida ({sinal}) — última etapa: {ultima}"
        codigo = 130
        etapa(f"interrompida ({sinal}) — a etapa acima é onde parou")
        # Um segundo Ctrl+C durante o aviso encerra na hora; o log já tem a linha.
        avisar_origem(cwd, log, f"interrompida ({sinal}) — última etapa: {ultima}.", etapa)
    prs = []
    if codigo != 130:
        try:
            prs = gh_json(cwd, "pr", "list", "--state", "open", "--limit", "100",
                          "--json", "number,headRefName,url")
        except Parar as erro:
            log["motivo"] += f" · não consegui listar os PRs: {erro}"
    print(escrever_log(log, arq, prs))
    print(f"log: {arq}")
    return codigo


if __name__ == "__main__":
    sys.exit(main())
