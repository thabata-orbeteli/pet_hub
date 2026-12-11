# Pet Hub — Arquitetura Técnica
 
> Documento de **decisões técnicas**. O contexto de negócio e produto está em `docs/produto.md`.
> Deve ser lido por qualquer sessão do Claude Code antes de escrever código.
 
## Como este documento funciona
 
- Só entra aqui o que foi **efetivamente decidido**, com data.
- Recomendação não fechada fica em **Insights** ou na **Agenda de decisões**.
- Funcionalidade adiada vai para o **Roadmap (step 2 e step 3)** — adiar não é descartar.
- Coisa que precisa acontecer num momento futuro vai para **Pendências com gatilho**.
### Vocabulário do projeto
 
| Termo | Significa |
|---|---|
| **MVP** | o **escopo** do piloto |
| **Step 2** | a próxima versão do produto, depois do MVP |
| **Step 3** | a versão **depois** do step 2 — o que depende de funcionalidades do step 2 já em uso |
| **Estágio** | degrau **dentro de uma funcionalidade só** — ex.: medir → alertar → punir |
| **Etapa** | degrau na **ordem de construção** — E0 a E7, abaixo |
 
**As etapas de construção, em uma linha:**
 
```
E0 fundação e deploy   ·  E1 cadastros e catálogo  ·  E2 agenda e concorrência
E3 busca e reserva     ·  E3.5 telas               ·  E4 vagas, fila e custos
E5 dinheiro            ·  E6 notificações          ·  E7 endurecimento e LGPD
```

> ✅ **A E5 não é etapa do MVP** — sem gateway, o dinheiro do MVP não passa pela plataforma
> (§6). A E5 inteira vai para o **step 2**. As outras etapas seguem; o worker entra com o motor
> de notificações (E6, G35).
 
> ✅ **O MVP é um teste não oficial**: Studio Pet Móvel (3 vans) + o Pet Shop fixo de colegas da Thábata (G23) + dados
> fictícios num **ambiente de demonstração** (`docs/arch/hospedagem.md` §13.4). **O teste só começa com o MVP inteiro
> pronto** — tudo menos o step 2 — e o **lançamento oficial** vem depois da lista *"Antes do
> oficial"* (`docs/status.md` §11). **Pet Móvel, Pet Shop e taxi dog**, G21 (geocodificar o
> fornecedor), distância em km, ordenação, nota na busca, curadoria de bairro (G55) e taxi dog por
> bairro são todos MVP. `docs/arch/telas.md` §17.11.4.
>
> ⚠️ "Fase" **não é usado**. **"Onda" também não** — tudo é MVP. **Nem "no-show"** — é *não
> comparecimento*.
 
**Regras de negócio** têm documento próprio e são a fonte da verdade delas:
 
| Documento | Cobre |
|---|---|
| `docs/catalogo-servicos.md` | serviços, portes, pelagens, condições do pet, modo de cobrança |
| `docs/notificacoes.md` | régua de mensagens, janela de silêncio, taxi dog, fila do móvel, **textos** |
| `docs/cancelamentos.md` | cancelamento dos dois lados, ausência, atraso, retenção, repasse |
| `docs/multiplos-pets.md` | reserva com mais de um pet |
| `docs/custos.md` | custo da **plataforma** — infra, gateway, WhatsApp, legal e tributário |
| `docs/marca-identidade.md` | nome provisório, tokens visuais, tipografia, regras de interface e os dois registros (tutor × balcão) |
 
> ⚠️ **Não confundir `custos.md` com a área de custos do fornecedor (`docs/arch/modelagem-dados.md` §3.9).** O primeiro é
> quanto a Pet Hub gasta; o segundo é a ferramenta que o pet shop usa para ver o lucro dele.
 
---
 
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

**A numeração das seções é a original.** O §13 é §13 — só mora em
`docs/arch/hospedagem.md`.

**Regra:** cada decisão vive em **um** arquivo só. Se precisar aparecer em dois
lugares, um deles é ponteiro, não cópia.

---

## Onde entra decisão nova

Decisão nova vai para **o arquivo da área dela**, na tabela acima — não para este
arquivo. Este é o núcleo: só princípio, stack, boas práticas, escopo, pendência
com gatilho e protocolo.

Se a decisão não couber em nenhum arquivo da tabela, isso é sinal de área nova:
crie um arquivo em `docs/arch/` com o próximo número de seção livre e acrescente
uma linha na tabela. Na coluna da esquerda escreva **as palavras que alguém usa
quando vai mexer naquilo** (`models, migrations, schema`), não o nome do assunto
(`Modelagem de dados`) — é isso que faz o roteamento funcionar.

⚠️ **Se este arquivo passar de ~800 linhas, entrou algo que não é núcleo.** Por quê: ele é
lido por toda sessão antes de qualquer código — cada linha é custo fixo de contexto.

---

## 1. Princípio norteador
 
> Definido em `docs/produto.md`. Fonte única.
 
Regra derivada: **adiar a funcionalidade, nunca adiar o espaço no modelo de dados que ela
vai ocupar.**
 
### 1.1 Decisões reversíveis vs. irreversíveis
 
- **Cara de reverter** — modelagem de dados, modelo financeiro, invariantes no schema.
- **Barata de reverter** — provedor de banco, hospedagem, biblioteca.
> ⚠️ **Isso é um orçamento de atenção, não só uma classificação.** Decisão cara merece dias
> de conversa (foi o que a modelagem e o financeiro receberam). Decisão barata merece uma
> recomendação defensável e um gatilho para revisar — foi assim que o ponto 7 fechou.
 
---
 
## 2. Ponto 1 — Stack ✅
 
**Django 5 + HTMX + Tailwind · PostgreSQL 16+ · Django ORM e migrations · Postgres local
em Docker no desenvolvimento · lógica de negócio em camada de serviços.**
 
### 2.1 Linguagem e framework
 
O sistema é ~80% CRUD e fluxo transacional. Django entrega pronto auth multi-perfil,
migrations, transações e o **Django Admin**. Desenvolvimento solo em horário residual:
otimiza para *tempo até entender um bug*.
 
**Descartados:** Next.js + TypeScript; FastAPI + React separado.
 
### 2.2 Banco de dados
 
**PostgreSQL 16+.** A escolha real era contra MySQL, e não é preferência:
 
| Recurso | Postgres | MySQL 8 | Por que importa |
|---|---|---|---|
| Range types + **exclusion constraint** | Sim | **Não existe** | Solução de duplo agendamento (`docs/arch/concorrencia-agenda.md` §10.2) |
| Índice parcial | Sim | Não | A constraint só vale para agendamentos ativos |
| DDL transacional | Sim | Não | Migration que falha faz rollback completo |
| JSONB indexável | Sim | Mais fraco | Payload de webhook e de evento |
 
**Restrição derivada:** o provedor precisa permitir `CREATE EXTENSION btree_gist`.
✅ Verificado em todos os candidatos do `docs/arch/hospedagem.md` §13.
 
### 2.3 ORM e migrations
 
**Django ORM + migrations.** Exceção legítima: o cálculo de disponibilidade, isolado num
serviço.
 
### 2.4 Banco de desenvolvimento
 
**Postgres local via Docker Compose, mesma versão major da produção. Nunca SQLite.**
 
---
 
## 4. Boas práticas obrigatórias
 
### 4.1 Lógica de negócio vive em serviços, nunca em views
 
```python
# agendamentos/services.py   ← o coração, sem saber que HTTP existe
def criar_reserva(cliente, itens_por_pet, inicio):
    ...
    return reserva
```
 
⚠️ **Corolário de infraestrutura:** o **worker** (`docs/arch/hospedagem.md` §13.2) chama os **mesmos serviços**. Se a
regra estiver na view, o motor de tempo não alcança ela.
 
#### 4.1.1 Onde mora a validação — *(G39)*
 
| A regra… | Mora em | O Admin/ModelForm |
|---|---|---|
| **consulta outras linhas ou precisa de lock** — inclusive ler, pela FK, o `tipo` do fornecedor ou a `funcao` do profissional | **função no serviço** | chama o **mesmo serviço**: no `clean()` se a regra não trava, no `_post_clean()` se trava (G40) |
| **é sobre a própria linha, sem consulta** | **`Model.clean()`** — ou CHECK, quando o banco consegue expressar (§4.19) | herda pelo `full_clean()` |
 
**Por quê:** `Model.clean()` não roda no `save()` nem no `objects.create()` — só no
`full_clean()`, e só para quem lembrar de chamar. O lock só vale dentro da transação do
serviço. E o worker chama o serviço, nunca o form (§4.1).
 
**Conferência dos casos da E2.2 à E2.4** *(conferido, não reescrito)*:
 
| Caso | Etapa | |
|---|---|---|
| `validar_declaracao` — só FIXO, profissional do mesmo fornecedor e ATENDE; serviço, e `FormComDeclaracaoValidada.clean()` | E2.2 | ✅ |
| CHECKs da `RegraDisponibilidade` — fim depois do início, grade, dia da semana | E2.2 | ✅ |
| `Fornecedor.clean()` — móvel exige `duracao_vaga_minutos` | E2.3 | ✅ |
| Teto Σ vagas ≤ vans — `conferir_parada`, `conferir_duracao_vaga`, `conferir_desativacao_van`; serviço com lock, e `_post_clean` | E2.3 | ✅ |
| **`validar_declaracao_movel`** — só MÓVEL, com duração da vaga, na região declarada. Lê o Fornecedor e **consulta `AtendimentoRegiao`**: mora em `agendamentos/services/parada_movel.py`; `conferir_parada` e `conferir_padrao` chamam, e os forms do Admin também (`_post_clean` na parada, que trava; `clean()` no roteiro, que não trava) | E2.3 · T-018 | ✅ — G39(a) |
| `conferir_bloqueio` — sem reserva dentro do bloqueio (`docs/arch/concorrencia-agenda.md` §10.9 E); serviço com lock, `_post_clean` e `salvar_bloqueio` | E2.4 | ✅ |
| D3b e parada com reserva — `conferir_parada` | E2.4 | ✅ |
 
### 4.2 Identificador público em UUID
 
### 4.3 Tudo em UTC no banco, fuso apenas na apresentação
 
⚠️ **E `now()` vem de um lugar só.** Cinco regras comparam o relógio — antecedência de
30 min, tolerância de 15 min, expiração de 20 min, deslize de 20 min, atraso de 1h30.
 
✅ **O fuso de parede é `TIME_ZONE = America/Sao_Paulo`**. Com
`USE_TZ=True` o banco continua em UTC — o Django fixa a conexão em UTC, independente do
`TIME_ZONE`. O fuso vale para **apresentação** (Admin, templates) e para o **horário de
parede da `RegraDisponibilidade`** — a hora que o fornecedor declara e o cliente lê —,
convertido para UTC **só no cálculo**. Ponto único de leitura: `nucleo.tempo.fuso_parede()`,
ao lado de `agora()`. **Fuso por fornecedor não existe no MVP** — o piloto é todo no ABC;
entra só se a operação sair do fuso de São Paulo.
 
### 4.4 Usar o provedor apenas como Postgres padrão
 
**Nenhum recurso exclusivo de provedor.** É o que torna a hospedagem barata de reverter.
 
### 4.5 Faixa de horário é derivada, nunca armazenada
 
### 4.6 `origem` é campo próprio, não derivado de `ator`
 
### 4.7 Valores classificados pela plataforma são congelados no uso
 
Preço, duração, **porte**, condição `IDOSO`, **endereço da reserva** e **o horário
combinado**. **Corolário:** o que é **compra nova** usa o dado vivo.
 
### 4.8 Declaração de aptidão do fornecedor é filtro, não descoberta
 
### 4.9 Três estados, nunca dois, em toda declaração do fornecedor
 
**Modo de cobrança** · **política de condição** · **acréscimo** · **confirmação** ·
**rateio de custo** · **preço do taxi dog** *(não oferece · oferece com taxa ·
oferece incluso, `docs/arch/modelagem-dados.md` §3.5.4)*.
 
### 4.10 Telas de operação têm orçamento fechado de campos
 
**Critério:** campo cujo preenchimento **beneficia quem preenche** é seguro; campo que
beneficia **outra pessoa** fica vazio.
 
### 4.11 Onde o preço deriva de dado declarado, existe incentivo para declarar errado
 
**Corolário:** pede-se o **insumo**, nunca o resultado. Peso, não porte (`docs/arch/modelagem-dados.md` §3.3); data de
nascimento, não "é idoso" (`docs/arch/modelagem-dados.md` §3.3.2).
 
### 4.12 Todo parâmetro de regra de negócio é configurável
 
**Nada hardcoded** (G11).
 
### 4.13 Onde não dá para otimizar, medir e mostrar
 
**Corolário de captura:** quando o relatório fica para depois, **o dado ainda nasce agora**
— horários do taxi dog (G12), van no agendamento (`docs/arch/modelagem-dados.md` §3.9.3), antecedência no log (`docs/arch/modelagem-dados.md` §3.7.5),
buscas sem resultado (`docs/arch/roadmap.md` §8.20).
 
### 4.14 Declarar em lote, ajustar exceções
 
Seis vezes: **preço** · **modo de cobrança** · **horário de funcionamento** · **região** ·
**custo recorrente** · **roteiro semanal de vagas**.
 
**O dado é sempre a instância específica; a tela é que trabalha em lote.**
 
### 4.15 Toda operação financeira recompõe o rateio inteiro
 
As três fatias **não são independentes**. Mecânica em `docs/arch/financeiro.md` §14.4, e a invariante que a torna
verificável em `docs/arch/financeiro.md` §14.2.
 
### 4.16 Ajuste para baixo ≠ ajuste para cima
 
| Direção | Mecanismo | Escopo |
|---|---|---|
| **Para baixo** | estorno sobre valor **já retido** | **MVP** |
| **Para cima** — multa de remarcação · desembolo · atraso do cliente | cobrança avulsa | **Step 2, os três juntos** |
 
**O MVP não tem nenhum fluxo de cobrança avulsa.**
 
### 4.17 A âncora é o que foi combinado, nunca o estado atual da operação
 
| Situação | Contra o que se mede |
|---|---|
| Fornecedor **atrasa** | o **horário original**, nunca a última estimativa |
| Fornecedor **adianta** | o prazo do cliente **não encurta** |
 
### 4.18 A expectativa nasce certa — nunca um número que vai mudar
 
| Onde | Mostra | Não mostra |
|---|---|---|
| Horário do atendimento | faixa de ~10 min | um minuto exato |
| Serviço incluso | "Incluso" | "R$ 0,00" |
| Taxi dog incluso | "Incluso" | "R$ 0,00" |
| Taxi dog | previsão de retorno | só o horário do banho |
| Listagem de busca | preço **para aquele pet**, só com pet **e serviços** escolhidos | "a partir de R$ 45" |
| Distância | o bairro + *"~2 km do seu bairro"*, km inteiro; abaixo de 1 km, *"menos de 1 km"* — a conta parte do centroide do bairro, então o número é aproximado e diz isso | *"1,7 km"*, uma precisão que a conta não tem |
| Prazo do Pix | *"Pague até as {hora}"* | contagem regressiva |
| Móvel sem vaga aberta | *"próxima vaga: terça, 14h"* | sumir da lista |
| Avaliação | `★ 4,8 · 12 avaliações` | `★ 4,8` sozinho |
 
### 4.19 Invariante catastrófica vai para o banco; julgamento operacional vira alerta
 
| Camada | O que vai nela | Exemplo |
|---|---|---|
| **Banco** | catastrófico **e** expressável numa tabela só | dois banhos no mesmo profissional; dois na mesma van; agendamento sem recurso; webhook duplicado (`docs/arch/financeiro.md` §14.3) |
| **Serviço** | catastrófico mas **não expressável numa constraint** — ou regra com mensagem amigável | **teto de vagas × vans**, **vagas ocupadas × vagas da parada**, antecedência, aptidão |
| **Alerta** | o fornecedor decide, o sistema só mostra | capacidade física, teto de tempo fora, rota interna da vaga, **pets separados na volta** (salvo o P5, `docs/arch/modelagem-dados.md` §3.5.4.2) |
 
> ⚠️ **Não expressável numa constraint ≠ não crítico.** Na camada de serviço, a regra
> crítica precisa de **lock** para valer sob concorrência — `docs/arch/concorrencia-agenda.md` §10.8.
 
### 4.20 Número que alguém vai agir em cima precisa dizer o que decide
 
**Um número correto e mal rotulado produz a decisão errada.**
 
Casos: margem × resultado rateado (`docs/arch/modelagem-dados.md` §3.9.5) · avaliação sem a quantidade ao lado (§4.18) ·
retenção de 50% sem o total como referência (`notificacoes.md` §10).
 
**O problema nunca é o cálculo, é o que a pessoa conclui dele.**
 
### 4.21 Modelar a decisão que o operador já toma, não a que o sistema saberia tomar
 
**O teste:** *nesse momento, o que essa pessoa já tem na cabeça?* Se ela já tem a resposta,
o campo existe para ela declarar. **E o inverso vale:** não pedir o que ela ainda não
pensou.
 
Casos: a vaga tem `vagas` e não `van_id` (`docs/arch/modelagem-dados.md` §3.5.5.2) · o teto de tempo fora é em minutos, não
múltiplo (`docs/arch/modelagem-dados.md` §3.5.4.2) · a rota do móvel é publicada, não descoberta.

> ✅ No primeiro caso, a vaga
> é `vagas`, sem van obrigatória: quem só sabe *"3 horários às 15h"* declara só
> isso. Mas quem **já sabe** que a Van 2 vai estar em Santo André pode **declarar**
> (`docs/arch/modelagem-dados.md` §3.5.5.2) — é o mesmo teste aplicado a quem tem a resposta. Opcional é o que separa as duas
> metades da regra.
 
### 4.22 Capacidade só é derivada quando o sistema enxerga todo o tempo que ela consome
 
```
FIXO      capacidade DERIVADA    duração dos serviços = tudo que consome o dia
MOVEL     capacidade DECLARADA   falta o deslocamento entre clientes
```
 
**O teste:** *existe algum consumo de tempo que o sistema não tem em nenhuma tabela?*
 
Corolário: **capacidade declarada precisa de um teto verificável** (`docs/arch/modelagem-dados.md` §3.5.5.6).
 
> ✅ **No fixo, a jornada do profissional é o consumo que faltava**. Por isso o
> cálculo respeita `RegraDisponibilidade.profissional_id` e desconta `Bloqueio` (`docs/arch/modelagem-dados.md` §3.5.3,
> `docs/arch/concorrencia-agenda.md` §10.8 D2) — senão o sistema assume que todos trabalham em todo horário da loja.
 
### 4.23 Falha silenciosa é pior que falha barulhenta
 
O app pode estar **no ar, respondendo, e mesmo assim quebrado**.
 
**Toda tarefa que roda sozinha precisa de um sinal de vida** — não basta existir, precisa
provar que rodou. Implementação em `docs/arch/hospedagem.md` §13.5.
 
#### 4.23.1 A varredura — onde isso morde
 
| # | Falha | Por que é silenciosa | Onde se resolve |
|---|---|---|---|
| 1 | **Worker morto** | app no ar, nada dispara | ✅ **`docs/arch/hospedagem.md` §13.5 — E0** |
| 2 | ⚠️ **Webhook de pagamento que não chega** | **o cliente pagou e o agendamento expirou** | ✅ **`docs/arch/financeiro.md` §14.5 — E5, step 2**. No MVP o equivalente é o **Pix recebido e não confirmado** pelo fornecedor: fica visível como **"Pagamento pendente"** na agenda do dia (`docs/arch/modelagem-dados.md` §3.7.3, T-017); o pendente **expira em 20 min** (T-067) e o horário fica livre; o tutor que pagou depois do prazo é a borda **G71** — quem devolve é o pet shop, e a tela de *"Reserva expirada"* diz *"Se você já fez o Pix, fale com o {pet shop}"* |
| 3 | ⚠️ **Estorno recusado pelo gateway** | marcamos `ESTORNADO`, o dinheiro não voltou | ✅ **`docs/arch/financeiro.md` §14.5 — E5, step 2** — sem gateway no MVP |
| 4 | **Geração do horizonte de vagas que para** | o cliente vê *"sem horários"*, não vê erro | ✅ **E4** — alerta de horizonte curto |
| 5 | **Template reprovado, ou WABA bloqueada** | o sistema acha que enviou | ✅ **`docs/arch/motor-notificacoes.md` §15.2 — E6** |
| 6 | **`pg_dump` semanal que falha** | backup que não existe | ✅ **E0** — mesmo alerta do worker |
| 7 | **Repasse semanal que não roda** | o fornecedor reclama — mas **depois** | ✅ **`docs/arch/financeiro.md` §14.5 — E5, step 2** — sem repasse no MVP |
| 8 | **Agenda do dia sem conexão** | a atualização de 60 s falha e o painel continua mostrando a agenda velha como se fosse a atual — o agendamento novo não aparece | ✅ **E3.5** — estado *"sem conexão"* visível na agenda (`docs/arch/telas.md` §17.11.5) |
 
#### 4.23.2 A regra derivada
 
> **Toda operação que "deu certo" sem confirmação de um terceiro precisa de
> reconciliação.**
 
Marcar `PAGO` porque mandamos a cobrança, `ESTORNADO` porque pedimos o estorno, ou
`ENVIADO` porque a API respondeu 200 — **é registrar intenção, não fato**. Onde há
terceiro, o estado real está **lá**.
 
**E não é correção pendente** — é requisito que entra junto com a funcionalidade que o
cria.
 
---
 
## 5. Sequenciamento web → app nativo ✅
 
MVP é **web responsivo / PWA único**. Quando o app nativo entrar, reaproveita-se ~75% do
sistema; adiciona-se API por cima dos **mesmos serviços**.
 
Motivo técnico legítimo para o nativo: **gatilho por aproximação** exige localização em
background.
 
---
 
## 6. Escopo do MVP — decisões tomadas
 
| Item | Decisão | Data |
|---|---|---|
| Fornecedor **móvel** · notificações completas | Fica no MVP | 23/08 |
| **Múltiplos pets**, sequencial **e** paralelo | Fica no MVP | 25/08 |
| **Peso do pet + porte derivado** | Fica no MVP | 25/08 |
| **Condições — `atende` + `acrescimo_minutos`** | Fica no MVP | 25/08 |
| **Grade de agenda de 30 min** | Fica no MVP | 25/08 |
| **Cliente escolhe o horário; o sistema atribui o recurso** | Fica no MVP | 25/08 |
| **Taxi dog: viagem, veículo, motorista com placa** | Fica no MVP | 25/08 |
| **Captura imediata do pagamento**, Pix e cartão | **Step 2** — no MVP, Pix direto ao fornecedor | **15/11** |
| **Snapshot linha a linha** (`ItemAgendamento`) | Fica no MVP | 26/08 |
| **`status` e `confirmacao` separados** · **`EXPIRADO`** | Fica no MVP | 26/08 |
| **Log append-only com `ator` e `origem`** | Fica no MVP | 26/08 |
| **Remarcação tardia livre, limitada a 2 por reserva** | Fica no MVP | 26/08 |
| **`Regiao` curada** · **piloto no ABC** · **endereço com snapshot** | Fica no MVP | 27/08 |
| **`funcao` exclusiva** · **`inicio` × `inicio_previsto`** | Fica no MVP | 27/08 |
| **Motor de tempo com broker no Postgres** | Fica no MVP | 27/08 |
| **`Empresa` acima de `Fornecedor`** · **`Van` ≠ `Veiculo`** | Fica no MVP | 29/08 |
| **Área de custos do fornecedor** — recorrência, rateio, margem por van | Fica no MVP | 29/08 |
| **A vaga é a disponibilidade do móvel**, declarada | Fica no MVP | 30/08 |
| **`Agendamento.van_id`** · **teto vagas ≤ vans** · **roteiro semanal** | Fica no MVP | 30/08 |
| **Registrar buscas sem resultado** | Fica no MVP | 30/08 |
| **Vaga por CIDADE no piloto** | Fica no MVP | 31/08 |
| **Worker separado** · **sinal de vida + `/health/`** · **`pg_dump` para o R2** | Fica no MVP | 31/08 |
| **Fornecedor absorve a taxa do gateway**, em linha separada | **Step 2** — sem gateway no MVP | **15/11** |
| **A taxa sai de quem retém; se ninguém retém, a plataforma absorve** | **Step 2** | **15/11** |
| **Comissão incide sobre o total da reserva, incluindo taxi dog** | **Step 2** — sem comissão no MVP, G64 | **15/11** |
| **`MovimentoFinanceiro` append-only + invariante soma zero** | **Step 2** | **15/11** |
| **Webhook: grava, responde 200, processa depois** | **Step 2** | **15/11** |
| **Reconciliação por reserva e de saldo** | **Step 2** | **15/11** |
| **Cartão tokenizado com opt-in** — *"salvar para a próxima?"* | **Step 2** | **15/11** |
| **Motor de notificações por varredura**, não fila de disparos | Fica no MVP | **07/09** |
| **`MensagemEnviada` com `UNIQUE`, `SUPRIMIDA` e `status_entrega`** | Fica no MVP | **07/09** |
| **Aviso de deslize da fila a partir de 20 min** | Fica no MVP | **07/09** |
| **Fornecedor não recebe WhatsApp** — com agenda do dia na 1ª tela | Fica no MVP | **07/09** |
| **Isolamento em camada única, com teste entre empresas** | Fica no MVP | **07/09** |
| **Anonimização em vez de exclusão física** | Fica no MVP | **07/09** |
| **Faixas idade→`IDOSO`** — 10/10/8/7 e gato 10 | Fica no MVP | **07/09** |
| **Capacidade física (banheiras etc.)** | **Não modelada** | 25/08 |
| **Qualquer cobrança avulsa** | **Fora do MVP** — §4.16 | 26/08 |
| **Modelo B — demanda livre, rota depois** | **Descartado** | 30/08 |
| **VPS próprio** · **worker no mesmo container** | **Descartados** | 31/08 |
| **Devolver retenção se o slot for reocupado** | **Descartado** — `cancelamentos.md` §3.6 | **07/09** |
| **WhatsApp para o fornecedor** | **Descartado** — `notificacoes.md` §9.1 | **07/09** |
| **Guardar número de cartão** | **Proibido** — `docs/arch/seguranca-lgpd.md` §16.3 | **07/09** |
| **Ambiente de staging** | **Step 2**, com a E5; no MVP, **ambiente de demonstração** (`docs/arch/hospedagem.md` §13.4) | **15/11** |
| **Curadoria de bairro** · **ordenações da busca** · **taxi dog** | **Fica no MVP** — curadoria de bairro antes do piloto (G55) | **15/11** |
| **Multa de remarcação · ajuste de valor · taxa por atraso** | **Step 2, os três juntos** | **07/09** |
| **Refinar `IDOSO` por raça** | Step 2 (`docs/arch/roadmap.md` §8.14) | **07/09** |
| **Seletor de unidade e consolidado** | Step 2 (`docs/arch/modelagem-dados.md` §3.9.1) | 29/08 |
| **Ida e volta do taxi dog separados** | Step 2 (`docs/arch/roadmap.md` §8.18) | 27/08 |
| **Raio real** · **pré-autorização** | Step 2 | **19/11** |
| **Cliente escolher o profissional** · **horário por profissional** | Step 2 | 25/08 |
| **Otimizador de rota** · **login do profissional** · **recorrência** | Step 2 | 25/08 |
| **Reconfirmação de peso de filhote** — e é **tela**, não mensagem | Step 2 | 25/08 |
| **Na E0 sobe só o WEB** | Recorte — o worker entra **com o motor de notificações** (G35, T-021) | **15/11** |
| **`static/css/output.css` versionado no Git** — produção sem Node | Fica no MVP | **10/09** |
| **`settings.py` fail-closed** — `SECRET_KEY`, `DEBUG`, `ALLOWED_HOSTS` | Fica no MVP | **10/09** |
| **Hook de pre-commit é git hook (`.githooks/`), não `.claude/`** | Fica no MVP | **10/09** |
| **Render Ohio + Neon `aws-us-east-2`** — gratuito do Neon não tem Virginia | Fica no MVP | **11/09** |
| **Recurso atribuído na criação** · **CHECK de um recurso por agendamento** | Fica no MVP | **16/09** |
| **Regra de disponibilidade por profissional — no cálculo, sem tela** | Fica no MVP | **16/09** |
| **Locks do teto de vagas e da parada** · **ordem de lock com desempate** | Fica no MVP | **16/09** |
| **Tela de jornada por profissional** | Step 2 (`docs/arch/roadmap.md` §8.12) | **16/09** |
| **E3.5 — telas de busca, carrinho e agenda do dia** | Entra antes da E4 | **25/09** |
| **Etapa não fecha sem tela** | Fica no MVP — `docs/arch/telas.md` §17.4 | **25/09** |
| **Fixo e móvel entram juntos no piloto** · **taxi dog no MVP e curadoria de bairro antes do piloto (G55)** | Fica no MVP | **14/11** |
| **Cliente escolhe o horário, o sistema atribui o profissional** — confirmado; escolha de profissional segue no step 2 (`docs/arch/modelagem-dados.md` §3.5.6, `docs/arch/roadmap.md` §8.11) | Fica no MVP | **14/11** |
| **Nome de marca provisório "Auzza"** — o nome interno (`pet_hub`, apps, banco) **não muda** · **marca é configuração**: `BRAND` no `settings` + context processor, tokens no `@theme`. A **implementação é tarefa da fila**, não decisão de código desta data (`docs/marca-identidade.md`) | Fica no MVP | **14/11** |
| **Motivo do atraso na mensagem** — trânsito só com declaração **e** medição; `ATRASO_INFORMADO` no log; `deslocamento_medio_minutos` vale também para o móvel (`notificacoes.md` §6.4, N9) | Fica no MVP | **14/11** |
| **Busca sem cadastro** — o visitante busca sem conta; região por botão (cidades curadas e ativas) ou por CEP (ViaCEP pelo servidor + `RegiaoFaixaCep`); CEP no corpo de um POST, nunca na URL, nunca persistido nem logado (`docs/arch/modelagem-dados.md` §3.8.7) | Fica no MVP | **14/11** |
| **Regime Max** — a Thábata aprova plano e PR; fila em `docs/fila.md`; lista de parada; merge automático restrito (`claude/orquestracao-e-modelos.md` §10) | Processo | **14/11** |
| **Sexo do pet opcional no cadastro (`Pet.sexo`), decidindo o artigo** — com sexo, artigo; sem sexo, sem artigo; nos templates da Meta o artigo vai dentro da variável (`docs/arch/modelagem-dados.md` §3.3, `marca-identidade.md` §5.2.1, `notificacoes.md` N10, G54) | Fica no MVP | **14/11** |
| **Taxi dog com preço em três estados** — não oferece · oferece com taxa · oferece incluso; **valor 0 = incluso**, na tela "Incluso"; cobrado por reserva (`docs/arch/modelagem-dados.md` §3.5.4, `architecture.md` §4.9) | Fica no MVP | **14/11** |
| **Busca:** sem cadastro · filtro `Todos · Pet Shop · Pet Móvel · Oferece taxi dog` só com 2+ tipos na região · nomes "Pet Shop" e "Pet Móvel", nunca "loja" · **o cartão mostra o bairro + "~N km do seu bairro"** · seletor de serviços depois do pet, nenhum marcado · preço só com pet e serviços · "próxima vaga" sem faixa · sem resultado não afirma o motivo (`docs/arch/modelagem-dados.md` §3.8.6, G57) | Fica no MVP | **14/11** |
| **Carrinho:** os serviços de um pet são sempre feitos **em sequência**; dois pets ao mesmo tempo só com dois profissionais livres (Pet Shop) ou duas vans do mesmo fornecedor (Pet Móvel) · observação repetida com *"Confira antes de seguir"* · prazo de cancelamento sem custo por pet antes de pagar · taxi dog em linha própria no total, e com o estado de fora do bairro (`docs/arch/telas.md` §17.11.2) | Fica no MVP | **14/11** |
| **Serviço bloqueado ou indisponível para o pet, com o motivo, sem esmaecer** — "nem aparece" só para o que não é oferecido em nenhum perfil (`catalogo-servicos.md` §5, §5.7, §6.2, G53) | Fica no MVP | 27/10 |
| **Escolher horário:** faixa de ~10 min; faixa de dias rolável, dia escolhido sempre visível; **dias sem vaga nunca somem** — "sem vaga" em texto, sem esmaecer, e o dia continua tocável (`marca-identidade.md` §6.8, §7.5); dois pets: **em sequência primeiro, selo "Mais comum"** (`docs/arch/telas.md` §17.11.3) | Fica no MVP | **14/11** |
| **Agenda do dia na E3.5:** só a agenda — o dono tem "Recebi o Pix" e "Cancelar por falta de pagamento"; o resto é leitura —, atualiza a cada 60 s, estado sem conexão; rótulos "Confirmado" · "Não confirmado" · "Sem resposta"; **contrapartida do N3 — o destaque é o selo "1ª vez"** (`docs/arch/telas.md` §17.11.5, `architecture.md` §4.23.1 caso 8, G56) | Fica no MVP | **14/11** |
| **Fluxo validado da E3.5** — busca (com ou sem conta) → carrinho → horário → carrinho com "Confirmar agendamento" → `AGUARDANDO_PAGAMENTO`, e para (`docs/arch/telas.md` §17.11) | E3.5 | **14/11** |
| **Van escolhida na vaga, opcional** — até o nº de vagas; sem escolha = "Qualquer van"; preferência de rota, não contrato; ocupada na reserva → outra van, "Previsto · Foi"; tutor nunca vê a van (`docs/arch/modelagem-dados.md` §3.5.5.2, §3.5.5.10, G59) | Fica no MVP (E4) | **14/11** |
| **Sugestão automática de van** · por GPS só com app nativo | Step 2 (`docs/arch/roadmap.md` §8.20) | **14/11** |
| **Sem página própria do pet shop** — da busca direto ao carrinho, com nome, tipo e endereço no topo (`docs/arch/telas.md` §17.11.7) | Fica no MVP | **14/11** |
| **Avaliação do pet shop coletada no MVP**; a nota só aparece com 10+ avaliações, sempre com a quantidade; nota na busca com a T-039 (`docs/arch/telas.md` §17.11.7, `cancelamentos.md` §8.1) | Fica no MVP | **14/11** |
| **Conta do tutor** — nome, celular com WhatsApp, e-mail e senha, todos obrigatórios; celular e e-mail únicos; entrar com "Celular ou e-mail" + senha; recuperação por e-mail; sem endereço e sem CPF (`docs/arch/telas.md` §17.11.8, L24) | Fica no MVP | **14/11** |
| **Código de acesso pelo WhatsApp** | Step 2 | **14/11** |
| **Cadastro do pet em uma página, três blocos**; nascimento por mês e ano grava o dia 1; bravo e necessidades com Sim/Não sem pré-marcação (`docs/arch/telas.md` §17.11.9) | Fica no MVP | **14/11** |
| **Vagas (Pet Móvel) e Horários (Pet Shop)** — padrão + próximas semanas; exceção de um dia só sem reserva; com cliente só muda o nº de vagas (`docs/arch/telas.md` §17.11.10) | Fica no MVP (E4) | **14/11** |
| **Pedido de remarcação quando o dono muda horário ou roteiro** — "Para sempre" × "Só por um período"; sem resposta, o horário antigo vale; **não é cancelamento do fornecedor** (`docs/arch/telas.md` §17.11.11, `notificacoes.md` N13) | Fica no MVP (E4) | **14/11** |
| **Agenda do dia e fila do dia** — três tamanhos, por van ou por profissional; selo "Remarcação pedida"; fila com o próximo passo em botão grande (`docs/arch/telas.md` §17.11.12) | E3.5 (leitura) · E4 (ações) | **14/11** |
| **Tolerância de espera do motorista e da van: 15 min** · tutor não desceu / ninguém em casa (`docs/arch/telas.md` §17.11.13, `notificacoes.md` §8, N2, N12) | Fica no MVP | **14/11** |
| **Busca do taxi dog não realizada** — só com prova; a reserva não cai na hora; 15 min para o tutor responder; remarcar com taxi dog = encerrar + reserva nova, **sem cobrança avulsa** (`cancelamentos.md` §4.4, G63) | Fica no MVP | **14/11** |
| **Chat in-app tutor ↔ fornecedor/motorista** — estilo iFood ↔ entregador; **depende do login individual do profissional e entra junto com ele** (`docs/arch/roadmap.md` §8.3); só com a reserva em andamento, fecha depois; sem expor telefone; histórico é evidência de contestação, com prazo de retenção/anonimização (`docs/arch/seguranca-lgpd.md` §16.4). No MVP: botão "Ligar" + mensagens de passo pelo WhatsApp (`notificacoes.md` §9.1) | Step 2 | **14/11** |
| **Catálogo em lote e "O que atendo"** — **preço e tempo por porte** + acréscimo por pelagem (tempo sempre; valor opcional, "Cobro a mais por pelagem"); **sem multiplicadores** (K6); regerar mantém os ajustes à mão (`docs/arch/telas.md` §17.11.14, `catalogo-servicos.md` §5.6, G24, L25) | Antes do piloto aberto | **14/11** |
| **Resultado do mês** — margem da van × resultado com rateio no Pet Móvel; loja inteira no Pet Shop (`docs/arch/telas.md` §17.11.15) | Fica no MVP | **14/11** |
| **Resultado por funcionário** | Step 2 (`docs/arch/modelagem-dados.md` §3.9.6) | **14/11** |
| **Telas finais do tutor e do painel** — meus agendamentos, cancelar, remarcar, consulta por atraso, avaliar, contestar; fechar o dia, relatório básico, minha confiabilidade (`docs/arch/telas.md` §17.11.16, §17.11.17) | Fica no MVP | **14/11** |
| **Toda tela em celular, tablet e desktop**, nas versões Pet Móvel e Pet Shop (com e sem taxi dog) — **exceto a do motorista do taxi dog, celular e tablet**; mocks em `docs/mocks/` (`docs/arch/telas.md` §17.4, §17.11.6) | Regra de trabalho | **14/11** |
| **Migração da carteira do pet shop** — o dono pré-cadastra tutor + pets, programa os banhos fixos e passa o acesso ao cliente; depende do agendamento recorrente (`docs/arch/roadmap.md` §8.5); quatro pré-requisitos em aberto; **sem espaço reservado no modelo agora** (`docs/arch/roadmap.md` §8.22, `docs/arch/seguranca-lgpd.md` §16.7) | **Step 3** (`docs/arch/roadmap.md` §8.22) | **15/11** |
| **O MVP é um teste não oficial** — Studio Pet Móvel (3 vans) + Pet Shop fixo de colegas (G23) + dados fictícios num ambiente de demonstração (`docs/arch/hospedagem.md` §13.4); **o teste só começa com o MVP inteiro pronto** (tudo menos o step 2); o **lançamento oficial** vem depois da lista *"Antes do oficial"* (`docs/status.md` §11) | Escopo | **15/11** |
| **Sem ondas: G21, distância em km, ordenação e nota na busca são MVP**, como a curadoria de bairro (G55) e o taxi dog por bairro (topo, `docs/arch/telas.md` §17.11.4) | Fica no MVP | **15/11** |
| **Pagamento no MVP: Pix direto ao fornecedor, antecipado** — a plataforma **não toca no dinheiro** e **não há gateway**; chave Pix nos dados de recebimento da `Empresa` (`docs/arch/modelagem-dados.md` §3.9.1); o fornecedor confirma na agenda do dia: *"Recebi o Pix"* (`AGUARDANDO_PAGAMENTO` → `AGENDADO`) e *"Cancelar por falta de pagamento"* — vira `CANCELADO` com origem `CLIENTE`, decidido em 09/12/2026 (`docs/arch/modelagem-dados.md` §3.6.5, §3.7.3) | Fica no MVP | **15/11** |
| **Seletor de pagamento** — Pix ativo; **cartão, Apple Pay e Google Pay desabilitados, com "Em breve"** | Fica no MVP | **15/11** |
| **Gateway e a escolha dele** (`docs/arch/roadmap.md` §9.3 vira lista de candidatos) · **split, subconta, escrow** · **cartão e carteiras** · **cartão salvo** (`docs/arch/financeiro.md` §14.7) · **confirmação automática do Pix por webhook** · **expiração automática de 20 min** · **`MovimentoFinanceiro` e reconciliação** (`docs/arch/financeiro.md` §14) | **Step 2** · *a expiração de 20 min está no MVP, sobre a confirmação manual do Pix (`docs/arch/modelagem-dados.md` §3.7.3)* | **19/11** |
| **Sem comissão no MVP** — decidir antes do oficial (**G64**) | Fica no MVP | **15/11** |
| **Retenção e estorno continuam sendo a regra** (`cancelamentos.md`) e aparecem nas telas — no MVP **quem aplica é o fornecedor, fora da plataforma**; o texto diz quem devolve (*"O {pet shop} devolve R$ X pelo Pix"*); **status, origem e antecedência continuam gravados** (`docs/arch/modelagem-dados.md` §3.7.4, `docs/arch/concorrencia-agenda.md` §10.10 item 3) | Fica no MVP | **15/11** |
| **Modelo final de pagamento = gateway com subconta do fornecedor; o Pix direto ao fornecedor é temporário, só do MVP** (não tem custo nem depende de gateway). No modelo final o tutor paga pelo app, o valor fica **retido na subconta do pet shop dentro do gateway** e **nunca transita pela conta da empresa** (`docs/arch/roadmap.md` §9.3, `custos.md` §5.3); a plataforma comanda a liberação via API (repasse semanal, `cancelamentos.md` §6) e o split separa a comissão (`docs/arch/financeiro.md` §14) | Destino: **step 2** · MVP: temporário | **18/11** |
| **Confirmação do Pix no MVP:** *"Recebi o Pix"* confirma com o valor, sem desfazer; *"Cancelar por falta de pagamento"* desde a criação, até a reserva expirar — o tutor é avisado, sem retenção e fora da confiabilidade dos dois lados, e o horário volta a ficar livre; **só o dono vê valor e botões**, o `OPERADOR` vê *"Pagamento pendente"* e *"Ligar"* (`docs/arch/modelagem-dados.md` §3.7.3) | Fica no MVP | **18/11** |
| **Celular do tutor visível ao dono e ao `OPERADOR`** na agenda do dia, com *"Ligar"* (`docs/arch/seguranca-lgpd.md` §16.2) | Fica no MVP | **15/11** |
| **Motorista e banhista entram como `OPERADOR` da empresa** — login individual segue no step 2 (`docs/arch/roadmap.md` §8.3); as telas não personalizam pela pessoa logada · *van, profissional e viagem são filtros guardados no aparelho (`docs/telas.md`, pendência 6; `docs/arch/telas.md` §17.11.12, `docs/arch/telas.md` §17.11.13)* | Fica no MVP | **19/11** |
| **Worker entra com o motor de notificações**, construído no MVP com **envio só em log**; o envio real é step 2, e o worker roda só local até o teste (G2, G35, `docs/arch/motor-notificacoes.md` §15) | Fica no MVP | **15/11** |
| **E5 não é etapa do MVP** (topo) | **Step 2** | **15/11** |
| **Backup** — o MVP não tem dado real; o plano pago (G1) fica **antes do oficial** | Recorte | **15/11** |
| **O agente faz os merges; fila sem supervisão** — campo `merge` da fila com padrão **`auto`**; **`manual` quando a tarefa tem revisor de agenda, financeiro ou notificações** (campo Revisores), porque ali o CI verde não prova o comportamento; **tarefas "fechar …" (T-047 a T-051) sempre `manual`**, porque o PR do fechamento leva os achados da revisão e eles precisam ser lidos antes de a etapa ser dada como fechada. **Merge sem toque nas tarefas `auto` até o oficial** (o toque volta antes do oficial, G50): quem decide é o portão do merge, hook `PreToolUse`, porque regra de permissão não separa `auto` de `manual` e um `allow` de hook não vence regra `ask`; valem CI verde, revisores sem bloqueante e lista de parada. **`scripts/rodar-fila.sh`** roda a fila uma sessão por vez; parada vira **issue `decisão`**, pedido vira **issue `aplicar`**; **"decida e registre, com limite"** (`claude/orquestracao-e-modelos.md` §10.4.1, §10.4.2, §10.5) | Processo | **19/11** |
| **Sem custo novo antes do teste:** geocodificação e geolocalização são step 2 (a coordenada do fornecedor é digitada pela dona na aprovação, no back-office, só Pet Shop; T-038); envio real de WhatsApp é step 2 e o motor simula no MVP. Tudo o que é operação do dia do pet shop está no MVP e funcional antes do teste. A exclusão de conta vai para antes do oficial *(Thábata — fila: T-038, T-039, T-022, T-042)* | Recorte | **19/11** |
| **Pix com prazo de 20 min no MVP** — sem *"Recebi o Pix"* no prazo, a reserva expira sozinha (`EXPIRADO`, origem `SISTEMA`) e o horário fica livre; **sem confirmação depois do prazo**; *"Cancelar por falta de pagamento"* só até expirar; tutor vê *"Reserva expirada"*; agenda do dono com *"expira às {hora}"*; **cancelar antes do Pix não custa nada**, mesmo com −4h (`docs/arch/modelagem-dados.md` §3.7.3, §3.7.4, `docs/arch/concorrencia-agenda.md` §10.4, T-067; `docs/telas.md` pergunta 12) | Fica no MVP | **19/11** |
| **Devolução no MVP: pelo pet shop, pelo Pix, em até 24 horas**, fora da plataforma — *"O {pet shop} devolve pelo Pix · R$ X"*; o prazo entra no termo de adesão (G65); *"Total pago"* vira *"Total da reserva"* (`cancelamentos.md`, topo; pendência 5) | Fica no MVP | **19/11** |
| **Crédito no app em vez de devolução** — crédito com o pet shop ou saldo na plataforma, depois das exigências legais (**G69**, `docs/arch/roadmap.md` §8.14) | **Step 2** | **19/11** |
| **Endereços do tutor e endereço padrão** — *"Endereço do atendimento"* no carrinho só com Pet Móvel ou taxi dog; *"Adicionar endereço"* por CEP com S/N e *"Salvar como"*; fora da área, desativado com o motivo; o primeiro salvo vira padrão; apagar o padrão com 2+ restantes deixa sem padrão (`docs/arch/modelagem-dados.md` §3.8.4, `docs/arch/telas.md` §17.11.2, §17.11.8, T-062; pergunta 11, pendência 7) | Fica no MVP | **19/11** |
| **Recuperação de senha** — link de 1 h, uso único; nenhuma tela revela se o e-mail tem conta; depois de salvar, o tutor entra de novo (`docs/arch/seguranca-lgpd.md` §16.6, `docs/arch/telas.md` §17.11.8, T-014; pendência 8) | Fica no MVP | **19/11** |
| **Busca com distância e ordenação** — `Distância · Preço · Nota`; Pet Móvel no topo por distância; preço = total da reserva; nota com 10+ primeiro; *"~N km do seu bairro"*; limite na busca por CEP (*"Muitas tentativas…"*) (`docs/arch/modelagem-dados.md` §3.8.6, `docs/arch/telas.md` §17.11.1, T-039, T-041; pergunta 10, pendências 10 e 12). **Ordenar por disponibilidade → step 2** *(20/11)* | Fica no MVP | **19/11** |
| **Painel da equipe** — interno, desktop e tablet: Hoje · Fornecedores · Clientes · Demanda · Mensagens simuladas · Saúde; Pix pela hora em que expira; *"Ainda não disponível"* para bloco sem dado (`docs/arch/telas.md` §17.11.18, T-065; pergunta 10, pendência 9) | Fica no MVP | **19/11** |
| **Fila do dia e taxi dog sem personalizar pela pessoa logada** — van, profissional e viagem são filtros guardados no aparelho; textos sem *"você"* (`docs/arch/telas.md` §17.11.12, §17.11.13, `docs/arch/roadmap.md` §8.3; pendência 6) | Fica no MVP | **19/11** |
| **Pet que faleceu** — vai para *"Histórico"*, com desfazer; reservas futuras canceladas sem custo, mesmo com −4h; o tutor escolhe os outros pets da reserva; origem `CLIENTE` (`docs/arch/modelagem-dados.md` §3.3, §3.7.4, T-063; pergunta 13, pendência 11) | Fica no MVP | **19/11** |
| **Autocadastro do fornecedor** — `/para-pet-shops` e *"Tenho um pet shop"* no rodapé do tutor; **CNPJ obrigatório** (só dígitos verificadores) e **razão social** separada do nome; etapas com rascunho; status `RASCUNHO → EM_ANALISE → APROVADO \| RECUSADO`, `APROVADO ↔ PAUSADO`; **aparece na busca só `APROVADO` com catálogo e vaga**; **aprovação sempre manual, pela dona**, recusa com motivo, aviso por e-mail; **CNPJ já cadastrado é recusado** (`Empresa.cnpj` segue único — multi-unidade é a mesma `Empresa`); **coordenada digitada pela dona na aprovação, só Pet Shop** (sem geocodificador); Pet Móvel só cidades; uma conta por celular, tutor e dono na mesma conta (`docs/arch/telas.md` §17.11.19 A; T-069, T-070) | Fica no MVP | **21–22/11** |
| **Chave Pix do fornecedor** — CNPJ, e-mail, celular ou aleatória; **formato de CPF recusado**; a dona confere o recebedor no app do banco na aprovação; o checkout mostra *"Confira se o recebedor é {razão social}"* (`docs/arch/telas.md` §17.11.19 B; T-071) | Fica no MVP | **21–22/11** |
| **Mudança que exige análise fica pendente; até a dona aprovar, vale o aprovado** — CNPJ novo, chave Pix nova e endereço da loja; recusada, os dados antigos continuam (`docs/arch/telas.md` §17.11.19 C; T-071) | Fica no MVP | **21–22/11** |
| **Pausar fornecedor não mexe em reserva existente** — pausa só tira da busca e impede reserva nova *(o bloqueio de cliente saiu do MVP em 09/12: step 2)*; **histórico de ações administrativas só de inserção** (`docs/arch/telas.md` §17.11.19 D; T-069, T-072). Pausa com cancelamento pela plataforma → **step 2** (`docs/arch/roadmap.md` §8.25) | Fica no MVP | **21–22/11** |
| **Back-office da dona, com ações** — em análise, mudanças pendentes lado a lado, fichas, clientes, o painel de hoje (§17.11.18); **"Movimentado pelo app"** (Pix confirmado − devoluções; nunca "ganhos"); confirmação em toda ação; atualiza a cada 1 min; permissão **"ver custos da plataforma"** só da dona. **O Django Admin fica só para emergência** (`docs/arch/telas.md` §17.11.19 E; T-072, T-073, T-074) | Fica no MVP | **21–22/11** |
| **Dados do pet shop e logins da equipe** — "Dados do pet shop" reaproveita os formulários do cadastro; **`OPERADOR` com usuário `{empresa}.{posto}`**, senha do dono, sessões encerradas ao desativar ou trocar a senha; *"Entrar"* aceita e-mail, celular ou usuário; **mudança de cadastro vale para reservas novas e nunca cancela nada sozinha**; van ou profissional com reserva futura não sai (`docs/arch/telas.md` §17.11.19 F; T-076) | Fica no MVP | **21–22/11** |
| **Navegação do painel** — menu fechado; **o operador vê só agenda, fila e taxi dog**; *"Fechar o dia"* em Vagas/Horários, atalho na agenda só para o dono; "não personalizar" vale para o login compartilhado (`docs/arch/telas.md` §17.11.19 G; T-075) | Fica no MVP | **21–22/11** |
| **Contato da equipe em configuração** — WhatsApp (`wa.me`) e e-mail, nunca fixos no código (`docs/arch/telas.md` §17.11.19 H) | Fica no MVP | **21–22/11** |
| **Verificação automática do CNPJ** (G72) · **chave Pix substituída pela subconta do gateway** · **pausa com cancelamento pela plataforma** (`docs/arch/roadmap.md` §8.23–8.25) | **Step 2** | **21–22/11** |
| **Custos do pet shop lançados pelo dono, numa tela própria** — categoria opcional (G25); **"Da empresa": Não dividir ou Dividir entre as vans escolhidas**, Igual ou Pelo faturamento; relação custo ↔ unidades; **trechos de valor** com mês de início e encerramento; o passado só muda por ação explícita, com confirmação; linha **"Custos sem divisão"** (`docs/arch/modelagem-dados.md` §3.9.4–3.9.6; T-036) | Fica no MVP | **21–22/11** |
| **Custos da plataforma no back-office** — tabela separada da dos pet shops; em reais, valor da fatura; trechos de valor; total do mês e acumulado; espaço para a comissão do step 2; permissão própria (`docs/arch/modelagem-dados.md` §3.9.7; T-074) | Fica no MVP | **21–22/11** |
| **Exclusão de conta: o fluxo** — senha para confirmar; e-mail antes de apagar o e-mail; **aguardando Pix impede a exclusão**; retenção do histórico anonimizado, com o identificável a validar no G60 (`docs/arch/seguranca-lgpd.md` §16.4.1; T-042) | Fica no MVP — a T-042 segue *antes do oficial* | **21–22/11** |
| **Páginas de erro** — 404 conforme o papel; **500 estática, sem banco e sem dado do usuário** (`docs/arch/telas.md` §17.11.20; T-077) | Fica no MVP | **21–22/11** |
| **Política de privacidade e termos: provisórios antes do piloto, validação jurídica antes do oficial** — três documentos; aceite pelo botão, por documento e por versão; sem o novo aceite, só se cumpre o combinado; rodapé do tutor (`docs/arch/telas.md` §17.11.21; G60; T-078, T-079) | Fica no MVP | **21–22/11** |
| **G53 sem esmaecer** — o que não se pode colocar na reserva é texto, não controle desabilitado; controle desativado só para ação que existe mas ainda não está liberada (`docs/arch/telas.md` §17.11.2; T-037, T-011) | Fica no MVP | **21–22/11** |
| **Fechar o dia no MVP** — quem pagou recebe tudo de volta **pelo pet shop, pelo Pix, em até 24 horas**; aguardando Pix cancela sem nada a devolver, com mensagem própria; **só do dono** (`docs/arch/telas.md` §17.11.17; `cancelamentos.md` §5.3; T-035) | Fica no MVP | **21–22/11** |
| **Bairro pelo texto do ViaCEP, cidade pela faixa de CEP** — nas cidades com CEP por logradouro os bairros se intercalam e não há faixa de bairro; o bairro vem do ViaCEP, chamado pelo servidor e comparado com os nomes curados e os apelidos; **fora da lista, vazio ou com o ViaCEP fora do ar, o tutor escolhe na lista dos bairros ativos da cidade** (com o ViaCEP fora do ar, também digita a rua), nunca em texto livre; só o nome do ViaCEP que não casou é contado em `BairroNaoReconhecido`, sem o CEP. Curados só os nomes; o centroide do bairro vai para a T-039 (`docs/arch/modelagem-dados.md` §3.8.1, §3.8.2; T-062, T-030) | Fica no MVP | **25/11** |
| **Worker só local até o teste** — sem Background Worker no `render.yaml`; o `/health/` só confere o sinal de vida onde `PETHUB_WORKER_ATIVO` está ligada (padrão desligado: produção e demonstração seguem 200 só com o banco); `clearsessions` e o gerador rodam no worker local. Worker no teste: máquina local apontada à demonstração × Render pago, decidido na T-043 (**G83**; `docs/arch/hospedagem.md` §13.2, §13.5; T-021) | Recorte | **25/11** |
| **E-mail no MVP sem custo** — desenvolvimento e conferência da T-080 no Resend Free **sem domínio** (`onboarding@resend.dev`, só entrega à conta da Thábata); remetente e chave em configuração. **E-mail a terceiros no teste: sem domínio** *(09/12)* — só chega à Thábata; avisos pelo WhatsApp dela, à mão; senha esquecida pelo link gerado no back-office (T-072). Envio por SMTP na porta **2587** no Render Free (25/465/587 bloqueadas). Domínio próprio da marca antes do oficial (**G82**) | Recorte | **25/11 · 09/12** |
| **Nome provisório no teste interno** — o teste com o Studio e os colegas é interno, com o nome provisório avisado a quem testa; nome e slogan fechados **antes do oficial** (`marca-identidade.md` §1) | Recorte | **25/11** |
| **T-069 antes da T-013** — a T-013 mostra a razão social no checkout (*"Confira se o recebedor é {razão social}"*), que nasce na T-069; cada tarefa antes dela espalha mais leitura de `Fornecedor.ativo` (`docs/fila.md`, Ordem de 25/11) | Processo | **25/11** |
| **"Só um pet" no checkout** — com *"{hora} só {o pet}"* num carrinho de 2+ pets, o confirmar diz *"{O pet} fica fora desta reserva."* (artigo pelo sexo); o total é só dos reservados; os outros pets continuam no carrinho; a *"Reserva criada"* oferece *"Agendar {o pet}"* (`docs/telas.md`, pendência 33; T-013) | Fica no MVP | **25/11** |
| **O teste com o Studio começa pelo autocadastro do dono, sem conversa prévia** — ele se cadastra e lança catálogo e custos sozinho, como qualquer pet shop; **G5, G25 e K7 são observados no teste**, no que ele lançar, e não são decididos antes da T-019 e da T-036 — as duas seguem com a semente e os nomes atuais (`docs/status.md` §11.1; `catalogo-servicos.md` K7; T-043) | Recorte | **26/11** |
| **Pet Móvel atende a cidade inteira ou só alguns bairros** — declara, por cidade, *"a cidade inteira"* ou *"só alguns bairros"* (`AtendimentoRegiao` `ATENDIMENTO_MOVEL` com `regiao` `CIDADE` ou `BAIRRO`); o mesmo fornecedor pode misturar. A vaga (`ParadaMovel`) continua por cidade: nada muda no padrão semanal, no gerador nem em Vagas. Cobertura = `regiao_esta_em(região do endereço, área declarada)`, a regra da T-010; só bairros ativos contam. Busca com endereço: cobre e aparece, ou não aparece; visitante só com a cidade vê *"Atende alguns bairros de {cidade}"*. Reserva fora da área: *"Fora da área. Esse lugar não atende {região}."* (texto da T-037). Bairro de área de Pet Móvel conta como "em uso" no G79 (`docs/arch/modelagem-dados.md` §3.8.3; `docs/telas.md` pendência 35; T-082) | Fica no MVP | **26/11** |
| **Saída "Meu bairro não está na lista"** — no fim da lista de bairros e no estado sem resultado; o endereço é salvo com a região = a cidade do CEP, sem bairro (regra da T-009), **sem a marca** *"bairro informado pelo cliente"* e **sem linha** em `BairroNaoReconhecido`. Efeito: Pet Móvel da cidade inteira atende; Pet Móvel só com alguns bairros e taxi dog → *"Fora da área."* (no taxi dog, com *"Eu levo até a loja"*). Nada de *"escolha o mais próximo"* nem texto livre (`docs/arch/modelagem-dados.md` §3.8.1; `docs/telas.md` pendência 34) | Fica no MVP | **26/11** |
| **Busca: aparece quem está aprovado e tem catálogo, com ou sem vaga aberta** — o tutor vê quem atende a região dele, abre a agenda e escolhe; o móvel sem vaga continua na lista (*"sem vaga aberta ainda"*, §3.5.5.8). **Filtrar a busca por data (só quem tem horário no dia) é step 2**: com poucos fornecedores no piloto o tutor olha todas as agendas rápido, e o filtro não é necessário para validar a ideia (`docs/arch/telas.md` §17.11.19 A6; Dúvida 1 da T-069, PR #117) | Fica no MVP · **filtro por data: step 2** | **09/12** |
| **Tirar uma coluna em dois deploys (expand/contract)** — o Render roda `migrate` com a versão antiga no ar; a coluna sai num deploy **depois** do que parou de lê-la, nunca no mesmo. Primeiro caso: `Fornecedor.ativo` — a T-069 para de usar, a **T-085** tira (Dúvida 2 da T-069, PR #117) | Processo | **09/12** |
| **Bloquear (banir) cliente e fornecedor é step 2** — no MVP a equipe só pausa, reativa e recusa fornecedor. Como banir, de quem, o que acontece com as reservas, o motivo e a LGPD dele se pensam no step 2, olhando outras plataformas. O histórico de ações administrativas já tem o espaço (coluna `cliente` e as ações bloquear/desbloquear), que nada grava no MVP (`produto.md`, step 2; `docs/arch/telas.md` §17.11.19 item 19) | **Step 2** | **09/12** |
| **Agenda do dia: as três Dúvidas da T-017** — (1) *"Recebi o Pix"* é marcado à mão pela pessoa do pet shop, com o perfil dono; o evento grava origem `FORNECEDOR`. (2) O `OPERADOR` navega em **qualquer dia**, passado incluído, com celular e endereço — o que o dono libera ou restringe por operador é step 2 (`docs/arch/roadmap.md` §8.26; `docs/arch/seguranca-lgpd.md` §16.2). (3) O Pix que passou dos 20 min continua ocupando o horário como *"Pagamento pendente"*, sem botões, até a **T-067** expirar sozinho; a T-067 precisa entrar antes do piloto com clientes de verdade (PR #123) | Fica no MVP · **permissão por operador: step 2** | **10/12** |
| **Visitante com CEP: a busca sabe o bairro** — o CEP digitado na busca sem conta resolve o bairro pelo serviço de CEP de `regioes` (G106), e a sessão guarda o id do bairro ao lado do da cidade; o Pet Móvel só com alguns bairros e o taxi dog usam esse bairro pela mesma regra do endereço salvo. Bairro não reconhecido ou ViaCEP fora do ar: segue só com a cidade. Cumpre a nota do quadro 19 do `docs/mocks/busca.html` (Dúvida 2 da T-082, PR #100; **T-084**) | Fica no MVP | **08/12** |
| **Minha conta e a navegação do tutor** — em `/conta/`: Meus dados (cada um na própria tela), Meus endereços (a lista sai de `/conta/enderecos/`), Meus pets (abre o *"Editar pet"*, o mesmo formulário do cadastro, já preenchido), *"Cadastrar pet"* e *"Sair"* no fim. **Trocar e-mail, celular ou senha pede a senha atual**, conferida antes da unicidade; o valor novo vale na hora, com a unicidade e as mensagens da T-014; confirmar o e-mail novo é o G114. Cabeçalho do tutor logado, nos três tamanhos: **"Buscar" · "Agendamentos" · "Minha conta"**, e *"Sair"* vai para Minha conta; visitante e painel como estavam (`docs/arch/telas.md` §17.11.8, `docs/arch/seguranca-lgpd.md` §16.6; T-086; A23 do fechamento da E3.5) | Fica no MVP | **10/12** |
| **O taxi dog que deixa de valer avisa** — o pedido de taxi dog guardado no carrinho deixa de valer quando o pet shop não oferece mais ou quando nenhum endereço do tutor fica na área. Ele dá um aviso com o motivo, uma vez, e sai da sessão. Se o endereço marcado sai da área e o taxi dog continua, a busca troca para o padrão, também com aviso. Nos dois casos, o confirmar não cria a reserva em cima do que o tutor não viu. Os dois textos de cada caso estão em `marca-identidade.md` §6.7. **Só o taxi dog:** o mesmo caso no Pet Móvel fica na G117 (G103 (c); T-087; A24 do fechamento da E3.5) | Fica no MVP | **10/12** |
| **O taxi dog sem endereço na área aparece desativado** — no *"Ida e volta"*, quando nenhum endereço do tutor fica na área, a opção *"Taxi dog · busca e entrega"* aparece desativada (padrão de "Ação desativada" do `marca-identidade.md` §7.5: cadeado, borda tracejada, nunca esmaecer), com o motivo de cada endereço embaixo e *"Adicionar endereço"* como saída — para finalizar, o tutor preenche o endereço onde quer o atendimento —, e *"Eu levo até a loja"* continua marcado. Antes (decisão de 07/12, T-011) era só o texto. Os endereços de fora em *"Buscar e entregar em"* continuam texto; o pet shop que não oferece segue sem mostrar o taxi dog (decisão da Thábata ao ver a prévia da T-087; `docs/arch/telas.md` §17.11.2) | Fica no MVP | **10/12** |
 
---
 
## 7. Pendências com gatilho
 
| # | Pendência | Gatilho |
|---|---|---|
| G1 | **Migrar o banco para plano pago com PITR** | **Antes do oficial** — o MVP não tem dado real |
| G2 | **Submeter templates de WhatsApp à Meta** — o motor é construído no MVP com **envio só em log**; o envio real é step 2 — pago por mensagem; no MVP o motor simula. **Antes de submeter:** revisar *"Quero o estorno"*, *"Total pago"* e similares (`notificacoes.md`) para dizer **quem devolve** — o pet shop, no MVP. A lista inteira está em `notificacoes.md` §10 (*"Antes de submeter"*), com os dois templates novos — **"Pix confirmado"** e **"Reserva cancelada por falta de pagamento"**. **No MVP o M1 é "Reserva criada"** (sai na criação, pede o Pix); o "confirmado" é o *"Pix confirmado"* | Assim que a conta existir · **antes do oficial** |
| G3 | Revisar necessidade de PITR de 30 dias | Quando o volume justificar |
| G4 | **Reconferir preços de provedores** | Antes de contratar |
| G5 | **Validar em campo a tabela de preço de 3–4 pet shops** — **observado no teste**: o catálogo que o dono do Studio lança no autocadastro, sem conversa prévia; leva junto o **K7** (bravo e idoso; *trimming/stripping* × *deslanche* — `catalogo-servicos.md` K7) | **No teste com o Studio — observar** |
| G6 | **Verificar KYC de subconta para pet shop informal** — o **CNPJ obrigatório** do autocadastro (`docs/arch/telas.md` §17.11.19 A) já responde parte do KYC; no step 2 a chave Pix é substituída pela subconta (`docs/arch/roadmap.md` §8.24) | **Escolha do gateway (step 2)** |
| G7 | Reconferir tarifas de WhatsApp | ✅ **Fechado** — fundido no G15 |
| G8 | **Recalibrar as faixas de peso→porte** | Após ~30 atendimentos por porte |
| G9 | Faixas de idade→`IDOSO` | ✅ **Fechado** — `docs/arch/modelagem-dados.md` §3.3.2 |
| G11 | **Recalibrar parâmetros escolhidos sem dado** | Após o piloto |
| G12 | **Refinar o tempo de deslocamento por região** | Após ~3 meses de viagens |
| G13 | ⚠️ **Base do Simples: comissão ou total?** — com contador | **Antes do oficial** e na **escolha do gateway (step 2)** |
| G14 | **Limite inicial de subcontas do gateway** | **Escolha do gateway (step 2)** |
| G15 | **Rate card oficial da Meta** — serviço e utility na janela, cobrados desde 01/10/2026 (`custos.md` §3.2) | **Antes de ligar o envio real de WhatsApp (step 2)** |
| G16 | **Marca no INPI** — 18 a 34 meses | Assim que o nome fechar |
| G17 | **Gateway retém por ≥45 dias** e faz estorno parcial de split? | **Escolha do gateway (step 2)** |
| G18 | **Medir a frequência de remarcação tardia** | Após o piloto |
| G19 | Curar as três cidades do ABC — sem bairro | ✅ **Fechado** — `regioes/migrations/0002_seed_cidades_abc.py` |
| G20 | **Revisar as faixas de CEP** — e os **nomes de bairro** da `regioes` 0004, conferidos de novo no ViaCEP, com a fila `BairroNaoReconhecido` como entrada | Anual |
| G21 | **Geocodificar o endereço do fornecedor** | **MVP — T-038** |
| G22 | **Migrar para CNPJ próprio** (`custos.md` §5.2.1) | **Antes do oficial** |
| G23 | **Validar o produto com um fornecedor FIXO** — inclusive se `Bloqueio` + regra por profissional via Admin bastam para a jornada da equipe (`docs/arch/concorrencia-agenda.md` §10.8 D2). ✅ **Os parceiros são pet shops fixos de colegas da Thábata** | **No teste do MVP** |
| G24 | **Tela de cadastro de catálogo em lote** | Antes do piloto aberto |
| G25 | **Validar as categorias de custo com um operador real** — semente **Pessoal · Combustível · Veículo · Aluguel · Produtos · Taxas e impostos · Outro**, categoria opcional (sem escolha grava `OUTRO`), **observada no autocadastro do teste** — as categorias que o dono do Studio usa e o que cai em `OUTRO`, sem conversa prévia (`docs/arch/modelagem-dados.md` §3.9.4, `docs/status.md` §11.1) | **No teste com o Studio — observar**, junto do G5 |
| G26 | ⚠️ **Um mesmo CNPJ pode ter mais de uma subconta?** | **Escolha do gateway (step 2)**, com as 12 perguntas |
| G27 | **Medir se a vaga declarada bate com a realidade** | Após o piloto |
| G28 | **Medir se a van atribuída é a que foi de fato** — junto com o **G59** (van escolhida × van que atendeu) | Após o piloto |
| G29 | ⚠️ **Medir a latência Brasil→Ohio no celular do cliente** | Durante o piloto fechado |
| G30 | **Reavaliar plano do Render** | Antes do piloto aberto |
| G31 | ⚠️ **Como consultar o status real de um pagamento** — endpoint, limite, listagem por período. **Sem isso não há reconciliação** | **Escolha do gateway (step 2)**, com as 12 perguntas |
| **G32** | **Conferir a divergência do ledger contra o extrato do gateway** — se divergir com frequência, o desenho de `docs/arch/financeiro.md` §14.2 está errado, não a conta | **Escolha do gateway (step 2)** — nas primeiras 4 semanas com dinheiro real pelo gateway |
| G33 | `psycopg[binary]` em produção — a doc do psycopg 3 desaconselha; trocar pelo build sem binário | E4 (deploy) |
| G34 | Banco de teste (`test_<dbname>`) não herda `btree_gist` do init script | ✅ **Resolvido** — `agendamentos/migrations/0001_btree_gist.py`, `BtreeGistExtension` antes da primeira exclusion constraint. ⚠️ Toda migration futura com exclusion constraint em outro app (ex.: `ViagemTaxiDog`) declara dependência de `agendamentos/0001_btree_gist`. |
| G35 | Acrescentar a checagem de sinal de vida ao `/health/` — *na T-021 o worker roda **só local**, e o sinal de vida só é conferido com `PETHUB_WORKER_ATIVO` ligada; o Render pago vai para o **G83** (T-043)* | **Com o motor de notificações — T-021 e T-022** |
| G36 | Subir `SECURE_HSTS_SECONDS` de 3600 para 31536000 e avaliar `includeSubDomains`/`preload` | Depois de ~2 semanas de HTTPS saudável em produção, **antes do oficial** — **T-040** |
| G37 | Tirar o `migrate` do `buildCommand` e rodá-lo como passo controlado (`preDeployCommand` ou manual) | **Antes do oficial** *(sem o staging da E5; o ambiente de demonstração é o `docs/arch/hospedagem.md` §13.4)* |
| G38 | Reavaliar `CompressedManifestStaticFilesStorage` (cache-busting por hash) — hoje o storage é sem manifest, para não acoplar `collectstatic` ao `pytest`. Importa mais com os ~120ms de latência Brasil→EUA (G29) | Antes do piloto aberto |
| G39 | **Mover para o lugar do critério o que diverge dele.** O critério está em §4.1.1. **(a)** ✅ *feito na T-018 (10/12/2026)* — `validar_declaracao_movel` (E2.3) consulta `AtendimentoRegiao` e roda em `ParadaMovel.clean()`/`PadraoParadaMovel.clean()` — vai para o serviço. **(b)** `contas.validar_numero` (E3.x1) é regra da própria linha, sem consulta, e mora no serviço — vai para o `Model.clean()`. Nos dois as portas já estão cobertas — muda o lugar, não o efeito | E4 — o (a) junto com o gerador do roteiro, o primeiro serviço a escrever em `PadraoParadaMovel` |
| G40 | ⚠️ **`_post_clean` é API privada do Django** — os forms do Admin de `ParadaMovel` e `Van` dependem dela para rodar o serviço com o lock. O teste de Admin é o alarme | A cada atualização de versão do Django |
| G41 | Varrer o que sobrou de hardcoded contra `nucleo/parametros.py` e limpar as senhas fixas de teste | ✅ **Fechado** — `docs/arch/modelagem-dados.md` §3.4.4 (arredondamento) e §3.4.9 (grade de 30) |
| G42 | Congelar relógio em teste patchando módulo por nome | ✅ **Fechado** — fixture `relogio` em `tests/conftest.py` · `tests/test_nucleo.py::test_fixture_relogio_congela_agora_e_hoje_parede_juntos` |
| G43 | Multi-pet espalhado pelo dia | ✅ **Fechado** — `multiplos-pets.md` §3.3 |
| G44 | ✅ *(11/12/2026, T-027 — `agendamentos/services/remarcacao.py`)* ⚠️ **A remarcação precisa reconferir a contiguidade** contra os **outros agendamentos da mesma reserva** (`docs/arch/modelagem-dados.md` §3.7.6, `multiplos-pets.md` §3.3). Mover um pet **é criar horário novo** — não vale a dispensa do cancelamento, que só tolera o buraco porque ele **sobra** de uma decisão já tomada | Quando a remarcação for construída |
| G45 | **O fixo não tem "horários reserváveis" num serviço só** | ✅ **Fechado** — `agendamentos/services/horarios_fixo.py` · `tests/test_horarios_fixo.py` (`multiplos-pets.md` §3.1) |
| G46 | `validar_van`, `validar_veiculo` e `validar_atendimento_regiao` rodavam só no `save_model`/`save_formset` do Admin — a recusa virava 500 | ✅ **Fechado** (T-020, 10/12/2026) — `clean()` dos forms em `fornecedores/admin.py`: erro no campo no form próprio, na linha no inline; a linha que não mudou também é conferida (§4.23). `tests/test_fornecedores.py` (seção G46) |
| G47 | **A regra "a região é ela ou um bairro filho dela" está escrita duas vezes** | ✅ **Fechado** — `regioes/services.py` · `tests/test_regiao_esta_em.py` (`docs/arch/modelagem-dados.md` §3.8.3) |
| G48 | `compor_atendimento` não confere aplicabilidade nem `Servico.ativo` | ✅ **Fechado** — `catalogo/services.py` (`_celula_do_servico`) · `tests/test_composicao.py::test_o_que_o_carrinho_oferece_e_o_que_a_composicao_aceita` · `tests/test_reserva.py` (`docs/arch/modelagem-dados.md` §3.6.2) |
| G49 | **`ultima_observacao(pet)` vale em qualquer fornecedor — rever se passa a limitar ao mesmo** (decidido na E3.x4, 29/09). O pré-preenchimento da caixa do carrinho (`catalogo-servicos.md` §6.2) usa a observação mais recente **com texto** do pet, de qualquer status e de qualquer fornecedor. Com vários fornecedores, a instrução pode ter sido **contextual** (*"tosa bem baixinha"* pedida a um pet shop que faz tosa na máquina, repetida em outro que só faz na tesoura) e vir pré-preenchida onde não faz sentido. O tutor vê e edita o texto antes de enviar, e ele é do próprio tutor — a leitura é pelo cliente e nunca por um fornecedor —, então o custo é confusão, não vazamento. **Correção, se o piloto mostrar o atrito:** filtrar por `agendamento__reserva__fornecedor` no caso do fornecedor com histórico, caindo para qualquer fornecedor só sem histórico ali | **Durante o piloto** — com Pet Shop e Pet Móvel juntos no piloto, já haverá mais de um fornecedor na mesma cidade; o gatilho é o primeiro relato de texto pré-preenchido fora de contexto. A linha *"Repetido do último atendimento. Confira antes de seguir."* (`docs/arch/telas.md` §17.11.2) reduz o atrito, mas não o elimina. |
| G50 | **Rever o merge automático** (`claude/orquestracao-e-modelos.md` §10). Merge na `main` é deploy (`autoDeployTrigger: checksPass`) e não há branch protection — quem segura é o CI e a regra do agente. *Até o oficial, **merge sem toque nas tarefas `auto`** — quem decide é o **portão do merge** (hook `PreToolUse`, `.claude/hooks/portao-merge.py`), que libera só tarefa `auto` na fila da `origin/main`, com CI verde, `expectedHeadSha` conferido e nada da lista de parada por caminho; no resto pergunta. **O toque volta antes do oficial** (§10.5)*. *Riscos aceitos até o piloto (revisão de segurança): o `deny` é contornável pelo terminal (`bash -c`, `curl` com token); correção planejada: fine-grained PAT só para as sessões, sem permissão de issues; proteção da `main` no servidor exige GitHub Pro — alternativa gratuita: o `rodar-fila.sh` confere, antes de rodar, se todo commit da `main` veio de PR mergeado → **T-066**, antes do piloto (`claude/orquestracao-e-modelos.md` §4.3)* | **Antes do oficial** |
| G51 | ⚠️ **O CEP pode chegar ao Sentry por três caminhos** (achado do `revisor-de-seguranca`, 14/11). A busca sem cadastro (`docs/arch/modelagem-dados.md` §3.8.7) só protege o CEP **até a nossa borda**; num erro **no mesmo request**, depois de o CEP ter sido digitado, o evento pode levar: **(1) o corpo do POST** (`max_request_body_size="medium"`; `cep` não está na lista padrão de campos escondidos); **(2) o breadcrumb do `http.client`** — a `StdlibIntegration` é padrão e grava a **URL** da chamada ao ViaCEP, cujo **path é o CEP**; **(3) as variáveis locais** das frames (`include_local_variables=True` é o padrão): `cep` em `escolher_regiao`, `consultar_cep`, `resolver_cidade_por_cep`. **O `from None` do cliente do ViaCEP e o `caplog` dos testes não cobrem nenhum dos três.** Correção: `sentry_sdk.init(include_local_variables=False, before_breadcrumb=<descarta o host do ViaCEP>, event_scrubber=EventScrubber(denylist=DEFAULT_DENYLIST + ["cep"]))` — o `denylist` remove por **chave**, não resolve (2) nem (3) sozinho. **Passa pela lista de parada** (`config/settings.py`, `orquestracao` §10.4). ✅ **Parte do código feita** (`include_local_variables=False`, `max_request_body_size="never"`, `before_breadcrumb` e filtro de `url.full`, com teste e controle positivo). ✅ ***Conferido** no JSON de um evento real do `pethub-demo`:* *o CEP não aparece no corpo (`"data": ""`, `_meta` `!config`), nem nos breadcrumbs (a chamada ao ViaCEP não está lá), nem nas variáveis (frames sem valores).* *O mesmo evento mostrou o IP do visitante nos cabeçalhos do Cloudflare. É o **A22** (`docs/status.md` §12), que foi para a **T-040**.* Riscos residuais **A20** (tracing) e **A21** (texto da exceção) em `docs/status.md` §12 | **Antes do oficial** — **T-040** |
| G52 | ⚠️ **`POST /busca/regiao/` é anônimo, sem limite, e segura o worker esperando um terceiro.** O `render.yaml` sobe `gunicorn` **sem `--workers`** (um worker síncrono, salvo `WEB_CONCURRENCY` no painel — **não verificado**) e o `timeout=3` do ViaCEP vale por **operação de socket**, não para o pedido inteiro (o DNS fica de fora). Um script de POSTs simultâneos ocupa o worker e a agenda do dia do fornecedor — a contrapartida do N3 — não abre. **Já mitigado:** só o CEP que a nossa faixa cobre vai ao ViaCEP (`docs/arch/modelagem-dados.md` §3.8.7). **Falta:** rate limit na borda (o repositório não tem throttle em lugar nenhum — **nem no login**, `docs/arch/seguranca-lgpd.md` §16.6) e/ou mais de um worker, e prazo **total** para a consulta. Throttle em Django exige dependência nova ou configuração do Render — **lista de parada** (§10.4). **Mesma pressão:** cada visitante novo grava uma linha em `django_session` e não há `clearsessions` agendado. **E a métrica de demanda reprimida (`docs/arch/roadmap.md` §8.20) fica inflável** *(revisão de segurança automática)*: com uma cidade sem pet shop guardada na sessão, **cada GET** de `/busca/` grava uma `BuscaSemResultado` — sem conta, um script faz um POST e recarrega à vontade. Não vaza dado (a linha não tem CEP nem quem buscou); o dano é número falso de demanda e tabela crescendo. **Decidido:** não muda o código agora — o conserto é o mesmo rate limit na borda. Gravar só no POST **não serve** (a busca vazia com pet e serviços nasce no GET do filtro); deduplicar por sessão mudaria a semântica de "conta buscas" do `BuscaSemResultado` e fica para quando o relatório do step 2 for desenhado | **Antes do oficial** — **T-041**; `WEB_CONCURRENCY` no painel do Render |
| G53 | **Serviço bloqueado ou indisponível para o pet aparece com o motivo, sem esmaecer** *(decidido em 27/10 · registrado em 14/11 — ícone e texto, sem opacidade; `docs/arch/telas.md` §17.11.2, T-037)* — e o catálogo não tem leitura que devolva isso: `celulas_oferecidas` / `servicos_oferecidos` só trazem o oferecido e **omitem** o resto (`docs/arch/modelagem-dados.md` §3.6.2, E3.x4). O motivo da plataforma vem de `AplicabilidadeServico.motivo`; o do fornecedor é *"não faz para esse perfil"*. **"Nem aparece" vale só para o que não é oferecido em nenhum perfil** (`catalogo-servicos.md` §5, §5.7, §6.2). É leitura nova na camada de serviço — passa pelo "para e pergunta" do `docs/arch/telas.md` §17.3 | **E3.5** — antes da tela do carrinho |
| G54 | **`Pet.sexo` na tela e no texto** *(14/11)*. O campo existe desde a E3.x7 (`docs/arch/modelagem-dados.md` §3.3), mas: **(a)** a tela de cadastro do pet ainda não existe e precisa pedi-lo, **opcional**; **(b)** os *"o {{ pet.nome }}"* fixos dos templates de busca e carrinho não passam pelo filtro `artigo` (tabela em `marca-identidade.md` §5.2.1); **(c)** nos templates da Meta o artigo vai **dentro** da variável (`notificacoes.md` N10), e isso muda o texto submetido | Antes da tela de cadastro do pet e antes de submeter os templates à Meta |
| G55 | **Curar `Regiao` tipo `BAIRRO`** *(14/11)* — o taxi dog é MVP e o cartão da busca mostra o bairro (`docs/arch/modelagem-dados.md` §3.8.2, §3.5.5.7, §3.8.6). Sem a curadoria, o taxi dog não tem área e o cartão não tem bairro. A vaga do móvel segue por cidade. ✅ *Bairros das três cidades curados só pelo nome. O bairro do endereço vem do texto do ViaCEP; sem bairro reconhecido, o tutor escolhe na lista dos bairros ativos da cidade, e só o nome que o ViaCEP devolveu e não casou é contado em `BairroNaoReconhecido` (§3.8.1). Falta o centroide de cada bairro, que é da T-039* | **Antes do piloto** · ✅ curado |
| G56 | ⚠️ **Risco: agendamento novo passar despercebido** *(14/11)*. O destaque da contrapartida do N3 (`notificacoes.md` §9.1) é o selo **"1ª vez"**, que só marca **cliente novo neste pet shop**. Um agendamento novo de cliente que **já foi atendido por este pet shop** entra sem destaque, e o cartão não mostra a hora em que foi feito (`docs/arch/telas.md` §17.11.5). Com o fornecedor sem WhatsApp, é o caso "não vi que entrou" que o N3 queria evitar | **Durante o piloto fechado** — primeiro relato de fornecedor que descobriu agendamento tarde |
| G57 | **O `ResultadoBusca` não diz se o fornecedor oferece taxi dog nem se cobre o bairro do endereço** *(14/11)*. O filtro "Oferece taxi dog" e as linhas *"busca no seu bairro"* / *"Taxi dog fora do seu bairro"* (`docs/arch/modelagem-dados.md` §3.8.6) exigem os dois dados. Pet Shop e Pet Móvel não precisam: filtram por `tipo` | **Antes do piloto** — junto com o taxi dog, que entrou na onda 1 |
| G58 | **Preferência de volta do tutor na `Reserva` (P5)** *(14/11)*. Em reserva com 2+ pets e taxi dog, o carrinho pergunta *"esperar e trazer juntos"* (padrão) × *"trazer cada um quando ficar pronto"* (`multiplos-pets.md` §3.2.2). Falta: **(a)** o campo na `Reserva` (`docs/arch/modelagem-dados.md` §3.6.2) — só faz sentido com taxi dog e 2+ pets; **(b)** a condição dos dois alertas da montagem — teto e P3 — passar a ler a preferência (`docs/arch/modelagem-dados.md` §3.5.4.2); **(c)** a preferência visível no painel de montagem das viagens; **(d)** a pergunta na tela do carrinho — nos mocks está em `carrinho.html` (celular, quadros 9 e 11), `carrinho-tablet-desktop.html`, `taxi-dog.html` e `tutor-agendamentos.html` (H1) (`docs/telas.md`) | **Sessão do taxi dog** (`multiplos-pets.md` §3.2 · `docs/produto.md`, "Taxi dog") ✅ *(11/12/2026, T-030 — (a) `Reserva.volta_dos_pets`, migration 0017; (b) e (c) na montagem das viagens, `agendamentos/services/montagem_taxi_dog.py`; (d) a pergunta no carrinho, só com 2+ pets e taxi dog.)* **Adiado, com data (11/12/2026):** o retorno de cada pet da volta é a saída + o deslocamento médio, igual para todas as paradas (a ordem da rota não entra até haver dado real, G12); o pet que chega à loja depois do início do atendimento mostra espera 0, sem alerta próprio; com 3+ pets, o texto do P5 segue o do mock (*"Você recebe os dois de uma vez"*) |
| G59 | **Medir no piloto quantas vagas com van escolhida foram atendidas por outra van, e por quê** *(14/11)*. A escolha da vaga é preferência (`docs/arch/modelagem-dados.md` §3.5.5.2); quando a escolhida está ocupada, a reserva vai para outra e o painel mostra *"Previsto · Foi"* (`docs/arch/modelagem-dados.md` §3.5.5.4). Se divergir muito, ou a escolha não serve ao dono, ou a ordem de preferência do `docs/arch/modelagem-dados.md` §3.5.5.10 está errada | **Durante o piloto** — junto com o **G28** |
| G60 | **Validar com advogado antes do oficial**: **(1)** os três documentos — Termos de uso, Termos para pet shops e Política de privacidade; **(2)** a tabela de retenção (inclusive registros de acesso e bloqueio por fraude, `docs/arch/seguranca-lgpd.md` §16.4.1); **(3)** os textos e o e-mail da exclusão; **(4)** a forma do aceite (linha sem caixa); **(5)** o dono aceitando pela empresa; **(6)** a regra do novo aceite e o que ela bloqueia; **(7)** *"Sem custo por enquanto"* (não pode gerar obrigação de gratuidade); **(8)** os textos da pausa e do bloqueio. **As páginas provisórias entram antes do piloto** (`docs/arch/telas.md` §17.11.21, T-078, T-079) | **Antes do oficial** |
| G61 | **`ator` e `origem` do pedido de remarcação** (`docs/arch/telas.md` §17.11.11, `cancelamentos.md` §5.5) | ✅ **Decidida:** origem própria **`MUDANCA_AGENDA_FORNECEDOR`** (nem CLIENTE nem FORNECEDOR, `docs/arch/modelagem-dados.md` §3.7.4) — estorno integral, **não conta na confiabilidade do fornecedor**, **separada nos relatórios**; remarcar por esse pedido **não consome** as 2 remarcações tardias. **Desbloqueia a tela de Vagas/Horários (E4); as telas não mudam.** Enum no código: **L26** ✅ *(T-024, 11/12/2026 — migration `agendamentos/0018`; o pedido em si é a `PedidoRemarcacao`, 0019)* |
| G62 | **O taxi dog no estorno do último pet ativo (P6)** *(14/11)* (`multiplos-pets.md` §3.5.1). O taxi dog segue o último pet ativo: cancelamento parcial não mexe nele; o do último o leva junto, com a mesma retenção (0% · 25% · 50% no não comparecimento; integral se o fornecedor cancelou); "Incluso" (valor 0) não move nada. Falta: **(a)** o estorno do último cancelamento incluir a linha do taxi dog no **recálculo do split** (`docs/arch/modelagem-dados.md` §3.6.7); **(b)** essa linha entrar na **invariante "soma zero"** (`docs/arch/financeiro.md` §14.2). **Teste previsto:** reserva de 2 pets + taxi dog → cancela 1 (o taxi dog fica, sem desconto) → cancela o outro (o taxi dog sai com a mesma retenção desse cancelamento) → soma zero. *(07/12/2026, T-011: a `Reserva` já guarda `taxi_dog_valor_centavos`, cobrado uma vez por reserva; o split e a soma zero continuam do step 2 — `multiplos-pets.md` §3.5. A G **não** fecha com a T-011.)* | **E5 · step 2** — quando o `MovimentoFinanceiro` existir (`multiplos-pets.md` §3.5) — dinheiro → `revisor-financeiro` *(era "Sessão do taxi dog" até 07/12/2026)* |
| G63 | ✅ **Decidida em 14/11 — busca do taxi dog não realizada: o tutor não desceu** (`cancelamentos.md` §4.4, `notificacoes.md` §10). Só se marca com prova (`CHEGOU`, *"desça"* enviada, tentativa de contato registrada, tolerância de 15 min vencida) e com motivo; **a reserva não cai na hora** — 15 min para o tutor responder: remarca **sem** taxi dog (taxi dog retido, consome 1 das 2) · remarca **com** taxi dog (**encerra + reserva nova**, sem cobrança avulsa, não consome) · não comparece (50%, prazo do §4.1). Culpa do pet shop = `origem FORNECEDOR`, estorno integral (`docs/arch/modelagem-dados.md` §3.7.4). "Incluso": nada a reter. **Cabe no dinheiro que já existe:** **(a)** *encerrar* é um estorno parcial da reserva original — os serviços voltam ao cliente, o taxi dog é `RETENCAO` ao fornecedor —, o split recalculado do `docs/arch/modelagem-dados.md` §3.6.7 e a soma zero do `docs/arch/financeiro.md` §14.2 fecham **dentro dela**, sem lançamento cruzado; **(b)** a **reserva nova** é uma compra comum, com captura, split e soma zero próprios; **(c)** sobre o taxi dog retido **não há comissão** (`docs/arch/financeiro.md` §14, `cancelamentos.md` §3.1) e a **taxa do gateway sai do fornecedor**, que retém (`docs/arch/financeiro.md` §14.1); **(d)** a reserva nova passa por tudo de sempre — antecedência com taxi dog (`docs/arch/modelagem-dados.md` §3.5.7), vaga, área. **Falta construir:** o registro da **tentativa de contato** na `ParadaTaxiDog` (`docs/arch/modelagem-dados.md` §3.5.4); o **motivo** e a prova no `AgendamentoEvento` (`docs/arch/modelagem-dados.md` §3.7.5), que são a evidência da contestação (24h úteis); o prazo de 15 min da resposta no motor (`docs/arch/motor-notificacoes.md` §15); o carrinho pré-preenchido da reserva nova. **Decidido também:** a reserva nova guarda **referência opcional à original** — `Reserva.originada_de`, FK anulável para `Reserva` (`docs/arch/modelagem-dados.md` §3.6.2). **O campo é genérico**, não do taxi dog: serve a qualquer reserva que nasce de outra. É o rastro da contestação e o que deixa contar quantas buscas falhadas viraram reserva nova. **Teste previsto:** reserva com taxi dog → busca não realizada → remarca com taxi dog → a original soma zero com o taxi dog retido e os serviços estornados, e a nova soma zero sozinha | **Sessão do taxi dog** — dinheiro → `revisor-financeiro` |
| G64 | **Comissão: quanto e quando a plataforma começa a cobrar** *(15/11/2026)*. O MVP **não cobra comissão** (§6) — o dinheiro vai por Pix direto ao fornecedor. A referência de 10% e as regras do `docs/arch/financeiro.md` §14 (base sobre o total, nada sobre valor retido) seguem como ponto de partida para o step 2. Decidir junto com o G13 (base do imposto) e com o efeito no Fator R (`custos.md` §5.2.1) | **Antes do oficial** |
| G65 | **Termo de adesão do fornecedor** *(15/11/2026)* — o contrato que o pet shop aceita para entrar na plataforma. Vai ao jurídico junto com a política de privacidade e os termos de uso do tutor (G60). Incluir a **obrigação de o pet shop devolver o valor** pela regra de retenção e estorno (`cancelamentos.md`) enquanto o dinheiro estiver fora da plataforma (MVP) — **inclusive quando o tutor pagou e o pet shop cancelou por falta de pagamento** (`docs/arch/modelagem-dados.md` §3.7.3). Incluir o **prazo de 24 horas** para essa devolução, pelo Pix (`docs/telas.md`, pendência 5 e pergunta 12) — vale também para a reserva que expirou com o Pix pago depois do prazo (G71) | **Antes do oficial** |
| G66 | **"Cabem os dois?" no fixo segue a ordem de `criar_reserva`, não o melhor emparelhamento** *(16/11/2026)*. `criar_reserva` atribui os pets por `pk`, cada um ao primeiro profissional livre por ordem de cadastro (`docs/arch/concorrencia-agenda.md` §10.8 D1); `horarios_reservaveis_fixo` simula a **mesma** ordem, para nunca oferecer o que o checkout recusa (§4.18). O custo: com profissionais de janelas diferentes (regra própria, bloqueio) **e** pets de durações diferentes, a resposta pode ser *"não cabem todos"* onde outro emparelhamento caberia — Thor (60 min) pega a Amanda e a Mel (90) ficaria sem, embora Thor com o Rafael resolvesse. A tela oferece `[Só o Thor]` `[Só a Mel]` e outros horários, nunca metade em silêncio. **Trocar os dois** (serviço e `criar_reserva`) por emparelhamento é mexer na atribuição sob lock — decisão, não ajuste. Teste que documenta: `test_para_todos_segue_a_ordem_de_criar_reserva_e_nao_um_arranjo_melhor`. ✅ **Decidido pela Thábata, com o G67 (b):** *"a grade procura a melhor distribuição; o checkout confere o plano escolhido"* — `horarios_reservaveis_fixo` testa ordens e atribuições, no paralelo e na sequência, e devolve um plano (pet, início, profissional); `criar_reserva`, sob lock, valida o plano exato em vez de atribuir por `pk`, e recusa com *"Esse horário acabou de ser ocupado"* se ele não vale mais → **T-060** | **T-060**, antes da T-007 |
| G67 | Sequencial no fixo: a grade oferece, ou não? | ✅ **Fechado** — `multiplos-pets.md` §3.1 |
| G68 | ⚠️ **Confirmação manual do Pix no MVP** *(18/11/2026)*: se o dono esquecer de tocar *"Recebi o Pix"*, o tutor que pagou fica como *"Pagamento pendente"* (`docs/arch/modelagem-dados.md` §3.7.3). Risco registrado, sem decisão. Com o prazo de 20 min, o esquecimento **expira a reserva** — o risco é também o G71 | **Teste com o Studio** — observar |
| G69 | **Crédito no app em vez de devolução** *(19/11/2026, `docs/telas.md` pergunta 12)*. No MVP a devolução é só pelo Pix, feita pelo pet shop em até 24 horas. No step 2, com o gateway, decidir o formato — **crédito com o pet shop** ou **saldo na plataforma** — **depois de ver as exigências legais** (regulação de pagamentos: saldo guardado pela plataforma pode caracterizar conta de pagamento, `custos.md` §5.3) (`docs/arch/roadmap.md` §8.14) | **Escolha do gateway (step 2)** |
| G70 | **Frases de marca do "Criar conta" são provisórias** *(19/11/2026)*. A frase grande da tela de criar conta (desktop) varia a cada visita entre cinco (`marca-identidade.md` §6.9); saiu *"Banho e tosa sem ligar para ninguém."*. Melhorar com o branding definitivo | **Antes do oficial**, com o nome e o slogan (G16) |
| G71 | ⚠️ **Pix pago depois da expiração de 20 min** *(19/11/2026, `docs/telas.md` pergunta 12)*: a reserva já expirou, o horário ficou livre e **quem devolve é o pet shop** (pelo Pix, em até 24 h — G65). A tela de *"Reserva expirada"* diz *"Se você já fez o Pix, fale com o {pet shop}."* (`docs/arch/modelagem-dados.md` §3.7.3). Risco registrado, sem decisão | **Teste com o Studio** — observar, junto do **G68** |
| G72 | **Escolher a fonte de consulta de CNPJ** *(22/11/2026, `docs/arch/roadmap.md` §8.23)* — comparar APIs gratuitas (limite, estabilidade) e pagas (custo); se a consulta falhar, volta para a conferência manual, nunca trava o cadastro | **Início do step 2** |
| G73 | **Tela da fila de curadoria de bairros no back-office** *(24/11/2026)* — `BairroNaoReconhecido` só aparece no Django Admin, onde dá para apagar mas não criar nem editar. Nenhuma tarefa constrói a tela; o candidato natural é o back-office (T-072/T-073). Falta decidir se entra no MVP ou se o Admin basta no teste | **Ao planejar a T-072/T-073** |
| G74 | **CEP de rua vizinha para cair num bairro do taxi dog** *(24/11/2026, revisão de segurança)* — o tutor não forja o bairro pelo texto, mas pode digitar o CEP de outra rua, que cai num bairro coberto. Risco que sobra, sem correção no sistema: o motorista descobre na hora da busca. Medir quantas buscas encontram endereço que não bate com o CEP | **Durante o teste do Studio** |
| G75 | **Apelido ou bairro curado depois pode colidir com outro nome da mesma cidade** *(24/11/2026, revisão de código)* — depois de normalizado (sem acento, sem caixa), um apelido novo pode bater com outro bairro. O casamento devolve o primeiro, em silêncio. O teste só confere o dado semeado. Correção: validação no Admin da `Regiao`/`RegiaoApelido` que recusa o nome normalizado repetido na cidade | **Antes de a curadoria criar o primeiro bairro ou apelido** |
| G76 | **`seed_demo` com rede consulta o ViaCEP** *(24/11/2026, revisões de testes e de código)* — fora do pytest, o seed grava os nomes fictícios que não casam na fila `BairroNaoReconhecido` da demonstração, e cada execução soma de novo. As chamadas (até 3 s cada) acontecem dentro da transação única do seed. Decidir se o seed passa um ViaCEP falso ou a região já resolvida | **Antes de montar o ambiente da demonstração (T-043)** |
| G77 | **A contagem da fila são duas operações, sem teste de concorrência** *(24/11/2026, revisão de código)* — `get_or_create` e depois `update(F)`. Se o processo morrer entre as duas, fica uma linha com `contagem = 0`. O incremento em si é atômico no banco. Um upsert numa instrução só (`INSERT … ON CONFLICT DO UPDATE`) resolveria. Dentro da transação de quem chama, o `update` segura o lock da linha até o commit (risco teórico de ordem de lock, sem caminho real hoje) | **Se aparecer linha com contagem 0, ou na tela do G73** |
| G78 | **Endereço já gravado não é reclassificado depois da curadoria** *(24/11/2026)* — a região é classificada no cadastro (§4.7). O bairro criado a partir da fila só vale para os endereços gravados dali em diante; o do fornecedor só é resolvido de novo quando o CEP muda. Não há caminho para reprocessar (`docs/arch/modelagem-dados.md` §3.8.2) | **Quando a curadoria criar o primeiro bairro a partir da fila** |
| G79 | **Desativar um bairro tira da busca o Pet Shop gravado nele** *(24/11/2026)* — `busca.cobre_a_cidade` não aceita bairro inativo (`test_fixo_em_bairro_inativo_nao_aparece`). O Pet Shop some até o próximo save com mudança de CEP, que agora é o único que resolve de novo (G78). ✅ **Decidido — bairro em uso nunca é desativado.** "Em uso" = algum endereço de tutor, endereço de fornecedor, área de taxi dog (`AtendimentoRegiao` `TAXI_DOG`) ou área de Pet Móvel (`AtendimentoRegiao` `ATENDIMENTO_MOVEL`) aponta para ele; a desativação é **recusada com o motivo**. Nome errado, duplicado ou aposentado se corrige por **apelido** (`RegiaoApelido`), nunca desativando. **Descartado:** reclassificar automaticamente ao desativar — mexeria em endereço e reserva sem ninguém olhar (G78). Implementação **junto da tela de curadoria (G73)** (`docs/arch/modelagem-dados.md` §3.8.2). *(08/12/2026: **sai do G73 e vira a T-083, já** — decisão da Thábata na Dúvida 1 da T-082, PR #100, porque o Admin de `Regiao` já deixa desativar qualquer bairro; a T-082 vai ao ar sem este item.)* | ✅ **Fechado — T-083** (o que ficou em aberto: G109) |
| G80 | **Consulta ao ViaCEP dentro da transação de quem grava** *(24/11/2026, revisão de segurança)* — no Admin, o `changeform_view` abre a transação, e a consulta (até 3 s por operação de socket, DNS sem prazo — G52) acontece com ela aberta quando o CEP muda. No `EmpresaAdmin`, as unidades são consultadas em série. Quando o checkout ou Minha conta chamarem `criar_endereco`, resolver a região **antes** de abrir qualquer `atomic` | ✅ **Fechado para o tutor** na T-062 *(08/12/2026)* — `contas.views.formulario_de_endereco` consulta o CEP antes de `salvar_endereco` abrir a transação (`tests/test_enderecos.py`, G80). O Admin continua consultando dentro da transação dele, só quando o CEP muda: é porta de emergência |
| G81 | **Reverso da `regioes` 0004 só vale antes do uso** *(24/11/2026, revisão de código)* — apaga por nome: com endereço, fornecedor ou reserva num bairro, o PROTECT recusa; apelido e faixa ligados caem junto (CASCADE); um bairro criado à mão com o mesmo nome também sai. O ida usa `bulk_create` sem `ignore_conflicts` e quebra se o bairro já existir. Está escrito na migration | **Se algum dia for preciso reverter a 0004** |
| G82 | **Domínio de e-mail próprio da marca** *(25/11/2026)* — no desenvolvimento, o e-mail sai pelo Resend Free sem domínio (`onboarding@resend.dev`, só para a conta da Thábata — T-080); **no teste também fica sem domínio** *(09/12/2026)*: aviso a terceiros pelo WhatsApp da Thábata, à mão, e senha esquecida pelo link do back-office (T-072). As outras duas opções caíram: Gmail com senha de app não sai do Render Free (só portas 465/587, bloqueadas no plano), e o subdomínio de `studiopetmovel.com.br` ficou desnecessário. O oficial manda e-mail do domínio da marca, que depende do nome fechado (`marca-identidade.md` §1): verificar o domínio no Resend e trocar `DEFAULT_FROM_EMAIL`, sem código | **Antes do oficial** |
| G83 | **Worker no teste** *(25/11/2026)* — até o teste o worker roda só local (T-021). No teste: o computador da Thábata rodando o worker apontado para o banco da demonstração, nos horários do teste (grátis), **ou** Background Worker pago no Render. Nada é pago antes. *(11/12/2026, fechamento da E6 — `docs/status.md` §14, item 3, achado 6; decisão da Thábata: não bloqueia)* **Sem o worker, o Pix vencido prende o horário:** a tela já diz *"Reserva expirada"* pelo relógio (T-067), mas o agendamento segue `AGUARDANDO_PAGAMENTO` até a varredura — a grade e a busca não oferecem o horário, e o *"Agendar de novo"* não o encontra. A decisão da T-043 leva junto: o worker rodando **sempre que o teste estiver aberto a testadores**, ou expirar a reserva na leitura (`expiracao_pix`) — que sozinho não basta, porque a grade e a busca não leem a reserva | **T-043** — decidir na hora |
| G84 | **Taxi dog cobrado de novo quando o tutor divide os pets em duas reservas** *(25/11/2026, `docs/telas.md` pendência 33 — `docs/arch/telas.md` §17.10, item b)* — depois de um *"{hora} só {o pet}"*, cada reserva tem o seu taxi dog e cobra pela regra de sempre (*"Incluso"* continua incluso), **sem desconto entre reservas**, mesmo que os pets acabem na mesma viagem (quem monta é o dono). O tutor pode achar que pagou duas vezes pela mesma ida. Sem mudança no MVP (T-013) | **Teste com o Pet Shop fixo dos colegas** — observar se gera reclamação |
| G85 | **Sessão na nuvem: conferir na primeira sessão real** *(03/12/2026, revisão de segurança do `infra/sessao-nuvem`)* — (1) se o proxy git do claude.ai/code limita o push à branch da sessão; (2) se um `ask` sem ninguém olhando lá espera ou recusa. As travas dos git hooks já estão no `.claude/settings.json` (`claude/orquestracao-e-modelos.md` §4.3); o que ainda escapa é o G96 | **Primeira sessão na nuvem** |
| G86 | O gatilho do G15 venceu | ✅ **Fechado** — G15 com gatilho novo (antes do envio real) |
| G87 | **Nota de andamento no `orquestracao-e-modelos.md` §4.3** *(03/12/2026, limpeza dos docs — PR #83)* — *"Conferência do merge `auto` pelo portão ainda pendente — refazer após o PR de progresso do rodar-fila"* é andamento dentro de documento de processo. **A conferir:** se a conferência já aconteceu (então a nota sai) ou não (então vira tarefa na `docs/fila.md` e a nota sai do documento) | **Próxima execução do `scripts/rodar-fila.sh` com tarefa `auto`** |
| G88 | Duas linhas do §6 sobre o toque no merge | ✅ **Fechado** — fundidas na linha de 19/11 do §6 |
| G89 | "Coletar agora, exibir depois." (Avaliação) | ✅ **Fechado** — `docs/produto.md`, *Avaliação pós-serviço* |
| G90 | O `guarda-de-escopo` classificava por onda | ✅ **Fechado** — `.claude/agents/guarda-de-escopo.md` |
| G91 | O `/designer` escrevia "✅ Resolvida em {data}" | ✅ **Fechado** — `.claude/commands/designer.md` e `docs/telas.md`, topo de "Pendências para o designer" |
| G92 | Dois "Fechado" do §7 com regra que só existia aqui | ✅ **Fechado** — G41 em `docs/arch/modelagem-dados.md` §3.4.4, G67 em `multiplos-pets.md` §3.1 |
| G93 | G7 e G15 eram a mesma conferência com gatilhos diferentes | ✅ **Fechado** — G7 fundido no G15 |
| G94 | **"Fechado" com outra palavra, e G fechados listados como abertos** *(04/12/2026)* — a limpeza de uma linha só pegou "✅ Fechado". Ficaram: **G34** *"✅ Resolvido"*, com regra só dele (toda migration com exclusion constraint em outro app depende de `agendamentos/0001_btree_gist`); **G66** *"✅ Decidido"*, mas feito na T-060 (`docs/status.md`); **G61 · G63 · G79** *"Decidida"*, ainda com construção pendente (abertos de fato). E o `docs/produto.md` (*"Antes das telas e do piloto"*) ainda lista **G45** e **G47**, fechados. **A decidir:** quais viram "✅ Fechado — {onde}" e tirar G45 e G47 do `docs/produto.md` | **Próxima conversa de arquitetura** |
| G95 | ⚠️ **CI no runner da máquina da Thábata, temporário** *(04/12/2026)* — os minutos grátis do GitHub Actions do repositório privado acabaram (cada PR gasta ~9 min no PR e ~9 no merge na `main`); todo job morria em 3 s. **Agora (04/12): o repositório ficou público, por decisão da Thábata, até ela voltá-lo a privado** — Actions grátis sem limite; o CI roda no GitHub e o runner **não está instalado**. Ficou exposto, sem volta mesmo depois de privado: o plano de negócio inteiro (`CLAUDE.md`, `custos.md`), a marca antes do depósito no INPI (G16) e o e-mail pessoal dela, autor dos commits; o histórico foi varrido antes e não tem segredo (só exemplos falsos de teste). **Ao voltar a privado**, os minutos continuam esgotados até a virada do ciclo, e entra o plano B: sem pagar nada (`custos.md` §0.4), o CI roda num runner no WSL dela (`scripts/runner-local.sh`): com a variável `CI_RUNNER=self-hosted` roda o job `test-local`; sem ela, o `test` de sempre no `ubuntu-latest` (os dois se chamam `test`). **Isolamento** (desenhado depois da revisão de segurança reprovar a primeira versão, que rodava como ela e lia os arquivos de segredo da pasta dela): usuário `pethub-ci` sem sudo e fora do grupo `docker`; serviço do systemd com `/home`, `/root`, `/mnt` (Windows), `/run/WSL` e os processos dos outros usuários invisíveis e o sistema só leitura menos o `_work`/`_diag`; runner sem atualização automática; Python (venv do sistema), Postgres, `HOME` e pip sem cache nem configuração, tudo na pasta temporária do job. **Riscos que ficam:** (a) com o computador desligado, **ou com o WSL desligado por falta de terminal aberto**, o CI não roda — PR parado e nada vai ao ar; (b) código de qualquer branch do próprio repositório (inclusive de sessão na nuvem) roda na máquina dela como `pethub-ci`, com internet — PR de fork não (trava no `if` do job, além da recusa do script), e `localhost` e rede local ficam bloqueados (`IPAddressDeny`, só o DNS do WSL passa; o Postgres do job atende só por socket); (b2) a credencial do runner fica legível pelo job (mesmo usuário): um job pode copiá-la e se passar pelo runner, pegando jobs seguintes — runner efêmero exigiria token de administrador guardado na máquina; (c) **o runner não é à prova de branch maliciosa**: um job pode adulterar o que fica em `_work` (as actions baixadas), ou deixar um processo vivo como `pethub-ci` que lê o ambiente dos jobs seguintes, e forjar um verde num job seguinte, inclusive da `main` — o deploy confia no CI. **Regra enquanto o runner existir: nenhum `secrets.*` no job `test-local`** (`tests/test_ci.py` confere); (d) **apagar a `CI_RUNNER` não desliga o runner** — um PR que mude o `ci.yml` ainda roda lá; desligar é `sh scripts/runner-local.sh remover`; (e) runner sem atualização: o GitHub para de mandar job ~30 dias depois de uma versão nova — reinstalar; (f) o caminho do GitHub (`if` e `permissions: contents: read` novos) só é conferido quando os minutos voltarem. **Decidir:** voltar ao GitHub quando o ciclo virar (`remover`), reduzir os minutos por PR, ou pagar | **ao voltar o repositório a privado** (instalar o runner — o script recusa repositório público, onde PR de fork rodaria na máquina dela) · **virada do ciclo de cobrança do GitHub (~01/01/2027)** — e antes do piloto |
| G96 | **O que a trava dos git hooks ainda não pega** *(04/12/2026, G85; revisão de segurança do PR #90)* — o `deny` do `.claude/settings.json` nega `git *config *ooks*ath*` (qualquer opção global antes do `config`, maiúscula misturada na chave) e Edit/Write em `.git/**`, e o `ask` pega Edit/Write em `.githooks/**`; escapam, porque a permissão é por ferramenta e por padrão de comando, não por caminho: **script rodado pelo Bash** que escreva `.git/config` ou `.githooks/` (`python3 -c`, `sed -i`, redirecionamento do shell), `sh -c`/`bash -c` com o `git config` dentro, variáveis `GIT_CONFIG_*` e a chave inteira em maiúsculas (`core.HOOKSPATH`). Lombada contra engano, não muro (`claude/orquestracao-e-modelos.md` §4.3, G50). **Registrado para decidir junto:** um hook `PreToolUse`/`PostToolUse` de conferência que rode `git config --get core.hooksPath` depois de cada comando (ou barre escrita de shell no `.git/config`). **A decidir:** o que a T-066 cobre (PAT só das sessões, conferência da `main` pelo `rodar-fila.sh`), o hook de conferência e se a nuvem precisa de mais que isso | **Junto da T-066** — antes de deixar sessões na nuvem rodando à noite |
| G97 | A ordem do filtro de tipo na busca divergia entre documento e mock | ✅ **Fechado** — a tela segue `docs/arch/modelagem-dados.md` §3.8.6; o mock é a pendência 36 do `docs/telas.md` |
| G98 | Área de taxi dog na cidade cobria o endereço sem bairro | ✅ **Fechado** — `docs/arch/modelagem-dados.md` §3.8.3 (taxi dog só por bairro) |
| G99 | A busca anunciava taxi dog que o carrinho ainda não vendia | ✅ **Fechado** — T-011: *"oferece"* é a declaração do `Fornecedor` mais a área com bairro ativo, a mesma regra na busca, no carrinho e em `criar_reserva` (`docs/arch/modelagem-dados.md` §3.5.4) |
| G100 | **Tela da busca com taxi dog, conferida no navegador** *(07/12/2026, PR #93; 390, 1024 e 1440 px)* — (a) o aviso fora do bairro sai todo em `text-warning`; o mock e a pendência 22 do `docs/telas.md` pedem o texto em `text-text-main`, com só *"Taxi dog fora do seu bairro."* em destaque; (b) as duas linhas saem sem o ícone do mock e em `text-sm` (mock: `text-base`); (c) *"Oferece taxi dog"* quebra em duas linhas nos três tamanhos; (d) já era assim: o filtro não leva o `?endereco=`, e quem abre a URL com ele e toca no filtro passa para a cidade da sessão ou do endereço padrão, com o botão da cidade antiga marcado (nenhum link da interface gera essa URL) | **Antes do piloto** |
| G101 | **Testes e documentos que o PR #93 deixou para trás** *(07/12/2026, revisores)* — sem teste: filtro que só existe por causa do taxi dog (cidade só com Pet Shop); tutor sem endereço na cidade buscada; Pet Móvel com linha de área antiga. Documentos: G57 entregue e ainda aberta; `modelagem-dados` §3.8.6 diz que `ResultadoBusca` não tem o dado e, abaixo, que ganhou; `docs/status.md` lista a T-012 como próxima | **Antes do merge do PR #93** |
| G102 | **O que o taxi dog só por bairro deixa em aberto** *(07/12/2026, revisores do PR #93)* — (a) o Admin só declara um bairro por vez, e uma cidade inteira são dezenas de linhas (§4.14, declarar em lote); (b) linha antiga na cidade, em banco já preenchido, sai da busca sem aviso e impede salvar o fornecedor até ser apagada: conferir produção e demonstração; (c) já era assim: Pet Móvel com `TAXI_DOG` num bairro passa no formulário do Admin e dá erro 500 ao salvar | (a) **T-011** — ficou fora do plano aprovado da T-011 *(07/12/2026)*; **a decidir** em que tarefa entra · (b) **Antes do merge do PR #93** · (c) **Antes do piloto** |
| G103 | **O que a T-011 deixa para o checkout** *(07/12/2026, revisores financeiro e de código da T-011)* — (a) **preço mostrado ≠ preço congelado:** o carrinho e o confirmar leem o preço vivo do taxi dog (e dos serviços), e `criar_reserva` congela o da instância de `Fornecedor` que recebe; se o dono troca *"Incluso"* por R$ 40,00 entre o confirmar e o `POST`, a reserva grava R$ 40,00 que o tutor não viu. §4.18 × §4.7 **sem regra escrita** — lista de parada (dinheiro): recusar e mostrar o valor novo, ou honrar o mostrado (honrar exige guardar o valor mostrado, e a sessão não é fonte de preço). ✅ **Decidido *(09/12/2026, Thábata)*: recusar e mostrar o valor novo** — nenhuma reserva é criada e o tutor confirma de novo (T-013, *"Pronto quando"*); (b) o Pix da *"Reserva criada"* sai **do snapshot** — soma de `Agendamento.valor_centavos` + `Reserva.taxi_dog_valor_centavos` —, nunca de `Carrinho.total_centavos`; teste *"Pix mostrado = soma do snapshot"*, com taxi dog cobrado e incluso; (c) ✅ ***Resolvido na T-087 (10/12/2026):*** o pedido que deixa de valer dá aviso, com o motivo, na primeira página cheia em que o tutor cair (carrinho, grade ou confirmar), e sai da sessão. Entre o GET e o POST do confirmar, nada é criado e a mensagem é a do taxi dog. O endereço marcado que sai da área troca para o padrão com aviso, e também barra o POST. Os textos estão em `marca-identidade.md` §6.7; o mesmo caso no Pet Móvel ficou na G117. *(Histórico, o problema como foi registrado antes da T-087: era **bloqueante para a T-013**, que entrou sem isto — bloqueante do fechamento da E3.5, `docs/status.md` §13 A24 → **T-087**. O taxi dog pedido que deixava de valer (pet shop deixa de oferecer, bairro desativado, endereço da área apagado) saía do total e da grade sem mensagem (§4.23). Perder o taxi dog está certo (carrinho em curso é reserva nova, `docs/arch/telas.md` §17.11.19 item 28); calado, não: com o checkout ligado, a reserva nascia sem taxi dog, o tutor esperava em casa, ninguém buscava e ele virava `NAO_COMPARECEU`. A regra pedida: pedido guardado verdadeiro com `carrinho.taxi_dog` falso dá aviso e zera o pedido; e, mais leve, o endereço marcado que saía da área trocava para o padrão calado.)*; (d) **contrato do checkout:** `criar_reserva(..., taxi_dog=carrinho.taxi_dog, endereco=carrinho.ida_e_volta.endereco)` — nunca `endereco_guardado()` (o caminho do Pet Móvel, que cai no padrão sem olhar a área) nem o pedido cru da sessão (a grade ofereceu com 30 min e o checkout conferiria com 30 + deslocamento) | **T-013** · (c) **T-087** |
| G104 | **Janela de busca e previsão de retorno do taxi dog não aparecem ao tutor** *(07/12/2026, T-011)* — `docs/arch/modelagem-dados.md` §3.5.4.3 (*"Busca entre 13h30 e 13h40 · Previsão de retorno: por volta das 16h30"*) e `docs/produto.md`, *"Taxi dog"*. A T-011 vende o taxi dog com o horário do atendimento e o endereço, sem a janela; ficou fora do plano aprovado, e nenhuma tarefa da fila a nomeia. A conta depende do deslocamento médio (G12) e da montagem das viagens (T-030) | **Antes do piloto** — **a decidir** em que tarefa entra |
| G105 | **O que a T-011 deixa para outras telas** *(07/12/2026, revisores de segurança e de agenda da T-011)* — (a) **`OPERADOR` motorista não vê o valor do taxi dog:** `Reserva.taxi_dog_valor_centavos` é valor da reserva, que o §16.2 tira do `OPERADOR`, e o motorista entra como `OPERADOR` justamente na tela do taxi dog; `CAMPOS_FINANCEIROS_EMPRESA` só cobre a `Empresa` — teste na montagem e na tela do motorista; (b) **anonimização:** reserva com `taxi_dog=True` fica com o endereço em NULL depois da exclusão da conta (§16.4) — por isso *"taxi dog ⇒ endereço"* não é CHECK; o teste da anonimização inclui uma reserva com taxi dog; (c) **área sem lock:** `criar_reserva` lê a área antes do primeiro INSERT, sem lock — certo hoje (o vendido é cumprido), mas a tela *"deixar de oferecer, com aviso de quantas continuam"* (`docs/arch/telas.md` §17.11.19 item 28) conta errado sob corrida: recontar depois do COMMIT, ou `FOR UPDATE` no `Fornecedor` dos dois lados, só com taxi dog (topo da cadeia do `docs/arch/concorrencia-agenda.md` §10.9); (d) **remarcação pelo tutor** de reserva com taxi dog usa 30 min + deslocamento (`janela_de_antecedencia(fornecedor, taxi_dog=reserva.taxi_dog)`) | (a) **T-030 e T-031** · (b) **T-042** · (c) a tarefa da tela do item 28 (**sem tarefa na fila**) · (d) **T-027 / T-033** |
| G106 | **Endereço preenchido pelo CEP em todo formulário de endereço** *(07/12/2026, ideia da Thábata — **não decidida**; escopo pelo `guarda-de-escopo`)* — ao digitar o CEP, rua, bairro e cidade vêm sozinhos. **No tutor já é MVP e já tem tarefa, a T-062:** `docs/marca-identidade.md` §7.5 (*"CEP" → rua, bairro e cidade vêm do CEP*), `docs/arch/telas.md` §17.11.2 e a linha de 19/11 do §6; a T-062 traz a consulta ao ViaCEP pelo servidor, o limite por tutor, o bairro não reconhecido (pendência 34) e o G80. Hoje o código só deriva a região (`regioes/bairros.py`, `resolver_regiao_do_endereco`); mostrar rua e cidade preenchidas é trabalho da T-062, que não o diz com todas as letras — quem amarra é o texto da marca. **Fora da T-062:** (a) **endereço da unidade** (`Fornecedor.endereco_*`) — o mock sugere (`docs/mocks/cadastro-fornecedor.html`, passo 3: *"Endereço da loja pelo CEP, igual ao formulário de endereço do tutor"*), mas nem a T-070, nem a T-071, nem a T-076 pedem; o único formulário de hoje é o Admin (`FornecedorInline`), que só deriva a região, e o Admin é porta de emergência; (b) **Pet Móvel** — `endereco_cep` é obrigatório nele também, e nenhum documento diz que endereço é esse nem se o autocadastro o pede (ele declara só cidades, `docs/arch/telas.md` §17.11.19 A, item 10); (c) **Empresa** — não tem endereço: CNPJ, razão social e chave Pix na `Empresa`, endereço e coordenada no `Fornecedor` (§17.11.19 A, item 5a); só entra se o KYC da subconta (G6, step 2) pedir. **Não entram:** a busca sem cadastro (não há formulário a preencher; desde 08/12 o CEP dela acha a cidade e o bairro pelo mesmo serviço, atrás do teto global — **T-084**) e a coordenada pelo CEP — o ViaCEP não devolve coordenada, e geocodificação é step 2 (§6, 19/11). **Decidido em 08/12/2026 (Thábata), itens (2) e (3) → T-062:** (2) **sim, teto global**, além do por tutor — tabela própria de contagem, sem o CEP, sem dependência nova e sem `settings.py`; conta só a consulta que sai para o ViaCEP; os dois tetos em `nucleo/parametros.py`; o global vale para as três portas; passar do teto **não bloqueia** — segue como ViaCEP fora do ar (lista de bairros + rua à mão; na busca anônima, a faixa decide sozinha). A T-041 reusa a tabela. (3) **serviço genérico** em `regioes`, **rota só do tutor**; a T-070 reusa o serviço. Detalhe no bloco da T-062 (`docs/fila.md`). **Em aberto:** (1) **a unidade ganha o mesmo preenchimento?** Caberia no MVP: o formulário é MVP (§17.11.19) e não há custo novo; (2) **ponto único de consulta ao ViaCEP, com limite global** além do por usuário — o cliente já é um só (`regioes/viacep.py`), mas as portas são três (`criar_endereco` do tutor, `derivar_regiao_do_endereco` do fornecedor, `/busca/regiao/` anônima) e só a T-062 (por tutor) e a T-041 (login e busca) preveem limite; preencher **ao digitar** é uma porta nova, chamada antes de gravar, com o CEP no corpo de um POST, nunca na URL (`docs/arch/modelagem-dados.md` §3.8.7); o bloqueio do IP pelo ViaCEP derruba todas juntas (G52), e throttle com dependência nova é lista de parada; (3) **a T-062 constrói essa porta genérica** (o fornecedor reaproveita) **ou só a do tutor?** Genérica aumenta o escopo da T-062; só a do tutor faz a T-070 refazer; (4) **coordenada da loja:** os documentos já decidem — guardada, digitada pela dona na aprovação, só Pet Shop, sem geocodificador (§17.11.19 A, item 9; T-038); o preenchimento pelo CEP não muda isso. Mas o `docs/arch/modelagem-dados.md` §3.8.5 (e o comentário de `Fornecedor.endereco_latitude`) ainda diz *"Mapbox Permanent"*, texto anterior à linha de 19/11 do §6 — alinhar. **Proposta, não criada:** tarefa `código` · etapa *antes do piloto* · `revisor-de-codigo` · `revisor-de-seguranca` · merge `manual` · `opus` · `high`, depois da T-062 e da T-070 — ou só uma linha no *Pronto quando* da T-070, se a T-062 entregar a porta genérica | ~~**Antes do plan mode da T-062** — (2) e (3)~~ decididos em 08/12 → **T-062** · **antes da T-070** — (1) · (4) **junto da T-038** |
| G107 | **O que a Action `abrir-pr` deixa em aberto** *(07/12/2026, `claude/orquestracao-e-modelos.md` §10.7)* — (a) o `.claude/commands/tarefa-nuvem.md` ainda diz *"PR em rascunho, se der"* e não conhece a linha `PR-automatico`: o texto dos agendamentos vence, mas a sessão disparada à mão com `/tarefa-nuvem` não abre o PR sozinha (`.claude/` é lista de parada); (b) a Action roda só no `ubuntu-latest` — nunca no runner da máquina, onde o token que escreve em PR ficaria ao alcance de um job anterior (G95 c): com o repositório de volta a privado e sem minutos, ela não roda, e a nuvem volta a dar o link de abrir o PR; (c) cada tarefa da nuvem roda o CI duas vezes — o disparo da Action e o push do arquivamento —, o que pesa só com minutos contados; (d) o arquivamento depende de a sessão achar o PR pelo `git ls-remote` em até 3 min: se não achar, a tarefa fica na fila com o PR aberto, e a próxima rodada não a pega só porque a branch existe — arquivar à mão com `fila.py --arquivar T-0xx '#N'` | (a) **a próxima sessão que mexer em `.claude/`** · (b) e (c) **junto do G95**, ao voltar o repositório a privado · (d) **o primeiro resumo da nuvem com *"PR não abriu sozinho"*** |
| G108 | **Limpar as linhas antigas de `ConsultaViaCep`** *(08/12/2026, T-062)* — a tabela do teto de consultas ao ViaCEP (G106 (2)) ganha uma linha por consulta que sai e nunca apaga: o teto só lê a última hora, e o resto é peso morto (sem o CEP, mas com o tutor e a hora — §16.3). Apagar o que passou de alguns dias é tarefa de worker, que ainda não existe (G35); o volume do piloto é pequeno. Junto, a T-042 decide se a exclusão de conta apaga as linhas do tutor (hoje `CASCADE` só se o `PerfilCliente` for apagado, e ele é anonimizado). ⚠️ **Até a T-041 (limite por IP), a busca anônima consegue gastar sozinha o teto global** — ~300 POSTs em `/busca/regiao/` por hora deixam todos os tutores como com o ViaCEP fora do ar (lista de bairros + rua à mão) até a janela virar; o aviso no `logger` sai uma vez por janela | **Quando o worker existir (G35)**, ou antes do oficial |
| G109 | **O que a recusa do bairro em uso (G79, T-083) deixa em aberto** *(08/12/2026, T-083)* — (a) **corrida com quem grava:** `bairro_em_uso` conta o que já foi comitado. Um endereço, uma área de taxi dog ou de Pet Móvel gravados ao mesmo tempo que a desativação (o caminho que grava leu o bairro ativo antes do commit dela) entram num bairro já inativo — o mesmo estrago do G79, consertado reativando (nunca barrado). Lock na região na desativação não fecha: as FKs do Django no Postgres são `DEFERRABLE INITIALLY DEFERRED` e só tocam a linha da região no commit. Fechar é dos caminhos que gravam (travar a região com FOR SHARE e conferir `ativa`), em `contas` e `fornecedores`; a janela é de milissegundos e a desativação é curadoria rara, à mão. (b) **cidade:** a regra vale só para `BAIRRO`, como o G79; desativar uma **cidade** em uso tira da busca tudo o que está nela (`cidade_da_busca` devolve `None`) e continua livre no Admin. **A decidir:** se a cidade em uso também é recusada. (c) **detalhes da porta do Admin:** a corrida do (a) entre o `clean()` e o `save_model` vira 500 (nada é gravado); e trocar o `tipo` de `CIDADE` para `BAIRRO` no mesmo POST que desmarca `ativa` não confere o uso, porque a conferência lê o tipo gravado | (a) **se aparecer endereço ou área em bairro inativo**, ou junto da tela de curadoria (G73) · (b) **ao planejar a T-072/T-073** |
| G110 | **O que "o pet não está em dois lugares" deixa em aberto** *(10/12/2026, T-013 — revisor-de-agenda da opção 1 da Dúvida 1 do PR #120)* — (a) **a grade e a prévia não sabem do pet ocupado:** a grade oferece o horário em que o próprio pet já está agendado (em qualquer pet shop), e o tutor só descobre no `POST` do confirmar, com *"{pet} já tem um agendamento às {hora} nesse dia"* (§4.18); (b) **taxi dog:** o intervalo conferido é o do atendimento `[inicio, fim)`; com taxi dog o pet fica fora de casa também na busca e na volta, e o Thor no Pet Shop das 10h às 11h com taxi dog passa ao lado da van em casa às 11h (§4.22); (c) **exclusion constraint por pet** (`pet_id WITH =`, intervalo `&&`, status ativos) — a invariante no banco (§4.19), descartada por ora por ser migration em tabela da agenda (`docs/arch/concorrencia-agenda.md` §10.9); (d) *(10/12/2026, fechamento da E3.5 — `docs/status.md` §13 A26; revisores de código, testes, agenda e financeiro)* **o "segundo toque" larga pet e serviço em silêncio:** o confirmar trata `PetJaAgendado` como repetição do clique quando o pet que colidiu tem reserva **deste tutor, neste pet shop, neste início** (`agendamentos/views.py`, `confirmar`) — sem olhar o resto. O tutor com o Thor já reservado às 14h que monta *"Thor e Mel juntos às 14h"* (a grade oferece, pelo (a)) cai na *"Reserva criada"* antiga, só com o Thor, e `remover_pet` tira os dois do carrinho: a Mel nunca é agendada, nada avisa (`docs/arch/concorrencia-agenda.md` §10.5, *"nunca agendar metade em silêncio"*; §4.23). O mesmo com o Thor sozinho e outros serviços (ou com taxi dog): os novos somem calados. Correção: só é segundo toque se a reserva existente tem os mesmos pets e o mesmo conteúdo (`conferencia_da_reserva(existente) == vista`); senão, a recusa normal do `PetJaAgendado`. Teste com 2 pets, no Pet Shop e no Pet Móvel (hoje `tests/test_tela_checkout.py` cobre um pet, só no móvel) | (a) e (b) **antes do piloto** — **a decidir** em que tarefa entram · (c) **se aparecer pet em dois lugares**, ou junto da remarcação (T-027 / T-033), que é a próxima porta a gravar horário · (d) **antes do piloto** *(10/12/2026, Thábata: não bloqueia o fechamento da E3.5)* — **a decidir** em que tarefa entra |
| G111 | **O que o fechamento da E3.5 deixa nas portas do Admin e nas corridas raras** *(10/12/2026, revisão local do recorte `etapa/E3.x-fechada`..`101560a` — `docs/status.md` §13 A42–A49)* — o Admin é porta de emergência, e cada item abaixo é uma regra que o serviço cumpre e o Admin (ou uma corrida de milissegundos) não: (a) **trocar a van de fornecedor no Admin passa por fora do D3:** o `VanForm` tem `fields = "__all__"`, e com `ativa` intacta o `save_model` cai no `super()` — sem o `FOR UPDATE` no fornecedor de origem, sem conferir o teto e sem *"tem atendimento marcado"*; o fornecedor A fica com mais vagas declaradas que vans, e o agendamento aponta para uma van de B (`docs/arch/concorrencia-agenda.md` §10.8 D3, `docs/arch/modelagem-dados.md` §3.5.5.6, §3.5.5.9) — `fornecedor` só leitura na van existente, ou a troca pelo caminho de `desativar_van`; (b) ***"Recebi o Pix"* × remanejo no Admin:** o remanejo trava o recurso, o agendamento e — pelo `select_related` sem `of=` — a reserva e o fornecedor; o Pix trava a reserva e depois cada agendamento: ordem invertida, deadlock, e o `DeadlockDetected` não é traduzido em `_acao_do_pix` (500 ao dono; §10.6, §10.7 — a `Reserva` nem está na cadeia). E nenhum teste prova que *"Recebi o Pix"* e *"Cancelar por falta de pagamento"* simultâneos têm uma vencedora só (o `FOR UPDATE` da reserva pode sair sem quebrar teste) — `of=("self",)` no remanejo, a `Reserva` na cadeia do §10.7, o deadlock traduzido e o teste de concorrência no padrão de `tests/test_reserva.py`; (c) **salvar o fornecedor no Admin pode desfazer uma pausa:** o `save()` completo do change form (e o de `salvar_duracao_vaga`, que trava mas salva a instância lida antes) regrava o `status` lido antes de um *"Pausar"* simultâneo — a pausa some sem histórico (T-069: o `status` só muda por `mudar_status`) — `save(update_fields=...)` sem `status`; (d) **editar endereço do tutor sobrescreve o padrão:** `salvar_endereco` (`contas/services.py`) trava o tutor mas salva com `save()` completo a instância lida **antes** do lock — duas abas (editar × *"Usar como padrão"*) deixam o tutor sem padrão, ou um `padrao=True` velho colide com `endereco_padrao_unico_por_cliente` e dá 500 — `save(update_fields=...)` ou reler depois do lock; (e) **o celular do tutor no Admin não passa pela regra:** o `PerfilClienteAdmin` grava `telefone` sem normalizar (`"(11) 91234-5678"`), a unicidade compara o texto cru e o login por celular nunca acha a conta (§4.1.1, `docs/arch/telas.md` §17.11.8 *"uma conta por celular"*) — `clean_telefone` com `normalizar_celular` e `campo_ja_cadastrado`, teste nas duas portas; (f) **o Admin grava a coordenada real do tutor:** o `EnderecoForm` tem `fields = "__all__"`, com `latitude` e `longitude` editáveis (`docs/arch/seguranca-lgpd.md` §16.3: *"Coordenada real do cliente: Não"*; anterior ao recorte) — `exclude`, e um CHECK de nulo se quiserem no banco (migration); (g) **a faixa de CEP de bairro dentro da faixa da cidade nunca decide:** `resolver_regiao_por_cep` pega o `.first()` por `cep_inicio`, e a da cidade começa antes — latente (a 0004 não semeia faixa de bairro), mas o Admin oferece o cadastro, sem validar sobreposição (`docs/arch/modelagem-dados.md` §3.8.1) — a faixa mais estreita primeiro, ou validar no inline; (h) **listagens do Admin com N+1** — `ConsultaViaCepAdmin`, `MembroAdmin`, `EnderecoAdmin`, `FornecedorAdmin`, `AcaoAdministrativaAdmin` — `list_select_related` | **Triagem no próximo chat de arquitetura** — proposta: (e) e (f) antes do piloto (dado de tutor real); (a), (c) e (d) antes do oficial ou junto da tela que substituir a porta do Admin (T-072, T-075, T-076); (b) **T-026** *(11/12/2026, fechamento da E6 — `docs/status.md` §14 A76: a T-025 pôs o remanejo na fila do dia, de uso diário, e o gatilho disparou; decisão da Thábata)* ✅ *(11/12/2026, T-026, #139 — `of=("self",)` no remanejo e na varredura do deslize, deadlock do Pix traduzido, corridas Pix × remanejo e *"Não compareceu"* × *"Chegou"*)*; (g) antes da primeira faixa de bairro cadastrada (G73); (h) ✅ *(10/12/2026, T-064 — `list_select_related` nas cinco listas, e um teste abre toda lista do Admin)* |
| G112 | **O que o fechamento da E3.5 deixa no checkout, no Pix e no painel da equipe** *(10/12/2026 — `docs/status.md` §13 A39–A41)* — (a) **a regra *"preço gravado = preço visto"* (G103 (a)) mora na view:** `criar_reserva` não recebe o valor esperado; quem confere é o `confirmar`, com um `atomic` próprio e o `_PrecoMudou` para desfazer — outro chamador do serviço (remarcação da T-027/T-033, Admin, worker) fica sem a garantia (§4.1) — `criar_reserva(..., valor_esperado=None)` levanta `PrecoMudou` (subclasse de `ReservaInvalida`) na própria transação; (b) ***"Taxi dog R$ 0,00"* no diálogo *"Recebeu este Pix?"*:** toda `LinhaDoPix` passa por `reais`, também a do taxi dog *"Incluso"* (`templates/painel/_dialogos_pix.html`; §4.18, `docs/arch/telas.md` §17.11.2 *"incluso aparece 'Incluso'"*), sem teste com taxi dog incluso; (c) **o painel da equipe conta o cancelamento por falta de pagamento como *"pelo cliente"*:** o evento sai com `origem=CLIENTE` e `dados.motivo=FALTA_DE_PAGAMENTO` (decisão de 09/12), e o *"Hoje"* (`painel_equipe.py`) não distingue o motivo — o §3.7.3 diz que ele não conta na confiabilidade, mas não diz se o painel o separa | **Triagem no próximo chat de arquitetura** — proposta: (a) antes da T-033 (a próxima porta que cria reserva); (b) antes do piloto; (c) **a decidir** — junto da T-035 (confiabilidade) |
| G113 | **O `fila.py --proxima` não avisa dependência aberta sem branch** *(10/12/2026, T-047)* — ele só confere as dependências **puladas** (com branch remota); a que está na fila com status `em andamento` ou `parado` e sem branch passa calada. Na T-047, a T-017 estava `em andamento — aguarda o merge` com o PR #123 já mergeado e a branch apagada, e o fechamento foi entregue sem aviso. O `rodar_fila.py` já usa o `situacao_da_dependencia` e confere o status. Aqui foi inofensivo (a T-017 estava feita, só faltava arquivar), mas uma dependência `parado` passaria igual | **A próxima sessão que mexer em `scripts/fila.py`** — usar o `situacao_da_dependencia` também no `--proxima` e no `--tarefa` |
| G114 | **E-mail trocado em Minha conta vale sem confirmação** *(10/12/2026, T-086 — decisão da Thábata)* — trocar o e-mail pede a senha atual e o novo vale na hora: um e-mail digitado errado leva o link de recuperação para a caixa de outra pessoa, e quem tem a sessão e a senha muda o e-mail sem o dono saber. **Falta:** mandar um link de confirmação ao e-mail novo (o antigo segue valendo até confirmar — pede espaço para o e-mail pendente) e um aviso ao e-mail antigo de que a troca foi pedida. O mesmo vale para o celular quando o WhatsApp entrar (E6): confirmar o número novo antes de ele virar o canal das mensagens (`docs/arch/seguranca-lgpd.md` §16.6, `docs/arch/telas.md` §17.11.8) | **Antes do oficial** — com o domínio de e-mail próprio (a partir daí o e-mail chega a terceiros) |
| G115 | **Telas com dado pessoal ficam no cache do navegador** *(10/12/2026, revisor de segurança da T-086)* — nenhuma resposta do projeto manda `Cache-Control: no-store`: num computador compartilhado, depois do *"Sair"*, o *"Voltar"* do navegador mostra do cache a página anterior. A T-086 pôs `never_cache` em Minha conta, nas telas de dado, nos endereços e no *"Editar pet"* (o *"Sair"* do tutor fica no fim de Minha conta). **Falta o resto:** Meus agendamentos e o detalhe (endereço do atendimento), carrinho e confirmar, *"Reserva criada"*, a agenda do dia do painel (celular e endereço do tutor) e o Painel da equipe — o caminho é um middleware que marque `no-store` em toda resposta de usuário logado, com teste (`docs/arch/seguranca-lgpd.md` §16.3) | **Antes do oficial** |
| G116 | **A `DJANGO_SECRET_KEY` do `.env` local apareceu numa sessão do Claude Code** *(10/12/2026, T-086)* — carregar o `.env` no shell falhou e o erro mostrou o valor no transcript. É a chave de desenvolvimento, só local; **decisão da Thábata: não trocar agora** e não bloquear a T-086. **Falta:** gerar uma chave nova no `.env` local (sem mostrá-la; conferir com `echo ${#VAR}`, `CLAUDE.md`) e **conferir que a `DJANGO_SECRET_KEY` do Render (produção e `pethub-demo`) é diferente da local** — se for a mesma, trocar lá também (`docs/arch/hospedagem.md` §13.7). Lição para a sessão: nunca dar `source`/`.` no `.env` — o `settings.py` já o lê pelo `python-dotenv` | **Antes do piloto** |
| G117 | **O que a T-087 deixa no carrinho** *(10/12/2026, T-087 — o Pet Móvel ficou de fora por decisão da Thábata)*. (a) **No Pet Móvel, o endereço do atendimento que sai da área troca para o padrão sem aviso.** É o mesmo `_marcado` do taxi dog: o bairro fica inativo ou o móvel deixa de atender o bairro, e a van passa a ir ao endereço padrão sem dizer nada (§4.23). A escolha de horário feita para o endereço antigo cai, com o aviso genérico de horário perdido, e o confirmar mostra o endereço novo. Nenhum documento pede o aviso no móvel, porque o G103 (c) é só do taxi dog. Proposta: o mesmo aviso, com o texto da van, a decidir. (b) **A corrida dentro do POST, depois do `montar`** *(revisor financeiro da T-087)*. O que acontece depende de como o taxi dog deixou de valer. **Bairros que ficaram inativos:** o `criar_reserva` relê a área e recusa com `ReservaInvalida`; nada é criado, o tutor volta à grade com a recusa do serviço, a escolha de horário cai sem precisar, e a grade dá o aviso do taxi dog. ***"Não oferece"* ou endereço apagado nessa janela:** o `criar_reserva` usa a instância do `Fornecedor` e do `Endereco` que a view já carregou; a reserva nasce com taxi dog, no valor que o tutor viu, e o vendido é cumprido (§17.11.19 item 28), mas ninguém avisa o pet shop de que acabou de vender um taxi dog que deixou de oferecer. (c) **Outra aba** *(revisor financeiro da T-087)*. O aviso aparece na primeira página cheia que o tutor abrir. Se ele o vê numa aba e confirma noutra, aberta antes, o taxi dog perdido cai na conferência de preço (nada é criado, mas a mensagem é *"o preço mudou"*), e o endereço trocado não cai em nada: o endereço não entra na `conferencia`, e a reserva nasce no endereço novo, que aquela aba não mostrava. Proposta: o formulário do confirmar leva o endereço visto, como já leva o preço. | **Triagem no próximo chat de arquitetura** — (a) antes do piloto, se o móvel com bairros (T-082) entrar no teste; (b) só se aparecer no uso; (c) antes do piloto |
| G118 | **Saída no taxi dog desativado** *(10/12/2026, revisão do ajuste do taxi dog desativado)* — sem endereço na área, a opção do taxi dog aparece desativada (§6, 10/12), e o `marca-identidade.md` §7.5 pede que a ação desativada diga **o que falta** para liberar. O motivo de cada endereço diz por que ele não serve, mas o ramo não tem *"Adicionar endereço"*: o tutor que quer o taxi dog não tem o caminho nessa tela (já era assim quando o ramo era só texto). | ✅ **Fechado em 10/12/2026** — decisão da Thábata: *"Adicionar endereço"* entra embaixo do motivo (a busca diz pelo CEP se o taxi dog atende; para finalizar sem endereço na área, o tutor preenche o endereço) |
| G119 | **O que a fila do dia (T-025) deixa para outras tarefas** *(11/12/2026, T-025)* — (a) **o peso aferido não chega ao perfil:** a conclusão grava `Agendamento.peso_aferido_kg` como medição, com autor e horário no evento da conclusão (`catalogo-servicos.md` §4.5); aplicar no `Pet.peso_kg` e avisar o tutor (*"o Pet Shop X pesou o Thor: 12 kg. Atualizamos o perfil."*) andam juntos, porque o aviso é o que impede o preço de mudar sem explicação — por isso a folha da conclusão não diz *"A plataforma ajusta o perfil e avisa o tutor"* até as duas coisas existirem; (b) **"Concluir e chamar o {próximo}"** no Pet Móvel: a folha diz só *"Concluir"* enquanto não há mensagem que chame o próximo (§4.23 — botão que promete uma chamada que não sai); (c) **"Atrasado", "Previsto {hora} · combinado {hora}", o aviso de 1h e o trajeto** são do deslize (T-026); (d) **"Chegou" vindo da viagem do taxi dog** (T-031); (e) **o histórico do pet com "O que foi feito"** (`catalogo-servicos.md` §6.3) — a coluna existe, a tela não; (f) **a chegada não tem autor no log:** `chegada_real` não é transição e não gera `AgendamentoEvento` — numa contestação de ausência não se sabe quem tocou *"Chegou"* (`cancelamentos.md` §4.2 item 3); registrar pede um `tipo` de evento novo (migration no CHECK `evento_status_coerente_com_tipo`); (g) **"Previsto" com dois sentidos no cartão:** *"Previsto: Van 2 · Foi: Van 3"* (o recurso de antes do primeiro remanejo) e o *"Previsto {hora} · combinado {hora}"* da T-026 (a estimativa) — a T-026 confere se os dois convivem | (a) **com o motor de notificações (T-022)** — a decidir em que tarefa · (b) ✅ **feito na T-088** *(11/12/2026: o motor grava o *"sua vez"* e a folha diz *"Concluir e chamar o {próximo}"* para o mesmo pet; o primeiro do dia e o buraco no roteiro são o G126)* · (c) e (g) **T-026** — o *"Atrasado"* e o aviso de 1h foram para a **T-089** (11/12/2026) · (d) **T-031** · (e) **a decidir**, antes do *"repetir a última tosa"* (§6.5); a tela lê por `Agendamento.objects.para(membro)` — o pet é do tutor, e o registro técnico de uma empresa não aparece para outra (§16.1; *11/12/2026, `docs/status.md` §14 A89*) · (f) **com a contestação (T-034)** |
| G120 | **Os blocos *"Mensagens simuladas"* e *"Saúde"* do painel da equipe** *(11/12/2026, fechamento da E6 — `docs/status.md` §14 A56, A61 e A67; decisão da Thábata: não bloqueia a tag)* — o `docs/arch/telas.md` §17.11.18 dá os dois à T-022 e à T-021, que entraram sem ligá-los: seguem *"Ainda não disponível"* (o texto agora cita este G), e o log das mensagens só se vê no Admin, só leitura. **Falta:** *"Mensagens simuladas"* — o que o motor gravou, por reserva, lido de `MensagemEnviada` (com as mensagens por evento da T-088, que o mock conta); *"Saúde"* — o sinal de vida do worker e os erros recentes, **contando a `Failure` recente por função**: a varredura e a expiração que estouram a cada passada viram só uma linha no Admin, e o `/health/` segue 200, porque o sinal de vida só prova que o cluster está de pé (§4.23); e a mensagem devida que ficou sem linha nenhuma depois de um worker parado mais que a antecedência. Onde o worker não roda (G83), o bloco diz isso — nunca um zero | **Antes do piloto** — a decidir em que tarefa entra |
| G121 | **O que o fechamento da E6 deixa no motor, no Pix e no worker** *(11/12/2026 — `docs/status.md` §14 A58, A62–A66, A68–A70)* — (a) **o prazo do Pix congelado, o texto não:** a *"Reserva expirada"* diz *"não foi confirmado em {N} minutos"* e o painel da equipe *"criadas nos últimos {N} min"* e *"passaram dos {N} min"* com o `PIX_PRAZO_MINUTOS` de hoje, enquanto a lista e a expiração leem o `pix_expira_em` (§4.17, §4.20; `docs/arch/modelagem-dados.md` §3.7.3, *"a tela lê dali"*); e os docstrings de `painel_equipe.pix_aguardando` (*"depois dos 20 min"*) e de `agenda_do_dia` (*"quem grava é a T-067"*) ficaram falsos — derivar os minutos de `pix_expira_em − criado_em`, ou tirar o número; e a mesma tela diz *"o horário ficou livre"* antes de a varredura liberá-lo (o horário preso é o G83) — dizer só o que é verdade *(11/12/2026, `/code-review` da E6, achado 6)*; (b) **parâmetro sem piso:** com `PIX_PRAZO_MINUTOS` em 0, o CHECK `pix_expira_em > criado_em` recusa todo checkout (500), e nada no `nucleo/parametros.py` valida o mínimo de um parâmetro (§4.12); (c) **a régua tem a própria lista do que *"ainda vale"*** (`AGUARDANDO_PAGAMENTO`, `AGENDADO`) em vez de derivar de `STATUS_ATIVOS` — certo hoje, duas fontes da mesma regra (§4.1); (d) **M3 e M4 no mesmo minuto:** atendimento entre 7h30 e 11h, sem confirmação, reserva com mais de 26h — a M3 sai às 7h e a M4 desliza para as 7h: *"Bom dia, hoje é o dia do Thor"* e *"ainda não recebemos sua confirmação"* juntas; o código segue a letra do `notificacoes.md` §2 e §3, falta a regra de colisão (§1: toda mensagem traz decisão ou informação nova); (e) **a M4 deslizada diz *"Faltam 4h"*:** a das 7h para atendimento às 8h — a variável vem da antecedência efetiva (§4.18); (f) **`NAO_RESPONDEU` não é gravado no MVP** *(decisão da Thábata, 11/12/2026)*: o WhatsApp é simulado e o tutor não tem como responder — gravar na M4 poria *"Sem resposta"* em toda reserva; o selo fica *"Não confirmado"*, e o motor grava quando existir a resposta do tutor (o docstring da `Confirmacao` diz isso desde a T-048); (g) **o CHECK `reserva_pix_expira_depois_da_criacao` não tem teste de rejeição** — um `update()` no teste o contorna sem ninguém notar; (h) **o Admin do django-q2 executa código:** o `Schedule` é editável (um `func="os.system"` com `args` roda no worker) e o `resubmit` reenfileira qualquer `func`; os agendamentos nascem só de `nucleo.worker.AGENDAMENTOS`, então o `Schedule` pode ser só leitura e sem `resubmit`. E o `OrmQ` é pickle assinado com a `SECRET_KEY`: o worker do teste nunca roda com `DEBUG` (a chave de dev é pública) nem com a chave do G116 | (a), (c), (g) **a próxima tarefa que mexer no Pix ou no motor** (a T-088 pode levar) · (b) **quando um parâmetro ganhar edição fora do código** · (d) **a decidir** — regra do `notificacoes.md` · (e) **com o G2** (antes de submeter os templates) · (f) **com a resposta do tutor** (envio real, step 2 — G2) · (h) **antes de o worker rodar no teste** (T-043, G83) |
| G122 | **O que o fechamento da E6 deixa na agenda e nas portas do Admin** *(11/12/2026 — `docs/status.md` §14 A59, A71–A75, A84–A88; o código da E4 que já tinha entrado: T-018, T-023, T-025)* — (a) **fechar parada de cidade fora de *"Onde atende"* dá 500 e não tem saída pela tela** (o `conferir_parada` confere a cobertura também ao fechar) — *decisão da Thábata: na T-024*; (b) **o Pix pendente conta como cliente** no *"Tirar do roteiro"*, e a parada que ficou segue aberta e vendendo quando o Pix expira; (c) **o deadlock da reserva com *"Horário da loja"* e *"Fechar horário"*** chega à tela como 500 (§10.8: *"DeadlockDetected vira a mensagem"*); (d) ***"Fechar o dia todo"* com cliente em andamento** oferece o pedaço que já passou, e o fechamento inteiro falha; (e) **fechar não tem volta na tela:** no móvel a parada fechada some e a nova no mesmo lugar bate no `parada_movel_unica` (*"reative-a"*, que a tela não faz); no Pet Shop o `Bloqueio` não tem *"Reabrir"* — um *"Fechar o dia todo"* por engano só se desfaz no Admin; (f) **o Admin do agendamento mostra editáveis os 5 campos da 0012** (`chegada_real`, `inicio_real`, `fim_real`, `peso_aferido_kg`, `registro_tecnico`), e o `save_model` só remaneja: a correção some com *"salvo"* (§4.23) — entram no `CAMPOS_DO_AGENDAMENTO`; (g) **o Admin do roteiro salva por `salvar_padrao`**, sem o D3 e sem levar a mudança às paradas geradas (a tela usa `salvar_linha_do_roteiro`): desligar a linha no Admin não fecha nada (§4.1.1); (h) **o Admin do `Profissional` troca a `funcao`** (atende × dirige) com agenda ou viagem futura — a função exclusiva é a premissa das constraints de motorista (`docs/arch/concorrencia-agenda.md` §10.2); (i) **reabrir pelo Admin a parada fechada pelo roteiro:** o form não limpa o `fechada_pelo_roteiro`, e o CHECK da 0014 deve recusar — só a porta do serviço tem teste (conferir com teste vermelho); (j) **regras copiadas entre módulos de PRs diferentes:** o `_gerar_o_que_falta` das vagas reimplementa o critério do gerador (`_datas_do_padrao`, `_coberta`); *"que cidades o móvel atende"* em três lugares; `_travar` e `_plural` duplicados; o parse e o teto do peso iguais em `fila_do_dia` e `pets/forms`; `VAGAS_MAX` e *"esse horário já passou"* só na view; o slug `"banho"` literal em `catalogo/views.py` (§4.1, §4.12); (k) **o *"Chegou"* não registra quem clicou** — o docstring de `fila_do_dia` diz que fica no log das transições, e não há evento | (a)–(d) **T-024** ✅ *(11/12/2026 — (b) com a marca `so_quem_ja_esta` na parada, decisão da Thábata)* · (e) **a decidir** — regra de tela · (f)–(i) **antes do oficial ou junto da tela que substituir a porta do Admin** (como o G111) · (j) **a próxima tarefa que mexer no módulo** · (k) **T-026** (a próxima na fila do dia) ✅ *(11/12/2026, #139 — evento `CHEGADA` com quem tocou)* |
| G123 | **Aviso de atraso quando ninguém tocou nos botões** *(11/12/2026, Dúvida 2 da T-026 — decisão da Thábata: fica como está no MVP, a melhorar no step 2)* — o deslize (T-026) anda pelo relógio: se o operador não toca *"Chegou"*/*"Pronto"*, o cliente atual vira "agora" e os seguintes deslizam e recebem *"atrasamos"*, mesmo com a van em dia. No MVP a mensagem é só simulada (G2), então nada chega ao tutor; as `MensagemEnviada` DESLIZE_FILA simuladas do piloto medem quantas vezes isso aconteceria. Opções para o step 2: não avisar quando a causa é só o relógio (nenhum toque no dia), ou avisar também o cliente atual com previsto = agora + margem. | **Antes de ligar o envio real de WhatsApp (G2, step 2)** — olhar os avisos simulados do piloto |
| G124 | **Entrada que dá erro e perde o que foi digitado** *(11/12/2026, `/code-review` do fechamento da E6 — `docs/status.md` §14 A90 e A91; decisão da Thábata: não bloqueia a tag)* — (a) **o *"O que foi feito"* da conclusão (T-025) é recusado:** o `maxlength` do navegador conta a quebra de linha como 1 caractere e o envio a manda como CRLF (2), então 495 caracteres em 8 linhas chegam com 503 e passam do `REGISTRO_TECNICO_MAX_CARACTERES`; o serviço não conclui e o texto se perde (`agendamentos/services/fila_do_dia.py`, `concluir_atendimento`) — passar pelo `normalizar_observacao` do carrinho, que já resolve isso na observação do tutor; (b) **minutos sem teto no catálogo e nas condições:** `catalogo/formularios.py`, `minutos()`, deixa o limite *"para o serviço"*, e o serviço não confere — 40000 minutos estouram a coluna `smallint` (`DataError`) ou dão um `ValidationError` sem tratamento (`fornecedores/services.py`, `salvar_condicoes`): 500, e o dono perde o formulário inteiro — teto conferido no serviço e o erro como `LoteInvalido`/`AreaIncompleta`; **a decidir na tarefa:** teto como parâmetro (§4.12) ou o limite da coluna. Teste vermelho antes de cada um | **Antes do piloto** — no teste o Studio lança o catálogo sozinho (G5) e o tosador escreve na conclusão; a decidir em que tarefa entra |
| G125 | **O que a remarcação (T-027) deixa para outras tarefas** *(11/12/2026, T-027 — revisor de agenda)* — (a) **a régua de mensagens não acompanha o horário novo:** a `MensagemEnviada` é única por `(reserva, tipo)`, então M2/M3/M4 já enviadas para o horário velho não saem de novo, e nenhuma mensagem avisa a remarcação (`notificacoes.md`); (b) ✅ *(11/12/2026, Thábata — decidido no PR #142)* **pet já numa viagem do taxi dog** (`ParadaTaxiDog`) **não se remarca** pelo `remarcar` — a parada guarda a janela da busca, e mover só o atendimento mandaria o motorista no horário velho (§4.23); quem resolve é o pet shop, tirando o pet da viagem antes — a porta para isso ainda não existe; (c) **deadlock possível** entre `remanejar_em_lote` (trava recurso e agendamento intercalados) e a remarcação (todos os recursos, depois os agendamentos) — vira a mensagem do §10.6, sem perda; (d) **`IDOSO` não é recomposto** quando a remarcação muda o dia: o snapshot é o que foi comprado (§3.7.6); (e) faltam corridas de teste no móvel (vaga e van), remarcação × `criar_reserva` no mesmo recurso e remarcação × *"Chegou"* | (a) **T-033** (a tela do tutor) e **T-024** (pedido de remarcação) — **a decidir** qual mensagem sai; (b) **T-030** (montagem das viagens) ou **T-033**; (c) registrado, sem tarefa; (d) registrado — volta se o piloto mostrar; (e) **T-033** |
| G126 | **O *"sua vez"* do Pet Móvel fora da sequência colada** *(11/12/2026, T-088 — decisão da Thábata: construído ao pé da letra do `notificacoes.md` §6.1, e os documentos não decidem o resto)* — a conclusão chama o **seguinte imediato da fila da van no dia**, se a van ainda não o alcançou, sem olhar o horário dele (`deslize_da_fila.chamado_pela_conclusao`, regra única do motor e da folha *"Concluir e chamar o {próximo}"*). **Não decidido:** (a) **o primeiro da fila do dia** não é chamado por ninguém — não tem anterior que conclua; (b) **o buraco no roteiro:** cada parada é um horário só por van, então depois de um intervalo (9h numa cidade, 14h noutra) a chamada sai na conclusão do anterior, horas antes do combinado, dizendo que a van *"está no local"*; (c) **o seguinte que muda depois da conclusão:** a fila é lida no estado de agora, e a chave da trava é o pet chamado, não a conclusão — se o chamado cancela ou é declarado ausente, ou se uma reserva nova entra entre os dois na mesma van, o novo seguinte é chamado com o momento da conclusão antiga: até o atraso máximo sai, depois vira uma linha `SUPRIMIDA` (`PASSOU_DO_MOMENTO`) de uma chamada que nunca foi devida (*revisor-de-notificacoes*: travar pela conclusão — *"já há `CHAMADA_FILA` para esta conclusão"*); (d) **o *"sua vez"* e o deslize no mesmo minuto:** com o deslocamento até o seguinte, a mesma conclusão pode gravar *"a van está no local"* (`CHAMADA_FILA`) e *"a fila atrasou"* (`DESLIZE_FILA`, T-026) para o mesmo tutor — o texto do *"sua vez"* supõe a van parada na porta; (e) **dois pets do mesmo tutor em sequência:** a conclusão do primeiro grava o *"Serviço concluído"* dele e o *"sua vez"* do segundo, na mesma casa — dentro da exceção por pet do §1.1, mas lido como repetido. Se a regra mudar, `chamado_pela_conclusao` sai do módulo do deslize. No MVP a mensagem fica só no log (`SIMULADA`), então nada chega ao tutor; as linhas `CHAMADA_FILA` do piloto mostram quantas vezes cada caso aconteceria | **Antes do WhatsApp real (G2)** — decidir com a Thábata os cinco, de preferência com as linhas do piloto |
| G127 | **Ressalvas do motor de notificações na T-088** *(11/12/2026, revisores da T-088)* — (a) **a expiração do Pix só loga:** `expirar_pix_vencidos` (T-067) pega a falha por reserva e devolve normal, então o worker marca sucesso numa passada que falhou; o motor (`varrer`) e o deslize (`varrer_deslize`) levantam no fim — alinhar a T-067; (b) **o evento que estoura sempre** é relido a cada minuto enquanto está na janela de recuperação (um dia): ~1.440 `Failure` e `logger.exception` para o mesmo erro; (c) **a falha fora do cálculo** — a consulta que tira o que já está no log e o `bulk_create` — derruba a passada inteira (barulhenta, não silenciosa); (d) **o motivo `JANELA_DE_SILENCIO` sem deslize:** a regra 4 compara o momento real com o início mesmo quando nada deslizou (herdado da T-022, que conta com isso para a M3 do atendimento na abertura) — um *Pix confirmado* tocado depois da hora do atendimento sai com esse motivo; (e) **a M1 não olha se o Pix já foi confirmado:** o *"Recebi o Pix"* tocado antes da primeira varredura (até um minuto) grava a M1 *"pague até"* e o *"Pix confirmado"* juntos; (f) **o evento mais velho que a janela de recuperação** (worker parado mais de um dia) fica sem linha nenhuma — o mesmo buraco que o G120 manda mostrar no *"Saúde"* | (a), (b) e (f) **com o G120** (o bloco *"Saúde"* conta a `Failure` por função) · (c), (d) e (e) **antes do WhatsApp real (G2)** |
| G128 | **Trocar motorista ou veículo ENTRE duas viagens sobrepostas** *(11/12/2026, T-030)* — a Thábata decidiu manter as travas `motorista_sem_sobreposicao` e `veiculo_sem_sobreposicao` NOT DEFERRABLE, desde que o dono ajuste fácil: a montagem ganhou *"Trocar motorista ou veículo"*, num passo só, para um motorista ou veículo livre. O que não cabe nisso: **a permuta** — o João passa para a viagem do Paulo e o Paulo para a do João, no mesmo horário. Com trava NOT DEFERRABLE, a primeira troca colide antes da segunda; hoje o dono troca um deles por um terceiro livre, ou desfaz uma viagem. Fazer: as duas travas viram `DEFERRABLE INITIALLY IMMEDIATE` (migration, antes de existir dado de viagem em produção) e uma porta *"Trocar com a viagem X"* que faz as duas mudanças num `UPDATE` só ou com `SET CONSTRAINTS … DEFERRED` (`docs/arch/concorrencia-agenda.md` §10.2) | Quando um dono pedir a permuta no piloto, ou junto da tela do motorista (T-031) se ela trouxer troca de escala |
| G129 | **O que o pedido de remarcação (T-024) deixa para depois** *(11/12/2026, T-024 — revisores de agenda e de notificações)* — (a) **desfazer A→B→A no roteiro:** a linha que muda de lugar e volta pode colidir com a parada que ficou só para quem já está no lugar antigo (`parada_movel_unica`) — a tela mostra o erro, sem perda; (b) **profissional com regra própria (D2) no *"Só por um período"* do Pet Shop:** fica de fora dos `Bloqueio` do período, porque não segue o horário da loja — se o dono quiser fechar as horas dele também, fecha pelo dia; (c) **M2–M4 com pedido aberto:** a régua segue mandando os lembretes do horário antigo, que continua valendo — certo pela regra, mas *"Bom dia, hoje é o dia do Thor"* com o pedido sem resposta pode confundir; e depois de remarcar pelo pedido nenhuma mensagem sai (G125 (a)); (d) **N13 com `enviada_em` futura:** no MVP o log guarda a hora deslizada como `SIMULADA`; o envio real (G2) precisa de um estado *"agendada"* e de quem envie na hora; (e) ***"Ver outros horários"* é uma lista na página do pedido**, não a tela de horário do carrinho que o mock sugere — decisão da rodada, a revisar com o designer; (f) **Admin da `PedidoRemarcacao`** não existe (só leitura, quando a equipe precisar ver); (g) **o buraco do período fecha pela rede diária** quando o cliente sai por outro caminho que não o pedido (cancelamento, Pix, remarcação direta) — até a passada seguinte do horizonte (ou da expiração do Pix), o pedaço pode ser vendido; (h) **rede de reconciliação para o pedido que não nasceu:** o aviso roda depois do commit da mudança, e a falha vai para o log de erro (§4.23) sem nova tentativa — a mudança fica salva e o cliente sem pedido; (i) o `fechar_pedacos_livres` da loja **anterior à T-024** fecha da loja inteira em volta do cliente e deixa o buraco aberto para os outros profissionais (o mesmo achado do período, que a T-024 corrigiu só no período) | (a), (b), (e), (f) **registrado** — volta se o piloto mostrar · (c) **T-033** (com o G125 (a)) · (d) **com o G2** · (g), (h) **antes do oficial** · (i) **a próxima tarefa que mexer no *"Fechar horário"* da loja** |

---
 
## 11. Agenda de decisões
 
1. ✅ **Stack**
2. ✅ **Modelagem de dados** — `docs/arch/modelagem-dados.md` §3.1 a §3.9
3. ✅ **Concorrência e integridade da agenda** — `docs/arch/concorrencia-agenda.md` §10
4. ✅ **Modelo financeiro** — **`docs/arch/financeiro.md` §14**
5. ⬜ **Gateway de pagamento** — ⚠️ **não fecha por decisão nossa**: depende das 12
   perguntas de `docs/arch/roadmap.md` §9.3 respondidas por escrito. ✅ **Step 2** — o MVP não
   tem gateway (§6)
6. ✅ **Motor de notificações** — **`docs/arch/motor-notificacoes.md` §15**
7. ✅ **Hospedagem, ambientes e observabilidade** — `docs/arch/hospedagem.md` §13
8. ✅ **Segurança, isolamento e LGPD** — **`docs/arch/seguranca-lgpd.md` §16**
9. ✅ **Etapas de construção** — E0 a E7, no vocabulário do topo
10. ✅ **Estratégia de uso do Claude Code** — §12 · aberturas da E2 (`docs/arch/concorrencia-agenda.md` §10.8)
---
 
## 12. Protocolo: onde decidir, onde construir ✅
 
| Onde | O quê |
|---|---|
| **App do Claude / Cowork** | decidir · comparar trade-off · pesquisar preço e norma · escrever e revisar `docs/*.md` · priorizar |
| **Claude Code (terminal)** | **tudo que toca arquivo do repositório** |
 
**Se o resultado é um arquivo versionado no Git, é Claude Code.** Se é uma decisão, é
conversa. **A decisão fechada vira parágrafo em `docs/` antes de virar código.**
 
> ⚠️ **Por quê:** desenho em conversa muda várias vezes numa hora. Se a primeira versão vira
> migration, sobram migrations de correção e tabela com campo morto.
 
### 12.1 Disciplina de sessão
 
- **Uma tarefa = uma sessão = um commit revisável.** `/clear` entre tarefas.
- **Plan mode antes de executar.**
- **Nunca aceitar migration sem ler.**
- **Subagente só onde há julgamento** — configuração com teste objetivo não se beneficia, e
  cada subagente reconstrói o contexto do zero — dois subagentes de exploração num item de
  seis arquivos estouram o limite de sessão.
- **Avaliar o Max** na segunda vez que bater o teto com trabalho esperando.
### 12.2 O que construir no `.claude/` do repositório
 
| O quê | Faz | Quando |
|---|---|---|
| **Skill `nova-entidade`** | UUID público, UTC, snapshot onde §4.7 manda, três estados onde §4.9 manda | **E1** |
| **Skill `guarda-de-escopo`** | responde se a tarefa é MVP, step 2 ou step 3, **citando o documento** | **E1** |

> ⚠️ O `guarda-de-escopo` (um **subagente**, `.claude/agents/guarda-de-escopo.md`) lê também
> o `docs/arch/telas.md` §17.11.4.
| **Subagente `revisor-financeiro`** | revisa mudança que toca dinheiro contra `docs/arch/financeiro.md` §14 inteiro — invariante soma zero, idempotência, reconciliação | **antes de E5** |
 
> ⚠️ **O hook de pre-commit não é `.claude/`, é git
> hook versionado (`.githooks/`).** Hook em `.claude/` só intercepta commit
> feito pelo Claude Code — commit direto no terminal passaria direto. Git
> hook cumpre "barra commit vermelho" dos dois lados. Setup e limitações em
> `claude/ambiente-desenvolvimento.md`.
>
> O hook roda **grep de segredo → `ruff check` → `pytest`**, e o CI
> roda `ruff check` antes do `pytest`. O ruff é só `E9` + `F` — erro real, sem isort e
> sem formatter.
 
### 12.3 A fundação (E0)
 
1. `docker-compose.yml` com Postgres 16 e `btree_gist`.
2. `django-admin startproject`, 9 apps, `<app>/services.py` desde o primeiro commit, `contas.Usuario` antes do primeiro `migrate`.
3. Tailwind v4 via CLI + HTMX estático — `docs/arch/hospedagem.md` §13.9.
4. `pytest` + testes que guardam decisão + GitHub Actions.
5. **Deploy do esqueleto: web + `/health/`** — `docs/arch/hospedagem.md` §13. *(Worker: G35.)*
6. Hook de pre-commit — git hook em `.githooks/`, testado nos dois sentidos.
