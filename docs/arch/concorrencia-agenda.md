> Recortado de `docs/architecture.md`. A numeração da seção é a
> original e **não muda**.
> Negócio e produto: `docs/produto.md`. Núcleo técnico: `docs/architecture.md`.

## 10. Ponto 3 — Concorrência e integridade da agenda ✅ · decisões de abertura da E2 (§10.8) · E2.4 (§10.9) · E2.5 (§10.10)
 
### 10.1 O critério
 
> Ver **`architecture.md` §4.19**.
 
### 10.2 As constraints do banco
 
**Quatro exclusion constraints, todas no mesmo formato** — cada uma numa tabela só, porque a
van entrou no `Agendamento` (`docs/arch/modelagem-dados.md` §3.5.5.4) — **e um trigger** para a
ocupação que cruza duas tabelas: a pessoa que atende e dirige (G134, logo abaixo).
 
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

#### ✅ A mesma pessoa não está num banho e numa viagem do taxi dog *(13/12/2026, G134 — T-091)*

Quem atende pode também dirigir (`docs/arch/modelagem-dados.md` §3.2), então as duas ocupações —
banho (`agendamento.profissional_id`) e viagem (`viagem_taxi_dog.motorista_id`) — se cruzam. A
invariante é do mesmo tipo das quatro acima — **uma pessoa em dois lugares** —, então mora no **banco**
(`architecture.md` §4.19). Como cruza duas tabelas, **não cabe numa exclusion constraint**: é
um trigger, `motorista_sem_banho_no_horario` (`agendamentos/0025`).

```
AFTER INSERT ON agendamento                     WHEN profissional_id não nulo e status ativo
AFTER UPDATE OF profissional_id, inicio, fim, status ON agendamento
                                                WHEN o que ocupa MUDOU (pessoa, horário, ou o
                                                status VOLTOU a ser ativo) e o novo é ativo
AFTER INSERT OR UPDATE OF motorista_id, janela_inicio, janela_fim ON viagem_taxi_dog

  1. FOR UPDATE no Profissional
  2. procura a ocupação do outro lado: tstzrange(...) && tstzrange(...), borda '[)',
     status ativos no agendamento; a viagem não tem status (desfeita = apagada)
  3. achou → RAISE ERRCODE 'exclusion_violation', CONSTRAINT 'motorista_sem_banho_no_horario'
```

- **Por que o `FOR UPDATE` no Profissional (passo 1).** Em `READ COMMITTED`, duas transações
  — uma gravando o banho, outra a viagem — não se enxergariam. A trava serializa as duas na
  linha da pessoa, que **já é a linha que a reserva do fixo, o remanejo, a remarcação e o
  bloqueio travam** (§10.9 E): quem chega depois espera, e a consulta seguinte, com snapshot
  novo, enxerga o que o outro comitou. Para quem já travou a pessoa (o serviço), é no-op.
  Efeito colateral: dois INSERTs crus do mesmo profissional agora **esperam um ao outro** (antes,
  com a constraint DEFERRED, os dois passavam e o segundo falhava só no COMMIT) — o desfecho é o
  mesmo, a `ExclusionViolation` no COMMIT; `test_concorrencia_real_a_segunda_transacao_falha_no_commit`
  mostra a espera.
- **Por que o `WHEN` filtra as transições.** Uma transição que sai do ativo ou continua nele
  (`AGENDADO → EM_ANDAMENTO`, `→ CANCELADO`) não muda o que ocupa — e, se disparasse, toda
  transição passaria a travar o Profissional **depois** do Agendamento, contra a ordem do §10.9:
  deadlock com o fechar o dia.
- **`exclusion_violation`, e não outro código:** chega ao Python como `ExclusionViolation`, e os
  tradutores do §10.6 (reserva, remanejo) já o entendem — *"Esse horário acabou de ser
  ocupado."* A montagem do taxi dog o nomeia.
- **NOT DEFERRABLE** (trigger comum): não há troca que passe por um estado intermediário com
  banho × viagem sobrepostos — o remanejo troca banho com banho, e a troca de motorista entre
  viagens é o G128 (skill `migration-segura`).
- **As portas falam antes do banco, com o horário:** a montagem (`criar_viagem`, *"Trocar
  motorista ou veículo"*) trava a pessoa e diz *"{Nome} tem banho marcado das 14h às 15h.
  Escolha outro motorista, ou passe o banho para outra pessoa na agenda do dia."*; o remanejo,
  *"{Nome} está dirigindo o taxi dog das 14h às 15h."* O trigger é a garantia para a porta que
  esquecer — inclusive Admin, shell e as que ainda não existem.
- **O lado da oferta (§4.18):** a grade do fixo tira a pessoa da janela da viagem dela
  (§10.8 D2), e o menu *"…"* da agenda não a oferece para remanejar.

**Descartados:** só no serviço, sem trigger (como o *"pet não está em dois lugares"*, §10.9) —
a invariante é de recurso, como as quatro do §10.2, e esta tarefa já tinha migration; tabela de
"ocupação" única com exclusion constraint (banho e viagem gravando a mesma linha) — duplicação
que diverge; `CONSTRAINT TRIGGER DEFERRABLE` — sem caso de remanejo que precise.
 
**E dois CHECKs que fecham o furo do nulo** — *§10.8 D1.* `profissional_id WITH =`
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
bloqueio** — `docs/arch/modelagem-dados.md` §3.5.5.6.
 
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
| Expirar `AGUARDANDO_PAGAMENTO` — *no MVP: o Pix sem "Recebi o Pix" em 20 min (**T-067**)* | a cada minuto | `docs/arch/modelagem-dados.md` §3.7.3 |
| **Reconciliar pagamentos pendentes** | a cada N min | `docs/arch/financeiro.md` §14.5 |
| **Varrer a régua de notificações** | a cada minuto | `docs/arch/motor-notificacoes.md` §15.1 |
| Checar atraso de 1h e de 1h30 | contínua | `cancelamentos.md` §7 |
| Fechar o repasse semanal | segunda-feira | `cancelamentos.md` §6.2 |
| **Reconciliar saldo com o extrato do gateway** | semanal | `docs/arch/financeiro.md` §14.5 |
| **Estender o horizonte de vagas** — com o lock do teto (§10.8 D3) | diária | `docs/arch/modelagem-dados.md` §3.5.5.5 |
| **`pg_dump` para o R2** | semanal | `docs/arch/hospedagem.md` §13.6 |
| **Gravar o próprio sinal de vida** | a cada minuto | `docs/arch/hospedagem.md` §13.5 |
 
**Fila com broker no próprio Postgres** (`django-q2` ou `huey`), não Celery + Redis.
Quando algo falhar às 23h de domingo **há um lugar só para olhar**.
 
⚠️ **Cron do provedor foi descartado.** ⚠️ **Expirar não pode ser preguiçoso.**
⚠️ **Isso exige um segundo processo em produção** — `docs/arch/hospedagem.md` §13.2.
 
⚠️ **Metade desta tabela existe porque o sistema não pode confiar cegamente em terceiro nem
em si mesmo** — `architecture.md` §4.23.
 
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
**Ordem consistente de lock** — *§10.8 D4:*
 
- **inserção:** `(inicio, recurso_id)` — o que duas transações concorrentes disputam é o par
  recurso × horário;
- **linhas existentes** (`FOR UPDATE`): `(inicio, id)`;
- **entre tabelas:** `Pet` → `Fornecedor` → `ParadaMovel` → `Agendamento` — cadeia completa em §10.9.
- ✅ ***A `Reserva` vem antes do `Agendamento`*** *(11/12/2026, T-026 — G111 b)*: *"Recebi o Pix"*
  e *"Cancelar por falta de pagamento"* travam a reserva e depois cada agendamento dela. Quem
  trava um agendamento sem passar pela reserva (o remanejo, as ações da fila do dia, o deslize)
  usa `select_for_update(of=("self",))`: o `select_related` lê a reserva e o fornecedor, não os
  trava — sem isso a ordem se inverte e os dois se travam um ao outro. O deadlock que ainda
  sobrar vira mensagem (§10.6), nunca 500: no Pix, *"Outra ação mudou esta reserva agora.
  Confira a agenda e tente de novo."*
 
### 10.8 Decisões de abertura da E2 ✅
 
| # | Pergunta | Decisão |
|---|---|---|
| D1 | Quando o recurso é atribuído? | **Na criação**, em `AGUARDANDO_PAGAMENTO`. CHECK `agendamento_um_recurso`. `SET CONSTRAINTS … IMMEDIATE` na criação; `DEFERRED` no remanejo. **Primeiro livre, por ordem de cadastro**. ✅ No móvel: primeiro livre **na ordem de preferência da van escolhida** — escolhidas desta parada → livres não escolhidas em parada sobreposta → escolhidas de outra (`docs/arch/modelagem-dados.md` §3.5.5.10). Sem escolha, segue a ordem de cadastro |
| D2 | Capacidade do fixo | **Derivada** dos profissionais que atendem. O cálculo respeita `RegraDisponibilidade.profissional_id` quando preenchido e desconta `Bloqueio` — ✅ *(13/12/2026, G134)* e as **viagens do taxi dog** de quem também dirige. **Sem tela nova** — regra por profissional via Admin; ✅ *(T-091)* fechar a agenda de **uma pessoa num dia** pela folha *"Fechar"* de Horários (*"De quem"*, `docs/arch/telas.md` §17.11.10) |
| D3 | Concorrência do teto Σ vagas ≤ vans | `SELECT FOR UPDATE` no `Fornecedor`, em todo caminho que altera o teto — **inclusive desativar `Van`** |
| D3b | Agendamentos ativos ≤ `vagas` da parada | `SELECT FOR UPDATE` na `ParadaMovel` antes de contar. Multi-pet trava uma vez e conta +N |
| D4 | Desempate da ordem de lock | `(inicio, recurso_id)` nas inserções; `(inicio, id)` em linhas existentes |
 
**Descartados:** atribuir no pagamento (anula §10.2) · `SERIALIZABLE` (retentativa no app
inteiro, contra §10.7) · advisory lock (chave invisível no ORM) · contador `vagas_ocupadas`
com CHECK (denormalização que diverge) · desempate pelo uuid do agendamento (não é comum
entre transações concorrentes) · vagas declaradas no fixo (contra `architecture.md` §4.22).
 
**Tradução de erro:** `ExclusionViolation` e `DeadlockDetected` viram a mensagem de §10.6 —
nunca "erro interno".
 
### 10.9 Decisões de construção da E2.4
 
- **A** — No móvel o agendamento ocupa a vaga inteira: `fim = inicio + duracao_vaga` (a mesma janela
  do teto; o deslocamento é invisível, `architecture.md` §4.22).
- **B** — Serviço com duração maior que a vaga → recusa.
- **C** — `criar_reserva` COMPÕE o atendimento internamente, antes de qualquer lock (`docs/arch/modelagem-dados.md` §3.4.9).
- **D** — Antecedência mínima e máxima (`docs/arch/modelagem-dados.md` §3.5.7) é conferida na criação, com parâmetros configuráveis
  (`architecture.md` §4.12): `ANTECEDENCIA_MINIMA_MINUTOS = 30` e `ANTECEDENCIA_MAXIMA_DIAS = 30` — "1 mês" vira 30 dias,
  o mesmo horizonte da remarcação.
- **E** — No fixo, a criação trava o `Profissional` escolhido (`FOR UPDATE`); criar `Bloqueio` de
  profissional trava o mesmo registro. Fecha a corrida reserva × bloqueio. **E o outro lado de
  "agenda livre, reserva travada" (`docs/arch/modelagem-dados.md` §3.5.3):** bloqueio com agendamento ativo dentro de `[inicio, fim)`
  é **recusado** — fechar horário com reserva é "fechar o dia" (`cancelamentos.md` §5.1), fora desta
  etapa. Bloqueio da **loja inteira** trava todos os ativos que atendem, em ordem de id. **O Admin do
  `Bloqueio` passa pelo serviço**, como o da `ParadaMovel`.
- **F** — Móvel sequencial: o pet seguinte vai numa parada posterior e tenta primeiro a van do pet
  anterior (`multiplos-pets.md` §3.3). ✅ **Vale mesmo que a vaga seguinte tenha
  outra van escolhida** — a van que já está no endereço ganha da escolha da vaga, se estiver
  livre (`docs/arch/modelagem-dados.md` §3.5.5.10).
- **G** — Remanejo e `AgendamentoEvento` são E2.5.
- **Ordem de lock completa:** `Pet` → `Fornecedor` → `ParadaMovel` → `Van`/`Profissional` → `Agendamento`;
  ✅ *(11/12/2026, T-027)* **a remarcação põe a `Reserva` entre o `Pet` e a `ParadaMovel`**
  (`Pet` → `Reserva` → `ParadaMovel` → `Van`/`Profissional` → `Agendamento`): é o que serializa
  duas remarcações da mesma reserva, que sem isso espalhariam a reserva (cada pet conferido
  contra a posição velha do outro). Bate com o *"Recebi o Pix"* e a expiração
  (`Reserva` → `Agendamento`); a criação não trava `Reserva` existente. Risco registrado
  (G125 (c)): o `remanejar_em_lote` trava intercalado, e cruzado com uma remarcação pode dar
  deadlock, traduzido para a mensagem do §10.6;
  recursos em ordem de `(inicio, id)`. ✅ **O pet não está em dois lugares** *(09/12/2026, T-013,
  opção 1 da Dúvida 1 do PR #120)*: `criar_reserva` trava os `Pet` da reserva (`FOR UPDATE`, em
  ordem de id) **antes do primeiro INSERT** e, com eles travados, recusa o pet que já tem
  agendamento ativo sobreposto, em qualquer pet shop. Fecha os dois toques em *"Confirmar"*:
  numa parada de 2 vagas com 2 vans, o mesmo pet entrava na van 1 e na van 2 — recursos
  diferentes, que nenhuma exclusion constraint compara. Ninguém mais trava `Pet` (a edição do
  pet só pega a linha no UPDATE), então o topo novo não cria espera circular. **Descartada por
  ora:** exclusion constraint por pet (`pet_id WITH =`, intervalo `&&`, status ativos) — é a
  invariante no banco (`architecture.md` §4.19), mas é migration em tabela da agenda; volta à
  mesa se a regra do serviço um dia não bastar (`architecture.md` G110). ⚠️ **Contrato:** toda
  porta nova que gravar `inicio`/`fim` de um `Agendamento` ou reativar um (remarcação, pedido de
  remarcação) trava o `Pet` e confere o pet livre, como `criar_reserva`. **O segundo toque** —
  mesmo tutor, mesmo pet shop, mesmo início **e mesmo conteúdo** (pets, serviços, observação,
  preço, endereço e volta, com a reserva inteira ativa: `checkout.e_o_mesmo_pedido`) — não vira
  erro: o confirmar leva à *"Reserva criada"* da reserva que já existe, porque o navegador mostra a
  resposta do último toque. Com qualquer diferença é pedido novo, e vale a recusa. A criação não pede `FOR UPDATE` no `Fornecedor` — não mexe no
  teto. No **móvel** o lock da van candidata vive num **savepoint**: desfeito, solta o lock e tenta
  a próxima. No **fixo** não há candidato: o profissional é o do plano,
  travado com a query escopada no fornecedor, e plano que não vale mais derruba a reserva com a
  mensagem do §10.6. ⚠️ A sequência do plano pode travar profissionais em ordem decrescente de id
  (12h a Maria, 13h o João), enquanto o bloqueio da loja trava todos por id — um deadlock possível,
  traduzido do lado da reserva; do lado do Admin do bloqueio, ainda sem tradução (achado do
  `revisor-de-agenda`, registrado como risco, sem mudança de lock). ⚠️ O
  lock é na linha do recurso, sem dimensão de horário — reserva multi-pet ainda pode cruzar com
  outra; `DeadlockDetected` é o que §10.6 já traduz.
- ✅ ***Fechar o dia e remarcar levando o Pix*** *(13/12/2026, T-035)*. **O fechamento** trava
  `Pet` → `Reserva` → `Fornecedor` (`FOR UPDATE`: serializa com a criação, que pega `KEY SHARE` nele)
  → `ParadaMovel` (móvel) ou todos os `Profissional` que atendem, por id (fixo) → **`ViagemTaxiDog` →
  `ParadaTaxiDog`** (por id) → `Agendamento` em `(inicio, id)`. A viagem e as paradas entram
  **antes** do agendamento porque *"a parada com história segura a reserva"* (`cancelamentos.md`
  §5.3) é decidida sob a trava, e o *"Cheguei"* do motorista (`_tocar`) trava viagem → paradas e só
  pega `KEY SHARE` no agendamento no `COMMIT` (a FK do evento): depois do agendamento, as duas
  cadeias fechariam um ciclo. O *"Ligar"* (`registrar_tentativa_contato`) passa a travar a parada e
  reler o pet **numa consulta nova** (um JOIN na própria trava viria do retrato de antes da
  espera) — cancelado ou expirado, recusa. **`remarcar_com_o_pix`** é porta nova que grava
  `inicio`/`fim`: `SET CONSTRAINTS ALL IMMEDIATE` → `Pet` (só os vivos, T-063) → `Reserva` original →
  `ReservaFechada` → INSERT da `Reserva` nova (`KEY SHARE` no `Fornecedor`) → `ParadaMovel` →
  `Van`/`Profissional` → `Agendamento`, com o pet livre conferido como na criação. Riscos
  registrados: `architecture.md` G137 (a) (remanejo em lote) e (b) (sem teste com threads).
- ✅ ***A viagem do taxi dog trava o motorista antes*** *(13/12/2026, T-091 — G134)*. Montar a
  viagem (`criar_viagem`) pega **`KEY SHARE` no `Fornecedor`** (com `SET CONSTRAINTS ALL
  IMMEDIATE`), depois o **`Profissional`** (o motorista, relido sob a trava: é a linha travada que
  se confere — dirige, ativo), e só então insere a viagem. *"Trocar motorista ou veículo"* trava o
  **`Profissional` antes da `ViagemTaxiDog`**. É a ordem do fechamento (`Fornecedor` →
  `Profissional` → `ViagemTaxiDog`): sem o `KEY SHARE` no topo, a FK adiada da viagem pediria o
  Fornecedor só no `COMMIT`, segurando o motorista, enquanto o fechar o dia segura o Fornecedor e
  espera as pessoas — deadlock (achado do `revisor-de-agenda`, com teste). O trigger
  `motorista_sem_banho_no_horario` trava a pessoa de novo, no-op para quem já a travou.
  **Tirar uma função ou desativar** (`funcoes_do_profissional.conferir_mudanca_de_funcao`, o
  Admin do Profissional) trava a mesma linha antes de procurar banho ou viagem por terminar.
- ⚠️ **Toda constraint imediata na criação — `SET CONSTRAINTS ALL IMMEDIATE`, não só as duas de
  §10.2.** A FK do Django é `DEFERRABLE INITIALLY DEFERRED`, e o lock implícito dela (`KEY SHARE` na
  linha referenciada) só entraria no `COMMIT`, **fora da ordem da cadeia**: a reserva, já segurando a
  `Van`, esperaria o `Fornecedor`, que `desativar_van`/`editar_parada` seguram com `FOR UPDATE`
  enquanto esperam a `Van`/`Parada` — deadlock, que o teste de concorrência reserva × `desativar_van`
  pegou na primeira rodada. Imediata, a FK trava o `Fornecedor` no **primeiro INSERT (a `Reserva`)**,
  no topo da cadeia. Os nomes das duas constraints continuam contrato — do remanejo (E2.5) e dos
  testes.
- **Parâmetros (`architecture.md` §4.12):** registro único em `nucleo/parametros.py` — nome, valor e seção do documento —
  lido por `parametro("NOME")`, **sem** override por settings/env: o mesmo valor em teste, dev e
  produção; mudar é um commit. O acessor é o ponto único para trocar a fonte por tabela editável
  depois (G11) sem mexer em quem chama. Constante de **estrutura** (o passo de 30 min da grade) não é
  parâmetro e não mora lá.
 
### 10.10 Decisões de construção da E2.5
 
Eventos (`docs/arch/modelagem-dados.md` §3.7.5), máquina de estados (`docs/arch/modelagem-dados.md` §3.7.2) e remanejo — o que o §10.9 G deixou marcado.
 
#### 1 — O log é append-only **por trigger no banco**, não por convenção de código
 
`AgendamentoEvento` é a prova de quem-fez-o-quê numa contestação (`docs/arch/modelagem-dados.md` §3.7.5). Promessa em
docstring não sobrevive a um `.update()` distraído três etapas à frente, então a recusa
desce para o banco: um trigger `BEFORE UPDATE OR DELETE ... FOR EACH ROW` que levanta
exceção. É a primeira `RunSQL` do projeto — com `reverse_sql`, como toda migration daqui.
 
> ⚠️ **`TRUNCATE` fica livre de propósito.** Trigger de linha não dispara em `TRUNCATE`, e é
> justamente `TRUNCATE` que o teardown de teste `transaction=True` e o `flush` usam. Bloquear
> também o `TRUNCATE` quebraria os testes de concorrência da E2.3 e da E2.4.
 
> ⚠️ **Consequência obrigatória: as FKs do evento são `PROTECT`.** `SET_NULL` emitiria
> `UPDATE` e `CASCADE` emitiria `DELETE` na tabela de log — e o trigger transformaria "apagar
> um usuário" em erro de banco. Combina com `docs/arch/seguranca-lgpd.md` §16.4: conta se anonimiza, não se apaga.
 
**`ERRCODE = 'restrict_violation'` e `CONSTRAINT = 'agendamento_evento_append_only'` no
`RAISE`**, para a violação chegar como `IntegrityError` com `diag.constraint_name`
preenchido — igual às outras travas da agenda, e legível pelo mesmo helper de teste.
 
#### 2 — Transições numa tabela única, e `tipo` não repete o status
 
A máquina do `docs/arch/modelagem-dados.md` §3.7.2 vira **um dicionário só** no serviço (`TRANSICOES`), fonte única do que é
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
 
A E2.5 muda status e grava log; **estorno, retenção e `MovimentoFinanceiro` são E5** (`docs/arch/financeiro.md` §14). O
que nasce agora é o número que a E5 não conseguiria recomputar depois — o corolário de
captura do `architecture.md` §4.13.
 
```
dados["antecedencia_minutos"] = (agendamento.inicio − agora()) em minutos
```
 
**Contra `inicio`, nunca contra `inicio_previsto`** (`architecture.md` §4.17, `docs/arch/modelagem-dados.md` §3.6.9): a âncora é o que foi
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
horário combinado — é `docs/arch/modelagem-dados.md` §3.7.6 e fica fora da E2 inteira.**
 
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
> fornecedor, e remanejar é o ato dele de **sobrepor a própria declaração** (`architecture.md` §4.21) — bloquear
> seria o sistema discutindo com quem já decidiu. O que continua valendo é o que ele não pode
> desfazer: a trava de sobreposição no banco e a aptidão do recurso (ativo, do mesmo
> fornecedor, **atende** — `docs/arch/modelagem-dados.md` §3.2: quem só dirige não dá banho) —
> ✅ *(13/12/2026, G134)* e a pessoa não estar dirigindo o taxi dog naquele horário.
 
**Remanejar para o recurso que já está lá é no-op silencioso, sem evento** — senão salvar o
form do Admin sem tocar no campo viraria erro.
 
#### 5 — `confirmacao` nasce `AGUARDANDO`, e a E2.5 não escreve nela
 
O campo entra agora porque é do `docs/arch/modelagem-dados.md` §3.7.1 e porque o painel o exibe; **quem o escreve é o motor de
notificações (E6, `docs/arch/motor-notificacoes.md` §15)**. `NAO_RESPONDEU` é materializado, não derivado — e a confirmação
continua sendo **termômetro, não portão**: ela não participa de nenhuma transição.
 
**Descartados:** `tipo` do evento espelhando o nome do status (dois campos para o mesmo fato)
· antecedência em coluna própria (`docs/arch/modelagem-dados.md` §3.7.7 pede coluna para o que é **computado em massa**; a
retenção é por agendamento) · antecedência em horas com float (arredondamento na borda das 4h)
· `remanejar` conferindo no `COMMIT` de quem chama (500 no Admin, contra §10.6) · permitir
criar `Agendamento` pelo Admin (segunda porta em volta de `criar_reserva`).
