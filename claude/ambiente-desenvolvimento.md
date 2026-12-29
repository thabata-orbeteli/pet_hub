# Pet Hub — Ambiente de Desenvolvimento

---

## O ambiente

### O que está instalado

| Item | Detalhe |
|---|---|
| Claude Code | Instalação nativa no WSL, atualiza sozinho |
| PATH | `~/.local/bin` adicionado ao `~/.bashrc` |
| Plugins no Claude Code | `security-guidance` no escopo `user` + `pyright-lsp` no escopo `project`; `superpowers` desligado (ver abaixo) |
| MCP do GitHub | Conectado via PAT fine-grained, 45 tools |
| Repositório | Pasta `~/projetos/pet_hub` + repo no GitHub |
| `docs/architecture.md` | Núcleo + 8 arquivos em `docs/arch/`, numeração das seções preservada. Por quê: ~62 mil tokens a menos por sessão |
| Docker Desktop | Com WSL2 |
| Postgres | 16.15 validado, local via Docker Compose |
| Esqueleto Django | `django-admin startproject`, apps de domínio |
| Tailwind + HTMX | build via CLI, arquivos estáticos versionados no Git |
| pytest + GitHub Actions | CI verde no PR — `ruff check .` antes do `pytest` |
| Runner local do Actions *(plano B do G95 — só com o repositório privado; hoje desligado, com o CI nos servidores do GitHub)* | `/opt/pethub-ci-runner`, usuário `pethub-ci`, serviço `pethub-ci-runner` do systemd com sandbox, instalado por `sh scripts/runner-local.sh` (pede sudo); a variável `CI_RUNNER=self-hosted` do repositório liga o job `test-local`; desligar é `sh scripts/runner-local.sh remover` — apagar só a variável não basta |
| Hook de pre-commit | `.githooks/pre-commit`: grep de segredo → ruff → pytest, barra commit vermelho; commit só de documento pula o pytest e confere a `docs/fila.md` *(documento = só `.md` em `docs/` ou `claude/`, `scripts/so_documento.py`)*; o pytest do hook roda sem os testes `lento`, e o CI roda todos |
| Subagentes | 7 em `.claude/agents/`, versionados; a varredura do repositório é com o Explore nativo |
| `seed_demo` com fixo e móvel | 8 empresas, 11 fornecedores, flags `--fixo`/`--movel`, uma senha por execução — `claude/testar-telas.md` |
| Neon | Projeto `pet-hub`, `aws-us-east-2`, plano Free |
| Sentry | Projeto Django, região US, só Error Monitoring, plano Developer |
| Render | Blueprint `pet-hub` → serviço `pethub-web`, plano Free, região Ohio |
| No ar | `/health/` responde 200 contra o Neon |

### Ainda não existe

| Item | Quando |
|---|---|
| Background Worker | **G35** — no MVP o worker roda na máquina da Thábata, sem Render pago (G83; seção *Worker local*) |
| Cloudflare R2 | vai junto com o worker |
| Monitor de uptime | antes do oficial (`docs/status.md` §11) |
| Gateway de pagamento | **step 2** — critérios eliminatórios em `docs/arch/roadmap.md` §9.3 |

### Fora do ambiente, de propósito

- **`supabase`** — não é a opção preferencial
  (`docs/arch/roadmap.md` §9.6). Não instalar.
- **`vercel`** — pressupõe stack JS. Com Django, não se aplica.
- **Fluxo nativo do Neon** (`neon.ts`, `neon deploy`, driver serverless, MCP do Neon) —
  recusado por desenho, criaria caminho de deploy concorrente com o Render
  (`docs/arch/hospedagem.md` §13.8). Do Neon usa-se só a connection string direta.
- **`typescript-lsp`** — não haverá frontend em TS.
- **Os 3 plugins `voltagent` e o marketplace de terceiro**
  — duplicam `security-guidance`,
  descrevem outro stack e começam frios.

---

## Plugins no Claude Code

No **escopo user** — valem em todos os projetos, ficam em `~/.claude/`, não vão pro Git.

| Plugin | Estado | Função |
|---|---|---|
| `security-guidance` | ✅ ligado | Revisa cada mudança procurando vulnerabilidade |
| `superpowers` | ⏸️ instalado, **desligado** (`enabledPlugins`) | Pacote de skills de desenvolvimento |
| `commit-commands` | ❌ desinstalado | Fluxo de commit, push e PR — o fluxo do projeto é o `/proxima-tarefa` e o PR pelo MCP |
| `pr-review-toolkit` | ❌ desinstalado | Agentes de review de PR — redundante com o `revisor-de-codigo` (`orquestracao-e-modelos.md` §3.1) |

**Skills da conta claude.ai não sincronizam no Claude Code:** `syncClaudeAiSkills: false`.

### No escopo `project`

| Plugin | Função |
|---|---|
| `pyright-lsp` | Navegação de código e diagnóstico depois de cada edição |

Fica em `enabledPlugins` do `.claude/settings.json` do projeto (vai pro Git).

> ⏳ **Pendência:** avaliar o ruído do Pyright no ORM do Django depois de uma semana de uso.
> Se incomodar, as saídas são `django-stubs` ou `typeCheckingMode: "basic"`.

### Skills próprias são o que mais rende *(painel `/plugin`)*

| Skill | Custo no contexto | Uso |
|---|---|---|
| `proxima-tarefa` | ~22 tokens | 18 usos num dia |
| `migration-segura` | ~77 tokens | 13 usos em 41 dias |
| `nova-entidade` | ~50 tokens | 11 usos em 59 dias |
| **Juntas** | **149 tokens** | **42 usos** |

As skills sincronizadas da conta, que **nunca foram usadas**, somavam **~2.558 tokens** —
por isso o sync está desligado.

> ⚠️ Plugins executam código com os seus privilégios, e a Anthropic não verifica o que vem
> de fora do marketplace oficial.

## Plugins ativos no app do Claude (conta claude.ai)

| Plugin | Uso no Pet Hub |
|---|---|
| `engineering` | Arquitetura, code review, testing strategy, documentação |
| `product-management` | Spec de feature, roadmap, priorização de escopo |

> Os plugins `design`, `data`, `canva` e `figma` foram desligados no enxugamento.
> **`design` religa quando as telas entrarem em ritmo** — cada plugin injeta as
> descrições das suas skills no contexto a cada turno.

São coisas diferentes dos plugins do Claude Code: estes ficam na conta e são
carregados como *synced plugins* em sessões do Cowork e da nuvem, somando
contexto.

> ⚠️ Plugins da conta **carregam no terminal**, como *synced*. O `/plugin` mostrava
> `engineering` e `product-management` carregados no terminal, trazendo **19 skills** e
> **14 servidores MCP não autenticados** (Slack, Jira, Monday, Amplitude, Datadog, Notion...).
>
> **Desligados no `enabledPlugins` do `.claude/settings.json` do projeto:**
>
> ```json
> "engineering@synced": false,
> "product-management@synced": false
> ```
>
> **O sufixo `@synced` é obrigatório.**

---

## Escopos de configuração — referência rápida

| Escopo | Arquivo | Vai pro Git? | Usar para |
|---|---|---|---|
| `user` | `~/.claude/settings.json` | **Não** | Genérico: modelo, `defaultMode`, git, `deny` de segredo |
| `project` | `<repo>/.claude/settings.json` | **Sim** | Específico: `manage.py`, `pytest`, `npm`, hooks, LSP |
| `local` | `<repo>/.claude/settings.local.json` | Não | Experimentos |

**O que vive em `.claude/` no repositório:**

```
.claude/
  settings.json          allowlist do projeto + registro do hook
  agents/                os 7 subagentes (§3 da orquestração)
  commands/
    auditar-tokens.md    /auditar-tokens — scripts/uso_tokens.py --auditoria (orquestração §6.5)
  hooks/
    lembrete-etapa.sh    imprime a próxima tarefa da docs/fila.md, com o modelo e o esforço
                         do escolher_modelo (scripts/rodar_fila.py)
```

---

## Estratégia de uso do Claude Code (regime Max)

> Ponto 10 fechado em `orquestracao-e-modelos.md`; o regime Max está no §10 de lá.

O plano tem limite por janela de 5h e limite semanal. O gargalo do projeto não é gerar
código, é **revisar** — e num sistema que movimenta dinheiro de terceiros, código não lido
é passivo.

- **Planejar no app, executar no Claude Code.**
  ⚠️ A **janela de contexto** não é compartilhada, mas o **teto do
  plano é** — app e Claude Code usam o mesmo pool. O ganho de decidir aqui permanece
  (não sujar a janela do terminal, não virar migration errada); muda o **quando**.
  `orquestracao-e-modelos.md` §1.

- **Contexto fixo em arquivo** (`CLAUDE.md` + `docs/`). Sessão que começa reexplicando
  o projeto paga o mesmo custo toda vez; contexto em arquivo se paga uma vez.

- **Sessões curtas e escopadas**, `/clear` entre tarefas. Uma tarefa = uma sessão =
  um commit revisável.

- **Plan mode é trava, não pedido.** Entrar em plan mode antes de executar não é
  cortesia — é o que impede código de virar migration antes da decisão fechar
  (`architecture.md` §12.1).

- **Modelo e esforço vêm do `escolher_modelo`** (`scripts/rodar_fila.py`), que o hook de
  lembrete imprime na abertura (`orquestracao-e-modelos.md` §10.1). O `opusplan` é só o
  fallback se o Max não renovar — e aí vale o aviso: sem plan mode ele não liga, e a
  sessão fica em Sonnet o tempo todo, inclusive planejando.

- **Modo de permissão: a sessão abre em `auto`**.
  Decisão e justificativa completas em `orquestracao-e-modelos.md` §4.3. Em resumo:
  aprovação durante a execução é **repetição, não decisão** — a decisão foi aprovar o
  plano. E o prompt de permissão é uma versão pior de checagens que já rodam sozinhas
  (pre-commit e CI).
  ⚠️ **O hook de lembrete de etapa é pré-requisito**, não conforto: sem ele a sessão abre
  pronta para escrever e nada mais empurra para o plan mode.

- **Pular revisor em template, CSS e migration de um campo**
  (`orquestracao-e-modelos.md` §3.1.1). É a maior alavanca de limite do projeto — maior que
  qualquer ajuste de modelo. O critério: *o teste pegaria esse erro?*

- **Subagente só onde há julgamento** — configuração com teste objetivo não se
  beneficia, e cada subagente reconstrói o contexto do zero (`architecture.md` §12.1).

---

## Máquina

- WSL (Ubuntu) no Windows, pelo terminal integrado do VS Code (Remote - WSL).
- Usuário Linux `thabata`, projeto em `~/projetos/pet_hub`.
- Node via nvm (v24 na época do setup) — usado só para o build do Tailwind.
- Nome do computador no app do Claude: **`jump`**.

### ⚠️ A ponte da nuvem não alcança o WSL

Sessões do Claude na nuvem (Cowork) conseguem ler e escrever arquivos da máquina, mas
**só do lado Windows** — `Documents`, `Downloads`, `OneDrive`, `AppData`. O WSL é outro
filesystem e **não aparece** na lista de pastas.

**Consequência:** nenhuma sessão da nuvem escreve no repositório nem no `~/.claude/`.
Quem aplica mudança de arquivo é **sempre o Claude Code**. Daqui sai o parágrafo e o
conteúdo; de lá sai o commit. E não vale contornar movendo o projeto para o lado
Windows — é exatamente o que a armadilha do `/mnt/c` abaixo proíbe.

**Transporte de arquivo da nuvem para o repo, quando necessário:** salvar em `Downloads`,
mover para a raiz do repo, e pedir ao Claude Code que **mescle** (nunca substitua) e
apague o arquivo de transporte no fim.

### Ambiente

Neste WSL não existe `python` no PATH, só `python3`, `python3.12` e o do
venv. Todo comando usa `python3` ou o venv ativado (`.venv/bin/python`).

### ⚠️ Armadilhas do WSL que já custaram tempo

- **Sem `python` no PATH** — só `python3`, `python3.12` e o do venv.
- **Projeto nunca em `/mnt/c`** — a ponte 9p com o filesystem do Windows é lenta e
  quebra comportamento de arquivo (permissões, watchers). Sempre em `~/projetos/`.
- **Grupo `docker` exige `wsl --shutdown`** — adicionar o usuário ao grupo não pega
  na sessão corrente; precisa reiniciar a distro inteira, não só o terminal.
- **Nunca `sudo docker`** — se pedir `sudo`, o usuário não está no grupo `docker`
  ainda; corrigir o grupo, não contornar com `sudo`.
- **`python3.12-venv` não vem instalado** — `python3 -m venv` falha em silêncio até
  instalar o pacote à parte.
- **Usuário padrão virando `root`** — algumas instalações trocam o usuário default
  da distro; sintoma é arquivo criado como `root` no meio do projeto do usuário,
  corrigido com `chown -R` de volta para `thabata`.

## Claude Code

Instalado com o **instalador nativo**, não npm:

```bash
curl -fsSL https://claude.ai/install.sh | bash
```

O npm global falhou com `native binary not installed` (o postinstall não rodou).
O nativo também atualiza sozinho em background, o que o npm global não faz.

Binário em `~/.local/bin/claude`. Foi preciso adicionar ao PATH:

```bash
echo 'export PATH="$HOME/.local/bin:$PATH"' >> ~/.bashrc
```

Diagnóstico da instalação: `claude doctor`.
Conferir configuração aplicada: `/permissions` e `/hooks` dentro da sessão.

> ⚠️ **Mudança de permissão não pega na sessão corrente** — sair e abrir de novo.

## MCP do GitHub

Configurado manualmente com PAT, porque o OAuth do plugin
`github@claude-plugins-official` não completava no WSL — o fluxo precisa abrir
o navegador do Windows a partir do Linux e falha silenciosamente. O plugin foi
desinstalado; só o servidor MCP configurado à mão ficou.

```bash
read -rsp "Cole o token e Enter: " TOKEN; echo; echo ${#TOKEN}
# conferir que imprime ~93 ANTES de continuar
claude mcp add --transport http github https://api.githubcopilot.com/mcp/ \
  --header "Authorization: Bearer $TOKEN" --scope user
unset TOKEN
```

- Escopo **user**: o token fica em `~/.claude.json` e **não corre risco de ir
  pro Git**. Nunca usar `--scope project` com segredo — aí ele vai parar no
  `.mcp.json` do repositório.
- Token: fine-grained PAT, só no repositório `pet-hub`, com Issues (read/write),
  Pull requests (read/write), Contents (read-only).
- **Expira em 21/02/2027**. Quando o MCP começar a falhar por autenticação,
  é isso — refazer o bloco acima com um token novo.
- 45 tools, mas o custo de contexto é baixo: o Claude Code usa *tool search* por
  padrão, carregando só os nomes e buscando a definição sob demanda.

### Armadilhas que custaram tempo

- `Authorization header is badly formatted` com `Bearer` vazio = a variável
  `$TOKEN` estava vazia na hora do `add`. Sempre conferir com `echo ${#TOKEN}`,
  que mostra o tamanho sem revelar o valor.
- No terminal do VS Code/WSL, colar é **Ctrl+Shift+V** ou botão direito.
  `Ctrl+V` não funciona. Colar duas vezes dá tamanho 196 em vez de 93.
- Comandos que começam com `claude`, `git`, `read`, `npm` rodam no **terminal**.
  Comandos que começam com `/` rodam **dentro da sessão** do Claude Code.

## Fila sem supervisão — `scripts/rodar-fila.sh`

Roda a `docs/fila.md` com você fora do terminal: **uma sessão `claude -p` por vez**, cada uma
num processo novo, e nunca espera resposta. Regras em `orquestracao-e-modelos.md` §10.4.1,
§10.4.2 e §10.5.

```bash
scripts/rodar-fila.sh --seco   # só diz o que faria: próxima tarefa, puladas e por quê
scripts/rodar-fila.sh          # até 5 sessões
scripts/rodar-fila.sh -n 10    # até 10
```

**Antes da primeira vez:**

- **`gh` autenticado** (`gh auth status`) na conta `thabata-orbeteli` — é ela que abre e
  fecha as issues. Dos rótulos `decisão` e `aplicar`, o script lista os que existem e
  **cria só os que faltam**, sem mexer na cor e na descrição dos que você já criou. O nome
  tem de ser **exato**: o GitHub trata `decisao` e `decisão` como o mesmo rótulo na criação,
  mas o filtro do script não acha um pelo outro — com um parecido, o script para e pede
  para renomear *(a primeira rodada real parou assim, com um 404 do `gh`)*.
- **Login do Claude Code que não expira no meio da noite.** O `claude -p` avisa quando o
  login acaba (*"use claude setup-token for unattended jobs"*) — rode `claude setup-token` e
  ponha o token como variável de ambiente, nunca em arquivo do repositório.
  ✅ **Feito.** Token gerado com `claude setup-token`, **válido por 1 ano:
  renovar antes de ~23/11/2027**.
  - **Onde fica:** `~/.claude-fila.env`, com permissão `600` e **fora do repositório**,
    carregado pelo `~/.bashrc` como `CLAUDE_CODE_OAUTH_TOKEN`. Conferência **só pelo tamanho**:
    `echo ${#CLAUDE_CODE_OAUTH_TOKEN}` — nunca `echo` do conteúdo.
  - **`ANTHROPIC_API_KEY` tem de estar vazia.** Se existir, ela vence o token e a fila passa a
    ser cobrada na API.
  - **Renovar:** `claude setup-token` de novo, reescrever o `~/.claude-fila.env` e **revogar o
    token antigo** em claude.ai/settings/claude-code.
  - ⚠️ **Lição:** o primeiro token apareceu num print enviado ao chat e foi revogado.
    **Print do terminal só depois do `clear`** (*"Segredo nunca passa por chat"*, `CLAUDE.md`).
- **Apague a linha `mcp__github__merge_pull_request` do `.claude/settings.local.json`.** Não
  fura o portão (testado), mas é uma porta aberta à toa.
- Árvore limpa na `main`. O script para se a árvore estiver suja antes de uma sessão.

**Em cada volta, nesta ordem:** (1) issue `decisão` que você respondeu → sessão que aplica a
resposta e segue a tarefa; (2) issue `aplicar` que você abriu → sessão que aplica o pedido
numa branch `aplicar/issue-N-…` e abre o PR; (3) a próxima tarefa `a fazer` da fila da
`origin/main`, pulando a que tem branch remota (em andamento, PR aberto ou parada) e a que
depende (*"depois da T-0xx"*) de uma que não terminou. **O modelo é o script que escolhe**:
Opus com Merge `manual`, revisor de agenda, financeiro,
notificações ou segurança, ou tarefa sem `Tipo` válido — e essas duas últimas nunca têm merge
sem toque; o resto em Sonnet, e nunca `opusplan` (`orquestracao-e-modelos.md` §10.1,
*"Modelo no `rodar-fila`"*). Na issue `aplicar`, a linha `Tipo:` no corpo diz o que é:
`código`; `agenda`, `financeiro`, `notificações` ou `segurança` (Opus e merge manual); sem
ela, vale documento — e PR de tarefa documento que traga código não tem merge sem toque.
`Tipo:` com valor que não existe — ou com texto a mais, como `código — agendamento`: a linha
leva exatamente um valor — não roda: o script comenta pedindo a correção no corpo.

**Responder uma issue `decisão`:** um comentário seu com o número da opção ou o texto da
decisão. Comentário de outra pessoa não conta. Se a resposta for ambígua, o script pergunta
de novo na issue; responda de novo.

**Pedir algo por issue:** abra uma issue com o rótulo `aplicar` e o pedido no corpo. Só issue
**aberta por você** é aplicada. O script comenta nela quando a sessão começa e quando termina.
O PR leva `Closes #N`, e a issue **fecha no merge**: no automático, pelo portão, e no seu
merge manual. Enquanto o PR espera, a issue fica aberta, e a rodada seguinte a pula dizendo
qual PR está esperando. Se a sessão não conseguir aplicar, a pergunta vem comentada na própria
issue; responda lá.

**Só texto da conta `thabata-orbeteli` vira prompt, e só se ninguém mais o editou.** Se
Carlos ou Rafael (ou qualquer outra conta) editar a sua resposta ou o corpo da issue
`aplicar`, o script recusa e comenta na issue: escreva a resposta de novo num comentário
novo, ou abra uma issue `aplicar` nova. O `gh` precisa estar autenticado nessa conta — em
outra, o script não roda.

**Para de vez:** sem trabalho independente, no limite `-n`, no **segundo CI vermelho
seguido**, ou se uma sessão terminar sem o arquivo de resultado (estado desconhecido — confira
à mão). No fim imprime o log com **feitas**, **paradas com a pergunta** e **PRs esperando
merge**, e guarda em `.git/rodar-fila/` (fora do Git), junto com a saída de cada sessão.

**Durante a rodada**, uma linha curta por etapa, com a hora. Exemplo:

```
14:02:11 sessão 1/5: aplicar issue #31
14:02:15 sessão iniciada (claude-opus-5-5)
14:03:40 arquivo editado: docs/status.md
14:04:02 testes rodando
14:06:55 testes ok — 812 passed in 160.2s
14:07:10 commit 1a2b3c4
14:07:31 PR aberto: #34
14:12:02 CI verde
14:12:05 merge pedido ao portão (PR #34)
14:12:09 portão liberou — merge feito
```

A sessão roda com `--output-format stream-json`. O script lê o stream e imprime só as etapas.
O stream inteiro vai para `.git/rodar-fila/{início}-sessao-N.jsonl`. **Cada linha entra no log na hora**,
não só no fim. Se a rodada for interrompida (Ctrl+C, `kill`, terminal fechado), o log mostra a
última etapa e uma linha *"interrompida"*. O script derruba a sessão junto, sem deixar
processo órfão, e comenta a interrupção na issue `aplicar` em curso. `kill -9` não deixa a
linha *"interrompida"*, mas as etapas anteriores ficam no log.

**A sessão roda sem segundo plano**. No `claude -p`, um `result`
fecha **uma vez** da sessão, não a tarefa: se a sessão encerra a vez esperando algo em segundo
plano, o claude fica vivo, abre outra vez quando aquilo termina — e, se nunca termina, desiste
em 10 min e sai sem o arquivo de resultado. Foi o teste 2: o pytest passou dos 600 s do Bash e
foi para o segundo plano, e a sessão parou num Monitor do CI que não disparava nunca. Por isso o
script abre a sessão com `CLAUDE_CODE_DISABLE_BACKGROUND_TASKS=1`, sem `Monitor`,
`ScheduleWakeup` e `CronCreate` (`--disallowedTools`), e com o prazo do Bash em **40 min**
(`BASH_DEFAULT_TIMEOUT_MS` e `BASH_MAX_TIMEOUT_MS`; muda com `RODAR_FILA_PRAZO_COMANDO`, em
segundos): a suíte e o pre-commit rodam em primeiro plano. Se ainda assim uma vez encerrar
esperando o segundo plano, o log diz *"sessão encerrou a vez … — esperando em segundo plano: X"*,
a volta da mesma sessão aparece como *"sessão retomada"*, e a parada diz o que ela esperava.

> ⚠️ **Nunca duas instâncias** — uma trava em `.git/rodar-fila.lock` recusa a segunda. E
> **nunca `claude --bare`** para rodar a fila: ele pula os hooks, e o portão do merge é um
> hook.

---

## Sessões na nuvem

**Para que servem:** rodar tarefas da fila em sessões do Claude Code na nuvem
(claude.ai/code), de dia e de noite, sem você no terminal. Elas desenvolvem e **param no PR**;
o merge é seu, salvo o das tarefas `auto`, que a Action `merge-nuvem` faz
(`claude/orquestracao-e-modelos.md` §10.7).

**A VM clona o repositório limpo** — sem `.env`, `.venv`, `core.hooksPath`, Postgres ou
segredo. O `scripts/preparar-nuvem.sh` resolve isso, e roda de novo sem estrago: liga os hooks
(`.githooks`), cria o `.venv` com o `requirements-dev.txt` se faltar, gera um `.env` de
desenvolvimento **só se não existir** (senha e chave aleatórias, descartáveis; `SEED_DEMO_BANCO`
vazio), sobe o Postgres (`docker compose up -d db` quando há Docker; senão o `postgresql` do
apt, com o usuário e o banco do `docker-compose.yml`), espera o banco e termina com `manage.py
check`. **Nenhuma variável é cadastrada no ambiente da nuvem**: o `settings.py` lê o `.env`, e
uma variável cadastrada lá venceria a do `.env` — por isso o script **para** se houver
`DATABASE_URL` no ambiente ou se a do `.env` não for `localhost`. O apt (com `sudo -n`) só
roda na nuvem (`CLAUDE_CODE_REMOTE=true`); na sua máquina, sem o Docker de pé, o script para e
pede para subir o Docker Desktop.

**Disparar:** nova sessão em claude.ai/code no `pet_hub`, a partir da `main`, com
`/tarefa-nuvem T-0xx`. O comando (`.claude/commands/tarefa-nuvem.md`) roda o
`preparar-nuvem.sh` e segue o `/proxima-tarefa`, sem merge e sem esperar resposta: o plano vai
na seção "Plano" do PR, o `sqlmigrate` em "Migrations", e o que mandaria parar vira pergunta
em "Dúvidas", com a tarefa `parado` na branch.

**Fila automática:** desligada desde 19/12/2026; as tarefas rodam em threads do Project. O PR
das sessões na nuvem abre pela Action `abrir-pr` — `claude/orquestracao-e-modelos.md` §10.7.

> ⚠️ **A nuvem não tem o `deny` do escopo user** (`~/.claude/settings.json`: leitura do
> `.env`, `rm -rf`, `git push --force`, `git reset --hard`, `sudo`…). Valem só o
> `allow`/`ask`/`deny` do `.claude/settings.json` do projeto, o pre-commit e o `pre-push`
> (depois do `preparar-nuvem.sh`). **E não tem segredo:** nada de chave, token ou
> `DATABASE_URL` real no ambiente da nuvem — o `.env` de lá é descartável.

**A rotina:**

1. **Disparar** — uma sessão por tarefa; a branch remota marca a tarefa em andamento, como no
   terminal.
2. **Revisar** — o PR (rascunho, se deu): Plano, Migrations, Dúvidas, Decisões tomadas, CI.
3. **Mergear** — você (merge commit), menos nas tarefas `auto`. PR com migration, `settings.py`, `render.yaml` ou
   dependência nova é sempre manual (`orquestracao-e-modelos.md` §10.4).

---

## Regra de segurança do projeto

Credencial nunca passa por chat — nem com o Claude, nem com ninguém.
Vale para o PAT do GitHub, e valerá para a chave do gateway de pagamento, a
string de conexão do banco e qualquer chave de API. Tudo em variável de ambiente
e `.env` fora do Git.

Hábito adotado: conferir variável de segredo com `echo ${#VAR}` — mostra o
tamanho sem imprimir o conteúdo.

### Segredos

- **Nunca editar linha de `.env` com `sed`, `awk` ou regex** — caractere
  especial na chave (`&`, `/`, `\`) corrompe a substituição em silêncio.
  Leitura e reescrita em Python, linha a linha.
- **Nunca `cat`, `grep` ou `head` num `.env`.** Conferência só por tamanho:
  `echo ${#DJANGO_SECRET_KEY}`.
- **Chave que apareceu em qualquer output é chave queimada** — rotaciona,
  não avalia o risco.

> ⚠️ **As duas regras acima também estão no `deny` do Claude Code**
> (`orquestracao-e-modelos.md` §4.3) — `.env` barrado pelo Read e pelas vias de Bash.
> **A trava por Bash é lombada, não muro:** variação de shell escapa do padrão. A proteção
> de verdade continua sendo `.env` fora do Git mais o grep do pre-commit.

### O `ask` de `.claude/` não protege contra script

O `ask` de `Edit(./.claude/**)` e `Write(./.claude/**)` **não protege contra script**. No PR
#47, as edições em `.claude/agents/`, `.claude/skills/` e no hook foram feitas por um script
Python rodado pelo Bash, e o `ask` **não disparou**. **A permissão é por ferramenta, não por
caminho.** A proteção real de `.claude/` é **o PR e a revisão humana**. Registrado também em
`orquestracao-e-modelos.md` §4.3.

### Issue fica no `deny`

`gh issue*` e `mcp__github__issue_write` **ficam no `deny`**, de propósito. **Issue é como o
trabalho entra na fila** do `rodar-fila.sh`: o agente **propõe no PR**, e **a Thábata decide
o que vira tarefa**. É deliberado, não esquecimento: a issue proposta vai escrita na descrição do PR, para
ela abrir.

### Variáveis de produção (Render)

| Variável | Origem |
|---|---|
| `DJANGO_SECRET_KEY` | gerada pelo Render (`generateValue: true`) — ninguém viu, ninguém vaza |
| `DATABASE_URL` | connection string **direta** do Neon (`sync: false`) |
| `SENTRY_DSN` | projeto Sentry, Django/US (`sync: false`) |
| `DJANGO_ALLOWED_HOSTS` | `.onrender.com` (`sync: false`) |
| `DJANGO_CSRF_TRUSTED_ORIGINS` | `https://*.onrender.com` (`sync: false`) |

⚠️ **Só `DJANGO_SECRET_KEY` usa `generateValue`.** Reconstruir o Blueprint (staging na
E5, `docs/arch/hospedagem.md` §13.4) recria a chave sem tela de digitar nada — as outras quatro vêm de fora
(Neon, Sentry, domínio) e continuam `sync: false`.

⚠️ **Por que a string do Neon é a direta, não a `-pooler`:** o pooler é pgbouncer em
modo transação, e o psycopg 3 usa prepared statements — a combinação quebra de forma
intermitente (`docs/arch/hospedagem.md` §13.8).

## Frontend estático (Tailwind + HTMX)

Node só existe na máquina de desenvolvimento — a imagem de produção do Render é só
Python (`docs/arch/hospedagem.md` §13.9). `static/css/output.css` e `static/js/htmx.min.js` vão
para o Git já gerados; ninguém precisa de Node para rodar `pytest` ou servir a página.

```bash
npm install       # instala @tailwindcss/cli e htmx.org, pinados em package.json
npm run build     # gera output.css e copia htmx.min.js — rodar antes de todo commit
npm run watch:css # rebuilda output.css a cada mudança de template, sem minificar
```

**Atualizar a versão do htmx:** editar a versão em `package.json` (sem caret),
`npm install` para atualizar `package-lock.json`, `npm run build` para copiar o
`htmx.min.js` novo, conferir o [changelog do htmx](https://htmx.org/docs/#introduction)
pela mudança de major, rodar `pytest` e testar manualmente no `runserver` antes de
commitar os três arquivos juntos (`package.json`, `package-lock.json`,
`static/js/htmx.min.js`).

**Atualizar a versão do Tailwind:** mesma mecânica, mas atenção ao `@source` em
`static/css/input.css` — troca de major do Tailwind é o momento mais provável de a
sintaxe de `@source` mudar.

**O que o build varre**: só `templates/` e `nucleo/`. O
`@import "tailwindcss" source(none)` desliga a detecção automática do v4, que varria o
repositório inteiro, inclusive `docs/mocks/`, e punha no `output.css` classe que nenhuma tela
usa. Template em pasta nova precisa de um `@source` novo no `input.css`.

### Barra de qualidade do frontend

> Estas regras valem para **tela nova**. As telas da E3/E3.5 se ajustam à identidade de
> `docs/marca-identidade.md` (provisória) — a troca de tokens vai
> mexer nelas de qualquer jeito. **Não é sprint de retrabalho:** é tarefa da fila.

**1. Token semântico, nunca valor cru.** `bg-surface`, `text-main`, `border-border`,
`bg-brand-primary` — nunca `bg-blue-500`, `teal-700` nem hex no template. **Os tokens
moram no bloco `@theme` de `static/css/input.css`** (Tailwind v4 — **não existe
`tailwind.config.js`**, §13.9 do `docs/arch/hospedagem.md`); os nomes e valores são os de
`docs/marca-identidade.md` §3.1. Trocar a marca é editar `BRAND` (settings) + o `@theme` + o
arquivo do logo, e nada mais. **É esta regra que deixa o frontend e o branding correrem em
paralelo.** O nome da marca nunca é escrito à mão no template: `{{ BRAND.name }}`.

**2. Dois registros visuais da mesma marca.** É a decisão de design mais difícil do
produto, porque os dois usuários são opostos:

| | Tutor | Painel do fornecedor |
|---|---|---|
| Contexto | celular, na rua, uma mão | recepção ou tablet, ambiente molhado e barulhento |
| Distância | perto | **de longe, com a mão suja** |
| Emoção | está entregando um **ser vivo** a um estranho — confiança, não encantamento | ferramenta de trabalho |
| Otimizar para | clareza e tranquilidade | **densidade, contraste e velocidade** |
| Pressupõe | nada | **nunca usou sistema de gestão** (`docs/produto.md`) |

**3. Telas operacionais têm exigência maior de acessibilidade.** Contraste **AA em todo o
produto e AAA no painel do fornecedor** — tela lida de longe, sob luz ruim. Alvo de toque
mínimo de **48px no app do tutor e 56px no balcão do pet shop** (mão molhada, luva) —
`docs/marca-identidade.md` §3.4.
**Status nunca comunicado só por cor** — sempre cor + texto ou ícone,
porque `AGUARDANDO`/`CONFIRMADO`/`NÃO RESPONDEU` (`cancelamentos.md`) é informação
operacional, não decoração.

**4. Peso da página é requisito, não refinamento.** Público brasileiro, muitos em Android
antigo e 4G. Sem fonte paga, sem biblioteca de ícones inteira, sem imagem pesada. O stack
já ajuda: HTMX é arquivo estático e o CSS é um `output.css` buildado.

**5. Cada etapa entrega suas telas.** Em Django + HTMX **não existe frontend separado** — o
template é a saída da view, e a interação é definida pela resposta parcial do servidor.
Etapa que entrega só serviço descobre tarde que a assinatura devolve a forma errada para
renderizar parcial. **E4, E5 e E6 não voltam a ser só backend.**

> ⚠️ **O Admin não é a tela do produto** (`claude/testar-telas.md`). Ele mostra o modelo de
> dados; dá para ter schema correto e produto inusável.

**6. Microcopy é parte da tela.** Mostrar *"Incluso"*, nunca *"R$ 0,00"* — zero parece erro
de sistema (`catalogo-servicos.md` §5.2). O custo de cada opção aparece **antes** do clique,
não depois (`cancelamentos.md` §2.4.3). Observação do tutor aparece **na tela de execução**,
junto ao nome do pet — se fica só salva no agendamento, o campo existe e não funciona
(`catalogo-servicos.md` §6.4).

> **De onde vem o resto:** paleta, tipografia (Manrope nos títulos, Inter no texto, escala
> por superfície), regras de interface, os dois registros (tutor × balcão) e a **microcopy**
> saem de `docs/marca-identidade.md` — é a fonte da verdade, não um briefing. Os valores
> entram no `@theme` de `static/css/input.css` e numa biblioteca de parciais, sem tocar na
> marcação. Texto de WhatsApp continua em `docs/notificacoes.md`; tela e mensagem dizem a
> mesma coisa.


## Os nove apps de domínio

```
agendamentos   catalogo   contas   financeiro   fornecedores
notificacoes   nucleo     pets     regioes
```

Três decisões sustentam o recorte:

- **`agendamentos` concentra `docs/arch/modelagem-dados.md` §3.5–3.7** — disponibilidade e ocupação são a mesma
  pergunta. Por isso `models/` e `services/` são **pacotes**, não arquivos únicos.
- **`Endereco` mora em `contas`, não em `regioes`** — `docs/arch/seguranca-lgpd.md` §16.4 anonimiza
  perfil e endereço juntos na exclusão de conta, e `regioes` ficaria sem importar
  ninguém se o endereço fosse para lá.
- **`CustoFornecedor` mora em `fornecedores`, não em `financeiro`** — não participa da
  invariante de soma zero de `MovimentoFinanceiro` (`docs/arch/financeiro.md` §14.2).

⚠️ **`nucleo` não aceita model concreto** — só abstrações compartilhadas.

## Worker local (T-021)

O motor de tempo (`docs/arch/concorrencia-agenda.md` §10.4) é o `qcluster` do **django-q2**,
com a fila no próprio Postgres — sem Redis. No MVP ele roda **só na máquina da Thábata**:
o `render.yaml` não tem Background Worker (G35, G83; `docs/arch/hospedagem.md` §13.2).

**Subir**, num terminal à parte do `runserver`, com o `.venv` ativo:

```bash
python manage.py migrate          # uma vez: cria as tabelas do django-q2 (django_q_*)
python manage.py worker           # garante os agendamentos e sobe o qcluster; Ctrl+C para
```

O `worker` cria ou corrige, pelo nome, os agendamentos da lista `AGENDAMENTOS`
(`nucleo/worker.py`): o **sinal de vida** e as varreduras rodam a cada minuto; o **gerador do
horizonte de vagas** e as limpezas, de madrugada (hora de São Paulo). `catch_up` desligado: a
máquina que ficou dias desligada não volta disparando cada passada perdida.

**Variáveis:** as mesmas do web (`DATABASE_URL` etc., no `.env`) e, para o `/health/`
conferir o worker, **`PETHUB_WORKER_ATIVO=True`** no `.env`. Falta = desligada: o `/health/`
confere só o banco — é o caso de produção e demonstração, que não têm worker.

**Conferir o sinal de vida:**

- `curl -s localhost:8000/health/` com a variável ligada: `{"status": "ok"}` com o worker
  de pé; `503 {"status": "erro", "worker": "sem_sinal_de_vida"}` depois de 5 min sem ele
  (ou antes do primeiro sinal);
- no Admin, grupo **Worker**: em *Successful tasks*, a última "Sinal de vida do worker"
  (ou função `nucleo.worker.gravar_sinal_de_vida`) tem no máximo um minuto; o que falhou
  fica em *Failed tasks*.

O sinal de vida não tem tabela própria: é a última execução bem-sucedida da tarefa do sinal
que o django-q2 grava (`Success.stopped`). ⚠️ Em teste, `tests/conftest.py` desliga a
variável para todos: quem a tem ligada no `.env` não vê a suíte do `/health/` em 503.

## Git hooks

Hook de pre-commit versionado em `.githooks/pre-commit` (roda grep de segredo,
`ruff` e `pytest`, barra commit vermelho — para qualquer autor, Claude Code ou
terminal). O `core.hooksPath` é config local do clone, **não vem junto com o
repo** — cada pessoa roda uma vez:

```bash
git config core.hooksPath .githooks
```

**`pre-push`: nenhum push direto para a `main`**. Recusa todo push
cuja ref remota é `refs/heads/main`, em qualquer grafia (`git push` sem argumento na
`main`, `HEAD:main`, `-f`, `--delete main`). A `main` só recebe código por merge de PR.
Emergência consciente: `git push --no-verify`, no seu terminal — para o agente está em
`deny`. Testes em `tests/test_pre_push.py`; regra em `orquestracao-e-modelos.md` §4.3.

**A ordem é do mais barato ao mais caro**: grep de
segredo no diff em stage → `ruff check .` → `pytest`. O CI roda o mesmo
`ruff check .` antes do `pytest`.

- **O ruff é só erro real:** `select = ["E9", "F"]` no `pyproject.toml` —
  sintaxe, import morto, variável sem uso, nome indefinido. **Sem isort e sem
  formatter, de propósito:** estilo não barra commit.
- **Clone sem o ruff precisa reinstalar** —
  `.venv/bin/pip install -r requirements-dev.txt` traz o ruff. Sem ele, o hook
  para com a mensagem de como instalar, em vez de pular a checagem.

**Commit só de `docs/` pula o pytest**. Nenhum teste lê
arquivo de `docs/`, e o commit de decisão é o mais frequente. **Grep de segredo
e ruff continuam rodando sempre.** A decisão olha o **stage**
(`git diff --cached --name-only --no-renames -z`) e, na dúvida, roda:

- basta **um** arquivo fora de `docs/` — inclusive `claude/`, `.githooks/`,
  `.github/` — para o pytest rodar;
- **mover** código para `docs/` roda (`--no-renames` mostra a remoção na
  origem);
- **stage vazio** (`--allow-empty`) roda;
- nome com acento é reconhecido (`-z` evita as aspas do `core.quotePath`).

Testes em `tests/test_pre_commit.py`, com repo git de verdade em `tmp_path`.
**O alicerce do §4.3 não muda:** o que o hook deixa de rodar não pode quebrar
teste nenhum, e o CI segue rodando ruff + pytest em todo PR. ⚠️ **Se um teste
passar a ler arquivo de `docs/`, esta regra cai** — o hook teria que rodar o
pytest também nesse caso.

**A saída do pytest é curta** — `-q --tb=short --no-header`, no hook e no
`scripts/testes-da-mudanca.sh`: ela entra no contexto da sessão (`orquestracao-e-modelos.md`
§6.5). O CI segue com a saída inteira.

**O hook roda o pytest sem os testes `lento`; o CI roda todos**. Por quê: a suíte inteira leva ~5 min. Medido com 959 testes:

| | Tempo |
|---|---|
| Suíte inteira (CI) | ~5 min 20 s |
| Hook (`pytest -m "not lento"`) | **~70–87 s** (886 testes; varia entre execuções) |

O marcador está registrado no `pyproject.toml`, e hoje `lento` é:

- **o `tests/test_seed_demo.py` inteiro** (`pytestmark`). Cada teste roda o comando
  inteiro, e o arquivo é ~3/4 da suíte;
- **todo `django_db(transaction=True)`**, que leva ~1,2 s cada (flush do banco e
  `serialized_rollback`). São os testes de concorrência e lock. **Quem marca é o
  `tests/conftest.py`** (`pytest_collection_modifyitems`), e não o decorator: transacional
  novo já nasce lento.

O hook imprime que pulou os lentos, e o pulo não é silencioso. Os testes estão em
`tests/test_marcador_lento.py`. Eles conferem que o CI e o `addopts` não filtram nenhum teste
(`-m`, `-k`, `--ignore`, `--deselect`, `PYTEST_ADDOPTS`), que todo transacional e todo teste
do seed estão marcados, e que um teste comum não está, como controle positivo. Um deles coleta
a suíte de verdade, num subprocesso, com o mesmo `-m` do hook. É ele que pega a marca chegando
depois da deseleção (o `tryfirst` do conftest). O argumento do hook é
conferido em `tests/test_pre_commit.py`.

⚠️ **O CI é a única porta dos testes `lento`.** Uma regressão de concorrência ou do seed passa
pelo commit e só aparece no PR. Isso é aceitável porque merge na `main` exige CI verde
(`autoDeployTrigger: checksPass`). **Nunca pôr `-m` no CI nem no `addopts`**, porque aí o
teste deixa de rodar em lugar nenhum.

**A próxima alavanca é o `pytest-xdist`** (`-n auto`, testes em paralelo), **a usar quando o
hook passar de 2 min**. Ele é dependência nova e **exige aprovação** (lista de parada,
`orquestracao-e-modelos.md` §10.4 item 3). O que sobra hoje no hook é o custo das fixtures,
~0,07 s por teste. Só marcar mais tiraria do hook testes de domínio, e não é esse o caminho.

> ⚠️ **Este hook é o que sustenta o modo de permissão (`auto`).** A decisão de reduzir aprovação
> (`orquestracao-e-modelos.md` §4.3) se apoia nele e no CI: checagem automática não cansa,
> e quem aprovou trinta prompts aprova o trigésimo primeiro sem ler. **Se este hook deixar
> de rodar, a decisão do §4.3 perde o alicerce.**

**Limitações conhecidas, não resolvidas agora:**

- **O hook testa a árvore de trabalho, não o stage.** Se o commit é parcial
  (`git add` de só parte das mudanças), o `pytest` rodou em cima de algo
  diferente do que foi de fato commitado. Resolver exige stash dentro do
  hook, que tem os próprios modos de falhar — fica como limitação
  conhecida.
- **`git commit --amend` só com `docs/` em stage pula o pytest**, mesmo que o
  commit emendado tenha código — o hook vê só o que mudou agora. O código
  já passou pelo pytest no commit original.
- **`git commit --no-verify` pula o hook.** Documentado de propósito: numa
  madrugada com trabalho pela metade, a saída mais fácil é desabilitar o
  hook de vez — melhor que a pessoa saiba que `--no-verify` já resolve o
  bloqueio pontual sem precisar tocar em configuração.
  ⚠️ **Mas está no `deny` do Claude Code** — continua sendo **sua** saída
  de emergência, não algo que o agente encontra sozinho quando um teste incomoda.
- Os testes `lento` saíram do hook, ver acima. Se o hook passar de
  2 min, a próxima alavanca é o `pytest-xdist`, com aprovação de dependência nova.

---

## Deploy — como funciona hoje

```
push na main → CI (ruff, pytest) verde → Render → buildCommand (pip, collectstatic, migrate) → gunicorn
                         vermelho → não publica
```

**A porta do deploy é o CI** (`autoDeployTrigger: checksPass`, `docs/arch/hospedagem.md` §13.7):
commit da `main` sem check verde não chega à produção. **É o segundo alicerce do §4.3** —
`git push` está liberado sem prompt justamente porque o CI é a porta, não a aprovação.

⚠️ **G37 tira o `migrate` do `buildCommand`** na E5 — vira passo controlado
(`preDeployCommand` ou manual), junto com o staging.

O `render.yaml` é **versionado no repositório**, e o Blueprint do Render lê a
configuração do GitHub — uma mudança nele **só vale depois do push**, não ao salvar
localmente.

**Os ~50s do primeiro acesso são o plano gratuito acordando, não bug** (G30).

---

## Onde o projeto está

O andamento está em `docs/status.md` e a próxima tarefa em `docs/fila.md`.

