// main.rs – host-sensor binary.
//
// Loads a scenario YAML file describing an ordered sequence of host events,
// then streams AlertEvent messages to the orchestrator over gRPC.  After
// all events in the scenario have been emitted the sensor pauses for
// `--loop-delay-ms` milliseconds and replays the scenario, running
// indefinitely so that the orchestrator always has a live stream of host
// telemetry.
//
// Usage:
//   host-sensor --scenario-path /etc/host-sensor/scenarios/recon-to-persistence.yaml
//               --orchestrator-addr http://orchestrator:50051
//               --node-name worker-1

use anyhow::{Context, Result};
use clap::Parser;
use std::time::{Duration, SystemTime, UNIX_EPOCH};
use tokio::time::sleep;
use tokio_stream::wrappers::ReceiverStream;
use tracing::{info, warn};
use tracing_subscriber::EnvFilter;

mod scenario;
use scenario::{EventEntry, EventKind, Scenario};

// Include the generated protobuf / gRPC code.
pub mod telemetry {
    tonic::include_proto!("telemetry");
}

use telemetry::{
    telemetry_service_client::TelemetryServiceClient,
    AlertEvent, BehaviorType, EventFamily, FileContext, ProcessContext, Severity,
};

// ---------------------------------------------------------------------------
// CLI
// ---------------------------------------------------------------------------

#[derive(Parser, Debug)]
#[command(name = "host-sensor", about = "Container Security Theater – Host Sensor")]
struct Args {
    /// Path to the scenario YAML file.
    #[arg(long, default_value = "/etc/host-sensor/scenarios/recon-to-persistence.yaml")]
    pub scenario_path: String,

    /// gRPC address of the orchestrator.
    #[arg(long, default_value = "http://orchestrator:50051")]
    pub orchestrator_addr: String,

    /// Kubernetes node name for event metadata.
    #[arg(long, default_value = "unknown-node")]
    pub node_name: String,

    /// Milliseconds to pause between scenario replays.
    #[arg(long, default_value_t = 30_000)]
    pub loop_delay_ms: u64,
}

// ---------------------------------------------------------------------------
// Entry point
// ---------------------------------------------------------------------------

#[tokio::main]
async fn main() -> Result<()> {
    tracing_subscriber::fmt()
        .with_env_filter(EnvFilter::from_default_env())
        .init();

    let args = Args::parse();

    let scenario = Scenario::load(&args.scenario_path)
        .with_context(|| format!("failed to load scenario: {}", args.scenario_path))?;

    info!(
        scenario = %scenario.scenario,
        node = %args.node_name,
        orchestrator = %args.orchestrator_addr,
        events = scenario.events.len(),
        "host-sensor starting"
    );

    // Outer reconnect loop – if the gRPC channel breaks, reconnect and restart.
    loop {
        match run_stream(&args, &scenario).await {
            Ok(()) => {
                info!("stream completed cleanly, reconnecting after delay");
            }
            Err(e) => {
                warn!("stream error: {:#}; reconnecting in 5 s", e);
                sleep(Duration::from_secs(5)).await;
            }
        }
    }
}

// ---------------------------------------------------------------------------
// Stream one full cycle (connect → send all events in a loop → disconnect on
// channel drop)
// ---------------------------------------------------------------------------

async fn run_stream(args: &Args, scenario: &Scenario) -> Result<()> {
    let mut client =
        TelemetryServiceClient::connect(args.orchestrator_addr.clone()).await?;

    // Bounded channel: the event-pump task sends AlertEvents; the gRPC task
    // forwards them over the wire.
    let (tx, rx) = tokio::sync::mpsc::channel::<AlertEvent>(64);
    let stream = ReceiverStream::new(rx);

    // Spawn the gRPC sender.
    let grpc_handle = tokio::spawn(async move {
        match client.send_alert(stream).await {
            Ok(resp) => info!("orchestrator ack: {:?}", resp.into_inner()),
            Err(e) => warn!("gRPC send error: {}", e),
        }
    });

    // Pump loop: replay the scenario indefinitely.
    loop {
        for entry in &scenario.events {
            sleep(Duration::from_millis(entry.delay_ms)).await;

            let alert = build_alert(entry, &args.node_name, &scenario.node);
            info!(
                family = ?entry.family,
                event_type = %entry.event_type,
                msg = %alert.message,
                "emitting host event"
            );

            if tx.send(alert).await.is_err() {
                // Receiver dropped – gRPC task exited.
                break;
            }
        }

        // Pause between replays; bail out early if the channel is closed.
        for _ in 0..(args.loop_delay_ms / 500) {
            if tx.is_closed() {
                break;
            }
            sleep(Duration::from_millis(500)).await;
        }

        if tx.is_closed() {
            break;
        }
    }

    // Wait for the gRPC task to finish.
    let _ = grpc_handle.await;
    Ok(())
}

// ---------------------------------------------------------------------------
// Build an AlertEvent from a scenario entry
// ---------------------------------------------------------------------------

fn now_ms() -> i64 {
    SystemTime::now()
        .duration_since(UNIX_EPOCH)
        .unwrap_or_default()
        .as_millis() as i64
}

fn build_alert(entry: &EventEntry, node_name: &str, scenario_node: &str) -> AlertEvent {
    // Prefer the scenario's node hint; fall back to the CLI --node-name.
    let effective_node = if scenario_node.is_empty() {
        node_name.to_string()
    } else {
        scenario_node.to_string()
    };

    let (behavior, family, process_context, file_context, message, severity) =
        match &entry.kind {
            EventKind::Process {
                process_name,
                pid,
                ppid,
                command_line,
            } => {
                let msg = format!(
                    "process anomaly: {} (pid={} ppid={}) cmd='{}'",
                    process_name, pid, ppid, command_line
                );
                (
                    BehaviorType::ProcessAnomaly as i32,
                    EventFamily::Process as i32,
                    Some(ProcessContext {
                        process_name: process_name.clone(),
                        pid: *pid,
                        ppid: *ppid,
                        command_line: command_line.clone(),
                    }),
                    None,
                    msg,
                    Severity::Medium as i32,
                )
            }
            EventKind::File { path, operation } => {
                let msg = format!(
                    "filesystem event: {} {} on {}",
                    operation, path, effective_node
                );
                (
                    BehaviorType::FilesystemEvent as i32,
                    EventFamily::File as i32,
                    None,
                    Some(FileContext {
                        path: path.clone(),
                        operation: operation.clone(),
                    }),
                    msg,
                    Severity::Medium as i32,
                )
            }
        };

    AlertEvent {
        defender_id: "host-sensor".into(),
        defender_mode: "host".into(),
        node_name: effective_node,
        source_ip: String::new(),
        source_port: 0,
        dest_port: 0,
        behavior,
        severity,
        message,
        timestamp_ms: now_ms(),
        blocked: false,
        event_family: family,
        process_context,
        file_context,
    }
}
