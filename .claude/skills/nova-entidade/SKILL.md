---
name: nova-entidade
description: Checklist para criar um model novo no Pet Hub, citando a seção de `docs/architecture.md` que sustenta cada regra. Use antes de escrever ou revisar qualquer `models.py` de app de domínio.
---

# Nova entidade

Sete regras, cada uma com a seção que a sustenta. Nenhuma é opcional, e nenhuma
se aplica só "quando der tempo" — é o preço de nascer certo em vez de corrigir
depois via migration.

## Antes de escrever o model

1. **Herda `ModeloBase` ou `ModeloImutavel`, nunca `models.Model` direto.**
   `nucleo/models.py`. Use `ModeloImutavel` só quando o registro é
   append-only de verdade — nunca `UPDATE`, nunca `DELETE` (ex.:
   `MovimentoFinanceiro` `docs/arch/financeiro.md` §14.2, `AgendamentoEvento` `docs/arch/modelagem-dados.md` §3.7.5). Todo o resto usa
   `ModeloBase`.

2. **O identificador público é o `uuid`, não o `id`.** §4.2. O `id` inteiro
   continua sendo a PK — nunca exponha `id` em URL, comprovante ou API; é
   sempre `uuid`.

3. **Todo datetime passa por `nucleo.tempo.agora()`, e fica em UTC no
   banco.** §4.3. E uma faixa de horário (a janela de ~10 min mostrada ao
   cliente, por exemplo) é sempre **derivada** na hora — nunca um campo
   próprio guardando o intervalo calculado. §4.5.

4. **Onde o §4.7 manda congelar em snapshot, o campo é snapshot E a FK fica
   do lado.** Preço, duração, porte, condição `IDOSO`, endereço da reserva,
   horário combinado — todos têm o valor copiado no momento do uso, e a FK
   ao dado vivo continua existindo (relatório, "repetir o último
   atendimento"). Nunca só a FK (o passado mudaria com o presente) nem só o
   snapshot (perde-se o relatório por serviço).

5. **Onde o §4.9 pede três estados, são três — nunca dois.** Toda declaração
   de aptidão de fornecedor (modo de cobrança, política de condição,
   acréscimo, confirmação, rateio de custo) tem um terceiro estado
   explícito, não um boolean com `null=True` fingindo ser três.

6. **Onde o §4.19 chama de invariante catastrófica, é constraint no banco —
   nunca só validação em Python.** Sobreposição de agenda, teto de vagas,
   soma zero do `MovimentoFinanceiro`: se dá para contornar com um segundo
   processo, uma corrida de concorrência ou o Django Admin, a regra não está
   protegida. Padrão em `docs/arch/concorrencia-agenda.md` §10.2 (`EXCLUDE USING gist`); veja a skill
   `migration-segura` para o que muda quando a constraint precisa ser
   `DEFERRABLE`.

7. **Nenhum parâmetro de regra de negócio é hardcoded.** §4.12. Antecedência
   mínima, janela de silêncio, percentual de retenção, tolerância — tudo
   configurável, mesmo que o valor do MVP seja fixo por enquanto.

## Depois de escrever o model

- [ ] Registrado no Django Admin (`admin.py` do app).
- [ ] `python manage.py makemigrations` gerou exatamente a migration
      esperada — leia o arquivo gerado antes de aplicar (`architecture.md`
      §12.1: "nunca aceitar migration sem ler").
- [ ] Se a migration toca concorrência, invariante ou schema existente, roda
      a skill `migration-segura` antes de aplicar.
- [ ] Teste cobrindo a regra de negócio do model, não só "o campo existe".

## Se não souber em qual app o model mora

Não adivinhe pela intuição. `claude/ambiente-desenvolvimento.md`, seção "Os
nove apps de domínio", tem os critérios de posicionamento já fechados
(ex.: `agendamentos` concentra disponibilidade e ocupação; `Endereco` mora em
`contas`, não em `regioes`; `CustoFornecedor` mora em `fornecedores`, não em
`financeiro`). Se o caso não estiver coberto por esses critérios, é uma
decisão de arquitetura nova — pare e pergunte antes de criar o app ou colocar
o model num lugar arbitrário.
