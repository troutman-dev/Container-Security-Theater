// main.rs - CLI entry point for the defender binary.
//
// Usage: defender --mode naive|hardened --orchestrator-addr http://orchestrator:50051
//        --node-name worker-node-1 --listen-port 9000

use anyhow::Result;
use clap::{Parser, ValueEnum};
use tracing::info;
use tracing_subscriber::EnvFilter;

mod naive;
mod hardened;
mod common;

// Include the generated protobuf / gRPC code.
pub mod telemetry {
    tonic::include_proto!("telemetry");
}

/// Defender runtime mode.
#[derive(Debug, Clone, ValueEnum)]
pub enum Mode {
    Naive,
    Hardened,
}

#[derive(Parser, Debug)]
#[command(name = "defender", about = "Container Security Theater - Defender agent")]
pub struct Args {
    /// Runtime mode: observe-only (naive) or active-response (hardened).
    #[arg(long, value_enum, default_value = "naive")]
    pub mode: Mode,

    /// gRPC address of the orchestrator.
    #[arg(long, default_value = "http://orchestrator:50051")]
    pub orchestrator_addr: String,

    /// Kubernetes node name for alert metadata.
    #[arg(long, default_value = "unknown-node")]
    pub node_name: String,

    /// Local TCP port to watch for inbound probe attempts.
    #[arg(long, default_value_t = 9000)]
    pub listen_port: u16,

    /// Alert threshold: number of probe attempts before raising an alert.
    #[arg(long, default_value_t = 3)]
    pub probe_threshold: u32,

    /// Alert threshold: number of probes per source IP before blocking (hardened only).
    #[arg(long, default_value_t = 5)]
    pub block_threshold: u32,
}

#[tokio::main]
async fn main() -> Result<()> {
    // Initialise structured logging.  RUST_LOG controls verbosity.
    tracing_subscriber::fmt()
        .with_env_filter(EnvFilter::from_default_env())
        .init();

    let args = Args::parse();

    info!(
        mode = ?args.mode,
        node = %args.node_name,
        orchestrator = %args.orchestrator_addr,
        "defender starting"
    );

    match args.mode {
        Mode::Naive    => naive::run(args).await?,
        Mode::Hardened => hardened::run(args).await?,
    }

    Ok(())
}
