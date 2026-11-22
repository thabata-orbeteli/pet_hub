# Mocks de tela — fila para o código

Mocks de revisão em HTML + Tailwind v4, só com os tokens de `docs/marca-identidade.md` §3.1. Abrem sozinhos no navegador (o CSS vai embutido). **São referência visual e de comportamento, não código para copiar:** a implementação é Django templates + HTMX + Tailwind.

| Arquivo | Tela | Etapa | Situação |
|---|---|---|---|
| `busca.html` · `busca-tablet-desktop.html` | Busca do tutor | E3.5 | ✅ celular, tablet e desktop validados em 14/11 · 19/11: distância, "Ordenar por", nota com 10+ e limite de CEP (celular 1–17, tablet/desktop B1–B5) · **mudanças de 19/11 validadas em 19/11** |
| `carrinho.html` · `carrinho-tablet-desktop.html` | Carrinho com seletor de pagamento (Pix direto ao pet shop) | E3.5 | ✅ validados em 18/11 — seletor de pagamento nos quadros com horário, linhas da marca §6.1 de 18/11, sem expiração de 20 min (*revisto em 19/11, pergunta 12: o Pix tem 20 min; nota do quadro 5 atualizada*), escala AAA · 19/11: endereço do atendimento (T-062, celular 12–17, tablet/desktop C5–C8) · **mudanças de 19/11 validadas em 19/11** |
| `checkout-pix.html` | Checkout (seletor) · Reserva criada: Aguardando confirmação do Pix / Confirmado / Reserva cancelada por falta de pagamento · espaço do QR (step 2) | E3.5 (T-013) | ✅ validada em 18/11 · 19/11: Pix com prazo de 20 min ("Pague até as {hora}") e estado novo "Reserva expirada" (E1–E3) · **mudanças de 19/11 validadas em 19/11** |
| `escolher-horario.html` · `escolher-horario-tablet-desktop.html` | Escolher horário | E3.5 | ✅ celular, tablet e desktop validados em 14/11 |
| `cadastro-pet.html` · `cadastro-pet-tablet-desktop.html` | Cadastro do pet | E3.5 | ✅ celular, tablet e desktop validados em 14/11 |
| `conta-tutor.html` · `conta-tutor-tablet-desktop.html` | Entrar · criar conta · minha conta | E3.5 | ✅ celular, tablet e desktop validados em 14/11 · 19/11: endereços e endereço padrão (T-062, quadros 5–9, K3–K6) · 19/11: recuperação de senha (T-014, quadros 10–15, K7–K11) · tablet de Minha conta, endereços e senha nova (K12–K15) · 20/11: assunto do e-mail "…na Auzza" (marca feminina) e exclusão de conta antes do oficial (T-042), **validadas em 20/11** · 19/11: pet que faleceu (T-063, quadros 16–21, K16–K19), **validado em 19/11** · **mudanças de 19/11 validadas em 19/11** |
| `agenda-do-dia.html` | Agenda do dia (balcão) | E3.5 (T-017) | ✅ v3 validada em 18/11 — "Ligar" em todo cartão; "Pagamento pendente" com "Recebi o Pix" e "Cancelar por falta de pagamento" (só dono, com confirmação); dono × operador; E2 sem esmaecer; escala AAA · 19/11: cartão pendente com "expira às {hora}" (Pix de 20 min) · **mudanças de 19/11 validadas em 19/11** |
| `vagas-e-horarios.html` | Vagas (Pet Móvel) · Horários (Pet Shop) · pedido de remarcação · página do tutor | E4 | ✅ 3 tamanhos · van opcional fechada com o arquiteto |
| `fila-do-dia.html` | Fila do dia: Chegou · No banho · Pronto · concluir · não compareceu · remanejar · atraso | E4 | ✅ validada em 14/11 · 19/11: pendência 6 resolvida (operador sem nome, filtros no aparelho, sem esmaecer, "Ligar" em todo cartão) · **validada em 19/11** |
| `taxi-dog.html` | Montagem das viagens (dono) e viagem em curso (motorista) | E4 / piloto | ✅ validada em 14/11 · 19/11: pendência 6 resolvida (motorista escolhe a viagem no aparelho, X13–X15; tutor sem artigo; sem esmaecer) · **validada em 19/11** |
| `catalogo.html` | Catálogo em lote · tabela completa · o que atendo | antes do piloto aberto (G24) | ✅ validada em 14/11 |
| `resultado-do-mes.html` | Resultado do mês (margem por van / resultado da loja) | onda 1 | ✅ validada em 14/11 |
| `tutor-agendamentos.html` | Meus agendamentos · detalhe · cancelar · remarcar · consulta por atraso · avaliação · contestar não comparecimento · P5 no carrinho de celular · reserva cancelada por falta de pagamento | E4/E5 (cancelar e remarcar mexem em dinheiro) | ✅ validada em 18/11 — estado novo na lista (A) e no detalhe (K), status com ícone e palavra, escala AAA · 19/11: quem devolve no MVP (T-033) em C, C2, C3, E, E2, G e no detalhe ("Total da reserva"); cabeçalho de tablet/desktop só com a cidade · devolução em até 24 h · C4 cancelar antes do Pix · **mudanças de 19/11 validadas em 19/11** |
| `painel-fechar-relatorio-confiabilidade.html` | Fechar o dia com clientes · relatório básico · minha confiabilidade | E4 | ✅ validada em 14/11 |
| `painel-equipe.html` | Painel da equipe (interno, desktop): Hoje · Fornecedores · Clientes · Demanda · Mensagens simuladas · Saúde | pré-voo do MVP (T-065) | ✅ 19/11 — desktop P1–P6 (visão geral, "Ainda não disponível", Pix pendentes, fornecedores, clientes, mensagens simuladas) e tablet T1–T5 (tabelas viram fichas); sem celular · **mudanças de 19/11 validadas em 19/11** |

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
6. ✅ **Pix na agenda do dia (decidido com a Thábata em 18/11):** (a) **só o dono** vê o valor da reserva pendente e os botões "Recebi o Pix" e "Cancelar por falta de pagamento"; o OPERADOR vê o selo "Pagamento pendente" e o "Ligar" (`docs/arch/seguranca-lgpd.md` §16.2 continua valendo para o valor). (b) "Cancelar por falta de pagamento" aparece **desde a criação da reserva** (*revisto em 19/11: vale até a reserva expirar, nos 20 min do Pix — pergunta 12*), e o cartão continua sem a hora em que o agendamento foi feito (§7.2 não muda); a confirmação pede para conferir o extrato e oferece "Ligar" antes. (c) "Recebi o Pix" **pede confirmação** (mostra o valor de novo) e **não tem desfazer**. → levar ao arquiteto (`docs/arch/modelagem-dados.md` §3.7.3 e `docs/arch/seguranca-lgpd.md` §16.2, T-017).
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
   - **Aviso ao tutor: sim, nos dois casos.** Notificações novas **"Pix confirmado"** e **"Reserva cancelada por falta de pagamento"**, pelo motor da T-022 (*revisto: desde 19/11, pelos docs do repositório, o envio real pelo WhatsApp é step 2 e no MVP o motor só simula; as mensagens aparecem em "Mensagens simuladas" do painel da equipe*). No MVP o **M1 vira "Reserva criada"**, sai na criação e pede o Pix; quem diz "confirmado" passa a ser o "Pix confirmado". O texto atual do M1 ("Agendamento confirmado!", "Total pago") não vale no MVP → lista do G2. Notas atualizadas em `checkout-pix.html` R1 e `agenda-do-dia.html` D3.
   - **Telefone do pet shop:** campo novo de **telefone de contato no `Fornecedor`** (a unidade, não a `Empresa`), visível ao tutor. Entra na T-013, preenchido pelo seed para todo fornecedor; é o número do botão "Ligar para o {pet shop}" (`checkout-pix.html` X1–X3, `tutor-agendamentos.html` K). Coluna nova: não para a fila. `docs/arch/modelagem-dados.md` §3.9.1.
   - **Reserva cancelada em Meus agendamentos:** fica em **"Próximos" com o selo "Cancelada" até a data passar**, e depois vai para "Anteriores". **Vale para todo cancelamento**, de quem quer que seja. `docs/arch/telas.md` §17.11.16 · T-016. Mock: `tutor-agendamentos.html` A.
10. **Lote do pré-voo (decidido com a Thábata em 19/11) — levar ao arquiteto:**
   - **Busca, ordenar por preço (T-039):** ordena pelo **preço total da reserva** (todos os pets e serviços escolhidos + taxi dog). Sem pet e serviço escolhidos, a opção fica desativada e diz por quê. → tira do step 2 a linha "Ordenar a busca por preço" do `CLAUDE.md`.
   - **Busca, ordenar por distância:** os **Pet Móveis ficam no topo**, antes dos Pet Shops (vão até o tutor; não mostram km). Entre eles, a ordem segue a próxima vaga.
   - **Busca, km:** *"~2 km do seu bairro"* (km inteiro; abaixo de 1 km, *"menos de 1 km"*), medido do centroide do bairro do tutor. **Visitante só com a cidade:** sem km; "Distância" e "Preço" desativadas com o motivo; vale "Nota".
   - **Painel da equipe (T-065):** ~~"Pix pendente" entra no alerta depois de 30 min~~ → **revisto no mesmo dia (pergunta 12):** com o Pix expirando em 20 min, o painel mostra **todas as reservas aguardando o Pix, pela hora em que expiram** (selo amarelo com 5 min ou menos), e conta **"Expiradas sem Pix"**.
   - **Painel da equipe, Clientes:** **recorrente** = 2+ atendimentos concluídos **no mesmo pet shop**, contando **por reserva** (dois pets na mesma reserva = 1); cancelada e não comparecimento não contam. Selo **"Cliente do app"** = tem atendimento concluído em **outro** pet shop. O bloco separa: novos no app · novos no pet shop (já clientes do app) · recorrentes no pet shop. Clientes e Demanda com seletor **7 dias · 30 dias**.

11. ✅ **Endereço padrão (decidido com a Thábata em 19/11) — levar ao arquiteto (`docs/arch/modelagem-dados.md` §3.8.4, campo `Endereco.padrao`):**
   - o **primeiro endereço salvo vira o padrão**; em Minha conta, cada endereço que não é o padrão tem **"Usar como padrão"**;
   - **escolher outro endereço no carrinho não muda o padrão**;
   - **apagar o padrão:** sobrando **um** endereço, ele vira o padrão; sobrando **dois ou mais**, **fica sem padrão**, e o próximo carrinho que precisar de endereço (Pet Móvel ou taxi dog) **não pré-seleciona nenhum**: o tutor escolhe. Motivo: endereço errado leva a van ou o motorista para a casa errada; o sistema não palpita;
   - Minha conta tem **"Adicionar endereço"**, com o mesmo formulário do carrinho (CEP, número, complemento, "Salvar como: Casa · Trabalho · Outro").
   Mocks: `conta-tutor.html` 5–9 (7b apagar o padrão, 7c sem padrão, 8 vazio, 9 adicionar), `conta-tutor-tablet-desktop.html` K3–K6, `carrinho.html` 17, `carrinho-tablet-desktop.html` C8.
   - **Frase de marca no criar conta (desktop, K2):** sai *"Banho e tosa sem ligar para ninguém."*; a frase grande **varia a cada visita** entre cinco: *"Cheirinho de banho, sem complicação."* · *"Cada pet do seu jeito, cada banho no seu tempo."* · *"Banho e tosa na palma da mão."* · *"Agendar o banho do seu pet ficou simples."* · *"Banho e tosa na sua porta ou perto de você."* **Provisórias: melhorar antes da versão oficial**, com o branding → `marca-identidade.md` depois.

12. ✅ **Prazo do Pix e devolução (decidido com a Thábata em 19/11) — revê a pergunta 6(b) e o "sem expiração automática" de 15/11; levar ao arquiteto (`docs/arch/modelagem-dados.md` §3.7.3, T-013, T-017, T-022):**
   - **O Pix tem 20 min**, o mesmo prazo do gateway no step 2 (`CLAUDE.md`). A Reserva criada mostra *"Pague até as {hora}"* e *"Faça o Pix até as {hora} para garantir o horário. O pet shop confirma o recebimento, e a reserva passa para Confirmado. Se o Pix não for confirmado até lá, a reserva é cancelada e o horário fica livre."* (substitui o texto §6.2 aprovado em 18/11).
   - **Sem "Recebi o Pix" em 20 min, a reserva expira sozinha** e o horário fica livre. **Não há confirmação depois do prazo** (piloto controlado). O tutor vê *"Reserva expirada"* (selo "Cancelada"), com "Agendar de novo" e a rede de segurança *"Se você já fez o Pix, fale com o {pet shop}."* Notificação: a mesma "Reserva cancelada por falta de pagamento" (texto com o G2).
   - **Agenda do dia:** o cartão pendente mostra *"expira às {hora}"*; ao expirar, sai da agenda.
   - **Tutor cancela antes de pagar:** sem custo e sem valores, mesmo com menos de 4h (*"Você ainda não fez o Pix desta reserva. Cancelar não custa nada…"*).
   - **Devolução pelo pet shop: em até 24 horas**, pelo Pix, fora da Auzza (*"Em até 24 horas, fora da Auzza. Se não chegar, fale com o pet shop."*).
   - **Crédito no app em vez de devolução: fica para o step 2** (decidido em 19/11). No MVP a devolução é só pelo Pix. No step 2, com o gateway, decidir o formato (crédito com o pet shop ou saldo na Auzza) depois de ver as exigências legais (regulação de pagamentos) → lista do step 2.
   Mocks: `checkout-pix.html` (R1–R5 com o prazo; novos E1–E3), `agenda-do-dia.html` (cartão pendente), `carrinho.html` (nota do quadro 5), `tutor-agendamentos.html` (C, C2, C3, E, E2, G com 24 h; novo C4), `painel-equipe.html` (Hoje, P3, T2).

13. ✅ **Pet que faleceu (decidido com a Thábata em 19/11) — levar ao arquiteto (T-063; `docs/arch/modelagem-dados.md` §3.3, §3.7.4; `multiplos-pets.md` §3.5.1; `cancelamentos.md`):**
   - a opção fica **no fim de "Editar pet"** ("Informar que o {pet} faleceu"), separada de "Salvar"; texto sem cor de alerta;
   - **dá para desfazer**: o pet vai para **"Histórico"** em Minha conta, com "Desfazer"; desfazer devolve o pet a "Meus pets" com o mesmo cadastro, mas **as reservas canceladas não voltam** (aprovado em 19/11);
   - as **reservas futuras do pet são canceladas sem custo, mesmo com menos de 4h**; numa reserva com outros pets, o tutor **escolhe quais pets cancelar** (o que faleceu sempre; os outros vêm desmarcados);
   - cancelar o **último pet ativo de uma reserva com taxi dog cancela o taxi dog junto** (P6); enquanto outro pet vai, o taxi dog continua;
   - Pix já pago: **o pet shop devolve pelo Pix em até 24 horas**, sem retenção; sem Pix feito, nada a devolver;
   - o pet shop vê **"Cancelada pelo tutor"**, igual a qualquer cancelamento do tutor, **sem o motivo**;
   - o pet no histórico some do carrinho, da busca e do cadastro de reserva; os atendimentos anteriores continuam em Meus agendamentos.
   Mocks: `conta-tutor.html` 16–21, `conta-tutor-tablet-desktop.html` K16–K19.

> Regra de trabalho (14/11): toda tela em celular, tablet e desktop, nas versões Pet Móvel e Pet Shop (com e sem taxi dog). Onde o layout é idêntico entre as versões, o mock mostra uma versão por tamanho e diz isso na nota. Exceção: a tela do motorista do taxi dog é celular e tablet (sem desktop).

---

## Decisões de 14/11 — aplicadas nos docs

As Partes C a F (cadastro do pet e conta do tutor · Vagas e Horários com o pedido de remarcação · agenda do dia v2 · van opcional por horário) foram registradas em 14/11/2026: `docs/arch/modelagem-dados.md` §3.5.5.2, §3.5.5.10 e `docs/arch/telas.md` §17.11.6–§17.11.17 · `marca-identidade.md` §6.9–§6.11, §7.3–§7.4 · `cancelamentos.md` §5.5 · `notificacoes.md` N12, N13. Os detalhes só visuais ficam nos próprios mocks.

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
5. **Cancelar, remarcar e contestar (T-033):** retenção e estorno são devolvidos **pelo pet shop, fora da
   plataforma**. O texto diz quem devolve: *"O {pet shop} devolve R$ X pelo Pix"*; saem "voltam para você" e "Total pago". — ✅ **resolvida em 19/11**: `tutor-agendamentos.html` C, C2, C3 (caixa "O {pet shop} devolve pelo Pix · R$ X" + "A devolução é feita pelo pet shop, fora da Auzza."), E (atraso), E2 ("Se cancelar, o {pet shop} devolve os R$ X pelo Pix."), G (contestar: "…e o {pet shop} devolve R$ 60,00 pelo Pix"; se aceita, devolve também o resto) e B/B2 ("Total pago" → "Total da reserva").
6. **Tela do motorista e fila do dia (T-025, T-030, T-031):** o login é o do **OPERADOR da empresa** (sem login
   individual). **Não personalizar pela pessoa logada.** — ✅ **resolvida em 19/11**: `fila-do-dia.html` (F1, F3, F4, F7, F9, F11: van e profissional como filtro guardado no aparelho; aviso de atraso pela van, "A Van 1 está 1h atrasada…"; sem "você") e `taxi-dog.html` (novos X13–X15: o motorista escolhe a viagem do dia no aparelho, com "Trocar viagem" em X4/X10; X5 "este carro recebe um chamado"). Junto: sem cartão esmaecido (AAA), "Ligar" em todo cartão da fila (como a agenda v3), nome do tutor sem artigo e sem gênero no painel do taxi dog (regra de 18/11), devolução do "Problema nosso" pelo pet shop em até 24 h. Na agenda do dia já estava aplicado (v3).

## Pendências para o designer — lote do pré-voo do MVP (19/11/2026)

Ordem de entrega: 7 → 8 → 9 → 10 → 5 → 6 → 11 → 12.

7. **Endereços do tutor (T-062):** no carrinho, bloco **"Endereço do atendimento"** — escolher um salvo ou **"Novo endereço"** pelo CEP, com **"Salvar como: Casa · Trabalho · Outro"**; só aparece quando precisa (Pet Móvel ou taxi dog). Em Minha conta, lista de endereços com editar e apagar; sai a nota "endereço não aparece aqui no piloto". — ✅ **resolvida em 19/11**: `carrinho.html` (quadros 1–3, 9, 11 e, novos, 12–17), `carrinho-tablet-desktop.html` (C1, C2, C4 e, novos, C5–C8), `conta-tutor.html` (5–9, com 7b e 7c), `conta-tutor-tablet-desktop.html` (K3–K6). Regras do endereço padrão na pergunta 11. Endereço fora da cidade do Pet Móvel ou dos bairros do taxi dog aparece desativado, com o motivo. O cabeçalho de tablet e desktop passa a mostrar só a cidade da busca.
8. **Recuperação de senha (T-014):** pedir o link (e-mail) · "e-mail enviado" · nova senha · link expirado · texto do e-mail. — ✅ **resolvida em 19/11**: `conta-tutor.html` (quadros 10–15), `conta-tutor-tablet-desktop.html` (K7–K11). Nenhuma tela revela se o e-mail tem conta; um campo de senha com "mostrar"; depois de salvar, o tutor entra de novo. **O link vale 1 hora** (decidido com a Thábata em 19/11): `PASSWORD_RESET_TIMEOUT = 3600`, no lugar dos 3 dias do Django → levar ao arquiteto (T-014).
9. **Painel da equipe (T-065), desktop e tablet, interno:** Hoje (reservas, Pix pendentes ~~há mais de 30 min~~ — *revisto em 19/11 (perguntas 10 e 12): todas as reservas aguardando o Pix, pela hora em que expiram, + "Expiradas sem Pix"* —, cancelamentos, não comparecimentos) · Fornecedores (vagas abertas até, alerta de horizonte curto, confiabilidade) · Clientes (novos e recorrentes) · Demanda (buscas sem resultado por região) · Mensagens simuladas (por reserva) · Saúde (worker, erros). Cada bloco leva à lista detalhada; estado **"Ainda não disponível"** para bloco sem dado. — ✅ **resolvida em 19/11**: `painel-equipe.html` (desktop P1–P6, tablet T1–T5; regras na pergunta 10). A equipe só olha e liga: quem confirma ou cancela o Pix é o dono.
10. **Busca com distância (T-039):** km no cartão do Pet Shop (Pet Móvel continua "vai até você"); ordenação por distância, preço e nota (regras na pergunta 10); nota no cartão só com 10+ avaliações. **Sem "usar minha localização"** (step 2). — ✅ **resolvida em 19/11**: `busca.html` (1–3, 10, 11, 14 atualizados; novos 15 preço, 16 nota) e `busca-tablet-desktop.html` (B1–B4). Km = "~N km do seu bairro" (centroide do bairro do tutor; abaixo de 1 km, "menos de 1 km"); só com a cidade, sem km e "Distância" desativada. Ordem por nota: 10+ avaliações primeiro, as outras no fim. Também: o quadro 6 (erro) deixa de esmaecer a lista a 60% (AAA); no tablet/desktop, o cabeçalho mostra só a cidade e a origem da distância fica em "Distância a partir de".
11. **Pet que faleceu (T-063):** em Minha conta, opção no pet, com confirmação e texto cuidadoso; diz que as reservas futuras são canceladas sem custo e que o histórico fica. Depois de marcado, o pet aparece só no histórico. — ✅ **resolvida em 19/11**: `conta-tutor.html` (quadros 16 a 21) e `conta-tutor-tablet-desktop.html` (K16 a K19). Regras na pergunta 13.
12. **Limite na busca por CEP (T-041):** uma linha, no padrão do login (*"Muitas tentativas. Tente de novo em {minutos} min."*). — ✅ **resolvida em 19/11**: `busca.html` (quadro 17) e `busca-tablet-desktop.html` (B5). Os botões das cidades continuam funcionando.
