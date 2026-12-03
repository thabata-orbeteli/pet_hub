---
description: Pega a próxima tarefa `a fazer` em docs/fila.md e executa o ciclo completo
---

Argumentos: $ARGUMENTS

Antes de tudo, a branch: `git fetch`, entre na `main` com `git switch main` e
atualize com `git pull --ff-only`. Se a árvore não estiver limpa ou o pull não
for fast-forward, pare e me avise.

Pegue a próxima tarefa `a fazer` em docs/fila.md, na ordem de execução de
"Como usar". Antes, liste as branches remotas com
`git branch -r --list 'origin/tarefa/T-*'`: tarefa que já tem branch
`origin/tarefa/T-0xx-*` está em andamento noutra sessão. Pule toda tarefa assim
e me diga qual pulou e por quê (a branch que encontrou). Se a tarefa escolhida
depender de uma pulada ("depois da T-0xx" no Objetivo ou no Para se), não
comece: pare e me avise.

Crie a branch a partir da `main` atualizada com
`git switch -c tarefa/T-0xx-titulo-curto` e, logo em seguida, publique-a ainda
vazia com `git push -u origin tarefa/T-0xx-titulo-curto` — é a branch remota
que marca a tarefa como em andamento para as outras sessões; ninguém escreve
`em andamento` na `main`. A tarefa vive nessa branch do começo ao fim.
Troca de branch é sempre com `git switch` — `git checkout` pede confirmação.

Plan mode, guarda-de-escopo antes. Não abra subagentes além dos revisores da
tarefa. Migration: gere com `makemigrations` e nunca rode `migrate` (o pytest
cria o banco de teste sozinho); cole o `sqlmigrate` de cada migration nova no
corpo do PR, na seção "Migrations". PR com migration é merge manual — o portão
pergunta por `migrations/`. Ao terminar: testes,
revisores, commit, marque `feito`. Depois, push da branch e PR para a `main`
(merge commit).

Os testes são sempre `scripts/testes-da-mudanca.sh`, não o pytest direto: ele
decide pelo diff — só `.md` em `docs/` ou `claude/` pula a suíte e roda as
verificações de documento; qualquer outro arquivo roda a suíte completa. O CI
roda a suíte completa de qualquer jeito.

Decida e registre, com limite: quando houver mais de uma opção boa, pergunte
se a escolha (a) vai ser a base de outra tarefa (formato de dado, contrato de
serviço, modelo), (b) muda o que o usuário vê ou a regra de produto, (c) toca
agenda ou dinheiro, ou (d) está na lista de parada. Nesses casos, pare e
pergunte. Nos demais, escolha a recomendada, siga e registre em "Decisões
tomadas" no PR, com a alternativa descartada em uma linha.

Antes de pedir o merge, traga a `main` atual: `git fetch` e `git merge
origin/main` na branch da tarefa. Conflito só em `.md` você resolve (as duas
versões valem; a da `main` é a mais nova), roda os testes de novo e faz push.
Conflito em código: pare (`parado`).

O merge: com Merge `auto`, CI verde e revisores sem bloqueante, peça o merge
pela tool do MCP, com `merge_method: "merge"` e `expectedHeadSha` igual ao
head do PR que o CI conferiu. Quem decide é o portão
(`.claude/hooks/portao-merge.py`): ele libera sem toque só tarefa `auto` na
fila da `main`, com CI verde e sem arquivo da lista de parada; no resto
pergunta. Com `manual`, ou se o portão recusar, pare no PR e me passe o link
com o motivo. Nunca `gh pr merge` nem push na `main`. Merge na `main` é deploy.
Depois do merge: `git switch main`, `git pull --ff-only` e `git branch -d` da
branch da tarefa.

Se a tarefa constrói tela, confira antes "Pendências para o designer" em
docs/telas.md: pendência aberta para essa tela trava a tarefa (`parado`).

Termine sempre, depois do commit e do PR, com o bloco "Atualizar no Project":
a lista dos `.md` que mudaram na sessão, com o caminho completo. Se nenhum
mudou, escreva "Nada para atualizar no Project". A mesma regra vale para os
fechamentos de etapa e para qualquer sessão que mexa em documentação.

## Argumentos (o `scripts/rodar-fila.sh` passa; no terminal, em geral nenhum)

- **`T-0xx`** — a tarefa já foi escolhida: pegue essa, sem procurar outra. As
  checagens de branch remota e de dependência continuam valendo.
- **`sem-supervisao`** — ninguém está no terminal (seção abaixo).
- **`decisao=#N`** — a issue `decisão` #N foi respondida; a resposta vem no fim
  do prompt. Em vez de criar a branch, entre na que já existe
  (`git switch tarefa/T-0xx-…` e `git pull --ff-only`), registre a decisão onde
  a pergunta pedia (o documento da regra e a entrada da tarefa na fila, com a
  data), volte o status para `a fazer`, faça commit e push, e **siga a tarefa
  até o PR**. O hash desse commit vai em `commit_decisao`. Resposta ambígua ou
  que contradiz um documento: não mexa em nada e devolva `ambigua`.
- **`aplicar=#N`** — o fim do prompt é um pedido da Thábata na issue `aplicar`
  #N. Branch `aplicar/issue-N-titulo-curto` a partir da `main` atualizada,
  publicada vazia logo que criada; aplique, testes, revisores que o §3.1 pede,
  commit, PR. Merge `manual` se tocar a lista de parada (§10.4), `auto` se não
  — escreva qual no corpo do PR. Pedido ambíguo ou que contradiz um documento:
  não crie nada e devolva `ambigua`.

## Sem supervisão (`sem-supervisao`)

Ninguém responde. **Nunca pergunte nem espere** — sem AskUserQuestion, sem
esperar aprovação de plano:

- guarda-de-escopo continua antes; o plano vai no corpo do PR, na seção
  "Plano", em vez de esperar aprovação;
- o que o "decida e registre" manda parar, a lista de parada (§10.4), o
  "Para se" da tarefa e conflito em código viram **parada**: status `parado` com o motivo em uma linha na
  entrada da tarefa, commit e push na branch da tarefa — a branch fica no
  origin, e as tarefas que dependem desta são puladas;
- o resto segue o ciclo normal até o PR, e o merge segue a regra acima.

Ao terminar, **sempre**, escreva o resultado em JSON no arquivo do caminho em
`$RODAR_FILA_RESULTADO` (sem esse arquivo o script para tudo):

```json
{
  "resultado": "feito | pr | parado | ambigua",
  "tarefa": "T-0xx ou null",
  "pr": "URL do PR ou null",
  "merge_feito": false,
  "commit_decisao": "hash ou null",
  "pergunta": {
    "titulo": "pergunta curta, vira o título da issue",
    "contexto": "2–3 linhas",
    "opcoes": ["opção 1", "opção 2"],
    "recomendacao": "qual e por quê, em uma linha"
  }
}
```

A pergunta vira issue no GitHub: nunca ponha nela segredo, conteúdo de `.env`,
string de conexão nem dado de cliente — só o contexto da decisão.

`feito` = PR com merge feito (`merge_feito: true`); `pr` = PR aberto esperando
merge; `parado` = precisa de decisão (com `pergunta` completa); `ambigua` = a
resposta ou o pedido da issue não deu para aplicar (`pergunta.titulo` é o que
perguntar na issue).
