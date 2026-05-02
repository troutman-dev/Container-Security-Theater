# How This Repo Uses Rust (Guided Walkthrough)

This file ties Rust concepts directly to the defender service.

## 1) Entry Point and CLI

main.rs defines:

- Mode enum: naive or hardened
- Args struct parsed by clap
- Runtime dispatch with match

Concepts shown:

- enums
- structs
- derive macros
- match expression

## 2) Async Runtime + Logging

main uses tokio async runtime and tracing logs.

Concepts shown:

- #[tokio::main]
- async fn main
- structured logging

## 3) Shared Utilities

common.rs has helper functions:

- now_ms for timestamp
- classify_probe for severity/behavior scoring

Concepts shown:

- pure functions
- returning tuples
- keeping shared logic in one place

## 4) Naive Mode Data Flow

naive.rs:

1. Connect to orchestrator gRPC client.
2. Create mpsc channel for AlertEvent.
3. Spawn task that sends stream to gRPC endpoint.
4. Accept TCP probes.
5. Count probes per source IP.
6. Emit alert after threshold.

Concepts shown:

- async loops
- channels
- Arc<Mutex<HashMap<...>>> state
- Option return (emit or skip)

## 5) Hardened Mode Data Flow

hardened.rs adds:

- deny-list state with HashSet
- block threshold logic
- escalated CRITICAL blocked alerts

Concepts shown:

- additional shared state
- policy branching
- reusing same overall architecture with different behavior

## 6) Build-Time Code Generation

build.rs compiles proto file and generates telemetry code.

Concept shown:

- build script integration with cargo

## 7) Architecture Story You Can Tell

"I implemented a Rust async defender with two runtime policies. Both collect probe telemetry and stream typed alerts over gRPC. The hardened policy extends naive detection with deny-list enforcement once behavior crosses a threshold."

## 8) Real Understanding Checklist

You understand this code when you can answer:

- Where does CLI mode get parsed?
- Where does the service begin listening for probes?
- How is shared state made thread-safe?
- What condition makes hardened mode block?
- How are protobuf types made available in Rust code?
