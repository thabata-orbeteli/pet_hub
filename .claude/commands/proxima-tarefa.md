---
description: Pega a próxima tarefa `a fazer` em docs/fila.md e executa o ciclo completo
---

Antes de tudo, a branch: leia a linha "Branch aberta:" no topo de docs/fila.md,
`git fetch`, entre nessa branch e atualize com `git pull --ff-only`. Releia a
linha depois do pull — se ela mudou, siga a nova. A tarefa sai dessa branch e
volta para ela. Se a linha faltar, a branch não existir ou o pull não for
fast-forward, pare e me avise.

Pegue a próxima tarefa `a fazer` em docs/fila.md. Plan mode, guarda-de-escopo
antes. Não abra subagentes além dos revisores da tarefa. Migration para no
sqlmigrate e me mostra. Ao terminar: pytest, revisores, commit, marque `feito`.
