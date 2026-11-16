"""T-044 · orquestracao-e-modelos.md §4.2 — o hook de SessionStart lê a
`docs/fila.md` e imprime a próxima tarefa `a fazer`, com o modelo e o esforço
dela. Os testes rodam o script com `sh` num diretório temporário com uma fila
fabricada — o hook lê caminhos relativos, como roda na raiz do repositório."""

import json
import subprocess
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
SCRIPT = RAIZ / ".claude" / "hooks" / "lembrete-etapa.sh"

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


def tarefa(tid, titulo, status, modelo="`opusplan` · `medium`", etapa="infra"):
    linhas = [f"### {tid} · {titulo}", "", "| | |", "|---|---|", f"| **Etapa** | {etapa} |"]
    if modelo is not None:
        linhas.append(f"| **Modelo / esforço** | {modelo} |")
    linhas += [
        "| **Revisores** | *nenhum (§3.1.1)* |",
        f"| **Status** | {status} |",
        "| **Merge** | `manual` |",
        "",
        "**Objetivo.** Uma frase.",
        "",
    ]
    return "\n".join(linhas)


def rodar(cwd, fila=None):
    if fila is not None:
        (cwd / "docs").mkdir(exist_ok=True)
        (cwd / "docs" / "fila.md").write_text(fila, encoding="utf-8")
    return subprocess.run(["sh", str(SCRIPT)], cwd=cwd, capture_output=True, text=True)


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
    assert "opusplan · medium" in msg
    assert "T-044" not in msg
    assert "T-001" not in msg


def test_modelo_opus_pede_model_e_effort(tmp_path):
    fila = CABECALHO + tarefa("T-018", "gerador do horizonte", "`a fazer`", modelo="`opus` · `xhigh`")

    msg = mensagem(rodar(tmp_path, fila))

    assert "Rode /model opus e /effort xhigh antes do /proxima-tarefa" in msg


def test_modelo_opusplan_nao_pede_model(tmp_path):
    fila = CABECALHO + tarefa("T-002", "marca", "`a fazer`", modelo="`opusplan` · `high`")

    msg = mensagem(rodar(tmp_path, fila))

    assert "T-002 · marca" in msg
    assert "Rode /model" not in msg


def test_tarefa_de_fechar_ganha_destaque(tmp_path):
    fila = CABECALHO + tarefa("T-047", "fechar a E3.5", "`a fazer`", modelo="`opusplan` · `low`")

    msg = mensagem(rodar(tmp_path, fila))

    assert "Fechamento de etapa: revisão com os revisores do projeto" in msg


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

        assert "plan mode" in msg.lower()
        assert "/clear" in msg
        assert "§3.1.1" in msg
        assert "§10.4" in msg


def test_fila_real_do_repositorio(tmp_path):
    resultado = subprocess.run(["sh", str(SCRIPT)], cwd=RAIZ, capture_output=True, text=True)

    msg = mensagem(resultado)

    assert "Próxima tarefa: T-" in msg or "Nenhuma tarefa `a fazer`" in msg
    assert "não reconhecida" not in msg


def test_hook_registrado_no_session_start():
    settings = json.loads((RAIZ / ".claude" / "settings.json").read_text(encoding="utf-8"))

    comandos = [
        h["command"]
        for grupo in settings["hooks"]["SessionStart"]
        for h in grupo["hooks"]
        if h.get("type") == "command"
    ]

    assert any(".claude/hooks/lembrete-etapa.sh" in c for c in comandos)
