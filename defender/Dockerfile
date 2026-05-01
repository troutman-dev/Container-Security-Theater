# syntax=docker/dockerfile:1
FROM rust:1.85-slim AS builder

WORKDIR /build

# Cache dependency compilation separately from application code.
COPY defender/Cargo.toml defender/Cargo.lock* ./
COPY defender/build.rs ./

# Copy the protobuf schema.
COPY proto /proto

# Copy source.
COPY defender/src ./src

RUN apt-get update && apt-get install -y protobuf-compiler && rm -rf /var/lib/apt/lists/*
RUN cargo build --release

# --- runtime image ---
FROM debian:bookworm-slim
RUN apt-get update && apt-get install -y ca-certificates && rm -rf /var/lib/apt/lists/*

COPY --from=builder /build/target/release/defender /usr/local/bin/defender

# Default mode is overridden via the Kubernetes Deployment command args.
ENTRYPOINT ["/usr/local/bin/defender"]
CMD ["--mode", "naive"]
