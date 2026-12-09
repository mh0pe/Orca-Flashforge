//! Bounded codecs for the desktop plug-in's IPv4 UDP discovery contract.
//!
//! Generic callers supply probe bytes 6 and 7 explicitly. A named profile also
//! provides a canonical zero tail for the exact retained firmware whose normal
//! receiver does not interpret the probe payload. The profile is supported by
//! static original-code evidence, not a physical-printer execution result.

use serde::{Deserialize, Serialize};
use std::net::{Ipv4Addr, SocketAddrV4};
use thiserror::Error;

pub const PROBE_BYTES: usize = 8;
pub const LEGACY_RESPONSE_BYTES: usize = 276;
pub const EXTENDED_RESPONSE_BYTES: usize = 280;
/// The receive size used by the recovered desktop discovery implementation.
pub const MAX_RESPONSE_BYTES: usize = 1472;
pub const MULTICAST_TARGET: SocketAddrV4 = SocketAddrV4::new(Ipv4Addr::new(225, 0, 0, 9), 19000);
pub const BROADCAST_PORT: u16 = 48899;

/// An explicit probe policy supported by a particular retained receiver.
///
/// Profiles are never selected from an unauthenticated advertisement. Callers
/// select the profile only when its artifact scope matches their device.
#[derive(Debug, Clone, Copy, PartialEq, Eq, Serialize, Deserialize)]
pub enum ProbeProfile {
    /// The retained Creator 5 Pro firmware with the exact SHA-256 returned by
    /// [`Self::firmware_sha256`]. Its normal receiver logs the datagram payload
    /// and replies to the UDP source endpoint without parsing its bytes.
    #[serde(rename = "creator5_pro_firmware_43fd21")]
    Creator5ProFirmware43fd21,
}

impl ProbeProfile {
    /// Canonical bytes chosen by this SDK for the named receiver.
    /// Zero has no assigned protocol meaning; this receiver ignores the tail.
    pub const fn trailing_bytes(self) -> [u8; 2] {
        match self {
            Self::Creator5ProFirmware43fd21 => [0, 0],
        }
    }

    /// Exact original firmware identity supporting this profile's scope.
    pub const fn firmware_sha256(self) -> &'static str {
        match self {
            Self::Creator5ProFirmware43fd21 => {
                "43fd21cd0a7566e7580b42ddb0024bc9d92f4fed2d32fb93f4c2b3cdd6c8c81d"
            }
        }
    }
}

#[derive(Debug, Error)]
pub enum DiscoveryError {
    #[error("discovery response length {actual} is outside {minimum}..={maximum}")]
    InvalidLength {
        actual: usize,
        minimum: usize,
        maximum: usize,
    },
    #[error("discovery response has an unrecognized signature")]
    InvalidSignature,
    #[error("invalid discovery field {field}: {reason}")]
    InvalidField {
        field: &'static str,
        reason: &'static str,
    },
    #[error("invalid discovery configuration: {0}")]
    InvalidConfiguration(&'static str),
    #[error("discovery was cancelled")]
    Cancelled,
    #[error("discovery socket operation failed: {0}")]
    Io(#[from] std::io::Error),
}

/// An unauthenticated device advertisement. Pairing values are not present.
#[derive(Debug, Clone, PartialEq, Eq, Serialize, Deserialize)]
pub struct DiscoveredDevice {
    pub serial_number: String,
    pub name: String,
    /// Taken from the UDP sender, never from an address embedded in the frame.
    pub ip_address: Ipv4Addr,
    pub port: u16,
    pub vendor_id: u16,
    pub product_id: u16,
    /// 0 LAN, 1 WAN; future byte values remain available to callers.
    pub connection_mode: u8,
    /// 0 unbound, 1 bound; future byte values remain available to callers.
    pub binding_status: u8,
    /// Available only when the extended response carries its second signature.
    /// Known values are 0 old binding and 1 MQTT binding.
    pub binding_type: Option<u8>,
}

/// Encodes IPv4 bytes followed by a big-endian reply port and two caller-owned
/// bytes. The retained sender establishes the first six bytes and total length.
pub fn encode_probe(reply_to: SocketAddrV4, trailing_bytes: [u8; 2]) -> [u8; PROBE_BYTES] {
    let mut probe = [0; PROBE_BYTES];
    probe[..4].copy_from_slice(&reply_to.ip().octets());
    probe[4..6].copy_from_slice(&reply_to.port().to_be_bytes());
    probe[6..].copy_from_slice(&trailing_bytes);
    probe
}

/// Encodes the existing eight-byte sender format using an explicit receiver
/// profile. The first six bytes still carry the chosen local reply endpoint.
pub fn encode_probe_for_profile(
    reply_to: SocketAddrV4,
    profile: ProbeProfile,
) -> [u8; PROBE_BYTES] {
    encode_probe(reply_to, profile.trailing_bytes())
}

/// Decodes normal legacy and extended advertisements using bounded field reads.
/// SDK policy requires terminated UTF-8 name/serial fields and a nonzero port.
pub fn decode_response(input: &[u8], sender: Ipv4Addr) -> Result<DiscoveredDevice, DiscoveryError> {
    if !(LEGACY_RESPONSE_BYTES..=MAX_RESPONSE_BYTES).contains(&input.len()) {
        return Err(DiscoveryError::InvalidLength {
            actual: input.len(),
            minimum: LEGACY_RESPONSE_BYTES,
            maximum: MAX_RESPONSE_BYTES,
        });
    }
    if read_u16(input, 140) != 0x5a02 {
        return Err(DiscoveryError::InvalidSignature);
    }
    let port = read_u16(input, 142);
    if port == 0 {
        return Err(DiscoveryError::InvalidField {
            field: "port",
            reason: "must be nonzero",
        });
    }
    let serial_number = terminated_string(&input[146..274], "serial_number")?;
    if serial_number.is_empty() {
        return Err(DiscoveryError::InvalidField {
            field: "serial_number",
            reason: "must not be empty",
        });
    }
    Ok(DiscoveredDevice {
        serial_number,
        name: terminated_string(&input[..128], "name")?,
        ip_address: sender,
        port,
        vendor_id: read_u16(input, 134),
        product_id: read_u16(input, 136),
        connection_mode: input[144],
        binding_status: input[145],
        binding_type: if input.len() >= EXTENDED_RESPONSE_BYTES && read_u16(input, 274) == 0x5a02 {
            Some(input[276])
        } else {
            None
        },
    })
}

fn read_u16(input: &[u8], offset: usize) -> u16 {
    u16::from_be_bytes([input[offset], input[offset + 1]])
}

fn terminated_string(bytes: &[u8], field: &'static str) -> Result<String, DiscoveryError> {
    let length = bytes
        .iter()
        .position(|byte| *byte == 0)
        .ok_or(DiscoveryError::InvalidField {
            field,
            reason: "must terminate within its 128-byte field",
        })?;
    std::str::from_utf8(&bytes[..length])
        .map(str::to_owned)
        .map_err(|_| DiscoveryError::InvalidField {
            field,
            reason: "must contain UTF-8",
        })
}

/// Explicit local interface and destinations for one bounded discovery attempt.
#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct DiscoveryConfig {
    /// A concrete local IPv4 address. Port 0 requests an available local port.
    pub bind_address: SocketAddrV4,
    /// One to sixteen explicitly chosen destinations. Sent once per entry.
    pub targets: Vec<SocketAddrV4>,
    /// Explicit bytes for the generic sender contract. A named receiver profile
    /// can supply them through [`Self::for_profile`].
    pub probe_trailing_bytes: [u8; 2],
    /// A total deadline in milliseconds, in 1..=60000.
    pub timeout_ms: u64,
    /// Maximum distinct sender addresses retained, in 1..=4096.
    pub max_devices: usize,
    /// Maximum received datagrams, including invalid and duplicate ones.
    pub max_datagrams: usize,
}

impl DiscoveryConfig {
    /// Chooses only the probe tail from an explicit receiver profile. The host
    /// still chooses the interface, destinations, deadline and result bounds.
    /// Validation is performed by `discover` before opening a socket.
    pub fn for_profile(
        profile: ProbeProfile,
        bind_address: SocketAddrV4,
        targets: Vec<SocketAddrV4>,
        timeout_ms: u64,
        max_devices: usize,
        max_datagrams: usize,
    ) -> Self {
        Self {
            bind_address,
            targets,
            probe_trailing_bytes: profile.trailing_bytes(),
            timeout_ms,
            max_devices,
            max_datagrams,
        }
    }
}

#[derive(Debug, Default, Clone, PartialEq, Eq, Serialize, Deserialize)]
pub struct DiscoveryReport {
    pub devices: Vec<DiscoveredDevice>,
    pub rejected_datagrams: usize,
    pub duplicate_datagrams: usize,
    pub device_limit_reached: bool,
    pub datagram_limit_reached: bool,
}

/// Performs one synchronous attempt on the explicitly configured interface.
/// Use a host worker. Cancellation is checked between bounded receive waits.
/// Results are advertisements, not authenticated device identities.
#[cfg(feature = "discovery")]
pub fn discover(
    config: &DiscoveryConfig,
    cancellation: &crate::transport::CancellationToken,
) -> Result<DiscoveryReport, DiscoveryError> {
    use std::collections::BTreeSet;
    use std::net::{SocketAddr, UdpSocket};
    use std::time::{Duration, Instant};

    validate_config(config)?;
    if cancellation.is_cancelled() {
        return Err(DiscoveryError::Cancelled);
    }
    let socket = UdpSocket::bind(config.bind_address)?;
    socket.set_broadcast(true)?;
    socket.set_multicast_ttl_v4(1)?;
    let SocketAddr::V4(reply_to) = socket.local_addr()? else {
        return Err(DiscoveryError::InvalidConfiguration(
            "an IPv4 socket is required",
        ));
    };
    let probe = encode_probe(reply_to, config.probe_trailing_bytes);
    let deadline = Instant::now() + Duration::from_millis(config.timeout_ms);
    for target in &config.targets {
        if cancellation.is_cancelled() {
            return Err(DiscoveryError::Cancelled);
        }
        let remaining = deadline.saturating_duration_since(Instant::now());
        if remaining.is_zero() {
            return Ok(DiscoveryReport::default());
        }
        socket.set_write_timeout(Some(remaining.min(Duration::from_millis(20))))?;
        socket.send_to(&probe, target)?;
    }
    let mut report = DiscoveryReport::default();
    let mut senders = BTreeSet::new();
    let mut received = 0;
    let mut buffer = [0; MAX_RESPONSE_BYTES + 1];
    while Instant::now() < deadline {
        if cancellation.is_cancelled() {
            return Err(DiscoveryError::Cancelled);
        }
        let remaining = deadline.saturating_duration_since(Instant::now());
        if remaining.is_zero() {
            break;
        }
        socket.set_read_timeout(Some(remaining.min(Duration::from_millis(20))))?;
        match socket.recv_from(&mut buffer) {
            Ok((length, sender)) => {
                received += 1;
                let parsed = match sender {
                    SocketAddr::V4(sender) => decode_response(&buffer[..length], *sender.ip()),
                    SocketAddr::V6(_) => Err(DiscoveryError::InvalidConfiguration(
                        "unexpected IPv6 datagram",
                    )),
                };
                match parsed {
                    Ok(device) if senders.insert(device.ip_address) => report.devices.push(device),
                    Ok(_) => report.duplicate_datagrams += 1,
                    Err(_) => report.rejected_datagrams += 1,
                }
                report.device_limit_reached = report.devices.len() >= config.max_devices;
                report.datagram_limit_reached = received >= config.max_datagrams;
                if report.device_limit_reached || report.datagram_limit_reached {
                    break;
                }
            }
            Err(error)
                if matches!(
                    error.kind(),
                    std::io::ErrorKind::WouldBlock
                        | std::io::ErrorKind::TimedOut
                        | std::io::ErrorKind::Interrupted
                ) => {}
            Err(error) => return Err(error.into()),
        }
    }
    Ok(report)
}

#[cfg(feature = "discovery")]
fn validate_config(config: &DiscoveryConfig) -> Result<(), DiscoveryError> {
    let ip = config.bind_address.ip();
    if ip.is_unspecified() || ip.is_multicast() || ip.is_broadcast() {
        return Err(DiscoveryError::InvalidConfiguration(
            "bind address must be a concrete local unicast IPv4 address",
        ));
    }
    if config.targets.is_empty() || config.targets.len() > 16 {
        return Err(DiscoveryError::InvalidConfiguration(
            "one to sixteen explicit targets are required",
        ));
    }
    if config
        .targets
        .iter()
        .any(|target| target.port() == 0 || target.ip().is_unspecified())
    {
        return Err(DiscoveryError::InvalidConfiguration(
            "targets must have a nonzero port and specified address",
        ));
    }
    if !(1..=60000).contains(&config.timeout_ms) {
        return Err(DiscoveryError::InvalidConfiguration(
            "timeout_ms must be in 1..=60000",
        ));
    }
    if !(1..=4096).contains(&config.max_devices) || !(1..=65536).contains(&config.max_datagrams) {
        return Err(DiscoveryError::InvalidConfiguration(
            "device limit must be in 1..=4096 and datagram limit in 1..=65536",
        ));
    }
    Ok(())
}
