# Practice Plan (2 Hours Total)

## Session 1 (30 min): Read and Annotate

- Read 01 and 02 docs.
- Open defender source files.
- Add your own comments in a separate scratch file explaining each function in one sentence.

Deliverable:

- 10 plain-English bullet points about code flow.

## Session 2 (30 min): Cargo Reps

From defender directory run:

```bash
cargo check
cargo build
cargo run -- --mode naive --node-name test-node
```

Observe:

- compile output
- runtime logs
- any connection errors if orchestrator is not up (this is expected outside full environment)

Deliverable:

- one paragraph describing what each command does.

## Session 3 (30 min): gRPC and Message Flow

- Read 04 doc.
- Trace how AlertEvent is created and sent.
- Write a short sequence of steps from TCP probe to gRPC send.

Deliverable:

- 6-step event lifecycle description.

## Session 4 (30 min): Interview Prep

Practice saying out loud:

- What the project does.
- Why Rust was a good fit.
- Difference between naive and hardened modes.
- What Cargo/crates/gRPC mean.

Deliverable:

- 45-second project pitch.

## Stretch Goal

Make one tiny Rust change:

- Add a new CLI arg for a custom defender_id string.
- Thread it into emitted AlertEvent fields.

This forces you to practice:

- clap args
- ownership/borrowing through function calls
- typed struct construction
