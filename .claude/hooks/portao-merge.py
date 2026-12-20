"""T-061 · portão do merge — hook PreToolUse de `mcp__github__merge_pull_request`.

orquestracao-e-modelos.md §10.5: merge sem toque só nas tarefas `auto`. Regra de
permissão não separa `auto` de `manual` (casa o nome da tool, não o PR), e um
hook que responde `allow` não vence uma regra `ask` — testado em 19/11/2026.
Por isso a tool saiu do `ask` e este hook decide:

- `allow` só quando TUDO vale: o `origin` é o repositório do GitHub do pedido;
  o PR está aberto, com base `main`, não vem de fork e foi aberto pela conta
  autenticada no `gh`; `merge_method` é `merge` (ou ausente — o padrão do
  GitHub); `expectedHeadSha` é o head conferido (o que foi checado é o que
  entra); o check `test` do CI está verde e nenhum outro está vermelho ou
  rodando; nenhum arquivo (nem o nome antigo de um arquivo movido) cai na lista
  de parada por caminho — que inclui os módulos de agenda, dinheiro, notificações
  e contas (21/11/2026); o PR não muda Tipo, Revisores, Merge nem Modelo / esforço
  (22/11/2026) de nenhuma tarefa da fila, nem cria ou tira tarefa — salvo a da própria
  branch, que sai com a linha dela na `docs/fila-feitas.md` do head (04/12/2026); e a branch é `tarefa/T-0xx-*` com Merge `auto`, Tipo `documento` ou
  `código` e sem revisor de agenda, financeiro, notificações ou segurança na fila da
  `main` **lida no GitHub** — nunca a do clone, que a sessão
  poderia mexer — ou `aplicar/issue-N-*` com a issue N aberta, rotulada
  `aplicar`, aberta pela mesma conta (T-061 item 5) e sem linha `Tipo:` de área
  (agenda, financeiro, notificações, segurança) nem de valor que não existe, no
  corpo ou em qualquer comentário (21/11/2026). Sob o `rodar-fila.sh`, a
  branch ainda tem de ser a da tarefa da sessão (`RODAR_FILA_ALVO`); tarefa
  documento — pelo Tipo que o próprio portão lê (fila da main, ou a `aplicar` sem
  linha `Tipo` / só `Tipo: documento`) ou pela `RODAR_FILA_SO_DOCUMENTO=1` — só
  libera PR em que todo arquivo é `.md` em `docs/` ou `claude/` (20/11 e 21/11/2026);
  e sessão aberta como merge
  manual (`RODAR_FILA_MERGE_MANUAL=1`, toda sessão em Opus) nunca libera (21/11/2026);
- `ask` em qualquer outro caso, com o motivo. No terminal pergunta; no
  `claude -p` vira recusa e a sessão para no PR;
- falha (rede, `gh`, JSON) → exit 2, que bloqueia. O `settings.json` registra o
  comando com `|| exit 2`: nem Python faltando cai no fluxo normal.

Autocontido de propósito: não importa nada do repositório (o `scripts/fila.py`
é editável pela sessão que este hook vigia), e o próprio arquivo está sob `ask`
de Edit/Write no `.claude/settings.json`.

O que roda é a versão da `origin/main` deste arquivo, nunca a da pasta (T-066 item 8,
21/11/2026): o comando registrado no `settings.json` faz `git show
origin/main:.claude/hooks/portao-merge.py` para um arquivo temporário e o executa com
`python3 -I`, tudo sob `timeout 30`; se o `git show` falhar, exit 2. Uma branch que
mude este arquivo só muda o portão depois do merge.

**Até o piloto** (09/12/2026, `PRE_PILOTO`): os módulos de agenda, notificações, contas,
região, fornecedor e o Admin saíam da lista de parada por caminho, e só o
`revisor-financeiro` levava ao merge manual. **Desligado na T-043 (19/12/2026)**, antes do
teste com o Studio: vale de novo a regra de 21/11.

**Na Action do merge da nuvem** (`.github/workflows/merge-nuvem.yml`, 09/12/2026): com
`PORTAO_NA_ACTION=1` e `GITHUB_ACTIONS=true`, o autor esperado do PR é o
`github-actions[bot]` (a `abrir-pr`), não a conta do `gh`, e todo commit tem de ter
assinatura verificada da conta `claude`; branch `aplicar/*` pergunta. O resto vale igual.

O que o hook não enxerga — revisores sem achado bloqueante, dinheiro, tarefa que
contradiz documento — continua regra do agente (§10.4, §10.5).
"""

import json
import os
import re
import signal
import subprocess
import sys
import unicodedata

# ⚠️ Hook que estoura o `timeout` do settings.json NÃO bloqueia: o Claude Code segue o
# fluxo normal — uma regra `allow` libera, e no modo `auto` o classificador decide
# (testado em `claude -p` em 19/11/2026, com hook dormindo além do timeout). Por isso o
# portão tem um prazo TOTAL próprio, bem abaixo dos 180 s do settings.json, e ao estourá-lo
# sai com exit 2. O prazo só pode ser encurtado por variável (os testes usam isso).
PRAZO_TOTAL_MAX = 30
PRAZO = 15  # por chamada; o total corta antes se as chamadas se somarem


def prazo_total():
    try:
        pedido = int(os.environ.get("PORTAO_PRAZO_TOTAL", PRAZO_TOTAL_MAX))
    except ValueError:
        pedido = PRAZO_TOTAL_MAX
    return max(1, min(pedido, PRAZO_TOTAL_MAX))


def _estourou(_sinal, _quadro):
    raise Falha(f"passou do prazo total de {prazo_total()} s")


BRANCH_TAREFA = re.compile(r"^tarefa/(T-\d+)(?:-|$)")
BRANCH_APLICAR = re.compile(r"^aplicar/issue-(\d+)(?:-|$)")
# A lista de parada por caminho — o ÚNICO lugar dela. Qualquer arquivo do PR (e o nome
# antigo de um arquivo movido) que case aqui leva a `ask`, qualquer que seja o Tipo.
PARADA_SEMPRE = (
    # §10.4 item 1 (migration), 3 (dependência) e 4 (settings.py, .claude/, .githooks/,
    # .github/, render.yaml) — mais o que muda as regras do próprio agente ou o que o CI
    # roda (revisão de segurança da T-061).
    re.compile(r"(^|/)settings\.py$"),
    re.compile(r"^\.claude/"),
    re.compile(r"^\.githooks/"),
    re.compile(r"^\.github/"),
    re.compile(r"^render\.yaml$"),
    re.compile(r"(^|/)migrations/"),
    re.compile(r"(^|/)requirements[^/]*\.txt$"),
    re.compile(r"(^|/)package(-lock)?\.json$"),
    re.compile(r"^scripts/"),
    re.compile(r"^claude/"),
    # Instrução do agente em qualquer pasta — `CLAUDE.md` de subpasta também é carregado, e
    # em `docs/` passaria pela trava de documento (revisão de 21/11/2026).
    re.compile(r"(^|/)CLAUDE(\.local)?\.md$"),
    # O PRD, que saiu do `CLAUDE.md` em 04/12/2026: mudar o produto pede toque, como antes.
    re.compile(r"^docs/produto\.md$"),
    re.compile(r"(^|/)AGENTS\.md$"),
    re.compile(r"^\.mcp\.json$"),
    re.compile(r"(^|/)pyproject\.toml$"),
    re.compile(r"(^|/)conftest\.py$"),
    re.compile(r"^\.python-version$"),
    # Dinheiro (§10.4 item 2) — pergunta sempre, também até o piloto (09/12/2026): o
    # financeiro, o preço e a tabela de preço e duração, e os parâmetros (taxas, retenção).
    re.compile(r"^financeiro/"),
    re.compile(r"^catalogo/services"),
    re.compile(r"^catalogo/models"),
    re.compile(r"^nucleo/parametros"),
)
# 09/12/2026 (Thábata) — **até o piloto**, os módulos abaixo saem da lista de parada: o
# ambiente só tem dados fictícios, e a revisão humana acontece no fechamento de cada etapa
# (T-047, T-049, T-051, com o `/code-review` dela). Continua perguntando: migration,
# dependência, infra e regras do agente, e dinheiro (acima). **Volta a valer antes do teste
# com o Studio (T-043): `PRE_PILOTO = False` aqui e em `scripts/rodar_fila.py`.**
# Desligado na T-043 (19/12/2026, autorizado pela Thábata): o teste com o Studio tem gente
# de verdade no ambiente de demonstração.
PRE_PILOTO = False
PARADA_SO_FORA_DO_PRE_PILOTO = (
    # 21/11/2026 — módulos sensíveis: ali o CI verde não prova o comportamento. Os apps são
    # os 9 do `config/settings.py` (INSTALLED_APPS; `architecture.md` §12.3 item 2).
    # Agenda: reserva, disponibilidade, vagas, remanejo, carrinho e checkout
    # (`agendamentos/carrinho.py`, view `confirmar`); a agenda do dia (`config/urls.py`
    # → `fornecedores.views.agenda_do_dia`) e as telas dela e do checkout. As views do
    # fornecedor por prefixo (22/11/2026): `views.py`, a pasta `views/` e `views_*.py` — a
    # tela do motorista (T-031) pode nascer fora do `views.py`.
    re.compile(r"^agendamentos/"),
    re.compile(r"^fornecedores/views"),
    re.compile(r"^templates/painel/"),
    re.compile(r"^templates/carrinho/"),
    # Financeiro / pagamento (§14). Planos não têm módulo no repositório.
    # Notificações (§15).
    re.compile(r"^notificacoes/"),
    # Autenticação, permissões e contas: `contas` (Usuario, Membro, `acesso.py`), o
    # isolamento entre empresas (`nucleo/managers.py`, §16.1), a tela de login e as rotas
    # (entrar, sair, admin, painel).
    re.compile(r"^contas/"),
    re.compile(r"^nucleo/managers\.py$"),
    re.compile(r"^templates/registration/"),
    re.compile(r"^config/urls\.py$"),
    # Complemento de 21/11/2026 (decisão da Thábata, da revisão de segurança): o preço
    # (`catalogo/services.py`), CEP → região e centroide (`regioes/`, §16.3), o cadastro e
    # as regras do fornecedor (`fornecedores/models.py`, `fornecedores/services.py`), o
    # relógio e os parâmetros de negócio (`nucleo/tempo.py`, `nucleo/parametros.py`) e
    # todo `admin.py` (o Admin é porta de escrita — §4, "as duas portas").
    # Lista revisada pela Thábata em 21/11/2026: entram o porte, o IDOSO e a tabela de preço
    # e duração (`pets/models.py`, `pets/services.py`, `catalogo/models.py`, §4.7) e
    # `nucleo/services.py`.
    # 22/11/2026: todos por prefixo, como as views do fornecedor — o módulo que vira pasta
    # (`catalogo/services/preco.py`) ou ganha irmão (`*_x.py`) continua na lista.
    re.compile(r"^pets/models"),
    re.compile(r"^pets/services"),
    re.compile(r"^nucleo/services"),
    re.compile(r"^regioes/"),
    re.compile(r"^fornecedores/models"),
    re.compile(r"^fornecedores/services"),
    re.compile(r"^nucleo/tempo"),
    re.compile(r"(^|/)admin\.py$"),
)
# A lista inteira, de fora do pré-piloto — o nome de antes, para quem compara as listas.
PARADA_POR_CAMINHO = PARADA_SEMPRE + PARADA_SO_FORA_DO_PRE_PILOTO


def pre_piloto():
    """Até o piloto. A variável só deixa o portão MAIS restrito (os testes do modo de
    fora usam): uma sessão que a ponha não ganha nada."""
    return PRE_PILOTO and os.environ.get("PORTAO_FORA_DO_PRE_PILOTO") != "1"


def parada_por_caminho():
    return PARADA_SEMPRE if pre_piloto() else PARADA_POR_CAMINHO
# Tarefa declarada documento pelo rodar-fila (Tipo `documento`; na `aplicar`, sem
# `Tipo: código`) — RODAR_FILA_SO_DOCUMENTO=1: com código no PR é incoerência, e o merge
# sem toque não sai. Cópia da regra do scripts/so_documento.py
# (tests/test_testes_da_mudanca.py confere as duas).
DOCUMENTO = re.compile(r"^(?:docs|claude)/.+\.md$")
CHECK_OBRIGATORIO = "test"  # o job do .github/workflows/ci.yml
CHECK_OK = {"success", "skipped", "neutral"}
FILA = "docs/fila.md"
# A fila arquivada (04/12/2026): a tarefa feita sai da fila para cá, no PR dela.
FEITAS = "docs/fila-feitas.md"

# Leitura mínima da fila — a mesma regra de scripts/fila.py, copiada (ver docstring).
TAREFA = re.compile(r"^### (T-\d+) · (.+?)\s*$")
CAMPO = re.compile(r"^\|\s*\*\*(.+?)\*\*\s*\|(.*)\|\s*$")
CRASE = re.compile(r"`([^`]+)`")
# Regra 10 da T-066: estes campos decidem o modelo, a trava e o merge da rodada seguinte.
# 22/11/2026: + Modelo / esforço — `opus` no campo leva a tarefa a Opus (e merge manual).
CAMPOS_TRAVADOS = ("Tipo", "Revisores", "Merge", "Modelo / esforço")
# Tipo da tarefa na fila (scripts/fila.py TIPO_VALIDOS), sem acento e sem maiúscula.
TIPOS_DA_FILA = {"documento", "codigo"}
# Revisor de domínio sensível na tarefa = merge manual (§10.5; o rodar-fila põe em Opus).
REVISORES_SENSIVEIS = ("revisor-de-agenda", "revisor-financeiro", "revisor-de-notificacoes",
                       "revisor-de-seguranca")
# Até o piloto (09/12/2026), só o de dinheiro leva ao merge manual.
REVISORES_QUE_TRAVAM_NO_PRE_PILOTO = ("revisor-financeiro",)


def revisores_que_travam():
    return REVISORES_QUE_TRAVAM_NO_PRE_PILOTO if pre_piloto() else REVISORES_SENSIVEIS
# Linha `Tipo` da issue `aplicar` — cópia do TIPO_NA_LINHA / valores_de_tipo de
# scripts/rodar_fila.py (tests/test_portao_merge.py confere as duas).
TIPO_NA_LINHA = re.compile(
    r"(?im)^[\s>*_#`|+\-]*(?:\d+[.)][\s*_`]*)?tipos?[\s*_`]*[:|—–-][\s*_`|:—–-]*(.*)$")
BORDA_DO_VALOR = re.compile(r"^[\s*_`|]+|[\s*_`|]+$")
AREAS = {"agenda", "financeiro", "notificacoes", "seguranca"}
# Na issue, só estes liberam sem toque; área e valor que não existe vão para o merge manual.
TIPOS_DA_ISSUE_SEM_TOQUE = {"documento", "codigo"}


class Falha(Exception):
    """Não deu para decidir — bloqueia."""


def campos_da_fila(texto):
    """{id: {campo: célula}} das tarefas depois de `## Tarefas`, fora de bloco de código;
    vale a primeira linha de cada campo."""
    saida, atual, em_tarefas, em_codigo = {}, None, False, False
    for linha in texto.splitlines():
        if linha.startswith("```"):
            em_codigo = not em_codigo
            continue
        if em_codigo:
            continue
        if linha.startswith("## "):
            em_tarefas, atual = linha.strip() == "## Tarefas", None
            continue
        if not em_tarefas:
            continue
        m = TAREFA.match(linha)
        if m:
            # Id repetido: vale o primeiro bloco, como no `fila.por_id` — o segundo é lido
            # e descartado (o `fila.py --conferir` acusa a repetição).
            atual = saida.setdefault(m.group(1), {}) if m.group(1) not in saida else {}
            continue
        m = CAMPO.match(linha)
        if m and atual is not None:
            atual.setdefault(m.group(1).strip(), m.group(2).strip())
    return saida


def primeira_crase(celula):
    m = CRASE.search(celula or "")
    return m.group(1).strip() if m else None


def colacao(nome):
    """Sem acento e sem maiúscula — `Código` e `codigo` são o mesmo Tipo."""
    sem_acento = "".join(c for c in unicodedata.normalize("NFKD", nome)
                         if not unicodedata.combining(c))
    return sem_acento.casefold()


def tipo_da_tarefa(campos):
    """None com Tipo `documento` ou `código`; senão, o motivo para perguntar."""
    if "Tipo" not in campos:
        return "sem Tipo"
    valor = primeira_crase(campos["Tipo"])
    if valor is None:
        return "Tipo sem crase"
    if colacao(valor) not in TIPOS_DA_FILA:
        return f"Tipo `{valor}` não existe"
    return None


def valores_de_tipo(texto):
    """O valor de cada linha `Tipo` do texto, inteiro, sem a marcação de markdown em volta;
    `""` se a linha não tiver valor. Texto a mais (`código — agendamento`) é valor que não
    existe: pergunta (21/11/2026)."""
    return [BORDA_DO_VALOR.sub("", m.group(1)) for m in TIPO_NA_LINHA.finditer(texto or "")]


def tipos_que_perguntam(textos):
    """Valores de `Tipo` nos textos da issue que não liberam sem toque — área, valor que
    não existe ou linha sem valor. Qualquer linha conta: a mais restritiva vence."""
    return sorted({v for texto in textos for v in valores_de_tipo(texto)
                   if colacao(v) not in TIPOS_DA_ISSUE_SEM_TOQUE})


def rodar(args, cwd):
    try:
        r = subprocess.run(
            args, cwd=cwd, capture_output=True, text=True, timeout=PRAZO,
            stdin=subprocess.DEVNULL,
            env={**os.environ, "GIT_TERMINAL_PROMPT": "0", "GH_PROMPT_DISABLED": "1"},
        )
    except (OSError, subprocess.TimeoutExpired) as erro:
        raise Falha(f"{args[0]} {args[1]}: {type(erro).__name__}") from erro
    if r.returncode != 0:
        erro = (r.stderr.strip().splitlines() or ["sem mensagem"])[-1]
        raise Falha(f"{' '.join(args[:3])}: {erro}")
    return r.stdout


def gh_json(rota, cwd):
    try:
        return json.loads(rodar(["gh", "api", rota], cwd))
    except json.JSONDecodeError as erro:
        raise Falha(f"gh api {rota}: resposta não é JSON") from erro


_arquivos = {}


def arquivo_no_github(base_repo, caminho, ref, cwd):
    """Um arquivo do repositório no GitHub, na ref pedida — uma chamada por (caminho, ref)."""
    if (caminho, ref) not in _arquivos:
        _arquivos[caminho, ref] = rodar(["gh", "api", "-H", "Accept: application/vnd.github.raw",
                                         f"{base_repo}/contents/{caminho}?ref={ref}"], cwd)
    return _arquivos[caminho, ref]


def fila_no_github(base_repo, ref, cwd):
    """A `docs/fila.md` no GitHub, na ref pedida."""
    return arquivo_no_github(base_repo, FILA, ref, cwd)


def arquivada_no_head(base_repo, sha, tid, cwd):
    """A `docs/fila-feitas.md` do head tem a linha da tarefa (`- T-0xx · título · destino`,
    a regra de `scripts/fila.py` LINHA_FEITA). Não deu para ler: não está — e a tarefa que
    sumiu da fila pergunta."""
    try:
        texto = arquivo_no_github(base_repo, FEITAS, sha, cwd)
    except Falha:
        return False
    return linha_arquivada(texto, tid)


def linha_arquivada(texto, tid):
    """Cópia da LINHA_FEITA de `scripts/fila.py` para um id (tests/test_portao_merge.py
    confere as duas)."""
    padrao = (rf"(?m)^- {re.escape(tid)} · .+ · "
              r"(?:#\d+(?:, #\d+)*|descartado: \S.*?)\s*$")
    return re.search(padrao, texto) is not None


# Os filtros do `--jq` ficam em constante para o teste rodá-los no `jq` de verdade — o `gh`
# falso dos testes devolve as listas prontas.
JQ_ARQUIVOS = ".[] | .filename, (.previous_filename // empty)"
JQ_COMENTARIOS = ".[] | .body | @json"


def arquivos_do_pr(base, cwd):
    saida = rodar(["gh", "api", "--paginate", f"{base}/files", "--jq", JQ_ARQUIVOS], cwd)
    return [linha.strip() for linha in saida.splitlines() if linha.strip()]


def comentarios_da_issue(base_repo, numero, cwd):
    """Corpos de todos os comentários da issue — um JSON por linha, todas as páginas."""
    saida = rodar(["gh", "api", "--paginate", f"{base_repo}/issues/{numero}/comments",
                   "--jq", JQ_COMENTARIOS], cwd)
    # `split("\n")`, não `splitlines()`: o `@json` não escapa U+2028/U+0085, e o
    # `splitlines()` partiria o JSON de um comentário colado do Word ou do Notion.
    try:
        return [json.loads(linha) for linha in saida.split("\n") if linha.strip()]
    except json.JSONDecodeError as erro:
        raise Falha(f"comentários da issue #{numero}: resposta não é JSON") from erro


def ci_verde(base_repo, sha, cwd):
    """(True, None) com o check obrigatório verde e nenhum outro vermelho ou rodando."""
    runs = gh_json(f"{base_repo}/commits/{sha}/check-runs?per_page=100", cwd)
    lista = runs.get("check_runs")
    if not isinstance(lista, list):
        raise Falha("check-runs sem a lista check_runs")
    for run in lista:
        if run.get("status") != "completed":
            return False, f"CI ainda rodando ({run.get('name')})"
        if run.get("conclusion") not in CHECK_OK:
            return False, f"CI vermelho ({run.get('name')}: {run.get('conclusion')})"
    if not any(r.get("name") == CHECK_OBRIGATORIO and r.get("conclusion") == "success"
               for r in lista):
        return False, f"o check `{CHECK_OBRIGATORIO}` do CI não está verde (ausente ou pulado)"
    estado = gh_json(f"{base_repo}/commits/{sha}/status", cwd)
    if estado.get("total_count", 0) and estado.get("state") != "success":
        return False, f"status do commit {estado.get('state')}"
    return True, None


# A Action do merge da nuvem (.github/workflows/merge-nuvem.yml, 09/12/2026). As duas
# variáveis juntas: a `GITHUB_ACTIONS` o runner do GitHub põe; a outra, o workflow. Fora
# dali o portão segue o caminho de sempre (a conta do `gh`).
AUTOR_NA_ACTION = "github-actions[bot]"
# Quem assina os commits das sessões na nuvem (assinatura verificada pelo GitHub).
CONTA_DA_NUVEM = "claude"
MAX_COMMITS = 100  # uma página; PR maior que isso vai para o merge manual


def na_action():
    return (os.environ.get("PORTAO_NA_ACTION") == "1"
            and os.environ.get("GITHUB_ACTIONS") == "true")


def commits_fora_da_nuvem(base_repo, numero, cwd):
    """None se todo commit do PR tem assinatura verificada e autor e committer da conta
    da nuvem; senão, o motivo."""
    commits = gh_json(f"{base_repo}/pulls/{numero}/commits?per_page={MAX_COMMITS}", cwd)
    if not isinstance(commits, list) or not commits:
        raise Falha("commits do PR: resposta sem lista")
    if len(commits) >= MAX_COMMITS:
        return f"{len(commits)} commits ou mais — merge manual"
    for c in commits:
        sha = (c.get("sha") or "")[:7]
        verificacao = (c.get("commit") or {}).get("verification") or {}
        if verificacao.get("verified") is not True:
            return f"commit {sha} sem assinatura verificada"
        contas = {(c.get("author") or {}).get("login"), (c.get("committer") or {}).get("login")}
        if contas != {CONTA_DA_NUVEM}:
            return f"commit {sha} não é da conta {CONTA_DA_NUVEM} da nuvem"
    return None


def decidir(entrada, cwd):
    """('allow' | 'ask', motivo)."""
    dados = entrada.get("tool_input") or {}
    owner, repo, numero = dados.get("owner"), dados.get("repo"), dados.get("pullNumber")
    if not owner or not repo or not isinstance(numero, (int, float)):
        raise Falha("tool_input sem owner, repo ou pullNumber")
    numero = int(numero)

    origem = rodar(["git", "remote", "get-url", "origin"], cwd).strip()
    if not re.search(rf"github\.com[:/]{re.escape(owner)}/{re.escape(repo)}(\.git)?/?$",
                     origem):
        return "ask", f"{owner}/{repo} no GitHub não é o origin deste repositório"

    metodo = dados.get("merge_method") or "merge"
    if metodo != "merge":
        return "ask", f"merge_method {metodo} — o projeto só faz merge commit (§10.5)"

    base_repo = f"repos/{owner}/{repo}"
    pr = gh_json(f"{base_repo}/pulls/{numero}", cwd)
    if pr.get("state") != "open":
        return "ask", f"PR #{numero} não está aberto"
    if (pr.get("base") or {}).get("ref") != "main":
        return "ask", f"PR #{numero} não aponta para a main"
    head = pr.get("head") or {}
    branch, sha = head.get("ref") or "", head.get("sha") or ""
    if not sha:
        raise Falha("PR sem head.sha")
    if ((head.get("repo") or {}).get("full_name") or "").lower() != f"{owner}/{repo}".lower():
        return "ask", f"PR #{numero} vem de fork — a branch não é deste repositório"
    if dados.get("expectedHeadSha") != sha:
        return "ask", (
            f"passe expectedHeadSha={sha} — o merge tem de ser do commit que o CI conferiu"
        )
    if na_action():
        # Na Action do merge da nuvem (09/12/2026): o PR é o que a `abrir-pr.yml` abriu
        # (autor `github-actions[bot]`), e todo commit dele tem assinatura verificada da
        # conta das sessões na nuvem — commit feito à mão no PR, ou PR de outra origem,
        # fica para o merge manual.
        login = AUTOR_NA_ACTION
        if (pr.get("user") or {}).get("login") != login:
            return "ask", f"PR #{numero} não foi aberto pela Action abrir-pr ({login})"
        if motivo := commits_fora_da_nuvem(base_repo, numero, cwd):
            return "ask", f"PR #{numero}: {motivo}"
    else:
        # A branch e o PR têm de ser da conta autenticada no `gh` (a da Thábata, que roda
        # as sessões): PR de outra pessoa nunca entra sem toque.
        login = gh_json("user", cwd).get("login")
        if not login or (pr.get("user") or {}).get("login") != login:
            return "ask", f"PR #{numero} não foi aberto pela conta {login}"

    # Sob o rodar-fila, a sessão só pode fazer merge da branch da própria tarefa.
    alvo = os.environ.get("RODAR_FILA_ALVO")
    if alvo and not (branch.startswith(f"{alvo}-") or branch == alvo):
        return "ask", f"a sessão é de {alvo}, e o PR é da branch {branch}"
    # O rodar-fila classificou a sessão como merge manual (Opus) no começo dela: vale mesmo
    # que o texto da issue mude durante a sessão (21/11/2026).
    if os.environ.get("RODAR_FILA_MERGE_MANUAL") == "1":
        return "ask", "o rodar-fila abriu esta sessão como merge manual"

    m = BRANCH_TAREFA.match(branch)
    a = BRANCH_APLICAR.match(branch)
    if m:
        campos = campos_da_fila(fila_no_github(base_repo, "main", cwd)).get(m.group(1))
        modo = primeira_crase((campos or {}).get("Merge"))
        if modo != "auto":
            return "ask", f"{m.group(1)} é `{modo or 'sem Merge na fila da main'}` — pare no PR"
        # Sem Tipo, ou com um que não existe: a tarefa roda em Opus e nunca tem merge sem
        # toque — decidido aqui, não só pelo rodar-fila (21/11/2026).
        sem_tipo = tipo_da_tarefa(campos)
        if sem_tipo:
            return "ask", f"{m.group(1)} está {sem_tipo} na fila da main — merge manual"
        # Revisor sensível nos Revisores: merge manual mesmo com Merge `auto` (§10.5).
        revisores = [r for r in revisores_que_travam() if r in campos.get("Revisores", "")]
        if revisores:
            return "ask", (f"{m.group(1)} tem {', '.join(revisores)} na fila da main — "
                           "merge manual")
        dono = m.group(1)
        documento = colacao(primeira_crase(campos["Tipo"])) == "documento"
    elif a and na_action():
        return "ask", "branch `aplicar` não tem merge pela Action da nuvem"
    elif a:
        # O nome da branch não basta: a issue tem de existir, aberta, com o rótulo
        # `aplicar` e aberta pela mesma conta (T-061 item 5).
        issue = gh_json(f"{base_repo}/issues/{a.group(1)}", cwd)
        rotulos = {(r or {}).get("name") for r in issue.get("labels") or []}
        if (issue.get("state") != "open" or "aplicar" not in rotulos
                or (issue.get("user") or {}).get("login") != login
                or issue.get("pull_request")):
            return "ask", f"issue #{a.group(1)} não é uma issue `aplicar` aberta por {login}"
        # Área declarada (ou Tipo que não existe), no corpo ou em qualquer comentário:
        # merge manual (21/11/2026).
        textos = [issue.get("body") or "", *comentarios_da_issue(base_repo, a.group(1), cwd)]
        if estranhos := tipos_que_perguntam(textos):
            return "ask", (f"issue #{a.group(1)} declara "
                           + ", ".join(f"`Tipo: {v}`" for v in estranhos)
                           + " — área ou valor que não existe: merge manual")
        dono = f"issue aplicar #{a.group(1)}"
        # Sem linha `Tipo`, ou só `Tipo: documento`: documento (a regra do rodar-fila).
        documento = all(colacao(v) == "documento"
                        for texto in textos for v in valores_de_tipo(texto))
    else:
        return "ask", f"branch {branch} não é de tarefa nem de issue `aplicar`"

    arquivos = arquivos_do_pr(f"{base_repo}/pulls/{numero}", cwd)
    # A trava de documento liga pelo Tipo que o próprio portão leu, ou pela variável que o
    # rodar-fila passa à sessão — não só pela variável (21/11/2026).
    if documento or os.environ.get("RODAR_FILA_SO_DOCUMENTO") == "1":
        fora = sorted({x for x in arquivos if not DOCUMENTO.match(x)})
        if fora or not arquivos:
            return "ask", (f"a tarefa é Tipo documento e o PR traz "
                           f"{', '.join(fora) or 'nenhum arquivo'} — fica para o merge manual")
    parada = [x for x in arquivos if any(p.search(x) for p in parada_por_caminho())]
    if parada:
        return "ask", f"{dono} toca a lista de parada: {', '.join(sorted(set(parada)))}"

    # Arquivar a própria tarefa mexe na fila em todo PR (04/12/2026: ela sai da fila para a
    # `docs/fila-feitas.md`); mudar Tipo, Revisores, Merge ou Modelo / esforço de uma tarefa
    # (ou criar ou tirar outra tarefa) é decisão da Thábata — mudaria o modelo, a trava e o
    # portão da rodada seguinte (T-066, regra 10).
    if FILA in arquivos:
        antes = campos_da_fila(fila_no_github(base_repo, "main", cwd))
        depois = campos_da_fila(fila_no_github(base_repo, sha, cwd))

        def travados(campos, tid):
            if tid not in campos:
                return None
            return {c: campos[tid].get(c) for c in CAMPOS_TRAVADOS}

        mudou = sorted(t for t in set(antes) | set(depois)
                       if travados(antes, t) != travados(depois, t))
        # A tarefa da própria branch que sai da fila com a linha dela na fila-feitas do
        # head: é o `feito` de antes. Qualquer outra que some, ou sem a linha, pergunta.
        propria = m.group(1) if m else None
        if (propria in mudou and propria in antes and propria not in depois
                and arquivada_no_head(base_repo, sha, propria, cwd)):
            mudou.remove(propria)
        if mudou:
            return "ask", ("o PR muda Tipo, Revisores, Merge ou Modelo / esforço (ou cria ou "
                           f"tira tarefa) na fila: {', '.join(mudou)}")

    verde, motivo = ci_verde(base_repo, sha, cwd)
    if not verde:
        return "ask", motivo
    return "allow", f"{dono} é `auto`, CI verde em {sha[:7]}, nada da lista de parada"


def main():
    try:
        # O alarme interrompe a espera de qualquer chamada; `subprocess.run` mata o filho
        # quando a exceção passa por ele. Dentro do `try`: sem SIGALRM (Windows nativo),
        # o portão bloqueia em vez de rodar sem prazo.
        signal.signal(signal.SIGALRM, _estourou)
        signal.alarm(prazo_total())
        entrada = json.loads(sys.stdin.read())
        cwd = os.environ.get("CLAUDE_PROJECT_DIR") or entrada.get("cwd") or os.getcwd()
        decisao, motivo = decidir(entrada, cwd)
        signal.alarm(0)
    except Exception as erro:  # qualquer falha bloqueia — nunca cai no fluxo normal
        if hasattr(signal, "alarm"):
            signal.alarm(0)  # o alarme não interrompe o próprio bloqueio
        print(f"Portão do merge bloqueou: {erro}", file=sys.stderr)
        sys.exit(2)
    print(json.dumps({
        "hookSpecificOutput": {
            "hookEventName": "PreToolUse",
            "permissionDecision": decisao,
            "permissionDecisionReason": f"Portão do merge (T-061): {motivo}",
        }
    }, ensure_ascii=False))


if __name__ == "__main__":
    main()
