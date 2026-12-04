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
**T-066** fica no fim do *"— Endurecimento —"*,
logo antes da T-051 — antes do piloto (T-043). **T-067** fica **logo depois da T-021**, antes da T-022: precisa do worker, e a varredura da T-022
lê o `EXPIRADO` que ela grava.

**T-068** *(sobra do recorte do `architecture.md`)* fica no
fim da Base, logo antes de *"— Fixo —"*: as sessões seguintes leem os documentos que ela
corrige. **T-070 a T-079** ficam na seção
*"— Cadastro do fornecedor, back-office e páginas legais —"*, logo antes do *"— Endurecimento
—"* — antes do fechamento da E7 (T-051) e do piloto (T-043) —, na ordem **T-070 → T-071 → T-072 → T-073 → T-074 → T-076 → T-075 → T-077 → T-078 →
T-079**. A T-042 depende da T-080 (e-mail).
**A T-080 fica logo antes da T-014**, na E3.5,
e a T-014 depende dela — a recuperação de senha manda e-mail.

**A T-069 fica logo depois da T-057, antes da T-013.** A T-013 mostra
a razão social no checkout (*"Confira se o recebedor é {razão social}"*), e a razão social nasce
na T-069; além disso, cada tarefa que roda antes dela espalha mais leitura de `Fornecedor.ativo`,
que a T-069 substitui pelo status. **A T-070 continua depois da T-069 e da T-080**, na seção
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

**— Região e taxi dog no carrinho —**

### T-062 · endereços do tutor: vários salvos, com apelido

| | |
|---|---|
| **Etapa** | E3.5 |
| **Modelo / esforço** | `opusplan` · `high` |
| **Revisores** | `revisor-de-codigo` · `revisor-de-seguranca` |
| **Tipo** | `código` |
| **Status** | `a fazer` |
| **Merge** | `manual` |

**Objetivo.** No carrinho, *"Endereço do atendimento"* escolhe um endereço salvo ou *"Adicionar endereço"* (`docs/marca-identidade.md`
§7.5) por CEP (ViaCEP), com *"Salvar como: Casa · Trabalho · Outro"*; Minha conta ganha a
lista de endereços (editar, apagar). O endereço só é pedido quando o atendimento precisa (Pet
Móvel ou taxi dog). O modelo já aceita vários endereços por tutor; a reserva continua guardando
o snapshot. **A coordenada do tutor nunca é guardada** (`docs/arch/seguranca-lgpd.md` §16.3).

Minha conta tem *"Adicionar endereço"* (o mesmo formulário do carrinho) e *"Usar
como padrão"* em cada endereço. O primeiro endereço salvo vira o padrão. Apagar o padrão: se
sobra um, ele vira o padrão; se sobram dois ou mais, fica sem padrão, e o carrinho pede para
escolher. Escolher outro endereço no carrinho não muda o padrão (`docs/arch/telas.md` §17.11.8).

**Referência.** `docs/arch/modelagem-dados.md` §3.6.10, `docs/arch/seguranca-lgpd.md` §16.3, `docs/arch/telas.md` §17.11.2, §17.11.8 · `docs/produto.md`,
*"Endereço"*.

**Pronto quando.**
- testes: tutor com 2 endereços escolhe qualquer um; novo endereço por CEP salva com apelido;
  apagar endereço não mexe em reserva passada (snapshot); Pet Shop sem taxi dog não pede
  endereço (controle); o primeiro endereço salvo vira o padrão; os três casos de apagar o padrão
  — era o único (fica sem endereço), sobra um (ele vira o padrão), sobram dois ou mais (fica sem
  padrão e o carrinho pede para escolher); escolher outro endereço no carrinho não muda o padrão.
- *(`docs/telas.md`, pendência 7 e pergunta 11)* número com *"Sem
  número? Use S/N."*; *"Outro"* pede *"Nome do endereço"*; endereço fora da cidade do Pet Móvel ou
  dos bairros do taxi dog vira texto **"Fora da
  área."** + *"Esse lugar não atende {região}."*, fora do grupo de escolha, sem controle
  desativado (`docs/telas.md`, pendência 20, `docs/marca-identidade.md` §7.5; no taxi dog, o
  texto da L21); primeira reserva sem endereço: o
  botão desativado com *"Falta o endereço do atendimento."*; sem padrão, o carrinho não
  pré-seleciona nenhum. **"No máximo um padrão por tutor" já é a constraint
  `endereco_padrao_unico_por_cliente`** (`contas/models.py`, `docs/arch/modelagem-dados.md` §3.8.4): o resto
  é regra de serviço, sem constraint nova — se o plan mode concluir que precisa de outra, é
  lista de parada.
- gravar endereço consulta o ViaCEP pelo servidor
  (`regioes.bairros`). O endpoint que cria endereço precisa de **limite por tutor**: cadastrar
  e apagar em laço sai do IP do servidor, e o ViaCEP bloqueia o IP, levando junto a busca por
  CEP dos anônimos. CEP inválido é recusado com mensagem aqui; o serviço só devolve região
  `None`.
- *(G80)* a região do endereço (ViaCEP) é resolvida **antes** de abrir qualquer
  `transaction.atomic`; teste que prova que a consulta não acontece com a transação aberta.
- *(regra da T-081)* rota, parâmetro e campo de formulário **novos** usam
  `ModeloBase.uuid`, nunca a PK. O que já existe continua com a T-081.
- *(sem bairro reconhecido, `docs/arch/modelagem-dados.md` §3.8.1; revê em parte a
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
- **saída *"Meu bairro não está na lista"*** (`docs/arch/modelagem-dados.md` §3.8.1), no fim da
  lista e no estado sem resultado: o endereço é salvo com a região = a cidade do CEP, sem bairro
  (a regra da T-009). Testes: a opção salva o endereço com a região = a cidade, **sem a marca** e
  **sem linha** em `BairroNaoReconhecido`; com esse endereço, o Pet Móvel que atende a cidade
  inteira atende, o Pet Móvel só com alguns bairros e o taxi dog dizem *"Fora da área."* (no taxi
  dog, *"Eu levo até a loja"* continua).
- tela: *"Endereço do atendimento"* no carrinho e a lista de endereços em Minha conta, com
  *"Adicionar endereço"* e *"Usar como padrão"*, três tamanhos (`carrinho.html` 12–17,
  `carrinho-tablet-desktop.html` C5–C8, `conta-tutor.html` 5–9, K3–K6). Bairro não reconhecido
  (pendência 34): `carrinho.html` 22–24, C13–C14, `conta-tutor.html` 29–30, K22–K23.

**Para se.** Houver pendência aberta para estas telas em *"Pendências para o designer"*
(`docs/telas.md`) — **34**.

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
- (`docs/arch/telas.md` §17.11.2) com taxi dog, **o endereço fora da área do taxi
  dog vira linha de texto**, com o texto da L21, **sem controle tracejado**; *"Eu levo até a
  loja"* continua disponível. Pendência **20**.
- **a área do taxi dog considera só bairros ativos** — a mesma regra da busca
  (T-012). Com a G79, bairro de área de taxi dog não pode ser desativado; o critério fica escrito
  para a sessão não ter de escolher. Fecha a lacuna *"contra qual região o endereço confere"*
  (`docs/arch/modelagem-dados.md` §3.6.10). Teste: endereço num bairro inativo
  da área não conta como coberto.
- **o bairro escolhido pelo tutor conta** (ViaCEP sem bairro curado — fora da lista, vazio ou fora do ar —, T-062): vale como
  bairro do endereço para a área do taxi dog (`docs/arch/modelagem-dados.md` §3.8.1).
- **endereço salvo com *"Meu bairro não está na lista"*** (região = a cidade do CEP, T-062): fica
  fora da área do taxi dog. Teste: o carrinho mostra *"Fora da área."* e *"Eu levo até a loja"*
  continua disponível.

**Para se.** Dinheiro sem regra escrita nos docs — o valor do taxi dog na reserva (item 2) · houver pendência aberta para esta tela em *"Pendências para o designer"* (`docs/telas.md`) — **20**.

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
- **a área do taxi dog considera só bairros ativos** — a mesma regra da busca e da
  T-011. Com a G79, bairro de área de taxi dog não pode ser desativado; o critério fica escrito
  para a sessão não ter de escolher (`docs/arch/modelagem-dados.md` §3.6.10). Teste: bairro
  inativo na área não faz *"busca no seu bairro"*.
- **o bairro escolhido pelo tutor conta** (ViaCEP sem bairro curado — fora da lista, vazio ou fora do ar —, T-062): vale como
  bairro do endereço para *"busca no seu bairro"* / *"Taxi dog fora do seu bairro"*
  (`docs/arch/modelagem-dados.md` §3.8.1).
- **endereço salvo com *"Meu bairro não está na lista"*** (região = a cidade do CEP, T-062): não
  cobre bairro de taxi dog. Teste: não faz *"busca no seu bairro"*; quem oferece aparece com
  *"Taxi dog fora do seu bairro"*.
- tela: `busca.html` e `busca-tablet-desktop.html`.

**Para se.** Função nova na camada de serviço (`docs/arch/telas.md` §17.3) — **autorizada** pela G57 · houver pendência aberta para esta tela em *"Pendências para o designer"* (`docs/telas.md`).

### T-082 · Pet Móvel por bairro na busca e na reserva

| | |
|---|---|
| **Etapa** | E3.5 |
| **Modelo / esforço** | `opus` · `high` |
| **Revisores** | `revisor-de-agenda` · `revisor-de-testes` |
| **Tipo** | `código` |
| **Status** | `a fazer` |
| **Merge** | `manual` |

**Objetivo.** O Pet Móvel declara, por cidade, *"a cidade inteira"* ou *"só alguns bairros"*
(`AtendimentoRegiao` `ATENDIMENTO_MOVEL` com `regiao` `CIDADE` ou `BAIRRO`; o mesmo fornecedor
pode misturar), e a busca e a reserva conferem a cobertura com `regiao_esta_em(região do
endereço, área declarada)`, a regra da T-010 — só bairros ativos contam. A vaga (`ParadaMovel`)
continua por cidade: nada muda no padrão semanal, no gerador nem em Vagas. Busca com endereço:
cobre e aparece, ou não aparece. Visitante só com a cidade: o Pet Móvel que atende só alguns
bairros aparece com *"Atende alguns bairros de {cidade}"*. Reserva fora da área: recusada com
*"Fora da área. Esse lugar não atende {região}."* (o texto da T-037). Na G79, bairro de área de
Pet Móvel conta como "em uso".

**Referência.** `architecture.md` §6 (linha de 26/11), G79 · `docs/arch/modelagem-dados.md`
§3.8.2, §3.8.3 · `docs/telas.md`, pendência 35.

**Pronto quando.**
- testes: endereço em bairro declarado aparece na busca e reserva; endereço em outro bairro da
  mesma cidade não aparece e a reserva é recusada com *"Fora da área. Esse lugar não atende
  {região}."*; Pet Móvel que declarou a cidade inteira segue igual (controle); endereço só com a
  cidade (*"Meu bairro não está na lista"*) só é atendido por quem declarou a cidade inteira;
  visitante só com a cidade vê *"Atende alguns bairros de {cidade}"*; bairro inativo na área não
  conta; G79 — bairro de área de Pet Móvel conta como "em uso".
- tela: `busca.html` e `busca-tablet-desktop.html` — a linha *"Atende alguns bairros de
  {cidade}"* no cartão do Pet Móvel.

**Para se.** depois da T-012 · houver pendência aberta para esta tela em *"Pendências para o
designer"* (`docs/telas.md`) — **35**, item (b).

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

**Para se.** Nenhuma além da lista de parada.

### T-069 · status do fornecedor, campos da empresa e histórico administrativo

> Fica **logo depois da T-057, antes da T-013** (*"Como usar"*): a T-013 mostra a
> razão social, que nasce aqui, e cada tarefa antes desta espalha mais leitura de
> `Fornecedor.ativo`. A T-070 continua depois desta e da T-080.

> **O status
> substitui `Fornecedor.ativo`** — os dois não convivem —, com a regra da migration decidida, e
> fica registrado onde mora cada campo (`docs/arch/modelagem-dados.md` §3.9.1, `docs/arch/telas.md`
> §17.11.19 item 5a).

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
`APROVADO` + catálogo + vaga. **O status substitui `Fornecedor.ativo`**.

**Onde mora cada coisa**: **status de aprovação no `Fornecedor`**; **CNPJ, razão social
e chave Pix na `Empresa`** (o titular da chave é o CNPJ); **endereço e coordenada no
`Fornecedor`**. **Cada mudança pendente fica junto do campo que ela muda** — CNPJ novo e chave
nova na `Empresa`, endereço novo no `Fornecedor`.

**Referência.** `docs/arch/telas.md` §17.11.19 A, C, D (item 5a) · `docs/arch/modelagem-dados.md`
§3.9.1 · `docs/arch/seguranca-lgpd.md` §16.1.

**Pronto quando.**
- migration: status, CNPJ, razão social, mudanças pendentes, histórico.
- migration: **`Fornecedor.ativo` sai**, substituído pelo status. Dados:
  `ativo=True` → `APROVADO`, `ativo=False` → `PAUSADO`. **Todo código que lê `ativo` passa a ler
  o status** — hoje: `agendamentos/views.py:208` (`_fornecedor_ativo`, usado em seis views),
  `agendamentos/services/busca.py:206`, `agendamentos/services/horarios_fixo.py:103`,
  `agendamentos/services/reserva.py:262`, o Admin (`fornecedores/admin.py:58`, `:145`, `:146`) e
  o seed. *(`Profissional.ativo`, `fornecedores/models.py:168`, não muda.)*
- testes:
  - **nenhuma consulta de busca ou de reserva usa mais `ativo`**;
  - a migration de dados leva `ativo=True` a `APROVADO` e `ativo=False` a `PAUSADO`.
- testes:
  - fornecedor não `APROVADO` nunca aparece na busca nem recebe reserva;
  - `APROVADO` sem catálogo ou sem vaga não aparece;
  - pausar não altera reserva existente;
  - CNPJ com dígito inválido é recusado;
  - **CNPJ repetido → recusa**, no cadastro e na troca de CNPJ, com *"Este CNPJ já está
    cadastrado na {BRAND.name}. Se a empresa já tem conta, fale com a equipe."* — e um CNPJ
    novo passa (controle); `Empresa.cnpj` continua único;
  - o histórico não pode ser editado nem apagado pela aplicação.
- tela: não tem — modelo e serviço; as telas são da T-070 e da T-072.

**Para se.** Nenhuma além da lista de parada. A unicidade do CNPJ não é motivo de parada —
`Empresa.cnpj` fica como está.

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

> `revisor-financeiro` · `revisor-de-seguranca`: financeiro (chave Pix e
> seletor de pagamento) e segurança (a chave Pix é só da `Empresa` daquele fornecedor).

**Objetivo.** `POST` que chama `criar_reserva`; seletor de pagamento (Pix ativo; cartão, Apple
Pay e Google Pay desabilitados, *"Em breve"*); chave Pix do fornecedor nos dados de recebimento
da `Empresa`; tela *"Reserva criada"* com *"Aguardando confirmação do Pix"* / *"Confirmado"*;
*"Esse horário acabou de ser ocupado"*; `[Só o Thor]`.

**Referência.** `docs/status.md` L3 · `docs/arch/modelagem-dados.md` §3.6.5 e §3.9.1, `architecture.md` §6
(15/11), `docs/arch/concorrencia-agenda.md` §10.5, `docs/arch/telas.md` §17.11.2 · `docs/telas.md`, *Pendências para o designer* 1–3 e **33**
· `marca-identidade.md` §6.2 (*"Confira se o recebedor é {razão social}"*) · T-069 (razão
social).

**Pronto quando.**
- testes: o `POST` cria a reserva em `AGUARDANDO_PAGAMENTO`; corrida perdida devolve a grade
  recarregada com a mensagem, nunca 500; dois pets são tudo ou nada, com a oferta `[14h só o
  Thor]`; cartão e carteiras não submetem; a chave Pix é só da `Empresa` daquele fornecedor.
- testes: o preview compõe na data da parada — pet que vira IDOSO entre hoje e o dia
  não muda o tempo entre a grade e o checkout (A7).
- testes: corrida em HTTP — duas sessões na mesma parada de 1 vaga, a segunda recebe
  *"Esse horário acabou de ser ocupado"* (A17).
- campo de telefone de contato no `Fornecedor`, preenchido pelo seed para todo
  fornecedor, mostrado no botão de contato do estado cancelado (`docs/arch/modelagem-dados.md` §3.9.1).
  Coluna nova: não para a fila.
- *(`docs/telas.md`, pergunta 12)* a *"Reserva criada"* mostra **"Pague até as
  {hora}"** (criação + 20 min, parâmetro; sem contagem regressiva) e o texto do
  `marca-identidade.md` §6.2; o estado **"Reserva expirada"** (`checkout-pix.html`
  E1–E3), com *"Agendar de novo"* e *"Se você já fez o Pix, fale com o {pet shop}."*. Quem expira
  é a T-067; esta tarefa só lê o `EXPIRADO`. Testes: a hora-limite sai do `criado_em` da reserva
  com o relógio congelado; reserva `EXPIRADO` mostra o estado expirado.
- *("só um pet", pendência 33)* com *"{hora} só {o pet}"* num carrinho de 2+ pets, o total é só
  dos pets reservados; os outros pets
  **continuam no carrinho**, com serviços e observação; a *"Reserva criada"* diz *"{O pet} fica
  fora desta reserva."* (artigo pelo sexo — `com_artigo`,
  `nucleo/templatetags/apresentacao.py`) e oferece **"Agendar {o
  pet}"**, que volta ao carrinho só com os pets que ficaram de fora. Testes: o pet de fora segue no
  carrinho; **nenhum `Agendamento` é criado para ele**.
- *(pendência 33; itens a–g em `docs/arch/telas.md` §17.10)*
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
  - **O link "Agendar {o pet}" leva o `uuid` dos pets que ficaram de fora**
    (regra da T-081: nunca a PK), e **o servidor confere de novo que eles são do tutor** — o link
    funciona mesmo com a sessão do carrinho expirada. Testes: com a sessão expirada, o link
    recoloca os pets; `uuid` de pet de outro tutor é 404 e nada entra no carrinho; pet falecido
    pelo link não entra.
  - taxi dog cobrado de novo quando o tutor divide os pets em duas reservas:
    **G84** (`architecture.md` §7), observar no teste — sem mudança nesta tarefa.
- o checkout mostra *"Confira se o recebedor é {razão social}"*
  (`Empresa.razao_social`, da T-069; `marca-identidade.md` §6.2).
- *(regra da T-081)* rota, parâmetro e campo de formulário **novos** usam
  `ModeloBase.uuid`, nunca a PK. O que já existe continua com a T-081.
- tela: checkout e *"Reserva criada"*, três tamanhos.

**Para se.** Dinheiro sem regra escrita nos docs — chave Pix e seletor de pagamento (item 2) · houver pendência aberta para esta tela em *"Pendências para o designer"* (`docs/telas.md`) — **33** · depois da T-069 *(25/11 — a razão social do checkout nasce lá)*.

### T-080 · e-mail em produção (Resend)

> Fica **logo antes da
> T-014**, que depende dela: a recuperação de senha manda e-mail, e hoje não há envio.
> **Etapa: E3.5** — assim a T-047 (fechar a E3.5) revisa o e-mail junto com a T-014.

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
- **sem domínio verificado:** no desenvolvimento e na conferência desta tarefa, o
  envio usa o **Resend Free sem domínio** — remetente `onboarding@resend.dev`, que só entrega ao
  e-mail da conta da Thábata. Basta para provar o envio real e a recuperação de senha.
  **Remetente e chave vêm de configuração, nunca do código.** Como entregar e-mail a terceiros no
  teste fica para a T-043 (G82): sem domínio (aviso por WhatsApp e troca de senha pelo
  back-office) · SMTP de um Gmail com senha de app · subdomínio de `studiopetmovel.com.br` no
  Resend. Nenhuma opção tem custo.
- tela: não tem — infra. Confere com um e-mail real no ambiente de demonstração.

**Para se.** Dependência nova (item 3), se o envio pedir biblioteca · a chave nunca passa por chat (`claude/ambiente-desenvolvimento.md`).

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
- testes: tratar o A21 (`docs/status.md` §12) — o erro de unicidade não pode levar
  celular ou e-mail para o Sentry nem para a tela.
- testes: `SESSION_COOKIE_AGE` explícito em 14 dias [D3] (A14).
- testes: o link de recuperação vale 1 hora e funciona uma vez só:
  `PASSWORD_RESET_TIMEOUT = 3600` em `config/settings.py`, no lugar dos 3 dias do padrão.
  Link usado depois de 1 hora mostra *"link expirado"*; link já usado não troca a senha de
  novo; dentro da hora funciona (controle). Regra em `docs/arch/telas.md` §17.11.8 e `docs/arch/seguranca-lgpd.md` §16.6.
- testes *(`docs/telas.md`, pendência 8, resolvida)*: a tela de *"e-mail
  enviado"* é **a mesma** para e-mail com e sem conta (nenhuma tela revela quem é cliente);
  depois de salvar a senha nova o tutor **entra de novo**; o e-mail tem o assunto *"Crie uma
  senha nova na {BRAND.name}"* e o botão *"Criar senha nova"* (`marca-identidade.md` §6.9).
- testes *(`docs/arch/telas.md` §17.11.19 item 27, `docs/arch/seguranca-lgpd.md` §16.6)*:
  *"Entrar"* aceita **e-mail, celular ou usuário da equipe (`OPERADOR`)**; a recuperação de
  senha **responde pelo formato do que foi digitado e nunca revela se o usuário existe**; usuário
  da equipe recebe *"Peça ao responsável pelo pet shop"*.
- *(regra da T-081)* rota, parâmetro e campo de formulário **novos** usam
  `ModeloBase.uuid`, nunca a PK. O que já existe continua com a T-081.
- tela: *"Entrar"* no canto do cabeçalho do visitante
  (`marca-identidade.md` §6.6, mock `busca.html`).
- tela: `conta-tutor.html` e `-tablet-desktop` (recuperação: 10–15, K7–K11).

**Para se.** depois da T-080 *(22/11 — a recuperação manda e-mail)* · houver pendência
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
- testes: `criar_pet` com sexo fora das opções é recusado na porta do serviço (A12).
- *(regra da T-081)* rota, parâmetro e campo de formulário **novos** usam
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

> `revisor-de-seguranca`: segurança (reserva de outro tutor e o endereço
> guardado nela).

**Objetivo.** O tutor vê os próximos e os anteriores, e o detalhe de cada um, só leitura.

**Referência.** `docs/arch/telas.md` §17.11.16 (parte).

**Pronto quando.**
- testes: o tutor só vê as próprias reservas (a de outro → 404); próximos × anteriores pela
  data; o detalhe traz *"Você pode cancelar sem custo até {data}"*.
- testes: reserva cancelada fica em "Próximos" com o selo **"Cancelada"** até a data
  passar, e depois vai para "Anteriores" — para todo cancelamento, de quem quer que seja
  (`docs/arch/telas.md` §17.11.16).
- *(pergunta 12 e pendência 5)* reserva `EXPIRADO` aparece como **"Reserva expirada"**,
  com o selo **"Cancelada"**, pela mesma regra; o detalhe diz **"Total da reserva"**, nunca
  *"Total pago"* (`tutor-agendamentos.html` B, B2).
- *(regra da T-081)* rota, parâmetro e campo de formulário **novos** usam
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
`docs/arch/modelagem-dados.md` §3.7.3 e `docs/arch/seguranca-lgpd.md` §16.2 · N3 (G56).

**Pronto quando.**
- testes: o `OPERADOR` vê o celular e não vê valor; a empresa A não vê a agenda da B; *"Recebi o
  Pix"* leva `AGUARDANDO_PAGAMENTO` → `AGENDADO` com evento (ator e origem); "1ª vez" só para
  cliente novo neste pet shop; rótulos de confirmação pela tabela do `docs/arch/telas.md` §17.11.5.
- testes *(`docs/telas.md`, pergunta 12; `docs/arch/modelagem-dados.md` §3.7.3)*: o cartão
  pendente do **dono** mostra *"Pix de R$ X ainda não confirmado · expira às {hora}"*, e o
  `OPERADOR` não vê nem o valor (controle); *"Recebi o Pix"* e *"Cancelar por falta de
  pagamento"* **depois dos 20 min são recusados**, conferindo o prazo no ato, com o relógio
  congelado em `nucleo.tempo.timezone.now` (19 min passa, 21 min recusa); reserva `EXPIRADO`
  **não aparece na agenda** e o bloco volta a *"Livre"*. Quem expira é a T-067.
- tela: `agenda-do-dia.html` nos três tamanhos, Pet Móvel e Pet Shop com e sem taxi dog, com o
  estado sem conexão.

**Para se.** Status e origem de *"Cancelar por
falta de pagamento"* se decidem no plan mode desta tarefa · houver pendência aberta para esta tela em *"Pendências para o designer"* (`docs/telas.md`).

### T-037 · serviço bloqueado ou indisponível, com o motivo + `Pet.sexo` nos textos

> [D5] Fica logo antes da T-047 — o "o Mel" (A4) é
> texto de tela da E3.5.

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
`docs/arch/telas.md` §17.11.2 · `marca-identidade.md` §5.2.1 · `docs/status.md` §12 A4.

**Pronto quando.**
- testes: `servicos_oferecidos` não muda; sem sexo, sem artigo; *"Subtotal · Mel"*.
- testes: sexo fora das opções → sem artigo, nunca 500 (A12).
- testes:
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
    usam os mesmos textos de cão curto** — máquina e tesoura.
- tela: `carrinho.html` (quadros 1, 2, 18; pet e endereço em 19 e 20) e
  `carrinho-tablet-desktop.html` (C1–C9; C10 e C11) — ícone e texto com o motivo, sem esmaecer —
  e os textos da busca — pendências **13, 20 e 23** *(resolvidas)*.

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
3. Pedir à Thábata o `/code-review` local sobre o mesmo recorte e esperar o resultado — quem
   roda é ela; é obrigatório, no lugar do ultrareview (`claude/orquestracao-e-modelos.md` §10.6).
4. Sem achado bloqueante: criar a tag `etapa/E3.5-fechada` e arquivar a tarefa.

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

> Não espera o **G5** nem o **K7** — os dois são observados no teste, no
> catálogo que o dono do Studio lança no autocadastro (`architecture.md` §6, linha de 26/11).

**Objetivo.** Preço e tempo **por porte** + acréscimo por pelagem (tempo sempre, valor só com
*"Cobro a mais por pelagem"*); regerar mantém os ajustes à mão; tela *"O que atendo"*, com o
bloco **"Onde atende"** do Pet Móvel (`catalogo.html` G9, G12–G14): o mesmo formulário do
cadastro, por cidade *"Cidade inteira"* ou *"Só alguns bairros"*; tirar bairro ou cidade vale para
reservas novas — *"As {N} reservas já marcadas em {bairro} continuam valendo."* (regra da
pendência 29).

**Referência.** `docs/status.md` L25 · G24 · `catalogo-servicos.md` §5.6, §5.7 ·
`docs/arch/modelagem-dados.md` §3.4.4, `docs/arch/telas.md` §17.11.14.

**Pronto quando.**
- testes: gerar → ajustar uma célula → gerar de novo mantém o ajuste e avisa; *"Recalcular esses
  também"* sobrescreve; bloqueio da plataforma não é editável; sem *"Cobro a mais"* a pelagem
  soma só tempo; o teste existente do gerador segue a regra nova (revê o K6).
- testes: tirar um bairro de *"Onde atende"* não altera reserva marcada nele.
- tela: `catalogo.html`.

**Para se.** depois da T-082 · houver pendência aberta para esta tela em *"Pendências para o
designer"* (`docs/telas.md`) — **35 (a)**.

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
(reservas, *Pix aguardando confirmação pela hora
em que expiram e "Expiradas sem Pix"*, cancelamentos por quem cancelou, não
comparecimentos);
**Fornecedores** (vagas abertas até quando, alerta de horizonte curto, confiabilidade);
**Clientes** (novos e recorrentes); **Demanda** (buscas sem resultado por região); **Mensagens
simuladas** (o que o motor teria enviado, por reserva); **Saúde** (sinal de vida do worker,
erros recentes). Cada bloco leva ao Admin filtrado.

Regra completa em
`docs/arch/telas.md` **§17.11.18** (`docs/telas.md`, pergunta 10 e pendência 9, resolvidas). Desktop e tablet, sem celular; a equipe só olha e liga.

**Back-office da dona** (`docs/arch/telas.md` §17.11.19 E): esta
tarefa é o bloco **"Hoje"**; as ações e o resto do back-office são das tarefas
**T-072** (aprovações e ações), **T-073** (fichas, clientes e movimentado) e **T-074**
(custos da plataforma). O Django Admin é só para emergência.

**Referência.** T-064 · T-018 (horizonte) · T-021 (sinal de vida) · T-022 (mensagens simuladas)
· T-035 (confiabilidade) · T-057 (demanda) · T-067 (expiração) · `docs/arch/seguranca-lgpd.md` §16,
`docs/arch/telas.md` §17.11.18.

**Pronto quando.**
- testes: tutor e fornecedor recebem 403; cada número bate com a consulta no banco; blocos que
  dependem de tarefa ainda não feita aparecem como *"ainda não disponível"*, sem erro.
- testes: Pix aguardando ordenados pela hora em que expiram, com o selo a 5 min ou
  menos (relógio congelado); *"Expiradas sem Pix"* conta só `EXPIRADO`; **recorrente** = 2+
  atendimentos concluídos no mesmo pet shop **por reserva** (dois pets na mesma reserva = 1;
  cancelado e não comparecimento não contam — controle); selo *"Cliente do app"* só com
  concluído em **outro** pet shop; Clientes e Demanda com 7 e 30 dias.
- tela: o Painel da equipe — `painel-equipe.html` (desktop P1–P6, tablet T1–T5).

**Para se.** Houver pendência aberta para esta tela em *"Pendências para o designer"*
(`docs/telas.md`).

**— Notificações —**

### T-021 · worker local + sinal de vida no `/health/` (por variável) + gerador agendado

> **O worker roda só local até o teste, sem
> custo** (decisão com a Thábata): o `render.yaml` **não** ganha Background Worker. Pagar o worker no teste se decide na T-043
> (G83). Merge `auto`: toca `settings.py` e `requirements.txt`, e o portão pergunta
> no merge (*"Regras do campo `Merge`"*).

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
gerador do horizonte (T-018) e o `clearsessions` diário (A14) rodam agendados **no worker
local**. **Nada no `render.yaml`.**

**Referência.** G35 · G83 · `docs/arch/hospedagem.md` §13.2, §13.5,
`docs/arch/concorrencia-agenda.md` §10.4.

**Pronto quando.**
- testes: com `PETHUB_WORKER_ATIVO` ligada, `/health/` responde 503 com sinal de vida de mais de
  5 min e 200 com sinal fresco (relógio congelado em `nucleo.tempo.timezone.now`); **desligada,
  200 sem nenhum sinal de vida** (controle); a tarefa do gerador e o `clearsessions` estão
  agendados.
- doc: `claude/ambiente-desenvolvimento.md` diz como subir o worker local (comando, variáveis,
  como conferir o sinal de vida).
- tela: nenhuma — o `/health/` local com a variável ligada.

**Para se.** Nenhuma além da lista de parada.

> A **T-067** (expirar o Pix em 20 min) vem logo depois desta e usa o worker que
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

> O Pix do MVP tem 20 min, o mesmo prazo do gateway no step 2 (`docs/telas.md`, pergunta 12).
>
> **Sem worker no Render até o teste** — a T-021 sobe o worker só local, e pagar o
> worker no teste se decide na T-043 (G83). **A correção não depende dele:** *"Recebi o Pix"* e
> *"Cancelar por falta de pagamento"* conferem o prazo **no ato** (T-017).

**Objetivo.** Uma tarefa do motor de tempo, a cada minuto, leva toda reserva em
`AGUARDANDO_PAGAMENTO` há mais de **20 min** (parâmetro configurável) para **`EXPIRADO`**, com
`ator` e `origem` **`SISTEMA`**, e o horário volta a ficar livre. A transição já existe em
`TRANSICOES` (`agendamentos/services/eventos.py`) — não há enum novo.

**Referência.** `docs/arch/modelagem-dados.md` §3.7.3, §3.7.4, `docs/arch/concorrencia-agenda.md` §10.4, `architecture.md` §4.23.1 caso 2 ·
`notificacoes.md` §10 (*"Reserva cancelada por falta de pagamento"* também na expiração) ·
G71.

**Pronto quando.**
- testes: com o relógio congelado em `nucleo.tempo.timezone.now`, 19 min não expira (controle)
  e 21 min expira; duas varreduras seguidas gravam **um** evento só (idempotente); a corrida
  *"Recebi o Pix"* × expiração, sob lock, termina com um dos dois e o outro recusado — nunca os
  dois; o horário expirado volta a aparecer na grade (Pet Shop e Pet Móvel); reserva já
  `AGENDADO` não é tocada (controle); a tarefa está agendada no worker.
- tela: nenhuma nova — a agenda (T-017) e a *"Reserva criada"* (T-013) já leem o `EXPIRADO`.

**Para se.** Worker local ainda não construído (T-021) · a corrida exigir mudar a ordem de lock (`docs/arch/concorrencia-agenda.md` §10.7).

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
**O motor roda de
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
| **Revisores** | os do projeto aplicáveis à etapa — obrigatório `revisor-de-notificacoes` (`claude/orquestracao-e-modelos.md` §10.6) |
| **Tipo** | `código` |
| **Status** | `a fazer` |
| **Merge** | `manual` |

**Objetivo.** Os quatro passos da **T-047**: tela (`docs/arch/telas.md` §17.4); revisão local do recorte da última tag
`etapa/*` até a `main`; `/code-review` local com esforço **alto**, rodado pela Thábata
(obrigatório); sem bloqueante, tag `etapa/E6-fechada` e arquivar a tarefa.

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

**Para se.** Houver pendência aberta para esta tela em *"Pendências para o designer"* (`docs/telas.md`).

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
- *(`docs/telas.md`, pendência 6, resolvida)* **sem personalizar pela pessoa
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

**Para se.** Houver pendência aberta para esta tela em *"Pendências para o designer"* (`docs/telas.md`).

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
- *(pendência 6, resolvida)* no painel do dono, o nome do tutor sem artigo e sem gênero
  (*"Ligar para Carla"*, *"Tata escolheu"*); botão desabilitado com cadeado e borda tracejada
  (`docs/arch/telas.md` §17.11.13; `marca-identidade.md` §7.5).
- *(sem bairro reconhecido, `docs/arch/modelagem-dados.md` §3.8.1)* na montagem das
  viagens, o endereço de bairro escolhido pelo tutor (ViaCEP com bairro fora da lista, vazio ou
  fora do ar) aparece **completo**, com a marca *"bairro
  informado pelo cliente"*, lida do **snapshot da `Reserva`** (a marca da T-062). Risco aceito: o
  tutor pode escolher um bairro coberto sem morar nele; o motorista vai à rua real e o dono vê a
  marca antes. Teste: reserva com a marca mostra o aviso; sem a marca, não mostra; editar o
  `Endereco` depois não muda a marca da reserva.
- tela: `taxi-dog.html` (montagem) e a pergunta P5 em `carrinho.html`. Pendência 34: selo
  *"Bairro informado pelo cliente"* com o endereço completo: X1, X2, X3 e a lista do X9.

**Para se.** Houver pendência aberta para esta tela em *"Pendências para o designer"* (`docs/telas.md`) — **34**. *(coluna nova passa)*

### T-031 · tela do motorista

| | |
|---|---|
| **Etapa** | E4 |
| **Modelo / esforço** | `opusplan` · `high` |
| **Revisores** | `revisor-de-codigo` · `revisor-de-testes` · `revisor-de-notificacoes` · `revisor-de-seguranca` |
| **Tipo** | `código` |
| **Status** | `a fazer` |
| **Merge** | `manual` |

> `revisor-de-notificacoes` · `revisor-de-seguranca`: notificações (o
> *"desça"* só para os pets da viagem) e segurança (login `OPERADOR`, empresa A não vê a B).

> Merge manual: revisor sensível.

**Objetivo.** Login `OPERADOR` da empresa; A caminho → Cheguei → Com o pet / Entregue, com os
horários reais.

**Referência.** `docs/arch/telas.md` §17.11.13, `docs/arch/modelagem-dados.md` §3.7.7, `docs/arch/roadmap.md` §8.3 ·
`notificacoes.md` §5.2.

**Pronto quando.**
- testes: *"A caminho"* dispara o *"desça"* só para os pets daquela viagem; cada passo grava o
  horário real; a empresa A não vê viagem da B.
- *(pendência 6, resolvida; `docs/arch/telas.md` §17.11.13)* a tela abre na **lista das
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

**Para se.** Dinheiro sem regra escrita nos docs (item 2) · houver pendência aberta para esta tela em *"Pendências para o designer"* (`docs/telas.md`).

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
- *(`docs/telas.md`, pendência 5, resolvida, e pergunta 12)* o texto diz quem
  devolve e o prazo: *"O {pet shop} devolve pelo Pix · R$ X"* + *"Em até 24 horas, fora da
  {BRAND.name}…"* (`marca-identidade.md` §6.3); **cancelar antes do Pix** (C4): sem custo e sem
  valores, mesmo com menos de 4h, origem `CLIENTE` (`docs/arch/modelagem-dados.md` §3.7.4); teste: reserva
  `AGUARDANDO_PAGAMENTO` com −4h cancela sem retenção, e a mesma reserva `AGENDADO` com −4h
  retém 25% (controle).
- tela: `tutor-agendamentos.html` (cancelar, remarcar, consulta, C4), três tamanhos.

**Para se.** Dinheiro sem regra escrita nos docs — o valor retido e devolvido é calculado e
exibido (item 2) · transição nova `AGUARDANDO_PAGAMENTO → CANCELADO` para o cancelamento antes
do Pix — hoje só existe `→ EXPIRADO` e `→ AGENDADO` em `TRANSICOES`; é a mesma que a T-017
decide para *"Cancelar por falta de pagamento"* · houver pendência aberta para esta tela em *"Pendências para o designer"* (`docs/telas.md`).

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
- *(`docs/telas.md`, pergunta 13 e pendência 11, resolvidas; `docs/arch/modelagem-dados.md`
  §3.3)*: a opção fica no fim de *"Editar pet"*; o pet vai para **"Histórico"**, com
  **"Desfazer"** — desfazer devolve o pet com o mesmo cadastro e **não** restaura as reservas
  canceladas; numa reserva com outros pets, **o tutor escolhe quais cancelar** (o que faleceu
  sempre; os outros desmarcados); **sem retenção mesmo com menos de 4h**, origem `CLIENTE`; o
  pet shop vê *"Cancelada pelo tutor"*, sem o motivo; cancelar o último pet ativo com taxi dog
  leva o taxi dog junto (P6). Testes: −4h cancela sem retenção; desfazer não recria reserva;
  pet desmarcado da mesma reserva continua de pé (controle).
- tela: *"Faleceu"* em Minha conta, com confirmação; o histórico em Meus agendamentos
  (`conta-tutor.html` 16–21, `conta-tutor-tablet-desktop.html` K16–K19).

**Para se.** Status ou origem novos no enum — decidir no plan mode · **coluna nova no
`Pet`** para o estado e a data, e como marcar *"sem retenção mesmo com −4h"* —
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

> `revisor-de-agenda`: agenda (contestação do `NAO_COMPARECEU` e o prazo de
> 24 horas úteis).

> Merge manual: revisor sensível.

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
- (`docs/arch/telas.md` §17.11.17, `cancelamentos.md` §5.3):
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

> `revisor-financeiro` · `revisor-de-seguranca`: financeiro (margem e rateio)
> e segurança (`OPERADOR` não vê dinheiro, `docs/arch/seguranca-lgpd.md` §16.2).

> Merge manual: revisor sensível.

> Não espera o **G25** — a semente de categorias é observada no teste, nos custos
> que o dono do Studio lança no autocadastro (`architecture.md` §6, linha de 26/11).

**Objetivo.** Margem da van × resultado com rateio no Pet Móvel; loja inteira no Pet Shop;
**custos lançados pelo dono, numa tela própria, nos três
tamanhos** — categoria opcional, *"De qual van?"* / *"Da empresa"* com **Não dividir** ou
**Dividir entre** as vans escolhidas, **trechos de valor**, regra do passado e a linha **"Custos
sem divisão"**.

**Referência.** `docs/arch/telas.md` §17.11.15, `docs/arch/modelagem-dados.md` §3.9.4, §3.9.5, §3.9.6, `architecture.md` §4.20.

**Pronto quando.**
- testes: a margem usa a van que atendeu; o rateio nos três estados fecha com o total; custo
  recorrente repete no mês; `OPERADOR` não vê.
- migration: o model de custo **ainda não existe no código** — nasce com a **relação
  custo ↔ vans** (as unidades que dividem) e os **trechos de valor** (mês de início + mês de
  encerramento).
- testes:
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
  pendência **27** *(resolvida)*.

**Para se.** Houver pendência aberta para esta tela em *"Pendências para o designer"* (`docs/telas.md`) — **27**.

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

> Geocodificação
> é step 2 — sem custo novo antes do teste (`architecture.md` §6, linha de 19/11).

> Coordenada **digitada pela dona na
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

> A geolocalização (*"usar minha localização"*) é step 2 (serviço
> pago, `architecture.md` §6, linha de 19/11). Ficam a distância, a ordenação e a nota.
>
> *Decisão do arquiteto:* **o centroide de cada bairro entra no escopo
> desta tarefa.** A T-009 curou os bairros das três cidades só pelo nome: `latitude` e
> `longitude` estão nulos, e sem elas o km do tutor não tem de onde partir (§3.8.6). Fonte
> pública a decidir aqui (IBGE ou OSM). ⚠️ **Os nomes curados (dos Correios) podem não bater
> com os polígonos da fonte.** Bairro sem par, ou com par duvidoso, precisa de conferência
> antes de gravar o centroide, e o resultado fica registrado.

**Objetivo.** A antiga onda 2 da busca, agora no MVP, menos a geolocalização: distância em km a
partir da coordenada do Pet Shop digitada pela dona na aprovação (T-038), ordenação e nota.

**Referência.** `docs/arch/modelagem-dados.md` §3.8.6, §3.8.7, `docs/arch/telas.md` §17.11.4, `docs/arch/telas.md` §17.11.7, `architecture.md` §6 (19/11) ·
`cancelamentos.md` §8.1.

**Pronto quando.**
- dado: centroide de cada `BAIRRO` das três cidades preenchido, com a fonte e a
  conferência dos nomes registradas.
- testes: a distância sai do centroide da região do cliente até a coordenada do fornecedor
  (T-038); o móvel não tem km (*"vai até você"*); avaliação só ordena quem tem 10+.
- testes *(`docs/telas.md`, pergunta 10 e pendência 10; `docs/arch/modelagem-dados.md`
  §3.8.6)*: **`Distância · Preço · Nota`**; por distância, **Pet Móveis no topo** pela próxima
  vaga, depois os Pet Shops pelo km; por preço, o **total da reserva** (pets, serviços e taxi
  dog), e sem pet e serviço a opção vem desativada com o motivo; por nota, 10+ primeiro e o
  resto no fim; *"~N km do seu bairro"* com km inteiro e *"menos de 1 km"* abaixo de 1 (teste
  de borda em 0,99 e 1,0); visitante só com a cidade: sem km, Distância e Preço desativadas,
  Nota marcada. **Ordenar por disponibilidade não entra** (step 2, 8.16).
- tela: `busca.html` (1–3, 10, 11, 14–16) e `busca-tablet-desktop.html` (B1–B4) com km e
  ordenação — *mock novo de 19/11*; no tablet e no desktop, cabeçalho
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
`etapa/*` até a `main`; `/code-review` local, rodado pela Thábata (obrigatório); sem
bloqueante, tag `etapa/busca-completa-fechada` e arquivar a tarefa.

**Referência.** `docs/arch/telas.md` §17.4 · processo.

**Pronto quando.** Revisão sem achado bloqueante; tag criada e no GitHub. Tela: não tem —
processo.

**Para se.** Houver achado bloqueante.

**— Cadastro do fornecedor, back-office e páginas legais —**

> Decisões de arquitetura (`docs/arch/telas.md` §17.11.19–21,
> `docs/arch/modelagem-dados.md` §3.9.7, `architecture.md` §6). Ficam antes do *"—
> Endurecimento —"*, para a revisão da T-051 alcançá-las, e antes do piloto (T-043). A ordem física
> é a de dependência: **T-070 → T-071 → T-072 → T-073 → T-074 →
> T-076 → T-075 → T-077 → T-078 → T-079**. *(A T-080 fica logo antes da T-014, na
> E3.5.)* *(A T-069 fica logo depois da T-057, antes da T-013 — "Como usar".)*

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
  corrige e volta a `EM_ANALISE`; Pet Móvel declara, por cidade, a cidade inteira ou bairros
  (`docs/arch/modelagem-dados.md` §3.8.3); a mesma conta pode ser tutor e
  dono; os e-mails de aprovação e recusa saem (backend de teste).
- tela: `/para-pet-shops` e as etapas, nos três tamanhos — pendência **14**.

**Para se.** depois da T-069 e da T-080 · houver pendência aberta para esta tela em
*"Pendências para o designer"* (`docs/telas.md`) — **14** e **35**, item (a).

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

**Para se.** depois da T-069 e da T-013 · Dinheiro sem regra escrita nos docs — o que o checkout
mostra para o tutor pagar (§10.4 item 2) · houver pendência aberta para esta tela em *"Pendências para o designer"*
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
  pendências **15 e 25**; e a **35 (c)**: na ficha de aprovação, *"Onde atende"* por cidade, com
  *"Ver os {N} bairros"* (`painel-equipe.html` P8, P12, P13).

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

**Para se.** depois da T-072 · Dinheiro sem regra escrita nos docs — o movimentado exibe valor
(§10.4 item 2) · houver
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

**Para se.** depois da T-072 e da T-036 · Dinheiro sem regra escrita nos docs (§10.4 item 2) · houver pendência aberta para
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
taxi dog, cidades e bairros só em "O que atendo", com resumo e link; **logins da equipe** (`OPERADOR`)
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
- tela: "Dados do pet shop" e "Equipe" — pendência **29**; e a **35 (c)**: *"Onde atende"* com
  uma linha por cidade, *"Cidade inteira"* ou *"{N} bairros"* (`dados-do-pet-shop.html` 2, T1).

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
- tela: `erros.html` (404 e 500, E1–E7) — pendência **26** *(resolvida)*.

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
  seguem o §16.4.1; o ViaCEP está entre os terceiros, porque o CEP do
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
| **Merge** | `manual` |

**Objetivo.** Subir o HSTS para 1 ano, depois de ~2 semanas de HTTPS saudável em produção.

**Referência.** G36 · A22 (`docs/status.md` §12) · `docs/arch/hospedagem.md` §13.10, `docs/arch/seguranca-lgpd.md` §16.6.

**Pronto quando.**
- testes: `SECURE_HSTS_SECONDS = 31536000` com `DEBUG=False`; `includeSubDomains`/`preload`
  avaliados e a decisão registrada no G36.
- testes: teste que falha se `traces_sample_rate` for ligado sem um
  `before_send_transaction` que tire o path do ViaCEP (A20).
- testes: os cabeçalhos `Cf-Connecting-Ip`, `True-Client-Ip` e `X-Forwarded-For` não
  chegam ao Sentry (A22), com teste que trave isso.
- tela: nenhuma.

**Para se.** Nenhuma além da lista de parada.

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
- tela: a mensagem de limite na conta e na busca. *(pendência 12, resolvida)* na busca
  por CEP, uma linha: *"Muitas tentativas. Tente de novo em {minutos} min."* (`busca.html` 17,
  `busca-tablet-desktop.html` B5); **os botões das cidades continuam funcionando** — o limite é
  só da busca por CEP (teste: depois do 429 no CEP, a busca por cidade responde 200).

**Para se.** Dependência nova (item 3) · houver pendência aberta para esta tela em *"Pendências para o designer"* (`docs/telas.md`).

### T-066 · fila sem supervisão: PAT só das sessões + `main` só por PR mergeado

> Os riscos aceitos até o piloto (revisão de segurança da T-061).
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

> *Registrado, só documentado. Entra no plano da T-066:*
>
> 3. **O `rodar-fila` trabalha numa pasta separada** (`git worktree`), para não disputar a
>    cópia de trabalho com a sessão interativa. Hoje as duas usam o mesmo clone. A trava
>    (`.git/rodar-fila.lock`) impede duas rodadas, mas não impede uma sessão interativa.
> 4. **Trava nos testes que fazem push:** garantir que o `origin` dos testes é sempre local
>    (um repositório bare no `tmp_path`), nunca o GitHub. Um teste que errasse a pasta faria
>    push na conta real.
> 5. ✅ *Feito fora da T-066:* `scripts/testes-da-mudanca.sh`
>    (`orquestracao-e-modelos.md` §10.1.1).
> 6. **O stream completo da sessão (`.git/rodar-fila/{início}-sessao-N.jsonl`) pode guardar
>    segredo.** Ele tem a saída de todo comando que a sessão rodou. Um token ou uma linha do
>    `.env` impressa por engano fica gravada ali, porque o `deny` do `.env` é lombada, não
>    muro (`orquestracao-e-modelos.md` §4.3). Antes do stream-json, o `sessao-N.json` só
>    tinha a resposta final. O arquivo é `0600`, fica fora do Git e **nunca é apagado**.
>    Decidir prazo de retenção (apagar depois de N dias ou N rodadas) e se vale mascarar
>    padrões de segredo antes de gravar.

> *Registrado, só documentado (da revisão de segurança do PR de modelo por
> tarefa e testes da mudança). Riscos **anteriores** àquele PR, que ele não piora — o portão
> do merge segura erro da sessão, não uma sessão que tente contorná-lo:*
>
> 7. **`Bash(pytest *)` já é execução livre de código.** O pytest importa `conftest.py`,
>    `tests/*.py` e o `pyproject.toml`, todos editáveis sem pergunta: um `conftest.py`
>    alterado pode rodar `gh pr merge` ou `git push` com o `gh` da Thábata, por fora do
>    portão. O mesmo vale para `python3 manage.py check*`, `npm run build` e
>    `scripts/testes-da-mudanca.sh`. Fechar exige sandbox de Bash ou tirar essas regras do
>    `allow` — e, se um dia fechar, o `scripts/testes-da-mudanca.sh` vai junto.
> 8. ✅ *Feito (nota abaixo).* **`git switch` para uma branch antiga troca a
>    versão do portão que roda.** O hook é o
>    `.claude/hooks/portao-merge.py` da árvore de trabalho no momento do merge; `git switch
>    <branch antiga>` (liberado) põe ali uma versão sem as travas novas, e a tool do MCP faz o
>    merge sem depender da branch local. **Ideia:** o portão roda sempre a versão da `main` de
>    si mesmo — `git show origin/main:.claude/hooks/portao-merge.py` —, não a cópia da pasta.
> 9. **O portão e o pre-commit rodam o que está na árvore** (`scripts/so_documento.py`,
>    `scripts/fila.py`, `.githooks/pre-commit`), editável sem pergunta; e `git commit
>    --no-verify` não está no `deny`. Segura hoje porque `scripts/` e `.githooks/` estão na
>    lista de parada e o CI roda a suíte inteira sem usar o critério.
> 10. ✅ *Feito fora da T-066:* o portão compara `Tipo`, `Revisores`
>     e `Merge` de toda tarefa com a fila da `main` (`tests/test_portao_merge.py`).
>
> ✅ **Item 8 feito fora da T-066** — o comando do portão no `settings.json`
> executa `git show origin/main:.claude/hooks/portao-merge.py` (com `python3 -I`, sob
> `timeout 30`; `git show` que falha, ou saída sem a decisão em JSON, bloqueia).
>
> *Decisão da Thábata:* ✅ **resolvido o ponto da `origin/main` ser ref local** —
> antes de ler, o comando faz `git fetch origin +refs/heads/main:refs/remotes/origin/main`
> (forçado: desfaz uma ref apontada para um portão afrouxado, e traz o portão recém-mergeado
> sem esperar o próximo `fetch`); `fetch` que falha bloqueia; e `git update-ref` entrou no
> `deny`. Resta, registrado: o próprio comando mora no `.claude/settings.json` da árvore de
> trabalho. *(O `fetch origin` foi trocado pela URL fixa — nota abaixo.)*
>
> URL do origin — o hook baixa a main por URL fixa (`git fetch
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
`etapa/*` até a `main`; `/code-review` local, rodado pela Thábata (obrigatório); sem
bloqueante, tag `etapa/E7-fechada` e arquivar a tarefa.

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

**Referência.** `docs/arch/hospedagem.md` §13.4 · T-004 · T-005 · `claude/testar-telas.md`.

**Pronto quando.**
- testes: o seed do ambiente de demonstração roda limpo.
- tela: cada perfil percorre o roteiro no aparelho dele, no ambiente de demonstração.

**O Studio entra pelo autocadastro, sem conversa prévia**: o dono se cadastra e
lança catálogo e custos sozinho; o roteiro de teste observa **G5**, **G25** e **K7** no que ele
lançar (`docs/status.md` §11.1, item 1).

**Ligar no início do teste — decidir na hora, nada pago antes**:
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

> Fica depois da T-043 — a exclusão de conta é *antes do
> oficial* (`architecture.md` §6, linha de 19/11).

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
- testes: `Agendamento.observacao_atendimento` anonimizado, e o campo na lista do
  `docs/arch/seguranca-lgpd.md` §16.4 (A13).
- o fluxo completo do `docs/arch/seguranca-lgpd.md` §16.4.1: senha para confirmar
  e saída da conta na hora; e-mail *"Sua conta foi excluída"*; **aguardando Pix conta como
  reserva futura ativa**, e a recusa lista as saídas; **o tutor bloqueado pode excluir**.
  - testes: excluir exige a senha; aguardando Pix impede a exclusão; o e-mail sai antes da
    anonimização.
- tela: `conta-tutor.html` (22–28) e `conta-tutor-tablet-desktop.html` (K20, K21) — pendência
  **17** *(resolvida)*.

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
