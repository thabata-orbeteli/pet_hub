# Fila — tarefas feitas e descartadas

> Saíram da `docs/fila.md`, uma linha cada: id · título · PR, ou `descartado: motivo`.
> Quem escreve é o `python3 scripts/fila.py --arquivar T-0xx '#N'`; nenhuma sessão precisa
> ler este arquivo. Ids nunca são reaproveitados: `python3 scripts/fila.py --proximo-id`
> lê as duas listas.

- T-001 · pre-commit pula o pytest se o commit só tem `docs/` · #8
- T-046 · pre-commit rápido: marcar os testes lentos e o hook rodar só os outros · #10
- T-044 · hook de abertura de sessão (lembrete de etapa) · #11
- T-054 · allowlist do Claude Code: migration e seed pedem confirmação; `git checkout` restrito · #16
- T-002 · marca: `BRAND`, context processor, `@theme`, fonte, logo e os 12 "Pet Hub" · #12
- T-003 · toque 48 px (tutor) / 56 px (balcão) + 91 cores cruas → tokens · #17
- T-004 · seed de desenvolvimento do teste do MVP · #13
- T-005 · ambiente de demonstração · #19
- T-059 · branch remota marca a tarefa em andamento · #21
- T-061 · fila sem supervisão: merge sem toque nas `auto`, `rodar-fila.sh`, "decida e registre" e issues · #29, #31, #32, #34
- T-068 · referências ao `architecture.md` que o recorte deixou apontando errado · #62
- T-006 · serviço único "horários reserváveis do fixo" · #14
- T-055 · testes de borda da grade, da janela e do ViaCEP · #23
- T-058 · fixo: a grade oferece os pets em sequência (G67) [D6] · #25
- T-060 · Pet Shop: a grade procura a melhor distribuição de pets e profissionais (G66, G67 b) · #63
- T-007 · fixo na tela de horário · #64
- T-008 · cartão do Pet Shop com bairro e endereço + filtro de tipo · #65
- T-052 · URLs públicas com `uuid` em vez da PK sequencial do `Fornecedor` · #67
- T-053 · validar os parâmetros numéricos da busca · #68
- T-056 · visitante anônimo chega à busca · #70
- T-009 · curar `Regiao` `BAIRRO` das três cidades · #71
- T-010 · regra única "a região é ela ou um bairro filho" · #73
- T-045 · fechar a E3.5 · descartado: branch fechada em 16/11; fluxo virou branch por tarefa
- T-012 · busca: oferece taxi dog / cobre o bairro + filtro "Oferece taxi dog" · #93
- T-011 · taxi dog na `Reserva` e no carrinho · #94
- T-057 · busca sem resultado conta demanda, não requisição · #96
- T-015 · tela de cadastro do pet · #97
- T-082 · Pet Móvel por bairro na busca e na reserva · #100
- T-016 · meus agendamentos: lista + detalhe, leitura · #104
- T-062 · endereços do tutor: vários salvos, com apelido · #106
- T-037 · serviço bloqueado ou indisponível, com o motivo + `Pet.sexo` nos textos · #105
- T-083 · bairro em uso nunca é desativado (G79) · #107
- T-065 · Painel da equipe (monitoramento) · #109
- T-084 · visitante com CEP: a busca sabe o bairro · #108
- T-069 · status do fornecedor, campos da empresa e histórico administrativo · #117
- T-080 · e-mail em produção (Resend) · #118
- T-085 · tirar a coluna `Fornecedor.ativo` do banco (contract) · #119
- T-013 · C5 checkout: cria a reserva, Pix direto ao pet shop · #120, #122
- T-014 · conta do tutor · #121
- T-020 · validação de `Van`/`Veiculo`/`AtendimentoRegiao` no `clean()` do form do Admin · #126
- T-018 · gerador do horizonte + alerta de horizonte curto + G39(a) · #124
- T-019 · catálogo em lote sem multiplicadores + "O que atendo" · #125
- T-017 · C6 agenda do dia · #123
- T-086 · Minha conta e navegação do tutor · #129
- T-064 · Admin legível · #128
- T-087 · G103 (c): o taxi dog que deixa de valer avisa · #130
- T-021 · worker local + sinal de vida no `/health/` (por variável) + gerador agendado · #131
- T-025 · fila do dia · #136
- T-022 · motor de notificações por varredura, envio só em log · #134
- T-047 · fechar a E3.5 · #127, #138
- T-029 · viagens e paradas do taxi dog + tentativa de contato · #137
- T-023 · Vagas (Pet Móvel) e Horários (Pet Shop) · #135
- T-067 · expirar o Pix em 20 min · #133
- T-026 · deslize da fila do móvel + motivo do atraso + deslocamento no móvel · #139
- T-027 · remarcação que reconfere a contiguidade da reserva · #142
- T-030 · montagem das viagens (dono) + preferência de volta P5 · #143
- T-024 · pedido de remarcação + origem `MUDANCA_AGENDA_FORNECEDOR` · #144
- T-088 · mensagens por evento + a M1 com o Pix vencido + a varredura que não cai inteira · #145
- T-028 · van escolhida na vaga · #146
- T-031 · tela do motorista · #147
- T-032 · busca não realizada (G63) + taxi dog no cancelamento do último pet (G62) · #148
- T-063 · pet que faleceu · #150
- T-089 · consulta de 1h30 de atraso + aviso de 1h ao painel (C8) · #149
