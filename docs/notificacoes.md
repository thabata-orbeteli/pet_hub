# Pet Hub — Notificações, Taxi Dog e Fornecedor Móvel
 
> Especificação de **regras de negócio** para o ponto 6 da agenda de decisões
> (*Motor de notificações*) e para a parte de deslocamento/fila do ponto 2.
>
> **O desenho do motor** (varredura, idempotência, status de entrega) está em
> `docs/arch/motor-notificacoes.md` **§15**. Aqui ficam as regras e os textos.
>
> **Origem:** conhecimento de campo (Thábata) + desenho de régua
 
> ⚠️ **Todos os parâmetros deste documento são configuráveis.**
 
---
 
## 1. Princípio da régua
 
1. **Toda mensagem ou pede uma decisão, ou entrega informação nova.**
2. **Quem responde, ganha silêncio.** A régua *colapsa* quando o cliente confirma.
Corolário técnico: **o estado de confirmação do cliente é entrada do agendador.** O motor
não pode ser uma lista de disparos por horário — `docs/arch/motor-notificacoes.md` §15.1.
 
### 1.1 ⚠️ A régua opera sobre a **reserva**, não sobre cada agendamento
 
**Uma mensagem por reserva**, mencionando os pets. Exceção: eventos que acontecem só com
um pet — chamada da fila, conclusão, não comparecimento e o *"desça"* do taxi dog
(*"motorista a caminho"*, §10).

> ✅ ***O "desça" do taxi dog sai por pet*** *(Thábata, 12/12/2026, Dúvida 2 da T-031)*: é a
> prova *"desça enviada"* de cada pet no G63 e segue o template (*"buscar o **Thor**"*). Dois
> pets da mesma reserva na mesma parada geram duas linhas no log; juntar numa mensagem só é do
> template, antes da Meta (N11 (c), G2).
 
---
 
## 2. Régua de confirmação — cliente
 
| # | Momento | Pede | Botões | Dispara se |
|---|---|---|---|---|
| **M1** | No ato do agendamento | — (comprovante) | *Preciso desmarcar* | sempre |
| **M2** | 24h antes | **confirmação** | *Confirmar* · *Preciso desmarcar* | agendamento feito com > 26h |
| **M3** | Manhã do dia | lembrete | *Preciso desmarcar* | **só se** M2 não respondida **ou** atendimento após 12h |
| **M4** | 4h antes | ver §2.1 | ver §2.1 | agendamento feito com > 6h |
 
**M2 libera o horário com um dia de antecedência. M4 pega o imprevisto do dia** — e 4h
ainda é tempo hábil para o pet shop encaixar outro cliente.
 
### 2.1 M4 é ramificada — e não pede confirmação duas vezes
 
| Estado em M2 | Formato de M4 | Botões |
|---|---|---|
| **Confirmou** | Lembrete logístico | *Preciso desmarcar* |
| **Não respondeu** | Confirmação de verdade | *Confirmar* · *Preciso desmarcar* |
 
### 2.2 Regra de supressão por proximidade
 
**Uma mensagem não dispara se o agendamento foi criado há menos de ~2h dela.**
 
| Antecedência | Sequência efetiva |
|---|---|
| > 26h | M1 → M2 → [M3 condicional] → M4 |
| 6h a 26h | M1 → M4 |
| < 6h | só M1 |
 
### 2.3 Status de confirmação visível no painel do fornecedor
 
`AGUARDANDO` · `CONFIRMADO` · `NÃO RESPONDEU`. Um slot **NÃO RESPONDEU** às 4h é o sinal
para o pet shop ligar ou aceitar um encaixe.

**Na tela**: `CONFIRMADO` → **"Confirmado"** (o cliente respondeu que vai) ·
`AGUARDANDO` → **"Não confirmado"** (o lembrete foi enviado e o prazo para responder ainda não
acabou) · `NÃO RESPONDEU` → **"Sem resposta"** (o prazo acabou e o cliente não respondeu). **O
prazo e o envio do lembrete não mudam** — muda só o rótulo (`marca-identidade.md` §7.2).
 
### 2.4 ✅ N7 — reconfirmação de peso do filhote **não é mensagem, é tela**
 
O filhote muda de porte entre um banho e o outro, e **o peso decide o preço**.
 
**Por isso a pergunta não cabe na régua.** Perguntar por WhatsApp na véspera é tarde — a
reserva já foi paga, e mudar o valor depois exigiria cobrança avulsa, que o MVP não tem
(`architecture.md` §4.16).
 
**Quando entrar (step 2), entra no fluxo de agendamento**, na escolha do pet:
 
> *"O Thor ainda está com 4 kg?"* `[ Sim ]` `[ Atualizar ]`
 
**Consequência boa: não precisa de template novo.** É prevenção do ajuste de valor
(`docs/arch/roadmap.md` §8.6), e prevenção acontece antes do pagamento, não depois.
 
---
 
## 3. Janela de silêncio
 
**Janela permitida: 07:00 às 21:00.**
 
1. **Nenhum lembrete ou confirmação é enviado fora da janela.**
2. **Disparo que cai fora desliza para frente.** Nunca para trás.
3. **Nunca antecipa para o dia anterior.**
4. **Se o deslizamento passar do início do atendimento, não envia.**
| Atendimento | M4 calculada | M4 real | Antecedência efetiva |
|---|---|---|---|
| 07:00 | 03:00 | **não envia** | — (M2 cobriu) |
| 08:00 | 04:00 | 07:00 | 1h |
| 11:00 | 07:00 | 07:00 | 4h ✓ |
 
**Exceção obrigatória:** mensagens **operacionais** de atendimento em curso **não**
respeitam a janela. Se a van sai às 06:40 para uma busca às 07:00, o aviso é enviado.
 
Cada template tem classificação (`LEMBRETE` | `OPERACIONAL`).
 
> ⚠️ **O não-envio precisa ser registrado.** Uma M4 suprimida pela janela vira uma linha
> `SUPRIMIDA` com motivo, nunca silêncio — `docs/arch/motor-notificacoes.md` §15.2. Ausência de mensagem
> sem registro parece bug.
 
---
 
## 4. Janela de horário em vez de horário cravado — *decidido*
 
**O cliente vê e concorda com uma janela de 10 minutos.** Sem janela, ele ancora num
minuto exato e qualquer variação normal vira frustração.
 
> ⚠️ **A faixa é apresentação, não armazenamento** (`architecture.md` §4.5).
 
### 4.1 A grade da agenda é de 30 em 30 minutos
 
O fornecedor abre a agenda em **blocos de 30 minutos**; a duração é **arredondada para
cima**.
 
**Os minutos que sobram não são desperdício — são o colchão** que absorve o atraso.
 
**A grade existe para não criar expectativa falsa, não para ser exata.**
 
---
 
## 5. Taxi dog
 
> **Taxi dog = transporte.** O veículo busca o pet, leva ao pet shop fixo, e depois
> devolve. O pet não é atendido dentro do carro. **É serviço de fornecedor FIXO**, e é
> MVP (`architecture.md` §6).
>
> ✅ O preço tem três estados,
> por escolha do fornecedor — não oferece · oferece com taxa · oferece **incluso** (valor 0 no
> `taxi_dog` da reserva; na mensagem e na tela, **"Incluso"**, nunca "R$ 0,00") —
> `docs/arch/modelagem-dados.md` §3.5.4.
 
### 5.1 O problema de campo — o cliente não estar pronto
 
A falha não é o motorista atrasar: é **o motorista chegar e o cliente não estar pronto**.
Em prédio, descer leva 15 minutos, e o atraso é **cumulativo**.
 
```
SAIU  →  A_CAMINHO (~10 min)  →  CHEGOU  →  COM_O_PET / ENTREGUE
                  ↑
        é este clique que dispara "desça com o Thor"
```
 
**MVP: o clique é manual, feito pelo motorista.** O incentivo está alinhado — cada minuto
parado é a rota dele que atrasa.
 
### 5.2 ⚠️ A chamada é por viagem, nunca por endereço
 
**É comum haver vários pets no mesmo prédio, e o veículo comportar apenas X pets.**
 
Se a chamada for por endereço, sobra gente na calçada com cachorro esperando um carro que
não tem lugar. **Só recebem os pets alocados à viagem em curso.**
 
> ⚠️ **Capacidade conta pets, não clientes.** `multiplos-pets.md` §3.2.
 
### 5.3 ⚠️ O segundo problema de campo — o pet esperando
 
O pet shop com 4 banhistas atende 4 pets ao mesmo tempo, mas a van traz 6. Dois ficam na
gaiolinha esperando a vez.
 
**O que dói não é a rota. É o tempo total que o pet fica fora de casa:**
 
```
busca  →  espera na gaiolinha  →  atendimento  →  espera pela entrega  →  volta
```
 
O banho dura 1h e o pet fica fora 4h. **Toda a dor está nos dois "espera"** — e eles hoje
não aparecem para ninguém.
 
### 5.4 O que o MVP **não** constrói: otimizador
 
Roteirização com janelas de tempo é NP-difícil e precisa de dado real para calibrar. E há
um risco pior que o custo: **um otimizador mal calibrado promete horários que não cumpre.**
 
### 5.5 O que o MVP constrói: a conta visível
 
**⚠️ O sistema calcula, não compõe.** A viagem tem **uma janela de busca só**, e quem
monta é o **fornecedor**. Depois de montada, o sistema mostra a conta:
 
```
Viagem de busca — saída 13h30
🐕 Thor · atendimento 14h00 · espera  0 min
🐕 Mel  · atendimento 14h00 · espera  0 min
🐕 Bidu · atendimento 15h00 · espera ~50 min  ⚠️
🐕 Nina · atendimento 15h00 · espera ~50 min  ⚠️
```
 
**Nenhuma composição é bloqueada.** O sistema não tem opinião — ele só torna visível o que
hoje só aparece quando o tutor liga bravo.
 
**Fórmulas:**
 
```
espera na gaiolinha   = início do atendimento − (chegada prevista da busca)
previsão de retorno   = fim do atendimento + folga + deslocamento da volta
tempo fora de casa    = previsão de retorno − janela de busca
```
 
⚠️ **E o alerta da volta** quando pets da mesma reserva ficam em viagens diferentes —
`multiplos-pets.md` §3.2.1. Salvo quando juntos estoura o teto e o tutor preferiu a volta
separada (P5, `multiplos-pets.md` §3.2.2).
 
### 5.6 ✅ N8 — teto de tempo fora de casa: **minutos absolutos**
 
Cada fornecedor declara o próprio teto. Se a montagem da viagem estourar, o sistema
**alerta — não bloqueia**.
 
**O formato é minutos absolutos, não múltiplo da duração.**
 
Múltiplo é elegante e ilegível: *"2× a duração"* para um banho de 40 min dá 80 minutos, o
que é apertado demais para qualquer taxi dog, e para uma tosa de 3h dá 6 horas, que é
frouxo demais. **O número muda de significado conforme o serviço, e o dono não consegue
prever o que declarou.**
 
Ele pensa em tempo absoluto: *"não quero pet fora de casa mais de 4 horas."* É
`architecture.md` §4.21 — o campo existe para ele declarar o que já tem na cabeça.
 
**O teto é dele porque o tempo de atendimento é dele.** A plataforma nunca impõe a própria
régua.
 
> É o padrão de `cancelamentos.md` §8: **medir → alertar → punir.** Aqui a gente para no
> alerta.
 
### 5.7 O tutor vê a previsão de retorno
 
> Busca entre 13h30 e 13h40 · Previsão de retorno: **por volta das 16h30**
 
Mesma filosofia da faixa de 10 minutos e da grade de 30: **a expectativa nasce certa**.
 
### 5.8 Área de atendimento do taxi dog ≠ área de busca
 
| | Alcance |
|---|---|
| **Buscar pet shop** | O cliente procura onde quiser, inclusive em outra região |
| **Taxi dog** | O fornecedor atende **até uma determinada região**. Fora dela, o carrinho mostra *"Taxi dog fora do seu bairro"* |
 
**O pet shop continua aparecendo na busca para todo mundo** — fora da área, o carrinho mostra *"Taxi dog fora do seu bairro"*.
 
Reaproveita a entidade `Regiao`. ⚠️ **No taxi dog a unidade é o bairro**, e por isso a
curadoria de `BAIRRO` é **antes do piloto** (`architecture.md` G55, `docs/arch/modelagem-dados.md` §3.8.2).

> ✅ Para endereço fora do bairro atendido, **o carrinho
> mostra o estado correspondente** (*"Taxi dog fora do seu bairro"*) em vez de esconder o
> serviço (`docs/arch/modelagem-dados.md` §3.5.4.4).
 
### 5.9 Deslocamento: um número, depois vários
 
No MVP, **um tempo médio de deslocamento por fornecedor**. Refinado por região com dado
real (G12).
 
### 5.10 Consequência para o modelo de dados
 
```
Veiculo           fornecedor_id, apelido, placa, capacidade_pets
Profissional      + atende, dirige (bool)        ← as duas podem valer (G134)
ViagemTaxiDog     fornecedor_id, veiculo_id, motorista_id, data,
                  sentido (IDA | VOLTA), janela_inicio, janela_fim, ordem
ParadaTaxiDog     viagem_id, ordem, agendamento_id,
                  janela_inicio, janela_fim, [posicao ← nulo no MVP]
                  chegada_real, saida_real
```
 
> ✅ **As funções não são exclusivas** *(13/12/2026, G134)*: quem dá banho pode dirigir o taxi
> dog — só não no mesmo horário. `docs/arch/modelagem-dados.md` §3.2.
 
**O nome do motorista e a placa vão na mensagem de chamada** — é o que a pessoa confere na
janela antes de descer.
 
### 5.11 Coletar agora, otimizar depois
 
Registrar os **horários reais de cada etapa** — saiu, chegou, pegou o pet, iniciou,
terminou, saiu para entrega, entregou.
 
Em três meses isso vira **tempo real de deslocamento por região e por horário**, e a
otimização deixa de ser chute. **Step 2** (`docs/arch/roadmap.md` §8.10).

### 5.12 ✅ N12 — o tutor não desceu, ou não há ninguém em casa

Passada a tolerância de espera (**15 min**, §8), o motorista **não fica parado**: a rota dos
outros pets da viagem não pode pagar pelo atraso de um.

| Momento | O motorista | O pet shop | O tutor |
|---|---|---|---|
| **Busca** — o tutor não desceu | segue a rota | é avisado no painel para falar com o tutor e **registra a tentativa de contato**; com a prova completa, marca **"Busca não realizada"** (G63); se o tutor responder, **pode** mandar o motorista de novo (mesmo trajeto) — é opção, não obrigação | recebe **"Busca não realizada"** (§10) e tem **15 min** para responder |
| **Entrega** — ninguém em casa | segue as próximas entregas e **volta depois** para tentar de novo | é avisado no painel para falar com o tutor | notificado em cada passo |

> ✅ **A segunda entrega é feita pelo app** *(24/12/2026, Thábata)*: o pet que voltou para a loja
> entra em **outra volta do dia** pela montagem (*"Adicionar pet"*), e o aviso do painel some.
> A nova tentativa é **uma por viagem**: sem ninguém de novo, o pet volta para a loja, e a outra
> volta tem a sua.

> ⚠️ **O não comparecimento continua no prazo do `cancelamentos.md` §4.1** — fim do bloco +
> 15 min, também no taxi dog. A busca acontece antes do bloco, e o
> prazo dela **não antecipa** o do cliente: a âncora é o combinado (`architecture.md` §4.17).
>
> ✅ **O dinheiro da busca não realizada está fechado — G63** (`cancelamentos.md` §4.4): a reserva
> **não é cancelada na hora**; o tutor responde em 15 min e escolhe entre remarcar sem taxi dog,
> remarcar com taxi dog (reserva nova) ou não comparecer pela regra de sempre.

**Os textos dessas mensagens ainda não existem** — templates novos, a submeter com o **G2**. O
aviso ao pet shop é **no painel**, nunca WhatsApp (N3, §9.1).
 
---
 
## 6. Fornecedor móvel — a fila ⚠️ *cenário diferente do taxi dog*
 
> **A van é o pet shop.** Ela vai ao endereço do cliente e o serviço acontece dentro dela,
> **um pet por vez**.
 
### 6.1 O gatilho não tem relação com localização
 
O que determina quando o próximo cliente desce é **o término do atendimento anterior**.
 
```
Pet 1 em atendimento  →  operador conclui  →  chamada do Pet 2  →  ...
```
 
**GPS é irrelevante aqui.** A discussão de aproximação (§7) vale **apenas para o taxi
dog**.

> ✅ **Como foi construído (T-088, 11/12/2026 — decisão da Thábata):** ao pé da letra. A
> conclusão chama o **seguinte imediato da fila da van no dia** (a mesma fila do deslize, §6.3),
> se a van ainda não o alcançou — sem olhar o horário dele. A folha da conclusão diz *"Concluir e
> chamar o {próximo}"* exatamente para esse pet (`docs/arch/telas.md` §17.11.12). **Não decidido
> — G126:** o primeiro da fila do dia não é chamado por ninguém, e depois de um buraco no roteiro
> (9h numa cidade, 14h noutra) a chamada sai horas antes. No MVP a mensagem fica só no log.
 
### 6.2 Consequência para o modelo de dados
 
```
ParadaMovel   fornecedor_id, regiao_id, data, horario_inicio, vagas
              (os agendamentos formam a fila, com ordem_fila)
Agendamento   + van_id     ← o recurso, atribuído pelo sistema
```
 
> ⚠️ A vaga declara **quantos atendimentos simultâneos**, não qual
> van. A van entra no `Agendamento`. `docs/arch/modelagem-dados.md` §3.5.5.
>
> ✅ A vaga **pode** nomear vans, opcionalmente (`ParadaMovelVan`,
> `docs/arch/modelagem-dados.md` §3.5.5.2 e §3.5.5.10) — é preferência de rota do dono. **A fila continua
> sendo por van atribuída** (`Agendamento.van_id`), e **nenhuma mensagem ao tutor cita a van**.
 
Estruturalmente diferente de `ViagemTaxiDog`: **cada van atende um pet por vez** e **não há
deslocamento entre pets da mesma vaga que o sistema precise modelar**.
 
### 6.3 ✅ N5 — o deslize da fila
 
| Deslize acumulado | O que acontece |
|---|---|
| **< 20 min** | nada — é o colchão da grade de 30 minutos (§4.1) |
| **≥ 20 min** | avisa: *"atrasamos, a van chega por volta das X"* |
| **a cada +30 min** adicionais | novo aviso — teto prático de ~3 mensagens |
| **≥ 1h30** | vira a **consulta com direito de recusa** (`cancelamentos.md` §7) |
 
**Quem recebe:** os agendamentos daquela van cujo `inicio_previsto` ainda está no futuro.
Na prática, os próximos da fila.
 
**Por que 20 minutos:** é abaixo do que faz alguém se organizar em vão e acima do ruído
normal da grade. Avisar cada deslize de 5 minutos seria spam; não avisar nada até 1h30
deixa a pessoa esperando em casa sem saber.
 
⚠️ **O deslize escreve `inicio_previsto`, nunca `inicio`** — `docs/arch/modelagem-dados.md` §3.6.9. O
aviso fala do previsto; o direito de recusa mede contra o combinado.

### 6.4 ✅ N9 — o motivo do atraso

O aviso do §6.3 e a consulta de 1h30 dizem **por que**, quando o sistema sabe. O
motivo **muda só o texto** — não o gatilho, não o direito de recusa, não o dinheiro.

**O texto é escolhido pelo sistema, nesta ordem: trânsito confirmado → motivo deduzido →
genérico.** Ninguém escolhe o texto à mão.

| Variante | Quando sai |
|---|---|
| **Atendimento anterior demorou** *(deduzido, sem toque)* | o anterior da **mesma van** ainda está `EM_ANDAMENTO` além do previsto |
| **A caminho** *(deduzido, sem toque)* | o anterior está `CONCLUIDO` e a van ainda não chegou |
| **Trânsito** *(declarado **e** medido)* | o operador ligou **"Trânsito pesado hoje"** **e** `agora − conclusão do anterior da mesma van` > `Fornecedor.deslocamento_medio_minutos` |
| **Genérico** | nenhuma das anteriores — inclusive o **primeiro cliente do dia**, que não tem anterior para medir |

**Trânsito só com declaração + medição.** Só a declaração, ou só a medição, vira **"a
caminho"**: o botão sozinho não prova trânsito, e o relógio sozinho não distingue trânsito de
parada para um café. **Nunca afirmar trânsito sem ninguém ter informado.**

- **A declaração vale pelo dia** e desliga à meia-noite. É **por van e por data**
  (`docs/arch/modelagem-dados.md` §3.7.5).
- **O estimado evolui:** deslocamento médio declarado (**MVP**) → média real por região
  (**G12**, ~3 meses de dado) → **GPS com trânsito ao vivo** (**step 2**, com o app nativo,
  §7 e `architecture.md` §5).
- **Os botões `+15` `+30` `+45 min`** do operador ajustam o `inicio_previsto` do **próximo
  agendamento da van** — **nunca `inicio`** (`docs/arch/modelagem-dados.md` §3.6.9).
- **Os limites do §6.3 não mudam:** nada abaixo de 20 min de deslize; novo aviso a cada +30;
  consulta formal só em 1h30.
- **O que fica registrado:** o evento `ATRASO_INFORMADO` (`{motivo, minutos}`) no agendamento
  e a variante em `MensagemEnviada.template` (`docs/arch/modelagem-dados.md` §3.7.5 e `docs/arch/motor-notificacoes.md` §15.2).
- **Taxi dog:** mesma regra, no fluxo do motorista, ao lado de "A caminho" (§5.1).
- **Os textos de tela e de WhatsApp são os mesmos** — a fonte é
  `docs/marca-identidade.md` §6.4 (cliente) e §7.1 (controles do operador).
- **Efeito sobre confiabilidade e dinheiro: nenhum** — `cancelamentos.md` §7.

---
 
## 7. Gatilho por aproximação — step 2, e só para taxi dog
 
Disparar a chamada automaticamente quando o motorista estiver a X metros.
 
**Por que fica para depois:** exige rastreio de localização em background, que PWA não faz
de forma confiável. É um dos poucos motivos técnicos legítimos para o app nativo.
 
**Condição de disparo — nunca só o raio geográfico:**
 
```
(motorista dentro do raio da parada)
  E  (esta parada é a próxima da ordem)
  E  (este pet está alocado à viagem em curso)
```
 
A terceira condição é a de §5.2: raio sozinho notifica o prédio inteiro.
 
---
 
## 8. Tolerância de espera do motorista
 
**15 minutos**, configurável. Vale para o taxi dog **e** para a van do
fornecedor móvel — os dois iguais. Passou disso: §5.12 (N12).

> ⚠️ **Mesmo número, regra diferente** do prazo de chegada do cliente (`cancelamentos.md` §4.1):
> aqui o recurso está **parado na porta, esperando**; lá é o prazo do cliente, contado do **fim
> do bloco**, e é ele que decide o não comparecimento.
 
**Declarada na tela do agendamento e repetida na mensagem de chamada** — é isso que faz o
cliente descer antes, mais do que qualquer lembrete.
 
---
 
## 9. Canal e custo
 
### 9.1 ✅ N3 — o fornecedor **não** recebe WhatsApp, nem fora do expediente
 
**O pet shop está logado no painel.** Para ele, in-app + push do navegador.
 
**A exceção proposta — avisar por WhatsApp um agendamento novo fora do expediente — foi
recusada**, por três motivos:
 
1. **Ele abre o painel no início do dia**, e a agenda do dia está lá.
2. **Abrir o canal faz ele responder por WhatsApp** — e o produto decidiu que WhatsApp é
   canal de **notificação, não de atendimento** (`custos.md` §3.2). Uma mensagem nossa para
   ele convida a conversa que a gente não quer manter.

   > **Conversa em tempo real é step 2, por chat in-app** — tutor ↔ pet shop,
   > motorista ou equipe da van, só com a reserva em andamento e sem expor telefone; entra junto
   > com o login individual do profissional (`architecture.md` §6, `docs/arch/roadmap.md` §8.3). No MVP: botão
   > "Ligar" + as mensagens de passo daqui.
3. **Cada mensagem é paga**, e a partir de 01/10/2026 as de serviço também.
> ⚠️ **Mas com contrapartida obrigatória, e ela não é opcional:**
>
> - a **agenda do dia é a primeira tela** do painel, não um menu;
> - o destaque é o selo **"1ª vez"**, que marca só **cliente novo neste pet shop** — quem já foi
>   atendido por ele não recebe selo, e o cartão não mostra a hora em que o agendamento foi feito
>   (`docs/arch/telas.md` §17.11.5).
>
> Isso resolve o problema real — *"não vi que entrou"* — sem abrir o canal.

> ⚠️ **Risco registrado:** um agendamento novo de cliente antigo passar despercebido —
> exatamente o *"não vi que entrou"* acima (`architecture.md` **G56**).
 
### 9.2 Mensagem `utility` dentro de janela de atendimento aberta é gratuita
 
Quando o cliente **responde** a M2, abre uma janela de 24h. **A régua que pede resposta
cedo é também a mais barata.**
 
### 9.3 Ordem de grandeza
 
~R$ 0,15–0,25 por agendamento. Números atualizados em `custos.md` §3.
 
### 9.4 Sem BSP no MVP
 
**Cloud API da Meta diretamente.** ⚠️ Tarifas mudam (G15).
 
---
 
## 10. Templates ✅ *aprovados*
 
> **Regras gerais:** prazo sempre com **data e hora explícitas**, e botão de saída em toda
> mensagem.
>
> **O artigo vai dentro da variável** *(N10)*: `{{1}}` = "do Thor" | "da Lulu" |
> "de Mel", nunca "do {{1}}". O texto fixo do template aprovado pela Meta não muda de pet para
> pet, e o artigo depende do sexo — que é opcional (`marca-identidade.md` §5.2.1,
> `docs/arch/modelagem-dados.md` §3.3, G54).
>
> ⚠️ **Antes de submeter — dinheiro no MVP** *(`architecture.md` §6, G2)*. No MVP o
> tutor paga por Pix direto ao pet shop, e **retenção e devolução são aplicadas pelo pet shop**,
> fora da plataforma. Todo texto que fala em dinheiro precisa dizer **quem devolve**:
>
> | Template | Trecho a revisar |
> |---|---|
> | M1 — comprovante | ✅ **No MVP o M1 vira "Reserva criada"** — sai na criação e **pede o Pix**; *"Agendamento confirmado!"* e *"Total pago"* não valem no MVP. Quem diz "confirmado" é o *"Pix confirmado"*. Leva o prazo, **"Pague até as {hora}"** — o Pix tem 20 min (`docs/arch/modelagem-dados.md` §3.7.3; `docs/telas.md`, pergunta 12). Falta o texto final |
> | Reserva expirada | **usa o template "Reserva cancelada por falta de pagamento"** (abaixo) — a reserva que expira sem *"Recebi o Pix"* em 20 min tem o mesmo desfecho para o tutor |
> | Atraso acima de 1h30 | *"Cancelar sem custo"* — estorno integral, devolvido pelo pet shop |
> | Fornecedor cancelou | *"receba o estorno integral"* · `[ Quero o estorno ]` |
> | Busca não realizada (G63) | *"os serviços desta voltam integralmente"* · o taxi dog que fica com o pet shop |
> | Pedido de remarcação (N13) | *"cancelar com estorno integral"* |
> | Não comparecimento declarado | ✅ *"O {pet shop} devolve os outros R$ 145,00 pelo Pix, em até 24 horas."*; o prazo conta da declaração *(13/12/2026, Thábata, `architecture.md` G143)* |
> | Endereço novo da loja | texto novo, abaixo — o artigo de cada pet dentro da variável (N10) |
> | Fechar o dia, reserva que ainda não foi paga | texto novo, abaixo — *"não há nada a pagar"* |
>
> O modelo é o da tela, e a devolução tem prazo (`docs/telas.md`, pendência 5; `cancelamentos.md`,
> topo): **pelo Pix, em até 24 horas** — *"O {pet shop} devolve pelo Pix · R$ X"* + *"Em até 24
> horas, fora da {BRAND.name}. Se não chegar, fale com o pet shop."* Vale para todas as linhas
> acima, inclusive o *"Não comparecimento declarado"* (*"o {pet shop} devolve os outros R$ 145,00
> pelo Pix, em até 24 horas"*). *"Total pago"* vira *"Total da reserva"* (`marca-identidade.md`
> §6.3). No step 2, com o gateway, a devolução volta a ser automática e o texto volta a ser o de
> hoje.
 
### M1 — comprovante · `utility` · janela: não se aplica

> ⚠️ ***No MVP o M1 vira "Reserva criada"***: sai na criação e **pede o Pix**. O
> texto abaixo (*"Agendamento confirmado!"*, *"Total pago"*) é o do **step 2**, com o gateway; no
> MVP quem diz "confirmado" é o *"Pix confirmado"* (abaixo). Texto final do MVP na revisão do **G2**.
 
> ✅ Agendamento confirmado!
> **Thor** — banho e tosa na tesoura
> Sábado, 30/08, entre 14h00 e 14h10
> Amanda · Pet Shop Bicho Feliz
> Total pago: R$ 290,00
> Cancelamento sem custo até **sábado, 10h00**.
> `[ Preciso desmarcar ]`
 
*Com taxi dog, acrescentar:*
> 🚐 Busca entre 13h30 e 13h40 · Previsão de retorno: por volta das **16h30**
 
### M2 — confirmação 24h · `utility` · respeita janela
 
> Oi, Tata! O **Thor** tem horário amanhã, sábado, entre 14h00 e 14h10, com a Amanda.
> Está confirmado?
> `[ Confirmar ]` `[ Preciso desmarcar ]`
 
### M3 — lembrete da manhã · `utility` · respeita janela
 
> Bom dia! Hoje é o dia do **Thor** — entre 14h00 e 14h10, com a Amanda.
> Cancelamento sem custo até **10h00**.
> `[ Preciso desmarcar ]`
 
### M4a — lembrete logístico (confirmou) · `utility` · respeita janela
 
> Faltam 4h para o **Thor**! Chegada entre 14h00 e 14h10, no Pet Shop Bicho Feliz.
> `[ Preciso desmarcar ]`
 
### M4b — confirmação 4h (não respondeu) · `utility` · respeita janela
 
> Tata, ainda não recebemos sua confirmação do **Thor**, hoje entre 14h00 e 14h10.
> Você vem?
> `[ Confirmar ]` `[ Preciso desmarcar ]`
> Depois das **10h00**, o cancelamento tem retenção de 25%.
 
### Taxi dog — motorista a caminho · `utility` · **não** respeita janela
 
> 🚐 O **Carlos** está a caminho e chega em cerca de **10 minutos** para buscar o **Thor**.
> Veículo: Fiat Fiorino branca · **ABC-1D23**
> Pode descer! Ele aguarda até **15 minutos** no local.
 
*Variação para a entrega: "…para entregar o **Thor**."*
 
### Móvel — sua vez · `utility` · **não** respeita janela
 
> 🚐 É a vez do **Thor**! A van está no local e pode recebê-lo agora.
> Aguardamos até **15 minutos**.
 
### Móvel — a fila atrasou · `utility` · **não** respeita janela
 
> 🚐 A fila atrasou um pouco. O **Thor** deve ser atendido por volta das **15h20**, em vez
> de 14h50. Avisamos de novo se mudar.

*Disparo: §6.3 — a partir de 20 min de deslize, e a cada +30 min.*

**Variantes com motivo** *(§6.4)* — o corpo acima é a variante **genérica**; as
outras três **trocam a frase de abertura** pelo texto de `docs/marca-identidade.md` §6.4,
com a previsão em **faixa** (`{hora_inicio}`–`{hora_fim}`), nunca o minuto cravado:

| Variante | Texto (fonte: marca §6.4) |
|---|---|
| Anterior demorou | "O atendimento anterior levou mais tempo que o previsto. Nova previsão para o {pet}: entre {hora_inicio} e {hora_fim}. Avisamos de novo se mudar." |
| Trânsito | "A equipe pegou trânsito a caminho de vocês. Nova previsão: entre {hora_inicio} e {hora_fim}." |
| A caminho | "A equipe já está a caminho de vocês. Nova previsão: entre {hora_inicio} e {hora_fim}." |
| Genérico | "A equipe está um pouco atrasada. Nova previsão: entre {hora_inicio} e {hora_fim}." |

⚠️ *Cada variante é um template a submeter à Meta (G2); `MensagemEnviada.template` registra
qual saiu.*
 
### Atraso acima de 1h30 · `utility` · **não** respeita janela
 
> Tata, o atendimento do **Thor** está atrasado e deve começar por volta das **15h40**.
> Você consegue aguardar?
> `[ Consigo aguardar ]` `[ Não consigo ]`

**Variantes com motivo** *(§6.4)*: a mesma regra do template acima — trânsito
confirmado → motivo deduzido → genérico — troca a **frase que explica o atraso** pelo texto
correspondente de `docs/marca-identidade.md` §6.4; a pergunta e os botões não mudam. Na
tela, o equivalente é *"O atraso passou de {limite}. Você pode esperar ou cancelar sem
custo."* — `[ Vou esperar ]` `[ Cancelar sem custo ]`. **Recusar continua sendo estorno
integral, origem `FORNECEDOR`** (`cancelamentos.md` §7).
 
### Fornecedor cancelou · `utility` · **não** respeita janela
 
> Precisamos remarcar o **Thor** de sábado, 30/08 — o Pet Shop Bicho Feliz teve um
> imprevisto.
> Escolha outro horário ou receba o estorno integral.
> `[ Ver horários ]` `[ Quero o estorno ]`

> ✅ ***Fechar o dia, reserva paga, no MVP*** (`cancelamentos.md` §5.3,
> `docs/arch/telas.md` §17.11.17). **A devolução é pelo pet shop, pelo Pix, em até 24 horas.** O
> texto acima é o do step 2 (estorno automático); no MVP, *"receba o estorno integral"* e
> *"Quero o estorno"* não valem sem dizer quem devolve — a linha segue o modelo do topo
> do §10: *"O {pet shop} devolve o valor inteiro pelo Pix · R$ X"* + *"Em até 24 horas, fora da
> {BRAND.name}. Se não chegar, fale com o pet shop."* O texto final fica para a submissão (**G2**).

> ✅ ***O texto do MVP, desde a T-035*** (13/12/2026) — tipo `FECHOU_O_DIA`, template
> `FECHOU_O_DIA_PAGO`; da reserva, **uma** mensagem pelos pets cancelados juntos. Remarcar leva o
> Pix (`cancelamentos.md` §5.3), então o link é *"escolher outro horário"*, com o prazo congelado
> no fechamento:
>
> > O {pet shop} precisou cancelar o atendimento {do/da/de} {pet} de {dia}, {data}. Pedimos
> > desculpas. Escolha outro horário sem custo até {prazo}: {link}.
> > Se preferir não remarcar, o {pet shop} devolve o valor inteiro pelo Pix, em até 24 horas.
>
> A reserva nova que nasce levando o Pix **não recebe a M1** (que pede o Pix): a confirmação dela é
> o *"Remarcado"* (faixa 0), lido do evento `CRIADO` com `dados.pix_herdado_de`; a régua M2–M4
> segue normal. Simulada no MVP.

### Problema nosso: o pet shop cancelou a busca do taxi dog · `utility` · **não** respeita janela

Sai quando o dono toca *"Cancelar a busca por problema nosso"* no cartão da busca (`taxi-dog.html`
X6, `cancelamentos.md` §4.4 item 3): a busca não acontece por culpa do pet shop — veículo, falta de
motorista, outro motivo — e a reserva inteira é cancelada pelo fornecedor, com o valor integral de
volta (serviços e taxi dog). É o *"Fornecedor cancelou"* acima, **sem** *"Ver horários"*: o mock
não oferece remarcar levando o Pix (Dúvida do PR da T-096). Não respeita a janela pelo mesmo motivo:
o tutor está esperando o motorista.

> ✅ ***O texto do MVP, desde a T-096*** (20/12/2026) — tipo `PROBLEMA_NOSSO`; da reserva, **uma**
> mensagem pelos pets cancelados juntos. Template `PROBLEMA_NOSSO_PAGO`:
>
> > O {pet shop} não vai conseguir buscar {o/a} {pet} hoje, por um problema dele, e cancelou o
> > atendimento. Pedimos desculpas. O {pet shop} devolve o valor inteiro (serviços e taxi dog)
> > pelo Pix, em até 24 horas. Se não chegar, fale com o pet shop.
>
> Variante `PROBLEMA_NOSSO_PAGO_INCLUSO` (taxi dog *"Incluso"*, valor 0): *"devolve o valor
> inteiro pelo Pix"*, sem *"(serviços e taxi dog)"*. Variante `PROBLEMA_NOSSO_SEM_PIX` (reserva
> ainda `AGUARDANDO_PAGAMENTO`): a mesma primeira frase e *"Não há nada a pagar."*. O texto final fica para a submissão (**G2**). Simulada no MVP.

### O pet shop não atendeu, dito depois do dia · `utility` · **respeita** a janela

Sai quando o dono encerra um dia passado com *"O pet shop não atendeu"* (`architecture.md` G142). Tipo
`PROBLEMA_NOSSO`, template `PROBLEMA_NOSSO_NAO_ATENDEU`, uma por pet. Respeita a janela porque
ninguém está esperando. Texto provisório; o final fica para a submissão (**G2**). Simulada no MVP.

> O {pet shop} registrou que não atendeu {o/a} {pet} em {dia}, {data}, e cancelou o atendimento.
> Pedimos desculpas. O {pet shop} devolve o valor inteiro pelo Pix, em até 24 horas. Se não chegar,
> fale com o pet shop.

### Fechar o dia, reserva que ainda não foi paga · `utility` · **não** respeita janela

Sai quando o dono fecha o dia e a reserva ainda está `AGUARDANDO_PAGAMENTO`: ela é cancelada **sem
nada a devolver** (`cancelamentos.md` §5.3). Fura a janela pelo mesmo motivo do *"Fornecedor
cancelou"*. Simulada no MVP, aparece em *"Mensagens simuladas"* (`docs/arch/telas.md` §17.11.18).
Tipo `FECHOU_O_DIA`, template `FECHOU_O_DIA_SEM_PIX` (T-035) — o mesmo tipo da paga: o que
escolhe o texto é o estado do pet **antes** do cancelamento (o `de_status` do evento). O
`{link}` é o *"Agendar de novo"* do carrinho, com os mesmos pets.

> O {pet shop} precisou cancelar o atendimento {do/da/de} {pet} em {dia}, {data}. Pedimos
> desculpas. Como o Pix ainda não tinha sido feito, não há nada a pagar. Escolha outro
> horário: {link}.

### Endereço novo da loja · `utility` · respeita janela

Sai quando a dona **aprova** a mudança de endereço da loja (`docs/arch/telas.md` §17.11.19 itens 16
e 17), **uma por reserva futura** do pet shop. **Com vários pets, os nomes vão juntos, cada um com o
seu artigo.** Simulada no MVP, aparece em *"Mensagens simuladas"*.

> O {pet shop} mudou de endereço. O atendimento {do/da/de} {pet} em {dia}, {data}, entre
> {hora} e {hora + 10 min}, será em {endereço novo}.
> Qualquer dúvida, fale com o pet shop: {telefone}.

### Busca não realizada — o tutor não desceu · `utility` · **não** respeita janela — *G63*

Operacional de atendimento em curso — por isso fura a janela de silêncio (§3). Sai **quando o pet
shop marca "Busca não realizada"**, com a prova completa (`cancelamentos.md` §4.4). O que a
mensagem precisa dizer, e o texto final fica para a submissão (**G2**):

- que o motorista **esteve lá e esperou** (o horário do `CHEGOU` e a espera);
- que **a reserva continua de pé** e que o tutor tem **15 minutos para responder**;
- as opções: **remarcar sem taxi dog** (o valor do taxi dog fica com o pet shop) · **remarcar com
  taxi dog** (uma reserva nova, paga na hora; os serviços desta voltam integralmente) · avisar
  que consegue descer agora — e aí **o pet shop decide se volta**;
- que, sem resposta e sem o pet no horário, vale **o não comparecimento** de sempre (50%).

> ⚠️ **Nunca oferecer "levar o pet até a loja".** E o artigo do pet vai dentro da variável (N10).
> Com taxi dog **"Incluso"**, a mensagem não fala em valor retido.

### Pedido de remarcação (o dono mudou o horário ou o roteiro) · `utility` · respeita janela — *N13*

**Não é o "Fornecedor cancelou"** — o agendamento **continua valendo** (`cancelamentos.md` §5.5).
O que a mensagem precisa dizer, e o texto final fica para a submissão (**G2**):

- **se a mudança é pontual ou de vez** (o dono escolheu "Só por um período" ou "Para sempre");
- **2 horários livres parecidos** com o original, como **botões**, + *"Ver outros horários"*;
- que dá para **cancelar com estorno integral**;
- que, **sem resposta, o horário antigo continua valendo**.

**As sugestões não ficam reservadas**: se alguém ocupar antes, a página responde *"Esse horário
acabou de ser ocupado. Escolha outro."* Página do tutor em `marca-identidade.md` §6.11.

> ⚠️ **Template com botões** (quick reply / URL) — conferir os limites da Meta no **G2**.

### Remarcação confirmada · `utility` · respeita janela — *G125 (a)*

✅ *Decidido pela Thábata (13/12/2026, T-033):* **depois de remarcar, o tutor recebe a
confirmação da mudança, e o horário novo segue a régua normal.** Vale para a remarcação pela
tela do tutor e para o pedido de remarcação aceito (N13) — as duas são escolha do tutor.

> Pronto, remarcado! O **Thor** agora é **sábado, 30/08, entre 14h00 e 14h10**, com a Amanda,
> no Pet Shop Bicho Feliz.
> Você recebe os lembretes de sempre para o horário novo.

- **Uma por remarcação, da reserva** (§1.1): os pets movidos juntos levam uma mensagem só. A
  `faixa` é o número da remarcação na reserva (1, 2, 3…). Se o tutor remarcou de novo antes de a
  confirmação sair (ex.: as duas à noite, deslizadas para as 7h), **só a última confirma**.
- **A régua recomeça** (§2): M2, M3 e M4 do horário novo saem de novo, na faixa da remarcação; a
  supressão por proximidade (§2.2) conta **do momento da remarcação**, não da criação da reserva.
  A mensagem do horário velho que já saiu fica no log.
- **Não sai** se a reserva já não tem pet ativo quando a varredura passa (cancelou logo depois), nem
  depois do início novo (§3, regra 4). O texto final vai com o **G2**.
 
### Serviço concluído · `utility` · respeita janela
 
> ✅ O **Thor** está pronto! Atendimento concluído no Pet Shop Bicho Feliz.
> Como foi?
> `[ Avaliar ]`
 
*Com taxi dog, trocar por: "…e já está a caminho de casa."*
 
### Não comparecimento declarado · `utility` · respeita janela
 
> O Pet Shop Bicho Feliz registrou que o **Thor** não compareceu sábado, 30/08, entre
> 14h00 e 14h10.
> Do total de **R$ 290,00**, foi retido **50% — R$ 145,00**.
> O Pet Shop Bicho Feliz devolve os outros **R$ 145,00** pelo Pix, em até 24 horas.
> Não foi isso que aconteceu?
> `[ Contestar ]` — até **domingo, 31/08, 14h00**.
 
> ⚠️ **O total vem primeiro de propósito.** Com retenção de 50%, os dois valores são
> iguais — sem a referência do total, a mensagem parece erro de cálculo.
> `architecture.md` §4.20.
 
### Peso corrigido pelo pet shop · `utility` · respeita janela
 
> O Pet Shop Bicho Feliz pesou o **Thor**: **12 kg** (o cadastro dizia 8 kg).
> Atualizamos o perfil — o preço dos próximos banhos já sai certo, em qualquer pet shop.
 
> É a transparência que serve de dissuasão (`catalogo-servicos.md` §4.5), e por isso a
> mensagem é informativa, nunca acusatória.

### Pix confirmado · `utility` · respeita janela

Sai quando o pet shop toca **"Recebi o Pix"** na agenda do dia (`AGUARDANDO_PAGAMENTO` →
`AGENDADO`, `docs/arch/modelagem-dados.md` §3.7.3). É **informação nova**: a reserva está garantida. Não é
operacional de atendimento em curso, então respeita a janela de silêncio (§3). Por **reserva**
(§1.1), não por pet. O texto final fica para a submissão (**G2**), alinhado com a tela de
confirmação (`marca-identidade.md` §6.2) e com o M1 (ver *"Antes de submeter"*, no topo do §10).

### Reserva cancelada por falta de pagamento · `utility` · **não** respeita janela

Sai quando o pet shop toca **"Cancelar por falta de pagamento"** (`docs/arch/modelagem-dados.md` §3.7.3). Fura
a janela pelo mesmo motivo do *"Fornecedor cancelou"*: o tutor pode estar a caminho. O que a
mensagem precisa dizer, e o texto final fica para a submissão (**G2**):

- *"Reserva cancelada: o pet shop não recebeu o Pix. Se você já pagou, fale com o {pet shop}"*
  (`marca-identidade.md` §6.2);
- o **contato do pet shop**.

> ⚠️ **Nada de retenção, nem de "erro seu"**: não conta na confiabilidade de nenhum dos lados, e
> o horário volta a ficar livre. Se o tutor tinha pago, quem devolve é o pet shop (G65).

> ✅ ***Sai também quando a reserva expira*** (`docs/arch/modelagem-dados.md` §3.7.3;
> `docs/telas.md`, pergunta 12): sem *"Recebi o Pix"* em 20 min, a reserva vai a
> `EXPIRADO` com origem `SISTEMA` (T-067), e o tutor recebe **esta mesma mensagem**. Na tela ele vê
> *"Reserva expirada"*, com *"Se você já fez o Pix, fale com o {pet shop}."* (`marca-identidade.md`
> §6.2). O Pix pago depois do prazo é a borda **G71**.

> **As duas saem pelo motor de notificações (T-088)**, só em log no MVP, como as outras; os
> templates entram na fila da Meta junto com os demais (**G2**). A expirada e a cancelada são o
> mesmo tipo no log (`FALTA_PAGAMENTO`, `docs/arch/motor-notificacoes.md` §15.2).

### 10.1 E-mails — não são WhatsApp

Saem **por e-mail de verdade** no MVP (o WhatsApp real é step 2), pelo provedor de e-mail do
`docs/arch/hospedagem.md` §13.1 (**T-080**). Não passam pela Meta nem pela janela de silêncio.
O contato da equipe vem da configuração (`docs/arch/telas.md` §17.11.19 H).

| E-mail | Quando sai | O que diz |
|---|---|---|
| **Cadastro aprovado** | a dona aprova o cadastro do fornecedor (`docs/arch/telas.md` §17.11.19 item 7) no back-office (T-072) | que o cadastro foi aprovado e, se falta, *"Para aparecer na busca, falta montar o catálogo."* — **só o catálogo**: vaga aberta não é condição para aparecer (§17.11.19 item 6) *(13/12/2026, Thábata — Dúvida 3 da T-070)* |
| **Cadastro recusado** | a dona recusa, **com o motivo** | o motivo e o caminho para corrigir e reenviar |
| **Conta excluída** | **antes** de apagar o e-mail da conta (`docs/arch/seguranca-lgpd.md` §16.4.1) | *"Sua conta foi excluída"* + *"Se não foi você que pediu, fale com a equipe: {contato}"*; **sem prometer recuperação** |

> **No teste, sem domínio** *(09/12/2026 — G82)*: estes e-mails só chegam à Thábata. Aos
> fornecedores e tutores do teste, ela avisa pelo WhatsApp, à mão; senha esquecida vai pelo link
> gerado no back-office (T-072).

*O e-mail de recuperação de senha já está no `docs/arch/telas.md` §17.11.8 (T-014). Os textos
finais dos três entram com as tarefas (T-070, T-042) e vão ao advogado junto com o G60 (item 3).*
 
---
 
## 11. Pendências desta especificação
 
| # | Pendência | Situação |
|---|---|---|
| N1 | Janela de silêncio | ✅ **07:00–21:00** |
| N2 | Tolerância de espera do motorista / da fila | ✅ **15 minutos** (§8) |
| N3 | Fornecedor recebe WhatsApp fora do expediente? | ✅ **Não** — com contrapartida no painel (§9.1) |
| N4 | Textos dos templates | ✅ **Completos** — §10 |
| N5 | Deslize de fila abaixo de 1h30 | ✅ **≥ 20 min, e a cada +30** (§6.3) |
| N6 | Modelagem de `ViagemTaxiDog` e `ParadaMovel` | ✅ `docs/arch/modelagem-dados.md` **3.5.4** e **3.5.5** |
| N7 | Onde a reconfirmação de peso de filhote encaixa | ✅ **Não é mensagem, é tela** (§2.4) |
| N8 | Formato do teto de tempo fora de casa | ✅ **Minutos absolutos** (§5.6) |
| N9 | O aviso de atraso diz o motivo? | ✅ **Sim, em quatro variantes**; trânsito só com declaração **e** medição (§6.4) |
| N10 | Onde vai o artigo do pet nos templates? | ✅ **Dentro da variável** — `{{1}}` = "do Thor" \| "da Lulu" \| "de Mel" (§10) |
| N11 | ⬜ **Volta separada do taxi dog (P5, `multiplos-pets.md` §3.2.2): a previsão de retorno e o aviso de entrega saem por pet?** Hoje não: **(a)** a previsão de retorno é uma por reserva (M1, §5.7) — com a volta separada são dois horários, e o tutor não é avisado quando a montagem separa; **(b)** *"Serviço concluído"* com taxi dog diz *"já está a caminho de casa"*, falso para o pet que espera o outro para voltar junto; **(c)** o *"motorista a caminho"* da entrega é por viagem (§5.2), mas não está dito se lista só os pets daquela viagem | Antes de submeter os templates à Meta |
 | N12 | Taxi dog: tutor não desceu na busca / ninguém em casa na entrega | ✅ **O motorista segue a rota**; o pet shop é avisado no painel; o tutor, em cada passo; não comparecimento só pelo `cancelamentos.md` §4.1 (§5.12) · o dinheiro da busca não realizada: **G63**, `cancelamentos.md` §4.4 |
| N13 | Mensagem quando o dono muda horário ou roteiro que atinge cliente | ✅ **Pedido de remarcação** — pontual ou de vez, 2 sugestões em botões, sem resposta o horário fica (§10) |

**Uma pendência aberta neste documento: N11.** Os templates novos do N12 e do N13 vão com o
**G2**, e também os dois de pagamento do MVP — *"Pix confirmado"* e *"Reserva cancelada por
falta de pagamento"* (§10).
 
---
 
## 12. Fora do escopo desta especificação
 
- **Otimizador de rota e composição automática de viagem** (§5.4) — step 2, sobre dado
  real (§5.11).
- **Gatilho por aproximação (GPS)** — §7, exige app nativo.
- **Taxa por atraso do cliente** — step 2 (`cancelamentos.md` §7.4).
- **Reconfirmação de peso de filhote** — step 2, e é tela, não mensagem (§2.4).