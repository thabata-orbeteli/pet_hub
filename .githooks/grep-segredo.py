#!/usr/bin/env python3
"""§4.1 do orquestracao-e-modelos.md — grep de segredo no diff em STAGE.

Lê `git diff --cached -U0` pelo stdin (nunca chama `git` sozinho — é o que
torna o script testável por subprocess com um diff fabricado) e varre só as
LINHAS ADICIONADAS. Nunca ecoa o trecho que bateu: o próprio scanner não
pode virar o vazamento.
"""

import re
import sys

PRAGMA = "pragma: allowlist secret"

REGRAS_DE_CONTEUDO = [
    ("token do GitHub", re.compile(r"(ghp_|gho_|ghu_|ghs_|ghr_|github_pat_)[A-Za-z0-9_]{10,}")),
    ("chave AWS", re.compile(r"AKIA[0-9A-Z]{16}")),
    ("chave de gateway", re.compile(r"(sk_live_|sk_test_)[A-Za-z0-9]{10,}")),
    (
        "string de conexão com senha",
        re.compile(r"(postgres|postgresql|mysql|redis|amqp)://[^:\s\"']+:[^@\s\"']+@"),
    ),
]

# SECRET_KEY, API_KEY, PASSWORD, TOKEN (em qualquer posição do identificador,
# ex. GITHUB_TOKEN, DB_PASSWORD) recebendo literal de string.
ATRIBUICAO_LITERAL = re.compile(
    r"[A-Za-z0-9_]*(SECRET_KEY|API_KEY|PASSWORD|TOKEN)[A-Za-z0-9_]*\s*[:=]\s*[\"']",
    re.IGNORECASE,
)
FONTE_SEGURA = re.compile(r"os\.environ|\benv\(|\bconfig\(")

# Qualquer .env, exceto .env.example — a exceção é checada à parte.
ARQUIVO_ENV = re.compile(r"(^|/)\.env(\.[^/]+)?$")

HUNK = re.compile(r"^@@ -\d+(?:,\d+)? \+(\d+)(?:,\d+)? @@")


def arquivo_e_env_sensivel(caminho):
    if not ARQUIVO_ENV.search(caminho):
        return False
    return not caminho.endswith(".env.example")


def regra_da_linha(conteudo):
    """Devolve o nome da regra que bateu na linha adicionada, ou None."""
    if PRAGMA in conteudo:
        return None
    for nome, padrao in REGRAS_DE_CONTEUDO:
        if padrao.search(conteudo):
            return nome
    if ATRIBUICAO_LITERAL.search(conteudo) and not FONTE_SEGURA.search(conteudo):
        return "segredo literal em variável de configuração"
    return None


def achados_do_diff(diff_texto):
    achados = []
    arquivo_atual = None
    linha_atual = None
    arquivos_env_sinalizados = set()

    for bruta in diff_texto.splitlines():
        if bruta.startswith("+++ "):
            caminho = bruta[len("+++ ") :]
            if caminho == "/dev/null":
                arquivo_atual = None
                continue
            arquivo_atual = caminho[2:] if caminho.startswith("b/") else caminho
            if arquivo_e_env_sensivel(arquivo_atual) and arquivo_atual not in arquivos_env_sinalizados:
                achados.append((arquivo_atual, 1, "arquivo .env em stage"))
                arquivos_env_sinalizados.add(arquivo_atual)
            continue

        hunk = HUNK.match(bruta)
        if hunk:
            linha_atual = int(hunk.group(1))
            continue

        if bruta.startswith("+") and not bruta.startswith("+++"):
            if arquivo_atual is not None and linha_atual is not None:
                regra = regra_da_linha(bruta[1:])
                if regra:
                    achados.append((arquivo_atual, linha_atual, regra))
                linha_atual += 1

    return achados


def main():
    achados = achados_do_diff(sys.stdin.read())
    for caminho, linha, regra in achados:
        print(f"segredo suspeito: {caminho}:{linha} — regra: {regra}", file=sys.stderr)
    return 1 if achados else 0


if __name__ == "__main__":
    sys.exit(main())
