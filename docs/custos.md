# Pet Hub — Custo do app
 
> **Data:** 26/08/2026 · **Revisado:** 31/08/2026 — worker separado, região, e a **linha do
> tempo do custo** (§0.4) · **09/09/2026** — quem absorve a taxa do gateway deixou de ser
> pendência (§0.3, §2.3, §6, Apêndice A) · **25/09/2026** — ⚠️ **correção: o worker entra na
> E5, não na E4** (§0.4, §0.5, §1.1)
>
> ✅ **Revisto em 15/11/2026 — ver `architecture.md` §6.** No MVP **não há gateway nem
> comissão** (Pix direto ao fornecedor); a E5 foi para o **step 2**, e com ela o escrow, o Neon
> pago por dinheiro real e a taxa por transação. O worker sobe **com o motor de notificações**.
> **Os números deste documento não foram refeitos** — ele está parado desde 25/09
> (`docs/status.md` §11, item 7).
> **Câmbio usado:** US$ 1,00 = **R$ 5,14**
>
> **Escopo:** quanto custa manter a plataforma no ar. Infraestrutura, gateway, mensageria,
> desenvolvimento e obrigações legais, separados em **step 1 (MVP)** e **step 2**.
>
> **Fora de escopo:** receita, lucro, take rate e precificação. O que já foi levantado
> sobre isso está parado no **Apêndice A**.
>
> ⚠️ **Como ler os números:** cada valor está marcado como **público** (tabela publicada
> pelo fornecedor), **oficial** (gov.br, BACEN, INPI, ANPD), **estimativa** (fonte
> secundária ou premissa) ou **sob consulta** (o fornecedor não publica).
>
> Preço de nuvem muda. **Reconferir antes de contratar** — gatilho **G4**.
 
---
 
## 0. Resumo
 
### 0.1 Despesa fixa mensal — **regime de operação**
 
Isto é o custo **depois que o app estiver operando com dinheiro real**. Antes disso é bem
menos — ver §0.4.
 
| Item | Step 1 — 5 pet shops | Step 2 — 50 pet shops |
|---|---|---|
| Aplicação — Render Web Service | 35,98 | 128,50 |
| **Worker — Render Background Worker** ⚠️ | **35,98** | **35,98** |
| Banco — Neon Launch (PITR 7 dias) | 61,68 | 128,50 |
| Imagens — Cloudflare R2 | 0,00 | 15,42 |
| E-mail — Resend | 0,00 | 102,80 |
| Erros — Sentry | 0,00 | 133,64 |
| **Gateway — mensalidade do escrow** ⚠️ *step 2 desde 15/11 — no MVP, 0* | **149,40** | **594,90** |
| Contabilidade online | 180,00 | 225,00 |
| Domínio `.com.br` | 3,33 | 3,33 |
| Claude (Pro no step 1, Max 5x no step 2) | 102,80 | 514,00 |
| **TOTAL** | **R$ 569,17** | **R$ 1.882,07** |
 
> ⚠️ **O worker entrou em 31/08 e não estava na conta.** O motor de tempo
> (`docs/arch/concorrencia-agenda.md` §10.4) — expirar pagamento, disparar a régua, fechar repasse — roda num
> **processo separado do web**. No Render é um serviço à parte, e **Background Worker não
> tem plano gratuito** (Web Service tem). São +US$ 7/mês.
>
> Foi decidido **não** rodar os dois no mesmo container: economizaria R$ 36 e custaria caro
> no primeiro incidente (`docs/arch/hospedagem.md` §13.2).
 
### 0.2 Despesa única
 
| Item | R$ | Quando |
|---|---|---|
| Abertura de ME (Junta + alvará + certificado digital) | 400 – 2.500 | **⚠️ evitável no início** — §5.2.1 |
| **Registro de marca no INPI** (taxa oficial, ME, 1 classe) | **555** | assim que o nome fechar — leva 18 a 34 meses (§5.4) |
| Busca de anterioridade no INPI | **0** | **agora** |
| Apple Developer Program | ~509/ano (US$ 99) | step 2 |
| Google Play Developer | ~129 (US$ 25, taxa única) | step 2 |
 
### 0.3 Despesa variável — por agendamento
 
| Item | Valor |
|---|---|
| **WhatsApp** | R$ 0,14 (sem taxi dog) a R$ 0,25 (com) |
| **Simples Nacional** | 15,5% ⚠️ — mas sobre **qual base**? É a pendência **G13** (§5.1) |
| Taxa do gateway (MDR) ⚠️ *step 2 desde 15/11 — no MVP o Pix vai direto ao pet shop, sem taxa* | R$ 1,99 (Pix) a R$ 9,16 (cartão, ticket R$ 290) — ✅ **quem absorve está decidido**: o **fornecedor**, em linha separada do extrato; a **plataforma** só absorve quando ninguém retém valor da reserva. `docs/arch/financeiro.md` §14.1 |
 
> ✅ **Fechado em 07/09/2026.** A taxa **só vira despesa da Pet Hub** nos desfechos em que
> ninguém retém dinheiro: cancelamento ou remarcação com **mais de 4h**, cancelamento
> **pelo fornecedor** e recusa por atraso. No atendimento normal e em todo desfecho com
> retenção, quem absorve é o fornecedor. Tabela completa por desfecho em
> `docs/arch/modelagem-dados.md` §3.6.7 e `cancelamentos.md` §3.
 
### 0.4 ⚠️ Quando cada custo começa — **o desenvolvimento é quase todo de graça**
 
A pergunta certa não é *"quanto custa por mês"*, é *"a partir de quando"*. **O custo segue
o dinheiro:** enquanto não existe pagamento real, quase tudo roda em plano gratuito.

> ✅ **Revisto em 25/11/2026 — nada é pago antes do teste.** **O worker roda só local** até o
> teste (T-021), sem Background Worker no Render; o `/health/` só confere o sinal de vida onde a
> variável `PETHUB_WORKER_ATIVO` está ligada (`docs/arch/hospedagem.md` §13.5). **A decisão de
> pagar fica para a T-043**, no início do teste: worker (máquina local apontada à demonstração ×
> Render pago, G83), Render que não dorme (G30) e e-mail a terceiros (G82, opções sem custo). As
> fases da tabela abaixo (E4 ~R$ 142, E5 ~R$ 569) são a estimativa antiga, mantida como
> referência.
 
| Fase | O que já está pago | R$/mês |
|---|---|---|
| **E0 → E3.5** — fundação, cadastros, agenda, busca, **telas** | Claude Pro *(já existe)* · Render Web **Free** · Neon **Free** · Sentry, R2, Resend **Free** · GitHub Actions **Free** | **~R$ 103** |
| **E4** — o pai começa a operar de verdade | ⬆️ **Render Starter** (o Free hiberna) · domínio | **~R$ 142** |
| **E5** — dinheiro *(step 2 desde 15/11/2026 — ver `architecture.md` §6; o worker sobe antes, com o motor de notificações, e o G1 fica antes do oficial)* | ⬆️ **worker** sobe · **Neon Launch** (G1) · **escrow do gateway** | **~R$ 569** |
| **E6 → E7** | nada novo · WhatsApp entra como custo por mensagem | **~R$ 569** |
 
> ⚠️ **Correção de 25/09/2026 — o worker saiu da E4.** Esta tabela dizia que o Background
> Worker subia na E4, o que colocava a E4 em ~R$ 178. **A decisão de 10/09 mudou isso:**
> *"na E0 sobe só o WEB — worker entra na E5 com a primeira tarefa agendada"*
> (`architecture.md` §7).
>
> **Consequência: a E4 custa ~R$ 142, não R$ 178.** Os R$ 36 do worker andaram uma etapa
> para a frente, e a E3.5 (telas) não acrescenta custo nenhum — é template sobre serviço que
> já existe, tudo em plano gratuito.
 
**O que dá para adiar, e até quando:**
 
| Item | Grátis até | Por que aí não dá mais |
|---|---|---|
| **Ambiente de demonstração** *(17/11/2026, T-005)* | **o início do teste do MVP** | `pethub-demo` no Render **Free** + branch `demonstracao` do Neon (dentro do Free) = **R$ 0**. Quando o teste começar, sobe para **Starter (US$ 7)**, porque colega esperando ~50 s na primeira visita não é teste de produto (G30) |
| **Render Web Service** | E3.5 | o plano Free **hiberna** — a primeira visita depois da inatividade demora. Aceitável enquanto só você usa; inaceitável com cliente do seu pai agendando |
| **Worker** | **E4** | ⚠️ **não tem plano gratuito no Render.** Até a E4 ele roda **na sua máquina**; sobe na **E5**, com a primeira tarefa agendada de verdade — expirar pagamento |
| **Neon** | E4 | **G1** — o Free guarda 6 h de histórico. Enquanto não há dinheiro real, perder o banco é irritante; com dinheiro real, é inaceitável |
| **Gateway (escrow)** | E4 | o sandbox é gratuito. A mensalidade começa quando contrata, na E5 |
| **Domínio** | E3.5 | o Render dá um `.onrender.com`. Serve para você e para testar com 5 clientes; não serve para o piloto |
| **WhatsApp** | — | a conta é gratuita; paga-se **por mensagem**, e no volume de teste é centavos |
 
> **Resumo em uma frase:** até a E4 você paga **o que já paga hoje** (Claude), mais no
> máximo R$ 40 de domínio. **A conta só vira R$ 569 quando entra dinheiro de verdade** — e
> aí ela já tem receita do outro lado.
 
### 0.5 O primeiro ano
 
Depende de quando a E5 chega. Com a E5 começando por volta do quarto mês:
 
```
E0–E3.5 ~4 meses × R$ 103   =   R$   412
E4      ~1 mês  × R$ 142    =   R$   142
E5–E7   ~7 meses × R$ 569   =   R$ 3.983
                                ─────────
despesa fixa no 1º ano          R$ 4.537
+ marca no INPI                 R$   555
                                ─────────
                                R$ 5.092
```
 
**Em regime**, os 12 meses seguintes são **R$ 6.830**.
 
Mais WhatsApp e imposto, que só existem se houver agendamento. E **sem abertura de ME**, se
o piloto rodar no CNPJ atual (§5.2.1).
 
### 0.6 ⚠️ O que não é custo
 
O dinheiro que vai para o pet shop **não é despesa da Pet Hub**. Numa reserva de R$ 290,
os R$ 261 do fornecedor não são custo nem receita — e **nem passam pela conta da
plataforma**: caem direto na subconta dele dentro do gateway (`docs/arch/roadmap.md` §9.3).
 
Num mês de piloto com 300 agendamentos, isso são **R$ 78.300** que não entram em conta
nenhuma deste documento.
 
### 0.7 A leitura
 
**O custo fixo é pequeno e previsível.** R$ 569/mês em regime, e a infraestrutura de
verdade — app, worker, banco, storage, e-mail, monitoramento — é só **R$ 134** disso.
 
**Os itens que pesam não são técnicos.** São o **escrow do gateway** (R$ 149 a R$ 595) e o
**imposto**. Nenhum dos dois se resolve com engenharia.
 
**Onde não vale economizar:** infraestrutura. Cortar R$ 134/mês é otimizar o que não dói —
e as duas economias tentadoras já foram avaliadas e recusadas: **VPS próprio** (custa
noites) e **worker no mesmo container** (custa o primeiro incidente).
`docs/arch/hospedagem.md` §13.1 e §13.2.
 
---
 
## 1. Infraestrutura
 
### 1.1 Step 1
 
| Item | Escolha | Preço | Tipo |
|---|---|---|---|
| Aplicação | **Render Web Service Starter** — 512 MB, região Virginia | US$ 7/mês | público |
| **Worker** | **Render Background Worker Starter** — 512 MB, mesma região | US$ 7/mês | público |
| Banco | **Neon Launch** — `aws-us-east-1`, PITR até 7 dias, `btree_gist` ok | uso; ~US$ 12/mês estimado | público (modelo) + estimativa (volume) |
| Imagens | **Cloudflare R2** — 10 GB grátis, **egress zero** | US$ 0 | público |
| E-mail | **Resend Free** — 3.000/mês | US$ 0 | público |
| Erros | **Sentry Developer** — 5.000 erros/mês | US$ 0 | público |
| Domínio | `.com.br` no Registro.br | R$ 40/ano | público |
 
**Subtotal:** ~US$ 26/mês ≈ **R$ 134/mês**.
 
> ⚠️ **Free tier existe para Web Service, não para Background Worker.** **Durante E0–E4 o
> worker roda local**; em produção ele é serviço pago desde o primeiro dia em que estiver no
> ar — o que acontece na **E5** (`architecture.md` §7, decisão de 10/09).
 
> ⚠️ **App e banco na mesma região, sempre.** O Render não tem região no Brasil; o Neon
> tem. **Não colocar o banco em São Paulo com o app em Virginia** — cada query cruzaria o
> equador. `docs/arch/hospedagem.md` §13.3.
 
> ⚠️ **O plano gratuito de banco não serve** assim que entrar dinheiro real. Neon Free tem
> **6 horas** de recuperação; Render Postgres Free **não tem backup nenhum**. É o gatilho
> **G1**.
 
**Alternativas conferidas:**
 
| Banco | Preço | PITR | Nota |
|---|---|---|---|
| Neon Launch | uso (compute US$ 0,106/CU-h, storage US$ 0,35/GB) | **7 dias** | ✅ escolhido — **branching** substitui staging até a E5 |
| Render Postgres Basic-256mb | US$ 6/mês | **3 dias** (Hobby) · 7 dias (Pro) | mesma rede do app |
| DigitalOcean Managed PG | US$ 15,15/mês | **7 dias** inclusos | mais caro, mais previsível |
| Supabase Pro + add-on PITR | US$ 25 + **US$ 100** | 7 dias | ❌ o PITR custa 4× o plano |
 
**Todos os quatro suportam `CREATE EXTENSION btree_gist`.**
 
### 1.2 Step 2 — o que muda
 
| Item | Step 1 | Step 2 | Motivo |
|---|---|---|---|
| Aplicação | Render Starter US$ 7 | Render Standard **US$ 25** | 2 GB de RAM, sem hibernação |
| **Worker** | Starter US$ 7 | **Starter US$ 7** | o volume de tarefas não cresce com o número de pet shops |
| Banco | Neon Launch ~US$ 12 | Neon Launch ~US$ 25 | mais compute e storage |
| Imagens | R2 grátis | R2 ~US$ 3 | passa dos 10 GB |
| E-mail | Resend Free | Resend Pro **US$ 20** | passa dos 3.000/mês |
| Erros | Sentry Free | Sentry Team **US$ 26** | 5.000 erros/mês fica curto |
 
**Subtotal step 2:** ~US$ 106/mês ≈ **R$ 545/mês**.
 
> **Crescer é trocar de plano, não de arquitetura** — `docs/arch/hospedagem.md` §13.8.
 
---
 
## 2. Gateway de pagamento
 
> Critérios eliminatórios em `docs/arch/roadmap.md` §9.3. Aqui estão os **preços**.
>
> ✅ **Revisto em 15/11/2026 — o gateway é step 2.** O MVP não tem gateway (Pix direto ao
> fornecedor); a pesquisa abaixo fica como **lista de candidatos**, e o Asaas deixa de ser "o
> primeiro". Ver `architecture.md` §6 e `docs/arch/roadmap.md` §9.3.
 
### 2.1 ⚠️ O maior custo fixo do projeto é o escrow
 
O **Asaas** é o único gateway pesquisado com **escrow de prateleira, preço publicado e KYC
que aceita MEI**. A mensalidade é **despesa da Pet Hub**, não do fornecedor:
 
```
Conta Escrow (Asaas)
  R$ 99,90/mês   na conta principal
+ R$  9,90/mês   por subconta habilitada
```
 
| Pet shops | R$/mês |
|---|---|
| 5 (piloto) | **149,40** |
| 20 | 297,90 |
| 50 | **594,90** |
 
**Maior que toda a infraestrutura junta**, nos dois cenários. E **escala com o número de
fornecedores, não com o faturamento**: pet shop parado custa os mesmos R$ 9,90 de um pet
shop cheio.
 
> **Consequência de produto:** faz sentido **desabilitar a subconta de fornecedor
> inativo**. Não é limpeza de banco — é R$ 9,90/mês por pet shop que não gera nada.
 
### 2.2 ⚠️ Uma restrição que pode travar o piloto
 
O Asaas publica um **limite regulatório inicial** para contas novas: **10 subcontas,
R$ 2.000 por subconta, por 60 dias de avaliação**.
 
Se isso valer no seu caso, um pet shop que faturar R$ 8.000/mês **estoura o teto na
primeira semana**. É o gatilho **G14** — confirmar com o comercial antes de contratar.
 
### 2.3 Taxa por transação — o que é público
 
✅ **Quem absorve a taxa está decidido** (07/09/2026): **o fornecedor**, em linha separada
do extrato dele. A taxa **só é despesa da Pet Hub** nos desfechos em que ninguém retém
valor da reserva — cancelamento ou remarcação com mais de 4h, cancelamento pelo fornecedor
e recusa por atraso. Regra e justificativa em `docs/arch/financeiro.md` §14.1; tabela por desfecho
em `docs/arch/modelagem-dados.md` §3.6.7. Os preços de tabela:
 
| Gateway | Pix | Cartão à vista | Mensalidade | Tipo |
|---|---|---|---|---|
| **Asaas** | **R$ 1,99 fixo** | R$ 0,49 + **2,99%** | R$ 0 | público |
| **Mercado Pago** | **0,99%** | 3,03% (D+30) · 3,79% (D+14) · 4,98% (na hora) | R$ 0 | público (fonte terceira) |
| **Stripe** | 1,19% | 3,99% + R$ 0,39 | Connect: US$ 2/conta ativa/mês | público |
| Celcoin | QR dinâmico R$ 1,50 | 3,49% + R$ 0,69 | — | público |
| ~~Efí~~ | ~~1,19%~~ | ~~3,49%~~ | ~~R$ 0~~ | **eliminado, ver 2.4** |
| Pagar.me · Iugu · Zoop | — | — | — | sob consulta |
 
> ⚠️ **Quase todos negociam.** O preço de tabela é o de balcão; com volume, cai.
 
> ⚠️ **A diferença entre Pix e cartão agora tem dois interessados.** Com o fornecedor
> absorvendo, R$ 1,99 contra R$ 9,16 deixou de ser só margem da plataforma: **o fornecedor
> passa a querer o Pix tanto quanto ela** (`docs/arch/financeiro.md` §14.1).
 
> **O sandbox é gratuito** — dá para desenvolver e testar toda a E5 antes de a mensalidade
> começar.
 
### 2.4 O que a pesquisa eliminou
 
**Efí (ex-Gerencianet) está fora.** É o mais barato da lista, mas a documentação diz
textualmente que **não é possível estornar cobrança já repassada via split**. Isso derruba
na **pergunta eliminatória 3**, e cancelamento é o caso central do produto.
 
**Pagar.me** libera split **só para cliente PSP** — não é auto-serviço.
**Iugu, Zoop e Take Blip** não publicam preço.
 
### 2.5 Step 2
 
- **Negociar taxa** com volume.
- **Cobrança recorrente** (roadmap 8.5) exige **cartão tokenizado ou Pix Automático** —
  preço não encontrado publicamente na maioria dos gateways.
---
 
## 3. WhatsApp
 
### 3.1 Preço por mensagem
 
A Meta cobra **por mensagem entregue** desde 01/07/2025 — o modelo antigo, por conversa de
24 horas, está descontinuado. O preço varia por **categoria do template** e **país do
destinatário**.
 
| Categoria | Preço Brasil | Confiança |
|---|---|---|
| **Utility** (a régua M1–M4) | **US$ 0,0068** ≈ R$ 0,035 | média-alta — 3 fontes secundárias |
| Authentication | US$ 0,0068 a 0,0315 | **conflito entre fontes** |
| Marketing | US$ 0,0625 ≈ R$ 0,32 | alta — 4 fontes |
| **Service** (resposta livre na janela de 24h) | **grátis até 30/09/2026** | alta |
 
> ⚠️ Não consegui abrir o **CSV oficial da Meta** — o CDN bloqueou. Os números vêm de
> fontes secundárias. **Conferir no rate card oficial antes de fechar orçamento** (G7).
 
**Custo por reserva:**
 
```
sem taxi dog:  4 × R$ 0,035  ≈  R$ 0,14
com taxi dog:  7 × R$ 0,035  ≈  R$ 0,25
```
 
> **Durante o desenvolvimento isso é irrelevante** — algumas dezenas de mensagens de teste
> custam centavos. A conta da WhatsApp Business em si é gratuita.
 
### 3.2 ⚠️ 1º de outubro de 2026 — o preço sobe
 
Duas gratuidades acabam nessa data:
 
1. **Mensagens de serviço deixam de ser gratuitas** — toda resposta livre dentro da janela
   de 24h passa a ser cobrada, **sem franquia e sem desconto por volume**.
2. **Templates de utilidade dentro da janela de atendimento voltam a ser cobrados.**
A estimativa citada para o Brasil é **~US$ 0,0268 por mensagem de serviço** — quase 4× o
utility de hoje. **A Meta prometeu publicar os preços por país até 01/09/2026** —
gatilho **G15**.
 
**Impacto no Pet Hub:** a régua atual é toda de **template utility**, que já é pago — o
impacto direto é pequeno. O risco é o produto passar a **conversar** com o cliente pelo
WhatsApp.
 
> **Decisão derivada:** manter o WhatsApp como **canal de notificação, não de
> atendimento**. Dúvida e suporte ficam dentro do app.
 
### 3.3 BSP: precisa?
 
`CLAUDE.md` diz **Cloud API da Meta direto, sem BSP no MVP**. A pesquisa sustenta:
 
| Opção | Custo |
|---|---|
| **Meta Cloud API direto** | só a tarifa por mensagem |
| 360dialog | **sem markup**, €49/mês por número |
| Twilio | +US$ 0,005/msg — **dobra** o custo de um utility de US$ 0,0068 |
| Zenvia · Take Blip | R$ 600–2.500/mês de plataforma |
 
⚠️ Desde ~set/2025 a Meta bloqueia mensageria *cross-country* envolvendo o Brasil. Na
prática o Pet Hub precisa de **WABA com número brasileiro**. Fonte secundária — confirmar
ao criar a conta (G2).
 
### 3.4 Step 2
 
- **Push nativo via Firebase Cloud Messaging: gratuito**, sem limite de mensagens. Quando
  o app nativo existir, **o push substitui parte da régua** e o custo de WhatsApp cai.
- **SMS não vale como canal**: Twilio cobra US$ 0,0599 por SMS no Brasil — **~9× uma
  mensagem de utility**. Zenvia é mais competitiva (R$ 0,07–0,10) mas ainda 2–3× o
  WhatsApp. **Só como último recurso.**
---
 
## 4. Desenvolvimento
 
| Item | Step 1 | Step 2 |
|---|---|---|
| **Claude Pro** | **US$ 20/mês** ≈ R$ 103 | — |
| **Claude Max 5x** | — | US$ 100/mês ≈ R$ 514 |
| Apple Developer Program | — | **US$ 99/ano** |
| Google Play Developer | — | **US$ 25**, taxa única |
| Firebase Cloud Messaging | — | **grátis** |
| GitHub + Actions (repositório privado) | **grátis** | grátis |
| Docker + Postgres local | **grátis** | grátis |
 
**Sobre o plano:** o Pro dá uma janela móvel de 5 horas mais um limite semanal,
compartilhado entre o app e o Claude Code. Estimativas independentes falam em ~10–45
prompts por janela e ~40–80h semanais de Sonnet — **acima de 10–15h/semana de trabalho real
fora do horário CLT**. O Max só se passar a bater no teto com frequência ou quiser Opus
para arquitetura — provavelmente durante a E2 ou a E5.
 
> ⚠️ **A revisão por subagente entra nessa conta** (`claude/orquestracao-e-modelos.md` §3.1).
> Dois revisores por commit são duas janelas de contexto a mais por commit — é o preço de
> "tudo revisado", e é o que pode antecipar o Max para a E2.
 
**Comissão de loja (step 2):** Apple e Google cobram 15–30% apenas sobre **bens e serviços
digitais** vendidos pelo sistema de pagamento da loja. Banho e tosa é **serviço no mundo
físico** — o modelo iFood/99 não paga comissão de loja. ⚠️ **Confirmar nas guidelines**
antes de arquitetar o checkout do app.
 
---
 
## 5. Custos legais e tributários
 
> ⚠️ **Nada aqui é parecer jurídico ou contábil.** É o que as fontes dizem. As perguntas
> marcadas com ⚠️ precisam de um contador e, no caso do BACEN, de um advogado de fintech.
 
### 5.1 ⚠️⚠️ A pergunta mais urgente: qual é a base do imposto?
 
**O Simples incide sobre a comissão ou sobre o valor total da reserva?**
 
Numa reserva de R$ 290, a plataforma fica com R$ 29 e repassa R$ 261 ao pet shop. Se
incidir sobre **R$ 29**, o imposto é R$ 4,50. Se incidir sobre **R$ 290**, são **R$ 44,95**
— e não existe modelo que sustente isso.
 
O tratamento correto para intermediação é a base ser a **comissão de agenciamento** — mas
depende do CNAE, do contrato com o fornecedor e de como a nota é emitida.
**Gatilho G13: resolver com contador antes de faturar.** É de graça e muda tudo.
 
### 5.2 Enquadramento
 
**⚠️ O MEI provavelmente não serve.** O CNAE típico de marketplace — **7490-1/04,
intermediação e agenciamento de serviços** — **não é permitido no MEI** (fonte secundária,
confirmar). Além disso o teto de R$ 81.000/ano seria estourado rápido.
 
**ME no Simples Nacional, então.** E aqui tem uma armadilha:
 
| Anexo | Alíquota inicial | Quando se aplica |
|---|---|---|
| **Anexo V** | **15,50%** | Fator R **< 28%** — folha de salários pequena |
| Anexo III | 6,00% | Fator R **≥ 28%** |
 
**Fator R** = folha dos últimos 12 meses ÷ receita dos últimos 12 meses. **Uma startup sem
folha cai no Anexo V, a 15,5%** — não nos 6%.
 
> **Insight:** a partir de certo faturamento, **pagar pró-labore pode sair mais barato que
> o imposto que ele economiza**. Vale refazer com o contador quando a receita subir.
 
#### 5.2.1 ⚠️ Usar o CNPJ que já existe — dá, com três ressalvas
 
A Thábata já tem **CNPJ de ME no Simples**, de atividade de TI. **Dá para rodar o piloto
nele, e a arquitetura é o que torna isso aceitável:** o desenho de custódia
(`docs/arch/roadmap.md` §9.3) faz o dinheiro do pet shop **nunca transitar pela conta da
plataforma** — cai direto na subconta dele dentro do gateway. Se o dinheiro passasse pela
empresa de consultoria, a resposta seria **não**, sem discussão (§5.3).
 
**Três coisas precisam acontecer antes, e todas são de conversa, não de código:**
 
| # | O quê | Por quê |
|---|---|---|
| **1** | **Incluir o CNAE de intermediação** (7490-1/04, ou o que o contador indicar) | o CNPJ hoje é de TI. Emitir nota de comissão sob CNAE errado é problema — e o gateway avalia o CNAE no KYC |
| **2** | ⚠️ **Perguntar ao contador o efeito no Fator R** | **é a ressalva séria** — abaixo |
| **3** | **Avisar o comercial do gateway** que é ME de TI com CNAE de intermediação incluído | melhor descobrir uma recusa agora do que com o piloto marcado |
 
> ⚠️⚠️ **A ressalva do Fator R é sobre a renda que ela já tem, não sobre a startup.**
>
> O Fator R é folha dos últimos 12 meses ÷ **receita bruta** dos últimos 12 meses, e é ele
> que decide entre **Anexo III (6%)** e **Anexo V (15,5%)**. A receita de comissão do Pet
> Hub entra no **denominador** dessa conta, **sem aumentar a folha**.
>
> Se hoje ela está em Anexo III por causa do pró-labore, **acrescentar receita de
> intermediação pode derrubar o Fator R abaixo de 28% e mudar o anexo da consultoria
> inteira** — não só da comissão. Ela pagaria mais imposto sobre a renda que **já tem**.
>
> No piloto fechado a comissão é de centenas de reais e o efeito é desprezível. **O que não
> pode é isso ser descoberto depois.** Mandar essa pergunta ao contador **junto com a G13**
> (§5.1) — as duas na mesma mensagem.
>
> *Nada aqui é parecer contábil. É o que perguntar, não a resposta.*
 
**Quando o CNPJ próprio deixa de ser opcional — gatilho G22** (`architecture.md` §7):
**no primeiro fornecedor que não for da família.** Três razões que chegam juntas — o
**contrato** com um pet shop de terceiro seria assinado pela empresa de consultoria; a
**sociedade** com Rafael e Carlos não cabe num CNPJ que é a atividade profissional dela; e
a **migração** depois significa refazer conta do gateway, **todas as subcontas**, contratos
e a WABA, com dinheiro circulando.
 
**Quatro preparações que custam quase nada e evitam a migração dolorosa:**
 
1. **Cláusula de cessão** no contrato com o fornecedor. Uma frase.
2. **Toda conta de terceiro no nome de um e-mail da empresa**, nunca no pessoal — gateway,
   WABA, Render, Neon, Cloudflare, domínio.
3. **Nada de CNPJ hardcoded.** Já é regra (`architecture.md` §4.12), e ele mora na
   `Empresa` (`docs/arch/modelagem-dados.md` §3.9.1), que é o lugar certo.
4. **A marca, quando for depositada, no nome da entidade final** (§5.4).
### 5.3 ⚠️ BACEN — a regra mudou, e reforça a arquitetura
 
**A dispensa por volume acabou.** A **Resolução BCB nº 494/2025** revogou os arts. 10 a 13
da Res. BCB 80/2021, que permitiam operar sem autorização até certos volumes (os
R$ 500 milhões que circulam em material antigo). Hoje **toda instituição de pagamento
precisa de autorização prévia**, sem piso.
 
As fontes consultadas — escritórios de advocacia, **não** o BACEN diretamente — indicam
que um marketplace que contrata gateway licenciado, usa split com subconta do fornecedor e
**nunca fica com o dinheiro de terceiro**, é **usuário do arranjo, não instituição de
pagamento**. Sem autorização, custo zero.
 
Mas o inverso ficou muito mais perigoso: **receber tudo na conta da empresa e repassar
depois** caracteriza retenção de recursos de terceiros — e **não existe mais "só quando eu
passar de R$ 500 milhões"**.
 
> **Leitura para a arquitetura:** o desenho de `docs/arch/roadmap.md` §9.3 — sair do fluxo
> financeiro, subconta no gateway — deixou de ser boa prática e virou **a única saída
> viável**.
>
> ⚠️ **Não achei pronunciamento oficial do BACEN** dizendo isso explicitamente. É
> interpretação de escritórios. **Vale uma consulta a advogado de fintech e exigir do
> gateway a confirmação contratual de que ele é o participante regulado do arranjo.**
 
### 5.4 ⚠️ A marca é step 1, não step 2
 
O INPI registra tempo de decisão de **18,3 meses** para marcas sem oposição em 2025 (meta
de 10 meses para 2026), e **34,4 meses** com oposição.
 
**Se o registro começar no step 2, ele sai depois de a marca já valer alguma coisa** — que
é exatamente quando alguém tem interesse em se opor ou registrar antes. Taxa oficial:
**R$ 555**. É barato e é longo — as duas razões para fazer cedo. **Gatilho G16.**
 
> **E antes de depositar, uma hora de graça:** a **busca de anterioridade** no INPI (Busca
> Web, base pública) é **gratuita**. Fazer agora, para "Pet Hub". Não é para depositar — é
> para descobrir, **antes de montar material de marca em cima do nome**, se ele sequer está
> livre. "Pet Hub" são dois termos de uso comum no ramo: é exatamente o perfil que o INPI
> indefere por falta de distintividade, ou que já tem registro anterior.
 
### 5.5 LGPD — o que a norma realmente exige
 
A **Resolução CD/ANPD nº 2/2022, art. 11** é explícita: *"os agentes de tratamento de
pequeno porte não são obrigados a indicar o encarregado"*. Startups e ME entram nessa
categoria, **desde que não façam tratamento de alto risco**.
 
**Obrigatório mesmo assim:** canal de comunicação com o titular (um `privacidade@…` e uma
política de privacidade) · registro de operações em formato simplificado · política de
segurança proporcional ao porte. A norma ainda dá **prazos em dobro**.
 
**DPO as a Service custa R$ 2.500–6.500/mês** — desproporcional para um MVP em validação,
e **não é exigido**. ⚠️ Reavaliar quando o volume crescer.
 
> ⚠️ **Não se corta por ser piloto fechado.** Os tutores são pessoas reais, com endereço
> residencial guardado — e o endereço é **obrigatório em toda reserva de fornecedor móvel**
> (`docs/arch/modelagem-dados.md` §3.6.10). O dado mais sensível do sistema nasce na primeira reserva.
 
### 5.6 Números
 
| Item | Custo | Quando | Tipo |
|---|---|---|---|
| Abertura de ME (Junta + alvará + certificado) | R$ 400 – 2.500 | uma vez — **evitável no início** (§5.2.1) | estimativa |
| **Contabilidade online** | **R$ 137 – 225/mês** | mensal | estimativa |
| Certificado digital e-CNPJ A1 | R$ 179 – 275/ano | anual | estimativa |
| **Simples Nacional, Anexo V faixa 1** | **15,5%** ⚠️ base pendente (§5.1) | mensal | oficial (LC 123) |
| **Marca no INPI** — taxa reduzida (ME), 1 classe | **R$ 555** *(180 + 375)* | uma vez | **oficial** |
| Busca de anterioridade no INPI | **R$ 0** | agora | **oficial** |
| Assessoria de marca (opcional) | R$ 1.800 – 3.500 | uma vez | estimativa |
| Autorização BACEN | **R$ 0** se usar gateway licenciado | — | interpretação |
| LGPD — DPO | **R$ 0** (dispensado) | — | **oficial** |
 
---
 
## 6. Pendências
 
| # | Pendência | Onde |
|---|---|---|
| **G13** | ⚠️ **Base de cálculo do Simples: comissão ou valor total?** | §5.1 — antes de faturar |
| ⚠️ | **Efeito da receita de comissão no Fator R da consultoria** | §5.2.1 — **mandar junto com a G13** |
| ⬜ | **Incluir o CNAE de intermediação no CNPJ atual** | §5.2.1 — antes do KYC do gateway |
| **G14** | Limite inicial de subcontas e volume por subconta | §2.2 — antes de contratar o gateway |
| **G15** | Rate card oficial da Meta + mudança de 01/10/2026 | §3.2 — **setembro/2026, ou seja: agora** |
| **G16** | Depositar a marca no INPI | §5.4 — assim que o nome estiver definido |
| ⬜ | **Busca de anterioridade gratuita no INPI** | §5.4 — **uma hora, agora** |
| **G17** | Gateway retém por ≥45 dias e faz estorno parcial de split? | §2 e `docs/arch/roadmap.md` §9.3 |
| **G22** | Migrar para CNPJ próprio | §5.2.1 — no primeiro fornecedor fora da família |
| **G30** | Reavaliar o plano do Render — 512 MB e hibernação | `architecture.md` §7 — antes do piloto aberto |
| **G4** | Reconferir todos os preços deste documento | antes de contratar |
| ⬜ | Confirmar comissão de loja para serviço físico (Apple/Google) | §4 |
| ⬜ | Consulta a advogado de fintech sobre o enquadramento BACEN | §5.3 |
| ~~⬜~~ | ~~Quem absorve a taxa do gateway~~ | ✅ **Fechado em 07/09/2026** — `docs/arch/financeiro.md` §14.1 · §0.3 e `architecture.md` §2.3 acima |
| ~~⬜~~ | ~~Worker sobe na E4~~ | ✅ **Corrigido em 25/09/2026** — sobe na **E5** (§0.4, §1.1) |
 
---
 
## Apêndice A — Economia do marketplace *(parado)*
 
> ⚠️ **Não é custo, e não é assunto de agora.** Está aqui só para não se perder o que já
> foi levantado. **Retomar quando houver dado de campo** — ticket médio real, mix de
> pagamento real, volume real. Antes disso é conta sobre premissa.
 
**O que foi apurado em 26/08/2026**, com comissão de 10% e Simples de 15,5% sobre a
comissão:
 
- Absorvendo a taxa do gateway, **10% de comissão viram ~5,2% líquidos** num ticket de
  R$ 290 no cartão, e **~7,7%** no Pix.
- **No ticket pequeno é pior:** banho de R$ 90 no cartão rende 4,6%.
- ✅ **Quem absorve a taxa do gateway deixou de ser questão em aberto** — *fechado em
  07/09/2026*. Das três formas levantadas aqui — plataforma (5,19%), rateio proporcional
  (8,04%) e fornecedor (8,35%) — foi escolhida a **do fornecedor**, com a ressalva de que
  **a plataforma absorve quando ninguém retém**. Justificativa em `docs/arch/financeiro.md` §14.1.
- **O sistema continua suportando as três formas** — o rateio é parâmetro, não constante
  (`architecture.md` §4.12). **Isso já era decisão técnica fechada.**
- **A maior alavanca de margem do MVP é empurrar o Pix**: R$ 7,17 por agendamento de
  R$ 290, sem custo de desenvolvimento. ⚠️ **E agora ela é dos dois lados** — com o
  fornecedor pagando a taxa, ele passa a querer o Pix tanto quanto a plataforma.
---
 
## 7. Fontes
 
**Infraestrutura**
[Render — preços](https://render.com/pricing) ·
[Render — regiões](https://render.com/docs/regions) ·
[Render — limitações do plano free](https://render.com/docs/free) ·
[Render PITR](https://render.com/docs/postgresql-backups) ·
[Neon — planos](https://neon.com/docs/introduction/plans) ·
[Neon — regiões](https://neon.com/docs/introduction/regions) ·
[Neon btree_gist](https://neon.com/docs/extensions/btree_gist) ·
[DigitalOcean Managed PG](https://www.digitalocean.com/pricing/managed-databases) ·
[Supabase PITR](https://supabase.com/docs/guides/platform/manage-your-usage/point-in-time-recovery) ·
[Cloudflare R2](https://developers.cloudflare.com/r2/pricing/) ·
[Resend](https://resend.com/pricing.md) ·
[Sentry](https://sentry.io/pricing/) ·
[Registro.br](https://registro.br/dominio/categorias/)
 
**Gateway**
[Asaas preços](https://www.asaas.com/precos-e-taxas) ·
[Asaas Conta Escrow](https://docs.asaas.com/docs/introducao-conta-escrow) ·
[Asaas subcontas](https://docs.asaas.com/docs/criacao-de-subcontas) ·
[Asaas split](https://docs.asaas.com/docs/duvidas-frequentes-split) ·
[Efí — restrição de estorno em split](https://dev.efipay.com.br/en/docs/api-pix/split-de-pagamento-pix/) ·
[Efí tarifas](https://sejaefi.com.br/tarifas) ·
[Pagar.me split](https://docs.pagar.me/docs/pedidos-com-split) ·
[Mercado Pago Split](https://www.mercadopago.com.br/developers/pt/docs/split-payments/split-1-1/overview) ·
[Stripe Connect](https://stripe.com/connect/pricing) ·
[Celcoin marketplace](https://suporte.celcoin.com.br/hc/pt-br/articles/50366387500827-Celcoin-para-Marketplace)
 
**WhatsApp e mensageria**
[Meta — preços (oficial)](https://developers.facebook.com/documentation/business-messaging/whatsapp/pricing) ·
[Meta — modelo antigo, deprecado](https://developers.facebook.com/documentation/business-messaging/whatsapp/pricing/conversation-based-pricing) ·
[Zenvia — mudanças de cobrança 2026](https://zenvia.com/blog/novas-regras-de-cobranca-do-whatsapp-business-2026/) ·
[Wati — service message pricing](https://www.wati.io/en/blog/whatsapp-service-message-pricing/) ·
[360dialog](https://360dialog.com/pricing) ·
[Twilio WhatsApp](https://www.twilio.com/en-us/whatsapp/pricing) ·
[Twilio SMS Brasil](https://www.twilio.com/en-us/sms/pricing/br)
 
**App e desenvolvimento**
[Taxas Apple e Google](https://splitmetrics.com/blog/google-play-apple-app-store-fees/) ·
[Claude Code — limites](https://www.truefoundry.com/blog/claude-code-limits-explained)
 
**Legal e tributário**
[INPI — tabela de retribuições (oficial)](https://www.gov.br/inpi/pt-br/inpi-data/precificacao-dos-servicos/tabela-de-retribuicoes-inpi_portaria-mdic-no110_2025-e-portaria-inpi-no-10_2025.pdf) ·
[INPI — Plano de Ação 2026 (oficial)](https://www.gov.br/inpi/pt-br/governanca/planejamento-estrategico/plano-de-acao/2026/plano-de-acao-2026_09-02-2026.pdf) ·
[Resolução CD/ANPD nº 2/2022 (oficial)](https://www.gov.br/anpd/pt-br/acesso-a-informacao/institucional/atos-normativos/regulamentacoes_anpd/resolucao-cd-anpd-no-2-de-27-de-janeiro-de-2022) ·
[Serasa — Anexo V e Fator R](https://www.serasaexperian.com.br/conteudos/anexo-v-do-simples-nacional/) ·
[Contabilidade.com — CNAE 7490-1/04](https://contabilidade.com/blog/cnae-7490104-atividades-de-intermediacao-e-agenciamento-de-servicos-e-negocios-em-geral-exceto-imobiliarios-simples-nacional-fator-r-e-abertura-de-empresa/) ·
[Levy & Salomão — quando pedir autorização ao BACEN](https://www.levysalomao.com.br/publicacoes/artigo/instituicoes-de-pagamento-quando-pedir-autorizacao) ·
[NDM — Res. BCB 494/495/496/497](https://ndmadvogados.com.br/artigo/novas-regras-do-bacen-para-ip/) ·
[Demarest — nova resolução do BC](https://www.demarest.com.br/nova-resolucao-do-banco-central/)
 
**Câmbio**
[USD/BRL em 26/08/2026](https://br.investing.com/currencies/usd-brl)