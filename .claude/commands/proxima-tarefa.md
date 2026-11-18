---
description: Pega a próxima tarefa `a fazer` em docs/fila.md e executa o ciclo completo
---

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
