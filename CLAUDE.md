# Pet Hub — Instruções do agente

Este arquivo é lido automaticamente pelo Claude Code (e por qualquer subagente) no início de
cada sessão. Aqui ficam **só as regras do agente e o mapa dos documentos**.

- **O produto inteiro — o PRD — está em `docs/produto.md`.** Regra de negócio, fluxo, tela e
  escopo se conferem lá, nunca de memória.
- **Decisões técnicas** (stack, arquitetura, banco, boas práticas, ordem de construção) ficam em
  `docs/architecture.md`.

## O produto em 5 linhas

1. Marketplace de agendamento de banho e tosa para pets, no modelo iFood/99: a plataforma
   **conecta** tutores a fornecedores; não presta o serviço nem é dona de pet shop.
2. O fornecedor é o **Pet Shop** (fixo, com taxi dog opcional) ou o **Pet Móvel** (a van é o pet
   shop). A **Empresa** é o CNPJ, e pode ter várias unidades.
3. Piloto no ABC (São Bernardo, Santo André, São Caetano). O MVP vai ao ar como **teste não
   oficial**, com Pet Móvel, Pet Shop e taxi dog inteiros.
4. No MVP o tutor paga **Pix antecipado direto ao pet shop**, que confirma; sem gateway e sem
   comissão. O gateway com subconta e split é **step 2**.
5. Banho e tosa é o ponto de partida, não o destino: entidades com nomes **neutros ao tipo de
   serviço**, para caber outras verticais.

Detalhe de cada ponto: `docs/produto.md`.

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
- Testes sempre por **`scripts/testes-da-mudanca.sh`**, não pelo `pytest` direto.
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

## Princípios norteadores

Uma linha cada; o texto inteiro está no `docs/produto.md` (*Princípio norteador*) e no
`docs/architecture.md`.

- **MVP funcional e operável em produção**, com dinheiro real — não protótipo descartável. §1
- **Custo baixo é preferência, não regra**; economia que compromete o futuro é rejeitada;
  trade-off explícito, decisão conversada. §1
- **Adiar a funcionalidade, nunca o espaço no modelo de dados** que ela vai ocupar. §1
- **A prioridade é fazer certo, não fazer rápido** — prazo é consequência, não meta. §1
- **Todo parâmetro de regra de negócio é configurável** — os valores fechados são ponto de
  partida, não constantes. §4.12
- **O MVP não tem cobrança avulsa** — dinheiro novo pedido depois da compra; a regra que
  precisaria disso se resolve sem dinheiro. §6
- **A âncora é o que foi combinado**, nunca o estado atual da operação. §4.17
- **A expectativa nasce certa** — nunca mostrar um número que vai mudar. §4.18
- **Invariante catastrófica vai para o banco; julgamento operacional vira alerta.** §4.19
- **Número que alguém vai agir em cima diz o que decide.** §4.20
- **Modelar a decisão que o operador já toma**, e não pedir o que ele ainda não pensou. §4.21
- **Capacidade só é derivada quando o sistema enxerga todo o tempo que ela consome.** §4.22
- **Falha silenciosa é pior que falha barulhenta** — reconciliação ativa. §4.23
- **Regra de interface não é testável por `pytest`** — por isso etapa não fecha sem tela.
  `docs/arch/telas.md` §17

## Onde está cada assunto

| Assunto | Documento |
|---|---|
| **Produto — o PRD** | **`docs/produto.md`** |
| ↳ quem participa · Empresa, unidade e van | *Quem participa* |
| ↳ Pix do MVP · gateway do step 2 · quem paga a taxa | *Modelo de receita* |
| ↳ busca, ordenação, região, endereço | *Busca, região e endereço* |
| ↳ carrinho, horário, múltiplos pets, antecedência | *Fluxo de agendamento (cliente)* · *Múltiplos pets* |
| ↳ conta do tutor · cadastro do pet · `IDOSO` | *Conta do tutor* · *Cadastro do pet* |
| ↳ retenção, não comparecimento, atraso, pedido de remarcação | *Cancelamento, ausência e atraso* |
| ↳ régua de mensagens, N3, WhatsApp | *Notificações* |
| ↳ taxi dog · vagas, cidades e a fila do móvel | *Taxi dog (MVP)* · *Fornecedor móvel* |
| ↳ avaliação · painel · custos e resultado | *Avaliação pós-serviço* · *Painel do pet shop* |
| ↳ hospedagem em uma tabela | *Infraestrutura — o essencial* |
| ↳ **escopo**: step 2, step 3, pendências | *Fora do escopo do MVP (step 2)* · *Step 3* · *Pendências em aberto* |
| Decisões técnicas, boas práticas (§4), escopo datado (§6), pendências com gatilho (§7), ordem de construção E0–E7 | `docs/architecture.md` |
| Modelo de dados | `docs/arch/modelagem-dados.md` §3 |
| Concorrência da agenda | `docs/arch/concorrencia-agenda.md` |
| Dinheiro (§14) · motor de notificações (§15) · segurança/LGPD (§16) · hospedagem (§13) | `docs/arch/financeiro.md` · `docs/arch/motor-notificacoes.md` · `docs/arch/seguranca-lgpd.md` · `docs/arch/hospedagem.md` |
| Roadmap do step 2 · perguntas ao gateway (§9.3) | `docs/arch/roadmap.md` |
| Regras das telas (§17) · o que vai ao ar (§17.11.4) | `docs/arch/telas.md` |
| Mocks de tela · pendências para o designer | `docs/telas.md` · `docs/mocks/` |
| Serviços, portes, pelagens, condições do pet | `docs/catalogo-servicos.md` |
| Régua de mensagens, janela de silêncio, textos | `docs/notificacoes.md` |
| Cancelamento pelos dois lados, retenção, confiabilidade | `docs/cancelamentos.md` |
| Mais de um pet numa reserva | `docs/multiplos-pets.md` |
| **Custo da plataforma** (infra, gateway, WhatsApp, legal, tributário) | `docs/custos.md` |
| Marca, tokens visuais, os dois registros (tutor × balcão) | `docs/marca-identidade.md` |
| Fila de tarefas · tarefas feitas · status | `docs/fila.md` · `docs/fila-feitas.md` · `docs/status.md` |
| Orquestração, modelos, lista de parada, merge | `claude/orquestracao-e-modelos.md` |
| Ambiente de desenvolvimento · testar telas | `claude/ambiente-desenvolvimento.md` · `claude/testar-telas.md` |

> ⚠️ **`custos.md` é o custo da Pet Hub, não o do pet shop.** O custo do fornecedor é uma
> **funcionalidade do produto** — a área de custos do painel (`docs/arch/modelagem-dados.md` §3.9).

## Time

Thábata, Carlos e Rafael.
