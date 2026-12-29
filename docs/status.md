# Status

> Onde o projeto está hoje e o que falta fora do repositório. **O histórico das revisões fica no Git** (este arquivo,
> antes de 29/12/2026). O que falta no código está no `docs/architecture.md` §7; o que foi feito, no `docs/fila-feitas.md`.

## Situação em 29/12/2026

- **Todas as etapas do MVP estão fechadas**: E0 a E4, E6, busca completa e E7 (a E5 é step 2). Tags:
  `etapa/E3.5-fechada`, `etapa/E6-fechada`, `etapa/E4-fechada`, `etapa/busca-completa-fechada`, `etapa/E7-fechada`.
- **A fila está vazia.** As próximas tarefas saem das pendências do `architecture.md` §7 com gatilho *antes do teste com
  o Studio* e *antes do piloto*, depois que a Thábata ordena.
- **Próximo passo:** o teste com o Studio Pet Móvel, no ambiente de demonstração (`docs/arch/hospedagem.md` §13.4).
- **O worker roda só no computador da Thábata**, sempre grátis (G83). **O e-mail do teste sai sem domínio** (G82). As
  mensagens de WhatsApp são **simuladas** (G2).

## 7. Marca no frontend

A marca é **feminina**: *"da Auzza"*, *"pela Auzza"* — trocar só o `{{ BRAND.name }}` não resolve a concordância.
`tests/test_marca.py` vigia o nome fixo e `tests/test_frontend.py`, a cor crua e a área de toque.

**Em aberto, a conferir:** o corpo de 16 px do tutor (`text-sm` → `text-base`) e a escala do balcão
(`marca-identidade.md` §3.3).

## 11. Antes do oficial (sem código)

> **O lançamento oficial só vem depois desta lista.** Nenhum item é tarefa da fila: são decisão, contrato, conta ou
> configuração fora do repositório. Os que têm código estão no `architecture.md` §7, com o gatilho *antes do oficial*.

| # | Item | G | Onde |
|---|---|---|---|
| 1 | **Validar com advogado** — os oito pontos do G60 | G60 | `architecture.md` §7, `docs/arch/telas.md` §17.11.21 |
| 2 | **Termo de adesão do fornecedor** | G65 | `architecture.md` §7 |
| 3 | **CNPJ próprio** | G22 | `custos.md` §5.2.1 |
| 4 | **Contador** — base do Simples: comissão ou total | G13 | `custos.md` §5.1 |
| 5 | **Decisão de comissão** — o MVP não cobra | G64 | `architecture.md` §6, §7 |
| 6 | **Busca e depósito do nome no INPI** | G16 | `custos.md` §5.4 |
| 7 | **Conta na Meta, verificação do negócio e templates** | G2 · G15 | `notificacoes.md` §10 · `custos.md` §3 |
| 8 | **Backup pago** (banco com PITR) — o MVP não tem dado real | G1 | `docs/arch/hospedagem.md` §13.6 |
| 9 | **Monitor de uptime** batendo no `/health/` | — | `docs/arch/hospedagem.md` §13.5 |
| 10 | **`WEB_CONCURRENCY` no painel do Render** | G52 | `architecture.md` §7 |
| 11 | **Merge automático revisto** — o `ask` e o que deveria virar branch protection | G50 | `orquestracao` §10.5 |
| 12 | **Frases de marca do "Criar conta"** — provisórias, melhorar com o branding | G70 | `marca-identidade.md` §6.9 · `architecture.md` §7 |
| 13 | **Domínio de e-mail próprio da marca** — o teste roda sem domínio (09/12); com a marca fechada, verificar o domínio no Resend e trocar o remetente | G82 | `architecture.md` §7 |

### 11.1 Pendências da Thábata — antes do piloto

> Também não são tarefas da fila; o gatilho é **antes do piloto** (o teste com o Studio).

| # | Item | Onde |
|---|---|---|
| 1 | **Observar no autocadastro do teste** — o dono do Studio se cadastra sem conversa prévia; observar as categorias de custo que ele usa e o que cai em `OUTRO` (semente: Pessoal · Combustível · Veículo · Aluguel · Produtos · Taxas e impostos · Outro) e, no catálogo que ele lança, o que faz o preço mudar e o nome *trimming/stripping* × *deslanche* | G25 · G5 · `catalogo-servicos.md` K7 · `docs/arch/modelagem-dados.md` §3.9.4 |
| 2 | **Definir o WhatsApp e o e-mail de contato da equipe** — ficam em configuração, nunca no código; usados em pausado, bloqueado, página 500 e e-mail de exclusão. Vão nas variáveis de ambiente `EQUIPE_WHATSAPP` (com DDI) e `EQUIPE_EMAIL` do Render, web e demo | `docs/arch/telas.md` §17.11.19 H |
| 3 | **Conferir o `DJANGO_ALLOWED_HOSTS` do Render** — o link de recuperação de senha usa o `Host` | A52 |

## 12–17. Achados das revisões de fechamento (A1 a A154)

> O código e os testes citam estes números. Aqui fica só **onde cada um terminou**; o texto original está no Git. Os que
> viraram pendência seguem no `architecture.md` §7.

### Em aberto sem G

- **A30** — o tempo de resposta do *"Esqueci a senha"* revela se o e-mail tem conta (o SMTP só roda dentro do request quando
  tem). **A decidir:** mandar fora do request ou aceitar o risco; o limite por IP já reduz
  (`docs/arch/seguranca-lgpd.md` §16.6).
- **A52** — `DJANGO_ALLOWED_HOSTS` do Render (§11.1).
- **`BuscaSemResultado.regiao` é NOT NULL:** a busca por CEP fora da área não grava nada, porque não há região a apontar.
  Ninguém decidiu mudar.

### Achado → pendência do `architecture.md` §7

| Achados | Pendência |
|---|---|
| **§13** A26 · A39–A41 · A42–A49 · A51 | G110 (d) · G112 (a)–(c) · G111 (a)–(h) · G113 |
| **§14** A56, A61, A67 | G120 |
| **§14** A58 · A62–A66 · A68 · A69, A70 | G121 (f) · (a)–(e) · (g) · (h) |
| **§14** A59 · A71–A75 · A84–A88 | G122 (a) · (f), (g), (b), (c), (d) · (h), (i), (e), (j), (k) |
| **§14** A89 · A90, A91 | G119 (e) · G124 |
| **§15** A105–A115 · A116–A119 · A120–A126 | G149 (a)–(k) · G150 (a)–(d) · G151 (a)–(g) |
| **§16** A127–A132 · A133–A138 · A139–A147 | G155 (a)–(f) · G156 (a)–(f) · G157 (a)–(i) |
| **§17** A148–A154 | G159 (a)–(g) |

### Resolvidos que o código cita

| Achado | O que ficou valendo |
|---|---|
| **§12** A1 | o `Fornecedor` sai por `uuid` na URL e na sessão, nunca pela PK (T-052) |
| A2, A3 | id de URL só com dígito ASCII e até 19 dígitos (`_ids_numericos`, T-053) |
| A4, A12 | artigo do pet pelo filtro `artigo`; `criar_pet` valida o sexo no serviço (T-015, T-037) |
| A5 | o anônimo que abre `/` vai para `/busca/` (T-056) |
| A6, A8 | GET que grava na busca e no carrinho (T-057; o que sobra da métrica é o G52) |
| A7 | o preview usa a data da parada, não a de hoje (T-013) |
| A9 | cobertura só por `busca.cobre_a_cidade` (T-010) |
| A10, A11 | `migrate` e `seed_demo` pedem confirmação (T-054); a trava do seed olha o banco conectado (`SEED_DEMO_BANCO`), não o `DEBUG` (T-005) |
| A13, A31 | a exclusão anonimiza a observação do atendimento, e o celular vazio não colide (T-042) |
| A14 | `clearsessions` pelo worker e duração da sessão decidida (T-014, T-021) |
| A15, A16, A17, A19 | testes de borda e telas provisórias (T-055, T-007, T-013, T-017) |
| A18, A29, A50 | limite por IP também no `/admin/login/`; `next` externo recusado; carrinho guardado só de `APROVADO` (T-041) |
| A20, A21, A22, A54 | no Sentry, nunca o path do ViaCEP, o `DETAIL` do Postgres (nem em `params` e breadcrumb) nem o IP do visitante (T-040); o `IntegrityError` de unicidade nunca sobe (T-014) |
| **§13** A23 · A24, A53 | Minha conta (T-086) · o taxi dog que deixa de valer avisa (T-087) |
| A25, A27, A37, A38 | prazo congelado em `Reserva.pix_expira_em`; a tela mostra *"Reserva expirada"* pelo relógio (T-067) |
| A28 | o valor não chega ao template do `OPERADOR` (T-030) |
| A32, A82 | terceiros e dado gravado pelo pet shop no inventário e na política (T-042, T-078) |
| A33 · A34, A55 · A35 | aprovar exige chave Pix (T-072) · `cnpj_novo` conferido e primeira chave por análise (T-071) · fornecedor e políticas nascem juntos (T-070) |
| A36 | uma conta só para o valor do Pix da reserva (T-033, T-035) |
| **§14** A57, A60 | mensagens por evento; a M1 depois do prazo do Pix sai `SUPRIMIDA` (T-088) |
| A76 | o remanejo trava com `of=("self",)`; deadlock do Pix traduzido (T-026) |
| A77, A78, A79, A80 | taxi dog com manager de escopo e teste A×B; `incluir_parada` confere status, data e janela; *"Não ofereço"* avisa das reservas vendidas (T-030) |
| A81 | *"Não compareceu"* com taxi dog só com a `BuscaNaoRealizada` marcada (T-032) |
| A83 | 403 do `OPERADOR` testado também em `POST` (T-075) |
| **§15** A92 | cancelar sem nada a cancelar volta ao detalhe, não dá 500 (T-049) |
| A93 | o pet que faleceu sai da viagem; a parada com história é prova e fica (T-049) |
| A94, A95 | pet sob cuidado do pet shop impede excluir a conta; a senha dali conta no limite (T-049) |
| A96 | *"Ver outros horários"* do pedido usa todo horário livre (`horarios_livres`, T-049) |
| A97, A98 | a recusa por atraso vale antes do início se houve consulta; a consulta vale só para o horário consultado (T-049) |
| A99, A100 | *"Remarcar sem taxi dog"* e *"Problema nosso"* (T-096) |
| A101 | o pedido de remarcação só cancela quem o cancelamento do tutor cancelaria (T-095) |
| A102 | a contestação lê a conta do cartão (`devolucao_pix.valores_da_declaracao`, T-095) |
| A103 | Pix a devolver impede excluir a conta (T-097) |
| A104 | pet já agendado é `RemarcacaoInvalida` nas três remarcações, com a mensagem na tela (T-095) |
