//! Shared Flashforge protocol and lifecycle primitives for desktop and mobile hosts.
//!
//! The default SDK has no GUI, Orca, Python, JNI, or asynchronous-runtime dependency.
//! Optional transport features enable HTTP, MQTT, and explicit LAN discovery.
//! Wire formats are explicit: LAN HTTP, cloud HTTP, and connection messages are
//! not interchangeable. See `docs/PROTOCOL_EVIDENCE.md` for supported contracts.
//!
//! A successful local publication does not establish server acknowledgement or
//! physical printer execution. Hosts must supply those observations separately.

#![forbid(unsafe_code)]

pub mod cloud;
pub mod cloud_services;
pub mod commands;
pub mod connection_events;
pub mod discovery;
pub mod lan;
pub mod lifecycle;
pub mod models;
pub mod presets;
pub mod protocol;
pub mod saved_devices;
pub mod telemetry;
pub mod transport;

#[cfg(feature = "http")]
pub mod http;

#[cfg(feature = "mqtt")]
pub mod mqtt;
