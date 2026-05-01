# Container Security Theater

> A simulated attack/defend environment orchestrated with **kind** (Kubernetes in Docker).  
> Demonstrates **behavioral endpoint detection with cross-node correlation** and measures the efficacy of a hardened defender versus an unhardened one.

---

## Architecture

```
control-plane   → orchestrator      (Python - gRPC receiver + REST API)
worker-node-1   → defender-naive    (Rust  - observe & report only)
worker-node-2   → defender-hardened (Rust  - observe + active response)
red-node        → attacker          (Python - port scan / sweep / probe)
```

One attacker hits both defenders equally. The comparison between the two defenders is the finding.

### Components

| Component | Language | Role |
|---|---|---|
| `attacker` | Python | Port scans, connection sweeps, service probes on a schedule |
| `defender-naive` | Rust | Watches, scores, and reports – no active response |
| `defender-hardened` | Rust | Same detection + blocks repeat offenders |
| `orchestrator` | Python | Receives gRPC alerts, correlates cross-node incidents, exposes REST API |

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
docker build -t defender:latest defender/
kind load docker-image defender:latest --name cst

# Attacker (Python)
docker build -t attacker:latest attacker/
kind load docker-image attacker:latest --name cst

# Orchestrator (Python)
docker build -t orchestrator:latest orchestrator/
kind load docker-image orchestrator:latest --name cst
```

### 3 – Deploy

```bash
kubectl apply -f k8s/orchestrator-deployment.yaml
kubectl apply -f k8s/defender-naive-deployment.yaml
kubectl apply -f k8s/defender-hardened-deployment.yaml
kubectl apply -f k8s/attacker-deployment.yaml
```

### 4 – Watch the action

```bash
# Tail orchestrator logs
kubectl logs -f deploy/orchestrator

# Tail a defender
kubectl logs -f deploy/defender-naive
kubectl logs -f deploy/defender-hardened

# Tail the attacker
kubectl logs -f deploy/attacker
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

| Endpoint | Description |
|---|---|
| `GET /alerts` | Raw alert stream from both defenders |
| `GET /incidents` | Correlated cross-node incidents (same source IP on multiple nodes within the correlation window) |
| `GET /report` | Side-by-side efficacy comparison – what each defender caught, blocked, or missed |
| `GET /healthz` | Liveness check |

### Example `/report` response

```json
{
  "naive": {
    "total_alerts": 42,
    "blocked": 0,
    "unique_source_ips": 1,
    "by_severity": {"MEDIUM": 20, "HIGH": 15, "CRITICAL": 7},
    "by_behavior": {"PORT_SCAN": 22, "CONNECTION_SWEEP": 20}
  },
  "hardened": {
    "total_alerts": 38,
    "blocked": 25,
    "unique_source_ips": 1,
    "by_severity": {"MEDIUM": 10, "HIGH": 3, "CRITICAL": 25},
    "by_behavior": {"PORT_SCAN": 13, "CONNECTION_SWEEP": 25}
  },
  "cross_node_incidents": 3,
  "summary": "The hardened defender actively blocked connections after the threshold was reached; ..."
}
```

---

## Configuration

### Attacker (environment variables)

| Variable | Default | Description |
|---|---|---|
| `TARGETS` | `defender-naive,defender-hardened` | Comma-separated target hostnames |
| `WATCHED_PORT` | `9000` | Port targeted during connection sweeps |
| `SWEEP_COUNT` | `10` | TCP connections per sweep |
| `CONNECT_TIMEOUT` | `0.5` | Seconds per connection attempt |
| `INTERVAL_SCAN` | `15` | Seconds between port-scan rounds |
| `INTERVAL_SWEEP` | `10` | Seconds between connection sweeps |
| `INTERVAL_PROBE` | `20` | Seconds between service-probe rounds |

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

---

## Repo Structure

```
container-security-theater/
├── proto/
│   └── telemetry.proto          # Shared gRPC / protobuf schema
├── defender/
│   ├── src/
│   │   ├── main.rs              # CLI entry point, mode dispatch
│   │   ├── naive.rs             # Observe-and-report detector
│   │   └── hardened.rs          # Active-response detector
│   ├── Cargo.toml
│   ├── build.rs                 # tonic protobuf codegen
│   └── Dockerfile
├── attacker/
│   ├── attack.py                # Port scan / sweep / probe loop
│   └── Dockerfile
├── orchestrator/
│   ├── main.py                  # gRPC server + Flask REST API
│   ├── requirements.txt
│   └── Dockerfile
├── k8s/
│   ├── kind-config.yaml         # 4-node kind cluster definition
│   ├── orchestrator-deployment.yaml
│   ├── defender-naive-deployment.yaml
│   ├── defender-hardened-deployment.yaml
│   └── attacker-deployment.yaml
└── README.md
```

---

## Design Principles

- **Brevity above all else** – every component does one thing.
- **Readability over cleverness** – this is a learning and demonstration project.
- **Explainable architecture** – each component's role fits in one sentence.
- **The comparison is the finding** – the same attacker hits both defenders identically; the difference in outcomes is the measurement.
