# Documentos legais — texto provisório (T-078)

Os três documentos que a **T-079** publica como páginas, com versão por documento e aceite
registrado (`docs/arch/telas.md` §17.11.21 · `docs/arch/modelagem-dados.md` §3.1.1):

| Arquivo | Tipo do `DocumentoLegal` | Quem aceita |
|---|---|---|
| `termos-de-uso.md` | `TERMOS_USO` | o tutor |
| `termos-pet-shops.md` | `TERMOS_PET_SHOP` | a empresa, por um dono |
| `politica-de-privacidade.md` | `POLITICA_PRIVACIDADE` | a pessoa |

**Texto provisório, não revisão jurídica.** Foi escrito a partir do que o sistema de fato guarda
(inventário do `docs/arch/seguranca-lgpd.md` §16) e das regras de `docs/produto.md` e
`docs/cancelamentos.md`. A validação por advogado é o G60 (e o G65, termo de adesão), **antes do
oficial**.

## Marcadores que a T-079 resolve

| Marcador | De onde vem |
|---|---|
| `{{ BRAND.name }}`, `{{ BRAND.de }}` | `settings.BRAND` (`docs/marca-identidade.md` §2) — **nunca o nome escrito à mão** |
| `{{ CONTATO_EQUIPE }}` | o contato do *"Fale com a equipe"* do rodapé (§17.11.21 item 8) |
| `{{ CONTATO_PRIVACIDADE }}` | o canal do titular, `privacidade@…` (§16.5 item 2) |
| `{{ LEGAL.razao_social }}`, `{{ LEGAL.cnpj }}` | **a definir pela Thábata** — quem é o controlador no teste (`custos.md` §5.2.1, G22) |

**Nenhum documento vai ao ar com marcador sem valor**: página com `{{ … }}` aparecendo é falha
barulhenta de propósito (`architecture.md` §4.23).

## Números escritos no texto — e o parâmetro que eles espelham

O texto aceito é fixo: um parâmetro lido em tempo real mudaria o que a pessoa aceitou sem versão
nova. Por isso os números estão **escritos**, e **mudar qualquer um destes parâmetros
(`nucleo/parametros.py`) exige versão nova do documento**:

| No texto | Parâmetro | Documentos |
|---|---|---|
| 20 minutos para o Pix | `PIX_PRAZO_MINUTOS` | tutor, pet shop |
| 4 horas | `CANCELAMENTO_SEM_CUSTO_HORAS` | tutor, pet shop |
| 25% (75% devolvidos) | `RETENCAO_CANCELAMENTO_TARDIO_PERCENTUAL` | tutor, pet shop |
| 50% | `RETENCAO_NAO_COMPARECEU_PERCENTUAL` | tutor, pet shop |
| 2 remarcações tardias | `REMARCACOES_TARDIAS_POR_RESERVA` | tutor |
| 30 dias de horizonte da remarcação | `REMARCACAO_HORIZONTE_DIAS` | tutor |
| até um mês à frente | `ANTECEDENCIA_MAXIMA_DIAS` | tutor |
| 15 min de tolerância de chegada | `TOLERANCIA_NAO_COMPARECIMENTO_MINUTOS` | tutor, pet shop |
| 15 min de espera do motorista | `TOLERANCIA_ESPERA_MINUTOS` | tutor, pet shop |
| 24 horas para contestar | `CONTESTACAO_HORAS` | tutor, pet shop |
| 1h30 de atraso · aviso meia hora antes | `ATRASO_CONSULTA_MINUTOS` · `ATRASO_AVISO_PAINEL_MINUTOS` | tutor, pet shop |
| 10 avaliações | `AVALIACAO_AMOSTRA_MINIMA` | tutor, pet shop |
| devolução em até 24 horas | *(sem parâmetro — regra do G65)* | tutor, pet shop |

## O que muda o texto da política

Novo fornecedor de tecnologia, novo dado guardado ou dado indo para outro lugar pede **versão
nova da política** e atualização do §16 do `docs/arch/seguranca-lgpd.md`. Já se sabe de dois:
**o envio real de WhatsApp** (Meta, step 2) e **a exclusão de conta pela tela** (T-042, antes do
oficial).
