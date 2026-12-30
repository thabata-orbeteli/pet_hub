> Recortado de `docs/architecture.md`. A numeração da seção é a
> original e **não muda**.
> Negócio e produto: `docs/produto.md`. Núcleo técnico: `docs/architecture.md`.

## 15. Ponto 6 — Motor de notificações ✅
 
> As **regras e os textos** estão em `docs/notificacoes.md`. Aqui está o **motor**.
 
### 15.1 O motor **varre**, não agenda
 
| | Como funciona | Problema |
|---|---|---|
| Fila de disparos | ao criar a reserva, agenda M1–M4 na fila | toda mudança precisa **desagendar**. Esqueceu um → mensagem de reserva cancelada |
| ✅ **Varredura** | a cada minuto: *"quais reservas precisam de qual mensagem agora?"* | uma query por minuto |
 
**A varredura ganha pelo mesmo motivo de `architecture.md` §4.17:** o estado atual é a verdade. Reserva
cancelada simplesmente não é selecionada — **não há nada para lembrar de desfazer**.
 
O volume é minúsculo; a query roda no worker (`docs/arch/concorrencia-agenda.md` §10.4).
 
### 15.2 `MensagemEnviada` — a trava é a mesma do webhook
 
```
MensagemEnviada
  reserva_id · agendamento_id      ← nulo quando é por reserva (notificacoes.md §1.1)
  tipo            M1 | M2 | M3 | M4 | PIX_CONFIRMADO | FALTA_PAGAMENTO
                  | CHAMADA_FILA | CHAMADA_TAXI
                  | DESLIZE_FILA | ATRASO_1H30 | CONCLUIDO | NAO_COMPARECEU | PESO
                  | PEDIDO_REMARCAR (N13, T-024) | BUSCA_NAO_FEITA (G63, T-032)
                  | REMARCADO (G125 (a), T-033) | FECHOU_O_DIA (T-035)
                  | ENDERECO_NOVO (T-076) | PROBLEMA_NOSSO (T-096: da reserva, faixa 0, sem janela · G142: por pet, com janela)
  template        qual variante foi usada (M4a × M4b · e, no atraso, a variante de
                  motivo: ANTERIOR_DEMOROU | TRANSITO | A_CAMINHO | GENERICO — 14/11)
  enviada_em · id_externo
  status_entrega  SIMULADA | ENVIADA | ENTREGUE | LIDA | FALHOU | SUPRIMIDA
  motivo_supressao  JANELA_DE_SILENCIO | PASSOU_DO_MOMENTO | PRAZO_DO_PIX
                                                             ← só na SUPRIMIDA (CHECK)
  faixa           0, salvo no DESLIZE_FILA, no PEDIDO_REMARCAR, na CHAMADA_TAXI,
                  na BUSCA_NAO_FEITA, no REMARCADO, na M2–M4 e na ATRASO_1H30 da reserva
                  remarcada (abaixo) e no ENDERECO_NOVO (a vez da aprovação de endereço do
                  pet shop: 1, 2…; só a última aprovação avisa, e só as reservas criadas
                  antes dela — T-076)
  UNIQUE (reserva_id, agendamento_id, tipo, faixa)     ← a trava
```

> ✅ **Como foi construído (T-022, 11/12/2026):** `SIMULADA` é o status do MVP — o motor decidiu
> enviar e o envio ficou só no log (envio real é step 2). O `UNIQUE` são **dois índices parciais**
> (`agendamento_id` nulo × preenchido), porque `NULL` não colide com `NULL` num `UNIQUE` comum.
> `PASSOU_DO_MOMENTO` registra a varredura que chegou mais de `NOTIFICACAO_ATRASO_MAXIMO_MINUTOS`
> depois do momento devido (worker parado): o texto já não vale, e o não-envio fica escrito (§4.23).
>
> ✅ **Exceção: a consulta de atraso (`ATRASO_1H30`) nunca vira `PASSOU_DO_MOMENTO`** *(12/12/2026,
> Thábata — T-089)*. Ela não é aviso, é um **direito do tutor** (`cancelamentos.md` §7): enquanto o
> pet segue `AGENDADO` no dia do atendimento, a varredura atrasada ainda pergunta. A consulta só sai
> até a meia-noite do dia. *"Fechar o dia"* é do dono, para um dia
> que ainda não passou, e não varre o dia de ontem. O pet esquecido em `AGENDADO` o dono encerra depois (**G142**,
> `architecture.md` §7): o *"pronto"* sai sempre `SUPRIMIDA` (`PASSOU_DO_MOMENTO`), e
> a conclusão não chama o próximo da van.
>
> ✅ **Uma consulta por horário combinado, não por reserva** *(14/12/2026, Thábata —
> `/code-review` da E4, A98; `cancelamentos.md` §7.5)*. A `faixa` da `ATRASO_1H30` é o número
> da remarcação da reserva — zero para o horário que nasceu com ela —, a mesma conta do
> `REMARCADO` e da M2–M4 (`remarcacao.remarcacoes_da_reserva`). Só a consulta da faixa de agora
> está aberta: remarcada a reserva, a consulta velha se encerra (não dá mais recusa sem custo),
> e o horário novo, se atrasar, é consultado na faixa seguinte.

> ✅ **As mensagens por evento (T-088, 11/12/2026):** o motor **lê o evento** (`AgendamentoEvento`,
> as transições do último dia) — quem o grava não chama ninguém. `→ AGENDADO` é o
> `PIX_CONFIRMADO`; `→ EXPIRADO` e `→ CANCELADO` com o motivo da falta de pagamento são o
> `FALTA_PAGAMENTO` — **um tipo só**, porque a expirada usa o mesmo template (`notificacoes.md` §10;
> a causa fica no evento); `→ CONCLUIDO` e `→ NAO_COMPARECEU` são por pet (§1.1, `agendamento`
> preenchido; a conclusão com taxi dog grava o template `CONCLUIDO_TAXI_DOG`); e a conclusão de um
> pet da van grava o `CHAMADA_FILA` do **seguinte imediato da fila da van no dia**, se a van ainda
> não o alcançou (`notificacoes.md` §6.1; o primeiro do dia e o buraco no roteiro são o **G126**). O
> momento da mensagem é o do evento; a janela é a do cabeçalho de cada template; a regra 4 (§15.3)
> vale só no *Pix confirmado*, a única que é aviso antes do atendimento. `PRAZO_DO_PIX` é a M1 que
> chegaria depois de `pix_expira_em` (o atraso máximo, 30 min, é maior que o prazo do Pix, 20 min):
> nunca a chave Pix vencida (`docs/arch/modelagem-dados.md` §3.7.3). **Uma reserva não derruba a
> passada:** cada reserva da régua e cada evento calculam num `try` próprio, o erro vai ao log com o
> id da reserva, o resto é gravado e a passada termina com erro — a `Failure` do worker que o bloco *"Saúde"*
> conta.
 
O `UNIQUE` é o que torna a varredura **idempotente**: rodar de minuto em minuto não manda
duas vezes. Mesma família de `docs/arch/financeiro.md` §14.3.
 
> ⚠️ **`SUPRIMIDA` não é enfeite.** Quando a janela de silêncio empurra a M4 para depois do
> atendimento e ela não é enviada, isso precisa ser **um fato registrado com motivo** —
> senão a ausência de mensagem parece bug. `architecture.md` §4.23.
 
> ⚠️ **`status_entrega` fecha o caso 5 da varredura.** Um 200 da Meta diz *"aceitei"*, não
> *"chegou"*. Template reprovado ou WABA bloqueada fazem a régua parar em silêncio — **o
> alerta dispara quando a taxa de falha sobe**, não quando uma mensagem falha.
 
⚠️ **O `DESLIZE_FILA` é a exceção ao `UNIQUE` simples:** ele pode repetir a cada faixa de
+30 min (`notificacoes.md` §6.3). A chave inclui a faixa.

> ✅ **`PEDIDO_REMARCAR` (N13, T-024, 11/12/2026)** — a segunda exceção: **uma por mudança do
> dono** que atinge a reserva, e a `faixa` conta (1, 2, 3…). Não é a varredura que grava: é o
> próprio pedido de remarcação, depois do commit da mudança, com a Reserva travada (a conta da
> faixa não corre). `enviada_em` = agora deslizado para a janela; se o deslize passar do
> horário atingido, **`SUPRIMIDA` com `JANELA_DE_SILENCIO`**, sem `enviada_em`. No MVP a
> `enviada_em` futura (deslizada) fica no log como `SIMULADA`; com o envio real (G2, step 2)
> ela precisa de um estado *"agendada"* e de quem envie na hora — **G129 (d)**.
>
> ✅ **`CHAMADA_TAXI` (T-031, 12/12/2026)** — a terceira: o *"desça"* do taxi dog sai **por pet**,
> e o mesmo pet é chamado na ida, na volta e na nova tentativa da entrega. A `faixa` é a **vez da
> chamada** daquele pet (1, 2, 3…), contada pelo toque *"A caminho"* e gravada no evento
> (`dados["vez"]`). Quem grava é a varredura, lendo o evento `PASSO_TAXI_DOG`; a variante vai no
> `template` (`CHAMADA_TAXI_BUSCA` · `CHAMADA_TAXI_ENTREGA`). Operacional: não espera a janela.
>
> ✅ **`BUSCA_NAO_FEITA` (G63, T-032, 12/12/2026)** — a quarta: da **reserva**, faixa **1** quando o
> pet shop marca *"Busca não realizada"* (as opções e o prazo) e faixa **2** quando ele responde
> *"Não consigo voltar"* (as opções que sobram, `tutor-agendamentos.html` I3). A varredura grava,
> lendo o `PASSO_TAXI_DOG` com `passo = BUSCA_NAO_REALIZADA` · `VOLTA_RECUSADA`; a variante vai no
> `template` (`BUSCA_NAO_FEITA` · `BUSCA_NAO_VOLTA`, e `_INCLUSO` com o taxi dog incluso, sem valor
> retido). Operacional: não espera a janela. Os textos finais vão com o G2 (G132 (e)).
>
> ✅ **`REMARCADO` e a régua que recomeça (G125 (a), T-033, 13/12/2026 — decisão da Thábata)** — a
> quinta: da **reserva**, faixa = **o número da remarcação** (as chamadas distintas do `remarcar`,
> pelo `dados.remarcacao` do evento `REAGENDADO`, na ordem da primeira gravação). A varredura grava
> lendo o `REAGENDADO`; respeita a janela e não sai depois do início novo. Na régua, **M2–M4 levam a
> faixa = quantas remarcações a reserva teve**, então a M2 do horário novo convive com a do velho
> na trava; a proximidade (`notificacoes.md` §2.2) conta da última remarcação. A M1 fica na faixa 0.
>
> ✅ **`FECHOU_O_DIA` e o Pix herdado (T-035, 13/12/2026)** — a sexta: da **reserva**, faixa 0,
> lida do `→ CANCELADO` com `dados.fechamento` (o filtro do `FALTA_PAGAMENTO` já não a pega: o
> motivo é C7, não a falta de pagamento). O template sai de `ReservaFechada.pago` — a mesma fonte
> da devolução, gravada na transação do fechamento (o `de_status` do evento fica só de reserva, com
> log): pago → `FECHOU_O_DIA_PAGO`, senão `FECHOU_O_DIA_SEM_PIX`. **Não** respeita a janela, como o *"Fornecedor
> cancelou"* (§15.3). A reserva que nasce levando o Pix (`cancelamentos.md` §5.3) **pula a M1** —
> ela pediria o Pix; a régua a reconhece por `ReservaFechada.reserva_nova` — e recebe o `REMARCADO`
> faixa 0, lido do `CRIADO` com `dados.pix_herdado_de` (respeita a janela; não sai depois do
> início). A varredura passa a ler o `CRIADO` só com essa chave. Remarcada de novo antes de a
> confirmação sair, vale só a do `REAGENDADO` (faixa 1 em diante): uma confirmação, a do horário
> que vale. Com o worker parado além da recuperação, o `FECHOU_O_DIA` vira `PASSOU_DO_MOMENTO` como
> a régua — decisão aberta no `architecture.md` G140.
 
### 15.3 A janela de silêncio vive no motor, não no template
 
A varredura calcula o momento devido; se cair fora de 07:00–21:00, **desliza para frente**;
se o deslize passar do início do atendimento, **não envia e registra `SUPRIMIDA`**.
 
**Templates `OPERACIONAL` ignoram a janela** — chamada da fila, motorista a caminho, atraso,
cancelamento pelo fornecedor.
 
### 15.4 O que este ponto fechou
 
| | Decisão |
|---|---|
| **N3** | fornecedor **não** recebe WhatsApp — com a agenda do dia na primeira tela como contrapartida. O destaque é o selo **"1ª vez"** (cliente novo neste pet shop) — risco no **G56** |
| **N5** | deslize da fila avisa a partir de **20 min**, e a cada **+30** |
| **N7** | reconfirmação de peso é **tela, não mensagem** — e por isso não precisa de template |
| **N8** | teto de tempo fora de casa em **minutos absolutos** |
| **Textos** | os quatro que faltavam, escritos — `notificacoes.md` §10 |
| **N10** | o artigo do pet vai **dentro** da variável do template: `{{1}}` = "do Thor" \| "da Lulu" \| "de Mel" — `notificacoes.md` §10 |
