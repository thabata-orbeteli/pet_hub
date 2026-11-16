# Kickoff — próximo chat de arquitetura

> **Ponto de partida.** 16/11: PRs #10–#14 mergeados (T-046, T-044, T-002, T-004, T-006).
> Triagem da revisão da e3.5 (§12, A1–A21) feita: T-054 a T-057; G67 decidido (sequencial no
> fixo) → T-058. Decisões: [D1] `/` anônimo → `/busca/`; [D2] demanda = visitante + região +
> dia; [D3] sessão de 14 dias explícita; [D4] migrate/makemigrations/seed_demo em ask; [D5]
> T-037 antes da T-047; [D6] fixo oferece o sequencial. Próximo chat de arquitetura: triar os
> achados da T-047 (fechar a E3.5) quando ela rodar, ou antes disso se surgir `parado` na fila.
>
> Colar no início da próxima conversa de arquitetura. Substitui qualquer kickoff anterior. O
> Git é a fonte da verdade (`orquestracao-e-modelos.md` §8): ler do repositório, não da memória
> da conversa passada.

```
Antes de propor qualquer coisa, leia:

1. docs/fila.md — a próxima tarefa `a fazer` e TODAS as `parado` (com o motivo de cada uma).
2. docs/status.md §10 (lacunas → tarefas) e §11 "Antes do oficial (sem código)".
3. docs/architecture.md §6 — as linhas de 15/11/2026 (MVP como teste não oficial, Pix direto
   ao fornecedor, sem gateway nem comissão, ondas revistas).

Depois me traga, nesta ordem:

- Qual tarefa parou e por quê — e o que destrava cada uma.
- Ou: qual bloco precisa de desenho antes de começar. Os candidatos conhecidos são o motor de
  notificações (T-022) e o taxi dog completo (T-029 a T-032).

Formato:

- Cada decisão em aberto: as opções, os trade-offs e a sua recomendação.
- Decisão fechada vira texto pronto para o Claude Code aplicar nos docs (arquivo e seção).
- Pendência de front vai para "Pendências para o designer" em docs/mocks/telas.md — não
  decidir layout aqui.
```
