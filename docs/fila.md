# Fila de tarefas

> Fonte das tarefas do **regime Max** (`claude/orquestracao-e-modelos.md` §10).

**A sessão não inventa o que fazer: pega a próxima tarefa `a fazer`.** As tarefas vêm da seção
*"Lacunas para a fila"* do `docs/status.md`, **depois que a Thábata ordena**. Prioridade de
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

**Ordem de execução**: a ordem física da fila, com uma exceção na Base —
**T-001 → T-046 → T-044 → T-054 → T-002…** (as feitas são puladas); a **T-059** fica
no fim da Base, antes da T-055. As tarefas *"fechar …"*
(T-047 a T-051) ficam no ponto em que a etapa delas termina. **T-055 e
T-058** ficam logo depois da T-006 e antes da T-007, nessa ordem; **T-056** fica logo depois da
T-053; **T-082** fica logo depois da T-012, e a **T-057** logo depois dela; **T-037** [D5] fica
logo antes da T-047. Cada uma já está nessa posição física na fila — é ela que o hook de
abertura lê.

**T-061 primeiro** (no fim da Base, a primeira `a fazer` da ordem
física); depois **T-060 → T-007 → …** na ordem física, com **T-062** logo antes da T-011,
**T-063** logo depois da T-033, **T-064 e T-065** logo depois da T-020, nessa ordem, e **T-042**
depois da T-043, na seção *"— Antes do oficial —"*. Também já estão nessas posições físicas.
*(A T-066 saiu da fila em 13/12/2026 — G135.)* **T-067** fica **logo depois da T-021**, antes da T-022: precisa do worker, e a varredura da T-022
lê o `EXPIRADO` que ela grava. **T-089** *(11/12/2026)* fica **logo depois da T-032**, antes da T-033:
a T-033 responde à consulta que a T-089 produz.

**T-068** *(sobra do recorte do `architecture.md`)* fica no
fim da Base, logo antes de *"— Fixo —"*: as sessões seguintes leem os documentos que ela
corrige. **T-070 a T-079** ficam na seção
*"— Cadastro do fornecedor, back-office e páginas legais —"*, logo antes do *"— Endurecimento
—"* — antes do fechamento da E7 (T-051) e do piloto (T-043) —, na ordem **T-070 → T-071 → T-072 → T-073 → T-074 → T-076 → T-075 → T-077 → T-078 →
T-079**. A T-042 depende da T-080 (e-mail). **A T-093** *(14/12/2026)* fica na mesma seção,
**logo depois da T-073**: a página do fechamento usa a linha do *"Devolver pelo Pix"* com o
valor que a T-073 constrói. **A T-094** *(14/12/2026)* fica na mesma seção, **logo depois da
T-090**, porque as duas mexem na fila do dia.
**A T-080 fica logo antes da T-014**, na E3.5,
e a T-014 depende dela — a recuperação de senha manda e-mail.

**A T-069 fica logo depois da T-057, antes da T-013.** A T-013 mostra
a razão social no checkout (*"Confira se o recebedor é {razão social}"*), e a razão social nasce
na T-069; além disso, cada tarefa que roda antes dela espalha mais leitura de `Fornecedor.ativo`,
que a T-069 substitui pelo status. **A T-085 fica logo depois da T-069** e só faz merge depois
do deploy dela (expand/contract). **A T-070 continua depois da T-069 e da T-080**, na seção
*"— Cadastro do fornecedor, back-office e páginas legais —"*. A T-069 já está nessa posição
física.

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

> ⚠️ **Até o piloto** *(09/12/2026, Thábata)*: o ambiente só tem dados fictícios, e a revisão
> humana passa a ser a do **fechamento de cada etapa** (T-047, T-049, T-051, com o
> `/code-review` dela). Por isso, até lá:
> - agenda, notificações e segurança **têm merge sem toque** com CI verde e revisor sem achado
>   bloqueante — o Merge dessas tarefas foi para `auto`, e elas continuam rodando em **Opus**;
> - continuam manuais: **migration**, dependência, infra e regras do agente (pelo caminho do
>   PR), **dinheiro** (`revisor-financeiro`, e o caminho de `financeiro/`, `catalogo/` preço e
>   tabela, `nucleo/parametros`), os **fechamentos** (T-047 a T-051) e a T-078;
> - a chave é `PRE_PILOTO` no `.claude/hooks/portao-merge.py` e no `scripts/rodar_fila.py`.
>   **Volta a `False` antes do teste com o Studio (T-043)** — aí valem as regras abaixo.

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
- **Tarefas *"fechar …"* (T-047 a T-051) são sempre `manual`: o PR do fechamento leva os achados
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
  nunca tem merge sem toque** — o portão compara os quatro com a fila da `main` *(T-066
  regra 10)*.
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

**— Telas finais —**

### T-095 · as respostas do tutor que cancelam o que não devem ou dão 500 (A101, A102, A104)

| | |
|---|---|
| **Etapa** | E4 |
| **Modelo / esforço** | `opus` · `high` |
| **Revisores** | `revisor-de-agenda` · `revisor-financeiro` |
| **Tipo** | `código` |
| **Status** | `a fazer` |
| **Merge** | `manual` |

**Objetivo.** Corrigir os três achados que bloqueiam a tag `etapa/E4-fechada`:
- o *"Cancelar com estorno integral"* do pedido de remarcação, que cancela pet que já está com o
  pet shop (A101);
- o valor da contestação, que o tutor lê diferente do cartão do dono (A102);
- o `PetJaAgendado` sem tratamento nas três remarcações (A104).

> *(19/12/2026, fechamento da E4: `docs/status.md` §15, A101, A102 e A104. Decisão da
> Thábata: **bloqueia a tag `etapa/E4-fechada`**.)* O A101 foi achado pelas duas metades do
> `revisor-de-agenda`. O A102 só aparece com a T-034, a T-032 e o cartão da T-073 juntos.

**Referência.** `docs/status.md` §15 · `cancelamentos.md` §3, §4.4 e §5.5 ·
`docs/arch/concorrencia-agenda.md` §10.6 · `docs/arch/telas.md` §17.11.11 e §17.11.16 ·
`architecture.md` §4.18 e §4.23 · G125 (b) e A93 (quem tira o pet da viagem).

**Pronto quando.**
- **A101.** O *"Cancelar com estorno integral"* do pedido só cancela o pet que o cancelamento do
  tutor cancelaria (`cancelamento.cancelavel`). Ficam fora:
  - o pet com *"Chegou"*;
  - o pet `EM_ANDAMENTO`;
  - o pet numa viagem do taxi dog.

  Testes, com o teste vermelho antes de cada um:
  - o pet `EM_ANDAMENTO` na mesma reserva não dá 500;
  - o pet que sai da reserva sai da viagem montada (`taxi_dog.tirar_das_viagens`), como no
    falecimento;
  - se não sobra pet a cancelar, a tela diz por quê.
- **A102.** A tela *"Contestar o não comparecimento"* mostra o mesmo total, o mesmo retido e o
  mesmo devolvido do cartão *"Devolver pelo Pix"*, com o taxi dog quando é essa declaração que
  o leva. As duas telas leem uma conta só. O prazo do texto vem de onde o cartão lê.

  Testes:
  - banho de R$ 80,00 e taxi dog de R$ 20,00, nas duas telas, antes e depois da contestação
    aceita;
  - a invariante do cartão nos ramos que hoje estão sem teste: *"remarcou com taxi dog"*
    (serviços a 0%, taxi dog a 100%), falecimento, recusa por atraso, pedido de remarcação, e
    *"cancelar parte dos pets e depois Fechar o dia"* (soma ≤ Pix, taxi dog numa linha só).
- **A104.** O `PetJaAgendado` vira a mensagem na tela, e não 500, nas três portas: o
  *"Remarcar"* do tutor, o *"Remarcar"* da consulta e o pedido. Cada porta tem o seu teste. O
  plano não oferece o horário em que o pet já tem outro agendamento (§4.18).
- tela: as três telas nos três tamanhos, conferidas como diz `claude/testar-telas.md`.

**Para se.** A regra do pedido para a reserva em que só parte dos pets pode ser cancelada não está
nos documentos (dinheiro, lista de parada) · migration: merge manual.

### T-049 · fechar a E4

| | |
|---|---|
| **Etapa** | E4 |
| **Modelo / esforço** | `opusplan` · `low` |
| **Revisores** | os do projeto aplicáveis à etapa — obrigatório `revisor-de-agenda` (`claude/orquestracao-e-modelos.md` §10.6) |
| **Tipo** | `código` |
| **Status** | `a fazer` |
| **Merge** | `manual` |

**Objetivo.** Os quatro passos da **T-047**: tela (`docs/arch/telas.md` §17.4); revisão local do recorte da última tag
`etapa/*` até a `main`; `/code-review` local com esforço **alto**, rodado pela Thábata
(obrigatório); sem bloqueante, tag `etapa/E4-fechada` e arquivar a tarefa.

> *(11/12/2026, T-048 — decisão da Thábata.)* **O recorte da E4 começa em `etapa/E6-fechada`
> (`b72eecf`), não em `etapa/E3.5-fechada`.** A E6 fechou primeiro e revisou o recorte inteiro
> desde a última tag, com o que já tinha entrado da E4 — T-018, T-019, T-023, T-025 e T-029 —,
> pelo `revisor-de-agenda` e pelo `/code-review` alto (`docs/status.md` §14). Cada commit é
> revisado em um fechamento só. O código delas fica fora do recorte, mas é contexto: o que as
> tarefas seguintes da E4 mudarem nele entra.

> *(14/12/2026)* **Item 3 feito, antes do item 2:** o `/code-review` alto da Thábata, sobre
> `etapa/E6-fechada`..`d3b8ab7`, trouxe sete achados (A92–A98, `docs/status.md` §15),
> corrigidos no primeiro PR da T-049, com três decisões dela (A94, A97, A98); o que sobrou é
> o G147. Faltam a tela, a revisão local com os revisores e a tag.

> *(19/12/2026)* **Itens 1 e 2 feitos** (`docs/status.md` §15, A99–A126). Oito revisores revisaram
> o recorte `etapa/E6-fechada`..`d3b8ab7`.
> - **Três bloqueantes (A101, A102, A104), decididos pela Thábata,** viram a **T-095**, e esta
>   tarefa espera por ela.
> - As três saídas do taxi dog que faltam nos mocks (A99, A100, X7) viram a **T-096**. A regra do
>   Pix a devolver na exclusão de conta (A103) vira a **T-097**. Nenhuma das duas segura a tag.
> - O resto está no G149, no G150 e no G151.
>
> **Falta o item 4:** com a T-095 na `main`, criar a tag anotada `etapa/E4-fechada` em `d3b8ab7`,
> o commit revisado, e arquivar.

**Referência.** `docs/arch/telas.md` §17.4 · processo.

**Pronto quando.** Revisão sem achado bloqueante; tag criada e no GitHub. Tela: não tem —
processo.

**Para se.** depois da T-018 e da T-019 e da T-023 e da T-024 e da T-025 e da T-026 e da T-027 e da T-028 e da T-029 e da T-030 e da T-031 e da T-032 e da T-089 e da T-033 e da T-063 e da T-034 e da T-035 e da T-036 e da T-095 · houver achado bloqueante. *(09/12/2026: a etapa só fecha com as tarefas dela terminadas — sem isto a fila rodava o fechamento antes)*

**— Busca completa —**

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
`etapa/*` até a `main`; `/code-review` local, rodado pela Thábata (obrigatório); sem
bloqueante, tag `etapa/busca-completa-fechada` e arquivar a tarefa.

**Referência.** `docs/arch/telas.md` §17.4 · processo.

**Pronto quando.** Revisão sem achado bloqueante; tag criada e no GitHub. Tela: não tem —
processo.

**Para se.** depois da T-038 e da T-039 · houver achado bloqueante. *(09/12/2026: a etapa só fecha com as tarefas dela terminadas — sem isto a fila rodava o fechamento antes)*

**— Endurecimento —**

### T-040 · HSTS de 1 ano (G36)

> **A parte do Sentry (G51) está feita** — `max_request_body_size="never"`,
> `include_local_variables=False` e `before_breadcrumb` sem o ViaCEP, com os testes em
> `tests/test_settings.py` (seção "O CEP não chega ao Sentry"). A tarefa fica só com o HSTS.

| | |
|---|---|
| **Etapa** | E7 |
| **Modelo / esforço** | `opusplan` · `medium` |
| **Revisores** | `revisor-de-seguranca` |
| **Tipo** | `código` |
| **Status** | `a fazer` |
| **Merge** | `auto` *(09/12/2026: até o piloto — o portão segura migration e dinheiro)* |

**Objetivo.** Subir o HSTS para 1 ano, depois de ~2 semanas de HTTPS saudável em produção.

**Referência.** G36 · A22 (`docs/status.md` §12) · `docs/arch/hospedagem.md` §13.10, `docs/arch/seguranca-lgpd.md` §16.6.

**Pronto quando.**
- testes: `SECURE_HSTS_SECONDS = 31536000` com `DEBUG=False`; `includeSubDomains`/`preload`
  avaliados e a decisão registrada no G36.
- testes: teste que falha se `traces_sample_rate` for ligado sem um
  `before_send_transaction` que tire o path do ViaCEP (A20).
- testes: os cabeçalhos `Cf-Connecting-Ip`, `True-Client-Ip` e `X-Forwarded-For` não
  chegam ao Sentry (A22), com teste que trave isso.
- testes: *(11/12/2026, fechamento da E3.5 — `docs/status.md` §13, A54)* o `DETAIL` do
  Postgres não chega ao Sentry pelos `logentry.params` nem por breadcrumb de logging: o
  `before_send` limpa também os `params`, e o `before_breadcrumb` corta o `DETAIL` sem deixar
  de descartar o ViaCEP. Teste com `logger.exception("… %s", erro)` de um `IntegrityError` e
  com o mesmo log em WARNING antes de um evento.
- *(10/12/2026, fechamento da E3.5 — `docs/status.md` §13, A52)* conferir no Render que o
  `DJANGO_ALLOWED_HOSTS` não tem curinga: o link de recuperação de senha (T-014) é montado com
  `build_absolute_uri`, que vem do cabeçalho `Host`, e um curinga deixaria o link sair
  apontando para outro domínio. O valor não está no repositório.
- tela: nenhuma.

**Para se.** Nenhuma além da lista de parada.

### T-097 · a conta com Pix a devolver não é excluída (A103, G139 (c))

| | |
|---|---|
| **Etapa** | E7 |
| **Modelo / esforço** | `opus` · `high` |
| **Revisores** | `revisor-de-seguranca` · `revisor-financeiro` |
| **Tipo** | `código` |
| **Status** | `a fazer` |
| **Merge** | `manual` |

**Objetivo.** A exclusão de conta é recusada enquanto houver devolução pendente no cartão
*"Devolver pelo Pix"* para uma reserva do tutor. A regra é decisão da Thábata de 19/12/2026.

> *(19/12/2026, fechamento da E4: `docs/status.md` §15, A103. Não bloqueia a tag da E4.)* O
> G139 (c) tinha a T-042 como gatilho, e a T-042 (#170) passou sem a regra. Depois, a T-073
> levou o cartão a quatro fontes. Sem nome e celular, o dono fica sem contato para devolver.

**Referência.** `docs/arch/seguranca-lgpd.md` §16.4.1 item 3 (a regra) e §16.4 (o inventário) ·
`agendamentos/services/devolucao_pix.py` (as quatro fontes) · `agendamentos/services/exclusao_de_conta.py` ·
G139 (c) · G149 (f).

**Pronto quando.**
- testes, com o teste vermelho antes: uma linha pendente de cada fonte impede a exclusão, sob a
  trava que a exclusão já usa. As fontes são o fechar o dia, o cancelamento, o não
  comparecimento e a contestação aceita.
- testes: a exclusão fica liberada depois do *"Devolvi o Pix"* e depois do fim do prazo da
  devolução. Cada caso tem um controle.
- a recusa lista a devolução pendente na tela *"Excluir conta"*. O texto é provisório, como o do
  atendimento de hoje (G147 (b)), e vai para o designer.
- o inventário do §16.4 ganha uma linha *"fica — sem dado do tutor"* para os registros que o
  recorte da E4 passou a gravar: `BuscaNaoRealizada` (`provas`), `FechamentoAgenda`
  (`motivo_texto`), `ReservaFechada`, `PedidoRemarcacao` (`mudanca`) e o `dados.motivo_texto`
  do cancelamento pelo fornecedor (revisão de segurança da E4).
- tela: *"Excluir conta"* com a devolução pendente, nos três tamanhos.

**Para se.** A contestação ainda aberta, que pode virar devolução, impede ou não? Se os
documentos não decidirem, para e pergunta (dinheiro, lista de parada).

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
`etapa/*` até a `main`; `/code-review` local, rodado pela Thábata (obrigatório); sem
bloqueante, tag `etapa/E7-fechada` e arquivar a tarefa.

**Referência.** `docs/arch/telas.md` §17.4 · processo.

**Pronto quando.** Revisão sem achado bloqueante; tag criada e no GitHub. Tela: não tem —
processo.

**Para se.** depois da T-040 e da T-041 e da T-070 e da T-071 e da T-072 e da T-073 e da T-074 e da T-075 e da T-076 e da T-077 e da T-078 e da T-079 e da T-097 · houver achado bloqueante. *(09/12/2026: a etapa só fecha com as tarefas dela terminadas — sem isto a fila rodava o fechamento antes)*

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

**Referência.** `docs/arch/hospedagem.md` §13.4 · T-004 · T-005 · `claude/testar-telas.md`.

**Pronto quando.**
- **perfis do teste** *(09/12/2026, Thábata)*: o **Studio Pet Móvel** (o pai da Thábata) se
  cadastra sozinho como Pet Móvel; a **Thábata como tutora**; a **Thábata como dona de um Pet
  Shop fixo fictício** — pet shop, catálogo, profissionais, horários e clientes **gerados pelo
  seed**; e a **Thábata como admin e dona do app** (back-office e painel da equipe). Um login
  por perfil, cada um no aparelho em que vai testar.
- **antes do teste, o pré-piloto desliga** *(09/12/2026)*: `PRE_PILOTO = False` no
  `.claude/hooks/portao-merge.py` e no `scripts/rodar_fila.py` — o merge de agenda,
  notificações e segurança volta a ser manual. Mexe em `.claude/`: para e pede a Thábata.
- testes: o seed do ambiente de demonstração roda limpo.
- *(19/12/2026, fechamento da E4: G151 (d), A123)* o seed passa a chave Pix por
  `normalizar_chave`. Hoje o CNPJ com pontuação aparece como *"Aleatória"*. O seed também dá aos
  Pet Móveis aprovados quem dirige e quem atende, para a equipe da van (T-090) poder ser
  montada no demo.
- tela: cada perfil percorre o roteiro no aparelho dele, no ambiente de demonstração.

**O Studio entra pelo autocadastro, sem conversa prévia**: o dono se cadastra e
lança catálogo e custos sozinho; o roteiro de teste observa **G5**, **G25** e **K7** no que ele
lançar (`docs/status.md` §11.1, item 1).

**Ligar no início do teste — decidir na hora, nada pago antes**:
- **worker do teste** (G83) — *decidido em 13/12/2026, Thábata: **sempre grátis no MVP**, nada
  de Render pago.* O computador da Thábata roda o worker apontado para o banco da
  demonstração, nos horários do teste; *(11/12/2026, fechamento da E6)* sem ele, o Pix vencido prende o horário enquanto a tela diz *"expirada"* — o worker roda
  sempre que o teste estiver aberto, ou a reserva expira na leitura (G83);
- **o Render Free dorme** (~50 s na primeira visita): monitor de uptime grátis × limite de horas
  de processamento do Neon Free — conferir o limite atual; a agenda do dia atualiza a cada 60 s;
- **e-mail a terceiros** (G82, T-080): **decidido em 09/12/2026 — sem domínio.** O e-mail só
  chega à Thábata; aviso de cadastro aprovado, recusado e conta excluída pelo WhatsApp dela, à
  mão; senha esquecida pelo link do back-office (T-072). O roteiro avisa os testadores disso;
- **G76** — o seed com o ViaCEP;
- ⚠️ **ordem do banco:** o seed (tutores e Pet Shop fixo fictícios) roda **antes** de o Studio se
  cadastrar sozinho; **depois disso o seed não roda mais naquele banco**.

*(13/12/2026, Thábata: **não vem um plano de teste dela** — o teste vai achando dúvidas e erros
pelo caminho; o roteiro por perfil desta tarefa é o guia dos cenários.)*

**Para se.** —

### T-096 · taxi dog: "Remarcar sem taxi dog", "Problema nosso" e "Ninguém em casa" (A99, A100, G132)

| | |
|---|---|
| **Etapa** | teste |
| **Modelo / esforço** | `opus` · `high` |
| **Revisores** | `revisor-de-agenda` · `revisor-financeiro` · `revisor-de-notificacoes` |
| **Tipo** | `código` |
| **Status** | `a fazer` |
| **Merge** | `manual` |

**Objetivo.** Construir as três saídas do taxi dog que estão nos mocks validados e que as tarefas
da E4 deixaram de fora:
- *"Remarcar sem taxi dog"* (`tutor-agendamentos.html` I1, I3);
- *"Problema nosso"* (`taxi-dog.html` X6);
- *"Ninguém em casa"* na entrega (`taxi-dog.html` X7).

> *(19/12/2026, fechamento da E4: `docs/status.md` §15, A99 e A100. Decisão da Thábata: tarefa
> nova antes do piloto, que **não segura a tag da E4**.)* Na T-032, a Thábata deu o *"Remarcar
> sem taxi dog"* à T-033 (Dúvida 3) e o *"Problema nosso"* à T-035 (Dúvida 4). As duas
> terminaram sem eles. O X7 tinha o gatilho *"antes do teste com o Pet Shop dos colegas"*
> (G132 (c)).

**Referência.** `cancelamentos.md` §4.4 (item 3) e §5.2 · `notificacoes.md` §5.12 e N12 ·
`docs/arch/telas.md` §17.11.13 · G131 (a) · G132 (a), (b) e (c) · G147 (h) · mocks
`tutor-agendamentos.html` I1–I3 e `taxi-dog.html` X6, X7.

**Pronto quando.**
- *"Remarcar sem taxi dog"* na página da busca não realizada. Ele produz o
  `REMARCOU_SEM_TAXI_DOG` (o estado reservado na T-032), com o dinheiro lido do
  `desfecho_do_taxi_dog`. Testes do estado, do dinheiro e do prazo de resposta.
- *"Problema nosso"* no cartão da busca: o cancelamento pelo fornecedor, com o motivo da lista
  fechada (§5.2) e a mensagem *"Fornecedor cancelou"*. Testes da origem `FORNECEDOR`, da
  devolução no cartão *"Devolver pelo Pix"* e da confiabilidade.
- *"Ninguém em casa"* na entrega: o toque próprio da parada da volta, a nova tentativa no fim da
  rota e o aviso ao pet shop.
  - Condição do G147 (h): o toque **não grava a `saida_real`**, porque a exclusão de conta lê a
    `saida_real` da volta como *"Entregue"*.
- testes: a guarda *"O motorista já está com o pet"* da busca não realizada
  (`busca_nao_realizada.py:210`), com controle. Hoje ela não tem teste (`docs/status.md` §15,
  A126).
- tela: as três saídas nos tamanhos dos mocks. A tela do motorista vai em celular e tablet.

**Para se.** O *"Problema nosso"* de um pet numa reserva com outros pets pedir regra de dinheiro que
os documentos não decidem (dividir o Pix: lista de parada) · migration: merge manual.
