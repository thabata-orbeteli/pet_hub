# Pet Hub — Arquitetura Técnica
 
> Documento de **decisões técnicas**. O contexto de negócio e produto está em `docs/produto.md`.
> Do §1 ao §5, lido antes de escrever código; o §6 e o §7 se consultam por busca.
 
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
> oficial"* (`docs/status.md` §11). **Pet Móvel, Pet Shop e taxi dog**, a coordenada da
> loja (G21, digitada na aprovação), distância em km, ordenação, nota na busca, curadoria de bairro (G55) e taxi dog por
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

Antes de escrever código, leia **do §1 ao §5** deste arquivo. O **§6** (escopo) e o **§7** (pendências) são consulta:
busque pelo assunto ou pelo número, nunca inteiros. Depois leia **apenas** o arquivo da área que vai tocar — e, se ele
for grande, só a seção.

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

⚠️ **Do §1 ao §5, cada linha é custo fixo de contexto** — é o que se lê antes de qualquer código. No §6 e no §7 fica só a
decisão que vale hoje e o que está em aberto: feito, sai; o histórico é do Git.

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
| **consulta outras linhas ou precisa de lock** — inclusive ler, pela FK, o `tipo` do fornecedor ou as funções do profissional (`atende`, `dirige`) | **função no serviço** | chama o **mesmo serviço**: no `clean()` se a regra não trava, no `_post_clean()` se trava (G40) |
| **é sobre a própria linha, sem consulta** | **`Model.clean()`** — ou CHECK, quando o banco consegue expressar (§4.19) | herda pelo `full_clean()` |
 
**Por quê:** `Model.clean()` não roda no `save()` nem no `objects.create()` — só no
`full_clean()`, e só para quem lembrar de chamar. O lock só vale dentro da transação do
serviço. E o worker chama o serviço, nunca o form (§4.1).
 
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
| **`inicio` × `inicio_previsto`** | Fica no MVP | 27/08 |
| **A mesma pessoa pode atender e dirigir**, nunca num banho e numa viagem no mesmo horário (G134, T-091) | Fica no MVP | **13/12** |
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
| **Nome de marca provisório "Auzza"** — o nome interno (`pet_hub`, apps, banco) **não muda** · **marca é configuração**: `BRAND` + tokens no `@theme` (`docs/marca-identidade.md`) | Fica no MVP | **14/11** |
| **Motivo do atraso na mensagem** — trânsito só com declaração **e** medição (`notificacoes.md` §6.4, N9) | Fica no MVP | **14/11** |
| **Busca sem cadastro** — região por botão ou por CEP; o CEP vai no corpo de um POST, nunca na URL, nunca persistido nem logado (`docs/arch/modelagem-dados.md` §3.8.7) | Fica no MVP | **14/11** |
| **Regime Max** — a Thábata aprova plano e PR; fila, lista de parada, merge restrito (`claude/orquestracao-e-modelos.md` §10) | Processo | **14/11** |
| **Sexo do pet opcional no cadastro (`Pet.sexo`), decidindo o artigo** — sem sexo, sem artigo (`docs/arch/modelagem-dados.md` §3.3, `marca-identidade.md` §5.2.1, `notificacoes.md` N10) | Fica no MVP | **14/11** |
| **Taxi dog com preço em três estados** — não oferece · com taxa · incluso (**valor 0**, na tela "Incluso"); cobrado por reserva (`docs/arch/modelagem-dados.md` §3.5.4) | Fica no MVP | **14/11** |
| **Busca:** filtro `Todos · Pet Shop · Pet Móvel · Oferece taxi dog` só com 2+ tipos na região · nomes "Pet Shop" e "Pet Móvel", nunca "loja" · cartão com o bairro + *"~N km do seu bairro"* · preço só com pet e serviços · sem resultado não afirma o motivo (`docs/arch/modelagem-dados.md` §3.8.6) | Fica no MVP | **14/11** |
| **Carrinho:** os serviços de um pet são sempre **em sequência**; dois pets ao mesmo tempo só com dois profissionais livres ou duas vans do mesmo fornecedor; taxi dog em linha própria (`docs/arch/telas.md` §17.11.2) | Fica no MVP | **14/11** |
| **Serviço bloqueado ou indisponível para o pet, com o motivo, sem esmaecer** — "nem aparece" só para o que não é oferecido em nenhum perfil (`catalogo-servicos.md` §5, §5.7, §6.2, G53) | Fica no MVP | 27/10 |
| **Escolher horário:** faixa de ~10 min; **dia sem vaga nunca some**; dois pets: **em sequência primeiro, selo "Mais comum"** (`docs/arch/telas.md` §17.11.3, `marca-identidade.md` §6.8) | Fica no MVP | **14/11** |
| **Agenda do dia:** o dono tem "Recebi o Pix" e "Cancelar por falta de pagamento"; atualiza a cada 60 s, com estado sem conexão; o destaque é o selo **"1ª vez"** (`docs/arch/telas.md` §17.11.5, G56) | Fica no MVP | **14/11** |
| **Van escolhida na vaga, opcional** — preferência de rota, não contrato; ocupada na reserva → outra van; o tutor nunca vê a van (`docs/arch/modelagem-dados.md` §3.5.5.2, §3.5.5.10, G59) | Fica no MVP | **14/11** |
| **Sugestão automática de van** · por GPS só com app nativo | Step 2 (`docs/arch/roadmap.md` §8.20) | **14/11** |
| **Sem página própria do pet shop** — da busca direto ao carrinho, com nome, tipo e endereço no topo (`docs/arch/telas.md` §17.11.7) | Fica no MVP | **14/11** |
| **Avaliação do pet shop coletada no MVP**; a nota só aparece com 10+ avaliações, sempre com a quantidade; nota na busca com a T-039 (`docs/arch/telas.md` §17.11.7, `cancelamentos.md` §8.1) | Fica no MVP | **14/11** |
| **Conta do tutor** — nome, celular com WhatsApp, e-mail e senha obrigatórios; celular e e-mail únicos; sem endereço e sem CPF (`docs/arch/telas.md` §17.11.8) | Fica no MVP | **14/11** |
| **Código de acesso pelo WhatsApp** | Step 2 | **14/11** |
| **Cadastro do pet em uma página, três blocos**; nascimento por mês e ano grava o dia 1; bravo e necessidades com Sim/Não sem pré-marcação (`docs/arch/telas.md` §17.11.9) | Fica no MVP | **14/11** |
| **Vagas (Pet Móvel) e Horários (Pet Shop)** — padrão + próximas semanas; exceção de um dia só sem reserva (`docs/arch/telas.md` §17.11.10) | Fica no MVP | **14/11** |
| **Pedido de remarcação quando o dono muda horário ou roteiro** — sem resposta, o horário antigo vale; **não é cancelamento do fornecedor** (`docs/arch/telas.md` §17.11.11, `notificacoes.md` N13) | Fica no MVP | **14/11** |
| **Agenda do dia e fila do dia** — por van ou por profissional; fila com o próximo passo em botão grande (`docs/arch/telas.md` §17.11.12) | Fica no MVP | **14/11** |
| **Tolerância de espera do motorista e da van: 15 min** · tutor não desceu / ninguém em casa (`docs/arch/telas.md` §17.11.13, `notificacoes.md` §8, N2, N12) | Fica no MVP | **14/11** |
| **Busca do taxi dog não realizada** — só com prova; 15 min para o tutor responder; remarcar com taxi dog = encerrar + reserva nova, **sem cobrança avulsa** (`cancelamentos.md` §4.4, G63) | Fica no MVP | **14/11** |
| **Chat in-app tutor ↔ fornecedor/motorista** — entra junto com o login individual do profissional (`docs/arch/roadmap.md` §8.3); só com a reserva em andamento; sem expor telefone; o histórico é evidência de contestação, com prazo de retenção (`docs/arch/seguranca-lgpd.md` §16.4). No MVP: "Ligar" + mensagens de passo (`notificacoes.md` §9.1) | Step 2 | **14/11** |
| **Catálogo em lote e "O que atendo"** — preço e tempo por porte + acréscimo por pelagem; **sem multiplicadores**; regerar mantém os ajustes à mão (`docs/arch/telas.md` §17.11.14, `catalogo-servicos.md` §5.6) | Fica no MVP | **14/11** |
| **Resultado do mês** — margem da van × resultado com rateio no Pet Móvel; loja inteira no Pet Shop (`docs/arch/telas.md` §17.11.15) | Fica no MVP | **14/11** |
| **Resultado por funcionário** | Step 2 (`docs/arch/modelagem-dados.md` §3.9.6) | **14/11** |
| **Telas finais do tutor e do painel** (`docs/arch/telas.md` §17.11.16, §17.11.17) | Fica no MVP | **14/11** |
| **Toda tela em celular, tablet e desktop**, nas versões Pet Móvel e Pet Shop (com e sem taxi dog) — **exceto a do motorista do taxi dog, celular e tablet**; mocks em `docs/mocks/` (`docs/arch/telas.md` §17.4, §17.11.6) | Regra de trabalho | **14/11** |
| **Migração da carteira do pet shop** — o dono pré-cadastra tutores, pets e banhos fixos e passa o acesso ao cliente; depende da recorrência; **sem espaço reservado no modelo agora** (`docs/arch/roadmap.md` §8.22) | **Step 3** | **15/11** |
| **O MVP é um teste não oficial** — quem testa e quando começa: topo deste arquivo; lançamento oficial depois da lista *"Antes do oficial"* (`docs/status.md` §11) | Escopo | **15/11** |
| **Sem ondas: G21, distância em km, ordenação e nota na busca são MVP**, como a curadoria de bairro (G55) e o taxi dog por bairro (topo, `docs/arch/telas.md` §17.11.4) | Fica no MVP | **15/11** |
| **Pagamento no MVP: Pix direto ao fornecedor, antecipado** — a plataforma **não toca no dinheiro**; chave Pix na `Empresa`; o fornecedor confirma na agenda do dia: *"Recebi o Pix"* (→ `AGENDADO`) ou *"Cancelar por falta de pagamento"* (→ `CANCELADO`, origem `CLIENTE`) (`docs/arch/modelagem-dados.md` §3.6.5, §3.7.3, §3.9.1) | Fica no MVP | **15/11** |
| **Seletor de pagamento** — Pix ativo; **cartão, Apple Pay e Google Pay desabilitados, com "Em breve"** | Fica no MVP | **15/11** |
| **Gateway e a escolha dele** (`docs/arch/roadmap.md` §9.3) · **split, subconta, escrow** · **cartão e carteiras** · **cartão salvo** · **confirmação automática do Pix** · **`MovimentoFinanceiro` e reconciliação** (`docs/arch/financeiro.md` §14) | **Step 2** | **19/11** |
| **Sem comissão no MVP** — decidir antes do oficial (**G64**) | Fica no MVP | **15/11** |
| **Retenção e estorno continuam sendo a regra** (`cancelamentos.md`) e aparecem nas telas — no MVP **quem aplica é o fornecedor, fora da plataforma**, e o texto diz quem devolve; status, origem e antecedência continuam gravados (`docs/arch/modelagem-dados.md` §3.7.4) | Fica no MVP | **15/11** |
| **Modelo final de pagamento = gateway com subconta do fornecedor; o Pix direto é temporário, só do MVP.** O valor fica **retido na subconta do pet shop dentro do gateway** e **nunca transita pela conta da empresa** (`docs/arch/roadmap.md` §9.3, `custos.md` §5.3); a plataforma comanda a liberação (repasse semanal, `cancelamentos.md` §6) e o split separa a comissão (`docs/arch/financeiro.md` §14) | **Step 2** | **18/11** |
| **Confirmação do Pix no MVP:** *"Recebi o Pix"* não tem desfazer; *"Cancelar por falta de pagamento"* vale até a reserva expirar, sem retenção e fora da confiabilidade dos dois lados; **só o dono vê valor e botões** (`docs/arch/modelagem-dados.md` §3.7.3) | Fica no MVP | **18/11** |
| **Celular do tutor visível ao dono e ao `OPERADOR`** na agenda do dia, com *"Ligar"* (`docs/arch/seguranca-lgpd.md` §16.2) | Fica no MVP | **15/11** |
| **Motorista e banhista entram como `OPERADOR` da empresa** — login individual é step 2 (`docs/arch/roadmap.md` §8.3); as telas não personalizam pela pessoa logada, van, profissional e viagem são filtros guardados no aparelho (`docs/arch/telas.md` §17.11.12, §17.11.13) | Fica no MVP | **19/11** |
| **Worker entra com o motor de notificações**, com **envio só em log** no MVP; o envio real é step 2 (G2, `docs/arch/motor-notificacoes.md` §15) | Fica no MVP | **15/11** |
| **E5 não é etapa do MVP** (topo) | **Step 2** | **15/11** |
| **Backup** — o MVP não tem dado real; o plano pago (G1) fica **antes do oficial** | Recorte | **15/11** |
| **O agente faz os merges; fila sem supervisão** — campo `Merge` com padrão `auto`, `manual` com revisor de agenda, financeiro ou notificações e nos fechamentos; quem decide o toque é o portão, e **o toque volta antes do oficial** (G50). Regras em `claude/orquestracao-e-modelos.md` §10.4.1, §10.4.2, §10.5 | Processo | **19/11** |
| **Sem custo novo antes do teste:** geocodificação, geolocalização e envio real de WhatsApp são step 2; tudo o que é operação do dia do pet shop está no MVP e funciona antes do teste | Recorte | **19/11** |
| **Pix com prazo de 20 min no MVP** — sem *"Recebi o Pix"* no prazo, a reserva expira sozinha (`EXPIRADO`, origem `SISTEMA`) e o horário fica livre; **sem confirmação depois do prazo**; **cancelar antes do Pix não custa nada**, mesmo com −4h (`docs/arch/modelagem-dados.md` §3.7.3, §3.7.4, `docs/arch/concorrencia-agenda.md` §10.4) | Fica no MVP | **19/11** |
| **Devolução no MVP: pelo pet shop, pelo Pix, em até 24 horas**, fora da plataforma; o prazo entra no termo de adesão (G65) (`cancelamentos.md`, topo) | Fica no MVP | **19/11** |
| **Crédito no app em vez de devolução** — crédito com o pet shop ou saldo na plataforma, depois das exigências legais (**G69**, `docs/arch/roadmap.md` §8.14) | **Step 2** | **19/11** |
| **Endereços do tutor e endereço padrão** — *"Endereço do atendimento"* só com Pet Móvel ou taxi dog; o primeiro salvo vira padrão; apagar o padrão com 2+ restantes deixa sem padrão (`docs/arch/modelagem-dados.md` §3.8.4, `docs/arch/telas.md` §17.11.2, §17.11.8) | Fica no MVP | **19/11** |
| **Recuperação de senha** — link de 1 h, uso único; nenhuma tela revela se o e-mail tem conta (`docs/arch/seguranca-lgpd.md` §16.6) | Fica no MVP | **19/11** |
| **Busca com distância e ordenação** — `Distância · Preço · Nota`; Pet Móvel no topo por distância; preço = total da reserva; nota com 10+ primeiro (`docs/arch/modelagem-dados.md` §3.8.6, `docs/arch/telas.md` §17.11.1). **Ordenar por disponibilidade → step 2** | Fica no MVP | **19/11** |
| **Painel da equipe** — interno, desktop e tablet; *"Ainda não disponível"* para bloco sem dado (`docs/arch/telas.md` §17.11.18) | Fica no MVP | **19/11** |
| **Pet que faleceu** — vai para *"Histórico"*, com desfazer; reservas futuras canceladas sem custo, mesmo com −4h; origem `CLIENTE` (`docs/arch/modelagem-dados.md` §3.3, §3.7.4) | Fica no MVP | **19/11** |
| **Autocadastro do fornecedor** — **CNPJ obrigatório**; status `RASCUNHO → EM_ANALISE → APROVADO \| RECUSADO`, `APROVADO ↔ PAUSADO`; **aprovação sempre manual, pela dona**; **CNPJ já cadastrado é recusado** (multi-unidade é a mesma `Empresa`); coordenada digitada pela dona na aprovação, só Pet Shop (`docs/arch/telas.md` §17.11.19 A) | Fica no MVP | **21–22/11** |
| **Chave Pix do fornecedor** — CNPJ, e-mail, celular ou aleatória; **formato de CPF recusado**; a dona confere o recebedor na aprovação (`docs/arch/telas.md` §17.11.19 B) | Fica no MVP | **21–22/11** |
| **Mudança que exige análise fica pendente; até a dona aprovar, vale o aprovado** — CNPJ, chave Pix e endereço da loja (`docs/arch/telas.md` §17.11.19 C) | Fica no MVP | **21–22/11** |
| **Pausar fornecedor não mexe em reserva existente**; histórico de ações administrativas só de inserção (`docs/arch/telas.md` §17.11.19 D). Pausa com cancelamento pela plataforma → **step 2** (`docs/arch/roadmap.md` §8.25) | Fica no MVP | **21–22/11** |
| **Back-office da dona, com ações** — *"Movimentado pelo app"* (Pix confirmado − devoluções; nunca "ganhos"); permissão *"ver custos da plataforma"* só da dona. **O Django Admin fica só para emergência** (`docs/arch/telas.md` §17.11.19 E) | Fica no MVP | **21–22/11** |
| **Dados do pet shop e logins da equipe** — `OPERADOR` com usuário `{empresa}.{posto}`; **mudança de cadastro vale para reservas novas e nunca cancela nada sozinha**; van ou profissional com reserva futura não sai (`docs/arch/telas.md` §17.11.19 F) | Fica no MVP | **21–22/11** |
| **Navegação do painel** — **o operador vê só agenda, fila e taxi dog** (`docs/arch/telas.md` §17.11.19 G) | Fica no MVP | **21–22/11** |
| **Contato da equipe em configuração** — WhatsApp (`wa.me`) e e-mail, nunca fixos no código (`docs/arch/telas.md` §17.11.19 H) | Fica no MVP | **21–22/11** |
| **Verificação automática do CNPJ** (G72) · **chave Pix substituída pela subconta do gateway** · **pausa com cancelamento pela plataforma** (`docs/arch/roadmap.md` §8.23–8.25) | **Step 2** | **21–22/11** |
| **Custos do pet shop lançados pelo dono** — categoria opcional (G25); trechos de valor; o passado só muda por ação explícita, com confirmação; linha *"Custos sem divisão"* (`docs/arch/modelagem-dados.md` §3.9.4–3.9.6; as formas de dividir estão na linha de 12/12) | Fica no MVP | **21–22/11** |
| **Custos da plataforma no back-office** — tabela separada da dos pet shops, com permissão própria (`docs/arch/modelagem-dados.md` §3.9.7) | Fica no MVP | **21–22/11** |
| **Exclusão de conta** — senha para confirmar; **reserva aguardando Pix, atendimento de hoje e Pix a devolver impedem a exclusão** (`docs/arch/seguranca-lgpd.md` §16.4.1; validação jurídica no G60) | Fica no MVP | **21–22/11 · 19/12** |
| **Páginas de erro** — 404 conforme o papel; **500 estática, sem banco e sem dado do usuário** (`docs/arch/telas.md` §17.11.20; T-077) | Fica no MVP | **21–22/11** |
| **Política de privacidade e termos: provisórios antes do piloto, validação jurídica antes do oficial** — aceite por documento e por versão (`docs/arch/telas.md` §17.11.21; G60) | Fica no MVP | **21–22/11** |
| **O que não se pode colocar na reserva é texto, não controle desabilitado**; controle desativado só para ação que existe mas ainda não está liberada (`docs/arch/telas.md` §17.11.2) | Fica no MVP | **21–22/11** |
| **Fechar o dia no MVP** — aguardando Pix cancela sem nada a devolver; **só do dono** (`docs/arch/telas.md` §17.11.17, `cancelamentos.md` §5.3; reserva paga: linha de 13/12) | Fica no MVP | **21–22/11** |
| **Bairro pelo texto do ViaCEP, cidade pela faixa de CEP** — bairro não reconhecido ou ViaCEP fora do ar: o tutor escolhe na lista dos bairros ativos, nunca em texto livre; só o nome que não casou é contado em `BairroNaoReconhecido`, sem o CEP (`docs/arch/modelagem-dados.md` §3.8.1, §3.8.2) | Fica no MVP | **25/11** |
| **Worker só local, sempre grátis no MVP** — sem Background Worker no `render.yaml`; o `/health/` só confere o sinal de vida onde `PETHUB_WORKER_ATIVO` está ligada; no teste, máquina local apontada à demonstração (**G83**; `docs/arch/hospedagem.md` §13.2, §13.5) | Recorte | **25/11 · 13/12** |
| **E-mail no MVP sem custo** — Resend Free **sem domínio** (`onboarding@resend.dev`), só entrega à conta da Thábata; avisos a terceiros pelo WhatsApp dela, à mão; senha esquecida pelo link gerado no back-office. SMTP na porta **2587** (o Render Free bloqueia 25/465/587). Domínio próprio antes do oficial (**G82**) | Recorte | **25/11 · 09/12** |
| **Nome provisório no teste interno** — o teste com o Studio e os colegas é interno, com o nome provisório avisado a quem testa; nome e slogan fechados **antes do oficial** (`marca-identidade.md` §1) | Recorte | **25/11** |
| **"Só um pet" no checkout** — o confirmar diz *"{O pet} fica fora desta reserva."*; o total é só dos reservados; os outros pets continuam no carrinho; a *"Reserva criada"* oferece *"Agendar {o pet}"* (`docs/telas.md`, pendência 33) | Fica no MVP | **25/11** |
| **O teste com o Studio começa pelo autocadastro do dono, sem conversa prévia** — G5, G25 e K7 são observados no que ele lançar (`docs/status.md` §11.1) | Recorte | **26/11** |
| **Pet Móvel atende a cidade inteira ou só alguns bairros** — declara por cidade; a vaga (`ParadaMovel`) continua por cidade; só bairros ativos contam; visitante só com a cidade vê *"Atende alguns bairros de {cidade}"* (`docs/arch/modelagem-dados.md` §3.8.3) | Fica no MVP | **26/11** |
| **Saída "Meu bairro não está na lista"** — o endereço é salvo com a região = a cidade do CEP, sem linha em `BairroNaoReconhecido`; Pet Móvel da cidade inteira atende, Pet Móvel de alguns bairros e taxi dog não. Nada de *"escolha o mais próximo"* nem texto livre (`docs/arch/modelagem-dados.md` §3.8.1; `docs/telas.md` pendência 34) | Fica no MVP | **26/11** |
| **Busca: aparece quem está aprovado e tem catálogo, com ou sem vaga aberta** (`docs/arch/telas.md` §17.11.19 A6). **Filtrar por data é step 2**: com poucos fornecedores no piloto, o tutor olha todas as agendas rápido | Fica no MVP · **filtro por data: step 2** | **09/12** |
| **Tirar uma coluna em dois deploys (expand/contract)** — o Render roda `migrate` com a versão antiga no ar; a coluna sai num deploy **depois** do que parou de lê-la, nunca no mesmo | Processo | **09/12** |
| **Bloquear (banir) cliente e fornecedor é step 2** — no MVP a equipe só pausa, reativa e recusa fornecedor. O histórico de ações administrativas já tem o espaço, que nada grava no MVP (`produto.md`, step 2; `docs/arch/telas.md` §17.11.19 item 19) | **Step 2** | **09/12** |
| **Agenda do dia: quem marca e quem vê** — *"Recebi o Pix"* é marcado à mão pelo dono (origem `FORNECEDOR`); o `OPERADOR` navega em **qualquer dia**, com celular e endereço (`docs/arch/seguranca-lgpd.md` §16.2; permissão por operador: `docs/arch/roadmap.md` §8.26) | Fica no MVP · **permissão por operador: step 2** | **10/12** |
| **Visitante com CEP: a busca sabe o bairro** — a sessão guarda o id do bairro ao lado do da cidade, e vale a mesma regra do endereço salvo; bairro não reconhecido ou ViaCEP fora do ar: segue só com a cidade (`docs/arch/modelagem-dados.md` §3.8.7) | Fica no MVP | **08/12** |
| **Minha conta e a navegação do tutor** — **trocar e-mail, celular ou senha pede a senha atual**, e o valor novo vale na hora (confirmar o e-mail novo é o G114); cabeçalho: "Buscar" · "Agendamentos" · "Minha conta" (`docs/arch/telas.md` §17.11.8, `docs/arch/seguranca-lgpd.md` §16.6) | Fica no MVP | **10/12** |
| **O taxi dog que deixa de valer avisa** — o pet shop não oferece mais, ou nenhum endereço do tutor fica na área: aviso com o motivo, uma vez, e o pedido sai da sessão. Se só o endereço marcado sai da área, a busca troca para o padrão, também com aviso. Nos dois casos, o confirmar não cria a reserva em cima do que o tutor não viu. Textos em `marca-identidade.md` §6.7. **Só o taxi dog:** o Pet Móvel é o G117 | Fica no MVP | **10/12** |
| **Custos do dono: quatro formas de dividir o custo da empresa** — todas as vans ativas (igual ou pelo faturamento), uma van, as vans marcadas (igual ou pelo faturamento) e **valor por van**. Receita = só o concluído (+ taxi dog no Pet Shop). Editar o mensal não troca a van (parar e criar outro). **Fica de fora (pós-MVP):** prestadores, caixa da van, cartão, conciliação, DAS e sócios (`docs/arch/modelagem-dados.md` §3.9.4–3.9.5) | Fica no MVP · **gestão completa: pós-MVP** | **12/12** |
| **O taxi dog sem endereço na área aparece desativado** (cadeado, borda tracejada, nunca esmaecer), com o motivo de cada endereço e *"Adicionar endereço"* como saída; *"Eu levo até a loja"* continua marcado; o pet shop que não oferece segue sem mostrar o taxi dog (`docs/arch/telas.md` §17.11.2) | Fica no MVP | **10/12** |
| **Fechar o dia: a reserva paga cancela na hora e remarcar leva o Pix** — até **24 h depois do fechamento** (`FECHAR_DIA_REMARCAR_HORAS`), no mesmo pet shop, para os mesmos pets e serviços; nasce uma reserva nova **já confirmada, sem Pix novo** (`originada_de`). Com *"Prefiro a devolução"* ou o prazo vencido, o pet shop devolve o valor inteiro (`cancelamentos.md` §5.3; `docs/arch/modelagem-dados.md` §3.7.6) | Fica no MVP | **13/12** |
| **Minha confiabilidade — estágio 1** — contagem **sempre pela origem** (a recusa por atraso conta; a mudança de agenda e a falta de pagamento, não). **Atraso pelo tipo**: Pet Móvel = (chegada ou início, o que vier primeiro) − combinado; Pet Shop = início − o mais tarde entre combinado e chegada do pet; a partir de `CONFIABILIDADE_ATRASO_MINUTOS` (20) (`cancelamentos.md` §8; `docs/arch/telas.md` §17.11.17) | Fica no MVP | **13/12** |
| **"O que ficou `AGENDADO` depois da meia-noite" não é do fechamento do dia** (`docs/arch/motor-notificacoes.md` §15.2); o pet esquecido em `AGENDADO` virou o **G142** (T-035) | Recorte | **13/12** |
| **Busca: o km parte do centroide do bairro, que vem do OpenStreetMap** (o IBGE não serviu); bairro sem par fica sem km (**G145**); o aviso da ODbL aparece quando há km; *"Distância"* desativada diz por quê. **O preço da ordenação soma a taxa do taxi dog só com o filtro *"Oferece taxi dog"*** e quando ele busca no bairro (`docs/arch/modelagem-dados.md` §3.8.2, §3.8.5, §3.8.6) | Fica no MVP | **14/12** |
 
---

## 7. Pendências com gatilho

> Não leia inteira: busque pelo número (`grep '| G149 |'`) ou pelo assunto. **Só o que está em aberto** fica
> na tabela; letra que falta numa pendência já foi feita. Feita a pendência, a linha sai daqui e vira uma linha em
> *Fechadas*, com o lugar da regra — o histórico fica no Git.

| # | Pendência | Gatilho |
|---|---|---|
| G1 | **Migrar o banco para plano pago com PITR** | **Antes do oficial** — o MVP não tem dado real |
| G2 | **Submeter templates de WhatsApp à Meta** — no MVP o motor só simula (envio em log); o envio real é step 2. Antes de submeter, revisar a lista do `notificacoes.md` §10 (*"Antes de submeter"*): *"Quero o estorno"*, *"Total pago"* e similares precisam dizer **quem devolve**; entram dois templates novos, **"Pix confirmado"** e **"Reserva cancelada por falta de pagamento"**; no MVP o M1 é "Reserva criada" | Assim que a conta existir · **antes do oficial** |
| G3 | Revisar necessidade de PITR de 30 dias | Quando o volume justificar |
| G4 | **Reconferir preços de provedores** | Antes de contratar |
| G5 | **Validar em campo a tabela de preço de 3–4 pet shops** — observar o catálogo que o dono lança no autocadastro, sem conversa prévia; leva junto o **K7** (bravo e idoso; *trimming/stripping* × *deslanche* — `catalogo-servicos.md` K7) | **No teste com o Studio — observar** |
| G6 | **Verificar KYC de subconta para pet shop informal** — o CNPJ obrigatório (`docs/arch/telas.md` §17.11.19 A) já responde parte; no step 2 a subconta substitui a chave Pix (`docs/arch/roadmap.md` §8.24) | **Escolha do gateway (step 2)** |
| G8 | **Recalibrar as faixas de peso→porte** | Após ~30 atendimentos por porte |
| G11 | **Recalibrar parâmetros escolhidos sem dado** | Após o piloto |
| G12 | **Refinar o tempo de deslocamento por região** — hoje o retorno de cada pet da volta é a saída + o deslocamento médio, igual para todas as paradas | Após ~3 meses de viagens |
| G13 | ⚠️ **Base do Simples: comissão ou total?** — com contador | **Antes do oficial** e na **escolha do gateway (step 2)** |
| G14 | **Limite inicial de subcontas do gateway** | **Escolha do gateway (step 2)** |
| G15 | **Rate card oficial da Meta** — serviço e utility na janela, cobrados desde 01/10/2026 (`custos.md` §3.2) | **Antes de ligar o envio real de WhatsApp (step 2)** |
| G16 | **Marca no INPI** — 18 a 34 meses | Assim que o nome fechar |
| G17 | **Gateway retém por ≥45 dias** e faz estorno parcial de split? | **Escolha do gateway (step 2)** |
| G18 | **Medir a frequência de remarcação tardia** | Após o piloto |
| G20 | **Revisar as faixas de CEP** e os **nomes de bairro** da `regioes` 0004 no ViaCEP, com a fila `BairroNaoReconhecido` como entrada | Anual |
| G22 | **Migrar para CNPJ próprio** (`custos.md` §5.2.1) | **Antes do oficial** |
| G23 | **Validar o produto com um fornecedor FIXO** — inclusive se `Bloqueio` + regra por profissional via Admin bastam para a jornada da equipe (`docs/arch/concorrencia-agenda.md` §10.8 D2). Os parceiros são pet shops fixos de colegas da Thábata | **No teste do MVP** |
| G25 | **Validar as categorias de custo com um operador real** (`docs/arch/modelagem-dados.md` §3.9.4) — observar no autocadastro quais o dono usa e o que cai em `OUTRO` | **No teste com o Studio — observar**, junto do G5 |
| G26 | ⚠️ **Um mesmo CNPJ pode ter mais de uma subconta?** | **Escolha do gateway (step 2)**, com as 12 perguntas |
| G27 | **Medir se a vaga declarada bate com a realidade** | Após o piloto |
| G28 | **Medir se a van atribuída é a que foi de fato** — junto com o **G59** | Após o piloto |
| G29 | ⚠️ **Medir a latência Brasil→Ohio no celular do cliente** — se for com o tracing do Sentry, corrigir antes o **G51 (b)** | Durante o piloto fechado |
| G30 | **Reavaliar plano do Render** | Antes do piloto aberto |
| G31 | ⚠️ **Como consultar o status real de um pagamento** — endpoint, limite, listagem por período. **Sem isso não há reconciliação** | **Escolha do gateway (step 2)**, com as 12 perguntas |
| G32 | **Conferir a divergência do ledger contra o extrato do gateway** — se divergir com frequência, o desenho de `docs/arch/financeiro.md` §14.2 está errado, não a conta | Primeiras 4 semanas com dinheiro real pelo gateway (step 2) |
| G33 | `psycopg[binary]` em produção — a doc do psycopg 3 desaconselha; trocar pelo build sem binário | **Antes do oficial** |
| G37 | Tirar o `migrate` do `buildCommand` e rodá-lo como passo controlado (`preDeployCommand` ou manual) | **Antes do oficial** |
| G38 | Reavaliar `CompressedManifestStaticFilesStorage` (cache-busting por hash) — hoje o storage é sem manifest, para não acoplar `collectstatic` ao `pytest`; importa mais com a latência Brasil→EUA (G29) | Antes do piloto aberto |
| G40 | ⚠️ **`_post_clean` é API privada do Django** — os forms do Admin de `ParadaMovel` e `Van` dependem dela para rodar o serviço com o lock. O teste de Admin é o alarme | A cada atualização de versão do Django |
| G49 | **`ultima_observacao(pet)` vale em qualquer fornecedor — rever se passa a limitar ao mesmo.** O pré-preenchimento do carrinho (`catalogo-servicos.md` §6.2) usa a observação mais recente com texto, de qualquer pet shop; a instrução pode ter sido contextual. O custo é confusão, não vazamento (o texto é do próprio tutor, que edita antes de enviar). Correção, se houver atrito: filtrar por `agendamento__reserva__fornecedor`, caindo para qualquer um só sem histórico ali | **Durante o piloto** — primeiro relato de texto pré-preenchido fora de contexto |
| G50 | **Rever o merge automático** (`claude/orquestracao-e-modelos.md` §10). Merge na `main` é deploy e não há branch protection: quem segura é o CI e o portão (`.claude/hooks/portao-merge.py`). Risco aceito até lá: o `deny` é contornável pelo terminal; correção planejada: fine-grained PAT só para as sessões, sem permissão de issues, e a conferência do **G135**; enquanto o repositório for público, a branch protection também é uma opção. **O toque humano volta antes do oficial** (§10.5) | **Antes do oficial** |
| G51 | ⚠️ **CEP e telefone no Sentry.** Fechado em código, com teste: `include_local_variables=False`, `max_request_body_size="never"`, `before_breadcrumb` (ViaCEP e `data.request`), `before_send` (tira o `extra.request`, que levava a query — item (a)). **Falta (b):** com o tracing ligado, o span de template leva o contexto inteiro da tela (`spans[].data.context`), inclusive o telefone da busca de clientes, e o span de HTTP leva a URL do ViaCEP (A20). Descartar o `context` dos spans | (b) **antes de ligar o tracing (G29)** |
| G52 | ⚠️ **Pressão anônima na busca.** O limite por IP e o prazo total de 5 s no ViaCEP estão de pé (T-041, contador próprio no Postgres — `docs/arch/seguranca-lgpd.md` §16.6). **Falta:** conferir `WEB_CONCURRENCY` no painel do Render (o `gunicorn` sobe sem `--workers`); e o `BuscaSemResultado` é **inflável pelo GET** de `/busca/` com cidade sem pet shop na sessão, que o limite do POST não cobre — número falso de demanda, sem vazamento. Gravar só no POST não serve (a busca vazia com pet nasce no GET do filtro); deduplicar por sessão mudaria a semântica de "conta buscas" | `WEB_CONCURRENCY`: **antes do oficial** · métrica: ao desenhar o relatório do step 2 (`docs/arch/roadmap.md` §8.20) |
| G54 | **O artigo do `Pet.sexo` nos templates da Meta** vai **dentro** da variável (`notificacoes.md` N10), e isso muda o texto submetido. No app já vale, pelo filtro `artigo` (`marca-identidade.md` §5.2.1) | Antes de submeter os templates à Meta |
| G56 | ⚠️ **Risco: agendamento novo passar despercebido.** O selo **"1ª vez"** (`notificacoes.md` §9.1) só marca cliente novo neste pet shop; o de cliente que já veio entra sem destaque, e o cartão não mostra a hora em que foi feito (`docs/arch/telas.md` §17.11.5) | **Durante o piloto fechado** — primeiro relato de fornecedor que descobriu agendamento tarde |
| G59 | **Medir quantas vagas com van escolhida foram atendidas por outra van, e por quê.** A escolha é preferência (`docs/arch/modelagem-dados.md` §3.5.5.2) e o painel mostra *"Previsto · Foi"* (§3.5.5.4). Se divergir muito, ou a escolha não serve ao dono, ou a ordem do §3.5.5.10 está errada | **Durante o piloto** — junto com o **G28** |
| G60 | **Validar com advogado**: **(1)** os três documentos — Termos de uso, Termos para pet shops e Política de privacidade; **(2)** a tabela de retenção (inclusive registros de acesso e bloqueio por fraude, `docs/arch/seguranca-lgpd.md` §16.4.1); **(3)** os textos e o e-mail da exclusão; **(4)** a forma do aceite (linha sem caixa); **(5)** o dono aceitando pela empresa; **(6)** a regra do novo aceite e o que ela bloqueia; **(7)** *"Sem custo por enquanto"* (não pode gerar obrigação de gratuidade); **(8)** os textos da pausa e do bloqueio | **Antes do oficial** |
| G62 | **O taxi dog no estorno do último pet ativo** (`multiplos-pets.md` §3.5.1). A regra está em uso no MVP (`busca_nao_realizada.desfecho_do_taxi_dog`: o taxi dog segue o último pet ativo, com a mesma retenção). Falta no split: **(a)** o estorno do último cancelamento incluir a linha do taxi dog no recálculo (`docs/arch/modelagem-dados.md` §3.6.7); **(b)** essa linha entrar na soma zero (`docs/arch/financeiro.md` §14.2). **Teste previsto:** 2 pets + taxi dog → cancela 1 (o taxi dog fica, sem desconto) → cancela o outro (sai com a mesma retenção) → soma zero | **Step 2** — quando o `MovimentoFinanceiro` existir · `revisor-financeiro` |
| G63 | **Busca do taxi dog não realizada, no dinheiro do step 2** (regra: `cancelamentos.md` §4.4; o MVP está construído, T-032). Quem remarca **com** taxi dog encerra a original e abre reserva nova (`Reserva.originada_de`, FK genérica: serve a qualquer reserva que nasce de outra). Na original, os serviços voltam ao cliente e o taxi dog é `RETENCAO` ao fornecedor, **sem comissão** e com a taxa do gateway saindo do fornecedor; a nova é compra comum. **Cada reserva soma zero sozinha**, sem lançamento cruzado — é o teste previsto | **Step 2** · `revisor-financeiro` |
| G64 | **Comissão: quanto e quando a plataforma começa a cobrar.** O MVP não cobra. A referência de 10% e as regras do `docs/arch/financeiro.md` §14 (base sobre o total, nada sobre valor retido) são ponto de partida. Decidir com o G13 e com o efeito no Fator R (`custos.md` §5.2.1) | **Antes do oficial** |
| G65 | **Termo de adesão do fornecedor** — vai ao jurídico com os demais (G60). Incluir a **obrigação de o pet shop devolver o valor** pela regra de retenção e estorno (`cancelamentos.md`) enquanto o dinheiro estiver fora da plataforma, **em até 24 horas, pelo Pix** — inclusive quando o tutor pagou e o pet shop cancelou por falta de pagamento (`docs/arch/modelagem-dados.md` §3.7.3) e quando o Pix foi feito depois do prazo (G71) | **Antes do oficial** |
| G68 | ⚠️ **Confirmação manual do Pix**: se o dono esquecer de tocar *"Recebi o Pix"*, o tutor que pagou fica como *"Pagamento pendente"* e, em 20 min, a reserva expira (G71). Risco registrado, sem decisão | **Teste com o Studio** — observar |
| G69 | **Crédito no app em vez de devolução** — no MVP a devolução é só pelo Pix. No step 2, decidir entre **crédito com o pet shop** e **saldo na plataforma**, depois de ver as exigências legais (saldo guardado pode caracterizar conta de pagamento, `custos.md` §5.3; `docs/arch/roadmap.md` §8.14) | **Escolha do gateway (step 2)** |
| G70 | **Frases de marca do "Criar conta" são provisórias** (`marca-identidade.md` §6.9) | **Antes do oficial**, com o nome e o slogan (G16) |
| G71 | ⚠️ **Pix pago depois da expiração**: o horário já ficou livre e quem devolve é o pet shop (G65); a tela diz *"Se você já fez o Pix, fale com o {pet shop}."* Risco registrado, sem decisão | **Teste com o Studio** — observar, junto do **G68** |
| G72 | **Escolher a fonte de consulta de CNPJ** (`docs/arch/roadmap.md` §8.23) — gratuitas (limite, estabilidade) × pagas; se a consulta falhar, volta para a conferência manual, nunca trava o cadastro | **Início do step 2** |
| G73 | **Tela da fila de curadoria de bairros no back-office** — `BairroNaoReconhecido` só aparece no Django Admin. Falta decidir se entra no MVP ou se o Admin basta no teste | **Antes do piloto** — a decidir |
| G74 | **CEP de rua vizinha para cair num bairro do taxi dog** — risco que sobra, sem correção no sistema: o motorista descobre na hora da busca. Medir quantas buscas encontram endereço que não bate com o CEP | **Durante o teste do Studio** |
| G75 | **Apelido ou bairro curado depois pode colidir com outro nome da mesma cidade** — depois de normalizado, o casamento devolve o primeiro, em silêncio. Correção: validação no Admin da `Regiao`/`RegiaoApelido` que recusa o nome normalizado repetido na cidade | **Antes de a curadoria criar o primeiro bairro ou apelido** |
| G76 | **`seed_demo` com rede consulta o ViaCEP** — fora do pytest, o seed grava nomes fictícios na fila `BairroNaoReconhecido` da demonstração, soma de novo a cada execução, e as chamadas acontecem dentro da transação do seed. Decidir se passa um ViaCEP falso ou a região já resolvida | **A próxima tarefa que mexer no seed** |
| G77 | **A contagem da fila de bairros são duas operações** (`get_or_create` e `update(F)`): se o processo morrer entre elas, fica uma linha com `contagem = 0`. Um upsert numa instrução só resolveria | **Se aparecer linha com contagem 0, ou na tela do G73** |
| G78 | **Endereço já gravado não é reclassificado depois da curadoria** — o bairro criado a partir da fila só vale dali em diante; o do fornecedor só é resolvido de novo quando o CEP muda. Não há caminho para reprocessar (`docs/arch/modelagem-dados.md` §3.8.2) | **Quando a curadoria criar o primeiro bairro a partir da fila** |
| G81 | **Reverso da `regioes` 0004 só vale antes do uso** — apaga por nome, e a ida quebra se o bairro já existir. Está escrito na migration | **Se algum dia for preciso reverter a 0004** |
| G82 | **Domínio de e-mail próprio da marca** — até o oficial, o Resend sem domínio (`onboarding@resend.dev`) só entrega na conta da Thábata; no teste, aviso a terceiros é à mão, pelo WhatsApp, e senha esquecida pelo link do back-office. Depende do nome fechado: verificar o domínio no Resend e trocar `DEFAULT_FROM_EMAIL`, sem código | **Antes do oficial** |
| G83 | **Worker no teste: sempre grátis no MVP** — roda no computador da Thábata, apontado para o banco da demonstração, **sempre que o teste estiver aberto a testadores**. Sem ele, o Pix vencido prende o horário: a tela diz *"Reserva expirada"*, mas a grade e a busca só o oferecem depois da varredura | Ligar no início do teste · reavaliar **antes do oficial** |
| G84 | **Taxi dog cobrado de novo quando o tutor divide os pets em duas reservas** (`docs/arch/telas.md` §17.10, item b) — cada reserva tem o seu, sem desconto entre elas, mesmo na mesma viagem. Sem mudança no MVP | **Teste com o Pet Shop fixo** — observar se gera reclamação |
| G85 | **Sessão na nuvem, a conferir:** (1) se o proxy git limita o push à branch da sessão; (2) se um `ask` sem ninguém olhando espera ou recusa. Travas em `claude/orquestracao-e-modelos.md` §4.3; o que escapa é o G96 | **Antes de religar a fila na nuvem** |
| G87 | **Conferir se o portão libera a tool de merge do MCP no modo `auto`** (`claude/orquestracao-e-modelos.md` §4.3). O teste usou só a ferramenta `Bash`; se já foi conferido num merge real, a nota de lá sai | **Próxima execução do `scripts/rodar-fila.sh` com tarefa `auto`** |
| G95 | **CI: o repositório é público e o CI roda nos servidores do GitHub.** ⚠️ **Nunca ligar runner próprio com o repositório público.** Se voltar a privado e faltarem minutos, `sh scripts/runner-local.sh` reinstala o runner no WSL (variável `CI_RUNNER=self-hosted`, job `test-local`). Regras enquanto ele existir: **(a)** com o computador ou o WSL desligado, o CI não roda e nada vai ao ar; **(b)** código de qualquer branch do repositório roda na máquina, isolado no usuário `pethub-ci`; **(c)** não é à prova de branch maliciosa (um job pode forjar o verde do seguinte) — por isso **nenhum `secrets.*` no `test-local`** (`tests/test_ci.py` confere); **(d)** desligar é `sh scripts/runner-local.sh remover`: apagar a `CI_RUNNER` não basta. **Exposto enquanto público:** o plano de negócio (`CLAUDE.md`, `custos.md`), a marca antes do depósito no INPI (G16) e o e-mail dos commits; o histórico foi varrido e não tem segredo | **Antes do oficial** — decidir se volta a privado |
| G96 | **O que a trava dos git hooks não pega** — o `deny` do `.claude/settings.json` é por ferramenta e padrão de comando: escapam script que escreva `.git/config` ou `.githooks/`, `sh -c`, variáveis `GIT_CONFIG_*` e a chave em maiúsculas. Lombada contra engano, não muro (`claude/orquestracao-e-modelos.md` §4.3, G50). **A decidir:** um hook que rode `git config --get core.hooksPath` depois de cada comando | **Junto do G135** |
| G100 | **Tela da busca com taxi dog** — (a) o aviso fora do bairro sai todo em `text-warning`; o mock pede `text-text-main`, com só *"Taxi dog fora do seu bairro."* em destaque; (b) as linhas saem sem o ícone e em `text-sm` (mock: `text-base`); (c) *"Oferece taxi dog"* quebra em duas linhas; (d) o filtro não leva o `?endereco=` da URL (nenhum link da interface a gera) | **Antes do piloto** |
| G101 | **Testes que faltam na busca com taxi dog:** filtro que só existe por causa do taxi dog (cidade só com Pet Shop); tutor sem endereço na cidade buscada; Pet Móvel com linha de área antiga | **A próxima tarefa que mexer na busca** |
| G102 | **Taxi dog só por bairro** — (a) o Admin só declara um bairro por vez (§4.14); (b) linha antiga na cidade, em banco já preenchido, sai da busca sem aviso e impede salvar o fornecedor até ser apagada; (c) Pet Móvel com `TAXI_DOG` num bairro pode dar 500 no Admin (o `clean()` do G46 deve ter coberto: conferir) | (a) **a decidir** · (b) **conferir em produção antes do piloto** · (c) **antes do piloto** |
| G104 | **Janela de busca e previsão de retorno do taxi dog não aparecem ao tutor** (`docs/arch/modelagem-dados.md` §3.5.4.3, `docs/produto.md` *"Taxi dog"*). A conta depende do deslocamento médio (G12) e da montagem das viagens | **Antes do piloto** — **a decidir** em que tarefa entra |
| G105 | **Taxi dog, corrida da área:** (c) `criar_reserva` lê a área antes do primeiro INSERT, sem lock — certo (o vendido é cumprido), mas a tela *"deixar de oferecer, com aviso de quantas continuam"* (`docs/arch/telas.md` §17.11.19 item 28) conta errado sob corrida: recontar depois do COMMIT, ou `FOR UPDATE` no `Fornecedor` dos dois lados (`docs/arch/concorrencia-agenda.md` §10.9). Regras em vigor: (a) o `OPERADOR` motorista não vê `taxi_dog_valor_centavos` (§16.2); (b) *"taxi dog ⇒ endereço"* não é CHECK, porque a anonimização deixa o endereço em NULL (§16.4); (d) a remarcação usa a antecedência com deslocamento | (c) **a próxima tarefa que mexer na tela do item 28** |
| G106 | **Endereço preenchido pelo CEP na unidade?** No tutor já vale, pelo serviço genérico de `regioes` com teto por tutor e **teto global** (`nucleo/parametros.py`; passar do teto não bloqueia, segue como ViaCEP fora do ar). **(1) Em aberto:** o endereço da unidade (`Fornecedor.endereco_*`) ganha o mesmo preenchimento? O mock sugere (`docs/mocks/cadastro-fornecedor.html`, passo 3). A coordenada continua digitada, sem geocodificador | (1) **a decidir** |
| G107 | **Action `abrir-pr`** (`claude/orquestracao-e-modelos.md` §10.7) — (b) roda só no `ubuntu-latest`, **nunca** no runner da máquina (o token escreve em PR): privado e sem minutos, ela não roda; (c) cada tarefa da nuvem roda o CI duas vezes, a do disparo e a do push do arquivamento; (d) se a sessão não achar o PR em 3 min, arquivar à mão com `fila.py --arquivar T-0xx '#N'` | (b), (c) **se o repositório voltar a privado** (G95) |
| G108 | **Limpar as linhas antigas de `ConsultaViaCep`** — a tabela do teto ganha uma linha por consulta e nunca apaga; o teto só lê a última hora. Tarefa de worker que apague o que passou de alguns dias. A exclusão de conta não apaga as linhas: ficam no perfil anonimizado até essa limpeza | **Antes do oficial** |
| G109 | **Bairro em uso nunca é desativado; o que isso deixa em aberto** — (a) **corrida com quem grava:** endereço ou área gravados ao mesmo tempo que a desativação entram num bairro inativo (conserta-se reativando). Lock na região não fecha: as FKs são `DEFERRABLE INITIALLY DEFERRED`; quem fecha é o caminho que grava (FOR SHARE e conferir `ativa`); (b) **cidade em uso** também deve ser recusada? Hoje é livre e tira tudo dela da busca — **a decidir**; (c) a corrida do (a) no Admin vira 500, e trocar `CIDADE` por `BAIRRO` no mesmo POST que desmarca `ativa` não confere o uso | (a) **se aparecer**, ou com o G73 · (b) **antes do piloto** |
| G110 | **"O pet não está em dois lugares"** — (a) **a grade e a prévia não sabem do pet ocupado:** o tutor só descobre no `POST` (§4.18); (b) **taxi dog:** o intervalo conferido é o do atendimento, sem a busca e a volta (§4.22); (c) **exclusion constraint por pet**, descartada por ora por ser migration em tabela da agenda (`docs/arch/concorrencia-agenda.md` §10.9); (d) ✅ só é "segundo toque" o mesmo pedido inteiro (`agendamentos.checkout.e_o_mesmo_pedido`) | (a), (b) **antes do piloto** — **a decidir** em que tarefa · (c) **se aparecer pet em dois lugares** |
| G111 | **Portas do Admin e corridas raras** — (a) **trocar a van de fornecedor no Admin passa por fora do D3** (`VanForm` com `__all__`): sem lock nem teto, o agendamento aponta para a van de outro — `fornecedor` só leitura na van existente (`docs/arch/concorrencia-agenda.md` §10.8 D3); (c) **salvar o fornecedor no Admin pode desfazer uma pausa simultânea** — `save(update_fields=...)` sem `status`; (d) **editar endereço do tutor sobrescreve o padrão:** `salvar_endereco` trava o tutor mas salva a instância lida antes — duas abas deixam o tutor sem padrão, ou dão 500; (e) **o celular do tutor no Admin não passa por `normalizar_celular`**, e o login nunca acha a conta; (f) a coordenada do tutor saiu do form; falta decidir o **CHECK de nulo no banco** (`docs/arch/seguranca-lgpd.md` §16.3); (g) **a faixa de CEP de bairro dentro da faixa da cidade nunca decide** (`resolver_regiao_por_cep` pega o primeiro por `cep_inicio`) — a mais estreita primeiro, ou validar no inline. *(b) e (h) ✅* | (e), (f) **antes do piloto** · (a), (c), (d) **antes do oficial** · (g) **antes da primeira faixa de bairro cadastrada** (G73) |
| G112 | **Checkout, Pix e painel da equipe** — (a) **a regra *"preço gravado = preço visto"* mora na view:** outro chamador de `criar_reserva` fica sem ela (§4.1) — parâmetro `valor_esperado` que levanta `PrecoMudou` na própria transação; (b) ***"Taxi dog R$ 0,00"* no diálogo *"Recebeu este Pix?"***: o incluso deveria aparecer *"Incluso"* (`templates/painel/_dialogos_pix.html`); (c) **o *"Hoje"* do painel da equipe conta o cancelamento por falta de pagamento como *"pelo cliente"*** (a confiabilidade já não conta) — separar ou não | (a) **a próxima porta que cria reserva** · (b) **antes do piloto** · (c) **a decidir** |
| G113 | **O `fila.py --proxima` não avisa dependência aberta sem branch** (`em andamento` ou `parado`) — usar o `situacao_da_dependencia` também no `--proxima` e no `--tarefa` | **A próxima sessão que mexer em `scripts/fila.py`** |
| G114 | **E-mail trocado em Minha conta vale sem confirmação** — pede a senha atual e vale na hora. **Falta:** link de confirmação ao e-mail novo (o antigo segue valendo até lá; pede campo para o pendente) e aviso ao antigo. O mesmo para o celular antes do WhatsApp real (`docs/arch/seguranca-lgpd.md` §16.6) | **Antes do oficial** — com o domínio de e-mail próprio |
| G115 | **Telas com dado pessoal ficam no cache do navegador** — `never_cache` está em Minha conta, endereços, *"Editar pet"*, equipe e back-office. **Falta:** Meus agendamentos e o detalhe, carrinho e confirmar, *"Reserva criada"* e as telas do painel do pet shop — um middleware que marque `no-store` em toda resposta de usuário logado, com teste (`docs/arch/seguranca-lgpd.md` §16.3) | **Antes do oficial** |
| G116 | **A `DJANGO_SECRET_KEY` do `.env` local apareceu numa sessão** — gerar outra no `.env` local e **conferir que a do Render (produção e `pethub-demo`) é diferente dela**; se for a mesma, trocar lá (`docs/arch/hospedagem.md` §13.7). ⚠️ Nunca dar `source`/`.` no `.env`: o `settings.py` já o lê | **Antes do piloto** |
| G117 | **Carrinho com taxi dog ou endereço que deixa de valer** — (a) **no Pet Móvel, o endereço que sai da área troca para o padrão sem aviso** (§4.23): o mesmo aviso, com o texto da van; (b) **corrida dentro do POST, depois do `montar`:** com *"Não oferece"* ou endereço apagado nessa janela, a reserva nasce com taxi dog no valor visto, e ninguém avisa o pet shop; (c) **outra aba:** o endereço não entra na `conferencia`, e a reserva pode nascer no endereço novo, que aquela aba não mostrava — o formulário do confirmar deve levar o endereço visto, como já leva o preço | (a), (c) **antes do piloto** · (b) **só se aparecer no uso** |
| G119 | **Fila do dia** *((b) a (d), (f) e (g) ✅)* — (a) **o peso aferido não chega ao perfil:** aplicar em `Pet.peso_kg` e avisar o tutor andam juntos, porque o aviso impede o preço de mudar sem explicação (`catalogo-servicos.md` §4.5); (e) **o histórico do pet com "O que foi feito"** (`catalogo-servicos.md` §6.3): a coluna existe, a tela não; ela lê por `Agendamento.objects.para(membro)` — o registro técnico de uma empresa não aparece para outra (§16.1) | (a) **a decidir** em que tarefa · (e) antes do *"repetir a última tosa"* (§6.5) |
| G120 | **O que falta nos blocos *"Mensagens simuladas"* e *"Saúde"* do painel da equipe** (`docs/arch/telas.md` §17.11.18) — (a) **o texto exato da mensagem ao abrir a linha** (`painel-equipe.html` P6): os textos do `notificacoes.md` §10 não estão no código; recomendação: fazer junto do envio real; (b) **o link *"Abrir no Sentry"*** (P1): pede variável nova no `settings.py`; hoje o bloco leva às falhas no Admin; (c) **o que o *"sem registro"* não vê:** o *"sua vez"*, o atraso da fila, a consulta de atraso, o pedido de remarcação e o endereço novo só se conferem com o estado daquela hora | (a) **antes do WhatsApp real (G2)** · (b) **quando a Thábata decidir** · (c) **se o piloto mostrar falta** |
| G121 | **Motor, Pix e worker** — (a) **o prazo do Pix é congelado, o texto não:** a *"Reserva expirada"* e o painel da equipe usam o `PIX_PRAZO_MINUTOS` de hoje, e a lista lê o `pix_expira_em` (§4.17, §4.20) — derivar de `pix_expira_em − criado_em` ou tirar o número; a tela diz *"o horário ficou livre"* antes da varredura (G83); (b) **parâmetro sem piso:** com `PIX_PRAZO_MINUTOS` em 0, todo checkout dá 500 (§4.12); (c) **a régua tem a própria lista do que *"ainda vale"*** em vez de derivar de `STATUS_ATIVOS`; (d) **M3 e M4 no mesmo minuto** (atendimento entre 7h30 e 11h, sem confirmação): falta a regra de colisão no `notificacoes.md`; (e) **a M4 deslizada diz *"Faltam 4h"*** para atendimento às 8h (§4.18); (f) **`NAO_RESPONDEU` não é gravado no MVP** — o tutor não tem como responder; o selo fica *"Não confirmado"*; (g) **o CHECK `reserva_pix_expira_depois_da_criacao` não tem teste de rejeição**; (h) **o Admin do django-q2 executa código:** `Schedule` editável e `resubmit` — deixar só leitura; o worker do teste nunca roda com `DEBUG` nem com a chave do G116 | (h) **antes de o worker rodar no teste** (G83) · (a), (c), (g) **a próxima tarefa que mexer no Pix ou no motor** · (b) **quando um parâmetro ganhar edição fora do código** · (d) **a decidir** · (e), (f) **com o G2** |
| G122 | **Agenda e portas do Admin** — (e) **fechar não tem volta na tela:** no móvel, a parada nova no mesmo lugar bate no `parada_movel_unica`; no Pet Shop, o `Bloqueio` só se desfaz no Admin; (f) **o Admin do agendamento mostra editáveis** `chegada_real`, `inicio_real`, `fim_real`, `peso_aferido_kg` e `registro_tecnico`, e a edição some com *"salvo"* — entram no `CAMPOS_DO_AGENDAMENTO`; (g) **o Admin do roteiro salva por `salvar_padrao`**, sem o D3 e sem levar a mudança às paradas geradas (a tela usa `salvar_linha_do_roteiro`, §4.1.1); (i) **reabrir pelo Admin a parada fechada pelo roteiro** não limpa o `fechada_pelo_roteiro` (conferir com teste vermelho); (j) **regras copiadas entre módulos:** o critério do gerador em `_gerar_o_que_falta`; *"que cidades o móvel atende"* em três lugares; `_travar` e `_plural`; o teto do peso em `fila_do_dia` e `pets/forms`; `VAGAS_MAX` só na view; o slug `"banho"` literal (§4.1, §4.12). Regras em vigor: (b) a parada que saiu do roteiro com cliente fica com a marca `so_quem_ja_esta`: segue de pé para quem já está nela e não vende mais; (c) o deadlock vira a mensagem do §10.6. *(a), (d), (h) e (k) ✅* | (e) **a decidir** — regra de tela · (f), (g), (i) **antes do oficial** · (j) **a próxima tarefa que mexer no módulo** |
| G123 | **Aviso de atraso quando ninguém tocou nos botões** — o deslize anda pelo relógio: sem toque em *"Chegou"*/*"Pronto"*, os seguintes recebem *"atrasamos"* mesmo com a van em dia. Fica assim no MVP (mensagem simulada). Opções: não avisar quando a causa é só o relógio, ou avisar também o cliente atual com previsto = agora + margem | **Antes do envio real de WhatsApp (G2)** — olhar os `DESLIZE_FILA` do piloto |
| G125 | **Remarcação** — (c) **deadlock possível** entre `remanejar_em_lote` e a remarcação: vira a mensagem do §10.6, sem perda; (d) **`IDOSO` não é recomposto** quando a remarcação muda o dia: o snapshot é o que foi comprado (§3.7.6); (e) faltam **corridas de teste** no móvel (vaga e van), remarcação × `criar_reserva` no mesmo recurso e × *"Chegou"*. Regras em vigor: (a) o tutor recebe `REMARCADO` e a régua M2–M4 recomeça; (b) pet numa viagem do taxi dog não se remarca: o pet shop o tira da viagem antes | (c), (d) **registrado** · (e) **antes do piloto, com o G137 (b)** |
| G126 | **O *"sua vez"* do Pet Móvel** chama o seguinte imediato da fila da van, sem olhar o horário (`deslize_da_fila.chamado_pela_conclusao`, regra única do motor e da folha *"Concluir e chamar o {próximo}"*). **Não decidido:** (a) ninguém chama **o primeiro do dia**; (b) **buraco no roteiro:** a chamada sai horas antes do combinado, dizendo que a van *"está no local"*; (c) **o seguinte que muda depois da conclusão** é chamado com o momento da conclusão antiga (travar pela conclusão, não pelo pet); (d) *"sua vez"* e *"a fila atrasou"* **no mesmo minuto** para o mesmo tutor; (e) **dois pets do mesmo tutor em sequência:** *"Serviço concluído"* de um e *"sua vez"* do outro | **Antes do WhatsApp real (G2)** — decidir os cinco com as linhas `CHAMADA_FILA` do piloto |
| G127 | **Motor de notificações** — (b) **o evento que estoura sempre** é relido a cada minuto por um dia (~1.440 `Failure`; o *"Saúde"* já junta por tarefa, o Sentry não); (c) **a falha fora do cálculo** derruba a passada inteira; (d) **o motivo `JANELA_DE_SILENCIO` sem deslize:** um *Pix confirmado* tocado depois da hora do atendimento sai com ele; (e) **a M1 não olha se o Pix já foi confirmado** (também G156 (a)) | (b), (c), (d), (e) **antes do WhatsApp real (G2)** |
| G128 | **Permuta de motorista ou veículo entre duas viagens sobrepostas** — as travas `motorista_sem_sobreposicao` e `veiculo_sem_sobreposicao` são NOT DEFERRABLE por decisão: a primeira troca colide antes da segunda, e o dono usa um terceiro livre ou desfaz uma viagem. Para permitir: `DEFERRABLE INITIALLY IMMEDIATE` (migration) e uma porta que faça as duas mudanças juntas (`docs/arch/concorrencia-agenda.md` §10.2) | Quando um dono pedir no piloto |
| G129 | **Pedido de remarcação** — (a) **desfazer A→B→A no roteiro** pode colidir com a parada que ficou só para quem já está (a tela mostra o erro, sem perda); (b) **profissional com regra própria** fica fora do *"Só por um período"*; (c) **a régua segue mandando os lembretes do horário antigo** com pedido aberto: certo pela regra, pode confundir; (d) **a N13 grava `enviada_em` futura:** o envio real precisa de um estado *"agendada"*; (e) ***"Ver outros horários"* é uma lista na página do pedido**, não a tela de horário — a revisar com o designer; (f) **Admin da `PedidoRemarcacao`** não existe; (g) **o buraco do período fecha só pela rede diária** quando o cliente sai por outro caminho; (h) **o pedido que não nasceu** (falha depois do commit) só vai ao log, sem nova tentativa; (i) `fechar_pedacos_livres` da loja deixa o buraco aberto para os outros profissionais | (a), (b), (c), (e), (f) **registrado** · (d) **com o G2** · (g), (h) **antes do oficial** · (i) **a próxima tarefa que mexer no *"Fechar horário"*** |
| G130 | **Van escolhida na vaga** — (a) **alargar a duração da vaga não reconfere as escolhas:** duas paradas podem ficar com a mesma van (a reserva cai na próxima livre); (b) **editar a van da linha do roteiro** passa por cima da escolha feita num dia só; (c) **o Admin não edita a escolha**; (d) **a trava da escolha não segura a `Van`:** vira *"Previsto · Foi"*, nunca agenda errada; (e) **a remarcação trava cada candidata sem savepoint**, alargando a janela de deadlock do G125 (c); (f) **o Admin da parada pode cair num beco:** só a tela do dono mexe na escolha | **Durante o piloto**, junto do G59 |
| G131 | **Tela do motorista** — (b) **"Ligar para o tutor" é só o `tel:`**; a tentativa de contato que vale como prova é gravada pelo cartão da busca do dono; (c) **o *"desça"* sai por pet**, não por reserva: juntar no template; (d) **o *"chega em cerca de 10 minutos"*** é fixo no texto; `a_caminho_em` → `chegada_real` mede o real; (e) **o pet `AGUARDANDO_PAGAMENTO` aparece na rota** se o dono o pôs na viagem | (c) **com o G2** · (d) **com dado do piloto** · (b), (e) **registrado** |
| G132 | **Busca não realizada** — (d) **a segunda busca na mesma ida** não ganha outra `BuscaNaoRealizada` (UNIQUE por ida): a prova da segunda vez fica só nos eventos; (e) **o texto final do `BUSCA_NAO_FEITA`** (faixas 1 e 2, variante `_INCLUSO`); (f) **o *"desça"* `SIMULADA` conta como enviado**, e o prazo do tutor conta da marca; `pode_declarar_nao_comparecimento` faz uma consulta por pet com taxi dog na agenda do dia; (g) **o dinheiro do encerramento** (`dados.desfecho = BUSCA_NAO_REALIZADA_REMARCOU_COM_TAXI_DOG`) no split. *(a) → G154 · (b) → G154 · (c) → G152* | (d) **com dado do piloto** · (e) **G2** · (f) **se pesar** · (g) **step 2** (G62, G63) |
| G133 | **Divisão dos custos** — (a) **`Van` não guarda quando foi desativada:** em *"Todas as vans ativas"*, a van desativada que não faturou sai da divisão de um mês passado, e o resultado muda sem aviso — `Van.desativada_em`, lido em `vans_do_mes`; (b) **van cadastrada no meio do mês entra com a parte cheia** no *"Igual"* — decisão de dinheiro; (c) **editar um avulso cuja van foi desativada** perde a van. Nenhuma é recomendação fechada | (a), (c): antes do dono desativar uma van com custo dividido · (b): no teste com o Studio — observar |
| G135 | **Endurecimento da fila rodando no computador da Thábata** — (1) **PAT fine-grained só para as sessões**, sem permissão de issues; (2) **a `main` só com commit de PR mergeado**, conferido pelo `rodar-fila.sh` antes de rodar; (3) o `rodar-fila` em `git worktree` separado; (4) o `origin` dos testes que fazem push sempre local; (6) prazo de retenção e máscara para o stream da sessão (`.git/rodar-fila/*.jsonl`); (7) `Bash(pytest *)` é execução livre de código: fecha só com sandbox ou tirando do `allow`; (9) o portão e o pre-commit rodam o que está na árvore, e `git commit --no-verify` não está no `deny`. Mexe em `.claude/` (lista de parada) | **Se a fila voltar a rodar no computador** — e o (2) **antes do oficial**, com o G50 |
| G136 | **Fechar o dia** — (a) **fechar por van ou por profissional, e vários dias de uma vez:** hoje fecha a unidade, um dia ou um período dele; (b) **a reserva com um pet que já chegou, foi atendido ou não compareceu fica inteira fora:** o dono resolve com o cliente (`cancelamentos.md` §5.3); (c) **o envio real do `FECHOU_O_DIA`** e o link de verdade; (e) **comprovante e devolução pela plataforma**. *(d) ✅ as telas do fechamento (T-093); (f) ✅* | (a), (b) **com dado do piloto** · (c) **G2** · (e) **step 2** |
| G137 | **Concorrência do fechar o dia** — (a) **remanejo em lote × fechar o dia no Pet Shop podem se travar:** vira a mensagem do §10.6; (b) **sem teste concorrente de verdade** para fechar × `criar_reserva`, fechar × *"Cheguei"*/*"Ligar"* e remarcar × *"Devolvi o Pix"*; (c) ✅ a parada *"só para quem já está"* não confere a cobertura; voltar a vender confere; (d) **a reserva nova que leva o Pix passa só por parte dos portões da criação:** pet shop pausado e `declara_taxi_dog` não são conferidos — **decisão:** é criação ou remarcação?; (e) **o pet com horário combinado antes do período e previsto dentro dele** não aparece como atingido nem em *"ficam"*; (f) **a parada que não saiu da viagem** depois do commit vai só ao log, sem nova tentativa (§4.23) | (a) **com o G125 (c)** · (b) **antes do piloto** · (d) **a decidir** · (e), (f) **com dado do piloto** |
| G138 | **O dinheiro do fechar o dia** — (a) **a prévia do prazo é do GET** e o `remarcar_ate` nasce no toque: o tutor só ganha minutos (§4.18); (b) **o Pix herdado não tem lugar no ledger do step 2:** a soma zero por reserva quebra nas duas — o desenho precisa de um movimento de transferência entre reservas (`docs/arch/financeiro.md` §14.2); (c) **Pix feito e não confirmado na hora do fechamento:** a mensagem `FECHOU_O_DIA_SEM_PIX` afirma que não tinha sido feito, e o dono não tem cartão de devolução; (d) **a reserva nova nasce com `pix_expira_em`** mesmo `AGENDADO` (inofensivo) | (a) **com o G2** · (b) **step 2**, antes da primeira captura · (c) texto **com o G2**, regra **com dado do piloto** · (d) **com dado do piloto** |
| G139 | **Isolamento do fechar o dia e exclusão de conta** — (a) **`atingidos`, `confiabilidade` e `relatorio` recebem o `fornecedor`, não o `membro`:** o escopo depende de a view passar por `unidade_do_dono` (§16.1); (b) **nenhum teste com `Membro` preso a uma unidade** passa pelo `.para` de `FechamentoAgenda`/`ReservaFechada`; Regra em vigor: (c) Pix a devolver impede a exclusão da conta (`docs/arch/seguranca-lgpd.md` §16.4.1 item 3); (d) **o Pix feito e ainda não confirmado não impede**: o dono fica sem contato — uma saída é avisar na tela *"Excluir conta"* | (a) **na primeira view nova que chamar esses serviços** · (b) **quando o OPERADOR ganhar tela de fechamento** · (d) **antes do oficial** — decisão da Thábata |
| G140 | **O `FECHOU_O_DIA` atrasado vira `PASSOU_DO_MOMENTO`** — com o worker parado mais de 30 min, a mensagem do fechamento é descartada, e o cliente cancelado não fica sabendo. Recomendação: sair sempre, mesmo atrasada, como o *"Fornecedor cancelou"* — **a decidir** | **Antes do piloto** |
| G141 | **Testes que faltam na confiabilidade** — as bordas da janela (primeiro e último minuto de 30/90 dias) e o CHECK do `motivo_texto` com motivo que não é `OUTRO` | **Na próxima tarefa que mexer na confiabilidade** |
| G144 | **Função não exclusiva (atende e dirige)** — (a) **fechar a agenda de uma pessoa de forma recorrente:** a tela fecha um dia; o recorrente segue no Admin (`docs/arch/concorrencia-agenda.md` §10.8 D2, `docs/arch/roadmap.md` §8.12); (b) **reabrir** a agenda fechada de uma pessoa só pelo Admin (G122 (e)); (d) **o trajeto do fim da janela até a loja não é visto** (§4.22): o dono fecha a agenda com folga; (g) **a permuta banho × viagem entre duas pessoas** não tem passo único (parente do G128); (h) **o banho que desliza para dentro da viagem** não gera alerta (§4.17, §4.19); (j) **o deadlock possível do *"Fechar"* de uma pessoa com o fechar o dia** vira a mensagem do §10.6. *(c), (e), (f), (i) ✅* | (a), (b), (d), (g), (h) **com dado do piloto** · (j) **registrado** |
| G145 | **Bairro sem centroide** — (a) **15 dos 188 bairros curados** estão sem centroide (lista em `regioes/migrations/0007_centroide_dos_bairros.py`): a busca sai sem km e sem *"Distância"*. Preencher pelo Admin de `Regiao` e anotar a fonte; (b) **todo bairro novo nasce sem centroide:** falta o passo na curadoria; (c) conferir na revisão anual; (d) **"Distância" fica disponível mesmo sem Pet Shop com coordenada**: some quando todo Pet Shop aprovado tiver uma | (a), (d) **antes do piloto** · (b) **com o G73** · (c) **anual, com o G20** |
| G146 | **Trilha permanente do link de senha gerado pela equipe** — hoje fica só no log (`WARNING` com ator e uuid, sem o token). Seria uma ação `GERAR_LINK_SENHA` na `AcaoAdministrativa` com o cliente como alvo — migration no CHECK `acao_administrativa_um_alvo` (`docs/arch/seguranca-lgpd.md` §16.6) | **Antes do oficial** *(gatilho proposto, não fechado)* |
| G147 | **Consulta de atraso, exclusão de conta e falecimento** — (a) **o *"Remarcar"* da consulta de atraso não a reconfere sob a trava:** dois toques no mesmo instante passam os dois, sem gastar o limite do tutor; o mesmo na corrida com a pergunta do dono; (b) **os textos da tela *"Excluir conta"*** com atendimento de hoje, Pix a devolver, dia fechado sem escolha e contestação em análise são provisórios; não há mock; (c) **o *"Chegou"* e o *"Com o pet"* não travam o `Pet`:** a exclusão simultânea da conta não vê a chegada; (e) **a remarcação de só alguns pets** encerraria a consulta dos outros (hoje toda remarcação move todos); (f) **o pet buscado e cancelado depois impede a exclusão** até o *"Entregue"* ou a meia-noite; (g) **a parada com história que não sai da viagem vai só ao log** (§4.23): o motorista pode ir buscar um pet cancelado; junto, o `tirar_das_viagens` lê a viagem vazia fora da trava, e a viagem só com pet `EXPIRADO` não é desfeita; (i) **sem teste de concorrência da faixa** (a varredura × `remarcar` e × o toque do dono); (j) **a confiabilidade passa de 100%** até o horário combinado: a recusa entra pelo `criado_em`, e a base pelo `inicio`; (k) **a consulta do pet esquecido em `AGENDADO` não tem corte de dia**; (l) **o falecimento cancela o outro pet já *"Chegou"* ou *"Com o pet"***: fica no pet shop sem volta. *(d), (h) ✅* | (g) **antes do piloto** · (b) **designer, antes do piloto** · (k) **antes do piloto** · (j) **na tela da confiabilidade** · (l) **a decidir** · (a), (c), (e), (f), (i) **com dado do piloto** |
| G148 | **Aceite versionado** — (a) **o sumário lateral do desktop não marca a seção atual ao rolar** (`termos-e-privacidade.html` L5); (c) **nenhum teste percorre as rotas** para provar que toda view nova de reserva ou de tela do dono tem a trava (`aceite_do_tutor`/`aceite_do_dono`); (e) **trocar a marca, a razão social, o CNPJ ou os contatos** exige versão nova dos três documentos. Regra em vigor: (b) o texto fora do registro barra o deploy (`contas.E001`, `contas.E002`), e o site continua no ar. *(d) sem ação* | (a) **com o designer** · (c) **próxima tarefa que criar tela de reserva ou do dono** · (e) **antes do oficial** (G60) |
| G149 | **Agenda, taxi dog e dinheiro** — (a) **a viagem sem nenhum grupo vivo nunca fica *"Feita"*** e vira *"Agora"* do carro pelo resto do dia; nasce da busca não realizada; (b) **a consulta de 1h30 sai para o pet que está numa viagem do taxi dog, e o tutor não tem a recusa:** ou a consulta não sai, ou a recusa passa a valer; (c) **o falecimento isento contorna a escada e a busca não realizada:** o *"Trazer de volta"* mantém a isenção — exige que o pet não volte, ou respeita a retenção já devida?; (d) **a retenção é receita?** A Receita e as Vendas contam só o `CONCLUIDO`: os 25%, os 50% e o taxi dog retido nunca entram no Resultado; (e) **o CNPJ novo aprovado mantém a chave Pix do tipo CNPJ antigo:** exigir conferir a chave?; (f) **escritas do tutor que correm com a exclusão regravam o que ela apagou** (`remarcar_com_o_pix`, avaliar, contestar, endereço, *"trocar"*) — um helper que trava o `PerfilCliente` (depois dos pets, §10.9) e recusa a conta inativa; no `remarcar_com_o_pix`, também a conferência do `criar_reserva` (G137 (d)); (g) **a remarcação põe a van antiga na frente das escolhidas:** o certo é a ordem do `docs/arch/modelagem-dados.md` §3.5.5.10; (h) **a parada *"só para quem já está"* conta no teto as vagas de quem saiu:** bloqueio falso; (i) **ordens de trava que podem dar deadlock:** o deslize grava a `MensagemEnviada` depois de travar os agendamentos; a remarcação trava a parada com `select_related("regiao")` sem `of=("self",)`; conferir `devolucao_pix.registrar` × `remarcar_com_o_pix`; (j) **o prazo e o texto das devoluções leem o parâmetro de hoje**, e o *"em até 24 horas"* está fixo em cancelar, pedido, consulta de atraso e cartão da busca — congelar no evento, como `FechamentoAgenda.devolucao_horas` (§4.17, §4.18); (k) **a confiabilidade não conta a recusa por atraso que vira remarcação** | (a) **antes do piloto**, com o G147 (g) · (b), (c), (d), (e) **a decidir, antes do piloto** (dinheiro: lista de parada) · (f) **antes do oficial** · (g), (h) **a próxima tarefa que mexer na remarcação do móvel** · (i) **com dado do piloto** · (j) **a próxima tarefa que mexer no cartão *"Devolver pelo Pix"*** · (k) **na tela da confiabilidade**, com o G141 |
| G150 | **Motor de notificações, com o envio real** — (a) **o `DESLIZE_FILA` e a `CHAMADA_FILA` não são por horário combinado:** quem remarca para outro dia não recebe *"a fila atrasou"* nem o *"sua vez"* no dia novo; (b) **o motor não olha a conta excluída:** grava `FALTA_PAGAMENTO`, `CONCLUIDO` deslizado e `NAO_COMPARECEU` para o anonimizado — `SUPRIMIDA` com motivo novo (migration e decisão); (c) **a N13 é gravada na hora da mudança e nunca reavaliada:** sai às 7h para a reserva cancelada à noite, e com *"estorno integral"* a quem não pagou; (d) **o `FALTA_PAGAMENTO` também vira `PASSOU_DO_MOMENTO`** com o worker parado | (a), (b), (c) **antes do envio real (G2)** · (d) **com o G140** |
| G151 | **Código e testes** — (a) **a rede de quem sai da agenda está copiada em seis lugares** com coberturas diferentes (`fechar_esvaziadas`, `fechar_buracos_do_periodo`, `tirar_das_viagens`, em cancelamento, remarcação do tutor, falecimento, pedido, expiração e horizonte); o *"Recebi o Pix"* cancelado, o não comparecimento e o *"Remarcar com taxi dog"* não a chamam, e o `fechar_buracos_do_periodo` varre a plataforma inteira a cada *"Concluir"* — extrair um `depois_de_sair_da_agenda(...)` (§4.1, §4.23), com as cópias literais de `STATUS_ATIVOS` e das constantes `AJUSTES_DE_TRAJETO`, `DIAS_NA_FAIXA` e `QUANTAS_SUGESTOES`; (b) **a parada ou o pedaço que falha dentro de `fechar_esvaziadas` e `fechar_buracos_do_periodo`** só vai ao log, e o bloco *"Saúde"* não o conta: devolver a falha ao extrair a rede de (a); (c) **URL editada à mão dá 500 no painel** (`?dia=9999-12-31`, `?mes=9999-12`); (e) **a regra *"o CEP da loja cai numa região do piloto"*** deve ir para o serviço do cadastro; (f) **o `garantir_agendamentos` deve remover o `Schedule` que saiu da lista**; (g) **testes:** rejeição das constraints `pedido_remarcacao_*` e `busca_nao_realizada_*`; fechar o dia em duas conexões contra *"Recebi o Pix"*, expiração e cancelamento; a borda do prazo de resposta da busca; o falecimento contra a remarcação do tutor e a do pedido. *(d) ✅* | (a), (b), (c), (e), (f), (g) **a próxima tarefa que mexer em cada um** |
| G152 | **"Ninguém em casa" na entrega** — (a) **o tutor não recebe mensagem no toque nem quando o pet volta para a loja** (`notificacoes.md` §5.12 diz *"notificado em cada passo"*); o evento já guarda o que o motor precisa ler; (b) **o aviso ao pet shop só aparece na montagem de hoje** e some à meia-noite; (c) **uma nova tentativa só** está no código, não em parâmetro (§4.12) — decisão da Thábata; (d) **a nova tentativa herda a janela da viagem:** a próxima viagem do carro não recebe alerta; (f) **o despacho do motor manda ao `_chamada_do_taxi` todo `PASSO_TAXI_DOG` que não é da busca:** ao fazer o (a), trocar o `else` por `passo == A_CAMINHO`; (g) **a vez da chamada é uma contagem sem trava entre viagens.** Regra em vigor: (e) o pet que voltou para a loja entra em outra volta do dia; a mesma volta não recebe uma terceira tentativa | (a), (f) **com o G2** · (c) **a decidir** · (d) **junto do G144 (d)** · (b), (g) **com dado do piloto** |
| G153 | **Pedido de remarcação, contestação e cartão** — (a) **falta o teste com duas conexões do *"Cancelar com estorno integral"* do pedido** contra o *"Chegou"* e o *"Começar banho"* (§10.7); (b) **a sugestão gravada no pedido continua na lista depois da recusa:** o §10.6 pede *"a grade recarrega, sem o horário"* — decisão; (c) **o *"(p%)"* da contestação com o taxi dog pode não bater com o total por 1 centavo** (o retido arredonda cada parte para baixo; a diferença fica com o tutor); (d) **a página do tutor não aplica o teto do V8** (`_completar`): com outra linha do mesmo Pix já devolvida a mais, mostra a conta cheia (§4.18); (e) **o texto da linha parcial do cartão engana:** *"o Pix de R$ 80,00 volta inteiro"* quando o Pix foi de R$ 180,00 (§4.20) | (a) **com o G137 (b)** · (b) **a decidir** · (c), (d), (e) **a próxima tarefa que mexer no cartão *"Devolver pelo Pix"***, com o G149 (j) |
| G154 | **"Problema nosso" e "Remarcar sem taxi dog"** — (b) **sem teste:** a reserva nova do *"Fechar o dia"* copiando `taxi_dog_encerrado_em`, a agenda do dia, `reservas_marcadas_fora(so_taxi_dog=True)`, o `CONCLUIDO` comum e os templates que leem `taxi_dog_vale`; (c) **sem teste com duas conexões:** *"Remarcar sem taxi dog"* × *"Cheguei"*/*"Com o pet"* em outra ida (G137 (b)); (d) **"Remarcar sem taxi dog" some da página** sem dizer por quê quando o horário combinado já passou ou as 2 tardias acabaram; (e) **o `pago` do `PROBLEMA_NOSSO`** vem do primeiro pet (o Pix é por reserva). Regra em vigor: (a) no *"Fechar o dia"*, o taxi dog que ficou com o pet shop pela busca não volta (`cancelamento.valor_que_volta`) | (b), (c) **antes do piloto, com o G151** · (d) **com dado do piloto** · (e) **registrado** |
| G155 | **Busca completa: agenda, taxi dog e dinheiro** — (a) **ordem de trava invertida no *"Remarcar sem taxi dog"*** (§10.7): deadlock possível, traduzido em mensagem; (b) **os toques do motorista não conferem `taxi_dog_encerrado_em` sob a trava:** uma aba velha ainda aceita *"Com o pet"*, e o pet fica no carro sem atendimento; (c) **a página oferece *"Remarcar sem taxi dog"* que o toque recusa** quando outro pet da reserva já foi, com texto escrito para o pet shop; (d) **o taxi dog encerrado aparece no cartão *"Devolver pelo Pix"* como se voltasse** (o valor está certo); (e) **limpar os cancelamentos de teste** antes do Studio: o cartão não tem corte de data, por decisão (um banco novo dispensa); (f) **o *"Devolvi o Pix"* recalcula o cartão inteiro** a cada toque; (g) **o aviso *"Ninguém em casa"* some para o grupo inteiro** quando só um pet andou; (h) **a página da busca oferece *"Pode voltar"* com o pet já em atendimento**; (j) **o *"Problema nosso"* promete *"o valor inteiro"*** depois de um cancelamento parcial com retenção; (k) **a tela do falecimento tem *"24 horas"* fixo** (`DEVOLUCAO_PIX_HORAS`); (l) **textos provisórios:** *"Esta busca foi cancelada"*, *"O taxi dog fica com o {pet shop}: {o/a} {pet} já usou a viagem"*, *"nada a devolver"* e *"já tentou duas vezes nesta volta"*. Regra em vigor: (i) a nova tentativa de entrega é uma por viagem | (e) **antes do teste com o Studio** · (a), (b), (c), (g), (h), (k) **antes do piloto, com o G151** · (d) **com o G153 (e)** · (j) **antes do G2** · (l) **com o designer** · (f) **com dado do piloto** |
| G156 | **Busca completa: notificações** — (a) **a M1 não confere se o Pix já foi confirmado** (o motivo novo pede migration); (b) **o `PESO` não tem produtor**, e o `notificacoes.md` §10 promete atualizar o perfil (G119 (a)); (c) **o `BUSCA_NAO_FEITA` é um por reserva:** a segunda busca falha não avisa; (d) **o `PASSOU_DO_MOMENTO` também cala o `PROBLEMA_NOSSO`, o `FECHOU_O_DIA` e o `BUSCA_NAO_FEITA`** com o worker parado; (e) **mensagem gravada dentro da transação do negócio** (N13, `DESLIZE_FILA`, consulta de 1h30): com envio real, sairia mensagem de ação desfeita; (f) **o *"já está a caminho de casa"* do `CONCLUIDO` desliza para as 7h** do dia seguinte | (a), (b), (c), (e), (f) **antes do G2** · (d) **com o G140** |
| G157 | **Busca completa: segurança, código e testes** — (c) **o log *"Ficha do cliente aberta"* grava uma linha por minuto** com a aba aberta; (d) **`pendencias()` escreve em GET**; (e) **a coordenada só é conferida contra a faixa da Terra:** latitude e longitude trocadas põem a loja a milhares de km, sem alerta; (g) **a migration 0007 de `regioes` recusa o deploy** se a curadoria já renomeou um dos 173 bairros; (h) **o aceite engole qualquer `IntegrityError`**; (i) **testes que faltam:** a reserva nova do *"Fechar o dia"* com o taxi dog encerrado (G154 (b)), a borda dos 15 min em `pedir_volta` e `remarcar_sem_taxi_dog`, e a de `_correcao` da equipe da van; (j) **aceite dado com o texto fora do registro** aponta para a linha com o hash antigo: o log é o único rastro. *(a), (b), (f) ✅* | (e) **antes de aprovar a primeira loja real** · (c), (d), (h), (i) **antes do piloto, com o G151** · (g) **antes do primeiro `migrate` em banco novo depois de curadoria pelo Admin** · (j) **antes do oficial, com o G148 (e)** |
| G159 | **Fechamento da E7** — (a) **o dono preso a uma unidade ainda grava CNPJ, razão social e chave Pix pelo cadastro** da empresa sem unidade aprovada: recusar em `salvar_empresa` e `salvar_chave_pix`, com teste; (b) **a sessão da equipe aberta antes de 28/12 não tem o fim fixo de 14 dias:** basta sair e entrar de novo uma vez (um banco novo dispensa); (c) **o *"Corrigir e reenviar"* do CNPJ recusado e o *"Editar"* de Empresa** aparecem para esse dono e dão 403; (d) **o *"Problema nosso"* com o Pix feito e não confirmado:** a devolução segue sem linha no cartão, e a mensagem ao tutor diz só *"Não há nada a pagar"*; (e) **testes que faltam:** o Pix a devolver de um dia fechado de outro tutor não impede a exclusão; varredura das rotas `equipe/` que aceitam POST, exigindo a senha recente; a mensagem da busca já encerrada; a nota *"fica com o pet shop"* da reserva criada; os system checks dos textos legais sem a tabela e com o template sumido; (g) **o cartão da busca oferece *"Problema nosso"* com outro pet da reserva já com o motorista:** o toque é recusado; (h) **o cartão da busca segue *"Aviso enviado"* com *"Prazo para responder"*** depois que a reserva expirou ou foi cancelada; (l) **o cartão da busca oferece *"Problema nosso"* também com outro pet da reserva já atendido, ou com o taxi dog encerrado pela busca de outra ida:** o toque é recusado; (n) **a tela do motorista diz o desfecho do grupo inteiro na parada marcada:** o Thor já estava na nova tentativa quando a Lua, da mesma casa, entrou na rota, e não havia ninguém de novo. O motorista lê *"Ninguém em casa de novo · Thor e Lua volta com você para a loja"*, mas a Lua ainda tem a nova tentativa no fim da rota: só o Thor volta. O aviso da montagem já sai por pet (i); falta o mesmo no `viagem_na_tela` (30/12/2026); (p) **a volta que só esperava uma confirmação não se desfaz sozinha** quando esse pet também sai da agenda: fica vazia, com o carro e o motorista ocupados, até o dono desfazer (30/12/2026); (q) **testes que faltam do lugar na volta antiga:** pendência em duas unidades e em duas empresas (`esperando_na_viagem`), e *"Tirar"* junto com *"Desfazer viagem"* em duas abas. E a montagem lida no meio de um *"Tirar"* pode mostrar o pet duas vezes até recarregar (30/12/2026); (r) **a agenda do dia diz *"mudou de volta"* também do pet remarcado para outro dia:** a linha só conta os pets, e o texto certo já está na montagem e na tela do motorista (30/12/2026). *(f), (i), (j), (k), (m) e (o) ✅* | (b) **antes do teste com o Studio** · (a) **antes de criar um dono de uma unidade só para empresa não aprovada**, no máximo antes do piloto · (c), (e), (g), (h), (l), (n) e (p) a (r) **antes do piloto, com o G157** · (d) **com o G2** |

### 7.1 Fechadas — onde a regra mora

- **G7** → G15
- **G9** → `docs/arch/modelagem-dados.md` §3.3.2
- **G19** → `regioes/migrations/0002_seed_cidades_abc.py`
- **G21** → coordenada digitada pela dona, sem geocodificador (T-038, T-072)
- **G24** → catálogo em lote no autocadastro (T-019, T-070)
- **G34** → ⚠️ regra: toda migration com exclusion constraint em outro app depende de `agendamentos/0001_btree_gist`
- **G35** → o `/health/` só confere o sinal de vida com `PETHUB_WORKER_ATIVO` ligada (`docs/arch/hospedagem.md` §13.5); o worker no Render é o G83
- **G36** → HSTS de 1 ano com `includeSubDomains`, sem `preload` (`config/settings.py`). ⚠️ Antes de apontar domínio próprio, conferir que todo subdomínio responde em HTTPS; reavaliar o `preload` aí
- **G39** → critério no §4.1.1: (a) `validar_declaracao_movel` consulta outras linhas e mora no serviço; (b) o número do endereço é da própria linha e mora no `Endereco.clean()`
- **G41** → `docs/arch/modelagem-dados.md` §3.4.4 e §3.4.9
- **G42** → fixture `relogio` em `tests/conftest.py`
- **G43** → `multiplos-pets.md` §3.3
- **G44** → a remarcação reconfere a contiguidade contra os outros agendamentos da reserva: mover um pet é criar horário novo (`agendamentos/services/remarcacao.py`)
- **G45** → `agendamentos/services/horarios_fixo.py`
- **G46** → `clean()` dos forms em `fornecedores/admin.py`; a linha que não mudou também é conferida
- **G47** → `regioes/services.py`, `docs/arch/modelagem-dados.md` §3.8.3
- **G48** → `catalogo/services.py` (`_celula_do_servico`), `docs/arch/modelagem-dados.md` §3.6.2
- **G53** → `docs/arch/telas.md` §17.11.2
- **G55** → bairros das três cidades curados pelo nome; o centroide é da T-039 (G145)
- **G57** → `docs/arch/modelagem-dados.md` §3.8.6
- **G58** → `Reserva.volta_dos_pets` e a montagem das viagens (`multiplos-pets.md` §3.2.2). Adiado: o pet que chega à loja depois do início do atendimento mostra espera 0, sem alerta; com 3+ pets o texto segue o do mock (*"os dois"*)
- **G61** → origem própria `MUDANCA_AGENDA_FORNECEDOR`: estorno integral, não conta na confiabilidade, separada nos relatórios, não consome as remarcações tardias (`docs/arch/modelagem-dados.md` §3.7.4)
- **G66** → a grade procura a melhor distribuição e o checkout confere o plano escolhido (T-060; `multiplos-pets.md` §3.1, `docs/arch/modelagem-dados.md`)
- **G67** → `multiplos-pets.md` §3.1
- **G79** → bairro em uso nunca é desativado; nome errado se corrige por apelido (`docs/arch/modelagem-dados.md` §3.8.2; o que sobra é o G109)
- **G80** → no tutor, o CEP é consultado antes de abrir a transação (`tests/test_enderecos.py`); o Admin ainda consulta dentro dela, por ser porta de emergência
- **G86** → G15
- **G88** → §6
- **G89** → `docs/produto.md`, *Avaliação pós-serviço*
- **G90** → `.claude/agents/guarda-de-escopo.md`
- **G91** → `.claude/commands/designer.md`
- **G92** → G41 e G67
- **G93** → G15
- **G94** → fechados conferidos nesta lista
- **G97** → `docs/arch/modelagem-dados.md` §3.8.6
- **G98** → taxi dog só por bairro (`docs/arch/modelagem-dados.md` §3.8.3)
- **G99** → *"oferece"* é a declaração do `Fornecedor` mais a área com bairro ativo, a mesma regra na busca, no carrinho e em `criar_reserva` (`docs/arch/modelagem-dados.md` §3.5.4)
- **G103** → regras do checkout: (a) preço que mudou entre o confirmar e o `POST` é recusado, com o valor novo na tela; (b) o Pix mostrado sai do snapshot da reserva, nunca do carrinho; (c) o taxi dog que deixa de valer avisa; (d) `criar_reserva` recebe `carrinho.taxi_dog` e `carrinho.ida_e_volta.endereco`, nunca o pedido cru da sessão
- **G118** → *"Adicionar endereço"* embaixo do motivo
- **G124** → o teto de minutos é o limite da coluna (`nucleo.tempo.MINUTOS_MAXIMO`), não um parâmetro; quebra de linha por `nucleo.texto.normalizar_quebras`
- **G134** → função não exclusiva: a mesma pessoa pode atender e dirigir, nunca com banho e taxi dog no mesmo horário; o sistema recusa o conflito, sem distribuir sozinho (`docs/arch/modelagem-dados.md` §3.2, `docs/arch/concorrencia-agenda.md` §10.2 e §10.8 D2). Pet Móvel e Pet Shop com taxi dog exigem quem dirige; dono e operador corrigem a equipe de um dia passado
- **G142** → o atendimento que passou da meia-noite sem desfecho vira aviso na agenda do dono, que diz o que aconteceu, com a regra de cada caso; o não comparecimento esquecido vale por 2 dias, `NAO_COMPARECEU_DEPOIS_DO_DIA_DIAS` (`docs/arch/telas.md` §17.11.12, `cancelamentos.md` §4.2, §5.2 e §5.3)
- **G143** → não comparecimento e contestação aceita entram no cartão *"Devolver pelo Pix"* (24 horas da declaração ou da decisão) e descontam do movimentado; a devolução vencida só o dono vê (`docs/arch/telas.md` §17.11.19 item 23a, `cancelamentos.md` §4.3)
- **G158** → senha de novo depois de 15 minutos sem uso no Admin e no back-office (`docs/arch/seguranca-lgpd.md` §16.6)

---

## 11. Agenda de decisões

Tudo fechado, menos o **gateway de pagamento** ⬜ — step 2, e não fecha por decisão nossa: depende das 12 perguntas de
`docs/arch/roadmap.md` §9.3 respondidas por escrito.

---

## 12. Protocolo: onde decidir, onde construir ✅

| Onde | O quê |
|---|---|
| **App do Claude / Cowork** | decidir · comparar trade-off · pesquisar preço e norma · escrever e revisar `docs/*.md` · priorizar |
| **Claude Code (terminal)** | **tudo que toca arquivo do repositório** |

**Se o resultado é um arquivo versionado no Git, é Claude Code.** Se é uma decisão, é
conversa. **A decisão fechada vira parágrafo em `docs/` antes de virar código** — desenho em conversa muda várias
vezes numa hora, e virar migration cedo deixa migration de correção e campo morto.

### 12.1 Disciplina de sessão

- **Uma tarefa = uma sessão = um commit revisável.** `/clear` entre tarefas.
- **Plan mode antes de executar.**
- **Nunca aceitar migration sem ler.**
- **Subagente só onde há julgamento** — cada um reconstrói o contexto do zero, e configuração com teste objetivo não
  se beneficia.

### 12.2 Hook de pre-commit

É **git hook versionado (`.githooks/`)**, não `.claude/`: hook em `.claude/` só pega o commit feito pelo Claude Code.
Roda **grep de segredo → `ruff check` → `pytest`**; o CI roda `ruff check` antes do `pytest`. O ruff é só `E9` + `F` —
erro real, sem isort e sem formatter. Setup e limitações: `claude/ambiente-desenvolvimento.md`.

### 12.3 A fundação (E0)

Postgres 16 com `btree_gist` no `docker-compose.yml`; `<app>/services.py` em todo app; `contas.Usuario` antes do primeiro
`migrate`; Tailwind v4 via CLI e HTMX estático (`docs/arch/hospedagem.md` §13.9); deploy com `/health/`
(`docs/arch/hospedagem.md` §13).
