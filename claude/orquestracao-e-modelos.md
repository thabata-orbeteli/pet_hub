# Pet Hub — Orquestração: skills, MCPs, plugins, subagentes e modelos por etapa
 
> Complementa `claude/ambiente-desenvolvimento.md` e fecha o **ponto 10** da agenda de
> decisões (`architecture.md` §11). Escrito em 08/09/2026 · subagentes fechados em 09/09.
 
---
 
## 0. Onde decidir × onde construir — e a correção do teto ✅ *09/09/2026*
 
**A regra do §12 continua valendo, sem mudança: planejar aqui, construir no Claude Code.**
 
⚠️ **Mas o doc de ambiente está errado num ponto.** Lá está escrito que planejar no app
"não pesa na janela do terminal". Isso mistura duas coisas:
 
| | O que é | Compartilhado? |
|---|---|---|
| **Janela de contexto** | o que a sessão está enxergando agora | **não** — cada sessão tem a sua |
| **Teto do plano** | o limite de 5h e o semanal | ⚠️ **sim** — app, desktop e Claude Code bebem do **mesmo pool** |
 
**O ganho de decidir no app permanece intacto:** não sujar a janela do terminal, e não
transformar discussão em migration errada. O que muda é só o **quando** — conversa longa de
arquitetura de manhã reduz o que sobra para o Claude Code às 22h.
 
---
 
## 1. O princípio que decide tudo abaixo
 
**Plugin e skill custam contexto em todo turno** — a descrição de cada skill é injetada
sempre, mesmo sem uso. **MCP custa menos** que parece, porque o Claude Code usa *tool
search*: carrega os nomes e busca a definição sob demanda (foi o que aconteceu com as 45
tools do GitHub).
 
**Regra derivada:** instalar a peça **no início da etapa que a usa** e desinstalar quando a
etapa acabar. Ferramenta permanente é só a que serve em todas as etapas.
 
**Corolário:** a peça de maior retorno não é MCP nem plugin de marketplace — é **skill e
subagente próprios no `.claude/` do repositório**, porque codificam *as suas regras*, que
nenhum pacote genérico conhece.
 
---
 
## 2. Antes de instalar: o que tirar
 
### 2.1 ✅ Os três `voltagent` saem — *09/09/2026*
 
São o marketplace `voltagent-subagents`, que embala o repositório público
**[VoltAgent/awesome-claude-code-subagents](https://github.com/VoltAgent/awesome-claude-code-subagents)**
— 100+ subagentes por **cargo** (`backend-developer`, `frontend-developer`, `qa-expert`),
agrupados em core-development, quality-security e business.
 
**A intenção estava certa — o instrumento é que não serve a este projeto:**
 
| Motivo | Detalhe |
|---|---|
| ⚠️ **Descreve outro stack** | o `backend-developer` deles tem ~2.000 palavras e pressupõe Node 18+, Go, Kafka, Redis, microserviços, p95 sub-100ms. Aqui é **Django 5 monolítico, HTMX, Postgres, `django-q2`** |
| ⚠️ **Sabe menos que o `CLAUDE.md`** | um perfil genérico não sabe que a taxa sai de quem retém, que a vaga do móvel é declarada, que `MovimentoFinanceiro` é append-only |
| **Eixo errado** | cargo só é eixo útil quando são **pessoas diferentes**. Aqui é uma pessoa e um codebase — o eixo é **o que não pode dar errado** (§3.5) |
| **Sobreposição** | `voltagent-qa-sec` duplica `security-guidance` + `pr-review-toolkit` |
| **Risco** | marketplace de terceiro; plugin executa código com os seus privilégios |
 
> ✅ **O que se aproveita deles: a estrutura, não o conteúdo.** Abrir um `.md` do repositório
> e copiar o formato de checklist é útil. Copiar o texto não.
 
**Fica no Claude Code:** `security-guidance`, `commit-commands`, `pr-review-toolkit`,
`superpowers`.
 
### 2.2 App do Claude (claude.ai) — enxugar para dois
 
| Plugin | Decisão |
|---|---|
| `engineering` · `product-management` | **mantém** — usados toda semana |
| `design` | **desliga agora**, religa na **E3** (primeiras telas do cliente) |
| `canva` | **desliga**, religa para o pitch do Sebrae/investidor |
| `figma` | **desliga** — não há arquivo de design, e talvez nunca haja |
| `data` | **desliga**, religa **depois do piloto**, quando houver métrica real |
 
Com seis ligados, você paga por `canva` numa conversa sobre exclusion constraint.
 
---
 
## 3. O que construir no `.claude/` do repositório
 
### 3.1 Skills
 
As três já decididas em `architecture.md` §12.2, mais três que a varredura de 07/09 tornou
óbvias:
 
| Skill / peça | Faz | Etapa |
|---|---|---|
| **Hook de pre-commit** | roda `pytest`, barra commit vermelho | **E0** |
| **`nova-entidade`** | UUID público, UTC, snapshot onde §4.7 manda, três estados onde §4.9 manda | **E1** |
| 🆕 **`revisor-de-migration`** | barra migration destrutiva; confere índice parcial, `DEFERRABLE` e `btree_gist` onde §10.2 exige | **E1** |
| 🆕 **`tarefa-do-worker`** | toda tarefa nova nasce **idempotente, com sinal de vida e alerta de falha** (§4.23) | **E4** |
| 🆕 **`checklist-lgpd`** | §16 — escopo por empresa, o que o `OPERADOR` não vê, anonimização | **E7** |
 
> ⚠️ **`revisor-de-migration` é a que mais se paga.** A regra "nunca aceitar migration sem
> ler" depende de disciplina às 23h de uma terça — que é exatamente quando ela falha.
 
> ⚠️ **Não criar skill para o que o `CLAUDE.md` já resolve.** Skill é **procedimento
> repetido**, não contexto. Contexto duplicado em skill é o mesmo texto pago duas vezes.
 
### 3.2 ✅ Subagentes — por **risco**, não por **cargo** — *09/09/2026*
 
O valor real de um subagente **não é a persona: é o isolamento de contexto.** Ele gasta a
janela dele varrendo o repositório e devolve só a conclusão, sem sujar a sua sessão. É por
isso que eles existem — e é o único motivo que sobrevive a um projeto de uma pessoa só.
 
**Quatro, em `.claude/agents/`, escopo `project` — versionados no Git, revisáveis, seus:**
 
| Subagente | Revisa | Etapa | Modelo |
|---|---|---|---|
| **`revisor-financeiro`** | §14 inteiro — soma zero, idempotência, recomposição do split, reconciliação | **antes da E5** | opus |
| **`revisor-de-agenda`** | §10.2 — exclusion constraint, `DEFERRABLE`, `inicio` × `inicio_previsto`, teto vagas ≤ vans | **E2/E4** | opus |
| **`guarda-de-escopo`** | responde se a tarefa é onda 1, onda 2 ou step 2, **citando o documento** | **E1** | sonnet |
| **`explorador`** | varre o repositório e devolve **só a resposta** | sempre | sonnet/haiku |
 
**O mapeamento dos cargos que você procurava:**
 
```
QA     →  revisor-financeiro + revisor-de-agenda
          (o QA de verdade deste sistema é dinheiro e concorrência)
back   →  não vira agente — é a sessão principal, com o CLAUDE.md
front  →  não vira agente — HTMX + Tailwind; o que falta é decisão de UX,
          e ela vem do plugin `design` no app, na E3
```
 
**Como criar:** `/agents` no Claude Code gera o arquivo, e o insumo é o seu próprio doc —
*"leia `docs/architecture.md` §14 e escreva o subagente que revisa mudança que toca
dinheiro"*. Uma noite de trabalho.
 
---
 
## 4. MCPs — quais, quando, e os que **não** vale instalar
 
| MCP | Etapa | Decisão |
|---|---|---|
| **GitHub** | já | ✅ **mantém** — ⚠️ o PAT expira **~21/11/2026** |
| **Asaas** (`https://docs.asaas.com/mcp`) | **E5** | ✅ **instalar quando o ponto 5 fechar** — é MCP de **documentação**: endpoints, parâmetros e schemas de split e subconta. Antídoto direto contra API inventada. **Desinstalar depois da E5.** ⚠️ Sandbox só, nunca chave de produção |
| **Sentry** | **E6/E7 e piloto** | ✅ instalar quando houver erro real para triar |
| **Neon** | E1 e E5 | ⚠️ **prefira a CLI** — mesma capacidade de branch para testar migration contra dado real (§13.4), sem custo de contexto |
| **Browser (Playwright / Chrome DevTools)** | E3 | ⚠️ **não instalar.** Teste Playwright **no repositório**, rodado por bash. MCP de browser é dos mais caros em token. Exceção: depurar layout que o Claude precisa **ver** |
| **Postgres** | — | ❌ `psql` e `manage.py dbshell` já resolvem |
| **Render** | — | ❌ deploy é do `main` automático (§13.7); log pelo dashboard |
| **Docs de Django/HTMX** | — | ❌ bem representados no treino. O risco alto era o gateway — e ele tem MCP próprio |
 
**Resumo: hoje só o GitHub.** Entra **Asaas na E5** e **Sentry na E6**. Mais nada.
 
---
 
## 5. Modelos por fase
 
### 5.1 A recomendação principal: `opusplan`
 
```
/model opusplan     ← Opus planeja, troca sozinho para Sonnet ao executar
```
 
Casa exatamente com a disciplina de §12.1 ("plan mode antes de executar"): paga Opus onde a
decisão acontece e Sonnet onde é digitação. **Maior economia com o menor sacrifício de
qualidade — padrão do projeto.**
 
### 5.2 A tabela
 
| Etapa / trabalho | Modelo | `/effort` |
|---|---|---|
| **App do Claude** — arquitetura, trade-off, doc | Opus | alto (padrão) |
| **E0** fundação, deploy, CI | Sonnet 5 | `medium` |
| **E1** cadastros e catálogo | Sonnet 5 | `high` |
| ⚠️ **E2** agenda e concorrência | **Opus 5** | `xhigh` |
| **E3** busca e reserva, telas HTMX | Sonnet 5 | `high` |
| **E4** vagas, fila e custos | Sonnet 5 · **Opus no rateio** | `high` |
| ⚠️⚠️ **E5** dinheiro | **Opus 5** | `xhigh` |
| ⚠️ **E6** motor de notificações | **Opus 5** | `xhigh` |
| **E7** endurecimento e LGPD | Opus no isolamento, Sonnet no resto | `high` |
| **Bug que já resistiu a uma tentativa** | Opus | `xhigh` |
| **Subagentes** | `CLAUDE_CODE_SUBAGENT_MODEL=sonnet`; opus nos dois revisores | — |
 
**Por que E2, E5 e E6 são de Opus:** as três têm a mesma assinatura — **erro que não aparece
na tela**. Constraint mal escrita agenda dois banhos na mesma van; split mal recomposto some
com dinheiro de terceiro; varredura não idempotente manda a mesma mensagem quinze vezes. Nas
três, revisar custa mais que gerar — e é o revisor que o Opus melhora.
 
**O resto é CRUD.** Sonnet 5 faz form, template, migration simples e teste sem diferença
perceptível.
 
### 5.3 Intensidade — regra de bolso
 
| Nível | Quando |
|---|---|
| `low` / `medium` | mecânico: renomear, template, migration de um campo |
| `high` | **padrão. Quase tudo** |
| `xhigh` | dinheiro, concorrência, motor de tempo, bug reincidente |
| `max` | **uma sessão só**, quando `xhigh` já falhou |
| `ultracode` | ⚠️ **evitar no Pro** — come o teto |
 
```json
// ~/.claude/settings.json
{
  "model": "opusplan",
  "effortLevel": "high",
  "modelSettings": { "claude-opus-5": { "effortLevel": "xhigh" } }
}
```
 
### 5.4 O que **não** usar
 
- **Fable 5.1** — o mais caro, para raciocínio de fronteira. Seu gargalo é revisão, não
  raciocínio.
- **Contexto de 1M** (`opus[1m]`, `sonnet[1m]`) — no Pro **exige créditos avulsos**, e é o
  oposto de §12.1. Sessão que precisa de 1M devia ter sido três.
---
 
## 6. Pro → Max: quando, e qual
 
**O critério que você já tinha continua certo** — a segunda vez que bater o teto semanal com
trabalho esperando. Some o critério de fase:
 
| | Recomendação |
|---|---|
| **E0 → E4** | **Pro aguenta**, com `opusplan`, Sonnet no grosso, `/clear` entre tarefas |
| ⚠️ **E5 em diante** | **assinar Max 5x ao entrar na E5** — Opus vira o padrão da etapa e as sessões são longas |
| **Max 20x** | ❌ **não.** É para 6+ h/dia ou agentes em paralelo. Com 10–15 h/semana, é capacidade que não cabe na agenda |
 
**A válvula intermediária:** antes de assinar Max, ligar **créditos de uso**
(pay-as-you-go). Estourou numa noite específica, você continua e paga o excedente. **Dois
meses de crédito dizem, com nota fiscal, se o Max se paga** — e é decisão barata de reverter
(§1.1).
 
---
 
## 7. O calendário, numa tela
 
```
AGORA        desinstalar voltagent (3) · enxugar plugins do app para 2
             /model opusplan como padrão · effortLevel no settings.json
 
E0           hook de pre-commit
E1           skills nova-entidade · revisor-de-migration
             subagentes guarda-de-escopo · explorador
E2           subagente revisor-de-agenda
E3           religar o plugin design (telas do cliente)
E4           skill tarefa-do-worker
E5           subagente revisor-financeiro · MCP do Asaas · Opus xhigh
             ↳ ponto de virada para o Max 5x
E6           MCP do Sentry
E7           skill checklist-lgpd
 
⚠️ ~21/11/2026   o PAT do GitHub expira — refazer o MCP
