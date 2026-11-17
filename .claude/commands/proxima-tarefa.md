---
description: Pega a próxima tarefa `a fazer` em docs/fila.md e executa o ciclo completo
---

Antes de tudo, a branch: `git fetch`, entre na `main` com `git switch main` e
atualize com `git pull --ff-only`. Se a árvore não estiver limpa ou o pull não
for fast-forward, pare e me avise.

Pegue a próxima tarefa `a fazer` em docs/fila.md, na ordem de execução de
"Como usar". Crie a branch com `git switch -c tarefa/T-0xx-titulo-curto` a
partir da `main` atualizada; a tarefa vive nela do começo ao fim. Branch se
troca e se cria com `git switch`, nunca `git checkout` (que pede confirmação).

Plan mode, guarda-de-escopo antes. Não abra subagentes além dos revisores da
tarefa. Migration para no sqlmigrate e me mostra. Ao terminar: pytest,
revisores, commit, marque `feito`. Depois, push da branch e PR para a `main`
(merge commit). Com Merge `auto`, CI verde e revisores sem bloqueante, peça o
merge; com `manual`, pare no PR e me passe o link. Merge na `main` é deploy.

Se a tarefa constrói tela, confira antes "Pendências para o designer" em
docs/mocks/telas.md: pendência aberta para essa tela trava a tarefa (`parado`).

Termine sempre, depois do commit e do PR, com o bloco "Atualizar no Project":
a lista dos `.md` que mudaram na sessão, com o caminho completo. Se nenhum
mudou, escreva "Nada para atualizar no Project". A mesma regra vale para os
fechamentos de etapa e para qualquer sessão que mexa em documentação.
