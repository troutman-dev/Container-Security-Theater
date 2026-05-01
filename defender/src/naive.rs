// naive.rs - Observe-and-report defender.
//
// Watches inbound TCP probe attempts on the configured listen port, scores
// them against simple thresholds, and emits structured AlertEvents to the
// orchestrator over gRPC.  No active response - this defender only watches.

use anyhow::Result;
use std::collections::HashMap;
use std::net::SocketAddr;
use std::sync::{Arc, Mutex};
use std::time::{SystemTime, UNIX_EPOCH};
use tokio::net::TcpListener;
use tokio_stream::wrappers::ReceiverStream;
use tracing::{info, warn};

use crate::Args;
use crate::telemetry::{
    telemetry_service_client::TelemetryServiceClient, AlertEvent, BehaviorType, Severity,
};

/// Per-source-IP probe counter used for threshold scoring.
type ProbeCounter = Arc<Mutex<HashMap<String, u32>>>;

pub async fn run(args: Args) -> Result<()> {
    info!("defender-naive starting on node {}", args.node_name);

    // Connect to the orchestrator gRPC endpoint.
    let mut client = TelemetryServiceClient::connect(args.orchestrator_addr.clone()).await?;

    // Bounded channel: producers are the TCP accept loop; consumer sends over gRPC.
    let (tx, rx) = tokio::sync::mpsc::channel::<AlertEvent>(256);
    let stream = ReceiverStream::new(rx);

    // Spawn the gRPC send task.
    tokio::spawn(async move {
        match client.send_alert(stream).await {
            Ok(resp) => info!("orchestrator ack: {:?}", resp.into_inner()),
            Err(e)   => warn!("gRPC send error: {}", e),
        }
    });

    // Bind to the watched port.
    let addr = format!("0.0.0.0:{}", args.listen_port);
    let listener = TcpListener::bind(&addr).await?;
    info!("naive defender listening on {}", addr);

    let counters: ProbeCounter = Arc::new(Mutex::new(HashMap::new()));
    let probe_threshold = args.probe_threshold;
    let node_name = args.node_name.clone();

    loop {
        match listener.accept().await {
            Ok((_, peer)) => {
                let event = handle_probe(
                    peer,
                    args.listen_port,
                    &counters,
                    probe_threshold,
                    &node_name,
                    false, // never block in naive mode
                );
                if let Some(ev) = event {
                    let _ = tx.send(ev).await;
                }
            }
            Err(e) => warn!("accept error: {}", e),
        }
    }
}

/// Build an AlertEvent for an inbound probe attempt.
pub fn handle_probe(
    peer: SocketAddr,
    dest_port: u16,
    counters: &ProbeCounter,
    threshold: u32,
    node_name: &str,
    blocked: bool,
) -> Option<AlertEvent> {
    let src_ip = peer.ip().to_string();
    let src_port = peer.port() as i32;

    let count = {
        let mut map = counters.lock().unwrap();
        let c = map.entry(src_ip.clone()).or_insert(0);
        *c += 1;
        *c
    };

    // Only emit an alert once the probe threshold is reached, then on every
    // subsequent probe from the same source.
    if count < threshold {
        return None;
    }

    let (severity, behavior) = classify_probe(count, threshold);

    let message = if blocked {
        format!(
            "blocked probe #{} from {} on port {} (hardened)",
            count, src_ip, dest_port
        )
    } else {
        format!(
            "probe #{} from {} on port {} (naive - observe only)",
            count, src_ip, dest_port
        )
    };

    info!("{}", message);

    Some(AlertEvent {
        defender_id:   "defender-naive".into(),
        defender_mode: "naive".into(),
        node_name:     node_name.to_string(),
        source_ip:     src_ip,
        source_port:   src_port,
        dest_port:     dest_port as i32,
        behavior:      behavior as i32,
        severity:      severity as i32,
        message,
        timestamp_ms:  now_ms(),
        blocked,
    })
}

/// Map probe count to severity / behavior type.
fn classify_probe(count: u32, threshold: u32) -> (Severity, BehaviorType) {
    if count >= threshold * 4 {
        (Severity::Critical, BehaviorType::ConnectionSweep)
    } else if count >= threshold * 2 {
        (Severity::High, BehaviorType::ConnectionSweep)
    } else {
        (Severity::Medium, BehaviorType::PortScan)
    }
}

fn now_ms() -> i64 {
    SystemTime::now()
        .duration_since(UNIX_EPOCH)
        .unwrap_or_default()
        .as_millis() as i64
}
