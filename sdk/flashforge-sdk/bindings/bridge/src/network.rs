//! Native host network operations. Registry locks never cover network I/O.

use super::{BridgeError, OperationHandler, decode_args};
use flashforge_sdk::http::{
    self, HttpClient, HttpError, HttpOptions, HttpResponse, LanClient, LanUpload, MultipartTarget,
    RequestHeaders, TransferMonitor, UploadFile,
};
use flashforge_sdk::mqtt::{
    MqttAdapter, MqttConfig, MqttCredentials, MqttEndpoint, MqttError, MqttEvent, MqttEvents,
    MqttQos, Subscription,
};
use flashforge_sdk::transport::{CancellationToken, Topic, TransportError};
use serde::Deserialize;
use serde_json::{Value, json};
use std::{
    collections::{BTreeMap, HashMap},
    path::PathBuf,
    sync::{
        Arc, Mutex, MutexGuard,
        atomic::{AtomicU8, Ordering},
    },
    time::Duration,
};
use tokio::runtime::Runtime;

const MAX_CLIENTS: usize = 16;
const MAX_OPERATIONS: usize = 128;
const MAX_NATIVE_PACKET: usize = 256 * 1024;
const EVENT_BUDGET: usize = 1_500_000;

const OPERATIONS: &[&str] = &[
    "operation.create",
    "operation.cancel",
    "operation.status",
    "operation.remove",
    "http.open",
    "http.close",
    "http.set_bearer",
    "http.get_json",
    "http.post_json",
    "http.cloud_execute",
    "http.cloud_password_token",
    "http.cloud_refresh_token",
    "http.cloud_sms_token",
    "http.cloud_upload_object",
    "http.upload_multipart",
    "http.upload_cloud_pair",
    "http.download_file",
    "http.download_signed_file",
    "http.lan_product",
    "http.lan_product_typed",
    "http.lan_detail",
    "http.lan_gcode_list",
    "http.lan_gcode_list_typed",
    "http.lan_upload_gcode",
    "http.lan_control",
    "http.lan_current_job_control",
    "http.lan_notify_wan_bind",
    "http.lan_print_gcode",
    "http.lan_gcode_thumbnail",
    "http.lan_gcode_thumbnail_typed",
    "discovery.discover",
    "mqtt.open",
    "mqtt.close",
    "mqtt.status",
    "mqtt.events",
    "mqtt.wait_connected",
    "mqtt.publish",
    "mqtt.subscribe",
    "mqtt.unsubscribe",
];

pub(super) fn new_handler() -> Result<Arc<dyn OperationHandler>, BridgeError> {
    let runtime = tokio::runtime::Builder::new_multi_thread()
        .worker_threads(2)
        .enable_all()
        .build()
        .map_err(|_| BridgeError::new("runtime_unavailable", "network runtime could not start"))?;
    Ok(Arc::new(NetworkHandler {
        runtime: Some(runtime),
        state: Mutex::new(State::default()),
    }))
}

#[derive(Default)]
struct State {
    closed: bool,
    http: HashMap<String, HttpClient>,
    mqtt: HashMap<String, Arc<MqttClient>>,
    operations: HashMap<String, Arc<Operation>>,
}
struct NetworkHandler {
    runtime: Option<Runtime>,
    state: Mutex<State>,
}
struct MqttClient {
    adapter: MqttAdapter,
    events: Mutex<EventQueue>,
}
struct EventQueue {
    receiver: MqttEvents,
    pending: Option<MqttEvent>,
}

#[derive(Default)]
struct Operation {
    cancellation: CancellationToken,
    monitor: TransferMonitor,
    // 0: created, 1: running, 2: finished. A token is never reset or reused.
    phase: AtomicU8,
    resources: Mutex<Vec<String>>,
}
struct RunningOperation(Arc<Operation>);
impl Drop for RunningOperation {
    fn drop(&mut self) {
        self.0.phase.store(2, Ordering::Release);
    }
}

impl NetworkHandler {
    fn state(&self) -> Result<MutexGuard<'_, State>, BridgeError> {
        self.state
            .lock()
            .map_err(|_| BridgeError::new("state_unavailable", "network registry is poisoned"))
    }

    fn open_state(&self) -> Result<MutexGuard<'_, State>, BridgeError> {
        let state = self.state()?;
        if state.closed {
            return Err(BridgeError::new(
                "client_closed",
                "network handler is closed",
            ));
        }
        Ok(state)
    }

    fn reserve(
        state: &State,
        operation_id: &str,
        resources: Vec<String>,
    ) -> Result<RunningOperation, BridgeError> {
        let operation = state.operations.get(operation_id).cloned().ok_or_else(|| {
            BridgeError::new(
                "operation_not_found",
                "create an operation before starting I/O",
            )
        })?;
        operation
            .phase
            .compare_exchange(0, 1, Ordering::AcqRel, Ordering::Acquire)
            .map_err(|_| {
                BridgeError::new("operation_used", "an operation token can be used once")
            })?;
        *operation
            .resources
            .lock()
            .unwrap_or_else(|p| p.into_inner()) = resources;
        Ok(RunningOperation(operation))
    }

    fn http_operation(
        &self,
        client_id: &str,
        operation_id: &str,
    ) -> Result<(HttpClient, RunningOperation), BridgeError> {
        let state = self.open_state()?;
        let client = state
            .http
            .get(client_id)
            .cloned()
            .ok_or_else(http_missing)?;
        let operation = Self::reserve(&state, operation_id, vec![format!("http:{client_id}")])?;
        Ok((client, operation))
    }

    fn mqtt_operation(
        &self,
        client_id: &str,
        operation_id: &str,
    ) -> Result<(Arc<MqttClient>, RunningOperation), BridgeError> {
        let state = self.open_state()?;
        let client = state
            .mqtt
            .get(client_id)
            .cloned()
            .ok_or_else(mqtt_missing)?;
        let operation = Self::reserve(&state, operation_id, vec![format!("mqtt:{client_id}")])?;
        Ok((client, operation))
    }

    fn mqtt_client(&self, client_id: &str) -> Result<Arc<MqttClient>, BridgeError> {
        self.open_state()?
            .mqtt
            .get(client_id)
            .cloned()
            .ok_or_else(mqtt_missing)
    }

    fn runtime(&self) -> &Runtime {
        self.runtime
            .as_ref()
            .expect("runtime exists during dispatch")
    }

    fn dispatch_inner(&self, operation: &str, args: Value) -> Result<Value, BridgeError> {
        match operation {
            "operation.create" => {
                let args: Id = decode_args(args)?;
                valid_id(&args.id)?;
                let mut state = self.open_state()?;
                if state.operations.contains_key(&args.id) {
                    return Err(BridgeError::new(
                        "operation_exists",
                        "operation ID is already registered",
                    ));
                }
                if state.operations.len() >= MAX_OPERATIONS {
                    return Err(capacity());
                }
                state
                    .operations
                    .insert(args.id.clone(), Arc::new(Operation::default()));
                Ok(json!({"id": args.id, "phase": "created"}))
            }
            "operation.cancel" | "operation.status" | "operation.remove" => {
                let args: Id = decode_args(args)?;
                let mut state = self.open_state()?;
                let entry = state.operations.get(&args.id).cloned().ok_or_else(|| {
                    BridgeError::new("operation_not_found", "operation is not registered")
                })?;
                if operation == "operation.cancel" {
                    entry.cancellation.cancel();
                }
                let phase = entry.phase.load(Ordering::Acquire);
                if operation == "operation.remove" {
                    if phase == 1 {
                        return Err(BridgeError::new(
                            "operation_running",
                            "cancel and await the running call before removing it",
                        ));
                    }
                    state.operations.remove(&args.id);
                    return Ok(json!({"removed": true}));
                }
                Ok(
                    json!({"id":args.id, "phase":match phase {0=>"created",1=>"running",_=>"finished"}, "cancellation_requested":entry.cancellation.is_cancelled(), "transfer":entry.monitor.snapshot()}),
                )
            }
            "http.open" => {
                let args: HttpOpen = decode_args(args)?;
                valid_id(&args.id)?;
                let options = args.options.build()?;
                let headers = RequestHeaders::new();
                for (name, value) in args.headers {
                    headers.insert(&name, &value).map_err(http_error)?;
                }
                let client =
                    HttpClient::new(&args.base_url, options, headers).map_err(http_error)?;
                let mut state = self.open_state()?;
                if state.http.contains_key(&args.id) {
                    return Err(BridgeError::new(
                        "client_exists",
                        "HTTP client ID is already registered",
                    ));
                }
                if state.http.len() >= MAX_CLIENTS {
                    return Err(capacity());
                }
                state.http.insert(args.id.clone(), client);
                Ok(json!({"id": args.id}))
            }
            "http.close" => {
                let args: Id = decode_args(args)?;
                let mut state = self.open_state()?;
                cancel_resource(&state, &format!("http:{}", args.id));
                Ok(json!({"removed": state.http.remove(&args.id).is_some()}))
            }
            "http.set_bearer" => {
                let args: Bearer = decode_args(args)?;
                let client = self
                    .open_state()?
                    .http
                    .get(&args.client_id)
                    .cloned()
                    .ok_or_else(http_missing)?;
                client
                    .headers()
                    .replace_bearer(&args.token)
                    .map_err(http_error)?;
                Ok(json!({"updated": true}))
            }
            "http.get_json" | "http.post_json" => {
                let args: JsonRequest = decode_args(args)?;
                if operation == "http.get_json" && args.body.is_some() {
                    return Err(invalid("GET does not accept a body"));
                }
                if operation == "http.post_json" && args.body.is_none() {
                    return Err(invalid("POST requires body"));
                }
                let (client, running) = self.http_operation(&args.client_id, &args.operation_id)?;
                let result = self
                    .runtime()
                    .block_on(async {
                        if operation == "http.get_json" {
                            client.get_json(&args.route, &running.0.cancellation).await
                        } else {
                            client
                                .post_json(
                                    &args.route,
                                    args.body.as_ref().expect("validated body"),
                                    &running.0.cancellation,
                                )
                                .await
                        }
                    })
                    .map_err(http_error)?;
                response_value(result)
            }
            "http.cloud_execute" => {
                let args: CloudOperation<flashforge_sdk::cloud::CloudRequest> = decode_args(args)?;
                let (client, running) = self.http_operation(&args.client_id, &args.operation_id)?;
                response_value(
                    self.runtime()
                        .block_on(
                            client.execute_cloud_request(&args.request, &running.0.cancellation),
                        )
                        .map_err(http_error)?,
                )
            }
            "http.cloud_password_token" => {
                let args: CloudOperation<flashforge_sdk::cloud::PasswordTokenRequest> =
                    decode_args(args)?;
                let (client, running) = self.http_operation(&args.client_id, &args.operation_id)?;
                serde_json::to_value(
                    self.runtime()
                        .block_on(
                            client.cloud_password_token(&args.request, &running.0.cancellation),
                        )
                        .map_err(http_error)?,
                )
                .map_err(serialization)
            }
            "http.cloud_refresh_token" => {
                let args: CloudOperation<flashforge_sdk::cloud::RefreshTokenRequest> =
                    decode_args(args)?;
                let (client, running) = self.http_operation(&args.client_id, &args.operation_id)?;
                serde_json::to_value(
                    self.runtime()
                        .block_on(
                            client.cloud_refresh_token(&args.request, &running.0.cancellation),
                        )
                        .map_err(http_error)?,
                )
                .map_err(serialization)
            }
            "http.cloud_sms_token" => {
                let args: CloudOperation<flashforge_sdk::cloud::SmsTokenRequest> =
                    decode_args(args)?;
                let (client, running) = self.http_operation(&args.client_id, &args.operation_id)?;
                serde_json::to_value(
                    self.runtime()
                        .block_on(client.cloud_sms_token(&args.request, &running.0.cancellation))
                        .map_err(http_error)?,
                )
                .map_err(serialization)
            }
            "http.cloud_upload_object" => {
                let args: CloudObjectUpload = decode_args(args)?;
                let (client, running) = self.http_operation(&args.client_id, &args.operation_id)?;
                serde_json::to_value(
                    self.runtime()
                        .block_on(client.upload_cloud_object(
                            &args.plan,
                            &args.path,
                            args.expected_size,
                            &running.0.cancellation,
                            &running.0.monitor,
                        ))
                        .map_err(http_error)?,
                )
                .map_err(serialization)
            }
            "http.upload_multipart" => {
                let args: MultipartUpload = decode_args(args)?;
                let file = args.file.build()?;
                let (client, running) = self.http_operation(&args.client_id, &args.operation_id)?;
                let result = self
                    .runtime()
                    .block_on(client.upload_multipart(
                        &args.route,
                        &file,
                        &args.fields,
                        &running.0.cancellation,
                        &running.0.monitor,
                    ))
                    .map_err(http_error)?;
                response_value(result)
            }
            "http.upload_cloud_pair" => {
                let args: CloudPair = decode_args(args)?;
                let gcode = args.gcode.file.build()?;
                let thumbnail = args.thumbnail.file.build()?;
                let (gcode_client, thumbnail_client, running) = {
                    let state = self.open_state()?;
                    let gc = state
                        .http
                        .get(&args.gcode.client_id)
                        .cloned()
                        .ok_or_else(http_missing)?;
                    let tc = state
                        .http
                        .get(&args.thumbnail.client_id)
                        .cloned()
                        .ok_or_else(http_missing)?;
                    let running = Self::reserve(
                        &state,
                        &args.operation_id,
                        vec![
                            format!("http:{}", args.gcode.client_id),
                            format!("http:{}", args.thumbnail.client_id),
                        ],
                    )?;
                    (gc, tc, running)
                };
                let gt = MultipartTarget {
                    client: gcode_client,
                    route: args.gcode.route,
                    fields: args.gcode.fields,
                };
                let tt = MultipartTarget {
                    client: thumbnail_client,
                    route: args.thumbnail.route,
                    fields: args.thumbnail.fields,
                };
                let (gr, tr) = self
                    .runtime()
                    .block_on(http::upload_cloud_pair(
                        &gt,
                        &gcode,
                        &tt,
                        &thumbnail,
                        &running.0.cancellation,
                        &running.0.monitor,
                    ))
                    .map_err(http_error)?;
                Ok(
                    json!({"gcode": response_value(gr)?, "thumbnail":response_value(tr)?,"transfer":running.0.monitor.snapshot()}),
                )
            }
            "http.download_file" => {
                let args: Download = decode_args(args)?;
                let (client, running) = self.http_operation(&args.client_id, &args.operation_id)?;
                let receipt = self
                    .runtime()
                    .block_on(client.download_file(
                        &args.route,
                        &args.destination,
                        args.max_bytes,
                        &running.0.cancellation,
                        &running.0.monitor,
                    ))
                    .map_err(http_error)?;
                Ok(json!({"bytes":receipt.bytes}))
            }
            "http.download_signed_file" => {
                let args: SignedDownload = decode_args(args)?;
                let (client, running) = self.http_operation(&args.client_id, &args.operation_id)?;
                let receipt = self
                    .runtime()
                    .block_on(client.download_signed_file(
                        &args.url,
                        &args.destination,
                        args.max_bytes,
                        &running.0.cancellation,
                        &running.0.monitor,
                    ))
                    .map_err(http_error)?;
                Ok(json!({"bytes":receipt.bytes}))
            }
            "http.lan_product"
            | "http.lan_product_typed"
            | "http.lan_detail"
            | "http.lan_gcode_list"
            | "http.lan_gcode_list_typed"
            | "http.lan_notify_wan_bind"
            | "http.lan_upload_gcode" => {
                let args: LanRequest = decode_args(args)?;
                if operation == "http.lan_upload_gcode" && args.upload.is_none() {
                    return Err(invalid("upload is required"));
                }
                if operation != "http.lan_upload_gcode" && args.upload.is_some() {
                    return Err(invalid("upload only belongs to lan_upload_gcode"));
                }
                let (client, running) = self.http_operation(&args.client_id, &args.operation_id)?;
                let lan = LanClient::new(client, args.serial_number, args.check_code)
                    .map_err(http_error)?;
                self.runtime().block_on(async {
                    match operation {
                        "http.lan_notify_wan_bind" => response_value(
                            lan.notify_wan_bind(&running.0.cancellation)
                                .await
                                .map_err(http_error)?,
                        ),
                        "http.lan_product_typed" => serde_json::to_value(
                            lan.product_typed(&running.0.cancellation)
                                .await
                                .map_err(http_error)?,
                        )
                        .map_err(serialization),
                        "http.lan_gcode_list_typed" => serde_json::to_value(
                            lan.gcode_list_typed(&running.0.cancellation)
                                .await
                                .map_err(http_error)?,
                        )
                        .map_err(serialization),
                        "http.lan_detail" => serde_json::to_value(
                            lan.detail(&running.0.cancellation)
                                .await
                                .map_err(http_error)?,
                        )
                        .map_err(serialization),
                        "http.lan_product" => response_value(
                            lan.product(&running.0.cancellation)
                                .await
                                .map_err(http_error)?,
                        ),
                        "http.lan_gcode_list" => response_value(
                            lan.gcode_list(&running.0.cancellation)
                                .await
                                .map_err(http_error)?,
                        ),
                        _ => response_value(
                            lan.upload_gcode(
                                args.upload.as_ref().expect("validated upload"),
                                &running.0.cancellation,
                                &running.0.monitor,
                            )
                            .await
                            .map_err(http_error)?,
                        ),
                    }
                })
            }
            "mqtt.open" => {
                let args: MqttOpen = decode_args(args)?;
                valid_id(&args.id)?;
                let endpoint = if args.tls {
                    if let Some(pem) = args.ca_pem {
                        MqttEndpoint::tls_with_ca(args.host, args.port, pem.into_bytes())
                    } else {
                        MqttEndpoint::tls(args.host, args.port)
                    }
                } else {
                    if args.ca_pem.is_some() {
                        return Err(invalid("CA bundle requires TLS"));
                    }
                    MqttEndpoint::plaintext(args.host, args.port)
                }
                .map_err(mqtt_error)?;
                let mut config = MqttConfig::new(endpoint, args.client_id);
                if let Some(credentials) = args.credentials {
                    config.credentials = Some(
                        MqttCredentials::new(credentials.username, credentials.password)
                            .map_err(mqtt_error)?,
                    );
                }
                config.subscriptions = args
                    .subscriptions
                    .into_iter()
                    .map(SubscriptionArgs::build)
                    .collect::<Result<_, _>>()?;
                if let Some(n) = args.event_capacity {
                    config.event_capacity = n;
                }
                if let Some(n) = args.request_capacity {
                    config.request_capacity = n;
                }
                if let Some(n) = args.max_packet_bytes {
                    config.max_packet_bytes = n;
                }
                if config.max_packet_bytes > MAX_NATIVE_PACKET {
                    return Err(invalid("native MQTT packet limit is 262144 bytes"));
                }
                if let Some(n) = args.command_timeout_ms {
                    config.command_timeout = duration(n)?;
                }
                if let Some(n) = args.connection_timeout_ms {
                    config.connection_timeout = duration(n)?;
                }
                if let Some(n) = args.shutdown_timeout_ms {
                    config.shutdown_timeout = duration(n)?;
                }
                if let Some(n) = args.keep_alive_secs {
                    config.keep_alive = Duration::from_secs(n);
                }
                if let Some(n) = args.reconnect_initial_ms {
                    config.reconnect.initial_delay = duration(n)?;
                }
                if let Some(n) = args.reconnect_maximum_ms {
                    config.reconnect.maximum_delay = duration(n)?;
                }
                if let Some(n) = args.reconnect_maximum_attempts {
                    config.reconnect.maximum_attempts = Some(n);
                }
                // Admission and insertion are atomic with close; start itself performs no waiting I/O.
                let mut state = self.open_state()?;
                if state.mqtt.contains_key(&args.id) {
                    return Err(BridgeError::new(
                        "client_exists",
                        "MQTT client ID is already registered",
                    ));
                }
                if state.mqtt.len() >= MAX_CLIENTS {
                    return Err(capacity());
                }
                let (adapter, events) = MqttAdapter::start(config).map_err(mqtt_error)?;
                state.mqtt.insert(
                    args.id.clone(),
                    Arc::new(MqttClient {
                        adapter,
                        events: Mutex::new(EventQueue {
                            receiver: events,
                            pending: None,
                        }),
                    }),
                );
                Ok(json!({"id":args.id}))
            }
            "http.lan_control" => {
                let args: LanControl = decode_args(args)?;
                let (client, running) = self.http_operation(&args.client_id, &args.operation_id)?;
                let lan = LanClient::new(client, args.serial_number, args.check_code)
                    .map_err(http_error)?;
                response_value(
                    self.runtime()
                        .block_on(lan.control(&args.command, &running.0.cancellation))
                        .map_err(http_error)?,
                )
            }
            "http.lan_current_job_control" => {
                let args: LanCurrentJob = decode_args(args)?;
                let (client, running) = self.http_operation(&args.client_id, &args.operation_id)?;
                let lan = LanClient::new(client, args.serial_number, args.check_code)
                    .map_err(http_error)?;
                response_value(
                    self.runtime()
                        .block_on(lan.current_job_control(args.action, &running.0.cancellation))
                        .map_err(http_error)?,
                )
            }
            "http.lan_print_gcode" => {
                let args: LanPrint = decode_args(args)?;
                let (client, running) = self.http_operation(&args.client_id, &args.operation_id)?;
                let lan = LanClient::new(client, args.serial_number, args.check_code)
                    .map_err(http_error)?;
                response_value(
                    self.runtime()
                        .block_on(lan.print_gcode(&args.job, &running.0.cancellation))
                        .map_err(http_error)?,
                )
            }
            "http.lan_gcode_thumbnail" | "http.lan_gcode_thumbnail_typed" => {
                let args: LanThumbnail = decode_args(args)?;
                let (client, running) = self.http_operation(&args.client_id, &args.operation_id)?;
                let lan = LanClient::new(client, args.serial_number, args.check_code)
                    .map_err(http_error)?;
                if operation == "http.lan_gcode_thumbnail_typed" {
                    let thumbnail = self
                        .runtime()
                        .block_on(
                            lan.gcode_thumbnail_typed(&args.file_name, &running.0.cancellation),
                        )
                        .map_err(http_error)?;
                    return Ok(json!({"image_data_base64": thumbnail.image_data_base64(),
                        "byte_length": thumbnail.image_bytes.len()}));
                }
                response_value(
                    self.runtime()
                        .block_on(lan.gcode_thumbnail(&args.file_name, &running.0.cancellation))
                        .map_err(http_error)?,
                )
            }
            "discovery.discover" => {
                let args: Discover = decode_args(args)?;
                let running = {
                    let state = self.open_state()?;
                    Self::reserve(&state, &args.operation_id, Vec::new())?
                };
                let report =
                    flashforge_sdk::discovery::discover(&args.config, &running.0.cancellation)
                        .map_err(|error| BridgeError::new("discovery_error", error.to_string()))?;
                serde_json::to_value(report).map_err(serialization)
            }
            "mqtt.close" => {
                let args: Id = decode_args(args)?;
                let client = {
                    let mut state = self.open_state()?;
                    cancel_resource(&state, &format!("mqtt:{}", args.id));
                    state.mqtt.remove(&args.id)
                };
                if let Some(client) = client {
                    client.adapter.shutdown().map_err(mqtt_error)?;
                    Ok(json!({"removed":true}))
                } else {
                    Ok(json!({"removed":false}))
                }
            }
            "mqtt.status" => {
                let args: Id = decode_args(args)?;
                serde_json::to_value(self.mqtt_client(&args.id)?.adapter.status())
                    .map_err(serialization)
            }
            "mqtt.events" => {
                let args: Events = decode_args(args)?;
                if !(1..=64).contains(&args.max_events) {
                    return Err(invalid("max_events must be 1..64"));
                }
                let client = self.mqtt_client(&args.client_id)?;
                let mut events = client.events.lock().map_err(|_| {
                    BridgeError::new("state_unavailable", "event queue is poisoned")
                })?;
                let mut output = Vec::new();
                let mut bytes = 0usize;
                let mut stopped = None;
                for _ in 0..args.max_events {
                    let event = if let Some(event) = events.pending.take() {
                        Some(event)
                    } else {
                        match events.receiver.try_recv() {
                            Ok(event) => event,
                            Err(error) => {
                                stopped = Some(error.to_string());
                                None
                            }
                        }
                    };
                    let Some(event) = event else { break };
                    let value = serde_json::to_value(&event).map_err(serialization)?;
                    let size = serde_json::to_vec(&value).map_err(serialization)?.len();
                    if size > EVENT_BUDGET.saturating_sub(bytes) {
                        events.pending = Some(event);
                        break;
                    }
                    bytes += size;
                    output.push(value);
                }
                Ok(
                    json!({"events":output,"status":client.adapter.status(),"receiver_error":stopped}),
                )
            }
            "mqtt.wait_connected" => {
                let args: WaitConnected = decode_args(args)?;
                let timeout = duration(args.timeout_ms)?;
                let (client, running) = self.mqtt_operation(&args.client_id, &args.operation_id)?;
                let epoch = client
                    .adapter
                    .wait_connected(timeout, &running.0.cancellation)
                    .map_err(mqtt_error)?;
                Ok(json!({"connection_epoch":epoch}))
            }
            "mqtt.publish" => {
                let args: Publish = decode_args(args)?;
                let qos = match args.qos {
                    0 => MqttQos::AtMostOnce,
                    1 => MqttQos::AtLeastOnce,
                    2 => MqttQos::ExactlyOnce,
                    _ => return Err(invalid("publication qos must be 0, 1 or 2")),
                };
                let topic =
                    Topic::new(args.topic).map_err(|_| invalid("invalid publication topic"))?;
                let payload = serde_json::to_vec(&args.payload).map_err(serialization)?;
                let (client, running) = self.mqtt_operation(&args.client_id, &args.operation_id)?;
                let receipt = client
                    .adapter
                    .publish_message_with_qos(&topic, &payload, qos, &running.0.cancellation)
                    .map_err(transport_error)?;
                Ok(json!({"locally_accepted":true,"local_message_id":receipt.local_message_id}))
            }
            "mqtt.subscribe" => {
                let args: Subscribe = decode_args(args)?;
                let subscription = args.subscription.build()?;
                let (client, running) = self.mqtt_operation(&args.client_id, &args.operation_id)?;
                let receipt = client
                    .adapter
                    .subscribe(subscription, &running.0.cancellation)
                    .map_err(transport_error)?;
                Ok(json!({"locally_accepted":true,"local_message_id":receipt.local_message_id}))
            }
            "mqtt.unsubscribe" => {
                let args: Unsubscribe = decode_args(args)?;
                let (client, running) = self.mqtt_operation(&args.client_id, &args.operation_id)?;
                let receipt = client
                    .adapter
                    .unsubscribe(&args.filter, &running.0.cancellation)
                    .map_err(transport_error)?;
                Ok(json!({"locally_accepted":true,"local_message_id":receipt.local_message_id}))
            }
            _ => Err(BridgeError::new(
                "unsupported_operation",
                "unknown network operation",
            )),
        }
    }
}

impl OperationHandler for NetworkHandler {
    fn operations(&self) -> Vec<&'static str> {
        OPERATIONS.to_vec()
    }
    fn dispatch(&self, operation: &str, args: Value) -> Result<Option<Value>, BridgeError> {
        if !OPERATIONS.contains(&operation) {
            return Ok(None);
        }
        self.dispatch_inner(operation, args).map(Some)
    }
    fn close(&self) -> Result<(), BridgeError> {
        let clients = {
            let mut state = self.state()?;
            if state.closed {
                return Ok(());
            }
            state.closed = true;
            for operation in state.operations.values() {
                operation.cancellation.cancel();
            }
            state.http.clear();
            state
                .mqtt
                .drain()
                .map(|(_, client)| client)
                .collect::<Vec<_>>()
        };
        let mut first_error = None;
        for client in clients {
            if let Err(error) = client.adapter.shutdown() {
                if first_error.is_none() {
                    first_error = Some(mqtt_error(error));
                }
            }
        }
        first_error.map_or(Ok(()), Err)
    }
}
impl Drop for NetworkHandler {
    fn drop(&mut self) {
        let _ = self.close();
        if let Some(runtime) = self.runtime.take() {
            runtime.shutdown_background();
        }
    }
}

fn cancel_resource(state: &State, resource: &str) {
    for operation in state.operations.values() {
        if operation
            .resources
            .lock()
            .unwrap_or_else(|p| p.into_inner())
            .iter()
            .any(|s| s == resource)
        {
            operation.cancellation.cancel();
        }
    }
}
fn valid_id(id: &str) -> Result<(), BridgeError> {
    if id.is_empty() || id.len() > 128 || id.chars().any(char::is_control) {
        Err(invalid("ID must contain 1..128 bytes without controls"))
    } else {
        Ok(())
    }
}
fn duration(ms: u64) -> Result<Duration, BridgeError> {
    if !(1..=86_400_000).contains(&ms) {
        Err(invalid("timeout must be 1..86400000 milliseconds"))
    } else {
        Ok(Duration::from_millis(ms))
    }
}
fn invalid(message: &str) -> BridgeError {
    BridgeError::new("invalid_arguments", message)
}
fn capacity() -> BridgeError {
    BridgeError::new(
        "state_capacity",
        "close unused clients or remove finished operations",
    )
}
fn http_missing() -> BridgeError {
    BridgeError::new("client_not_found", "HTTP client is not registered")
}
fn mqtt_missing() -> BridgeError {
    BridgeError::new("client_not_found", "MQTT client is not registered")
}
fn serialization(_: serde_json::Error) -> BridgeError {
    BridgeError::new("serialization_error", "result could not be encoded")
}
fn http_error(error: HttpError) -> BridgeError {
    let code = match &error {
        HttpError::Cancelled { .. } => "cancelled",
        HttpError::Timeout => "timeout",
        HttpError::Configuration(_) | HttpError::Header(_) => "invalid_arguments",
        HttpError::ResponseTooLarge { .. } => "response_too_large",
        HttpError::PartialUpload { .. } => "partial_upload",
        _ => "http_error",
    };
    BridgeError::new(
        code,
        format!("{error}; delivery={:?}", error.delivery_certainty()),
    )
}
fn mqtt_error(error: MqttError) -> BridgeError {
    let code = match &error {
        MqttError::Cancelled => "cancelled",
        MqttError::Timeout => "timeout",
        MqttError::Configuration(_) => "invalid_arguments",
        _ => "mqtt_error",
    };
    BridgeError::new(code, error.to_string())
}
fn transport_error(error: TransportError) -> BridgeError {
    BridgeError::new(
        "transport_error",
        format!(
            "{}; kind={:?}; delivery={:?}",
            error.message, error.kind, error.delivery
        ),
    )
}
fn response_value(response: HttpResponse) -> Result<Value, BridgeError> {
    // Empty object-store success bodies are valid; other non-JSON bodies remain text.
    let body = if response.body.is_empty() {
        Value::Null
    } else {
        serde_json::from_slice(&response.body)
            .unwrap_or_else(|_| Value::String(String::from_utf8_lossy(&response.body).into_owned()))
    };
    Ok(json!({"status":response.status,"body":body}))
}

#[derive(Deserialize)]
#[serde(deny_unknown_fields)]
struct Id {
    id: String,
}
#[derive(Deserialize)]
#[serde(deny_unknown_fields)]
struct HttpOpen {
    id: String,
    base_url: String,
    #[serde(default)]
    options: HttpOptionArgs,
    #[serde(default)]
    headers: BTreeMap<String, String>,
}
#[derive(Default, Deserialize)]
#[serde(default, deny_unknown_fields)]
struct HttpOptionArgs {
    connect_timeout_ms: Option<u64>,
    request_timeout_ms: Option<u64>,
    read_timeout_ms: Option<u64>,
    max_response_bytes: Option<usize>,
    allow_plaintext: bool,
    additional_ca_pem: String,
}
impl HttpOptionArgs {
    fn build(self) -> Result<HttpOptions, BridgeError> {
        let mut options = HttpOptions {
            allow_plaintext: self.allow_plaintext,
            additional_ca_pem: self.additional_ca_pem.into_bytes(),
            ..HttpOptions::default()
        };
        if let Some(ms) = self.connect_timeout_ms {
            options.connect_timeout = duration(ms)?;
        }
        if let Some(ms) = self.request_timeout_ms {
            options.request_timeout = duration(ms)?;
        }
        if let Some(ms) = self.read_timeout_ms {
            options.read_timeout = duration(ms)?;
        }
        if let Some(bytes) = self.max_response_bytes {
            if !(1..=flashforge_sdk::protocol::MAX_DOCUMENT_BYTES).contains(&bytes) {
                return Err(invalid(
                    "native HTTP response limit must be 1..1048576 bytes",
                ));
            }
            options.max_response_bytes = bytes;
        }
        Ok(options)
    }
}
#[derive(Deserialize)]
#[serde(deny_unknown_fields)]
struct Bearer {
    client_id: String,
    token: String,
}
#[derive(Deserialize)]
#[serde(deny_unknown_fields)]
struct JsonRequest {
    client_id: String,
    operation_id: String,
    route: String,
    body: Option<Value>,
}
#[derive(Deserialize)]
#[serde(deny_unknown_fields)]
struct FileArgs {
    path: PathBuf,
    file_name: String,
    field_name: String,
}
impl FileArgs {
    fn build(self) -> Result<UploadFile, BridgeError> {
        UploadFile::new(self.path, self.file_name, self.field_name).map_err(http_error)
    }
}
#[derive(Deserialize)]
#[serde(deny_unknown_fields)]
struct MultipartUpload {
    client_id: String,
    operation_id: String,
    route: String,
    file: FileArgs,
    #[serde(default)]
    fields: BTreeMap<String, String>,
}
#[derive(Deserialize)]
#[serde(deny_unknown_fields)]
struct PairPart {
    client_id: String,
    route: String,
    file: FileArgs,
    #[serde(default)]
    fields: BTreeMap<String, String>,
}
#[derive(Deserialize)]
#[serde(deny_unknown_fields)]
struct CloudPair {
    operation_id: String,
    gcode: PairPart,
    thumbnail: PairPart,
}
#[derive(Deserialize)]
#[serde(deny_unknown_fields)]
struct Download {
    client_id: String,
    operation_id: String,
    route: String,
    destination: PathBuf,
    max_bytes: u64,
}
#[derive(Deserialize)]
#[serde(deny_unknown_fields)]
struct SignedDownload {
    client_id: String,
    operation_id: String,
    url: String,
    destination: PathBuf,
    max_bytes: u64,
}
#[derive(Deserialize)]
#[serde(deny_unknown_fields)]
struct LanRequest {
    client_id: String,
    operation_id: String,
    serial_number: String,
    check_code: String,
    upload: Option<LanUpload>,
}
#[derive(Deserialize)]
#[serde(deny_unknown_fields)]
struct CloudOperation<T> {
    client_id: String,
    operation_id: String,
    request: T,
}
#[derive(Deserialize)]
#[serde(deny_unknown_fields)]
struct CloudObjectUpload {
    client_id: String,
    operation_id: String,
    plan: flashforge_sdk::cloud_services::ObjectUploadPlan,
    path: PathBuf,
    expected_size: Option<u64>,
}
#[derive(Deserialize)]
#[serde(deny_unknown_fields)]
struct LanControl {
    client_id: String,
    operation_id: String,
    serial_number: String,
    check_code: String,
    command: flashforge_sdk::commands::DeviceCommand,
}
#[derive(Deserialize)]
#[serde(deny_unknown_fields)]
struct LanCurrentJob {
    client_id: String,
    operation_id: String,
    serial_number: String,
    check_code: String,
    action: flashforge_sdk::commands::JobAction,
}
#[derive(Deserialize)]
#[serde(deny_unknown_fields)]
struct LanPrint {
    client_id: String,
    operation_id: String,
    serial_number: String,
    check_code: String,
    job: flashforge_sdk::commands::LanPrintJob,
}
#[derive(Deserialize)]
#[serde(deny_unknown_fields)]
struct LanThumbnail {
    client_id: String,
    operation_id: String,
    serial_number: String,
    check_code: String,
    file_name: String,
}
#[derive(Deserialize)]
#[serde(deny_unknown_fields)]
struct Discover {
    operation_id: String,
    config: flashforge_sdk::discovery::DiscoveryConfig,
}
fn yes() -> bool {
    true
}
#[derive(Deserialize)]
#[serde(deny_unknown_fields)]
struct MqttOpen {
    id: String,
    host: String,
    port: u16,
    client_id: String,
    #[serde(default = "yes")]
    tls: bool,
    ca_pem: Option<String>,
    credentials: Option<Credentials>,
    #[serde(default)]
    subscriptions: Vec<SubscriptionArgs>,
    event_capacity: Option<usize>,
    request_capacity: Option<usize>,
    max_packet_bytes: Option<usize>,
    command_timeout_ms: Option<u64>,
    connection_timeout_ms: Option<u64>,
    shutdown_timeout_ms: Option<u64>,
    keep_alive_secs: Option<u64>,
    reconnect_initial_ms: Option<u64>,
    reconnect_maximum_ms: Option<u64>,
    reconnect_maximum_attempts: Option<u32>,
}
#[derive(Deserialize)]
#[serde(deny_unknown_fields)]
struct Credentials {
    username: String,
    password: String,
}
#[derive(Deserialize)]
#[serde(deny_unknown_fields)]
struct SubscriptionArgs {
    filter: String,
    #[serde(default)]
    qos: u8,
}
impl SubscriptionArgs {
    fn build(self) -> Result<Subscription, BridgeError> {
        let qos = match self.qos {
            0 => MqttQos::AtMostOnce,
            1 => MqttQos::AtLeastOnce,
            2 => MqttQos::ExactlyOnce,
            _ => return Err(invalid("subscription qos must be 0, 1 or 2")),
        };
        Subscription::new(self.filter, qos).map_err(mqtt_error)
    }
}
fn default_events() -> usize {
    16
}
#[derive(Deserialize)]
#[serde(deny_unknown_fields)]
struct Events {
    client_id: String,
    #[serde(default = "default_events")]
    max_events: usize,
}
#[derive(Deserialize)]
#[serde(deny_unknown_fields)]
struct WaitConnected {
    client_id: String,
    operation_id: String,
    timeout_ms: u64,
}
#[derive(Deserialize)]
#[serde(deny_unknown_fields)]
struct Publish {
    client_id: String,
    operation_id: String,
    topic: String,
    payload: Value,
    #[serde(default)]
    qos: u8,
}
#[derive(Deserialize)]
#[serde(deny_unknown_fields)]
struct Subscribe {
    client_id: String,
    operation_id: String,
    subscription: SubscriptionArgs,
}
#[derive(Deserialize)]
#[serde(deny_unknown_fields)]
struct Unsubscribe {
    client_id: String,
    operation_id: String,
    filter: String,
}
