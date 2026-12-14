# Pet Hub — Testar as telas no navegador

> **Dois cenários, dois usos**. O **cenário de dev** (`seed_demo`, sem
> flag) é o zoológico de casos de borda: vaga lotada, gigante sem fornecedor, unidade sem
> catálogo. O **cenário do teste do MVP** (`seed_demo --teste`) é o que o Studio e os tutores do
> teste veem, com o **roteiro por perfil e aparelho**. Ele está na seção *"O cenário do teste do
> MVP"*, no fim deste arquivo. Os dois convivem no mesmo banco de dev.

---

## O cenário do seed

```bash
python manage.py seed_demo            # tudo
python manage.py seed_demo --fixo     # base + empresas com fornecedor FIXO
python manage.py seed_demo --movel    # base + empresas com fornecedor MÓVEL
```

- **Só fora de produção e contra o banco liberado** — o
  comando cria usuário com senha conhecida, então recusa antes de tocar o banco se
  `PETHUB_AMBIENTE` for `producao` (ou faltar) ou se `SEED_DEMO_BANCO` não nomear o banco
  conectado (`<host>/<banco>` do `DATABASE_URL`; em dev, `localhost/pethub` — `.env.example`). O
  `DEBUG` não entra. **E recusa banco que tenha conta fora de `@pethub.test`**: esse é o sinal
  de que o banco tem gente de verdade, e ele pega até a string do branch errado copiada para as
  duas variáveis.
- **Idempotente.** Rodar de novo não duplica nada; num dia seguinte só completa a janela de 7 dias de
  paradas e as reservas de "amanhã". Flag nunca apaga nada.
- **Uma senha por execução, a mesma para todos os logins** — inclusive os que já existiam. Ela e a
  tabela de logins saem no fim; a mais recente é a que vale. **O `admin` é a exceção**:
  ele tem senha própria, numa linha à parte, só para a equipe. A senha da tabela vai para quem
  testa, e o superusuário vê todas as empresas, tutores e endereços.
- **Base** (sempre): admin, tutor, ocupante, pets, endereços. **Família Pet** entra inteira com
  qualquer flag.
- **Falha barulhenta.** No fim o comando confere o que o cenário não pode violar (Van e Veiculo no
  mesmo fornecedor, motorista como recurso de agendamento, unidade sem catálogo com célula, teto de
  vans). Se algo estiver errado, `CommandError` com a lista e a carga inteira é desfeita. Preço ≤ 0 não
  entra: o CHECK do banco já o impede.

*SBC = São Bernardo do Campo · SA = Santo André · SCS = São Caetano do Sul.*

### Fornecedores

| Empresa | Unidade | Tipo | Cobre | Recursos | Catálogo | Agenda |
|---|---|---|---|---|---|---|
| Banho na Porta Ltda | Banho na Porta | MÓVEL | SBC | 2 vans · vaga 120 | banho, higiênica, unhas — 2 células de cão | SBC 9h (1 vaga) e 14h (2), todo dia · **a das 9h de amanhã lotada** |
| Tosa Itinerante Ltda | Tosa Itinerante | MÓVEL | SBC | 1 van · vaga 120 | banho, higiênica — 2 células de cão | **nenhuma parada** (*"sem vaga aberta ainda"*) |
| **Frota Pet Móvel** | Frota — SBC | MÓVEL | SBC e SA | 3 vans · vaga 120 | completo, cão e gato, todos os portes | SBC 14h, 3 vagas · **nenhuma em SA** |
| | Frota — SCS | MÓVEL | SCS | 2 vans · vaga 120 | completo, **sem GIGANTE** | SCS 10h, 2 vagas · **1 das 2 de amanhã ocupada** |
| **Banho Solo** | Banho Solo | MÓVEL | SA | 1 van · **vaga 60** | só banho e higiênica, cão e gato | SA 9h e 14h, 1 vaga cada |
| **Rede Patinhas** | Patinhas — SA | FIXO (SA) | — | 2 atendem | cão completo · **gato todo `NAO_OFERECE`**, preço guardado | loja 9h–18h |
| | Patinhas — SCS | FIXO (SCS) | — | 1 atende | **matriz vazia** (zero células) | loja 9h–18h |
| **Pet Shop Amigo Fiel** | Amigo Fiel | FIXO (SBC) | — | 3 atendem, uma só até as 13h | completo, cão e gato, **com GIGANTE** | loja 9h–18h · a Maria 9h–13h |
| **Banho & Cia** | Banho & Cia | FIXO (SA) + taxi dog | taxi dog nos bairros de SA, **com taxa de R$ 40,00** | 1 atende + 1 dirige + 1 veículo | cão completo com gigante, **sem gato** | loja 9h–13h · **amanhã sem nenhum horário livre**, demais dias livres |
| **Família Pet Serviços** | Família — loja | FIXO (SCS) | — | 2 atendem + 1 dirige + 1 veículo | cão **sem GIGANTE**, sem gato | loja 9h–18h |
| | Família — van | MÓVEL | SBC | 2 vans · vaga 120 | completo, cão e gato | SBC 9h, 2 vagas |
| **Vizinhança Pet Móvel** | Vizinhança | MÓVEL | **SA só em 3 bairros** (Vila Bastos, Vila Assunção, Campestre) · **SCS inteira** | 1 van · vaga 120 | completo, cão e gato | SA 10h e 15h, 1 vaga cada · nenhuma em SCS |
| **Pet Shop Pertinho** | Pertinho | FIXO (SA) + taxi dog | taxi dog **só em Vila Bastos e Campestre**, com taxa de R$ 25,00 | 1 atende + 1 dirige + 1 veículo | completo, cão e gato | loja 9h–18h, seg a sáb |

**Políticas de condição** (`PoliticaCondicao`): Frota — SBC atende `IDOSO` (+15 min) e recusa
`AGRESSIVO`; Amigo Fiel atende `IDOSO` (+15) e `AGRESSIVO` (+30). Nos demais as três linhas existem com
`atende=False` — ausência declarada é recusa (§4.9). **Todo fornecedor nasce com as três linhas.** O
seed só as configura **quando cria o fornecedor**: rodar de novo não reverte o que o dono mexeu (revogar
o `IDOSO` do Amigo Fiel, por exemplo, fica revogado).

**Catálogo "completo":** os 11 serviços, com trimming e stripping só em pelagem dupla e dura, e sem
trimming/stripping para gato. O corte de unhas é âncora do banho e vem **incluso** nos portes MINI e
PEQUENO. Preço e duração escalam por porte e pelagem (`docs/arch/modelagem-dados.md` §3.4.4); nenhuma célula tem preço zero.

### O que cada caso exercita

| Quero ver… | Faça |
|---|---|
| Próxima vaga pulando a parada lotada | Thor, SBC, banho → Banho na Porta mostra a de 14h, não a de 9h |
| Móvel que cobre a cidade e não tem vaga | Thor, **SA** → Frota — SBC aparece sem próxima vaga |
| "Incluso" em vez de R$ 0,00 | Thor, banho + corte de unhas |
| Regra B (serviço maior que a vaga) | Banho Solo: Thor (banho) cabe em 60 min; a Mel, não |
| Fixo na lista, sem horário (G45) | qualquer pet, SA → Patinhas — SA e Banho & Cia |
| Fixo sem nenhum horário livre | Banho & Cia, amanhã |
| Meio período | Amigo Fiel: a partir das 12h30 só 2 profissionais atendem |
| Unidade sem catálogo | SCS **sem** pet lista a Patinhas — SCS; com pet ela some |
| Espécie não atendida | Mingau (gato), SA → nem Patinhas (`NAO_OFERECE`) nem Banho & Cia |
| Porte que ninguém atende | Beethoven (gigante), **SCS** → zero resultados; em SBC, só o Amigo Fiel |
| Condição do pet | Tobias (idoso): Frota atende, Banho Solo some · Rex (agressivo): Amigo Fiel atende, Frota some |
| Endereço fora da região | endereço "Fora da região" (Diadema) — a van não atende, a região é nula |
| Pet Móvel só em alguns bairros | Thor, SA: endereço **Apê Vila Bastos** → Vizinhança aparece; **Sítio Utinga** → some; sem endereço → aparece com *"Atende alguns bairros"* |
| Taxi dog em só alguns bairros | Thor, SA: **Apê Vila Bastos** → Pertinho leva; **Sítio Utinga** → Pertinho oferece, mas não cobre o bairro (o Banho & Cia cobre) |

### Pets do tutor

| Pet | Raça | Peso | Espécie | Porte | Pelagem | Nascimento |
|---|---|---|---|---|---|---|
| Thor | Shih Tzu | 8 kg | cão | PEQUENO | LONGO | 15/01/2022 |
| Mel | Spitz Alemão | 12 kg | cão | MEDIO | DUPLO | 20/05/2023 |
| Bidu | Beagle | 10,00 kg | cão | MEDIO | CURTO | hoje − 3 anos |
| Fifi | Poodle | 7 kg | cão | PEQUENO | ENCARACOLADO | hoje − 3 anos |
| Zeca | Schnauzer | 9,99 kg | cão | PEQUENO | DURO | hoje − 3 anos |
| Beethoven | **SRD** (a raça São Bernardo não existe na tabela) | 70 kg | cão | GIGANTE | DUPLO (declarada) | hoje − 3 anos |
| Mingau | SRD | 4,00 kg | gato | MEDIO | CURTO (declarada) | hoje − 3 anos |
| Nina | Persa | 6 kg | gato | MEDIO | LONGO | hoje − 3 anos |
| Tobias | Yorkshire Terrier | 3 kg | cão | MINI | LONGO | hoje − 11 anos → **IDOSO** |
| Rex | Labrador Retriever | 30 kg | cão | GRANDE | CURTO | hoje − 3 anos · **agressivo** |

As fronteiras de porte estão de propósito: o Bidu (10,00 kg → MEDIO) e o Zeca (9,99 kg → PEQUENO) ficam
dos dois lados do corte.

**Endereços do tutor:** Casa (SBC, padrão) · Trabalho (SA) · Casa da mãe (SCS) · Fora da região
(CEP de Diadema, região nula) · **Apê Vila Bastos** e **Sítio Utinga** (SA, com o bairro escolhido na
lista, sem ViaCEP — caem no mesmo bairro em qualquer máquina). O ocupante tem um em SBC e um em SCS.

### Logins

Todos com a **mesma senha**, a impressa pelo comando, menos o `admin`, que tem a própria. Profissional (quem atende e quem dirige) não tem login.

| Login (`@pethub.test`) | Papel | Empresa · unidade | Cai em |
|---|---|---|---|
| `tutor` | Tutor | — | `/busca/` |
| `dono` | DONO | Banho na Porta · todas | `/painel/agenda/` |
| `dono.tosa` | DONO | Tosa Itinerante · todas | `/painel/agenda/` |
| `dono.solo` | DONO | Banho Solo · todas | `/painel/agenda/` |
| `dono.frota` | DONO | Frota Pet Móvel · todas | `/painel/agenda/` |
| `op.frota.scs` | OPERADOR | Frota Pet Móvel · **só Frota — SCS** | `/painel/agenda/` |
| `dono.patinhas` | DONO | Rede Patinhas · todas | `/painel/agenda/` |
| `dono.patinhas.sa` | DONO | Rede Patinhas · **só Patinhas — SA** | `/painel/agenda/` |
| `dono.amigofiel` | DONO | Pet Shop Amigo Fiel · todas | `/painel/agenda/` |
| `op.amigofiel` | OPERADOR | Pet Shop Amigo Fiel · todas | `/painel/agenda/` |
| `dono.banhocia` | DONO | Banho & Cia · todas | `/painel/agenda/` |
| `dono.familia` | DONO | Família Pet Serviços · loja **e** van | `/painel/agenda/` |
| `dono.vizinhanca` | DONO | Vizinhança Pet Móvel · todas | `/painel/agenda/` |
| `dono.pertinho` | DONO | Pet Shop Pertinho · todas | `/painel/agenda/` |
| `admin` | Superusuário | — | `/admin/` |

O `ocupante` também existe — é quem ocupa as vagas e os horários — mas **sem senha utilizável** e fora
da tabela. Reservas dele ficam em `AGUARDANDO_PAGAMENTO` (não há pagamento nem worker de expiração
antes da E5). Nenhuma reserva do seed é do tutor.

Ele usa **um pet por fornecedor que ocupa** — Pipoca no Banho na Porta, Lola na Frota — SCS e Cacau no
Banho & Cia (três Shih Tzu de 6 kg) —, para nenhum pet ter agendamentos sobrepostos. ⚠️ Um banco de dev
populado antes dessa mudança mantém a Pipoca nas reservas que já existiam: o seed não altera reserva
existente. Num banco novo, ou nos dias seguintes, o desenho é o certo.

> **A agenda do dia** (`/painel/agenda/`, T-017) mostra as unidades do login: o dono da empresa vê
> todas, uma abaixo da outra; o `op.frota.scs` só a unidade dele. *"Recebi o Pix"* e *"Cancelar por
> falta de pagamento"* só aparecem para o dono e só nos 20 min do Pix — para testar, crie a reserva
> pelo tutor e abra a agenda logo em seguida. *"?dia=AAAA-MM-DD"* abre outro dia.

---

## A busca sem cadastro

`/busca/` é **pública**: abra numa janela anônima, sem logar. É o que o visitante vê (`docs/arch/modelagem-dados.md` §3.8.7).

1. **Sem região escolhida:** só os botões das cidades (SBC, SA, SCS) e o campo de CEP; nenhuma lista.
2. **Botão de cidade:** a lista traz **fixo e móvel juntos**. O móvel leva o selo *"vai até você"* e a
   próxima vaga; o fixo vem só com nome e *"Ver serviços"*. Sem pet, **nenhum preço**.
3. **Trocar de cidade:** outro botão; a escolha fica na sessão e sobrevive a recarregar a página.
4. **Por CEP:** digite um CEP de SBC, SA ou SCS no campo e confirme. O endereço do navegador
   **não pode conter o CEP** — a página volta para `/busca/` limpa. ⚠️ O ViaCEP é consultado de
   verdade pelo servidor: sem internet, o CEP coberto pela nossa faixa ainda funciona.
   **Com o CEP, a busca sabe o bairro (T-084):** com um CEP de SA de bairro curado, o Banho & Cia
   diz *"Taxi dog · busca no seu bairro"*; o Pet Móvel que atende só alguns bairros aparece só se
   cobre o bairro do CEP, **sem** *"Atende alguns bairros de {cidade}"*. Sem internet (ou bairro que
   a curadoria não tem) volta a ser só a cidade, com a linha; o botão da cidade também.
5. **CEP fora das três cidades** (ex.: `01001-000`): *"Ainda não atendemos aqui."* A região anterior
   continua valendo.
6. **Agendar:** *"Ver serviços"* leva ao carrinho, que pede login; depois de entrar você volta ao
   carrinho e a cidade escolhida continua lá. O filtro *"Para quem?"* só existe logado (`tutor@pethub.test`).

> ⚠️ **O fixo aparece na busca, mas a tela de horário dele ainda não existe.** Do card ao carrinho
> tudo funciona; em *"Escolher horário"* o fixo cai em *"ainda não recebe agendamento pelo Pet Hub"*
> (`MENSAGEM_FIXO`). É o **G45**, tarefas L1 e L2 do `docs/status.md` — **tarefa da fila, não da busca**.
> O seed **já** cria 6 lojas fixas (tabela acima); o que falta para testá-las ponta a ponta é a tela, não
> o cenário.

---

## O cenário do teste do MVP — `--teste`

```bash
python manage.py seed_demo --teste    # só o cenário do teste (+ o admin)
```

É o teste não oficial do MVP (`architecture.md` §6, 15/11): o **Studio Pet Móvel**, um **Pet Shop
fixo inventado** com taxi dog e **12 tutores fictícios**, com reservas nos próximos 7 dias.

- **As mesmas regras do outro cenário:** o mesmo portão (fora de produção, banco liberado), é
  idempotente, usa uma senha por execução para todos os logins e confere o resultado ao final,
  desfazendo tudo se falhar.
- **Não se combina** com `--fixo` nem `--movel`. Dá para rodar os dois cenários, um depois do
  outro, no mesmo banco.

### No ambiente de demonstração

O serviço `pethub-demo` do Render (`render.yaml`) usa o branch `demonstracao` do Neon. **O seed
roda da sua máquina, apontado para o branch**, não no build do Render: assim a senha sai no seu
terminal e não no log de build, e um deploy não troca as senhas de quem está testando.

> **Banco semeado antes do taxi dog por bairro:** rode o seed de novo e, no Admin, apague a área
> de taxi dog em nível de cidade do Banho & Cia e do Bom Pelo. O seed não apaga linha, e com ela o
> Admin não salva o fornecedor.
>
> **Banco semeado antes da T-011 (declaração do taxi dog):** o carrinho e a busca não mostram
> taxi dog até o pet shop **declarar** que oferece — a coluna nova nasce *"Não oferece"*, e o seed
> só declara ao criar o fornecedor. No Admin, em *Fornecedores*: **Banho & Cia** → *"Oferece com
> taxa"*, preço `4000` (R$ 40,00); **Bom Pelo** → *"Oferece incluso"*, preço em branco. Os dois
> já têm o deslocamento médio.

0. **O banco da demonstração nasce vazio.** O branch do Neon copia os dados do pai, e o pai é
   produção. Por isso:
   - crie o branch `demonstracao`;
   - **dentro dele**, crie um banco novo, `pethub_demo`, pelo console do Neon, em *Databases →
     New database*;
   - aponte o `DATABASE_URL` do `pethub-demo` para ele.

   O `migrate` do build monta tudo do zero, inclusive as regiões curadas, que entram por
   migration. Criar um banco é uma operação que não apaga nada: se cair no branch errado, só sobra
   um banco vazio. Se você apontar para um banco com conta de verdade, o seed recusa.
1. Crie um `.env.demo` na raiz, que o `.gitignore` já ignora (`.env.*`), com três variáveis:
   - `DATABASE_URL`, a string do banco, **entre aspas simples**;
   - `PETHUB_AMBIENTE=demonstracao`;
   - `SEED_DEMO_BANCO=<host>/<banco>`, com o host e o banco dessa mesma string.

   O banco que está no ar chama `peethub_demo`, com dois "e", e foi criado assim no Neon.

   As aspas simples são necessárias porque a string do Neon tem `&`
   (`?sslmode=require&channel_binding=require`). Sem aspas, o shell corta a linha ali, e o
   `DATABASE_URL` não chega inteiro.
2. **No seu terminal, não pelo `!` do Claude Code** (as senhas impressas entrariam no chat):

   ```bash
   ( set -a; . ./.env.demo; set +a; python manage.py seed_demo --teste )
   ```

   Os parênteses abrem um subshell, e as variáveis da demonstração não ficam no seu terminal
   depois. As variáveis exportadas vencem o `.env`, porque o `load_dotenv` não sobrescreve.
3. **Rodar de novo troca a senha de todos os logins** (é a regra do seed). Avise quem está
   testando.
4. **A senha da tabela vai para quem testa. A do `admin`, não.** Ela fica com a equipe.

**Erro controlado do G51.** No `pethub-demo`, entre como `admin@pethub.test` (com a senha própria) e abra
`/demonstracao/erro/`. A rota é 404 em qualquer outro ambiente e para quem não é superusuário.
Mande um CEP. A tela dá 500 de propósito. Depois confira no Sentry, filtrando
`environment:demonstracao`, que o evento não traz o CEP em nenhum de três lugares: no corpo do
request, no breadcrumb do ViaCEP e nas variáveis das frames.

### Fornecedores

| Empresa · unidade | Tipo | Cobre | Recursos | Agenda |
|---|---|---|---|---|
| **Studio Pet Móvel** | MÓVEL · **vaga de 60 min** · deslocamento 20 min | SBC, SA e SCS | 3 vans | **só em Santo André**, 3 vagas por parada: seg–sex 8h às 16h (a última fecha às 17h), sáb 8h às 14h (fecha às 15h), domingo nada |
| **Pet Shop Bom Pelo (demo)** | FIXO (SA) | taxi dog nos bairros de SA, **incluso** | 3 atendem (Renata, **Paulo**, Sônia) + Valdir dirige · **o Paulo atende e dirige** (G134) + 1 veículo (4 pets) · deslocamento 20 · teto 4 h fora | loja seg–sáb 8h–18h, domingo fechado |

**Serviços do Studio:** banho, tosa higiênica, tosa na máquina, tosa na tesoura, trimming,
stripping (os dois só em pelo duplo e duro, e nunca em gato), corte de unhas (incluso no banho em
mini e pequeno) e limpeza de ouvido.

**O que cabe na vaga de 60 min:**
- o **banho** cabe em qualquer porte, até o gigante de pelo duplo;
- **banho + tosa** cabe no **pequeno**; do **médio** para cima passa da vaga, e o Studio some da
  busca para aquele carrinho (regra B). É efeito da vaga de 60, não defeito.

**Políticas:**
- o Studio atende **idoso** (+10 min) e **não atende agressivo**;
- o Bom Pelo atende os dois (+15 e +30).

### Tutores e pets

Todo tutor mora em **Santo André**. Bruno, Gabi e Lucas têm também um endereço em SBC; Diego e Iara,
em SCS.

| Tutor (`tutor.<nome>`) | Reserva em | Pets |
|---|---|---|
| ana | Studio | Paçoca (Shih Tzu, pequeno longo) · Biscoito (Maltês, mini) |
| bruno | Studio | Luna (Golden, grande duplo) |
| carla | Studio | Bolt (Border Collie, médio duplo) · Mia (Siamês, gato) |
| diego | Studio | Max (Labrador, grande curto) · Fred (Pug, pequeno) · Nala (Persa, gato longo) |
| elisa | Studio | Duque (SRD, **gigante** duplo) |
| fabio | Studio | Pituca (Yorkshire, 12 anos → **idoso**) · Theo (Lhasa, pequeno longo) |
| gabi | Bom Pelo | Amora (Poodle) · Kiara (Schnauzer, duro) |
| heitor | Bom Pelo | Zeus (Rottweiler, gigante, **agressivo**) |
| iara | Bom Pelo | Lola (Cocker, médio longo) · Simba (SRD, gato) |
| joao | Bom Pelo | Bento (Bulldog Francês) · Cookie (Bichon Frisé) |
| karina | Bom Pelo | Belinha (Dachshund, 11 anos → **idoso**) · Chica (Chihuahua, mini) |
| lucas | Bom Pelo | Apolo (Husky, médio duplo) · Jade (Spitz, mini duplo) |

### Reservas

Ficam em **`AGUARDANDO_PAGAMENTO`**, que o painel mostra como *"Pagamento pendente"*. O *"Recebi o
Pix"* vem na T-017.

- **Quem reserva:** os próprios tutores, por `criar_reserva`.
- **Studio:** 4 reservas por dia útil e 3 no sábado, às 8h, 10h, 13h e 15h, só com banho.
- **Bom Pelo:** 4 por dia, no primeiro horário livre a partir das 8h, 10h, 13h e 15h; uma sim, uma
  não, com tosa higiênica.
- **Quarta:** a parada das **11h** do Studio fica **lotada**, com a Ana (Paçoca + Biscoito, uma
  reserva com 2 pets) e o Bruno (Luna).
- **Quinta:** o **João leva Bento e Cookie juntos** ao Bom Pelo, às 11h, numa reserva com 2 pets.
- **Quem cai em cada dia sai da data**, então rodar no dia seguinte só completa o dia novo.
- **O que nunca acontece:**
  - um pet com dois agendamentos no mesmo horário;
  - uma reserva que algum tutor cancelou pela tela voltar na próxima carga;
  - a carga lotar uma vaga que alguém já reservou pela tela.

### Logins

Todos com a mesma senha, a que o comando imprime, menos o `admin` (senha própria). O **profissional não tem login** (step 2): quem dá
banho e quem dirige entram como `OPERADOR` da unidade (`architecture.md` §6, 15/11).

| Login (`@pethub.test`) | Papel | Unidade | Cai em |
|---|---|---|---|
| `tutor.ana` … `tutor.lucas` (12) | Tutor | — | `/busca/` |
| `dono.studio` | DONO | Studio · todas | `/painel/agenda/` |
| `op.studio` | OPERADOR (equipe da van) | Studio Pet Móvel | `/painel/agenda/` |
| `dono.bompelo` | DONO | Bom Pelo · todas | `/painel/agenda/` |
| `op.bompelo` | OPERADOR (banhista) | Pet Shop Bom Pelo | `/painel/agenda/` |
| `mot.bompelo` | OPERADOR (motorista) | Pet Shop Bom Pelo | `/painel/agenda/` |
| `admin` | Superusuário | — | `/admin/` |

### Roteiro por perfil e aparelho

**Os aparelhos:** celular de **390 px**, tablet de **1024 px** e desktop. No navegador do
computador, use o modo de dispositivo do DevTools.

**Como marcar:** cada passo diz o que conferir; o que ainda não existe aparece com a tarefa que o
traz. Quando a tarefa entrar, o passo deixa de ser "ainda não".

**Visitante** (janela anônima · celular, tablet e desktop)
1. `/busca/` sem região mostra só os botões das cidades e o CEP.
2. Em **Santo André** aparecem o Studio, com *"vai até você · próxima vaga"*, e o Bom Pelo, com
   *"Ver serviços"*. Nenhum preço.
3. Em **SBC** ou **SCS**, o Studio aparece **sem próxima vaga**: cobre a cidade, mas não abriu vaga
   lá.

**Tutor** (`tutor.fabio` no celular; `tutor.ana` no tablet; `tutor.gabi` no desktop)
1. Entrar leva a `/busca/`, com Santo André já escolhida pelo endereço padrão.
2. *"Para quem?"* → **Theo** + banho: os dois fornecedores aparecem com o preço do Theo.
   - Com **banho + tosa na tesoura**, o Theo (pequeno) continua vendo o Studio.
   - A **Lola** (`tutor.iara`, médio), com o mesmo carrinho, não vê o Studio: é a regra B.
3. **Zeus** (`tutor.heitor`, agressivo) + banho: **só o Bom Pelo**.
4. **Pituca** (idosa) + banho: o Studio aparece, porque atende idoso.
5. Studio → **carrinho** → **Escolher horário**:
   - a grade traz faixas de ~10 min, só em SA, sem domingo, e o último horário do sábado é às 14h;
   - na **quarta, às 11h**, não há vaga: está lotada.
6. Com `tutor.ana` e os dois pets no carrinho, a escolha de horário pede vaga para os dois, tudo ou
   nada.
7. Escolher um horário leva a **Confirmar** (C4).
   - **Ainda não:** pagar e criar a reserva pela tela é a **T-013**.
8. Bom Pelo → carrinho → **Escolher horário**.
   - **Ainda não:** a tela mostra *"ainda não recebe agendamento"*; a grade do fixo é a **T-007**.
9. **Ainda não:** *Meus agendamentos*, com as reservas que o seed criou para o tutor, é a
   **T-016**.
10. **Minha conta e a navegação** (T-086 · `conta-tutor.html` 5, 8 e 16, K3, K12):
    - o cabeçalho tem **Buscar · Agendamentos · Minha conta**, sem *"Sair"*; cabe numa linha no
      celular de 390 px;
    - em **Minha conta**, cada dado abre a própria tela; e-mail, celular e senha pedem a senha
      atual (errada: *"Senha atual incorreta."*);
    - os endereços com o selo *"Padrão"* e *"Usar como padrão"*; *"Adicionar endereço"* e editar
      voltam para Minha conta;
    - cada pet abre **"Editar {pet}"** já preenchido; *"Salvar alterações"* volta com *"Alterações
      salvas."*;
    - *"Sair"* é o último item. **Tablet:** uma coluna; **desktop:** dados e endereços à
      esquerda, pets à direita.

**Dono e operador do Studio** (`dono.studio` e `op.studio` · tablet de 1024 px e celular)
1. Entrar leva a `/painel/agenda/`.
2. **Ainda não:** a agenda do dia por van, com *"Pagamento pendente"*, o selo *"1ª vez"*, o
   *"Recebi o Pix"* e o *"Ligar"*, é a **T-017**. Hoje a tela ainda é o placeholder.
3. **Ainda não:** o roteiro de *Vagas* é a **T-023**, e a fila do dia é a **T-025**.

**Dono, banhista e motorista do Bom Pelo** (`dono.bompelo`, `op.bompelo`, `mot.bompelo` · tablet e
celular)
1. Entrar leva a `/painel/agenda/`.
2. **Ainda não:** a agenda do dia por profissional é a **T-017**.
3. **Ainda não:** a montagem das viagens é a **T-030**, e a tela do motorista é a **T-031**.

**A mesma pessoa no banho e no taxi dog** (`dono.bompelo` · tablet; G134, T-091) — o **Paulo**
atende e dirige.
1. *Taxi dog* → montar uma ida num dia em que o Paulo tem banho (a agenda do dia mostra quando)
   e escolhê-lo como motorista na janela do banho: a montagem recusa com *"Paulo tem banho
   marcado das {h} às {h}. Escolha outro motorista, ou passe o banho para outra pessoa na agenda
   do dia."* — e nada é criado. Com o Valdir, passa.
2. Montar uma ida com o Paulo numa janela **sem** banho dele: passa. Na agenda do dia, o menu
   *"…"* de um banho naquela janela não oferece o Paulo para remanejar.
3. Como tutor (`tutor.gabi`), escolher horário no Bom Pelo no dia da viagem: na janela dela a
   loja vende com a Renata e a Sônia, não com o Paulo (quando as duas estão ocupadas, o horário
   some).
4. *Horários* → *Próximas semanas* → *"Mudar só neste dia"*: a folha *"Fechar"* pergunta
   **"De quem"**. Escolher o Paulo, das 8h às 9h → *"Agenda de Paulo fechada em {data}. A loja
   segue com os outros."*; o dia mostra *"Paulo · fechado das 8h às 9h"*. Com cliente do Paulo
   no meio, a folha oferece só os horários livres dele.
5. `/admin/` → Profissional → Paulo: desmarcar *"dirige"* com uma viagem dele por vir é recusado
   (*"Paulo é motorista do taxi dog em {data} às {h}. Troque o motorista da viagem antes."*).
6. Autocadastro (`/para-pet-shops`, conta nova, celular) → *Pet Móvel* → *"Equipe e vans"*: com
   uma van e uma pessoa só com *"Atende"*, o *"Continuar"* diz *"Falta: uma pessoa que dirige a
   van."*; editar a pessoa e marcar também *"Dirige a van"* libera — a lista mostra *"Atende e
   dirige a van"*. No Pet Shop as caixas são *"Atende"* e *"Dirige o taxi dog"*; quem dirige só é exigido se a
   loja oferece taxi dog.
7. `dono.bompelo` → *Catálogo* → *"Taxi dog"*: tirar *"dirige"* do Paulo e depois do Valdir no
   `/admin/` — o segundo é recusado (*"Valdir é a única pessoa que dirige o taxi dog. Cadastre
   outra pessoa que dirige, ou deixe de oferecer o taxi dog, antes."*). Com *"Não ofereço"*
   salvo, passa; e aí oferecer de novo sem ninguém que dirige é recusado (*"Falta quem dirige o
   taxi dog: cadastre a pessoa na equipe."*). Volte a marcar os dois no fim.

**Admin** (desktop)
1. `/admin/` mostra o Studio com as 3 vans e as paradas só em Santo André, e o Bom Pelo com o
   veículo e o motorista.
