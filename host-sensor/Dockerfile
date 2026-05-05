# syntax=docker/dockerfile:1
FROM rust:1.85-slim AS builder

WORKDIR /build

# Cache dependency compilation separately from application code.
COPY host-sensor/Cargo.toml host-sensor/Cargo.lock* ./
COPY host-sensor/build.rs ./

# Copy the protobuf schema.
COPY proto /proto

# Copy source.
COPY host-sensor/src ./src

RUN apt-get update && apt-get install -y protobuf-compiler && rm -rf /var/lib/apt/lists/*
RUN cargo build --release

# --- runtime image ---
FROM debian:bookworm-slim
RUN apt-get update && apt-get install -y ca-certificates && rm -rf /var/lib/apt/lists/*

COPY --from=builder /build/target/release/host-sensor /usr/local/bin/host-sensor

# Bake in the default scenario; can be overridden with a ConfigMap volume mount.
COPY host-sensor/scenarios /etc/host-sensor/scenarios

ENTRYPOINT ["/usr/local/bin/host-sensor"]
CMD ["--scenario-path", "/etc/host-sensor/scenarios/recon-to-persistence.yaml"]
