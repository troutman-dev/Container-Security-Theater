// hardened.rs - Active-response defender.
//
// Identical detection logic to naive.rs, but after the block_threshold is
// reached for a given source IP, the connection is immediately closed and an
// escalated (CRITICAL / blocked=true) alert is emitted.  A deny-list is kept
// in memory; any subsequent connection from a blocked IP is silently dropped
// and a brief escalated alert is emitted.

use anyhow::Result;
use std::collections::{HashMap, HashSet};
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

type ProbeCounter = Arc<Mutex<HashMap<String, u32>>>;
type BlockList    = Arc<Mutex<HashSet<String>>>;

pub async fn run(args: Args) -> Result<()> {
    info!("defender-hardened starting on node {}", args.node_name);

    let mut client = TelemetryServiceClient::connect(args.orchestrator_addr.clone()).await?;

    let (tx, rx) = tokio::sync::mpsc::channel::<AlertEvent>(256);
    let stream = ReceiverStream::new(rx);

    tokio::spawn(async move {
        match client.send_alert(stream).await {
            Ok(resp) => info!("orchestrator ack: {:?}", resp.into_inner()),
            Err(e)   => warn!("gRPC send error: {}", e),
        }
    });

    let addr = format!("0.0.0.0:{}", args.listen_port);
    let listener = TcpListener::bind(&addr).await?;
    info!("hardened defender listening on {}", addr);

    let counters: ProbeCounter = Arc::new(Mutex::new(HashMap::new()));
    let block_list: BlockList  = Arc::new(Mutex::new(HashSet::new()));

    let probe_threshold = args.probe_threshold;
    let block_threshold = args.block_threshold;
    let node_name       = args.node_name.clone();

    loop {
        match listener.accept().await {
            Ok((socket, peer)) => {
                // Drop the socket immediately - the connection attempt itself
                // is the signal.  Dropping closes the TCP connection from our
                // side, which is the active-response behaviour.
                drop(socket);

                if let Some(ev) = handle_probe_hardened(
                    peer,
                    args.listen_port,
                    &counters,
                    &block_list,
                    probe_threshold,
                    block_threshold,
                    &node_name,
                ) {
                    let _ = tx.send(ev).await;
                }
            }
            Err(e) => warn!("accept error: {}", e),
        }
    }
}

fn handle_probe_hardened(
    peer: SocketAddr,
    dest_port: u16,
    counters: &ProbeCounter,
    block_list: &BlockList,
    probe_threshold: u32,
    block_threshold: u32,
    node_name: &str,
) -> Option<AlertEvent> {
    let src_ip    = peer.ip().to_string();
    let src_port  = peer.port() as i32;

    // If already blocked, emit a brief escalated alert and return.
    {
        let blocked_set = block_list.lock().unwrap();
        if blocked_set.contains(&src_ip) {
            info!("dropping blocked source {}", src_ip);
            return Some(AlertEvent {
                defender_id:   "defender-hardened".into(),
                defender_mode: "hardened".into(),
                node_name:     node_name.to_string(),
                source_ip:     src_ip.clone(),
                source_port:   src_port,
                dest_port:     dest_port as i32,
                behavior:      BehaviorType::ConnectionSweep as i32,
                severity:      Severity::Critical as i32,
                message:       format!("blocked (deny-list) probe from {} on port {}", src_ip, dest_port),
                timestamp_ms:  now_ms(),
                blocked:       true,
            });
        }
    }

    // Increment probe counter.
    let count = {
        let mut map = counters.lock().unwrap();
        let c = map.entry(src_ip.clone()).or_insert(0);
        *c += 1;
        *c
    };

    if count < probe_threshold {
        return None;
    }

    // Check if this probe tips us over the block threshold.
    let should_block = count >= block_threshold;
    if should_block {
        let mut blocked_set = block_list.lock().unwrap();
        if blocked_set.insert(src_ip.clone()) {
            warn!("adding {} to deny-list after {} probes", src_ip, count);
        }
    }

    let (severity, behavior) = if should_block {
        (Severity::Critical, BehaviorType::ConnectionSweep)
    } else {
        classify_probe(count, probe_threshold)
    };

    let message = if should_block {
        format!(
            "BLOCKED {} after {} probes on port {} - added to deny-list",
            src_ip, count, dest_port
        )
    } else {
        format!(
            "probe #{} from {} on port {} (hardened - monitoring)",
            count, src_ip, dest_port
        )
    };

    info!("{}", message);

    Some(AlertEvent {
        defender_id:   "defender-hardened".into(),
        defender_mode: "hardened".into(),
        node_name:     node_name.to_string(),
        source_ip:     src_ip,
        source_port:   src_port,
        dest_port:     dest_port as i32,
        behavior:      behavior as i32,
        severity:      severity as i32,
        message,
        timestamp_ms:  now_ms(),
        blocked:       should_block,
    })
}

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
