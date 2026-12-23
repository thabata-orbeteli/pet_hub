#!/bin/sh
# G95 — runner do GitHub Actions na máquina da Thábata, enquanto os minutos grátis do
# Actions estão esgotados. Temporário.
#
#   sh scripts/runner-local.sh            instala, registra, liga e acende a CI_RUNNER
#   sh scripts/runner-local.sh remover    apaga a CI_RUNNER, desliga, desregistra e apaga
#
# Rode como você mesma (não com sudo): o script pede o sudo onde precisa.
#
# O isolamento — os jobs rodam código de qualquer branch, inclusive de sessão na nuvem:
# - usuário próprio, `pethub-ci`, fora do grupo docker e sem sudo;
# - serviço do systemd com sandbox: /home, /root, /mnt (Windows) e /run/WSL invisíveis,
#   e os processos dos outros usuários também; o sistema inteiro só leitura, menos o
#   _work e o _diag do runner;
# - o runner não se atualiza sozinho (--disableupdate): ninguém troca o binário;
# - o token de registro vai do `gh` ao runner por variável de ambiente, nunca na tela
#   nem na linha de comando.
# O job cria Python e Postgres dentro da pasta temporária dele (.github/workflows/ci.yml,
# job test-local), e o runner apaga essa pasta entre um job e outro.
set -eu

REPO="thabata-orbeteli/pet_hub"
DIR="/opt/pethub-ci-runner"
USUARIO="pethub-ci"
NOME="pethub-wsl"
UNIDADE="pethub-ci-runner"

if [ "$(id -u)" -eq 0 ]; then
    echo "Rode como você mesma, sem sudo — o gh precisa da sua conta." >&2
    exit 1
fi

if [ "${1:-}" = "remover" ]; then
    # A variável sai primeiro: se o resto falhar, o CI já não espera por este runner.
    gh variable delete CI_RUNNER --repo "$REPO" || true
    sudo systemctl disable --now "$UNIDADE" 2>/dev/null || true
    sudo rm -f "/etc/systemd/system/$UNIDADE.service"
    sudo systemctl daemon-reload
    if [ -x "$DIR/config.sh" ]; then
        ACTIONS_RUNNER_INPUT_TOKEN=$(gh api -X POST "repos/$REPO/actions/runners/remove-token" -q .token)
        export ACTIONS_RUNNER_INPUT_TOKEN
        (cd "$DIR" && sudo --preserve-env=ACTIONS_RUNNER_INPUT_TOKEN -u "$USUARIO" ./config.sh remove) || \
            echo "⚠️ Não desregistrou — apague o runner $NOME em Settings → Actions → Runners." >&2
        unset ACTIONS_RUNNER_INPUT_TOKEN
    fi
    sudo rm -rf "$DIR"
    id "$USUARIO" >/dev/null 2>&1 && sudo userdel -r "$USUARIO" 2>/dev/null || true
    # Desfaz o "sem cluster padrão" que a instalação ligou para a máquina inteira.
    if [ -f /etc/postgresql-common/createcluster.conf ]; then
        sudo sed -i 's/^create_main_cluster = false$/create_main_cluster = true/' \
            /etc/postgresql-common/createcluster.conf
    fi
    echo "Runner removido; o CI volta para o GitHub (ubuntu-latest)."
    echo "O pacote postgresql-16 ficou instalado: sudo apt remove postgresql-16 para tirar."
    exit 0
fi

gh auth status >/dev/null

# Runner próprio em repositório público roda PR de fork de qualquer pessoa.
if [ "$(gh repo view "$REPO" --json visibility -q .visibility)" != "PRIVATE" ]; then
    echo "O $REPO não está privado — runner na sua máquina só com o repositório privado." >&2
    exit 1
fi

# 1. Postgres 16 só como programa: sem o cluster padrão, que brigaria com o Postgres do
#    docker compose pela porta 5432.
sudo apt-get install -y postgresql-common python3.12-venv
sudo sed -i 's/^#\? *create_main_cluster *=.*/create_main_cluster = false/' \
    /etc/postgresql-common/createcluster.conf
sudo apt-get install -y postgresql-16
sudo pg_dropcluster --stop 16 main 2>/dev/null || true
sudo systemctl disable --now postgresql 2>/dev/null || true

# 2. Usuário sem login, sem sudo, fora do grupo docker.
if ! id "$USUARIO" >/dev/null 2>&1; then
    sudo useradd --system --create-home --home-dir "/var/lib/$USUARIO" \
        --shell /usr/sbin/nologin "$USUARIO"
fi

# 3. Runner oficial, conferido pelo SHA-256 publicado na versão.
VERSAO=$(gh api repos/actions/runner/releases/latest -q .tag_name)
VERSAO=${VERSAO#v}
ARQ="actions-runner-linux-x64-$VERSAO.tar.gz"
SHA=$(gh api repos/actions/runner/releases/latest -q .body \
    | sed -n 's/.*BEGIN SHA linux-x64 -->\([0-9a-f]\{64\}\)<!-- END SHA linux-x64.*/\1/p')
if [ -z "$SHA" ]; then
    echo "Não achei o SHA-256 do $ARQ nas notas da versão — parei sem instalar." >&2
    exit 1
fi
TMP=$(mktemp -d)
trap 'rm -rf "$TMP"' EXIT
curl -fsSLo "$TMP/$ARQ" "https://github.com/actions/runner/releases/download/v$VERSAO/$ARQ"
(cd "$TMP" && echo "$SHA  $ARQ" | sha256sum -c -)
sudo mkdir -p "$DIR"
sudo tar xzf "$TMP/$ARQ" -C "$DIR"
sudo mkdir -p "$DIR/_work" "$DIR/_diag"
sudo chown -R "$USUARIO:$USUARIO" "$DIR"

# 4. Registro, com o rótulo que o job test-local pede.
ACTIONS_RUNNER_INPUT_TOKEN=$(gh api -X POST "repos/$REPO/actions/runners/registration-token" -q .token)
export ACTIONS_RUNNER_INPUT_TOKEN
(cd "$DIR" && sudo --preserve-env=ACTIONS_RUNNER_INPUT_TOKEN -u "$USUARIO" ./config.sh \
    --unattended --replace --disableupdate \
    --url "https://github.com/$REPO" --name "$NOME" --labels "$USUARIO" --work _work)
unset ACTIONS_RUNNER_INPUT_TOKEN

# 5. Serviço com sandbox. O DNS do WSL (10.255.255.254 com o túnel de DNS) é a única
#    exceção ao bloqueio de rede local.
DNS=$(awk '/^nameserver/ { print $2; exit }' /etc/resolv.conf)
case "$DNS" in
    *.*.*.*) ;;
    *) echo "Não achei o DNS IPv4 em /etc/resolv.conf — parei." >&2; exit 1 ;;
esac
# No WSL, /etc/resolv.conf costuma ser link para /mnt/wsl/resolv.conf. Com o /mnt escondido
# o serviço fica sem DNS, então só esse arquivo volta, em leitura.
RESOLV=$(readlink -f /etc/resolv.conf)
case "$RESOLV" in
    /mnt/*) RESOLV_VISIVEL="BindReadOnlyPaths=$RESOLV" ;;
    *) RESOLV_VISIVEL="" ;;
esac
sudo tee "/etc/systemd/system/$UNIDADE.service" >/dev/null <<EOF
[Unit]
Description=Runner local do GitHub Actions - pet_hub (G95, temporario)
After=network-online.target
Wants=network-online.target

[Service]
User=$USUARIO
Group=$USUARIO
WorkingDirectory=$DIR
# Direto no Listener, como o runsvc.sh oficial: o run.sh copia um arquivo para a raiz do
# runner a cada volta, e a raiz é só leitura aqui.
ExecStart=$DIR/bin/Runner.Listener run --startuptype service
KillSignal=SIGINT
Restart=always
RestartSec=15
NoNewPrivileges=yes
ProtectProc=invisible
RestrictSUIDSGID=yes
ProtectSystem=strict
ReadWritePaths=$DIR/_work $DIR/_diag
ProtectHome=yes
PrivateTmp=yes
PrivateDevices=yes
# /mnt vazio, e não InaccessiblePaths: o systemd ignora um bind dentro de caminho inacessível.
TemporaryFileSystem=/mnt:ro
$RESOLV_VISIVEL
InaccessiblePaths=-/run/WSL
# Sem localhost nem rede local (o Postgres de desenvolvimento, o Windows, o roteador):
# o job só sai para a internet, e o DNS do WSL passa.
IPAddressDeny=localhost link-local multicast 10.0.0.0/8 172.16.0.0/12 192.168.0.0/16
IPAddressAllow=$DNS/32
ProtectKernelTunables=yes
ProtectKernelModules=yes
ProtectControlGroups=yes

[Install]
WantedBy=multi-user.target
EOF
sudo systemctl daemon-reload
sudo systemctl enable --now "$UNIDADE"

# 6. Só acende a variável com o runner online no GitHub.
for _ in $(seq 1 30); do
    STATUS=$(gh api "repos/$REPO/actions/runners" \
        -q ".runners[] | select(.name == \"$NOME\") | .status" 2>/dev/null || true)
    [ "$STATUS" = "online" ] && break
    sleep 2
done
if [ "${STATUS:-}" != "online" ]; then
    echo "⚠️ O runner não ficou online. Veja: sudo journalctl -u $UNIDADE -n 50" >&2
    echo "   A CI_RUNNER não foi ligada; o CI continua no GitHub." >&2
    exit 1
fi
gh variable set CI_RUNNER --body self-hosted --repo "$REPO"
echo "Runner $NOME online; o CI roda nesta máquina até 'sh scripts/runner-local.sh remover'."
