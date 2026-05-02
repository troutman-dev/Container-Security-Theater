# Rust Interview Q&A Based On This Repo

## Q1: Why did you choose Rust for the defender?

Short answer:

"I wanted a fast, reliable service with strong compile-time guarantees for concurrency and memory safety."

## Q2: What is Cargo?

Short answer:

"Cargo is Rust's build/dependency tool. It handles dependency resolution, builds, tests, and running binaries."

## Q3: What is a crate?

Short answer:

"A crate is a Rust package. defender is a binary crate in this project."

## Q4: How do you handle errors in Rust?

Short answer:

"With Result types and the ? operator to propagate failures cleanly."

## Q5: What is gRPC in this project?

Short answer:

"A typed service-to-service communication channel where defender streams AlertEvent telemetry to orchestrator using protobuf-generated code."

## Q6: Difference between naive and hardened mode?

Short answer:

"Naive only observes and reports. Hardened applies active response by deny-listing and blocking after threshold crossing."

## Q7: What is Arc<Mutex<T>> for?

Short answer:

"It provides thread-safe shared mutable state across async tasks."

## Q8: How is protobuf integrated?

Short answer:

"build.rs runs tonic-build at compile time to generate Rust types and gRPC client code from telemetry.proto."

## Q9: What did you learn from building this?

Short answer:

"How to model detection policy as typed logic, stream telemetry asynchronously, and keep concurrent state safe and explicit."

## Q10: If you had more time, what would you improve?

Short answer:

"Persist deny-lists externally, add tests around thresholds, and add retry/backoff for gRPC stream reliability."
