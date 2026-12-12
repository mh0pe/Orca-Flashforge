//! Cancellable HTTP, scoped credentials, and bounded file streaming.
//!
//! Every endpoint is supplied by the host. Redirects and automatic retries are
//! disabled. A cancelled or failed request may already have reached its server.

use bytes::Bytes;
use futures_util::{StreamExt, stream};
use reqwest::{
    Client, Method, Url,
    header::{CONTENT_TYPE, HeaderMap, HeaderName, HeaderValue},
    multipart::{Form, Part},
};
use serde::{Deserialize, Serialize};
use serde_json::Value;
use std::io::Write;
use std::{
    collections::BTreeMap,
    fmt,
    future::Future,
    io,
    path::{Path, PathBuf},
    sync::{
        Arc, Mutex, RwLock,
        atomic::{AtomicU64, Ordering},
    },
    time::Duration,
};
use thiserror::Error;
use tokio::io::AsyncReadExt;

use crate::models::{MaterialMapping, PrintOptions};
use crate::{
    protocol::{CodecError, MAX_DOCUMENT_BYTES},
    transport::{CancellationToken, DeliveryCertainty},
};

const CHUNK_BYTES: usize = 64 * 1024;
static TEMP_SEQUENCE: AtomicU64 = AtomicU64::new(1);

#[derive(Debug, Error)]
pub enum HttpError {
    #[error("invalid HTTP configuration: {0}")]
    Configuration(&'static str),
    #[error("invalid HTTP header: {0}")]
    Header(&'static str),
    #[error("request cancelled; delivery is {delivery:?}")]
    Cancelled { delivery: DeliveryCertainty },
    #[error("request deadline expired; delivery is unknown")]
    Timeout,
    #[error("HTTP transport failed; delivery is unknown")]
    Network,
    #[error("HTTP response status {status}; remote job state is unknown")]
    Status { status: u16 },
    #[error("response exceeds the configured {limit}-byte limit")]
    ResponseTooLarge { limit: u64 },
    #[error("file operation failed: {kind:?}")]
    File { kind: io::ErrorKind },
    #[error("file size changed during streaming")]
    FileChanged,
    #[error("transfer size overflow")]
    SizeOverflow,
    #[error(transparent)]
    Codec(#[from] CodecError),
    #[error("response is not valid JSON")]
    Json,
    #[error("device rejected the request with code {code}")]
    DeviceRejected { code: i64 },
    #[error("device response does not match the verified envelope")]
    DeviceEnvelope,
    #[error("G-code upload returned HTTP {gcode_status}; thumbnail upload failed: {cause}")]
    PartialUpload {
        gcode_status: u16,
        #[source]
        cause: Box<HttpError>,
    },
    #[error("filesystem worker did not return a result")]
    FileWorker,
}

impl HttpError {
    pub fn delivery_certainty(&self) -> DeliveryCertainty {
        match self {
            Self::Configuration(_) | Self::Header(_) => DeliveryCertainty::NotSent,
            Self::Cancelled { delivery } => *delivery,
            _ => DeliveryCertainty::Unknown,
        }
    }
}

fn io_error(error: io::Error) -> HttpError {
    HttpError::File { kind: error.kind() }
}
fn network_error(error: reqwest::Error) -> HttpError {
    if error.is_timeout() {
        HttpError::Timeout
    } else {
        HttpError::Network
    }
}

/// Headers belong to one explicitly configured origin. Values are never Debug output.
/// Updating a bearer token affects subsequent requests; requests are never replayed.
#[derive(Clone, Default)]
pub struct RequestHeaders(Arc<RwLock<HeaderMap>>);

impl fmt::Debug for RequestHeaders {
    fn fmt(&self, f: &mut fmt::Formatter<'_>) -> fmt::Result {
        f.debug_struct("RequestHeaders")
            .field("values", &"[REDACTED]")
            .finish()
    }
}

impl RequestHeaders {
    pub fn new() -> Self {
        Self::default()
    }
    pub fn bearer(token: &str) -> Result<Self, HttpError> {
        let result = Self::new();
        result.replace_bearer(token)?;
        Ok(result)
    }
    pub fn replace_bearer(&self, token: &str) -> Result<(), HttpError> {
        if token.is_empty() {
            return Err(HttpError::Header("empty bearer token"));
        }
        self.insert("authorization", &format!("Bearer {token}"))
    }
    pub fn insert(&self, name: &str, value: &str) -> Result<(), HttpError> {
        let name = HeaderName::from_bytes(name.as_bytes())
            .map_err(|_| HttpError::Header("invalid name"))?;
        if [
            "host",
            "content-length",
            "content-type",
            "transfer-encoding",
            "connection",
        ]
        .contains(&name.as_str())
        {
            return Err(HttpError::Header("transport-owned header"));
        }
        let mut value =
            HeaderValue::from_str(value).map_err(|_| HttpError::Header("invalid value"))?;
        value.set_sensitive(true);
        self.0
            .write()
            .map_err(|_| HttpError::Header("credential lock poisoned"))?
            .insert(name, value);
        Ok(())
    }
    pub fn clear(&self) -> Result<(), HttpError> {
        self.0
            .write()
            .map_err(|_| HttpError::Header("credential lock poisoned"))?
            .clear();
        Ok(())
    }
    fn snapshot(&self) -> Result<HeaderMap, HttpError> {
        Ok(self
            .0
            .read()
            .map_err(|_| HttpError::Header("credential lock poisoned"))?
            .clone())
    }
}

#[derive(Clone, Debug)]
pub struct HttpOptions {
    pub connect_timeout: Duration,
    pub request_timeout: Duration,
    pub read_timeout: Duration,
    pub max_response_bytes: usize,
    /// Explicitly enables ordinary LAN HTTP or a local test server.
    pub allow_plaintext: bool,
    /// Additional trusted CA certificates. Hostname verification remains enabled.
    pub additional_ca_pem: Vec<u8>,
}

impl Default for HttpOptions {
    fn default() -> Self {
        Self {
            connect_timeout: Duration::from_secs(5),
            request_timeout: Duration::from_secs(60),
            read_timeout: Duration::from_secs(15),
            max_response_bytes: MAX_DOCUMENT_BYTES,
            allow_plaintext: false,
            additional_ca_pem: Vec::new(),
        }
    }
}

#[derive(Clone)]
pub struct HttpClient {
    client: Client,
    base: Url,
    options: HttpOptions,
    headers: RequestHeaders,
}

impl fmt::Debug for HttpClient {
    fn fmt(&self, f: &mut fmt::Formatter<'_>) -> fmt::Result {
        f.debug_struct("HttpClient")
            .field("scheme", &self.base.scheme())
            .field("credentials", &"[REDACTED]")
            .finish_non_exhaustive()
    }
}

/// Response bytes are retained for explicit decoding, but are omitted from Debug.
pub struct HttpResponse {
    pub status: u16,
    pub body: Vec<u8>,
}
impl fmt::Debug for HttpResponse {
    fn fmt(&self, f: &mut fmt::Formatter<'_>) -> fmt::Result {
        f.debug_struct("HttpResponse")
            .field("status", &self.status)
            .field("body_bytes", &self.body.len())
            .finish()
    }
}
impl HttpResponse {
    pub fn json(&self) -> Result<Value, HttpError> {
        serde_json::from_slice(&self.body).map_err(|_| HttpError::Json)
    }
}

#[derive(Clone, Copy, Debug, Default, Serialize, Deserialize, PartialEq, Eq)]
#[serde(rename_all = "snake_case")]
pub enum TransferPhase {
    #[default]
    Preparing,
    Gcode,
    Thumbnail,
    Upload,
    Download,
    AwaitingResponse,
    Complete,
    Cancelled,
    Failed,
}

#[derive(Clone, Debug, Default, Serialize, Deserialize, PartialEq, Eq)]
pub struct TransferSnapshot {
    /// File bytes consumed by the upload producer, or written during download.
    /// This is not a server acknowledgement or a physical print measurement.
    pub processed_bytes: u64,
    pub total_bytes: Option<u64>,
    pub phase: TransferPhase,
}

#[derive(Clone, Debug, Default)]
pub struct TransferMonitor(Arc<Mutex<TransferSnapshot>>);
impl TransferMonitor {
    pub fn snapshot(&self) -> TransferSnapshot {
        self.0.lock().unwrap_or_else(|e| e.into_inner()).clone()
    }
    fn update(&self, bytes: u64, total: Option<u64>, phase: TransferPhase) {
        let mut current = self.0.lock().unwrap_or_else(|e| e.into_inner());
        // A request body can finish an already-started read while its caller is
        // cancelling. Late producer progress must not replace the final outcome.
        // Preparing is the explicit start of a new transfer using this monitor.
        if phase != TransferPhase::Preparing
            && matches!(
                current.phase,
                TransferPhase::Complete | TransferPhase::Cancelled | TransferPhase::Failed
            )
        {
            return;
        }
        *current = TransferSnapshot {
            processed_bytes: bytes,
            total_bytes: total,
            phase,
        };
    }
    fn phase(&self, phase: TransferPhase) {
        self.0.lock().unwrap_or_else(|e| e.into_inner()).phase = phase;
    }
}

#[derive(Clone, Debug)]
pub struct UploadFile {
    pub path: PathBuf,
    pub file_name: String,
    pub field_name: String,
}

impl UploadFile {
    pub fn new(
        path: impl Into<PathBuf>,
        file_name: impl Into<String>,
        field_name: impl Into<String>,
    ) -> Result<Self, HttpError> {
        let file_name = file_name.into();
        let field_name = field_name.into();
        if file_name.is_empty()
            || file_name == "."
            || file_name == ".."
            || file_name.contains(['\0', '\r', '\n', '/', '\\'])
        {
            return Err(HttpError::Configuration(
                "upload destination must be a file name",
            ));
        }
        if field_name.is_empty() || field_name.contains(['\0', '\r', '\n']) {
            return Err(HttpError::Configuration("invalid multipart field name"));
        }
        Ok(Self {
            path: path.into(),
            file_name,
            field_name,
        })
    }
}

#[derive(Clone, Debug, Serialize, Deserialize, PartialEq, Eq)]
pub struct DownloadReceipt {
    pub bytes: u64,
}

impl HttpClient {
    pub fn new(
        base: &str,
        options: HttpOptions,
        headers: RequestHeaders,
    ) -> Result<Self, HttpError> {
        let base = Url::parse(base).map_err(|_| HttpError::Configuration("invalid base URL"))?;
        if !["http", "https"].contains(&base.scheme())
            || base.host_str().is_none()
            || !base.username().is_empty()
            || base.password().is_some()
            || base.query().is_some()
            || base.fragment().is_some()
        {
            return Err(HttpError::Configuration(
                "base URL must be HTTP(S), without userinfo, query or fragment",
            ));
        }
        if base.scheme() == "http" && !options.allow_plaintext {
            return Err(HttpError::Configuration(
                "plaintext HTTP requires explicit configuration",
            ));
        }
        if options.connect_timeout.is_zero()
            || options.request_timeout.is_zero()
            || options.read_timeout.is_zero()
            || options.max_response_bytes == 0
        {
            return Err(HttpError::Configuration(
                "timeouts and response limit must be positive",
            ));
        }
        let mut roots = rustls::RootCertStore::empty();
        roots.extend(webpki_roots::TLS_SERVER_ROOTS.iter().cloned());
        if !options.additional_ca_pem.is_empty() {
            let certs = rustls_pemfile::certs(&mut io::Cursor::new(&options.additional_ca_pem))
                .collect::<Result<Vec<_>, _>>()
                .map_err(|_| HttpError::Configuration("invalid CA PEM"))?;
            if certs.is_empty() {
                return Err(HttpError::Configuration("CA PEM contains no certificates"));
            }
            for cert in certs {
                roots
                    .add(cert)
                    .map_err(|_| HttpError::Configuration("invalid CA certificate"))?;
            }
        }
        let tls = rustls::ClientConfig::builder_with_provider(ring_provider())
            .with_safe_default_protocol_versions()
            .map_err(|_| HttpError::Configuration("TLS configuration"))?
            .with_root_certificates(roots)
            .with_no_client_auth();
        let client = Client::builder()
            .tls_backend_preconfigured(tls)
            .redirect(reqwest::redirect::Policy::none())
            .retry(reqwest::retry::never())
            .no_proxy()
            .connect_timeout(options.connect_timeout)
            .timeout(options.request_timeout)
            .read_timeout(options.read_timeout)
            .pool_max_idle_per_host(2)
            .user_agent("flashforge-sdk/0.1")
            .build()
            .map_err(network_error)?;
        Ok(Self {
            client,
            base,
            options,
            headers,
        })
    }

    pub fn headers(&self) -> RequestHeaders {
        self.headers.clone()
    }

    fn url(&self, route: &str) -> Result<Url, HttpError> {
        if !route.starts_with('/')
            || route.starts_with("//")
            || route.contains(['?', '#', '\r', '\n', '\0', '\\'])
        {
            return Err(HttpError::Configuration(
                "route must be an absolute path on the configured origin",
            ));
        }
        let mut url = self.base.clone();
        url.set_path(route);
        Ok(url)
    }

    fn signed_url(&self, reported_url: &str) -> Result<Url, HttpError> {
        if reported_url.len() > MAX_DOCUMENT_BYTES
            || reported_url.contains(['\r', '\n', '\0', '\\'])
        {
            return Err(HttpError::Configuration("invalid signed URL"));
        }
        let url =
            Url::parse(reported_url).map_err(|_| HttpError::Configuration("invalid signed URL"))?;
        if url.origin() != self.base.origin()
            || !url.username().is_empty()
            || url.password().is_some()
            || url.fragment().is_some()
        {
            return Err(HttpError::Configuration(
                "signed URL must use the configured origin without userinfo or fragment",
            ));
        }
        Ok(url)
    }

    async fn controlled<T>(
        &self,
        cancellation: &CancellationToken,
        operation: impl Future<Output = Result<T, HttpError>>,
    ) -> Result<T, HttpError> {
        if cancellation.is_cancelled() {
            return Err(HttpError::Cancelled {
                delivery: DeliveryCertainty::NotSent,
            });
        }
        tokio::select! {
            biased;
            result = tokio::time::timeout(self.options.request_timeout, operation) => result.unwrap_or(Err(HttpError::Timeout)),
            _ = wait_cancelled(cancellation) => Err(HttpError::Cancelled { delivery: DeliveryCertainty::Unknown }),
        }
    }

    async fn response(&self, response: reqwest::Response) -> Result<HttpResponse, HttpError> {
        let status = response.status().as_u16();
        if !(200..300).contains(&status) {
            return Err(HttpError::Status { status });
        }
        self.bounded_response_body(response).await
    }

    async fn bounded_response_body(
        &self,
        response: reqwest::Response,
    ) -> Result<HttpResponse, HttpError> {
        let status = response.status().as_u16();
        if response
            .content_length()
            .is_some_and(|n| n > self.options.max_response_bytes as u64)
        {
            return Err(HttpError::ResponseTooLarge {
                limit: self.options.max_response_bytes as u64,
            });
        }
        let mut stream = response.bytes_stream();
        let mut body = Vec::new();
        while let Some(chunk) = stream.next().await {
            let chunk = chunk.map_err(network_error)?;
            if chunk.len() > self.options.max_response_bytes.saturating_sub(body.len()) {
                return Err(HttpError::ResponseTooLarge {
                    limit: self.options.max_response_bytes as u64,
                });
            }
            body.extend_from_slice(&chunk);
        }
        Ok(HttpResponse { status, body })
    }

    /// Executes one explicit cloud request on this client's configured origin.
    /// Request-specific headers do not mutate the client's subsequent requests.
    /// Query-bearing routes are confined to this API; redirects remain disabled.
    pub async fn execute_cloud_request(
        &self,
        plan: &crate::cloud::CloudRequest,
        cancellation: &CancellationToken,
    ) -> Result<HttpResponse, HttpError> {
        self.execute_cloud_plan(plan, false, cancellation).await
    }

    async fn execute_cloud_plan(
        &self,
        plan: &crate::cloud::CloudRequest,
        oauth_errors: bool,
        cancellation: &CancellationToken,
    ) -> Result<HttpResponse, HttpError> {
        if plan.relative_path.len() > MAX_DOCUMENT_BYTES
            || plan.relative_path.contains(['#', '\r', '\n', '\0', '\\'])
        {
            return Err(HttpError::Configuration("invalid cloud request route"));
        }
        let (path, query) = plan
            .relative_path
            .split_once('?')
            .map_or((plan.relative_path.as_str(), None), |(path, query)| {
                (path, Some(query))
            });
        let mut url = self.url(path)?;
        url.set_query(query);
        let headers = RequestHeaders(Arc::new(RwLock::new(self.headers.snapshot()?)));
        for (name, value) in &plan.headers {
            // Normal service plans explicitly describe their JSON content type.
            // The transport sets this header after encoding; callers cannot use
            // the plan to override it or attach it to an empty-body request.
            if name.eq_ignore_ascii_case("content-type") {
                if plan.body_json.is_none() || value != "application/json" {
                    return Err(HttpError::Header(
                        "cloud content type must match its JSON body",
                    ));
                }
                continue;
            }
            headers.insert(name, value)?;
        }
        let method = match plan.method {
            crate::cloud::CloudMethod::Get => Method::GET,
            crate::cloud::CloudMethod::Post => Method::POST,
            crate::cloud::CloudMethod::Delete => Method::DELETE,
        };
        if method == Method::GET && plan.body_json.is_some() {
            return Err(HttpError::Configuration(
                "cloud GET requests cannot carry a JSON body",
            ));
        }
        let mut request = self
            .client
            .request(method, url)
            .headers(headers.snapshot()?);
        if let Some(body) = &plan.body_json {
            let bytes = serde_json::to_vec(body).map_err(|_| HttpError::Json)?;
            if bytes.len() > MAX_DOCUMENT_BYTES {
                return Err(CodecError::DocumentTooLarge {
                    actual: bytes.len(),
                    limit: MAX_DOCUMENT_BYTES,
                }
                .into());
            }
            request = request.header(CONTENT_TYPE, "application/json").body(bytes);
        }
        self.controlled(cancellation, async {
            let response = request.send().await.map_err(network_error)?;
            if oauth_errors && matches!(response.status().as_u16(), 400 | 401) {
                self.bounded_response_body(response).await
            } else {
                self.response(response).await
            }
        })
        .await
    }

    pub async fn cloud_password_token(
        &self,
        input: &crate::cloud::PasswordTokenRequest,
        cancellation: &CancellationToken,
    ) -> Result<CloudTokenResponse, HttpError> {
        let plan = crate::cloud::build_password_token_request(input)?;
        self.cloud_token(&plan, cancellation).await
    }

    pub async fn cloud_refresh_token(
        &self,
        input: &crate::cloud::RefreshTokenRequest,
        cancellation: &CancellationToken,
    ) -> Result<CloudTokenResponse, HttpError> {
        let plan = crate::cloud::build_refresh_token_request(input)?;
        self.cloud_token(&plan, cancellation).await
    }

    pub async fn cloud_sms_token(
        &self,
        input: &crate::cloud::SmsTokenRequest,
        cancellation: &CancellationToken,
    ) -> Result<CloudTokenResponse, HttpError> {
        let plan = crate::cloud::build_sms_token_request(input)?;
        self.cloud_token(&plan, cancellation).await
    }

    async fn cloud_token(
        &self,
        plan: &crate::cloud::CloudRequest,
        cancellation: &CancellationToken,
    ) -> Result<CloudTokenResponse, HttpError> {
        let response = self.execute_cloud_plan(plan, true, cancellation).await?;
        let outcome = crate::cloud::decode_token_response(&response.body)?;
        if !(200..300).contains(&response.status)
            && matches!(outcome, crate::cloud::TokenOutcome::Granted(_))
        {
            return Err(HttpError::Status {
                status: response.status,
            });
        }
        Ok(CloudTokenResponse {
            status: response.status,
            outcome,
        })
    }

    pub async fn get_json(
        &self,
        route: &str,
        cancellation: &CancellationToken,
    ) -> Result<HttpResponse, HttpError> {
        let request = self
            .client
            .request(Method::GET, self.url(route)?)
            .headers(self.headers.snapshot()?);
        self.controlled(cancellation, async {
            self.response(request.send().await.map_err(network_error)?)
                .await
        })
        .await
    }

    pub async fn post_json(
        &self,
        route: &str,
        value: &Value,
        cancellation: &CancellationToken,
    ) -> Result<HttpResponse, HttpError> {
        let body = serde_json::to_vec(value).map_err(|_| HttpError::Json)?;
        self.post_encoded_json(route, body, cancellation).await
    }

    pub async fn post_encoded_json(
        &self,
        route: &str,
        body: Vec<u8>,
        cancellation: &CancellationToken,
    ) -> Result<HttpResponse, HttpError> {
        if body.len() > MAX_DOCUMENT_BYTES {
            return Err(CodecError::DocumentTooLarge {
                actual: body.len(),
                limit: MAX_DOCUMENT_BYTES,
            }
            .into());
        }
        serde_json::from_slice::<Value>(&body).map_err(|_| HttpError::Json)?;
        let request = self
            .client
            .post(self.url(route)?)
            .headers(self.headers.snapshot()?)
            .header(CONTENT_TYPE, "application/json")
            .body(body);
        self.controlled(cancellation, async {
            self.response(request.send().await.map_err(network_error)?)
                .await
        })
        .await
    }

    pub async fn upload_multipart(
        &self,
        route: &str,
        file: &UploadFile,
        fields: &BTreeMap<String, String>,
        cancellation: &CancellationToken,
        monitor: &TransferMonitor,
    ) -> Result<HttpResponse, HttpError> {
        monitor.update(0, None, TransferPhase::Preparing);
        self.upload_part(
            route,
            file,
            fields,
            cancellation,
            monitor,
            UploadSegment {
                offset: 0,
                combined_total: None,
                phase: TransferPhase::Gcode,
                final_segment: true,
                expected_length: None,
            },
        )
        .await
    }

    /// Streams a signed object PUT on this client's configured origin. Account
    /// headers are deliberately not inherited by an object-store request.
    /// A successful response acknowledges the upload, not a submitted print.
    pub async fn upload_cloud_object(
        &self,
        plan: &crate::cloud_services::ObjectUploadPlan,
        path: &Path,
        expected_size: Option<u64>,
        cancellation: &CancellationToken,
        monitor: &TransferMonitor,
    ) -> Result<ObjectUploadReceipt, HttpError> {
        monitor.update(0, None, TransferPhase::Preparing);
        let result = self
            .controlled(cancellation, async {
                let url = self.signed_url(&plan.upload_url)?;
                if !plan.headers.is_empty() {
                    return Err(HttpError::Configuration(
                        "the verified object upload contract has no explicit headers",
                    ));
                }
                let input = tokio::fs::File::open(path).await.map_err(io_error)?;
                let metadata = input.metadata().await.map_err(io_error)?;
                if !metadata.is_file() {
                    return Err(HttpError::Configuration(
                        "upload source must be a regular file",
                    ));
                }
                let length = metadata.len();
                if expected_size.is_some_and(|size| size != length) {
                    return Err(HttpError::FileChanged);
                }
                monitor.update(0, Some(length), TransferPhase::Upload);
                let state = FileStream {
                    input,
                    length,
                    consumed: 0,
                    cancellation: cancellation.clone(),
                    monitor: monitor.clone(),
                    offset: 0,
                    total: length,
                    phase: TransferPhase::Upload,
                };
                let body = reqwest::Body::wrap_stream(read_file_stream(state));
                let response = self
                    .client
                    .put(url)
                    .header(reqwest::header::CONTENT_LENGTH, length.to_string())
                    .body(body)
                    .send()
                    .await
                    .map_err(network_error)?;
                monitor.phase(TransferPhase::AwaitingResponse);
                let response = self.response(response).await?;
                Ok(ObjectUploadReceipt {
                    status: response.status,
                    bytes: length,
                    object_key: plan.object_key.clone(),
                    storage_url: plan.storage_url.clone(),
                })
            })
            .await;
        monitor.phase(match &result {
            Ok(_) => TransferPhase::Complete,
            Err(HttpError::Cancelled { .. }) => TransferPhase::Cancelled,
            Err(_) => TransferPhase::Failed,
        });
        result
    }

    async fn upload_part(
        &self,
        route: &str,
        file: &UploadFile,
        fields: &BTreeMap<String, String>,
        cancellation: &CancellationToken,
        monitor: &TransferMonitor,
        segment: UploadSegment,
    ) -> Result<HttpResponse, HttpError> {
        let url = self.url(route)?;
        let headers = self.headers.snapshot()?;
        UploadFile::new(&file.path, &file.file_name, &file.field_name)?;
        let result = self
            .controlled(cancellation, async {
                let input = tokio::fs::File::open(&file.path).await.map_err(io_error)?;
                let metadata = input.metadata().await.map_err(io_error)?;
                if !metadata.is_file() {
                    return Err(HttpError::Configuration(
                        "upload source must be a regular file",
                    ));
                }
                let length = metadata.len();
                if segment
                    .expected_length
                    .is_some_and(|expected| expected != length)
                {
                    return Err(HttpError::FileChanged);
                }
                let total = segment.combined_total.unwrap_or(length);
                segment
                    .offset
                    .checked_add(length)
                    .filter(|n| *n <= total)
                    .ok_or(HttpError::SizeOverflow)?;
                monitor.update(segment.offset, Some(total), segment.phase);
                let state = FileStream {
                    input,
                    length,
                    consumed: 0,
                    cancellation: cancellation.clone(),
                    monitor: monitor.clone(),
                    offset: segment.offset,
                    total,
                    phase: segment.phase,
                };
                let stream = read_file_stream(state);
                let part = Part::stream_with_length(reqwest::Body::wrap_stream(stream), length)
                    .file_name(file.file_name.clone())
                    .mime_str("application/octet-stream")
                    .map_err(network_error)?;
                let mut form = Form::new();
                for (name, value) in fields {
                    form = form.text(name.clone(), value.clone());
                }
                form = form.part(file.field_name.clone(), part);
                let request = self.client.post(url).headers(headers).multipart(form);
                let response = request.send().await.map_err(network_error)?;
                monitor.phase(TransferPhase::AwaitingResponse);
                self.response(response).await
            })
            .await;
        monitor.phase(match &result {
            Ok(_) if segment.final_segment => TransferPhase::Complete,
            Ok(_) => TransferPhase::AwaitingResponse,
            Err(HttpError::Cancelled { .. }) => TransferPhase::Cancelled,
            Err(_) => TransferPhase::Failed,
        });
        result
    }

    /// Streams into a new destination. Existing files are never overwritten.
    pub async fn download_file(
        &self,
        route: &str,
        destination: &Path,
        max_bytes: u64,
        cancellation: &CancellationToken,
        monitor: &TransferMonitor,
    ) -> Result<DownloadReceipt, HttpError> {
        let request = self
            .client
            .get(self.url(route)?)
            .headers(self.headers.snapshot()?);
        self.download_request(request, destination, max_bytes, cancellation, monitor)
            .await
    }

    /// Streams a signed URL on this client's configured origin without inheriting
    /// account headers. The query is kept for signatures; redirects are disabled.
    pub async fn download_signed_file(
        &self,
        url: &str,
        destination: &Path,
        max_bytes: u64,
        cancellation: &CancellationToken,
        monitor: &TransferMonitor,
    ) -> Result<DownloadReceipt, HttpError> {
        let request = self.client.get(self.signed_url(url)?);
        self.download_request(request, destination, max_bytes, cancellation, monitor)
            .await
    }

    async fn download_request(
        &self,
        request: reqwest::RequestBuilder,
        destination: &Path,
        max_bytes: u64,
        cancellation: &CancellationToken,
        monitor: &TransferMonitor,
    ) -> Result<DownloadReceipt, HttpError> {
        monitor.update(0, None, TransferPhase::Preparing);
        if max_bytes == 0 {
            return Err(HttpError::Configuration("download limit must be positive"));
        }
        let result = self
            .controlled(cancellation, async {
                let response = request.send().await.map_err(network_error)?;
                let status = response.status().as_u16();
                if !(200..300).contains(&status) {
                    return Err(HttpError::Status { status });
                }
                let total = response.content_length();
                if total.is_some_and(|n| n > max_bytes) {
                    return Err(HttpError::ResponseTooLarge { limit: max_bytes });
                }
                let parent = destination
                    .parent()
                    .filter(|p| !p.as_os_str().is_empty())
                    .unwrap_or_else(|| Path::new("."));
                let temp = parent.join(format!(
                    ".flashforge-download-{}-{}.part",
                    std::process::id(),
                    TEMP_SEQUENCE.fetch_add(1, Ordering::Relaxed)
                ));
                // The cleanup owner is constructed inside the blocking operation.
                // If its await is cancelled, the abandoned result still owns cleanup.
                let mut staged = tokio::task::spawn_blocking(move || {
                    let output = std::fs::OpenOptions::new()
                        .write(true)
                        .create_new(true)
                        .open(&temp)
                        .map_err(io_error)?;
                    Ok::<_, HttpError>(StagedFile {
                        file: Some(output),
                        path: temp,
                    })
                })
                .await
                .map_err(|_| HttpError::FileWorker)??;
                let mut bytes = 0u64;
                monitor.update(0, total, TransferPhase::Download);
                let mut stream = response.bytes_stream();
                while let Some(chunk) = stream.next().await {
                    let chunk = chunk.map_err(network_error)?;
                    bytes = bytes
                        .checked_add(chunk.len() as u64)
                        .ok_or(HttpError::SizeOverflow)?;
                    if bytes > max_bytes {
                        return Err(HttpError::ResponseTooLarge { limit: max_bytes });
                    }
                    staged = tokio::task::spawn_blocking(move || {
                        staged
                            .file
                            .as_mut()
                            .expect("staged file remains open")
                            .write_all(&chunk)
                            .map_err(io_error)?;
                        Ok::<_, HttpError>(staged)
                    })
                    .await
                    .map_err(|_| HttpError::FileWorker)??;
                    monitor.update(bytes, total, TransferPhase::Download);
                }
                staged = tokio::task::spawn_blocking(move || {
                    let output = staged.file.as_mut().expect("staged file remains open");
                    output.flush().map_err(io_error)?;
                    output.sync_all().map_err(io_error)?;
                    Ok::<_, HttpError>(staged)
                })
                .await
                .map_err(|_| HttpError::FileWorker)??;
                Ok((staged, bytes))
            })
            .await;
        // Once the local atomic commit starts, retain its actual result even if
        // cancellation arrives. Dropping an async hard_link future could otherwise
        // report cancellation and create the final path later without a receipt.
        let result = match result {
            Ok((staged, _)) if cancellation.is_cancelled() => {
                drop(staged);
                Err(HttpError::Cancelled {
                    delivery: DeliveryCertainty::Unknown,
                })
            }
            Ok((mut staged, bytes)) => {
                let destination = destination.to_path_buf();
                tokio::task::spawn_blocking(move || {
                    drop(staged.file.take());
                    std::fs::hard_link(&staged.path, destination).map_err(io_error)?;
                    Ok(DownloadReceipt { bytes })
                })
                .await
                .map_err(|_| HttpError::FileWorker)?
            }
            Err(error) => Err(error),
        };
        monitor.phase(match &result {
            Ok(_) => TransferPhase::Complete,
            Err(HttpError::Cancelled { .. }) => TransferPhase::Cancelled,
            Err(_) => TransferPhase::Failed,
        });
        result
    }
}

/// Authenticated LAN HTTP operations recovered from FlashNetwork 3.4.3.
/// Credentials are private and redacted. Each upload gets an independent header map.
#[derive(Clone)]
pub struct LanClient {
    client: HttpClient,
    serial_number: String,
    check_code: String,
}

impl fmt::Debug for LanClient {
    fn fmt(&self, f: &mut fmt::Formatter<'_>) -> fmt::Result {
        f.debug_struct("LanClient")
            .field("client", &self.client)
            .field("credentials", &"[REDACTED]")
            .finish()
    }
}

impl LanClient {
    pub fn new(
        client: HttpClient,
        serial_number: impl Into<String>,
        check_code: impl Into<String>,
    ) -> Result<Self, HttpError> {
        let serial_number = serial_number.into();
        let check_code = check_code.into();
        for value in [&serial_number, &check_code] {
            if value.is_empty()
                || value.len() > u16::MAX as usize
                || HeaderValue::from_str(value).is_err()
            {
                return Err(HttpError::Configuration(
                    "LAN credentials must be nonempty header-compatible strings",
                ));
            }
        }
        Ok(Self {
            client,
            serial_number,
            check_code,
        })
    }

    fn general_body(&self) -> Value {
        serde_json::json!({"serialNumber": self.serial_number, "checkCode": self.check_code})
    }

    pub async fn product(
        &self,
        cancellation: &CancellationToken,
    ) -> Result<HttpResponse, HttpError> {
        self.client
            .post_json("/product", &self.general_body(), cancellation)
            .await
    }

    pub async fn gcode_list(
        &self,
        cancellation: &CancellationToken,
    ) -> Result<HttpResponse, HttpError> {
        self.client
            .post_json("/gcodeList", &self.general_body(), cancellation)
            .await
    }

    pub async fn product_typed(
        &self,
        cancellation: &CancellationToken,
    ) -> Result<crate::lan::LanProduct, HttpError> {
        let response = self.product(cancellation).await?;
        Ok(crate::lan::decode_product_response(&response.body)?)
    }

    pub async fn gcode_list_typed(
        &self,
        cancellation: &CancellationToken,
    ) -> Result<crate::lan::LanGcodeList, HttpError> {
        let response = self.gcode_list(cancellation).await?;
        Ok(crate::lan::decode_gcode_list_response(&response.body)?)
    }

    /// Explicit normal notification after a cloud bind has been acknowledged.
    /// This is not an authentication or ownership check and performs no bind.
    pub async fn notify_wan_bind(
        &self,
        cancellation: &CancellationToken,
    ) -> Result<HttpResponse, HttpError> {
        let body = crate::commands::encode_lan_wan_bind_notification(&self.serial_number)?;
        lan_general_response(
            self.client
                .post_encoded_json("/notifyWanBind", body, cancellation)
                .await?,
        )
    }

    /// Controls the device's current LAN job. The observed LAN contract uses an
    /// empty job ID here; connection/MQTT job commands retain their strict ID.
    pub async fn current_job_control(
        &self,
        action: crate::commands::JobAction,
        cancellation: &CancellationToken,
    ) -> Result<HttpResponse, HttpError> {
        let body = crate::commands::encode_lan_current_job_control(
            &self.serial_number,
            &self.check_code,
            action,
        )?;
        lan_general_response(
            self.client
                .post_encoded_json("/control", body, cancellation)
                .await?,
        )
    }

    pub async fn control(
        &self,
        command: &crate::commands::DeviceCommand,
        cancellation: &CancellationToken,
    ) -> Result<HttpResponse, HttpError> {
        let body =
            crate::commands::encode_lan_control(&self.serial_number, &self.check_code, command)?;
        lan_general_response(
            self.client
                .post_encoded_json("/control", body, cancellation)
                .await?,
        )
    }

    pub async fn print_gcode(
        &self,
        job: &crate::commands::LanPrintJob,
        cancellation: &CancellationToken,
    ) -> Result<HttpResponse, HttpError> {
        let body =
            crate::commands::encode_lan_print_job(&self.serial_number, &self.check_code, job)?;
        lan_general_response(
            self.client
                .post_encoded_json("/printGcode", body, cancellation)
                .await?,
        )
    }

    pub async fn gcode_thumbnail(
        &self,
        file_name: &str,
        cancellation: &CancellationToken,
    ) -> Result<HttpResponse, HttpError> {
        let body = crate::commands::encode_lan_thumbnail_request(
            &self.serial_number,
            &self.check_code,
            file_name,
        )?;
        self.client
            .post_encoded_json("/gcodeThumb", body, cancellation)
            .await
    }

    pub async fn detail(
        &self,
        cancellation: &CancellationToken,
    ) -> Result<crate::telemetry::DeviceTelemetry, HttpError> {
        let response = self
            .client
            .post_json("/detail", &self.general_body(), cancellation)
            .await?;
        let response = response.json()?;
        let code = response
            .get("code")
            .and_then(Value::as_i64)
            .ok_or(HttpError::DeviceEnvelope)?;
        if code != 0 {
            return Err(HttpError::DeviceRejected { code });
        }
        let detail = response
            .get("detail")
            .filter(|v| v.is_object())
            .ok_or(HttpError::DeviceEnvelope)?;
        let bytes = serde_json::to_vec(detail).map_err(|_| HttpError::Json)?;
        Ok(crate::telemetry::decode_extended_device_detail(
            crate::protocol::DeviceDetailDialect::LanHttp,
            &bytes,
        )?)
    }

    pub async fn gcode_thumbnail_typed(
        &self,
        file_name: &str,
        cancellation: &CancellationToken,
    ) -> Result<crate::lan::LanThumbnail, HttpError> {
        let response = self.gcode_thumbnail(file_name, cancellation).await?;
        Ok(crate::lan::decode_thumbnail_response(&response.body)?)
    }

    /// Streams one gcodeFile part. Print options and mappings are HTTP headers.
    /// The HTTP response alone does not prove print admission or execution.
    pub async fn upload_gcode(
        &self,
        request: &LanUpload,
        cancellation: &CancellationToken,
        monitor: &TransferMonitor,
    ) -> Result<HttpResponse, HttpError> {
        monitor.update(0, None, TransferPhase::Preparing);
        if cancellation.is_cancelled() {
            monitor.phase(TransferPhase::Cancelled);
            return Err(HttpError::Cancelled {
                delivery: DeliveryCertainty::NotSent,
            });
        }
        let preparation = self
            .client
            .controlled(cancellation, async {
                let metadata = tokio::fs::metadata(&request.path).await.map_err(io_error)?;
                if !metadata.is_file() {
                    return Err(HttpError::Configuration(
                        "upload source must be a regular file",
                    ));
                }
                Ok(metadata.len())
            })
            .await;
        let length = match preparation {
            Ok(length) => length,
            Err(error) => {
                transfer_failure(monitor, &error);
                return Err(error);
            }
        };
        let headers = RequestHeaders(Arc::new(RwLock::new(self.client.headers.snapshot()?)));
        for (name, value) in [
            ("serialNumber", self.serial_number.clone()),
            ("checkCode", self.check_code.clone()),
            ("fileSize", length.to_string()),
            ("printNow", request.options.print_now.to_string()),
            (
                "levelingBeforePrint",
                request.options.leveling_before_print.to_string(),
            ),
            (
                "flowCalibration",
                request.options.flow_calibration.to_string(),
            ),
            (
                "firstLayerInspection",
                request.options.first_layer_inspection.to_string(),
            ),
            (
                "timeLapseVideo",
                request.options.time_lapse_video.to_string(),
            ),
            (
                "useMatlStation",
                request.options.use_material_station.to_string(),
            ),
            ("gcodeToolCnt", request.gcode_tool_count.to_string()),
            (
                "materialMappings",
                crate::protocol::encode_material_mappings(
                    crate::protocol::MaterialMappingDialect::Lan,
                    &request.material_mappings,
                )
                .to_string(),
            ),
        ] {
            headers.insert(name, &value)?;
        }
        let mut client = self.client.clone();
        client.headers = headers;
        let file = UploadFile::new(&request.path, &request.file_name, "gcodeFile")?;
        let result = client
            .upload_part(
                "/uploadGcode",
                &file,
                &BTreeMap::new(),
                cancellation,
                monitor,
                UploadSegment {
                    offset: 0,
                    combined_total: None,
                    phase: TransferPhase::Gcode,
                    final_segment: true,
                    expected_length: Some(length),
                },
            )
            .await?;
        let result = lan_general_response(result);
        if result.is_err() {
            monitor.phase(TransferPhase::Failed);
        }
        result
    }
}

#[derive(Clone, Debug, Serialize, Deserialize)]
pub struct LanUpload {
    pub path: PathBuf,
    pub file_name: String,
    pub options: PrintOptions,
    pub gcode_tool_count: u32,
    pub material_mappings: Vec<MaterialMapping>,
}

/// OAuth rejection is returned as a typed remote outcome. The HTTP status is
/// retained; a failed HTTP response can never produce a granted token outcome.
#[derive(Clone, Debug, Serialize, Deserialize, PartialEq, Eq)]
pub struct CloudTokenResponse {
    pub status: u16,
    pub outcome: crate::cloud::TokenOutcome,
}

#[derive(Clone, Serialize, Deserialize, PartialEq, Eq)]
pub struct ObjectUploadReceipt {
    pub status: u16,
    pub bytes: u64,
    pub object_key: String,
    pub storage_url: String,
}
impl fmt::Debug for ObjectUploadReceipt {
    fn fmt(&self, f: &mut fmt::Formatter<'_>) -> fmt::Result {
        f.debug_struct("ObjectUploadReceipt")
            .field("status", &self.status)
            .field("bytes", &self.bytes)
            .finish_non_exhaustive()
    }
}

fn lan_general_response(response: HttpResponse) -> Result<HttpResponse, HttpError> {
    let body = response.json()?;
    let code = body
        .get("code")
        .and_then(Value::as_i64)
        .ok_or(HttpError::DeviceEnvelope)?;
    if code != 0 {
        return Err(HttpError::DeviceRejected { code });
    }
    Ok(response)
}

fn transfer_failure(monitor: &TransferMonitor, error: &HttpError) {
    monitor.phase(if matches!(error, HttpError::Cancelled { .. }) {
        TransferPhase::Cancelled
    } else {
        TransferPhase::Failed
    });
}

#[derive(Clone, Copy)]
struct UploadSegment {
    offset: u64,
    combined_total: Option<u64>,
    phase: TransferPhase,
    final_segment: bool,
    expected_length: Option<u64>,
}
struct FileStream {
    input: tokio::fs::File,
    length: u64,
    consumed: u64,
    cancellation: CancellationToken,
    monitor: TransferMonitor,
    offset: u64,
    total: u64,
    phase: TransferPhase,
}

fn read_file_stream(
    state: FileStream,
) -> impl futures_util::Stream<Item = io::Result<Bytes>> + Send {
    stream::try_unfold(state, |mut state| async move {
        if state.cancellation.is_cancelled() {
            return Err(io::Error::new(io::ErrorKind::Interrupted, "cancelled"));
        }
        if state.consumed == state.length {
            if state.input.metadata().await?.len() != state.length {
                return Err(io::Error::new(
                    io::ErrorKind::InvalidData,
                    "file size changed",
                ));
            }
            return Ok(None);
        }
        let capacity = (state.length - state.consumed).min(CHUNK_BYTES as u64) as usize;
        let mut chunk = vec![0; capacity];
        let read = state.input.read(&mut chunk).await?;
        if read == 0 {
            return Err(io::Error::new(
                io::ErrorKind::UnexpectedEof,
                "file shortened",
            ));
        }
        chunk.truncate(read);
        state.consumed += read as u64;
        state.monitor.update(
            state.offset + state.consumed,
            Some(state.total),
            state.phase,
        );
        Ok(Some((Bytes::from(chunk), state)))
    })
}
// Windows requires the file handle to close before the staging file is removed.
// A failed create_new never constructs this owner, so another file is not deleted.
struct StagedFile {
    file: Option<std::fs::File>,
    path: PathBuf,
}
impl Drop for StagedFile {
    fn drop(&mut self) {
        drop(self.file.take());
        let _ = std::fs::remove_file(&self.path);
    }
}

async fn wait_cancelled(token: &CancellationToken) {
    while !token.is_cancelled() {
        tokio::time::sleep(Duration::from_millis(10)).await;
    }
}

// Select the portable ring backend explicitly. rustls 0.23 retains this API but
// newer patch releases deprecate its non-PQ default; the SDK does not claim PQ TLS.
#[allow(deprecated)]
fn ring_provider() -> Arc<rustls::crypto::CryptoProvider> {
    Arc::new(rustls::crypto::ring::default_provider())
}

/// Configured form upload. Authorization fields must come from the host's
/// authenticated configuration; this type invents no signing keys or policy.
pub struct MultipartTarget {
    pub client: HttpClient,
    pub route: String,
    pub fields: BTreeMap<String, String>,
}

/// Uploads G-code first, then thumbnail, preserving the first failure and
/// cumulative file-byte progress. Each target has its own scoped credentials.
pub async fn upload_cloud_pair(
    gcode_target: &MultipartTarget,
    gcode: &UploadFile,
    thumbnail_target: &MultipartTarget,
    thumbnail: &UploadFile,
    cancellation: &CancellationToken,
    monitor: &TransferMonitor,
) -> Result<(HttpResponse, HttpResponse), HttpError> {
    monitor.update(0, None, TransferPhase::Preparing);
    if cancellation.is_cancelled() {
        monitor.phase(TransferPhase::Cancelled);
        return Err(HttpError::Cancelled {
            delivery: DeliveryCertainty::NotSent,
        });
    }
    let preparation = gcode_target
        .client
        .controlled(cancellation, async {
            let gcode_metadata = tokio::fs::metadata(&gcode.path).await.map_err(io_error)?;
            let thumbnail_metadata = tokio::fs::metadata(&thumbnail.path)
                .await
                .map_err(io_error)?;
            if !gcode_metadata.is_file() || !thumbnail_metadata.is_file() {
                return Err(HttpError::Configuration(
                    "upload source must be a regular file",
                ));
            }
            let gcode_size = gcode_metadata.len();
            let thumbnail_size = thumbnail_metadata.len();
            let total = gcode_size
                .checked_add(thumbnail_size)
                .ok_or(HttpError::SizeOverflow)?;
            Ok((gcode_size, thumbnail_size, total))
        })
        .await;
    let (gcode_size, thumbnail_size, total) = match preparation {
        Ok(sizes) => sizes,
        Err(error) => {
            transfer_failure(monitor, &error);
            return Err(error);
        }
    };
    let first = gcode_target
        .client
        .upload_part(
            &gcode_target.route,
            gcode,
            &gcode_target.fields,
            cancellation,
            monitor,
            UploadSegment {
                offset: 0,
                combined_total: Some(total),
                phase: TransferPhase::Gcode,
                final_segment: false,
                expected_length: Some(gcode_size),
            },
        )
        .await?;
    let second = thumbnail_target
        .client
        .upload_part(
            &thumbnail_target.route,
            thumbnail,
            &thumbnail_target.fields,
            cancellation,
            monitor,
            UploadSegment {
                offset: gcode_size,
                combined_total: Some(total),
                phase: TransferPhase::Thumbnail,
                final_segment: true,
                expected_length: Some(thumbnail_size),
            },
        )
        .await
        .map_err(|cause| {
            transfer_failure(monitor, &cause);
            HttpError::PartialUpload {
                gcode_status: first.status,
                cause: Box::new(cause),
            }
        })?;
    Ok((first, second))
}
