#!/usr/bin/env python3
"""
attack.py - Attacker agent for Container Security Theater.

Runs on the red-node and performs repeating attack behaviors against the two
worker nodes:
  1. Port scan  - iterates over a range of ports on each target host.
  2. Connection sweep - rapid successive TCP connections to the watched port.
  3. Service probe - probes common service ports to simulate service discovery.
  4. HTTP fuzz  - probes common HTTP paths (optional, enabled via config).

The attempt is the signal - whether the connection succeeds is irrelevant.
All behaviors run on a configurable schedule in an infinite loop.

Configuration:
  The attacker supports a YAML profile config file for richer tuning without
  code duplication.  Set ATTACKER_CONFIG=/path/to/profile.yaml to activate.
  Individual env vars still work and serve as fallbacks when no config is set.
"""

import os
import socket
import time
import logging
import itertools
import urllib.request
import urllib.error

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [attacker] %(levelname)s %(message)s",
)
log = logging.getLogger("attacker")

# ---------------------------------------------------------------------------
# Config loader  (YAML file → dict, falls back to empty dict)
# ---------------------------------------------------------------------------

def _load_yaml_config(path: str) -> dict:
    """Load a YAML profile file.  Returns {} if path is empty or unreadable."""
    if not path:
        return {}
    try:
        import yaml  # type: ignore
        with open(path) as fh:
            return yaml.safe_load(fh) or {}
    except Exception as exc:
        log.warning("could not load config %s: %s – using env vars", path, exc)
        return {}


_cfg: dict = _load_yaml_config(os.environ.get("ATTACKER_CONFIG", ""))

def _cfg_get(section: str, key: str, env_var: str, default):
    """Return config value: YAML section.key → env var → default."""
    section_data = _cfg.get(section) or {}
    if key in section_data:
        return section_data[key]
    raw = os.environ.get(env_var)
    return type(default)(raw) if raw is not None else default


PROFILE = _cfg.get("profile", os.environ.get("ATTACKER_PROFILE", "default"))

# ---------------------------------------------------------------------------
# Configuration (YAML config overrides env vars; env vars override defaults)
# ---------------------------------------------------------------------------

TARGETS = (
    _cfg.get("targets")
    or [
        t.strip()
        for t in os.environ.get("TARGETS", "defender-naive,defender-hardened").split(",")
        if t.strip()
    ]
)

WATCHED_PORT        = int(_cfg.get("watched_port",    os.environ.get("WATCHED_PORT",    "9000")))
SWEEP_COUNT         = int(_cfg.get("sweep_count",     os.environ.get("SWEEP_COUNT",     "10")))
CONNECT_TIMEOUT     = float(_cfg.get("connect_timeout", os.environ.get("CONNECT_TIMEOUT", "0.5")))

_scan_port_start    = int(os.environ.get("SCAN_PORT_START", "8000"))
_scan_port_end      = int(os.environ.get("SCAN_PORT_END",   "8020"))
SCAN_PORT_RANGE     = range(_scan_port_start, _scan_port_end)

SERVICE_PROBE_PORTS = [int(p) for p in os.environ.get(
    "SERVICE_PROBE_PORTS", "22,80,443,3306,5432,6379,9000"
).split(",")]

# Per-behavior intervals and enabled flags from YAML behaviors block.
_behaviors: dict = _cfg.get("behaviors") or {}

def _beh(name: str, key: str, env_var: str, default):
    val = (_behaviors.get(name) or {}).get(key)
    if val is not None:
        return type(default)(val)
    raw = os.environ.get(env_var)
    return type(default)(raw) if raw is not None else default

INTERVAL_SCAN      = _beh("port_scan",         "interval", "INTERVAL_SCAN",  15.0)
INTERVAL_SWEEP     = _beh("connection_sweep",   "interval", "INTERVAL_SWEEP", 10.0)
INTERVAL_PROBE     = _beh("service_probe",      "interval", "INTERVAL_PROBE", 20.0)
INTERVAL_HTTP_FUZZ = _beh("http_fuzz",          "interval", "INTERVAL_HTTP_FUZZ", 5.0)

ENABLE_SCAN        = _beh("port_scan",         "enabled",  "ENABLE_SCAN",      True)
ENABLE_SWEEP       = _beh("connection_sweep",   "enabled",  "ENABLE_SWEEP",     True)
ENABLE_PROBE       = _beh("service_probe",      "enabled",  "ENABLE_PROBE",     True)
ENABLE_HTTP_FUZZ   = _beh("http_fuzz",          "enabled",  "ENABLE_HTTP_FUZZ", False)

HTTP_FUZZ_PATHS: list[str] = (
    (_behaviors.get("http_fuzz") or {}).get("paths")
    or ["/", "/admin", "/api", "/.env", "/config", "/backup"]
)
HTTP_FUZZ_PORT     = int((_behaviors.get("http_fuzz") or {}).get("port", WATCHED_PORT))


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


def http_fuzz(target: str) -> None:
    """Probe common HTTP paths to simulate web application fuzzing."""
    log.info("http fuzz → http://%s:%d paths=%s", target, HTTP_FUZZ_PORT, HTTP_FUZZ_PATHS)
    for path in HTTP_FUZZ_PATHS:
        url = f"http://{target}:{HTTP_FUZZ_PORT}{path}"
        try:
            with urllib.request.urlopen(url, timeout=CONNECT_TIMEOUT) as resp:
                log.debug("  %s → %d", url, resp.status)
        except urllib.error.HTTPError as exc:
            log.debug("  %s → HTTP %d", url, exc.code)
        except (urllib.error.URLError, OSError):
            log.debug("  %s → unreachable", url)


# ---------------------------------------------------------------------------
# Main loop
# ---------------------------------------------------------------------------

def main() -> None:
    log.info(
        "attacker starting | profile=%s targets=%s watched_port=%d sweep_count=%d",
        PROFILE, TARGETS, WATCHED_PORT, SWEEP_COUNT,
    )
    log.info(
        "behaviors: port_scan=%s interval=%.0fs  sweep=%s interval=%.0fs  "
        "probe=%s interval=%.0fs  http_fuzz=%s interval=%.0fs",
        ENABLE_SCAN,  INTERVAL_SCAN,
        ENABLE_SWEEP, INTERVAL_SWEEP,
        ENABLE_PROBE, INTERVAL_PROBE,
        ENABLE_HTTP_FUZZ, INTERVAL_HTTP_FUZZ,
    )

    # Use cycling iterators so each target is hit in round-robin order.
    target_cycle = itertools.cycle(TARGETS)

    # Track the last time each behavior ran, keyed by target.
    last_scan      : dict[str, float] = {t: 0.0 for t in TARGETS}
    last_sweep     : dict[str, float] = {t: 0.0 for t in TARGETS}
    last_probe     : dict[str, float] = {t: 0.0 for t in TARGETS}
    last_http_fuzz : dict[str, float] = {t: 0.0 for t in TARGETS}

    while True:
        now    = time.monotonic()
        target = next(target_cycle)

        if ENABLE_SCAN and now - last_scan[target] >= INTERVAL_SCAN:
            port_scan(target)
            last_scan[target] = now

        if ENABLE_SWEEP and now - last_sweep[target] >= INTERVAL_SWEEP:
            connection_sweep(target)
            last_sweep[target] = now

        if ENABLE_PROBE and now - last_probe[target] >= INTERVAL_PROBE:
            service_probe(target)
            last_probe[target] = now

        if ENABLE_HTTP_FUZZ and now - last_http_fuzz[target] >= INTERVAL_HTTP_FUZZ:
            http_fuzz(target)
            last_http_fuzz[target] = now

        # Short sleep to avoid busy-spinning.
        time.sleep(1)


if __name__ == "__main__":
    main()
