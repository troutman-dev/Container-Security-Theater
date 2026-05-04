#!/usr/bin/env bash
# color-log.sh – Stream kubectl logs with role-based timestamp coloring.
# Usage: bash color-log.sh <component-name> <kubectl-target>
# Example: bash color-log.sh defender-naive deploy/defender-naive
set -euo pipefail

COMPONENT="${1:?Usage: color-log.sh <component> <kubectl-target>}"
TARGET="${2:?Usage: color-log.sh <component> <kubectl-target>}"

case "$COMPONENT" in
    defender*)    C=$(printf '\033[0;36m') ;;   # cyan
    attacker*)    C=$(printf '\033[0;31m') ;;   # red
    users)        C=$(printf '\033[0;32m') ;;   # green
    *)            C=$(printf '\033[1;33m') ;;   # bold yellow (orchestrator + fallback)
esac
R=$(printf '\033[0m')

# Matches ISO timestamps  (Rust:   2026-05-02T02:40:48.123456Z)
# and Python timestamps   (Python: 2026-05-02 02:40:48,123)
# Colors only the timestamp, leaving the rest of the line unstyled.
# stdbuf is optional – if absent, output is still correct, just slightly more buffered.
ESC=$(printf '\033')
_STRIP_LEADING_ANSI=":a;s/^${ESC}\\[[0-9;]*m//;ta"
_SED_CMD="s/^\([0-9]\{4\}-[0-9]\{2\}-[0-9]\{2\}[T ][0-9][0-9]:[0-9][0-9]:[0-9][0-9][.,0-9+:Z-]*\)/${C}\1${R}/"
if command -v stdbuf &>/dev/null; then
    kubectl logs -f "$TARGET" | stdbuf -oL sed -u "$_STRIP_LEADING_ANSI" | sed -u "$_SED_CMD"
else
    kubectl logs -f "$TARGET" | sed -u "$_STRIP_LEADING_ANSI" | sed -u "$_SED_CMD"
fi
