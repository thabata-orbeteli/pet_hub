# Tarefa: dividir o `docs/architecture.md`

> Prompt para o Claude Code. **Rodar em plan mode.** São **duas etapas e dois commits**
> no mesmo PR. Não começar a etapa 2 antes da etapa 1 estar verificada.
> Commit só de documento, então o pre-commit pula o pytest — mas o grep de segredo
> e o ruff rodam.

---

## Por que

O `docs/architecture.md` tem **4.124 linhas / ~285 KB / ~75 mil tokens** (medido em
22/11/2026). O cabeçalho dele manda toda sessão do Claude Code lê-lo inteiro antes de
escrever código. É o maior custo fixo de contexto do projeto — 29 vezes mais que todas
as skills e plugins somados.

Objetivo: derrubar o núcleo para ~650 linhas, com o resto lido **sob demanda**.

---

## Regra de ouro

**Mover texto, nunca reescrever.** Este é um recorte mecânico. O conteúdo das seções é
resultado de três meses de decisão e vai para os arquivos novos **byte a byte**,
incluindo tabelas, avisos `⚠️`, marcas `✅`, datas, notas e texto riscado (`~~...~~`).

**Não** resuma. **Não** "melhore a redação". **Não** reorganize dentro da seção.
**Não** corrija o que parecer inconsistente — se achar inconsistência, anote no PR e
deixe o texto como está.

A única edição de texto permitida é a da **etapa 2**, e só no prefixo de arquivo das
referências. Nunca no número da seção.

---

## O número da seção nunca muda

⚠️ **Regra absoluta das duas etapas.**

§3 continua sendo §3 mesmo morando em outro arquivo. O que muda na etapa 2 é só **em
qual arquivo** a referência diz que a seção está.

| Seção | Destino |
|---|---|
| §1, §2, §4, §5, §6, §7, §11, §12 | fica em `docs/architecture.md` |
| §3 | `docs/arch/modelagem-dados.md` |
| §8, §9 | `docs/arch/roadmap.md` |
| §10 | `docs/arch/concorrencia-agenda.md` |
| §13 | `docs/arch/hospedagem.md` |
| §14 | `docs/arch/financeiro.md` |
| §15 | `docs/arch/motor-notificacoes.md` |
| §16 | `docs/arch/seguranca-lgpd.md` |
| §17 | `docs/arch/telas.md` |

Esta tabela é a fonte da verdade das duas etapas.

---

# ETAPA 1 — o recorte

## Inventário, antes de tocar em nada

Rode e **guarde a saída no PR** — ela é a base de comparação das duas etapas:

```bash
wc -l docs/architecture.md
grep -rno "§[0-9][0-9.]*" docs/ claude/ CLAUDE.md | sort | uniq -c | sort -rn
grep -rn "§[0-9]" docs/ claude/ CLAUDE.md | wc -l
```

## O que fica no `architecture.md`

Nesta ordem:

1. `# Pet Hub — Arquitetura Técnica` e todo o bloco de cabeçalho
   ("Como este documento funciona", vocabulário, tabela de documentos de regra de
   negócio, "Última atualização")
2. **O mapa de seções** e **a regra de crescimento** (modelos abaixo), inseridos
   depois do cabeçalho, antes da §1
3. §1 Princípio norteador
4. §2 Ponto 1 — Stack
5. §4 Boas práticas obrigatórias
6. §5 Sequenciamento web → app nativo
7. §6 Escopo do MVP — decisões tomadas
8. §7 Pendências com gatilho
9. §11 Agenda de decisões
10. §12 Protocolo: onde decidir, onde construir

**§4 fica porque rege cada linha de código escrita.** §6, §7, §11 e §12 ficam porque
são curtos e consultados o tempo todo.

## O que sai para `docs/arch/`

| Arquivo novo | Seção | Linhas aprox. |
|---|---|---|
| `docs/arch/modelagem-dados.md` | §3 | 1.585 |
| `docs/arch/telas.md` | §17 | 774 |
| `docs/arch/concorrencia-agenda.md` | §10 | 304 |
| `docs/arch/roadmap.md` | §8 **e** §9 | 243 |
| `docs/arch/hospedagem.md` | §13 | 208 |
| `docs/arch/financeiro.md` | §14 | 190 |
| `docs/arch/seguranca-lgpd.md` | §16 | 105 |
| `docs/arch/motor-notificacoes.md` | §15 | 66 |

Cada arquivo novo abre com três linhas antes do cabeçalho da seção:

```markdown
> Recortado de `docs/architecture.md` em 22/11/2026. A numeração da seção é a
> original e **não muda**.
> Negócio e produto: `CLAUDE.md`. Núcleo técnico: `docs/architecture.md`.
```

## O mapa a inserir no `architecture.md`

```markdown
## Onde está cada decisão

Leia **este arquivo inteiro** antes de escrever código. Depois leia **apenas** o
arquivo da área que vai tocar.

| Vou mexer em | Leia também | Seção |
|---|---|---|
| models, migrations, schema | `docs/arch/modelagem-dados.md` | §3 |
| templates, views, HTMX, CSS | `docs/arch/telas.md` | §17 |
| agenda, reserva, slot, vaga, fila | `docs/arch/concorrencia-agenda.md` | §10 |
| deploy, settings, Render, Neon, Sentry | `docs/arch/hospedagem.md` | §13 |
| repasse, comissão, carteira, movimento | `docs/arch/financeiro.md` | §14 |
| worker, mensagem, régua de notificação | `docs/arch/motor-notificacoes.md` | §15 |
| auth, permissão, isolamento, dado pessoal | `docs/arch/seguranca-lgpd.md` | §16 |
| planejar step 2 / step 3 | `docs/arch/roadmap.md` | §8, §9 |

**A numeração das seções não mudou com o recorte.** O §13 continua sendo §13 — só
mora em `docs/arch/hospedagem.md`.

**Regra:** cada decisão vive em **um** arquivo só. Se precisar aparecer em dois
lugares, um deles é ponteiro, não cópia.
```

## O segundo bloco a inserir: onde entra decisão nova

Logo depois do mapa. **Sem isso o arquivo volta a 4 mil linhas em três meses.**

```markdown
## Onde entra decisão nova

Decisão nova vai para **o arquivo da área dela**, na tabela acima — não para este
arquivo. Este é o núcleo: só princípio, stack, boas práticas, escopo, pendência
com gatilho e protocolo.

Se a decisão não couber em nenhum arquivo da tabela, isso é sinal de área nova:
crie um arquivo em `docs/arch/` com o próximo número de seção livre e acrescente
uma linha na tabela. Na coluna da esquerda escreva **as palavras que alguém usa
quando vai mexer naquilo** (`models, migrations, schema`), não o nome do assunto
(`Modelagem de dados`) — é isso que faz o roteamento funcionar.

⚠️ **Se este arquivo passar de ~800 linhas, entrou algo que não é núcleo.**
Este documento já chegou a 4.124 linhas e ~75 mil tokens, lidos por toda sessão
antes de qualquer código — era o maior custo fixo de contexto do projeto.
```

## Verificação da etapa 1

**1. Nada se perdeu:**

```bash
wc -l docs/architecture.md docs/arch/*.md
```

A soma tem de ser **maior** que 4.124 (os cabeçalhos novos e o mapa somam linhas).
Se vier **menor**, texto foi perdido — pare e investigue.

**2. Nenhuma seção sumiu nem duplicou:**

```bash
grep -rn "^## " docs/architecture.md docs/arch/*.md
```

§1 a §17 exatamente uma vez cada, sem buraco e sem repetição.

**3. Recorte literal.** Para cada arquivo novo, confirme contra
`git show HEAD:docs/architecture.md` que o conteúdo é cópia exata.

**Commit 1:** `docs: divide architecture.md em núcleo + docs/arch/`

---

# ETAPA 2 — as referências

Só começar com a etapa 1 verificada e commitada.

## O caso fácil

Referência que já traz o arquivo:

```
architecture.md §13.8   →   docs/arch/hospedagem.md §13.8
architecture.md §9.3    →   docs/arch/roadmap.md §9.3
architecture.md §4      →   fica como está (§4 não saiu)
```

Troca **só o nome do arquivo**, pela tabela de destino lá de cima. Número intacto.

## ⚠️ O caso difícil: referência sem nome de arquivo

Pelo repositório existem referências que dizem só `§16.4`, `§14.2`, `§3.5–3.7`, `§12.1`,
sem citar arquivo — porque, quando foram escritas, o arquivo era óbvio pelo contexto.
**Depois do recorte, deixa de ser.**

Cada uma dessas precisa de julgamento:

1. **Identifique o documento onde a referência está.**
2. **Descubra a que seção ela aponta** — pelo número e pelo assunto do parágrafo ao redor.
3. **Se a seção está no mesmo arquivo que a referência**, deixe como está.
4. **Se está em outro arquivo**, acrescente o prefixo: `§16.4` → `docs/arch/seguranca-lgpd.md §16.4`.

⚠️ **Atenção redobrada dentro dos arquivos recortados.** Um `§4` que estava no meio do
§3 era referência interna ao mesmo arquivo; agora o §3 mora em `modelagem-dados.md` e o
§4 ficou no `architecture.md`. Essas viram `architecture.md §4`. Vale a volta também:
um `§13.8` citado dentro do §14 agora é `docs/arch/hospedagem.md §13.8`.

⚠️ **Cuidado com falso positivo.** Nem todo `§` do repositório aponta para o
`architecture.md`. Pode haver referência interna de `cancelamentos.md`,
`catalogo-servicos.md`, `notificacoes.md`, `marca-identidade.md` e
`orquestracao-e-modelos.md` para as próprias seções deles. **Essas não se tocam.**
Na dúvida sobre a qual documento uma referência aponta, **não altere** e liste no PR
para decisão humana.

## Como fazer, não como não fazer

- **Nada de `sed` cego no repositório inteiro.** Vá arquivo por arquivo, decidindo
  referência por referência.
- **Nenhuma outra palavra do texto muda.** A etapa 2 só acrescenta ou troca prefixo
  de arquivo.

## Verificação da etapa 2

**1. A contagem de referências é idêntica à do inventário inicial.** Nenhuma criada,
nenhuma apagada:

```bash
grep -rno "§[0-9][0-9.]*" docs/ claude/ CLAUDE.md | sort | uniq -c | sort -rn
```

Compare com a saída guardada na etapa 1. **Tem de ser igual.**

**2. Toda referência com arquivo aponta para um arquivo que tem aquela seção.**
Para cada par `<arquivo> §N`, confirme que `<arquivo>` contém um cabeçalho `## N.`.
Liste no PR qualquer par que falhe.

**3. Nenhuma referência sobrou apontando para `architecture.md` numa seção que saiu:**

```bash
grep -rn "architecture\.md §\(3\|8\|9\|10\|13\|14\|15\|16\|17\)" docs/ claude/ CLAUDE.md
```

**Tem de voltar vazio.**

**4. Lista no PR** de toda referência sem arquivo que você decidiu **não** alterar, com
o motivo — é onde um erro de julgamento se esconde.

**Commit 2:** `docs: atualiza referências cruzadas para docs/arch/`

---

## O que NÃO fazer em nenhuma das etapas

- ❌ Editar código, teste, `CLAUDE.md` ou qualquer coisa fora de `docs/` e `claude/`.
- ❌ Resumir, condensar ou "limpar" o histórico de revisões dentro das seções.
- ❌ Criar um `arch/historico.md` — tentador, mas exige julgamento sobre o que é
  histórico e o que é decisão vigente. Tarefa própria, depois.
- ❌ Renumerar qualquer seção.
- ❌ `sed` em lote nas referências.

---

## Entrega

- Branch: `docs/divide-architecture`
- Dois commits, na ordem acima
- PR com as verificações das duas etapas na descrição, incluindo as contagens
  antes/depois e a lista do item 4 da etapa 2
- Só documento, então o pre-commit pula o pytest. **Se o pytest rodar, algo fora de
  `docs/`/`claude/` entrou no stage — confira antes de seguir.**
