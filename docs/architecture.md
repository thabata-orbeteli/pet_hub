# Pet Hub — Arquitetura Técnica
 
> Documento de **decisões técnicas**. O contexto de negócio e produto está em `CLAUDE.md`.
> Deve ser lido por qualquer sessão do Claude Code antes de escrever código.
 
## Como este documento funciona
 
- Só entra aqui o que foi **efetivamente decidido**, com data.
- Recomendação não fechada fica em **Insights** ou na **Agenda de decisões**.
- Funcionalidade adiada vai para o **Roadmap (step 2 e step 3)** — adiar não é descartar.
- Coisa que precisa acontecer num momento futuro vai para **Pendências com gatilho**.
### Vocabulário do projeto
 
| Termo | Significa |
|---|---|
| **MVP** | o **escopo** do piloto |
| **Step 2** | a próxima versão do produto, depois do MVP |
| **Step 3** | a versão **depois** do step 2 — o que depende de funcionalidades do step 2 já em uso |
| **Estágio** | degrau **dentro de uma funcionalidade só** — ex.: medir → alertar → punir |
| **Etapa** | degrau na **ordem de construção** — E0 a E7, abaixo |
| **Onda** | o recorte do que vai ao ar em cada piloto — **onda 1** e **onda 2** |
 
**As etapas de construção, em uma linha:**
 
```
E0 fundação e deploy   ·  E1 cadastros e catálogo  ·  E2 agenda e concorrência
E3 busca e reserva     ·  E3.5 telas               ·  E4 vagas, fila e custos
E5 dinheiro            ·  E6 notificações          ·  E7 endurecimento e LGPD
```

> ✅ **Revisto em 15/11/2026: a E5 deixa de ser etapa do MVP** — sem gateway, o dinheiro do
> MVP não passa pela plataforma (§6, linhas de 15/11). A E5 inteira vai para o **step 2**. As
> outras etapas seguem; o worker entra com o motor de notificações (E6, G35).
 
> ⚠️ **Onda não é step.** Onda 1 e onda 2 são o **mesmo MVP**, em duas partidas: a onda 1 é
> o piloto fechado, com **Pet Móvel, Pet Shop e taxi dog** *(decidido em 14/11/2026 — antes,
> a onda 1 era só o móvel; o fixo entrou de manhã e o taxi dog com as telas da E3.5)*; a onda 2
> acrescenta **distância em km, ordenação, geolocalização e avaliação na busca** (e o G21,
> geocodificar o fornecedor). **A curadoria de bairro sai da onda 2: é antes do piloto (G55).**
> O que mudou com isso: §17.11.4.
>
> ✅ **Revisto em 15/11/2026 — as ondas deixam de organizar o trabalho.** O MVP é um **teste
> não oficial**: Studio Pet Móvel (3 vans) + o Pet Shop fixo de colegas da Thábata (G23) + dados
> fictícios num **ambiente de demonstração** (§13.4). **O teste só começa com o MVP inteiro
> pronto** — tudo menos o step 2 — e o **lançamento oficial** vem depois da lista *"Antes do
> oficial"* (`docs/status.md` §11). Com isso, **a antiga onda 2 da busca entra no MVP**: G21
> (geocodificar o fornecedor), distância em km, ordenação, geolocalização e nota na busca.
> Curadoria de bairro (G55) e taxi dog por bairro **seguem no MVP**. O histórico acima fica
> como registro; §17.11.4.
>
> ⚠️ "Fase" **não é usado**. **"No-show" também não** — é *não comparecimento*.
 
**Regras de negócio** têm documento próprio e são a fonte da verdade delas:
 
| Documento | Cobre |
|---|---|
| `docs/catalogo-servicos.md` | serviços, portes, pelagens, condições do pet, modo de cobrança |
| `docs/notificacoes.md` | régua de mensagens, janela de silêncio, taxi dog, fila do móvel, **textos** |
| `docs/cancelamentos.md` | cancelamento dos dois lados, ausência, atraso, retenção, repasse |
| `docs/multiplos-pets.md` | reserva com mais de um pet |
| `docs/custos.md` | custo da **plataforma** — infra, gateway, WhatsApp, legal e tributário |
| `docs/marca-identidade.md` | nome provisório, tokens visuais, tipografia, regras de interface e os dois registros (tutor × balcão) |
 
> ⚠️ **Não confundir `custos.md` com a área de custos do fornecedor (3.9).** O primeiro é
> quanto a Pet Hub gasta; o segundo é a ferramenta que o pet shop usa para ver o lucro dele.
 
**Última atualização:** 15/11/2026 — **MVP como teste não oficial; ondas não organizam mais o
trabalho (a antiga onda 2 entra no MVP); dinheiro fora da plataforma no MVP — Pix direto ao
fornecedor, sem gateway e sem comissão; E5 vai para o step 2; G64 e G65 novos (§6, §7).**
Antes, no mesmo dia: **migração da carteira do pet shop registrada como step 3,
sem espaço reservado no modelo (§8.22, §16.7).** Antes: 14/11/2026 — **fixo e móvel entram
juntos na onda 1; marca provisória "Auzza"; motivo do atraso (§3.7.5, §15.2); regime Max (orquestração §10); decisões das telas da
E3.5 — taxi dog e bairro antes do piloto, busca, carrinho, horário e agenda do dia (§17.11).**
Antes: 25/09/2026 —
E3.5, as telas que a E3 deixou para trás (§17).
 
---
 
## 1. Princípio norteador
 
> Definido em `CLAUDE.md`. Fonte única.
 
Regra derivada: **adiar a funcionalidade, nunca adiar o espaço no modelo de dados que ela
vai ocupar.**
 
### 1.1 Decisões reversíveis vs. irreversíveis
 
- **Cara de reverter** — modelagem de dados, modelo financeiro, invariantes no schema.
- **Barata de reverter** — provedor de banco, hospedagem, biblioteca.
> ⚠️ **Isso é um orçamento de atenção, não só uma classificação.** Decisão cara merece dias
> de conversa (foi o que a modelagem e o financeiro receberam). Decisão barata merece uma
> recomendação defensável e um gatilho para revisar — foi assim que o ponto 7 fechou.
 
---
 
## 2. Ponto 1 — Stack ✅ *fechado em 24/08/2026*
 
**Django 5 + HTMX + Tailwind · PostgreSQL 16+ · Django ORM e migrations · Postgres local
em Docker no desenvolvimento · lógica de negócio em camada de serviços.**
 
### 2.1 Linguagem e framework
 
O sistema é ~80% CRUD e fluxo transacional. Django entrega pronto auth multi-perfil,
migrations, transações e o **Django Admin**. Desenvolvimento solo em horário residual:
otimiza para *tempo até entender um bug*.
 
**Descartados:** Next.js + TypeScript; FastAPI + React separado.
 
### 2.2 Banco de dados
 
**PostgreSQL 16+.** A escolha real era contra MySQL, e não é preferência:
 
| Recurso | Postgres | MySQL 8 | Por que importa |
|---|---|---|---|
| Range types + **exclusion constraint** | Sim | **Não existe** | Solução de duplo agendamento (§10.2) |
| Índice parcial | Sim | Não | A constraint só vale para agendamentos ativos |
| DDL transacional | Sim | Não | Migration que falha faz rollback completo |
| JSONB indexável | Sim | Mais fraco | Payload de webhook e de evento |
 
**Restrição derivada:** o provedor precisa permitir `CREATE EXTENSION btree_gist`.
✅ Verificado em todos os candidatos do §13.
 
### 2.3 ORM e migrations
 
**Django ORM + migrations.** Exceção legítima: o cálculo de disponibilidade, isolado num
serviço.
 
### 2.4 Banco de desenvolvimento
 
**Postgres local via Docker Compose, mesma versão major da produção. Nunca SQLite.**
 
---
 
## 3. Ponto 2 — Modelagem de dados ✅ *fechado em 27/08 · ampliado até 07/09/2026*
 
| | Sub-decisão | Status |
|---|---|---|
| 3.1 | Identidade e papéis | ✅ 24/08 · revisto 29/08 |
| 3.2 | Fornecedor, profissional e vínculo | ✅ 24/08 · revisto 27 e 29/08 |
| 3.3 | Pet, peso, porte, pelagem e condições | ✅ 25/08 · **07/09** (idade→`IDOSO`) |
| 3.4 | Catálogo, matriz de preço e duração | ✅ 25/08 |
| 3.5 | Disponibilidade e deslocamento | ✅ 25/08 · revisto 29, 30 e 31/08 · **16/09** (§10.8) |
| 3.6 | `Reserva`, `Agendamento` e itens (snapshot) | ✅ 26/08 · revisto 27, 29 e 30/08 |
| 3.7 | Estados, histórico e **origem** | ✅ 26/08 |
| 3.8 | Endereço e região | ✅ 27/08 · revisto 31/08 |
| 3.9 | Empresa, unidades, vans e custos do fornecedor | ✅ 29/08 · confirmado 30/08 |
 
### 3.1 Identidade e papéis — *fechado em 24/08 · revisto em 29/08/2026*
 
```
User (auth do Django)
 ├── PerfilCliente     dados de quem contrata
 └── Membro            empresa_id
                       fornecedor_id   ← NULO = acesso a todas as unidades
                       papel           DONO | OPERADOR
```
 
**Uma tabela `User` única.** `DONO` tem acesso total; `OPERADOR` opera agenda e
atendimento e **não vê dados financeiros** — o recorte exato está em §16.2.
 
> ⚠️ **`MembroFornecedor` virou `Membro`, e passou a pendurar na `Empresa`** *(29/08)*.
> `fornecedor_id` nulo significa **"vale para todas as unidades"**. Ver 3.9.
>
> Uma pessoa com **dois CNPJs** tem **duas linhas de `Membro`**, uma por empresa.
 
### 3.2 Fornecedor, profissional e vínculo — *fechado em 24/08 · revisto em 27 e 29/08*
 
```
Fornecedor        a UNIDADE de atendimento
                  empresa_id                     ← 3.9
                  tipo   FIXO | MOVEL
Profissional      fornecedor_id, nome, ativo,
                  funcao       ATENDE | DIRIGE      ← EXCLUSIVO
                  user_id      NULO no MVP (ver 8.3)
```
 
> ⚠️ **`funcao` é exclusiva — não existe "ambas"** *(corrigido em 27/08/2026)*. Quem dá
> banho não dirige o taxi dog e vice-versa; é assim na operação real do setor.
>
> **Consequência boa:** as duas ocupações nunca se cruzam — então **cada constraint vive
> numa tabela só** e não existe ocupação cruzada entre tabelas (§10.2).
>
> **Risco residual:** se alguém realmente fizer as duas coisas, o fornecedor cadastra
> **duas pessoas com o mesmo nome** — e o sistema não vê o conflito. É a saída de
> emergência, e é conhecida.
 
**Quem executa ≠ quem registra:**
 
- **`Agendamento.profissional`** = quem **executa**.
- **`AgendamentoEvento.ator`** = quem **registrou** a mudança de status.
### 3.3 Pet, peso, porte, pelagem e condições — *fechado em 25/08 · ampliado em 07/09*
 
```
Pet    uuid, cliente_id, nome, especie (CAO | GATO), raca_id,
       sexo                    ← MACHO | FEMEA | nulo (não informado) — só para o texto
       peso_kg                 ← declarado pelo tutor
       porte                   ← DERIVADO de (especie, peso_kg)
       pelagem                 ← sugerida pela raça, corrigível
       data_nascimento         ← data, nunca idade em número
       castrado, acostumado_banho,
       agressivo               ← flag → condição AGRESSIVO
       necessidades_especiais  ← flag → condição NECESSIDADES_ESPECIAIS
       problema_saude          ← texto livre (complementa a flag)
       observacoes_permanentes
```
 
**Pede-se o peso, não o porte.** **A pelagem determina quais serviços existem.**
**Preço = serviço × porte × pelagem.**

**Sexo — *11/10/2026 (E3.x7)*.** Existe **só para o texto falar "o Thor" / "a Mel"**: não entra em
preço, serviço, condição nem agenda. É de **três estados** (§4.9): `MACHO`, `FEMEA` e **nulo =
não informado**, e nulo é **sem artigo** (*"Só Thor"*) — nunca um palpite. Duas decisões:

- **"Não informado" tem uma representação só: `NULL`.** `Pet.save()` normaliza `""` para `None`;
  `criar_pet`, o Admin e o seed passam por ele. `Pet.objects.update(sexo="")` e `bulk_create`
  contornam o `save()`.
- **Sem CHECK no banco**, como `especie` e `pelagem`. Quem denuncia valor impossível é o filtro de
  apresentação `artigo` (`nucleo/templatetags/apresentacao.py`), que **levanta `ValueError`** (§4.23).

Hoje só o botão `[Só o Thor]` da escolha de horário (§17.10) usa o artigo. Os *"o {{ pet.nome }}"*
fixos nos templates de busca e carrinho ainda não passam pelo filtro.

> ✅ **14/11/2026 — o sexo é campo opcional do cadastro, e decide o artigo na microcopy.** Com
> sexo, artigo (*"o banho da Lulu"*); sem sexo, sem artigo (*"Subtotal · Mel"*, *"o banho de
> Mel"*) — tabela em `marca-identidade.md` §5.2.1. Nos templates da Meta o artigo vai
> **dentro** da variável (`notificacoes.md` §10, N10). O campo `Pet.sexo` já existe; falta a
> tela e o texto: **G54**.

> ✅ **19/11/2026 — pet que faleceu** (`docs/mocks/telas.md`, pergunta 13 e pendência 11 ·
> `conta-tutor.html` 16–21, K16–K19 · **T-063**). O tutor informa em *"Editar pet"* (a opção
> fica no fim, separada de *"Salvar"*, sem cor de alerta); a equipe também pode marcar no Admin.
> **O pet nunca é apagado:**
>
> - sai de *"Meus pets"* e vai para **"Histórico"**, em Minha conta; some do carrinho, da busca e
>   da reserva; os atendimentos anteriores continuam em Meus agendamentos;
> - **dá para desfazer**: o pet volta a *"Meus pets"* com o mesmo cadastro, mas **as reservas
>   canceladas não voltam** (o horário pode já estar ocupado e o dinheiro, devolvido);
> - **as reservas futuras dele são canceladas sem custo, mesmo com menos de 4h**. Numa reserva
>   com outros pets, **o tutor escolhe quais cancelar** — o que faleceu sempre; os outros vêm
>   desmarcados. O taxi dog segue o último pet ativo (P6, `multiplos-pets.md` §3.5.1). Pix já
>   pago: **o pet shop devolve pelo Pix em até 24 horas**, sem retenção; sem Pix feito, nada a
>   devolver;
> - **origem `CLIENTE`, sem retenção** (3.7.4); o pet shop vê *"Cancelada pelo tutor"*, igual a
>   qualquer cancelamento do tutor, **sem o motivo**; nenhum lembrete sai para o pet.
>
> O estado e a data dele provavelmente pedem **coluna nova no `Pet`** (migration), e marcar *"sem
> retenção mesmo com menos de 4h"* não sai da antecedência como os outros cancelamentos: **a
> forma das duas coisas fica para o plan mode da T-063** (lista de parada).
 
**⚠️ A tabela de faixas peso→porte é dado versionado** (G8). **O porte é congelado em
snapshot** (§4.7).
 
#### 3.3.1 Condições do pet
 
```
CondicaoPet        slug (AGRESSIVO | IDOSO | NECESSIDADES_ESPECIAIS)
PoliticaCondicao   fornecedor_id, condicao_id,
                   atende             bool                          ← MVP
                   acrescimo_minutos  int, default 0                ← MVP
                   acrescimo_tipo     NENHUM | VALOR | PERCENTUAL   ← step 2
                   acrescimo_valor                                  ← step 2
```
 
**Três estados, não dois** (§4.9). **Recorte MVP: o tempo entra, o dinheiro espera.**
 
#### 3.3.2 ✅ G9 — as faixas de idade→`IDOSO` — *fechado em 07/09/2026 · portes corrigidos em 12/09/2026, validado pela Thábata (médica-veterinária)*

> ⚠️ **Porte e pelagem são definidos em `docs/catalogo-servicos.md` — a tabela
> abaixo é reflexo, e em caso de divergência o catálogo vence.** Até
> 12/09/2026 esta seção listava quatro portes de cão e faixa única de gato,
> desatualizados em relação a `catalogo-servicos.md` §2 (fonte da verdade, que
> sempre teve cinco portes de cão e três de gato) — corrigido nesta revisão.

**A referência oficial contraria a pergunta, e vale registrar por quê:**
 
| | Definição oficial |
|---|---|
| **Cão** | AAHA (*Canine Life Stage Guidelines*, 2019): sênior é **"os últimos 25% da expectativa de vida estimada"**. ⚠️ **Não existe idade fixa** — a diretriz diz explicitamente que a variação por porte e raça impede |
| **Gato** | AAHA/AAFP (*Feline Life Stage* 2021 + *AAFP Senior Care* 2021): sênior é **acima de 10 anos**. Aqui existe número |
 
Como não há tabela oficial por porte para cães, a tabela abaixo **deriva do critério dos
25%** sobre as expectativas de vida usuais, e foi validada clinicamente. **Intervalo
meio-aberto** — mínimo inclusivo, máximo exclusivo — nas cinco faixas de cão e nas três de
gato (`catalogo-servicos.md` §2), sem exceção na última: 9,99 kg é `PEQUENO`; 10,00 kg é
`MEDIO`.

```
IdadeIdosoPorPorte           ← tabela semente, versionada como as faixas de peso (G8)
 
  CAO  · MINI      [  0 ,  5 ) kg     10 anos
  CAO  · PEQUENO   [  5 , 10 ) kg     10 anos
  CAO  · MEDIO     [ 10 , 25 ) kg     10 anos
  CAO  · GRANDE    [ 25 , 45 ) kg      8 anos
  CAO  · GIGANTE   [ 45 ,  ∞ ) kg      7 anos
  GATO · PEQUENO   [  0 ,  4 ) kg     10 anos
  GATO · MEDIO     [  4 ,  7 ) kg     10 anos
  GATO · GRANDE    [  7 ,  ∞ ) kg     10 anos
```
 
> ⚠️ **`MINI`, `PEQUENO` e `MEDIO` de cão coincidirem em 10 anos é intencional, não erro de
> digitação** — decidido pela Thábata (médica-veterinária) em 12/09/2026. A tabela tem
> **cinco** linhas de cão e **três degraus** (10 · 8 · 7); quem for "corrigir" isso depois
> precisa saber que foi validado assim. O gato dar 10 nos três portes é a mesma coisa: a
> idade de idoso do gato **não varia por porte** (AAFP).
 
**Duas observações de desenho:**
 
1. **O formato do modelo já estava certo.** Derivar `IDOSO` de `(porte, idade)` é
   exatamente a aproximação operacional da regra dos 25% — e o porte já vem do peso.
2. **Refinar por raça é step 2** (§8.14). Temos `raca_id` numa tabela fechada, e um Border
   Collie de 8 anos não é sênior como um Labrador de 8. Mas no MVP a condição só serve para
   **acrescentar minutos e permitir que o fornecedor recuse** — porte basta para isso.
**A condição é derivada, nunca digitada.** O tutor informa a data de nascimento (§3.3); o
sistema classifica. É §4.11 outra vez: onde o preço deriva de dado declarado, não se pede o
resultado, pede-se o insumo.
 
#### 3.3.3 Filhote não é condição — é deriva de peso
 
**Muda de porte entre um banho e o outro.** Caso de **reconfirmação de peso** — step 2
(8.8), e **é tela, não mensagem** (`notificacoes.md` §2.4).
 
#### 3.3.4 Peso declarado — incentivo, correção e reincidência
 
**O problema se autocorrige:** o pet shop pesa, o perfil é atualizado, e da próxima vez o
preço sai certo **em qualquer pet shop**. O prejuízo é de um atendimento por pet.
 
1. **O pet shop registra uma medição — não edita o perfil.**
2. **Transparência como dissuasão** — o tutor é avisado (`notificacoes.md` §10).
3. **Sem cobrança e sem bloqueio no MVP.**
**⚠️ Reincidência conta a reversão, não a divergência** (`cancelamentos.md` §3.4).
 
### 3.4 Catálogo, matriz de preço e duração — *fechado em 25/08/2026*
 
#### 3.4.1 A matriz tem dois níveis, e o modo é da célula
 
```
ItemCatalogo      fornecedor_id, servico_id
                  incluido_em      FK ao serviço âncora
                  vigencia_inicio / vigencia_fim   ← nulos no MVP
                  UNIQUE(fornecedor_id, servico_id)
                  CHECK(incluido_em IS NULL OR incluido_em != servico_id)
 
PrecoServico      item_catalogo_id, especie, porte, pelagem
                  modo             COBRADO | INCLUSO | NAO_OFERECE
                  preco_centavos   ← sempre preenchido, inclusive quando INCLUSO
                  duracao_minutos
                  UNIQUE(item_catalogo_id, especie, porte, pelagem)
```
 
**Modo, preço e duração são todos da célula.** **Estado inicial `NAO_OFERECE`** — ver §3.4.6:
célula ausente já é esse estado, sem precisar de linha nenhuma.
 
#### 3.4.2 Espécie entra na chave
 
```
AplicabilidadeServico    servico_id, especie, pelagem, motivo   ← tabela semente,
                                                                    SÓ bloqueios (§5.7)
```
 
#### 3.4.3 Como a duração de um agendamento se compõe
 
```
duração do agendamento =
      Σ duracao_minutos dos itens escolhidos      (célula da matriz)
    + Σ acrescimo_minutos das condições do pet    (3.3.1)
    + buffer_minutos do fornecedor
    → arredondado para cima na grade de 30 min    (3.5.1)
```
 
**Quatro etapas alimentam um número só** — e é ele que decide o slot do fixo, o `fim` do
agendamento e a capacidade da viagem de taxi dog.
 
> ⚠️ **No fornecedor móvel esse número NÃO define a capacidade da vaga** — ver 3.5.5.3 e
> §4.22.
 
#### 3.4.4 Multiplicadores são tela, não dado

> ✅ **Revisto em 14/11/2026 — o cadastro em lote deixou de usar multiplicadores** (K6 revisto,
> `catalogo-servicos.md` §5.6): o dono digita **preço e tempo por porte** para cada serviço, e a
> pelagem entra como **acréscimo** — tempo sempre, valor só com *"Cobro a mais por pelagem"*.
> **O princípio desta seção continua: o dado é a célula, e a tela é só o jeito de preenchê-la.**
> O texto abaixo descreve o gerador **como está no código hoje**; trocá-lo é a **L25**
> (`docs/status.md` §10), junto com **manter os ajustes à mão** ao gerar de novo.
 
**Não são persistidos.** Um multiplicador de porte e um de pelagem, combinados num fator só,
escalam **preço e duração juntos** no gerador da matriz (`catalogo.services.gerar_matriz`) —
economia de onboarding (§5.6), não afirmação de que os dois andam sempre juntos: o dado é a
célula gerada, e ela é editável depois, campo a campo. Preço arredonda **para cima na dezena
de centavos**; duração arredonda para o **múltiplo de 5 minutos mais próximo** (empate sobe),
com piso de 5 min — 87 min gravado numa célula é ilegível na tela do dono, e a grade de
30 min (§3.5.1) arredonda de novo depois, na composição do agendamento.
 
#### 3.4.5 Decisões de escopo derivadas
 
- **Escovação de dentes entra.** ⚠️ Rótulo cosmético, nunca "limpeza dental".
- **Tosa sanitária sai**; **remoção de subpelo não existe como serviço à parte**.
- **Registro técnico** entra, opcional por desenho.
- **"Repetir o último atendimento"** entra. Copia escolhas, **nunca o preço** — mas
  **traz o profissional** como preferência.
 
#### 3.4.6 ⚠️ A matriz nasce vazia — *15/09/2026*
 
Célula ausente **significa `NAO_OFERECE`**; a linha só existe depois que o dono configura.
É por isso que `preco_centavos` pode ser `NOT NULL` e `> 0` (C3, §5.2): toda linha que existe
em `PrecoServico` foi configurada por alguém — nunca um valor de sistema, nunca um zero à
espera de preenchimento.
 
O valor `NAO_OFERECE` **continua no enum** — não é dispensado pela ausência de linha — porque
serve para **desligar uma célula já cadastrada sem perder o preço** dela: o dono que atendia
gigante e parou de atender não perde o histórico de quanto cobrava, só marca que não oferece
mais. Os três estados do §4.9, aplicados aqui:
 
| Estado | Como aparece |
|---|---|
| Nunca configurado | **ausência de linha** |
| Oferece | linha com `modo = COBRADO` ou `INCLUSO` |
| Ofereceu e parou | linha com `modo = NAO_OFERECE`, preço preservado |
 
#### 3.4.7 Portes e espécies atendidos são implícitos na matriz — *15/09/2026*
 
Não existe tabela própria de "espécies/portes atendidos" no MVP. **Não atende gigante = não
tem célula ativa de gigante.** A busca (§3.8.7) filtra por **existência de célula `COBRADO`
ou `INCLUSO`** para a espécie/porte/pelagem do pet — nunca por uma segunda fonte da verdade
que pudesse divergir da matriz (§4.8: declaração de aptidão é filtro, não descoberta). A
"declaração de aptidão" que aparece no painel (escopo mínimo do MVP, `CLAUDE.md`) é **leitura**
da matriz, não um cadastro à parte.
 
#### 3.4.8 O isolamento de `PrecoServico` é por join — *15/09/2026*
 
`PrecoServico` não tem `fornecedor_id`. O escopo do §16.1 chega por
`item_catalogo__fornecedor__empresa_id` / `item_catalogo__fornecedor_id`, com o índice que a
própria FK de `item_catalogo_id` já cria — sem `Index` extra. Denormalizar economizaria um
join e abriria a chance de as duas colunas discordarem; aqui a coluna errada mostraria o
preço de um fornecedor no painel de outro, o exato dano que o §16.1 existe para evitar.

#### 3.4.9 Decisões de construção da E3.1 — *22/09/2026*

A composição do §3.4.3, para **um agendamento (um pet)**, em `catalogo.services`:
`compor(celulas, condicoes, buffer_minutos)` — núcleo PURO, sem ORM, testável sem banco —
e `compor_atendimento(fornecedor, pet, servicos, data_atendimento)` — o wrapper fino que
carrega as células e as condições. O wiring em `criar_reserva` é a E3.2a, logo abaixo.

- **`ReservaInvalida` desceu para `nucleo.services`.** Nasceu em
  `agendamentos.services.reserva` (E2.4); a composição também precisa recusar com mensagem
  pronta para a tela (§4.19), e `catalogo` não pode importar de `agendamentos` — a direção é
  sempre `agendamentos → catalogo/fornecedores/pets`, nunca o inverso. Mesma hierarquia
  (`ErroDeReserva` → `ReservaInvalida`), sem classe nova (G39 continua valendo).
  `agendamentos.services.reserva` reexporta os dois nomes.
- **A grade de 30 é `fornecedores.models.MINUTOS_DA_GRADE`**, a mesma constante do CHECK de
  `duracao_vaga_minutos` e do passo da disponibilidade — desde a E3.x2, o único nome da
  grade. Não virou parâmetro em `nucleo/parametros.py`: o passo da grade é **estrutura**,
  não regra de negócio (§4.12).
- **A linha grava o modo EFETIVO, não o cadastrado.** `INCLUSO` só quando o preço realmente
  zerou (âncora no carrinho); item incluso sem âncora vira `COBRADO` com o preço avulso —
  invariante `modo == INCLUSO ⟺ preco_centavos == 0`, para a tela nunca escrever "Incluso"
  em cima de um preço (`catalogo-servicos.md` §5.2, §5.3).
- **A duração de toda célula soma, sempre** — inclusive a `INCLUSO` que zerou o preço: quem
  ocupa a agenda é o trabalho, não a cobrança.
- **`ancora_servico_id` nulo é tratado como âncora ausente** — mesma recusa/cobrança avulsa
  de quando o âncora simplesmente não está no carrinho (R2).
- **R3 é inteiramente do wrapper**, porque só ele tem o fornecedor: `PoliticaCondicao`
  ausente é tão recusa quanto `atende=False` explícito — três estados, nunca dois (§4.9,
  mesmo princípio do §3.4.6).
- **`IDOSO` é derivado na `data_atendimento`**, nunca em `hoje_parede()` (R4) —
  `pets.services.pet_e_idoso` ganhou o parâmetro `data` (default `hoje_parede()`, os
  chamadores existentes não mudam) e `pets.services.condicoes_do_pet(pet, data)` nasceu para
  isso.
- **`acrescimo_tipo`/`acrescimo_valor` nem são lidos** — R5, o espaço do step 2
  (`catalogo-servicos.md` §8.3) continua reservado, vazio.
- **A recusa "duração maior que a vaga" (§10.9-B) não mudou de lugar** — a composição não
  conhece `Fornecedor.duracao_vaga_minutos` nem `Reserva`; essa conferência continua em
  `criar_reserva`.
- **`criar_reserva` compõe; preço e duração nunca vêm do chamador (E3.2a, §10.9-C
  substituída).** `ItemFixo`/`ItemMovel` trocam `duracao_minutos` pelo carrinho (`servicos`);
  a composição de TODOS os itens roda inteira antes do primeiro `SELECT … FOR UPDATE`
  (§10.7) — leitura de catálogo não entra na janela do lock. `Composicao` passa a carregar o
  snapshot do pet (`especie`/`porte`/`pelagem`/`peso_kg`) no momento em que a célula foi
  escolhida, para a E3.2b congelar o `Agendamento` a partir daqui, nunca re-derivando do
  `Pet` ao vivo (§4.7).
- **Parada que muda de dia sob o lock é recomposta** — *25/09/2026, ultrareview da E3*. A
  composição do móvel usa a data da parada que o chamador trouxe, sem lock; a parada pode
  ter sido movida até o `FOR UPDATE` (`editar_parada` só recusa mover depois que há
  reserva). Com `IDOSO` derivado na data (R4), mudar de dia pode mudar a condição, e com
  ela a política e a duração. `_agendar_movel` recompõe **só o item cuja parada mudou de
  dia** e reconfere a vaga (§10.9-B) com a duração nova — a mesma reconferência sob lock que
  a antecedência e a região já tinham. No caminho feliz a data é a mesma e o catálogo
  continua fora da janela do lock.

### 3.5 Disponibilidade e deslocamento ✅ *fechado em 25/08 · revisto até 31/08/2026* · decisões de 16/09 em §10.8
 
#### 3.5.1 A grade é de 30 minutos
 
Os inícios caem em `:00` ou `:30`; a duração é **arredondada para cima**. **Os minutos que
sobram são o colchão** que absorve atraso. A grade existe **para não criar expectativa
falsa, não para ser exata**.
 
#### 3.5.2 Capacidade **física** não é modelada
 
Banheira, mesa e secador não entram no sistema: **o fornecedor já sabe quantos
tem**, e isso é alerta, nunca bloqueio (§4.19).
 
> ⚠️ **Não confundir com capacidade de atendimento** *(esclarecido em 16/09/2026)*. No fixo
> ela é **derivada** dos profissionais `ATENDE` disponíveis em cada instante (3.5.5.1,
> §10.8 D2); no móvel é **declarada** em `vagas` (3.5.5.3).
 
#### 3.5.3 Como o fornecedor **fixo** declara a disponibilidade
 
```
RegraDisponibilidade   fornecedor_id,
                       profissional_id   ← NULO = horário da loja · preenchido só via Admin no MVP
                       dia_semana, hora_inicio, hora_fim
 
Bloqueio               fornecedor_id, profissional_id (nullable),
                       inicio, fim, motivo
```
 
> ✅ **Como o cálculo lê as duas tabelas** — *16/09/2026, §10.8 D2*
>
> - Profissional **com** regras próprias (`profissional_id` preenchido): valem **só** as dele.
> - Profissional **sem** regras próprias: vale o horário da loja (`profissional_id` nulo).
> - Nos dois casos, descontam-se os `Bloqueio` do profissional e os da loja inteira.
>
> A tela do MVP só grava regra da loja; regra por profissional entra pelo Django Admin quando
> precisar. **O cálculo já respeita as duas** — é o que impede o sistema de vender o horário
> de quem trabalha meio período. **`Bloqueio` cobre ausência pontual; jornada fixa é regra,
> não bloqueio repetido.**
 
> ⚠️ **No fornecedor móvel quem faz esse papel é a `ParadaMovel`** — 3.5.5.1.
 
**⚠️ "Fechar agenda" são duas operações distintas:**
 
| Operação | Quando | O que acontece |
|---|---|---|
| **Fechar horário livre** | não há reserva | simples, sem efeito colateral |
| **Fechar o dia** | há reservas | `cancelamentos.md` §5.1 — motivo, notificação, remarcação, **estorno integral** |
 
**A primeira nunca pode apagar um horário reservado** — invariante *"agenda livre, reserva
travada"*.
 
#### 3.5.4 Taxi dog: viagem, veículo e motorista
 
```
Veiculo           fornecedor_id, apelido, placa, capacidade_pets
                  ← veículo de TRANSPORTE, só para fornecedor FIXO
ViagemTaxiDog     fornecedor_id, veiculo_id, motorista_id (Profissional com DIRIGE),
                  data, sentido (IDA | VOLTA), janela_inicio, janela_fim, ordem
ParadaTaxiDog     viagem_id, ordem, agendamento_id,
                  janela_inicio, janela_fim, [posicao ← nulo no MVP]
                  chegada_real, saida_real      ← 3.7.7
                  + tentativa de contato        ← registro (14/11, G63) — forma na construção
 
Fornecedor        + deslocamento_medio_minutos
                  + teto_tempo_fora_minutos      ← minutos absolutos (N8)
```
 
**O motorista é um `Profissional` com função `DIRIGE`** — a viagem **não consome slot de
atendimento de ninguém**. **Nome e placa vão na mensagem de chamada.**
 
⚠️ **`Veiculo` não é `Van`** — 3.9.2. ⚠️ **Ida e volta são um serviço só no MVP** — 8.18.

✅ **14/11/2026 — o taxi dog entra no piloto (onda 1)**, e o preço é escolha do fornecedor, em
**três estados** (§4.9): **não oferece** · **oferece com taxa** · **oferece incluso**. No
snapshot `taxi_dog` da `Reserva` (§3.6.2), **valor 0 significa incluso**; na tela aparece
**"Incluso"**, nunca "R$ 0,00" (§4.18). Continua **cobrado por reserva, não por pet**. A
política com tipo `FIXO | DISTANCIA` do §8.1 segue como preparação do step 2.
 
##### 3.5.4.1 ⚠️ O sistema calcula, não compõe
 
**Otimizador está fora do MVP.** Quem monta é o **fornecedor**; depois o sistema mostra a
espera **por pet**. **Nenhuma composição é bloqueada.**
 
##### 3.5.4.2 Teto de tempo fora de casa é **do fornecedor**, em **minutos absolutos**
 
O sistema **alerta — não bloqueia**. ✅ **N8 fechada em 07/09:** minutos absolutos, não
múltiplo da duração — `notificacoes.md` §5.6. Múltiplo muda de significado conforme o
serviço; o dono pensa em *"não quero pet fora mais de 4 horas"* (§4.21).

✅ **14/11/2026 — P5: na volta de 2+ pets, o teto conversa com a preferência do tutor**
(`multiplos-pets.md` §3.2.2). Em reserva com 2+ pets e taxi dog, o carrinho pergunta se, quando
um pet ficar pronto muito antes do outro, o tutor prefere **esperar e trazer juntos** (padrão)
ou **trazer cada um quando ficar pronto**. A preferência **só entra na conta se voltar juntos
estourar o teto de algum pet** — e entra na condição dos dois alertas da montagem (teto e P3):

| Situação | Resultado |
|---|---|
| Juntos **não** estoura o teto | voltam juntos; a preferência não entra em jogo. Separar gera o alerta P3 normal |
| Juntos estoura · tutor escolheu **"juntos"** | voltam juntos, com **alerta de teto** ao fornecedor |
| Juntos estoura · tutor escolheu **"separado"** | o fornecedor pode separar **sem o alerta P3** |

**Nada é bloqueado** (§4.19). A preferência é atributo da **`Reserva`** (a volta é da reserva,
não do pet) e aparece no painel de montagem das viagens.

> ⬜ **Pendência de modelagem — G58.** O campo não existe na `Reserva` (§3.6.2); entra na
> sessão do taxi dog (`multiplos-pets.md` §3.2 · `CLAUDE.md`, "Taxi dog").
 
##### 3.5.4.3 O tutor vê a previsão de retorno
 
> Busca entre 13h30 e 13h40 · Previsão de retorno: **por volta das 16h30**
 
##### 3.5.4.4 Área de atendimento do taxi dog ≠ área de busca
 
Fora das regiões declaradas (3.8.3), a opção não aparece no carrinho — **o pet shop
continua aparecendo na busca**.

> ✅ **Revisto em 14/11/2026:** para endereço fora do bairro atendido, o carrinho **mostra o
> estado correspondente** (*"Taxi dog fora do seu bairro"*) em vez de esconder a opção
> (§17.11.2).
 
##### 3.5.4.5 Deslocamento: um número, depois vários
 
**Um tempo médio por fornecedor** no MVP; refinado **por região** com dado real (G12).

> ✅ **`Fornecedor.deslocamento_medio_minutos` vale também para o móvel** *(14/11/2026)*. Esta
> seção o previa só para o taxi dog. No móvel ele é a **medição** que confirma "trânsito" no
> aviso de atraso: `agora − conclusão do atendimento anterior da mesma van` acima dele
> (`notificacoes.md` §6.4). ~~**Se o campo ainda não existe no código, é campo novo** —
> migration de coluna nova, que passa pela lista de parada (orquestração §10).~~
>
> ✅ **Corrigido em 15/11/2026:** o campo **já existe** (`fornecedores/models.py`, migration
> `fornecedores/0001`; `docs/status.md` §8) — **não há migration**. O que falta é valer para o
> móvel: o comentário diz *"só relevante para FIXO"*, o `clean` não o exige no móvel e o seed só
> o preenche em lojas fixas. Fila: **T-004** (seed) e **T-026** (comentário e `clean`).
 
#### 3.5.5 Fornecedor móvel: a vaga é a disponibilidade ✅ *fechado em 30/08/2026*
 
```
ParadaMovel   fornecedor_id
              regiao_id                     ← ONDE (cidade no MVP, 3.8.2)
              data
              horario_inicio                ← o horário da vaga
              vagas                         ← QUANTOS atendimentos simultâneos ali
              origem_padrao_id              ← qual linha do roteiro semanal gerou
```
 
> ⚠️ **Não existe `van_id` na parada.** A van entra no `Agendamento` — 3.5.5.4.
>
> ✅ **Revisto em 14/11/2026 — a parada pode nomear vans, opcionalmente** (3.5.5.2). Continua
> sem `van_id`: a escolha mora numa tabela de ligação (3.5.5.10), e **a van do atendimento
> continua no `Agendamento`**.
 
**✅ Modelo A — o roteiro é publicado antes.**
 
O dono **já sabe** onde ficar em cada dia da semana — é conhecimento de anos, e é ele quem
otimiza a rota. O sistema **publica a decisão dele** (§4.21).
 
```
o dono declara     "segunda, São Bernardo, 15h — 3 horários"
o cliente vê       três horários de 15h em São Bernardo
o sistema atribui  qual van atende cada pet
```
 
**Modelo B (demanda livre, rota depois) foi descartado** — resolveria um problema que o
operador real não tem.
 
##### 3.5.5.1 ⚠️ No móvel, a vaga **substitui** a `RegraDisponibilidade`
 
| | Fixo | Móvel |
|---|---|---|
| Disponibilidade | `RegraDisponibilidade` por dia da semana | **`ParadaMovel`** |
| Onde | endereço fixo | a `regiao_id` da vaga |
| Capacidade | **derivada** dos profissionais disponíveis e da duração (3.4.3, §10.8 D2) | **declarada** — `vagas` (3.5.5.3) |
| Recurso que o cliente não escolhe | profissional | **van** |
 
**Não declarou vaga num dia? Não há agenda nesse dia.** Um mecanismo a menos.
 
##### 3.5.5.2 ⚠️ Ele declara **vaga**, não van
 
**A declaração é `região + horário + quantas vagas`.** Como a van atende **um pet por vez**
(3.9.2), o sistema deduz: **3 vagas às 15h = 3 vans ali às 15h**.
 
**É idêntico ao fornecedor fixo**, que abre "4 horários às 15h" sem nomear os banhistas.
 
> ⚠️ **A versão de 29/08 (`ParadaMovel.van_id`) estava errada** e foi revertida — o operador
> real não quer prender a van ao declarar.

> ✅ **Revisto em 14/11/2026 (telas da E4) — ele *pode* escolher a van, e não é obrigado.** Ao
> declarar uma vaga (no roteiro, `PadraoParadaMovel`, ou num dia, `ParadaMovel`), o dono pode
> escolher vans — **opcional, até o número de vagas**. Sem escolha = **"Qualquer van"**, e o
> sistema atribui como hoje (§10.8 D1). O caso real: a van que já vai estar naquela cidade.
>
> - **A escolha é preferência de rota, não contrato com o tutor.** O tutor **nunca vê a van**
>   (3.5.5.4) — exceção mantida: no taxi dog ele recebe **motorista e placa** (3.5.4), que é
>   outro veículo.
> - **O que a revisão de 30/08 recusou continua recusado:** a vaga **não exige** van, e o
>   cliente nunca escolhe nem vê. O que entrou é o dono **poder declarar** a rota que já tem na
>   cabeça (§4.21).
> - **Trava na declaração** (3.5.5.6): a van escolhida não pode estar em **duas paradas ativas
>   que se sobrepõem** (`[início, início + duracao_vaga)`) nem ter **atendimento ativo** nesse
>   intervalo em outra parada. **Diminuir `vagas` abaixo do número de vans escolhidas é
>   recusado.** Texto: *"A Van 2 já está em Santo André das 17h às 18h30. Escolha outra van ou
>   deixe 'Qualquer van'."*
> - **Van escolhida ocupada na hora da reserva → vai para outra van livre.** O tutor **não é
>   recusado**; o painel mostra *"Previsto: Van X · Foi: Van Y"* (3.5.5.4, G59).
> - **Remanejo no dia continua livre** (§10.10 item 4).
> - **Tela:** *"Qual van vai? · opcional"* na declaração e a etiqueta da van no cartão da grade
>   (`marca-identidade.md` §7.3).
 
##### 3.5.5.3 ⚠️ A vaga é **declarada**, não derivada
 
**No móvel existe deslocamento entre clientes, e o sistema não o enxerga.** Derivar
prometeria 6 vagas onde cabem 3.
 
```
FIXO      capacidade DERIVADA    o sistema enxerga todo o tempo que ela consome
MOVEL     capacidade DECLARADA   falta o deslocamento entre clientes
```
 
Regra geral em **§4.22**.
 
##### 3.5.5.4 A van entra no agendamento, não na vaga
 
```
Agendamento.van_id   ← atribuída pelo sistema · NULO só em fornecedor FIXO
```
 
Três coisas dependem disso: **a trava de sobreposição** (§10.2), **o relatório de custo por
van** (3.9.3) e **o remanejo**.
 
> ⚠️ **O cliente nunca vê a van.**

✅ **14/11/2026 — van escolhida ≠ van atribuída.** A escolha da vaga (3.5.5.2) é a **previsão**;
`Agendamento.van_id` é **a que foi**. Quando divergem — a escolhida estava ocupada na hora da
reserva, ou o dono remanejou —, o painel mostra *"Previsto: Van X · Foi: Van Y"*. **O
`Agendamento` não muda**: o relatório de custo por van (3.9.3) continua lendo `van_id`. O piloto
mede quanto diverge e por quê — **G59**, junto do G28.
 
##### 3.5.5.5 Declaração em lote — sexta ocorrência de §4.14
 
**Padrão semanal gera as instâncias** para o horizonte rolante. **O dado continua sendo a
vaga concreta.** Editar uma semana não mexe nas outras.
 
⚠️ **A geração precisa de alarme** — se parar, o horizonte encolhe em silêncio e o cliente
vê *"sem horários"* em vez de erro. §4.23.1, caso 4.
 
##### 3.5.5.6 ⚠️ O teto: vagas simultâneas ≤ vans ativas
 
```
para qualquer instante t:
    Σ vagas das paradas ativas que cobrem t   ≤   nº de vans ativas do fornecedor
```
 
**Bloqueio na declaração**, não alerta: quem paga o erro é **o cliente que agendou e fica
sem van**.
 
⚠️ **Não é exclusion constraint** — é soma entre linhas. Vai na camada de serviço (§4.19).
⚠️ **Requer `duracao_vaga_minutos`** no fornecedor móvel, e que ele **cadastre as vans**.
 
✅ **Concorrência do teto** — *16/09/2026, §10.8 D3.* Todo caminho que altera um dos lados da
desigualdade faz `SELECT … FOR UPDATE` na linha do `Fornecedor` antes de conferir: **criar ou
editar `ParadaMovel`**, **gerar o horizonte** (worker) e ⚠️ **desativar uma `Van`** — o
número de vans cai e o teto seria violado em silêncio.
 
✅ **E a parada tem o próprio teto** — *§10.8 D3b:* agendamentos ativos numa `ParadaMovel` ≤
`vagas`. A reserva faz `SELECT … FOR UPDATE` na parada antes de contar.

✅ **E a van escolhida tem a própria trava** — *14/11/2026, 3.5.5.2.* Conferida em
`conferir_parada`, **sob o mesmo `FOR UPDATE` no `Fornecedor`** do teto: a van escolhida não
está em outra parada ativa sobreposta, nem tem atendimento ativo no intervalo em outra parada;
e `vagas` ≥ nº de vans escolhidas. **Sem exclusion constraint na tabela de ligação** — a
sobreposição depende da `duracao_vaga` do fornecedor e do horário da parada, que não moram na
ligação (§4.19, camada de serviço).
 
##### 3.5.5.7 A granularidade da região é o controle de rota — **e no MVP é a cidade**
 
Declarar **a cidade** aceita qualquer endereço dela; declarar **o bairro** aperta a rota.
 
**✅ No piloto a vaga é por CIDADE.** A curadoria do MVP é só de cidade; bairro fica no
modelo e entra na **onda 2**, junto com taxi dog e distância (G19, G27).

> ✅ **Revisto em 14/11/2026: a curadoria de `Regiao` tipo `BAIRRO` é antes do piloto (G55)**
> — o taxi dog entrou na onda 1 e o cartão da busca mostra o bairro (§3.8.6). Esta decisão
> não muda a vaga do móvel, que segue declarada por cidade.
 
##### 3.5.5.8 Móvel que cobre a região mas não tem vaga aberta
 
**Aparece na busca, com a próxima data disponível** — *"vai até você · próxima vaga: terça,
14h"*. É §4.18.
 
| | `AtendimentoRegiao` | `ParadaMovel` |
|---|---|---|
| Responde | *"eu atendo essa região?"* | *"quando eu estou lá, e quantos cabem?"* |
| Declarado | uma vez, no cadastro | toda semana, em lote |
| Usado em | **busca** | **agenda** |
 
##### 3.5.5.9 Decisões de construção da E2.3 — *16/09/2026*
 
- `PadraoParadaMovel` (roteiro semanal) nasce na E2.3 só como model; o gerador do horizonte
  e o alerta de horizonte curto são E4. **O teto não é conferido no padrão** — é conferido em
  cada parada gerada, com o lock. UNIQUE (fornecedor, regiao, dia_semana, horario_inicio):
  duas linhas iguais gerariam duas paradas que colidem.
- `Fornecedor.duracao_vaga_minutos`: anulável no banco, CHECK de grade (> 0, múltiplo de
  30); obrigatório para MOVEL na validação.
- `ParadaMovel.ativa` + UNIQUE (fornecedor, regiao, data, horario_inicio).
- O teto trata cada parada como [início, início + duracao_vaga) e soma as vagas das paradas
  ativas que se sobrepõem (3.5.5.6).
- Diminuir `vagas` abaixo do já reservado → erro. Desativar `Van` com agendamento futuro
  ativo → erro ("remaneje antes"); o remanejo é E2.5 (§10.9 G).
- **Parada com agendamento em `STATUS_ATIVOS`:** `horario_inicio`, `data`, `regiao` e
  `ativa=False` são recusados ("remarque ou cancele antes") — "agenda livre, reserva travada"
  (3.5.3). Só `vagas` muda: para cima respeitando o teto, para baixo até o reservado. Sem
  reserva, tudo menos o `fornecedor` é editável.
- O Admin da `ParadaMovel` salva pelo serviço, com o lock do teto. **O da `Van` também:**
  `ativa` True→False passa por `desativar_van` — o Admin não contorna a D3.
- `vagas_livres_movel(fornecedor, regiao, data)` é leitura sem lock: só parada com vaga
  restante **e** van livre, vans por ordem de cadastro (D1). Quem garante é a E2.4, com o
  `FOR UPDATE` da parada (D3b).
  ✅ **Revisto em 14/11/2026:** devolve as vans **na ordem de preferência do 3.5.5.10**, não
  mais por ordem de cadastro.

##### 3.5.5.10 Van escolhida na vaga — desenho técnico ✅ *decidido em 14/11/2026 · implementação na fila (L23, E4)*

```
ParadaMovelVan         parada (FK) · van (FK, PROTECT) · UNIQUE (parada, van)
PadraoParadaMovelVan   padrao (FK) · van (FK, PROTECT) · UNIQUE (padrao, van)
```

- **Vazio = "Qualquer van".** Sem backfill — toda parada existente nasce "Qualquer van". **O
  `Agendamento` não muda.** Nº de linhas ≤ `vagas`, conferido no serviço.
- **Trava na declaração:** em `conferir_parada`, sob o `FOR UPDATE` no `Fornecedor` do teto
  (3.5.5.6). Sem exclusion constraint na ligação.
- **`criar_reserva` em duas fases.** **(1) Plano, sem lock:** ordem de preferência das vans —
  **as escolhidas desta parada → as livres não escolhidas em parada sobreposta → as escolhidas
  de outra parada**. **(2) Execução:** trava as vans em ordem `(inicio, id)` (D4) e insere com o
  `SET CONSTRAINTS ALL IMMEDIATE` de sempre (§10.9); candidato que falha cai pelo **savepoint**
  e o próximo é tentado; `DeadlockDetected` vira a mensagem do §10.6.
- **Multi-pet em sequência** (§10.9 F): o pet seguinte **prefere a van que já está no
  endereço**, se livre, **mesmo que a vaga seguinte tenha outra van escolhida** — não faz sentido
  trocar de van na porta do mesmo tutor.
- **`vagas_livres_movel`** devolve as vans nessa mesma ordem.
- **`desativar_van`:** com **atendimento futuro**, recusa como hoje (3.5.5.9). Com **só
  escolhas futuras**, tira a van das paradas e dos padrões futuros — que viram "Qualquer van" — e
  **informa** o dono.
- **Gerador do horizonte** (3.5.5.5): copia as escolhas do padrão para a parada. Se a van não
  puder (sobreposição, van inativa), **a parada nasce sem aquela escolha** e o painel mostra um
  alerta. **A geração nunca falha por causa disso** — parar o gerador encolheria o horizonte em
  silêncio (§4.23.1, caso 4).
 
#### 3.5.6 ⚠️ No MVP o cliente escolhe o **horário**, não o recurso
 
> ✅ **Confirmado em 14/11/2026** — o cliente escolhe o horário e o sistema atribui o
> profissional (fixo) ou a van (móvel). A escolha de profissional segue no **step 2** (§8.11).
 
```
MVP:      pet  →  serviços  →  horário          (o sistema atribui o recurso)
Step 2:   escolha e preferência de profissional (8.11)
```
 
- **`Agendamento.profissional` continua existindo** — muda **quem preenche**.
- **O fornecedor pode remanejar no painel.**
- **O multi-pet paralelo fica mais simples** (`multiplos-pets.md` §3.1).
- ✅ **O recurso é atribuído na criação**, com o agendamento já em `AGUARDANDO_PAGAMENTO` —
  nunca depois do pagamento. É o que faz a constraint de §10.2 travar o slot durante a
  janela de 20 min. **Regra de escolha: o primeiro recurso livre, por ordem de cadastro.**
  *16/09/2026, §10.8 D1.* No móvel, desde **14/11/2026**, a ordem é a de preferência do
  3.5.5.10 (vans escolhidas na vaga primeiro).
> ⚠️ **`Agendamento.van_id` é para o móvel o que `profissional` é para o fixo** — mesmo
> papel, mesma trava, mesma tela de remanejo.
 
#### 3.5.7 Antecedência mínima e máxima
 
```
mínima, sem taxi dog:  30 min
mínima, com taxi dog:  30 min + deslocamento_medio do fornecedor
máxima:                1 mês   (sem recorrência)
```
 
**⚠️ Amarrada ao gateway:** 1 mês + até 10 dias de repasse = **até ~40 dias de retenção**
(G17). **E define o horizonte de geração das vagas** (3.5.5.5).
 
### 3.6 `Reserva`, `Agendamento` e itens ✅ *fechado em 26/08 · revisto até 30/08*
 
#### 3.6.1 O princípio: o catálogo é presente, o agendamento é passado
 
**A reserva já paga não pode mudar junto com o catálogo.** Se a tela recalcular o histórico
na tabela vigente, o comprovante mente — e é ele que vira prova numa contestação.
 
**Passado não se recalcula.** É §4.7.
 
#### 3.6.2 Três níveis
 
```
Reserva                    ← o dinheiro e a ida
  uuid, fornecedor, cliente, criada_em
  endereco_snapshot              ← ver 3.6.10
  valor_total_centavos           snapshot
  comissao_percentual            snapshot
  taxi_dog                       bool + valor_centavos snapshot   ← por RESERVA
                                 ← valor 0 = incluso (14/11, §3.5.4)
  originada_de                   FK → Reserva, NULO   ← a reserva da qual esta nasceu
                                 (14/11, G63 — genérica, não só taxi dog)
  pagamento_id                   referência no gateway
  status_pagamento               PENDENTE | PAGO | ESTORNADO_PARCIAL | ESTORNADO
  serie_id                       ← nulo (recorrência, 8.5)
 
  └── Agendamento            ← um por pet
        uuid, reserva_id, pet
        profissional                       ← NULO em fornecedor MOVEL
        van_id                             ← NULO em fornecedor FIXO   (3.5.5.4)
                                           ← exatamente um dos dois (§10.2, CHECK)
        inicio, fim                        ← O COMBINADO — congelado (3.6.9)
        inicio_previsto, fim_previsto      ← o que a fila calcula agora (3.6.9)
        parada_movel_id                    ← NULO exceto em fornecedor MOVEL
        ordem_fila
        status · confirmacao               ver 3.7
        valor_centavos                     snapshot
        porte, pelagem, peso_kg            snapshot do pet naquele dia
        condicoes_aplicadas + minutos      snapshot
        buffer_minutos                     snapshot
        observacao_atendimento · registro_tecnico
 
        └── ItemAgendamento    ← uma linha por serviço
              servico_id             FK — para relatório e para "repetir"
              nome · preco_centavos · duracao_minutos · modo    snapshot
```
 
**A regra do snapshot: guarda-se o resultado e mantém-se a FK.**
 
> ⚠️ **`profissional` e `van_id` são o mesmo papel em tipos diferentes de fornecedor.** Um
> é nulo quando o outro está preenchido.
 
##### ✅ O que a E3.2b construiu — *23/09/2026*
 
**Construído:** `ItemAgendamento` inteiro e os seis campos de snapshot do `Agendamento` —
`valor_centavos`, `porte`, `pelagem`, `peso_kg`, `condicoes_aplicadas`, `buffer_minutos`.
Quem grava é `criar_reserva`, **a partir da `Composicao`** (§3.4.9) e nunca re-derivando do
`Pet` ao vivo: entre compor e inserir o tutor pode editar o peso, e o que vale é o que
decidiu o preço (§4.7).
 
- **Os seis são `NOT NULL` e não têm default** — snapshot que nasce vazio por esquecimento
  é falha silenciosa (§4.23). Sem default, quem esquecer leva `IntegrityError`.
- **`condicoes_aplicadas` é lista de `{slug, acrescimo_minutos}`, não FK para
  `CondicaoPet`**: o acréscimo é o do fornecedor **naquele dia**, e `IDOSO` é derivado na
  data do atendimento (R4). Nada disso sobrevive numa FK ao dado vivo.
- **`ItemAgendamento` é `ModeloImutavel`** — a única porta de escrita é `criar_reserva`, e
  o Admin é só leitura (inline sem add/change/delete).
- **A invariante `(modo = 'INCLUSO') = (preco_centavos = 0)` é CHECK no banco** (§3.4.9,
  §4.19), junto com `modo IN (COBRADO, INCLUSO)`, `duracao_minutos > 0` e
  `UNIQUE (agendamento, servico)`. `NAO_OFERECE` bate **duas** vezes: no CHECK e no
  `varchar(7)` da coluna.
- **`valor_centavos = Σ itens.preco_centavos` fica na camada de serviço**, não no banco —
  cruza duas tabelas, então é §4.19 linha 2, com teste em cima.
- **A migration entrou sem backfill** porque `agendamentos_agendamento` estava **vazia em
  produção**, conferido no Neon antes de gerar. Fora dessa condição, `NOT NULL` novo exige
  backfill (skill `migration-segura`).
 
**Continua fora:** os agregados de dinheiro e o `status_pagamento` da `Reserva` (E5, §14) ·
`ordem_fila` (E4) · `observacao_atendimento` e `registro_tecnico`. *(O `endereco_snapshot`
entrou na E3.x3, logo abaixo.)*
 
> ⬜ **Adiado, e é adiamento registrado, não esquecimento:** o **trigger append-only no
> `ItemAgendamento`**, quando existir caminho de escrita — ajuste de valor, step 2 (§8.4).
> Hoje não há o que ele barre, e o trigger do §10.10, decisão 1 é o molde pronto.

##### ✅ O que a E3.x3 construiu: o endereço do atendimento — *24/09/2026*

Lacuna achada pelo aceite da E3 (`tests/test_aceite_e3.py`): a reserva do móvel nascia sem
dizer aonde a van vai.

**Construído:** o `endereco_snapshot` da `Reserva` são **seis colunas** — `endereco_cep`,
`endereco_logradouro`, `endereco_numero`, `endereco_complemento`, `endereco_bairro_texto` e
`endereco_regiao` (FK `Regiao`, `PROTECT`) —, todas anuláveis. O prefixo segue
`Fornecedor.endereco_*`. `criar_reserva(..., endereco=)` recebe o `Endereco` do tutor e
**copia** as seis a partir da **mesma instância que conferiu**, nunca relendo a linha — pelo
mesmo motivo de a composição não reler o `Pet` (§3.4.9).

- **Obrigatório no móvel; proibido no fixo sem taxi dog.** No fixo, endereço recebido é
  `ValueError` (erro de programação): ninguém vai até o cliente, e não se guarda dado
  pessoal à toa (§16.3).
- **O endereço é do tutor da reserva e cai na região da parada de TODOS os pets** — a
  própria cidade ou um bairro filho dela, a mesma regra da busca (§3.8.3). Endereço sem
  região (CEP fora das curadas) não cai em lugar nenhum. Tudo isso roda **antes do primeiro
  `FOR UPDATE`** e é `ReservaInvalida` com mensagem pronta.
- **A região é reconferida sob o lock**, no mesmo passo que reconfere a antecedência:
  `editar_parada` troca a `regiao` de uma parada sem reserva, e entre a validação e o
  `FOR UPDATE` a van poderia ser mandada a um endereço fora da vaga sem nada estourar
  (§4.23).
- **CHECK `reserva_endereco_inteiro_ou_nenhum`** (§4.19): os seis nulos, ou os seis
  preenchidos com CEP, logradouro e número não vazios. Complemento e bairro podem ser `''`
  — o ViaCEP devolve bairro vazio. *"Obrigatório no móvel"* cruza com `fornecedor.tipo` e
  mora no serviço; o banco guarda só o "inteiro ou nenhum".

> ⚠️ **Sem FK para `Endereco` — exceção deliberada à regra do snapshot** ("guarda-se o
> resultado e mantém-se a FK", acima). A FK do snapshot serve para "de quem é" e para
> relatório; aqui o "de quem é" já está em `cliente`, e uma FK para a linha viva seria um
> **segundo caminho até o dado mais sensível do sistema** (§16.3), que a anonimização da E7
> teria de seguir (§16.4). Sem ela, o tutor apaga a própria casa sem nada o segurar, e a ida
> de três meses atrás continua verdadeira.

> ⬜ **Adiado, registrado em 24/09/2026:** o ramo **taxi dog** do §3.6.10. A `Reserva` ainda
> não tem o campo `taxi_dog` (onda 2 — **onda 1 desde 14/11/2026**, §3.5.4); quando ele entrar, o fixo com taxi dog passa a exigir
> endereço pela mesma porta (`_validar_endereco`). Contra qual região o endereço confere ali —
> a área do taxi dog (§3.8.3) — é decisão da sessão do taxi dog, não desta.
 
##### ✅ O que a E3.x4 construiu: a observação do atendimento e o que o carrinho vende — *29/09/2026*

Lacuna achada ao planejar a E3.5 (§17): a caixa de observação do carrinho
(`catalogo-servicos.md` §6.2) não tinha onde gravar, *"o pedido da última vez"* não tinha
consulta, e o carrinho não tinha a lista do que o fornecedor oferece para aquele pet. Entrou
**antes** das telas, para elas não inventarem regra de domínio (§17.3).

**Construído:**

- **`Agendamento.observacao_atendimento`** — `TextField(blank=True, default="")`, uma por
  pet. Migration `0009`: um `AddField`, sem backfill e sem tocar dado (o `NOT NULL` sobe
  com o default). O Django larga o `DEFAULT` logo depois, então **`INSERT` cru que
  enumera colunas passa a preencher** (como já era com `confirmacao`).
  ⚠️ **É o único campo do snapshot com default, de propósito:** vazio é resposta legítima
  (a maioria dos banhos não tem instrução) — nos seis campos do §3.6.2 vazio é esquecimento.
- **`ItemFixo`/`ItemMovel` ganham `observacao: str = ""`**, e `criar_reserva` grava o texto
  **sem as bordas** — o mesmo `strip()` que confere o limite (`_observacao_do`).
- **`OBSERVACAO_MAX_CARACTERES = 500`** em `nucleo/parametros.py` (§4.12). A recusa é
  `ReservaInvalida` com mensagem pronta (*"A observação de Thor tem 501 caracteres; o máximo é
  500."*), **antes de qualquer lock** e **sem CHECK no banco** — regra de entrada (§4.19), e
  o limite é parâmetro. O teste da borda: 500 passa, 501 recusa.
- **`ultima_observacao(pet)`** — a mais recente **com texto**, de **qualquer status** (inclusive
  `EXPIRADO`) e **qualquer fornecedor**; `""` sem histórico. Sem `.para(membro)`: é fluxo do
  cliente, e conferir que o pet é do cliente logado é da view.
- **`catalogo.services.celulas_oferecidas(pet)` e `servicos_oferecidos(fornecedor, pet)`** — a
  regra do que se pode vender a um pet num lugar só: célula do porte e da pelagem dele, de
  item **ativo**, em modo `COBRADO`/`INCLUSO`, de serviço **ativo e não bloqueado** (§5.7).
  **A busca passou a ler a mesma regra** (`busca._tem_celula_para`): o pet shop só aparece
  na lista se o carrinho tem o que vender nele.
- **Admin:** o campo entra em `CAMPOS_DO_AGENDAMENTO` e fica **readonly**. Como `save_model`
  só chama `remanejar`, um campo editável ali seria edição que some em silêncio (§4.23).

> ⚠️ **A busca com pet mudou em dois casos de borda.** Fornecedor cuja **única** célula é de
> serviço **bloqueado** (§5.7) — só existe se alguém a criou à mão, porque `gerar_matriz` já
> pula os bloqueados — ou de serviço **desativado pela plataforma** **sai da lista**. Antes
> ele aparecia e não tinha nada para vender. É o efeito pedido, e os dois casos têm teste
> com controle positivo.

#### 3.6.3 Congela-se linha a linha, não só o total
 
Congelar só o total quebra quatro coisas: **comprovante**, **contestação**, **relatório por
serviço** e **"repetir o último atendimento"**.
 
#### 3.6.4 Decisões de posicionamento
 
| Campo | Onde mora | Por quê |
|---|---|---|
| **Fornecedor** | `Reserva` | uma reserva é **uma ida a um pet shop só** |
| **Taxi dog** | `Reserva` | é **uma ida**, não um por pet |
| **Endereço** | `Reserva` | snapshot, 3.6.10 |
| **Status de serviço** | `Agendamento` | um pet pode ser cancelado e o outro não |
| **Snapshot do pet** | `Agendamento` | responde *"por que custou R$ 90 se hoje custa R$ 120?"* |
| **Vaga e ordem na fila** | `Agendamento` | é por pet |
| **Van** | `Agendamento` | é o recurso que executa (3.5.5.4) |
| **Dinheiro** | `MovimentoFinanceiro` | §14.2 — nível próprio, append-only |
 
#### 3.6.5 Pagamento: captura imediata, no ato do agendamento
 
**Pix e cartão iguais.** A pré-autorização foi descartada: a janela não cobre 1 mês,
**Pix não tem pré-autorização**, e a falha chegaria na véspera com o slot reservado.
 
E o principal: **a escada de retenção só funciona porque a plataforma já tem o dinheiro.**

> ✅ **Revisto em 15/11/2026 — no MVP, Pix direto ao fornecedor, antecipado.** A plataforma não
> toca no dinheiro e **não há gateway**. O tutor paga pela chave Pix do pet shop (3.9.1) e o
> **fornecedor confirma na agenda do dia** — *"Recebi o Pix"* (3.7.3). O seletor mostra cartão,
> Apple Pay e Google Pay **desabilitados, com "Em breve"**. A captura imediata acima, Pix e
> cartão, **vale para o step 2**, com o gateway. **A escada de retenção continua sendo a regra e
> aparece nas telas** — no MVP quem aplica é o fornecedor, fora da plataforma (§6).
>
> ✅ **Revisto em 19/11/2026 — o Pix do MVP tem 20 minutos**, o mesmo prazo do gateway no step 2:
> sem *"Recebi o Pix"* nesse prazo, a reserva expira sozinha (3.7.3; `docs/mocks/telas.md`,
> pergunta 12). A devolução, quando houver, é **pelo pet shop, pelo Pix, em até 24 horas** (§6).
 
#### 3.6.6 A janela de ajuste é o período de retenção
 
```
1. captura → subconta do fornecedor no gateway, RETIDO
2. ←── janela de ajuste: qualquer mudança é uma ordem via API ──→
3. conclusão → 24h úteis de contestação → repasse na segunda
4. depois do repasse: vira negociação manual
```

> ✅ **Revisto em 15/11/2026: step 2.** Sem gateway no MVP não há subconta, retenção nem
> repasse — o dinheiro já está com o fornecedor. Esta janela, o split (3.6.7) e o repasse voltam
> com o gateway.
 
#### 3.6.7 ⚠️ O split é **recalculado**, não estornado parcialmente
 
Numa reserva de R$ 290 com 10%, **cartão** (taxa R$ 9,16, absorvida pelo fornecedor —
§14.1):
 
| Situação | Cliente | Fornecedor | Pet Hub | Gateway |
|---|---|---|---|---|
| Atendimento normal | — | R$ 251,84 | R$ 29,00 | R$ 9,16 |
| Cancela ou remarca com +4h | R$ 290,00 | — | **−R$ 9,16** | R$ 9,16 |
| Remarca com −4h (MVP) | — | — | — | — *(nada se move)* |
| Cancela com −4h (25%) | R$ 217,50 | R$ 63,34 | R$ 0 | R$ 9,16 |
| Não compareceu (50%) | R$ 145,00 | R$ 135,84 | R$ 0 | R$ 9,16 |
| Fornecedor cancelou · recusa por atraso | R$ 290,00 | — | **−R$ 9,16** | R$ 9,16 |
 
> ⚠️ **Onde a plataforma aparece negativa, é a regra de §14.1 funcionando:** se ninguém
> retém, a taxa é dela. **O fornecedor nunca fica negativo.**
 
#### 3.6.8 O que a janela **não** resolve
 
- **A taxa do gateway não volta** no estorno — quem a absorve está em §14.1.
- **O estorno no cartão demora** — até dois ciclos de fatura. Vira texto de template.
- **Estorno parcial precisa existir no gateway** (§9.3).
#### 3.6.9 ⚠️ O combinado e o previsto são campos diferentes — *27/08/2026*
 
```
inicio / fim                       o que foi PROMETIDO ao cliente
inicio_previsto / fim_previsto     o que a fila calcula AGORA
```
 
Se o deslize sobrescrevesse `inicio`, **o horário original deixaria de existir** — e o
atraso é medido contra ele. Seria o sapo na panela pela porta dos fundos.
 
| Campo | Quem escreve | Muda quando |
|---|---|---|
| `inicio` / `fim` | o agendamento e a **remarcação** | só por ato explícito |
| `inicio_previsto` / `fim_previsto` | o motor da fila | sempre que a operação desliza |
 
**O atraso mede contra `inicio`. A tela mostra `inicio_previsto`.** E a exclusion constraint
vale sobre `inicio`/`fim`.
 
#### 3.6.10 ⚠️ Quando o endereço é obrigatório
 
```
endereço obrigatório  ⟺  reserva.taxi_dog = True
                          OU  fornecedor.tipo = MOVEL
```
 
E o snapshot vale nos dois casos (§4.7). ⚠️ **E o endereço precisa cair na `regiao_id` da
vaga escolhida** — com a vaga por cidade, é uma comparação de cidade.
 
### 3.7 Estados, histórico e origem ✅ *fechado em 26/08/2026*
 
#### 3.7.1 ⚠️ Status e confirmação são campos diferentes
 
```
Agendamento
  status        onde o atendimento está      (3.7.2)
  confirmacao   AGUARDANDO | CONFIRMADO | NAO_RESPONDEU
```
 
> **A confirmação é termômetro, não portão.** O caso que quebra é comum: **o cliente não
> responde e aparece normalmente.**
 
**`NAO_RESPONDEU` é materializado, não derivado.**
 
#### 3.7.2 A máquina de estados
 
```
AGUARDANDO_PAGAMENTO ──► AGENDADO ──► EM_ANDAMENTO ──► CONCLUIDO
         │                   │              │
         ▼                   ├──► CANCELADO │
     EXPIRADO                └──► NAO_COMPARECEU ◄─┘
```
 
**`NAO_COMPARECEU` não é `CANCELADO`** — consequência financeira própria.
 
#### 3.7.3 A janela de pagamento
 
```
AGUARDANDO_PAGAMENTO ──(webhook do gateway)──► AGENDADO
         └──(20 min sem pagamento)──────────► EXPIRADO
```
 
**20 minutos**, configurável. Na prática vale só para Pix.
 
⚠️ **Borda obrigatória:** webhook de pagamento sobre agendamento já `EXPIRADO` dispara
**estorno automático**.
 
⚠️ **Quem expira é o motor de tempo** (§10.4) — a constraint é literal e continuaria
bloqueando o slot.
 
⚠️⚠️ **E isso só funciona se o webhook chegar.** Se não chegar, o cliente pagou e o
agendamento expirou — **a solução é a reconciliação de §14.5.**

> ✅ **Revisto em 15/11/2026 — no MVP quem confirma é o fornecedor.**
>
> ```
> AGUARDANDO_PAGAMENTO ──("Recebi o Pix", fornecedor na agenda do dia)──► AGENDADO
>          └──("Cancelar por falta de pagamento", fornecedor)──────────► ?
> ```
>
> O **status e a origem** da segunda transição ficam para o **plan mode da T-017**. Webhook,
> **expiração automática de 20 min** e a borda do estorno automático vão para o **step 2**, com
> o gateway. Enquanto o fornecedor não confirma, a agenda mostra **"Pagamento pendente"**.
>
> ✅ ***18/11/2026, Thábata — a regra de produto das duas transições*** (o status e a origem
> técnicos continuam no plan mode da T-017):
>
> - **"Recebi o Pix"** pede confirmação **com o valor** (*"Recebeu este Pix?"*) e **não tem
>   desfazer**.
> - **"Cancelar por falta de pagamento"** existe **desde a criação da reserva, sem prazo**; pede
>   para conferir o extrato e oferece *"Ligar"*.
> - **Só o dono vê o valor e os dois botões.** O `OPERADOR` vê *"Pagamento pendente"* e
>   *"Ligar"* (§16.2).
> - **No cancelamento por falta de pagamento, o tutor vê** *"Reserva cancelada: o pet shop não
>   recebeu o Pix. Se você já pagou, fale com o {pet shop}"*, com o contato. **Não conta na
>   confiabilidade de nenhum dos lados, não tem retenção, e o horário volta a ficar livre.** Se o
>   tutor tinha pago, quem devolve é o pet shop (G65).
> - ⚠️ **Risco registrado, sem decisão:** a confirmação é manual — se o dono esquecer, o tutor que
>   pagou fica em *"Pagamento pendente"*. **Observar no teste com o Studio** (**G68**).
>
> ✅ **Revisto em 19/11/2026 — o Pix do MVP tem prazo de 20 minutos** (`docs/mocks/telas.md`,
> pergunta 12; revê o *"sem expiração automática"* de 15/11 e a pergunta 6(b) de 18/11):
>
> ```
> AGUARDANDO_PAGAMENTO ──("Recebi o Pix", dono, dentro dos 20 min)──► AGENDADO
>          ├──("Cancelar por falta de pagamento", dono, dentro dos 20 min)──► (T-017)
>          └──(20 min sem "Recebi o Pix", motor de tempo)──────────────────► EXPIRADO
> ```
>
> - **20 minutos, configurável** — o mesmo prazo do gateway no step 2. Quem expira é o **motor de
>   tempo** (§10.4, **T-067**), com `ator` e `origem` **`SISTEMA`** (3.7.4), e o horário volta a
>   ficar livre. A transição `AGUARDANDO_PAGAMENTO → EXPIRADO` já existe no código.
> - **Não há confirmação depois do prazo** (piloto controlado): *"Recebi o Pix"* sobre reserva
>   expirada é **recusado**.
> - ***"Cancelar por falta de pagamento"* vale desde a criação até a reserva expirar** — não mais
>   *"sem prazo"*.
> - **Reserva criada:** *"Pague até as {hora}"*, sem contagem regressiva (`checkout-pix.html`
>   R1–R5). **Agenda do dia:** o cartão pendente do **dono** mostra *"Pix de R$ X ainda não
>   confirmado · expira às {hora}"* e **sai da agenda quando expira**; o `OPERADOR` continua vendo
>   só *"Pagamento pendente"* e *"Ligar"* (§16.2).
> - **O tutor vê "Reserva expirada"** (selo *"Cancelada"*), com *"Agendar de novo"* e a rede de
>   segurança *"Se você já fez o Pix, fale com o {pet shop}."* (`checkout-pix.html` E1–E3). A
>   notificação é a mesma *"Reserva cancelada por falta de pagamento"* (`notificacoes.md` §10).
> - **O tutor que cancela antes de fazer o Pix não paga nada**, mesmo com menos de 4h
>   (`cancelamentos.md` §3; 3.7.4).
> - ⚠️ **Risco novo, sem decisão:** o tutor faz o Pix **depois** dos 20 min, a reserva já expirou e
>   quem devolve é o pet shop — **G71**, observar junto do G68.
 
#### 3.7.4 `origem` — o campo que decide dinheiro
 
| Situação | `ator` | `origem` | Dinheiro |
|---|---|---|---|
| Cancela ou remarca com +4h | CLIENTE | CLIENTE | 0% |
| Remarca com −4h | CLIENTE | CLIENTE | 0% no MVP — consome 1 das 2 |
| Cancela com −4h | CLIENTE | CLIENTE | retém 25% |
| Não compareceu | FORNECEDOR *(declarou)* | CLIENTE | retém 50% |
| Fornecedor fechou o dia | FORNECEDOR | FORNECEDOR | estorno integral |
| **Recusa por atraso** | **CLIENTE** | **FORNECEDOR** | **estorno integral** |
| Busca do taxi dog não realizada → remarca **sem** taxi dog *(14/11, G63)* | CLIENTE | CLIENTE | taxi dog retido · consome 1 das 2 |
| Busca do taxi dog não realizada → remarca **com** taxi dog *(14/11, G63)* | CLIENTE | CLIENTE | reserva encerra: taxi dog retido, serviços estornados · reserva nova |
| Busca não feita por culpa do pet shop *(14/11, G63)* | qualquer | **FORNECEDOR** | estorno integral |
| Cliente cancela por um **pedido de remarcação** — o dono mudou horário ou roteiro *(14/11, G61)* | CLIENTE | **`MUDANCA_AGENDA_FORNECEDOR`** | estorno integral |
| Cliente remarca por um **pedido de remarcação** *(14/11, G61)* | CLIENTE | **`MUDANCA_AGENDA_FORNECEDOR`** | 0% · **não consome** as 2 remarcações tardias |
| Pagamento expirou *(no MVP desde 19/11: o Pix sem "Recebi o Pix" em 20 min, 3.7.3)* | SISTEMA | SISTEMA | nada a estornar |
| Tutor cancela **antes de fazer o Pix** *(19/11, `docs/mocks/telas.md` pergunta 12)* | CLIENTE | CLIENTE | **sem custo, mesmo com −4h** — nada foi pago |
| Tutor informa que o **pet faleceu** *(19/11, pergunta 13 — 3.3)* | CLIENTE | CLIENTE | **sem retenção, mesmo com −4h**; Pix pago devolvido pelo pet shop em até 24 h |
| Admin decide contestação | ADMIN | PLATAFORMA | conforme a decisão |
 
**As métricas de confiabilidade são calculadas sobre `origem`, nunca sobre `ator`.**

> ✅ **Origem própria para a mudança de agenda do fornecedor** *(14/11/2026, G61)*. Quando o dono
> muda horário ou roteiro e o cliente cancela ou remarca pelo pedido de remarcação
> (`cancelamentos.md` §5.5), a origem **não é CLIENTE nem FORNECEDOR**: é
> `MUDANCA_AGENDA_FORNECEDOR` *(nome de trabalho)*. Estorno integral; **não conta na
> confiabilidade do fornecedor**; **aparece separada nos relatórios**; e a remarcação **não
> consome** as 2 remarcações tardias do cliente. O valor entra no enum `Origem` do código
> (`agendamentos/models/eventos.py`) na construção — **L26**.
 
#### 3.7.5 O log de eventos
 
```
AgendamentoEvento          append-only: nunca atualiza, nunca apaga
  agendamento_id, em, tipo, de_status, para_status
  ator_user_id, ator_tipo, origem, motivo, dados (JSONB)
```
 
**⚠️ `CANCELADO` e `REAGENDADO` gravam a antecedência calculada** — recomputar depois é
impossível.
 
**`ATRASO_INFORMADO`** *(14/11/2026)* — novo tipo de evento, com `dados = {motivo, minutos}`.
Grava **o que o cliente foi avisado**: `motivo` é uma das quatro variantes de texto
(`ANTERIOR_DEMOROU | TRANSITO | A_CAMINHO | GENERICO` — nomes indicativos, a tarefa fecha) e
`minutos` é o deslize informado. Vai no **agendamento para onde a van
está indo** — o que está sendo atrasado —, não no que acabou de ser concluído. Não muda
`status`, `origem` nem `inicio` (§3.6.9): só `inicio_previsto`.

> **Onde mora a declaração "Trânsito pesado hoje"** é decisão da **tarefa** (plan mode, com o
> código aberto), não desta seção: é **um registro por van e por data**, que desliga à
> meia-noite, **sem coluna nova em `Agendamento`**.
 
> **O dinheiro tem log próprio** — `MovimentoFinanceiro`, §14.2.
 
#### 3.7.6 Remarcação move, não recria
 
O mesmo `Agendamento` muda de `inicio`/`fim`/recurso, com evento `REAGENDADO`.
**O snapshot de preço não é recalculado.**
 
**No MVP, remarcação tardia não mexe em dinheiro nenhum** — o que a limita é o **teto de 2
por reserva** e o **horizonte de 30 dias**.
 
> ⬜ **E ela precisa reconferir a contiguidade da reserva** (G44, `multiplos-pets.md` §3.3):
> mover um pet é criar horário novo, e o horário novo não pode partir a reserva ao meio.
 
#### 3.7.7 Log para auditoria, coluna para cálculo
 
O que vai ser **computado em massa** vira **coluna**; o log guarda o **quem-fez-o-quê**.
 
### 3.8 Endereço e região ✅ *fechado em 27/08 · revisto em 31/08/2026*
 
#### 3.8.1 ⚠️ CEP entra como chave, nunca como régua de região
 
| Fato | Fonte |
|---|---|
| O sufixo do CEP identifica **um trecho de rua, de um lado só** | Correios |
| Um bairro pode ter **faixas não contíguas** — São Mateus/SP é `03900–03999` **e** `08300–08399` | tabelas de faixa |
| Um CEP pode cobrir **dois bairros** | leiaute DNE |
| O IPEA classifica precisão de CEP **abaixo de rua** | `geocodebr` |
 
**E bairro também não serve como chave:** o ViaCEP devolve `bairro: ""` em toda cidade sem
codificação por logradouro.
 
**Conclusão: a região é dado curado pela plataforma.**
 
#### 3.8.2 `Regiao` — dois níveis, curada pela plataforma
 
```
Regiao           id, nome, uf, tipo (CIDADE | BAIRRO), pai_id,
                 latitude, longitude       ← centroide (3.8.5)
                 ativa
RegiaoFaixaCep   regiao_id, cep_inicio, cep_fim
RegiaoApelido    regiao_id, nome     ← "Jd. Paulista" → Jardim Paulista
```
 
**Piloto: São Bernardo do Campo, Santo André e São Caetano do Sul (SP).** ✅ Semeadas pela
`regioes` 0002 (G19, fechado).
 
> ✅ **O nível `BAIRRO` existe no modelo mas não é usado na onda 1.** **O campo fica; o dado
> espera.**
>
> ✅ **Revisto em 14/11/2026: o dado não espera mais — curar `BAIRRO` antes do piloto (G55).**
> Taxi dog na onda 1 (§3.5.4) e bairro no cartão da busca (§3.8.6).
 
#### 3.8.3 O que cada tipo de fornecedor declara
 
```
AtendimentoRegiao   fornecedor_id, regiao_id,
                    tipo   TAXI_DOG | ATENDIMENTO_MOVEL
```
 
| Fornecedor | Declara |
|---|---|
| **Fixo** | endereço completo + **bairros** onde faz taxi dog *(onda 1 desde 14/11/2026 — antes, onda 2)* |
| **Móvel** | **cidades** que atende |
 
**⚠️ Cobertura ≠ agenda** (3.5.5.8).
 
#### 3.8.4 Endereço é entidade própria, e a reserva guarda snapshot
 
```
Endereco    cliente_id, cep, logradouro, numero, complemento,
            bairro_texto            ← texto, nunca FK
            regiao_id               ← derivada do CEP
            apelido, padrao
            latitude, longitude     ← NULOS no MVP
```

**Sem número, `S/N`** — *24/09/2026 (E3.x1)*. `numero` nunca é vazio: `criar_endereco`
recusa vazio ou só espaços com `NumeroObrigatorio`, e a mensagem orienta *"use S/N"*. O Admin
(o form do `Endereco` e o inline na tela do cliente) recusa pelo campo obrigatório, com a mesma
mensagem. Ainda não há serviço de edição, e hoje a única porta de edição é o Admin. Quando o
serviço existir, ele chama `validar_numero`.

**Sem CHECK no `Endereco`:** é regra de entrada com mensagem, não invariante catastrófica
(§4.19). O backstop no banco é o `reserva_endereco_inteiro_ou_nenhum`, que recusa `''` no
snapshot da reserva (§3.6.2, E3.x3).

**Endereço padrão** *(19/11/2026 — `docs/mocks/telas.md`, pergunta 11 e pendência 7 · T-062)*:
o primeiro endereço salvo vira o padrão; *"Usar como padrão"* troca; escolher outro no carrinho
**não** muda o padrão; apagar o padrão deixa o único que sobrar como padrão, ou **nenhum** se
sobrarem dois ou mais (regra completa em §17.11.8). **"No máximo um padrão por tutor" já é
invariante no banco:** a constraint parcial `endereco_padrao_unico_por_cliente`
(`contas/models.py`). O resto é regra de serviço da T-062.
 
#### 3.8.5 Coordenadas: exata do fornecedor, aproximada do cliente
 
**Do fornecedor:** Mapbox Permanent, ~US$ 0,25 no total.
**Do cliente:** o **centroide da `Regiao`** — nunca a coordenada real (§16.3).
 
> ⚠️ **Por que não Google.** Cláusula 6.3 dos Maps Service Terms proíbe cache de lat/lng
> por mais de 30 dias fora do escopo do próprio usuário.
>
> ⚠️ **Nada disso é onda 1.**
 
#### 3.8.6 Busca e ordenação
 
**Critérios:** **distância** (padrão) · **avaliação** · **disponibilidade**. **As três são
onda 2.**
 
**⚠️ O fornecedor móvel não tem distância** — selo **"vai até você"**.
**⚠️ Avaliação exige amostra mínima de 10** (`cancelamentos.md` §8.1), **e nunca aparece
sem a quantidade ao lado**.

> ✅ **Revisto em 19/11/2026 — a ordenação do MVP é `Distância · Preço · Nota`**
> (`docs/mocks/telas.md`, pergunta 10 e pendência 10 · `busca.html` 1–3, 10, 11, 14–16,
> `busca-tablet-desktop.html` B1–B4 · **T-039**):
>
> - **Distância** (padrão): os **Pet Móveis ficam no topo**, antes dos Pet Shops — vão até o
>   tutor e não têm km —, e entre eles a ordem é a **próxima vaga**. Os Pet Shops seguem pela
>   distância.
> - **Preço:** o **preço total da reserva** — todos os pets e serviços escolhidos + taxi dog.
>   Sem pet **e** serviço escolhidos, a opção fica **desativada, dizendo por quê**.
> - **Nota:** quem tem **10+ avaliações primeiro**; os outros no fim, com *"sem avaliações
>   ainda"*. A nota no cartão só aparece com 10+, **sempre com a quantidade**.
> - **Km no cartão do Pet Shop:** *"~N km do seu bairro"* — km **inteiro**; abaixo de 1 km,
>   *"menos de 1 km"* —, medido do **centroide do bairro do tutor** até a coordenada do
>   fornecedor (3.8.5; nunca a coordenada real do tutor, §16.3). O Pet Móvel continua *"vai até
>   você"*.
> - **Visitante só com a cidade:** sem km; *"Distância"* e *"Preço"* desativadas, com o motivo;
>   vale *"Nota"*.
> - **Sem "usar minha localização"** — step 2 (§6, linha de 19/11).
> - **Ordenar por disponibilidade** sai do MVP e vai para o **step 2** (8.16) — *decidido pela
>   Thábata em 20/11/2026*. *"Próxima vaga"* continua no cartão.

##### Filtros e cartão da busca ✅ *14/11/2026*

- **Sem cadastro:** o visitante vê os resultados e só precisa entrar na hora de agendar
  (§3.8.7).
- **Filtro de tipo: `Todos · Pet Shop · Pet Móvel · Oferece taxi dog`**, escolha única. **Só
  aparece quando a região tem 2 ou mais tipos.** "Pet Shop" = só fornecedores fixos, inclusive
  os que fazem taxi dog. Pet Shop e Pet Móvel filtram por `ResultadoBusca.tipo` (§3.8.8).
- **Os nomes dos tipos são sempre "Pet Shop" e "Pet Móvel"**, em todas as telas — **nunca
  "loja"** (`marca-identidade.md` §6.6).
- **"Oferece taxi dog" traz quem _oferece_, mesmo sem cobrir o endereço.** O cartão diz *"busca
  no seu bairro"* ou avisa *"Taxi dog fora do seu bairro"* — o pet shop continua aparecendo
  (§3.5.4.4). **Visitante que deu só a cidade não vê essa linha**: sem endereço, não há bairro a
  conferir. ⚠️ **Exige dado novo no resultado da busca** (oferece; cobre o bairro), que o
  `ResultadoBusca` não tem — **G57**.
- ~~**Sem km no piloto.**~~ O cartão do Pet Shop mostra o **bairro**; o do Pet Móvel, *"vai até
  você"*. ~~Distância em km é onda 2.~~ *Revisto em 19/11/2026: o bairro e a distância, "~N km
  do seu bairro" (nota acima).*
- **O seletor de serviços aparece depois do pet, sem nenhum marcado.** O preço só aparece com
  pet **e** serviços escolhidos (§3.8.7).
- **"Próxima vaga" fica sem faixa** — *"terça, 13/10, 14h"*, na convenção de data do §17.7. É
  **disponibilidade**, não o horário prometido; a faixa de ~10 min (§4.18) é do horário que o
  tutor escolhe.
- **Sem resultado, a tela não afirma o motivo** — nada de *"nenhum pet shop atende esse porte e
  pelagem"*: a busca não sabe qual condição eliminou cada fornecedor.
 
#### 3.8.7 Preço na listagem: filtro opcional de pet
 
**Sem pet, sem preço.** Nada de *"a partir de R$ 45"* — §4.18.

**O preço só aparece com pet _e_ serviços, e sai da composição** — `compor_atendimento`
(§3.4.9), o mesmo número do checkout (§4.18). Pet sem serviços filtra aptidão e não mostra
preço. Fornecedor que recusa a composição do carrinho sai da lista.

##### Busca sem cadastro ✅ *fechado em 14/11/2026*

**O visitante busca pet shops sem conta.** Pet e conta só são exigidos **no agendamento** —
o carrinho e tudo o que vem depois seguem exigindo tutor logado. **Sem pet, a lista sai sem
preço** (§4.18): o filtro de pet é só de quem está logado.

**A região vem de dois lugares:**

- **(a) botões** com as cidades **curadas e ativas** (`Regiao` tipo `CIDADE`) — `BAIRRO` não
  entra, na onda 1 tudo é por cidade (§3.8.2). **Cada botão é um POST com o `uuid` da região**
  (§4.2), não um link com a PK;
- **(b) CEP digitado**, mapeado pela `RegiaoFaixaCep` (§3.8.1) e **consultado no ViaCEP pelo
  servidor**. **A nossa faixa decide primeiro** — é ela que diz se **atendemos** — e **só o CEP
  que ela cobre vai ao ViaCEP**, para confirmar que **existe**. CEP que não atendemos nem sai
  para o terceiro: menos dado de visitante fora do servidor (§16) e menos chamada externa por
  POST anônimo (G52). Faixa de bairro sobe para a cidade pai, e **uma só regra** faz isso para
  endereço, sessão e CEP (`regioes.services.cidade_da_busca`). Com o ViaCEP fora do ar a faixa
  decide sozinha — terceiro lento não derruba a busca — **mas a queda é `logger.error`**, evento
  no Sentry, não degradação em silêncio (§4.23). O cliente não segue redirecionamento.

> ⚠️ **Escolher a região é POST, nunca GET** — `/busca/regiao/` é a única porta que a grava. Um
> GET que escrevesse sessão (e, numa cidade sem pet shop, uma `BuscaSemResultado`) seria
> seguido por robô e embutível numa página de terceiros, e inflaria a demanda de uma cidade
> escolhida a dedo. `GET /busca/` só **lê**.

**A escolha vive na sessão** — só o id da `Regiao` — e pode ser trocada a qualquer momento.
Quem já tem cadastro e ainda não escolheu parte da região do endereço padrão.

**CEP fora das cidades atendidas** → *"Ainda não atendemos aqui."* A plataforma não sabe, então
não promete (§3.8.2). Cidade curada e ativa **sem pet shop** → lista vazia + linha em
`BuscaSemResultado` (§8.20), **só com a região — nunca o CEP** (§3.8.8).

> ⚠️ **CEP sem região curada não vira `BuscaSemResultado`.** A linha exige `regiao` (FK `NOT
> NULL`) e, sem região, não há o que gravar. Registrar a demanda de **onde ainda não
> atendemos** exigiria coluna nova (região anulável, ou texto da cidade) e passa pela lista de
> parada (`orquestracao` §10.4) — **decisão aberta**, `docs/status.md`.

> ⚠️ **O CEP é o dado mais sensível que o visitante digita** (§16.3) e **nunca é persistido nem
> logado**: vai no **corpo de um POST** (`/busca/regiao/`), **nunca na URL** — o log de acesso
> do Render grava a URL. Não entra na sessão, em mensagem, em exceção (o cliente do ViaCEP
> levanta erro de texto fixo, `from None`) nem em `BuscaSemResultado`. Um `?cep=` na URL de
> busca é **ignorado**: nunca é consultado nem ecoado. **Residual, ainda não verificado:** num
> erro **no mesmo request**, o Sentry pode levar o CEP por três caminhos — corpo do POST,
> breadcrumb da chamada ao ViaCEP (o CEP é o path da URL) e variáveis locais — e a correção
> mexe em `config/settings.py`: **G51**. Abuso do endpoint anônimo: **G52**.

**Geolocalização do navegador: onda 2**, junto com a distância e a geocodificação (G21).

#### 3.8.8 Decisões de construção da E3.3a e da E3.3b — *24/09/2026*

`buscar_fornecedores(regiao, pet=None, servicos=None)` → lista de `ResultadoBusca`
(`fornecedor`, `tipo`, `selo_vai_ate_voce`, `preco_centavos`), em
`agendamentos/services/busca.py`.

- **Mora em `agendamentos`, não em `regioes`.** `regioes.services` é importado por
  `regioes.model_fields`, que `contas.models` e `fornecedores.models` usam. Importar
  `catalogo` ou `fornecedores` de lá fecharia um ciclo. Em `agendamentos` a direção já é
  essa, e a E3.3b (próxima vaga) vai ler `ParadaMovel` lá mesmo.
- **Cobertura:** o móvel entra por `AtendimentoRegiao` (`ATENDIMENTO_MOVEL`) na cidade,
  **sem olhar `ParadaMovel`** (§3.5.5.8). O fixo entra pela região do endereço, que pode
  ser a cidade ou um bairro filho dela (`pai`). Só entram fornecedor ativo e região ativa.
- **Região que não é `CIDADE` é recusada** com `ValueError` até a onda 2 (§3.5.5.7). Sem
  isso, um bairro devolveria lista vazia em silêncio (§4.23).
- **Aptidão por `Exists` correlacionado por fornecedor**, sobre a matriz (célula
  `COBRADO`/`INCLUSO` de item ativo, §3.4.7) e sobre a `PoliticaCondicao` (`atende=True`,
  R3). Não há segunda fonte da verdade. A correlação é também o isolamento do §16.1.
- **`IDOSO` é derivado em `hoje_parede()`**, passado explicitamente, e a mesma data vai
  para a composição. A reserva reconfere na data real do atendimento (R4).
- **Uma composição por candidato**, sem otimizar. No volume do piloto (poucos fornecedores
  por cidade) isso custa algumas queries por linha. O que dispara a revisão é o volume.
- **Ordem `(nome, id)`**: determinística e provisória. A ordenação de verdade é onda 2
  (§3.8.6).

**E3.3b.** O `ResultadoBusca` ganhou `proxima_vaga`, e a busca passou a registrar quando
volta vazia.

- **Busca sem resultado vira linha em `BuscaSemResultado`** (§4.13, §8.20): `regiao`,
  `criado_em` (herdado do `ModeloImutavel`), `especie`/`porte`/`pelagem` (nulos sem pet;
  um CHECK garante que os três vêm juntos ou nenhum) e `servicos` (ids ordenados, lista
  vazia sem carrinho). Toda lista vazia grava, inclusive a de região inativa. Região que
  não é `CIDADE` recusa antes e não grava. Admin só de leitura.
- ⚠️ **Conta buscas, não pessoas.** Minimização (§16): nada identifica quem buscou, nem
  cliente, nem pet, nem CEP. A mesma pessoa buscando cinco vezes gera cinco linhas, e esse
  é o preço aceito de não guardar quem.
- **`proxima_vaga` só no móvel** (o fixo fica com `None`): é o início da primeira
  `ParadaMovel` ativa **na região do cliente** com vaga e van livres — **desde a E3.x1, a
  `ProximaVaga`** (abaixo). A regra é a de
  `vagas_livres_movel`, reaproveitada inteira e lida sem lock (quem garante é
  `criar_reserva`). Sem vaga no horizonte, `None`, e o fornecedor **continua na lista**
  (§3.5.5.8).
- **A janela de antecedência é a da reserva, não uma cópia.** `janela_de_antecedencia()`
  (em `reserva.py`) devolve o primeiro e o último início reservável, os dois inclusivos, e
  é a mesma função que `criar_reserva` usa. Uma vaga que o checkout recusaria não é
  "próxima vaga".
- **Uma consulta por dia com parada**: primeiro as datas que têm parada no horizonte,
  depois `vagas_livres_movel` por data, até achar a primeira. Aceitável no volume do
  piloto, sem otimizar.
- **Regra B antecipada** (§10.9): no móvel com pet e serviços, se a duração composta passa
  de `duracao_vaga_minutos`, o fornecedor sai da lista. O predicado é `cabe_na_vaga`, o
  mesmo de `criar_reserva`. A regra B não se aplica ao fixo, que não tem vaga.
- **Móvel sem `duracao_vaga_minutos`** (erro de cadastro, que o `clean()` já impede) **sai
  da lista com `logger.error`**, com o id do fornecedor. A `LoggingIntegration` padrão do
  Sentry transforma isso em evento. O erro de cadastro de um fornecedor não derruba a busca
  da cidade inteira: fica barulhento para quem conserta, não para o cliente (§4.23). A
  busca captura só `DuracaoDaVagaAusente`, e a duração é conferida antes da regra B e da
  próxima vaga, que dependem dela. **`criar_reserva` continua levantando**: no checkout
  não há lista a proteger.
- **Ficou fora:** relatório e tela das buscas sem resultado (§8.20, step 2), próxima vaga
  do fixo, distância, avaliação, ordenação (onda 2) e views.

**E3.x1 — *24/09/2026*.** Atrito do aceite da E3: a busca devolvia o **instante** da próxima
vaga, e `criar_reserva` pede a **`ParadaMovel`**. A E4 teria de reler `vagas_livres_movel` e
casar pelo início.

- **`proxima_vaga` passou a ser a `ProximaVaga`**, uma projeção da `VagaLivre` com só
  `parada`, `inicio` e `disponiveis`. A E4 reserva com o que a busca devolveu:
  `ItemMovel(parada=proxima_vaga.parada, …)`. A leitura continua sem lock, e `criar_reserva`
  trava a parada pelo pk e reconta.
- ⚠️ **A busca não expõe a van.** A projeção deixa `vans_livres` de fora: o cliente nunca vê a
  van (§3.5.5.4). A `VagaLivre` inteira continua em `vagas_livres_movel`, para quem precisa
  das vans (`criar_reserva`, o painel).
- **`disponiveis` é o menor entre vagas restantes e vans livres** (`VagaLivre.disponiveis`): uma
  van presa num atendimento mais longo, de outra parada, tira um lugar mesmo com vaga sobrando.
- **É a primeira vaga com pelo menos um lugar**, não a primeira com N. Com N pets e
  `disponiveis < N`, a tela do §10.5 (`[14h só o Thor]` `[15h os dois]`) relê
  `vagas_livres_movel`. É atrito aceito, sem G novo.
- **O fixo continua sem horário na busca** — é o G45.
 
### 3.9 Empresa, unidades, vans e custos do fornecedor ✅ *fechado em 29/08 · confirmado em 30/08*
 
#### 3.9.1 Três níveis, e o CNPJ mora no de cima
 
```
Empresa        razao_social, cnpj, dados de recebimento (subconta no gateway)
   └── Fornecedor      a UNIDADE — tipo FIXO | MOVEL
       └── Van         só quando tipo = MOVEL (3.9.2)
```
 
**Por que a `Empresa` existe desde o MVP:** o CNPJ e a subconta são da **pessoa jurídica**.
Acrescentar um nível **acima** depois é a migração destrutiva clássica (§1.1), com dinheiro
circulando. **Custo hoje: uma tabela, quatro campos.**
 
| Caso | Como fica |
|---|---|
| **Dois CNPJs** | **duas `Empresa`** — contas, repasses e extratos separados |
| **Um CNPJ, várias unidades** | **uma `Empresa`, N `Fornecedor`** — um repasse, divisão interna |
 
> ⚠️ **A subconta segue o CNPJ** — pergunta 11 de §9.3 (G26).

> ✅ **Revisto em 15/11/2026 — a chave Pix mora aqui.** No MVP o tutor paga por Pix **direto
> ao fornecedor** (3.6.5), e a chave precisa de lugar no modelo: os **dados de recebimento da
> `Empresa`**, ao lado de onde a subconta vai morar no step 2. Construção: **T-013**.

> ✅ ***18/11/2026 — o telefone de contato mora no `Fornecedor`*** (a unidade), não na `Empresa`.
> A `Empresa` é a parte jurídica e financeira (CNPJ, chave Pix); **quem atende é a unidade**, e a
> loja e a van de uma mesma empresa podem ter números diferentes. O campo é **visível ao tutor** —
> a primeira tela que o mostra é a *"Reserva criada"*, no botão de contato do estado cancelado
> por falta de pagamento (3.7.3). Hoje o modelo não tem esse campo. **Coluna nova: não para a
> fila** (lista de parada, item 1). Construção: **T-013**, com o seed preenchendo todo fornecedor.
 
**O consolidado é por empresa, não por pessoa.** **Recorte:** o modelo aceita N unidades; a
tela é step 2.
 
#### 3.9.2 ⚠️ `Van` não é `Veiculo`
 
```
Veiculo   fornecedor_id, apelido, placa, capacidade_pets    ← TRANSPORTA · só FIXO
Van       fornecedor_id, apelido, placa, ativa              ← É o pet shop · só MOVEL
```
 
| | `Veiculo` (taxi dog) | `Van` (móvel) |
|---|---|---|
| O que faz | transporta | **é** o local do atendimento |
| Capacidade | quantos pets cabem na viagem | **1 por vez, sempre** |
| Consome slot? | **não** | **sim** |
 
**Nunca coexistem no mesmo fornecedor.** **Duas tabelas, não uma com `tipo`.**
 
> ⚠️ **"1 pet por vez" é o que faz a matemática da vaga funcionar** (3.5.5.2). Se um dia
> existir van de duas banheiras, este parágrafo é o primeiro a rever.
 
**Cadastrar as vans é obrigatório** — é o teto das vagas (3.5.5.6) e o eixo do custo
(3.9.3).
 
> ⚠️ **Desativar uma van passa pelo lock do teto** (3.5.5.6, §10.8 D3).
 
#### 3.9.3 O eixo do relatório: `Agendamento.van_id`
 
```
receita por van   =   GROUP BY agendamento.van_id
```
 
> ⚠️ **O dado precisa nascer na onda 1**, mesmo com o relatório na onda 2 — §4.13.
>
> ⚠️ **E a atribuição precisa refletir a realidade** — se o sistema atribuiu a van 1 e foi a
> van 2, o custo por van mente. Por isso o remanejo no painel do dia tem que ser **fácil e
> visível**. **G28.**
 
#### 3.9.4 Custos do fornecedor
 
```
CustoFornecedor
  empresa_id                ← sempre
  fornecedor_id             ← NULO = custo geral da empresa
  van_id                    ← NULO = custo da unidade toda
  categoria · valor_centavos · competencia · recorrente
  rateio                    NENHUM | IGUAL | POR_FATURAMENTO   ← 3.9.5
  descricao
```
 
**Duas FKs nulas, uma por nível** — terceira ocorrência do idioma.
 
| Ele quer lançar | Como fica | Exemplo |
|---|---|---|
| **custo de uma van** | `van_id` preenchido | *o funcionário da van 2 ganha mais* |
| **da empresa, dividido pelas vans** | `van_id` nulo + `rateio = IGUAL` | seguro da frota |
| **da empresa, sem dividir** | `van_id` nulo + `rateio = NENHUM` | contador |
 
**A diferença de custo entre vans é a razão de a área existir.**
 
> ⚠️ **A assimetria é proposital:** ele **não** escolhe a van ao abrir a vaga, mas
> **escolhe** ao lançar o custo. São perguntas diferentes (§4.21).
 
**⚠️ Custo recorrente não é refinamento** — sem ele o relatório vira ficção.
 
**Categorias:** semente + `OUTRO`. ⬜ **G25**.
 
#### 3.9.5 ⚠️ Rateio — três estados, e a armadilha
 
```
rateio    NENHUM             fica no nível dele, aparece como "custo geral"
          IGUAL              divide entre as unidades/vans ativas
          POR_FATURAMENTO    proporcional à receita do mês
```
 
> ⚠️⚠️ **Nunca feche uma van olhando o número rateado.** Fechar a van 2 **não faz o contador
> sumir** — ele se redistribui, e a van 3 passa a parecer ruim.
 
```
POR VAN                      Van 1        Van 2        Van 3
receita                    R$ 8.400     R$ 6.100     R$ 9.200
− custos diretos           R$ 3.900     R$ 5.800     R$ 4.100
──────────────────────────────────────────────────────────────
  margem da van            R$ 4.500     R$   300     R$ 5.100   ← decide
− rateio dos gerais        R$   800     R$   800     R$   800
──────────────────────────────────────────────────────────────
  resultado com rateio     R$ 3.700     −R$  500     R$ 4.300   ← fecha o total
 
LUCRO DO MÊS                                        R$ 7.500
```
 
**A margem decide; o resultado rateado fecha o total.** §4.20.
 
#### 3.9.6 Recorte
 
| | Onda 1 | Onda 2 | Step 2 |
|---|---|---|---|
| `Empresa`, `Van`, `CustoFornecedor` no modelo | ✅ | | |
| Lançamento pelo Django Admin | ✅ | | |
| **Tela de resultado** — margem por van e lucro | ✅ | | |
| Custo recorrente e rateio | ✅ | | |
| Tela própria de lançamento, no celular | | ✅ | |
| Seletor de unidade e consolidado | | ✅ | |
| Comparativo entre meses · ponto de equilíbrio | | | ✅ **candidato a pago** |
| **Resultado por funcionário** (Pet Shop) *(14/11)* — no piloto o Pet Shop vê a **loja inteira**; taxi dog em linha própria se houver custo lançado, sem corte próprio (§17.11.15) | | | ✅ |
 
> ⚠️ **A tela de resultado tem que ser dele.** Lançar pelo Admin é concierge aceitável;
> olhar o número no lugar dele não testa nada.
 
---
 
## 4. Boas práticas obrigatórias
 
### 4.1 Lógica de negócio vive em serviços, nunca em views
 
```python
# agendamentos/services.py   ← o coração, sem saber que HTTP existe
def criar_reserva(cliente, itens_por_pet, inicio):
    ...
    return reserva
```
 
⚠️ **Corolário de infraestrutura:** o **worker** (§13.2) chama os **mesmos serviços**. Se a
regra estiver na view, o motor de tempo não alcança ela.
 
#### 4.1.1 Onde mora a validação — *24/09/2026 (G39)*
 
| A regra… | Mora em | O Admin/ModelForm |
|---|---|---|
| **consulta outras linhas ou precisa de lock** — inclusive ler, pela FK, o `tipo` do fornecedor ou a `funcao` do profissional | **função no serviço** | chama o **mesmo serviço**: no `clean()` se a regra não trava, no `_post_clean()` se trava (G40) |
| **é sobre a própria linha, sem consulta** | **`Model.clean()`** — ou CHECK, quando o banco consegue expressar (§4.19) | herda pelo `full_clean()` |
 
**Por quê:** `Model.clean()` não roda no `save()` nem no `objects.create()` — só no
`full_clean()`, e só para quem lembrar de chamar. O lock só vale dentro da transação do
serviço. E o worker chama o serviço, nunca o form (§4.1).
 
**Conferência dos casos da E2.2 à E2.4** *(24/09 — conferido, não reescrito)*:
 
| Caso | Etapa | |
|---|---|---|
| `validar_declaracao` — só FIXO, profissional do mesmo fornecedor e ATENDE; serviço, e `FormComDeclaracaoValidada.clean()` | E2.2 | ✅ |
| CHECKs da `RegraDisponibilidade` — fim depois do início, grade, dia da semana | E2.2 | ✅ |
| `Fornecedor.clean()` — móvel exige `duracao_vaga_minutos` | E2.3 | ✅ |
| Teto Σ vagas ≤ vans — `conferir_parada`, `conferir_duracao_vaga`, `conferir_desativacao_van`; serviço com lock, e `_post_clean` | E2.3 | ✅ |
| **`validar_declaracao_movel`** — só MÓVEL, com duração da vaga, na região declarada. Lê o Fornecedor e **consulta `AtendimentoRegiao`**, mas mora em `agendamentos/models/parada_movel.py` e roda em `ParadaMovel.clean()` e `PadraoParadaMovel.clean()` | E2.3 | ⚠️ **diverge** — as duas portas estão cobertas (o serviço dispara via `full_clean()`, o form herda); o que diverge é o lugar. G39 |
| `conferir_bloqueio` — sem reserva dentro do bloqueio (§10.9 E); serviço com lock, `_post_clean` e `salvar_bloqueio` | E2.4 | ✅ |
| D3b e parada com reserva — `conferir_parada` | E2.4 | ✅ |
 
### 4.2 Identificador público em UUID
 
### 4.3 Tudo em UTC no banco, fuso apenas na apresentação
 
⚠️ **E `now()` vem de um lugar só.** Cinco regras comparam o relógio — antecedência de
30 min, tolerância de 15 min, expiração de 20 min, deslize de 20 min, atraso de 1h30.
 
✅ **O fuso de parede é `TIME_ZONE = America/Sao_Paulo`** *(16/09/2026, E2.2)*. Com
`USE_TZ=True` o banco continua em UTC — o Django fixa a conexão em UTC, independente do
`TIME_ZONE`. O fuso vale para **apresentação** (Admin, templates) e para o **horário de
parede da `RegraDisponibilidade`** — a hora que o fornecedor declara e o cliente lê —,
convertido para UTC **só no cálculo**. Ponto único de leitura: `nucleo.tempo.fuso_parede()`,
ao lado de `agora()`. **Fuso por fornecedor não existe no MVP** — o piloto é todo no ABC;
entra só se a operação sair do fuso de São Paulo.
 
### 4.4 Usar o provedor apenas como Postgres padrão
 
**Nenhum recurso exclusivo de provedor.** É o que torna a hospedagem barata de reverter.
 
### 4.5 Faixa de horário é derivada, nunca armazenada
 
### 4.6 `origem` é campo próprio, não derivado de `ator`
 
### 4.7 Valores classificados pela plataforma são congelados no uso
 
Preço, duração, **porte**, condição `IDOSO`, **endereço da reserva** e **o horário
combinado**. **Corolário:** o que é **compra nova** usa o dado vivo.
 
### 4.8 Declaração de aptidão do fornecedor é filtro, não descoberta
 
### 4.9 Três estados, nunca dois, em toda declaração do fornecedor
 
**Modo de cobrança** · **política de condição** · **acréscimo** · **confirmação** ·
**rateio de custo** · **preço do taxi dog** *(14/11/2026 — não oferece · oferece com taxa ·
oferece incluso, §3.5.4)*.
 
### 4.10 Telas de operação têm orçamento fechado de campos
 
**Critério:** campo cujo preenchimento **beneficia quem preenche** é seguro; campo que
beneficia **outra pessoa** fica vazio.
 
### 4.11 Onde o preço deriva de dado declarado, existe incentivo para declarar errado
 
**Corolário:** pede-se o **insumo**, nunca o resultado. Peso, não porte (3.3); data de
nascimento, não "é idoso" (3.3.2).
 
### 4.12 Todo parâmetro de regra de negócio é configurável
 
**Nada hardcoded** (G11).
 
### 4.13 Onde não dá para otimizar, medir e mostrar
 
**Corolário de captura:** quando o relatório fica para depois, **o dado ainda nasce agora**
— horários do taxi dog (G12), van no agendamento (3.9.3), antecedência no log (3.7.5),
buscas sem resultado (8.20).
 
### 4.14 Declarar em lote, ajustar exceções
 
Seis vezes: **preço** · **modo de cobrança** · **horário de funcionamento** · **região** ·
**custo recorrente** · **roteiro semanal de vagas**.
 
**O dado é sempre a instância específica; a tela é que trabalha em lote.**
 
### 4.15 Toda operação financeira recompõe o rateio inteiro
 
As três fatias **não são independentes**. Mecânica em §14.4, e a invariante que a torna
verificável em §14.2.
 
### 4.16 Ajuste para baixo ≠ ajuste para cima
 
| Direção | Mecanismo | Escopo |
|---|---|---|
| **Para baixo** | estorno sobre valor **já retido** | **MVP** |
| **Para cima** — multa de remarcação · desembolo · atraso do cliente | cobrança avulsa | **Step 2, os três juntos** |
 
**O MVP não tem nenhum fluxo de cobrança avulsa.**
 
### 4.17 A âncora é o que foi combinado, nunca o estado atual da operação
 
| Situação | Contra o que se mede |
|---|---|
| Fornecedor **atrasa** | o **horário original**, nunca a última estimativa |
| Fornecedor **adianta** | o prazo do cliente **não encurta** |
 
### 4.18 A expectativa nasce certa — nunca um número que vai mudar
 
| Onde | Mostra | Não mostra |
|---|---|---|
| Horário do atendimento | faixa de ~10 min | um minuto exato |
| Serviço incluso | "Incluso" | "R$ 0,00" |
| Taxi dog incluso *(14/11/2026)* | "Incluso" | "R$ 0,00" |
| Taxi dog | previsão de retorno | só o horário do banho |
| Listagem de busca | preço **para aquele pet**, só com pet **e serviços** escolhidos *(14/11/2026)* | "a partir de R$ 45" |
| Distância no piloto *(14/11/2026)* | o **bairro** do Pet Shop | km (onda 2) |
| Distância *(revisto em 19/11/2026, T-039)* | o bairro + *"~2 km do seu bairro"*, km inteiro; abaixo de 1 km, *"menos de 1 km"* — a conta parte do centroide do bairro, então o número é aproximado e diz isso | *"1,7 km"*, uma precisão que a conta não tem |
| Prazo do Pix *(19/11/2026)* | *"Pague até as {hora}"* | contagem regressiva |
| Móvel sem vaga aberta | *"próxima vaga: terça, 14h"* | sumir da lista |
| Avaliação | `★ 4,8 · 12 avaliações` | `★ 4,8` sozinho |
 
### 4.19 Invariante catastrófica vai para o banco; julgamento operacional vira alerta
 
| Camada | O que vai nela | Exemplo |
|---|---|---|
| **Banco** | catastrófico **e** expressável numa tabela só | dois banhos no mesmo profissional; dois na mesma van; agendamento sem recurso; webhook duplicado (§14.3) |
| **Serviço** | catastrófico mas **não expressável numa constraint** — ou regra com mensagem amigável | **teto de vagas × vans**, **vagas ocupadas × vagas da parada**, antecedência, aptidão |
| **Alerta** | o fornecedor decide, o sistema só mostra | capacidade física, teto de tempo fora, rota interna da vaga, **pets separados na volta** (salvo o P5, 3.5.4.2) |
 
> ⚠️ **Não expressável numa constraint ≠ não crítico.** Na camada de serviço, a regra
> crítica precisa de **lock** para valer sob concorrência — §10.8.
 
### 4.20 Número que alguém vai agir em cima precisa dizer o que decide — *29/08/2026*
 
**Um número correto e mal rotulado produz a decisão errada.**
 
Casos: margem × resultado rateado (3.9.5) · avaliação sem a quantidade ao lado (§4.18) ·
retenção de 50% sem o total como referência (`notificacoes.md` §10).
 
**O problema nunca é o cálculo, é o que a pessoa conclui dele.**
 
### 4.21 Modelar a decisão que o operador já toma, não a que o sistema saberia tomar — *30/08/2026*
 
**O teste:** *nesse momento, o que essa pessoa já tem na cabeça?* Se ela já tem a resposta,
o campo existe para ela declarar. **E o inverso vale:** não pedir o que ela ainda não
pensou.
 
Casos: a vaga tem `vagas` e não `van_id` (3.5.5.2) · o teto de tempo fora é em minutos, não
múltiplo (3.5.4.2) · a rota do móvel é publicada, não descoberta.

> ✅ **Revisto em 14/11/2026 — o primeiro caso ficou mais fino, não mudou de lado.** A vaga
> continua sendo `vagas`, sem van obrigatória: quem só sabe *"3 horários às 15h"* declara só
> isso. Mas quem **já sabe** que a Van 2 vai estar em Santo André passou a poder **declarar**
> (3.5.5.2) — é o mesmo teste aplicado a quem tem a resposta. Opcional é o que separa as duas
> metades da regra.
 
### 4.22 Capacidade só é derivada quando o sistema enxerga todo o tempo que ela consome — *30/08/2026*
 
```
FIXO      capacidade DERIVADA    duração dos serviços = tudo que consome o dia
MOVEL     capacidade DECLARADA   falta o deslocamento entre clientes
```
 
**O teste:** *existe algum consumo de tempo que o sistema não tem em nenhuma tabela?*
 
Corolário: **capacidade declarada precisa de um teto verificável** (3.5.5.6).
 
> ✅ **No fixo, a jornada do profissional é o consumo que faltava** *(16/09/2026)*. Por isso o
> cálculo respeita `RegraDisponibilidade.profissional_id` e desconta `Bloqueio` (3.5.3,
> §10.8 D2) — senão o sistema assume que todos trabalham em todo horário da loja.
 
### 4.23 Falha silenciosa é pior que falha barulhenta — *31/08 · varredura em 07/09/2026*
 
O app pode estar **no ar, respondendo, e mesmo assim quebrado**.
 
**Toda tarefa que roda sozinha precisa de um sinal de vida** — não basta existir, precisa
provar que rodou. Implementação em §13.5.
 
#### 4.23.1 A varredura — onde isso morde
 
| # | Falha | Por que é silenciosa | Onde se resolve |
|---|---|---|---|
| 1 | **Worker morto** | app no ar, nada dispara | ✅ **§13.5 — E0** |
| 2 | ⚠️ **Webhook de pagamento que não chega** | **o cliente pagou e o agendamento expirou** | ✅ **§14.5 — E5** → **step 2** *(15/11/2026)*. No MVP o equivalente é o **Pix recebido e não confirmado** pelo fornecedor: fica visível como **"Pagamento pendente"** na agenda do dia (3.7.3, T-017). *Revisto em 19/11/2026:* o pendente **expira em 20 min** (T-067) e o horário fica livre; o tutor que pagou depois do prazo é a borda **G71** — quem devolve é o pet shop, e a tela de *"Reserva expirada"* diz *"Se você já fez o Pix, fale com o {pet shop}"* |
| 3 | ⚠️ **Estorno recusado pelo gateway** | marcamos `ESTORNADO`, o dinheiro não voltou | ✅ **§14.5 — E5** → **step 2** *(15/11/2026 — sem gateway no MVP)* |
| 4 | **Geração do horizonte de vagas que para** | o cliente vê *"sem horários"*, não vê erro | ✅ **E4** — alerta de horizonte curto |
| 5 | **Template reprovado, ou WABA bloqueada** | o sistema acha que enviou | ✅ **§15.2 — E6** |
| 6 | **`pg_dump` semanal que falha** | backup que não existe | ✅ **E0** — mesmo alerta do worker |
| 7 | **Repasse semanal que não roda** | o fornecedor reclama — mas **depois** | ✅ **§14.5 — E5** → **step 2** *(15/11/2026 — sem repasse no MVP)* |
| 8 | **Agenda do dia sem conexão** *(14/11/2026)* | a atualização de 60 s falha e o painel continua mostrando a agenda velha como se fosse a atual — o agendamento novo não aparece | ✅ **E3.5** — estado *"sem conexão"* visível na agenda (§17.11.5) |
 
#### 4.23.2 A regra derivada
 
> **Toda operação que "deu certo" sem confirmação de um terceiro precisa de
> reconciliação.**
 
Marcar `PAGO` porque mandamos a cobrança, `ESTORNADO` porque pedimos o estorno, ou
`ENVIADO` porque a API respondeu 200 — **é registrar intenção, não fato**. Onde há
terceiro, o estado real está **lá**.
 
**E não é correção pendente** — é requisito que entra junto com a funcionalidade que o
cria.
 
---
 
## 5. Sequenciamento web → app nativo — *fechado em 23/08/2026*
 
MVP é **web responsivo / PWA único**. Quando o app nativo entrar, reaproveita-se ~75% do
sistema; adiciona-se API por cima dos **mesmos serviços**.
 
Motivo técnico legítimo para o nativo: **gatilho por aproximação** exige localização em
background.
 
---
 
## 6. Escopo do MVP — decisões tomadas
 
| Item | Decisão | Data |
|---|---|---|
| Fornecedor **móvel** · notificações completas | Fica no MVP | 23/08 |
| **Múltiplos pets**, sequencial **e** paralelo | Fica no MVP | 25/08 |
| **Peso do pet + porte derivado** | Fica no MVP | 25/08 |
| **Condições — `atende` + `acrescimo_minutos`** | Fica no MVP | 25/08 |
| **Grade de agenda de 30 min** | Fica no MVP | 25/08 |
| **Cliente escolhe o horário; o sistema atribui o recurso** | Fica no MVP | 25/08 |
| **Taxi dog: viagem, veículo, motorista com placa** | Fica no MVP (onda 2 → **onda 1 desde 14/11**) | 25/08 |
| **Captura imediata do pagamento**, Pix e cartão | ~~Fica no MVP~~ → **Step 2** — no MVP, Pix direto ao fornecedor (linha de 15/11) | 26/08 · **15/11** |
| **Snapshot linha a linha** (`ItemAgendamento`) | Fica no MVP | 26/08 |
| **`status` e `confirmacao` separados** · **`EXPIRADO`** | Fica no MVP | 26/08 |
| **Log append-only com `ator` e `origem`** | Fica no MVP | 26/08 |
| **Remarcação tardia livre, limitada a 2 por reserva** | Fica no MVP | 26/08 |
| **`Regiao` curada** · **piloto no ABC** · **endereço com snapshot** | Fica no MVP | 27/08 |
| **`funcao` exclusiva** · **`inicio` × `inicio_previsto`** | Fica no MVP | 27/08 |
| **Motor de tempo com broker no Postgres** | Fica no MVP | 27/08 |
| **`Empresa` acima de `Fornecedor`** · **`Van` ≠ `Veiculo`** | Fica no MVP | 29/08 |
| **Área de custos do fornecedor** — recorrência, rateio, margem por van | Fica no MVP | 29/08 |
| **A vaga é a disponibilidade do móvel**, declarada, sem van | Fica no MVP | 30/08 |
| **`Agendamento.van_id`** · **teto vagas ≤ vans** · **roteiro semanal** | Fica no MVP | 30/08 |
| **Registrar buscas sem resultado** | Fica no MVP | 30/08 |
| **Vaga por CIDADE no piloto** | Fica no MVP | 31/08 |
| **Worker separado** · **sinal de vida + `/health/`** · **`pg_dump` para o R2** | Fica no MVP | 31/08 |
| **Fornecedor absorve a taxa do gateway**, em linha separada | ~~Fica no MVP~~ → **Step 2** *(15/11 — sem gateway no MVP)* | **07/09** · **15/11** |
| **A taxa sai de quem retém; se ninguém retém, a plataforma absorve** | ~~Fica no MVP~~ → **Step 2** *(15/11)* | **07/09** · **15/11** |
| **Comissão incide sobre o total da reserva, incluindo taxi dog** | ~~Fica no MVP~~ → **Step 2** *(15/11 — sem comissão no MVP, G64)* | **07/09** · **15/11** |
| **`MovimentoFinanceiro` append-only + invariante soma zero** | ~~Fica no MVP~~ → **Step 2** *(15/11)* | **07/09** · **15/11** |
| **Webhook: grava, responde 200, processa depois** | ~~Fica no MVP~~ → **Step 2** *(15/11)* | **07/09** · **15/11** |
| **Reconciliação por reserva e de saldo** | ~~Fica no MVP~~ → **Step 2** *(15/11)* | **07/09** · **15/11** |
| **Cartão tokenizado com opt-in** — *"salvar para a próxima?"* | ~~Fica no MVP~~ → **Step 2** *(15/11)* | **07/09** · **15/11** |
| **Motor de notificações por varredura**, não fila de disparos | Fica no MVP | **07/09** |
| **`MensagemEnviada` com `UNIQUE`, `SUPRIMIDA` e `status_entrega`** | Fica no MVP | **07/09** |
| **Aviso de deslize da fila a partir de 20 min** | Fica no MVP | **07/09** |
| **Fornecedor não recebe WhatsApp** — com agenda do dia na 1ª tela | Fica no MVP | **07/09** |
| **Isolamento em camada única, com teste entre empresas** | Fica no MVP | **07/09** |
| **Anonimização em vez de exclusão física** | Fica no MVP | **07/09** |
| **Faixas idade→`IDOSO`** — 10/10/8/7 e gato 10 | Fica no MVP | **07/09** |
| **Capacidade física (banheiras etc.)** | **Não modelada** | 25/08 |
| **Qualquer cobrança avulsa** | **Fora do MVP** — §4.16 | 26/08 |
| **Modelo B — demanda livre, rota depois** | **Descartado** | 30/08 |
| **VPS próprio** · **worker no mesmo container** | **Descartados** | 31/08 |
| **Devolver retenção se o slot for reocupado** | **Descartado** — `cancelamentos.md` §3.6 | **07/09** |
| **WhatsApp para o fornecedor** | **Descartado** — `notificacoes.md` §9.1 | **07/09** |
| **Guardar número de cartão** | **Proibido** — §16.3 | **07/09** |
| **Ambiente de staging** | **Entra na E5**, não antes → **Step 2**, com a E5; no MVP, **ambiente de demonstração** (linha de 15/11, §13.4) | 31/08 · **15/11** |
| **Curadoria de bairro** · **ordenações da busca** · **taxi dog** | **Onda 2** — *e, desde 14/11, o fixo já não está aqui: entrou na onda 1.* **Revisto em 14/11 (telas da E3.5):** taxi dog → onda 1; curadoria de bairro → antes do piloto (G55); ordenação segue onda 2. **Revisto em 15/11:** ordenação também **entra no MVP** — as ondas deixam de organizar o trabalho (linha de 15/11) | 31/08 · **14/11** · **15/11** |
| **Multa de remarcação · ajuste de valor · taxa por atraso** | **Step 2, os três juntos** | **07/09** |
| **Refinar `IDOSO` por raça** | Step 2 (8.14) | **07/09** |
| ~~**Escolher a van nominalmente**~~ | ~~Step 2 (8.21)~~ → **entrou no MVP (E4), opcional** — linha de 14/11 abaixo | 30/08 · **14/11** |
| **Seletor de unidade e consolidado** | Step 2 (3.9.1) | 29/08 |
| **Ida e volta do taxi dog separados** | Step 2 (8.18) | 27/08 |
| ~~**Ordenar por preço**~~ · **raio real** · **pré-autorização** | Step 2 — *ordenar por preço entrou no MVP em 19/11 (linha de 19/11 abaixo, 8.16); ordenar por disponibilidade foi para o step 2 em 20/11* | 27/08 · **19/11** |
| **Cliente escolher o profissional** · **horário por profissional** | Step 2 | 25/08 |
| **Otimizador de rota** · **login do profissional** · **recorrência** | Step 2 | 25/08 |
| **Reconfirmação de peso de filhote** — e é **tela**, não mensagem | Step 2 | 25/08 |
| **Na E0 sobe só o WEB** — worker entra na E5 com a primeira tarefa agendada | Recorte → **revisto em 15/11:** o worker entra **com o motor de notificações** (G35, T-021) | **10/09** · **15/11** |
| **`static/css/output.css` versionado no Git** — produção sem Node | Fica no MVP | **10/09** |
| **`settings.py` fail-closed** — `SECRET_KEY`, `DEBUG`, `ALLOWED_HOSTS` | Fica no MVP | **10/09** |
| **Hook de pre-commit é git hook (`.githooks/`), não `.claude/`** | Fica no MVP | **10/09** |
| **Render Ohio + Neon `aws-us-east-2`** — gratuito do Neon não tem Virginia | Fica no MVP | **11/09** |
| **Recurso atribuído na criação** · **CHECK de um recurso por agendamento** | Fica no MVP | **16/09** |
| **Regra de disponibilidade por profissional — no cálculo, sem tela** | Fica no MVP | **16/09** |
| **Locks do teto de vagas e da parada** · **ordem de lock com desempate** | Fica no MVP | **16/09** |
| **Tela de jornada por profissional** | Step 2 (8.12) | **16/09** |
| **E3.5 — telas de busca, carrinho e agenda do dia** | Entra antes da E4 | **25/09** |
| **Etapa não fecha sem tela** | Fica no MVP — §17.4 | **25/09** |
| **Fixo e móvel entram juntos no piloto (onda 1)** — onda 2 = ~~taxi dog,~~ distância, ordenação~~, curadoria de bairro~~ (G21) · **taxi dog na onda 1 e curadoria de bairro antes do piloto (G55)** — linha "Ondas revistas" abaixo *(registrado em 15/11)* | Fica no MVP | **14/11** |
| **Cliente escolhe o horário, o sistema atribui o profissional** — confirmado; escolha de profissional segue no step 2 (§3.5.6, §8.11) | Fica no MVP | **14/11** |
| **Nome de marca provisório "Auzza"** — o nome interno (`pet_hub`, apps, banco) **não muda** · **marca é configuração**: `BRAND` no `settings` + context processor, tokens no `@theme`. A **implementação é tarefa da fila**, não decisão de código desta data (`docs/marca-identidade.md`) | Fica no MVP | **14/11** |
| **Motivo do atraso na mensagem** — trânsito só com declaração **e** medição; `ATRASO_INFORMADO` no log; `deslocamento_medio_minutos` vale também para o móvel (`notificacoes.md` §6.4, N9) | Fica no MVP | **14/11** |
| **Busca sem cadastro** — o visitante busca sem conta; região por botão (cidades curadas e ativas) ou por CEP (ViaCEP pelo servidor + `RegiaoFaixaCep`); CEP no corpo de um POST, nunca na URL, nunca persistido nem logado; geolocalização do navegador na onda 2 com G21 (§3.8.7) | Fica no MVP | **14/11** |
| **Regime Max** — a Thábata aprova plano e PR; fila em `docs/fila.md`; lista de parada; merge automático restrito (`claude/orquestracao-e-modelos.md` §10) | Processo | **14/11** |
| **Ondas revistas** — onda 1 (piloto): **Pet Móvel, Pet Shop e taxi dog**; onda 2: **distância em km, ordenação, geolocalização e avaliação na busca**; curadoria de bairro **antes do piloto** (topo, §17.11.4, G55) | Escopo | **14/11** |
| **Sexo do pet opcional no cadastro (`Pet.sexo`), decidindo o artigo** — com sexo, artigo; sem sexo, sem artigo; nos templates da Meta o artigo vai dentro da variável (§3.3, `marca-identidade.md` §5.2.1, `notificacoes.md` N10, G54) | Fica no MVP | **14/11** |
| **Taxi dog com preço em três estados** — não oferece · oferece com taxa · oferece incluso; **valor 0 = incluso**, na tela "Incluso"; cobrado por reserva (§3.5.4, §4.9) | Fica no MVP (onda 1) | **14/11** |
| **Busca:** sem cadastro · filtro `Todos · Pet Shop · Pet Móvel · Oferece taxi dog` só com 2+ tipos na região · nomes "Pet Shop" e "Pet Móvel", nunca "loja" · **sem km no piloto, o cartão mostra o bairro** *(revisto em 19/11: bairro + "~N km do seu bairro", linha de 19/11)* · seletor de serviços depois do pet, nenhum marcado · preço só com pet e serviços · "próxima vaga" sem faixa · sem resultado não afirma o motivo (§3.8.6, G57) | Fica no MVP | **14/11** |
| **Carrinho:** os serviços de um pet são sempre feitos **em sequência**; dois pets ao mesmo tempo só com dois profissionais livres (Pet Shop) ou duas vans do mesmo fornecedor (Pet Móvel) · observação repetida com *"Confira antes de seguir"* · prazo de cancelamento sem custo por pet antes de pagar · taxi dog em linha própria no total, e com o estado de fora do bairro (§17.11.2) | Fica no MVP | **14/11** |
| **Serviço bloqueado ou indisponível para o pet em cinza, com o motivo** — "nem aparece" só para o que não é oferecido em nenhum perfil (`catalogo-servicos.md` §5, §5.7, §6.2, G53) | Fica no MVP | 27/10 · **registrado em 14/11** |
| **Escolher horário:** faixa de ~10 min; faixa de dias rolável, dia escolhido sempre visível; **dias sem vaga apagados, nunca somem**; dois pets: **em sequência primeiro, selo "Mais comum"** (§17.11.3) | Fica no MVP | **14/11** |
| **Agenda do dia na E3.5:** só a agenda, modo leitura, atualiza a cada 60 s, estado sem conexão; rótulos "Confirmado" · "Não confirmado" · "Sem resposta"; **contrapartida do N3 revista — o destaque é o selo "1ª vez"** (§17.11.5, §4.23.1 caso 8, G56) | Fica no MVP | **14/11** |
| **Fluxo validado da E3.5** — busca (com ou sem conta) → carrinho → horário → carrinho com "Confirmar agendamento" → `AGUARDANDO_PAGAMENTO`, e para (§17.11) | E3.5 | **14/11** |
| **Van escolhida na vaga, opcional** — até o nº de vagas; sem escolha = "Qualquer van"; preferência de rota, não contrato; ocupada na reserva → outra van, "Previsto · Foi"; tutor nunca vê a van (3.5.5.2, 3.5.5.10, G59) | Fica no MVP (E4) — **revê 30/08** | **14/11** |
| **Sugestão automática de van** · por GPS só com app nativo | Step 2 (8.20) | **14/11** |
| **Sem página própria do pet shop** — da busca direto ao carrinho, com nome, tipo e endereço no topo (§17.11.7) | Fica no MVP | **14/11** |
| **Avaliação do pet shop coletada desde a onda 1**; a nota só aparece com 10+ avaliações, sempre com a quantidade; nota na busca segue onda 2 (§17.11.7, `cancelamentos.md` §8.1) | Fica no MVP (onda 1) | **14/11** |
| **Conta do tutor** — nome, celular com WhatsApp, e-mail e senha, todos obrigatórios; celular e e-mail únicos; entrar com "Celular ou e-mail" + senha; recuperação por e-mail; sem endereço e sem CPF (§17.11.8, L24) | Fica no MVP | **14/11** |
| **Código de acesso pelo WhatsApp** | Step 2 | **14/11** |
| **Cadastro do pet em uma página, três blocos**; nascimento por mês e ano grava o dia 1; bravo e necessidades com Sim/Não sem pré-marcação (§17.11.9) | Fica no MVP | **14/11** |
| **Vagas (Pet Móvel) e Horários (Pet Shop)** — padrão + próximas semanas; exceção de um dia só sem reserva; com cliente só muda o nº de vagas (§17.11.10) | Fica no MVP (E4) | **14/11** |
| **Pedido de remarcação quando o dono muda horário ou roteiro** — "Para sempre" × "Só por um período"; sem resposta, o horário antigo vale; **não é cancelamento do fornecedor** (§17.11.11, `notificacoes.md` N13) | Fica no MVP (E4) | **14/11** |
| **Agenda do dia v2 e fila do dia** — três tamanhos, por van ou por profissional; selo "Remarcação pedida"; fila com o próximo passo em botão grande (§17.11.12) | E3.5 (leitura) · E4 (ações) | **14/11** |
| **Tolerância de espera do motorista e da van: 15 min** (era 10) · tutor não desceu / ninguém em casa (§17.11.13, `notificacoes.md` §8, N2, N12) | Fica no MVP | **14/11** |
| **Busca do taxi dog não realizada** — só com prova; a reserva não cai na hora; 15 min para o tutor responder; remarcar com taxi dog = encerrar + reserva nova, **sem cobrança avulsa** (`cancelamentos.md` §4.4, G63) | Fica no MVP (onda 1) | **14/11** |
| **Chat in-app tutor ↔ fornecedor/motorista** — estilo iFood ↔ entregador; **depende do login individual do profissional e entra junto com ele** (8.3); só com a reserva em andamento, fecha depois; sem expor telefone; histórico é evidência de contestação, com prazo de retenção/anonimização (§16.4). No MVP: botão "Ligar" + mensagens de passo pelo WhatsApp (`notificacoes.md` §9.1) | Step 2 | **14/11** |
| **Catálogo em lote e "O que atendo"** — **preço e tempo por porte** + acréscimo por pelagem (tempo sempre; valor opcional, "Cobro a mais por pelagem"); **sem multiplicadores** — revê o K6; regerar mantém os ajustes à mão (§17.11.14, `catalogo-servicos.md` §5.6, G24, L25) | Antes do piloto aberto | **14/11** |
| **Resultado do mês** — margem da van × resultado com rateio no Pet Móvel; loja inteira no Pet Shop (§17.11.15) | Fica no MVP (onda 1) | **14/11** |
| **Resultado por funcionário** | Step 2 (3.9.6) | **14/11** |
| **Telas finais do tutor e do painel** — meus agendamentos, cancelar, remarcar, consulta por atraso, avaliar, contestar; fechar o dia, relatório básico, minha confiabilidade (§17.11.16, §17.11.17) | Fica no MVP | **14/11** |
| **Toda tela em celular, tablet e desktop**, nas versões Pet Móvel e Pet Shop (com e sem taxi dog) — **exceto a do motorista do taxi dog, celular e tablet**; mocks em `docs/mocks/`, **todos validados em 14/11** (§17.4, §17.11.6) | Regra de trabalho | **14/11** |
| **Migração da carteira do pet shop** — o dono pré-cadastra tutor + pets, programa os banhos fixos e passa o acesso ao cliente; depende do agendamento recorrente (8.5); quatro pré-requisitos em aberto; **sem espaço reservado no modelo agora** (§8.22, §16.7) | **Step 3** (8.22) | **15/11** |
| **O MVP é um teste não oficial** — Studio Pet Móvel (3 vans) + Pet Shop fixo de colegas (G23) + dados fictícios num ambiente de demonstração (§13.4); **o teste só começa com o MVP inteiro pronto** (tudo menos o step 2); o **lançamento oficial** vem depois da lista *"Antes do oficial"* (`docs/status.md` §11) | Escopo | **15/11** |
| **Ondas deixam de organizar o trabalho** — a antiga onda 2 da busca (G21, distância em km, ordenação, geolocalização, nota na busca) **entra no MVP**; curadoria de bairro (G55) e taxi dog por bairro seguem no MVP (topo, §17.11.4) | Fica no MVP — **revê 14/11** | **15/11** |
| **Pagamento no MVP: Pix direto ao fornecedor, antecipado** — a plataforma **não toca no dinheiro** e **não há gateway**; chave Pix nos dados de recebimento da `Empresa` (3.9.1); o fornecedor confirma na agenda do dia: *"Recebi o Pix"* (`AGUARDANDO_PAGAMENTO` → `AGENDADO`) e *"Cancelar por falta de pagamento"* — status e origem desta no plan mode da T-017 (3.6.5, 3.7.3) | Fica no MVP — **revê 26/08** (captura imediata) | **15/11** |
| **Seletor de pagamento** — Pix ativo; **cartão, Apple Pay e Google Pay desabilitados, com "Em breve"** | Fica no MVP | **15/11** |
| **Gateway e a escolha dele** (§9.3 vira lista de candidatos) · **split, subconta, escrow** · **cartão e carteiras** · **cartão salvo** (§14.7) · **confirmação automática do Pix por webhook** · **expiração automática de 20 min** · **`MovimentoFinanceiro` e reconciliação** (§14) | **Step 2** — **revê 26/08 e 07/09** · *a expiração de 20 min voltou ao MVP em 19/11, sobre a confirmação manual do Pix (linha de 19/11 abaixo, 3.7.3)* | **15/11** · **19/11** |
| **Sem comissão no MVP** — decidir antes do oficial (**G64**) | Fica no MVP | **15/11** |
| **Retenção e estorno continuam sendo a regra** (`cancelamentos.md`) e aparecem nas telas — no MVP **quem aplica é o fornecedor, fora da plataforma**; o texto diz quem devolve (*"O {pet shop} devolve R$ X pelo Pix"*); **status, origem e antecedência continuam gravados** (3.7.4, §10.10 item 3) | Fica no MVP | **15/11** |
| **Modelo final de pagamento = gateway com subconta do fornecedor; o Pix direto ao fornecedor é temporário, só do MVP** (não tem custo nem depende de gateway). No modelo final o tutor paga pelo app, o valor fica **retido na subconta do pet shop dentro do gateway** e **nunca transita pela conta da empresa** (§9.3, `custos.md` §5.3); a plataforma comanda a liberação via API (repasse semanal, `cancelamentos.md` §6) e o split separa a comissão (§14) | Destino: **step 2** · MVP: temporário | **18/11** |
| **Confirmação do Pix no MVP:** *"Recebi o Pix"* confirma com o valor, sem desfazer; *"Cancelar por falta de pagamento"* desde a criação, ~~sem prazo~~ *até a reserva expirar (revisto em 19/11)* — o tutor é avisado, sem retenção e fora da confiabilidade dos dois lados, e o horário volta a ficar livre; **só o dono vê valor e botões**, o `OPERADOR` vê *"Pagamento pendente"* e *"Ligar"* (3.7.3) | Fica no MVP | **18/11** |
| **Celular do tutor visível ao dono e ao `OPERADOR`** na agenda do dia, com *"Ligar"* (**revê §16.2**) | Fica no MVP | **15/11** |
| **Motorista e banhista entram como `OPERADOR` da empresa** — login individual segue no step 2 (8.3); as telas não personalizam pela pessoa logada · *telas fechadas em 19/11 (`docs/mocks/telas.md`, pendência 6): van, profissional e viagem são filtros guardados no aparelho (§17.11.12, §17.11.13)* | Fica no MVP | **15/11** · **19/11** |
| **Worker entra com o motor de notificações**, construído no MVP com **envio só em log**; o envio real liga quando a Meta aprovar os templates (G2, G35, §15) | Fica no MVP — **revê 10/09** | **15/11** |
| **E5 deixa de ser etapa do MVP** (topo) | **Step 2** | **15/11** |
| **Backup** — o MVP não tem dado real; o plano pago (G1) fica **antes do oficial** | Recorte | **15/11** |
| **O agente faz os merges** — campo `merge` da fila com padrão **`auto`** (era `manual`); **`manual` quando a tarefa tem revisor de agenda, financeiro ou notificações** (campo Revisores), porque ali o CI verde não prova o comportamento; **tarefas "fechar …" (T-047 a T-051) sempre `manual`**, porque o PR do fechamento leva os achados da revisão e eles precisam ser lidos antes de a etapa ser dada como fechada; continuam o `ask` da tool de merge, CI verde, revisores sem bloqueante e lista de parada; G50 segue de pé (`claude/orquestracao-e-modelos.md` §10.5) | Processo | **18/11** |
| **Fila sem supervisão** *(T-061)* — **merge sem toque nas tarefas `auto` até o oficial** (revê o "continua o `ask`" de 18/11; o toque volta antes do oficial, G50): quem decide é o portão do merge, hook `PreToolUse`, porque regra de permissão não separa `auto` de `manual` e um `allow` de hook não vence regra `ask`. **`scripts/rodar-fila.sh`** roda a fila uma sessão por vez; parada vira **issue `decisão`**, pedido vira **issue `aplicar`**; **"decida e registre, com limite"** (`claude/orquestracao-e-modelos.md` §10.4.1, §10.4.2, §10.5) | Processo | **19/11** |
| **Sem custo novo antes do teste:** geocodificação e geolocalização são step 2 (a coordenada do fornecedor é digitada no Admin); envio real de WhatsApp é step 2 e o motor simula no MVP. Tudo o que é operação do dia do pet shop está no MVP e funcional antes do teste. A exclusão de conta vai para antes do oficial *(Thábata — fila: T-038, T-039, T-022, T-042)* | Recorte — **revê 15/11** (worker com envio real ao aprovar a Meta; geolocalização na busca) | **19/11** |
| **Pix com prazo de 20 min no MVP** — sem *"Recebi o Pix"* no prazo, a reserva expira sozinha (`EXPIRADO`, origem `SISTEMA`) e o horário fica livre; **sem confirmação depois do prazo**; *"Cancelar por falta de pagamento"* só até expirar; tutor vê *"Reserva expirada"*; agenda do dono com *"expira às {hora}"*; **cancelar antes do Pix não custa nada**, mesmo com −4h (3.7.3, 3.7.4, §10.4, T-067; `docs/mocks/telas.md` pergunta 12) | Fica no MVP — **revê 15/11** (sem expiração) **e 18/11** (cancelar sem prazo) | **19/11** |
| **Devolução no MVP: pelo pet shop, pelo Pix, em até 24 horas**, fora da plataforma — *"O {pet shop} devolve pelo Pix · R$ X"*; o prazo entra no termo de adesão (G65); *"Total pago"* vira *"Total da reserva"* (`cancelamentos.md`, topo; pendência 5) | Fica no MVP | **19/11** |
| **Crédito no app em vez de devolução** — crédito com o pet shop ou saldo na plataforma, depois das exigências legais (**G69**, 8.14) | **Step 2** | **19/11** |
| **Endereços do tutor e endereço padrão** — *"Endereço do atendimento"* no carrinho só com Pet Móvel ou taxi dog; *"Novo endereço"* por CEP com S/N e *"Salvar como"*; fora da área, desativado com o motivo; o primeiro salvo vira padrão; apagar o padrão com 2+ restantes deixa sem padrão (3.8.4, §17.11.2, §17.11.8, T-062; pergunta 11, pendência 7) | Fica no MVP | **19/11** |
| **Recuperação de senha** — link de 1 h, uso único; nenhuma tela revela se o e-mail tem conta; depois de salvar, o tutor entra de novo (§16.6, §17.11.8, T-014; pendência 8) | Fica no MVP | **19/11** |
| **Busca com distância e ordenação** — `Distância · Preço · Nota`; Pet Móvel no topo por distância; preço = total da reserva; nota com 10+ primeiro; *"~N km do seu bairro"*; limite na busca por CEP (*"Muitas tentativas…"*) (3.8.6, §17.11.1, T-039, T-041; pergunta 10, pendências 10 e 12). **Ordenar por disponibilidade → step 2** *(Thábata, 20/11)* | Fica no MVP — **revê 27/08** (ordenar por preço no step 2) | **19/11** |
| **Painel da equipe** — interno, desktop e tablet, só leitura: Hoje · Fornecedores · Clientes · Demanda · Mensagens simuladas · Saúde; Pix pela hora em que expira; *"Ainda não disponível"* para bloco sem dado (§17.11.18, T-065; pergunta 10, pendência 9) | Fica no MVP | **19/11** |
| **Fila do dia e taxi dog sem personalizar pela pessoa logada** — van, profissional e viagem são filtros guardados no aparelho; textos sem *"você"* (§17.11.12, §17.11.13, 8.3; pendência 6) | Fica no MVP | **19/11** |
| **Pet que faleceu** — vai para *"Histórico"*, com desfazer; reservas futuras canceladas sem custo, mesmo com −4h; o tutor escolhe os outros pets da reserva; origem `CLIENTE` (3.3, 3.7.4, T-063; pergunta 13, pendência 11) | Fica no MVP | **19/11** |
 
---
 
## 7. Pendências com gatilho
 
| # | Pendência | Gatilho |
|---|---|---|
| G1 | **Migrar o banco para plano pago com PITR** | **Antes do oficial** *(15/11/2026 — o MVP não tem dado real; antes: "antes do primeiro pagamento real")* |
| G2 | **Submeter templates de WhatsApp à Meta** — *15/11:* o motor é construído no MVP com **envio só em log**; **o envio real liga quando a Meta aprovar**. **Antes de submeter:** revisar *"Quero o estorno"*, *"Total pago"* e similares (`notificacoes.md`) para dizer **quem devolve** — o pet shop, no MVP. *18/11:* a lista inteira está em `notificacoes.md` §10 (*"Antes de submeter"*), com os dois templates novos — **"Pix confirmado"** e **"Reserva cancelada por falta de pagamento"**. *18/11:* **no MVP o M1 vira "Reserva criada"** (sai na criação, pede o Pix); o "confirmado" passa para o *"Pix confirmado"* | Assim que a conta existir · **antes do oficial** |
| G3 | Revisar necessidade de PITR de 30 dias | Quando o volume justificar |
| G4 | **Reconferir preços de provedores** | Antes de contratar |
| G5 | **Validar em campo a tabela de preço de 3–4 pet shops** | Antes do cadastro de catálogo |
| G6 | **Verificar KYC de subconta para pet shop informal** | **Escolha do gateway (step 2)** *(15/11/2026; antes: "início do ponto 5")* |
| G7 | **Reconferir tarifas de WhatsApp** | Antes da E6 |
| G8 | **Recalibrar as faixas de peso→porte** | Após ~30 atendimentos por porte |
| ~~G9~~ | ~~Faixas de idade→`IDOSO`~~ | ✅ **Fechado em 07/09** — 3.3.2 |
| G11 | **Recalibrar parâmetros escolhidos sem dado** | Após o piloto |
| G12 | **Refinar o tempo de deslocamento por região** | Após ~3 meses de viagens |
| G13 | ⚠️ **Base do Simples: comissão ou total?** — com contador | **Antes do oficial** e na **escolha do gateway (step 2)** *(15/11/2026; antes: "antes de faturar")* |
| G14 | **Limite inicial de subcontas do gateway** | **Escolha do gateway (step 2)** *(15/11/2026; antes: "antes de contratar")* |
| G15 | **Rate card oficial da Meta** — mudança em 01/10/2026 | Setembro/2026 |
| G16 | **Marca no INPI** — 18 a 34 meses | Assim que o nome fechar |
| G17 | **Gateway retém por ≥45 dias** e faz estorno parcial de split? | **Escolha do gateway (step 2)** *(15/11/2026; antes: "ponto 5")* |
| G18 | **Medir a frequência de remarcação tardia** | Após o piloto |
| ~~G19~~ | ~~Curar as três cidades do ABC — sem bairro~~ | ✅ **Fechado em 11/09 (E1) · registrado em 24/09 (E3.x1)** — `regioes/migrations/0002_seed_cidades_abc.py` semeou Santo André, São Caetano do Sul e São Bernardo do Campo com a faixa de CEP **própria** de cada uma, conferida em 11/09, e os apelidos. Não usou o bloco combinado 08970–09999, que inclui Diadema e Mauá. Sem bairro (§3.5.5.7). A revisão anual das faixas segue no G20. |
| G20 | **Revisar as faixas de CEP** | Anual |
| G21 | **Geocodificar o endereço do fornecedor** | **MVP — T-038** *(15/11/2026: a onda 2 entrou no MVP; antes: "onda 2")* |
| G22 | **Migrar para CNPJ próprio** (`custos.md` §5.2.1) | **Antes do oficial** *(15/11/2026; antes: "no primeiro fornecedor fora da família")* |
| G23 | **Validar o produto com um fornecedor FIXO** — inclusive se `Bloqueio` + regra por profissional via Admin bastam para a jornada da equipe (§10.8 D2). ✅ *15/11:* **os parceiros são pet shops fixos de colegas da Thábata** | **No teste do MVP** *(15/11/2026)* — antes: "antes do piloto fechado" *(14/11)* e, antes ainda, "antes do piloto aberto" |
| G24 | **Tela de cadastro de catálogo em lote** | Antes do piloto aberto |
| G25 | **Validar as categorias de custo com um operador real** | Junto com G5 |
| G26 | ⚠️ **Um mesmo CNPJ pode ter mais de uma subconta?** | **Escolha do gateway (step 2)**, com as 12 perguntas *(15/11/2026)* |
| G27 | **Medir se a vaga declarada bate com a realidade** | Após o piloto |
| G28 | **Medir se a van atribuída é a que foi de fato** — junto com o **G59** (van escolhida × van que atendeu, *14/11*) | Após o piloto |
| G29 | ⚠️ **Medir a latência Brasil→Ohio no celular do cliente** | Durante o piloto fechado |
| G30 | **Reavaliar plano do Render** | Antes do piloto aberto |
| G31 | ⚠️ **Como consultar o status real de um pagamento** — endpoint, limite, listagem por período. **Sem isso não há reconciliação** | **Escolha do gateway (step 2)**, com as 12 perguntas *(15/11/2026)* |
| **G32** | **Conferir a divergência do ledger contra o extrato do gateway** — se divergir com frequência, o desenho de §14.2 está errado, não a conta | **Escolha do gateway (step 2)** — nas primeiras 4 semanas com dinheiro real pelo gateway *(15/11/2026)* |
| G33 | `psycopg[binary]` em produção — a doc do psycopg 3 desaconselha; trocar pelo build sem binário | E4 (deploy) |
| ~~G34~~ | ~~Banco de teste (`test_<dbname>`) não herda `btree_gist` do init script~~ | ✅ **Resolvido em 16/09 (E2.1)** — `agendamentos/migrations/0001_btree_gist.py`, `BtreeGistExtension` antes da primeira exclusion constraint. ⚠️ Toda migration futura com exclusion constraint em outro app (ex.: `ViagemTaxiDog`) declara dependência de `agendamentos/0001_btree_gist`. |
| G35 | Subir o Background Worker do Render (~US$7/mês) e acrescentar a checagem de sinal de vida ao `/health/` | **Com o motor de notificações — T-021 e T-022** *(15/11/2026: a E5 foi para o step 2; antes: "E5, com a primeira tarefa agendada")* |
| G36 | Subir `SECURE_HSTS_SECONDS` de 3600 para 31536000 e avaliar `includeSubDomains`/`preload` | Depois de ~2 semanas de HTTPS saudável em produção, **antes do oficial** — **T-040** *(15/11/2026; antes: "antes do piloto com tutor real")* |
| G37 | Tirar o `migrate` do `buildCommand` e rodá-lo como passo controlado (`preDeployCommand` ou manual) | **Antes do oficial** *(15/11/2026 — o staging da E5 saiu; o ambiente de demonstração é a T-005, §13.4; antes: "E5, junto com o staging")* |
| G38 | Reavaliar `CompressedManifestStaticFilesStorage` (cache-busting por hash) — hoje o storage é sem manifest, para não acoplar `collectstatic` ao `pytest`. Importa mais com os ~120ms de latência Brasil→EUA (G29) | Antes do piloto aberto |
| G39 | **Mover para o lugar do critério o que diverge dele.** O critério fechou em §4.1.1 *(24/09, E3.x2)*. **(a)** `validar_declaracao_movel` (E2.3) consulta `AtendimentoRegiao` e roda em `ParadaMovel.clean()`/`PadraoParadaMovel.clean()` — vai para o serviço. **(b)** `contas.validar_numero` (E3.x1) é regra da própria linha, sem consulta, e mora no serviço — vai para o `Model.clean()`. Nos dois as portas já estão cobertas — muda o lugar, não o efeito | E4 — o (a) junto com o gerador do roteiro, o primeiro serviço a escrever em `PadraoParadaMovel` |
| G40 | ⚠️ **`_post_clean` é API privada do Django** — os forms do Admin de `ParadaMovel` e `Van` dependem dela para rodar o serviço com o lock. O teste de Admin é o alarme | A cada atualização de versão do Django |
| ~~G41~~ | ~~Varrer o que sobrou de hardcoded contra `nucleo/parametros.py` e limpar as senhas fixas de teste~~ | ✅ **Fechado em 24/09 (E3.x2)** — a varredura não achou regra de negócio fora de `parametro()`. A grade de 30 é estrutura e tem um nome só, `fornecedores.models.MINUTOS_DA_GRADE`. O arredondamento do gerador de matriz (dezena de centavos; múltiplo de 5 min, piso de 5) é **estrutura — legibilidade (§3.4.4) —, não regra**, e fica em código. Nenhum teste cria mais usuário com senha. |
| ~~G42~~ | ~~Congelar relógio em teste patchando módulo por nome~~ | ✅ **Fechado em 23/09 (E3)** — a fixture `relogio` mora em `tests/conftest.py` e congela **`nucleo.tempo.timezone.now`**, a fonte: `agora()` e `hoje_parede()` param juntos. É o único lugar do repositório que nomeia o ponto de patch, e `test_nucleo.py::test_fixture_relogio_congela_agora_e_hoje_parede_juntos` recusa a volta ao patch por módulo. |
| ~~G43~~ | ~~Multi-pet espalhado pelo dia~~ | ✅ **Fechado em 23/09** — a regra da contiguidade e a tolerância configurável vivem em `multiplos-pets.md` §3.3, que é a fonte |
| G44 | ⚠️ **A remarcação precisa reconferir a contiguidade** contra os **outros agendamentos da mesma reserva** (3.7.6, `multiplos-pets.md` §3.3). Mover um pet **é criar horário novo** — não vale a dispensa do cancelamento, que só tolera o buraco porque ele **sobra** de uma decisão já tomada | Quando a remarcação for construída |
| ~~G45~~ | ~~**O fixo não tem "horários reserváveis" num serviço só**~~ ✅ **Fechado em 16/11/2026 (T-006)** — `agendamentos/services/horarios_fixo.py`, `horarios_reservaveis_fixo(fornecedor, data, [(pet, servicos)])`: compõe cada pet **na data**, pede os livres com a duração de cada um, filtra pela `janela_de_antecedencia()` e devolve por início **`cabem`** (cada pet que cabe sozinho → `[Só o Thor]`) e **`para_todos`** (todos em paralelo, pela mesma atribuição de `criar_reserva`). Sem profissional no resultado (§3.5.6). Só o arranjo **paralelo**; melhor arranjo e "2 de 3" são §8.9; o **sequencial no fixo** ficou em aberto — G67, *fechado em 18/11/2026 (T-058): campo `em_sequencia`*. A ponte do aceite virou chamada ao serviço; `tests/test_horarios_fixo.py` prova *"o que se oferece, o checkout aceita"*. Limite da atribuição: G66. *O achado, como era:* (achado no aceite da E3). **(a)** `horarios_livres_fixo` não aplica a antecedência: a grade oferece horário que `criar_reserva` recusa (§4.18). **(b)** Falta um serviço único que componha **na data** escolhida (R4), peça os horários livres com essa duração e filtre por `janela_de_antecedencia()`. Hoje isso é a ponte do cenário do fixo em `tests/test_aceite_e3.py`. **(c)** Multi-pet no fixo: *"cabem os dois?"* não tem resposta num serviço só. No móvel a resposta é `proxima_vaga.disponiveis` (§3.8.8) | **Antes do piloto** *(14/11/2026, telas da E3.5)* — antes valia "E3.5" e, antes ainda, "antes da tela do fornecedor FIXO (onda 2)" |
| G46 | ⚠️ **`validar_van`, `validar_veiculo` e `validar_atendimento_regiao` rodam no `save_model`/`save_formset` do Admin**, não no form — a recusa vira 500 em vez de mensagem no campo. A regra já mora no lugar certo (serviço, §4.1.1); falta a porta. **Correção:** chamar no `clean()` do form — não trava, então `clean()` e não `_post_clean` (§4.1.1), como `FormComDeclaracaoValidada` —, para o erro sair no campo como já sai na `ParadaMovel`. Teste nas duas portas | Antes do onboarding do 1º fornecedor |
| G47 | **A regra "a região é ela ou um bairro filho dela" está escrita duas vezes** (ultrareview da E3, 25/09): `busca._cobre_a_cidade` (ORM, endereço do **fixo**) e `reserva._endereco_cai_na` (Python, endereço do **cliente** contra a parada do **móvel**). As duas nunca julgam o mesmo par, então hoje não há como discordarem — mas uma mudança na regra tem de ir às duas. Na onda 1 tudo é por cidade e o ramo do bairro filho nem é exercido. **Correção:** um lugar só em `regioes`, com a forma Python e a forma `Q`, quando o taxi dog por bairro trouxer o terceiro uso | **Antes do piloto** *(14/11/2026)* — curadoria de bairro (G55) e área do taxi dog, que deixaram de ser onda 2 |
| ~~G48~~ | ~~`compor_atendimento` não confere aplicabilidade nem `Servico.ativo`~~ | ✅ **Fechado em 29/09 (E3.x5)** — `catalogo.services._celula_do_servico` passou a ler `celulas_oferecidas`, a **mesma regra** de `servicos_oferecidos` (o carrinho) e da aptidão da busca (§3.6.2, E3.x4): serviço **bloqueado** (§5.7) ou **desativado** é recusado por `compor_atendimento` e, por ele, por `criar_reserva` — `ReservaInvalida` com mensagem pronta (*"Esse fornecedor não oferece "X" para o Thor."*, a mesma de célula ausente), **antes do primeiro `FOR UPDATE`** (§10.7). Uma consulta por serviço, como antes: trocou a consulta, não acrescentou outra. O que trava a regra contra o furo voltar é `tests/test_composicao.py::test_o_que_o_carrinho_oferece_e_o_que_a_composicao_aceita` — oito cenários em que `servicos_oferecidos` e `compor_atendimento` têm de responder o mesmo — e o teste do lock em `tests/test_reserva.py`. **Efeitos:** `NAO_OFERECE` pelo wrapper passa a ser recusado em `_celula_do_servico` (o núcleo `compor()` segue recusando, R1); e na **busca com serviços escolhidos**, fornecedor com célula solta de serviço bloqueado ou desativado sai da lista em vez de cotar o que o checkout recusaria. Sem migration. |
| G49 | **`ultima_observacao(pet)` vale em qualquer fornecedor — rever se passa a limitar ao mesmo** (decidido na E3.x4, 29/09). O pré-preenchimento da caixa do carrinho (`catalogo-servicos.md` §6.2) usa a observação mais recente **com texto** do pet, de qualquer status e de qualquer fornecedor. Na onda 1, com um fornecedor só, dá no mesmo. Com vários, a instrução pode ter sido **contextual** (*"tosa bem baixinha"* pedida a um pet shop que faz tosa na máquina, repetida em outro que só faz na tesoura) e vir pré-preenchida onde não faz sentido. O tutor vê e edita o texto antes de enviar, e ele é do próprio tutor — a leitura é pelo cliente e nunca por um fornecedor —, então o custo é confusão, não vazamento. **Correção, se o piloto mostrar o atrito:** filtrar por `agendamento__reserva__fornecedor` no caso do fornecedor com histórico, caindo para qualquer fornecedor só sem histórico ali | **Revisto em 14/11/2026:** **durante o piloto** — com Pet Shop e Pet Móvel juntos na onda 1, já haverá mais de um fornecedor na mesma cidade; o gatilho passa a ser o primeiro relato de texto pré-preenchido fora de contexto. A linha *"Repetido do último atendimento. Confira antes de seguir."* (§17.11.2) reduz o atrito, mas não o elimina. *(Antes: "Onda 2 — quando houver mais de um fornecedor na mesma cidade".)* |
| G50 | **Rever o merge automático** (`claude/orquestracao-e-modelos.md` §10). Merge na `main` é deploy (`autoDeployTrigger: checksPass`) e não há branch protection — quem segura é o CI e a regra do agente. *19/11/2026 (T-061): até o oficial, **merge sem toque nas tarefas `auto`** — o `ask` da tool de merge deu lugar ao **portão do merge** (hook `PreToolUse`, `.claude/hooks/portao-merge.py`), que libera só tarefa `auto` na fila da `origin/main`, com CI verde, `expectedHeadSha` conferido e nada da lista de parada por caminho; no resto pergunta. **O toque volta antes do oficial** (§10.5)*. *Riscos aceitos até o piloto (revisão de segurança da T-061): o `deny` é contornável pelo terminal (`bash -c`, `curl` com token); correção planejada: fine-grained PAT só para as sessões, sem permissão de issues; proteção da `main` no servidor exige GitHub Pro — alternativa gratuita: o `rodar-fila.sh` confere, antes de rodar, se todo commit da `main` veio de PR mergeado → **T-066**, antes do piloto (`claude/orquestracao-e-modelos.md` §4.3)* | **Antes do oficial** *(15/11/2026)* — antes: "antes do piloto" *(14/11)* e "antes do piloto com tutor real" |
| G51 | ⚠️ **O CEP pode chegar ao Sentry por três caminhos** (achado do `revisor-de-seguranca`, 14/11; **não verificado em evento real**). A busca sem cadastro (§3.8.7) só protege o CEP **até a nossa borda**; num erro **no mesmo request**, depois de o CEP ter sido digitado, o evento pode levar: **(1) o corpo do POST** (`max_request_body_size="medium"`; `cep` não está na lista padrão de campos escondidos); **(2) o breadcrumb do `http.client`** — a `StdlibIntegration` é padrão e grava a **URL** da chamada ao ViaCEP, cujo **path é o CEP**; **(3) as variáveis locais** das frames (`include_local_variables=True` é o padrão): `cep` em `escolher_regiao`, `consultar_cep`, `resolver_cidade_por_cep`. **O `from None` do cliente do ViaCEP e o `caplog` dos testes não cobrem nenhum dos três.** Correção: `sentry_sdk.init(include_local_variables=False, before_breadcrumb=<descarta o host do ViaCEP>, event_scrubber=EventScrubber(denylist=DEFAULT_DENYLIST + ["cep"]))` — o `denylist` remove por **chave**, não resolve (2) nem (3) sozinho. **Passa pela lista de parada** (`config/settings.py`, `orquestracao` §10.4), por isso **não foi feito junto com a busca**. **Conferir** com um 500 provocado no ambiente de teste, antes de decidir. ✅ **Parte do código feita na e3.5 em 16/11** (`include_local_variables=False`, `max_request_body_size="never"`, `before_breadcrumb` e filtro de `url.full`, com teste e controle positivo). Falta conferir com um evento real no Sentry → **T-005**. *17/11/2026: a rota `/demonstracao/erro/` e o `environment` do Sentry estão prontos (T-005). Falta a Thábata provocar o erro no `pethub-demo` e conferir o evento — `claude/testar-telas.md`.* ✅ ***Conferido em 17/11/2026** no JSON de um evento real do `pethub-demo`:* *o CEP não aparece no corpo (`"data": ""`, `_meta` `!config`), nem nos breadcrumbs (a chamada ao ViaCEP não está lá), nem nas variáveis (frames sem valores).* *O mesmo evento mostrou o IP do visitante nos cabeçalhos do Cloudflare. É o **A22** (`docs/status.md` §12), que foi para a **T-040**.* Riscos residuais **A20** (tracing) e **A21** (texto da exceção) em `docs/status.md` §12 | **Antes do oficial** — **T-040** *(15/11/2026; antes: "antes do piloto com tutor real")* · *16/11/2026: código feito na e3.5; conferência em evento real → T-005* |
| G52 | ⚠️ **`POST /busca/regiao/` é anônimo, sem limite, e segura o worker esperando um terceiro.** O `render.yaml` sobe `gunicorn` **sem `--workers`** (um worker síncrono, salvo `WEB_CONCURRENCY` no painel — **não verificado**) e o `timeout=3` do ViaCEP vale por **operação de socket**, não para o pedido inteiro (o DNS fica de fora). Um script de POSTs simultâneos ocupa o worker e a agenda do dia do fornecedor — a contrapartida do N3 — não abre. **Já mitigado:** só o CEP que a nossa faixa cobre vai ao ViaCEP (§3.8.7). **Falta:** rate limit na borda (o repositório não tem throttle em lugar nenhum — **nem no login**, §16.6) e/ou mais de um worker, e prazo **total** para a consulta. Throttle em Django exige dependência nova ou configuração do Render — **lista de parada** (§10.4). **Mesma pressão:** cada visitante novo grava uma linha em `django_session` e não há `clearsessions` agendado. **E a métrica de demanda reprimida (§8.20) fica inflável** *(14/11/2026, revisão de segurança automática)*: com uma cidade sem pet shop guardada na sessão, **cada GET** de `/busca/` grava uma `BuscaSemResultado` — sem conta, um script faz um POST e recarrega à vontade. Não vaza dado (a linha não tem CEP nem quem buscou); o dano é número falso de demanda e tabela crescendo. **Decidido:** não muda o código agora — o conserto é o mesmo rate limit na borda. Gravar só no POST **não serve** (a busca vazia com pet e serviços nasce no GET do filtro); deduplicar por sessão mudaria a semântica de "conta buscas" do `BuscaSemResultado` e fica para quando o relatório do step 2 for desenhado | **Antes do oficial** — **T-041**; `WEB_CONCURRENCY` no painel do Render *(15/11/2026; antes: "antes do piloto com tutor real")* |
| G53 | **Serviço bloqueado ou indisponível para o pet aparece em cinza, com o motivo** *(decidido em 27/10 · registrado em 14/11)* — e o catálogo não tem leitura que devolva isso: `celulas_oferecidas` / `servicos_oferecidos` só trazem o oferecido e **omitem** o resto (§3.6.2, E3.x4). O motivo da plataforma vem de `AplicabilidadeServico.motivo`; o do fornecedor é *"não faz para esse perfil"*. **"Nem aparece" vale só para o que não é oferecido em nenhum perfil** (`catalogo-servicos.md` §5, §5.7, §6.2). É leitura nova na camada de serviço — passa pelo "para e pergunta" do §17.3 | **E3.5** — antes da tela do carrinho |
| G54 | **`Pet.sexo` na tela e no texto** *(14/11)*. O campo existe desde a E3.x7 (§3.3), mas: **(a)** a tela de cadastro do pet ainda não existe e precisa pedi-lo, **opcional**; **(b)** os *"o {{ pet.nome }}"* fixos dos templates de busca e carrinho não passam pelo filtro `artigo` (tabela em `marca-identidade.md` §5.2.1); **(c)** nos templates da Meta o artigo vai **dentro** da variável (`notificacoes.md` N10), e isso muda o texto submetido | Antes da tela de cadastro do pet e antes de submeter os templates à Meta |
| G55 | **Curar `Regiao` tipo `BAIRRO`** *(14/11)* — o taxi dog entrou na onda 1 e o cartão da busca mostra o bairro (§3.8.2, §3.5.5.7, §3.8.6). Sem a curadoria, o taxi dog não tem área e o cartão não tem bairro. A vaga do móvel segue por cidade | **Antes do piloto** |
| G56 | ⚠️ **Risco: agendamento novo passar despercebido** *(14/11)*. A contrapartida do N3 (`notificacoes.md` §9.1) foi revista: o destaque deixou de ser "agendamento novo" e passou a ser o selo **"1ª vez"**, que só marca **cliente novo neste pet shop**. Um agendamento novo de cliente que **já foi atendido por este pet shop** entra sem destaque, e o cartão não mostra a hora em que foi feito (§17.11.5). Com o fornecedor sem WhatsApp, é o caso "não vi que entrou" que o N3 queria evitar | **Durante o piloto fechado** — primeiro relato de fornecedor que descobriu agendamento tarde |
| G57 | **O `ResultadoBusca` não diz se o fornecedor oferece taxi dog nem se cobre o bairro do endereço** *(14/11)*. O filtro "Oferece taxi dog" e as linhas *"busca no seu bairro"* / *"Taxi dog fora do seu bairro"* (§3.8.6) exigem os dois dados. Pet Shop e Pet Móvel não precisam: filtram por `tipo` | **Antes do piloto** — junto com o taxi dog, que entrou na onda 1 |
| G58 | **Preferência de volta do tutor na `Reserva` (P5)** *(14/11)*. Em reserva com 2+ pets e taxi dog, o carrinho pergunta *"esperar e trazer juntos"* (padrão) × *"trazer cada um quando ficar pronto"* (`multiplos-pets.md` §3.2.2). Falta: **(a)** o campo na `Reserva` (§3.6.2) — só faz sentido com taxi dog e 2+ pets; **(b)** a condição dos dois alertas da montagem — teto e P3 — passar a ler a preferência (§3.5.4.2); **(c)** a preferência visível no painel de montagem das viagens; **(d)** a pergunta na tela do carrinho — nos mocks está em `carrinho.html` (celular, quadros 9 e 11), `carrinho-tablet-desktop.html`, `taxi-dog.html` e `tutor-agendamentos.html` (H1) (`docs/mocks/telas.md`) | **Sessão do taxi dog** (`multiplos-pets.md` §3.2 · `CLAUDE.md`, "Taxi dog") |
| G59 | **Medir no piloto quantas vagas com van escolhida foram atendidas por outra van, e por quê** *(14/11)*. A escolha da vaga é preferência (3.5.5.2); quando a escolhida está ocupada, a reserva vai para outra e o painel mostra *"Previsto · Foi"* (3.5.5.4). Se divergir muito, ou a escolha não serve ao dono, ou a ordem de preferência do 3.5.5.10 está errada | **Durante o piloto** — junto com o **G28** |
| G60 | **Política de privacidade e termos de uso** *(14/11)*. A tela de criar conta (§17.11.8) precisa dos dois; **até lá os links ficam fora da tela** — nunca link para página vazia | **Antes do oficial** *(15/11/2026; antes: "antes do piloto")* |
| ~~G61~~ | ~~**`ator` e `origem` do pedido de remarcação**~~ (§17.11.11, `cancelamentos.md` §5.5) | ✅ **Decidida em 14/11:** origem própria **`MUDANCA_AGENDA_FORNECEDOR`** (nem CLIENTE nem FORNECEDOR, 3.7.4) — estorno integral, **não conta na confiabilidade do fornecedor**, **separada nos relatórios**; remarcar por esse pedido **não consome** as 2 remarcações tardias. **Desbloqueia a tela de Vagas/Horários (E4); as telas não mudam.** Enum no código: **L26** |
| G62 | **O taxi dog no estorno do último pet ativo (P6)** *(14/11)* (`multiplos-pets.md` §3.5.1). O taxi dog segue o último pet ativo: cancelamento parcial não mexe nele; o do último o leva junto, com a mesma retenção (0% · 25% · 50% no não comparecimento; integral se o fornecedor cancelou); "Incluso" (valor 0) não move nada. Falta: **(a)** o estorno do último cancelamento incluir a linha do taxi dog no **recálculo do split** (§3.6.7); **(b)** essa linha entrar na **invariante "soma zero"** (§14.2). **Teste previsto:** reserva de 2 pets + taxi dog → cancela 1 (o taxi dog fica, sem desconto) → cancela o outro (o taxi dog sai com a mesma retenção desse cancelamento) → soma zero | **Sessão do taxi dog** (`multiplos-pets.md` §3.2 · `CLAUDE.md`, "Taxi dog") — dinheiro → `revisor-financeiro` |
| G63 | ✅ **Decidida em 14/11 — busca do taxi dog não realizada: o tutor não desceu** (`cancelamentos.md` §4.4, `notificacoes.md` §10). Só se marca com prova (`CHEGOU`, *"desça"* enviada, tentativa de contato registrada, tolerância de 15 min vencida) e com motivo; **a reserva não cai na hora** — 15 min para o tutor responder: remarca **sem** taxi dog (taxi dog retido, consome 1 das 2) · remarca **com** taxi dog (**encerra + reserva nova**, sem cobrança avulsa, não consome) · não comparece (50%, prazo do §4.1). Culpa do pet shop = `origem FORNECEDOR`, estorno integral (3.7.4). "Incluso": nada a reter. **Cabe no dinheiro que já existe:** **(a)** *encerrar* é um estorno parcial da reserva original — os serviços voltam ao cliente, o taxi dog é `RETENCAO` ao fornecedor —, o split recalculado do 3.6.7 e a soma zero do §14.2 fecham **dentro dela**, sem lançamento cruzado; **(b)** a **reserva nova** é uma compra comum, com captura, split e soma zero próprios; **(c)** sobre o taxi dog retido **não há comissão** (§14, `cancelamentos.md` §3.1) e a **taxa do gateway sai do fornecedor**, que retém (§14.1); **(d)** a reserva nova passa por tudo de sempre — antecedência com taxi dog (3.5.7), vaga, área. **Falta construir:** o registro da **tentativa de contato** na `ParadaTaxiDog` (3.5.4); o **motivo** e a prova no `AgendamentoEvento` (3.7.5), que são a evidência da contestação (24h úteis); o prazo de 15 min da resposta no motor (§15); o carrinho pré-preenchido da reserva nova. **Decidido também em 14/11:** a reserva nova guarda **referência opcional à original** — `Reserva.originada_de`, FK anulável para `Reserva` (3.6.2). **O campo é genérico**, não do taxi dog: serve a qualquer reserva que nasce de outra. É o rastro da contestação e o que deixa contar quantas buscas falhadas viraram reserva nova. **Teste previsto:** reserva com taxi dog → busca não realizada → remarca com taxi dog → a original soma zero com o taxi dog retido e os serviços estornados, e a nova soma zero sozinha | **Sessão do taxi dog** — dinheiro → `revisor-financeiro` |
| G64 | **Comissão: quanto e quando a plataforma começa a cobrar** *(15/11/2026)*. O MVP **não cobra comissão** (§6) — o dinheiro vai por Pix direto ao fornecedor. A referência de 10% e as regras do §14 (base sobre o total, nada sobre valor retido) seguem como ponto de partida para o step 2. Decidir junto com o G13 (base do imposto) e com o efeito no Fator R (`custos.md` §5.2.1) | **Antes do oficial** |
| G65 | **Termo de adesão do fornecedor** *(15/11/2026)* — o contrato que o pet shop aceita para entrar na plataforma. Vai ao jurídico junto com a política de privacidade e os termos de uso do tutor (G60). *18/11/2026:* incluir a **obrigação de o pet shop devolver o valor** pela regra de retenção e estorno (`cancelamentos.md`) enquanto o dinheiro estiver fora da plataforma (MVP) — **inclusive quando o tutor pagou e o pet shop cancelou por falta de pagamento** (3.7.3). *19/11/2026:* incluir o **prazo de 24 horas** para essa devolução, pelo Pix (`docs/mocks/telas.md`, pendência 5 e pergunta 12) — vale também para a reserva que expirou com o Pix pago depois do prazo (G71) | **Antes do oficial** |
| G66 | **"Cabem os dois?" no fixo segue a ordem de `criar_reserva`, não o melhor emparelhamento** *(16/11/2026, T-006)*. `criar_reserva` atribui os pets por `pk`, cada um ao primeiro profissional livre por ordem de cadastro (§10.8 D1); `horarios_reservaveis_fixo` simula a **mesma** ordem, para nunca oferecer o que o checkout recusa (§4.18). O custo: com profissionais de janelas diferentes (regra própria, bloqueio) **e** pets de durações diferentes, a resposta pode ser *"não cabem todos"* onde outro emparelhamento caberia — Thor (60 min) pega a Amanda e a Mel (90) ficaria sem, embora Thor com o Rafael resolvesse. A tela oferece `[Só o Thor]` `[Só a Mel]` e outros horários, nunca metade em silêncio. **Trocar os dois** (serviço e `criar_reserva`) por emparelhamento é mexer na atribuição sob lock — decisão, não ajuste. Teste que documenta: `test_para_todos_segue_a_ordem_de_criar_reserva_e_nao_um_arranjo_melhor`. ✅ **Decidido em 18/11/2026 pela Thábata, com o G67 (b):** *"a grade procura a melhor distribuição; o checkout confere o plano escolhido"* — `horarios_reservaveis_fixo` testa ordens e atribuições, no paralelo e na sequência, e devolve um plano (pet, início, profissional); `criar_reserva`, sob lock, valida o plano exato em vez de atribuir por `pk`, e recusa com *"Esse horário acabou de ser ocupado"* se ele não vale mais → **T-060** | **T-060**, antes da T-007 *(18/11/2026; antes: "dado do piloto — só vale a pena se o caso aparecer")* |
| ~~G67~~ | ~~**Sequencial no fixo: a grade oferece, ou não?**~~ ✅ **Fechado em 18/11/2026 (T-058)** — `HorarioReservavel.em_sequencia`: a partir de cada início, os pets **na ordem dos `pedidos`** (a do carrinho), um logo depois do outro, como `PetNaSequencia(pet, inicio)`; `()` se não cabe ou com um pet só. Os intervalos ficam encostados e disjuntos, então o que `criar_reserva` já inseriu para os anteriores nunca ocupa o seguinte: ela aceita a sequência **se e só se** cada pet tem um profissional livre no início dele e todos os inícios estão na janela (a antecedência mínima morde o primeiro; a máxima, o último). `criar_reserva` **não mudou** (G66 intacto). ⚠️ "Mesmo recurso" (§3.1) é o que acontece no Pet Shop de um banhista; com mais de um, cada pet fica com o primeiro livre de `criar_reserva`, que pode não ser o mesmo — exigir o mesmo seria mexer na atribuição sob lock (G66), e o tutor não vê o profissional (§3.5.6). Melhor ordem, misto e "2 de 3" seguem §8.9. ✅ **(b) revisto em 18/11/2026 pela Thábata, com o G66:** a ordem do carrinho deixa de ser a regra — *"a grade procura a melhor distribuição; o checkout confere o plano escolhido"* (**T-060**). A melhor ordem e a melhor atribuição no Pet Shop entram no MVP; misto e "2 de 3" seguem §8.9. Testes em `tests/test_horarios_fixo.py` (inclusive a varredura *"oferece ⇔ o checkout aceita"*). *O achado, como era:* *(16/11/2026, achado do `revisor-de-agenda` na T-006)*. `multiplos-pets.md` §3.1 decidiu que **os dois arranjos valem no MVP**, e `criar_reserva` aceita o sequencial (Thor às 14h e Mel às 15h com o mesmo banhista, contíguos pelo §3.3). Mas `horarios_reservaveis_fixo` responde *"cabem os dois?"* **só em paralelo** — o mesmo recorte do móvel, onde o sequencial entre paradas foi para o §8.9 (§17.10, com a Thábata). **No fixo esse recorte não foi decidido.** Consequência concreta: num Pet Shop de **um banhista só** (o caso comum do fixo informal), `para_todos` nunca é verdadeiro — o tutor de dois pets só vê `[Só o Thor]` `[Só a Mel]` e não consegue os dois numa reserva pela tela. Opções: **(a)** manter só paralelo e registrar em §3.1 que o sequencial do fixo também é §8.9; **(b)** oferecer o sequencial na ordem do carrinho a partir do início escolhido (*"14h Thor, 15h Mel"*) — leitura nova no serviço, sem procurar a melhor ordem. ✅ **Decidido em 16/11/2026: a grade do fixo oferece o sequencial** (`multiplos-pets.md` §3.1) → **T-058** | **Antes da T-007** — decisão da Thábata (lista de parada, item 5) |
| G68 | ⚠️ **Confirmação manual do Pix no MVP** *(18/11/2026)*: se o dono esquecer de tocar *"Recebi o Pix"*, o tutor que pagou fica como *"Pagamento pendente"* (3.7.3). Risco registrado, sem decisão. *19/11/2026:* com o prazo de 20 min, o esquecimento agora **expira a reserva** — o risco passa a ser também o G71 | **Teste com o Studio** — observar |
| G69 | **Crédito no app em vez de devolução** *(19/11/2026, `docs/mocks/telas.md` pergunta 12)*. No MVP a devolução é só pelo Pix, feita pelo pet shop em até 24 horas. No step 2, com o gateway, decidir o formato — **crédito com o pet shop** ou **saldo na plataforma** — **depois de ver as exigências legais** (regulação de pagamentos: saldo guardado pela plataforma pode caracterizar conta de pagamento, `custos.md` §5.3) (8.14) | **Escolha do gateway (step 2)** |
| G70 | **Frases de marca do "Criar conta" são provisórias** *(19/11/2026)*. A frase grande da tela de criar conta (desktop) varia a cada visita entre cinco (`marca-identidade.md` §6.9); saiu *"Banho e tosa sem ligar para ninguém."*. Melhorar com o branding definitivo | **Antes do oficial**, com o nome e o slogan (G16) |
| G71 | ⚠️ **Pix pago depois da expiração de 20 min** *(19/11/2026, `docs/mocks/telas.md` pergunta 12)*: a reserva já expirou, o horário ficou livre e **quem devolve é o pet shop** (pelo Pix, em até 24 h — G65). A tela de *"Reserva expirada"* diz *"Se você já fez o Pix, fale com o {pet shop}."* (3.7.3). Risco registrado, sem decisão | **Teste com o Studio** — observar, junto do **G68** |
 
---
 
## 8. Roadmap (step 2 e step 3)

**8.1 a 8.21 são step 2. A partir do 8.22, step 3** — o que depende de funcionalidade do step
2 já em uso.
 
### 8.1 Taxi dog com preço por distância · 8.2 Avaliação do profissional
 
*Preparação:* política com tipo (`FIXO` | `DISTANCIA`); alvo polimórfico.
 
### 8.3 Acesso individual do profissional — *candidato a monetização*
 
*Preparação:* `Profissional.user_id` já existe e fica nulo.
> **A área de custos (3.9) é o outro candidato**, e provavelmente o mais forte.

✅ *14/11/2026* — **o chat in-app tutor ↔ fornecedor/motorista entra junto com este item** (§6):
sem login individual, não há do outro lado uma pessoa identificada com quem conversar.

✅ *19/11/2026* — **até lá, nenhuma tela personaliza pela pessoa logada** (`docs/mocks/telas.md`,
pendência 6): na agenda, na fila do dia e no taxi dog, **van, profissional e viagem são filtros
guardados no aparelho**, e os textos falam da van ou do profissional, nunca *"você"* (§17.11.12,
§17.11.13). Quando o login individual chegar, a personalização é ganho dele.

✅ *15/11/2026* — **no MVP, motorista e banhista entram como `OPERADOR` da empresa.** Este item
segue no step 2. As telas da fila do dia e do motorista **não personalizam pela pessoa logada**
(`docs/mocks/telas.md`, *Pendências para o designer* 6).
 
### 8.4 · 8.6 · 8.15 — os três que dependem de cobrança avulsa
 
**Taxa por atraso do cliente** · **ajuste de valor durante o atendimento** · **multa de
remarcação tardia**. ⚠️ **Entram juntos**, porque compartilham o mesmo mecanismo, que o MVP
não tem (§4.16). Desenho em `cancelamentos.md` §2.5.

> ✅ ***18/11/2026, Thábata — direção para as cobranças depois do serviço*** (detalhe no step 2):
>
> - **Ajuste visível na chegada** (peso, pelagem): o pet shop registra **antes de começar**, e o
>   tutor **aprova o novo valor pelo app** antes do serviço.
> - **O que só surge depois** (atraso do tutor, remarcação tardia, dano): o pet shop registra
>   **com prova, num prazo curto**; o tutor pode **contestar em 24h úteis**; a cobrança vai para
>   o **cartão salvo** (§14.7).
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
**cartão tokenizado** (§14.7), e **a geração de vagas por padrão semanal**, que já é um
horizonte rolante funcionando.
 
### 8.7 Acréscimo em dinheiro por condição · 8.8 Reconfirmação de peso de filhote
 
Tabelas já existem. **8.8 é tela, não mensagem** (`notificacoes.md` §2.4).
 
### 8.9 Busca automática do melhor arranjo para múltiplos pets

> ✅ *18/11/2026, Thábata (G66, G67 b):* **no Pet Shop, a melhor distribuição entra no MVP** — a
> grade testa as ordens dos pets e as atribuições de profissional, no paralelo e na sequência, e
> o checkout confere o plano escolhido (**T-060**). Seguem aqui o arranjo misto, o "2 de 3" e o
> sequencial entre paradas do Pet Móvel (§17.10).
 
### 8.10 Otimização e composição automática de viagem de taxi dog
 
*Preparação no MVP:* horários reais em **colunas** (3.7.7), não só no log (G12).
> ⚠️ **Não confundir com roteirização de van móvel**, **descartada por desenho** (§4.21).
 
### 8.11 Escolha e preferência de profissional · 8.12 Horário por profissional
 
> ✅ **Confirmado como step 2 em 14/11/2026** — com o fixo na onda 1, a pergunta voltou e a
> resposta foi a mesma de 25/08 (§3.5.6).
 
**⚠️ O sistema mostra o trade-off, não escolhe por ele.** *Preparação:*
`RegraDisponibilidade.profissional_id` já existe e o cálculo já o respeita (§10.8 D2) —
**falta a tela**.

*18/11/2026, Thábata:* quando o profissional escolhido não pode no horário, a tela não recusa:
sugere o mesmo horário com outro profissional e o próximo horário do escolhido, e o tutor
decide. A busca da T-060 (plano com restrição de profissional) é a base disso.
 
### 8.13 Inversão da ordem do fluxo
 
**No MVP resolvido pelo filtro opcional** (3.8.7).
 
### 8.14 Outros itens
 
- **Refinar `IDOSO` por raça** — temos `raca_id`; um Border Collie de 8 não é sênior (3.3.2)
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
taxi dog), o que resolve *"qual preço compara"* (3.8.6). **Ordenar por disponibilidade** (quem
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
**Feito na E3.3b**: `BuscaSemResultado` (§3.8.8).

✅ *14/11/2026* — **sugestão automática de van** pelo que já está declarado (*"a Van 2 já está em
Santo André às 15h; quer ela também às 17h?"*): **sugere, nunca decide**, sobre a escolha
opcional do 3.5.5.2. **Sugestão por GPS, só com app nativo** (§5, §7 de `notificacoes.md`).
 
### 8.21 ~~Escolher a van nominalmente ao abrir a vaga~~ — ✅ *entrou no MVP em 14/11/2026 (E4)*
 
~~*Preparação:* `Agendamento.van_id` já existe e já é editável. **Zero migração.**~~

Saiu do step 2: a escolha **opcional** da van na vaga está no 3.5.5.2, com o desenho no
3.5.5.10. **Exige migration** (as duas tabelas de ligação) — a preparação acima não bastava,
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
   pendente não serve para nada além do convite. §16.7.
2. **Pagamento.** Os banhos programados pelo dono ficam **"aguardando o cliente"** até ele
   ativar e pagar (ou cadastrar cartão, §14.7) — mantém o pagamento antecipado (3.6.5).
3. **Comissão sobre cliente trazido pelo próprio fornecedor** — menor, carência ou igual.
   **Decisão de negócio antes de construir.**
4. **Depende do agendamento recorrente (8.5)** — desenhar junto.

**Avaliação do espaço no modelo — *15/11/2026*: não reservar agora.** A regra *"nunca adiar o
espaço"* (§1) protege contra migração destrutiva ou com preenchimento ambíguo. Aqui não há
nenhum dos dois:

- **Um campo `origem_cadastro` (`PROPRIO` | `CONVIDADO_FORNECEDOR`) entra depois com
  `default=PROPRIO`, e o default é exatamente verdadeiro** para toda linha que existir até lá —
  todo tutor do MVP se cadastrou sozinho. É um `AddField` comum.
- **O cadastro pendente provavelmente nem mora em `PerfilCliente`.** A conta do tutor exige
  celular, e-mail e senha, com **celular e e-mail únicos** (§17.11.8) — e o mesmo tutor pode ser
  cliente de dois pet shops, que mandariam dois convites para o mesmo celular. O desenho que
  se insinua é uma **entidade própria do convite**, com dono (`Empresa`, isolada como no §16.1)
  e **apagável no prazo** (apaga, não anonimiza: não há transação a preservar, §16.4), que na
  ativação cria ou encontra a conta. Nesse desenho, nada no MVP precisa mudar.

**Perguntas que o desenho vai ter que responder** *(registradas, não decididas)*:

- **O banho "aguardando o cliente" segura a vaga?** Hoje a única coisa que trava slot sem
  pagamento é `AGUARDANDO_PAGAMENTO`, por **20 minutos** (3.7.3, §10.2). Segurar dias sem
  pagamento é outra regra — e quem perde se o cliente nunca ativar é o próximo tutor que
  queria aquele horário.
- **Quem é o controlador do dado pendente** — o pet shop, que digitou, ou a plataforma? §16.7.
 
---
 
## 9. Insights técnicos — ainda não decididos
 
### 9.1 O que resta
 
**Só o ponto 5 — o gateway.** E ele **não fecha por decisão nossa**: depende das 12
perguntas de §9.3 serem respondidas por escrito pelo comercial.
 
**Não há mais decisão de arquitetura pendente.** O que continua aberto é medição de piloto
(G8, G11, G12, G18, G27, G28, G29, G32, C12, C13) e resposta de terceiro (contador, Meta,
INPI, gateway) — e isso **continuar aberto é o desenho funcionando**, não uma falha.
 
### 9.2 Concorrência e integridade da agenda
 
✅ **Fechado — §10**, com as decisões de abertura da E2 em **§10.8**.
 
### 9.3 Gateway (ponto 5) — critérios eliminatórios

> ✅ **Revisto em 15/11/2026: a escolha do gateway é step 2.** O MVP não tem gateway (Pix direto
> ao fornecedor, §6). As 12 perguntas e os critérios eliminatórios continuam valendo para quando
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
    (G31) — **sem isso não há reconciliação** (§14.5).
| Gateway | Situação |
|---|---|
| **Efí** | ❌ **Eliminado.** Não estorna cobrança já repassada via split |
| **Asaas** | ✅ Único com escrow de prateleira, preço público e KYC de MEI |
| **Pagar.me** | ⚠️ Split só para cliente PSP |
| **Iugu · Zoop · Take Blip** | ⚠️ Sem preço público |
| **Stripe Connect** | ⚠️ Falta confirmar contas conectadas brasileiras |
 
> Números e fontes em `docs/custos.md` §2.
 
---
 
## 10. Ponto 3 — Concorrência e integridade da agenda ✅ *fechado em 27/08 · ampliado em 29 e 30/08* · decisões de abertura da E2 em 16/09 (§10.8) · E2.4 em 17/09 (§10.9) · E2.5 em 21/09 (§10.10)
 
### 10.1 O critério
 
> Ver **§4.19**.
 
### 10.2 As constraints do banco
 
**Quatro, todas no mesmo formato** — possível porque `funcao` é exclusiva (3.2) e porque a
van entrou no `Agendamento` (3.5.5.4):
 
```sql
-- profissional não dá dois banhos ao mesmo tempo (fornecedor FIXO)
ALTER TABLE agendamento ADD CONSTRAINT profissional_sem_sobreposicao
  EXCLUDE USING gist (
    profissional_id WITH =,
    tstzrange(inicio, fim) WITH &&
  ) WHERE (status IN ('AGUARDANDO_PAGAMENTO', 'AGENDADO', 'EM_ANDAMENTO'))
  DEFERRABLE INITIALLY DEFERRED;
 
-- a mesma van não faz dois atendimentos ao mesmo tempo (fornecedor MOVEL)
ALTER TABLE agendamento ADD CONSTRAINT van_sem_sobreposicao
  EXCLUDE USING gist (
    van_id WITH =,
    tstzrange(inicio, fim) WITH &&
  ) WHERE (status IN ('AGUARDANDO_PAGAMENTO', 'AGENDADO', 'EM_ANDAMENTO'))
  DEFERRABLE INITIALLY DEFERRED;
 
-- motorista não dirige duas viagens ao mesmo tempo
ALTER TABLE viagem_taxi_dog ADD CONSTRAINT motorista_sem_sobreposicao
  EXCLUDE USING gist (motorista_id WITH =, tstzrange(janela_inicio, janela_fim) WITH &&);
 
-- veículo de taxi dog não está em duas viagens ao mesmo tempo
ALTER TABLE viagem_taxi_dog ADD CONSTRAINT veiculo_sem_sobreposicao
  EXCLUDE USING gist (veiculo_id WITH =, tstzrange(janela_inicio, janela_fim) WITH &&);
```
 
**`AGUARDANDO_PAGAMENTO` entra na lista** — é o que trava o slot durante os 20 minutos.
 
**E dois CHECKs que fecham o furo do nulo** — *16/09/2026, §10.8 D1.* `profissional_id WITH =`
não compara nulo com nada: sem eles, um agendamento sem recurso escaparia da trava.
 
```sql
ALTER TABLE agendamento ADD CONSTRAINT agendamento_um_recurso
  CHECK (num_nonnulls(profissional_id, van_id) = 1);
 
-- entra junto com a ParadaMovel
ALTER TABLE agendamento ADD CONSTRAINT agendamento_van_com_parada
  CHECK ((van_id IS NULL) = (parada_movel_id IS NULL));
```
 
#### ⚠️ O que a constraint **não** alcança: o teto de vagas
 
`Σ vagas ≤ nº de vans` é **soma entre linhas**. Vai na camada de serviço, **como
bloqueio** — 3.5.5.6.
 
O mesmo vale para **agendamentos ativos ≤ `vagas` da parada** (§10.8 D3b). As duas regras
dependem de lock para valer sob concorrência.
 
> **As duas se complementam:** o teto impede o dono de *prometer* mais do que tem; a
> constraint impede o sistema de *alocar* a mesma van duas vezes.
 
#### ⚠️ Por que `DEFERRABLE`
 
O motivo é o **remanejo**: quando o dono troca a Amanda e o Rafael de lugar — ou a van 1 e
a van 2 — o estado intermediário da transação sobrepõe os dois.
 
⚠️ **Na criação, a constraint roda `IMMEDIATE`** (§10.8 D1). Adiada, a colisão só aparece no
COMMIT, e não dá para tentar o próximo recurso com savepoint. O `DEFERRED` continua valendo
para o remanejo.
 
### 10.3 O deslize da fila
 
**Gatilho: o relógio, com o clique como atalho.** Mecanismo que depende de disciplina falha
no pet shop atolado — que é exatamente quando o cliente mais precisa ser avisado.
 
**O deslize escreve `inicio_previsto`/`fim_previsto`, nunca `inicio`/`fim`.**
 
⚠️ **Cada van é uma fila independente.**
⚠️ **A partir de 20 min de deslize o cliente é avisado** (`notificacoes.md` §6.3); **a
partir de 1h30 ele é consultado** (`cancelamentos.md` §7).
 
### 10.4 O motor de tempo — broker no Postgres
 
| Tarefa | Frequência | Onde a regra mora |
|---|---|---|
| Expirar `AGUARDANDO_PAGAMENTO` — *no MVP desde 19/11/2026: o Pix sem "Recebi o Pix" em 20 min (**T-067**)* | a cada minuto | 3.7.3 |
| **Reconciliar pagamentos pendentes** | a cada N min | §14.5 |
| **Varrer a régua de notificações** | a cada minuto | §15.1 |
| Checar atraso de 1h e de 1h30 | contínua | `cancelamentos.md` §7 |
| Fechar o repasse semanal | segunda-feira | `cancelamentos.md` §6.2 |
| **Reconciliar saldo com o extrato do gateway** | semanal | §14.5 |
| **Estender o horizonte de vagas** — com o lock do teto (§10.8 D3) | diária | 3.5.5.5 |
| **`pg_dump` para o R2** | semanal | §13.6 |
| **Gravar o próprio sinal de vida** | a cada minuto | §13.5 |
 
**Fila com broker no próprio Postgres** (`django-q2` ou `huey`), não Celery + Redis.
Quando algo falhar às 23h de domingo **há um lugar só para olhar**.
 
⚠️ **Cron do provedor foi descartado.** ⚠️ **Expirar não pode ser preguiçoso.**
⚠️ **Isso exige um segundo processo em produção** — §13.2.
 
⚠️ **Metade desta tabela existe porque o sistema não pode confiar cegamente em terceiro nem
em si mesmo** — §4.23.
 
### 10.5 Reserva multi-pet é tudo ou nada
 
> *"Às 14h só há vaga para um pet."*
> `[ 14h só o Thor ]` `[ 15h os dois ]` `[ Ver outros horários ]`
 
⚠️ **No móvel, "duas vagas às 14h" significa duas vans** — dois pets em paralelo, em
veículos diferentes, no mesmo endereço.
 
### 10.6 Quando a constraint rejeita
 
> *"Esse horário acabou de ser ocupado."* — e a grade recarrega, sem o horário.
 
Nunca "erro interno". ✅ Vale para `ExclusionViolation` **e** para `DeadlockDetected` (§10.8).
 
### 10.7 Isolamento e ordem de lock
 
**A constraint é o que permite ficar em `READ COMMITTED`.**
**Ordem consistente de lock** — *revista em 16/09/2026, §10.8 D4:*
 
- **inserção:** `(inicio, recurso_id)` — o que duas transações concorrentes disputam é o par
  recurso × horário;
- **linhas existentes** (`FOR UPDATE`): `(inicio, id)`;
- **entre tabelas:** `Fornecedor` → `ParadaMovel` → `Agendamento` — cadeia completa em §10.9.
 
### 10.8 Decisões de abertura da E2 ✅ *16/09/2026*
 
| # | Pergunta | Decisão |
|---|---|---|
| D1 | Quando o recurso é atribuído? | **Na criação**, em `AGUARDANDO_PAGAMENTO`. CHECK `agendamento_um_recurso`. `SET CONSTRAINTS … IMMEDIATE` na criação; `DEFERRED` no remanejo. **Primeiro livre, por ordem de cadastro**. ✅ *Revisto em 14/11 para o móvel:* primeiro livre **na ordem de preferência da van escolhida** — escolhidas desta parada → livres não escolhidas em parada sobreposta → escolhidas de outra (3.5.5.10). Sem escolha, segue a ordem de cadastro |
| D2 | Capacidade do fixo | **Derivada** dos profissionais `ATENDE`. O cálculo respeita `RegraDisponibilidade.profissional_id` quando preenchido e desconta `Bloqueio`. **Sem tela nova** — regra por profissional via Admin |
| D3 | Concorrência do teto Σ vagas ≤ vans | `SELECT FOR UPDATE` no `Fornecedor`, em todo caminho que altera o teto — **inclusive desativar `Van`** |
| D3b | Agendamentos ativos ≤ `vagas` da parada | `SELECT FOR UPDATE` na `ParadaMovel` antes de contar. Multi-pet trava uma vez e conta +N |
| D4 | Desempate da ordem de lock | `(inicio, recurso_id)` nas inserções; `(inicio, id)` em linhas existentes |
 
**Descartados:** atribuir no pagamento (anula §10.2) · `SERIALIZABLE` (retentativa no app
inteiro, contra §10.7) · advisory lock (chave invisível no ORM) · contador `vagas_ocupadas`
com CHECK (denormalização que diverge) · desempate pelo uuid do agendamento (não é comum
entre transações concorrentes) · vagas declaradas no fixo (contra §4.22).
 
**Tradução de erro:** `ExclusionViolation` e `DeadlockDetected` viram a mensagem de §10.6 —
nunca "erro interno".
 
### 10.9 Decisões de construção da E2.4 — *17/09/2026*
 
- **A** — No móvel o agendamento ocupa a vaga inteira: `fim = inicio + duracao_vaga` (a mesma janela
  do teto; o deslocamento é invisível, §4.22).
- **B** — Serviço com duração maior que a vaga → recusa.
- **C** — ~~O serviço de criação recebe a duração já composta~~ — **substituída na E3.2a**:
  `criar_reserva` agora COMPÕE o atendimento internamente, antes de qualquer lock (§3.4.9).
- **D** — Antecedência mínima e máxima (3.5.7) é conferida na criação, com parâmetros configuráveis
  (§4.12): `ANTECEDENCIA_MINIMA_MINUTOS = 30` e `ANTECEDENCIA_MAXIMA_DIAS = 30` — "1 mês" vira 30 dias,
  o mesmo horizonte da remarcação.
- **E** — No fixo, a criação trava o `Profissional` escolhido (`FOR UPDATE`); criar `Bloqueio` de
  profissional trava o mesmo registro. Fecha a corrida reserva × bloqueio. **E o outro lado de
  "agenda livre, reserva travada" (3.5.3):** bloqueio com agendamento ativo dentro de `[inicio, fim)`
  é **recusado** — fechar horário com reserva é "fechar o dia" (`cancelamentos.md` §5.1), fora desta
  etapa. Bloqueio da **loja inteira** trava todos os `ATENDE` ativos, em ordem de id. **O Admin do
  `Bloqueio` passa pelo serviço**, como o da `ParadaMovel`.
- **F** — Móvel sequencial: o pet seguinte vai numa parada posterior e tenta primeiro a van do pet
  anterior (`multiplos-pets.md` §3.3). ✅ *14/11/2026:* **vale mesmo que a vaga seguinte tenha
  outra van escolhida** — a van que já está no endereço ganha da escolha da vaga, se estiver
  livre (3.5.5.10).
- **G** — Remanejo e `AgendamentoEvento` são E2.5.
- **Ordem de lock completa:** `Fornecedor` → `ParadaMovel` → `Van`/`Profissional` → `Agendamento`;
  recursos em ordem de `(inicio, id)`. A criação não pede `FOR UPDATE` no `Fornecedor` — não mexe no
  teto. O lock do candidato vive num **savepoint**: desfeito, solta o lock e tenta o próximo. ⚠️ O
  lock é na linha do recurso, sem dimensão de horário — reserva multi-pet ainda pode cruzar com
  outra; `DeadlockDetected` é o que §10.6 já traduz.
- ⚠️ **Toda constraint imediata na criação — `SET CONSTRAINTS ALL IMMEDIATE`, não só as duas de
  §10.2.** A FK do Django é `DEFERRABLE INITIALLY DEFERRED`, e o lock implícito dela (`KEY SHARE` na
  linha referenciada) só entraria no `COMMIT`, **fora da ordem da cadeia**: a reserva, já segurando a
  `Van`, esperaria o `Fornecedor`, que `desativar_van`/`editar_parada` seguram com `FOR UPDATE`
  enquanto esperam a `Van`/`Parada` — deadlock, que o teste de concorrência reserva × `desativar_van`
  pegou na primeira rodada. Imediata, a FK trava o `Fornecedor` no **primeiro INSERT (a `Reserva`)**,
  no topo da cadeia. Os nomes das duas constraints continuam contrato — do remanejo (E2.5) e dos
  testes.
- **Parâmetros (§4.12):** registro único em `nucleo/parametros.py` — nome, valor e seção do documento —
  lido por `parametro("NOME")`, **sem** override por settings/env: o mesmo valor em teste, dev e
  produção; mudar é um commit. O acessor é o ponto único para trocar a fonte por tabela editável
  depois (G11) sem mexer em quem chama. Constante de **estrutura** (o passo de 30 min da grade) não é
  parâmetro e não mora lá.
 
### 10.10 Decisões de construção da E2.5 — *21/09/2026*
 
Eventos (3.7.5), máquina de estados (3.7.2) e remanejo — o que o §10.9 G deixou marcado.
 
#### 1 — O log é append-only **por trigger no banco**, não por convenção de código
 
`AgendamentoEvento` é a prova de quem-fez-o-quê numa contestação (3.7.5). Promessa em
docstring não sobrevive a um `.update()` distraído três etapas à frente, então a recusa
desce para o banco: um trigger `BEFORE UPDATE OR DELETE ... FOR EACH ROW` que levanta
exceção. É a primeira `RunSQL` do projeto — com `reverse_sql`, como toda migration daqui.
 
> ⚠️ **`TRUNCATE` fica livre de propósito.** Trigger de linha não dispara em `TRUNCATE`, e é
> justamente `TRUNCATE` que o teardown de teste `transaction=True` e o `flush` usam. Bloquear
> também o `TRUNCATE` quebraria os testes de concorrência da E2.3 e da E2.4.
 
> ⚠️ **Consequência obrigatória: as FKs do evento são `PROTECT`.** `SET_NULL` emitiria
> `UPDATE` e `CASCADE` emitiria `DELETE` na tabela de log — e o trigger transformaria "apagar
> um usuário" em erro de banco. Combina com §16.4: conta se anonimiza, não se apaga.
 
**`ERRCODE = 'restrict_violation'` e `CONSTRAINT = 'agendamento_evento_append_only'` no
`RAISE`**, para a violação chegar como `IntegrityError` com `diag.constraint_name`
preenchido — igual às outras travas da agenda, e legível pelo mesmo helper de teste.
 
#### 2 — Transições numa tabela única, e `tipo` não repete o status
 
A máquina do 3.7.2 vira **um dicionário só** no serviço (`TRANSICOES`), fonte única do que é
permitido. **Inclui `EM_ANDAMENTO → NAO_COMPARECEU`**, que o diagrama desenha e a operação
confirma: no móvel a van chega ao endereço, o fornecedor marca início, e ninguém atende a
porta — o prazo do cliente (`cancelamentos.md` §4.1) vence depois disso.
 
```
AGUARDANDO_PAGAMENTO → AGENDADO · EXPIRADO
AGENDADO             → EM_ANDAMENTO · CANCELADO · NAO_COMPARECEU
EM_ANDAMENTO         → CONCLUIDO · NAO_COMPARECEU
terminais: CONCLUIDO · CANCELADO · EXPIRADO · NAO_COMPARECEU
```
 
**`tipo` diz que espécie de mudança foi, não qual status** — `CRIADO`, `TRANSICAO`,
`REMANEJADO`, `REAGENDADO`. Se `tipo` repetisse o nome do status, `tipo = CANCELADO` com
`para_status = CONCLUIDO` seria representável: dois campos para o mesmo fato, livres para se
contradizer. Um CHECK amarra `tipo` à nulidade de `de_status`/`para_status`.
 
> ⚠️ **Transição de status não pode colidir com a trava de sobreposição.** Toda transição ou
> permanece em `STATUS_ATIVOS` ou sai dele — **nenhuma entra**. Por isso `transicionar` não
> mexe em `SET CONSTRAINTS`, ao contrário da criação (D1) e do remanejo.
 
#### 3 — Cancelamento sem dinheiro, com a antecedência gravada no evento
 
A E2.5 muda status e grava log; **estorno, retenção e `MovimentoFinanceiro` são E5** (§14). O
que nasce agora é o número que a E5 não conseguiria recomputar depois — o corolário de
captura do §4.13.
 
```
dados["antecedencia_minutos"] = (agendamento.inicio − agora()) em minutos
```
 
**Contra `inicio`, nunca contra `inicio_previsto`** (§4.17, §3.6.9): a âncora é o que foi
combinado. **Inteiro, não fração de hora** — a borda que decide 0% × 25% é 4h = **240 min**, e
arredondar float move dinheiro. **O sinal é preservado:** cancelar depois do horário dá
negativo, e isso é informação.
 
> ⬜ **Fica adiado, e é adiamento registrado, não esquecimento:** a **guarda de prazo do
> `NAO_COMPARECEU`** — o fornecedor só pode declarar depois de `fim do bloco + tolerância` e
> até o fim do dia (`cancelamentos.md` §4.1, §4.2) — e o **motivo obrigatório de lista fechada
> no cancelamento do fornecedor** (C7, `cancelamentos.md` §5.2). Os dois pertencem ao painel e
> a "fechar o dia" (§5.1). O enum de motivo já existe no modelo; o que falta é a obrigação.
> Enquanto isso, **o Admin não expõe `status`** — não há porta aberta.
 
#### 4 — O remanejo troca o recurso e **nunca** o horário
 
`inicio`, `fim` e `parada_movel` ficam fora do `update_fields`, e no Admin são readonly: a
garantia é estrutural, não uma regra que alguém precisa lembrar. **Remarcação — mudar o
horário combinado — é 3.7.6 e fica fora da E2 inteira.**
 
**É aqui que o `DEFERRABLE` do §10.2 se paga.** Trocar a Amanda com o Rafael passa por um
estado intermediário sobreposto, que só é legal se a conferência esperar o fim:
 
```
remanejar_em_lote([(a1, rafael), (a2, amanda)])
    SET CONSTRAINTS profissional_sem_sobreposicao, van_sem_sobreposicao DEFERRED
    os dois UPDATE, em ordem (inicio, id)
    SET CONSTRAINTS ... IMMEDIATE      ← confere AQUI, dentro do serviço
```
 
**O `IMMEDIATE` no fim do lote é o que mantém a promessa do §10.6.** Sem ele a colisão
apareceria no `COMMIT` de quem chama — depois do `save_model` do Admin, fora de qualquer
tradução, ou seja, "erro interno". Os nomes das duas constraints são contrato desde §10.9, e
este é o uso previsto.
 
**Ordem de lock:** `Van`/`Profissional` → `Agendamento`, subconjunto da cadeia do §10.9 na
mesma ordem. Não trava `Fornecedor` nem `ParadaMovel` — o remanejo não mexe no teto
Σ vagas ≤ vans nem na contagem de vagas da parada. O lock da `Van` é o que o faz correr
direito com `desativar_van`, que trava a mesma linha.
 
> ⚠️ **O remanejo não confere `RegraDisponibilidade` nem `Bloqueio`.** A agenda é do
> fornecedor, e remanejar é o ato dele de **sobrepor a própria declaração** (§4.21) — bloquear
> seria o sistema discutindo com quem já decidiu. O que continua valendo é o que ele não pode
> desfazer: a trava de sobreposição no banco e a aptidão do recurso (ativo, do mesmo
> fornecedor, `ATENDE` — §3.2, quem dirige não dá banho).
 
**Remanejar para o recurso que já está lá é no-op silencioso, sem evento** — senão salvar o
form do Admin sem tocar no campo viraria erro.
 
#### 5 — `confirmacao` nasce `AGUARDANDO`, e a E2.5 não escreve nela
 
O campo entra agora porque é do 3.7.1 e porque o painel o exibe; **quem o escreve é o motor de
notificações (E6, §15)**. `NAO_RESPONDEU` é materializado, não derivado — e a confirmação
continua sendo **termômetro, não portão**: ela não participa de nenhuma transição.
 
**Descartados:** `tipo` do evento espelhando o nome do status (dois campos para o mesmo fato)
· antecedência em coluna própria (§3.7.7 pede coluna para o que é **computado em massa**; a
retenção é por agendamento) · antecedência em horas com float (arredondamento na borda das 4h)
· `remanejar` conferindo no `COMMIT` de quem chama (500 no Admin, contra §10.6) · permitir
criar `Agendamento` pelo Admin (segunda porta em volta de `criar_reserva`).
 
---
 
## 11. Agenda de decisões
 
1. ✅ **Stack** — 24/08/2026
2. ✅ **Modelagem de dados** — 27/08, ampliada até 07/09 (3.1 a 3.9)
3. ✅ **Concorrência e integridade da agenda** — 27/08, ampliada em 29 e 30/08 (§10)
4. ✅ **Modelo financeiro** — **07/09/2026, §14**
5. ⬜ **Gateway de pagamento** — ⚠️ **não fecha por decisão nossa**: depende das 12
   perguntas de §9.3 respondidas por escrito. ✅ **Revisto em 15/11/2026: step 2** — o MVP não
   tem gateway (§6)
6. ✅ **Motor de notificações** — **07/09/2026, §15**
7. ✅ **Hospedagem, ambientes e observabilidade** — 31/08/2026, §13
8. ✅ **Segurança, isolamento e LGPD** — **07/09/2026, §16**
9. ✅ **Etapas de construção** — E0 a E7, no vocabulário do topo
10. ✅ **Estratégia de uso do Claude Code** — §12 · aberturas da E2 em 16/09 (§10.8)
---
 
## 12. Protocolo: onde decidir, onde construir ✅ *fechado em 29/08/2026*
 
| Onde | O quê |
|---|---|
| **App do Claude / Cowork** | decidir · comparar trade-off · pesquisar preço e norma · escrever e revisar `docs/*.md` · priorizar |
| **Claude Code (terminal)** | **tudo que toca arquivo do repositório** |
 
**Se o resultado é um arquivo versionado no Git, é Claude Code.** Se é uma decisão, é
conversa. **A decisão fechada vira parágrafo em `docs/` antes de virar código.**
 
> ⚠️ **A conversa de 30/08 é o melhor argumento a favor dessa regra.** O desenho da agenda
> do móvel mudou **três vezes** numa hora. Se a primeira versão tivesse virado migration,
> seriam duas migrations de correção e uma tabela com campo morto.
 
### 12.1 Disciplina de sessão
 
- **Uma tarefa = uma sessão = um commit revisável.** `/clear` entre tarefas.
- **Plan mode antes de executar.**
- **Nunca aceitar migration sem ler.**
- **Subagente só onde há julgamento** — configuração com teste objetivo não se beneficia, e
  cada subagente reconstrói o contexto do zero. *(Aprendido na E0: dois subagentes de
  exploração num item de seis arquivos estouraram o limite de sessão.)*
- **Avaliar o Max** na segunda vez que bater o teto com trabalho esperando.
### 12.2 O que construir no `.claude/` do repositório
 
| O quê | Faz | Quando |
|---|---|---|
| **Skill `nova-entidade`** | UUID público, UTC, snapshot onde §4.7 manda, três estados onde §4.9 manda | **E1** |
| **Skill `guarda-de-escopo`** | responde se a tarefa é onda 1, onda 2 ou step 2, **citando o documento** | **E1** |

> ⚠️ **14/11/2026 — as ondas mudaram** (topo deste documento, §17.11.4): onda 1 = Pet Móvel,
> Pet Shop e taxi dog; onda 2 = distância em km, ordenação, geolocalização e avaliação na busca;
> curadoria de bairro antes do piloto. O `guarda-de-escopo` (hoje um **subagente**,
> `.claude/agents/guarda-de-escopo.md`) trazia a definição antiga escrita no próprio arquivo —
> *onda 1 = só o móvel; onda 2 = taxi dog, fixo, distância e ordenação* — e foi **atualizado em
> 14/11/2026**, passando a ler também o §17.11.4.
| **Subagente `revisor-financeiro`** | revisa mudança que toca dinheiro contra §14 inteiro — invariante soma zero, idempotência, reconciliação | **antes de E5** |
 
> ⚠️ **Corrigido em 10/09/2026: o hook de pre-commit não é `.claude/`, é git
> hook versionado (`.githooks/`).** Hook em `.claude/` só intercepta commit
> feito pelo Claude Code — commit direto no terminal passaria direto. Git
> hook cumpre "barra commit vermelho" dos dois lados. Setup e limitações em
> `claude/ambiente-desenvolvimento.md`.
>
> *(24/09/2026, E3.x2)* O hook roda **grep de segredo → `ruff check` → `pytest`**, e o CI
> roda `ruff check` antes do `pytest`. O ruff é só `E9` + `F` — erro real, sem isort e
> sem formatter.
 
### 12.3 O que fazer no Claude Code **primeiro** — ✅ **E0 FECHADA EM 11/09/2026**
 
1. ✅ `docker-compose.yml` com Postgres 16 e `btree_gist` — validado: 16.15, `\dx` lista a extensão.
2. ✅ `django-admin startproject`, 9 apps, `<app>/services.py` desde o primeiro commit, `contas.Usuario` antes do primeiro `migrate`.
3. ✅ Tailwind v4 via CLI + HTMX estático — §13.9.
4. ✅ `pytest` + testes que guardam decisão + GitHub Actions — verde no primeiro run.
5. ✅ **Deploy do esqueleto: web + `/health/`** — §13. *(Worker adiado para a E5, G35.)*
6. ✅ Hook de pre-commit — git hook em `.githooks/`, testado nos dois sentidos.
**Nada de modelo de dados ainda** — E1 começa quando E0 estiver verde no CI e no ar.
**Os dois requisitos foram cumpridos em 11/09/2026.**
 
---
 
## 13. Ponto 7 — Hospedagem, ambientes e observabilidade ✅ *fechado em 31/08/2026*
 
### 13.1 A escolha
 
```
app      Render Web Service Starter        região Ohio
worker   Render Background Worker Starter  região Ohio          ← 13.2
banco    Neon Launch                       aws-us-east-2        ← 13.3
mídia    Cloudflare R2 · erros Sentry · e-mail Resend
```
 
**Por que gerenciado e não VPS próprio.** Economiza R$ 100 e cobra em **noites**. Com
10–15 h/semana fora do CLT, noite é o recurso escasso.
 
**Por que Neon e não Render Postgres.** O Neon tem **branching**: clonar produção e testar
migration contra dado real, **sem servidor de staging**. É o que sustenta 13.4.
 
### 13.2 ⚠️ O app são dois serviços, não um
 
O motor de tempo roda um `qcluster` **separado do web**: mais US$ 7/mês.
 
**Descartado: rodar os dois no mesmo container.** Economizaria R$ 36 e custaria caro no
primeiro incidente — log misturado, você não sabe qual processo morreu.
 
⚠️ **O worker importa os mesmos serviços que a view** (§4.1).
 
> ⚠️ **Nesta etapa (E0) sobe só o WEB — fechado em 10/09/2026.** O Background Worker não
> tem plano gratuito, e ainda não haveria o que ele executasse: a tabela do §10.4 (expirar
> pagamento, varrer notificação, reconciliar, repasse) só existe a partir da E5. O worker
> entra junto com a primeira tarefa agendada de verdade — G35.
>
> **Consequência no `/health/` desta etapa:** ele confere só o banco. Não escreve o
> heartbeat do worker agora — seria código morto, e §13.5 já avisa que 200 com worker
> morto é pior que nada; sem worker, não há o que checar.
>
> **Mesma lógica para o `pg_dump` semanal (§13.6):** é tarefa de worker, entra com ele.
> Sem conta no R2 ainda.
 
### 13.3 ⚠️ Região — a armadilha e a escolha
 
**O Render não tem região no Brasil. O Neon tem São Paulo.**
 
| Arranjo | Consequência |
|---|---|
| ❌ Render Virginia + Neon `us-east-1` | plano gratuito do Neon não oferece `us-east-1` |
| Render Ohio + Neon `aws-us-east-2` | ✅ **escolhido** — banco a ~1 ms; ~120 ms Brasil→EUA |
| ❌ Render Virginia + Neon São Paulo | **cada query cruza o equador** |
| São Paulo + São Paulo | melhor latência, mais operação |
 
**O que precisa estar perto do banco é o app, não o usuário.**
 
> ✅ **Corrigido em 11/09/2026: Virginia era o meio, não o fim.** O plano gratuito do Neon
> não tem `us-east-1` (N. Virginia) — só `aws-us-east-2` (Ohio). A decisão original era
> **app e banco na mesma região**; o Render acompanha o banco, não o contrário. Arranjo
> final: **Render Ohio + Neon `aws-us-east-2`**.
 
⬜ **G29 — medir no piloto.** Se atrapalhar, a saída é Fly.io/GRU, e **o app não muda**.
 
### 13.4 Ambientes — dois agora, três a partir da E5
 
```
E0 → E4     local (Docker) + produção
E5 → ...    local + STAGING + produção
```
 
**Um ambiente que mente é pior que não ter.** Staging entra na E5 porque **o gateway manda
webhook**, e testar webhook contra `localhost` exige túnel.
 
**Até lá o branch do Neon cobre o caso perigoso.**

> ✅ **Revisto em 15/11/2026 — ambiente de demonstração no MVP; staging vai para o step 2.**
> O teste do MVP roda num **ambiente de demonstração**: **serviço Render separado + branch do
> Neon**, com **dados fictícios**. O seed só roda ali, liberado por **variável explícita**, e
> **nunca em produção**. Construção: **T-005** (e T-043). O staging com webhook era da E5, que
> foi para o step 2.
>
> ✅ **Como ficou — 17/11/2026 (T-005):**
> - **`PETHUB_AMBIENTE`** (`desenvolvimento` · `demonstracao` · `producao`) é configuração.
>   Se falta, vale `producao`, como o `DEBUG`. Valor inválido quebra o boot. Ele vira o
>   `environment` do Sentry, que é o que separa os eventos da demonstração dos de produção no
>   mesmo projeto.
> - **A trava do seed olha o banco, não o `DEBUG`** (A11). O seed recusa em três casos: em
>   `producao`; quando `SEED_DEMO_BANCO` não nomeia o `<host>/<banco>` conectado; e quando o
>   banco tem qualquer conta fora de `@pethub.test`. Esse último veio da revisão de segurança:
>   a variável sozinha não pega quem copia a string do branch errado para as duas variáveis.
>   Por isso **o banco da demonstração nasce vazio**: um banco `pethub_demo` novo dentro do
>   branch, e não os dados copiados de produção.
> - **O `admin` do seed tem senha própria**, fora da tabela entregue a quem testa (revisão de
>   segurança). O superusuário vê todas as empresas, tutores e endereços.
> - **`pethub-demo` no `render.yaml`**, plano **Free**, acompanhando a `main`. O plano foi
>   decidido com a Thábata em 17/11: sobe para Starter quando o teste começar (G30). O seed
>   roda **da máquina local**, apontado para o branch `demonstracao` do Neon, e não no build:
>   a senha sai no terminal de quem roda, e um deploy não troca as senhas. Passo a passo em
>   `claude/testar-telas.md`.
> - **Rota `/demonstracao/erro/`**, só em `demonstracao` e só para superusuário (404 fora
>   disso, inclusive para anônimo). Serve para conferir o G51 num evento real. Não tem limite de
>   chamadas, o que é aceito porque só a equipe chega até ela. O rate limit geral é o G52 (T-041).
> - **Sem worker** no `pethub-demo`: ele sobe com a T-021.
 
### 13.5 ⚠️ Observabilidade — o sinal de vida do worker é o item nº 1
 
```
o worker grava um timestamp a cada minuto
GET /health/  → mais de 5 min sem sinal: responde 503
um monitor de uptime bate no /health/ e avisa
```
 
| O quê | Quando |
|---|---|
| **Sentry** — free, 5.000/mês | ✅ **E0** |
| **`/health/`** — banco na E0, sinal de vida do worker na E5 (G35) | ✅ **E0** (parcial) |
| **Monitor de uptime** | ⬜ **E0** — pendente |
| **Alerta de `pg_dump` que falhou** | ~~**E5**, com o worker~~ → **antes do oficial, com o worker (T-021)** *(15/11/2026)* |
| **Alerta de horizonte de vagas curto** | **E4** |
| **Alerta de reconciliação com divergência** | ~~**E5**~~ → **step 2** *(15/11/2026 — sem gateway no MVP)* |
| **Taxa de falha de entrega de mensagem** | **E6** |
 
⚠️ **O `/health/` não pode consultar só o banco.** Um 200 com o worker morto é pior que
não ter health check. *(Vale a partir da E5 — antes disso não existe worker; G35.)*
 
### 13.6 Backup — o G1, mais uma segunda linha
 
**G1:** sair do plano gratuito **antes do primeiro dinheiro real**.
 
**E o PITR não cobre tudo** — ele não protege contra perder acesso à conta. Um `pg_dump`
semanal para o **R2** é a única cópia que não depende do provedor. ⚠️ **E precisa avisar
quando falhar.**
 
### 13.7 Segredos, domínio e CI
 
- **Nada de credencial no repositório** — `claude/ambiente-desenvolvimento.md`.
- **Conferir segredo com `echo ${#VAR}`.**
- **Segredo de produção nem é gerado dentro da sessão do Claude Code** — quando o provedor
  souber gerar (`generateValue` no Render), ele gera; o que ninguém viu não vaza.
- **Toda conta no e-mail da empresa**, nunca pessoal (G22).
- **Deploy automático do `main`, só depois do CI verde** — *25/09/2026*. **A porta do
  deploy é o CI, não o merge:** o `render.yaml` declara `autoDeployTrigger: checksPass` no
  `pethub-web`, e o Render só publica o commit da `main` cujos checks do GitHub passaram.
  **Branch protection do GitHub não se aplica** — repo privado no plano free não tem —,
  então nada impede um commit vermelho de chegar à `main`; o que ele não faz é chegar à
  produção.
  - O CI roda também no **push da `main`**, não só no PR: é no commit da `main` que o
    Render procura o check. **Commit sem nenhum check não é publicado.**
  - ⚠️ O Render conta `skipped` e `neutral` como aprovado. Filtro de caminho ou condição
    que pule o job na `main` abre a porta sem avisar.
### 13.8 Por que isso é fácil de trocar depois
 
| Peça | Como se troca |
|---|---|
| Banco | `pg_dump` · nenhum recurso exclusivo do Neon |
| App e worker | qualquer lugar que rode container Django |
| Mídia | R2 é S3-compatível |
| Crescer | **trocar de plano, não de arquitetura** |
 
> ⚠️ **A linha que cresce mal não é técnica:** o escrow cobra **por subconta**, não por
> faturamento. Por isso **desativar subconta de fornecedor inativo é decisão de produto**.
>
> ⚠️ **E o fluxo nativo do Neon foi recusado por desenho** — `neon.ts`, `neon deploy`,
> driver serverless e o MCP deles criariam um caminho de deploy concorrente com o Render
> e amarrariam o app ao provedor, contra o §4.4. Do Neon usa-se **só a connection string**,
> direta (sem `-pooler`: o pooler é pgbouncer em modo transação, e o psycopg 3 usa prepared
> statements — a combinação quebra de forma intermitente). O **branching** é o único
> recurso deles que interessa, e é E5, pelo painel.
 
### 13.9 `static/css/output.css` vai para o Git — *fechado em 10/09/2026*
 
**Motivo:** a imagem de produção do Render fica só Python, sem Node. Buildar o CSS no
deploy para gerar um arquivo que só muda quando um template muda não paga a complexidade
de ter Node na imagem.
 
**Como funciona:** Tailwind v4 via `@tailwindcss/cli`, sem `tailwind.config.js`. A
varredura de classes é **declarada, não automática** — `static/css/input.css` tem
`@source` explícito apontando para `templates/` e `nucleo/`. Deixar a v4 detectar sozinha
dependeria de onde o build é invocado; como `input.css` mora em `static/css/`, a raiz
errada geraria um `output.css` sem nenhuma utility, a página perderia o estilo, e nenhum
teste que só confira "o arquivo existe e é referenciado" pegaria isso — é o §4.23 de novo,
falha silenciosa.
 
`npm run build` gera `static/css/output.css` (minificado) e copia `htmx.min.js` de
`node_modules/htmx.org/dist/` para `static/js/`. Os dois arquivos gerados **e**
`package-lock.json` vão para o Git; `node_modules/` não. O teste de fumaça em
`tests/test_frontend.py` verifica que `output.css` contém a regra de uma classe usada no
template — pega tanto `@source` mal configurado quanto CSS desatualizado esquecido antes
do commit.
 
### 13.10 `settings.py` fail-closed — *fechado em 10/09/2026*
 
Arquivo único de settings, dirigido por variável de ambiente (`python-dotenv` +
`dj-database-url`). Quebrar em `base`/`production` não paga a complexidade: o que muda
entre ambientes já são variáveis.
 
O que **não** é aceito em silêncio:
 
- `DJANGO_SECRET_KEY` ausente **derruba o boot** com `ImproperlyConfigured`. O fallback de
  desenvolvimento só vale quando `DEBUG=True` — nunca assinar sessão e CSRF com segredo
  público.
- `DJANGO_DEBUG` tem default **`False`**. Esquecer a variável num ambiente novo não pode
  acender debug sozinho.
- `ALLOWED_HOSTS` e `CSRF_TRUSTED_ORIGINS` vêm de env, nunca vazios.
- Com `DEBUG=False`: `SECURE_SSL_REDIRECT`, `SECURE_HSTS_SECONDS` (**3600** — G36),
  `SESSION_COOKIE_SECURE`, `CSRF_COOKIE_SECURE` e `SECURE_PROXY_SSL_HEADER` (o Render fica
  atrás de proxy).
- `sentry_sdk.init` só roda com `SENTRY_DSN` presente, e com `send_default_pii=False` — é
  isso que impede uma ferramenta de erro de virar depósito de dado pessoal (§16.3).
É o §16.6 — *"o básico que não se inventa"*.
 
---
 
## 14. Ponto 4 — Modelo financeiro ✅ *fechado em 07/09/2026*

> ✅ **Revisto em 15/11/2026 — este ponto inteiro vale para o step 2.** No MVP o tutor paga por
> **Pix direto ao fornecedor**; a plataforma não toca no dinheiro, **não há gateway** e **não há
> comissão** (decisão antes do oficial, **G64**). Vão para o step 2: gateway, split, subconta,
> escrow, cartão, carteiras, cartão salvo (§14.7), confirmação automática do Pix por webhook
> (§14.3), expiração automática de 20 min (3.7.3), **`MovimentoFinanceiro`** (§14.2) e
> **reconciliação** (§14.5). **Retenção e estorno (`cancelamentos.md`) continuam sendo a regra e
> aparecem nas telas**: no MVP quem aplica é o fornecedor, fora da plataforma, e o sistema grava
> status, origem e antecedência (3.7.4, §10.10 item 3). §6, linhas de 15/11.
 
### 14.1 ⚠️ Quem paga a taxa do gateway — **o fornecedor, e ela sai de quem retém**
 
**Decisão de negócio, tomada em 07/09.** Numa reserva de R$ 290 no cartão (taxa R$ 9,16):
 
| | Fornecedor recebe | Pet Hub fica com | Take líquido |
|---|---|---|---|
| Plataforma absorve | R$ 261,00 | R$ 19,84 | 5,2% |
| Rateio proporcional | R$ 252,76 | R$ 28,03 | 8,0% |
| ✅ **Fornecedor absorve** | **R$ 251,84** | **R$ 29,00** | **8,4%** |
 
**Três razões:** é o que ele **já paga na maquininha**; absorver deixa a plataforma com 5,2%
líquidos, que não paga nem o escrow; e **em linha separada** ele lê *"comissão 10% + taxa do
cartão"*, não *"a Pet Hub cobra 13%"*.
 
#### ⚠️ A condição que a regra precisa
 
Cancelamento com **mais de 4h** retém 0%: a taxa já foi paga e não volta. Se o fornecedor
absorvesse, ele ficaria **negativo num atendimento que nunca existiu**.
 
> **A taxa sai de quem fica com dinheiro da reserva. Se ninguém retém, a plataforma
> absorve.**
 
Tabela completa por desfecho em 3.6.7 e `cancelamentos.md` §3. **O fornecedor nunca fica
negativo** — no pior caso recebe zero. **Isto fecha o C5 pelo mesmo princípio.**
 
#### O efeito colateral, e ele é o melhor da decisão
 
Pix custa **R$ 1,99**; cartão custa **R$ 9,16**. Com o fornecedor pagando, **ele passa a
querer Pix tanto quanto a plataforma** — e um fornecedor que pede Pix ao cliente convence
muito mais que um banner no checkout. A alavanca nº 1 de margem vira **alavanca dos dois
lados**.
 
#### Base da comissão
 
**A comissão de 10% incide sobre o valor total da reserva, incluindo o taxi dog.** É
serviço do fornecedor como qualquer outro, e separar criaria um segundo percentual para
manter. `Reserva.comissao_percentual` é snapshot (3.6.2).
 
### 14.2 `MovimentoFinanceiro` — e a invariante que vale por cem testes
 
```
MovimentoFinanceiro          append-only: nunca UPDATE, nunca DELETE
  uuid
  reserva_id                 ← sempre
  agendamento_id             ← NULO quando o movimento é da reserva inteira
  em                         timestamp
  tipo                       CAPTURA | COMISSAO | TAXA_GATEWAY | RETENCAO
                             | ESTORNO | REPASSE | AJUSTE
  parte                      CLIENTE | CUSTODIA | FORNECEDOR | PLATAFORMA | GATEWAY
  valor_centavos             ← COM SINAL, do ponto de vista da parte
  referencia_gateway
  origem                     ← o enum de 3.7.4
  dados                      JSONB
```
 
**Exemplo — R$ 290 no cartão, atendimento normal:**
 
```
tipo           parte        valor
─────────────────────────────────────
CAPTURA        CLIENTE     −29000     pagou
CAPTURA        CUSTODIA    +29000     entrou no escrow
                                      ── soma 0 ✓
na conclusão:
REPASSE        CUSTODIA    −29000
COMISSAO       PLATAFORMA   +2900
TAXA_GATEWAY   GATEWAY       +916
REPASSE        FORNECEDOR  +25184
                                      ── soma 0 ✓
```
 
> ⚠️⚠️ **A invariante: a soma de todos os movimentos de uma reserva é sempre zero.**
>
> Dinheiro não some nem aparece. Isso é **um teste automatizado de uma linha** que pega
> quase todo erro financeiro possível — arredondamento, estorno duplicado, split mal
> recomposto. É §4.15 virando algo verificável em vez de intenção.
 
**Por que separado do `AgendamentoEvento`:** dinheiro se move em momentos que **não são**
mudança de status — o repasse acontece três dias depois de `CONCLUIDO`. E o ledger precisa
bater com o gateway ao centavo; o log de eventos não.
 
**Arredondamento:** a comissão arredonda **para baixo**; o centavo que sobra vai para o
fornecedor. Regra fixa, para nunca existir centavo órfão.
 
### 14.3 Webhook — grava, responde 200, processa depois
 
```
WebhookRecebido
  id_externo      ← o id do evento no gateway    UNIQUE  ← a trava
  payload (JSONB) · recebido_em · processado_em · resultado
```
 
1. **`UNIQUE` no `id_externo`.** A trava é do **banco**, não do código (§4.19). Reenvio
   colide, o handler responde 200 e não reprocessa.
2. **Nunca processar dentro do request.** Recebe → grava → responde 200 → **o worker
   processa**. Se der exceção no meio do processamento, o evento **já está no banco** e dá
   para reprocessar; processando no request, o gateway reenviaria e a gente perderia
   visibilidade.
### 14.4 Recomposição: nunca calcular delta
 
Toda mudança **recalcula o estado final desejado das três partes**, compara com a soma dos
movimentos existentes, e grava **só a diferença** como movimentos novos.
 
**Por que não delta:** delta acumula erro de arredondamento e depende da ordem dos eventos.
**Recompor é idempotente** — rodar duas vezes dá o mesmo resultado.
 
### 14.5 Reconciliação — duas camadas
 
| | O quê | Frequência |
|---|---|---|
| **Por reserva** | *"esses pagamentos pendentes há mais de 20 min, qual o status real?"* | a cada N min |
| **De saldo** | somar os `MovimentoFinanceiro` da semana × extrato do gateway — **divergiu um centavo, alerta** | semanal |
 
```
a cada N minutos:
    para cada Reserva PENDENTE criada há mais de 20 min:
        consultar o gateway
        pago?     → reabrir o agendamento se o slot ainda estiver livre,
                    ou estornar automaticamente se não estiver
        não pago? → confirmar EXPIRADO e encerrar
```
 
**Por que isto existe:** a borda de 3.7.3 (webhook atrasado sobre `EXPIRADO` dispara
estorno) só roda **se o webhook chegar atrasado**. Se ele nunca chegar, nada acontece — e o
cliente descobre pelo extrato do cartão. É o caso 2 de §4.23.1.
 
> **O extrato do gateway é a verdade; o nosso ledger é a nossa crença.** Quando divergem,
> quem está errado somos nós. **G32** mede a frequência nas primeiras semanas.
 
⬜ **G31** — a pergunta 12 ao gateway existe para isto: sem endpoint de consulta, não há
reconciliação.
 
**Os dois irmãos do mesmo problema**, ambos no escopo: **estorno recusado** (marcar
`ESTORNADO` porque *pedimos* é registrar intenção) e **repasse que não roda** (menos
silencioso, porque o fornecedor reclama — mas depois).
 
### 14.6 O extrato do fornecedor
 
```
Banho do Thor — 12/09                      R$ 290,00
  comissão Pet Hub (10%)                  − R$  29,00
  taxa de pagamento (cartão)              − R$   9,16
  ─────────────────────────────────────────────────
  a receber                                 R$ 251,84
```
 
**Cada linha é um `MovimentoFinanceiro`** — não é relatório calculado na hora. Se o extrato
e o ledger puderem discordar, um dos dois está mentindo.
 
**A linha da taxa vem separada por decisão de negócio, não de layout** (§14.1).
 
⚠️ **É o único relatório do MVP que não é cosmético** — o fornecedor confere o dinheiro
dele nele.
 
### 14.7 Cartão tokenizado — com opt-in

> ✅ **Revisto em 15/11/2026: step 2.** O MVP não tem cartão (o seletor mostra *"Em breve"*,
> 3.6.5). A decisão abaixo — opt-in, token, nunca o número — vale quando o gateway entrar.
 
**Guardamos o token do gateway, nunca o número** (§16.3). É o que faz *"usar o cartão
salvo"* funcionar, e o token não vale nada fora da nossa conta no gateway.
 
> *"Salvar este cartão para a próxima?"* — **opt-in explícito, removível.**
 
**Entra no MVP, não na onda 2**, por motivo de produto: **banho e tosa é recorrente por
natureza** — mensal, quinzenal. Se a segunda compra pedir o cartão de novo, o atrito cai em
cima do cliente que mais vale. É uma coluna e um checkbox, e é o **precursor do agendamento
recorrente** (8.5).
 
Com endereço e pets já salvos, mais *"repetir o último atendimento"*, a segunda compra vira
três toques.
 
### 14.8 O que fica para o step 2
 
**Cobrança avulsa** — e com ela os três de §8.4/8.6/8.15. **Antecipação de recebíveis**
(`cancelamentos.md` §6.4).
 
---
 
## 15. Ponto 6 — Motor de notificações ✅ *fechado em 07/09/2026*
 
> As **regras e os textos** estão em `docs/notificacoes.md`. Aqui está o **motor**.
 
### 15.1 O motor **varre**, não agenda
 
| | Como funciona | Problema |
|---|---|---|
| Fila de disparos | ao criar a reserva, agenda M1–M4 na fila | toda mudança precisa **desagendar**. Esqueceu um → mensagem de reserva cancelada |
| ✅ **Varredura** | a cada minuto: *"quais reservas precisam de qual mensagem agora?"* | uma query por minuto |
 
**A varredura ganha pelo mesmo motivo de §4.17:** o estado atual é a verdade. Reserva
cancelada simplesmente não é selecionada — **não há nada para lembrar de desfazer**.
 
O volume é minúsculo; a query roda no worker (§10.4).
 
### 15.2 `MensagemEnviada` — a trava é a mesma do webhook
 
```
MensagemEnviada
  reserva_id · agendamento_id      ← nulo quando é por reserva (notificacoes.md §1.1)
  tipo            M1 | M2 | M3 | M4 | CHAMADA_FILA | CHAMADA_TAXI
                  | DESLIZE_FILA | ATRASO_1H30 | CONCLUIDO | NAO_COMPARECEU | PESO
  template        qual variante foi usada (M4a × M4b · e, no atraso, a variante de
                  motivo: ANTERIOR_DEMOROU | TRANSITO | A_CAMINHO | GENERICO — 14/11)
  enviada_em · id_externo
  status_entrega  ENVIADA | ENTREGUE | LIDA | FALHOU | SUPRIMIDA
  motivo_supressao
  UNIQUE (reserva_id, agendamento_id, tipo)     ← a trava
```
 
O `UNIQUE` é o que torna a varredura **idempotente**: rodar de minuto em minuto não manda
duas vezes. Mesma família de §14.3.
 
> ⚠️ **`SUPRIMIDA` não é enfeite.** Quando a janela de silêncio empurra a M4 para depois do
> atendimento e ela não é enviada, isso precisa ser **um fato registrado com motivo** —
> senão a ausência de mensagem parece bug. §4.23.
 
> ⚠️ **`status_entrega` fecha o caso 5 da varredura.** Um 200 da Meta diz *"aceitei"*, não
> *"chegou"*. Template reprovado ou WABA bloqueada fazem a régua parar em silêncio — **o
> alerta dispara quando a taxa de falha sobe**, não quando uma mensagem falha.
 
⚠️ **O `DESLIZE_FILA` é a exceção ao `UNIQUE` simples:** ele pode repetir a cada faixa de
+30 min (`notificacoes.md` §6.3). A chave inclui a faixa.
 
### 15.3 A janela de silêncio vive no motor, não no template
 
A varredura calcula o momento devido; se cair fora de 07:00–21:00, **desliza para frente**;
se o deslize passar do início do atendimento, **não envia e registra `SUPRIMIDA`**.
 
**Templates `OPERACIONAL` ignoram a janela** — chamada da fila, motorista a caminho, atraso,
cancelamento pelo fornecedor.
 
### 15.4 O que este ponto fechou
 
| | Decisão |
|---|---|
| **N3** | fornecedor **não** recebe WhatsApp — com a agenda do dia na primeira tela como contrapartida. *Revisto em 14/11/2026:* o destaque é o selo **"1ª vez"** (cliente novo neste pet shop), não mais "agendamento novo" — risco no **G56** |
| **N5** | deslize da fila avisa a partir de **20 min**, e a cada **+30** |
| **N7** | reconfirmação de peso é **tela, não mensagem** — e por isso não precisa de template |
| **N8** | teto de tempo fora de casa em **minutos absolutos** |
| **Textos** | os quatro que faltavam, escritos — `notificacoes.md` §10 |
| **N10** *(14/11/2026)* | o artigo do pet vai **dentro** da variável do template: `{{1}}` = "do Thor" \| "da Lulu" \| "de Mel" — `notificacoes.md` §10 |
 
---
 
## 16. Ponto 8 — Segurança, isolamento e LGPD ✅ *fechado em 07/09/2026*
 
### 16.1 Isolamento em dois níveis, numa camada só
 
```
toda consulta a dado de fornecedor passa por um manager com escopo:
   empresa_id       sempre
   fornecedor_id    quando Membro.fornecedor_id não é nulo
```
 
**Nunca `objects.all()` numa tela de fornecedor.** O escopo é da camada de acesso a dados,
não da view — se ficar na view, a próxima view esquece.
 
> ⚠️ **Com n=1 no piloto isso não é testável na prática — por isso o teste é escrito antes
> de existir o segundo fornecedor.** Para cada modelo com dono, um caso automatizado
> provando que a empresa A não lê a empresa B. Construir depois é reescrever consulta por
> consulta.
 
### 16.2 O que o `OPERADOR` não vê
 
**Extrato, comissão, custos e o valor da reserva.** Ele vê o serviço, o pet e o horário.
 
Como o pagamento é **sempre antecipado** (3.6.5), ele não precisa do valor para operar — e
essa é a razão de o recorte ser limpo em vez de negociado.

> ✅ **Revisto em 15/11/2026 — o celular do tutor é visível ao dono e ao `OPERADOR`**, na agenda
> do dia, com o botão *"Ligar"*. Sem chat in-app (8.3) e com motorista e banhista entrando como
> `OPERADOR`, é por ele que o balcão fala com o tutor (`notificacoes.md` §9.1). **O resto do
> recorte não muda:** o `OPERADOR` segue sem ver extrato, comissão, custos e valor. T-017.
 
### 16.3 O que nunca se guarda
 
| | Guardar? |
|---|---|
| **Número do cartão** (PAN, CVV) | ❌ **Nunca.** É PCI — ter no banco é **incidente**, não bug |
| **Token do gateway** | ✅ **Sim**, com opt-in (§14.7). Não vale nada fora da nossa conta |
| **Coordenada real do cliente** | ❌ **Não.** O sistema usa o **centroide da região** (3.8.5) |
 
**O endereço completo é guardado** — é obrigatório para o móvel e para o taxi dog (3.6.10)
— e **é o dado mais sensível do sistema**. Ele nasce na primeira reserva, não na centésima.
 
> ⚠️ **O Sentry não pode virar depósito desse dado.** `send_default_pii=False` é o que
> impede stack trace de carregar e-mail, IP e corpo de request para fora — §13.10.
 
### 16.4 Exclusão de conta: **anonimiza, não apaga**
 
A LGPD dá direito à eliminação; a obrigação fiscal manda guardar registro de transação. Os
dois se resolvem assim:
 
- `Agendamento` e `MovimentoFinanceiro` **permanecem** — são registro financeiro;
- `PerfilCliente` é **anonimizado**;
- a `Reserva` **permanece**, mas o snapshot do endereço vai a NULL — `endereco_cep`,
  `endereco_logradouro`, `endereco_numero`, `endereco_complemento`, `endereco_bairro_texto`
  e `endereco_regiao`, **os seis juntos**, porque o CHECK `reserva_endereco_inteiro_ou_nenhum`
  não aceita meio endereço. A cidade do atendimento continua em
  `Agendamento.parada_movel.regiao` (3.6.2, E3.x3);
- **a política de privacidade precisa dizer isso em português claro**, não em juridiquês.
### 16.5 O trio obrigatório — e ele é da E7
 
Mesmo dispensada de DPO por porte (Res. CD/ANPD 2/2022, art. 11 — `custos.md` §5.5), a
plataforma **precisa** de:
 
1. **Política de privacidade**
2. **Canal do titular** — `privacidade@`
3. **Registro de operações** em formato simplificado
**Base legal:** execução de contrato (art. 7º, V) para tudo que é operação. **Consentimento
só para marketing** — e marketing não existe no MVP.
 
> ⚠️ **Não se corta por ser piloto fechado.** Os tutores são pessoas reais, com endereço
> residencial guardado desde a primeira reserva.
 
> ⚠️ **A política precisa dizer que o dado é processado FORA DO BRASIL.** App, banco e
> Sentry estão nos EUA (§13.1). A LGPD permite a transferência internacional (arts. 33–36),
> mas ela tem que estar declarada — em português claro, como manda §16.4.
 
### 16.6 O básico que não se inventa
 
- **Hashing padrão do Django** — nunca implementação própria.
- **Rate limit no login.** *(14/11/2026)* O login aceita **celular ou e-mail** + senha, e o
  limite vale para os dois; a tela diz *"Muitas tentativas. Tente de novo em {minutos} min."*
  — e a recusa nunca diz qual dos dois errou (*"Celular, e-mail ou senha incorretos."*). Conta
  do tutor em §17.11.8; implementação em L24. **Código de acesso pelo WhatsApp é step 2.**
- **Expiração de sessão.**
- **Link de recuperação de senha: 1 hora, uso único** *(19/11/2026)*. `PASSWORD_RESET_TIMEOUT
  = 3600` em `config/settings.py`, no lugar dos 3 dias do padrão do Django. Link usado depois
  de 1 hora mostra *"link expirado"*; link já usado não troca a senha de novo. Conta do tutor
  em §17.11.8; implementação na **T-014**. **Nenhuma tela revela se o e-mail tem conta**
  (*"Se houver uma conta com…"*) — `conta-tutor.html` 10–15, K7–K11 (`docs/mocks/telas.md`,
  pendência 8).
- **HTTPS obrigatório**, `SECURE_*` ligados — implementado em §13.10.
- **Segredo só em variável de ambiente** (§13.7).

### 16.7 Dado pessoal inserido por terceiro — *15/11/2026*

**No MVP todo dado do tutor é digitado pelo próprio tutor**, e a base é execução de contrato
(§16.5). A **migração da carteira** (§8.22, step 3) quebra isso: o pet shop digita nome,
celular e pets de alguém que **ainda não contratou nada com a plataforma** — e execução de
contrato não cobre quem não é parte do contrato.

Por isso o pré-requisito do 8.22: **cadastro pendente, usado só para o convite, apagado sem
ativação no prazo, e aceite dos termos na ativação.** Base legal e controlador do dado
pendente vão para o jurídico **junto com a política de privacidade (G60)**, antes de construir.
 
---
 
## 17. E3.5 — as telas que a E3 deixou para trás · *decisões fechadas em 25/09 · implementação incompleta — C5 (checkout) e C6 (agenda do dia) ainda são placeholders (status.md L5)*

A E3 fechou busca e reserva **como serviço**. O registro de aceite dela lista `views`
entre o que ficou fora do recorte. Se a E4 seguir o mesmo padrão, o projeto chega ao
fim da E4 com quase todo o domínio pronto e **nenhuma tela clicável**.

### 17.1 Por que aqui, e não na E2 nem na E5

**Services-first foi a decisão certa na E2 e será na E5.** As duas têm a mesma
assinatura: **erro que não aparece na tela** (§6.2 de `orquestracao-e-modelos.md`).
Constraint mal escrita agenda dois banhos na mesma van; split mal recomposto some com
dinheiro de terceiro. Tela nenhuma denuncia isso — só teste.

**Busca, carrinho e checkout são o inverso: o erro deles *só* aparece na tela.**

| Regra | Onde está | O que a pega |
|---|---|---|
| "Incluso", nunca "R$ 0,00" | `catalogo-servicos.md` §5.3 | ❌ `pytest` · ✅ olho |
| Faixa de ~10 min, nunca minuto cravado | §4.18 | ❌ `pytest` · ✅ olho |
| Preço só com pet escolhido | §4.18 | ❌ `pytest` · ✅ olho |
| Nota sempre com a quantidade | `cancelamentos.md` §8.1 | ❌ `pytest` · ✅ olho |
| `[14h só o Thor]` `[15h os dois]` | §10.5 | ❌ `pytest` · ✅ olho |
| "Esse horário acabou de ser ocupado" | §10.6 | ❌ `pytest` · ✅ olho |

Todas passam num domínio perfeito. **São semanas de decisão que hoje não têm nenhum
guardião no repositório.**

> ⚠️ **E há um custo que não é técnico:** enquanto não existe tela, **o operador do
> piloto não consegue olhar**. G27 e G28 dependem de um dono de pet móvel validar o
> roteiro de vagas, e ele não valida lendo teste.

### 17.2 O recorte — fatia vertical fina sobre serviço existente

**1. Cliente: busca → carrinho → checkout (sem pagar)**

- busca por cidade, listando os móveis que atendem ali
- filtro opcional de pet no topo — sem pet, lista sem preço; com pet, preço real
- carrinho com **um bloco por pet**, a caixa de observação dentro do bloco (§6.2 de
  `catalogo-servicos.md`) e a observação permanente visível só para leitura
- escolha de horário a partir das vagas reais
- checkout que cria a reserva em `AGUARDANDO_PAGAMENTO` e **para aí**

**2. Fornecedor: agenda do dia**

- **primeira tela do painel**, com agendamento novo destacado *(revisto em 14/11/2026: o
  destaque é o selo "1ª vez" — §17.11.5, G56)*
- blocos de 30 min, com o status de confirmação do cliente visível

> ⚠️ **A segunda não é escolha de escopo — é dívida.** É a contrapartida fechada do
> **N3** (`notificacoes.md` §9.1): o fornecedor não recebe WhatsApp *porque* a agenda do
> dia é a primeira tela. Sem ela, a decisão de não notificar vira o fornecedor
> descobrindo tarde.

### 17.3 Fora do recorte

Pagamento (**E5**) · roteiro semanal de vagas e fila do dia (**E4**) · ordenação,
distância, avaliação como filtro ~~e taxi dog~~ (**onda 2**) · catálogo de estilos de tosa com
foto (**step 2** — no MVP o estilo vai na observação).

> ⚠️ **Corrigido em 14/11/2026:** esta lista trazia também *"fornecedor fixo (onda 2)"*. O
> fixo **entrou na onda 1** e, com ele, a busca → carrinho → checkout do fixo passa a ser
> escopo da E3.5 (G45 — gatilho agora é a E3.5).
>
> ⚠️ **Corrigido de novo em 14/11/2026 (telas da E3.5):** o **taxi dog também saiu desta lista**
> — entrou na onda 1 (§17.11.4). Seguem fora: ordenação, distância em km e avaliação (onda 2).
> O gatilho do G45 passou a ser **antes do piloto**.

> ⚠️ **14/11/2026 — as telas validadas dependem de leitura nova na camada de serviço:** os
> bloqueados com motivo (**G53**) e o taxi dog no resultado da busca (**G57**). Pela regra
> abaixo, cada uma para e pergunta antes de ser construída.

> ⚠️ **Nenhuma função nova na camada de serviço.** Se uma tela parecer precisar de
> lógica de domínio nova, é escopo de outra etapa entrando pela porta dos fundos — para
> e pergunta.

### 17.4 A regra que fica

> **Etapa não fecha sem tela.**

Dívida de interface acumulada não se paga em prestações — estoura toda junta no fim,
em cima do piloto. A **E4** fecha com o roteiro semanal e a fila do dia, que é
exatamente o que o operador precisa ver para as respostas de G27 e G28 existirem.

> ✅ **E toda tela nasce em três tamanhos** *(regra de trabalho, 14/11/2026)*: **celular, tablet
> e desktop**, nas versões **Pet Móvel** e **Pet Shop** (com e sem taxi dog). Os mocks ficam em
> `docs/mocks/`, com a situação de cada tela e as perguntas abertas em `docs/mocks/telas.md`
> (§17.11.6). **Exceção: a tela do motorista do taxi dog é celular e tablet, sem desktop** —
> ela é usada dentro do veículo.

### 17.5 Custo

**Zero.** Django templates + HTMX sobre serviço que já existe, tudo em plano gratuito
(`custos.md` §0.4). Modelo: **Sonnet 5, `high`** — não é etapa de Opus.

### 17.6 Decisões de construção da C1 (infraestrutura das telas) — *29/09/2026*

Base, login e filtros de apresentação. Nenhuma função nova na camada de serviço (§17.3).

- **`/` é o despacho por papel**, não uma página: `Membro` → agenda do dia, `PerfilCliente`
  → busca (Membro primeiro — dono de pet shop que também é tutor cai no painel). Sem
  nenhum vínculo: `is_staff` → Admin; o resto → **403**. A página de demonstração da E0
  saiu. Agenda exige `Membro` e busca exige `PerfilCliente` (`contas/acesso.py`) — a
  checagem é só de *vínculo*; isolamento entre empresas continua em `.para(membro)` (§16.1).
- **Filtros em `nucleo/templatetags/apresentacao.py`**: `reais`, `preco_item`,
  `faixa_horario`. Estado que o banco garante impossível **levanta `ValueError`**, nunca
  vira texto (§4.23): `COBRADO` a 0 centavos, `INCLUSO` com preço (a célula crua de
  `PrecoServico` — o filtro recebe o modo **efetivo**, §3.4.9), `NAO_OFERECE`, valor
  negativo e datetime *naive*.
- **`FAIXA_HORARIO_MINUTOS = 10`** entra no registro de parâmetros (§4.18). Hora sem zero
  à esquerda, como `hora_parede`: `9h00–9h10`, `23h55–0h05`.
- **`LANGUAGE_CODE = pt-br`**: sem isso o Admin e as mensagens de formulário do Django
  saem em inglês para o tutor.
- **Adiado, com o espaço reservado:** rate limit do login → **E7**; cadastro de cliente →
  fora da E3.5 (cliente, pet e endereço nascem no Admin).

### 17.7 Decisões de construção da C2 (tela de busca) — *29/09/2026*

A tela chama `buscar_fornecedores` como está; nenhuma função nova na camada de serviço
(§17.3). Filtros por GET (`endereco`, `pet`, `servico` repetível), URL compartilhável.

- **Pet e endereço são sempre do tutor logado (§16.1):** id de outro cliente ou que não é
  número é **404**, nunca "sem filtro". Sem `endereco`, vale o padrão (senão o primeiro).
- **Serviço fora do catálogo aplicável ao pet é descartado, não 404.** O catálogo é da
  plataforma (`servicos_aplicaveis`, §5.7), sem nada a isolar; e trocar de pet não pode deixar
  um serviço bloqueado marcado quebrando a tela. Sem pet, `servico` é ignorado.
- **Endereço sem região → "Ainda não atendemos esse endereço."** e a busca **não roda**
  (nem grava `BuscaSemResultado`): a plataforma não sabe, então não promete (§3.8.2).
- **Próxima vaga sempre com dia da semana e data:** `terça, 13/10, 14h`. O horizonte é de 30
  dias, e "terça, 14h" sozinho seria lido como "esta terça". Filtro `proxima_vaga`, tabela
  fixa de dias (sem locale). Sem vaga: **"sem vaga aberta ainda"** — o móvel não sai da lista
  (§3.5.5.8).
- **Preço só com pet e serviços**, direto do `preco_centavos` da composição; sem
  estrelas/avaliação (onda 2).
- **HTMX:** o formulário troca só `#resultados`; as caixas de serviço acompanham o pet por
  *out-of-band swap* (`hx-swap-oob`, atributo, sem JS). A mesma URL devolve página ou
  fragmento, então a resposta leva `Vary: HX-Request`, e `HX-History-Restore-Request` (o
  "voltar" do navegador) recebe a página inteira.
- **Link do card** vai para `/fornecedores/<id>/carrinho/` (placeholder da C3) levando a query
  efetiva.
- **Adiado:** o "último pet pré-selecionado" de quem já é cliente (CLAUDE.md) — precisa da
  última reserva, e reserva paga é E5.

### 17.8 E3.x6 — dados de demonstração (`seed_demo`) — *29/09/2026*

`python manage.py seed_demo` monta o cenário para olhar as telas no navegador. Ferramenta de
desenvolvimento: nenhuma função nova na camada de serviço (§17.3), nenhuma migration. Tudo
passa pelos serviços que existem — `declarar_parada` (lock e teto de vans), `criar_reserva`,
`gerar_matriz`, `criar_endereco`, `criar_pet` — e o que não tem serviço (Empresa, Membro)
passa por `full_clean()`.

- **Recusa com `DEBUG=False`**, na primeira linha, antes de tocar o banco — o comando cria
  usuário com senha conhecida. Tudo numa transação: falha no meio não deixa meia demonstração.
- **Idempotente pela chave natural**, não por "apagar e refazer": cada peça é *procura, senão
  cria pelo serviço*. Mesmo dia = nada novo; dia seguinte = só completa a janela de 7 dias. Célula
  de preço que já existe não é tocada (o dono pode ter reajustado).
- **Senha gerada a cada execução** (`secrets.token_urlsafe`) e impressa ao fim; usuário que
  já existe **troca** de senha — a do banco não é recuperável, e assim o que está no terminal
  sempre entra. Nenhuma senha no código. E-mails em `@pethub.test` (TLD reservado); CNPJs dos
  dois móveis originais `9999999900010x`, com dígito verificador inválido — nunca colidem com
  empresa real. *(Desde 27/10/2026 a senha é uma só para todos os logins, e as empresas novas
  usam CNPJ com dígito válido — ver abaixo.)*
- **O cenário:** móvel 1 (duas vans, vaga de 120 min, São Bernardo) com banho, tosa higiênica
  e corte de unhas — **incluso no banho** só no pequeno/longo (Shih Tzu), cobrado no médio/duplo
  (Spitz); móvel 2 de **outra empresa**, sem nenhuma parada (*"sem vaga aberta ainda"*), com
  preço próprio. Paradas nos próximos 7 dias, **o mesmo par de horários todo dia** (9h com 1
  vaga, 14h com 2): blocos de 120 min não se sobrepõem, então rodar num dia seguinte não estoura
  o teto de vans. A das 9h de amanhã é **lotada por uma reserva de um segundo cliente**
  (`ocupante@pethub.test`, sem senha utilizável, não impresso), e a busca mostra a das 14h como
  próxima vaga. O tutor da demonstração não nasce com reserva que não fez.
- **A lotada é sempre "amanhã 9h"**, não uma parada fixa: a cada dia novo o comando lota a nova.
  As antigas ficam como estão — são histórico, e `AGUARDANDO_PAGAMENTO` sem worker de expiração
  (E5) não sai sozinha; é dado de demonstração, não de produção.

**Cenário ampliado — fixo e móvel — *27/10/2026*.** O seed só criava móveis, e fixo é 95–98% do
mercado: todo teste manual passava pela exceção. Agora são **8 empresas e 11 fornecedores**, e o
cenário completo (fornecedores, pets, flags, logins) está em `claude/testar-telas.md`. Nenhuma
regra de domínio, campo ou migration nova. O que muda no comando:

- **Flags `--fixo` e `--movel`.** Sem flag, ou as duas juntas, é tudo. A base (admin, tutor,
  ocupante, pets, endereços) e a Empresa mista (Família Pet: uma loja FIXA e uma van MÓVEL) entram
  com qualquer flag. Flag nunca apaga nada.
- **Uma senha por execução, para todos os logins** — inclusive os de uma carga anterior que a flag
  da vez não recriou, senão `--fixo` depois de uma carga completa deixaria os logins de móvel com a
  senha antiga. A saída é a senha e a tabela *login · papel · empresa/unidade · cai em*.
- **Autoverificação, dentro da transação:** Van e Veiculo nunca no mesmo fornecedor (nem Veiculo em
  MOVEL, nem Van em FIXO); nenhum agendamento com profissional `DIRIGE`; a unidade sem catálogo
  com a matriz de fato vazia; e o teto Σ vagas ≤ vans em toda parada futura, **pela mesma
  `conferir_teto` do produto** — não uma segunda cópia da desigualdade. Preço ≤ 0 **não** é
  conferido: o `CHECK preco_servico_preco_positivo` o impede no banco, e a invariante mora num
  lugar só (§4.19). Qualquer falha é um `CommandError` com a lista, e a carga inteira é desfeita.
  O banco todo é conferido, não só o que a execução criou.
- **O fixo lotado.** O ocupante reserva, uma atrás da outra, todos os horários livres de
  *amanhã* no Banho & Cia (`horarios_livres_fixo` + `criar_reserva`, com teto de iterações) — o
  mesmo mecanismo da vaga lotada do móvel: reserva comum, em `AGUARDANDO_PAGAMENTO`. Os demais dias
  ficam livres. O endereço que a van usa agora é o do ocupante **na cidade da parada**.
- **Um pet do ocupante por fornecedor que ele ocupa** (Pipoca no Banho na Porta, Lola na Frota —
  SCS, Cacau no Banho & Cia): o mesmo pet nos três teria agendamentos sobrepostos amanhã, um
  cenário impossível. Um banco de dev populado antes desta mudança mantém a Pipoca nas reservas
  que já existiam — o seed não altera reserva existente.
- **`PoliticaCondicao` nunca fica sem linha** (§4.9): o `Fornecedor.save()` já cria as três com
  `atende=False`. O seed liga as que o cenário pede **só quando cria o fornecedor nesta
  execução**; fornecedor que já existia **não é tocado**. "Estado padrão" e "o dono revogou" têm
  o mesmo valor (`atende=False`, 0 min), então o seed não tem como saber o que é dele e o que o
  dono mexeu.
- **CNPJ novo com dígito verificador válido** e determinístico. Troca consciente: a garantia de
  nunca colidir com empresa real passa a ser só *improvável* (raízes `999999xx`), o que é aceitável
  num banco de desenvolvimento que o comando recusa tocar fora de `DEBUG`.
- **Taxi dog em nível de cidade.** `criar_atendimento_regiao` aceita a cidade, então o Banho & Cia
  declara `TAXI_DOG` em Santo André. O §3.8.3 prevê **bairros** (onda 2 — **antes do piloto
  desde 14/11/2026**, G55) — a linha é uma
  extrapolação do seed, não decisão de modelo. As duas lojas com veículo ganham
  `deslocamento_medio_minutos` e `teto_tempo_fora_minutos` (§3.5.4), sem os quais a antecedência
  mínima do taxi dog fica indefinida.
- **Raça ausente.** "São Bernardo" não está na tabela fechada de raças (§3.3); o pet gigante do
  cenário é SRD de pelagem dupla declarada. Nenhuma raça foi criada.

**Cenário do teste do MVP — `--teste` — *16/11/2026 (T-004)*.** O teste não oficial (§6, 15/11)
ganha um cenário próprio, separado do de dev. Os dois convivem no mesmo banco. Detalhe e roteiro
por perfil e aparelho em `claude/testar-telas.md`. Continua sem função nova na camada de serviço,
sem migration e sem campo novo.

- **Flag própria, sozinha.** `--teste` cria só o Studio, o fixo inventado, os tutores e o admin.
  Com `--fixo` ou `--movel` dá `CommandError`. O ambiente de demonstração (T-005/T-043) roda só
  esse cenário, sem os casos de borda do cenário de dev na busca de Santo André.
- **Studio Pet Móvel: vaga de 60 min** *(decidido com a Thábata em 16/11)*.
  - **Paradas:** 3 vans, 3 vagas por parada, só em Santo André; seg–sex das 8h às 16h, sáb das 8h
    às 14h. Uma parada termina quando a próxima começa, então o teto nunca estoura.
  - **Tabela de preço e duração própria,** com multiplicadores mais suaves que os do cenário de
    dev: o banho cabe em todo porte; banho + tosa cabe no pequeno e passa da vaga do médio para
    cima (regra B, §10.9).
  - **É dado de demonstração, não declaração do Studio:** o real entra pelo catálogo em lote
    (T-019).
- **Pet Shop Bom Pelo (demo), fixo com taxi dog.**
  - Tem veículo, motorista `DIRIGE`, deslocamento, teto e `TAXI_DOG` em Santo André.
  - O taxi dog ainda é por cidade (os bairros vêm na T-009), e as reservas saem sem ele (T-011).
- **Equipe como `OPERADOR`.** Banhista, motorista e equipe da van entram como `Membro` OPERADOR da
  unidade (§6, 15/11). O `Profissional` continua sem `user` (8.3).
- **Reservas dos próprios tutores, escolhidas pela data.**
  - O pet de cada horário sai de `data.toordinal()`, não da distância de hoje: num dia seguinte a
    escolha dos dias que já estavam na janela se repete.
  - A carga pula o pet que já tem agendamento naquele fornecedor naquele dia, **em qualquer
    status**: reserva cancelada pela tela não volta.
  - A carga também pula a parada sem vaga para todos: alguém pode ter reservado pela tela.
  - Os pets do Studio e os do fixo são grupos separados, então nenhum pet fica em dois lugares.
  - Tudo fica em `AGUARDANDO_PAGAMENTO`: o "Recebi o Pix" é da T-017.
- **`deslocamento_medio_minutos` em todo móvel** (L10, decisão de 14/11).
  - Cada carga, nos dois cenários, preenche o campo **no banco inteiro**, só onde está nulo.
  - Valor declarado não é tocado.
  - O motivo apareceu ao rodar no banco de dev: os móveis do cenário de dev, de antes, ficariam sem
    o campo.
  - O comentário e o `clean` do model continuam com a T-026 (§3.5.4.5).

### 17.9 Decisões de construção da C3 (carrinho) — *11/10/2026*

`/fornecedores/<id>/carrinho/` troca o placeholder da C2: um bloco por pet, preço de
`compor_atendimento`, caixa de observação (`catalogo-servicos.md` §6.2). Nenhuma função nova na
camada de serviço (§17.3), nenhum model, nenhuma migration.

- **Estado na sessão do Django, chave por fornecedor** (`carrinho:<id>`), em
  `agendamentos/carrinho.py` — camada HTTP, como `contas/acesso.py`. Guarda **ids** (pet, serviços)
  e a observação. **Toda leitura re-filtra:** pet que não é do tutor some (§16.1, mesmo com sessão
  adulterada) e serviço que o fornecedor deixou de oferecer também. Rascunho do tutor, não dado:
  a reserva só nasce no checkout.
- **Busca → carrinho por redirect.** O link do card (`?pet=…&servico=…`) põe o pet no carrinho com
  os serviços do filtro e **redireciona para a URL limpa** — senão recarregar reaplicaria o filtro
  por cima do que o tutor mudou. Link sem serviço **não apaga** o que já estava marcado. O
  `endereco` da busca **não** entrava no carrinho na C3; desde a C4 ele fica guardado na sessão
  (§17.10) — quem escolhe onde continua sendo a tela de horário, que o confere contra a cidade.
- **Pet alheio é 404 em toda porta** (adicionar, atualizar, remover, `?pet=`); pet do tutor que não
  está no carrinho também é 404 no POST do bloco.
- **O botão "Escolher horário" e o total só existem com TODOS os pets compondo** (≥ 1 serviço, sem
  recusa): reserva com mais de um pet é tudo ou nada, e a expectativa nasce certa. Pet sem
  serviço mostra o que falta; recusa da composição (`ReservaInvalida`, ex.: condição não atendida)
  é a mensagem do bloco, nunca 500. A composição usa `hoje_parede()` como data — a reserva reconfere
  na data real do atendimento (R4), como na busca.
- **HTMX:** o formulário do bloco é o estado inteiro do pet (serviços + observação). A resposta
  traz só o preview, com o rodapé (total + botão) por *out-of-band swap*; **a caixa de texto fica
  fora do alvo do swap**, para o que o tutor digita não se perder. Sem JavaScript, o mesmo
  formulário faz POST e volta ao carrinho (`<noscript>`).
- **Observação:** pré-preenchida por `ultima_observacao(pet)` **uma vez, na entrada do pet** —
  depois vale o que o tutor deixou, inclusive vazio. `maxlength` = `OBSERVACAO_MAX_CARACTERES`; no
  servidor a quebra de linha vira `\n` antes de contar (o navegador conta 1 e envia `\r\n`, 2),
  e texto acima do limite **não é gravado** e avisa no bloco.
- **Adiado, com o espaço reservado:** a linha *"↩ repetido do atendimento de DD/MM"* (§6.2).
  `ultima_observacao` devolve só o texto e vale **qualquer status, inclusive `EXPIRADO`** —
  "atendimento de 02/08" de uma reserva que nunca aconteceu seria texto falso. Antes de mostrar
  data é preciso fechar **de qual status** ela vem; mudar a assinatura do serviço é decisão de
  outra etapa (§17.3). A caixa já vem preenchida, que é o que importa ao tutor.
  ✅ *Resolvido em 14/11/2026: a linha sai **sem data** — §17.11.*
- **Fora do recorte:** a escolha de horário é a C4 (§17.10) — `/fornecedores/<id>/horario/` só
  abre com o carrinho pronto.

### 17.10 Decisões de construção da C4 (escolha de horário) — *11/10/2026*

`/fornecedores/<id>/horario/` troca o placeholder: as vagas do móvel por dia, em faixa, com o
multi-pet tudo-ou-nada (§10.5). Só **lê** `vagas_livres_movel`, `janela_de_antecedencia` e
`cabe_na_vaga`, como estão — nenhuma função nova na camada de serviço (§17.3), nenhum model,
nenhuma migration. A montagem da grade mora em `agendamentos/horario.py`, camada HTTP como o
`carrinho.py`.

- **A grade é a do checkout.** Horário só aparece dentro de `janela_de_antecedencia()` (bordas
  inclusivas: 9h30 com o relógio em 9h) e com vaga **e** van livres; parada lotada não vira botão
  e dia sem horário não vira título. Dia como `quinta, 17/09` (filtro `dia`, que recusa
  `datetime`), horário sempre na faixa (`faixa_horario`). **Sem van, sem profissional.**
- **Multi-pet em paralelo, na mesma parada.** `disponiveis >= N` → um botão "para os N";
  `0 < disponiveis < N` → *"Cabe 1 dos 2 pets"* e um **`[Só Thor]`** por pet. Nunca agenda
  metade em silêncio. Botão **sem artigo** ("Só Thor", "Só Mel"): o `Pet` não tem sexo, e o artigo
  seria chute. ⚠️ **Superado:** o `Pet.sexo` entrou na E3.x7 (§3.3) e, desde 14/11/2026, o botão
  segue a tabela do `marca-identidade.md` §5.2.1 — "Só o Thor", "Só a Lulu"; sem sexo, "Só Mel"
  (G54). ✅ *Decidido com a Thábata:* com 3 pets e 2 lugares **também** só `[Só X]` — quem
  quer levar 2 de 3 tira um do carrinho e volta. Combinação na tela seria a busca do melhor
  arranjo (§8.9, step 2) entrando pela porta dos fundos. O arranjo sequencial entre paradas
  também é §8.9.
- **Endereço guardado na sessão junto do carrinho**, vindo do `?endereco=` do link da busca, e
  trocável por um seletor (GET, sem JS). Sempre do tutor (§16.1): alheio ou não numérico é 404, e a
  leitura da sessão **re-filtra** — id adulterado cai no padrão do tutor. Sem região, fora da
  cidade que o fornecedor declara (`AtendimentoRegiao`), ou com serviço que **não cabe na vaga**
  (regra B): mensagem, sem horários.
- **A escolha** (parada, pets, endereço) vive na sessão e é **reconferida contra a grade a cada
  leitura** (`escolha_vigente`) — a parada pode ter lotado entre uma tela e outra (§10.6). Cai
  quando o **conjunto de pets muda** (entrar ou sair pet) e quando o **endereço muda**; mudar só
  serviço ou observação não derruba. POST de parada de outro fornecedor, pet alheio ou fora do
  carrinho é 404 e **nada é guardado**; parada que não cabe mais os pets vira *"Esse horário não
  está mais disponível — escolha outro."*. POST → redirect (recarregar não reenvia).
- **"Revisar e confirmar"** leva a `/fornecedores/<id>/confirmar/`, **placeholder da C5**: só abre
  com carrinho pronto e escolha vigente.
- **Fixo:** *"Este pet shop ainda não recebe agendamento pelo Pet Hub."* — fixo, distância e taxi
  dog são onda 2. ⚠️ **Superado em 14/11/2026:** o fixo entrou na onda 1; a mensagem é uma
  **dívida da E3.5** (G45), não uma decisão de produto. Distância e taxi dog seguem onda 2.
  ⚠️ **E, depois, nas telas da E3.5 (14/11/2026):** o taxi dog também entrou na onda 1; só a
  distância em km segue onda 2 (§17.11.4).
- **A constraint do banco manda na grade de teste:** `parada_movel_na_grade` só aceita horário em
  múltiplo de 30 min, então a borda de antecedência testável é 9h00 (fora) × 9h30 (dentro).
- **Para a C5:** `criar_reserva` reconfere tudo sob lock e levanta `HorarioIndisponivel` /
  `HorarioOcupado`, que viram a mensagem da grade. O que acontece com o pet que ficou de fora num
  `[Só Thor]` (continua no carrinho para outra reserva?) é decisão dela. E `IDOSO` é derivado na
  **data da parada** (R4): pode recusar no checkout o que o carrinho (que compõe em `hoje_parede()`)
  aceitou.

### 17.11 Telas validadas — *14/11/2026*

O fluxo do tutor, validado tela a tela:

```
busca (com ou sem conta) → carrinho → escolher horário
  → carrinho com "Confirmar agendamento" → reserva em AGUARDANDO_PAGAMENTO, e para
```

**Para aí: pagamento é E5.** O botão segue `marca-identidade.md` §6.1 ("Escolher horário" →
"Confirmar agendamento", com o total acima e a linha do pagamento embaixo). A microcopy de cada
tela está em `marca-identidade.md` §6.6–§6.8 e §7.2.

> **Referência visual: `docs/mocks/`** — um HTML por tela (Tailwind v4, só com os tokens de
> `marca-identidade.md` §3.1), com a situação de cada uma em `docs/mocks/telas.md`. **São
> referência de aparência e de comportamento, não código para copiar**: a implementação é
> template Django + HTMX + Tailwind, e **a regra vive nos docs** — se o mock e o doc divergirem,
> o doc vence e o mock é corrigido.

#### 17.11.1 Busca

- **Sem cadastro:** o visitante vê os resultados e só entra na hora de agendar (§3.8.7) —
  botões das cidades ativas + CEP; sem pet, sem preço.
- **Filtro de tipo** `Todos · Pet Shop · Pet Móvel · Oferece taxi dog`, só quando a região tem
  2 ou mais tipos. Nomes sempre "Pet Shop" e "Pet Móvel", nunca "loja".
- ~~**Sem km no piloto**~~ — o cartão mostra o bairro. Preço só com pet **e** serviços.
- **Sem resultado, não afirmar o motivo.**
- Regra completa: §3.8.6. Dado de taxi dog no resultado: **G57**.
- ✅ **Revisto em 19/11/2026** (`docs/mocks/telas.md`, pergunta 10 e pendências 10 e 12 ·
  `busca.html` 1–3, 10, 11, 14–17 · `busca-tablet-desktop.html` B1–B5): **"Ordenar por"
  `Distância · Preço · Nota`** e **"~N km do seu bairro"** no cartão do Pet Shop (regras em
  §3.8.6, **T-039**). No tablet e no desktop o **cabeçalho mostra só a cidade**, e a origem da
  distância fica em **"Distância a partir de"** (o endereço do tutor, com *"Trocar"*). **Limite na
  busca por CEP (T-041):** uma linha, *"Muitas tentativas. Tente de novo em {minutos} min."*, no
  padrão do login; **os botões das cidades continuam funcionando**. O quadro de erro deixa de
  esmaecer a lista (AAA).

#### 17.11.2 Carrinho

- **Os serviços de um pet são sempre feitos em sequência**, no Pet Shop e no Pet Móvel — banho,
  depois tosa: é a duração somada do §3.4.3, como já é.
- **"Simultâneo" é dois pets ao mesmo tempo, nunca dois serviços do mesmo pet.** No **Pet Shop**,
  só com dois recursos livres no horário — o sistema conta **profissionais**, não banheiras
  (capacidade física não é modelada, §3.5.2). No **Pet Móvel**, só com **duas vans do mesmo
  fornecedor** livres no horário (duas vagas, §10.5) — a reserva é de um fornecedor só, então
  nunca mistura vans de duas unidades da mesma empresa.
- **Serviço bloqueado aparece em cinza, com o `motivo`** *(decisão de 27/10/2026)*. Motivo da
  plataforma: `AplicabilidadeServico.motivo`; do fornecedor: *"não faz para esse perfil"*. **"Nem
  aparece" vale só para o que não é oferecido em nenhum perfil** (`catalogo-servicos.md` §5,
  §5.7, §6.2). Não há leitura que devolva isso — **G53**.
- **"Repetir o último atendimento" sempre mostra o texto da última observação** para o tutor
  conferir, com a linha *"↩ Repetido do último atendimento. Confira antes de seguir."* —
  `ultima_observacao(pet)` devolve só o texto, sem data. Fecha o adiado do §17.9.
- **O artigo do pet vem do cadastro** ("do Thor", "da Lulu"); sem sexo, sem artigo ("de Mel").
  Rótulo curto: *"Subtotal · Mel"*. Tabela em `marca-identidade.md` §5.2.1 — **G54**.
- **O prazo de cancelamento sem custo aparece por pet, antes de pagar** — o cancelamento é por
  agendamento (`multiplos-pets.md` §3.5).
- **Taxi dog em linha própria na soma do total** — por reserva, não por pet; incluso aparece
  *"Incluso"* (§3.5.4). **Endereço fora do bairro atendido:** o carrinho mostra o estado
  correspondente (§3.5.4.4).
- **Endereço do atendimento** *(19/11/2026)* — só quando o atendimento precisa (Pet Móvel ou
  taxi dog): escolhe um endereço salvo ou *"Novo endereço"* por CEP (ViaCEP), com *"Salvar como:
  Casa · Trabalho · Outro"*. **Vários endereços salvos já no MVP** — o modelo já aceita vários
  por tutor, e a reserva continua guardando o snapshot (§3.6.10). *"Usar minha localização"*
  para sugerir o endereço é **step 2** (serviço pago de geocodificação reversa), e mesmo lá **a
  coordenada só preenche o formulário e é descartada** (§16.3). → **T-062**.
  - *Telas de 19/11/2026* (`docs/mocks/telas.md`, pendência 7 e pergunta 11 · `carrinho.html`
    12–17, `carrinho-tablet-desktop.html` C5–C8): o bloco escolhe um endereço salvo ou faz um
    *"Novo endereço"* pelo CEP — número com *"Sem número? Use S/N."* (3.8.4), complemento
    opcional, *"Salvar como: Casa · Trabalho · Outro"*, e *"Outro"* pede *"Nome do endereço"*.
  - **Endereço fora da cidade do Pet Móvel ou dos bairros do taxi dog aparece desativado, com o
    motivo** — nunca some.
  - **Primeira reserva sem endereço:** o botão fica desativado, com *"Falta o endereço do
    atendimento."*.
  - O carrinho **pré-seleciona o endereço padrão**; sem padrão (3.8.4), não pré-seleciona
    nenhum e o tutor escolhe. Escolher outro **não muda o padrão**.

#### 17.11.3 Escolher horário

- **O horário aparece como faixa de ~10 min** (§4.18).
- **Faixa de dias rolável; o dia escolhido fica sempre visível.**
- **Dias sem vaga aparecem apagados, nunca somem** — o tutor entende a rotina da van. Tocar num
  dia apagado não explica o porquê (o sistema só sabe que não há vaga) e leva ao próximo dia com
  vaga.
- **Dois pets: em sequência primeiro, com o selo "Mais comum".** "Ao mesmo tempo" só aparece
  quando há dois recursos no horário — duas vans no Pet Móvel, dois profissionais no Pet Shop
  (§17.11.2).

#### 17.11.4 O que mudou com as ondas

| | Antes de 14/11 (telas) | Agora |
|---|---|---|
| **Onda 1 (piloto)** | Pet Móvel + Pet Shop | **Pet Móvel, Pet Shop e taxi dog** |
| **Onda 2** | taxi dog, distância, ordenação, curadoria de bairro | **distância em km, ordenação, geolocalização e avaliação na busca** |
| **Curadoria de bairro** | onda 2 | **antes do piloto** (G55) |

Consequências: o taxi dog (§3.5.4) e a área por bairro (§3.8.3, `notificacoes.md` §5.8) passam
a valer no piloto; G45, G47 e G50 ganham o gatilho **antes do piloto**; o G49 foi revisto
(fixo e móvel juntos já põem mais de um fornecedor na mesma cidade); o `guarda-de-escopo`
foi atualizado com a definição nova (§12.2).

✅ **Revisto em 15/11/2026 — as ondas deixam de organizar o trabalho.**

| | Até 14/11 | Desde 15/11 |
|---|---|---|
| **O que vai ao ar primeiro** | onda 1, piloto fechado | **o MVP inteiro**, como **teste não oficial** (Studio Pet Móvel + Pet Shop fixo de colegas + demo fictícia) |
| **Distância em km, ordenação, geolocalização, nota na busca, G21** | onda 2 | **MVP** — T-038, T-039 |
| **Curadoria de bairro (G55) · taxi dog por bairro** | antes do piloto | **MVP** — T-009, T-011, T-012 |
| **Lançamento oficial** | — | depois da lista *"Antes do oficial"* (`docs/status.md` §11) |

O texto acima e as menções a "onda 1" e "onda 2" no resto do documento ficam como histórico.
Onde dizem "onda 2", hoje leia "MVP".

#### 17.11.5 Agenda do dia do pet shop

- **Na E3.5 o painel tem só a agenda, em modo leitura.**
- **Atualiza sozinha a cada 60 s.** Se a atualização falhar, a agenda mostra o aviso **"Sem
  conexão desde {hora}…"** — nunca a agenda velha como se fosse a atual (§4.23.1, caso 8).
  Texto completo em `marca-identidade.md` §7.2.
- **Status com ícone e palavra** (`marca-identidade.md` §4, §7.2). Confirmação, sobre os três
  estados que já existem (§3.7.1, `notificacoes.md` §2.3):

  | `confirmacao` | Rótulo | Significa |
  |---|---|---|
  | `CONFIRMADO` | **Confirmado** | o cliente respondeu que vai |
  | `AGUARDANDO` | **Não confirmado** | o lembrete foi enviado e o prazo para responder ainda não acabou |
  | `NAO_RESPONDEU` | **Sem resposta** | o prazo acabou e o cliente não respondeu |

  Outros: **Pagamento pendente** · **Livre** · **↳ continua**. Todos seguem a regra de uma ou
  duas palavras do balcão, **sem exceção** (`marca-identidade.md` §5.2).
- **Pix com prazo** *(19/11/2026 — `docs/mocks/telas.md`, pergunta 12 · `agenda-do-dia.html`)*:
  o cartão pendente do **dono** mostra *"Pix de R$ X ainda não confirmado · expira às {hora}"*,
  com *"Recebi o Pix"* e *"Cancelar por falta de pagamento"*; **ao expirar, o cartão sai da
  agenda** e o horário volta a *"Livre"* (3.7.3). O `OPERADOR` segue vendo só o selo e *"Ligar"*
  (§16.2).
- **Selo "1ª vez" só para cliente novo _neste pet shop_.** Quem já foi atendido **por este pet
  shop** não recebe selo; atendimento em outro pet shop da plataforma não conta. **O cartão não
  mostra o horário em que o agendamento foi feito.** É a contrapartida do N3 revista
  (`notificacoes.md` §9.1) — risco no **G56**.
- **Layouts:** tablet de 1024 px **organizado por van** (Pet Móvel) · celular de 390 px · Pet
  Shop **organizado por profissional**. Versão revista em §17.11.12.

#### 17.11.6 Mocks e regra de trabalho das telas

- **Mocks em `docs/mocks/`**, um HTML por tela. Referência, não código (topo da §17.11).
- ✅ **Todas as telas de `docs/mocks/` foram validadas em 14/11/2026.** A lista, com a etapa de
  cada tela, está em `docs/mocks/telas.md`.
- **Toda tela em celular, tablet e desktop**, nas versões Pet Móvel e Pet Shop (com e sem taxi
  dog) — §17.4. **Exceção: a tela do motorista do taxi dog, só celular e tablet.** *19/11/2026:*
  e o **Painel da equipe**, só desktop e tablet, porque é interno (§17.11.18).
- **Fora dos mocks por enquanto:** pagamento, confirmação pós-pagamento, cartão salvo e extrato
  (dependem do gateway, §9.3); lançamento de custos (Admin no piloto, 3.9.6).

#### 17.11.7 Página do pet shop e avaliação

- **Não há página própria do pet shop.** Da busca o tutor vai direto ao **carrinho**, que traz no
  topo o **nome, o tipo** ("Pet Shop" · "Pet Móvel") **e o endereço** — no Pet Móvel, a cidade
  atendida, porque ele não tem endereço para o cliente ir.
- **A avaliação do pet shop é coletada desde a onda 1** (*"Avaliar"* em Meus agendamentos,
  §17.11.16). **A nota só aparece com 10 ou mais avaliações, sempre com a quantidade**
  (`cancelamentos.md` §8.1, C10); a nota **na busca** e a ordenação por ela seguem na onda 2
  (§17.11.4). É o *"coletar agora, exibir depois"*.

#### 17.11.8 Conta do tutor

- **Criar conta:** nome, celular com WhatsApp, e-mail e senha — **os quatro obrigatórios**. **Sem
  endereço** (nasce na primeira reserva que precisa dele, §3.6.10) e **sem CPF** (se o gateway
  exigir, entra na E5, §9.3).
- **Celular e e-mail únicos. Uma conta por celular, sem exceção** — o celular é o canal inteiro do
  motor de notificação (`PerfilCliente.telefone`, §3.1).
- **Entrar:** *"Celular ou e-mail"* + senha. **Recuperação por e-mail.** Código pelo WhatsApp é
  **step 2**. Rate limit no §16.6.
- **O link de recuperação vale 1 hora e funciona uma vez só** *(19/11/2026)* —
  `PASSWORD_RESET_TIMEOUT = 3600`, no lugar dos 3 dias do padrão. Depois de 1 hora, a tela diz
  *"link expirado"*; link já usado não troca a senha de novo (§16.6). → **T-014**.
- **Recuperação de senha — telas** *(19/11/2026 — `docs/mocks/telas.md`, pendência 8 ·
  `conta-tutor.html` 10–15, `conta-tutor-tablet-desktop.html` K7–K11)*: pedir o link (e-mail) ·
  *"Confira seu e-mail"* · senha nova (um campo, com *"mostrar"*) · *"Este link não vale mais"*
  (vencido, já usado ou adulterado: a mesma saída) · o e-mail. **Nenhuma tela revela se o e-mail
  tem conta** (*"Se houver uma conta com {e-mail}, mandamos um link…"*). **Depois de salvar, o
  tutor entra de novo** com a senha nova — o padrão do Django não entra sozinho. O e-mail:
  assunto *"Crie uma senha nova na {BRAND.name}"*, só o primeiro nome, um botão *"Criar senha
  nova"* e *"O link vale por 1 hora e só funciona uma vez."* Textos em `marca-identidade.md`
  §6.9.
- **Fluxo:** a busca não pede conta (§3.8.7); ao cadastrar o pet ou agendar, o tutor entra ou cria
  a conta e segue para o cadastro do pet, com *"Seu carrinho no {pet shop} continua guardado."*
  — **a sessão preserva busca e carrinho**.
- **Minha conta:** dados editáveis, lista de pets, *"Cadastrar pet"*, *"Sair"*. **Exclusão**
  (anonimiza, §16.4) ~~**na E7**~~ **antes do oficial** *(19/11/2026, §6 — T-042)*.
- **Endereços** *(19/11/2026)*: Minha conta lista os endereços salvos, com apelido (*Casa ·
  Trabalho · Outro*), para editar e apagar — apagar não mexe em reserva passada (snapshot,
  §3.6.10). **Vários salvos já no MVP**; *"usar minha localização"* é step 2 (§17.11.2). →
  **T-062**.
  - **Adicionar e padrão** *(19/11/2026)*: Minha conta tem *"Adicionar endereço"* — o **mesmo
    formulário do carrinho** — e *"Usar como padrão"* em cada endereço. **O primeiro endereço
    salvo vira o padrão.**
  - **Apagar o padrão:** se sobra **um** endereço, ele vira o padrão; se sobram **dois ou
    mais**, fica **sem padrão**, e o carrinho pede para escolher.
  - **Escolher outro endereço no carrinho não muda o padrão** — vale só para aquela reserva.
  - *Telas de 19/11/2026* (`docs/mocks/telas.md`, pendência 7 e pergunta 11 · `conta-tutor.html`
    5–9, `conta-tutor-tablet-desktop.html` K3–K6): editar e adicionar usam o **mesmo formulário
    do carrinho** (§17.11.2); com dois ou mais restantes depois de apagar o padrão, **o próximo
    carrinho que precisar de endereço não pré-seleciona nenhum** — endereço errado leva a van ou
    o motorista à casa errada, e o sistema não palpita. **Sai a nota "endereço não aparece aqui
    no piloto".**
- **Pet que faleceu** *(19/11/2026 — pergunta 13, pendência 11 · `conta-tutor.html` 16–21,
  `conta-tutor-tablet-desktop.html` K16–K19)*: a opção fica no **fim de "Editar pet"**
  (*"Informar que o {pet} faleceu"*); confirmado, o pet vai para **"Histórico"**, no fim de Minha
  conta, com **"Desfazer"**. Regra em §3.3; textos em `marca-identidade.md` §6.9. → **T-063**.
- **Política de privacidade e termos de uso: antes do piloto (G60)**; até lá, os links ficam
  fora da tela.
- Textos em `marca-identidade.md` §6.9. **Impacto no código** — auth por celular ou e-mail,
  unicidade, rate limit, reset por e-mail, sessão que preserva busca e carrinho: **L24**
  (`docs/status.md` §10).

#### 17.11.9 Cadastro do pet

Modelo em §3.3 — **sem campo novo**.

- **Uma página, três blocos:** **Perfil** (espécie, nome, sexo, raça) · **Tamanho e pelo** (peso,
  pelagem) · **Cuidados** (nascimento, bravo, necessidades especiais, saúde, castrado,
  acostumado com banho, observações permanentes).
- **Obrigatórios:** nome, espécie, raça, peso, pelagem, nascimento, e **bravo** e **necessidades
  especiais** com Sim/Não **sem pré-marcação** — resposta não dada é resposta faltando, nunca um
  "Não" que o tutor não escolheu. **Opcionais:** sexo, castrado, acostumado, saúde, observações.
- **Nascimento por mês e ano**, aceitando aproximação; grava o **dia 1** em `data_nascimento`.
- **Porte calculado embaixo do peso**, com a faixa, e o aviso de que o pet shop confere o peso
  (`CLAUDE.md`, "O peso é conferido no atendimento").
- **Pelagem sugerida pela raça** (selo *"Pela raça"*), corrigível; **SRD sem sugestão**; exemplos
  de raças em cada opção; **gato só Curto e Longo** (`catalogo-servicos.md`).
- **Erro:** botão sempre ativo; *"Faltam {n} respostas."*, campo a campo. **Salvo:** volta à busca
  com o pet escolhido — *"{Pet} cadastrado. Os preços já são para ele."*
- Textos em `marca-identidade.md` §6.10.

#### 17.11.10 Vagas (Pet Móvel) e Horários (Pet Shop) — E4

- **Pet Móvel, "Vagas":** abas **Roteiro** (horário · cidade · vagas · van opcional, 3.5.5.2) e
  **Próximas semanas** (vagas concretas, *"2 de 3 com cliente"*, selo *"Só nesta semana"*,
  *"Vagas abertas até {data}"*).
- **Pet Shop, "Horários":** abas **Horário da loja** (intervalos por dia, ou *"Fechado"*; *"3
  profissionais atendem · até 3 clientes ao mesmo tempo"* — a capacidade é derivada, §10.8 D2) e
  **Próximas semanas** (fechar o dia todo ou alguns horários, com motivo que **só o dono vê**).
  **Horário por profissional segue pelo Admin** (§10.8 D2, 8.12).
- **Editar o padrão vale na hora** para as semanas já geradas **onde não há reserva**. **Exceção
  de um dia** (feriado, folga, vaga extra) **só onde não há reserva**. **Com cliente, só muda o nº
  de vagas** (3.5.5.9) — mudar o resto que atinge cliente é o pedido de remarcação (§17.11.11).
- **Teto** (3.5.5.6): *"Você tem 3 vans, e está abrindo 4 horários às 15h."* + a linha com que
  colidiu. **Sem van cadastrada:** *"Cadastre suas vans primeiro"*.
- **Pet Shop, fechar horário que pega cliente:** *"Às 15h tem cliente agendado (Thor). Feche só os
  horários livres, ou cancele com o cliente pelo agendamento."* — "agenda livre, reserva travada"
  (3.5.3, §10.9 E).
- **O alerta de horizonte curto é da plataforma** (§13.5, §4.23.1 caso 4), não do dono; ele vê
  só *"Vagas abertas até {data}"*.
- Textos em `marca-identidade.md` §7.3.

#### 17.11.11 Pedido de remarcação quando o dono muda horário ou roteiro — E4

- **Ao salvar, o dono escolhe "Para sempre" ou "Só por um período"** (de/até — ex.: fim de ano).
- **Se a mudança atinge clientes,** a tela lista quem e mostra a mensagem exata; o botão é
  *"Salvar e avisar {n} clientes"*.
- **O cliente recebe um PEDIDO DE REMARCAÇÃO** (`notificacoes.md` N13): diz se é pontual ou de
  vez; sugere **2 horários livres parecidos** (botões) + *"Ver outros horários"*; pode **cancelar
  com estorno integral**; **sem resposta, o horário antigo continua valendo**.
- **As sugestões não ficam reservadas** — ocupada no meio do caminho: *"Esse horário acabou de ser
  ocupado. Escolha outro."*
- **Página do tutor "Escolher outro horário":** a sugestão tocada já marcada, *"mesmo serviço,
  mesmo preço"* (sem pagar de novo), cancelar em segundo plano, *"Se não fizer nada, seu horário
  de {data} continua valendo."* (`marca-identidade.md` §6.11).
- **Não conta como cancelamento do fornecedor** (`cancelamentos.md` §5.5) — o agendamento continua
  de pé. Selo novo na agenda: **"Remarcação pedida"**. Template com botões → **G2**. ✅ **G61
  decidida (14/11):** origem própria `MUDANCA_AGENDA_FORNECEDOR` (3.7.4) — estorno integral, fora da
  confiabilidade do fornecedor, separada nos relatórios; remarcar **não consome** as 2 remarcações
  tardias. **As telas não mudam.**

#### 17.11.12 Agenda do dia v2 e fila do dia — E3.5 (leitura) · E4 (ações)

- **Três tamanhos.** **Pet Móvel:** *"Todas · Van 1 · …"* — colunas por van no tablet e no desktop;
  no celular, lista única pela hora com a van em cada cartão; a van isolada vira coluna larga
  (hora em destaque, endereço e observação inteiros); **a escolha fica guardada no aparelho**.
  **Pet Shop:** o mesmo, por profissional. **Com taxi dog:** janela de busca no cartão e a faixa
  *"Taxi dog hoje"*; **sem taxi dog:** *"leva à loja"*.
- **Selos:** Confirmado · Não confirmado · Sem resposta · Pagamento pendente · 1ª vez ·
  **Remarcação pedida**. **Status do atendimento:** Aguardando · Chegou · No banho · Pronto ·
  Atrasado · Não compareceu — **sempre com ícone**.
- **Fila (E4):** botão grande com o **próximo passo** (Chegou → Começar banho → Pronto); *"Pronto"*
  abre a **conclusão** (peso na balança e *"O que foi feito"*, ambos opcionais); no Pet Móvel,
  *"Concluir e chamar o {próximo}"* (`notificacoes.md` §6.1); *"Previsto {hora} · combinado
  {hora}"* quando a fila desliza (§4.17, 3.6.9); **aviso de 1h de atraso** (C8); *"Não
  compareceu"* **só após o fim do bloco + 15 min, até o fim do dia** (`cancelamentos.md` §4.1,
  §4.2); **remanejar** van ou profissional pelo menu *"…"* (só os livres; registra *"Previsto ·
  Foi"*, §10.10 item 4); *"Trânsito pesado hoje"* e *"Vai atrasar no trajeto?"* (+15/+30/+45,
  `notificacoes.md` §6.4).
- ✅ **Sem personalizar pela pessoa logada** *(19/11/2026 — `docs/mocks/telas.md`, pendência 6 ·
  `fila-do-dia.html` F1, F3, F4, F7, F9, F11)*: o login é o `OPERADOR` da empresa (§6, linha de
  15/11; 8.3). **Van e profissional são filtros guardados no aparelho**, como na agenda v3; o
  resumo diz *"2 atendimentos da Amanda"*, nunca *"seus"*; o aviso de atraso fala da van (*"A Van
  1 está 1h atrasada no atendimento do Bob."*), não *"Você está"*; na declaração de não
  comparecimento, *"o valor que fica com o pet shop"*; *"Trânsito pesado hoje"* e *"Vai atrasar
  no trajeto?"* falam da van. **Todo cartão tem o celular do tutor com "Ligar"**, como a agenda
  v3, e **nenhum cartão fica esmaecido** (AAA).
- Textos em `marca-identidade.md` §7.2 e §7.4.

#### 17.11.13 Taxi dog — piloto

- **Montagem das viagens (dono):** ele monta — veículo, motorista, janela, pets; o sistema mostra
  **por pet** a espera na gaiolinha e o tempo fora de casa; **alerta de teto** (N8) e de **pets
  da mesma reserva voltando separados** (P3), com a **preferência de volta do tutor** (P5,
  `multiplos-pets.md` §3.2.2); **nada é bloqueado** (§4.19); capacidade em pets (3.5.4.1).
- **Motorista:** paradas em ordem; *"A caminho"* (dispara o *"desça com o pet"* **só para os pets
  da viagem**, `notificacoes.md` §5.2) → *"Cheguei"* → *"Com o pet"* (ida) / *"Entregue"* (volta);
  **horários reais gravados** (3.7.7); *"Vai atrasar no trajeto?"*. **Celular e tablet, sem
  desktop** — exceção à regra de três tamanhos (§17.4).
- **Tolerância de espera: 15 min** (era 10) — vale também para a van do Pet Móvel
  (`notificacoes.md` §8, N2).
- **Tutor não desceu na busca / ninguém em casa na entrega** (`notificacoes.md` §5.12, N12): o
  motorista segue a rota, o pet shop é avisado para falar com o tutor, e o tutor é notificado em
  cada passo. Na entrega, o motorista **volta depois**. ⚠️ **O não comparecimento continua no
  prazo do `cancelamentos.md` §4.1** — fim do bloco + 15 min —, também no taxi dog *(decidido em
  14/11/2026)*.
- **Busca não realizada — G63** (`cancelamentos.md` §4.4): o pet shop só marca com prova
  (`CHEGOU`, *"desça"* enviada, tentativa de contato registrada, tolerância vencida) e com motivo;
  **a reserva não é cancelada na hora** — o tutor tem 15 min para responder e escolhe entre
  remarcar sem taxi dog, remarcar com taxi dog (reserva nova) ou não comparecer pela regra de
  sempre. Voltar é opção do pet shop; levar à loja não é oferecido.
  ✅ **Telas validadas em 14/11:** `taxi-dog.html` **X5, X6, X8, X9, X11** — cartão da busca por
  estados, as 4 provas, *"Problema nosso"* separado, **sem "Remarcar"/"Cancelar" do pet shop** — e
  `tutor-agendamentos.html` **I1–I3** — as opções do tutor; *"Pode voltar"* é **pedido**, e o pet
  shop pode não conseguir voltar.
- **P5:** a pergunta da volta aparece no carrinho e a preferência na montagem das viagens (G58).
- Templates novos desses avisos → **G2**.
- ✅ **Sem personalizar pela pessoa logada** *(19/11/2026 — `docs/mocks/telas.md`, pendência 6 ·
  `taxi-dog.html` X4, X5, X10, X13–X15)*:
  - **Motorista:** a tela abre na **lista das viagens do dia** (carro, placa, motorista escalado)
    e **quem está com o aparelho escolhe a viagem**; o aparelho guarda a escolha, e o cabeçalho da
    viagem em curso tem **"Trocar viagem"**. Sem viagem montada: *"Nenhuma viagem montada para
    hoje"*, com *"Atualizar"*. O aviso diz *"este carro recebe um chamado"*, nunca *"você"*.
  - **Painel do dono:** o nome do tutor **sem artigo e sem gênero** (*"Ligar para Carla"*,
    *"Aviso enviado a Carla"*, *"Tata escolheu"*), pela regra de 18/11 (`marca-identidade.md`
    §7.2); a devolução do *"Problema nosso"* é **pelo pet shop, pelo Pix, em até 24 horas**;
    botão desabilitado com **cadeado e borda tracejada**, não só cinza.
  - Textos em `marca-identidade.md` §7.5.

#### 17.11.14 Catálogo e "O que atendo" — antes do piloto aberto (G24)

- **Cadastro em lote** (revê o K6, `catalogo-servicos.md` §5.6): por serviço, o modo (*"Cobro ·
  Incluso no banho · Não faço"*) e **preço e tempo POR PORTE**; a **pelagem** entra como
  **acréscimo** — **tempo a mais sempre**, **valor a mais opcional** (chave *"Cobro a mais por
  pelagem"*). **Sem multiplicadores.** *"Incluso no banho"*: com banho não cobra, só soma o tempo;
  sozinho cobra o preço avulso (`catalogo-servicos.md` §5.2). Gera a matriz; exceções na
  *"Tabela completa"*; **gerar de novo mantém os ajustes à mão** (aviso + *"Recalcular esses
  também"*); **bloqueios da plataforma aparecem como "—" e não são editáveis** (§5.7); **gato tem
  tabela própria**. Troca do gerador: **L25**.
- **"O que atendo":** espécies, portes, condições (atende ou não + minutos a mais, §3.3), regiões,
  **taxi dog em três estados com os bairros** (3.5.4, 3.8.3), **teto de tempo fora** (min, N8) e
  **deslocamento médio** (3.5.4.5).

#### 17.11.15 Resultado do mês — onda 1

- **Pet Móvel:** por van, **"Margem da van"** (decide se a van se paga) **separada** do
  **"Resultado com rateio"** (só fecha o total), + lucro do mês (3.9.5, §4.20).
- **Pet Shop:** resultado da **loja inteira**; taxi dog em linha própria se houver custo lançado,
  sem corte próprio. **Corte por funcionário: step 2** (3.9.6).
- **Só o dono vê** (§16.2). Custos lançados **pelo Admin** no piloto (3.9.6).

#### 17.11.16 Telas finais do tutor

Regras em `cancelamentos.md`; textos em `marca-identidade.md` §6.3.

- **Meus agendamentos** (próximos / anteriores, *"Avaliar"*) e **detalhe** (*"Você pode cancelar
  sem custo até {data}"*, **Remarcar antes de Cancelar**).
  - ✅ ***18/11/2026 — reserva cancelada fica em "Próximos"*** **com o selo "Cancelada" até a
    data passar**, e só então vai para "Anteriores". **Vale para todo cancelamento, de quem quer
    que seja** — tutor, fornecedor, falta de pagamento, pedido de remarcação —, para não criar
    dois comportamentos. Motivo: o tutor que lembra *"tenho banho no sábado"* procura em
    "Próximos"; se a reserva sumisse, ele acharia que ela se perdeu. Construção: **T-016**.
- **Cancelar:** a ordem do `cancelamentos.md` §2 (horários do mesmo pet shop → outros pet shops →
  cancelar); retenção **por pet**, com os valores que ficam e que voltam; botão principal
  **"Manter agendamento"**.
- **Remarcar:** mesmo serviço e preço; com menos de 4h avisa *"1ª de 2"* e o limite de 30 dias
  (§2.4); os pets da reserva continuam juntos (`multiplos-pets.md` §3.3). **Onda 1** — depende do
  **G44** (reconferir a contiguidade com os outros pets da reserva) *(decidido em 14/11 ·
  registrado em 15/11/2026)*.
- **Consulta por atraso** (1h30 do combinado, §7): *"Consigo aguardar"* / *"Não consigo"* →
  remarcar, outros pet shops ou estorno integral; **sem custo** (§7.3).
- **Avaliação:** estrelas + comentário, **uma por pet**, só do pet shop (§17.11.7).
- **Contestar não comparecimento:** começa pelo total (§4.20), prazo de **24 horas úteis** (§6.3),
  o admin resolve, o repasse espera a janela.
- ✅ **Quem devolve, no MVP** *(19/11/2026 — `docs/mocks/telas.md`, pendência 5 e pergunta 12 ·
  `tutor-agendamentos.html` B, B2, C, C2, C3, C4, E, E2, G)*: cancelar, remarcar e contestar dizem
  **quem devolve e em quanto tempo** — *"O {pet shop} devolve pelo Pix · R$ X"* + *"Em até 24
  horas, fora da {BRAND.name}. Se não chegar, fale com o pet shop."*; na contestação aceita, o
  pet shop *"devolve também os outros R$ X pelo Pix, no mesmo prazo"*. Saem *"voltam para você"*
  e *"Total pago"* (→ **"Total da reserva"**). **Cancelar antes do Pix (C4):** sem custo e sem
  valores, mesmo com menos de 4h (3.7.4). **Reserva expirada:** selo *"Cancelada"*, *"Agendar de
  novo"* e *"Se você já fez o Pix, fale com o {pet shop}."* (`checkout-pix.html` E1–E3, 3.7.3).
  Textos em `marca-identidade.md` §6.2 e §6.3.

#### 17.11.17 Telas finais do painel

- **Fechar o dia com clientes** (`cancelamentos.md` §5): dia todo ou período, lista dos atingidos,
  motivo da **lista fechada** (*"Outro"* exige texto, C7), prévia da mensagem, remarcação que **não
  consome o limite do cliente**, estorno integral, feito pelo pet shop fora da plataforma no MVP
  *(15/11/2026; antes: "automático")*, sem multa. Entra pela **agenda do
  dia** e por **Próximas semanas**.
- **Relatório básico:** atendimentos concluídos, **vendas (no MVP não há comissão nem taxa)** *(15/11/2026)* e clientes
  novos; **por profissional** (Pet Shop) ou **por van** (Pet Móvel); mais vendidos.
- **Minha confiabilidade** (estágio 1, `cancelamentos.md` §8): **só o dono vê**; cancelados por
  ele, recusas por atraso, atrasos ≥ 20 min, lista de cancelamentos com motivo, **avaliações
  sempre com a quantidade** (C10).

#### 17.11.18 Painel da equipe — interno · *19/11/2026*

Tela da equipe da plataforma (superusuário), **somente leitura**: a equipe **só olha e liga** —
quem confirma ou cancela o Pix é o dono. **Desktop e tablet, sem celular** (é interna). Mock:
`docs/mocks/painel-equipe.html` (desktop P1–P6, tablet T1–T5, em que as tabelas viram fichas)
· `docs/mocks/telas.md`, pergunta 10 e pendência 9 · **T-065**.

- **Hoje:** reservas para hoje (por tipo); **"Pix aguardando confirmação"**, ordenados pela hora
  em que **expiram**, com **selo amarelo a 5 min ou menos** — substitui o alerta de *"Pix pendente
  há mais de 30 min"*, que não faz sentido com o prazo de 20 min (3.7.3); **"Expiradas sem
  Pix"**; **cancelamentos, por quem cancelou**; não comparecimentos.
- **Fornecedores:** vagas abertas até quando, **alerta de horizonte curto** (T-018),
  confiabilidade.
- **Clientes** (seletor **7 dias · 30 dias**): **novos no app** · **novos no pet shop** (já clientes
  do app) · **recorrentes no pet shop**.
  - **Recorrente** = **2+ atendimentos concluídos no mesmo pet shop**, contando **por reserva**
    (dois pets na mesma reserva = 1); cancelados e não comparecimentos não contam.
  - Selo **"Cliente do app"** = o tutor tem atendimento concluído em **outro** pet shop.
  - O período escolhe quem aparece (atendimento concluído nos últimos 7 ou 30 dias); a
    classificação olha o histórico inteiro.
- **Demanda** (seletor **7 dias · 30 dias**): buscas sem resultado, por região (T-057).
- **Mensagens simuladas:** o que o motor teria enviado, por reserva (T-022).
- **Saúde:** sinal de vida do worker e erros recentes (T-021).
- **Bloco sem dado:** **"Ainda não disponível"**, dizendo o que falta — nunca zero, porque zero
  quer dizer *"não aconteceu"*. Cada bloco leva ao Admin filtrado (T-064).
