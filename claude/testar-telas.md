# Pet Hub — Testar as telas no navegador

Última atualização: **27/10/2026**

> ⚠️ **Este arquivo ainda tem uma seção só.** O roteiro tela a tela (busca, carrinho, horário,
> checkout, agenda do dia) que o `ambiente-desenvolvimento.md` cita **não estava versionado** quando
> o cenário do seed foi ampliado — foi criado aqui com o que já existe. O roteiro entra quando for
> escrito.

---

## O cenário do seed

```bash
python manage.py seed_demo            # tudo
python manage.py seed_demo --fixo     # base + empresas com fornecedor FIXO
python manage.py seed_demo --movel    # base + empresas com fornecedor MÓVEL
```

- **Só com `DEBUG=True`** — o comando cria usuário com senha conhecida e recusa antes de tocar o banco.
- **Idempotente.** Rodar de novo não duplica nada; num dia seguinte só completa a janela de 7 dias de
  paradas e as reservas de "amanhã". Flag nunca apaga nada.
- **Uma senha por execução, a mesma para todos os logins** — inclusive os que já existiam. Ela e a
  tabela de logins saem no fim; a mais recente é a que vale.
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
| **Rede Patinhas** | Patinhas — SA | FIXO (SA) | — | 2 ATENDE | cão completo · **gato todo `NAO_OFERECE`**, preço guardado | loja 9h–18h |
| | Patinhas — SCS | FIXO (SCS) | — | 1 ATENDE | **matriz vazia** (zero células) | loja 9h–18h |
| **Pet Shop Amigo Fiel** | Amigo Fiel | FIXO (SBC) | — | 3 ATENDE, uma só até as 13h | completo, cão e gato, **com GIGANTE** | loja 9h–18h · a Maria 9h–13h |
| **Banho & Cia** | Banho & Cia | FIXO (SA) + taxi dog | taxi dog em SA | 1 ATENDE + 1 DIRIGE + 1 veículo | cão completo com gigante, **sem gato** | loja 9h–13h · **amanhã sem nenhum horário livre**, demais dias livres |
| **Família Pet Serviços** | Família — loja | FIXO (SCS) | — | 2 ATENDE + 1 DIRIGE + 1 veículo | cão **sem GIGANTE**, sem gato | loja 9h–18h |
| | Família — van | MÓVEL | SBC | 2 vans · vaga 120 | completo, cão e gato | SBC 9h, 2 vagas |

**Políticas de condição** (`PoliticaCondicao`): Frota — SBC atende `IDOSO` (+15 min) e recusa
`AGRESSIVO`; Amigo Fiel atende `IDOSO` (+15) e `AGRESSIVO` (+30). Nos demais as três linhas existem com
`atende=False` — ausência declarada é recusa (§4.9). **Todo fornecedor nasce com as três linhas.** O
seed só as configura **quando cria o fornecedor**: rodar de novo não reverte o que o dono mexeu (revogar
o `IDOSO` do Amigo Fiel, por exemplo, fica revogado).

**Catálogo "completo":** os 11 serviços, com trimming e stripping só em pelagem dupla e dura, e sem
trimming/stripping para gato. O corte de unhas é âncora do banho e vem **incluso** nos portes MINI e
PEQUENO. Preço e duração escalam por porte e pelagem (§3.4.4); nenhuma célula tem preço zero.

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
(CEP de Diadema, região nula). O ocupante tem um em SBC e um em SCS.

### Logins

Todos com a **mesma senha**, a impressa pelo comando. Profissional (ATENDE/DIRIGE) não tem login.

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
| `admin` | Superusuário | — | `/admin/` |

O `ocupante` também existe — é quem ocupa as vagas e os horários — mas **sem senha utilizável** e fora
da tabela. Reservas dele ficam em `AGUARDANDO_PAGAMENTO` (não há pagamento nem worker de expiração
antes da E5). Nenhuma reserva do seed é do tutor.

Ele usa **um pet por fornecedor que ocupa** — Pipoca no Banho na Porta, Lola na Frota — SCS e Cacau no
Banho & Cia (três Shih Tzu de 6 kg) —, para nenhum pet ter agendamentos sobrepostos. ⚠️ Um banco de dev
populado antes dessa mudança mantém a Pipoca nas reservas que já existiam: o seed não altera reserva
existente. Num banco novo, ou nos dias seguintes, o desenho é o certo.

> ⚠️ **A agenda do dia ainda é um placeholder** (`fornecedores/views.py`): os logins por unidade
> (`dono.patinhas.sa`, `op.frota.scs`) só provam o vínculo e o redirecionamento, não o escopo na tela.

---

## A busca sem cadastro *(14/11/2026)*

`/busca/` é **pública**: abra numa janela anônima, sem logar. É o que o visitante vê (§3.8.7).

1. **Sem região escolhida:** só os botões das cidades (SBC, SA, SCS) e o campo de CEP; nenhuma lista.
2. **Botão de cidade:** a lista traz **fixo e móvel juntos**. O móvel leva o selo *"vai até você"* e a
   próxima vaga; o fixo vem só com nome e *"Ver serviços"*. Sem pet, **nenhum preço**.
3. **Trocar de cidade:** outro botão; a escolha fica na sessão e sobrevive a recarregar a página.
4. **Por CEP:** digite um CEP de SBC, SA ou SCS no campo e confirme. O endereço do navegador
   **não pode conter o CEP** — a página volta para `/busca/` limpa. ⚠️ O ViaCEP é consultado de
   verdade pelo servidor: sem internet, o CEP coberto pela nossa faixa ainda funciona.
5. **CEP fora das três cidades** (ex.: `01001-000`): *"Ainda não atendemos aqui."* A região anterior
   continua valendo.
6. **Agendar:** *"Ver serviços"* leva ao carrinho, que pede login; depois de entrar você volta ao
   carrinho e a cidade escolhida continua lá. O filtro *"Para quem?"* só existe logado (`tutor@pethub.test`).

> ⚠️ **O fixo aparece na busca, mas a tela de horário dele ainda não existe.** Do card ao carrinho
> tudo funciona; em *"Escolher horário"* o fixo cai em *"ainda não recebe agendamento pelo Pet Hub"*
> (`MENSAGEM_FIXO`). É o **G45**, tarefas L1 e L2 do `docs/status.md` — **tarefa da fila, não da busca**.
> O seed **já** cria 6 lojas fixas (tabela acima); o que falta para testá-las ponta a ponta é a tela, não
> o cenário.
