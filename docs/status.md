# Status — auditoria de 14/11/2026

## Situação em 25/11/2026

> Retrato curto, da fila (`docs/fila.md`) e do Git — **não é uma nova auditoria**: as medições dos
> §1–§4 são de 14/11 e não foram refeitas.

- **Feitas desde a auditoria** (conforme a fila): T-001 a T-010, T-044, T-046, T-052 a T-056,
  T-058 a T-061 e T-068. Base e infra (pre-commit, hook de abertura, allowlist, branch remota
  como "em andamento", fila sem supervisão), marca e tokens, seed e ambiente de demonstração,
  grade do fixo (melhor distribuição de pets e profissionais), cartão do Pet Shop, uuid público
  do `Fornecedor`, busca do visitante anônimo, bairros do ABC curados (G55) e a regra única
  "a região é ela ou um bairro filho" em `regioes/services.py` (T-010, G47). **A T-057
  continua `a fazer`.**
- **E3.5 em andamento.** **O fixo agenda pela tela** desde a T-007: o Pet Shop entra na escolha
  de horário, sem o antigo `MENSAGEM_FIXO` do §1. Checkout (T-013) e agenda do dia (T-017)
  continuam por fazer. *(10/12/2026: a T-013 e a T-017 entraram; a revisão de fechamento
  (T-047) achou dois bloqueantes — Minha conta não existe e o G103 (c) — que viraram a T-086 e
  a T-087; a E3.5 fecha depois delas. Achados no §13.)*
- **Próximas, na ordem física da fila:** T-062 → T-011 → T-012 → T-057 → **T-069**
  → T-013 → T-080 → T-014 → T-015 → T-016 → T-017.
- O worker roda **só local** até o teste (T-021); nada é pago antes do teste — o
  que liga no início dele se decide na T-043; o worker do teste é a máquina da Thábata, sempre
  grátis (G83, 13/12); o e-mail do teste já ficou sem domínio
  (G82, 09/12). O arquivo das telas é
  `docs/telas.md`.

> **Foto do repositório em `09c35df`**, feita para alimentar a fila (`docs/fila.md`).
> **Nada foi corrigido** — só medido. Classificação: **feito** · **parcial** · **só no doc** ·
> **só no código**. Prova sempre em `[arquivo:linha]` ou commit. Os testes **não foram
> rodados** nesta auditoria; "tem teste" significa que o teste existe, não que passa agora.
> Os achados vieram de leitura por três agentes e as provas mais pesadas foram conferidas à mão
> (C5, C6, `MENSAGEM_FIXO`, `ATRASO_INFORMADO`, `docs/arch/telas.md` §17).
>
> ✅ Cada lacuna do §10 aponta a tarefa da fila (`L1 → T-007`); L14 e L15
> resolvidas. As medições não foram refeitas.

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
| E2 agenda e concorrência | feito | `5459b25` `bfdb128` `5d64077` `26b5f65` · `tests/test_{disponibilidade,parada_movel,reserva,eventos,remanejo}.py` | remarcação construída na T-027 (`services/remarcacao.py`, G44) |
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

> ✅ *T-006:* o G45 e o *"cabem os dois?"* estão fechados —
> `horarios_reservaveis_fixo` (`agendamentos/services/horarios_fixo.py`) compõe na data,
> aplica a janela de antecedência e responde `cabem` / `para_todos`. A tabela abaixo é o
> retrato de 14/11.
>
> ✅ *T-007:* a tela de horário chama o serviço. O Pet Shop mostra **um dia por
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
| G24 | feito (T-019, PR #125) | `catalogo/services.py` (`salvar_lote`, `regerar_matriz`, `ajustar_celula`) · `catalogo/views.py` · `templates/catalogo/` | lote, tabela completa e "O que atendo" |
| G29 | só no doc | — | latência, ninguém mediu · antes de ligar o tracing, ver A20 (T-040) |
| G33 | só no doc | `requirements.txt:3` | gatilho é a E4 |
| G35 | só no doc | [nucleo/views.py:10-16] | `/health/` só banco |
| G36–G38 | só no doc | `config/settings.py:65-70,189` · `render.yaml` | batem com o doc |
| G39 | só no doc | [agendamentos/models/parada_movel.py:32] · [contas/services.py:15] | divergência de critério presente |
| G40 | feito (alerta) | `_post_clean` em `agendamentos/admin.py`, `fornecedores/admin.py` · [tests/test_remanejo.py:331] | alarme de versão do Django |
| G44 | **feito** | `agendamentos/services/remarcacao.py` · `tests/test_remarcacao.py` | ✅ *T-027*: move a mesma linha, reconfere a contiguidade; a tela é a T-033; o que sobrou está no G125 |
| G45 | **feito** | `agendamentos/services/horarios_fixo.py` · `tests/test_horarios_fixo.py` | ✅ *T-006*: (a)(b)(c) fechados; G66 registra o limite da atribuição |
| G66 | **feito** | `agendamentos/services/horarios_fixo.py` (`_plano_paralelo`, `_plano_sequencial`) · `_agendar_fixo` em `agendamentos/services/reserva.py` · `tests/test_horarios_fixo.py` | ✅ *T-060*: a grade devolve o plano; o checkout confere o plano exato |
| G46 | **feito** | `conferir_tipo_do_fornecedor`, `VeiculoForm` e `AtendimentoRegiaoForm.clean` em `fornecedores/admin.py` · `tests/test_fornecedores.py` (seção G46) | ✅ *T-020*: recusa no campo (form próprio) ou na linha (inline), 200 e não 500 |
| G47 | **feito** | `regioes/services.py` (`regiao_esta_em`, `q_regiao_esta_em`) · `tests/test_regiao_esta_em.py` | ✅ *T-010*: a busca, a reserva e `_sem_grade` usam a regra única |
| G49 | só no doc | [reserva.py:183] | `ultima_observacao` sem filtro de fornecedor |
| G50 | só no doc | `architecture.md:1698` · `orquestracao` §10 | sem branch protection, sem workflow de merge — a regra é do agente |
| G48 | **feito** | `fbd93cd` · [catalogo/services.py:292-317] (`_celula_do_servico` lê `celulas_oferecidas`) · [tests/test_composicao.py:425] · [tests/test_reserva.py:360-400,468,488] | recusa serviço bloqueado e desativado |

## 6. O "CONFERIR" do §9 da orquestração

| Item | Classe | Prova |
|---|---|---|
| skill `nova-entidade` | feito | `.claude/skills/nova-entidade/SKILL.md` · `dac6fbc` |
| skill `migration-segura` | feito | `.claude/skills/migration-segura/SKILL.md` · `dac6fbc` |
| `revisor-de-agenda` em uso — ✅ *resolvido (L14): o registro é o campo "Revisores" da fila* | **só no doc** | agente existe (`d808c27`); `git log --grep revisor` não o cita. O que há na E2 é *ultrareview* (`9d4cc84` `b20c342` `26b5f65`), que não é o subagente. **Pode ter sido usado sem registro** — o repositório não prova |
| plugin `design` religado — ✅ *resolvido (L15): não religa; UX vem dos mocks + `marca-identidade.md`* | **não** | `enabledPlugins` do user não o lista; ausente de `installed_plugins.json`. A orquestração `:117` ainda diz *"UX vem do plugin design"* |

## 7. Marca no frontend

> ✅ *T-002:* `BRAND`, context processor, `@theme`, fonte e logo existem; nenhum
> "Pet Hub" de tela sobra (`tests/test_marca.py` vigia templates e strings de Python). As
> cores cruas e o toque seguem abertos — **T-003**. Os números abaixo são o retrato de 15/11.

> ✅ *T-003:* **nenhuma cor crua** sobra em `templates/` nem em `nucleo/` (eram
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
3. **Fixo na onda 1** × `MENSAGEM_FIXO` e o comentário *"fixo… são onda 2"*
   [views.py:248]. O `architecture.md:2928` já marca o trecho como "Superado em 14/11" — **o
   código está atrás do doc.**
4. **`orquestracao:117,452`** contam com o plugin `design`, não habilitado.
5. **Seed × `testar-telas.md`:** o seed cria 6 lojas fixas, mas ninguém as testa no navegador —
   a tela trava em `MENSAGEM_FIXO`.
6. **`deslocamento_medio_minutos`**: a decisão diz que vale para o móvel; código e
   comentário dizem só fixo/taxi dog.

## 10. Lacunas para a fila

> **Rascunho agrupado por dependência técnica — não é prioridade de produto.** Quem ordena e
> decide `merge: auto|manual` é a Thábata (`orquestracao` §10.3, §10.5). A coluna *Para?*
> aponta o item da lista de parada (§10.4) provável, quando há.

> ✅ *T-004:*
> - **L6 feito.** `claude/testar-telas.md` ganhou o cenário `seed_demo --teste` e o roteiro por
>   perfil e aparelho. Os passos de C5 e C6 ficam marcados como "ainda não", com a tarefa de cada
>   um: T-013 e T-017.
> - **L10, parte do seed, feita.** Todo móvel sai do seed com `deslocamento_medio_minutos`. O
>   comentário e o `clean` continuam com a **T-026**.
>
> ✅ *T-007:* **L1 feito.** O Pet Shop agenda pela tela de horário (§4).
>
> As linhas da tabela abaixo ficam como estavam, no retrato de 15/11.

| # | Lacuna | Referência | Para? |
|---|---|---|---|
| L1 → **T-007** | **Fixo na tela de horário**: grade do fixo, `Escolha` sem parada, `confirmar` sem parada, texto de "Onde" (loja × endereço do tutor); remover `MENSAGEM_FIXO` e inverter o teste `test_fornecedor_fixo_ainda_nao_tem_grade` | G45 · `docs/arch/modelagem-dados.md` §3.5 | teste existente contradiz o doc (item 5) |
| L2 → **T-006** | ✅ **feito** — `agendamentos/services/horarios_fixo.py` (`horarios_reservaveis_fixo`); limite da atribuição no G66 | G45 | agenda → `revisor-de-agenda` |
| L3 → **T-013** | **C5 checkout (sem pagar)**: `POST` que chama `criar_reserva`, *"esse horário acabou de ser ocupado"*, `[14h só o Thor]`, tela de reserva criada | `docs/arch/telas.md` §17 · `docs/produto.md` | concorrência → `revisor-de-agenda` |
| L4 → **T-017** | **C6 agenda do dia**: primeira tela do painel, **leitura, exceto "Recebi o Pix" e "Cancelar por falta de pagamento"**, atualiza a cada 60 s com aviso **"Sem conexão"**, rótulos "Confirmado" · "Não confirmado" · "Sem resposta" · "Pagamento pendente" · "Livre" · "↳ continua", selo **"1ª vez"** (cliente novo neste pet shop), layouts por van / por profissional | `docs/arch/telas.md` §17.11.5 · `architecture.md` §4.23.1 caso 8 · N3 (G56) | — |
| L5 | ✅ **feito** — cabeçalho do `docs/arch/telas.md` §17 e `ambiente-desenvolvimento.md:487` corrigidos | `docs/arch/telas.md` §17.4 | só doc |
| L6 → **T-004** | **`testar-telas.md`**: roteiro tela a tela de C2…C6, fixo e móvel | `claude/testar-telas.md` | só doc |
| L7 → **T-002** | ✅ **feito** — `nucleo/marca.py` + context processor, `{{ BRAND.de }}`/`{{ BRAND.por }}` pela concordância, logo em texto até a arte final | `marca-identidade.md` · `architecture.md` §6 | **toca `settings.py`** |
| L8 → **T-003** | ✅ **feito** — 115 classes cruas (a contagem de 15/11 era 91) viram token; `test_frontend.py` vigia a ausência | `marca-identidade.md` §3 | — |
| L9 → **T-003** | ✅ **feito** — token `min-h-toque`, valor decidido pelo `data-registro` do `<body>` | `ambiente-desenvolvimento.md` (frontend) | — |
| L10 → **T-004 · T-026** | **`deslocamento_medio_minutos` para o móvel**: comentário, validação no `clean`, seed dos móveis | `docs/arch/modelagem-dados.md` §3.5.4 | só se virar obrigatório (aí é constraint) |
| L11 → **T-020** | ✅ **feito** — **G46**: `validar_van`/`validar_veiculo`/`validar_atendimento_regiao` no `clean()` dos forms do Admin + teste "erro no campo, não 500" | G46 | — |
| L12 → **T-010** | ✅ **feito** — `regioes.services.regiao_esta_em` e `q_regiao_esta_em` | G47 | — |
| L13 · *gatilho, sem tarefa* | **G49**: filtro de `ultima_observacao` por fornecedor | G49 | gatilho: **durante o piloto**, no primeiro relato de texto fora de contexto |
| L14 | ✅ **resolvido** — o registro de uso passa a ser o campo **"Revisores"** de cada tarefa da fila | orquestração §9 | — |
| L15 | ✅ **resolvido** — tirado da orquestração; a UX vem dos mocks validados (`docs/mocks/`) + `marca-identidade.md` | orquestração §9 | — |
| L16 → **T-026** | **N9 / E4 (motivo do atraso)**: `ATRASO_INFORMADO`, declaração "trânsito pesado" por van e data, produtor de `inicio_previsto`, `MensagemEnviada.template` | `notificacoes.md` §6.4 · `docs/arch/modelagem-dados.md` §3.7.5, `docs/arch/motor-notificacoes.md` §15.2 | migration de tabela nova passa; **depende da E4** |
| L17 · *gatilho, sem tarefa* | **G50**: rever o merge automático **antes do oficial** *(até lá, merge sem toque nas tarefas `auto`)* | `architecture.md` §7, G50 | — |
| L18 → **T-037** | **G53 — carrinho com bloqueado/indisponível com o motivo, sem esmaecer**: leitura nova ao lado de `servicos_oferecidos`, sem mexer nela (a busca e a composição dependem de ela trazer só o oferecido) | G53 · `catalogo-servicos.md` §6.2 | **função nova na camada de serviço** (`docs/arch/telas.md` §17.3) |
| L19 → **T-037** | **G54 — `Pet.sexo` no texto**: filtro do/da/de ao lado de `artigo`, trocar os *"o {{ pet.nome }}"* fixos, "Subtotal · Mel"; a tela de cadastro do pet vem depois | G54 · `marca-identidade.md` §5.2.1 | — |
| L20 → **T-009** | **G55 — curar `Regiao` tipo `BAIRRO`**: bairros das três cidades, antes do piloto · ✅ *T-009: só os nomes, sem faixa de CEP por bairro. O bairro do endereço vem do texto do ViaCEP; sem bairro reconhecido, o tutor escolhe na lista dos bairros ativos da cidade, e só o nome que o ViaCEP devolveu e não casou é contado em `BairroNaoReconhecido` (§3.8.1). O centroide foi para a T-039* · ✅ *T-039: centroide do OpenStreetMap em 173 dos 188 bairros (`regioes` 0007); os 15 sem par são o G145* | G55 · `docs/arch/modelagem-dados.md` §3.8.1, §3.8.2 | migration de dados |
| L21 → **T-011** | **Taxi dog na onda 1**: campo `taxi_dog` + valor na `Reserva` (0 = incluso), declaração de três estados no `Fornecedor`, linha própria no carrinho e o estado "fora do seu bairro" | `docs/arch/modelagem-dados.md` §3.5.4, §3.6.2 | **migration de coluna** · dinheiro → `revisor-financeiro` |
| L22 → **T-008 · T-012** | **G57 — busca das telas**: taxi dog e bairro no `ResultadoBusca`, filtro de tipo só com 2+ tipos, cartão sem km, sem resultado sem afirmar o motivo · ✅ *T-008: bairro no cartão do Pet Shop (`endereco_bairro_texto`, na tela, sem mexer no `ResultadoBusca`) e filtro Todos · Pet Shop · Pet Móvel só com 2+ tipos; falta o taxi dog (T-012)* | G57 · `docs/arch/modelagem-dados.md` §3.8.6 | **função nova na camada de serviço** (`docs/arch/telas.md` §17.3); depende de L20 |
| L23 → **T-028** ✅ *(11/12/2026, migration `agendamentos/0020`; pendências no G130)* | **Van escolhida na vaga** *(E4)*: `ParadaMovelVan` e `PadraoParadaMovelVan` (PROTECT, UNIQUE, sem backfill); trava em `conferir_parada` sob o `FOR UPDATE` do `Fornecedor`; `criar_reserva` em duas fases (plano sem lock → trava em `(inicio, id)`, savepoint); `vagas_livres_movel` na ordem de preferência; gerador copia escolhas sem nunca falhar; `desativar_van` com só escolhas futuras; "Previsto · Foi" no painel | `docs/arch/modelagem-dados.md` §3.5.5.2, §3.5.5.10, `docs/arch/concorrencia-agenda.md` §10.8 D1, `docs/arch/concorrencia-agenda.md` §10.9 F · G59 | **migration de tabela nova** · agenda → `revisor-de-agenda` |
| L24 → **T-014** | **Conta do tutor**: auth por celular **ou** e-mail; celular e e-mail únicos (hoje `PerfilCliente.telefone` não é único); rate limit no login (`docs/arch/seguranca-lgpd.md` §16.6); reset de senha por e-mail; sessão que preserva busca e carrinho | `docs/arch/telas.md` §17.11.8, `docs/arch/seguranca-lgpd.md` §16.6 · G60 | **migration de constraint** · segurança → `revisor-de-seguranca` |
| L25 → **T-019** ✅ *(PR #125)* | **Catálogo em lote sem multiplicadores** *(revê o K6)*: trocar `catalogo.services.gerar_matriz` por preço e tempo **por porte** + acréscimo por pelagem (tempo sempre; valor só com "Cobro a mais por pelagem"); **regerar mantém os ajustes à mão** — hoje não há como saber quais células foram ajustadas | `catalogo-servicos.md` §5.6 · `docs/arch/modelagem-dados.md` §3.4.4, `docs/arch/telas.md` §17.11.14 · G24 | **provável migration** (marca de célula ajustada à mão) · teste existente do gerador muda |
| L26 → **T-024** ✅ *(11/12/2026, migration `agendamentos/0018`)* | **Origem `MUDANCA_AGENDA_FORNECEDOR`** *(G61)*: valor novo no enum `Origem` (`agendamentos/models/eventos.py`); cancelamento por pedido de remarcação com estorno integral; remarcação que **não** consome as 2 tardias; fora da confiabilidade do fornecedor e separada nos relatórios. Entra com a tela de Vagas/Horários (E4) | `docs/arch/modelagem-dados.md` §3.7.4 · `cancelamentos.md` §5.5 · G61 | **migration de choices** · dinheiro → `revisor-financeiro` |

## 11. Antes do oficial (sem código)

> O MVP roda primeiro como **teste não oficial** — Studio Pet Móvel, o Pet Shop
> fixo de colegas (G23) e dados fictícios no ambiente de demonstração (`architecture.md` §6,
> linhas de 15/11). **O lançamento oficial só vem depois desta lista.** Nenhum item é tarefa da
> fila: são decisão, contrato, conta ou configuração fora do repositório.

| # | Item | G | Onde |
|---|---|---|---|
| 1 | **Validar com advogado**: os três documentos (Termos de uso, Termos para pet shops, Política de privacidade); a tabela de retenção (inclusive registros de acesso e bloqueio por fraude); os textos e o e-mail da exclusão; a forma do aceite (linha sem caixa); o dono aceitando pela empresa; a regra do novo aceite e o que ela bloqueia; *"Sem custo por enquanto"* (não pode gerar obrigação de gratuidade); os textos da pausa e do bloqueio. **As páginas provisórias entram antes do piloto** (T-078, T-079) | G60 | `architecture.md` §7, `docs/arch/telas.md` §17.11.21 |
| 2 | **Termo de adesão do fornecedor** | G65 | `architecture.md` §7 |
| 3 | **CNPJ próprio** | G22 | `custos.md` §5.2.1 |
| 4 | **Contador** — base do Simples: comissão ou total | G13 | `custos.md` §5.1 |
| 5 | **Decisão de comissão** — o MVP não cobra | G64 | `architecture.md` §6, §7 |
| 6 | **Busca e depósito do nome no INPI** | G16 | `custos.md` §5.4 |
| 7 | **Conta na Meta, verificação do negócio e templates** — `custos.md` parado desde 25/09 | G2 · G15 | `notificacoes.md` §10 · `custos.md` §3 |
| 8 | **Backup pago** (banco com PITR) — o MVP não tem dado real | G1 | `docs/arch/hospedagem.md` §13.6 |
| 9 | **Monitor de uptime** batendo no `/health/` | — | `docs/arch/hospedagem.md` §13.5 |
| 10 | **`WEB_CONCURRENCY` no painel do Render** | G52 | `architecture.md` §7 |
| 11 | **Merge automático revisto** — o `ask` e o que deveria virar branch protection | G50 | `orquestracao` §10.5 |
| 12 | **Frases de marca do "Criar conta"** — provisórias, melhorar com o branding | G70 | `marca-identidade.md` §6.9 · `architecture.md` §7 |
| 13 | **Domínio de e-mail próprio da marca** — o teste roda sem domínio (09/12); com a marca fechada, verificar o domínio no Resend e trocar o remetente | G82 | `architecture.md` §7 · `docs/fila.md` T-080, T-043 |

> Os G com código (G36, G52) estão na fila: **T-040** e **T-041**. O G51 (Sentry sem CEP) foi
> feito na e3.5 (§12). A **exclusão de conta** também é antes do oficial *(`architecture.md` §6)*
> e tem código: **T-042**, na seção *"— Antes do oficial —"* da fila.

### 11.1 Pendências da Thábata — antes do piloto

> Como o §11, **não são tarefas da fila**: são decisão ou dado fora do repositório. Mas o gatilho é
> **antes do piloto** (o teste com o Studio, T-043), não antes do oficial.

| # | Item | Onde |
|---|---|---|
| 1 | **Observar no autocadastro do teste** — o dono do Studio se cadastra sem conversa prévia; observar as categorias de custo que ele usa e o que cai em `OUTRO` (semente: Pessoal · Combustível · Veículo · Aluguel · Produtos · Taxas e impostos · Outro) e, no catálogo que ele lança, o que faz o preço mudar e o nome *trimming/stripping* × *deslanche* | G25 · G5 · `catalogo-servicos.md` K7 · `docs/arch/modelagem-dados.md` §3.9.4 |
| 2 | **Definir o WhatsApp e o e-mail de contato da equipe** — ficam em configuração, nunca no código; usados em pausado, bloqueado, página 500 e e-mail de exclusão. *(14/12/2026, T-072: os valores vão nas variáveis de ambiente `EQUIPE_WHATSAPP` e `EQUIPE_EMAIL` do Render — web e demo; o WhatsApp com DDI)* | `docs/arch/telas.md` §17.11.19 H |

## 12. Achados da revisão da e3.5

> Revisão local do diff de código `e3.5` × `revisao/e3.5-base`, no lugar do
> `/code-review ultra`, com três revisores: `revisor-de-codigo`, `revisor-de-testes` e
> `revisor-de-seguranca`. As linhas foram conferidas em `32bdc51`.
>
> **Um bloqueante, corrigido antes do PR:** o CEP do visitante ia ao Sentry pelo corpo do POST,
> pelo breadcrumb da chamada ao ViaCEP e pelas variáveis locais (G51). A correção está em
> `config/settings.py`, e os testes em `tests/test_settings.py`. Do G51 só a correção saiu da
> T-040, que ficou com o HSTS (G36).
>
> **Os não bloqueantes ficam aqui para a Thábata triar** no próximo chat de arquitetura. Quando
> o achado já tem tarefa, a coluna *Encaminhamento* diz qual. Triado no chat de
> arquitetura.

| # | Achado | Onde | Revisor | Encaminhamento |
|---|---|---|---|---|
| A1 | **A PK sequencial do `Fornecedor` aparece na URL e no formulário da busca pública**, contra o §4.2 e o `docs/arch/modelagem-dados.md` §3.8.7. A `Regiao` já usa `uuid`. Não é IDOR, porque a posse é conferida, mas trocar a URL fica mais caro depois do deploy, já que a chave de sessão `carrinho:<pk>` também depende dela | [templates/busca/_resultados.html:22] · [config/urls.py:32-41] | código · segurança | ✅ **T-052** — rotas `fornecedores/<uuid:fornecedor_uuid>/…`, link do card e chave `carrinho:<uuid>`; a PK dá 404 [tests/test_tela_busca.py] · [tests/test_busca_sem_cadastro.py] · [tests/test_tela_carrinho.py] |
| A2 | **`servico=²` dá 500.** O `isdigit` aceita "²" e o `int()` quebra. Só acontece para tutor logado com pet | [agendamentos/views.py:106] | código | ✅ **T-053** — a busca usa `_ids_numericos`, que só aceita dígito ASCII; "²" é ignorado [tests/test_tela_busca.py] |
| A3 | **Um id com mais de 4.300 dígitos dá 500**, porque estoura o limite do `int()`. Só acontece para usuário logado | [agendamentos/views.py:106] · [agendamentos/views.py:227] | código | ✅ **T-053** — `_ids_numericos` descarta id com mais de 19 dígitos (o tamanho do `BigAutoField`) e dígito de outro alfabeto, que o `int()` convertia num id que ninguém escreveu; as três portas de `servico` testadas [tests/test_tela_busca.py] · [tests/test_tela_carrinho.py] |
| A4 | **"o Mel":** o texto escreve "o" fixo antes do nome do pet, embora o filtro `com_artigo` já exista | [templates/busca/_resultados.html:20] · `_servicos.html` · `_bloco.html` | código | **→ T-037** (G54) |
| A5 | **O anônimo que abre `/` vai para `/entrar/`**, e nem o login nem o `base.html` têm link para `/busca/`. Pela decisão, a busca não pede conta, mas o visitante só chega a ela digitando a URL, e o teste trava esse comportamento antigo | [tests/test_acesso.py:44] · `inicio` | testes | ✅ **T-056** — o anônimo que abre `/` vai para `/busca/`; "Buscar" no cabeçalho do `base.html` (fora do painel) e no corpo do login [tests/test_acesso.py] |
| A6 | **`BuscaSemResultado` é gravada também em GET**: uma linha a cada resultado vazio, inclusive em recarga e em troca de filtro por HTMX. A contagem de demanda (§4.13) fica inflada, e a docstring da `busca` diz que a view "só LÊ" | [agendamentos/services/busca.py:171] · [agendamentos/views.py:79] | código · segurança | **→ T-057** |
| A7 | **O preview do carrinho usa a data de hoje, não a da parada.** Um pet que vira `IDOSO` antes do dia reservado ganha minutos no checkout, e a regra B pode recusar um horário que a grade ofereceu. Não há teste desse descompasso | [agendamentos/carrinho.py:212] | código · testes | **→ T-013** |
| A8 | **Alguns GETs gravam na sessão:** `carrinho` com `?pet=`/`?endereco=` e `escolher_horario` com `?endereco=`. É inofensivo, porque só aceita ids do próprio tutor, mas contradiz a regra da `busca`, e o teste de 405 cobre só as rotas POST | [agendamentos/views.py:253-255] · [agendamentos/views.py:384] | código · testes | **→ T-057** |
| A9 | **A regra de cobertura está repetida:** `_sem_grade` refaz a mesma checagem de `busca._cobre_a_cidade`. Se uma mudar, a outra diverge | [agendamentos/views.py:321-330] | código | ✅ **T-010** — `_sem_grade` usa `busca.cobre_a_cidade` para o fornecedor dele, e a cidade sai de `cidade_da_busca` |
| A10 | **A allowlist do `.claude/settings.json` roda sem confirmação** `migrate*`, `makemigrations*` e `seed_demo*`, contra qualquer banco que esteja no `.env`, apesar da regra "parar antes de migration". Além disso, `git checkout *` deixa passar `git checkout <ref> <arquivo>` sem `--`, que sobrescreve o arquivo | [.claude/settings.json:13-22] · [.claude/settings.json:27] | código · segurança | **→ T-054** |
| A11 | **A trava do `seed_demo` olha o `DEBUG`, não o banco.** Com `DJANGO_DEBUG=True` e um `DATABASE_URL` apontando para o Neon de produção, o comando cria lá o superusuário `admin@pethub.test` | [nucleo/management/commands/seed_demo.py:247] | segurança | ✅ **T-005** — a trava passa a olhar o ambiente e o banco conectado (`SEED_DEMO_BANCO`), não o `DEBUG` |
| A12 | **`criar_pet(sexo="X")` grava o valor inválido**, porque o serviço não chama `full_clean`. O Admin recusa, mas o filtro `artigo` levanta `ValueError` e a tela dá 500. Falta o teste da porta do serviço | [pets/services.py:82] | testes | **→ T-015 e T-037** |
| A13 | **`Agendamento.observacao_atendimento` precisa entrar na lista de anonimização** (`docs/arch/seguranca-lgpd.md` §16.4). É texto livre do tutor, como "portão azul, interfone 32" | [agendamentos/models/reserva.py:246] | segurança | ✅ *(14/12/2026, T-042)* |
| A14 | **Cada POST anônimo cria uma linha em `django_session`**, e a sessão do carrinho guarda a observação. Não há `clearsessions` agendado, e a duração da sessão ficou no padrão do Django, 2 semanas, sem decisão explícita (`docs/arch/seguranca-lgpd.md` §16.6) | `settings.py` (sem `SESSION_COOKIE_AGE`) · worker | segurança | **→ T-014 e T-021** |
| A15 | **Faltam testes de borda na grade e na janela:** <br>• nenhuma parada de outra cidade do mesmo fornecedor, nem com `ativa=False` (o `regiao=` do helper `_parada` nunca é usado); <br>• o teto da antecedência é testado com 8h e 10h, e não exatamente às 9h, onde o `<=` é inclusivo; <br>• o ramo `duracao_vaga_minutos is None` de `_sem_grade` não tem teste, nem do `logger.error` nem da mensagem | [tests/test_tela_horario.py:97] · [tests/test_tela_horario.py:312-318] · [agendamentos/views.py:345] | testes | ✅ **T-055** — grade e escolha (as duas portas) em [tests/test_tela_horario.py:331-397]; o ramo sem duração, com o `logger.error`, em [tests/test_tela_horario.py:486] |
| A16 | **O ViaCEP tem dois ramos sem teste:** o 400 que vira `None` e a variante antiga `{"erro": "true"}`, em string | [regioes/viacep.py:66] · [regioes/viacep.py:82] | testes | ✅ **T-055** — [tests/test_busca_sem_cadastro.py:593-605] |
| A17 | **Falta um teste HTTP da corrida:** duas sessões na mesma parada de 1 vaga, e a segunda recebendo "esse horário acabou de ser ocupado". Hoje só existe a versão por `_ocupar` | — (nasce com a C5) | testes | **→ T-013** (C5) |
| A18 | **Não há rate limit** no `/entrar/`, agora público, nem no `/busca/regiao/`, que faz uma chamada externa a cada POST anônimo | — | código · segurança | ✅ **T-041** (14/12/2026): limite em `contas/limites.py`, `docs/arch/seguranca-lgpd.md` §16.6 |
| A19 | **Algumas telas vão como placeholder para produção:** a agenda do painel, o `confirmar` e o fixo, que ainda cai em `MENSAGEM_FIXO` | [agendamentos/views.py:53] · [agendamentos/views.py:330] | código | **→ T-007 · T-013 · T-017** (§9 deste arquivo) |

> O HSTS em 3600 s também foi apontado. É o G36, que continua na **T-040**.

**Da revisão da correção do G51** (`revisor-de-seguranca`). Não há bloqueante. Dois riscos
ficam registrados:

| # | Achado | Onde | Encaminhamento |
|---|---|---|---|
| A20 | **O span do `http.client` leva o CEP** (`GET https://viacep.com.br/ws/<CEP>/json/`), e o `before_breadcrumb` não alcança spans. Hoje não sai, porque não há `traces_sample_rate`. No dia em que alguém ligar o tracing, por exemplo para medir o G29, o CEP vai junto e nenhum teste quebra. Isso pede um `before_send_transaction` que tire o path, ou um teste que trave o `traces_sample_rate` sem esse filtro | [config/settings.py:81-88] | ✅ **T-040** *(19/12/2026)*: `before_send_transaction` no `init` desde já (path do ViaCEP vira `…`) e teste da trava (`tests/test_settings.py`, A20) |
| A21 | **O texto da exceção (`exception.value`) não passa por filtro.** Um `IntegrityError` de unicidade que escape como 500 pode levar o `DETAIL: Key (...)=(...)` do Postgres, com celular ou e-mail. Hoje a proteção depende da disciplina do código (`from None`, mensagem fixa), não da configuração. O texto do psycopg 3 não foi conferido. *(07/12/2026, revisão de segurança da T-011:)* também o **endereço do tutor** — a violação de um CHECK da `Reserva` (`reserva_endereco_inteiro_ou_nenhum`, `reserva_taxi_dog_com_valor`) relançada por `traduzindo_concorrencia` traz o `DETAIL: Failing row contains (...)` com as seis colunas `endereco_*`, e com a T-011 o endereço passa a existir também na reserva do Pet Shop com taxi dog. O serviço valida antes do INSERT; o CHECK é o último recurso | [config/settings.py:81-88] | **→ T-014** |
| A22 | **O IP do visitante vai ao Sentry** pelos cabeçalhos `Cf-Connecting-Ip` e `True-Client-Ip`, porque o Cloudflare fica na frente do Render. O Sentry limpa o `X-Forwarded-For`, mas não esses dois. IP é dado pessoal (LGPD), e no teste com o Studio os IPs serão de pessoas reais. *Achado no JSON do evento real da conferência do G51.* | [config/settings.py] (`sentry_sdk.init`) | ✅ **T-040** *(19/12/2026)*: o `before_send` e o `before_send_transaction` tiram os cabeçalhos com IP; teste pelo `WSGIHandler`. *(20/12/2026, decisão da Thábata:)* tiram também o `Referer` e o `HX-Current-URL`, que levam a URL da página anterior com o telefone da busca de clientes (`?q=`) ou o CEP (`?cep=`) |

19/11/2026 — primeiro teste ponta a ponta do fluxo `aplicar` (issue #30). O merge **não** foi automático. A sessão abriu o PR #33 com o CI verde, mas a rodada foi interrompida antes do portão. A Thábata fez o merge do #33 à mão e fechou a #30.

20/11/2026 — teste 2 do fluxo `aplicar`: conferência do merge automático pelo portão, com progresso visível. *Resultado: parou antes do portão* (issue #36 → PR #37, merge à mão). O pytest passou dos 600 s do Bash e foi para o segundo plano; a sessão encerrou a vez esperando um Monitor do CI que nunca disparava (`gh pr checks --json` não existe no gh 2.45, e não há `jq`), e o `claude -p` saiu 10 min depois sem o arquivo de resultado. Correção no script: a sessão roda sem segundo plano, com prazo de comando de 40 min, e a parada diz o que a sessão esperava (`claude/ambiente-desenvolvimento.md`, *"Fila sem supervisão"*).

21/11/2026 — teste 3 do fluxo `aplicar` (issue #40 → PR #41, Tipo documento, sonnet): merge feito pelo portão às 18:31, sem toque.

✅ conferido em 21/11 (teste 3). O portão mudou depois (PRs #42–#45); esta issue reconfere a versão atual (a #55 foi interrompida com o CI verde e refeita).

## 13. Achados do fechamento da E3.5

> **T-047, 10/12/2026.** Revisão local do recorte **`etapa/E3.x-fechada`..`101560a`** (331
> commits; o que entrou depois, a partir da T-019, fica para o recorte da E4), com seis
> revisores sobre o código do produto: `revisor-de-codigo` (duas metades), `revisor-de-testes`,
> `revisor-de-agenda`, `revisor-de-seguranca` e `revisor-financeiro`. Sem
> `revisor-de-notificacoes`: o `nucleo/email.py` é envio transacional, não o motor (E6). As
> ferramentas do agente (`scripts/`, `.claude/`, `.github/`) ficam com o `/code-review` da
> Thábata, que olha o recorte inteiro. Cada achado foi conferido no código antes de entrar
> aqui. Cada PR já tinha passado pelos revisores dele; o foco foi o que só aparece com as
> tarefas juntas.
>
> **Item 1 (`docs/arch/telas.md` §17.4) — falhou por uma tela.** Busca, carrinho, horário,
> checkout com *"Reserva criada"*, cadastro do pet, entrar/criar conta/senha nova, endereços e
> agenda do dia têm rota, template, teste de tela e mock validado, nenhum é placeholder, e não há
> pendência aberta para o designer. **Minha conta não existe** (A23).
>
> **Dois bloqueantes, decididos pela Thábata em 10/12:** A23 e A24 viraram a T-086 e a T-087, e
> a T-047 espera as duas. A25 e A26 foram apontados como bloqueantes ou quase, e ela decidiu que
> não bloqueiam. Os demais são não bloqueantes, cada um com dono.
>
> **Fechada em 11/12/2026:** a T-086 (#129) e a T-087 (#130) entraram, o `/code-review` da
> Thábata (item 3, abaixo da tabela) não trouxe bloqueante novo, e a tag
> **`etapa/E3.5-fechada`** está em `101560a`, o commit revisado. O recorte da E4 começa nela.
> *(11/12/2026, T-048 — decisão da Thábata: a E6 fechou antes e revisou o recorte inteiro desde
> esta tag, com o que já tinha entrado da E4; o recorte da E4 passa a começar em
> `etapa/E6-fechada` — §14.)*

| # | Achado | Onde | Revisor | Encaminhamento |
|---|---|---|---|---|
| A23 | 🔴 **Minha conta não existe, e o tutor não tem como navegar.** O mock `conta-tutor.html` (E3.5) está validado, mas a T-014 a deixou de fora (*"o Pronto quando não pede"*, PR #121), e nenhuma tarefa nem G ficou com ela. O cabeçalho do tutor logado só tem *"Buscar"* e *"Sair"*: Meus agendamentos, os endereços e *"Cadastrar pet"* só se alcançam pela URL ou pela *"Reserva criada"* | [templates/base.html:22-38] · [config/urls.py:84-90] · [contas/views.py:1-2] | código | **→ T-086** (bloqueante); a T-042 e a T-063 passam a depender dela |
| A24 | 🔴 **O taxi dog que deixa de valer some do total sem aviso** — o G103 (c), *"bloqueante para a T-013"*, não entrou com ela. A reserva nasce sem taxi dog, o tutor fica esperando em casa e vira `NAO_COMPARECEU`; entre o GET e o POST, a mensagem é *"o preço mudou"*, o motivo errado. O teste trava o comportamento calado | [agendamentos/carrinho.py:484-489] · [tests/test_tela_taxi_dog.py:565] | financeiro | **→ T-087** (bloqueante) |
| A25 | **O Pix vencido antes da varredura:** a *"Reserva criada"* decide só pelo status e segue mostrando *"Pague até"* e a chave depois do prazo; o dono não confirma nem cancela (o prazo é conferido no ato), e o horário fica preso até o worker — nem o Admin libera. Sem a T-067 (e com o G83), sem limite de tempo | [agendamentos/views.py:1002-1017] · [agendamentos/services/pix_do_fornecedor.py:95] | financeiro · código · agenda | ✅ **Resolvido na T-067 (#133), 11/12/2026:** a tela já mostra *"Reserva expirada"* no prazo, pelo relógio; *"Cancelar"* depois do prazo segue recusado (só o sistema expira) |
| A26 | **O "segundo toque" larga pet e serviço em silêncio:** é reconhecido só por tutor, pet shop e início do pet que colidiu — *"Thor e Mel"* com o Thor já reservado leva à reserva antiga, e a Mel sai do carrinho sem ser agendada | [agendamentos/views.py:934-955] | código · testes · agenda · financeiro | **→ G110 (d)** — antes do piloto (decisão da Thábata) |
| A27 | **O detalhe em Aguardando Pix não leva ao Pix** — sem chave e sem *"Pague até"*; o `docs/arch/telas.md` §17.11.21 diz *"Meus agendamentos (… pagar o Pix pendente)"* | [templates/agendamentos/detalhe.html] | código | **→ T-067** |
| A28 | **O valor chega ao template do `OPERADOR`:** o `Cartao` leva o `Agendamento` inteiro (`valor_centavos`, `taxi_dog_valor_centavos`, preço dos itens), e só o template esconde; hoje não aparece, mas a tela do motorista vai reusar | [agendamentos/services/agenda_do_dia.py:88-101] | segurança | **→ T-030** (G105 (a)) |
| A29 | **O `/admin/login/` fica fora do rate limit**, e desde a T-014 aceita celular e e-mail | [config/settings.py:225] · [config/urls.py:97] | segurança | ✅ **T-041** (14/12/2026): `contas.views_conta.entrar_no_admin`, o mesmo contador do *"Entrar"* |
| A30 | **O tempo de resposta do *"Esqueci a senha"* revela se o e-mail tem conta** (SMTP dentro do request só quando tem) | [contas/views_conta.py:115-143] · [nucleo/email.py:27] | segurança · código | **Em aberto** — Dúvida da T-041 (mandar fora do request × aceitar o risco); o limite de 10 pedidos por IP/h já reduz (`docs/arch/seguranca-lgpd.md` §16.6) |
| A31 | **A unicidade do celular quebra a anonimização:** `perfil_cliente_telefone_unico` sem `condition`, e a segunda conta anonimizada com `telefone=""` dá `IntegrityError` | [contas/models.py:46-48] | segurança | ✅ *(14/12/2026, T-042)* |
| A32 | **O Resend não está no inventário de terceiros** (§16.5), e a política provisória sai dele | [docs/arch/seguranca-lgpd.md:115-123] · [nucleo/email.py] | segurança | **→ T-078** |
| A33 | **Aprovar não confere a chave Pix** (só a view do confirmar barra; a busca lista) e o **fornecedor criado no Admin não sai de `RASCUNHO`** | [fornecedores/services.py:313] · [fornecedores/admin.py:302-306] · [agendamentos/views.py:852-875] | código | **→ T-072** |
| A34 | **A `Empresa` criada no Admin não confere o `cnpj_novo`** das outras | [fornecedores/admin.py:97-109] · [fornecedores/services.py:230-250] | código | **→ T-071** |
| A35 | **Criar o `Fornecedor` e as políticas padrão não é atômico** fora do Admin | [fornecedores/models.py:289-299] | código | **→ T-070** |
| A36 | **O valor e o texto da reserva supõem que ela muda inteira:** três fórmulas para o valor do Pix (a agenda exclui o cancelado; a *"Reserva criada"*, o painel da equipe e o *"Total da reserva"* somam todos) e o cancelado sempre *"o pet shop não recebeu o Pix"* | [agendamentos/services/minhas_reservas.py:171-173] · [agendamentos/services/painel_equipe.py:146] · [templates/agendamentos/reserva_criada.html:50-51] | financeiro · código | **→ T-033 · T-035** |
| A37 | **O prazo do Pix em três lugares**, recalculado com o parâmetro de hoje para reserva já criada | [agendamentos/views.py:1016] · [agendamentos/services/painel_equipe.py:120-140] | código · financeiro | ✅ **Resolvido na T-067 (#133), 11/12/2026:** prazo congelado em `Reserva.pix_expira_em` |
| A38 | **A grade do Pet Shop fixo não tem teste de que `EXPIRADO` e `CANCELADO` liberam o horário** (o móvel e a constraint têm) | [agendamentos/services/disponibilidade.py:161] | testes | **→ T-067** |
| A39 | **A regra *"preço gravado = preço visto"* mora na view**, não no `criar_reserva` | [agendamentos/views.py:918-929] | código | **→ G112 (a)** |
| A40 | ***"Taxi dog R$ 0,00"* no diálogo do Pix** com taxi dog incluso | [templates/painel/_dialogos_pix.html:6] | financeiro | **→ G112 (b)** |
| A41 | **O painel da equipe conta a falta de pagamento como cancelamento *"pelo cliente"*** | [agendamentos/services/painel_equipe.py:210-216] | testes | **→ G112 (c)** |
| A42 | **Trocar a van de fornecedor no Admin passa por fora do D3** | [fornecedores/admin.py:144-172] · [fornecedores/admin.py:357-362] | agenda | **→ G111 (a)** |
| A43 | ***"Recebi o Pix"* × remanejo no Admin: ordem de lock invertida**, deadlock em 500; e nenhum teste de *"Recebi"* × *"Cancelar"* simultâneos | [agendamentos/services/remanejo.py:113] · [agendamentos/services/pix_do_fornecedor.py:89] | agenda · testes | **→ G111 (b)** |
| A44 | **Salvar o fornecedor no Admin pode desfazer uma pausa** | [fornecedores/admin.py:316-322] · [agendamentos/services/parada_movel.py:204-209] | agenda | **→ G111 (c)** |
| A45 | **Editar endereço sobrescreve o padrão** (save completo da instância lida antes do lock) | [contas/services.py:160-169] | código | **→ G111 (d)** |
| A46 | **O celular do tutor no Admin não é normalizado** nem conferido | [contas/admin.py:65-69] | código · testes | **→ G111 (e)** |
| A47 | **O Admin grava a coordenada real do tutor** (anterior ao recorte) | [contas/admin.py:12-19] | segurança | **→ G111 (f)** |
| A48 | **A faixa de CEP de bairro dentro da da cidade nunca decide** (latente) | [regioes/services.py:98-103] | código | **→ G111 (g)** |
| A49 | **Listagens do Admin com N+1** | [regioes/admin.py:92] · [contas/admin.py:74,82] · [fornecedores/admin.py:289,403] | código | **→ G111 (h)** |
| A50 | **O `next` do login e do criar conta sem teste de URL externa**; e o carrinho guardado mostra no login o nome de fornecedor fora de `APROVADO` | [contas/views_conta.py:41-61] | testes | ✅ **T-041** (14/12/2026): testes do `next` externo e carrinho guardado só de `APROVADO` |
| A51 | **O `fila.py --proxima` não avisa dependência aberta sem branch** (a T-017 estava `em andamento` com o PR já mergeado) | [scripts/fila.py] | — (a sessão) | **→ G113** |
| A52 | **Conferir o `DJANGO_ALLOWED_HOSTS` do Render** (o link de recuperação usa o `Host`); não está no repositório | [config/settings.py] | segurança (não verificado) | **→ Thábata, no painel do Render** *(T-040, 19/12/2026: o valor não está no repositório; nenhuma sessão alcança o Render)* |
| A53 | **Comentário velho no confirmar:** *"a reserva dupla do mesmo pet ainda não é barrada no servidor"* — é barrada desde a T-013 | [templates/carrinho/confirmar.html:75-77] | código | **→ T-087** (de passagem) |
| A54 | **O filtro do `DETAIL` (A21) não pega os `params` do log nem os breadcrumbs de logging.** O `_sem_detalhe_do_postgres` limpa o `exception.value`, o `logentry.message`/`formatted` e o `message`, mas o `logentry.params` leva o argumento cru: um `logger.exception("… %s", erro)` com `IntegrityError` manda o `DETAIL`, com celular, e-mail ou o endereço da reserva. E o `before_breadcrumb` só descarta o ViaCEP, então o mesmo log em INFO ou WARNING vira breadcrumb com a mensagem formatada e segue no próximo evento. **Latente:** nenhum `logger` do código passa erro do Postgres como argumento, mas o comentário do próprio filtro cita esse caso como coberto | [config/settings.py:85-106] | `/code-review` | ✅ **T-040** *(19/12/2026)*: `params` e breadcrumb de log sem o `DETAIL` |
| A55 | **A `Empresa` criada sem chave Pix não ganha chave depois.** Na empresa que já existe, o Admin deixa `chave_pix` só leitura (a troca é mudança pendente, da T-071), e nenhuma outra porta grava a chave: só o shell conserta. Somado ao A33, o pet shop é aprovado, aparece na busca e recusa todo checkout — com `logger.error`, não em silêncio. Contorno até lá: digitar a chave ao criar a empresa | [fornecedores/admin.py:104-109] · [fornecedores/services.py:351] | `/code-review` | **→ T-071** (a primeira chave — *13/12/2026, Thábata: passa pela análise, como a troca; `docs/arch/telas.md` §17.11.19 item 15a*) · **T-072** (o A33) |

> **Conferido sem achado** (resumo dos revisores): o isolamento entre empresas na agenda e nas
> ações do Pix (`.para(membro)`, 403 ao `OPERADOR`, 404 à empresa B); a posse do tutor em pet,
> endereço e reserva; o snapshot de preço igual entre carrinho, confirmar e `criar_reserva`, em
> centavos inteiros; o prazo do Pix conferido no ato e sob lock; `STATUS_ATIVOS` como regra
> única de ocupação; Pet Móvel por bairro, regra B e antecedência com taxi dog pelo mesmo
> predicado em busca, grade e reserva; o status do fornecedor (T-069) em toda porta que reserva;
> as migrations do recorte (incluindo as duas 0008 de `fornecedores` e a uuid de `contas` em três
> passos); nenhum segredo no repositório; o Sentry sem corpo, variáveis locais nem `DETAIL`. O
> `seed_demo` usa celulares distintos, então a 0006 de `contas` não esbarra em duplicata no
> banco da demonstração.

**Item 3 — o `/code-review` da Thábata** *(11/12/2026; `claude/orquestracao-e-modelos.md`
§10.6)*. Esforço `medium`, sobre o mesmo recorte: uma worktree com o HEAD em
`etapa/E3.x-fechada` e os arquivos de `101560a`, para que o diff fosse o recorte inteiro — 282
arquivos, com `scripts/`, `.claude/` e `.github/`. Foram **oito achados**, cada um conferido
no código de `101560a`. Seis já estavam na tabela acima, com dono. Dois são novos, o **A54** e
o **A55**. **Nenhum bloqueante novo:** o 1 é o A25 e o 5 é o A26, que a Thábata decidiu em
10/12 que não bloqueiam. O A54 é latente, e o A55 tem contorno.

| # | Achado do `/code-review` | Onde | Encaminhamento |
|---|---|---|---|
| 1 | Depois do prazo do Pix, ninguém cancela: o `_pendentes` recusa *"Recebi o Pix"* e *"Cancelar por falta de pagamento"*, e sem a T-067 a reserva fica em `AGUARDANDO_PAGAMENTO` e prende o horário — e também o pet (`PetJaAgendado`) | [agendamentos/services/pix_do_fornecedor.py:95-98] | **= A25 → T-067** |
| 2 | O `DETAIL` ainda chega ao Sentry pelos `logentry.params` e pelos breadcrumbs de logging | [config/settings.py:95-106] | **A54 → T-040** (novo) |
| 3 | O tempo de resposta do *"Esqueci a senha"* revela quem tem conta | [contas/views_conta.py:112] | **= A30 → T-041** |
| 4 | Um pet shop pode ser aprovado sem chave Pix — e, com a empresa criada, a chave não entra mais pelo Admin | [fornecedores/services.py:351] | **= A33 → T-072**; a segunda parte é o **A55 → T-071** (novo) |
| 5 | O *"segundo toque"* compara só tutor, pet shop e início: o Thor com banho às 14h que volta com banho e tosa cai na reserva antiga, e a tosa some | [agendamentos/views.py:934] | **= A26 → G110 (d)** (o caso *"o Thor sozinho e outros serviços"* já está lá) |
| 6 | O *"Total da reserva"* soma o pet cancelado | [agendamentos/services/minhas_reservas.py:170-173] | **= A36 → T-033 · T-035** |
| 7 | Editar um endereço pode desfazer o *"Usar como padrão"* de outra aba | [contas/services.py:160-169] | **= A45 → G111 (d)** |
| 8 *(menor)* | Sem limite de envios no *"Esqueci a senha"* e no *"Mandar de novo"* | [contas/views_conta.py:137] | **→ T-041** (já no Objetivo dela) |

## 14. Achados do fechamento da E6

> **T-048, 11/12/2026.** Revisão local do recorte **`etapa/E3.5-fechada`..`b72eecf`** —
> **inteiro, por decisão da Thábata** (`claude/orquestracao-e-modelos.md` §10.6, *"da última
> tag até a `main`"*): 14 PRs, 136 arquivos. Entram a E6 — T-021 (#131), T-022 (#134) e
> T-067 (#133) —, o que já tinha entrado da E4 — T-018 (#124), T-019 (#125), T-023 (#135),
> T-025 (#136) e T-029 (#137) —, a T-086 (#129), a T-087 (#130), a T-064 (#128) e o ajuste do
> taxi dog desativado (#132). O recorte da E4 (T-049) passa a começar em `etapa/E6-fechada`
> (nota no §13). Sete revisores: `revisor-de-notificacoes` (obrigatório),
> `revisor-de-agenda`, `revisor-financeiro`, `revisor-de-seguranca`, `revisor-de-codigo`
> (duas metades) e `revisor-de-testes`. As ferramentas do agente (`scripts/`, `.claude/`,
> `.github/`) ficam com o `/code-review` da Thábata. Cada achado foi conferido no código de
> `b72eecf` antes de entrar aqui; cada PR já tinha passado pelos revisores dele, e o foco foi o
> que só aparece com as tarefas juntas.
>
> **Item 1 (`docs/arch/telas.md` §17.4).** As telas da E6 são os blocos *"Mensagens
> simuladas"* e *"Saúde"* do painel da equipe (§17.11.18, da T-022 e da T-021): os dois seguem
> *"Ainda não disponível"*, com um texto que esperava as duas tarefas já entregues, e sem dono
> (A56). **Decisão da Thábata: não bloqueia** — viram o **G120**, e o texto passa a citá-lo. A
> *"Reserva expirada"* da T-067 tem tela e teste.
>
> **Um bloqueante, decidido pela Thábata em 11/12:** o A57 virou a **T-088**, e a T-048 espera
> por ela; a tag vai em `b72eecf`, o commit revisado. Os demais são não bloqueantes, cada um
> com dono; o A59 (500 ao fechar vaga) foi apontado como bloqueante, e ela decidiu que vai para
> a T-024. O A76 antecipa o G111 (b) para a T-026 (decisão dela). A T-024 e a T-026 estavam em
> andamento noutra sessão nesta data — as linhas novas nos blocos delas precisam chegar a elas.
>
> **Fechada em 13/12/2026:** a T-088 (#145) entrou, o `/code-review` da Thábata (item 3, abaixo
> da tabela) não trouxe bloqueante novo, e a tag **`etapa/E6-fechada`** está em `b72eecf`, o
> commit revisado. O recorte da E4 (T-049) começa nela.

| # | Achado | Onde | Revisor | Encaminhamento |
|---|---|---|---|---|
| A56 | **Os blocos *"Mensagens simuladas"* e *"Saúde"* do painel da equipe seguem *"Ainda não disponível"*,** com o texto *"Aparece quando o motor (T-022) começar a gravar o log"* e *"quando o worker (T-021) … estiver no ar"* — as duas já entregues; nenhuma tarefa nem G ligava os blocos | [agendamentos/services/painel_equipe.py:55-56] · [templates/equipe/visao_geral.html:93-101] | item 1 | **→ G120** (não bloqueia, decisão da Thábata); o texto cita o G120 desde a T-048 |
| A57 | 🔴 **As mensagens por evento não têm produtor nem dono:** *Pix confirmado*, *Reserva cancelada por falta de pagamento* (que sai também na expiração), *Serviço concluído*, *Não comparecimento declarado* e *Móvel — sua vez* (`notificacoes.md` §10, §6.1). A T-067, a T-025 e o *"Recebi o Pix"* dizem *"a mensagem é da E6 (T-022)"*; a T-022 fez só M1–M4 e deixou o resto *"para as tarefas da E4"*. O `TipoMensagem` nem tem os tipos do Pix | [notificacoes/models.py:15-30] · [agendamentos/services/expiracao_pix.py:30-32] · [agendamentos/services/fila_do_dia.py:33-34] · [agendamentos/services/pix_do_fornecedor.py:22] | notificações · testes | ✅ **Resolvido na T-088 (#145), 13/12/2026** (era bloqueante, decisão da Thábata) |
| A58 | **Ninguém grava `NAO_RESPONDEU`:** o docstring da `Confirmacao` diz que é o motor; a agenda do dia nunca mostra *"Sem resposta"*. No MVP o tutor não tem como responder | [agendamentos/models/reserva.py:177-183] · [agendamentos/services/agenda_do_dia.py:51] | notificações | **→ G121 (f)** — decisão da Thábata: não gravar no MVP; o docstring diz isso desde a T-048 |
| A59 | **Fechar parada de cidade que saiu de *"Onde atende"* dá 500:** a linha do roteiro e as paradas ficam ativas; *"Tirar do roteiro"* e *"Fechar este horário"* passam pelo `validar_declaracao_movel` e as views não tratam o `ValidationError`; o gerador alarma todo dia | [agendamentos/services/parada_movel.py:316] · [agendamentos/views_vagas.py:321-324, 373-377] · [fornecedores/services.py:503-514] | código | ✅ **T-024** *(11/12/2026)* · G122 (a) |
| A60 | **A M1 pede um Pix já vencido:** o atraso máximo (30 min) é maior que o prazo do Pix (20 min), e a varredura não confere o `pix_no_prazo` — com o worker atrasado, a M1 sai `SIMULADA` entre 21 e 30 min (`docs/arch/modelagem-dados.md` §3.7.3, decisão (2)); não há teste de que a reserva `EXPIRADO` não recebe a régua | [notificacoes/services.py:164-195] | notificações · financeiro · testes | ✅ **Resolvido na T-088 (#145):** a M1 depois do `pix_expira_em` grava `SUPRIMIDA` (`PRAZO_DO_PIX`) |
| A61 | **A varredura não se protege por reserva:** um dado ruim derruba a passada inteira, a cada minuto; com `max_attempts=1` vira só uma `Failure` no Admin, e o `/health/` segue 200 — o sinal de vida só prova o cluster de pé (§4.23) | [notificacoes/services.py:153-216] · [nucleo/worker.py:31-50] | notificações · código · testes | ✅ **T-088 (#145)** (o `try` por reserva e por evento) · **→ G120** (a `Failure` no *"Saúde"*) |
| A62 | **O prazo do Pix congelou, o texto não:** *"não foi confirmado em {N} minutos"* e *"criadas nos últimos {N} min"* com o parâmetro de hoje; docstrings de `pix_aguardando` e `agenda_do_dia` falsos depois da T-067 | [agendamentos/views.py:1056] · [templates/agendamentos/reserva_criada.html:36] · [agendamentos/views_equipe.py:42] · [templates/equipe/pix.html:9, 49] · [agendamentos/services/painel_equipe.py:118-121] · [agendamentos/services/agenda_do_dia.py:9-10] | código · financeiro | **→ G121 (a)** |
| A63 | **`PIX_PRAZO_MINUTOS` sem piso:** em 0, o CHECK recusa todo checkout (500) | [agendamentos/models/reserva.py:98, 145-146] · [nucleo/parametros.py:57] | código | **→ G121 (b)** |
| A64 | **A régua tem a própria lista do que *"ainda vale"*,** fora de `STATUS_ATIVOS` | [notificacoes/services.py:164-172] | código | **→ G121 (c)** |
| A65 | **M3 e M4 no mesmo minuto, às 7h** (atendimento 7h30–11h, sem confirmação) — falta a regra de colisão | [notificacoes/services.py] · `notificacoes.md` §2, §3 | notificações | **→ G121 (d)** — a decidir |
| A66 | **A M4 deslizada diz *"Faltam 4h"*** quando falta 1h | `notificacoes.md` §10 (M4a) | notificações | **→ G121 (e)** — com o G2 |
| A67 | **Worker parado por mais que a antecedência:** a M2–M4 devida de atendimento que já passou não ganha linha nenhuma | [notificacoes/services.py:177-184] | notificações | **→ G83** (worker no teste) · **G120** (o *"Saúde"*) |
| A68 | **O CHECK `reserva_pix_expira_depois_da_criacao` não tem teste de rejeição** | [agendamentos/models/reserva.py:95-99] | testes | **→ G121 (g)** |
| A69 | **O Admin do django-q2 executa código:** `Schedule` editável (`func="os.system"`) e `resubmit` de qualquer `func` | [config/settings.py:213] · [nucleo/admin.py:76-84] | segurança | **→ G121 (h)** — antes de o worker rodar no teste (T-043) |
| A70 | **O `OrmQ` é pickle assinado com a `SECRET_KEY`:** com `DEBUG` (chave de dev pública) ou com a chave do G116, quem tem o banco da demonstração roda código no worker ou no Admin | django-q2 · [config/settings.py:42] | segurança | **→ G121 (h)** · G116 · G83 |
| A71 | **O Admin do agendamento deixa editáveis os 5 campos da 0012**, e o `save_model` só remaneja: a correção some com *"salvo"* | [agendamentos/admin.py:184-210, 257, 328-338] | agenda | **→ G122 (f)** |
| A72 | **O Admin do roteiro salva por `salvar_padrao`,** sem o D3 e sem levar a mudança às paradas geradas | [agendamentos/admin.py:481-483] · [agendamentos/services/parada_movel.py:366] | agenda · código | **→ G122 (g)** |
| A73 | **O Pix pendente conta como cliente no *"Tirar do roteiro"*:** a parada fica e, quando o Pix expira, segue aberta e vendendo no lugar antigo | [agendamentos/services/vagas_e_horarios.py:307-317, 360-366] | agenda · testes | ✅ **T-024** *(11/12/2026)* · G122 (b) |
| A74 | **Deadlock da reserva com *"Horário da loja"* e *"Fechar horário"*** (lock por id × por sequência) → 500 na tela | [agendamentos/views_vagas.py:507-510, 541-550] · [agendamentos/services/vagas_e_horarios.py:639, 813] | agenda | ✅ **T-024** *(11/12/2026)* · G122 (c) |
| A75 | ***"Fechar o dia todo"* com cliente em andamento** oferece o pedaço que já passou, e o fechamento inteiro falha | [agendamentos/services/vagas_e_horarios.py:788-824] | código | ✅ **T-024** *(11/12/2026)* · G122 (d) |
| A76 | **O gatilho do G111 (b) disparou:** a T-025 pôs o remanejo na fila do dia; o lock invertido com o *"Recebi o Pix"* e o `criar_reserva` é de uso diário. E a concorrência da fila só é testada em sequência | [agendamentos/services/fila_do_dia.py:269-290] · [agendamentos/services/remanejo.py:113, 159-161] | agenda · testes | **→ T-026** (decisão da Thábata) |
| A77 | **Taxi dog sem isolamento testado:** `ParadaTaxiDog` e `TentativaContato` sem manager de escopo; a `ViagemTaxiDog` sem teste A×B — a T-030 mostra o endereço completo | [agendamentos/models/taxi_dog.py:59, 117, 179] | segurança · testes | **→ T-030** (com `revisor-de-seguranca`) · T-042 |
| A78 | **`incluir_parada` aceita `EXPIRADO` e `CANCELADO`** e não confere data nem janela; só o `CANCELADO` tem teste de que libera o lugar | [agendamentos/services/taxi_dog.py:43-48] | agenda · testes | **→ T-030** |
| A79 | **A regra do taxi dog no `clean()`** lê por FK (§4.1.1); o `IntegrityError` das constraints sai cru; `DEFERRABLE` a decidir antes de existir dado | [agendamentos/models/taxi_dog.py:92-111, 156-166] | código · agenda | **→ T-030** |
| A80 | ***"Não ofereço"* o taxi dog com reservas futuras já vendidas** só diz *"Taxi dog salvo."* | [fornecedores/services.py:552, 577-578] · [catalogo/views.py:385-386] | financeiro | **→ T-030** |
| A81 | **O *"Não compareceu"* não olha o taxi dog:** sem ida registrada, grava `NAO_COMPARECEU` com origem `CLIENTE` quando o caso é do fornecedor | [agendamentos/services/fila_do_dia.py:116-129] | financeiro | ✅ **T-032** *(12/12/2026)* — com taxi dog, só com a `BuscaNaoRealizada` marcada; o desenho é a Dúvida 1 do PR |
| A82 | **O pet shop passou a gravar dado do tutor e do pet** (*"O que foi feito"*, peso medido, a ligação do taxi dog), fora do inventário do §16.4 e do §16.5; o §16.7 ficou desatualizado | [agendamentos/services/fila_do_dia.py] · [agendamentos/models/taxi_dog.py:179] | segurança | **→ T-042** · **T-078** |
| A83 | **O 403 ao `OPERADOR` só tem teste em `GET`;** falta o A×B no `POST` do roteiro | [agendamentos/views_vagas.py:306, 353, 483, 519] · [catalogo/views.py:126, 229, 330, 423] | segurança | **→ T-075** |
| A84 | **O Admin do `Profissional` troca a função** com agenda ou viagem futura | [fornecedores/admin.py:383-388] | agenda | **→ G122 (h)** |
| A85 | **Reabrir pelo Admin a parada fechada pelo roteiro** — o form não limpa o marcador; só a porta do serviço tem teste | [agendamentos/admin.py] (`ParadaMovelForm`) | testes | **→ G122 (i)** |
| A86 | **Fechar não tem volta na tela** — móvel (`parada_movel_unica` conta a inativa) e Pet Shop (`Bloqueio` sem *"Reabrir"*) | [agendamentos/models/parada_movel.py:136-140] · [agendamentos/views_vagas.py:267] | agenda | **→ G122 (e)** — a decidir |
| A87 | **Regras copiadas entre módulos de PRs diferentes** (gerador × vagas, cidades do móvel, `_travar`/`_plural`, peso, `VAGAS_MAX`, slug `"banho"`) | [agendamentos/services/vagas_e_horarios.py:386-412] · [agendamentos/services/horizonte.py:94-139] · [agendamentos/services/fila_do_dia.py:72] · [pets/forms.py:20] · [agendamentos/views_vagas.py:61-64] · [catalogo/views.py:219] | código | **→ G122 (j)** |
| A88 | **O *"Chegou"* não registra quem clicou,** e o docstring diz que sim | [agendamentos/services/fila_do_dia.py:15-17, 167-176] | código | **→ G122 (k)** — T-026 |
| A89 | **O histórico do pet (G119 (e))** leria o registro técnico de outra empresa se lesse `pet.agendamentos` | [templates/painel/_dialogos_fila.html] | segurança | **→ G119 (e)** (nota) |

> **Conferido sem achado** (resumo dos revisores): a trava do motor — dois `UNIQUE` parciais e o
> CHECK da `SUPRIMIDA` —, sem duplicata nem com duas varreduras; a janela de silêncio desliza
> só para frente, e o que passa do início ou do atraso máximo vira `SUPRIMIDA` com motivo; o
> motor lê o `inicio` combinado, e nada da E4 desloca a régua; relógio só por `nucleo.tempo` e
> parâmetros no registro; a expiração do Pix com prazo congelado, borda única com o
> `pix_no_prazo`, lock na ordem do §10.7, idempotente, com as duas corridas testadas em duas
> conexões; a migration 0015 (backfill, `NOT NULL`, CHECK, nessa ordem); o worker
> (`garantir_agendamentos` idempotente, `catch_up=False`, sinal de vida com borda de 5 min); o
> teto `Σ vagas ≤ vans` em toda porta da tela e do gerador, com o `Fornecedor` travado; as
> exclusion constraints de `Agendamento` intocadas, e as do taxi dog como o SQL do §10.2;
> `STATUS_ATIVOS` como regra única em vagas, fila e parada; o isolamento das telas novas do dono
> (`unidade_do_dono`, `.para(membro)`, 404 à empresa B) e da fila do dia; Minha conta (tudo do
> `PerfilCliente` da sessão, senha conferida antes da unicidade, outras sessões caem, `never_cache`);
> o `/health/` sem detalhe interno; nenhum segredo no repositório; o preço em lote (T-019) não
> relê reserva criada; centavos inteiros; o valor do taxi dog congelado; o peso aferido só como
> medição.

**Item 3 — o `/code-review` da Thábata** *(11/12/2026; `claude/orquestracao-e-modelos.md`
§10.6)*. Esforço **alto**, sobre o mesmo recorte: uma worktree com o HEAD em
`etapa/E3.5-fechada` e os arquivos de `b72eecf`, para que o diff fosse o recorte inteiro — 136
arquivos, com `scripts/`, `.claude/` e `.github/`. Foram **seis achados**, cada um conferido no
código de `b72eecf` e na `main` de hoje. Três já estavam na tabela acima, com dono; o 6 também,
com uma frase nova. Dois são novos, o **A90** e o **A91**. **Nenhum bloqueante novo**
(decisão da Thábata): os dois são erros barulhentos, sem dado errado, fora do código da E6.

| # | Achado do `/code-review` | Onde | Encaminhamento |
|---|---|---|---|
| 1 | A parada fechada pelo *"Tirar do roteiro"* não reabre no Admin: o `full_clean` do form barra no CHECK `parada_movel_fechada_pelo_roteiro_so_fechada` antes de o `editar_parada` limpar a marca, e o campo é só leitura | [agendamentos/admin.py:134] | **= A85 → G122 (i)** (confirmado: o CHECK recusa) |
| 2 | Fechar vaga de cidade que o dono deixou de atender dá 500 | [agendamentos/views_vagas.py:322, 375] | **= A59 → T-024** |
| 3 | *"Fechar das 0h às 16h e das 17h às 0h"* sempre falha no dia de hoje | [agendamentos/services/vagas_e_horarios.py:824] | **= A75 → T-024** |
| 4 | O *"O que foi feito"* é recusado e o texto se perde: o `maxlength` conta a quebra de linha como 1, o envio manda CRLF (2) — 495 caracteres em 8 linhas chegam com 503 | [agendamentos/services/fila_do_dia.py:221] | **A90 → G124 (a)** (novo) |
| 5 | Minutos enormes no catálogo e nas condições dão 500 (`DataError` no `smallint` ou `ValidationError` sem tratamento), e o dono perde o que digitou | [catalogo/formularios.py:33] · [fornecedores/services.py:593] | **A91 → G124 (b)** (novo) |
| 6 | O tutor lê que *"o horário ficou livre"*, mas ele segue preso até o worker rodar — em produção, para sempre (G83) —, e o *"Agendar de novo"* não o encontra; os minutos do texto vêm do parâmetro de hoje | [agendamentos/services/minhas_reservas.py:142] | **= G83 → T-043** (o horário preso; a alternativa de expirar na leitura vai para lá) · **= A62 → G121 (a)** (os minutos e, agora, a frase) — decisão da Thábata: não bloqueia |

## 15. Achados do fechamento da E4

> **T-049, 14/12/2026.** O recorte é **`etapa/E6-fechada` (`b72eecf`)..`d3b8ab7`**, a `main`
> do dia (decisão da Thábata na T-048, `docs/fila.md`). O código da T-018, T-019, T-023,
> T-025 e T-029 já foi revisado no §14 e fica fora; o que as tarefas seguintes mudaram nele
> entra.
>
> **Item 3 — o `/code-review` da Thábata** *(14/12/2026; `claude/orquestracao-e-modelos.md`
> §10.6)*. Esforço **alto**, numa worktree com o HEAD em `etapa/E6-fechada` e os arquivos de
> `d3b8ab7`, para que o diff fosse o recorte inteiro. Foram **sete achados, todos novos, todos
> corrigidos** no PR da T-049, cada um com o teste vermelho antes da correção. Três pediram
> decisão da Thábata, tomada no mesmo dia: o **A94** (o pet sob cuidado do pet shop impede a
> exclusão da conta — fechado, depois da revisão, como *"todo atendimento de hoje
> impede"*), o **A97** (a recusa vale antes do horário combinado quando houve consulta) e o
> **A98** (a consulta vale só para o horário consultado e se encerra na
> remarcação). O que sobrou das correções está no **G147**.
>
> **A revisão das correções** *(14/12/2026)*. Seis revisores (agenda, código, testes,
> segurança, notificações e financeiro) leram as correções A92–A98: nada bloqueante. Três
> ressalvas viraram correção no mesmo PR, cada uma com o teste vermelho antes: a pergunta do
> dono que chega entre a tela e o toque do *"Cancelar"* (a escada é recusada sob a trava, A97);
> a aba velha do *"Remarcar"* da reserva consultada (leva à consulta, A97); e o 429 da tela de
> excluir com reserva, que passou a dizer por quê (A95). Três casos do A94 voltaram à Thábata,
> que fechou a regra no mesmo dia (linha do A94). O resto está no **G147** (c) a (l). Esta não é
> a revisão do item 2 da T-049, que cobre o recorte inteiro.
>
> **Item 1 (`docs/arch/telas.md` §17.4)** *(19/12/2026)*. Em `d3b8ab7`, toda tela da E4 tem
> rota, template e teste:
> - Vagas e Horários; pedido de remarcação; fila do dia, com as ações;
> - montagem do taxi dog; tela do motorista; busca não realizada, do dono e do tutor;
> - do tutor: cancelar, remarcar e consulta por atraso; avaliação e contestação;
> - fechar o dia e a página do fechamento; relatório; minha confiabilidade; resultado do mês;
>   custos; pet que faleceu.
>
> Nenhuma é *"Ainda não disponível"*, e não há pendência aberta para o designer. **Faltam três
> saídas do taxi dog que estão nos mocks validados:** *"Remarcar sem taxi dog"* (A99),
> *"Problema nosso"* (A100) e *"Ninguém em casa"* (X7, G132 (c)). **Decisão da Thábata: elas
> não seguram a tag** e viram a **T-096**, antes do piloto.
>
> **Item 2 — a revisão local** *(19/12/2026)*. Oito revisores trabalharam em paralelo:
> - `revisor-de-agenda`, obrigatório, em duas metades: (1) fila, remarcação, consulta e
>   cancelamento; (2) taxi dog, fechar o dia, saídas do pet e função do profissional;
> - `revisor-de-codigo`, em duas metades: `agendamentos/` e o resto;
> - `revisor-de-testes`, `revisor-financeiro`, `revisor-de-seguranca` e
>   `revisor-de-notificacoes`.
>
> Os revisores leram o código da `main` em `cd26199`, nos arquivos do recorte, e não uma
> worktree em `d3b8ab7`, que traria de volta o A92–A98, já corrigido. O código posterior ao
> recorte entra só onde o achado aparece junto com o da E4: é o caso do cartão *"Devolver pelo
> Pix"* da T-073 (#183). Cada achado foi conferido no código antes de entrar aqui. As
> ferramentas do agente (`scripts/`, `.claude/`, `.github/`) não estão no recorte.
>
> **Três bloqueantes, decididos pela Thábata em 19/12:** o A101, o A102 e o A104 viram a
> **T-095**, e a T-049 espera por ela. A tag vai em `d3b8ab7`, o commit revisado, como no §13 e
> no §14.
> - O **A103** não bloqueia, e a regra foi fechada no mesmo dia: **Pix a devolver impede a
>   exclusão da conta** (`docs/arch/seguranca-lgpd.md` §16.4.1 item 3) → **T-097**.
> - Os demais são não bloqueantes, cada um com dono: **G149** (agenda, taxi dog e dinheiro),
>   **G150** (notificações) e **G151** (código, seed e testes).
> - Dois revisores sugeriram bloqueante para teste que falta sobre código que hoje está certo:
>   a guarda *"O motorista já está com o pet"* e os ramos do cartão *"Devolver pelo Pix"*. Os
>   dois testes entram nas tarefas que mexem nesses códigos: a guarda na T-096 e os ramos do
>   cartão na T-095.
>
> **Fechada em 20/12/2026 (item 4):** a T-095 (#195) entrou e corrigiu o A101, o A102 e o A104, e
> a tag **`etapa/E4-fechada`** está em `d3b8ab7`, o commit revisado. O recorte da E7 (T-051)
> começa nela.

| # | Achado do `/code-review` | Onde | Encaminhamento |
|---|---|---|---|
| A92 | **A tela de cancelar dava 500** quando a reserva não tinha mais nada a cancelar e a URL trazia `?pet=` (duas abas, ou a URL velha recarregada): o `previa(reserva)` de reserva voltava a recusar, sem ninguém tratar. A tela da consulta de atraso, depois de um POST que falhou, também | [agendamentos/views_cancelar.py:141, 290] | ✅ **Corrigido na T-049:** as duas voltam ao detalhe com a mensagem |
| A93 | **O pet que faleceu ficava na viagem montada do taxi dog:** o falecimento cancela mesmo com o pet numa viagem (o cancelamento do tutor recusa esse caso), e a parada seguia na tela do motorista | [agendamentos/services/pet_que_faleceu.py:130] | ✅ **Corrigido na T-049:** depois do commit, a parada sem história sai e a viagem que ficou vazia é desfeita; a parada com história (chegada ou ligação) é prova e fica, e vai ao log como erro. É a mesma rede do *"Fechar o dia"*, agora numa função só (`taxi_dog.tirar_das_viagens`) |
| A94 | **Excluir a conta com o pet ainda no pet shop apagava o endereço da volta:** só a reserva futura impedia, e a anonimização zera o endereço de toda reserva — inclusive a do pet em banho, esperando a volta do taxi dog | [agendamentos/services/exclusao_de_conta.py:107] | ✅ **Decisão da Thábata (14/12/2026): o pet sob cuidado do pet shop impede a exclusão.** A revisão de segurança achou três casos em que o pet ainda podia estar com o pet shop (sem *"Chegou"*, o tutor entrega logo depois; o taxi dog sem o *"Com o pet"*; concluído no balcão e ainda não buscado), e a Thábata fechou no mesmo dia: **todo atendimento de hoje impede, até a meia-noite** (salvo cancelado, expirado e não comparecimento), e o pet buscado pelo taxi dog e não entregue impede qualquer que seja o status. Regra em `docs/arch/seguranca-lgpd.md` §16.4.1 item 3; o texto da tela é provisório → **G147 (b)** |
| A95 | 🔒 **"Excluir conta" conferia a senha sem limite de tentativas** — celular, e-mail e senha já passavam pelo limite da Minha conta; com a sessão de alguém, dava para testar senhas à vontade | [contas/views_minha_conta.py:201] | ✅ **Corrigido na T-049:** soma no mesmo limite (§16.6) e responde 429 |
| A96 | **"Ver outros horários" do pedido de remarcação não remarcava** o horário que ficava no dia de uma sugestão: o plano do POST guardava um horário por dia (`horarios_parecidos`), e a lista mostrava o segundo melhor daquele dia — *"Esse horário acabou de ser ocupado"* com o horário livre | [agendamentos/services/pedido_remarcacao.py:483] | ✅ **Corrigido na T-049:** o plano é `horarios_livres` — todo horário livre, como na remarcação pelo tutor |
| A97 | **Consultado antes do horário, o tutor pagava 25% ao recusar:** o *"Perguntar ao tutor"* sai antes do combinado quando a fila já deslizou, mas a recusa exigia o horário combinado já passado; até lá, o cancelar seguia a escada | [agendamentos/services/consulta_de_atraso.py:276] · [agendamentos/services/cancelamento.py:205] | ✅ **Decisão da Thábata (14/12/2026): a recusa vale antes do início quando houve consulta** — para os pets `AGENDADO` da reserva consultada (`cancelamentos.md` §7.5) |
| A98 | **A consulta valia para sempre:** remarcada pela própria consulta, passado o horário novo, o tutor recusava de novo sem custo, ou remarcava outra vez como atraso do pet shop sem gastar o limite — e repetia. E o horário novo atrasado nunca era consultado (a trava era *"uma por reserva"*) | [agendamentos/services/cancelamento.py:236] | ✅ **Decisão da Thábata (14/12/2026): a consulta vale só para o horário consultado e se encerra na remarcação.** A `faixa` da `ATRASO_1H30` passa a ser o número da remarcação da reserva, como no `REMARCADO` e na M2–M4 (`docs/arch/motor-notificacoes.md` §15.2): o horário novo, se atrasar, tem a sua consulta. A corrida de dois toques no *"Remarcar"* da consulta → **G147 (a)** |

**Itens 1 e 2 — a tela e a revisão local** *(19/12/2026)*. Cada achado foi conferido na `main` de `cd26199`.

| # | Achado | Onde | Revisor | Encaminhamento |
|---|---|---|---|---|
| A99 | ***"Remarcar sem taxi dog"* não existe** (`tutor-agendamentos.html` I1, I3). Na Dúvida 3 da T-032, a Thábata o deu à T-033, que terminou sem ele (*"não está no Pronto quando"*). O G132 (b) seguiu apontando para uma tarefa fechada, e o estado `REMARCOU_SEM_TAXI_DOG` não tem produtor | [templates/agendamentos/busca_nao_realizada.html:7] · [agendamentos/views_busca.py:12] | item 1 | **→ T-096** (não bloqueia, decisão da Thábata) |
| A100 | ***"Problema nosso"* sem porta nem dono** (`taxi-dog.html` X6, `cancelamentos.md` §4.4 item 3). Na Dúvida 4 da T-032 ficou para a T-035, que não o construiu: o *"Fechar o dia"* cancela por período e a reserva inteira. O G132 (a) só dizia *"triagem"* | G132 (a) · [agendamentos/services/busca_nao_realizada.py:28] | item 1 | **→ T-096** (não bloqueia, decisão da Thábata) |
| A101 | 🔴 **O *"Cancelar com estorno integral"* do pedido de remarcação cancela pet que já está com o pet shop.** Ele cancela todo pet em `STATUS_ATIVOS` sem as conferências do cancelamento do tutor: *"Chegou"*, `EM_ANDAMENTO`, viagem do taxi dog. Também não chama o `tirar_das_viagens`. Exemplos: o Thor com *"Chegou"* vira `CANCELADO` no banho, e o cartão do dono manda devolver o Pix inteiro; o pet *"Com o pet"* fica no carro sem volta. Com um pet `EM_ANDAMENTO` na reserva, a transição levanta `TransicaoInvalida`, que ninguém trata, e o pedido dá 500 a cada toque, até o horário atingido passar | [agendamentos/services/pedido_remarcacao.py:526-547] · [agendamentos/views_pedido.py:94-98] | agenda (as duas metades) | ✅ **Corrigido na T-095** *(19/12/2026, decisão da Thábata)*: o pedido cancela só quem o cancelamento do tutor cancelaria; quem fica é atendido e o taxi dog segue com ele (`cancelamentos.md` §5.5). A confirmação diz quem fica e por quê, o toque leva o número da tela, e o pet cancelado sai da viagem montada (`tirar_das_viagens`). As ressalvas da revisão → **G153** |
| A102 | 🔴 **A contestação mostra ao tutor um valor, e o cartão do dono, outro.** A tela *"Contestar o não comparecimento"* conta só o `valor_centavos` do pet. O cartão *"Devolver pelo Pix"* soma o taxi dog quando é essa declaração que o leva. Com banho de R$ 80,00 e taxi dog de R$ 20,00, o tutor lê *"devolve R$ 40,00"* e o dono, *"Devolver R$ 50,00"*. A ajuda do cartão manda o dono usar *"o valor que o cliente viu"*. O *"em até 24 horas"* da tela é fixo, e o prazo do cartão vem do parâmetro | [agendamentos/services/contestacao.py:72-78] · [templates/agendamentos/contestar.html:17] · [agendamentos/services/devolucao_pix.py:319-330] | financeiro | ✅ **Corrigido na T-095** *(19/12/2026)*: a contestação lê a conta do cartão (`devolucao_pix.valores_da_declaracao`), com *"com o taxi dog"* quando ele entra, e o prazo de devolver é o `DEVOLUCAO_PIX_HORAS`. Os ramos do cartão ganharam teste com a invariante (o taxi dog numa linha só). As ressalvas da revisão → **G153** |
| A103 | **A exclusão de conta não olha o Pix a devolver.** O G139 (c) tinha a T-042 como gatilho, e a T-042 (#170) passou sem tratar. Depois, a T-073 levou o cartão a quatro fontes: fechar o dia, cancelamento, não comparecimento e contestação aceita. O tutor que exclui a conta devendo receber some do cartão sem nome nem celular | [agendamentos/services/exclusao_de_conta.py:162-188] | testes · código · financeiro | ✅ **Regra decidida pela Thábata (19/12/2026): Pix a devolver impede a exclusão** (`docs/arch/seguranca-lgpd.md` §16.4.1 item 3) — feito na **T-097**. Não bloqueia a tag |
| A104 | 🔴 **O `PetJaAgendado` dá 500 nas três remarcações.** O `_conferir_pet_livre` levanta `PetJaAgendado`, que é `ReservaInvalida` e não `RemarcacaoInvalida`. O *"Remarcar"* do tutor, o *"Remarcar"* da consulta e o pedido de remarcação não o tratam. O plano oferece o horário em que o pet já tem outro agendamento. O tutor toca e recebe 500, toca de novo e recebe 500 de novo, sem saber por quê. A T-035 trata o mesmo erro (`ErroDeReserva`) | [agendamentos/services/remarcacao.py:410-427] · [agendamentos/views_cancelar.py:222-225, 273-283] · [agendamentos/views_pedido.py:94-98] | agenda | ✅ **Corrigido na T-095** *(19/12/2026)*: a recusa é `RemarcacaoInvalida` (`PetJaAgendadoNaRemarcacao`), com a mensagem na tela nas três portas, e as listas de horários deixam de fora o horário em que o pet já tem outro agendamento |
| A105 | **A viagem sem nenhum grupo vivo nunca fica *"Feita"*** (`feita = bool(grupos) and …`). Ela vira *"Agora"* do carro pelo resto do dia, e o aparelho do motorista é levado a ela toda vez que abre a lista. Nasce no fluxo normal da busca não realizada (as paradas com chegada são história e ficam) e nas saídas que não chamam o `tirar_das_viagens` | [agendamentos/services/motorista_taxi_dog.py:241-245, 265-271] | agenda | **→ G149 (a)**, com o G147 (g) |
| A106 | **A consulta de 1h30 sai para o pet que está numa viagem do taxi dog, mas o tutor não tem a recusa.** Do lado do tutor, a recusa, o botão do detalhe, a página da consulta e a remarcação excluem esse pet. O cartão do dono diz *"O tutor já foi consultado"*, e o dono também não tem porta: o *"Problema nosso"* é o A100 | [agendamentos/services/consulta_de_atraso.py:239-248] · [agendamentos/services/cancelamento.py:206] | agenda | **→ G149 (b)**, a decidir |
| A107 | **O falecimento isento contorna a escada e o §4.4:** o `_cancelavel` confere só status e horário, e o *"Trazer de volta"* mantém o cancelamento isento. Exemplos: o banho de R$ 80,00 informado às 13h para as 15h, depois desfeito, devolve R$ 80,00 em vez de R$ 60,00; a busca já provada também devolve tudo | [agendamentos/services/pet_que_faleceu.py:126-127, 180-190] | financeiro | **→ G149 (c)**, a decidir |
| A108 | **A Receita e as Vendas contam só o `CONCLUIDO`.** A retenção (25% da escada, 50% do não comparecimento, taxi dog retido na busca) nunca entra no Resultado do mês nem no relatório, e os documentos não dizem se a retenção é receita | [financeiro/services/resultado.py:246-266] · [financeiro/services/relatorio.py] | código · financeiro | **→ G149 (d)**, a decidir |
| A109 | **Aprovar o CNPJ novo não olha a chave Pix do tipo CNPJ:** o checkout segue mandando o Pix para a chave do CNPJ antigo | [fornecedores/mudancas.py:234-251] | código | **→ G149 (e)**, a decidir |
| A110 | **As escritas do tutor que correm junto com a exclusão regravam o que ela apagou:** o `remarcar_com_o_pix`, o avaliar, o contestar, o endereço e o *"trocar"*. Elas não releem a conta sob a trava, e só o `criar_reserva` relê. O `remarcar_com_o_pix` também não reconfere o `is_active` nem o `APROVADO` | [agendamentos/services/fechamento.py:620-664] · [agendamentos/services/avaliacao.py:153-157] · [agendamentos/services/contestacao.py:158-160] · [contas/services.py:162-171] | segurança · código | **→ G149 (f)** |
| A111 | **A remarcação põe a van antiga do pet na frente das escolhidas da parada** (`docs/arch/modelagem-dados.md` §3.5.5.10): as vans trocam de cidade contra a declaração do dono. Não há agenda dupla | [agendamentos/services/remarcacao.py:479-483] | agenda | **→ G149 (g)** |
| A112 | **A parada *"só para quem já está"* conta vagas mortas no teto:** quem sai dela deixa uma vaga que ninguém compra e que segue somando em Σ vagas ≤ vans. É um bloqueio falso, para o lado seguro | [agendamentos/services/pedido_remarcacao.py:645-658] · [agendamentos/services/vagas_e_horarios.py:492-504] | agenda | **→ G149 (h)** |
| A113 | **Ordens de trava novas que podem dar deadlock:** (1) o deslize trava `Van` e agendamentos e grava a `MensagemEnviada`, e a FK adiada pede `KEY SHARE` na `Reserva` só no commit (Agendamento → Reserva, contra o §10.7); (2) a remarcação trava a parada com `select_related("regiao")` sem `of=("self",)` e leva junto a linha da cidade. Os dois viram a mensagem do §10.6 | [agendamentos/services/deslize_da_fila.py:200-224, 258-272] · [agendamentos/services/remarcacao.py:347] | agenda · notificações | **→ G149 (i)** |
| A114 | **O prazo e o texto das devoluções leem o parâmetro de hoje** (`DEVOLUCAO_PIX_HORAS`, `CANCELAMENTO_SEM_CUSTO_HORAS`), enquanto o fechamento congela o seu. *"Em até 24 horas"* está fixo nas telas de cancelar e do pedido | [agendamentos/services/devolucao_pix.py:194, 201, 383, 421, 470] · [agendamentos/views_cancelar.py:189, 194] · [agendamentos/views_pedido.py:83] | financeiro · código | **→ G149 (j)**. O texto da contestação vai com o A102 (T-095) |
| A115 | **A confiabilidade não conta a recusa por atraso que vira remarcação:** conta só o `CANCELADO` com origem `FORNECEDOR` | [agendamentos/services/confiabilidade.py:135-141] | financeiro | **→ G149 (k)** |
| A116 | **O `DESLIZE_FILA` e a `CHAMADA_FILA` não são por horário combinado:** a faixa não tem o número da remarcação, como a `ATRASO_1H30` passou a ter (A98). O tutor que remarca para outro dia não recebe *"a fila atrasou"* nem o *"sua vez"* no dia novo, em silêncio | [agendamentos/services/deslize_da_fila.py:245-256] · [notificacoes/services.py:495-502] | notificações · agenda | **→ G150 (a)** |
| A117 | **O motor não olha a conta excluída:** o `FALTA_PAGAMENTO`, o `CONCLUIDO` deslizado e o `NAO_COMPARECEU` do dia seguinte são gravados para o usuário anonimizado | [notificacoes/services.py:350-438] | notificações | **→ G150 (b)**, condição para o G2 |
| A118 | **A N13 é gravada na hora da mudança do dono e nunca é reavaliada.** Ela sai às 7h para a reserva cancelada à noite (pelo tutor ou pelo *"Fechar o dia"*). Também vai para a reserva `AGUARDANDO_PAGAMENTO`, com *"estorno integral"* a quem não pagou | [agendamentos/services/pedido_remarcacao.py:355-396] | notificações | **→ G150 (c)**, estende o G129 (d) |
| A119 | **O `FALTA_PAGAMENTO` também vira `PASSOU_DO_MOMENTO`** com o worker parado, e é o aviso que *"não respeita janela"* | [notificacoes/services.py:126-129, 250-257] | notificações | **→ G150 (d)**, com o G140 |
| A120 | **A rede de quem sai da agenda está copiada em seis lugares, cada cópia com uma cobertura diferente:** `fechar_esvaziadas`, `fechar_buracos_do_periodo` e `tirar_das_viagens`. O `concluir_atendimento` não fecha a parada *"só para quem já está"*, que fica à venda até o horizonte. O `fechar_buracos_do_periodo` varre a plataforma inteira a cada *"Concluir"* | [agendamentos/services/cancelamento.py:371] · [agendamentos/services/fila_do_dia.py:253] · [agendamentos/services/horizonte.py:316-326] | código | **→ G151 (a)** |
| A121 | **O horizonte marca sucesso com falhas:** a tarefa retorna normalmente com `resultado.falhas`, e a van fica sem vagas sem a `Failure` no worker | [agendamentos/services/horizonte.py:55-344] | código | **→ G151 (b)** |
| A122 | **URL editada à mão dá 500 no painel:** `?dia=9999-12-31` na agenda e `?mes=9999-12` no resultado e nos custos (`OverflowError`/`ValueError`). O docstring de `_dia` diz o contrário | [fornecedores/views.py:61-67, 120-121] · [financeiro/services/meses.py:33-39] | código | **→ G151 (c)** |
| A123 | **O seed não acompanhou o recorte.** A chave Pix vai como CNPJ com pontuação, que o painel lê como *"Aleatória"*. Os Pet Móveis aprovados não têm `Profissional`, e a equipe da van fica impossível de montar no demo | [nucleo/management/commands/seed_demo.py:417-420, 690-728] | código | ✅ **G151 (d)** — T-043 (19/12/2026) |
| A124 | ***"O CEP da loja cai numa região do piloto"* mora na view do cadastro**, e não no serviço. A troca de endereço recusa no serviço | [fornecedores/cadastro.py:457-485] · [fornecedores/mudancas.py:148-151] | código | **→ G151 (e)** |
| A125 | **O worker não remove o `Schedule` que saiu da lista:** a tarefa renomeada vira `Failure` todo minuto | [nucleo/worker.py:104-125] | código | **→ G151 (f)** |
| A126 | **Testes que faltam no que só aparece com as tarefas juntas:** (1) constraints novas do pedido e da busca sem teste de rejeição; (2) o fechar o dia sem teste de duas conexões contra o *"Recebi o Pix"*, a expiração e o cancelamento; (3) a borda do prazo de resposta da busca; (4) o falecimento contra as duas remarcações. O código lido está certo em todos | [agendamentos/models/pedido_remarcacao.py:76-98] · [agendamentos/models/taxi_dog.py:278-299] · [agendamentos/services/fechamento.py:343-364] | testes | **→ G151 (g)**. A guarda *"O motorista já está com o pet"* ✅ T-096 parte 1 (19/12/2026), com controle; os ramos do cartão, para a T-095 |

> **Conferido sem achado** (resumo dos revisores):
> - **Agenda.**
>   - As exclusion constraints e o `DEFERRABLE` estão intocados de 0016 a 0020.
>   - O trigger da 0025 (a mesma pessoa no banho e na viagem) cobre INSERT e UPDATE dos dois lados, e o `exclusion_violation` dele vira mensagem.
>   - A ordem Pet → Reserva → Parada → Van/Profissional → Viagem → Agendamento é a mesma na remarcação, no cancelar, no pedido, no fechamento e nos toques do motorista. As exceções são as do A113.
>   - O combinado nunca é sobrescrito: só a remarcação grava `inicio`, e o deslize grava só o previsto.
>   - A contiguidade e a *"uma ida só"* valem nas quatro portas de remarcação.
>   - O `STATUS_ATIVOS` segue como a fonte do que ocupa a agenda.
> - **Dinheiro.**
>   - A soma das devoluções não passa do Pix (trigger da 0027 e releitura sob a trava).
>   - O taxi dog sai em uma linha só, e o Pix herdado devolve pela reserva raiz.
>   - Os valores são congelados em toda porta.
>   - Arredondamento sem centavo órfão.
>   - Resultado e Relatório sem contagem dupla.
>   - A origem do cancelamento está certa em toda porta construída.
> - **Segurança.**
>   - Toda rota nova usa uuid e escopo: `unidade_do_dono`, `.para(membro)` e `cliente=perfil`.
>   - O `OPERADOR` recebe 403 onde só o dono age e não vê valor.
>   - O motorista vê endereço e telefone só das paradas vivas no escopo, e quem atende e dirige não vê nada a mais.
>   - Todo `check_password` está sob limite.
>   - Nenhum `pk` em URL ou HTML das telas novas.
> - **Notificações.**
>   - Nenhuma colisão do `UNIQUE` derruba operação de agenda: o motor usa `ignore_conflicts`, e as três portas diretas capturam.
>   - A régua M2–M4 e o `REMARCADO` contam a mesma remarcação.
>   - Nenhum tipo novo escapa da janela sem estar no §10 como *"não respeita"*.
> - **Testes.**
>   - Isolamento A×B com meta-teste para todo modelo com dono.
>   - Corridas de duas conexões com controle na montagem, no motorista, na van escolhida, na função não exclusiva, no remanejo, na remarcação, na fila e no falecimento.

## 16. Achados do fechamento da busca completa

> **T-050, 23/12/2026.** O recorte é **`etapa/E4-fechada` (`d3b8ab7`)..`94f2258`**, a `main`
> do dia (`claude/orquestracao-e-modelos.md` §10.6, *"da última tag até a `main`"*): 21 PRs, 79
> commits e 269 arquivos. Da busca completa entram a **T-039** (#180) e o campo da coordenada na
> aprovação, da **T-072** (#179). A **T-038** (#156) estava no recorte da E4 e foi revisada no
> §15. O resto é da E7 e o que sobrou da E4: T-040, T-043, T-073 a T-077, T-079, T-090, T-093 a
> T-096 e as correções da T-049 (#181, #192). O recorte da E7 (T-051) começa na tag
> desta etapa.
>
> **Fechada em 24/12/2026:** a tag **`etapa/busca-completa-fechada`** está em `1226c92`, o merge
> do #202. A **T-097** (#201) entrou na `main` depois do commit revisado (`94f2258`) e antes da
> tag: ela só passou pelos revisores da própria tarefa, e a **T-051** a inclui à mão no recorte.
>
> **Item 1 (`docs/arch/telas.md` §17.4)** *(23/12/2026)*. Em `94f2258`, a busca tem rota
> (`/busca/`), template (`templates/busca/`), teste de tela (`tests/test_tela_busca.py`,
> `test_tela_busca_ordem.py` e `test_tela_busca_tipo.py`) e mock validado nos três tamanhos
> (`busca.html` e `busca-tablet-desktop.html`): distância, *"Ordenar por"*, nota com 10 ou mais
> avaliações e o filtro de tipo. Nada é *"Ainda não disponível"*, e as pendências do designer que
> tocam a busca (18, 23, 25, 35 e 36 do `docs/telas.md`) estão fechadas. A coordenada do Pet Shop
> é digitada na aprovação (`templates/equipe/confirmar.html`, T-072). **Passa.**

> **Revisão local dos 7 revisores e `/code-review`** *(23 e 24/12/2026)*. Dois achados dos
> revisores e os 8 do `/code-review` foram **corrigidos na própria T-050**, cada um com teste que
> falhava antes (o do diálogo, na tela). O resto tem dono e gatilho no `docs/architecture.md`
> §7 (**G155**, **G156** e **G157**) e **não segura a tag** (decisão da Thábata, 23/12/2026).

**Corrigidos na T-050**

| Achado | Onde | Origem |
|---|---|---|
| **O falecimento prometia devolver o taxi dog** com outro pet da reserva já atendido; o cartão do dono não devolvia (P6, `multiplos-pets.md` §3.5.1) | [agendamentos/services/pet_que_faleceu.py] | financeiro |
| **O *"Problema nosso"* não encerrava a busca aberta**: a página do tutor seguia oferecendo *"Pode voltar"* para uma reserva cancelada | [agendamentos/services/busca_nao_realizada.py] · [agendamentos/views_busca.py] | agenda |
| A página da reserva prometia taxi dog depois do *"Remarcar sem taxi dog"* | [templates/agendamentos/reserva_criada.html] | code-review 1 |
| O *"Problema nosso"* mandava devolver um Pix nunca recebido, na mensagem e no diálogo | [agendamentos/views_taxi_dog.py] · [templates/taxi_dog/_cartao_busca.html] | code-review 2 |
| A recusa ao criar a viagem ficava escondida no fim da página | [templates/taxi_dog/montagem.html] | code-review 3 |
| A viagem das 8h10 tirava a grade do passo de 30 min | [agendamentos/services/agenda_do_dia.py] | code-review 4 |
| *"Nenhum cliente nesse horário"* com vaga livre: a ponta da viagem fora do expediente zerava a conta | [agendamentos/services/vagas_e_horarios.py] | code-review 5 |
| *"No taxi dog"* contava quem remarcou sem taxi dog | [agendamentos/services/agenda_do_dia.py] | code-review 6 |
| O pet que voltou para a loja não entrava em outra volta (**era o G152 (e)**) | [agendamentos/services/taxi_dog.py] · [agendamentos/services/montagem_taxi_dog.py] | code-review 7 |
| O texto legal fora do registro derrubava o site inteiro (**era o G148 (b)**) | [contas/checks.py] · [contas/documentos_legais.py] | code-review 8 |

**Encaminhados** — nenhum bloqueante

| # | Achado | Onde | Revisor | Encaminhamento |
|---|---|---|---|---|
| A127 | **Ordem de trava invertida no *"Remarcar sem taxi dog"***: viagem → profissional, contra o §10.7 | [agendamentos/services/busca_nao_realizada.py] · [agendamentos/services/fechamento.py] | agenda | **→ G155 (a)** |
| A128 | **Os toques do motorista passam depois do *"Remarcar sem taxi dog"***, que eles esperavam na trava | [agendamentos/services/motorista_taxi_dog.py] | agenda | **→ G155 (b)** |
| A129 | **A página oferece um *"Remarcar sem taxi dog"* que o toque recusa**, com texto escrito para o pet shop | [agendamentos/views_busca.py] | agenda | **→ G155 (c)** |
| A130 | **O taxi dog encerrado aparece como se fosse devolvido** no cartão *"Devolver pelo Pix"*; o valor está certo | [agendamentos/services/devolucao_pix.py] | financeiro | **→ G155 (d)** |
| A131 | **Cancelamento de teste anterior à T-073 aparece como devolução vencida** no cartão, que não tem corte de data | [agendamentos/services/devolucao_pix.py] | código | **→ G155 (e)** |
| A132 | **O *"Devolvi o Pix"* recalcula o cartão inteiro** a cada toque | [agendamentos/services/devolucao_pix.py] | código | **→ G155 (f)** |
| A133 | **A M1 pede o Pix a quem já pagou**, com o worker atrasado | [notificacoes/services.py] | notificações | **→ G156 (a)** |
| A134 | **O tipo `PESO` não tem produtor**, e o `notificacoes.md` §10 promete a mensagem | [notificacoes/models.py] | notificações | **→ G156 (b)** |
| A135 | **A segunda busca falha da mesma reserva não avisa o tutor** | [notificacoes/services.py] | notificações | **→ G156 (c)** |
| A136 | **O `PASSOU_DO_MOMENTO` cala também o `PROBLEMA_NOSSO`, o `FECHOU_O_DIA` e o `BUSCA_NAO_FEITA`** | [notificacoes/services.py] | notificações | **→ G156 (d)** |
| A137 | **Mensagem gravada dentro da transação do negócio** | [agendamentos/services/pedido_remarcacao.py] · [agendamentos/services/deslize_da_fila.py] | notificações | **→ G156 (e)** |
| A138 | ***"Já está a caminho de casa"* sai às 7h do dia seguinte** | [notificacoes/services.py] | notificações | **→ G156 (f)** |
| A139 | **A sessão de 14 dias vale para a equipe da plataforma** | [config/settings.py] · [agendamentos/views_backoffice.py] | segurança | ✅ **feito em 24/12/2026** — G158 |
| A140 | **O dono preso a uma unidade cancela a troca de CNPJ da empresa inteira** | [fornecedores/views_dados.py] · [fornecedores/views_chave_pix.py] | segurança | ✅ **feito em 24/12/2026** — G157 (b) |
| A141 | **O log *"Ficha do cliente aberta"* grava uma linha por minuto** | [agendamentos/views_backoffice.py] | segurança | **→ G157 (c)** |
| A142 | **`pendencias()` escreve no banco em GET** | [contas/documentos_legais.py] | código | **→ G157 (d)** |
| A143 | **Latitude e longitude trocadas passam sem alerta**, e a `Regiao` não confere nem a faixa | [fornecedores/services.py] · [regioes/models.py] | testes, código | **→ G157 (e)** |
| A144 | **O `seed_demo` não registra o aceite dos termos** | [nucleo/management/commands/seed_demo.py] | código | **→ G157 (f)** |
| A145 | **A migration 0007 de `regioes` recusa o deploy** depois de curadoria que renomeou bairro | [regioes/migrations/0007_centroide_dos_bairros.py] | código | **→ G157 (g)** |
| A146 | **O aceite engole qualquer `IntegrityError`** | [contas/documentos_legais.py] | testes | **→ G157 (h)** |
| A147 | **Testes que faltam:** a reserva nova do *"Fechar o dia"* com o taxi dog encerrado, a borda dos 15 min, a borda da correção da equipe da van | [tests/test_busca_nao_realizada.py] · [tests/test_equipe_da_van.py] | testes | **→ G157 (i)** |

## 17. Achados do fechamento da E7

> **T-051, 28/12/2026.** O recorte é **`94f2258`..`d81aeb1`**, do commit revisado na T-050 até a
> `main` do dia: 5 PRs (#200 a #204) e 71 arquivos. Ele começa em `94f2258`, e não na tag
> `etapa/busca-completa-fechada` (`1226c92`), para levar a **T-097** (#201) e as correções da
> própria T-050 (#202), que entraram depois da revisão dela. O resto da E7 já foi revisado nos
> §15 e §16.
>
> **Item 1 (`docs/arch/telas.md` §17.4).** A tela nova do #203, *"Confirme sua senha"*
> (`templates/contas/confirmar_senha_da_equipe.html`), foi conferida em celular, tablet e
> desktop, nos estados normal, senha incorreta e limite de tentativas: sem corte lateral e com
> os botões de 48 px. Não tem mock, e os textos são provisórios. **Passa.**
>
> **Item 2, revisão local** *(28/12/2026)*: `revisor-de-seguranca`, `revisor-de-testes` e
> `revisor-de-codigo` nos #201 e #203; `revisor-de-agenda`, `revisor-financeiro` e
> `revisor-de-codigo` no #202. O `revisor-financeiro` leu também o `devolucao_pix.py` do #201.
> **Nenhum bloqueante.** Os achados abaixo vão para o **G159** (`docs/architecture.md` §7).
>
> **Item 3, `/code-review` da Thábata** *(28/12/2026)*, no mesmo recorte: dois achados, os dois
> confirmados no código e **corrigidos na T-051**, com teste que falhava antes.
>
> **Fechada em 28/12/2026 (item 4):** a tag **`etapa/E7-fechada`** está em `981184b`, o merge do
> #205, que leva as correções desta revisão.

**Corrigidos na T-051**

| Achado | Onde | Origem |
|---|---|---|
| **O diálogo do *"Problema nosso"* prometia o valor integral de uma reserva não paga** que já tinha expirado ou sido cancelada. Sem nenhum pet da reserva na agenda, o botão agora some (o toque já era recusado) | [agendamentos/services/busca_nao_realizada.py] · [templates/taxi_dog/_cartao_busca.html] | code-review 1 |
| **O pet na segunda entrega aparecia nas duas voltas da montagem**, contava duas vezes no teto, e tirá-lo da antiga era recusado. Agora aparece só na volta que vale, e a volta antiga vazia não oferece *"Desfazer viagem"* | [agendamentos/services/montagem_taxi_dog.py] · [templates/taxi_dog/montagem.html] | code-review 2 |
| **O *"Problema nosso"* dizia *"nada a devolver"* com o Pix talvez já feito** (A151): agora diz *"Se ele já caiu na sua conta, devolva o valor ao tutor."* (decisão da Thábata, 28/12/2026) | [agendamentos/views_taxi_dog.py] · [templates/taxi_dog/_cartao_busca.html] | financeiro |

**Achados dos revisores**

| # | Achado | Onde | Revisor | Encaminhamento |
|---|---|---|---|---|
| A148 | **O dono preso a uma unidade ainda grava CNPJ, razão social e chave Pix pelo cadastro**, enquanto a empresa não tem nenhuma unidade aprovada (§16.1). Reproduzido com a chave Pix: em `RASCUNHO` ela é gravada; com a unidade `APROVADO`, é recusada. Só acontece se a equipe criar esse login no Admin antes da primeira aprovação, e a chave ainda passa pela análise | [fornecedores/cadastro.py:387, 601] · [fornecedores/views_cadastro.py] | segurança | **→ G159 (a)** |
| A149 | **A sessão da equipe aberta antes do deploy do #203 não ganha o fim fixo de 14 dias**: ele só nasce no login, e confirmar a senha não o grava. Reproduzido. Com uso, essa sessão não vence. A senha recente continua sendo pedida | [contas/senha_recente.py:70-78] · [contas/views_conta.py:308-329] | segurança · código | **→ G159 (b)** |
| A150 | **O dono preso a uma unidade ainda vê *"Corrigir e reenviar"*** no CNPJ recusado, e o toque dá 403, como o *"Editar"* de Empresa | [templates/painel/dados/inicio.html:13, 32] | código | **→ G159 (c)** |
| A151 | **O *"Problema nosso"* diz *"nada a devolver"* quando o Pix pode ter sido feito e ainda não confirmado.** O tutor que pagou R$ 230,00 e foi cancelado antes do *"Recebi o Pix"* não entra no cartão *"Devolver pelo Pix"*. O §3 do `cancelamentos.md` manda devolver nesse caso; o §5.3 diz *"sem nada a devolver"* no fechar o dia | [agendamentos/views_taxi_dog.py] · [templates/taxi_dog/_cartao_busca.html] | financeiro | ✅ **Texto corrigido na T-051.** O resto → **G159 (d)** |
| A152 | **Testes que faltam:** (1) o Pix a devolver de um dia fechado de outro tutor não impede a exclusão; (2) uma varredura das rotas `equipe/` que aceitam POST, exigindo a senha recente; (3) a mensagem da busca já encerrada; (4) a nota *"fica com o pet shop"* da reserva criada; (5) os system checks dos textos legais sem a tabela e com o template sumido. O código lido está certo em todos | [tests/test_exclusao_com_pix_a_devolver.py] · [tests/test_senha_recente.py] · [tests/test_busca_nao_realizada.py] · [tests/test_documentos_legais.py] | testes · código | **→ G159 (e)** |
| A153 | **A agenda do dia conta o pet da segunda entrega nas duas voltas**, na coluna de quem atende e dirige; a montagem, desde a T-051, só na volta que vale | [agendamentos/services/agenda_do_dia.py:459-467] | agenda | **→ G159 (f)** |
| A154 | **O cartão da busca oferece *"Problema nosso"* com outro pet da reserva já com o motorista**, noutra ida (P3). O toque é recusado, sem gravar nada | [agendamentos/services/busca_nao_realizada.py] | agenda | **→ G159 (g)** |

> **Conferido sem achado:** a ordem das travas nas correções de taxi dog do #202; o valor do
> falecimento igual ao do cartão do dono; a lista de Pix a devolver do tutor com as mesmas linhas,
> valores e prazos do cartão; as seis ações do back-office com a senha recente; o `next` só para
> dentro do site; o isolamento entre tutores nas consultas da exclusão.
