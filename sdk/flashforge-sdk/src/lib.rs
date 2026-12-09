//! Shared Flashforge protocol and lifecycle primitives for desktop and mobile hosts.
//!
//! The SDK has no GUI, Orca, Python, JNI, or asynchronous-runtime dependency.
//! Wire formats are explicit: LAN HTTP, cloud HTTP, and connection messages are
//! not interchangeable. See `docs/PROTOCOL_EVIDENCE.md` for supported contracts.
//!
//! A successful local publication does not establish server acknowledgement or
//! physical printer execution. Hosts must supply those observations separately.

#![forbid(unsafe_code)]

pub mod lifecycle;
pub mod models;
pub mod protocol;
pub mod transport;
