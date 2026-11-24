> Recortado de `docs/architecture.md` em 22/11/2026. A numeração da seção é a
> original e **não muda**.
> Negócio e produto: `CLAUDE.md`. Núcleo técnico: `docs/architecture.md`.

## 14. Ponto 4 — Modelo financeiro ✅ *fechado em 07/09/2026*

> ✅ **Revisto em 15/11/2026 — este ponto inteiro vale para o step 2.** No MVP o tutor paga por
> **Pix direto ao fornecedor**; a plataforma não toca no dinheiro, **não há gateway** e **não há
> comissão** (decisão antes do oficial, **G64**). Vão para o step 2: gateway, split, subconta,
> escrow, cartão, carteiras, cartão salvo (§14.7), confirmação automática do Pix por webhook
> (§14.3), expiração automática de 20 min (`docs/arch/modelagem-dados.md` §3.7.3), **`MovimentoFinanceiro`** (§14.2) e
> **reconciliação** (§14.5). **Retenção e estorno (`cancelamentos.md`) continuam sendo a regra e
> aparecem nas telas**: no MVP quem aplica é o fornecedor, fora da plataforma, e o sistema grava
> status, origem e antecedência (`docs/arch/modelagem-dados.md` §3.7.4, `docs/arch/concorrencia-agenda.md` §10.10 item 3). `architecture.md` §6, linhas de 15/11.
 
### 14.1 ⚠️ Quem paga a taxa do gateway — **o fornecedor, e ela sai de quem retém**
 
**Decisão de negócio, tomada em 07/09.** Numa reserva de R$ 290 no cartão (taxa R$ 9,16):
 
| | Fornecedor recebe | Pet Hub fica com | Take líquido |
|---|---|---|---|
| Plataforma absorve | R$ 261,00 | R$ 19,84 | 5,2% |
| Rateio proporcional | R$ 252,76 | R$ 28,03 | 8,0% |
| ✅ **Fornecedor absorve** | **R$ 251,84** | **R$ 29,00** | **8,4%** |
 
**Três razões:** é o que ele **já paga na maquininha**; absorver deixa a plataforma com 5,2%
líquidos, que não paga nem o escrow; e **em linha separada** ele lê *"comissão 10% + taxa do
cartão"*, não *"a Pet Hub cobra 13%"*.
 
#### ⚠️ A condição que a regra precisa
 
Cancelamento com **mais de 4h** retém 0%: a taxa já foi paga e não volta. Se o fornecedor
absorvesse, ele ficaria **negativo num atendimento que nunca existiu**.
 
> **A taxa sai de quem fica com dinheiro da reserva. Se ninguém retém, a plataforma
> absorve.**
 
Tabela completa por desfecho em `docs/arch/modelagem-dados.md` §3.6.7 e `cancelamentos.md` §3. **O fornecedor nunca fica
negativo** — no pior caso recebe zero. **Isto fecha o C5 pelo mesmo princípio.**
 
#### O efeito colateral, e ele é o melhor da decisão
 
Pix custa **R$ 1,99**; cartão custa **R$ 9,16**. Com o fornecedor pagando, **ele passa a
querer Pix tanto quanto a plataforma** — e um fornecedor que pede Pix ao cliente convence
muito mais que um banner no checkout. A alavanca nº 1 de margem vira **alavanca dos dois
lados**.
 
#### Base da comissão
 
**A comissão de 10% incide sobre o valor total da reserva, incluindo o taxi dog.** É
serviço do fornecedor como qualquer outro, e separar criaria um segundo percentual para
manter. `Reserva.comissao_percentual` é snapshot (`docs/arch/modelagem-dados.md` §3.6.2).
 
### 14.2 `MovimentoFinanceiro` — e a invariante que vale por cem testes
 
```
MovimentoFinanceiro          append-only: nunca UPDATE, nunca DELETE
  uuid
  reserva_id                 ← sempre
  agendamento_id             ← NULO quando o movimento é da reserva inteira
  em                         timestamp
  tipo                       CAPTURA | COMISSAO | TAXA_GATEWAY | RETENCAO
                             | ESTORNO | REPASSE | AJUSTE
  parte                      CLIENTE | CUSTODIA | FORNECEDOR | PLATAFORMA | GATEWAY
  valor_centavos             ← COM SINAL, do ponto de vista da parte
  referencia_gateway
  origem                     ← o enum de `docs/arch/modelagem-dados.md` §3.7.4
  dados                      JSONB
```
 
**Exemplo — R$ 290 no cartão, atendimento normal:**
 
```
tipo           parte        valor
─────────────────────────────────────
CAPTURA        CLIENTE     −29000     pagou
CAPTURA        CUSTODIA    +29000     entrou no escrow
                                      ── soma 0 ✓
na conclusão:
REPASSE        CUSTODIA    −29000
COMISSAO       PLATAFORMA   +2900
TAXA_GATEWAY   GATEWAY       +916
REPASSE        FORNECEDOR  +25184
                                      ── soma 0 ✓
```
 
> ⚠️⚠️ **A invariante: a soma de todos os movimentos de uma reserva é sempre zero.**
>
> Dinheiro não some nem aparece. Isso é **um teste automatizado de uma linha** que pega
> quase todo erro financeiro possível — arredondamento, estorno duplicado, split mal
> recomposto. É `architecture.md` §4.15 virando algo verificável em vez de intenção.
 
**Por que separado do `AgendamentoEvento`:** dinheiro se move em momentos que **não são**
mudança de status — o repasse acontece três dias depois de `CONCLUIDO`. E o ledger precisa
bater com o gateway ao centavo; o log de eventos não.
 
**Arredondamento:** a comissão arredonda **para baixo**; o centavo que sobra vai para o
fornecedor. Regra fixa, para nunca existir centavo órfão.
 
### 14.3 Webhook — grava, responde 200, processa depois
 
```
WebhookRecebido
  id_externo      ← o id do evento no gateway    UNIQUE  ← a trava
  payload (JSONB) · recebido_em · processado_em · resultado
```
 
1. **`UNIQUE` no `id_externo`.** A trava é do **banco**, não do código (`architecture.md` §4.19). Reenvio
   colide, o handler responde 200 e não reprocessa.
2. **Nunca processar dentro do request.** Recebe → grava → responde 200 → **o worker
   processa**. Se der exceção no meio do processamento, o evento **já está no banco** e dá
   para reprocessar; processando no request, o gateway reenviaria e a gente perderia
   visibilidade.
### 14.4 Recomposição: nunca calcular delta
 
Toda mudança **recalcula o estado final desejado das três partes**, compara com a soma dos
movimentos existentes, e grava **só a diferença** como movimentos novos.
 
**Por que não delta:** delta acumula erro de arredondamento e depende da ordem dos eventos.
**Recompor é idempotente** — rodar duas vezes dá o mesmo resultado.
 
### 14.5 Reconciliação — duas camadas
 
| | O quê | Frequência |
|---|---|---|
| **Por reserva** | *"esses pagamentos pendentes há mais de 20 min, qual o status real?"* | a cada N min |
| **De saldo** | somar os `MovimentoFinanceiro` da semana × extrato do gateway — **divergiu um centavo, alerta** | semanal |
 
```
a cada N minutos:
    para cada Reserva PENDENTE criada há mais de 20 min:
        consultar o gateway
        pago?     → reabrir o agendamento se o slot ainda estiver livre,
                    ou estornar automaticamente se não estiver
        não pago? → confirmar EXPIRADO e encerrar
```
 
**Por que isto existe:** a borda de `docs/arch/modelagem-dados.md` §3.7.3 (webhook atrasado sobre `EXPIRADO` dispara
estorno) só roda **se o webhook chegar atrasado**. Se ele nunca chegar, nada acontece — e o
cliente descobre pelo extrato do cartão. É o caso 2 de `architecture.md` §4.23.1.
 
> **O extrato do gateway é a verdade; o nosso ledger é a nossa crença.** Quando divergem,
> quem está errado somos nós. **G32** mede a frequência nas primeiras semanas.
 
⬜ **G31** — a pergunta 12 ao gateway existe para isto: sem endpoint de consulta, não há
reconciliação.
 
**Os dois irmãos do mesmo problema**, ambos no escopo: **estorno recusado** (marcar
`ESTORNADO` porque *pedimos* é registrar intenção) e **repasse que não roda** (menos
silencioso, porque o fornecedor reclama — mas depois).
 
### 14.6 O extrato do fornecedor
 
```
Banho do Thor — 12/09                      R$ 290,00
  comissão Pet Hub (10%)                  − R$  29,00
  taxa de pagamento (cartão)              − R$   9,16
  ─────────────────────────────────────────────────
  a receber                                 R$ 251,84
```
 
**Cada linha é um `MovimentoFinanceiro`** — não é relatório calculado na hora. Se o extrato
e o ledger puderem discordar, um dos dois está mentindo.
 
**A linha da taxa vem separada por decisão de negócio, não de layout** (§14.1).
 
⚠️ **É o único relatório do MVP que não é cosmético** — o fornecedor confere o dinheiro
dele nele.
 
### 14.7 Cartão tokenizado — com opt-in

> ✅ **Revisto em 15/11/2026: step 2.** O MVP não tem cartão (o seletor mostra *"Em breve"*,
> `docs/arch/modelagem-dados.md` §3.6.5). A decisão abaixo — opt-in, token, nunca o número — vale quando o gateway entrar.
 
**Guardamos o token do gateway, nunca o número** (`docs/arch/seguranca-lgpd.md` §16.3). É o que faz *"usar o cartão
salvo"* funcionar, e o token não vale nada fora da nossa conta no gateway.
 
> *"Salvar este cartão para a próxima?"* — **opt-in explícito, removível.**
 
**Entra no MVP, não na onda 2**, por motivo de produto: **banho e tosa é recorrente por
natureza** — mensal, quinzenal. Se a segunda compra pedir o cartão de novo, o atrito cai em
cima do cliente que mais vale. É uma coluna e um checkbox, e é o **precursor do agendamento
recorrente** (`docs/arch/roadmap.md` §8.5).
 
Com endereço e pets já salvos, mais *"repetir o último atendimento"*, a segunda compra vira
três toques.
 
### 14.8 O que fica para o step 2
 
**Cobrança avulsa** — e com ela os três de `docs/arch/roadmap.md` §8.4/8.6/8.15. **Antecipação de recebíveis**
(`cancelamentos.md` §6.4).
