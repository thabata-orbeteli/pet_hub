# Pet Hub — Instruções do agente

Só as regras do agente e o mapa dos documentos. **O produto — o PRD — está em `docs/produto.md`**: regra de negócio,
fluxo, tela e escopo se conferem lá, nunca de memória. Decisões técnicas: `docs/architecture.md`.

## O produto

Marketplace de agendamento de banho e tosa, no modelo iFood/99: **conecta** tutores ao **Pet Shop** (fixo, com taxi dog
opcional) ou ao **Pet Móvel** (a van é o pet shop); não presta o serviço. A **Empresa** é o CNPJ, com uma ou mais
unidades. Piloto no ABC, como **teste não oficial**. No MVP o tutor paga **Pix antecipado direto ao pet shop**, que
confirma: sem gateway e sem comissão (step 2). Entidades com nomes **neutros ao tipo de serviço**.

## Vocabulário

| Termo | Significa |
|---|---|
| **MVP** | o que vai ao ar no piloto |
| **Step 2** | a **próxima versão do produto** inteiro, depois do MVP |
| **Step 3** | a versão **depois** do step 2 — o que depende de funcionalidades do step 2 já em uso |
| **Estágio** | degrau **dentro de uma funcionalidade só** — ex.: medir → alertar → punir |
| **Etapa** | degrau na **ordem de construção** — E0 a E7 (`architecture.md`, topo) |

> ⚠️ **"Fase" e "onda" não são usados** — são ambíguos; tudo o que vai ao ar no piloto é MVP.
> **"No-show" também não:** o termo é **não comparecimento**, e o estado é **`NAO_COMPARECEU`** —
> todos os estados são em português.

## Regras invioláveis

### Segredo nunca passa por chat

Credencial não é colada aqui nem em lugar nenhum — nem PAT do GitHub, nem chave do gateway,
nem string de conexão do banco. Tudo em **variável de ambiente**, `.env` **fora do Git**, e
conferência com `echo ${#VAR}` (mostra o tamanho, não o conteúdo).
`claude/ambiente-desenvolvimento.md`.

### Lista de parada — para e pergunta, não decide sozinho

1. **Migration não para:** `makemigrations` liberado, `migrate` nunca; o `sqlmigrate` vai no
   corpo do PR, e PR com migration é merge manual.
2. **Dinheiro** — para quando os documentos não decidem a regra.
3. **Dependência nova** — para, salvo quando a própria tarefa a nomeia.
4. **Mudança em `.claude/`, `.githooks/` ou `.github/`** — para sempre; `settings.py` e
   `render.yaml`, salvo quando a tarefa os nomeia.
5. **Tarefa que contradiz um documento** — o documento vence, e a contradição é decisão.
6. **O mesmo teste falhando depois de duas tentativas de correção.**

**Decida e registre, com limite:** com mais de uma opção boa, pare e pergunte se a escolha
(a) vai ser base de outra tarefa, (b) muda o que o usuário vê ou a regra de produto, (c) toca
agenda ou dinheiro, ou (d) está na lista de parada. Nos demais casos, escolha a recomendada,
siga e registre em "Decisões tomadas" no PR, com a alternativa descartada em uma linha.
`claude/orquestracao-e-modelos.md` §10.4, §10.4.1.

### Fluxo de branch e PR

- Começa na `main` atualizada: `git fetch`, `git switch main`, `git pull --ff-only`. Árvore suja
  ou pull que não é fast-forward: pare e avise.
- Branch nova com `git switch -c` (`tarefa/T-0xx-titulo-curto` nas tarefas da fila); troca de
  branch sempre com `git switch`.
- Testes sempre por **`scripts/testes-da-mudanca.sh`**, não pelo `pytest` direto: ele roda só os afetados, e o CI roda a
  suíte completa.
- Revisores: o mínimo que cobre o risco (`claude/orquestracao-e-modelos.md` §3.1). Correção pequena com teste: só o do
  domínio; segunda rodada: só quem bloqueou.
- Commit com `git add` de cada arquivo **pelo nome**; PR para a `main` com **merge commit**.
- O merge: quem decide é o **portão** (`.claude/hooks/portao-merge.py`) — libera sem toque só
  tarefa `auto` da fila, com CI verde e nada da lista de parada; no resto pergunta. **Nunca
  push na `main` nem `gh pr merge`. Merge na `main` é deploy.**
- Toda sessão que mexe em documentação termina com o bloco **"Atualizar no Project"**: os `.md`
  que mudaram, com o caminho completo.

O ciclo inteiro: `.claude/commands/proxima-tarefa.md` · `claude/orquestracao-e-modelos.md` §10.

### Marca é configuração

O nome provisório da marca é **"Auzza"** (`docs/marca-identidade.md`). **"Pet Hub" segue como
nome interno** — repositório, `pet_hub`, apps, banco, variáveis — e **não é renomeado**. Marca
é configuração (`BRAND` + tokens no `@theme`), **nunca texto fixo em template**.

### Registro obrigatório

Toda funcionalidade adiada e todo insight de expansão vai para o `docs/architecture.md`, com
data. **Recomendação não vira decisão sem ter sido fechada explicitamente.**

## Princípios

`docs/architecture.md` §1 e §4: **leia a seção antes de decidir algo que ela cobre.** Os que mais mudam uma decisão:
adiar a funcionalidade, nunca o espaço no modelo de dados (§1) · parâmetro de regra de negócio é configurável (§4.12) · a
âncora é o que foi combinado (§4.17) · invariante catastrófica vai para o banco (§4.19) · falha silenciosa é pior que
barulhenta (§4.23) · o MVP não tem cobrança avulsa · etapa não fecha sem tela (`docs/arch/telas.md` §17).

## Onde está cada assunto

Ache a seção com Grep e leia só ela; nenhum destes documentos se lê inteiro.

| Assunto | Documento |
|---|---|
| **Produto — o PRD**: quem participa, receita, busca, agendamento, conta, taxi dog, painel, **escopo** (step 2, step 3) | **`docs/produto.md`** |
| Decisões técnicas, boas práticas (§4), escopo datado (§6), pendências (§7), etapas | `docs/architecture.md` |
| Modelo de dados (§3) · concorrência da agenda (§10) | `docs/arch/modelagem-dados.md` · `concorrencia-agenda.md` |
| Dinheiro (§14) · notificações (§15) · segurança/LGPD (§16) · hospedagem (§13) | `docs/arch/financeiro.md` · `motor-notificacoes.md` · `seguranca-lgpd.md` · `hospedagem.md` |
| Roadmap do step 2 · perguntas ao gateway (§9.3) | `docs/arch/roadmap.md` |
| Regras das telas (§17) · mocks e pendências do designer | `docs/arch/telas.md` · `docs/telas.md` e `docs/mocks/` |
| Serviços, portes, pelagens · mensagens e textos | `docs/catalogo-servicos.md` · `docs/notificacoes.md` |
| Cancelamento, retenção · mais de um pet | `docs/cancelamentos.md` · `docs/multiplos-pets.md` |
| Custo da **plataforma** (o do pet shop é `modelagem-dados.md` §3.9) · marca | `docs/custos.md` · `docs/marca-identidade.md` |
| Fila · tarefas feitas · status | `docs/fila.md` · `docs/fila-feitas.md` · `docs/status.md` |
| Orquestração, modelos, merge · ambiente · testar telas | `claude/orquestracao-e-modelos.md` · `ambiente-desenvolvimento.md` · `testar-telas.md` |

## Time

Thábata, Carlos e Rafael.
