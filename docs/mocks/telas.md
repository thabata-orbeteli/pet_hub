# Mocks de tela — fila para o código

Mocks de revisão em HTML + Tailwind v4, só com os tokens de `docs/marca-identidade.md` §3.1. Abrem sozinhos no navegador (o CSS vai embutido). **São referência visual e de comportamento, não código para copiar:** a implementação é Django templates + HTMX + Tailwind.

| Arquivo | Tela | Etapa | Situação |
|---|---|---|---|
| `busca.html` · `busca-tablet-desktop.html` | Busca do tutor | E3.5 | ✅ celular validado · 🟡 tablet/desktop para validar |
| `carrinho.html` · `carrinho-tablet-desktop.html` | Carrinho (checkout sem pagar) | E3.5 | ✅ celular · 🟡 tablet/desktop |
| `escolher-horario.html` · `escolher-horario-tablet-desktop.html` | Escolher horário | E3.5 | ✅ celular · 🟡 tablet/desktop |
| `cadastro-pet.html` · `cadastro-pet-tablet-desktop.html` | Cadastro do pet | E3.5 | ✅ celular · 🟡 tablet/desktop |
| `conta-tutor.html` · `conta-tutor-tablet-desktop.html` | Entrar · criar conta · minha conta | E3.5 | ✅ celular · 🟡 tablet/desktop |
| `agenda-do-dia.html` | Agenda do dia (balcão), só leitura | E3.5 | ✅ 3 tamanhos · todas as vans / uma van · Pet Shop com e sem taxi dog |
| `vagas-e-horarios.html` | Vagas (Pet Móvel) · Horários (Pet Shop) · pedido de remarcação · página do tutor | E4 | ✅ 3 tamanhos · van opcional fechada com o arquiteto |
| `fila-do-dia.html` | Fila do dia: Chegou · No banho · Pronto · concluir · não compareceu · remanejar · atraso | E4 | 🟡 para validar |
| `taxi-dog.html` | Montagem das viagens (dono) e viagem em curso (motorista) | E4 / piloto | 🟡 para validar |
| `catalogo.html` | Catálogo em lote · tabela completa · o que atendo | antes do piloto aberto (G24) | 🟡 para validar |
| `resultado-do-mes.html` | Resultado do mês (margem por van / resultado da loja) | onda 1 | 🟡 para validar |
| `tutor-agendamentos.html` | Meus agendamentos · detalhe · cancelar · remarcar · consulta por atraso · avaliação · contestar não comparecimento · P5 no carrinho de celular | E4/E5 (cancelar e remarcar mexem em dinheiro) | 🟡 para validar |
| `painel-fechar-relatorio-confiabilidade.html` | Fechar o dia com clientes · relatório básico · minha confiabilidade | E4 | 🟡 para validar |

**Fora dos mocks (ainda não dá para desenhar):** pagamento (Pix/cartão) e extrato — dependem do gateway (§9.3). Lançamento de custos — Admin no piloto, tela própria na onda 2.

## Perguntas abertas que vieram das telas
1. ✅ **Catálogo (14/11):** os multiplicadores de porte e pelagem valem para o **preço e a duração**.
2. **Taxi dog (14/11):** ✅ tolerância do motorista de 10 → **15 min**.
   - **Busca:** passou da tolerância → o motorista segue a rota; o pet shop é avisado para tentar falar com o tutor e pode **mandar o motorista de novo** (mesmo trajeto), **remarcar** ou **cancelar**. O tutor é notificado em cada passo.
   - **Entrega:** ninguém em casa → o motorista segue as próximas entregas e **volta depois** para tentar de novo; o pet shop recebe aviso para falar com o tutor; o tutor é notificado em cada passo.
   - ✅ Cancelamento da busca porque o tutor não desceu = **não comparecimento do tutor** (com retenção).
   - ✅ A van do Pet Móvel também passa a **15 min** de tolerância (`notificacoes.md` §8: os dois iguais).
   - Templates novos de WhatsApp para esses avisos → G2.
4. ✅ **P5 no carrinho (multiplos-pets §3.2.2):** com 2+ pets e taxi dog, o carrinho pergunta como voltar ("Esperar e trazer juntos" padrão · "Trazer cada um quando ficar pronto"); a montagem das viagens mostra a preferência. Está no `carrinho-tablet-desktop.html` e no `taxi-dog.html`; no celular está em `tutor-agendamentos.html` (quadro H1).
3. ✅ **Resultado do Pet Shop (14/11):** loja inteira no piloto; **por funcionário no step 2**; taxi dog sem corte próprio.

> Regra de trabalho (14/11): toda tela em celular, tablet e desktop, nas versões Pet Móvel e Pet Shop (com e sem taxi dog).

---

## Decisões de 14/11 — aplicadas nos docs

As Partes C a F (cadastro do pet e conta do tutor · Vagas e Horários com o pedido de remarcação · agenda do dia v2 · van opcional por horário) foram registradas em 14/11/2026: `architecture.md` §3.5.5.2, §3.5.5.10 e §17.11.6–§17.11.17 · `marca-identidade.md` §6.9–§6.11, §7.3–§7.4 · `cancelamentos.md` §5.5 · `notificacoes.md` N12, N13. Os detalhes só visuais ficam nos próprios mocks.
