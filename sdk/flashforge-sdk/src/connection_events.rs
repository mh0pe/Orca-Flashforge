//! Application messages carried by the connection transport. Decoding observes
//! events only; it never authenticates a session, changes lifecycle state, or
//! executes an incoming command. Unknown event documents remain available.

use serde::{Deserialize, Serialize};
use serde_json::{Map, Value, json};

use crate::cloud::{CloudDevice, MqttConfig};
use crate::models::{DeviceId, Fraction};
use crate::protocol::{CodecError, JobEvent, MAX_DOCUMENT_BYTES, decode_job_event};
use crate::telemetry::{DeviceTelemetry, decode_extended_connection_status_event};

#[derive(Debug, Clone, PartialEq, Eq, Serialize, Deserialize)]
pub struct PublicationPlan {
    pub topic: String,
    /// The recovered desktop producer uses QoS 1. A broker acknowledgement is
    /// not proof that an account was authenticated or a printer acted.
    pub qos: u8,
    pub payload: Vec<u8>,
}

#[derive(Debug, Clone, PartialEq, Eq, Serialize, Deserialize)]
pub struct DeviceTopic {
    pub device_id: DeviceId,
    pub topic: String,
}

#[derive(Debug, Clone, PartialEq, Eq, Serialize, Deserialize)]
pub struct SubscriptionTopics {
    pub user_topic: String,
    /// Only the devices explicitly selected by the caller are included.
    pub device_topics: Vec<DeviceTopic>,
    pub common_topics: Option<Vec<String>>,
}

impl SubscriptionTopics {
    pub fn from_config(
        config: &MqttConfig,
        selected_devices: &[CloudDevice],
    ) -> Result<Self, CodecError> {
        validate_topic(&config.user_topic, false, "user_topic")?;
        if let Some(common) = &config.common_topics {
            for topic in common {
                validate_topic(topic, false, "common_topics")?;
            }
        }
        let device_topics = selected_devices
            .iter()
            .map(|device| {
                validate_topic(&device.device_topic, true, "device_topic")?;
                Ok(DeviceTopic {
                    device_id: device.device_id.clone(),
                    topic: device.device_topic.clone(),
                })
            })
            .collect::<Result<Vec<_>, CodecError>>()?;
        Ok(Self {
            user_topic: config.user_topic.clone(),
            device_topics,
            common_topics: config.common_topics.clone(),
        })
    }
}

/// Match a concrete topic name against an MQTT 3.1.1 subscription filter.
///
/// This is a local scope check, not evidence of a broker subscription or a
/// permission grant. It preserves case, empty levels and UTF-8 exactly. A
/// leading wildcard does not match topics beginning with `$`, while an
/// explicit filter such as `$SYS/#` can match them. See OASIS MQTT 3.1.1,
/// sections 4.7.1 through 4.7.3.
pub fn topic_matches_filter(topic: &str, filter: &str) -> Result<bool, CodecError> {
    validate_topic(topic, true, "topic")?;
    validate_topic(filter, false, "filter")?;
    if topic.starts_with('$') && (filter.starts_with('+') || filter.starts_with('#')) {
        return Ok(false);
    }

    let mut topic_levels = topic.split('/');
    for filter_level in filter.split('/') {
        if filter_level == "#" {
            return Ok(true);
        }
        let Some(topic_level) = topic_levels.next() else {
            return Ok(false);
        };
        if filter_level != "+" && filter_level != topic_level {
            return Ok(false);
        }
    }
    Ok(topic_levels.next().is_none())
}

#[derive(Debug, Clone, PartialEq, Eq, Serialize, Deserialize)]
pub struct SessionSync {
    pub client_type: String,
    pub client_id: String,
}

#[derive(Debug, Clone, PartialEq, Eq, Serialize, Deserialize)]
pub struct BindingSync {
    pub from_client_id: String,
    pub device_id: DeviceId,
}

#[derive(Debug, Clone, PartialEq, Eq, Serialize, Deserialize)]
pub struct OnlineSync {
    pub user_id: String,
    pub device_id: DeviceId,
}

#[derive(Debug, Clone, PartialEq, Serialize, Deserialize)]
pub struct SliceState {
    pub slice_task_id: String,
    pub device_id: DeviceId,
    pub status: String,
    pub waiting_count: Option<u32>,
    pub progress: Option<Fraction>,
    /// Raw reported integer. The retained parser does not establish an epoch
    /// or unit, so the SDK does not turn it into a wall-clock time.
    pub reported_timestamp: i64,
    pub file_name: Option<String>,
    pub thumbnail_path: Option<String>,
    pub model_weight: Option<f64>,
}

#[derive(Debug, Clone, PartialEq, Serialize, Deserialize)]
#[serde(tag = "kind", content = "data", rename_all = "snake_case")]
pub enum ConnectionEvent {
    SystemNotice(Value),
    SoftwareUpdateNotice(Value),
    UserProfileSync,
    UserUnregisterSync,
    /// `kickoff` carries session synchronization data. It is not login success.
    SessionSync(SessionSync),
    DeviceBound(BindingSync),
    DeviceUnbound(BindingSync),
    DeviceOnline(OnlineSync),
    DeviceOffline(OnlineSync),
    DeviceDetail(Box<DeviceTelemetry>),
    DeviceKeepAlive(DeviceId),
    SliceState(SliceState),
    JobDownload(JobEvent),
    JobUnzip(JobEvent),
    Unknown {
        event_type: Option<String>,
        command: Option<String>,
        document: Value,
    },
}

pub fn encode_sync_login(client_id: &str) -> Result<Vec<u8>, CodecError> {
    if client_id.is_empty() {
        return Err(CodecError::InvalidRequest {
            field: "client_id",
            reason: "must not be empty",
        });
    }
    let bytes = serde_json::to_vec(&json!({
        "eventType":"kickoff", "payload":{"clientType":"pc", "clientId":client_id},
    }))?;
    check_document_size(bytes.len())?;
    Ok(bytes)
}

pub fn build_sync_login_publication(
    client_id: &str,
    user_topic: &str,
) -> Result<PublicationPlan, CodecError> {
    validate_topic(user_topic, true, "user_topic")?;
    Ok(PublicationPlan {
        topic: user_topic.into(),
        qos: 1,
        payload: encode_sync_login(client_id)?,
    })
}

pub fn decode_connection_event(input: &[u8]) -> Result<ConnectionEvent, CodecError> {
    check_document_size(input.len())?;
    let document: Value = serde_json::from_slice(input)?;
    let root = object(&document, "$")?;
    // A present eventType has precedence over cmd, including invalid values.
    let Some(event_type) = root.get("eventType") else {
        let command = string(root, "cmd", "$")?;
        return Ok(ConnectionEvent::Unknown {
            event_type: None,
            command: Some(command),
            document,
        });
    };
    let event_type = event_type
        .as_str()
        .ok_or_else(|| invalid("$.eventType", "a string"))?;
    let payload = || -> Result<&Map<String, Value>, CodecError> {
        object(required(root, "payload", "$")?, "$.payload")
    };
    match event_type {
        "system_notice_message" => Ok(ConnectionEvent::SystemNotice(
            required(root, "payload", "$")?.clone(),
        )),
        "private_software_update_message" => Ok(ConnectionEvent::SoftwareUpdateNotice(
            required(root, "payload", "$")?.clone(),
        )),
        "app_slicer_sync" => match string(payload()?, "action", "$.payload")?.as_str() {
            "updateUserProfile" => Ok(ConnectionEvent::UserProfileSync),
            "userUnregister_cmd" => Ok(ConnectionEvent::UserUnregisterSync),
            _ => unknown(document),
        },
        "kickoff" => Ok(ConnectionEvent::SessionSync(SessionSync {
            client_type: string(payload()?, "clientType", "$.payload")?,
            client_id: string(payload()?, "clientId", "$.payload")?,
        })),
        "bind_device_sync" | "unbind_device_sync" => {
            let data = BindingSync {
                from_client_id: string(payload()?, "from", "$.payload")?,
                device_id: device_id(payload()?, "deviceID", "$.payload")?,
            };
            Ok(if event_type == "bind_device_sync" {
                ConnectionEvent::DeviceBound(data)
            } else {
                ConnectionEvent::DeviceUnbound(data)
            })
        }
        "online_message" | "offline_message" => {
            let data = OnlineSync {
                user_id: string(payload()?, "uid", "$.payload")?,
                device_id: device_id(payload()?, "deviceID", "$.payload")?,
            };
            Ok(if event_type == "online_message" {
                ConnectionEvent::DeviceOnline(data)
            } else {
                ConnectionEvent::DeviceOffline(data)
            })
        }
        "device_action" => {
            if string(payload()?, "action_type", "$.payload")? == "device_status" {
                Ok(ConnectionEvent::DeviceDetail(Box::new(
                    decode_extended_connection_status_event(input)?,
                )))
            } else {
                unknown(document)
            }
        }
        "device_keep_alive" => Ok(ConnectionEvent::DeviceKeepAlive(device_id(
            root, "deviceID", "$",
        )?)),
        "slice_status_update" => Ok(ConnectionEvent::SliceState(slice_state(payload()?)?)),
        "job_download" => Ok(ConnectionEvent::JobDownload(decode_job_event(input)?)),
        "job_unzip" => Ok(ConnectionEvent::JobUnzip(decode_job_event(input)?)),
        _ => unknown(document),
    }
}

fn unknown(document: Value) -> Result<ConnectionEvent, CodecError> {
    let root = object(&document, "$")?;
    Ok(ConnectionEvent::Unknown {
        event_type: root
            .get("eventType")
            .and_then(Value::as_str)
            .map(str::to_owned),
        command: root.get("cmd").and_then(Value::as_str).map(str::to_owned),
        document,
    })
}

fn slice_state(payload: &Map<String, Value>) -> Result<SliceState, CodecError> {
    let queue = optional_object(payload, "queueInfo", "$.payload")?;
    let slicing = optional_object(payload, "sliceProgress", "$.payload")?;
    let file = optional_object(payload, "fileMeta", "$.payload")?;
    let waiting_count = queue
        .map(|queue| {
            optional(queue, "waitingCount")
                .map(|value| {
                    value
                        .as_i64()
                        .filter(|number| (0..=i32::MAX as i64).contains(number))
                        .map(|number| number as u32)
                        .ok_or_else(|| {
                            invalid(
                                "$.payload.queueInfo.waitingCount",
                                "a nonnegative signed 32-bit count",
                            )
                        })
                })
                .transpose()
        })
        .transpose()?
        .flatten();
    let progress = slicing
        .map(|slicing| {
            optional(slicing, "percentage")
                .map(|value| {
                    let percent = value
                        .as_i64()
                        .filter(|number| (0..=100).contains(number))
                        .ok_or_else(|| {
                            invalid(
                                "$.payload.sliceProgress.percentage",
                                "an integer percentage in [0,100]",
                            )
                        })?;
                    Fraction::from_percent(percent as f64).map_err(|source| {
                        CodecError::Validation {
                            field: "$.payload.sliceProgress.percentage".into(),
                            source,
                        }
                    })
                })
                .transpose()
        })
        .transpose()?
        .flatten();
    let model_weight = file
        .map(|file| {
            optional(file, "modelWeight")
                .map(|value| {
                    value
                        .as_f64()
                        .filter(|number| number.is_finite() && *number >= 0.0)
                        .ok_or_else(|| {
                            invalid(
                                "$.payload.fileMeta.modelWeight",
                                "a finite nonnegative number",
                            )
                        })
                })
                .transpose()
        })
        .transpose()?
        .flatten();
    let id = string(payload, "sliceTaskId", "$.payload")?;
    if id.is_empty() {
        return Err(invalid("$.payload.sliceTaskId", "a nonempty string"));
    }
    Ok(SliceState {
        slice_task_id: id,
        device_id: device_id(payload, "deviceId", "$.payload")?,
        status: string(payload, "status", "$.payload")?,
        waiting_count,
        progress,
        reported_timestamp: required(payload, "timestamp", "$.payload")?
            .as_i64()
            .ok_or_else(|| invalid("$.payload.timestamp", "an integer"))?,
        file_name: file
            .map(|file| optional_string(file, "fileName", "$.payload.fileMeta"))
            .transpose()?
            .flatten(),
        thumbnail_path: file
            .map(|file| optional_string(file, "thumbnailPath", "$.payload.fileMeta"))
            .transpose()?
            .flatten(),
        model_weight,
    })
}

fn validate_topic(topic: &str, publication: bool, field: &'static str) -> Result<(), CodecError> {
    let invalid_topic = || CodecError::InvalidRequest {
        field,
        reason: "must be a valid nonempty bounded MQTT topic or filter",
    };
    if topic.is_empty() || topic.len() > 65535 || topic.contains('\0') {
        return Err(invalid_topic());
    }
    if publication {
        if topic.contains('+') || topic.contains('#') {
            return Err(invalid_topic());
        }
    } else {
        let mut levels = topic.split('/').peekable();
        while let Some(level) = levels.next() {
            if level.contains('#') && (level != "#" || levels.peek().is_some()) {
                return Err(invalid_topic());
            }
            if level.contains('+') && level != "+" {
                return Err(invalid_topic());
            }
        }
    }
    Ok(())
}

fn check_document_size(actual: usize) -> Result<(), CodecError> {
    if actual > MAX_DOCUMENT_BYTES {
        return Err(CodecError::DocumentTooLarge {
            actual,
            limit: MAX_DOCUMENT_BYTES,
        });
    }
    Ok(())
}
fn required<'a>(
    data: &'a Map<String, Value>,
    key: &str,
    parent: &str,
) -> Result<&'a Value, CodecError> {
    data.get(key).ok_or_else(|| CodecError::MissingField {
        field: format!("{parent}.{key}"),
    })
}
fn optional<'a>(data: &'a Map<String, Value>, key: &str) -> Option<&'a Value> {
    data.get(key).filter(|value| !value.is_null())
}
fn object<'a>(value: &'a Value, field: &str) -> Result<&'a Map<String, Value>, CodecError> {
    value.as_object().ok_or_else(|| CodecError::ExpectedObject {
        field: field.into(),
    })
}
fn optional_object<'a>(
    data: &'a Map<String, Value>,
    key: &str,
    parent: &str,
) -> Result<Option<&'a Map<String, Value>>, CodecError> {
    optional(data, key)
        .map(|value| object(value, &format!("{parent}.{key}")))
        .transpose()
}
fn string(data: &Map<String, Value>, key: &str, parent: &str) -> Result<String, CodecError> {
    required(data, key, parent)?
        .as_str()
        .map(str::to_owned)
        .ok_or_else(|| invalid(&format!("{parent}.{key}"), "a string"))
}
fn optional_string(
    data: &Map<String, Value>,
    key: &str,
    parent: &str,
) -> Result<Option<String>, CodecError> {
    optional(data, key)
        .map(|value| {
            value
                .as_str()
                .map(str::to_owned)
                .ok_or_else(|| invalid(&format!("{parent}.{key}"), "a string"))
        })
        .transpose()
}
fn device_id(data: &Map<String, Value>, key: &str, parent: &str) -> Result<DeviceId, CodecError> {
    DeviceId::new(string(data, key, parent)?).map_err(|source| CodecError::Validation {
        field: format!("{parent}.{key}"),
        source,
    })
}
fn invalid(field: &str, expected: &'static str) -> CodecError {
    CodecError::InvalidField {
        field: field.into(),
        expected,
    }
}
