#!/usr/bin/env python3
"""
traffic.py - "Users" (green team) workload generator for Container Security Theater.

Simulates realistic baseline user traffic against the defender services.
This enables false-positive measurement: if the defenders raise alerts
attributed to user-source IPs, those count as false positives in /report.

Behavior:
  - Periodic HTTP GET requests to the watched port on each defender service.
  - Registers the pod's own IP with the orchestrator so alerts from this IP
    can be tagged as false positives in the orchestrator's /report endpoint.

Configuration (environment variables):
  TARGETS          Comma-separated defender hostnames  (default: defender-naive,defender-hardened)
  WATCHED_PORT     Port to send HTTP requests to        (default: 9000)
  REQUEST_INTERVAL Seconds between request rounds       (default: 8)
  CONNECT_TIMEOUT  Seconds per request timeout          (default: 2.0)
  ORCHESTRATOR_URL Orchestrator base URL                (default: http://orchestrator:8080)
"""

import os
import json
import socket
import time
import logging
import urllib.request
import urllib.error
import urllib.parse
import itertools

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [users] %(levelname)s %(message)s",
)
log = logging.getLogger("users")

# ---------------------------------------------------------------------------
# Configuration
# ---------------------------------------------------------------------------

TARGETS = [
    t.strip()
    for t in os.environ.get("TARGETS", "defender-naive,defender-hardened").split(",")
    if t.strip()
]
WATCHED_PORT      = int(os.environ.get("WATCHED_PORT",      "9000"))
REQUEST_INTERVAL  = float(os.environ.get("REQUEST_INTERVAL", "8"))
CONNECT_TIMEOUT   = float(os.environ.get("CONNECT_TIMEOUT",  "2.0"))
ORCHESTRATOR_URL  = os.environ.get("ORCHESTRATOR_URL", "http://orchestrator:8080")

# Paths that a typical user might request.
USER_PATHS = ["/", "/healthz", "/status", "/api"]


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _my_ip() -> str:
    """Return this pod's IP via the Kubernetes Downward API (POD_IP env var).

    POD_IP is injected by the Deployment manifest using fieldRef: status.podIP
    and is always set in-cluster.  If somehow absent, log a warning so the
    operator knows false-positive registration will not work.
    """
    pod_ip = os.environ.get("POD_IP", "").strip()
    if not pod_ip:
        logging.warning(
            "POD_IP env var is not set — false-positive registration will be skipped. "
            "Ensure the Deployment manifest includes the Downward API fieldRef for status.podIP."
        )
        return "unknown"
    return pod_ip


def _http_get(url: str) -> int | None:
    """Perform an HTTP GET.

    Returns:
      - HTTP status code when a valid HTTP response is received
      - 0 when the target is TCP-reachable but does not speak HTTP
      - None when the target is unreachable at the TCP layer
    """
    try:
        req = urllib.request.Request(url, headers={"User-Agent": "cst-users/1.0"})
        with urllib.request.urlopen(req, timeout=CONNECT_TIMEOUT) as resp:
            return resp.status
    except urllib.error.HTTPError as exc:
        return exc.code
    except (urllib.error.URLError, OSError):
        # Defenders listen on raw TCP and may close immediately instead of
        # returning an HTTP response. Distinguish "reachable but non-HTTP"
        # from true network failure.
        parsed = urllib.parse.urlparse(url)
        host = parsed.hostname
        port = parsed.port or 80
        if not host:
            return None
        try:
            with socket.create_connection((host, port), timeout=CONNECT_TIMEOUT):
                return 0
        except OSError:
            return None


def _register_with_orchestrator(ip: str, max_retries: int = 15) -> None:
    """
    POST our IP to the orchestrator so alerts from this IP are marked as
    false positives rather than true attacker alerts.
    Retries with exponential back-off so a slow orchestrator startup does not
    permanently prevent registration.
    """
    if ip == "unknown":
        log.warning("skipping user IP registration: pod IP unknown")
        return

    url  = f"{ORCHESTRATOR_URL}/register-user-ip"
    body = json.dumps({"ip": ip}).encode()
    for attempt in range(1, max_retries + 1):
        req = urllib.request.Request(
            url, data=body, method="POST",
            headers={"Content-Type": "application/json"},
        )
        try:
            with urllib.request.urlopen(req, timeout=5) as resp:
                log.info("registered with orchestrator as user IP=%s (HTTP %d)", ip, resp.status)
                return
        except Exception as exc:
            delay = min(5 * attempt, 60)
            log.warning(
                "could not register with orchestrator (attempt %d/%d): %s – retrying in %ds",
                attempt, max_retries, exc, delay,
            )
            time.sleep(delay)
    log.error("gave up registering with orchestrator after %d attempts", max_retries)


# ---------------------------------------------------------------------------
# Main loop
# ---------------------------------------------------------------------------

def main() -> None:
    my_ip = _my_ip()
    log.info(
        "users traffic generator starting | ip=%s targets=%s port=%d interval=%.0fs",
        my_ip, TARGETS, WATCHED_PORT, REQUEST_INTERVAL,
    )

    # Register with orchestrator so our traffic can be identified.
    _register_with_orchestrator(my_ip)

    target_cycle = itertools.cycle(TARGETS)
    last_request: dict[str, float] = {t: 0.0 for t in TARGETS}

    while True:
        now    = time.monotonic()
        target = next(target_cycle)

        if now - last_request[target] >= REQUEST_INTERVAL:
            for path in USER_PATHS:
                url    = f"http://{target}:{WATCHED_PORT}{path}"
                status = _http_get(url)
                if status is None:
                    log.warning("GET %s -> no response", url)
                elif status == 0:
                    log.info("GET %s -> tcp reachable (non-http service)", url)
                elif status >= 500:
                    log.warning("GET %s -> %d", url, status)
                else:
                    log.info("GET %s -> %d", url, status)
            last_request[target] = now

        time.sleep(1)


if __name__ == "__main__":
    main()
