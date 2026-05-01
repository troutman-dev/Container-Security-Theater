// common.rs - Shared utilities used by both the naive and hardened defenders.

use std::time::{SystemTime, UNIX_EPOCH};
use crate::telemetry::{BehaviorType, Severity};

/// Return the current time as Unix epoch milliseconds.
pub fn now_ms() -> i64 {
    SystemTime::now()
        .duration_since(UNIX_EPOCH)
        .unwrap_or_default()
        .as_millis() as i64
}

/// Map a probe count to a (Severity, BehaviorType) pair using simple thresholds.
pub fn classify_probe(count: u32, threshold: u32) -> (Severity, BehaviorType) {
    if count >= threshold * 4 {
        (Severity::Critical, BehaviorType::ConnectionSweep)
    } else if count >= threshold * 2 {
        (Severity::High, BehaviorType::ConnectionSweep)
    } else {
        (Severity::Medium, BehaviorType::PortScan)
    }
}
