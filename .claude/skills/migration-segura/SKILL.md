---
name: migration-segura
description: Migration nasce com índice parcial onde a constraint é parcial, `DEFERRABLE INITIALLY DEFERRED` nas exclusion constraints de recurso remanejável, e nenhuma operação destrutiva. Use antes de rodar `makemigrations` ou aplicar qualquer migration que toque agenda, invariante ou coluna existente.
---

# Migration segura

Ela não revisa — ela **molda** a migration antes de existir
(`claude/orquestracao-e-modelos.md` §4.2: "`revisor-de-migration` foi
renomeada para `migration-segura` — ela não revisa, ela molda").

## Índice parcial onde a constraint é parcial

§2.2: exclusion constraint e índice parcial existem porque a regra só vale
para uma fatia da tabela — sobreposição de agenda só importa para
agendamento **ativo** (`AGUARDANDO_PAGAMENTO`, `AGENDADO`, `EM_ANDAMENTO`),
nunca para `CANCELADO` ou `CONCLUIDO`. Se a constraint tem `WHERE`, o índice
que a sustenta precisa ter o mesmo `WHERE` — senão o Postgres mantém um
índice cheio de linha que a constraint nunca olha.

## `DEFERRABLE INITIALLY DEFERRED` só onde o recurso é remanejável

`docs/arch/concorrencia-agenda.md` §10.2: as quatro exclusion constraints da agenda usam `EXCLUDE USING gist`.
Só duas levam `DEFERRABLE INITIALLY DEFERRED` — `profissional_sem_sobreposicao`
e `van_sem_sobreposicao` — porque o painel deixa o dono **remanejar** quem
atende: sem `DEFERRABLE`, o estado intermediário de uma troca (A e B
sobrepostos por uma escrita, antes do commit) rejeitaria a própria transação
que corrige a sobreposição. `motorista_sem_sobreposicao` e
`veiculo_sem_sobreposicao` **não** levam — não há remanejo de motorista ou
veículo de taxi dog no mesmo desenho.

Ao criar uma exclusion constraint nova, pergunte: **este recurso pode ser
remanejado depois de alocado?**
- Sim → `DEFERRABLE INITIALLY DEFERRED`.
- Não → deixa `NOT DEFERRABLE` (padrão do Postgres). Não adiciona por
  reflexo — `DEFERRABLE` sem motivo esconde um bug de concorrência real até
  o commit, em vez de rejeitar na hora.

## Nenhuma operação destrutiva

§1.1: modelagem de dados e invariante de schema são "caras de reverter" — um
`DROP COLUMN`, um `ALTER COLUMN ... NOT NULL` sem backfill, ou um
`RunPython` que apaga dado é uma migration sem volta depois que o deploy
rodou contra dado real.

Antes de gerar a migration:

- [ ] Nenhuma coluna é removida sem um passo anterior comprovadamente já sem
      leitores.
- [ ] Nenhum `NOT NULL` novo entra sem `default` ou sem backfill aplicado
      antes.
- [ ] Nenhum `RunPython` apaga linha — se precisa "limpar" dado, é um script
      fora da migration, revisado à parte.
- [ ] A migration foi lida inteira antes de `migrate` — `architecture.md`
      §12.1: "nunca aceitar migration sem ler".

## Se a migration não se encaixa em nenhum caso acima

Roda `makemigrations` normalmente e lê o resultado — nem toda migration mexe
com concorrência ou é destrutiva. O checklist existe para os casos que são;
não é burocracia para todas.
