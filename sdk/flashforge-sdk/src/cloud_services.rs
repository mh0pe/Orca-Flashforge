//! Additional normal cloud service contracts from the pinned desktop artifact.
//! Builders perform no I/O and contain no backend host or vendor credential.

use std::collections::BTreeMap;
use std::fmt;

use serde::{Deserialize, Serialize};
use serde_json::{Map, Value, json};

use crate::cloud::{CloudMethod, CloudRequest, CloudSession};
use crate::cloud::{
    invalid, object, optional, optional_string, parse_document, query_component, required,
    session_headers, string, success_data,
};
use crate::lan::{GcodeTool, LanGcodeFile};
use crate::models::{DeviceId, JobId, Seconds};
use crate::protocol::{
    CloudFileJob, CloudLocalFileJob, CodecError, MAX_DOCUMENT_BYTES, encode_cloud_file_job,
    encode_cloud_local_file_job,
};

#[derive(Debug, Clone, PartialEq, Eq, Serialize, Deserialize)]
pub struct BindDeviceRequest {
    pub serial_number: String,
    pub product_id: u16,
    pub name: String,
}

#[derive(Debug, Clone, PartialEq, Eq, Serialize, Deserialize)]
pub struct BoundDevice {
    pub device_id: DeviceId,
    pub serial_number: String,
}

#[derive(Debug, Clone, PartialEq, Eq, Serialize, Deserialize)]
pub struct AccountRelationship {
    pub show_user_points: bool,
}

#[derive(Debug, Clone, PartialEq, Eq, Serialize, Deserialize)]
pub struct VideoResolution {
    pub width: u32,
    pub height: u32,
}

#[derive(Debug, Clone, PartialEq, Eq, Serialize, Deserialize)]
pub struct TimeLapseVideo {
    pub job_id: JobId,
    pub file_name: String,
    pub video_url: String,
    pub thumbnail_url: Option<String>,
    /// Preserve the reported string, including future formats. Parsed dimensions
    /// are available only for complete nonnegative decimal WIDTHxHEIGHT strings.
    pub reported_resolution: Option<String>,
    pub resolution: Option<VideoResolution>,
}

#[derive(Debug, Clone, PartialEq, Serialize, Deserialize)]
pub struct CloudGcodeFile {
    pub file: LanGcodeFile,
    pub thumbnail_url: String,
}

#[derive(Debug, Clone, PartialEq, Eq, Serialize, Deserialize)]
pub struct AcceptedCloudJob {
    pub device_id: DeviceId,
    pub job_id: JobId,
}

#[derive(Debug, Clone, PartialEq, Eq, Serialize, Deserialize)]
pub struct RejectedCloudJob {
    pub device_id: DeviceId,
    /// Retain the reported business code, including unknown future codes.
    pub code: i64,
}

#[derive(Debug, Clone, PartialEq, Eq, Serialize, Deserialize)]
pub struct CloudJobResults {
    /// These are service acknowledgements, not evidence of printer execution.
    pub accepted: Vec<AcceptedCloudJob>,
    pub rejected: Vec<RejectedCloudJob>,
}

#[derive(Debug, Clone, PartialEq, Eq, Serialize, Deserialize)]
pub struct UploadPolicyRequest {
    /// Object keys are supplied by the host. No user identity, UUID, timestamp,
    /// namespace ownership, or server-side key authorization is invented here.
    pub keys: Vec<String>,
}

#[derive(Clone, PartialEq, Eq, Serialize, Deserialize)]
pub struct UploadPolicy {
    pub endpoint: String,
    pub bucket: String,
    /// Server-supplied upload URLs can contain signed query credentials.
    pub key_map: BTreeMap<String, String>,
}

impl fmt::Debug for UploadPolicy {
    fn fmt(&self, f: &mut fmt::Formatter<'_>) -> fmt::Result {
        f.debug_struct("UploadPolicy")
            .field("object_count", &self.key_map.len())
            .finish_non_exhaustive()
    }
}

#[derive(Debug, Clone, Copy, PartialEq, Eq, Serialize, Deserialize)]
#[serde(rename_all = "snake_case")]
pub enum ObjectUploadMethod {
    Put,
}

#[derive(Clone, PartialEq, Eq, Serialize, Deserialize)]
pub struct ObjectUploadPlan {
    pub method: ObjectUploadMethod,
    pub object_key: String,
    pub upload_url: String,
    pub storage_url: String,
    /// Normal G-code/thumbnail upload supplies no account headers and no
    /// explicit media-type header. Body bytes are the complete file.
    pub headers: BTreeMap<String, String>,
}

impl fmt::Debug for ObjectUploadPlan {
    fn fmt(&self, f: &mut fmt::Formatter<'_>) -> fmt::Result {
        f.debug_struct("ObjectUploadPlan")
            .field("method", &self.method)
            .field("header_names", &self.headers.keys().collect::<Vec<_>>())
            .finish_non_exhaustive()
    }
}

/// The original `bindType` chooses a configured origin, not a JSON field. The
/// host must execute this plan against the explicitly selected binding origin.
pub fn build_bind_device_request(
    session: &CloudSession,
    input: &BindDeviceRequest,
) -> Result<CloudRequest, CodecError> {
    nonempty(&input.serial_number, "serial_number")?;
    service_request(
        session,
        CloudMethod::Post,
        "/api/v2/external/truck/device/create".into(),
        Some(json!({"sn": input.serial_number, "name": input.name,
                    "modelName": "", "pid": format!("{:04x}", input.product_id)})),
    )
}

pub fn build_unbind_device_request(
    session: &CloudSession,
    device_id: &DeviceId,
) -> Result<CloudRequest, CodecError> {
    service_request(
        session,
        CloudMethod::Delete,
        "/api/v2/external/truck/device/delete".into(),
        Some(json!({"id": device_id.as_str()})),
    )
}

pub fn build_account_relationship_request(
    session: &CloudSession,
    email: &str,
) -> Result<CloudRequest, CodecError> {
    service_request(
        session,
        CloudMethod::Post,
        "/api/v2/external/shop-center/apps/user_relation".into(),
        Some(json!({"email": email})),
    )
}

/// The recovered desktop request uses page 1 and an explicit maximum count.
pub fn build_time_lapse_list_request(
    session: &CloudSession,
    device_id: &DeviceId,
    max_videos: u32,
) -> Result<CloudRequest, CodecError> {
    if max_videos == 0 || max_videos > i32::MAX as u32 {
        return Err(CodecError::InvalidRequest {
            field: "max_videos",
            reason: "must be in 1..=i32::MAX",
        });
    }
    service_request(
        session,
        CloudMethod::Get,
        format!(
            "/api/v2/external/truck/device/delay_video/list?id={}&currentPage=1&pageSize={max_videos}",
            query_component(device_id.as_str())
        ),
        None,
    )
}

pub fn build_time_lapse_delete_request(
    session: &CloudSession,
    job_ids: &[JobId],
) -> Result<CloudRequest, CodecError> {
    if job_ids.is_empty() {
        return Err(CodecError::InvalidRequest {
            field: "job_ids",
            reason: "must not be empty",
        });
    }
    service_request(
        session,
        CloudMethod::Delete,
        "/api/v2/external/truck/device/batch/delay_video".into(),
        Some(json!({"ids": job_ids})),
    )
}

pub fn build_cloud_local_file_job_request(
    session: &CloudSession,
    job: &CloudLocalFileJob,
) -> Result<CloudRequest, CodecError> {
    service_request(
        session,
        CloudMethod::Post,
        "/api/v2/external/truck/device/localJob".into(),
        Some(serde_json::from_slice(&encode_cloud_local_file_job(job)?)?),
    )
}

pub fn build_cloud_file_job_request(
    session: &CloudSession,
    job: &CloudFileJob,
) -> Result<CloudRequest, CodecError> {
    service_request(
        session,
        CloudMethod::Post,
        "/api/v2/external/truck/slicer/cloud_job".into(),
        Some(serde_json::from_slice(&encode_cloud_file_job(job)?)?),
    )
}

pub fn build_upload_policy_request(
    session: &CloudSession,
    input: &UploadPolicyRequest,
) -> Result<CloudRequest, CodecError> {
    if input.keys.is_empty() {
        return Err(CodecError::InvalidRequest {
            field: "keys",
            reason: "must not be empty",
        });
    }
    for key in &input.keys {
        nonempty(key, "keys")?;
    }
    service_request(
        session,
        CloudMethod::Post,
        "/api/v2/external/truck/device/upload/config".into(),
        Some(json!({"opType": "common", "keys": input.keys})),
    )
}

/// The recovered cancellation endpoint uses GET despite having a side effect.
/// Hosts must dispatch it only as an explicit cancel action, never as polling.
pub fn build_cancel_slice_task_request(
    session: &CloudSession,
    task_id: &str,
) -> Result<CloudRequest, CodecError> {
    nonempty(task_id, "task_id")?;
    service_request(
        session,
        CloudMethod::Get,
        format!(
            "/api/v3/model/orca_job/cancel?sliceTaskId={}",
            query_component(task_id)
        ),
        None,
    )
}

pub fn build_retry_slice_task_request(
    session: &CloudSession,
    task_id: &str,
) -> Result<CloudRequest, CodecError> {
    nonempty(task_id, "task_id")?;
    service_request(
        session,
        CloudMethod::Post,
        format!(
            "/api/v3/model/orca_job/retry?taskId={}",
            query_component(task_id)
        ),
        None,
    )
}

pub fn decode_bind_device_response(input: &[u8]) -> Result<BoundDevice, CodecError> {
    let document = parse_document(input)?;
    let data = success_data(&document)?;
    Ok(BoundDevice {
        device_id: device_id(string(data, "id", "$.data")?, "$.data.id")?,
        serial_number: string(data, "sn", "$.data")?,
    })
}

pub fn decode_account_relationship_response(
    input: &[u8],
) -> Result<AccountRelationship, CodecError> {
    let document = parse_document(input)?;
    let data = success_data(&document)?;
    let show_user_points = required(data, "rewards_3d", "$.data")?
        .as_bool()
        .ok_or_else(|| invalid("$.data.rewards_3d", "a boolean"))?;
    Ok(AccountRelationship { show_user_points })
}

/// Generic device-service success is integer code zero. Preserve all other
/// fields without inferring an effect, including for deletion acknowledgements.
pub fn decode_service_acknowledgement(input: &[u8]) -> Result<Value, CodecError> {
    let document = parse_document(input)?;
    success_root(&document)?;
    Ok(document)
}

pub fn decode_time_lapse_list_response(input: &[u8]) -> Result<Vec<TimeLapseVideo>, CodecError> {
    let document = parse_document(input)?;
    let data = success_data(&document)?;
    array(required(data, "videos", "$.data")?, "$.data.videos")?
        .iter()
        .enumerate()
        .map(|(index, entry)| {
            let path = format!("$.data.videos[{index}]");
            let data = object(entry, &path)?;
            let reported_resolution = optional_string(data, "resolution", &path)?;
            let resolution = reported_resolution.as_deref().and_then(parse_resolution);
            Ok(TimeLapseVideo {
                job_id: job_id(string(data, "jobID", &path)?, &format!("{path}.jobID"))?,
                file_name: string(data, "filename", &path)?,
                video_url: string(data, "videoUrl", &path)?,
                thumbnail_url: optional_string(data, "thumbnail", &path)?,
                reported_resolution,
                resolution,
            })
        })
        .collect()
}

pub fn decode_cloud_gcode_list_response(input: &[u8]) -> Result<Vec<CloudGcodeFile>, CodecError> {
    let document = parse_document(input)?;
    let root = success_root(&document)?;
    array(required(root, "data", "$")?, "$.data")?
        .iter()
        .enumerate()
        .map(|(index, entry)| {
            let path = format!("$.data[{index}]");
            let data = object(entry, &path)?;
            let thumbnail = object(
                required(data, "file_obj", &path)?,
                &format!("{path}.file_obj"),
            )?;
            let mut file = LanGcodeFile {
                file_name: string(data, "file_name", &path)?,
                printing_time: None,
                total_filament_weight_grams: None,
                uses_material_station: None,
                tool_count: None,
                tools: None,
            };
            if let Some(value) = optional(data, "file_detail") {
                let path = format!("{path}.file_detail");
                let detail = object(value, &path)?;
                file.printing_time = optional_number(detail, "printingTime", &path)?
                    .map(|value| {
                        Seconds::new(value).map_err(|source| CodecError::Validation {
                            field: format!("{path}.printingTime"),
                            source,
                        })
                    })
                    .transpose()?;
                file.total_filament_weight_grams =
                    optional_number(detail, "totalFilamentWeight", &path)?;
                file.uses_material_station = optional(detail, "useMatlStation")
                    .map(|v| {
                        v.as_bool()
                            .ok_or_else(|| invalid(&format!("{path}.useMatlStation"), "a boolean"))
                    })
                    .transpose()?;
                file.tool_count = optional(detail, "gcodeToolCnt")
                    .map(|v| {
                        v.as_u64()
                            .filter(|v| *v <= i32::MAX as u64)
                            .map(|v| v as u32)
                            .ok_or_else(|| {
                                invalid(
                                    &format!("{path}.gcodeToolCnt"),
                                    "a nonnegative signed 32-bit count",
                                )
                            })
                    })
                    .transpose()?;
                file.tools = optional(detail, "gcodeToolDatas")
                    .map(|value| {
                        let tool_path = format!("{path}.gcodeToolDatas");
                        let entries = array(value, &tool_path)?;
                        if file
                            .tool_count
                            .is_some_and(|count| count as usize != entries.len())
                        {
                            return Err(invalid(&tool_path, "an array matching gcodeToolCnt"));
                        }
                        entries
                            .iter()
                            .enumerate()
                            .map(|(index, value)| {
                                let path = format!("{tool_path}[{index}]");
                                let data = object(value, &path)?;
                                Ok(GcodeTool {
                                    tool_id: integer32(data, "toolID", &path)?,
                                    slot_id: integer32(data, "slotID", &path)?,
                                    material_name: string(data, "materialName", &path)?,
                                    material_color: string(data, "materialColor", &path)?,
                                    filament_weight_grams: number(
                                        required(data, "filamentWeight", &path)?,
                                        &format!("{path}.filamentWeight"),
                                    )?,
                                })
                            })
                            .collect::<Result<Vec<_>, CodecError>>()
                    })
                    .transpose()?;
            }
            Ok(CloudGcodeFile {
                file,
                thumbnail_url: string(thumbnail, "url", &format!("{path}.file_obj"))?,
            })
        })
        .collect()
}

pub fn decode_cloud_job_results(input: &[u8]) -> Result<CloudJobResults, CodecError> {
    let document = parse_document(input)?;
    let data = success_data(&document)?;
    let started = object(
        required(data, "startResult", "$.data")?,
        "$.data.startResult",
    )?;
    let errors = object(required(data, "startError", "$.data")?, "$.data.startError")?;
    let accepted = started
        .iter()
        .map(|(device, value)| {
            Ok(AcceptedCloudJob {
                device_id: device_id(device.clone(), "$.data.startResult key")?,
                job_id: job_id(
                    value
                        .as_str()
                        .ok_or_else(|| invalid("$.data.startResult value", "a string"))?
                        .into(),
                    "$.data.startResult value",
                )?,
            })
        })
        .collect::<Result<_, CodecError>>()?;
    let rejected = errors
        .iter()
        .map(|(device, value)| {
            Ok(RejectedCloudJob {
                device_id: device_id(device.clone(), "$.data.startError key")?,
                code: value
                    .as_i64()
                    .ok_or_else(|| invalid("$.data.startError value", "an integer"))?,
            })
        })
        .collect::<Result<_, CodecError>>()?;
    Ok(CloudJobResults { accepted, rejected })
}

pub fn decode_upload_policy_response(
    input: &[u8],
    requested_keys: &[String],
) -> Result<UploadPolicy, CodecError> {
    let document = parse_document(input)?;
    let data = success_data(&document)?;
    let raw = object(required(data, "keyMap", "$.data")?, "$.data.keyMap")?;
    let mut key_map = BTreeMap::new();
    for key in requested_keys {
        nonempty(key, "requested_keys")?;
        key_map.insert(key.clone(), string(raw, key, "$.data.keyMap")?);
    }
    Ok(UploadPolicy {
        endpoint: string(data, "endpoint", "$.data")?,
        bucket: string(data, "bucket", "$.data")?,
        key_map,
    })
}

/// Prepare one raw PUT using a policy-selected URL. Execution must independently
/// validate the full URL, use TLS verification, and omit account/session headers.
/// This codec never contacts or grants trust to a server-provided origin.
pub fn build_object_upload_plan(
    policy: &UploadPolicy,
    key: &str,
) -> Result<ObjectUploadPlan, CodecError> {
    nonempty(key, "object_key")?;
    let upload_url = policy.key_map.get(key).ok_or(CodecError::InvalidRequest {
        field: "object_key",
        reason: "was not returned in the requested upload policy",
    })?;
    let tail = upload_url
        .strip_prefix("https://")
        .ok_or(CodecError::InvalidRequest {
            field: "upload_url",
            reason: "must use HTTPS",
        })?;
    let authority = tail.split(['/', '?', '#']).next().unwrap_or("");
    if authority.is_empty()
        || authority.contains('@')
        || upload_url.contains(['#', '\\'])
        || upload_url.bytes().any(|v| v <= 32 || v == 127)
    {
        return Err(CodecError::InvalidRequest {
            field: "upload_url",
            reason: "must have an authority and no user information, fragment, backslash or control bytes",
        });
    }
    let storage_url = object_storage_url(policy, key)?;
    let plan = ObjectUploadPlan {
        method: ObjectUploadMethod::Put,
        object_key: key.into(),
        upload_url: upload_url.clone(),
        storage_url,
        headers: BTreeMap::new(),
    };
    check_size(&plan)?;
    Ok(plan)
}

/// The original download/reference URL uses bucket.endpoint and escapes only
/// the final filename. Restrict the preceding path to unambiguous ASCII path
/// segments instead of reproducing permissive URL concatenation.
pub fn object_storage_url(policy: &UploadPolicy, key: &str) -> Result<String, CodecError> {
    nonempty(key, "object_key")?;
    for value in [&policy.bucket, &policy.endpoint] {
        if !dns_name(value) {
            return Err(CodecError::InvalidRequest {
                field: "object_storage_host",
                reason: "bucket and endpoint must be DNS names without ports or URL delimiters",
            });
        }
    }
    let (prefix, filename) = key.rsplit_once('/').map_or(("", key), |(a, b)| (a, b));
    if filename.is_empty()
        || key.split('/').any(|part| matches!(part, "." | ".."))
        || !prefix
            .bytes()
            .all(|v| v.is_ascii_alphanumeric() || matches!(v, b'/' | b'-' | b'.' | b'_' | b'~'))
    {
        return Err(CodecError::InvalidRequest {
            field: "object_key",
            reason: "requires a filename and an ASCII URL-safe directory path without dot segments",
        });
    }
    let path = if key.contains('/') {
        format!("{prefix}/{}", query_component(filename))
    } else {
        query_component(filename)
    };
    let result = format!("https://{}.{}/{path}", policy.bucket, policy.endpoint);
    check_size(&result)?;
    Ok(result)
}

pub(crate) fn service_request(
    session: &CloudSession,
    method: CloudMethod,
    relative_path: String,
    body_json: Option<Value>,
) -> Result<CloudRequest, CodecError> {
    let mut headers = session_headers(session)?;
    if body_json.is_some() {
        headers.insert("Content-Type".into(), "application/json".into());
    }
    let request = CloudRequest {
        method,
        relative_path,
        headers,
        body_json,
    };
    check_size(&request)?;
    Ok(request)
}

pub(crate) fn check_size(value: &impl Serialize) -> Result<(), CodecError> {
    let actual = serde_json::to_vec(value)?.len();
    if actual > MAX_DOCUMENT_BYTES {
        return Err(CodecError::DocumentTooLarge {
            actual,
            limit: MAX_DOCUMENT_BYTES,
        });
    }
    Ok(())
}

pub(crate) fn nonempty(value: &str, field: &'static str) -> Result<(), CodecError> {
    if value.is_empty() {
        return Err(CodecError::InvalidRequest {
            field,
            reason: "must not be empty",
        });
    }
    Ok(())
}

fn success_root(document: &Value) -> Result<&Map<String, Value>, CodecError> {
    let data = object(document, "$")?;
    let code = required(data, "code", "$")?
        .as_i64()
        .ok_or_else(|| invalid("$.code", "an integer"))?;
    if code != 0 {
        return Err(CodecError::RemoteFailure { code });
    }
    Ok(data)
}
fn array<'a>(value: &'a Value, field: &str) -> Result<&'a Vec<Value>, CodecError> {
    value.as_array().ok_or_else(|| invalid(field, "an array"))
}
fn device_id(value: String, field: &str) -> Result<DeviceId, CodecError> {
    DeviceId::new(value).map_err(|source| CodecError::Validation {
        field: field.into(),
        source,
    })
}
fn job_id(value: String, field: &str) -> Result<JobId, CodecError> {
    JobId::new(value).map_err(|source| CodecError::Validation {
        field: field.into(),
        source,
    })
}
fn integer32(data: &Map<String, Value>, key: &str, path: &str) -> Result<i32, CodecError> {
    required(data, key, path)?
        .as_i64()
        .and_then(|v| i32::try_from(v).ok())
        .ok_or_else(|| invalid(&format!("{path}.{key}"), "a signed 32-bit integer"))
}
fn number(value: &Value, field: &str) -> Result<f64, CodecError> {
    value
        .as_f64()
        .filter(|v| v.is_finite() && *v >= 0.0)
        .ok_or_else(|| invalid(field, "a finite nonnegative number"))
}
fn optional_number(
    data: &Map<String, Value>,
    key: &str,
    path: &str,
) -> Result<Option<f64>, CodecError> {
    optional(data, key)
        .map(|v| number(v, &format!("{path}.{key}")))
        .transpose()
}
fn parse_resolution(text: &str) -> Option<VideoResolution> {
    let (w, h) = text.split_once('x')?;
    let decimal = |value: &str| -> Option<u32> {
        if value.is_empty() || !value.bytes().all(|v| v.is_ascii_digit()) {
            return None;
        }
        value.parse::<u32>().ok().filter(|v| *v <= i32::MAX as u32)
    };
    Some(VideoResolution {
        width: decimal(w)?,
        height: decimal(h)?,
    })
}
fn dns_name(value: &str) -> bool {
    !value.is_empty()
        && value.len() <= 253
        && value.split('.').all(|label| {
            !label.is_empty()
                && label.len() <= 63
                && !label.starts_with('-')
                && !label.ends_with('-')
                && label
                    .bytes()
                    .all(|v| v.is_ascii_alphanumeric() || v == b'-')
        })
}
