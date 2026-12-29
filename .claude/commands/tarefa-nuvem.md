---
description: Roda uma tarefa da fila numa sessão na nuvem: desenvolve e para no PR, sem merge
disable-model-invocation: true
---

Tarefa: $ARGUMENTS

Você está numa sessão na nuvem e ninguém está acompanhando. Não espere
resposta.

1. Rode `bash scripts/preparar-nuvem.sh`. Se falhar, pare e ponha o erro na
   mensagem final.
2. Siga `.claude/commands/proxima-tarefa.md` para a tarefa acima, com estas
   diferenças, que valem sobre o que estiver lá:
   - **Sem merge.** Nunca peça merge, nunca faça push na `main`, nunca mexa
     nela.
   - **Sem esperar aprovação de plano.** O guarda-de-escopo continua antes;
     o plano vai no corpo do PR, na seção "Plano".
   - **Migration:** gere com makemigrations, nunca rode migrate (o pytest
     cria o banco de teste sozinho). Cole o sqlmigrate de cada migration
     nova no corpo do PR, na seção "Migrations".
   - **Quando algo mandar parar** (o "decida e registre", a lista de
     parada, o "Para se" da tarefa, uma pendência do designer): escreva a
     dúvida na seção "Dúvidas" do PR (contexto em 2–3 linhas, opções
     numeradas, recomendação), marque `parado` na branch como manda o
     proxima-tarefa e siga com o que não depende dela. Se nada sobrar,
     encerre.
   - Nunca crie nem comente issue.
   - Testes sempre com `scripts/testes-da-mudanca.sh`, em primeiro plano.
   - O PR quem abre é a Action `abrir-pr` (§10.7 da orquestração): ponha no
     commit da tarefa a linha `PR-automatico: pronto`, ou
     `PR-automatico: rascunho` se ela ficou `parado` com Dúvidas.
3. Mensagem final curta, nesta ordem: **Situação** (pronta para revisar ·
   parou em dúvida · falhou) · **Migrations** (quais, ou "nenhuma") ·
   **Dúvidas** · **Decisões tomadas** · **Atualizar no Project**.
