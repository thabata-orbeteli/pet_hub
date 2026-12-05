---
description: Mede o uso de tokens do Claude Code neste repositório e propõe até 3 cortes
disable-model-invocation: true
---

O orçamento de tokens está em `claude/orquestracao-e-modelos.md` §6.5. Não abra subagentes.

1. Rode `python3 scripts/uso_tokens.py --auditoria`. Ele lê só os metadados dos logs (modelo,
   dia, contagem de tokens), nunca o conteúdo, e compara com a última medição salva em
   `.git/auditoria-tokens/`.
2. Mostre a saída inteira, como veio.
3. Proponha **até 3 cortes**, cada um com o ganho estimado em tokens por sessão ou por
   semana, a partir do que a saída mostra — por exemplo: o `CLAUDE.md` cresceu desde a última
   medição; o hook de abertura passou de 4 linhas; um agente sem `model:` ou em `opus` fora de
   segurança, financeiro e agenda; um modelo que o projeto não usa aparecendo na tabela.
   Sem corte que valha, diga isso — não invente.
4. Não aplique nenhum corte: são propostas. Mudança em `.claude/` está na lista de parada
   (§10.4).
5. Termine pedindo à Thábata para rodar `/usage` e `/plugin` → **Stats** no terminal e colar
   as duas saídas no chat do Project, junto com esta — o `/usage` enxerga também o app e as
   sessões na nuvem, que os logs locais não têm.
