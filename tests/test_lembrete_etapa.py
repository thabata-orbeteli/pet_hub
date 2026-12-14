"""T-044 · orquestracao-e-modelos.md §4.2 — o hook de SessionStart lê a
`docs/fila.md` e imprime a próxima tarefa `a fazer`, com o modelo e o esforço
que o `scripts/rodar_fila.py` (`escolher_modelo`) decide para ela (04/12/2026: uma
regra só, nas sessões interativas e no rodar-fila). Os testes rodam o script com `sh`
num diretório temporário com uma fila fabricada — o hook lê caminhos relativos, como
roda na raiz do repositório."""

import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

RAIZ = Path(__file__).resolve().parent.parent
SCRIPT = RAIZ / ".claude" / "hooks" / "lembrete-etapa.sh"
REGRAS = ("Regras: plan mode · /clear entre tarefas · revisores §3.1.1 · parada §10.4 — "
          "claude/orquestracao-e-modelos.md")

CABECALHO = """# Fila

## Formato

```markdown
### T-000 · título curto

| | |
|---|---|
| **Etapa** | E3.5 |
| **Modelo / esforço** | `opus` · `high` *(ou a exceção, escrita)* |
| **Status** | `a fazer` · `em andamento` · `feito` · `parado` · `descartado` |
| **Merge** | `auto` · `manual` |
```

## Tarefas

**— Base —**
"""


def tarefa(tid, titulo, status, modelo="`opusplan` · `medium`", etapa="infra", tipo=None,
           merge="`manual`"):
    linhas = [f"### {tid} · {titulo}", "", "| | |", "|---|---|", f"| **Etapa** | {etapa} |"]
    if modelo is not None:
        linhas.append(f"| **Modelo / esforço** | {modelo} |")
    if tipo is not None:
        linhas.append(f"| **Tipo** | {tipo} |")
    linhas += [
        "| **Revisores** | *nenhum (§3.1.1)* |",
        f"| **Status** | {status} |",
        f"| **Merge** | {merge} |",
        "",
        "**Objetivo.** Uma frase.",
        "",
    ]
    return "\n".join(linhas)


def rodar(cwd, fila=None):
    """Sem os GIT_* (13/12/2026): no pre-commit de uma worktree o git exporta `GIT_DIR`, e o
    hook rodando no diretório temporário lia as branches remotas do projeto — a
    `origin/tarefa/T-070-*` do PR de verdade fazia a T-070 fabricada aqui virar "em PR"."""
    if fila is not None:
        (cwd / "docs").mkdir(exist_ok=True)
        (cwd / "docs" / "fila.md").write_text(fila, encoding="utf-8")
    return subprocess.run(["sh", str(SCRIPT)], cwd=cwd, capture_output=True, text=True,
                          env=ENV_SEM_GIT)


def mensagem(resultado):
    assert resultado.returncode == 0, resultado.stderr
    return json.loads(resultado.stdout)["systemMessage"]


def test_mostra_a_primeira_a_fazer_na_ordem_fisica(tmp_path):
    fila = CABECALHO + "\n".join([
        tarefa("T-001", "pre-commit pula o pytest", "`feito`"),
        tarefa("T-046", "pre-commit rápido", "`a fazer`", modelo="`opusplan` · `medium`"),
        tarefa("T-044", "hook de abertura de sessão", "`a fazer`", modelo="`opus` · `high`"),
    ])

    msg = mensagem(rodar(tmp_path, fila))

    assert "T-046 · pre-commit rápido" in msg
    assert "Modelo / esforço: opus · high (sem Tipo — merge manual)" in msg
    assert "T-044" not in msg
    assert "T-001" not in msg


def test_modelo_opus_pede_model_e_effort(tmp_path):
    fila = CABECALHO + tarefa("T-018", "gerador do horizonte", "`a fazer`", modelo="`opus` · `xhigh`")

    msg = mensagem(rodar(tmp_path, fila))

    assert "Rode /model opus e /effort xhigh antes do /proxima-tarefa" in msg


def test_sempre_pede_model_com_o_que_o_escolher_modelo_decide(tmp_path):
    """Antes de 04/12 o `opusplan` do campo não pedia /model, e a sessão ficava no modelo
    padrão do usuário. Agora a sessão interativa segue a mesma regra do rodar-fila."""
    fila = CABECALHO + tarefa("T-002", "marca", "`a fazer`", modelo="`opusplan` · `high`",
                              tipo="`código`", merge="`auto`")

    msg = mensagem(rodar(tmp_path, fila))

    assert "T-002 · marca" in msg
    assert "Rode /model sonnet e /effort high antes do /proxima-tarefa" in msg
    assert "opusplan" not in msg


def _escolher_modelo_de_verdade(texto, tid):
    """O que o `scripts/rodar_fila.py` decide para a tarefa — a régua do hook."""
    sys.path.insert(0, str(RAIZ / "scripts"))
    try:
        import fila as fila_py
        import rodar_fila
    finally:
        sys.path.pop(0)
    return rodar_fila.escolher_modelo({"tipo": "tarefa", "tarefa": tid},
                                      fila_py.ler_tarefas(texto))


@pytest.mark.parametrize("campos", [
    {"tipo": "`código`", "merge": "`auto`", "modelo": "`opusplan` · `medium`"},
    {"tipo": "`código`", "merge": "`auto`", "modelo": "`opusplan` · `high`"},
    {"tipo": "`código`", "merge": "`manual`", "modelo": "`opus` · `xhigh`"},
    {"merge": "`auto`", "modelo": "`opusplan` · `low`"},  # sem Tipo
])
def test_modelo_e_o_do_escolher_modelo(tmp_path, campos):
    fila = CABECALHO + tarefa("T-070", "x", "`a fazer`", **campos)
    modelo, esforco, _, motivo = _escolher_modelo_de_verdade(fila, "T-070")

    msg = mensagem(rodar(tmp_path, fila))

    assert f"Modelo / esforço: {modelo} · {esforco} ({motivo})" in msg
    assert f"Rode /model {modelo} e /effort {esforco} antes do /proxima-tarefa" in msg


def test_hook_sem_scripts_avisa_sem_traceback(tmp_path):
    """Hook copiado para fora do repositório: sem o `scripts/fila.py` não há leitura da
    fila nem modelo, e a abertura da sessão continua — com aviso, nunca com traceback."""
    hooks = tmp_path / ".claude" / "hooks"
    hooks.mkdir(parents=True)
    shutil.copy2(SCRIPT, hooks / SCRIPT.name)
    (tmp_path / "docs").mkdir()
    (tmp_path / "docs" / "fila.md").write_text(
        CABECALHO + tarefa("T-002", "marca", "`a fazer`"), encoding="utf-8")

    resultado = subprocess.run(["sh", ".claude/hooks/lembrete-etapa.sh"], cwd=tmp_path,
                               capture_output=True, text=True, env=ENV_SEM_GIT)
    msg = mensagem(resultado)

    assert "⚠️ Não consegui ler docs/fila.md" in msg
    assert "scripts/fila.py" in msg
    assert "Traceback" not in msg + resultado.stderr
    assert REGRAS in msg


def test_o_hook_nao_define_a_regra_do_modelo():
    """Uma regra só: o hook importa o `escolher_modelo`, não tem cópia dele."""
    texto = SCRIPT.read_text(encoding="utf-8")

    assert "from rodar_fila import escolher_modelo" in texto
    assert "ESFORCO_" not in texto
    assert "def escolher_modelo" not in texto


def test_o_hook_le_a_fila_pelo_fila_py():
    """04/12/2026: o hook, o `/proxima-tarefa` e o `--proxima` leem a fila e as branches
    remotas pelo mesmo código — o `scripts/fila.py`. Sem cópia do leitor no hook."""
    texto = SCRIPT.read_text(encoding="utf-8")

    assert "import fila" in texto
    assert "fila.proxima(" in texto
    assert "fila.branches_remotas(" in texto
    for copia in ("def ler_tarefas", "TAREFA = re.compile", "def branches_remotas",
                  "def status("):
        assert copia not in texto, copia


def test_tarefa_de_fechar_ganha_destaque(tmp_path):
    fila = CABECALHO + tarefa("T-047", "fechar a E3.5", "`a fazer`", modelo="`opusplan` · `low`")

    msg = mensagem(rodar(tmp_path, fila))

    assert "Fechamento de etapa: /code-review (a Thábata roda) + revisores do projeto" in msg
    assert "E4: esforço alto + revisor-de-agenda" in msg
    assert "E6: esforço alto + revisor-de-notificacoes" in msg
    assert "ultra" not in msg


def test_tarefa_comum_nao_ganha_destaque_de_fechamento(tmp_path):
    fila = CABECALHO + tarefa("T-002", "marca", "`a fazer`")

    msg = mensagem(rodar(tmp_path, fila))

    assert "Fechamento de etapa" not in msg


def test_modelo_t000_do_bloco_de_codigo_nao_conta_como_tarefa(tmp_path):
    msg = mensagem(rodar(tmp_path, CABECALHO))

    assert "Nenhuma tarefa `a fazer`" in msg
    assert "T-000" not in msg


def test_so_parado_feito_e_descartado_avisa_e_cita_os_parados(tmp_path):
    fila = CABECALHO + "\n".join([
        tarefa("T-001", "um", "`feito`"),
        tarefa("T-045", "dois", "`descartado` — branch fechada em 16/11; fluxo virou branch por tarefa"),
        tarefa("T-013", "três", "`parado` — ajuste de valor tocaria dinheiro"),
    ])

    msg = mensagem(rodar(tmp_path, fila))

    assert "Nenhuma tarefa `a fazer`" in msg
    assert "T-013" in msg
    assert "T-045" not in msg


def test_status_com_texto_depois_ainda_e_a_fazer(tmp_path):
    fila = CABECALHO + tarefa("T-030", "montagem das viagens", "`a fazer` — depois da T-029")

    msg = mensagem(rodar(tmp_path, fila))

    assert "T-030 · montagem das viagens" in msg


def test_sem_fila_sai_quieto(tmp_path):
    resultado = rodar(tmp_path)

    assert resultado.returncode == 0
    assert resultado.stdout == ""


def test_tarefa_sem_modelo_avisa_o_formato(tmp_path):
    fila = CABECALHO + tarefa("T-099", "sem modelo", "`a fazer`", modelo=None)

    msg = mensagem(rodar(tmp_path, fila))

    assert "T-099 · sem modelo" in msg
    assert "Modelo / esforço ausente ou fora do formato" in msg


def test_lembretes_fixos_sempre_presentes(tmp_path):
    for fila in (CABECALHO, CABECALHO + tarefa("T-002", "marca", "`a fazer`")):
        msg = mensagem(rodar(tmp_path, fila))

        assert msg.splitlines()[-1] == REGRAS


def test_saida_curta(tmp_path):
    """04/12/2026: a saída entra em toda sessão — próxima tarefa, modelo, /model e a linha
    das regras; o texto das regras mora no documento, não no hook."""
    msg = mensagem(rodar(tmp_path, CABECALHO + tarefa("T-002", "marca", "`a fazer`")))

    assert len(msg.splitlines()) == 4, msg
    assert "PARE e pergunte" not in msg


def test_fila_real_do_repositorio(tmp_path):
    # O hook faz git fetch no origin de verdade: prazo curto para o pre-commit não esperar
    # a rede, e sem os GIT_* que o pre-commit exporta. Fetch que falha só vira aviso.
    env = {
        k: v for k, v in os.environ.items() if not k.startswith("GIT_")
    } | {"LEMBRETE_PRAZO_FETCH": "3"}
    resultado = subprocess.run(
        ["sh", str(SCRIPT)], cwd=RAIZ, capture_output=True, text=True, env=env
    )

    msg = mensagem(resultado)

    assert "Próxima tarefa: T-" in msg or "Nenhuma tarefa `a fazer`" in msg
    assert "não reconhecida" not in msg


# --- T-059 · branch remota `origin/tarefa/T-0xx-*` = tarefa em andamento ----------------
#
# Cenário de duas sessões: a "outra" é um segundo clone que publica a branch no origin; o
# clone onde o hook roda não tem a ref até o `git fetch` do próprio hook. O origin é um
# repositório bare no tmp_path — nada de rede. GIT_* do ambiente sai: dentro do pre-commit o
# git exporta GIT_INDEX_FILE, que apontaria os repositórios de teste para o índice do projeto.

ENV_SEM_GIT = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}

FILA_DUAS = CABECALHO + "\n".join([
    tarefa("T-054", "allowlist", "`feito`"),
    tarefa("T-055", "testes de borda", "`a fazer`"),
    tarefa("T-058", "pets em sequência", "`a fazer`"),
])


def git(cwd, *args):
    subprocess.run(
        ["git", "-c", "user.name=teste", "-c", "user.email=teste@exemplo.invalid",
         "-c", "commit.gpgsign=false", *args],
        cwd=cwd, env=ENV_SEM_GIT, check=True, capture_output=True,
    )


def duas_sessoes(tmp_path, fila):
    """Origin bare + o clone desta sessão (com a fila) + o clone da outra sessão."""
    origin = tmp_path / "origin.git"
    git(tmp_path, "init", "-q", "--bare", "-b", "main", str(origin))
    git(tmp_path, "clone", "-q", str(origin), "outra")
    outra = tmp_path / "outra"
    git(outra, "commit", "-q", "--allow-empty", "-m", "inicial")
    git(outra, "push", "-q", "origin", "HEAD:main")
    git(tmp_path, "clone", "-q", str(origin), "esta")
    esta = tmp_path / "esta"
    (esta / "docs").mkdir()
    (esta / "docs" / "fila.md").write_text(fila, encoding="utf-8")
    return esta, outra


def publicar_branch(outra, nome):
    git(outra, "push", "-q", "origin", f"HEAD:refs/heads/{nome}")


def rodar_no_repo(cwd, env=None):
    return subprocess.run(
        ["sh", str(SCRIPT)], cwd=cwd, capture_output=True, text=True,
        env=env or ENV_SEM_GIT,
    )


def test_branch_remota_da_proxima_pula_para_a_seguinte_e_lista(tmp_path):
    esta, outra = duas_sessoes(tmp_path, FILA_DUAS)
    publicar_branch(outra, "tarefa/T-055-testes-borda")

    msg = mensagem(rodar_no_repo(esta))

    assert "Próxima tarefa: T-058 · pets em sequência" in msg
    assert "Próxima tarefa: T-055" not in msg
    assert "Em PR / em andamento" in msg
    assert "T-055 (origin/tarefa/T-055-testes-borda)" in msg


def test_sem_branch_remota_segue_igual(tmp_path):
    """Controle do teste acima: mesmo repositório, sem a branch da outra sessão."""
    esta, _ = duas_sessoes(tmp_path, FILA_DUAS)

    msg = mensagem(rodar_no_repo(esta))

    assert "Próxima tarefa: T-055 · testes de borda" in msg
    assert "Em PR / em andamento" not in msg
    assert "⚠️ git fetch" not in msg


def test_branch_de_tarefa_feita_nao_entra_na_lista(tmp_path):
    """Branch de tarefa `feito` pode sobrar no origin: PR fechado sem merge, ou mergeado
    antes de o GitHub apagar a branch no merge (18/11)."""
    esta, outra = duas_sessoes(tmp_path, FILA_DUAS)
    publicar_branch(outra, "tarefa/T-054-allowlist-claude-code")

    msg = mensagem(rodar_no_repo(esta))

    assert "Próxima tarefa: T-055" in msg
    assert "Em PR / em andamento" not in msg


def test_duas_branches_da_mesma_tarefa_aparecem_as_duas(tmp_path):
    esta, outra = duas_sessoes(tmp_path, FILA_DUAS)
    publicar_branch(outra, "tarefa/T-055-testes-borda")
    publicar_branch(outra, "tarefa/T-055-outra-sessao")

    msg = mensagem(rodar_no_repo(esta))

    assert "origin/tarefa/T-055-testes-borda" in msg
    assert "origin/tarefa/T-055-outra-sessao" in msg


def test_branch_apagada_no_origin_libera_a_tarefa(tmp_path):
    """O fetch do hook tem --prune: a ref que esta sessão já tinha visto some junto."""
    esta, outra = duas_sessoes(tmp_path, FILA_DUAS)
    publicar_branch(outra, "tarefa/T-055-testes-borda")
    assert "Próxima tarefa: T-058" in mensagem(rodar_no_repo(esta))

    git(outra, "push", "-q", "origin", "--delete", "tarefa/T-055-testes-borda")
    msg = mensagem(rodar_no_repo(esta))

    assert "Próxima tarefa: T-055" in msg
    assert "Em PR / em andamento" not in msg


def test_fetch_que_falha_avisa_e_usa_as_refs_que_ja_tem(tmp_path):
    """Falha barulhenta: sem rede a lista pode estar velha, e a mensagem diz isso."""
    esta, outra = duas_sessoes(tmp_path, FILA_DUAS)
    publicar_branch(outra, "tarefa/T-055-testes-borda")
    rodar_no_repo(esta)  # o fetch desta rodada traz a ref
    git(esta, "remote", "set-url", "origin", str(tmp_path / "nao-existe.git"))

    msg = mensagem(rodar_no_repo(esta))

    assert "⚠️ git fetch falhou" in msg
    assert "Próxima tarefa: T-058" in msg
    assert "T-055 (origin/tarefa/T-055-testes-borda)" in msg


def test_todas_a_fazer_com_branch_avisa_e_lista(tmp_path):
    esta, outra = duas_sessoes(tmp_path, FILA_DUAS)
    publicar_branch(outra, "tarefa/T-055-testes-borda")
    publicar_branch(outra, "tarefa/T-058-pets-em-sequencia")

    msg = mensagem(rodar_no_repo(esta))

    assert "Nenhuma tarefa `a fazer` sem branch remota" in msg
    assert "Próxima tarefa:" not in msg
    assert "T-055 (origin/tarefa/T-055-testes-borda)" in msg
    assert "T-058 (origin/tarefa/T-058-pets-em-sequencia)" in msg


def test_fora_de_repositorio_git_nao_avisa_fetch(tmp_path):
    (tmp_path / "docs").mkdir()
    (tmp_path / "docs" / "fila.md").write_text(FILA_DUAS, encoding="utf-8")

    msg = mensagem(rodar_no_repo(tmp_path))

    assert "Próxima tarefa: T-055" in msg
    assert "git fetch" not in msg


def test_repositorio_sem_origin_nao_avisa_fetch(tmp_path):
    """Sem remoto não há outra sessão para enxergar — aviso aqui seria ruído."""
    git(tmp_path, "init", "-q", "-b", "main")
    (tmp_path / "docs").mkdir()
    (tmp_path / "docs" / "fila.md").write_text(FILA_DUAS, encoding="utf-8")

    msg = mensagem(rodar_no_repo(tmp_path))

    assert "Próxima tarefa: T-055" in msg
    assert "git fetch" not in msg


@pytest.mark.parametrize(
    ("branch", "pula_t055"),
    [
        ("tarefa/T-055", True),  # sem sufixo
        ("tarefa/T-055-testes-borda", True),
        ("tarefa/T-0555-outra", False),  # id mais longo com o mesmo começo
        ("tarefa/T-05-outra", False),  # id mais curto
        ("tarefa/T-055x-outra", False),  # sem o hífen depois do id
        ("feature/T-055-outra", False),  # fora de tarefa/
    ],
)
def test_so_a_branch_com_o_id_exato_marca_a_tarefa(tmp_path, branch, pula_t055):
    """Falso positivo esconde uma tarefa livre sem ninguém notar."""
    esta, outra = duas_sessoes(tmp_path, FILA_DUAS)
    publicar_branch(outra, branch)

    msg = mensagem(rodar_no_repo(esta))

    if pula_t055:
        assert "Próxima tarefa: T-058" in msg
        assert f"T-055 (origin/{branch})" in msg
    else:
        assert "Próxima tarefa: T-055" in msg
        assert "Em PR / em andamento" not in msg


def test_em_andamento_com_branch_lista_parado_e_descartado_nao(tmp_path):
    fila = CABECALHO + "\n".join([
        tarefa("T-055", "testes de borda", "`em andamento`"),
        tarefa("T-013", "checkout", "`parado` — dinheiro"),
        tarefa("T-045", "fechar a E3.5", "`descartado` — fluxo mudou"),
        tarefa("T-058", "pets em sequência", "`a fazer`"),
    ])
    esta, outra = duas_sessoes(tmp_path, fila)
    for nome in ("tarefa/T-055-borda", "tarefa/T-013-checkout", "tarefa/T-045-fechar"):
        publicar_branch(outra, nome)

    msg = mensagem(rodar_no_repo(esta))

    assert "Próxima tarefa: T-058" in msg
    assert "T-055 (origin/tarefa/T-055-borda)" in msg
    assert "origin/tarefa/T-013-checkout" not in msg
    assert "origin/tarefa/T-045-fechar" not in msg


def test_branch_da_propria_sessao_nao_pula_a_tarefa(tmp_path):
    """Retomar (ou /clear) na branch da tarefa: a branch remota é desta sessão, não de outra."""
    esta, _ = duas_sessoes(tmp_path, FILA_DUAS)
    git(esta, "switch", "-q", "-c", "tarefa/T-055-testes-borda")
    git(esta, "push", "-q", "-u", "origin", "tarefa/T-055-testes-borda")

    msg = mensagem(rodar_no_repo(esta))

    assert "Próxima tarefa: T-055" in msg
    assert "Em PR / em andamento" not in msg


def test_fetch_que_passa_do_prazo_avisa_e_usa_as_refs_que_ja_tem(tmp_path):
    esta, outra = duas_sessoes(tmp_path, FILA_DUAS)
    publicar_branch(outra, "tarefa/T-055-testes-borda")
    rodar_no_repo(esta)  # o fetch desta rodada traz a ref
    # git falso: o fetch dorme além do prazo; o resto vai para o git de verdade.
    bin_falso = tmp_path / "bin"
    bin_falso.mkdir()
    git_real = shutil.which("git")
    (bin_falso / "git").write_text(
        f'#!/bin/sh\n[ "$1" = fetch ] && exec sleep 5\nexec "{git_real}" "$@"\n',
        encoding="utf-8",
    )
    (bin_falso / "git").chmod(0o755)
    env = {**ENV_SEM_GIT, "PATH": f"{bin_falso}:{ENV_SEM_GIT['PATH']}",
           "LEMBRETE_PRAZO_FETCH": "1"}

    msg = mensagem(rodar_no_repo(esta, env=env))

    assert "⚠️ git fetch falhou (passou de 1 s)" in msg
    assert "Próxima tarefa: T-058" in msg
    assert "T-055 (origin/tarefa/T-055-testes-borda)" in msg


def test_hook_registrado_no_session_start():
    settings = json.loads((RAIZ / ".claude" / "settings.json").read_text(encoding="utf-8"))

    comandos = [
        h["command"]
        for grupo in settings["hooks"]["SessionStart"]
        for h in grupo["hooks"]
        if h.get("type") == "command"
    ]

    assert any(".claude/hooks/lembrete-etapa.sh" in c for c in comandos)
