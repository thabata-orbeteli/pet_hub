---
description: O /proxima-tarefa sem ninguém no terminal — quem chama é o scripts/rodar-fila.sh
disable-model-invocation: true
---

Argumentos: $ARGUMENTS

Siga o `.claude/commands/proxima-tarefa.md` com os argumentos acima, e além disso
o que está aqui — que vale só sem supervisão e, onde os dois divergem, vence.

## Argumentos (o `scripts/rodar-fila.sh` passa)

A tarefa vem de `python3 scripts/fila.py --tarefa T-0xx` — só o bloco dela, nunca a
`docs/fila.md` inteira (`/proxima-tarefa`).

- **`T-0xx`** — como no `/proxima-tarefa`.
- **`decisao=#N`** — a issue `decisão` #N foi respondida; a resposta vem no fim
  do prompt. Em vez de criar a branch, entre na que já existe
  (`git switch tarefa/T-0xx-…` e `git pull --ff-only`), registre a decisão onde
  a pergunta pedia (o documento da regra e a entrada da tarefa na fila, com a
  data — a entrada lida só no trecho dela, Grep + Read com offset/limit), volte o
  status para `a fazer`, faça commit e push, e **siga a tarefa
  até o PR**. O hash desse commit vai em `commit_decisao`. Resposta ambígua ou
  que contradiz um documento: não mexa em nada e devolva `ambigua`.
- **`aplicar=#N`** — o fim do prompt é um pedido da Thábata na issue `aplicar`
  #N. Branch `aplicar/issue-N-titulo-curto` a partir da `main` atualizada,
  publicada vazia logo que criada; aplique, testes, revisores que o §3.1 pede,
  commit, PR. Merge `manual` se tocar a lista de parada (§10.4), `auto` se não
  — escreva qual no corpo do PR. Pedido ambíguo ou que contradiz um documento:
  não crie nada e devolva `ambigua`.

## Sem supervisão

Ninguém responde. **Nunca pergunte nem espere** — sem AskUserQuestion, sem
esperar aprovação de plano:

- guarda-de-escopo continua antes; o plano vai no corpo do PR, na seção
  "Plano", em vez de esperar aprovação;
- o que o "decida e registre" manda parar, a lista de parada (§10.4), o
  "Para se" da tarefa e conflito em código viram **parada**: status `parado` com o motivo em uma linha na
  entrada da tarefa, commit e push na branch da tarefa — a branch fica no
  origin, e as tarefas que dependem desta são puladas;
- o resto segue o ciclo normal até o PR, e o merge segue a regra do
  `/proxima-tarefa`.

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
