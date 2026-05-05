// scenario.rs – Scenario YAML deserialization for the host-sensor.

use anyhow::Result;
use serde::Deserialize;
use std::fs;

// ---------------------------------------------------------------------------
// Top-level scenario document
// ---------------------------------------------------------------------------

#[derive(Debug, Deserialize)]
pub struct Scenario {
    pub scenario: String,
    #[serde(default)]
    pub node: String,
    pub events: Vec<EventEntry>,
}

impl Scenario {
    pub fn load(path: &str) -> Result<Self> {
        let raw = fs::read_to_string(path)?;
        let s: Scenario = serde_yaml::from_str(&raw)?;
        Ok(s)
    }
}

// ---------------------------------------------------------------------------
// Per-event entry
// ---------------------------------------------------------------------------

#[derive(Debug, Deserialize)]
pub struct EventEntry {
    pub family: Family,
    pub event_type: String,
    #[serde(default)]
    pub delay_ms: u64,
    #[serde(flatten)]
    pub kind: EventKind,
}

#[derive(Debug, Deserialize, Clone, PartialEq)]
#[serde(rename_all = "lowercase")]
pub enum Family {
    Process,
    File,
}

// Flattened variant – fields are deserialized from the same map level as the
// parent EventEntry, so YAML entries do not need a nested object.
#[derive(Debug, Deserialize)]
#[serde(untagged)]
pub enum EventKind {
    Process {
        process_name: String,
        pid: i32,
        ppid: i32,
        command_line: String,
    },
    File {
        path: String,
        operation: String,
    },
}
