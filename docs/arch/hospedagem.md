> Recortado de `docs/architecture.md`. A numeração da seção é a
> original e **não muda**.
> Negócio e produto: `docs/produto.md`. Núcleo técnico: `docs/architecture.md`.

## 13. Ponto 7 — Hospedagem, ambientes e observabilidade ✅
 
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
 
⚠️ **O worker importa os mesmos serviços que a view** (`architecture.md` §4.1).
 
> ⚠️ **Nesta etapa (E0) sobe só o WEB.** O Background Worker não
> tem plano gratuito, e ainda não haveria o que ele executasse: a tabela do `docs/arch/concorrencia-agenda.md` §10.4 (expirar
> pagamento, varrer notificação, reconciliar, repasse) só existe a partir da E5. O worker
> entra junto com a primeira tarefa agendada de verdade — G35.
>
> **Consequência no `/health/` desta etapa:** ele confere só o banco. Não escreve o
> heartbeat do worker agora — seria código morto, e §13.5 já avisa que 200 com worker
> morto é pior que nada; sem worker, não há o que checar.
>
> **Mesma lógica para o `pg_dump` semanal (§13.6):** é tarefa de worker, entra com ele.
> Sem conta no R2 ainda.

> ✅ **O worker roda só local até o teste, sem custo.** A T-021 sobe o
> `qcluster` na máquina local, **sem Background Worker no `render.yaml`**. Produção e
> demonstração seguem só com o web. **No teste, o worker é o da máquina da Thábata apontado ao
> banco da demonstração — sempre grátis no MVP, sem Render pago** (G83, decidido em 13/12/2026). O `/health/` fica condicionado
> por variável (§13.5).
 
### 13.3 ⚠️ Região — a armadilha e a escolha
 
**O Render não tem região no Brasil. O Neon tem São Paulo.**
 
| Arranjo | Consequência |
|---|---|
| ❌ Render Virginia + Neon `us-east-1` | plano gratuito do Neon não oferece `us-east-1` |
| Render Ohio + Neon `aws-us-east-2` | ✅ **escolhido** — banco a ~1 ms; ~120 ms Brasil→EUA |
| ❌ Render Virginia + Neon São Paulo | **cada query cruza o equador** |
| São Paulo + São Paulo | melhor latência, mais operação |
 
**O que precisa estar perto do banco é o app, não o usuário.**
 
> ✅ O plano gratuito do Neon
> não tem `us-east-1` (N. Virginia) — só `aws-us-east-2` (Ohio). A decisão é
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

> ✅ **Ambiente de demonstração no MVP; staging vai para o step 2.**
> O teste do MVP roda num **ambiente de demonstração**: **serviço Render separado + branch do
> Neon**, com **dados fictícios**. O seed só roda ali, liberado por **variável explícita**, e
> **nunca em produção**. Construção: **T-005** (e T-043). O staging com webhook é da E5, que
> é step 2.
>
> ✅ **Como funciona:**
> - **`PETHUB_AMBIENTE`** (`desenvolvimento` · `demonstracao` · `producao`) é configuração.
>   Se falta, vale `producao`, como o `DEBUG`. Valor inválido quebra o boot. Ele vira o
>   `environment` do Sentry, que é o que separa os eventos da demonstração dos de produção no
>   mesmo projeto.
> - **A trava do seed olha o banco, não o `DEBUG`** (A11). O seed recusa em três casos: em
>   `producao`; quando `SEED_DEMO_BANCO` não nomeia o `<host>/<banco>` conectado; e quando o
>   banco tem qualquer conta fora de `@pethub.test`. Por quê do último:
>   a variável sozinha não pega quem copia a string do branch errado para as duas variáveis.
>   Por isso **o banco da demonstração nasce vazio**: um banco `pethub_demo` novo dentro do
>   branch, e não os dados copiados de produção.
> - **O `admin` do seed tem senha própria**, fora da tabela entregue a quem testa (revisão de
>   segurança). O superusuário vê todas as empresas, tutores e endereços.
> - **`pethub-demo` no `render.yaml`**, plano **Free**, acompanhando a `main`. Sobe para
>   Starter quando o teste começar (G30). O seed
>   roda **da máquina local**, apontado para o branch `demonstracao` do Neon, e não no build:
>   a senha sai no terminal de quem roda, e um deploy não troca as senhas. Passo a passo em
>   `claude/testar-telas.md`.
> - **Rota `/demonstracao/erro/`**, só em `demonstracao` e só para superusuário (404 fora
>   disso, inclusive para anônimo). Serve para conferir o G51 num evento real. Não tem limite de
>   chamadas, o que é aceito porque só a equipe chega até ela. O rate limit geral é o G52 (T-041).
> - **Sem worker** no `pethub-demo`: a T-021 roda o
>   worker só local; o worker do teste é a máquina da Thábata apontada ao banco da
>   demonstração, sem Render pago (G83, 13/12/2026).
 
### 13.5 ⚠️ Observabilidade — o sinal de vida do worker é o item nº 1
 
```
o worker grava um timestamp a cada minuto
GET /health/  → mais de 5 min sem sinal: responde 503
um monitor de uptime bate no /health/ e avisa
```
 
| O quê | Quando |
|---|---|
| **Sentry** — free, 5.000/mês | **E0** |
| **`/health/`** — banco na E0, sinal de vida do worker na E5 (G35) | **E0** (banco) |
| **Monitor de uptime** | **antes do oficial** (`docs/status.md` §11) |
| **Alerta de `pg_dump` que falhou** | **antes do oficial, com o worker (T-021)** |
| **Alerta de horizonte de vagas curto** | **E4** — ✅ construído na T-018 (`logger.error` → Sentry); roda quando o worker roda (T-021) |
| **Alerta de reconciliação com divergência** | **step 2** *(sem gateway no MVP)* |
| **Taxa de falha de entrega de mensagem** | **E6** |
 
⚠️ **O `/health/` não pode consultar só o banco.** Um 200 com o worker morto é pior que
não ter health check. *(Vale a partir da E5 — antes disso não existe worker; G35.)*

> ✅ **O sinal de vida é condicionado por variável.** Com o worker só
> local até o teste (§13.2), **`PETHUB_WORKER_ATIVO`** (padrão desligado) diz se o
> ambiente tem worker. **Ligada**, o `/health/` responde 503 com sinal de vida de mais de 5 min.
> **Desligada**, continua conferindo só o banco — produção e demonstração, sem worker, seguem 200.
> A regra acima vale onde há worker. Construção: T-021.
> ✅ **Construído (T-021, 10/12/2026):** o sinal de vida é a última execução bem-sucedida da
> tarefa `nucleo.worker.gravar_sinal_de_vida` (a cada minuto) que o django-q2 grava; como subir
> e conferir: `claude/ambiente-desenvolvimento.md`, *Worker local*.
 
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
- **Deploy automático do `main`, só depois do CI verde**. **A porta do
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
> e amarrariam o app ao provedor, contra o `architecture.md` §4.4. Do Neon usa-se **só a connection string**,
> direta (sem `-pooler`: o pooler é pgbouncer em modo transação, e o psycopg 3 usa prepared
> statements — a combinação quebra de forma intermitente). O **branching** é o único
> recurso deles que interessa, e é E5, pelo painel.
 
### 13.9 `static/css/output.css` vai para o Git
 
**Motivo:** a imagem de produção do Render fica só Python, sem Node. Buildar o CSS no
deploy para gerar um arquivo que só muda quando um template muda não paga a complexidade
de ter Node na imagem.
 
**Como funciona:** Tailwind v4 via `@tailwindcss/cli`, sem `tailwind.config.js`. A
varredura de classes é **declarada, não automática** — `static/css/input.css` tem
`@source` explícito apontando para `templates/` e `nucleo/`. Deixar a v4 detectar sozinha
dependeria de onde o build é invocado; como `input.css` mora em `static/css/`, a raiz
errada geraria um `output.css` sem nenhuma utility, a página perderia o estilo, e nenhum
teste que só confira "o arquivo existe e é referenciado" pegaria isso — é o `architecture.md` §4.23 de novo,
falha silenciosa.
 
`npm run build` gera `static/css/output.css` (minificado) e copia `htmx.min.js` de
`node_modules/htmx.org/dist/` para `static/js/`. Os dois arquivos gerados **e**
`package-lock.json` vão para o Git; `node_modules/` não. O teste de fumaça em
`tests/test_frontend.py` verifica que `output.css` contém a regra de uma classe usada no
template — pega tanto `@source` mal configurado quanto CSS desatualizado esquecido antes
do commit.
 
### 13.10 `settings.py` fail-closed
 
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
- Com `DEBUG=False`: `SECURE_SSL_REDIRECT`, `SECURE_HSTS_SECONDS` (**1 ano**, com `includeSubDomains` e sem `preload` — G36, T-040),
  `SESSION_COOKIE_SECURE`, `CSRF_COOKIE_SECURE` e `SECURE_PROXY_SSL_HEADER` (o Render fica
  atrás de proxy).
- **E-mail (T-080):** fora do desenvolvimento, `EMAIL_HOST_PASSWORD` (a chave do Resend),
  `DEFAULT_FROM_EMAIL` e `EMAIL_PORT` ausentes **derrubam o boot** — e-mail que não sai sem
  ninguém saber é a falha silenciosa do `architecture.md` §4.23. Em desenvolvimento, sem a chave
  o e-mail sai no console; com ela, sai de verdade. SMTP do próprio Django em `smtp.resend.com`
  (sem biblioteca nova), porta **2587** no Render Free (25, 465 e 587 bloqueadas) e 587 local;
  `EMAIL_TIMEOUT` de 10 s. Envio que falha não derruba a tela: `nucleo/email.py` devolve `False`
  e manda ao Sentry só a classe do erro, sem o destinatário.
- `sentry_sdk.init` só roda com `SENTRY_DSN` presente, e com `send_default_pii=False` — é
  isso que impede uma ferramenta de erro de virar depósito de dado pessoal (`docs/arch/seguranca-lgpd.md` §16.3).
É o `docs/arch/seguranca-lgpd.md` §16.6 — *"o básico que não se inventa"*.
