# Fila de tarefas

> Fonte das tarefas do **regime Max** (`claude/orquestracao-e-modelos.md` §10).

**A sessão não inventa o que fazer: pega a próxima tarefa `a fazer`.** As tarefas saem das
pendências do `docs/architecture.md` §7 e das lacunas dos documentos, **depois que a Thábata ordena**. Prioridade de
produto é dela, não do agente.

---

## Como usar

**O ciclo de cada tarefa:**

```
git switch main → git pull --ff-only → pega a próxima: scripts/fila.py --proxima (só ela,
pulando a que tem branch remota) → git switch -c
tarefa/T-0xx-… → push da branch vazia → plan mode da tarefa (guarda-de-escopo antes) →
executa → testes da mudança → revisores aplicáveis → commit → push e PR para a main → arquiva a
tarefa (scripts/fila.py --arquivar T-0xx '#N') → commit e push → próxima
```

**Em andamento é a branch remota, não o status**: a branch
`tarefa/T-0xx-…` é publicada **vazia, logo depois de criada** (`git push -u origin …`). Uma
branch `origin/tarefa/T-0xx-*` diz a toda sessão que a tarefa já tem dona — ninguém escreve
`em andamento` na `main`, porque a tarefa só sai da fila da `main` com o merge. O
`/proxima-tarefa` e o hook de abertura pulam as tarefas `a fazer` com branch remota e dizem
quais pularam; se a escolhida depender de uma pulada, a sessão para e avisa. Tarefa
abandonada volta para a fila apagando a branch dela no origin. **O merge do PR apaga a branch**
*("Automatically delete head branches" ligado no GitHub)*: a tarefa sai da fila da `main`
no mesmo merge que tira a branch do origin, sem janela em que ela pareça livre.

**Troca de branch é sempre com `git switch`**: `git checkout` pede
confirmação, porque `git checkout <ref> <arquivo>` sobrescreve o arquivo
(`claude/orquestracao-e-modelos.md` §4.3).

`/clear` entre tarefas — uma tarefa, uma sessão, uma branch, um PR.

**O prompt de abertura de cada sessão**: Abra cada sessão com /clear e depois
/proxima-tarefa (o texto vive em .claude/commands/proxima-tarefa.md).

**De onde a tarefa sai e para onde volta**: Cada
tarefa sai da main atualizada (`git switch main` + `git pull --ff-only`), numa branch criada
com `git switch -c tarefa/T-0xx-titulo-curto`, e volta por PR para a main
(merge commit; o campo Merge diz se o agente pode pedir o merge ou se é manual). Merge na main é
deploy.

**Ordem de execução**: a ordem física da fila. As tarefas *"fechar …"* ficam no ponto em que a etapa delas termina.

**Parou?** Se a tarefa tocar a **lista de parada** (orquestração §10.4) ou uma condição do
campo *para se*, ela vira `parado`, com o motivo em uma linha, e a sessão passa à próxima que
não dependa dela.

**Migration não para** (orquestração §10.4 item 1): a sessão gera com `makemigrations` e nunca
roda `migrate`; o corpo do PR leva o `sqlmigrate` de cada migration nova, na seção
"Migrations", e o PR é merge manual — o portão pergunta por `migrations/`. **Dinheiro** para só
quando os documentos não decidem a regra; **dependência nova**, `settings.py` e `render.yaml`
param só quando a tarefa não os nomeia. Nos três casos que seguem, o merge é manual.
`.claude/`, `.githooks/` e `.github/` param sempre.

**Pendência de design para a tela**: toda tarefa que constrói tela para se
houver pendência aberta para essa tela em *"Pendências para o designer"*
(`docs/telas.md`). Quando o designer resolve uma pendência, a linha dela é marcada como
resolvida naquela seção, e a tarefa volta a andar.

**"Atualizar no Project"**: toda sessão que mexe em documentação, seja tarefa,
fechamento de etapa ou outra, termina com esse bloco. Ele lista o caminho completo de cada
`.md` que mudou na sessão. Se nenhum mudou, o bloco diz *"Nada para atualizar no Project"*.

**Tarefa feita ou abandonada sai da fila** *(04/12/2026)*: vai para a
`docs/fila-feitas.md`, uma linha cada — id · título · PR, ou `descartado: motivo` —, pelo
`python3 scripts/fila.py --arquivar T-0xx '#N'` (ou `'descartado: motivo'`). Nenhuma sessão
precisa ler aquele arquivo. *"Depois da T-0xx"* apontando para tarefa arquivada conta como
terminada.

**A sessão não lê este arquivo inteiro** *(04/12/2026)*: `python3 scripts/fila.py --proxima`
imprime só a próxima tarefa, com o bloco completo; `--tarefa T-0xx`, só aquela
(orquestração §10.3).

**Ids nunca são reaproveitados.** O próximo sai de `python3 scripts/fila.py --proximo-id`, que
lê as duas listas.

---

## Formato

```markdown
### T-000 · título curto

| | |
|---|---|
| **Etapa** | E3.5 |
| **Modelo / esforço** | `opus` · `high` *(ou a exceção, escrita)* |
| **Revisores** | os do §3.1 que se aplicam — ou *nenhum (§3.1.1)* |
| **Tipo** | `documento` · `código` *(sem ele, Opus e merge manual)* |
| **Status** | `a fazer` · `em andamento` · `parado` *(feita ou descartada sai da fila)* |
| **Merge** | `auto` · `manual` |

**Objetivo.** Uma frase.

**Referência.** `docs/arquivo.md` §x.y — a regra vive lá, não aqui.

**Pronto quando.**
- testes: …
- tela: … *(etapa não fecha sem tela — `docs/arch/telas.md` §17)*

**Para se.** Condições específicas, além da lista de parada.
```

**Regras do campo `Merge`:**

- `auto` significa **"o agente faz o merge"** — pela tool do MCP do GitHub, que está numa
  regra `ask`: a Thábata aprova com um toque. Só vale se **CI verde** + **revisores de domínio
  sem achado bloqueante** + **nenhum item da lista de parada tocado** (orquestração §10.5).
  Faltando qualquer uma, o agente para no PR e passa o link **com o motivo**. Merge commit,
  nunca squash nem force. Depois do merge: `git switch main`, `git pull --ff-only` e
  `git branch -d` da branch da tarefa.
- **`auto` por padrão; `manual` quando a tarefa tem revisor de agenda, financeiro ou
  notificações, porque ali o CI verde não prova o comportamento**. Conta o que está no campo
  **Revisores**: `revisor-de-agenda`,
  `revisor-financeiro` ou `revisor-de-notificacoes`. Fora isso, `manual` é exceção marcada pela
  Thábata — nunca pelo agente. Motivo do padrão `auto`: PR esperando merge à mão deixa
  a `main` dizendo `a fazer`.
- **Tarefas *"fechar …"* são sempre `manual`: o PR do fechamento leva os achados
  da revisão, e eles precisam ser lidos antes de a etapa ser dada como fechada**.
  Vale independentemente dos Revisores da tarefa.
- **O campo diz o que acontece de fato**: o `rodar-fila` roda em Opus toda tarefa
  com revisor de segurança ou com `opus` no campo **Modelo / esforço**, e sessão em Opus tem
  sempre merge manual (`scripts/rodar_fila.py`, `escolher_modelo`).
  Merge `auto` decide o modelo; quem decide o toque no merge é o portão, pelos caminhos do PR.
- **PR com migration, dependência nova nomeada na tarefa, `settings.py` ou `render.yaml` é
  merge manual**, qualquer que seja o campo — o portão pergunta por esses caminhos
  (orquestração §10.4 e §10.5). Dinheiro com a regra escrita nos documentos segue com
  `revisor-financeiro` e merge manual.
- Merge na `main` **é deploy** (`autoDeployTrigger: checksPass`) e não há branch protection.

**Regras do campo `Tipo`** *(orquestração §10.1, "Modelo no `rodar-fila`")*:

- Quem escreve a tarefa preenche: **`documento`** (só `.md` em `docs/` ou `claude/`) ou
  **`código`**. **Sem o campo, ou com um valor
  fora da lista (ou sem crase), a tarefa roda em Opus e nunca tem merge sem toque** — o
  `rodar-fila.sh` escolhe o Opus, e o portão do merge lê o `Tipo` na fila da `main` e pergunta.
- **O modelo** (orquestração §10.1, *"Modelo no `rodar-fila`"*; vale também na sessão
  interativa, pelo hook de abertura): Opus com Merge
  `manual`, revisor de agenda, financeiro, notificações ou segurança, `opus` no campo
  **Modelo / esforço**, ou sem `Tipo` válido — em `high`, ou `xhigh`/`max` se o campo
  **Modelo / esforço** pedir; o resto em Sonnet — `documento`
  em `medium`, `código` em `medium`, ou `high` se o campo **Modelo / esforço** pedir `high` ou
  mais. O campo só sobe o modelo,
  nunca desce: `sonnet` declarado onde a regra manda Opus continua Opus, e `opusplan` não
  conta como `opus`. O script nunca passa `opusplan`.
- **O `Tipo` liga a trava:** tarefa `documento` cujo PR traga código não tem merge sem toque —
  o portão deixa para o merge manual.
- **PR que muda `Tipo`, `Revisores`, `Merge` ou `Modelo / esforço` de qualquer tarefa da fila
  nunca tem merge sem toque** — o portão compara os quatro com a fila da `main`.
- A fila é conferida a cada commit só de documento (`python3 scripts/fila.py --conferir -`,
  com a fila do stage): Status, Merge, Modelo / esforço e `Tipo` fora do formato barram o
  commit — e também `feito` ou `descartado` na fila, linha da `docs/fila-feitas.md` fora do
  formato, id nas duas listas e *"depois da T-0xx"* para id que não está em nenhuma.

---

## Tarefas

> **Ordem.** Os grupos seguem a dependência técnica; dentro de cada um, a ordem
> é a dos ids. **Para se** foi conferido contra a lista de parada (orquestração §10.4): o item
> vai entre parênteses. *"Função nova (`docs/arch/telas.md` §17.3)"* é parada do `docs/arch/telas.md` §17.3, não do
> §10.4. **Migration não para** (§10.4 item 1): o `sqlmigrate` vai no PR e o merge é manual.

*Fila vazia.*
