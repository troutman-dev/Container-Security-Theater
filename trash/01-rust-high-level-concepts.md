# Rust High-Level Concepts

## 1) What Rust Is

Rust is a compiled programming language designed for:

- Performance (close to C/C++)
- Safety (especially memory safety)
- Concurrency without common race-condition mistakes

Core idea: catch bugs at compile time instead of runtime.

## 2) The Big Mental Model

Most beginner pain in Rust is this trio:

- Ownership: every value has one owner.
- Borrowing: you can temporarily reference a value without taking ownership.
- Lifetimes: rules for how long references are valid.

You do not need to master lifetimes immediately. You need to recognize ownership and borrowing patterns.

## 3) Why Rust Feels Strict

Rust prevents:

- Use-after-free memory bugs
- Data races in concurrent code
- Null pointer patterns common in other languages

This strictness means more compiler guidance up front.

## 4) How Programs Are Structured

Rust code is organized with:

- Crates (top-level package)
- Modules (files/namespaces inside crate)
- Functions, structs, enums, traits

In this repo:

- defender is a Rust crate.
- main.rs is the binary entrypoint.
- naive.rs and hardened.rs are modules with mode-specific logic.

## 5) Error Handling Philosophy

Rust uses Result<T, E> instead of exception-heavy flow.

Typical pattern:

- return Result from functions that can fail
- use ? to propagate errors
- handle failures explicitly where appropriate

This makes error paths visible in function signatures.

## 6) Async in Rust (High Level)

Rust async is explicit:

- async fn defines async functions
- .await waits for async operations
- tokio runtime drives async tasks

In this repo, async is used for:

- listening for TCP connections
- sending alert events over gRPC

## 7) What to Focus on First

- Function signatures
- Struct and enum definitions
- match control flow
- Result + ?
- Arc<Mutex<...>> shared state pattern

These are enough to understand the defender code flow.
