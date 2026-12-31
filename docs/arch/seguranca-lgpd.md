> Recortado de `docs/architecture.md`. A numeração da seção é a
> original e **não muda**.
> Negócio e produto: `docs/produto.md`. Núcleo técnico: `docs/architecture.md`.

## 16. Ponto 8 — Segurança, isolamento e LGPD ✅
 
### 16.1 Isolamento em dois níveis, numa camada só
 
```
toda consulta a dado de fornecedor passa por um manager com escopo:
   empresa_id       sempre
   fornecedor_id    quando Membro.fornecedor_id não é nulo
```
 
**Nunca `objects.all()` numa tela de fornecedor.** O escopo é da camada de acesso a dados,
não da view — se ficar na view, a próxima view esquece.

**O que é da empresa inteira — razão social, CNPJ e chave Pix — só muda pela mão do dono da empresa
inteira** *(24/12/2026)*: o dono preso a uma unidade vê, mas não pede nem cancela a troca (403).
No cadastro, antes da primeira aprovação, ele também não muda CNPJ, razão social nem chave Pix, nem cadastra a
primeira chave (31/12/2026).
 
> ⚠️ **Com n=1 no piloto isso não é testável na prática — por isso o teste é escrito antes
> de existir o segundo fornecedor.** Para cada modelo com dono, um caso automatizado
> provando que a empresa A não lê a empresa B. Construir depois é reescrever consulta por
> consulta.
 
### 16.2 O que o `OPERADOR` não vê
 
**Extrato, comissão, custos e o valor da reserva.** Ele vê o serviço, o pet e o horário.
 
Como o pagamento é **sempre antecipado** (`docs/arch/modelagem-dados.md` §3.6.5), ele não precisa do valor para operar — e
essa é a razão de o recorte ser limpo em vez de negociado.

> ✅ **O celular do tutor é visível ao dono e ao `OPERADOR`**, na agenda
> do dia, com o botão *"Ligar"*. Sem chat in-app (`docs/arch/roadmap.md` §8.3) e com motorista e banhista entrando como
> `OPERADOR`, é por ele que o balcão fala com o tutor (`notificacoes.md` §9.1). **O resto do
> recorte não muda:** o `OPERADOR` segue sem ver extrato, comissão, custos e valor. T-017.
>
> ✅ ***A agenda do `OPERADOR` navega em qualquer dia, passado incluído, com os mesmos dados de
> hoje*** *(10/12/2026, T-017)*. Celular e endereço são operacionais — é olhando o histórico que
> o balcão vê quando o pet tomou o último banho. Restringir isso por operador é do dono, no
> step 2 (`docs/arch/roadmap.md` §8.26).

> ✅ ***O `OPERADOR` vê só agenda, fila e taxi dog*** (`docs/arch/telas.md`
> §17.11.19 G; **T-075**). O resto do painel é só do dono — inclusive *"Fechar o dia"*, cujo
> atalho na agenda **não existe** para o operador. Na equipe da plataforma, **"ver custos da
> plataforma" é permissão própria, só da dona** (`docs/arch/modelagem-dados.md` §3.9.7).
 
### 16.3 O que nunca se guarda
 
| | Guardar? |
|---|---|
| **Número do cartão** (PAN, CVV) | ❌ **Nunca.** É PCI — ter no banco é **incidente**, não bug |
| **Token do gateway** | ✅ **Sim**, com opt-in (`docs/arch/financeiro.md` §14.7). Não vale nada fora da nossa conta |
| **Coordenada real do cliente** | ❌ **Não.** O sistema usa o **centroide da região** (`docs/arch/modelagem-dados.md` §3.8.5) |
| **CEP digitado na busca sem conta** | ❌ **Não** — nem sessão, nem log, nem URL. A sessão guarda só os ids da **cidade** e do **bairro** que ele resolveu (`agendamentos/regiao_da_busca.py`, T-084); o bairro sai ao trocar de cidade |
 
**O endereço completo é guardado** — é obrigatório para o móvel e para o taxi dog (`docs/arch/modelagem-dados.md` §3.6.10)
— e **é o dado mais sensível do sistema**. Ele nasce na primeira reserva, não na centésima.
 
> ⚠️ **O Sentry não pode virar depósito desse dado.** `send_default_pii=False` é o que
> impede stack trace de carregar e-mail, IP e corpo de request para fora — `docs/arch/hospedagem.md` §13.10.
 
### 16.4 Exclusão de conta: **anonimiza, não apaga**
 
A LGPD dá direito à eliminação; a obrigação fiscal manda guardar registro de transação. Os
dois se resolvem assim:
 
- `Agendamento` e `MovimentoFinanceiro` **permanecem** — são registro financeiro;
- `PerfilCliente` é **anonimizado**;
- a `Reserva` **permanece**, mas o snapshot do endereço vai a NULL — `endereco_cep`,
  `endereco_logradouro`, `endereco_numero`, `endereco_complemento`, `endereco_bairro_texto`
  e `endereco_regiao`, **os seis juntos**, porque o CHECK `reserva_endereco_inteiro_ou_nenhum`
  não aceita meio endereço. A cidade do atendimento continua em
  `Agendamento.parada_movel.regiao` (`docs/arch/modelagem-dados.md` §3.6.2, E3.x3);
  o snapshot ganha a **marca "bairro escolhido pelo tutor"**
  (`Reserva.endereco_bairro_escolhido_pelo_tutor`, `docs/arch/modelagem-dados.md` §3.8.1, §3.8.4) —
  não é dado pessoal sozinha, mas descreve o endereço e é zerada **junto** com os seis: volta a
  `False` (é `NOT NULL`, fora do CHECK; T-062). A T-042, que executa a anonimização, a inclui;
- **a política de privacidade precisa dizer isso em português claro**, não em juridiquês.

> ✅ ***O que a anonimização faz*** *(14/12/2026, T-042 — `agendamentos/services/exclusao_de_conta.py`)*:
>
> | Dado | O que acontece |
> |---|---|
> | Nome e e-mail (`Usuario`) | vazios; o nome de usuário vira `conta-excluida-{uuid}`, a senha fica inutilizável e a conta inativa — toda sessão aberta cai |
> | Celular (`PerfilCliente.telefone`) | vazio — a unicidade do celular passou a ser parcial, `~Q(telefone="")` (A31) |
> | Endereços salvos (`Endereco`) | apagados |
> | Endereço da reserva (os seis campos + a marca) | NULL, os seis juntos; a marca volta a `False` |
> | `Agendamento.observacao_atendimento` | vazio (A13) |
> | Pet sem atendimento | apagado |
> | Pet com atendimento (`Agendamento.pet` é `PROTECT`) | fica com o pet shop, **sem** problema de saúde e observações permanentes |
> | Comentário da avaliação (`Avaliacao.comentario`) | vazio — a nota fica |
> | Texto da contestação do não comparecimento | troca por *"Texto apagado: o tutor excluiu a conta."* — o CHECK `contestacao_com_texto` não aceita vazio; o estado e a decisão da equipe ficam |
> | `Agendamento.registro_tecnico` e `peso_aferido_kg`, nome do pet com atendimento, `TentativaContato` | **ficam** — anotados pelo pet shop, sem dado do tutor |
> | `Reserva`, `Agendamento`, `AgendamentoEvento`, `MensagemEnviada` | **ficam** — registro da transação |
> | `BuscaNaoRealizada` (`provas`), `FechamentoAgenda` (`motivo_texto`), `ReservaFechada`, `PedidoRemarcacao` (`mudanca`) e o `dados.motivo_texto` do cancelamento pelo fornecedor | **ficam** — sem dado do tutor: horários, ids e o motivo. O motivo é texto livre do pet shop, e o sistema não confere se ele citou o tutor |
> | `ConsultaViaCep` do tutor | **fica** — append-only, sem o CEP, apontando para o perfil anonimizado; sai com a limpeza por idade (G108) |
>
> ✅ ***Decidido (14/12/2026, Thábata — as 3 Dúvidas do PR #170 da T-042):***
>
> 1. **O que o tutor escreveu ao pet shop sai** — o comentário da avaliação e o texto da
>    contestação (linhas da tabela acima): podem ter nome, endereço ou celular. O que o pet
>    shop anotou (registro técnico, peso aferido) e o nome do pet com atendimento ficam.
>    Descartados: manter tudo; apagar também o nome do pet.
> 2. **A conta que também é de pet shop ou da equipe da plataforma é recusada** com *"Este
>    login também entra no painel de um pet shop. Para excluir a conta, fale com a equipe da
>    Auzza."* (texto sem mock), e a equipe resolve à mão — o login é o mesmo, e anonimizá-lo
>    tiraria o acesso ao painel. Descartado no MVP: excluir só o lado tutor e manter o login.
> 3. **O pet shop vê *"Conta excluída"***, nunca o `conta-excluida-…`, e o *"Ligar"* some
>    onde não há celular (cartão da agenda, cancelar por falta de pagamento, devolver o Pix).
>    A regra mora em `Usuario.nome_de_exibicao()` e `primeiro_nome_de_exibicao()`. O
>    *"Ligar"* do cartão da busca do taxi dog **fica**: ele registra a tentativa, que é prova
>    da busca não realizada (G63).

#### 16.4.1 O fluxo da exclusão (pendência 17) → **T-042**

1. **Botão no fim de Minha conta.** A confirmação diz:
   - os dados pessoais serão apagados (nome, celular, e-mail, endereços, pets, observações);
   - o histórico dos atendimentos fica com os pet shops, sem o nome;
   - não dá para desfazer.

   **Pede a senha para confirmar.** Depois, **a pessoa sai da conta na hora**.
2. **E-mail "Sua conta foi excluída", enviado antes de apagar o e-mail** (se a conta tiver um),
   com a linha *"Se não foi você que pediu, fale com a equipe: {contato}"* (`docs/arch/telas.md`
   §17.11.19 H). **Sem prometer recuperação.** Texto em `notificacoes.md` §10.1.
3. **Reserva aguardando Pix conta como reserva futura ativa e impede a exclusão.** A recusa
   lista: confirmada → *"Cancelar ou remarcar"*; aguardando Pix → *"Cancelar (sem custo)"*.

   ✅ **O atendimento de hoje também impede, até a meia-noite** *(14/12/2026, Thábata —
   `/code-review` da E4, A94, e a revisão de segurança do mesmo dia)*. A anonimização zera o
   endereço de toda reserva, e o celular e o endereço ainda servem para devolver o pet. O
   sistema não sabe quando o pet volta para casa — sem *"Chegou"*, o tutor pode entregá-lo
   minutos depois; concluído no balcão, pode não ter buscado ainda —, então impede **todo
   atendimento do dia** cujo horário combinado já começou ou passou (ou com *"Chegou"* antes
   dele), salvo o cancelado, o expirado e o não comparecimento. E o pet **buscado pelo taxi
   dog** (*"Com o pet"* na ida) e **ainda não entregue** (*"Entregue"* na volta) impede
   qualquer que seja o status: cancelado depois da busca, ele ainda está com o pet shop. O
   corte é o dia de parede: o pet esquecido depois da meia-noite é do G142 e não prende a
   conta para sempre. O custo aceito: quem já está com o pet em casa espera a meia-noite. Na
   recusa, a reserva aparece com *"Ver o agendamento"*, e a tela diz *"Você tem um
   atendimento hoje. Dá para excluir a conta a partir de amanhã."* (texto provisório, G147
   (b)).

   ✅ **Pix a devolver também impede** *(19/12/2026, Thábata — A103, G139 (c))*. Enquanto houver linha pendente no cartão *"Devolver pelo Pix"* do pet shop
   para uma reserva do tutor, a conta não é excluída. As fontes da linha são o fechar o dia,
   o cancelamento, o não comparecimento e a contestação aceita. Sem o nome e o celular, o
   dono fica sem contato para devolver. **O Pix ainda sem decisão impede pelo mesmo motivo**
   *(23/12/2026, Thábata)*: a contestação aberta, até a equipe responder, sem prazo que libere
   sozinho; e o dia fechado, com o Pix pago, enquanto o tutor pode escolher outro horário ou
   pedir a devolução. Decidido, ou vencido o prazo de remarcar, vale a regra da devolução.
   Os textos da tela são provisórios (G147 (b)).
   A recusa lista a devolução pendente. A exclusão fica
   liberada depois do *"Devolvi o Pix"* ou do fim do prazo da devolução. A construção é da
   **T-097**.
4. *(Step 2, com o bloqueio de tutor.)* **O tutor bloqueado pode excluir a conta**, pela mesma regra (`docs/arch/telas.md` §17.11.19
   item 19).
5. **Retenção:** guarda o histórico anonimizado (permitido, LGPD art. 16, IV). **O que precisa
   continuar identificável, e por quanto tempo, depende do advogado (G60).** Exemplos a validar:
   os registros de acesso exigidos pelo Marco Civil, e o registro de um bloqueio por fraude.
   **Backups:** os dados apagados permanecem até o backup expirar, ninguém consulta o backup, e
   uma restauração reaplica as exclusões. **Isso vai para a política** (§16.5).

### 16.5 O trio obrigatório — e ele é da E7
 
Mesmo dispensada de DPO por porte (Res. CD/ANPD 2/2022, art. 11 — `custos.md` §5.5), a
plataforma **precisa** de:
 
1. **Política de privacidade** — **provisória antes do piloto, gerada do inventário
   deste §16; validada pelo advogado antes do oficial** (G60, `docs/arch/telas.md` §17.11.21,
   T-078, T-079)
2. **Canal do titular** — `privacidade@`
3. **Registro de operações** em formato simplificado
**Base legal:** execução de contrato (art. 7º, V) para tudo que é operação. **Consentimento
só para marketing** — e marketing não existe no MVP.
 
> ⚠️ **Não se corta por ser piloto fechado.** Os tutores são pessoas reais, com endereço
> residencial guardado desde a primeira reserva.
 
> ⚠️ **A política precisa dizer que o dado é processado FORA DO BRASIL.** App, banco e
> Sentry estão nos EUA (`docs/arch/hospedagem.md` §13.1). A LGPD permite a transferência internacional (arts. 33–36),
> mas ela tem que estar declarada — em português claro, como manda §16.4.

> ⚠️ **O CEP do tutor vai ao ViaCEP**. Ao gravar um endereço, o servidor
> consulta o ViaCEP com o CEP para saber o bairro (`docs/arch/modelagem-dados.md` §3.8.1). Vai só
> o CEP, sem nome nem identificação, e só quando ele cai numa cidade atendida. Antes disso, só o
> CEP digitado na busca sem cadastro ia ao ViaCEP. **A política precisa listar o ViaCEP entre os
> terceiros** (T-078, G60).

> ⚠️ **O e-mail e o primeiro nome do tutor vão ao Resend (EUA)** *(13/12/2026, T-078 — A32 do
> fechamento da E3.5)*. Desde a T-080, o e-mail da conta (a recuperação de senha, com o link) sai
> pelo Resend. **Os terceiros, hoje:** Render (app), Neon/AWS (banco e cópias), Sentry (erros,
> sem PII — `docs/arch/hospedagem.md` §13.10), **Resend** (e-mail), Cloudflare R2 (cópia do banco,
> quando o worker subir — §13.6) — todos nos EUA — e ViaCEP (só o CEP, Brasil). **O WhatsApp
> (Meta) entra só com o envio real, no step 2**, e pede versão nova da política.

> ⚠️ **O pet shop também grava dado do tutor e do pet** *(13/12/2026, T-078 — A82 do fechamento
> da E6)*. O inventário não é só o que o tutor digita: *"O que foi feito"*
> (`Agendamento.registro_tecnico`, texto livre), o **peso medido**
> (`Agendamento.peso_aferido_kg`, com autor no evento da conclusão; T-025), os horários reais do
> atendimento, a **ligação ao tutor no taxi dog** (`TentativaContato`, com `registrada_por`;
> T-029) e o não comparecimento. Tudo com autor e horário, e tudo na política.
>
> **Os textos provisórios dos três documentos estão em `docs/legal/`** (T-078), com o mapa dos
> marcadores e dos parâmetros no `docs/legal/README.md`.
 
### 16.6 O básico que não se inventa
 
- **Hashing padrão do Django** — nunca implementação própria.
- **Rate limit no login.** O login aceita **celular ou e-mail** + senha, e o
  limite vale para os dois; a tela diz *"Muitas tentativas. Tente de novo em {minutos} min."*
  — e a recusa nunca diz qual dos dois errou (*"Celular, e-mail ou senha incorretos."*). Conta
  do tutor em `docs/arch/telas.md` §17.11.8. **Código de acesso pelo WhatsApp é step 2.**
- **Expiração de sessão.**
- **Link de recuperação de senha: 1 hora, uso único**. `PASSWORD_RESET_TIMEOUT
  = 3600` em `config/settings.py`, no lugar dos 3 dias do padrão do Django. Link usado depois
  de 1 hora mostra *"link expirado"*; link já usado não troca a senha de novo. Conta do tutor
  em `docs/arch/telas.md` §17.11.8; implementação na **T-014**. **Nenhuma tela revela se o e-mail tem conta**
  (*"Se houver uma conta com…"*) — `conta-tutor.html` 10–15, K7–K11 (`docs/telas.md`,
  pendência 8).
- **Link de senha gerado pela equipe** *(T-072)*: o back-office gera o **mesmo** link do e-mail
  (1 hora, uso único), para tutor ou dono — nunca para `OPERADOR`, equipe da plataforma ou conta
  inativa/excluída; a busca mostra os contatos mascarados e a equipe nunca vê nem define a senha.
  Gerar pede a **senha recente** da equipe (item abaixo).
  **O rastro (quem gerou, para quem) vai só ao log**, em `WARNING` com o ator e o uuid, **sem o
  token** — o projeto não tem `LOGGING`, e `INFO` não chega a lugar nenhum. *(14/12/2026,
  Thábata: log durante o piloto, sem migration; a trilha permanente na `AcaoAdministrativa` é o
  G146 do `docs/architecture.md`.)*
- **Senha recente da equipe da plataforma** *(Thábata, 24/12/2026)*: a sessão dura 14 dias, e um
  computador logado não pode bastar. **O Admin inteiro e as ações do back-office** (aprovar,
  recusar, pausar, reativar, decidir mudança, gerar link de senha) pedem a senha de novo depois de
  **15 minutos sem usar nenhum deles** (`SENHA_DA_EQUIPE_VALE_MINUTOS`). Entrar já confirma, e
  cada uso renova; ler o Painel da equipe não pede nem renova. O formulário enviado depois do
  prazo não age: a pessoa confirma e volta à mesma página, em branco. Os
  custos da plataforma ficam de fora. `contas/senha_recente.py`.
- **Login da equipe do pet shop** *(`docs/arch/telas.md` §17.11.19 item 27)*: *"Entrar"*
  aceita **e-mail, celular ou usuário da equipe** (`{empresa}.{posto}`). O operador não recupera a
  senha sozinho (*"Peça ao responsável pelo pet shop"*), e **a recuperação responde só pelo
  formato do que foi digitado — nunca revela se o usuário existe**. Desativar ou trocar a senha
  encerra as sessões abertas daquele login. → **T-076**.
- **A equipe da plataforma não recupera a senha pelo link** *(10/12/2026, PR #121)*: conta com
  `is_staff` ou `is_superuser` não recebe o e-mail do *"Esqueci a senha"* — a senha dela abre o
  Admin, que vê todas as empresas. Troca por dentro (`manage.py changepassword`). A tela é a
  mesma de qualquer e-mail. O link leva o `Usuario.uuid`, nunca a PK (regra da T-081).
- **Limite de tentativas também no *"Criar conta"* e no *"Esqueci a senha"*** *(10/12/2026,
  PR #121)* — *"Este celular já tem conta"* revela quem é tutor, e o *"Mandar de novo"* sem
  limite enche a caixa de alguém. → **T-041**.
- **Como o limite funciona** *(14/12/2026, T-041 — `contas/limites.py`)*: contador próprio no
  Postgres (`contas.ContadorDeTentativas`, decisão da Thábata de 13/12), um `INSERT … ON
  CONFLICT … DO UPDATE` por chave, **janela fixa**, e **todo POST conta** (certo ou errado).
  Passou de qualquer chave da rota: **429** com *"Muitas tentativas. Tente de novo em {minutos}
  min."*, e a senha nem é conferida. Os números são parâmetros (`nucleo/parametros.py`,
  `LIMITE_*`, ponto de partida):

  | Rota | Chaves | Limite / janela |
  |---|---|---|
  | *"Entrar"* e `/admin/login/` (somam juntos) | IP · celular, e-mail ou usuário digitado | 20 · 10 / 15 min |
  | *"Criar conta"* e a conta do pet shop (`/para-pet-shops/cadastro/conta/`, somam juntos) | IP | 10 / 1 h |
  | *"Esqueci a senha"* e *"Mandar de novo"* | IP · e-mail digitado | 10 · 3 / 1 h |
  | Minha conta (celular, e-mail e senha) e a senha recente da equipe, somados | o login | 10 / 1 h |
  | Busca por CEP (os botões das cidades não contam) | IP | 30 / 15 min |

  - **O IP é o `CF-Connecting-IP`** (o Cloudflare do Render sobrescreve o que o cliente
    manda); sem ele, o `REMOTE_ADDR`. O `X-Forwarded-For` não serve: o primeiro item é o que o
    cliente escreveu. IPv6 conta pelo /64.
  - **Nada em claro no banco** (§16.3): a chave é um HMAC com a `SECRET_KEY`; as linhas saem
    na limpeza diária do worker. Apagar a linha no Admin destrava na hora.
  - **Conhecido:** o limite por identificador deixa alguém travar o login de outra pessoa
    por 15 min digitando o celular dela 10 vezes — o preço de proteger a senha contra
    tentativa espalhada por vários IPs. Vale também para a equipe da plataforma: com o e-mail
    do superusuário travado, a saída é entrar pelo **nome de usuário** (outra chave) ou
    `manage.py shell`. Cada conta tem duas chaves (celular e e-mail, ou e-mail e usuário),
    então o teto real por conta é o dobro do limite.
  - **Retenção:** o HMAC é pseudônimo, não anônimo — com o banco E a `SECRET_KEY`, celular e
    IPv4 cabem em força bruta. A limpeza diária tira o que passou de 1 dia, mas sem worker no
    Render (G83) ela não roda em produção: até lá, a tabela guarda essas chaves. Entra no
    inventário do §16.5 quando a política for revisada (T-078/T-079).
  - **Em aberto — o tempo de resposta do *"Esqueci a senha"*** *(A30, Dúvida da T-041)*: o
    e-mail sai dentro do request só quando o e-mail tem conta, e a resposta imediata diz que
    não tem. As opções são mandar fora do request (worker, que no piloto roda no computador
    da Thábata — G83) ou aceitar o risco, agora limitado a 10 pedidos por IP por hora.
    Recomendação, **não decidida**: aceitar o risco no piloto.
- **Prazo total da consulta ao ViaCEP** *(14/12/2026, T-041, G52)*: 5 s de relógio para o
  pedido inteiro (DNS incluído), além dos 3 s por operação de socket
  (`regioes/viacep.py`, `PRAZO_TOTAL_SEGUNDOS`). Estourou: segue como ViaCEP fora do ar.
- **Trocar e-mail, celular ou senha em Minha conta pede a senha atual** *(10/12/2026, decisão
  da Thábata — T-086; `docs/arch/telas.md` §17.11.8)*. A regra mora no serviço
  (`contas.conta_tutor.trocar_*`), para valer em qualquer porta:
  - **a senha atual vem antes da unicidade** — sessão roubada sem a senha não descobre quem
    tem conta pelo *"Este e-mail já tem conta."*;
  - **trocar a senha mantém a sessão de quem trocou e derruba as outras** (o hash da senha está
    na sessão do Django);
  - **trocar o e-mail invalida o link de recuperação já pedido** (o token do Django leva o
    e-mail);
  - o valor novo vale na hora; **confirmar o e-mail novo por link e avisar o e-mail antigo da
    troca: antes do oficial — G114**;
  - **o limite de tentativas da senha atual** entra com os outros da **T-041**.
- **HTTPS obrigatório**, `SECURE_*` ligados — implementado em `docs/arch/hospedagem.md` §13.10.
- **Segredo só em variável de ambiente** (`docs/arch/hospedagem.md` §13.7).

### 16.7 Dado pessoal inserido por terceiro

**No MVP todo dado do tutor é digitado pelo próprio tutor**, e a base é execução de contrato
(§16.5). A **migração da carteira** (`docs/arch/roadmap.md` §8.22, step 3) quebra isso: o pet shop digita nome,
celular e pets de alguém que **ainda não contratou nada com a plataforma** — e execução de
contrato não cobre quem não é parte do contrato.

Por isso o pré-requisito do `docs/arch/roadmap.md` §8.22: **cadastro pendente, usado só para o convite, apagado sem
ativação no prazo, e aceite dos termos na ativação.** Base legal e controlador do dado
pendente vão para o jurídico **junto com a política de privacidade (G60)**, antes de construir.
