//! Connection command codecs for the recovered Flashforge JSON contracts.
//!
//! The result is a command document, not an MQTT packet. The caller owns topic
//! selection, authenticated connection setup, correlation, and delivery policy.

use serde::{Deserialize, Serialize};
use serde_json::{Map, Value, json};

use crate::models::{Celsius, JobId, MaterialMapping, PrintOptions};
use crate::protocol::{
    CodecError, MAX_DOCUMENT_BYTES, MaterialMappingDialect, encode_material_mappings,
};

/// A connection command for a file already present on the target printer.
#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct ConnectionLocalFileJob {
    pub job_id: JobId,
    pub thumbnail_path: String,
    pub file_name: String,
    pub options: PrintOptions,
    pub gcode_tool_count: u32,
    pub material_mappings: Vec<MaterialMapping>,
}

/// A serial number and its already allocated job identifier.
///
/// Device serial numbers and cloud device identifiers are separate contracts.
#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct ConnectionJobTarget {
    pub serial_number: String,
    pub job_id: JobId,
}

/// A connection command referencing an already uploaded cloud file.
#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct ConnectionCloudFileJob {
    pub targets: Vec<ConnectionJobTarget>,
    pub file_name: String,
    pub file_md5: String,
    pub file_path: String,
    pub thumbnail_path: String,
    pub options: PrintOptions,
    pub gcode_tool_count: u32,
    pub material_mappings: Vec<MaterialMapping>,
}

#[derive(Debug, Clone, Copy, PartialEq, Eq, Serialize, Deserialize)]
#[serde(rename_all = "lowercase")]
pub enum SwitchAction {
    Open,
    Close,
}

#[derive(Debug, Clone, Copy, PartialEq, Eq, Serialize, Deserialize)]
#[serde(rename_all = "lowercase")]
pub enum MoveAxis {
    X,
    Y,
    Z,
}

#[derive(Debug, Clone, Copy, PartialEq, Eq, Serialize, Deserialize)]
#[serde(rename_all = "lowercase")]
pub enum JobAction {
    Pause,
    Continue,
    Cancel,
}

#[derive(Debug, Clone, Copy, PartialEq, Eq, Serialize, Deserialize)]
#[serde(rename_all = "lowercase")]
pub enum DetectionAction {
    Continue,
    Stop,
}

#[derive(Debug, Clone, Copy, PartialEq, Eq, Serialize, Deserialize)]
#[serde(rename_all = "lowercase")]
pub enum MaterialAction {
    Load,
    Unload,
}

impl MaterialAction {
    fn code(self) -> i32 {
        match self {
            Self::Load => 0,
            Self::Unload => 1,
        }
    }
}

/// Scalar setpoints use the vendor's whole-degree rounding. The nozzle array
/// retains fractional degrees. Device-specific operating limits belong to hosts.
#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct TemperatureControl {
    pub platform: Celsius,
    pub right_nozzle: Celsius,
    pub left_nozzle: Celsius,
    pub chamber: Celsius,
    pub nozzles: Vec<Celsius>,
}

/// Fields are explicit because the recovered command always writes all five.
/// Signed finite values are retained; device-specific sentinel and operating
/// limits are not inferred by this codec.
#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct PrinterAdjustments {
    pub z_axis_compensation_mm: f64,
    pub speed_percent: f64,
    pub cooling_fan_percent: f64,
    pub cooling_left_fan_percent: f64,
    pub chamber_fan_percent: f64,
}

/// Normal control operations supported by the recovered desktop interface.
/// This serializable representation is an SDK DTO, not the wire JSON itself.
#[derive(Debug, Clone, Serialize, Deserialize)]
#[serde(tag = "kind", content = "parameters", rename_all = "snake_case")]
pub enum DeviceCommand {
    UpdateDetail,
    Temperature(TemperatureControl),
    Light {
        status: SwitchAction,
    },
    AirFilter {
        internal: SwitchAction,
        external: SwitchAction,
    },
    ClearFan {
        status: SwitchAction,
    },
    Move {
        axis: MoveAxis,
        delta_mm: f64,
    },
    Extrude {
        delta_mm: f64,
    },
    Home,
    MaterialStation {
        slot_id: i32,
        action: MaterialAction,
    },
    IndependentMaterial {
        action: MaterialAction,
    },
    AdjustPrint(PrinterAdjustments),
    Job {
        job_id: JobId,
        action: JobAction,
    },
    SetClearPlatform,
    ClearError {
        error_code: String,
    },
    PlateDetection {
        action: DetectionAction,
    },
    FirstLayerDetection {
        action: DetectionAction,
    },
    CameraStream {
        action: SwitchAction,
    },
    ConfigureMaterialStation {
        slot_id: i32,
        material_name: String,
        material_color: String,
    },
    ConfigureIndependentMaterial {
        material_name: String,
        material_color: String,
    },
}

/// A LAN `/printGcode` request. This endpoint starts an existing file; it has no
/// `printNow` option, thumbnail field, or caller-selected job identifier.
#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct LanPrintJob {
    pub file_name: String,
    pub leveling_before_print: bool,
    pub flow_calibration: bool,
    pub first_layer_inspection: bool,
    pub time_lapse_video: bool,
    pub use_material_station: bool,
    pub gcode_tool_count: u32,
    pub material_mappings: Vec<MaterialMapping>,
}

pub fn encode_connection_command(command: &DeviceCommand) -> Result<Vec<u8>, CodecError> {
    encode_document(&command_value(command)?)
}

/// Wraps a verified LAN control command with caller-provided pairing values.
/// Camera stream and detail-refresh commands have no recovered LAN wrapper.
pub fn encode_lan_control(
    serial_number: &str,
    check_code: &str,
    command: &DeviceCommand,
) -> Result<Vec<u8>, CodecError> {
    if matches!(
        command,
        DeviceCommand::CameraStream { .. } | DeviceCommand::UpdateDetail
    ) {
        return Err(invalid_request(
            "command",
            "this variant has no verified LAN control wrapper",
        ));
    }
    encode_document(&json!({
        "serialNumber": serial_number, "checkCode": check_code,
        "payload": command_value(command)?,
    }))
}

/// Controls the printer's current LAN job. The recovered LAN detail parser
/// supplies an empty job identifier and its control producer serializes that
/// literal value. This LAN-specific builder does not weaken the nonempty job
/// identifiers required by connection commands or lifecycle correlation.
pub fn encode_lan_current_job_control(
    serial_number: &str,
    check_code: &str,
    action: JobAction,
) -> Result<Vec<u8>, CodecError> {
    encode_document(&json!({
        "serialNumber": serial_number,
        "checkCode": check_code,
        "payload": {"cmd":"jobCtl_cmd", "args":{"jobID":"", "action":action}},
    }))
}

/// Notify an identified LAN printer after a successful authenticated cloud
/// binding. This is the exact standalone notifyWanBind body; it does not bind
/// an account, prove ownership, or use the general control envelope.
pub fn encode_lan_wan_bind_notification(serial_number: &str) -> Result<Vec<u8>, CodecError> {
    if serial_number.is_empty() {
        return Err(invalid_request("serial_number", "must not be empty"));
    }
    encode_document(&json!({"serialNumber": serial_number}))
}

pub fn encode_lan_thumbnail_request(
    serial_number: &str,
    check_code: &str,
    file_name: &str,
) -> Result<Vec<u8>, CodecError> {
    encode_document(&json!({
        "serialNumber": serial_number, "checkCode": check_code, "fileName": file_name,
    }))
}

pub fn encode_lan_print_job(
    serial_number: &str,
    check_code: &str,
    job: &LanPrintJob,
) -> Result<Vec<u8>, CodecError> {
    validate_materials(job.gcode_tool_count, &job.material_mappings)?;
    encode_document(&json!({
        "serialNumber": serial_number,
        "checkCode": check_code,
        "fileName": job.file_name,
        "levelingBeforePrint": job.leveling_before_print,
        "flowCalibration": job.flow_calibration,
        "firstLayerInspection": job.first_layer_inspection,
        "timeLapseVideo": job.time_lapse_video,
        "useMatlStation": job.use_material_station,
        "gcodeToolCnt": job.gcode_tool_count,
        "materialMappings": encode_material_mappings(MaterialMappingDialect::Lan, &job.material_mappings),
    }))
}

fn command_value(command: &DeviceCommand) -> Result<Value, CodecError> {
    let (name, args) = match command {
        DeviceCommand::UpdateDetail => ("deviceUpdateDetail_cmd", json!({})),
        DeviceCommand::Temperature(values) => {
            if values.nozzles.len() > i32::MAX as usize {
                return Err(invalid_request(
                    "nozzles",
                    "count must fit a signed 32-bit integer",
                ));
            }
            (
                "temperatureCtl_cmd",
                json!({
                    "platform": rounded_integer(values.platform.get(), "platform")?,
                    "rightNozzle": rounded_integer(values.right_nozzle.get(), "right_nozzle")?,
                    "leftNozzle": rounded_integer(values.left_nozzle.get(), "left_nozzle")?,
                    "chamber": rounded_integer(values.chamber.get(), "chamber")?,
                    "nozzles": values.nozzles,
                }),
            )
        }
        DeviceCommand::Light { status } => ("lightControl_cmd", json!({"status": status})),
        DeviceCommand::AirFilter { internal, external } => (
            "circulateCtl_cmd",
            json!({"internal": internal, "external": external}),
        ),
        DeviceCommand::ClearFan { status } => ("clearFan_cmd", json!({"status": status})),
        DeviceCommand::Move { axis, delta_mm } => (
            "moveCtrl_cmd",
            json!({"axis": axis, "delta": finite(*delta_mm, "delta_mm")?}),
        ),
        DeviceCommand::Extrude { delta_mm } => (
            "extrudeCtrl_cmd",
            json!({"axis": "e", "delta": finite(*delta_mm, "delta_mm")?}),
        ),
        DeviceCommand::Home => ("homingCtrl_cmd", json!({})),
        DeviceCommand::MaterialStation { slot_id, action } => {
            ("ms_cmd", json!({"slot": slot_id, "action": action.code()}))
        }
        DeviceCommand::IndependentMaterial { action } => {
            ("ipdMs_cmd", json!({"action": action.code()}))
        }
        DeviceCommand::AdjustPrint(values) => (
            "printerCtl_cmd",
            json!({
                "zAxisCompensation": finite(values.z_axis_compensation_mm, "z_axis_compensation_mm")?,
                "speed": rounded_integer(values.speed_percent, "speed_percent")?,
                "chamberFan": rounded_integer(values.chamber_fan_percent, "chamber_fan_percent")?,
                "coolingFan": rounded_integer(values.cooling_fan_percent, "cooling_fan_percent")?,
                "coolingLeftFan": rounded_integer(values.cooling_left_fan_percent, "cooling_left_fan_percent")?,
            }),
        ),
        DeviceCommand::Job { job_id, action } => (
            "jobCtl_cmd",
            json!({"jobID": job_id.as_str(), "action": action}),
        ),
        DeviceCommand::SetClearPlatform => ("stateCtrl_cmd", json!({"action": "setClearPlatform"})),
        DeviceCommand::ClearError { error_code } => (
            "errorCodeCtrl_cmd",
            json!({"action": "clearErrorCode", "errorCode": error_code}),
        ),
        DeviceCommand::PlateDetection { action } => {
            ("plateDetectControl_cmd", json!({"action": action}))
        }
        DeviceCommand::FirstLayerDetection { action } => {
            ("firstLayerDetectControl_cmd", json!({"action": action}))
        }
        DeviceCommand::CameraStream { action } => ("streamCtrl_cmd", json!({"action": action})),
        DeviceCommand::ConfigureMaterialStation {
            slot_id,
            material_name,
            material_color,
        } => (
            "msConfig_cmd",
            json!({"slot": slot_id, "mt": material_name, "rgb": material_color}),
        ),
        DeviceCommand::ConfigureIndependentMaterial {
            material_name,
            material_color,
        } => (
            "ipdMsConfig_cmd",
            json!({"mt": material_name, "rgb": material_color}),
        ),
    };
    Ok(json!({"cmd": name, "args": args}))
}

fn finite(value: f64, field: &'static str) -> Result<f64, CodecError> {
    if !value.is_finite() {
        return Err(invalid_request(field, "must be finite"));
    }
    Ok(value)
}

fn rounded_integer(value: f64, field: &'static str) -> Result<i32, CodecError> {
    let rounded = finite(value, field)?.round();
    if rounded < i32::MIN as f64 || rounded > i32::MAX as f64 {
        return Err(invalid_request(
            field,
            "rounded value must fit a signed 32-bit integer",
        ));
    }
    Ok(rounded as i32)
}

/// Encodes the recovered `newLocalJob_cmd` command and its `args` object.
pub fn encode_connection_local_file_job(
    job: &ConnectionLocalFileJob,
) -> Result<Vec<u8>, CodecError> {
    let mut args = print_arguments(&job.options, job.gcode_tool_count, &job.material_mappings)?;
    args.insert("jobId".into(), json!(job.job_id.as_str()));
    args.insert("thumbPath".into(), json!(job.thumbnail_path));
    args.insert("fileName".into(), json!(job.file_name));
    encode_document(&json!({"cmd": "newLocalJob_cmd", "args": args}))
}

/// Encodes `newJob_cmd`; each `jobInfo` entry is `[serialNumber, jobId]`.
///
/// This command does not allocate job identifiers or upload the referenced file.
pub fn encode_connection_cloud_file_job(
    job: &ConnectionCloudFileJob,
) -> Result<Vec<u8>, CodecError> {
    if job.targets.is_empty() {
        return Err(invalid_request(
            "targets",
            "at least one target is required",
        ));
    }
    if job.targets.len() > i32::MAX as usize {
        return Err(invalid_request(
            "targets",
            "target count must fit a signed 32-bit integer",
        ));
    }
    if job
        .targets
        .iter()
        .any(|target| target.serial_number.is_empty())
    {
        return Err(invalid_request(
            "targets.serial_number",
            "must not be empty",
        ));
    }
    let mut args = print_arguments(&job.options, job.gcode_tool_count, &job.material_mappings)?;
    args.insert("filename".into(), json!(job.file_name));
    args.insert("fileMd5".into(), json!(job.file_md5));
    args.insert("filepath".into(), json!(job.file_path));
    args.insert("thumbPath".into(), json!(job.thumbnail_path));
    let targets: Vec<Value> = job
        .targets
        .iter()
        .map(|target| json!([target.serial_number, target.job_id.as_str()]))
        .collect();
    encode_document(&json!({"cmd": "newJob_cmd", "jobInfo": targets, "args": args}))
}

fn print_arguments(
    options: &PrintOptions,
    tool_count: u32,
    mappings: &[MaterialMapping],
) -> Result<Map<String, Value>, CodecError> {
    validate_materials(tool_count, mappings)?;
    let mut args = Map::new();
    args.insert("printNow".into(), json!(options.print_now));
    args.insert("leveling".into(), json!(options.leveling_before_print));
    args.insert("flowCalibration".into(), json!(options.flow_calibration));
    args.insert(
        "firstLayerInspection".into(),
        json!(options.first_layer_inspection),
    );
    args.insert("timeLapseVideo".into(), json!(options.time_lapse_video));
    args.insert("useMs".into(), json!(options.use_material_station));
    args.insert("tCount".into(), json!(tool_count));
    args.insert(
        "ms".into(),
        encode_material_mappings(MaterialMappingDialect::Wan, mappings),
    );
    Ok(args)
}

fn validate_materials(tool_count: u32, mappings: &[MaterialMapping]) -> Result<(), CodecError> {
    if tool_count > i32::MAX as u32 {
        return Err(invalid_request(
            "gcode_tool_count",
            "must fit a signed 32-bit integer",
        ));
    }
    if !mappings.is_empty() && mappings.len() != tool_count as usize {
        return Err(invalid_request(
            "material_mappings",
            "a nonempty mapping must contain one entry per G-code tool",
        ));
    }
    Ok(())
}

fn encode_document(document: &Value) -> Result<Vec<u8>, CodecError> {
    let bytes = serde_json::to_vec(document)?;
    if bytes.len() > MAX_DOCUMENT_BYTES {
        return Err(CodecError::DocumentTooLarge {
            actual: bytes.len(),
            limit: MAX_DOCUMENT_BYTES,
        });
    }
    Ok(bytes)
}

fn invalid_request(field: &'static str, reason: &'static str) -> CodecError {
    CodecError::InvalidRequest { field, reason }
}
