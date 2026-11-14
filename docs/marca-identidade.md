# Marca e identidade visual — MVP

> Documento de **marca do MVP**. Nome, paleta, tipografia, tom de voz e microcopy que o front
> usa enquanto a marca definitiva não é fechada. Fonte da verdade dos **tokens visuais** e da
> **microcopy de tela** (os textos de WhatsApp continuam em `docs/notificacoes.md` — tela e
> mensagem precisam dizer a mesma coisa).
>
> **Última atualização:** 14/11/2026 — motivo do atraso decidido com o arquiteto (§6.4, §7).

---

## 1. Nome — provisório ✅ *decidido em 14/11/2026*

**Nome de trabalho do MVP: Auzza.** Substitui "Pet Hub" como nome de marca. O nome interno
do código (`pet_hub`, apps, banco, variáveis) **não muda**.

> ⚠️ **Nome e slogan serão 100% decididos antes do lançamento na web** — e antes de
> qualquer contato com pet shop ou tutor real no piloto, porque o nome que eles veem gruda.
> Ajuste posterior com equipe de marketing é esperado.

| | |
|---|---|
| Escrita no texto | **Auzza** |
| Slug, domínio, @ | `auzza` |
| Gênero | **feminino** — "agende **na** Auzza", "**a** Auzza confirmou" |

**Por que Auzza:** tem o "au" do latido escondido (que também está no "miau" — serve para
cão e gato); o ZZ dá elegância de marca (inspiração Arezzo); leitura única em português;
funciona em escala nacional e para várias classes; sem colisão aparente no setor pet
brasileiro nas buscas feitas em 11/2026. **Finalistas reserva:** Uau, Auvvi, Ozzo, Aupia.

**Pendências com gatilho:** checar INPI (classes 44, 35, 42, 9), registro.br e @ antes de
fechar · pedido no INPI assim que o nome fechar (G16 de `architecture.md`).

---

## 2. Regra de ouro para o código

**Marca é configuração, nunca texto fixo.**

```python
# settings.py + context processor
BRAND = {
    "name": "Auzza",
    "tagline": "Fácil de agendar. Fácil de confiar.",   # provisório (§5.1)
    "support_whatsapp": "",
}
```

- Nenhum template escreve o nome à mão — sempre `{{ BRAND.name }}`.
- Nenhum hex nem classe de cor crua (`teal-700`) nos templates — sempre o token.
- Logo é **um arquivo só** em `static/`.
- Valores de regra na microcopy (minutos, percentuais, horas) vêm de `nucleo/parametros.py`,
  nunca escritos no texto (§4.12 de `architecture.md`).

Trocar a marca depois = editar `BRAND` + os valores do `@theme` + o arquivo do logo.

---

## 3. Direção visual — Água profunda ✅ *escolhida em 14/11/2026*

Calma, limpa, confiável; conversa com o banho sem ser literal. **Fugiu-se do roxo** de
propósito: é a cor da Petlove, principal concorrente.

Base da escolha (não é ciência exata): tons frios e escuros tendem a ser associados a
competência e confiança na literatura de marca (Labrecque & Milne, 2012); o que a pesquisa
sustenta é o **encaixe com a personalidade** da marca, não o hex exato. Validar com
usuários reais depois do MVP.

### 3.1 Tokens (Tailwind v4, `@theme` no CSS principal)

```css
@theme {
  /* Marca */
  --color-brand-primary: #0E5A5C;
  --color-brand-primary-hover: #0A4547;
  --color-brand-primary-fg: #FFFFFF;
  --color-brand-accent: #F2A93B;     /* só destaques pontuais */
  --color-brand-accent-fg: #3A2600;  /* texto sobre o accent */

  /* Superfícies e texto */
  --color-surface: #F7F6F2;
  --color-surface-raised: #FFFFFF;
  --color-border: #E4E2DC;
  --color-text-main: #17201F;
  --color-text-muted: #55605E;

  /* Status: mesmo significado no tutor e no balcão */
  --color-success: #1E7F4F;  --color-success-bg: #E9F4EE;
  --color-warning: #B26A00;  --color-warning-bg: #FDF1DD;
  --color-danger:  #B3261E;  --color-danger-bg:  #FCEBEA;

  /* Tipografia */
  --font-display: "Manrope", sans-serif;
  --font-body: "Inter", sans-serif;
}
```

### 3.2 Fontes

`https://fonts.googleapis.com/css2?family=Manrope:wght@600;700&family=Inter:wght@400;500;600&display=swap`

Manrope nos títulos e no logo; Inter no texto e na interface.

### 3.3 Escala de tipografia

| Superfície | Escala (px) | Corpo |
|---|---|---|
| App do tutor | 12 · 14 · **16** · 18 · 22 · 28 | 16 |
| Balcão do pet shop | 16 · **20** · 24 · 32 | 20 — horário e nome do pet ≥ 24 |

### 3.4 Espaçamento e toque

Escala padrão do Tailwind (múltiplos de 4px). Alvo de toque mínimo: **48px no tutor**,
**56px no balcão** (mão molhada, luva).

### 3.5 Logo (provisório)

"auzza" em minúsculas, Manrope 700, cor `brand-primary`, com os **dois Z desenhados como
ondas d'água**. O "zz" ondulado sozinho é o ícone do app. Sem pegada de cachorro, sem
tipografia arredondada infantil, sem pastel.

---

## 4. Regras de interface

1. **Status sempre com ícone + palavra**, nunca só cor.
2. **"No banho" / em atendimento usa `brand-primary`**; verde fica reservado para
   "pronto / confirmado".
3. `brand-accent` (âmbar) **nunca** como fundo de texto branco — só com `brand-accent-fg`.
4. **A mesma cor sempre significa a mesma coisa** nos dois registros.

### 4.1 Dois registros da mesma marca

| | App do tutor | Tela do balcão |
|---|---|---|
| **Igual** | logo, paleta, fontes, significado das cores, tom de voz | (o mesmo) |
| Fundo | claro, arejado, com foto/inicial do pet | claro, alto contraste |
| Texto | 16px no corpo | ≥ 20px; horário e pet ≥ 24px |
| Toque | 48px, ação principal embaixo (uma mão) | ≥ 56px, espaçado |
| Status | suave, com texto explicativo | blocos sólidos com ícone + palavra |
| Densidade | uma decisão por tela | o dia inteiro visível sem rolar |
| Tom | acolhedor, tranquilizador | direto, ferramenta de trabalho |

---

## 5. Slogan e tom de voz

### 5.1 Slogan — provisório ✅ *decidido em 14/11/2026*

**"Fácil de agendar. Fácil de confiar."**

Junta as duas promessas centrais — praticidade e confiança — numa estrutura repetida, que
gruda. Não promete que a Auzza executa o serviço (quem presta é o pet shop).

Frase de apoio (tela de confirmação, e-mails): **"Pode relaxar. Seu pet está em boas
mãos."**

> ⚠️ Evitar "a gente cuida" e "cuidado garantido": a frase não pode prometer o que a
> plataforma não executa.
>
> Descartados em 14/11/2026: "Agendou, cuidou, relaxou." · "Cuidado que dá pra confiar."
> Reservas: "Marcou, sossegou." · "Agendou, relaxou."

### 5.2 Tom de voz ✅ *aprovado em 14/11/2026*

| Atributo | O que vira na escrita |
|---|---|
| **Calmo** | Nunca alarmista. Sem ponto de exclamação em alerta nem em dinheiro. Problema vem com a solução na mesma frase. |
| **Claro** | Diz o que aconteceu e o que fazer. Dinheiro sempre com valor em R$ e o que ele é. Horário em faixa ("entre 10h e 10h10"), nunca minuto cravado (§4.18). |
| **Cuidadoso** | O pet sempre pelo nome ("o banho do Thor"). Nada de "seu filho de quatro patas". **O artigo vem do cadastro** *(14/11/2026)*: com sexo informado, artigo ("o banho da Lulu"); sem sexo, sem artigo ("o banho de Mel") — nunca um palpite. Tabela em §5.2.1. |
| **Respeitoso com os dois lados** | Quando o tutor perde dinheiro, explica que o pet shop reservou o horário. Nunca soa como punição. |
| **Direto no balcão** | No painel do pet shop, uma ou duas palavras por status, sem frase. **Sem exceção** *(14/11/2026)* — vale também para a confirmação do cliente (§7.2). |

#### 5.2.1 O artigo do pet ✅ *14/11/2026*

O artigo sai de `Pet.sexo` (`architecture.md` §3.3), que é **opcional**. Sem sexo, o texto fica
**sem artigo** — nunca um palpite.

| `Pet.sexo` | Com "de" | Exemplo | Botão |
|---|---|---|---|
| `MACHO` | **do** | "o banho do Thor" | "Só o Thor" |
| `FEMEA` | **da** | "o banho da Lulu" | "Só a Lulu" |
| não informado | **de** | "o banho de Mel" | "Só Mel" |

**Rótulo curto, sem artigo:** *"Subtotal · Mel"*.

Nos templates do WhatsApp o artigo vai **dentro** da variável — `notificacoes.md` §10 (N10).

---

## 6. Microcopy — app do tutor

Valores entre chaves vêm dos parâmetros do sistema, nunca fixos no texto.

### 6.1 Agendar ✅ *14/11/2026*

| Estado | Texto |
|---|---|
| Antes de escolher o horário | "Escolher horário" |
| Tudo escolhido | **"Confirmar agendamento"** |
| Carregando | "Reservando…" |

⚠️ **O total aparece logo acima do botão, e embaixo dele a linha:** *"Pagamento por Pix ou
cartão na próxima etapa."* O botão é leve, mas o tutor precisa saber que o próximo passo é
pagar — senão desconfia.

### 6.2 Pagamento e confirmação

| Momento | Texto |
|---|---|
| Pix pendente | "Pague o Pix em até {minutos} min para garantir o horário. Depois disso, ele volta a ficar livre." |
| Confirmado | Título: **"Tudo certo, o banho do {pet} está confirmado"**. Corpo: "{dia}, entre {hora_inicio} e {hora_fim} · {pet_shop}. Você recebe um lembrete na véspera." |
| Erro de pagamento | "O pagamento não passou e nada foi cobrado. Confira os dados do cartão ou pague com Pix. Seu horário fica reservado por mais {minutos} min." |
| Horário ocupado (§10.6) | "Esse horário acabou de ser ocupado. Escolha outro." |

### 6.3 Cancelamento

| Momento | Texto |
|---|---|
| Sem custo | "Você pode cancelar sem custo até {data_limite}." |
| Com retenção | Título: **"Cancelar o banho do {pet}?"** Corpo: "Faltam menos de {horas} horas. Se cancelar agora, {percentual}% do valor (R$ {retido}) fica com o pet shop, que reservou esse horário para vocês. R$ {estorno} voltam para você." Botões: **"Manter agendamento"** (principal) · "Cancelar mesmo assim" |

### 6.4 Atraso — com o motivo ✅ *decidido com o arquiteto em 14/11/2026*

O texto é escolhido pelo sistema, nesta ordem: **trânsito confirmado → motivo deduzido →
genérico.** Ninguém escolhe o texto à mão.

| Situação | Quando sai | Texto |
|---|---|---|
| Atendimento anterior demorou | **deduzido:** o atendimento anterior da mesma van ainda está em andamento além do previsto | "O atendimento anterior levou mais tempo que o previsto. Nova previsão para o {pet}: entre {hora_inicio} e {hora_fim}. Avisamos de novo se mudar." |
| Trânsito — van | **declarado + medido:** o operador ligou "Trânsito pesado hoje" **e** o tempo desde a conclusão do cliente anterior passou do deslocamento médio do fornecedor | "A equipe pegou trânsito a caminho de vocês. Nova previsão: entre {hora_inicio} e {hora_fim}." |
| Trânsito — motorista do taxi dog (onda 1 desde 14/11/2026) | mesma regra da van | "{motorista} pegou trânsito no caminho. Nova previsão de busca: entre {hora_inicio} e {hora_fim}." |
| A caminho | **deduzido:** o anterior já foi concluído e a van não chegou — sem trânsito declarado, ou com trânsito declarado que a medição não confirmou | "A equipe já está a caminho de vocês. Nova previsão: entre {hora_inicio} e {hora_fim}." |
| Sem motivo (**padrão**) | nenhum dos casos acima — ex.: o primeiro cliente do dia, que não tem medição | "A equipe está um pouco atrasada. Nova previsão: entre {hora_inicio} e {hora_fim}." |
| Atraso longo | passou de {limite} | "O atraso passou de {limite}. Você pode esperar ou cancelar sem custo." Botões: "Vou esperar" · "Cancelar sem custo" |

> **Regras que acompanham a decisão** (detalhe técnico em `notificacoes.md` e
> `architecture.md`):
>
> - **"Trânsito" só aparece quando a declaração e a medição concordam.** O botão sozinho
>   não basta; o relógio confirma. O estimado é o **deslocamento médio** declarado pelo
>   fornecedor no MVP → a **média real** depois de ~3 meses de dados (G12) → **GPS com
>   trânsito ao vivo** no step 2, junto com o app nativo.
> - **O motivo muda só o texto.** Não muda o direito de cancelar sem custo no atraso longo,
>   não muda estorno nem as métricas do pet shop — mesmo com chuva, o tutor também não teve
>   culpa.
> - **Os limites de aviso continuam:** nada abaixo de 20 min de atraso; depois, um aviso a
>   cada +30 min.
> - ⚠️ **O texto "A equipe está no trânsito a caminho de vocês" foi trocado** por duas
>   linhas — "pegou trânsito" (confirmado) e "já está a caminho" (deduzido) —, porque
>   afirmava trânsito sem ninguém ter informado.

### 6.5 Estado vazio

| Tela | Texto |
|---|---|
| Lista de pets | Título: **"Cadastre seu primeiro pet"**. Corpo: "Com o peso e a pelagem, a gente mostra o preço certo de cada serviço." Botão: "Cadastrar pet" |

### 6.6 Busca ✅ *14/11/2026*

Regra completa em `architecture.md` §3.8.6 e §17.11.1.

- **Os tipos se chamam sempre "Pet Shop" e "Pet Móvel"**, em todas as telas. **Nunca "loja".**
- **Filtro de tipo:** "Todos" · "Pet Shop" · "Pet Móvel" · "Oferece taxi dog" — só aparece
  quando a região tem 2 ou mais tipos.
- **Cartão sem km no piloto:** o Pet Shop mostra o **bairro**; o Pet Móvel, *"vai até você"*.
- **Taxi dog no cartão:** *"busca no seu bairro"* ou *"Taxi dog fora do seu bairro"*.
- **Próxima vaga sem faixa:** *"próxima vaga: terça, 14h"* — é disponibilidade, não horário
  prometido.
- **Preço só com pet e serviços escolhidos.** Sem eles, o cartão sai sem preço — nada de
  "a partir de".
- **Sem resultado, a tela não afirma o motivo** — nada de *"porte e pelagem"*: a busca não sabe
  qual condição eliminou cada pet shop.

### 6.7 Carrinho ✅ *14/11/2026*

Regra completa em `architecture.md` §17.11.2 e `catalogo-servicos.md` §6.2.

| Situação | Texto |
|---|---|
| Observação repetida | **"↩ Repetido do último atendimento. Confira antes de seguir."** |
| Serviço bloqueado ou indisponível | em cinza, no fim da lista, com o **motivo** — o da plataforma (`AplicabilidadeServico.motivo`) ou *"não faz para esse perfil"* |
| Subtotal por pet | **"Subtotal · Mel"** (§5.2.1) |
| Taxi dog incluso | **"Incluso"**, nunca "R$ 0,00" |
| Taxi dog fora do bairro | *"Taxi dog fora do seu bairro"* |

O prazo de cancelamento sem custo aparece **por pet**, antes de pagar (§6.3, *"Você pode
cancelar sem custo até {data_limite}."*).

### 6.8 Escolher horário ✅ *14/11/2026*

- **Horário em faixa de ~10 min** — *"entre 10h e 10h10"* (`architecture.md` §4.18).
- **Faixa de dias rolável**, e o **dia escolhido fica sempre visível**.

---

## 7. Microcopy — balcão do pet shop

Status, sempre com ícone ao lado: **Aguardando · Chegou · No banho · Pronto · Atrasado ·
Não compareceu**.

### 7.1 Atraso no trajeto ✅ *14/11/2026*

Na tela da van (e, no fluxo do motorista do taxi dog — onda 1 desde 14/11/2026 —, ao lado de "A caminho"):

| Controle | Texto | Observação |
|---|---|---|
| Liga/desliga, uma vez por dia | **"Trânsito pesado hoje"** · ligado: *"Ligado. Se a van atrasar no trajeto, os clientes serão avisados de trânsito."* | vale só para o dia; desliga sozinho à meia-noite |
| Ajuste da previsão do próximo cliente | **"Vai atrasar no trajeto?"** `[ +15 min ]` `[ +30 min ]` `[ +45 min ]` | muda só a previsão, nunca o horário combinado |
| Linha de apoio, sempre visível | *"Toque antes de sair ou com a van parada."* | ninguém deve mexer no celular dirigindo |

### 7.2 Agenda do dia ✅ *14/11/2026*

Regra completa em `architecture.md` §17.11.5. Na E3.5 é **só leitura** e atualiza sozinha a
cada 60 s.

| O quê | Texto | Quando |
|---|---|---|
| Confirmação | **Confirmado** | o cliente respondeu que vai |
| Confirmação | **Não confirmado** | o lembrete foi enviado e o prazo para responder ainda não acabou |
| Confirmação | **Sem resposta** | o prazo acabou e o cliente não respondeu |
| Pagamento | **Pagamento pendente** | reserva ainda sem pagamento |
| Bloco | **Livre** | horário sem agendamento |
| Bloco | **↳ continua** | o atendimento do bloco anterior continua neste |
| Selo | **1ª vez** | só cliente novo **neste pet shop** — quem já foi atendido por ele não recebe selo |
| Conexão | **Sem conexão** | a atualização falhou; a agenda na tela pode estar velha |

- **Uma ou duas palavras, sempre com ícone** (§4, §5.2) — **sem exceção**, inclusive na
  confirmação.
- **O cartão não mostra o horário em que o agendamento foi feito.**
- **Layouts:** tablet de 1024 px organizado **por van** · celular de 390 px · Pet Shop
  organizado **por profissional**.

---

## 8. A fazer

- ✅ ~~Decidir com o arquiteto se o motivo do atraso entra no modelo (§6.4)~~ — decidido em
  14/11/2026: declaração + medição (§6.4, §7.1)
- ⬜ Conferir a microcopy contra os textos de `docs/notificacoes.md`
- ⬜ Fechar nome e slogan definitivos — **antes do lançamento**
- ⬜ Arte final do logo (SVG) — antes do lançamento
- ⬜ Teste de percepção com tutores — depois do MVP, com equipe de marketing
