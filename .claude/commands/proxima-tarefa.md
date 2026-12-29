---
description: Pega a próxima tarefa `a fazer` em docs/fila.md e executa o ciclo completo
disable-model-invocation: true
---

Argumentos: $ARGUMENTS

Antes de tudo, a branch: `git fetch`, entre na `main` com `git switch main` e
atualize com `git pull --ff-only`. Se a árvore não estiver limpa ou o pull não
for fast-forward, pare e me avise.

A tarefa: rode `python3 scripts/fila.py --proxima` —
**não leia a `docs/fila.md` inteira**. Ele faz o `git fetch`, pega a primeira
`a fazer` na ordem física, pula
a que tem branch `origin/tarefa/T-0xx-*` (em andamento noutra sessão) e imprime
só o bloco completo da tarefa da vez. Diga qual pulou e por quê (a linha
"Pulada" traz a branch). Se ele avisar que a tarefa depende de uma pulada
("não comece"), pare e me avise. Dependência que não está mais na fila foi para
a `docs/fila-feitas.md`: já terminou. Sem tarefa livre ele sai com 1 e diz as
paradas. Precisa de outra tarefa (uma dependência, a ordem)? `python3
scripts/fila.py --tarefa T-0xx` imprime só ela. Para editar a entrada da tarefa
na fila, leia só esse trecho (Grep pelo `### T-0xx` + Read com offset/limit).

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
revisores, commit, push da branch e PR para a `main` (merge commit). Com o número
do PR, mova a tarefa para a `docs/fila-feitas.md` em uma linha:
`python3 scripts/fila.py --arquivar T-0xx '#N'` (tira o bloco da fila e escreve a
linha — não leia nenhum dos dois arquivos), commit e push. Sem PR, não arquive.

Os testes são sempre `scripts/testes-da-mudanca.sh`, não o pytest direto: ele
decide pelo diff — só `.md` em `docs/` ou `claude/` pula a suíte e roda as
verificações de documento; no resto, roda os testes que citam o que mudou. Se
ele avisar que nenhum teste cita um arquivo, passe como argumento o teste que o
cobre. Não rode a suíte completa: o CI roda, em todo PR.

Revisores: os do §3.1 de `claude/orquestracao-e-modelos.md`. Correção pequena
com teste que falhava antes: só o do domínio. Segunda rodada: só quem bloqueou,
e só sobre o que mudou.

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

## Argumento (no terminal, em geral nenhum)

- **`T-0xx`** — a tarefa já foi escolhida: pegue essa, sem procurar outra, com
  `python3 scripts/fila.py --tarefa T-0xx`. As checagens de branch remota e de
  dependência continuam valendo — ele avisa as duas.

Sem ninguém no terminal, o `scripts/rodar-fila.sh` chama o `/proxima-tarefa-fila`,
que segue este comando e acrescenta o modo sem supervisão.
