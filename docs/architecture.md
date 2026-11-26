# Pet Hub — Arquitetura Técnica
 
> Documento de **decisões técnicas**. O contexto de negócio e produto está em `CLAUDE.md`.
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
| **Onda** | o recorte do que vai ao ar em cada piloto — **onda 1** e **onda 2** |
 
**As etapas de construção, em uma linha:**
 
```
E0 fundação e deploy   ·  E1 cadastros e catálogo  ·  E2 agenda e concorrência
E3 busca e reserva     ·  E3.5 telas               ·  E4 vagas, fila e custos
E5 dinheiro            ·  E6 notificações          ·  E7 endurecimento e LGPD
```

> ✅ **Revisto em 15/11/2026: a E5 deixa de ser etapa do MVP** — sem gateway, o dinheiro do
> MVP não passa pela plataforma (§6, linhas de 15/11). A E5 inteira vai para o **step 2**. As
> outras etapas seguem; o worker entra com o motor de notificações (E6, G35).
 
> ⚠️ **Onda não é step.** Onda 1 e onda 2 são o **mesmo MVP**, em duas partidas: a onda 1 é
> o piloto fechado, com **Pet Móvel, Pet Shop e taxi dog** *(decidido em 14/11/2026 — antes,
> a onda 1 era só o móvel; o fixo entrou de manhã e o taxi dog com as telas da E3.5)*; a onda 2
> acrescenta **distância em km, ordenação, geolocalização e avaliação na busca** (e o G21,
> geocodificar o fornecedor). **A curadoria de bairro sai da onda 2: é antes do piloto (G55).**
> O que mudou com isso: `docs/arch/telas.md` §17.11.4.
>
> ✅ **Revisto em 15/11/2026 — as ondas deixam de organizar o trabalho.** O MVP é um **teste
> não oficial**: Studio Pet Móvel (3 vans) + o Pet Shop fixo de colegas da Thábata (G23) + dados
> fictícios num **ambiente de demonstração** (`docs/arch/hospedagem.md` §13.4). **O teste só começa com o MVP inteiro
> pronto** — tudo menos o step 2 — e o **lançamento oficial** vem depois da lista *"Antes do
> oficial"* (`docs/status.md` §11). Com isso, **a antiga onda 2 da busca entra no MVP**: G21
> (geocodificar o fornecedor), distância em km, ordenação, geolocalização e nota na busca.
> Curadoria de bairro (G55) e taxi dog por bairro **seguem no MVP**. O histórico acima fica
> como registro; `docs/arch/telas.md` §17.11.4.
>
> ⚠️ "Fase" **não é usado**. **"No-show" também não** — é *não comparecimento*.
 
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
 
**Última atualização:** 22/11/2026 — **decisões de 21 e 22/11: autocadastro do fornecedor e
back-office da dona (`docs/arch/telas.md` §17.11.19), custos lançados pelo dono e custos da
plataforma (`docs/arch/modelagem-dados.md` §3.9.4–3.9.7), fluxo da exclusão de conta
(`docs/arch/seguranca-lgpd.md` §16.4.1), páginas de erro e páginas legais provisórias
(§17.11.20–21), G53 sem esmaecer, fechar o dia no MVP; G60 com nova redação, G72 novo (§6, §7).**
Antes: 15/11/2026 — **MVP como teste não oficial; ondas não organizam mais o
trabalho (a antiga onda 2 entra no MVP); dinheiro fora da plataforma no MVP — Pix direto ao
fornecedor, sem gateway e sem comissão; E5 vai para o step 2; G64 e G65 novos (§6, §7).**
Antes, no mesmo dia: **migração da carteira do pet shop registrada como step 3,
sem espaço reservado no modelo (`docs/arch/roadmap.md` §8.22, `docs/arch/seguranca-lgpd.md` §16.7).** Antes: 14/11/2026 — **fixo e móvel entram
juntos na onda 1; marca provisória "Auzza"; motivo do atraso (`docs/arch/modelagem-dados.md` §3.7.5, `docs/arch/motor-notificacoes.md` §15.2); regime Max (orquestração §10); decisões das telas da
E3.5 — taxi dog e bairro antes do piloto, busca, carrinho, horário e agenda do dia (`docs/arch/telas.md` §17.11).**
Antes: 25/09/2026 —
E3.5, as telas que a E3 deixou para trás (`docs/arch/telas.md` §17).
 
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

**A numeração das seções não mudou com o recorte.** O §13 continua sendo §13 — só
mora em `docs/arch/hospedagem.md`.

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

⚠️ **Se este arquivo passar de ~800 linhas, entrou algo que não é núcleo.**
Este documento já chegou a 4.124 linhas e ~75 mil tokens, lidos por toda sessão
antes de qualquer código — era o maior custo fixo de contexto do projeto.

---

## 1. Princípio norteador
 
> Definido em `CLAUDE.md`. Fonte única.
 
Regra derivada: **adiar a funcionalidade, nunca adiar o espaço no modelo de dados que ela
vai ocupar.**
 
### 1.1 Decisões reversíveis vs. irreversíveis
 
- **Cara de reverter** — modelagem de dados, modelo financeiro, invariantes no schema.
- **Barata de reverter** — provedor de banco, hospedagem, biblioteca.
> ⚠️ **Isso é um orçamento de atenção, não só uma classificação.** Decisão cara merece dias
> de conversa (foi o que a modelagem e o financeiro receberam). Decisão barata merece uma
> recomendação defensável e um gatilho para revisar — foi assim que o ponto 7 fechou.
 
---
 
## 2. Ponto 1 — Stack ✅ *fechado em 24/08/2026*
 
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
 
#### 4.1.1 Onde mora a validação — *24/09/2026 (G39)*
 
| A regra… | Mora em | O Admin/ModelForm |
|---|---|---|
| **consulta outras linhas ou precisa de lock** — inclusive ler, pela FK, o `tipo` do fornecedor ou a `funcao` do profissional | **função no serviço** | chama o **mesmo serviço**: no `clean()` se a regra não trava, no `_post_clean()` se trava (G40) |
| **é sobre a própria linha, sem consulta** | **`Model.clean()`** — ou CHECK, quando o banco consegue expressar (§4.19) | herda pelo `full_clean()` |
 
**Por quê:** `Model.clean()` não roda no `save()` nem no `objects.create()` — só no
`full_clean()`, e só para quem lembrar de chamar. O lock só vale dentro da transação do
serviço. E o worker chama o serviço, nunca o form (§4.1).
 
**Conferência dos casos da E2.2 à E2.4** *(24/09 — conferido, não reescrito)*:
 
| Caso | Etapa | |
|---|---|---|
| `validar_declaracao` — só FIXO, profissional do mesmo fornecedor e ATENDE; serviço, e `FormComDeclaracaoValidada.clean()` | E2.2 | ✅ |
| CHECKs da `RegraDisponibilidade` — fim depois do início, grade, dia da semana | E2.2 | ✅ |
| `Fornecedor.clean()` — móvel exige `duracao_vaga_minutos` | E2.3 | ✅ |
| Teto Σ vagas ≤ vans — `conferir_parada`, `conferir_duracao_vaga`, `conferir_desativacao_van`; serviço com lock, e `_post_clean` | E2.3 | ✅ |
| **`validar_declaracao_movel`** — só MÓVEL, com duração da vaga, na região declarada. Lê o Fornecedor e **consulta `AtendimentoRegiao`**, mas mora em `agendamentos/models/parada_movel.py` e roda em `ParadaMovel.clean()` e `PadraoParadaMovel.clean()` | E2.3 | ⚠️ **diverge** — as duas portas estão cobertas (o serviço dispara via `full_clean()`, o form herda); o que diverge é o lugar. G39 |
| `conferir_bloqueio` — sem reserva dentro do bloqueio (`docs/arch/concorrencia-agenda.md` §10.9 E); serviço com lock, `_post_clean` e `salvar_bloqueio` | E2.4 | ✅ |
| D3b e parada com reserva — `conferir_parada` | E2.4 | ✅ |
 
### 4.2 Identificador público em UUID
 
### 4.3 Tudo em UTC no banco, fuso apenas na apresentação
 
⚠️ **E `now()` vem de um lugar só.** Cinco regras comparam o relógio — antecedência de
30 min, tolerância de 15 min, expiração de 20 min, deslize de 20 min, atraso de 1h30.
 
✅ **O fuso de parede é `TIME_ZONE = America/Sao_Paulo`** *(16/09/2026, E2.2)*. Com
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
**rateio de custo** · **preço do taxi dog** *(14/11/2026 — não oferece · oferece com taxa ·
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
| Taxi dog incluso *(14/11/2026)* | "Incluso" | "R$ 0,00" |
| Taxi dog | previsão de retorno | só o horário do banho |
| Listagem de busca | preço **para aquele pet**, só com pet **e serviços** escolhidos *(14/11/2026)* | "a partir de R$ 45" |
| Distância no piloto *(14/11/2026)* | o **bairro** do Pet Shop | km (onda 2) |
| Distância *(revisto em 19/11/2026, T-039)* | o bairro + *"~2 km do seu bairro"*, km inteiro; abaixo de 1 km, *"menos de 1 km"* — a conta parte do centroide do bairro, então o número é aproximado e diz isso | *"1,7 km"*, uma precisão que a conta não tem |
| Prazo do Pix *(19/11/2026)* | *"Pague até as {hora}"* | contagem regressiva |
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
 
### 4.20 Número que alguém vai agir em cima precisa dizer o que decide — *29/08/2026*
 
**Um número correto e mal rotulado produz a decisão errada.**
 
Casos: margem × resultado rateado (`docs/arch/modelagem-dados.md` §3.9.5) · avaliação sem a quantidade ao lado (§4.18) ·
retenção de 50% sem o total como referência (`notificacoes.md` §10).
 
**O problema nunca é o cálculo, é o que a pessoa conclui dele.**
 
### 4.21 Modelar a decisão que o operador já toma, não a que o sistema saberia tomar — *30/08/2026*
 
**O teste:** *nesse momento, o que essa pessoa já tem na cabeça?* Se ela já tem a resposta,
o campo existe para ela declarar. **E o inverso vale:** não pedir o que ela ainda não
pensou.
 
Casos: a vaga tem `vagas` e não `van_id` (`docs/arch/modelagem-dados.md` §3.5.5.2) · o teto de tempo fora é em minutos, não
múltiplo (`docs/arch/modelagem-dados.md` §3.5.4.2) · a rota do móvel é publicada, não descoberta.

> ✅ **Revisto em 14/11/2026 — o primeiro caso ficou mais fino, não mudou de lado.** A vaga
> continua sendo `vagas`, sem van obrigatória: quem só sabe *"3 horários às 15h"* declara só
> isso. Mas quem **já sabe** que a Van 2 vai estar em Santo André passou a poder **declarar**
> (`docs/arch/modelagem-dados.md` §3.5.5.2) — é o mesmo teste aplicado a quem tem a resposta. Opcional é o que separa as duas
> metades da regra.
 
### 4.22 Capacidade só é derivada quando o sistema enxerga todo o tempo que ela consome — *30/08/2026*
 
```
FIXO      capacidade DERIVADA    duração dos serviços = tudo que consome o dia
MOVEL     capacidade DECLARADA   falta o deslocamento entre clientes
```
 
**O teste:** *existe algum consumo de tempo que o sistema não tem em nenhuma tabela?*
 
Corolário: **capacidade declarada precisa de um teto verificável** (`docs/arch/modelagem-dados.md` §3.5.5.6).
 
> ✅ **No fixo, a jornada do profissional é o consumo que faltava** *(16/09/2026)*. Por isso o
> cálculo respeita `RegraDisponibilidade.profissional_id` e desconta `Bloqueio` (`docs/arch/modelagem-dados.md` §3.5.3,
> `docs/arch/concorrencia-agenda.md` §10.8 D2) — senão o sistema assume que todos trabalham em todo horário da loja.
 
### 4.23 Falha silenciosa é pior que falha barulhenta — *31/08 · varredura em 07/09/2026*
 
O app pode estar **no ar, respondendo, e mesmo assim quebrado**.
 
**Toda tarefa que roda sozinha precisa de um sinal de vida** — não basta existir, precisa
provar que rodou. Implementação em `docs/arch/hospedagem.md` §13.5.
 
#### 4.23.1 A varredura — onde isso morde
 
| # | Falha | Por que é silenciosa | Onde se resolve |
|---|---|---|---|
| 1 | **Worker morto** | app no ar, nada dispara | ✅ **`docs/arch/hospedagem.md` §13.5 — E0** |
| 2 | ⚠️ **Webhook de pagamento que não chega** | **o cliente pagou e o agendamento expirou** | ✅ **`docs/arch/financeiro.md` §14.5 — E5** → **step 2** *(15/11/2026)*. No MVP o equivalente é o **Pix recebido e não confirmado** pelo fornecedor: fica visível como **"Pagamento pendente"** na agenda do dia (`docs/arch/modelagem-dados.md` §3.7.3, T-017). *Revisto em 19/11/2026:* o pendente **expira em 20 min** (T-067) e o horário fica livre; o tutor que pagou depois do prazo é a borda **G71** — quem devolve é o pet shop, e a tela de *"Reserva expirada"* diz *"Se você já fez o Pix, fale com o {pet shop}"* |
| 3 | ⚠️ **Estorno recusado pelo gateway** | marcamos `ESTORNADO`, o dinheiro não voltou | ✅ **`docs/arch/financeiro.md` §14.5 — E5** → **step 2** *(15/11/2026 — sem gateway no MVP)* |
| 4 | **Geração do horizonte de vagas que para** | o cliente vê *"sem horários"*, não vê erro | ✅ **E4** — alerta de horizonte curto |
| 5 | **Template reprovado, ou WABA bloqueada** | o sistema acha que enviou | ✅ **`docs/arch/motor-notificacoes.md` §15.2 — E6** |
| 6 | **`pg_dump` semanal que falha** | backup que não existe | ✅ **E0** — mesmo alerta do worker |
| 7 | **Repasse semanal que não roda** | o fornecedor reclama — mas **depois** | ✅ **`docs/arch/financeiro.md` §14.5 — E5** → **step 2** *(15/11/2026 — sem repasse no MVP)* |
| 8 | **Agenda do dia sem conexão** *(14/11/2026)* | a atualização de 60 s falha e o painel continua mostrando a agenda velha como se fosse a atual — o agendamento novo não aparece | ✅ **E3.5** — estado *"sem conexão"* visível na agenda (`docs/arch/telas.md` §17.11.5) |
 
#### 4.23.2 A regra derivada
 
> **Toda operação que "deu certo" sem confirmação de um terceiro precisa de
> reconciliação.**
 
Marcar `PAGO` porque mandamos a cobrança, `ESTORNADO` porque pedimos o estorno, ou
`ENVIADO` porque a API respondeu 200 — **é registrar intenção, não fato**. Onde há
terceiro, o estado real está **lá**.
 
**E não é correção pendente** — é requisito que entra junto com a funcionalidade que o
cria.
 
---
 
## 5. Sequenciamento web → app nativo — *fechado em 23/08/2026*
 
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
| **Taxi dog: viagem, veículo, motorista com placa** | Fica no MVP (onda 2 → **onda 1 desde 14/11**) | 25/08 |
| **Captura imediata do pagamento**, Pix e cartão | ~~Fica no MVP~~ → **Step 2** — no MVP, Pix direto ao fornecedor (linha de 15/11) | 26/08 · **15/11** |
| **Snapshot linha a linha** (`ItemAgendamento`) | Fica no MVP | 26/08 |
| **`status` e `confirmacao` separados** · **`EXPIRADO`** | Fica no MVP | 26/08 |
| **Log append-only com `ator` e `origem`** | Fica no MVP | 26/08 |
| **Remarcação tardia livre, limitada a 2 por reserva** | Fica no MVP | 26/08 |
| **`Regiao` curada** · **piloto no ABC** · **endereço com snapshot** | Fica no MVP | 27/08 |
| **`funcao` exclusiva** · **`inicio` × `inicio_previsto`** | Fica no MVP | 27/08 |
| **Motor de tempo com broker no Postgres** | Fica no MVP | 27/08 |
| **`Empresa` acima de `Fornecedor`** · **`Van` ≠ `Veiculo`** | Fica no MVP | 29/08 |
| **Área de custos do fornecedor** — recorrência, rateio, margem por van | Fica no MVP | 29/08 |
| **A vaga é a disponibilidade do móvel**, declarada, sem van | Fica no MVP | 30/08 |
| **`Agendamento.van_id`** · **teto vagas ≤ vans** · **roteiro semanal** | Fica no MVP | 30/08 |
| **Registrar buscas sem resultado** | Fica no MVP | 30/08 |
| **Vaga por CIDADE no piloto** | Fica no MVP | 31/08 |
| **Worker separado** · **sinal de vida + `/health/`** · **`pg_dump` para o R2** | Fica no MVP | 31/08 |
| **Fornecedor absorve a taxa do gateway**, em linha separada | ~~Fica no MVP~~ → **Step 2** *(15/11 — sem gateway no MVP)* | **07/09** · **15/11** |
| **A taxa sai de quem retém; se ninguém retém, a plataforma absorve** | ~~Fica no MVP~~ → **Step 2** *(15/11)* | **07/09** · **15/11** |
| **Comissão incide sobre o total da reserva, incluindo taxi dog** | ~~Fica no MVP~~ → **Step 2** *(15/11 — sem comissão no MVP, G64)* | **07/09** · **15/11** |
| **`MovimentoFinanceiro` append-only + invariante soma zero** | ~~Fica no MVP~~ → **Step 2** *(15/11)* | **07/09** · **15/11** |
| **Webhook: grava, responde 200, processa depois** | ~~Fica no MVP~~ → **Step 2** *(15/11)* | **07/09** · **15/11** |
| **Reconciliação por reserva e de saldo** | ~~Fica no MVP~~ → **Step 2** *(15/11)* | **07/09** · **15/11** |
| **Cartão tokenizado com opt-in** — *"salvar para a próxima?"* | ~~Fica no MVP~~ → **Step 2** *(15/11)* | **07/09** · **15/11** |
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
| **Ambiente de staging** | **Entra na E5**, não antes → **Step 2**, com a E5; no MVP, **ambiente de demonstração** (linha de 15/11, `docs/arch/hospedagem.md` §13.4) | 31/08 · **15/11** |
| **Curadoria de bairro** · **ordenações da busca** · **taxi dog** | **Onda 2** — *e, desde 14/11, o fixo já não está aqui: entrou na onda 1.* **Revisto em 14/11 (telas da E3.5):** taxi dog → onda 1; curadoria de bairro → antes do piloto (G55); ordenação segue onda 2. **Revisto em 15/11:** ordenação também **entra no MVP** — as ondas deixam de organizar o trabalho (linha de 15/11) | 31/08 · **14/11** · **15/11** |
| **Multa de remarcação · ajuste de valor · taxa por atraso** | **Step 2, os três juntos** | **07/09** |
| **Refinar `IDOSO` por raça** | Step 2 (`docs/arch/roadmap.md` §8.14) | **07/09** |
| ~~**Escolher a van nominalmente**~~ | ~~Step 2 (`docs/arch/roadmap.md` §8.21)~~ → **entrou no MVP (E4), opcional** — linha de 14/11 abaixo | 30/08 · **14/11** |
| **Seletor de unidade e consolidado** | Step 2 (`docs/arch/modelagem-dados.md` §3.9.1) | 29/08 |
| **Ida e volta do taxi dog separados** | Step 2 (`docs/arch/roadmap.md` §8.18) | 27/08 |
| ~~**Ordenar por preço**~~ · **raio real** · **pré-autorização** | Step 2 — *ordenar por preço entrou no MVP em 19/11 (linha de 19/11 abaixo, `docs/arch/roadmap.md` §8.16); ordenar por disponibilidade foi para o step 2 em 20/11* | 27/08 · **19/11** |
| **Cliente escolher o profissional** · **horário por profissional** | Step 2 | 25/08 |
| **Otimizador de rota** · **login do profissional** · **recorrência** | Step 2 | 25/08 |
| **Reconfirmação de peso de filhote** — e é **tela**, não mensagem | Step 2 | 25/08 |
| **Na E0 sobe só o WEB** — worker entra na E5 com a primeira tarefa agendada | Recorte → **revisto em 15/11:** o worker entra **com o motor de notificações** (G35, T-021) | **10/09** · **15/11** |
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
| **Fixo e móvel entram juntos no piloto (onda 1)** — onda 2 = ~~taxi dog,~~ distância, ordenação~~, curadoria de bairro~~ (G21) · **taxi dog na onda 1 e curadoria de bairro antes do piloto (G55)** — linha "Ondas revistas" abaixo *(registrado em 15/11)* | Fica no MVP | **14/11** |
| **Cliente escolhe o horário, o sistema atribui o profissional** — confirmado; escolha de profissional segue no step 2 (`docs/arch/modelagem-dados.md` §3.5.6, `docs/arch/roadmap.md` §8.11) | Fica no MVP | **14/11** |
| **Nome de marca provisório "Auzza"** — o nome interno (`pet_hub`, apps, banco) **não muda** · **marca é configuração**: `BRAND` no `settings` + context processor, tokens no `@theme`. A **implementação é tarefa da fila**, não decisão de código desta data (`docs/marca-identidade.md`) | Fica no MVP | **14/11** |
| **Motivo do atraso na mensagem** — trânsito só com declaração **e** medição; `ATRASO_INFORMADO` no log; `deslocamento_medio_minutos` vale também para o móvel (`notificacoes.md` §6.4, N9) | Fica no MVP | **14/11** |
| **Busca sem cadastro** — o visitante busca sem conta; região por botão (cidades curadas e ativas) ou por CEP (ViaCEP pelo servidor + `RegiaoFaixaCep`); CEP no corpo de um POST, nunca na URL, nunca persistido nem logado; geolocalização do navegador na onda 2 com G21 (`docs/arch/modelagem-dados.md` §3.8.7) | Fica no MVP | **14/11** |
| **Regime Max** — a Thábata aprova plano e PR; fila em `docs/fila.md`; lista de parada; merge automático restrito (`claude/orquestracao-e-modelos.md` §10) | Processo | **14/11** |
| **Ondas revistas** — onda 1 (piloto): **Pet Móvel, Pet Shop e taxi dog**; onda 2: **distância em km, ordenação, geolocalização e avaliação na busca**; curadoria de bairro **antes do piloto** (topo, `docs/arch/telas.md` §17.11.4, G55) | Escopo | **14/11** |
| **Sexo do pet opcional no cadastro (`Pet.sexo`), decidindo o artigo** — com sexo, artigo; sem sexo, sem artigo; nos templates da Meta o artigo vai dentro da variável (`docs/arch/modelagem-dados.md` §3.3, `marca-identidade.md` §5.2.1, `notificacoes.md` N10, G54) | Fica no MVP | **14/11** |
| **Taxi dog com preço em três estados** — não oferece · oferece com taxa · oferece incluso; **valor 0 = incluso**, na tela "Incluso"; cobrado por reserva (`docs/arch/modelagem-dados.md` §3.5.4, `architecture.md` §4.9) | Fica no MVP (onda 1) | **14/11** |
| **Busca:** sem cadastro · filtro `Todos · Pet Shop · Pet Móvel · Oferece taxi dog` só com 2+ tipos na região · nomes "Pet Shop" e "Pet Móvel", nunca "loja" · **sem km no piloto, o cartão mostra o bairro** *(revisto em 19/11: bairro + "~N km do seu bairro", linha de 19/11)* · seletor de serviços depois do pet, nenhum marcado · preço só com pet e serviços · "próxima vaga" sem faixa · sem resultado não afirma o motivo (`docs/arch/modelagem-dados.md` §3.8.6, G57) | Fica no MVP | **14/11** |
| **Carrinho:** os serviços de um pet são sempre feitos **em sequência**; dois pets ao mesmo tempo só com dois profissionais livres (Pet Shop) ou duas vans do mesmo fornecedor (Pet Móvel) · observação repetida com *"Confira antes de seguir"* · prazo de cancelamento sem custo por pet antes de pagar · taxi dog em linha própria no total, e com o estado de fora do bairro (`docs/arch/telas.md` §17.11.2) | Fica no MVP | **14/11** |
| **Serviço bloqueado ou indisponível para o pet ~~em cinza~~, com o motivo** *(25/11: "em cinza" superado pelo G53 de 22/11 — sem esmaecer, linha "G53 sem esmaecer" abaixo)* — "nem aparece" só para o que não é oferecido em nenhum perfil (`catalogo-servicos.md` §5, §5.7, §6.2, G53) | Fica no MVP | 27/10 · **registrado em 14/11** |
| **Escolher horário:** faixa de ~10 min; faixa de dias rolável, dia escolhido sempre visível; **dias sem vaga ~~apagados~~, nunca somem** *(25/11: "apagados" superado em 21/11 — "sem vaga" em texto, sem esmaecer, e o dia continua tocável; `marca-identidade.md` §6.8, §7.5)*; dois pets: **em sequência primeiro, selo "Mais comum"** (`docs/arch/telas.md` §17.11.3) | Fica no MVP | **14/11** |
| **Agenda do dia na E3.5:** só a agenda, ~~modo leitura~~ *(corrigido em 25/11: desde 18/11 o dono tem "Recebi o Pix" e "Cancelar por falta de pagamento"; o resto é leitura)*, atualiza a cada 60 s, estado sem conexão; rótulos "Confirmado" · "Não confirmado" · "Sem resposta"; **contrapartida do N3 revista — o destaque é o selo "1ª vez"** (`docs/arch/telas.md` §17.11.5, `architecture.md` §4.23.1 caso 8, G56) | Fica no MVP | **14/11** |
| **Fluxo validado da E3.5** — busca (com ou sem conta) → carrinho → horário → carrinho com "Confirmar agendamento" → `AGUARDANDO_PAGAMENTO`, e para (`docs/arch/telas.md` §17.11) | E3.5 | **14/11** |
| **Van escolhida na vaga, opcional** — até o nº de vagas; sem escolha = "Qualquer van"; preferência de rota, não contrato; ocupada na reserva → outra van, "Previsto · Foi"; tutor nunca vê a van (`docs/arch/modelagem-dados.md` §3.5.5.2, §3.5.5.10, G59) | Fica no MVP (E4) — **revê 30/08** | **14/11** |
| **Sugestão automática de van** · por GPS só com app nativo | Step 2 (`docs/arch/roadmap.md` §8.20) | **14/11** |
| **Sem página própria do pet shop** — da busca direto ao carrinho, com nome, tipo e endereço no topo (`docs/arch/telas.md` §17.11.7) | Fica no MVP | **14/11** |
| **Avaliação do pet shop coletada desde a onda 1**; a nota só aparece com 10+ avaliações, sempre com a quantidade; nota na busca segue onda 2 (`docs/arch/telas.md` §17.11.7, `cancelamentos.md` §8.1) | Fica no MVP (onda 1) | **14/11** |
| **Conta do tutor** — nome, celular com WhatsApp, e-mail e senha, todos obrigatórios; celular e e-mail únicos; entrar com "Celular ou e-mail" + senha; recuperação por e-mail; sem endereço e sem CPF (`docs/arch/telas.md` §17.11.8, L24) | Fica no MVP | **14/11** |
| **Código de acesso pelo WhatsApp** | Step 2 | **14/11** |
| **Cadastro do pet em uma página, três blocos**; nascimento por mês e ano grava o dia 1; bravo e necessidades com Sim/Não sem pré-marcação (`docs/arch/telas.md` §17.11.9) | Fica no MVP | **14/11** |
| **Vagas (Pet Móvel) e Horários (Pet Shop)** — padrão + próximas semanas; exceção de um dia só sem reserva; com cliente só muda o nº de vagas (`docs/arch/telas.md` §17.11.10) | Fica no MVP (E4) | **14/11** |
| **Pedido de remarcação quando o dono muda horário ou roteiro** — "Para sempre" × "Só por um período"; sem resposta, o horário antigo vale; **não é cancelamento do fornecedor** (`docs/arch/telas.md` §17.11.11, `notificacoes.md` N13) | Fica no MVP (E4) | **14/11** |
| **Agenda do dia v2 e fila do dia** — três tamanhos, por van ou por profissional; selo "Remarcação pedida"; fila com o próximo passo em botão grande (`docs/arch/telas.md` §17.11.12) | E3.5 (leitura) · E4 (ações) | **14/11** |
| **Tolerância de espera do motorista e da van: 15 min** (era 10) · tutor não desceu / ninguém em casa (`docs/arch/telas.md` §17.11.13, `notificacoes.md` §8, N2, N12) | Fica no MVP | **14/11** |
| **Busca do taxi dog não realizada** — só com prova; a reserva não cai na hora; 15 min para o tutor responder; remarcar com taxi dog = encerrar + reserva nova, **sem cobrança avulsa** (`cancelamentos.md` §4.4, G63) | Fica no MVP (onda 1) | **14/11** |
| **Chat in-app tutor ↔ fornecedor/motorista** — estilo iFood ↔ entregador; **depende do login individual do profissional e entra junto com ele** (`docs/arch/roadmap.md` §8.3); só com a reserva em andamento, fecha depois; sem expor telefone; histórico é evidência de contestação, com prazo de retenção/anonimização (`docs/arch/seguranca-lgpd.md` §16.4). No MVP: botão "Ligar" + mensagens de passo pelo WhatsApp (`notificacoes.md` §9.1) | Step 2 | **14/11** |
| **Catálogo em lote e "O que atendo"** — **preço e tempo por porte** + acréscimo por pelagem (tempo sempre; valor opcional, "Cobro a mais por pelagem"); **sem multiplicadores** — revê o K6; regerar mantém os ajustes à mão (`docs/arch/telas.md` §17.11.14, `catalogo-servicos.md` §5.6, G24, L25) | Antes do piloto aberto | **14/11** |
| **Resultado do mês** — margem da van × resultado com rateio no Pet Móvel; loja inteira no Pet Shop (`docs/arch/telas.md` §17.11.15) | Fica no MVP (onda 1) | **14/11** |
| **Resultado por funcionário** | Step 2 (`docs/arch/modelagem-dados.md` §3.9.6) | **14/11** |
| **Telas finais do tutor e do painel** — meus agendamentos, cancelar, remarcar, consulta por atraso, avaliar, contestar; fechar o dia, relatório básico, minha confiabilidade (`docs/arch/telas.md` §17.11.16, §17.11.17) | Fica no MVP | **14/11** |
| **Toda tela em celular, tablet e desktop**, nas versões Pet Móvel e Pet Shop (com e sem taxi dog) — **exceto a do motorista do taxi dog, celular e tablet**; mocks em `docs/mocks/`, **todos validados em 14/11** (`docs/arch/telas.md` §17.4, §17.11.6) | Regra de trabalho | **14/11** |
| **Migração da carteira do pet shop** — o dono pré-cadastra tutor + pets, programa os banhos fixos e passa o acesso ao cliente; depende do agendamento recorrente (`docs/arch/roadmap.md` §8.5); quatro pré-requisitos em aberto; **sem espaço reservado no modelo agora** (`docs/arch/roadmap.md` §8.22, `docs/arch/seguranca-lgpd.md` §16.7) | **Step 3** (`docs/arch/roadmap.md` §8.22) | **15/11** |
| **O MVP é um teste não oficial** — Studio Pet Móvel (3 vans) + Pet Shop fixo de colegas (G23) + dados fictícios num ambiente de demonstração (`docs/arch/hospedagem.md` §13.4); **o teste só começa com o MVP inteiro pronto** (tudo menos o step 2); o **lançamento oficial** vem depois da lista *"Antes do oficial"* (`docs/status.md` §11) | Escopo | **15/11** |
| **Ondas deixam de organizar o trabalho** — a antiga onda 2 da busca (G21, distância em km, ordenação, geolocalização, nota na busca) **entra no MVP**; curadoria de bairro (G55) e taxi dog por bairro seguem no MVP (topo, `docs/arch/telas.md` §17.11.4) | Fica no MVP — **revê 14/11** | **15/11** |
| **Pagamento no MVP: Pix direto ao fornecedor, antecipado** — a plataforma **não toca no dinheiro** e **não há gateway**; chave Pix nos dados de recebimento da `Empresa` (`docs/arch/modelagem-dados.md` §3.9.1); o fornecedor confirma na agenda do dia: *"Recebi o Pix"* (`AGUARDANDO_PAGAMENTO` → `AGENDADO`) e *"Cancelar por falta de pagamento"* — status e origem desta no plan mode da T-017 (`docs/arch/modelagem-dados.md` §3.6.5, §3.7.3) | Fica no MVP — **revê 26/08** (captura imediata) | **15/11** |
| **Seletor de pagamento** — Pix ativo; **cartão, Apple Pay e Google Pay desabilitados, com "Em breve"** | Fica no MVP | **15/11** |
| **Gateway e a escolha dele** (`docs/arch/roadmap.md` §9.3 vira lista de candidatos) · **split, subconta, escrow** · **cartão e carteiras** · **cartão salvo** (`docs/arch/financeiro.md` §14.7) · **confirmação automática do Pix por webhook** · **expiração automática de 20 min** · **`MovimentoFinanceiro` e reconciliação** (`docs/arch/financeiro.md` §14) | **Step 2** — **revê 26/08 e 07/09** · *a expiração de 20 min voltou ao MVP em 19/11, sobre a confirmação manual do Pix (linha de 19/11 abaixo, `docs/arch/modelagem-dados.md` §3.7.3)* | **15/11** · **19/11** |
| **Sem comissão no MVP** — decidir antes do oficial (**G64**) | Fica no MVP | **15/11** |
| **Retenção e estorno continuam sendo a regra** (`cancelamentos.md`) e aparecem nas telas — no MVP **quem aplica é o fornecedor, fora da plataforma**; o texto diz quem devolve (*"O {pet shop} devolve R$ X pelo Pix"*); **status, origem e antecedência continuam gravados** (`docs/arch/modelagem-dados.md` §3.7.4, `docs/arch/concorrencia-agenda.md` §10.10 item 3) | Fica no MVP | **15/11** |
| **Modelo final de pagamento = gateway com subconta do fornecedor; o Pix direto ao fornecedor é temporário, só do MVP** (não tem custo nem depende de gateway). No modelo final o tutor paga pelo app, o valor fica **retido na subconta do pet shop dentro do gateway** e **nunca transita pela conta da empresa** (`docs/arch/roadmap.md` §9.3, `custos.md` §5.3); a plataforma comanda a liberação via API (repasse semanal, `cancelamentos.md` §6) e o split separa a comissão (`docs/arch/financeiro.md` §14) | Destino: **step 2** · MVP: temporário | **18/11** |
| **Confirmação do Pix no MVP:** *"Recebi o Pix"* confirma com o valor, sem desfazer; *"Cancelar por falta de pagamento"* desde a criação, ~~sem prazo~~ *até a reserva expirar (revisto em 19/11)* — o tutor é avisado, sem retenção e fora da confiabilidade dos dois lados, e o horário volta a ficar livre; **só o dono vê valor e botões**, o `OPERADOR` vê *"Pagamento pendente"* e *"Ligar"* (`docs/arch/modelagem-dados.md` §3.7.3) | Fica no MVP | **18/11** |
| **Celular do tutor visível ao dono e ao `OPERADOR`** na agenda do dia, com *"Ligar"* (**revê `docs/arch/seguranca-lgpd.md` §16.2**) | Fica no MVP | **15/11** |
| **Motorista e banhista entram como `OPERADOR` da empresa** — login individual segue no step 2 (`docs/arch/roadmap.md` §8.3); as telas não personalizam pela pessoa logada · *telas fechadas em 19/11 (`docs/telas.md`, pendência 6): van, profissional e viagem são filtros guardados no aparelho (`docs/arch/telas.md` §17.11.12, `docs/arch/telas.md` §17.11.13)* | Fica no MVP | **15/11** · **19/11** |
| **Worker entra com o motor de notificações**, construído no MVP com **envio só em log**; ~~o envio real liga quando a Meta aprovar os templates~~ *(19/11: o envio real é step 2 — linha "Sem custo novo antes do teste"; 25/11: o worker roda só local até o teste — linha de 25/11)* (G2, G35, `docs/arch/motor-notificacoes.md` §15) | Fica no MVP — **revê 10/09** | **15/11** |
| **E5 deixa de ser etapa do MVP** (topo) | **Step 2** | **15/11** |
| **Backup** — o MVP não tem dado real; o plano pago (G1) fica **antes do oficial** | Recorte | **15/11** |
| **O agente faz os merges** — campo `merge` da fila com padrão **`auto`** (era `manual`); **`manual` quando a tarefa tem revisor de agenda, financeiro ou notificações** (campo Revisores), porque ali o CI verde não prova o comportamento; **tarefas "fechar …" (T-047 a T-051) sempre `manual`**, porque o PR do fechamento leva os achados da revisão e eles precisam ser lidos antes de a etapa ser dada como fechada; continuam o `ask` da tool de merge, CI verde, revisores sem bloqueante e lista de parada; G50 segue de pé (`claude/orquestracao-e-modelos.md` §10.5) | Processo | **18/11** |
| **Fila sem supervisão** *(T-061)* — **merge sem toque nas tarefas `auto` até o oficial** (revê o "continua o `ask`" de 18/11; o toque volta antes do oficial, G50): quem decide é o portão do merge, hook `PreToolUse`, porque regra de permissão não separa `auto` de `manual` e um `allow` de hook não vence regra `ask`. **`scripts/rodar-fila.sh`** roda a fila uma sessão por vez; parada vira **issue `decisão`**, pedido vira **issue `aplicar`**; **"decida e registre, com limite"** (`claude/orquestracao-e-modelos.md` §10.4.1, §10.4.2, §10.5) | Processo | **19/11** |
| **Sem custo novo antes do teste:** geocodificação e geolocalização são step 2 (a coordenada do fornecedor é digitada no Admin — *22/11: pela dona na aprovação, no back-office, só Pet Shop; T-038*); envio real de WhatsApp é step 2 e o motor simula no MVP. Tudo o que é operação do dia do pet shop está no MVP e funcional antes do teste. A exclusão de conta vai para antes do oficial *(Thábata — fila: T-038, T-039, T-022, T-042)* | Recorte — **revê 15/11** (worker com envio real ao aprovar a Meta; geolocalização na busca) | **19/11** |
| **Pix com prazo de 20 min no MVP** — sem *"Recebi o Pix"* no prazo, a reserva expira sozinha (`EXPIRADO`, origem `SISTEMA`) e o horário fica livre; **sem confirmação depois do prazo**; *"Cancelar por falta de pagamento"* só até expirar; tutor vê *"Reserva expirada"*; agenda do dono com *"expira às {hora}"*; **cancelar antes do Pix não custa nada**, mesmo com −4h (`docs/arch/modelagem-dados.md` §3.7.3, §3.7.4, `docs/arch/concorrencia-agenda.md` §10.4, T-067; `docs/telas.md` pergunta 12) | Fica no MVP — **revê 15/11** (sem expiração) **e 18/11** (cancelar sem prazo) | **19/11** |
| **Devolução no MVP: pelo pet shop, pelo Pix, em até 24 horas**, fora da plataforma — *"O {pet shop} devolve pelo Pix · R$ X"*; o prazo entra no termo de adesão (G65); *"Total pago"* vira *"Total da reserva"* (`cancelamentos.md`, topo; pendência 5) | Fica no MVP | **19/11** |
| **Crédito no app em vez de devolução** — crédito com o pet shop ou saldo na plataforma, depois das exigências legais (**G69**, `docs/arch/roadmap.md` §8.14) | **Step 2** | **19/11** |
| **Endereços do tutor e endereço padrão** — *"Endereço do atendimento"* no carrinho só com Pet Móvel ou taxi dog; *"Adicionar endereço"* por CEP com S/N e *"Salvar como"*; fora da área, desativado com o motivo; o primeiro salvo vira padrão; apagar o padrão com 2+ restantes deixa sem padrão (`docs/arch/modelagem-dados.md` §3.8.4, `docs/arch/telas.md` §17.11.2, §17.11.8, T-062; pergunta 11, pendência 7) | Fica no MVP | **19/11** |
| **Recuperação de senha** — link de 1 h, uso único; nenhuma tela revela se o e-mail tem conta; depois de salvar, o tutor entra de novo (`docs/arch/seguranca-lgpd.md` §16.6, `docs/arch/telas.md` §17.11.8, T-014; pendência 8) | Fica no MVP | **19/11** |
| **Busca com distância e ordenação** — `Distância · Preço · Nota`; Pet Móvel no topo por distância; preço = total da reserva; nota com 10+ primeiro; *"~N km do seu bairro"*; limite na busca por CEP (*"Muitas tentativas…"*) (`docs/arch/modelagem-dados.md` §3.8.6, `docs/arch/telas.md` §17.11.1, T-039, T-041; pergunta 10, pendências 10 e 12). **Ordenar por disponibilidade → step 2** *(Thábata, 20/11)* | Fica no MVP — **revê 27/08** (ordenar por preço no step 2) | **19/11** |
| **Painel da equipe** — interno, desktop e tablet, só leitura: Hoje · Fornecedores · Clientes · Demanda · Mensagens simuladas · Saúde; Pix pela hora em que expira; *"Ainda não disponível"* para bloco sem dado (`docs/arch/telas.md` §17.11.18, T-065; pergunta 10, pendência 9) | Fica no MVP | **19/11** |
| **Fila do dia e taxi dog sem personalizar pela pessoa logada** — van, profissional e viagem são filtros guardados no aparelho; textos sem *"você"* (`docs/arch/telas.md` §17.11.12, §17.11.13, `docs/arch/roadmap.md` §8.3; pendência 6) | Fica no MVP | **19/11** |
| **Pet que faleceu** — vai para *"Histórico"*, com desfazer; reservas futuras canceladas sem custo, mesmo com −4h; o tutor escolhe os outros pets da reserva; origem `CLIENTE` (`docs/arch/modelagem-dados.md` §3.3, §3.7.4, T-063; pergunta 13, pendência 11) | Fica no MVP | **19/11** |
| **Autocadastro do fornecedor** — `/para-pet-shops` e *"Tenho um pet shop"* no rodapé do tutor; **CNPJ obrigatório** (só dígitos verificadores) e **razão social** separada do nome; etapas com rascunho; status `RASCUNHO → EM_ANALISE → APROVADO \| RECUSADO`, `APROVADO ↔ PAUSADO`; **aparece na busca só `APROVADO` com catálogo e vaga**; **aprovação sempre manual, pela dona**, recusa com motivo, aviso por e-mail; **CNPJ já cadastrado é recusado** (`Empresa.cnpj` segue único — multi-unidade é a mesma `Empresa`; *revisto no PR, 22/11*); **coordenada digitada pela dona na aprovação, só Pet Shop** (mantém 19/11, sem geocodificador); Pet Móvel só cidades; uma conta por celular, tutor e dono na mesma conta (`docs/arch/telas.md` §17.11.19 A; T-069, T-070) | Fica no MVP | **21–22/11** |
| **Chave Pix do fornecedor** — CNPJ, e-mail, celular ou aleatória; **formato de CPF recusado**; a dona confere o recebedor no app do banco na aprovação; o checkout mostra *"Confira se o recebedor é {razão social}"* (`docs/arch/telas.md` §17.11.19 B; T-071) | Fica no MVP | **21–22/11** |
| **Mudança que exige análise fica pendente; até a dona aprovar, vale o aprovado** — CNPJ novo, chave Pix nova e endereço da loja; recusada, os dados antigos continuam. **Substitui a ideia de que mudar o CNPJ volta o cadastro todo para análise** (`docs/arch/telas.md` §17.11.19 C; T-071) | Fica no MVP | **21–22/11** |
| **Pausar fornecedor e bloquear cliente não mexem em reserva existente** — pausa só tira da busca e impede reserva nova; bloqueio recusa reserva nova **no serviço**, com motivo só da equipe; **histórico de ações administrativas só de inserção** (`docs/arch/telas.md` §17.11.19 D; T-069, T-072). Pausa com cancelamento pela plataforma → **step 2** (`docs/arch/roadmap.md` §8.25) | Fica no MVP | **21–22/11** |
| **Back-office da dona, com ações** — em análise, mudanças pendentes lado a lado, fichas, clientes, o painel de hoje (§17.11.18); **"Movimentado pelo app"** (Pix confirmado − devoluções; nunca "ganhos"); confirmação em toda ação; atualiza a cada 1 min; permissão **"ver custos da plataforma"** só da dona. **O Django Admin fica só para emergência** — revê *"só leitura"* da linha de 19/11 (`docs/arch/telas.md` §17.11.19 E; T-072, T-073, T-074) | Fica no MVP | **21–22/11** |
| **Dados do pet shop e logins da equipe** — "Dados do pet shop" reaproveita os formulários do cadastro; **`OPERADOR` com usuário `{empresa}.{posto}`**, senha do dono, sessões encerradas ao desativar ou trocar a senha; *"Entrar"* aceita e-mail, celular ou usuário; **mudança de cadastro vale para reservas novas e nunca cancela nada sozinha**; van ou profissional com reserva futura não sai (`docs/arch/telas.md` §17.11.19 F; T-076) | Fica no MVP | **21–22/11** |
| **Navegação do painel** — menu fechado; **o operador vê só agenda, fila e taxi dog**; *"Fechar o dia"* em Vagas/Horários, atalho na agenda só para o dono; "não personalizar" vale para o login compartilhado (`docs/arch/telas.md` §17.11.19 G; T-075) | Fica no MVP | **21–22/11** |
| **Contato da equipe em configuração** — WhatsApp (`wa.me`) e e-mail, nunca fixos no código (`docs/arch/telas.md` §17.11.19 H) | Fica no MVP | **21–22/11** |
| **Verificação automática do CNPJ** (G72) · **chave Pix substituída pela subconta do gateway** · **pausa com cancelamento pela plataforma** (`docs/arch/roadmap.md` §8.23–8.25) | **Step 2** | **21–22/11** |
| **Custos do pet shop lançados pelo dono, numa tela própria** — sai o Admin do MVP e a "tela própria na onda 2"; categoria opcional (G25); **"Da empresa": Não dividir ou Dividir entre as vans escolhidas**, Igual ou Pelo faturamento; relação custo ↔ unidades; **trechos de valor** com mês de início e encerramento; o passado só muda por ação explícita, com confirmação; linha **"Custos sem divisão"** (`docs/arch/modelagem-dados.md` §3.9.4–3.9.6; T-036) | Fica no MVP — **revê 29/08** | **21–22/11** |
| **Custos da plataforma no back-office** — tabela separada da dos pet shops; em reais, valor da fatura; trechos de valor; total do mês e acumulado; espaço para a comissão do step 2; permissão própria (`docs/arch/modelagem-dados.md` §3.9.7; T-074) | Fica no MVP | **21–22/11** |
| **Exclusão de conta: o fluxo** — senha para confirmar; e-mail antes de apagar o e-mail; **aguardando Pix impede a exclusão**; retenção do histórico anonimizado, com o identificável a validar no G60 (`docs/arch/seguranca-lgpd.md` §16.4.1; T-042) | Fica no MVP — a T-042 segue *antes do oficial* (linha de 19/11) | **21–22/11** |
| **Páginas de erro** — 404 conforme o papel; **500 estática, sem banco e sem dado do usuário** (`docs/arch/telas.md` §17.11.20; T-077) | Fica no MVP | **21–22/11** |
| **Política de privacidade e termos: provisórios antes do piloto, validação jurídica antes do oficial** — três documentos; aceite pelo botão, por documento e por versão; sem o novo aceite, só se cumpre o combinado; rodapé do tutor (`docs/arch/telas.md` §17.11.21; G60; T-078, T-079) | Fica no MVP — **revê 14/11** (G60) | **21–22/11** |
| **G53 sem esmaecer** — o que não se pode colocar na reserva é texto, não controle desabilitado; controle desativado só para ação que existe mas ainda não está liberada (`docs/arch/telas.md` §17.11.2; T-037, T-011) | Fica no MVP | **21–22/11** |
| **Fechar o dia no MVP** — quem pagou recebe tudo de volta **pelo pet shop, pelo Pix, em até 24 horas**; aguardando Pix cancela sem nada a devolver, com mensagem própria; **só do dono** (`docs/arch/telas.md` §17.11.17; `cancelamentos.md` §5.3; T-035) | Fica no MVP | **21–22/11** |
| **Bairro pelo texto do ViaCEP, cidade pela faixa de CEP** — nas cidades com CEP por logradouro os bairros se intercalam e não há faixa de bairro; o bairro vem do ViaCEP, chamado pelo servidor e comparado com os nomes curados e os apelidos; vazio ou desconhecido fica na cidade e é contado em `BairroNaoReconhecido`, sem o CEP. Curados só os nomes; o centroide do bairro vai para a T-039 (`docs/arch/modelagem-dados.md` §3.8.1, §3.8.2; T-009) | Fica no MVP — **revê §3.8.1** | **24/11** |
| **Worker só local até o teste** — sem Background Worker no `render.yaml`; o `/health/` só confere o sinal de vida onde `PETHUB_WORKER_ATIVO` está ligada (padrão desligado: produção e demonstração seguem 200 só com o banco); `clearsessions` e o gerador rodam no worker local. Worker no teste: máquina local apontada à demonstração × Render pago, decidido na T-043 (**G83**; `docs/arch/hospedagem.md` §13.2, §13.5; T-021) | Recorte — **revê 15/11** (worker no Render com o motor) | **25/11** |
| **E-mail no MVP sem custo** — desenvolvimento e conferência da T-080 no Resend Free **sem domínio** (`onboarding@resend.dev`, só entrega à conta da Thábata); remetente e chave em configuração. **E-mail a terceiros no teste: em aberto**, decidido na T-043 entre três opções sem custo — sem domínio (aviso por WhatsApp e troca de senha pelo back-office) · SMTP de um Gmail com senha de app · subdomínio de `studiopetmovel.com.br` no Resend (provisório). Domínio próprio da marca antes do oficial (**G82**) | Recorte — **revê 22/11** (domínio verificado como pré-requisito da T-080) | **25/11** |
| **Nome provisório no teste interno** — o teste com o Studio e os colegas é interno, com o nome provisório avisado a quem testa; nome e slogan fechados **antes do oficial** (`marca-identidade.md` §1) | Recorte — **revê 14/11** (nome fechado antes de qualquer contato no piloto) | **25/11** |
| **T-069 antes da T-013** — a T-013 mostra a razão social no checkout (*"Confira se o recebedor é {razão social}"*), que nasce na T-069; cada tarefa antes dela espalha mais leitura de `Fornecedor.ativo` (`docs/fila.md`, Ordem de 25/11) | Processo | **25/11** |
| **"Só um pet" no checkout** — com *"{hora} só {o pet}"* num carrinho de 2+ pets, o confirmar diz *"{O pet} fica fora desta reserva."* (artigo pelo sexo); o total é só dos reservados; os outros pets continuam no carrinho; a *"Reserva criada"* oferece *"Agendar {o pet}"* (`docs/telas.md`, pendência 33; T-013) | Fica no MVP | **25/11** |
| **O teste com o Studio começa pelo autocadastro do dono, sem conversa prévia** — ele se cadastra e lança catálogo e custos sozinho, como qualquer pet shop; **G5, G25 e K7 passam a ser observados no teste**, no que ele lançar, e não são mais decididos antes da T-019 e da T-036 — as duas seguem com a semente e os nomes atuais (`docs/status.md` §11.1; `catalogo-servicos.md` K7; T-043) | Recorte — **revê 22/11** (G25 validado com o Studio antes do piloto) e o gatilho do G5 (*"antes do cadastro de catálogo"*) | **26/11** |
 
---
 
## 7. Pendências com gatilho
 
| # | Pendência | Gatilho |
|---|---|---|
| G1 | **Migrar o banco para plano pago com PITR** | **Antes do oficial** *(15/11/2026 — o MVP não tem dado real; antes: "antes do primeiro pagamento real")* |
| G2 | **Submeter templates de WhatsApp à Meta** — *15/11:* o motor é construído no MVP com **envio só em log**; ~~**o envio real liga quando a Meta aprovar**~~ *(25/11: o envio real é step 2 desde 19/11 — pago por mensagem; no MVP o motor simula)*. **Antes de submeter:** revisar *"Quero o estorno"*, *"Total pago"* e similares (`notificacoes.md`) para dizer **quem devolve** — o pet shop, no MVP. *18/11:* a lista inteira está em `notificacoes.md` §10 (*"Antes de submeter"*), com os dois templates novos — **"Pix confirmado"** e **"Reserva cancelada por falta de pagamento"**. *18/11:* **no MVP o M1 vira "Reserva criada"** (sai na criação, pede o Pix); o "confirmado" passa para o *"Pix confirmado"* | Assim que a conta existir · **antes do oficial** |
| G3 | Revisar necessidade de PITR de 30 dias | Quando o volume justificar |
| G4 | **Reconferir preços de provedores** | Antes de contratar |
| G5 | **Validar em campo a tabela de preço de 3–4 pet shops** — *26/11/2026:* passa a ser **observado no teste**: o catálogo que o dono do Studio lança no autocadastro, sem conversa prévia; leva junto o **K7** (bravo e idoso; *trimming/stripping* × *deslanche* — `catalogo-servicos.md` K7) | ~~Antes do cadastro de catálogo~~ **No teste com o Studio — observar** *(26/11/2026)* |
| G6 | **Verificar KYC de subconta para pet shop informal** — *22/11/2026:* o **CNPJ obrigatório** do autocadastro (`docs/arch/telas.md` §17.11.19 A) já responde parte do KYC; no step 2 a chave Pix é substituída pela subconta (`docs/arch/roadmap.md` §8.24) | **Escolha do gateway (step 2)** *(15/11/2026; antes: "início do ponto 5")* |
| G7 | **Reconferir tarifas de WhatsApp** | Antes da E6 |
| G8 | **Recalibrar as faixas de peso→porte** | Após ~30 atendimentos por porte |
| ~~G9~~ | ~~Faixas de idade→`IDOSO`~~ | ✅ **Fechado em 07/09** — `docs/arch/modelagem-dados.md` §3.3.2 |
| G11 | **Recalibrar parâmetros escolhidos sem dado** | Após o piloto |
| G12 | **Refinar o tempo de deslocamento por região** | Após ~3 meses de viagens |
| G13 | ⚠️ **Base do Simples: comissão ou total?** — com contador | **Antes do oficial** e na **escolha do gateway (step 2)** *(15/11/2026; antes: "antes de faturar")* |
| G14 | **Limite inicial de subcontas do gateway** | **Escolha do gateway (step 2)** *(15/11/2026; antes: "antes de contratar")* |
| G15 | **Rate card oficial da Meta** — mudança em 01/10/2026 | Setembro/2026 |
| G16 | **Marca no INPI** — 18 a 34 meses | Assim que o nome fechar |
| G17 | **Gateway retém por ≥45 dias** e faz estorno parcial de split? | **Escolha do gateway (step 2)** *(15/11/2026; antes: "ponto 5")* |
| G18 | **Medir a frequência de remarcação tardia** | Após o piloto |
| ~~G19~~ | ~~Curar as três cidades do ABC — sem bairro~~ | ✅ **Fechado em 11/09 (E1) · registrado em 24/09 (E3.x1)** — `regioes/migrations/0002_seed_cidades_abc.py` semeou Santo André, São Caetano do Sul e São Bernardo do Campo com a faixa de CEP **própria** de cada uma, conferida em 11/09, e os apelidos. Não usou o bloco combinado 08970–09999, que inclui Diadema e Mauá. Sem bairro (`docs/arch/modelagem-dados.md` §3.5.5.7). A revisão anual das faixas segue no G20. |
| G20 | **Revisar as faixas de CEP** — *24/11 (T-009):* e os **nomes de bairro** da `regioes` 0004, conferidos de novo no ViaCEP, com a fila `BairroNaoReconhecido` como entrada | Anual |
| G21 | **Geocodificar o endereço do fornecedor** | **MVP — T-038** *(15/11/2026: a onda 2 entrou no MVP; antes: "onda 2")* |
| G22 | **Migrar para CNPJ próprio** (`custos.md` §5.2.1) | **Antes do oficial** *(15/11/2026; antes: "no primeiro fornecedor fora da família")* |
| G23 | **Validar o produto com um fornecedor FIXO** — inclusive se `Bloqueio` + regra por profissional via Admin bastam para a jornada da equipe (`docs/arch/concorrencia-agenda.md` §10.8 D2). ✅ *15/11:* **os parceiros são pet shops fixos de colegas da Thábata** | **No teste do MVP** *(15/11/2026)* — antes: "antes do piloto fechado" *(14/11)* e, antes ainda, "antes do piloto aberto" |
| G24 | **Tela de cadastro de catálogo em lote** | Antes do piloto aberto |
| G25 | **Validar as categorias de custo com um operador real** — *22/11/2026:* semente **Pessoal · Combustível · Veículo · Aluguel · Produtos · Taxas e impostos · Outro**, categoria opcional (sem escolha grava `OUTRO`), ~~a validar com o **Studio Pet Móvel**~~ *26/11/2026:* **observada no autocadastro do teste** — as categorias que o dono do Studio usa e o que cai em `OUTRO`, sem conversa prévia (`docs/arch/modelagem-dados.md` §3.9.4, `docs/status.md` §11.1) | ~~Junto com G5 · **antes do piloto** *(22/11/2026)*~~ **No teste com o Studio — observar**, junto do G5 *(26/11/2026)* |
| G26 | ⚠️ **Um mesmo CNPJ pode ter mais de uma subconta?** | **Escolha do gateway (step 2)**, com as 12 perguntas *(15/11/2026)* |
| G27 | **Medir se a vaga declarada bate com a realidade** | Após o piloto |
| G28 | **Medir se a van atribuída é a que foi de fato** — junto com o **G59** (van escolhida × van que atendeu, *14/11*) | Após o piloto |
| G29 | ⚠️ **Medir a latência Brasil→Ohio no celular do cliente** | Durante o piloto fechado |
| G30 | **Reavaliar plano do Render** | Antes do piloto aberto |
| G31 | ⚠️ **Como consultar o status real de um pagamento** — endpoint, limite, listagem por período. **Sem isso não há reconciliação** | **Escolha do gateway (step 2)**, com as 12 perguntas *(15/11/2026)* |
| **G32** | **Conferir a divergência do ledger contra o extrato do gateway** — se divergir com frequência, o desenho de `docs/arch/financeiro.md` §14.2 está errado, não a conta | **Escolha do gateway (step 2)** — nas primeiras 4 semanas com dinheiro real pelo gateway *(15/11/2026)* |
| G33 | `psycopg[binary]` em produção — a doc do psycopg 3 desaconselha; trocar pelo build sem binário | E4 (deploy) |
| ~~G34~~ | ~~Banco de teste (`test_<dbname>`) não herda `btree_gist` do init script~~ | ✅ **Resolvido em 16/09 (E2.1)** — `agendamentos/migrations/0001_btree_gist.py`, `BtreeGistExtension` antes da primeira exclusion constraint. ⚠️ Toda migration futura com exclusion constraint em outro app (ex.: `ViagemTaxiDog`) declara dependência de `agendamentos/0001_btree_gist`. |
| G35 | ~~Subir o Background Worker do Render (~US$7/mês) e~~ acrescentar a checagem de sinal de vida ao `/health/` — *25/11/2026: na T-021 o worker roda **só local**, e o sinal de vida só é conferido com `PETHUB_WORKER_ATIVO` ligada; o Render pago vai para o **G83** (T-043)* | **Com o motor de notificações — T-021 e T-022** *(15/11/2026: a E5 foi para o step 2; antes: "E5, com a primeira tarefa agendada")* |
| G36 | Subir `SECURE_HSTS_SECONDS` de 3600 para 31536000 e avaliar `includeSubDomains`/`preload` | Depois de ~2 semanas de HTTPS saudável em produção, **antes do oficial** — **T-040** *(15/11/2026; antes: "antes do piloto com tutor real")* |
| G37 | Tirar o `migrate` do `buildCommand` e rodá-lo como passo controlado (`preDeployCommand` ou manual) | **Antes do oficial** *(15/11/2026 — o staging da E5 saiu; o ambiente de demonstração é a T-005, `docs/arch/hospedagem.md` §13.4; antes: "E5, junto com o staging")* |
| G38 | Reavaliar `CompressedManifestStaticFilesStorage` (cache-busting por hash) — hoje o storage é sem manifest, para não acoplar `collectstatic` ao `pytest`. Importa mais com os ~120ms de latência Brasil→EUA (G29) | Antes do piloto aberto |
| G39 | **Mover para o lugar do critério o que diverge dele.** O critério fechou em §4.1.1 *(24/09, E3.x2)*. **(a)** `validar_declaracao_movel` (E2.3) consulta `AtendimentoRegiao` e roda em `ParadaMovel.clean()`/`PadraoParadaMovel.clean()` — vai para o serviço. **(b)** `contas.validar_numero` (E3.x1) é regra da própria linha, sem consulta, e mora no serviço — vai para o `Model.clean()`. Nos dois as portas já estão cobertas — muda o lugar, não o efeito | E4 — o (a) junto com o gerador do roteiro, o primeiro serviço a escrever em `PadraoParadaMovel` |
| G40 | ⚠️ **`_post_clean` é API privada do Django** — os forms do Admin de `ParadaMovel` e `Van` dependem dela para rodar o serviço com o lock. O teste de Admin é o alarme | A cada atualização de versão do Django |
| ~~G41~~ | ~~Varrer o que sobrou de hardcoded contra `nucleo/parametros.py` e limpar as senhas fixas de teste~~ | ✅ **Fechado em 24/09 (E3.x2)** — a varredura não achou regra de negócio fora de `parametro()`. A grade de 30 é estrutura e tem um nome só, `fornecedores.models.MINUTOS_DA_GRADE`. O arredondamento do gerador de matriz (dezena de centavos; múltiplo de 5 min, piso de 5) é **estrutura — legibilidade (`docs/arch/modelagem-dados.md` §3.4.4) —, não regra**, e fica em código. Nenhum teste cria mais usuário com senha. |
| ~~G42~~ | ~~Congelar relógio em teste patchando módulo por nome~~ | ✅ **Fechado em 23/09 (E3)** — a fixture `relogio` mora em `tests/conftest.py` e congela **`nucleo.tempo.timezone.now`**, a fonte: `agora()` e `hoje_parede()` param juntos. É o único lugar do repositório que nomeia o ponto de patch, e `test_nucleo.py::test_fixture_relogio_congela_agora_e_hoje_parede_juntos` recusa a volta ao patch por módulo. |
| ~~G43~~ | ~~Multi-pet espalhado pelo dia~~ | ✅ **Fechado em 23/09** — a regra da contiguidade e a tolerância configurável vivem em `multiplos-pets.md` §3.3, que é a fonte |
| G44 | ⚠️ **A remarcação precisa reconferir a contiguidade** contra os **outros agendamentos da mesma reserva** (`docs/arch/modelagem-dados.md` §3.7.6, `multiplos-pets.md` §3.3). Mover um pet **é criar horário novo** — não vale a dispensa do cancelamento, que só tolera o buraco porque ele **sobra** de uma decisão já tomada | Quando a remarcação for construída |
| ~~G45~~ | ~~**O fixo não tem "horários reserváveis" num serviço só**~~ ✅ **Fechado em 16/11/2026 (T-006)** — `agendamentos/services/horarios_fixo.py`, `horarios_reservaveis_fixo(fornecedor, data, [(pet, servicos)])`: compõe cada pet **na data**, pede os livres com a duração de cada um, filtra pela `janela_de_antecedencia()` e devolve por início **`cabem`** (cada pet que cabe sozinho → `[Só o Thor]`) e **`para_todos`** (todos em paralelo, pela mesma atribuição de `criar_reserva`). Sem profissional no resultado (`docs/arch/modelagem-dados.md` §3.5.6). Só o arranjo **paralelo**; melhor arranjo e "2 de 3" são `docs/arch/roadmap.md` §8.9; o **sequencial no fixo** ficou em aberto — G67, *fechado em 18/11/2026 (T-058): campo `em_sequencia`*. A ponte do aceite virou chamada ao serviço; `tests/test_horarios_fixo.py` prova *"o que se oferece, o checkout aceita"*. Limite da atribuição: G66. *O achado, como era:* (achado no aceite da E3). **(a)** `horarios_livres_fixo` não aplica a antecedência: a grade oferece horário que `criar_reserva` recusa (§4.18). **(b)** Falta um serviço único que componha **na data** escolhida (R4), peça os horários livres com essa duração e filtre por `janela_de_antecedencia()`. Hoje isso é a ponte do cenário do fixo em `tests/test_aceite_e3.py`. **(c)** Multi-pet no fixo: *"cabem os dois?"* não tem resposta num serviço só. No móvel a resposta é `proxima_vaga.disponiveis` (`docs/arch/modelagem-dados.md` §3.8.8) | **Antes do piloto** *(14/11/2026, telas da E3.5)* — antes valia "E3.5" e, antes ainda, "antes da tela do fornecedor FIXO (onda 2)" |
| G46 | ⚠️ **`validar_van`, `validar_veiculo` e `validar_atendimento_regiao` rodam no `save_model`/`save_formset` do Admin**, não no form — a recusa vira 500 em vez de mensagem no campo. A regra já mora no lugar certo (serviço, §4.1.1); falta a porta. **Correção:** chamar no `clean()` do form — não trava, então `clean()` e não `_post_clean` (§4.1.1), como `FormComDeclaracaoValidada` —, para o erro sair no campo como já sai na `ParadaMovel`. Teste nas duas portas | Antes do onboarding do 1º fornecedor |
| ~~G47~~ | ~~**A regra "a região é ela ou um bairro filho dela" está escrita duas vezes** (ultrareview da E3, 25/09): `busca._cobre_a_cidade` (ORM, endereço do **fixo**) e `reserva._endereco_cai_na` (Python, endereço do **cliente** contra a parada do **móvel**)~~ | ✅ **Fechado em 25/11/2026 (T-010)** — um lugar só em `regioes/services.py`: `regiao_esta_em` (Python) e `q_regiao_esta_em` (`Q`), com a mesma tabela de casos nas duas formas (`tests/test_regiao_esta_em.py`). Chamadores: `busca.cobre_a_cidade` (agora pública), `reserva._conferir_regiao_do_endereco` e `views._sem_grade`, que passou a usar a cidade de `cidade_da_busca` e a cobertura da busca (A9). **`ativa` fica fora da regra**, com quem chama: a busca exige a região do endereço do fixo ativa (G79), `_sem_grade` a cidade ativa, a reserva nada — sem mudança de comportamento. Alvo nulo é `ValueError` nas duas formas |
| ~~G48~~ | ~~`compor_atendimento` não confere aplicabilidade nem `Servico.ativo`~~ | ✅ **Fechado em 29/09 (E3.x5)** — `catalogo.services._celula_do_servico` passou a ler `celulas_oferecidas`, a **mesma regra** de `servicos_oferecidos` (o carrinho) e da aptidão da busca (`docs/arch/modelagem-dados.md` §3.6.2, E3.x4): serviço **bloqueado** (§5.7) ou **desativado** é recusado por `compor_atendimento` e, por ele, por `criar_reserva` — `ReservaInvalida` com mensagem pronta (*"Esse fornecedor não oferece "X" para o Thor."*, a mesma de célula ausente), **antes do primeiro `FOR UPDATE`** (`docs/arch/concorrencia-agenda.md` §10.7). Uma consulta por serviço, como antes: trocou a consulta, não acrescentou outra. O que trava a regra contra o furo voltar é `tests/test_composicao.py::test_o_que_o_carrinho_oferece_e_o_que_a_composicao_aceita` — oito cenários em que `servicos_oferecidos` e `compor_atendimento` têm de responder o mesmo — e o teste do lock em `tests/test_reserva.py`. **Efeitos:** `NAO_OFERECE` pelo wrapper passa a ser recusado em `_celula_do_servico` (o núcleo `compor()` segue recusando, R1); e na **busca com serviços escolhidos**, fornecedor com célula solta de serviço bloqueado ou desativado sai da lista em vez de cotar o que o checkout recusaria. Sem migration. |
| G49 | **`ultima_observacao(pet)` vale em qualquer fornecedor — rever se passa a limitar ao mesmo** (decidido na E3.x4, 29/09). O pré-preenchimento da caixa do carrinho (`catalogo-servicos.md` §6.2) usa a observação mais recente **com texto** do pet, de qualquer status e de qualquer fornecedor. Na onda 1, com um fornecedor só, dá no mesmo. Com vários, a instrução pode ter sido **contextual** (*"tosa bem baixinha"* pedida a um pet shop que faz tosa na máquina, repetida em outro que só faz na tesoura) e vir pré-preenchida onde não faz sentido. O tutor vê e edita o texto antes de enviar, e ele é do próprio tutor — a leitura é pelo cliente e nunca por um fornecedor —, então o custo é confusão, não vazamento. **Correção, se o piloto mostrar o atrito:** filtrar por `agendamento__reserva__fornecedor` no caso do fornecedor com histórico, caindo para qualquer fornecedor só sem histórico ali | **Revisto em 14/11/2026:** **durante o piloto** — com Pet Shop e Pet Móvel juntos na onda 1, já haverá mais de um fornecedor na mesma cidade; o gatilho passa a ser o primeiro relato de texto pré-preenchido fora de contexto. A linha *"Repetido do último atendimento. Confira antes de seguir."* (`docs/arch/telas.md` §17.11.2) reduz o atrito, mas não o elimina. *(Antes: "Onda 2 — quando houver mais de um fornecedor na mesma cidade".)* |
| G50 | **Rever o merge automático** (`claude/orquestracao-e-modelos.md` §10). Merge na `main` é deploy (`autoDeployTrigger: checksPass`) e não há branch protection — quem segura é o CI e a regra do agente. *19/11/2026 (T-061): até o oficial, **merge sem toque nas tarefas `auto`** — o `ask` da tool de merge deu lugar ao **portão do merge** (hook `PreToolUse`, `.claude/hooks/portao-merge.py`), que libera só tarefa `auto` na fila da `origin/main`, com CI verde, `expectedHeadSha` conferido e nada da lista de parada por caminho; no resto pergunta. **O toque volta antes do oficial** (§10.5)*. *Riscos aceitos até o piloto (revisão de segurança da T-061): o `deny` é contornável pelo terminal (`bash -c`, `curl` com token); correção planejada: fine-grained PAT só para as sessões, sem permissão de issues; proteção da `main` no servidor exige GitHub Pro — alternativa gratuita: o `rodar-fila.sh` confere, antes de rodar, se todo commit da `main` veio de PR mergeado → **T-066**, antes do piloto (`claude/orquestracao-e-modelos.md` §4.3)* | **Antes do oficial** *(15/11/2026)* — antes: "antes do piloto" *(14/11)* e "antes do piloto com tutor real" |
| G51 | ⚠️ **O CEP pode chegar ao Sentry por três caminhos** (achado do `revisor-de-seguranca`, 14/11; **não verificado em evento real**). A busca sem cadastro (`docs/arch/modelagem-dados.md` §3.8.7) só protege o CEP **até a nossa borda**; num erro **no mesmo request**, depois de o CEP ter sido digitado, o evento pode levar: **(1) o corpo do POST** (`max_request_body_size="medium"`; `cep` não está na lista padrão de campos escondidos); **(2) o breadcrumb do `http.client`** — a `StdlibIntegration` é padrão e grava a **URL** da chamada ao ViaCEP, cujo **path é o CEP**; **(3) as variáveis locais** das frames (`include_local_variables=True` é o padrão): `cep` em `escolher_regiao`, `consultar_cep`, `resolver_cidade_por_cep`. **O `from None` do cliente do ViaCEP e o `caplog` dos testes não cobrem nenhum dos três.** Correção: `sentry_sdk.init(include_local_variables=False, before_breadcrumb=<descarta o host do ViaCEP>, event_scrubber=EventScrubber(denylist=DEFAULT_DENYLIST + ["cep"]))` — o `denylist` remove por **chave**, não resolve (2) nem (3) sozinho. **Passa pela lista de parada** (`config/settings.py`, `orquestracao` §10.4), por isso **não foi feito junto com a busca**. **Conferir** com um 500 provocado no ambiente de teste, antes de decidir. ✅ **Parte do código feita na e3.5 em 16/11** (`include_local_variables=False`, `max_request_body_size="never"`, `before_breadcrumb` e filtro de `url.full`, com teste e controle positivo). Falta conferir com um evento real no Sentry → **T-005**. *17/11/2026: a rota `/demonstracao/erro/` e o `environment` do Sentry estão prontos (T-005). Falta a Thábata provocar o erro no `pethub-demo` e conferir o evento — `claude/testar-telas.md`.* ✅ ***Conferido em 17/11/2026** no JSON de um evento real do `pethub-demo`:* *o CEP não aparece no corpo (`"data": ""`, `_meta` `!config`), nem nos breadcrumbs (a chamada ao ViaCEP não está lá), nem nas variáveis (frames sem valores).* *O mesmo evento mostrou o IP do visitante nos cabeçalhos do Cloudflare. É o **A22** (`docs/status.md` §12), que foi para a **T-040**.* Riscos residuais **A20** (tracing) e **A21** (texto da exceção) em `docs/status.md` §12 | **Antes do oficial** — **T-040** *(15/11/2026; antes: "antes do piloto com tutor real")* · *16/11/2026: código feito na e3.5; conferência em evento real → T-005* |
| G52 | ⚠️ **`POST /busca/regiao/` é anônimo, sem limite, e segura o worker esperando um terceiro.** O `render.yaml` sobe `gunicorn` **sem `--workers`** (um worker síncrono, salvo `WEB_CONCURRENCY` no painel — **não verificado**) e o `timeout=3` do ViaCEP vale por **operação de socket**, não para o pedido inteiro (o DNS fica de fora). Um script de POSTs simultâneos ocupa o worker e a agenda do dia do fornecedor — a contrapartida do N3 — não abre. **Já mitigado:** só o CEP que a nossa faixa cobre vai ao ViaCEP (`docs/arch/modelagem-dados.md` §3.8.7). **Falta:** rate limit na borda (o repositório não tem throttle em lugar nenhum — **nem no login**, `docs/arch/seguranca-lgpd.md` §16.6) e/ou mais de um worker, e prazo **total** para a consulta. Throttle em Django exige dependência nova ou configuração do Render — **lista de parada** (§10.4). **Mesma pressão:** cada visitante novo grava uma linha em `django_session` e não há `clearsessions` agendado. **E a métrica de demanda reprimida (`docs/arch/roadmap.md` §8.20) fica inflável** *(14/11/2026, revisão de segurança automática)*: com uma cidade sem pet shop guardada na sessão, **cada GET** de `/busca/` grava uma `BuscaSemResultado` — sem conta, um script faz um POST e recarrega à vontade. Não vaza dado (a linha não tem CEP nem quem buscou); o dano é número falso de demanda e tabela crescendo. **Decidido:** não muda o código agora — o conserto é o mesmo rate limit na borda. Gravar só no POST **não serve** (a busca vazia com pet e serviços nasce no GET do filtro); deduplicar por sessão mudaria a semântica de "conta buscas" do `BuscaSemResultado` e fica para quando o relatório do step 2 for desenhado | **Antes do oficial** — **T-041**; `WEB_CONCURRENCY` no painel do Render *(15/11/2026; antes: "antes do piloto com tutor real")* |
| G53 | **Serviço bloqueado ou indisponível para o pet aparece ~~em cinza~~ com o motivo, sem esmaecer** *(decidido em 27/10 · registrado em 14/11 · "sem esmaecer" em 22/11/2026: ícone e texto, sem opacidade — `docs/arch/telas.md` §17.11.2, T-037)* — e o catálogo não tem leitura que devolva isso: `celulas_oferecidas` / `servicos_oferecidos` só trazem o oferecido e **omitem** o resto (`docs/arch/modelagem-dados.md` §3.6.2, E3.x4). O motivo da plataforma vem de `AplicabilidadeServico.motivo`; o do fornecedor é *"não faz para esse perfil"*. **"Nem aparece" vale só para o que não é oferecido em nenhum perfil** (`catalogo-servicos.md` §5, §5.7, §6.2). É leitura nova na camada de serviço — passa pelo "para e pergunta" do `docs/arch/telas.md` §17.3 | **E3.5** — antes da tela do carrinho |
| G54 | **`Pet.sexo` na tela e no texto** *(14/11)*. O campo existe desde a E3.x7 (`docs/arch/modelagem-dados.md` §3.3), mas: **(a)** a tela de cadastro do pet ainda não existe e precisa pedi-lo, **opcional**; **(b)** os *"o {{ pet.nome }}"* fixos dos templates de busca e carrinho não passam pelo filtro `artigo` (tabela em `marca-identidade.md` §5.2.1); **(c)** nos templates da Meta o artigo vai **dentro** da variável (`notificacoes.md` N10), e isso muda o texto submetido | Antes da tela de cadastro do pet e antes de submeter os templates à Meta |
| G55 | **Curar `Regiao` tipo `BAIRRO`** *(14/11)* — o taxi dog entrou na onda 1 e o cartão da busca mostra o bairro (`docs/arch/modelagem-dados.md` §3.8.2, §3.5.5.7, §3.8.6). Sem a curadoria, o taxi dog não tem área e o cartão não tem bairro. A vaga do móvel segue por cidade. ✅ *24/11 (T-009): bairros das três cidades curados só pelo nome. O bairro do endereço vem do texto do ViaCEP, e o desconhecido fica na cidade, contado em `BairroNaoReconhecido` (§3.8.1, revisão de 24/11). Falta o centroide de cada bairro, que é da T-039* | **Antes do piloto** · ✅ curado em 24/11 |
| G56 | ⚠️ **Risco: agendamento novo passar despercebido** *(14/11)*. A contrapartida do N3 (`notificacoes.md` §9.1) foi revista: o destaque deixou de ser "agendamento novo" e passou a ser o selo **"1ª vez"**, que só marca **cliente novo neste pet shop**. Um agendamento novo de cliente que **já foi atendido por este pet shop** entra sem destaque, e o cartão não mostra a hora em que foi feito (`docs/arch/telas.md` §17.11.5). Com o fornecedor sem WhatsApp, é o caso "não vi que entrou" que o N3 queria evitar | **Durante o piloto fechado** — primeiro relato de fornecedor que descobriu agendamento tarde |
| G57 | **O `ResultadoBusca` não diz se o fornecedor oferece taxi dog nem se cobre o bairro do endereço** *(14/11)*. O filtro "Oferece taxi dog" e as linhas *"busca no seu bairro"* / *"Taxi dog fora do seu bairro"* (`docs/arch/modelagem-dados.md` §3.8.6) exigem os dois dados. Pet Shop e Pet Móvel não precisam: filtram por `tipo` | **Antes do piloto** — junto com o taxi dog, que entrou na onda 1 |
| G58 | **Preferência de volta do tutor na `Reserva` (P5)** *(14/11)*. Em reserva com 2+ pets e taxi dog, o carrinho pergunta *"esperar e trazer juntos"* (padrão) × *"trazer cada um quando ficar pronto"* (`multiplos-pets.md` §3.2.2). Falta: **(a)** o campo na `Reserva` (`docs/arch/modelagem-dados.md` §3.6.2) — só faz sentido com taxi dog e 2+ pets; **(b)** a condição dos dois alertas da montagem — teto e P3 — passar a ler a preferência (`docs/arch/modelagem-dados.md` §3.5.4.2); **(c)** a preferência visível no painel de montagem das viagens; **(d)** a pergunta na tela do carrinho — nos mocks está em `carrinho.html` (celular, quadros 9 e 11), `carrinho-tablet-desktop.html`, `taxi-dog.html` e `tutor-agendamentos.html` (H1) (`docs/telas.md`) | **Sessão do taxi dog** (`multiplos-pets.md` §3.2 · `CLAUDE.md`, "Taxi dog") |
| G59 | **Medir no piloto quantas vagas com van escolhida foram atendidas por outra van, e por quê** *(14/11)*. A escolha da vaga é preferência (`docs/arch/modelagem-dados.md` §3.5.5.2); quando a escolhida está ocupada, a reserva vai para outra e o painel mostra *"Previsto · Foi"* (`docs/arch/modelagem-dados.md` §3.5.5.4). Se divergir muito, ou a escolha não serve ao dono, ou a ordem de preferência do `docs/arch/modelagem-dados.md` §3.5.5.10 está errada | **Durante o piloto** — junto com o **G28** |
| G60 | **Validar com advogado antes do oficial** *(nova redação em 22/11/2026; antes: "Política de privacidade e termos de uso — até lá os links ficam fora da tela")*: **(1)** os três documentos — Termos de uso, Termos para pet shops e Política de privacidade; **(2)** a tabela de retenção (inclusive registros de acesso e bloqueio por fraude, `docs/arch/seguranca-lgpd.md` §16.4.1); **(3)** os textos e o e-mail da exclusão; **(4)** a forma do aceite (linha sem caixa); **(5)** o dono aceitando pela empresa; **(6)** a regra do novo aceite e o que ela bloqueia; **(7)** *"Sem custo por enquanto"* (não pode gerar obrigação de gratuidade); **(8)** os textos da pausa e do bloqueio. **As páginas provisórias entram antes do piloto** (`docs/arch/telas.md` §17.11.21, T-078, T-079) | **Antes do oficial** *(15/11/2026; antes: "antes do piloto")* |
| ~~G61~~ | ~~**`ator` e `origem` do pedido de remarcação**~~ (`docs/arch/telas.md` §17.11.11, `cancelamentos.md` §5.5) | ✅ **Decidida em 14/11:** origem própria **`MUDANCA_AGENDA_FORNECEDOR`** (nem CLIENTE nem FORNECEDOR, `docs/arch/modelagem-dados.md` §3.7.4) — estorno integral, **não conta na confiabilidade do fornecedor**, **separada nos relatórios**; remarcar por esse pedido **não consome** as 2 remarcações tardias. **Desbloqueia a tela de Vagas/Horários (E4); as telas não mudam.** Enum no código: **L26** |
| G62 | **O taxi dog no estorno do último pet ativo (P6)** *(14/11)* (`multiplos-pets.md` §3.5.1). O taxi dog segue o último pet ativo: cancelamento parcial não mexe nele; o do último o leva junto, com a mesma retenção (0% · 25% · 50% no não comparecimento; integral se o fornecedor cancelou); "Incluso" (valor 0) não move nada. Falta: **(a)** o estorno do último cancelamento incluir a linha do taxi dog no **recálculo do split** (`docs/arch/modelagem-dados.md` §3.6.7); **(b)** essa linha entrar na **invariante "soma zero"** (`docs/arch/financeiro.md` §14.2). **Teste previsto:** reserva de 2 pets + taxi dog → cancela 1 (o taxi dog fica, sem desconto) → cancela o outro (o taxi dog sai com a mesma retenção desse cancelamento) → soma zero | **Sessão do taxi dog** (`multiplos-pets.md` §3.2 · `CLAUDE.md`, "Taxi dog") — dinheiro → `revisor-financeiro` |
| G63 | ✅ **Decidida em 14/11 — busca do taxi dog não realizada: o tutor não desceu** (`cancelamentos.md` §4.4, `notificacoes.md` §10). Só se marca com prova (`CHEGOU`, *"desça"* enviada, tentativa de contato registrada, tolerância de 15 min vencida) e com motivo; **a reserva não cai na hora** — 15 min para o tutor responder: remarca **sem** taxi dog (taxi dog retido, consome 1 das 2) · remarca **com** taxi dog (**encerra + reserva nova**, sem cobrança avulsa, não consome) · não comparece (50%, prazo do §4.1). Culpa do pet shop = `origem FORNECEDOR`, estorno integral (`docs/arch/modelagem-dados.md` §3.7.4). "Incluso": nada a reter. **Cabe no dinheiro que já existe:** **(a)** *encerrar* é um estorno parcial da reserva original — os serviços voltam ao cliente, o taxi dog é `RETENCAO` ao fornecedor —, o split recalculado do `docs/arch/modelagem-dados.md` §3.6.7 e a soma zero do `docs/arch/financeiro.md` §14.2 fecham **dentro dela**, sem lançamento cruzado; **(b)** a **reserva nova** é uma compra comum, com captura, split e soma zero próprios; **(c)** sobre o taxi dog retido **não há comissão** (`docs/arch/financeiro.md` §14, `cancelamentos.md` §3.1) e a **taxa do gateway sai do fornecedor**, que retém (`docs/arch/financeiro.md` §14.1); **(d)** a reserva nova passa por tudo de sempre — antecedência com taxi dog (`docs/arch/modelagem-dados.md` §3.5.7), vaga, área. **Falta construir:** o registro da **tentativa de contato** na `ParadaTaxiDog` (`docs/arch/modelagem-dados.md` §3.5.4); o **motivo** e a prova no `AgendamentoEvento` (`docs/arch/modelagem-dados.md` §3.7.5), que são a evidência da contestação (24h úteis); o prazo de 15 min da resposta no motor (`docs/arch/motor-notificacoes.md` §15); o carrinho pré-preenchido da reserva nova. **Decidido também em 14/11:** a reserva nova guarda **referência opcional à original** — `Reserva.originada_de`, FK anulável para `Reserva` (`docs/arch/modelagem-dados.md` §3.6.2). **O campo é genérico**, não do taxi dog: serve a qualquer reserva que nasce de outra. É o rastro da contestação e o que deixa contar quantas buscas falhadas viraram reserva nova. **Teste previsto:** reserva com taxi dog → busca não realizada → remarca com taxi dog → a original soma zero com o taxi dog retido e os serviços estornados, e a nova soma zero sozinha | **Sessão do taxi dog** — dinheiro → `revisor-financeiro` |
| G64 | **Comissão: quanto e quando a plataforma começa a cobrar** *(15/11/2026)*. O MVP **não cobra comissão** (§6) — o dinheiro vai por Pix direto ao fornecedor. A referência de 10% e as regras do `docs/arch/financeiro.md` §14 (base sobre o total, nada sobre valor retido) seguem como ponto de partida para o step 2. Decidir junto com o G13 (base do imposto) e com o efeito no Fator R (`custos.md` §5.2.1) | **Antes do oficial** |
| G65 | **Termo de adesão do fornecedor** *(15/11/2026)* — o contrato que o pet shop aceita para entrar na plataforma. Vai ao jurídico junto com a política de privacidade e os termos de uso do tutor (G60). *18/11/2026:* incluir a **obrigação de o pet shop devolver o valor** pela regra de retenção e estorno (`cancelamentos.md`) enquanto o dinheiro estiver fora da plataforma (MVP) — **inclusive quando o tutor pagou e o pet shop cancelou por falta de pagamento** (`docs/arch/modelagem-dados.md` §3.7.3). *19/11/2026:* incluir o **prazo de 24 horas** para essa devolução, pelo Pix (`docs/telas.md`, pendência 5 e pergunta 12) — vale também para a reserva que expirou com o Pix pago depois do prazo (G71) | **Antes do oficial** |
| G66 | **"Cabem os dois?" no fixo segue a ordem de `criar_reserva`, não o melhor emparelhamento** *(16/11/2026, T-006)*. `criar_reserva` atribui os pets por `pk`, cada um ao primeiro profissional livre por ordem de cadastro (`docs/arch/concorrencia-agenda.md` §10.8 D1); `horarios_reservaveis_fixo` simula a **mesma** ordem, para nunca oferecer o que o checkout recusa (§4.18). O custo: com profissionais de janelas diferentes (regra própria, bloqueio) **e** pets de durações diferentes, a resposta pode ser *"não cabem todos"* onde outro emparelhamento caberia — Thor (60 min) pega a Amanda e a Mel (90) ficaria sem, embora Thor com o Rafael resolvesse. A tela oferece `[Só o Thor]` `[Só a Mel]` e outros horários, nunca metade em silêncio. **Trocar os dois** (serviço e `criar_reserva`) por emparelhamento é mexer na atribuição sob lock — decisão, não ajuste. Teste que documenta: `test_para_todos_segue_a_ordem_de_criar_reserva_e_nao_um_arranjo_melhor`. ✅ **Decidido em 18/11/2026 pela Thábata, com o G67 (b):** *"a grade procura a melhor distribuição; o checkout confere o plano escolhido"* — `horarios_reservaveis_fixo` testa ordens e atribuições, no paralelo e na sequência, e devolve um plano (pet, início, profissional); `criar_reserva`, sob lock, valida o plano exato em vez de atribuir por `pk`, e recusa com *"Esse horário acabou de ser ocupado"* se ele não vale mais → **T-060** | **T-060**, antes da T-007 *(18/11/2026; antes: "dado do piloto — só vale a pena se o caso aparecer")* |
| ~~G67~~ | ~~**Sequencial no fixo: a grade oferece, ou não?**~~ ✅ **Fechado em 18/11/2026 (T-058)** — `HorarioReservavel.em_sequencia`: a partir de cada início, os pets **na ordem dos `pedidos`** (a do carrinho), um logo depois do outro, como `PetNaSequencia(pet, inicio)`; `()` se não cabe ou com um pet só. Os intervalos ficam encostados e disjuntos, então o que `criar_reserva` já inseriu para os anteriores nunca ocupa o seguinte: ela aceita a sequência **se e só se** cada pet tem um profissional livre no início dele e todos os inícios estão na janela (a antecedência mínima morde o primeiro; a máxima, o último). `criar_reserva` **não mudou** (G66 intacto). ⚠️ "Mesmo recurso" (`docs/arch/modelagem-dados.md` §3.1) é o que acontece no Pet Shop de um banhista; com mais de um, cada pet fica com o primeiro livre de `criar_reserva`, que pode não ser o mesmo — exigir o mesmo seria mexer na atribuição sob lock (G66), e o tutor não vê o profissional (`docs/arch/modelagem-dados.md` §3.5.6). Melhor ordem, misto e "2 de 3" seguem `docs/arch/roadmap.md` §8.9. ✅ **(b) revisto em 18/11/2026 pela Thábata, com o G66:** a ordem do carrinho deixa de ser a regra — *"a grade procura a melhor distribuição; o checkout confere o plano escolhido"* (**T-060**). A melhor ordem e a melhor atribuição no Pet Shop entram no MVP; misto e "2 de 3" seguem `docs/arch/roadmap.md` §8.9. Testes em `tests/test_horarios_fixo.py` (inclusive a varredura *"oferece ⇔ o checkout aceita"*). *O achado, como era:* *(16/11/2026, achado do `revisor-de-agenda` na T-006)*. `multiplos-pets.md` §3.1 decidiu que **os dois arranjos valem no MVP**, e `criar_reserva` aceita o sequencial (Thor às 14h e Mel às 15h com o mesmo banhista, contíguos pelo §3.3). Mas `horarios_reservaveis_fixo` responde *"cabem os dois?"* **só em paralelo** — o mesmo recorte do móvel, onde o sequencial entre paradas foi para o `docs/arch/roadmap.md` §8.9 (`docs/arch/telas.md` §17.10, com a Thábata). **No fixo esse recorte não foi decidido.** Consequência concreta: num Pet Shop de **um banhista só** (o caso comum do fixo informal), `para_todos` nunca é verdadeiro — o tutor de dois pets só vê `[Só o Thor]` `[Só a Mel]` e não consegue os dois numa reserva pela tela. Opções: **(a)** manter só paralelo e registrar em §3.1 que o sequencial do fixo também é `docs/arch/roadmap.md` §8.9; **(b)** oferecer o sequencial na ordem do carrinho a partir do início escolhido (*"14h Thor, 15h Mel"*) — leitura nova no serviço, sem procurar a melhor ordem. ✅ **Decidido em 16/11/2026: a grade do fixo oferece o sequencial** (`multiplos-pets.md` §3.1) → **T-058** | **Antes da T-007** — decisão da Thábata (lista de parada, item 5) |
| G68 | ⚠️ **Confirmação manual do Pix no MVP** *(18/11/2026)*: se o dono esquecer de tocar *"Recebi o Pix"*, o tutor que pagou fica como *"Pagamento pendente"* (`docs/arch/modelagem-dados.md` §3.7.3). Risco registrado, sem decisão. *19/11/2026:* com o prazo de 20 min, o esquecimento agora **expira a reserva** — o risco passa a ser também o G71 | **Teste com o Studio** — observar |
| G69 | **Crédito no app em vez de devolução** *(19/11/2026, `docs/telas.md` pergunta 12)*. No MVP a devolução é só pelo Pix, feita pelo pet shop em até 24 horas. No step 2, com o gateway, decidir o formato — **crédito com o pet shop** ou **saldo na plataforma** — **depois de ver as exigências legais** (regulação de pagamentos: saldo guardado pela plataforma pode caracterizar conta de pagamento, `custos.md` §5.3) (`docs/arch/roadmap.md` §8.14) | **Escolha do gateway (step 2)** |
| G70 | **Frases de marca do "Criar conta" são provisórias** *(19/11/2026)*. A frase grande da tela de criar conta (desktop) varia a cada visita entre cinco (`marca-identidade.md` §6.9); saiu *"Banho e tosa sem ligar para ninguém."*. Melhorar com o branding definitivo | **Antes do oficial**, com o nome e o slogan (G16) |
| G71 | ⚠️ **Pix pago depois da expiração de 20 min** *(19/11/2026, `docs/telas.md` pergunta 12)*: a reserva já expirou, o horário ficou livre e **quem devolve é o pet shop** (pelo Pix, em até 24 h — G65). A tela de *"Reserva expirada"* diz *"Se você já fez o Pix, fale com o {pet shop}."* (`docs/arch/modelagem-dados.md` §3.7.3). Risco registrado, sem decisão | **Teste com o Studio** — observar, junto do **G68** |
| G72 | **Escolher a fonte de consulta de CNPJ** *(22/11/2026, `docs/arch/roadmap.md` §8.23)* — comparar APIs gratuitas (limite, estabilidade) e pagas (custo); se a consulta falhar, volta para a conferência manual, nunca trava o cadastro | **Início do step 2** |
| G73 | **Tela da fila de curadoria de bairros no back-office** *(24/11/2026, T-009)* — `BairroNaoReconhecido` só aparece no Django Admin, onde dá para apagar mas não criar nem editar. Nenhuma tarefa constrói a tela; o candidato natural é o back-office (T-072/T-073). Falta decidir se entra no MVP ou se o Admin basta no teste | **Ao planejar a T-072/T-073** |
| G74 | **CEP de rua vizinha para cair num bairro do taxi dog** *(24/11/2026, revisão de segurança da T-009)* — o tutor não forja o bairro pelo texto, mas pode digitar o CEP de outra rua, que cai num bairro coberto. Risco que sobra, sem correção no sistema: o motorista descobre na hora da busca. Medir quantas buscas encontram endereço que não bate com o CEP | **Durante o teste do Studio** |
| G75 | **Apelido ou bairro curado depois pode colidir com outro nome da mesma cidade** *(24/11/2026, revisão de código da T-009)* — depois de normalizado (sem acento, sem caixa), um apelido novo pode bater com outro bairro. O casamento devolve o primeiro, em silêncio. O teste só confere o dado semeado. Correção: validação no Admin da `Regiao`/`RegiaoApelido` que recusa o nome normalizado repetido na cidade | **Antes de a curadoria criar o primeiro bairro ou apelido** |
| G76 | **`seed_demo` com rede consulta o ViaCEP** *(24/11/2026, revisões de testes e de código da T-009)* — fora do pytest, o seed grava os nomes fictícios que não casam na fila `BairroNaoReconhecido` da demonstração, e cada execução soma de novo. As chamadas (até 3 s cada) acontecem dentro da transação única do seed. Decidir se o seed passa um ViaCEP falso ou a região já resolvida | **Antes de montar o ambiente da demonstração (T-043)** |
| G77 | **A contagem da fila são duas operações, sem teste de concorrência** *(24/11/2026, revisão de código da T-009)* — `get_or_create` e depois `update(F)`. Se o processo morrer entre as duas, fica uma linha com `contagem = 0`. O incremento em si é atômico no banco. Um upsert numa instrução só (`INSERT … ON CONFLICT DO UPDATE`) resolveria. Dentro da transação de quem chama, o `update` segura o lock da linha até o commit (risco teórico de ordem de lock, sem caminho real hoje) | **Se aparecer linha com contagem 0, ou na tela do G73** |
| G78 | **Endereço já gravado não é reclassificado depois da curadoria** *(24/11/2026, T-009)* — a região é classificada no cadastro (§4.7). O bairro criado a partir da fila só vale para os endereços gravados dali em diante; o do fornecedor só é resolvido de novo quando o CEP muda. Não há caminho para reprocessar (`docs/arch/modelagem-dados.md` §3.8.2) | **Quando a curadoria criar o primeiro bairro a partir da fila** |
| G79 | **Desativar um bairro tira da busca o Pet Shop gravado nele** *(24/11/2026, T-009)* — `busca.cobre_a_cidade` (`_cobre_a_cidade` até a T-010) não aceita bairro inativo (`test_fixo_em_bairro_inativo_nao_aparece`). O Pet Shop some até o próximo save com mudança de CEP, que agora é o único que resolve de novo (G78). ~~Decidir se desativar exige reclassificar antes~~ ✅ **Decidido em 25/11/2026 — bairro em uso nunca é desativado.** "Em uso" = algum endereço de tutor, endereço de fornecedor ou área de taxi dog (`AtendimentoRegiao` `TAXI_DOG`) aponta para ele; a desativação é **recusada com o motivo**. Nome errado, duplicado ou aposentado se corrige por **apelido** (`RegiaoApelido`), nunca desativando. **Descartado:** reclassificar automaticamente ao desativar — mexeria em endereço e reserva sem ninguém olhar (G78). Implementação **junto da tela de curadoria (G73)** (`docs/arch/modelagem-dados.md` §3.8.2) | **Antes de a curadoria desativar o primeiro bairro** |
| G80 | **Consulta ao ViaCEP dentro da transação de quem grava** *(24/11/2026, revisão de segurança da T-009)* — no Admin, o `changeform_view` abre a transação, e a consulta (até 3 s por operação de socket, DNS sem prazo — G52) acontece com ela aberta quando o CEP muda. No `EmpresaAdmin`, as unidades são consultadas em série. Quando o checkout ou Minha conta chamarem `criar_endereco`, resolver a região **antes** de abrir qualquer `atomic` | **T-062** |
| G81 | **Reverso da `regioes` 0004 só vale antes do uso** *(24/11/2026, revisão de código da T-009)* — apaga por nome: com endereço, fornecedor ou reserva num bairro, o PROTECT recusa; apelido e faixa ligados caem junto (CASCADE); um bairro criado à mão com o mesmo nome também sai. O ida usa `bulk_create` sem `ignore_conflicts` e quebra se o bairro já existir. Está escrito na migration | **Se algum dia for preciso reverter a 0004** |
| G82 | **Domínio de e-mail próprio da marca** *(25/11/2026)* — no desenvolvimento, o e-mail sai pelo Resend Free sem domínio (`onboarding@resend.dev`, só para a conta da Thábata — T-080); a entrega a terceiros no teste é decidida na T-043 entre três opções sem custo (sem domínio, com aviso por WhatsApp e troca de senha pelo back-office · SMTP de um Gmail com senha de app · subdomínio de `studiopetmovel.com.br` no Resend). Qualquer uma é provisória: o oficial manda e-mail do domínio da marca, que depende do nome fechado (`marca-identidade.md` §1) | **Antes do oficial** |
| G83 | **Worker no teste** *(25/11/2026)* — até o teste o worker roda só local (T-021). No teste: o computador da Thábata rodando o worker apontado para o banco da demonstração, nos horários do teste (grátis), **ou** Background Worker pago no Render. Nada é pago antes | **T-043** — decidir na hora |
| G84 | **Taxi dog cobrado de novo quando o tutor divide os pets em duas reservas** *(25/11/2026, `docs/telas.md` pendência 33 item b)* — depois de um *"{hora} só {o pet}"*, cada reserva tem o seu taxi dog e cobra pela regra de sempre (*"Incluso"* continua incluso), **sem desconto entre reservas**, mesmo que os pets acabem na mesma viagem (quem monta é o dono). O tutor pode achar que pagou duas vezes pela mesma ida. Sem mudança no MVP (T-013) | **Teste com o Pet Shop fixo dos colegas** — observar se gera reclamação |
 
---
 
## 11. Agenda de decisões
 
1. ✅ **Stack** — 24/08/2026
2. ✅ **Modelagem de dados** — 27/08, ampliada até 07/09 (`docs/arch/modelagem-dados.md` §3.1 a §3.9)
3. ✅ **Concorrência e integridade da agenda** — 27/08, ampliada em 29 e 30/08 (`docs/arch/concorrencia-agenda.md` §10)
4. ✅ **Modelo financeiro** — **07/09/2026, `docs/arch/financeiro.md` §14**
5. ⬜ **Gateway de pagamento** — ⚠️ **não fecha por decisão nossa**: depende das 12
   perguntas de `docs/arch/roadmap.md` §9.3 respondidas por escrito. ✅ **Revisto em 15/11/2026: step 2** — o MVP não
   tem gateway (§6)
6. ✅ **Motor de notificações** — **07/09/2026, `docs/arch/motor-notificacoes.md` §15**
7. ✅ **Hospedagem, ambientes e observabilidade** — 31/08/2026, `docs/arch/hospedagem.md` §13
8. ✅ **Segurança, isolamento e LGPD** — **07/09/2026, `docs/arch/seguranca-lgpd.md` §16**
9. ✅ **Etapas de construção** — E0 a E7, no vocabulário do topo
10. ✅ **Estratégia de uso do Claude Code** — §12 · aberturas da E2 em 16/09 (`docs/arch/concorrencia-agenda.md` §10.8)
---
 
## 12. Protocolo: onde decidir, onde construir ✅ *fechado em 29/08/2026*
 
| Onde | O quê |
|---|---|
| **App do Claude / Cowork** | decidir · comparar trade-off · pesquisar preço e norma · escrever e revisar `docs/*.md` · priorizar |
| **Claude Code (terminal)** | **tudo que toca arquivo do repositório** |
 
**Se o resultado é um arquivo versionado no Git, é Claude Code.** Se é uma decisão, é
conversa. **A decisão fechada vira parágrafo em `docs/` antes de virar código.**
 
> ⚠️ **A conversa de 30/08 é o melhor argumento a favor dessa regra.** O desenho da agenda
> do móvel mudou **três vezes** numa hora. Se a primeira versão tivesse virado migration,
> seriam duas migrations de correção e uma tabela com campo morto.
 
### 12.1 Disciplina de sessão
 
- **Uma tarefa = uma sessão = um commit revisável.** `/clear` entre tarefas.
- **Plan mode antes de executar.**
- **Nunca aceitar migration sem ler.**
- **Subagente só onde há julgamento** — configuração com teste objetivo não se beneficia, e
  cada subagente reconstrói o contexto do zero. *(Aprendido na E0: dois subagentes de
  exploração num item de seis arquivos estouraram o limite de sessão.)*
- **Avaliar o Max** na segunda vez que bater o teto com trabalho esperando.
### 12.2 O que construir no `.claude/` do repositório
 
| O quê | Faz | Quando |
|---|---|---|
| **Skill `nova-entidade`** | UUID público, UTC, snapshot onde §4.7 manda, três estados onde §4.9 manda | **E1** |
| **Skill `guarda-de-escopo`** | responde se a tarefa é onda 1, onda 2 ou step 2, **citando o documento** | **E1** |

> ⚠️ **14/11/2026 — as ondas mudaram** (topo deste documento, `docs/arch/telas.md` §17.11.4): onda 1 = Pet Móvel,
> Pet Shop e taxi dog; onda 2 = distância em km, ordenação, geolocalização e avaliação na busca;
> curadoria de bairro antes do piloto. O `guarda-de-escopo` (hoje um **subagente**,
> `.claude/agents/guarda-de-escopo.md`) trazia a definição antiga escrita no próprio arquivo —
> *onda 1 = só o móvel; onda 2 = taxi dog, fixo, distância e ordenação* — e foi **atualizado em
> 14/11/2026**, passando a ler também o `docs/arch/telas.md` §17.11.4.
| **Subagente `revisor-financeiro`** | revisa mudança que toca dinheiro contra `docs/arch/financeiro.md` §14 inteiro — invariante soma zero, idempotência, reconciliação | **antes de E5** |
 
> ⚠️ **Corrigido em 10/09/2026: o hook de pre-commit não é `.claude/`, é git
> hook versionado (`.githooks/`).** Hook em `.claude/` só intercepta commit
> feito pelo Claude Code — commit direto no terminal passaria direto. Git
> hook cumpre "barra commit vermelho" dos dois lados. Setup e limitações em
> `claude/ambiente-desenvolvimento.md`.
>
> *(24/09/2026, E3.x2)* O hook roda **grep de segredo → `ruff check` → `pytest`**, e o CI
> roda `ruff check` antes do `pytest`. O ruff é só `E9` + `F` — erro real, sem isort e
> sem formatter.
 
### 12.3 O que fazer no Claude Code **primeiro** — ✅ **E0 FECHADA EM 11/09/2026**
 
1. ✅ `docker-compose.yml` com Postgres 16 e `btree_gist` — validado: 16.15, `\dx` lista a extensão.
2. ✅ `django-admin startproject`, 9 apps, `<app>/services.py` desde o primeiro commit, `contas.Usuario` antes do primeiro `migrate`.
3. ✅ Tailwind v4 via CLI + HTMX estático — `docs/arch/hospedagem.md` §13.9.
4. ✅ `pytest` + testes que guardam decisão + GitHub Actions — verde no primeiro run.
5. ✅ **Deploy do esqueleto: web + `/health/`** — `docs/arch/hospedagem.md` §13. *(Worker adiado para a E5, G35.)*
6. ✅ Hook de pre-commit — git hook em `.githooks/`, testado nos dois sentidos.
**Nada de modelo de dados ainda** — E1 começa quando E0 estiver verde no CI e no ar.
**Os dois requisitos foram cumpridos em 11/09/2026.**
