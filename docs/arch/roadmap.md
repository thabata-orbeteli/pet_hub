> Recortado de `docs/architecture.md` em 22/11/2026. A numeração da seção é a
> original e **não muda**.
> Negócio e produto: `CLAUDE.md`. Núcleo técnico: `docs/architecture.md`.

## 8. Roadmap (step 2 e step 3)

**8.1 a 8.21 são step 2. O 8.22 é step 3** — o que depende de funcionalidade do step
2 já em uso. **8.23 a 8.25 voltam a ser step 2** *(22/11/2026 — os ids não são reaproveitados
nem renumerados; cada seção diz o step no título ou no texto)*.
 
### 8.1 Taxi dog com preço por distância · 8.2 Avaliação do profissional
 
*Preparação:* política com tipo (`FIXO` | `DISTANCIA`); alvo polimórfico.
 
### 8.3 Acesso individual do profissional — *candidato a monetização*
 
*Preparação:* `Profissional.user_id` já existe e fica nulo.
> **A área de custos (`docs/arch/modelagem-dados.md` §3.9) é o outro candidato**, e provavelmente o mais forte.

✅ *14/11/2026* — **o chat in-app tutor ↔ fornecedor/motorista entra junto com este item** (`architecture.md` §6):
sem login individual, não há do outro lado uma pessoa identificada com quem conversar.

✅ *19/11/2026* — **até lá, nenhuma tela personaliza pela pessoa logada** (`docs/mocks/telas.md`,
pendência 6): na agenda, na fila do dia e no taxi dog, **van, profissional e viagem são filtros
guardados no aparelho**, e os textos falam da van ou do profissional, nunca *"você"* (`docs/arch/telas.md` §17.11.12,
`docs/arch/telas.md` §17.11.13). Quando o login individual chegar, a personalização é ganho dele.

✅ *15/11/2026* — **no MVP, motorista e banhista entram como `OPERADOR` da empresa.** Este item
segue no step 2. As telas da fila do dia e do motorista **não personalizam pela pessoa logada**
(`docs/mocks/telas.md`, *Pendências para o designer* 6).
 
### 8.4 · 8.6 · 8.15 — os três que dependem de cobrança avulsa
 
**Taxa por atraso do cliente** · **ajuste de valor durante o atendimento** · **multa de
remarcação tardia**. ⚠️ **Entram juntos**, porque compartilham o mesmo mecanismo, que o MVP
não tem (`architecture.md` §4.16). Desenho em `cancelamentos.md` §2.5.

> ✅ ***18/11/2026, Thábata — direção para as cobranças depois do serviço*** (detalhe no step 2):
>
> - **Ajuste visível na chegada** (peso, pelagem): o pet shop registra **antes de começar**, e o
>   tutor **aprova o novo valor pelo app** antes do serviço.
> - **O que só surge depois** (atraso do tutor, remarcação tardia, dano): o pet shop registra
>   **com prova, num prazo curto**; o tutor pode **contestar em 24h úteis**; a cobrança vai para
>   o **cartão salvo** (`docs/arch/financeiro.md` §14.7).
> - **Cobrança recusada, ou tutor sem cartão salvo:** **"saldo pendente"** no app, pago por Pix
>   ou cartão. **Enquanto houver pendência, o tutor não faz agendamento novo em nenhum pet
>   shop**; as reservas que já existem continuam.
> - **A política aparece no checkout**, antes de o tutor agendar.
> - Referência: o **Uber** (saldo pendente bloqueia nova viagem) e a **Fresha** (cartão salvo +
>   política aceita no agendamento).
> - ⬜ **Em aberto para o step 2:** exigir cartão salvo de todo tutor, ou aceitar só Pix com o
>   bloqueio. Vai ao jurídico junto com os termos de uso (**G60**).
 
### 8.5 Agendamento recorrente
 
**⚠️ O bloqueio não é a agenda — é a cobrança.** *Preparação:* `Reserva.serie_id` nulo,
**cartão tokenizado** (`docs/arch/financeiro.md` §14.7), e **a geração de vagas por padrão semanal**, que já é um
horizonte rolante funcionando.
 
### 8.7 Acréscimo em dinheiro por condição · 8.8 Reconfirmação de peso de filhote
 
Tabelas já existem. **8.8 é tela, não mensagem** (`notificacoes.md` §2.4).
 
### 8.9 Busca automática do melhor arranjo para múltiplos pets

> ✅ *18/11/2026, Thábata (G66, G67 b):* **no Pet Shop, a melhor distribuição entra no MVP** — a
> grade testa as ordens dos pets e as atribuições de profissional, no paralelo e na sequência, e
> o checkout confere o plano escolhido (**T-060**, *feita em 24/11/2026*). Seguem aqui o arranjo misto, o "2 de 3" e o
> sequencial entre paradas do Pet Móvel (`docs/arch/telas.md` §17.10).
 
### 8.10 Otimização e composição automática de viagem de taxi dog
 
*Preparação no MVP:* horários reais em **colunas** (`docs/arch/modelagem-dados.md` §3.7.7), não só no log (G12).
> ⚠️ **Não confundir com roteirização de van móvel**, **descartada por desenho** (`architecture.md` §4.21).
 
### 8.11 Escolha e preferência de profissional · 8.12 Horário por profissional
 
> ✅ **Confirmado como step 2 em 14/11/2026** — com o fixo na onda 1, a pergunta voltou e a
> resposta foi a mesma de 25/08 (`docs/arch/modelagem-dados.md` §3.5.6).
 
**⚠️ O sistema mostra o trade-off, não escolhe por ele.** *Preparação:*
`RegraDisponibilidade.profissional_id` já existe e o cálculo já o respeita (`docs/arch/concorrencia-agenda.md` §10.8 D2) —
**falta a tela**.

*18/11/2026, Thábata:* quando o profissional escolhido não pode no horário, a tela não recusa:
sugere o mesmo horário com outro profissional e o próximo horário do escolhido, e o tutor
decide. A busca da T-060 (plano com restrição de profissional) é a base disso.
 
### 8.13 Inversão da ordem do fluxo
 
**No MVP resolvido pelo filtro opcional** (`docs/arch/modelagem-dados.md` §3.8.7).
 
### 8.14 Outros itens
 
- **Refinar `IDOSO` por raça** — temos `raca_id`; um Border Collie de 8 não é sênior (`docs/arch/modelagem-dados.md` §3.3.2)
- App nativo iOS/Android · Gatilho por aproximação (GPS)
- Catálogo de estilos de tosa por raça, com foto
- Gestão de promoções (`vigencia_*` já reservados) · reajuste de preço em massa
- Transferência de reserva entre fornecedores
- Punição automática do fornecedor
- **Antecipação de recebíveis** · Venda de produtos · Publicidade · Outras verticais
- **Crédito no app em vez de devolução** *(19/11/2026)* — crédito com o pet shop ou saldo na
  plataforma; formato e exigências legais no **G69**. No MVP a devolução é só pelo Pix, feita pelo
  pet shop em até 24 horas.
### ~~8.16 Ordenar a busca por preço~~ — ✅ *entrou no MVP em 19/11/2026 (T-039)* · 8.16 Ordenar por disponibilidade · 8.17 Busca por raio real

*19/11/2026:* ordenar por preço entrou no MVP — o preço é o **total da reserva** (pets, serviços e
taxi dog), o que resolve *"qual preço compara"* (`docs/arch/modelagem-dados.md` §3.8.6). **Ordenar por disponibilidade** (quem
tem o horário livre mais cedo) ficou fora da ordenação do MVP e vem para cá — *decidido pela
Thábata em 20/11/2026*; *"Próxima vaga"* continua no cartão.

 
**⚠️ A fonte não pode ser o Google** — cláusula 6.3. *Preparação:* lat/long já existem e
ficam nulos.
 
### 8.18 Ida e volta do taxi dog como serviços separados
 
| Caso | O que muda |
|---|---|
| **Só a ida ou só a volta** | o preço vira **por sentido** |
| **Ida e volta em veículos diferentes** | já suportado |
| **Buscar num endereço e entregar em outro** | `Reserva` passa a ter **dois** snapshots |
 
### 8.19 Gestão multi-unidade
 
Seletor de unidade · consolidado · catálogo herdado. **Zero migração.**
 
### 8.20 Ajudar o dono a concentrar a rota
 
| Sugestão | O dado que a alimenta |
|---|---|
| *"12 pessoas procuraram a Vila Assunção e você não tem vaga lá"* | busca sem resultado |
| *"suas vagas de terça ficam 60% vazias"* | ocupação por vaga |
 
**Sugere, nunca decide.** *Preparação no MVP:* registrar as buscas sem resultado. ✅
**Feito na E3.3b**: `BuscaSemResultado` (`docs/arch/modelagem-dados.md` §3.8.8).

✅ *14/11/2026* — **sugestão automática de van** pelo que já está declarado (*"a Van 2 já está em
Santo André às 15h; quer ela também às 17h?"*): **sugere, nunca decide**, sobre a escolha
opcional do `docs/arch/modelagem-dados.md` §3.5.5.2. **Sugestão por GPS, só com app nativo** (`architecture.md` §5, §7 de `notificacoes.md`).
 
### 8.21 ~~Escolher a van nominalmente ao abrir a vaga~~ — ✅ *entrou no MVP em 14/11/2026 (E4)*
 
~~*Preparação:* `Agendamento.van_id` já existe e já é editável. **Zero migração.**~~

Saiu do step 2: a escolha **opcional** da van na vaga está no `docs/arch/modelagem-dados.md` §3.5.5.2, com o desenho no
`docs/arch/modelagem-dados.md` §3.5.5.10. **Exige migration** (as duas tabelas de ligação) — a preparação acima não bastava,
porque a escolha é da **vaga**, e `Agendamento.van_id` é do atendimento. O que fica no step 2 é a
**sugestão automática** (§8.20).

### 8.22 Migração da carteira do pet shop — **step 3** · *15/11/2026*

O dono (Pet Shop ou Pet Móvel) **pré-cadastra os clientes que já tem** — tutor e pets —,
**programa os banhos fixos** deles e depois **passa o acesso ao cliente**, que a partir daí
agenda sozinho. **Objetivo:** reduzir o choque da migração — a oferta é o gargalo do produto,
e um dono que precisa convencer cada cliente a se cadastrar do zero não migra.

> **Por que step 3, e não step 2:** os banhos fixos **são** o agendamento recorrente (8.5).
> Sem ele em uso, não há o que programar. *(Cogitado como step 2 e corrigido no mesmo dia.)*

**Pré-requisitos registrados — nenhum decidido:**

1. **Consentimento LGPD.** O cadastro feito pelo dono nasce **pendente**; o cliente recebe o
   convite, ativa e aceita os termos. **Sem ativação no prazo, os dados são apagados.** Dado
   pendente não serve para nada além do convite. `docs/arch/seguranca-lgpd.md` §16.7.
2. **Pagamento.** Os banhos programados pelo dono ficam **"aguardando o cliente"** até ele
   ativar e pagar (ou cadastrar cartão, `docs/arch/financeiro.md` §14.7) — mantém o pagamento antecipado (`docs/arch/modelagem-dados.md` §3.6.5).
3. **Comissão sobre cliente trazido pelo próprio fornecedor** — menor, carência ou igual.
   **Decisão de negócio antes de construir.**
4. **Depende do agendamento recorrente (8.5)** — desenhar junto.

**Avaliação do espaço no modelo — *15/11/2026*: não reservar agora.** A regra *"nunca adiar o
espaço"* (`architecture.md` §1) protege contra migração destrutiva ou com preenchimento ambíguo. Aqui não há
nenhum dos dois:

- **Um campo `origem_cadastro` (`PROPRIO` | `CONVIDADO_FORNECEDOR`) entra depois com
  `default=PROPRIO`, e o default é exatamente verdadeiro** para toda linha que existir até lá —
  todo tutor do MVP se cadastrou sozinho. É um `AddField` comum.
- **O cadastro pendente provavelmente nem mora em `PerfilCliente`.** A conta do tutor exige
  celular, e-mail e senha, com **celular e e-mail únicos** (`docs/arch/telas.md` §17.11.8) — e o mesmo tutor pode ser
  cliente de dois pet shops, que mandariam dois convites para o mesmo celular. O desenho que
  se insinua é uma **entidade própria do convite**, com dono (`Empresa`, isolada como no `docs/arch/seguranca-lgpd.md` §16.1)
  e **apagável no prazo** (apaga, não anonimiza: não há transação a preservar, `docs/arch/seguranca-lgpd.md` §16.4), que na
  ativação cria ou encontra a conta. Nesse desenho, nada no MVP precisa mudar.

**Perguntas que o desenho vai ter que responder** *(registradas, não decididas)*:

- **O banho "aguardando o cliente" segura a vaga?** Hoje a única coisa que trava slot sem
  pagamento é `AGUARDANDO_PAGAMENTO`, por **20 minutos** (`docs/arch/modelagem-dados.md` §3.7.3, `docs/arch/concorrencia-agenda.md` §10.2). Segurar dias sem
  pagamento é outra regra — e quem perde se o cliente nunca ativar é o próximo tutor que
  queria aquele horário.
- **Quem é o controlador do dado pendente** — o pet shop, que digitou, ou a plataforma? `docs/arch/seguranca-lgpd.md` §16.7.

### 8.23 Verificação automática do CNPJ — **step 2** · *22/11/2026*

No MVP o autocadastro confere **só os dígitos verificadores**, sem API, e a dona confere a razão
social na aprovação (`docs/arch/telas.md` §17.11.19 A e B). No step 2: **o CNPJ existe e está
ativo na Receita, e a razão social é preenchida sozinha.** A fonte de consulta é o **G72**; se a
consulta falhar, volta para a conferência manual — **nunca trava o cadastro**.

### 8.24 A chave Pix é substituída pela subconta do gateway — **step 2** · *22/11/2026*

A chave Pix da `Empresa` (`docs/arch/modelagem-dados.md` §3.9.1) é do MVP. No step 2 o recebimento
passa à **subconta do gateway, cadastrada no fluxo do próprio gateway** — **a plataforma não guarda
conta bancária**. O CNPJ obrigatório do autocadastro já responde parte do KYC (G6).

### 8.25 Pausa com cancelamento pela plataforma — **step 2** · *22/11/2026*

No MVP, pausar o fornecedor só tira da busca e impede reservas novas; **as reservas existentes
continuam valendo** (`docs/arch/telas.md` §17.11.19 item 18). Cancelar as reservas de um
fornecedor pausado, pela plataforma, é step 2.
 
---
 
## 9. Insights técnicos — ainda não decididos
 
### 9.1 O que resta
 
**Só o ponto 5 — o gateway.** E ele **não fecha por decisão nossa**: depende das 12
perguntas de §9.3 serem respondidas por escrito pelo comercial.
 
**Não há mais decisão de arquitetura pendente.** O que continua aberto é medição de piloto
(G8, G11, G12, G18, G27, G28, G29, G32, C12, C13) e resposta de terceiro (contador, Meta,
INPI, gateway) — e isso **continuar aberto é o desenho funcionando**, não uma falha.
 
### 9.2 Concorrência e integridade da agenda
 
✅ **Fechado — `docs/arch/concorrencia-agenda.md` §10**, com as decisões de abertura da E2 em **`docs/arch/concorrencia-agenda.md` §10.8**.
 
### 9.3 Gateway (ponto 5) — critérios eliminatórios

> ✅ **Revisto em 15/11/2026: a escolha do gateway é step 2.** O MVP não tem gateway (Pix direto
> ao fornecedor, `architecture.md` §6). As 12 perguntas e os critérios eliminatórios continuam valendo para quando
> a escolha voltar; **a tabela abaixo é lista de candidatos** — o Asaas deixa de ser "o primeiro".
 
**A solução é sair do fluxo financeiro:** subconta do fornecedor dentro do gateway,
retida, liberada sob comando via API.
 
> ⚠️ **A dispensa por volume acabou** — Resolução BCB nº 494/2025 (`custos.md` §5.3).
 
**As 12 perguntas:**
 
1. Subconta por fornecedor com split automático?
2. **Retenção com liberação sob comando via API**? Prazo máximo?
3. **Estorno de pagamento já dividido, revertendo a parte do fornecedor?** ← derruba a maioria
4. Pix e cartão têm o mesmo comportamento?
5. **Subconta aceita pessoa física / MEI, ou exige CNPJ?** (G6)
6. Estorno **parcial** é suportado?
7. **Cobrança recorrente** — cartão tokenizado ou Pix Automático?
8. **Prazo máximo de retenção** — precisa ser **≥ 45 dias**.
9. **Limite inicial de subcontas e de volume por subconta**? (G14)
10. **Cobrança avulsa simples** — destrava 8.4, 8.6 e 8.15.
11. ⚠️ **Um mesmo CNPJ pode ter mais de uma subconta de recebedor?** (G26)
12. ⚠️ **Como consultar o status real de um pagamento, e existe listagem por período?**
    (G31) — **sem isso não há reconciliação** (`docs/arch/financeiro.md` §14.5).
| Gateway | Situação |
|---|---|
| **Efí** | ❌ **Eliminado.** Não estorna cobrança já repassada via split |
| **Asaas** | ✅ Único com escrow de prateleira, preço público e KYC de MEI |
| **Pagar.me** | ⚠️ Split só para cliente PSP |
| **Iugu · Zoop · Take Blip** | ⚠️ Sem preço público |
| **Stripe Connect** | ⚠️ Falta confirmar contas conectadas brasileiras |
 
> Números e fontes em `docs/custos.md` §2.
