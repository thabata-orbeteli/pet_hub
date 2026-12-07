---
description: Resolve pendências de layout de docs/telas.md nos mocks (docs/mocks/*.html) e abre o PR
disable-model-invocation: true
---

Argumentos: $ARGUMENTS (números das pendências, ex.: `33 35`)

## Antes: é para o designer ou para a skill?

- **A pendência já está escrita** em "Pendências para o designer", no `docs/telas.md` → é aqui.
- **É uma decisão nova, que ainda não virou pendência** → pare e diga: "Isso é para a skill
  `impacto-de-decisao`: rode ela primeiro, e ela escreve as pendências." Não desenhe uma decisão
  que não está no `telas.md`.

## Branch

`git switch main && git pull --ff-only`, depois `git switch -c mocks/pendencias-{números}`.
Se a árvore não estiver limpa, pare e avise.

## Ler só o necessário (tokens)

1. No `docs/telas.md`, só o texto de cada pendência pedida e as linhas da tabela do topo dos
   arquivos citados. **Não abra o arquivo inteiro de outras pendências.**
2. `docs/marca-identidade.md` §3.1 (tokens), §5.2.1 (artigo do pet) e §7.5 (desativado), **só se a
   pendência tocar nisso**.
3. **Nunca leia um mock inteiro.** Os mocks têm de 40 a 360 KB, e o `<style>` sozinho tem ~15 KB.
   Para achar os quadros, liste as legendas
   (`grep -o '<figcaption[^>]*>[^<]*' docs/mocks/X.html`) e extraia só a `<figure>` que importa
   (do `<figure` anterior à legenda até o `</figure>`), sem os `<svg>`, para ler a estrutura.
4. Reaproveite a marcação dos quadros existentes (cabeçalho, seletor de pagamento, lista com
   busca da pendência 34 etc.). Não invente outro padrão para algo que já existe.

## Regras de sempre

- Cor e fonte **só por token** (`static/css/input.css`, igual à marca §3.1). Nada de hex solto.
- **AAA**: texto ≥ 7:1. Nada esmaecido: sem `opacity`, sem `/NN` em texto ou borda de controle.
- Status com **ícone + palavra**, nunca só cor. Desativado no padrão do §7.5, com a linha do que falta.
- **Celular (375), tablet (768) e desktop (1280)**, e as variantes Pet Móvel e Pet Shop (com e sem
  taxi dog) que a pendência pedir. Onde o layout é igual, um quadro por tamanho, e a nota diz isso.
- Todo quadro novo tem **legenda** (`{código} · {tamanho} · {variante} · {estado}`) e **nota** embaixo,
  dizendo o que decide e citando a seção. Quadro novo leva código novo; quadro validado só muda se
  a pendência pedir.
- Microcopy: a do `telas.md`, palavra por palavra. Artigo do pet pelo sexo; sem sexo, sem artigo.

## Depois de editar

1. Recompile o CSS embutido de cada mock alterado:
   `python3 scripts/mock_css.py docs/mocks/{arquivo}.html` (precisa de `npm ci`).
2. Confira na tela os quadros novos (Playwright, se houver; senão, abra no navegador) em celular,
   tablet e desktop: nada cortado, nada sobreposto, botão com rótulo inteiro.
3. No `docs/telas.md`: a pendência sai da seção aberta e vira **uma linha** na lista de
   resolvidas — `{n}. ✅ **{título}** — {decisão} — {mock e quadros}`. **Sem data e sem detalhe do
   desenho:** o detalhe fica na nota do quadro e no PR. Atualize a linha do arquivo na tabela do
   topo. Só o que está decidido, sem riscado nem histórico.
4. Commit só dos arquivos tocados (`git add` por nome), push, PR para a `main` (merge commit).
5. Mande os `.html` alterados para a Thábata revisar e diga, em poucas linhas, o que decidiu no desenho
   e o que precisa do ok dela.

Modelo: Opus. Design precisa de julgamento (hierarquia, contraste, microcopy).
