# Mocks de tela — fila para o código

Mocks de revisão em HTML + Tailwind v4, só com os tokens de `docs/marca-identidade.md` §3.1. Abrem sozinhos no navegador (o CSS vai embutido). **São referência visual e de comportamento, não código para copiar:** a implementação é Django templates + HTMX + Tailwind.

| Arquivo | Tela | Etapa | Situação |
|---|---|---|---|
| `busca.html` · `busca-tablet-desktop.html` | Busca do tutor | E3.5 | ✅ celular, tablet e desktop validados em 14/11 |
| `carrinho.html` · `carrinho-tablet-desktop.html` | Carrinho (checkout sem pagar) | E3.5 | ✅ celular, tablet e desktop validados em 14/11 |
| `escolher-horario.html` · `escolher-horario-tablet-desktop.html` | Escolher horário | E3.5 | ✅ celular, tablet e desktop validados em 14/11 |
| `cadastro-pet.html` · `cadastro-pet-tablet-desktop.html` | Cadastro do pet | E3.5 | ✅ celular, tablet e desktop validados em 14/11 |
| `conta-tutor.html` · `conta-tutor-tablet-desktop.html` | Entrar · criar conta · minha conta | E3.5 | ✅ celular, tablet e desktop validados em 14/11 |
| `agenda-do-dia.html` | Agenda do dia (balcão), só leitura | E3.5 | ✅ 3 tamanhos · todas as vans / uma van · Pet Shop com e sem taxi dog · *18/11:* Pix no MVP — *"Recebi o Pix"* (confirmação *"Recebeu este Pix?"*), *"Cancelar por falta de pagamento"*, dono × operador |
| `checkout-pix.html` | Checkout (seletor de pagamento) · Reserva criada: aguardando o Pix, confirmado, cancelada por falta de pagamento | E3.5 (T-013) | ✅ entregue em 18/11 · 3 tamanhos · R6/R7 mostram o espaço do QR code do step 2 |
| `vagas-e-horarios.html` | Vagas (Pet Móvel) · Horários (Pet Shop) · pedido de remarcação · página do tutor | E4 | ✅ 3 tamanhos · van opcional fechada com o arquiteto |
| `fila-do-dia.html` | Fila do dia: Chegou · No banho · Pronto · concluir · não compareceu · remanejar · atraso | E4 | ✅ validada em 14/11 |
| `taxi-dog.html` | Montagem das viagens (dono) e viagem em curso (motorista) | E4 / piloto | ✅ validada em 14/11 |
| `catalogo.html` | Catálogo em lote · tabela completa · o que atendo | antes do piloto aberto (G24) | ✅ validada em 14/11 |
| `resultado-do-mes.html` | Resultado do mês (margem por van / resultado da loja) | onda 1 | ✅ validada em 14/11 |
| `tutor-agendamentos.html` | Meus agendamentos · detalhe · cancelar · remarcar · consulta por atraso · avaliação · contestar não comparecimento · P5 no carrinho de celular | E4/E5 (cancelar e remarcar mexem em dinheiro) | ✅ validada em 14/11 |
| `painel-fechar-relatorio-confiabilidade.html` | Fechar o dia com clientes · relatório básico · minha confiabilidade | E4 | ✅ validada em 14/11 |

**Fora dos mocks (ainda não dá para desenhar):** pagamento (Pix/cartão) e extrato — dependem do gateway (§9.3). Lançamento de custos — Admin no piloto, tela própria na onda 2.
> ✅ **Revisto em 15/11/2026:** o pagamento do MVP é Pix direto ao pet shop, sem gateway, e já dá para desenhar — ver **Pendências para o designer (15/11/2026)**, no fim. Extrato e cartão seguem fora (step 2).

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

1. ✅ **Resolvida em 18/11/2026** — `checkout-pix.html` (quadros K) e `carrinho.html`. **Checkout:** seletor de pagamento com **Pix ativo**; **cartão, Apple Pay e Google Pay
   desabilitados, com "Em breve"**.
2. ✅ **Resolvida em 18/11/2026** — `checkout-pix.html` (quadros R). **Pix no MVP:** a **chave do pet shop** + *"O pet shop confirma o recebimento"*. O layout já
   comporta a versão com QR code (step 2).
3. ✅ **Resolvida em 18/11/2026** — `checkout-pix.html`, com o estado *"Reserva cancelada por falta de pagamento"* e *"Cancelada"* em Próximos (`tutor-agendamentos.html` A e K). **Tela "Reserva criada"**: estados **"Aguardando confirmação do Pix"** e
   **"Confirmado"**.
4. ✅ **Resolvida em 18/11/2026** — `agenda-do-dia.html` (quadros M e D). **Agenda do dia:** **celular do tutor com "Ligar"** (dono e operador); **"Pagamento
   pendente" = Pix não confirmado**; botões **"Recebi o Pix"** e **"Cancelar por falta de
   pagamento"** (com confirmação).
5. ⬜ **Aberta** — o próprio `tutor-agendamentos.html` avisa que *"quem devolve"* ainda não está nos textos de C, E e G *(18/11)*. **Cancelar, remarcar e contestar:** retenção e estorno são devolvidos **pelo pet shop, fora da
   plataforma**. O texto diz quem devolve: *"O {pet shop} devolve R$ X pelo Pix"*.
6. **Tela do motorista e fila do dia:** o login é o do **OPERADOR da empresa** (sem login
   individual). **Não personalizar pela pessoa logada.**
