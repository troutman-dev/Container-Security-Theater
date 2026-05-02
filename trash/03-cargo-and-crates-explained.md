# Cargo and Crates Explained

## What Is Cargo?

Cargo is Rust's tool for:

- Dependency management
- Building code
- Running tests
- Running binaries

Think of it like npm + build runner, but for Rust.

## What Is a Crate?

A crate is a Rust package.

Two common crate types:

- Binary crate: produces an executable
- Library crate: provides reusable code

In this repo, defender is a binary crate.

## Cargo.toml Basics

Cargo.toml defines:

- package metadata (name/version/edition)
- dependencies
- binary targets
- build dependencies

In defender/Cargo.toml:

- tokio for async runtime
- tonic/prost for gRPC/protobuf
- clap for CLI parsing
- tracing for logs
- anyhow for ergonomic errors

## build.rs (Build Script)

build.rs runs during build and can generate Rust code.

In this project, build.rs compiles telemetry.proto into Rust types and client code.

That is why you can call gRPC types without manually writing all generated code.

## Most Important Cargo Commands

From defender directory:

```bash
cargo check
cargo build
cargo run -- --mode naive
cargo test
```

Notes:

- cargo check is fast and catches compile/type issues.
- cargo run -- <args> passes args to your program.

## How Dependencies Work

When you add crates in Cargo.toml and build:

1. Cargo resolves versions.
2. Cargo downloads crate source.
3. Rust compiler builds everything.
4. Lockfile pins exact versions (Cargo.lock).

## Common Beginner Confusions

Confusion: "crate vs module"

- Crate: package boundary
- Module: file/namespace inside crate

Confusion: "Why so many derive attributes?"

- derive macros auto-generate boilerplate (Parser, Debug, ValueEnum, etc.)

Confusion: "Where did telemetry types come from?"

- Generated from proto in build.rs step.

## Interview-Friendly One-Liner

"Cargo handled dependency resolution, build orchestration, and code generation for protobuf/gRPC through build.rs, which kept the Rust service clean and typed."
