# Marca e identidade visual — MVP

> Documento de **marca do MVP**. Nome, paleta, tipografia, tom de voz e microcopy que o front
> usa enquanto a marca definitiva não é fechada. Fonte da verdade dos **tokens visuais** e da
> **microcopy de tela** (os textos de WhatsApp continuam em `docs/notificacoes.md` — tela e
> mensagem precisam dizer a mesma coisa).

---

## 1. Nome — provisório ✅

**Nome de trabalho do MVP: Auzza.** Substitui "Pet Hub" como nome de marca. O nome interno
do código (`pet_hub`, apps, banco, variáveis) **não muda**.

> ⚠️ **Nome e slogan serão 100% decididos antes do lançamento na web**.
> Ajuste posterior com equipe de marketing é esperado.
>
> ✅ ***O gate do nome é "antes do oficial".*** O teste com o Studio e os
> colegas é **interno**: usa o nome provisório, **avisado a quem testa**. Nome e slogan fecham
> antes do lançamento oficial (`architecture.md` §6, linha de 25/11).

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
    "genero": "feminino",                                # decide "da/pela/na" (§1)
    "tagline": "Fácil de agendar. Fácil de confiar.",   # provisório (§5.1)
    "support_whatsapp": "",
    "logo": "",                                          # vazio = logo em texto (§3.5)
}
```

- Nenhum template escreve o nome à mão — sempre `{{ BRAND.name }}`.
- **Concordância vem do `genero`, nunca do template**: o texto escreve a
  preposição e a marca chega contraída — `{{ BRAND.de }}` → *"da Auzza"*, `{{ BRAND.por }}` →
  *"pela Auzza"*, `{{ BRAND.em }}` → *"na Auzza"*. Em Python, `nucleo.marca.marca()` devolve o
  mesmo dicionário. *"Fale com a equipe {{ BRAND.de }}"*, nunca *"do {{ BRAND.name }}"*.
- Nenhum hex nem classe de cor crua (`teal-700`) nos templates — sempre o token.
- Logo é **um arquivo só** em `static/`. Enquanto a arte final não existe (§8), `logo` fica
  vazio e o cabeçalho escreve o nome em Manrope 700, minúsculas, `brand-primary`; com o arquivo
  (ex.: `"img/logo.svg"`), o `base.html` troca para `<img>` sem mexer em template.
- Valores de regra na microcopy (minutos, percentuais, horas) vêm de `nucleo/parametros.py`,
  nunca escritos no texto (§4.12 de `architecture.md`).

Trocar a marca depois = editar `BRAND` + os valores do `@theme` + o arquivo do logo.

---

## 3. Direção visual — Água profunda ✅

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
  --color-text-muted: #4C5654;

  /* Status: uma escala só, tutor e balcão — todos ≥ 7:1 (AAA) */
  --color-success: #165D3A;  --color-success-bg: #E9F4EE;
  --color-warning: #774700;  --color-warning-bg: #FDF1DD;
  --color-danger:  #992019;  --color-danger-bg:  #FCEBEA;

  /* Tipografia */
  --font-display: "Manrope", sans-serif;
  --font-body: "Inter", sans-serif;

  /* Tamanhos do tutor que o Tailwind não tem (§3.3) — T-002 */
  --text-titulo: 1.375rem;          /* 22px → classe text-titulo */
  --text-titulo-pagina: 1.75rem;    /* 28px → classe text-titulo-pagina */

  /* Alvo de toque (§3.4) — T-003 */
  --spacing-toque: 3rem;            /* 48px → classe min-h-toque / min-w-toque */
  --spacing-toque-balcao: 3.5rem;   /* 56px — vale sob data-registro="balcao" */
}
```

> Os mocks usam `text-[22px]` e `text-[28px]`; no código são
> `text-titulo` (título de seção e de cartão) e `text-titulo-pagina` (`h1` da tela). Os tokens
> vivem em `static/css/input.css`.

> ✅ **Escala de status escurecida.** Uma escala
> só para os dois registros (tutor e balcão — regra 4 do §4), todos **≥ 7:1 (AAA)** sobre o fundo
> em que são usados: success, warning e danger sobre o próprio `-bg` (7,00 · 7,00 · 7,07) e sobre
> `surface`/branco; `text-muted` sobre `surface` e `surface-raised` (7,02 · 7,59).
>

### 3.2 Fontes

`https://fonts.googleapis.com/css2?family=Manrope:wght@600;700&family=Inter:wght@400;500;600&display=swap`

Manrope nos títulos e no logo; Inter no texto e na interface.

> ⚠️ Carregar do Google Fonts entrega o IP do visitante ao Google. Para o
> teste do MVP é aceito; **antes do lançamento oficial**, avaliar hospedar os `.woff2` em
> `static/fonts/` (sem terceiro, sem dependência nova) — anotar no aviso de privacidade (G60)
> se continuar no Google.

### 3.3 Escala de tipografia

| Superfície | Escala (px) | Corpo |
|---|---|---|
| App do tutor | 12 · 14 · **16** · 18 · 22 · 28 | 16 |
| Balcão do pet shop | 16 · **20** · 24 · 32 | 20 — horário e nome do pet ≥ 24 |

### 3.4 Espaçamento e toque

Escala padrão do Tailwind (múltiplos de 4px). Alvo de toque mínimo: **48px no tutor**,
**56px no balcão** (mão molhada, luva).

> No código, todo controle clicável usa **`min-h-toque`**. Link e botão
> curtos também usam `min-w-toque`, e o checkbox mede pelo `<label>` que o envolve. **Quem
> decide o valor é a tela, não o controle:** `base.html` escreve
> `<body data-registro="{% block registro %}tutor{% endblock %}">`, e a tela do painel
> sobrescreve o bloco com `balcao`, o que troca `--spacing-toque` para 56px. Assim o mesmo
> template (cabeçalho, botão) serve aos dois registros. `tests/test_frontend.py` acusa
> controle sem `min-h-toque` e cor crua.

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

### 5.1 Slogan — provisório ✅

**"Fácil de agendar. Fácil de confiar."**

Junta as duas promessas centrais — praticidade e confiança — numa estrutura repetida, que
gruda. Não promete que a Auzza executa o serviço (quem presta é o pet shop).

Frase de apoio (tela de confirmação, e-mails): **"Pode relaxar. Seu pet está em boas
mãos."**

> ⚠️ Evitar "a gente cuida" e "cuidado garantido": a frase não pode prometer o que a
> plataforma não executa.
>
> Descartados: "Agendou, cuidou, relaxou." · "Cuidado que dá pra confiar."
> Reservas: "Marcou, sossegou." · "Agendou, relaxou."

### 5.2 Tom de voz ✅

| Atributo | O que vira na escrita |
|---|---|
| **Calmo** | Nunca alarmista. Sem ponto de exclamação em alerta nem em dinheiro. Problema vem com a solução na mesma frase. |
| **Claro** | Diz o que aconteceu e o que fazer. Dinheiro sempre com valor em R$ e o que ele é. Horário em faixa ("entre 10h e 10h10"), nunca minuto cravado (§4.18). |
| **Cuidadoso** | O pet sempre pelo nome ("o banho do Thor"). Nada de "seu filho de quatro patas". **O artigo vem do cadastro**: com sexo informado, artigo ("o banho da Lulu"); sem sexo, sem artigo ("o banho de Mel") — nunca um palpite. Tabela em §5.2.1. |
| **Respeitoso com os dois lados** | Quando o tutor perde dinheiro, explica que o pet shop reservou o horário. Nunca soa como punição. |
| **Direto no balcão** | No painel do pet shop, uma ou duas palavras por status, sem frase. **Sem exceção** — vale também para a confirmação do cliente (§7.2). |

#### 5.2.1 O artigo do pet ✅

O artigo sai de `Pet.sexo` (`docs/arch/modelagem-dados.md` §3.3), que é **opcional**. Sem sexo, o texto fica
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

### 6.1 Agendar ✅

| Estado | Texto |
|---|---|
| Antes de escolher o horário | "Escolher horário" · embaixo: *"Pagamento por Pix, direto ao pet shop."* |
| Tudo escolhido | **"Confirmar agendamento"** |
| Carregando | "Reservando…" |

⚠️ **O total aparece logo acima do botão, e embaixo dele a linha:** *"Depois de confirmar, você
vê a chave Pix do pet shop."* *(No MVP o Pix vai direto ao pet shop, `architecture.md` §6.)* O botão é leve, mas o tutor
precisa saber que o próximo passo é pagar — senão desconfia.

### 6.2 Pagamento e confirmação

| Momento | Texto |
|---|---|
| Pix pendente *(`docs/telas.md`, pergunta 12)* | Selo **"Pague até as {hora}"** (amarelo, com ícone; sem contagem regressiva) e o texto: "Faça o Pix até as {hora} para garantir o horário. O pet shop confirma o recebimento, e a reserva passa para Confirmado. Se o Pix não for confirmado até lá, a reserva é cancelada e o horário fica livre." (`checkout-pix.html` R1–R5) |
| Reserva expirada | Título: **"Reserva expirada"**, selo **"Cancelada"**. Corpo: "O Pix não foi confirmado em 20 minutos, e o horário ficou livre. Se quiser, agende de novo." Botão: **"Agendar de novo"**. Embaixo: "Se você já fez o Pix, fale com o {pet shop}." + **"Ligar para o {pet shop}"** (`checkout-pix.html` E1–E3) |
| Confirmado | Título: **"Tudo certo, o banho do {pet} está confirmado"**. Corpo: "{dia}, entre {hora_inicio} e {hora_fim} · {pet_shop}. Você recebe um lembrete na véspera." |
| Confirmado, dois pets | Título: **"Tudo certo, os banhos do Thor e da Lulu estão confirmados"**. Linha de apoio embaixo: **"Pode relaxar. Seus pets estão em boas mãos."** — o plural da frase de apoio (§5.1). O artigo de cada pet vem do sexo (§5.2.1) |
| Cancelada por falta de pagamento | **"Reserva cancelada: o pet shop não recebeu o Pix. Se você já pagou, fale com o {pet shop}."** — com o contato do pet shop (`docs/arch/modelagem-dados.md` §3.7.3) |
| Erro de pagamento — **step 2** *(cartão e prazo só existem com o gateway)* | "O pagamento não passou e nada foi cobrado. Confira os dados do cartão ou pague com Pix. Seu horário fica reservado por mais {minutos} min." |
| Horário ocupado (`docs/arch/concorrencia-agenda.md` §10.6) | "Esse horário acabou de ser ocupado. Escolha outro." |
| Checkout *(`docs/telas.md`, pendência 24)* | "Confira se o recebedor é {razão social}." — embaixo da chave (`checkout-pix.html` R1, R2, R4–R7) |

### 6.3 Cancelamento

| Momento | Texto |
|---|---|
| Sem custo | "Você pode cancelar sem custo até {data_limite}." |
| Com retenção | Título: **"Cancelar o banho do {pet}?"** Corpo: "Faltam menos de {horas} horas. Se cancelar agora, {percentual}% do valor (R$ {retido}) fica com o pet shop, que reservou esse horário para vocês." Botões: **"Manter agendamento"** (principal) · "Cancelar mesmo assim" · *quem devolve vem na caixa abaixo* |
| Quem devolve, no MVP *(`docs/telas.md`, pendência 5)* | Caixa: **"O {pet shop} devolve pelo Pix · R$ {estorno}"** + "Em até 24 horas, fora da {BRAND.name}. Se não chegar, fale com o pet shop." Por pet: "R$ {total} · R$ {retido} ficam com o pet shop · R$ {estorno} devolvidos". Vale para cancelar, consulta por atraso (*"Se cancelar, o {pet shop} devolve os R$ {estorno} pelo Pix."*) e fechar o dia (`tutor-agendamentos.html` C, C2, C3, E, E2) |
| Cancelar antes do Pix *(pergunta 12)* | Título: **"Cancelar o banho do {pet}?"** Corpo: "Você ainda não fez o Pix desta reserva. Cancelar não custa nada, mesmo com menos de 4 horas." Botões: **"Manter agendamento"** · "Cancelar agendamento". Embaixo: "Se você já fez o Pix e ele ainda não foi confirmado, o {pet shop} devolve o valor em até 24 horas." Sem valores (`tutor-agendamentos.html` C4) |
| Contestar não comparecimento | Começa pelo total: "Do total de R$ {total}, R$ {retido} ({percentual}%) ficam com o pet shop e o {pet shop} devolve R$ {estorno} pelo Pix." · aceita: "Se a contestação for aceita, o {pet shop} devolve também os outros R$ {retido} pelo Pix, no mesmo prazo." (`tutor-agendamentos.html` G) |
| Total no detalhe | **"Total da reserva"** — nunca *"Total pago"*: no MVP o Pix vai direto ao pet shop (`tutor-agendamentos.html` B, B2) |
| Antes de cancelar | **"Antes de cancelar: dá para remarcar sem custo"** — na ordem de `cancelamentos.md` §2: horários do mesmo pet shop → outros pet shops → cancelar. Com mais de 4h, o botão vira **"Cancelar sem custo"** |
| Remarcar com menos de 4h | o contador **"1ª de 2"** e o limite de 30 dias (`cancelamentos.md` §2.4) |
| Consulta por atraso | **"Consigo aguardar"** · **"Não consigo"** → remarcar, outros pet shops ou estorno integral, sem custo (`cancelamentos.md` §7) |

Telas: `docs/arch/telas.md` §17.11.16 · mock `docs/mocks/tutor-agendamentos.html`. **No detalhe
do agendamento, "Remarcar" vem antes de "Cancelar"**, e cancelar fica a um toque.

### 6.4 Atraso — com o motivo ✅

O texto é escolhido pelo sistema, nesta ordem: **trânsito confirmado → motivo deduzido →
genérico.** Ninguém escolhe o texto à mão.

| Situação | Quando sai | Texto |
|---|---|---|
| Atendimento anterior demorou | **deduzido:** o atendimento anterior da mesma van ainda está em andamento além do previsto | "O atendimento anterior levou mais tempo que o previsto. Nova previsão para o {pet}: entre {hora_inicio} e {hora_fim}. Avisamos de novo se mudar." |
| Trânsito — van | **declarado + medido:** o operador ligou "Trânsito pesado hoje" **e** o tempo desde a conclusão do cliente anterior passou do deslocamento médio do fornecedor | "A equipe pegou trânsito a caminho de vocês. Nova previsão: entre {hora_inicio} e {hora_fim}." |
| Trânsito — motorista do taxi dog | mesma regra da van | "{motorista} pegou trânsito no caminho. Nova previsão de busca: entre {hora_inicio} e {hora_fim}." |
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
> - ⚠️ **Duas linhas — "pegou trânsito" (confirmado) e "já está a caminho" (deduzido) —, e
>   não "A equipe está no trânsito a caminho de vocês"**, porque essa frase afirmava trânsito
>   sem ninguém ter informado.

### 6.5 Estado vazio

| Tela | Texto |
|---|---|
| Lista de pets | Título: **"Cadastre seu primeiro pet"**. Corpo: "Com o peso e a pelagem, a gente mostra o preço certo de cada serviço." Botão: "Cadastrar pet" |

### 6.6 Busca ✅

Regra completa em `docs/arch/modelagem-dados.md` §3.8.6 e `docs/arch/telas.md` §17.11.1.

- **Os tipos se chamam sempre "Pet Shop" e "Pet Móvel"**, em todas as telas. **Nunca "loja".**
- **Filtro de tipo:** "Todos" · "Pet Shop" · "Pet Móvel" · "Oferece taxi dog" — só aparece
  quando a região tem 2 ou mais tipos.
- O Pet Shop mostra o bairro **e a distância** — *"Jardim, Santo André ·
  ~2 km do seu bairro"* (tabela abaixo); o Pet Móvel, *"vai até você"*.
- **Taxi dog no cartão:** *"busca no seu bairro"* ou *"Taxi dog fora do seu bairro"*.
- **Próxima vaga sem faixa:** *"próxima vaga: terça, 14h"* — é disponibilidade, não horário
  prometido.
- **Preço só com pet e serviços escolhidos.** Sem eles, o cartão sai sem preço — nada de
  "a partir de".
- **Sem resultado, a tela não afirma o motivo** — nada de *"porte e pelagem"*: a busca não sabe
  qual condição eliminou cada pet shop.

**Textos da tela** (`docs/mocks/busca.html`):

| Momento | Texto |
|---|---|
| Visitante sem conta | Título: **"Onde vai ser o banho?"** Corpo: "Escolha a cidade para ver quem atende por lá." Botões das cidades ativas · "Ou digite o CEP" · "Buscar" · "Entrar" no canto |
| Visitante com cidade | "O preço depende do peso e da pelagem do pet. Ele aparece quando você escolhe o pet, na hora de agendar." |
| Filtros | "Endereço do atendimento" · "Para quem?" (opcional) · "Nenhum" · "Quais serviços?" · tipo **"Todos · Pet Shop · Pet Móvel · Oferece taxi dog"** (só com 2+ tipos na região) |
| Contexto do preço | "Preço calculado para {o pet} · {peso} kg · pelo {pelagem}" |
| Sem pet escolhido | "Escolha o pet para ver o preço certo para ele. O preço depende do peso e da pelagem." |
| Pet sem serviço | "Escolha os serviços para ver o preço {do pet} em cada pet shop." |
| Cartão | selo **"Vai até você"** (Pet Móvel) · Pet Shop: **bairro da loja** ("Jardim, Santo André") · "Próxima vaga: {dia}, {hora}" · "Ainda sem horários abertos" · "Para {o pet} · {serviços}" · botões "Ver horários" / "Ver serviços" |
| Taxi dog no cartão | "Taxi dog · busca no seu bairro · {taxa}" — "R$ 20,00" ou "Incluso" *(T-039, 14/12/2026)* · aviso: "**Taxi dog fora do seu bairro.** Dá para agendar levando {o pet} até lá." |
| Vazio por serviço | Título: "Nenhum pet shop faz esses serviços para {o pet}". Corpo: "Em {cidade}, ninguém oferece {serviços} para {o pet}. Tire um dos serviços para ver quem faz o resto." Botão: "Limpar serviços" |
| Vazio por tipo | Título: "Ainda não há {tipo} em {cidade}". Corpo: "Em {cidade}, por enquanto, o atendimento é com {outro tipo}…" Botão: "Ver {outro tipo}" |
| Ninguém na cidade | Título: "Ainda não há pet shops em {cidade}". Corpo: "Se você tiver outro endereço cadastrado, dá para buscar por ele." Botão: "Usar outro endereço" |
| CEP fora das regiões | Título: "Ainda não chegamos a esse endereço". Corpo: "A {BRAND.name} está começando por algumas cidades, e esse CEP ainda não está entre elas." |
| Erro | "**Não foi possível atualizar.** Confira sua conexão e tente de novo. A lista abaixo é a da última busca." Botão: "Tentar de novo" · *a lista não fica esmaecida (AAA)* |
| Distância no cartão *(`docs/telas.md`, pergunta 10)* | Pet Shop: "{bairro}, {cidade} · **~{n} km do seu bairro**" — km inteiro; abaixo de 1 km, "**menos de 1 km do seu bairro**". Pet Móvel: "Vai até você", sem km. Visitante só com a cidade: só o bairro |
| Ordenar | **"Ordenar por"** · **"Distância"** · **"Preço"** · **"Nota"**. Opção desativada com cadeado e o motivo embaixo: "Escolha os serviços para ordenar por preço." · "Escolha o pet e os serviços para ordenar por preço." · "Cadastre o pet para ordenar por preço." · visitante: "Distância" e "Preço" desativadas, "Nota" vem marcada — "Digite o CEP para ordenar por distância." · "O preço aparece quando você entra e escolhe o pet: ele depende do peso e da pelagem." Sem de onde medir *(T-039, 14/12/2026)*: "Sem o bairro do endereço, não dá para ordenar por distância." · "Ainda não sabemos a distância a partir de {bairro}." |
| Nota no cartão | "{nota} · {n} avaliações" só com 10+; abaixo disso, "sem avaliações ainda" (`cancelamentos.md` §8.1) |
| Aviso do mapa *(T-039, 14/12/2026)* | Fim da lista, só quando algum cartão tem km: "Distância aproximada, do centro do bairro · bairros © **colaboradores do OpenStreetMap**" (link para a página de copyright do OSM — exigência da ODbL) |
| Origem da distância — tablet e desktop | Cabeçalho só com a cidade; o endereço vai em **"Distância a partir de"** "{apelido} · {bairro}" + "Trocar". ✅ *Construído (T-039):* a mesma peça nos três tamanhos — com 2+ endereços na cidade, o "Trocar" é um select "{apelido} · {bairro}"; com um, só o texto; o visitante com CEP vê "{bairro}" |
| Muitas buscas por CEP *(T-041)* | "Muitas tentativas. Tente de novo em {minutos} min." — uma linha, no padrão do login (§6.9); os botões das cidades continuam funcionando |

> **"Próxima vaga" sem faixa** é disponibilidade, não o horário prometido. Data por extenso
> quando passa de 6 dias ("sábado, 21/11, 9h"). **Nunca prometer data de chegada a uma cidade**
> ("em breve"). `{o pet}`, `{do pet}`: artigo pela tabela do §5.2.1.

### 6.7 Carrinho ✅

Regra completa em `docs/arch/telas.md` §17.11.2 e `catalogo-servicos.md` §6.2.

| Situação | Texto |
|---|---|
| Observação repetida | **"↩ Repetido do último atendimento. Confira antes de seguir."** |
| Serviço bloqueado ou indisponível | no fim da lista, com o **motivo**, sem esmaecer — textos nas linhas "Serviço não disponível" e "Serviço não indicado" abaixo e em `catalogo-servicos.md` §5.7 |
| Subtotal por pet | **"Subtotal · Mel"** (§5.2.1) |
| Taxi dog incluso | **"Incluso"**, nunca "R$ 0,00" |
| Taxi dog fora do bairro | *"Taxi dog fora do seu bairro"* — no carrinho, com a frase da linha "Ida e volta (Pet Shop)" |

O prazo de cancelamento sem custo aparece **por pet**, antes de pagar (§6.3, *"Você pode
cancelar sem custo até {data_limite}."*).

**Textos da tela** (`docs/mocks/carrinho.html`):

| Momento | Texto |
|---|---|
| Seções | "Quem vai?" · "Algo para este atendimento?" (placeholder "Ex: tosa bem baixinha, deixar a orelha comprida") · "Ida e volta" · "Quando?" |
| Observação do perfil | "Do perfil {do pet}: {texto}" |
| Pet sem serviço | "**Sem serviço.** Escolha ao menos um para {o pet}, ou tire do agendamento." · motivo do botão: "Falta escolher os serviços {do pet}." |
| Ida e volta (Pet Shop) | "Eu levo até a loja" (vem marcado) + "{rua}, {número} · {bairro}" da loja · "Taxi dog · busca e entrega" + "Em {apelido} · {rua}, {número}" (sem escolher) ou "Busca e entrega no endereço abaixo" (escolhido) + o valor ou "Incluso" · bloco **"Buscar e entregar em"** · total: "{pets} {valor}" · "Taxi dog (busca e entrega) {valor}" · "Total {valor}". **Endereço fora da área é texto, nunca opção** *(decisão de 07/12/2026, T-011)*: em bairro fora — "**Taxi dog fora do seu bairro.** O taxi dog deste pet shop não busca no bairro {bairro}, onde fica o endereço {apelido}."; sem bairro (*"Meu bairro não está na lista"* ou CEP fora das regiões) — "**Fora da área.** O taxi dog deste pet shop busca por bairro, e o endereço {apelido} está sem bairro." Sem apelido, "{rua}, {número}" no lugar dele. **Sem endereço na área, a opção "Taxi dog · busca e entrega" aparece desativada** (padrão de "Ação desativada" do §7.5: cadeado + o valor à direita), com o texto do endereço embaixo e "Adicionar endereço" como saída, e "Eu levo até a loja" continua marcado *(decisão de 10/12/2026)* |
| Taxi dog sem endereço padrão na área | nada vem marcado; botão desativado com "**Falta escolher o endereço do atendimento.**" |
| Taxi dog que deixou de valer *(T-087, decisão de 10/12/2026)* | Aviso no topo da página, uma vez, onde o tutor cair primeiro: carrinho, escolher horário ou confirmar. O pedido sai, e nada é criado em cima dele. **Se o pet shop não oferece mais** (inclui todos os bairros da área inativos): "O taxi dog saiu deste agendamento: este pet shop não faz mais busca e entrega. O atendimento passa a ser na loja. Confira o novo total." **Se nenhum endereço do tutor fica na área:** "O taxi dog saiu deste agendamento: nenhum endereço salvo fica na área de busca deste pet shop. O atendimento passa a ser na loja. Confira o novo total." |
| Endereço do taxi dog que saiu da área *(T-087)* | Aviso no topo, uma vez, quando o taxi dog continua e o endereço marcado não está mais na área: "O taxi dog deste pet shop não busca no endereço {apelido}. A busca e entrega fica no endereço {apelido}." Sem outro endereço da área para marcar: "O taxi dog deste pet shop não busca no endereço {apelido}. Escolha outro endereço para a busca e entrega." Sem apelido, vai "{rua}, {número}" no lugar dele |
| Quando? (vazio) | "Você escolhe o horário no próximo passo." |
| Quando? (escolhido) | "{dia}, {data} · entre {hora_inicio} e {hora_fim}" · "{pet} e {pet} ao mesmo tempo" · ou por pet: "{pet} · em seguida, entre …" · "Trocar" |
| Com taxi dog | "Busca entre {hora_inicio} e {hora_fim} · Previsão de retorno: por volta das {hora}" |
| Cancelamento | "Cancelamento sem custo até {dia}: {hora} ({pet}) e {hora} ({pet})." — **por pet** |
| Recalculando | "Calculando…" (subtotal e total) |
| Erro de conexão | "**Não foi possível atualizar o valor.** Confira sua conexão. Suas escolhas não se perderam." · "O total aparece quando o valor for atualizado." |
| Horário ocupado | "**Esse horário acabou de ser ocupado.** Escolha outro. Os serviços e as observações continuam aqui." |
| Endereço do atendimento *(`docs/telas.md`, pendência 7)* | Só com Pet Móvel ou taxi dog. Pet Móvel: "A van vai até este endereço." · endereço salvo: "{apelido}" + "{rua}, {número} · {cidade}" + "Trocar" · **"Adicionar endereço"** *(nome único)* |
| Adicionar endereço *(nome único)* | "CEP" → rua, bairro e cidade vêm do CEP · "Número" + "Sem número? Use S/N." · "Complemento (opcional)" · **"Salvar como"** "Casa · Trabalho · Outro" — "Outro" pede **"Nome do endereço"** · botão "Usar este endereço" |
| Sem endereço na primeira reserva | botão desativado, com o motivo embaixo: "**Falta o endereço do atendimento.**" |
| Serviço não disponível *(`docs/telas.md`, pendência 13)* | **"Não disponível."** + "Esse lugar não faz para o perfil {do/da/de} {pet}." |
| Serviço não indicado *(pendência 13)* | **"Não indicado."** + `AplicabilidadeServico.motivo` (frase completa) |
| Pet não atendido *(pendência 20)* | **"Não disponível."** + "Esse lugar não atende o perfil {da/do/de} {pet}." |
| Endereço fora da área *(pendência 20)* | **"Fora da área."** + "Esse lugar não atende {região}." (no taxi dog, *"Taxi dog fora do seu bairro."*) |
| Nenhum pet / endereço *(pendência 20)* | "Nenhum dos seus pets pode ser atendido aqui." · "Nenhum endereço salvo fica na área deste pet shop." + "Ver outros lugares" / "Adicionar endereço" |
| Tutor bloqueado *(pendência 25 — step 2)* | "Sua conta está bloqueada para novos agendamentos." + "As reservas que você já tem continuam valendo." + "Fale com a equipe" |

### 6.8 Escolher horário ✅

- **Horário em faixa de ~10 min** — *"entre 10h e 10h10"* (`architecture.md` §4.18).
- **Faixa de dias rolável**, e o **dia escolhido fica sempre visível**.
- **Dias sem vaga nunca somem** *(sem esmaecer — "sem vaga" em texto, e o
  dia continua tocável; §7.5, pendências 18 e 21)*. Tocar num dia sem vaga não diz o porquê — o
  sistema só sabe que não há vaga — e leva ao próximo dia com vaga.
- **Dois pets: "Em sequência" primeiro, com o selo "Mais comum"**; "Os dois ao mesmo tempo"
  só quando o horário tem dois recursos (`docs/arch/telas.md` §17.11.3).

**Textos da tela** (`docs/mocks/escolher-horario.html`):

| Momento | Texto |
|---|---|
| Cabeçalho | **"Escolher horário"** · "{pet shop} · {pets}" |
| Faixa de dias | "{dia da semana} {dd}" · "com vaga" / "sem vaga" (sem esmaecer, nunca some) |
| Horário (um pet) | "entre {hora_inicio} e {hora_fim}" |
| Dois pets, em sequência | selo **"Mais comum"** · "Em sequência, a partir das {hora}" · "{pet} · entre …" · "{pet} · em seguida, entre …" — vem **primeiro** |
| Dois pets, juntos | "Os dois ao mesmo tempo" · "{pet} e {pet} · entre …" — só com dois recursos no horário |
| Só cabe um (`docs/arch/concorrencia-agenda.md` §10.5) | "Às {hora} há vaga para **um pet só**." · "{hora} só {o pet}" · "{dia}, às {hora}, os dois" · "Ver outros dias" |
| Barra | "{dia}, {data} · entre …" · botão **"Usar este horário"** · sem escolha: "Escolha um horário." |
| Dia sem vaga | Título: "Sem vaga na {dia}, {data}". Corpo: "O próximo dia com vaga em {cidade} é {dia}, {data}." Botão: "Ver {dia}, {data}" |
| Nenhum horário no mês | Título: "Sem horários abertos no próximo mês". Corpo: "{O pet shop} ainda não abriu vagas em {cidade} para as próximas semanas." Botões: "Ver outros pet shops" · "Voltar para o carrinho" |
| Pet Shop | horários da grade de 30 min, em **"Manhã"** e **"Tarde"**; o botão mostra o início, a faixa vai no resumo |
| Erro | "**Não foi possível carregar os horários.** Confira sua conexão e tente de novo." Botão: "Tentar de novo" |
| Limite de agendamento | **"Dá para agendar até {data}."** — embaixo do calendário do mês, quando o mês passa do limite. {data} é o **limite de antecedência da plataforma** (hoje, 1 mês), o mesmo dos dias sem toque. **Não confundir com "Vagas abertas até {data}"**, que é o horizonte do fornecedor (T-018/T-023) |

### 6.9 Conta do tutor ✅

Regra em `docs/arch/telas.md` §17.11.8.

| Momento | Texto |
|---|---|
| Entrar *(`docs/telas.md`, pendência 29)* | campo **"Celular, e-mail ou usuário da equipe"** + senha · erro *"Celular, e-mail, usuário ou senha incorretos."* |
| Muitas tentativas | *"Muitas tentativas. Tente de novo em {minutos} min."* |
| Celular já cadastrado | *"Este celular já tem conta."* + **"Entrar com este celular"** |
| Entrou no meio do agendamento | *"Seu carrinho no {pet shop} continua guardado."* |
| Minha conta | dados editáveis · pets · **"Cadastrar pet"** · **"Sair"** — *(T-086)* **"Meus dados"** ("Nome" · "Celular com WhatsApp" · "E-mail" · "Senha" + "Trocar senha") · **"Meus endereços"** · **"Meus pets"**: "{pet}" + "{raça} · {peso} kg · pelo {pelagem}" (SRD: "Sem raça definida") |
| Navegação do tutor *(T-086)* | cabeçalho do tutor logado: **"Buscar" · "Agendamentos" · "Minha conta"**; *"Sair"* no fim de Minha conta |
| Trocar um dado *(T-086)* | título **"Nome"** · **"Celular com WhatsApp"** · **"E-mail"** · **"Trocar senha"** · campos "Senha atual" e "Senha nova" · **"Salvar alterações"** · "Voltar para Minha conta" · erros *"Digite sua senha atual."* · *"Senha atual incorreta."* · *"Este celular já tem conta."* / *"Este e-mail já tem conta."* (sem o *"Entrar com…"*) · salvo: *"Alterações salvas."* |
| Editar pet *(T-086)* | título **"Editar {pet}"** · **"Salvar alterações"** · "Voltar para Minha conta" · salvo: *"Alterações salvas."* |
| Frase do "Criar conta" — desktop *(provisórias — G70)* | A frase grande **varia a cada visita** entre: "Cheirinho de banho, sem complicação." · "Cada pet do seu jeito, cada banho no seu tempo." · "Banho e tosa na palma da mão." · "Agendar o banho do seu pet ficou simples." · "Banho e tosa na sua porta ou perto de você." Melhorar antes do oficial, com o branding (`conta-tutor-tablet-desktop.html` K2) |

*Política e termos: páginas
provisórias antes do piloto (G60) — linha "Aceite e documentos" abaixo.*

| Momento | Texto |
|---|---|
| Excluir conta | ver `docs/telas.md`, pendência 17 |
| Aceite e documentos | "Ao continuar, você aceita os {termos} e a {política de privacidade}." acima do botão, sem caixa · faixa "Versão provisória do período de teste…" · "Versão de {data}" · novo aceite: ver `docs/telas.md`, pendência 32 |

**Endereços** *(`docs/telas.md`, pergunta 11 e pendência 7 · `conta-tutor.html`
5–9, K3–K6 · regra em `docs/arch/telas.md` §17.11.8)*:

| Momento | Texto |
|---|---|
| Lista | **"Meus endereços"**: "{apelido}" + "{rua}, {número} · {cidade}"; o padrão leva o selo **"Padrão"**; os outros, **"Usar como padrão"**; editar e apagar com nome para leitor de tela ("Editar Casa") · **"Adicionar endereço"** |
| Editar / adicionar | o mesmo formulário do carrinho (§6.7): CEP, "Número" + "Sem número? Use S/N.", "Complemento (opcional)", "Salvar como: Casa · Trabalho · Outro" ("Outro" pede "Nome do endereço") · "Salvar alterações" / "Salvar endereço" · "Apagar este endereço" |
| Recusa de CEP (sem fornecedor) | "Ainda não atendemos aqui." · "CEP não encontrado. Confira os números." |

**Recuperação de senha** *(pendência 8 · `conta-tutor.html` 10–15, K7–K11 · regra em
`docs/arch/telas.md` §17.11.8 e `docs/arch/seguranca-lgpd.md` §16.6)*:

| Momento | Texto |
|---|---|
| Pedir o link | "Esqueci a senha" · campo de e-mail · e-mail mal escrito: "Confira o e-mail digitado." |
| E-mail enviado | Título: **"Confira seu e-mail"**. "Se houver uma conta com {e-mail}, mandamos um link para criar uma senha nova. Pode levar alguns minutos. Se não chegar, olhe a caixa de spam." · "Voltar para entrar" · "Mandar de novo" — **a mesma tela exista ou não a conta** |
| Senha nova | um campo, com "mostrar" · depois de salvar, o tutor **entra de novo** com a senha nova |
| Link vencido, usado ou adulterado | Título: **"Este link não vale mais"**. "O link vale por 1 hora e só funciona uma vez. Peça um novo para criar sua senha." · "Pedir um link novo" · "Voltar para entrar" |
| E-mail | Remetente: "{BRAND.name}" (endereço de não responder). Assunto: **"Crie uma senha nova na {BRAND.name}"**. "Oi, {primeiro nome}. Recebemos um pedido para criar uma senha nova na sua conta." · botão **"Criar senha nova"** · "O link vale por 1 hora e só funciona uma vez. Se não foi você que pediu, ignore este e-mail. Sua senha continua a mesma." — só o primeiro nome, link só no botão. *"na", porque a marca é feminina (§1)* |

**Pet que faleceu** *(pergunta 13 e pendência 11 · `conta-tutor.html` 16–21,
K16–K19 · regra em `docs/arch/modelagem-dados.md` §3.3)*:

| Momento | Texto |
|---|---|
| Opção | no fim de "Editar pet", separada de "Salvar alterações", **sem cor de alerta**: **"Informar que o {pet} faleceu"** |
| Confirmação | Título: **"Sentimos muito pelo {pet}."** Corpo: "Ao confirmar, o {pet} sai de Meus pets e não aparece mais para agendar. Os atendimentos anteriores continuam em Meus agendamentos." + o que acontece com as reservas futuras (sem reserva: "Ele não tem reservas marcadas.") · "Confirmar" · "Voltar" · embaixo: "Marcou por engano? Dá para desfazer em Minha conta." |
| Reserva com outros pets | o tutor marca quais pets cancelar — o que faleceu sempre marcado; os outros vêm desmarcados |
| Histórico | seção **"Histórico"** no fim de Minha conta: "{pet}" + "os atendimentos continuam em Meus agendamentos" + **"Desfazer"** |
| Desfazer | **"Trazer o {pet} de volta para Meus pets?"** "Ele volta a aparecer para agendar, com o mesmo cadastro. As reservas que foram canceladas não voltam; se quiser, agende de novo." · "Trazer de volta" · "Voltar" |

O artigo do pet segue o §5.2.1 (*"o Thor"*, *"a Lulu"*, sem sexo: sem artigo).

### 6.10 Cadastro do pet ✅

Regra em `docs/arch/telas.md` §17.11.9. Três blocos: **Perfil · Tamanho e pelo · Cuidados**.

| Campo | Pergunta / apoio |
|---|---|
| Peso → porte | porte e faixa embaixo do peso + *"O pet shop confere o peso no atendimento. Se for diferente, ajustamos o perfil e avisamos você."* |
| Pelagem | selo **"Pela raça"** quando sugerida; exemplos de raças em cada opção |
| Bravo | **"Fica bravo no banho ou costuma morder?"** + *"Não impede o agendamento. Só mostramos pet shops que atendem."* |
| Necessidades especiais | *"Ex: cego, surdo, com limitação para andar."* |
| Sexo | *"Usamos só para escrever certo: o banho do Thor, da Lulu."* |
| Observações permanentes | **"Algo que o pet shop deve saber sempre?"** + *"Aparece para o pet shop em todo atendimento."* |
| Erro | botão sempre ativo; *"Faltam {n} respostas."*, campo a campo |
| Salvo | *"{Pet} cadastrado. Os preços já são para ele."* |

### 6.11 Escolher outro horário (pedido de remarcação) ✅

Regra em `docs/arch/telas.md` §17.11.11 e `cancelamentos.md` §5.5.

- A sugestão tocada no WhatsApp **já vem marcada**; *"mesmo serviço, mesmo preço"* — sem pagar de
  novo.
- **"Ver outros horários"** abre a tela de horário.
- **"Cancelar com estorno integral"** em segundo plano.
- *"Se não fizer nada, seu horário de {data} continua valendo."*
- Sugestão ocupada no caminho: *"Esse horário acabou de ser ocupado. Escolha outro."*

---

## 7. Microcopy — balcão do pet shop

Status, sempre com ícone ao lado: **Aguardando · Chegou · No banho · Pronto · Atrasado ·
Não compareceu**.

### 7.1 Atraso no trajeto ✅

Na tela da van (e, no fluxo do motorista do taxi dog, ao lado de "A caminho"):

| Controle | Texto | Observação |
|---|---|---|
| Liga/desliga, uma vez por dia | **"Trânsito pesado hoje"** · ligado: *"Ligado. Se a van atrasar no trajeto, os clientes serão avisados de trânsito."* | vale só para o dia; desliga sozinho à meia-noite |
| Ajuste da previsão do próximo cliente | **"Vai atrasar no trajeto?"** `[ +15 min ]` `[ +30 min ]` `[ +45 min ]` | muda só a previsão, nunca o horário combinado |
| Linha de apoio, sempre visível | *"Toque antes de sair ou com a van parada."* | ninguém deve mexer no celular dirigindo |

### 7.2 Agenda do dia ✅

Regra completa em `docs/arch/telas.md` §17.11.5. Na E3.5 o dono tem **"Recebi o Pix"** e
**"Cancelar por falta de pagamento"** (nas linhas abaixo); o resto é leitura, e a agenda
atualiza sozinha a cada 60 s.

| O quê | Texto | Quando |
|---|---|---|
| Confirmação | **Confirmado** | o cliente respondeu que vai |
| Confirmação | **Não confirmado** | o lembrete foi enviado e o prazo para responder ainda não acabou |
| Confirmação | **Sem resposta** | o prazo acabou e o cliente não respondeu |
| Pagamento | **Pagamento pendente** | reserva ainda sem pagamento |
| Pagamento — só o dono | **"Recebi o Pix"** → confirmação **"Recebeu este Pix?"**, com o valor | sem desfazer; o `OPERADOR` vê só **Pagamento pendente** e **Ligar** (`docs/arch/modelagem-dados.md` §3.7.3) |
| Pagamento — só o dono | **"Cancelar por falta de pagamento"** | desde a criação, **até a reserva expirar**; pede para conferir o extrato e oferece **Ligar** |
| Pagamento — só o dono *(`docs/telas.md`, pergunta 12)* | **"Pix de R$ {valor} ainda não confirmado · expira às {hora}"** | o Pix tem 20 min; ao expirar, o cartão **sai da agenda** e o horário volta a **Livre** (`docs/arch/modelagem-dados.md` §3.7.3) |
| Contato | **"Ligar para {tutor}"** — ex.: *"Ligar para Tata"* | o nome do tutor vai **sem artigo**: o cadastro do tutor não tem sexo (§5.2.1) |
| Bloco | **Livre** | horário sem agendamento |
| Bloco | **↳ continua** | o atendimento do bloco anterior continua neste |
| Selo | **1ª vez** | só cliente novo **neste pet shop** — quem já foi atendido por ele não recebe selo |
| Selo | **Remarcação pedida** | o dono mudou horário ou roteiro e pediu remarcação a este cliente (`cancelamentos.md` §5.5) |
| Conexão | **Sem conexão desde {hora}** + *"A agenda abaixo pode estar desatualizada."* | a atualização falhou; a agenda na tela pode estar velha |
| Selo *(T-089, 12/12/2026)* | **Atrasado** | o combinado + 1h passou e o pet ainda não **Chegou** — com a van na porta, o selo não diz *"atrasado"* |
| Aviso de 1h — Pet Shop *(T-089)* | *"O atendimento {de pet} com {profissional} está 1h atrasado. Avise o cliente, ou às {hora} ele será consultado sobre remarcar."* | uma vez, no topo da agenda; some com o **Chegou** |
| Aviso de 1h — Pet Móvel *(T-089)* | *"A {van} está 1h atrasada no atendimento {de pet}. Avise o cliente, ou às {hora} ele será consultado sobre remarcar."* | idem |
| Consulta à mão *(T-089)* | **"Perguntar ao tutor se pode aguardar"** | o dono sempre; o `OPERADOR` só se o dono liberar em Configurações (nasce desligado) |
| Ficou em aberto — só o dono *(G142, 28/12/2026; textos provisórios)* | **"Atendimentos que ficaram em aberto"** · *"O dia terminou sem ninguém concluir nem marcar "Não compareceu". Toque no pet e diga o que aconteceu."* · um botão por pet | na agenda de hoje, quando um dia já terminado tem atendimento sem desfecho |
| Encerrar depois do dia *(G142; textos provisórios)* | **"O que aconteceu com {o/a} {pet}?"** · **"Foi atendido"** · **"O tutor não veio"** → *"Declarar não comparecimento"* · **"O pet shop não atendeu"** → *"Cancelar e devolver o Pix"* | a tela do botão acima; o dinheiro de cada saída aparece antes do toque |
| Devolução — só o dono *(pendência 38)* | Cartão **"Devolver pelo Pix"** · *"Faça o Pix de volta pelo banco e marque aqui."* · selos **A devolver** (com *"até {quando}"*) · **Prazo vencido** (com *"venceu {quando}"*) · **Devolvido** (com a hora) · linha **"Devolver R$ {valor}"** · botões **Ligar** e **"Devolvi o Pix"** | no topo da agenda, em qualquer dia; a vencida não some; a devolvida fica até a meia-noite com **"Valor devolvido"** e, se diferente, *"Pelo {motivo}, eram R$ {calculado}."* (`agenda-do-dia.html` V1–V8) |
| Devolução — o motivo | *"Cancelou com mais de 4 h: o Pix de R$ {total} volta inteiro."* · *"Cancelou com menos de 4 h: do Pix de R$ {total}, fica com você R$ {retido}."* · *"Cancelou pelo atraso: …"* · *"Cancelou sem custo: …"* · *"Você fechou o dia: …"* · *"Não compareceu: do Pix de R$ {total}, fica com você R$ {retido}."* · *"Contestação aceita: devolva os outros R$ {valor}."* | uma linha por pet e por motivo; o pet que faleceu aparece como *"sem custo"*, sem o motivo (`cancelamentos.md` §3) |
| Devolução — confirmação | **"Devolveu o Pix para {tutor}?"** · a conta (*"Pix recebido"*, *"Fica com você"* ou *"Já devolvido"*, e *"Pelo cancelamento"* · *"Pelo não comparecimento"* · *"Pela contestação aceita"*) · **"Quanto você devolveu?"**, já preenchido · *"Devolveu outro valor? Corrija aqui. No máximo R$ {máximo}, {o total do Pix · o que resta do Pix}."* · aviso abaixo do cálculo: *"Menos que os R$ {calculado} {do cancelamento}, o valor que o cliente viu na tela dele."* · erro: *"O Pix foi de R$ {total}. Digite até esse valor."* (com devolução anterior do mesmo Pix: *"Restam R$ {resto} deste Pix. Digite até esse valor."*) · depois: *"Devolução de R$ {valor} para {tutor} registrada."* | sem desfazer, como o *"Recebi o Pix"* (`docs/arch/telas.md` §17.11.19 item 23a) |

- **Uma ou duas palavras, sempre com ícone** (§4, §5.2) — **sem exceção**, inclusive na
  confirmação.
- **O cartão não mostra o horário em que o agendamento foi feito.**
- **Layouts:** tablet de 1024 px organizado **por van** · celular de 390 px · Pet Shop
  organizado **por profissional**.
- Filtro **"Todas · Van 1 · …"** (Pet Móvel) ou **"Todos · {profissional} · …"**
  (Pet Shop); a escolha fica guardada no aparelho. Com taxi dog, a faixa **"Taxi dog hoje"**;
  sem taxi dog, **"leva à loja"**. `docs/arch/telas.md` §17.11.12.

**Textos da tela** (`docs/mocks/agenda-do-dia.html`):

| Momento | Texto |
|---|---|
| Cabeçalho | "{pet shop}" · **"Hoje"** · "{dia}, {data}" · setas de dia · "{n} agendamentos · {n} confirmados · {n} sem resposta" · "Atualizado às {hora}" |
| Faixa de cidade (Pet Móvel) | "{cidade} · {hora} às {hora}" |
| Dia sem agendamento | Título: "Nenhum agendamento hoje". Corpo: "Você tem {n} vagas abertas hoje em {cidades}." · sem vaga: "Você não abriu vagas para hoje." Botão: "Ver amanhã" |
| Sem conexão | "**Sem conexão desde {hora}.** A agenda abaixo pode estar desatualizada. Agendamentos novos aparecem quando a conexão voltar." Botão: "Atualizar" · **"Atualizado às {hora}" em destaque dentro da faixa**, e o do cabeçalho sai enquanto a faixa está na tela. **A agenda não fica esmaecida** — esmaecer derrubava o contraste abaixo do AAA; só a faixa vermelha avisa (`docs/telas.md`, pergunta 8; mock `agenda-do-dia.html` E2) |

> ⚠️ **"Não confirmado", nunca "Aguardando"** — "Aguardando" é status do **atendimento** (o pet
> ainda não chegou); a confirmação é do cliente. Rótulos fechados (tabela acima e
> `notificacoes.md` §2.3).

### 7.3 Vagas (Pet Móvel) e Horários (Pet Shop) ✅

Regra em `docs/arch/telas.md` §17.11.10 e `docs/arch/modelagem-dados.md` §3.5.5.2.

| Momento | Texto |
|---|---|
| Van na vaga | **"Qual van vai? · opcional"** — *"Qualquer van"* · *"Van 1"* · … |
| Van em dois lugares | *"A Van 2 já está em Santo André das 17h às 18h30. Escolha outra van ou deixe 'Qualquer van'."* |
| Teto | *"Você tem 3 vans, e está abrindo 4 horários às 15h."* + a linha com que colidiu |
| Sem van | *"Cadastre suas vans primeiro"* |
| Ocupação | *"2 de 3 com cliente"* · selo **"Só nesta semana"** · *"Vagas abertas até {data}"* |
| Capacidade do Pet Shop | *"3 profissionais atendem · até 3 clientes ao mesmo tempo"* |
| Fechar horário com cliente | *"Às 15h tem cliente agendado (Thor). Feche só os horários livres, ou cancele com o cliente pelo agendamento."* |
| Mudança que atinge cliente | **"Para sempre"** · **"Só por um período"** · botão **"Salvar e avisar {n} clientes"** |
| Van escolhida × atendeu | *"Previsto: Van X · Foi: Van Y"* |
| Van escolhida no campo (M11) | *"A Van 2 está em outro lugar nesse horário."* |
| Mais vans que vagas *(T-028)* | *"Com 1 vaga, escolha no máximo 1 van — uma para cada vaga."* |
| Van do roteiro que ficou de fora da vaga *(T-028, "Próximas semanas")* | *"A Van 2 do roteiro não está nesta vaga."* |
| Van desativada que estava escolhida *(T-028, Admin)* | *"A Van 2 estava escolhida em {n} vagas ou linhas do roteiro, que agora ficam com "Qualquer van"."* |

### 7.4 Fila do dia ✅

Regra em `docs/arch/telas.md` §17.11.12.

- **Botão grande com o próximo passo:** **Chegou → Começar banho → Pronto**. *"Pronto"* abre a
  conclusão (peso na balança e **"O que foi feito"**, ambos opcionais).
- Pet Móvel: **"Concluir e chamar o {próximo}"**.
- Fila deslizou: *"Previsto {hora} · combinado {hora}"*.
- **"Não compareceu"** só aparece depois do fim do bloco + 15 min, até o fim do dia; o esquecido, só pelo dono (§7.2).
- Remanejar pelo menu **"…"** — só recursos livres; registra *"Previsto · Foi"*.
- Atraso no trajeto: §7.1.
- ✅ ***Sem "você"*** (`docs/telas.md`, pendência 6 · `fila-do-dia.html`): o
  login é o `OPERADOR` da empresa, e o texto fala do **recurso**, nunca de quem está logado.

  | Onde | Texto |
  |---|---|
  | Resumo com filtro de profissional | *"2 atendimentos da Amanda"* — nunca *"seus atendimentos"* |
  | Aviso de 1h de atraso | *"A Van 1 está 1h atrasada no atendimento do Bob. Avise o cliente, ou às {hora} ele será consultado sobre remarcar."* — não *"Você está"* |
  | Declarar não comparecimento | *"O cliente é avisado com o valor que fica com o pet shop e pode contestar em até 24 horas. O pet shop devolve o resto do Pix em até 24 horas, e a devolução aparece para o dono em "Devolver pelo Pix"."* — não *"fica com você"*; sem valor, porque quem declara pode ser o `OPERADOR` |
  | Atraso no trajeto (§7.1) | *"Trânsito pesado hoje"* e *"Vai atrasar no trajeto?"* falam da van |

  Todo cartão tem o celular do tutor com **"Ligar"**, como a agenda (§7.2), e nenhum cartão fica
  esmaecido (AAA).

### 7.5 Taxi dog ✅

Regra em `docs/arch/telas.md` §17.11.13 · `docs/telas.md`, pendência 6 · `taxi-dog.html`.

| Onde | Texto |
|---|---|
| Motorista — abertura | **"Viagens de hoje"** · "{dia}, {data}" · **"Qual viagem este aparelho vai fazer?"**: lista das viagens (carro, placa, motorista escalado); quem está com o aparelho escolhe a viagem, e o aparelho guarda a escolha |
| Motorista — viagem em curso | cabeçalho "{pet shop} · {carro} · {placa}" + **"Trocar viagem"** |
| Motorista — sem viagem | **"Nenhuma viagem montada para hoje"** · "As viagens aparecem aqui quando o pet shop montar no painel." · **"Atualizar"** |
| Motorista — esperando o tutor | "A tolerância é de 15 min. Depois disso, siga a rota. Se o tutor pedir e o pet shop aceitar, **este carro recebe um chamado** para passar aqui de novo." — nunca *"você"* |
| Painel do dono — tutor | nome **sem artigo e sem gênero**: *"Ligar para Carla"* · *"Aviso enviado a Carla"* · *"Tata escolheu"* (§7.2) |
| "Problema nosso" | devolução **pelo pet shop, pelo Pix, em até 24 horas** (`cancelamentos.md`, topo) |
| Botão desabilitado | *as linhas abaixo (`docs/telas.md`, pendências 18 a 23) valem para o app inteiro* |
| Não se pode colocar na reserva | **É texto, não controle desabilitado** (horário sem vaga, serviço não indicado ou não disponível, pet não atendido, endereço fora da área — a opção do taxi dog sem endereço na área é a exceção, linha abaixo): sem caixa, sem botão, texto em `text-main` (7:1 ou mais), com o motivo quando houver. **Navegação continua tocável mesmo sem conteúdo** (ex.: dia sem vaga abre o dia e oferece o próximo com vaga) |
| Ação desativada | **Só para ação que existe mas ainda não está liberada** ("Em breve", passo anterior pendente, **o taxi dog sem endereço na área** — decisão de 10/12/2026): **cadeado + borda tracejada de 2 px em `text-muted` + fundo `surface` + texto em `text-main`** (15,4:1). Embaixo, uma linha diz o que falta. Nunca `bg-border` nem `opacity`. Onde não há o que liberar, vai a saída, não o botão desativado |
| Palavra | **"sem vaga"**, no dia e no horário; "Esgotado" não se usa |
| Cor com alfa | Proibida. **Única exceção: a camada escura atrás de modal ou folha** (`bg-text-main/40`): nunca leva texto, e o conteúdo do modal fica sempre sobre fundo sólido |
| `text-text-muted` | Só sobre branco ou `surface`. Sobre fundo colorido (`warning-bg`, `success-bg`, `danger-bg`, `bg-border`), `text-text-main` |
| Seletor (segmentado) | faixa `surface` + `border-border`; opções não escolhidas em `text-main`; a escolhida com quadrinho branco, verde e ✓; `radiogroup` |
| Quem a tela trata por "você" | Não personalizar pela pessoa logada vale para as telas do login compartilhado (operador). Tela só do dono pode usar "você" |
| Nome da ação de endereço | **"Adicionar endereço"** no app inteiro (carrinho, "nenhum endereço na área", Minha conta), no botão e no título do formulário. "Novo endereço" não se usa |

**Textos do painel e do back-office**:

| Momento | Texto |
|---|---|
| Cadastro do pet shop e back-office | ver `docs/telas.md`, pendências 14 e 15 · CNPJ já cadastrado, no campo: *"Este CNPJ já está cadastrado na {BRAND.name}. Se a empresa já tem conta, fale com a equipe."* (`docs/arch/telas.md` §17.11.19 item 8) |
| Erros | 404: "Não encontramos essa página." · 500: "Algo deu errado do nosso lado. Tente de novo em instantes." (pendência 26) |
| Custos | ver `docs/telas.md`, pendências 27 e 28 |
| Dados do pet shop, navegação e fechar o dia | ver `docs/telas.md`, pendências 29 a 31 |

---

## 8. A fazer

- ⬜ Conferir a microcopy contra os textos de `docs/notificacoes.md`
- ⬜ Fechar nome e slogan definitivos — **antes do lançamento**
- ⬜ Arte final do logo (SVG) — antes do lançamento
- ⬜ Teste de percepção com tutores — depois do MVP, com equipe de marketing
