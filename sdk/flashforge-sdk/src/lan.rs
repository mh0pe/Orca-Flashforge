//! Typed LAN product, file-list and thumbnail responses.
//!
//! The successful envelopes are transport-specific and require an integer
//! `code` equal to zero. Missing legacy file metadata remains unavailable.

use base64::Engine;
use base64::engine::general_purpose::STANDARD;
use serde::{Deserialize, Serialize};
use serde_json::{Map, Value};

use crate::models::Seconds;
use crate::protocol::{CodecError, MAX_DOCUMENT_BYTES};

/// Product control codes differ from telemetry capability codes: 0 is disabled
/// and 1 is enabled. Future integer values are retained without interpretation.
#[derive(Debug, Clone, Copy, PartialEq, Eq, Serialize, Deserialize)]
#[serde(transparent)]
pub struct ProductControlState(i32);

impl ProductControlState {
    pub const fn from_wire(code: i32) -> Self {
        Self(code)
    }
    pub const fn code(self) -> i32 {
        self.0
    }
    pub const fn enabled(self) -> Option<bool> {
        match self.0 {
            0 => Some(false),
            1 => Some(true),
            _ => None,
        }
    }
}

/// The recovered product response contains control availability, not a printer
/// model name or product identifier.
#[derive(Debug, Clone, PartialEq, Eq, Serialize, Deserialize)]
pub struct LanProduct {
    pub nozzle_temperature_control: ProductControlState,
    pub chamber_temperature_control: ProductControlState,
    pub bed_temperature_control: ProductControlState,
    pub light_control: ProductControlState,
    pub internal_fan_control: ProductControlState,
    pub external_fan_control: ProductControlState,
}

#[derive(Debug, Clone, Copy, PartialEq, Eq, Serialize, Deserialize)]
#[serde(rename_all = "snake_case")]
pub enum GcodeListFormat {
    Legacy,
    Detailed,
}

#[derive(Debug, Clone, PartialEq, Serialize, Deserialize)]
pub struct GcodeTool {
    pub tool_id: i32,
    pub slot_id: i32,
    pub material_name: String,
    pub material_color: String,
    /// Reported grams. The wire key is `filamentWeight`.
    pub filament_weight_grams: f64,
}

#[derive(Debug, Clone, PartialEq, Serialize, Deserialize)]
pub struct LanGcodeFile {
    pub file_name: String,
    /// Unavailable in the legacy string-only list.
    pub printing_time: Option<Seconds>,
    pub total_filament_weight_grams: Option<f64>,
    pub uses_material_station: Option<bool>,
    pub tool_count: Option<u32>,
    /// An absent/null array remains unavailable, even with a reported count.
    pub tools: Option<Vec<GcodeTool>>,
}

#[derive(Debug, Clone, PartialEq, Serialize, Deserialize)]
pub struct LanGcodeList {
    pub format: GcodeListFormat,
    pub files: Vec<LanGcodeFile>,
}

/// Opaque bytes decoded from `imageData`. Image format and dimensions are not
/// inferred. The JSON document limit bounds the Base64 input and decoded data.
#[derive(Debug, Clone, PartialEq, Eq, Serialize, Deserialize)]
pub struct LanThumbnail {
    pub image_bytes: Vec<u8>,
}

impl LanThumbnail {
    /// Canonical standard Base64, suitable for JSON bridges without expanding
    /// each byte into an integer array.
    pub fn image_data_base64(&self) -> String {
        STANDARD.encode(&self.image_bytes)
    }
}

pub fn decode_product_response(input: &[u8]) -> Result<LanProduct, CodecError> {
    let document = parse_document(input)?;
    let root = success_root(&document)?;
    let product = object(required(root, "product", "$")?, "$.product")?;
    let state = |key| required_i32(product, key, "$.product").map(ProductControlState::from_wire);
    Ok(LanProduct {
        nozzle_temperature_control: state("nozzleTempCtrlState")?,
        chamber_temperature_control: state("chamberTempCtrlState")?,
        bed_temperature_control: state("platformTempCtrlState")?,
        light_control: state("lightCtrlState")?,
        internal_fan_control: state("internalFanCtrlState")?,
        external_fan_control: state("externalFanCtrlState")?,
    })
}

pub fn decode_gcode_list_response(input: &[u8]) -> Result<LanGcodeList, CodecError> {
    let document = parse_document(input)?;
    let root = success_root(&document)?;
    // Presence selects the new contract. A present null or invalid value must
    // not silently switch to an older list in the same response.
    if let Some(value) = root.get("gcodeListDetail") {
        let entries = array(value, "$.gcodeListDetail")?;
        let files = entries
            .iter()
            .enumerate()
            .map(|(index, value)| detailed_file(value, index))
            .collect::<Result<Vec<_>, _>>()?;
        Ok(LanGcodeList {
            format: GcodeListFormat::Detailed,
            files,
        })
    } else {
        let entries = array(required(root, "gcodeList", "$")?, "$.gcodeList")?;
        let files = entries
            .iter()
            .enumerate()
            .map(|(index, value)| {
                let file_name = value
                    .as_str()
                    .ok_or_else(|| invalid(&format!("$.gcodeList[{index}]"), "a string"))?;
                Ok(LanGcodeFile {
                    file_name: file_name.to_owned(),
                    printing_time: None,
                    total_filament_weight_grams: None,
                    uses_material_station: None,
                    tool_count: None,
                    tools: None,
                })
            })
            .collect::<Result<Vec<_>, CodecError>>()?;
        Ok(LanGcodeList {
            format: GcodeListFormat::Legacy,
            files,
        })
    }
}

pub fn decode_thumbnail_response(input: &[u8]) -> Result<LanThumbnail, CodecError> {
    let document = parse_document(input)?;
    let root = success_root(&document)?;
    let encoded = required_string(root, "imageData", "$")?;
    let image_bytes = STANDARD
        .decode(encoded.as_bytes())
        .map_err(|_| invalid("$.imageData", "canonical standard Base64"))?;
    if STANDARD.encode(&image_bytes) != encoded {
        return Err(invalid("$.imageData", "canonical standard Base64"));
    }
    Ok(LanThumbnail { image_bytes })
}

fn detailed_file(value: &Value, index: usize) -> Result<LanGcodeFile, CodecError> {
    let path = format!("$.gcodeListDetail[{index}]");
    let data = object(value, &path)?;
    let count = required_i32(data, "gcodeToolCnt", &path)?;
    let count = u32::try_from(count)
        .map_err(|_| invalid(&format!("{path}.gcodeToolCnt"), "a nonnegative count"))?;
    let tools = data
        .get("gcodeToolDatas")
        .filter(|value| !value.is_null())
        .map(|value| {
            let tool_path = format!("{path}.gcodeToolDatas");
            let entries = array(value, &tool_path)?;
            if entries.len() != count as usize {
                return Err(invalid(&tool_path, "an array matching gcodeToolCnt"));
            }
            entries
                .iter()
                .enumerate()
                .map(|(index, value)| {
                    let path = format!("{tool_path}[{index}]");
                    let data = object(value, &path)?;
                    Ok(GcodeTool {
                        tool_id: required_i32(data, "toolId", &path)?,
                        slot_id: required_i32(data, "slotId", &path)?,
                        material_name: required_string(data, "materialName", &path)?,
                        material_color: required_string(data, "materialColor", &path)?,
                        filament_weight_grams: required_nonnegative(data, "filamentWeight", &path)?,
                    })
                })
                .collect::<Result<Vec<_>, CodecError>>()
        })
        .transpose()?;
    let field = format!("{path}.printingTime");
    let duration = Seconds::new(required_nonnegative(data, "printingTime", &path)?)
        .map_err(|source| CodecError::Validation { field, source })?;
    let uses_material_station = required(data, "useMatlStation", &path)?
        .as_bool()
        .ok_or_else(|| invalid(&format!("{path}.useMatlStation"), "a boolean"))?;
    Ok(LanGcodeFile {
        file_name: required_string(data, "gcodeFileName", &path)?,
        printing_time: Some(duration),
        total_filament_weight_grams: Some(required_nonnegative(
            data,
            "totalFilamentWeight",
            &path,
        )?),
        uses_material_station: Some(uses_material_station),
        tool_count: Some(count),
        tools,
    })
}

fn success_root(document: &Value) -> Result<&Map<String, Value>, CodecError> {
    let root = object(document, "$")?;
    let code = required(root, "code", "$")?
        .as_i64()
        .ok_or_else(|| invalid("$.code", "an integer"))?;
    if code != 0 {
        return Err(CodecError::RemoteFailure { code });
    }
    Ok(root)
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

fn required_string(
    data: &Map<String, Value>,
    key: &str,
    parent: &str,
) -> Result<String, CodecError> {
    required(data, key, parent)?
        .as_str()
        .map(str::to_owned)
        .ok_or_else(|| invalid(&format!("{parent}.{key}"), "a string"))
}

fn required_i32(data: &Map<String, Value>, key: &str, parent: &str) -> Result<i32, CodecError> {
    required(data, key, parent)?
        .as_i64()
        .and_then(|value| i32::try_from(value).ok())
        .ok_or_else(|| invalid(&format!("{parent}.{key}"), "a signed 32-bit integer"))
}

fn required_nonnegative(
    data: &Map<String, Value>,
    key: &str,
    parent: &str,
) -> Result<f64, CodecError> {
    required(data, key, parent)?
        .as_f64()
        .filter(|value| value.is_finite() && *value >= 0.0)
        .ok_or_else(|| invalid(&format!("{parent}.{key}"), "a nonnegative finite number"))
}

fn array<'a>(value: &'a Value, field: &str) -> Result<&'a Vec<Value>, CodecError> {
    value.as_array().ok_or_else(|| invalid(field, "an array"))
}

fn object<'a>(value: &'a Value, field: &str) -> Result<&'a Map<String, Value>, CodecError> {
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
