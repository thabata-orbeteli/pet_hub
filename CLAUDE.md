# Pet Hub — Contexto do Projeto
 
Este arquivo é lido automaticamente pelo Claude Code (e por qualquer subagente) no início
de cada sessão. Contém o contexto de **negócio e produto**, em nível suficiente para
trabalhar sem abrir mais nada.
 
Decisões técnicas (stack, arquitetura, banco) ficam em `docs/architecture.md`.
 
**Especificações detalhadas:**
 
| Documento | Cobre |
|---|---|
| `docs/architecture.md` | decisões técnicas, modelo de dados, boas práticas, escopo, roadmap, **ordem de construção (E0–E7)**, **dinheiro (`docs/arch/financeiro.md` §14)**, **motor de notificações (`docs/arch/motor-notificacoes.md` §15)**, **segurança/LGPD (`docs/arch/seguranca-lgpd.md` §16)**, **hospedagem (`docs/arch/hospedagem.md` §13)** |
| `docs/catalogo-servicos.md` | serviços, portes, pelagens, condições do pet, modo de cobrança, observações |
| `docs/notificacoes.md` | régua de mensagens, janela de silêncio, grade da agenda, taxi dog, fila do móvel, textos |
| `docs/cancelamentos.md` | cancelamento pelos dois lados, ausência, atraso, retenção, repasse, confiabilidade |
| `docs/multiplos-pets.md` | agendamento de mais de um pet numa mesma reserva |
| `docs/custos.md` | **custo da plataforma** — infra, gateway, WhatsApp, legal e tributário |
| `docs/marca-identidade.md` | nome provisório, tokens visuais, tipografia, regras de interface e os dois registros (tutor × balcão) |
 
> ⚠️ **`custos.md` é o custo da Pet Hub, não o do pet shop.** O custo do fornecedor é uma
> **funcionalidade do produto** — a área de custos do painel (`docs/arch/modelagem-dados.md` §3.9).
 
## Vocabulário do projeto
 
| Termo | Significa |
|---|---|
| **MVP** | o que vai ao ar no piloto |
| **Step 2** | a **próxima versão do produto** inteiro, depois do MVP |
| **Step 3** | a versão **depois** do step 2 — o que depende de funcionalidades do step 2 já em uso |
| **Estágio** | degrau **dentro de uma funcionalidade só** — ex.: medir → alertar → punir |
| **Etapa** | degrau na **ordem de construção** — E0 a E7 (`architecture.md`, topo) |
| **Onda** | o recorte do MVP que vai ao ar em cada piloto — **onda 1** e **onda 2** |
 
**Onda 1** é o piloto fechado, com **Pet Móvel, Pet Shop e taxi dog** *(decidido em
14/11/2026 — antes era só o móvel; o taxi dog veio com as telas da E3.5)*. **Onda 2**
acrescenta **distância em km, ordenação, geolocalização e avaliação na busca**. A
**curadoria de bairro é antes do piloto** (G55). As duas ondas são o **mesmo MVP** — onda não
é step. `docs/arch/telas.md` §17.11.4.

> ✅ **Revisto em 15/11/2026 — ondas não organizam mais o trabalho.** O MVP é um **teste não
> oficial** (Studio Pet Móvel + Pet Shop fixo de colegas + dados fictícios num ambiente de
> demonstração), que só começa com o MVP inteiro pronto; a antiga onda 2 da busca **entra no
> MVP**. O lançamento oficial vem depois da lista *"Antes do oficial"* (`docs/status.md` §11).
> `architecture.md` §6, linhas de 15/11.

> ⚠️ **Marca — nome provisório "Auzza"** *(14/11/2026)*. Onde este arquivo diz **"Pet Hub"**
> como nome de marca, leia o nome de trabalho em `docs/marca-identidade.md`. **"Pet Hub" segue
> como nome interno** — repositório, `pet_hub`, apps, banco, variáveis — e **não é renomeado**.
> Marca é configuração (`BRAND` + tokens no `@theme`), nunca texto fixo em template.
 
> ⚠️ **E3.5 — as telas que a E3 deixou para trás** *(25/09/2026)*. A E3 fechou busca e
> reserva **como serviço**, com `views` explicitamente fora do recorte. Antes da E4 entra
> uma fatia vertical fina: **busca → carrinho → checkout (sem pagar)** e a **agenda do dia
> do fornecedor**. `docs/arch/telas.md` §17.
>
> **E daí em diante cada etapa fecha com as próprias telas** — dívida de interface
> acumulada estoura toda junta no fim, e é a parte do produto que `pytest` não cobre.
 
> ⚠️ "Fase 2" **não é usado** — era ambíguo e foi eliminado.
>
> ⚠️ **"No-show" também não.** O termo do projeto é **não comparecimento**, e o estado no
> sistema é **`NAO_COMPARECEU`** — todos os estados são em português.
 
> ⚠️ **Todo parâmetro de regra de negócio é configurável.** Os valores fechados abaixo são
> o **ponto de partida do MVP**, não constantes.
 
---
 
## Princípio norteador
 
Estamos construindo um MVP — mas um MVP **funcional e operável em produção**, capaz de
rodar em estabelecimentos reais e receber dinheiro real. Não é protótipo descartável.
 
1. **Custo baixo é preferência, não regra.**
2. **Economia que compromete o futuro é rejeitada.**
3. **Trade-off explícito, decisão conversada.**
**O que "preparado para expansão" significa:** não fechar portas — modelo de dados que
acomoda a evolução sem migração destrutiva, camadas separadas, funcionalidade adiada com o
espaço reservado. **Não** significa construir agora o que só será necessário depois.
 
Regra derivada: **adiar a funcionalidade, nunca adiar o espaço no modelo de dados que ela
vai ocupar.**
 
**Registro obrigatório:** toda funcionalidade adiada e todo insight de expansão vai para o
`docs/architecture.md`, com data. Recomendação não vira decisão sem ter sido fechada
explicitamente.
 
> ⚠️ **A prioridade é fazer certo, não fazer rápido.** Coisa mal feita custa mais tempo de
> conserto do que teria custado fazer direito. Prazo é consequência, não meta.
 
> ⚠️ **Corolário de escopo:** o MVP **não tem nenhum fluxo de cobrança avulsa** — dinheiro
> novo pedido ao cliente depois da compra. Toda regra que precisaria disso é resolvida
> **sem dinheiro**. Foi o que aconteceu com a remarcação tardia: virou **limite de
> quantidade** em vez de multa.
 
> ⚠️ **A expectativa nasce certa.** Nunca mostrar um número que vai mudar: faixa de ~10
> min em vez de minuto exato · "Incluso" em vez de "R$ 0,00" · previsão de retorno do taxi
> dog · **preço só quando há pet escolhido**, nunca "a partir de R$ X".
> `architecture.md` §4.18.
 
> ⚠️ **Número que alguém vai agir em cima precisa dizer o que decide.** Um número correto e
> mal rotulado produz a decisão errada — o caso é a margem por van × o resultado rateado.
> `architecture.md` §4.20.
 
> ⚠️ **Modelar a decisão que o operador já toma, não a que o sistema saberia tomar.** Se a
> pessoa já tem a resposta na cabeça, o campo existe para ela **declarar**. E o inverso
> também vale: **não pedir o que ela ainda não pensou** naquele momento.
> `architecture.md` §4.21.
 
> ⚠️ **Capacidade só é derivada quando o sistema enxerga todo o tempo que ela consome.**
> No pet shop fixo dá; na van não, porque o deslocamento entre clientes é invisível ao
> sistema. Lá a capacidade é **declarada** — com teto verificável.
> `architecture.md` §4.22.
 
> ⚠️ **Falha silenciosa é pior que falha barulhenta.** Toda operação que "deu certo" sem
> confirmação de um terceiro precisa de **reconciliação ativa** — webhook que não chega,
> mensagem aceita mas não entregue, repasse que o gateway rejeitou. `architecture.md` §4.23.
 
> ⚠️ **Regra de interface não é testável por `pytest`.** "Incluso" em vez de "R$ 0,00",
> faixa em vez de minuto cravado, nota com a quantidade de avaliações, `[14h só o Thor]` —
> todas passam num domínio perfeito e só aparecem na tela. **Por isso etapa não fecha sem
> tela** (`docs/arch/telas.md` §17).
 
---
 
## O que é o Pet Hub
 
Marketplace de agendamento de banho e tosa para pets — modelo comparável a iFood/99: a
plataforma **conecta** donos de pets a fornecedores. A empresa não presta o serviço e não
é dona de nenhum pet shop.
 
**Piloto: São Bernardo do Campo, Santo André e São Caetano do Sul (SP).**
 
## Visão de longo prazo
 
O objetivo não é ser só "o app de banho e tosa" — é criar uma nova cultura: quando a
pessoa pensar em qualquer serviço para o pet, ela pense no Pet Hub. Banho e tosa é o
**core e ponto de partida**, não o destino final. A arquitetura deve deixar espaço para
outras verticais (veterinário, adestramento, hotel).
 
> **Consequência técnica:** nomear e modelar entidades de forma **neutra ao tipo de
> serviço** — "categorias de serviço", não "tipos de tosa". Custa zero hoje.
 
## Quem participa
 
- **Cliente** — pessoa física, dona de um ou mais pets.
- **Empresa** — **o CNPJ**. É quem assina o contrato, quem recebe o dinheiro e quem tem a
  subconta no gateway. Uma Empresa pode ter **mais de uma unidade**.
- **Fornecedor** — **a unidade de atendimento**: pet shop **fixo** (endereço permanente,
  ~95–98% do mercado) ou **móvel** (van sem endereço fixo — **a van é o pet shop**: o
  serviço acontece dentro dela, um pet por vez).
- **Van** — só existe no fornecedor **móvel**. Um móvel pode ter **várias vans**.
- **Profissional** — pessoa vinculada a um pet shop, com função **`ATENDE`** **ou**
  **`DIRIGE`** (motorista do taxi dog). ⚠️ **A função é exclusiva — quem dá banho não
  dirige e vice-versa**, como é na operação real. **No MVP o profissional não tem login.**
- **Admin da plataforma** — equipe do Pet Hub.
### Empresa, unidade e van — os dois casos reais
 
```
Empresa (CNPJ)
   └── Fornecedor (a unidade: uma loja, ou um pet móvel)
       └── Van (só quando o fornecedor é MÓVEL)
```
 
| Caso | Como fica |
|---|---|
| **Uma pessoa com dois CNPJs** | **duas Empresas** — contas, repasses e extratos separados |
| **Um CNPJ com várias unidades** | **uma Empresa, N unidades** — um repasse, e a divisão é interna |
 
**O consolidado é por CNPJ**, porque dinheiro e imposto são por CNPJ.
 
> ⚠️ **A van do móvel não é o veículo do taxi dog.** O veículo de taxi dog **transporta** o
> pet até a loja; a van do móvel **é** o local do atendimento. Nunca coexistem no mesmo
> fornecedor — quem é móvel não faz taxi dog, a van já vai até o cliente.
> `docs/arch/modelagem-dados.md` §3.9.2.
 
**Recorte:** o **modelo** aceita N unidades desde o MVP. **As telas de multi-unidade**
(seletor de unidade, consolidado entre unidades, catálogo herdado) são **step 2**.
 
---
 
## Modelo de receita
 
> ✅ **O destino é o gateway com subconta do fornecedor. O Pix direto ao pet shop é
> temporário, só do MVP** — não tem custo nem depende de gateway *(18/11/2026; desde 15/11 o MVP
> não tem gateway — `architecture.md` §6)*.

### MVP — temporário

- O tutor paga por **Pix, antecipado, direto para a chave do pet shop**. **Sem gateway; a
  plataforma não toca no dinheiro.**
- **Checkout:** Pix é a única opção ativa; **cartão, Apple Pay e Google Pay aparecem
  desabilitados, com "Em breve"**. Sem QR code nem copia e cola gerados.
- **Quem confirma é o fornecedor**, na agenda do dia: *"Recebi o Pix"* (pede confirmação com o
  valor, sem desfazer) ou *"Cancelar por falta de pagamento"* (desde a criação, ~~sem prazo~~
  **até a reserva expirar** — *revisto em 19/11*; pede conferir o extrato e oferece *"Ligar"*).
  **Só o dono vê valor e botões**; o `OPERADOR` vê *"Pagamento pendente"* e *"Ligar"* *(18/11)*.
- ~~**Sem expiração automática de 20 min.**~~ ✅ **Revisto em 19/11/2026 — o Pix tem 20 min**, o
  mesmo prazo do gateway no step 2. A Reserva criada mostra *"Pague até as {hora}"*; sem *"Recebi
  o Pix"* no prazo, a reserva **expira sozinha** (`EXPIRADO`, origem `SISTEMA`, T-067) e o horário
  fica livre; **não há confirmação depois do prazo**. O tutor vê *"Reserva expirada"*; o dono vê
  *"expira às {hora}"* na agenda. **Cancelar antes de fazer o Pix não custa nada**, mesmo com
  menos de 4h. `docs/arch/modelagem-dados.md` §3.7.3 · `docs/telas.md`, pergunta 12.
- **Sem comissão** — decidir antes do oficial (G64).
- **Retenção e estorno continuam sendo a regra** (`cancelamentos.md`) e aparecem nas telas, mas
  **quem aplica é o fornecedor**, fora da plataforma (*"O {pet shop} devolve R$ X pelo Pix"*). O
  sistema grava status, origem e antecedência. Vale também para G63 e P6. **A devolução é pelo
  Pix, em até 24 horas** *(19/11)*; **crédito no app em vez de devolução é step 2** (G69).
- **Cancelamento por falta de pagamento** *(18/11)*: o tutor vê *"Reserva cancelada: o pet shop
  não recebeu o Pix. Se você já pagou, fale com o {pet shop}"*, com o contato; **não conta na
  confiabilidade de nenhum dos lados**, sem retenção, e o horário volta a ficar livre. Status e
  origem técnicos: plan mode da T-017. `docs/arch/modelagem-dados.md` §3.7.3.
- ⚠️ **Risco, sem decisão:** a confirmação é manual — se o dono esquecer, o tutor que pagou fica
  pendente. Observar no teste com o Studio (G68). *19/11:* com o prazo de 20 min, o esquecimento
  expira a reserva; e o tutor que paga **depois** do prazo depende do pet shop para devolver
  (**G71**, observar junto).

### Modelo final (step 2) — gateway com subconta do fornecedor

- O tutor paga **pelo app** — Pix, cartão, Apple Pay, Google Pay, cartão salvo tokenizado; **o
  gateway recebe**.
- **Pagamento antecipado é obrigatório:** nenhuma reserva é confirmada, e nenhum atendimento
  acontece, sem o pagamento aprovado pelo gateway. A reserva nasce em `AGUARDANDO_PAGAMENTO`, só
  vira `AGENDADO` com a **confirmação automática** (webhook; Pix com QR code e copia e cola) e
  **expira em 20 min** sem pagamento — não existe "pagar depois" nem "pagar na loja".
- O valor fica **retido na subconta do pet shop dentro do gateway** e a plataforma comanda a
  liberação via API (repasse abaixo). Para tutor e pet shop funciona como *"o dinheiro vem para
  a plataforma e ela repassa"*; **juridicamente, nunca passa pela conta da empresa** — é o split
  de marketplaces como iFood e Uber.
- **Comissão separada automaticamente pelo split.** Referência **10%**, configurável, sobre o
  total da reserva **incluindo taxi dog**, nunca sobre valor retido.
- **Escolha do gateway:** as 12 perguntas eliminatórias de `docs/arch/roadmap.md` §9.3 continuam
  valendo; subconta com retenção e liberação sob comando é eliminatório. Candidatos: Asaas,
  Pagar.me, Iugu, Zoop, Stripe Connect.

> ⚠️ **10% de comissão não são 10% de receita.** O líquido pós-imposto de uma reserva de
> R$ 290 no cartão é **~5,2%**; no Pix, **~7,7%**. `docs/custos.md`, Apêndice A.
>
> **Alavanca nº 1 do step 2: empurrar o Pix.** ~R$ 7 por agendamento de R$ 290, sem custo de
> desenvolvimento — é ordem de tela.
 
#### ✅ Quem paga a taxa do gateway — *fechado em 07/09/2026*
 
> **A taxa sai de quem fica com dinheiro da reserva. Se ninguém retém, a plataforma
> absorve.**
 
| Situação | Quem absorve a taxa |
|---|---|
| Atendimento normal | **fornecedor**, em **linha separada** no extrato |
| Cancela/remarca com **mais de 4h** (retenção 0%) | **plataforma** |
| Cancela com menos de 4h · não comparecimento | **fornecedor** (ele reteve) |
| **Cancelamento pelo fornecedor** | **plataforma** |
 
Regra única, sem exceções — e **o fornecedor nunca fica negativo**: no pior caso recebe
zero. `cancelamentos.md` §3.0 · tabela completa de split em `docs/arch/modelagem-dados.md` §3.6.7.
 
> **Efeito colateral bom:** com Pix a R$ 1,99 contra R$ 9,16 no cartão, **o fornecedor
> passa a querer o Pix tanto quanto a plataforma.**
 
#### ⚠️ Dinheiro é livro-caixa, não campo de saldo
 
Todo movimento vira uma linha em **`MovimentoFinanceiro`** — *append-only*: **nunca
`UPDATE`, nunca `DELETE`**. Estorno é lançamento novo, não correção do antigo.
 
**A invariante: a soma dos lançamentos de uma reserva é sempre zero.** É um teste
automatizado de uma linha, e pega quase todo bug financeiro. `docs/arch/financeiro.md` §14.
 
**Repasse ao fornecedor apenas após a conclusão do atendimento.** Até lá o valor fica em
custódia — é isso que torna possíveis o estorno automático, a retenção parcial e o
cancelamento pelo fornecedor.
 
> ⚠️ **A custódia não pode passar pela conta da plataforma.** O que caracteriza
> participação no arranjo de pagamento perante o BACEN é o dinheiro **transitar** pela
> conta da empresa. A solução é split com **subconta do fornecedor dentro do gateway**.
> **Critério eliminatório** na escolha do gateway: `docs/arch/roadmap.md` §9.3.
>
> ⚠️ **E a dispensa por volume acabou** — Resolução BCB 494/2025. `custos.md` §5.3.
 
**Pagamento com captura imediata no ato do agendamento**, Pix e cartão iguais. É o que faz
a escada de retenção funcionar: reter 25% só é mecânico porque a plataforma já tem o
dinheiro. *(Revisto em 15/11/2026 — step 2; no MVP, Pix direto ao fornecedor. Ver
`architecture.md` §6.)*
 
**Ciclo de repasse: semanal, na segunda**, levando os atendimentos cuja **janela de
contestação já fechou** (24h úteis). Espera efetiva de 4 a 10 dias — contra os 30 da
maquininha.
 
**A plataforma não cobra comissão sobre valor retido.** Se ganhasse sobre a falha do
sistema, teria incentivo perverso embutido.
 
**Roadmap de monetização (step 2):** publicidade · **níveis de gestão pagos** ·
**antecipação de recebíveis**.
 
## Insight estratégico de retenção
 
A maioria dos pet shops é informal, sem sistema de gestão. A visão é que o Pet Hub se
torne **o sistema de gestão deles**.
 
> **É a área de custos que testa essa tese** — ver abaixo. Um dono que descobre no Pet Hub
> que a van 2 não se paga às terças não troca de plataforma.
 
---
 
## Busca, região e endereço
 
### Como o cliente encontra um pet shop
 
A busca é por **região**, não por raio, e **não exige conta** *(14/11/2026)*: o visitante
escolhe uma das cidades curadas ou digita o CEP, e a plataforma mostra quem atende ali. Pet e
conta só são exigidos no agendamento. O CEP vai no corpo de um POST, **nunca na URL**, e não é
persistido nem logado (`docs/arch/modelagem-dados.md` §3.8.7).
 
**Ordenação (o cliente escolhe, estilo iFood) — ~~onda 2~~ MVP** *(revisto em 19/11/2026 —
`docs/telas.md`, pergunta 10; `docs/arch/modelagem-dados.md` §3.8.6)*: **Distância · Preço · Nota.**
 
| Critério | Observação |
|---|---|
| **Distância** | padrão. **Os Pet Móveis ficam no topo** (vão até o tutor, sem km), ordenados pela próxima vaga; depois os Pet Shops, pela distância |
| **Preço** *(19/11)* | o **preço total da reserva** — pets, serviços e taxi dog. Sem pet e serviço escolhidos, fica desativada e diz por quê |
| **Nota** | ⚠️ só ordena quem tem **10 avaliações ou mais**; o resto vai para o fim com *"sem avaliações ainda"* |
| ~~**Disponibilidade**~~ | ~~quem tem o horário livre mais cedo~~ → **step 2** *(Thábata, 20/11)*; *"Próxima vaga"* continua no cartão |
 
~~Na onda 1 a lista sai numa ordem provisória e determinística (`nome, id`); o cliente escolher
o critério é onda 2.~~ Visitante só com a cidade: sem km, e "Distância" e "Preço" desativadas
com o motivo — vale "Nota" *(19/11)*.

**O que a tela da busca mostra** *(14/11/2026 · `docs/arch/modelagem-dados.md` §3.8.6)*:

- **Filtro de tipo**, escolha única: **Todos · Pet Shop · Pet Móvel · Oferece taxi dog**. **Só
  aparece quando a região tem 2 ou mais tipos.** "Pet Shop" é **só fornecedor fixo**, inclusive
  os que fazem taxi dog.
- **Os nomes são sempre "Pet Shop" e "Pet Móvel"**, em todas as telas — nunca "loja".
- **"Oferece taxi dog" traz quem oferece**, mesmo sem cobrir o endereço — o cartão diz
  *"busca no seu bairro"* ou avisa *"Taxi dog fora do seu bairro"*. Visitante que deu só a
  cidade não vê essa linha.
- ~~**Sem km no piloto**~~ — o cartão do Pet Shop mostra o **bairro** *e, desde 19/11, a
  distância: "~2 km do seu bairro"* (km inteiro; abaixo de 1 km, *"menos de 1 km"*; do centroide
  do bairro do tutor). Sem *"usar minha localização"* (step 2).
- **O seletor de serviços aparece depois do pet, sem nenhum marcado.** Preço só com pet **e**
  serviços.
- **"Próxima vaga: terça, 14h" fica sem faixa** — é disponibilidade, não o horário prometido.
- **Sem resultado, a tela não afirma o motivo** (nada de *"porte e pelagem"*).
 
**⚠️ O fornecedor móvel não tem distância — ele vai até você.** Ou cobre a sua região e
aparece, ou não aparece. Na lista ele leva o selo **"vai até você"** em vez de km.
 
**⚠️ E cobrir a região não é o mesmo que ter horário lá.** Um móvel que atende São Caetano
mas ainda não abriu vaga aparece na busca com a **próxima data disponível** — *"vai até
você · próxima vaga: terça, 14h"*. Sumir da lista faria o cliente concluir que ele não
atende ali, o que é falso.
 
### ⚠️ Preço na listagem — filtro opcional de pet
 
```
┌───────────────────────────────────────────────┐
│  Para quem?   [ Thor ▾ ]        (opcional)    │
└───────────────────────────────────────────────┘
 
Pet Shop Amigo Fiel      ★ 4,8 · 34 avaliações    1,2 km    Banho do Thor: R$ 90
Banho & Cia              ★ 4,6 · 11 avaliações    2,0 km    Banho do Thor: R$ 75
```
 
**Sem pet escolhido, a lista funciona sem preço. Com pet e serviços escolhidos, o preço
real aparece** *(serviços: corrigido em 14/11/2026)* — e quem já é cliente cai com o último
pet pré-selecionado.
 
Isso é o que o iFood **não** consegue fazer: lá o preço não depende de quem pede. É a
vitrine mais diferenciada do produto.
 
**Nada de "a partir de R$ 45"** — o tutor de um Golden vê 45 e chega em 180.
 
> ⚠️ **A nota nunca aparece sozinha** — sempre com a quantidade de avaliações, para quem lê
> descontar a amostra. `cancelamentos.md` §8.1.
 
### Como a região funciona
 
**A região é dado curado pela plataforma**, com dois níveis (cidade e bairro). O CEP entra
como chave de busca; **não** define área — CEP é rota de entrega, não polígono
(`docs/arch/modelagem-dados.md` §3.8.1).
 
| Fornecedor | O que declara |
|---|---|
| **Fixo** | endereço completo + **bairros** onde faz taxi dog *(onda 1 desde 14/11/2026)* |
| **Móvel** | por cidade, **a cidade inteira** ou **só alguns bairros** — a vaga continua por cidade (`docs/arch/modelagem-dados.md` §3.8.3) |
 
Declarar a cidade = declarar todos os bairros dela. **E o fornecedor não fica preso à
própria cidade** — no ABC as três cidades são vizinhas.
 
> ✅ **No piloto, tudo é por cidade.** O nível `BAIRRO` existe no modelo, mas **não é
> curado na onda 1**: o pet móvel abre vaga por cidade, e o fixo entra pela região do
> endereço, que também é a cidade. Bairro entra na **onda 2**, junto com taxi dog e
> distância.
>
> ✅ **Revisto em 14/11/2026: curar `BAIRRO` antes do piloto (G55)** — o taxi dog entrou na
> onda 1 e o cartão da busca mostra o bairro. A vaga do móvel segue por cidade.
>
> ✅ **Curado em 24/11/2026 (T-009) — e o bairro não tem faixa de CEP.** No ABC o CEP é por
> logradouro, e os bairros se intercalam. **A cidade sai da faixa de CEP; o bairro sai do texto
> do ViaCEP** (consultado pelo servidor~~, nunca o digitado~~), casado com os nomes curados.
> ~~Desconhecido fica na cidade e é contado para curadoria, sem o CEP.~~
> `docs/arch/modelagem-dados.md` §3.8.1.
>
> ✅ **Revisto em 25/11/2026 — sem bairro reconhecido, o tutor escolhe na lista.** O bairro
> continua vindo do texto do ViaCEP, consultado pelo servidor. Quando o ViaCEP devolve um bairro
> **fora da lista**, vem **sem bairro** ou está **fora do ar**, o tutor escolhe na lista dos
> bairros **ativos** da cidade (a cidade sai da nossa faixa de CEP); **com o ViaCEP fora do ar,
> também digita a rua** *(25/11, fim do dia)*. A escolha fica marcada no `Endereco` e no snapshot
> da `Reserva` (~~*"bairro escolhido pelo tutor"*~~ *"bairro informado pelo cliente"*, o que o dono
> vê na montagem do taxi dog — *25/11, fim do dia*). **O tutor nunca digita bairro em texto
> livre.** Só o nome que o ViaCEP devolveu e não casou é contado em `BairroNaoReconhecido` — vazio
> e ViaCEP fora do ar não têm o que curar. `docs/arch/modelagem-dados.md` §3.8.1 · T-062, T-030.
 
**Se o CEP do cliente não cai em nenhuma região curada, a opção não aparece.** A plataforma
não sabe, então não promete.
 
### Endereço
 
**Cadastro completo desde o início** — CEP, rua, número, complemento. Um tutor pode ter
mais de um endereço (casa, trabalho); o taxi dog busca em um deles.
 
**A reserva guarda snapshot do endereço** sempre que alguém vai até o cliente — ou seja,
**quando há taxi dog ou quando o fornecedor é móvel**. Se o cliente editar ou apagar
depois, a viagem de três meses atrás continua verdadeira.
 
> ⚠️ **O endereço é o dado mais sensível do sistema.** A plataforma **nunca guarda a
> coordenada real do cliente** — para distância usa o **centroide da região**.
> `docs/arch/seguranca-lgpd.md` §16.3.
 
---
 
## Fluxo de agendamento (cliente)
 
1. Busca fornecedores por região.
2. Escolhe o **pet**. **Pode incluir mais de um pet na mesma reserva.**
3. Monta o serviço em estilo **carrinho**, entre categorias **padronizadas pela
   plataforma**. Cada pet shop define quais oferece — não é texto livre.
4. Escolhe o **horário**.
5. Preço = soma proporcional dos itens.
6. Pode agendar de hoje até um mês à frente.
7. **Pagamento sempre antecipado** (ver *"Modelo de receita"*).
   - **MVP:** Pix direto ao pet shop, que confirma com *"Recebi o Pix"* ou cancela por falta de
     pagamento; cartão aparece *"Em breve"*; ~~**sem expiração automática**~~ **o Pix tem 20 min
     e a reserva expira sozinha** *(revisto em 19/11)*.
   - **Step 2:** Pix ou cartão pelo gateway, **cobrado no ato**. **O slot fica travado por 20
     minutos** esperando o pagamento; passou disso, é liberado.
> ⚠️ **(Step 2) Slot liberado por tempo é o caso clássico de falha silenciosa.** Se o webhook do
> gateway não chegar, o cliente pagou e o horário expirou. Por isso existe **reconciliação
> ativa**: todo pagamento `PENDENTE` há mais de 20 min é consultado no gateway.
> `docs/arch/financeiro.md` §14.5.
 
### ⚠️ No MVP o cliente escolhe o horário, não quem atende

> ✅ **Confirmado em 14/11/2026**, já com o fixo na onda 1. Escolher o profissional segue no
> step 2 (`docs/arch/modelagem-dados.md` §3.5.6 e `docs/arch/roadmap.md` §8.11).
 
O cliente diz **quando** quer. **O sistema atribui o recurso** — o profissional no pet shop
fixo, a **van** no móvel — e o **fornecedor pode remanejar** no painel. A agenda é dele.
 
**Por quê:** horário é o que o cliente quer resolver. Pedir para escolher a Amanda antes
de saber se ela tem vaga transforma o agendamento em tentativa e erro. E tornar o
profissional um filtro fragmenta a agenda: quatro banhistas viram quatro agendas pequenas
em vez de uma com capacidade 4.
 
> ⚠️ **O cliente nunca vê a van.** Nem no carrinho, nem no comprovante, nem na notificação.
> Ela é recurso interno, exatamente como o banhista.
 
**Preferência já existe por outro caminho:** *"repetir o último atendimento"* traz de volta
o profissional da última vez, quando ele está disponível.
 
**Horários são faixas, não instantes** — o cliente vê e concorda com uma janela de ~10
minutos.
 
**A agenda é aberta em blocos de 30 minutos.** Os minutos que sobram são o colchão que
absorve atraso. **A grade existe para não criar expectativa falsa, não para ser exata.**
 
**⚠️ Duas pessoas podem clicar no mesmo horário.** Quem perde a corrida vê *"esse horário
acabou de ser ocupado"* e a grade recarregada — nunca um erro técnico.
 
**⚠️ Reserva com dois pets é tudo ou nada.** Se às 14h só há vaga para um, a tela oferece
`[14h só o Thor]` `[15h os dois]` `[ver outros horários]` — nunca agenda metade em
silêncio.
 
### Cartão salvo (step 2) — opt-in, e é token, nunca o número

> ✅ **Step 2 desde 15/11/2026**, com o gateway: o MVP não tem cartão. `architecture.md` §6.
 
**O cliente pode salvar o cartão para a próxima compra**, com pergunta explícita no
checkout. O que fica guardado é o **token do gateway**, que não vale nada fora da nossa
conta — **o número do cartão e o CVV nunca entram no banco** (é PCI: ter no banco é
incidente, não bug).
 
Vale a pena porque banho e tosa é naturalmente recorrente, e porque é o **precursor do
agendamento recorrente** e das **cobranças depois do serviço** (ambos step 2).
`docs/arch/financeiro.md` §14.7, `docs/arch/roadmap.md` §8.4 e `docs/arch/seguranca-lgpd.md` §16.3.
 
### Disponibilidade e antecedência
 
**O fornecedor fixo declara o horário de funcionamento** por dia da semana, editável a
qualquer momento. Ele abre e fecha agenda livremente, **desde que não haja nada agendado**.
 
**No fornecedor móvel quem faz esse papel são as vagas por cidade** — ver abaixo.
 
| Antecedência | Valor |
|---|---|
| Mínima, sem taxi dog | **30 min** |
| Mínima, com taxi dog | **30 min + deslocamento médio do fornecedor** |
| Máxima | **1 mês** — sem limite com agendamento recorrente (step 2) |
 
> ⚠️ **(Step 2) A antecedência máxima está amarrada ao gateway.** 1 mês + até 10 dias de repasse =
> até ~40 dias de retenção. Se o gateway liberar antes, a custódia deixa de existir (G17).
 
## Múltiplos pets
 
**`Reserva` agrupa N `Agendamento`, um por pet.** Cada pet tem duração, preço, recurso,
status e avaliação próprios, e pode ser cancelado sem o outro.
 
**Sequencial e paralelo, os dois.** Como o cliente dá o horário, o sistema só precisa
responder *"há dois recursos livres às 14h?"* — uma contagem, não uma busca combinatória.

> ✅ **No Pet Shop, a melhor distribuição é MVP** *(18/11/2026, G66 e G67 b — T-060)*: a grade
> testa as ordens dos pets e as atribuições de profissional, no paralelo e na sequência, e o
> checkout confere o plano escolhido. **O arranjo misto e o "2 de 3" continuam no step 2.**
> `docs/arch/roadmap.md` §8.9.
 
**Capacidade física não é modelada** — o fornecedor abre a agenda e já sabe a própria.
 
- ✅ **Mais de um pet na mesma reserva = mesmo tutor.** Pet de vizinho, de cliente
  compartilhado ou de ONG é reserva separada (P1).
- **Cancelamento e retenção por agendamento** (por pet); **estorno e repasse por reserva**.
- **Notificações por reserva.**
- **Taxi dog cobrado por reserva, não por pet** — é uma ida só.
- ✅ **O taxi dog segue o último pet ativo da reserva** (P6, *14/11/2026*). Cancelou um e sobrou
  outro: o taxi dog continua, sem desconto. Cancelou o último: o taxi dog sai junto, com o mesmo
  desfecho (0% com +4h, 25% com −4h; 50% no não comparecimento); cancelamento pelo fornecedor,
  estorno integral. "Incluso" não tem o que reter. `multiplos-pets.md` §3.5.1.
- **Capacidade do taxi dog conta pets, não clientes.**
- ✅ **Pets da mesma reserva podem ser separados entre viagens de taxi dog** (P3) — o
  sistema **alerta, não bloqueia**. Separar na **ida** custa pouco; separar na **volta**
  significa um pet pronto esperando dentro do pet shop, e é aí que o alerta importa.
- ✅ **Se voltar juntos estoura o teto de tempo fora, vale o que o tutor disse no carrinho**
  (P5, *14/11/2026*) — esperar e trazer juntos (padrão) ou trazer cada um quando ficar
  pronto. A preferência decide qual alerta aparece; nada é bloqueado. `multiplos-pets.md`
  §3.2.2.
---
 
## Conta do tutor *(14/11/2026)*

**A busca não pede conta**; ela é exigida ao cadastrar o pet ou agendar, e **o carrinho
continua guardado** enquanto o tutor entra ou cria a conta.

- **Criar conta:** nome, **celular com WhatsApp**, e-mail e senha — **todos obrigatórios**.
  **Sem endereço** (nasce na primeira reserva que precisa dele) e **sem CPF** (se o gateway
  exigir, entra na E5 — *step 2 desde 15/11/2026*).
- **Celular e e-mail únicos. Uma conta por celular, sem exceção** — o celular é o canal inteiro
  das notificações.
- **Entrar:** *"Celular ou e-mail"* + senha. **Recuperação por e-mail.** Código pelo WhatsApp é
  **step 2**.
- **Minha conta:** dados editáveis, pets, *"Cadastrar pet"*, *"Sair"*. **Exclusão** (anonimiza)
  ~~**na E7**~~ **antes do oficial** *(19/11/2026 — T-042; só exclui conta sem reserva futura
  ativa)*.
- ⚠️ **Política de privacidade e termos de uso:** ~~antes do piloto (G60); até lá, os links
  ficam fora da tela~~ **páginas provisórias antes do piloto, validação jurídica antes do oficial
  (G60)** *(revisto em 22/11/2026)* — três documentos (Termos de uso, Termos para pet shops,
  Política de privacidade), aceite pelo botão, por documento e por versão.
  `docs/arch/telas.md` §17.11.21.

`docs/arch/telas.md` §17.11.8 · textos em `marca-identidade.md` §6.9.

## Cadastro do pet (obrigatório antes de agendar)
 
| Campo | Observação |
|---|---|
| Nome · Raça | raça é tabela fechada, com SRD e "outro" |
| **Espécie** | cão ou gato — determina a régua de portes e é filtro de busca |
| **Peso em kg** | **pede-se o peso, não o porte** — a plataforma classifica |
| **Pelagem** | sugerida pela raça, corrigível pelo tutor |
| **Data de nascimento** | **nunca idade em número** |
| Castrado · Acostumado com banho | |
| **Sexo** | **opcional** — decide o artigo na microcopy *(14/11/2026 · `Pet.sexo`, G54)* |
| **Bravo/agressivo** · **Necessidades especiais** | flags estruturadas → condições do pet |
| Problema de saúde | texto livre — **complementa** a flag, não substitui |
| Observações permanentes | manejo, medo, alergia — aparece em todo atendimento |
 
**Por que peso e não porte:** as pessoas erram ao escolher "médio", mas sabem que o
cachorro tem uns 8 quilos.

**A tela** *(14/11/2026)*: **uma página, três blocos** — Perfil · Tamanho e pelo · Cuidados.
**Obrigatórios:** nome, espécie, raça, peso, pelagem, nascimento, e **bravo** e **necessidades
especiais** com Sim/Não **sem pré-marcação**. **Nascimento por mês e ano**, aceitando
aproximação — grava o dia 1, sem campo novo. O **porte aparece calculado embaixo do peso**, e a
pelagem vem sugerida pela raça (selo *"Pela raça"*; SRD sem sugestão; gato só Curto e Longo).
`docs/arch/telas.md` §17.11.9 · textos em `marca-identidade.md` §6.10.
 
**Preço = serviço × porte × pelagem.** A pelagem informa **preço e duração**, e entra na
chave da célula — por isso vive **no perfil, não no carrinho**.
 
> ⚠️ **Ela quase nunca bloqueia serviço.** *(corrigido em 14/09/2026)* A plataforma só
> bloqueia o que **causa dano**: tosa na **máquina** em `CURTO`, `DUPLO` e `DURO`, e tosa
> na tesoura em `CURTO`. Nada mais. O resto é catálogo do fornecedor mais observação do
> tutor — `catalogo-servicos.md` §5.7.
>
> **O caso que ensinou a regra:** `Spitz + tosa na tesoura + obs: "tosa ursinho"`. Não se
> **raspa** pelo duplo; tosar à tesoura é normal e é dos cortes mais vendidos do Brasil.
 
### O peso é conferido no atendimento
 
1. **O tutor é avisado no cadastro.**
2. **O pet shop registra a medição, não edita o perfil.** A plataforma aplica e avisa o
   tutor. Fica registrado quem mediu.
3. **No MVP não há recobrança** — o preço sai certo da próxima vez, **em qualquer pet
   shop**.
4. **O incentivo do fornecedor está alinhado:** corrigir significa receber mais depois.
⚠️ **Reincidência conta a reversão, não a divergência.**
 
### Condições do pet
 
**Pet bravo**, **idoso** e **com necessidades especiais** levam mais tempo, podem custar
mais, e **nem todo fornecedor aceita atender**. Cada fornecedor declara: não atende ·
atende sem cobrar a mais · atende com acréscimo.
 
> **Escopo MVP:** entram **se atende** e **quantos minutos a mais**. O **acréscimo em
> dinheiro é step 2**. Os minutos são **correção de agenda**, não preço.
 
#### ✅ Quando o pet vira `IDOSO` — *fechado em 07/09/2026 · portes corrigidos em 12/09/2026, validado pela Thábata (vet)*
 
**Cão sênior não tem idade fixa** — a AAHA define como os **últimos 25% da expectativa de
vida estimada**, e ela cai conforme o porte. Como o sistema já sabe o porte pelo peso, a
tradução é uma tabela semente, versionada como as faixas de peso.
 
> ⚠️ **Porte e pelagem são definidos em `docs/catalogo-servicos.md` — esta tabela é
> reflexo, e em caso de divergência o catálogo vence.** São **cinco** portes de cão e
> **três** de gato, intervalo **meio-aberto** (mínimo inclusivo, máximo exclusivo), sem
> exceção na última faixa: 9,99 kg é `PEQUENO`; 10,00 kg é `MEDIO`.
 
| Espécie · porte | Faixa de peso | Vira `IDOSO` |
|---|---|---|
| Cão · **mini** | [0, 5) kg | **10 anos** |
| Cão · **pequeno** | [5, 10) kg | **10 anos** |
| Cão · **médio** | [10, 25) kg | **10 anos** |
| Cão · **grande** | [25, 45) kg | **8 anos** |
| Cão · **gigante** | [45, ∞) kg | **7 anos** |
| Gato · **pequeno** | [0, 4) kg | **10 anos** (AAFP) |
| Gato · **médio** | [4, 7) kg | **10 anos** (AAFP) |
| Gato · **grande** | [7, ∞) kg | **10 anos** (AAFP) |
 
> ⚠️ **Mini, pequeno e médio (de cão) coincidirem em 10 é proposital, não erro de
> digitação** — decidido pela Thábata (médica-veterinária) em 12/09/2026. A idade de idoso
> do gato não varia por porte.
 
**Filhote não é condição de preço** — ele **muda de porte entre um banho e o outro**.
Solução: confirmar o peso antes de cada agendamento enquanto for filhote — e isso é
**tela no fluxo de agendamento, não mensagem** (N7). **Step 2.**
 
---
 
## Cancelamento, ausência e atraso
 
> Mecânica completa em `docs/cancelamentos.md`.
 
**Multa é instrumento do lado do cliente; distribuição é do lado do fornecedor.**
 
**Quem pode ser bloqueado, no MVP, é só o cliente.** Com pouca oferta, suspender um pet
shop pode significar zero cobertura numa região.
 
**Remarcar antes de estornar** — a tela oferece, nesta ordem: outros horários do mesmo
fornecedor · outros pet shops na região · cancelar e receber o estorno. **Sugerir, não
obstruir:** cancelar fica sempre a um toque.
 
### Escada de retenção — cliente
 
| Situação | Retenção | Destino |
|---|---|---|
| Remarca **ou** cancela com mais de 4h | 0% | — |
| **Remarca** com menos de 4h | **0%** — consome 1 das 2 remarcações tardias | — |
| **Cancela** com menos de 4h | **25%** | 100% ao fornecedor |
| **Não compareceu**, sem avisar | **50%** | 100% ao fornecedor |
 
**Remarcação tardia é livre no MVP, mas limitada:** **máximo 2 por reserva** e **horizonte
de 30 dias**. O que impede a arbitragem é o **teto de quantidade**, não dinheiro.
 
> ⚠️ **A multa de 25% na remarcação tardia é step 2.** Ela não pode ser retida da reserva —
> sobraria valor insuficiente para o atendimento remarcado e o fornecedor absorveria a
> própria multa. Exigiria cobrança avulsa, que o MVP não tem.
>
> **Custo de adiar:** no pior caso o fornecedor perde 3 horários sem compensação. **O
> piloto mede** (G18).
 
> ✅ **A retenção não é devolvida se o pet shop encaixar outro cliente no horário** (C6). O
> sistema não teria como saber (o encaixe entra pelo balcão), autodeclaração seria regra
> contra o próprio bolso de quem declara, e — o que decide — **a retenção é sinal de preço,
> não indenização**: se depender do que acontecer depois, vira loteria, e punição
> imprevisível não ensina nada.
 
**Restrição de conta por reincidência:** após **3 ocorrências em 90 dias**, a conta perde a
capacidade de agendar até liberação manual. O contador **zera na liberação**, e **dois
gatilhos** o alimentam: **não comparecimento** e **reversão de peso**.
 
### ⚠️ O prazo de chegada do cliente
 
```
bloco da agenda:   15h00 ──────── 15h30
tolerância:                            +15 min
prazo do cliente:  até 15h45
```
 
**O adiantamento do fornecedor não encurta esse prazo.** É o mesmo princípio de medir o
atraso contra o **horário original**: **a âncora é o que foi combinado, nunca o estado
atual da operação** (`architecture.md` §4.17).
 
**Na prática:** o botão *"não compareceu"* **não existe no painel** antes de `fim do bloco
+ 15 min`.
### ⚠️ O horário combinado nunca é sobrescrito
 
Quando a fila atrasa, o sistema recalcula uma **previsão** e mostra ela ao cliente — mas
**o horário combinado continua guardado**. É contra ele que o atraso de 1h30 é medido.
 
Sem essa separação, cada deslize de 20 minutos reescreveria a âncora e o cliente nunca
cruzaria o limite — o sapo na panela. `docs/arch/modelagem-dados.md` §3.6.9.
 
### Não comparecimento
 
Quem declara é o fornecedor, e ele fica com o dinheiro — vetor de fraude clássico. Exige:
**só depois do prazo** acima, **prazo para declarar** (fim do dia), **registro** com
timestamp e ator, **notificação ao cliente**, e **caminho de contestação**.
 
**Janela de contestação: 24 horas úteis.**
 
> ⚠️ **A mensagem começa pelo total.** Com retenção de 50%, retido e devolvido são o mesmo
> número — sem a referência do total, a mensagem parece erro de cálculo.
> `notificacoes.md` §10.
 
### Cancelamento pelo fornecedor
 
**Ele não quer cancelar um horário — quer fechar o dia.** O painel precisa de **fechar
agenda** em lote. Notificação imediata, oferta de remarcação (**que não consome o limite do
cliente**) e **estorno integral** — no **MVP, devolvido pelo pet shop, pelo Pix**, fora da
plataforma; no **step 2, automático**, com a **taxa do gateway absorvida pela plataforma**.
**Sem multa em dinheiro** para ele. *(Revisto em 15/11/2026 — `architecture.md` §6.)*
 
✅ **Motivo obrigatório, de lista fechada** (C7):
 
```
SAUDE · PROBLEMA_NO_VEICULO · PROBLEMA_NO_ESTABELECIMENTO
FALTA_DE_PROFISSIONAL · OUTRO ← exige texto
```
 
Lista fechada é o que distingue imprevisto legítimo de descaso ao avaliar confiabilidade.
**Se `OUTRO` virar maioria, a lista está errada** — e isso é sinal de piloto, não bug.
 
> ⚠️ Só vale quando **há reserva dentro**. Fechar horário livre é gestão de agenda comum —
> e nunca pode apagar um horário reservado.

### ✅ Pedido de remarcação — quando o dono muda horário ou roteiro *(14/11/2026)*

Mudar o padrão (horário da loja, roteiro da van) **não é fechar o dia**. Se a mudança atinge
clientes agendados, o dono escolhe **"Para sempre"** ou **"Só por um período"** (de/até), vê
quem é atingido e a mensagem exata, e salva com *"Salvar e avisar {n} clientes"*.

O cliente recebe um **pedido de remarcação**: duas sugestões de horário parecido (não
reservadas) + *"Ver outros horários"*, ou cancelar com estorno integral. **Sem resposta, o
horário antigo continua valendo.** **Não conta como cancelamento do fornecedor** — o
agendamento continua de pé. Na agenda, o selo **"Remarcação pedida"**.

✅ **G61 (14/11):** cancelar ou remarcar por esse pedido tem **origem própria** —
`MUDANCA_AGENDA_FORNECEDOR`, nem tutor nem fornecedor: estorno integral, **fora da
confiabilidade do fornecedor**, **separada nos relatórios**; e remarcar **não consome** as 2
remarcações tardias do cliente. `cancelamentos.md` §5.5
· `notificacoes.md` N13 · `docs/arch/telas.md` §17.11.11.
 
### Atraso do fornecedor — direito de recusa
 
Passando de **1h30 do horário original**, o cliente é **consultado, não apenas
informado**. **Recusar não é cancelar** — a origem é o **FORNECEDOR**, e o estorno é
integral.
 
✅ **Meia hora antes disso, o painel avisa o fornecedor** (C8): *"Você está 1h atrasado no
atendimento do Thor. Avise o cliente, ou às 15h40 ele será consultado sobre remarcar."*
Custa quase nada — o canal já existe — e é a escada de consequências em miniatura:
**avisar antes de agir**.
 
**Cascata com duas origens:** o cliente 1 que chega atrasado, e o atendimento que
**estica** por serviço não previsto. Quem desiste é o cliente 4, e quem absorve é o
fornecedor.
 
> ✅ **A taxa por atraso do cliente fica no step 2** (C9), junto com a multa de remarcação e
> o ajuste de valor — os três dependem do mesmo mecanismo de cobrança avulsa.
 
### ⚠️ `ator` não é `origem`
 
**`ator` = quem clicou. `origem` = quem é responsável** — e é a origem que decide o
dinheiro e alimenta as métricas. Na recusa por atraso, `ator = CLIENTE` e
`origem = FORNECEDOR`. Tabela completa em `docs/arch/modelagem-dados.md` §3.7.4.
 
---
 
## Notificações
 
> Régua completa, textos aprovados e templates em `docs/notificacoes.md`.
> **Desenho do motor** (varredura, idempotência, status de entrega) em `docs/arch/motor-notificacoes.md` §15.
 
1. **Toda mensagem ou pede uma decisão, ou entrega informação nova.**
2. **Quem responde ganha silêncio.**
3. **A régua opera por reserva**, não por pet.
| # | Momento | Pede |
|---|---|---|
| M1 | No ato do agendamento | comprovante (com botão de desmarcar) |
| M2 | 24h antes | **confirmação** |
| M3 | Manhã do dia | lembrete — **só se** M2 não respondida ou atendimento após 12h |
| M4 | 4h antes | ramificada: quem confirmou recebe lembrete; quem não respondeu recebe confirmação |
 
**Janela de silêncio: 07:00 às 21:00.** Disparo fora dela desliza para frente, nunca para
trás. **Exceção:** mensagens **operacionais** de atendimento em curso.
 
**Tolerância de espera do motorista e da fila: 15 minutos** *(revista em 14/11/2026; era 10
— N2)*.
 
**A confirmação é termômetro, não portão.** Não responder e aparecer é normal; o problema
é não responder **e** faltar. Painel: `AGUARDANDO` · `CONFIRMADO` · `NÃO RESPONDEU`.
 
> ⚠️ **O motor é varredura periódica, não fila de disparos agendados.** O estado atual é a
> verdade — não existe mensagem para "desagendar" quando o cliente confirma ou cancela.
> `docs/arch/motor-notificacoes.md` §15.1.
>
> ⚠️ **Mensagem não enviada é registro, não silêncio.** M4 empurrada pela janela de silêncio
> para depois do atendimento vira uma linha `SUPRIMIDA` **com motivo** — senão a ausência
> de mensagem parece bug. E **200 da Meta significa "aceitei", não "chegou"**: o alerta
> dispara quando a **taxa** de falha sobe.
 
### ✅ N3 — o fornecedor não recebe WhatsApp, nem fora do expediente
 
Ele está no painel o dia inteiro, e mensagem para os dois lados dobra o custo de
notificação sem resolver nada que o painel não resolva.
 
> **A contrapartida é obrigatória, não opcional:** a **agenda do dia é a primeira tela do
> painel**, e **agendamento novo aparece destacado**. Sem isso, a decisão de não notificar
> vira o fornecedor descobrindo tarde.
>
> ⚠️ **Revista em 14/11/2026:** o destaque passou a ser o selo **"1ª vez"**, que marca só
> **cliente novo neste pet shop** — quem já foi atendido por ele não recebe selo, e o cartão não mostra a hora em que
> o agendamento foi feito. **Risco registrado: agendamento novo de cliente antigo passar
> despercebido (G56).** `docs/arch/telas.md` §17.11.5.
>
> ⚠️ **É por isso que essa tela entra na E3.5** (`docs/arch/telas.md` §17) — ela não é enfeite, é a
> contrapartida de uma decisão já fechada.
 
**Cloud API da Meta direto, sem BSP.** Custo ~R$ 0,15–0,25 por reserva.

> ✅ **Envio real de WhatsApp é step 2** *(19/11/2026)* — é pago por mensagem. **No MVP o motor
> roda de verdade e simula o envio:** cada mensagem fica em `MensagemEnviada` com status de
> simulada, e o Painel da equipe mostra por reserva (T-022, T-065). `architecture.md` §6.
 
> ⚠️ **O WhatsApp é canal de notificação, não de atendimento.** A Meta passa a cobrar
> mensagem de serviço a partir de **01/10/2026**, sem franquia. `custos.md` §3.2.
 
**Textos aprovados e templates completos** — falta criar a conta de WhatsApp Business e
submeter à Meta.
 
---
 
## Taxi dog (MVP, onda 1 — *desde 14/11/2026; antes, onda 2*)
 
Serviço de buscar/levar o pet. **O preço é escolha do fornecedor, em três estados**
*(14/11/2026 — antes era "valor fixo")*: **não oferece** · **oferece com taxa** · **oferece
incluso**. No `taxi_dog` da reserva, **valor 0 significa incluso**, e a tela mostra
**"Incluso"**, nunca "R$ 0,00" (`docs/arch/modelagem-dados.md` §3.5.4, `architecture.md` §4.9, §4.18). **Cobrado por
reserva, não por pet** — é uma ida só.
 
> ⚠️ **Taxi dog é serviço do pet shop FIXO.** O veículo só transporta o pet até a loja; o
> banho acontece lá. Fornecedor móvel não faz taxi dog — a van já vai até o cliente.
 
> ⚠️ **No MVP, ida e volta são um serviço só, com um preço só.** Poder contratar só a ida,
> ou ida e volta separadas, ou buscar num endereço e entregar em outro, é **step 2** —
> `docs/arch/roadmap.md` §8.18.
 
**A unidade é a viagem, não o endereço.** O motorista leva quantos couberem e volta
depois. **Capacidade conta pets**, e **a chamada é por viagem**.
 
**O motorista não é o banhista** — é um profissional com função `DIRIGE`, e a função é
exclusiva. A viagem não consome slot de atendimento. **Nome e placa vão na mensagem de
chamada.**
 
**Dois problemas de campo, e as duas respostas:**
 
**1. O cliente não estar pronto.** Em prédio, descer leva 15 minutos. Por isso a sequência
tem um estado intermediário: `SAIU` → **`A_CAMINHO (~10 min)`** → `CHEGOU`, e é o clique
do meio que dispara *"desça com o Thor"* — **só para os pets daquela viagem**. O motorista
espera **até 15 min** *(revisto em 14/11/2026; era 10)*.

> ✅ **E se ainda assim ninguém aparecer** *(14/11/2026, `notificacoes.md` N12)*: o motorista
> segue a rota e o pet shop é avisado para falar com o tutor; na **entrega**, o motorista segue as
> próximas e **volta depois**. O tutor é notificado em cada passo.
>
> ✅ **Busca não realizada — G63** *(14/11/2026)*. O pet shop só marca *"tutor não desceu"*
> **com prova** — `CHEGOU`, *"desça"* enviada, tentativa de contato registrada, 15 min de espera —
> e com motivo. **A reserva não cai na hora:** o tutor tem **15 min** para responder e escolhe
> remarcar **sem** taxi dog (o taxi dog fica com o pet shop; consome 1 das 2 remarcações
> tardias), remarcar **com** taxi dog (a reserva encerra com o taxi dog retido e os serviços
> estornados, e ele faz uma reserva nova — **sem cobrança avulsa**) ou não comparecer pela regra
> de sempre (50%, fim do bloco + 15 min). Voltar é opção do pet shop; levar à loja não é
> oferecido. Busca não feita **por culpa do pet shop** = cancelamento pelo fornecedor, estorno
> integral. `cancelamentos.md` §4.4.
 
**2. O pet esperando.** 4 banhistas atendem 4 ao mesmo tempo, mas a van traz 6. **O que
dói não é a rota — é o tempo total fora de casa.**
 
> **O sistema calcula, não compõe.** Quem monta a viagem é o **fornecedor**. Depois o
> sistema mostra **a espera por pet** e alerta se estourar o **teto de tempo fora de
> casa** — declarado pelo fornecedor **em minutos absolutos** (N8), porque é assim que ele
> pensa: *"não quero pet fora mais de 4 horas"*. **Alerta, não bloqueia.**
>
> **Otimizador de rota é step 2** — um otimizador mal calibrado promete horários que não
> cumpre.
 
**O tutor vê a previsão de retorno:** *"Busca entre 13h30 e 13h40 · Previsão de retorno:
por volta das 16h30"*.

### ✅ Volta de 2+ pets — o tutor decide se estourar o teto (P5) — *fechado em 14/11/2026*

**Por padrão, pets da mesma reserva voltam juntos.** Em reserva com **2+ pets e taxi dog**, o
carrinho pergunta, **só para a volta**:

```
Se um pet ficar pronto muito antes do outro:
( • ) Esperar e trazer juntos              ← padrão
(   ) Trazer cada um quando ficar pronto
```

**A resposta só conta se voltar juntos fizer algum pet passar do teto de tempo fora (N8):**

| Situação | Resultado |
|---|---|
| Juntos **não** estoura o teto | voltam juntos; a preferência não entra em jogo. Separar gera o alerta P3 normal |
| Juntos estoura · tutor escolheu **"juntos"** | voltam juntos, com **alerta de teto** ao fornecedor |
| Juntos estoura · tutor escolheu **"separado"** | o fornecedor pode separar **sem o alerta P3** |

**Nada é bloqueado** (`architecture.md` §4.19). A preferência é da **`Reserva`**, aparece na
montagem das viagens e entra na condição dos dois alertas. `multiplos-pets.md` §3.2.2.
 
**Área de atendimento do taxi dog ≠ área de busca.** O cliente procura pet shop onde
quiser; o taxi dog o fornecedor faz até certos bairros. Fora deles o carrinho **mostra o
estado correspondente** — *"Taxi dog fora do seu bairro"* *(revisto em 14/11/2026; antes, a
opção sumia do carrinho)* — e o pet shop continua aparecendo na busca.
 
**Deslocamento:** um tempo médio por fornecedor no MVP. **É esse número que entra na
antecedência mínima** quando há taxi dog.
 
---
 
## Fornecedor móvel — vagas, cidades e a fila
 
**A van é o pet shop.** Ela vai até o endereço do cliente e o serviço acontece dentro
dela, **um pet por vez**. Um fornecedor móvel pode ter **várias vans**.
 
### ⚠️ Ele declara vaga, não van
 
O dono **já sabe** onde ficar em cada dia da semana e quantos atendimentos consegue dar em
cada lugar. É conhecimento de anos, e é ele quem otimiza a rota. O papel do sistema é
**publicar essa decisão**, não tentar refazê-la.
 
**A declaração é `cidade + horário + quantas vagas`:**
 
```
ROTEIRO DA SEMANA
 
SEGUNDA
  São Bernardo      15h        3 horários
  Santo André        9h        1 horário
  São Caetano        9h        1 horário
```
 
Ele **não precisa escolher "van 1"**. Como a van atende um pet por vez, o sistema deduz o
resto: **3 vagas às 15h em São Bernardo = 3 vans lá às 15h.** Ele concentra ou espalha como
quiser, linha por linha.

> ✅ **Revisto em 14/11/2026 (E4) — mas pode, se quiser.** Ao declarar a vaga, o dono pode
> escolher vans — **"Qual van vai? · opcional"**, até o número de vagas. Sem escolha =
> **"Qualquer van"**, e o sistema distribui como antes. É **preferência de rota, não contrato
> com o tutor**: se a van escolhida estiver ocupada na hora da reserva, o pet vai para outra
> livre (o tutor não é recusado) e o painel mostra *"Previsto: Van X · Foi: Van Y"*.
>
> A escolha **trava**: a mesma van não pode estar em dois lugares sobrepostos — *"A Van 2 já
> está em Santo André das 17h às 18h30. Escolha outra van ou deixe 'Qualquer van'."* **O tutor
> continua nunca vendo a van.** `docs/arch/modelagem-dados.md` §3.5.5.2 e §3.5.5.10; medição no G59.
 
**É idêntico ao pet shop fixo**, que abre "4 horários às 15h" sem dizer que são a Amanda, o
João, a Maria e o Pedro. Van no lugar de banhista, mesmo mecanismo.
 
**As vagas são a agenda do móvel.** Não existe "horário de funcionamento" separado: se não
há vaga aberta num dia, não há agenda nesse dia. *"Não trabalho domingo"* é simplesmente a
ausência de vaga.
 
**O roteiro é declarado em padrão semanal**, e o sistema gera as semanas à frente. Editar
uma semana específica não mexe nas outras.
 
### ⚠️ A vaga é declarada, não calculada
 
No pet shop fixo o sistema consegue derivar quantos cabem: soma a duração dos serviços. **Na
van não dá** — entre um cliente e o outro tem deslocamento, e o sistema não sabe que da
Vila Assunção até o Rudge Ramos são 20 minutos. Derivar prometeria 6 vagas onde cabem 3, e
quem corre atrás é o fornecedor.
 
**Ele sabe. Então ele declara.** `architecture.md` §4.22.
 
### ⚠️ O teto: vagas simultâneas nunca passam do número de vans
 
Se ele tem 3 vans e abre 3 vagas em São Bernardo às 15h **mais** 1 em Santo André às 15h,
são 4 vans às 15h. Ele não tem.
 
**O sistema bloqueia na hora da declaração:** *"Você tem 3 vans, e está abrindo 4 horários
às 15h."* Não é alerta — quem pagaria o erro é o **cliente que agendou e fica sem van**, e
num marketplace prometer e não cumprir é o defeito mais caro que existe.
 
Por isso ele **cadastra as vans** — mas isso é só dizer *"eu tenho três"* e dar um apelido.
**Não o obriga a escolher qual vai onde** — escolher é opcional (acima). Sem van cadastrada, a
tela pede *"Cadastre suas vans primeiro"*.
 
### A van entra depois, e só internamente
 
O sistema atribui a van ao agendamento, e o dono troca no painel do dia se quiser. Isso é
o que sustenta **o relatório de custo por van** — sem ele, "quanto sobra na van 2" não
existe.
 
**No piloto a vaga é por cidade.** Se um dia ele quiser apertar a rota, abre por bairro —
o modelo já suporta, só falta curar os bairros.
 
### A fila
 
Os pets de uma mesma van são atendidos **em sequência**. O gatilho da chamada do próximo
**não tem relação com localização** — é a **conclusão do atendimento anterior**. Funciona
100% no MVP sem GPS.
 
**Endereço do cliente é obrigatório em toda reserva de móvel** — a van precisa saber para
onde ir, sempre. E o endereço tem que cair na cidade da vaga.
 
**Quando a fila atrasa, quem percebe é o relógio do sistema**, não o clique do fornecedor.
Mecanismo que depende de disciplina falha exatamente no pet shop atolado.
 
### ✅ N5 — quando o deslize da fila é avisado
 
**A partir de 20 minutos**, e depois **a cada +30**. Abaixo de 20 min o aviso incomoda mais
do que informa — está dentro do colchão da grade de 30. A partir daí o cliente ganha tempo
de se reorganizar, e a consulta formal ("consegue aguardar?") continua sendo só em
**1h30**. `notificacoes.md` §6.3.
 
---
 
## Avaliação pós-serviço
 
Estrelas + comentário livre, **sem NPS**. **Duas avaliações separadas** (pet shop e
profissional), uma **por pet atendido**.
 
> **Escopo MVP:** apenas a avaliação do **pet shop**. Coerente com o fluxo: quem não escolheu
> o profissional não tem por que avaliá-lo — e, no piloto fechado, com poucos fornecedores e
> poucas avaliações, a nota ainda não compara nada.
>
> ✅ **Revisto em 14/11/2026: coletada desde a onda 1** (*"Avaliar"* em Meus agendamentos, uma
> por pet); **a nota na busca e a ordenação por ela seguem na onda 2**. Antes, a coleta também
> era onda 2. `docs/arch/telas.md` §17.11.7.
 
✅ **Amostra mínima: 10 avaliações** (C10). Abaixo disso o pet shop aparece como *"sem
avaliações ainda"* e não entra na ordenação por avaliação. **E a nota nunca aparece
sozinha** — sempre `★ 4,8 · 12 avaliações`.
 
**Coletar agora, exibir depois.**
 
## Painel do pet shop — escopo mínimo do MVP
 
- **Agenda do dia como primeira tela**, com **agendamento novo destacado** — é a
  contrapartida de o fornecedor não receber WhatsApp (N3). **Entra na E3.5.**
  *(14/11/2026)* **Na E3.5 o painel tem só a agenda, ~~em modo leitura~~** *(corrigido em
  25/11/2026: desde 18/11 o dono tem **"Recebi o Pix"** e **"Cancelar por falta de pagamento"**;
  o resto da agenda é leitura)*, atualizando a cada
  60 s, com o aviso **"Sem conexão desde {hora}…"**. O destaque é o selo **"1ª vez"** (só
  cliente novo neste pet shop; G56).
  Layouts: tablet de 1024 px por van · celular de 390 px · Pet Shop por profissional.
  *(14/11, v2)* Três tamanhos, filtro **"Todas · Van 1 · …"** (ou por profissional), escolha
  guardada no aparelho; selo novo **"Remarcação pedida"**. `docs/arch/telas.md` §17.11.12.
- **Agenda** — blocos de 30 min, com o **status de confirmação do cliente** visível:
  **Confirmado** · **Não confirmado** · **Sem resposta** *(14/11/2026)*; e ainda **Pagamento
  pendente** · **Livre** · **↳ continua**. Ícone + palavra, uma ou duas palavras, sem exceção.
- **Gestão de disponibilidade** — no fixo, horário por dia + abrir/fechar horários +
  **fechar agenda** em lote; no móvel, **o roteiro semanal de vagas por cidade**, com a van
  **opcional** por vaga *(14/11)*. Telas **"Horários"** (Pet Shop) e **"Vagas"** (Pet Móvel),
  cada uma com o padrão e as **Próximas semanas**; mudança que atinge cliente vira **pedido de
  remarcação**. `docs/arch/telas.md` §17.11.10–11.
- **Remanejar o recurso** de um agendamento — o profissional (fixo) ou a van (móvel).
- **Catálogo** — serviços, preço e duração por porte e pelagem, profissionais vinculados.
- **Declaração de aptidão** — **portes** e **espécies** atendidos, **condições do pet**
  aceitas com os minutos a mais, e **regiões atendidas**.
- **Montagem de viagens de taxi dog**, com a espera por pet calculada e o alerta de teto —
  e a preferência de volta do tutor (P5) visível na reserva.
- **Fila do dia** — a sequência de cada van, com o horário previsto. *(14/11)* Botão grande
  com o próximo passo (Chegou → Começar banho → Pronto), *"Previsto {hora} · combinado {hora}"*
  quando desliza. `docs/arch/telas.md` §17.11.12.
- **Relatório básico** — vendas e agendamentos, do estabelecimento e por profissional.
  *(14/11)* Vendas **antes da comissão e da taxa**; por profissional (Pet Shop) ou **por van**
  (Pet Móvel); clientes novos; mais vendidos. `docs/arch/telas.md` §17.11.17.
- **Extrato financeiro** — comissão e taxa de pagamento **em linhas separadas**. *(Step 2: no
  MVP não há comissão nem taxa — o Pix vai direto ao pet shop.)*
- **Área de custos e resultado** — ver abaixo.
- **Declarar não comparecimento** — botão só disponível **após o prazo do cliente**.
- **Alerta de atraso próprio** — a 1h, antes de a plataforma consultar o cliente (C8).
- **Métrica própria de confiabilidade** — cancelamentos e atrasos no período.
- **Tela de conclusão** — **peso aferido** e **registro técnico**, ambos opcionais.
> ⚠️ **O perfil `OPERADOR` não vê dinheiro** — extrato, comissão, custos e o valor da
> reserva. Ele vê o serviço, o pet e o horário. Como o pagamento é sempre antecipado, ele
> não precisa do valor para operar. `docs/arch/seguranca-lgpd.md` §16.2.
 
### Área de custos e resultado do fornecedor
 
O pet shop lança os **custos dele** e vê **quanto sobra**. É o pedaço do produto que testa
a tese de retenção — e o candidato mais forte a nível de gestão pago (step 2).
 
**Três jeitos de lançar, e o dono escolhe:**
 
| Ele quer lançar | Exemplo |
|---|---|
| **custo direto de uma van ou unidade** | o funcionário da van 2 ganha mais, e ela trabalha sábado |
| **custo da empresa dividido entre as vans** | seguro da frota, software |
| **custo da empresa como um todo, sem dividir** | contador, pró-labore |
 
A divisão dos custos gerais é escolha dele: **não ratear** · **dividir igual** ·
**proporcional ao faturamento**.
 
> **A diferença de custo entre vans é a razão de a área existir.** Se todas custassem o
> mesmo, dividir o total por três resolveria. Elas não custam.
 
> ⚠️ **Note a assimetria, e ela é proposital:** ao abrir a vaga, escolher a van é
> **opcional** *(revisto em 14/11/2026 — antes, ele nunca escolhia)*; ao lançar o custo direto,
> ele **sempre** diz de qual van é. São perguntas diferentes — na agenda ele pensa *"quantos
> atendimentos consigo dar ali"*, e às vezes também *"qual van já vai estar lá"*; no custo ele
> pensa *"de quem é essa despesa"*. E o custo por van lê **a van que atendeu**, não a escolhida
> na vaga (`docs/arch/modelagem-dados.md` §3.5.5.4).
 
**Custo recorrente é obrigatório, não refinamento.** Salário, aluguel, seguro e parcela do
veículo são os maiores custos e os mais chatos de digitar. Declara uma vez, repete todo
mês, ajusta quando muda.
 
**⚠️ E a tela mostra dois números por van, porque eles decidem coisas diferentes:**
 
```
POR VAN                      Van 1        Van 2        Van 3
receita                    R$ 8.400     R$ 6.100     R$ 9.200
− custos diretos           R$ 3.900     R$ 5.800     R$ 4.100
──────────────────────────────────────────────────────────────
  margem da van            R$ 4.500     R$   300     R$ 5.100   ← decide se a van se paga
− rateio dos gerais        R$   800     R$   800     R$   800
──────────────────────────────────────────────────────────────
  resultado com rateio     R$ 3.700     −R$  500     R$ 4.300   ← fecha com o total
 
LUCRO DO MÊS                                        R$ 7.500
```
 
> ⚠️⚠️ **Nunca fechar uma van olhando o número rateado.** Se a van 2 só dá prejuízo depois
> de absorver a parte dela do contador, fechar a van 2 **não faz o contador sumir** — ele
> se redistribui, e a van 3 passa a parecer ruim. **A margem decide; o resultado rateado
> só fecha o total.** `docs/arch/modelagem-dados.md` §3.9.5 e `architecture.md` §4.20.
 
**Recorte:** ~~no MVP o lançamento pode ser feito **pelo Django Admin** (concierge)~~ **no MVP o
dono lança os próprios custos numa tela própria, nos três tamanhos** *(revisto em 22/11/2026 —
antes, Admin no MVP e tela própria na onda 2)*, e a **tela de resultado é dele** — olhar o
número no lugar dele não testa nada. Categoria opcional, com semente ~~a validar no Studio~~ observada no autocadastro do teste (G25, *26/11*);
*"Da empresa"* pode **não ser dividido** (linha *"Custos sem divisão"*) ou **dividido entre as
vans escolhidas**; custo mensal em **trechos de valor**. `docs/arch/modelagem-dados.md` §3.9.4.
Categorias configuráveis e consolidado entre unidades ficam para depois; comparativo entre
meses, tendência e ponto de equilíbrio são **step 2 pago**.
 
---
 
## Infraestrutura — o essencial
 
> Decisão completa em `docs/arch/hospedagem.md` §13; custos em `custos.md`.
 
| | Escolha |
|---|---|
| **Aplicação** | Render — Web Service **+ Background Worker separado** |
| **Banco** | Neon PostgreSQL |
| **Arquivos** | Cloudflare R2 |
| **Erros** | Sentry · **E-mail** Resend |
 
> ⚠️ **O motor de tempo precisa de um segundo processo.** A varredura de notificações, a
> reconciliação e a expiração de slot rodam num **worker próprio** (`django-q2`, broker no
> próprio Postgres — sem Celery, sem Redis). Rodar os dois no mesmo container mistura log e
> esconde qual processo morreu. **Background Worker do Render não tem plano gratuito**:
> ~R$ 36/mês a mais.
>
> ✅ **Ele sobe na E5**, com a primeira tarefa agendada de verdade — até lá roda na máquina
> local *(decisão de 10/09; `custos.md` §0.4 corrigido em 25/09)*. **Revisto em 15/11/2026:**
> a E5 foi para o step 2; o worker sobe **com o motor de notificações** — G35, T-021.
> **Revisto em 19/11/2026:** o motor **simula o envio** no MVP; o envio real de WhatsApp é
> **step 2** (pago por mensagem), não mais "quando a Meta aprovar os templates".
> `architecture.md` §6.
 
> ⚠️ **Render não tem região no Brasil.** App e banco ficam **juntos em Ohio** —
> ~120 ms de latência para o Brasil, aceito conscientemente. Separar (app fora, banco em
> São Paulo) seria pior: **cada consulta** cruzaria o equador. **G29 mede isso no celular
> de um cliente real durante o piloto.**
 
~~**O desenvolvimento é quase todo de graça:** ~R$ 103/mês (o Claude que você já paga) até a
**E3.5**; **~R$ 142 na E4** (Render Starter + domínio); **~R$ 569 só na E5**, quando entra
dinheiro de verdade — e aí já há receita do outro lado.~~ `custos.md` §0.4.

> ✅ **Revisto em 25/11/2026 — nada é pago antes do teste.** Além do Claude que já existe, o
> desenvolvimento roda todo em plano gratuito; **o worker roda só local** (T-021), sem Background
> Worker no Render. **O que liga no início do teste** — worker (máquina local apontada à
> demonstração × Render pago, G83), Render que não dorme, e-mail a terceiros (G82) — **se decide
> na T-043**, na hora.
 
---
 
## Fora do escopo do MVP (step 2)
 
- Venda de produtos · Publicidade · Níveis de gestão pagos.
- **O modelo final de pagamento** *(15/11; destino reafirmado em 18/11)* — **gateway** com
  **subconta do fornecedor** e split da comissão; **cartão e carteiras** (Apple Pay, Google
  Pay); **cartão salvo**; **confirmação automática do Pix** por webhook; **expiração de 20 min**;
  estorno automático; repasse semanal; **`MovimentoFinanceiro`** e **reconciliação**. Ver
  *"Modelo de receita"*.
- **Qualquer cobrança avulsa** — dinheiro novo pedido ao cliente depois da compra. *Direção de
  18/11 (ajuste aprovado pelo tutor antes do serviço, cartão salvo, "saldo pendente" que
  bloqueia agendamento novo): `docs/arch/roadmap.md` §8.4.*
- **Multa de remarcação tardia**, **taxa por atraso do cliente** e **ajuste de valor
  durante o atendimento** — os três dependem do mesmo mecanismo, e entram juntos.
- **Telas de gestão multi-unidade** — seletor de unidade, consolidado entre unidades,
  catálogo herdado, profissional que circula entre unidades. *(O modelo já suporta.)*
- **Comparativo de custos entre meses, tendência e ponto de equilíbrio por van.**
- **Resultado por funcionário** no Pet Shop — no piloto ele vê a loja inteira *(14/11)*.
- ~~**Escolher a van nominalmente ao abrir a vaga**~~ — *entrou no MVP (E4) em 14/11/2026,
  opcional* (ver "Fornecedor móvel").
- **Sugestão automática de van** pelo que já está declarado — sugere, nunca decide; **por GPS,
  só com app nativo** *(14/11)*.
- **Ajudar o dono a concentrar a rota** — *"12 pessoas procuraram a Vila Assunção e você
  não tem vaga lá"*, *"suas terças em Santo André ficam 60% vazias"*. Sugere, nunca decide.
- **Código de acesso pelo WhatsApp** — no MVP a conta entra com senha e recupera por e-mail
  *(14/11)*.
- **Ida e volta do taxi dog como serviços separados** — só a ida, só a volta, ou endereços
  diferentes para buscar e entregar.
- ~~**Ordenar a busca por preço**~~ — *entrou no MVP em 19/11/2026: o preço é o total da
  reserva (T-039).*
- **Ordenar a busca por disponibilidade** *(20/11/2026)* — *"Próxima vaga"* continua no cartão.
- **Crédito no app em vez de devolução** *(19/11/2026)* — no MVP a devolução é pelo Pix, feita
  pelo pet shop; formato e exigências legais no G69.
- **Busca por raio real** — no MVP a distância sai do centroide da região.
- **Escolha do profissional pelo cliente** e **agenda por profissional**.
- **Login individual do profissional.**
- **Chat in-app durante o atendimento** *(14/11)* — estilo iFood ↔ entregador: o tutor conversa
  pelo app com o motorista do taxi dog, com o pet shop e com a equipe da van. **Entra junto com o
  login do profissional**, de que depende. Só existe com a reserva em andamento e fecha depois;
  **telefones não são expostos** (evita desintermediação); o histórico é evidência em contestação
  e precisa de prazo de retenção/anonimização (LGPD). **No MVP:** botão "Ligar" + mensagens de
  passo pelo WhatsApp.
- **Avaliação do profissional.**
- **Pré-autorização de cartão.**
- **Acréscimo em dinheiro por condição do pet.**
- **Agendamento recorrente** — o bloqueio é a cobrança automática, não a agenda. *(O cartão
  tokenizado, também step 2, é o precursor.)*
- **Reconfirmação de peso de filhote** — e é **tela, não mensagem**.
- **Catálogo de estilos de tosa com foto** — *ursinho, boo, leão*. No MVP o estilo vai na
  observação do atendimento (`catalogo-servicos.md` §8.1).
- **Otimizador de rota e composição automática de viagem de taxi dog.**
- **Busca automática do melhor arranjo** para múltiplos pets — o **arranjo misto** e o **"2 de
  3"**. *No Pet Shop, a melhor distribuição de ordem e profissional entrou no MVP em 18/11/2026
  (T-060).*
- **Envio real de WhatsApp** *(19/11/2026)* — pago por mensagem; no MVP o motor simula
  (`MensagemEnviada` com status de simulada).
- **Transferência de reserva para outro fornecedor.**
- **Punição automática do fornecedor.**
- **Verificação automática do CNPJ** *(22/11/2026)* — existe e está ativo na Receita, razão
  social preenchida sozinha; no MVP só os dígitos verificadores (G72). `docs/arch/roadmap.md` §8.23.
- **Chave Pix substituída pela subconta do gateway** *(22/11/2026)* — cadastrada no fluxo do
  próprio gateway; a plataforma não guarda conta bancária. `docs/arch/roadmap.md` §8.24.
- **Pausa com cancelamento pela plataforma** *(22/11/2026)* — no MVP, pausar só tira da busca e
  impede reservas novas. `docs/arch/roadmap.md` §8.25.
- **Gatilho de chamada por aproximação (GPS).**
- App nativo (iOS/Android) · Outras verticais de serviço pet.
> ⚠️ **Roteirização automática da van móvel não está adiada — está descartada por
> desenho.** O dono já sabe a rota dele (`architecture.md` §4.21).

## Step 3

- **Migração da carteira do pet shop** *(15/11/2026)* — o dono pré-cadastra os clientes que
  já tem (tutor + pets), programa os banhos fixos e depois passa o acesso ao cliente.
  Objetivo: reduzir o choque da migração (a oferta é o gargalo). **Depende do agendamento
  recorrente** (step 2). Pré-requisitos em aberto: **consentimento LGPD** (cadastro nasce
  pendente; cliente ativa e aceita; sem ativação no prazo, dados apagados) · **pagamento**
  (banhos ficam *"aguardando o cliente"* até ele pagar) · **comissão sobre cliente trazido
  pelo fornecedor** (menor, carência ou igual). `docs/arch/roadmap.md` §8.22 e `docs/arch/seguranca-lgpd.md` §16.7.
 
## Pendências em aberto
 
> **A arquitetura está redonda:** não há nenhuma pendência que uma **decisão** pudesse
> fechar. O que resta é **resposta de terceiro** ou **dado de piloto** — e isso ficar
> aberto é o desenho funcionando, não atraso.
 
### Aguardando resposta de terceiro
 
| Pendência | Onde |
|---|---|
| ⚠️ **As 12 perguntas eliminatórias ao gateway** — subconta, split, custódia, webhook, estorno parcial | `docs/arch/roadmap.md` §9.3 · **bloqueia o ponto 5 e a E5** — *revisto em 15/11/2026: escolha do gateway é step 2* |
| ⚠️ **Base de cálculo do imposto: a comissão ou o valor total da reserva?** | `custos.md` G13 — **antes de faturar** · *15/11: antes do oficial* |
| ⚠️ **Efeito da receita de comissão no Fator R da consultoria** | `custos.md` §5.2.1 — **mandar junto com a G13** |
| **Um mesmo CNPJ pode ter mais de uma subconta no gateway?** | `architecture.md` G26 |
| **Limite inicial de subcontas do gateway** | `custos.md` G14 |
| **Conta de WhatsApp Business criada e templates submetidos à Meta** | `notificacoes.md` §10 |
| ⚠️ **Rate card oficial da Meta** — o preço muda em **01/10/2026** | `custos.md` G15 — **agora** |
| **Busca de anterioridade gratuita no INPI** — uma hora, agora | `custos.md` §5.4 |
| **Depositar a marca no INPI** — leva 18 a 34 meses | `custos.md` G16 |
 
### Aguardando dado do piloto
 
| Pendência | Onde |
|---|---|
| **A vaga declarada bate com a realidade?** — a janela estoura, ou sobra tempo? | `architecture.md` G27 |
| **A van atribuída pelo sistema é a que foi de fato?** — se divergir, o custo por van mente | `architecture.md` G28 |
| **Quantas vagas com van escolhida foram atendidas por outra van, e por quê?** *(14/11)* | `architecture.md` G59 — junto do G28 |
| **Latência real de Ohio no celular de um cliente** | `architecture.md` G29 |
| **Frequência de remarcação tardia** — decide se a multa sobe na fila | `cancelamentos.md` C12 · `architecture.md` G18 |
| Remarcação tardia repetida alimenta o contador de restrição de conta? | `cancelamentos.md` C13 |
| **O que faz o preço mudar** — observado no catálogo que o dono do Studio lança no autocadastro, sem conversa prévia *(26/11; antes, validar em campo antes do catálogo)* | `architecture.md` G5 |
| **Nome de "trimming/stripping" é o que o cliente reconhece, ou o mercado vende como *deslanche*?** — observado junto do G5 *(26/11; antes, aguardando terceiro)* | `catalogo-servicos.md` K7 |
| **As categorias de custo** — observadas nos custos que o dono do Studio lança no autocadastro *(26/11; antes, validar com ele antes do piloto)* | `architecture.md` G25 |
| **Faixas de peso→porte e de idade→`IDOSO`** — semente definida, aferida no uso | `architecture.md` G8 · `docs/arch/modelagem-dados.md` §3.3.2 |
 
> ⚠️ **Três dessas não são "depois do piloto" — são campo a construir antes dele.** G27 e
> G28 só fecham se o sistema **registrar** o horário real de início/fim e permitir ao dono
> **corrigir a van** no painel do dia; G29 só fecha se alguém medir. Sem o campo, o dado
> não existe e a pendência não fecha nunca.
 
### Antes das telas e do piloto *(14/11/2026 — telas da E3.5)*

| Pendência | Gatilho | Onde |
|---|---|---|
| **G53 — serviço bloqueado ou indisponível com o motivo, sem esmaecer** *(22/11/2026; antes "em cinza")*: falta a leitura que devolve o bloqueado em vez de omitir | **E3.5**, antes da tela do carrinho | `architecture.md` §7 |
| **G54 — `Pet.sexo` na tela e no texto** (cadastro, artigo nos templates, Meta) | antes da tela de cadastro do pet e antes de submeter os templates à Meta | `architecture.md` §7 |
| ✅ ~~**G55 — curar `Regiao` tipo `BAIRRO`**~~ — **feito em 24/11/2026** (T-009): bairros do ABC curados pelo nome, bairro do endereço pelo texto do ViaCEP | ~~**antes do piloto**~~ | `architecture.md` §7 · `docs/arch/modelagem-dados.md` §3.8.1 |
| ⚠️ **G56 — agendamento novo passar despercebido** (o destaque virou o selo "1ª vez") | durante o piloto fechado | `architecture.md` §7 |
| **G57 — taxi dog no resultado da busca** (oferece; cobre o bairro) | antes do piloto | `architecture.md` §7 |
| **G58 — preferência de volta do tutor na `Reserva` (P5)**: campo, condição dos alertas de teto e P3, painel de montagem, tela do carrinho (mocks completos, inclusive o `carrinho.html` de celular) | sessão do taxi dog | `architecture.md` §7 · `multiplos-pets.md` §3.2.2 |
| **G60 — política de privacidade e termos de uso**: **páginas provisórias** antes do piloto (T-078, T-079); a **validação com advogado** (documentos, retenção, exclusão, aceite, *"Sem custo por enquanto"*, pausa e bloqueio) é **antes do oficial** *(nova redação em 22/11/2026)* | **antes do piloto** (provisórias) · **antes do oficial** (validação) | `architecture.md` §7 · `docs/arch/telas.md` §17.11.21 |
| ✅ ~~**G61 — `ator` e `origem` do pedido de remarcação**~~ — **decidida 14/11**: origem própria `MUDANCA_AGENDA_FORNECEDOR`, não consome remarcação tardia; desbloqueia Vagas/Horários (E4); enum no código: L26 | — | `docs/arch/modelagem-dados.md` §3.7.4 · `cancelamentos.md` §5.5 |
| **G62 — taxi dog no estorno do último pet ativo (P6)**: linha do taxi dog no recálculo do split e na soma zero | sessão do taxi dog | `architecture.md` §7 · `multiplos-pets.md` §3.5.1 |
| ✅ **G63 — busca do taxi dog não realizada** (decidida; falta construir: tentativa de contato na viagem, prova no log, prazo de 15 min no motor) | sessão do taxi dog | `architecture.md` §7 · `cancelamentos.md` §4.4 |
| **N11 — volta separada nas notificações** (previsão de retorno, "a caminho de casa", aviso de entrega) | antes de submeter os templates à Meta | `notificacoes.md` §11 |
| **G45 · G47 · G50** — gatilho revisto | **antes do piloto** | `architecture.md` §7 |

### Trabalho de negócio, sem bloqueio técnico
 
| Pendência | Onde |
|---|---|
| **Onde concentrar os 5 primeiros pet shops** — densidade local vale mais que cobertura larga | negócio |
 
---
 
## Padrão de qualidade esperado
 
O sistema deve ser construído com qualidade e robustez de produto real desde o início —
pensando em lançar para clientes reais e/ou eventual rodada de investimento.
 
## Segredo nunca passa por chat
 
Credencial não é colada aqui nem em lugar nenhum — nem PAT do GitHub, nem chave do
gateway, nem string de conexão do banco. Tudo em **variável de ambiente**, `.env` **fora do
Git**, e conferência com `echo ${#VAR}` (mostra o tamanho, não o conteúdo).
`claude/ambiente-desenvolvimento.md`.
 
## Time
 
Thábata, Carlos e Rafael.
 
## Documento técnico original de referência (não vinculante)
 
Proposta comercial da Tegra (terceirização) sugeria apps iOS + Android + web, arquitetura
AWS, prazo de 4 meses, investimento de ~R$237 mil. Referência histórica; as decisões
técnicas atuais são tomadas separadamente, considerando que o desenvolvimento agora é
feito com Claude Code.
