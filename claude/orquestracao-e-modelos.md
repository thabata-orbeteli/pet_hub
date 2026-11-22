# Pet Hub — Orquestração: hooks, skills, subagentes, MCPs e modelos

> Fecha o **ponto 10** da agenda de decisões (`architecture.md` §11).
> Escrito em 08/09/2026 · **executado e revisado em 09/09/2026**
> · **modo de permissão e hook de lembrete fechados em 27/10/2026**
> · **regime Max em 14/11/2026 (§10)**.

> ⚠️ **Desde 14/11/2026 vale o regime Max (§10)**: modelo padrão `opus` · `high`, tarefas na
> fila (`docs/fila.md`), lista de parada e merge automático restrito. **Onde este documento
> falar em `opusplan` como padrão (§6.1, §7), leia como o *fallback* do §10.**

---

## 0. Status — o que já está feito

| | Situação |
|---|---|
| 3 plugins `voltagent` + marketplace de terceiro | ✅ removidos |
| Plugins do app enxugados para `engineering` + `product-management` | ✅ feito |
| `~/.claude/settings.json` com `opusplan` + `effortLevel` | ✅ aplicado — **trocado em 14/11/2026 por `opus` + `high`** (§10) |
| **Regime Max** — fila, lista de parada, merge automático restrito | ✅ **§10** (14/11/2026) |
| **Os 9 documentos no repositório e no GitHub** | ✅ `thabata-orbeteli/pet_hub` |
| `.gitignore` antes do primeiro código | ✅ feito |
| **Os 8 subagentes em `.claude/agents/`** | ✅ criados e commitados |
| **Hook de pre-commit** (grep de segredo → ruff → pytest) | ✅ `.githooks/pre-commit` |
| **Modo de permissão `auto` + allowlist + `deny`** | ✅ aplicado — projeto desde `7ae627b` (então em `acceptEdits`); **`auto` desde 14/11/2026** (§4.3) |
| **Hook de lembrete de etapa** | ✅ aplicado — `7ae627b`; reescrito para o regime Max em 14/11/2026 (§4.2, §10); lê a fila desde 16/11/2026 (T-044) |
| As 3 skills (E1/E4) | ⬜ dependem de existir código |

> ⚠️ **Correção de 27/10/2026.** Este §0 dizia *"falta: os 3 hooks (E0)"*, mas o
> `ambiente-desenvolvimento.md` — mais novo — já descreve o pre-commit funcionando em
> `.githooks/pre-commit`, e **ele já inclui o grep de segredo**. Então dos três hooks de E0,
> **dois existem dentro de um** e falta apenas o **lembrete de etapa** — que ganhou função
> nova e virou pré-requisito do modo de permissão — então `acceptEdits`, hoje `auto` (§4.2, §4.3).

---

## 1. Onde decidir × onde construir — e a correção do teto

**A regra do §12 continua: planejar aqui, construir no Claude Code.**

⚠️ **Mas o `ambiente-desenvolvimento.md` erra num ponto.** Lá está escrito que planejar no
app "não pesa na janela do terminal". São duas coisas diferentes:

| | O que é | Compartilhado? |
|---|---|---|
| **Janela de contexto** | o que a sessão enxerga agora | **não** — cada sessão tem a sua |
| **Teto do plano** | o limite de 5h e o semanal | ⚠️ **sim** — app e Claude Code, mesmo pool |

O ganho de decidir aqui permanece: não sujar a janela do terminal, e não transformar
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

⚠️ **E é ele que liga o `opusplan`.** Sem plan mode, a sessão fica em Sonnet o tempo todo.

### 1.2 Os dois eixos são independentes — e confundi-los custa caro *(27/10/2026)*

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
| **PM / Produto** | app (`product-management`) + o `CLAUDE.md`, que é o PRD. Braço no repo: `guarda-de-escopo` |
| **Arquiteto** | as conversas aqui — e o resultado são as 1.919 linhas do `architecture.md` |
| **Backend** | **a sessão principal**, com os docs e as skills. É quem constrói |
| **Frontend** | a mesma sessão — HTMX e Tailwind dentro do Django. UX vem dos mocks validados (`docs/mocks/`) + `docs/marca-identidade.md` *(15/11/2026 — antes, de um plugin de design que não foi religado)* |
| **QA** | hooks + skills + os revisores + TDD do `superpowers`. **Não é uma pessoa, é a rede** |
| **Segurança** | `security-guidance` (OWASP genérico) + `revisor-de-seguranca` (o que só este projeto tem) |
| **DevOps** | `docs/arch/hospedagem.md` §13 fechado; deploy automático do `main` |

---

## 3. Os 8 subagentes ✅ *fechados em 09/09/2026*

Em `.claude/agents/`, escopo do repositório — versionados, revisáveis, e o Carlos e o
Rafael ganham os mesmos revisores.

| Agente | Cita | Modelo | Entra |
|---|---|---|---|
| **`revisor-de-codigo`** | **§4** (23 práticas) + convenções Django | sonnet | **E1** |
| **`revisor-de-testes`** | `docs/arch/financeiro.md` §14.2, `docs/arch/seguranca-lgpd.md` §16.1, `docs/arch/concorrencia-agenda.md` §10.6, `architecture.md` §4.23 | sonnet | **E1** |
| **`revisor-de-seguranca`** | **`docs/arch/seguranca-lgpd.md` §16** + `docs/arch/hospedagem.md` §13.7 | opus | **E1** |
| **`guarda-de-escopo`** | escopo, ondas, step 2 | sonnet | **E1** |
| **`explorador`** | — *(isolamento de contexto)* | sonnet | sempre |
| **`revisor-de-agenda`** | `docs/arch/concorrencia-agenda.md` §10, `docs/arch/modelagem-dados.md` §3.5, `architecture.md` §4.19, §4.22 | opus | **E2** |
| **`revisor-financeiro`** | `docs/arch/financeiro.md` §14, `docs/arch/modelagem-dados.md` §3.6.7, `cancelamentos.md` §3 | opus | **E5** |
| **`revisor-de-notificacoes`** | `docs/arch/motor-notificacoes.md` §15, `notificacoes.md` | sonnet | **E6** |

**Desenho comum:** todos são `Read, Grep, Glob` — **nenhum escreve**. Revisor que corrige é
revisor que esconde o próprio achado. Todos mandam **ler o documento** em vez de repetir a
regra: repetir criaria uma segunda fonte da verdade, que envelhece em silêncio.

**Formato de resposta fixo:** veredicto · achados com `[arquivo:linha]`, seção violada e
**falha concreta** · e um bloco **NÃO VERIFICADO**. *"Pode ter problema de arredondamento"*
não é achado; *"reserva de R$ 290 com 3 pets deixa 1 centavo órfão"* é.

### 3.1 ⚠️ A disciplina de uso importa mais que a lista

Com oito, o risco deixa de ser falta de cobertura e passa a ser **gastar oito janelas num
commit de duas linhas**.

| Situação | Quem chamar |
|---|---|
| Commit comum | `revisor-de-codigo` + `revisor-de-testes` |
| Toca permissão, dado pessoal ou segredo | **+** `revisor-de-seguranca` |
| Toca agenda, dinheiro ou notificação | **+** o revisor do domínio |
| Tarefa nova, em plan mode | `guarda-de-escopo` **antes** |

**Nunca todos.** Dois é o normal; quatro é o pico numa mudança de E5.

### 3.1.1 ⚠️ Quando NÃO chamar revisor — *acrescentado em 27/10/2026*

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

> **Consequência:** com o `revisor-de-codigo` no ar, o `pr-review-toolkit` vira redundante.
> Reavaliar na E2 com dado de uso.

---

## 4. Hooks, modo de permissão e skills

### 4.1 Hooks — zero token, rodam sempre

| Hook | Faz | Status |
|---|---|---|
| **pre-commit** | grep de segredo no diff → `ruff check .` → `pytest`; teste vermelho não commita | ✅ `.githooks/pre-commit` |
| **lembrete de etapa** | imprime a próxima tarefa da fila, com modelo/esforço, e a lista de parada na abertura da sessão | ✅ §4.2 · reescrito para o regime Max em 14/11/2026 (§10) · **lê a `docs/fila.md` desde 16/11/2026 (T-044)** |

> O grep de segredo **não é um hook separado** — vive dentro do pre-commit, como primeiro
> passo, porque a ordem é do mais barato ao mais caro (`ambiente-desenvolvimento.md`).

### 4.2 Hook de lembrete de etapa — *fechado em 27/10/2026*

Era o terceiro hook de E0 e ganhou uma segunda função que o tornou **pré-requisito** do
§4.3, não mais um conforto.

**O problema que ele resolve:** com `defaultMode` em `auto` *(era `acceptEdits` até
14/11/2026 — o argumento é o mesmo)*, a sessão **abre pronta
para escrever**. Nada mais obriga a passar por plan mode — e sem plan mode o `opusplan` não
liga, ou seja, **o Sonnet planeja e escreve sem ninguém perceber** (§1.1). A chuva de
aprovações estava funcionando acidentalmente como lombada; tirando ela, precisa de outra.

```
.claude/hooks/lembrete-etapa.sh     o script, versionado
.claude/settings.json               registra o hook em SessionStart
docs/fila.md                        a fonte: próxima tarefa, etapa, modelo e esforço
```

**O que ele imprime** *(reescrito em 16/11/2026, T-044 — antes lia a etapa de
`.claude/etapa`, um arquivo de uma linha trocado à mão, que foi apagado)*:

1. a **próxima tarefa `a fazer`** da `docs/fila.md`, na ordem física, com id, título, etapa e
   "Modelo / esforço" — **pulando a que já tem branch `origin/tarefa/T-0xx-*`**, e com a linha
   *"Em PR / em andamento"* listando as puladas *(18/11/2026, T-059 — §10.3)*. O hook faz
   `git fetch --prune` com prazo de 10 s; fetch que falha vira aviso e a checagem usa as refs
   que já tem. A branch em que a sessão está não conta — é a da própria tarefa;
2. se o modelo da tarefa for **`opus`**: *"Rode /model opus e /effort {esforço} antes do
   /proxima-tarefa"* — o esforço por etapa do §6.2 já vem escrito na tarefa (§10.1);
3. se a tarefa for *"fechar …"*: **"⚠️ Fechamento de etapa: revisão com os revisores do
   projeto"**;
4. plan mode (Shift+Tab), `guarda-de-escopo` antes e `/clear` entre tarefas;
5. a disciplina de revisores do §3.1.1 e a lista de parada do §10.4.

Sem tarefa `a fazer` (fila vazia ou só `parado`), **avisa** e lista as paradas; tarefa sem
"Modelo / esforço" legível vira aviso de formato; erro de leitura vira aviso, nunca traceback
na abertura da sessão. Sem `docs/fila.md` (sessão fora do repositório), sai quieto. Testes em
`tests/test_lembrete_etapa.py`.

> ⚠️ **Hook em escopo de repositório, não de usuário.** A etapa é deste projeto, e assim o
> Carlos e o Rafael recebem o mesmo lembrete. Mesmo critério dos subagentes (§3).

### 4.3 Modo de permissão — `auto` + allowlist ✅ *fechado em 27/10/2026 · `auto` em 14/11/2026*

> ✅ **Em 14/11/2026 o modo padrão passou de `acceptEdits` para `auto`** — decisão que
> **substitui** a de 27/10. **O que segura agora é o que já segurava:** o `deny` (abaixo), o
> pre-commit e o CI. O modo `auto` deixa um classificador decidir o que pedir; ele **não
> substitui** o `deny`, que vale antes dele. **`bypassPermissions` continua descartado**
> (último parágrafo desta seção).
>
> ⚠️ **Duas regras de projeto acompanham a mudança:** (1) o `deny` do §4.3 tem de valer **em
> `auto`** — conferido com `/permissions`, e se não valer a decisão cai; (2) **o merge de PR
> do MCP do GitHub fica numa regra `ask`** em `.claude/settings.json` (§10.5): pergunta
> **em qualquer modo**.
>
> ✅ **19/11/2026 (T-061): o item (2) mudou.** O merge saiu do `ask` e passou para o **portão
> do merge** — um hook `PreToolUse` (`.claude/hooks/portao-merge.py`) que libera sem toque só
> tarefa `auto` e pergunta no resto (§10.5). Regra de permissão não separa `auto` de `manual`
> (casa o nome da tool, não o PR), e **um hook que responde `allow` não vence uma regra
> `ask`** — testado em `claude -p` no mesmo dia. Também testado: o `ask` do hook vence um
> `allow` de regra (o `allow` do `settings.local.json` não fura o portão).

> **Decisão original (27/10/2026): a sessão abre em `acceptEdits`. O que é irreversível vai
> para `deny`. O que é repetitivo vai para `allow`.** *(O texto abaixo, até "Sequenciamento",
> foi escrito para o `acceptEdits`; o argumento vale igual para o `auto`.)*

**Nenhum documento tratava disso até aqui** — os dois falavam de plan mode e silenciavam
sobre a execução, que é justamente onde moram as trinta aprovações por tarefa.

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

> ⚠️ **Mesclar, nunca substituir, o `~/.claude/settings.json`** — ele já tem `opusplan`,
> `effortLevel` e `modelSettings` (§6.1).

#### O que fica liberado

Escrita de arquivo · `pytest` · `ruff check` · `manage.py` (runserver, check,
collectstatic) · `npm run build` e `watch:css` · `docker compose up -d db` · o ciclo de git
(`status`, `diff`, `log`, `add`, `commit`, `push`, `switch`).

> *(17/11/2026, T-054 — antes, `migrate`, `makemigrations`, `seed_demo` e `git checkout`
> também estavam aqui.)*

#### O que pergunta (`ask`) *(17/11/2026, T-054)*

| Item | Motivo |
|---|---|
| ~~merge de PR do MCP do GitHub~~ | ~~§10.5 — a Thábata aprova com um toque~~ *(19/11/2026, T-061: saiu do `ask`; quem decide é o portão do merge, §10.5)* |
| `manage.py migrate`, `makemigrations`, `seed_demo` — com `python`, `python3`, `.venv/bin/python`, `.venv/bin/python3` e `./manage.py` | **[D4]** rodam contra o banco que estiver no `.env`; com o `DATABASE_URL` do Neon, o seed cria superusuário em produção (`docs/status.md` §12 A10/A11) |
| **`git checkout` inteiro** | `git checkout <ref> <arquivo>` (e `git checkout <arquivo>`) sobrescreve o arquivo sem `--` |
| **`git restore` inteiro** | é o par do `switch` para arquivo — sobrescreve o working tree |
| **Edit e Write em `.claude/**`** *(19/11/2026, T-061)* | o portão do merge e as regras de permissão moram ali; a sessão que eles vigiam não os edita sem toque. Em `claude -p` vira recusa (testado) — e o `.claude/` já é lista de parada (§10.4) |

> ⚠️ **Achado de 22/11/2026: o `ask` de `Edit(./.claude/**)` não protege contra script.** No
> PR #47, as edições em `.claude/agents/`, `.claude/skills/` e no hook foram feitas por um
> script Python rodado pelo Bash, e o `ask` **não disparou**. **A permissão é por ferramenta,
> não por caminho.** A proteção real de `.claude/` é **o PR e a revisão humana**.
> `ambiente-desenvolvimento.md`, *"Regra de segurança do projeto"*.

**Troca de branch é sempre com `git switch`** — `git switch main`, `git switch -c
tarefa/T-0xx-…`. O `switch` não aceita caminho, e as formas que descartam trabalho (`-f`,
`--force`, `-C`, `--discard-changes`) estão em `deny` **nas duas posições** — o git aceita a
opção depois do argumento (`git switch main -f`), e só a regra `git switch -f*` deixaria essa
forma cair no `allow`. **A opção longa abreviada também** *(17/11/2026)*: o git aceita prefixo
sem ambiguidade, então o `deny` usa `--f*`, que pega `--fo` e `--force-c`, e `--di*`, que pega
`--di`. `--detach` começa com `--de` e continua liberado. O `flush`/`sqlflush` do grupo
**Banco** cobre as mesmas cinco formas do `manage.py`.

> **Ficam fora, de propósito** *(revisão de segurança da T-054)*: `git switch -m`, opções
> curtas agrupadas (`-df`); `git -C <dir> …`; caminho absoluto do interpretador,
> `python -m django`, `django-admin` e prefixo de variável (`DATABASE_URL=… python3 …`). Nenhum
> está em `allow` — caem no classificador do modo `auto`, como antes. E o `allow` do
> `.claude/settings.local.json` para `makemigrations --check --dry-run` perdeu efeito: o `ask`
> do projeto vence.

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
| **Merge por fora do portão** *(19/11/2026, T-061)* | `gh pr merge`, **`gh api` inteiro**, push com destino `main` (`origin main`, `* main`, `+main`, `*:main`, `*:refs/heads/main`), `git push --no-verify`, e as tools do MCP que commitam direto (`push_files`, `create_or_update_file`, `delete_file`) | passariam por fora do portão do merge (§10.5) — `gh api -X PATCH …/git/refs/heads/main` move a `main` sem push. Escopo de projeto. O padrão de comando é lombada — `git push` sem argumento estando na `main` escapa dele; **quem fecha é o `pre-push`** (abaixo) |
| **Escrever nas issues como a Thábata** *(19/11/2026, T-061)* | `gh issue*`, `gh label*` e as tools do MCP `issue_write`, `add_issue_comment`, `update_issue_comment`, `sub_issue_write` | as sessões rodam na conta dela, e o `rodar-fila.sh` trata como dela o texto dessa conta: uma sessão que abrisse uma issue `aplicar` ou respondesse uma `decisão` estaria dando ordem a si mesma. **Ler continua liberado** (`issue_read` do MCP); nenhuma sessão lê issue pelo `gh` — o script entrega a resposta e o pedido no prompt. Quem abre, comenta e fecha issue é o script, que roda fora do Claude Code |

> ✅ **Push direto na `main`: fechado pelo `.githooks/pre-push`** *(19/11/2026, T-061)*. O
> hook recusa todo push cuja ref remota é `refs/heads/main` — qualquer grafia do comando,
> inclusive `git push` sem argumento estando na `main` e apagar a `main`. A `main` só
> recebe código pelo merge de PR, que passa pelo portão do merge (§10.5). Saída de
> emergência é `git push --no-verify` **no seu terminal**; para o agente está em `deny`.
> Vale em todo clone com `core.hooksPath` = `.githooks` (`ambiente-desenvolvimento.md`,
> *"Git hooks"*). Testes em `tests/test_pre_push.py` (push para a `main` recusado; push de
> branch de tarefa passa, como controle).

> ⚠️ **Riscos aceitos até o piloto** *(19/11/2026, T-061 — revisão de segurança; G50)*. O
> portão roda com `python3 -I` (nada da pasta do repositório entra no `sys.path`), mas tudo
> isto é trava **do lado do cliente**, na mesma máquina e na mesma conta do GitHub da sessão
> vigiada:
>
> - **o `deny` é contornável pelo terminal** — `bash -c`, `curl` com o token do `gh`, um
>   `sed -i` no próprio portão. Ele é lombada contra engano, não muro contra má-fé;
> - **correção planejada:** um **fine-grained PAT só para as sessões, sem permissão de
>   issues** (nem de merge), separado da conta que o script usa para ler e escrever issues;
> - **proteção da `main` no servidor exige GitHub Pro** (repositório privado). **Alternativa
>   gratuita:** o `rodar-fila.sh` confere, antes de rodar, se todo commit da `main` veio de PR
>   mergeado — e para se não veio.
>
> Tarefa: **T-066**, antes do piloto. A versão "mais forte" (portão em `~/.claude/`) **não**
> foi feita: o terminal do agente alcança o arquivo do mesmo jeito.

> ⚠️ **Hook que estoura o `timeout` NÃO bloqueia** *(19/11/2026, testado em `claude -p`)*.
> Com um hook dormindo além do `timeout`, o Claude Code seguiu o fluxo normal: **uma regra
> `allow` liberou** a ferramenta, e **no modo `auto`, sem regra, o classificador liberou**.
> Por isso o portão tem **prazo total próprio de 30 s** (`signal.alarm`), bem abaixo dos
> 180 s do `timeout` registrado, e ao estourar sai com `exit 2`. A variável
> `PORTAO_PRAZO_TOTAL` só encurta esse prazo (os testes usam), nunca o estica.

> ⚠️ **A conferência real da tool de merge do MCP em modo `auto`** *(19/11/2026)*. O que foi
> testado em `claude -p` usou a ferramenta `Bash` no modo padrão: hook `allow` sem regra
> libera; hook `ask` vence uma regra `allow`; regra `ask` vence hook `allow`. **O primeiro
> merge `auto` real depois do PR #29 — já sem a linha `mcp__github__merge_pull_request` no
> `.claude/settings.local.json` — é a conferência** de que o portão libera a tool do MCP no
> modo `auto`. Se ela pedir toque ou recusar, a regra deste §4.3 está errada e volta para a
> Thábata. Não espera a T-066.
>
> ⚠️ **20/11/2026: conferência do merge `auto` pelo portão ainda pendente — refazer após o PR
> de progresso do rodar-fila.** A primeira tentativa (issue #30) não chegou ao portão. A sessão
> abriu o PR #33 com o CI verde, e a rodada foi interrompida antes do pedido de merge, sem
> deixar log. O merge do #33 foi manual, e a #30 foi fechada à mão. O PR de progresso (linhas
> por etapa, log gravado na hora, `Closes #N`) vem antes, para a próxima tentativa mostrar
> **o que o portão decidiu**.

> ⚠️ **`deny` barra o agente, não você.** Você tem terminal: se precisar de um force-push,
> faz na mão. O que não se quer é isso acontecendo no meio de uma execução automática que
> ninguém está olhando.

> ⚠️ **`--no-verify` no `deny` é decisão nova de 27/10/2026.** O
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

> ⚠️ **`revisor-de-migration` foi renomeada para `migration-segura`** — ela não revisa, ela
> molda. **Prefixo `revisor-` fica só para agente.**
>
> ⚠️ **`checklist-lgpd` deixou de existir** — foi absorvida pelo `revisor-de-seguranca`.
> LGPD é julgamento sobre o que já existe, não instrução de escrita.

---

## 5. MCPs — hoje só o GitHub

| MCP | Etapa | Decisão |
|---|---|---|
| **GitHub** | já | ✅ ⚠️ o PAT expira **12/02/2027** (gerado em 14/11/2026, 90 dias) — renovar na semana anterior e refazer o MCP |
| **Asaas** (`https://docs.asaas.com/mcp`) | **E5** → **step 2** *(15/11/2026: gateway saiu do MVP; o Asaas é candidato, não escolhido — `docs/arch/roadmap.md` §9.3)* | ✅ MCP de **documentação** — endpoints e schemas de split e subconta. Antídoto contra API inventada. Desinstalar depois. ⚠️ Sandbox só |
| **Sentry** | **E6** | ✅ quando houver erro real para triar |
| **Neon** | E1/E5 | ⚠️ prefira a **CLI** — mesma capacidade de branch, sem custo de contexto |
| **Browser** | E3 | ⚠️ teste Playwright **no repositório**, não MCP |
| **Postgres · Render · docs de Django** | — | ❌ `psql`, dashboard e o treino já resolvem |

---

## 6. Modelos e intensidade

### 6.1 `opusplan` é o padrão ✅ aplicado — **substituído em 14/11/2026 (§10)**

> ⚠️ **Com o regime Max o padrão é `opus` · `high`, não `opusplan`** (§10.1). Esta seção
> fica como o **fallback**: se o Max não renovar, volta o `opusplan` abaixo e **nada mais
> muda** — fila, lista de parada e revisores continuam valendo.

```json
// ~/.claude/settings.json — ver §4.3 para o bloco permissions
{
  "model": "opusplan",
  "effortLevel": "high",
  "modelSettings": { "claude-opus-5": { "effortLevel": "xhigh" } }
}
```

Opus planeja, troca sozinho para Sonnet ao executar. **Não é inteligência — é uma regra
mecânica ligada ao plan mode.** Quem sabe o que é difícil é você.

**Por que essa divisão vale a pena** *(explicitado em 27/10/2026)*: planejar é uma resposta,
executar são dezenas de escritas e rodadas de teste. Com teto compartilhado (§1), Opus na
parte longa queima rápido. E os erros têm visibilidade diferente: **erro de plano passa no
teste, erro de implementação quebra.** Por isso o Opus vale onde o teste não salva.

> ⚠️ **E é exatamente esse argumento que deixa de valer em E2, E5 e E6** — ver §6.2.

### 6.2 Por etapa

| Etapa / trabalho | Modelo | `/effort` |
|---|---|---|
| App do Claude — arquitetura, trade-off, doc | Opus | alto |
| **E0** fundação, deploy, CI | Sonnet 5 | `medium` |
| **E1** cadastros e catálogo | Sonnet 5 | `high` |
| ⚠️ **E2** agenda e concorrência | **Opus 5** | `xhigh` |
| **E3** busca e reserva, telas | Sonnet 5 | `high` |
| **E4** vagas, fila e custos | Sonnet · Opus no rateio | `high` |
| ⚠️⚠️ **E5** dinheiro | **Opus 5** | `xhigh` |
| ⚠️ **E6** motor de notificações | **Opus 5** | `xhigh` |
| **E7** endurecimento e LGPD | Opus no isolamento, Sonnet no resto | `high` |
| Bug que já resistiu a uma tentativa | Opus | `xhigh` |

⚠️ **`opusplan` não cobre E2, E5 e E6** — ali o Opus precisa ficar **na execução**, não só
no plano. É `/model opus` explícito, sessão inteira.

**Por que essas três:** têm a mesma assinatura — **erro que não aparece na tela**.
Constraint mal escrita agenda dois banhos na mesma van; split mal recomposto some com
dinheiro de terceiro; varredura não idempotente manda a mesma mensagem quinze vezes.
**Nenhum deles quebra teste** — então o argumento de §6.1 ("Sonnet executa porque o teste
pega") não se aplica, e o hook do §4.2 avisa isso na abertura da sessão.

### 6.3 Intensidade

| Nível | Quando |
|---|---|
| `low` / `medium` | mecânico: renomear, template, migration de um campo |
| `high` | **padrão** |
| `xhigh` | dinheiro, concorrência, motor de tempo, bug reincidente |
| `max` | **uma sessão só**, quando `xhigh` já falhou |
| `ultracode` | ⚠️ evitar no Pro — come o teto |

### 6.4 O que não usar

**Fable 5.1** (o gargalo é revisão, não raciocínio de fronteira) e **contexto de 1M** (no
Pro exige créditos; sessão que precisa de 1M devia ter sido três).

---

## 7. Pro → Max

> ✅ **Virou realidade em 14/11/2026: o projeto passou ao regime Max** (§10). A tabela abaixo
> é o raciocínio original e serve de régua se o Max não renovar — não de plano.

| | Recomendação |
|---|---|
| **E0 → E4** | **Pro aguenta**, com `opusplan`, Sonnet no grosso, `/clear` entre tarefas |
| ⚠️ **E5 em diante** | **Max 5x** — Opus vira o padrão da etapa e as sessões são longas |
| **Max 20x** | ❌ é para 6+ h/dia. Com 10–15 h/semana, é capacidade que não cabe na agenda |

**Válvula intermediária:** antes de assinar, ligar **créditos de uso**. Dois meses de
excedente dizem com número se o Max se paga — decisão barata de reverter (§1.1).

> ⚠️ **A disciplina de revisores (§3.1.1) muda essa conta.** Pular revisor em template e CSS
> devolve mais teto que qualquer ajuste de modelo. Rever este §7 depois de duas semanas com
> a regra valendo.

---

## 8. ⚠️ Onde o projeto mora

**O Pet Hub vive em `~/projetos/pet_hub`, dentro do WSL. O backup é o GitHub.**

> ⚠️ **Nada do projeto na pasta `OneDrive - jumplabel.com.br`.** Dois motivos: OneDrive
> sincroniza arquivo a arquivo e corrompe `.git`; e é o **tenant do empregador** — código,
> custo e modelo de receita da Pet Hub lá embaralham a fronteira entre o CLT e a startup.
> ⬜ **Pendente: esvaziar aquela pasta** depois de confirmar que nada exclusivo mora nela.

> ⚠️ **Consequência prática, verificada em 27/10/2026:** a ponte de arquivos do app do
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

```
✅ FEITO      voltagent fora · plugins do app enxugados · opusplan + effort
              9 documentos no GitHub · .gitignore · 8 subagentes
              hook de pre-commit (grep de segredo + ruff + pytest)
              E0 fundação, deploy, CI
              E1 cadastros e catálogo
              E2 agenda e concorrência
              E3 busca e reserva · aceita e corrigida (E3.x1, x2, x3)

              ⚠️ CONFERIR contra o código: itens de E1–E3 que podem ter sido pulados
                 — skills nova-entidade e migration-segura (§4.4)
                 — revisor-de-agenda em uso (§3) → ✅ 15/11: o registro de uso é o
                   campo "Revisores" de cada tarefa da fila (status.md L14)
                 — ✅ 15/11: UX vem dos mocks validados + marca-identidade.md
                   (status.md L15)

◀ VOCÊ ESTÁ AQUI — E3.5

✅ FEITO      modo auto + allowlist + deny (§4.3, 14/11) · hook de lembrete de etapa (§4.2)
              seed_demo com fornecedor FIXO e móvel (27/10)
              regime Max (§10, 14/11) — fila em docs/fila.md

AGORA         disciplina de revisores do §3.1.1 valendo
              docs/status.md (auditoria de 14/11) → as tarefas viram a fila
              G45 — o fixo sem horário na busca: agora é E3.5, o fixo entrou na onda 1
              conferir premissa de móvel nos templates de E3

E4            vagas, fila e custos · skill tarefa-do-worker
              ⚠️ o rateio é Opus (§6.2)
E5            ⚠️ step 2 desde 15/11/2026 — o MVP não tem gateway (architecture.md §6)
              revisor-financeiro em uso · MCP do Asaas · Opus xhigh
              ⚠️ /model opus na sessão inteira
              ↳ ponto de virada para o Max 5x
E6            revisor-de-notificacoes em uso · MCP do Sentry
              ⚠️ /model opus na sessão inteira
E7            `docs/arch/seguranca-lgpd.md` §16 revisado pelo revisor-de-seguranca

⚠️ 12/02/2027    o PAT do GitHub expira (gerado em 14/11/2026, 90 dias);
                 renovar na semana anterior e refazer o MCP
⬜ pendente      esvaziar a pasta do OneDrive corporativo
```

---

## 10. Regime Max ✅ *fechado em 14/11/2026*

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
| Sessão comum | `opus` · `high` |
| **E2, E5, E6** e o **rateio da E4** | `opus` · **`xhigh`, a sessão inteira** (§6.2) |
| Bug que já resistiu a uma tentativa | `opus` · `xhigh` |
| `max` | uma sessão só, quando `xhigh` já falhou |

> ⚠️ **Fallback:** se o Max não renovar, volta o `opusplan` do §6.1 e **nada mais muda** —
> fila, lista de parada e revisores valem igual. É por isso que o §6.1 não foi apagado.

#### Modelo no `rodar-fila` — o mais econômico que for seguro *(20/11/2026)*

> ✅ **Princípio:** o padrão é sempre o **mais econômico que for seguro**, decidido pelo
> **script**, sem depender de a Thábata marcar cada tarefa. **Opus só quando a classificação
> da tarefa exigir.** Quem garante o "seguro" é o portão, não a escolha do modelo.

*Por quê:* em 20/11 uma linha em `docs/status.md` (issue #36) rodou em `claude-opus-5-5` — a
`aplicar` não passava modelo, e valia o padrão do `claude`.

O `scripts/rodar_fila.py` (`escolher_modelo`) decide, e o log e o comentário *"rodando"* da
issue dizem o modelo, o motivo e se a trava está ligada. **O script nunca passa `opusplan`**:
no `claude -p` não há plan mode (§1.1), e `opusplan` seria Sonnet sem ninguém saber.

> ✅ **Revisto em 21/11/2026 — na dúvida, o mais restritivo.** Tarefa sem `Tipo` (ou com um
> que não existe) deixou de valer código em Sonnet e passou a rodar em **Opus, sem merge sem
> toque**; a `aplicar` ganhou os `Tipo:` de **área**; o Sonnet de código caiu para `medium`, e
> o Opus ficou sempre em `high`. A tabela de antes está no histórico do Git.

| Trabalho | Modelo | Esforço |
|---|---|---|
| Tarefa **sem `Tipo`**, ou com `Tipo` que não existe (ou sem crase) — **merge manual** | **`opus`** | `high` |
| Merge `manual` · revisor de agenda, financeiro, notificações ou segurança | **`opus`** | `high` |
| `opus` no campo *Modelo / esforço* *(22/11/2026)* — o campo só sobe, nunca desce: `sonnet` declarado onde a regra manda Opus continua Opus; `opusplan` não conta | **`opus`** | `high` |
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
existe: o script para e comenta, e o portão pergunta *(21/11/2026; antes, uma área citada em
qualquer ponto da linha contava)*.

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
  contorná-lo): T-066, itens 7 e 9 (o 8 e o 10 foram feitos em 21/11/2026).

#### 10.1.1 Testes só do que mudou *(20/11/2026)*

A sessão roda **`scripts/testes-da-mudanca.sh`**, nunca o pytest direto. Quem decide é o diff
(`scripts/so_documento.py`), não a sessão: se **todo** arquivo alterado na branch (mais o que
não foi commitado) é **`.md` em `docs/` ou `claude/`**, a suíte é pulada e rodam as
verificações de documento — hoje, a conferência da `docs/fila.md` (`python3 scripts/fila.py
--conferir docs/fila.md`), que é lida por código. **Qualquer outro arquivo** — `scripts/`,
`tests/`, `.claude/`, `.githooks/`, config, código, um `.html` em `docs/mocks/`, o `CLAUDE.md`
— roda a **suíte completa**. O pre-commit usa o mesmo critério sobre o stage.

> ✅ **O CI não muda:** roda a suíte completa em todo PR e todo push na `main`, sem filtro de
> caminho, e o portão continua exigindo o check `test` verde. *Por quê:* em 20/11 a mesma
> linha de `docs/status.md` rodou a suíte inteira na sessão — 10 min — para nada.

### 10.2 Revisores

Valem o **§3.1** e o **§3.1.1**, sem mudança: dois é o normal, quatro é o pico, e se o teste
pegaria o erro o revisor é redundante. **O preâmbulo *"não abra subagentes nesta sessão"*
deixa de ser o padrão** — continua existindo para tarefa pequena, como escolha explícita.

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
git switch main → git pull --ff-only → pula a tarefa com branch remota → git switch -c
tarefa/T-0xx-… → push da branch vazia → plan mode da tarefa (guarda-de-escopo antes) →
executa → testes da mudança → revisores aplicáveis → commit → marca "feito" na fila → push e PR para a
main → próxima
```

*(17/11/2026, T-054: o ciclo ganhou a branch e o PR, como já está na `docs/fila.md`; troca de
branch é sempre com `git switch` — §4.3.)*

**Push imediato: a branch remota é o "em andamento"** *(18/11/2026, T-059)*. A branch da tarefa
é publicada **vazia, logo depois de criada**. O status da fila não serve para isso: o `feito`
escrito na branch só chega à `main` com o merge, e escrever `em andamento` na `main` quebraria
o fluxo de uma branch por tarefa (merge na `main` é deploy). Foi o que fez a T-054 virar dois
PRs (#16 e #18) — o #16 ficou ~7 h aberto, a `main` dizia `a fazer`, e outra sessão refez a
tarefa. Por isso `origin/tarefa/T-0xx-*` = tarefa com dona: o `/proxima-tarefa` e o hook do
§4.2 pulam essas tarefas e dizem quais pularam, e a sessão para se a escolhida depender de uma
pulada. Só `git fetch` e as branches remotas, sem `gh`. Só contam tarefas `a fazer` /
`em andamento` na fila, porque branch de tarefa terminada pode sobrar no origin — PR fechado
sem merge (a `T-054-allowlist-ask`) ou branch de antes de 18/11. Tarefa abandonada volta para a
fila apagando a branch dela no origin.

**O merge do PR apaga a branch** *(18/11/2026)*: "Automatically delete head branches" ligado no
GitHub. O `feito` chega à `main` no mesmo merge que tira a branch do origin — sem janela em que
a tarefa pareça livre sem estar. As branches mergeadas antes disso foram apagadas à mão no mesmo
dia.

`/clear` entre tarefas — uma tarefa, uma sessão, um commit (§4.2). **A fila nasce vazia**:
as tarefas vêm da seção *"Lacunas para a fila"* do `docs/status.md`, depois que a Thábata
a ordenar. Prioridade de produto é dela, não do agente.

### 10.4 Lista de parada — para e pergunta, não decide sozinho

1. **Migration que remove ou altera** coluna, constraint ou dado existente. *Campo novo
   passa.*
2. **Qualquer coisa de dinheiro** — qualquer código que calcula ou exibe valor de dinheiro
   (total, retenção, estorno, resultado) — e, no step 2, o gateway. *(Revisto em 15/11/2026;
   antes: "a E5 inteira", que saiu do MVP.)*
3. **Dependência nova.**
4. **Mudança em** `settings.py`, `.claude/`, `.githooks/`, `.github/` ou `render.yaml`.
5. **Tarefa que contradiz um documento** — o documento vence, e a contradição é decisão dela.
6. **O mesmo teste falhando depois de duas tentativas de correção.**

> **Parar é registrar:** a tarefa vira `parado` na fila, com o motivo em uma linha, e a
> sessão passa à próxima tarefa que não dependa dela. Perguntar e ficar esperando bloqueia a
> fila inteira.

#### 10.4.1 Decida e registre, com limite *(19/11/2026, T-061)*

O outro lado da lista de parada: o que **não** está nela o agente decide sozinho, e deixa
escrito.

> Quando houver mais de uma opção boa, pergunte se a escolha (a) vai ser a base de outra
> tarefa (formato de dado, contrato de serviço, modelo), (b) muda o que o usuário vê ou a
> regra de produto, (c) toca agenda ou dinheiro, ou (d) está na lista de parada. Nesses
> casos, pare e pergunte. Nos demais, escolha a recomendada, siga e registre em "Decisões
> tomadas" no PR, com a alternativa descartada em uma linha.

O texto vive também no `.claude/commands/proxima-tarefa.md`.

#### 10.4.2 Sem supervisão — `scripts/rodar-fila.sh` *(19/11/2026, T-061)*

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
  *(20/11/2026)* **O PR leva `Closes #N`, e quem fecha a issue é o merge**, automático pelo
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
  PR, na seção "Plano". **Migration sempre para** — `makemigrations` é `ask` (§4.3), e em
  `claude -p` `ask` é recusa;
- **só vira prompt texto escrito pela conta `thabata-orbeteli`** — a resposta da issue
  `decisão` e o corpo da issue `aplicar` — **e não editado por nenhuma outra conta**
  (conferido pelo GraphQL do GitHub, `editor` e `userContentEdits`, na mesma leitura de que
  sai o texto aplicado). Editado por outra conta (ou por conta apagada): o script recusa,
  comenta na issue e segue. O `gh` tem de estar autenticado nessa conta, senão o script não
  roda. Os comentários do próprio script levam a marca `<!-- rodar-fila -->`.

### 10.5 Merge com um toque — restrito *(ajustado em 14/11/2026)*

> ✅ **19/11/2026 (T-061) — merge sem toque nas tarefas `auto`, até o oficial (G50).** Revê
> a nota de 18/11 abaixo (*"o `ask` continua"*): a tool de merge saiu do `ask`, e quem decide
> é o **portão do merge**, um hook `PreToolUse` registrado no `.claude/settings.json`
> (`.claude/hooks/portao-merge.py`). Ele **libera sem perguntar** só quando tudo vale:
>
> - a branch é `tarefa/T-0xx-*` com **Merge `auto`, `Tipo` `documento` ou `código` e sem
>   revisor de agenda, financeiro, notificações ou segurança na fila da `main` lida no
>   GitHub** (sem `Tipo` válido ou com revisor sensível, pergunta — 21/11/2026) — nunca a do clone
>   (nem a da branch, nem a `origin/main` local, que a sessão poderia mexer) — ou
>   `aplicar/issue-N-*` **com a issue N aberta, rotulada `aplicar` e aberta pela mesma conta**
>   (§10.4.2), **sem `Tipo:` de área nem de valor que não existe** no corpo ou em qualquer
>   comentário (21/11/2026) — o nome da branch sozinho não autoriza. Sob o `rodar-fila.sh`, a
>   branch ainda tem de ser **a da tarefa da sessão** (`RODAR_FILA_ALVO`);
> - PR aberto, base `main`, **não vem de fork**, **aberto pela conta autenticada no `gh`**,
>   origin no GitHub, `merge_method` `merge`, e **`expectedHeadSha` igual ao head
>   conferido** — o que entra é o commit que o CI checou;
> - **o check `test` do CI verde** e nenhum outro vermelho ou rodando (CI só pulado não vale);
> - **nenhum arquivo da lista de parada por caminho** (nem o nome antigo de um arquivo
>   movido): `settings.py`, `.claude/`, `.githooks/`, `.github/`, `render.yaml`,
>   `migrations/`, `requirements*.txt`, `package*.json` — o que muda as regras do agente ou o
>   que o CI roda: `scripts/`, `claude/`, `CLAUDE.md` **em qualquer pasta** (e
>   `CLAUDE.local.md`, `AGENTS.md`, `.mcp.json` — 21/11/2026), `pyproject.toml`, `conftest.py`,
>   `.python-version` — e, **desde 21/11/2026, os módulos de agenda, dinheiro, notificações e
>   contas**, qualquer que seja o `Tipo`: `agendamentos/`, `fornecedores/views*`,
>   `templates/painel/`, `templates/carrinho/`, `financeiro/`, `notificacoes/`, `contas/`,
>   `nucleo/managers.py`, `templates/registration/`, `config/urls.py`, `catalogo/services*`,
>   `regioes/`, `fornecedores/models*`, `fornecedores/services*`, `nucleo/tempo*`,
>   `nucleo/parametros*`, todo `admin.py` e — revisada pela Thábata em 21/11 — porte,
>   IDOSO e preço: `pets/models*`, `pets/services*`, `catalogo/models*`,
>   `nucleo/services*`. O `*` é prefixo *(22/11/2026)*: cobre o `.py`, a pasta de mesmo nome
>   e o irmão `*_x.py` — o módulo que vira pasta não escapa. **A lista vive num lugar só, o
>   `PARADA_POR_CAMINHO` do portão**, com a origem de cada item; aqui é reflexo;
> - **tarefa documento só com documento** — pelo `Tipo` que o portão lê (fila da `main`, ou a
>   `aplicar` sem linha `Tipo` / só `Tipo: documento`) ou pela `RODAR_FILA_SO_DOCUMENTO=1`:
>   arquivo fora de `.md` em `docs/` ou `claude/` pergunta (21/11/2026);
> - **o PR não muda `Tipo`, `Revisores`, `Merge` nem `Modelo / esforço` de nenhuma tarefa, nem
>   cria ou tira tarefa na fila** (até 21/11/2026, só o `Merge`; o `Modelo / esforço` desde
>   22/11/2026, quando `opus` no campo passou a levar a tarefa a Opus) — marcar `feito` passa; afrouxar o modelo, a trava
>   ou o portão dos merges seguintes não.
>
> O portão é **autocontido** (não importa nada do repositório) e o `.claude/` inteiro está
> sob `ask` de Edit e Write — a sessão que ele vigia não o edita sem toque (testado em
> `claude -p`: recusa). **E roda a versão da `main` no GitHub, nunca a da pasta** (21/11/2026,
> T-066 item 8): o comando do `settings.json` cria um repositório descartável, faz `git fetch
> --depth=1 https://github.com/thabata-orbeteli/pet_hub.git main` — **URL fixa**, sem ler o
> remote, a `origin/main` nem a configuração do clone (21/11/2026) —, depois `git show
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

> ✅ **Não é mais "merge automático": é merge com um toque.** A tool de merge do MCP do
> GitHub está numa regra **`ask`** em `.claude/settings.json` — **pergunta sempre, em
> qualquer modo**. Quando as condições abaixo valem, o agente **pede** o merge e a Thábata
> **aprova com um toque**; ele nunca faz sozinho.
>
> ✅ **18/11/2026 — o agente faz os merges.** Decisão da Thábata: **`auto` por padrão;
> `manual` quando a tarefa tem revisor de agenda, financeiro ou notificações, porque ali o CI
> verde não prova o comportamento.** Conta o campo **Revisores** da tarefa na fila
> (`revisor-de-agenda`, `revisor-financeiro`, `revisor-de-notificacoes`); as tarefas `a fazer`
> foram marcadas junto. O `ask` **continua** — o toque de aprovação é o que sobra de olhar
> humano antes do deploy (G50). As condições abaixo também continuam: faltando uma, o agente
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
- a tarefa marcada **`merge: auto`** na fila — o padrão desde 18/11/2026, menos nas tarefas
  com `revisor-de-agenda`, `revisor-financeiro` ou `revisor-de-notificacoes` nos Revisores e
  nas tarefas *"fechar …"* (T-047 a T-051), que são sempre `manual`.

**Sempre pela tool de merge do MCP** — nunca `gh pr merge` nem `git push` na `main`, que
passariam por fora do `ask`.

**Merge commit** — nunca squash, nunca force.

> ⚠️ **Merge na `main` é deploy.** O `render.yaml` declara `autoDeployTrigger: checksPass`
> (`docs/arch/hospedagem.md` §13.7): o que passa no CI sobe. E **não há branch protection** — o
> repositório é privado no plano gratuito, que não oferece. Portanto **a regra do agente não
> é trava da plataforma; quem segura é o CI — e agora também o `ask`**, que devolve a decisão
> à Thábata a cada merge. Um CI com teste fraco ainda vira deploy, mas não mais *sem ninguém
> olhando*. ~~O merge é `manual` por padrão e `auto` (= "pode pedir") por escolha, tarefa a
> tarefa.~~ *(18/11/2026: o padrão é `auto`; `manual` é a exceção — nota no topo da seção.)*
>
> **Este próprio PR (`chore/regime-max`) não tem merge automático** — ele mexe na rede de
> segurança. **G50** (`architecture.md` §7) segue de pé: rever o merge — agora, o portão do
> merge e o que deveria virar branch protection — ~~**antes do piloto com tutor real**~~
> **antes do oficial** *(gatilho do G50 desde 15/11; texto corrigido em 19/11, T-061)*.

### 10.6 `/ultrareview`

Continua **no fim de cada etapa**, e é rodado pela **Thábata** — o agente não o dispara.
