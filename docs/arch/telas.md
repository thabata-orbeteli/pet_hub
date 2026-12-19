> Recortado de `docs/architecture.md`. A numeração da seção é a
> original e **não muda**.
> Negócio e produto: `docs/produto.md`. Núcleo técnico: `docs/architecture.md`.

## 17. E3.5 — as telas que a E3 deixou para trás

> O andamento da implementação está em `docs/status.md` e `docs/fila.md`.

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
| Faixa de ~10 min, nunca minuto cravado | `architecture.md` §4.18 | ❌ `pytest` · ✅ olho |
| Preço só com pet escolhido | `architecture.md` §4.18 | ❌ `pytest` · ✅ olho |
| Nota sempre com a quantidade | `cancelamentos.md` §8.1 | ❌ `pytest` · ✅ olho |
| `[14h só o Thor]` `[15h os dois]` | `docs/arch/concorrencia-agenda.md` §10.5 | ❌ `pytest` · ✅ olho |
| "Esse horário acabou de ser ocupado" | `docs/arch/concorrencia-agenda.md` §10.6 | ❌ `pytest` · ✅ olho |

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

- **primeira tela do painel**, com agendamento novo destacado *(o
  destaque é o selo "1ª vez" — §17.11.5, G56)*
- blocos de 30 min, com o status de confirmação do cliente visível

> ⚠️ **A segunda não é escolha de escopo — é dívida.** É a contrapartida fechada do
> **N3** (`notificacoes.md` §9.1): o fornecedor não recebe WhatsApp *porque* a agenda do
> dia é a primeira tela. Sem ela, a decisão de não notificar vira o fornecedor
> descobrindo tarde.

### 17.3 Fora do recorte

Pagamento (**E5**) · roteiro semanal de vagas e fila do dia (**E4**) · ordenação,
distância, avaliação como filtro (**T-038, T-039**) · catálogo de estilos de tosa com
foto (**step 2** — no MVP o estilo vai na observação).

> ⚠️ O **fornecedor fixo** e o **taxi dog** não estão nesta lista: são MVP (§17.11.4), e a
> busca → carrinho → checkout do fixo é escopo da E3.5. O gatilho do G45 é **antes do piloto**.

> ⚠️ **As telas validadas dependem de leitura nova na camada de serviço:** os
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

> ✅ **E toda tela nasce em três tamanhos** *(regra de trabalho)*: **celular, tablet
> e desktop**, nas versões **Pet Móvel** e **Pet Shop** (com e sem taxi dog). Os mocks ficam em
> `docs/mocks/`, com a situação de cada tela e as perguntas abertas em `docs/telas.md`
> (§17.11.6). **Exceção: a tela do motorista do taxi dog é celular e tablet, sem desktop** —
> ela é usada dentro do veículo.

### 17.5 Custo

**Zero.** Django templates + HTMX sobre serviço que já existe, tudo em plano gratuito
(`custos.md` §0.4). Modelo: **Sonnet 5, `high`** — não é etapa de Opus.

### 17.6 Decisões de construção da C1 (infraestrutura das telas)

Base, login e filtros de apresentação. Nenhuma função nova na camada de serviço (§17.3).

- **`/` é o despacho por papel**, não uma página: `Membro` → agenda do dia, `PerfilCliente`
  → busca (Membro primeiro — dono de pet shop que também é tutor cai no painel). Sem
  nenhum vínculo: `is_staff` → Admin; o resto → **403**. A página de demonstração da E0
  saiu. Agenda exige `Membro` e busca exige `PerfilCliente` (`contas/acesso.py`) — a
  checagem é só de *vínculo*; isolamento entre empresas continua em `.para(membro)` (`docs/arch/seguranca-lgpd.md` §16.1).
- **Filtros em `nucleo/templatetags/apresentacao.py`**: `reais`, `preco_item`,
  `faixa_horario`. Estado que o banco garante impossível **levanta `ValueError`**, nunca
  vira texto (`architecture.md` §4.23): `COBRADO` a 0 centavos, `INCLUSO` com preço (a célula crua de
  `PrecoServico` — o filtro recebe o modo **efetivo**, `docs/arch/modelagem-dados.md` §3.4.9), `NAO_OFERECE`, valor
  negativo e datetime *naive*.
- **`FAIXA_HORARIO_MINUTOS = 10`** entra no registro de parâmetros (`architecture.md` §4.18). Hora sem zero
  à esquerda, como `hora_parede`: `9h00–9h10`, `23h55–0h05`.
- **`LANGUAGE_CODE = pt-br`**: sem isso o Admin e as mensagens de formulário do Django
  saem em inglês para o tutor.
- **Adiado, com o espaço reservado:** rate limit do login → **E7**; cadastro de cliente →
  fora da E3.5 (cliente, pet e endereço nascem no Admin).

### 17.7 Decisões de construção da C2 (tela de busca)

A tela chama `buscar_fornecedores` como está; nenhuma função nova na camada de serviço
(§17.3). Filtros por GET (`endereco`, `pet`, `servico` repetível), URL compartilhável.

- **Pet e endereço são sempre do tutor logado (`docs/arch/seguranca-lgpd.md` §16.1):** id de outro cliente ou que não é
  número é **404**, nunca "sem filtro". Sem `endereco`, vale o padrão (senão o primeiro).
- **Serviço fora do catálogo aplicável ao pet é descartado, não 404.** O catálogo é da
  plataforma (`servicos_aplicaveis`, §5.7), sem nada a isolar; e trocar de pet não pode deixar
  um serviço bloqueado marcado quebrando a tela. Sem pet, `servico` é ignorado.
- **Endereço sem região → "Ainda não atendemos esse endereço."** e a busca **não roda**
  (nem grava `BuscaSemResultado`): a plataforma não sabe, então não promete (`docs/arch/modelagem-dados.md` §3.8.2).
- **Próxima vaga sempre com dia da semana e data:** `terça, 13/10, 14h`. O horizonte é de 30
  dias, e "terça, 14h" sozinho seria lido como "esta terça". Filtro `proxima_vaga`, tabela
  fixa de dias (sem locale). Sem vaga: **"sem vaga aberta ainda"** — o móvel não sai da lista
  (`docs/arch/modelagem-dados.md` §3.5.5.8).
- **Preço só com pet e serviços**, direto do `preco_centavos` da composição. ✅ **Km, nota e
  *"Ordenar por"* (T-039, 14/12/2026):** *"~N km do seu bairro"* no Pet Shop, a nota com 10+ ou
  *"sem avaliações ainda"*, a ordem `Distância · Preço · Nota` com a opção desativada dizendo por
  quê, e *"Distância a partir de"* no formulário (`docs/arch/modelagem-dados.md` §3.8.6).
- **HTMX:** o formulário troca só `#resultados`; as caixas de serviço acompanham o pet por
  *out-of-band swap* (`hx-swap-oob`, atributo, sem JS). A mesma URL devolve página ou
  fragmento, então a resposta leva `Vary: HX-Request`, e `HX-History-Restore-Request` (o
  "voltar" do navegador) recebe a página inteira.
- **Link do card** vai para `/fornecedores/<uuid>/carrinho/` (placeholder da C3) levando a query
  efetiva. *O `uuid` público do `Fornecedor` (`architecture.md` §4.2), nunca a
  PK sequencial — a rota com a PK dá 404.* *(14/12/2026, T-081)* O mesmo vale para o pet, o
  endereço do tutor e a parada do Pet Móvel na busca, no carrinho e no horário: `?pet=`,
  `?endereco=`, `carrinho/pets/<uuid>/`, os campos dos formulários e os `id` do HTML levam o
  `uuid`; a PK dá 404. A sessão continua guardando a PK, do lado do servidor.
- **Adiado:** o "último pet pré-selecionado" de quem já é cliente (`docs/produto.md`) — precisa da
  última reserva, e reserva paga é E5.

### 17.8 E3.x6 — dados de demonstração (`seed_demo`)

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
  empresa real. *(A senha é uma só para todos os logins, e as empresas novas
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

**Cenário ampliado — fixo e móvel.** O seed só criava móveis, e fixo é 95–98% do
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
  MOVEL, nem Van em FIXO); nenhum agendamento com profissional que não atende (G134: quem só
  dirige); a unidade sem catálogo
  com a matriz de fato vazia; e o teto Σ vagas ≤ vans em toda parada futura, **pela mesma
  `conferir_teto` do produto** — não uma segunda cópia da desigualdade. Preço ≤ 0 **não** é
  conferido: o `CHECK preco_servico_preco_positivo` o impede no banco, e a invariante mora num
  lugar só (`architecture.md` §4.19). Qualquer falha é um `CommandError` com a lista, e a carga inteira é desfeita.
  O banco todo é conferido, não só o que a execução criou.
- **O fixo lotado.** O ocupante reserva, uma atrás da outra, todos os horários livres de
  *amanhã* no Banho & Cia (`horarios_livres_fixo` + `criar_reserva`, com teto de iterações) — o
  mesmo mecanismo da vaga lotada do móvel: reserva comum, em `AGUARDANDO_PAGAMENTO`. Os demais dias
  ficam livres. O endereço que a van usa agora é o do ocupante **na cidade da parada**.
- **Um pet do ocupante por fornecedor que ele ocupa** (Pipoca no Banho na Porta, Lola na Frota —
  SCS, Cacau no Banho & Cia): o mesmo pet nos três teria agendamentos sobrepostos amanhã, um
  cenário impossível. Um banco de dev populado antes desta mudança mantém a Pipoca nas reservas
  que já existiam — o seed não altera reserva existente.
- **`PoliticaCondicao` nunca fica sem linha** (`architecture.md` §4.9): o `Fornecedor.save()` já cria as três com
  `atende=False`. O seed liga as que o cenário pede **só quando cria o fornecedor nesta
  execução**; fornecedor que já existia **não é tocado**. "Estado padrão" e "o dono revogou" têm
  o mesmo valor (`atende=False`, 0 min), então o seed não tem como saber o que é dele e o que o
  dono mexeu.
- **CNPJ novo com dígito verificador válido** e determinístico. Troca consciente: a garantia de
  nunca colidir com empresa real passa a ser só *improvável* (raízes `999999xx`), o que é aceitável
  num banco de desenvolvimento que o comando recusa tocar fora de `DEBUG`.
- **Taxi dog por bairro** (`docs/arch/modelagem-dados.md` §3.8.3). O Banho & Cia declara
  `TAXI_DOG` em todos os bairros ativos de Santo André. As duas lojas com veículo ganham
  `deslocamento_medio_minutos` e `teto_tempo_fora_minutos` (`docs/arch/modelagem-dados.md` §3.5.4), sem os quais a antecedência
  mínima do taxi dog fica indefinida.
- **Raça ausente.** "São Bernardo" não está na tabela fechada de raças (`docs/arch/modelagem-dados.md` §3.3); o pet gigante do
  cenário é SRD de pelagem dupla declarada. Nenhuma raça foi criada.

**Cenário do teste do MVP — `--teste`.** O teste não oficial (`architecture.md` §6, 15/11)
ganha um cenário próprio, separado do de dev. Os dois convivem no mesmo banco. Detalhe e roteiro
por perfil e aparelho em `claude/testar-telas.md`. Continua sem função nova na camada de serviço,
sem migration e sem campo novo.

- **Flag própria, sozinha.** `--teste` cria só o Studio, o fixo inventado, os tutores e o admin.
  Com `--fixo` ou `--movel` dá `CommandError`. O ambiente de demonstração (T-005/T-043) roda só
  esse cenário, sem os casos de borda do cenário de dev na busca de Santo André.
- **Studio Pet Móvel: vaga de 60 min**.
  - **Paradas:** 3 vans, 3 vagas por parada, só em Santo André; seg–sex das 8h às 16h, sáb das 8h
    às 14h. Uma parada termina quando a próxima começa, então o teto nunca estoura.
  - **Tabela de preço e duração própria,** com multiplicadores mais suaves que os do cenário de
    dev: o banho cabe em todo porte; banho + tosa cabe no pequeno e passa da vaga do médio para
    cima (regra B, `docs/arch/concorrencia-agenda.md` §10.9).
  - **É dado de demonstração, não declaração do Studio:** o real entra pelo catálogo em lote
    (T-019).
- **Pet Shop Bom Pelo (demo), fixo com taxi dog.**
  - Tem veículo, motorista (quem dirige; desde a G134, o Paulo atende e dirige), deslocamento, teto e `TAXI_DOG` nos bairros de Santo André.
  - As reservas saem sem taxi dog (T-011).
- **Equipe como `OPERADOR`.** Banhista, motorista e equipe da van entram como `Membro` OPERADOR da
  unidade (`architecture.md` §6, 15/11). O `Profissional` continua sem `user` (`docs/arch/roadmap.md` §8.3).
- **Reservas dos próprios tutores, escolhidas pela data.**
  - O pet de cada horário sai de `data.toordinal()`, não da distância de hoje: num dia seguinte a
    escolha dos dias que já estavam na janela se repete.
  - A carga pula o pet que já tem agendamento naquele fornecedor naquele dia, **em qualquer
    status**: reserva cancelada pela tela não volta.
  - A carga também pula a parada sem vaga para todos: alguém pode ter reservado pela tela.
  - Os pets do Studio e os do fixo são grupos separados, então nenhum pet fica em dois lugares.
  - Tudo fica em `AGUARDANDO_PAGAMENTO`: o "Recebi o Pix" é da T-017.
- **`deslocamento_medio_minutos` em todo móvel** (L10).
  - Cada carga, nos dois cenários, preenche o campo **no banco inteiro**, só onde está nulo.
  - Valor declarado não é tocado.
  - Por quê: os móveis de um banco de dev carregado antes do campo ficariam sem ele.
  - O comentário e o `clean` do model continuam com a T-026 (`docs/arch/modelagem-dados.md` §3.5.4.5).

### 17.9 Decisões de construção da C3 (carrinho)

`/fornecedores/<uuid>/carrinho/` troca o placeholder da C2: um bloco por pet, preço de
`compor_atendimento`, caixa de observação (`catalogo-servicos.md` §6.2). Nenhuma função nova na
camada de serviço (§17.3), nenhum model, nenhuma migration.

- **Estado na sessão do Django, chave por fornecedor** (`carrinho:<uuid>` — o `uuid` público), em
  `agendamentos/carrinho.py` — camada HTTP, como `contas/acesso.py`. Guarda **ids** (pet, serviços)
  e a observação. **Toda leitura re-filtra:** pet que não é do tutor some (`docs/arch/seguranca-lgpd.md` §16.1, mesmo com sessão
  adulterada) e serviço que o fornecedor deixou de oferecer também. Rascunho do tutor, não dado:
  a reserva só nasce no checkout.
- **Busca → carrinho por redirect.** O link do card (`?pet=…&servico=…`) põe o pet no carrinho com
  os serviços do filtro e **redireciona para a URL limpa** — senão recarregar reaplicaria o filtro
  por cima do que o tutor mudou. Link sem serviço **não apaga** o que já estava marcado. O
  `endereco` da busca fica guardado na sessão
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
- ✅ **A linha *"↩ repetido do atendimento"* (§6.2) sai sem data** — §17.11.
  `ultima_observacao` devolve só o texto e vale **qualquer status, inclusive `EXPIRADO`** —
  "atendimento de 02/08" de uma reserva que nunca aconteceu seria texto falso. A caixa já vem
  preenchida, que é o que importa ao tutor.
- **Fora do recorte:** a escolha de horário é a C4 (§17.10) — `/fornecedores/<uuid>/horario/` só
  abre com o carrinho pronto.

### 17.10 Decisões de construção da C4 (escolha de horário)

`/fornecedores/<uuid>/horario/` troca o placeholder: as vagas do móvel por dia, em faixa, com o
multi-pet tudo-ou-nada (`docs/arch/concorrencia-agenda.md` §10.5). Só **lê** `vagas_livres_movel`, `janela_de_antecedencia` e
`cabe_na_vaga`, como estão — nenhuma função nova na camada de serviço (§17.3), nenhum model,
nenhuma migration. A montagem da grade mora em `agendamentos/horario.py`, camada HTTP como o
`carrinho.py`.

- **A grade é a do checkout.** Horário só aparece dentro de `janela_de_antecedencia()` (bordas
  inclusivas: 9h30 com o relógio em 9h) e com vaga **e** van livres; parada lotada não vira botão
  e dia sem horário não vira título. Dia como `quinta, 17/09` (filtro `dia`, que recusa
  `datetime`), horário sempre na faixa (`faixa_horario`). **Sem van, sem profissional.**
- **Multi-pet em paralelo, na mesma parada.** `disponiveis >= N` → um botão "para os N";
  `0 < disponiveis < N` → *"Cabe 1 dos 2 pets"* e um **`[Só Thor]`** por pet. Nunca agenda
  metade em silêncio. O botão
  segue a tabela do `marca-identidade.md` §5.2.1, pelo `Pet.sexo` (`docs/arch/modelagem-dados.md` §3.3) — "Só o Thor", "Só a Lulu"; sem sexo, "Só Mel"
  (G54). ✅ Com 3 pets e 2 lugares **também** só `[Só X]` — quem
  quer levar 2 de 3 tira um do carrinho e volta. Combinação na tela seria a busca do melhor
  arranjo (`docs/arch/roadmap.md` §8.9, step 2) entrando pela porta dos fundos. O arranjo sequencial entre paradas
  também é `docs/arch/roadmap.md` §8.9.
  ✅ **O que acontece depois de um `[Só X]`** (pendência 33 do `docs/telas.md`; mock
  `checkout-pix.html` S1–S11). O total é só dos pets reservados; os de fora **continuam no
  carrinho**, com serviços e observação.
  - **(a) "2 de 3" continua no step 2** (`docs/arch/roadmap.md` §8.9). Com 3 pets e um
    *"{hora} só {o pet}"*, a "Reserva criada" diz *"A Lulu e a Mel ficam fora desta reserva."* e
    tem **um botão só**, *"Agendar a Lulu e a Mel"*, que volta ao carrinho com as duas. Artigo de
    cada pet pelo sexo (`marca-identidade.md` §5.2.1, G54); sem sexo, sem artigo (*"Agendar Lulu
    e Mel"*).
  - **(b) Taxi dog:** cada reserva tem o seu e cobra pela regra de sempre (*"Incluso"* continua
    incluso), **sem desconto entre reservas** (observar no teste: G84). No confirmar, com taxi
    dog, uma linha: *"O taxi dog desta reserva leva só o Thor."* Pets de reservas diferentes podem
    cair na mesma viagem (quem monta é o dono; o sistema não impede). A pergunta P5 some na
    reserva de um pet só e volta na reserva seguinte se ela tiver 2+ pets.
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
    carrinho tem).
  - **(g) A M1 é por reserva** e fala só dos pets dela. Nada novo para o G2.
- **Endereço guardado na sessão junto do carrinho**, vindo do `?endereco=` do link da busca, e
  trocável por um seletor (GET, sem JS). Sempre do tutor (`docs/arch/seguranca-lgpd.md` §16.1): alheio ou não numérico é 404, e a
  leitura da sessão **re-filtra** — id adulterado cai no padrão do tutor. Sem região, fora da
  cidade que o fornecedor declara (`AtendimentoRegiao`), ou com serviço que **não cabe na vaga**
  (regra B): mensagem, sem horários.
- **A escolha** (parada, pets, endereço) vive na sessão e é **reconferida contra a grade a cada
  leitura** (`escolha_vigente`) — a parada pode ter lotado entre uma tela e outra (`docs/arch/concorrencia-agenda.md` §10.6). Cai
  quando o **conjunto de pets muda** (entrar ou sair pet) e quando o **endereço muda**; mudar só
  serviço ou observação não derruba. POST de parada de outro fornecedor, pet alheio ou fora do
  carrinho é 404 e **nada é guardado**; parada que não cabe mais os pets vira *"Esse horário não
  está mais disponível — escolha outro."*. POST → redirect (recarregar não reenvia).
- **"Revisar e confirmar"** leva a `/fornecedores/<uuid>/confirmar/`, **placeholder da C5**: só abre
  com carrinho pronto e escolha vigente.
- **Fixo:** *"Este pet shop ainda não recebe agendamento pelo Pet Hub."* — a mensagem é uma
  **dívida da E3.5** (G45), não uma decisão de produto: o fixo, o taxi dog e a
  distância em km são MVP (§17.11.4).
- **A constraint do banco manda na grade de teste:** `parada_movel_na_grade` só aceita horário em
  múltiplo de 30 min, então a borda de antecedência testável é 9h00 (fora) × 9h30 (dentro).
- **Para a C5:** `criar_reserva` reconfere tudo sob lock e levanta `HorarioIndisponivel` /
  `HorarioOcupado`, que viram a mensagem da grade. O que acontece com o pet que ficou de fora num
  `[Só Thor]`: ✅ continua no carrinho, e a "Reserva criada" oferece *"Agendar {o pet}"*
  (acima, itens a–g). E `IDOSO` é derivado na
  **data da parada** (R4): pode recusar no checkout o que o carrinho (que compõe em `hoje_parede()`)
  aceitou.

### 17.11 Telas validadas

O fluxo do tutor, validado tela a tela:

```
busca (com ou sem conta) → carrinho → escolher horário
  → carrinho com "Confirmar agendamento" → reserva em AGUARDANDO_PAGAMENTO, e para
```

**Para aí: pagamento é E5.** O botão segue `marca-identidade.md` §6.1 ("Escolher horário" →
"Confirmar agendamento", com o total acima e a linha do pagamento embaixo). A microcopy de cada
tela está em `marca-identidade.md` §6.6–§6.8 e §7.2.

> **Referência visual: `docs/mocks/`** — um HTML por tela (Tailwind v4, só com os tokens de
> `marca-identidade.md` §3.1), com a situação de cada uma em `docs/telas.md`. **São
> referência de aparência e de comportamento, não código para copiar**: a implementação é
> template Django + HTMX + Tailwind, e **a regra vive nos docs** — se o mock e o doc divergirem,
> o doc vence e o mock é corrigido.

#### 17.11.1 Busca

- **Sem cadastro:** o visitante vê os resultados e só entra na hora de agendar (`docs/arch/modelagem-dados.md` §3.8.7) —
  botões das cidades ativas + CEP; sem pet, sem preço.
- **Filtro de tipo** `Todos · Pet Shop · Pet Móvel · Oferece taxi dog`, só quando a região tem
  2 ou mais tipos. Nomes sempre "Pet Shop" e "Pet Móvel", nunca "loja".
- O cartão mostra o bairro. Preço só com pet **e** serviços.
- **Sem resultado, não afirmar o motivo.**
- Regra completa: `docs/arch/modelagem-dados.md` §3.8.6. Dado de taxi dog no resultado: **G57**.
- ✅ **"Ordenar por"
  `Distância · Preço · Nota`** e **"~N km do seu bairro"** no cartão do Pet Shop (`docs/telas.md`,
  pergunta 10 e pendências 10 e 12 · `busca.html` 1–3, 10, 11, 14–17 · `busca-tablet-desktop.html`
  B1–B5; regras em `docs/arch/modelagem-dados.md` §3.8.6, **T-039**). No tablet e no desktop o **cabeçalho mostra só a cidade**, e a origem da
  distância fica em **"Distância a partir de"** (o endereço do tutor, com *"Trocar"*). **Limite na
  busca por CEP (T-041):** uma linha, *"Muitas tentativas. Tente de novo em {minutos} min."*, no
  padrão do login; **os botões das cidades continuam funcionando**. O quadro de erro não
  esmaece a lista (AAA).

#### 17.11.2 Carrinho

- **Os serviços de um pet são sempre feitos em sequência**, no Pet Shop e no Pet Móvel — banho,
  depois tosa: é a duração somada do `docs/arch/modelagem-dados.md` §3.4.3, como já é.
- **"Simultâneo" é dois pets ao mesmo tempo, nunca dois serviços do mesmo pet.** No **Pet Shop**,
  só com dois recursos livres no horário — o sistema conta **profissionais**, não banheiras
  (capacidade física não é modelada, `docs/arch/modelagem-dados.md` §3.5.2). No **Pet Móvel**, só com **duas vans do mesmo
  fornecedor** livres no horário (duas vagas, `docs/arch/concorrencia-agenda.md` §10.5) — a reserva é de um fornecedor só, então
  nunca mistura vans de duas unidades da mesma empresa.
- **Serviço bloqueado ou indisponível aparece com o `motivo`, sem esmaecer** *(pendências 13 e 20)*: ícone e texto, sem
  opacidade. Motivo da plataforma: `AplicabilidadeServico.motivo`; do fornecedor: *"Esse lugar não
  faz para o perfil {do/da/de} {pet}"*. **"Nem aparece" vale só para o que não é oferecido em
  nenhum perfil** (`catalogo-servicos.md` §5, §5.7, §6.2). Não há leitura que devolva isso —
  **G53**, **T-037**.
- **O que não se pode colocar na reserva é texto, não controle desabilitado**. A
  navegação continua tocável mesmo sem conteúdo (ex.: dia sem vaga abre o dia e oferece o próximo
  com vaga). **O controle desativado fica só para ação que existe mas ainda não está liberada.**
- **"Repetir o último atendimento" sempre mostra o texto da última observação** para o tutor
  conferir, com a linha *"↩ Repetido do último atendimento. Confira antes de seguir."* —
  `ultima_observacao(pet)` devolve só o texto, sem data. Fecha o adiado do §17.9.
- **O artigo do pet vem do cadastro** ("do Thor", "da Lulu"); sem sexo, sem artigo ("de Mel").
  Rótulo curto: *"Subtotal · Mel"*. Tabela em `marca-identidade.md` §5.2.1 — **G54**.
- **O prazo de cancelamento sem custo aparece por pet, antes de pagar** — o cancelamento é por
  agendamento (`multiplos-pets.md` §3.5).
- **Taxi dog em linha própria na soma do total** — por reserva, não por pet; incluso aparece
  *"Incluso"* (`docs/arch/modelagem-dados.md` §3.5.4). **Endereço fora do bairro atendido:** o carrinho mostra o estado
  correspondente (`docs/arch/modelagem-dados.md` §3.5.4.4).
- **Endereço do atendimento** — só quando o atendimento precisa (Pet Móvel ou
  taxi dog): escolhe um endereço salvo ou *"Adicionar endereço"* por CEP (ViaCEP), com *"Salvar como:
  Casa · Trabalho · Outro"*. **Vários endereços salvos já no MVP** — o modelo já aceita vários
  por tutor, e a reserva continua guardando o snapshot (`docs/arch/modelagem-dados.md` §3.6.10). *"Usar minha localização"*
  para sugerir o endereço é **step 2** (serviço pago de geocodificação reversa), e mesmo lá **a
  coordenada só preenche o formulário e é descartada** (`docs/arch/seguranca-lgpd.md` §16.3). → **T-062**.
  - *Telas* (`docs/telas.md`, pendência 7 e pergunta 11 · `carrinho.html`
    12–17, `carrinho-tablet-desktop.html` C5–C8): o bloco escolhe um endereço salvo ou usa
    *"Adicionar endereço"* pelo CEP *(nome único, `marca-identidade.md` §7.5)* — número com *"Sem número? Use S/N."* (`docs/arch/modelagem-dados.md` §3.8.4), complemento
    opcional, *"Salvar como: Casa · Trabalho · Outro"*, e *"Outro"* pede *"Nome do endereço"*.
  - **Endereço fora da cidade do Pet Móvel ou dos bairros do taxi dog aparece como
    linha de texto, com o motivo** — nunca some *(regra acima)*: *"Fora da
    área. Esse lugar não atende {região}."* ({região} no nível declarado, §17.11.19 item 10). Com
    taxi dog, o texto é o da L21 e *"Eu levo até a loja"* continua disponível (T-011, T-037).
    **Sem nenhum endereço na área, a opção do taxi dog aparece desativada** — o padrão de
    ação desativada do `marca-identidade.md` §7.5 (cadeado, borda tracejada, nunca esmaecer) —,
    com esse texto embaixo e *"Adicionar endereço"* como saída: para finalizar, o tutor preenche o
    endereço onde quer o atendimento *(decisão de 10/12/2026)*.
  - **Primeira reserva sem endereço:** o botão fica desativado, com *"Falta o endereço do
    atendimento."*.
  - O carrinho **pré-seleciona o endereço padrão**; sem padrão (`docs/arch/modelagem-dados.md` §3.8.4), não pré-seleciona
    nenhum e o tutor escolhe. Escolher outro **não muda o padrão**.

#### 17.11.3 Escolher horário

- **O horário aparece como faixa de ~10 min** (`architecture.md` §4.18).
- **Faixa de dias rolável; o dia escolhido fica sempre visível.**
- **Dias sem vaga aparecem apagados, nunca somem** — o tutor entende a rotina da van. Tocar num
  dia apagado não explica o porquê (o sistema só sabe que não há vaga) e leva ao próximo dia com
  vaga.
- **Dois pets: em sequência primeiro, com o selo "Mais comum".** "Ao mesmo tempo" só aparece
  quando há dois recursos no horário — duas vans no Pet Móvel, dois profissionais no Pet Shop
  (§17.11.2).

#### 17.11.4 O que vai ao ar

**Não há ondas: tudo abaixo é MVP.**

| | |
|---|---|
| **O que vai ao ar primeiro** | **o MVP inteiro**, como **teste não oficial** (Studio Pet Móvel + Pet Shop fixo de colegas + demo fictícia) |
| **Pet Móvel, Pet Shop e taxi dog** | **MVP** — o taxi dog em `docs/arch/modelagem-dados.md` §3.5.4 |
| **Distância em km, ordenação, nota na busca, G21** | **MVP** — T-038, T-039 · geolocalização do navegador é **step 2** (`docs/arch/modelagem-dados.md` §3.8.6) |
| **Curadoria de bairro (G55) · taxi dog por bairro** | **MVP** — T-009, T-011, T-012 · área por bairro em `docs/arch/modelagem-dados.md` §3.8.3, `notificacoes.md` §5.8 |
| **Lançamento oficial** | depois da lista *"Antes do oficial"* (`docs/status.md` §11) |

G45, G47 e G50 têm o gatilho **antes do piloto**. O `guarda-de-escopo` lê esta seção
(`architecture.md` §12.2).

#### 17.11.5 Agenda do dia do pet shop

- **Na E3.5 o painel tem só a agenda.** O dono tem **"Recebi o Pix"** e **"Cancelar por falta
  de pagamento"**; o resto da agenda é leitura.
- **Atualiza sozinha a cada 60 s.** Se a atualização falhar, a agenda mostra o aviso **"Sem
  conexão desde {hora}…"** — nunca a agenda velha como se fosse a atual (`architecture.md` §4.23.1, caso 8).
  Texto completo em `marca-identidade.md` §7.2.
- **Status com ícone e palavra** (`marca-identidade.md` §4, §7.2). Confirmação, sobre os três
  estados que já existem (`docs/arch/modelagem-dados.md` §3.7.1, `notificacoes.md` §2.3):

  | `confirmacao` | Rótulo | Significa |
  |---|---|---|
  | `CONFIRMADO` | **Confirmado** | o cliente respondeu que vai |
  | `AGUARDANDO` | **Não confirmado** | o lembrete foi enviado e o prazo para responder ainda não acabou |
  | `NAO_RESPONDEU` | **Sem resposta** | o prazo acabou e o cliente não respondeu |

  Outros: **Pagamento pendente** · **Livre** · **↳ continua**. Todos seguem a regra de uma ou
  duas palavras do balcão, **sem exceção** (`marca-identidade.md` §5.2).
- **Pix com prazo** *(`docs/telas.md`, pergunta 12 · `agenda-do-dia.html`)*:
  o cartão pendente do **dono** mostra *"Pix de R$ X ainda não confirmado · expira às {hora}"*,
  com *"Recebi o Pix"* e *"Cancelar por falta de pagamento"*; **ao expirar, o cartão sai da
  agenda** e o horário volta a *"Livre"* (`docs/arch/modelagem-dados.md` §3.7.3). O `OPERADOR` segue vendo só o selo e *"Ligar"*
  (`docs/arch/seguranca-lgpd.md` §16.2).
- **Selo "1ª vez" só para cliente novo _neste pet shop_.** Quem já foi atendido **por este pet
  shop** não recebe selo; atendimento em outro pet shop da plataforma não conta. **O cartão não
  mostra o horário em que o agendamento foi feito.** É a contrapartida do N3
  (`notificacoes.md` §9.1) — risco no **G56**.
- **Layouts:** tablet de 1024 px **organizado por van** (Pet Móvel) · celular de 390 px · Pet
  Shop **organizado por profissional**. Detalhe em §17.11.12.

#### 17.11.6 Mocks e regra de trabalho das telas

- **Mocks em `docs/mocks/`**, um HTML por tela. Referência, não código (topo da §17.11).
- **A lista das telas, com a etapa e a situação de cada uma, está em `docs/telas.md`.**
- **Toda tela em celular, tablet e desktop**, nas versões Pet Móvel e Pet Shop (com e sem taxi
  dog) — §17.4. **Exceção: a tela do motorista do taxi dog, só celular e tablet.** E o
  **Painel da equipe**, só desktop e tablet, porque é interno (§17.11.18).
- **Fora dos mocks por enquanto:** pagamento, confirmação pós-pagamento, cartão salvo e extrato
  (dependem do gateway, `docs/arch/roadmap.md` §9.3).

#### 17.11.7 Página do pet shop e avaliação

- **Não há página própria do pet shop.** Da busca o tutor vai direto ao **carrinho**, que traz no
  topo o **nome, o tipo** ("Pet Shop" · "Pet Móvel") **e o endereço** — no Pet Móvel, a cidade
  atendida, porque ele não tem endereço para o cliente ir.
- **A avaliação do pet shop é coletada no MVP** (*"Avaliar"* em Meus agendamentos,
  §17.11.16). **A nota só aparece com 10 ou mais avaliações, sempre com a quantidade**
  (`cancelamentos.md` §8.1, C10); a nota **na busca** e a ordenação por ela ✅ entraram com a
  T-039 (§17.11.4). É o *"coletar agora, exibir depois"*.

#### 17.11.8 Conta do tutor

- **Criar conta:** nome, celular com WhatsApp, e-mail e senha — **os quatro obrigatórios**. **Sem
  endereço** (nasce na primeira reserva que precisa dele, `docs/arch/modelagem-dados.md` §3.6.10) e **sem CPF** (se o gateway
  exigir, entra na E5, `docs/arch/roadmap.md` §9.3).
- **Celular e e-mail únicos. Uma conta por celular, sem exceção** — o celular é o canal inteiro do
  motor de notificação (`PerfilCliente.telefone`, `docs/arch/modelagem-dados.md` §3.1).
- **Entrar:** *"Celular ou e-mail"* + senha. **Recuperação por e-mail.** Código pelo WhatsApp é
  **step 2**. Rate limit no `docs/arch/seguranca-lgpd.md` §16.6.
- **O link de recuperação vale 1 hora e funciona uma vez só** —
  `PASSWORD_RESET_TIMEOUT = 3600`, no lugar dos 3 dias do padrão. Depois de 1 hora, a tela diz
  *"link expirado"*; link já usado não troca a senha de novo (`docs/arch/seguranca-lgpd.md` §16.6). → **T-014**.
- **Recuperação de senha — telas** *(`docs/telas.md`, pendência 8 ·
  `conta-tutor.html` 10–15, `conta-tutor-tablet-desktop.html` K7–K11)*: pedir o link (e-mail) ·
  *"Confira seu e-mail"* · senha nova (um campo, com *"mostrar"*) · *"Este link não vale mais"*
  (vencido, já usado ou adulterado: a mesma saída) · o e-mail. **Nenhuma tela revela se o e-mail
  tem conta** (*"Se houver uma conta com {e-mail}, mandamos um link…"*). **Depois de salvar, o
  tutor entra de novo** com a senha nova — o padrão do Django não entra sozinho. O e-mail:
  assunto *"Crie uma senha nova na {BRAND.name}"*, só o primeiro nome, um botão *"Criar senha
  nova"* e *"O link vale por 1 hora e só funciona uma vez."* Textos em `marca-identidade.md`
  §6.9.
- **Fluxo:** a busca não pede conta (`docs/arch/modelagem-dados.md` §3.8.7); ao cadastrar o pet ou agendar, o tutor entra ou cria
  a conta e segue para o cadastro do pet, com *"Seu carrinho no {pet shop} continua guardado."*
  — **a sessão preserva busca e carrinho**.
- **Minha conta:** dados editáveis, lista de pets, *"Cadastrar pet"*, *"Sair"*. **Exclusão**
  (anonimiza, `docs/arch/seguranca-lgpd.md` §16.4) **antes do oficial** *(`architecture.md` §6 — T-042)*.
  → **T-086** *(10/12/2026, decisões da Thábata no fechamento da E3.5 — `docs/status.md` §13, A23)*:
  - **Em `/conta/`**, na ordem do quadro 5: **Meus dados** (nome, celular com WhatsApp,
    e-mail, senha — **cada um na própria tela**), **Meus endereços** (a lista que vivia em
    `/conta/enderecos/`, que agora leva a Minha conta), **Meus pets** (*"{raça} · {peso} kg · pelo
    {pelagem}"*, que abre o *"Editar pet"*), *"Cadastrar pet"* e, no fim, *"Sair"*. Tablet: uma
    coluna; desktop: dados e endereços à esquerda, pets à direita (K12, K3).
  - **Trocar e-mail, celular ou senha pede a senha atual**; o nome, não. O valor novo **vale na
    hora**, com a unicidade e as mensagens da T-014 (*"Este celular já tem conta."*, *"Este e-mail
    já tem conta."*). **A senha é conferida antes da unicidade:** sem ela, a tela nunca diz se o
    celular ou o e-mail tem conta. Trocar a senha mantém a sessão de quem trocou e derruba as
    outras; trocar o e-mail invalida o link de recuperação já pedido. **Confirmar o e-mail novo
    por link, e avisar o antigo da troca, é antes do oficial — G114.** Regra em
    `docs/arch/seguranca-lgpd.md` §16.6.
  - **"Editar pet"** é o **mesmo formulário do cadastro** (§17.11.9), já preenchido, com o título
    *"Editar {pet}"* e *"Salvar alterações"*; salvo, volta a Minha conta. As reservas não mudam
    (snapshot, `docs/arch/modelagem-dados.md` §3.6.2). *"Informar que o {pet} faleceu"*, no fim
    dele, é da **T-063**.
  - **A navegação do tutor:** o cabeçalho do tutor logado, **nos três tamanhos**, tem os links
    de texto **"Buscar" · "Agendamentos" · "Minha conta"**, e *"Sair"* sai do cabeçalho para o fim
    de Minha conta. O visitante continua com *"Buscar"* e *"Entrar"*; quem é do pet shop, na busca,
    com *"Buscar"* e *"Sair"*; o painel, com *"Sair"* (a navegação do dono é a T-075). Decisão
    registrada sem mock novo.
- **Endereços**: Minha conta lista os endereços salvos, com apelido (*Casa ·
  Trabalho · Outro*), para editar e apagar — apagar não mexe em reserva passada (snapshot,
  `docs/arch/modelagem-dados.md` §3.6.10). **Vários salvos já no MVP**; *"usar minha localização"* é step 2 (§17.11.2). →
  **T-062**.
  - **Adicionar e padrão**: Minha conta tem *"Adicionar endereço"* — o **mesmo
    formulário do carrinho** — e *"Usar como padrão"* em cada endereço. **O primeiro endereço
    salvo vira o padrão.**
  - **Apagar o padrão:** se sobra **um** endereço, ele vira o padrão; se sobram **dois ou
    mais**, fica **sem padrão**, e o carrinho pede para escolher.
  - **Escolher outro endereço no carrinho não muda o padrão** — vale só para aquela reserva.
  - *Telas* (`docs/telas.md`, pendência 7 e pergunta 11 · `conta-tutor.html`
    5–9, `conta-tutor-tablet-desktop.html` K3–K6): editar e adicionar usam o **mesmo formulário
    do carrinho** (§17.11.2); com dois ou mais restantes depois de apagar o padrão, **o próximo
    carrinho que precisar de endereço não pré-seleciona nenhum** — endereço errado leva a van ou
    o motorista à casa errada, e o sistema não palpita.
- **Pet que faleceu** *(pergunta 13, pendência 11 · `conta-tutor.html` 16–21,
  `conta-tutor-tablet-desktop.html` K16–K19)*: a opção fica no **fim de "Editar pet"**
  (*"Informar que o {pet} faleceu"*); confirmado, o pet vai para **"Histórico"**, no fim de Minha
  conta, com **"Desfazer"**. Regra em `docs/arch/modelagem-dados.md` §3.3; textos em `marca-identidade.md` §6.9. → **T-063**.
- **Política de privacidade e termos de uso:** **páginas provisórias antes do piloto; validação
  jurídica antes do oficial (G60)** *(§17.11.21)*.
- Textos em `marca-identidade.md` §6.9. **Impacto no código** — auth por celular ou e-mail,
  unicidade, rate limit, reset por e-mail, sessão que preserva busca e carrinho: **L24**
  (`docs/status.md` §10).

#### 17.11.9 Cadastro do pet

Modelo em `docs/arch/modelagem-dados.md` §3.3 — **sem campo novo**.

- **Uma página, três blocos:** **Perfil** (espécie, nome, sexo, raça) · **Tamanho e pelo** (peso,
  pelagem) · **Cuidados** (nascimento, bravo, necessidades especiais, saúde, castrado,
  acostumado com banho, observações permanentes).
- **Obrigatórios:** nome, espécie, raça, peso, pelagem, nascimento, e **bravo** e **necessidades
  especiais** com Sim/Não **sem pré-marcação** — resposta não dada é resposta faltando, nunca um
  "Não" que o tutor não escolheu. **Opcionais:** sexo, castrado, acostumado, saúde, observações.
- **Nascimento por mês e ano**, aceitando aproximação; grava o **dia 1** em `data_nascimento`.
- **Porte calculado embaixo do peso**, com a faixa, e o aviso de que o pet shop confere o peso
  (`docs/produto.md`, "O peso é conferido no atendimento").
- **Pelagem sugerida pela raça** (selo *"Pela raça"*), corrigível; **SRD sem sugestão**; exemplos
  de raças em cada opção; **gato só Curto e Longo** (`catalogo-servicos.md`).
- **Erro:** botão sempre ativo; *"Faltam {n} respostas."*, campo a campo. **Salvo:** volta à busca
  com o pet escolhido — *"{Pet} cadastrado. Os preços já são para ele."*
- Textos em `marca-identidade.md` §6.10.

#### 17.11.10 Vagas (Pet Móvel) e Horários (Pet Shop) — E4

- **Pet Móvel, "Vagas":** abas **Roteiro** (horário · cidade · vagas · van opcional, `docs/arch/modelagem-dados.md` §3.5.5.2) e
  **Próximas semanas** (vagas concretas, *"2 de 3 com cliente"*, selo *"Só nesta semana"*,
  *"Vagas abertas até {data}"*).
- **Pet Shop, "Horários":** abas **Horário da loja** (intervalos por dia, ou *"Fechado"*; *"3
  profissionais atendem · até 3 clientes ao mesmo tempo"* — a capacidade é derivada, `docs/arch/concorrencia-agenda.md` §10.8 D2) e
  **Próximas semanas** (fechar o dia todo ou alguns horários, com motivo que **só o dono vê**).
  **Horário por profissional segue pelo Admin** (`docs/arch/concorrencia-agenda.md` §10.8 D2, `docs/arch/roadmap.md` §8.12).
- ✅ **Fechar a agenda de uma pessoa num dia** *(13/12/2026, T-091 — G134)*: a folha *"Fechar"*
  de *"Mudar só neste dia"* ganha **"De quem"** — *"A loja inteira"* (o padrão) ou cada pessoa
  que atende, por ordem de cadastro; com uma pessoa só, a pergunta não aparece. É como o dono
  tira do banho quem vai dirigir o taxi dog naquele horário. Fecha só a agenda dela (o
  `Bloqueio` com profissional, §10.8 D2), e só os clientes **dela** contam como *"com cliente"*:
  *"Às 10h Rafael tem cliente agendado (Thor). Feche só os horários livres, ou passe o banho para
  outra pessoa na agenda do dia."* — sem *"Fechar com os clientes"*, que é da loja inteira.
  Depois de fechar: *"Agenda de {nome} fechada em {data}. A loja segue com os outros."*; nas
  próximas semanas o dia mostra *"{nome} · fechado das 8h às 9h"*. O fechamento **recorrente**
  por pessoa (toda segunda das 8h às 9h) continua no horário por profissional do Admin
  (`architecture.md` G144). ✅ *(Thábata, 14/12/2026)* Desenhada na pendência 40
  (`vagas-e-horarios.html` P7, D6); o que a tela construída ainda não segue é a **T-094**.
- ✅ **A capacidade do Pet Shop cai nos horários de viagem** *(G134)*: quem atende e dirige sai
  da grade na janela da viagem dele (`docs/arch/concorrencia-agenda.md` §10.8 D2). O *"3
  profissionais atendem · até 3 clientes ao mesmo tempo"* da aba *"Horário da loja"* continua
  contando a equipe. ✅ *(Thábata, 14/12/2026, pendência 40)* **A queda aparece em cada dia
  com viagem**: *"{nome} dirige o taxi dog das {início} às {fim} · até {n} clientes nesse
  horário"*, com o {n} da mesma conta da grade (`vagas-e-horarios.html` P8, D6). Na agenda e na
  fila do dia, a coluna de quem também dirige mostra *"No taxi dog"* na janela da viagem, e não
  *"Livre"* (`agenda-do-dia.html` S6–S8, `fila-do-dia.html` F23, F24). A construção é a
  **T-094**.
- **Editar o padrão vale na hora** para as semanas já geradas **onde não há reserva**. **Exceção
  de um dia** (feriado, folga, vaga extra) **só onde não há reserva**. **Com cliente, só muda o nº
  de vagas** (`docs/arch/modelagem-dados.md` §3.5.5.9) — mudar o resto que atinge cliente é o pedido de remarcação (§17.11.11).
- **Teto** (`docs/arch/modelagem-dados.md` §3.5.5.6): *"Você tem 3 vans, e está abrindo 4 horários às 15h."* + a linha com que
  colidiu. **Sem van cadastrada:** *"Cadastre suas vans primeiro"*.
- **Pet Shop, fechar horário que pega cliente:** *"Às 15h tem cliente agendado (Thor). Feche só os
  horários livres, ou cancele com o cliente pelo agendamento."* — "agenda livre, reserva travada"
  (`docs/arch/modelagem-dados.md` §3.5.3, `docs/arch/concorrencia-agenda.md` §10.9 E).
- **O alerta de horizonte curto é da plataforma** (`docs/arch/hospedagem.md` §13.5, `architecture.md` §4.23.1 caso 4), não do dono; ele vê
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
  de pé. Selo novo na agenda: **"Remarcação pedida"**. Template com botões → **G2**. ✅ **G61:**
  origem própria `MUDANCA_AGENDA_FORNECEDOR` (`docs/arch/modelagem-dados.md` §3.7.4) — estorno integral, fora da
  confiabilidade do fornecedor, separada nos relatórios; remarcar **não consome** as 2 remarcações
  tardias.
- ✅ **Como foi construído (T-024, 11/12/2026; decisões da Thábata):** o pedido é a tabela
  `PedidoRemarcacao` (`docs/arch/modelagem-dados.md` §3.5.5.5); no Pet Móvel a parada com cliente
  fica de pé **só para quem já está** (sai da venda, fecha quando esvazia); **"Só por um período"
  no Pet Shop só fecha horas** — `Bloqueio` por profissional em volta de quem está agendado, e o
  buraco dele fecha quando ele sai; **abrir hora nova por um período é step 2** (a tela recusa
  com a mensagem). Depois de remarcar pelo pedido, **nenhuma mensagem nova** (G125 (a), T-033).
  Sugestões: a mesma hora do dia, nas datas mais perto, uma por dia, dentro da janela de
  antecedência. *"Ver outros horários"* abre uma **lista** de horários parecidos na própria
  página, não a tela de horário do carrinho — **G129 (e)**. Origem: ator CLIENTE, origem
  `MUDANCA_AGENDA_FORNECEDOR`; o painel da equipe a mostra como *"por mudança na agenda do pet
  shop"*.
- ✅ **O cancelar do pedido diz quem fica e por quê** *(19/12/2026, Thábata, T-095 —
  `cancelamentos.md` §5.5)*: saem só os pets que o cancelamento do tutor cancelaria. A
  confirmação tem no título só quem sai (*"Cancelar o atendimento da Mel?"*), uma linha por pet
  que fica (*"O Thor fica: já chegou ao pet shop."* · *"o atendimento já começou."* · *"já está
  numa viagem do taxi dog."* · *"o horário já passou."*), o *"O {pet shop} devolve pelo Pix R$ X"*
  de quem sai (o taxi dog segue com quem fica) e, antes do Pix, nenhum valor (como o C4). O toque
  leva o número da tela (§4.18). **Sem pet que possa sair**, no lugar do botão: *"Não dá para
  cancelar: o Thor já chegou ao pet shop."* (*"…: o atendimento do Thor já começou."* · *"…: o
  Thor já está numa viagem do taxi dog. Para cancelar, fale com o pet shop."*). Toda lista de
  horários (o remarcar, as sugestões, o pedido, o *"Fechar o dia"*) deixa de fora o horário em que
  o pet já tem outro agendamento; o toque num horário assim volta com *"{pet} já tem um
  agendamento às {hora} nesse dia."* (A104).

#### 17.11.12 Agenda do dia e fila do dia — E3.5 (leitura) · E4 (ações)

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
  {hora}"* quando a fila desliza (`architecture.md` §4.17, `docs/arch/modelagem-dados.md` §3.6.9); **aviso de 1h de atraso** (C8); *"Não
  compareceu"* **só após o fim do bloco + 15 min, até o fim do dia** (`cancelamentos.md` §4.1,
  `architecture.md` §4.2) — a devolução do resto do Pix vai para o cartão *"Devolver pelo Pix"*
  do dono, em até 24 horas da declaração (§17.11.19 item 23a, `fila-do-dia.html` F3); **remanejar** van ou profissional pelo menu *"…"* (só os livres —
  ✅ *(G134)* "livre" é **sem banho e sem viagem do taxi dog** no horário; registra *"Previsto ·
  Foi"*, `docs/arch/concorrencia-agenda.md` §10.10 item 4); *"Trânsito pesado hoje"* e *"Vai atrasar no trajeto?"* (+15/+30/+45,
  `notificacoes.md` §6.4). ✅ *(13/12/2026, G134)* **Livre**, para o profissional, é sem
  atendimento **e sem viagem de taxi dog** no horário: a função não é exclusiva, e quem também
  dirige não recebe banho durante a viagem (`docs/arch/concorrencia-agenda.md` §10.2).
- ✅ **Equipe da van no dia — só Pet Móvel** *(13/12/2026, Thábata · `docs/telas.md`, pendência
  37 · `fila-do-dia.html` F12–F22 · T-090)*:
  - **no topo da fila de cada van, quem dirige e quem dá banho e tosa** — a mesma pessoa ou duas
    (a função não é exclusiva, `architecture.md` G134), tiradas da seção *"Equipe"* de Dados do
    pet shop (`dados-do-pet-shop.html` 2, T1): em *"Quem dirige"* quem tem `DIRIGE`, em *"Quem dá
    banho e tosa"* quem tem `ATENDE`; só pessoas ativas. *"Na Van 2 hoje"* **é aviso, não trava**;
  - **a equipe é quem estava na van, não o login**: nenhum campo pede quem está operando, e a
    tela continua sem personalizar (pendência 6);
  - **van sem equipe:** aviso no topo, com ícone e palavra, e *"Mesma equipe"* oferece a última
    em um toque — o sistema não copia sozinho (`architecture.md` §4.21, §4.23). **O aviso não
    trava nada**: o atendimento concluído sem equipe fica *"Equipe não informada"* até alguém
    informar;
  - **a troca no meio do dia vale a partir de um atendimento, não do relógio** (*"A partir do
    Thor · 14h"*), com *"Como fica"* antes de salvar (§4.20); não muda agenda, previsão nem
    mensagem ao tutor — é registro;
  - **o atendimento concluído mostra quem atendeu e quem dirigiu** (*"Atendeu e dirigiu: Paula"*
    · *"Atendeu: Caio · Dirigiu: Rui"*), e a conclusão mostra a equipe que vai ficar registrada,
    com *"Não foi essa equipe? Trocar"*;
  - **corrigir um dia passado:** dono **e** operador, sem regra nova de permissão; a correção
    fica no log com autor, hora e a equipe anterior, e o cartão diz que foi corrigido;
  - **no Pet Shop nada muda:** quem atendeu é o profissional do agendamento, e no taxi dog, o
    motorista da viagem.
  - ✅ **Como foi construído (T-090, 15/12/2026):** `EquipeVan`, uma declaração por troca,
    append-only (`docs/arch/modelagem-dados.md` §3.5.5.11); a folha é a mesma para informar, trocar
    e corrigir (`POST /painel/agenda/vans/<uuid>/equipe/`), e o *"Como fica"* é montado no
    aparelho. A equipe aparece **até o dia de hoje** — dia futuro não tem equipe nem folha.
    *"Mesma equipe"* só é oferecida quando as duas pessoas seguem ativas e com a função.
- ✅ **Sem personalizar pela pessoa logada** *(`docs/telas.md`, pendência 6 ·
  `fila-do-dia.html` F1, F3, F4, F7, F9, F11)*: o login é o `OPERADOR` da empresa (`architecture.md` §6, linha de
  15/11; `docs/arch/roadmap.md` §8.3). **Van e profissional são filtros guardados no aparelho**, como na agenda v3; o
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
  `multiplos-pets.md` §3.2.2); **nada é bloqueado** (`architecture.md` §4.19); capacidade em pets (`docs/arch/modelagem-dados.md` §3.5.4.1).
  ⚠️ **A exceção** *(13/12/2026, G134 — T-091)*: **o motorista que tem banho na janela é
  recusado**, como o motorista ou o veículo em duas viagens — é uma pessoa em dois lugares, não
  julgamento de composição. Vale ao montar e no *"Trocar motorista ou veículo"*: *"Rafael tem
  banho marcado das 14h às 15h. Escolha outro motorista, ou passe o banho para outra pessoa na
  agenda do dia."* (`docs/arch/concorrencia-agenda.md` §10.2). ✅ *(Thábata, 14/12/2026,
  pendência 40)* **A lista oferece só quem é aceito** (§4.18). A janela vem antes do veículo e
  do motorista, e quem tem banho ou outra viagem na janela fica em *"Ocupados das {início} às
  {fim}"*, com o motivo e sem caixa. A recusa acima continua para a lista velha
  (`taxi-dog.html` X16–X19). A construção é a **T-094**.
- **Motorista:** paradas em ordem; *"A caminho"* (dispara o *"desça com o pet"* **só para os pets
  da viagem**, `notificacoes.md` §5.2) → *"Cheguei"* → *"Com o pet"* (ida) / *"Entregue"* (volta);
  **horários reais gravados** (`docs/arch/modelagem-dados.md` §3.7.7); *"Vai atrasar no trajeto?"*.
  ✅ *(Thábata, 12/12/2026, Dúvida 1 da T-031)* No taxi dog, o *"Vai atrasar no trajeto?"*
  (+15/+30/+45) **só registra e mostra ao pet shop**, no cartão da viagem da montagem — **sem
  mensagem ao tutor**, e nada muda na janela, no *"desça"* nem na previsão de retorno. A régua
  do N5 é só do Pet Móvel. **Celular e tablet, sem
  desktop** — exceção à regra de três tamanhos (§17.4).
- **Tolerância de espera: 15 min** — vale também para a van do Pet Móvel
  (`notificacoes.md` §8, N2).
- **Tutor não desceu na busca / ninguém em casa na entrega** (`notificacoes.md` §5.12, N12): o
  motorista segue a rota, o pet shop é avisado para falar com o tutor, e o tutor é notificado em
  cada passo. Na entrega, o motorista **volta depois**. ⚠️ **O não comparecimento continua no
  prazo do `cancelamentos.md` §4.1** — fim do bloco + 15 min —, também no taxi dog.
- **Busca não realizada — G63** (`cancelamentos.md` §4.4): o pet shop só marca com prova
  (`CHEGOU`, *"desça"* enviada, tentativa de contato registrada, tolerância vencida) e com motivo;
  **a reserva não é cancelada na hora** — o tutor tem 15 min para responder e escolhe entre
  remarcar sem taxi dog, remarcar com taxi dog (reserva nova) ou não comparecer pela regra de
  sempre. Voltar é opção do pet shop; levar à loja não é oferecido.
  **Telas:** `taxi-dog.html` **X5, X6, X8, X9, X11** — cartão da busca por
  estados, as 4 provas, *"Problema nosso"* separado, **sem "Remarcar"/"Cancelar" do pet shop** — e
  `tutor-agendamentos.html` **I1–I3** — as opções do tutor; *"Pode voltar"* é **pedido**, e o pet
  shop pode não conseguir voltar.
- **P5:** a pergunta da volta aparece no carrinho e a preferência na montagem das viagens (G58).
- Templates novos desses avisos → **G2**.
- ✅ **Sem personalizar pela pessoa logada** *(`docs/telas.md`, pendência 6 ·
  `taxi-dog.html` X4, X5, X10, X13–X15)*:
  - **Motorista:** a tela abre na **lista das viagens do dia** (carro, placa, motorista escalado)
    e **quem está com o aparelho escolhe a viagem**; o aparelho guarda a escolha, e o cabeçalho da
    viagem em curso tem **"Trocar viagem"**. Sem viagem montada: *"Nenhuma viagem montada para
    hoje"*, com *"Atualizar"*. O aviso diz *"este carro recebe um chamado"*, nunca *"você"*.
  - **Painel do dono:** o nome do tutor **sem artigo e sem gênero** (*"Ligar para Carla"*,
    *"Aviso enviado a Carla"*, *"Tata escolheu"*), pela regra do `marca-identidade.md`
    §7.2; a devolução do *"Problema nosso"* é **pelo pet shop, pelo Pix, em até 24 horas**;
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
- **"O que atendo":** espécies, portes, condições (atende ou não + minutos a mais, `docs/arch/modelagem-dados.md` §3.3), regiões,
  **taxi dog em três estados com os bairros** (`docs/arch/modelagem-dados.md` §3.5.4, §3.8.3), **teto de tempo fora** (min, N8) e
  **deslocamento médio** (`docs/arch/modelagem-dados.md` §3.5.4.5).

#### 17.11.15 Resultado do mês — MVP

- **Pet Móvel:** por van, **"Margem da van"** (decide se a van se paga) **separada** do
  **"Resultado com rateio"** (só fecha o total), + lucro do mês (`docs/arch/modelagem-dados.md` §3.9.5, `architecture.md` §4.20).
- **Pet Shop:** resultado da **loja inteira**; taxi dog em linha própria se houver custo lançado,
  sem corte próprio. **Corte por funcionário: step 2** (`docs/arch/modelagem-dados.md` §3.9.6).
- **Só o dono vê** (`docs/arch/seguranca-lgpd.md` §16.2). Custos lançados
  **pelo dono, numa tela própria, nos três tamanhos** *(`docs/arch/modelagem-dados.md` §3.9.4,
  §3.9.6; pendência 27)*; linha própria **"Custos sem divisão"** (`docs/arch/modelagem-dados.md` §3.9.5). → **T-036**.

#### 17.11.16 Telas finais do tutor

Regras em `cancelamentos.md`; textos em `marca-identidade.md` §6.3.

- **Meus agendamentos** (próximos / anteriores, *"Avaliar"*) e **detalhe** (*"Você pode cancelar
  sem custo até {data}"*, **Remarcar antes de Cancelar**).
  - ✅ ***Reserva cancelada fica em "Próximos"*** **com o selo "Cancelada" até a
    data passar**, e só então vai para "Anteriores". **Vale para todo cancelamento, de quem quer
    que seja** — tutor, fornecedor, falta de pagamento, pedido de remarcação —, para não criar
    dois comportamentos. Motivo: o tutor que lembra *"tenho banho no sábado"* procura em
    "Próximos"; se a reserva sumisse, ele acharia que ela se perdeu. Construção: **T-016**.
- **Cancelar:** a ordem do `cancelamentos.md` §2 (horários do mesmo pet shop → outros pet shops →
  cancelar); retenção **por pet**, com os valores que ficam e que voltam; botão principal
  **"Manter agendamento"**.
- **Remarcar:** mesmo serviço e preço; com menos de 4h avisa *"1ª de 2"* e o limite de 30 dias
  (`architecture.md` §2.4); os pets da reserva continuam juntos (`multiplos-pets.md` §3.3). **MVP** — depende do
  **G44** (reconferir a contiguidade com os outros pets da reserva).
- **Consulta por atraso** (1h30 do combinado, `architecture.md` §7): *"Consigo aguardar"* / *"Não consigo"* →
  remarcar, outros pet shops ou estorno integral; **sem custo** (§7.3). Vale desde a consulta — a do
  dono sai antes do horário combinado — e só para o horário consultado: remarcado, se encerra
  *(14/12/2026, Thábata, `cancelamentos.md` §7.5)*.
- **Avaliação:** estrelas + comentário, **uma por pet**, só do pet shop (§17.11.7).
- **Contestar não comparecimento:** começa pelo total (`architecture.md` §4.20), prazo de **24 horas corridas** da declaração (§6.3, 12/12/2026),
  o admin resolve, o repasse espera a janela. **Aceita, o pet shop devolve os outros R$ X em até
  24 horas da decisão do admin**, pelo cartão *"Devolver pelo Pix"* da agenda (§17.11.19 item 23a,
  `agenda-do-dia.html` V8) *(13/12/2026, Thábata, G143)*.
  - ✅ **Os números são os do cartão** *(19/12/2026, Thábata, T-095 — A102)*: quando é esta
    declaração que leva o taxi dog (o último pet que deixou de ir, P6), ele entra na conta e o
    texto diz — *"Do total de R$ 100,00, com o taxi dog, R$ 50,00 (50%) ficam com o pet shop e o
    {pet shop} devolve R$ 50,00 pelo Pix em até 24 horas."* O prazo de devolver vem do parâmetro
    do cartão (`DEVOLUCAO_PIX_HORAS`), não de texto fixo; o *"(24 horas)"* de contestar é o
    `CONTESTACAO_HORAS`.
- ✅ **Quem devolve, no MVP** *(`docs/telas.md`, pendência 5 e pergunta 12 ·
  `tutor-agendamentos.html` B, B2, C, C2, C3, C4, E, E2, G)*: cancelar, remarcar e contestar dizem
  **quem devolve e em quanto tempo** — *"O {pet shop} devolve pelo Pix · R$ X"* + *"Em até 24
  horas, fora da {BRAND.name}. Se não chegar, fale com o pet shop."*; na contestação aceita, o
  pet shop *"devolve também os outros R$ X pelo Pix, no mesmo prazo"*. Sem *"voltam para você"*;
  **"Total da reserva"**, não *"Total pago"*. **Cancelar antes do Pix (C4):** sem custo e sem
  valores, mesmo com menos de 4h (`docs/arch/modelagem-dados.md` §3.7.4). **Reserva expirada:** selo *"Cancelada"*, *"Agendar de
  novo"* e *"Se você já fez o Pix, fale com o {pet shop}."* (`checkout-pix.html` E1–E3, `docs/arch/modelagem-dados.md` §3.7.3).
  Textos em `marca-identidade.md` §6.2 e §6.3.

#### 17.11.17 Telas finais do painel

- **Fechar o dia com clientes** (`cancelamentos.md` §5): dia todo ou período, lista dos atingidos,
  motivo da **lista fechada** (*"Outro"* exige texto, C7), prévia da mensagem, remarcação que **não
  consome o limite do cliente**, estorno integral, feito pelo pet shop fora da plataforma no MVP,
  sem multa. Entra pela **agenda do
  dia** e por **Próximas semanas**.
  - ✅ *(pendência 31):* no MVP, **quem já pagou recebe o valor inteiro de volta: o pet
    shop devolve pelo Pix, em até 24 horas**. **Reservas aguardando Pix no dia fechado são
    canceladas sem nada a devolver**, com mensagem própria (`notificacoes.md` §10). **"Fechar o
    dia" é só do dono:** mora em Vagas/Horários, com o atalho *"Fechar este dia"* na agenda do
    dia só para o dono (§17.11.19 item 31). → **T-035**.
- **Relatório básico:** atendimentos concluídos, **vendas (no MVP não há comissão nem taxa)** e clientes
  novos; **por profissional** (Pet Shop) ou **por van** (Pet Móvel); mais vendidos.
- **Minha confiabilidade** (estágio 1, `cancelamentos.md` §8): **só o dono vê**; cancelados por
  ele, recusas por atraso, atrasos ≥ 20 min, lista de cancelamentos com motivo, **avaliações
  sempre com a quantidade** (C10).

> ✅ **Como foi construído (T-035, 13/12/2026).**
> - **Fechar o dia** — `painel/fechar-o-dia/?unidade=&dia=[&periodo=1&de=&ate=]`, só o dono
>   (`OPERADOR` leva 403 e não vê o atalho). Entradas: *"Fechar este dia"* na agenda do dia (não em
>   dia passado), *"Fechar o dia"* em cada dia com cliente de *Próximas semanas*, e *"Fechar com os
>   clientes"* na recusa P5 do *"Fechar horário"*, com o período preenchido. Período sem cliente:
>   *"Nenhum cliente agendado nesse período."* e o *"Fechar horário"* que já existe. O POST leva os
>   pets e o *"devolver R$ X"* da tela; relido sob a trava, **se mudou, nada acontece** (*"A lista
>   mudou"*, §4.18). A reserva com pet que já chegou, já foi atendido ou não compareceu fica inteira
>   e a tela diz. Depois: a **página
>   do fechamento** (`painel/fechamentos/<uuid>/`), com o desfecho de cada reserva.
> - **Reserva paga: remarcar leva o Pix** (`cancelamentos.md` §5.3) — a tela do tutor *"Escolher
>   outro horário"* (`meus-agendamentos/<uuid>/outro-horario/`, só do tutor da reserva) mostra os
>   horários livres do mesmo pet shop até o prazo, com *"Prefiro a devolução"* embaixo; depois do
>   prazo, o texto da devolução e *"Agendar de novo"*. Detalhe, *"Reserva criada"* e a lista dizem
>   *"O {pet shop} precisou cancelar"* — **nunca *"não recebeu o Pix"***. O *"em até N horas"* da
>   devolução é o congelado no fechamento. Quem não tinha pago lê também *"Se você já fez o Pix,
>   fale com o {pet shop}"*. Recusa na escolha (horário ocupado, o pet já marcado no horário) volta
>   à tela com a mensagem (409), nunca 500.
> - **Devolver pelo Pix** — cartão no topo da agenda do dia, só do dono, com *"Ligar"* e
>   *"Devolvi o Pix"* (confirma o valor, sem desfazer); também na página do fechamento.
> - **Relatório** — aba ao lado do Resultado (`painel/resultado/relatorio/?periodo=hoje|semana|mes`);
>   **Vendas = a Receita do Resultado** no mesmo período (concluídos pelo combinado + taxi dog uma
>   vez por reserva); por profissional com a linha *"Taxi dog"* ou por van (*"Sem van"* se houver);
>   mais vendidos até 5; clientes novos = o primeiro concluído neste pet shop cai no período.
> - **Minha confiabilidade** — `painel/confiabilidade/?dias=30|90`; a base e o atraso pelo tipo
>   estão no `architecture.md` §6 (13/12). *"Seus cancelamentos"* lista os fechamentos com link
>   para a página do fechamento. O menu lateral é da T-075 (**G136 (f)**).
> - ✅ *(14/12/2026, pendência 39)* Mocks: o detalhe da reserva fechada em cada desfecho e
>   *"Escolher outro horário"* levando o Pix, com *"Prefiro a devolução"* confirmado
>   (`tutor-agendamentos.html` Ma–Mc, M2, Na–Nc, N2–N4); o cartão *"Devolver pelo Pix"*
>   (`agenda-do-dia.html` V1–V8, pendência 38); a página do fechamento em três blocos —
>   *"Devolver pelo Pix"* com a mesma linha da agenda, *"Aguardando o cliente"* e *"Sem nada a
>   devolver"* (`painel-fechar-relatorio-confiabilidade.html` Q3a–Q3c). O aviso depois de
>   *"Cancelar e avisar"* é *"Agenda fechada. {n} clientes vão ver o aviso no app."* até a
>   mensagem real existir (Thábata, 14/12/2026; **G136 (c)**). O que o código da T-035 ainda não
>   fazia está no **G136 (d)** e foi feito na **T-093** *(15/12/2026)*.

#### 17.11.18 Painel da equipe — interno

> ✅ ***É o back-office da dona, com ações*** (§17.11.19 E). O que
> está abaixo continua valendo como o bloco **"Hoje"** do back-office; o *"somente leitura"* e o
> *"leva ao Admin filtrado"* valem só para esse bloco, e o **Django Admin fica só para
> emergência**. Aprovar, recusar e pausar são do back-office (T-072, T-073); bloquear é step 2.

Tela da equipe da plataforma (superusuário), **somente leitura**: a equipe **só olha e liga** —
quem confirma ou cancela o Pix é o dono. **Desktop e tablet, sem celular** (é interna). Mock:
`docs/mocks/painel-equipe.html` (desktop P1–P6, tablet T1–T5, em que as tabelas viram fichas)
· `docs/telas.md`, pergunta 10 e pendência 9 · **T-065**.

- **Hoje:** reservas para hoje (por tipo); **"Pix aguardando confirmação"**, ordenados pela hora
  em que **expiram**, com **selo amarelo a 5 min ou menos** — substitui o alerta de *"Pix pendente
  há mais de 30 min"*, que não faz sentido com o prazo de 20 min (`docs/arch/modelagem-dados.md` §3.7.3); **"Expiradas sem
  Pix"**; **cancelamentos, por quem cancelou**; não comparecimentos.
  *(09/12/2026, Thábata)* **A régua do "Hoje":** *"reservas para hoje"* é o atendimento marcado
  para hoje; **cancelamentos, não comparecimentos e expiradas** são a transição **registrada hoje**,
  qualquer que seja o dia do atendimento (a tela diz *"os registrados hoje"*). **Pix vencido antes
  da T-067** fica como está: sai de *"Pix aguardando"* e não entra em *"Expiradas"* até a expiração
  automática existir — a T-067 resolve, sem código provisório.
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

#### 17.11.19 Autocadastro do fornecedor e back-office da dona

`architecture.md` §6, linhas de 21–22/11. Tudo
aqui **fica no MVP**, salvo o bloco I (step 2). As telas são as pendências de design **14, 15,
24, 25, 29 e 30** (`docs/telas.md`). **A dona** é a dona da plataforma; **a equipe** é toda
pessoa da plataforma com acesso ao back-office.

**A. Cadastro do fornecedor** (pendência 14) → **T-070**

> ✅ ***Equipe e vans: a função não é exclusiva*** *(13/12/2026, Thábata — `architecture.md`
> G134 (g))*: a mesma pessoa pode atender e dirigir. Para enviar (item 4), o Pet Shop precisa de
> pelo menos uma pessoa que atende, e **o Pet Móvel, de pelo menos uma que atende e uma que dirige
> a van** — pode ser a mesma. A etapa entrou na T-070 com uma função só; quem ajusta é a T-090.

1. **O fornecedor se cadastra sozinho no MVP.** **CNPJ obrigatório**: o sistema confere só os
   dígitos verificadores, sem API. **Razão social obrigatória**, num campo separado do nome
   exibido ao tutor.
2. **Entrada:** o endereço próprio **`/para-pet-shops`**, enviado pela equipe, e o link *"Tenho um
   pet shop"* no rodapé do tutor (§17.11.21). **A busca não tem o link.** Texto: *"Sem custo por
   enquanto"* (G60, item 7).
3. **Etapas:** conta → empresa (nome, razão social, CNPJ, telefone, tipo Pet Shop ou Pet Móvel)
   → onde atende → equipe e vans → catálogo → vagas → chave Pix → *"Enviar para análise"*. **Dá
   para salvar como rascunho e continuar depois.**

   3a. **O tipo (Pet Shop ou Pet Móvel) troca à vontade no rascunho enquanto onde atende, equipe e
   vans, catálogo e horários estão vazios; depois de preencher qualquer um deles, trava**, com o
   aviso *"O tipo não muda depois de preencher..."*. **Por quê:** trocar depois apagaria o que não
   serve no outro tipo (vans, área, horários), e nada se apaga em silêncio. Descartado: trocar
   sempre, apagando depois de uma confirmação. *(13/12/2026, Thábata — Dúvida 2 da T-070.)*
4. **Obrigatórios para enviar:** empresa, onde atende, equipe e vans, chave Pix. **Catálogo e
   vagas podem ficar para depois da aprovação.** *"Equipe e vans"* fica feita com **uma pessoa
   que atende**, no Pet Móvel também **uma van e uma pessoa que dirige** — pode ser a mesma que
   atende. Cada pessoa marca **"Atende"**, **"Dirige o taxi dog"** (Pet Shop) ou **"Dirige a
   van"** (Pet Móvel), ou as duas caixas. *(13/12/2026, Thábata — G134; aplicado na T-091.)*
   ✅ *(14/12/2026, Thábata — G144 (f))* **O Pet Shop que oferece taxi dog também precisa de quem
   dirige**: sem essa pessoa, a etapa não fica feita, o *"Taxi dog"* do catálogo não deixa
   oferecer (*"Falta quem dirige o taxi dog: cadastre a pessoa na equipe."*), e o último que
   dirige não perde a função nem sai da equipe (*"Jorge é a única pessoa que dirige o taxi dog.
   Cadastre outra pessoa que dirige, ou deixe de oferecer o taxi dog, antes."*). Vale também
   para o Pet Móvel (*"… dirige a van. Cadastre outra pessoa que dirige antes."*).

   4a. **Pet Shop com CEP fora das cidades do piloto é recusado no cadastro**, com a mesma frase do
   tutor: *"Ainda não atendemos aqui."* Descartado: aceitar e deixar a dona decidir na análise.
   *(13/12/2026, Thábata — Dúvida 4 da T-070.)*
5. **Status:** `RASCUNHO → EM_ANALISE → APROVADO | RECUSADO`.
   - `RECUSADO` corrige e volta a `EM_ANALISE`.
   - `APROVADO ↔ PAUSADO`.
   - Em análise, o cadastro é **só leitura**. *"Cancelar envio e editar"* volta a `RASCUNHO`.

   5a. **O status
   mora no `Fornecedor` e substitui `Fornecedor.ativo`** — os dois não convivem. Migration:
   `ativo=True` → `APROVADO`, `ativo=False` → `PAUSADO`; todo código que lê `ativo` passa a ler o
   status. **CNPJ, razão social e chave Pix moram na `Empresa`** (o titular da chave é o CNPJ);
   **endereço e coordenada, no `Fornecedor`**. **Cada mudança pendente fica junto do campo que ela
   muda** (item 16). Tabela em `docs/arch/modelagem-dados.md` §3.9.1. → **T-069**.
6. **Aparece na busca só quem está `APROVADO` e tem catálogo — com ou sem vaga aberta.**
   *(09/12/2026, Thábata — Dúvida 1 da T-069.)* O tutor vê quem atende a região dele (o Pet Móvel
   que cobre o endereço e o Pet Shop da cidade), abre a agenda e escolhe o horário; o móvel sem vaga
   continua na lista com *"sem vaga aberta ainda"* (`docs/arch/modelagem-dados.md` §3.5.5.8).
   "Catálogo" = ao menos uma célula vendável (item ativo, serviço ativo, cobrado ou incluso).
   Enquanto faltar catálogo, o painel do dono mostra *"Para aparecer na busca falta: catálogo"*;
   vaga aberta não é condição para aparecer. **Filtrar a busca por data é step 2**
   (`architecture.md` §6, 09/12/2026).
7. **A aprovação é sempre manual, pela dona.** **A recusa exige motivo, que o fornecedor vê.**
   Aviso de aprovação e de recusa **por e-mail** (o WhatsApp real é step 2;
   `notificacoes.md` §10.1), e o estado aparece no painel. **Até o back-office (T-072), a porta
   da aprovação é a ação *"Aprovar"* do Django Admin, e é ela que manda o e-mail**; a T-072 passa
   a mandar pelo back-office. *(13/12/2026, Thábata — Dúvida 5 da T-070.)* O e-mail de aprovação
   cita **só o catálogo** como o que falta (item 6; Dúvida 3 da T-070).
8. **CNPJ já cadastrado é recusado** — **no cadastro e na troca de CNPJ**, com a mensagem *"Este CNPJ já está
   cadastrado na {BRAND.name}. Se a empresa já tem conta, fale com a equipe."* (`{BRAND.name}` =
   *Auzza* hoje). **`Empresa.cnpj` é único.** **Por quê:** na multi-unidade (`docs/arch/roadmap.md` §8.19) as
   lojas são `Fornecedor` da **mesma** `Empresa`, com o mesmo CNPJ — o CNPJ nunca precisa
   repetir entre empresas (`docs/arch/modelagem-dados.md` §3.9.1).
9. **A coordenada é digitada pela dona na aprovação, só para Pet Shop** (endereço da loja). Pet
   Móvel não tem coordenada. **Sem geocodificador** (`architecture.md`
   §6); a fonte **não pode ser o Google** (cláusula 6.3, `docs/arch/roadmap.md` §8.17).
10. **Pet Móvel declara, por cidade, a cidade inteira ou só alguns bairros**
    (`docs/arch/modelagem-dados.md` §3.8.3; `architecture.md` §6, 26/11); a vaga continua por
    cidade. Nos textos, **`{região}` é o nível que o fornecedor declarou** (no Pet Móvel, a
    cidade ou o bairro). *(08/12/2026: dizia "só cidades; bairro, só depois do teste",
    desatualizado desde 26/11 — Dúvida 3 da T-082, PR #100.)*
11. **Uma conta por celular. A mesma conta pode ser tutor e dono**, com a troca *"Meus pets /
    Meu pet shop"* (T-075). O modelo já permite: `PerfilCliente` e `Membro` são tabelas
    independentes (`docs/arch/modelagem-dados.md` §3.1).

    11a. **A conta do dono é a conta de tutor:** o passo 1 do cadastro é o *"Criar conta"* do
    tutor (mesmos campos e erros), e por isso cria também o `PerfilCliente` — é lá que o celular
    mora e é único. Todo dono é também tutor (vê *"Agendamentos"* e *"Minha conta"*). Descartado:
    dono sem `PerfilCliente`, com o celular numa coluna nova (migration, e a unicidade entre duas
    tabelas vira regra de serviço). *(13/12/2026, Thábata — Dúvida 1 da T-070.)*

**B. Chave Pix** → **T-071**

12. **Tipos aceitos: CNPJ, e-mail, celular e aleatória. Chave no formato de CPF é recusada** pelo
    sistema.
13. **Na aprovação, a dona digita a chave no app do banco, sem pagar, e confere se o recebedor é a
    razão social.** O back-office mostra a razão social ao lado da chave.
14. **O checkout mostra *"Confira se o recebedor é {razão social}"*** (T-013).
15. **Troca de chave depois de aprovado** segue a regra de mudança pendente (item 16). Recusar a
    chave nova mostra o motivo ao dono; **a chave atual continua recebendo**.

    15a. **A primeira chave de quem já existe sem chave também passa pela análise da dona**, como
    mudança pendente *(13/12/2026, Thábata — o A55 de `docs/status.md` §13)*. Vale para a
    `Empresa` que já existe e não tem chave (criada no Admin ou no seed); a do cadastro novo já
    passa pela aprovação do cadastro (item 13). **Até a aprovação, não há chave aprovada:** o
    checkout segue recusando (*"não está recebendo agendamentos"*) e a chave pendente nunca
    aparece ao tutor. Recusada, o dono vê o motivo e cadastra outra. **Por quê:** a chave Pix é
    onde mora a fraude, e no MVP quem aprova é a dona — a loja fica sem vender até ela olhar.
    → **T-071**.

**C. Regra geral: mudança que exige análise** → **T-071**

16. **Toda mudança que exige análise fica pendente. Até a dona aprovar, vale o que já estava
    aprovado.** O pet shop continua na busca e recebendo reservas, e as reservas marcadas não
    mudam. Se a mudança for recusada, o dono vê o motivo e os dados antigos continuam. Valem por
    essa regra: **CNPJ novo, chave Pix nova e endereço da loja.**
17. **Endereço da loja aprovado** → as reservas futuras mostram o endereço novo, e cada tutor com
    reserva recebe o aviso de endereço novo (`notificacoes.md` §10, *"Endereço novo da loja"*).

**D. Pausa e histórico** → **T-069, T-072**

18. **Pausar fornecedor só tira da busca e impede reservas novas. Não mexe nas reservas
    existentes**: o dono pausado continua atendendo. A confirmação mostra o impacto (*"{N}
    reservas futuras e {M} aguardando Pix continuam valendo"*). **Cancelamento pela plataforma
    fica para o step 2** (`docs/arch/roadmap.md` §8.25).
19. **Bloquear (banir) cliente ou fornecedor é step 2** *(09/12/2026, Thábata)*. Como banir, de
    quem, o que acontece com as reservas, o motivo e a LGPD dele se pensam no step 2, olhando
    outras plataformas (`produto.md`, step 2). As regras que estavam aqui (recusa no serviço, tutor
    bloqueado vê e paga o que tem, motivo só da equipe) ficam de ponto de partida para lá.
20. **Histórico único de ações administrativas:** ator, ação, alvo, motivo, data. **Só aceita
    inserção, nunca edição nem exclusão.** Cobre aprovar, recusar, pausar, reativar, aprovar e
    recusar mudança pendente. A ficha mostra o histórico. *(Bloquear e desbloquear entram no
    step 2; o modelo já tem o espaço.)*

**E. Back-office da dona** (amplia o §17.11.18; pendência 15; a 25, do tutor bloqueado, é step 2) → **T-072, T-073, T-074**

21. **Back-office próprio, com ações. O Django Admin fica só para emergência**, fora do dia a dia.
    Toda pessoa da equipe usa o back-office.
22. **Blocos:**
    - fornecedores em análise;
    - mudanças pendentes (chave, CNPJ, endereço), com **o antigo e o novo lado a lado**;
    - ficha do fornecedor;
    - clientes: lista com busca por nome ou telefone, e ficha;
    - o painel de hoje (o que já existia no §17.11.18, T-065).
23. **"Movimentado pelo app"** por fornecedor: **Pix confirmado menos devoluções**, com reservas,
    pets atendidos e ticket médio, em 7 dias, 30 dias e no mês. **Nunca "ganhos".**

    23a. **As regras do número** *(13/12/2026, Thábata — tiraram o "Dinheiro sem regra escrita"
    da T-073)*:
    1. **Devolução é o que o pet shop marcou como devolvido no app.** Ex.: o Pix de R$ 60 da Mel
       foi devolvido e marcado → o movimentado dela fica R$ 0. Sem a marcação, nada é
       descontado — o valor que a escada calcula no cancelamento (T-033) não conta sozinho.
       **A marcação é o botão *"Devolvi o Pix"* na reserva cancelada, na agenda do pet shop, com
       o valor calculado pela escada já preenchido** *(13/12/2026, Thábata)*. Ex.: a Mel cancelou
       e tem R$ 60 a devolver; o pet shop faz o Pix de volta pelo banco e toca *"Devolvi o Pix"*;
       o movimentado desconta os R$ 60. Construção: **T-073**.
       **O valor preenchido é um campo que o dono corrige**, se devolveu outro (de R$ 0,01 até o
       total do Pix), e **o movimentado desconta o valor confirmado** *(13/12/2026, Thábata,
       pendência 38)*. Ex.: o pet shop abriu mão da retenção e devolveu os R$ 80 inteiros → o
       movimentado da Mel fica R$ 0. A marcação mora no cartão *"Devolver pelo Pix"* do topo da
       agenda, só do dono, o mesmo do *"Fechar o dia"* (`agenda-do-dia.html` V1–V8).
       **Vale para todo Pix a devolver, não só o da reserva cancelada** *(13/12/2026, Thábata,
       G143)*: o **não comparecimento** (o pet shop fica com 50% e devolve o resto, **em até 24
       horas da declaração**) e a **contestação aceita** (devolve os outros 50%, **em até 24 horas
       da decisão do admin**) entram no mesmo cartão, com o mesmo campo editável, e descontam do
       movimentado. **Uma linha por pet e por motivo** — o não comparecimento e a contestação são
       por pet, e a mesma reserva pode ter duas linhas. **A soma das devoluções do mesmo Pix não
       passa do total dele**: na contestação aceita, o campo vai até o que resta. A devolução
       vencida **só o dono vê** — nenhum aviso para a equipe da plataforma.
    2. **A data que põe o valor no período é a do Pix confirmado** (*"Recebi o Pix"*). Ex.: Pix
       confirmado em 30/11 para um banho em 02/12 entra em novembro.
    3. **"Reservas" e o ticket médio contam só as reservas com Pix confirmado**; as expiradas
       sem Pix ficam de fora. Ticket médio = movimentado ÷ essas reservas.
    4. **"Pets atendidos" são só os `CONCLUIDO`.**
24. **Toda ação tem confirmação. A página se atualiza sozinha a cada 1 minuto.**
25. **Permissão nova "ver custos da plataforma", só da dona** (`docs/arch/modelagem-dados.md`
    §3.9.7).

**F. Dados do pet shop e equipe** (pendência 29) → **T-076**

26. **"Dados do pet shop"** (só o dono) edita o cadastro depois de aprovado, **reaproveitando os
    formulários do cadastro**. **Taxi dog e cidades se configuram só em "O que atendo"**
    (catálogo, §17.11.14); "Dados do pet shop" mostra só um resumo, com link.
27. **Logins da equipe (`OPERADOR`):**
    - nome de usuário **`{empresa}.{posto}`**, com o prefixo preenchido pelo sistema; **sem e-mail
      nem celular**;
    - sem limite de quantidade;
    - **o dono define e troca a senha**;
    - o operador não recupera a senha sozinho; a tela diz *"Peça ao responsável pelo pet shop"*;
    - **desativar ou trocar a senha encerra as sessões abertas** daquele login;
    - reativar exige senha nova;
    - a tela *"Entrar"* aceita **e-mail, celular ou usuário da equipe**;
    - a recuperação de senha **responde só pelo formato do que foi digitado** e **nunca revela se
      o usuário existe** (`docs/arch/seguranca-lgpd.md` §16.6).
28. **Mudanças que atingem reservas marcadas. Regra: a mudança vale para as reservas novas, e o
    que já foi vendido é cumprido.**
    - **Tirar uma cidade / deixar de oferecer taxi dog:** só para reservas novas, com aviso de
      quantas continuam.
    - **Remover uma van ou um profissional:** **bloqueado enquanto houver reserva futura alocada
      a ele.** A tela lista essas reservas com *"Remanejar"*.
    - ✅ **Tirar uma função** *(13/12/2026, G134 — T-091)*: tirar *"atende"* de quem tem banho por
      terminar, ou *"dirige"* de quem é motorista de viagem por terminar, é **bloqueado** como
      remover a pessoa — *"Rafael tem banho marcado em 21/09 às 14h. Passe os banhos para outra
      pessoa na agenda do dia antes."* · *"Rafael é motorista do taxi dog em 21/09 às 14h.
      Troque o motorista da viagem antes."* Remover a pessoa também olha a **viagem futura**.
      A regra está em `agendamentos.services.funcoes_do_profissional` (o Admin já a usa); a
      seção *"Equipe"* da T-076 chama `salvar_profissional`.
    - **Endereço da loja:** regra do item 16.
    - **A mudança de cadastro nunca cancela nada sozinha.** Para desfazer o que já foi vendido, o
      dono usa os fluxos existentes: pedido de remarcação (G61, §17.11.11) ou fechar o dia
      (§17.11.17).

**G. Navegação do painel** (pendência 30) → **T-075**

29. **Menu:** Agenda do dia · Vagas/Horários · Catálogo · Taxi dog · Resultado (com a aba
    Relatório) · Custos · Confiabilidade · Dados do pet shop. **No fim do menu:** Termos para pet
    shops · Política de privacidade · Fale com a equipe. ✅ ***Sem item "Fila"*** *(15/12/2026,
    Thábata — Dúvida da T-075)*: a agenda do dia e a fila do dia são a mesma tela (§17.11.12, C6);
    dois itens para o mesmo lugar confundiam. A barra do celular tem dois itens e o *"Mais"*
    (Agenda e Vagas/Horários; no Pet Shop com taxi dog, Agenda e Taxi dog) —
    `painel-navegacao.html` N1–N10.
30. **O operador vê só agenda, fila e taxi dog.** O resto é só do dono.
31. **"Fechar o dia" fica em Vagas/Horários**, com o atalho *"Fechar este dia"* na Agenda do dia
    **só para o dono** — para o operador, o atalho **não existe, nem desativado**.
32. **A regra "não personalizar pela pessoa logada"** (§17.11.12, §17.11.13) **vale para as telas
    do login compartilhado.** Tela só do dono pode usar *"você"*.

**H. Contato da equipe**

33. **WhatsApp (link `wa.me`) e e-mail da equipe ficam em configuração, nunca fixos no código.**
    Usados em: pausado, bloqueado, página 500 (§17.11.20), e-mail de exclusão
    (`docs/arch/seguranca-lgpd.md` §16.4). Os valores são pendência da Thábata
    (`docs/status.md` §11.1). *(14/12/2026, Thábata — T-072: variáveis de ambiente
    `EQUIPE_WHATSAPP` e `EQUIPE_EMAIL`, lidas no `config/settings.py` e em `nucleo/contato.py`;
    vazias, a tela diz só "Fale com a equipe", sem link — nunca um contato inventado.)*

**I. Step 2** (`docs/arch/roadmap.md` §8.23–8.25)

34. **Verificação automática do CNPJ** — existe e está ativo na Receita; razão social preenchida
    sozinha (§8.23, **G72**).
35. **A chave Pix é substituída pela subconta do gateway**, cadastrada no fluxo do próprio
    gateway — a plataforma não guarda conta bancária (§8.24, G6).
36. **Pausa com cancelamento pela plataforma** (§8.25).

#### 17.11.20 Páginas de erro (pendência 26) → **T-077**

1. **404, conforme quem está logado:** dono ou operador → *"Ir para a agenda do dia"*; tutor ou
   visitante → *"Ir para a busca"*; equipe → *"Ir para o back-office"*.
2. **500: estática, sem banco e sem dados do usuário.** *"Voltar ao início"* + contato da equipe
   (§17.11.19 H). **Nenhum detalhe técnico na tela**; o erro vai para o Sentry
   (`docs/arch/hospedagem.md` §13.5).

#### 17.11.21 Política de privacidade, termos de uso e rodapé (G60; pendência 32) → **T-078, T-079**

1. **Páginas provisórias antes do piloto. Validação jurídica antes do oficial** (G60).
2. **Três documentos:** **Termos de uso** (tutor) · **Termos para pet shops** (no oficial, viram o
   termo de adesão, G65) · **uma Política de privacidade**.
3. **Texto provisório genérico, mas verdadeiro**, gerado a partir do inventário de dados do
   `docs/arch/seguranca-lgpd.md` §16. **Não promete o que não sabemos cumprir** (prazos de
   retenção: *"será detalhado na versão oficial"*). No topo: *"Versão provisória do período de
   teste. A versão oficial será publicada antes do lançamento."* Embaixo do título: *"Versão de
   {data}"*.
4. **Aceite:** a linha *"Ao continuar, você aceita os {termos} e a {política}."* fica
   **imediatamente acima do botão, sem caixa de marcar. O botão é o aceite.**
5. **Versão por documento e aceite por documento.** Quando a versão muda, o novo aceite pede só o
   documento que mudou.
6. **Quem aceita:** o tutor aceita os termos de uso; **o dono aceita os termos para pet shops pela
   empresa** — um aceite por empresa: se outro dono já aceitou a versão vigente, não aparece de
   novo *(`docs/arch/modelagem-dados.md` §3.1.1)*; quem tem os dois papéis aceita os
   dois. **O operador nunca vê o aceite.**
7. **Sem o novo aceite, a pessoa só cumpre o que já foi combinado.**
   - **Tutor:** Meus agendamentos (ver, cancelar, pagar o Pix pendente), ler os documentos, sair,
     excluir a conta. Reserva nova, não.
   - **Dono:** agenda, fila, taxi dog, *"Recebi o Pix"*, fechar o dia. Catálogo, vagas, dados do
     pet shop e custos, não.
   - **O operador trabalha normalmente.**
8. **Rodapé do tutor** na busca, na conta, nos agendamentos e nas páginas públicas: Termos de uso
   · Política de privacidade · Tenho um pet shop · Fale com a equipe. **Fora do carrinho, do
   horário e do checkout.**
