# Container Security Theater

> A simulated attack/defend environment orchestrated with **kind** (Kubernetes in Docker).  
> Demonstrates **behavioral endpoint detection with cross-node correlation** and measures the efficacy of a hardened defender versus an unhardened one.

---

## Architecture

```
control-plane   → orchestrator      (Python - gRPC receiver + REST API)
worker-node-1   → defender-naive    (Rust  - observe & report only)
                → host-sensor       (Rust  - host telemetry: process & file events)
worker-node-2   → defender-hardened (Rust  - observe + active response)
red-node        → attacker(s)       (Python - port scan / sweep / probe / http-fuzz)
worker-node-*   → users             (Python - normal baseline traffic / green team)
```

Multiple attacker profiles run simultaneously so you can observe defenders against a
noisy scanner, a stealthy low-and-slow scanner, and an HTTP fuzzer — all at once.
The **users** workload generates realistic baseline traffic, enabling **false-positive**
and **user-impact** measurement in `/report`.

The **host-sensor** replays a configurable scenario YAML, streaming `PROCESS_ANOMALY`
and `FILESYSTEM_EVENT` telemetry to the orchestrator.  Events are bucketed by
`EventFamily` (network / process / file) so the dashboard and REST API can surface
multi-stage intrusion chains alongside network-level alerts.

### Components

| Component | Language | Role |
|---|---|---|
| `attacker` | Python | Port scans, connection sweeps, service probes on a schedule |
| `attacker-noisy` | Python | Aggressive multi-behavior profile (via ConfigMap) |
| `attacker-stealth` | Python | Low-and-slow scanning profile (via ConfigMap) |
| `attacker-http-fuzz` | Python | HTTP path fuzzing profile (via ConfigMap) |
| `defender-naive` | Rust | Watches, scores, and reports – no active response |
| `defender-hardened` | Rust | Same detection + blocks repeat offenders |
| `host-sensor` | Rust | Streams process & file host-telemetry from a scenario YAML |
| `orchestrator` | Python | Receives gRPC alerts, correlates cross-node incidents, exposes REST API |
| `users` | Python | Generates realistic baseline HTTP traffic (green team) |

Both defenders share a **single Rust binary**; runtime behaviour is selected via `--mode naive|hardened`.

---

## Quick Start

### Prerequisites

* [Docker](https://docs.docker.com/get-docker/)
* [kind](https://kind.sigs.k8s.io/docs/user/quick-start/)
* [kubectl](https://kubernetes.io/docs/tasks/tools/)

### 1 – Create the cluster

```bash
kind create cluster --config k8s/kind-config.yaml --name cst
```

### 2 – Build and load images

```bash
# Defender (Rust)
docker build -t defender:latest -f defender/Dockerfile .
kind load docker-image defender:latest --name cst

# Host Sensor (Rust)
docker build -t host-sensor:latest -f host-sensor/Dockerfile .
kind load docker-image host-sensor:latest --name cst

# Attacker (Python)
docker build -t attacker:latest attacker/
kind load docker-image attacker:latest --name cst

# Orchestrator (Python) – must be built from repo root
docker build -t orchestrator:latest -f orchestrator/Dockerfile .
kind load docker-image orchestrator:latest --name cst

# Users / green team (Python)
docker build -t users:latest users/
kind load docker-image users:latest --name cst
```

### 3 – Deploy

```bash
kubectl apply -f k8s/orchestrator-deployment.yaml
kubectl apply -f k8s/defender-naive-deployment.yaml
kubectl apply -f k8s/defender-hardened-deployment.yaml
kubectl apply -f k8s/attacker-deployment.yaml       # default env-var-driven attacker
kubectl apply -f k8s/attacker-profiles.yaml         # noisy + stealth + http-fuzz profiles
kubectl apply -f k8s/users-deployment.yaml          # green-team baseline traffic
kubectl apply -f k8s/host-sensor-deployment.yaml    # host process/file telemetry
```

### 4 – Watch the action

```bash
# Tail orchestrator logs (key events)
kubectl logs -f deploy/orchestrator

# Tail a defender
kubectl logs -f deploy/defender-naive
kubectl logs -f deploy/defender-hardened

# Tail the host sensor
kubectl logs -f deploy/host-sensor

# Tail an attacker profile
kubectl logs -f deploy/attacker-noisy
kubectl logs -f deploy/attacker-stealth
kubectl logs -f deploy/attacker-http-fuzz

# Tail user traffic
kubectl logs -f deploy/users
```

### 5 – Query the REST API

```bash
# Port-forward the orchestrator REST port
kubectl port-forward svc/orchestrator 8080:8080 &

curl http://localhost:8080/alerts    | python3 -m json.tool
curl http://localhost:8080/incidents | python3 -m json.tool
curl http://localhost:8080/report    | python3 -m json.tool
```

---

## REST API

| Endpoint | Method | Description |
|---|---|---|
| `GET /alerts` | GET | Raw alert stream from defenders and host-sensor |
| `GET /incidents` | GET | Correlated cross-node incidents (same source IP on multiple nodes within the correlation window) |
| `GET /report` | GET | Side-by-side efficacy comparison – what each defender caught, blocked, or missed; host-sensor event counts by family |
| `GET /healthz` | GET | Liveness check |
| `POST /register-user-ip` | POST | Register a "users" pod IP for false-positive tracking |

### Example `/report` response

```json
{
  "naive": {
    "total_alerts": 42,
    "blocked": 0,
    "unique_source_ips": 3,
    "false_positive_count": 2,
    "by_severity": {"MEDIUM": 20, "HIGH": 15, "CRITICAL": 7},
    "by_behavior": {"PORT_SCAN": 22, "CONNECTION_SWEEP": 20},
    "by_family": {"network": 42}
  },
  "hardened": {
    "total_alerts": 38,
    "blocked": 25,
    "unique_source_ips": 3,
    "false_positive_count": 1,
    "by_severity": {"MEDIUM": 10, "HIGH": 3, "CRITICAL": 25},
    "by_behavior": {"PORT_SCAN": 13, "CONNECTION_SWEEP": 25},
    "by_family": {"network": 38}
  },
  "host_sensor": {
    "total_events": 16,
    "by_family": {"process": 8, "file": 8}
  },
  "cross_node_incidents": 3,
  "user_ips_registered": 1,
  "summary": "..."
}
```

---

## Configuration

### Attacker – environment variables (default profile)

| Variable | Default | Description |
|---|---|---|
| `TARGETS` | `defender-naive,defender-hardened` | Comma-separated target hostnames |
| `WATCHED_PORT` | `9000` | Port targeted during connection sweeps |
| `SWEEP_COUNT` | `10` | TCP connections per sweep |
| `CONNECT_TIMEOUT` | `0.5` | Seconds per connection attempt |
| `INTERVAL_SCAN` | `15` | Seconds between port-scan rounds |
| `INTERVAL_SWEEP` | `10` | Seconds between connection sweeps |
| `INTERVAL_PROBE` | `20` | Seconds between service-probe rounds |
| `ATTACKER_CONFIG` | _(empty)_ | Path to a YAML profile config file (see below) |

### Attacker – YAML profile config

Set `ATTACKER_CONFIG=/etc/attacker/config.yaml` (or any path) to load a profile.
YAML values take precedence over environment variables.

```yaml
# attacker/profiles/noisy.yaml – example
profile: noisy

targets:
  - defender-naive
  - defender-hardened

watched_port: 9000
sweep_count: 20
connect_timeout: 0.5

behaviors:
  port_scan:
    enabled: true
    interval: 8       # seconds between scan rounds

  connection_sweep:
    enabled: true
    interval: 5

  service_probe:
    enabled: true
    interval: 10

  http_fuzz:
    enabled: false    # set true to enable HTTP path fuzzing
    interval: 5
    port: 9000
    paths:
      - /admin
      - /.env
      - /backup
```

Three example profiles are included in `attacker/profiles/`:

| Profile | Description |
|---|---|
| `noisy.yaml` | Aggressive – all behaviors, high frequency |
| `stealth.yaml` | Low-and-slow – minimal sweep count, infrequent scans |
| `http-fuzz.yaml` | HTTP-focused – probes common web paths, skips raw port scan |

In Kubernetes, each profile is mounted as a ConfigMap volume (see `k8s/attacker-profiles.yaml`).

### Host Sensor – CLI flags

| Flag | Default | Description |
|---|---|---|
| `--scenario-path` | `/etc/host-sensor/scenarios/recon-to-persistence.yaml` | Path to the scenario YAML |
| `--orchestrator-addr` | `http://orchestrator:50051` | gRPC endpoint |
| `--node-name` | `unknown-node` | Kubernetes node name for event metadata |
| `--loop-delay-ms` | `30000` | Milliseconds to pause between scenario replays |

### Host Sensor – scenario YAML

```yaml
# host-sensor/scenarios/recon-to-persistence.yaml – excerpt
scenario: recon-to-persistence
node: worker-1
events:
  - family: process
    event_type: PROCESS_ANOMALY
    process_name: sh
    pid: 4821
    ppid: 1
    command_line: "sh -c 'cat /etc/passwd'"
    delay_ms: 500

  - family: file
    event_type: FILESYSTEM_EVENT
    path: /etc/shadow
    operation: READ
    delay_ms: 1200
```

A custom scenario can be injected via the `host-sensor-scenario` ConfigMap in
`k8s/host-sensor-deployment.yaml` without rebuilding the image.

### Defender (CLI flags)

| Flag | Default | Description |
|---|---|---|
| `--mode` | `naive` | `naive` or `hardened` |
| `--orchestrator-addr` | `http://orchestrator:50051` | gRPC endpoint |
| `--node-name` | `unknown-node` | Kubernetes node name for alert metadata |
| `--listen-port` | `9000` | TCP port to watch for inbound probes |
| `--probe-threshold` | `3` | Probe count before raising an alert |
| `--block-threshold` | `5` | Probe count before blocking (hardened only) |

### Orchestrator (environment variables / CLI flags)

| Name | Default | Description |
|---|---|---|
| `GRPC_PORT` | `50051` | gRPC listening port |
| `HTTP_PORT` | `8080` | REST API listening port |
| `CORRELATION_WINDOW` | `30` | Seconds – time window for cross-node correlation |

### Users (environment variables)

| Variable | Default | Description |
|---|---|---|
| `TARGETS` | `defender-naive,defender-hardened` | Defender hostnames to send traffic to |
| `WATCHED_PORT` | `9000` | Port for HTTP requests |
| `REQUEST_INTERVAL` | `8` | Seconds between request rounds per target |
| `CONNECT_TIMEOUT` | `2.0` | Seconds per request timeout |
| `ORCHESTRATOR_URL` | `http://orchestrator:8080` | Orchestrator base URL for IP registration |

---

## Zellij Dashboard

The `scripts/dashboard.kdl` layout provides six tabs:

| Tab | Description |
|---|---|
| **Overview** | Stable metrics (at-a-glance) side-by-side with the orchestrator event stream |
| **Raw Logs** | All deployments in a 2×4 grid (orchestrator, defenders, all attackers, users) |
| **Defenders** | `defender-naive` \| `defender-hardened` side-by-side |
| **Users** | Green-team traffic stream |
| **Attackers** | noisy / stealth / http-fuzz / default attacker streams |
| **Port Forward** | Keeps REST API alive at `http://localhost:8080` |

### Keybindings

| Binding | Action |
|---|---|
| `Ctrl+\` | Quit Zellij |
| `Alt+Q` | Quit Zellij (fallback) |
| `Alt+H` / `Alt+L` | Move focus left / right (wraps across tabs) |
| `Alt+J` / `Alt+K` | Move focus down / up |
| `Ctrl+S` | Enter scroll mode |
| `Ctrl+S` or `Esc` | Exit scroll mode (return to normal) |
| Mouse drag | Select text; right-click → paste |

Color-coded log prefixes used by components:
- 🔴 **RED** – attacker activity
- 🔵 **BLUE** – defender alerts / blocks
- 🟢 **GREEN** – user (green-team) traffic
- 🟡 **YELLOW** – orchestrator incidents / correlation events

---

## Repo Structure

```
container-security-theater/
├── proto/
│   └── telemetry.proto              # Shared gRPC / protobuf schema (v2: EventFamily, ProcessContext, FileContext)
├── defender/
│   ├── src/
│   │   ├── main.rs                  # CLI entry point, mode dispatch
│   │   ├── naive.rs                 # Observe-and-report detector
│   │   └── hardened.rs              # Active-response detector
│   ├── Cargo.toml
│   ├── build.rs                     # tonic protobuf codegen
│   └── Dockerfile
├── host-sensor/
│   ├── src/
│   │   ├── main.rs                  # CLI entry point, scenario replay loop
│   │   └── scenario.rs              # YAML scenario deserialization
│   ├── scenarios/
│   │   └── recon-to-persistence.yaml # Default multi-stage intrusion scenario
│   ├── Cargo.toml
│   ├── build.rs                     # tonic protobuf codegen
│   └── Dockerfile
├── attacker/
│   ├── attack.py                    # Port scan / sweep / probe / http-fuzz loop
│   ├── Dockerfile
│   └── profiles/
│       ├── noisy.yaml               # High-frequency all-behaviors profile
│       ├── stealth.yaml             # Low-and-slow profile
│       └── http-fuzz.yaml           # HTTP path fuzzing profile
├── users/
│   ├── traffic.py                   # Normal user HTTP traffic generator
│   └── Dockerfile
├── orchestrator/
│   ├── main.py                      # gRPC server + Flask REST API
│   ├── requirements.txt
│   └── Dockerfile
├── k8s/
│   ├── kind-config.yaml             # 4-node kind cluster definition
│   ├── orchestrator-deployment.yaml
│   ├── defender-naive-deployment.yaml
│   ├── defender-hardened-deployment.yaml
│   ├── host-sensor-deployment.yaml  # Host-sensor deployment + scenario ConfigMap
│   ├── attacker-deployment.yaml     # Default env-var attacker
│   ├── attacker-profiles.yaml       # ConfigMaps + Deployments for 3 profiles
│   └── users-deployment.yaml        # Green-team users workload
├── scripts/
│   ├── dashboard.kdl                # Zellij layout (Events + Raw Logs + Port Forward)
│   ├── run.sh                       # One-shot deploy + dashboard launcher
│   └── install-prereqs.sh
└── README.md
```

---

## Design Principles

- **Brevity above all else** – every component does one thing.
- **Readability over cleverness** – this is a learning and demonstration project.
- **Explainable architecture** – each component's role fits in one sentence.
- **The comparison is the finding** – the same attacker hits both defenders identically; the difference in outcomes is the measurement.
- **Config without code duplication** – attacker profiles and host-sensor scenarios use YAML overlays so multiple behaviors can run without forking code.
