//! Normal cloud request plans and response codecs recovered from the desktop
//! client. Plans contain no backend host or embedded application credentials.
//! Creating a plan performs no I/O. Hosts must execute it through an explicitly
//! configured origin, protect its credentials, and bound pagination themselves.

use std::collections::BTreeMap;
use std::fmt;

use serde::{Deserialize, Serialize};
use serde_json::{Map, Value};

use crate::lan::ProductControlState;
use crate::models::DeviceId;
use crate::protocol::{CodecError, MAX_DOCUMENT_BYTES};
use crate::telemetry::{DeviceTelemetry, decode_cloud_device_entry};

#[derive(Debug, Clone, Copy, PartialEq, Eq, Serialize, Deserialize)]
#[serde(rename_all = "snake_case")]
pub enum CloudMethod {
    Get,
    Post,
    Delete,
}

/// Sensitive request data is deliberately omitted from Debug output. The
/// explicit Serialize implementation provided by derive is for caller-owned
/// bridges, not logs. `body_json: None` means no body, including OAuth POSTs.
#[derive(Clone, PartialEq, Serialize, Deserialize)]
pub struct CloudRequest {
    pub method: CloudMethod,
    pub relative_path: String,
    pub headers: BTreeMap<String, String>,
    pub body_json: Option<Value>,
}

impl fmt::Debug for CloudRequest {
    fn fmt(&self, formatter: &mut fmt::Formatter<'_>) -> fmt::Result {
        formatter
            .debug_struct("CloudRequest")
            .field("method", &self.method)
            .field("path", &self.relative_path.split('?').next().unwrap_or(""))
            .field("header_names", &self.headers.keys().collect::<Vec<_>>())
            .field("has_json_body", &self.body_json.is_some())
            .finish()
    }
}

#[derive(Clone, Serialize, Deserialize)]
pub struct PasswordTokenRequest {
    /// Caller-supplied OAuth application identifier, distinct from the device
    /// service's `clientId` header. No vendor value is embedded in the SDK.
    pub oauth_client_id: String,
    pub user_name: String,
    pub password: String,
    pub language: String,
    pub user_agent: String,
}

#[derive(Clone, Serialize, Deserialize)]
pub struct RefreshTokenRequest {
    pub oauth_client_id: String,
    pub refresh_token: String,
    pub language: String,
    pub user_agent: String,
}

#[derive(Clone, Serialize, Deserialize)]
pub struct SmsTokenRequest {
    pub oauth_client_id: String,
    pub user_name: String,
    pub sms_code: String,
    pub language: String,
    pub user_agent: String,
}

#[derive(Clone, Serialize, Deserialize)]
pub struct SmsCodeRequest {
    pub phone_number: String,
    pub language: String,
    pub user_agent: String,
}

#[derive(Clone, Serialize, Deserialize)]
pub struct SignOutRequest {
    pub access_token: String,
    pub user_agent: String,
}

#[derive(Clone, Serialize, Deserialize)]
pub struct CreatorProfileRequest {
    pub access_token: String,
    pub user_agent: String,
}

#[derive(Clone, Serialize, Deserialize)]
pub struct CloudSession {
    pub client_id: String,
    pub access_token: String,
    pub user_agent: String,
}

/// The observed endpoint has a fixed page size of 100. Application/platform
/// selectors are caller supplied; the SDK has no inferred selector defaults.
#[derive(Debug, Clone, Copy, PartialEq, Eq, Serialize, Deserialize)]
pub struct DeviceListQuery {
    pub current_page: u32,
    pub app_id: i64,
    pub platform_id: i64,
}

#[derive(Clone, PartialEq, Eq, Serialize, Deserialize)]
pub struct TokenSet {
    pub access_token: String,
    pub refresh_token: String,
    /// The reported OAuth expiry interval, in seconds.
    pub expires_in_seconds: u32,
}

#[derive(Clone, PartialEq, Eq, Serialize, Deserialize)]
pub struct OAuthFailure {
    /// Unknown server error strings are retained without inventing categories.
    pub error: String,
    pub message: Option<String>,
}

#[derive(Debug, Clone, PartialEq, Eq, Serialize, Deserialize)]
#[serde(tag = "outcome", content = "data", rename_all = "snake_case")]
pub enum TokenOutcome {
    Granted(TokenSet),
    Rejected(OAuthFailure),
}

#[derive(Debug, Clone, PartialEq, Eq, Serialize, Deserialize)]
pub struct CreatorProfile {
    pub user_id: String,
    pub nickname: Option<String>,
    pub head_image_url: Option<String>,
    pub email: Option<String>,
}

#[derive(Debug, Default, Clone, PartialEq, Eq, Serialize, Deserialize)]
#[serde(default)]
pub struct UpgradeInfo {
    pub status: Option<String>,
    pub title: Option<String>,
    pub content: Option<String>,
    pub tips: Option<String>,
}

#[derive(Debug, Clone, PartialEq, Eq, Serialize, Deserialize)]
pub struct CloudDevice {
    pub device_id: DeviceId,
    pub name: String,
    pub model: String,
    pub image_url: String,
    /// List status is retained without conflating it with print-job state.
    pub status: String,
    pub location: String,
    pub serial_number: String,
    pub device_topic: String,
    pub upgrade_info: Option<UpgradeInfo>,
}

#[derive(Debug, Clone, PartialEq, Eq, Serialize, Deserialize)]
pub struct DeviceListPage {
    pub has_next: bool,
    pub devices: Vec<CloudDevice>,
}

/// Broker connection values are reported by the authenticated service. This
/// DTO does not infer a port, transport scheme, certificate policy, or topics.
#[derive(Clone, PartialEq, Eq, Serialize, Deserialize)]
pub struct MqttConfig {
    pub server: String,
    pub username: String,
    pub password: String,
    pub user_topic: String,
    pub common_topics: Option<Vec<String>>,
}

#[derive(Debug, Clone, PartialEq, Eq, Serialize, Deserialize)]
pub struct CloudProduct {
    pub nozzle_temperature_control: ProductControlState,
    pub chamber_temperature_control: ProductControlState,
    pub bed_temperature_control: ProductControlState,
    pub light_control: ProductControlState,
    /// The wire reports one `circulate` value. It does not report independent
    /// internal/external fan capabilities in this response.
    pub air_filter_control: ProductControlState,
}

#[derive(Debug, Clone, PartialEq, Serialize, Deserialize)]
pub struct CloudProductDetail {
    pub product: CloudProduct,
    pub telemetry: DeviceTelemetry,
}

macro_rules! redacted_debug {
    ($($name:ty),+ $(,)?) => {$(
        impl fmt::Debug for $name {
            fn fmt(&self, formatter: &mut fmt::Formatter<'_>) -> fmt::Result {
                formatter.debug_struct(stringify!($name)).finish_non_exhaustive()
            }
        }
    )+};
}
redacted_debug!(
    PasswordTokenRequest,
    RefreshTokenRequest,
    SmsTokenRequest,
    SmsCodeRequest,
    SignOutRequest,
    CreatorProfileRequest,
    CloudSession,
    TokenSet,
    OAuthFailure,
    MqttConfig
);

pub fn build_password_token_request(
    input: &PasswordTokenRequest,
) -> Result<CloudRequest, CodecError> {
    nonempty(&input.oauth_client_id, "oauth_client_id")?;
    nonempty(&input.user_name, "user_name")?;
    nonempty(&input.password, "password")?;
    plan(
        CloudMethod::Post,
        format!(
            "/oauth/token?grant_type=password&scope=*&password_type=password&client_id={}&username={}&password={}",
            query_component(&input.oauth_client_id),
            query_component(&input.user_name),
            query_component(&input.password)
        ),
        oauth_headers(&input.language, &input.user_agent)?,
    )
}

pub fn build_refresh_token_request(
    input: &RefreshTokenRequest,
) -> Result<CloudRequest, CodecError> {
    nonempty(&input.oauth_client_id, "oauth_client_id")?;
    nonempty(&input.refresh_token, "refresh_token")?;
    plan(
        CloudMethod::Post,
        format!(
            "/oauth/token?grant_type=refresh_token&client_id={}&refresh_token={}",
            query_component(&input.oauth_client_id),
            query_component(&input.refresh_token)
        ),
        oauth_headers(&input.language, &input.user_agent)?,
    )
}

/// Normal user-supplied SMS verification uses the password grant with the
/// recovered captcha password_type. This builder sends no message itself.
pub fn build_sms_token_request(input: &SmsTokenRequest) -> Result<CloudRequest, CodecError> {
    nonempty(&input.oauth_client_id, "oauth_client_id")?;
    nonempty(&input.user_name, "user_name")?;
    nonempty(&input.sms_code, "sms_code")?;
    plan(
        CloudMethod::Post,
        format!(
            "/oauth/token?grant_type=password&scope=*&password_type=captcha&client_id={}&username={}&password={}",
            query_component(&input.oauth_client_id),
            query_component(&input.user_name),
            query_component(&input.sms_code)
        ),
        oauth_headers(&input.language, &input.user_agent)?,
    )
}

/// Preparing a request does not send an SMS. Hosts should execute it only for
/// an explicit user-requested sign-in action and apply their normal rate limits.
pub fn build_sms_code_request(input: &SmsCodeRequest) -> Result<CloudRequest, CodecError> {
    nonempty(&input.phone_number, "phone_number")?;
    let mut headers = oauth_headers(&input.language, &input.user_agent)?;
    headers.insert("Content-Type".into(), "application/json".into());
    let mut request = plan(CloudMethod::Post, "/user/sendMobileCaptcha".into(), headers)?;
    request.body_json = Some(serde_json::json!({"mobile":input.phone_number,"node":"1"}));
    let actual = serde_json::to_vec(&request)?.len();
    if actual > MAX_DOCUMENT_BYTES {
        return Err(CodecError::DocumentTooLarge {
            actual,
            limit: MAX_DOCUMENT_BYTES,
        });
    }
    Ok(request)
}

pub fn build_sign_out_request(input: &SignOutRequest) -> Result<CloudRequest, CodecError> {
    nonempty(&input.access_token, "access_token")?;
    header_value(&input.access_token, "access_token")?;
    header_value(&input.user_agent, "user_agent")?;
    plan(
        CloudMethod::Post,
        "/user/signOut".into(),
        BTreeMap::from([
            (
                "Authorization".into(),
                format!("Bearer {}", input.access_token),
            ),
            ("Accept".into(), "application/json".into()),
            ("User-Agent".into(), input.user_agent.clone()),
        ]),
    )
}

pub fn build_creator_profile_request(
    input: &CreatorProfileRequest,
) -> Result<CloudRequest, CodecError> {
    nonempty(&input.access_token, "access_token")?;
    header_value(&input.access_token, "access_token")?;
    header_value(&input.user_agent, "user_agent")?;
    plan(
        CloudMethod::Get,
        "/api/v3/creator/self/profile".into(),
        BTreeMap::from([
            (
                "Authorization".into(),
                format!("Bearer {}", input.access_token),
            ),
            ("Accept".into(), "application/json".into()),
            ("User-Agent".into(), input.user_agent.clone()),
        ]),
    )
}

pub fn build_device_list_request(
    session: &CloudSession,
    query: &DeviceListQuery,
) -> Result<CloudRequest, CodecError> {
    if query.current_page == 0 || query.current_page > i32::MAX as u32 {
        return Err(CodecError::InvalidRequest {
            field: "current_page",
            reason: "must be a positive signed 32-bit page number",
        });
    }
    plan(
        CloudMethod::Get,
        format!(
            "/api/v2/external/truck/device/list?currentPage={}&pageSize=100&appId={}&platform={}",
            query.current_page, query.app_id, query.platform_id
        ),
        session_headers(session)?,
    )
}

pub fn build_mqtt_config_request(session: &CloudSession) -> Result<CloudRequest, CodecError> {
    plan(
        CloudMethod::Get,
        "/api/v2/external/truck/device/mqtt/config".into(),
        session_headers(session)?,
    )
}

pub fn build_device_product_detail_request(
    session: &CloudSession,
    device_id: &DeviceId,
) -> Result<CloudRequest, CodecError> {
    plan(
        CloudMethod::Get,
        format!(
            "/api/v2/external/truck/device/details?id={}",
            query_component(device_id.as_str())
        ),
        session_headers(session)?,
    )
}

pub fn build_device_gcode_list_request(
    session: &CloudSession,
    device_id: &DeviceId,
) -> Result<CloudRequest, CodecError> {
    plan(
        CloudMethod::Get,
        format!(
            "/api/v2/external/truck/device/local_files?id={}",
            query_component(device_id.as_str())
        ),
        session_headers(session)?,
    )
}

/// OAuth token responses have top-level token fields, not a code/data wrapper.
/// An explicit error takes precedence over any token-looking fields.
pub fn decode_token_response(input: &[u8]) -> Result<TokenOutcome, CodecError> {
    let document = parse_document(input)?;
    let root = object(&document, "$")?;
    if root.contains_key("error") {
        let error = string(root, "error", "$")?;
        let mut message = None;
        for key in ["message", "msg", "error_description"] {
            if let Some(value) = optional_string(root, key, "$")? {
                message = Some(value);
                break;
            }
        }
        return Ok(TokenOutcome::Rejected(OAuthFailure { error, message }));
    }
    let expires = required(root, "expires_in", "$")?
        .as_i64()
        .filter(|value| (0..=i32::MAX as i64).contains(value))
        .ok_or_else(|| invalid("$.expires_in", "a nonnegative signed 32-bit integer"))?
        as u32;
    Ok(TokenOutcome::Granted(TokenSet {
        access_token: nonempty_string(root, "access_token", "$")?,
        refresh_token: nonempty_string(root, "refresh_token", "$")?,
        expires_in_seconds: expires,
    }))
}

/// Creator profile supports the exact ordered object wrappers and aliases
/// observed in `parseCreatorProfile`. String and integer identifiers retain
/// their textual value. No missing profile text is synthesized.
pub fn decode_creator_profile_response(input: &[u8]) -> Result<CreatorProfile, CodecError> {
    let document = parse_document(input)?;
    let mut selected = &document;
    let mut path = "$".to_owned();
    object(selected, &path)?;
    for key in ["data", "result", "profile", "user"] {
        if let Some(next) = selected.get(key).filter(|value| value.is_object()) {
            selected = next;
            path.push('.');
            path.push_str(key);
        }
    }
    let user_id = select_profile_string(
        selected,
        &path,
        &[&["uid"], &["id"], &["userId"], &["user_id"]],
    )?
    .filter(|value| !value.is_empty())
    .ok_or_else(|| invalid(&path, "a profile containing a nonempty user identifier"))?;
    Ok(CreatorProfile {
        user_id,
        nickname: select_profile_string(
            selected,
            &path,
            &[
                &["nickname"],
                &["nickName"],
                &["name"],
                &["username"],
                &["userName"],
            ],
        )?,
        head_image_url: select_profile_string(
            selected,
            &path,
            &[
                &["headImgUrl"],
                &["avatar"],
                &["avatarUrl"],
                &["avatar_url"],
                &["head_img_url"],
                &["avatar", "url"],
                &["avatar", "Icon"],
                &["avatar", "Avatar"],
                &["avatar", "avatarUrl"],
                &["avatar", "avatar_url"],
                &["image", "url"],
                &["picture", "url"],
                &["headImg", "url"],
            ],
        )?,
        email: select_profile_string(selected, &path, &[&["email"], &["mail"]])?,
    })
}

pub fn decode_device_list_response(input: &[u8]) -> Result<DeviceListPage, CodecError> {
    let document = parse_document(input)?;
    let data = success_data(&document)?;
    let has_next = required(data, "next", "$.data")?
        .as_bool()
        .ok_or_else(|| invalid("$.data.next", "a boolean"))?;
    let entries = required(data, "detail", "$.data")?
        .as_array()
        .ok_or_else(|| invalid("$.data.detail", "an array"))?;
    let devices = entries
        .iter()
        .enumerate()
        .map(|(index, value)| {
            let path = format!("$.data.detail[{index}]");
            let entry = object(value, &path)?;
            let id_field = format!("{path}.deviceID");
            let device_id = DeviceId::new(string(entry, "deviceID", &path)?).map_err(|source| {
                CodecError::Validation {
                    field: id_field,
                    source,
                }
            })?;
            let upgrade_info = optional(entry, "upgradingInfo")
                .map(|value| {
                    let path = format!("{path}.upgradingInfo");
                    let info = object(value, &path)?;
                    Ok::<UpgradeInfo, CodecError>(UpgradeInfo {
                        status: optional_string(info, "status", &path)?,
                        title: optional_string(info, "title", &path)?,
                        content: optional_string(info, "content", &path)?,
                        tips: optional_string(info, "tips", &path)?,
                    })
                })
                .transpose()?;
            Ok(CloudDevice {
                device_id,
                name: string(entry, "name", &path)?,
                model: string(entry, "model", &path)?,
                image_url: string(entry, "image", &path)?,
                status: string(entry, "status", &path)?,
                location: string(entry, "location", &path)?,
                serial_number: string(entry, "sn", &path)?,
                device_topic: string(entry, "gTopic", &path)?,
                upgrade_info,
            })
        })
        .collect::<Result<Vec<_>, CodecError>>()?;
    Ok(DeviceListPage { has_next, devices })
}

pub fn decode_mqtt_config_response(input: &[u8]) -> Result<MqttConfig, CodecError> {
    let document = parse_document(input)?;
    let data = success_data(&document)?;
    let common_topics = optional(data, "commonTopics")
        .map(|value| {
            value
                .as_array()
                .ok_or_else(|| invalid("$.data.commonTopics", "an array"))?
                .iter()
                .enumerate()
                .map(|(index, value)| {
                    value.as_str().map(str::to_owned).ok_or_else(|| {
                        invalid(&format!("$.data.commonTopics[{index}]"), "a string")
                    })
                })
                .collect::<Result<Vec<_>, _>>()
        })
        .transpose()?;
    Ok(MqttConfig {
        server: string(data, "server", "$.data")?,
        username: string(data, "username", "$.data")?,
        password: string(data, "password", "$.data")?,
        user_topic: string(data, "uTopic", "$.data")?,
        common_topics,
    })
}

pub fn decode_device_product_detail_response(
    input: &[u8],
) -> Result<CloudProductDetail, CodecError> {
    let document = parse_document(input)?;
    let data = success_data(&document)?;
    let product = object(required(data, "product", "$.data")?, "$.data.product")?;
    let state = |key| -> Result<ProductControlState, CodecError> {
        let value = required(product, key, "$.data.product")?
            .as_i64()
            .and_then(|number| i32::try_from(number).ok())
            .ok_or_else(|| invalid(&format!("$.data.product.{key}"), "a signed 32-bit integer"))?;
        Ok(ProductControlState::from_wire(value))
    };
    Ok(CloudProductDetail {
        product: CloudProduct {
            nozzle_temperature_control: state("nozzle_temperature")?,
            chamber_temperature_control: state("calibration_temperature")?,
            bed_temperature_control: state("platform_temperature")?,
            light_control: state("light_ctl")?,
            air_filter_control: state("circulate")?,
        },
        telemetry: decode_cloud_device_entry(&serde_json::to_vec(data)?)?,
    })
}

fn plan(
    method: CloudMethod,
    relative_path: String,
    headers: BTreeMap<String, String>,
) -> Result<CloudRequest, CodecError> {
    let plan = CloudRequest {
        method,
        relative_path,
        headers,
        body_json: None,
    };
    let size = serde_json::to_vec(&plan)?.len();
    if size > MAX_DOCUMENT_BYTES {
        return Err(CodecError::DocumentTooLarge {
            actual: size,
            limit: MAX_DOCUMENT_BYTES,
        });
    }
    Ok(plan)
}

fn oauth_headers(language: &str, user_agent: &str) -> Result<BTreeMap<String, String>, CodecError> {
    header_value(language, "language")?;
    header_value(user_agent, "user_agent")?;
    Ok(BTreeMap::from([
        ("Accept-Language".into(), language.into()),
        ("Accept".into(), "application/json".into()),
        ("User-Agent".into(), user_agent.into()),
    ]))
}

pub(crate) fn session_headers(
    session: &CloudSession,
) -> Result<BTreeMap<String, String>, CodecError> {
    nonempty(&session.client_id, "client_id")?;
    nonempty(&session.access_token, "access_token")?;
    header_value(&session.client_id, "client_id")?;
    header_value(&session.access_token, "access_token")?;
    header_value(&session.user_agent, "user_agent")?;
    Ok(BTreeMap::from([
        ("clientType".into(), "pc".into()),
        ("clientId".into(), session.client_id.clone()),
        ("token".into(), session.access_token.clone()),
        ("User-Agent".into(), session.user_agent.clone()),
    ]))
}

fn nonempty(value: &str, field: &'static str) -> Result<(), CodecError> {
    if value.is_empty() {
        return Err(CodecError::InvalidRequest {
            field,
            reason: "must not be empty",
        });
    }
    Ok(())
}

fn header_value(value: &str, field: &'static str) -> Result<(), CodecError> {
    if value.bytes().any(|byte| byte < 32 || byte == 127) {
        return Err(CodecError::InvalidRequest {
            field,
            reason: "must not contain header control bytes",
        });
    }
    Ok(())
}

pub(crate) fn query_component(value: &str) -> String {
    const HEX: &[u8; 16] = b"0123456789ABCDEF";
    let mut result = String::new();
    for byte in value.bytes() {
        if byte.is_ascii_alphanumeric() || matches!(byte, b'-' | b'.' | b'_' | b'~') {
            result.push(byte as char);
        } else {
            result.push('%');
            result.push(HEX[(byte >> 4) as usize] as char);
            result.push(HEX[(byte & 15) as usize] as char);
        }
    }
    result
}

fn select_profile_string(
    value: &Value,
    base: &str,
    paths: &[&[&str]],
) -> Result<Option<String>, CodecError> {
    let mut empty = None;
    for path in paths {
        let mut selected = Some(value);
        for key in *path {
            selected = selected.and_then(|value| value.get(*key));
        }
        let Some(selected) = selected.filter(|value| !value.is_null()) else {
            continue;
        };
        let text = match selected {
            Value::String(text) => text.clone(),
            Value::Number(number) if number.is_i64() || number.is_u64() => number.to_string(),
            Value::Object(_)
                if paths.iter().any(|candidate| {
                    candidate.len() > path.len() && candidate.starts_with(path)
                }) =>
            {
                continue;
            }
            _ => {
                return Err(invalid(
                    &format!("{base}.{}", path.join(".")),
                    "a string or integer profile value",
                ));
            }
        };
        if text.is_empty() {
            empty = Some(text);
        } else {
            return Ok(Some(text));
        }
    }
    Ok(empty)
}

pub(crate) fn success_data(document: &Value) -> Result<&Map<String, Value>, CodecError> {
    let root = object(document, "$")?;
    let code = required(root, "code", "$")?
        .as_i64()
        .ok_or_else(|| invalid("$.code", "an integer"))?;
    if code != 0 {
        return Err(CodecError::RemoteFailure { code });
    }
    object(required(root, "data", "$")?, "$.data")
}

pub(crate) fn required<'a>(
    data: &'a Map<String, Value>,
    key: &str,
    parent: &str,
) -> Result<&'a Value, CodecError> {
    data.get(key).ok_or_else(|| CodecError::MissingField {
        field: format!("{parent}.{key}"),
    })
}
pub(crate) fn optional<'a>(data: &'a Map<String, Value>, key: &str) -> Option<&'a Value> {
    data.get(key).filter(|value| !value.is_null())
}
pub(crate) fn string(
    data: &Map<String, Value>,
    key: &str,
    parent: &str,
) -> Result<String, CodecError> {
    required(data, key, parent)?
        .as_str()
        .map(str::to_owned)
        .ok_or_else(|| invalid(&format!("{parent}.{key}"), "a string"))
}
pub(crate) fn nonempty_string(
    data: &Map<String, Value>,
    key: &str,
    parent: &str,
) -> Result<String, CodecError> {
    let value = string(data, key, parent)?;
    if value.is_empty() {
        return Err(invalid(&format!("{parent}.{key}"), "a nonempty string"));
    }
    Ok(value)
}
pub(crate) fn optional_string(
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
pub(crate) fn object<'a>(
    value: &'a Value,
    field: &str,
) -> Result<&'a Map<String, Value>, CodecError> {
    value.as_object().ok_or_else(|| CodecError::ExpectedObject {
        field: field.into(),
    })
}
pub(crate) fn parse_document(input: &[u8]) -> Result<Value, CodecError> {
    if input.len() > MAX_DOCUMENT_BYTES {
        return Err(CodecError::DocumentTooLarge {
            actual: input.len(),
            limit: MAX_DOCUMENT_BYTES,
        });
    }
    Ok(serde_json::from_slice(input)?)
}
pub(crate) fn invalid(field: &str, expected: &'static str) -> CodecError {
    CodecError::InvalidField {
        field: field.into(),
        expected,
    }
}
