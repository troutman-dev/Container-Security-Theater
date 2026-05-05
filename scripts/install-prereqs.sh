#!/usr/bin/env bash
# install-prereqs.sh – Check and install prerequisites for Container Security Theater.
#
# Tools installed / verified:
#   kind     – Kubernetes in Docker (v0.23.0 if missing)
#   kubectl  – Kubernetes CLI (latest stable if missing)
#   zellij   – terminal dashboard used by run.sh (latest release if missing)
#
# Docker is a user-side prerequisite – install Docker Desktop (or the Linux
# Docker engine) before running this script.
#
# Rust / Python are not required on the host; the Dockerfiles handle them.
# Run this script once, then use scripts/run.sh to deploy the stack.

set -euo pipefail

# ── colours ──────────────────────────────────────────────────────────────────
RED='\033[0;31m'; GREEN='\033[0;32m'; YELLOW='\033[1;33m'
CYAN='\033[0;36m'; BOLD='\033[1m'; NC='\033[0m'
ok()   { echo -e "${GREEN}  ✓${NC}  $*"; }
info() { echo -e "${CYAN}  →${NC}  $*"; }
warn() { echo -e "${YELLOW}  !${NC}  $*"; }
err()  { echo -e "${RED}  ✗${NC}  $*" >&2; exit 1; }

# ── helpers ───────────────────────────────────────────────────────────────────
detect_arch() {
    case "$(uname -m)" in
        x86_64)  echo "amd64" ;;
        aarch64) echo "arm64" ;;
        *)       err "Unsupported architecture: $(uname -m)" ;;
    esac
}

require_sudo() {
    if [[ $EUID -ne 0 ]] && ! sudo -n true 2>/dev/null; then
        warn "Some installations require sudo. You may be prompted for your password."
    fi
}

apt_install() {
    sudo apt-get update -qq
    sudo apt-get install -y --no-install-recommends "$@"
}

# ── banner ────────────────────────────────────────────────────────────────────
echo ""
echo -e "${BOLD}Container Security Theater – Prerequisite Installer${NC}"
echo    "────────────────────────────────────────────────────"
echo ""

require_sudo

# ── 1. docker (check only) ───────────────────────────────────────────────────
echo -e "${BOLD}[1/4] Docker${NC}"
if docker info &>/dev/null 2>&1; then
    ok "docker $(docker --version | awk '{print $3}' | tr -d ',')"
else
    err "Docker daemon is not reachable. Install Docker Desktop or the Linux Docker engine, then re-run this script."
fi
echo ""

# ── 2. kind ───────────────────────────────────────────────────────────────────
KIND_VERSION="v0.23.0"
echo -e "${BOLD}[2/4] kind${NC}"
if command -v kind &>/dev/null; then
    ok "$(kind --version)"
else
    ARCH=$(detect_arch)
    info "Installing kind ${KIND_VERSION} (linux/${ARCH}) ..."
    curl -fsSLo /tmp/kind \
        "https://kind.sigs.k8s.io/dl/${KIND_VERSION}/kind-linux-${ARCH}"
    chmod +x /tmp/kind
    sudo mv /tmp/kind /usr/local/bin/kind
    ok "kind ${KIND_VERSION} installed → /usr/local/bin/kind"
fi
echo ""

# ── 3. kubectl ────────────────────────────────────────────────────────────────
echo -e "${BOLD}[3/4] kubectl${NC}"
if command -v kubectl &>/dev/null; then
    ok "$(kubectl version --client --short 2>/dev/null | head -1 \
          || kubectl version --client 2>/dev/null | head -1)"
else
    ARCH=$(detect_arch)
    info "Fetching latest stable kubectl version ..."
    KUBECTL_VERSION=$(curl -fsSL https://dl.k8s.io/release/stable.txt)
    info "Installing kubectl ${KUBECTL_VERSION} (linux/${ARCH}) ..."
    curl -fsSLo /tmp/kubectl \
        "https://dl.k8s.io/release/${KUBECTL_VERSION}/bin/linux/${ARCH}/kubectl"
    chmod +x /tmp/kubectl
    sudo mv /tmp/kubectl /usr/local/bin/kubectl
    ok "kubectl ${KUBECTL_VERSION} installed → /usr/local/bin/kubectl"
fi
echo ""

# ── 4. zellij ───────────────────────────────────────────────────────────────────
echo -e "${BOLD}[4/4] zellij${NC}"
if command -v zellij &>/dev/null; then
    ok "$(zellij --version)"
else
    ZELLIJ_ARCH=$(uname -m)   # x86_64 or aarch64 – matches Zellij release naming
    info "Fetching latest Zellij version ..."
    ZELLIJ_VERSION=$(curl -fsSL \
        "https://api.github.com/repos/zellij-org/zellij/releases/latest" \
        2>/dev/null | grep '"tag_name"' | head -1 | cut -d'"' -f4)
    [[ -n "$ZELLIJ_VERSION" ]] \
        || err "Could not determine latest Zellij version. Check your internet connection."
    info "Installing Zellij ${ZELLIJ_VERSION} (linux/${ZELLIJ_ARCH}) ..."
    curl -fsSLo /tmp/zellij.tar.gz \
        "https://github.com/zellij-org/zellij/releases/download/${ZELLIJ_VERSION}/zellij-${ZELLIJ_ARCH}-unknown-linux-musl.tar.gz"
    tar -xzf /tmp/zellij.tar.gz -C /tmp zellij
    chmod +x /tmp/zellij
    sudo mv /tmp/zellij /usr/local/bin/zellij
    rm -f /tmp/zellij.tar.gz
    ok "Zellij ${ZELLIJ_VERSION} installed → /usr/local/bin/zellij"
fi
echo ""

# ── summary ───────────────────────────────────────────────────────────────────
echo -e "${BOLD}────────────────────────────────────────────────────${NC}"
echo -e "${GREEN}${BOLD}All prerequisites satisfied.${NC}"
echo ""
echo "Next step:"
echo -e "  ${CYAN}bash scripts/run.sh${NC}"
echo ""
