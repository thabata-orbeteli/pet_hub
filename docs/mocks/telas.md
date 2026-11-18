# Mocks de tela — fila para o código

Mocks de revisão em HTML + Tailwind v4, só com os tokens de `docs/marca-identidade.md` §3.1. Abrem sozinhos no navegador (o CSS vai embutido). **São referência visual e de comportamento, não código para copiar:** a implementação é Django templates + HTMX + Tailwind.

| Arquivo | Tela | Etapa | Situação |
|---|---|---|---|
| `busca.html` · `busca-tablet-desktop.html` | Busca do tutor | E3.5 | ✅ celular, tablet e desktop validados em 14/11 |
| `carrinho.html` · `carrinho-tablet-desktop.html` | Carrinho com seletor de pagamento (Pix direto ao pet shop) | E3.5 | ✅ validados em 18/11 — seletor de pagamento nos quadros com horário, linhas da marca §6.1 de 18/11, sem expiração de 20 min, escala AAA |
| `checkout-pix.html` | Checkout (seletor) · Reserva criada: Aguardando confirmação do Pix / Confirmado / Reserva cancelada por falta de pagamento · espaço do QR (step 2) | E3.5 (T-013) | ✅ validada em 18/11 |
| `escolher-horario.html` · `escolher-horario-tablet-desktop.html` | Escolher horário | E3.5 | ✅ celular, tablet e desktop validados em 14/11 |
| `cadastro-pet.html` · `cadastro-pet-tablet-desktop.html` | Cadastro do pet | E3.5 | ✅ celular, tablet e desktop validados em 14/11 |
| `conta-tutor.html` · `conta-tutor-tablet-desktop.html` | Entrar · criar conta · minha conta | E3.5 | ✅ celular, tablet e desktop validados em 14/11 |
| `agenda-do-dia.html` | Agenda do dia (balcão) | E3.5 (T-017) | ✅ v3 validada em 18/11 — "Ligar" em todo cartão; "Pagamento pendente" com "Recebi o Pix" e "Cancelar por falta de pagamento" (só dono, com confirmação); dono × operador; E2 sem esmaecer; escala AAA |
| `vagas-e-horarios.html` | Vagas (Pet Móvel) · Horários (Pet Shop) · pedido de remarcação · página do tutor | E4 | ✅ 3 tamanhos · van opcional fechada com o arquiteto |
| `fila-do-dia.html` | Fila do dia: Chegou · No banho · Pronto · concluir · não compareceu · remanejar · atraso | E4 | ✅ validada em 14/11 · pendência 6 aberta |
| `taxi-dog.html` | Montagem das viagens (dono) e viagem em curso (motorista) | E4 / piloto | ✅ validada em 14/11 · pendência 6 aberta |
| `catalogo.html` | Catálogo em lote · tabela completa · o que atendo | antes do piloto aberto (G24) | ✅ validada em 14/11 |
| `resultado-do-mes.html` | Resultado do mês (margem por van / resultado da loja) | onda 1 | ✅ validada em 14/11 |
| `tutor-agendamentos.html` | Meus agendamentos · detalhe · cancelar · remarcar · consulta por atraso · avaliação · contestar não comparecimento · P5 no carrinho de celular · reserva cancelada por falta de pagamento | E4/E5 (cancelar e remarcar mexem em dinheiro) | ✅ validada em 18/11 — estado novo na lista (A) e no detalhe (K), status com ícone e palavra, escala AAA · pendência 5 aberta (C, E2, G ainda dizem "voltam para você", "Total pago") |
| `painel-fechar-relatorio-confiabilidade.html` | Fechar o dia com clientes · relatório básico · minha confiabilidade | E4 | ✅ validada em 14/11 |

**Fora dos mocks (ainda não dá para desenhar):** extrato e cartão — step 2, com o gateway. Lançamento de custos — Admin no piloto, tela própria na onda 2.
> ✅ **Revisto em 15/11/2026:** o pagamento do MVP é Pix direto ao pet shop, sem gateway — ver **Pendências para o designer (15/11/2026)**, no fim.

## Perguntas abertas que vieram das telas
1. ✅ **Catálogo (14/11) — revê o K6 (multiplicadores):** o dono digita **preço e tempo por porte** para cada serviço (como a tabela de balcão). A **pelagem** entra como acréscimo: **tempo a mais sempre** (agenda) e **valor a mais opcional** (chave "Cobro a mais por pelagem", porque há pet shop que não cobra). A tabela é gerada e o dono ajusta exceções; **ao gerar de novo, os ajustes à mão são mantidos** (aviso "3 valores ajustados à mão foram mantidos" + "Recalcular esses também"). "Incluso no banho": com banho não cobra, só soma o tempo; sozinho cobra o preço avulso. Docs: `catalogo-servicos.md` §5.6 e K6.
2. **Taxi dog (14/11):** ✅ tolerância do motorista de 10 → **15 min**.
   - **Busca:** ✅ substituído pelo **G63** (`cancelamentos.md` §4.4 · `architecture.md` §7). O cartão da busca passa por estados (1 motorista chegou · 2 15 min vencidos · 3 aguardando o tutor · 4 resposta do tutor · X "Problema nosso"). "Busca não realizada" só com as 4 provas; o pet shop **não** remarca nem cancela; "Mandar o motorista de novo" só depois de o tutor pedir. Telas: `taxi-dog.html` X5, X6, X8, X9, X11; tutor em `tutor-agendamentos.html` I1, I2, I3.
   - **Entrega:** ninguém em casa → o motorista segue as próximas entregas e **volta depois** para tentar de novo; o pet shop recebe aviso para falar com o tutor; o tutor é notificado em cada passo.
   - ✅ Dinheiro (G63): remarcar → o taxi dog de hoje fica com o pet shop (com taxi dog na nova data, paga de novo, como reserva nova); sem resposta → não comparecimento (50%) no prazo de sempre; "Problema nosso" → estorno integral.
   - ✅ A van do Pet Móvel também passa a **15 min** de tolerância (`notificacoes.md` §8: os dois iguais).
   - Templates novos de WhatsApp para esses avisos → G2.
4. ✅ **P5 no carrinho (multiplos-pets §3.2.2):** com 2+ pets e taxi dog, o carrinho pergunta como voltar ("Esperar e trazer juntos" padrão · "Trazer cada um quando ficar pronto"); a montagem das viagens mostra a preferência. Está no `carrinho.html` (celular, quadros 9 e 11), no `carrinho-tablet-desktop.html` e no `taxi-dog.html`; o quadro H1 de `tutor-agendamentos.html` é o mesmo trecho isolado.
5. ✅ **P6 — taxi dog segue o último pet ativo (multiplos-pets §3.5.1, decidido com o arquiteto em 14/11):** cancelar só um pet mantém o taxi dog sem desconto; cancelar o último leva o taxi dog junto com o mesmo desfecho (0% / 25%); não comparecimento do último = 50%; cancelamento pelo fornecedor = estorno integral; "Incluso" não tem valor. Telas: `tutor-agendamentos.html` quadros C2 e C3.
3. ✅ **Resultado do Pet Shop (14/11):** loja inteira no piloto; **por funcionário no step 2**; taxi dog sem corte próprio.
6. ✅ **Pix na agenda do dia (decidido com a Thábata em 18/11):** (a) **só o dono** vê o valor da reserva pendente e os botões "Recebi o Pix" e "Cancelar por falta de pagamento"; o OPERADOR vê o selo "Pagamento pendente" e o "Ligar" (§16.2 continua valendo para o valor). (b) "Cancelar por falta de pagamento" aparece **desde a criação da reserva, sem prazo**, e o cartão continua sem a hora em que o agendamento foi feito (§7.2 não muda); a confirmação pede para conferir o extrato e oferece "Ligar" antes. (c) "Recebi o Pix" **pede confirmação** (mostra o valor de novo) e **não tem desfazer**. → levar ao arquiteto (`architecture.md` §3.7.3 e §16.2, T-017).
7. **Microcopy de pagamento (aprovada em 18/11; a `marca-identidade.md` será atualizada pelo Claude Code com o mesmo texto):**
   - ✅ §6.1, antes de ter horário: *"Pagamento por Pix, direto ao pet shop."*
   - ✅ §6.1, embaixo de "Confirmar agendamento": *"Depois de confirmar, você vê a chave Pix do pet shop."*
   - ✅ §6.2, Pix pendente: *"Faça o Pix agora para garantir o horário. O pet shop confirma o recebimento, e a reserva passa para Confirmado. Se o Pix não chegar, o pet shop pode cancelar a reserva."*
   - ✅ §6.2, dois pets: *"Tudo certo, os banhos do Thor e da Lulu estão confirmados"* e *"Seus pets estão em boas mãos"*.
   - ✅ "Erro de pagamento" sai do MVP.
   - ✅ Painel: *"Recebeu este Pix?"*; o nome do tutor sem artigo (*"Ligar para Tata"*).
   - ✅ Tutor, reserva cancelada por falta de pagamento: *"Reserva cancelada: o pet shop não recebeu o Pix. Se você já pagou, fale com o {pet shop}."* + botão de contato do pet shop; sem valor retido e sem linguagem de multa.
8. ✅ **Agenda do dia, "Sem conexão" (18/11) — revê o esmaecido validado em 14/11:** a agenda **não fica mais esmaecida a 60%** (derrubava o contraste abaixo do AAA). Só a faixa vermelha avisa, com **"Atualizado às {hora}" em destaque dentro dela**; o "Atualizado às" do cabeçalho sai enquanto a faixa está na tela. Mock: `agenda-do-dia.html` E2. → a `marca-identidade.md` §7.2 (linha "Sem conexão desde {hora}") muda junto.
9. ✅ **Respondida pelo arquiteto em 18/11:**
   - **Aviso ao tutor: sim, nos dois casos.** Notificações novas **"Pix confirmado"** e **"Reserva cancelada por falta de pagamento"**, pelo motor da T-022 (só em log no MVP, até a Meta aprovar). No MVP o **M1 vira "Reserva criada"**, sai na criação e pede o Pix; quem diz "confirmado" passa a ser o "Pix confirmado". O texto atual do M1 ("Agendamento confirmado!", "Total pago") não vale no MVP → lista do G2. Notas atualizadas em `checkout-pix.html` R1 e `agenda-do-dia.html` D3.
   - **Telefone do pet shop:** campo novo de **telefone de contato no `Fornecedor`** (a unidade, não a `Empresa`), visível ao tutor. Entra na T-013, preenchido pelo seed para todo fornecedor; é o número do botão "Ligar para o {pet shop}" (`checkout-pix.html` X1–X3, `tutor-agendamentos.html` K). Coluna nova: não para a fila. `architecture.md` §3.9.1.
   - **Reserva cancelada em Meus agendamentos:** fica em **"Próximos" com o selo "Cancelada" até a data passar**, e depois vai para "Anteriores". **Vale para todo cancelamento**, de quem quer que seja. `architecture.md` §17.11.16 · T-016. Mock: `tutor-agendamentos.html` A.

> Regra de trabalho (14/11): toda tela em celular, tablet e desktop, nas versões Pet Móvel e Pet Shop (com e sem taxi dog). Onde o layout é idêntico entre as versões, o mock mostra uma versão por tamanho e diz isso na nota. Exceção: a tela do motorista do taxi dog é celular e tablet (sem desktop).

---

## Decisões de 14/11 — aplicadas nos docs

As Partes C a F (cadastro do pet e conta do tutor · Vagas e Horários com o pedido de remarcação · agenda do dia v2 · van opcional por horário) foram registradas em 14/11/2026: `architecture.md` §3.5.5.2, §3.5.5.10 e §17.11.6–§17.11.17 · `marca-identidade.md` §6.9–§6.11, §7.3–§7.4 · `cancelamentos.md` §5.5 · `notificacoes.md` N12, N13. Os detalhes só visuais ficam nos próprios mocks.

---

## Pendências para o designer (15/11/2026)

Decisões da conversa de arquitetura de 15/11 (`architecture.md` §6, linhas de 15/11): **no MVP o
pagamento é Pix direto ao pet shop, a plataforma não toca no dinheiro e não há gateway.**

> *16/11/2026:* **pendência aberta trava a tarefa da tela** (`docs/fila.md`, "Para se" de toda
> tarefa que constrói tela). Quando o designer resolve uma pendência, a linha dela é marcada aqui
> como resolvida: **✅ resolvida em {data}** e o mock que a resolve.

1. **Checkout:** seletor de pagamento com **Pix ativo**; **cartão, Apple Pay e Google Pay
   desabilitados, com "Em breve"**. — ✅ **resolvida em 18/11**: `checkout-pix.html` (K1–K3), `carrinho.html` (quadros 2, 5, 8, 9, 11) e `carrinho-tablet-desktop.html` (C2–C4).
2. **Pix no MVP:** a **chave do pet shop** + *"O pet shop confirma o recebimento"*. O layout já
   comporta a versão com QR code (step 2). — ✅ **resolvida em 18/11**: `checkout-pix.html` (R1–R7; R6 e R7 = espaço do QR).
3. **Tela "Reserva criada"** (sem mock): estados **"Aguardando confirmação do Pix"** e
   **"Confirmado"**. — ✅ **resolvida em 18/11**: `checkout-pix.html` (R1–R5, C1–C3 e, novo, X1–X3 "Reserva cancelada por falta de pagamento"); o mesmo estado em `tutor-agendamentos.html` (A e K).
4. **Agenda do dia:** **celular do tutor com "Ligar"** (dono e operador); **"Pagamento
   pendente" = Pix não confirmado**; botões **"Recebi o Pix"** e **"Cancelar por falta de
   pagamento"** (com confirmação). — ✅ **resolvida em 18/11**: `agenda-do-dia.html` v3 (M1–S5, D1–D5; regras na pergunta 6).
5. **Cancelar, remarcar e contestar:** retenção e estorno são devolvidos **pelo pet shop, fora da
   plataforma**. O texto diz quem devolve: *"O {pet shop} devolve R$ X pelo Pix"*. — ⬜ aberta (`tutor-agendamentos.html` C, C2, C3, E2, G).
6. **Tela do motorista e fila do dia:** o login é o do **OPERADOR da empresa** (sem login
   individual). **Não personalizar pela pessoa logada.** — ⬜ aberta (`fila-do-dia.html`, `taxi-dog.html`). Na agenda do dia já está aplicado (v3).
