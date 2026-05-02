# Rust Syntax Cheat Sheet (Beginner-Friendly)

## Variables

```rust
let x = 5;          // immutable by default
let mut y = 10;     // mutable
```

## Basic Types

```rust
let n: i32 = 42;
let ok: bool = true;
let name: String = "alice".to_string();
let view: &str = "borrowed string slice";
```

## Functions

```rust
fn add(a: i32, b: i32) -> i32 {
    a + b
}
```

- Return type comes after ->
- Last expression can be returned without semicolon

## Conditionals

```rust
if x > 5 {
    println!("big");
} else {
    println!("small");
}
```

## Match (Very Common in Rust)

```rust
match mode {
    Mode::Naive => run_naive(),
    Mode::Hardened => run_hardened(),
}
```

Use match when branching on enums.

## Structs

```rust
struct Alert {
    source_ip: String,
    blocked: bool,
}
```

## Enums

```rust
enum Mode {
    Naive,
    Hardened,
}
```

## Option and Result

```rust
let maybe_val: Option<i32> = Some(3);
let maybe_none: Option<i32> = None;

fn load() -> Result<String, String> {
    Ok("done".to_string())
}
```

- Option<T>: value may exist or not
- Result<T, E>: success or error

## Error Propagation

```rust
fn run() -> Result<(), String> {
    do_work()?;
    Ok(())
}
```

? returns early on error.

## Ownership and Borrowing Mini Example

```rust
fn takes_ownership(s: String) {
    println!("{}", s);
}

fn borrows(s: &String) {
    println!("{}", s);
}
```

- String is owned heap data
- &String is a borrow (reference)

## Collections

```rust
use std::collections::{HashMap, HashSet};

let mut counts: HashMap<String, u32> = HashMap::new();
counts.insert("10.0.0.1".to_string(), 1);

let mut blocked: HashSet<String> = HashSet::new();
blocked.insert("10.0.0.1".to_string());
```

## Concurrency Pattern Used in This Repo

```rust
use std::sync::{Arc, Mutex};

type SharedCounts = Arc<Mutex<HashMap<String, u32>>>;
```

- Arc gives shared ownership across tasks
- Mutex gives safe mutable access

## Async Basics

```rust
#[tokio::main]
async fn main() {
    let data = fetch().await;
}
```

- async fn can use .await
- tokio runtime executes async tasks

## Macros You Will See

- println!(...)
- info!(...) from tracing

Macros end with ! and are expanded by compiler.
