---
description: Pega a próxima tarefa `a fazer` em docs/fila.md e executa o ciclo completo
---

Antes de tudo, a branch: `git fetch`, entre na `main` e atualize com
`git pull --ff-only`. Se a árvore não estiver limpa ou o pull não for
fast-forward, pare e me avise.

Pegue a próxima tarefa `a fazer` em docs/fila.md, na ordem de execução de
"Como usar". Crie a branch `tarefa/T-0xx-titulo-curto` a partir da `main`
atualizada; a tarefa vive nela do começo ao fim.

Plan mode, guarda-de-escopo antes. Não abra subagentes além dos revisores da
tarefa. Migration para no sqlmigrate e me mostra. Ao terminar: pytest,
revisores, commit, marque `feito`. Depois, push da branch e PR para a `main`
(merge commit). Com Merge `auto`, CI verde e revisores sem bloqueante, peça o
merge; com `manual`, pare no PR e me passe o link. Merge na `main` é deploy.
