# Mocks de tela — fila para o código

> Os mocks `.html` — os nomes da tabela abaixo — **ficam em `docs/mocks/`**. Não confundir com
> `docs/arch/telas.md` (§17, as regras das telas).

Mocks de revisão em HTML + Tailwind v4, só com os tokens de `docs/marca-identidade.md` §3.1. Abrem sozinhos no navegador (o CSS vai embutido). **São referência visual e de comportamento, não código para copiar:** a implementação é Django templates + HTMX + Tailwind.

| Arquivo | Tela | Etapa | Situação |
|---|---|---|---|
| `busca.html` · `busca-tablet-desktop.html` | Busca do tutor | E3.5 | ✅ celular, tablet e desktop validados · distância, "Ordenar por", nota com 10+ e limite de CEP (celular 1–17, tablet/desktop B1–B5) · pendências 18, 23 e 25 (ver lote de 21 e 22/11) · pendência 35 (b), "Atende alguns bairros de {cidade}" (celular 19, tablet B7, desktop B8; ver lote de 26/11) |
| `carrinho.html` · `carrinho-tablet-desktop.html` | Carrinho com seletor de pagamento (Pix direto ao pet shop) | E3.5 | ✅ validados — seletor de pagamento nos quadros com horário, linhas da marca §6.1, o Pix tem 20 min (pergunta 12; nota do quadro 5), escala AAA · endereço do atendimento (T-062, celular 12–17, tablet/desktop C5–C8) · pendências 13, 18, 20, 23 e 25 (ver lote de 21 e 22/11) · pendência 34, bairro não reconhecido (ver lote de 25/11) |
| `checkout-pix.html` | Checkout (seletor) · Reserva criada: Aguardando confirmação do Pix / Confirmado / Reserva cancelada por falta de pagamento · espaço do QR (step 2) | E3.5 (T-013) | ✅ validada · Pix com prazo de 20 min ("Pague até as {hora}") e estado "Reserva expirada" (E1–E3) · pendências 18 e 24 (ver lote de 21 e 22/11) · pendência 33, "só um pet" (S1–S11; ver lote de 25/11) |
| `escolher-horario.html` · `escolher-horario-tablet-desktop.html` | Escolher horário | E3.5 | ✅ celular, tablet e desktop validados · pendências 18, 21 e 23 (ver lote de 21 e 22/11) |
| `cadastro-pet.html` · `cadastro-pet-tablet-desktop.html` | Cadastro do pet | E3.5 | ✅ celular, tablet e desktop validados · pendência 23 (ver lote de 21 e 22/11) |
| `conta-tutor.html` · `conta-tutor-tablet-desktop.html` | Entrar · criar conta · minha conta | E3.5 | ✅ celular, tablet e desktop validados · endereços e endereço padrão (T-062, quadros 5–9, K3–K6) · recuperação de senha (T-014, quadros 10–15, K7–K11) · tablet de Minha conta, endereços e senha nova (K12–K15) · assunto do e-mail "…na Auzza" (marca feminina) e exclusão de conta antes do oficial (T-042) · pet que faleceu (T-063, quadros 16–21, K16–K19) · pendências 17, 23, 29 e 32 (ver lote de 21 e 22/11) · pendência 34, bairro não reconhecido (ver lote de 25/11) |
| `agenda-do-dia.html` | Agenda do dia (balcão) | E3.5 (T-017) | ✅ v3 validada — "Ligar" em todo cartão; "Pagamento pendente" com "Recebi o Pix" e "Cancelar por falta de pagamento" (só dono, com confirmação); dono × operador; E2 sem esmaecer; escala AAA · cartão pendente com "expira às {hora}" (Pix de 20 min) · pendência 23 (ver lote de 21 e 22/11) |
| `vagas-e-horarios.html` | Vagas (Pet Móvel) · Horários (Pet Shop) · pedido de remarcação · página do tutor | E4 | ✅ 3 tamanhos · van opcional fechada com o arquiteto · pendência 23 (ver lote de 21 e 22/11) |
| `fila-do-dia.html` | Fila do dia: Chegou · No banho · Pronto · concluir · não compareceu · remanejar · atraso | E4 | ✅ validada · pendência 6 resolvida (operador sem nome, filtros no aparelho, sem esmaecer, "Ligar" em todo cartão) · pendência 23 (ver lote de 21 e 22/11) |
| `taxi-dog.html` | Montagem das viagens (dono) e viagem em curso (motorista) | E4 / piloto | ✅ validada · pendência 6 resolvida (motorista escolhe a viagem no aparelho, X13–X15; tutor sem artigo; sem esmaecer) · pendências 18 e 22 (ver lote de 21 e 22/11) · pendência 34, marca "bairro informado pelo cliente" (ver lote de 25/11) |
| `catalogo.html` | Catálogo em lote · tabela completa · o que atendo | antes do piloto aberto (G24) | ✅ validada · pendências 19 e 23 (ver lote de 21 e 22/11) · pendência 35 (a), "Onde atende" do Pet Móvel (G9, G12–G14; ver lote de 26/11) |
| `resultado-do-mes.html` | Resultado do mês (margem por van / resultado da loja) | onda 1 | ✅ validada · pendência 27 ("Lançar custos", linha "Custos da empresa, sem dividir", R7) (ver lote de 21 e 22/11) |
| `tutor-agendamentos.html` | Meus agendamentos · detalhe · cancelar · remarcar · consulta por atraso · avaliação · contestar não comparecimento · P5 no carrinho de celular · reserva cancelada por falta de pagamento | E4/E5 (cancelar e remarcar mexem em dinheiro) | ✅ validada — estado novo na lista (A) e no detalhe (K), status com ícone e palavra, escala AAA · quem devolve no MVP (T-033) em C, C2, C3, E, E2, G e no detalhe ("Total da reserva"); cabeçalho de tablet/desktop só com a cidade · devolução em até 24 h · C4 cancelar antes do Pix · pendências 23 e 25 (ver lote de 21 e 22/11) |
| `painel-fechar-relatorio-confiabilidade.html` | Fechar o dia com clientes · relatório básico · minha confiabilidade | E4 | ✅ validada · pendências 23 e 31 (ver lote de 21 e 22/11) |
| `painel-equipe.html` | Painel da equipe (interno, desktop): Hoje · Fornecedores · Clientes · Demanda · Mensagens simuladas · Saúde | pré-voo do MVP (T-065) | ✅ desktop P1–P6 (visão geral, "Ainda não disponível", Pix pendentes, fornecedores, clientes, mensagens simuladas) e tablet T1–T5 (tabelas viram fichas); sem celular · pendências 15, 23 e 28 — back-office com ações e custos da plataforma (ver lote de 21 e 22/11) · sem aviso de CNPJ repetido (revisão do arquiteto, §17.11.19 item 8) · pendência 35 (c), "Onde atende" por cidade (P8, P12, P13) |
| `cadastro-fornecedor.html` · `cadastro-fornecedor-tablet-desktop.html` | Cadastro do pet shop (autocadastro + estados) | antes do piloto (T-070) | ✅ pendência 14 · CNPJ já cadastrado recusado no campo (quadro 6b) · pendência 35 (a), "Onde atende" do Pet Móvel (8, 8b, 8c, CT6, CD7; ver lote de 26/11) |
| `erros.html` | Páginas de erro 404 e 500 | antes do piloto (T-077) | ✅ pendência 26 |
| `custos-pet-shop.html` | Custos do pet shop (lançar, editar, parar de repetir) | E4 (T-036) | ✅ pendência 27 |
| `dados-do-pet-shop.html` | Dados do pet shop e logins da equipe | antes do piloto (T-076) | ✅ pendência 29 · CNPJ já cadastrado recusado no campo (quadro 3b) · pendência 35 (c), "Onde atende" por cidade (2, T1) |
| `painel-navegacao.html` | Menu do painel do pet shop (dono e operador) | antes do piloto (T-075) | ✅ pendência 30 |
| `termos-e-privacidade.html` | Termos de uso, termos para pet shops, política de privacidade e novo aceite | antes do piloto (G60; T-078, T-079) | ✅ pendência 32 |

**Fora dos mocks (ainda não dá para desenhar):** extrato e cartão — step 2, com o gateway.
> ✅ O pagamento do MVP é Pix direto ao pet shop, sem gateway — ver **Pendências para o designer (15/11/2026)**, no fim.

## Perguntas abertas que vieram das telas
1. ✅ **Catálogo — K6 (multiplicadores):** o dono digita **preço e tempo por porte** para cada serviço (como a tabela de balcão). A **pelagem** entra como acréscimo: **tempo a mais sempre** (agenda) e **valor a mais opcional** (chave "Cobro a mais por pelagem", porque há pet shop que não cobra). A tabela é gerada e o dono ajusta exceções; **ao gerar de novo, os ajustes à mão são mantidos** (aviso "3 valores ajustados à mão foram mantidos" + "Recalcular esses também"). "Incluso no banho": com banho não cobra, só soma o tempo; sozinho cobra o preço avulso. Docs: `catalogo-servicos.md` §5.6 e K6.
2. **Taxi dog:** ✅ tolerância do motorista: **15 min**.
   - **Busca:** ✅ **G63** (`cancelamentos.md` §4.4 · `architecture.md` §7). O cartão da busca passa por estados (1 motorista chegou · 2 15 min vencidos · 3 aguardando o tutor · 4 resposta do tutor · X "Problema nosso"). "Busca não realizada" só com as 4 provas; o pet shop **não** remarca nem cancela; "Mandar o motorista de novo" só depois de o tutor pedir. Telas: `taxi-dog.html` X5, X6, X8, X9, X11; tutor em `tutor-agendamentos.html` I1, I2, I3.
   - **Entrega:** ninguém em casa → o motorista segue as próximas entregas e **volta depois** para tentar de novo; o pet shop recebe aviso para falar com o tutor; o tutor é notificado em cada passo.
   - ✅ Dinheiro (G63): remarcar → o taxi dog de hoje fica com o pet shop (com taxi dog na nova data, paga de novo, como reserva nova); sem resposta → não comparecimento (50%) no prazo de sempre; "Problema nosso" → estorno integral.
   - ✅ A van do Pet Móvel também tem **15 min** de tolerância (`notificacoes.md` §8: os dois iguais).
   - Templates novos de WhatsApp para esses avisos → G2.
4. ✅ **P5 no carrinho (multiplos-pets §3.2.2):** com 2+ pets e taxi dog, o carrinho pergunta como voltar ("Esperar e trazer juntos" padrão · "Trazer cada um quando ficar pronto"); a montagem das viagens mostra a preferência. Está no `carrinho.html` (celular, quadros 9 e 11), no `carrinho-tablet-desktop.html` e no `taxi-dog.html`; o quadro H1 de `tutor-agendamentos.html` é o mesmo trecho isolado.
5. ✅ **P6 — taxi dog segue o último pet ativo (multiplos-pets §3.5.1):** cancelar só um pet mantém o taxi dog sem desconto; cancelar o último leva o taxi dog junto com o mesmo desfecho (0% / 25%); não comparecimento do último = 50%; cancelamento pelo fornecedor = estorno integral; "Incluso" não tem valor. Telas: `tutor-agendamentos.html` quadros C2 e C3.
3. ✅ **Resultado do Pet Shop:** loja inteira no piloto; **por funcionário no step 2**; taxi dog sem corte próprio.
6. ✅ **Pix na agenda do dia:** (a) **só o dono** vê o valor da reserva pendente e os botões "Recebi o Pix" e "Cancelar por falta de pagamento"; o OPERADOR vê o selo "Pagamento pendente" e o "Ligar" (`docs/arch/seguranca-lgpd.md` §16.2 continua valendo para o valor). (b) "Cancelar por falta de pagamento" aparece **desde a criação da reserva até ela expirar**, nos 20 min do Pix (pergunta 12), e o cartão continua sem a hora em que o agendamento foi feito (§7.2 não muda); a confirmação pede para conferir o extrato e oferece "Ligar" antes. (c) "Recebi o Pix" **pede confirmação** (mostra o valor de novo) e **não tem desfazer**. → levar ao arquiteto (`docs/arch/modelagem-dados.md` §3.7.3 e `docs/arch/seguranca-lgpd.md` §16.2, T-017).
7. **Microcopy de pagamento (aprovada; a `marca-identidade.md` será atualizada pelo Claude Code com o mesmo texto):**
   - ✅ §6.1, antes de ter horário: *"Pagamento por Pix, direto ao pet shop."*
   - ✅ §6.1, embaixo de "Confirmar agendamento": *"Depois de confirmar, você vê a chave Pix do pet shop."*
   - ✅ §6.2, Pix pendente: ver pergunta 12.
   - ✅ §6.2, dois pets: *"Tudo certo, os banhos do Thor e da Lulu estão confirmados"* e *"Seus pets estão em boas mãos"*.
   - ✅ "Erro de pagamento" sai do MVP.
   - ✅ Painel: *"Recebeu este Pix?"*; o nome do tutor sem artigo (*"Ligar para Tata"*).
   - ✅ Tutor, reserva cancelada por falta de pagamento: *"Reserva cancelada: o pet shop não recebeu o Pix. Se você já pagou, fale com o {pet shop}."* + botão de contato do pet shop; sem valor retido e sem linguagem de multa.
8. ✅ **Agenda do dia, "Sem conexão":** a agenda **não fica esmaecida** (esmaecer a 60% derrubava o contraste abaixo do AAA). Só a faixa vermelha avisa, com **"Atualizado às {hora}" em destaque dentro dela**; o "Atualizado às" do cabeçalho sai enquanto a faixa está na tela. Mock: `agenda-do-dia.html` E2. → a `marca-identidade.md` §7.2 (linha "Sem conexão desde {hora}") muda junto.
9. ✅ **Respondida pelo arquiteto:**
   - **Aviso ao tutor: sim, nos dois casos.** Notificações novas **"Pix confirmado"** e **"Reserva cancelada por falta de pagamento"**, pelo motor da T-022 (o envio real pelo WhatsApp é step 2; no MVP o motor só simula, e as mensagens aparecem em "Mensagens simuladas" do painel da equipe). No MVP o **M1 vira "Reserva criada"**, sai na criação e pede o Pix; quem diz "confirmado" passa a ser o "Pix confirmado". O texto atual do M1 ("Agendamento confirmado!", "Total pago") não vale no MVP → lista do G2. Notas atualizadas em `checkout-pix.html` R1 e `agenda-do-dia.html` D3.
   - **Telefone do pet shop:** campo novo de **telefone de contato no `Fornecedor`** (a unidade, não a `Empresa`), visível ao tutor. Entra na T-013, preenchido pelo seed para todo fornecedor; é o número do botão "Ligar para o {pet shop}" (`checkout-pix.html` X1–X3, `tutor-agendamentos.html` K). Coluna nova: não para a fila. `docs/arch/modelagem-dados.md` §3.9.1.
   - **Reserva cancelada em Meus agendamentos:** fica em **"Próximos" com o selo "Cancelada" até a data passar**, e depois vai para "Anteriores". **Vale para todo cancelamento**, de quem quer que seja. `docs/arch/telas.md` §17.11.16 · T-016. Mock: `tutor-agendamentos.html` A.
10. **Lote do pré-voo — levar ao arquiteto:**
   - **Busca, ordenar por preço (T-039):** ordena pelo **preço total da reserva** (todos os pets e serviços escolhidos + taxi dog). Sem pet e serviço escolhidos, a opção fica desativada e diz por quê.
   - **Busca, ordenar por distância:** os **Pet Móveis ficam no topo**, antes dos Pet Shops (vão até o tutor; não mostram km). Entre eles, a ordem segue a próxima vaga.
   - **Busca, km:** *"~2 km do seu bairro"* (km inteiro; abaixo de 1 km, *"menos de 1 km"*), medido do centroide do bairro do tutor. **Visitante só com a cidade:** sem km; "Distância" e "Preço" desativadas com o motivo; vale "Nota".
   - **Painel da equipe (T-065):** com o Pix expirando em 20 min (pergunta 12), o painel mostra **todas as reservas aguardando o Pix, pela hora em que expiram** (selo amarelo com 5 min ou menos), e conta **"Expiradas sem Pix"**.
   - **Painel da equipe, Clientes:** **recorrente** = 2+ atendimentos concluídos **no mesmo pet shop**, contando **por reserva** (dois pets na mesma reserva = 1); cancelada e não comparecimento não contam. Selo **"Cliente do app"** = tem atendimento concluído em **outro** pet shop. O bloco separa: novos no app · novos no pet shop (já clientes do app) · recorrentes no pet shop. Clientes e Demanda com seletor **7 dias · 30 dias**.

11. ✅ **Endereço padrão — levar ao arquiteto (`docs/arch/modelagem-dados.md` §3.8.4, campo `Endereco.padrao`):**
   - o **primeiro endereço salvo vira o padrão**; em Minha conta, cada endereço que não é o padrão tem **"Usar como padrão"**;
   - **escolher outro endereço no carrinho não muda o padrão**;
   - **apagar o padrão:** sobrando **um** endereço, ele vira o padrão; sobrando **dois ou mais**, **fica sem padrão**, e o próximo carrinho que precisar de endereço (Pet Móvel ou taxi dog) **não pré-seleciona nenhum**: o tutor escolhe. Motivo: endereço errado leva a van ou o motorista para a casa errada; o sistema não palpita;
   - Minha conta tem **"Adicionar endereço"**, com o mesmo formulário do carrinho (CEP, número, complemento, "Salvar como: Casa · Trabalho · Outro").
   Mocks: `conta-tutor.html` 5–9 (7b apagar o padrão, 7c sem padrão, 8 vazio, 9 adicionar), `conta-tutor-tablet-desktop.html` K3–K6, `carrinho.html` 17, `carrinho-tablet-desktop.html` C8.
   - **Frase de marca no criar conta (desktop, K2):** a frase grande **varia a cada visita** entre cinco: *"Cheirinho de banho, sem complicação."* · *"Cada pet do seu jeito, cada banho no seu tempo."* · *"Banho e tosa na palma da mão."* · *"Agendar o banho do seu pet ficou simples."* · *"Banho e tosa na sua porta ou perto de você."* **Provisórias: melhorar antes da versão oficial**, com o branding → `marca-identidade.md` depois.

12. ✅ **Prazo do Pix e devolução — levar ao arquiteto (`docs/arch/modelagem-dados.md` §3.7.3, T-013, T-017, T-022):**
   - **O Pix tem 20 min**, o mesmo prazo do gateway no step 2 (`CLAUDE.md`). A Reserva criada mostra *"Pague até as {hora}"* e *"Faça o Pix até as {hora} para garantir o horário. O pet shop confirma o recebimento, e a reserva passa para Confirmado. Se o Pix não for confirmado até lá, a reserva é cancelada e o horário fica livre."* (texto §6.2).
   - **Sem "Recebi o Pix" em 20 min, a reserva expira sozinha** e o horário fica livre. **Não há confirmação depois do prazo** (piloto controlado). O tutor vê *"Reserva expirada"* (selo "Cancelada"), com "Agendar de novo" e a rede de segurança *"Se você já fez o Pix, fale com o {pet shop}."* Notificação: a mesma "Reserva cancelada por falta de pagamento" (texto com o G2).
   - **Agenda do dia:** o cartão pendente mostra *"expira às {hora}"*; ao expirar, sai da agenda.
   - **Tutor cancela antes de pagar:** sem custo e sem valores, mesmo com menos de 4h (*"Você ainda não fez o Pix desta reserva. Cancelar não custa nada…"*).
   - **Devolução pelo pet shop: em até 24 horas**, pelo Pix, fora da Auzza (*"Em até 24 horas, fora da Auzza. Se não chegar, fale com o pet shop."*).
   - **Crédito no app em vez de devolução: fica para o step 2**. No MVP a devolução é só pelo Pix. No step 2, com o gateway, decidir o formato (crédito com o pet shop ou saldo na Auzza) depois de ver as exigências legais (regulação de pagamentos) → lista do step 2.
   Mocks: `checkout-pix.html` (R1–R5 com o prazo; novos E1–E3), `agenda-do-dia.html` (cartão pendente), `carrinho.html` (nota do quadro 5), `tutor-agendamentos.html` (C, C2, C3, E, E2, G com 24 h; novo C4), `painel-equipe.html` (Hoje, P3, T2).

13. ✅ **Pet que faleceu — levar ao arquiteto (T-063; `docs/arch/modelagem-dados.md` §3.3, §3.7.4; `multiplos-pets.md` §3.5.1; `cancelamentos.md`):**
   - a opção fica **no fim de "Editar pet"** ("Informar que o {pet} faleceu"), separada de "Salvar"; texto sem cor de alerta;
   - **dá para desfazer**: o pet vai para **"Histórico"** em Minha conta, com "Desfazer"; desfazer devolve o pet a "Meus pets" com o mesmo cadastro, mas **as reservas canceladas não voltam**;
   - as **reservas futuras do pet são canceladas sem custo, mesmo com menos de 4h**; numa reserva com outros pets, o tutor **escolhe quais pets cancelar** (o que faleceu sempre; os outros vêm desmarcados);
   - cancelar o **último pet ativo de uma reserva com taxi dog cancela o taxi dog junto** (P6); enquanto outro pet vai, o taxi dog continua;
   - Pix já pago: **o pet shop devolve pelo Pix em até 24 horas**, sem retenção; sem Pix feito, nada a devolver;
   - o pet shop vê **"Cancelada pelo tutor"**, igual a qualquer cancelamento do tutor, **sem o motivo**;
   - o pet no histórico some do carrinho, da busca e do cadastro de reserva; os atendimentos anteriores continuam em Meus agendamentos.
   Mocks: `conta-tutor.html` 16–21, `conta-tutor-tablet-desktop.html` K16–K19.

> Regra de trabalho: toda tela em celular, tablet e desktop, nas versões Pet Móvel e Pet Shop (com e sem taxi dog). Onde o layout é idêntico entre as versões, o mock mostra uma versão por tamanho e diz isso na nota. Exceção: a tela do motorista do taxi dog é celular e tablet (sem desktop).

---

## Decisões de 14/11 — aplicadas nos docs

As Partes C a F (cadastro do pet e conta do tutor · Vagas e Horários com o pedido de remarcação · agenda do dia v2 · van opcional por horário) estão registradas em: `docs/arch/modelagem-dados.md` §3.5.5.2, §3.5.5.10 e `docs/arch/telas.md` §17.11.6–§17.11.17 · `marca-identidade.md` §6.9–§6.11, §7.3–§7.4 · `cancelamentos.md` §5.5 · `notificacoes.md` N12, N13. Os detalhes só visuais ficam nos próprios mocks.

---

## Pendências para o designer (15/11/2026)

Decisões da conversa de arquitetura de 15/11 (`architecture.md` §6, linhas de 15/11): **no MVP o
pagamento é Pix direto ao pet shop, a plataforma não toca no dinheiro e não há gateway.**

> **Pendência aberta trava a tarefa da tela** (`docs/fila.md`, "Para se" de toda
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
   individual). **Não personalizar pela pessoa logada.** — ✅ **resolvida em 19/11**: `fila-do-dia.html` (F1, F3, F4, F7, F9, F11: van e profissional como filtro guardado no aparelho; aviso de atraso pela van, "A Van 1 está 1h atrasada…"; sem "você") e `taxi-dog.html` (novos X13–X15: o motorista escolhe a viagem do dia no aparelho, com "Trocar viagem" em X4/X10; X5 "este carro recebe um chamado"). Junto: sem cartão esmaecido (AAA), "Ligar" em todo cartão da fila (como a agenda v3), nome do tutor sem artigo e sem gênero no painel do taxi dog, devolução do "Problema nosso" pelo pet shop em até 24 h. Na agenda do dia já estava aplicado (v3).

## Pendências para o designer — lote do pré-voo do MVP (19/11/2026)

Ordem de entrega: 7 → 8 → 9 → 10 → 5 → 6 → 11 → 12.

7. **Endereços do tutor (T-062):** no carrinho, bloco **"Endereço do atendimento"** — escolher um salvo ou **"Adicionar endereço"** pelo CEP, com **"Salvar como: Casa · Trabalho · Outro"**; só aparece quando precisa (Pet Móvel ou taxi dog). Em Minha conta, lista de endereços com editar e apagar; sai a nota "endereço não aparece aqui no piloto". — ✅ **resolvida em 19/11**: `carrinho.html` (quadros 1–3, 9, 11 e, novos, 12–17), `carrinho-tablet-desktop.html` (C1, C2, C4 e, novos, C5–C8), `conta-tutor.html` (5–9, com 7b e 7c), `conta-tutor-tablet-desktop.html` (K3–K6). Regras do endereço padrão na pergunta 11. Endereço fora da cidade do Pet Móvel ou dos bairros do taxi dog aparece desativado, com o motivo. O cabeçalho de tablet e desktop passa a mostrar só a cidade da busca.
8. **Recuperação de senha (T-014):** pedir o link (e-mail) · "e-mail enviado" · nova senha · link expirado · texto do e-mail. — ✅ **resolvida em 19/11**: `conta-tutor.html` (quadros 10–15), `conta-tutor-tablet-desktop.html` (K7–K11). Nenhuma tela revela se o e-mail tem conta; um campo de senha com "mostrar"; depois de salvar, o tutor entra de novo. **O link vale 1 hora**: `PASSWORD_RESET_TIMEOUT = 3600`, no lugar dos 3 dias do Django → levar ao arquiteto (T-014).
9. **Painel da equipe (T-065), desktop e tablet, interno:** Hoje (reservas, Pix pendentes — todas as reservas aguardando o Pix, pela hora em que expiram, + "Expiradas sem Pix" (perguntas 10 e 12) —, cancelamentos, não comparecimentos) · Fornecedores (vagas abertas até, alerta de horizonte curto, confiabilidade) · Clientes (novos e recorrentes) · Demanda (buscas sem resultado por região) · Mensagens simuladas (por reserva) · Saúde (worker, erros). Cada bloco leva à lista detalhada; estado **"Ainda não disponível"** para bloco sem dado. — ✅ **resolvida em 19/11**: `painel-equipe.html` (desktop P1–P6, tablet T1–T5; regras na pergunta 10). A equipe só olha e liga: quem confirma ou cancela o Pix é o dono.
10. **Busca com distância (T-039):** km no cartão do Pet Shop (Pet Móvel continua "vai até você"); ordenação por distância, preço e nota (regras na pergunta 10); nota no cartão só com 10+ avaliações. **Sem "usar minha localização"** (step 2). — ✅ **resolvida em 19/11**: `busca.html` (1–3, 10, 11, 14 atualizados; novos 15 preço, 16 nota) e `busca-tablet-desktop.html` (B1–B4). Km = "~N km do seu bairro" (centroide do bairro do tutor; abaixo de 1 km, "menos de 1 km"); só com a cidade, sem km e "Distância" desativada. Ordem por nota: 10+ avaliações primeiro, as outras no fim. Também: o quadro 6 (erro) deixa de esmaecer a lista a 60% (AAA); no tablet/desktop, o cabeçalho mostra só a cidade e a origem da distância fica em "Distância a partir de".
11. **Pet que faleceu (T-063):** em Minha conta, opção no pet, com confirmação e texto cuidadoso; diz que as reservas futuras são canceladas sem custo e que o histórico fica. Depois de marcado, o pet aparece só no histórico. — ✅ **resolvida em 19/11**: `conta-tutor.html` (quadros 16 a 21) e `conta-tutor-tablet-desktop.html` (K16 a K19). Regras na pergunta 13.
12. **Limite na busca por CEP (T-041):** uma linha, no padrão do login (*"Muitas tentativas. Tente de novo em {minutos} min."*). — ✅ **resolvida em 19/11**: `busca.html` (quadro 17) e `busca-tablet-desktop.html` (B5). Os botões das cidades continuam funcionando.

## Pendências para o designer — lote de 21 e 22/11/2026

13. **Serviço bloqueado ou não disponível no carrinho (T-037, G53):** o estado "em cinza" foi desenhado antes da regra AAA. — ✅ **resolvida em 21/11**: `carrinho.html` (quadros 1 e 2; novo 18) e `carrinho-tablet-desktop.html` (C1–C8; novo C9). Linha de texto, fora do `fieldset`, numa lista com nome para o leitor de tela; sem caixa, sem preço, sem duração, sem `opacity`. Dois grupos no fim da lista, cada um na ordem do catálogo: primeiro círculo cortado + **"Não disponível."** + *"Esse lugar não faz para o perfil {do/da/de} {pet}."*; depois escudo + **"Não indicado."** + `AplicabilidadeServico.motivo` (frase completa; textos do seed para tosa na máquina em curto, duplo e duro e tosa na tesoura em curto). Texto em `text-main`. `ativo = False` não aparece.
14. **Cadastro do fornecedor (novo):** — ✅ **resolvida em 21/11**: `cadastro-fornecedor.html` (1–25 e 6b) e `cadastro-fornecedor-tablet-desktop.html` (CT1–CT4, CD1–CD5). Entrada em `/para-pet-shops` + "Tenho um pet shop" no rodapé (fora da busca). Passos: Conta · Empresa (nome + razão social obrigatória, separada; CNPJ; telefone; tipo) · Onde atende (Pet Móvel: só cidades) · Equipe e vans · Catálogo · Horários/Vagas · Chave Pix · Revisar e enviar; obrigatórios: Empresa, Onde atende, Equipe e vans, chave confirmada; catálogo e vagas podem ficar para depois da aprovação. Etapas com ícone + palavra (Feito, Agora, Falta, Depois); "Salvar e sair" e "Continuar cadastro". CNPJ inválido, CNPJ já cadastrado e chave de CPF com erro no campo. Estados: em análise (só leitura, "Cancelar envio e editar"), recusado (motivo + "Corrigir e reenviar"), aprovado ("Para aparecer na busca falta: catálogo, vagas."), pausado ("Pausado · sem reservas novas. As já marcadas continuam." + "Fale com a equipe": WhatsApp e e-mail; agenda do dia normal), chave nova em análise ("Chave nova em análise · os pagamentos continuam na chave atual."), chave nova recusada (motivo + "Corrigir e reenviar"; a atual continua recebendo). Aviso de aprovação por e-mail. Entrada com "Começar cadastro" e "Sem custo por enquanto" (quadro 1) e nos três tamanhos (CT5, CD6); e-mail "Cadastro recusado" com o motivo e "Corrigir e reenviar" (quadro 26). Uma conta por celular, tutor e dono, com "Meus pets · Meu pet shop". O CNPJ já cadastrado é recusado na hora, no campo, com *"Este CNPJ já está cadastrado na {BRAND.name}. Se a empresa já tem conta, fale com a equipe."* (quadro 6b; revisão do arquiteto, `docs/arch/telas.md` §17.11.19 item 8).
15. **Back-office da dona (amplia `painel-equipe.html`):** — ✅ **resolvida em 21/11**: `painel-equipe.html` (P7–P21, T6–T9). Cadastros em análise (fila, ficha completa, coordenada só no Pet Shop, chave com razão social e "Digite a chave no app do seu banco, sem pagar, e confira se o recebedor é {razão social}."; aprovar/recusar com motivo); chaves Pix pendentes lado a lado; ficha do fornecedor ("Movimentado pelo app" 7 dias · 30 dias · mês, "Pix confirmado pelo pet shop, menos devoluções", nunca "ganhos"; reservas, pets, ticket médio, vagas abertas até, cancelamentos por quem cancelou, confiabilidade, avaliações só com 10+ e sempre com a quantidade, recorrentes; pausar/reativar com "{N} reservas futuras e {M} aguardando Pix continuam valendo. O pet shop atende normalmente; só não recebe reservas novas."); clientes (busca por nome ou telefone, ficha, bloquear/desbloquear com "{N} reservas futuras continuam valendo. Se precisar, fale com os pet shops."; motivo só para a equipe). Toda ação com confirmação e histórico (quem, quando, motivo; "Aprovado por {nome} em {data}"). Vazios. Atualiza a cada 1 min; Django Admin só como link de emergência. Sem aviso *"CNPJ já cadastrado em {fornecedor}"* na visão geral (P7), na lista (P8, sem a coluna "Aviso") e na ficha (P9 a P11 e T6): o CNPJ repetido não chega à análise (revisão do arquiteto, `docs/arch/telas.md` §17.11.19 item 8).
16. **Revisão AAA nos mocks anteriores a 18/11** — ✅ **feita em 21/11**: contraste medido em cada texto renderizado (fundo e alfa somados) e busca por `opacity` e `/NN`. Achados viraram as pendências 21 a 23. `text-text-muted`: 7,59:1 no branco e 7,02:1 em `surface`; abaixo de 7:1 em `warning-bg`, `success-bg`, `danger-bg` e `bg-border`. Revisão final em 21/11: nenhum texto abaixo do AAA nos 23 mocks.
17. **Excluir conta (T-042):** — ✅ **resolvida em 21/11**: `conta-tutor.html` (22–28) e `conta-tutor-tablet-desktop.html` (K20, K21). "Excluir conta" no fim de Minha conta, em vermelho e separado. Confirmação: "Seus dados pessoais serão apagados: nome, celular, e-mail, endereços, pets e observações." · "O histórico dos atendimentos fica com os pet shops, sem o seu nome." · "Não dá para desfazer." + senha + "Excluir minha conta" (vermelho) + "Voltar". Reserva futura ativa (confirmada ou aguardando Pix) bloqueia: "Ainda não dá para excluir a conta", cada reserva com o estado e a saída ("Cancelar ou remarcar" / "Cancelar (sem custo)"). Vale igual para tutor bloqueado. Depois: tela inicial deslogada com "Sua conta foi excluída." + e-mail ("Se não foi você que pediu, fale com a equipe: {contato}."). Política de privacidade quando existir (G60).
18. **Botão desativado — padrão global (AAA):** era `bg-border` + `text-text-muted` (5,86:1). — ✅ **resolvida em 21/11**: `carrinho.html` (3, 4, 7, 14, 15, 17; "Em breve" em 2, 5, 8, 9, 11), `carrinho-tablet-desktop.html` (C8; "Em breve" em C2–C4), `escolher-horario.html` (3, 6, 7; dia sem vaga em todos), `escolher-horario-tablet-desktop.html` (dia sem vaga), `checkout-pix.html` (K3), `taxi-dog.html` (X6, X8, X9), `busca.html` e `busca-tablet-desktop.html` (ordenação desativada). Regra no `marca-identidade.md` §7.5.
19. **Seletor do catálogo (G24):** opções não escolhidas em `text-text-muted` sobre `bg-border/60` pareciam desativadas. — ✅ **resolvida em 21/11**: `catalogo.html` (G1, G3, G4, G5, G7, G9, G10). Não escolhidas em `text-main`; escolhida com quadrinho branco, verde e ✓; `radiogroup`.
20. **Pet e endereço que não entram na reserva:** — ✅ **resolvida em 21/11**: `carrinho.html` (3, 12, 16, 17; novos 19 e 20) e `carrinho-tablet-desktop.html` (C5, C7, C8; novos C10 e C11). Pet: **"Não disponível."** + *"Esse lugar não atende o perfil {da/do} {pet}."* (sem sexo informado, sem artigo: "de Mel"). Endereço: **"Fora da área."** + *"Esse lugar não atende {região}."* (cidade no Pet Móvel, bairro onde houver), fora do grupo de escolha. Taxi dog: endereço fora dos bairros também vira texto, com o texto da L21 e sem "Fora da área."; "Eu levo até a loja" e "Adicionar endereço" continuam visíveis. "Nenhum pet atendido" e "nenhum endereço na área": mensagem + saída ("Ver outros lugares", que volta à busca com os pets escolhidos; "Adicionar endereço" no caso do endereço), sem botão de continuar desativado.
21. **Calendário do mês (escolher horário, tablet e desktop):** — ✅ **resolvida em 21/11**: `escolher-horario-tablet-desktop.html` (H3, H4; novo H5). Com vaga = contorno contínuo `brand-primary` + negrito + ponto; sem vaga = contorno fino `text-muted`, tocável (navegação); passado ou além do limite de antecedência = só o número, sem toque. Legenda com miniaturas dos dias. Leitor de tela: "{dia} de {mês}, com vaga / sem vaga"; dia passado, só a data. "Dá para agendar até {data}." quando o mês passa do limite.
22. **Taxi dog, cartão da busca:** — ✅ **resolvida em 21/11**: `taxi-dog.html` (X6, X8, X9). Todo texto sobre `warning-bg` e `success-bg` em `text-text-main` (antes, 6,74 a 6,8:1).
23. **Componentes com alfa (app inteiro):** — ✅ **resolvida em 21/11**: (1) contorno vazio de botão de marcar e círculo de escolha em `border-text-muted` sólido (antes `/40` e `/50`, 1,94 e 2,35:1): `carrinho`, `carrinho-tablet-desktop`, `painel-fechar-relatorio-confiabilidade`, `cadastro-pet`, `cadastro-pet-tablet-desktop`, `tutor-agendamentos`, `escolher-horario`, `escolher-horario-tablet-desktop`, `vagas-e-horarios`; (2) faixa do seletor em `bg-surface` + `border-border`, escolhida com ✓, `radiogroup`: `catalogo`, `busca-tablet-desktop`, `painel-fechar-relatorio-confiabilidade`, `painel-equipe`, `tutor-agendamentos`; (3) célula ajustada à mão sem fundo, ✎ + borda `brand-primary` + negrito: `catalogo` (G2, G6, G8, G11); (4) camada de modal conferida e registrada como exceção no §7.5: `vagas-e-horarios`, `conta-tutor*`, `agenda-do-dia`, `fila-do-dia`. Também: `busca.html` quadro 9 sem o seletor de tipo (G57); `escolher-horario.html`, aviso de erro com `border-danger` sólido.
24. **Checkout: conferir o recebedor:** — ✅ **resolvida em 21/11**: `checkout-pix.html` (R1, R2, R4–R7). "Confira se o recebedor é {razão social}." embaixo da chave, no lugar de "Em nome de…".
25. **Tutor bloqueado:** — ✅ **resolvida em 21/11**: `busca.html` (18), `busca-tablet-desktop.html` (B6), `carrinho.html` (21), `carrinho-tablet-desktop.html` (C12), `tutor-agendamentos.html` (La). Aviso no topo: "Sua conta está bloqueada para novos agendamentos." + "As reservas que você já tem continuam valendo." + "Fale com a equipe" (WhatsApp e e-mail), sem motivo. Busca normal; carrinho guardado, com o aviso no lugar do botão de continuar (sem desativado); reservas existentes visíveis e canceláveis; reserva aguardando Pix pode ser paga. Desfeito o bloqueio, o tutor segue de onde parou.
26. **Páginas de erro (antes do piloto, T-077):** — ✅ **resolvida em 21/11**: `erros.html` (E1–E7), novo. 404: "Não encontramos essa página." + saída conforme quem entrou: dono ou operador → "Ir para a agenda do dia"; tutor ou visitante → "Ir para a busca"; equipe → "Ir para o back-office". 500: "Algo deu errado do nosso lado. Tente de novo em instantes." + "Tentar de novo" + "Voltar ao início" + contato da equipe (o do "Pausado"). Sem detalhe técnico. A 500 é um arquivo pronto, com CSS e logo embutidos, que não consulta sessão nem banco.
27. **Custos do pet shop (painel do dono, três tamanhos):** — ✅ **resolvida em 21/11**: `custos-pet-shop.html` (1–21, D1–D3, T1–T2), novo, e `resultado-do-mes.html` ("Lançar custos" em R1–R6; linha "Custos da empresa, sem dividir" em R1, R3 e R4; novo R7, mês sem custo). Lista do mês agrupada como o resultado (Pet Móvel: por van + "Da empresa"; Pet Shop: "Da loja" + "Do taxi dog"). Formulário: descrição, valor, "Com que frequência? Todo mês · Só neste mês", "A partir de qual mês?" / "Em qual mês?" ("Entra inteiro neste mês, mesmo que dure mais."), categoria opcional (Pessoal · Combustível · Veículo · Aluguel · Produtos · Taxas e impostos · Outro; sem escolha, "Outro"; observada no autocadastro do teste, G25). Pet Móvel: "De qual van? Van 1 · … · Da empresa"; com "Da empresa", "Dividir entre as vans? Não dividir · Dividir entre"; "Dividir entre" → "Quais vans?" (com "Todas", mínimo 2) → "Como? Igual · Pelo faturamento". Pet Shop com taxi dog: "De onde? Da loja · Do taxi dog". Nada pré-marcado. Custo mensal: o valor novo vale do mês escolhido até a próxima mudança que já existir ("Valores deste custo" mostra os trechos; a lista mostra "R$ 1.380 desde outubro · antes R$ 1.200"); "Parar de repetir" a partir de um mês, levando junto as mudanças marcadas depois ("A mudança marcada para dezembro (R$ 1.250) também sai."); para voltar, cria um novo. Custo de um mês só: edita e apaga. Mês passado: só muda por ação explícita, com confirmação que lista os meses ("Isso muda o resultado de setembro, outubro e novembro."); limite = mês em que o custo começou e entrada do pet shop na plataforma. Só o dono vê.
28. **Custos da plataforma (back-office, desktop e tablet):** — ✅ **resolvida em 21/11**: `painel-equipe.html` (P22–P26, T10–T11). Aba "Custos" com cadeado, só com a permissão "ver custos da plataforma"; sem ela, a aba some e o endereço direto mostra aviso sem números. Topo: custos do mês, acumulado desde o início e "Receita · Começa com a comissão, no step 2." (espaço reservado, sem "R$ 0,00"). Lista por categoria (Infraestrutura · Serviços · Jurídico · Marca, obrigatória), com filtro. Valor em reais, o da fatura. Mesmas regras de mês, mudança de valor e parar de repetir do pet shop.
29. **Dados do pet shop (editar depois de aprovado, só o dono):** — ✅ **resolvida em 22/11**: `dados-do-pet-shop.html` (1–16, com 3b, D1, T1), novo. Seções: Empresa · Endereço da loja (ou cidades) · Equipe ou Vans · Taxi dog · Chave Pix · Logins da equipe; "Editar" abre o formulário do cadastro; taxi dog e cidades só em resumo, com "Editar em O que atendo" (a configuração fica só no catálogo). CNPJ novo: aviso antes de salvar; "O CNPJ novo está em análise. Até lá, os dados atuais continuam valendo." (segue na busca e recebendo reservas; as marcadas não mudam); recusado: motivo + "Corrigir e reenviar", dados antigos continuam. Endereço da loja: vai para análise, vale o antigo até a aprovação ("O endereço novo está em análise. Os clientes com reserva serão avisados quando for aprovado."); aprovado, sai ao tutor (WhatsApp, simulado no MVP; uma por reserva, pets juntos com o seu artigo): "O {pet shop} mudou de endereço. O atendimento {do/da/de} {pet} em {dia}, {data}, entre {hora_inicio} e {hora_fim}, será em {endereço novo}. Qualquer dúvida, fale com o pet shop: {telefone}." Remover profissional ou van: bloqueado enquanto houver reserva futura com ele; lista as reservas com "Remanejar". Deixar de oferecer taxi dog ou tirar uma cidade: vale para reservas novas ("{N} reservas marcadas continuam valendo."). Logins da equipe: usuário `{empresa}.{posto}` (começo preenchido), sem e-mail nem celular, sem limite; o dono define e troca a senha; desativar pede confirmação ("Quem estiver usando este login sai na hora."); trocar a senha também encerra as sessões; reativar exige senha nova ("Reativar · defina uma senha nova."). Entrar: campo "Celular, e-mail ou usuário da equipe" (`conta-tutor.html` 1 e 3, `conta-tutor-tablet-desktop.html` K1); erro "Celular, e-mail, usuário ou senha incorretos."; recuperação com usuário: "Logins da equipe não recuperam a senha por aqui. Peça ao responsável pelo pet shop." (só pelo formato; nunca diz se o usuário existe). CNPJ novo que já está cadastrado é recusado na hora, no campo, com a mesma mensagem do cadastro (quadro 3b) — não vira mudança pendente (revisão do arquiteto, `docs/arch/telas.md` §17.11.19 item 8).
30. **Navegação do painel do pet shop (três tamanhos):** — ✅ **resolvida em 22/11**: `painel-navegacao.html` (N1–N10), novo. Dono: Agenda do dia · Fila · Vagas/Horários · Catálogo · Taxi dog (Pet Shop que oferece) · Resultado (com a aba Relatório) · Custos · Confiabilidade · Dados do pet shop. Celular: barra fixa com Agenda, Fila, Vagas (ou Taxi dog, ou Horários) e "Mais" (folha com o resto e "Sair"); tablet: barra lateral estreita com ícone e palavra; desktop: barra lateral de 248 px. Operador: só Agenda, Fila e Taxi dog, "Sair" no cabeçalho; tela do dono aberta pelo endereço: "Esta área é só do responsável pelo pet shop." + "Ir para a agenda do dia". Troca "Meus pets · Meu pet shop" no topo do "Mais" ou da barra lateral (sai do cabeçalho do quadro 21 do cadastro). Faixa "Para aparecer na busca falta: {itens}." em toda tela do dono, com um link por item, até ficar completo. "Fechar este dia" na Agenda do dia, só para o dono (para o operador não aparece). "Fechar o dia" fica em Vagas/Horários.
31. **Fechar o dia com a devolução do MVP:** — ✅ **resolvida em 22/11**: `painel-fechar-relatorio-confiabilidade.html` (Qa–Qc, Q2a–Q2c). Lista em dois grupos: "{N} já pagaram · devolver R$ {total}" (valor por reserva; "O pet shop devolve pelo Pix, em até 24 horas, para quem não remarcar.") e "{N} ainda não pagaram: nada a devolver" ("A reserva é cancelada."). Aviso ao dono: "Quem já pagou recebe o valor inteiro de volta: o pet shop devolve pelo Pix em até 24 horas. Quem ainda não pagou tem a reserva cancelada, sem nada a devolver." WhatsApp, quem pagou: "…Escolha outro horário sem custo: {link}. Se preferir não remarcar, o {pet shop} devolve o valor inteiro pelo Pix, em até 24 horas."; quem não pagou: "O {pet shop} precisou cancelar o atendimento {do/da/de} {pet} em {dia}, {data}. Pedimos desculpas. Como o Pix ainda não tinha sido feito, não há nada a pagar. Escolha outro horário: {link}." Motivo, remarcação sem custo e confiabilidade continuam como estavam.
32. **Política de privacidade, termos de uso e termos para pet shops (três tamanhos):** — ✅ **resolvida em 22/11**: `termos-e-privacidade.html` (L1–L6, A1–A8), novo. Três documentos: "Termos de uso" (tutor), "Termos para pet shops" e uma "Política de privacidade". Páginas de leitura: faixa "Versão provisória do período de teste. A versão oficial será publicada antes do lançamento.", título, "Versão de {data}", sumário com âncoras (lateral fixa no desktop), texto em 18 px, coluna até 680 px; texto de exemplo (o real vem da tarefa de documentação). Links: rodapé da busca, da conta, dos agendamentos e das páginas públicas (termos, política, /para-pet-shops): "Termos de uso · Política de privacidade · Tenho um pet shop · Fale com a equipe" — fora do carrinho, do horário e do checkout; no painel, fim do menu (pendência 30): "Termos para pet shops · Política de privacidade · Fale com a equipe"; seção "Documentos" em Dados do pet shop; confirmação de exclusão ("O que acontece com os dados está na política de privacidade."). Aceite, sem caixa de marcar, logo acima do botão: criar conta ("Ao continuar, você aceita os termos de uso e a política de privacidade.") e cadastro do fornecedor, inclusive para quem já é tutor ("…termos para pet shops e a política de privacidade."). Novo aceite quando a versão muda, no próximo acesso: título por papel ("Atualizamos os termos de uso e a política de privacidade." · "…os termos para pet shops…" · "…os termos e a política…" para os dois papéis), cada documento com a sua versão, links, "Aceitar e continuar", "Sair", "Excluir minha conta". Cada documento tem a própria versão e o próprio aceite: mudou só um, a tela pede só ele, com o título dele ("Atualizamos a política de privacidade."). O operador nunca vê. Sem aceite: tutor só Meus agendamentos (ver, cancelar, pagar o Pix pendente), documentos, sair, excluir; dono só agenda, fila, taxi dog, "Recebi o Pix" e fechar o dia; faixa "Para continuar usando tudo, aceite os termos atualizados." + "Ver e aceitar"; itens fechados continuam no menu, com cadeado, e levam ao aceite. Mudanças em `conta-tutor.html` (2, 23, 24), `conta-tutor-tablet-desktop.html` (K2, K20), `cadastro-fornecedor.html` (2, 3), `painel-navegacao.html` e `dados-do-pet-shop.html`.

## Pendências para o designer — 25/11/2026

33. **Só um pet no checkout (T-013):** com *"{hora} só {o pet}"* num carrinho de 2 ou mais pets, a
    *"Reserva criada"* diz que o outro pet fica fora: *"{O pet} fica fora desta reserva."* — artigo
    pelo sexo (`marca-identidade.md` §5.2.1; sem sexo, sem artigo); plural com 3+ pets no item a.
    O total é só dos pets reservados. O pet de fora **continua no carrinho**, com serviços e
    observação. Na *"Reserva criada"*, **"Agendar {o pet}"** volta ao carrinho só com os pets que
    ficaram de fora. Telas: `checkout-pix.html` R1–R5 e Confirmado, três tamanhos.

    ✅ **Decidida · resolvida em 03/12/2026 (mock):** `checkout-pix.html`, seção 4, quadros S1–S11 —
    Pet Móvel completo (confirmar S1–S3, Aguardando Pix S4–S6, Confirmado S7–S9, pet sem sexo S10) e
    Pet Shop com taxi dog (S11). No confirmar, o pet de fora é uma linha com ícone de pata, em
    `text-main` (sem cor de alerta, sem esmaecer), no resumo de preços. Na *"Reserva criada"*, o bloco
    do pet de fora fica embaixo do resumo da reserva, com o botão de contorno *"Agendar {o pet}"*; o Pix
    continua primeiro. Meus agendamentos, E1–E3 e X1–X3 não mudam. Junto: o selo *"Em breve"* do
    seletor de pagamento não quebra mais a linha no tablet (K2).
    - **(a) "2 de 3" continua no step 2** (`docs/arch/roadmap.md` §8.9). Com 3 pets e um
      *"{hora} só {o pet}"*, a **"Reserva criada"** diz *"A Lulu e a Mel ficam fora desta
      reserva."* e tem **um botão só**, *"Agendar a Lulu e a Mel"*, que volta ao carrinho com as
      duas. Artigo de cada pet pelo sexo (`marca-identidade.md` §5.2.1, G54); sem sexo, sem artigo
      (*"Agendar Lulu e Mel"*).
    - **(b) Taxi dog:** cada reserva tem o seu e cobra pela regra de sempre (*"Incluso"* continua
      incluso), **sem desconto entre reservas** (observar no teste: G84). No confirmar, com taxi dog, uma linha: *"O taxi
      dog desta reserva leva só o Thor."* Pets de reservas diferentes podem cair na mesma viagem
      (quem monta é o dono; o sistema não impede). A pergunta P5 some na reserva de um pet só e
      volta na reserva seguinte se ela tiver 2+ pets.
    - **(c) Carrinho depois da reserva:** o pet reservado sai; os de fora ficam, com serviços,
      observação e o mesmo endereço. *"Agendar a Lulu"* recoloca a Lulu no carrinho **deste** pet
      shop; serviços e observação voltam se ainda estiverem guardados, senão ela entra no estado
      *"Sem serviço"*. Pet falecido ou não agendável: o botão não aparece. Carrinho de outro pet
      shop não é afetado. Pet que já está no carrinho não duplica.
    - **(d) O botão aparece só na "Reserva criada"** (Aguardando Pix e Confirmado). Não aparece em
      Meus agendamentos nem na reserva expirada ou cancelada: **a reserva não guarda quem ficou de
      fora**. O *"Agendar de novo"* da expirada traz só os pets daquela reserva.
    - **(e) No confirmar**, o pet de fora aparece numa linha só, *"Lulu · fica fora desta
      reserva"*, sem serviços, sem subtotal e fora do total. De volta ao carrinho, vem marcado em
      *"Quem vai?"*.
    - **(f) Existe no Pet Móvel e no Pet Shop.** No Pet Shop, os casos são fim de expediente e um
      profissional livre só (o *"{hora} só {o pet}"* só aparece quando cabem menos pets do que o
      carrinho tem — `docs/arch/telas.md` §17.10). **Mock:** Pet Móvel completo + um quadro do Pet
      Shop **com taxi dog** (é ele que mostra a linha do item b).
    - **(g) A M1 é por reserva** e fala só dos pets dela. Nada novo para o G2.

34. **Bairro não reconhecido: o tutor escolhe na lista (T-062, T-030):**
    `docs/arch/modelagem-dados.md` §3.8.1. No *"Adicionar endereço"* — carrinho e Minha conta,
    **três tamanhos** —, o estado *"Não encontramos seu bairro. Escolha na lista:"* com os
    **bairros ativos da cidade daquele CEP** (nunca de outra cidade). **Aparece em três casos:**
    o ViaCEP devolve um bairro que não está na lista curada, devolve **bairro vazio** ou está
    **fora do ar**. **Com o ViaCEP fora do ar, o formulário também pede a rua à mão**, além da lista
    de bairros. Bairro reconhecido continua automático, sem escolha. O tutor nunca digita bairro em
    texto livre. Na **montagem das viagens do taxi dog** (`taxi-dog.html`), o dono vê o endereço
    completo com a marca *"bairro informado pelo cliente"*. Telas: `carrinho.html`,
    `carrinho-tablet-desktop.html`, `conta-tutor.html`, `conta-tutor-tablet-desktop.html`,
    `taxi-dog.html`.
    **A lista pode ter mais de 100 bairros** (Santo André tem 115): **busca dentro da
    lista** (digitar parte do nome e filtrar), não só rolagem. O que o tutor digita só filtra; o
    valor gravado é sempre um bairro da lista.
    **Saída: *"Meu bairro não está na lista"*,** no fim da lista e no estado sem resultado. O
    endereço é salvo com a região = a cidade do CEP, sem bairro (a regra da T-009); **não grava a
    marca** *"bairro informado pelo cliente"* e **não cria linha** em `BairroNaoReconhecido`.
    Efeito: Pet Móvel que atende a cidade inteira atende; Pet Móvel só com alguns bairros →
    *"Fora da área."*; taxi dog → *"Fora da área."*, com *"Eu levo até a loja"*. Nada de *"escolha
    o mais próximo"* nem texto livre.

    ✅ **Resolvida em 26/11/2026 (mock) · validada:** `carrinho.html` (novos 22–24; notas de 13 e
    15), `carrinho-tablet-desktop.html` (novos C13, C14; nota de C6), `conta-tutor.html` (novos 29,
    30; nota de 9), `conta-tutor-tablet-desktop.html` (novos K22, K23) e `taxi-dog.html` (X1, X2,
    X3 e a lista do X9). Bloco **"Bairro"** com *"Não encontramos seu bairro. Escolha na lista:"*,
    campo de busca (*"Digite parte do nome"*, X para apagar) e a lista em grupo de `radio` nativo,
    sem combobox, numa caixa que rola por dentro (seis linhas à vista). A busca filtra por qualquer
    parte do nome, **sem diferença de acento e de maiúscula** (a mesma normalização de
    `regioes/bairros.py`); a contagem (*"115 bairros de Santo André"*, *"5 bairros com “vila p”"*)
    é anunciada ao leitor de tela. O escolhido fica marcado (bolinha e negrito) e repetido embaixo,
    *"Bairro escolhido: {bairro}"*, e continua escolhido se sair do filtro. Sem resultado:
    *"Nenhum bairro de {cidade} com “{texto}”."* + *"Confira o nome ou apague a busca para ver a
    lista inteira."*. Nada vem marcado; sem escolha, o botão fica desativado com *"Falta escolher o
    bairro."*. ViaCEP fora do ar: a cidade aparece com o ícone de certo, entra o campo **"Rua"** e
    a tela **não fala de falha de sistema**. Na montagem do taxi dog, o pet com a marca mostra o
    endereço completo e o selo **"Bairro informado pelo cliente"** (borda `text-text-muted`, texto
    `text-text-main`, sem cor de alerta); os outros pets não mudam, e o motorista e o tutor não veem
    a marca. CSS embutido dos cinco mocks recompilado (`max-h-72`, `overflow-y-auto`).
    *"Meu bairro não está na lista"* é a última opção do mesmo grupo de `radio`, logo abaixo da
    caixa da lista, em todos os blocos (22, 23, 24, C13, C14, 29, 30, K22, K23) e no estado sem
    resultado do quadro 23; os efeitos estão nas notas dos quadros 22 e 24.

## Pendências para o designer — 26/11/2026

35. **Onde o Pet Móvel atende: a cidade inteira ou só alguns bairros (T-070, T-082):**
    `docs/arch/modelagem-dados.md` §3.8.3. O Pet Móvel declara, **por cidade**, *"a cidade
    inteira"* ou *"só alguns bairros"*; o mesmo fornecedor pode misturar. A vaga continua por
    cidade: Vagas não muda.
    - **(a) "Onde atende"** no cadastro do fornecedor e em *"O que atendo"*: por cidade, com
      *"cidade inteira"* ou os bairros escolhidos.
    - **(b) A linha *"Atende alguns bairros de {cidade}"*** no cartão do Pet Móvel na busca, para o
      visitante que deu só a cidade.

    - **(c) O resumo das cidades** em *"Dados do pet shop"* e na ficha do back-office: uma linha por
      cidade, com *"Cidade inteira"* ou *"{N} bairros"* (03/12, junto com a 35).

    ✅ **Resolvida em 03/12/2026 (mock):**
    - **(a)** `cadastro-fornecedor.html` (8, novos 8b e 8c), `cadastro-fornecedor-tablet-desktop.html`
      (novos CT6, CD7) e `catalogo.html` (G9; novos G12–G14). Cada cidade marcada pergunta *"Em
      {cidade}, a van atende"* — *"Cidade inteira"* · *"Só alguns bairros"* —, **sem nada pré-marcado**
      (03/12). *"Só alguns bairros"* abre a lista dos bairros ativos da cidade, com busca no padrão da
      pendência 34 (filtra por qualquer parte do nome, sem diferença de acento e de maiúscula; contagem
      anunciada), em caixas de marcar, numa caixa que rola por dentro; no desktop, em duas colunas.
      Embaixo, *"{N} bairros escolhidos: …"*; o bairro marcado continua escolhido fora do filtro. Sem
      resultado: *"Nenhum bairro de {cidade} com “{texto}”."*. Sem *"meu bairro não está na lista"*: a
      lista é curada (G55). O *"Continuar"* (e o *"Salvar"* do catálogo) fica desativado, com uma linha
      por cidade: *"Falta dizer se a van atende {cidade} inteira ou só alguns bairros."* · *"Falta
      escolher os bairros de {cidade}."*. No catálogo, *"Regiões de atendimento"* do Pet Móvel vira
      **"Onde atende"**; tirar bairro ou cidade vale para reservas novas, com a linha *"As {N} reservas
      já marcadas em {bairro} continuam valendo."* (regra da pendência 29).
    - **(b)** `busca.html` (novo 19) e `busca-tablet-desktop.html` (novos B7, B8): embaixo de *"Vai até
      você"*, *"Atende alguns bairros de {cidade}"*, com ícone de lugar, em `text-main`. Pet Móvel da
      cidade inteira não tem linha. Com CEP, a linha não aparece: o Pet Móvel aparece só se atende o
      bairro.
    - **(c)** `dados-do-pet-shop.html` (2, T1) e `painel-equipe.html` (P8, P12, P13): uma linha por
      cidade; no back-office, *"Ver os {N} bairros"* abre a lista (`details` nativo), para quem aprova
      ver que a área é parcial. → levar ao arquiteto: T-076 e T-072 também mostram o resumo.
