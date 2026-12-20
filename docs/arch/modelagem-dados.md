> Recortado de `docs/architecture.md`. A numeração da seção é a
> original e **não muda**.
> Negócio e produto: `docs/produto.md`. Núcleo técnico: `docs/architecture.md`.

## 3. Ponto 2 — Modelagem de dados ✅
 
| | Sub-decisão | Status |
|---|---|---|
| 3.1 | Identidade e papéis | ✅ (documentos legais, 3.1.1) |
| 3.2 | Fornecedor, profissional e vínculo | ✅ |
| 3.3 | Pet, peso, porte, pelagem e condições | ✅ (idade→`IDOSO`) |
| 3.4 | Catálogo, matriz de preço e duração | ✅ |
| 3.5 | Disponibilidade e deslocamento | ✅ (`docs/arch/concorrencia-agenda.md` §10.8) |
| 3.6 | `Reserva`, `Agendamento` e itens (snapshot) | ✅ |
| 3.7 | Estados, histórico e **origem** | ✅ |
| 3.8 | Endereço e região | ✅ |
| 3.9 | Empresa, unidades, vans e custos do fornecedor | ✅ |
 
### 3.1 Identidade e papéis
 
```
User (auth do Django)
 ├── PerfilCliente     dados de quem contrata
 └── Membro            empresa_id
                       fornecedor_id   ← NULO = acesso a todas as unidades
                       papel           DONO | OPERADOR
```
 
**Uma tabela `User` única.** `DONO` tem acesso total; `OPERADOR` opera agenda e
atendimento e **não vê dados financeiros** — o recorte exato está em `docs/arch/seguranca-lgpd.md` §16.2.
 
> ⚠️ **`Membro` pendura na `Empresa`.**
> `fornecedor_id` nulo significa **"vale para todas as unidades"**. Ver 3.9.
>
> Uma pessoa com **dois CNPJs** tem **duas linhas de `Membro`**, uma por empresa.

> ✅ **Uma conta por celular, e a mesma conta pode ser tutor e dono** (`docs/arch/telas.md`
> §17.11.19 itens 11 e 27; **T-075, T-076**) — `PerfilCliente` e `Membro` já são
> independentes; a tela troca entre *"Meus pets / Meu pet shop"*. **O login do `OPERADOR`** é um
> `User` com `Membro(papel=OPERADOR)` e nome de usuário **`{empresa}.{posto}`**, **sem e-mail nem
> celular**; o dono define e troca a senha, e desativar ou trocar a senha encerra as sessões.

#### 3.1.1 Documentos legais e aceite (**T-079**)

**O texto legal fica versionado no repositório.** Cada versão mora num **template versionado no
repo**, e **publicar uma versão nova é um PR**. O banco guarda só a identidade da versão e quem a
aceitou.

```
DocumentoLegal     tipo            TERMOS_USO | TERMOS_PET_SHOP | POLITICA_PRIVACIDADE
                   versao          inteiro crescente por tipo
                   hash            do texto
                   vigente_desde
                   única por (tipo, versao)

AceiteDocumento    usuario         quem clicou
                   documento       FK → DocumentoLegal
                   empresa         FK → Empresa, NULA
                   aceito_em
                   única por (usuario, documento)  WHERE empresa IS NULL
                   única por (empresa, documento)  WHERE empresa IS NOT NULL
                   só de inserção
```

> ✅ ***O aceite dos termos para pet shops é da empresa.***
>
> | Tipo | Quem aceita | `empresa` | Único por |
> |---|---|---|---|
> | `TERMOS_PET_SHOP` | **a `Empresa`**, por um dono — `usuario` é o dono que clicou, a prova de quem representou a empresa | **preenchida** | `(empresa, documento)` — outro dono da mesma empresa **não aceita de novo** |
> | `TERMOS_USO` · `POLITICA_PRIVACIDADE` | **a pessoa** | **nula** | `(usuario, documento)` |
>
> **Por quê:** os termos para pet shops são contrato, e quem contrata é o CNPJ; a política trata
> o dado da pessoa.
>
> **Só o dono aceita pela empresa**; o `OPERADOR` nunca é bloqueado (**T-079**). As duas
> unicidades são **constraints únicas parciais**.

- **`AceiteDocumento` é só de inserção**, como o histórico de ações administrativas (3.9.1):
  aceite não se edita nem se apaga.
- **"Novo aceite só do que mudou"** = falta aceite da **versão vigente daquele tipo** — da
  pessoa, nos termos de uso e na política; da empresa, nos termos para pet shops. Versão nova de
  um tipo não pede aceite dos outros.
- Quem aceita, os bloqueios sem o novo aceite e o rodapé: `docs/arch/telas.md` §17.11.21. Texto
  provisório dos três documentos: **T-078**.
 
### 3.2 Fornecedor, profissional e vínculo
 
```
Fornecedor        a UNIDADE de atendimento
                  empresa_id                     ← 3.9
                  tipo   FIXO | MOVEL
Profissional      fornecedor_id, nome, ativo,
                  atende       bool   ← dá banho e tosa
                  dirige       bool   ← taxi dog (Pet Shop) ou a van (Pet Móvel)
                  CHECK profissional_tem_funcao: atende OR dirige
                  user_id      NULO no MVP (ver `docs/arch/roadmap.md` §8.3)
```
 
> ✅ **As funções não são exclusivas** *(13/12/2026, Thábata — G134; T-091)*. A mesma pessoa
> pode atender e dirigir, **no Pet Shop e no Pet Móvel** — no móvel, *dirige* é quem dirige a
> van. Até 13/12 a função era exclusiva (`funcao ATENDE | DIRIGE`, decisão de 27/08).
>
> **A forma — dois booleanos** com o CHECK de "pelo menos um". Quem lê pergunta sempre *"esta
> pessoa atende?"* ou *"esta pessoa dirige?"*: um filtro simples, sem JOIN. **Descartados:** uma
> lista (`ArrayField`) — consulta por pertinência em todo filtro, por duas opções fixas; uma
> tabela de vínculo pessoa × função — JOIN em toda consulta da agenda, para o mesmo par de
> valores; um terceiro valor `AMBAS` no enum — toda consulta viraria `IN (ATENDE, AMBAS)`.
>
> **A invariante nova:** a mesma pessoa **não está num banho e numa viagem do taxi dog no mesmo
> horário**. Ela cruza duas tabelas, então não cabe numa exclusion constraint: é o trigger
> `motorista_sem_banho_no_horario` (`docs/arch/concorrencia-agenda.md` §10.2). Os dois riscos
> que a exclusividade evitava somem juntos: a ocupação cruzada agora é vista, e ninguém precisa
> cadastrar a mesma pessoa duas vezes.
>
> **Tirar uma função** (ou desativar) de quem tem banho ou viagem por terminar é **recusado**,
> com o que resolver antes — como a van (3.5.5.9) e a pessoa removida
> (`docs/arch/telas.md` §17.11.19 item 28).
>
> **Migração expand/contract:** a T-091 traz as colunas novas e o modelo esquece `funcao`; a
> coluna sai do banco na **T-092** (`fornecedores/0014`), num deploy seguinte. A volta da 0014
> recria a coluna nula e a recompõe pelos booleanos (quem atende → `ATENDE`; o resto → `DIRIGE`).
 
**Quem executa ≠ quem registra:**
 
- **`Agendamento.profissional`** = quem **executa**.
- **`AgendamentoEvento.ator`** = quem **registrou** a mudança de status.
### 3.3 Pet, peso, porte, pelagem e condições
 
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

**Sexo.** Existe **só para o texto falar "o Thor" / "a Mel"**: não entra em
preço, serviço, condição nem agenda. É de **três estados** (`architecture.md` §4.9): `MACHO`, `FEMEA` e **nulo =
não informado**, e nulo é **sem artigo** (*"Só Thor"*) — nunca um palpite. Duas decisões:

- **"Não informado" tem uma representação só: `NULL`.** `Pet.save()` normaliza `""` para `None`;
  `criar_pet`, o Admin e o seed passam por ele. `Pet.objects.update(sexo="")` e `bulk_create`
  contornam o `save()`.
- **Sem CHECK no banco**, como `especie` e `pelagem`. Quem denuncia valor impossível é o filtro de
  apresentação `artigo` (`nucleo/templatetags/apresentacao.py`), que **levanta `ValueError`** (`architecture.md` §4.23).

Hoje usam o artigo o botão `[Só o Thor]` da escolha de horário (`docs/arch/telas.md` §17.10) e o aviso *"Taxi dog fora
do seu bairro"* da busca. Os *"o {{ pet.nome }}"* fixos nos templates de busca e carrinho ainda não passam pelo filtro.

> ✅ **O sexo é campo opcional do cadastro, e decide o artigo na microcopy.** Com
> sexo, artigo (*"o banho da Lulu"*); sem sexo, sem artigo (*"Subtotal · Mel"*, *"o banho de
> Mel"*) — tabela em `marca-identidade.md` §5.2.1. Nos templates da Meta o artigo vai
> **dentro** da variável (`notificacoes.md` §10, N10). O campo `Pet.sexo` já existe; falta a
> tela e o texto: **G54**.

> ✅ **Pet que faleceu** (`docs/telas.md`, pergunta 13 e pendência 11 ·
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
> ✅ **"Reserva futura" é a de horário ainda por vir** *(12/12/2026, Thábata — Dúvida da T-063)*:
> o corte é `inicio > agora`, **igual para o pet que faleceu e para os outros pets**. O
> agendamento cujo horário já passou e não começou **fica de pé**: o pet shop pode declarar
> não comparecimento e reter os 50%, porque o tutor deveria ter avisado antes — e haverá
> lembretes antes do horário. Sem isso, o motivo isento viraria saída para a regra da ausência.
>
> ✅ **A forma** *(09/12/2026, Thábata)*: **coluna nova `Pet.falecido_em`** (data, nula = vivo;
> desfazer volta a nula) — **sem status novo** no `Pet` nem no `Agendamento`. As reservas futuras
> viram `CANCELADO` pela transição de sempre, com **origem `CLIENTE`** e
> `dados["motivo"] = "PET_FALECEU"`; a regra de retenção lê esse motivo e **isenta**, qualquer que
> seja a antecedência. O motivo é interno: o pet shop vê *"Cancelada pelo tutor"*. A migration
> segue a regra de sempre (`makemigrations`, `sqlmigrate` no PR, merge manual).
 
**⚠️ A tabela de faixas peso→porte é dado versionado** (G8). **O porte é congelado em
snapshot** (`architecture.md` §4.7).
 
#### 3.3.1 Condições do pet
 
```
CondicaoPet        slug (AGRESSIVO | IDOSO | NECESSIDADES_ESPECIAIS)
PoliticaCondicao   fornecedor_id, condicao_id,
                   atende             bool                          ← MVP
                   acrescimo_minutos  int, default 0                ← MVP
                   acrescimo_tipo     NENHUM | VALOR | PERCENTUAL   ← step 2
                   acrescimo_valor                                  ← step 2
```
 
**Três estados, não dois** (`architecture.md` §4.9). **Recorte MVP: o tempo entra, o dinheiro espera.**
 
#### 3.3.2 ✅ G9 — as faixas de idade→`IDOSO`

> ⚠️ **Porte e pelagem são definidos em `docs/catalogo-servicos.md` — a tabela
> abaixo é reflexo, e em caso de divergência o catálogo vence.**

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
> digitação** — decidido pela Thábata (médica-veterinária). A tabela tem
> **cinco** linhas de cão e **três degraus** (10 · 8 · 7); quem for "corrigir" isso depois
> precisa saber que foi validado assim. O gato dar 10 nos três portes é a mesma coisa: a
> idade de idoso do gato **não varia por porte** (AAFP).
 
**Duas observações de desenho:**
 
1. **O formato do modelo já estava certo.** Derivar `IDOSO` de `(porte, idade)` é
   exatamente a aproximação operacional da regra dos 25% — e o porte já vem do peso.
2. **Refinar por raça é step 2** (`docs/arch/roadmap.md` §8.14). Temos `raca_id` numa tabela fechada, e um Border
   Collie de 8 anos não é sênior como um Labrador de 8. Mas no MVP a condição só serve para
   **acrescentar minutos e permitir que o fornecedor recuse** — porte basta para isso.
**A condição é derivada, nunca digitada.** O tutor informa a data de nascimento (§3.3); o
sistema classifica. É `architecture.md` §4.11 outra vez: onde o preço deriva de dado declarado, não se pede o
resultado, pede-se o insumo.
 
#### 3.3.3 Filhote não é condição — é deriva de peso
 
**Muda de porte entre um banho e o outro.** Caso de **reconfirmação de peso** — step 2
(`docs/arch/roadmap.md` §8.8), e **é tela, não mensagem** (`notificacoes.md` §2.4).
 
#### 3.3.4 Peso declarado — incentivo, correção e reincidência
 
**O problema se autocorrige:** o pet shop pesa, o perfil é atualizado, e da próxima vez o
preço sai certo **em qualquer pet shop**. O prejuízo é de um atendimento por pet.
 
1. **O pet shop registra uma medição — não edita o perfil.**
2. **Transparência como dissuasão** — o tutor é avisado (`notificacoes.md` §10).
3. **Sem cobrança e sem bloqueio no MVP.**
**⚠️ Reincidência conta a reversão, não a divergência** (`cancelamentos.md` §3.4).
 
### 3.4 Catálogo, matriz de preço e duração
 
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
> `architecture.md` §4.22.
 
#### 3.4.4 Multiplicadores são tela, não dado

> ✅ **O cadastro em lote não usa multiplicadores** (K6,
> `catalogo-servicos.md` §5.6): o dono digita **preço e tempo por porte** para cada serviço, e a
> pelagem entra como **acréscimo** — tempo sempre, valor só com *"Cobro a mais por pelagem"*.
> **O princípio desta seção continua: o dado é a célula, e a tela é só o jeito de preenchê-la.**
> ✅ **Feito na T-019 (L25, 10/12/2026):** o gerador soma porte + acréscimo da pelagem, guarda o
> lote digitado (`LoteEspecie`, `LotePelagem`, `LoteServico`, `LotePorte`) e marca a célula
> ajustada (`PrecoServico.ajustado_a_mao`), que gerar de novo mantém (`catalogo-servicos.md` §5.6).
> O texto abaixo é o gerador **com multiplicadores**, que ficou só como receita do `seed_demo`
> (`_matriz_da_receita`), para não recalibrar os cenários da demonstração.
 
**Não são persistidos.** Um multiplicador de porte e um de pelagem, combinados num fator só,
escalam **preço e duração juntos** no gerador da matriz (`catalogo.services.gerar_matriz`) —
economia de onboarding (§5.6), não afirmação de que os dois andam sempre juntos: o dado é a
célula gerada, e ela é editável depois, campo a campo. Preço arredonda **para cima na dezena
de centavos**; duração arredonda para o **múltiplo de 5 minutos mais próximo** (empate sobe),
com piso de 5 min — 87 min gravado numa célula é ilegível na tela do dono, e a grade de
30 min (§3.5.1) arredonda de novo depois, na composição do agendamento. **Esse arredondamento
é estrutura (legibilidade), não regra de negócio:** fica em código, fora de `parametro()`
(`architecture.md` §4.12).
 
#### 3.4.5 Decisões de escopo derivadas
 
- **Escovação de dentes entra.** ⚠️ Rótulo cosmético, nunca "limpeza dental".
- **Tosa sanitária sai**; **remoção de subpelo não existe como serviço à parte**.
- **Registro técnico** entra, opcional por desenho.
- **"Repetir o último atendimento"** entra. Copia escolhas, **nunca o preço** — mas
  **traz o profissional** como preferência.
 
#### 3.4.6 ⚠️ A matriz nasce vazia
 
Célula ausente **significa `NAO_OFERECE`**; a linha só existe depois que o dono configura.
É por isso que `preco_centavos` pode ser `NOT NULL` e `> 0` (C3, §5.2): toda linha que existe
em `PrecoServico` foi configurada por alguém — nunca um valor de sistema, nunca um zero à
espera de preenchimento.
 
O valor `NAO_OFERECE` **continua no enum** — não é dispensado pela ausência de linha — porque
serve para **desligar uma célula já cadastrada sem perder o preço** dela: o dono que atendia
gigante e parou de atender não perde o histórico de quanto cobrava, só marca que não oferece
mais. Os três estados do `architecture.md` §4.9, aplicados aqui:
 
| Estado | Como aparece |
|---|---|
| Nunca configurado | **ausência de linha** |
| Oferece | linha com `modo = COBRADO` ou `INCLUSO` |
| Ofereceu e parou | linha com `modo = NAO_OFERECE`, preço preservado |
 
#### 3.4.7 Portes e espécies atendidos são implícitos na matriz
 
Não existe tabela própria de "espécies/portes atendidos" no MVP. **Não atende gigante = não
tem célula ativa de gigante.** A busca (§3.8.7) filtra por **existência de célula `COBRADO`
ou `INCLUSO`** para a espécie/porte/pelagem do pet — nunca por uma segunda fonte da verdade
que pudesse divergir da matriz (`architecture.md` §4.8: declaração de aptidão é filtro, não descoberta). A
"declaração de aptidão" que aparece no painel (escopo mínimo do MVP, `docs/produto.md`) é **leitura**
da matriz, não um cadastro à parte.
 
#### 3.4.8 O isolamento de `PrecoServico` é por join
 
`PrecoServico` não tem `fornecedor_id`. O escopo do `docs/arch/seguranca-lgpd.md` §16.1 chega por
`item_catalogo__fornecedor__empresa_id` / `item_catalogo__fornecedor_id`, com o índice que a
própria FK de `item_catalogo_id` já cria — sem `Index` extra. Denormalizar economizaria um
join e abriria a chance de as duas colunas discordarem; aqui a coluna errada mostraria o
preço de um fornecedor no painel de outro, o exato dano que o `docs/arch/seguranca-lgpd.md` §16.1 existe para evitar.

#### 3.4.9 Decisões de construção da E3.1

A composição do §3.4.3, para **um agendamento (um pet)**, em `catalogo.services`:
`compor(celulas, condicoes, buffer_minutos)` — núcleo PURO, sem ORM, testável sem banco —
e `compor_atendimento(fornecedor, pet, servicos, data_atendimento)` — o wrapper fino que
carrega as células e as condições. O wiring em `criar_reserva` é a E3.2a, logo abaixo.

- **`ReservaInvalida` fica em `nucleo.services`.** A composição também precisa recusar com mensagem
  pronta para a tela (`architecture.md` §4.19), e `catalogo` não pode importar de `agendamentos` — a direção é
  sempre `agendamentos → catalogo/fornecedores/pets`, nunca o inverso. Mesma hierarquia
  (`ErroDeReserva` → `ReservaInvalida`), sem classe nova (G39 continua valendo).
  `agendamentos.services.reserva` reexporta os dois nomes.
- **A grade de 30 é `fornecedores.models.MINUTOS_DA_GRADE`**, a mesma constante do CHECK de
  `duracao_vaga_minutos` e do passo da disponibilidade — o único nome da grade. Não é parâmetro em `nucleo/parametros.py`: o passo da grade é **estrutura**,
  não regra de negócio (`architecture.md` §4.12).
- **A linha grava o modo EFETIVO, não o cadastrado.** `INCLUSO` só quando o preço realmente
  zerou (âncora no carrinho); item incluso sem âncora vira `COBRADO` com o preço avulso —
  invariante `modo == INCLUSO ⟺ preco_centavos == 0`, para a tela nunca escrever "Incluso"
  em cima de um preço (`catalogo-servicos.md` §5.2, §5.3).
- **A duração de toda célula soma, sempre** — inclusive a `INCLUSO` que zerou o preço: quem
  ocupa a agenda é o trabalho, não a cobrança.
- **`ancora_servico_id` nulo é tratado como âncora ausente** — mesma recusa/cobrança avulsa
  de quando o âncora simplesmente não está no carrinho (R2).
- **R3 é inteiramente do wrapper**, porque só ele tem o fornecedor: `PoliticaCondicao`
  ausente é tão recusa quanto `atende=False` explícito — três estados, nunca dois (`architecture.md` §4.9,
  mesmo princípio do §3.4.6).
- **`IDOSO` é derivado na `data_atendimento`**, nunca em `hoje_parede()` (R4) —
  `pets.services.pet_e_idoso` ganhou o parâmetro `data` (default `hoje_parede()`, os
  chamadores existentes não mudam) e `pets.services.condicoes_do_pet(pet, data)` nasceu para
  isso.
- **`acrescimo_tipo`/`acrescimo_valor` nem são lidos** — R5, o espaço do step 2
  (`catalogo-servicos.md` §8.3) continua reservado, vazio.
- **A recusa "duração maior que a vaga" (`docs/arch/concorrencia-agenda.md` §10.9-B) não mudou de lugar** — a composição não
  conhece `Fornecedor.duracao_vaga_minutos` nem `Reserva`; essa conferência continua em
  `criar_reserva`.
- **`criar_reserva` compõe; preço e duração nunca vêm do chamador (E3.2a, `docs/arch/concorrencia-agenda.md` §10.9-C).** `ItemFixo`/`ItemMovel` trocam `duracao_minutos` pelo carrinho (`servicos`);
  a composição de TODOS os itens roda inteira antes do primeiro `SELECT … FOR UPDATE`
  (`docs/arch/concorrencia-agenda.md` §10.7) — leitura de catálogo não entra na janela do lock. `Composicao` passa a carregar o
  snapshot do pet (`especie`/`porte`/`pelagem`/`peso_kg`) no momento em que a célula foi
  escolhida, para a E3.2b congelar o `Agendamento` a partir daqui, nunca re-derivando do
  `Pet` ao vivo (`architecture.md` §4.7).
- **Parada que muda de dia sob o lock é recomposta.** A
  composição do móvel usa a data da parada que o chamador trouxe, sem lock; a parada pode
  ter sido movida até o `FOR UPDATE` (`editar_parada` só recusa mover depois que há
  reserva). Com `IDOSO` derivado na data (R4), mudar de dia pode mudar a condição, e com
  ela a política e a duração. `_agendar_movel` recompõe **só o item cuja parada mudou de
  dia** e reconfere a vaga (`docs/arch/concorrencia-agenda.md` §10.9-B) com a duração nova — a mesma reconferência sob lock que
  a antecedência e a região já tinham. No caminho feliz a data é a mesma e o catálogo
  continua fora da janela do lock.

### 3.5 Disponibilidade e deslocamento ✅ · decisões em `docs/arch/concorrencia-agenda.md` §10.8
 
#### 3.5.1 A grade é de 30 minutos
 
Os inícios caem em `:00` ou `:30`; a duração é **arredondada para cima**. **Os minutos que
sobram são o colchão** que absorve atraso. A grade existe **para não criar expectativa
falsa, não para ser exata**.
 
#### 3.5.2 Capacidade **física** não é modelada
 
Banheira, mesa e secador não entram no sistema: **o fornecedor já sabe quantos
tem**, e isso é alerta, nunca bloqueio (`architecture.md` §4.19).
 
> ⚠️ **Não confundir com capacidade de atendimento**. No fixo
> ela é **derivada** dos profissionais que **atendem** e estão disponíveis em cada instante
> (3.5.5.1, `docs/arch/concorrencia-agenda.md` §10.8 D2) — e quem também dirige **não está
> disponível na janela de uma viagem do taxi dog dele** (G134); no móvel é **declarada** em
> `vagas` (3.5.5.3).
 
#### 3.5.3 Como o fornecedor **fixo** declara a disponibilidade
 
```
RegraDisponibilidade   fornecedor_id,
                       profissional_id   ← NULO = horário da loja · preenchido só via Admin no MVP
                       dia_semana, hora_inicio, hora_fim
 
Bloqueio               fornecedor_id, profissional_id (nullable),
                       inicio, fim, motivo
```
 
> ✅ **Como o cálculo lê as duas tabelas** — `docs/arch/concorrencia-agenda.md` §10.8 D2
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
ViagemTaxiDog     fornecedor_id, veiculo_id, motorista_id (Profissional que dirige),
                  data, sentido (IDA | VOLTA), janela_inicio, janela_fim, ordem
ParadaTaxiDog     viagem_id, ordem, agendamento_id,
                  janela_inicio, janela_fim
                  a_caminho_em, chegada_real, saida_real   ← 3.7.7 (T-031)
                  ninguem_em_casa_em   ← X7 (T-096): nunca junto da saida_real (CHECK)
TentativaContato  parada_id, ligou_em, resultado, resultado_em, registrada_por_id
                  ← registro (G63): uma linha por ligação, nunca reescrita
BuscaNaoRealizada reserva_id + viagem_id (UNIQUE: uma por ida), marcada_por_id, marcada_em,
                  prazo_resposta (congelado), provas (foto das 4), estado,
                  respondida_em, decidida_em          ← G63 (T-032)
 
Fornecedor        + deslocamento_medio_minutos
                  + teto_tempo_fora_minutos      ← minutos absolutos (N8)
```
 
> **Os três toques do motorista (T-031).** *"A caminho"* grava `a_caminho_em`, *"Cheguei"* a
> `chegada_real`, *"Com o pet"* (ida) e *"Entregue"* (volta) a `saida_real` — o horário do
> servidor, nunca digitado. Quem tocou vai no log (`AgendamentoEvento` `PASSO_TAXI_DOG`, `dados
> = {passo, parada, viagem, sentido, vez}`), e o motor de notificações lê o `A_CAMINHO` para o
> *"desça"* (`CHAMADA_TAXI`, por pet, faixa = a vez). O toque vale para o grupo: as paradas
> seguidas, da mesma reserva, na mesma viagem. Nenhum toque muda o status do agendamento
> (§3.7.2). *"Vai atrasar no trajeto?"* grava um `PASSO_TAXI_DOG` com `passo = ATRASO` e os
> `minutos` em cada pet que o carro ainda não alcançou: o dono vê na montagem; o tutor não é
> avisado (decisão de 12/12/2026). O que ficou de fora: **G131** (`architecture.md` §7).
>
> **"Ninguém em casa" na volta (T-096, X7).** Passada a tolerância desde o *"Cheguei"*, o toque
> grava `ninguem_em_casa_em` — **nunca a `saida_real`**, que a exclusão de conta lê como
> *"Entregue"* (G147 (h)); um CHECK recusa as duas juntas e a marca antes da chegada. Os pets do
> grupo ganham uma **nova tentativa**: outra `ParadaTaxiDog`, no fim da mesma viagem (por isso
> não há `unique (viagem, agendamento)`). Uma só: sem ninguém de novo, o pet volta para a loja.
> O log é um `PASSO_TAXI_DOG` com `passo = NINGUEM_EM_CASA` e `dados.nova_tentativa`; o aviso ao
> pet shop é no topo da montagem (N12), nunca WhatsApp.

> **A busca não realizada (T-032, G63).** O dono marca *"Busca não realizada"* no cartão da busca
> (`taxi-dog.html` X6) só com as quatro provas relidas sob trava — `CHEGOU` no grupo, o *"desça"*
> da busca no log (`CHAMADA_TAXI_BUSCA`, não suprimido), uma `TentativaContato` e a tolerância
> vencida. Nasce a `BuscaNaoRealizada`, **uma por reserva em cada ida** (P3: os pets da mesma reserva
> podem ir em idas diferentes; `provas.agendamentos` diz de quem é a busca), com o prazo do tutor
> **congelado** (`BUSCA_NAO_REALIZADA_PRAZO_MINUTOS`) e a foto das provas; cada pet ganha um
> `PASSO_TAXI_DOG` com `passo = BUSCA_NAO_REALIZADA`. Estados: `AGUARDANDO` → `PEDIU_VOLTA` →
> `VOLTA_ACEITA` | `VOLTA_RECUSADA`; `REMARCOU_COM_TAXI_DOG`; `SEM_RESPOSTA` (a varredura, a cada
> minuto); `REMARCOU_SEM_TAXI_DOG` é espaço reservado da T-033. *"Mandar o motorista de novo"* põe
> paradas novas no fim da mesma ida — as da primeira busca ficam, são prova, e saem da tela do
> motorista. Com taxi dog, *"Não compareceu"* só pelo estado da busca: `SEM_RESPOSTA`, prazo vencido,
> `VOLTA_RECUSADA`, ou `VOLTA_ACEITA` com a nova espera provada. O que ficou de fora:
> **G132** (`architecture.md` §7).

> ✅ **Fechado com a Thábata em 11/12/2026 (T-029, PR #137).** (1) **`posicao` fica fora do MVP.**
> Nenhum documento dizia o tipo, e `ordem` já é a posição na rota; criar com tipo chutado reservaria
> o espaço errado. Entra quando o rastreio do motorista (step 2) definir o que é, como coluna
> anulável — migration barata. (2) **A tentativa de contato é tabela própria**, uma linha por
> ligação: é a evidência da contestação (`cancelamentos.md` §4.4, regra 5), e duas colunas na parada
> perderiam a primeira ligação quando há uma segunda.
>
> ✅ **Fechado com a Thábata em 11/12/2026 (T-030, PR #143).** (3) **As travas de motorista e
> veículo continuam NOT DEFERRABLE** (A77 (d)), com a condição de o dono ajustar fácil: a
> montagem tem *"Trocar motorista ou veículo"* num passo só, sem desfazer a viagem; o conflito
> volta como mensagem. A permuta entre duas viagens sobrepostas é o **G128**. (4) **A folga da
> previsão de retorno** (`notificacoes.md` §5.5) é o parâmetro `TAXI_DOG_FOLGA_VOLTA_MINUTOS`,
> **0** no ponto de partida: é o tempo entre o pet ficar pronto e o carro sair, só conta
> enquanto a volta não está montada, e muda com dado do piloto.

**O motorista é um `Profissional` que dirige** (`dirige = true`). Para quem **só** dirige, a
viagem não consome slot de atendimento de ninguém. ✅ *(13/12/2026, G134)* **Para quem atende
e dirige, a janela da viagem ocupa a agenda dele**: o trigger `motorista_sem_banho_no_horario`
recusa banho × viagem sobrepostos (`docs/arch/concorrencia-agenda.md` §10.2), e a grade tira a
pessoa daquela janela (§10.8 D2). O tempo que conta é a **janela da viagem** — o único que o
sistema enxerga (`architecture.md` §4.22). **Nome e placa vão na mensagem de chamada.**
 
⚠️ **`Veiculo` não é `Van`** — 3.9.2. ⚠️ **Ida e volta são um serviço só no MVP** — `docs/arch/roadmap.md` §8.18.

✅ **O taxi dog é MVP**, e o preço é escolha do fornecedor, em
**três estados** (`architecture.md` §4.9): **não oferece** · **oferece com taxa** · **oferece incluso**. No
snapshot `taxi_dog` da `Reserva` (§3.6.2), **valor 0 significa incluso**; na tela aparece
**"Incluso"**, nunca "R$ 0,00" (`architecture.md` §4.18). Continua **cobrado por reserva, não por pet**. A
política com tipo `FIXO | DISTANCIA` do `docs/arch/roadmap.md` §8.1 segue como preparação do step 2.

> ✅ **Construído (T-011).** No `Fornecedor`: `taxi_dog_modo` (`NAO_OFERECE` padrão · `COM_TAXA` ·
> `INCLUSO`) e `taxi_dog_preco_centavos` (anulável). CHECK `fornecedor_taxi_dog_preco_so_com_taxa`:
> preço preenchido e maior que zero **se e só se** com taxa. CHECK
> `fornecedor_taxi_dog_so_no_fixo_com_deslocamento`: quem oferece é Pet Shop e tem
> `deslocamento_medio_minutos`. Na `Reserva`: `taxi_dog` (padrão falso) e `taxi_dog_valor_centavos`,
> com o CHECK `reserva_taxi_dog_com_valor` (valor preenchido se e só se há taxi dog). **Oferecer é a
> declaração mais a área** com bairro ativo (`fornecedores.services.areas_de_taxi_dog`): área sem
> declaração não oferece (G99), declaração sem bairro ativo também não.
 
##### 3.5.4.1 ⚠️ O sistema calcula, não compõe
 
**Otimizador está fora do MVP.** Quem monta é o **fornecedor**; depois o sistema mostra a
espera **por pet**. **Nenhuma composição é bloqueada.**
 
##### 3.5.4.2 Teto de tempo fora de casa é **do fornecedor**, em **minutos absolutos**
 
O sistema **alerta — não bloqueia**. ✅ **N8:** minutos absolutos, não
múltiplo da duração — `notificacoes.md` §5.6. Múltiplo muda de significado conforme o
serviço; o dono pensa em *"não quero pet fora mais de 4 horas"* (`architecture.md` §4.21).

✅ **P5: na volta de 2+ pets, o teto conversa com a preferência do tutor**
(`multiplos-pets.md` §3.2.2). Em reserva com 2+ pets e taxi dog, o carrinho pergunta se, quando
um pet ficar pronto muito antes do outro, o tutor prefere **esperar e trazer juntos** (padrão)
ou **trazer cada um quando ficar pronto**. A preferência **só entra na conta se voltar juntos
estourar o teto de algum pet** — e entra na condição dos dois alertas da montagem (teto e P3):

| Situação | Resultado |
|---|---|
| Juntos **não** estoura o teto | voltam juntos; a preferência não entra em jogo. Separar gera o alerta P3 normal |
| Juntos estoura · tutor escolheu **"juntos"** | voltam juntos, com **alerta de teto** ao fornecedor |
| Juntos estoura · tutor escolheu **"separado"** | o fornecedor pode separar **sem o alerta P3** |

**Nada é bloqueado** (`architecture.md` §4.19). A preferência é atributo da **`Reserva`** (a volta é da reserva,
não do pet) e aparece no painel de montagem das viagens.

> ✅ **Construído (T-030, 11/12/2026).** `Reserva.volta_dos_pets` (`JUNTOS` padrão · `SEPARADO`,
> migration `agendamentos/0017`, com `db_default`). `criar_reserva` só grava a resposta com taxi dog
> e 2+ pets — onde o carrinho pergunta —; fora disso fica `JUNTOS`. Os dois alertas da montagem
> (`agendamentos/services/montagem_taxi_dog.py`) leem a preferência pela tabela acima; "juntos
> estoura" conta da ida de cada pet (sem ida montada, do atendimento menos o deslocamento) até o
> último `fim` + folga + deslocamento. A folga é o parâmetro `TAXI_DOG_FOLGA_VOLTA_MINUTOS` (0,
> fechado com a Thábata em 11/12/2026).

> ✅ **`Fornecedor.deslocamento_medio_minutos` vale também para o móvel.** No móvel ele é a
> **medição** que confirma "trânsito" no aviso de atraso: `agora − conclusão do atendimento
> anterior da mesma van` acima dele (`notificacoes.md` §6.4).
>
> O campo **já existe** (`fornecedores/models.py`, migration
> `fornecedores/0001`; `docs/status.md` §8) — **não há migration**. O que falta é valer para o
> móvel: o comentário diz *"só relevante para FIXO"*, o `clean` não o exige no móvel e o seed só
> o preenche em lojas fixas. Fila: **T-004** (seed) e **T-026** (comentário e `clean`).
 
#### 3.5.5 Fornecedor móvel: a vaga é a disponibilidade ✅
 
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
> ✅ **A parada pode nomear vans, opcionalmente** (3.5.5.2). Continua
> sem `van_id`: a escolha mora numa tabela de ligação (3.5.5.10), e **a van do atendimento
> continua no `Agendamento`**.
 
**✅ Modelo A — o roteiro é publicado antes.**
 
O dono **já sabe** onde ficar em cada dia da semana — é conhecimento de anos, e é ele quem
otimiza a rota. O sistema **publica a decisão dele** (`architecture.md` §4.21).
 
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
| Capacidade | **derivada** dos profissionais disponíveis e da duração (3.4.3, `docs/arch/concorrencia-agenda.md` §10.8 D2) | **declarada** — `vagas` (3.5.5.3) |
| Recurso que o cliente não escolhe | profissional | **van** |
 
**Não declarou vaga num dia? Não há agenda nesse dia.** Um mecanismo a menos.
 
##### 3.5.5.2 ⚠️ Ele declara **vaga**, não van
 
**A declaração é `região + horário + quantas vagas`.** Como a van atende **um pet por vez**
(3.9.2), o sistema deduz: **3 vagas às 15h = 3 vans ali às 15h**.
 
**É idêntico ao fornecedor fixo**, que abre "4 horários às 15h" sem nomear os banhistas.
 
> ⚠️ **Não existe `ParadaMovel.van_id`** — o operador real não quer prender a van ao declarar.

> ✅ **Ele *pode* escolher a van, e não é obrigado.** Ao
> declarar uma vaga (no roteiro, `PadraoParadaMovel`, ou num dia, `ParadaMovel`), o dono pode
> escolher vans — **opcional, até o número de vagas**. Sem escolha = **"Qualquer van"**, e o
> sistema atribui como hoje (`docs/arch/concorrencia-agenda.md` §10.8 D1). O caso real: a van que já vai estar naquela cidade.
>
> - **A escolha é preferência de rota, não contrato com o tutor.** O tutor **nunca vê a van**
>   (3.5.5.4) — exceção mantida: no taxi dog ele recebe **motorista e placa** (3.5.4), que é
>   outro veículo.
> - **A vaga não exige van**, e o cliente nunca escolhe nem vê. O dono só **pode declarar** a
>   rota que já tem na cabeça (`architecture.md` §4.21).
> - **Trava na declaração** (3.5.5.6): a van escolhida não pode estar em **duas paradas ativas
>   que se sobrepõem** (`[início, início + duracao_vaga)`) nem ter **atendimento ativo** nesse
>   intervalo em outra parada. **Diminuir `vagas` abaixo do número de vans escolhidas é
>   recusado.** Texto: *"A Van 2 já está em Santo André das 17h às 18h30. Escolha outra van ou
>   deixe 'Qualquer van'."*
> - **Van escolhida ocupada na hora da reserva → vai para outra van livre.** O tutor **não é
>   recusado**; o painel mostra *"Previsto: Van X · Foi: Van Y"* (3.5.5.4, G59).
> - **Remanejo no dia continua livre** (`docs/arch/concorrencia-agenda.md` §10.10 item 4).
> - **Tela:** *"Qual van vai? · opcional"* na declaração e a etiqueta da van no cartão da grade
>   (`marca-identidade.md` §7.3).
 
##### 3.5.5.3 ⚠️ A vaga é **declarada**, não derivada
 
**No móvel existe deslocamento entre clientes, e o sistema não o enxerga.** Derivar
prometeria 6 vagas onde cabem 3.
 
```
FIXO      capacidade DERIVADA    o sistema enxerga todo o tempo que ela consome
MOVEL     capacidade DECLARADA   falta o deslocamento entre clientes
```
 
Regra geral em **`architecture.md` §4.22**.
 
##### 3.5.5.4 A van entra no agendamento, não na vaga
 
```
Agendamento.van_id   ← atribuída pelo sistema · NULO só em fornecedor FIXO
```
 
Três coisas dependem disso: **a trava de sobreposição** (`docs/arch/concorrencia-agenda.md` §10.2), **o relatório de custo por
van** (3.9.3) e **o remanejo**.
 
> ⚠️ **O cliente nunca vê a van.**

✅ **Van escolhida ≠ van atribuída.** A escolha da vaga (3.5.5.2) é a **previsão**;
`Agendamento.van_id` é **a que foi**. Quando divergem — a escolhida estava ocupada na hora da
reserva, ou o dono remanejou —, o painel mostra *"Previsto: Van X · Foi: Van Y"*. **O
`Agendamento` não muda**: o relatório de custo por van (3.9.3) continua lendo `van_id`. O piloto
mede quanto diverge e por quê — **G59**, junto do G28.
 
##### 3.5.5.5 Declaração em lote — sexta ocorrência de `architecture.md` §4.14
 
**Padrão semanal gera as instâncias** para o horizonte rolante. **O dado continua sendo a
vaga concreta.** Editar uma semana não mexe nas outras.
 
⚠️ **A geração precisa de alarme** — se parar, o horizonte encolhe em silêncio e o cliente
vê *"sem horários"* em vez de erro. `architecture.md` §4.23.1, caso 4.

> ✅ **Construído (T-018):** `agendamentos/services/horizonte.py`. O gerador cria, para cada
> linha ativa do roteiro, a parada de cada data até hoje + `ANTECEDENCIA_MAXIMA_DIAS` que ainda
> não está coberta — **só cria, nunca altera**: parada editada, fechada ou declarada à mão fica
> como está. **Coberta** = já há parada com a chave do UNIQUE (fornecedor, região, data,
> horário) **ou** a linha do roteiro já gerou parada naquela **semana ISO** (`origem_padrao`) —
> assim a parada que o dono mudou de horário, cidade ou dia dentro da semana não volta no lugar
> antigo. **Parada gerada não muda de semana** (decidido em 10/12/2026): `editar_parada` recusa
> levá-la para outra semana ISO — *"Para mudar de semana, feche esta vaga e abra outra no dia
> novo."* — e o Admin não apaga parada (fecha-se com `ativa=False`), porque a apagada renasceria
> na geração seguinte. Pelo mesmo motivo, a linha do roteiro se desliga (`ativo=False`) e não se
> apaga, e a `origem_padrao` só o gerador escreve (no Admin é sempre só leitura). Cada parada nasce por `declarar_parada`, com o `Fornecedor`
> travado antes de ler o que existe (D3). Linha que estoura o teto ou perdeu a cobertura é
> **recusada naquela data e a geração segue**. O alarme: buraco do roteiro até hoje +
> **`HORIZONTE_MINIMO_DIAS` (28)** em fornecedor `APROVADO` vira `logger.error` (Sentry),
> uma vez por fornecedor; linha criada ou mudada há menos de 1 dia fica de fora.
> `tarefa_do_horizonte` gera e confere — o worker a agenda, diária (T-021).
>
> ✅ **Tirar e devolver a linha do roteiro (T-023; decidido pela Thábata em 11/12/2026).** Abrir
> ou fechar onde a van atende **não é "big deal"**: *"Tirar do roteiro"* desliga a linha e fecha
> as paradas livres dela marcando **`fechada_pelo_roteiro`**; adicionar de novo a mesma linha a
> reativa e **reabre só as marcadas**, com as vagas de agora e conferindo o teto. A fechada à mão
> (o feriado) não tem o marcador e continua fechada. CHECK
> `parada_movel_fechada_pelo_roteiro_so_fechada`: parada aberta nunca está marcada — reabrir por
> qualquer caminho (`editar_parada`) apaga o marcador. Com cliente, a parada não fecha: o aviso ao
> tutor é o pedido de remarcação (T-024, §17.11.11).
>
> ✅ **A parada que fica só para quem já está (G122 (b), T-024; decidido pela Thábata em
> 11/12/2026).** A parada que a mudança do roteiro tirou do lugar (*"Tirar"*, mudar a linha ou
> *"Só por um período"*) e que tem cliente — **Pix pendente conta** — ganha
> **`so_quem_ja_esta`**: **sai da venda na hora** (busca, grade, `vagas_livres_movel`, reserva e
> remarcação a recusam), as vagas descem ao que os clientes usam (o teto não conta vaga que
> ninguém pode ocupar) e ela **fecha sozinha quando esvazia** (`fechar_esvaziadas`: depois da
> resposta ao pedido, da expiração do Pix e no horizonte diário, travando Fornecedor → parada e
> reconferindo). CHECK `parada_movel_so_quem_ja_esta_so_aberta`; fechar ou mudar de lugar
> (`editar_parada`) zera. A linha que volta tira a marca e devolve a parada à venda — e o
> pedido aberto dos clientes dela fica `SEM_EFEITO`. Fecha com `fechada_pelo_roteiro` só quando
> a linha de origem está desligada; a soltada da linha fecha como à mão.
>
> ✅ **`PedidoRemarcacao` (T-024, §17.11.11)** — tabela própria, **um aberto por reserva**
> (UNIQUE parcial `estado = ABERTO`): `pedido_por` (o dono), `alcance` `PARA_SEMPRE | PERIODO`
> (+ `periodo_de`/`periodo_ate`, CHECK), `mudanca` (a frase), `sugestoes` (os 2 horários
> enviados, foto), `estado` `ABERTO | REMARCADO | CANCELADO | SEM_EFEITO` (+ `respondido_em`,
> CHECK), **`inicio_atingido`** (o horário que a mudança atingiu — o pedido só vale enquanto a
> reserva tem pet nele e ele não começou: o pedido velho não vira remarcação de graça) e
> `fechar_ao_sair` (Pet Shop, período: o pedaço por profissional que ficou aberto só por este
> cliente e fecha quando ele sai). Nasce **depois** do commit da mudança do dono, uma transação
> por reserva, Reserva → Pedido; a resposta trava Pet → Reserva → Pedido (§10.9).
 
##### 3.5.5.6 ⚠️ O teto: vagas simultâneas ≤ vans ativas
 
```
para qualquer instante t:
    Σ vagas das paradas ativas que cobrem t   ≤   nº de vans ativas do fornecedor
```
 
**Bloqueio na declaração**, não alerta: quem paga o erro é **o cliente que agendou e fica
sem van**.
 
⚠️ **Não é exclusion constraint** — é soma entre linhas. Vai na camada de serviço (`architecture.md` §4.19).
⚠️ **Requer `duracao_vaga_minutos`** no fornecedor móvel, e que ele **cadastre as vans**.
 
✅ **Concorrência do teto** — *`docs/arch/concorrencia-agenda.md` §10.8 D3.* Todo caminho que altera um dos lados da
desigualdade faz `SELECT … FOR UPDATE` na linha do `Fornecedor` antes de conferir: **criar ou
editar `ParadaMovel`**, **gerar o horizonte** (worker) e ⚠️ **desativar uma `Van`** — o
número de vans cai e o teto seria violado em silêncio.
 
✅ **E a parada tem o próprio teto** — *`docs/arch/concorrencia-agenda.md` §10.8 D3b:* agendamentos ativos numa `ParadaMovel` ≤
`vagas`. A reserva faz `SELECT … FOR UPDATE` na parada antes de contar.

✅ **E a van escolhida tem a própria trava** — *3.5.5.2.* Conferida em
`conferir_parada`, **sob o mesmo `FOR UPDATE` no `Fornecedor`** do teto: a van escolhida não
está em outra parada ativa sobreposta, nem tem atendimento ativo no intervalo em outra parada;
e `vagas` ≥ nº de vans escolhidas. **Sem exclusion constraint na tabela de ligação** — a
sobreposição depende da `duracao_vaga` do fornecedor e do horário da parada, que não moram na
ligação (`architecture.md` §4.19, camada de serviço).
 
##### 3.5.5.7 A granularidade da região é o controle de rota — **e no MVP é a cidade**
 
Declarar **a cidade** aceita qualquer endereço dela; declarar **o bairro** aperta a rota.
 
**✅ No piloto a vaga é por CIDADE** (G19, G27).

> ✅ **A curadoria de `Regiao` tipo `BAIRRO` é antes do piloto (G55)** — o taxi dog está no
> piloto e o cartão da busca mostra o bairro (§3.8.6). Isso não muda a vaga do móvel, que
> segue declarada por cidade.
 
##### 3.5.5.8 Móvel que cobre a região mas não tem vaga aberta
 
**Aparece na busca, com a próxima data disponível** — *"vai até você · próxima vaga: terça,
14h"*. É `architecture.md` §4.18.
 
| | `AtendimentoRegiao` | `ParadaMovel` |
|---|---|---|
| Responde | *"eu atendo essa região?"* | *"quando eu estou lá, e quantos cabem?"* |
| Declarado | uma vez, no cadastro | toda semana, em lote |
| Usado em | **busca** | **agenda** |
 
##### 3.5.5.9 Decisões de construção da E2.3
 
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
  ativo → erro ("remaneje antes"); o remanejo é E2.5 (`docs/arch/concorrencia-agenda.md` §10.9 G).
- **Parada com agendamento em `STATUS_ATIVOS`:** `horario_inicio`, `data`, `regiao` e
  `ativa=False` são recusados ("remarque ou cancele antes") — "agenda livre, reserva travada"
  (3.5.3). Só `vagas` muda: para cima respeitando o teto, para baixo até o reservado. Sem
  reserva, tudo menos o `fornecedor` é editável.
- O Admin da `ParadaMovel` salva pelo serviço, com o lock do teto. **O da `Van` também:**
  `ativa` True→False passa por `desativar_van` — o Admin não contorna a D3.
- `vagas_livres_movel(fornecedor, regiao, data)` é leitura sem lock: só parada com vaga
  restante **e** van livre, vans **na ordem de preferência do 3.5.5.10**. Quem garante é a
  E2.4, com o `FOR UPDATE` da parada (D3b).

##### 3.5.5.10 Van escolhida na vaga — desenho técnico ✅ *construído na T-028*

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
  `SET CONSTRAINTS ALL IMMEDIATE` de sempre (`docs/arch/concorrencia-agenda.md` §10.9); candidato que falha cai pelo **savepoint**
  e o próximo é tentado; `DeadlockDetected` vira a mensagem do `docs/arch/concorrencia-agenda.md` §10.6.
- **Multi-pet em sequência** (`docs/arch/concorrencia-agenda.md` §10.9 F): o pet seguinte **prefere a van que já está no
  endereço**, se livre, **mesmo que a vaga seguinte tenha outra van escolhida** — não faz sentido
  trocar de van na porta do mesmo tutor.
- **`vagas_livres_movel`** devolve as vans nessa mesma ordem.
- **`desativar_van`:** com **atendimento futuro**, recusa como hoje (3.5.5.9). Com **só
  escolhas futuras**, tira a van das paradas e dos padrões futuros — que viram "Qualquer van" — e
  **informa** o dono.
- **Gerador do horizonte** (3.5.5.5): copia as escolhas do padrão para a parada. Se a van não
  puder (sobreposição, van inativa), **a parada nasce sem aquela escolha** e o painel mostra um
  alerta. **A geração nunca falha por causa disso** — parar o gerador encolheria o horizonte em
  silêncio (`architecture.md` §4.23.1, caso 4).

> ✅ **Construído (T-028, 11/12/2026):** `agendamentos/models/parada_movel.py` (as duas
> ligações, migration `agendamentos/0020`) e `agendamentos/services/parada_movel.py`:
> `VanEmOutroLugar` e `MaisVansQueVagas` são `ValidationError` no campo `vans` (o Admin e a
> tela já as mostram); a sobreposição é conferida para a van que **entra** e, se a parada
> mudou de lugar ou reabriu, para todas — a escolha que já estava não é rediscutida ao mudar
> só as vagas (o remanejo continua livre). **No roteiro** a trava é entre linhas do mesmo dia
> da semana que se sobrepõem (mock M11); contra as paradas concretas, quem confere é cada
> parada gerada (`copiar_escolhas`: a van que não cabe fica de fora, nunca recusa). A ordem
> de preferência é `ordem_das_vans`, usada por `vagas_livres_movel` — e por isso pela
> reserva, pela remarcação e pelo pedido de remarcação. Editar a van da linha leva a escolha
> às paradas que acompanham a linha (como as vagas). *"Previsto: Van X · Foi: Van Y"* na
> agenda do dia: a escolhida que nenhum outro atendimento da parada usou (*"Van 1 ou Van 2"*
> se sobrar mais de uma); ganha do previsto do remanejo. **As duas fases da reserva:** o plano
> (`_plano_movel`) é a leitura de `vagas_livres_movel` depois do lock da parada, sem lock de van;
> a execução trava **juntas, em ordem de id**, as candidatas de cada pet (pets em `(inicio, id)`,
> D4) e só então escolhe pela preferência — travar na ordem de preferência cruzaria duas reservas
> em paradas sobrepostas com escolhas cruzadas (achado do `revisor-de-agenda`). **"Só por um
> período"** confere a van da folha em cada parada mudada e recusa como no M11 (o dono está na
> tela); o gerador e a linha *"para sempre"* deixam de fora com alerta. Pendências no G130.

##### 3.5.5.11 Equipe da van no dia ✅ *construído na T-090 (15/12/2026)*

```
EquipeVan   van (FK, PROTECT) · data (dia de parede) · a_partir_de (FK Agendamento, nulo = começo do dia)
            · a_partir_de_inicio (o combinado dele, congelado) · motorista (FK Profissional)
            · atende (FK Profissional) · registrada_por (FK User) · criado_em
            CHECK equipe_van_a_partir_de_com_inicio (os dois nulos ou os dois preenchidos)
```

- **Só Pet Móvel** (G134, `docs/arch/telas.md` §17.11.12). No Pet Shop quem atendeu é o
  `Agendamento.profissional`; no taxi dog, o motorista da viagem.
- **Cada linha é uma declaração**, não "a equipe do dia": *"desta van, neste dia, a partir deste
  atendimento, quem dirige é X e quem atende é Y"*. A equipe de um atendimento é a da declaração
  **mais nova (maior `id`) entre as que começam nele ou antes dele**, na ordem da fila `(inicio, id)`,
  com a posição da troca **congelada** em `a_partir_de_inicio` — remarcar o atendimento da troca
  não move a troca (§4.17) —
  `agendamentos.services.equipe_da_van.equipe_efetiva`. Assim a troca vale do atendimento
  escolhido até a próxima troca, e não do relógio.
- **Append-only, com trigger** (`equipe_van_append_only`, como o `AgendamentoEvento`, §3.7.5):
  as linhas são o log. Corrigir um dia passado é declarar de novo; a equipe de antes é a efetiva
  sem a declaração nova, com autor e hora em `registrada_por`/`criado_em`.
- **O `Agendamento` não ganhou coluna**: o atendimento *aponta* para a equipe pela regra acima,
  lida na hora. Uma FK gravada na conclusão seria uma segunda cópia do fato, que cada correção
  teria de reescrever (§4.23).
- **Na declaração:** pessoas da unidade da van, ativas e com a função (`dirige` / `atende`) —
  outra empresa ou unidade é recusada (§16.1); o atendimento é desta van e deste dia; dia futuro
  é recusado. Dono e `OPERADOR` fazem igual (G134). *"Na Van 2 hoje"* é aviso, não trava.

#### 3.5.6 ⚠️ No MVP o cliente escolhe o **horário**, não o recurso
 
> ✅ O cliente escolhe o horário e o sistema atribui o
> profissional (fixo) ou a van (móvel). A escolha de profissional segue no **step 2** (`docs/arch/roadmap.md` §8.11).
 
```
MVP:      pet  →  serviços  →  horário          (o sistema atribui o recurso)
Step 2:   escolha e preferência de profissional (`docs/arch/roadmap.md` §8.11)
```
 
- **`Agendamento.profissional` continua existindo** — muda **quem preenche**.
- **O fornecedor pode remanejar no painel.**
- **O multi-pet paralelo fica mais simples** (`multiplos-pets.md` §3.1).
- ✅ **O recurso é atribuído na criação**, com o agendamento já em `AGUARDANDO_PAGAMENTO` —
  nunca depois do pagamento. É o que faz a constraint de `docs/arch/concorrencia-agenda.md` §10.2 travar o slot durante a
  janela de 20 min. **Regra de escolha: o primeiro recurso livre, por ordem de cadastro.**
  *`docs/arch/concorrencia-agenda.md` §10.8 D1.* No móvel, a ordem é a de preferência do
  3.5.5.10 (vans escolhidas na vaga primeiro). **No fixo (G66), quem escolhe é a grade:** ela devolve um plano (pet, início, profissional) e a criação confere esse
  plano exato, sem reatribuir — o primeiro livre por ordem de cadastro vira o primeiro ramo da
  busca da grade. O tutor continua sem ver o profissional.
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

> ✅ **Construído (T-011):** `janela_de_antecedencia(fornecedor, taxi_dog=True)` soma o deslocamento
> médio do Pet Shop; a grade do fixo, a releitura do horário escolhido e `criar_reserva` usam a
> mesma função (§4.18). Trocar a opção no carrinho relê o horário escolhido e o descarta, com
> aviso, se ele caiu dentro da antecedência nova.
 
### 3.6 `Reserva`, `Agendamento` e itens ✅
 
#### 3.6.1 O princípio: o catálogo é presente, o agendamento é passado
 
**A reserva já paga não pode mudar junto com o catálogo.** Se a tela recalcular o histórico
na tabela vigente, o comprovante mente — e é ele que vira prova numa contestação.
 
**Passado não se recalcula.** É `architecture.md` §4.7.
 
#### 3.6.2 Três níveis
 
```
Reserva                    ← o dinheiro e a ida
  uuid, fornecedor, cliente, criada_em
  endereco_snapshot              ← ver 3.6.10
  valor_total_centavos           snapshot
  comissao_percentual            snapshot
  taxi_dog                       bool + valor_centavos snapshot   ← por RESERVA
                                 ← valor 0 = incluso (§3.5.4)
  originada_de                   FK → Reserva, NULO   ← a reserva da qual esta nasceu
                                 (G63 — genérica, não só taxi dog)
  taxi_dog_encerrado_em          datetime, NULO  ← "Remarcar sem taxi dog" (G132 (b), T-096):
                                 o taxi dog comprado (e o valor) ficam; a marca diz que ele
                                 não vale mais — logística lê `taxi_dog_vale`, dinheiro não o
                                 põe em linha nenhuma. CHECK: só com `taxi_dog`
  pagamento_id                   referência no gateway
  status_pagamento               PENDENTE | PAGO | ESTORNADO_PARCIAL | ESTORNADO
  serie_id                       ← nulo (recorrência, `docs/arch/roadmap.md` §8.5)
 
  └── Agendamento            ← um por pet
        uuid, reserva_id, pet
        profissional                       ← NULO em fornecedor MOVEL
        van_id                             ← NULO em fornecedor FIXO   (3.5.5.4)
                                           ← exatamente um dos dois (`docs/arch/concorrencia-agenda.md` §10.2, CHECK)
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
 
##### ✅ O que a E3.2b construiu
 
**Construído:** `ItemAgendamento` inteiro e os seis campos de snapshot do `Agendamento` —
`valor_centavos`, `porte`, `pelagem`, `peso_kg`, `condicoes_aplicadas`, `buffer_minutos`.
Quem grava é `criar_reserva`, **a partir da `Composicao`** (§3.4.9) e nunca re-derivando do
`Pet` ao vivo: entre compor e inserir o tutor pode editar o peso, e o que vale é o que
decidiu o preço (`architecture.md` §4.7).
 
- **Os seis são `NOT NULL` e não têm default** — snapshot que nasce vazio por esquecimento
  é falha silenciosa (`architecture.md` §4.23). Sem default, quem esquecer leva `IntegrityError`.
- **`condicoes_aplicadas` é lista de `{slug, acrescimo_minutos}`, não FK para
  `CondicaoPet`**: o acréscimo é o do fornecedor **naquele dia**, e `IDOSO` é derivado na
  data do atendimento (R4). Nada disso sobrevive numa FK ao dado vivo.
- **`ItemAgendamento` é `ModeloImutavel`** — a única porta de escrita é `criar_reserva`, e
  o Admin é só leitura (inline sem add/change/delete).
- **A invariante `(modo = 'INCLUSO') = (preco_centavos = 0)` é CHECK no banco** (§3.4.9,
  `architecture.md` §4.19), junto com `modo IN (COBRADO, INCLUSO)`, `duracao_minutos > 0` e
  `UNIQUE (agendamento, servico)`. `NAO_OFERECE` bate **duas** vezes: no CHECK e no
  `varchar(7)` da coluna.
- **`valor_centavos = Σ itens.preco_centavos` fica na camada de serviço**, não no banco —
  cruza duas tabelas, então é `architecture.md` §4.19 linha 2, com teste em cima.
- **A migration entrou sem backfill** porque `agendamentos_agendamento` estava **vazia em
  produção**, conferido no Neon antes de gerar. Fora dessa condição, `NOT NULL` novo exige
  backfill (skill `migration-segura`).
 
**Continua fora:** os agregados de dinheiro e o `status_pagamento` da `Reserva` (E5, `docs/arch/financeiro.md` §14) ·
`ordem_fila` (E4) · `observacao_atendimento` e `registro_tecnico`. *(O `endereco_snapshot`
entrou na E3.x3, logo abaixo.)*
 
> ⬜ **Adiado, e é adiamento registrado, não esquecimento:** o **trigger append-only no
> `ItemAgendamento`**, quando existir caminho de escrita — ajuste de valor, step 2 (`docs/arch/roadmap.md` §8.4).
> Hoje não há o que ele barre, e o trigger do `docs/arch/concorrencia-agenda.md` §10.10, decisão 1 é o molde pronto.
> **O mesmo vale para o snapshot do taxi dog na `Reserva`** (`taxi_dog`, `taxi_dog_valor_centavos`,
> T-011, 07/12/2026): a `Reserva` é `ModeloBase`, e só o Admin só leitura impede a edição — um
> `update()` muda o valor cobrado sem rastro. Entra no mesmo trigger, quando ele vier.

##### ✅ O que a E3.x3 construiu: o endereço do atendimento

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
  pessoal à toa (`docs/arch/seguranca-lgpd.md` §16.3).
- **O endereço é do tutor da reserva e cai na região da parada de TODOS os pets** — a
  própria cidade ou um bairro filho dela, a mesma regra da busca (§3.8.3). Endereço sem
  região (CEP fora das curadas) não cai em lugar nenhum. Tudo isso roda **antes do primeiro
  `FOR UPDATE`** e é `ReservaInvalida` com mensagem pronta.
- **A região é reconferida sob o lock**, no mesmo passo que reconfere a antecedência:
  `editar_parada` troca a `regiao` de uma parada sem reserva, e entre a validação e o
  `FOR UPDATE` a van poderia ser mandada a um endereço fora da vaga sem nada estourar
  (`architecture.md` §4.23).
- **CHECK `reserva_endereco_inteiro_ou_nenhum`** (`architecture.md` §4.19): os seis nulos, ou os seis
  preenchidos com CEP, logradouro e número não vazios. Complemento e bairro podem ser `''`
  — o ViaCEP devolve bairro vazio. *"Obrigatório no móvel"* cruza com `fornecedor.tipo` e
  mora no serviço; o banco guarda só o "inteiro ou nenhum".

> ⚠️ **Sem FK para `Endereco` — exceção deliberada à regra do snapshot** ("guarda-se o
> resultado e mantém-se a FK", acima). A FK do snapshot serve para "de quem é" e para
> relatório; aqui o "de quem é" já está em `cliente`, e uma FK para a linha viva seria um
> **segundo caminho até o dado mais sensível do sistema** (`docs/arch/seguranca-lgpd.md` §16.3), que a anonimização da E7
> teria de seguir (`docs/arch/seguranca-lgpd.md` §16.4). Sem ela, o tutor apaga a própria casa sem nada o segurar, e a ida
> de três meses atrás continua verdadeira.

> ✅ **Construído (T-011): o ramo taxi dog do §3.6.10.** `criar_reserva(..., taxi_dog=True)` só
> no Pet Shop que declara oferecer; o endereço é obrigatório, do tutor e **dentro da área do taxi
> dog** — bairro ativo declarado, pela regra única de `fornecedores.services` (`areas_de_taxi_dog`,
> `taxi_dog_cobre`), a mesma da busca e do carrinho. Conferido antes de qualquer lock, pela mesma
> porta (`_validar_endereco`). Sem taxi dog, o Pet Shop continua sem receber endereço
> (`ValueError`). A área não é reconferida sob lock: não há lock em `AtendimentoRegiao`, e bairro
> em uso não se desativa (G79).
 
##### ✅ O que a E3.x4 construiu: a observação do atendimento e o que o carrinho vende

Lacuna achada ao planejar a E3.5 (`docs/arch/telas.md` §17): a caixa de observação do carrinho
(`catalogo-servicos.md` §6.2) não tinha onde gravar, *"o pedido da última vez"* não tinha
consulta, e o carrinho não tinha a lista do que o fornecedor oferece para aquele pet. Entrou
**antes** das telas, para elas não inventarem regra de domínio (`docs/arch/telas.md` §17.3).

**Construído:**

- **`Agendamento.observacao_atendimento`** — `TextField(blank=True, default="")`, uma por
  pet. Migration `0009`: um `AddField`, sem backfill e sem tocar dado (o `NOT NULL` sobe
  com o default). O Django larga o `DEFAULT` logo depois, então **`INSERT` cru que
  enumera colunas passa a preencher** (como já era com `confirmacao`).
  ⚠️ **É o único campo do snapshot com default, de propósito:** vazio é resposta legítima
  (a maioria dos banhos não tem instrução) — nos seis campos do §3.6.2 vazio é esquecimento.
- **`ItemFixo`/`ItemMovel` ganham `observacao: str = ""`**, e `criar_reserva` grava o texto
  **sem as bordas** — o mesmo `strip()` que confere o limite (`_observacao_do`).
- **`OBSERVACAO_MAX_CARACTERES = 500`** em `nucleo/parametros.py` (`architecture.md` §4.12). A recusa é
  `ReservaInvalida` com mensagem pronta (*"A observação de Thor tem 501 caracteres; o máximo é
  500."*), **antes de qualquer lock** e **sem CHECK no banco** — regra de entrada (`architecture.md` §4.19), e
  o limite é parâmetro. O teste da borda: 500 passa, 501 recusa.
- **`ultima_observacao(pet)`** — a mais recente **com texto**, de **qualquer status** (inclusive
  `EXPIRADO`) e **qualquer fornecedor**; `""` sem histórico. Sem `.para(membro)`: é fluxo do
  cliente, e conferir que o pet é do cliente logado é da view.
- **`catalogo.services.celulas_oferecidas(pet)` e `servicos_oferecidos(fornecedor, pet)`** — a
  regra do que se pode vender a um pet num lugar só: célula do porte e da pelagem dele, de
  item **ativo**, em modo `COBRADO`/`INCLUSO`, de serviço **ativo e não bloqueado** (§5.7).
  **A busca lê a mesma regra** (`busca._tem_celula_para`): o pet shop só aparece
  na lista se o carrinho tem o que vender nele.
- **Admin:** o campo entra em `CAMPOS_DO_AGENDAMENTO` e fica **readonly**. Como `save_model`
  só chama `remanejar`, um campo editável ali seria edição que some em silêncio (`architecture.md` §4.23).

> ⚠️ **A busca com pet e dois casos de borda.** Fornecedor cuja **única** célula é de
> serviço **bloqueado** (§5.7) — só existe se alguém a criou à mão, porque `gerar_matriz` já
> pula os bloqueados — ou de serviço **desativado pela plataforma** **sai da lista**: não tem
> nada para vender. É o efeito pedido, e os dois casos têm teste com controle positivo.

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
| **Dinheiro** | `MovimentoFinanceiro` | `docs/arch/financeiro.md` §14.2 — nível próprio, append-only |
 
#### 3.6.5 Pagamento: captura imediata, no ato do agendamento
 
**Pix e cartão iguais.** A pré-autorização foi descartada: a janela não cobre 1 mês,
**Pix não tem pré-autorização**, e a falha chegaria na véspera com o slot reservado.
 
E o principal: **a escada de retenção só funciona porque a plataforma já tem o dinheiro.**

> ✅ **No MVP, Pix direto ao fornecedor, antecipado.** A plataforma não
> toca no dinheiro e **não há gateway**. O tutor paga pela chave Pix do pet shop (3.9.1) e o
> **fornecedor confirma na agenda do dia** — *"Recebi o Pix"* (3.7.3). O seletor mostra cartão,
> Apple Pay e Google Pay **desabilitados, com "Em breve"**. A captura imediata acima, Pix e
> cartão, **vale para o step 2**, com o gateway. **A escada de retenção continua sendo a regra e
> aparece nas telas** — no MVP quem aplica é o fornecedor, fora da plataforma (`architecture.md` §6).
>
> ✅ **O Pix do MVP tem 20 minutos**, o mesmo prazo do gateway no step 2:
> sem *"Recebi o Pix"* nesse prazo, a reserva expira sozinha (3.7.3; `docs/telas.md`,
> pergunta 12). A devolução, quando houver, é **pelo pet shop, pelo Pix, em até 24 horas** (`architecture.md` §6).
 
#### 3.6.6 A janela de ajuste é o período de retenção
 
```
1. captura → subconta do fornecedor no gateway, RETIDO
2. ←── janela de ajuste: qualquer mudança é uma ordem via API ──→
3. conclusão → 24 horas de contestação, depois do registro do pet shop (cancelamentos.md §6.3) → repasse na segunda
4. depois do repasse: vira negociação manual
```

> ✅ **Step 2.** Sem gateway no MVP não há subconta, retenção nem
> repasse — o dinheiro já está com o fornecedor. Esta janela, o split (3.6.7) e o repasse voltam
> com o gateway.
 
#### 3.6.7 ⚠️ O split é **recalculado**, não estornado parcialmente
 
Numa reserva de R$ 290 com 10%, **cartão** (taxa R$ 9,16, absorvida pelo fornecedor —
`docs/arch/financeiro.md` §14.1):
 
| Situação | Cliente | Fornecedor | Pet Hub | Gateway |
|---|---|---|---|---|
| Atendimento normal | — | R$ 251,84 | R$ 29,00 | R$ 9,16 |
| Cancela ou remarca com +4h | R$ 290,00 | — | **−R$ 9,16** | R$ 9,16 |
| Remarca com −4h (MVP) | — | — | — | — *(nada se move)* |
| Cancela com −4h (25%) | R$ 217,50 | R$ 63,34 | R$ 0 | R$ 9,16 |
| Não compareceu (50%) | R$ 145,00 | R$ 135,84 | R$ 0 | R$ 9,16 |
| Fornecedor cancelou · recusa por atraso | R$ 290,00 | — | **−R$ 9,16** | R$ 9,16 |
 
> ⚠️ **Onde a plataforma aparece negativa, é a regra de `docs/arch/financeiro.md` §14.1 funcionando:** se ninguém
> retém, a taxa é dela. **O fornecedor nunca fica negativo.**
 
#### 3.6.8 O que a janela **não** resolve
 
- **A taxa do gateway não volta** no estorno — quem a absorve está em `docs/arch/financeiro.md` §14.1.
- **O estorno no cartão demora** — até dois ciclos de fatura. Vira texto de template.
- **Estorno parcial precisa existir no gateway** (`docs/arch/roadmap.md` §9.3).
#### 3.6.9 ⚠️ O combinado e o previsto são campos diferentes
 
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
 
E o snapshot vale nos dois casos (`architecture.md` §4.7). ⚠️ **E o endereço precisa cair na `regiao_id` da
vaga escolhida** — com a vaga por cidade, é uma comparação de cidade.

> ✅ **No ramo taxi dog, o endereço confere contra a área do taxi dog, e
> ela considera só bairros ativos.** É a mesma regra da busca (a região do endereço é o bairro
> declarado em `AtendimentoRegiao` `TAXI_DOG` ou está nele — regra única da T-010, `regioes/services.py`
> — e o bairro tem de estar `ativa`). Com a G79 (§3.8.2), um bairro de área de taxi dog não pode
> ser desativado; a regra fica escrita para a T-011 e a T-012 não terem de escolher.
>
> ✅ **E o bairro escolhido pelo tutor conta** *(§3.8.1)*: quando o ViaCEP não dá um
> bairro curado (fora da lista, vazio ou fora do ar) e o tutor escolhe na lista, o bairro
> escolhido é a região do endereço — para a busca e para a área do taxi dog.
 
### 3.7 Estados, histórico e origem ✅
 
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
 
⚠️ **Quem expira é o motor de tempo** (`docs/arch/concorrencia-agenda.md` §10.4) — a constraint é literal e continuaria
bloqueando o slot.
 
⚠️⚠️ **E isso só funciona se o webhook chegar.** Se não chegar, o cliente pagou e o
agendamento expirou — **a solução é a reconciliação de `docs/arch/financeiro.md` §14.5.**

> ✅ **No MVP quem confirma é o fornecedor.**
>
> ✅ **Status e origem do *"Cancelar por falta de pagamento"*** *(09/12/2026, Thábata)*: transição nova
> **`AGUARDANDO_PAGAMENTO → CANCELADO`** em `TRANSICOES`, com **origem `CLIENTE`** (quem não pagou)
> e **ator `FORNECEDOR`** (o dono clica), e `dados["motivo"] = "FALTA_DE_PAGAMENTO"`. **Separado de
> `EXPIRADO`**: as telas já são diferentes (*"Reserva cancelada por falta de pagamento"*, `checkout-pix.html`
> X1–X3, × *"Reserva expirada"*, E1–E3). As métricas de confiabilidade **excluem** esse motivo
> (regra abaixo: não conta para nenhum dos lados). A mesma transição serve ao tutor que cancela
> antes do Pix (T-033), com origem e ator `CLIENTE`. Quem constrói é a T-017. Webhook e a borda do estorno automático vão para o **step 2**, com o gateway.
> Enquanto o fornecedor não confirma, a agenda mostra **"Pagamento pendente"**.
>
> ✅ ***A regra de produto das duas transições***:
>
> - **"Recebi o Pix"** pede confirmação **com o valor** (*"Recebeu este Pix?"*) e **não tem
>   desfazer**.
> - **"Cancelar por falta de pagamento"** vale **desde a criação da reserva até ela expirar**;
>   pede para conferir o extrato e oferece *"Ligar"*.
> - **Só o dono vê o valor e os dois botões.** O `OPERADOR` vê *"Pagamento pendente"* e
>   *"Ligar"* (`docs/arch/seguranca-lgpd.md` §16.2).
> - **No cancelamento por falta de pagamento, o tutor vê** *"Reserva cancelada: o pet shop não
>   recebeu o Pix. Se você já pagou, fale com o {pet shop}"*, com o contato. **Não conta na
>   confiabilidade de nenhum dos lados, não tem retenção, e o horário volta a ficar livre.** Se o
>   tutor tinha pago, quem devolve é o pet shop (G65).
> - ⚠️ **Risco registrado, sem decisão:** a confirmação é manual — se o dono esquecer, o tutor que
>   pagou fica em *"Pagamento pendente"*. **Observar no teste com o Studio** (**G68**).
>
> ✅ **O Pix do MVP tem prazo de 20 minutos** (`docs/telas.md`, pergunta 12):
>
> ```
> AGUARDANDO_PAGAMENTO ──("Recebi o Pix", dono, dentro dos 20 min)──► AGENDADO
>          ├──("Cancelar por falta de pagamento", dono, dentro dos 20 min)──► CANCELADO
>          └──(20 min sem "Recebi o Pix", motor de tempo)──────────────────► EXPIRADO
> ```
>
> - **20 minutos, configurável** — o mesmo prazo do gateway no step 2. Quem expira é o **motor de
>   tempo** (`docs/arch/concorrencia-agenda.md` §10.4, **T-067**), com `ator` e `origem` **`SISTEMA`** (3.7.4), e o horário volta a
>   ficar livre. A transição `AGUARDANDO_PAGAMENTO → EXPIRADO` já existe no código.
> - **Não há confirmação depois do prazo** (piloto controlado): *"Recebi o Pix"* sobre reserva
>   expirada é **recusado**.
> - **Reserva criada:** *"Pague até as {hora}"*, sem contagem regressiva (`checkout-pix.html`
>   R1–R5). **Agenda do dia:** o cartão pendente do **dono** mostra *"Pix de R$ X ainda não
>   confirmado · expira às {hora}"* e **sai da agenda quando expira**; o `OPERADOR` continua vendo
>   só *"Pagamento pendente"* e *"Ligar"* (`docs/arch/seguranca-lgpd.md` §16.2).
> - **O tutor vê "Reserva expirada"** (selo *"Cancelada"*), com *"Agendar de novo"* e a rede de
>   segurança *"Se você já fez o Pix, fale com o {pet shop}."* (`checkout-pix.html` E1–E3). A
>   notificação é a mesma *"Reserva cancelada por falta de pagamento"* (`notificacoes.md` §10).
> - **O tutor que cancela antes de fazer o Pix não paga nada**, mesmo com menos de 4h
>   (`cancelamentos.md` §3; 3.7.4).
> - ⚠️ **Risco, sem decisão:** o tutor faz o Pix **depois** dos 20 min, a reserva já expirou e
>   quem devolve é o pet shop — **G71**, observar junto do G68.
>
> ✅ **Fechado com a Thábata em 11/12/2026 (T-067, PR #133).** (1) **O prazo é congelado na
> reserva:** `Reserva.pix_expira_em`, gravado na criação; a tela, as ações do dono, o Painel e a
> varredura leem dali, e mudar `PIX_PRAZO_MINUTOS` só vale para reserva nova (*"a âncora é o que
> foi combinado"*). CHECK `reserva_pix_expira_depois_da_criacao`. (2) **O tutor lê "Reserva
> expirada" pelo relógio**, no instante do prazo, sem esperar a varredura
> (`minhas_reservas._status_visto`): nunca a chave Pix vencida. O banco só muda com o motor.
> (3) **Só o sistema expira:** o dono não tem *"Cancelar por falta de pagamento"* depois do prazo —
> um segundo caminho (CANCELADO × EXPIRADO) para o mesmo fato. Sem worker no ar o horário fica
> preso, por isso o worker em produção (G83, T-043) é condição do piloto com cliente de verdade.
 
#### 3.7.4 `origem` — o campo que decide dinheiro
 
| Situação | `ator` | `origem` | Dinheiro |
|---|---|---|---|
| Cancela ou remarca com +4h | CLIENTE | CLIENTE | 0% |
| Remarca com −4h | CLIENTE | CLIENTE | 0% no MVP — consome 1 das 2 |
| Cancela com −4h | CLIENTE | CLIENTE | retém 25% |
| Não compareceu | FORNECEDOR *(declarou)* | CLIENTE | retém 50% |
| Fornecedor fechou o dia | FORNECEDOR | FORNECEDOR | estorno integral · no MVP, o pet shop devolve pelo Pix (`ReservaFechada`, 3.7.6) |
| Tutor escolhe outro horário **levando o Pix** da reserva fechada *(T-035)* | CLIENTE | FORNECEDOR | 0% — o Pix pago vai com a reserva nova · **não consome** as 2 remarcações tardias |
| **Recusa por atraso** | **CLIENTE** | **FORNECEDOR** | **estorno integral** |
| Busca do taxi dog não realizada → remarca **sem** taxi dog *(G63)* | CLIENTE | CLIENTE | taxi dog retido · consome 1 das 2 |
| Busca do taxi dog não realizada → remarca **com** taxi dog *(G63)* | CLIENTE | CLIENTE | reserva encerra: taxi dog retido, serviços estornados · reserva nova |
| Busca não feita por culpa do pet shop *(G63)* | qualquer | **FORNECEDOR** | estorno integral |
| Cliente cancela por um **pedido de remarcação** — o dono mudou horário ou roteiro *(G61)* | CLIENTE | **`MUDANCA_AGENDA_FORNECEDOR`** | estorno integral |
| Cliente remarca por um **pedido de remarcação** *(G61)* | CLIENTE | **`MUDANCA_AGENDA_FORNECEDOR`** | 0% · **não consome** as 2 remarcações tardias |
| Pagamento expirou *(no MVP: o Pix sem "Recebi o Pix" em 20 min, 3.7.3)* | SISTEMA | SISTEMA | nada a estornar |
| Tutor cancela **antes de fazer o Pix** *(`docs/telas.md` pergunta 12)* | CLIENTE | CLIENTE | **sem custo, mesmo com −4h** — nada foi pago |
| Tutor informa que o **pet faleceu** *(pergunta 13 — 3.3)* | CLIENTE | CLIENTE | **sem retenção, mesmo com −4h**; Pix pago devolvido pelo pet shop em até 24 h |
| Admin decide contestação | ADMIN | PLATAFORMA | conforme a decisão |
 
**As métricas de confiabilidade são calculadas sobre `origem`, nunca sobre `ator`.**

> ✅ **Origem própria para a mudança de agenda do fornecedor** *(G61)*. Quando o dono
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
 
**`ATRASO_INFORMADO`** — tipo de evento, com `dados = {motivo, minutos}`.
Grava **o que o cliente foi avisado**: `motivo` é uma das quatro variantes de texto
(`ANTERIOR_DEMOROU | TRANSITO | A_CAMINHO | GENERICO` — nomes indicativos, a tarefa fecha) e
`minutos` é o deslize informado. Vai no **agendamento para onde a van
está indo** — o que está sendo atrasado —, não no que acabou de ser concluído. Não muda
`status`, `origem` nem `inicio` (§3.6.9): só `inicio_previsto`.

> **Onde mora a declaração "Trânsito pesado hoje"** é decisão da **tarefa** (plan mode, com o
> código aberto), não desta seção: é **um registro por van e por data**, que desliga à
> meia-noite, **sem coluna nova em `Agendamento`**.
>
> ✅ **Como foi construído (T-026, 11/12/2026):** tabela `TransitoPesado` (`van`, `data`,
> `ligado_por`, `UNIQUE (van, data)`) — ligar cria a linha, desligar apaga; amanhã não há
> linha. O toque *"Vai atrasar no trajeto?"* (+15/+30/+45) é a coluna
> `Agendamento.atraso_trajeto_minutos` (entrada do cálculo do previsto, nunca do combinado).
> O produtor do `inicio_previsto` é `agendamentos/services/deslize_da_fila.py`, no worker a
> cada minuto, só no Pet Móvel; o `ATRASO_INFORMADO` sai junto com cada faixa do aviso.
 
> **O dinheiro tem log próprio** — `MovimentoFinanceiro`, `docs/arch/financeiro.md` §14.2.
 
#### 3.7.6 Remarcação move, não recria
 
O mesmo `Agendamento` muda de `inicio`/`fim`/recurso, com evento `REAGENDADO`.
**O snapshot de preço não é recalculado.**
 
**No MVP, remarcação tardia não mexe em dinheiro nenhum** — o que a limita é o **teto de 2
por reserva** e o **horizonte de 30 dias**.
 
> ✅ **E ela reconfere a contiguidade da reserva** (G44, `multiplos-pets.md` §3.3):
> mover um pet é criar horário novo, e o horário novo não pode partir a reserva ao meio.
>
> ✅ **Construído (T-027, 11/12/2026):** `agendamentos/services/remarcacao.py`, `remarcar(reserva,
> movimentos, ator_user, ator_tipo, origem)`. Move **vários pets de uma vez** (mover só um para
> longe é recusado; os dois juntos passam). O horário novo passa pelo que a criação confere:
> antecedência (com taxi dog, somando o deslocamento — G105 (d)), *"uma ida só"*, região do
> endereço da reserva no móvel, pet livre (§10.9) e contiguidade contra os agendamentos
> **ativos** da reserva. Só `AGENDADO` se remarca (aguardando o Pix *"não há o que remarcar
> ainda"*, mock C4b). **Tardia** = origem `CLIENTE` com menos de `CANCELAMENTO_SEM_CUSTO_HORAS`
> até o combinado; conta **1 por remarcação** (não por pet) até
> `REMARCACOES_TARDIAS_POR_RESERVA` (2), e leva o horário até `REMARCACAO_HORIZONTE_DIAS` (30)
> depois da data **original** da reserva — **só na tardia** (decisão da Thábata, 11/12/2026). O contador lê o log: cada `REAGENDADO` grava
> `dados = {de, para, remarcacao, tardia, antecedencia_minutos, inicio_original}`. Pet já numa
> viagem do taxi dog não se remarca por aqui — decisão da Thábata, 11/12/2026 (G125 (b)).
 
> ✅ **Exceção: o fechamento do dia recria** *(T-035, 13/12/2026 — decisão da Thábata)*. O pet
> shop que fecha o dia **cancela** (`CANCELADO`, ator e origem `FORNECEDOR`, motivo C7,
> `dados.fechamento` = o uuid do fechamento) — não move. Quem já pagou escolhe outro horário
> **levando o Pix**: nasce uma **reserva nova** (`originada_de` = a fechada), com os pets
> `AGENDADO` desde o `CRIADO` (ator `CLIENTE`, origem `FORNECEDOR`, `dados.pix_herdado_de`), o
> snapshot e os `ItemAgendamento` copiados dos cancelados — o preço não é recalculado. Duas
> tabelas (`agendamentos/models/fechamento.py`):
>
> ```
> FechamentoAgenda   fornecedor, inicio, fim (UTC, um dia só), dia_todo,
>                    motivo (C7), motivo_texto, feito_por,
>                    remarcar_ate  ← congelado na criação: agora + FECHAR_DIA_REMARCAR_HORAS
>                    devolucao_horas ← congelado na criação: FECHAR_DIA_DEVOLUCAO_HORAS
>                    fechar_ao_sair  ← Pet Shop: os pedaços em que ficou cliente (fecham quando ele sai)
>   CHECK fim > inicio · OUTRO ⇒ texto · remarcar_ate > criado_em · devolucao_horas > 0
> ReservaFechada     fechamento, reserva (UNIQUE), pago, valor_centavos (o Pix que a tela mostrou),
>                    desfecho SEM_PIX | AGUARDANDO | REMARCOU | DEVOLUCAO_PEDIDA,
>                    reserva_nova (UNIQUE, nula), decidido_em, devolvido_em, devolvido_por
>   CHECK pago=False ⇔ SEM_PIX · pago=False ⇒ valor_centavos = 0
>         REMARCOU ⇔ reserva_nova · decidido_em ⇔ REMARCOU/DEVOLUCAO_PEDIDA
>         devolvido ⇒ pago e AGUARDANDO/DEVOLUCAO_PEDIDA (nunca REMARCOU)
> ```
>
> **"A devolver" é derivado na leitura** (§4.2 do `architecture.md`, sem worker): pago, não
> remarcou, sem `devolvido_em`, e (`DEVOLUCAO_PEDIDA` ou o relógio passou de `remarcar_ate`). O
> prazo da devolução é (`decidido_em` ou `remarcar_ate`) + `devolucao_horas` (congelado, §4.17). A
> reserva nova confere **Pix pago = Pix herdado** antes de gravar `REMARCOU` — se a conta não fecha,
> nada é gravado e a falha é barulhenta (§4.23).
>
> **A devolução com valor — `DevolucaoPix`** *(15/12/2026, T-073 · Dúvida 1 do PR #183, fechada
> pela Thábata; `docs/arch/telas.md` §17.11.19 item 23a, `architecture.md` G143)*. O
> *"Devolvi o Pix"* de **todo** Pix a devolver — cancelamento, fechar o dia, não comparecimento e
> contestação aceita — grava **o valor que o dono digitou**, e é ele que o movimentado desconta.
> A linha *"a devolver"* continua derivada na leitura (do log, das contestações e da
> `ReservaFechada`); a tabela guarda só o toque do dono, append-only
> (`agendamentos/models/devolucao.py`):
>
> ```
> Reserva.pix_confirmado_centavos  ← congelado no "Recebi o Pix" (valor_do_pix); nulo sem Pix
>                                     e na reserva nova que levou o Pix de outra
> DevolucaoPix   reserva (a da linha), pix_de (a reserva do "Recebi o Pix" — a raiz da cadeia
>                reserva_nova), motivo CANCELAMENTO | FECHAMENTO | NAO_COMPARECIMENTO |
>                CONTESTACAO_ACEITA, evento (UNIQUE, nulo) | reserva_fechada (UNIQUE, nula) |
>                contestacao (UNIQUE, nula), valor_centavos (digitado), valor_calculado_centavos
>                (foto da escada), devolvido_por, criado_em
>   CHECK valor_centavos > 0 · cada motivo aponta para o seu fato, e só para ele
>   TRIGGER soma(valor_centavos) por pix_de ≤ pix_de.pix_confirmado_centavos (trava a reserva)
> ```
>
> A linha do cancelamento é **um toque** (`dados.toque` nos eventos que cancelaram juntos); a do
> não comparecimento é a declaração; a da contestação, a contestação aceita. O *"Devolvi o Pix"*
> do fechamento também preenche `ReservaFechada.devolvido_em`, que o tutor lê.

#### 3.7.7 Log para auditoria, coluna para cálculo
 
O que vai ser **computado em massa** vira **coluna**; o log guarda o **quem-fez-o-quê**.
 
### 3.8 Endereço e região ✅
 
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

> ✅ **O bairro, nas cidades com CEP por
> logradouro.** O bloqueio acima vale para cidade **sem** CEP por logradouro, onde o ViaCEP
> devolve `bairro: ""`. **SBC, Santo André e São Caetano têm CEP por logradouro**, e lá o
> ViaCEP devolve o bairro dos Correios. O que não existe nelas é **faixa de CEP por bairro**:
> os bairros se intercalam (em São Caetano, o Centro vai de 09510 a 09552 e a Cerâmica de
> 09530 a 09581). Por isso a resolução tem dois níveis:
>
> - **a cidade continua pela `RegiaoFaixaCep`**, onde as faixas são limpas;
> - **o bairro vem do texto do ViaCEP**, consultado **pelo servidor** e normalizado (sem
>   acento, sem caixa, sem pontuação). Ele é comparado com os `BAIRRO` ativos filhos dessa
>   cidade e com os apelidos deles (`regioes/bairros.py`, `resolver_regiao_do_endereco`);
> - o nome **desconhecido** é contado em `BairroNaoReconhecido`, **sem o CEP**, para a
>   curadoria (§3.8.2), e o tutor escolhe o bairro na lista (nota abaixo);
> - ViaCEP fora do ar gera `logger.error` sem o CEP (§4.23), e o tutor escolhe o bairro na
>   lista e digita a rua (nota abaixo). CEP fora das faixas não sai para o ViaCEP.
>
> O texto digitado pelo tutor (`bairro_texto`) **não decide a região**. Se decidisse, editar o
> texto bastaria para cair num bairro coberto pelo taxi dog.

> ✅ **Sem bairro reconhecido, o tutor escolhe na lista.** A
> escolha do tutor decide a região **quando o ViaCEP não dá um bairro curado**, em três
> casos: devolve um bairro **que não está na lista curada**, devolve **bairro vazio**, ou está
> **fora do ar**.
>
> - O formulário de endereço (carrinho e Minha conta) mostra *"Não encontramos seu bairro. Escolha
>   na lista:"* com os **bairros ativos da cidade daquele CEP** — a cidade continua pela
>   `RegiaoFaixaCep`, **nunca bairro de outra cidade**. É escolha numa lista fechada: **o tutor
>   nunca digita bairro em texto livre**, e o `bairro_texto` continua sem decidir nada.
> - **ViaCEP fora do ar:** além da lista de bairros, o formulário **pede a rua à mão** (o
>   logradouro não veio do ViaCEP).
> - **Bairro reconhecido continua automático**, sem escolha.
> - **A lista pode ter mais de 100 bairros** (Santo André tem 115): tem **busca dentro da lista**,
>   por qualquer parte do nome, sem diferença de acento e de maiúscula (a normalização de
>   `regioes/bairros.py`). O que o tutor digita só filtra; o valor gravado é sempre um bairro da
>   lista, e nada vem marcado.
> - **Fica gravado que o bairro foi escolhido pelo tutor** — campo novo no `Endereco` e no snapshot
>   da `Reserva` (§3.8.4), nos três casos.
> - **Só o nome que o ViaCEP devolveu e não casou é contado em `BairroNaoReconhecido`** (§3.8.2).
>   Bairro vazio e ViaCEP fora do ar não têm o que curar.
> - O bairro escolhido **vale como bairro do endereço** para a busca e para a área do taxi dog
>   (§3.6.10; T-011, T-012).
> - Na montagem das viagens do taxi dog, o dono vê o endereço completo com a marca *"bairro
>   informado pelo cliente"* (T-030).
> - **Saída: *"Meu bairro não está na lista"*,** no fim da lista e no estado sem resultado. O
>   endereço é salvo com a região = **a cidade do CEP**, sem bairro (a regra da T-009); **não grava
>   a marca** de bairro escolhido e **não cria linha** em `BairroNaoReconhecido`. Efeito: o Pet
>   Móvel que atende a cidade inteira atende; o Pet Móvel só com alguns bairros (3.8.3) e o taxi dog
>   dizem *"Fora da área."* — no taxi dog, com *"Eu levo até a loja"*. Nada de *"escolha o mais
>   próximo"* nem texto livre.
> - ⚠️ **Risco aceito:** o tutor pode escolher um bairro coberto sem morar nele. O motorista vai à
>   rua real, e o dono vê a marca antes. É o mesmo risco do G74 (CEP de rua vizinha), agora também
>   pela lista.
>
> Construção: **T-062** (formulário e campo) e **T-030** (a marca); telas em `docs/telas.md`,
> pendência 34. `docs/produto.md`, *"Como a região funciona"*.
 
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
 
> ✅ **`BAIRRO` é curado antes do piloto (G55)** — taxi dog no MVP (§3.5.4) e bairro no
> cartão da busca (§3.8.6).
>
> ✅ **Curado (`regioes` 0004)**: os bairros das três cidades, pelo
> nome. Não há faixa de CEP por bairro; o centroide entrou depois, na `regioes` 0007 (abaixo). Os nomes são os
> dos Correios, que o ViaCEP devolve: a união de duas listas públicas (cepsbrasil e ruacep),
> conferida no ViaCEP. "Área Rural de {cidade}" ficou fora. O bairro é resolvido pelo texto do
> ViaCEP (§3.8.1).
>
> ```
> BairroNaoReconhecido   cidade_id, nome, contagem   ← sem CEP, sem cliente
> ```
>
> É a fila de curadoria: nome que o ViaCEP devolveu e não casou com nenhum bairro nem
> apelido. A curadoria resolve criando o `BAIRRO` ou um `RegiaoApelido`, e depois apaga a linha
> da fila. Por enquanto, a leitura é no Django Admin. ⚠️ **Isso vale para os endereços gravados
> dali em diante.** Os que já estão na cidade continuam lá, porque a região é classificada no
> cadastro (§4.7). O endereço do fornecedor só é resolvido de novo quando o CEP muda.
>
> ✅ **Centroide do bairro (`regioes` 0007, T-039, 14/12/2026)** — o ponto de onde o km da busca
> parte (3.8.5, 3.8.6). **Fonte: OpenStreetMap** (Overpass, 14/12/2026): o IBGE não serviu — o
> geoftp não respondia, e a malha de bairros dele só tem os ~30 oficiais de São Bernardo.
>
> - **O ponto:** o nó `place=suburb|quarter|neighbourhood` do bairro, que é onde os mapeadores dizem
>   que o bairro "é"; sem nó, o centroide de área do polígono (5 bairros). *Descartado: o centroide
>   do polígono sempre* — em Paranapiacaba, Curucutu e Campo Grande ele cai 3–7 km longe de onde se
>   mora.
> - **A conferência:** casamento por `normalizar_nome` dentro de cada cidade (as três pelo
>   `IBGE:GEOCODIGO`). **173 de 188 com centroide:** 165 pelo nome exato, 2 por nome alternativo
>   seguro (Jardim Marta↔Martha, Jardim Maria Adelaide↔Vila Maria Adelaide) e 6 pares prováveis
>   (Osvaldo↔Oswaldo Cruz, Dos Casa↔Bairro dos Casa, Dos Finco↔Bairro dos Finco, Parque
>   Botujuru↔Botujuru, Vila das Valsas↔Residencial Vila das Valsas, Parque Terra Nova↔Parque Terra
>   Nova I). Cada linha da migration diz o elemento OSM e, nos pares, o nome de lá.
> - **15 ficam sem centroide** (Jardim Independência, duvidoso, e 14 sem par no OSM) — e todo
>   bairro que a curadoria criar nasce sem: **G145**. O tutor desses bairros vê a busca sem km e
>   *"Distância"* desativada com o motivo (3.8.6).
> - **A migration não pisa na curadoria:** a ida só grava onde a coordenada é nula, e nome que não
>   existe levanta erro; a volta só anula o que ainda é o valor dela.
> - **ODbL:** os pontos são *© colaboradores do OpenStreetMap*, e o aviso aparece na busca junto do
>   km (3.8.6). A revisão anual dos bairros (G20) passa a incluir o centroide.
>
> ✅ **Bairro em uso nunca é desativado** *(G79)*. "Em uso" = algum endereço de
> tutor, endereço de fornecedor, área de taxi dog (`AtendimentoRegiao` `TAXI_DOG`) ou área de Pet
> Móvel (`AtendimentoRegiao` `ATENDIMENTO_MOVEL`) aponta para ele; a desativação é **recusada com o motivo**. Nome errado, duplicado ou aposentado se corrige
> por **apelido** (`RegiaoApelido`), nunca desativando. **Descartado:** reclassificar
> automaticamente ao desativar — mexeria em endereço e reserva sem ninguém olhar (G78).
> **Construído na T-083:** a regra única é `regioes.services.bairro_em_uso`, que o Admin de
> `Regiao` usa e a tela de curadoria (G73) vai reusar; o que ficou em aberto está no G109.
 
#### 3.8.3 O que cada tipo de fornecedor declara
 
```
AtendimentoRegiao   fornecedor_id, regiao_id,
                    tipo   TAXI_DOG | ATENDIMENTO_MOVEL
```
 
| Fornecedor | Declara |
|---|---|
| **Fixo** | endereço completo + **bairros** onde faz taxi dog |
| **Móvel** | por cidade, **a cidade inteira** ou **só alguns bairros** |
 
**Taxi dog: só por bairro.** A área é uma linha `TAXI_DOG` por bairro (`regiao` `BAIRRO`); o
serviço e o Admin recusam a cidade, e linha antiga em nível de cidade não conta na busca. Assim,
quem escolheu *"Meu bairro não está na lista"* fica sempre fora da área (3.8.1).

**Pet Móvel: a cidade inteira ou só alguns bairros.** O dono declara, por cidade, *"a cidade
inteira"* (`ATENDIMENTO_MOVEL` com `regiao` `CIDADE`) ou *"só alguns bairros"* (uma linha
`ATENDIMENTO_MOVEL` por bairro, `regiao` `BAIRRO`); o mesmo fornecedor pode misturar.

- **A vaga continua por cidade.** `ParadaMovel` não muda: nada muda no padrão semanal, no gerador
  nem em Vagas.
- **Cobertura = `regiao_esta_em(região do endereço, área declarada)`**, a regra única da T-010
  (`regioes/services.py`). Só bairros **ativos** contam.
- **Busca com endereço:** cobre e aparece, ou não aparece. **Visitante só com a cidade:** o Pet
  Móvel que atende só alguns bairros aparece com *"Atende alguns bairros de {cidade}"*.
- **Reserva fora da área:** recusada com *"Fora da área. Esse lugar não atende {região}."* (o
  texto da T-037).
- **Endereço salvo só com a cidade** (*"Meu bairro não está na lista"*, 3.8.1): só o Pet Móvel que
  declarou a cidade inteira atende.
- **As telas** (pendência 35 do `docs/telas.md`). **"Onde atende"**, no cadastro do fornecedor e em
  *"O que atendo"*: cada cidade marcada pergunta *"Em {cidade}, a van atende"* — *"Cidade
  inteira"* · *"Só alguns bairros"* —, **sem nada pré-marcado**; *"Só alguns bairros"* abre os
  bairros ativos da cidade, com a busca dentro da lista da 3.8.1, e **sem** *"meu bairro não está
  na lista"* (a lista é curada, G55). Sem a escolha, o botão fica desativado com a linha do que
  falta, por cidade. Tirar bairro ou cidade vale para reservas novas (`docs/arch/telas.md`
  §17.11.19, item 28). **Resumo** em *"Dados do pet shop"* e na ficha do back-office: uma linha
  por cidade, *"Cidade inteira"* ou *"{N} bairros"*; no back-office, *"Ver os {N} bairros"* abre a
  lista (T-072, T-076).
- **G79:** bairro de área de Pet Móvel conta como "em uso" (3.8.2).

**⚠️ Cobertura ≠ agenda** (3.5.5.8).
 
#### 3.8.4 Endereço é entidade própria, e a reserva guarda snapshot
 
```
Endereco    cliente_id, cep, logradouro, numero, complemento,
            bairro_texto            ← texto, nunca FK
            regiao_id               ← cidade pelo CEP; bairro pelo ViaCEP (3.8.1)
            apelido, padrao
            latitude, longitude     ← NULOS no MVP
```

**Sem número, `S/N`.** `numero` nunca é vazio: `criar_endereco`
recusa vazio ou só espaços com `NumeroObrigatorio`, e a mensagem orienta *"use S/N"*. O Admin
(o form do `Endereco` e o inline na tela do cliente) recusa pelo campo obrigatório, com a mesma
mensagem. Ainda não há serviço de edição, e hoje a única porta de edição é o Admin. Quando o
serviço existir, ele chama `validar_numero`.

**Sem CHECK no `Endereco`:** é regra de entrada com mensagem, não invariante catastrófica
(`architecture.md` §4.19). O backstop no banco é o `reserva_endereco_inteiro_ou_nenhum`, que recusa `''` no
snapshot da reserva (§3.6.2, E3.x3).

**Endereço padrão** *(`docs/telas.md`, pergunta 11 e pendência 7 · T-062)*:
o primeiro endereço salvo vira o padrão; *"Usar como padrão"* troca; escolher outro no carrinho
**não** muda o padrão; apagar o padrão deixa o único que sobrar como padrão, ou **nenhum** se
sobrarem dois ou mais (regra completa em `docs/arch/telas.md` §17.11.8). **"No máximo um padrão por tutor" já é
invariante no banco:** a constraint parcial `endereco_padrao_unico_por_cliente`
(`contas/models.py`). O resto é regra de serviço da T-062.

**Bairro escolhido pelo tutor** *(§3.8.1 — T-062)*: `Endereco.bairro_escolhido_pelo_tutor`
marca que a `regiao_id` veio da escolha do tutor na lista, não do ViaCEP. **A `Reserva` copia a
marca junto do snapshot do endereço** (§3.6.2), em `Reserva.endereco_bairro_escolhido_pelo_tutor`,
para a montagem do taxi dog (T-030) continuar verdadeira se o tutor editar o endereço depois. Os
dois são `boolean NOT NULL DEFAULT false`. **Fora do CHECK `reserva_endereco_inteiro_ou_nenhum`**
*(T-062, 08/12/2026)*: a marca não é dado pessoal sozinha, e "sem endereço, sem marca" é `False` —
`criar_reserva` grava `False` quando não há endereço, e a anonimização a volta a `False` junto com
os seis (`docs/arch/seguranca-lgpd.md` §16.4). Marca solta sem endereço não leva ninguém a lugar
nenhum: não é invariante catastrófica (`architecture.md` §4.19).
 
#### 3.8.5 Coordenadas: exata do fornecedor, aproximada do cliente
 
**Do fornecedor:** ✅ *(13/12/2026, T-038)* **digitada pela dona na aprovação, no back-office, só
para Pet Shop** (`docs/arch/telas.md` §17.11.19 A9) — **sem geocodificador**, que é step 2
(`architecture.md` §6, 19/11; o texto anterior dizia *"Mapbox Permanent"*). Pet Móvel não tem
coordenada. `Fornecedor.endereco_latitude`/`endereco_longitude`: as duas ou nenhuma, latitude
de −90 a 90 e longitude de −180 a 180 (CHECK `fornecedor_coordenada_inteira_e_na_faixa`), só no
`FIXO` (CHECK `fornecedor_coordenada_so_no_pet_shop`). Quem grava é
`fornecedores.services.definir_coordenada` — aceita o texto que a dona digita, com vírgula ou
ponto, arredonda a 6 casas e lê o `tipo` da linha travada; a tela da aprovação é da **T-072**.
**Do cliente:** o **centroide da `Regiao`** — nunca a coordenada real (`docs/arch/seguranca-lgpd.md` §16.3).
 
> ⚠️ **Por que não Google.** Cláusula 6.3 dos Maps Service Terms proíbe cache de lat/lng
> por mais de 30 dias fora do escopo do próprio usuário.
>
> ✅ **A distância (T-039, 14/12/2026):** haversine, com o raio médio da Terra (6371,0088 km), em
> `regioes/distancia.py` — módulo puro, sem ORM. `centroide(regiao)` só devolve ponto de um
> `BAIRRO` com as duas coordenadas: a cidade nunca é ponto de partida, mesmo com coordenada. O
> centroide de cada bairro está no 3.8.2.
 
#### 3.8.6 Busca e ordenação
 
**⚠️ O fornecedor móvel não tem distância** — selo **"vai até você"**.
**⚠️ Avaliação exige amostra mínima de 10** (`cancelamentos.md` §8.1), **e nunca aparece
sem a quantidade ao lado**.

> ✅ **A ordenação do MVP é `Distância · Preço · Nota`**
> (`docs/telas.md`, pergunta 10 e pendência 10 · `busca.html` 1–3, 10, 11, 14–16,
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
>   fornecedor (3.8.5; nunca a coordenada real do tutor, `docs/arch/seguranca-lgpd.md` §16.3). O Pet Móvel continua *"vai até
>   você"*.
> - **Visitante só com a cidade:** sem km; *"Distância"* e *"Preço"* desativadas, com o motivo;
>   vale *"Nota"*.
> - **Sem "usar minha localização"** — step 2 (`architecture.md` §6, linha de 19/11).
> - **Ordenar por disponibilidade** é **step 2** (`docs/arch/roadmap.md` §8.16). *"Próxima vaga"*
>   continua no cartão.
>
> ✅ **Construído (T-039, 14/12/2026).** `agendamentos.services.busca.ordenar_resultados(resultados,
> ordem, com_taxi_dog=False)`, puro, sobre a lista que `buscar_fornecedores` devolve em `(nome, id)`
> — essa ordem fica como o desempate estável de todas as chaves. A view ordena **depois** do filtro
> de tipo.
>
> - **Chaves.** *Distância:* móveis com vaga, pela próxima vaga; móveis sem vaga; Pet Shops pelo
>   km bruto; Pet Shop sem coordenada no fim, sem km. *Preço:* o total, e no empate a chave de
>   distância. *Nota:* 10+ primeiro, média decrescente, mais avaliações primeiro; depois o resto,
>   na ordem de distância — sem bairro de partida, ela vira móveis pela vaga e Pet Shops por nome.
> - **Taxi dog no preço:** a taxa só soma com o filtro *"Oferece taxi dog"* **e** quando o taxi dog
>   busca no bairro do tutor; o incluso soma 0 (`fornecedores.services.valor_do_taxi_dog`). Sem o
>   filtro o tutor não pediu taxi dog, e somar a taxa de todos distorceria a ordem (decisão de
>   14/12/2026). A linha do cartão passa a mostrar a taxa: *"Taxi dog · busca no seu bairro ·
>   R$ 20,00"* ou *"· Incluso"*.
> - **Padrão:** Distância quando há de onde medir; Nota quando não há. Um `?ordem=` indisponível
>   ou inválido é ignorado e vale o padrão — como o `?tipo=`. O *"Ordenar por"* aparece sempre que
>   há resultado, também para o visitante.
> - **Distância desativada, três motivos:** visitante só com a cidade, *"Digite o CEP para ordenar
>   por distância."*; endereço salvo sem bairro, *"Sem o bairro do endereço, não dá para ordenar por
>   distância."*; bairro sem centroide (3.8.2, G145), *"Ainda não sabemos a distância a partir de
>   {bairro}."* **Preço desativado, quatro:** os três do `marca-identidade.md` §6 e o do visitante
>   (B2). A opção desativada segue o padrão do §7.5 da marca: tracejado, cadeado e o motivo embaixo.
> - **De onde o km parte:** o bairro do endereço do tutor na cidade buscada; sem endereço, o bairro
>   que o CEP da busca resolveu (T-084). *"Distância a partir de"* mostra esse ponto — com 2+
>   endereços do tutor na cidade, um select que troca o endereço; com um, o texto. Trocar de
>   cidade continua sendo pelos botões de cima.
> - **Km no cartão:** `distancia_do_bairro` (`nucleo/templatetags/apresentacao.py`) — abaixo de
>   1,0 (valor bruto) *"menos de 1 km do seu bairro"*; a partir dele, *"~N km do seu bairro"*, N
>   arredondado meio-para-cima. A ordem usa o km bruto.
> - **Nota no cartão, nos dois tipos:** *"★ 4,9 · 31 avaliações"* (`NotaDoPetShop.texto`) ou *"sem
>   avaliações ainda"*. `notas_dos_pet_shops` faz uma consulta para a lista inteira, e
>   `nota_do_pet_shop` passa por ela: a média tem uma porta só.
> - **Aviso da ODbL:** com algum km na lista, a última linha diz *"Distância aproximada, do centro
>   do bairro · bairros © colaboradores do OpenStreetMap"*, com link para a página de copyright do
>   OSM.

##### Filtros e cartão da busca ✅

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
- O cartão do Pet Shop mostra o **bairro** e a distância, *"~N km do seu bairro"* (nota acima);
  o do Pet Móvel, *"vai até você"*.
- ✅ **Construído:** o bairro do cartão é o
  **`Fornecedor.endereco_bairro_texto`** (o bairro do endereço da loja), não a `Regiao` `BAIRRO`
  curada; vazio, o cartão mostra só a cidade. A cidade é a região buscada. **Sem rua.**
  Os **"2 ou mais tipos"** são os da lista de *"Todos"* da busca atual — já filtrada pelo pet e
  pelos serviços —, e um `?tipo=` que não é um deles (inválido, ou de um filtro que não aparece)
  é ignorado: nunca uma lista vazia sem saída. O filtro é feito na view, sobre
  `ResultadoBusca.tipo`. ✅ **Taxi dog (T-012, G57):** `ResultadoBusca` ganhou `oferece_taxi_dog` e
  `taxi_dog_cobre_o_bairro` (`None` sem endereço), e `buscar_fornecedores` recebe `regiao_do_endereco`;
  o filtro *"Oferece taxi dog"* é feito na view sobre `oferece_taxi_dog`.
- **O seletor de serviços aparece depois do pet, sem nenhum marcado.** O preço só aparece com
  pet **e** serviços escolhidos (§3.8.7).
- **"Próxima vaga" fica sem faixa** — *"terça, 13/10, 14h"*, na convenção de data do `docs/arch/telas.md` §17.7. É
  **disponibilidade**, não o horário prometido; a faixa de ~10 min (`architecture.md` §4.18) é do horário que o
  tutor escolhe.
- **Sem resultado, a tela não afirma o motivo** — nada de *"nenhum pet shop atende esse porte e
  pelagem"*: a busca não sabe qual condição eliminou cada fornecedor.
 
#### 3.8.7 Preço na listagem: filtro opcional de pet
 
**Sem pet, sem preço.** Nada de *"a partir de R$ 45"* — `architecture.md` §4.18.

**O preço só aparece com pet _e_ serviços, e sai da composição** — `compor_atendimento`
(§3.4.9), o mesmo número do checkout (`architecture.md` §4.18). Pet sem serviços filtra aptidão e não mostra
preço. Fornecedor que recusa a composição do carrinho sai da lista.

##### Busca sem cadastro ✅

**O visitante busca pet shops sem conta.** Pet e conta só são exigidos **no agendamento** —
o carrinho e tudo o que vem depois seguem exigindo tutor logado. **Sem pet, a lista sai sem
preço** (`architecture.md` §4.18): o filtro de pet é só de quem está logado.

**A região vem de dois lugares:**

- **(a) botões** com as cidades **curadas e ativas** (`Regiao` tipo `CIDADE`) — `BAIRRO` não
  entra: os botões são por cidade (§3.8.2). **Cada botão é um POST com o `uuid` da região**
  (`architecture.md` §4.2), não um link com a PK;
- **(b) CEP digitado**, mapeado pela `RegiaoFaixaCep` (§3.8.1) e **consultado no ViaCEP pelo
  servidor**. **A nossa faixa decide primeiro** — é ela que diz se **atendemos** — e **só o CEP
  que ela cobre vai ao ViaCEP**, para confirmar que **existe**. CEP que não atendemos nem sai
  para o terceiro: menos dado de visitante fora do servidor (`docs/arch/seguranca-lgpd.md` §16) e menos chamada externa por
  POST anônimo (G52). Faixa de bairro sobe para a cidade pai, e **uma só regra** faz isso para
  endereço, sessão e CEP (`regioes.services.cidade_da_busca`). Com o ViaCEP fora do ar a faixa
  decide sozinha — terceiro lento não derruba a busca — **mas a queda é `logger.error`**, evento
  no Sentry, não degradação em silêncio (`architecture.md` §4.23). O cliente não segue redirecionamento.

> ⚠️ **Escolher a região é POST, nunca GET** — `/busca/regiao/` é a única porta que a grava. Um
> GET que escrevesse sessão (e, numa cidade sem pet shop, uma `BuscaSemResultado`) seria
> seguido por robô e embutível numa página de terceiros, e inflaria a demanda de uma cidade
> escolhida a dedo. `GET /busca/` só **lê**.

**A escolha vive na sessão** — só o id da `Regiao` — e pode ser trocada a qualquer momento.
Quem já tem cadastro e ainda não escolheu parte da região do endereço padrão.

**CEP fora das cidades atendidas** → *"Ainda não atendemos aqui."* A plataforma não sabe, então
não promete (§3.8.2). Cidade curada e ativa **sem pet shop** → lista vazia + linha em
`BuscaSemResultado` (`docs/arch/roadmap.md` §8.20), **só com a região — nunca o CEP** (§3.8.8).

> ⚠️ **CEP sem região curada não vira `BuscaSemResultado`.** A linha exige `regiao` (FK `NOT
> NULL`) e, sem região, não há o que gravar. Registrar a demanda de **onde ainda não
> atendemos** exigiria coluna nova (região anulável, ou texto da cidade) e passa pela lista de
> parada (`orquestracao` §10.4) — **decisão aberta**, `docs/status.md`.

> ⚠️ **O CEP é o dado mais sensível que o visitante digita** (`docs/arch/seguranca-lgpd.md` §16.3) e **nunca é persistido nem
> logado**: vai no **corpo de um POST** (`/busca/regiao/`), **nunca na URL** — o log de acesso
> do Render grava a URL. Não entra na sessão, em mensagem, em exceção (o cliente do ViaCEP
> levanta erro de texto fixo, `from None`) nem em `BuscaSemResultado`. Um `?cep=` na URL de
> busca é **ignorado**: nunca é consultado nem ecoado. **Residual, ainda não verificado:** num
> erro **no mesmo request**, o Sentry pode levar o CEP por três caminhos — corpo do POST,
> breadcrumb da chamada ao ViaCEP (o CEP é o path da URL) e variáveis locais — e a correção
> mexe em `config/settings.py`: **G51**. Abuso do endpoint anônimo: **G52**.

**Geolocalização do navegador: step 2** (§3.8.6). A distância parte do centroide do bairro (3.8.2,
3.8.5; T-039); geocodificar o endereço é step 2 (G21).

#### 3.8.8 Decisões de construção da E3.3a e da E3.3b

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
- **Região que não é `CIDADE` é recusada** com `ValueError`: no MVP a busca é por cidade (§3.5.5.7). Sem
  isso, um bairro devolveria lista vazia em silêncio (`architecture.md` §4.23).
- **Aptidão por `Exists` correlacionado por fornecedor**, sobre a matriz (célula
  `COBRADO`/`INCLUSO` de item ativo, §3.4.7) e sobre a `PoliticaCondicao` (`atende=True`,
  R3). Não há segunda fonte da verdade. A correlação é também o isolamento do `docs/arch/seguranca-lgpd.md` §16.1.
- **`IDOSO` é derivado em `hoje_parede()`**, passado explicitamente, e a mesma data vai
  para a composição. A reserva reconfere na data real do atendimento (R4).
- **Uma composição por candidato**, sem otimizar. No volume do piloto (poucos fornecedores
  por cidade) isso custa algumas queries por linha. O que dispara a revisão é o volume.
- **Ordem `(nome, id)`**: determinística. Desde a T-039 é o desempate estável; a ordem da tela
  é `ordenar_resultados` (§3.8.6).

**E3.3b.** O `ResultadoBusca` ganhou `proxima_vaga`, e a busca passou a registrar quando
volta vazia.

- **Busca sem resultado vira linha em `BuscaSemResultado`** (`architecture.md` §4.13, `docs/arch/roadmap.md` §8.20): `regiao`,
  `criado_em` (herdado do `ModeloImutavel`), `especie`/`porte`/`pelagem` (nulos sem pet;
  um CHECK garante que os três vêm juntos ou nenhum) e `servicos` (ids ordenados, lista
  vazia sem carrinho). Toda lista vazia grava, inclusive a de região inativa. Região que
  não é `CIDADE` recusa antes e não grava. Admin só de leitura.
- ⚠️ **Conta buscas, não pessoas.** Minimização (`docs/arch/seguranca-lgpd.md` §16): nada identifica quem buscou, nem
  cliente, nem pet, nem CEP. A mesma pessoa buscando cinco vezes gera cinco linhas, e esse
  é o preço aceito de não guardar quem.
- **`proxima_vaga` só no móvel** (o fixo fica com `None`): é o início da primeira
  `ParadaMovel` ativa **na região do cliente** com vaga e van livres — **a `ProximaVaga`**
  (abaixo). A regra é a de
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
- **Regra B antecipada** (`docs/arch/concorrencia-agenda.md` §10.9): no móvel com pet e serviços, se a duração composta passa
  de `duracao_vaga_minutos`, o fornecedor sai da lista. O predicado é `cabe_na_vaga`, o
  mesmo de `criar_reserva`. A regra B não se aplica ao fixo, que não tem vaga.
- **Móvel sem `duracao_vaga_minutos`** (erro de cadastro, que o `clean()` já impede) **sai
  da lista com `logger.error`**, com o id do fornecedor. A `LoggingIntegration` padrão do
  Sentry transforma isso em evento. O erro de cadastro de um fornecedor não derruba a busca
  da cidade inteira: fica barulhento para quem conserta, não para o cliente (`architecture.md` §4.23). A
  busca captura só `DuracaoDaVagaAusente`, e a duração é conferida antes da regra B e da
  próxima vaga, que dependem dela. **`criar_reserva` continua levantando**: no checkout
  não há lista a proteger.
- **Ficou fora:** relatório e tela das buscas sem resultado (`docs/arch/roadmap.md` §8.20, step 2), próxima vaga
  do fixo, distância, avaliação, ordenação (T-038, T-039) e views.

**E3.x1.** Atrito do aceite da E3: a busca devolvia o **instante** da próxima
vaga, e `criar_reserva` pede a **`ParadaMovel`**. A E4 teria de reler `vagas_livres_movel` e
casar pelo início.

- **`proxima_vaga` é a `ProximaVaga`**, uma projeção da `VagaLivre` com só
  `parada`, `inicio` e `disponiveis`. A E4 reserva com o que a busca devolveu:
  `ItemMovel(parada=proxima_vaga.parada, …)`. A leitura continua sem lock, e `criar_reserva`
  trava a parada pelo pk e reconta.
- ⚠️ **A busca não expõe a van.** A projeção deixa `vans_livres` de fora: o cliente nunca vê a
  van (§3.5.5.4). A `VagaLivre` inteira continua em `vagas_livres_movel`, para quem precisa
  das vans (`criar_reserva`, o painel).
- **`disponiveis` é o menor entre vagas restantes e vans livres** (`VagaLivre.disponiveis`): uma
  van presa num atendimento mais longo, de outra parada, tira um lugar mesmo com vaga sobrando.
- **É a primeira vaga com pelo menos um lugar**, não a primeira com N. Com N pets e
  `disponiveis < N`, a tela do `docs/arch/concorrencia-agenda.md` §10.5 (`[14h só o Thor]` `[15h os dois]`) relê
  `vagas_livres_movel`. É atrito aceito, sem G novo.
- **O fixo continua sem horário na busca** — é o G45.
 
### 3.9 Empresa, unidades, vans e custos do fornecedor ✅
 
#### 3.9.1 Três níveis, e o CNPJ mora no de cima
 
```
Empresa        razao_social, cnpj, dados de recebimento (subconta no gateway)
   └── Fornecedor      a UNIDADE — tipo FIXO | MOVEL
       └── Van         só quando tipo = MOVEL (3.9.2)
```
 
**Por que a `Empresa` existe desde o MVP:** o CNPJ e a subconta são da **pessoa jurídica**.
Acrescentar um nível **acima** depois é a migração destrutiva clássica (`architecture.md` §1.1), com dinheiro
circulando. **Custo hoje: uma tabela, quatro campos.**
 
| Caso | Como fica |
|---|---|
| **Dois CNPJs** | **duas `Empresa`** — contas, repasses e extratos separados |
| **Um CNPJ, várias unidades** | **uma `Empresa`, N `Fornecedor`** — um repasse, divisão interna |
 
> ⚠️ **A subconta segue o CNPJ** — pergunta 11 de `docs/arch/roadmap.md` §9.3 (G26).

> ✅ **A chave Pix mora aqui.** No MVP o tutor paga por Pix **direto
> ao fornecedor** (3.6.5), e a chave precisa de lugar no modelo: os **dados de recebimento da
> `Empresa`**, ao lado de onde a subconta vai morar no step 2. Construção: **T-013**.

> ✅ ***O telefone de contato mora no `Fornecedor`*** (a unidade), não na `Empresa`.
> A `Empresa` é a parte jurídica e financeira (CNPJ, chave Pix); **quem atende é a unidade**, e a
> loja e a van de uma mesma empresa podem ter números diferentes. O campo é **visível ao tutor** —
> a primeira tela que o mostra é a *"Reserva criada"*, no botão de contato do estado cancelado
> por falta de pagamento (3.7.3). Hoje o modelo não tem esse campo. **Coluna nova: não para a
> fila** (lista de parada, item 1). Construção: **T-013**, com o seed preenchendo todo fornecedor.
 
> ✅ ***Autocadastro do fornecedor*** (`docs/arch/telas.md` §17.11.19; **T-069,
> T-071**). O fornecedor se cadastra sozinho: **CNPJ obrigatório** (dígitos verificadores, sem
> API) e **razão social obrigatória**, separada do nome exibido; **status** `RASCUNHO →
> EM_ANALISE → APROVADO | RECUSADO`, com `APROVADO ↔ PAUSADO`; **CNPJ já cadastrado é recusado**,
> no cadastro e na troca — **`Empresa.cnpj` continua único**, porque a multi-unidade é N
> `Fornecedor` na mesma `Empresa`; **chave Pix** de tipo CNPJ, e-mail, celular ou aleatória (**formato de CPF
> recusado**); **CNPJ, chave Pix e endereço da loja mudam por mudança pendente** — até a dona
> aprovar, vale o aprovado; **a primeira chave da `Empresa` que já existe sem chave também**
> *(13/12/2026, Thábata; §17.11.19 item 15a)*; e um **histórico de ações administrativas só de inserção**. A regra
> vive no §17.11.19; o desenho das tabelas é do plan mode da T-069.

> ✅ ***Onde mora cada coisa, e o fim do `Fornecedor.ativo`***
> (`docs/arch/telas.md` §17.11.19 item 5a; **T-069**).
>
> | Campo | Mora em |
> |---|---|
> | **Status de aprovação** (`RASCUNHO`, `EM_ANALISE`, `APROVADO`, `RECUSADO`, `PAUSADO`) | **`Fornecedor`** |
> | **CNPJ** e **razão social** | **`Empresa`** |
> | **Chave Pix** | **`Empresa`** — o titular da chave é o CNPJ |
> | **Endereço da loja** e **coordenada** | **`Fornecedor`** |
> | **Mudança pendente** | **junto do campo que ela muda**: CNPJ novo e chave nova na `Empresa`; endereço novo no `Fornecedor` |
>
> **O status substitui `Fornecedor.ativo`; os dois não convivem.** Migration de dados:
> `ativo=True` → `APROVADO`, `ativo=False` → `PAUSADO`, e a coluna `ativo` sai (em dois deploys: T-069 e T-085). **Todo código que
> lê `ativo` passa a ler o status** — busca, horários, reserva, views do carrinho, Admin e seed.
> Dois campos para o mesmo fato divergiriam: um fornecedor `PAUSADO` com `ativo=True` apareceria
> numa consulta e sumiria na outra. *(`Profissional.ativo` é outro campo e não muda.)*

> ✅ ***O desenho das tabelas (T-069, 09/12/2026)***.
>
> - **`Fornecedor.status`** nasce **`RASCUNHO`** (quem cria por qualquer porta só aparece depois
>   da aprovação). A única porta de escrita é `fornecedores.services.mudar_status`, com a tabela
>   `TRANSICOES_DE_STATUS` e FOR UPDATE; ação administrativa exige ator e grava o histórico na
>   mesma transação. A busca, o carrinho, os horários e `criar_reserva` leem só `APROVADO`.
>   **A busca também exige catálogo** (ao menos uma célula vendável,
>   `catalogo.services.celulas_vendaveis`), **com ou sem vaga aberta** — o móvel sem vaga não some
>   (§3.5.5.8). *(09/12/2026, Thábata; filtro por data é step 2.)*
> - **`ativo` sai em dois deploys (expand/contract, 09/12/2026, Thábata).** Na T-069 o modelo
>   esquece o campo (migration 0007, `SeparateDatabaseAndState`), mas a coluna fica no banco com
>   `DEFAULT false`, sem leitor — o código antigo ainda no ar durante o `migrate` a consulta. O
>   `status` ganha `DEFAULT 'RASCUNHO'` no banco (`db_default`), pelo motivo inverso. O `DROP
>   COLUMN` é a **T-085**, num deploy seguinte.
> - **Mudança pendente = coluna `_novo`/`_nova` ao lado do campo, NULO = nada pendente**:
>   `Empresa.cnpj_novo` (único, como o `cnpj`) e `Empresa.chave_pix_nova`; no `Fornecedor`,
>   `endereco_novo_{cep, logradouro, numero, complemento, bairro_texto}`, inteiro ou nulo (CHECK).
>   Pendente igual ao aprovado é recusado no banco. O motivo da recusa mora no histórico.
>   `Empresa.chave_pix` nasce aqui, nula — o tipo e o formato são da T-071, o checkout da T-013.
> - **`AcaoAdministrativa`** (`ModeloImutavel`): ator, ação, alvo (`fornecedor` **ou** `cliente`,
>   CHECK), `mudanca` (só em aprovar/recusar mudança), motivo (obrigatório em recusar e
>   bloquear). **Só inserção por trigger no banco**, como o `AgendamentoEvento`; toda FK `PROTECT`.
>   **Bloquear e desbloquear são step 2** *(09/12/2026, Thábata)*: a coluna `cliente` e as duas
>   ações são só espaço — nada as grava no MVP; a regra do motivo e a LGPD dele são do step 2.
> - **CNPJ**: só os 14 dígitos; dígito verificador no validator do campo e em
>   `services.conferir_cnpj`, que também recusa o CNPJ que outra empresa tem **ou espera aprovar**.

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
 
> ⚠️ **Desativar uma van passa pelo lock do teto** (3.5.5.6, `docs/arch/concorrencia-agenda.md` §10.8 D3).
 
#### 3.9.3 O eixo do relatório: `Agendamento.van_id`
 
```
receita por van   =   GROUP BY agendamento.van_id
```
 
> ⚠️ **O dado precisa nascer com o agendamento**, antes de qualquer relatório — `architecture.md` §4.13.
>
> ⚠️ **E a atribuição precisa refletir a realidade** — se o sistema atribuiu a van 1 e foi a
> van 2, o custo por van mente. Por isso o remanejo no painel do dia tem que ser **fácil e
> visível**. **G28.**
 
#### 3.9.4 Custos do fornecedor

> ✅ **O desenho dos custos** (pendência 27; `docs/arch/telas.md` §17.11.15; **T-036**). A
> tabela ainda não existe no código — a T-036 cria.
>
> 1. **O dono lança os próprios custos, numa tela própria, no MVP**, nos três tamanhos (3.9.6).
>    **Só o dono vê** (`docs/arch/seguranca-lgpd.md` §16.2).
> 2. **Categoria é um campo opcional.** Semente do **G25**: Pessoal · Combustível · Veículo ·
>    Aluguel · Produtos · Taxas e impostos · Outro. **Sem escolha, grava `OUTRO`.** A lista é
>    **observada no autocadastro do teste** — o que o dono do Studio escolhe e o que cai em
>    `OUTRO` *(`docs/status.md` §11.1)*.
> 3. **Pet Móvel:** *"De qual van?"* Van 1 · Van 2 · … · Da empresa.
>    - Com **"Da empresa"**: **Não dividir** (entra só no resultado da empresa, fora da margem das
>      vans) ou **Dividir entre**. *"Entre quais vans?"* **Todas as vans ativas** (resolvidas em
>      cada mês — a van nova entra sozinha) ou **Só as que eu marcar** (2 ou mais). *"Como?"*
>      **Igual**, **Pelo faturamento** ou **Valor por van** (só com as marcadas: o dono digita a
>      parte de cada van, e **a soma tem que bater com o valor**). As quatro formas do sistema de
>      gestão de pet móvel de referência: todas as ativas, uma van (*"De qual van?"*), algumas
>      vans, valor por van *(decisão da Thábata, 12/12; T-036)*.
>    - **Com uma van só, o custo é lançado direto nela.**
>    - **Nenhuma opção vem pré-marcada.**
> 4. **Pet Shop:** uma loja só. Para quem oferece taxi dog: *"De onde? Da loja · Do taxi dog"*.
> 5. **Modelo: o custo guarda quais unidades dividem** (relação custo ↔ vans), não só `van_id` e
>    `rateio`. *"Todas as vans ativas"* é `todas_as_vans` no custo, **sem** linha na relação. O
>    valor por van mora em `ParteDoTrecho` (trecho × van): a parte muda junto com o valor, e
>    editar o mensal a partir de um mês pede as partes daquele mês. **A regra é genérica — "dividir entre as unidades escolhidas"** —, para a
>    multi-unidade do step 2 (`docs/arch/roadmap.md` §8.19) só acrescentar as lojas à lista.
> 6. **Custo mensal = trechos de valor, cada um com o mês de início, mais o mês de
>    encerramento.**
>    - Editar o valor num mês vale daquele mês **até a próxima mudança que já existir**.
>    - **Editar um mês passado nunca apaga uma mudança posterior.**
>    - **Parar de repetir encerra o custo e remove as mudanças marcadas depois do mês de
>      encerramento**; as anteriores ficam no histórico.
>    - Um custo novo pode começar num mês passado, **mas nunca antes do mês em que o pet shop
>      entrou na plataforma**.
> 7. **Regra do passado:** o passado só muda **por ação explícita naquele mês** (lançar ou editar
>    um custo daquele mês, ou iniciar ou editar um recorrente a partir de um mês passado), **sempre
>    com confirmação listando os meses afetados**. Avulso: edita e apaga livremente. **Não existe
>    "mês fechado" no MVP.**
> 8. **Sem divisão no tempo:** o custo vale no mês em que é lançado.
> 9. **Resultado:** linha própria **"Custos sem divisão"** (3.9.5).

**A diferença de custo entre vans é a razão de a área existir.**
 
**⚠️ Custo recorrente não é refinamento** — sem ele o relatório vira ficção.
 
**Categorias:** semente + `OUTRO`. ⬜ **G25** — observado no teste.
 
#### 3.9.5 ⚠️ Rateio — quatro estados, e a armadilha
 
```
rateio    NENHUM             fica no nível dele, aparece como "custo geral"
          IGUAL              divide igual entre as vans (todas as ativas no mês, ou as marcadas)
          POR_FATURAMENTO    proporcional à receita do mês entre essas vans
          VALOR_POR_VAN      a parte que o dono digitou para cada van marcada (soma = o valor)
```

> ✅ **12/12 (T-036, decisão da Thábata):**
> - **Pelo faturamento num mês em que nenhuma das vans faturou** usa o faturamento do **mês
>   anterior** (como o imposto do sistema de referência); sem ele também, divide igual.
> - **Centavos do arredondamento** vão, um a um, para as maiores sobras — o total sempre fecha.
> - **"Ativa no mês"** = cadastrada até o fim do mês e ativa hoje, ou que faturou no mês.
>   `Van` não guarda quando foi desativada — ver a pendência de 12/12 em `architecture.md` §7.
 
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
 
**A margem decide; o resultado rateado fecha o total.** `architecture.md` §4.20.

> ✅ ***O contador fica em "Não dividir"*** (3.9.4, item 3). O **seguro da frota (R$ 1.500)** é
> dividido **igual** entre as três vans e o **contador (R$ 900)** fica **sem divisão**, numa linha
> própria do resultado da empresa:
>
> ```
> POR VAN                      Van 1        Van 2        Van 3
> receita                    R$ 8.400     R$ 6.100     R$ 9.200
> − custos diretos           R$ 3.900     R$ 5.800     R$ 4.100
> ──────────────────────────────────────────────────────────────
>   margem da van            R$ 4.500     R$   300     R$ 5.100   ← decide
> − divididos entre as vans  R$   500     R$   500     R$   500   (seguro da frota)
> ──────────────────────────────────────────────────────────────
>   resultado com rateio     R$ 4.000     −R$  200     R$ 4.600   soma: R$ 8.400
>
> − custos sem divisão                                R$   900   (contador)
> LUCRO DO MÊS                                        R$ 7.500   ← não mudou
> ```
>
> **A conta fecha:** 4.000 − 200 + 4.600 = 8.400; 8.400 − 900 = **7.500**, o mesmo lucro do
> exemplo acima. A margem da van não muda (ela é antes de qualquer divisão); mudam a linha
> dividida, o resultado com rateio de cada van e a linha de custos sem divisão. **O teste da T-036:** soma dos resultados com
> rateio das vans − custos sem divisão = resultado da empresa.
 
#### 3.9.6 Recorte
 
| | MVP | Step 2 |
|---|---|---|
| `Empresa`, `Van`, `CustoFornecedor` no modelo | ✅ | |
| **Tela de resultado** — margem por van e lucro, com **"Custos sem divisão"** | ✅ | |
| Custo recorrente (trechos de valor) e rateio entre as vans escolhidas *(3.9.4)* | ✅ | |
| Tela própria de lançamento, nos três tamanhos | ✅ | |
| Seletor de unidade e consolidado (telas de multi-unidade, `docs/produto.md`) | | ✅ |
| Comparativo entre meses · ponto de equilíbrio | | ✅ **candidato a pago** |
| **Resultado por funcionário** (Pet Shop) — no piloto o Pet Shop vê a **loja inteira**; taxi dog em linha própria se houver custo lançado, sem corte próprio (`docs/arch/telas.md` §17.11.15) | | ✅ |
 
> ⚠️ **A tela de resultado tem que ser dele** — olhar o número no lugar dele não testa nada. O
> lançamento também é dele (3.9.4).

#### 3.9.7 Custos da plataforma (pendência 28)

O back-office (`docs/arch/telas.md` §17.11.19 E) tem a área de **custos da Pet Hub** — o que está
em `custos.md`, agora lançado e somado. → **T-074**.

1. **Numa tabela separada da dos pet shops** (`CustoFornecedor`, 3.9.4), **para o isolamento ser
   garantido pelo modelo**: nenhum manager de fornecedor (`docs/arch/seguranca-lgpd.md` §16.1)
   alcança essa tabela.
2. **Em reais, com o valor da fatura** (custos em dólar inclusive). **Mensal ou avulso, com a
   mesma regra de trechos de valor** do 3.9.4 (itens 6 e 7). Categorias: **infraestrutura,
   serviços, jurídico, marca**.

   > ✅ ***A regra no tempo, escrita*** *(13/12/2026, Thábata — tirou o "Dinheiro sem regra
   > escrita" da T-074)*. A mesma da T-036, **sem divisão por van** (não há van, loja nem
   > rateio: o custo é da Pet Hub inteira):
   > - **Mensal = trechos de valor**, cada um com o mês de início, mais o mês de encerramento.
   >   Ex.: Render R$ 40 de janeiro a março; *"R$ 90 a partir de abril"* cria um trecho novo, e
   >   **janeiro a março continuam R$ 40**. Editar num mês vale até a próxima mudança que já
   >   existir; editar um mês passado nunca apaga uma mudança posterior.
   > - **Encerrar não apaga:** *"parou em junho"* grava o mês de encerramento; o histórico fica, e
   >   só as mudanças marcadas depois do encerramento saem (3.9.4 item 6).
   > - **Avulso** (ex.: advogado R$ 800) vale no mês em que é lançado; edita e apaga livremente.
   > - **O passado só muda por ação explícita**, com confirmação listando os meses afetados
   >   (3.9.4 item 7). Não existe "mês fechado".
   > - **O que não se transpõe do 3.9.4:** o limite *"nunca antes do mês em que o pet shop entrou
   >   na plataforma"* não tem par aqui — a Pet Hub não "entra" em lugar nenhum. O desenho
   >   decidido é **sem limite inferior** (o domínio e o advogado de antes do lançamento são
   >   custo dela), e o **acumulado** começa no mês do primeiro custo lançado *(13/12/2026,
   >   Thábata)*.
   > - **Tabela própria**, copiando o desenho de `TrechoCusto`/`valor_no_mes` da T-036 (item 1),
   >   sem `CustoVan` nem `ParteDoTrecho`.
3. **Total do mês e acumulado desde o início.** Espaço reservado para a **receita (comissão)** no
   step 2 (G64).
4. **Exige a permissão "ver custos da plataforma"**, só da dona
   (`docs/arch/telas.md` §17.11.19 item 25).
