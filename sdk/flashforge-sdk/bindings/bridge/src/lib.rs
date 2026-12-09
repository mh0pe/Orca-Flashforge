//! Versioned JSON dispatch shared by Python and JNI native adapters.
//!
//! Codec operations perform no I/O. Session/job operations record host observations.
//! Optional network operations are supplied by a concurrent extension handler.
#![forbid(unsafe_code)]

use flashforge_sdk::lifecycle::{
    ApplyOutcome, CorrelatedJobEvent, JobTracker, SessionGeneration, SessionLifecycle,
};
use flashforge_sdk::models::{DeviceId, JobId, MaterialMapping, PrintOptions};
use flashforge_sdk::protocol::{self, CloudFileJob, CloudFileMetadata, CloudLocalFileJob};
use flashforge_sdk::{
    cloud, cloud_services, commands, connection_events, discovery, lan, presets, saved_devices,
    telemetry,
};
use serde::{Deserialize, Serialize, de::DeserializeOwned};
use serde_json::{Value, json};
use std::collections::HashMap;
use std::fmt;
use std::net::{Ipv4Addr, SocketAddrV4};
use std::panic::{AssertUnwindSafe, catch_unwind};
use std::sync::atomic::{AtomicBool, Ordering};
use std::sync::{Arc, Condvar, Mutex, MutexGuard};

#[cfg(feature = "network")]
mod network;

pub const API_VERSION: u32 = 1;
pub const MAX_REQUEST_BYTES: usize = 2 * protocol::MAX_DOCUMENT_BYTES;
/// Raw imported JSON can expand when embedded in JSON, alongside existing
/// bounded metadata. Ordinary operations retain their smaller request limit.
pub const MAX_IMPORT_REQUEST_BYTES: usize = 4 * protocol::MAX_DOCUMENT_BYTES;
pub const MAX_RESPONSE_BYTES: usize = 2 * protocol::MAX_DOCUMENT_BYTES;
pub const MAX_TRACKED_JOBS: usize = 1024;

const BASE_OPERATIONS: &[&str] = &[
    "sdk.info",
    "codec.decode_device_detail",
    "codec.decode_connection_status_event",
    "codec.decode_local_job_response",
    "codec.decode_job_event",
    "codec.encode_material_mappings",
    "codec.encode_cloud_local_file_job",
    "codec.encode_cloud_file_job",
    "session.start",
    "codec.encode_connection_local_file_job",
    "codec.encode_connection_cloud_file_job",
    "codec.decode_extended_device_detail",
    "codec.decode_extended_connection_status_event",
    "codec.decode_cloud_device_entry",
    "codec.build_cloud_password_token_request",
    "codec.build_cloud_refresh_token_request",
    "codec.build_cloud_sms_token_request",
    "codec.build_cloud_sms_code_request",
    "codec.build_cloud_sign_out_request",
    "codec.build_cloud_creator_profile_request",
    "codec.build_cloud_device_list_request",
    "codec.build_cloud_mqtt_config_request",
    "codec.build_cloud_device_product_detail_request",
    "codec.build_cloud_device_gcode_list_request",
    "codec.decode_cloud_token_response",
    "codec.decode_cloud_creator_profile_response",
    "codec.decode_cloud_device_list_response",
    "codec.decode_cloud_mqtt_config_response",
    "codec.decode_cloud_device_product_detail_response",
    "codec.build_cloud_bind_device_request",
    "codec.build_cloud_unbind_device_request",
    "codec.build_cloud_account_relationship_request",
    "codec.build_cloud_time_lapse_list_request",
    "codec.build_cloud_time_lapse_delete_request",
    "codec.build_cloud_upload_policy_request",
    "codec.build_cloud_local_file_job_request",
    "codec.build_cloud_file_job_request",
    "codec.build_cloud_cancel_slice_task_request",
    "codec.build_cloud_retry_slice_task_request",
    "codec.build_cloud_preset_query_request",
    "codec.build_cloud_preset_push_request",
    "codec.build_cloud_preset_delete_request",
    "codec.decode_cloud_preset_query_response",
    "codec.decode_cloud_preset_push_response",
    "codec.decode_cloud_preset_delete_response",
    "codec.decode_cloud_bind_device_response",
    "codec.decode_cloud_account_relationship_response",
    "codec.decode_cloud_service_acknowledgement",
    "codec.decode_cloud_time_lapse_list_response",
    "codec.decode_cloud_gcode_list_response",
    "codec.decode_cloud_job_results",
    "codec.decode_cloud_upload_policy_response",
    "codec.build_cloud_object_upload_plan",
    "codec.encode_sync_login",
    "codec.build_sync_login_publication",
    "codec.connection_subscription_topics",
    "codec.mqtt_topic_matches_filter",
    "codec.plan_saved_device_import",
    "codec.decode_connection_event",
    "codec.decode_lan_product",
    "codec.decode_lan_gcode_list",
    "codec.decode_lan_thumbnail",
    "codec.encode_connection_command",
    "codec.encode_lan_control",
    "codec.encode_lan_current_job_control",
    "codec.encode_lan_wan_bind_notification",
    "codec.encode_lan_print_job",
    "codec.encode_lan_thumbnail_request",
    "codec.encode_discovery_probe",
    "codec.discovery_probe_profile",
    "codec.decode_discovery_response",
    "session.state",
    "session.connected",
    "session.request_stop",
    "session.mark_quiescent",
    "session.close",
    "job.create",
    "job.apply",
    "job.get",
    "job.remove",
];

/// Stable machine-readable category plus a diagnostic that must not contain secrets.
#[derive(Clone, Debug, Serialize)]
pub struct BridgeError {
    pub code: &'static str,
    pub message: String,
}

impl BridgeError {
    pub fn new(code: &'static str, message: impl Into<String>) -> Self {
        Self {
            code,
            message: message.into(),
        }
    }
}
impl fmt::Display for BridgeError {
    fn fmt(&self, f: &mut fmt::Formatter<'_>) -> fmt::Result {
        write!(f, "{}: {}", self.code, self.message)
    }
}
impl std::error::Error for BridgeError {}

/// Concurrent native operations. Implementations must not hold a global lock across I/O.
/// `None` means the operation is not implemented by this handler.
pub trait OperationHandler: Send + Sync {
    fn operations(&self) -> Vec<&'static str>;
    fn dispatch(&self, operation: &str, args: Value) -> Result<Option<Value>, BridgeError>;
    fn close(&self) -> Result<(), BridgeError> {
        Ok(())
    }
}

#[derive(Default)]
struct LifecycleState {
    session: SessionLifecycle,
    jobs: HashMap<(u64, JobId), JobTracker>,
}

enum ShutdownState {
    Open,
    Closing,
    Complete(Result<(), BridgeError>),
}

/// One independently owned client. Dispatch is concurrent; lifecycle mutations are atomic.
/// Neither Python's GIL nor a JNI registry lock should be held while dispatch executes.
pub struct Bridge {
    state: Mutex<LifecycleState>,
    handler: Option<Arc<dyn OperationHandler>>,
    closed: AtomicBool,
    shutdown: Mutex<ShutdownState>,
    shutdown_complete: Condvar,
}

impl Bridge {
    pub fn new() -> Result<Self, BridgeError> {
        #[cfg(feature = "network")]
        {
            Ok(Self::with_handler(network::new_handler()?))
        }
        #[cfg(not(feature = "network"))]
        {
            Ok(Self::offline())
        }
    }

    pub fn offline() -> Self {
        Self {
            state: Mutex::new(LifecycleState::default()),
            handler: None,
            closed: AtomicBool::new(false),
            shutdown: Mutex::new(ShutdownState::Open),
            shutdown_complete: Condvar::new(),
        }
    }

    pub fn with_handler(handler: Arc<dyn OperationHandler>) -> Self {
        Self {
            state: Mutex::new(LifecycleState::default()),
            handler: Some(handler),
            closed: AtomicBool::new(false),
            shutdown: Mutex::new(ShutdownState::Open),
            shutdown_complete: Condvar::new(),
        }
    }

    pub fn is_closed(&self) -> bool {
        self.closed.load(Ordering::Acquire)
    }

    /// Stops admission and asks the optional handler to cancel/close its owned resources.
    /// Concurrent and repeated callers receive the same completed shutdown result.
    /// An in-flight operation may still return its explicit cancellation/unknown outcome.
    pub fn close(&self) -> Result<(), BridgeError> {
        let mut shutdown = self.shutdown.lock().unwrap_or_else(|p| p.into_inner());
        loop {
            match &*shutdown {
                ShutdownState::Complete(result) => return result.clone(),
                ShutdownState::Closing => {
                    shutdown = self
                        .shutdown_complete
                        .wait(shutdown)
                        .unwrap_or_else(|p| p.into_inner());
                }
                ShutdownState::Open => {
                    *shutdown = ShutdownState::Closing;
                    self.closed.store(true, Ordering::Release);
                    break;
                }
            }
        }
        drop(shutdown);
        // No lifecycle, native registry, or shutdown mutex covers handler I/O.
        let result = catch_unwind(AssertUnwindSafe(|| {
            self.handler
                .as_ref()
                .map_or(Ok(()), |handler| handler.close())
        }))
        .unwrap_or_else(|_| {
            Err(BridgeError::new(
                "shutdown_failed",
                "shutdown panicked; resource completion is unknown",
            ))
        });
        *self.shutdown.lock().unwrap_or_else(|p| p.into_inner()) =
            ShutdownState::Complete(result.clone());
        self.shutdown_complete.notify_all();
        result
    }

    /// Every request returns a versioned JSON response, including malformed requests.
    pub fn dispatch(&self, request: &str) -> String {
        match catch_unwind(AssertUnwindSafe(|| self.dispatch_inner(request))) {
            Ok(response) => response,
            Err(_) => response(
                None,
                Err(BridgeError::new(
                    "internal_error",
                    "operation panicked; its outcome is unknown",
                )),
            ),
        }
    }

    fn dispatch_inner(&self, input: &str) -> String {
        if input.len() > MAX_REQUEST_BYTES
            && (input.len() > MAX_IMPORT_REQUEST_BYTES
                || !matches!(serde_json::from_str::<OperationEnvelope>(input),
                    Ok(envelope) if envelope.operation == "codec.plan_saved_device_import"))
        {
            return response(
                None,
                Err(BridgeError::new(
                    "request_too_large",
                    "request exceeds the bridge document limit",
                )),
            );
        }
        let request: Request = match serde_json::from_str(input) {
            Ok(request) => request,
            Err(error) => {
                return response(
                    None,
                    Err(BridgeError::new(
                        "invalid_request",
                        format!(
                            "invalid request at line {}, column {}",
                            error.line(),
                            error.column()
                        ),
                    )),
                );
            }
        };
        if request.request_id.as_ref().is_some_and(|id| id.len() > 256) {
            return response(
                None,
                Err(BridgeError::new(
                    "invalid_request",
                    "request_id exceeds 256 bytes",
                )),
            );
        }
        if request.api_version != API_VERSION {
            return response(
                request.request_id,
                Err(BridgeError::new(
                    "unsupported_api_version",
                    "this bridge supports api_version 1",
                )),
            );
        }
        if request.operation.is_empty()
            || request.operation.len() > 128
            || !request.args.is_object()
        {
            return response(
                request.request_id,
                Err(BridgeError::new(
                    "invalid_request",
                    "operation must have 1..128 bytes and args must be an object",
                )),
            );
        }
        if self.is_closed() {
            return response(
                request.request_id,
                Err(BridgeError::new("client_closed", "client is closed")),
            );
        }
        response(
            request.request_id,
            self.run(&request.operation, request.args),
        )
    }

    fn state(&self) -> Result<MutexGuard<'_, LifecycleState>, BridgeError> {
        self.state
            .lock()
            .map_err(|_| BridgeError::new("state_unavailable", "lifecycle state is poisoned"))
    }

    fn run(&self, operation: &str, args: Value) -> Result<Value, BridgeError> {
        match operation {
            "sdk.info" => {
                let _: NoArgs = decode_args(args)?;
                let mut operations: Vec<&str> = BASE_OPERATIONS.to_vec();
                if let Some(handler) = &self.handler {
                    operations.extend(handler.operations());
                }
                operations.sort_unstable();
                operations.dedup();
                Ok(
                    json!({"api_version": API_VERSION, "bridge_version": env!("CARGO_PKG_VERSION"), "operations": operations, "network_enabled": self.handler.is_some(), "max_request_bytes": MAX_REQUEST_BYTES, "max_saved_device_import_request_bytes": MAX_IMPORT_REQUEST_BYTES, "max_response_bytes": MAX_RESPONSE_BYTES}),
                )
            }
            "codec.decode_device_detail" | "codec.decode_extended_device_detail" => {
                let args: DetailArgs = decode_args(args)?;
                let dialect = match args.dialect {
                    DetailDialect::LanHttp => protocol::DeviceDetailDialect::LanHttp,
                    DetailDialect::CloudHttp => protocol::DeviceDetailDialect::CloudHttp,
                    DetailDialect::Connection => protocol::DeviceDetailDialect::Connection,
                };
                if operation == "codec.decode_extended_device_detail" {
                    value(
                        telemetry::decode_extended_device_detail(
                            dialect,
                            &payload_bytes(&args.payload)?,
                        )
                        .map_err(codec_error)?,
                    )
                } else {
                    value(
                        protocol::decode_device_detail(dialect, &payload_bytes(&args.payload)?)
                            .map_err(codec_error)?,
                    )
                }
            }
            "codec.build_cloud_password_token_request" => value(
                cloud::build_password_token_request(&decode_args(args)?).map_err(codec_error)?,
            ),
            "codec.build_cloud_refresh_token_request" => {
                value(cloud::build_refresh_token_request(&decode_args(args)?).map_err(codec_error)?)
            }
            "codec.build_cloud_sms_token_request" => {
                value(cloud::build_sms_token_request(&decode_args(args)?).map_err(codec_error)?)
            }
            "codec.build_cloud_sms_code_request" => {
                value(cloud::build_sms_code_request(&decode_args(args)?).map_err(codec_error)?)
            }
            "codec.build_cloud_sign_out_request" => {
                value(cloud::build_sign_out_request(&decode_args(args)?).map_err(codec_error)?)
            }
            "codec.build_cloud_creator_profile_request" => value(
                cloud::build_creator_profile_request(&decode_args(args)?).map_err(codec_error)?,
            ),
            "codec.build_cloud_device_list_request" => {
                let args: CloudDeviceListArgs = decode_args(args)?;
                value(
                    cloud::build_device_list_request(&args.session, &args.query)
                        .map_err(codec_error)?,
                )
            }
            "codec.build_cloud_mqtt_config_request" => {
                value(cloud::build_mqtt_config_request(&decode_args(args)?).map_err(codec_error)?)
            }
            "codec.build_cloud_device_product_detail_request"
            | "codec.build_cloud_device_gcode_list_request" => {
                let args: CloudDeviceArgs = decode_args(args)?;
                value(
                    if operation == "codec.build_cloud_device_product_detail_request" {
                        cloud::build_device_product_detail_request(&args.session, &args.device_id)
                    } else {
                        cloud::build_device_gcode_list_request(&args.session, &args.device_id)
                    }
                    .map_err(codec_error)?,
                )
            }
            "codec.decode_cloud_token_response" => {
                let args: PayloadArgs = decode_args(args)?;
                value(
                    cloud::decode_token_response(&payload_bytes(&args.payload)?)
                        .map_err(codec_error)?,
                )
            }
            "codec.decode_cloud_creator_profile_response" => {
                let args: PayloadArgs = decode_args(args)?;
                value(
                    cloud::decode_creator_profile_response(&payload_bytes(&args.payload)?)
                        .map_err(codec_error)?,
                )
            }
            "codec.decode_cloud_device_list_response" => {
                let args: PayloadArgs = decode_args(args)?;
                value(
                    cloud::decode_device_list_response(&payload_bytes(&args.payload)?)
                        .map_err(codec_error)?,
                )
            }
            "codec.decode_cloud_mqtt_config_response" => {
                let args: PayloadArgs = decode_args(args)?;
                value(
                    cloud::decode_mqtt_config_response(&payload_bytes(&args.payload)?)
                        .map_err(codec_error)?,
                )
            }
            "codec.decode_cloud_device_product_detail_response" => {
                let args: PayloadArgs = decode_args(args)?;
                value(
                    cloud::decode_device_product_detail_response(&payload_bytes(&args.payload)?)
                        .map_err(codec_error)?,
                )
            }
            "codec.build_cloud_bind_device_request" => {
                let args: CloudBindArgs = decode_args(args)?;
                value(
                    cloud_services::build_bind_device_request(&args.session, &args.request)
                        .map_err(codec_error)?,
                )
            }
            "codec.build_cloud_unbind_device_request" => {
                let args: CloudDeviceArgs = decode_args(args)?;
                value(
                    cloud_services::build_unbind_device_request(&args.session, &args.device_id)
                        .map_err(codec_error)?,
                )
            }
            "codec.build_cloud_account_relationship_request" => {
                let args: CloudRelationshipArgs = decode_args(args)?;
                value(
                    cloud_services::build_account_relationship_request(&args.session, &args.email)
                        .map_err(codec_error)?,
                )
            }
            "codec.build_cloud_time_lapse_list_request" => {
                let args: CloudTimeLapseArgs = decode_args(args)?;
                value(
                    cloud_services::build_time_lapse_list_request(
                        &args.session,
                        &args.device_id,
                        args.page_size,
                    )
                    .map_err(codec_error)?,
                )
            }
            "codec.build_cloud_time_lapse_delete_request" => {
                let args: CloudDeleteVideosArgs = decode_args(args)?;
                value(
                    cloud_services::build_time_lapse_delete_request(&args.session, &args.job_ids)
                        .map_err(codec_error)?,
                )
            }
            "codec.build_cloud_upload_policy_request" => {
                let args: CloudUploadPolicyArgs = decode_args(args)?;
                value(
                    cloud_services::build_upload_policy_request(&args.session, &args.request)
                        .map_err(codec_error)?,
                )
            }
            "codec.decode_cloud_upload_policy_response" => {
                let args: CloudUploadPolicyResponseArgs = decode_args(args)?;
                value(
                    cloud_services::decode_upload_policy_response(
                        &payload_bytes(&args.payload)?,
                        &args.requested_keys,
                    )
                    .map_err(codec_error)?,
                )
            }
            "codec.build_cloud_object_upload_plan" => {
                let args: CloudObjectPlanArgs = decode_args(args)?;
                value(
                    cloud_services::build_object_upload_plan(&args.policy, &args.key)
                        .map_err(codec_error)?,
                )
            }
            "codec.decode_cloud_bind_device_response" => {
                let args: PayloadArgs = decode_args(args)?;
                value(
                    cloud_services::decode_bind_device_response(&payload_bytes(&args.payload)?)
                        .map_err(codec_error)?,
                )
            }
            "codec.decode_cloud_account_relationship_response" => {
                let args: PayloadArgs = decode_args(args)?;
                value(
                    cloud_services::decode_account_relationship_response(&payload_bytes(
                        &args.payload,
                    )?)
                    .map_err(codec_error)?,
                )
            }
            "codec.decode_cloud_service_acknowledgement" => {
                let args: PayloadArgs = decode_args(args)?;
                value(
                    cloud_services::decode_service_acknowledgement(&payload_bytes(&args.payload)?)
                        .map_err(codec_error)?,
                )
            }
            "codec.decode_cloud_time_lapse_list_response" => {
                let args: PayloadArgs = decode_args(args)?;
                value(
                    cloud_services::decode_time_lapse_list_response(&payload_bytes(&args.payload)?)
                        .map_err(codec_error)?,
                )
            }
            "codec.decode_cloud_gcode_list_response" => {
                let args: PayloadArgs = decode_args(args)?;
                value(
                    cloud_services::decode_cloud_gcode_list_response(&payload_bytes(
                        &args.payload,
                    )?)
                    .map_err(codec_error)?,
                )
            }
            "codec.decode_cloud_job_results" => {
                let args: PayloadArgs = decode_args(args)?;
                value(
                    cloud_services::decode_cloud_job_results(&payload_bytes(&args.payload)?)
                        .map_err(codec_error)?,
                )
            }
            "codec.build_cloud_local_file_job_request" => {
                let args: CloudJobRequestArgs<LocalJobArgs> = decode_args(args)?;
                value(
                    cloud_services::build_cloud_local_file_job_request(
                        &args.session,
                        &args.job.into(),
                    )
                    .map_err(codec_error)?,
                )
            }
            "codec.build_cloud_file_job_request" => {
                let args: CloudJobRequestArgs<CloudJobArgs> = decode_args(args)?;
                value(
                    cloud_services::build_cloud_file_job_request(&args.session, &args.job.into())
                        .map_err(codec_error)?,
                )
            }
            "codec.build_cloud_cancel_slice_task_request"
            | "codec.build_cloud_retry_slice_task_request" => {
                let args: CloudSliceTaskArgs = decode_args(args)?;
                value(
                    if operation == "codec.build_cloud_cancel_slice_task_request" {
                        cloud_services::build_cancel_slice_task_request(
                            &args.session,
                            &args.task_id,
                        )
                    } else {
                        cloud_services::build_retry_slice_task_request(&args.session, &args.task_id)
                    }
                    .map_err(codec_error)?,
                )
            }
            "codec.build_cloud_preset_query_request" => value(
                presets::build_preset_query_request(&decode_args(args)?).map_err(codec_error)?,
            ),
            "codec.build_cloud_preset_push_request" => {
                let args: CloudPresetPushArgs = decode_args(args)?;
                value(
                    presets::build_preset_push_request(&args.session, &args.request)
                        .map_err(codec_error)?,
                )
            }
            "codec.build_cloud_preset_delete_request" => {
                let args: CloudPresetDeleteArgs = decode_args(args)?;
                value(
                    presets::build_preset_delete_request(&args.session, &args.setting_id)
                        .map_err(codec_error)?,
                )
            }
            "codec.decode_cloud_preset_query_response" => {
                let args: PayloadArgs = decode_args(args)?;
                value(
                    presets::decode_preset_query_response(&payload_bytes(&args.payload)?)
                        .map_err(codec_error)?,
                )
            }
            "codec.decode_cloud_preset_push_response" => {
                let args: PayloadArgs = decode_args(args)?;
                value(
                    presets::decode_preset_push_response(&payload_bytes(&args.payload)?)
                        .map_err(codec_error)?,
                )
            }
            "codec.decode_cloud_preset_delete_response" => {
                let args: CloudPresetDeleteResponseArgs = decode_args(args)?;
                value(
                    presets::decode_preset_delete_response(
                        &payload_bytes(&args.payload)?,
                        &args.expected_setting_id,
                    )
                    .map_err(codec_error)?,
                )
            }
            "codec.encode_sync_login" => {
                let args: SyncLoginArgs = decode_args(args)?;
                encoded_json(
                    connection_events::encode_sync_login(&args.client_id).map_err(codec_error)?,
                )
            }
            "codec.build_sync_login_publication" => {
                let args: SyncLoginPublicationArgs = decode_args(args)?;
                let plan = connection_events::build_sync_login_publication(
                    &args.client_id,
                    &args.user_topic,
                )
                .map_err(codec_error)?;
                Ok(json!({"topic":plan.topic,"qos":plan.qos,"payload":encoded_json(plan.payload)?}))
            }
            "codec.connection_subscription_topics" => {
                let args: SubscriptionTopicsArgs = decode_args(args)?;
                value(
                    connection_events::SubscriptionTopics::from_config(
                        &args.config,
                        &args.selected_devices,
                    )
                    .map_err(codec_error)?,
                )
            }
            "codec.decode_connection_event" => {
                let args: PayloadArgs = decode_args(args)?;
                value(
                    connection_events::decode_connection_event(&payload_bytes(&args.payload)?)
                        .map_err(codec_error)?,
                )
            }
            "codec.mqtt_topic_matches_filter" => {
                let args: MqttTopicFilterArgs = decode_args(args)?;
                Ok(json!({"matches": connection_events::topic_matches_filter(
                    &args.topic,
                    &args.filter,
                ).map_err(codec_error)?}))
            }
            "codec.plan_saved_device_import" => {
                let args: SavedDeviceImportArgs = decode_args(args)?;
                let input = match &args.payload {
                    Value::String(raw) => raw.as_bytes().to_vec(),
                    value => payload_bytes(value)?,
                };
                value(
                    saved_devices::plan_legacy_device_import(&input, &args.existing)
                        .map_err(codec_error)?,
                )
            }
            "codec.decode_cloud_device_entry" => {
                let args: PayloadArgs = decode_args(args)?;
                value(
                    telemetry::decode_cloud_device_entry(&payload_bytes(&args.payload)?)
                        .map_err(codec_error)?,
                )
            }
            "codec.decode_lan_product" => {
                let args: PayloadArgs = decode_args(args)?;
                value(
                    lan::decode_product_response(&payload_bytes(&args.payload)?)
                        .map_err(codec_error)?,
                )
            }
            "codec.decode_lan_gcode_list" => {
                let args: PayloadArgs = decode_args(args)?;
                value(
                    lan::decode_gcode_list_response(&payload_bytes(&args.payload)?)
                        .map_err(codec_error)?,
                )
            }
            "codec.decode_lan_thumbnail" => {
                let args: PayloadArgs = decode_args(args)?;
                let thumbnail = lan::decode_thumbnail_response(&payload_bytes(&args.payload)?)
                    .map_err(codec_error)?;
                Ok(json!({"image_data_base64": thumbnail.image_data_base64(),
                    "byte_length": thumbnail.image_bytes.len()}))
            }
            "codec.decode_extended_connection_status_event" => {
                let args: PayloadArgs = decode_args(args)?;
                value(
                    telemetry::decode_extended_connection_status_event(&payload_bytes(
                        &args.payload,
                    )?)
                    .map_err(codec_error)?,
                )
            }
            "codec.decode_connection_status_event" => {
                let args: PayloadArgs = decode_args(args)?;
                value(
                    protocol::decode_connection_status_event(&payload_bytes(&args.payload)?)
                        .map_err(codec_error)?,
                )
            }
            "codec.decode_local_job_response" => {
                let args: PayloadArgs = decode_args(args)?;
                let ack = protocol::decode_local_job_response(&payload_bytes(&args.payload)?)
                    .map_err(codec_error)?;
                Ok(json!({"job_id":ack.job_id,"thumbnail_path":ack.thumbnail_path}))
            }
            "codec.decode_job_event" => {
                let args: PayloadArgs = decode_args(args)?;
                let event = protocol::decode_job_event(&payload_bytes(&args.payload)?)
                    .map_err(codec_error)?;
                Ok(
                    json!({"job_id":event.job_id,"device_id":event.device_id,"status":event.status,"percentage":event.percentage,"error_code":event.error_code}),
                )
            }
            "codec.encode_material_mappings" => {
                let args: MaterialArgs = decode_args(args)?;
                let dialect = match args.dialect {
                    MaterialDialect::Lan => protocol::MaterialMappingDialect::Lan,
                    MaterialDialect::Wan => protocol::MaterialMappingDialect::Wan,
                };
                Ok(protocol::encode_material_mappings(dialect, &args.mappings))
            }
            "codec.encode_cloud_local_file_job" => {
                let args: LocalJobArgs = decode_args(args)?;
                encoded_json(
                    protocol::encode_cloud_local_file_job(&CloudLocalFileJob {
                        device_id: args.device_id,
                        file_name: args.file_name,
                        options: args.options,
                        gcode_tool_count: args.gcode_tool_count,
                        material_mappings: args.material_mappings,
                    })
                    .map_err(codec_error)?,
                )
            }
            "codec.encode_cloud_file_job" => {
                let args: CloudJobArgs = decode_args(args)?;
                encoded_json(
                    protocol::encode_cloud_file_job(&CloudFileJob {
                        device_ids: args.device_ids,
                        bucket: args.bucket,
                        endpoint: args.endpoint,
                        file: args.file.into(),
                        thumbnail: args.thumbnail.into(),
                        union_id: args.union_id,
                        plate_number: args.plate_number,
                        options: args.options,
                        gcode_tool_count: args.gcode_tool_count,
                        material_mappings: args.material_mappings,
                    })
                    .map_err(codec_error)?,
                )
            }
            "codec.encode_connection_local_file_job" => {
                let args: commands::ConnectionLocalFileJob = decode_args(args)?;
                encoded_json(
                    commands::encode_connection_local_file_job(&args).map_err(codec_error)?,
                )
            }
            "codec.encode_connection_cloud_file_job" => {
                let args: commands::ConnectionCloudFileJob = decode_args(args)?;
                encoded_json(
                    commands::encode_connection_cloud_file_job(&args).map_err(codec_error)?,
                )
            }
            "codec.encode_connection_command" => {
                let args: commands::DeviceCommand = decode_args(args)?;
                encoded_json(commands::encode_connection_command(&args).map_err(codec_error)?)
            }
            "codec.encode_lan_control" => {
                let args: LanControlArgs = decode_args(args)?;
                encoded_json(
                    commands::encode_lan_control(
                        &args.serial_number,
                        &args.check_code,
                        &args.command,
                    )
                    .map_err(codec_error)?,
                )
            }
            "codec.encode_lan_current_job_control" => {
                let args: LanCurrentJobArgs = decode_args(args)?;
                encoded_json(
                    commands::encode_lan_current_job_control(
                        &args.serial_number,
                        &args.check_code,
                        args.action,
                    )
                    .map_err(codec_error)?,
                )
            }
            "codec.encode_lan_wan_bind_notification" => {
                let args: SerialNumberArgs = decode_args(args)?;
                encoded_json(
                    commands::encode_lan_wan_bind_notification(&args.serial_number)
                        .map_err(codec_error)?,
                )
            }
            "codec.encode_lan_print_job" => {
                let args: LanPrintArgs = decode_args(args)?;
                encoded_json(
                    commands::encode_lan_print_job(
                        &args.serial_number,
                        &args.check_code,
                        &args.job,
                    )
                    .map_err(codec_error)?,
                )
            }
            "codec.encode_lan_thumbnail_request" => {
                let args: LanThumbnailArgs = decode_args(args)?;
                encoded_json(
                    commands::encode_lan_thumbnail_request(
                        &args.serial_number,
                        &args.check_code,
                        &args.file_name,
                    )
                    .map_err(codec_error)?,
                )
            }
            "codec.encode_discovery_probe" => {
                let args: DiscoveryProbeArgs = decode_args(args)?;
                value(discovery::encode_probe(args.reply_to, args.trailing_bytes).to_vec())
            }
            "codec.discovery_probe_profile" => {
                let args: DiscoveryProfileArgs = decode_args(args)?;
                Ok(json!({
                    "probe": discovery::encode_probe_for_profile(args.reply_to, args.profile).to_vec(),
                    "trailing_bytes": args.profile.trailing_bytes(),
                    "firmware_sha256": args.profile.firmware_sha256(),
                }))
            }
            "codec.decode_discovery_response" => {
                let args: DiscoveryResponseArgs = decode_args(args)?;
                value(
                    discovery::decode_response(&args.bytes, args.sender)
                        .map_err(|error| BridgeError::new("discovery_error", error.to_string()))?,
                )
            }
            "session.start" => {
                let _: NoArgs = decode_args(args)?;
                let mut state = self.state()?;
                state.session.start().map_err(lifecycle_error)?;
                Ok(session_value(&state.session, Some(ApplyOutcome::Applied)))
            }
            "session.state" => {
                let _: NoArgs = decode_args(args)?;
                let state = self.state()?;
                Ok(session_value(&state.session, None))
            }
            "session.connected"
            | "session.request_stop"
            | "session.mark_quiescent"
            | "session.close" => {
                let args: GenerationArgs = decode_args(args)?;
                let mut state = self.state()?;
                let outcome = match operation {
                    "session.connected" => state.session.connected(args.generation),
                    "session.request_stop" => state.session.request_stop(args.generation),
                    "session.mark_quiescent" => state.session.mark_quiescent(args.generation),
                    _ => state.session.close(args.generation),
                }
                .map_err(lifecycle_error)?;
                Ok(session_value(&state.session, Some(outcome)))
            }
            "job.create" => {
                let args: JobArgs = decode_args(args)?;
                let mut state = self.state()?;
                if !state.session.accepts_operations(args.generation) {
                    return Err(BridgeError::new(
                        "session_not_active",
                        "job admission requires the active current session",
                    ));
                }
                let key = (args.generation.get(), args.job_id.clone());
                if state.jobs.contains_key(&key) {
                    return Err(BridgeError::new(
                        "job_exists",
                        "job is already tracked in this session",
                    ));
                }
                if state.jobs.len() >= MAX_TRACKED_JOBS {
                    return Err(BridgeError::new(
                        "state_capacity",
                        "remove unused job records before creating more",
                    ));
                }
                let tracker = JobTracker::new(args.generation, args.job_id);
                let output = job_value(&tracker, None)?;
                state.jobs.insert(key, tracker);
                Ok(output)
            }
            "job.apply" => {
                let event: CorrelatedJobEvent = decode_args(args)?;
                let mut state = self.state()?;
                let current = state.session.generation() == Some(event.generation);
                let tracker = state
                    .jobs
                    .get_mut(&(event.generation.get(), event.job_id.clone()))
                    .ok_or_else(job_not_found)?;
                let outcome = if current {
                    tracker.apply(event).map_err(lifecycle_error)?
                } else {
                    ApplyOutcome::IgnoredStaleSession
                };
                job_value(tracker, Some(outcome))
            }
            "job.get" => {
                let args: JobArgs = decode_args(args)?;
                let state = self.state()?;
                let tracker = state
                    .jobs
                    .get(&(args.generation.get(), args.job_id))
                    .ok_or_else(job_not_found)?;
                job_value(tracker, None)
            }
            "job.remove" => {
                let args: JobArgs = decode_args(args)?;
                let mut state = self.state()?;
                Ok(
                    json!({"removed":state.jobs.remove(&(args.generation.get(),args.job_id)).is_some()}),
                )
            }
            _ => {
                if let Some(handler) = &self.handler {
                    if let Some(result) = handler.dispatch(operation, args)? {
                        return Ok(result);
                    }
                }
                Err(BridgeError::new(
                    "unsupported_operation",
                    "operation is not supported by this build",
                ))
            }
        }
    }
}

impl Drop for Bridge {
    fn drop(&mut self) {
        let _ = catch_unwind(AssertUnwindSafe(|| self.close()));
    }
}

#[derive(Deserialize)]
#[serde(deny_unknown_fields)]
struct Request {
    api_version: u32,
    #[serde(default)]
    request_id: Option<String>,
    operation: String,
    #[serde(default = "empty_args")]
    args: Value,
}
// Used only after the ordinary size cap, under the absolute import cap. Serde
// ignores the argument tree here, without constructing a second Value tree.
#[derive(Deserialize)]
struct OperationEnvelope {
    operation: String,
}
fn empty_args() -> Value {
    json!({})
}

#[derive(Serialize)]
struct Response {
    api_version: u32,
    #[serde(skip_serializing_if = "Option::is_none")]
    request_id: Option<String>,
    ok: bool,
    #[serde(skip_serializing_if = "Option::is_none")]
    result: Option<Value>,
    #[serde(skip_serializing_if = "Option::is_none")]
    error: Option<BridgeError>,
}
fn response(request_id: Option<String>, result: Result<Value, BridgeError>) -> String {
    let mut response = match result {
        Ok(result) => Response {
            api_version: API_VERSION,
            request_id,
            ok: true,
            result: Some(result),
            error: None,
        },
        Err(error) => Response {
            api_version: API_VERSION,
            request_id,
            ok: false,
            result: None,
            error: Some(error),
        },
    };
    let encoded = serde_json::to_string(&response);
    if let Ok(encoded) = encoded {
        if encoded.len() <= MAX_RESPONSE_BYTES {
            return encoded;
        }
    }
    response.ok = false;
    response.result = None;
    response.error = Some(BridgeError::new(
        "response_too_large",
        "result cannot be represented within the bridge document limit",
    ));
    serde_json::to_string(&response).unwrap_or_else(|_| r#"{"api_version":1,"ok":false,"error":{"code":"internal_error","message":"response encoding failed"}}"#.to_owned())
}
fn decode_args<T: DeserializeOwned>(args: Value) -> Result<T, BridgeError> {
    serde_json::from_value(args).map_err(|_| {
        BridgeError::new(
            "invalid_arguments",
            "arguments do not match this operation's schema",
        )
    })
}
fn payload_bytes(payload: &Value) -> Result<Vec<u8>, BridgeError> {
    serde_json::to_vec(payload)
        .map_err(|_| BridgeError::new("invalid_arguments", "payload cannot be encoded"))
}
fn value<T: Serialize>(value: T) -> Result<Value, BridgeError> {
    serde_json::to_value(value)
        .map_err(|_| BridgeError::new("serialization_error", "SDK result cannot be encoded"))
}
fn encoded_json(bytes: Vec<u8>) -> Result<Value, BridgeError> {
    serde_json::from_slice(&bytes)
        .map_err(|_| BridgeError::new("serialization_error", "SDK returned invalid JSON"))
}
fn codec_error(error: protocol::CodecError) -> BridgeError {
    BridgeError::new("codec_error", error.to_string())
}
fn lifecycle_error(error: flashforge_sdk::lifecycle::LifecycleError) -> BridgeError {
    BridgeError::new("lifecycle_error", error.to_string())
}
fn job_not_found() -> BridgeError {
    BridgeError::new(
        "job_not_found",
        "job is not tracked in the requested session",
    )
}
fn outcome_name(outcome: ApplyOutcome) -> &'static str {
    match outcome {
        ApplyOutcome::Applied => "applied",
        ApplyOutcome::Unchanged => "unchanged",
        ApplyOutcome::IgnoredStaleSession => "ignored_stale_session",
        ApplyOutcome::IgnoredOtherJob => "ignored_other_job",
        ApplyOutcome::IgnoredOutOfOrder => "ignored_out_of_order",
    }
}
fn session_value(session: &SessionLifecycle, outcome: Option<ApplyOutcome>) -> Value {
    json!({"generation":session.generation(),"phase":session.phase(),"outcome":outcome.map(outcome_name)})
}
fn job_value(tracker: &JobTracker, outcome: Option<ApplyOutcome>) -> Result<Value, BridgeError> {
    Ok(
        json!({"snapshot":tracker.snapshot(),"remote_outcome":tracker.snapshot().remote_outcome(),"cancellation_outcome":tracker.snapshot().cancellation_outcome(),"outcome":outcome.map(outcome_name)}),
    )
}

#[derive(Deserialize)]
#[serde(deny_unknown_fields)]
struct NoArgs {}
#[derive(Deserialize)]
#[serde(deny_unknown_fields)]
struct PayloadArgs {
    payload: Value,
}
#[derive(Deserialize)]
#[serde(deny_unknown_fields)]
struct CloudDeviceListArgs {
    session: cloud::CloudSession,
    query: cloud::DeviceListQuery,
}
#[derive(Deserialize)]
#[serde(deny_unknown_fields)]
struct CloudDeviceArgs {
    session: cloud::CloudSession,
    device_id: DeviceId,
}
#[derive(Deserialize)]
#[serde(deny_unknown_fields)]
struct CloudBindArgs {
    session: cloud::CloudSession,
    request: cloud_services::BindDeviceRequest,
}
#[derive(Deserialize)]
#[serde(deny_unknown_fields)]
struct CloudRelationshipArgs {
    session: cloud::CloudSession,
    email: String,
}
#[derive(Deserialize)]
#[serde(deny_unknown_fields)]
struct CloudTimeLapseArgs {
    session: cloud::CloudSession,
    device_id: DeviceId,
    page_size: u32,
}
#[derive(Deserialize)]
#[serde(deny_unknown_fields)]
struct CloudDeleteVideosArgs {
    session: cloud::CloudSession,
    job_ids: Vec<JobId>,
}
#[derive(Deserialize)]
#[serde(deny_unknown_fields)]
struct CloudUploadPolicyArgs {
    session: cloud::CloudSession,
    request: cloud_services::UploadPolicyRequest,
}
#[derive(Deserialize)]
#[serde(deny_unknown_fields)]
struct CloudUploadPolicyResponseArgs {
    payload: Value,
    requested_keys: Vec<String>,
}
#[derive(Deserialize)]
#[serde(deny_unknown_fields)]
struct CloudObjectPlanArgs {
    policy: cloud_services::UploadPolicy,
    key: String,
}
#[derive(Deserialize)]
#[serde(deny_unknown_fields)]
struct CloudJobRequestArgs<T> {
    session: cloud::CloudSession,
    job: T,
}
#[derive(Deserialize)]
#[serde(deny_unknown_fields)]
struct CloudSliceTaskArgs {
    session: cloud::CloudSession,
    task_id: String,
}
#[derive(Deserialize)]
#[serde(deny_unknown_fields)]
struct CloudPresetPushArgs {
    session: cloud::CloudSession,
    request: presets::PresetPushRequest,
}
#[derive(Deserialize)]
#[serde(deny_unknown_fields)]
struct CloudPresetDeleteArgs {
    session: cloud::CloudSession,
    setting_id: String,
}
#[derive(Deserialize)]
#[serde(deny_unknown_fields)]
struct CloudPresetDeleteResponseArgs {
    payload: Value,
    expected_setting_id: String,
}
#[derive(Deserialize)]
#[serde(deny_unknown_fields)]
struct SerialNumberArgs {
    serial_number: String,
}
#[derive(Deserialize)]
#[serde(deny_unknown_fields)]
struct SyncLoginArgs {
    client_id: String,
}
#[derive(Deserialize)]
#[serde(deny_unknown_fields)]
struct SyncLoginPublicationArgs {
    client_id: String,
    user_topic: String,
}
#[derive(Deserialize)]
#[serde(deny_unknown_fields)]
struct SubscriptionTopicsArgs {
    config: cloud::MqttConfig,
    selected_devices: Vec<cloud::CloudDevice>,
}
#[derive(Deserialize)]
#[serde(deny_unknown_fields)]
struct MqttTopicFilterArgs {
    topic: String,
    filter: String,
}
#[derive(Deserialize)]
#[serde(deny_unknown_fields)]
struct SavedDeviceImportArgs {
    payload: Value,
    existing: Vec<saved_devices::SavedDeviceMetadata>,
}
#[derive(Deserialize)]
#[serde(rename_all = "snake_case")]
enum DetailDialect {
    LanHttp,
    CloudHttp,
    Connection,
}
#[derive(Deserialize)]
#[serde(deny_unknown_fields)]
struct DetailArgs {
    dialect: DetailDialect,
    payload: Value,
}
#[derive(Deserialize)]
#[serde(rename_all = "snake_case")]
enum MaterialDialect {
    Lan,
    Wan,
}
#[derive(Deserialize)]
#[serde(deny_unknown_fields)]
struct MaterialArgs {
    dialect: MaterialDialect,
    mappings: Vec<MaterialMapping>,
}
#[derive(Deserialize)]
#[serde(deny_unknown_fields)]
struct GenerationArgs {
    generation: SessionGeneration,
}
#[derive(Deserialize)]
#[serde(deny_unknown_fields)]
struct JobArgs {
    generation: SessionGeneration,
    job_id: JobId,
}
#[derive(Deserialize)]
#[serde(deny_unknown_fields)]
struct LanControlArgs {
    serial_number: String,
    check_code: String,
    command: commands::DeviceCommand,
}
#[derive(Deserialize)]
#[serde(deny_unknown_fields)]
struct LanCurrentJobArgs {
    serial_number: String,
    check_code: String,
    action: commands::JobAction,
}
#[derive(Deserialize)]
#[serde(deny_unknown_fields)]
struct LanPrintArgs {
    serial_number: String,
    check_code: String,
    job: commands::LanPrintJob,
}
#[derive(Deserialize)]
#[serde(deny_unknown_fields)]
struct LanThumbnailArgs {
    serial_number: String,
    check_code: String,
    file_name: String,
}
#[derive(Deserialize)]
#[serde(deny_unknown_fields)]
struct DiscoveryProbeArgs {
    reply_to: SocketAddrV4,
    trailing_bytes: [u8; 2],
}
#[derive(Deserialize)]
#[serde(deny_unknown_fields)]
struct DiscoveryProfileArgs {
    reply_to: SocketAddrV4,
    profile: discovery::ProbeProfile,
}
#[derive(Deserialize)]
#[serde(deny_unknown_fields)]
struct DiscoveryResponseArgs {
    bytes: Vec<u8>,
    sender: Ipv4Addr,
}
#[derive(Deserialize)]
#[serde(deny_unknown_fields)]
struct LocalJobArgs {
    device_id: DeviceId,
    file_name: String,
    #[serde(default)]
    options: PrintOptions,
    gcode_tool_count: u32,
    #[serde(default)]
    material_mappings: Vec<MaterialMapping>,
}
impl From<LocalJobArgs> for CloudLocalFileJob {
    fn from(v: LocalJobArgs) -> Self {
        Self {
            device_id: v.device_id,
            file_name: v.file_name,
            options: v.options,
            gcode_tool_count: v.gcode_tool_count,
            material_mappings: v.material_mappings,
        }
    }
}
#[derive(Deserialize)]
#[serde(deny_unknown_fields)]
struct FileArgs {
    name: String,
    content_type: String,
    md5: String,
    size_bytes: u64,
    storage_url: String,
    storage_key: String,
}
impl From<FileArgs> for CloudFileMetadata {
    fn from(v: FileArgs) -> Self {
        Self {
            name: v.name,
            content_type: v.content_type,
            md5: v.md5,
            size_bytes: v.size_bytes,
            storage_url: v.storage_url,
            storage_key: v.storage_key,
        }
    }
}
#[derive(Deserialize)]
#[serde(deny_unknown_fields)]
struct CloudJobArgs {
    device_ids: Vec<DeviceId>,
    bucket: String,
    endpoint: String,
    file: FileArgs,
    thumbnail: FileArgs,
    union_id: String,
    plate_number: i32,
    #[serde(default)]
    options: PrintOptions,
    gcode_tool_count: u32,
    #[serde(default)]
    material_mappings: Vec<MaterialMapping>,
}
impl From<CloudJobArgs> for CloudFileJob {
    fn from(v: CloudJobArgs) -> Self {
        Self {
            device_ids: v.device_ids,
            bucket: v.bucket,
            endpoint: v.endpoint,
            file: v.file.into(),
            thumbnail: v.thumbnail.into(),
            union_id: v.union_id,
            plate_number: v.plate_number,
            options: v.options,
            gcode_tool_count: v.gcode_tool_count,
            material_mappings: v.material_mappings,
        }
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    fn call(bridge: &Bridge, operation: &str, args: Value) -> Value {
        serde_json::from_str(
            &bridge.dispatch(
                &json!({"api_version":1,"request_id":"test","operation":operation,"args":args})
                    .to_string(),
            ),
        )
        .unwrap()
    }
    #[test]
    fn version_and_errors_are_structured_and_bounded() {
        let b = Bridge::offline();
        assert_eq!(call(&b, "sdk.info", json!({}))["result"]["api_version"], 1);
        let unsupported: Value = serde_json::from_str(
            &b.dispatch(r#"{"api_version":2,"operation":"sdk.info","args":{}}"#),
        )
        .unwrap();
        assert_eq!(unsupported["error"]["code"], "unsupported_api_version");
        assert_eq!(
            call(&b, "missing", json!({}))["error"]["code"],
            "unsupported_operation"
        );
        let bad: Value = serde_json::from_str(&b.dispatch("bad JSON")).unwrap();
        assert_eq!(bad["error"]["code"], "invalid_request");
        let oversized: Value =
            serde_json::from_str(&b.dispatch(&"x".repeat(MAX_REQUEST_BYTES + 1))).unwrap();
        assert_eq!(oversized["error"]["code"], "request_too_large");
        assert_eq!(
            call(&b, "session.connected", json!({"generation":0}))["error"]["code"],
            "invalid_arguments"
        );
    }
    #[test]
    fn codecs_run_real_sdk_paths_without_implicit_execution() {
        let b = Bridge::offline();
        let r = call(
            &b,
            "codec.decode_device_detail",
            json!({"dialect":"lan_http","payload":{"printProgress":0.5,"printDuration":0}}),
        );
        assert_eq!(r["result"]["print_progress"], 0.5);
        assert_eq!(r["result"]["print_duration"], 0.0);
        assert!(r["result"]["reported_cumulative_print_seconds"].is_null());
        let r = call(
            &b,
            "codec.encode_cloud_local_file_job",
            json!({"device_id":"device","file_name":"part.gcode","gcode_tool_count":0}),
        );
        assert_eq!(r["result"]["deviceID"], "device");
        assert_eq!(r["result"]["printNow"], false);
    }
    #[test]
    fn mqtt_filter_scope_is_native_validated_and_advertised() {
        let b = Bridge::offline();
        let info = call(&b, "sdk.info", json!({}));
        assert!(
            info["result"]["operations"]
                .as_array()
                .unwrap()
                .contains(&json!("codec.mqtt_topic_matches_filter"))
        );
        for (topic, filter, expected) in [
            ("device/A/status", "device/+/status", true),
            ("device/B/status", "device/A/#", false),
            ("$SYS/state", "$SYS/#", true),
            ("$SYS/state", "#", false),
            ("打印机/状态", "打印机/+", true),
        ] {
            let result = call(
                &b,
                "codec.mqtt_topic_matches_filter",
                json!({
                    "topic": topic, "filter": filter,
                }),
            );
            assert_eq!(result["ok"], true, "{result}");
            assert_eq!(result["result"]["matches"], expected, "{result}");
        }
        for arguments in [
            json!({"topic": "device/A", "filter": "device/#/invalid"}),
            json!({"topic": "device/+", "filter": "device/+"}),
            json!({"topic": "device/A", "filter": "device/+", "extra": true}),
        ] {
            let result = call(&b, "codec.mqtt_topic_matches_filter", arguments);
            assert_eq!(result["ok"], false, "{result}");
            assert!(result.get("result").is_none());
        }
    }
    #[test]
    fn saved_device_import_is_explicit_idempotent_and_credential_free() {
        let b = Bridge::offline();
        let payload = json!({"local_machines":[{"dev_id":"fixture-id","dev_name":"Printer",
            "dev_placement":"Workshop","dev_pid":"123","access_code":"discarded-pairing"}],
            "user_token":"discarded-token"});
        let result = call(
            &b,
            "codec.plan_saved_device_import",
            json!({
                "payload": payload.to_string(), "existing": [],
            }),
        );
        assert_eq!(result["ok"], true, "{result}");
        assert_eq!(result["result"]["added"], 1);
        assert_eq!(result["result"]["devices"][0]["product_id"], 123);
        assert!(!result.to_string().contains("discarded"));
        let replay = call(
            &b,
            "codec.plan_saved_device_import",
            json!({
                "payload": payload, "existing": result["result"]["devices"],
            }),
        );
        assert_eq!(replay["ok"], true, "{replay}");
        assert_eq!(replay["result"]["added"], 0);
        assert_eq!(replay["result"]["unchanged"], 1);
        let info = call(&b, "sdk.info", json!({}));
        assert!(
            info["result"]["operations"]
                .as_array()
                .unwrap()
                .contains(&json!("codec.plan_saved_device_import"))
        );
    }
    #[test]
    fn escaped_import_reserves_envelope_space_without_raising_other_operation_limits() {
        let b = Bridge::offline();
        let mut payload = json!({"local_machines":[], "unused":""}).to_string();
        // JSON source contains two bytes per escaped backslash; embedding that
        // valid source as a bridge string expands those bytes a second time.
        let padding = "\\\\".repeat((protocol::MAX_DOCUMENT_BYTES - payload.len()) / 2);
        payload = json!({"local_machines":[], "unused":""})
            .to_string()
            .replacen("\"unused\":\"\"", &format!("\"unused\":\"{padding}\""), 1);
        while payload.len() < protocol::MAX_DOCUMENT_BYTES {
            payload.push(' ');
        }
        assert_eq!(payload.len(), protocol::MAX_DOCUMENT_BYTES);
        let existing: Vec<_> = (0..256)
            .map(|i| {
                json!({
                    "device_id": format!("device-{i}"), "name": "\\".repeat(1024),
                    "placement": "\\".repeat(1024), "product_id": null,
                })
            })
            .collect();
        let mut request = json!({"api_version":1, "operation":"codec.plan_saved_device_import",
            "args":{"payload":payload, "existing":existing}});
        let encoded = request.to_string();
        assert!(encoded.len() > MAX_REQUEST_BYTES);
        assert!(encoded.len() <= MAX_IMPORT_REQUEST_BYTES);
        let result: Value = serde_json::from_str(&b.dispatch(&encoded)).unwrap();
        assert_eq!(result["ok"], true, "{result}");
        assert_eq!(result["result"]["devices"].as_array().unwrap().len(), 256);
        request["operation"] = json!("sdk.info");
        let other: Value = serde_json::from_str(&b.dispatch(&request.to_string())).unwrap();
        assert_eq!(other["error"]["code"], "request_too_large");
        let oversized: Value =
            serde_json::from_str(&b.dispatch(&" ".repeat(MAX_IMPORT_REQUEST_BYTES + 1))).unwrap();
        assert_eq!(oversized["error"]["code"], "request_too_large");
    }
    #[test]
    fn cloud_plans_and_preset_results_keep_native_argument_contracts() {
        let b = Bridge::offline();
        let session = json!({"client_id":"fixture-client","access_token":"fixture-token","user_agent":"SDK fixture"});
        let plans = [
            (
                "codec.build_cloud_preset_query_request",
                session.clone(),
                "get",
                "/api/v3/model/preset-setting/user-preset/query",
            ),
            (
                "codec.build_cloud_preset_delete_request",
                json!({"session":session,"setting_id":"fixture-id"}),
                "post",
                "/api/v3/model/preset-setting/user-preset/delete",
            ),
            (
                "codec.build_cloud_cancel_slice_task_request",
                json!({"session":session,"task_id":"a+b"}),
                "get",
                "/api/v3/model/orca_job/cancel?sliceTaskId=a%2Bb",
            ),
            (
                "codec.build_cloud_retry_slice_task_request",
                json!({"session":session,"task_id":"a+b"}),
                "post",
                "/api/v3/model/orca_job/retry?taskId=a%2Bb",
            ),
            (
                "codec.build_cloud_local_file_job_request",
                json!({"session":session,"job":{"device_id":"fixture-device","file_name":"part.gcode","gcode_tool_count":0}}),
                "post",
                "/api/v2/external/truck/device/localJob",
            ),
        ];
        let info = call(&b, "sdk.info", json!({}));
        for (operation, arguments, method, route) in plans {
            assert!(
                info["result"]["operations"]
                    .as_array()
                    .unwrap()
                    .contains(&json!(operation))
            );
            let result = call(&b, operation, arguments);
            assert_eq!(result["ok"], true, "{result}");
            assert_eq!(result["result"]["method"], method);
            assert_eq!(result["result"]["relative_path"], route);
            assert_eq!(result["result"]["headers"]["token"], "fixture-token");
        }
        let absent = call(
            &b,
            "codec.decode_cloud_preset_delete_response",
            json!({"payload":{"code":120003},"expected_setting_id":"fixture-id"}),
        );
        assert_eq!(
            absent["result"],
            json!({"outcome":"already_absent","setting_id":"fixture-id"})
        );
        let wrong = call(
            &b,
            "codec.decode_cloud_preset_delete_response",
            json!({"payload":{"code":0,"data":{"settingId":"wrong-id"}},"expected_setting_id":"fixture-id"}),
        );
        assert_eq!(wrong["error"]["code"], "codec_error");
        let notification = call(
            &b,
            "codec.encode_lan_wan_bind_notification",
            json!({"serial_number":"fixture-serial"}),
        );
        assert_eq!(
            notification["result"],
            json!({"serialNumber":"fixture-serial"})
        );
    }
    #[test]
    fn state_isolated_and_transfer_is_not_execution() {
        let a = Bridge::offline();
        let b = Bridge::offline();
        assert_eq!(
            call(&a, "session.start", json!({}))["result"]["generation"],
            1
        );
        assert_eq!(
            call(&b, "session.state", json!({}))["result"]["phase"],
            "closed"
        );
        call(&a, "session.connected", json!({"generation":1}));
        assert_eq!(
            call(&a, "job.create", json!({"generation":1,"job_id":"job"}))["ok"],
            true
        );
        let r = call(
            &a,
            "job.apply",
            json!({"generation":1,"job_id":"job","observation":{"kind":"transfer_completed","data":{"transferred_bytes":123}}}),
        );
        assert_eq!(r["result"]["snapshot"]["transfer_completed"], true);
        assert_eq!(r["result"]["snapshot"]["execution"], "unknown");
        assert_eq!(r["result"]["remote_outcome"], "unknown");
        assert_eq!(
            call(&a, "job.create", json!({"generation":1,"job_id":"job"}))["error"]["code"],
            "job_exists"
        );
    }
    #[test]
    fn cancellation_unknown_and_old_sessions_are_preserved() {
        let b = Bridge::offline();
        call(&b, "session.start", json!({}));
        call(&b, "session.connected", json!({"generation":1}));
        call(&b, "job.create", json!({"generation":1,"job_id":"job"}));
        let event = json!({"generation":1,"job_id":"job","observation":{"kind":"local_cancellation_confirmed"}});
        assert_eq!(
            call(&b, "job.apply", event.clone())["result"]["cancellation_outcome"],
            "local_stopped_remote_unknown"
        );
        for op in [
            "session.request_stop",
            "session.mark_quiescent",
            "session.close",
        ] {
            call(&b, op, json!({"generation":1}));
        }
        call(&b, "session.start", json!({}));
        assert_eq!(
            call(&b, "job.apply", event)["result"]["outcome"],
            "ignored_stale_session"
        );
        b.close().unwrap();
        b.close().unwrap();
        assert_eq!(
            call(&b, "sdk.info", json!({}))["error"]["code"],
            "client_closed"
        );
    }
    #[test]
    fn connection_commands_and_extended_telemetry_use_shared_codecs() {
        let b = Bridge::offline();
        let command = commands::ConnectionLocalFileJob {
            job_id: JobId::new("job").unwrap(),
            thumbnail_path: "preview.png".into(),
            file_name: "part.gcode".into(),
            options: PrintOptions::default(),
            gcode_tool_count: 0,
            material_mappings: vec![],
        };
        let r = call(
            &b,
            "codec.encode_connection_local_file_job",
            serde_json::to_value(command).unwrap(),
        );
        assert_eq!(r["result"]["cmd"], "newLocalJob_cmd");
        assert_eq!(r["result"]["args"]["printNow"], false);
        let r = call(
            &b,
            "codec.decode_extended_device_detail",
            json!({"dialect":"lan_http","payload":{"nozzleCnt":2,"nozzleTemps":[195,196],"camera":2}}),
        );
        assert_eq!(r["result"]["nozzles"]["declared_count"], 2);
        assert_eq!(
            r["result"]["nozzles"]["temperatures"],
            json!([195.0, 196.0])
        );
        assert_eq!(r["result"]["capabilities"]["camera"], 2);
    }
    #[test]
    fn control_and_discovery_codecs_preserve_explicit_contracts() {
        let b = Bridge::offline();
        let command = call(
            &b,
            "codec.encode_connection_command",
            json!({"kind":"home"}),
        );
        assert_eq!(command["result"]["cmd"], "homingCtrl_cmd");
        let probe = call(
            &b,
            "codec.encode_discovery_probe",
            json!({"reply_to":"127.0.0.1:12345","trailing_bytes":[0,0]}),
        );
        assert_eq!(probe["result"], json!([127, 0, 0, 1, 48, 57, 0, 0]));
        assert_eq!(
            call(
                &b,
                "codec.encode_discovery_probe",
                json!({"reply_to":"127.0.0.1:12345"})
            )["error"]["code"],
            "invalid_arguments"
        );
        let rejected = call(
            &b,
            "codec.encode_lan_control",
            json!({"serial_number":"fixture","check_code":"fixture","command":{"kind":"update_detail"}}),
        );
        assert_eq!(rejected["error"]["code"], "codec_error");
    }
    #[test]
    fn typed_lan_and_profile_codecs_preserve_unavailable_metadata() {
        let b = Bridge::offline();
        let files = call(
            &b,
            "codec.decode_lan_gcode_list",
            json!({
                "payload": {"code":0, "gcodeList":["fixture.gcode"]}
            }),
        );
        assert_eq!(files["ok"], true);
        assert_eq!(files["result"]["format"], "legacy");
        assert!(files["result"]["files"][0]["printing_time"].is_null());
        let thumbnail = call(
            &b,
            "codec.decode_lan_thumbnail",
            json!({
                "payload":{"code":0,"imageData":"AAH/"}
            }),
        );
        assert_eq!(
            thumbnail["result"],
            json!({"image_data_base64":"AAH/","byte_length":3})
        );
        let probe = call(
            &b,
            "codec.discovery_probe_profile",
            json!({
                "reply_to":"127.0.0.1:12345","profile":"creator5_pro_firmware_43fd21"
            }),
        );
        assert_eq!(
            probe["result"]["probe"],
            json!([127, 0, 0, 1, 48, 57, 0, 0])
        );
        assert_eq!(
            probe["result"]["firmware_sha256"].as_str().unwrap().len(),
            64
        );
        let current = call(
            &b,
            "codec.encode_lan_current_job_control",
            json!({
                "serial_number":"fixture","check_code":"synthetic","action":"pause"
            }),
        );
        assert_eq!(current["ok"], true);
        assert_eq!(current["result"]["payload"]["args"]["jobID"], "");
        assert_eq!(current["result"]["payload"]["args"]["action"], "pause");
    }
    struct Echo;
    impl OperationHandler for Echo {
        fn operations(&self) -> Vec<&'static str> {
            vec!["test.echo"]
        }
        fn dispatch(&self, op: &str, args: Value) -> Result<Option<Value>, BridgeError> {
            Ok((op == "test.echo").then_some(args))
        }
    }
    #[test]
    fn extension_contract_is_shared_without_native_adapter_logic() {
        let b = Bridge::with_handler(Arc::new(Echo));
        assert_eq!(
            call(&b, "test.echo", json!({"value":"厂牌"}))["result"]["value"],
            "厂牌"
        );
        assert_eq!(
            call(&b, "sdk.info", json!({}))["result"]["network_enabled"],
            true
        );
    }

    #[test]
    fn concurrent_close_waits_and_retains_the_first_failure() {
        use std::sync::{atomic::AtomicUsize, mpsc};
        use std::time::Duration;
        struct BlockingClose {
            calls: AtomicUsize,
            started: mpsc::SyncSender<()>,
            release: Mutex<mpsc::Receiver<()>>,
        }
        impl OperationHandler for BlockingClose {
            fn operations(&self) -> Vec<&'static str> {
                vec![]
            }
            fn dispatch(&self, _: &str, _: Value) -> Result<Option<Value>, BridgeError> {
                Ok(None)
            }
            fn close(&self) -> Result<(), BridgeError> {
                self.calls.fetch_add(1, Ordering::Relaxed);
                self.started.send(()).unwrap();
                self.release
                    .lock()
                    .unwrap()
                    .recv_timeout(Duration::from_secs(5))
                    .unwrap();
                Err(BridgeError::new("test_shutdown", "fixture shutdown failed"))
            }
        }
        let (started_tx, started_rx) = mpsc::sync_channel(1);
        let (release_tx, release_rx) = mpsc::channel();
        let handler = Arc::new(BlockingClose {
            calls: AtomicUsize::new(0),
            started: started_tx,
            release: Mutex::new(release_rx),
        });
        let bridge = Arc::new(Bridge::with_handler(handler.clone()));
        let first = {
            let bridge = bridge.clone();
            std::thread::spawn(move || bridge.close())
        };
        started_rx.recv_timeout(Duration::from_secs(5)).unwrap();
        assert!(bridge.is_closed());
        assert_eq!(
            call(&bridge, "sdk.info", json!({}))["error"]["code"],
            "client_closed"
        );
        let (returned_tx, returned_rx) = mpsc::channel();
        let second = {
            let bridge = bridge.clone();
            std::thread::spawn(move || returned_tx.send(bridge.close()).unwrap())
        };
        assert!(returned_rx.recv_timeout(Duration::from_millis(50)).is_err());
        release_tx.send(()).unwrap();
        assert_eq!(first.join().unwrap().unwrap_err().code, "test_shutdown");
        assert_eq!(
            returned_rx
                .recv_timeout(Duration::from_secs(5))
                .unwrap()
                .unwrap_err()
                .code,
            "test_shutdown"
        );
        second.join().unwrap();
        assert_eq!(bridge.close().unwrap_err().code, "test_shutdown");
        assert_eq!(handler.calls.load(Ordering::Relaxed), 1);
    }

    #[test]
    fn shutdown_panic_becomes_a_retained_error() {
        struct PanickingClose;
        impl OperationHandler for PanickingClose {
            fn operations(&self) -> Vec<&'static str> {
                vec![]
            }
            fn dispatch(&self, _: &str, _: Value) -> Result<Option<Value>, BridgeError> {
                Ok(None)
            }
            fn close(&self) -> Result<(), BridgeError> {
                panic!("fixture shutdown panic")
            }
        }
        let bridge = Bridge::with_handler(Arc::new(PanickingClose));
        assert_eq!(bridge.close().unwrap_err().code, "shutdown_failed");
        assert_eq!(bridge.close().unwrap_err().code, "shutdown_failed");
    }
}
