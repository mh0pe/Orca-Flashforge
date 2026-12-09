//! Extended printer telemetry with transport-specific field spellings.
//!
//! Absent or null fields stay unavailable. Unknown capability and state codes
//! are retained. Reported array lengths are checked when both the count and
//! array are present. No missing slot or nozzle data is synthesized.

use serde::{Deserialize, Serialize};
use serde_json::{Map, Value};

use crate::models::{Celsius, DeviceSnapshot, Fraction};
use crate::protocol::{CodecError, DeviceDetailDialect, MAX_DOCUMENT_BYTES, decode_device_detail};

/// A reported capability code: 1 enabled, 2 disabled, 0 unspecified.
/// Other integer values remain available for newer device firmware.
#[derive(Debug, Clone, Copy, PartialEq, Eq, Serialize, Deserialize)]
#[serde(transparent)]
pub struct CapabilityState(i32);

impl CapabilityState {
    pub fn from_wire(code: i32) -> Self {
        Self(code)
    }
    pub fn code(self) -> i32 {
        self.0
    }
    pub fn enabled(self) -> Option<bool> {
        match self.0 {
            1 => Some(true),
            2 => Some(false),
            _ => None,
        }
    }
}

#[derive(Debug, Default, Clone, PartialEq, Serialize, Deserialize)]
#[serde(default)]
pub struct DeviceCapabilities {
    pub lidar: Option<CapabilityState>,
    pub camera: Option<CapabilityState>,
    pub move_control: Option<CapabilityState>,
    pub extrude_control: Option<CapabilityState>,
}

#[derive(Debug, Default, Clone, PartialEq, Serialize, Deserialize)]
#[serde(default)]
pub struct NozzleTelemetry {
    pub declared_count: Option<u32>,
    /// 0 independent, 1 non-independent; unknown integers are retained.
    pub style_code: Option<i32>,
    pub model: Option<String>,
    pub temperatures: Option<Vec<Celsius>>,
    pub target_temperatures: Option<Vec<Celsius>>,
}

#[derive(Debug, Default, Clone, PartialEq, Serialize, Deserialize)]
#[serde(default)]
pub struct MaterialSlotTelemetry {
    pub slot_id: Option<i32>,
    pub has_filament: Option<bool>,
    pub material_name: Option<String>,
    pub material_color: Option<String>,
}

#[derive(Debug, Default, Clone, PartialEq, Serialize, Deserialize)]
#[serde(default)]
pub struct MaterialStationTelemetry {
    pub declared_slot_count: Option<u32>,
    pub current_slot: Option<i32>,
    pub current_load_slot: Option<i32>,
    /// Reported action code; see the evidence document for known values.
    pub state_action: Option<i32>,
    pub state_step: Option<i32>,
    pub slots: Option<Vec<MaterialSlotTelemetry>>,
}

#[derive(Debug, Default, Clone, PartialEq, Serialize, Deserialize)]
#[serde(default)]
pub struct IndependentMaterialTelemetry {
    pub state_action: Option<i32>,
    pub state_step: Option<i32>,
    pub material_name: Option<String>,
    pub material_color: Option<String>,
}

/// Coordinates can be negative; these are reported millimeters, not lengths.
#[derive(Debug, Clone, Copy, PartialEq, Serialize, Deserialize)]
pub struct AxisPosition {
    pub x_mm: f64,
    pub y_mm: f64,
    pub z_mm: f64,
}

#[derive(Debug, Default, Clone, PartialEq, Serialize, Deserialize)]
#[serde(default)]
pub struct DeviceTelemetry {
    pub snapshot: DeviceSnapshot,
    pub capabilities: DeviceCapabilities,
    pub nozzles: NozzleTelemetry,
    pub material_station: Option<MaterialStationTelemetry>,
    pub independent_material: Option<IndependentMaterialTelemetry>,
    pub coordinate: Option<AxisPosition>,
    pub has_right_filament: Option<bool>,
    pub has_left_filament: Option<bool>,
    pub has_material_station: Option<bool>,
    /// The reported URL is retained verbatim, with its format hint separately.
    pub camera_stream_url: Option<String>,
    /// A reported format hint. No cached hint is invented and the URL is not rewritten.
    pub camera_live_format: Option<String>,
    pub current_print_speed_mm_per_second: Option<f64>,
    /// A speed multiplier in percent. Values greater than 100 are permitted.
    pub print_speed_percent: Option<f64>,
    /// Wire percentages are explicitly converted to fractions in [0, 1].
    pub cooling_fan: Option<Fraction>,
    pub cooling_left_fan: Option<Fraction>,
    pub chamber_fan: Option<Fraction>,
    pub internal_fan_status: Option<String>,
    pub external_fan_status: Option<String>,
    pub clear_fan_status: Option<String>,
    pub door_status: Option<String>,
    pub light_status: Option<String>,
    pub error_code: Option<String>,
}

/// Decodes the inner detail object in the selected transport dialect.
pub fn decode_extended_device_detail(
    dialect: DeviceDetailDialect,
    input: &[u8],
) -> Result<DeviceTelemetry, CodecError> {
    let document = parse_document(input)?;
    let object = as_object(&document, "$")?;
    let snapshot = decode_device_detail(dialect, input)?;
    decode_extensions(dialect, object, snapshot)
}

/// Decodes the proven connection status envelope at `payload.data`.
pub fn decode_extended_connection_status_event(
    input: &[u8],
) -> Result<DeviceTelemetry, CodecError> {
    let document = parse_document(input)?;
    let root = as_object(&document, "$")?;
    let payload = required(root, "payload", "$")?;
    let payload = as_object(payload, "$.payload")?;
    let detail = required(payload, "data", "$.payload")?;
    let detail_object = as_object(detail, "$.payload.data")?;
    let encoded = serde_json::to_vec(detail)?;
    let mut result = decode_extended_device_detail(DeviceDetailDialect::Connection, &encoded)?;
    if !detail_object.contains_key("liveFormat") {
        result.camera_live_format = optional_string(payload, "liveFormat", "$.payload")?;
    }
    Ok(result)
}

/// Decodes the LAN HTTP code-zero envelope with its top-level `detail` object.
pub fn decode_lan_detail_response(input: &[u8]) -> Result<DeviceTelemetry, CodecError> {
    let document = parse_document(input)?;
    let root = as_object(&document, "$")?;
    let code = required(root, "code", "$")?
        .as_i64()
        .ok_or_else(|| invalid("$.code", "an integer"))?;
    if code != 0 {
        return Err(CodecError::RemoteFailure { code });
    }
    let detail = required(root, "detail", "$")?;
    as_object(detail, "$.detail")?;
    decode_extended_device_detail(DeviceDetailDialect::LanHttp, &serde_json::to_vec(detail)?)
}

fn decode_extensions(
    dialect: DeviceDetailDialect,
    object: &Map<String, Value>,
    snapshot: DeviceSnapshot,
) -> Result<DeviceTelemetry, CodecError> {
    let lan = dialect == DeviceDetailDialect::LanHttp;
    let key = |lan_key: &'static str, wan_key: &'static str| if lan { lan_key } else { wan_key };
    let count_key = key("nozzleCnt", "nozzleCount");
    let count = optional_count(object, count_key, "$")?;
    let temperatures = optional_temperatures(object, "nozzleTemps")?;
    let targets = optional_temperatures(object, "nozzleTargetTemps")?;
    check_count(count, temperatures.as_deref(), "$.nozzleTemps")?;
    check_count(count, targets.as_deref(), "$.nozzleTargetTemps")?;
    Ok(DeviceTelemetry {
        snapshot,
        capabilities: DeviceCapabilities {
            lidar: capability(object, "lidar")?,
            camera: capability(object, "camera")?,
            move_control: capability(object, "moveCtrl")?,
            extrude_control: capability(object, "extrudeCtrl")?,
        },
        nozzles: NozzleTelemetry {
            declared_count: count,
            style_code: optional_i32(object, "nozzleStyle", "$")?,
            model: optional_string(object, "nozzleModel", "$")?,
            temperatures,
            target_temperatures: targets,
        },
        material_station: parse_material_station(object)?,
        independent_material: parse_independent_material(object)?,
        coordinate: coordinate(object)?,
        has_right_filament: optional_bool(object, "hasRightFilament", "$")?,
        has_left_filament: optional_bool(object, key("hasLeftFilament", "hasLeftFilement"), "$")?,
        has_material_station: optional_bool(object, key("hasMatlStation", "hasMs"), "$")?,
        camera_stream_url: optional_string(object, key("cameraStreamUrl", "hlsStream"), "$")?,
        camera_live_format: optional_string(object, "liveFormat", "$")?,
        current_print_speed_mm_per_second: optional_nonnegative(
            object,
            key("currentPrintSpeed", "currentSpeed"),
        )?,
        print_speed_percent: optional_nonnegative(
            object,
            key("printSpeedAdjust", "entiretySpeed"),
        )?,
        cooling_fan: optional_percent(object, key("coolingFanSpeed", "coolingFan"))?,
        cooling_left_fan: optional_percent(object, key("coolingFanLeftSpeed", "coolingLeftFan"))?,
        chamber_fan: optional_percent(object, key("chamberFanSpeed", "chamberFan"))?,
        internal_fan_status: optional_string(object, key("internalFanStatus", "internal"), "$")?,
        external_fan_status: optional_string(object, key("externalFanStatus", "external"), "$")?,
        clear_fan_status: optional_string(object, key("clearFanStatus", "clearFan"), "$")?,
        door_status: optional_string(object, key("doorStatus", "door"), "$")?,
        light_status: optional_string(object, key("lightStatus", "light"), "$")?,
        error_code: optional_string(object, "errorCode", "$")?,
    })
}

fn parse_material_station(
    object: &Map<String, Value>,
) -> Result<Option<MaterialStationTelemetry>, CodecError> {
    let Some(value) = optional(object, "matlStationInfo") else {
        return Ok(None);
    };
    let path = "$.matlStationInfo";
    let station = as_object(value, path)?;
    let count = optional_count(station, "slotCnt", path)?;
    let slots = optional(station, "slotInfos")
        .map(|value| {
            let array = value
                .as_array()
                .ok_or_else(|| invalid("$.matlStationInfo.slotInfos", "an array"))?;
            array
                .iter()
                .enumerate()
                .map(|(index, value)| {
                    let path = format!("$.matlStationInfo.slotInfos[{index}]");
                    let slot = as_object(value, &path)?;
                    Ok(MaterialSlotTelemetry {
                        slot_id: optional_i32(slot, "slotId", &path)?,
                        has_filament: optional_bool(slot, "hasFilament", &path)?,
                        material_name: optional_string(slot, "materialName", &path)?,
                        material_color: optional_string(slot, "materialColor", &path)?,
                    })
                })
                .collect::<Result<Vec<_>, CodecError>>()
        })
        .transpose()?;
    check_count(count, slots.as_deref(), "$.matlStationInfo.slotInfos")?;
    Ok(Some(MaterialStationTelemetry {
        declared_slot_count: count,
        current_slot: optional_i32(station, "currentSlot", path)?,
        current_load_slot: optional_i32(station, "currentLoadSlot", path)?,
        state_action: optional_i32(station, "stateAction", path)?,
        state_step: optional_i32(station, "stateStep", path)?,
        slots,
    }))
}

fn parse_independent_material(
    object: &Map<String, Value>,
) -> Result<Option<IndependentMaterialTelemetry>, CodecError> {
    let Some(value) = optional(object, "indepMatlInfo") else {
        return Ok(None);
    };
    let path = "$.indepMatlInfo";
    let material = as_object(value, path)?;
    Ok(Some(IndependentMaterialTelemetry {
        state_action: optional_i32(material, "stateAction", path)?,
        state_step: optional_i32(material, "stateStep", path)?,
        material_name: optional_string(material, "materialName", path)?,
        material_color: optional_string(material, "materialColor", path)?,
    }))
}

fn coordinate(object: &Map<String, Value>) -> Result<Option<AxisPosition>, CodecError> {
    let Some(value) = optional(object, "coordinate") else {
        return Ok(None);
    };
    let array = value
        .as_array()
        .filter(|array| array.len() == 3)
        .ok_or_else(|| {
            invalid(
                "$.coordinate",
                "an array of three finite millimeter coordinates",
            )
        })?;
    let mut coordinates = [0.0; 3];
    for (index, value) in array.iter().enumerate() {
        coordinates[index] = finite_number(value, &format!("$.coordinate[{index}]"))?;
    }
    Ok(Some(AxisPosition {
        x_mm: coordinates[0],
        y_mm: coordinates[1],
        z_mm: coordinates[2],
    }))
}

fn capability(
    object: &Map<String, Value>,
    key: &str,
) -> Result<Option<CapabilityState>, CodecError> {
    Ok(optional_i32(object, key, "$")?.map(CapabilityState::from_wire))
}

fn optional_temperatures(
    object: &Map<String, Value>,
    key: &str,
) -> Result<Option<Vec<Celsius>>, CodecError> {
    optional(object, key)
        .map(|value| {
            let path = format!("$.{key}");
            let values = value.as_array().ok_or_else(|| invalid(&path, "an array"))?;
            values
                .iter()
                .enumerate()
                .map(|(index, value)| {
                    let field = format!("{path}[{index}]");
                    Celsius::new(finite_number(value, &field)?)
                        .map_err(|source| CodecError::Validation { field, source })
                })
                .collect()
        })
        .transpose()
}

fn check_count<T>(count: Option<u32>, entries: Option<&[T]>, path: &str) -> Result<(), CodecError> {
    if let (Some(count), Some(entries)) = (count, entries) {
        if entries.len() != count as usize {
            return Err(invalid(path, "an array matching its reported count"));
        }
    }
    Ok(())
}

fn optional_nonnegative(object: &Map<String, Value>, key: &str) -> Result<Option<f64>, CodecError> {
    optional(object, key)
        .map(|value| {
            let path = format!("$.{key}");
            let number = finite_number(value, &path)?;
            if number < 0.0 {
                return Err(invalid(&path, "a nonnegative finite number"));
            }
            Ok(number)
        })
        .transpose()
}

fn optional_percent(
    object: &Map<String, Value>,
    key: &str,
) -> Result<Option<Fraction>, CodecError> {
    optional(object, key)
        .map(|value| {
            let field = format!("$.{key}");
            Fraction::from_percent(finite_number(value, &field)?)
                .map_err(|source| CodecError::Validation { field, source })
        })
        .transpose()
}

fn optional_i32(
    object: &Map<String, Value>,
    key: &str,
    parent: &str,
) -> Result<Option<i32>, CodecError> {
    optional(object, key)
        .map(|value| {
            value
                .as_i64()
                .and_then(|number| i32::try_from(number).ok())
                .ok_or_else(|| invalid(&format!("{parent}.{key}"), "a signed 32-bit integer"))
        })
        .transpose()
}

fn optional_count(
    object: &Map<String, Value>,
    key: &str,
    parent: &str,
) -> Result<Option<u32>, CodecError> {
    optional_i32(object, key, parent)?
        .map(|number| {
            u32::try_from(number)
                .map_err(|_| invalid(&format!("{parent}.{key}"), "a nonnegative count"))
        })
        .transpose()
}

fn optional_bool(
    object: &Map<String, Value>,
    key: &str,
    parent: &str,
) -> Result<Option<bool>, CodecError> {
    optional(object, key)
        .map(|value| {
            value
                .as_bool()
                .ok_or_else(|| invalid(&format!("{parent}.{key}"), "a boolean"))
        })
        .transpose()
}

fn optional_string(
    object: &Map<String, Value>,
    key: &str,
    parent: &str,
) -> Result<Option<String>, CodecError> {
    optional(object, key)
        .map(|value| {
            value
                .as_str()
                .map(str::to_owned)
                .ok_or_else(|| invalid(&format!("{parent}.{key}"), "a string"))
        })
        .transpose()
}

fn optional<'a>(object: &'a Map<String, Value>, key: &str) -> Option<&'a Value> {
    object.get(key).filter(|value| !value.is_null())
}

fn finite_number(value: &Value, path: &str) -> Result<f64, CodecError> {
    value
        .as_f64()
        .filter(|number| number.is_finite())
        .ok_or_else(|| invalid(path, "a finite number"))
}

fn required<'a>(
    object: &'a Map<String, Value>,
    key: &str,
    parent: &str,
) -> Result<&'a Value, CodecError> {
    object.get(key).ok_or_else(|| CodecError::MissingField {
        field: format!("{parent}.{key}"),
    })
}

fn as_object<'a>(value: &'a Value, field: &str) -> Result<&'a Map<String, Value>, CodecError> {
    value.as_object().ok_or_else(|| CodecError::ExpectedObject {
        field: field.into(),
    })
}

fn parse_document(input: &[u8]) -> Result<Value, CodecError> {
    if input.len() > MAX_DOCUMENT_BYTES {
        return Err(CodecError::DocumentTooLarge {
            actual: input.len(),
            limit: MAX_DOCUMENT_BYTES,
        });
    }
    Ok(serde_json::from_slice(input)?)
}

fn invalid(field: &str, expected: &'static str) -> CodecError {
    CodecError::InvalidField {
        field: field.into(),
        expected,
    }
}
