//! Flashforge wire codecs recovered from the retained desktop contracts.
//!
//! These functions do not perform I/O. Names distinguish the transport from the
//! source of a print file: a cloud HTTP request for a file already on a printer
//! is not a LAN upload request. See `docs/PROTOCOL_EVIDENCE.md` for provenance,
//! the supported subset, and the SDK's deliberate validation policies.

use serde::{Deserialize, Serialize};
use serde_json::{Map, Value, json};
use thiserror::Error;

use crate::models::{
    Celsius, DeviceId, DeviceSnapshot, DeviceStatus, Fraction, Gigabytes, JobId, MaterialMapping,
    Millimeters, Minutes, PrintOptions, Seconds, ValidationError,
};

/// Maximum encoded or decoded JSON document accepted by these codecs.
pub const MAX_DOCUMENT_BYTES: usize = 1024 * 1024;

/// A protocol error contains field locations, never a copy of the response body.
#[derive(Debug, Error)]
pub enum CodecError {
    #[error("JSON document has {actual} bytes; maximum is {limit}")]
    DocumentTooLarge { actual: usize, limit: usize },
    #[error("invalid JSON: {0}")]
    Json(#[from] serde_json::Error),
    #[error("expected an object at {field}")]
    ExpectedObject { field: String },
    #[error("missing required field {field}")]
    MissingField { field: String },
    #[error("invalid {field}: expected {expected}")]
    InvalidField {
        field: String,
        expected: &'static str,
    },
    #[error("invalid {field}: {source}")]
    Validation {
        field: String,
        #[source]
        source: ValidationError,
    },
    #[error("remote job request failed with code {code}")]
    RemoteFailure { code: i64 },
    #[error("invalid request field {field}: {reason}")]
    InvalidRequest {
        field: &'static str,
        reason: &'static str,
    },
}

/// The spelling of a material map depends on the transport contract.
#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub enum MaterialMappingDialect {
    Lan,
    Wan,
}

/// The input to [`decode_device_detail`] is the inner device-detail object.
#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub enum DeviceDetailDialect {
    LanHttp,
    CloudHttp,
    Connection,
}

/// A cloud HTTP request to print a file already stored on a printer.
#[derive(Debug, Clone)]
pub struct CloudLocalFileJob {
    pub device_id: DeviceId,
    pub file_name: String,
    pub options: PrintOptions,
    pub gcode_tool_count: u32,
    pub material_mappings: Vec<MaterialMapping>,
}

/// Metadata for an already-uploaded cloud object. This type uploads no data.
#[derive(Debug, Clone)]
pub struct CloudFileMetadata {
    pub name: String,
    pub content_type: String,
    pub md5: String,
    pub size_bytes: u64,
    pub storage_url: String,
    pub storage_key: String,
}

/// A cloud HTTP job-creation request referencing uploaded G-code and thumbnail.
#[derive(Debug, Clone)]
pub struct CloudFileJob {
    pub device_ids: Vec<DeviceId>,
    pub bucket: String,
    pub endpoint: String,
    pub file: CloudFileMetadata,
    pub thumbnail: CloudFileMetadata,
    pub union_id: String,
    pub plate_number: i32,
    pub options: PrintOptions,
    pub gcode_tool_count: u32,
    pub material_mappings: Vec<MaterialMapping>,
}

/// A successful HTTP job response proves acknowledgement, not printer execution.
#[derive(Debug, Clone, PartialEq, Eq)]
pub struct LocalJobAcknowledgement {
    pub job_id: JobId,
    pub thumbnail_path: String,
}

/// A connection job event. Unknown status strings remain available to callers.
#[derive(Debug, Clone, PartialEq, Eq, Serialize, Deserialize)]
pub struct JobEvent {
    pub job_id: JobId,
    pub device_id: DeviceId,
    pub status: String,
    /// Integer percentage as transmitted, independent of device progress ratio.
    #[serde(default, deserialize_with = "deserialize_job_percentage")]
    pub percentage: Option<u8>,
    /// Missing and an explicitly empty error string remain distinct.
    pub error_code: Option<String>,
}

fn deserialize_job_percentage<'de, D>(deserializer: D) -> Result<Option<u8>, D::Error>
where
    D: serde::Deserializer<'de>,
{
    let value = Option::<u8>::deserialize(deserializer)?;
    if value.is_some_and(|value| value > 100) {
        return Err(serde::de::Error::custom(
            "job percentage must be in [0,100]",
        ));
    }
    Ok(value)
}

/// Encodes the material array without guessing colors from WAN abbreviations.
pub fn encode_material_mappings(
    dialect: MaterialMappingDialect,
    mappings: &[MaterialMapping],
) -> Value {
    Value::Array(
        mappings
            .iter()
            .map(|mapping| match dialect {
                MaterialMappingDialect::Lan => json!({
                    "toolId": mapping.tool_id,
                    "slotId": mapping.slot_id,
                    "materialName": mapping.material_name,
                    "toolMaterialColor": mapping.tool_material_color,
                    "slotMaterialColor": mapping.slot_material_color,
                }),
                MaterialMappingDialect::Wan => json!({
                    "tNum": mapping.tool_id,
                    "slot": mapping.slot_id,
                    "mt": mapping.material_name,
                    "sRgb": mapping.tool_material_color,
                    "tRgb": mapping.slot_material_color,
                }),
            })
            .collect(),
    )
}

/// Encodes the cloud HTTP `makeWanDevAddJob` contract.
///
/// This is the local-file job representation, not a LAN file upload payload.
pub fn encode_cloud_local_file_job(job: &CloudLocalFileJob) -> Result<Vec<u8>, CodecError> {
    validate_tool_count(job.gcode_tool_count, &job.material_mappings)?;
    let mut object = Map::new();
    object.insert("deviceID".into(), json!(job.device_id.as_str()));
    object.insert("fileName".into(), json!(job.file_name));
    insert_print_options(&mut object, &job.options, "leveling");
    insert_materials(&mut object, job.gcode_tool_count, &job.material_mappings);
    encode_document(&Value::Object(object))
}

/// Encodes the cloud HTTP `makeWanDevAddCloundJob` contract.
///
/// Connection/MQTT commands have a different representation and are not emitted
/// by this function. Object upload and authentication are caller responsibilities.
pub fn encode_cloud_file_job(job: &CloudFileJob) -> Result<Vec<u8>, CodecError> {
    if job.device_ids.is_empty() {
        return Err(CodecError::InvalidRequest {
            field: "device_ids",
            reason: "at least one target is required",
        });
    }
    validate_tool_count(job.gcode_tool_count, &job.material_mappings)?;
    let mut object = Map::new();
    object.insert(
        "deviceID".into(),
        Value::Array(job.device_ids.iter().map(|id| json!(id.as_str())).collect()),
    );
    object.insert("bucket".into(), json!(job.bucket));
    object.insert("endpoint".into(), json!(job.endpoint));
    object.insert(
        "fileMeta".into(),
        file_metadata_value(&job.file, "file.size_bytes")?,
    );
    object.insert(
        "thumbMeta".into(),
        file_metadata_value(&job.thumbnail, "thumbnail.size_bytes")?,
    );
    object.insert("unionId".into(), json!(job.union_id));
    object.insert("plateNo".into(), json!(job.plate_number));
    insert_print_options(&mut object, &job.options, "levelingBeforePrint");
    insert_materials(&mut object, job.gcode_tool_count, &job.material_mappings);
    encode_document(&Value::Object(object))
}

/// Decodes the selected scalar telemetry contract from an inner detail object.
///
/// This intentionally does not infer an outer HTTP response shape. Missing and
/// null telemetry is unavailable, not zero. Known fields with the wrong type or
/// invalid physical units fail. Unrecognized object fields are ignored.
pub fn decode_device_detail(
    dialect: DeviceDetailDialect,
    input: &[u8],
) -> Result<DeviceSnapshot, CodecError> {
    let document = parse_document(input)?;
    decode_detail_object(dialect, as_object(&document, "$")?, "$")
}

/// Decodes the proven connection status envelope at `payload.data`.
pub fn decode_connection_status_event(input: &[u8]) -> Result<DeviceSnapshot, CodecError> {
    let document = parse_document(input)?;
    let root = as_object(&document, "$")?;
    let payload = required_object(root, "payload", "$")?;
    let detail = required_object(payload, "data", "$.payload")?;
    decode_detail_object(DeviceDetailDialect::Connection, detail, "$.payload.data")
}

/// Decodes a cloud HTTP local-file job acknowledgement (`data.jobID`).
pub fn decode_local_job_response(input: &[u8]) -> Result<LocalJobAcknowledgement, CodecError> {
    let document = parse_document(input)?;
    let root = as_object(&document, "$")?;
    let code = required(root, "code", "$")?
        .as_i64()
        .ok_or_else(|| invalid("$.code", "an integer"))?;
    if code != 0 {
        return Err(CodecError::RemoteFailure { code });
    }
    let data = required_object(root, "data", "$")?;
    let job_id = JobId::new(required_string(data, "jobID", "$.data")?)
        .map_err(|source| validation("$.data.jobID", source))?;
    let thumbnail_path = required_string(data, "thumbPath", "$.data")?.to_owned();
    Ok(LocalJobAcknowledgement {
        job_id,
        thumbnail_path,
    })
}

/// Decodes a connection job event with `payload.jobId`, `deviceId`, and `status`.
///
/// The event's integer percentage has a different unit from device progress.
pub fn decode_job_event(input: &[u8]) -> Result<JobEvent, CodecError> {
    let document = parse_document(input)?;
    let root = as_object(&document, "$")?;
    let payload = required_object(root, "payload", "$")?;
    let job_id = JobId::new(required_string(payload, "jobId", "$.payload")?)
        .map_err(|source| validation("$.payload.jobId", source))?;
    let device_id = DeviceId::new(required_string(payload, "deviceId", "$.payload")?)
        .map_err(|source| validation("$.payload.deviceId", source))?;
    let status = required_string(payload, "status", "$.payload")?.to_owned();
    let percentage = match payload.get("percentage") {
        None | Some(Value::Null) => None,
        Some(value) => {
            let value = value
                .as_u64()
                .filter(|value| *value <= 100)
                .ok_or_else(|| invalid("$.payload.percentage", "an integer from 0 to 100"))?;
            Some(value as u8)
        }
    };
    let error_code = optional_string(payload, "errorCode", "$.payload")?;
    Ok(JobEvent {
        job_id,
        device_id,
        status,
        percentage,
        error_code,
    })
}

fn insert_print_options(
    object: &mut Map<String, Value>,
    options: &PrintOptions,
    leveling_key: &str,
) {
    object.insert("printNow".into(), json!(options.print_now));
    object.insert(leveling_key.into(), json!(options.leveling_before_print));
    object.insert("flowCalibration".into(), json!(options.flow_calibration));
    object.insert(
        "firstLayerInspection".into(),
        json!(options.first_layer_inspection),
    );
    object.insert("timeLapseVideo".into(), json!(options.time_lapse_video));
    object.insert("useMs".into(), json!(options.use_material_station));
}

fn insert_materials(
    object: &mut Map<String, Value>,
    tool_count: u32,
    mappings: &[MaterialMapping],
) {
    object.insert("tCount".into(), json!(tool_count));
    object.insert(
        "ms".into(),
        encode_material_mappings(MaterialMappingDialect::Wan, mappings),
    );
}

fn validate_tool_count(count: u32, mappings: &[MaterialMapping]) -> Result<(), CodecError> {
    if count > i32::MAX as u32 {
        return Err(CodecError::InvalidRequest {
            field: "gcode_tool_count",
            reason: "must fit the protocol's signed 32-bit count",
        });
    }
    // The recovered serializer permits no mappings, including a positive tool
    // count, but otherwise reads one mapping for each tool. Rust requires that
    // relationship to be explicit instead of relying on a pointer's allocation.
    if !mappings.is_empty() && mappings.len() != count as usize {
        return Err(CodecError::InvalidRequest {
            field: "material_mappings",
            reason: "must be empty or contain exactly gcode_tool_count entries",
        });
    }
    Ok(())
}

fn file_metadata_value(
    metadata: &CloudFileMetadata,
    size_field: &'static str,
) -> Result<Value, CodecError> {
    if metadata.size_bytes > i64::MAX as u64 {
        return Err(CodecError::InvalidRequest {
            field: size_field,
            reason: "must fit the protocol's signed 64-bit size",
        });
    }
    Ok(json!({
        "name": metadata.name,
        "contentType": metadata.content_type,
        "md5": metadata.md5,
        "size": metadata.size_bytes,
        "storageUrl": metadata.storage_url,
        "storageKey": metadata.storage_key,
    }))
}

fn decode_detail_object(
    dialect: DeviceDetailDialect,
    object: &Map<String, Value>,
    path: &str,
) -> Result<DeviceSnapshot, CodecError> {
    let lan = dialect == DeviceDetailDialect::LanHttp;
    let connection = dialect == DeviceDetailDialect::Connection;
    let field = |lan_key: &'static str, cloud_key: &'static str| {
        if lan { lan_key } else { cloud_key }
    };
    let device_id = if lan {
        // The retained LAN detail parser does not supply device identity.
        None
    } else {
        optional_string(object, "deviceID", path)?
            .map(DeviceId::new)
            .transpose()
            .map_err(|source| validation(&format!("{path}.deviceID"), source))?
    };
    let job_id = if lan {
        None
    } else {
        optional_string(object, "jobID", path)?
            .filter(|id| !id.is_empty())
            .map(JobId::new)
            .transpose()
            .map_err(|source| validation(&format!("{path}.jobID"), source))?
    };
    Ok(DeviceSnapshot {
        device_id,
        name: optional_string(object, field("name", "printerName"), path)?,
        firmware_version: optional_string(object, "firmwareVersion", path)?,
        status: optional_string(object, "status", path)?.map(DeviceStatus::from),
        job_id,
        print_progress: quantity(
            object,
            field("printProgress", "progress"),
            path,
            Fraction::new,
        )?,
        print_duration: quantity(
            object,
            field("printDuration", "duration"),
            path,
            Seconds::new,
        )?,
        estimated_time: quantity(
            object,
            field("estimatedTime", "estimateTime"),
            path,
            Seconds::new,
        )?,
        remaining_disk_space: quantity(
            object,
            field("remainingDiskSpace", "remainMemory"),
            path,
            Gigabytes::new,
        )?,
        cumulative_print_time: quantity(object, "cumulativePrintTime", path, Minutes::new)?,
        reported_cumulative_print_seconds: if connection {
            quantity(object, "cumulativePrintTimeSecond", path, Seconds::new)?
        } else {
            // HTTP parsers do not populate the appended seconds/validity pair.
            None
        },
        cumulative_filament: quantity(object, "cumulativeFilament", path, Millimeters::new)?,
        right_temperature: quantity(
            object,
            field("rightTemp", "rightTemperature"),
            path,
            Celsius::new,
        )?,
        right_target_temperature: quantity(
            object,
            field("rightTargetTemp", "rightTargetTemperature"),
            path,
            Celsius::new,
        )?,
        left_temperature: quantity(
            object,
            field("leftTemp", "leftTemperature"),
            path,
            Celsius::new,
        )?,
        left_target_temperature: quantity(
            object,
            field("leftTargetTemp", "leftTargetTemperature"),
            path,
            Celsius::new,
        )?,
        bed_temperature: quantity(
            object,
            field("platTemp", "platformCurTemperature"),
            path,
            Celsius::new,
        )?,
        bed_target_temperature: quantity(
            object,
            field("platTargetTemp", "platformTargetTemperature"),
            path,
            Celsius::new,
        )?,
        chamber_temperature: quantity(
            object,
            if lan || connection {
                "chamberTemp"
            } else {
                "chamberTemperature"
            },
            path,
            Celsius::new,
        )?,
        chamber_target_temperature: quantity(
            object,
            if lan || connection {
                "chamberTargetTemp"
            } else {
                "chamberTargetTemperature"
            },
            path,
            Celsius::new,
        )?,
    })
}

fn quantity<T>(
    object: &Map<String, Value>,
    key: &str,
    path: &str,
    constructor: impl FnOnce(f64) -> Result<T, ValidationError>,
) -> Result<Option<T>, CodecError> {
    let field = format!("{path}.{key}");
    match object.get(key) {
        None | Some(Value::Null) => Ok(None),
        Some(value) => {
            let number = value
                .as_f64()
                .ok_or_else(|| invalid(&field, "a JSON number or null"))?;
            constructor(number)
                .map(Some)
                .map_err(|source| validation(&field, source))
        }
    }
}

fn parse_document(input: &[u8]) -> Result<Value, CodecError> {
    check_document_size(input.len())?;
    Ok(serde_json::from_slice(input)?)
}

fn encode_document(value: &Value) -> Result<Vec<u8>, CodecError> {
    let encoded = serde_json::to_vec(value)?;
    check_document_size(encoded.len())?;
    Ok(encoded)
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

fn as_object<'a>(value: &'a Value, field: &str) -> Result<&'a Map<String, Value>, CodecError> {
    value.as_object().ok_or_else(|| CodecError::ExpectedObject {
        field: field.to_owned(),
    })
}

fn required<'a>(
    object: &'a Map<String, Value>,
    key: &str,
    path: &str,
) -> Result<&'a Value, CodecError> {
    object.get(key).ok_or_else(|| CodecError::MissingField {
        field: format!("{path}.{key}"),
    })
}

fn required_object<'a>(
    object: &'a Map<String, Value>,
    key: &str,
    path: &str,
) -> Result<&'a Map<String, Value>, CodecError> {
    as_object(required(object, key, path)?, &format!("{path}.{key}"))
}

fn required_string<'a>(
    object: &'a Map<String, Value>,
    key: &str,
    path: &str,
) -> Result<&'a str, CodecError> {
    required(object, key, path)?
        .as_str()
        .ok_or_else(|| invalid(&format!("{path}.{key}"), "a string"))
}

fn optional_string(
    object: &Map<String, Value>,
    key: &str,
    path: &str,
) -> Result<Option<String>, CodecError> {
    match object.get(key) {
        None | Some(Value::Null) => Ok(None),
        Some(value) => value
            .as_str()
            .map(|value| Some(value.to_owned()))
            .ok_or_else(|| invalid(&format!("{path}.{key}"), "a string or null")),
    }
}

fn invalid(field: &str, expected: &'static str) -> CodecError {
    CodecError::InvalidField {
        field: field.to_owned(),
        expected,
    }
}

fn validation(field: &str, source: ValidationError) -> CodecError {
    CodecError::Validation {
        field: field.to_owned(),
        source,
    }
}
