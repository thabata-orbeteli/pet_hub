# Pet Hub — Ambiente de Desenvolvimento
 
Última atualização: 11/09/2026
 
---
 
## Status atual
 
### ✅ Pronto
 
| Item | Detalhe |
|---|---|
| Claude Code | Instalação nativa no WSL, atualiza sozinho |
| PATH | `~/.local/bin` adicionado ao `~/.bashrc` |
| Plugins no Claude Code | 7 ativos, escopo `user` (ver abaixo) |
| MCP do GitHub | Conectado via PAT fine-grained, 45 tools |
| Repositório | Pasta `~/projetos/pet_hub` + repo no GitHub |
| `docs/architecture.md` | Criado. **Ponto 1 (stack) fechado em 24/08/2026** |
| Docker Desktop | Com WSL2 |
| Postgres | 16.15 validado, local via Docker Compose |
| Esqueleto Django | `django-admin startproject`, apps de domínio |
| Tailwind + HTMX | build via CLI, arquivos estáticos versionados no Git |
| pytest + GitHub Actions | CI verde no PR — `ruff check .` antes do `pytest` |
| Hook de pre-commit | `.githooks/pre-commit`: grep de segredo → ruff → pytest, barra commit vermelho |
| Neon | Projeto `pet-hub`, `aws-us-east-2`, plano Free |
| Sentry | Projeto Django, região US, só Error Monitoring, plano Developer |
| Render | Blueprint `pet-hub` → serviço `pethub-web`, plano Free, região Ohio |
| No ar | `/health/` responde 200 contra o Neon |
 
### 🔓 Destravado pela arquitetura — instalar agora
 
O ponto 1 fechou **Django 5 + HTMX + Tailwind + PostgreSQL 16+**, o que libera:
 
| Item | Escopo | Observação |
|---|---|---|
| `pyright-lsp` | `project` | Python confirmado. **`typescript-lsp` não é mais necessário** — não haverá frontend em TS |
| **Docker + Docker Compose** | máquina | Postgres local é obrigatório: com `ExclusionConstraint` no schema, a migration não roda em SQLite (`architecture.md` §2.4) |
| Extensão `btree_gist` no Postgres local | banco | Requisito da exclusion constraint de agenda |
 
### ⏳ Ainda bloqueado
 
| Item | Bloqueado por |
|---|---|
| Background Worker | **G35** — entra na E5, com a primeira tarefa agendada |
| Cloudflare R2 | vai junto com o worker |
| Monitor de uptime | — |
| Gateway de pagamento | Ponto 5 — critérios eliminatórios em `architecture.md` §9.3 |
 
### ❌ Removido da lista
 
- **`supabase`** — descartado como opção preferencial em 24/08/2026
  (`architecture.md` §9.6). Não instalar.
- **`vercel`** — era pressuposto de stack JS. Com Django, não se aplica.
- **Fluxo nativo do Neon** (`neon.ts`, `neon deploy`, driver serverless, MCP do Neon) —
  recusado por desenho, criaria caminho de deploy concorrente com o Render
  (`architecture.md` §13.8). Do Neon usa-se só a connection string direta.
---
 
## Ambiente local a montar (Fase 0)
 
```
Python 3.12+  ·  Django 5  ·  Postgres 16+ em Docker Compose
Tailwind (build via CLI)  ·  HTMX (arquivo estático, sem build)
```
 
Pontos de atenção já decididos em `architecture.md`:
 
- **Postgres local na mesma versão major da produção** (§2.4)
- **`CREATE EXTENSION btree_gist`** na inicialização do contêiner
- **Camada de serviços desde o primeiro commit** — `<app>/services.py`, sem `request` (§4.1)
- **UUID como identificador público** (§4.2)
- **UTC no banco** — não desligar o padrão do Django (§4.3)
---
 
## Plugins ativos no Claude Code
 
Todos no **escopo user** — valem em todos os projetos, ficam em `~/.claude/`,
não vão pro Git.
 
| Plugin | Marketplace | Função |
|---|---|---|
| `security-guidance` | oficial | Revisa cada mudança procurando vulnerabilidade |
| `commit-commands` | oficial | Fluxo de commit, push e PR |
| `pr-review-toolkit` | oficial | Agentes de review de pull request |
| `superpowers` | oficial | Pacote de skills de desenvolvimento |
| `voltagent-biz` | `voltagent-subagents` | Subagentes de negócio |
| `voltagent-core-dev` | `voltagent-subagents` | Subagentes de desenvolvimento |
| `voltagent-qa-sec` | `voltagent-subagents` | Subagentes de QA e segurança |
 
Os quatro últimos já existiam antes deste setup. **A revisar agora que a arquitetura
fechou**, com estes critérios:
 
1. **Sobreposição** — `voltagent-qa-sec` provavelmente duplica o que
   `security-guidance` + `pr-review-toolkit` já fazem. Dois revisores dizendo
   a mesma coisa dobram custo e ruído, não qualidade.
2. **Context cost somado** dos quatro, visível no painel `/plugin`.
3. **Uso real** — a aba **Installed** agrupa sob "Not used recently" o que não
   é usado há 2 semanas ao longo de 10+ sessões. Esse é o dado objetivo.
Nota: `voltagent-subagents` é marketplace de terceiro. Plugins executam código
com os seus privilégios, e a Anthropic não verifica o que vem de fora do
marketplace oficial.
 
## Plugins ativos no app do Claude (conta claude.ai)
 
| Plugin | Uso no Pet Hub |
|---|---|
| `engineering` | Arquitetura, code review, testing strategy, documentação |
| `product-management` | Spec de feature, roadmap, priorização de MVP |
| `design` | UX copy, acessibilidade, design system |
| `data` | Análise e visualização — métricas do marketplace mais adiante |
| `canva` | Pitch e apresentações (Sebrae, investidor) |
| `figma` | Design, se e quando houver arquivo de design |
 
São coisas diferentes dos plugins do Claude Code: estes ficam na conta e são
carregados como *synced plugins* em sessões do Cowork e da nuvem, somando
contexto. Não afetam sessões abertas no terminal.
 
Manter o conjunto enxuto importa porque cada plugin injeta as descrições das
suas skills no contexto a cada turno.
 
---
 
## Escopos de plugin — referência rápida
 
| Escopo | Onde vale | Vai pro Git? | Usar para |
|---|---|---|---|
| `user` | Todos os seus projetos | Não | Genérico: commit, review, segurança |
| `project` | Só este repositório | Sim (`.claude/settings.json`) | Específico: LSP, infra |
| `local` | Só este repo, só você | Não | Experimentos |
 
---
 
## Estratégia de uso do Claude Code (plano Pro)
 
> Ponto 10 da agenda de decisões, ainda em aberto — mas estas práticas valem desde já.
 
O plano Pro tem teto por janela de 5h e teto semanal, essencialmente com Sonnet. O
gargalo do projeto não é gerar código, é **revisar** — e num sistema que movimenta
dinheiro de terceiros, código não lido é passivo.
 
- **Planejar no app, executar no Claude Code.** Discussão de arquitetura consome muito
  contexto e não pesa na janela do terminal.
- **Contexto fixo em arquivo** (`CLAUDE.md` + `docs/`). Sessão que começa reexplicando
  o projeto paga o mesmo custo toda vez; contexto em arquivo se paga uma vez.
- **Sessões curtas e escopadas**, `/clear` entre tarefas. Uma tarefa = uma sessão =
  um commit revisável.
- **Avaliar Max na fase pesada de implementação** — na segunda vez que bater o teto
  semanal com trabalho real esperando.
- **Plan mode é trava, não pedido.** Entrar em plan mode antes de executar não é
  cortesia — é o que impede código de virar migration antes da decisão fechar
  (`architecture.md` §12.1).
- **Subagente só onde há julgamento** — configuração com teste objetivo não se
  beneficia, e cada subagente reconstrói o contexto do zero (`architecture.md` §12.1).

> **Nota sobre plugins:** o `superpowers` puxa subagente sozinho em boa parte dos
> fluxos. Em tarefa pequena, o preâmbulo *"não abra subagentes nesta sessão"* resolve
> sem precisar desativar o plugin.
---
 
## Máquina
 
- WSL (Ubuntu) no Windows, pelo terminal integrado do VS Code (Remote - WSL).
- Usuário Linux `thabata`, projeto em `~/projetos/pet_hub`.
- Node via nvm (v24 na época do setup) — usado só para o build do Tailwind.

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
- **Expira em ~21/11/2026.** Quando o MCP começar a falhar por autenticação,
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

### Variáveis de produção (Render)

| Variável | Origem |
|---|---|
| `DJANGO_SECRET_KEY` | gerada pelo Render (`generateValue: true`) — ninguém viu, ninguém vaza |
| `DATABASE_URL` | connection string **direta** do Neon (`sync: false`) |
| `SENTRY_DSN` | projeto Sentry, Django/US (`sync: false`) |
| `DJANGO_ALLOWED_HOSTS` | `.onrender.com` (`sync: false`) |
| `DJANGO_CSRF_TRUSTED_ORIGINS` | `https://*.onrender.com` (`sync: false`) |

⚠️ **Só `DJANGO_SECRET_KEY` usa `generateValue`.** Reconstruir o Blueprint (staging na
E5, §13.4) recria a chave sem tela de digitar nada — as outras quatro vêm de fora
(Neon, Sentry, domínio) e continuam `sync: false`.

⚠️ **Por que a string do Neon é a direta, não a `-pooler`:** o pooler é pgbouncer em
modo transação, e o psycopg 3 usa prepared statements — a combinação quebra de forma
intermitente (`architecture.md` §13.8).

## Frontend estático (Tailwind + HTMX)

Node só existe na máquina de desenvolvimento — a imagem de produção do Render é só
Python (`architecture.md` §13.9). `static/css/output.css` e `static/js/htmx.min.js` vão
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

## Os nove apps de domínio — fechado em 10/09/2026

```
agendamentos   catalogo   contas   financeiro   fornecedores
notificacoes   nucleo     pets     regioes
```

Três decisões sustentam o recorte:

- **`agendamentos` concentra §3.5–3.7** — disponibilidade e ocupação são a mesma
  pergunta. Por isso `models/` e `services/` são **pacotes**, não arquivos únicos.
- **`Endereco` mora em `contas`, não em `regioes`** — `architecture.md` §16.4 anonimiza
  perfil e endereço juntos na exclusão de conta, e `regioes` ficaria sem importar
  ninguém se o endereço fosse para lá.
- **`CustoFornecedor` mora em `fornecedores`, não em `financeiro`** — não participa da
  invariante de soma zero de `MovimentoFinanceiro` (`architecture.md` §14.2).

⚠️ **`nucleo` não aceita model concreto** — só abstrações compartilhadas.

## Git hooks

Hook de pre-commit versionado em `.githooks/pre-commit` (roda grep de segredo,
`ruff` e `pytest`, barra commit vermelho — para qualquer autor, Claude Code ou
terminal). O `core.hooksPath` é config local do clone, **não vem junto com o
repo** — cada pessoa roda uma vez:

```bash
git config core.hooksPath .githooks
```

**A ordem é do mais barato ao mais caro** *(24/09/2026, E3.x2)*: grep de
segredo no diff em stage → `ruff check .` → `pytest`. O CI roda o mesmo
`ruff check .` antes do `pytest`.

- **O ruff é só erro real:** `select = ["E9", "F"]` no `pyproject.toml` —
  sintaxe, import morto, variável sem uso, nome indefinido. **Sem isort e sem
  formatter, de propósito:** estilo não barra commit.
- **Clone de antes de 24/09 precisa reinstalar** —
  `.venv/bin/pip install -r requirements-dev.txt` traz o ruff. Sem ele, o hook
  para com a mensagem de como instalar, em vez de pular a checagem.

**Limitações conhecidas, não resolvidas agora:**

- **O hook testa a árvore de trabalho, não o stage.** Se o commit é parcial
  (`git add` de só parte das mudanças), o `pytest` rodou em cima de algo
  diferente do que foi de fato commitado. Resolver exige stash dentro do
  hook, que tem os próprios modos de falhar — fica como limitação
  conhecida.
- **`git commit --no-verify` pula o hook.** Documentado de propósito: numa
  madrugada com trabalho pela metade, a saída mais fácil é desabilitar o
  hook de vez — melhor que a pessoa saiba que `--no-verify` já resolve o
  bloqueio pontual sem precisar tocar em configuração.
- **Quando a suíte passar de ~10s**, o hook deixa de ser barato e a regra
  vira "hook roda subconjunto rápido, CI roda tudo". Não é agora.

---

## Deploy — como funciona hoje

```
push na main → CI (ruff, pytest) verde → Render → buildCommand (pip, collectstatic, migrate) → gunicorn
                         vermelho → não publica
```

**A porta do deploy é o CI** (`autoDeployTrigger: checksPass`, `architecture.md` §13.7):
commit da `main` sem check verde não chega à produção.

⚠️ **G37 tira o `migrate` do `buildCommand`** na E5 — vira passo controlado
(`preDeployCommand` ou manual), junto com o staging.

O `render.yaml` é **versionado no repositório**, e o Blueprint do Render lê a
configuração do GitHub — uma mudança nele **só vale depois do push**, não ao salvar
localmente.

**Os ~50s do primeiro acesso são o plano gratuito acordando, não bug** (G30).

---
 
## Próximo passo
 
**E1 — cadastros e catálogo.** Usar as skills `nova-entidade` e `guarda-de-escopo`
(`architecture.md` §12.2), e lembrar do **G34**.