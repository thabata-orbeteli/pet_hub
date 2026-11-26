# Pet Hub — Catálogo padrão: serviços, portes, pelagens e condições
 
> Definição das **categorias padronizadas pela plataforma**. É o vocabulário fixo que
> todo fornecedor usa — não é texto livre. Vira dado semente (seed) do banco.
> Alimenta a sub-decisão **3.4** de `docs/arch/modelagem-dados.md`, **fechada em 25/08/2026**.
>
> **Data:** 24/08/2026 · atualizado em 25/08/2026 (§1.6, §1.11, §1.12, §4.2, §4.5–§4.7,
> §5, §6.2, §6.5) · **atualizado em 14/09/2026** — correção de pelo duplo: §1.1, §1.3,
> §1.4, §1.7, §1.8, §1.12, §3.2, §3.5, **§5.7 (novo)**, K2 e K11
> **Fontes:** referências de mercado 2026 + prática de campo + validação veterinária (Thábata)
 
---
 
## 1. Serviços
 
### 1.1 Banho
 
Lavagem completa: shampoo, condicionador quando aplicável, secagem (soprador para tirar
o excesso de água e secador para finalizar) e escovação. É o serviço-base — a maioria
dos outros é vendida junto com ele.
 
Duração real varia de ~40 min (pelo curto, porte mini) a ~2h30 (pelo duplo, porte
grande). **A secagem, não a lavagem, é o gargalo** em pelo duplo e longo — é ela que
explica as 2h30.
 
> ⚠️ **Corrigido em 14/09/2026.** A versão anterior dizia que *"em pelo duplo a remoção do
> subpelo acontece dentro do banho"*. **Não acontece.** O banho com soprador tira **pelo
> morto solto**; remover subpelo é trabalho próprio, com ferramenta própria e tempo
> próprio — e no catálogo ele tem nome: **trimming** (§1.7) e **stripping** (§1.8).
>
> A frase errada foi o que esvaziou a coluna do pelo duplo e o que sustentava o descarte do
> K2 por motivo equivocado.
 
### 1.2 Tosa higiênica
 
Apara **apenas as regiões íntimas**: barriga, região genital e anal, entre os coxins das
patas, e às vezes ao redor dos olhos e do focinho. **Não altera o comprimento geral do
pelo.**
 
É a tosa mais vendida do mercado, quase sempre casada com o banho. Serve higiene, não
estética. Aplica-se a qualquer pelagem, inclusive pelo curto.
 
### 1.3 Tosa na máquina (tosa completa)
 
Reduz o comprimento de todo o pelo com máquina, em altura uniforme definida pelo pente
(nº 4, 7, 10…). Rápida em comparação à tesoura.
 
Conhecida comercialmente por vários nomes — *tosa bebê*, *tosa verão*, *tosa máquina* —
que **são a mesma coisa**. Padronizar o nome é justamente uma das razões de o catálogo
ser fechado.
 
⚠️ **`NAO_APLICAVEL` em três pelagens** — *fechado em 14/09/2026*:
 
| Pelagem | Por quê |
|---|---|
| `CURTO` | não há comprimento a reduzir |
| **`DUPLO`** | corta na raiz, atinge o subpelo e descaracteriza o pelo de cobertura — §3.2 |
| `DURO` | amolece o pelo e desbota a cor, de forma permanente — §3.5 |
 
> ⚠️ **Em pelo duplo isto é bloqueio, não aviso.** A versão anterior dizia
> *"desaconselhada"*, o que não tinha tradução em sistema nenhuma. **É a única regra de
> aplicabilidade que o pelo duplo impõe** — §5.7.
 
### 1.4 Tosa na tesoura — *renomeada e alargada em 14/09/2026*
 
Corte executado majoritariamente **à tesoura**, preservando a estrutura do pelo. Cobre
**tanto o padrão estético da raça** — Schnauzer, Poodle, Yorkshire, Shih Tzu, Westie —
**quanto o corte estético sem padrão de raça**, que é como se faz em pelo duplo: o
*ursinho* e o *boo* do Spitz são tosa na tesoura.
 
Exige tosador qualificado, leva o dobro ou o triplo do tempo da tosa na máquina, e é o
serviço de **maior valor agregado** do banho e tosa. É também o que mais justifica a
avaliação por profissional (`docs/arch/roadmap.md` §8.2): o resultado depende da pessoa, não
do estabelecimento.
 
> ⚠️ **Um serviço só, não dois.** "Padrão da raça" e "ursinho" são **estilos**, não
> serviços: mesmo profissional, mesma técnica, mesma faixa de tempo. Separar criaria dois
> nomes concorrentes para a mesma tesoura — exatamente o problema que o §1.3 descreve.
>
> **O estilo vai na observação do atendimento** (§6.2): `Spitz + tosa na tesoura +
> obs: "tosa ursinho"`. O catálogo de estilos com foto (§8.1) é a evolução disso no step 2,
> e **nenhum campo novo é necessário hoje**.
 
### 1.5 Hidratação
 
Máscara ou produto aplicado após o banho para repor lipídios e umidade do pelo. É
**adicional, não serviço isolado** — praticamente nunca vendido sem banho.
 
### 1.6 Desembolo
 
Remoção de nós e pelos embaraçados. Cobrado à parte porque o tempo é **imprevisível**:
depende de há quanto tempo o tutor não escova o pet, não de porte ou raça.
 
⚠️ **O caso de campo é o tutor não agendar o desembolo.** Ele agenda só o banho, e na
hora o pet shop vê que o pet está tão embolado que precisa de desembolo — ou de uma tosa
— que não foi pedida.
 
Isso não é um serviço que mudou de preço: é **um serviço novo entrando no atendimento
depois que ele já começou**, com duas consequências ao mesmo tempo:
 
- **preço** — precisa de autorização do tutor;
- **agenda** — serviço a mais é tempo a mais, e o próximo cliente escorrega.
É o caso dominante do *ajuste de valor durante o atendimento*
(`docs/arch/roadmap.md` §8.6, step 2), e uma das duas origens da cascata de atraso
(`cancelamentos.md` §7.4).
 
### 1.7 Trimming — *alargado para pelo duplo em 14/09/2026*
 
Aparo e **desbaste manual**, com tesoura de desbaste ou faca, afinando o volume **sem
cortar o pelo na raiz**. Preserva a textura e a cor que a máquina destrói.
 
**Existe em `DURO` e em `DUPLO`.** Em pelo duplo é um dos dois serviços que efetivamente
**removem o subpelo** — o outro é o stripping (§1.8).
 
### 1.8 Stripping (hand stripping) — *alargado para pelo duplo em 14/09/2026*
 
Arranca o pelo morto **pela raiz**, à mão ou com faca de stripping. É o método
tecnicamente correto para raças de pelo duro: usar máquina nelas amolece o pelo e
desbota a cor **de forma permanente**.
 
Serviço lento, caro, e executado por poucos profissionais.
 
**Existe em `DURO` e em `DUPLO`.** Junto com o trimming, é o que faz a remoção de subpelo
em pelo duplo.
 
> ⚠️ **É este par que responde ao conflito do §3.2.** Quando o tutor pede tosa *"para o
> cachorro não sentir calor"*, a resposta certa não é recusar — é **trimming ou
> stripping**. A plataforma deixa de ter só um "não" para oferecer e passa a ter o serviço
> correto, que também é uma venda.
 
### 1.9 Corte de unhas
 
Corte das unhas, incluindo as ergôs quando existem. Aplica-se a qualquer pelagem e
porte. Frequentemente incluso no banho — mas **isso varia por porte**, ver §5.1.
 
### 1.10 Limpeza de ouvido
 
Limpeza do canal auditivo externo com solução própria. Serviço distinto do corte de
unhas: nem todo estabelecimento faz os dois, e raças de orelha caída (Cocker, Basset,
Beagle) demandam muito mais essa limpeza que as de orelha em pé. **São itens separados
do catálogo.**
 
### 1.11 Escovação de dentes — *entra no catálogo, 25/08/2026*
 
Escovação com creme dental próprio para pets, como **adicional cosmético** ao banho.
Aplica-se a qualquer porte e pelagem.
 
⚠️ **O rótulo tem que ser inequivocamente cosmético.** Chamar de "limpeza dental" ou
"higiene bucal" faria parte dos tutores entender **remoção de tártaro**, que é
procedimento veterinário sob anestesia — outra vertical, outro profissional, outra
responsabilidade legal. O nome no catálogo é **"escovação de dentes"**, e só.
 
É o mesmo motivo pelo qual o catálogo é fechado em vez de texto livre: nome padronizado
é o que impede a expectativa errada.
 
### 1.12 Avaliados e descartados
 
- **Tosa sanitária** — **fora** *(25/08/2026)*. Na prática é variação mais ampla da tosa
  higiênica, e manter as duas cria sinônimos concorrentes — exatamente o problema que
  §1.3 descreve.
- **Remoção de subpelo / deshedding** — **fora como item novo** *(revisto em 14/09/2026)*.
  ⚠️ **A justificativa anterior estava errada** — não é que o subpelo saia dentro do banho.
  É que **o serviço já existe no catálogo com outro nome**: quem remove subpelo é o
  **trimming** (§1.7) e o **stripping** (§1.8). Criar "deslanche" seria um terceiro nome
  para o que os dois já fazem.
- **Taxa de manejo** — não é serviço. Virou **condição do pet** (§4.2 e §4.6).
> ⚠️ **Risco de nomenclatura, aberto:** parte do mercado vende esse trabalho como
> *"deslanche"*, e o tutor pode não reconhecer "trimming"/"stripping". O catálogo é fechado
> para matar sinônimo, mas o nome escolhido precisa ser o que o cliente reconhece. **Levar
> junto no K7**, ~~na validação com os 3–4 pet shops~~ observado no catálogo que o dono do Studio
> lança no autocadastro do teste *(26/11/2026)*.
 
---
 
## 2. Portes
 
### 2.1 Cães
 
| Porte | Faixa | Exemplos | O que muda na operação |
|---|---|---|---|
| `MINI` | até 5 kg | Chihuahua, Yorkshire, Pinscher, Spitz anão, Maltês | Cabe na pia; banho rápido, mas a tosa exige mais precisão |
| `PEQUENO` | 5–10 kg | Shih Tzu, Lhasa Apso, Pug, Dachshund, Poodle toy | Faixa de maior volume do mercado brasileiro |
| `MEDIO` | 10–25 kg | Beagle, Cocker, Schnauzer, Border Collie, Bulldog Inglês | Já exige banheira e, muitas vezes, dois braços |
| `GRANDE` | 25–45 kg | Labrador, Golden, Pastor Alemão, Husky, Rottweiler | A secagem é o gargalo, não a lavagem |
| `GIGANTE` | acima de 45 kg | São Bernardo, Dogue Alemão, Fila, Mastim | Boa parte dos pet shops simplesmente não atende |
 
**Nota sobre o corte pequeno/médio:** a cinofilia classifica "pequeno" até 15 kg, mas as
tabelas de banho e tosa usam **10 kg**. Um cão de 12 kg já é outro trabalho de manejo,
banheira e tempo. Para o Pet Hub vale a régua da operação, não a da raça.
 
**Nota sobre `MINI`:** separado de `PEQUENO` porque a diferença entre um Yorkshire de
2 kg e um Shih Tzu de 9 kg é real, sobretudo na tosa. Se a validação de campo mostrar
que ninguém usa, fundir é trivial; separar depois obriga a remexer preço já cadastrado.
 
> ⚠️ **Estas faixas são dado versionado, não constante no código** — `docs/arch/modelagem-dados.md`
> §3.3 e gatilho G8. Recalibrar com dado próprio precisa gerar uma **nova versão** da
> tabela, nunca editar a vigente.
 
### 2.2 Gatos
 
| Porte | Faixa | Exemplos |
|---|---|---|
| `PEQUENO` | até 4 kg | fêmeas SRD, Siamês, Sphynx, filhotes |
| `MEDIO` | 4–7 kg | a esmagadora maioria dos gatos domésticos |
| `GRANDE` | acima de 7 kg | Maine Coon, Ragdoll, Norueguês da Floresta |
 
⚠️ **Porte é eixo de preço quase inútil em gato.** Praticamente todo gato doméstico cai
entre 3 e 7 kg. O que muda o custo do atendimento felino é a **pelagem** e o **manejo**.
Guardar o porte no perfil (é dado útil), mas precificar por pelagem.
 
> ⚠️ **`PEQUENO` de gato não é `PEQUENO` de cão** — até 4 kg contra 5–10 kg. Por isso a
> **espécie entra na chave** da célula de preço e da aplicabilidade
> (`docs/arch/modelagem-dados.md` §3.4.2).
 
---
 
## 3. Pelagens
 
> **A pelagem informa o preço e a duração, e em poucos casos bloqueia um serviço.**
> As células "n/a" da matriz existem — mas são **poucas**, e estão listadas em §5.7.
 
### 3.1 `CURTO`
 
Pelo rente ao corpo, sem subpelo relevante. Banho e secagem rápidos. **Não tem tosa** —
não há comprimento a cortar.
 
*Labrador, Beagle, Pug, Boxer, Pinscher, Dálmata, Rottweiler.*
 
Serviços aplicáveis: banho, tosa higiênica, hidratação, unhas, ouvido, dentes.
 
### 3.2 `DUPLO` — *corrigido em 14/09/2026*
 
Camada externa mais um **subpelo denso**. Solta muito pelo em época de troca.
 
⚠️ **Não se RASPA pelo duplo.** Raspar causa dano permanente ao pelo e prejudica a
termorregulação — o subpelo isola tanto do frio quanto do calor. É a maior fonte de
conflito entre tutor e tosador: o tutor pede tosa "para o cachorro não sentir calor", e
é justamente o oposto.
 
> ⚠️ **A versão anterior dizia "não se tosa pelo duplo", e isso está errado.** Tosa
> existe — **à tesoura** (§1.4). O que não existe é **máquina** (§1.3). O ursinho e o boo
> do Spitz são tosa na tesoura, e são dos cortes mais vendidos do Brasil.
 
**O que essas raças precisam, além do banho bem feito:** **trimming** e **stripping**
(§1.7 e §1.8) — é o trabalho que efetivamente tira o subpelo, e é a resposta certa para o
tutor que veio pedir tosa por causa do calor.
 
*Pastor Alemão, Husky, Golden Retriever, Spitz Alemão, Chow-Chow, Akita.*
 
**Serviços aplicáveis:** todos, **menos tosa na máquina**.
 
### 3.3 `LONGO`
 
Pelo liso ou ondulado que **cresce continuamente** e embaraça. Exige tosa periódica —
é o cliente recorrente clássico do banho e tosa.
 
*Shih Tzu, Maltês, Lhasa Apso, Yorkshire, Cocker Spaniel.*
 
### 3.4 `ENCARACOLADO`
 
Pelo cacheado ou lanoso. Solta pouquíssimo pelo, **mas embola com muita facilidade** — é
a pelagem que mais gera desembolo. Exige tosa regular.
 
*Poodle, Bichon Frisé, Lagotto, e os cruzamentos "oodle" (Cavapoo, Maltipoo).*
 
### 3.5 `DURO` (arame)
 
Pelo áspero e quebradiço. **Máquina descaracteriza permanentemente** — por isso trimming
e stripping são o método correto aqui.
 
> ⚠️ **Corrigido em 14/09/2026:** a versão anterior dizia que o pelo duro era *"a única
> pelagem onde trimming e stripping existem"*. **Não é** — eles existem também em pelo
> duplo (§1.7, §1.8).
 
*Schnauzer, Fox Terrier, Airedale, West Highland White, Border Terrier.*
 
### 3.6 Gatos
 
| Pelagem | Exemplos | Observação |
|---|---|---|
| `CURTO` | SRD, Siamês, Bengal, British Shorthair | Desembolo é raro |
| `LONGO` | Persa, Maine Coon, Ragdoll, Norueguês | Embaraça muito; principal cliente de desembolo e tosa leão |
 
---
 
## 4. Consequências para o produto
 
### 4.1 ⚠️ O fornecedor precisa declarar o que atende
 
Três declarações que o catálogo tem que suportar, ou o cliente agenda o que o pet shop
não consegue executar:
 
- **Quais portes atende.** Muitos estabelecimentos pequenos não pegam grande ou gigante.
  Sem essa declaração, alguém agenda um São Bernardo num pet shop que não tem como
  atendê-lo, e vira cancelamento pelo fornecedor logo na primeira semana.
- **Se atende gato.** Espécie precisa ser filtro de busca, não descoberta na hora.
- **Quais condições do pet aceita** (§4.6).
> As três seguem o mesmo princípio, hoje boa prática em `architecture.md` §4.8:
> **declaração de aptidão é filtro de busca, não descoberta.**
 
### 4.2 Manejo — *resolvido em 25/08/2026*
 
Manejo **não é serviço do catálogo nem eixo da matriz de preços** — é uma **condição do
pet**, com política declarada por fornecedor. Ver §4.6.
 
Motivo de não ser eixo da matriz: acrescentar temperamento dobraria o número de células a
cadastrar, e o onboarding já é o gargalo (§5.6). Como acréscimo, configura-se **uma vez**
e vale para todo o catálogo.
 
### 4.3 Pelagem deve ser campo do pet, derivado da raça
 
A pelagem determina preço, duração e — em poucos casos (§5.7) — se o serviço existe. Por
isso ela não pode ser escolhida no ato do agendamento: precisa vir do perfil do pet.
Derivada da raça, com o tutor podendo corrigir, cobrindo SRD e mestiços.
 
### 4.4 Peça o peso em número, não o porte
 
As pessoas erram ao escolher "médio", mas sabem que o cachorro tem uns 8 quilos. O
sistema deriva o porte, e ainda se ganha o peso real para recalibrar as faixas depois.
*Fechado em 25/08/2026 — `docs/arch/modelagem-dados.md` §3.3.*
 
### 4.5 Peso aferido no atendimento — *fechado em 25/08/2026*
 
O que determina o custo real é o **tempo de atendimento**. Porte e pelagem são
aproximações úteis, não a verdade — por isso vale cronometrar ~30 atendimentos por porte
e recalibrar a tabela com dado próprio (G8).
 
**A tela de conclusão recebe um campo de peso, opcional.** Na prática ele é preenchido
**quando o peso diverge** do cadastro.
 
**⚠️ O pet shop registra uma medição — não edita o perfil.** Ele informa *"pesei 12 kg"*,
com autor e horário. **A plataforma aplica no perfil e avisa o tutor**: *"o Pet Shop X
pesou o Thor: 12 kg. Atualizamos o perfil."*
 
A distinção importa por dois motivos: o tutor não é pego de surpresa com o preço mudando
sem explicação, e fica registrado **quem mediu** — o que passa a valer dinheiro quando o
ajuste de valor entrar (`docs/arch/roadmap.md` §8.6).
 
**O que acontece com o dinheiro:**
 
| Momento | O que acontece |
|---|---|
| **MVP** | O perfil é corrigido. **O atendimento em curso não é recobrado** — o pet shop absorve a diferença daquele dia |
| **Step 2** | A diferença é cobrada, com aceite do tutor (`docs/arch/roadmap.md` §8.6) |
 
**Por que isso é aceitável no MVP:** o prejuízo é de **um atendimento por pet**. Corrigido
o perfil, o preço sai certo da próxima vez — e **em qualquer pet shop**, porque o perfil é
da plataforma. Não é sangramento contínuo.
 
**E o incentivo está alinhado:** corrigir o peso significa **receber mais a partir da
próxima vez**. O pet shop preenche por interesse próprio, não por disciplina.
 
> ⚠️ Reincidência: o contador de restrição de conta (`cancelamentos.md` §3.4) conta o
> tutor **reverter** o peso depois de corrigido — não a divergência em si, que na maioria
> das vezes é chute de boa-fé, inclusive de filhote que cresceu (§4.7).
 
### 4.6 Condições do pet — *fechado em 25/08/2026*
 
| Condição | Como é determinada |
|---|---|
| `AGRESSIVO` | flag declarada no perfil do pet |
| `IDOSO` | **derivada** de data de nascimento + porte — tabela em `docs/arch/modelagem-dados.md` §3.3.2 |
| `NECESSIDADES_ESPECIAIS` | flag declarada — **campo estruturado**, não só o texto livre de "problema de saúde", senão não casa com a declaração do fornecedor e não vira filtro |
 
Cada fornecedor declara, por condição, **três estados distintos**:
 
| Configuração | Significado |
|---|---|
| **não atende** | o fornecedor não aparece na busca para esse pet |
| **atende, sem cobrar a mais** | caso normal, não exceção |
| **atende, com acréscimo** | valor ou percentual — **varia de estabelecimento para estabelecimento** |
 
**Escopo MVP:** entram **se atende** e **quantos minutos a mais** o atendimento leva. O
**acréscimo em dinheiro fica para o step 2** (`docs/arch/roadmap.md` §8.7).
 
Os minutos não são funcionalidade de preço, são **correção de agenda** — pet que leva
30 min a mais sem esse tempo reservado faz o dia inteiro escorregar, e a duração alimenta
também a fila da van e a capacidade da viagem de taxi dog.
 
### 4.7 Filhote — não é condição, é deriva de peso — *fechado em 25/08/2026*
 
**Filhote não gera acréscimo de preço nem de tempo.** O problema dele é outro: ele **muda
de porte entre um banho e o outro**. Um pet que começa a tomar banho com 3 meses estará
noutra faixa de peso no atendimento seguinte, e assim até por volta de 1 ano.
 
A solução é **confirmar o peso com o tutor antes de cada agendamento** enquanto o pet
tiver menos de ~1 ano. **Step 2** — `docs/arch/roadmap.md` §8.8 e `notificacoes.md` §2.4.
 
É **prevenção** do ajuste de valor durante o atendimento, não um caso dele.
 
---
 
## 5. Modo de cobrança — o fornecedor decide o que cobra à parte
 
| Modo | Comportamento |
|---|---|
| `COBRADO` | Item próprio no carrinho, com preço. |
| `INCLUSO` | Não cobra quando vem junto do serviço âncora (banho). |
| `NAO_OFERECE` | Nem aparece para o cliente — **se não é oferecido em nenhum perfil**. Oferecido em outro perfil, aparece ~~em cinza~~ com *"Esse lugar não faz para o perfil {do/da/de} {pet}"*, sem esmaecer *(14/11/2026, §6.2; texto e "sem esmaecer" em 22/11/2026)*. |
 
São **três estados, não dois** — "não oferece" é diferente de "oferece de graça", e
tratar os dois como o mesmo faz o catálogo mentir para o cliente.
 
> Virou regra geral em `architecture.md` §4.9: **toda declaração do fornecedor tem três
> estados, nunca dois.** Vale para serviços e para condições (§4.6).
 
### 5.1 ⚠️ O modo varia por célula, não só por serviço — *corrigido em 25/08/2026*
 
**Corte de unhas pode ser incluso no banho de um porte e cobrado em outro.** O que é
cortesia num cão pequeno é trabalho de verdade num grande — e o pet shop precifica isso.
 
Portanto o modo de cobrança **é atributo da célula** (espécie × porte × pelagem), não do
serviço inteiro. Ver §5.4.
 
**Isso não torna o cadastro mais pesado**, porque a tela usa a mesma mecânica do preço
(§5.6): o dono define o modo **para todas as células de uma vez** e ajusta só as
exceções. Uma fonte da verdade — a célula —, configuração em lote.
 
**Estado inicial: `NAO_OFERECE`** *(K1)*. Nada vem pré-marcado como oferta pela
plataforma; o dono configura. Cadastro incompleto mostra um pet shop com menos serviços,
nunca um prometendo o que não faz. Na prática a matriz **nasce vazia** — célula ausente já é
esse estado, sem linha nenhuma (`docs/arch/modelagem-dados.md` §3.4.6).
 
### 5.2 ⚠️ Um item `INCLUSO` não tem preço zero
 
Um item marcado como incluso **continua precisando de preço cadastrado**, porque pode ser
vendido **sozinho**.
 
Corte de unhas incluso no banho é gratuito quando há banho no carrinho. Quando o tutor
quer só cortar a unha, é um atendimento normal e deve ser cobrado. Se o cadastro gravar
literalmente `preço = 0`, o pet shop perde a capacidade de vender o serviço avulso — e
vai acabar cobrando por fora, o que a plataforma não vê e não comissiona.
 
**Regra do carrinho:**
 
- serviço âncora presente no carrinho → preço 0, rótulo **"Incluso"**;
- serviço âncora ausente → cobra o **preço avulso** normalmente.
### 5.3 "Incluso", nunca "R$ 0,00"
 
Zero parece erro de sistema ou serviço sem valor. A palavra *incluso* comunica que algo
está sendo entregue junto. Mesma informação, efeito oposto.
 
### 5.4 Consequência para o modelo de dados
 
Fechado em `docs/arch/modelagem-dados.md` §3.4.1 — **dois níveis**:
 
```
ItemCatalogo    fornecedor_id, servico_id
                incluido_em      FK ao serviço âncora (usado quando alguma célula é INCLUSO)
                vigencia_inicio / vigencia_fim   ← nulos (promoção futura)
 
PrecoServico    item_catalogo_id, especie, porte, pelagem
                modo             COBRADO | INCLUSO | NAO_OFERECE
                preco_centavos   ← sempre preenchido, inclusive quando INCLUSO
                duracao_minutos
                UNIQUE(item_catalogo_id, especie, porte, pelagem)
```
 
**O modo, o preço e a duração são todos da célula.** No nível do serviço fica só o que
não varia por porte: **qual é o serviço âncora** e a vigência.
 
`incluido_em` como **chave estrangeira e não booleano**: custa a mesma coisa hoje e evita
migração quando aparecer "hidratação inclusa no combo de tosa".
 
### 5.5 Isto já é o embrião de promoção
 
Zerar um serviço condicionado a outro estar no carrinho é, na prática, *"leve o banho e
ganhe a limpeza de ouvido"* — o fornecedor ganha liberdade comercial sem a plataforma
construir motor de promoção nenhum.
 
A diferença entre **política** e **promoção** é o **tempo**: política é permanente,
promoção tem vigência. `ItemCatalogo` nasce com `vigencia_inicio` e `vigencia_fim` nulos.
 
**Não construir gestão de promoção no MVP** — só reservar o espaço.
 
### 5.6 ⚠️ O onboarding do fornecedor é o gargalo — *resolvido em 25/08/2026*
 
A matriz é ~10 serviços × 5 portes × 5 pelagens, agora carregando **modo, preço e
duração** por célula. **Nenhum dono de pet shop preenche isso célula a célula — e sem
oferta cadastrada não há produto.** É gargalo de negócio, não detalhe de UX.
 
**Resolução do K6 — armazenar A, cadastrar com B:** o dado é a **matriz explícita**; a
**tela** pede ~~preço e modo base por serviço, mais multiplicadores de porte e pelagem~~ o
**cadastro em lote abaixo**, gera a matriz, e deixa o dono ajustar as células fora da regra.

> ✅ **K6 revisto em 14/11/2026 — o "B" deixou de ser multiplicador.** O dado continua sendo a
> **matriz explícita** (A). O que mudou é **como o dono cadastra**: ele não pensa em *"o grande
> custa 1,4× o pequeno"* — ele tem a tabela de balcão na cabeça, **um preço e um tempo por
> porte** (`architecture.md` §4.21). **Sem multiplicadores.**

✅ **O cadastro em lote** *(14/11/2026, `docs/arch/telas.md` §17.11.14, G24)*:

- **Por serviço, o modo** — **"Cobro · Incluso no banho · Não faço"** — e **preço e tempo POR
  PORTE**.
- **A pelagem entra como acréscimo:** **tempo a mais sempre** (é agenda) e **valor a mais
  opcional**, pela chave **"Cobro a mais por pelagem"** — há pet shop que não cobra.
- **"Incluso no banho"**: com banho, não cobra e **só soma o tempo**; sozinho, cobra o **preço
  avulso** (§5.2) — por isso o "Incluso no banho" também pede preço e tempo por porte.
- A tabela gerada é ajustada nas exceções pela **"Tabela completa"**.
- **Gerar a tabela de novo mantém os ajustes feitos à mão**, com o aviso (*"3 valores
  ajustados à mão foram mantidos"*) e a opção **"Recalcular esses também"**.
- **Os bloqueios da plataforma (§5.7) aparecem como "—" e não são editáveis.**
- **Gato tem tabela própria** (portes e pelagens dele).

> ⬜ **Consequência de construção — L25** (`docs/status.md` §10): o gerador atual
> (`catalogo.services.gerar_matriz`, `docs/arch/modelagem-dados.md` §3.4.4) usa multiplicadores, e
> **manter os ajustes à mão** exige o sistema saber **quais células foram ajustadas** — dado
> que hoje não existe. Decidir o formato na sessão da tela (G24).

Reajuste em massa se resolve com uma ação direta sobre a matriz (*"aumentar tudo em 8%"*).
 
**A aplicabilidade é regra da plataforma, não do fornecedor** — tabela semente
`AplicabilidadeServico(servico, especie, pelagem)`. **E ela é curta** — §5.7.
 
### 5.7 ⚠️ A aplicabilidade só bloqueia o que causa dano — *fechado em 14/09/2026*
 
> **A plataforma bloqueia o que causa dano ao pet. Todo o resto é catálogo do fornecedor
> mais observação do tutor.**
 
É o mesmo princípio que já vale em todo o produto: **o fornecedor declara o que atende**
(§4.1), e a plataforma não decide técnica por ele. Transformar a `AplicabilidadeServico`
em manual clínico é assumir um papel que a Pet Hub não tem — ela não presta o serviço.
 
**A tabela semente inteira, e é só isto:**
 
| Serviço | Bloqueado em | Motivo exibido ao tutor *(22/11/2026 — seed da T-037)* |
|---|---|---|
| **Tosa na máquina** | `CURTO` | *"Pelo curto não tem comprimento para cortar na máquina."* |
| **Tosa na máquina** | **`DUPLO`** | *"A máquina corta o subpelo e prejudica o pelo e a regulação de temperatura."* |
| **Tosa na máquina** | `DURO` | *"A máquina amolece e desbota o pelo duro de forma permanente."* |
| **Tosa na tesoura** | `CURTO` | *"Pelo curto não tem comprimento para modelar na tesoura."* |

*Todo motivo começa com maiúscula e termina com ponto. Antes de 22/11 a coluna era só o porquê
(nada a cortar · dano ao pelo e à termorregulação · descaracteriza · não há comprimento a
modelar), e o seed (`catalogo/migrations/0004_seed_bloqueios_aplicabilidade.py`) guarda frases
curtas em minúscula — a T-037 reescreve. Os textos valem para cão e gato: as duas linhas de
gato do seed (`CURTO` na máquina e na tesoura) usam os mesmos textos de cão curto.*

> ✅ **No carrinho, o bloqueado aparece ~~em cinza~~ com o `motivo`, sem esmaecer** da
> `AplicabilidadeServico` *(decidido em 27/10 · registrado em 14/11/2026 · "sem esmaecer" em
> 22/11/2026: ícone e texto, sem opacidade)* — não some. §6.2; `architecture.md` G53.

**Nada mais é bloqueado pela plataforma.** Trimming, stripping, desembolo, hidratação e os
adicionais o fornecedor oferece ou não oferece — e quando não oferece, o modo da célula é
`NAO_OFERECE` (§5), que é declaração dele, não regra nossa.
 
> ⚠️ **O que o cliente quer no detalhe vai na observação, não no catálogo.**
> `Spitz + tosa na tesoura + obs: "tosa ursinho"` resolve sem nenhuma categoria nova.
> §6.2, e §8.1 como evolução no step 2.
 
**Por que isto está escrito como princípio, e não só como tabela:** a discussão que gerou
esta seção começou com uma pelagem e quase virou uma matriz clínica de cinco colunas.
Escrever a regra evita repetir a conversa na próxima raça.
 
---
 
## 6. Observações — campo livre e campo estruturado
 
### 6.1 Três campos — o tutor vê no máximo dois
 
| # | Campo | Onde vive | Quem preenche | Para quê |
|---|---|---|---|---|
| 1 | **Observações permanentes** | perfil do pet | tutor, **uma vez** | manejo, medo, alergia — aparece em todo atendimento |
| 2 | **Observação do atendimento** | carrinho, **uma por pet** | tutor, a cada reserva | instrução de execução desta vez |
| 3 | **Registro técnico** | conclusão do atendimento | tosador, **opcional** | o que efetivamente foi feito (§6.3) |
 
O campo 1 é o que tira do carrinho a maior parte do texto repetido: *"fica nervoso com
secador"* não deveria ser redigitado a cada 20 dias.
 
> ⚠️ **O campo 2 é o que carrega o estilo da tosa** — *"ursinho"*, *"bem baixinha"*,
> *"deixa a orelha comprida"*. Por isso o catálogo não precisa de um serviço por estilo
> (§1.4, §5.7).
 
### 6.2 Posicionamento: uma caixa por pet, dentro do bloco do pet
 
**Nem por item, nem no rodapé do carrinho.**
 
- *Por item* — quatro serviços viram quatro caixas. Ninguém preenche quatro caixas.
- *No rodapé* — com dois pets na reserva, fica ambíguo de quem é a observação.
```
┌─ THOR · Shih Tzu · Pequeno (8 kg) · pelo longo ──────────┐
│                                                           │
│  Banho                                        R$  90      │
│  Tosa na tesoura                              R$ 200      │
│  Corte de unhas                               Incluso     │
│  Limpeza de ouvido                            Incluso     │
│                                                           │
│  Algo para este atendimento?                              │
│  ┌─────────────────────────────────────────────────────┐  │
│  │ tosa bem baixinha, deixar a orelha comprida         │  │
│  └─────────────────────────────────────────────────────┘  │
│  ↩ Repetido do último atendimento.                        │
│    Confira antes de seguir.                               │
│                                                           │
│  ⓘ Do perfil do Thor: fica nervoso com secador            │
└───────────────────────────────────────────────────────────┘
 
┌─ LULU · Spitz Alemão · Mini (4 kg) · pelo duplo ─────────┐
│                                                           │
│  Banho                                        R$ 110      │
│  Tosa na tesoura                              R$ 180      │
│                                                           │
│  Algo para este atendimento?                              │
│  ┌─────────────────────────────────────────────────────┐  │
│  │ tosa ursinho                                        │  │
│  └─────────────────────────────────────────────────────┘  │
└───────────────────────────────────────────────────────────┘
 
Taxi dog (busca e entrega)                      R$  40
──────────────────────────────────────────────────────
Total                                           R$ 620
```
 
> ⚠️ **O bloco do pet não tem campo "Profissional"** — *25/08/2026*. No MVP o cliente
> escolhe o **horário**; o sistema atribui o profissional e o fornecedor pode remanejar
> (`CLAUDE.md` — Fluxo de agendamento, e `docs/arch/modelagem-dados.md` §3.5.6). O profissional
> aparece **na confirmação**, como informação, não como escolha.
 
Três detalhes fazem a caixa funcionar:
 
- **Vem pré-preenchida com o pedido da última vez.** Na maioria das visitas o tutor não
  digita nada — só confere. *(14/11/2026)* Vem o **texto**, editável, **sem data**, com a linha
  *"Repetido do último atendimento. Confira antes de seguir."* — a data de uma reserva que pode
  nunca ter acontecido seria texto falso (`docs/arch/telas.md` §17.9, §17.11).
- **O placeholder ensina pelo exemplo.** `Ex: tosa bem baixinha, deixar a orelha comprida`
  recebe resposta útil; "Observações" recebe resposta vazia.
- **A observação permanente aparece ali, só para leitura.**

**Serviços indisponíveis para o pet aparecem ~~em cinza~~, no fim da lista, com o motivo, sem
esmaecer** *(decidido em 27/10/2026 · registrado em 14/11/2026 · "sem esmaecer" e a ordem
abaixo em 22/11/2026, T-037)*. Ordem: **indisponível antes de bloqueado**, cada grupo na ordem
do catálogo; `ativo=False` não aparece. O tutor vê que o serviço existe e por
que não serve para este pet, em vez de achar que o pet shop não o tem:

| Quem impede | Motivo exibido |
|---|---|
| **Plataforma** — bloqueio por dano (§5.7) | `AplicabilidadeServico.motivo` |
| **Fornecedor** — oferece o serviço, mas não na célula do pet (`NAO_OFERECE` ou célula ausente, §5) | ~~*"não faz para esse perfil"*~~ *"Esse lugar não faz para o perfil {do/da/de} {pet}"* *(22/11/2026)* |

**"Nem aparece" vale só para o que o fornecedor não oferece em nenhum perfil** (§5).

> ⬜ **Ainda não há leitura que devolva os indisponíveis com o motivo** —
> `celulas_oferecidas` / `servicos_oferecidos` só trazem os oferecidos. `architecture.md` G53.

### 6.2.1 ⚠️ Para o tutor é texto livre — nada de lista de pentes — *decidido em 24/08/2026*
 
**O tutor não sabe o que é pente 7.** Ele fala *"tosa bem baixinha"*, *"deixa a orelha
comprida"*. Obrigá-lo a escolher numa lista técnica é pedir uma decisão que ele não tem
como tomar — e ele vai escolher errado, o que é pior que não escolher.
 
O campo do cliente é **texto livre**, na linguagem dele.
 
### 6.3 Quem traduz é o tosador — *no MVP, opcional (K8)*
 
| Campo | Quem preenche | Quando | Exemplo |
|---|---|---|---|
| **Pedido do tutor** | cliente | no agendamento | *"tosa bem baixinha, orelha comprida"* |
| **Registro técnico** | tosador | ao concluir, **se houver o que registrar** | *"pente 7 no corpo, tesoura na orelha"* |
 
Na vez seguinte o histórico do pet mostra os dois: o tutor reconhece a própria frase, e
o tosador — mesmo sendo outro profissional — sabe exatamente o que foi feito. É isso que
faz o *"repetir a última tosa do Thor"* (§6.5) funcionar de verdade.
 
**Opcional por desenho.** Na prática é preenchido quando há divergência ou
particularidade — corte fora do pedido, intercorrência.
 
### 6.3.1 ⚠️ A tela de conclusão é orçamento fechado — *25/08/2026*
 
Ela recebe dois campos, **ambos opcionais**: **peso aferido** (§4.5) e **registro
técnico** (§6.3).
 
Os dois têm risco muito diferente de ficarem vazios:
 
| Campo | Quem ganha com o preenchimento | Risco de ficar vazio |
|---|---|---|
| **Peso aferido** | o próprio pet shop — passa a receber mais | baixo |
| **Registro técnico** | o *próximo* atendimento, talvez de outro profissional | **alto** |
 
É no registro técnico que a tela precisa ser leve. **Campo opcional que ninguém preenche
não é neutro** — é histórico vazio, e é o *"repetir último atendimento"* deixando de
funcionar. Regra geral em `architecture.md` §4.10.
 
### 6.4 ⚠️ A observação tem que aparecer onde o trabalho acontece
 
Se ela fica salva no agendamento mas não aparece na tela do profissional na hora do
banho, ela não existe na prática. Isso é requisito da **tela de execução**, não do
formulário de agendamento.
 
**Risco que vem junto:** caixa de texto cria a expectativa de que alguém lê e cumpre. Se
o tutor escreve *"não usar secador quente"* e ninguém lê, é **pior do que não ter a
caixa** — vira reclamação com prova escrita.
 
### 6.5 Repetir o último atendimento — *no MVP (K9)*
 
Banho e tosa é serviço recorrente: o mesmo pet volta a cada 15–30 dias querendo a mesma
coisa. Trazer itens, observações e registro técnico do atendimento anterior é a
funcionalidade de maior retorno por esforço de todo o fluxo de agendamento.
 
⚠️ **Copia escolhas, nunca preços.** O preço congelado no agendamento antigo é histórico
(`architecture.md` §4.7); a repetição é **compra nova** e é calculada na tabela vigente.
Pode dar o mesmo valor ou não — e é isso que tem que aparecer para o cliente.
 
⚠️ **Degrada com elegância:** se o pet mudou de porte, ou se o fornecedor parou de
oferecer um dos serviços, a tela mostra o que mudou em vez de falhar em silêncio.
 
#### 6.5.1 ⚠️ Traz o profissional junto — é o mecanismo de preferência do MVP — *25/08/2026*
 
Repetir o último atendimento **também traz de volta o profissional da última vez**, como
preferência de atribuição: se a Amanda está livre no horário escolhido, o agendamento cai
com ela.
 
**É por aqui que a preferência por profissional existe no MVP**, sem o cliente escolher
profissional em tela nenhuma. O caso real — *"gostei da Amanda, quero a Amanda de novo"* —
fica resolvido pelo caminho que o tutor já usa toda vez que volta.
 
**É preferência, não exigência.** Amanda ocupada não bloqueia o horário: o sistema atribui
outro profissional e o agendamento acontece. A tensão entre *querer a Amanda* e *querer
as 15h* — e como oferecer as duas saídas ao cliente — está registrada em
`docs/arch/roadmap.md` §8.11, para o step 2.
 
> **É também o precursor barato do agendamento recorrente** (`docs/arch/roadmap.md` §8.5).
 
---
 
## 7. Pendências
 
| # | Pendência | Situação |
|---|---|---|
| ~~K1~~ | Unha e ouvido `INCLUSO` por padrão? | ✅ **Não** — estado inicial `NAO_OFERECE`; o dono configura em lote. **E o modo varia por célula** (§5.1) |
| ~~K2~~ | "Remoção de subpelo" entra como item novo? | ✅ **Não** — **mas por outro motivo**, corrigido em 14/09: quem faz isso é **trimming e stripping** (§1.7, §1.8), não o banho. A justificativa de 25/08 estava errada |
| ~~K3~~ | Escovação de dentes e tosa sanitária entram? | ✅ **Dentes sim** (§1.11); **tosa sanitária não** (§1.12) |
| ~~K4~~ | Taxa de manejo | ✅ Virou condição do pet (§4.2, §4.6) |
| ~~K5~~ | Declaração de portes, espécies e condições | ✅ Resolvida pelo desenho (§4.1, §4.6) |
| ~~K6~~ | Matriz completa (A) ou multiplicadores (B) | ✅ **Armazenar A, cadastrar com B** (§5.6) — ✅ **revisto em 14/11:** o cadastro é **preço e tempo por porte** + acréscimo por pelagem (tempo sempre, valor opcional), **sem multiplicadores**; regerar mantém os ajustes à mão (§5.6) |
| **K7** | Validar em campo com 3–4 pet shops o que faz o preço mudar — **quanto/como cobram por pet bravo e idoso**, e **se "trimming/stripping" é o nome que o cliente reconhece** ou se o mercado vende como *deslanche* (§1.12) | ⬜ `architecture.md` **G5** — *26/11/2026:* **observado no teste**, no catálogo que o dono do Studio lança no autocadastro, sem conversa prévia; não é mais decidido antes da T-019 |
| ~~K8~~ | Registro técnico entra no MVP? | ✅ **Sim**, opcional por desenho (§6.3) |
| ~~K9~~ | "Repetir último atendimento" entra no MVP? | ✅ **Sim**, com re-precificação (§6.5) e **trazendo o profissional** (§6.5.1) |
| ~~K10~~ | Faixas de idade→`IDOSO` por porte | ✅ Fechado — tabela em `docs/arch/modelagem-dados.md` §3.3.2 *(07/09)* |
| ~~K11~~ | Tosa em pelo duplo: o que bloqueia e o que não | ✅ **Só a máquina bloqueia** (§1.3, §5.7). Tosa na tesoura existe; o estilo vai na observação *(14/09)* |
 
---
 
## 8. Roadmap — step 2
 
### 8.1 Catálogo de estilos de tosa por raça — *registrado em 24/08/2026*
 
| Raça | Estilos nomeados |
|---|---|
| Spitz / Lulu da Pomerânia | ursinho, boo (baby), leão |
| Poodle | bebê, coreana, continental, leão, holandesa |
| Shih Tzu | bebê, coreana |
| Yorkshire | bebê, coreana |
| Schnauzer | padrão da raça (barba e sobrancelha preservadas) |
| Maltês | bebê |
| Gatos | leão, higiênica |
 
**Por que é a evolução natural de §6.2:** o texto livre existe porque o tutor não sabe
descrever tecnicamente o que quer. Um catálogo de estilos **com foto de referência**
resolve o mesmo problema muito melhor — ele aponta a imagem em vez de descrever.
 
**Por que não agora:** exige curadoria de conteúdo, e o texto livre já resolve no MVP.
 
*Preparação:* o estilo é um valor a mais no item do carrinho. Nenhum campo hoje.
 
> ✅ **Coerente com o §1.4 desde 14/09.** Antes desta correção esta tabela contradizia o
> §3.2: listava estilos de tosa para o Spitz enquanto o documento dizia que pelo duplo não
> se tosa. Com a tosa na tesoura existindo em pelo duplo, as duas seções concordam.
 
### 8.2 Gestão de promoções
 
Ver §5.5. `vigencia_inicio` / `vigencia_fim` já reservados em `ItemCatalogo`.
 
### 8.3 Acréscimo em dinheiro por condição do pet
 
`docs/arch/roadmap.md` §8.7. A tabela já existe no MVP com `atende` e os minutos.
 
### 8.4 Reconfirmação de peso de filhote
 
Ver §4.7. Régua em `notificacoes.md` §2.4; modelo em `docs/arch/roadmap.md` §8.8.
 
### 8.5 Cobrança da diferença de peso e de serviço não agendado
 
Ver §4.5 e §1.6. É o *ajuste de valor durante o atendimento* — `docs/arch/roadmap.md` §8.6.
 
### 8.6 Reajuste de preço em massa
 
Ação sobre a matriz (*"aumentar tudo em X%"*). Não exige multiplicadores — que, desde 14/11,
nem existem no cadastro (§5.6).
 
### 8.7 Escolha explícita de profissional
 
Ver §6.5.1. `docs/arch/roadmap.md` §8.11 (a tensão preferência × horário) e §8.12 (agenda por
profissional). Também é o que destrava a **avaliação por profissional** (§1.4).