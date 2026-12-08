"""A Action `abrir-pr` abre o PR que a sessão na nuvem não consegue abrir.

A nuvem não tem `gh api` — negado no `.claude/settings.json`, porque o mesmo comando move a
`main` por fora do portão — nem ferramenta do GitHub. A sessão pede o PR com uma linha no
commit (`PR-automatico: pronto` ou `PR-automatico: rascunho`), e a Action, que só abre PR e
dispara o CI, faz o resto (`claude/orquestracao-e-modelos.md` §10.7).

Os testes rodam o script do próprio workflow com um `gh` falso no PATH.
"""
import json
import os
import subprocess
import sys
import textwrap
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
WORKFLOW = RAIZ / ".github" / "workflows" / "abrir-pr.yml"
BRANCH = "tarefa/T-062-enderecos-do-tutor"

GH_FALSO = f"""#!{sys.executable}
import json, os, sys
args = sys.argv[1:]
registro = {{"args": args}}
if args[:2] == ["pr", "create"] and "--body-file" in args:
    with open(args[args.index("--body-file") + 1], encoding="utf-8") as f:
        registro["corpo"] = f.read()
with open(os.environ["GH_LOG"], "a", encoding="utf-8") as f:
    f.write(json.dumps(registro) + "\\n")
if args[:2] == ["pr", "list"]:
    print(os.environ.get("PR_EXISTENTE", ""))
elif args[:2] == ["pr", "create"]:
    print("https://github.com/thabata-orbeteli/pet_hub/pull/123")
"""

MENSAGEM_PRONTA = """T-062: endereços do tutor

## Plano
Cadastro de endereço pelo CEP.

PR-automatico: pronto
Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>
"""


def _workflow():
    return WORKFLOW.read_text(encoding="utf-8")


def _script():
    _, depois = _workflow().split("        run: |\n", 1)
    linhas = []
    for linha in depois.splitlines():
        if linha.strip() and not linha.startswith("          "):
            break
        linhas.append(linha)
    return textwrap.dedent("\n".join(linhas)) + "\n"


def _rodar(tmp_path, mensagem, pr_existente="", gh_texto=GH_FALSO):
    pasta_bin = tmp_path / "bin"
    pasta_bin.mkdir()
    gh = pasta_bin / "gh"
    gh.write_text(gh_texto, encoding="utf-8")
    gh.chmod(0o755)
    temp = tmp_path / "runner"
    temp.mkdir()
    log = tmp_path / "gh.jsonl"
    ambiente = {
        "PATH": f"{pasta_bin}{os.pathsep}{os.environ['PATH']}",
        "GH_LOG": str(log),
        "PR_EXISTENTE": pr_existente,
        "MENSAGEM": mensagem,
        "BRANCH": BRANCH,
        "RUNNER_TEMP": str(temp),
        "GH_REPO": "thabata-orbeteli/pet_hub",
        "GH_TOKEN": "falso",
    }
    resultado = subprocess.run(
        ["bash", "-c", _script()], cwd=tmp_path, env=ambiente,
        capture_output=True, text=True, timeout=30,
    )
    chamadas = []
    if log.exists():
        chamadas = [json.loads(x) for x in log.read_text(encoding="utf-8").splitlines()]
    return resultado, chamadas


def _criacao(chamadas):
    criacoes = [c for c in chamadas if c["args"][:2] == ["pr", "create"]]
    assert len(criacoes) == 1, chamadas
    return criacoes[0]


def _valor(args, opcao):
    return args[args.index(opcao) + 1]


# --- o que o script faz ----------------------------------------------------------------


def test_commit_sem_a_linha_nao_abre_pr(tmp_path):
    # A sessão local abre o PR pelo MCP: a Action não pode correr com ela.
    resultado, chamadas = _rodar(tmp_path, "T-062: endereços do tutor\n\n## Plano\nx\n")
    assert resultado.returncode == 0, resultado.stderr
    assert chamadas == []


def test_valor_desconhecido_na_linha_nao_abre_pr(tmp_path):
    mensagem = MENSAGEM_PRONTA.replace("PR-automatico: pronto", "PR-automatico: sim")
    resultado, chamadas = _rodar(tmp_path, mensagem)
    assert resultado.returncode == 0, resultado.stderr
    assert chamadas == []


def test_a_linha_so_vale_sozinha_no_comeco_da_linha(tmp_path):
    # Citada no corpo ("> PR-automatico: pronto", ou no meio de uma frase), não pede PR.
    mensagem = (
        "T-062: endereços do tutor\n\n"
        "> PR-automatico: pronto\n"
        "A linha PR-automatico: pronto pede o PR.\n"
    )
    resultado, chamadas = _rodar(tmp_path, mensagem)
    assert resultado.returncode == 0, resultado.stderr
    assert chamadas == []


def test_pronto_abre_o_pr_com_titulo_e_corpo_do_commit_e_dispara_o_ci(tmp_path):
    resultado, chamadas = _rodar(tmp_path, MENSAGEM_PRONTA)
    assert resultado.returncode == 0, resultado.stderr
    assert [c["args"][:2] for c in chamadas] == [
        ["pr", "list"], ["pr", "create"], ["workflow", "run"],
    ]
    assert _valor(chamadas[0]["args"], "--head") == BRANCH
    criacao = _criacao(chamadas)
    assert _valor(criacao["args"], "--base") == "main"
    assert _valor(criacao["args"], "--head") == BRANCH
    assert _valor(criacao["args"], "--title") == "T-062: endereços do tutor"
    assert "--draft" not in criacao["args"]
    assert criacao["corpo"].startswith("## Plano\n")
    assert "Co-Authored-By: Claude Opus 5.5" in criacao["corpo"]
    assert "PR-automatico" not in criacao["corpo"]
    # PR aberto pelo GITHUB_TOKEN não dispara o `pull_request`: sem isto, não há `test`
    # no commit e o portão recusa o merge.
    assert chamadas[2]["args"] == ["workflow", "run", "ci.yml", "--ref", BRANCH]


def test_rascunho_abre_o_pr_em_rascunho(tmp_path):
    mensagem = MENSAGEM_PRONTA.replace("PR-automatico: pronto", "PR-automatico: rascunho")
    resultado, chamadas = _rodar(tmp_path, mensagem)
    assert resultado.returncode == 0, resultado.stderr
    assert "--draft" in _criacao(chamadas)["args"]


def test_branch_que_ja_tem_pr_nao_ganha_outro(tmp_path):
    # O commit do arquivamento (e qualquer push seguinte) não abre um segundo PR.
    resultado, chamadas = _rodar(tmp_path, MENSAGEM_PRONTA, pr_existente="98")
    assert resultado.returncode == 0, resultado.stderr
    assert [c["args"][:2] for c in chamadas] == [["pr", "list"]]


def test_o_texto_do_commit_nunca_vira_comando(tmp_path):
    mensagem = MENSAGEM_PRONTA.replace(
        "T-062: endereços do tutor", "T-062: $(touch INVADIU1) `touch INVADIU2`"
    ).replace("Cadastro de endereço", "$(touch INVADIU3); touch INVADIU4")
    resultado, chamadas = _rodar(tmp_path, mensagem)
    assert resultado.returncode == 0, resultado.stderr
    assert not list(tmp_path.glob("INVADIU*"))
    criacao = _criacao(chamadas)
    assert _valor(criacao["args"], "--title") == "T-062: $(touch INVADIU1) `touch INVADIU2`"
    assert "$(touch INVADIU3); touch INVADIU4" in criacao["corpo"]


def test_falha_do_github_deixa_o_job_vermelho(tmp_path):
    # Sem a opção "Allow GitHub Actions to create … pull requests", o `gh pr create` falha:
    # o job tem de ficar vermelho, e não dar a volta calado (§4.23).
    gh_quebrado = GH_FALSO.replace(
        'print("https://github.com/thabata-orbeteli/pet_hub/pull/123")', "sys.exit(1)"
    )
    resultado, chamadas = _rodar(tmp_path, MENSAGEM_PRONTA, gh_texto=gh_quebrado)
    assert resultado.returncode != 0
    assert [c["args"][:2] for c in chamadas] == [["pr", "list"], ["pr", "create"]]


# --- o que o workflow pode -------------------------------------------------------------


def test_so_roda_no_push_de_branch_de_tarefa():
    # Nenhum outro gatilho: `pull_request_target`, por exemplo, rodaria com token de escrita
    # num evento que um fork dispara.
    gatilhos = _workflow().split("\non:\n", 1)[1].split("\npermissions:", 1)[0]
    assert gatilhos == "  push:\n    branches: ['tarefa/**']\n"


def test_o_token_so_abre_pr_e_dispara_o_ci():
    texto = _workflow()
    assert (
        "permissions:\n  contents: read\n  pull-requests: write\n  actions: write\n\n"
    ) in texto
    assert texto.count("permissions:") == 1


def test_nada_da_branch_roda_com_o_token():
    # Sem checkout e sem action de terceiro: o job só roda o próprio script.
    texto = _workflow()
    assert "uses:" not in texto
    assert "secrets." not in texto


def test_nada_do_evento_e_interpolado_no_script():
    # `${{ … }}` dentro do `run:` é colado no script antes de o bash ler: um título de
    # commit com `$(…)` viraria comando. Tudo entra por variável de ambiente.
    assert "${{" not in _script()
    assert "MENSAGEM: ${{ github.event.head_commit.message }}" in _workflow()


def test_so_roda_no_github_nunca_no_runner_da_maquina():
    # No runner da máquina (G95) um job anterior pode ler o ambiente dos seguintes, e o
    # token daqui escreve em PR.
    texto = _workflow()
    assert "runs-on: ubuntu-latest" in texto
    assert "self-hosted" not in texto
