# Pet Hub — Agendamento de múltiplos pets
 
> Requisito de produto e sua consequência de modelagem. Alimenta as sub-decisões
> **3.5** (disponibilidade) e **3.6** (agendamento e itens) de `docs/arch/modelagem-dados.md`.
>
> **Data:** 24/08/2026 · atualizado em 25/08 (§3.1, §4), **07/09/2026** (P1, P3, P4) e
> **14/11/2026** (P5, P6) e **18/11/2026** (§3.1: sequencial na grade do fixo, T-058)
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
 
> ✅ **P4 fechada** — `Reserva` está modelada em `docs/arch/modelagem-dados.md` **3.6.2**, e o dinheiro
> dela em **`docs/arch/financeiro.md` §14** (ponto 4).
 
---
 
## 3. O que isso muda em cada área
 
### 3.1 Disponibilidade (3.5) — ✅ *fechado em 25/08/2026*
 
Agendar dois pets exige encontrar **dois slots compatíveis**, e há dois arranjos:
 
| Arranjo | Descrição |
|---|---|
| **Sequencial** | Mesmo recurso atende os dois em sequência. O tutor espera o dobro do tempo |
| **Paralelo** | Dois recursos ao mesmo tempo. Depende de o fornecedor ter dois disponíveis |
 
**Decisão: os dois arranjos valem no MVP.**

> ✅ **No Pet Shop (fixo), a grade oferece os dois** *(G67, decidido em 16/11/2026; feito em
> 18/11/2026, T-058)*: o paralelo, e o sequencial **na ordem do carrinho, a partir do início
> escolhido** — *"14h Thor, 15h Mel"*. Sem procurar a melhor ordem (`docs/arch/roadmap.md` §8.9). No Pet Móvel o
> sequencial entre paradas segue no `docs/arch/roadmap.md` §8.9 (`docs/arch/telas.md` §17.10).
>
> ✅ ***Revisto em 18/11/2026 pela Thábata* (G66, G67 b):** no Pet Shop a ordem do carrinho
> deixa de ser a regra — a grade procura a melhor distribuição de pets e profissionais, no
> paralelo e na sequência, e o checkout confere o plano escolhido (**T-060**). Misto e "2 de 3"
> seguem no `docs/arch/roadmap.md` §8.9. ✅ ***Feito em 24/11/2026 (T-060):*** a sequência tenta
> primeiro a ordem do carrinho e, se ela não cabe, as outras; o paralelo procura o emparelhamento
> de pets e profissionais que cabe. Se o plano escolhido não vale mais no checkout, *"Esse horário
> acabou de ser ocupado"* — nunca outro profissional em silêncio.
 
**⚠️ E ficou mais simples do que se imaginava, porque no MVP o cliente escolhe o horário,
não o recurso** (`docs/arch/modelagem-dados.md` §3.5.6). Com o horário dado pelo cliente, o sistema só
precisa responder *"há dois recursos livres às 14h pelo tempo necessário?"* — uma contagem
sobre um instante conhecido, não uma busca combinatória sobre a agenda inteira.
 
> ⚠️ **No fornecedor móvel isso lê assim:** "duas vagas às 14h em São Bernardo" significa
> **duas vans**, e portanto os dois pets podem ser atendidos **em paralelo, em veículos
> diferentes, no mesmo endereço** (`docs/arch/concorrencia-agenda.md` §10.5). É o arranjo paralelo, sem
> nenhum mecanismo novo.
 
**Capacidade física não é modelada.** O fornecedor abre a agenda manualmente e **já sabe a
própria capacidade**.
 
> A versão cara — **o sistema procurar sozinho o melhor arranjo** — fica para o step 2
> (`docs/arch/roadmap.md` §8.9). *Desde 18/11/2026 (G66, G67 b; feito na T-060 em 24/11), no Pet
> Shop a busca da melhor ordem e do melhor emparelhamento entrou no MVP; o misto e o "2 de 3"
> seguem no step 2.*
 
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

#### 3.2.2 ✅ P5 — o tutor diz o que prefere se juntos estourar o teto — *fechado em 14/11/2026*

**Por padrão, pets da mesma reserva voltam juntos.** O P3 (§3.2.1) deixa o fornecedor separar,
com alerta. Mas há um caso em que juntos também dói: um pet fica pronto muito antes do outro, e
esperar o segundo faz o primeiro passar do **teto de tempo fora de casa** do fornecedor (N8,
`notificacoes.md` §5.6). Aí os dois alertas apontam para lados opostos — e quem sabe o que
prefere é o tutor: estar em casa duas vezes, ou o pet ficar mais tempo fora.

**A pergunta aparece no carrinho só em reserva com 2+ pets e taxi dog, e vale só para a
volta:**

```
Se um pet ficar pronto muito antes do outro:
( • ) Esperar e trazer juntos              ← padrão
(   ) Trazer cada um quando ficar pronto
```

**A preferência só entra em jogo se voltar juntos estourar o teto** — de algum pet:

| Situação | Resultado |
|---|---|
| Juntos **não** estoura o teto | voltam juntos; a preferência não entra em jogo. Separar gera o alerta P3 normal |
| Juntos estoura · tutor escolheu **"juntos"** | voltam juntos, com **alerta de teto** ao fornecedor |
| Juntos estoura · tutor escolheu **"separado"** | o fornecedor pode separar **sem o alerta P3** |

**Nada é bloqueado** (`architecture.md` §4.19) — a preferência só decide **qual alerta
aparece**. Ela é atributo da **`Reserva`**, não do agendamento (é a volta da reserva), aparece
no **painel de montagem das viagens** e entra na condição dos dois alertas — teto e P3.

> ⬜ **(a) Modelagem do campo na `Reserva`** — pendência da sessão do taxi dog,
> `docs/arch/modelagem-dados.md` §3.5.4.2 e **G58**.
>
> ⬜ **(b) Notificação da volta separada** — conferido em `notificacoes.md` em 14/11: a
> previsão de retorno é **uma por reserva** (M1, §5.7), e a mensagem de conclusão com taxi
> dog diz *"já está a caminho de casa"* mesmo quando o pet vai esperar o outro. Registrado
> como **N11** (`notificacoes.md` §11).
>
> ✅ **(c) Nos mocks** *(completo em 14/11)* — a pergunta em `docs/mocks/carrinho.html`
> (celular, quadros 9 e 11), em `carrinho-tablet-desktop.html` e em `tutor-agendamentos.html`
> (quadro H1); a preferência na montagem das viagens em `taxi-dog.html`. Índice em
> `docs/mocks/telas.md`.
 
### 3.3 ✅ A reserva é contígua — consecutivos **ou** simultâneos, nunca espalhados — *fechado em 23/09/2026 (G43)*
 
Os pets da mesma reserva ficam **em sequência**, ou **em paralelo** (§3.1). O que não pode
é ficarem espalhados pelo dia — o tutor precisaria estar disponível duas vezes.
 
> ⚠️ **Não é só do móvel.** Nasceu olhando a fila da van, mas vale igual no pet shop fixo:
> 9h e 20h no mesmo dia é a mesma reserva partida ao meio.
 
**A regra, exata:** a **união dos `[inicio, fim)`** dos agendamentos da reserva é **um
intervalo contínuo**.
 
```
ordena por inicio
carrega o MAIOR fim já visto
cada próximo inicio ≤ maior_fim + INTERVALO_MAXIMO_ENTRE_PETS_MINUTOS
```
 
Cobre os três arranjos sem caso especial — paralelo (mesmo início), sequencial (encostado)
e misto. **Com um pet só não há par para comparar, e passa sempre.**
 
> ⚠️ **O maior fim, e nunca o fim do vizinho imediato.** Três pets em 9h30–12h, 10h–11h e
> 11h30–12h30 formam uma união contínua: o terceiro começa enquanto o primeiro ainda está
> sendo atendido. Comparar com o segundo acusaria um buraco que não existe.
 
**A tolerância é parâmetro, não constante** (`architecture.md` §4.12):
`INTERVALO_MAXIMO_ENTRE_PETS_MINUTOS`, **ponto de partida 0** — encostados ou simultâneos.
Se o piloto mostrar que 0 é apertado demais, sobe num commit (G11).
 
#### O que `fim` significa em cada tipo de fornecedor
 
| Fornecedor | `fim` | Por quê |
|---|---|---|
| **Fixo** | `inicio + duração composta` | é o tempo do atendimento |
| **Móvel** | `inicio + duração da vaga` — a vaga **inteira** | regra A (`docs/arch/concorrencia-agenda.md` §10.9): o que prende o tutor é o bloco em que a van fica ali, não o serviço |
 
> ⚠️ **Consequência decidida, não defeito:** com vaga de 60 min, paradas às **15h e 16h30**
> são **recusadas**. A das 15h termina às 16h, e o tutor esperaria meia hora com a van
> parada em outro lugar. Paradas às 15h e 16h se encostam e passam.
 
#### Onde a regra é conferida — e onde **não** é
 
**É conferida na criação da reserva**, na camada de **serviço** — `architecture.md` §4.19:
a regra cruza N linhas da mesma reserva e o banco não a expressa numa tabela só. Roda com
os intervalos já compostos e **antes do primeiro `FOR UPDATE`**, e é reconferida sob lock
no móvel, junto com a antecedência (§4.23: a parada pode ter sido movida no intervalo).
 
> ⚠️ **NUNCA no cancelamento.** Cancelar o pet do meio de uma reserva de três **deixa um
> buraco, e está certo**: a regra governa o que **nasce**, nunca o que sobra de uma decisão
> já tomada. Reconferir aqui prenderia o tutor na reserva inteira, e o cancelamento é por
> **agendamento** (§3.5).
 
> ⬜ **Requisito da remarcação, quando ela for construída** (`docs/arch/modelagem-dados.md` §3.7.6, G44):
> mover um pet **é criar horário novo**, não sobra de cancelamento — a remarcação precisa
> reconferir a contiguidade contra os **outros agendamentos da mesma reserva**.
 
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
> valor da reserva — `docs/arch/financeiro.md` §14.1. Numa reserva de dois pets em que um é
> cancelado com antecedência, a taxa continua saindo do desfecho do outro.

> *18/11/2026 — vale para esta seção e para o P6 (§3.5.1):* no MVP não há gateway nem taxa; o
> estorno e a retenção, por pet e do taxi dog, são **aplicados pelo pet shop, pelo Pix**
> (`architecture.md` §6, `cancelamentos.md`, topo). As regras não mudam — muda quem move o
> dinheiro. O recálculo do split e a soma zero (G62) são do step 2.

#### 3.5.1 ✅ P6 — o taxi dog segue o último pet ativo da reserva — *fechado em 14/11/2026*

O taxi dog é **cobrado por reserva, não por pet** (§3.2) — é uma ida só. Então ele não se divide
quando um pet sai: **o taxi dog existe enquanto houver pet para buscar.** Só o desfecho do
**último pet ativo** decide o que acontece com ele.

| Situação | Taxi dog |
|---|---|
| **Cancelamento parcial** — sobra ao menos 1 pet ativo | **continua, sem desconto**; a viagem ocupa um lugar a menos (capacidade conta pets, §3.2) |
| **Cancelamento do último pet ativo** | **sai junto, com o mesmo desfecho desse cancelamento** — 0% com mais de 4h, 25% com menos de 4h —, aplicado sobre o **valor do taxi dog** |
| **Não comparecimento do último pet ativo** | segue os **50%**, aplicados sobre o valor do taxi dog |
| **Cancelamento pelo fornecedor** | **estorno integral**, como o resto da reserva |

> ⚠️ **Taxi dog "Incluso" (valor 0, `docs/arch/modelagem-dados.md` §3.5.4) não tem valor a reter nem a
> estornar** — a regra só move dinheiro quando o taxi dog foi cobrado.

**Por que não dar desconto no cancelamento parcial:** a ida continua acontecendo — o motorista
sai, vai ao mesmo endereço e volta. Um pet a menos libera **um lugar** no veículo, não a viagem.

> ⬜ **Construção:** o estorno do último cancelamento inclui a linha do taxi dog no recálculo
> do split e na invariante "soma zero" — `architecture.md` **G62**.

> ✅ ***19/11/2026 — pet que faleceu*** (`docs/arch/modelagem-dados.md` 3.3, `cancelamentos.md` §3;
> `docs/mocks/telas.md`, pergunta 13): numa reserva com outros pets, **o tutor escolhe quais pets
> cancelar** — o que faleceu sempre; os outros vêm desmarcados. **Sem retenção, mesmo com menos de
> 4h.** Esta tabela continua valendo para o taxi dog: enquanto outro pet vai, o taxi dog continua;
> se o cancelado é o último pet ativo, o taxi dog sai junto — também sem retenção.
 
### 3.6 Avaliação
 
Uma avaliação **por agendamento** (portanto por pet), não por reserva.
 
---
 
## 4. Pendências
 
| # | Pendência | Situação |
|---|---|---|
| ~~P1~~ | "Mais de um pet" = mesmo tutor | ✅ **Sim** — a reserva é de um cliente só (§1.1) *(07/09)* |
| ~~P2~~ | Arranjo sequencial apenas, ou também paralelo? | ✅ **Os dois** — e o cliente escolhe o horário, não o recurso *(25/08)* |
| ~~P3~~ | Pets da mesma reserva nunca separados entre viagens? | ✅ **Podem, com alerta** — e o alerta da volta é o que importa (§3.2.1) *(07/09)* |
| ~~P4~~ | `Reserva` como entidade | ✅ Fechada em `docs/arch/modelagem-dados.md` **3.6.2** e **`docs/arch/financeiro.md` §14** |
| ~~P5~~ | Volta com 2+ pets quando juntos estoura o teto de tempo fora | ✅ **O tutor diz no carrinho**; a preferência só vale se juntos estourar o teto, e nada é bloqueado (§3.2.2) *(14/11)* |
| ~~P6~~ | O que acontece com o taxi dog quando pets da reserva são cancelados | ✅ **Segue o último pet ativo** — parcial não dá desconto; o último leva o taxi dog com o mesmo desfecho (§3.5.1) *(14/11)* |
 
**Nenhuma decisão aberta neste documento.** O que resta do P5 é construção e tela: a
modelagem (`architecture.md` G58), a notificação da volta separada (`notificacoes.md` N11) e
os mocks (§3.2.2).