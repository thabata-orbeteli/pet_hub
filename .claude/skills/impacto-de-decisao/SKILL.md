---
name: impacto-de-decisao
description: Descobre quais telas, mocks e documentos uma decisão nova afeta. Só analisa e lista — nunca altera arquivo. Use depois de fechar uma decisão com o arquiteto, antes de aplicar qualquer coisa.
---

# Impacto de uma decisão

Recebe uma decisão recém-tomada e responde **uma pergunta só**: o que no
repositório precisa mudar por causa dela.

⚠️ **Esta skill não altera nada.** Não edita arquivo, não cria branch, não
commita, não abre PR, não mexe na `docs/fila.md`. A saída é uma lista para a
Thábata revisar. Quem aplica é outra sessão, depois.

## 1. Onde procurar

Nesta ordem:

| Onde | O que procurar |
|---|---|
| `docs/mocks/*.html` | quadros que mostram o comportamento afetado |
| `docs/mocks/telas.md` | decisões de tela e perguntas abertas |
| `docs/cancelamentos.md`, `docs/catalogo-servicos.md`, `docs/notificacoes.md`, `docs/multiplos-pets.md`, `docs/marca-identidade.md`, `docs/custos.md` | regra de negócio que a decisão contradiz ou completa |
| `docs/architecture.md` e `docs/arch/*.md` | decisão técnica que precisa ser registrada ou revista |
| `docs/status.md`, `docs/fila.md` | tarefa já na fila que a decisão muda ou torna obsoleta |

Nos mocks, o texto que importa não é só a marcação: cada quadro tem um
parágrafo abaixo explicando a decisão, com as referências de seção. **É nesse
parágrafo que a contradição costuma aparecer.**

## 2. Como procurar

Extraia da decisão os termos do domínio e procure **também pelos sinônimos do
projeto**, senão metade das ocorrências escapa:

- vaga · parada · slot · horário
- tutor · cliente · dono
- fornecedor · pet shop · Pet Móvel · van
- taxi dog · busca · leva à loja
- reserva · agendamento
- **não comparecimento** (o projeto **não** usa "no-show")
- step · estágio · etapa · onda (o projeto **não** usa "fase")

## 3. O que reportar

Por arquivo, e só o que a decisão realmente toca:

```
docs/mocks/busca.html
  quadro 11 · "Taxi dog fora do seu bairro. Dá para agendar levando o Thor até lá."
  → a decisão muda o critério: passa a depender de X, não de Y
  → tipo: TEXTO

docs/cancelamentos.md §2.4.3
  "o custo de cada opção aparece antes do clique"
  → CONFLITO: a decisão nova mostra o custo depois
```

Classifique cada item em **um** destes tipos, porque é isso que decide quem
aplica:

| Tipo | Quem aplica |
|---|---|
| `TEXTO` — microcopy, rótulo, mensagem | Claude Code |
| `LAYOUT` — posição, hierarquia, estado visual | chat do designer, com o mock anexado |
| `REGRA` — muda regra de negócio documentada | decisão da Thábata antes de qualquer código |
| `DOC` — só registro, sem mudança de comportamento | Claude Code |

## 4. Além do que a decisão diz

Reporte em seções próprias, separadas da lista:

**Conflitos** — onde a decisão contradiz algo já documentado e decidido. Diga
qual decisão, com a data, e não escolha por conta própria qual vale.

**Lacunas** — tela que deveria refletir a decisão e não tem nada sobre o
assunto. É o que mais escapa, porque busca por palavra não acha ausência:
pense em quais telas do fluxo deveriam falar disso e confira uma por uma.

**Nada a fazer** — se a decisão não afeta nada, diga isso em uma linha. Não
invente trabalho.

## 5. Fechamento

Termine com a contagem por tipo:

```
3 TEXTO · 1 LAYOUT · 0 REGRA · 2 DOC · 1 conflito · 1 lacuna
```

E pergunte se a Thábata quer que você aplique os `TEXTO` e `DOC` agora, numa
branch própria. **Não comece sem a resposta dela.**
