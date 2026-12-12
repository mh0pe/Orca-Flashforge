//! Bounded MQTT 3.1.1 transport with verified TLS and an owned event worker.
//!
//! Publications default to QoS 0 and are never replayed after reconnect. Local acceptance
//! is not a broker acknowledgement or a printer result. Desired subscriptions
//! are restored on each fresh connection. See docs/MQTT.md for host obligations.

use crate::transport::{
    CancellationToken, LocalReceipt, PublishTransport, Topic, TransportError, TransportErrorKind,
};
use rumqttc::{
    AsyncClient, ConnectReturnCode, ConnectionError, Event, EventLoop, MqttOptions, Outgoing,
    Packet, QoS, SubscribeReasonCode, TlsConfiguration, Transport,
};
use serde::Serialize;
use std::{
    collections::{HashMap, HashSet, VecDeque},
    fmt,
    io::BufReader,
    sync::{
        Arc, Mutex,
        atomic::{AtomicBool, AtomicU64, Ordering},
        mpsc::{self, Receiver, SyncSender, TryRecvError, TrySendError},
    },
    thread::{self, JoinHandle},
    time::{Duration, Instant},
};
use thiserror::Error;
use tokio::sync::{Notify, mpsc as async_mpsc};

const WAIT_QUANTUM: Duration = Duration::from_millis(10);
const MAX_QUEUE_CAPACITY: usize = 4096;
const MAX_PACKET_BYTES: usize = 16 * 1024 * 1024;
const MAX_SUBSCRIPTIONS: usize = 1024;
const MAX_INFLIGHT: u16 = 32;

#[derive(Clone)]
pub struct MqttCredentials {
    username: String,
    password: String,
}

impl MqttCredentials {
    pub fn new(
        username: impl Into<String>,
        password: impl Into<String>,
    ) -> Result<Self, MqttError> {
        let username = username.into();
        let password = password.into();
        validate_mqtt_string(&username, false)?;
        if password.len() > u16::MAX as usize {
            return Err(MqttError::Configuration("password exceeds MQTT byte limit"));
        }
        Ok(Self { username, password })
    }
}

impl fmt::Debug for MqttCredentials {
    fn fmt(&self, f: &mut fmt::Formatter<'_>) -> fmt::Result {
        f.write_str("MqttCredentials { username: [REDACTED], password: [REDACTED] }")
    }
}

#[derive(Clone)]
enum Security {
    Tls { custom_ca_pem: Option<Vec<u8>> },
    Plaintext,
}

#[derive(Clone)]
pub struct MqttEndpoint {
    host: String,
    port: u16,
    security: Security,
}

impl MqttEndpoint {
    pub fn tls(host: impl Into<String>, port: u16) -> Result<Self, MqttError> {
        Self::build(
            host.into(),
            port,
            Security::Tls {
                custom_ca_pem: None,
            },
        )
    }

    /// Trusts the supplied PEM CA set instead of the public root set.
    /// Certificate-chain and hostname verification remain enabled.
    pub fn tls_with_ca(
        host: impl Into<String>,
        port: u16,
        ca_pem: impl Into<Vec<u8>>,
    ) -> Result<Self, MqttError> {
        let ca_pem = ca_pem.into();
        if ca_pem.is_empty() || ca_pem.len() > MAX_PACKET_BYTES {
            return Err(MqttError::Configuration("invalid custom CA bundle size"));
        }
        Self::build(
            host.into(),
            port,
            Security::Tls {
                custom_ca_pem: Some(ca_pem),
            },
        )
    }

    /// Explicit plaintext transport for a caller-selected LAN or test broker.
    pub fn plaintext(host: impl Into<String>, port: u16) -> Result<Self, MqttError> {
        Self::build(host.into(), port, Security::Plaintext)
    }

    fn build(host: String, port: u16, security: Security) -> Result<Self, MqttError> {
        if host.is_empty()
            || host.len() > 253
            || host.chars().any(char::is_whitespace)
            || host.contains(['/', '\\', '\0', '@', '?', '#'])
            || port == 0
        {
            return Err(MqttError::Configuration("invalid broker host or port"));
        }
        Ok(Self {
            host,
            port,
            security,
        })
    }

    pub fn host(&self) -> &str {
        &self.host
    }

    pub const fn port(&self) -> u16 {
        self.port
    }

    pub fn uses_tls(&self) -> bool {
        matches!(self.security, Security::Tls { .. })
    }
}

impl fmt::Debug for MqttEndpoint {
    fn fmt(&self, f: &mut fmt::Formatter<'_>) -> fmt::Result {
        f.debug_struct("MqttEndpoint")
            .field("host", &self.host)
            .field("port", &self.port)
            .field("tls", &self.uses_tls())
            .finish()
    }
}

#[derive(Clone, Copy, Debug, PartialEq, Eq, Serialize)]
#[serde(rename_all = "snake_case")]
pub enum MqttQos {
    AtMostOnce,
    AtLeastOnce,
    ExactlyOnce,
}

impl From<MqttQos> for QoS {
    fn from(value: MqttQos) -> Self {
        match value {
            MqttQos::AtMostOnce => Self::AtMostOnce,
            MqttQos::AtLeastOnce => Self::AtLeastOnce,
            MqttQos::ExactlyOnce => Self::ExactlyOnce,
        }
    }
}

impl From<QoS> for MqttQos {
    fn from(value: QoS) -> Self {
        match value {
            QoS::AtMostOnce => Self::AtMostOnce,
            QoS::AtLeastOnce => Self::AtLeastOnce,
            QoS::ExactlyOnce => Self::ExactlyOnce,
        }
    }
}

#[derive(Clone, Debug, PartialEq, Eq, Serialize)]
pub struct Subscription {
    filter: String,
    qos: MqttQos,
}

impl Subscription {
    pub fn new(filter: impl Into<String>, qos: MqttQos) -> Result<Self, MqttError> {
        let filter = filter.into();
        validate_filter(&filter)?;
        Ok(Self { filter, qos })
    }

    pub fn filter(&self) -> &str {
        &self.filter
    }

    pub const fn qos(&self) -> MqttQos {
        self.qos
    }
}

#[derive(Clone, Debug)]
pub struct ReconnectPolicy {
    pub initial_delay: Duration,
    pub maximum_delay: Duration,
    /// Consecutive failures without a successful connection. None retries until stopped.
    pub maximum_attempts: Option<u32>,
}

impl Default for ReconnectPolicy {
    fn default() -> Self {
        Self {
            initial_delay: Duration::from_millis(250),
            maximum_delay: Duration::from_secs(30),
            maximum_attempts: Some(10),
        }
    }
}

#[derive(Clone)]
pub struct MqttConfig {
    pub endpoint: MqttEndpoint,
    pub client_id: String,
    pub credentials: Option<MqttCredentials>,
    pub subscriptions: Vec<Subscription>,
    pub request_capacity: usize,
    pub event_capacity: usize,
    pub max_packet_bytes: usize,
    pub command_timeout: Duration,
    pub connection_timeout: Duration,
    pub shutdown_timeout: Duration,
    pub keep_alive: Duration,
    pub reconnect: ReconnectPolicy,
}

impl MqttConfig {
    pub fn new(endpoint: MqttEndpoint, client_id: impl Into<String>) -> Self {
        Self {
            endpoint,
            client_id: client_id.into(),
            credentials: None,
            subscriptions: Vec::new(),
            request_capacity: 32,
            event_capacity: 128,
            max_packet_bytes: 256 * 1024,
            command_timeout: Duration::from_secs(3),
            connection_timeout: Duration::from_secs(10),
            shutdown_timeout: Duration::from_secs(3),
            keep_alive: Duration::from_secs(20),
            reconnect: ReconnectPolicy::default(),
        }
    }

    fn options(&self) -> Result<MqttOptions, MqttError> {
        validate_mqtt_string(&self.client_id, true)?;
        if !(1..=MAX_QUEUE_CAPACITY).contains(&self.request_capacity)
            || !(1..=MAX_QUEUE_CAPACITY).contains(&self.event_capacity)
        {
            return Err(MqttError::Configuration("queue capacity is out of range"));
        }
        if !(128..=MAX_PACKET_BYTES).contains(&self.max_packet_bytes)
            || self.subscriptions.len() > MAX_SUBSCRIPTIONS
        {
            return Err(MqttError::Configuration(
                "packet or subscription limit is out of range",
            ));
        }
        for duration in [
            self.command_timeout,
            self.connection_timeout,
            self.shutdown_timeout,
            self.reconnect.initial_delay,
            self.reconnect.maximum_delay,
        ] {
            if duration < Duration::from_millis(1) || duration > Duration::from_secs(86_400) {
                return Err(MqttError::Configuration("timeout is out of range"));
            }
        }
        if self.keep_alive < Duration::from_secs(1)
            || self.keep_alive > Duration::from_secs(u16::MAX.into())
            || self.keep_alive.subsec_nanos() != 0
            || self.reconnect.maximum_delay < self.reconnect.initial_delay
            || self.reconnect.maximum_attempts == Some(0)
        {
            return Err(MqttError::Configuration(
                "invalid keepalive or reconnect policy",
            ));
        }
        let mut filters = HashSet::with_capacity(self.subscriptions.len());
        for subscription in &self.subscriptions {
            if !filters.insert(subscription.filter.as_str()) {
                return Err(MqttError::Configuration(
                    "initial subscription filters must be unique",
                ));
            }
            if subscription.filter.len() + 10 > self.max_packet_bytes {
                return Err(MqttError::Configuration(
                    "subscription exceeds packet limit",
                ));
            }
        }
        let credential_bytes = self
            .credentials
            .as_ref()
            .map_or(0, |value| value.username.len() + value.password.len() + 4);
        if self.client_id.len() + credential_bytes + 17 > self.max_packet_bytes {
            return Err(MqttError::Configuration(
                "CONNECT exceeds configured packet limit",
            ));
        }
        let mut options =
            MqttOptions::new(&self.client_id, &self.endpoint.host, self.endpoint.port);
        options
            .set_clean_session(true)
            .set_keep_alive(self.keep_alive)
            .set_max_packet_size(self.max_packet_bytes, self.max_packet_bytes)
            .set_inflight(MAX_INFLIGHT);
        if let Some(credentials) = &self.credentials {
            options.set_credentials(&credentials.username, &credentials.password);
        }
        match &self.endpoint.security {
            Security::Plaintext => {
                options.set_transport(Transport::Tcp);
            }
            Security::Tls { custom_ca_pem } => {
                let mut roots = rustls::RootCertStore::empty();
                if let Some(pem) = custom_ca_pem {
                    let certificates = rustls_pemfile::certs(&mut BufReader::new(pem.as_slice()))
                        .collect::<Result<Vec<_>, _>>()
                        .map_err(|_| MqttError::Configuration("invalid CA PEM"))?;
                    if certificates.is_empty() {
                        return Err(MqttError::Configuration("CA PEM contains no certificates"));
                    }
                    for certificate in certificates {
                        roots
                            .add(certificate)
                            .map_err(|_| MqttError::Configuration("invalid CA certificate"))?;
                    }
                } else {
                    roots.extend(webpki_roots::TLS_SERVER_ROOTS.iter().cloned());
                }
                let tls = rustls::ClientConfig::builder_with_provider(Arc::new(ring_provider()))
                    .with_safe_default_protocol_versions()
                    .map_err(|_| MqttError::Configuration("TLS protocol configuration failed"))?
                    .with_root_certificates(roots)
                    .with_no_client_auth();
                options.set_transport(Transport::Tls(TlsConfiguration::Rustls(Arc::new(tls))));
            }
        }
        Ok(options)
    }
}

impl fmt::Debug for MqttConfig {
    fn fmt(&self, f: &mut fmt::Formatter<'_>) -> fmt::Result {
        f.debug_struct("MqttConfig")
            .field("endpoint", &self.endpoint)
            .field("client_id", &"[REDACTED]")
            .field("credentials", &self.credentials)
            .field("subscriptions", &self.subscriptions.len())
            .field("request_capacity", &self.request_capacity)
            .field("event_capacity", &self.event_capacity)
            .field("max_packet_bytes", &self.max_packet_bytes)
            .finish_non_exhaustive()
    }
}

#[derive(Clone, Copy, Debug, PartialEq, Eq, Serialize)]
#[serde(rename_all = "snake_case")]
pub enum DisconnectKind {
    Network,
    Timeout,
    Tls,
    Protocol,
    Rejected,
    Unavailable,
}

#[derive(Clone, Copy, Debug, PartialEq, Eq, Serialize)]
#[serde(rename_all = "snake_case")]
pub enum StopReason {
    Requested,
    EventQueueOverflow,
    EventConsumerDropped,
    CommandChannelClosed,
    ConnectionRejected,
    RetryLimit,
    CounterExhausted,
    RuntimeFailed,
}

#[derive(Clone, Debug, Error, PartialEq, Eq)]
pub enum MqttError {
    #[error("MQTT configuration: {0}")]
    Configuration(&'static str),
    #[error("MQTT worker could not start")]
    WorkerStartup,
    #[error("MQTT operation timed out")]
    Timeout,
    #[error("MQTT operation was cancelled")]
    Cancelled,
    #[error("MQTT worker stopped: {0:?}")]
    WorkerStopped(StopReason),
    #[error("MQTT worker panicked")]
    WorkerPanicked,
}

#[derive(Clone, Debug, PartialEq, Eq, Serialize)]
pub struct MqttStatus {
    pub connected: bool,
    pub connection_epoch: Option<u64>,
    pub stop_reason: Option<StopReason>,
}

#[derive(Clone, PartialEq, Eq, Serialize)]
pub struct MqttMessage {
    pub connection_epoch: u64,
    pub topic: String,
    pub payload: Vec<u8>,
    pub qos: MqttQos,
    pub retained: bool,
}

impl fmt::Debug for MqttMessage {
    fn fmt(&self, f: &mut fmt::Formatter<'_>) -> fmt::Result {
        f.debug_struct("MqttMessage")
            .field("connection_epoch", &self.connection_epoch)
            .field("topic", &self.topic)
            .field("payload_bytes", &self.payload.len())
            .field("qos", &self.qos)
            .field("retained", &self.retained)
            .finish()
    }
}

#[derive(Clone, Debug, PartialEq, Eq, Serialize)]
#[serde(tag = "kind", content = "data", rename_all = "snake_case")]
pub enum MqttEvent {
    Connected {
        connection_epoch: u64,
    },
    Disconnected {
        connection_epoch: Option<u64>,
        reason: DisconnectKind,
        retry_after_millis: Option<u64>,
    },
    SubscriptionAcknowledged {
        connection_epoch: u64,
        packet_id: u16,
        accepted: bool,
    },
    UnsubscriptionAcknowledged {
        connection_epoch: u64,
        packet_id: u16,
    },
    /// MQTT broker acknowledgement, separate from device/application acceptance.
    PublicationAcknowledged {
        connection_epoch: u64,
        packet_id: u16,
        local_message_id: String,
        qos: MqttQos,
    },
    Message(MqttMessage),
}

struct Shared {
    connected: AtomicBool,
    epoch: AtomicU64,
    stop: AtomicBool,
    stop_reason: Mutex<Option<StopReason>>,
    wake: Notify,
}

impl Shared {
    fn stop(&self, reason: StopReason) {
        let mut stored = self.stop_reason.lock().unwrap_or_else(|p| p.into_inner());
        if stored.is_none() {
            *stored = Some(reason);
        }
        self.connected.store(false, Ordering::Release);
        self.stop.store(true, Ordering::Release);
        self.wake.notify_one();
    }

    fn status(&self) -> MqttStatus {
        let epoch = self.epoch.load(Ordering::Acquire);
        MqttStatus {
            connected: self.connected.load(Ordering::Acquire),
            connection_epoch: (epoch != 0).then_some(epoch),
            stop_reason: *self.stop_reason.lock().unwrap_or_else(|p| p.into_inner()),
        }
    }
}

struct WorkerHandle {
    handle: Option<JoinHandle<()>>,
    joined_successfully: Option<bool>,
}

pub struct MqttAdapter {
    commands: async_mpsc::Sender<Command>,
    shared: Arc<Shared>,
    worker: Mutex<WorkerHandle>,
    next_request: AtomicU64,
    command_timeout: Duration,
    shutdown_timeout: Duration,
    max_packet_bytes: usize,
}

impl fmt::Debug for MqttAdapter {
    fn fmt(&self, f: &mut fmt::Formatter<'_>) -> fmt::Result {
        f.debug_struct("MqttAdapter")
            .field("status", &self.status())
            .finish_non_exhaustive()
    }
}

pub struct MqttEvents {
    receiver: Receiver<MqttEvent>,
    shared: Arc<Shared>,
}

impl MqttEvents {
    pub fn try_recv(&self) -> Result<Option<MqttEvent>, MqttError> {
        match self.receiver.try_recv() {
            Ok(event) => Ok(Some(event)),
            Err(TryRecvError::Empty) => Ok(None),
            Err(TryRecvError::Disconnected) => Err(self.stopped_error()),
        }
    }

    pub fn recv_timeout(&self, timeout: Duration) -> Result<MqttEvent, MqttError> {
        match self.receiver.recv_timeout(timeout) {
            Ok(event) => Ok(event),
            Err(mpsc::RecvTimeoutError::Timeout) => Err(MqttError::Timeout),
            Err(mpsc::RecvTimeoutError::Disconnected) => Err(self.stopped_error()),
        }
    }

    fn stopped_error(&self) -> MqttError {
        MqttError::WorkerStopped(
            self.shared
                .status()
                .stop_reason
                .unwrap_or(StopReason::RuntimeFailed),
        )
    }
}

impl Drop for MqttEvents {
    fn drop(&mut self) {
        self.shared.stop(StopReason::EventConsumerDropped);
    }
}

enum CommandKind {
    Publish {
        topic: String,
        payload: Vec<u8>,
        qos: MqttQos,
    },
    Subscribe(Subscription),
    Unsubscribe(String),
}

#[derive(Default)]
struct Publications {
    pending: VecDeque<(String, MqttQos)>,
    inflight: HashMap<u16, (String, MqttQos)>,
}

struct Command {
    kind: CommandKind,
    epoch: u64,
    request_id: u64,
    deadline: Instant,
    cancellation: CancellationToken,
    response: SyncSender<Result<LocalReceipt, TransportError>>,
}

impl MqttAdapter {
    /// Starts an owned worker and returns a separately consumable event receiver.
    /// Initial connection progress is asynchronous.
    pub fn start(config: MqttConfig) -> Result<(Self, MqttEvents), MqttError> {
        let options = config.options()?;
        let shared = Arc::new(Shared {
            connected: AtomicBool::new(false),
            epoch: AtomicU64::new(0),
            stop: AtomicBool::new(false),
            stop_reason: Mutex::new(None),
            wake: Notify::new(),
        });
        let (commands, receiver) = async_mpsc::channel(config.request_capacity);
        let (events, event_receiver) = mpsc::sync_channel(config.event_capacity);
        let worker_shared = Arc::clone(&shared);
        let command_timeout = config.command_timeout;
        let shutdown_timeout = config.shutdown_timeout;
        let max_packet_bytes = config.max_packet_bytes;
        let handle = thread::Builder::new()
            .name("flashforge-mqtt".into())
            .spawn(move || {
                let runtime = tokio::runtime::Builder::new_current_thread()
                    .enable_all()
                    .build();
                match runtime {
                    Ok(runtime) => {
                        runtime.block_on(run_worker(
                            config,
                            options,
                            receiver,
                            events,
                            Arc::clone(&worker_shared),
                        ));
                        // A cancelled OS DNS lookup may still occupy a Tokio blocking task.
                        // Do not let runtime destruction make joining our event worker unbounded.
                        runtime.shutdown_timeout(Duration::from_millis(100));
                    }
                    Err(_) => worker_shared.stop(StopReason::RuntimeFailed),
                }
            })
            .map_err(|_| MqttError::WorkerStartup)?;
        Ok((
            Self {
                commands,
                shared: Arc::clone(&shared),
                worker: Mutex::new(WorkerHandle {
                    handle: Some(handle),
                    joined_successfully: None,
                }),
                next_request: AtomicU64::new(1),
                command_timeout,
                shutdown_timeout,
                max_packet_bytes,
            },
            MqttEvents {
                receiver: event_receiver,
                shared,
            },
        ))
    }

    pub fn status(&self) -> MqttStatus {
        self.shared.status()
    }

    /// Waits only for CONNACK, not for subscription acknowledgement.
    pub fn wait_connected(
        &self,
        timeout: Duration,
        cancellation: &CancellationToken,
    ) -> Result<u64, MqttError> {
        let deadline = Instant::now()
            .checked_add(timeout)
            .ok_or(MqttError::Timeout)?;
        loop {
            if cancellation.is_cancelled() {
                return Err(MqttError::Cancelled);
            }
            let status = self.status();
            if let Some(reason) = status.stop_reason {
                return Err(MqttError::WorkerStopped(reason));
            }
            if status.connected {
                if let Some(epoch) = status.connection_epoch {
                    return Ok(epoch);
                }
            }
            wait_until(deadline).map_err(|_| MqttError::Timeout)?;
        }
    }

    pub fn publish_message(
        &self,
        topic: &Topic,
        payload: &[u8],
        cancellation: &CancellationToken,
    ) -> Result<LocalReceipt, TransportError> {
        self.publish_message_with_qos(topic, payload, MqttQos::AtMostOnce, cancellation)
    }

    /// Selects the protocol QoS explicitly. The receipt still means local admission.
    /// QoS 1 PUBACK and QoS 2 PUBCOMP arrive as correlated broker-ack events.
    /// Neither unacknowledged nor queued publications survive a reconnect.
    pub fn publish_message_with_qos(
        &self,
        topic: &Topic,
        payload: &[u8],
        qos: MqttQos,
        cancellation: &CancellationToken,
    ) -> Result<LocalReceipt, TransportError> {
        let size = topic
            .as_str()
            .len()
            .checked_add(payload.len())
            .and_then(|n| n.checked_add(8));
        if size.is_none_or(|n| n > self.max_packet_bytes) {
            return Err(TransportError::not_sent(
                TransportErrorKind::Rejected,
                "MQTT publication exceeds configured packet limit",
            ));
        }
        self.command(
            CommandKind::Publish {
                topic: topic.as_str().to_owned(),
                payload: payload.to_owned(),
                qos,
            },
            cancellation,
        )
    }

    pub fn subscribe(
        &self,
        subscription: Subscription,
        cancellation: &CancellationToken,
    ) -> Result<LocalReceipt, TransportError> {
        if subscription.filter.len() + 10 > self.max_packet_bytes {
            return Err(TransportError::not_sent(
                TransportErrorKind::Rejected,
                "MQTT subscription exceeds configured packet limit",
            ));
        }
        self.command(CommandKind::Subscribe(subscription), cancellation)
    }

    pub fn unsubscribe(
        &self,
        filter: &str,
        cancellation: &CancellationToken,
    ) -> Result<LocalReceipt, TransportError> {
        validate_filter(filter).map_err(|_| {
            TransportError::not_sent(TransportErrorKind::Rejected, "invalid MQTT filter")
        })?;
        if filter.len() + 10 > self.max_packet_bytes {
            return Err(TransportError::not_sent(
                TransportErrorKind::Rejected,
                "MQTT unsubscription exceeds configured packet limit",
            ));
        }
        self.command(CommandKind::Unsubscribe(filter.to_owned()), cancellation)
    }

    fn command(
        &self,
        kind: CommandKind,
        cancellation: &CancellationToken,
    ) -> Result<LocalReceipt, TransportError> {
        if cancellation.is_cancelled() {
            return Err(TransportError::not_sent(
                TransportErrorKind::Cancelled,
                "MQTT operation cancelled before queue admission",
            ));
        }
        let status = self.status();
        if !status.connected || status.stop_reason.is_some() {
            return Err(TransportError::not_sent(
                TransportErrorKind::Unavailable,
                "MQTT connection is not active",
            ));
        }
        let deadline = Instant::now() + self.command_timeout;
        let mut request_id = self.next_request.load(Ordering::Acquire);
        loop {
            let next = request_id.checked_add(1).ok_or_else(|| {
                TransportError::not_sent(
                    TransportErrorKind::Unavailable,
                    "MQTT local receipt counter exhausted",
                )
            })?;
            match self.next_request.compare_exchange_weak(
                request_id,
                next,
                Ordering::AcqRel,
                Ordering::Acquire,
            ) {
                Ok(_) => break,
                Err(current) => request_id = current,
            }
            if Instant::now() >= deadline {
                return Err(TransportError::not_sent(
                    TransportErrorKind::Timeout,
                    "MQTT local receipt allocation timed out",
                ));
            }
        }
        let (response, receiver) = mpsc::sync_channel(1);
        let mut command = Command {
            kind,
            epoch: status.connection_epoch.unwrap_or(0),
            request_id,
            deadline,
            cancellation: cancellation.clone(),
            response,
        };
        loop {
            if cancellation.is_cancelled() || self.shared.stop.load(Ordering::Acquire) {
                return Err(TransportError::not_sent(
                    TransportErrorKind::Cancelled,
                    "MQTT operation cancelled before queue admission",
                ));
            }
            match self.commands.try_send(command) {
                Ok(()) => break,
                Err(async_mpsc::error::TrySendError::Full(returned)) => command = returned,
                Err(async_mpsc::error::TrySendError::Closed(_)) => {
                    return Err(TransportError::not_sent(
                        TransportErrorKind::Unavailable,
                        "MQTT worker is unavailable",
                    ));
                }
            }
            wait_until(deadline).map_err(|_| {
                TransportError::not_sent(
                    TransportErrorKind::Timeout,
                    "MQTT command queue remained full",
                )
            })?;
        }
        loop {
            // Prefer an existing honest local receipt over a concurrent cancellation.
            match receiver.try_recv() {
                Ok(result) => return result,
                Err(TryRecvError::Disconnected) => {
                    return Err(TransportError::new(
                        TransportErrorKind::Unavailable,
                        "MQTT worker stopped before reporting admission",
                    ));
                }
                Err(TryRecvError::Empty) => {}
            }
            if cancellation.is_cancelled() {
                return Err(TransportError::new(
                    TransportErrorKind::Cancelled,
                    "MQTT cancellation raced with queued operation",
                ));
            }
            if Instant::now() >= deadline {
                return Err(TransportError::new(
                    TransportErrorKind::Timeout,
                    "MQTT admission outcome is unknown",
                ));
            }
            match receiver
                .recv_timeout(WAIT_QUANTUM.min(deadline.saturating_duration_since(Instant::now())))
            {
                Ok(result) => return result,
                Err(mpsc::RecvTimeoutError::Timeout) => {}
                Err(mpsc::RecvTimeoutError::Disconnected) => {
                    return Err(TransportError::new(
                        TransportErrorKind::Unavailable,
                        "MQTT worker stopped before reporting admission",
                    ));
                }
            }
        }
    }

    /// Stops admissions, requests disconnect, and joins the owned event worker.
    /// This blocking method belongs on a host worker, not a UI thread.
    pub fn shutdown(&self) -> Result<(), MqttError> {
        self.shared.stop(StopReason::Requested);
        let deadline = Instant::now() + self.shutdown_timeout;
        loop {
            {
                let mut worker = self.worker.lock().unwrap_or_else(|p| p.into_inner());
                if let Some(success) = worker.joined_successfully {
                    return if success {
                        Ok(())
                    } else {
                        Err(MqttError::WorkerPanicked)
                    };
                }
                if worker.handle.as_ref().is_some_and(JoinHandle::is_finished) {
                    let success = worker
                        .handle
                        .take()
                        .is_some_and(|handle| handle.join().is_ok());
                    worker.joined_successfully = Some(success);
                    return if success {
                        Ok(())
                    } else {
                        Err(MqttError::WorkerPanicked)
                    };
                }
            }
            wait_until(deadline).map_err(|_| MqttError::Timeout)?;
        }
    }
}

impl PublishTransport for MqttAdapter {
    fn publish(
        &mut self,
        topic: &Topic,
        payload: &[u8],
        cancellation: &CancellationToken,
    ) -> Result<LocalReceipt, TransportError> {
        self.publish_message(topic, payload, cancellation)
    }
}

impl Drop for MqttAdapter {
    fn drop(&mut self) {
        let _ = self.shutdown();
    }
}

fn validate_mqtt_string(value: &str, require_nonempty: bool) -> Result<(), MqttError> {
    if (require_nonempty && value.is_empty())
        || value.len() > u16::MAX as usize
        || value.contains('\0')
    {
        return Err(MqttError::Configuration("invalid MQTT UTF-8 string"));
    }
    Ok(())
}

// ring is explicitly selected for the qualified portable native build. It
// verifies ordinary TLS 1.2/1.3 but does not advertise post-quantum negotiation.
#[allow(deprecated)]
fn ring_provider() -> rustls::crypto::CryptoProvider {
    rustls::crypto::ring::default_provider()
}

fn validate_filter(filter: &str) -> Result<(), MqttError> {
    validate_mqtt_string(filter, true)?;
    let parts: Vec<_> = filter.split('/').collect();
    for (index, part) in parts.iter().enumerate() {
        if (part.contains('+') && *part != "+")
            || (part.contains('#') && (*part != "#" || index + 1 != parts.len()))
        {
            return Err(MqttError::Configuration(
                "invalid MQTT subscription wildcard",
            ));
        }
    }
    Ok(())
}

fn wait_until(deadline: Instant) -> Result<(), ()> {
    let remaining = deadline.saturating_duration_since(Instant::now());
    if remaining.is_zero() {
        return Err(());
    }
    thread::sleep(WAIT_QUANTUM.min(remaining));
    Ok(())
}

fn emit(events: &SyncSender<MqttEvent>, shared: &Shared, event: MqttEvent) -> bool {
    match events.try_send(event) {
        Ok(()) => true,
        Err(TrySendError::Full(_)) => {
            shared.stop(StopReason::EventQueueOverflow);
            false
        }
        Err(TrySendError::Disconnected(_)) => {
            shared.stop(StopReason::EventConsumerDropped);
            false
        }
    }
}

fn classify(error: &ConnectionError) -> (DisconnectKind, bool) {
    match error {
        ConnectionError::ConnectionRefused(ConnectReturnCode::ServiceUnavailable) => {
            (DisconnectKind::Unavailable, false)
        }
        ConnectionError::ConnectionRefused(_) => (DisconnectKind::Rejected, true),
        ConnectionError::NetworkTimeout | ConnectionError::FlushTimeout => {
            (DisconnectKind::Timeout, false)
        }
        ConnectionError::Tls(_) => (DisconnectKind::Tls, false),
        ConnectionError::Io(_) => (DisconnectKind::Network, false),
        _ => (DisconnectKind::Protocol, false),
    }
}

fn backoff(config: &MqttConfig, failures: u32) -> Duration {
    let exponent = failures.saturating_sub(1).min(31);
    let base = config
        .reconnect
        .initial_delay
        .saturating_mul(1u32 << exponent)
        .min(config.reconnect.maximum_delay);
    // Stable per-client jitter avoids synchronized fleets and remains reproducible.
    let seed = config
        .client_id
        .bytes()
        .fold(u64::from(failures), |hash, byte| {
            hash.wrapping_mul(1_099_511_628_211)
                .wrapping_add(u64::from(byte))
        });
    base.mul_f64((80 + seed % 41) as f64 / 100.0)
        .min(config.reconnect.maximum_delay)
        .max(Duration::from_millis(1))
}

fn apply_command(
    command: Command,
    client: &AsyncClient,
    shared: &Shared,
    desired: &mut Vec<Subscription>,
    publications: &mut Publications,
    publication_limit: usize,
) {
    let local_message_id = format!("mqtt:{}:{}", command.epoch, command.request_id);
    let result = if command.cancellation.is_cancelled() || shared.stop.load(Ordering::Acquire) {
        Err(TransportError::not_sent(
            TransportErrorKind::Cancelled,
            "MQTT operation cancelled before protocol admission",
        ))
    } else if Instant::now() >= command.deadline {
        Err(TransportError::not_sent(
            TransportErrorKind::Timeout,
            "MQTT operation expired before protocol admission",
        ))
    } else if !shared.connected.load(Ordering::Acquire)
        || command.epoch != shared.epoch.load(Ordering::Acquire)
    {
        Err(TransportError::not_sent(
            TransportErrorKind::Unavailable,
            "MQTT connection changed before protocol admission",
        ))
    } else {
        let admitted = match command.kind {
            CommandKind::Publish {
                topic,
                payload,
                qos,
            } => {
                if publications.pending.len() + publications.inflight.len() >= publication_limit {
                    let _ = command.response.try_send(Err(TransportError::not_sent(
                        TransportErrorKind::Unavailable,
                        "MQTT publication correlation capacity is exhausted",
                    )));
                    return;
                }
                let result = client.try_publish(topic, qos.into(), false, payload);
                if result.is_ok() {
                    publications
                        .pending
                        .push_back((local_message_id.clone(), qos));
                }
                result
            }
            CommandKind::Subscribe(subscription) => {
                let existing = desired.iter().position(|s| s.filter == subscription.filter);
                if existing.is_none() && desired.len() >= MAX_SUBSCRIPTIONS {
                    let _ = command.response.try_send(Err(TransportError::not_sent(
                        TransportErrorKind::Rejected,
                        "MQTT desired subscription limit reached",
                    )));
                    return;
                }
                let result = client.try_subscribe(&subscription.filter, subscription.qos.into());
                if result.is_ok() {
                    if let Some(index) = existing {
                        desired[index] = subscription;
                    } else {
                        desired.push(subscription);
                    }
                }
                result
            }
            CommandKind::Unsubscribe(filter) => {
                let result = client.try_unsubscribe(&filter);
                if result.is_ok() {
                    desired.retain(|subscription| subscription.filter != filter);
                }
                result
            }
        };
        admitted
            .map(|()| LocalReceipt {
                local_message_id: Some(local_message_id),
            })
            .map_err(|_| {
                TransportError::not_sent(
                    TransportErrorKind::Unavailable,
                    "MQTT protocol queue could not admit the request",
                )
            })
    };
    let _ = command.response.try_send(result);
}

async fn disconnect(client: &AsyncClient, eventloop: &mut EventLoop) {
    let deadline = tokio::time::Instant::now() + Duration::from_millis(100);
    let mut queued = client.try_disconnect().is_ok();
    loop {
        match tokio::time::timeout_at(deadline, eventloop.poll()).await {
            Ok(Ok(Event::Outgoing(Outgoing::Disconnect))) | Ok(Err(_)) | Err(_) => return,
            Ok(Ok(_)) => {
                if !queued {
                    queued = client.try_disconnect().is_ok();
                }
            }
        }
    }
}

async fn run_worker(
    config: MqttConfig,
    options: MqttOptions,
    mut commands: async_mpsc::Receiver<Command>,
    events: SyncSender<MqttEvent>,
    shared: Arc<Shared>,
) {
    let mut desired = config.subscriptions.clone();
    let mut failures = 0u32;
    'connection: loop {
        if shared.stop.load(Ordering::Acquire) {
            break;
        }
        // A new client/loop drops old queued and in-flight publications. Only
        // explicitly retained subscription intent crosses this boundary.
        let (client, mut eventloop) = AsyncClient::new(options.clone(), config.request_capacity);
        eventloop
            .network_options
            .set_connection_timeout(config.connection_timeout.as_secs().max(1));
        let connect_deadline = tokio::time::Instant::now() + config.connection_timeout;
        let mut connected = false;
        let mut pending_subscriptions = VecDeque::new();
        let mut publications = Publications::default();
        let (failure, fatal) = loop {
            if shared.stop.load(Ordering::Acquire) {
                if connected {
                    disconnect(&client, &mut eventloop).await;
                }
                break 'connection;
            }
            if let Some(subscription) = pending_subscriptions.front() {
                let subscription: &Subscription = subscription;
                if client
                    .try_subscribe(&subscription.filter, subscription.qos.into())
                    .is_ok()
                {
                    pending_subscriptions.pop_front();
                }
            }
            tokio::select! {
                _ = shared.wake.notified() => {}
                _ = tokio::time::sleep_until(connect_deadline), if !connected => {
                    break (DisconnectKind::Timeout, false);
                }
                command = commands.recv() => {
                    match command {
                        Some(command) => {
                            apply_command(command, &client, &shared, &mut desired,
                                &mut publications, config.request_capacity + usize::from(MAX_INFLIGHT));
                            pending_subscriptions.retain(|pending| desired.contains(pending));
                        }
                        None => shared.stop(StopReason::CommandChannelClosed),
                    }
                }
                result = eventloop.poll() => {
                    match result {
                        Err(error) => break classify(&error),
                        Ok(Event::Incoming(Packet::ConnAck(_))) => {
                            let epoch = match shared.epoch.load(Ordering::Acquire).checked_add(1) {
                                Some(epoch) => epoch,
                                None => {
                                    shared.stop(StopReason::CounterExhausted);
                                    break 'connection;
                                }
                            };
                            shared.epoch.store(epoch, Ordering::Release);
                            shared.connected.store(true, Ordering::Release);
                            connected = true;
                            failures = 0;
                            pending_subscriptions = desired.iter().cloned().collect();
                            if !emit(&events, &shared, MqttEvent::Connected { connection_epoch: epoch }) {
                                break 'connection;
                            }
                        }
                        Ok(Event::Incoming(Packet::Publish(publish))) => {
                            let epoch = shared.epoch.load(Ordering::Acquire);
                            if !emit(&events, &shared, MqttEvent::Message(MqttMessage {
                                connection_epoch: epoch,
                                topic: publish.topic,
                                payload: publish.payload.to_vec(),
                                qos: publish.qos.into(),
                                retained: publish.retain,
                            })) {
                                break 'connection;
                            }
                        }
                        Ok(Event::Incoming(Packet::SubAck(ack))) => {
                            let accepted = !ack.return_codes.is_empty()
                                && ack.return_codes.iter().all(|code| matches!(code, SubscribeReasonCode::Success(_)));
                            if !emit(&events, &shared, MqttEvent::SubscriptionAcknowledged {
                                connection_epoch: shared.epoch.load(Ordering::Acquire),
                                packet_id: ack.pkid,
                                accepted,
                            }) {
                                break 'connection;
                            }
                        }
                        Ok(Event::Incoming(Packet::UnsubAck(ack))) => {
                            if !emit(&events, &shared, MqttEvent::UnsubscriptionAcknowledged {
                                connection_epoch: shared.epoch.load(Ordering::Acquire),
                                packet_id: ack.pkid,
                            }) {
                                break 'connection;
                            }
                        }
                        Ok(Event::Outgoing(Outgoing::Publish(packet_id))) => {
                            let Some((local_message_id, qos)) = publications.pending.pop_front() else {
                                break (DisconnectKind::Protocol, false);
                            };
                            if qos == MqttQos::AtMostOnce {
                                if packet_id != 0 {
                                    break (DisconnectKind::Protocol, false);
                                }
                            } else if packet_id == 0 || publications.inflight
                                .insert(packet_id, (local_message_id, qos)).is_some() {
                                break (DisconnectKind::Protocol, false);
                            }
                        }
                        Ok(Event::Incoming(Packet::PubAck(ack))) => {
                            let Some((local_message_id, qos)) = publications.inflight.remove(&ack.pkid) else {
                                break (DisconnectKind::Protocol, false);
                            };
                            if qos != MqttQos::AtLeastOnce {
                                break (DisconnectKind::Protocol, false);
                            }
                            if !emit(&events, &shared, MqttEvent::PublicationAcknowledged {
                                connection_epoch: shared.epoch.load(Ordering::Acquire),
                                packet_id: ack.pkid, local_message_id, qos,
                            }) {
                                break 'connection;
                            }
                        }
                        Ok(Event::Incoming(Packet::PubComp(ack))) => {
                            let Some((local_message_id, qos)) = publications.inflight.remove(&ack.pkid) else {
                                break (DisconnectKind::Protocol, false);
                            };
                            if qos != MqttQos::ExactlyOnce {
                                break (DisconnectKind::Protocol, false);
                            }
                            if !emit(&events, &shared, MqttEvent::PublicationAcknowledged {
                                connection_epoch: shared.epoch.load(Ordering::Acquire),
                                packet_id: ack.pkid, local_message_id, qos,
                            }) {
                                break 'connection;
                            }
                        }
                        Ok(_) => {}
                    }
                }
            }
        };
        shared.connected.store(false, Ordering::Release);
        failures = failures.saturating_add(1);
        let retry_limit = config
            .reconnect
            .maximum_attempts
            .is_some_and(|maximum| failures >= maximum);
        let delay = backoff(&config, failures);
        let epoch = shared.epoch.load(Ordering::Acquire);
        if !emit(
            &events,
            &shared,
            MqttEvent::Disconnected {
                connection_epoch: (epoch != 0).then_some(epoch),
                reason: failure,
                retry_after_millis: (!fatal && !retry_limit).then_some(delay.as_millis() as u64),
            },
        ) {
            break;
        }
        if fatal || retry_limit {
            shared.stop(if fatal {
                StopReason::ConnectionRejected
            } else {
                StopReason::RetryLimit
            });
            break;
        }
        // Discard rumqttc pending/in-flight state before waiting to reconnect.
        drop(client);
        drop(eventloop);
        let deadline = tokio::time::Instant::now() + delay;
        loop {
            if shared.stop.load(Ordering::Acquire) {
                break 'connection;
            }
            tokio::select! {
                _ = shared.wake.notified() => {}
                _ = tokio::time::sleep_until(deadline) => break,
                command = commands.recv() => {
                    match command {
                        Some(command) => {
                            let _ = command.response.try_send(Err(TransportError::not_sent(
                                TransportErrorKind::Unavailable, "MQTT reconnect is pending",
                            )));
                        }
                        None => shared.stop(StopReason::CommandChannelClosed),
                    }
                }
            }
        }
    }
    shared.connected.store(false, Ordering::Release);
    commands.close();
    while let Some(command) = commands.recv().await {
        let _ = command.response.try_send(Err(TransportError::not_sent(
            TransportErrorKind::Unavailable,
            "MQTT worker stopped before protocol admission",
        )));
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn credentials_and_config_debug_do_not_expose_secrets() {
        let credentials = MqttCredentials::new("sensitive-user", "sensitive-password").unwrap();
        let mut config = MqttConfig::new(
            MqttEndpoint::tls("example.invalid", 8883).unwrap(),
            "private-client-id",
        );
        config.credentials = Some(credentials);
        let rendered = format!("{config:?}");
        for secret in ["sensitive-user", "sensitive-password", "private-client-id"] {
            assert!(!rendered.contains(secret));
        }
    }

    #[test]
    fn subscription_filters_are_distinct_from_publication_topics() {
        for value in ["device/+/status", "device/#", "#", "/+/"] {
            assert!(Subscription::new(value, MqttQos::AtMostOnce).is_ok());
        }
        for value in [
            "",
            "device/#/status",
            "device/a+",
            "device/a#",
            "device\0status",
        ] {
            assert!(Subscription::new(value, MqttQos::AtMostOnce).is_err());
        }
    }

    #[test]
    fn malformed_tls_roots_are_rejected_before_starting_a_worker() {
        let endpoint =
            MqttEndpoint::tls_with_ca("localhost", 8883, b"not a certificate".to_vec()).unwrap();
        assert!(matches!(
            MqttAdapter::start(MqttConfig::new(endpoint, "fixture")),
            Err(MqttError::Configuration(_))
        ));
    }

    #[test]
    fn queue_and_timeout_bounds_prevent_unbounded_configuration() {
        let mut config = MqttConfig::new(
            MqttEndpoint::plaintext("127.0.0.1", 1883).unwrap(),
            "fixture",
        );
        config.request_capacity = 0;
        assert!(config.options().is_err());
        config.request_capacity = 1;
        config.keep_alive = Duration::from_millis(1);
        assert!(config.options().is_err());
        config.keep_alive = Duration::from_secs(1);
        config.command_timeout = Duration::ZERO;
        assert!(config.options().is_err());
    }

    #[test]
    fn duplicate_initial_filters_cannot_restore_conflicting_qos() {
        let mut config = MqttConfig::new(
            MqttEndpoint::plaintext("127.0.0.1", 1883).unwrap(),
            "fixture",
        );
        config.subscriptions = vec![
            Subscription::new("device/status", MqttQos::AtMostOnce).unwrap(),
            Subscription::new("device/status", MqttQos::AtLeastOnce).unwrap(),
        ];
        assert!(matches!(
            config.options(),
            Err(MqttError::Configuration(
                "initial subscription filters must be unique"
            ))
        ));
    }
}
