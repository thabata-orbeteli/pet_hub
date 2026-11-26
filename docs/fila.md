# Fila de tarefas

> Fonte das tarefas do **regime Max** (`claude/orquestracao-e-modelos.md` §10).
> Criada em 14/11/2026 · **43 tarefas em 15/11/2026** (T-001 a T-043), da conversa de
> arquitetura de 15/11 sobre o `docs/status.md` §10. **T-045** (fechar a E3.5) entrou depois, no
> mesmo dia, logo após a T-017 — **descartada em 16/11**. Em 16/11 entraram **T-044 e T-046**
> (infra, logo depois da T-001), **T-047 a T-051** (fechamento de etapa) e **T-052 e T-053**
> (revisão da e3.5, `docs/status.md` §12). Em 16/11, da triagem da revisão da e3.5
> (`docs/status.md` §12), entraram **T-054 a T-057**, e **T-058** do G67. Em 18/11 entrou a
> **T-059** (infra, no fim da Base), da T-054 que virou dois PRs. Em 19/11, da sessão de fila
> sem código, entraram **T-060 a T-065** (fila sem supervisão, melhor distribuição no Pet Shop,
> endereços do tutor, pet que faleceu, Admin legível e Painel da equipe); T-022, T-038, T-039 e
> T-042 mudaram, e a T-042 foi para a seção nova *"— Antes do oficial —"*. Em 20/11, das
> decisões de design de 19/11 (`docs/telas.md`, perguntas 10–13 e pendências 5–12), entrou
> a **T-067** (expirar o Pix em 20 min), e T-013, T-016, T-017, T-021, T-025, T-030, T-031, T-033,
> T-039, T-041, T-062, T-063 e T-065 ganharam critérios. Em 22/11, das decisões de arquitetura de
> 21 e 22/11, entraram **T-069 a T-080** (autocadastro do fornecedor, back-office da dona, custos
> da plataforma, logins da equipe, páginas de erro, páginas legais e e-mail em produção), e T-011,
> T-035, T-036, T-037, T-042 e T-065 ganharam critérios. Em 24/11, da revisão de segurança da
> T-052 (PR #67), entrou a **T-081** (ids sequenciais que sobram no HTML), no fim da seção
> *"— Antes do oficial —"*, depois da T-042. Em 25/11, dos ajustes decididos com a Thábata, a
> **T-069** foi para logo depois da T-057; T-013, T-014, T-015, T-016, T-021 (reescrita), T-043,
> T-062, T-067 e T-080 mudaram; e dez tarefas `auto` ganharam a nota de que tocam pastas do
> `PARADA_POR_CAMINHO` (*"Regras do campo `Merge`"*).

**A sessão não inventa o que fazer: pega a próxima tarefa `a fazer`.** As tarefas vêm da seção
*"Lacunas para a fila"* do `docs/status.md`, **depois que a Thábata ordena**. Prioridade de
produto é dela, não do agente.

---

## Como usar

**O ciclo de cada tarefa:**

```
git switch main → git pull --ff-only → pula a tarefa com branch remota → git switch -c
tarefa/T-0xx-… → push da branch vazia → plan mode da tarefa (guarda-de-escopo antes) →
executa → testes da mudança → revisores aplicáveis → commit → marca "feito" aqui → push e PR para a
main → próxima
```

**Em andamento é a branch remota, não o status** *(18/11/2026, T-059)*: a branch
`tarefa/T-0xx-…` é publicada **vazia, logo depois de criada** (`git push -u origin …`). Uma
branch `origin/tarefa/T-0xx-*` diz a toda sessão que a tarefa já tem dona — ninguém escreve
`em andamento` na `main`, porque o `feito` da branch só chega lá com o merge. O
`/proxima-tarefa` e o hook de abertura pulam as tarefas `a fazer` com branch remota e dizem
quais pularam; se a escolhida depender de uma pulada, a sessão para e avisa. Tarefa
abandonada volta para a fila apagando a branch dela no origin. **O merge do PR apaga a branch**
*(18/11/2026 — "Automatically delete head branches" ligado no GitHub)*: o `feito` chega à `main`
no mesmo merge que tira a branch do origin, sem janela em que a tarefa pareça livre.

**Troca de branch é sempre com `git switch`** *(17/11/2026, T-054)*: `git checkout` pede
confirmação, porque `git checkout <ref> <arquivo>` sobrescreve o arquivo
(`claude/orquestracao-e-modelos.md` §4.3).

`/clear` entre tarefas — uma tarefa, uma sessão, uma branch, um PR.

**O prompt de abertura de cada sessão** *(15/11/2026)*: Abra cada sessão com /clear e depois
/proxima-tarefa (o texto vive em .claude/commands/proxima-tarefa.md).

**De onde a tarefa sai e para onde volta** *(16/11/2026; antes, tudo saía da `e3.5`)*: Cada
tarefa sai da main atualizada (`git switch main` + `git pull --ff-only`), numa branch criada
com `git switch -c tarefa/T-0xx-titulo-curto`, e volta por PR para a main
(merge commit; o campo Merge diz se o agente pode pedir o merge ou se é manual). Merge na main é
deploy.

**Ordem de execução** *(16/11/2026)*: a ordem física da fila, com uma exceção na Base —
**T-001 → T-046 → T-044 → T-054 → T-002…** (as feitas são puladas); a **T-059** *(18/11)* fica
no fim da Base, antes da T-055. As tarefas *"fechar …"*
(T-047 a T-051) ficam no ponto em que a etapa delas termina. Da triagem de 16/11: **T-055 e
T-058** ficam logo depois da T-006 e antes da T-007, nessa ordem; **T-056** fica logo depois da
T-053; **T-057** fica logo depois da T-012; **T-037** [D5] sai de *"Telas finais"* e vai para
logo antes da T-047. Cada uma já está nessa posição física na fila — é ela que o hook de
abertura lê.

**Ordem de 19/11/2026:** **T-061 primeiro** (no fim da Base, a primeira `a fazer` da ordem
física); depois **T-060 → T-007 → …** na ordem física, com **T-062** logo antes da T-011,
**T-063** logo depois da T-033, **T-064 e T-065** logo depois da T-020, nessa ordem, e **T-042**
depois da T-043, na seção *"— Antes do oficial —"*. Também já estão nessas posições físicas.
**T-066** *(19/11, da revisão de segurança da T-061)* fica no fim do *"— Endurecimento —"*,
logo antes da T-051 — antes do piloto (T-043). **T-067** *(20/11, das decisões de design de
19/11)* fica **logo depois da T-021**, antes da T-022: precisa do worker, e a varredura da T-022
lê o `EXPIRADO` que ela grava.

**Ordem de 22/11/2026:** **T-068** *(sobra do recorte do `architecture.md`, PR #47)* fica no
fim da Base, logo antes de *"— Fixo —"*: as sessões seguintes leem os documentos que ela
corrige. **T-069 a T-080** *(decisões de arquitetura de 21 e 22/11)* ficam na seção nova
*"— Cadastro do fornecedor, back-office e páginas legais —"*, logo antes do *"— Endurecimento
—"* — antes do fechamento da E7 (T-051) e do piloto (T-043) —, na ordem ~~**T-080 →**~~ ~~**T-069 →**~~ *(25/11: a T-069 foi para logo depois da T-057 —
Ordem de 25/11 abaixo)* **T-070 → T-071 → T-072 → T-073 → T-074 → T-076 → T-075 → T-077 → T-078 →
T-079**. T-011, T-035,
T-036, T-037, T-042 e T-065 ganharam critérios; a T-042 passa a depender da T-080 (e-mail).
*Ajuste de 22/11 (respostas do item 0 do PR #50):* **a T-080 fica logo antes da T-014**, na E3.5,
e a T-014 depende dela — a recuperação de senha manda e-mail.

**Ordem de 25/11/2026:** **a T-069 vai para logo depois da T-057, antes da T-013.** A T-013 mostra
a razão social no checkout (*"Confira se o recebedor é {razão social}"*), e a razão social nasce
na T-069; além disso, cada tarefa que roda antes dela espalha mais leitura de `Fornecedor.ativo`,
que a T-069 substitui pelo status. **A T-070 continua depois da T-069 e da T-080**, na seção
*"— Cadastro do fornecedor, back-office e páginas legais —"*. A T-069 já está nessa posição
física.

**Parou?** Se a tarefa tocar a **lista de parada** (orquestração §10.4) ou uma condição do
campo *para se*, ela vira `parado`, com o motivo em uma linha, e a sessão passa à próxima que
não dependa dela.

**Pendência de design para a tela** *(16/11/2026)*: toda tarefa que constrói tela para se
houver pendência aberta para essa tela em *"Pendências para o designer"*
(`docs/telas.md`). Quando o designer resolve uma pendência, a linha dela é marcada como
resolvida naquela seção, e a tarefa volta a andar.

**"Atualizar no Project"** *(16/11/2026)*: toda sessão que mexe em documentação, seja tarefa,
fechamento de etapa ou outra, termina com esse bloco. Ele lista o caminho completo de cada
`.md` que mudou na sessão. Se nenhum mudou, o bloco diz *"Nada para atualizar no Project"*.

**Ids nunca são reaproveitados.** Tarefa abandonada fica na fila como `descartado`, com o
motivo.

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
| **Status** | `a fazer` · `em andamento` · `feito` · `parado` · `descartado` |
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
  notificações, porque ali o CI verde não prova o comportamento** *(18/11/2026; antes, o padrão
  era `manual`)*. Conta o que está no campo **Revisores**: `revisor-de-agenda`,
  `revisor-financeiro` ou `revisor-de-notificacoes`. Fora isso, `manual` é exceção marcada pela
  Thábata — nunca pelo agente. Motivo de o padrão virar `auto`: PR esperando merge à mão deixa
  a `main` dizendo `a fazer` (o caso do #16, na T-059).
- **Tarefas *"fechar …"* (T-047 a T-051) são sempre `manual`: o PR do fechamento leva os achados
  da revisão, e eles precisam ser lidos antes de a etapa ser dada como fechada** *(18/11/2026)*.
  Vale independentemente dos Revisores da tarefa.
- **O campo diz o que acontece de fato** *(23/11/2026)*: o `rodar-fila` roda em Opus toda tarefa
  com revisor de segurança ou com `opus` no campo **Modelo / esforço**, e sessão em Opus tem
  sempre merge manual (`scripts/rodar_fila.py`, `escolher_modelo`). Por isso T-014, T-016,
  T-038, T-040, T-041, T-042, T-052, T-062, T-065, T-068 e T-078 passaram de `auto` para
  `manual` (issue #60).
  Merge `auto` decide o modelo; quem decide o toque no merge é o portão, pelos caminhos do PR
  (25/11).
- Merge na `main` **é deploy** (`autoDeployTrigger: checksPass`) e não há branch protection.

**Regras do campo `Tipo`** *(20/11/2026 — orquestração §10.1, "Modelo no `rodar-fila`")*:

- Quem escreve a tarefa preenche: **`documento`** (só `.md` em `docs/` ou `claude/`) ou
  **`código`**. ~~Sem o campo, a tarefa conta como código.~~ **Sem o campo, ou com um valor
  fora da lista (ou sem crase), a tarefa roda em Opus e nunca tem merge sem toque** — o
  `rodar-fila.sh` escolhe o Opus, e o portão do merge lê o `Tipo` na fila da `main` e pergunta
  *(21/11/2026: antes, sem `Tipo` valia código e Sonnet; `Tipo` inválido valia documento)*.
- **O modelo** (orquestração §10.1, *"Modelo no `rodar-fila`"*): Opus `high` com Merge
  `manual`, revisor de agenda, financeiro, notificações ou segurança, `opus` no campo
  **Modelo / esforço** *(22/11/2026)*, ou sem `Tipo` válido; o resto em Sonnet — `documento`
  em `medium`, `código` em `medium`, ou `high` se o campo **Modelo / esforço** pedir `high` ou
  mais *(21/11/2026: antes, o esforço do campo valia inteiro)*. O campo só sobe o modelo,
  nunca desce: `sonnet` declarado onde a regra manda Opus continua Opus, e `opusplan` não
  conta como `opus`. O script nunca passa `opusplan`.
- **O `Tipo` liga a trava:** tarefa `documento` cujo PR traga código não tem merge sem toque —
  o portão deixa para o merge manual.
- **PR que muda `Tipo`, `Revisores`, `Merge` ou `Modelo / esforço` de qualquer tarefa da fila
  nunca tem merge sem toque** — o portão compara os quatro com a fila da `main` *(21/11/2026,
  T-066 regra 10; `Modelo / esforço` desde 22/11/2026)*.
- A fila é conferida a cada commit só de documento (`python3 scripts/fila.py --conferir -`,
  com a fila do stage): Status, Merge, Modelo / esforço e `Tipo` fora do formato barram o
  commit.

---

## Tarefas

> **Ordem de 15/11/2026.** Os grupos seguem a dependência técnica; dentro de cada um, a ordem
> é a dos ids. **Para se** foi conferido contra a lista de parada (orquestração §10.4): o item
> vai entre parênteses. *"Função nova (`docs/arch/telas.md` §17.3)"* é parada do `docs/arch/telas.md` §17.3, não do
> §10.4. Migration de **tabela ou coluna nova passa** (§10.4 item 1).

**— Base —**

### T-001 · pre-commit pula o pytest se o commit só tem `docs/`

| | |
|---|---|
| **Etapa** | infra |
| **Modelo / esforço** | `opusplan` · `medium` |
| **Revisores** | *nenhum (§3.1.1)* |
| **Status** | `feito` |
| **Merge** | `manual` |

**Objetivo.** Commit que só toca `docs/` não roda o pytest; o grep de segredo e o ruff
continuam rodando sempre.

**Referência.** backlog · `.githooks/pre-commit` · `claude/ambiente-desenvolvimento.md` (hook de
pre-commit).

**Pronto quando.**
- testes: commit só com `docs/` → o hook não chama o pytest; commit com um `.py` → chama
  (controle positivo); o grep de segredo roda nos dois.
- tela: não tem — infra.

**Para se.** Mexe em `.githooks/` (item 4) — mostra o diff do hook antes de aplicar.

### T-046 · pre-commit rápido: marcar os testes lentos e o hook rodar só os outros

| | |
|---|---|
| **Etapa** | infra |
| **Modelo / esforço** | `opusplan` · `medium` |
| **Revisores** | `revisor-de-testes` |
| **Status** | `feito` |
| **Merge** | `manual` |

**Objetivo.** Os testes lentos ganham um marcador do pytest e o hook de pre-commit roda só os
outros; o CI continua rodando a suíte inteira. Hoje a suíte leva ~6 min no hook.

**Referência.** `claude/ambiente-desenvolvimento.md` (hook de pre-commit) · T-001.

**Pronto quando.** *(ajustado em 16/11/2026: era "menos de 1 min". Com marcador, menos de 1
min só sairia tirando do hook testes de domínio. Decisão da Thábata: marcar o seed e os
transacionais, e deixar o `pytest-xdist` registrado como a próxima alavanca)*
- testes: o hook fica abaixo de ~90 s (medido: 69–87 s, varia entre execuções); o CI roda tudo; nenhum teste fica sem
  rodar no CI.
- tela: não tem — infra.

**Feito (16/11/2026).** `lento` marca o `test_seed_demo.py` inteiro e todo
`django_db(transaction=True)`, este pelo `conftest.py`. O hook roda `pytest -m "not lento"`:
886 testes em 69–87 s, contra ~5 min 20 s da suíte inteira (959). Testes em
`tests/test_marcador_lento.py` e `tests/test_pre_commit.py`. Usar o `pytest-xdist` quando o
hook passar de 2 min, com aprovação de dependência nova (§10.4 item 3).

**Para se.** Exigir dependência nova, ex.: `pytest-xdist` (item 3) · mexe em `.githooks/`
(item 4).

### T-044 · hook de abertura de sessão (lembrete de etapa)

| | |
|---|---|
| **Etapa** | infra |
| **Modelo / esforço** | `opusplan` · `medium` |
| **Revisores** | *nenhum (§3.1.1)* |
| **Status** | `feito` |
| **Merge** | `manual` |

**Objetivo.** No `SessionStart`, imprimir:
1. a próxima tarefa `a fazer` da `docs/fila.md`, com id, título e "Modelo / esforço";
2. se o modelo for `opus`, *"Rode /model opus e /effort <esforço> antes do /proxima-tarefa"*;
3. o lembrete de plan mode e de `/clear`;
4. a disciplina de revisores do §3.1.1.

Quando a próxima tarefa for *"fechar …"*, imprime em destaque: **"Fechamento de etapa: revisão
com os revisores do projeto"**.

**Referência.** `claude/orquestracao-e-modelos.md` §4.1, §4.2 · `.claude/hooks/lembrete-etapa.sh`.

**Pronto quando.**
- testes: abrir uma sessão nova mostra a tarefa certa; com a fila vazia ou só com tarefas
  `parado`, avisa em vez de falhar; o script fica em `.claude/hooks/`, registrado no
  `.claude/settings.json` do repositório.
- tela: não tem — infra.

**Para se.** Precisar de dependência fora de bash/coreutils · mexe em `.claude/settings.json`
(item 4).

**Feito (16/11/2026).** O hook lê a `docs/fila.md` (só depois de `## Tarefas`, fora de bloco de
código, na ordem física) e imprime os quatro itens, o destaque de fechamento e, como já fazia,
a lista de parada do §10.4. Fila sem `a fazer` avisa e lista as `parado`. `.claude/etapa` foi
apagado — a etapa e o modelo vêm da tarefa. `settings.json` não mudou (o registro já existia);
o `python3` do JSON já era usado pelo hook. Testes em `tests/test_lembrete_etapa.py`.

### T-054 · allowlist do Claude Code: migration e seed pedem confirmação; `git checkout` restrito

| | |
|---|---|
| **Etapa** | infra |
| **Modelo / esforço** | `opusplan` · `low` |
| **Revisores** | `revisor-de-seguranca` |
| **Status** | `feito` |
| **Merge** | `manual` |

**Objetivo.** Em `.claude/settings.json`, `migrate*`, `makemigrations*` e `seed_demo*` saem do
`allow` e vão para `ask` [D4]; `git checkout *` vira só as formas que não sobrescrevem arquivo
(troca de branch e `-b`), e o resto pede confirmação.

**Referência.** `docs/status.md` §12 A10.

**Pronto quando.**
- testes: os três comandos pedem confirmação; `git checkout <ref> <arquivo>` pede confirmação;
  trocar de branch continua sem pedir (controle).
- tela: não tem — infra.

**Para se.** Mexe em `.claude/settings.json` (item 4) — mostra o diff antes.

**Feito** *(17/11/2026)*. Nenhuma regra com `*` separa `git checkout <ref> <arquivo>` de
`git checkout <branch>`, e `ask` vence `allow`; por isso, decidido pela Thábata na sessão:
`git checkout *` **inteiro** vai para `ask`, e trocar/criar branch passa a ser `git switch main`
/ `git switch -c …` (já liberado). O `ask` cobre também `python`, `.venv/bin/python3` e
`./manage.py`, que não estavam em lista nenhuma e no modo `auto` cairiam no classificador. Da
revisão de segurança: o `deny` do `switch` passou a pegar a opção também depois do argumento
(`git switch main -f` caía no `allow`), `git restore *` foi para `ask` e o `flush` ganhou as
mesmas cinco formas do `manage.py`. Teste em
`tests/test_permissoes_claude.py`; regra em `claude/orquestracao-e-modelos.md` §4.3.

### T-002 · marca: `BRAND`, context processor, `@theme`, fonte, logo e os 12 "Pet Hub"

| | |
|---|---|
| **Etapa** | E3.5 |
| **Modelo / esforço** | `opusplan` · `high` |
| **Revisores** | `revisor-de-codigo` |
| **Status** | `feito` |
| **Merge** | `manual` |

**Objetivo.** A marca vira configuração — `BRAND` + context processor, `@theme` com os tokens
(inclusive 22 e 28 px), fonte e logo — e os 12 "Pet Hub" de tela saem, com a concordância
feminina (*"da Auzza"*, *"pela Auzza"*).

**Referência.** `docs/status.md` L7 e §7 · `docs/marca-identidade.md` · `architecture.md` §6
(linha da marca, 14/11).

**Pronto quando.**
- testes: nenhum template nem texto de tela vindo de Python contém "Pet Hub"; o context
  processor entrega `BRAND`; os testes que cravavam "Pet Hub" passam com a marca.
- tela: `base.html` com logo e fonte nos três tamanhos; 403 e carrinho com *"da {marca}"*.

**Para se.** `config/settings.py` — context processor e `BRAND` (item 4) · houver pendência aberta para esta tela em *"Pendências para o designer"* (`docs/telas.md`).

### T-003 · toque 48 px (tutor) / 56 px (balcão) + 91 cores cruas → tokens

| | |
|---|---|
| **Etapa** | E3.5 |
| **Modelo / esforço** | `opusplan` · `medium` |
| **Revisores** | *nenhum (§3.1.1)* |
| **Status** | `feito` — 17/11/2026 |
| **Merge** | `auto` |

**Objetivo.** Todo controle clicável atinge 48 px no tutor e 56 px no balcão, e as 91 classes de
cor crua do Tailwind viram os tokens do `@theme` *(depois da T-002)*.

**Referência.** `docs/status.md` L8, L9 e §7 · `docs/marca-identidade.md` §3 ·
`claude/ambiente-desenvolvimento.md` (frontend).

**Pronto quando.**
- testes: os 2 asserts de classe crua de `tests/test_frontend.py` passam a conferir token;
  nenhuma classe de cor crua do Tailwind em `templates/`.
- tela: CTAs, pílulas, checkboxes e links de texto com a área mínima, nos três tamanhos.

**Para se.** Houver pendência aberta para esta tela em *"Pendências para o designer"* (`docs/telas.md`).

### T-004 · seed de desenvolvimento do teste do MVP

| | |
|---|---|
| **Etapa** | dev |
| **Modelo / esforço** | `opusplan` · `medium` |
| **Revisores** | *nenhum (§3.1.1)* |
| **Status** | `feito` |
| **Merge** | `manual` |

**Objetivo.** O seed monta o teste: **Pet Shop fixo inventado com taxi dog** (veículo, motorista
`DIRIGE`, deslocamento, teto); **Studio Pet Móvel** (3 vans; SBC, Santo André e São Caetano;
seg–sex 8h–17h, sáb 8h–15h; **todas as vagas em Santo André**; banho, tosa higiênica, tosa na
máquina, tosa na tesoura, trimming, stripping, unhas, ouvido); tutores e pets fictícios em volume,
com reservas nos próximos dias; logins por perfil (vários tutores, dono do Studio, dono do fixo,
operador da van, operador/motorista do fixo); `deslocamento_medio_minutos` nos móveis; roteiro de
testar-telas por perfil e aparelho.

**Referência.** `docs/status.md` L6, L10 (seed) e §8 · `docs/arch/telas.md` §17.8 ·
`claude/testar-telas.md`.

**Pronto quando.**
- testes: o seed roda num banco vazio e de novo sem erro; todo móvel tem
  `deslocamento_medio_minutos`; o Studio tem 3 vans e vagas só em Santo André; cada login abre a
  tela do perfil dele.
- tela: `claude/testar-telas.md` com o roteiro por perfil e aparelho, percorrido uma vez.

**Para se.** —

### T-005 · ambiente de demonstração

| | |
|---|---|
| **Etapa** | infra |
| **Modelo / esforço** | `opusplan` · `high` |
| **Revisores** | `revisor-de-seguranca` |
| **Status** | `feito` — 17/11/2026 |
| **Merge** | `manual` |

> *17/11/2026:* **feito no código**:
> - `PETHUB_AMBIENTE` e `SEED_DEMO_BANCO` em `config/settings.py`;
> - o portão do seed olha o banco conectado, não o `DEBUG`, e recusa banco com conta fora de
>   `@pethub.test`;
> - o `admin` do seed tem senha própria;
> - `pethub-demo` no `render.yaml`, plano Free (decidido em 17/11);
> - a rota `/demonstracao/erro/`.
>
> **Fica com a Thábata**, e o passo a passo está em `claude/testar-telas.md`:
> 1. criar o branch `demonstracao` no Neon e, dentro dele, o banco vazio `pethub_demo`;
> 2. preencher as variáveis `sync: false` do `pethub-demo`;
> 3. rodar `seed_demo --teste` contra o branch;
> 4. conferir o `/health/` 200;
> 5. provocar o erro do G51 e conferir o evento no Sentry.
>
> ✅ *17/11/2026:* **os cinco passos manuais estão feitos.**
> - **No ar:** `pethub-demo` em `https://pethub-demo.onrender.com`, com o banco `peethub_demo` no
>   branch `demonstracao` do Neon. O seed `--teste` rodou e o `/health/` responde 200.
> - **G51 conferido no JSON de um evento real:** o CEP não aparece em nenhum dos três caminhos.
>   - corpo: `"data": ""`, com `_meta` `!config`;
>   - breadcrumbs: sem a chamada ao ViaCEP;
>   - variáveis: frames sem valores.
> - **Achado novo no mesmo evento:** o IP do visitante vai ao Sentry. Virou o **A22**
>   (`docs/status.md` §12) e foi para a **T-040**.

**Objetivo.** Serviço Render separado + branch do Neon para o teste do MVP; o seed só roda ali,
liberado por variável explícita, **nunca em produção**.

**Referência.** `docs/arch/hospedagem.md` §13.4 (nota de 15/11) · `architecture.md` §6 (linhas de 15/11).

**Pronto quando.**
- testes: o seed recusa rodar sem a variável e em produção; roda com ela (controle positivo).
- G51 *(16/11)*: provocar um erro controlado no ambiente de demonstração e conferir no Sentry
  que o evento não traz CEP, corpo da requisição nem variáveis locais.
- testes *(16/11)*: `DEBUG=True` sozinho não libera o seed; só a variável explícita (A11).
- tela: a URL de demonstração no ar, com o seed e `/health/` 200.

**Para se.** `config/settings.py` e `render.yaml` (item 4).

### T-059 · branch remota marca a tarefa em andamento

| | |
|---|---|
| **Etapa** | infra |
| **Modelo / esforço** | `opusplan` · `low` |
| **Revisores** | `revisor-de-testes` |
| **Status** | `feito` |
| **Merge** | `manual` |

> *18/11/2026:* entrou no topo da ordem de execução, antes da T-055. A T-054 virou dois PRs
> (#16 e #18): o `feito` só chega à `main` com o merge, e o #16 ficou ~7 h aberto com
> `Merge: manual` — nesse tempo, a `main` dizia `a fazer` e outra sessão refez a tarefa.

**Objetivo.** Tarefa com branch remota `origin/tarefa/T-0xx-*` conta como em andamento, sem
ninguém escrever na `main`.

**Referência.** `claude/orquestracao-e-modelos.md` §4.2 e §10.3 · PRs #16 e #18.

**Pronto quando.**
- testes: com uma branch remota da próxima tarefa, o hook aponta a seguinte e lista a pulada;
  sem branch, segue igual (controle).
- regra do push imediato registrada em *"Como usar"* e na §10.3 da orquestração.
- tela: não tem — infra.

**Para se.** Mexe em `.claude/` (item 4) — mostra o diff antes.

**Feito** *(18/11/2026)*. O `/proxima-tarefa` publica a branch vazia logo depois de criá-la,
pula toda tarefa `a fazer` que já tenha branch remota (dizendo qual e por quê) e para se a
escolhida depender de uma pulada. O hook faz `git fetch --prune` (prazo de 10 s,
`GIT_TERMINAL_PROMPT=0`), pula as mesmas tarefas e imprime a linha *"Em PR / em andamento"*;
fetch que falha ou passa do prazo vira aviso e a checagem usa as refs que já tem. A branch em
que a sessão está não conta (retomar ou `/clear` na própria tarefa), e repositório sem `origin`
fica quieto. Só entram na lista tarefas
`a fazer`/`em andamento`: branch de tarefa terminada pode sobrar no origin — PR fechado sem
merge (a `T-054-allowlist-ask`) ou branch de antes de o merge passar a apagá-la *(18/11)*.
Testes em `tests/test_lembrete_etapa.py`, com origin bare e dois
clones — sem rede, sem `gh`.

### T-061 · fila sem supervisão: merge sem toque nas `auto`, `rodar-fila.sh`, "decida e registre" e issues

| | |
|---|---|
| **Etapa** | infra |
| **Modelo / esforço** | `opus` · `high` |
| **Revisores** | `revisor-de-seguranca` |
| **Status** | `feito` |
| **Merge** | `manual` |

> *19/11/2026:* entrou no topo da ordem de execução, antes da T-060.

**Objetivo.** A fila anda sem a Thábata na frente do terminal: as tarefas `auto` fazem merge
sem toque, um script roda uma tarefa depois da outra, e o que precisa de decisão dela vira issue
no GitHub em vez de sessão esperando resposta.

1. **Merge sem toque nas tarefas `auto` até o piloto (G50).** Tirar o `ask` do merge quando a
   tarefa é `auto`, o CI está verde e os revisores não têm achado bloqueante; as `manual`
   continuam parando no PR. Registrar no G50 e na §10.5 da orquestração: *"o toque volta antes
   do piloto com tutor real"*. Se o `settings.json` não permitir separar `auto` de `manual`,
   propor a alternativa e parar.
2. **Script `scripts/rodar-fila.sh`.** Roda o Claude Code em modo não interativo, uma tarefa por
   vez (`/proxima-tarefa`), cada uma num processo novo. **Nunca espera resposta:** tarefa que
   precisa de decisão vira `parado`, com uma issue `decisão` (item 4), e o script segue para a
   próxima tarefa independente; pula as que dependem de uma parada ou de um PR aberto, dizendo
   por quê. **Uma tarefa por vez, nunca duas sessões simultâneas.** Antes de pedir o merge, faz
   merge da `main` atual na branch e resolve os conflitos de `.md`. **Para de vez** quando não
   houver tarefa independente, ao atingir o limite N (parâmetro) ou com CI vermelho duas vezes
   seguidas. No fim, um log com três listas: **feitas**, **paradas com a pergunta**, **PRs
   esperando merge**. Documentar em `claude/ambiente-desenvolvimento.md`.
3. **"Decida e registre", com limite**, no `.claude/commands/proxima-tarefa.md` e na §10 da
   orquestração: *"Quando houver mais de uma opção boa, pergunte se a escolha (a) vai ser a base
   de outra tarefa (formato de dado, contrato de serviço, modelo), (b) muda o que o usuário vê
   ou a regra de produto, (c) toca agenda ou dinheiro, ou (d) está na lista de parada. Nesses
   casos, pare e pergunte. Nos demais, escolha a recomendada, siga e registre em 'Decisões
   tomadas' no PR, com a alternativa descartada em uma linha."*
4. **Issues `decisão`.** Tarefa que para por decisão da Thábata abre uma issue — título
   *"T-0xx · {pergunta curta}"*; corpo com o contexto em 2–3 linhas, as opções numeradas e a
   recomendação. Antes de escolher a próxima tarefa, o script confere as issues `decisão` com
   comentário da Thábata posterior à abertura: aplica a resposta, devolve a tarefa para
   `a fazer`, comenta *"aplicado em {commit}"* e fecha. Resposta ambígua: pergunta na issue e a
   deixa aberta.
5. **Issues `aplicar`.** O corpo é um prompt da Thábata; o script aplica numa branch própria,
   abre o PR (`manual` se tocar a lista de parada, `auto` se não), comenta o link e fecha a
   issue. Prompt ambíguo ou que contradiz um documento: pergunta na issue e a deixa aberta.
   *(20/11/2026: a issue não fecha mais quando o PR abre. O PR leva `Closes #N`, e ela fecha
   no merge, automático ou manual. O script comenta na issue no início e no fim da sessão.
   `orquestracao-e-modelos.md` §10.4.2.)*

**Referência.** `claude/orquestracao-e-modelos.md` §10, §10.3, §10.4, §10.5 · G50 ·
`.claude/settings.json` · `.claude/commands/proxima-tarefa.md` ·
`claude/ambiente-desenvolvimento.md` · T-059 (branch remota = em andamento).

**Pronto quando.**
- testes: tarefa `auto` com CI verde e revisores sem bloqueante faz o merge sem pedir; tarefa
  `manual` continua parando no PR (controle); o script abre a issue da tarefa parada e segue para
  a próxima independente, pula a dependente de uma parada ou de PR aberto dizendo por quê, nunca
  roda duas sessões ao mesmo tempo, e para no limite N, sem tarefa independente e no segundo CI
  vermelho seguido; o log final traz as três listas; issue `decisão` respondida é aplicada e
  fechada com *"aplicado em {commit}"*, e a ambígua fica aberta com a pergunta; issue `aplicar`
  vira PR com o Merge certo.
- regra registrada no G50, na §10 e na §10.5 da orquestração, no `/proxima-tarefa` e em
  `claude/ambiente-desenvolvimento.md`.
- tela: não tem — infra.

**Para se.** Mexe em `.claude/` (item 4) — mostra o diff antes · o `settings.json` não permitir
separar `auto` de `manual` no merge — propõe a alternativa e para · dependência nova (item 3).

**Feito** *(19/11/2026)*. **O `settings.json` não separa `auto` de `manual`.** Regra de MCP
casa só o nome da tool, e um hook que responde `allow` não vence uma regra `ask` (testado em
`claude -p`). A alternativa aprovada no plano foi tirar o merge do `ask` e criar o **portão do
merge** (`.claude/hooks/portao-merge.py`, hook `PreToolUse`). Ele libera sem toque só quando
tudo vale:
- tarefa `auto` na fila da `main` lida no GitHub;
- CI `test` verde;
- `expectedHeadSha` conferido;
- PR da conta do `gh`, sem fork;
- nada da lista de parada por caminho;
- o PR não muda nenhum Merge da fila.

No resto o portão pergunta, e falha bloqueia.

**Lombadas e travas em volta do portão:**
- `.claude/**` sob `ask` de Edit e Write;
- `deny` de `gh pr merge`, `gh api`, `gh issue`, `gh label`, push para a `main`,
  `git push --no-verify` e das tools do MCP que commitam direto ou escrevem em issue;
- **`.githooks/pre-push`**, que recusa todo push para a `main`;
- portão com `python3 -I`. Riscos aceitos até o piloto (o `deny` é contornável pelo terminal;
  a `main` não tem proteção no servidor) → **T-066**.

**`scripts/rodar-fila.sh`** (Python stdlib + `gh`) roda uma sessão `claude -p` por vez, com
trava. Ordem e regras:
- decisões respondidas primeiro, depois issues `aplicar`, depois a próxima tarefa;
- pula a tarefa com branch remota e a que depende dela, dizendo por quê;
- parada vira issue `decisão`;
- só aplica texto de `thabata-orbeteli` não editado por outra conta;
- para no `-n`, sem trabalho ou no 2º CI vermelho seguido;
- o log traz as três listas.

**Também ficou registrado:**
- "Decida e registre" no `/proxima-tarefa` e na §10.4.1;
- modo sem supervisão na §10.4.2;
- G50 e §10.5 com o toque **antes do oficial**.

Testes em `tests/test_portao_merge.py`, `tests/test_rodar_fila.py` e
`tests/test_pre_push.py`. Revisão de segurança: os bloqueantes que dependiam de código foram
corrigidos (fila lida no GitHub, portão autocontido, lista de parada ampliada, branch presa à
sessão, push na `main`). Fica com a Thábata: apagar a linha do merge no
`.claude/settings.local.json`.

### T-068 · referências ao `architecture.md` que o recorte deixou apontando errado

> *22/11/2026:* sobra do recorte do `architecture.md` em núcleo + `docs/arch/` (PR #47, merge
> `cb58ba9`). As referências com `§` foram corrigidas lá; estas não usam `§` e ficaram de fora.
> **Elas não quebram:** continuam abrindo o `architecture.md`, que foi de 4.124 para 688 linhas,
> e passam a apontar para conteúdo diferente e errado. A lista completa está aqui embaixo, para
> não depender da descrição do PR.

| | |
|---|---|
| **Etapa** | infra |
| **Modelo / esforço** | `opus` · `high` |
| **Revisores** | *nenhum (§3.1.1)* |
| **Tipo** | `documento` |
| **Status** | `feito` |
| **Merge** | `manual` |

**Objetivo.** Fazer as 150 referências abaixo apontarem para o arquivo onde a seção mora hoje:
8 por número de linha, 13 por prosa com o nome do arquivo e 129 números de seção sem `§`
dentro do `architecture.md` e de `docs/arch/`.

**Referência.** Mapa *"Onde está cada decisão"* no topo do `docs/architecture.md` — a tabela de
destino de cada seção. A regra é a mesma do PR #47:
- **só prefixo ou nome de arquivo, nunca o número da seção**, e nenhuma outra palavra muda;
- **nada de `sed`** — arquivo por arquivo, referência por referência;
- **referência ambígua fica sem alteração e vai listada no PR**, com o motivo. Prefixo errado
  é pior que prefixo ausente;
- referência por número de linha vira referência por seção (`docs/arch/<arquivo>.md` §N), pela
  coluna *"Seção da linha no original"* — mas **só se o assunto citado bate com aquela
  seção**. Várias já estavam quebradas antes do recorte (a 2713 caía no §11; as linhas 1698 e
  2928 estavam em branco): essas vão para a lista de ambíguas, com o conteúdo da linha.

**1. Por número de linha — 8.**

O `architecture.md` passou de 4.124 para 688 linhas. A coluna *original* é o que havia naquela linha em `efe2f5b` (antes do recorte). Várias já não batiam com o assunto citado mesmo antes do recorte.

| Onde | Cita | Seção da linha no original | Conteúdo da linha no original |
|---|---|---|---|
| `docs/status.md:17` | `architecture.md:2713` | §11 | tem gateway (§6) |
| `docs/status.md:28` | `architecture.md:2290` | §8.20 | ✅ *14/11/2026* — **sugestão automática de van** pelo que já está declarado (*"a Van 2 já está em |
| `docs/status.md:101` | `architecture.md:1698` | §3.9.5 | `(linha em branco)` |
| `docs/status.md:168` | `architecture.md:1019` | §3.6.2 | regra do que se pode vender a um pet num lugar só: célula do porte e da pelagem dele, de |
| `docs/status.md:170` | `architecture.md:528` | §3.5.3 | > ⚠️ **No fornecedor móvel quem faz esse papel é a `ParadaMovel`** — 3.5.5.1. |
| `docs/status.md:181` | `architecture.md:2713` | §11 | tem gateway (§6) |
| `docs/status.md:187` | `architecture.md:2928` | §13.8 | `(linha em branco)` |
| `docs/superpowers/plans/2026-09-09-e0-scaffold.md:12` | `architecture.md:942` | §3.6.2 | - **A migration entrou sem backfill** porque `agendamentos_agendamento` estava **vazia em |

**2. Por prosa, com o nome do arquivo e o número sem `§` — 13.**

| Onde | Número | Agora está em | Trecho |
|---|---|---|---|
| `docs/cancelamentos.md:199` | 3.7.4 | `docs/arch/modelagem-dados.md` | > perguntas 12 e 13; `architecture.md` 3.7.4, origem `CLIENTE` nas duas): |
| `docs/cancelamentos.md:204` | 3.7.3 | `docs/arch/modelagem-dados.md` | >    (`tutor-agendamentos.html` C4). Vale até a reserva expirar (20 min, `architecture.md` 3.7.3). |
| `docs/cancelamentos.md:205` | 3.3 | `docs/arch/modelagem-dados.md` | > 2. **O pet faleceu** (`architecture.md` 3.3). As reservas futuras dele são canceladas **sem |
| `docs/cancelamentos.md:592` | 3.7 | `docs/arch/modelagem-dados.md` | > ✅ **Fechado na sub-decisão 3.7** de `architecture.md`. O dinheiro está no **`docs/arch/financeiro.md` §14**. |
| `docs/cancelamentos.md:632` | 3.7 | `docs/arch/modelagem-dados.md` | \| ~~C11~~ \| Campos `motivo` / `origem` e custódia \| ✅ Fechado em `architecture.md` **3.7** *(26/08)* \| |
| `docs/catalogo-servicos.md:5` | 3.4 | `docs/arch/modelagem-dados.md` | > Alimenta a sub-decisão **3.4** de `docs/architecture.md`, **fechada em 25/08/2026**. |
| `docs/multiplos-pets.md:4` | 3.5 | `docs/arch/modelagem-dados.md` | > **3.5** (disponibilidade) e **3.6** (agendamento e itens) de `docs/architecture.md`. |
| `docs/multiplos-pets.md:4` | 3.6 | `docs/arch/modelagem-dados.md` | > **3.5** (disponibilidade) e **3.6** (agendamento e itens) de `docs/architecture.md`. |
| `docs/multiplos-pets.md:52` | 3.6.2 | `docs/arch/modelagem-dados.md` | > ✅ **P4 fechada** — `Reserva` está modelada em `architecture.md` **3.6.2**, e o dinheiro |
| `docs/multiplos-pets.md:269` | 3.3 | `docs/arch/modelagem-dados.md` | > ✅ ***19/11/2026 — pet que faleceu*** (`architecture.md` 3.3, `cancelamentos.md` §3; |
| `docs/multiplos-pets.md:288` | 3.6.2 | `docs/arch/modelagem-dados.md` | \| ~~P4~~ \| `Reserva` como entidade \| ✅ Fechada em `architecture.md` **3.6.2** e **`docs/arch/financeiro.md` §14** \| |
| `docs/notificacoes.md:709` | 3.5.4 | `docs/arch/modelagem-dados.md` | \| ~~N6~~ \| Modelagem de `ViagemTaxiDog` e `ParadaMovel` \| ✅ `architecture.md` **3.5.4** e **3.5.5** \| |
| `docs/notificacoes.md:709` | 3.5.5 | `docs/arch/modelagem-dados.md` | \| ~~N6~~ \| Modelagem de `ViagemTaxiDog` e `ParadaMovel` \| ✅ `architecture.md` **3.5.4** e **3.5.5** \| |

**3. Número de seção sem `§` dentro do `architecture.md` e de `docs/arch/` que agora aponta para outro arquivo — 129.**

Ex.: `capacidade em pets (3.5.4.1)` em `docs/arch/telas.md`; o 3.5.4.1 mora em `docs/arch/modelagem-dados.md`. Antes do recorte o arquivo era óbvio; agora não é.

| Onde | Número | Agora está em |
|---|---|---|
| `docs/arch/concorrencia-agenda.md:13` | 3.2 | `docs/arch/modelagem-dados.md` |
| `docs/arch/concorrencia-agenda.md:14` | 3.5.5.4 | `docs/arch/modelagem-dados.md` |
| `docs/arch/concorrencia-agenda.md:59` | 3.5.5.6 | `docs/arch/modelagem-dados.md` |
| `docs/arch/concorrencia-agenda.md:91` | 3.7.3 | `docs/arch/modelagem-dados.md` |
| `docs/arch/concorrencia-agenda.md:97` | 3.5.5.5 | `docs/arch/modelagem-dados.md` |
| `docs/arch/concorrencia-agenda.md:138` | 3.5.5.10 | `docs/arch/modelagem-dados.md` |
| `docs/arch/concorrencia-agenda.md:159` | 3.5.7 | `docs/arch/modelagem-dados.md` |
| `docs/arch/concorrencia-agenda.md:164` | 3.5.3 | `docs/arch/modelagem-dados.md` |
| `docs/arch/concorrencia-agenda.md:171` | 3.5.5.10 | `docs/arch/modelagem-dados.md` |
| `docs/arch/concorrencia-agenda.md:194` | 3.7.5 | `docs/arch/modelagem-dados.md` |
| `docs/arch/concorrencia-agenda.md:194` | 3.7.2 | `docs/arch/modelagem-dados.md` |
| `docs/arch/concorrencia-agenda.md:198` | 3.7.5 | `docs/arch/modelagem-dados.md` |
| `docs/arch/concorrencia-agenda.md:217` | 3.7.2 | `docs/arch/modelagem-dados.md` |
| `docs/arch/concorrencia-agenda.md:264` | 3.7.6 | `docs/arch/modelagem-dados.md` |
| `docs/arch/concorrencia-agenda.md:297` | 3.7.1 | `docs/arch/modelagem-dados.md` |
| `docs/arch/financeiro.md:11` | 3.7.3 | `docs/arch/modelagem-dados.md` |
| `docs/arch/financeiro.md:14` | 3.7.4 | `docs/arch/modelagem-dados.md` |
| `docs/arch/financeiro.md:38` | 3.6.7 | `docs/arch/modelagem-dados.md` |
| `docs/arch/financeiro.md:52` | 3.6.2 | `docs/arch/modelagem-dados.md` |
| `docs/arch/financeiro.md:67` | 3.7.4 | `docs/arch/modelagem-dados.md` |
| `docs/arch/financeiro.md:138` | 3.7.3 | `docs/arch/modelagem-dados.md` |
| `docs/arch/financeiro.md:173` | 3.6.5 | `docs/arch/modelagem-dados.md` |
| `docs/arch/financeiro.md:183` | 8.5 | `docs/arch/roadmap.md` |
| `docs/arch/modelagem-dados.md:45` | 8.3 | `docs/arch/roadmap.md` |
| `docs/arch/modelagem-dados.md:191` | 8.8 | `docs/arch/roadmap.md` |
| `docs/arch/modelagem-dados.md:430` | 8.18 | `docs/arch/roadmap.md` |
| `docs/arch/modelagem-dados.md:716` | 8.11 | `docs/arch/roadmap.md` |
| `docs/arch/modelagem-dados.md:764` | 8.5 | `docs/arch/roadmap.md` |
| `docs/arch/modelagem-dados.md:1283` | 8.16 | `docs/arch/roadmap.md` |
| `docs/arch/roadmap.md:17` | 3.9 | `docs/arch/modelagem-dados.md` |
| `docs/arch/roadmap.md:72` | 3.7.7 | `docs/arch/modelagem-dados.md` |
| `docs/arch/roadmap.md:90` | 3.8.7 | `docs/arch/modelagem-dados.md` |
| `docs/arch/roadmap.md:94` | 3.3.2 | `docs/arch/modelagem-dados.md` |
| `docs/arch/roadmap.md:107` | 3.8.6 | `docs/arch/modelagem-dados.md` |
| `docs/arch/roadmap.md:139` | 3.5.5.2 | `docs/arch/modelagem-dados.md` |
| `docs/arch/roadmap.md:145` | 3.5.5.2 | `docs/arch/modelagem-dados.md` |
| `docs/arch/roadmap.md:146` | 3.5.5.10 | `docs/arch/modelagem-dados.md` |
| `docs/arch/roadmap.md:166` | 3.6.5 | `docs/arch/modelagem-dados.md` |
| `docs/arch/roadmap.md:188` | 3.7.3 | `docs/arch/modelagem-dados.md` |
| `docs/arch/seguranca-lgpd.md:27` | 3.6.5 | `docs/arch/modelagem-dados.md` |
| `docs/arch/seguranca-lgpd.md:31` | 8.3 | `docs/arch/roadmap.md` |
| `docs/arch/seguranca-lgpd.md:41` | 3.8.5 | `docs/arch/modelagem-dados.md` |
| `docs/arch/seguranca-lgpd.md:43` | 3.6.10 | `docs/arch/modelagem-dados.md` |
| `docs/arch/seguranca-lgpd.md:60` | 3.6.2 | `docs/arch/modelagem-dados.md` |
| `docs/arch/seguranca-lgpd.md:104` | 8.22 | `docs/arch/roadmap.md` |
| `docs/arch/telas.md:241` | 8.3 | `docs/arch/roadmap.md` |
| `docs/arch/telas.md:412` | 3.8.4 | `docs/arch/modelagem-dados.md` |
| `docs/arch/telas.md:418` | 3.8.4 | `docs/arch/modelagem-dados.md` |
| `docs/arch/telas.md:477` | 3.7.3 | `docs/arch/modelagem-dados.md` |
| `docs/arch/telas.md:495` | 3.9.6 | `docs/arch/modelagem-dados.md` |
| `docs/arch/telas.md:580` | 3.5.5.2 | `docs/arch/modelagem-dados.md` |
| `docs/arch/telas.md:586` | 8.12 | `docs/arch/roadmap.md` |
| `docs/arch/telas.md:589` | 3.5.5.9 | `docs/arch/modelagem-dados.md` |
| `docs/arch/telas.md:590` | 3.5.5.6 | `docs/arch/modelagem-dados.md` |
| `docs/arch/telas.md:594` | 3.5.3 | `docs/arch/modelagem-dados.md` |
| `docs/arch/telas.md:614` | 3.7.4 | `docs/arch/modelagem-dados.md` |
| `docs/arch/telas.md:631` | 3.6.9 | `docs/arch/modelagem-dados.md` |
| `docs/arch/telas.md:638` | 8.3 | `docs/arch/roadmap.md` |
| `docs/arch/telas.md:651` | 3.5.4.1 | `docs/arch/modelagem-dados.md` |
| `docs/arch/telas.md:654` | 3.7.7 | `docs/arch/modelagem-dados.md` |
| `docs/arch/telas.md:697` | 3.5.4 | `docs/arch/modelagem-dados.md` |
| `docs/arch/telas.md:697` | 3.8.3 | `docs/arch/modelagem-dados.md` |
| `docs/arch/telas.md:698` | 3.5.4.5 | `docs/arch/modelagem-dados.md` |
| `docs/arch/telas.md:703` | 3.9.5 | `docs/arch/modelagem-dados.md` |
| `docs/arch/telas.md:705` | 3.9.6 | `docs/arch/modelagem-dados.md` |
| `docs/arch/telas.md:706` | 3.9.6 | `docs/arch/modelagem-dados.md` |
| `docs/arch/telas.md:737` | 3.7.4 | `docs/arch/modelagem-dados.md` |
| `docs/arch/telas.md:738` | 3.7.3 | `docs/arch/modelagem-dados.md` |
| `docs/arch/telas.md:763` | 3.7.3 | `docs/arch/modelagem-dados.md` |
| `docs/architecture.md:64` | 3.9 | `docs/arch/modelagem-dados.md` |
| `docs/architecture.md:256` | 3.3 | `docs/arch/modelagem-dados.md` |
| `docs/architecture.md:257` | 3.3.2 | `docs/arch/modelagem-dados.md` |
| `docs/architecture.md:266` | 3.9.3 | `docs/arch/modelagem-dados.md` |
| `docs/architecture.md:266` | 3.7.5 | `docs/arch/modelagem-dados.md` |
| `docs/architecture.md:267` | 8.20 | `docs/arch/roadmap.md` |
| `docs/architecture.md:318` | 3.5.4.2 | `docs/arch/modelagem-dados.md` |
| `docs/architecture.md:327` | 3.9.5 | `docs/arch/modelagem-dados.md` |
| `docs/architecture.md:338` | 3.5.5.2 | `docs/arch/modelagem-dados.md` |
| `docs/architecture.md:339` | 3.5.4.2 | `docs/arch/modelagem-dados.md` |
| `docs/architecture.md:344` | 3.5.5.2 | `docs/arch/modelagem-dados.md` |
| `docs/architecture.md:356` | 3.5.5.6 | `docs/arch/modelagem-dados.md` |
| `docs/architecture.md:359` | 3.5.3 | `docs/arch/modelagem-dados.md` |
| `docs/architecture.md:374` | 3.7.3 | `docs/arch/modelagem-dados.md` |
| `docs/architecture.md:456` | 8.14 | `docs/arch/roadmap.md` |
| `docs/architecture.md:457` | 8.21 | `docs/arch/roadmap.md` |
| `docs/architecture.md:458` | 3.9.1 | `docs/arch/modelagem-dados.md` |
| `docs/architecture.md:459` | 8.18 | `docs/arch/roadmap.md` |
| `docs/architecture.md:460` | 8.16 | `docs/arch/roadmap.md` |
| `docs/architecture.md:472` | 8.12 | `docs/arch/roadmap.md` |
| `docs/architecture.md:490` | 3.5.5.2 | `docs/arch/modelagem-dados.md` |
| `docs/architecture.md:490` | 3.5.5.10 | `docs/arch/modelagem-dados.md` |
| `docs/architecture.md:491` | 8.20 | `docs/arch/roadmap.md` |
| `docs/architecture.md:502` | 8.3 | `docs/arch/roadmap.md` |
| `docs/architecture.md:505` | 3.9.6 | `docs/arch/modelagem-dados.md` |
| `docs/architecture.md:508` | 8.5 | `docs/arch/roadmap.md` |
| `docs/architecture.md:508` | 8.22 | `docs/arch/roadmap.md` |
| `docs/architecture.md:511` | 3.9.1 | `docs/arch/modelagem-dados.md` |
| `docs/architecture.md:511` | 3.6.5 | `docs/arch/modelagem-dados.md` |
| `docs/architecture.md:511` | 3.7.3 | `docs/arch/modelagem-dados.md` |
| `docs/architecture.md:513` | 3.7.3 | `docs/arch/modelagem-dados.md` |
| `docs/architecture.md:515` | 3.7.4 | `docs/arch/modelagem-dados.md` |
| `docs/architecture.md:517` | 3.7.3 | `docs/arch/modelagem-dados.md` |
| `docs/architecture.md:519` | 8.3 | `docs/arch/roadmap.md` |
| `docs/architecture.md:526` | 3.7.3 | `docs/arch/modelagem-dados.md` |
| `docs/architecture.md:526` | 3.7.4 | `docs/arch/modelagem-dados.md` |
| `docs/architecture.md:528` | 8.14 | `docs/arch/roadmap.md` |
| `docs/architecture.md:529` | 3.8.4 | `docs/arch/modelagem-dados.md` |
| `docs/architecture.md:531` | 3.8.6 | `docs/arch/modelagem-dados.md` |
| `docs/architecture.md:533` | 8.3 | `docs/arch/roadmap.md` |
| `docs/architecture.md:534` | 3.3 | `docs/arch/modelagem-dados.md` |
| `docs/architecture.md:534` | 3.7.4 | `docs/arch/modelagem-dados.md` |
| `docs/architecture.md:550` | 3.3.2 | `docs/arch/modelagem-dados.md` |
| `docs/architecture.md:584` | 3.7.6 | `docs/arch/modelagem-dados.md` |
| `docs/architecture.md:599` | 3.5.5.2 | `docs/arch/modelagem-dados.md` |
| `docs/architecture.md:599` | 3.5.5.4 | `docs/arch/modelagem-dados.md` |
| `docs/architecture.md:599` | 3.5.5.10 | `docs/arch/modelagem-dados.md` |
| `docs/architecture.md:601` | 3.7.4 | `docs/arch/modelagem-dados.md` |
| `docs/architecture.md:603` | 3.7.4 | `docs/arch/modelagem-dados.md` |
| `docs/architecture.md:603` | 3.6.7 | `docs/arch/modelagem-dados.md` |
| `docs/architecture.md:603` | 3.5.7 | `docs/arch/modelagem-dados.md` |
| `docs/architecture.md:603` | 3.5.4 | `docs/arch/modelagem-dados.md` |
| `docs/architecture.md:603` | 3.7.5 | `docs/arch/modelagem-dados.md` |
| `docs/architecture.md:603` | 3.6.2 | `docs/arch/modelagem-dados.md` |
| `docs/architecture.md:605` | 3.7.3 | `docs/arch/modelagem-dados.md` |
| `docs/architecture.md:608` | 3.7.3 | `docs/arch/modelagem-dados.md` |
| `docs/architecture.md:609` | 8.14 | `docs/arch/roadmap.md` |
| `docs/architecture.md:611` | 3.7.3 | `docs/arch/modelagem-dados.md` |
| `docs/architecture.md:618` | 3.1 | `docs/arch/modelagem-dados.md` |
| `docs/architecture.md:618` | 3.9 | `docs/arch/modelagem-dados.md` |

**Pronto quando.**
- testes: não tem — só documento. A conferência é a do PR #47: a lista `arquivo:linha:token`
  de `grep -rno "§[0-9][0-9.]*" docs/ claude/ CLAUDE.md .claude/` sai igual antes e depois,
  ou só com os `§` que a tarefa acrescentou, contados no PR; e nenhuma linha criada ou apagada.
- PR: cada uma das 150 ocorrências como **alterada** ou **mantida, com o motivo**.
- tela: não tem — documento.

**Para se.** A correção de uma referência exigir mudar a redação da frase — fica sem
alteração e vai listada no PR, não para a tarefa.

**— Fixo —**

### T-006 · serviço único "horários reserváveis do fixo"

| | |
|---|---|
| **Etapa** | E3.5 |
| **Modelo / esforço** | `opus` · `xhigh` |
| **Revisores** | `revisor-de-agenda` · `revisor-de-testes` |
| **Status** | `feito` |
| **Merge** | `manual` |

**Objetivo.** Um serviço só devolve os horários reserváveis do fixo: compõe **na data**, aplica
`janela_de_antecedencia()` e responde *"cabem os dois?"*.

**Referência.** `docs/status.md` L2 · G45 (a)(b)(c) · `docs/arch/modelagem-dados.md` §3.5.7 ·
`multiplos-pets.md` §3.3.

**Pronto quando.**
- testes: horário dentro da antecedência mínima não aparece; **tudo o que o serviço oferece
  `criar_reserva` aceita** (mesmo cenário nas duas funções); dois pets só aparecem onde cabem;
  a ponte do cenário do fixo em `tests/test_aceite_e3.py` vira chamada ao serviço.
- tela: nenhuma própria — a tela é a T-007.

**Para se.** —

### T-055 · testes de borda da grade, da janela e do ViaCEP

| | |
|---|---|
| **Etapa** | E3.5 |
| **Modelo / esforço** | `opusplan` · `medium` |
| **Revisores** | `revisor-de-testes` |
| **Status** | `feito` |
| **Merge** | `manual` |

**Objetivo.** Só testes, sobre o comportamento atual.

**Referência.** `docs/status.md` §12 A15, A16.

**Pronto quando.**
- testes: parada de outra cidade do mesmo fornecedor e parada com `ativa=False` (usando o
  `regiao=` do helper `_parada`); teto da antecedência exatamente às 9h (o `<=` é inclusivo);
  ramo `duracao_vaga_minutos is None` de `_sem_grade`, com o `logger.error` e a mensagem;
  ViaCEP com 400 → `None` e com a variante antiga `{"erro": "true"}` em string.
- tela: nenhuma.

**Para se.** Um teste de borda revelar bug — registra e para, sem corrigir.

**Feito** *(18/11/2026)*. Nenhum bug: os seis testes passam sobre o código atual, sem mudar
produção. A parada de outra cidade (o móvel cobre as duas) e a desativada não aparecem na grade
e o POST nelas é recusado — as duas portas, com controle positivo. O teto às 16/10 9h00 entra e a
escolha nele vai ao `/confirmar/`; 9h30 já não entra. O móvel sem `duracao_vaga_minutos` mostra
*"ainda não abriu horários"* e solta um `logger.error` só. ViaCEP: 400 e `{"erro": "true"}` viram
`None`. Cada teste foi conferido por mutação manual do ramo (revertida). A15 e A16 fechados em
`docs/status.md` §12.

### T-058 · fixo: a grade oferece os pets em sequência (G67) [D6]

| | |
|---|---|
| **Etapa** | E3.5 |
| **Modelo / esforço** | `opus` · `xhigh` |
| **Revisores** | `revisor-de-agenda` · `revisor-de-testes` |
| **Status** | `feito` |
| **Merge** | `manual` |

**Objetivo.** `horarios_reservaveis_fixo` passa a oferecer também o arranjo em sequência — dois
ou mais pets com o mesmo profissional, um logo depois do outro, dentro da contiguidade de
`multiplos-pets.md` §3.3 —, atribuídos como `criar_reserva` atribui, para que tudo o que a grade
oferece o checkout aceite.

**Referência.** G67 · `multiplos-pets.md` §3.1, §3.3 · `marca-identidade.md` §6.8 ·
`docs/arch/telas.md` §17.11.3.

**Pronto quando.**
- testes: Pet Shop com um profissional só, Thor (60 min) e Mel (90 min) → a grade oferece "em
  sequência a partir das 14h", e `criar_reserva` aceita o mesmo arranjo (mesmo cenário nas duas
  funções); o paralelo continua igual (controle); a antecedência vale para o início do primeiro
  pet; sequência que passa do fim do expediente não aparece.
- tela: nenhuma própria — a tela é a T-007.

**Para se.** Precisar mudar a atribuição de `criar_reserva` sob lock (é o G66) — registra e para.

**Feito** *(18/11/2026)*. `HorarioReservavel.em_sequencia`: a partir de cada início, os pets na
ordem dos `pedidos` (a do carrinho), um logo depois do outro, como `PetNaSequencia(pet, inicio)`
— `()` se não cabe ou com um pet só. `criar_reserva` não mudou: os intervalos são encostados e
disjuntos, então ela aceita a sequência se e só se cada pet tem alguém livre pela duração dele e
todos os inícios estão na janela. Com mais de um profissional, cada pet fica com o primeiro livre
— pode não ser o mesmo (registrado no G67). O paralelo segue por `pk`; o teste
`test_a_ordem_dos_pedidos_nao_muda_a_resposta` virou `…_nao_muda_o_paralelo` e compara só
`(inicio, cabem, para_todos)`, porque a sequência segue o carrinho (G67 b). Testes em
`tests/test_horarios_fixo.py`, inclusive a varredura *"oferece ⇔ o checkout aceita"*, o buffer
e os dois profissionais em turnos.

### T-060 · Pet Shop: a grade procura a melhor distribuição de pets e profissionais (G66, G67 b)

| | |
|---|---|
| **Etapa** | E3.5 |
| **Modelo / esforço** | `opus` · `xhigh` |
| **Revisores** | `revisor-de-agenda` · `revisor-de-testes` · `revisor-financeiro` |
| **Tipo** | `código` |
| **Status** | `feito` |
| **Merge** | `manual` |

> *19/11/2026:* G66 e G67 (b) decididos pela Thábata em 18/11 — *"a grade procura a melhor
> distribuição; o checkout confere o plano escolhido"*. Mudar a atribuição de `criar_reserva` é
> o objetivo desta tarefa, não parada (era o *para se* da T-058); parada é mudar constraint ou
> lock. Roda logo depois da T-058 e antes da T-007.

**Objetivo.** `horarios_reservaveis_fixo` testa as ordens dos pets e as atribuições de
profissional, no paralelo e na sequência, e devolve para cada horário um **plano concreto**
(pet, início, profissional). A `Escolha` carrega o plano; `criar_reserva`, sob lock, **valida o
plano exato** em vez de atribuir por `pk` — se ele não vale mais, recusa com *"Esse horário
acabou de ser ocupado"*. Se o código já tiver a preferência pelo profissional do último
atendimento, ela entra **só como desempate** entre planos que funcionam; se não tiver, nada muda
nesta tarefa.

**Referência.** G66 · G67 · `multiplos-pets.md` §3.1, §3.3 · `docs/arch/modelagem-dados.md` §3.5.6, `docs/arch/roadmap.md` §8.9,
`docs/arch/roadmap.md` §8.11, `docs/arch/telas.md` §17.11.3 · T-058.

**Pronto quando.**
- testes: o caso do Amigo Fiel (Maria até 13h, João ocupado 12h–13h, Mel 90 + Thor 60, carrinho
  com a Mel primeiro) oferece a sequência às 12h com o **Thor primeiro**; o caso do G66 no
  paralelo oferece *"os dois juntos"* — `test_para_todos_segue_a_ordem_de_criar_reserva_e_nao_um_arranjo_melhor`
  **invertido, inversão autorizada pela decisão de 18/11**; a varredura de todos os horários
  continua provando que a grade oferece exatamente o que o checkout aceita; corrida que ocupa o
  profissional do plano devolve a mensagem, nunca 500; o que já funciona segue igual
  (controle).
- tela: nenhuma própria — a tela é a T-007.

**Para se.** A validação do plano exigir mudar constraint ou lock (item 1).

**Feito** *(24/11/2026)*. `HorarioReservavel` passou a devolver três **planos** — tuplas de
`Passo(pet, inicio, profissional)`: `cabem` (cada pet sozinho), `para_todos` (paralelo, por
emparelhamento com retrocesso; o primeiro ramo é a atribuição gulosa de antes) e `em_sequencia`
(a primeira ordem que cabe, começando pela do carrinho). `ItemFixo.profissional` é
**obrigatório**: `criar_reserva` no fixo trava o profissional do plano, reconfere e insere, sem
cair no próximo — plano que não vale mais é `HorarioOcupado`. Profissional de outro pet shop (ou
nenhum) é recusado antes do lock, e a trava é escopada no fornecedor: apagado ou movido entre a
grade e o checkout dá a mensagem, não 500. Risco registrado sem decisão (§10.9): sequência com
profissionais em ordem decrescente de id × bloqueio da loja pode dar deadlock — o Admin do
bloqueio ainda não traduz. Constraint e mecanismo de lock iguais; as inserções seguem `(inicio,
profissional)`, o D4. A `Escolha` de sessão do fixo fica com a T-007. Sem preferência pelo
profissional do último atendimento no código — nenhum desempate novo.

### T-007 · fixo na tela de horário

| | |
|---|---|
| **Etapa** | E3.5 |
| **Modelo / esforço** | `opusplan` · `high` |
| **Revisores** | `revisor-de-codigo` · `revisor-de-testes` · `revisor-de-agenda` |
| **Tipo** | `código` |
| **Status** | `feito` |
| **Merge** | `manual` |

> *22/11/2026:* + `revisor-de-agenda`: agenda (revisão da Tipo/caminhos).

> *22/11/2026:* Merge manual: revisor sensível.

**Objetivo.** O fixo agenda pela tela de horário — grade da T-006, `Escolha` e `confirmar` sem
parada, *"Onde"* = endereço da loja — e `MENSAGEM_FIXO` sai.

**Referência.** `docs/status.md` L1 e §4 · decisão de 14/11 (fixo na onda 1) ·
`docs/arch/telas.md` §17.11.3.

**Pronto quando.**
- testes: `test_fornecedor_fixo_ainda_nao_tem_grade` **invertido — inversão autorizada pela
  decisão de 14/11**; o fixo do seed chega ao carrinho com horário escolhido; o móvel continua
  igual (controle); escolher horário num móvel sem `duracao_vaga_minutos` é recusado com a
  mensagem, não 500 (observação do revisor na T-055).
- tela: `escolher-horario.html` e `-tablet-desktop`, versão Pet Shop.

**Para se.** Houver pendência aberta para esta tela em *"Pendências para o designer"* (`docs/telas.md`) · roda depois da T-058 (G67 decidido em 16/11) e da T-060 (G66 e G67 b, 18/11).

**Feito** *(24/11/2026)*. O Pet Shop agenda pela tela de horário, e `MENSAGEM_FIXO` saiu.

- **Decisões da Thábata (24/11):**
  - A tela mostra **um dia por vez**. A faixa de dias não traz o rótulo com/sem vaga, porque
    isso exigiria calcular o mês inteiro a cada abertura. A tela abre no dia da escolha ou no
    primeiro dia com vaga.
  - A sessão guarda os **passos que o tutor viu**: cada pet com o seu início, mais o arranjo
    (`juntos` · `sequencia` · `so`), em `EscolhaFixo`. A cada leitura, a grade é relida
    (`horario.escolha_vigente_fixo`), e o profissional sai dela. Passo que mudou derruba a
    escolha com *"O horário escolhido não está mais disponível."*
- **A tela:** Manhã e Tarde. *"Em sequência"* vem primeiro, com o selo *"Mais comum"*. *"Os dois
  ao mesmo tempo"* só aparece com dois profissionais livres. Quando só cabe um, aparece *"17h só
  {o pet}"*. Dia sem vaga leva ao próximo com vaga. Composição recusada na data vira a mensagem
  do domínio.
- **O `confirmar`** mostra a loja em *"Onde"*. Não mostra o endereço do tutor nem o
  profissional.
- **O que a T-013 recebe:** os `Passo(pet, inicio, profissional)` de
  `escolha_vigente_fixo(...).passos`. Com os serviços do carrinho, eles viram os `ItemFixo`.
  Nenhuma função nova na camada de serviço; `criar_reserva` não mudou.
- **Para a T-013, da revisão:**
  - Com *"só {o pet}"* num carrinho de dois, o `confirmar` diz só *"Para Thor"*. A T-013
    precisa dizer que a Mel fica de fora e decidir o que acontece com ela no carrinho.
  - `HorarioOcupado` no checkout volta à grade do dia (`?dia=`) com *"Esse horário acabou de ser
    ocupado"* (§10.6), nunca 500.
- **Decisão registrada:** o servidor aceita *"só {o pet}"* também onde os dois cabem. É escolha
  explícita do tutor, como no móvel, e há teste para isso.
- **Testes:** `tests/test_tela_horario_fixo.py` (inclusive a varredura *"cada botão do dia → o
  checkout aceita"*), o teste invertido em `tests/test_tela_horario.py` e o caminho do seed em
  `tests/test_seed_demo.py`.

### T-008 · cartão do Pet Shop com bairro e endereço + filtro de tipo

| | |
|---|---|
| **Etapa** | E3.5 |
| **Modelo / esforço** | `opusplan` · `high` |
| **Revisores** | `revisor-de-codigo` |
| **Tipo** | `código` |
| **Status** | `feito` |
| **Merge** | `auto` |

**Objetivo.** O cartão do Pet Shop mostra bairro e endereço, sem km; o filtro *Todos · Pet Shop
· Pet Móvel* só aparece com 2+ tipos na região *(o bairro depende da T-009)*.

**Referência.** `docs/status.md` L22 (parte) · `docs/arch/modelagem-dados.md` §3.8.6, `docs/arch/telas.md` §17.11.1.

**Pronto quando.**
- testes: região com um tipo não mostra o filtro, com dois mostra; "Pet Shop" traz só fixo;
  o cartão do fixo traz o bairro.
- tela: `busca.html` e `busca-tablet-desktop.html`.

**Para se.** Função nova na camada de serviço (`docs/arch/telas.md` §17.3) · houver pendência aberta para esta tela em *"Pendências para o designer"* (`docs/telas.md`).

**Feito** *(24/11/2026)*. O cartão do Pet Shop mostra *"{bairro}, {cidade}"*, e o filtro
*Todos · Pet Shop · Pet Móvel* aparece só com 2+ tipos.

- **Decisões da Thábata (24/11):**
  - O bairro é o `endereco_bairro_texto` da loja, não a `Regiao` `BAIRRO` da T-009. A tarefa
    não depende mais da T-009. Bairro vazio mostra só a cidade.
  - O cartão leva só bairro e cidade, sem rua, como no `marca-identidade.md` §6.6 e nos
    mocks. O endereço completo continua no `confirmar`.
- **Decisão registrada:** os "2+ tipos" são contados na lista de *"Todos"* da busca atual, já
  filtrada pelo pet e pelos serviços. Um `?tipo=` fora dela é ignorado, como o valor inválido
  ou o tipo de um filtro escondido. Assim a tela nunca mostra uma lista vazia sem saída.
- **Sem função nova na camada de serviço.** O filtro roda na view, sobre
  `ResultadoBusca.tipo`; `buscar_fornecedores` não mudou.
- **A tela:** seletor segmentado com ✓ na opção escolhida, rótulos "Pet Shop" e "Pet Móvel" e
  alvo de toque. O formulário agora aparece também para o visitante quando há filtro. Na
  resposta HTMX, o filtro vai como oob, e as caixas de serviço só vão para quem está logado.
  O link do carrinho não leva o `tipo`.
- **Para a T-012:** falta a opção *"Oferece taxi dog"* em `TIPOS_DO_FILTRO`
  (`agendamentos/views.py`) e o vazio por tipo (quadro 12 do mock), que com o taxi dog passa
  a ser alcançável. **Para a T-039:** o km entra depois do bairro, na mesma linha do cartão.
- **Testes:** `tests/test_tela_busca_tipo.py`.

### T-052 · URLs públicas com `uuid` em vez da PK sequencial do `Fornecedor`

| | |
|---|---|
| **Etapa** | E3.5 |
| **Modelo / esforço** | `opusplan` · `high` |
| **Revisores** | `revisor-de-codigo` · `revisor-de-seguranca` |
| **Tipo** | `código` |
| **Status** | `feito` — 24/11/2026 |
| **Merge** | `manual` |

**Objetivo.** O cartão da busca e as rotas `fornecedores/<pk>/…` passam a usar o `uuid` público
do `Fornecedor` (`ModeloBase.uuid`, já existe), como a `Regiao` já faz; a chave de sessão do
carrinho acompanha.

**Referência.** `architecture.md` §4.2, `docs/arch/modelagem-dados.md` §3.8.7 · revisão da e3.5, `docs/status.md` §12 (A1).

**Pronto quando.**
- testes: o HTML da busca do visitante não traz a PK do fornecedor; a rota com o `uuid` abre o
  carrinho e com a PK dá 404; carrinho e escolha guardados na sessão continuam depois do login
  (controle); fornecedor inativo segue 404.
- tela: nenhuma visível — os links da busca, do carrinho e do horário mudam.

**Para se.** —

### T-053 · validar os parâmetros numéricos da busca

| | |
|---|---|
| **Etapa** | E3.5 |
| **Modelo / esforço** | `opusplan` · `medium` |
| **Revisores** | `revisor-de-codigo` · `revisor-de-testes` |
| **Tipo** | `código` |
| **Status** | `feito` — 24/11/2026 |
| **Merge** | `auto` |

**Objetivo.** Parâmetro numérico inválido na busca é ignorado, não 500: `servico=²` passa no
`isdigit` e quebra o `int()` (`agendamentos/views.py:106`); um id com mais de 4.300 dígitos
estoura o limite do `int()` ali e em `_ids_numericos` (`views.py:227`).

**Referência.** revisão da e3.5, `docs/status.md` §12 (A2, A3) · `views.py:226` já usa
`isdecimal`.

**Pronto quando.**
- testes: `servico=²`, dígito de outro alfabeto e id de 5.000 dígitos → 200 sem o filtro;
  `servico=<id válido>` continua filtrando (controle).
- tela: nenhuma.

**Para se.** —

**Feito** *(24/11/2026)*. `_ids_numericos` (`agendamentos/views.py`) aceita só dígito ASCII,
com até 19 dígitos (o tamanho do `BigAutoField`), e a busca passou a usá-la em vez do
`int()`/`isdigit` inline. É uma regra só para as três portas que leem `servico`: a busca, o
link da busca para o carrinho e o formulário do bloco.

- **Achado na exploração:** o `isdecimal` também aceitava dígito de outro alfabeto ("٣", "３"),
  e o `int()` o convertia. `servico=٣` filtrava pelo id 3 em vez de ser ignorado.
- **Decisão registrada:** o filtro é ASCII + tamanho antes do `int()`. Descartado o
  `try/except ValueError`, que não pega o dígito de outro alfabeto.
- **Decisão registrada:** `_id_ou_404` (pet, endereço, parada) não muda. `²`, 5.000 dígitos e um
  id acima do bigint já dão 404 (o Django esvazia a consulta fora da faixa), e agora há teste
  disso. Um pk em outro alfabeto ali só acha objeto do próprio tutor.
- **Testes:** `tests/test_tela_busca.py` e `tests/test_tela_carrinho.py`, cada porta com o
  controle ASCII; a tabela de ids inválidos está em `tests/apoio_ids.py`.

### T-056 · visitante anônimo chega à busca

| | |
|---|---|
| **Etapa** | E3.5 |
| **Modelo / esforço** | `opusplan` · `medium` |
| **Revisores** | `revisor-de-codigo` · `revisor-de-testes` |
| **Tipo** | `código` |
| **Status** | `feito` |
| **Merge** | `auto` |

**Objetivo.** `/` do anônimo vai para `/busca/` [D1]; link "Buscar" no `base.html` e no login.

**Referência.** `docs/status.md` §12 A5 · decisão de 14/11 (busca sem conta).

**Pronto quando.**
- testes: `tests/test_acesso.py:44` invertido — **inversão autorizada pela decisão de 14/11**; o
  logado continua indo para onde vai hoje (controle).
- tela: busca e login nos três tamanhos.

**Para se.** Houver pendência aberta para esta tela em *"Pendências para o designer"* (`docs/telas.md`).

**Feito** *(24/11/2026)*. O `inicio` (`nucleo/views.py`) deixou de exigir login: o anônimo vai
para `/busca/`, e o logado segue o despacho por papel de antes. O cabeçalho do `base.html` tem
**"Buscar"** (com `aria-current="page"` na própria busca), e o login também o tem no corpo, abaixo
do botão *"Entrar"*.

- **Decisão registrada:** o link fica num `{% block nav %}`, e a agenda do dia o esvazia. O
  painel é a tela do dono, e a navegação dele é a T-075. Descartado: mostrar "Buscar" também
  no painel.
- **Decisão registrada:** "Buscar" no corpo do login, além do cabeçalho. Descartado: só o
  cabeçalho, que o login herda do `base.html`.
- **Sobra para a T-014:** o *"Entrar" no canto* do cabeçalho do visitante
  (`marca-identidade.md` §6.6, mock `busca.html`). Não estava nesta tarefa nem na T-014.
- **Testes:** `tests/test_acesso.py`. O `/` anônimo foi invertido, e o `/painel/agenda/`
  anônimo continua indo ao login (controle). Também há testes do link no cabeçalho e no corpo
  do login, e da ausência dele na agenda do dono.

**— Região e taxi dog no carrinho —**

### T-009 · curar `Regiao` `BAIRRO` das três cidades

| | |
|---|---|
| **Etapa** | dados |
| **Modelo / esforço** | `opusplan` · `high` |
| **Revisores** | `revisor-de-codigo` · `revisor-de-testes` · `revisor-de-seguranca` *(24/11: endereço e terceiro)* |
| **Tipo** | `código` |
| **Status** | `feito` |
| **Merge** | `manual` *(24/11, decisão do arquiteto; antes `auto`)* |

> *24/11/2026 — decisão do arquiteto, que revê o §3.8.1:* nessas três cidades o CEP é por
> logradouro e os bairros se intercalam, então **não há faixa de CEP por bairro**. A cidade
> continua pela `RegiaoFaixaCep`. O bairro vem do texto do ViaCEP, comparado com os nomes
> curados e os apelidos. Vazio ou desconhecido fica na cidade e é contado, sem o CEP. Os
> bairros são semeados **só pelo nome**, e o centroide foi para a T-039.

**Objetivo.** Os bairros de São Bernardo, Santo André e São Caetano curados, ~~com faixas de
CEP~~ **pelo nome, com o bairro do endereço resolvido pelo texto do ViaCEP** *(24/11)*.

**Referência.** G55 · `docs/status.md` L20 · `docs/arch/modelagem-dados.md` §3.8.1, §3.8.2.

**Pronto quando.**
- testes: ~~CEP de bairro conhecido resolve para o bairro e a cidade-mãe; faixas de bairro não
  se sobrepõem e caem dentro da faixa da cidade~~ *(24/11)* bairro conhecido no ViaCEP resolve
  para o bairro filho da cidade da faixa (caixa, acento e apelido inclusos); desconhecido ou
  vazio fica na cidade e é contado sem o CEP; ViaCEP fora fica na cidade, com log sem o CEP;
  CEP fora da faixa não sai para o ViaCEP; cada porta (endereço do tutor, do fornecedor, Admin);
  nomes normalizados sem colisão; a cidade continua resolvendo (controle).
- tela: nenhuma — dado; aparece na T-012 *(a T-008 passou a usar o `endereco_bairro_texto`)*.

**Para se.** Alterar faixa ou dado de cidade já semeado (item 1). Inserir bairros passa.

**Feito** *(24/11/2026)*. A `regioes` 0004 semeia **188 bairros** (115 em Santo André, 58 em
São Bernardo e 15 em São Caetano), só pelo nome, e a 0003 cria `BairroNaoReconhecido`.
`regioes/bairros.py:resolver_regiao_do_endereco` resolve a cidade pela faixa e o bairro pelo
ViaCEP. Ela é chamada pelo `criar_endereco` e pelo `derivar_regiao_do_endereco`, que roda nos
saves do Admin do Fornecedor e da Empresa.

- **Fonte dos nomes:** a união do cepsbrasil e do ruacep (264 nomes). Ficou só o nome que o
  ViaCEP devolveu exatamente assim para algum CEP da faixa do bairro. Saíram os nomes que os
  Correios guardam sem logradouro (Capuava, "Acampamento Anchieta (Bloco A)"…), os que o ViaCEP
  não conhece mais e "Área Rural de {cidade}".
- **Decisão registrada:** o bairro vem do ViaCEP chamado pelo servidor, nunca do `bairro_texto`
  digitado. Descartado: usar o digitado, que bastaria editar para cair num bairro coberto pelo
  taxi dog.
- **Decisão registrada:** o endereço do fornecedor só é resolvido de novo quando o CEP muda.
  Descartado: resolver a cada save do Admin, que rebaixava o bairro para a cidade com o ViaCEP
  fora do ar e contava saves em vez de endereços.
- **Decisão registrada:** a localidade do ViaCEP diferente da cidade da faixa vira
  `logger.error`, porque a faixa é nossa. Descartado: `warning`, que o Sentry não recebe.
- **Decisão registrada:** o `__str__` do bairro leva a cidade, como em "Centro (São Bernardo do
  Campo)/SP", porque "Centro" existe nas três cidades. Descartado: manter "Centro/SP" no
  autocomplete do Admin.
- **Decisão registrada:** na fila de curadoria do Admin não se cria nem se edita, mas se apaga.
  Descartado: só leitura total, que deixaria a fila sem como esvaziar.
- **`seed_demo`:** o cenário procura o endereço "na cidade ou num bairro dela", porque fora do
  pytest o seed vai ao ViaCEP. Teste com ViaCEP falso que dá "Centro".
- **Sobras:**
  - o centroide de cada bairro → T-039;
  - o limite por tutor no endpoint de endereço e a recusa do CEP inválido com mensagem → T-062;
  - o ViaCEP na lista de terceiros da política → T-078 (§16.5);
  - a tela da fila de curadoria no back-office → G73 (por enquanto, o Django Admin);
  - o resto das ressalvas dos revisores virou pendência com gatilho: G74 a G81
    (`architecture.md` §7) e o G20 (os nomes de bairro na revisão anual).
- **Testes:** `tests/test_bairros.py` e um caso novo em `tests/test_seed_demo.py`. Nos testes, o
  ViaCEP é sempre falso, por uma fixture autouse no `conftest`.

### T-010 · regra única "a região é ela ou um bairro filho"

| | |
|---|---|
| **Etapa** | E3.5 |
| **Modelo / esforço** | `opusplan` · `high` |
| **Revisores** | `revisor-de-codigo` · `revisor-de-testes` |
| **Tipo** | `código` |
| **Status** | `feito` |
| **Merge** | `auto` *(25/11: toca pastas do PARADA_POR_CAMINHO — o portão pergunta e o PR espera merge manual; o campo fica `auto` para a sessão rodar em Sonnet)* |

**Objetivo.** Um lugar só em `regioes`, com a forma Python e a forma `Q`, usado por
`busca._cobre_a_cidade` e `reserva._endereco_cai_na`. `views._sem_grade` é o terceiro chamador
da regra única (A9, *16/11*).

**Referência.** G47 · `docs/status.md` L12 · `docs/arch/modelagem-dados.md` §3.8.3.

**Pronto quando.**
- testes: a mesma tabela de casos dá o mesmo resultado nas duas formas — inclusive bairro filho
  e bairro de outra cidade; busca e reserva seguem verdes.
- tela: nenhuma — sem mudança visível.

**Para se.** —

**Feito** *(25/11/2026)*. A regra vive em `regioes/services.py`: `regiao_esta_em(regiao,
alvo_id)` (Python) e `q_regiao_esta_em(campo, alvo)` (`Q`). A busca (`busca.cobre_a_cidade`,
agora pública), a reserva (`_conferir_regiao_do_endereco`; o `_endereco_cai_na` saiu) e
`views._sem_grade` usam a regra única. `_sem_grade` pega a cidade de `cidade_da_busca` e a
cobertura de `cobre_a_cidade`, filtrada pelo fornecedor (A9).

- **Decisão registrada:** `ativa` fica fora da regra única. Cada chamador mantém o seu: a busca
  exige a região do endereço do fixo ativa (G79), `_sem_grade` exige a cidade ativa e a reserva
  não confere. Descartado: pôr `ativa` dentro da regra, que mudaria quais endereços a reserva
  aceita (regra de produto, fora do "sem mudança visível").
- **Decisão registrada:** alvo nulo é `ValueError` nas duas formas. Sem isso, toda cidade
  estaria "dentro" de `None`, porque o `pai_id` dela é nulo e o `Q` viraria `IS NULL`.
- **Testes:** `tests/test_regiao_esta_em.py` passa uma tabela única pelas duas formas. Os casos
  são cidade, bairro filho, bairro inativo, bairro de outra cidade, outra cidade, alvo bairro e
  região nula, mais o alvo nulo. Em `tests/test_tela_horario.py` (pedido do revisor de testes):
  `_sem_grade` com endereço em bairro filho (grade aparece) e em bairro de outra cidade
  (recusa), outro móvel cobrindo a cidade do tutor (recusa) e cidade desativada (recusa).
  Mutação conferida: tirar o `pk=fornecedor.pk` ou o `cidade_da_busca` derruba um teste cada.

### T-062 · endereços do tutor: vários salvos, com apelido

| | |
|---|---|
| **Etapa** | E3.5 |
| **Modelo / esforço** | `opusplan` · `high` |
| **Revisores** | `revisor-de-codigo` · `revisor-de-seguranca` |
| **Tipo** | `código` |
| **Status** | `a fazer` |
| **Merge** | `manual` |

**Objetivo.** No carrinho, *"Endereço do atendimento"* escolhe um endereço salvo ou ~~*"Novo
endereço"*~~ *"Adicionar endereço"* *(25/11: nome único desde 21/11, `docs/marca-identidade.md`
§7.5)* por CEP (ViaCEP), com *"Salvar como: Casa · Trabalho · Outro"*; Minha conta ganha a
lista de endereços (editar, apagar). O endereço só é pedido quando o atendimento precisa (Pet
Móvel ou taxi dog). O modelo já aceita vários endereços por tutor; a reserva continua guardando
o snapshot. **A coordenada do tutor nunca é guardada** (`docs/arch/seguranca-lgpd.md` §16.3).

*19/11/2026:* Minha conta tem *"Adicionar endereço"* (o mesmo formulário do carrinho) e *"Usar
como padrão"* em cada endereço. O primeiro endereço salvo vira o padrão. Apagar o padrão: se
sobra um, ele vira o padrão; se sobram dois ou mais, fica sem padrão, e o carrinho pede para
escolher. Escolher outro endereço no carrinho não muda o padrão (`docs/arch/telas.md` §17.11.8).

**Referência.** `docs/arch/modelagem-dados.md` §3.6.10, `docs/arch/seguranca-lgpd.md` §16.3, `docs/arch/telas.md` §17.11.2, §17.11.8 (19/11) · CLAUDE.md,
*"Endereço"*.

**Pronto quando.**
- testes: tutor com 2 endereços escolhe qualquer um; novo endereço por CEP salva com apelido;
  apagar endereço não mexe em reserva passada (snapshot); Pet Shop sem taxi dog não pede
  endereço (controle); o primeiro endereço salvo vira o padrão; os três casos de apagar o padrão
  — era o único (fica sem endereço), sobra um (ele vira o padrão), sobram dois ou mais (fica sem
  padrão e o carrinho pede para escolher); escolher outro endereço no carrinho não muda o padrão.
- *(19/11 — `docs/telas.md`, pendência 7 e pergunta 11, resolvidas)* número com *"Sem
  número? Use S/N."*; *"Outro"* pede *"Nome do endereço"*; ~~endereço fora da cidade do Pet Móvel ou
  dos bairros do taxi dog aparece **desativado, com o motivo**~~ *(25/11: vira texto **"Fora da
  área."** + *"Esse lugar não atende {região}."*, fora do grupo de escolha, sem controle
  desativado — `docs/telas.md`, pendência 20, `docs/marca-identidade.md` §7.5; no taxi dog, o
  texto da L21)*; primeira reserva sem endereço: o
  botão desativado com *"Falta o endereço do atendimento."*; sem padrão, o carrinho não
  pré-seleciona nenhum. **"No máximo um padrão por tutor" já é a constraint
  `endereco_padrao_unico_por_cliente`** (`contas/models.py`, `docs/arch/modelagem-dados.md` §3.8.4): o resto
  é regra de serviço, sem constraint nova — se o plan mode concluir que precisa de outra, é
  lista de parada.
- *(24/11, revisão de segurança da T-009)* gravar endereço consulta o ViaCEP pelo servidor
  (`regioes.bairros`). O endpoint que cria endereço precisa de **limite por tutor**: cadastrar
  e apagar em laço sai do IP do servidor, e o ViaCEP bloqueia o IP, levando junto a busca por
  CEP dos anônimos. CEP inválido é recusado com mensagem aqui; o serviço só devolve região
  `None`.
- *(25/11/2026 — G80)* a região do endereço (ViaCEP) é resolvida **antes** de abrir qualquer
  `transaction.atomic`; teste que prova que a consulta não acontece com a transação aberta.
- *(25/11/2026 — regra da T-081)* rota, parâmetro e campo de formulário **novos** usam
  `ModeloBase.uuid`, nunca a PK. O que já existe continua com a T-081.
- *(25/11/2026 — sem bairro reconhecido, `docs/arch/modelagem-dados.md` §3.8.1; revê em parte a
  T-009)* quando o ViaCEP devolve um bairro que **não está na lista curada**, devolve **bairro
  vazio** ou está **fora do ar**, o formulário de endereço (carrinho e Minha conta) mostra *"Não
  encontramos seu bairro. Escolha na lista:"* com os **bairros ativos da cidade daquele CEP**
  (cidade pela `RegiaoFaixaCep`) — nunca de outra cidade. **Com o ViaCEP fora do ar**, o formulário
  também **pede a rua à mão**. Bairro reconhecido continua automático, sem escolha. **O tutor nunca
  digita bairro em texto livre.** O bairro escolhido vira a região do endereço, e **fica gravado que
  foi escolhido pelo tutor** — campo novo no `Endereco` **e no snapshot da `Reserva`** (nome no
  plan mode; campo novo não para a fila). Conferir no plan mode o CHECK
  `reserva_endereco_inteiro_ou_nenhum` e a anonimização (`docs/arch/seguranca-lgpd.md` §16.4).
  **Só o nome que o ViaCEP devolveu e não casou vai para `BairroNaoReconhecido`**; vazio e ViaCEP
  fora do ar não contam. Testes: os três casos mostram a lista (bairro fora da lista, vazio, ViaCEP
  fora do ar — com o ViaCEP substituído no teste, nunca o de verdade); ViaCEP fora do ar pede a
  rua; bairro de outra cidade nunca aparece na lista; bairro inativo não aparece; bairro
  reconhecido não mostra a lista; bairro escolhido fora da lista oferecida é recusado; a escolha
  grava a marca no `Endereco` e a reserva a copia no snapshot; só o nome não casado é contado na
  fila (vazio e fora do ar não criam linha). Pendência **34**.
- tela: *"Endereço do atendimento"* no carrinho e a lista de endereços em Minha conta, com
  *"Adicionar endereço"* e *"Usar como padrão"*, três tamanhos (`carrinho.html` 12–17,
  `carrinho-tablet-desktop.html` C5–C8, `conta-tutor.html` 5–9, K3–K6).

**Para se.** Houver pendência aberta para estas telas em *"Pendências para o designer"*
(`docs/telas.md`) — **34** *(25/11)*.

### T-011 · taxi dog na `Reserva` e no carrinho

| | |
|---|---|
| **Etapa** | E3.5 |
| **Modelo / esforço** | `opus` · `xhigh` |
| **Revisores** | `revisor-de-agenda` · `revisor-financeiro` |
| **Tipo** | `código` |
| **Status** | `a fazer` |
| **Merge** | `manual` |

**Objetivo.** Campo + valor do taxi dog na `Reserva` (0 = "Incluso"), três estados no
`Fornecedor`, linha própria no total, endereço obrigatório, antecedência + deslocamento e
*"Taxi dog fora do seu bairro"* *(depois da T-009 e da T-010)*.

**Referência.** `docs/status.md` L21 · `docs/arch/modelagem-dados.md` §3.5.4, §3.5.7, §3.6.2, `architecture.md` §4.9, §4.18,
`docs/arch/telas.md` §17.11.2 · `multiplos-pets.md` §3.5.

**Pronto quando.**
- testes: cobrado por reserva, não por pet; valor 0 mostra "Incluso", nunca "R$ 0,00";
  endereço fora dos bairros → "fora do seu bairro"; a antecedência soma o deslocamento (dentro
  dela recusa, logo depois aceita); "não oferece" não mostra a opção.
- tela: `carrinho.html` e `-tablet-desktop`, Pet Shop com e sem taxi dog.
- *22/11/2026* (`docs/arch/telas.md` §17.11.2): com taxi dog, **o endereço fora da área do taxi
  dog vira linha de texto**, com o texto da L21, **sem controle tracejado**; *"Eu levo até a
  loja"* continua disponível. Pendência **20**.
- *(25/11/2026)* **a área do taxi dog considera só bairros ativos** — a mesma regra da busca
  (T-012). Com a G79, bairro de área de taxi dog não pode ser desativado; o critério fica escrito
  para a sessão não ter de escolher. Fecha a lacuna *"contra qual região o endereço confere"*
  (`docs/arch/modelagem-dados.md` §3.6.10, levantada na T-010). Teste: endereço num bairro inativo
  da área não conta como coberto.
- *(25/11/2026)* **o bairro escolhido pelo tutor conta** (ViaCEP sem bairro curado — fora da lista, vazio ou fora do ar —, T-062): vale como
  bairro do endereço para a área do taxi dog (`docs/arch/modelagem-dados.md` §3.8.1).

**Para se.** Dinheiro — o valor do taxi dog na reserva (item 2). A coluna nova em si passa · houver pendência aberta para esta tela em *"Pendências para o designer"* (`docs/telas.md`) — **20**.

### T-012 · busca: oferece taxi dog / cobre o bairro + filtro "Oferece taxi dog"

| | |
|---|---|
| **Etapa** | E3.5 |
| **Modelo / esforço** | `opusplan` · `high` |
| **Revisores** | `revisor-de-codigo` · `revisor-de-testes` |
| **Tipo** | `código` |
| **Status** | `a fazer` |
| **Merge** | `auto` *(25/11: toca pastas do PARADA_POR_CAMINHO — o portão pergunta e o PR espera merge manual; o campo fica `auto` para a sessão rodar em Sonnet)* |

**Objetivo.** O `ResultadoBusca` diz se o fornecedor oferece taxi dog e se cobre o bairro do
endereço, e a busca ganha o filtro *"Oferece taxi dog"*.

**Referência.** G57 · `docs/status.md` L22 · `docs/arch/modelagem-dados.md` §3.8.6.

**Pronto quando.**
- testes: quem oferece aparece no filtro mesmo sem cobrir o endereço, com *"Taxi dog fora do
  seu bairro"*; quem cobre traz *"busca no seu bairro"*; visitante só com a cidade não vê a
  linha.
- *(25/11/2026)* **a área do taxi dog considera só bairros ativos** — a mesma regra da busca e da
  T-011. Com a G79, bairro de área de taxi dog não pode ser desativado; o critério fica escrito
  para a sessão não ter de escolher (`docs/arch/modelagem-dados.md` §3.6.10). Teste: bairro
  inativo na área não faz *"busca no seu bairro"*.
- *(25/11/2026)* **o bairro escolhido pelo tutor conta** (ViaCEP sem bairro curado — fora da lista, vazio ou fora do ar —, T-062): vale como
  bairro do endereço para *"busca no seu bairro"* / *"Taxi dog fora do seu bairro"*
  (`docs/arch/modelagem-dados.md` §3.8.1).
- tela: `busca.html` e `busca-tablet-desktop.html`.

**Para se.** Função nova na camada de serviço (`docs/arch/telas.md` §17.3) — **autorizada** pela G57 · houver pendência aberta para esta tela em *"Pendências para o designer"* (`docs/telas.md`).

### T-057 · busca sem resultado conta demanda, não requisição

| | |
|---|---|
| **Etapa** | E3.5 |
| **Modelo / esforço** | `opusplan` · `medium` |
| **Revisores** | `revisor-de-codigo` · `revisor-de-testes` |
| **Tipo** | `código` |
| **Status** | `a fazer` |
| **Merge** | `auto` *(25/11: toca pastas do PARADA_POR_CAMINHO — o portão pergunta e o PR espera merge manual; o campo fica `auto` para a sessão rodar em Sonnet)* |

**Objetivo.** `BuscaSemResultado` registra uma linha por visitante + região + dia [D2], sem
contar recarga nem troca de filtro por HTMX; a docstring da `busca` passa a dizer a regra *"GET
não grava no banco, exceto o registro de demanda; pode guardar a seleção (pet, endereço) na
sessão"* (A8).

**Referência.** `docs/status.md` §12 A6, A8 · `architecture.md` §4.13.

**Pronto quando.**
- testes: recarregar e trocar filtro não criam linha nova; outra região ou outro dia criam
  (controle); GET de `carrinho` e `escolher_horario` não cria linha no banco.
- tela: nenhuma.

**Para se.** Migration que altere coluna existente (item 1); coluna nova passa.

### T-069 · status do fornecedor, campos da empresa e histórico administrativo

> *25/11/2026:* saiu da seção *"— Cadastro do fornecedor, back-office e páginas legais —"* e veio
> para **logo depois da T-057, antes da T-013** (Ordem de 25/11 em *"Como usar"*): a T-013 mostra a
> razão social, que nasce aqui, e cada tarefa antes desta espalha mais leitura de
> `Fornecedor.ativo`. A T-070 continua depois desta e da T-080. Tipo, Revisores e Merge não
> mudaram.

> *22/11/2026 (ajustes do arquiteto a partir das respostas do item 0 do PR #50):* **o status
> substitui `Fornecedor.ativo`** — os dois não convivem —, com a regra da migration decidida, e
> fica registrado onde mora cada campo (`docs/arch/modelagem-dados.md` §3.9.1, `docs/arch/telas.md`
> §17.11.19 item 5a). Tipo, Revisores e Merge não mudaram.

| | |
|---|---|
| **Etapa** | antes do piloto |
| **Modelo / esforço** | `opus` · `high` |
| **Revisores** | `revisor-de-codigo` · `revisor-de-testes` · `revisor-de-seguranca` |
| **Tipo** | `código` |
| **Status** | `a fazer` |
| **Merge** | `manual` |

**Objetivo.** O modelo do autocadastro: **status** do fornecedor (`RASCUNHO → EM_ANALISE →
APROVADO | RECUSADO`, `APROVADO ↔ PAUSADO`), **CNPJ** com dígitos verificadores e **razão
social** obrigatórios, **mudanças pendentes** (CNPJ, chave Pix, endereço da loja) e o
**histórico de ações administrativas**, só de inserção. A busca e a reserva passam a exigir
`APROVADO` + catálogo + vaga. **O status substitui `Fornecedor.ativo`** *(22/11)*.

**Onde mora cada coisa** *(22/11)*: **status de aprovação no `Fornecedor`**; **CNPJ, razão social
e chave Pix na `Empresa`** (o titular da chave é o CNPJ); **endereço e coordenada no
`Fornecedor`**. **Cada mudança pendente fica junto do campo que ela muda** — CNPJ novo e chave
nova na `Empresa`, endereço novo no `Fornecedor`.

**Referência.** `docs/arch/telas.md` §17.11.19 A, C, D (item 5a) · `docs/arch/modelagem-dados.md`
§3.9.1 · `docs/arch/seguranca-lgpd.md` §16.1.

**Pronto quando.**
- migration: status, CNPJ, razão social, mudanças pendentes, histórico.
- migration *(22/11)*: **`Fornecedor.ativo` sai**, substituído pelo status. Dados:
  `ativo=True` → `APROVADO`, `ativo=False` → `PAUSADO`. **Todo código que lê `ativo` passa a ler
  o status** — hoje: `agendamentos/views.py:208` (`_fornecedor_ativo`, usado em seis views),
  `agendamentos/services/busca.py:206`, `agendamentos/services/horarios_fixo.py:103`,
  `agendamentos/services/reserva.py:262`, o Admin (`fornecedores/admin.py:58`, `:145`, `:146`) e
  o seed. *(`Profissional.ativo`, `fornecedores/models.py:168`, não muda.)*
- testes *(22/11)*:
  - **nenhuma consulta de busca ou de reserva usa mais `ativo`**;
  - a migration de dados leva `ativo=True` a `APROVADO` e `ativo=False` a `PAUSADO`.
- testes:
  - fornecedor não `APROVADO` nunca aparece na busca nem recebe reserva;
  - `APROVADO` sem catálogo ou sem vaga não aparece;
  - pausar não altera reserva existente;
  - CNPJ com dígito inválido é recusado;
  - **CNPJ repetido → recusa**, no cadastro e na troca de CNPJ, com *"Este CNPJ já está
    cadastrado na {BRAND.name}. Se a empresa já tem conta, fale com a equipe."* — e um CNPJ
    novo passa (controle); `Empresa.cnpj` continua único *(revisto no PR, 22/11/2026)*;
  - o histórico não pode ser editado nem apagado pela aplicação.
- tela: não tem — modelo e serviço; as telas são da T-070 e da T-072.

**Para se.** Migration que altera coluna ou dado existente (§10.4 item 1): `Fornecedor.ativo`
(`fornecedores/models.py:52`) sai e vira status. ~~precisam de regra para os fornecedores que já
existem (seed)~~ *(22/11: a regra está decidida — `ativo=True` → `APROVADO`, `ativo=False` →
`PAUSADO`; a parada continua, para mostrar a migration antes de aplicar.)* *(22/11: a unicidade
do CNPJ não é mais motivo de parada — `Empresa.cnpj` fica como está.)*

**— Fluxo do tutor —**

### T-013 · C5 checkout: cria a reserva, Pix direto ao pet shop

| | |
|---|---|
| **Etapa** | E3.5 |
| **Modelo / esforço** | `opusplan` · `high` |
| **Revisores** | `revisor-de-agenda` · `revisor-de-testes` · `revisor-financeiro` · `revisor-de-seguranca` |
| **Tipo** | `código` |
| **Status** | `a fazer` |
| **Merge** | `manual` |

> *22/11/2026:* + `revisor-financeiro` · `revisor-de-seguranca`: financeiro (chave Pix e
> seletor de pagamento) e segurança (a chave Pix é só da `Empresa` daquele fornecedor)
> (revisão da Tipo/caminhos).

**Objetivo.** `POST` que chama `criar_reserva`; seletor de pagamento (Pix ativo; cartão, Apple
Pay e Google Pay desabilitados, *"Em breve"*); chave Pix do fornecedor nos dados de recebimento
da `Empresa`; tela *"Reserva criada"* com *"Aguardando confirmação do Pix"* / *"Confirmado"*;
*"Esse horário acabou de ser ocupado"*; `[Só o Thor]`.

**Referência.** `docs/status.md` L3 · `docs/arch/modelagem-dados.md` §3.6.5 e §3.9.1 (notas de 15/11), `architecture.md` §6
(15/11), `docs/arch/concorrencia-agenda.md` §10.5, `docs/arch/telas.md` §17.11.2 · `docs/telas.md`, *Pendências para o designer* 1–3 e **33**
*(25/11)* · `marca-identidade.md` §6.2 (*"Confira se o recebedor é {razão social}"*) · T-069 (razão
social).

**Pronto quando.**
- testes: o `POST` cria a reserva em `AGUARDANDO_PAGAMENTO`; corrida perdida devolve a grade
  recarregada com a mensagem, nunca 500; dois pets são tudo ou nada, com a oferta `[14h só o
  Thor]`; cartão e carteiras não submetem; a chave Pix é só da `Empresa` daquele fornecedor.
- testes *(16/11)*: o preview compõe na data da parada — pet que vira IDOSO entre hoje e o dia
  não muda o tempo entre a grade e o checkout (A7).
- testes *(16/11)*: corrida em HTTP — duas sessões na mesma parada de 1 vaga, a segunda recebe
  *"Esse horário acabou de ser ocupado"* (A17).
- *(18/11)* campo de telefone de contato no `Fornecedor`, preenchido pelo seed para todo
  fornecedor, mostrado no botão de contato do estado cancelado (`docs/arch/modelagem-dados.md` §3.9.1, nota
  de 18/11). Coluna nova: não para a fila.
- *(19/11 — `docs/telas.md`, pergunta 12)* a *"Reserva criada"* mostra **"Pague até as
  {hora}"** (criação + 20 min, parâmetro; sem contagem regressiva) e o texto do
  `marca-identidade.md` §6.2 de 19/11; o estado **"Reserva expirada"** (`checkout-pix.html`
  E1–E3), com *"Agendar de novo"* e *"Se você já fez o Pix, fale com o {pet shop}."*. Quem expira
  é a T-067; esta tarefa só lê o `EXPIRADO`. Testes: a hora-limite sai do `criado_em` da reserva
  com o relógio congelado; reserva `EXPIRADO` mostra o estado expirado.
- *(25/11/2026 — "só um pet", pendência 33)* com *"{hora} só {o pet}"* num carrinho de 2+ pets, o
  confirmar diz *"{O pet} fica fora desta reserva."* (artigo pelo sexo — `com_artigo`,
  `nucleo/templatetags/apresentacao.py`); o total é só dos pets reservados; os outros pets
  **continuam no carrinho**, com serviços e observação; a *"Reserva criada"* oferece **"Agendar {o
  pet}"**, que volta ao carrinho só com os pets que ficaram de fora. Testes: o pet de fora segue no
  carrinho; **nenhum `Agendamento` é criado para ele**. *(Revisto no critério seguinte, de 25/11:
  a frase sai do confirmar e vai para a "Reserva criada".)*
- *(25/11/2026 — pendência 33 decidida, `docs/telas.md` itens a–g)*
  - **Confirmar:** o pet de fora aparece numa linha só, *"Lulu · fica fora desta reserva"*, sem
    serviços, sem subtotal e fora do total (e). Com taxi dog, uma linha: *"O taxi dog desta
    reserva leva só o Thor."* (b).
  - **"Reserva criada"** (Aguardando Pix e Confirmado — **só nela**): *"A Lulu e a Mel ficam fora
    desta reserva."* + **um botão só**, *"Agendar a Lulu e a Mel"*, que volta ao carrinho com os
    pets de fora (a, d). Artigo de cada pet pelo sexo (`marca-identidade.md` §5.2.1, G54); sem
    sexo, sem artigo (*"Agendar Lulu e Mel"*). O botão **não** aparece em Meus agendamentos nem na
    reserva expirada ou cancelada — a reserva não guarda quem ficou de fora; o *"Agendar de novo"*
    da expirada traz só os pets daquela reserva.
  - **O "2 de 3" continua no step 2** (`docs/arch/roadmap.md` §8.9): com 3 pets, só `[Só X]`.
  - **Carrinho depois da reserva** (c): o pet reservado sai; os de fora ficam, com serviços,
    observação e o mesmo endereço, marcados em *"Quem vai?"* (e). *"Agendar {o pet}"* recoloca o
    pet no carrinho **deste** pet shop; serviços e observação voltam se ainda estiverem guardados,
    senão ele entra no estado *"Sem serviço"*. Pet falecido ou não agendável: sem botão. Carrinho
    de outro pet shop não muda. Pet que já está no carrinho não duplica.
  - **Taxi dog** (b): cada reserva tem o seu e cobra pela regra de sempre (*"Incluso"* continua
    incluso), sem desconto entre reservas; pets de reservas diferentes podem cair na mesma viagem
    (o sistema não impede). A pergunta P5 some na reserva de um pet só e volta na seguinte se ela
    tiver 2+ pets.
  - **Pet Móvel e Pet Shop** (f): no Pet Shop, os casos são fim de expediente e um profissional
    livre só — o `[Só X]` só aparece quando cabem menos pets do que o carrinho tem
    (`docs/arch/telas.md` §17.10).
  - **A M1 é por reserva** e fala só dos pets dela; nada novo para o G2 (g).
  - Testes: o pet reservado sai do carrinho e o de fora fica, com serviços e observação; o total
    do confirmar não soma o pet de fora; o botão existe em Aguardando Pix e Confirmado e não existe
    na expirada, na cancelada nem em Meus agendamentos; *"Agendar"* não duplica pet que já está no
    carrinho e não mexe no carrinho de outro pet shop; pet falecido não ganha botão; serviço que
    não está mais guardado → *"Sem serviço"*; com taxi dog, a linha do item (b) e a cobrança cheia
    na segunda reserva.
  - *(25/11/2026)* **O link "Agendar {o pet}" leva o `uuid` dos pets que ficaram de fora**
    (regra da T-081: nunca a PK), e **o servidor confere de novo que eles são do tutor** — o link
    funciona mesmo com a sessão do carrinho expirada. Testes: com a sessão expirada, o link
    recoloca os pets; `uuid` de pet de outro tutor é 404 e nada entra no carrinho; pet falecido
    pelo link não entra.
  - *(25/11/2026)* taxi dog cobrado de novo quando o tutor divide os pets em duas reservas:
    **G84** (`architecture.md` §7), observar no teste — sem mudança nesta tarefa.
- *(25/11/2026)* o checkout mostra *"Confira se o recebedor é {razão social}"*
  (`Empresa.razao_social`, da T-069; `marca-identidade.md` §6.2).
- *(25/11/2026 — regra da T-081)* rota, parâmetro e campo de formulário **novos** usam
  `ModeloBase.uuid`, nunca a PK. O que já existe continua com a T-081.
- tela: checkout e *"Reserva criada"*, três tamanhos.

**Para se.** Dinheiro — chave Pix e seletor de pagamento (item 2). A coluna nova em si passa · houver pendência aberta para esta tela em *"Pendências para o designer"* (`docs/telas.md`) — **33** *(25/11; decidida no mesmo dia, segue travando até o mock)* · depois da T-069 *(25/11 — a razão social do checkout nasce lá)*.

### T-080 · e-mail em produção (Resend)

> *22/11/2026 (ajustes do arquiteto a partir das respostas do item 0 do PR #50):* saiu da seção
> *"— Cadastro do fornecedor, back-office e páginas legais —"* e veio para **logo antes da
> T-014**, que depende dela: a recuperação de senha manda e-mail, e hoje não há envio. Ganhou no
> *Para se* o domínio de envio. Tipo, Revisores e Merge não mudaram. **Etapa: E3.5** *(era antes
> do piloto até 22/11)* — assim a T-047 (fechar a E3.5) revisa o e-mail junto com a T-014.

| | |
|---|---|
| **Etapa** | E3.5 *(era antes do piloto até 22/11)* |
| **Modelo / esforço** | `opus` · `high` |
| **Revisores** | `revisor-de-seguranca` |
| **Tipo** | `código` |
| **Status** | `a fazer` |
| **Merge** | `manual` |

**Objetivo.** Ligar o envio de e-mail de verdade em produção: hoje não há `EMAIL_BACKEND` nem
provedor configurado (vale o SMTP padrão do Django). Provedor **com plano gratuito** — o
**Resend Free**, já escolhido em `docs/arch/hospedagem.md` §13.1 e `custos.md` (3.000/mês), nada
que gere custo antes do teste.

**Referência.** `docs/arch/hospedagem.md` §13.1, §13.7 · `custos.md` (Resend) ·
`notificacoes.md` §10.1 · `docs/arch/telas.md` §17.11.8 (recuperação de senha).

**Pronto quando.**
- testes: em teste e em dev o backend é o de memória/console (nenhum e-mail sai); em produção o
  backend lê a chave de variável de ambiente, e **sem a chave o `settings.py` falha fechado**
  (`docs/arch/hospedagem.md` §13.10); o remetente vem de configuração.
- *(25/11/2026)* **sem domínio verificado:** no desenvolvimento e na conferência desta tarefa, o
  envio usa o **Resend Free sem domínio** — remetente `onboarding@resend.dev`, que só entrega ao
  e-mail da conta da Thábata. Basta para provar o envio real e a recuperação de senha.
  **Remetente e chave vêm de configuração, nunca do código.** Como entregar e-mail a terceiros no
  teste fica para a T-043 (G82): sem domínio (aviso por WhatsApp e troca de senha pelo
  back-office) · SMTP de um Gmail com senha de app · subdomínio de `studiopetmovel.com.br` no
  Resend. Nenhuma opção tem custo.
- tela: não tem — infra. Confere com um e-mail real no ambiente de demonstração.

**Para se.** Mudança em `settings.py` e `render.yaml` (§10.4 item 4) · dependência nova (item 3),
se o envio pedir biblioteca · a chave nunca passa por chat (`claude/ambiente-desenvolvimento.md`)
· ~~*(22/11)* domínio de envio não verificado no Resend (DNS) — pendência da Thábata
(`docs/status.md` §11.1)~~ *(25/11: deixa de travar — o desenvolvimento e a conferência usam o
Resend sem domínio; a entrega a terceiros é da T-043, G82)*.

### T-014 · conta do tutor

| | |
|---|---|
| **Etapa** | E3.5 |
| **Modelo / esforço** | `opusplan` · `high` |
| **Revisores** | `revisor-de-seguranca` · `revisor-de-testes` |
| **Tipo** | `código` |
| **Status** | `a fazer` |
| **Merge** | `manual` |

**Objetivo.** Entrar com celular **ou** e-mail + senha, os dois únicos; recuperação por e-mail;
a sessão preserva busca e carrinho. O rate limit fica na T-041.

**Referência.** `docs/status.md` L24 · `docs/arch/telas.md` §17.11.8, `docs/arch/seguranca-lgpd.md` §16.6 ·
`marca-identidade.md` §6.9.

**Pronto quando.**
- testes: entra com celular e com e-mail; celular e e-mail duplicados recusados no form e no
  banco; a recuperação manda o e-mail; busca e carrinho sobrevivem ao login.
- testes *(16/11)*: tratar o A21 (`docs/status.md` §12) — o erro de unicidade não pode levar
  celular ou e-mail para o Sentry nem para a tela.
- testes *(16/11)*: `SESSION_COOKIE_AGE` explícito em 14 dias [D3] (A14).
- testes *(19/11)*: o link de recuperação vale 1 hora e funciona uma vez só:
  `PASSWORD_RESET_TIMEOUT = 3600` em `config/settings.py`, no lugar dos 3 dias do padrão.
  Link usado depois de 1 hora mostra *"link expirado"*; link já usado não troca a senha de
  novo; dentro da hora funciona (controle). Regra em `docs/arch/telas.md` §17.11.8 e `docs/arch/seguranca-lgpd.md` §16.6.
- testes *(19/11 — `docs/telas.md`, pendência 8, resolvida)*: a tela de *"e-mail
  enviado"* é **a mesma** para e-mail com e sem conta (nenhuma tela revela quem é cliente);
  depois de salvar a senha nova o tutor **entra de novo**; o e-mail tem o assunto *"Crie uma
  senha nova na {BRAND.name}"* e o botão *"Criar senha nova"* (`marca-identidade.md` §6.9).
- testes *(22/11 — `docs/arch/telas.md` §17.11.19 item 27, `docs/arch/seguranca-lgpd.md` §16.6)*:
  *"Entrar"* aceita **e-mail, celular ou usuário da equipe (`OPERADOR`)**; a recuperação de
  senha **responde pelo formato do que foi digitado e nunca revela se o usuário existe**; usuário
  da equipe recebe *"Peça ao responsável pelo pet shop"*.
- *(25/11/2026 — regra da T-081)* rota, parâmetro e campo de formulário **novos** usam
  `ModeloBase.uuid`, nunca a PK. O que já existe continua com a T-081.
- tela *(25/11/2026 — a sobra da T-056)*: *"Entrar"* no canto do cabeçalho do visitante
  (`marca-identidade.md` §6.6, mock `busca.html`).
- tela: `conta-tutor.html` e `-tablet-desktop` (recuperação: 10–15, K7–K11).

**Para se.** depois da T-080 *(22/11 — a recuperação manda e-mail)* · Migration de constraint —
`UNIQUE` em `PerfilCliente.telefone` (item 1) · `config/settings.py` (item 4) · houver pendência
aberta para esta tela em *"Pendências para o designer"* (`docs/telas.md`).

### T-015 · tela de cadastro do pet

| | |
|---|---|
| **Etapa** | E3.5 |
| **Modelo / esforço** | `opusplan` · `high` |
| **Revisores** | `revisor-de-codigo` · `revisor-de-testes` |
| **Tipo** | `código` |
| **Status** | `a fazer` |
| **Merge** | `auto` *(25/11: toca pastas do PARADA_POR_CAMINHO — o portão pergunta e o PR espera merge manual; o campo fica `auto` para a sessão rodar em Sonnet)* |

**Objetivo.** Cadastro do pet em uma página, três blocos — sem campo novo.

**Referência.** `docs/arch/telas.md` §17.11.9, `docs/arch/modelagem-dados.md` §3.3 · `marca-identidade.md` §6.10 ·
`catalogo-servicos.md` (portes e pelagens).

**Pronto quando.**
- testes: bravo e necessidades sem resposta → *"Faltam {n} respostas."*; mês/ano grava o dia
  1; porte nas bordas (9,99 kg `PEQUENO`, 10,00 kg `MEDIO`); pelagem sugerida pela raça, SRD sem
  sugestão, gato só Curto e Longo; sexo opcional.
- testes *(16/11)*: `criar_pet` com sexo fora das opções é recusado na porta do serviço (A12).
- *(25/11/2026 — regra da T-081)* rota, parâmetro e campo de formulário **novos** usam
  `ModeloBase.uuid`, nunca a PK. O que já existe continua com a T-081.
- tela: `cadastro-pet.html` e `-tablet-desktop`.

**Para se.** Houver pendência aberta para esta tela em *"Pendências para o designer"* (`docs/telas.md`).

### T-016 · meus agendamentos: lista + detalhe, leitura

| | |
|---|---|
| **Etapa** | E3.5 |
| **Modelo / esforço** | `opusplan` · `high` |
| **Revisores** | `revisor-de-codigo` · `revisor-de-testes` · `revisor-de-seguranca` |
| **Tipo** | `código` |
| **Status** | `a fazer` |
| **Merge** | `manual` |

> *22/11/2026:* + `revisor-de-seguranca`: segurança (reserva de outro tutor e o endereço
> guardado nela) (revisão da Tipo/caminhos).

**Objetivo.** O tutor vê os próximos e os anteriores, e o detalhe de cada um, só leitura.

**Referência.** `docs/arch/telas.md` §17.11.16 (parte).

**Pronto quando.**
- testes: o tutor só vê as próprias reservas (a de outro → 404); próximos × anteriores pela
  data; o detalhe traz *"Você pode cancelar sem custo até {data}"*.
- testes *(18/11)*: reserva cancelada fica em "Próximos" com o selo **"Cancelada"** até a data
  passar, e depois vai para "Anteriores" — para todo cancelamento, de quem quer que seja
  (`docs/arch/telas.md` §17.11.16, nota de 18/11).
- *(19/11 — pergunta 12 e pendência 5)* reserva `EXPIRADO` aparece como **"Reserva expirada"**,
  com o selo **"Cancelada"**, pela mesma regra; o detalhe diz **"Total da reserva"**, nunca
  *"Total pago"* (`tutor-agendamentos.html` B, B2).
- *(25/11/2026 — regra da T-081)* rota, parâmetro e campo de formulário **novos** usam
  `ModeloBase.uuid`, nunca a PK. O que já existe continua com a T-081.
- tela: `tutor-agendamentos.html` (lista e detalhe), três tamanhos.

**Para se.** Houver pendência aberta para esta tela em *"Pendências para o designer"* (`docs/telas.md`).

**— Operação —**

### T-017 · C6 agenda do dia

| | |
|---|---|
| **Etapa** | E3.5 |
| **Modelo / esforço** | `opusplan` · `high` |
| **Revisores** | `revisor-de-agenda` · `revisor-de-seguranca` |
| **Tipo** | `código` |
| **Status** | `a fazer` |
| **Merge** | `manual` |

**Objetivo.** A primeira tela do painel: atualiza a cada 60 s com *"Sem conexão desde {hora}…"*,
selos, por van / por profissional, três tamanhos, celular do tutor com *"Ligar"*, *"Recebi o
Pix"* e *"Cancelar por falta de pagamento"*.

**Referência.** `docs/status.md` L4 · `docs/arch/telas.md` §17.11.5, §17.11.12, `architecture.md` §4.23.1 caso 8,
`docs/arch/modelagem-dados.md` §3.7.3 e `docs/arch/seguranca-lgpd.md` §16.2 (notas de 15/11) · N3 (G56).

**Pronto quando.**
- testes: o `OPERADOR` vê o celular e não vê valor; a empresa A não vê a agenda da B; *"Recebi o
  Pix"* leva `AGUARDANDO_PAGAMENTO` → `AGENDADO` com evento (ator e origem); "1ª vez" só para
  cliente novo neste pet shop; rótulos de confirmação pela tabela do `docs/arch/telas.md` §17.11.5.
- testes *(19/11 — `docs/telas.md`, pergunta 12; `docs/arch/modelagem-dados.md` §3.7.3)*: o cartão
  pendente do **dono** mostra *"Pix de R$ X ainda não confirmado · expira às {hora}"*, e o
  `OPERADOR` não vê nem o valor (controle); *"Recebi o Pix"* e *"Cancelar por falta de
  pagamento"* **depois dos 20 min são recusados**, conferindo o prazo no ato, com o relógio
  congelado em `nucleo.tempo.timezone.now` (19 min passa, 21 min recusa); reserva `EXPIRADO`
  **não aparece na agenda** e o bloco volta a *"Livre"*. Quem expira é a T-067.
- tela: `agenda-do-dia.html` nos três tamanhos, Pet Móvel e Pet Shop com e sem taxi dog, com o
  estado sem conexão.

**Para se.** A transição exigir valor novo de enum (item 1). Status e origem de *"Cancelar por
falta de pagamento"* se decidem no plan mode desta tarefa · houver pendência aberta para esta tela em *"Pendências para o designer"* (`docs/telas.md`).

### T-045 · fechar a E3.5

| | |
|---|---|
| **Etapa** | E3.5 |
| **Modelo / esforço** | `opusplan` · `medium` |
| **Revisores** | *nenhum (§3.1.1)* |
| **Status** | `descartado` — branch fechada em 16/11; fluxo virou branch por tarefa |
| **Merge** | `manual` — é deploy |

**Objetivo.** `/ultrareview` da `e3.5`; PR `e3.5 → main` (merge commit, a Thábata aprova; leva as
migrations: parar no `sqlmigrate` de cada uma e mostrar); depois do merge, criar a branch do
próximo bloco a partir da `main` e trocar a linha "Branch aberta:".

**Referência.** `docs/arch/telas.md` §17.4 · processo.

**Pronto quando.**
- o `/ultrareview` (quem dispara é a Thábata) sai sem achado bloqueante; PR mergeado com merge
  commit; branch do próximo bloco criada a partir da `main`; linha "Branch aberta:" trocada.
- tela: não tem — processo.

**Para se.** O ultrareview tiver achado bloqueante.

### T-037 · serviço bloqueado ou indisponível, com o motivo + `Pet.sexo` nos textos

> *16/11/2026 [D5]:* saiu de *"Telas finais"* e veio para logo antes da T-047 — o "o Mel" (A4) é
> texto de tela da E3.5.

> *22/11/2026:* título, objetivo e testes revistos — *"em cinza"* virou *"sem esmaecer"* (G53),
> com os textos e o seed do motivo (`docs/arch/telas.md` §17.11.2, `catalogo-servicos.md` §5.7).
> Tipo, Revisores e Merge não mudaram.

| | |
|---|---|
| **Etapa** | E3.5 |
| **Modelo / esforço** | `opusplan` · `high` |
| **Revisores** | `revisor-de-codigo` · `revisor-de-testes` |
| **Tipo** | `código` |
| **Status** | `a fazer` |
| **Merge** | `auto` *(25/11: toca pastas do PARADA_POR_CAMINHO — o portão pergunta e o PR espera merge manual; o campo fica `auto` para a sessão rodar em Sonnet)* |

**Objetivo.** O carrinho mostra o bloqueado ou indisponível **por ícone e texto, sem
opacidade**, com o motivo; o artigo dos textos sai do sexo do pet.

**Referência.** G53 · G54 · `docs/status.md` L18, L19 · `catalogo-servicos.md` §5.7, §6.2 ·
`docs/arch/telas.md` §17.11.2 (22/11) · `marca-identidade.md` §5.2.1 · `docs/status.md` §12 A4.

**Pronto quando.**
- testes: `servicos_oferecidos` não muda; sem sexo, sem artigo; *"Subtotal · Mel"*.
- testes *(16/11)*: sexo fora das opções → sem artigo, nunca 500 (A12).
- testes *(22/11)*:
  - a leitura nova devolve `tipo` (`bloqueado` | `indisponível`) e o texto pronto;
  - bloqueado = `AplicabilidadeServico.motivo`;
  - indisponível (`NAO_OFERECE`) = *"Esse lugar não faz para o perfil {do/da/de} {pet}"*;
  - `ativo=False` não aparece;
  - ordem: indisponível antes de bloqueado, cada grupo na ordem do catálogo;
  - o seed do motivo é reescrito com os quatro textos abaixo; todo motivo começa com maiúscula e
    termina com ponto;
  - pet não atendido: *"Esse lugar não atende o perfil {do/da/de} {pet}."*;
  - endereço fora: *"Fora da área. Esse lugar não atende {região}."* ({região} no nível
    declarado);
  - nos estados *"nenhum pet atendido"* e *"nenhum endereço na área"*, o botão de continuar não
    aparece; no lugar dele, as saídas.
- seed do motivo (`catalogo-servicos.md` §5.7):
  - Tosa na máquina·`CURTO`: *"Pelo curto não tem comprimento para cortar na máquina."*
  - Tosa na máquina·`DUPLO`: *"A máquina corta o subpelo e prejudica o pelo e a regulação de
    temperatura."*
  - Tosa na máquina·`DURO`: *"A máquina amolece e desbota o pelo duro de forma permanente."*
  - Tosa na tesoura·`CURTO`: *"Pelo curto não tem comprimento para modelar na tesoura."*
  - o seed atual (`catalogo/migrations/0004_seed_bloqueios_aplicabilidade.py`) tem **seis**
    linhas: as quatro de cão e mais **gato·`CURTO`** em máquina e em tesoura. **As duas de gato
    usam os mesmos textos de cão curto** — máquina e tesoura *(decidido no PR, 22/11/2026)*.
- tela: `carrinho.html` (quadros 1, 2, 18; pet e endereço em 19 e 20) e
  `carrinho-tablet-desktop.html` (C1–C9; C10 e C11) — ícone e texto com o motivo, sem esmaecer —
  e os textos da busca — pendências **13, 20 e 23** *(resolvidas em 21/11)*.

**Para se.** Função nova na camada de serviço (`docs/arch/telas.md` §17.3) · houver pendência aberta para esta tela em *"Pendências para o designer"* (`docs/telas.md`) — **13, 20 e 23**.

### T-047 · fechar a E3.5

| | |
|---|---|
| **Etapa** | E3.5 |
| **Modelo / esforço** | `opusplan` · `low` |
| **Revisores** | os do projeto aplicáveis à etapa — ver Objetivo (2) |
| **Tipo** | `código` |
| **Status** | `a fazer` |
| **Merge** | `manual` |

**Objetivo.**
1. Conferir que a etapa tem tela (`docs/arch/telas.md` §17.4).
2. Revisão local sobre o recorte **da última tag `etapa/*` até a `main` atual**, com os
   revisores do projeto aplicáveis ao que a etapa tocou: agenda, financeiro, notificações ou
   segurança, além de `revisor-de-codigo` e `revisor-de-testes`.
3. Perguntar à Thábata se ela quer rodar também o `/code-review ultra`. É opcional.
4. Sem achado bloqueante: criar a tag `etapa/E3.5-fechada` e marcar `feito`.

**Referência.** `docs/arch/telas.md` §17.4 · processo · a última tag é `etapa/E3.x-fechada`.

**Pronto quando.**
- a revisão sai sem achado bloqueante e a tag está criada e no GitHub.
- tela: não tem — processo; o item (1) confere as telas da etapa.

**Para se.** Houver achado bloqueante.

### T-018 · gerador do horizonte + alerta de horizonte curto + G39(a)

| | |
|---|---|
| **Etapa** | E4 |
| **Modelo / esforço** | `opusplan` · `high` |
| **Revisores** | `revisor-de-agenda` |
| **Tipo** | `código` |
| **Status** | `a fazer` |
| **Merge** | `manual` |

**Objetivo.** Padrão → paradas, sob o lock do teto; alerta de horizonte curto; G39(a)
(`validar_declaracao_movel` vai para o serviço).

**Referência.** `docs/arch/modelagem-dados.md` §3.5.5.5, §3.5.5.6, `docs/arch/hospedagem.md` §13.5, `architecture.md` §4.23.1 caso 4 · G39.

**Pronto quando.**
- testes: gerar duas vezes não duplica; padrão que estoura o teto é recusado sob lock, também
  em duas gerações concorrentes; editar uma semana não mexe nas outras; o alerta dispara abaixo
  do horizonte mínimo; G39(a) com as duas portas.
- tela: nenhuma própria — *"Vagas abertas até {data}"* aparece na T-023.

**Para se.** —

### T-019 · catálogo em lote sem multiplicadores + "O que atendo"

| | |
|---|---|
| **Etapa** | E4 |
| **Modelo / esforço** | `opusplan` · `high` |
| **Revisores** | `revisor-de-codigo` · `revisor-de-testes` |
| **Tipo** | `código` |
| **Status** | `a fazer` |
| **Merge** | `auto` *(25/11: toca pastas do PARADA_POR_CAMINHO — o portão pergunta e o PR espera merge manual; o campo fica `auto` para a sessão rodar em Sonnet)* |

> *26/11/2026:* não espera o **G5** nem o **K7** — os dois passam a ser observados no teste, no
> catálogo que o dono do Studio lança no autocadastro (`architecture.md` §6, linha de 26/11).

**Objetivo.** Preço e tempo **por porte** + acréscimo por pelagem (tempo sempre, valor só com
*"Cobro a mais por pelagem"*); regerar mantém os ajustes à mão; tela *"O que atendo"*.

**Referência.** `docs/status.md` L25 · G24 · `catalogo-servicos.md` §5.6, §5.7 ·
`docs/arch/modelagem-dados.md` §3.4.4, `docs/arch/telas.md` §17.11.14.

**Pronto quando.**
- testes: gerar → ajustar uma célula → gerar de novo mantém o ajuste e avisa; *"Recalcular esses
  também"* sobrescreve; bloqueio da plataforma não é editável; sem *"Cobro a mais"* a pelagem
  soma só tempo; o teste existente do gerador segue a regra nova (revê o K6).
- tela: `catalogo.html`.

**Para se.** Migration que altere coluna existente (item 1). A marca de célula ajustada, como
campo novo, passa · houver pendência aberta para esta tela em *"Pendências para o designer"* (`docs/telas.md`).

### T-020 · validação de `Van`/`Veiculo`/`AtendimentoRegiao` no `clean()` do form do Admin

| | |
|---|---|
| **Etapa** | E1 |
| **Modelo / esforço** | `opusplan` · `high` |
| **Revisores** | `revisor-de-codigo` · `revisor-de-testes` |
| **Tipo** | `código` |
| **Status** | `a fazer` |
| **Merge** | `auto` *(25/11: toca pastas do PARADA_POR_CAMINHO — o portão pergunta e o PR espera merge manual; o campo fica `auto` para a sessão rodar em Sonnet)* |

**Objetivo.** `validar_van`, `validar_veiculo` e `validar_atendimento_regiao` rodam no `clean()`
do form, e a recusa sai no campo.

**Referência.** `docs/status.md` L11 · G46 · `architecture.md` §4.1.1.

**Pronto quando.**
- testes: erro no campo, não 500, nas duas portas (serviço e Admin), com controle positivo.
- tela: o Admin (por decisão da E1).

**Para se.** —

### T-064 · Admin legível

| | |
|---|---|
| **Etapa** | E1 |
| **Modelo / esforço** | `opusplan` · `medium` |
| **Revisores** | `revisor-de-codigo` |
| **Tipo** | `código` |
| **Status** | `a fazer` |
| **Merge** | `auto` *(25/11: toca pastas do PARADA_POR_CAMINHO — o portão pergunta e o PR espera merge manual; o campo fica `auto` para a sessão rodar em Sonnet)* |

**Objetivo.** O Django Admin em português e útil para operar: nomes de modelos e campos em
português; colunas úteis em cada lista (`list_display`), filtros e busca; inlines (o fornecedor
com vans, profissionais, regiões e catálogo na mesma página; a reserva com os agendamentos e os
eventos); índice agrupado por assunto (**Fornecedores**, **Clientes e pets**, **Agenda**,
**Catálogo**, **Plataforma**).

**Referência.** T-020 · `architecture.md` §4.1.1 (o Admin também é porta das regras).

**Pronto quando.**
- testes: cada modelo do Admin tem `verbose_name` em português, `list_display` e pelo menos um
  filtro ou busca; teste que falha se um modelo novo entrar no Admin sem isso.
- tela: o Admin.

**Para se.** —

### T-065 · Painel da equipe (monitoramento)

| | |
|---|---|
| **Etapa** | E3.5 |
| **Modelo / esforço** | `opusplan` · `high` |
| **Revisores** | `revisor-de-codigo` · `revisor-de-seguranca` |
| **Tipo** | `código` |
| **Status** | `a fazer` |
| **Merge** | `manual` |

**Objetivo.** Uma tela só para a equipe (superusuário), somente leitura, com: **Hoje**
(reservas, ~~Pix pendentes há mais de {parâmetro} horas~~ *Pix aguardando confirmação pela hora
em que expiram e "Expiradas sem Pix" — 19/11*, cancelamentos por quem cancelou, não
comparecimentos);
**Fornecedores** (vagas abertas até quando, alerta de horizonte curto, confiabilidade);
**Clientes** (novos e recorrentes); **Demanda** (buscas sem resultado por região); **Mensagens
simuladas** (o que o motor teria enviado, por reserva); **Saúde** (sinal de vida do worker,
erros recentes). Cada bloco leva ao Admin filtrado.

*19/11/2026* (`docs/telas.md`, pergunta 10 e pendência 9, resolvidas): regra completa em
`docs/arch/telas.md` **§17.11.18**. Desktop e tablet, sem celular; a equipe só olha e liga.

*22/11/2026:* **ampliada pelo back-office da dona** (`docs/arch/telas.md` §17.11.19 E). Esta
tarefa continua sendo o bloco **"Hoje"**; as ações e o resto do back-office são das tarefas
novas: **T-072** (aprovações e ações), **T-073** (fichas, clientes e movimentado) e **T-074**
(custos da plataforma). O Django Admin passa a ser só para emergência.

**Referência.** T-064 · T-018 (horizonte) · T-021 (sinal de vida) · T-022 (mensagens simuladas)
· T-035 (confiabilidade) · T-057 (demanda) · T-067 (expiração) · `docs/arch/seguranca-lgpd.md` §16,
`docs/arch/telas.md` §17.11.18.

**Pronto quando.**
- testes: tutor e fornecedor recebem 403; cada número bate com a consulta no banco; blocos que
  dependem de tarefa ainda não feita aparecem como *"ainda não disponível"*, sem erro.
- testes *(19/11)*: Pix aguardando ordenados pela hora em que expiram, com o selo a 5 min ou
  menos (relógio congelado); *"Expiradas sem Pix"* conta só `EXPIRADO`; **recorrente** = 2+
  atendimentos concluídos no mesmo pet shop **por reserva** (dois pets na mesma reserva = 1;
  cancelado e não comparecimento não contam — controle); selo *"Cliente do app"* só com
  concluído em **outro** pet shop; Clientes e Demanda com 7 e 30 dias.
- tela: o Painel da equipe — `painel-equipe.html` (desktop P1–P6, tablet T1–T5).

**Para se.** Houver pendência aberta para esta tela em *"Pendências para o designer"*
(`docs/telas.md`).

**— Notificações —**

### T-021 · worker local + sinal de vida no `/health/` (por variável) + gerador agendado

> *25/11/2026 — reescrita (decisão com a Thábata):* **o worker roda só local até o teste, sem
> custo.** Título até 25/11: *"worker do Render + sinal de vida no `/health/` + gerador agendado"*.
> Saíram ~~*"O Background Worker sobe"*~~ (no Render) do objetivo e ~~*"`render.yaml` (item 4)"*~~
> do *Para se*: o `render.yaml` **não** ganha Background Worker. Pagar o worker no teste se decide na T-043
> (G83). Merge continua `auto`: toca `settings.py` e `requirements.txt`, e o portão pergunta
> no merge (regra de 25/11 em *"Regras do campo `Merge`"*).

| | |
|---|---|
| **Etapa** | E6 |
| **Modelo / esforço** | `opusplan` · `high` |
| **Revisores** | `revisor-de-codigo` |
| **Tipo** | `código` |
| **Status** | `a fazer` |
| **Merge** | `auto` *(25/11: toca pastas do PARADA_POR_CAMINHO — o portão pergunta e o PR espera merge manual; o campo fica `auto` para a sessão rodar em Sonnet)* |

**Objetivo.** O worker (`django-q2`, `qcluster`) roda **na máquina local**, grava o sinal de vida,
e o `/health/` passa a checá-lo **só onde a variável de ambiente `PETHUB_WORKER_ATIVO` está
ligada** (`"True"`, como o `DJANGO_DEBUG`; **padrão desligado**). Desligada — produção e
demonstração, que não têm worker —, o `/health/` continua checando só o banco e segue 200. O
gerador do horizonte (T-018) e o `clearsessions` diário (A14, *16/11*) rodam agendados **no worker
local**. **Nada no `render.yaml`.**

**Referência.** G35 · G83 · `docs/arch/hospedagem.md` §13.2, §13.5 (nota de 25/11),
`docs/arch/concorrencia-agenda.md` §10.4.

**Pronto quando.**
- testes: com `PETHUB_WORKER_ATIVO` ligada, `/health/` responde 503 com sinal de vida de mais de
  5 min e 200 com sinal fresco (relógio congelado em `nucleo.tempo.timezone.now`); **desligada,
  200 sem nenhum sinal de vida** (controle); a tarefa do gerador e o `clearsessions` estão
  agendados.
- doc: `claude/ambiente-desenvolvimento.md` diz como subir o worker local (comando, variáveis,
  como conferir o sinal de vida).
- tela: nenhuma — o `/health/` local com a variável ligada.

**Para se.** `settings.py` (item 4) · dependência nova `django-q2` (item 3).

> *20/11/2026:* a **T-067** (expirar o Pix em 20 min) vem logo depois desta e usa o worker que
> ela sobe.

### T-067 · expirar o Pix em 20 min

| | |
|---|---|
| **Etapa** | E6 |
| **Modelo / esforço** | `opusplan` · `high` |
| **Revisores** | `revisor-de-agenda` · `revisor-de-testes` |
| **Tipo** | `código` |
| **Status** | `a fazer` |
| **Merge** | `manual` |

> *20/11/2026:* nasceu das decisões de design de 19/11 (`docs/telas.md`, pergunta 12):
> o Pix do MVP tem 20 min, o mesmo prazo do gateway no step 2.
>
> *25/11/2026:* **sem worker no Render até o teste** — a T-021 sobe o worker só local, e pagar o
> worker no teste se decide na T-043 (G83). **A correção não depende dele:** *"Recebi o Pix"* e
> *"Cancelar por falta de pagamento"* conferem o prazo **no ato** (T-017).

**Objetivo.** Uma tarefa do motor de tempo, a cada minuto, leva toda reserva em
`AGUARDANDO_PAGAMENTO` há mais de **20 min** (parâmetro configurável) para **`EXPIRADO`**, com
`ator` e `origem` **`SISTEMA`**, e o horário volta a ficar livre. A transição já existe em
`TRANSICOES` (`agendamentos/services/eventos.py`) — não há enum novo.

**Referência.** `docs/arch/modelagem-dados.md` §3.7.3 (nota de 19/11), §3.7.4, `docs/arch/concorrencia-agenda.md` §10.4, `architecture.md` §4.23.1 caso 2 ·
`notificacoes.md` §10 (*"Reserva cancelada por falta de pagamento"* também na expiração) ·
G71.

**Pronto quando.**
- testes: com o relógio congelado em `nucleo.tempo.timezone.now`, 19 min não expira (controle)
  e 21 min expira; duas varreduras seguidas gravam **um** evento só (idempotente); a corrida
  *"Recebi o Pix"* × expiração, sob lock, termina com um dos dois e o outro recusado — nunca os
  dois; o horário expirado volta a aparecer na grade (Pet Shop e Pet Móvel); reserva já
  `AGENDADO` não é tocada (controle); a tarefa está agendada no worker.
- tela: nenhuma nova — a agenda (T-017) e a *"Reserva criada"* (T-013) já leem o `EXPIRADO`.

**Para se.** ~~Worker ainda não no ar (T-021)~~ worker local ainda não construído (T-021) *(25/11)* · a corrida exigir mudar a ordem de lock (`docs/arch/concorrencia-agenda.md` §10.7).

### T-022 · motor de notificações por varredura, envio só em log

| | |
|---|---|
| **Etapa** | E6 |
| **Modelo / esforço** | `opus` · `xhigh` |
| **Revisores** | `revisor-de-notificacoes` · `revisor-de-testes` |
| **Tipo** | `código` |
| **Status** | `a fazer` |
| **Merge** | `manual` |

**Objetivo.** O motor varre o estado atual e registra cada mensagem em `MensagemEnviada` (`UNIQUE`,
`SUPRIMIDA` com motivo, `status_entrega`), com a janela de silêncio — **sem chamar a Meta**.
~~O envio real liga quando os templates forem aprovados (G2).~~ *(19/11/2026)* **O motor roda de
verdade e simula o envio:** cada mensagem fica em `MensagemEnviada` com status de simulada, e o
Painel da equipe (T-065) mostra por reserva. **O envio real pelo WhatsApp é step 2**, porque é
pago por mensagem.

**Referência.** `docs/arch/motor-notificacoes.md` §15 · `docs/notificacoes.md`.

**Pronto quando.**
- testes: duas varreduras não geram a mesma mensagem; M4 empurrada para depois do atendimento
  vira `SUPRIMIDA` com motivo; disparo às 21h30 desliza para as 7h, nunca para trás; confirmar
  muda M3/M4 pelo estado atual; nenhuma chamada de rede.
- tela: nenhuma para o tutor; o log consultável no Admin.

**Para se.** — *(tabela nova passa)*

### T-048 · fechar a E6 (notificações)

| | |
|---|---|
| **Etapa** | E6 |
| **Modelo / esforço** | `opusplan` · `low` |
| **Revisores** | os do projeto aplicáveis à etapa — no mínimo `revisor-de-notificacoes` |
| **Tipo** | `código` |
| **Status** | `a fazer` |
| **Merge** | `manual` |

**Objetivo.** Os quatro passos da **T-047**: tela (`docs/arch/telas.md` §17.4); revisão local do recorte da última tag
`etapa/*` até a `main`; perguntar se quer o `/code-review ultra` (opcional); sem bloqueante, tag
`etapa/E6-fechada` e `feito`.

**Referência.** `docs/arch/telas.md` §17.4 · processo.

**Pronto quando.** Revisão sem achado bloqueante; tag criada e no GitHub. Tela: não tem —
processo.

**Para se.** Houver achado bloqueante.

**— Agenda viva —**

### T-023 · Vagas (Pet Móvel) e Horários (Pet Shop)

| | |
|---|---|
| **Etapa** | E4 |
| **Modelo / esforço** | `opusplan` · `high` |
| **Revisores** | `revisor-de-agenda` |
| **Tipo** | `código` |
| **Status** | `a fazer` |
| **Merge** | `manual` |

**Objetivo.** As telas de padrão e de próximas semanas, para os dois tipos.

**Referência.** `docs/arch/telas.md` §17.11.10, `docs/arch/modelagem-dados.md` §3.5.5 · `marca-identidade.md` §7.3.

**Pronto quando.**
- testes: o teto bloqueia com a mensagem e a linha da colisão; sem van → *"Cadastre suas vans
  primeiro"*; exceção de um dia só onde não há reserva; com cliente só muda o nº de vagas.
- tela: `vagas-e-horarios.html`, três tamanhos.

**Para se.** Houver pendência aberta para esta tela em *"Pendências para o designer"* (`docs/telas.md`).

### T-024 · pedido de remarcação + origem `MUDANCA_AGENDA_FORNECEDOR`

| | |
|---|---|
| **Etapa** | E4 |
| **Modelo / esforço** | `opus` · `high` |
| **Revisores** | `revisor-de-agenda` · `revisor-de-notificacoes` |
| **Tipo** | `código` |
| **Status** | `a fazer` |
| **Merge** | `manual` |

**Objetivo.** Mudança de horário ou roteiro que atinge cliente vira pedido de remarcação, com
origem própria.

**Referência.** `docs/arch/telas.md` §17.11.11, `docs/arch/modelagem-dados.md` §3.7.4 · `docs/status.md` L26 · G61 ·
`cancelamentos.md` §5.5 · `notificacoes.md` N13.

**Pronto quando.**
- testes: sem resposta, o horário antigo vale; remarcar pelo pedido não consome as 2 tardias;
  cancelar pelo pedido tem origem `MUDANCA_AGENDA_FORNECEDOR` e fica fora da confiabilidade;
  sugestão ocupada → *"acabou de ser ocupado"*.
- tela: `vagas-e-horarios.html` (pedido e página do tutor) e o selo *"Remarcação pedida"* na
  agenda.

**Para se.** Migration de choices — valor novo em `Origem` (item 1) · houver pendência aberta para esta tela em *"Pendências para o designer"* (`docs/telas.md`).

### T-025 · fila do dia

| | |
|---|---|
| **Etapa** | E4 |
| **Modelo / esforço** | `opusplan` · `high` |
| **Revisores** | `revisor-de-agenda` |
| **Tipo** | `código` |
| **Status** | `a fazer` |
| **Merge** | `manual` |

**Objetivo.** Chegou → Começar banho → Pronto, conclusão (peso e *"O que foi feito"*), não
compareceu no prazo e remanejo na tela.

**Referência.** `docs/arch/telas.md` §17.11.12, `docs/arch/concorrencia-agenda.md` §10.10 item 4 · `cancelamentos.md` §4.1, §4.2.

**Pronto quando.**
- testes: *"Não compareceu"* só depois do fim do bloco + 15 min e até o fim do dia; remanejo só
  para recurso livre e registra *"Previsto · Foi"*; a conclusão grava os horários reais e o peso
  como medição.
- *(19/11 — `docs/telas.md`, pendência 6, resolvida)* **sem personalizar pela pessoa
  logada** (`docs/arch/telas.md` §17.11.12): van e profissional são filtros guardados no aparelho;
  resumo *"2 atendimentos da Amanda"*, nunca *"seus"*; o aviso de atraso fala da van; *"o valor
  que fica com o pet shop"*; *"Ligar"* em todo cartão; nada esmaecido. Teste: a tela é a mesma
  para dois `OPERADOR` da mesma empresa (nada depende de quem entrou).
- tela: `fila-do-dia.html`, três tamanhos.

**Para se.** Houver pendência aberta para esta tela em *"Pendências para o designer"* (`docs/telas.md`).

### T-026 · deslize da fila + motivo do atraso + deslocamento no móvel

| | |
|---|---|
| **Etapa** | E4 |
| **Modelo / esforço** | `opus` · `xhigh` |
| **Revisores** | `revisor-de-agenda` · `revisor-de-notificacoes` |
| **Tipo** | `código` |
| **Status** | `a fazer` |
| **Merge** | `manual` |

**Objetivo.** Produtor de `inicio_previsto` com os avisos do N5; `ATRASO_INFORMADO` e *"Trânsito
pesado hoje"*; `deslocamento_medio_minutos` valendo para o móvel (comentário, `clean`).

**Referência.** `docs/status.md` L16, L10 e §8 · N5, N9 · `notificacoes.md` §6.3, §6.4 ·
`docs/arch/modelagem-dados.md` §3.6.9, §3.5.4.5, §3.7.5.

**Pronto quando.**
- testes: `inicio` nunca muda, só `inicio_previsto`; aviso aos 20 e aos 50 min, nada abaixo de
  20; "trânsito" só com declaração **e** medição; móvel sem deslocamento recusado no `clean`.
- tela: `fila-do-dia.html` — *"Previsto · combinado"* e *"Trânsito pesado hoje"*.

**Para se.** Valor novo em `TipoEvento` — `ATRASO_INFORMADO` (item 1). A tabela nova passa · houver pendência aberta para esta tela em *"Pendências para o designer"* (`docs/telas.md`).

### T-027 · remarcação que reconfere a contiguidade da reserva

| | |
|---|---|
| **Etapa** | E4 |
| **Modelo / esforço** | `opus` · `xhigh` |
| **Revisores** | `revisor-de-agenda` |
| **Tipo** | `código` |
| **Status** | `a fazer` |
| **Merge** | `manual` |

**Objetivo.** Remarcar move o agendamento e reconfere a contiguidade com os outros pets da
reserva.

**Referência.** G44 · `docs/arch/modelagem-dados.md` §3.7.6 · `multiplos-pets.md` §3.3 ·
`cancelamentos.md` §2.4.

**Pronto quando.**
- testes: mover um pet para longe dos outros é recusado; mover os dois juntos passa; move a
  mesma linha, não recria; a tardia conta 1 de 2 e respeita os 30 dias.
- tela: nenhuma própria — a tela é a T-033.

**Para se.** —

### T-028 · van escolhida na vaga

| | |
|---|---|
| **Etapa** | E4 |
| **Modelo / esforço** | `opus` · `xhigh` |
| **Revisores** | `revisor-de-agenda` |
| **Tipo** | `código` |
| **Status** | `a fazer` |
| **Merge** | `manual` |

**Objetivo.** *"Qual van vai? · opcional"* na vaga, com a trava de sobreposição e o *"Previsto ·
Foi"* no painel.

**Referência.** `docs/status.md` L23 · G59 · `docs/arch/modelagem-dados.md` §3.5.5.2, §3.5.5.10, `docs/arch/concorrencia-agenda.md` §10.8 D1,
`docs/arch/concorrencia-agenda.md` §10.9 F.

**Pronto quando.**
- testes: a mesma van em dois lugares sobrepostos é recusada com a mensagem; van escolhida
  ocupada → a reserva vai para outra livre; `criar_reserva` em duas fases sem deadlock
  (concorrência); o gerador copia escolhas sem falhar; `desativar_van` só mexe em escolhas
  futuras.
- tela: `vagas-e-horarios.html` (*"Qual van vai?"*) e *"Previsto · Foi"* na agenda.

**Para se.** Houver pendência aberta para esta tela em *"Pendências para o designer"* (`docs/telas.md`). *(tabela nova passa)*

**— Taxi dog completo —**

### T-029 · `ViagemTaxiDog` e `ParadaTaxiDog` + tentativa de contato

| | |
|---|---|
| **Etapa** | E4 |
| **Modelo / esforço** | `opus` · `xhigh` |
| **Revisores** | `revisor-de-agenda` |
| **Tipo** | `código` |
| **Status** | `a fazer` |
| **Merge** | `manual` |

**Objetivo.** As duas tabelas com exclusion constraints (dependem de
`agendamentos/0001_btree_gist`) e o registro da tentativa de contato na parada.

**Referência.** `docs/arch/modelagem-dados.md` §3.5.4, `docs/arch/concorrencia-agenda.md` §10.2 · G34 · G63.

**Pronto quando.**
- testes: veículo ou motorista em duas viagens sobrepostas recusado pelo banco (`SET
  CONSTRAINTS … IMMEDIATE`, com controle que falha); capacidade conta pets; a tentativa de
  contato fica gravada.
- tela: nenhuma própria — T-030 e T-031.

**Para se.** — *(tabela nova passa)*

### T-030 · montagem das viagens (dono) + preferência de volta P5

| | |
|---|---|
| **Etapa** | E4 |
| **Modelo / esforço** | `opusplan` · `high` |
| **Revisores** | `revisor-de-agenda` |
| **Tipo** | `código` |
| **Status** | `a fazer` |
| **Merge** | `manual` |

**Objetivo.** O dono monta as viagens; o sistema mostra a espera por pet e os alertas de teto e
de P3; a preferência P5 mora na `Reserva` e é perguntada no carrinho.

**Referência.** G58 · `docs/arch/telas.md` §17.11.13, `docs/arch/modelagem-dados.md` §3.5.4.1, §3.5.4.2, `architecture.md` §4.19 ·
`multiplos-pets.md` §3.2.2.

**Pronto quando.**
- testes: as três linhas da tabela P5 dão o alerta certo; nada é bloqueado; capacidade em pets.
- *(19/11 — pendência 6, resolvida)* no painel do dono, o nome do tutor sem artigo e sem gênero
  (*"Ligar para Carla"*, *"Tata escolheu"*); botão desabilitado com cadeado e borda tracejada
  (`docs/arch/telas.md` §17.11.13; `marca-identidade.md` §7.5).
- *(25/11/2026 — sem bairro reconhecido, `docs/arch/modelagem-dados.md` §3.8.1)* na montagem das
  viagens, o endereço de bairro escolhido pelo tutor (ViaCEP com bairro fora da lista, vazio ou
  fora do ar) aparece **completo**, com a marca *"bairro
  informado pelo cliente"*, lida do **snapshot da `Reserva`** (a marca da T-062). Risco aceito: o
  tutor pode escolher um bairro coberto sem morar nele; o motorista vai à rua real e o dono vê a
  marca antes. Teste: reserva com a marca mostra o aviso; sem a marca, não mostra; editar o
  `Endereco` depois não muda a marca da reserva.
- tela: `taxi-dog.html` (montagem) e a pergunta P5 em `carrinho.html`.

**Para se.** Houver pendência aberta para esta tela em *"Pendências para o designer"* (`docs/telas.md`) — **34** *(25/11)*. *(coluna nova passa)*

### T-031 · tela do motorista

| | |
|---|---|
| **Etapa** | E4 |
| **Modelo / esforço** | `opusplan` · `high` |
| **Revisores** | `revisor-de-codigo` · `revisor-de-testes` · `revisor-de-notificacoes` · `revisor-de-seguranca` |
| **Tipo** | `código` |
| **Status** | `a fazer` |
| **Merge** | `manual` |

> *22/11/2026:* + `revisor-de-notificacoes` · `revisor-de-seguranca`: notificações (o
> *"desça"* só para os pets da viagem) e segurança (login `OPERADOR`, empresa A não vê a B)
> (revisão da Tipo/caminhos).

> *22/11/2026:* Merge manual: revisor sensível.

**Objetivo.** Login `OPERADOR` da empresa; A caminho → Cheguei → Com o pet / Entregue, com os
horários reais.

**Referência.** `docs/arch/telas.md` §17.11.13, `docs/arch/modelagem-dados.md` §3.7.7, `docs/arch/roadmap.md` §8.3 (nota de 15/11) ·
`notificacoes.md` §5.2.

**Pronto quando.**
- testes: *"A caminho"* dispara o *"desça"* só para os pets daquela viagem; cada passo grava o
  horário real; a empresa A não vê viagem da B.
- *(19/11 — pendência 6, resolvida; `docs/arch/telas.md` §17.11.13)* a tela abre na **lista das
  viagens do dia** (carro, placa, motorista escalado); quem está com o aparelho escolhe, o
  aparelho guarda a escolha, e há *"Trocar viagem"*; sem viagem: *"Nenhuma viagem montada para
  hoje"* com *"Atualizar"*; *"este carro recebe um chamado"*, nunca *"você"*
  (`taxi-dog.html` X4, X5, X10, X13–X15).
- tela: `taxi-dog.html` (motorista), celular e tablet, **sem personalizar pela pessoa logada**.

**Para se.** Houver pendência aberta para esta tela em *"Pendências para o designer"* (`docs/telas.md`).

### T-032 · busca não realizada (G63) + taxi dog no cancelamento do último pet (G62)

| | |
|---|---|
| **Etapa** | E4 |
| **Modelo / esforço** | `opus` · `xhigh` |
| **Revisores** | `revisor-de-agenda` · `revisor-financeiro` · `revisor-de-notificacoes` |
| **Tipo** | `código` |
| **Status** | `a fazer` |
| **Merge** | `manual` |

**Objetivo.** Busca não realizada só com as 4 provas, `Reserva.originada_de` e o prazo de 15 min
no motor; taxi dog segue o último pet ativo. O dinheiro é aplicado pelo fornecedor, fora da
plataforma — status, origem e antecedência são gravados.

**Referência.** G63 · G62 · `cancelamentos.md` §4.4 · `multiplos-pets.md` §3.5.1 ·
`architecture.md` §6 (15/11).

**Pronto quando.**
- testes: sem as 4 provas não marca; 15 min sem resposta segue o não comparecimento; remarcar com
  taxi dog cria reserva nova com `originada_de`; cancelar 1 de 2 pets mantém o taxi dog e o último
  o leva com o mesmo desfecho.
- tela: `taxi-dog.html` X5–X11 e `tutor-agendamentos.html` I1–I3.

**Para se.** Dinheiro (item 2). A coluna `originada_de` passa · houver pendência aberta para esta tela em *"Pendências para o designer"* (`docs/telas.md`).

**— Telas finais —**

### T-033 · tutor: cancelar, remarcar, consulta por atraso

| | |
|---|---|
| **Etapa** | E4 |
| **Modelo / esforço** | `opusplan` · `high` |
| **Revisores** | `revisor-de-agenda` · `revisor-de-testes` · `revisor-financeiro` *(calcula e exibe retenção e estorno — o valor na tela precisa estar certo mesmo sem dinheiro passando pela plataforma)* |
| **Tipo** | `código` |
| **Status** | `a fazer` |
| **Merge** | `manual` |

**Objetivo.** Cancelar, remarcar (usa a T-027) e responder à consulta por atraso; retenção e
estorno exibidos como *"O {pet shop} devolve R$ X pelo Pix"*.

**Referência.** `docs/arch/telas.md` §17.11.16 · `cancelamentos.md` §2, §3, §7 ·
`docs/telas.md`, *Pendências para o designer* 5.

**Pronto quando.**
- testes: a escada (0% · 25%) contra o horário combinado; o texto começa pelo total; recusa por
  atraso tem origem `FORNECEDOR` e nenhuma retenção; remarcar vem antes de cancelar.
- *(19/11 — `docs/telas.md`, pendência 5, resolvida, e pergunta 12)* o texto diz quem
  devolve e o prazo: *"O {pet shop} devolve pelo Pix · R$ X"* + *"Em até 24 horas, fora da
  {BRAND.name}…"* (`marca-identidade.md` §6.3); **cancelar antes do Pix** (C4): sem custo e sem
  valores, mesmo com menos de 4h, origem `CLIENTE` (`docs/arch/modelagem-dados.md` §3.7.4); teste: reserva
  `AGUARDANDO_PAGAMENTO` com −4h cancela sem retenção, e a mesma reserva `AGENDADO` com −4h
  retém 25% (controle).
- tela: `tutor-agendamentos.html` (cancelar, remarcar, consulta, C4), três tamanhos.

**Para se.** Dinheiro — o valor retido e devolvido é calculado e exibido (item 2) · transição
nova `AGUARDANDO_PAGAMENTO → CANCELADO` para o cancelamento antes do Pix — hoje só existe
`→ EXPIRADO` e `→ AGENDADO` em `TRANSICOES`; é a mesma que a T-017 decide para *"Cancelar por
falta de pagamento"* (item 1) · houver pendência aberta para esta tela em *"Pendências para o designer"* (`docs/telas.md`).

### T-063 · pet que faleceu

| | |
|---|---|
| **Etapa** | E4 |
| **Modelo / esforço** | `opusplan` · `high` |
| **Revisores** | `revisor-de-agenda` · `revisor-de-testes` |
| **Tipo** | `código` |
| **Status** | `a fazer` |
| **Merge** | `manual` |

**Objetivo.** O pet ganha o estado *"faleceu"*, marcado pelo tutor em Minha conta (com
confirmação) ou pela equipe no Admin. **O pet nunca é apagado:** some das escolhas de
agendamento e da lista de pets ativos, e o histórico continua em Meus agendamentos. As reservas
futuras dele são **canceladas sem custo, independentemente da antecedência** (no MVP o pet shop
devolve o Pix integral), e nenhum lembrete sai para ele.

**Referência.** `cancelamentos.md` §3 · `multiplos-pets.md` §3.5, §3.5.1 (taxi dog segue o
último pet ativo) · `docs/arch/modelagem-dados.md` §3.7.4 (`ator` × `origem`), `docs/arch/motor-notificacoes.md` §15 · T-033.

**Pronto quando.**
- testes: marcar cancela as reservas futuras desse pet sem retenção, e as de outro pet da mesma
  reserva seguem (controle); o pet não aparece para agendar; o histórico continua; o motor não
  gera mensagem para ele.
- *(19/11 — `docs/telas.md`, pergunta 13 e pendência 11, resolvidas; `docs/arch/modelagem-dados.md`
  §3.3)*: a opção fica no fim de *"Editar pet"*; o pet vai para **"Histórico"**, com
  **"Desfazer"** — desfazer devolve o pet com o mesmo cadastro e **não** restaura as reservas
  canceladas; numa reserva com outros pets, **o tutor escolhe quais cancelar** (o que faleceu
  sempre; os outros desmarcados); **sem retenção mesmo com menos de 4h**, origem `CLIENTE`; o
  pet shop vê *"Cancelada pelo tutor"*, sem o motivo; cancelar o último pet ativo com taxi dog
  leva o taxi dog junto (P6). Testes: −4h cancela sem retenção; desfazer não recria reserva;
  pet desmarcado da mesma reserva continua de pé (controle).
- tela: *"Faleceu"* em Minha conta, com confirmação; o histórico em Meus agendamentos
  (`conta-tutor.html` 16–21, `conta-tutor-tablet-desktop.html` K16–K19).

**Para se.** Status ou origem novos no enum (item 1) — decidir no plan mode · **coluna nova no
`Pet`** para o estado e a data (migration), e como marcar *"sem retenção mesmo com −4h"* —
decidir no plan mode · houver pendência aberta para esta tela em *"Pendências para o designer"*
(`docs/telas.md`).

### T-034 · avaliação + contestação do não comparecimento

| | |
|---|---|
| **Etapa** | E4 |
| **Modelo / esforço** | `opusplan` · `high` |
| **Revisores** | `revisor-de-codigo` · `revisor-de-testes` · `revisor-de-agenda` |
| **Tipo** | `código` |
| **Status** | `a fazer` |
| **Merge** | `manual` |

> *22/11/2026:* + `revisor-de-agenda`: agenda (contestação do `NAO_COMPARECEU` e o prazo de
> 24 horas úteis) (revisão da Tipo/caminhos).

> *22/11/2026:* Merge manual: revisor sensível.

**Objetivo.** Avaliação coletada desde já (uma por pet; nota só com 10+, sempre com a
quantidade) e contestação em 24 horas úteis.

**Referência.** `docs/arch/telas.md` §17.11.7, §17.11.16 · `cancelamentos.md` §4.2, §6.3, §8.1.

**Pronto quando.**
- testes: uma avaliação por pet atendido; a nota nunca aparece sem a quantidade e some abaixo
  de 10; contestação fora das 24h úteis recusada.
- tela: `tutor-agendamentos.html` (avaliar, contestar).

**Para se.** Houver pendência aberta para esta tela em *"Pendências para o designer"* (`docs/telas.md`). *(tabela nova passa)*

### T-035 · painel: fechar o dia, relatório básico, minha confiabilidade

| | |
|---|---|
| **Etapa** | E4 |
| **Modelo / esforço** | `opusplan` · `high` |
| **Revisores** | `revisor-de-agenda` |
| **Tipo** | `código` |
| **Status** | `a fazer` |
| **Merge** | `manual` |

**Objetivo.** As três telas finais do painel.

**Referência.** `docs/arch/telas.md` §17.11.17 · `cancelamentos.md` §5, §8.

**Pronto quando.**
- testes: `OUTRO` exige texto; horário reservado só fecha pelo fluxo com cliente; relatório por
  van ou por profissional; confiabilidade só para o dono (`OPERADOR` → 403).
- *22/11/2026* (`docs/arch/telas.md` §17.11.17, `cancelamentos.md` §5.3):
  - devolução **pelo pet shop, pelo Pix, em até 24 horas** — nenhum texto diz "automaticamente";
  - reservas aguardando Pix no dia fechado são canceladas **sem devolução**, com mensagem própria
    (`notificacoes.md` §10);
  - o atalho *"Fechar este dia"* na agenda do dia **só para o dono**;
  - teste: o operador não acessa fechar o dia (403).
- tela: `painel-fechar-relatorio-confiabilidade.html` — pendência **31**.

**Para se.** Houver pendência aberta para esta tela em *"Pendências para o designer"* (`docs/telas.md`) — **31**.

### T-036 · resultado do mês + custos lançados pelo dono

| | |
|---|---|
| **Etapa** | E4 |
| **Modelo / esforço** | `opus` · `high` |
| **Revisores** | `revisor-de-codigo` · `revisor-de-testes` · `revisor-financeiro` · `revisor-de-seguranca` |
| **Tipo** | `código` |
| **Status** | `a fazer` |
| **Merge** | `manual` |

> *22/11/2026:* + `revisor-financeiro` · `revisor-de-seguranca`: financeiro (margem e rateio)
> e segurança (`OPERADOR` não vê dinheiro, `docs/arch/seguranca-lgpd.md` §16.2) (revisão da Tipo/caminhos).

> *22/11/2026:* Merge manual: revisor sensível.

> *22/11/2026 (decisões de 21–22/11):* passa a **"resultado do mês + custos lançados pelo dono"**
> — sai o lançamento pelo Admin (`docs/arch/modelagem-dados.md` §3.9.4, itens 1 a 9; §3.9.5).
> `revisor-financeiro` e Merge `manual` já estavam.

> *26/11/2026:* não espera o **G25** — a semente de categorias é observada no teste, nos custos
> que o dono do Studio lança no autocadastro (`architecture.md` §6, linha de 26/11).

**Objetivo.** Margem da van × resultado com rateio no Pet Móvel; loja inteira no Pet Shop;
~~custos lançados pelo Admin~~ **custos lançados pelo dono, numa tela própria, nos três
tamanhos** — categoria opcional, *"De qual van?"* / *"Da empresa"* com **Não dividir** ou
**Dividir entre** as vans escolhidas, **trechos de valor**, regra do passado e a linha **"Custos
sem divisão"**.

**Referência.** `docs/arch/telas.md` §17.11.15, `docs/arch/modelagem-dados.md` §3.9.4, §3.9.5, §3.9.6, `architecture.md` §4.20.

**Pronto quando.**
- testes: a margem usa a van que atendeu; o rateio nos três estados fecha com o total; custo
  recorrente repete no mês; `OPERADOR` não vê.
- migration *(22/11)*: o model de custo **ainda não existe no código** — nasce com a **relação
  custo ↔ vans** (as unidades que dividem) e os **trechos de valor** (mês de início + mês de
  encerramento).
- testes *(22/11)*:
  - rateio só entre as vans escolhidas (Igual e Pelo faturamento);
  - *"Não dividir"* fica fora da margem das vans;
  - soma dos resultados com rateio das vans − custos sem divisão = resultado da empresa
    (o exemplo do §3.9.5 fecha em R$ 7.500);
  - sem categoria, grava `OUTRO`;
  - editar um trecho não altera meses anteriores a ele, nem apaga mudança posterior;
  - encerrar remove as mudanças marcadas depois do mês de encerramento e mantém as anteriores;
  - começo retroativo limitado ao mês de entrada do pet shop;
  - mudança no passado pede confirmação listando os meses afetados;
  - o operador não vê (403).
- tela: `custos-pet-shop.html` (lançamento, nos três tamanhos) e `resultado-do-mes.html` —
  pendência **27** *(resolvida em 21/11)*.

**Para se.** Houver pendência aberta para esta tela em *"Pendências para o designer"* (`docs/telas.md`) — **27**.

### T-049 · fechar a E4

| | |
|---|---|
| **Etapa** | E4 |
| **Modelo / esforço** | `opusplan` · `low` |
| **Revisores** | os do projeto aplicáveis à etapa — no mínimo `revisor-de-agenda` |
| **Tipo** | `código` |
| **Status** | `a fazer` |
| **Merge** | `manual` |

**Objetivo.** Os quatro passos da **T-047**: tela (`docs/arch/telas.md` §17.4); revisão local do recorte da última tag
`etapa/*` até a `main`; perguntar se quer o `/code-review ultra` (opcional); sem bloqueante, tag
`etapa/E4-fechada` e `feito`.

**Referência.** `docs/arch/telas.md` §17.4 · processo.

**Pronto quando.** Revisão sem achado bloqueante; tag criada e no GitHub. Tela: não tem —
processo.

**Para se.** Houver achado bloqueante.

**— Busca completa —**

### T-038 · coordenada digitada pela dona na aprovação, no back-office (só Pet Shop)

| | |
|---|---|
| **Etapa** | busca |
| **Modelo / esforço** | `opusplan` · `high` |
| **Revisores** | `revisor-de-seguranca` |
| **Tipo** | `código` |
| **Status** | `a fazer` |
| **Merge** | `manual` |

> *19/11/2026:* era *"geocodificar o endereço do fornecedor"* (Mapbox Permanent). Geocodificação
> é step 2 — sem custo novo antes do teste (`architecture.md` §6, linha de 19/11).

> *22/11/2026:* ~~"coordenada do fornecedor digitada no Admin"~~ → **digitada pela dona na
> aprovação, no back-office, só para Pet Shop** (`docs/arch/telas.md` §17.11.19 item 9). Pet
> Móvel não tem coordenada. O Django Admin fica só para emergência.

**Objetivo.** Coordenada do Pet Shop (latitude e longitude) **digitada pela dona na aprovação, no
back-office**, com validação de faixa; Pet Móvel sem coordenada; sem serviço de geocodificação,
sem dependência nova. Esta tarefa faz a regra e o serviço; **o campo na tela de aprovação é da
T-072**, que chama esse serviço. Até lá, o seed preenche a coordenada dos Pet Shops.

**Referência.** G21 · `docs/arch/modelagem-dados.md` §3.8.5, `docs/arch/seguranca-lgpd.md` §16.3,
`docs/arch/telas.md` §17.11.19 item 9, `architecture.md` §6 (19/11).

**Pronto quando.**
- testes: coordenada fora da faixa é recusada no campo, nas portas que existirem (serviço e
  Admin, que continua porta de emergência), e a válida passa (controle); **Pet Móvel não recebe
  coordenada**; o endereço do tutor nunca ganha coordenada; nenhuma chamada de rede.
- tela: o campo na aprovação do back-office vem na T-072 — aqui, o dado para a T-039.

**Para se.** —

### T-039 · distância em km, ordenação e nota na busca

| | |
|---|---|
| **Etapa** | busca |
| **Modelo / esforço** | `opusplan` · `high` |
| **Revisores** | `revisor-de-codigo` · `revisor-de-testes` |
| **Tipo** | `código` |
| **Status** | `a fazer` |
| **Merge** | `auto` *(25/11: toca pastas do PARADA_POR_CAMINHO — o portão pergunta e o PR espera merge manual; o campo fica `auto` para a sessão rodar em Sonnet)* |

> *19/11/2026:* a geolocalização (*"usar minha localização"*) saiu — vai para o step 2 (serviço
> pago, `architecture.md` §6, linha de 19/11). Ficam a distância, a ordenação e a nota.
>
> *24/11/2026 (T-009, decisão do arquiteto):* **o centroide de cada bairro entra no escopo
> desta tarefa.** A T-009 curou os bairros das três cidades só pelo nome: `latitude` e
> `longitude` estão nulos, e sem elas o km do tutor não tem de onde partir (§3.8.6). Fonte
> pública a decidir aqui (IBGE ou OSM). ⚠️ **Os nomes curados (dos Correios) podem não bater
> com os polígonos da fonte.** Bairro sem par, ou com par duvidoso, precisa de conferência
> antes de gravar o centroide, e o resultado fica registrado.

**Objetivo.** A antiga onda 2 da busca, agora no MVP, menos a geolocalização: distância em km a
partir da coordenada do Pet Shop digitada pela dona na aprovação (T-038; *até 22/11, "no
Admin"*), ordenação e nota.

**Referência.** `docs/arch/modelagem-dados.md` §3.8.6, §3.8.7, `docs/arch/telas.md` §17.11.4 (15/11), `docs/arch/telas.md` §17.11.7, `architecture.md` §6 (19/11) ·
`cancelamentos.md` §8.1.

**Pronto quando.**
- dado *(24/11)*: centroide de cada `BAIRRO` das três cidades preenchido, com a fonte e a
  conferência dos nomes registradas.
- testes: a distância sai do centroide da região do cliente até a coordenada do fornecedor
  (T-038); o móvel não tem km (*"vai até você"*); avaliação só ordena quem tem 10+.
- testes *(19/11 — `docs/telas.md`, pergunta 10 e pendência 10; `docs/arch/modelagem-dados.md`
  §3.8.6)*: **`Distância · Preço · Nota`**; por distância, **Pet Móveis no topo** pela próxima
  vaga, depois os Pet Shops pelo km; por preço, o **total da reserva** (pets, serviços e taxi
  dog), e sem pet e serviço a opção vem desativada com o motivo; por nota, 10+ primeiro e o
  resto no fim; *"~N km do seu bairro"* com km inteiro e *"menos de 1 km"* abaixo de 1 (teste
  de borda em 0,99 e 1,0); visitante só com a cidade: sem km, Distância e Preço desativadas,
  Nota marcada. **Ordenar por disponibilidade não entra** (step 2, 8.16).
- tela: `busca.html` (1–3, 10, 11, 14–16) e `busca-tablet-desktop.html` (B1–B4) com km e
  ordenação — ~~o mock atual é sem km~~ *mock novo de 19/11*; no tablet e no desktop, cabeçalho
  só com a cidade e *"Distância a partir de"*.

**Para se.** Houver pendência aberta para esta tela em *"Pendências para o designer"* (`docs/telas.md`).

### T-050 · fechar a busca completa

| | |
|---|---|
| **Etapa** | busca completa |
| **Modelo / esforço** | `opusplan` · `low` |
| **Revisores** | os do projeto aplicáveis à etapa — no mínimo `revisor-de-seguranca` (endereço e coordenada, `docs/arch/seguranca-lgpd.md` §16.3) |
| **Tipo** | `código` |
| **Status** | `a fazer` |
| **Merge** | `manual` |

**Objetivo.** Os quatro passos da **T-047**: tela (`docs/arch/telas.md` §17.4); revisão local do recorte da última tag
`etapa/*` até a `main`; perguntar se quer o `/code-review ultra` (opcional); sem bloqueante, tag
`etapa/busca-completa-fechada` e `feito`.

**Referência.** `docs/arch/telas.md` §17.4 · processo.

**Pronto quando.** Revisão sem achado bloqueante; tag criada e no GitHub. Tela: não tem —
processo.

**Para se.** Houver achado bloqueante.

**— Cadastro do fornecedor, back-office e páginas legais —**

> *22/11/2026 — das decisões de arquitetura de 21 e 22/11* (`docs/arch/telas.md` §17.11.19–21,
> `docs/arch/modelagem-dados.md` §3.9.7, `architecture.md` §6). Ficam antes do *"—
> Endurecimento —"*, para a revisão da T-051 alcançá-las, e antes do piloto (T-043). A ordem física
> é a de dependência: ~~**T-080 →**~~ ~~**T-069 →**~~ **T-070 → T-071 → T-072 → T-073 → T-074 →
> T-076 → T-075 → T-077 → T-078 → T-079**. *(22/11: a T-080 subiu para logo antes da T-014, na
> E3.5.)* *(25/11: a T-069 foi para logo depois da T-057, antes da T-013 — Ordem de 25/11 em
> "Como usar".)*

### T-070 · cadastro do fornecedor

| | |
|---|---|
| **Etapa** | antes do piloto |
| **Modelo / esforço** | `opus` · `high` |
| **Revisores** | `revisor-de-seguranca` · `revisor-financeiro` |
| **Tipo** | `código` |
| **Status** | `a fazer` |
| **Merge** | `manual` |

**Objetivo.** O fornecedor se cadastra sozinho: **`/para-pet-shops`**, as etapas (conta →
empresa → onde atende → equipe e vans → catálogo → vagas → chave Pix → *"Enviar para análise"*),
**rascunho**, envio, *"Cancelar envio e editar"*, e os **e-mails de aprovação e de recusa**
(com o motivo).

**Referência.** `docs/arch/telas.md` §17.11.19 A · `notificacoes.md` §10.1 ·
`docs/arch/modelagem-dados.md` §3.1, §3.9.1.

**Pronto quando.**
- testes: enviar exige empresa, onde atende, equipe e vans e chave Pix (catálogo e vagas não);
  em análise o cadastro é só leitura; *"Cancelar envio e editar"* volta a `RASCUNHO`; `RECUSADO`
  corrige e volta a `EM_ANALISE`; Pet Móvel declara só cidades; a mesma conta pode ser tutor e
  dono; os e-mails de aprovação e recusa saem (backend de teste).
- tela: `/para-pet-shops` e as etapas, nos três tamanhos — pendência **14**.

**Para se.** depois da T-069 e da T-080 · houver pendência aberta para esta tela em
*"Pendências para o designer"* (`docs/telas.md`) — **14**.

### T-071 · chave Pix e mudanças pendentes

| | |
|---|---|
| **Etapa** | antes do piloto |
| **Modelo / esforço** | `opus` · `high` |
| **Revisores** | `revisor-de-seguranca` · `revisor-financeiro` |
| **Tipo** | `código` |
| **Status** | `a fazer` |
| **Merge** | `manual` |

**Objetivo.** Chave Pix de tipo **CNPJ, e-mail, celular ou aleatória** (formato de CPF recusado);
o checkout mostra *"Confira se o recebedor é {razão social}"*; **CNPJ novo, chave Pix nova e
endereço da loja** entram como **mudança pendente** — até a dona aprovar, vale o aprovado.

**Referência.** `docs/arch/telas.md` §17.11.19 B, C · `docs/arch/modelagem-dados.md` §3.9.1 ·
`notificacoes.md` §10 (*"Endereço novo da loja"*).

**Pronto quando.**
- testes:
  - chave no formato de CPF é recusada;
  - chave nova não aparece no checkout antes da aprovação;
  - aprovar troca, recusar mantém a anterior;
  - CNPJ e endereço novos seguem a mesma regra; CNPJ novo já cadastrado é recusado na hora,
    sem virar mudança pendente (regra da T-069);
  - o checkout mostra a razão social.
- tela: chave Pix no cadastro e em "Dados do pet shop", a linha do checkout e o *"pendente"* no
  painel do dono — pendências **14, 15 e 24**.

**Para se.** depois da T-069 e da T-013 · Dinheiro — o que o checkout mostra para o tutor pagar
(§10.4 item 2) · houver pendência aberta para esta tela em *"Pendências para o designer"*
(`docs/telas.md`) — **14, 15 e 24**.

### T-072 · back-office: aprovações e ações

| | |
|---|---|
| **Etapa** | antes do piloto |
| **Modelo / esforço** | `opus` · `high` |
| **Revisores** | `revisor-de-seguranca` |
| **Tipo** | `código` |
| **Status** | `a fazer` |
| **Merge** | `manual` |

**Objetivo.** O back-office da dona com ações: aprovar e recusar cadastro e mudanças pendentes
(antigo e novo lado a lado), **digitar a coordenada** do Pet Shop na aprovação (serviço da
T-038), pausar e
reativar, bloquear e desbloquear tutor — com as telas do tutor bloqueado e do fornecedor
pausado; confirmação em toda ação; atualização a cada 1 minuto; **contato da equipe em
configuração** (§17.11.19 H).

**Referência.** `docs/arch/telas.md` §17.11.18, §17.11.19 A, C, D, E, H · T-065.

**Pronto quando.**
- testes:
  - toda ação → 403 para tutor e fornecedor;
  - recusa sem motivo é recusada;
  - tutor bloqueado não cria reserva pelo serviço (não só pela tela);
  - o tutor bloqueado cancela e paga o que já tinha;
  - toda ação gera uma linha no histórico.
- tela: back-office (em análise, mudanças pendentes, ações) e as telas de pausado e bloqueado —
  pendências **15 e 25**.

**Para se.** depois da T-071 e da T-065 e da T-038 · houver pendência aberta para esta tela em
*"Pendências para o designer"* (`docs/telas.md`) — **15 e 25**.

### T-073 · back-office: fichas, clientes e movimentado

| | |
|---|---|
| **Etapa** | antes do piloto |
| **Modelo / esforço** | `opus` · `high` |
| **Revisores** | `revisor-financeiro` · `revisor-de-seguranca` |
| **Tipo** | `código` |
| **Status** | `a fazer` |
| **Merge** | `manual` |

**Objetivo.** Ficha do fornecedor (com o histórico), clientes (lista com busca por nome ou
telefone, e ficha) e o **"Movimentado pelo app"** por fornecedor — Pix confirmado menos
devoluções, com reservas, pets atendidos e ticket médio, em 7 dias, 30 dias e no mês; **nunca
"ganhos"**.

**Referência.** `docs/arch/telas.md` §17.11.19 E · `architecture.md` §4.20.

**Pronto quando.**
- testes:
  - o movimentado bate com Pix confirmado menos devoluções;
  - a ficha do cliente → 403 para quem não é da equipe.
- tela: fichas e lista de clientes — pendência **15**.

**Para se.** depois da T-072 · Dinheiro — o movimentado exibe valor (§10.4 item 2) · houver
pendência aberta para esta tela em *"Pendências para o designer"* (`docs/telas.md`) —
**15**.

### T-074 · custos da plataforma

| | |
|---|---|
| **Etapa** | antes do piloto |
| **Modelo / esforço** | `opus` · `high` |
| **Revisores** | `revisor-financeiro` · `revisor-de-seguranca` |
| **Tipo** | `código` |
| **Status** | `a fazer` |
| **Merge** | `manual` |

**Objetivo.** A área de custos da Pet Hub no back-office, **numa tabela separada** da dos pet
shops: em reais, valor da fatura, mensal ou avulso com **trechos de valor**, categorias
(infraestrutura, serviços, jurídico, marca), total do mês e acumulado, espaço para a receita do
step 2; permissão **"ver custos da plataforma"**, só da dona.

**Referência.** `docs/arch/modelagem-dados.md` §3.9.7, §3.9.4 (trechos de valor) ·
`docs/arch/telas.md` §17.11.19 item 25 · `custos.md`.

**Pronto quando.**
- testes:
  - sem a permissão → 403 (inclusive para outra pessoa da equipe);
  - um pet shop nunca lê essa tabela;
  - a regra de trechos de valor é a mesma da T-036 (editar um trecho não altera meses
    anteriores; encerrar remove as mudanças posteriores).
- tela: custos da plataforma no back-office — pendência **28**.

**Para se.** depois da T-072 e da T-036 · Dinheiro (§10.4 item 2) · houver pendência aberta para
esta tela em *"Pendências para o designer"* (`docs/telas.md`) — **28**.

### T-076 · dados do pet shop e logins da equipe

| | |
|---|---|
| **Etapa** | antes do piloto |
| **Modelo / esforço** | `opus` · `high` |
| **Revisores** | `revisor-de-seguranca` · `revisor-de-agenda` · `revisor-de-notificacoes` |
| **Tipo** | `código` |
| **Status** | `a fazer` |
| **Merge** | `manual` |

**Objetivo.** **"Dados do pet shop"** (só o dono), reaproveitando os formulários do cadastro —
taxi dog e cidades só em "O que atendo", com resumo e link; **logins da equipe** (`OPERADOR`)
com usuário `{empresa}.{posto}`, senha do dono, sem limite; *"Entrar"* aceitando e-mail,
celular ou usuário; e as **mudanças que atingem reservas marcadas** (vale para reservas novas;
van ou profissional com reserva futura não sai; endereço pela mudança pendente).

**Referência.** `docs/arch/telas.md` §17.11.19 F, §17.11.14 · `docs/arch/seguranca-lgpd.md`
§16.6 · `docs/arch/modelagem-dados.md` §3.1 · `notificacoes.md` §10 (*"Endereço novo da loja"*).

**Pronto quando.**
- testes:
  - desativar ou trocar a senha encerra as sessões;
  - reativar exige senha nova;
  - o nome de usuário é único entre empresas;
  - remover van ou profissional com reserva futura é recusado;
  - tirar uma cidade não altera reservas marcadas;
  - endereço aprovado gera o aviso a cada tutor com reserva futura (simulado);
  - a recuperação de senha com formato de usuário nunca revela se ele existe.
- tela: "Dados do pet shop" e "Equipe" — pendência **29**.

**Para se.** depois da T-070 e da T-071 e da T-022 · houver pendência aberta para esta tela em
*"Pendências para o designer"* (`docs/telas.md`) — **29**.

### T-075 · navegação do painel e troca de papel

| | |
|---|---|
| **Etapa** | antes do piloto |
| **Modelo / esforço** | `opus` · `high` |
| **Revisores** | `revisor-de-codigo` · `revisor-de-seguranca` |
| **Tipo** | `código` |
| **Status** | `a fazer` |
| **Merge** | `manual` |

**Objetivo.** O menu do painel (Agenda do dia · Fila · Vagas/Horários · Catálogo · Taxi dog ·
Resultado, com a aba Relatório · Custos · Confiabilidade · Dados do pet shop; no fim, Termos para
pet shops · Política de privacidade · Fale com a equipe); **o operador vê só agenda, fila e taxi
dog**; e a troca *"Meus pets / Meu pet shop"* na mesma conta.

**Referência.** `docs/arch/telas.md` §17.11.19 G, item 11 · `docs/arch/seguranca-lgpd.md` §16.2.

**Pronto quando.**
- testes:
  - o operador acessa só agenda, fila e taxi dog;
  - o menu do operador não lista o resto;
  - a mesma conta troca entre tutor e dono.
- tela: o menu nos três tamanhos — pendência **30**.

**Para se.** depois da T-076 e da T-035 e da T-036 · houver pendência aberta para esta tela em
*"Pendências para o designer"* (`docs/telas.md`) — **30**.

### T-077 · páginas de erro

| | |
|---|---|
| **Etapa** | antes do piloto |
| **Modelo / esforço** | `opusplan` · `medium` |
| **Revisores** | `revisor-de-codigo` |
| **Tipo** | `código` |
| **Status** | `a fazer` |
| **Merge** | `auto` |

**Objetivo.** **404** conforme quem está logado (dono ou operador → agenda do dia; tutor ou
visitante → busca; equipe → back-office) e **500 estática**, sem banco e sem dados do usuário,
com *"Voltar ao início"* e o contato da equipe. Hoje só existe `templates/403.html`.

**Referência.** `docs/arch/telas.md` §17.11.20, §17.11.19 H · `docs/arch/hospedagem.md` §13.5.

**Pronto quando.**
- testes:
  - 404 por papel;
  - a 500 renderiza sem banco;
  - nenhum detalhe técnico com `DEBUG` desligado.
- tela: `erros.html` (404 e 500, E1–E7) — pendência **26** *(resolvida em 21/11)*.

**Para se.** depois da T-072 · houver pendência aberta para esta tela em *"Pendências para o
designer"* (`docs/telas.md`) — **26**.

### T-078 · texto provisório da política e dos termos

| | |
|---|---|
| **Etapa** | antes do piloto |
| **Modelo / esforço** | `opus` · `high` |
| **Revisores** | *nenhum (§3.1.1)* |
| **Tipo** | `documento` |
| **Status** | `a fazer` |
| **Merge** | `manual` |

**Objetivo.** Gerar os três documentos provisórios — **Termos de uso** (tutor), **Termos para pet
shops** e **Política de privacidade** — a partir do inventário de dados do
`docs/arch/seguranca-lgpd.md` §16, num caminho que a T-079 lê.

**Referência.** `docs/arch/telas.md` §17.11.21 item 3 · `docs/arch/seguranca-lgpd.md` §16 ·
G60 · G65.

**Pronto quando.**
- os três documentos existem, com *"Versão provisória do período de teste. A versão oficial será
  publicada antes do lançamento."* no topo e *"Versão de {data}"* embaixo do título;
- nada promete o que não sabemos cumprir (prazos de retenção: *"será detalhado na versão
  oficial"*); o processamento fora do Brasil está declarado (§16.5); a retenção e os backups
  seguem o §16.4.1; *(24/11, T-009)* o ViaCEP está entre os terceiros, porque o CEP do
  endereço vai a ele (§16.5).
- tela: não tem — documento.

**Para se.** —

### T-079 · páginas legais e aceite versionado

| | |
|---|---|
| **Etapa** | antes do piloto |
| **Modelo / esforço** | `opus` · `high` |
| **Revisores** | `revisor-de-seguranca` |
| **Tipo** | `código` |
| **Status** | `a fazer` |
| **Merge** | `manual` |

**Objetivo.** As páginas dos três documentos, **versão por documento**, **aceite registrado**
(usuário, documento, versão, data), **novo aceite só do que mudou**, os **bloqueios sem o novo
aceite** (tutor e dono só cumprem o combinado; o operador trabalha normalmente) e o **rodapé do
tutor**.

**Referência.** `docs/arch/telas.md` §17.11.21 · `docs/arch/modelagem-dados.md` §3.1.1 · G60.

**Pronto quando.**
- testes:
  - sem aceite, o tutor não cria reserva, mas cancela e paga;
  - o operador nunca é bloqueado;
  - o dono sem aceite opera a agenda, mas não edita o catálogo.
- tela: as páginas legais, a linha de aceite acima do botão e o rodapé do tutor — pendência
  **32**.

**Para se.** depois da T-078 e da T-070 e da T-072 · houver pendência aberta para esta tela em
*"Pendências para o designer"* (`docs/telas.md`) — **32**.

**— Endurecimento —**

### T-040 · HSTS de 1 ano (G36)

> *16/11/2026:* **parte do Sentry (G51) feita na e3.5 em 16/11** — `max_request_body_size="never"`,
> `include_local_variables=False` e `before_breadcrumb` sem o ViaCEP, com os testes em
> `tests/test_settings.py` (seção "O CEP não chega ao Sentry"). Era bloqueante da revisão da
> e3.5: o merge levava a busca sem cadastro para produção. A tarefa ficou só com o HSTS.

| | |
|---|---|
| **Etapa** | E7 |
| **Modelo / esforço** | `opusplan` · `medium` |
| **Revisores** | `revisor-de-seguranca` |
| **Tipo** | `código` |
| **Status** | `a fazer` |
| **Merge** | `manual` |

**Objetivo.** Subir o HSTS para 1 ano, depois de ~2 semanas de HTTPS saudável em produção.

**Referência.** G36 · A22 (`docs/status.md` §12) · `docs/arch/hospedagem.md` §13.10, `docs/arch/seguranca-lgpd.md` §16.6.

**Pronto quando.**
- testes: `SECURE_HSTS_SECONDS = 31536000` com `DEBUG=False`; `includeSubDomains`/`preload`
  avaliados e a decisão registrada no G36.
- testes *(16/11)*: teste que falha se `traces_sample_rate` for ligado sem um
  `before_send_transaction` que tire o path do ViaCEP (A20).
- testes *(17/11)*: os cabeçalhos `Cf-Connecting-Ip`, `True-Client-Ip` e `X-Forwarded-For` não
  chegam ao Sentry (A22), com teste que trave isso.
- tela: nenhuma.

**Para se.** `config/settings.py` (item 4).

### T-041 · rate limit no login e em `/busca/regiao/` + prazo total do ViaCEP

| | |
|---|---|
| **Etapa** | E7 |
| **Modelo / esforço** | `opusplan` · `high` |
| **Revisores** | `revisor-de-seguranca` |
| **Tipo** | `código` |
| **Status** | `a fazer` |
| **Merge** | `manual` |

**Objetivo.** Limite de tentativas no login e na busca por região, e prazo total (DNS incluído)
na consulta ao ViaCEP.

**Referência.** G52 · `docs/arch/seguranca-lgpd.md` §16.6, `docs/arch/modelagem-dados.md` §3.8.7 · `docs/status.md` §12 A18.

**Pronto quando.**
- testes: passar do limite → 429, abaixo dele passa (controle); o ViaCEP corta no prazo total
  com mensagem, não 500; na tela, um 400 do ViaCEP não dispara o alarme; um 404 conta como fora
  do ar (observações do revisor na T-055).
- tela: a mensagem de limite na conta e na busca. *(19/11 — pendência 12, resolvida)* na busca
  por CEP, uma linha: *"Muitas tentativas. Tente de novo em {minutos} min."* (`busca.html` 17,
  `busca-tablet-desktop.html` B5); **os botões das cidades continuam funcionando** — o limite é
  só da busca por CEP (teste: depois do 429 no CEP, a busca por cidade responde 200).

**Para se.** Dependência nova (item 3) · `settings.py` (item 4) · houver pendência aberta para esta tela em *"Pendências para o designer"* (`docs/telas.md`).

### T-066 · fila sem supervisão: PAT só das sessões + `main` só por PR mergeado

> *19/11/2026:* nasceu da revisão de segurança da T-061 — os riscos aceitos até o piloto.
> Fica antes do fechamento da E7 e do teste (T-043).

| | |
|---|---|
| **Etapa** | infra |
| **Modelo / esforço** | `opus` · `high` |
| **Revisores** | `revisor-de-seguranca` |
| **Tipo** | `código` |
| **Status** | `a fazer` |
| **Merge** | `manual` |

**Objetivo.** Tirar das sessões do `rodar-fila.sh` o poder de escrever nas issues e de mexer
na `main` por fora do PR, que hoje só o `deny` segura, e o `deny` é contornável pelo terminal
(`bash -c`, `curl` com o token do `gh`):

1. **Fine-grained PAT só para as sessões**, sem permissão de issues. O script continua lendo e
   escrevendo issues com a conta da Thábata, por fora das sessões. O token entra como variável
   de ambiente da sessão, nunca em arquivo.
2. **A `main` só tem commit de PR mergeado.** Proteção de branch no servidor exige GitHub Pro.
   A alternativa gratuita: antes de rodar, o `rodar-fila.sh` confere que todo commit da `main`
   desde a última conferência veio de PR mergeado. Se não veio, para e avisa.

> *20/11/2026: registrado, só documentado (da rodada da issue #30). Entra no plano da T-066:*
>
> 3. **O `rodar-fila` trabalha numa pasta separada** (`git worktree`), para não disputar a
>    cópia de trabalho com a sessão interativa. Hoje as duas usam o mesmo clone. A trava
>    (`.git/rodar-fila.lock`) impede duas rodadas, mas não impede uma sessão interativa.
> 4. **Trava nos testes que fazem push:** garantir que o `origin` dos testes é sempre local
>    (um repositório bare no `tmp_path`), nunca o GitHub. Um teste que errasse a pasta faria
>    push na conta real.
> 5. ~~**Melhoria futura:** tarefa só de documento roda só os testes ligados ao que mudou, e a
>    suíte completa fica para o CI. Hoje a sessão roda a suíte inteira até para uma linha de
>    `.md`.~~ ✅ *Feito em 20/11/2026 fora da T-066:* `scripts/testes-da-mudanca.sh`
>    (`orquestracao-e-modelos.md` §10.1.1).
> 6. **O stream completo da sessão (`.git/rodar-fila/{início}-sessao-N.jsonl`) pode guardar
>    segredo.** Ele tem a saída de todo comando que a sessão rodou. Um token ou uma linha do
>    `.env` impressa por engano fica gravada ali, porque o `deny` do `.env` é lombada, não
>    muro (`orquestracao-e-modelos.md` §4.3). Antes do stream-json, o `sessao-N.json` só
>    tinha a resposta final. O arquivo é `0600`, fica fora do Git e **nunca é apagado**.
>    Decidir prazo de retenção (apagar depois de N dias ou N rodadas) e se vale mascarar
>    padrões de segredo antes de gravar.

> *20/11/2026: registrado, só documentado (da revisão de segurança do PR de modelo por
> tarefa e testes da mudança). Riscos **anteriores** àquele PR, que ele não piora — o portão
> do merge segura erro da sessão, não uma sessão que tente contorná-lo:*
>
> 7. **`Bash(pytest *)` já é execução livre de código.** O pytest importa `conftest.py`,
>    `tests/*.py` e o `pyproject.toml`, todos editáveis sem pergunta: um `conftest.py`
>    alterado pode rodar `gh pr merge` ou `git push` com o `gh` da Thábata, por fora do
>    portão. O mesmo vale para `python3 manage.py check*`, `npm run build` e
>    `scripts/testes-da-mudanca.sh`. Fechar exige sandbox de Bash ou tirar essas regras do
>    `allow` — e, se um dia fechar, o `scripts/testes-da-mudanca.sh` vai junto.
> 8. ✅ *Feito em 21/11/2026 (nota abaixo).* **`git switch` para uma branch antiga troca a
>    versão do portão que roda.** O hook é o
>    `.claude/hooks/portao-merge.py` da árvore de trabalho no momento do merge; `git switch
>    <branch antiga>` (liberado) põe ali uma versão sem as travas novas, e a tool do MCP faz o
>    merge sem depender da branch local. **Ideia:** o portão roda sempre a versão da `main` de
>    si mesmo — `git show origin/main:.claude/hooks/portao-merge.py` —, não a cópia da pasta.
> 9. **O portão e o pre-commit rodam o que está na árvore** (`scripts/so_documento.py`,
>    `scripts/fila.py`, `.githooks/pre-commit`), editável sem pergunta; e `git commit
>    --no-verify` não está no `deny`. Segura hoje porque `scripts/` e `.githooks/` estão na
>    lista de parada e o CI roda a suíte inteira sem usar o critério.
> 10. ~~**PR que altera `Tipo`, `Revisores` ou `Merge` de tarefas no `docs/fila.md` nunca recebe
>     merge automático.** Hoje o portão só compara o `Merge`: um PR só de documento pode trocar
>     o `Tipo` ou tirar um revisor de outra tarefa e mudar o modelo e a trava da rodada
>     seguinte.~~ ✅ *Feito em 21/11/2026 fora da T-066:* o portão compara `Tipo`, `Revisores`
>     e `Merge` de toda tarefa com a fila da `main` (`tests/test_portao_merge.py`).
>
> *21/11/2026:* ✅ **item 8 feito fora da T-066** — o comando do portão no `settings.json`
> executa `git show origin/main:.claude/hooks/portao-merge.py` (com `python3 -I`, sob
> `timeout 30`; `git show` que falha, ou saída sem a decisão em JSON, bloqueia).
>
> *21/11/2026, decisão da Thábata:* ✅ **resolvido o ponto da `origin/main` ser ref local** —
> antes de ler, o comando faz `git fetch origin +refs/heads/main:refs/remotes/origin/main`
> (forçado: desfaz uma ref apontada para um portão afrouxado, e traz o portão recém-mergeado
> sem esperar o próximo `fetch`); `fetch` que falha bloqueia; e `git update-ref` entrou no
> `deny`. Resta, registrado: o próprio comando mora no `.claude/settings.json` da árvore de
> trabalho. *(O `fetch origin` foi trocado pela URL fixa — nota abaixo.)*
>
> *21/11/2026:* URL do origin — o hook baixa a main por URL fixa (`git fetch
> https://github.com/thabata-orbeteli/pet_hub.git main`; `git show FETCH_HEAD:…`), sem confiar
> no remote configurado. Fecha o risco de `git remote set-url`. *(O `fetch` vai para um
> repositório descartável, então também não lê a `origin/main` nem a configuração do clone.)*

**Referência.** `claude/orquestracao-e-modelos.md` §4.3 (riscos aceitos até o piloto), §10.4.2,
§10.5 · G50 · T-061.

**Pronto quando.**
- testes: a sessão com o PAT dela não consegue abrir nem comentar issue, e o script consegue
  (controle); commit na `main` sem PR mergeado faz o `rodar-fila.sh` parar com o commit no
  aviso, e a `main` só com merges de PR roda (controle).
- `ambiente-desenvolvimento.md` com o passo a passo do PAT (escopo, prazo, `echo ${#VAR}`).
- tela: não tem — infra.

**Para se.** Mexe em `.claude/` (§10.4 item 4) — mostra o diff antes · exigir plano pago do
GitHub · dependência nova.

### T-051 · fechar a E7

| | |
|---|---|
| **Etapa** | E7 |
| **Modelo / esforço** | `opusplan` · `low` |
| **Revisores** | os do projeto aplicáveis à etapa — no mínimo `revisor-de-seguranca` |
| **Tipo** | `código` |
| **Status** | `a fazer` |
| **Merge** | `manual` |

**Objetivo.** Os quatro passos da **T-047**: tela (`docs/arch/telas.md` §17.4); revisão local do recorte da última tag
`etapa/*` até a `main`; perguntar se quer o `/code-review ultra` (opcional); sem bloqueante, tag
`etapa/E7-fechada` e `feito`.

**Referência.** `docs/arch/telas.md` §17.4 · processo.

**Pronto quando.** Revisão sem achado bloqueante; tag criada e no GitHub. Tela: não tem —
processo.

**Para se.** Houver achado bloqueante.

**— Teste —**

### T-043 · preparar o teste do Studio

| | |
|---|---|
| **Etapa** | teste |
| **Modelo / esforço** | `opusplan` · `medium` |
| **Revisores** | *nenhum (§3.1.1)* |
| **Tipo** | `código` |
| **Status** | `a fazer` |
| **Merge** | `auto` |

**Objetivo.** Seed definitivo no ambiente de demonstração, logins por aparelho e roteiro de teste
por perfil.

**Referência.** `docs/arch/hospedagem.md` §13.4 (15/11) · T-004 · T-005 · `claude/testar-telas.md`.

**Pronto quando.**
- testes: o seed do ambiente de demonstração roda limpo.
- tela: cada perfil percorre o roteiro no aparelho dele, no ambiente de demonstração.

**O Studio entra pelo autocadastro, sem conversa prévia** *(26/11/2026)*: o dono se cadastra e
lança catálogo e custos sozinho; o roteiro de teste observa **G5**, **G25** e **K7** no que ele
lançar (`docs/status.md` §11.1, item 1).

**Ligar no início do teste — decidir na hora, nada pago antes** *(25/11/2026)*:
- **worker do teste** (G83): o computador da Thábata rodando o worker apontado para o banco da
  demonstração, nos horários do teste (grátis), **ou** Render pago;
- **o Render Free dorme** (~50 s na primeira visita): monitor de uptime grátis × limite de horas
  de processamento do Neon Free — conferir o limite atual; a agenda do dia atualiza a cada 60 s;
- **e-mail a terceiros** (G82, T-080): sem domínio (aviso por WhatsApp e troca de senha pelo
  back-office) · SMTP de um Gmail com senha de app · subdomínio de `studiopetmovel.com.br`
  verificado no Resend — nenhuma tem custo;
- **G76** — o seed com o ViaCEP;
- ⚠️ **ordem do banco:** o seed (tutores e Pet Shop fixo fictícios) roda **antes** de o Studio se
  cadastrar sozinho; **depois disso o seed não roda mais naquele banco**;
- **o plano de teste** — documento que a Thábata vai trazer; a referência entra aqui quando ele
  chegar.

**Para se.** —

**— Antes do oficial —**

### T-042 · exclusão de conta + teste de isolamento entre empresas + G39(b)

> *19/11/2026:* saiu da E7 e foi para depois da T-043 — a exclusão de conta é *antes do
> oficial* (`architecture.md` §6, linha de 19/11). Ganhou a regra *"só exclui conta sem reserva
> futura ativa"*.

| | |
|---|---|
| **Etapa** | antes do oficial *(era E7 até 19/11)* |
| **Modelo / esforço** | `opus` · `high` |
| **Revisores** | `revisor-de-seguranca` · `revisor-de-testes` |
| **Tipo** | `código` |
| **Status** | `a fazer` |
| **Merge** | `manual` |

**Objetivo.** Excluir conta anonimiza — **só exclui conta sem reserva futura ativa**; todo modelo
com dono tem teste entre empresas; G39(b) (`validar_numero` vai para o `Model.clean()`).

**Referência.** `docs/arch/seguranca-lgpd.md` §16.4, §16.1, `architecture.md` §4.1.1, §6 (19/11) · G39.

**Pronto quando.**
- testes: excluir anonimiza e mantém reservas e eventos; conta com reserva futura ativa não é
  excluída, e sem ela é (controle); teste parametrizado por modelo com dono (a empresa A não lê
  a B) que falha se surgir modelo novo sem caso; G39(b) com as duas portas.
- testes *(16/11)*: `Agendamento.observacao_atendimento` anonimizado, e o campo na lista do
  `docs/arch/seguranca-lgpd.md` §16.4 (A13).
- *22/11/2026* — o fluxo completo do `docs/arch/seguranca-lgpd.md` §16.4.1: senha para confirmar
  e saída da conta na hora; e-mail *"Sua conta foi excluída"*; **aguardando Pix conta como
  reserva futura ativa**, e a recusa lista as saídas; **o tutor bloqueado pode excluir**.
  - testes: excluir exige a senha; aguardando Pix impede a exclusão; o e-mail sai antes da
    anonimização.
- tela: `conta-tutor.html` (22–28) e `conta-tutor-tablet-desktop.html` (K20, K21) — pendência
  **17** *(resolvida em 21/11)*.

**Para se.** Houver pendência aberta para esta tela em *"Pendências para o designer"* (`docs/telas.md`) — **17** · e-mail em produção ainda não feito: depois da T-080.

### T-081 · IDs sequenciais que sobram no HTML → uuid público

| | |
|---|---|
| **Etapa** | antes do oficial |
| **Modelo / esforço** | `opus` · `high` |
| **Revisores** | `revisor-de-seguranca` |
| **Tipo** | `código` |
| **Status** | `a fazer` |
| **Merge** | `manual` |

**Objetivo.** A parada do Pet Móvel (`templates/carrinho/horario.html`: `data-parada` e
`name="parada"`), o pet e o endereço do tutor (rotas `carrinho/pets/<pet_pk>/…`, `?pet=`,
`?endereco=` e os campos dos formulários) passam a usar o `uuid` público (`ModeloBase.uuid`, já
existe), como o `Fornecedor` desde a T-052. O dono já é conferido (`docs/arch/seguranca-lgpd.md`
§16.1): o risco é a sequência revelar o tamanho da plataforma — mesmo princípio da T-052.

**Referência.** `architecture.md` §4.2 · T-052 e o PR #67 (revisão de segurança, *"Fora do
recorte"*).

**Pronto quando.**
- testes: o HTML do horário, do carrinho e da busca do tutor não traz a PK da parada, do pet nem
  do endereço; a rota e o formulário com a PK dão 404 e com o `uuid` funcionam (controle); parada,
  pet e endereço alheios seguem 404 pelo `uuid`, em cada porta; carrinho e escolha guardados na
  sessão continuam válidos.
- tela: nenhuma visível — os links e os campos dos formulários mudam.

**Para se.** —
