//! Host-independent device models and validated physical quantities.
//!
//! Missing telemetry stays absent. In particular, cumulative minutes and
//! explicitly reported cumulative seconds are independent observations.

use serde::{Deserialize, Serialize};
use std::fmt;
use thiserror::Error;

/// Invalid domain input. Identifiers are opaque and have no assumed vendor grammar.
#[derive(Clone, Debug, Error, PartialEq)]
pub enum ValidationError {
    #[error("{kind} must not be empty")]
    EmptyIdentifier { kind: &'static str },
    #[error("{quantity} must be finite")]
    NonFinite { quantity: &'static str },
    #[error("{quantity} must be nonnegative")]
    Negative { quantity: &'static str },
    #[error("{quantity} must be between {min} and {max}")]
    OutOfRange {
        quantity: &'static str,
        min: f64,
        max: f64,
    },
}

macro_rules! identifier {
    ($name:ident, $kind:literal) => {
        #[derive(Clone, Debug, PartialEq, Eq, Hash, Serialize, Deserialize)]
        #[serde(try_from = "String", into = "String")]
        pub struct $name(String);

        impl $name {
            pub fn new(value: impl Into<String>) -> Result<Self, ValidationError> {
                let value = value.into();
                if value.is_empty() {
                    return Err(ValidationError::EmptyIdentifier { kind: $kind });
                }
                Ok(Self(value))
            }

            pub fn as_str(&self) -> &str {
                &self.0
            }

            pub fn into_string(self) -> String {
                self.0
            }
        }

        impl TryFrom<String> for $name {
            type Error = ValidationError;
            fn try_from(value: String) -> Result<Self, Self::Error> {
                Self::new(value)
            }
        }

        impl From<$name> for String {
            fn from(value: $name) -> Self {
                value.0
            }
        }

        impl fmt::Display for $name {
            fn fmt(&self, formatter: &mut fmt::Formatter<'_>) -> fmt::Result {
                formatter.write_str(&self.0)
            }
        }
    };
}

identifier!(DeviceId, "device ID");
identifier!(JobId, "job ID");

fn finite(value: f64, quantity: &'static str) -> Result<f64, ValidationError> {
    if value.is_finite() {
        Ok(value)
    } else {
        Err(ValidationError::NonFinite { quantity })
    }
}

macro_rules! nonnegative_quantity {
    ($name:ident, $quantity:literal) => {
        #[derive(Clone, Copy, Debug, PartialEq, PartialOrd, Serialize, Deserialize)]
        #[serde(try_from = "f64", into = "f64")]
        pub struct $name(f64);

        impl $name {
            pub fn new(value: f64) -> Result<Self, ValidationError> {
                let value = finite(value, $quantity)?;
                if value < 0.0 {
                    return Err(ValidationError::Negative {
                        quantity: $quantity,
                    });
                }
                Ok(Self(value))
            }

            pub const fn get(self) -> f64 {
                self.0
            }
        }

        impl TryFrom<f64> for $name {
            type Error = ValidationError;
            fn try_from(value: f64) -> Result<Self, Self::Error> {
                Self::new(value)
            }
        }

        impl From<$name> for f64 {
            fn from(value: $name) -> Self {
                value.0
            }
        }
    };
}

nonnegative_quantity!(Seconds, "seconds");
nonnegative_quantity!(Minutes, "minutes");
nonnegative_quantity!(Millimeters, "millimeters");
nonnegative_quantity!(Gigabytes, "gigabytes");

/// A finite temperature. Negative Celsius readings are valid.
#[derive(Clone, Copy, Debug, PartialEq, PartialOrd, Serialize, Deserialize)]
#[serde(try_from = "f64", into = "f64")]
pub struct Celsius(f64);

impl Celsius {
    pub fn new(value: f64) -> Result<Self, ValidationError> {
        Ok(Self(finite(value, "Celsius")?))
    }

    pub const fn get(self) -> f64 {
        self.0
    }
}

impl TryFrom<f64> for Celsius {
    type Error = ValidationError;
    fn try_from(value: f64) -> Result<Self, Self::Error> {
        Self::new(value)
    }
}

impl From<Celsius> for f64 {
    fn from(value: Celsius) -> Self {
        value.0
    }
}

/// Progress as a finite fraction between zero and one.
#[derive(Clone, Copy, Debug, PartialEq, PartialOrd, Serialize, Deserialize)]
#[serde(try_from = "f64", into = "f64")]
pub struct Fraction(f64);

impl Fraction {
    pub fn new(value: f64) -> Result<Self, ValidationError> {
        let value = finite(value, "fraction")?;
        if !(0.0..=1.0).contains(&value) {
            return Err(ValidationError::OutOfRange {
                quantity: "fraction",
                min: 0.0,
                max: 1.0,
            });
        }
        Ok(Self(value))
    }

    pub fn from_percent(value: f64) -> Result<Self, ValidationError> {
        let value = finite(value, "percent")?;
        if !(0.0..=100.0).contains(&value) {
            return Err(ValidationError::OutOfRange {
                quantity: "percent",
                min: 0.0,
                max: 100.0,
            });
        }
        Self::new(value / 100.0)
    }

    pub const fn get(self) -> f64 {
        self.0
    }

    pub fn as_percent(self) -> f64 {
        self.0 * 100.0
    }
}

impl TryFrom<f64> for Fraction {
    type Error = ValidationError;
    fn try_from(value: f64) -> Result<Self, Self::Error> {
        Self::new(value)
    }
}

impl From<Fraction> for f64 {
    fn from(value: Fraction) -> Self {
        value.0
    }
}

/// Known printer states, retaining future or model-specific wire values.
#[derive(Clone, Debug, PartialEq, Eq, Serialize, Deserialize)]
#[serde(from = "String", into = "String")]
pub enum DeviceStatus {
    Ready,
    Busy,
    Calibrating,
    Error,
    Heating,
    Printing,
    Pausing,
    Paused,
    Cancelling,
    Cancelled,
    Completed,
    Unknown(String),
}

impl DeviceStatus {
    pub fn from_wire(value: &str) -> Self {
        match value {
            "ready" => Self::Ready,
            "busy" => Self::Busy,
            "calibrate_doing" => Self::Calibrating,
            "error" => Self::Error,
            "heating" => Self::Heating,
            "printing" => Self::Printing,
            "pausing" => Self::Pausing,
            "pause" => Self::Paused,
            "canceling" => Self::Cancelling,
            "cancel" => Self::Cancelled,
            "completed" => Self::Completed,
            other => Self::Unknown(other.to_owned()),
        }
    }

    pub fn as_wire(&self) -> &str {
        match self {
            Self::Ready => "ready",
            Self::Busy => "busy",
            Self::Calibrating => "calibrate_doing",
            Self::Error => "error",
            Self::Heating => "heating",
            Self::Printing => "printing",
            Self::Pausing => "pausing",
            Self::Paused => "pause",
            Self::Cancelling => "canceling",
            Self::Cancelled => "cancel",
            Self::Completed => "completed",
            Self::Unknown(value) => value,
        }
    }
}

impl From<String> for DeviceStatus {
    fn from(value: String) -> Self {
        Self::from_wire(&value)
    }
}

impl From<DeviceStatus> for String {
    fn from(value: DeviceStatus) -> Self {
        value.as_wire().to_owned()
    }
}

/// A selected telemetry snapshot. An absent value is not a measured zero.
#[derive(Clone, Debug, Default, PartialEq, Serialize, Deserialize)]
#[serde(default)]
pub struct DeviceSnapshot {
    pub device_id: Option<DeviceId>,
    pub name: Option<String>,
    pub firmware_version: Option<String>,
    pub status: Option<DeviceStatus>,
    pub job_id: Option<JobId>,
    pub print_progress: Option<Fraction>,
    pub print_duration: Option<Seconds>,
    pub estimated_time: Option<Seconds>,
    pub remaining_disk_space: Option<Gigabytes>,
    pub cumulative_print_time: Option<Minutes>,
    pub reported_cumulative_print_seconds: Option<Seconds>,
    pub cumulative_filament: Option<Millimeters>,
    pub right_temperature: Option<Celsius>,
    pub right_target_temperature: Option<Celsius>,
    pub left_temperature: Option<Celsius>,
    pub left_target_temperature: Option<Celsius>,
    pub bed_temperature: Option<Celsius>,
    pub bed_target_temperature: Option<Celsius>,
    pub chamber_temperature: Option<Celsius>,
    pub chamber_target_temperature: Option<Celsius>,
}

/// Material mapping values use the selected transport's explicit serializer.
#[derive(Clone, Debug, PartialEq, Eq, Serialize, Deserialize)]
pub struct MaterialMapping {
    pub tool_id: i32,
    pub slot_id: i32,
    pub material_name: String,
    pub tool_material_color: String,
    pub slot_material_color: String,
}

/// Print choices are explicit; the default does not request immediate printing.
#[derive(Clone, Copy, Debug, Default, PartialEq, Eq, Serialize, Deserialize)]
pub struct PrintOptions {
    pub print_now: bool,
    pub leveling_before_print: bool,
    pub flow_calibration: bool,
    pub first_layer_inspection: bool,
    pub time_lapse_video: bool,
    pub use_material_station: bool,
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn progress_fraction_and_percentage_are_explicit() {
        assert_eq!(Fraction::new(0.0).unwrap().as_percent(), 0.0);
        assert_eq!(Fraction::new(1.0).unwrap().as_percent(), 100.0);
        assert_eq!(Fraction::from_percent(25.0).unwrap().get(), 0.25);
        assert!(Fraction::new(25.0).is_err());
        assert!(Fraction::from_percent(100.01).is_err());
        assert!(Fraction::new(f64::NAN).is_err());
        assert!(Fraction::new(f64::INFINITY).is_err());
    }

    #[test]
    fn deserialization_cannot_bypass_numeric_invariants() {
        assert!(serde_json::from_str::<Fraction>("1.01").is_err());
        assert!(serde_json::from_str::<Fraction>("-0.01").is_err());
        assert!(serde_json::from_str::<Seconds>("-1").is_err());
        assert!(serde_json::from_str::<Minutes>("-1").is_err());
        assert!(serde_json::from_str::<Millimeters>("-1").is_err());
        assert!(serde_json::from_str::<Gigabytes>("-1").is_err());
        assert!(serde_json::from_str::<Celsius>("1e400").is_err());
        assert_eq!(serde_json::from_str::<Celsius>("-20").unwrap().get(), -20.0);
    }

    #[test]
    fn opaque_identifiers_preserve_wire_values() {
        let input = "  厂牌/ABC:01  ";
        let id = DeviceId::new(input).unwrap();
        assert_eq!(id.as_str(), input);
        let json = serde_json::to_string(&id).unwrap();
        assert_eq!(serde_json::from_str::<DeviceId>(&json).unwrap(), id);
        assert!(serde_json::from_str::<DeviceId>("\"\"").is_err());
        assert!(serde_json::from_str::<JobId>("\"\"").is_err());
    }

    #[test]
    fn absent_telemetry_and_reported_zero_remain_distinct() {
        let absent: DeviceSnapshot = serde_json::from_str("{}").unwrap();
        let zero: DeviceSnapshot =
            serde_json::from_str(r#"{"print_duration":0,"right_temperature":0}"#).unwrap();
        assert_eq!(absent.print_duration, None);
        assert_eq!(zero.print_duration, Some(Seconds::new(0.0).unwrap()));
        assert_eq!(zero.right_temperature, Some(Celsius::new(0.0).unwrap()));
        assert_ne!(absent, zero);
    }

    #[test]
    fn minutes_do_not_fabricate_a_reported_seconds_measurement() {
        let snapshot: DeviceSnapshot =
            serde_json::from_str(r#"{"cumulative_print_time":2.5}"#).unwrap();
        assert_eq!(snapshot.cumulative_print_time.unwrap().get(), 2.5);
        assert_eq!(snapshot.reported_cumulative_print_seconds, None);
    }

    #[test]
    fn future_device_status_is_preserved() {
        let status: DeviceStatus = serde_json::from_str("\"future_calibration\"").unwrap();
        assert_eq!(
            status,
            DeviceStatus::Unknown("future_calibration".to_owned())
        );
        assert_eq!(
            serde_json::to_string(&status).unwrap(),
            "\"future_calibration\""
        );
        assert_eq!(DeviceStatus::from_wire("pause"), DeviceStatus::Paused);
        assert_eq!(
            DeviceStatus::from_wire("canceling"),
            DeviceStatus::Cancelling
        );
    }

    #[test]
    fn default_print_options_do_not_start_a_job() {
        assert!(!PrintOptions::default().print_now);
    }
}
