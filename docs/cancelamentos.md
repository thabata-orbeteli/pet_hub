# Pet Hub — Cancelamentos, ausência, atraso, repasse e confiabilidade
 
> Regras de negócio para cancelamento **pelos dois lados**, ausência sem aviso,
> atraso do fornecedor, retenção de valores e repasse. Complementa
> `docs/notificacoes.md` (régua de mensagens) e `docs/multiplos-pets.md`
> (agrupamento por reserva). Alimenta os pontos 2 e 4 da agenda de decisões em
> `docs/architecture.md`.
>
> **Origem:** conhecimento de campo (Thábata) + desenho de regras
>
> ✅ **Ver `architecture.md` §6.** No MVP **não há gateway nem
> comissão**: o tutor paga por Pix direto ao fornecedor. **As regras deste documento continuam
> valendo** — retenção, estorno, prazos, origem — e aparecem nas telas; **no MVP quem aplica o
> dinheiro é o fornecedor, fora da plataforma**, e o texto diz quem devolve (*"O {pet shop}
> devolve R$ X pelo Pix"*). O sistema continua gravando status, origem e antecedência. Taxa do
> gateway (§3.0), comissão (§3.1) e repasse (§6) valem para o step 2.
>
> ✅ ***A devolução tem prazo: em até 24 horas*** (`docs/telas.md`, pendência 5
> e pergunta 12). Quem devolve é o pet shop, **pelo Pix, em até 24 horas, fora da plataforma** —
> na tela: *"O {pet shop} devolve pelo Pix · R$ X"* + *"Em até 24 horas, fora da {BRAND.name}. Se
> não chegar, fale com o pet shop."* O prazo entra no termo de adesão do fornecedor
> (`architecture.md` G65). **Crédito no app em vez de devolução** (crédito com o pet shop ou saldo
> na plataforma) **é step 2**, depois de ver as exigências legais (`architecture.md` G69).
 
> ⚠️ **Vocabulário:** o mercado chama de *no-show*; neste projeto o termo é
> **não comparecimento**, e o estado no sistema é **`NAO_COMPARECEU`**.
 
---
 
## 1. A assimetria fundamental
 
Cliente e fornecedor não podem ser tratados com o mesmo instrumento:
 
| | Cliente | Fornecedor |
|---|---|---|
| A plataforma tem dinheiro dele em mãos? | **Sim** — pagamento antecipado | **Não** — recebe por repasse |
| Relação | pontual, substituível | recorrente, **escassa no início** |
| Alavanca real | retenção do valor pago | **distribuição** (posição na busca, acesso a demanda) |

> *A primeira linha vale para o step 2.* No MVP a plataforma **não tem o dinheiro de
> nenhum dos dois**: o Pix cai direto no pet shop, que aplica a retenção e devolve o resto pelo
> Pix (topo). A assimetria continua — multa só do lado do cliente —, mas quem a executa é o
> fornecedor. Com o gateway, o valor volta a ficar retido na subconta dele (§6.1).
 
**Multa em dinheiro é o instrumento do lado do cliente; distribuição é o instrumento
do lado do fornecedor.** Descontar multa do repasse de um pet shop pequeno e informal
tem custo de relação altíssimo para um valor irrisório. Marketplaces maduros (iFood,
Uber) não multam o lado da oferta por cancelamento — degradam posicionamento e, no
limite, desativam.
 
### 1.1 ⚠️ Punição pressupõe liquidez de oferta
 
Com ~50 estabelecimentos, suspender um fornecedor pode significar **zero cobertura**
naquela região — e aí **a punição recai sobre o cliente**. Por isso o sequenciamento
de §8 separa *medir* de *punir*.
 
---
 
## 2. Regra transversal: **remarcar antes de estornar** ⚠️ *decidido*
 
> Vale para **qualquer** cancelamento, de qualquer origem.
 
Estorno é o último recurso, não o primeiro. Em todo cancelamento, a tela apresenta,
nesta ordem:
 
1. **Outros horários do mesmo fornecedor** — próximos livres, remarcação em um clique.
2. **Outros pet shops na região** — ver §2.2.
3. **Cancelar e receber o estorno.**
Motivo de negócio: um estorno é uma transação perdida para os dois lados, e custa taxa
de gateway duas vezes (na cobrança e no estorno). Uma remarcação preserva a receita,
preserva a relação, e resolve melhor o problema do tutor — que quase nunca é *"não
quero mais"*, e sim *"não consigo neste horário"*.
 
### 2.1 ⚠️ Sugerir, não obstruir
 
**A opção de cancelar fica na mesma tela, a um toque, apenas visualmente secundária.**
Nunca escondida atrás de etapas.
 
Isto não é escrúpulo: se cancelar custa quatro toques e remarcar custa um, parte das
pessoas desiste e simplesmente **não aparece** — convertendo um cancelamento gratuito
e recuperável em uma ausência. Dificultar o cancelamento produz exatamente o problema
que todo este documento existe para reduzir.

> ✅ **As telas** *(`docs/arch/telas.md` §17.11.16, mock `tutor-agendamentos.html`)*: no
> detalhe, **Remarcar vem antes de Cancelar**; na tela de cancelar, a ordem desta seção, a
> retenção **por pet** com os valores que ficam e que voltam, e o botão principal **"Manter
> agendamento"** — cancelar continua a um toque. Textos em `marca-identidade.md` §6.3.
 
### 2.2 "Outros pet shops na região" no MVP = busca pré-filtrada, não transferência
 
Transferir uma reserva para outro fornecedor exige equivalência de catálogo,
tratamento de diferença de preço (**e decidir quem paga a diferença**), estorno e nova
cobrança. É pesado, e depende da densidade de oferta discutida em §1.1.
 
**Implementação de MVP:** um link que abre a busca **já filtrada** por região e pelas
mesmas categorias de serviço do agendamento cancelado. O cliente agenda normalmente,
e o estorno do original acontece em paralelo.
 
### 2.3 Remarcação preserva o pagamento
 
Remarcar **não estorna e recobra** — mantém a mesma transação, só troca o horário.
Economiza duas taxas de gateway e evita o risco de o cliente ficar sem o dinheiro no
intervalo.
 
Tecnicamente: **o mesmo `Agendamento` muda de `inicio`/`fim`/recurso**, com um evento
`REAGENDADO` no log. O **snapshot de preço não é recalculado** — é o mesmo serviço já
comprado, só que noutro horário (`architecture.md` §4.7).
 
**Restrição de MVP:** só é remarcação se o valor do serviço não mudar (mesmos itens,
mesmo fornecedor; só a data/hora muda). Qualquer mudança de preço vira cancelamento +
novo agendamento pelo fluxo normal.
 
### 2.4 ⚠️ Remarcação tardia: no MVP o limite substitui a multa
 
**O princípio não mudou:** cancelamento e remarcação são o mesmo evento do ponto de
vista do fornecedor — **o slot foi perdido igual**.
 
| Estágio | Remarcação com menos de 4h | Instrumento |
|---|---|---|
| **1 — MVP** | **livre**, sem retenção | **limite de quantidade** |
| **2** | **retém 25%**, cobrado à parte (§2.5) | dinheiro |
 
**Os dois limites do MVP** — *configuráveis*:
 
- **Máximo de 2 remarcações tardias por reserva.**
- **Horizonte de remarcação: 30 dias** a partir da data original.

> ✅ *(11/12/2026, Thábata — PR #142, T-027)* **O horizonte vale só para a remarcação tardia**,
> contado da data do **primeiro** horário combinado da reserva. A remarcação com mais de 4h
> segue a antecedência máxima de qualquer agendamento (30 dias a partir de hoje). Parâmetros:
> `REMARCACOES_TARDIAS_POR_RESERVA` e `REMARCACAO_HORIZONTE_DIAS`; "tardia" usa o mesmo
> `CANCELAMENTO_SEM_CUSTO_HORAS`.
**Por que o limite basta no MVP.** O que a multa impediria é a arbitragem: cancelar às
13h um banho das 15h custa 25%, remarcar custa zero, e a tutora repete indefinidamente.
**O teto de 2 fecha o "indefinidamente"** — depois disso ela cancela e paga os 25% do
mesmo jeito.
 
> ⚠️ **O custo de adiar:** no pior caso o fornecedor perde **3 horários** sem
> compensação. **É medição de piloto, não suposição** — **C12**.
 
### 2.5 A multa de remarcação tardia — *step 2*
 
> **Adiado.** Exige **cobrança avulsa** que o MVP não tem (`architecture.md`
> §4.16), e o limite do §2.4 cobre o caso enquanto isso.
 
**Por que ela não pode ser simplesmente retida da reserva:**
 
```
Maria pagou                     R$ 290,00
remarca às 13h → retém 25%      R$  72,50   → fornecedor
sobra em custódia               R$ 217,50
o banho de amanhã custa         R$ 290,00
                                ──────────
falta                           R$  72,50
```
 
**Desenho para o step 2:**
 
```
1. cliente escolhe o novo horário
2. a tela mostra a multa (25% do valor DESTE agendamento, §3.5)
3. cliente paga por Pix ou cartão — cobrança separada, a reserva original não é tocada
4. pagamento confirmado → o Agendamento move para o novo horário (§2.3)
5. não pagou ou desistiu → o agendamento fica onde está
```
 
Três propriedades que a tornam barata quando chegar a hora: **não entra em custódia**;
**vai 100% ao fornecedor**; **a reserva original fica intacta**.
 
> *Direção para as cobranças depois do serviço* (`docs/arch/roadmap.md` §8.4): o que só
> surge depois — a remarcação tardia entre eles — é registrado com prova, contestável em 24h
> úteis e cobrado no **cartão salvo**; recusada, ou sem cartão, vira **"saldo pendente"**, que
> bloqueia agendamento novo. O desenho acima é revisto com ela quando o step 2 começar.

> **Nota de sequenciamento:** é a **cobrança avulsa mais simples do produto**. Quando
> entrar, é o alicerce do *ajuste de valor durante o atendimento* (`docs/arch/roadmap.md` §8.6)
> e da *taxa por atraso do cliente* (`docs/arch/roadmap.md` §8.4). **Os três entram no mesmo step.**
 
---
 
## 3. Escada de retenção — cliente
 
| Situação | Retenção | Destino do valor retido | Quem paga a taxa do gateway |
|---|---|---|---|
| Remarca **ou** cancela com **mais de 4h** | 0% | — | **plataforma** |
| **Remarca** com **menos de 4h** | **0%** — consome 1 das 2 (§2.4) | — | ninguém — nada se move |
| **Cancela** com **menos de 4h** | **25%** | 100% ao fornecedor | **fornecedor** |
| **Não compareceu**, sem avisar | **50%** | 100% ao fornecedor | **fornecedor** |
 
Valores **configuráveis**, nunca hardcoded.

> ⚠️ **E o taxi dog segue o último pet ativo** *(P6 — `multiplos-pets.md` §3.5.1)*.
> Cancelar um pet de uma reserva com outros **não mexe no taxi dog** — nem desconto. Quando o
> cancelado (ou o ausente) é o **último pet ativo**, o taxi dog sai junto e **recebe a mesma linha
> desta escada**, aplicada sobre o valor dele. No cancelamento pelo fornecedor, estorno integral.
> Taxi dog **"Incluso"** não tem valor a reter.
 
**A escada continua monótona** — remarcar (0% + consome limite) < cancelar (25%) <
sumir (50%). É o que ensina o caminho certo.

> ✅ ***Duas exceções: sem retenção, mesmo com menos de 4h*** (`docs/telas.md`,
> perguntas 12 e 13; `docs/arch/modelagem-dados.md` 3.7.4, origem `CLIENTE` nas duas):
>
> 1. **O tutor cancela antes de fazer o Pix.** Nada foi pago, então não há o que reter: *"Você
>    ainda não fez o Pix desta reserva. Cancelar não custa nada, mesmo com menos de 4 horas."*
>    Se o Pix tiver sido feito e ainda não confirmado, o pet shop devolve o valor
>    (`tutor-agendamentos.html` C4). Vale até a reserva expirar (20 min, `docs/arch/modelagem-dados.md` 3.7.3).
> 2. **O pet faleceu** (`docs/arch/modelagem-dados.md` 3.3). As reservas futuras dele são canceladas **sem
>    custo, independentemente da antecedência**; numa reserva com outros pets, **o tutor escolhe
>    quais cancelar** (o que faleceu sempre; os outros vêm desmarcados), e o taxi dog segue o
>    último pet ativo (P6, `multiplos-pets.md` §3.5.1). Pix já pago: o pet shop devolve em até
>    24 horas, sem retenção. O pet shop vê *"Cancelada pelo tutor"*, sem o motivo.
 
### 3.0 ⚠️ A taxa do gateway sai de quem retém

> *Step 2: o MVP não tem gateway. Ver `architecture.md` §6.*
 
O fornecedor absorve a taxa do meio de pagamento (`docs/arch/financeiro.md` §14.1). Mas a regra
literal quebra num caso: **cancelamento com mais de 4h**, retenção 0%. A taxa já foi paga
e não volta — se o fornecedor absorvesse, ele ficaria **negativo num atendimento que nunca
existiu**.
 
> **A regra: a taxa sai de quem fica com dinheiro da reserva. Se ninguém retém, a
> plataforma absorve.**
 
**O fornecedor nunca fica negativo** — no pior caso recebe zero. E isto **fecha o C5 pelo
mesmo princípio**, em vez de ser exceção solta.
 
### 3.1 A plataforma abre mão da comissão sobre valor retido

> *O MVP não cobra comissão nenhuma (G64); a regra vale quando a
> comissão entrar. Ver `architecture.md` §6.*
 
**O valor retido vai integralmente para o fornecedor** (menos a taxa do gateway, §3.0).
 
Não é generosidade — é alinhamento de incentivo. Se a plataforma ganha comissão sobre
ausência, ela passa a ter ganho financeiro quando o sistema falha.
 
Efeito colateral: vira argumento de venda forte para o lado da oferta.
 
### 3.2 Referência de mercado
 
O padrão do setor de grooming e de salões é **50% para cancelamento tardio e 100% para
ausência**, com janelas de 24h a 48h.
 
**Por que ficamos abaixo do padrão:** esses casos são o *estabelecimento cobrando do
cliente dele*, numa relação de anos. Marketplace administra duas reputações, não uma.
 
### 3.3 Percentual, não valor fixo
 
A perda do fornecedor escala com a **duração do slot**.
 
### 3.4 Restrição de conta por reincidência
 
**Após 3 ocorrências em 90 dias**, a conta perde a capacidade de agendar até
**liberação manual pelo admin**. O contador **zera na liberação**.
 
**Dois gatilhos alimentam o contador:** **não comparecimento** (§4) e **reversão de peso**
(`catalogo-servicos.md` §4.5).
 
⚠️ **A reversão conta, a divergência não.**
 
> ⬜ **C13, após o piloto:** remarcação tardia repetida deveria alimentar este contador?
> Hoje não alimenta — o limite do §2.4 é por reserva, não por conta.
 
### 3.5 Cancelamento parcial
 
Com múltiplos pets, a retenção incide sobre o valor do **pet cancelado**, não sobre a
reserva inteira. ⚠️ **A taxa do gateway não se divide por pet** — `multiplos-pets.md` §3.5.
 
### 3.6 ✅ C6 — a retenção **não** é devolvida se o slot for reocupado
 
**O cenário:** Maria cancela às 13h um banho das 15h, retenção de 25%. O pet shop então
encaixa outro cliente às 15h e recebe duas vezes pelo mesmo horário. A Maria deveria
receber os R$ 72,50 de volta?
 
**Não. Três motivos, e o terceiro é o que decide:**
 
1. **O sistema não consegue saber.** O encaixe quase sempre entra pelo balcão, fora da
   plataforma.
2. **Se dependesse de autodeclaração do fornecedor**, ele teria incentivo direto para não
   declarar. Regra contra o próprio bolso de quem declara não funciona.
3. **A retenção não é indenização — é sinal de preço.** Ela existe para ensinar *"avise
   cedo"*. Se depender do que aconteceu depois, vira loteria, e **punição imprevisível não
   ensina nada**: a cliente não pode decidir cancelar contando com a sorte de aparecer um
   encaixe.
---
 
## 4. Não comparecimento — mecânica
 
### 4.1 ⚠️ Quando o cliente está atrasado e quando ele faltou
 
```
bloco da agenda:    15h00 ──────────── 15h30
tolerância:                                 └── +15 min
prazo do cliente:   até 15h45
```
 
**A tolerância é de 15 minutos**, configurável, e conta a partir do **fim do bloco**.
 
> ⚠️ **O adiantamento do fornecedor não encurta o prazo do cliente.**
 
| Situação | Contra o que se mede |
|---|---|
| Fornecedor **atrasa** | o **horário original**, nunca a última estimativa (§7.2) |
| Fornecedor **adianta** | o prazo do cliente **não encurta** |
 
Um princípio só: **a âncora é o que foi combinado, nunca o estado atual da operação** —
`architecture.md` §4.17.
 
**Consequência de interface:** o botão *"não compareceu"* **não existe no painel** antes
de `fim do bloco + tolerância`.
 
> ⚠️ **Não confundir com a tolerância de espera do motorista e da fila do móvel**
> (`notificacoes.md` §8) — **15 minutos**. O número coincide, a regra
> não: lá o recurso está **parado na porta, esperando**; aqui é o prazo do cliente, contado do fim
> do bloco.
>
> ⚠️ **No taxi dog vale este mesmo prazo**. O tutor que não desce na
> busca (`notificacoes.md` §5.12, N12) só pode ser declarado **não compareceu** depois de `fim do
> bloco + 15 min` — a busca acontece antes do bloco e não antecipa a âncora. O que acontece
> entre a busca e esse prazo está na **§4.4 (G63)**.
 
### 4.2 ⚠️ Quem declara é o fornecedor — e ele fica com o dinheiro
 
Vetor de fraude clássico, agravado por §3.1. Exige:
 
1. **Só pode declarar depois do prazo do cliente** (§4.1).
2. **Prazo para declarar** — até o fim do dia do atendimento. Se ninguém declarou, **só o dono** ainda
   declara, pelo aviso do atendimento em aberto, em até 2 dias (`NAO_COMPARECEU_DEPOIS_DO_DIA_DIAS`,
   `architecture.md` G142). Valem a mesma retenção e a mesma trava do taxi dog, e as 24 horas da
   contestação contam da declaração. De quem **excluiu a conta** a ausência não se declara mais: ele
   não seria avisado nem teria como contestar.
3. **Registro com timestamp e ator.**
4. **O cliente é notificado**, com o valor retido explicitado (`notificacoes.md` §10).
5. **Caminho de contestação** — botão na notificação, resolvido pelo admin no MVP.
6. **Taxa de ausência declarada por fornecedor é métrica de vigilância do admin.**
### 4.3 Dependência com o repasse
 
O repasse do valor retido só ocorre **depois de fechada a janela de contestação** — §6.3.

> *Step 2.* No MVP não há repasse: o valor já está com o fornecedor, e a retenção e a
> devolução são aplicadas por ele, pelo Pix. A janela de contestação continua valendo (§6).
>
> ✅ **Prazo e marcação da devolução, no MVP** *(13/12/2026, Thábata — `architecture.md`
> G143)*: o pet shop devolve o resto **em até 24 horas da declaração**; se a contestação for
> aceita, devolve os outros 50% **em até 24 horas da decisão do admin**. As duas devoluções
> aparecem no cartão *"Devolver pelo Pix"* da agenda do dono e se marcam no *"Devolvi o Pix"*,
> com o valor editável, como a do cancelamento (`docs/arch/telas.md` §17.11.19 item 23a).

### 4.4 ✅ G63 — busca do taxi dog não realizada: o tutor não desceu

A ida do taxi dog acontece **antes** do bloco. Se o tutor não desce, o motorista segue a rota
(`notificacoes.md` §5.12) — e a pergunta é o que acontece com a reserva e com o dinheiro.

**1. Só se marca com prova.** *"Busca não realizada — tutor não desceu"* só aparece quando há
**os quatro**: `CHEGOU` registrado · mensagem *"desça"* enviada · **tentativa de contato
registrada** · **tolerância de espera vencida** (15 min, `notificacoes.md` §8). Antes disso a
opção **não existe** na tela. O botão **exige motivo**.

**2. A reserva não é cancelada na hora.** O tutor recebe o aviso (`notificacoes.md` §10) e tem
**15 minutos, a partir do aviso, para responder**:

| O tutor | O que acontece | Taxi dog | Remarcação tardia (§2.4) |
|---|---|---|---|
| **Responde, e o pet shop consegue voltar** | nada muda — **voltar é opção do pet shop, não obrigação** | segue | não consome |
| **Remarca sem taxi dog** | remarcação normal; o tutor leva o pet no horário novo | **fica com o pet shop** | **consome 1 das 2** |
| **Remarca com taxi dog** | a reserva original **encerra** — taxi dog **retido**, serviços **estornados integralmente** — e o tutor faz **uma reserva nova**, paga no ato, com o carrinho pré-preenchido | o original fica com o pet shop; **o tutor paga outro** | **não consome** |
| **Não comparece** | **não comparecimento pela regra de sempre** — 50% (§3), declarado no prazo de sempre: fim do bloco + 15 min (§4.1). **Sem regra especial** | segue os 50% (P6, `multiplos-pets.md` §3.5.1) | — |

> ⚠️ **"Levar o pet até a loja agora" não é opção oferecida.**
>
> ⚠️ **"Remarca com taxi dog" é resolvido sem cobrança avulsa** (corolário de escopo do MVP):
> nada de pedir dinheiro novo dentro da reserva antiga. Ela fecha, e a nova é uma compra comum,
> paga no ato, que guarda **referência à original** (`Reserva.originada_de`) — é o rastro de uma
> contestação. `architecture.md` G63.

**3. Busca não feita por culpa do pet shop** — sem motorista, veículo quebrado — é
**cancelamento pelo fornecedor** (§5): estorno integral, `origem = FORNECEDOR` (`docs/arch/modelagem-dados.md`
§3.7.4), qualquer que seja o `ator`.

> ✅ ***Construído na T-096*** (20/12/2026): *"Problema nosso"* no cartão da busca (X6), só o
> dono, motivo da lista fechada (§5.2: veículo, falta de profissional, outro); vale em qualquer
> estado do cartão até o tutor remarcar e enquanto nenhum pet da reserva está com o pet shop.
> Conta como *com o pet shop* também o *"A caminho"* da volta sem registro na ida (G159 (u)); só o *"Vi, não
> está no carro"* o desfaz, e o *"Cheguei"* na casa do tutor, nem ele.
> Todos os pets saem num toque só (uma linha no *"Devolver pelo Pix"*, valor inteiro com o taxi
> dog), conta na confiabilidade (§8) e o tutor recebe o `PROBLEMA_NOSSO` (`notificacoes.md`).
>
> ✅ ***"Remarca sem taxi dog", construído na T-096*** (20/12/2026): a tela de remarcar do tutor
> aberta pela busca, com os horários sem o deslocamento; o toque encerra o taxi dog
> (`Reserva.taxi_dog_encerrado_em`, decisão da Thábata) e move os pets numa transação só. O taxi
> dog fica com o pet shop e **não entra em linha nenhuma depois** — cancelar, ausência ou pet que
> faleceu não o devolvem nem o retêm pela escada. Recusa se o motorista está em outra parada da
> reserva. Nem o *"Fechar o dia"* depois disso devolve esse taxi dog: o tutor recebe os serviços
> (decisão da Thábata, 20/12/2026, G154 (a)).

**4. Taxi dog "Incluso"** (valor 0): **não há valor a reter.** A remarcação só consome a
remarcação tardia.

> *No MVP, "retido" e "estornado" acima são aplicados pelo pet shop, pelo Pix* (topo):
> o taxi dog retido já está com ele, e os serviços estornados ele devolve. Com o gateway (step 2),
> vira ordem de estorno sobre a subconta.

**5. Contestação:** a janela de **24 horas** que já existe (§6.3). A evidência é o que a
regra 1 exige: `CHEGOU`, a mensagem *"desça"* **com o status de entrega**, a tentativa de
contato e a espera registrada.
 
---
 
## 5. Cancelamento pelo fornecedor
 
### 5.1 Ele não quer cancelar um horário — quer fechar o dia
 
**Requisito de MVP frequentemente esquecido.** "Passou mal" derruba 8 horários. Se o
painel só permitir cancelamento individual, o comportamento real será cancelar dois e
não aparecer nos outros seis.
 
O painel precisa de **fechar agenda** (dia ou período), operando em lote.

✅ **A tela** *(`docs/arch/telas.md` §17.11.17)*: dia todo ou período, a lista de quem
é atingido, o motivo da lista fechada (§5.2), a prévia da mensagem — e entra **pela agenda do
dia** e **por Próximas semanas** (Vagas/Horários).
 
> ⚠️ **Isto só vale quando há reserva dentro.** Fechar um horário **livre** é gestão de
> agenda comum — `docs/arch/modelagem-dados.md` §3.5.3 — e a invariante é que **a primeira nunca pode
> apagar um horário reservado**.
 
### 5.2 ✅ C7 — motivo obrigatório, lista fechada
 
```
SAUDE
PROBLEMA_NO_VEICULO
PROBLEMA_NO_ESTABELECIMENTO
FALTA_DE_PROFISSIONAL
OUTRO                        ← exige texto, obrigatório
```
 
Lista fechada, não texto livre — é o que distingue imprevisto legítimo de descaso ao
avaliar confiabilidade (§8). `OUTRO` com texto obrigatório existe para a lista não
engessar a operação real; **se `OUTRO` virar maioria, a lista está errada** e é sinal para
revisá-la com dado do piloto.
 
### 5.3 Consequências imediatas — MVP

> *No MVP o estorno integral é devolvido **pelo pet shop, pelo Pix**,
> fora da plataforma; o estorno automático e a taxa do gateway são step 2. Ver
> `architecture.md` §6.*
 
| # | Ação |
|---|---|
| 1 | **Notificação imediata ao tutor** — WhatsApp, classificação `OPERACIONAL` |
| 2 | **Oferta de remarcação** conforme §2. **Não consome o limite do §2.4**: a origem é o fornecedor |
| 3 | **Estorno integral** se nada servir — sem o cliente precisar pedir. **No MVP, o pet shop devolve o valor inteiro pelo Pix, em até 24 horas**, fora da plataforma; automático só no step 2 |
| 4 | **Registro** — autor, motivo, antecedência, timestamp |

> ✅ ***Fechar o dia no MVP*** (`docs/arch/telas.md` §17.11.17; T-035). **Quem já
> pagou recebe o valor inteiro de volta: o pet shop devolve pelo Pix, em até 24 horas.** **Reservas
> aguardando Pix no dia fechado são canceladas sem nada a devolver**, com mensagem própria
> (`notificacoes.md` §10, *"Fechar o dia, reserva que ainda não foi paga"*). *"Fechar o dia"* é
> **só do dono**.

> ✅ ***A reserva paga no fechamento — decisão da Thábata, 13/12/2026 (T-035).***
> - **Cancela na hora** (`CANCELADO`, ator e origem `FORNECEDOR`, motivo C7) — e **remarcar leva o
>   Pix**: o tutor escolhe outro horário livre **do mesmo pet shop**, para os mesmos pets e
>   serviços, e nasce uma **reserva nova já confirmada, sem Pix novo** (`originada_de` = a
>   fechada). É a linha 2 da tabela acima, sem consumir o limite do §2.4.
> - **Prazo para remarcar: 24 horas depois do fechamento** — `FECHAR_DIA_REMARCAR_HORAS`,
>   **congelado** no fechamento (`remarcar_ate`, §4.17 do `architecture.md`).
> - **A devolução** (linha 3): quando o tutor toca *"Prefiro a devolução"*, ou quando o prazo
>   passa sem escolha, o pet shop devolve o valor inteiro pelo Pix em até 24 horas
>   (`FECHAR_DIA_DEVOLUCAO_HORAS`, **congelado** no fechamento como o prazo de remarcar) — contadas
>   da recusa ou do fim do prazo. O dono vê o cartão
>   *"Devolver pelo Pix"* no topo da agenda do dia e marca *"Devolvi o Pix"* (sem desfazer, como o
>   *"Recebi o Pix"*).
> - **A reserva é a unidade** (o Pix é um só): atingida quando um pet dela cai no período, e então
>   todos os pets dela que ainda vão são cancelados. **A reserva com um pet que já chegou, começou,
>   já foi atendido ou não compareceu, ou que está numa viagem do taxi dog com história fica
>   inteira** fora do fechamento — a tela diz, e o dono resolve com o cliente (`architecture.md`
>   G136 (b)). Com um pet já atendido, devolver "o valor inteiro" devolveria o banho feito (ou a
>   retenção do §3); cancelar só os outros dividiria o Pix (revisores da T-035).
> - **O período fecha junto**, na mesma transação: no Pet Shop, bloqueio nos pedaços livres, e o
>   pedaço onde ficou cliente fecha quando ele sai (a rede do *"Só por um período"*, que passa a
>   rodar também depois do *"Concluir"* — quem fica é quem já está no banho); no Pet Móvel,
>   a parada que ficou sem cliente fecha e a que ficou com cliente sai da venda.
> - **Quem não tinha pago** lê *"não há nada a pagar"* — e, se já tinha feito o Pix sem a
>   confirmação do pet shop, *"fale com o {pet shop}"*, como na reserva expirada (exceção 1 do §3;
>   o resto do caso é o `architecture.md` G138 (c)).

> ✅ ***Pausa do fornecedor e bloqueio do tutor não cancelam reservas*** *(o bloqueio do tutor é
> step 2; a pausa vale no MVP)*
> (`docs/arch/telas.md` §17.11.19 itens 18 e 19). **Pausar** só tira o fornecedor da busca e impede
> reservas novas — o dono pausado continua atendendo o que já foi vendido; cancelamento pela
> plataforma é step 2 (`docs/arch/roadmap.md` §8.25). **Bloquear o tutor** só impede reservas
> novas — ele vê, cancela e paga o que já tem.
 
✅ **C5 fechada:** a taxa do gateway **é absorvida pela plataforma**, porque ninguém retém
valor — regra geral em §3.0.
 
### 5.4 Sem multa em dinheiro para o fornecedor
 
Por §1. A consequência dele é reputacional e de distribuição (§8), não financeira.

### 5.5 ✅ Pedido de remarcação **não** é cancelamento do fornecedor

Quando o dono **muda o padrão** — o horário da loja ou o roteiro da van — e a mudança atinge
clientes agendados, ele não está fechando o dia: está **mudando a rotina**. Por isso o caminho é
outro (`docs/arch/telas.md` §17.11.11, `notificacoes.md` N13):

| | Fechar o dia (§5.1) | Pedido de remarcação |
|---|---|---|
| O agendamento | cancelado, com estorno integral | **continua valendo** |
| Sem resposta do cliente | — | **o horário antigo fica de pé** |
| O cliente pode | remarcar ou receber o estorno | escolher outro horário (2 sugestões ou *"Ver outros horários"*) **ou** cancelar com estorno integral |
| Conta como cancelamento do fornecedor (§8) | **sim** | **não** |

- O dono escolhe **"Para sempre"** ou **"Só por um período"** (de/até), e a mensagem diz qual.
- Na agenda, o selo **"Remarcação pedida"**.

> ✅ **G61 — decidida.** O cancelamento e a remarcação feitos por esse caminho têm
> **origem própria** — `MUDANCA_AGENDA_FORNECEDOR`, nem CLIENTE nem FORNECEDOR
> (`docs/arch/modelagem-dados.md` §3.7.4): **estorno integral**, **não conta na confiabilidade do
> fornecedor** (§8) e **aparece separada nos relatórios**. **Remarcar por esse pedido não consome
> as 2 remarcações tardias** do cliente (§2.4).

> ✅ **Quem sai no *"Cancelar com estorno integral"*** *(decisão da Thábata, 19/12/2026, T-095 —
> `docs/status.md` §15, A101)*. O pedido cancela **só os pets que o cancelamento do tutor
> cancelaria** (§2): o pet com *"Chegou"*, o que já está em atendimento, o que está numa viagem
> montada do taxi dog e o que já passou do horário **ficam**.
>
> - **Cancela quem pode.** Cada pet que sai recebe **o valor dele inteiro** de volta (0%, G61).
>   Quem fica **é atendido**, e o **taxi dog continua com ele, sem desconto** (P6,
>   `multiplos-pets.md` §3.5.1) — por isso o valor que volta não inclui o taxi dog enquanto algum
>   pet ainda vai.
> - **A confirmação diz quem fica e por quê.** O título traz só quem sai (*"Cancelar o atendimento
>   da Mel?"*), uma linha por pet que fica (*"O Thor fica: já chegou ao pet shop."*) e o valor que
>   o pet shop devolve. **O número da tela é o aplicado** (`architecture.md` §4.18): se mudou entre
>   a tela e o toque, nada é cancelado e a tela mostra o novo.
> - **Sem pet que possa sair**, o botão não aparece e a tela diz por quê (*"Não dá para cancelar:
>   o Thor já chegou ao pet shop."*). O pedido continua aberto.
> - **O pet numa viagem** do taxi dog sai pelo pet shop, que o tira da viagem (G125 (b)). Se um
>   pet cancelado por esse caminho ainda estiver numa viagem, ele **sai da viagem** depois do
>   cancelamento — a mesma rede do pet que faleceu (A93) —, para o motorista não buscar quem não vem.
 
---
 
## 6. Repasse ao fornecedor ✅ *fechado*

> *Step 2: no MVP não há repasse, o Pix já cai na conta do fornecedor.
> A janela de contestação (§6.3) continua valendo para o não comparecimento. Ver
> `architecture.md` §6.*
 
### 6.1 Regra base
 
**O repasse só é feito após a conclusão do atendimento.** Antes disso o valor fica
retido na **subconta do fornecedor dentro do gateway**, nunca na conta da plataforma
(`docs/arch/roadmap.md` §9.3).
 
### 6.2 Ciclo: semanal, na segunda
 
**Fechamento semanal fixo, toda segunda**, levando os atendimentos cuja **janela de
contestação já fechou** (§6.3). Espera efetiva de 4 a 10 dias.
 
Para um negócio pequeno, **previsibilidade vale mais que velocidade** — e semanal já é
vantagem competitiva real contra os 30 dias da maquininha.
 
### 6.3 Janela de contestação: 24 horas corridas
 
✅ **24 horas corridas, contadas da declaração** do não comparecimento *(decisão da Thábata,
12/12/2026, T-034)*: fim de semana e
feriado **contam**, porque há pet shop que abre sábado e domingo. Parâmetro
`CONTESTACAO_HORAS`. Quem resolve é o **admin do Pet Hub**.
 
O ciclo de repasse é necessariamente **≥ a janela**.
 
### 6.4 Insight de negócio — velocidade de repasse é alavanca, e é receita futura
 
Reduzir o prazo é dos instrumentos mais eficazes para ganhar fornecedor, porque capital de
giro é a dor real do pet shop informal. Mais adiante vira **antecipação de recebíveis**.
 
---
 
## 7. Atraso do fornecedor — direito de recusa do cliente ⚠️ *decidido*
 
### 7.1 A regra
 
Quando o início do atendimento ultrapassa **1h30 do horário original**, o cliente
passa a ser **consultado, não apenas informado**:
 
> *"O atendimento do Thor está atrasado e deve começar por volta das 15h40. Você
> consegue aguardar?"*
> **[ Consigo aguardar ]  [ Não consigo ]**
 
Se recusar, aplica-se §2. Valor de 1h30 configurável.

> ✅ **O motivo do atraso muda só o texto.** Não muda origem, o direito de recusa com estorno
> integral a partir de 1h30, nem as métricas de confiabilidade do fornecedor — **trânsito é
> risco de quem monta o roteiro**. *(`notificacoes.md` §6.4.)*
 
### 7.2 Medir contra o horário **original**, nunca contra a última estimativa
 
Se o limiar for medido contra a estimativa mais recente, uma sequência de deslizes de
20 minutos nunca cruza 1h30 — e o cliente espera três horas sem jamais ser consultado.
É o problema do sapo na panela. **O horário original é a única âncora que não se move.**
 
### 7.3 Recusar não é cancelar — não há retenção
 
`ator = CLIENTE` · `origem = FORNECEDOR`. Estorno integral, e a taxa do gateway é da
plataforma (§3.0).
 
Se isso for tratado como cancelamento do cliente, a plataforma cobra multa de quem foi
prejudicado — o erro de percepção mais caro que este produto pode cometer.
 
### 7.4 A cascata — e quem a absorve
 
O atraso quase nunca nasce no fornecedor: o cliente 1 chega 40 minutos atrasado, a fila
desliza, e quem desiste é o cliente 4. **O cliente 4 não pode pagar pelo atraso do
cliente 1.** Quem absorve é o fornecedor.
 
✅ **C9 fechada:** a **taxa por atraso do cliente** (`docs/arch/roadmap.md` §8.4) fica no
**step 2**, junto com a multa de remarcação e o ajuste de valor — os três dependem do mesmo
mecanismo de cobrança avulsa (§2.5).
 
### 7.5 Gatilho — não depende do motor de recálculo de fila
 
Verificação periódica no motor de tempo: agendamento cujo horário original + 1h30 já passou
e que segue em `AGENDADO` dispara a consulta.
 
**Funciona mesmo quando o fornecedor não atualiza status** — exatamente o caso em que o
cliente está mais desamparado.

> ✅ ***O dono pode antecipar*** *(11/12/2026, Thábata, na Dúvida 3 da T-026)*. A consulta
> automática de 1h30 continua sendo a garantia do tutor, e não pode ser desligada. Antes
> dela, o **dono** (o responsável pela administração do negócio) pode mandar a mesma pergunta
> à mão, para um atendimento que ele já sabe que vai atrasar. Ele decide se o `OPERADOR` também
> pode mandar (permissão que o dono libera ou não). A pergunta enviada à mão tem o mesmo efeito
> da automática (§7.3: recusar não é cancelar, estorno integral), e a automática não repete a
> pergunta para quem já foi consultado. Tarefa: T-089.

> ✅ ***A consulta é do horário consultado*** *(14/12/2026, Thábata — `/code-review` da E4,
> A97 e A98)*.
> - **Vale antes do horário combinado.** A pergunta à mão sai antes dele, quando a fila já
>   deslizou, e o *"Não consigo"* é sem custo desde a consulta, sem esperar o horário passar.
>   A recusa vale para os pets `AGENDADO` da reserva consultada: a consulta é uma mensagem da
>   reserva, que fala dos pets (`notificacoes.md` §1.1).
> - **Se encerra na remarcação.** Remarcado o horário (pela consulta ou por outra porta), a
>   consulta velha não dá mais recusa sem custo nem remarcação como atraso do pet shop. O
>   horário novo é outro combinado (§7.2): se atrasar 1h30, tem a sua consulta. *"A automática
>   não repete a pergunta"* vale para o mesmo horário.
 
### 7.6 ✅ C8 — aviso prévio ao fornecedor: **sim, a 1h de atraso**
 
Trinta minutos antes de a plataforma consultar o cliente, o painel avisa:
 
> ⚠️ *"Você está 1h atrasado no atendimento do Thor. Avise o cliente, ou às 15h40 ele será
> consultado sobre remarcar."*
 
**Entra porque custa quase nada:** o canal já existe (é o painel, não WhatsApp — §9.1 de
`notificacoes.md`), e dá ao fornecedor a chance de resolver antes de a plataforma intervir.
 
É a escada de §8 aplicada em miniatura: **avisar antes de agir.**
 
---
 
## 8. Confiabilidade do fornecedor — escada de consequências
 
> ⚠️ **Estágio** = degrau dentro desta funcionalidade. Não confundir com **step 2**.
 
| Estágio | O que existe | Depende de |
|---|---|---|
| **1 — MVP** | Registro completo de cancelamentos e atrasos · métrica visível **para o próprio fornecedor** · painel de vigilância no admin · ação humana caso a caso | nada — só o registro |
| **2** | Alerta automático ao cruzar limiar · exibição pública da taxa no perfil | **volume** (§8.1) |
| **3** | Degradação de posicionamento na busca · suspensão temporária | **densidade de oferta** (§1.1) |
 
### 8.1 ✅ C10 — amostra mínima: **10 avaliações**, e a quantidade sempre visível
 
Com pouco volume, quem cancelou 1 de 3 agendamentos aparece com 33% — sem significado
estatístico e injusto com quem teve um azar.
 
**Amostra mínima: 10 avaliações.** Abaixo disso o pet shop aparece como
*"sem avaliações ainda"* e **não entra na ordenação por avaliação**.
 
> ⚠️ **E a nota nunca aparece sozinha.** Sempre `★ 4,8 · 12 avaliações`, nunca `★ 4,8`.
>
> Com amostra pequena, uma nota ruim derruba a média e o fornecedor carrega isso por meses.
> Exibir a quantidade deixa quem lê descontar a amostra sozinho — custa zero e é o que todo
> marketplace faz. É §4.20 de `architecture.md`: **o número precisa dizer o que decide.**
 
**Coletar agora, exibir depois** — §4.13.
 
### 8.2 Nota de percepção
 
O cliente é penalizado por cancelar em cima da hora. Se ele nunca vê sinal de que o
fornecedor também responde por algo, a plataforma é lida como *"me cobra e protege o
pet shop"*. **Informação já resolve**, a custo administrativo zero.
 
---
 
## 9. Consequência para o modelo de dados
 
> ✅ **Fechado na sub-decisão 3.7** de `docs/arch/modelagem-dados.md`. O dinheiro está no **`docs/arch/financeiro.md` §14**.
 
```
Agendamento
  status        AGUARDANDO_PAGAMENTO | AGENDADO | EM_ANDAMENTO
                | CONCLUIDO | CANCELADO | NAO_COMPARECEU | EXPIRADO
  confirmacao   AGUARDANDO | CONFIRMADO | NAO_RESPONDEU
 
AgendamentoEvento          append-only
  + motivo      enum, nulo exceto em cancelamento
  + origem      CLIENTE | FORNECEDOR | PLATAFORMA | SISTEMA
  + ator_tipo   CLIENTE | FORNECEDOR | ADMIN | SISTEMA
```
 
Cinco distinções que precisam existir no schema:
 
1. **Não comparecimento não é cancelamento.** Estado terminal distinto.
2. **Confirmação não é status.** É **termômetro, não portão**.
3. **Cancelamento e remarcação carregam a antecedência calculada**, não só o timestamp.
4. **Recusa por atraso é cancelamento com `origem = FORNECEDOR`** (§7.3). As métricas de
   §8 são calculadas sobre **`origem`**, nunca sobre `ator`.
5. **Retenção e repasse são níveis diferentes** — retenção incide sobre o *agendamento*
   (§3.5), repasse fecha sobre a *reserva* e o ciclo (§6). *(Repasse: step 2 — no MVP não há,
   §6.)*
---
 
## 10. Pendências
 
| # | Pendência | Situação |
|---|---|---|
| C5 | Taxa do gateway no estorno por cancelamento do fornecedor | ✅ **Plataforma** — regra geral em §3.0 *(07/09)* |
| C6 | Retenção devolvida se o slot for reocupado? | ✅ **Não** (§3.6) *(07/09)* |
| C7 | Lista de motivos de cancelamento do fornecedor | ✅ **Cinco, com `OUTRO` exigindo texto** (§5.2) *(07/09)* |
| C8 | Aviso prévio ao fornecedor antes de consultar o cliente | ✅ **Sim, a 1h de atraso** (§7.6) *(07/09)* |
| C9 | Antecipar a taxa por atraso do cliente | ✅ **Não — step 2**, com a multa e o ajuste (§7.4) *(07/09)* |
| C10 | Amostra mínima para exibir confiabilidade | ✅ **10 avaliações**, com a quantidade sempre visível (§8.1) *(07/09)* |
| **C12** | **Medir no piloto a frequência de remarcação tardia** — decide se a multa do §2.5 sobe na fila | ⬜ **após o piloto** |
| **C13** | Remarcação tardia repetida deve alimentar o contador de §3.4? | ⬜ **após o piloto** |
 
> **As duas que restam são medição, não decisão.** Fechá-las agora seria chute — é o
> desenho de `architecture.md` §4.13 funcionando.