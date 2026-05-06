#!/usr/bin/env python3
"""
main.py - Orchestrator for Container Security Theater.

Responsibilities:
  1. Receive the gRPC alert stream from both defenders (TelemetryService).
  2. Tag every alert with its source defender type (naive vs hardened).
  3. Correlate alerts: same source IP on multiple nodes within a time window
     is flagged as a cross-node incident.
  4. Expose a REST API:
       GET /alerts    - raw alert stream from both defenders
       GET /incidents - correlated cross-node incidents
       GET /report    - side-by-side efficacy comparison (+ false positive stats)
       POST /register-user-ip - register a "users" pod IP for FP tracking

Run:
    python3 main.py [--grpc-port 50051] [--http-port 8080]
                    [--correlation-window 30]
"""

import os
import time
import threading
import logging
import argparse
import json
from collections import defaultdict
from concurrent import futures

import grpc
from flask import Flask, jsonify, request as flask_request

# ---------------------------------------------------------------------------
# Protobuf / gRPC generated stubs (generated at image build time via
# grpc_tools.protoc; see Dockerfile).
# ---------------------------------------------------------------------------
import telemetry_pb2
import telemetry_pb2_grpc

# ---------------------------------------------------------------------------
# Logging
# ---------------------------------------------------------------------------
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [orchestrator] %(levelname)s %(message)s",
)
log = logging.getLogger("orchestrator")

# ---------------------------------------------------------------------------
# Shared state (protected by a lock)
# ---------------------------------------------------------------------------
_lock      = threading.Lock()
_alerts    : list[dict] = []
_incidents : list[dict] = []
_user_ips  : set[str]   = set()   # IPs registered by "users" pods (green team)

# ---------------------------------------------------------------------------
# gRPC server implementation
# ---------------------------------------------------------------------------

SEVERITY_NAMES = {0: "INFO", 1: "LOW", 2: "MEDIUM", 3: "HIGH", 4: "CRITICAL"}
BEHAVIOR_NAMES = {
    0: "UNKNOWN", 1: "PORT_SCAN", 2: "CONNECTION_SWEEP",
    3: "SERVICE_PROBE", 4: "PROCESS_ANOMALY", 5: "FILESYSTEM_EVENT",
}
FAMILY_NAMES = {
    0: "unknown", 1: "network", 2: "process", 3: "file", 4: "agent",
}


def _proto_alert_to_dict(alert) -> dict:
    return {
        "defender_id":    alert.defender_id,
        "defender_mode":  alert.defender_mode,
        "node_name":      alert.node_name,
        "source_ip":      alert.source_ip,
        "source_port":    alert.source_port,
        "dest_port":      alert.dest_port,
        "behavior":       BEHAVIOR_NAMES.get(alert.behavior, str(alert.behavior)),
        "severity":       SEVERITY_NAMES.get(alert.severity, str(alert.severity)),
        "message":        alert.message,
        "timestamp_ms":   alert.timestamp_ms,
        "blocked":        alert.blocked,
        "event_family":   FAMILY_NAMES.get(alert.event_family, "unknown"),
    }


class TelemetryServicer(telemetry_pb2_grpc.TelemetryServiceServicer):
    """Receives the streaming alert events from each defender."""

    def __init__(self, correlation_window: float):
        self._correlation_window = correlation_window  # seconds

    def SendAlert(self, request_iterator, context):
        for proto_alert in request_iterator:
            alert = _proto_alert_to_dict(proto_alert)
            family = alert["event_family"]
            if family == "network":
                # Reduce per-connection log spam for high-frequency network events:
                # only log every alert at DEBUG; surface MEDIUM+ at INFO.
                if proto_alert.severity >= 2:  # MEDIUM or above
                    log.info(
                        "[network alert] %s/%s src=%s blocked=%s behavior=%s",
                        alert["defender_mode"],
                        alert["node_name"],
                        alert["source_ip"],
                        alert["blocked"],
                        alert["behavior"],
                    )
                else:
                    log.debug(
                        "[network alert] %s/%s src=%s sev=%s",
                        alert["defender_mode"],
                        alert["node_name"],
                        alert["source_ip"],
                        alert["severity"],
                    )
            elif family == "process":
                log.info(
                    "[process event] node=%s msg=%s",
                    alert["node_name"],
                    alert["message"],
                )
            elif family == "file":
                log.info(
                    "[file event] node=%s msg=%s",
                    alert["node_name"],
                    alert["message"],
                )
            else:
                log.info(
                    "[alert] %s/%s sev=%s msg=%s",
                    alert["defender_mode"],
                    alert["node_name"],
                    alert["severity"],
                    alert["message"],
                )
            with _lock:
                _alerts.append(alert)
                self._correlate(alert)

        return telemetry_pb2.AlertAck(ok=True, message="stream closed")

    # ------------------------------------------------------------------
    # Cross-node correlation
    # ------------------------------------------------------------------

    def _correlate(self, new_alert: dict) -> None:
        """
        If the same source_ip has been seen on a *different* node within the
        correlation window, flag a cross-node incident.

        Must be called while _lock is held.
        """
        src_ip   = new_alert["source_ip"]
        node     = new_alert["node_name"]
        ts_s     = new_alert["timestamp_ms"] / 1000.0
        window   = self._correlation_window

        # Collect recent alerts from other nodes with the same source IP.
        related = [
            a for a in _alerts
            if a["source_ip"] == src_ip
            and a["node_name"] != node
            and abs(a["timestamp_ms"] / 1000.0 - ts_s) <= window
        ]

        if not related:
            return

        # Check whether an incident for this (src_ip, pair of nodes) already
        # exists so we do not create duplicates.
        nodes_involved = {node} | {a["node_name"] for a in related}
        for existing in _incidents:
            if (
                existing["source_ip"] == src_ip
                and set(existing["nodes"]) == nodes_involved
            ):
                existing["alert_count"] += 1
                existing["last_seen_ms"] = new_alert["timestamp_ms"]
                return

        incident = {
            "source_ip":    src_ip,
            "nodes":        sorted(nodes_involved),
            "alert_count":  len(related) + 1,
            "first_seen_ms": min(
                a["timestamp_ms"] for a in related + [new_alert]
            ),
            "last_seen_ms": new_alert["timestamp_ms"],
            "defenders":    sorted({a["defender_mode"] for a in related + [new_alert]}),
        }
        _incidents.append(incident)
        log.warning(
            "[incident] src=%s nodes=%s defenders=%s alert_count=%d",
            src_ip,
            incident["nodes"],
            incident["defenders"],
            incident["alert_count"],
        )


# ---------------------------------------------------------------------------
# REST API (Flask)
# ---------------------------------------------------------------------------

app = Flask(__name__)


@app.get("/alerts")
def get_alerts():
    """Return every raw alert received from both defenders."""
    with _lock:
        return jsonify(_alerts)


@app.get("/incidents")
def get_incidents():
    """Return correlated cross-node incidents."""
    with _lock:
        return jsonify(_incidents)


@app.get("/report")
def get_report():
    """
    Side-by-side efficacy comparison between the naive and hardened defenders.

    For each defender we compute:
      - total alerts emitted
      - alerts by severity
      - alerts by behavior type
      - number of blocked connections (hardened only)
      - unique source IPs seen
      - false_positive_count (alerts attributed to registered user IPs)
    """
    with _lock:
        alerts   = list(_alerts)
        user_ips = set(_user_ips)

    def stats(mode: str) -> dict:
        subset = [a for a in alerts if a["defender_mode"] == mode]
        by_sev    = defaultdict(int)
        by_beh    = defaultdict(int)
        by_family = defaultdict(int)
        blocked = 0
        false_positives = 0
        ips: set[str] = set()
        for a in subset:
            by_sev[a["severity"]] += 1
            by_beh[a["behavior"]] += 1
            by_family[a.get("event_family", "unknown")] += 1
            if a["blocked"]:
                blocked += 1
            if a["source_ip"] in user_ips:
                false_positives += 1
            ips.add(a["source_ip"])
        return {
            "total_alerts":        len(subset),
            "blocked":             blocked,
            "unique_source_ips":   len(ips),
            "false_positive_count": false_positives,
            "by_severity":         dict(by_sev),
            "by_behavior":         dict(by_beh),
            "by_family":           dict(by_family),
        }

    # Aggregate host-sensor events separately (defender_mode == "host").
    host_events = [a for a in alerts if a.get("defender_mode") == "host"]
    host_by_family: dict[str, int] = defaultdict(int)
    for a in host_events:
        host_by_family[a.get("event_family", "unknown")] += 1

    report = {
        "naive":    stats("naive"),
        "hardened": stats("hardened"),
        "host_sensor": {
            "total_events": len(host_events),
            "by_family":    dict(host_by_family),
        },
        "cross_node_incidents": len(_incidents),
        "user_ips_registered":  len(user_ips),
        "summary": (
            "The hardened defender actively blocked connections after the "
            "threshold was reached; the naive defender observed and reported "
            "the same attack traffic without intervention. "
            "Compare 'blocked' counts to measure efficacy. "
            "'false_positive_count' shows alerts raised against registered user IPs. "
            "'host_sensor' shows process and file events from the host-sensor."
        ),
    }
    return jsonify(report)


@app.get("/healthz")
def healthz():
    return jsonify({"ok": True})


@app.post("/register-user-ip")
def register_user_ip():
    """
    Register a 'users' pod IP so that alerts originating from it can be
    counted as false positives in /report.
    """
    data = flask_request.get_json(silent=True) or {}
    ip   = data.get("ip", "").strip()
    if not ip:
        return jsonify({"ok": False, "error": "missing 'ip' field"}), 400
    with _lock:
        _user_ips.add(ip)
    log.info("registered user IP: %s (total user IPs: %d)", ip, len(_user_ips))
    return jsonify({"ok": True, "ip": ip})


@app.post("/register_user_ip")
def register_user_ip_legacy_alias():
    """Compatibility alias for older clients using underscore path."""
    return register_user_ip()


# ---------------------------------------------------------------------------
# Entry point
# ---------------------------------------------------------------------------

def start_grpc_server(port: int, correlation_window: float) -> grpc.Server:
    server = grpc.server(futures.ThreadPoolExecutor(max_workers=4))
    telemetry_pb2_grpc.add_TelemetryServiceServicer_to_server(
        TelemetryServicer(correlation_window), server
    )
    server.add_insecure_port(f"[::]:{port}")
    server.start()
    log.info("gRPC server listening on :%d", port)
    return server


def main() -> None:
    parser = argparse.ArgumentParser(description="Container Security Theater - Orchestrator")
    parser.add_argument("--grpc-port",          type=int,   default=int(os.environ.get("GRPC_PORT", 50051)))
    parser.add_argument("--http-port",          type=int,   default=int(os.environ.get("HTTP_PORT", 8080)))
    parser.add_argument("--correlation-window", type=float, default=float(os.environ.get("CORRELATION_WINDOW", 30)))
    args = parser.parse_args()

    grpc_server = start_grpc_server(args.grpc_port, args.correlation_window)

    # Run Flask in the main thread (use a production WSGI server for real deployments).
    log.info("REST API listening on :%d", args.http_port)
    app.run(host="0.0.0.0", port=args.http_port)

    grpc_server.wait_for_termination()


if __name__ == "__main__":
    main()
