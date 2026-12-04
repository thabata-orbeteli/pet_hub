# Mocks de tela — fila para o código

> Os mocks `.html` — os nomes da tabela abaixo — **ficam em `docs/mocks/`**. Não confundir com
> `docs/arch/telas.md` (§17, as regras das telas).

Mocks de revisão em HTML + Tailwind v4, só com os tokens de `docs/marca-identidade.md` §3.1. Abrem sozinhos no navegador (o CSS vai embutido). **São referência visual e de comportamento, não código para copiar:** a implementação é Django templates + HTMX + Tailwind.

| Arquivo | Tela | Etapa | Situação |
|---|---|---|---|
| `busca.html` · `busca-tablet-desktop.html` | Busca do tutor | E3.5 | ✅ celular, tablet e desktop validados · distância, "Ordenar por", nota com 10+ e limite de CEP (celular 1–17, tablet/desktop B1–B5) · pendências 18, 23 e 25 · pendência 35 (b), "Atende alguns bairros de {cidade}" (celular 19, tablet B7, desktop B8; ver lote de 26/11) |
| `carrinho.html` · `carrinho-tablet-desktop.html` | Carrinho com seletor de pagamento (Pix direto ao pet shop) | E3.5 | ✅ validados — seletor de pagamento nos quadros com horário, linhas da marca §6.1, o Pix tem 20 min (pergunta 12; nota do quadro 5), escala AAA · endereço do atendimento (T-062, celular 12–17, tablet/desktop C5–C8) · pendências 13, 18, 20, 23 e 25 · pendência 34, bairro não reconhecido (ver lote de 25/11) |
| `checkout-pix.html` | Checkout (seletor) · Reserva criada: Aguardando confirmação do Pix / Confirmado / Reserva cancelada por falta de pagamento · espaço do QR (step 2) | E3.5 (T-013) | ✅ validada · Pix com prazo de 20 min ("Pague até as {hora}") e estado "Reserva expirada" (E1–E3) · pendências 18 e 24 · pendência 33, "só um pet" (S1–S11; ver lote de 25/11) |
| `escolher-horario.html` · `escolher-horario-tablet-desktop.html` | Escolher horário | E3.5 | ✅ celular, tablet e desktop validados · pendências 18, 21 e 23 |
| `cadastro-pet.html` · `cadastro-pet-tablet-desktop.html` | Cadastro do pet | E3.5 | ✅ celular, tablet e desktop validados · pendência 23 |
| `conta-tutor.html` · `conta-tutor-tablet-desktop.html` | Entrar · criar conta · minha conta | E3.5 | ✅ celular, tablet e desktop validados · endereços e endereço padrão (T-062, quadros 5–9, K3–K6) · recuperação de senha (T-014, quadros 10–15, K7–K11) · tablet de Minha conta, endereços e senha nova (K12–K15) · assunto do e-mail "…na Auzza" (marca feminina) e exclusão de conta antes do oficial (T-042) · pet que faleceu (T-063, quadros 16–21, K16–K19) · pendências 17, 23, 29 e 32 · pendência 34, bairro não reconhecido (ver lote de 25/11) |
| `agenda-do-dia.html` | Agenda do dia (balcão) | E3.5 (T-017) | ✅ v3 validada — "Ligar" em todo cartão; "Pagamento pendente" com "Recebi o Pix" e "Cancelar por falta de pagamento" (só dono, com confirmação); dono × operador; E2 sem esmaecer; escala AAA · cartão pendente com "expira às {hora}" (Pix de 20 min) · pendência 23 |
| `vagas-e-horarios.html` | Vagas (Pet Móvel) · Horários (Pet Shop) · pedido de remarcação · página do tutor | E4 | ✅ 3 tamanhos · van opcional fechada com o arquiteto · pendência 23 |
| `fila-do-dia.html` | Fila do dia: Chegou · No banho · Pronto · concluir · não compareceu · remanejar · atraso | E4 | ✅ validada · pendência 6 resolvida (operador sem nome, filtros no aparelho, sem esmaecer, "Ligar" em todo cartão) · pendência 23 |
| `taxi-dog.html` | Montagem das viagens (dono) e viagem em curso (motorista) | E4 / piloto | ✅ validada · pendência 6 resolvida (motorista escolhe a viagem no aparelho, X13–X15; tutor sem artigo; sem esmaecer) · pendências 18 e 22 · pendência 34, marca "bairro informado pelo cliente" (ver lote de 25/11) |
| `catalogo.html` | Catálogo em lote · tabela completa · o que atendo | antes do piloto aberto (G24) | ✅ validada · pendências 19 e 23 · pendência 35 (a), "Onde atende" do Pet Móvel (G9, G12–G14; ver lote de 26/11) |
| `resultado-do-mes.html` | Resultado do mês (margem por van / resultado da loja) | MVP | ✅ validada · pendência 27 ("Lançar custos", linha "Custos da empresa, sem dividir", R7) |
| `tutor-agendamentos.html` | Meus agendamentos · detalhe · cancelar · remarcar · consulta por atraso · avaliação · contestar não comparecimento · P5 no carrinho de celular · reserva cancelada por falta de pagamento | E4/E5 (cancelar e remarcar mexem em dinheiro) | ✅ validada — estado novo na lista (A) e no detalhe (K), status com ícone e palavra, escala AAA · quem devolve no MVP (T-033) em C, C2, C3, E, E2, G e no detalhe ("Total da reserva"); cabeçalho de tablet/desktop só com a cidade · devolução em até 24 h · C4 cancelar antes do Pix · pendências 23 e 25 |
| `painel-fechar-relatorio-confiabilidade.html` | Fechar o dia com clientes · relatório básico · minha confiabilidade | E4 | ✅ validada · pendências 23 e 31 |
| `painel-equipe.html` | Painel da equipe (interno, desktop): Hoje · Fornecedores · Clientes · Demanda · Mensagens simuladas · Saúde | pré-voo do MVP (T-065) | ✅ desktop P1–P6 (visão geral, "Ainda não disponível", Pix pendentes, fornecedores, clientes, mensagens simuladas) e tablet T1–T5 (tabelas viram fichas); sem celular · pendências 15, 23 e 28 — back-office com ações e custos da plataforma · sem aviso de CNPJ repetido (revisão do arquiteto, §17.11.19 item 8) · pendência 35 (c), "Onde atende" por cidade (P8, P12, P13) |
| `cadastro-fornecedor.html` · `cadastro-fornecedor-tablet-desktop.html` | Cadastro do pet shop (autocadastro + estados) | antes do piloto (T-070) | ✅ pendência 14 · CNPJ já cadastrado recusado no campo (quadro 6b) · pendência 35 (a), "Onde atende" do Pet Móvel (8, 8b, 8c, CT6, CD7; ver lote de 26/11) |
| `erros.html` | Páginas de erro 404 e 500 | antes do piloto (T-077) | ✅ pendência 26 |
| `custos-pet-shop.html` | Custos do pet shop (lançar, editar, parar de repetir) | E4 (T-036) | ✅ pendência 27 |
| `dados-do-pet-shop.html` | Dados do pet shop e logins da equipe | antes do piloto (T-076) | ✅ pendência 29 · CNPJ já cadastrado recusado no campo (quadro 3b) · pendência 35 (c), "Onde atende" por cidade (2, T1) |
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
25. ✅ **Tutor bloqueado** — `busca.html` 18, `busca-tablet-desktop.html` B6, `carrinho.html` 21, `carrinho-tablet-desktop.html` C12, `tutor-agendamentos.html` La.
26. ✅ **Páginas de erro (T-077)** — `docs/arch/telas.md` §17.11.20 · `erros.html` E1–E7.
27. ✅ **Custos do pet shop** — `docs/arch/modelagem-dados.md` §3.9.4–3.9.6 · `custos-pet-shop.html` 1–21, D1–D3, T1–T2, `resultado-do-mes.html` R1–R7.
28. ✅ **Custos da plataforma** — `docs/arch/modelagem-dados.md` §3.9.7 · `painel-equipe.html` P22–P26, T10–T11.
29. ✅ **Dados do pet shop e logins da equipe** — `docs/arch/telas.md` §17.11.19 F · `dados-do-pet-shop.html` 1–16, 3b, D1, T1, `conta-tutor.html` 1, 3, `conta-tutor-tablet-desktop.html` K1.
30. ✅ **Navegação do painel** — `docs/arch/telas.md` §17.11.19 G · `painel-navegacao.html` N1–N10.
31. ✅ **Fechar o dia com a devolução do MVP** — `docs/arch/telas.md` §17.11.17 · `painel-fechar-relatorio-confiabilidade.html` Qa–Qc, Q2a–Q2c.
32. ✅ **Política de privacidade, termos de uso e termos para pet shops** — `docs/arch/telas.md` §17.11.21 · `termos-e-privacidade.html` L1–L6, A1–A8, e o aceite em `conta-tutor*`, `cadastro-fornecedor.html`, `painel-navegacao.html`, `dados-do-pet-shop.html`.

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
