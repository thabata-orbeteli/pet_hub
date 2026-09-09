# Pet Hub — Agendamento de múltiplos pets
 
> Requisito de produto e sua consequência de modelagem. Alimenta as sub-decisões
> **3.5** (disponibilidade) e **3.6** (agendamento e itens) de `docs/architecture.md`.
>
> **Data:** 24/08/2026 · atualizado em 25/08 (§3.1, §4) e **07/09/2026** (P1, P3, P4)
> **Origem:** requisito de produto (Thábata)
 
---
 
## 1. O requisito
 
Um tutor pode ter **mais de um pet**, e precisa conseguir:
 
- cadastrar o perfil de **cada pet** separadamente;
- **agendar mais de um pet numa mesma ida ao estabelecimento**.
É o caso comum, não exceção. Obrigar a fazer três agendamentos separados, com três
pagamentos, é atrito o suficiente para a pessoa agendar por WhatsApp direto com o pet shop.
 
### 1.1 ✅ P1 — "mais de um pet" é sempre do **mesmo tutor** — *fechado em 07/09/2026*
 
**A `Reserva` é de um cliente só.** Pet de outro dono é outra reserva.
 
O caso da vizinha querendo dividir o taxi dog **não é suportado**, e não é esquecimento:
ele muda quem paga, quem pode cancelar, quem recebe estorno e quem responde se algo
acontecer com o animal. São três problemas diferentes disfarçados de conveniência.
 
> **Não impede o caso real:** duas reservas separadas, no mesmo horário, no mesmo endereço.
> O fornecedor monta a viagem com os dois — a viagem é dele (`notificacoes.md` §5.5), e ela
> nunca foi limitada a uma reserva.
 
---
 
## 2. Decisão de modelagem: agrupamento, não agendamento multi-pet
 
**Uma `Reserva` agrupa N `Agendamento`, um por pet.**
 
```
Reserva              cliente, pagamento, criada_em
  └── Agendamento    pet, recurso, itens, horário, status, avaliação
  └── Agendamento    (outro pet — pode ter outro recurso)
```
 
**Por que não um agendamento com vários pets:** cada pet tem duração própria, preço
próprio, pode ser atendido por **recurso diferente** (profissional no fixo, van no móvel),
termina em momento diferente, pode ser cancelado sem o outro, e recebe avaliação própria.
 
**Consequência:** pagamento, estorno e comissão passam a ter dois níveis — o da reserva (o
dinheiro) e o do agendamento (a execução).
 
> ✅ **P4 fechada** — `Reserva` está modelada em `architecture.md` **3.6.2**, e o dinheiro
> dela em **§14** (ponto 4).
 
---
 
## 3. O que isso muda em cada área
 
### 3.1 Disponibilidade (3.5) — ✅ *fechado em 25/08/2026*
 
Agendar dois pets exige encontrar **dois slots compatíveis**, e há dois arranjos:
 
| Arranjo | Descrição |
|---|---|
| **Sequencial** | Mesmo recurso atende os dois em sequência. O tutor espera o dobro do tempo |
| **Paralelo** | Dois recursos ao mesmo tempo. Depende de o fornecedor ter dois disponíveis |
 
**Decisão: os dois arranjos valem no MVP.**
 
**⚠️ E ficou mais simples do que se imaginava, porque no MVP o cliente escolhe o horário,
não o recurso** (`architecture.md` §3.5.6). Com o horário dado pelo cliente, o sistema só
precisa responder *"há dois recursos livres às 14h pelo tempo necessário?"* — uma contagem
sobre um instante conhecido, não uma busca combinatória sobre a agenda inteira.
 
> ⚠️ **No fornecedor móvel isso lê assim:** "duas vagas às 14h em São Bernardo" significa
> **duas vans**, e portanto os dois pets podem ser atendidos **em paralelo, em veículos
> diferentes, no mesmo endereço** (`architecture.md` §10.5). É o arranjo paralelo, sem
> nenhum mecanismo novo.
 
**Capacidade física não é modelada.** O fornecedor abre a agenda manualmente e **já sabe a
própria capacidade**.
 
> A versão cara — **o sistema procurar sozinho o melhor arranjo** — fica para o step 2
> (`architecture.md` §8.9).
 
### 3.2 Taxi dog — ⚠️ capacidade conta **pets**, não clientes
 
Um tutor com três cachorros ocupa **três lugares** no veículo. Se a capacidade for contada
por parada ou por cliente, o motorista chega e não cabe.
 
#### 3.2.1 ✅ P3 — pets da mesma reserva **podem** ir em viagens diferentes, com alerta — *fechado em 07/09/2026*
 
**A regra anterior (nunca separar) foi revista.** Bloquear inviabiliza a montagem: se a van
comporta 4, já tem 3 pets, e a reserva tem 2, a proibição empurra a reserva inteira para
outra viagem — mesmo quando um dos pets caberia sem prejuízo nenhum.
 
**Mas separar só faz sentido quando os horários de atendimento são distintos.** Se os dois
são atendidos às 14h em paralelo, mandar um às 13h30 e outro às 14h30 é absurdo: o primeiro
espera sozinho e o segundo atrasa.
 
**A assimetria que decide a regra:**
 
| | Quanto dói separar |
|---|---|
| **Ida** | pouco — o pet que chega cedo espera na gaiolinha, e **essa espera já é calculada e exibida** (`notificacoes.md` §5.5) |
| **Volta** | **muito** — a tutora precisa estar em casa duas vezes, com horas de diferença |
 
**Decisão: não bloqueia, alerta — e o alerta da volta é o que importa.**
 
> ⚠️ *"O Thor e a Mel voltam em viagens diferentes — 16h30 e 18h00."*
 
É o critério de `architecture.md` §4.19: o fornecedor decide, o sistema torna visível. Na
prática será raro, porque pets da mesma reserva costumam ter horários iguais ou colados.
 
### 3.3 Fila do fornecedor móvel — consecutivos **ou** simultâneos, nunca espalhados
 
Os pets da mesma reserva ficam **em sequência na mesma van**, ou **em paralelo em duas
vans da mesma vaga** (§3.1). O que não pode é ficarem espalhados pelo dia — o tutor
precisaria estar disponível duas vezes.
 
### 3.4 Notificações — ⚠️ agrupar por reserva
 
**A régua opera sobre a reserva.** Caso contrário o tutor recebe três mensagens idênticas
às 24h, três lembretes, três avisos de "desça" — e a régua inteira produz o oposto do que
foi desenhada para fazer.
 
**Uma mensagem por reserva**, mencionando os pets (*"Thor e Mel, amanhã às 14h"*).
Exceção: eventos que acontecem só com um pet — chamada da fila, conclusão, não
comparecimento.
 
### 3.5 Cancelamento e estorno podem ser parciais
 
- cancelamento opera no nível do **agendamento**;
- estorno opera no nível da **reserva**, com valor parcial;
- a retenção incide sobre o valor do **pet cancelado**;
- o não comparecimento também pode ser parcial.
> ⚠️ **E a taxa do gateway não se divide por pet.** Ela é da transação, e sai de quem retém
> valor da reserva — `architecture.md` §14.1. Numa reserva de dois pets em que um é
> cancelado com antecedência, a taxa continua saindo do desfecho do outro.
 
### 3.6 Avaliação
 
Uma avaliação **por agendamento** (portanto por pet), não por reserva.
 
---
 
## 4. Pendências
 
| # | Pendência | Situação |
|---|---|---|
| ~~P1~~ | "Mais de um pet" = mesmo tutor | ✅ **Sim** — a reserva é de um cliente só (§1.1) *(07/09)* |
| ~~P2~~ | Arranjo sequencial apenas, ou também paralelo? | ✅ **Os dois** — e o cliente escolhe o horário, não o recurso *(25/08)* |
| ~~P3~~ | Pets da mesma reserva nunca separados entre viagens? | ✅ **Podem, com alerta** — e o alerta da volta é o que importa (§3.2.1) *(07/09)* |
| ~~P4~~ | `Reserva` como entidade | ✅ Fechada em `architecture.md` **3.6.2** e **§14** |
 
**Nenhuma pendência aberta neste documento.**