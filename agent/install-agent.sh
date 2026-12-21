#!/usr/bin/env bash
set -euo pipefail

INSTALL_DIR="${VELINDEPLOY_AGENT_DIR:-/opt/velin-deploy-agent}"
SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
SOURCE_DIR="$(cd "$SCRIPT_DIR/.." && pwd)"

echo "VelinDeploy Agent → ${INSTALL_DIR}"

mkdir -p "$INSTALL_DIR" /etc/velin-deploy
rsync -a --exclude '.venv' --exclude '__pycache__' \
  "$SOURCE_DIR/agent/" "$INSTALL_DIR/"
rsync -a "$SOURCE_DIR/bin/" "$INSTALL_DIR/bin/" 2>/dev/null || cp "$SOURCE_DIR/bin/velin-deploy" "$INSTALL_DIR/bin/"

if [[ ! -f /etc/velin-deploy/agent.env ]]; then
  cat > /etc/velin-deploy/agent.env <<EOF
VELINDEPLOY_LICENSE_KEY=
VELINDEPLOY_PORTAL_URL=
VELINDEPLOY_BIN=${SOURCE_DIR}/bin/velin-deploy
VELINDEPLOY_PROJECTS_MAP=/etc/velin-deploy/agent-projects.json
EOF
  echo "Created /etc/velin-deploy/agent.env — set VELINDEPLOY_LICENSE_KEY"
fi

if [[ ! -f /etc/velin-deploy/agent-projects.json ]]; then
  echo '{}' > /etc/velin-deploy/agent-projects.json
fi

python3 -m venv "$SOURCE_DIR/.venv" 2>/dev/null || true
"$SOURCE_DIR/.venv/bin/pip" install -q -e "$SOURCE_DIR" 2>/dev/null || true

cp "$SCRIPT_DIR/velin-deploy-agent.service" /etc/systemd/system/ 2>/dev/null || \
  sudo cp "$SCRIPT_DIR/velin-deploy-agent.service" /etc/systemd/system/

systemctl daemon-reload 2>/dev/null || sudo systemctl daemon-reload
systemctl enable velin-deploy-agent 2>/dev/null || sudo systemctl enable velin-deploy-agent
systemctl restart velin-deploy-agent 2>/dev/null || sudo systemctl restart velin-deploy-agent

echo "VelinDeploy Agent installiert. Lizenz in /etc/velin-deploy/agent.env setzen."
