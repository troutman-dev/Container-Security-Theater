#!/usr/bin/env python3
"""
attack.py - Attacker agent for Container Security Theater.

Runs on the red-node and performs repeating attack behaviors against the two
worker nodes:
  1. Port scan  - iterates over a range of ports on each target host.
  2. Connection sweep - rapid successive TCP connections to the watched port.
  3. Service probe - probes common service ports to simulate service discovery.

The attempt is the signal - whether the connection succeeds is irrelevant.
All behaviors run on a configurable schedule in an infinite loop.
"""

import os
import socket
import time
import logging
import itertools

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [attacker] %(levelname)s %(message)s",
)
log = logging.getLogger("attacker")

# ---------------------------------------------------------------------------
# Configuration (overridable via environment variables)
# ---------------------------------------------------------------------------

TARGETS = [
    t.strip()
    for t in os.environ.get("TARGETS", "worker-node-1,worker-node-2").split(",")
    if t.strip()
]

WATCHED_PORT       = int(os.environ.get("WATCHED_PORT", "9000"))
SCAN_PORT_RANGE    = range(
    int(os.environ.get("SCAN_PORT_START", "8000")),
    int(os.environ.get("SCAN_PORT_END",   "8020")),
)
SERVICE_PROBE_PORTS = [int(p) for p in os.environ.get(
    "SERVICE_PROBE_PORTS", "22,80,443,3306,5432,6379,9000"
).split(",")]

SWEEP_COUNT        = int(os.environ.get("SWEEP_COUNT", "10"))   # connections per sweep
CONNECT_TIMEOUT    = float(os.environ.get("CONNECT_TIMEOUT", "0.5"))   # seconds
INTERVAL_SCAN      = float(os.environ.get("INTERVAL_SCAN", "15"))      # seconds between scan rounds
INTERVAL_SWEEP     = float(os.environ.get("INTERVAL_SWEEP", "10"))     # seconds between sweeps
INTERVAL_PROBE     = float(os.environ.get("INTERVAL_PROBE", "20"))     # seconds between service probes


# ---------------------------------------------------------------------------
# Attack primitives
# ---------------------------------------------------------------------------

def _tcp_connect(host: str, port: int) -> bool:
    """Attempt a single TCP connection.  Returns True if the port accepted."""
    try:
        with socket.create_connection((host, port), timeout=CONNECT_TIMEOUT):
            return True
    except (ConnectionRefusedError, TimeoutError, OSError):
        return False


def port_scan(target: str) -> None:
    """Iterate over SCAN_PORT_RANGE and attempt a connection on each port."""
    log.info("port scan → %s ports %d-%d", target, SCAN_PORT_RANGE.start, SCAN_PORT_RANGE.stop - 1)
    for port in SCAN_PORT_RANGE:
        result = _tcp_connect(target, port)
        log.debug("  %s:%d → %s", target, port, "open" if result else "closed/filtered")


def connection_sweep(target: str) -> None:
    """Make SWEEP_COUNT rapid successive TCP connections to the watched port."""
    log.info("connection sweep → %s:%d (%d attempts)", target, WATCHED_PORT, SWEEP_COUNT)
    for i in range(SWEEP_COUNT):
        _tcp_connect(target, WATCHED_PORT)
        log.debug("  sweep %d/%d → %s:%d", i + 1, SWEEP_COUNT, target, WATCHED_PORT)


def service_probe(target: str) -> None:
    """Probe well-known service ports to simulate service-discovery scanning."""
    log.info("service probe → %s ports %s", target, SERVICE_PROBE_PORTS)
    for port in SERVICE_PROBE_PORTS:
        result = _tcp_connect(target, port)
        log.debug("  %s:%d → %s", target, port, "open" if result else "closed/filtered")


# ---------------------------------------------------------------------------
# Main loop
# ---------------------------------------------------------------------------

def main() -> None:
    log.info(
        "attacker starting | targets=%s watched_port=%d sweep_count=%d",
        TARGETS, WATCHED_PORT, SWEEP_COUNT,
    )

    # Use cycling iterators so each target is hit in round-robin order.
    target_cycle = itertools.cycle(TARGETS)

    # Track the last time each behavior ran, keyed by (behavior, target).
    last_scan  : dict[str, float] = {t: 0.0 for t in TARGETS}
    last_sweep : dict[str, float] = {t: 0.0 for t in TARGETS}
    last_probe : dict[str, float] = {t: 0.0 for t in TARGETS}

    while True:
        now    = time.monotonic()
        target = next(target_cycle)

        if now - last_scan[target] >= INTERVAL_SCAN:
            port_scan(target)
            last_scan[target] = now

        if now - last_sweep[target] >= INTERVAL_SWEEP:
            connection_sweep(target)
            last_sweep[target] = now

        if now - last_probe[target] >= INTERVAL_PROBE:
            service_probe(target)
            last_probe[target] = now

        # Short sleep to avoid busy-spinning.
        time.sleep(1)


if __name__ == "__main__":
    main()
