//! Extended printer telemetry with transport-specific field spellings.
//!
//! Absent or null fields stay unavailable. Unknown capability and state codes
//! are retained. Reported array lengths are checked when both the count and
//! array are present. No missing slot or nozzle data is synthesized.

use serde::{Deserialize, Serialize};
use serde_json::{Map, Value};

use crate::models::{Celsius, DeviceSnapshot, Fraction, Millimeters, Minutes};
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
    /// Integer on LAN; hexadecimal string on connection events. Cloud HTTP
    /// carries this outside `detail`, so use `decode_cloud_device_entry` there.
    pub product_id: Option<i32>,
    /// Reported build dimensions, kept as the original opaque string.
    pub measure: Option<String>,
    pub mac_address: Option<String>,
    /// Device-reported address metadata, not an authenticated device identity.
    pub reported_ip_address: Option<String>,
    pub location: Option<String>,
    pub print_file_name: Option<String>,
    pub print_file_thumbnail_url: Option<String>,
    pub print_layer: Option<u32>,
    pub target_print_layer: Option<u32>,
    pub fill_fraction: Option<Fraction>,
    /// A signed millimeter offset, not a nonnegative length.
    pub z_axis_compensation_mm: Option<f64>,
    pub right_filament_type: Option<String>,
    pub left_filament_type: Option<String>,
    pub estimated_right_length: Option<Millimeters>,
    pub estimated_left_length: Option<Millimeters>,
    /// LAN's reported scalar. The desktop displays it as grams; the public
    /// header has a conflicting `mm` comment. No conversion is performed.
    pub estimated_right_weight: Option<f64>,
    /// LAN's reported scalar. The retained sources do not establish its unit
    /// consistently, so the SDK preserves the value without unit conversion.
    pub estimated_left_weight: Option<f64>,
    /// Cloud/connection `modelWeight`, displayed as grams by the desktop.
    /// Kept separate from right/left estimates instead of assigning a nozzle.
    pub model_weight: Option<f64>,
    pub auto_shutdown_status: Option<String>,
    pub auto_shutdown_after: Option<Minutes>,
    /// Reported finite scalar. No TVOC unit or alarm threshold is inferred.
    pub tvoc: Option<f64>,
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

/// Decodes one cloud device entry: `{ "pid": "hex", "detail": {...} }`.
/// This is the observed input to the cloud device-detail parser, not an HTTP
/// success envelope. The caller must validate the enclosing response first.
pub fn decode_cloud_device_entry(input: &[u8]) -> Result<DeviceTelemetry, CodecError> {
    let document = parse_document(input)?;
    let root = as_object(&document, "$")?;
    let product_id = hex_product_id(required(root, "pid", "$")?, "$.pid")?;
    let detail = required(root, "detail", "$")?;
    as_object(detail, "$.detail")?;
    let mut telemetry = decode_extended_device_detail(
        DeviceDetailDialect::CloudHttp,
        &serde_json::to_vec(detail)?,
    )?;
    telemetry.product_id = Some(product_id);
    Ok(telemetry)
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
        product_id: match dialect {
            DeviceDetailDialect::LanHttp => optional_i32(object, "pid", "$")?,
            DeviceDetailDialect::Connection => optional(object, "pid")
                .map(|value| hex_product_id(value, "$.pid"))
                .transpose()?,
            DeviceDetailDialect::CloudHttp => None,
        },
        measure: optional_string(object, "measure", "$")?,
        mac_address: optional_string(object, key("macAddr", "mac"), "$")?,
        reported_ip_address: optional_string(object, key("ipAddr", "ipAddress"), "$")?,
        location: optional_string(object, "location", "$")?,
        print_file_name: optional_string(object, key("printFileName", "fileName"), "$")?,
        print_file_thumbnail_url: optional_string(
            object,
            key("printFileThumbUrl", "thumbnailPath"),
            "$",
        )?,
        print_layer: optional_count(object, "printLayer", "$")?,
        target_print_layer: optional_count(object, key("targetPrintLayer", "targetLayer"), "$")?,
        fill_fraction: optional_percent(object, key("fillAmount", "fillingAmount"))?,
        z_axis_compensation_mm: optional_finite(object, "zAxisCompensation")?,
        right_filament_type: optional_string(object, "rightFilamentType", "$")?,
        left_filament_type: optional_string(
            object,
            if dialect == DeviceDetailDialect::CloudHttp {
                "LeftFilamentType"
            } else {
                "leftFilamentType"
            },
            "$",
        )?,
        estimated_right_length: optional_millimeters(
            object,
            key("estimatedRightLen", "estimateLengthRight"),
        )?,
        estimated_left_length: optional_millimeters(
            object,
            key("estimatedLeftLen", "estimateLengthLeft"),
        )?,
        estimated_right_weight: if lan {
            optional_nonnegative(object, "estimatedRightWeight")?
        } else {
            None
        },
        estimated_left_weight: if lan {
            optional_nonnegative(object, "estimatedLeftWeight")?
        } else {
            None
        },
        model_weight: if lan {
            None
        } else {
            optional_nonnegative(object, "modelWeight")?
        },
        auto_shutdown_status: optional_string(object, key("autoShutdown", "delayClose"), "$")?,
        auto_shutdown_after: optional_minutes(object, key("autoShutdownTime", "delayTime"))?,
        tvoc: optional_finite(object, "tvoc")?,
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

fn optional_finite(object: &Map<String, Value>, key: &str) -> Result<Option<f64>, CodecError> {
    optional(object, key)
        .map(|value| finite_number(value, &format!("$.{key}")))
        .transpose()
}

fn optional_millimeters(
    object: &Map<String, Value>,
    key: &str,
) -> Result<Option<Millimeters>, CodecError> {
    optional_finite(object, key)?
        .map(|number| {
            Millimeters::new(number).map_err(|source| CodecError::Validation {
                field: format!("$.{key}"),
                source,
            })
        })
        .transpose()
}

fn optional_minutes(object: &Map<String, Value>, key: &str) -> Result<Option<Minutes>, CodecError> {
    optional_finite(object, key)?
        .map(|number| {
            Minutes::new(number).map_err(|source| CodecError::Validation {
                field: format!("$.{key}"),
                source,
            })
        })
        .transpose()
}

fn hex_product_id(value: &Value, path: &str) -> Result<i32, CodecError> {
    let text = value
        .as_str()
        .ok_or_else(|| invalid(path, "a hexadecimal product ID string"))?;
    let digits = text
        .strip_prefix("0x")
        .or_else(|| text.strip_prefix("0X"))
        .unwrap_or(text);
    if digits.is_empty() || !digits.bytes().all(|byte| byte.is_ascii_hexdigit()) {
        return Err(invalid(
            path,
            "a complete nonnegative hexadecimal product ID",
        ));
    }
    i32::from_str_radix(digits, 16).map_err(|_| {
        invalid(
            path,
            "a hexadecimal product ID fitting a signed 32-bit integer",
        )
    })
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
