# Status — auditoria de 14/11/2026

## Situação em 25/11/2026

> Retrato curto, da fila (`docs/fila.md`) e do Git — **não é uma nova auditoria**: as medições dos
> §1–§4 são de 14/11 e não foram refeitas.

- **Feitas desde a auditoria** (conforme a fila): T-001 a T-010, T-044, T-046, T-052 a T-056,
  T-058 a T-061 e T-068. Base e infra (pre-commit, hook de abertura, allowlist, branch remota
  como "em andamento", fila sem supervisão), marca e tokens, seed e ambiente de demonstração,
  grade do fixo (melhor distribuição de pets e profissionais), cartão do Pet Shop, uuid público
  do `Fornecedor`, busca do visitante anônimo, bairros do ABC curados (G55, 24/11) e a regra única
  "a região é ela ou um bairro filho" em `regioes/services.py` (T-010, G47, 25/11). **A T-057
  continua `a fazer`.**
- **E3.5 em andamento.** **O fixo agenda pela tela** desde a T-007: o Pet Shop entra na escolha
  de horário, sem o antigo `MENSAGEM_FIXO` do §1. Checkout (T-013) e agenda do dia (T-017)
  continuam por fazer.
- **Próximas, na ordem física da fila:** T-062 → T-011 → T-012 → T-057 → **T-069**
  *(antes da T-013 desde 25/11)* → T-013 → T-080 → T-014 → T-015 → T-016 → T-017.
- **25/11/2026:** o worker roda **só local** até o teste (T-021); nada é pago antes do teste — o
  que liga no início dele se decide na T-043 (G82, G83). O arquivo das telas passou a ser
  `docs/telas.md`.

> **Foto do repositório em `09c35df`**, feita para alimentar a fila (`docs/fila.md`).
> **Nada foi corrigido** — só medido. Classificação: **feito** · **parcial** · **só no doc** ·
> **só no código**. Prova sempre em `[arquivo:linha]` ou commit. Os testes **não foram
> rodados** nesta auditoria; "tem teste" significa que o teste existe, não que passa agora.
> Os achados vieram de leitura por três agentes e as provas mais pesadas foram conferidas à mão
> (C5, C6, `MENSAGEM_FIXO`, `ATRASO_INFORMADO`, `docs/arch/telas.md` §17).
>
> ✅ **15/11/2026:** cada lacuna do §10 aponta a tarefa da fila (`L1 → T-007`); L14 e L15
> resolvidas; seção nova **§11 "Antes do oficial (sem código)"**. As medições não foram refeitas.

## 1. Resumo *(retrato de 14/11)*

- **E0–E3: feitas.** E3 fechou como serviço; telas só no Admin nas E1/E2, por decisão.
- **E3.5: parcial.** C1–C4 existem; **C5 (checkout) e C6 (agenda do dia) são placeholders**, mas
  `architecture.md:2713` diz *"✅ fechado em 25/09/2026"* — o fechamento é falso.
- **O fixo não funciona na tela.** Domínio e seed estão prontos; a escolha de horário trava em
  `MENSAGEM_FIXO` [agendamentos/views.py:39,248]. O código ainda trata o fixo como onda 2.
- **E4: só no doc.** Existe `PadraoParadaMovel`; não há fila, deslize, custos nem rateio.
- **Marca: nada implementado.** 91 cores cruas, 12 "Pet Hub" à mão, sem `@theme`, sem fonte.
- **`deslocamento_medio_minutos` existe**, mas só o seed de lojas fixas o preenche.

## 2. Etapas *(retrato de 14/11)*

| Etapa | Classe | Prova | Observação |
|---|---|---|---|
| E0 fundação | feito | `913b5b9` `effed0f` `9ed2be2` · `render.yaml` · `.github/workflows/ci.yml` · `.githooks/pre-commit` · `nucleo/views.py:10` | monitor de uptime ⬜ (`architecture.md:2290`); `/health/` só checa o banco (G35) |
| E1 cadastros e catálogo | feito | `a9774b8` `de2e511` `0cfd2a2` `360ca6f` · `tests/test_{contas,fornecedores,pets,regioes,catalogo}.py` | tela é o Admin, por decisão |
| E2 agenda e concorrência | feito | `5459b25` `bfdb128` `5d64077` `26b5f65` · `tests/test_{disponibilidade,parada_movel,reserva,eventos,remanejo}.py` | `services/remarcacao.py` é só docstring (G44) |
| E3 busca e reserva | feito | `399d2b3` `ea7aa56` `a27f3f8` `ac6f6f8` · `tests/test_{composicao,snapshot,busca,aceite_e3}.py` | fechada como serviço |
| **E3.5 telas** | **parcial** | C1 `a344db8` · C2 `bd6ef3b` · C3 `c826b76` · C4 `03410fd` `d85f736` | C5 e C6 placeholders (§3) |
| E4 vagas, fila, custos | só no doc | `PadraoParadaMovel` [agendamentos/models/parada_movel.py:73] | sem gerador de roteiro, `ordem_fila`, custos, alerta de horizonte |
| E5–E7 | só no doc | `financeiro/` e `notificacoes/` vazios | fora do escopo desta foto |

## 3. Telas da E3.5 *(retrato de 14/11)*

| Tela | Rota · view | Teste | Estado |
|---|---|---|---|
| C2 busca | `/busca/` · `busca` | `tests/test_tela_busca.py` | existe |
| C3 carrinho | `/fornecedores/<uuid>/carrinho/` · `carrinho` | `tests/test_tela_carrinho.py` | existe |
| C4 horário | `/fornecedores/<uuid>/horario/` · `escolher_horario` | `tests/test_tela_horario.py` | **só móvel** |
| **C5 checkout** | `/fornecedores/<uuid>/confirmar/` · `confirmar` [agendamentos/views.py:358] | indireto | **placeholder** — só GET, não chama `criar_reserva`, *"Confirmação e pagamento em construção"* [templates/carrinho/confirmar.html:16]. Sem *"esse horário acabou de ser ocupado"* |
| **C6 agenda do dia** | `/painel/agenda/` [fornecedores/views.py:7] | só 200/403 [tests/test_acesso.py] | **placeholder** — *"Em construção"* [templates/painel/agenda_do_dia.html:7] |

> ⚠️ **C6 é a contrapartida obrigatória do N3** (o fornecedor não recebe WhatsApp). Continua
> sem existir.

## 4. O fixo de ponta a ponta *(retrato de 14/11)*

**Funciona (domínio e seed):** `seed_demo` cria 6 lojas fixas com profissionais, regra de
disponibilidade e catálogo [nucleo/management/commands/seed_demo.py:394-479], inclusive um
"fixo lotado" [:760-775]. `horarios_livres_fixo` [agendamentos/services/disponibilidade.py:131].
`criar_reserva(ItemFixo)` [agendamentos/services/reserva.py:90,259]. Busca e preço do fixo
[agendamentos/services/busca.py]. Carrinho não distingue o tipo.

**Quebra ou não existe:**

> ✅ *16/11/2026 — T-006:* o G45 e o *"cabem os dois?"* estão fechados —
> `horarios_reservaveis_fixo` (`agendamentos/services/horarios_fixo.py`) compõe na data,
> aplica a janela de antecedência e responde `cabem` / `para_todos`. **Nenhuma tela o chama
> ainda** — é a T-007. A tabela abaixo é o retrato de 14/11.
>
> ✅ *24/11/2026 — T-007:* a tela de horário chama o serviço. O Pet Shop mostra **um dia por
> vez** em Manhã e Tarde, com "em sequência", "ao mesmo tempo" e "só {o pet}". A sessão guarda
> os passos que o tutor viu e relê a grade a cada leitura. O `confirmar` mostra a loja em
> "Onde". `MENSAGEM_FIXO` saiu. Falta a busca (T-008).

| Ponto | Prova |
|---|---|
| Escolha de horário do fixo cai em *"ainda não recebe agendamento pelo Pet Hub"* | [agendamentos/views.py:39,248] · teste que crava o oposto do que a onda 1 pede: [tests/test_tela_horario.py:418] |
| "Escolher horário" aparece no fixo e leva ao beco | [templates/carrinho/_rodape.html:5] |
| **G45** — `horarios_livres_fixo` não aplica `janela_de_antecedencia()`; o checkout recusa o que a grade ofereceria | [disponibilidade.py:131-187] × [reserva.py:440-451] |
| Nenhuma tela chama `horarios_livres_fixo` | só `reserva.py`, seed e testes |
| Multi-pet no fixo: "cabem os dois?" sem resposta | G45 (c) |
| A busca não mostra horário nem endereço do fixo | [templates/busca/_resultados.html:11-16] |

**Onde o código assume van:** `agendamentos/horario.py` (`Horario.parada`, `vagas_livres_movel`) ·
`agendamentos/carrinho.py` (`Escolha(parada_id, …)`, descarta escolha sem parada ou sem endereço;
docstring "endereço onde a van atende" `:160`) · `views.py` (`_sem_grade` exige
`ATENDIMENTO_MOVEL`; `_escolher_horario_post` faz `get_object_or_404(ParadaMovel)`; `confirmar`
lê parada) · templates `carrinho/horario.html:27,34-49`, `carrinho/confirmar.html:11,13` ("Onde"
= endereço do tutor, que no fixo não é onde o atendimento acontece), `busca/_resultados.html:12,15`
· filtro `proxima_vaga` em `nucleo/templatetags/apresentacao.py`.

## 5. Gs abertos

Gatilhos de negócio, financeiros, de piloto ou de marca (G1–G8, G11–G18, G20, G22, G23, G25–G28,
G30–G32) estão **só no doc** e o gatilho ainda não chegou — nenhum código esperado.

| G | Classe | Prova | Observação |
|---|---|---|---|
| G21 | só no doc | `latitude` em `contas/migrations/0002` | nenhum geocodificador |
| G24 | parcial | `gerar_matriz` em `catalogo/services.py` (`c934de7`) | serviço sim, tela de lote não |
| G29 | só no doc | — | latência, ninguém mediu · antes de ligar o tracing, ver A20 (T-040) |
| G33 | só no doc | `requirements.txt:3` | gatilho é a E4 |
| G35 | só no doc | [nucleo/views.py:10-16] | `/health/` só banco |
| G36–G38 | só no doc | `config/settings.py:65-70,189` · `render.yaml` | batem com o doc |
| G39 | só no doc | [agendamentos/models/parada_movel.py:32] · [contas/services.py:15] | divergência de critério presente |
| G40 | feito (alerta) | `_post_clean` em `agendamentos/admin.py`, `fornecedores/admin.py` · [tests/test_remanejo.py:331] | alarme de versão do Django |
| G44 | só no doc | `services/remarcacao.py` (1 linha) | remarcação não existe |
| ~~G45~~ | **feito** | `agendamentos/services/horarios_fixo.py` · `tests/test_horarios_fixo.py` | ✅ *16/11/2026 (T-006)*: (a)(b)(c) fechados; G66 registra o limite da atribuição |
| ~~G66~~ | **feito** | `agendamentos/services/horarios_fixo.py` (`_plano_paralelo`, `_plano_sequencial`) · `_agendar_fixo` em `agendamentos/services/reserva.py` · `tests/test_horarios_fixo.py` | ✅ *24/11/2026 (T-060)*: a grade devolve o plano; o checkout confere o plano exato |
| G46 | só no doc | [fornecedores/admin.py:158-200] fora do form · modelo certo em [agendamentos/admin.py:37-55] | sem teste de "erro no campo, não 500" |
| ~~G47~~ | **feito** | `regioes/services.py` (`regiao_esta_em`, `q_regiao_esta_em`) · `tests/test_regiao_esta_em.py` | ✅ *25/11/2026 (T-010)*: a busca, a reserva e `_sem_grade` usam a regra única |
| G49 | só no doc | [reserva.py:183] | `ultima_observacao` sem filtro de fornecedor |
| G50 | só no doc | `architecture.md:1698` · `orquestracao` §10 | sem branch protection, sem workflow de merge — a regra é do agente |
| ~~G48~~ | **feito** | `fbd93cd` · [catalogo/services.py:292-317] (`_celula_do_servico` lê `celulas_oferecidas`) · [tests/test_composicao.py:425] · [tests/test_reserva.py:360-400,468,488] | recusa serviço bloqueado e desativado |

## 6. O "CONFERIR" do §9 da orquestração

| Item | Classe | Prova |
|---|---|---|
| skill `nova-entidade` | feito | `.claude/skills/nova-entidade/SKILL.md` · `dac6fbc` |
| skill `migration-segura` | feito | `.claude/skills/migration-segura/SKILL.md` · `dac6fbc` |
| `revisor-de-agenda` em uso — ✅ *resolvido em 15/11 (L14): o registro é o campo "Revisores" da fila* | **só no doc** | agente existe (`d808c27`); `git log --grep revisor` não o cita. O que há na E2 é *ultrareview* (`9d4cc84` `b20c342` `26b5f65`), que não é o subagente. **Pode ter sido usado sem registro** — o repositório não prova |
| plugin `design` religado — ✅ *resolvido em 15/11 (L15): não religa; UX vem dos mocks + `marca-identidade.md`* | **não** | `enabledPlugins` do user não o lista; ausente de `installed_plugins.json`. A orquestração `:117` ainda diz *"UX vem do plugin design"* |

## 7. Marca no frontend

> ✅ *16/11/2026 — T-002:* `BRAND`, context processor, `@theme`, fonte e logo existem; nenhum
> "Pet Hub" de tela sobra (`tests/test_marca.py` vigia templates e strings de Python). As
> cores cruas e o toque seguem abertos — **T-003**. Os números abaixo são o retrato de 15/11.

> ✅ *17/11/2026 — T-003:* **nenhuma cor crua** sobra em `templates/` nem em `nucleo/` (eram
> 115, não 91), e **todo controle clicável tem `min-h-toque`**: 48 px no tutor e 56 px no
> balcão, pelo `data-registro` do `<body>` (`marca-identidade.md` §3.4). `tests/test_frontend.py`
> vigia as duas regras, com controle positivo. **Achado:** o Tailwind v4 varria o repositório
> inteiro, inclusive `docs/mocks/`, e o `output.css` carregava classe de mock. Com
> `source(none)` caiu de 30,9 KB para 13,4 KB. **Fica aberto:** o corpo de 16 px do tutor
> (`text-sm` → `text-base`, 43 pontos) e a escala do balcão (§3.3). A T-003 trocou só cor e
> área de toque.

> Escopo: 13 templates em `templates/` e 1 CSS fonte (`static/css/input.css`, 3 linhas).
> `output.css` e `.venv` fora.

| Medida | Número |
|---|---|
| Classes de cor crua do Tailwind | **91** em 13 templates |
| Cores hex (templates / CSS fonte) | 0 / 0 |
| "Pet Hub" à mão em template | **10** (9 em `<title>`/texto + logo `base.html:12`) |
| "Pet Hub" em texto de tela vindo de Python | **2** [agendamentos/views.py:37,39] |
| `BRAND` em settings ou context processor | não existe (`config/settings.py:123-126`: só `request`, `auth`, `messages`) |
| `@theme` | não existe |
| Fontes carregadas | **nenhuma** (pilha sans padrão do Tailwind; único `<link>` é `base.html:7`) |
| Controles clicáveis < 48px | ~14 explícitos, até ~25 (estimativa por grep, não medição em tela) |

**Cores:** só slate, teal, amber e red. Top: `text-slate-700` 14 · `text-slate-600` 14 ·
`text-teal-700` 9 · `text-amber-800` 7. Arquivos: `carrinho/horario.html` 21 · `base.html` 13 ·
`busca/_resultados.html` 9 · `carrinho/_bloco.html` 8 · `registration/login.html` 7. O teal-700
é o "primário" improvisado; amber vira aviso, red vira erro.

**Toque:** nenhum template usa `h-12`/`min-h-12`/`py-3`. Botão principal é `px-4 py-2` (~40px)
em 5 CTAs (`login.html:29` · `_rodape.html:5` · `horario.html:65` · `busca.html:34` ·
`_bloco.html:37`); pílulas `px-3 py-1` (~28px); links de texto sem padding (~20px: `base.html:16`
"Sair", `_bloco.html:6` "Tirar"). `text-sm` (14px) em 43 pontos, e o corpo do tutor pede 16px.
Checkboxes sem tamanho em `busca/_servicos.html:7` e `carrinho/_bloco.html:19`.

**Riscos da troca:** `tests/test_frontend.py` tem 2 asserts de classe crua; testes com o texto
"Pet Hub" quebram. **Concordância:** a marca é feminina — *"do Pet Hub"* vira *"da Auzza"*
[403.html:7] [carrinho.html:28] e *"pelo Pet Hub"* vira *"pela Auzza"* [views.py:39];
`{{ BRAND.name }}` sozinho não resolve. O logo é texto (`base.html:12`); não existe `static/img`.
`input.css` tem `@source "../../nucleo"`, o que indica classe vinda de Python — o grep não achou.

## 8. Motivo do atraso (N9) e a fila

- **A E4 não começou no código.** Só comentários e docstrings mencionam fila ou deslize
  [nucleo/tempo.py:12] [agendamentos/services/eventos.py:13,65,91].
- **`inicio_previsto`** existe em `Agendamento` [agendamentos/models/reserva.py:202]
  e na migration `0002`. **Nenhum código de produção escreve nele**; só
  [tests/test_eventos.py:236].
- **`AgendamentoEvento`** existe, *append-only* por trigger [agendamentos/models/eventos.py:92].
  `TipoEvento` tem CRIADO, TRANSICAO, REMANEJADO, REAGENDADO [eventos.py:34-40].
  **`ATRASO_INFORMADO` não existe** — só em docs (`architecture.md:1019`, `notificacoes.md:349`).
- **`Fornecedor.deslocamento_medio_minutos` existe** [fornecedores/models.py:74], migration
  `fornecedores/0001_initial.py:51` → **não é campo novo; `architecture.md:528` não dispara a
  lista de parada.** Mas: o comentário diz *"só relevante para FIXO"* [models.py:73], o `clean`
  não o exige nem valida para o móvel, e o **seed só o preenche em duas lojas fixas com
  veículo** [seed_demo.py:442,465]. **Nenhum móvel tem valor — e sem valor a medição de
  "trânsito" nunca confirma.**
- **Faltam para o N9:** declaração "Trânsito pesado hoje" por van e por data (sem model) ·
  `ATRASO_INFORMADO` · `MensagemEnviada.template` com a variante (`docs/arch/motor-notificacoes.md` §15.2) · um produtor de
  `inicio_previsto`. O deslize do N5 (≥20 min, +30, 1h30) também não existe — esperado, é E4.

## 9. Divergências doc × código

1. **`docs/arch/telas.md` §17 "✅ fechado em 25/09"** [architecture.md:2713] × C5 e C6 placeholders. A regra *etapa
   não fecha sem tela* (`docs/arch/telas.md` §17.4) está violada.
2. **`claude/ambiente-desenvolvimento.md:482-487`** diz que `testar-telas.md` "já testa C2…C6";
   o próprio `claude/testar-telas.md:5-8` tem só a seção do seed e `:127` admite a agenda como
   placeholder.
3. **Fixo na onda 1** (14/11) × `MENSAGEM_FIXO` e o comentário *"fixo… são onda 2"*
   [views.py:248]. O `architecture.md:2928` já marca o trecho como "Superado em 14/11" — **o
   código está atrás do doc.**
4. **`orquestracao:117,452`** contam com o plugin `design`, não habilitado.
5. **Seed × `testar-telas.md`:** o seed cria 6 lojas fixas, mas ninguém as testa no navegador —
   a tela trava em `MENSAGEM_FIXO`.
6. **`deslocamento_medio_minutos`**: decisão de 14/11 diz que vale para o móvel; código e
   comentário dizem só fixo/taxi dog.

## 10. Lacunas para a fila

> **Rascunho agrupado por dependência técnica — não é prioridade de produto.** Quem ordena e
> decide `merge: auto|manual` é a Thábata (`orquestracao` §10.3, §10.5). A coluna *Para?*
> aponta o item da lista de parada (§10.4) provável, quando há.

> ✅ *16/11/2026 — T-004:*
> - **L6 feito.** `claude/testar-telas.md` ganhou o cenário `seed_demo --teste` e o roteiro por
>   perfil e aparelho. Os passos de C5 e C6 ficam marcados como "ainda não", com a tarefa de cada
>   um: T-013 e T-017.
> - **L10, parte do seed, feita.** Todo móvel sai do seed com `deslocamento_medio_minutos`. O
>   comentário e o `clean` continuam com a **T-026**.
>
> ✅ *24/11/2026 — T-007:* **L1 feito.** O Pet Shop agenda pela tela de horário (§4, nota de
> 24/11).
>
> As linhas da tabela abaixo ficam como estavam, no retrato de 15/11.

| # | Lacuna | Referência | Para? |
|---|---|---|---|
| L1 → **T-007** | **Fixo na tela de horário**: grade do fixo, `Escolha` sem parada, `confirmar` sem parada, texto de "Onde" (loja × endereço do tutor); remover `MENSAGEM_FIXO` e inverter o teste `test_fornecedor_fixo_ainda_nao_tem_grade` | G45 · `docs/arch/modelagem-dados.md` §3.5 | teste existente contradiz o doc (item 5) |
| ~~L2 → **T-006**~~ | ~~**G45 (a)(b)(c)**: serviço único de "horários reserváveis do fixo" que aplique `janela_de_antecedencia()` e responda "cabem os dois pets?"~~ ✅ **feito em 16/11/2026 (T-006)** — `agendamentos/services/horarios_fixo.py` (`horarios_reservaveis_fixo`); limite da atribuição no G66 | G45 | agenda → `revisor-de-agenda` |
| L3 → **T-013** | **C5 checkout (sem pagar)**: `POST` que chama `criar_reserva`, *"esse horário acabou de ser ocupado"*, `[14h só o Thor]`, tela de reserva criada | `docs/arch/telas.md` §17 · CLAUDE.md | concorrência → `revisor-de-agenda` |
| L4 → **T-017** | **C6 agenda do dia** *(revisto em 14/11, telas)*: primeira tela do painel, **só leitura**, atualiza a cada 60 s com aviso **"Sem conexão"**, rótulos "Confirmado" · "Não confirmado" · "Sem resposta" · "Pagamento pendente" · "Livre" · "↳ continua", selo **"1ª vez"** (cliente novo neste pet shop), layouts por van / por profissional | `docs/arch/telas.md` §17.11.5 · `architecture.md` §4.23.1 caso 8 · N3 (G56) | — |
| ~~L5~~ | ~~**Reabrir o `docs/arch/telas.md` §17**: corrigir *"fechado em 25/09"* e a frase de `ambiente-desenvolvimento.md:482`~~ ✅ **feito em 15/11/2026** — cabeçalho do `docs/arch/telas.md` §17 e `ambiente-desenvolvimento.md:487` corrigidos | `docs/arch/telas.md` §17.4 | só doc |
| L6 → **T-004** | **`testar-telas.md`**: roteiro tela a tela de C2…C6, fixo e móvel | `claude/testar-telas.md` | só doc |
| ~~L7 → **T-002**~~ | ~~**Marca — infraestrutura**: `BRAND` + context processor, `@theme` com os tokens (incluindo os tamanhos de 22 e 28 px dos mocks, *14/11*), fonte, logo; trocar os 12 "Pet Hub" (com a concordância feminina)~~ ✅ **feito em 16/11/2026 (T-002)** — `nucleo/marca.py` + context processor, `{{ BRAND.de }}`/`{{ BRAND.por }}` pela concordância, logo em texto até a arte final | `marca-identidade.md` · `architecture.md` §6 | **toca `settings.py`** |
| ~~L8 → **T-003**~~ | ~~**Marca — troca mecânica**: 91 cores cruas → tokens; 2 asserts em `test_frontend.py`~~ ✅ **feito em 17/11/2026 (T-003)** — 115 classes cruas (a contagem de 15/11 era 91) viram token; `test_frontend.py` vigia a ausência | `marca-identidade.md` §3 | — |
| ~~L9 → **T-003**~~ | ~~**Alvo de toque 48px (tutor) / 56px (balcão)** nos ~14–25 controles~~ ✅ **feito em 17/11/2026 (T-003)** — token `min-h-toque`, valor decidido pelo `data-registro` do `<body>` | `ambiente-desenvolvimento.md` (frontend) | — |
| L10 → **T-004 · T-026** | **`deslocamento_medio_minutos` para o móvel**: comentário, validação no `clean`, seed dos móveis | `docs/arch/modelagem-dados.md` §3.5.4 | só se virar obrigatório (aí é constraint) |
| L11 → **T-020** | **G46**: validação do Admin de `Van`/`Veiculo`/`AtendimentoRegiao` no `clean()` + teste "erro no campo, não 500" | G46 | — |
| ~~L12 → **T-010**~~ | ~~**G47**: unificar `_cobre_a_cidade` × `_endereco_cai_na`~~ ✅ **feito em 25/11/2026 (T-010)** — `regioes.services.regiao_esta_em` e `q_regiao_esta_em` | G47 | — |
| L13 · *gatilho, sem tarefa* | **G49**: filtro de `ultima_observacao` por fornecedor | G49 | gatilho revisto em 14/11: **durante o piloto**, no primeiro relato de texto fora de contexto |
| ~~L14~~ | ~~**Registro de uso do `revisor-de-agenda`** — ou decidir que o §9 do doc está resolvido~~ ✅ **resolvido em 15/11/2026** — o registro de uso passa a ser o campo **"Revisores"** de cada tarefa da fila | orquestração §9 | — |
| ~~L15~~ | ~~**Plugin `design`**: religar ou tirar de `orquestracao:117,452`~~ ✅ **resolvido em 15/11/2026** — tirado da orquestração; a UX vem dos mocks validados (`docs/mocks/`) + `marca-identidade.md` | orquestração §9 | — |
| L16 → **T-026** | **N9 / E4 (motivo do atraso)**: `ATRASO_INFORMADO`, declaração "trânsito pesado" por van e data, produtor de `inicio_previsto`, `MensagemEnviada.template` | `notificacoes.md` §6.4 · `docs/arch/modelagem-dados.md` §3.7.5, `docs/arch/motor-notificacoes.md` §15.2 | migration de tabela nova passa; **depende da E4** |
| L17 · *gatilho, sem tarefa* | **G50**: rever o merge automático ~~antes do piloto com tutor real~~ **antes do oficial** *(gatilho do G50 desde 15/11; aqui corrigido em 19/11, T-061 — até lá, merge sem toque nas tarefas `auto`)* | `architecture.md` §7, G50 | — |
| L18 → **T-037** | **G53 — carrinho com bloqueado/indisponível ~~em cinza~~ com o motivo, sem esmaecer** *(14/11, telas · "sem esmaecer" em 22/11)*: leitura nova ao lado de `servicos_oferecidos`, sem mexer nela (a busca e a composição dependem de ela trazer só o oferecido) | G53 · `catalogo-servicos.md` §6.2 | **função nova na camada de serviço** (`docs/arch/telas.md` §17.3) |
| L19 → **T-037** | **G54 — `Pet.sexo` no texto** *(14/11, telas)*: filtro do/da/de ao lado de `artigo`, trocar os *"o {{ pet.nome }}"* fixos, "Subtotal · Mel"; a tela de cadastro do pet vem depois | G54 · `marca-identidade.md` §5.2.1 | — |
| L20 → **T-009** | **G55 — curar `Regiao` tipo `BAIRRO`** *(14/11, telas)*: ~~faixas de CEP por bairro~~ bairros das três cidades, antes do piloto · ✅ *24/11 (T-009): só os nomes, sem faixa de CEP por bairro. O bairro do endereço vem do texto do ViaCEP, e o desconhecido fica na cidade e é contado em `BairroNaoReconhecido` (§3.8.1, revisão de 24/11). O centroide foi para a T-039* | G55 · `docs/arch/modelagem-dados.md` §3.8.1, §3.8.2 | migration de dados |
| L21 → **T-011** | **Taxi dog na onda 1** *(14/11, telas)*: campo `taxi_dog` + valor na `Reserva` (0 = incluso), declaração de três estados no `Fornecedor`, linha própria no carrinho e o estado "fora do seu bairro" | `docs/arch/modelagem-dados.md` §3.5.4, §3.6.2 | **migration de coluna** · dinheiro → `revisor-financeiro` |
| L22 → **T-008 · T-012** | **G57 — busca das telas** *(14/11, telas)*: taxi dog e bairro no `ResultadoBusca`, filtro de tipo só com 2+ tipos, cartão sem km, sem resultado sem afirmar o motivo · ✅ *24/11 (T-008): bairro no cartão do Pet Shop (`endereco_bairro_texto`, na tela, sem mexer no `ResultadoBusca`) e filtro Todos · Pet Shop · Pet Móvel só com 2+ tipos; falta o taxi dog (T-012)* | G57 · `docs/arch/modelagem-dados.md` §3.8.6 | **função nova na camada de serviço** (`docs/arch/telas.md` §17.3); depende de L20 |
| L23 → **T-028** | **Van escolhida na vaga** *(14/11, E4)*: `ParadaMovelVan` e `PadraoParadaMovelVan` (PROTECT, UNIQUE, sem backfill); trava em `conferir_parada` sob o `FOR UPDATE` do `Fornecedor`; `criar_reserva` em duas fases (plano sem lock → trava em `(inicio, id)`, savepoint); `vagas_livres_movel` na ordem de preferência; gerador copia escolhas sem nunca falhar; `desativar_van` com só escolhas futuras; "Previsto · Foi" no painel | `docs/arch/modelagem-dados.md` §3.5.5.2, §3.5.5.10, `docs/arch/concorrencia-agenda.md` §10.8 D1, `docs/arch/concorrencia-agenda.md` §10.9 F · G59 | **migration de tabela nova** · agenda → `revisor-de-agenda` |
| L24 → **T-014** | **Conta do tutor** *(14/11, telas)*: auth por celular **ou** e-mail; celular e e-mail únicos (hoje `PerfilCliente.telefone` não é único); rate limit no login (`docs/arch/seguranca-lgpd.md` §16.6); reset de senha por e-mail; sessão que preserva busca e carrinho | `docs/arch/telas.md` §17.11.8, `docs/arch/seguranca-lgpd.md` §16.6 · G60 | **migration de constraint** · segurança → `revisor-de-seguranca` |
| L25 → **T-019** | **Catálogo em lote sem multiplicadores** *(14/11, revê o K6)*: trocar `catalogo.services.gerar_matriz` por preço e tempo **por porte** + acréscimo por pelagem (tempo sempre; valor só com "Cobro a mais por pelagem"); **regerar mantém os ajustes à mão** — hoje não há como saber quais células foram ajustadas | `catalogo-servicos.md` §5.6 · `docs/arch/modelagem-dados.md` §3.4.4, `docs/arch/telas.md` §17.11.14 · G24 | **provável migration** (marca de célula ajustada à mão) · teste existente do gerador muda |
| L26 → **T-024** | **Origem `MUDANCA_AGENDA_FORNECEDOR`** *(14/11, G61)*: valor novo no enum `Origem` (`agendamentos/models/eventos.py`); cancelamento por pedido de remarcação com estorno integral; remarcação que **não** consome as 2 tardias; fora da confiabilidade do fornecedor e separada nos relatórios. Entra com a tela de Vagas/Horários (E4) | `docs/arch/modelagem-dados.md` §3.7.4 · `cancelamentos.md` §5.5 · G61 | **migration de choices** · dinheiro → `revisor-financeiro` |

## 11. Antes do oficial (sem código)

> *15/11/2026.* O MVP roda primeiro como **teste não oficial** — Studio Pet Móvel, o Pet Shop
> fixo de colegas (G23) e dados fictícios no ambiente de demonstração (`architecture.md` §6,
> linhas de 15/11). **O lançamento oficial só vem depois desta lista.** Nenhum item é tarefa da
> fila: são decisão, contrato, conta ou configuração fora do repositório.

| # | Item | G | Onde |
|---|---|---|---|
| 1 | **Validar com advogado** *(nova redação do G60, 22/11/2026)*: os três documentos (Termos de uso, Termos para pet shops, Política de privacidade); a tabela de retenção (inclusive registros de acesso e bloqueio por fraude); os textos e o e-mail da exclusão; a forma do aceite (linha sem caixa); o dono aceitando pela empresa; a regra do novo aceite e o que ela bloqueia; *"Sem custo por enquanto"* (não pode gerar obrigação de gratuidade); os textos da pausa e do bloqueio. **As páginas provisórias entram antes do piloto** (T-078, T-079) | G60 | `architecture.md` §7, `docs/arch/telas.md` §17.11.21 |
| 2 | **Termo de adesão do fornecedor** | G65 | `architecture.md` §7 |
| 3 | **CNPJ próprio** | G22 | `custos.md` §5.2.1 |
| 4 | **Contador** — base do Simples: comissão ou total | G13 | `custos.md` §5.1 |
| 5 | **Decisão de comissão** — o MVP não cobra | G64 | `architecture.md` §6, §7 |
| 6 | **Busca e depósito do nome no INPI** | G16 | `custos.md` §5.4 |
| 7 | **Conta na Meta, verificação do negócio e templates** — `custos.md` parado desde 25/09 | G2 · G7 · G15 | `notificacoes.md` §10 · `custos.md` §3 |
| 8 | **Backup pago** (banco com PITR) — o MVP não tem dado real | G1 | `docs/arch/hospedagem.md` §13.6 |
| 9 | **Monitor de uptime** batendo no `/health/` | — | `docs/arch/hospedagem.md` §13.5 |
| 10 | **`WEB_CONCURRENCY` no painel do Render** | G52 | `architecture.md` §7 |
| 11 | **Merge automático revisto** — o `ask` e o que deveria virar branch protection | G50 | `orquestracao` §10.5 |
| 12 | **Frases de marca do "Criar conta"** — provisórias, melhorar com o branding *(19/11/2026)* | G70 | `marca-identidade.md` §6.9 · `architecture.md` §7 |
| 13 | **Domínio de e-mail próprio da marca** — troca da solução provisória do teste (escolhida na T-043 entre as três sem custo, entre elas o subdomínio da Studio) *(25/11/2026)* | G82 | `architecture.md` §7 · `docs/fila.md` T-080, T-043 |

> Os G com código (G36, G52) estão na fila: **T-040** e **T-041**. O G51 (Sentry sem CEP) foi
> feito na e3.5 em 16/11 (§12). A **exclusão de conta** também é antes do oficial *(19/11/2026,
> `architecture.md` §6)* e tem código: **T-042**, na seção *"— Antes do oficial —"* da fila.

### 11.1 Pendências da Thábata — antes do piloto *(22/11/2026)*

> Como o §11, **não são tarefas da fila**: são decisão ou dado fora do repositório. Mas o gatilho é
> **antes do piloto** (o teste com o Studio, T-043), não antes do oficial.

| # | Item | Onde |
|---|---|---|
| 1 | ~~**Validar as categorias de custo com o Studio Pet Móvel**~~ **Observar no autocadastro do teste** *(26/11/2026)* — o dono do Studio se cadastra sem conversa prévia; observar as categorias de custo que ele usa e o que cai em `OUTRO` (semente: Pessoal · Combustível · Veículo · Aluguel · Produtos · Taxas e impostos · Outro) e, no catálogo que ele lança, o que faz o preço mudar e o nome *trimming/stripping* × *deslanche* | G25 · G5 · `catalogo-servicos.md` K7 · `docs/arch/modelagem-dados.md` §3.9.4 |
| 2 | **Definir o WhatsApp e o e-mail de contato da equipe** — ficam em configuração, nunca no código; usados em pausado, bloqueado, página 500 e e-mail de exclusão | `docs/arch/telas.md` §17.11.19 H |
| 3 | ~~**Domínio da marca com acesso ao DNS, verificado no Resend** *(22/11)* — pré-requisito da T-080 (e-mail em produção), que vem antes da T-014~~ — *25/11/2026: o domínio deixa de travar a T-080 (Resend sem domínio no desenvolvimento); como entregar e-mail a quem testa vai para a T-043 / G82* | `docs/fila.md` T-080, T-043 · `docs/arch/hospedagem.md` §13.1 · `architecture.md` §7 (G82) |

## 12. Achados da revisão da e3.5 (16/11)

> *16/11/2026.* Revisão local do diff de código `e3.5` × `revisao/e3.5-base`, no lugar do
> `/code-review ultra`, com três revisores: `revisor-de-codigo`, `revisor-de-testes` e
> `revisor-de-seguranca`. As linhas foram conferidas em `32bdc51`.
>
> **Um bloqueante, corrigido antes do PR:** o CEP do visitante ia ao Sentry pelo corpo do POST,
> pelo breadcrumb da chamada ao ViaCEP e pelas variáveis locais (G51). A correção está em
> `config/settings.py`, e os testes em `tests/test_settings.py`. Do G51 só a correção saiu da
> T-040, que ficou com o HSTS (G36).
>
> **Os não bloqueantes ficam aqui para a Thábata triar** no próximo chat de arquitetura. Quando
> o achado já tem tarefa, a coluna *Encaminhamento* diz qual. Triado em 16/11 no chat de
> arquitetura.

| # | Achado | Onde | Revisor | Encaminhamento |
|---|---|---|---|---|
| A1 | **A PK sequencial do `Fornecedor` aparece na URL e no formulário da busca pública**, contra o §4.2 e o `docs/arch/modelagem-dados.md` §3.8.7. A `Regiao` já usa `uuid`. Não é IDOR, porque a posse é conferida, mas trocar a URL fica mais caro depois do deploy, já que a chave de sessão `carrinho:<pk>` também depende dela | [templates/busca/_resultados.html:22] · [config/urls.py:32-41] | código · segurança | ✅ **T-052, 24/11/2026** — rotas `fornecedores/<uuid:fornecedor_uuid>/…`, link do card e chave `carrinho:<uuid>`; a PK dá 404 [tests/test_tela_busca.py] · [tests/test_busca_sem_cadastro.py] · [tests/test_tela_carrinho.py] |
| A2 | **`servico=²` dá 500.** O `isdigit` aceita "²" e o `int()` quebra. Só acontece para tutor logado com pet | [agendamentos/views.py:106] | código | ✅ **T-053, 24/11/2026** — a busca usa `_ids_numericos`, que só aceita dígito ASCII; "²" é ignorado [tests/test_tela_busca.py] |
| A3 | **Um id com mais de 4.300 dígitos dá 500**, porque estoura o limite do `int()`. Só acontece para usuário logado | [agendamentos/views.py:106] · [agendamentos/views.py:227] | código | ✅ **T-053, 24/11/2026** — `_ids_numericos` descarta id com mais de 19 dígitos (o tamanho do `BigAutoField`) e dígito de outro alfabeto, que o `int()` convertia num id que ninguém escreveu; as três portas de `servico` testadas [tests/test_tela_busca.py] · [tests/test_tela_carrinho.py] |
| A4 | **"o Mel":** o texto escreve "o" fixo antes do nome do pet, embora o filtro `com_artigo` já exista | [templates/busca/_resultados.html:20] · `_servicos.html` · `_bloco.html` | código | **→ T-037** (G54) |
| A5 | **O anônimo que abre `/` vai para `/entrar/`**, e nem o login nem o `base.html` têm link para `/busca/`. Pela decisão de 14/11 a busca não pede conta, mas o visitante só chega a ela digitando a URL, e o teste trava esse comportamento antigo | [tests/test_acesso.py:44] · `inicio` | testes | ✅ **T-056, 24/11/2026** — o anônimo que abre `/` vai para `/busca/`; "Buscar" no cabeçalho do `base.html` (fora do painel) e no corpo do login [tests/test_acesso.py] |
| A6 | **`BuscaSemResultado` é gravada também em GET**: uma linha a cada resultado vazio, inclusive em recarga e em troca de filtro por HTMX. A contagem de demanda (§4.13) fica inflada, e a docstring da `busca` diz que a view "só LÊ" | [agendamentos/services/busca.py:171] · [agendamentos/views.py:79] | código · segurança | **→ T-057** |
| A7 | **O preview do carrinho usa a data de hoje, não a da parada.** Um pet que vira `IDOSO` antes do dia reservado ganha minutos no checkout, e a regra B pode recusar um horário que a grade ofereceu. Não há teste desse descompasso | [agendamentos/carrinho.py:212] | código · testes | **→ T-013** |
| A8 | **Alguns GETs gravam na sessão:** `carrinho` com `?pet=`/`?endereco=` e `escolher_horario` com `?endereco=`. É inofensivo, porque só aceita ids do próprio tutor, mas contradiz a regra da `busca`, e o teste de 405 cobre só as rotas POST | [agendamentos/views.py:253-255] · [agendamentos/views.py:384] | código · testes | **→ T-057** |
| A9 | **A regra de cobertura está repetida:** `_sem_grade` refaz a mesma checagem de `busca._cobre_a_cidade`. Se uma mudar, a outra diverge | [agendamentos/views.py:321-330] | código | ✅ **T-010, 25/11/2026** — `_sem_grade` usa `busca.cobre_a_cidade` para o fornecedor dele, e a cidade sai de `cidade_da_busca` |
| A10 | **A allowlist do `.claude/settings.json` roda sem confirmação** `migrate*`, `makemigrations*` e `seed_demo*`, contra qualquer banco que esteja no `.env`, apesar da regra "parar antes de migration". Além disso, `git checkout *` deixa passar `git checkout <ref> <arquivo>` sem `--`, que sobrescreve o arquivo | [.claude/settings.json:13-22] · [.claude/settings.json:27] | código · segurança | **→ T-054** |
| A11 | **A trava do `seed_demo` olha o `DEBUG`, não o banco.** Com `DJANGO_DEBUG=True` e um `DATABASE_URL` apontando para o Neon de produção, o comando cria lá o superusuário `admin@pethub.test` | [nucleo/management/commands/seed_demo.py:247] | segurança | ✅ **T-005, 17/11/2026** — a trava passa a olhar o ambiente e o banco conectado (`SEED_DEMO_BANCO`), não o `DEBUG` |
| A12 | **`criar_pet(sexo="X")` grava o valor inválido**, porque o serviço não chama `full_clean`. O Admin recusa, mas o filtro `artigo` levanta `ValueError` e a tela dá 500. Falta o teste da porta do serviço | [pets/services.py:82] | testes | **→ T-015 e T-037** |
| A13 | **`Agendamento.observacao_atendimento` precisa entrar na lista de anonimização** (`docs/arch/seguranca-lgpd.md` §16.4). É texto livre do tutor, como "portão azul, interfone 32" | [agendamentos/models/reserva.py:246] | segurança | **→ T-042** |
| A14 | **Cada POST anônimo cria uma linha em `django_session`**, e a sessão do carrinho guarda a observação. Não há `clearsessions` agendado, e a duração da sessão ficou no padrão do Django, 2 semanas, sem decisão explícita (`docs/arch/seguranca-lgpd.md` §16.6) | `settings.py` (sem `SESSION_COOKIE_AGE`) · worker | segurança | **→ T-014 e T-021** |
| A15 | **Faltam testes de borda na grade e na janela:** <br>• nenhuma parada de outra cidade do mesmo fornecedor, nem com `ativa=False` (o `regiao=` do helper `_parada` nunca é usado); <br>• o teto da antecedência é testado com 8h e 10h, e não exatamente às 9h, onde o `<=` é inclusivo; <br>• o ramo `duracao_vaga_minutos is None` de `_sem_grade` não tem teste, nem do `logger.error` nem da mensagem | [tests/test_tela_horario.py:97] · [tests/test_tela_horario.py:312-318] · [agendamentos/views.py:345] | testes | ✅ **T-055, 18/11/2026** — grade e escolha (as duas portas) em [tests/test_tela_horario.py:331-397]; o ramo sem duração, com o `logger.error`, em [tests/test_tela_horario.py:486] |
| A16 | **O ViaCEP tem dois ramos sem teste:** o 400 que vira `None` e a variante antiga `{"erro": "true"}`, em string | [regioes/viacep.py:66] · [regioes/viacep.py:82] | testes | ✅ **T-055, 18/11/2026** — [tests/test_busca_sem_cadastro.py:593-605] |
| A17 | **Falta um teste HTTP da corrida:** duas sessões na mesma parada de 1 vaga, e a segunda recebendo "esse horário acabou de ser ocupado". Hoje só existe a versão por `_ocupar` | — (nasce com a C5) | testes | **→ T-013** (C5) |
| A18 | **Não há rate limit** no `/entrar/`, agora público, nem no `/busca/regiao/`, que faz uma chamada externa a cada POST anônimo | — | código · segurança | **→ T-041** (G52) |
| A19 | **Algumas telas vão como placeholder para produção:** a agenda do painel, o `confirmar` e o fixo, que ainda cai em `MENSAGEM_FIXO` | [agendamentos/views.py:53] · [agendamentos/views.py:330] | código | **→ T-007 · T-013 · T-017** (§9 deste arquivo) |

> O HSTS em 3600 s também foi apontado. É o G36, que continua na **T-040**.

**Da revisão da correção do G51** (`revisor-de-seguranca`, 16/11). Não há bloqueante. Dois riscos
ficam registrados:

| # | Achado | Onde | Encaminhamento |
|---|---|---|---|
| A20 | **O span do `http.client` leva o CEP** (`GET https://viacep.com.br/ws/<CEP>/json/`), e o `before_breadcrumb` não alcança spans. Hoje não sai, porque não há `traces_sample_rate`. No dia em que alguém ligar o tracing, por exemplo para medir o G29, o CEP vai junto e nenhum teste quebra. Isso pede um `before_send_transaction` que tire o path, ou um teste que trave o `traces_sample_rate` sem esse filtro | [config/settings.py:81-88] | **→ T-040** (gatilho: ligar o tracing, G29) |
| A21 | **O texto da exceção (`exception.value`) não passa por filtro.** Um `IntegrityError` de unicidade que escape como 500 pode levar o `DETAIL: Key (...)=(...)` do Postgres, com celular ou e-mail. Hoje a proteção depende da disciplina do código (`from None`, mensagem fixa), não da configuração. O texto do psycopg 3 não foi conferido | [config/settings.py:81-88] | **→ T-014** |
| A22 | **O IP do visitante vai ao Sentry** pelos cabeçalhos `Cf-Connecting-Ip` e `True-Client-Ip`, porque o Cloudflare fica na frente do Render. O Sentry limpa o `X-Forwarded-For`, mas não esses dois. IP é dado pessoal (LGPD), e no teste com o Studio os IPs serão de pessoas reais. *Achado em 17/11/2026 no JSON do evento real da conferência do G51 (T-005).* | [config/settings.py] (`sentry_sdk.init`) | **→ T-040** |

19/11/2026 — primeiro teste ponta a ponta do fluxo `aplicar` (issue #30). *Corrigido em 20/11/2026: o merge **não** foi automático.* A sessão abriu o PR #33 com o CI verde, mas a rodada foi interrompida antes do portão. A Thábata fez o merge do #33 à mão e fechou a #30.

20/11/2026 — teste 2 do fluxo `aplicar`: conferência do merge automático pelo portão, com progresso visível. *Resultado: parou antes do portão* (issue #36 → PR #37, merge à mão). O pytest passou dos 600 s do Bash e foi para o segundo plano; a sessão encerrou a vez esperando um Monitor do CI que nunca disparava (`gh pr checks --json` não existe no gh 2.45, e não há `jq`), e o `claude -p` saiu 10 min depois sem o arquivo de resultado. Correção no script: a sessão roda sem segundo plano, com prazo de comando de 40 min, e a parada diz o que a sessão esperava (`claude/ambiente-desenvolvimento.md`, *"Fila sem supervisão"*).

21/11/2026 — teste 3 do fluxo `aplicar` (issue #40 → PR #41, Tipo documento, sonnet): merge feito pelo portão às 18:31, sem toque.

✅ conferido em 21/11 (teste 3). O portão mudou depois (PRs #42–#45); esta issue reconfere a versão atual (a #55 foi interrompida com o CI verde e refeita).
