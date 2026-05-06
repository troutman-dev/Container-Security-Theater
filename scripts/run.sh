#!/usr/bin/env bash
# run.sh – Build, deploy, and monitor the Container Security Theater stack.
#
# Usage:
#   bash scripts/run.sh             # Normal deploy + open dashboard
#   bash scripts/run.sh --reset     # Tear down existing cluster, then redeploy
#   bash scripts/run.sh --teardown  # Delete cluster and kill Zellij session, then exit
#
# The dashboard opens a Zellij session named "cst" with six tabs:
#   Tab 1 "Overview"      – stable metrics board + orchestrator event stream
#   Tab 2 "Raw Logs"      – all 8 deployments in a 2×4 grid
#   Tab 3 "Defenders"     – defender-naive | defender-hardened side-by-side
#   Tab 4 "Users"         – users traffic stream
#   Tab 5 "Attackers"     – noisy / stealth / http-fuzz attacker streams
#   Tab 6 "Port Forward"  – keeps REST API alive at http://localhost:8080
#
# Keybindings (custom):
#   Ctrl+\                      – quit Zellij
#   Alt+Q                       – quit Zellij (fallback)
#   Alt+H / Alt+L               – move focus left / right (wraps across tabs)
#   Alt+J / Alt+K               – move focus down / up
#   Ctrl+S                      – enter scroll mode
#   Ctrl+S or Esc (scroll mode) – return to normal mode
#   Mouse drag                  – select text; right-click → paste

set -euo pipefail

CLUSTER_NAME="cst"
SESSION="cst"
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO_ROOT="$(cd "$SCRIPT_DIR/.." && pwd)"

# ── colours ───────────────────────────────────────────────────────────────────
RED='\033[0;31m'; GREEN='\033[0;32m'; YELLOW='\033[1;33m'
CYAN='\033[0;36m'; BOLD='\033[1m'; NC='\033[0m'
info()  { echo -e "${GREEN}  →${NC}  $*"; }
step()  { echo -e "${CYAN}${BOLD}  ▶${NC}  $*"; }
warn()  { echo -e "${YELLOW}  !${NC}  $*"; }
err()   { echo -e "${RED}  ✗${NC}  $*" >&2; exit 1; }
ok()    { echo -e "${GREEN}  ✓${NC}  $*"; }

# ── argument parsing ──────────────────────────────────────────────────────────
TEARDOWN=false
RESET=false
for arg in "$@"; do
    case "$arg" in
        --teardown) TEARDOWN=true ;;
        --reset)    RESET=true ;;
        --help|-h)
            sed -n '2,25p' "$0" | sed 's/^# \{0,1\}//'
            exit 0 ;;
        *) err "Unknown argument: $arg  (try --help)" ;;
    esac
done

# ── teardown path ─────────────────────────────────────────────────────────────
if $TEARDOWN; then
    echo ""
    echo -e "${BOLD}Container Security Theater – Teardown${NC}"
    echo "──────────────────────────────────────"
    echo ""
    step "Deleting kind cluster '${CLUSTER_NAME}' ..."
    if kind get clusters 2>/dev/null | grep -q "^${CLUSTER_NAME}$"; then
        kind delete cluster --name "$CLUSTER_NAME"
        ok "Cluster deleted."
    else
        warn "Cluster '${CLUSTER_NAME}' not found, skipping."
    fi
    step "Killing Zellij sessions ..."
    zellij kill-all-sessions >/dev/null 2>&1 \
        && ok "Sessions killed." \
        || warn "No active sessions found, skipping."
    echo ""
    ok "Teardown complete."
    echo ""
    exit 0
fi

# ── prerequisite check ────────────────────────────────────────────────────────
for cmd in docker kind kubectl zellij; do
    command -v "$cmd" &>/dev/null \
        || err "'${cmd}' not found. Run scripts/install-prereqs.sh first."
done

docker info &>/dev/null 2>&1 \
    || err "Docker daemon is not reachable. Start Docker Desktop or the Docker service."

# ── banner ────────────────────────────────────────────────────────────────────
echo ""
echo -e "${BOLD}Container Security Theater – Deploy & Monitor${NC}"
echo "───────────────────────────────────────────────"
echo ""

cd "$REPO_ROOT"

# ── reset: delete existing cluster ───────────────────────────────────────────
if $RESET; then
    warn "--reset: deleting existing cluster '${CLUSTER_NAME}' ..."
    kind delete cluster --name "$CLUSTER_NAME" 2>/dev/null || true
    echo ""
fi

# ── 1. Create cluster ─────────────────────────────────────────────────────────
step "1/5  Cluster"
if kind get clusters 2>/dev/null | grep -q "^${CLUSTER_NAME}$"; then
    warn "Cluster '${CLUSTER_NAME}' already exists.  Use --reset to recreate it."
else
    info "Creating kind cluster '${CLUSTER_NAME}' ..."
    kind create cluster --config k8s/kind-config.yaml --name "$CLUSTER_NAME"
    ok "Cluster ready."
fi
echo ""

# ── 2. Build images ───────────────────────────────────────────────────────────
step "2/5  Building Docker images"
info "Building defender:latest ..."
docker build -t defender:latest -f defender/Dockerfile .
info "Building attacker:latest ..."
docker build -t attacker:latest     attacker/
info "Building orchestrator:latest ..."
docker build -t orchestrator:latest -f orchestrator/Dockerfile .
info "Building users:latest ..."
docker build -t users:latest        users/
info "Building host-sensor:latest ..."
docker build -t host-sensor:latest -f host-sensor/Dockerfile .
ok "All images built."
echo ""

# ── 3. Load images into kind ──────────────────────────────────────────────────
step "3/5  Loading images into kind"
kind load docker-image defender:latest     --name "$CLUSTER_NAME"
kind load docker-image attacker:latest     --name "$CLUSTER_NAME"
kind load docker-image orchestrator:latest --name "$CLUSTER_NAME"
kind load docker-image users:latest        --name "$CLUSTER_NAME"
kind load docker-image host-sensor:latest  --name "$CLUSTER_NAME"
ok "Images loaded."
echo ""

# ── 4. Apply manifests ────────────────────────────────────────────────────────
step "4/5  Deploying to Kubernetes"
kubectl apply -f k8s/orchestrator-deployment.yaml
kubectl apply -f k8s/defender-naive-deployment.yaml
kubectl apply -f k8s/defender-hardened-deployment.yaml
kubectl apply -f k8s/attacker-deployment.yaml
kubectl apply -f k8s/attacker-profiles.yaml
kubectl apply -f k8s/users-deployment.yaml
kubectl apply -f k8s/host-sensor-deployment.yaml
ok "Manifests applied."
echo ""

# ── 5. Wait for rollouts ──────────────────────────────────────────────────────
step "5/5  Waiting for rollouts (timeout 2 min each)"
kubectl rollout status deployment/orchestrator      --timeout=120s
kubectl rollout status deployment/defender-naive    --timeout=120s
kubectl rollout status deployment/defender-hardened --timeout=120s
kubectl rollout status deployment/attacker          --timeout=120s
kubectl rollout status deployment/attacker-noisy    --timeout=120s
kubectl rollout status deployment/attacker-stealth  --timeout=120s
kubectl rollout status deployment/attacker-http-fuzz --timeout=120s
kubectl rollout status deployment/users             --timeout=120s
kubectl rollout status deployment/host-sensor       --timeout=120s
ok "All deployments ready."
echo ""

# ── Summary ───────────────────────────────────────────────────────────────────
echo -e "${BOLD}REST API endpoints (available once the port-forward starts):${NC}"
echo "  http://localhost:8080/alerts"
echo "  http://localhost:8080/incidents"
echo "  http://localhost:8080/report"
echo "  http://localhost:8080/healthz"
echo ""
echo -e "${BOLD}Launching Zellij dashboard …${NC}"
echo "  Ctrl+\\              → quit"
echo "  Alt+Q               → quit (fallback)"
echo "  Alt+H / Alt+L       → move focus left / right (wraps across tabs)"
echo "  Alt+J / Alt+K       → move focus down / up"
echo "  Ctrl+S              → enter scroll mode"
echo "  Ctrl+S or Esc       → exit scroll mode"
echo "  Mouse drag          → select text;  right-click → paste"
echo ""

# ── Launch Zellij dashboard ───────────────────────────────────────────────────
# Kill any leftover sessions from a previous run.
zellij kill-all-sessions >/dev/null 2>&1 || true
# Delete stale/dead named session so a rerun never trips on resurrection state.
zellij delete-session "$SESSION" >/dev/null 2>&1 || true

# Inject absolute SCRIPT_DIR into the layout template so pane commands resolve
# correctly regardless of cwd when Zellij spawns them.
LAYOUT_TMP="$(mktemp /tmp/cst-dashboard-XXXXXX.kdl)"
sed "s|__SCRIPT_DIR__|${SCRIPT_DIR}|g" "$SCRIPT_DIR/dashboard.kdl" > "$LAYOUT_TMP"
cleanup_dashboard() {
    rm -f "$LAYOUT_TMP"
    # Delete the named dashboard session when this script exits so dead
    # resurrectable sessions do not block future runs.
    zellij delete-session "$SESSION" >/dev/null 2>&1 || true
}
trap cleanup_dashboard EXIT INT TERM

zellij \
    --config "$SCRIPT_DIR/zellij-config.kdl" \
    --session "$SESSION" \
    --new-session-with-layout "$LAYOUT_TMP"
