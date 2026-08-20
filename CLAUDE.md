# Pet Hub — Contexto do Projeto

Este arquivo é lido automaticamente pelo Claude Code (e por qualquer subagente) no
início de cada sessão neste projeto. Ele contém o contexto de **negócio e produto**.
Decisões técnicas (stack, arquitetura, banco de dados) ficam em `docs/architecture.md`,
a ser criado separadamente com o subagente arquiteto.

## O que é o Pet Hub

Marketplace de agendamento de banho e tosa para pets — modelo comparável a
iFood/99: a plataforma **conecta** donos de pets a fornecedores de serviço.
A empresa não presta o serviço diretamente e não é dona de nenhum pet shop.

## Quem participa

- **Cliente** — pessoa física, dona de um ou mais pets.
- **Fornecedor** — pet shop cadastrado na plataforma. Pode ser:
  - **Fixo** — tem endereço físico permanente. Representa a grande maioria do
    mercado brasileiro (~95–98%).
  - **Móvel** — opera em van, sem endereço fixo. Precisa declarar região e
    dia/horário em que estará disponível.
  - Ambos coexistem desde o lançamento, mesmo fluxo de autocadastro — não há
    fase de lançamento separada por tipo.
- **Profissional** — pessoa vinculada a um pet shop (ex: "Amanda", banhista/tosadora
  do pet shop X). O agendamento é feito com um profissional específico, não
  genericamente com o estabelecimento.
- **Admin da plataforma** — equipe do Pet Hub.

## Modelo de receita

- **MVP: apenas comissão sobre agendamento pago.**
  - Referência: **10%**, mas o percentual deve ser **configurável** (não
    hardcoded) — ainda não está decidido se upgrades futuros (ex: chat) entram
    nessa comissão ou são cobrados separadamente.
- **Fora do MVP, mas no roadmap:** publicidade de empresas parceiras do ramo pet.

## Insight estratégico de retenção

A maioria dos pet shops brasileiros é informal, sem sistema de gestão próprio.
A visão de produto é que o Pet Hub se torne, na prática, **o sistema de gestão
deles** (agenda, relatórios financeiros, controle) — não só um canal de listagem
de clientes. Isso é um mecanismo de retenção: o pet shop fica na plataforma
porque administra o próprio negócio nela, não só porque recebe clientes por ela.

## Fluxo de agendamento (cliente)

1. Cliente busca fornecedores por região (a própria, ou outra — ex: para viagem).
2. Escolhe o **pet** primeiro (precisa já estar cadastrado).
3. Escolhe o **profissional específico** dentro do pet shop.
4. Monta o serviço em estilo **carrinho**: escolhe entre categorias de serviço
   **padronizadas pela plataforma** (banho, tosa higiênica, tosa da raça,
   hidratação, desembolo, trimming, stripping etc.). Cada pet shop define quais
   dessas categorias padrão oferece — não é texto livre, é seleção de um
   catálogo fixo, o que evita cadastro caótico e permite comparação entre
   fornecedores.
5. Preço final é a soma proporcional dos itens escolhidos.
6. Pode agendar de hoje/amanhã até semanas à frente, conforme a agenda do
   fornecedor.
7. **Pagamento sempre antecipado** (pré-pago no ato do agendamento) — Pix ou
   cartão. Nunca "pague depois".

## Regras de cancelamento e edição de agenda

- **Cliente**: cancela sem multa até **4h antes** do horário marcado. Após
  esse prazo, multa de **10%** (configurável) sobre o valor do procedimento.
- **Fornecedor**: pode editar livremente sua própria agenda (abrir/fechar
  horários livres) a qualquer momento. **Não pode alterar/cancelar um horário
  já reservado por um cliente** — uma vez pago e reservado, o slot fica
  travado para o fornecedor.

## Taxi dog (opcional, incluído no MVP)

Serviço de buscar/levar o pet. O fornecedor escolhe entre duas formas de
precificar: **valor fixo** ou **por distância**.

## Cadastro do pet (obrigatório antes de agendar)

Nome, raça, se é castrado, se é bravo/agressivo, se está acostumado com banho,
idade, e se tem algum problema de saúde.

## Avaliação pós-serviço

- Simples: estrelas + comentário livre. **Sem formato de NPS** (considerado
  burocrático demais para o caso de uso).
- **Duas avaliações separadas**: uma para o **pet shop**, outra para o
  **profissional específico** que atendeu — viável porque o agendamento já é
  feito com um profissional definido.

## Notificações (prioridade alta — resolve dor real de no-show)

Fluxo completo de notificações, espelhado para **ambos os lados** (cliente e
pet shop):

- Confirmação do agendamento
- Lembrete 24h antes
- Lembrete no dia
- Lembrete faltando poucas horas
- Aviso de que o pet saiu / está a caminho (quando aplicável — ex: taxi dog)
- Atualizações de status do serviço em andamento, até a finalização

## Painel do pet shop — escopo mínimo do MVP

- **Agenda** — visão dos agendamentos confirmados, dia a dia.
- **Gestão de disponibilidade** — abrir/fechar horários.
- **Catálogo** — configurar quais categorias padrão de serviço oferece, e
  quais profissionais estão vinculados.
- **Relatório básico** — total de vendas e agendamentos no período.

## Fora do escopo do MVP (fica para depois)

- Venda de produtos dentro da plataforma (modelo tipo iFood vender além de comida).
- Publicidade de empresas parceiras.
- Tratamento do caso "serviço acabou sendo mais complexo do que o agendado"
  (ex: pelo mais embaraçado do que o esperado) — ainda sem solução definida,
  decidido não tratar agora.
- App nativo (iOS/Android) — o MVP é **web responsivo único**, servindo cliente
  e pet shop na mesma base de código. App nativo é considerado fase 2.

## Padrão de qualidade esperado

O sistema deve ser construído com qualidade e robustez de produto real desde
o início — pensando em lançar para clientes reais e/ou eventual rodada de
investimento, não como protótipo descartável. Deve ser desenhado para
aguentar volume real de uso, mesmo que a infraestrutura inicial seja
propositalmente enxuta (decisão de arquitetura a ser tomada separadamente,
balanceando custo de MVP vs. capacidade de crescer sem reescrever a base).

## Time

Thábata, Carlos e Rafael.

## Documento técnico original de referência (não vinculante)

Proposta comercial da Tegra (terceirização) sugeria: apps iOS + Android + web,
arquitetura AWS (ECS, RDS, ElastiCache, CloudFront), prazo de 4 meses,
investimento de ~R$237 mil. Serve como referência histórica do escopo
originalmente cogitado, mas as decisões técnicas atuais (stack, arquitetura,
web vs. nativo) são tomadas separadamente, considerando que o desenvolvimento
agora é feito com Claude Code, não terceirizado.
