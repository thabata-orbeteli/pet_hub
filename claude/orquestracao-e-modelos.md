# Pet Hub — Orquestração: hooks, skills, subagentes, MCPs e modelos
 
> Fecha o **ponto 10** da agenda de decisões (`architecture.md` §11).
> Escrito em 08/09/2026 · **executado e revisado em 09/09/2026**.
 
---
 
## 0. Status — o que já está feito ✅ *09/09/2026*
 
| | Situação |
|---|---|
| 3 plugins `voltagent` + marketplace de terceiro | ✅ removidos |
| Plugins do app enxugados para `engineering` + `product-management` | ✅ feito |
| `~/.claude/settings.json` com `opusplan` + `effortLevel` | ✅ aplicado |
| **Os 9 documentos no repositório e no GitHub** | ✅ `thabata-orbeteli/pet_hub` |
| `.gitignore` antes do primeiro código | ✅ feito |
| **Os 8 subagentes em `.claude/agents/`** | ✅ criados e commitados |
 
**Falta:** os 3 hooks (E0) e as 3 skills (E1/E4), que dependem de existir código.
 
---
 
## 1. Onde decidir × onde construir — e a correção do teto
 
**A regra do §12 continua: planejar aqui, construir no Claude Code.**
 
⚠️ **Mas o `ambiente-desenvolvimento.md` erra num ponto.** Lá está escrito que planejar no
app "não pesa na janela do terminal". São duas coisas diferentes:
 
| | O que é | Compartilhado? |
|---|---|---|
| **Janela de contexto** | o que a sessão enxerga agora | **não** — cada sessão tem a sua |
| **Teto do plano** | o limite de 5h e o semanal | ⚠️ **sim** — app e Claude Code, mesmo pool |
 
O ganho de decidir aqui permanece: não sujar a janela do terminal, e não transformar
discussão em migration errada. Muda só o **quando** — conversa longa de manhã reduz o que
sobra para o Claude Code à noite.
 
### 1.1 Onde o plan mode entra
 
```
AQUI (app)      decide O QUÊ e POR QUÊ          → vira parágrafo em docs/
     ↓
CLAUDE CODE
  plan mode     decide COMO, com o código real  → Opus
     ↓ você aprova
  execução      escreve                          → Sonnet
     ↓
  hooks         pytest verde, sem segredo
  revisores     julgam contra o documento
```
 
**Plan mode é o único lugar onde o plano encontra o código que existe.** Daqui eu raciocino
sobre o §14, mas não sei que o `services.py` já tem uma função de recomposição.
 
⚠️ **E é ele que liga o `opusplan`.** Sem plan mode, a sessão fica em Sonnet o tempo todo.
 
---
 
## 2. O princípio: três instrumentos, não um
 
```
SKILL     age ENQUANTO escreve   →  "escreva assim"
AGENTE    age DEPOIS de pronto   →  "isso que você escreveu está errado aqui"
HOOK      age NA PORTA           →  "não passa"
```
 
| | Quando roda | Custo | Use quando |
|---|---|---|---|
| **Hook** | sozinho, sempre | **zero token** | a checagem é mecânica: `pytest`, grep de segredo, lembrete |
| **Skill** | quando o assunto aparece | contexto **todo turno** | é procedimento seguido **enquanto escreve** |
| **Subagente** | você chama | **uma janela por invocação** | precisa de **julgamento contra documento** |
 
> **A regra:** se dá para ser hook, seja hook. Se não, skill. Só vira agente o que exige
> ler um documento e formar juízo.
 
> ⚠️ **O teste de todo agente novo: qual documento ele citaria?** `revisor-financeiro` cita
> o §14. Um "backend-developer" citaria nada — só teria opinião. Foi por isso que os 100
> subagentes por cargo do VoltAgent saíram: **descrevem outro stack e começam frios**, e
> começar frio é vantagem para revisar e defeito para construir.
 
### 2.1 Onde os papéis realmente moram
 
| Papel | Onde existe |
|---|---|
| **PM / Produto** | app (`product-management`) + o `CLAUDE.md`, que é o PRD. Braço no repo: `guarda-de-escopo` |
| **Arquiteto** | as conversas aqui — e o resultado são as 1.919 linhas do `architecture.md` |
| **Backend** | **a sessão principal**, com os docs e as skills. É quem constrói |
| **Frontend** | a mesma sessão — HTMX e Tailwind dentro do Django. UX vem do plugin `design`, na E3 |
| **QA** | hooks + skills + os revisores + TDD do `superpowers`. **Não é uma pessoa, é a rede** |
| **Segurança** | `security-guidance` (OWASP genérico) + `revisor-de-seguranca` (o que só este projeto tem) |
| **DevOps** | §13 fechado; deploy automático do `main` |
 
---
 
## 3. Os 8 subagentes ✅ *fechados em 09/09/2026*
 
Em `.claude/agents/`, escopo do repositório — versionados, revisáveis, e o Carlos e o
Rafael ganham os mesmos revisores.
 
| Agente | Cita | Modelo | Entra |
|---|---|---|---|
| **`revisor-de-codigo`** | **§4** (23 práticas) + convenções Django | sonnet | **E1** |
| **`revisor-de-testes`** | §14.2, §16.1, §10.6, §4.23 | sonnet | **E1** |
| **`revisor-de-seguranca`** | **§16** + §13.7 | opus | **E1** |
| **`guarda-de-escopo`** | escopo, ondas, step 2 | sonnet | **E1** |
| **`explorador`** | — *(isolamento de contexto)* | sonnet | sempre |
| **`revisor-de-agenda`** | §10, §3.5, §4.19, §4.22 | opus | **E2** |
| **`revisor-financeiro`** | §14, §3.6.7, `cancelamentos.md` §3 | opus | **E5** |
| **`revisor-de-notificacoes`** | §15, `notificacoes.md` | sonnet | **E6** |
 
**Desenho comum:** todos são `Read, Grep, Glob` — **nenhum escreve**. Revisor que corrige é
revisor que esconde o próprio achado. Todos mandam **ler o documento** em vez de repetir a
regra: repetir criaria uma segunda fonte da verdade, que envelhece em silêncio.
 
**Formato de resposta fixo:** veredicto · achados com `[arquivo:linha]`, seção violada e
**falha concreta** · e um bloco **NÃO VERIFICADO**. *"Pode ter problema de arredondamento"*
não é achado; *"reserva de R$ 290 com 3 pets deixa 1 centavo órfão"* é.
 
### 3.1 ⚠️ A disciplina de uso importa mais que a lista
 
Com oito, o risco deixa de ser falta de cobertura e passa a ser **gastar oito janelas num
commit de duas linhas**.
 
| Situação | Quem chamar |
|---|---|
| Commit comum | `revisor-de-codigo` + `revisor-de-testes` |
| Toca permissão, dado pessoal ou segredo | **+** `revisor-de-seguranca` |
| Toca agenda, dinheiro ou notificação | **+** o revisor do domínio |
| Tarefa nova, em plan mode | `guarda-de-escopo` **antes** |
 
**Nunca todos.** Dois é o normal; quatro é o pico numa mudança de E5.
 
> ⚠️ **Dois revisores por commit são duas janelas a mais por commit.** É o preço de "tudo
> revisado" — e é o que pode empurrar o Max para antes da E5. Se o teto apertar na E2, é
> isso, e é a rede funcionando.
 
> **Consequência:** com o `revisor-de-codigo` no ar, o `pr-review-toolkit` vira redundante.
> Reavaliar na E2 com dado de uso.
 
---
 
## 4. Hooks e skills — o que falta construir
 
### 4.1 Hooks (E0) — zero token, rodam sempre
 
| Hook | Faz |
|---|---|
| **pre-commit** | roda `pytest`; teste vermelho não commita |
| **grep de segredo** | procura formato de chave no diff (`ghp_`, `github_pat_`, string de conexão) |
| **lembrete de etapa** | ao abrir a sessão, imprime *"E5 → `/model opus` · `/effort xhigh`"* |
 
### 4.2 Skills — "já nasce assim"
 
| Skill | Faz | Etapa |
|---|---|---|
| **`nova-entidade`** | model novo nasce com UUID público, UTC, snapshot (§4.7), três estados (§4.9) | **E1** |
| **`migration-segura`** | migration nasce com índice parcial, `DEFERRABLE`, sem operação destrutiva | **E1** |
| **`tarefa-do-worker`** | tarefa do motor nasce idempotente, com sinal de vida e alerta (§4.23) | **E4** |
 
> ⚠️ **`revisor-de-migration` foi renomeada para `migration-segura`** — ela não revisa, ela
> molda. **Prefixo `revisor-` fica só para agente.**
>
> ⚠️ **`checklist-lgpd` deixou de existir** — foi absorvida pelo `revisor-de-seguranca`.
> LGPD é julgamento sobre o que já existe, não instrução de escrita.
 
---
 
## 5. MCPs — hoje só o GitHub
 
| MCP | Etapa | Decisão |
|---|---|---|
| **GitHub** | já | ✅ ⚠️ o PAT expira **~21/11/2026** |
| **Asaas** (`https://docs.asaas.com/mcp`) | **E5** | ✅ MCP de **documentação** — endpoints e schemas de split e subconta. Antídoto contra API inventada. Desinstalar depois. ⚠️ Sandbox só |
| **Sentry** | **E6** | ✅ quando houver erro real para triar |
| **Neon** | E1/E5 | ⚠️ prefira a **CLI** — mesma capacidade de branch, sem custo de contexto |
| **Browser** | E3 | ⚠️ teste Playwright **no repositório**, não MCP |
| **Postgres · Render · docs de Django** | — | ❌ `psql`, dashboard e o treino já resolvem |
 
---
 
## 6. Modelos e intensidade
 
### 6.1 `opusplan` é o padrão ✅ aplicado
 
```json
// ~/.claude/settings.json
{
  "model": "opusplan",
  "effortLevel": "high",
  "modelSettings": { "claude-opus-5": { "effortLevel": "xhigh" } }
}
```
 
Opus planeja, troca sozinho para Sonnet ao executar. **Não é inteligência — é uma regra
mecânica ligada ao plan mode.** Quem sabe o que é difícil é você.
 
### 6.2 Por etapa
 
| Etapa / trabalho | Modelo | `/effort` |
|---|---|---|
| App do Claude — arquitetura, trade-off, doc | Opus | alto |
| **E0** fundação, deploy, CI | Sonnet 5 | `medium` |
| **E1** cadastros e catálogo | Sonnet 5 | `high` |
| ⚠️ **E2** agenda e concorrência | **Opus 5** | `xhigh` |
| **E3** busca e reserva, telas | Sonnet 5 | `high` |
| **E3.5** telas de busca, carrinho e agenda do dia | Sonnet 5 | `high` |
| **E4** vagas, fila e custos | Sonnet · Opus no rateio | `high` |
| ⚠️⚠️ **E5** dinheiro | **Opus 5** | `xhigh` |
| ⚠️ **E6** motor de notificações | **Opus 5** | `xhigh` |
| **E7** endurecimento e LGPD | Opus no isolamento, Sonnet no resto | `high` |
| Bug que já resistiu a uma tentativa | Opus | `xhigh` |
 
⚠️ **`opusplan` não cobre E2, E5 e E6** — ali o Opus precisa ficar **na execução**, não só
no plano. É `/model opus` explícito, sessão inteira.
 
**Por que essas três:** têm a mesma assinatura — **erro que não aparece na tela**.
Constraint mal escrita agenda dois banhos na mesma van; split mal recomposto some com
dinheiro de terceiro; varredura não idempotente manda a mesma mensagem quinze vezes.
 
### 6.3 Intensidade
 
| Nível | Quando |
|---|---|
| `low` / `medium` | mecânico: renomear, template, migration de um campo |
| `high` | **padrão** |
| `xhigh` | dinheiro, concorrência, motor de tempo, bug reincidente |
| `max` | **uma sessão só**, quando `xhigh` já falhou |
| `ultracode` | ⚠️ evitar no Pro — come o teto |
 
### 6.4 O que não usar
 
**Fable 5.1** (o gargalo é revisão, não raciocínio de fronteira) e **contexto de 1M** (no
Pro exige créditos; sessão que precisa de 1M devia ter sido três).
 
---
 
## 7. Pro → Max
 
| | Recomendação |
|---|---|
| **E0 → E4** | **Pro aguenta**, com `opusplan`, Sonnet no grosso, `/clear` entre tarefas |
| ⚠️ **E5 em diante** | **Max 5x** — Opus vira o padrão da etapa e as sessões são longas |
| **Max 20x** | ❌ é para 6+ h/dia. Com 10–15 h/semana, é capacidade que não cabe na agenda |
 
**Válvula intermediária:** antes de assinar, ligar **créditos de uso**. Dois meses de
excedente dizem com número se o Max se paga — decisão barata de reverter (§1.1).
 
---
 
## 8. ⚠️ Onde o projeto mora
 
**O Pet Hub vive em `~/projetos/pet_hub`, dentro do WSL. O backup é o GitHub.**
 
> ⚠️ **Nada do projeto na pasta `OneDrive - jumplabel.com.br`.** Dois motivos: OneDrive
> sincroniza arquivo a arquivo e corrompe `.git`; e é o **tenant do empregador** — código,
> custo e modelo de receita da Pet Hub lá embaralham a fronteira entre o CLT e a startup.
> ⬜ **Pendente: esvaziar aquela pasta** depois de confirmar que nada exclusivo mora nela.
 
**O Git é a fonte da verdade. O Project é onde a gente discute e escreve.** Decisão fechada
aqui vira commit **na mesma noite** — senão o Claude Code planeja contra documento velho, e
isso é falha silenciosa da família do §4.23: ele não erra, ele acerta a coisa errada.
 
---
 
## 9. O calendário
 
```
✅ FEITO      voltagent fora · plugins do app enxugados · opusplan + effort
              9 documentos no GitHub · .gitignore · 8 subagentes
 
E0            3 hooks: pre-commit · grep de segredo · lembrete de etapa
E1            skills nova-entidade e migration-segura
              (revisor-de-codigo, -testes, -seguranca e guarda-de-escopo já existem)
E2            revisor-de-agenda entra em uso · reavaliar o pr-review-toolkit
E3            religar o plugin design (telas do cliente)
E4            skill tarefa-do-worker
E5            revisor-financeiro em uso · MCP do Asaas · Opus xhigh
              ↳ ponto de virada para o Max 5x
E6            revisor-de-notificacoes em uso · MCP do Sentry
E7            §16 revisado pelo revisor-de-seguranca
 
⚠️ ~21/11/2026   o PAT do GitHub expira — refazer o MCP
⬜ pendente      esvaziar a pasta do OneDrive corporativo