//! Explicit, offline migration of historical application device metadata.
//!
//! The retained AppConfig producer stores identity, name, placement and product
//! number only. Importing this metadata does not establish a network address,
//! pairing credential, authenticated account, or an active printer selection.

use std::collections::HashSet;

use serde::{Deserialize, Serialize};
use serde_json::{Map, Value};

use crate::protocol::{CodecError, MAX_DOCUMENT_BYTES};

pub const MAX_SAVED_DEVICES: usize = 256;
const MAX_TEXT_BYTES: usize = 1024;

#[derive(Clone, Debug, PartialEq, Eq, Serialize, Deserialize)]
#[serde(deny_unknown_fields)]
pub struct SavedDeviceMetadata {
    pub device_id: String,
    pub name: String,
    pub placement: Option<String>,
    pub product_id: Option<u16>,
}

#[derive(Clone, Debug, PartialEq, Eq, Serialize, Deserialize)]
pub struct DeviceImportPlan {
    /// Complete proposed metadata list. Existing records always take priority.
    pub devices: Vec<SavedDeviceMetadata>,
    pub added: usize,
    pub unchanged: usize,
    /// Identities whose incoming metadata differs. No overwrite is proposed.
    pub conflicts: Vec<String>,
    /// A recognized legacy trailer was ignored, not authenticated or verified.
    pub checksum_trailer_present: bool,
}

/// Produce an idempotent merge plan without filesystem, host or network writes.
///
/// The caller supplies the configuration explicitly and decides whether to
/// persist the returned metadata. All unrelated configuration keys, including
/// account tokens, passwords, addresses and printer selection, are discarded.
pub fn plan_legacy_device_import(
    input: &[u8],
    existing: &[SavedDeviceMetadata],
) -> Result<DeviceImportPlan, CodecError> {
    if input.len() > MAX_DOCUMENT_BYTES {
        return Err(CodecError::DocumentTooLarge {
            actual: input.len(),
            limit: MAX_DOCUMENT_BYTES,
        });
    }
    validate_devices(existing)?;
    let mut stream = serde_json::Deserializer::from_slice(input).into_iter::<Value>();
    let document = stream
        .next()
        .ok_or_else(|| invalid("document", "a JSON object"))??;
    let trailing = std::str::from_utf8(&input[stream.byte_offset()..])
        .map_err(|_| invalid("trailer", "UTF-8 whitespace or a legacy checksum line"))?
        .trim();
    let checksum_trailer_present = if trailing.is_empty() {
        false
    } else {
        let digest = trailing
            .strip_prefix("# MD5 checksum ")
            .ok_or_else(|| invalid("trailer", "one legacy checksum line"))?;
        if digest.len() != 32 || !digest.bytes().all(|b| b.is_ascii_hexdigit()) {
            return Err(invalid("trailer", "one 32-digit legacy checksum line"));
        }
        true
    };
    let root = document
        .as_object()
        .ok_or_else(|| invalid("document", "an object"))?;
    let rows = root
        .get("local_machines")
        .ok_or_else(|| CodecError::MissingField {
            field: "local_machines".into(),
        })?
        .as_array()
        .ok_or_else(|| invalid("local_machines", "an array"))?;
    if rows.len() > MAX_SAVED_DEVICES {
        return Err(invalid("local_machines", "at most 256 devices"));
    }
    let incoming = rows
        .iter()
        .map(|value| {
            let row = value
                .as_object()
                .ok_or_else(|| invalid("local_machines[]", "an object"))?;
            let product_id = match row.get("dev_pid") {
                None => None,
                Some(Value::String(value))
                    if !value.is_empty() && value.bytes().all(|b| b.is_ascii_digit()) =>
                {
                    Some(
                        value
                            .parse::<u16>()
                            .map_err(|_| invalid("dev_pid", "an unsigned 16-bit decimal string"))?,
                    )
                }
                Some(_) => return Err(invalid("dev_pid", "an unsigned 16-bit decimal string")),
            };
            Ok(SavedDeviceMetadata {
                device_id: required_text(row, "dev_id", false)?,
                name: required_text(row, "dev_name", true)?,
                placement: if row.contains_key("dev_placement") {
                    Some(required_text(row, "dev_placement", true)?)
                } else {
                    None
                },
                product_id,
            })
        })
        .collect::<Result<Vec<_>, CodecError>>()?;
    validate_devices(&incoming)?;
    let mut result = DeviceImportPlan {
        devices: existing.to_vec(),
        added: 0,
        unchanged: 0,
        conflicts: Vec::new(),
        checksum_trailer_present,
    };
    for incoming in incoming {
        if let Some(current) = existing
            .iter()
            .find(|item| item.device_id == incoming.device_id)
        {
            if current == &incoming {
                result.unchanged += 1;
            } else {
                result.conflicts.push(incoming.device_id);
            }
        } else {
            result.devices.push(incoming);
            result.added += 1;
        }
    }
    if result.devices.len() > MAX_SAVED_DEVICES {
        return Err(invalid("devices", "at most 256 merged devices"));
    }
    Ok(result)
}

fn validate_devices(devices: &[SavedDeviceMetadata]) -> Result<(), CodecError> {
    if devices.len() > MAX_SAVED_DEVICES {
        return Err(invalid("devices", "at most 256 devices"));
    }
    let mut identities = HashSet::new();
    for item in devices {
        validate_text(&item.device_id, "device_id", false)?;
        validate_text(&item.name, "name", true)?;
        if let Some(value) = &item.placement {
            validate_text(value, "placement", true)?;
        }
        if !identities.insert(&item.device_id) {
            return Err(invalid("device_id", "a unique device identity"));
        }
    }
    Ok(())
}

fn required_text(
    row: &Map<String, Value>,
    key: &'static str,
    empty: bool,
) -> Result<String, CodecError> {
    let value = row
        .get(key)
        .ok_or_else(|| CodecError::MissingField { field: key.into() })?
        .as_str()
        .ok_or_else(|| invalid(key, "a string"))?;
    validate_text(value, key, empty)?;
    Ok(value.into())
}

fn validate_text(value: &str, key: &'static str, empty: bool) -> Result<(), CodecError> {
    if (!empty && value.is_empty())
        || value.len() > MAX_TEXT_BYTES
        || value.chars().any(char::is_control)
    {
        return Err(invalid(key, "bounded text without control characters"));
    }
    Ok(())
}

fn invalid(field: &'static str, expected: &'static str) -> CodecError {
    CodecError::InvalidField {
        field: field.into(),
        expected,
    }
}
