# Mocks de tela — fila para o código

> Os mocks `.html` — os nomes da tabela abaixo — **ficam em `docs/mocks/`**. Não confundir com
> `docs/arch/telas.md` (§17, as regras das telas).

Mocks de revisão em HTML + Tailwind v4, só com os tokens de `docs/marca-identidade.md` §3.1. Abrem sozinhos no navegador (o CSS vai embutido). **São referência visual e de comportamento, não código para copiar:** a implementação é Django templates + HTMX + Tailwind.

| Arquivo | Tela | Etapa | Situação |
|---|---|---|---|
| `busca.html` · `busca-tablet-desktop.html` | Busca do tutor | E3.5 | ✅ celular, tablet e desktop validados · distância, "Ordenar por", nota com 10+ e limite de CEP (celular 1–17, tablet/desktop B1–B5) · pendências 18, 23 e 25 · pendência 35 (b), "Atende alguns bairros de {cidade}" (celular 19, tablet B7, desktop B8; ver lote de 26/11) · pendência 36, filtro de tipo na ordem do documento |
| `carrinho.html` · `carrinho-tablet-desktop.html` | Carrinho com seletor de pagamento (Pix direto ao pet shop) | E3.5 | ✅ validados — seletor de pagamento nos quadros com horário, linhas da marca §6.1, o Pix tem 20 min (pergunta 12; nota do quadro 5), escala AAA · endereço do atendimento (T-062, celular 12–17, tablet/desktop C5–C8) · pendências 13, 18, 20, 23 e 25 · pendência 34, bairro não reconhecido (ver lote de 25/11) |
| `checkout-pix.html` | Checkout (seletor) · Reserva criada: Aguardando confirmação do Pix / Confirmado / Reserva cancelada por falta de pagamento · espaço do QR (step 2) | E3.5 (T-013) | ✅ validada · Pix com prazo de 20 min ("Pague até as {hora}") e estado "Reserva expirada" (E1–E3) · pendências 18 e 24 · pendência 33, "só um pet" (S1–S11; ver lote de 25/11) |
| `escolher-horario.html` · `escolher-horario-tablet-desktop.html` | Escolher horário | E3.5 | ✅ celular, tablet e desktop validados · pendências 18, 21 e 23 |
| `cadastro-pet.html` · `cadastro-pet-tablet-desktop.html` | Cadastro do pet | E3.5 | ✅ celular, tablet e desktop validados · pendência 23 |
| `conta-tutor.html` · `conta-tutor-tablet-desktop.html` | Entrar · criar conta · minha conta | E3.5 | ✅ celular, tablet e desktop validados · endereços e endereço padrão (T-062, quadros 5–9, K3–K6) · recuperação de senha (T-014, quadros 10–15, K7–K11) · tablet de Minha conta, endereços e senha nova (K12–K15) · assunto do e-mail "…na Auzza" (marca feminina) e exclusão de conta antes do oficial (T-042) · pet que faleceu (T-063, quadros 16–21, K16–K19) · pendências 17, 23, 29 e 32 · pendência 34, bairro não reconhecido (ver lote de 25/11) |
| `agenda-do-dia.html` | Agenda do dia (balcão) | E3.5 (T-017) | ✅ v3 validada — "Ligar" em todo cartão; "Pagamento pendente" com "Recebi o Pix" e "Cancelar por falta de pagamento" (só dono, com confirmação); dono × operador; E2 sem esmaecer; escala AAA · cartão pendente com "expira às {hora}" (Pix de 20 min) · pendência 23 · pendência 38, cartão "Devolver pelo Pix" com "Devolvi o Pix" e o valor que o dono corrige, também no não comparecimento e na contestação aceita (V1–V8) |
| `vagas-e-horarios.html` | Vagas (Pet Móvel) · Horários (Pet Shop) · pedido de remarcação · página do tutor | E4 | ✅ 3 tamanhos · van opcional fechada com o arquiteto · pendência 23 |
| `fila-do-dia.html` | Fila do dia: Chegou · No banho · Pronto · concluir · não compareceu · remanejar · atraso | E4 | ✅ validada · pendência 6 resolvida (operador sem nome, filtros no aparelho, sem esmaecer, "Ligar" em todo cartão) · pendência 23 · pendência 37, equipe da van no dia (celular F12–F19, tablet F20–F21, desktop F22) · pendência 38, F3 avisa da devolução do resto do Pix |
| `taxi-dog.html` | Montagem das viagens (dono) e viagem em curso (motorista) | E4 / piloto | ✅ validada · pendência 6 resolvida (motorista escolhe a viagem no aparelho, X13–X15; tutor sem artigo; sem esmaecer) · pendências 18 e 22 · pendência 34, marca "bairro informado pelo cliente" (ver lote de 25/11) |
| `catalogo.html` | Catálogo em lote · tabela completa · o que atendo | antes do piloto aberto (G24) | ✅ validada · pendências 19 e 23 · pendência 35 (a), "Onde atende" do Pet Móvel (G9, G12–G14; ver lote de 26/11) |
| `resultado-do-mes.html` | Resultado do mês (margem por van / resultado da loja) | MVP | ✅ validada · pendência 27 ("Lançar custos", linha "Custos da empresa, sem dividir", R7) |
| `tutor-agendamentos.html` | Meus agendamentos · detalhe · cancelar · remarcar · consulta por atraso · avaliação · contestar não comparecimento · P5 no carrinho de celular · reserva cancelada por falta de pagamento | E4/E5 (cancelar e remarcar mexem em dinheiro) | ✅ validada — estado novo na lista (A) e no detalhe (K), status com ícone e palavra, escala AAA · quem devolve no MVP (T-033) em C, C2, C3, E, E2, G e no detalhe ("Total da reserva"); cabeçalho de tablet/desktop só com a cidade · devolução em até 24 h · C4 cancelar antes do Pix · pendências 23 e 25 |
| `painel-fechar-relatorio-confiabilidade.html` | Fechar o dia com clientes · relatório básico · minha confiabilidade | E4 | ✅ validada · pendências 23 e 31 |
| `painel-equipe.html` | Painel da equipe (interno, desktop): Hoje · Fornecedores · Clientes · Demanda · Mensagens simuladas · Saúde | pré-voo do MVP (T-065) | ✅ desktop P1–P6 (visão geral, "Ainda não disponível", Pix pendentes, fornecedores, clientes, mensagens simuladas) e tablet T1–T5 (tabelas viram fichas); sem celular · pendências 15, 23 e 28 — back-office com ações e custos da plataforma · sem aviso de CNPJ repetido (revisão do arquiteto, §17.11.19 item 8) · pendência 35 (c), "Onde atende" por cidade (P8, P12, P13) |
| `cadastro-fornecedor.html` · `cadastro-fornecedor-tablet-desktop.html` | Cadastro do pet shop (autocadastro + estados) | antes do piloto (T-070) | ✅ pendência 14 · CNPJ já cadastrado recusado no campo (quadro 6b) · pendência 35 (a), "Onde atende" do Pet Móvel (8, 8b, 8c, CT6, CD7; ver lote de 26/11) |
| `erros.html` | Páginas de erro 404 e 500 | antes do piloto (T-077) | ✅ pendência 26 |
| `custos-pet-shop.html` | Custos do pet shop (lançar, editar, parar de repetir) | E4 (T-036) | ✅ pendência 27 |
| `dados-do-pet-shop.html` | Dados do pet shop e logins da equipe | antes do piloto (T-076) | ✅ pendência 29 · CNPJ já cadastrado recusado no campo (quadro 3b) · pendência 35 (c), "Onde atende" por cidade (2, T1) · pendência 37, seção Equipe no Pet Móvel (2, T1) |
| `painel-navegacao.html` | Menu do painel do pet shop (dono e operador) | antes do piloto (T-075) | ✅ pendência 30 |
| `termos-e-privacidade.html` | Termos de uso, termos para pet shops, política de privacidade e novo aceite | antes do piloto (G60; T-078, T-079) | ✅ pendência 32 |

**Fora dos mocks (ainda não dá para desenhar):** extrato e cartão — step 2, com o gateway.
> O pagamento do MVP é Pix direto ao pet shop, sem gateway (`docs/produto.md`, *Modelo de receita*).

## Perguntas que vieram das telas — resolvidas

1. ✅ **Catálogo — K6:** preço e tempo por porte + acréscimo por pelagem; ao gerar de novo, os ajustes à mão ficam — `catalogo-servicos.md` §5.6, K6.
2. ✅ **Taxi dog:** 15 min de tolerância (motorista e van), busca não realizada (G63) e entrega sem ninguém em casa — `cancelamentos.md` §4.4, `notificacoes.md` §8, N12 · `taxi-dog.html` X5, X6, X8, X9, X11, `tutor-agendamentos.html` I1–I3.
4. ✅ **P5 no carrinho** — `multiplos-pets.md` §3.2.2 · `carrinho.html` 9 e 11, `carrinho-tablet-desktop.html`, `taxi-dog.html`, `tutor-agendamentos.html` H1.
5. ✅ **P6 — o taxi dog segue o último pet ativo** — `multiplos-pets.md` §3.5.1 · `tutor-agendamentos.html` C2, C3.
3. ✅ **Resultado do Pet Shop:** loja inteira no piloto; por funcionário no step 2 — `docs/arch/telas.md` §17.11.15.
6. ✅ **Pix na agenda do dia:** só o dono vê valor e botões; cancelar desde a criação até expirar; *"Recebi o Pix"* com confirmação, sem desfazer — `docs/arch/modelagem-dados.md` §3.7.3, `docs/arch/seguranca-lgpd.md` §16.2 · `agenda-do-dia.html`.
7. ✅ **Microcopy de pagamento** — `marca-identidade.md` §6.1, §6.2.
8. ✅ **Agenda do dia, "Sem conexão":** sem esmaecer; só a faixa vermelha, com *"Atualizado às {hora}"* — `marca-identidade.md` §7.2 · `agenda-do-dia.html` E2.
9. ✅ **Avisos do Pix ao tutor, telefone do pet shop no `Fornecedor` e reserva cancelada em "Próximos"** — `notificacoes.md`, `docs/arch/modelagem-dados.md` §3.9.1, `docs/arch/telas.md` §17.11.16 · `checkout-pix.html` R1, X1–X3, `agenda-do-dia.html` D3, `tutor-agendamentos.html` A, K.
10. ✅ **Pré-voo: ordenação da busca, km e painel da equipe** (Pix pela hora em que expira, clientes) — `docs/arch/modelagem-dados.md` §3.8.6, `docs/arch/telas.md` §17.11.18.
11. ✅ **Endereço padrão** — `docs/arch/modelagem-dados.md` §3.8.4 · `conta-tutor.html` 5–9, `conta-tutor-tablet-desktop.html` K3–K6, `carrinho.html` 17, `carrinho-tablet-desktop.html` C8; frases de marca do criar conta (K2) em `marca-identidade.md`.
12. ✅ **Prazo do Pix de 20 min e devolução pelo pet shop em até 24 horas** — `docs/arch/modelagem-dados.md` §3.7.3 · `checkout-pix.html` R1–R5, E1–E3, `agenda-do-dia.html`, `carrinho.html` 5, `tutor-agendamentos.html` C–C4, E, E2, G, `painel-equipe.html`.
13. ✅ **Pet que faleceu** — `docs/arch/modelagem-dados.md` §3.3, §3.7.4, `multiplos-pets.md` §3.5.1 · `conta-tutor.html` 16–21, `conta-tutor-tablet-desktop.html` K16–K19.

> Regra de trabalho: toda tela em celular, tablet e desktop, nas versões Pet Móvel e Pet Shop (com e sem taxi dog). Onde o layout é idêntico entre as versões, o mock mostra uma versão por tamanho e diz isso na nota. Exceção: a tela do motorista do taxi dog é celular e tablet (sem desktop).

---

## Pendências para o designer

> **Pendência aberta trava a tarefa da tela** (`docs/fila.md`, "Para se" de toda
> tarefa que constrói tela). Quando o designer resolve uma pendência, ela sai da lista aberta e
> vira **uma linha** em "Resolvidas": número, decisão e o mock que a resolve — sem data e sem
> detalhe do desenho (`{n}. ✅ **{título}** — {decisão} — {mock e quadros}`).

### Abertas

39. **Fechar o dia: o que vem depois (T-035):** três telas que a decisão de 13/12/2026 criou (remarcar leva o Pix, `cancelamentos.md` §5.3) e que nasceram sem mock, no padrão das vizinhas — (a) **"Escolher outro horário"** do tutor, levando o Pix, com *"Prefiro a devolução"* embaixo e o estado depois do prazo (`templates/agendamentos/outro_horario.html`, layout do *"Remarcar"*); (b) o cartão **"Devolver pelo Pix"** no topo da agenda do dia (`templates/fechamento/_devolver.html`) — ✅ desenhado na pendência 38, um cartão só para toda devolução (`agenda-do-dia.html` V1–V8, a linha do fechamento em V6 e V7); falta só a página do fechamento (c) usar a mesma linha; (c) a **página do fechamento**, com o desfecho de cada reserva (`templates/fechamento/fechamento.html`); e o bloco da reserva fechada no detalhe do tutor (`templates/agendamentos/_fechada.html`) — `docs/arch/telas.md` §17.11.17, **G136 (d)**.
40. **A função do profissional não é exclusiva (T-090, T-076, montagem do taxi dog, Horários):** a decisão da Thábata de 13/12/2026 (`architecture.md` **G134**) — a mesma pessoa pode atender e dirigir, no Pet Shop (o taxi dog) e no Pet Móvel (a van), **só não pode ter taxi dog e banho no mesmo horário** — ainda não chegou a: (a) **o formulário da equipe**, que pede uma função só — *"Cada pessoa faz uma coisa só"* (`cadastro-fornecedor.html` 9) e *"Sem taxi dog, então sem 'Dirige'"* no Pet Móvel (`cadastro-fornecedor.html` 10, `cadastro-fornecedor-tablet-desktop.html` CT2), e o Pet Móvel passa a exigir **pelo menos uma pessoa que dirige** para enviar (G134 (g) — o *"o que falta"* do `cadastro-fornecedor.html` 11) — ✅ *(T-091)* a etapa construída já tem as duas caixas (*"Atende"*, *"Dirige o taxi dog"* / *"Dirige a van"*) e exige quem dirige no Pet Móvel; falta o mock; o resumo de `dados-do-pet-shop.html` 2 e T1 já mostra *"atende e dirige"*; (b) **a montagem do taxi dog** (`taxi-dog.html` X1–X3): o motorista que tem banho na janela da viagem é recusado, como o motorista em duas viagens (`docs/arch/telas.md` §17.11.13) — como a lista e o *"Trocar motorista ou veículo"* mostram isso; o sistema **só recusa**, sem fechar agenda nem remanejar sozinho (G134 (f)); (c) **onde o dono fecha a agenda de banho de uma pessoa só** no horário do taxi dog (G134 (f)): hoje o *"Fechar"* de *Horários › Próximas semanas* (`vagas-e-horarios.html`) é da loja inteira, e o horário por profissional fica no Admin no piloto; o fechar o dia por profissional já é o **G136 (a)**; nenhuma tarefa da fila mexe em *Horários* — ✅ *(T-091)* construído como **"De quem"** na folha *"Fechar"* (*"A loja inteira"* ou cada pessoa que atende), sem mock; (d) **remover ou tirar uma função** (`dados-do-pet-shop.html` 8): hoje só lista reservas — falta a viagem futura de quem dirige. ✅ *(T-091)* A regra está construída para os quatro — `atende`/`dirige`, a recusa com o horário na montagem (*"Paulo tem banho marcado das 14h às 15h. Escolha outro motorista, ou passe o banho para outra pessoa na agenda do dia."*) e a recusa de tirar função ou remover com viagem futura; falta o desenho.
41. **Contestar: 24 horas corridas (T-034):** `tutor-agendamentos.html` Ga, Gb e Gc ainda dizem *"(24 horas úteis)"*, com o prazo em *"segunda, 16/11, às 9h"* para um serviço de sábado, 14/11, às 9h; a nota de Ga e o I3a (*"24h úteis"*) também. A decisão de 12/12/2026 é de **24 horas corridas da declaração** (`cancelamentos.md` §6.3) — o texto e a data do prazo mudam, e a data depende da hora da declaração que o quadro assumir. O F3 do `fila-do-dia.html` já foi corrigido na pendência 38 — `docs/arch/telas.md` §17.11.16.

### Resolvidas

1. ✅ **Checkout:** Pix ativo; cartão, Apple Pay e Google Pay com "Em breve" — `checkout-pix.html` K1–K3, `carrinho.html` 2, 5, 8, 9, 11, `carrinho-tablet-desktop.html` C2–C4.
2. ✅ **Pix no MVP:** chave do pet shop + *"O pet shop confirma o recebimento"*, com espaço para o QR do step 2 — `checkout-pix.html` R1–R7.
3. ✅ **"Reserva criada":** Aguardando confirmação do Pix · Confirmado · Reserva cancelada por falta de pagamento — `checkout-pix.html` R1–R5, C1–C3, X1–X3, `tutor-agendamentos.html` A, K.
4. ✅ **Agenda do dia:** "Ligar", "Pagamento pendente", "Recebi o Pix" e "Cancelar por falta de pagamento" (regras na pergunta 6) — `agenda-do-dia.html` M1–S5, D1–D5.
5. ✅ **Cancelar, remarcar e contestar (T-033):** o texto diz quem devolve, *"O {pet shop} devolve R$ X pelo Pix"*; "Total pago" → "Total da reserva" — `tutor-agendamentos.html` B, B2, C, C2, C3, E, E2, G.
6. ✅ **Motorista e fila do dia (T-025, T-030, T-031):** login do `OPERADOR` da empresa, sem personalizar pela pessoa logada — `fila-do-dia.html` F1, F3, F4, F7, F9, F11, `taxi-dog.html` X4, X5, X10, X13–X15.
7. ✅ **Endereços do tutor (T-062):** "Endereço do atendimento" só com Pet Móvel ou taxi dog; regras na pergunta 11 — `carrinho.html` 1–3, 9, 11–17, `carrinho-tablet-desktop.html` C1, C2, C4–C8, `conta-tutor.html` 5–9, `conta-tutor-tablet-desktop.html` K3–K6.
8. ✅ **Recuperação de senha (T-014):** link de 1 hora; nenhuma tela revela se o e-mail tem conta — `conta-tutor.html` 10–15, `conta-tutor-tablet-desktop.html` K7–K11.
9. ✅ **Painel da equipe (T-065)** — `painel-equipe.html` P1–P6, T1–T5; regras na pergunta 10.
10. ✅ **Busca com distância (T-039)** — `busca.html` 1–3, 6, 10, 11, 14–16, `busca-tablet-desktop.html` B1–B4; regras na pergunta 10.
11. ✅ **Pet que faleceu (T-063)** — `conta-tutor.html` 16–21, `conta-tutor-tablet-desktop.html` K16–K19; regras na pergunta 13.
12. ✅ **Limite na busca por CEP (T-041):** *"Muitas tentativas. Tente de novo em {minutos} min."* — `busca.html` 17, `busca-tablet-desktop.html` B5.
13. ✅ **Serviço bloqueado ou não disponível no carrinho (T-037, G53):** texto, sem esmaecer — `carrinho.html` 1, 2, 18, `carrinho-tablet-desktop.html` C1–C9.
14. ✅ **Cadastro do fornecedor** — `docs/arch/telas.md` §17.11.19 A · `cadastro-fornecedor.html` 1–26 e 6b, `cadastro-fornecedor-tablet-desktop.html` CT1–CT5, CD1–CD6.
15. ✅ **Back-office da dona** — `docs/arch/telas.md` §17.11.19 E · `painel-equipe.html` P7–P21, T6–T9.
16. ✅ **Revisão AAA nos mocks anteriores:** nenhum texto abaixo de 7:1; os achados viraram as pendências 21 a 23 — `marca-identidade.md` §7.5.
17. ✅ **Excluir conta (T-042)** — `docs/arch/seguranca-lgpd.md` §16.4.1 · `conta-tutor.html` 22–28, `conta-tutor-tablet-desktop.html` K20, K21.
18. ✅ **Botão desativado — padrão global (AAA)** — `marca-identidade.md` §7.5 · `carrinho.html`, `carrinho-tablet-desktop.html`, `escolher-horario*.html`, `checkout-pix.html` K3, `taxi-dog.html` X6, X8, X9, `busca*.html`.
19. ✅ **Seletor do catálogo (G24):** opções não escolhidas em `text-main`; escolhida com ✓; `radiogroup` — `catalogo.html` G1, G3, G4, G5, G7, G9, G10.
20. ✅ **Pet e endereço que não entram na reserva:** "Não disponível." e "Fora da área." em texto, com saída — `carrinho.html` 3, 12, 16, 17, 19, 20, `carrinho-tablet-desktop.html` C5, C7, C8, C10, C11.
21. ✅ **Calendário do mês (tablet e desktop)** — `escolher-horario-tablet-desktop.html` H3–H5.
22. ✅ **Taxi dog, cartão da busca:** texto sobre `warning-bg` e `success-bg` em `text-text-main` — `taxi-dog.html` X6, X8, X9.
23. ✅ **Componentes com alfa (app inteiro):** contornos sólidos; alfa só na camada de modal — `marca-identidade.md` §7.5 · `carrinho*`, `catalogo`, `busca*`, `escolher-horario*`, `cadastro-pet*`, `tutor-agendamentos`, `vagas-e-horarios`, `painel-*`, `conta-tutor*`, `agenda-do-dia`, `fila-do-dia`.
24. ✅ **Checkout: conferir o recebedor:** *"Confira se o recebedor é {razão social}."* — `checkout-pix.html` R1, R2, R4–R7.
25. ✅ **Tutor bloqueado** *(step 2 desde 09/12/2026 — os mocks ficam para lá)* — `busca.html` 18, `busca-tablet-desktop.html` B6, `carrinho.html` 21, `carrinho-tablet-desktop.html` C12, `tutor-agendamentos.html` La.
26. ✅ **Páginas de erro (T-077)** — `docs/arch/telas.md` §17.11.20 · `erros.html` E1–E7.
27. ✅ **Custos do pet shop** — `docs/arch/modelagem-dados.md` §3.9.4–3.9.6 · `custos-pet-shop.html` 1–21, D1–D3, T1–T2, `resultado-do-mes.html` R1–R7.
28. ✅ **Custos da plataforma** — `docs/arch/modelagem-dados.md` §3.9.7 · `painel-equipe.html` P22–P26, T10–T11.
29. ✅ **Dados do pet shop e logins da equipe** — `docs/arch/telas.md` §17.11.19 F · `dados-do-pet-shop.html` 1–16, 3b, D1, T1, `conta-tutor.html` 1, 3, `conta-tutor-tablet-desktop.html` K1.
30. ✅ **Navegação do painel** — `docs/arch/telas.md` §17.11.19 G · `painel-navegacao.html` N1–N10.
31. ✅ **Fechar o dia com a devolução do MVP** — `docs/arch/telas.md` §17.11.17 · `painel-fechar-relatorio-confiabilidade.html` Qa–Qc, Q2a–Q2c.
32. ✅ **Política de privacidade, termos de uso e termos para pet shops** — `docs/arch/telas.md` §17.11.21 · `termos-e-privacidade.html` L1–L6, A1–A8, e o aceite em `conta-tutor*`, `cadastro-fornecedor.html`, `painel-navegacao.html`, `dados-do-pet-shop.html`.
33. ✅ **Só um pet no checkout (T-013):** o pet de fora continua no carrinho e a *"Reserva criada"* oferece *"Agendar {o pet}"* — `docs/arch/telas.md` §17.10, itens a–g · `checkout-pix.html` S1–S11.
34. ✅ **Bairro não reconhecido: o tutor escolhe na lista (T-062, T-030)**, com busca e a saída *"Meu bairro não está na lista"* — `docs/arch/modelagem-dados.md` §3.8.1 · `carrinho.html` 22–24, `carrinho-tablet-desktop.html` C13, C14, `conta-tutor.html` 29, 30, `conta-tutor-tablet-desktop.html` K22, K23, `taxi-dog.html` X1–X3, X9.
35. ✅ **Onde o Pet Móvel atende: a cidade inteira ou só alguns bairros (T-070, T-082)** — `docs/arch/modelagem-dados.md` §3.8.3 · `cadastro-fornecedor.html` 8, 8b, 8c, `cadastro-fornecedor-tablet-desktop.html` CT6, CD7, `catalogo.html` G9, G12–G14, `busca.html` 19, `busca-tablet-desktop.html` B7, B8, `dados-do-pet-shop.html` 2, T1, `painel-equipe.html` P8, P12, P13.
36. ✅ **Ordem do filtro de tipo na busca:** `Todos · Pet Shop · Pet Móvel · Oferece taxi dog`, a ordem e os rótulos do documento — `docs/arch/modelagem-dados.md` §3.8.6 · `busca.html` 1–8, 10–12, 14–16, 19, `busca-tablet-desktop.html` B1–B5, B7, B8.
37. ✅ **Equipe da van no dia (T-090):** no alto da fila de cada van, quem dirige e quem atende (a mesma pessoa ou duas, da seção Equipe, que o Pet Móvel ganha); a troca no meio do dia vale a partir de um atendimento; o cartão do atendimento concluído mostra quem atendeu e quem dirigiu, e a correção depois fica no log — `docs/arch/telas.md` §17.11.12, `architecture.md` G134 (função não exclusiva) · `fila-do-dia.html` F12–F22, `dados-do-pet-shop.html` 2, T1.
38. ✅ **"Devolvi o Pix" (T-073)** — um cartão só, *"Devolver pelo Pix"*, no topo da agenda e só do dono, com todo Pix a devolver: reserva cancelada (inclusive a do *"Fechar o dia"*), não comparecimento e contestação aceita, uma linha por pet e por motivo; o valor calculado vem num campo que o dono corrige (de R$ 0,01 até o que resta do Pix); depois de marcado, *"Devolvido · R$ X"* até a meia-noite — `docs/arch/telas.md` §17.11.19 item 23a, `architecture.md` G136 (e), G143 · `agenda-do-dia.html` V1–V8, `fila-do-dia.html` F3.
