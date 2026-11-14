# Fila de tarefas

> Fonte das tarefas do **regime Max** (`claude/orquestracao-e-modelos.md` §10).
> Criada em 14/11/2026 · **sem tarefas ainda.**

**A sessão não inventa o que fazer: pega a próxima tarefa `a fazer`.** As tarefas vêm da seção
*"Lacunas para a fila"* do `docs/status.md`, **depois que a Thábata ordena**. Prioridade de
produto é dela, não do agente.

---

## Como usar

**O ciclo de cada tarefa:**

```
plan mode da tarefa (guarda-de-escopo antes) → executa → pytest → revisores aplicáveis
→ commit → marca "feito" aqui → próxima
```

`/clear` entre tarefas — uma tarefa, uma sessão, um commit.

**Parou?** Se a tarefa tocar a **lista de parada** (orquestração §10.4) ou uma condição do
campo *para se*, ela vira `parado`, com o motivo em uma linha, e a sessão passa à próxima que
não dependa dela.

**Ids nunca são reaproveitados.** Tarefa abandonada fica na fila como `descartado`, com o
motivo.

---

## Formato

```markdown
### T-000 · título curto

| | |
|---|---|
| **Etapa** | E3.5 |
| **Modelo / esforço** | `opus` · `high` *(ou a exceção, escrita)* |
| **Revisores** | os do §3.1 que se aplicam — ou *nenhum (§3.1.1)* |
| **Status** | `a fazer` · `em andamento` · `feito` · `parado` · `descartado` |
| **Merge** | `auto` · `manual` |

**Objetivo.** Uma frase.

**Referência.** `docs/arquivo.md` §x.y — a regra vive lá, não aqui.

**Pronto quando.**
- testes: …
- tela: … *(etapa não fecha sem tela — `architecture.md` §17)*

**Para se.** Condições específicas, além da lista de parada.
```

**Regras do campo `Merge`:**

- `auto` significa **"o agente pode pedir o merge"** — quem aprova, com um toque, é a Thábata
  (a tool de merge está numa regra `ask`). Só vale se **CI verde** + **revisores de domínio
  sem achado bloqueante** + **nenhum item da lista de parada tocado** (orquestração §10.5).
  Merge commit, nunca squash nem force.
- **O padrão é `manual`.** `auto` é escolha tarefa a tarefa, feita pela Thábata ao ordenar a
  fila — nunca pelo agente.
- Merge na `main` **é deploy** (`autoDeployTrigger: checksPass`) e não há branch protection.

---

## Tarefas

*(vazia — aguardando `docs/status.md`)*
