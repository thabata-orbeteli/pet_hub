# Pet Hub — Orquestração: hooks, skills, subagentes, MCPs e modelos

> A estratégia de uso do Claude Code (`architecture.md` §12).

> ⚠️ **Vale o regime Max (§10)**: modelo de cada tarefa pelo `escolher_modelo` (§10.1), tarefas
> na fila (`docs/fila.md`), lista de parada e merge automático restrito. O `opusplan` (§1.1,
> §10.1) é o **fallback** se o Max não renovar.

---

## 1. Onde decidir × onde construir — e o teto

**A regra do `architecture.md` §12: planejar aqui, construir no Claude Code.**

⚠️ **Planejar no app não pesa na janela do terminal, mas pesa no teto do plano.** São duas
coisas diferentes:

| | O que é | Compartilhado? |
|---|---|---|
| **Janela de contexto** | o que a sessão enxerga agora | **não** — cada sessão tem a sua |
| **Teto do plano** | o limite de 5h e o semanal | ⚠️ **sim** — app e Claude Code, mesmo pool |

O ganho de decidir aqui: não sujar a janela do terminal, e não transformar
discussão em migration errada. Muda só o **quando** — conversa longa de manhã reduz o que
sobra para o Claude Code à noite.

### 1.1 Onde o plan mode entra

```
AQUI (app)      decide O QUÊ e POR QUÊ          → vira parágrafo em docs/
     ↓
CLAUDE CODE
  plan mode     decide COMO, com o código real  → Opus
     ↓ você aprova
  execução      escreve                          → Sonnet
     ↓
  hooks         pytest verde, sem segredo
  revisores     julgam contra o documento
```

**Plan mode é o único lugar onde o plano encontra o código que existe.** Daqui eu raciocino
sobre o `docs/arch/financeiro.md` §14, mas não sei que o `services.py` já tem uma função de recomposição.

⚠️ **No fallback (§10.1), é ele que liga o `opusplan`.** Sem plan mode, a sessão fica em Sonnet o tempo todo.

### 1.2 Os dois eixos são independentes — e confundi-los custa caro

Plan mode e modo de permissão são **momentos diferentes da mesma tarefa**, não alternativas:

| | O que é | Quando acontece |
|---|---|---|
| **Plan mode** | fase em que ele só lê e propõe | **antes** · não escreve, não pergunta nada |
| **Modo de permissão** | quanto ele pergunta enquanto escreve | **depois** do plano aprovado |

**Toda aprovação da fase de execução é repetição, não decisão.** A decisão foi aprovar o
plano, uma vez. Aprovar trinta escritas de arquivo depois disso não acrescenta julgamento —
só atrito. Foi essa constatação que motivou o §4.3.

---

## 2. O princípio: três instrumentos, não um

```
SKILL     age ENQUANTO escreve   →  "escreva assim"
AGENTE    age DEPOIS de pronto   →  "isso que você escreveu está errado aqui"
HOOK      age NA PORTA           →  "não passa"
```

| | Quando roda | Custo | Use quando |
|---|---|---|---|
| **Hook** | sozinho, sempre | **zero token** | a checagem é mecânica: `pytest`, grep de segredo, lembrete |
| **Skill** | quando o assunto aparece | contexto **todo turno** | é procedimento seguido **enquanto escreve** |
| **Subagente** | você chama | **uma janela por invocação** | precisa de **julgamento contra documento** |

> **A regra:** se dá para ser hook, seja hook. Se não, skill. Só vira agente o que exige
> ler um documento e formar juízo.

> ⚠️ **O teste de todo agente novo: qual documento ele citaria?** `revisor-financeiro` cita
> o `docs/arch/financeiro.md` §14. Um "backend-developer" citaria nada — só teria opinião. Foi por isso que os 100
> subagentes por cargo do VoltAgent saíram: **descrevem outro stack e começam frios**, e
> começar frio é vantagem para revisar e defeito para construir.

### 2.1 Onde os papéis realmente moram

| Papel | Onde existe |
|---|---|
| **PM / Produto** | app (`product-management`) + o `docs/produto.md`, que é o PRD. Braço no repo: `guarda-de-escopo` |
| **Arquiteto** | as conversas aqui — e o resultado são as 1.919 linhas do `architecture.md` |
| **Backend** | **a sessão principal**, com os docs e as skills. É quem constrói |
| **Frontend** | a mesma sessão — HTMX e Tailwind dentro do Django. UX vem dos mocks validados (`docs/mocks/`) + `docs/marca-identidade.md` |
| **QA** | hooks + skills + os revisores + TDD do `superpowers`. **Não é uma pessoa, é a rede** |
| **Segurança** | `security-guidance` (OWASP genérico) + `revisor-de-seguranca` (o que só este projeto tem) |
| **DevOps** | `docs/arch/hospedagem.md` §13 fechado; deploy automático do `main` |

---

## 3. Os 7 subagentes

Em `.claude/agents/`, escopo do repositório — versionados, revisáveis, e o Carlos e o
Rafael ganham os mesmos revisores.

| Agente | Cita | Modelo | Entra |
|---|---|---|---|
| **`revisor-de-codigo`** | **§4** (23 práticas) + convenções Django | sonnet | **E1** |
| **`revisor-de-testes`** | `docs/arch/financeiro.md` §14.2, `docs/arch/seguranca-lgpd.md` §16.1, `docs/arch/concorrencia-agenda.md` §10.6, `architecture.md` §4.23 | sonnet | **E1** |
| **`revisor-de-seguranca`** | **`docs/arch/seguranca-lgpd.md` §16** + `docs/arch/hospedagem.md` §13.7 | opus | **E1** |
| **`guarda-de-escopo`** | escopo: MVP, step 2, step 3 | sonnet | **E1** |
| **`revisor-de-agenda`** | `docs/arch/concorrencia-agenda.md` §10, `docs/arch/modelagem-dados.md` §3.5, `architecture.md` §4.19, §4.22 | opus | **E2** |
| **`revisor-financeiro`** | `docs/arch/financeiro.md` §14, `docs/arch/modelagem-dados.md` §3.6.7, `cancelamentos.md` §3 | opus | **E5** |
| **`revisor-de-notificacoes`** | `docs/arch/motor-notificacoes.md` §15, `notificacoes.md` | sonnet | **E6** |

**Desenho comum:** todos são `Read, Grep, Glob` — **nenhum escreve**. Revisor que corrige é
revisor que esconde o próprio achado. Todos mandam **ler o documento** em vez de repetir a
regra: repetir criaria uma segunda fonte da verdade, que envelhece em silêncio.

**Isolamento de contexto é o Explore nativo** do Claude Code — ele não carrega o `CLAUDE.md`,
e por isso sai mais barato que um agente do projeto para varrer o repositório.

**Formato de resposta fixo:** veredicto · achados com `[arquivo:linha]`, seção violada e
**falha concreta** · e um bloco **NÃO VERIFICADO**. *"Pode ter problema de arredondamento"*
não é achado; *"reserva de R$ 290 com 3 pets deixa 1 centavo órfão"* é.

### 3.1 ⚠️ A disciplina de uso importa mais que a lista

Com sete, o risco deixa de ser falta de cobertura e passa a ser **gastar sete janelas num
commit de duas linhas**.

| Situação | Quem chamar |
|---|---|
| Commit comum | `revisor-de-codigo` + `revisor-de-testes` |
| Toca permissão, dado pessoal ou segredo | **+** `revisor-de-seguranca` |
| Toca agenda, dinheiro ou notificação | **+** o revisor do domínio |
| Tarefa nova, em plan mode | `guarda-de-escopo` **antes** |

**Nunca todos.** Dois é o normal; quatro é o pico numa mudança de E5.

### 3.1.1 ⚠️ Quando NÃO chamar revisor

**Esta é a maior alavanca de tempo e de teto do projeto, maior que o modo de permissão.**
Dois revisores por commit são duas janelas a mais por commit, e o teto é compartilhado com
o app (§1).

**Pule os revisores em:**

- template e HTML
- CSS e classe de Tailwind
- migration de **um** campo, sem constraint
- renomeação, docstring, comentário
- ajuste de texto de interface

**Chame sempre em:** agenda, dinheiro, notificação, permissão, dado pessoal, constraint de
banco, qualquer coisa que envolva concorrência.

> **O critério é um só:** *o teste pegaria esse erro?* Se pega, o revisor é redundante — o
> hook já roda `pytest`. Se não pega, o revisor é a única rede.

> ⚠️ **Dois revisores por commit são duas janelas a mais por commit.** É o preço de "tudo
> revisado" — e é o que pode empurrar o Max para antes da E5. Se o teto apertar na E2, é
> isso, e é a rede funcionando.

---

## 4. Hooks, modo de permissão e skills

### 4.1 Hooks — zero token, rodam sempre

| Hook | Faz | Status |
|---|---|---|
| **pre-commit** | grep de segredo no diff → `ruff check .` → `pytest`; teste vermelho não commita | ✅ `.githooks/pre-commit` |
| **lembrete de etapa** | imprime a próxima tarefa da fila, com o modelo/esforço do `escolher_modelo`, e uma linha de regras na abertura da sessão | ✅ §4.2 · **lê a `docs/fila.md`** (§10) |

> O grep de segredo **não é um hook separado** — vive dentro do pre-commit, como primeiro
> passo, porque a ordem é do mais barato ao mais caro (`ambiente-desenvolvimento.md`).

### 4.2 Hook de lembrete de etapa

É **pré-requisito** do §4.3, não um conforto.

**O problema que ele resolve:** com `defaultMode` em `auto`, a sessão **abre pronta
para escrever**. Nada mais obriga a passar por plan mode. A chuva de aprovações estava
funcionando acidentalmente como lombada; tirando ela, precisa de outra.

> ⚠️ **Só no fallback (§10.1):** sem plan mode o `opusplan` não liga, ou seja, **o Sonnet
> planeja e escreve sem ninguém perceber** (§1.1). No regime Max o modelo vem do
> `escolher_modelo`, não do plan mode.

```
.claude/hooks/lembrete-etapa.sh     o script, versionado
.claude/settings.json               registra o hook em SessionStart
docs/fila.md                        a fonte: próxima tarefa, etapa, campos da tarefa
scripts/fila.py                     leitura da fila e das branches remotas (a do --proxima)
scripts/rodar_fila.py               escolher_modelo — a regra do modelo, importada pelo hook
```

**O que ele imprime** — curto, porque entra em toda sessão; o texto das regras mora aqui:

1. a **próxima tarefa `a fazer`** da `docs/fila.md`, na ordem física, com id, título e etapa
   — **pulando a que já tem branch `origin/tarefa/T-0xx-*`**, e com a linha
   *"Em PR / em andamento"* listando as puladas (§10.3). O hook faz
   `git fetch --prune` com prazo de 10 s; fetch que falha vira aviso e a checagem usa as refs
   que já tem. A branch em que a sessão está não conta — é a da própria tarefa;
2. o **modelo e o esforço que o `escolher_modelo` decide** para a tarefa, com o motivo, e
   sempre *"Rode /model {modelo} e /effort {esforço} antes do /proxima-tarefa"* — a mesma
   regra do `rodar-fila` (§10.1); o hook importa a função, não a copia;
3. se a tarefa for *"fechar …"*: **"⚠️ Fechamento de etapa: /code-review (a Thábata roda) +
   revisores do projeto"**, com o esforço alto e o revisor de domínio da E4 (`revisor-de-agenda`) e
   da E6 (`revisor-de-notificacoes`) (§10.6);
4. uma linha: *"Regras: plan mode · /clear entre tarefas · revisores §3.1.1 · parada §10.4 —
   claude/orquestracao-e-modelos.md"*.

Sem tarefa `a fazer` (fila vazia ou só `parado`), **avisa** e lista as paradas; tarefa sem
"Modelo / esforço" legível vira aviso de formato; erro de leitura, ou o `escolher_modelo` que
não importa, vira aviso, nunca traceback na abertura da sessão. Sem `docs/fila.md` (sessão
fora do repositório), sai quieto. Testes em `tests/test_lembrete_etapa.py`.

> ⚠️ **Hook em escopo de repositório, não de usuário.** A etapa é deste projeto, e assim o
> Carlos e o Rafael recebem o mesmo lembrete. Mesmo critério dos subagentes (§3).

### 4.3 Modo de permissão — `auto` + allowlist

> ✅ **O modo padrão é `auto`.** **O que segura é** o `deny` (abaixo), o pre-commit e o CI. O
> modo `auto` deixa um classificador decidir o que pedir; ele **não substitui** o `deny`, que
> vale antes dele. **`bypassPermissions` está descartado** (último parágrafo desta seção).
>
> ⚠️ **Duas regras de projeto acompanham o `auto`:** (1) o `deny` do §4.3 tem de valer **em
> `auto`** — conferido com `/permissions`, e se não valer a decisão cai; (2) **o merge de PR
> do MCP do GitHub passa pelo portão do merge** — um hook `PreToolUse`
> (`.claude/hooks/portao-merge.py`) que libera sem toque só tarefa `auto` e pergunta no resto
> (§10.5). Não é regra `ask`: regra de permissão não separa `auto` de `manual` (casa o nome
> da tool, não o PR), e **um hook que responde `allow` não vence uma regra `ask`** — testado
> em `claude -p`. Também testado: o `ask` do hook vence um `allow` de regra (o `allow` do
> `settings.local.json` não fura o portão).

> **O que é irreversível vai para `deny`. O que é repetitivo vai para `allow`.**

**Por que dá para desligar com segurança, e o argumento é específico deste repo:** o
pre-commit já barra segredo, erro de lint e teste vermelho; o CI já barra a `main`
(`autoDeployTrigger: checksPass`). **O prompt de permissão é uma versão pior de checagens
que já rodam sozinhas** — e checagem automática não cansa, enquanto a pessoa que aprovou
trinta prompts aprova o trigésimo primeiro sem ler.

#### Os dois escopos

Seguindo a tabela de escopos do `ambiente-desenvolvimento.md`:

| Arquivo | Escopo | Contém |
|---|---|---|
| `~/.claude/settings.json` | user, **fora do Git** | `defaultMode`, git genérico, `deny` de segredo e de destrutivo |
| `<repo>/.claude/settings.json` | project, **no Git** | `manage.py`, `pytest`, `ruff`, `npm`, `docker compose`, o hook do §4.2 e o `deny` do grupo **Banco** |

> ⚠️ **O grupo "Banco" do `deny` vai para o escopo de projeto, não para o de usuário.** Os
> comandos são deste repo (`manage.py flush`, `docker compose down -v`), e o arquivo vai pro
> Git: o time herda a mesma trava. Em escopo user ela protegeria só a máquina de quem a
> configurou. Segredo, irreversível e `--no-verify` ficam no escopo user.

> ⚠️ **Mesclar, nunca substituir, o `~/.claude/settings.json`** — ele já tem `model`,
> `effortLevel` e `modelSettings` (§10.1).

#### O que fica liberado

Escrita de arquivo · `pytest` · `ruff check` · `manage.py` (runserver, check,
collectstatic) · **`manage.py makemigrations`**, nas cinco formas do `manage.py` — gera
arquivo e só **lê** o histórico de migrations do banco do `.env`, sem escrever; a revisão da
migration é no PR (§10.4 item 1). **`makemigrations --update` fica em `ask`**: reescreve a
última migration do app, inclusive uma que já está na `main` · `npm run build` e `watch:css` · `docker compose up -d db` · o ciclo de git
(`status`, `diff`, `log`, `add`, `commit`, `push`, `switch`).

#### O que pergunta (`ask`)

| Item | Motivo |
|---|---|
| `manage.py migrate` e `seed_demo` — com `python`, `python3`, `.venv/bin/python`, `.venv/bin/python3` e `./manage.py` | **[D4]** rodam contra o banco que estiver no `.env`; com o `DATABASE_URL` do Neon, o seed cria superusuário em produção (`docs/status.md` §12 A10/A11) |
| `manage.py makemigrations --update` (e a forma abreviada, `--u…`) | reescreve a última migration do app, que pode já estar na `main` e aplicada; o PR só mostra o `sqlmigrate` das novas |
| **`git checkout` inteiro** | `git checkout <ref> <arquivo>` (e `git checkout <arquivo>`) sobrescreve o arquivo sem `--` |
| **`git restore` inteiro** | é o par do `switch` para arquivo — sobrescreve o working tree |
| **Edit e Write em `.claude/**`** | o portão do merge e as regras de permissão moram ali; a sessão que eles vigiam não os edita sem toque. Em `claude -p` vira recusa (testado) — e o `.claude/` já é lista de parada (§10.4) |
| **Edit e Write em `.githooks/**`** | o `pre-push` que recusa push na `main` e o `pre-commit` moram ali; mesmo motivo do `.claude/` (G85) |

> ⚠️ **O `ask` de `Edit(./.claude/**)` não protege contra script.** Edição em `.claude/`
> feita por um script Python rodado pelo Bash **não dispara** o `ask`. **A permissão é por ferramenta,
> não por caminho.** A proteção real de `.claude/` é **o PR e a revisão humana**.
> `ambiente-desenvolvimento.md`, *"Regra de segurança do projeto"*.

**Troca de branch é sempre com `git switch`** — `git switch main`, `git switch -c
tarefa/T-0xx-…`. O `switch` não aceita caminho, e as formas que descartam trabalho (`-f`,
`--force`, `-C`, `--discard-changes`) estão em `deny` **nas duas posições** — o git aceita a
opção depois do argumento (`git switch main -f`), e só a regra `git switch -f*` deixaria essa
forma cair no `allow`. **A opção longa abreviada também**: o git aceita prefixo
sem ambiguidade, então o `deny` usa `--f*`, que pega `--fo` e `--force-c`, e `--di*`, que pega
`--di`. `--detach` começa com `--de` e continua liberado. O `flush`/`sqlflush` do grupo
**Banco** cobre as mesmas cinco formas do `manage.py`.

> **Ficam fora, de propósito**: `git switch -m`, opções
> curtas agrupadas (`-df`); `git -C <dir> …`; caminho absoluto do interpretador,
> `python -m django`, `django-admin` e prefixo de variável (`DATABASE_URL=… python3 …`). Nenhum
> está em `allow` — caem no classificador do modo `auto`.

> ⚠️ **Por que o `checkout` inteiro, e não só a forma perigosa.** O Claude Code avalia
> **deny → ask → allow**, e a primeira regra que casa vence; o coringa é só `*`. Nenhuma regra
> separa `checkout <ref> <arquivo>` de `checkout <branch>` ou `checkout -b x`. E só tirar do
> `allow` não faz perguntar: **no modo `auto`, comando sem regra vai para o classificador.** O
> que precisa perguntar tem de estar em `ask`. Teste: `tests/test_permissoes_claude.py`
> (emula o matcher; a conferência no Claude Code é o `/permissions`).

#### O que vai para `deny`, e por quê

| Grupo | Itens | Motivo |
|---|---|---|
| **Segredo** | `.env` pelo Read e pelas vias de Bash (`cat`, `grep`, `head`, `env`, `printenv`) | regra do projeto: *chave que apareceu em qualquer output é chave queimada* |
| **Irreversível** | `rm -rf`, `git push --force`, `git reset --hard`, `git clean -fd`, `git rebase`, `sudo` | perda sem recuperação |
| **Banco** | `manage.py flush`, `sqlflush`, `docker compose down -v`, `docker volume rm`, `psql` | apaga dado de desenvolvimento, e `psql` escapa do ORM |
| **Burla a rede** | `git commit --no-verify` | ver abaixo |
| **Desliga os git hooks** | `git *config *ooks*ath*` — uma regra só: o `*` depois do `git` pega opção global antes do `config` (`-C`, `--git-dir=`, `--work-tree=`), e `ooks*ath` pega a chave com maiúscula misturada (a chave do git não diferencia maiúscula) —, e **Edit e Write em `.git/**`** (o `.git/config` guarda o `core.hooksPath`) | sem o `.githooks/` ligado o `pre-push` não recusa push na `main` — e na nuvem não há o `deny` do escopo user (G85). Custo aceito: nega também comando inofensivo com essas palavras (`git log --grep "config hooksPath"`). O que ainda escapa é o G96 |
| **Merge por fora do portão** | `gh pr merge`, **`gh api` inteiro**, push com destino `main` (`origin main`, `* main`, `+main`, `*:main`, `*:refs/heads/main`), `git push --no-verify`, e as tools do MCP que commitam direto (`push_files`, `create_or_update_file`, `delete_file`) | passariam por fora do portão do merge (§10.5) — `gh api -X PATCH …/git/refs/heads/main` move a `main` sem push. Escopo de projeto. O padrão de comando é lombada — `git push` sem argumento estando na `main` escapa dele; **quem fecha é o `pre-push`** (abaixo) |
| **Escrever nas issues como a Thábata** | `gh issue*`, `gh label*` e as tools do MCP `issue_write`, `add_issue_comment`, `update_issue_comment`, `sub_issue_write` | as sessões rodam na conta dela, e o `rodar-fila.sh` trata como dela o texto dessa conta: uma sessão que abrisse uma issue `aplicar` ou respondesse uma `decisão` estaria dando ordem a si mesma. **Ler continua liberado** (`issue_read` do MCP); nenhuma sessão lê issue pelo `gh` — o script entrega a resposta e o pedido no prompt. Quem abre, comenta e fecha issue é o script, que roda fora do Claude Code |

> ✅ **Push direto na `main`: fechado pelo `.githooks/pre-push`**. O
> hook recusa todo push cuja ref remota é `refs/heads/main` — qualquer grafia do comando,
> inclusive `git push` sem argumento estando na `main` e apagar a `main`. A `main` só
> recebe código pelo merge de PR, que passa pelo portão do merge (§10.5). Saída de
> emergência é `git push --no-verify` **no seu terminal**; para o agente está em `deny`.
> Vale em todo clone com `core.hooksPath` = `.githooks` (`ambiente-desenvolvimento.md`,
> *"Git hooks"*). Testes em `tests/test_pre_push.py` (push para a `main` recusado; push de
> branch de tarefa passa, como controle).

> ⚠️ **Riscos aceitos até o piloto** *(G50)*. O
> portão roda com `python3 -I` (nada da pasta do repositório entra no `sys.path`), mas tudo
> isto é trava **do lado do cliente**, na mesma máquina e na mesma conta do GitHub da sessão
> vigiada:
>
> - **o `deny` é contornável pelo terminal** — `bash -c`, `curl` com o token do `gh`, um
>   `sed -i` no próprio portão. Ele é lombada contra engano, não muro contra má-fé;
> - **correção planejada:** um **fine-grained PAT só para as sessões, sem permissão de
>   issues** (nem de merge), separado da conta que o script usa para ler e escrever issues;
> - **proteção da `main` no servidor exige GitHub Pro** quando o repositório é privado (público, é
>   grátis). **Alternativa no privado:** o `rodar-fila.sh` confere, antes de rodar, se todo commit da `main` veio de PR
>   mergeado — e para se não veio.
>
> Os dois estão no **G135** (`docs/architecture.md` §7). A versão "mais forte" (portão em `~/.claude/`) **não**
> foi feita: o terminal do agente alcança o arquivo do mesmo jeito.

> ⚠️ **Hook que estoura o `timeout` NÃO bloqueia** *(testado em `claude -p`)*.
> Com um hook dormindo além do `timeout`, o Claude Code seguiu o fluxo normal: **uma regra
> `allow` liberou** a ferramenta, e **no modo `auto`, sem regra, o classificador liberou**.
> Por isso o portão tem **prazo total próprio de 30 s** (`signal.alarm`), bem abaixo dos
> 180 s do `timeout` registrado, e ao estourar sai com `exit 2`. A variável
> `PORTAO_PRAZO_TOTAL` só encurta esse prazo (os testes usam), nunca o estica.

> ⚠️ **A conferência real da tool de merge do MCP em modo `auto`**. O que foi
> testado em `claude -p` usou a ferramenta `Bash` no modo padrão: hook `allow` sem regra
> libera; hook `ask` vence uma regra `allow`; regra `ask` vence hook `allow`. **O primeiro
> merge `auto` real depois do PR #29 — já sem a linha `mcp__github__merge_pull_request` no
> `.claude/settings.local.json` — é a conferência** de que o portão libera a tool do MCP no
> modo `auto`. Se ela pedir toque ou recusar, a regra deste §4.3 está errada e volta para a
> Thábata. Não espera o G135.
>
> ⚠️ **Conferência do merge `auto` pelo portão ainda pendente — refazer após o PR de progresso
> do rodar-fila.** A primeira tentativa (issue #30) não chegou ao portão, sem deixar log. O PR
> de progresso (linhas por etapa, log gravado na hora, `Closes #N`) vem antes, para a próxima
> tentativa mostrar **o que o portão decidiu**.

> ⚠️ **`deny` barra o agente, não você.** Você tem terminal: se precisar de um force-push,
> faz na mão. O que não se quer é isso acontecendo no meio de uma execução automática que
> ninguém está olhando.

> ⚠️ **`--no-verify` está no `deny`.** O
> `ambiente-desenvolvimento.md` o documenta como saída de emergência consciente numa
> madrugada com trabalho pela metade — e deve continuar sendo **sua** saída, não algo que o
> agente encontra sozinho quando um teste incomoda.

> ⚠️ **A trava do `.env` por Bash é leaky** — variação de shell escapa do padrão. A proteção
> de verdade continua sendo `.env` fora do Git mais o grep do pre-commit. O `deny` é lombada,
> não muro.

#### Sequenciamento

**O hook do §4.2 entra antes ou junto.** Sem ele, troca-se atrito por esquecimento.

**E `--dangerously-skip-permissions` está descartado** — não por princípio genérico, mas
porque em bypass nada impede um `cat .env` ou um `manage.py shell` imprimindo a connection
string do Neon, e o grep do pre-commit olha o **diff**, não a saída do terminal.

### 4.4 Skills — "já nasce assim"

| Skill | Faz | Etapa |
|---|---|---|
| **`nova-entidade`** | model novo nasce com UUID público, UTC, snapshot (§4.7), três estados (§4.9) | **E1** |
| **`migration-segura`** | migration nasce com índice parcial, `DEFERRABLE`, sem operação destrutiva | **E1** |
| **`tarefa-do-worker`** | tarefa do motor nasce idempotente, com sinal de vida e alerta (§4.23) | **E4** |

> ⚠️ **`migration-segura` não revisa, ela molda** — por isso não leva o prefixo `revisor-`.
> **Prefixo `revisor-` fica só para agente.**
>
> ⚠️ **LGPD não tem skill — fica com o `revisor-de-seguranca`.** LGPD é julgamento sobre o
> que já existe, não instrução de escrita.

---

## 5. MCPs — hoje só o GitHub

| MCP | Etapa | Decisão |
|---|---|---|
| **GitHub** | já | ✅ ⚠️ o PAT expira **12/02/2027** (gerado em 14/11/2026, 90 dias) — renovar na semana anterior e refazer o MCP |
| **Asaas** (`https://docs.asaas.com/mcp`) | **E5** (step 2) *(o Asaas é candidato, não escolhido — `docs/arch/roadmap.md` §9.3)* | ✅ MCP de **documentação** — endpoints e schemas de split e subconta. Antídoto contra API inventada. Desinstalar depois. ⚠️ Sandbox só |
| **Sentry** | **E6** | ✅ quando houver erro real para triar |
| **Neon** | E1/E5 | ⚠️ prefira a **CLI** — mesma capacidade de branch, sem custo de contexto |
| **Browser** | E3 | ⚠️ teste Playwright **no repositório**, não MCP |
| **Postgres · Render · docs de Django** | — | ❌ `psql`, dashboard e o treino já resolvem |

---

## 6. Modelos e intensidade

### 6.2 Por etapa

| Etapa / trabalho | Modelo | `/effort` |
|---|---|---|
| App do Claude — arquitetura, trade-off, doc | Opus | alto |
| **E0** fundação, deploy, CI | Sonnet | `medium` |
| **E1** cadastros e catálogo | Sonnet | `high` |
| ⚠️ **E2** agenda e concorrência | **Opus** | `xhigh` |
| **E3** busca e reserva, telas | Sonnet | `high` |
| **E4** vagas, fila e custos | Sonnet · Opus no rateio | `high` |
| ⚠️⚠️ **E5** dinheiro | **Opus** | `xhigh` |
| ⚠️ **E6** motor de notificações | **Opus** | `xhigh` |
| **E7** endurecimento e LGPD | Opus no isolamento, Sonnet no resto | `high` |
| Bug que já resistiu a uma tentativa | Opus | `xhigh` |

⚠️ **`opusplan` não cobre E2, E5 e E6** — ali o Opus precisa ficar **na execução**, não só
no plano. É `/model opus` explícito, sessão inteira.

**Por que essas três:** têm a mesma assinatura — **erro que não aparece na tela**.
Constraint mal escrita agenda dois banhos na mesma van; split mal recomposto some com
dinheiro de terceiro; varredura não idempotente manda a mesma mensagem quinze vezes.
**Nenhum deles quebra teste** — então o argumento do `opusplan` ("erro de plano passa no
teste, erro de implementação quebra: o Sonnet executa porque o teste pega") não se aplica, e o
hook do §4.2 avisa isso na abertura da sessão.

### 6.3 Intensidade

| Nível | Quando |
|---|---|
| `low` / `medium` | mecânico: renomear, template, migration de um campo |
| `high` | **padrão** |
| `xhigh` | dinheiro, concorrência, motor de tempo, bug reincidente |
| `max` | **uma sessão só**, quando `xhigh` já falhou |
| `ultracode` | ⚠️ evitar — come o limite |

### 6.4 O que não usar

**Fable** (o gargalo é revisão, não raciocínio de fronteira) e **contexto de 1M** (no
Pro exige créditos; sessão que precisa de 1M devia ter sido três).

### 6.5 Orçamento de tokens

O que entra em **toda** sessão é pago em toda requisição — por isso fica curto:

- **`CLAUDE.md`** só com as regras do agente e o mapa dos documentos; o produto mora em
  `docs/produto.md`, lido sob demanda;
- **hook de abertura** com 4 linhas (§4.2); **pytest** com `-q --tb=short --no-header` no
  `scripts/testes-da-mudanca.sh` e no pre-commit (o CI segue com a saída inteira);
- **leitura negada** para gerado, lock, planos antigos e a fila arquivada (§4.3); **revisores**
  leem só a seção citada (Grep + Read com offset/limit); varredura é com o Explore nativo (§3);
- **a fila** é lida uma tarefa por vez — `scripts/fila.py --proxima` / `--tarefa T-0xx` (§10.3);
- **`/auditar-tokens`** (`scripts/uso_tokens.py --auditoria`): uso por dia × modelo × origem e
  o tamanho do que entra em toda sessão, comparado com a medição anterior.

---

## 8. ⚠️ Onde o projeto mora

**O Pet Hub vive em `~/projetos/pet_hub`, dentro do WSL. O backup é o GitHub.**

> ⚠️ **Nada do projeto na pasta `OneDrive - jumplabel.com.br`.** Dois motivos: OneDrive
> sincroniza arquivo a arquivo e corrompe `.git`; e é o **tenant do empregador** — código,
> custo e modelo de receita da Pet Hub lá embaralham a fronteira entre o CLT e a startup.
> ⬜ **Pendente: esvaziar aquela pasta** depois de confirmar que nada exclusivo mora nela.

> ⚠️ **Consequência prática:** a ponte de arquivos do app do
> Claude (sessão na nuvem → máquina) alcança apenas o lado **Windows** do computador
> `jump` — `Documents`, `Downloads`, `OneDrive`, `AppData`. O WSL é outro filesystem e **não
> aparece**. Portanto **nenhuma sessão da nuvem escreve no repositório nem no
> `~/.claude/`**: quem aplica mudança de arquivo é sempre o Claude Code. Daqui saem o
> parágrafo e o conteúdo; de lá sai o commit.

**O Git é a fonte da verdade. O Project é onde a gente discute e escreve.** Decisão fechada
aqui vira commit **na mesma noite** — senão o Claude Code planeja contra documento velho, e
isso é falha silenciosa da família do §4.23: ele não erra, ele acerta a coisa errada.

---

## 9. O calendário

O andamento está em `docs/status.md`; a próxima tarefa, em `docs/fila.md`. O modelo por etapa
está no §6.2 e os MCPs por etapa, no §5.

---

## 10. Regime Max

> **A Thábata aprova o plano e o PR, não cada ação.** Dentro de uma tarefa o agente executa
> sem pedir licença; nas bordas — o plano antes, o PR depois, e a lista de parada (§10.4) no
> meio — a decisão continua dela.

**O que muda:** o modelo padrão (§10.1), os revisores deixam de ser opcionais (§10.2), o
trabalho passa a vir de uma fila (§10.3), e há uma lista do que **para e pergunta** (§10.4).
**O que não muda:** pre-commit, CI, plan mode por tarefa, a disciplina do §3.1.1 e os
`deny` do §4.3.

### 10.1 Modelo e esforço

| | Padrão |
|---|---|
| Sessão comum | o que o **`escolher_modelo`** (`scripts/rodar_fila.py`) decidir para a tarefa — a mesma regra do `rodar-fila` (tabela abaixo); o hook do §4.2 imprime o `/model` e o `/effort` |
| **E2, E5, E6** e o **rateio da E4** | `opus` · **`xhigh`, a sessão inteira** (§6.2) — vem do campo *Modelo / esforço*, que sobe o Opus |
| Bug que já resistiu a uma tentativa | `opus` · `xhigh` |
| `max` | uma sessão só, quando `xhigh` já falhou |

> ⚠️ **Fallback, se o Max não renovar:** `"model": "opusplan"` e `"effortLevel": "high"` no
> `~/.claude/settings.json` — o Opus planeja (plan mode) e o Sonnet executa; **não cobre E2, E5
> e E6** (`/model opus` a sessão inteira, §6.2). Fila, lista de parada e revisores valem igual.

#### Modelo no `rodar-fila` — o mais econômico que for seguro

> ✅ **Princípio:** o padrão é sempre o **mais econômico que for seguro**, decidido pelo
> **script**, sem depender de a Thábata marcar cada tarefa. **Opus só quando a classificação
> da tarefa exigir.** Quem garante o "seguro" é o portão, não a escolha do modelo.

*Por quê:* uma linha em `docs/status.md` (issue #36) rodou em `claude-opus-5-5` — a
`aplicar` não passava modelo, e valia o padrão do `claude`.

O `scripts/rodar_fila.py` (`escolher_modelo`) decide, e o log e o comentário *"rodando"* da
issue dizem o modelo, o motivo e se a trava está ligada. **O script nunca passa `opusplan`**:
no `claude -p` não há plan mode (§1.1), e `opusplan` seria Sonnet sem ninguém saber.

> ✅ **Na dúvida, o mais restritivo.** Tarefa sem `Tipo` (ou com um que não existe) roda em
> **Opus, sem merge sem toque**; a `aplicar` tem os `Tipo:` de **área**; o Sonnet de código
> fica em `medium`, e o Opus em `high` — salvo quando o campo da tarefa pede mais.

| Trabalho | Modelo | Esforço |
|---|---|---|
| Tarefa **sem `Tipo`**, ou com `Tipo` que não existe (ou sem crase) — **merge manual** | **`opus`** | `high`; `xhigh`/`max` se o campo *Modelo / esforço* pedir |
| Merge `manual` · revisor de agenda, financeiro, notificações ou segurança | **`opus`** | `high`; `xhigh`/`max` se o campo pedir |
| `opus` no campo *Modelo / esforço* — o campo só sobe, nunca desce: `sonnet` declarado onde a regra manda Opus continua Opus; `opusplan` não conta | **`opus`** | `high`; `xhigh`/`max` se o campo pedir |
| Código `auto` (`Tipo` `código`) | **`sonnet`** | `medium`; `high` se o campo *Modelo / esforço* pedir `high` ou mais |
| Documento (`Tipo` `documento`) | **`sonnet`** | `medium` |
| Issue `aplicar` sem linha `Tipo:`, ou `Tipo: documento` | **`sonnet`** | `medium` |
| Issue `aplicar` · `Tipo: código` | **`sonnet`** | `medium` |
| Issue `aplicar` · `Tipo:` `agenda`, `financeiro`, `notificações` ou `segurança` — **merge manual** | **`opus`** | `high` |
| Issue `aplicar` · `Tipo:` que não existe, ou com texto a mais | **não roda** — o script comenta pedindo a correção | |
| Issue `decisão` | herda a regra da tarefa | |

**Quem garante o merge manual é o portão, não o modelo.** O `.claude/hooks/portao-merge.py` lê
o `Tipo` e os `Revisores` na fila da `main` no GitHub e o `Tipo` no corpo **e em todos os
comentários** da issue `aplicar` — não depende do que o script passou para a sessão. E, por
cima, toda sessão em Opus abre com `RODAR_FILA_MERGE_MANUAL=1`, que o portão respeita mesmo se
o texto da issue mudar durante a sessão. Na `aplicar`, a linha mais restritiva vence: área >
`código` > `documento`; a linha vale com marcação de markdown na frente (`- Tipo: agenda`,
`## Tipo — agenda`, `| Tipo | agenda |`), e **leva exatamente um valor aceito** — texto a
mais no valor (`Tipo: código — agendamento`, `Tipo: documento e financeiro`) é `Tipo` que não
existe: o script para e comenta, e o portão pergunta.

**O `Tipo` liga a trava.** O campo (`documento` · `código`) é preenchido por quem escreve a
tarefa (`docs/fila.md`, *Formato*); na `aplicar` é uma linha `Tipo:` no corpo, **sem label** (o
corpo passa pela conferência de edição, a label não), e **sem a linha vale `documento`**.

- **A trava pega a incoerência:** tarefa declarada documento (`Tipo` `documento`, ou a
  `aplicar` sem `Tipo:` / com `Tipo: documento`) roda com `RODAR_FILA_SO_DOCUMENTO=1`, e o
  portão do merge **não libera sem toque** PR que traga qualquer arquivo que não seja `.md` em
  `docs/` ou `claude/` — fica para o merge manual. Tarefa de código segue o portão de sempre.
- **Sonnet que para ou falha não é repetida em Opus.** A rodada para e registra no log e na
  issue *"rodou em sonnet · … — não repete em Opus"*.
- **Riscos que a trava não cobre** (o portão segura erro, não uma sessão que tente
  contorná-lo): G135, itens 7 e 9.

#### 10.1.1 Testes só do que mudou

A sessão roda **`scripts/testes-da-mudanca.sh`**, nunca o pytest direto. Quem decide é o diff
(`scripts/so_documento.py`), não a sessão: se **todo** arquivo alterado na branch (mais o que
não foi commitado) é **`.md` em `docs/` ou `claude/`**, a suíte é pulada e rodam as
verificações de documento — hoje, a conferência da `docs/fila.md` (`python3 scripts/fila.py
--conferir docs/fila.md`), que é lida por código. **Qualquer outro arquivo** — `scripts/`,
`tests/`, `.claude/`, `.githooks/`, config, código, um `.html` em `docs/mocks/`, o `CLAUDE.md`
— roda a **suíte completa**. O pre-commit usa o mesmo critério sobre o stage.

> ✅ **O CI não muda:** roda a suíte completa em todo PR e todo push na `main`, sem filtro de
> caminho, e o portão continua exigindo o check `test` verde. *Por quê:* uma
> linha de `docs/status.md` rodou a suíte inteira na sessão — 10 min — para nada.

### 10.2 Revisores

Valem o **§3.1** e o **§3.1.1**, sem mudança: dois é o normal, quatro é o pico, e se o teste
pegaria o erro o revisor é redundante. **O preâmbulo *"não abra subagentes nesta sessão"*
não é o padrão** — existe para tarefa pequena, como escolha explícita.

### 10.3 A fila — `docs/fila.md`

`docs/fila.md` é a **fonte das tarefas**. A sessão não inventa o que fazer: pega a próxima.
Cada tarefa tem:

| Campo | Conteúdo |
|---|---|
| **id** | `T-001`, `T-002`… — nunca reaproveitado |
| **etapa** | `E3.5`, `E4`… |
| **modelo / esforço** | herdado do §10.1, salvo exceção escrita |
| **revisores** | os que o §3.1 manda para esta tarefa |
| **objetivo** | uma frase |
| **referência** | documento + seção — a regra vive lá, não aqui |
| **pronto quando** | **testes + tela** — etapa não fecha sem tela (`docs/arch/telas.md` §17) |
| **para se** | condições específicas da tarefa, além da lista do §10.4 |
| **merge** | `auto` ou `manual` (§10.5) |
| **status** | `a fazer` · `em andamento` · `feito` · `parado` |

**O ciclo de cada tarefa:**

```
git switch main → git pull --ff-only → pega a próxima: scripts/fila.py --proxima (só ela,
pulando a que tem branch remota) → git switch -c tarefa/T-0xx-… → push da branch vazia →
plan mode da tarefa (guarda-de-escopo antes) → executa → testes da mudança → revisores
aplicáveis → commit → push e PR para a main → arquiva a tarefa (scripts/fila.py --arquivar
T-0xx '#N') → commit e push → próxima
```

**A sessão não lê a `docs/fila.md` inteira** *(04/12/2026)* — ~18 mil palavras, contra ~900 do
bloco de uma tarefa. `python3 scripts/fila.py --proxima` faz o `git fetch`, pega a primeira
`a fazer` na ordem física sem branch remota e imprime só o bloco dela, com a linha das puladas e
o aviso de dependência pulada (*"não comece"*); `--tarefa T-0xx` imprime só aquela, com os
mesmos avisos — é o que o `/proxima-tarefa T-0xx` e o `/proxima-tarefa-fila` usam. O hook do
§4.2 lê pelo mesmo código. Editar a entrada da tarefa é ler só o trecho dela (Grep + Read com
offset/limit).

Troca de branch é sempre com `git switch` (§4.3).

**Push imediato: a branch remota é o "em andamento"**. A branch da tarefa
é publicada **vazia, logo depois de criada**. O status da fila não serve para isso: o `feito`
escrito na branch só chega à `main` com o merge, e escrever `em andamento` na `main` quebraria
o fluxo de uma branch por tarefa (merge na `main` é deploy). Sem a branch remota, uma tarefa com
PR aberto continua `a fazer` na `main`, e outra sessão a refaz. Por isso
`origin/tarefa/T-0xx-*` = tarefa com dona: o `/proxima-tarefa` e o hook do
§4.2 pulam essas tarefas e dizem quais pularam, e a sessão para se a escolhida depender de uma
pulada. Só `git fetch` e as branches remotas, sem `gh`. Só contam tarefas `a fazer` /
`em andamento` na fila, porque branch de tarefa terminada pode sobrar no origin — PR fechado
sem merge (a `T-054-allowlist-ask`) ou branch antiga. Tarefa abandonada volta para a
fila apagando a branch dela no origin.

**O merge do PR apaga a branch**: "Automatically delete head branches" ligado no
GitHub. O `feito` chega à `main` no mesmo merge que tira a branch do origin — sem janela em que
a tarefa pareça livre sem estar.

`/clear` entre tarefas — uma tarefa, uma sessão, um commit (§4.2). **A fila nasce vazia**:
as tarefas saem das pendências do `docs/architecture.md` §7 e das lacunas dos documentos, depois que
a Thábata as ordenar. Prioridade de produto é dela, não do agente.

### 10.4 Lista de parada — para e pergunta, não decide sozinho

1. **Migration — não para.** `makemigrations` está liberado (§4.3): gera arquivo e só lê o
   banco; `makemigrations --update`, `migrate` e `seed_demo` continuam em `ask`. A revisão é no PR: o corpo leva o `sqlmigrate`
   de cada migration nova, na seção "Migrations", e **todo PR com migration é merge manual** —
   o portão pergunta por `migrations/` (§10.5).
2. **Dinheiro** — código que calcula ou exibe valor de dinheiro (total, retenção, estorno,
   resultado) e, no step 2, o gateway. **Para quando os documentos não decidem a regra** (o
   *"decida e registre"*, item c, §10.4.1). Com a regra escrita nos documentos, segue, com
   `revisor-financeiro` e merge manual.
3. **Dependência nova** — para, **salvo quando a própria tarefa a nomeia** (ex.: `django-q2`
   na T-021). Nomeada, segue, e o PR é merge manual — o portão pergunta por
   `requirements*.txt`.
4. **Mudança em `.claude/`, `.githooks/` ou `.github/`** — para sempre. **`settings.py` e
   `render.yaml`** — para, salvo quando a tarefa os nomeia; nomeados, segue com merge manual.
5. **Tarefa que contradiz um documento** — o documento vence, e a contradição é decisão dela.
6. **O mesmo teste falhando depois de duas tentativas de correção.**

> **Parar é registrar:** a tarefa vira `parado` na fila, com o motivo em uma linha, e a
> sessão passa à próxima tarefa que não dependa dela. Perguntar e ficar esperando bloqueia a
> fila inteira.

#### 10.4.1 Decida e registre, com limite

O outro lado da lista de parada: o que **não** está nela o agente decide sozinho, e deixa
escrito.

> Quando houver mais de uma opção boa, pergunte se a escolha (a) vai ser a base de outra
> tarefa (formato de dado, contrato de serviço, modelo), (b) muda o que o usuário vê ou a
> regra de produto, (c) toca agenda ou dinheiro, ou (d) está na lista de parada. Nesses
> casos, pare e pergunte. Nos demais, escolha a recomendada, siga e registre em "Decisões
> tomadas" no PR, com a alternativa descartada em uma linha.

O texto vive também no `.claude/commands/proxima-tarefa.md`.

#### 10.4.2 Sem supervisão — `scripts/rodar-fila.sh`

O script roda a fila com a Thábata fora do terminal, **uma sessão `claude -p` por vez, nunca
duas** (`claude/ambiente-desenvolvimento.md`, *"Fila sem supervisão"*). Nesse modo:

- **parar não é esperar:** a tarefa vira `parado` **na branch dela** (commit e push), e a
  pergunta vira uma **issue `decisão`** no GitHub — título *"T-0xx · {pergunta curta}"*,
  contexto em 2–3 linhas, opções numeradas, recomendação. A branch fica no origin, e as
  tarefas que dependem dela são puladas, com o motivo;
- **resposta na issue** (comentário da Thábata depois da última mensagem do script) → a
  próxima rodada abre uma sessão que aplica a resposta na branch da tarefa, volta o status
  para `a fazer` e **segue a tarefa até o PR**; o script comenta *"aplicado em {commit}"* e
  fecha. Resposta ambígua: o script pergunta na issue e a deixa aberta;
- **issue `aplicar`** — o corpo é um pedido da Thábata; o script aplica numa branch
  `aplicar/issue-N-…` e abre o PR (`manual` se tocar a lista de parada, `auto` se não).
  **O PR leva `Closes #N`, e quem fecha a issue é o merge**, automático pelo
  portão ou manual. A sessão é avisada no prompt. Se o corpo vier sem a linha, o script a
  acrescenta. Se o merge sair e a issue não fechar, o script fecha e diz por quê. O script
  comenta na issue no **início** (*"rodando"*) e no **fim** (merge, PR esperando, parada ou
  interrupção, com o motivo). Esses comentários levam a marca `<!-- rodar-fila andamento -->`
  e não contam como pergunta nem como resposta. **A parada de uma `aplicar` é a pergunta
  comentada na própria issue** (`ambigua`), e a issue fica aberta: não existe issue
  `decisão` para `aplicar`. Uma `aplicar` que devolve `parado` para a rodada com erro, e a
  issue também fica aberta. PR de tarefa da fila não leva `Closes`, porque não tem issue de
  origem;
- **sem plan mode interativo:** o guarda-de-escopo continua antes, e o plano vai no corpo do
  PR, na seção "Plano". **Migration não para** (§10.4 item 1): `makemigrations` está liberado,
  o `sqlmigrate` de cada migration nova vai no corpo do PR e o merge é manual. O `migrate`
  continua `ask` — em `claude -p`, recusa —, e o pytest cria o banco de teste sozinho;
- **só vira prompt texto escrito pela conta `thabata-orbeteli`** — a resposta da issue
  `decisão` e o corpo da issue `aplicar` — **e não editado por nenhuma outra conta**
  (conferido pelo GraphQL do GitHub, `editor` e `userContentEdits`, na mesma leitura de que
  sai o texto aplicado). Editado por outra conta (ou por conta apagada): o script recusa,
  comenta na issue e segue. O `gh` tem de estar autenticado nessa conta, senão o script não
  roda. Os comentários do próprio script levam a marca `<!-- rodar-fila -->`.

### 10.5 Merge com um toque — restrito

> ⚠️ **Até o piloto** *(09/12/2026, Thábata — `PRE_PILOTO` no portão e no
> `scripts/rodar_fila.py`)*: revisor de **agenda, notificações ou segurança** não leva mais ao
> merge manual, e os módulos de agenda, notificações, contas, região, fornecedor e o Admin
> saem da lista de parada por caminho; a sessão em Opus só abre como merge manual se a
> tarefa tiver Merge `manual`, `revisor-financeiro` ou Tipo inválido. **Continuam
> perguntando:** migration, dependência, infra, regras do agente e **dinheiro**
> (`revisor-financeiro`; `financeiro/`, `catalogo/services*`, `catalogo/models*`,
> `nucleo/parametros*`). A revisão humana dessas etapas é a do fechamento (T-047, T-049,
> T-051). ✅ **Desligado (`False`) na T-043, 19/12/2026**, antes do teste com o Studio. A variável
> `PORTAO_FORA_DO_PRE_PILOTO=1` só deixa o portão mais restrito (os testes usam).
> A rodada do `rodar-fila` tem **4 sessões** por padrão (`-n`), para o gasto ficar sob controle.

> ✅ **Merge sem toque nas tarefas `auto`, até o oficial (G50).** A tool de merge não está no
> `ask`: quem decide é o **portão do merge**, um hook `PreToolUse` registrado no `.claude/settings.json`
> (`.claude/hooks/portao-merge.py`). Ele **libera sem perguntar** só quando tudo vale:
>
> - a branch é `tarefa/T-0xx-*` com **Merge `auto`, `Tipo` `documento` ou `código` e sem
>   revisor de agenda, financeiro, notificações ou segurança na fila da `main` lida no
>   GitHub** (sem `Tipo` válido ou com revisor sensível, pergunta) — nunca a do clone
>   (nem a da branch, nem a `origin/main` local, que a sessão poderia mexer) — ou
>   `aplicar/issue-N-*` **com a issue N aberta, rotulada `aplicar` e aberta pela mesma conta**
>   (§10.4.2), **sem `Tipo:` de área nem de valor que não existe** no corpo ou em qualquer
>   comentário — o nome da branch sozinho não autoriza. Sob o `rodar-fila.sh`, a
>   branch ainda tem de ser **a da tarefa da sessão** (`RODAR_FILA_ALVO`);
> - PR aberto, base `main`, **não vem de fork**, **aberto pela conta autenticada no `gh`**,
>   origin no GitHub, `merge_method` `merge`, e **`expectedHeadSha` igual ao head
>   conferido** — o que entra é o commit que o CI checou;
> - **o check `test` do CI verde** e nenhum outro vermelho ou rodando (CI só pulado não vale);
> - **nenhum arquivo da lista de parada por caminho** (nem o nome antigo de um arquivo
>   movido): `settings.py`, `.claude/`, `.githooks/`, `.github/`, `render.yaml`,
>   `migrations/`, `requirements*.txt`, `package*.json` — o que muda as regras do agente ou o
>   que o CI roda: `scripts/`, `claude/`, `CLAUDE.md` **em qualquer pasta** (e
>   `CLAUDE.local.md`, `AGENTS.md`, `.mcp.json`), o PRD (`docs/produto.md`), `pyproject.toml`, `conftest.py`,
>   `.python-version` — e **os módulos de agenda, dinheiro, notificações e
>   contas**, qualquer que seja o `Tipo`: `agendamentos/`, `fornecedores/views*`,
>   `templates/painel/`, `templates/carrinho/`, `financeiro/`, `notificacoes/`, `contas/`,
>   `nucleo/managers.py`, `templates/registration/`, `config/urls.py`, `catalogo/services*`,
>   `regioes/`, `fornecedores/models*`, `fornecedores/services*`, `nucleo/tempo*`,
>   `nucleo/parametros*`, todo `admin.py` e — porte,
>   IDOSO e preço — `pets/models*`, `pets/services*`, `catalogo/models*`,
>   `nucleo/services*`. O `*` é prefixo: cobre o `.py`, a pasta de mesmo nome
>   e o irmão `*_x.py` — o módulo que vira pasta não escapa. **A lista vive num lugar só, o
>   `PARADA_POR_CAMINHO` do portão**, com a origem de cada item; aqui é reflexo;
> - **tarefa documento só com documento** — pelo `Tipo` que o portão lê (fila da `main`, ou a
>   `aplicar` sem linha `Tipo` / só `Tipo: documento`) ou pela `RODAR_FILA_SO_DOCUMENTO=1`:
>   arquivo fora de `.md` em `docs/` ou `claude/` pergunta;
> - **o PR não muda `Tipo`, `Revisores`, `Merge` nem `Modelo / esforço` de nenhuma tarefa, nem
>   cria ou tira tarefa na fila** (o `Modelo / esforço` porque `opus` no campo leva a tarefa a
>   Opus) — marcar `feito` passa; afrouxar o modelo, a trava
>   ou o portão dos merges seguintes não.
>
> O portão é **autocontido** (não importa nada do repositório) e o `.claude/` inteiro está
> sob `ask` de Edit e Write — a sessão que ele vigia não o edita sem toque (testado em
> `claude -p`: recusa). **E roda a versão da `main` no GitHub, nunca a da pasta**: o comando do `settings.json` cria um repositório descartável, faz `git fetch
> --depth=1 https://github.com/thabata-orbeteli/pet_hub.git main` — **URL fixa**, sem ler o
> remote, a `origin/main` nem a configuração do clone —, depois `git show
> FETCH_HEAD:.claude/hooks/portao-merge.py`, executa com `python3 -I` sob `timeout 30`, e
> `fetch` ou `git show` que falha bloqueia — uma branch que afrouxe o portão, um `git
> update-ref` (que também está no `deny`) ou um `git remote set-url` não mudam o que roda. E
> saída `0` **sem a decisão em JSON** também bloqueia: o merge está fora do `ask`, e um portão
> mudo deixaria passar.
>
> No resto **pergunta** — no terminal, o toque de sempre; no `claude -p`, recusa, e a sessão
> para no PR. **Falha fechada:** erro de rede, de `gh` ou de JSON sai com `exit 2`, que
> bloqueia, e o comando no `settings.json` termina em `|| exit 2`. **E o portão corta sozinho
> em 30 s** — hook que estoura o `timeout` do Claude Code não bloqueia (§4.3). Os atalhos por fora do
> portão (`gh pr merge`, push na `main`) estão em `deny` (§4.3). **O que o portão não enxerga
> continua regra do agente:** revisores sem achado bloqueante e a parte da lista de parada que
> não é caminho (dinheiro, contradição com documento).
>
> ⚠️ **O toque volta antes do oficial** (G50) — o lançamento com tutor real. Testes:
> `tests/test_portao_merge.py`.

> ✅ **O agente faz os merges: `auto` por padrão; `manual` quando a tarefa tem revisor de
> agenda, financeiro ou notificações, porque ali o CI verde não prova o comportamento.** Conta
> o campo **Revisores** da tarefa na fila (`revisor-de-agenda`, `revisor-financeiro`,
> `revisor-de-notificacoes`). Faltando uma das condições abaixo, o agente
> para no PR e passa o link com o motivo. Fora a regra dos revisores, `manual` é exceção
> marcada pela Thábata tarefa a tarefa. **Tarefas *"fechar …"* (T-047 a T-051) são sempre
> `manual`: o PR do fechamento leva os achados da revisão, e eles precisam ser lidos antes de a
> etapa ser dada como fechada** — independentemente dos Revisores da tarefa. Depois do
> merge o agente atualiza a `main` local (`git switch main` + `git pull --ff-only`) e apaga a
> branch local da tarefa com `git branch -d`.

O agente só faz o merge de um PR na `main` quando **todas** as condições valem:

- **CI verde**;
- **revisores de domínio sem achado bloqueante**;
- **nenhum item da lista de parada (§10.4) tocado**;
- a tarefa marcada **`merge: auto`** na fila — o padrão, menos nas tarefas
  com `revisor-de-agenda`, `revisor-financeiro` ou `revisor-de-notificacoes` nos Revisores e
  nas tarefas *"fechar …"* (T-047 a T-051), que são sempre `manual`.

**Sempre pela tool de merge do MCP** — nunca `gh pr merge` nem `git push` na `main`, que
passariam por fora do portão do merge.

**Merge commit** — nunca squash, nunca force.

> ⚠️ **Merge na `main` é deploy.** O `render.yaml` declara `autoDeployTrigger: checksPass`
> (`docs/arch/hospedagem.md` §13.7): o que passa no CI sobe. E **não há branch protection** — no plano
> gratuito, ela só existe com o repositório público, e não foi ligada (G50). Portanto **a regra do agente não
> é trava da plataforma; quem segura é o CI — e o portão do merge** (acima). Um CI com teste
> fraco ainda vira deploy.
>
> **G50** (`architecture.md` §7): rever o merge — o portão do merge e o que deveria virar
> branch protection — **antes do oficial**.

### 10.6 Revisão de fechamento de etapa — `/code-review` local

**O fechamento de etapa não usa `/ultrareview` (`/code-review ultra`).** Os 3 ultrareviews
grátis da conta acabaram, e a Thábata não paga créditos (04/12/2026). No lugar dele, toda
tarefa *"fechar …"* tem duas revisões, e as duas são obrigatórias:

1. **`/code-review` local**, sobre o recorte da última tag `etapa/*` até a `main`. Quem roda é
   a **Thábata**: o agente pede e espera o resultado, sem disparar a revisão;
2. **os revisores do projeto aplicáveis** ao que a etapa tocou, além de `revisor-de-codigo` e
   `revisor-de-testes` (§10.2).

| Fechamento | `/code-review` | Revisores de domínio obrigatórios |
|---|---|---|
| **E4** (rateio) — T-049 | esforço **alto** (`high`) | `revisor-de-agenda` |
| **E6** (notificações) — T-048 | esforço **alto** (`high`) | `revisor-de-notificacoes` |
| as outras etapas | esforço padrão | os aplicáveis, no mínimo o do campo **Revisores** da tarefa |

Achado bloqueante de qualquer das duas revisões impede a tag `etapa/*-fechada`. O aviso
*"Fechamento de etapa"* do `lembrete-etapa` (acima) repete esta regra.

### 10.7 Filas na nuvem — os agendamentos e a Action `abrir-pr`

⚠️ **A fila automática está desligada** *(pedido da Thábata, 19/12/2026)*: as tarefas rodam em
threads do Project, uma a uma. O que segue vale para as sessões na nuvem e para quando ela
religar o agendamento.

Uma tarefa agendada do claude.ai roda a fila na nuvem, sem a Thábata no terminal. **O texto dela mora no agendador, não no repositório**; aqui fica o
que o repositório precisa cumprir.

| Agendamento | Modelo | Quando | Pega |
|---|---|---|---|
| *Pet Hub — fila automática (3h)* — **desligada** | Opus (padrão do projeto) | a cada 3 horas | 1 tarefa por rodada, a primeira `a fazer` da fila sem branch, sem dependência aberta e com o *"Para se"* livre — menos as *"fechar …"* (§10.6) e as que pedem dependência nova, segredo, `settings.py` ou `render.yaml` |

- **Desliga sozinha quando empaca** (pedido da Thábata, 09/12/2026): rodada 🔴, ou 🟡 porque a
  próxima vai parar, desliga o próprio agendamento. Religar é dela, no claude.ai.
- **O limite:** 5 branches `tarefa/*` e `aplicar/*` no origin — as da fila e as das
  sessões no terminal, juntas.
- **A sessão não faz merge.** Quem faz é a Action `merge-nuvem` (abaixo), só nas tarefas
  `auto`; o resto é da Thábata.
- **O PR abre sozinho.** A nuvem não tem `gh api` (`deny`, §4.3) nem ferramenta do GitHub. A
  sessão põe no commit da tarefa a linha **`PR-automatico: pronto`** — ou
  **`PR-automatico: rascunho`**, se a tarefa ficou `parado` com Dúvidas — e a Action
  `.github/workflows/abrir-pr.yml` abre o PR com o título e o corpo do commit e **dispara o CI
  na branch** (PR aberto pelo `GITHUB_TOKEN` não dispara o `pull_request`, e o portão exige o
  `test`). A sessão espera o PR aparecer (`git ls-remote origin 'refs/pull/*/head'`), arquiva
  a tarefa `pronto` com o número (`fila.py --arquivar`), faz push e dá o link no resumo. Se o
  PR não aparece, ela dá o link de abrir (`/compare/main...<branch>?expand=1`) e não arquiva.
- **Commit sem a linha não abre nada:** a sessão no terminal continua abrindo o PR pelo MCP, e
  a Action não corre com ela.
- **O PR sai na conta `github-actions[bot]`**, e no terminal o portão pergunta por isso
  (*"não foi aberto pela conta"*). Rascunho que fica pronto não muda sozinho: *"Ready for
  review"* é clique dela.
- **Merge sem toque pela Action `.github/workflows/merge-nuvem.yml`** (decisão da Thábata,
  09/12/2026). Quando o CI de uma branch `tarefa/*` termina verde (`workflow_run`), a Action
  roda **o mesmo portão**, lido da `main` pela API, com `PORTAO_NA_ACTION=1`. Nesse modo o
  portão só aceita PR aberto pela `abrir-pr` (`github-actions[bot]`) com **todo commit
  assinado e verificado da conta `claude`** (as sessões na nuvem); branch `aplicar/*` e commit
  feito à mão ficam para ela. O resto do portão vale igual: Merge `auto` na fila da `main`,
  pré-piloto, lista de parada (migration, dinheiro, infra…), CI verde no commit exato. Com
  `allow`, faz o merge commit e **dispara o CI na `main`** — merge pelo `GITHUB_TOKEN` não
  dispara o `push`, e commit da `main` sem check o Render não publica (§13.7). O job nunca
  fica vermelho (o Render olha os checks); o motivo de não ter feito o merge vai no resumo
  da execução, em Actions → *Merge da nuvem*.
- **Pré-requisito, ligado pela Thábata:** Settings → Actions → General → *"Allow GitHub Actions
  to create and approve pull requests"*. Sem ele, o job fica vermelho e a sessão dá o link de
  abrir o PR.
- **Cada rodada termina num resumo** cuja primeira linha é 🟢 (andando), 🟡 (andando, com algo
  para ela) ou 🔴 (parada, com o motivo). O que ficou em aberto: G107.
