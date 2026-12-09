//! Preset service codecs for the pinned desktop artifact's query/push/delete
//! dialect. The public header's newer add/update optimistic timestamp contract
//! is a different, unverified wire dialect and is not silently substituted.

use serde::{Deserialize, Serialize};
use serde_json::{Map, Value, json};
use std::collections::BTreeMap;

use crate::cloud::{
    CloudMethod, CloudRequest, CloudSession, invalid, object, optional, parse_document, required,
};
use crate::cloud_services::{check_size, nonempty, service_request};
use crate::protocol::CodecError;

const METADATA: &[&str] = &[
    "setting_id",
    "updated_time",
    "user_id",
    "name",
    "type",
    "base_id",
    "baseId",
    "inherits",
    "deleted",
];

#[derive(Debug, Clone, PartialEq, Eq, Serialize, Deserialize)]
pub struct PresetPushRequest {
    pub setting_id: String,
    pub name: String,
    pub preset_type: String,
    pub base_id: String,
    pub inherits: String,
    /// Configuration values only. Metadata belongs in the typed fields above.
    pub values: BTreeMap<String, String>,
}

impl PresetPushRequest {
    /// Convert Orca's flattened string map to the observed push body. This
    /// dialect does not send updated_time or perform optimistic concurrency.
    pub fn from_orca_values(
        setting_id: &str,
        name: &str,
        values: &BTreeMap<String, String>,
    ) -> Result<Self, CodecError> {
        nonempty(setting_id, "setting_id")?;
        let preset_type = values
            .get("type")
            .filter(|v| !v.is_empty())
            .ok_or(CodecError::InvalidRequest {
                field: "type",
                reason: "must be present and nonempty",
            })?
            .clone();
        let base_id = values
            .get("base_id")
            .filter(|v| !v.is_empty())
            .or_else(|| values.get("baseId"))
            .cloned()
            .unwrap_or_default();
        let request = Self {
            setting_id: setting_id.into(),
            name: name.into(),
            preset_type,
            base_id,
            inherits: values.get("inherits").cloned().unwrap_or_default(),
            values: values
                .iter()
                .filter(|(key, _)| !METADATA.contains(&key.as_str()))
                .map(|(key, value)| (key.clone(), value.clone()))
                .collect(),
        };
        check_size(&request)?;
        Ok(request)
    }
}

#[derive(Debug, Clone, PartialEq, Eq, Serialize, Deserialize)]
pub struct PresetTimestamp {
    pub reported: String,
    pub unix_epoch_milliseconds: i64,
}

#[derive(Debug, Clone, PartialEq, Eq, Serialize, Deserialize)]
pub struct PresetRecord {
    pub setting_id: String,
    pub user_id: Option<String>,
    pub name: Option<String>,
    pub preset_type: Option<String>,
    pub base_id: Option<String>,
    pub inherits: Option<String>,
    pub updated_time: Option<PresetTimestamp>,
    pub deleted: Option<bool>,
    pub values: Option<BTreeMap<String, String>>,
}

impl PresetRecord {
    /// Flatten reported values for an Orca host. Missing metadata remains absent;
    /// the vendor's fallback preset type "print" is not invented for missing data.
    pub fn orca_values(&self) -> BTreeMap<String, String> {
        let mut result = self.values.clone().unwrap_or_default();
        // Do not let opaque configuration entries impersonate missing metadata.
        result.retain(|key, _| !METADATA.contains(&key.as_str()));
        result.insert("setting_id".into(), self.setting_id.clone());
        for (key, value) in [
            ("user_id", &self.user_id),
            ("name", &self.name),
            ("type", &self.preset_type),
            ("base_id", &self.base_id),
            ("inherits", &self.inherits),
        ] {
            if let Some(value) = value {
                result.insert(key.into(), value.clone());
            }
        }
        if let Some(time) = &self.updated_time {
            result.insert(
                "updated_time".into(),
                time.unix_epoch_milliseconds.to_string(),
            );
        }
        if let Some(deleted) = self.deleted {
            result.insert("deleted".into(), deleted.to_string());
        }
        result
    }
}

#[derive(Debug, Clone, PartialEq, Eq, Serialize, Deserialize)]
pub struct PresetWriteResult {
    pub setting_id: String,
    pub base_id: Option<String>,
    pub inherits: Option<String>,
    pub updated_time: PresetTimestamp,
}

#[derive(Debug, Clone, PartialEq, Eq, Serialize, Deserialize)]
#[serde(tag = "outcome", rename_all = "snake_case")]
pub enum PresetDeleteOutcome {
    Deleted { setting_id: String },
    AlreadyAbsent { setting_id: String },
}

pub fn build_preset_query_request(session: &CloudSession) -> Result<CloudRequest, CodecError> {
    service_request(
        session,
        CloudMethod::Get,
        "/api/v3/model/preset-setting/user-preset/query".into(),
        None,
    )
}

/// Both create and update use this push route in the pinned binary. This
/// request makes no compare-and-swap or server-side conflict-checking promise.
pub fn build_preset_push_request(
    session: &CloudSession,
    input: &PresetPushRequest,
) -> Result<CloudRequest, CodecError> {
    nonempty(&input.setting_id, "setting_id")?;
    nonempty(&input.preset_type, "preset_type")?;
    if input
        .values
        .keys()
        .any(|key| METADATA.contains(&key.as_str()))
    {
        return Err(CodecError::InvalidRequest {
            field: "values",
            reason: "must contain configuration values only; use the typed metadata fields",
        });
    }
    service_request(
        session,
        CloudMethod::Post,
        "/api/v3/model/preset-setting/user-preset/push".into(),
        Some(json!({
            "settingId":input.setting_id,"type":input.preset_type,"name":input.name,
            "baseId":input.base_id,"inherits":input.inherits,"values":input.values})),
    )
}

pub fn build_preset_delete_request(
    session: &CloudSession,
    setting_id: &str,
) -> Result<CloudRequest, CodecError> {
    nonempty(setting_id, "setting_id")?;
    service_request(
        session,
        CloudMethod::Post,
        "/api/v3/model/preset-setting/user-preset/delete".into(),
        Some(json!({"settingId":setting_id})),
    )
}

/// Retain tombstones and missing metadata so the host can make explicit cache
/// decisions. No disk cache or preset file is modified by this codec.
pub fn decode_preset_query_response(input: &[u8]) -> Result<Vec<PresetRecord>, CodecError> {
    let document = parse_document(input)?;
    let data = envelope(&document)?;
    let settings = required(data, "settings", "$.data")?
        .as_array()
        .ok_or_else(|| invalid("$.data.settings", "an array"))?;
    settings
        .iter()
        .enumerate()
        .map(|(index, value)| {
            let path = format!("$.data.settings[{index}]");
            let data = object(value, &path)?;
            let setting_id = scalar(data, "settingId", &path)?
                .filter(|v| !v.is_empty())
                .ok_or_else(|| {
                    invalid(&format!("{path}.settingId"), "a nonempty string or integer")
                })?;
            let values = optional(data, "values")
                .map(|value| {
                    object(value, &format!("{path}.values"))?
                        .iter()
                        .map(|(key, value)| {
                            Ok((
                                key.clone(),
                                match value {
                                    Value::String(v) => v.clone(),
                                    _ => serde_json::to_string(value)?,
                                },
                            ))
                        })
                        .collect::<Result<BTreeMap<String, String>, CodecError>>()
                })
                .transpose()?;
            Ok(PresetRecord {
                setting_id,
                user_id: scalar(data, "userId", &path)?,
                name: scalar(data, "name", &path)?,
                preset_type: scalar(data, "type", &path)?,
                base_id: scalar(data, "baseId", &path)?,
                inherits: scalar(data, "inherits", &path)?,
                updated_time: timestamp(data, &path, ["updatedTime", "updateTime"])?,
                deleted: optional(data, "deleted")
                    .map(|v| match v {
                        Value::Bool(v) => Ok(*v),
                        Value::String(v) if v == "true" => Ok(true),
                        Value::String(v) if v == "false" => Ok(false),
                        _ => Err(invalid(
                            &format!("{path}.deleted"),
                            "a boolean or exact true/false string",
                        )),
                    })
                    .transpose()?,
                values,
            })
        })
        .collect()
}

pub fn decode_preset_push_response(input: &[u8]) -> Result<PresetWriteResult, CodecError> {
    let document = parse_document(input)?;
    let data = envelope(&document)?;
    let setting_id = scalar(data, "settingId", "$.data")?
        .filter(|v| !v.is_empty())
        .ok_or_else(|| invalid("$.data.settingId", "a nonempty string or integer"))?;
    let updated_time = timestamp(data, "$.data", ["updateTime", "updatedTime"])?
        .ok_or_else(|| invalid("$.data.updateTime", "a reported update timestamp"))?;
    Ok(PresetWriteResult {
        setting_id,
        base_id: scalar(data, "baseId", "$.data")?,
        inherits: scalar(data, "inherits", "$.data")?,
        updated_time,
    })
}

pub fn decode_preset_delete_response(
    input: &[u8],
    expected_setting_id: &str,
) -> Result<PresetDeleteOutcome, CodecError> {
    nonempty(expected_setting_id, "expected_setting_id")?;
    let document = parse_document(input)?;
    let root = object(&document, "$")?;
    if business_code(root)? == 120003 {
        return Ok(PresetDeleteOutcome::AlreadyAbsent {
            setting_id: expected_setting_id.into(),
        });
    }
    let data = envelope(&document)?;
    let setting_id = scalar(data, "settingId", "$.data")?
        .filter(|v| !v.is_empty())
        .ok_or_else(|| invalid("$.data.settingId", "a nonempty string or integer"))?;
    if setting_id != expected_setting_id {
        return Err(invalid(
            "$.data.settingId",
            "the identifier of the requested deletion",
        ));
    }
    Ok(PresetDeleteOutcome::Deleted { setting_id })
}

/// Normalize the observed ten-digit epoch-second, thirteen-digit epoch-millisecond,
/// or ISO extended timestamp forms. Naive ISO values have the pinned parser's
/// UTC interpretation. Fractional precision is at most six digits and output
/// is truncated toward zero to milliseconds. Calendar ranges are checked.
pub fn normalize_updated_time(input: &str) -> Result<i64, CodecError> {
    let bad = || {
        invalid(
            "updated_time",
            "10-digit seconds, 13-digit milliseconds, or a valid ISO extended timestamp",
        )
    };
    if input.bytes().all(|v| v.is_ascii_digit()) && matches!(input.len(), 10 | 13) {
        let value = input.parse::<i64>().map_err(|_| bad())?;
        return Ok(if input.len() == 10 {
            value * 1000
        } else {
            value
        });
    }
    if input.len() < 19 || input.len() > 32 || !input.is_ascii() {
        return Err(bad());
    }
    let (local, offset_minutes) = if input.ends_with(['Z', 'z']) {
        (&input[..input.len() - 1], 0i64)
    } else if let Some(index) = input[10..].rfind(['+', '-']).map(|i| i + 10) {
        let offset = &input[index..];
        if offset.len() != 6 || &offset[3..4] != ":" {
            return Err(bad());
        }
        let h = digits(&offset[1..3]).ok_or_else(bad)?;
        let m = digits(&offset[4..6]).ok_or_else(bad)?;
        if h > 23 || m > 59 {
            return Err(bad());
        }
        (
            &input[..index],
            (h * 60 + m) * if offset.starts_with('-') { -1 } else { 1 },
        )
    } else {
        (input, 0)
    };
    if local.len() < 19
        || &local[4..5] != "-"
        || &local[7..8] != "-"
        || &local[10..11] != "T"
        || &local[13..14] != ":"
        || &local[16..17] != ":"
    {
        return Err(bad());
    }
    let year = digits(&local[..4]).ok_or_else(bad)?;
    let month = digits(&local[5..7]).ok_or_else(bad)?;
    let day = digits(&local[8..10]).ok_or_else(bad)?;
    let hour = digits(&local[11..13]).ok_or_else(bad)?;
    let minute = digits(&local[14..16]).ok_or_else(bad)?;
    let second = digits(&local[17..19]).ok_or_else(bad)?;
    if !(1400..=9999).contains(&year)
        || !(1..=12).contains(&month)
        || day < 1
        || day > month_days(year, month)
        || hour > 23
        || minute > 59
        || second > 59
    {
        return Err(bad());
    }
    let fraction = if local.len() == 19 {
        0
    } else {
        if &local[19..20] != "." || !(21..=26).contains(&local.len()) {
            return Err(bad());
        }
        digits(&local[20..]).ok_or_else(bad)? * 10i64.pow((26 - local.len()) as u32)
    };
    let mut days = if year >= 1970 {
        (1970..year)
            .map(|y| if leap(y) { 366 } else { 365 })
            .sum::<i64>()
    } else {
        -(year..1970)
            .map(|y| if leap(y) { 366 } else { 365 })
            .sum::<i64>()
    };
    days += (1..month).map(|m| month_days(year, m)).sum::<i64>() + day - 1;
    let seconds = days * 86400 + hour * 3600 + minute * 60 + second - offset_minutes * 60;
    Ok((seconds * 1_000_000 + fraction) / 1000)
}

fn timestamp(
    data: &Map<String, Value>,
    path: &str,
    keys: [&str; 2],
) -> Result<Option<PresetTimestamp>, CodecError> {
    for key in keys {
        if let Some(reported) = scalar(data, key, path)?.filter(|v| !v.is_empty()) {
            let unix_epoch_milliseconds = normalize_updated_time(&reported)?;
            return Ok(Some(PresetTimestamp {
                reported,
                unix_epoch_milliseconds,
            }));
        }
    }
    Ok(None)
}
fn scalar(data: &Map<String, Value>, key: &str, path: &str) -> Result<Option<String>, CodecError> {
    optional(data, key)
        .map(|value| match value {
            Value::String(v) => Ok(v.clone()),
            Value::Number(v) if v.is_i64() || v.is_u64() => Ok(v.to_string()),
            _ => Err(invalid(&format!("{path}.{key}"), "a string or integer")),
        })
        .transpose()
}
fn business_code(root: &Map<String, Value>) -> Result<i64, CodecError> {
    let code = required(root, "code", "$")?;
    if let Some(code) = code.as_i64() {
        return Ok(code);
    }
    if let Some(code) = code.as_str() {
        if let Ok(parsed) = code.parse::<i64>() {
            if parsed.to_string() == code {
                return Ok(parsed);
            }
        }
    }
    Err(invalid("$.code", "an integer or canonical integer string"))
}
fn envelope(document: &Value) -> Result<&Map<String, Value>, CodecError> {
    let root = object(document, "$")?;
    let code = business_code(root)?;
    if !matches!(code, 0 | 200) {
        return Err(CodecError::RemoteFailure { code });
    }
    object(required(root, "data", "$")?, "$.data")
}
fn digits(value: &str) -> Option<i64> {
    if value.is_empty() || !value.bytes().all(|v| v.is_ascii_digit()) {
        None
    } else {
        value.parse().ok()
    }
}
fn leap(year: i64) -> bool {
    year % 4 == 0 && (year % 100 != 0 || year % 400 == 0)
}
fn month_days(year: i64, month: i64) -> i64 {
    match month {
        2 => {
            if leap(year) {
                29
            } else {
                28
            }
        }
        4 | 6 | 9 | 11 => 30,
        _ => 31,
    }
}
