#!/usr/bin/env bash
set -euo pipefail

REFRESH_SECONDS="${REFRESH_SECONDS:-15}"

GREEN='\033[0;32m'
YELLOW='\033[1;33m'
NC='\033[0m'

# ── helpers ───────────────────────────────────────────────────────────────────

deployment_health() {
    kubectl get deployments \
      -o custom-columns=NAME:.metadata.name,READY:.status.readyReplicas,DESIRED:.status.replicas \
      --no-headers 2>/dev/null \
    | awk '
        BEGIN { total=0; healthy=0 }
        {
            total++
            ready=($2=="<none>"?0:$2)
            desired=($3=="<none>"?0:$3)
            if (ready==desired && desired>0) healthy++
            printf("  %-24s %s/%s\n", $1, ready, desired)
        }
        END { printf("__SUMMARY__ %d %d\n", healthy, total) }
    '
}

render_metrics() {
    local alerts_json attacker_map users_log alerts_file attacker_file users_file
    # Use localhost:8080 – the port-forward in the "Port Forward" tab bridges
    # the host to the in-cluster orchestrator service.
    alerts_json="$(curl -fsS http://localhost:8080/alerts 2>/dev/null || echo '[]')"
    attacker_map="$(kubectl get pods -o custom-columns=NAME:.metadata.name,IP:.status.podIP --no-headers 2>/dev/null | awk '/^attacker/ {print $1","$2}')"
    users_log="$(kubectl logs deployment/users --tail=1000 2>/dev/null || true)"

    alerts_file="$(mktemp /tmp/cst-alerts-XXXXXX.json)"
    attacker_file="$(mktemp /tmp/cst-attackers-XXXXXX.txt)"
    users_file="$(mktemp /tmp/cst-users-XXXXXX.log)"
    printf '%s' "$alerts_json" > "$alerts_file"
    printf '%s' "$attacker_map" > "$attacker_file"
    printf '%s' "$users_log" > "$users_file"

    ALERTS_FILE="$alerts_file" ATTACKER_FILE="$attacker_file" USERS_FILE="$users_file" \
    python3 - <<'PY'
import json, os, re
from collections import defaultdict

alerts_path = os.environ.get("ALERTS_FILE", "")
attacker_path = os.environ.get("ATTACKER_FILE", "")
users_path = os.environ.get("USERS_FILE", "")

try:
    with open(alerts_path, "r", encoding="utf-8") as f:
        alerts = json.load(f)
except Exception:
    alerts = []

try:
    with open(attacker_path, "r", encoding="utf-8") as f:
        attacker_raw = f.read()
except Exception:
    attacker_raw = ""

try:
    with open(users_path, "r", encoding="utf-8") as f:
        users_log = f.read()
except Exception:
    users_log = ""

ip_to_name = {}
for line in attacker_raw.splitlines():
    if "," in line:
        name, ip = line.split(",", 1)
        ip_to_name[ip.strip()] = name.strip()

crit   = {"naive": 0, "hardened": 0}
unblk  = {"naive": 0, "hardened": 0}
success_by_attacker = defaultdict(int)
by_family = defaultdict(int)

for a in alerts:
    mode    = a.get("defender_mode", "")
    sev     = a.get("severity", "")
    blocked = bool(a.get("blocked", False))
    src     = a.get("source_ip", "")
    family  = a.get("event_family", "unknown")
    by_family[family] += 1
    if mode in crit and sev == "CRITICAL":
        crit[mode] += 1
        if not blocked:
            unblk[mode] += 1
    if not blocked and src:
        label = ip_to_name.get(src, f"unknown:{src}")
        success_by_attacker[label] += 1

naive_missed    = len(re.findall(r"GET\s+http://defender-naive:\S+\s+->\s+(?:no response|5\d\d)", users_log))
hardened_missed = len(re.findall(r"GET\s+http://defender-hardened:\S+\s+->\s+(?:no response|5\d\d)", users_log))
reg_failures    = len(re.findall(r"could not register with orchestrator", users_log))

print(f"NAIVE_CRIT        {crit['naive']}")
print(f"HARD_CRIT         {crit['hardened']}")
print(f"NAIVE_UNBLK       {unblk['naive']}")
print(f"HARD_UNBLK        {unblk['hardened']}")
for k in sorted(success_by_attacker):
    print(f"ATT_SUCCESS       {k}  {success_by_attacker[k]}")
print(f"USERS_MISS_NAIVE  {naive_missed}")
print(f"USERS_MISS_HARD   {hardened_missed}")
print(f"REG_FAILURES      {reg_failures}")
for fam in ("network", "process", "file"):
    print(f"FAMILY            {fam}  {by_family.get(fam, 0)}")
PY

    rm -f "$alerts_file" "$attacker_file" "$users_file"
}

# ── main loop ─────────────────────────────────────────────────────────────────

while true; do
    # ── compute everything while old content is still visible ──────────
    DEPLOY_RAW="$(deployment_health || true)"
    DEPLOY_ROWS="$(echo "$DEPLOY_RAW" | grep -v '^__SUMMARY__')"
    HEALTHY="$(echo "$DEPLOY_RAW"  | awk '/^__SUMMARY__/{print $2}')"
    TOTAL="$(echo "$DEPLOY_RAW"    | awk '/^__SUMMARY__/{print $3}')"

    METRICS="$(render_metrics 2>/dev/null || true)"

    N_CRIT="$(echo    "$METRICS" | awk '/^NAIVE_CRIT/{print $2}')"
    H_CRIT="$(echo    "$METRICS" | awk '/^HARD_CRIT/{print $2}')"
    N_UNBLK="$(echo   "$METRICS" | awk '/^NAIVE_UNBLK/{print $2}')"
    H_UNBLK="$(echo   "$METRICS" | awk '/^HARD_UNBLK/{print $2}')"
    ATT_ROWS="$(echo  "$METRICS" | awk '/^ATT_SUCCESS/{printf "  %-36s %s\n",$2,$3}')"
    MISS_N="$(echo    "$METRICS" | awk '/^USERS_MISS_NAIVE/{print $2}')"
    MISS_H="$(echo    "$METRICS" | awk '/^USERS_MISS_HARD/{print $2}')"
    REG_F="$(echo     "$METRICS" | awk '/^REG_FAILURES/{print $2}')"
    FAM_NET="$(echo   "$METRICS" | awk '/^FAMILY\s+network/{print $3}')"
    FAM_PROC="$(echo  "$METRICS" | awk '/^FAMILY\s+process/{print $3}')"
    FAM_FILE="$(echo  "$METRICS" | awk '/^FAMILY\s+file/{print $3}')"

    if [[ "${HEALTHY:-0}" == "${TOTAL:-0}" && -n "${TOTAL:-}" && "${TOTAL:-0}" != "0" ]]; then
        STATUS_LINE="$(printf "${GREEN}All deployments healthy: ${HEALTHY}/${TOTAL}${NC}")"
    else
        STATUS_LINE="$(printf "${YELLOW}Deployments healthy: ${HEALTHY:-?}/${TOTAL:-?}${NC}")"
    fi

    # ── atomically clear and print ─────────────────────────────────────
    clear
    echo "Container Security Theater :: System at a Glance"
    echo "$(date '+%Y-%m-%d %H:%M:%S')   next refresh in ${REFRESH_SECONDS}s"
    echo ""

    echo "[Deployment Readiness]"
    echo "$DEPLOY_ROWS"
    echo -e "$STATUS_LINE"
    echo ""

    echo "[Security Metrics]"
    echo "  defender-naive    critical=${N_CRIT:-0}  unblocked=${N_UNBLK:-0}"
    echo "  defender-hardened critical=${H_CRIT:-0}  unblocked=${H_UNBLK:-0}"
    echo ""

    echo "[Events by Family]"
    echo "  network  ${FAM_NET:-0}"
    echo "  process  ${FAM_PROC:-0}"
    echo "  file     ${FAM_FILE:-0}"
    echo ""

    echo "[Successful Attacks by Attacker]"
    if [[ -n "${ATT_ROWS:-}" ]]; then
        echo "$ATT_ROWS"
    else
        echo "  none yet"
    fi
    echo ""

    echo "[User Missed Connections]"
    echo "  defender-naive    ${MISS_N:-0}"
    echo "  defender-hardened ${MISS_H:-0}"
    echo "  register_failures ${REG_F:-0}"

    sleep "$REFRESH_SECONDS"
done
