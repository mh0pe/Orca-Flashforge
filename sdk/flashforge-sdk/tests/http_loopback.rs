#![cfg(feature = "http")]

use flashforge_sdk::http::{
    HttpClient, HttpError, HttpOptions, LanClient, LanUpload, MultipartTarget, RequestHeaders,
    TransferMonitor, TransferPhase, UploadFile, upload_cloud_pair,
};
use flashforge_sdk::models::PrintOptions;
use flashforge_sdk::transport::{CancellationToken, DeliveryCertainty};
use serde_json::{Value, json};
use std::{
    collections::BTreeMap,
    io::{Read, Write},
    net::{TcpListener, TcpStream},
    path::PathBuf,
    sync::{
        Arc,
        atomic::{AtomicU64, Ordering},
        mpsc,
    },
    thread,
    time::{Duration, Instant},
};

static TEMP_ID: AtomicU64 = AtomicU64::new(1);
struct TempDir(PathBuf);
impl TempDir {
    fn new() -> Self {
        let p = std::env::temp_dir().join(format!(
            "ff-http-test-{}-{}",
            std::process::id(),
            TEMP_ID.fetch_add(1, Ordering::Relaxed)
        ));
        std::fs::create_dir(&p).unwrap();
        Self(p)
    }
}
impl Drop for TempDir {
    fn drop(&mut self) {
        let _ = std::fs::remove_dir_all(&self.0);
    }
}

struct Request {
    line: String,
    headers: BTreeMap<String, String>,
    body: Vec<u8>,
}
fn read_request(stream: &mut impl Read) -> Request {
    let mut bytes = Vec::new();
    while !bytes.ends_with(b"\r\n\r\n") {
        let mut byte = [0];
        stream.read_exact(&mut byte).unwrap();
        bytes.push(byte[0]);
        assert!(bytes.len() < 64 * 1024);
    }
    let head = String::from_utf8(bytes).unwrap();
    let mut lines = head.split("\r\n");
    let line = lines.next().unwrap().to_owned();
    let mut headers = BTreeMap::new();
    for line in lines.filter(|s| !s.is_empty()) {
        let (key, value) = line.split_once(':').unwrap();
        headers.insert(key.to_ascii_lowercase(), value.trim().to_owned());
    }
    let length = headers
        .get("content-length")
        .map_or(0, |s| s.parse().unwrap());
    assert!(length < 2 * 1024 * 1024);
    let mut body = vec![0; length];
    stream.read_exact(&mut body).unwrap();
    Request {
        line,
        headers,
        body,
    }
}
fn accept(listener: &TcpListener) -> TcpStream {
    listener.set_nonblocking(true).unwrap();
    let deadline = Instant::now() + Duration::from_secs(5);
    loop {
        match listener.accept() {
            Ok((stream, _)) => {
                // BSD/macOS may inherit the listener's nonblocking mode.
                stream.set_nonblocking(false).unwrap();
                stream
                    .set_read_timeout(Some(Duration::from_secs(3)))
                    .unwrap();
                stream
                    .set_write_timeout(Some(Duration::from_secs(3)))
                    .unwrap();
                return stream;
            }
            Err(e) if e.kind() == std::io::ErrorKind::WouldBlock => {
                assert!(Instant::now() < deadline, "test server accept timed out");
                thread::sleep(Duration::from_millis(2));
            }
            Err(e) => panic!("accept: {e}"),
        }
    }
}
fn listener() -> (TcpListener, String) {
    let listener = TcpListener::bind("127.0.0.1:0").unwrap();
    let base = format!("http://{}", listener.local_addr().unwrap());
    (listener, base)
}
fn respond(stream: &mut impl Write, status: u16, body: &[u8]) {
    write!(stream,"HTTP/1.1 {status} Test\r\nContent-Length: {}\r\nConnection: close\r\nContent-Type: application/json\r\n\r\n",body.len()).unwrap();
    stream.write_all(body).unwrap();
    stream.flush().unwrap();
}
fn options() -> HttpOptions {
    HttpOptions {
        allow_plaintext: true,
        connect_timeout: Duration::from_secs(2),
        request_timeout: Duration::from_secs(3),
        read_timeout: Duration::from_secs(2),
        ..HttpOptions::default()
    }
}
fn client(base: &str) -> HttpClient {
    HttpClient::new(base, options(), RequestHeaders::new()).unwrap()
}
fn runtime() -> tokio::runtime::Runtime {
    tokio::runtime::Builder::new_current_thread()
        .enable_all()
        .build()
        .unwrap()
}

#[test]
fn cloud_oauth_queries_preserve_empty_body_and_typed_http_rejection() {
    use flashforge_sdk::cloud::{PasswordTokenRequest, RefreshTokenRequest, TokenOutcome};
    let (listener, base) = listener();
    let server = thread::spawn(move || {
        let mut stream = accept(&listener);
        let request = read_request(&mut stream);
        assert_eq!(
            request.line,
            "POST /oauth/token?grant_type=password&scope=*&password_type=password&client_id=fixture%20app&username=name%2Btag%40example.invalid&password=fixture%26password HTTP/1.1"
        );
        assert_eq!(request.headers["accept-language"], "en");
        assert!(request.body.is_empty());
        respond(&mut stream, 200, br#"{"access_token":"fixture-access","refresh_token":"fixture-refresh","expires_in":60}"#);
        let mut stream = accept(&listener);
        let request = read_request(&mut stream);
        assert_eq!(
            request.line,
            "POST /oauth/token?grant_type=refresh_token&client_id=fixture%20app&refresh_token=fixture%2Brefresh HTTP/1.1"
        );
        assert!(request.body.is_empty());
        respond(
            &mut stream,
            401,
            br#"{"error":"invalid_grant","error_description":"fixture rejection"}"#,
        );
        let mut stream = accept(&listener);
        read_request(&mut stream);
        respond(
            &mut stream,
            400,
            br#"{"access_token":"untrusted","refresh_token":"untrusted","expires_in":60}"#,
        );
    });
    let client = client(&base);
    let cancel = CancellationToken::new();
    let password = PasswordTokenRequest {
        oauth_client_id: "fixture app".into(),
        user_name: "name+tag@example.invalid".into(),
        password: "fixture&password".into(),
        language: "en".into(),
        user_agent: "SDK fixture".into(),
    };
    let refresh = RefreshTokenRequest {
        oauth_client_id: "fixture app".into(),
        refresh_token: "fixture+refresh".into(),
        language: "en".into(),
        user_agent: "SDK fixture".into(),
    };
    let runtime = runtime();
    let granted = runtime
        .block_on(client.cloud_password_token(&password, &cancel))
        .unwrap();
    assert_eq!(granted.status, 200);
    assert!(matches!(granted.outcome, TokenOutcome::Granted(_)));
    let rejected = runtime
        .block_on(client.cloud_refresh_token(&refresh, &cancel))
        .unwrap();
    assert_eq!(rejected.status, 401);
    let TokenOutcome::Rejected(failure) = rejected.outcome else {
        panic!("rejection expected");
    };
    assert_eq!(failure.error, "invalid_grant");
    assert!(matches!(
        runtime.block_on(client.cloud_refresh_token(&refresh, &cancel)),
        Err(HttpError::Status { status: 400 })
    ));
    server.join().unwrap();
}

#[test]
fn cloud_request_headers_do_not_modify_later_requests_or_escape_the_origin() {
    use flashforge_sdk::cloud::{
        CloudMethod, CloudRequest, CreatorProfileRequest, build_creator_profile_request,
    };
    let (listener, base) = listener();
    let server = thread::spawn(move || {
        let mut stream = accept(&listener);
        let request = read_request(&mut stream);
        assert_eq!(request.line, "GET /api/v3/creator/self/profile HTTP/1.1");
        assert_eq!(request.headers["authorization"], "Bearer fixture-token");
        respond(&mut stream, 200, br#"{"uid":"fixture-user"}"#);
        let mut stream = accept(&listener);
        let request = read_request(&mut stream);
        assert_eq!(request.line, "GET /after HTTP/1.1");
        assert!(!request.headers.contains_key("authorization"));
        respond(&mut stream, 200, b"{}");
    });
    let client = client(&base);
    let cancel = CancellationToken::new();
    let runtime = runtime();
    let plan = build_creator_profile_request(&CreatorProfileRequest {
        access_token: "fixture-token".into(),
        user_agent: "SDK fixture".into(),
    })
    .unwrap();
    runtime
        .block_on(client.execute_cloud_request(&plan, &cancel))
        .unwrap();
    runtime
        .block_on(client.get_json("/after", &cancel))
        .unwrap();
    for path in [
        "https://example.invalid/query",
        "//example.invalid/query",
        "/query?x=1#fragment",
        "/query?bad\r\nheader",
    ] {
        let plan = CloudRequest {
            method: CloudMethod::Get,
            relative_path: path.into(),
            headers: BTreeMap::new(),
            body_json: None,
        };
        assert!(matches!(
            runtime.block_on(client.execute_cloud_request(&plan, &cancel)),
            Err(HttpError::Configuration(_))
        ));
    }
    let mut forbidden = plan.clone();
    forbidden
        .headers
        .insert("host".into(), "example.invalid".into());
    assert!(matches!(
        runtime.block_on(client.execute_cloud_request(&forbidden, &cancel)),
        Err(HttpError::Header(_))
    ));
    server.join().unwrap();
}

#[test]
fn signed_download_preserves_the_query_and_excludes_account_headers() {
    let dir = TempDir::new();
    let destination = dir.0.join("video.bin");
    let (listener, base) = listener();
    let server = thread::spawn(move || {
        let mut stream = accept(&listener);
        let request = read_request(&mut stream);
        assert_eq!(
            request.line,
            "GET /video.bin?key=a%2Bb&signature=fixture HTTP/1.1"
        );
        assert!(!request.headers.contains_key("authorization"));
        assert!(!request.headers.contains_key("token"));
        assert!(!request.headers.contains_key("clientid"));
        respond(&mut stream, 200, b"fixture video");
    });
    let headers = RequestHeaders::bearer("fixture-account").unwrap();
    headers.insert("token", "fixture-account").unwrap();
    headers.insert("clientId", "fixture-client").unwrap();
    let client = HttpClient::new(&base, options(), headers).unwrap();
    let runtime = runtime();
    let cancel = CancellationToken::new();
    let monitor = TransferMonitor::default();
    for url in [
        "https://other.example.invalid/video",
        "http://user:secret@127.0.0.1/video",
        &format!("{base}/video#fragment"),
    ] {
        assert!(matches!(
            runtime.block_on(client.download_signed_file(
                url,
                &destination,
                1024,
                &cancel,
                &monitor
            )),
            Err(HttpError::Configuration(_))
        ));
    }
    assert!(!destination.exists());
    let receipt = runtime
        .block_on(client.download_signed_file(
            &format!("{base}/video.bin?key=a%2Bb&signature=fixture"),
            &destination,
            1024,
            &cancel,
            &monitor,
        ))
        .unwrap();
    assert_eq!(receipt.bytes, 13);
    assert_eq!(std::fs::read(&destination).unwrap(), b"fixture video");
    assert_eq!(monitor.snapshot().phase, TransferPhase::Complete);
    server.join().unwrap();
}

#[test]
fn verified_cloud_json_plans_execute_without_allowing_content_type_overrides() {
    use flashforge_sdk::{cloud, cloud_services};
    let (listener, base) = listener();
    let server = thread::spawn(move || {
        for (method, path, expected) in [
            (
                "POST",
                "/api/v2/external/shop-center/apps/user_relation",
                json!({"email":"fixture@example.invalid"}),
            ),
            (
                "DELETE",
                "/api/v2/external/truck/device/delete",
                json!({"id":"fixture-device"}),
            ),
        ] {
            let mut stream = accept(&listener);
            let request = read_request(&mut stream);
            assert_eq!(request.line, format!("{method} {path} HTTP/1.1"));
            assert_eq!(request.headers["content-type"], "application/json");
            assert_eq!(request.headers["token"], "fixture-token");
            assert_eq!(
                serde_json::from_slice::<Value>(&request.body).unwrap(),
                expected
            );
            respond(&mut stream, 200, br#"{"code":0}"#);
        }
    });
    let client = client(&base);
    let runtime = runtime();
    let cancel = CancellationToken::new();
    let session = cloud::CloudSession {
        client_id: "fixture-client".into(),
        access_token: "fixture-token".into(),
        user_agent: "SDK fixture".into(),
    };
    let plan =
        cloud_services::build_account_relationship_request(&session, "fixture@example.invalid")
            .unwrap();
    for (body, content_type) in [(None, "application/json"), (Some(json!({})), "text/plain")] {
        let mut invalid = plan.clone();
        invalid
            .headers
            .retain(|name, _| !name.eq_ignore_ascii_case("content-type"));
        invalid
            .headers
            .insert("cOnTeNt-TyPe".into(), content_type.into());
        invalid.body_json = body;
        assert!(matches!(
            runtime.block_on(client.execute_cloud_request(&invalid, &cancel)),
            Err(HttpError::Header(_))
        ));
    }
    runtime
        .block_on(client.execute_cloud_request(&plan, &cancel))
        .unwrap();
    let plan = cloud_services::build_unbind_device_request(
        &session,
        &flashforge_sdk::models::DeviceId::new("fixture-device").unwrap(),
    )
    .unwrap();
    runtime
        .block_on(client.execute_cloud_request(&plan, &cancel))
        .unwrap();
    server.join().unwrap();
}

#[test]
fn signed_object_upload_is_raw_put_and_never_inherits_account_headers() {
    use flashforge_sdk::cloud_services::{ObjectUploadMethod, ObjectUploadPlan};
    let directory = TempDir::new();
    let path = directory.0.join("fixture.gcode");
    let content = b"G1 X1.0 Y2.0\n".repeat(12000);
    std::fs::write(&path, &content).unwrap();
    let (listener, base) = listener();
    let expected = content.clone();
    let server = thread::spawn(move || {
        let mut stream = accept(&listener);
        let request = read_request(&mut stream);
        assert_eq!(
            request.line,
            "PUT /objects/fixture?signature=a%2Fb%2Bc HTTP/1.1"
        );
        assert_eq!(request.body, expected);
        assert!(!request.headers.contains_key("authorization"));
        assert!(!request.headers.contains_key("token"));
        assert!(!request.headers.contains_key("content-type"));
        assert_eq!(
            request.headers["content-length"],
            expected.len().to_string()
        );
        respond(&mut stream, 204, b"");
    });
    let credentials = RequestHeaders::bearer("synthetic-account-token").unwrap();
    credentials
        .insert("token", "synthetic-device-token")
        .unwrap();
    let client = HttpClient::new(&base, options(), credentials).unwrap();
    let plan = ObjectUploadPlan {
        method: ObjectUploadMethod::Put,
        object_key: "opaque-key".into(),
        upload_url: format!("{base}/objects/fixture?signature=a%2Fb%2Bc"),
        storage_url: "https://storage.invalid/opaque-key".into(),
        headers: BTreeMap::new(),
    };
    let monitor = TransferMonitor::default();
    let receipt = runtime()
        .block_on(client.upload_cloud_object(
            &plan,
            &path,
            Some(content.len() as u64),
            &CancellationToken::new(),
            &monitor,
        ))
        .unwrap();
    assert_eq!(receipt.status, 204);
    assert_eq!(receipt.bytes, content.len() as u64);
    assert_eq!(receipt.storage_url, plan.storage_url);
    assert!(!format!("{receipt:?}").contains("opaque-key"));
    assert_eq!(monitor.snapshot().phase, TransferPhase::Complete);
    assert_eq!(monitor.snapshot().processed_bytes, content.len() as u64);
    server.join().unwrap();
}

#[test]
fn signed_object_upload_rejects_origin_headers_size_and_precancellation_before_send() {
    use flashforge_sdk::cloud_services::{ObjectUploadMethod, ObjectUploadPlan};
    let directory = TempDir::new();
    let path = directory.0.join("fixture.bin");
    std::fs::write(&path, b"fixture").unwrap();
    let (listener, base) = listener();
    listener.set_nonblocking(true).unwrap();
    let client = client(&base);
    let plan = ObjectUploadPlan {
        method: ObjectUploadMethod::Put,
        object_key: "fixture".into(),
        upload_url: format!("{base}/object"),
        storage_url: "https://storage.invalid/fixture".into(),
        headers: BTreeMap::new(),
    };
    let cancel = CancellationToken::new();
    let monitor = TransferMonitor::default();
    let runtime = runtime();
    let mut foreign = plan.clone();
    foreign.upload_url = "https://example.invalid/object".into();
    assert!(matches!(
        runtime.block_on(client.upload_cloud_object(&foreign, &path, None, &cancel, &monitor)),
        Err(HttpError::Configuration(_))
    ));
    let mut with_headers = plan.clone();
    with_headers
        .headers
        .insert("Authorization".into(), "synthetic".into());
    assert!(matches!(
        runtime.block_on(client.upload_cloud_object(&with_headers, &path, None, &cancel, &monitor)),
        Err(HttpError::Configuration(_))
    ));
    assert!(matches!(
        runtime.block_on(client.upload_cloud_object(&plan, &path, Some(1), &cancel, &monitor)),
        Err(HttpError::FileChanged)
    ));
    cancel.cancel();
    assert!(matches!(
        runtime.block_on(client.upload_cloud_object(&plan, &path, None, &cancel, &monitor)),
        Err(HttpError::Cancelled {
            delivery: DeliveryCertainty::NotSent
        })
    ));
    assert_eq!(monitor.snapshot().phase, TransferPhase::Cancelled);
    assert!(
        matches!(listener.accept(), Err(error) if error.kind() == std::io::ErrorKind::WouldBlock)
    );
}

#[test]
fn signed_object_upload_cancellation_after_transmission_retains_unknown_outcome() {
    use flashforge_sdk::cloud_services::{ObjectUploadMethod, ObjectUploadPlan};
    let directory = TempDir::new();
    let path = directory.0.join("fixture.bin");
    std::fs::write(&path, b"fixture").unwrap();
    let (listener, base) = listener();
    let (received, receive) = mpsc::sync_channel(1);
    let (release, released) = mpsc::sync_channel(1);
    let server = thread::spawn(move || {
        let mut stream = accept(&listener);
        assert_eq!(read_request(&mut stream).body, b"fixture");
        stream
            .write_all(b"HTTP/1.1 200 OK\r\nContent-Length: 10\r\nConnection: close\r\n\r\n{")
            .unwrap();
        stream.flush().unwrap();
        received.send(()).unwrap();
        released.recv_timeout(Duration::from_secs(3)).unwrap();
    });
    let client = client(&base);
    let plan = ObjectUploadPlan {
        method: ObjectUploadMethod::Put,
        object_key: "fixture".into(),
        upload_url: format!("{base}/object"),
        storage_url: "https://storage.invalid/fixture".into(),
        headers: BTreeMap::new(),
    };
    let cancellation = CancellationToken::new();
    let cancel = cancellation.clone();
    let cancelling = thread::spawn(move || {
        receive.recv_timeout(Duration::from_secs(3)).unwrap();
        cancel.cancel();
    });
    let monitor = TransferMonitor::default();
    let result =
        runtime().block_on(client.upload_cloud_object(&plan, &path, None, &cancellation, &monitor));
    assert!(matches!(
        result,
        Err(HttpError::Cancelled {
            delivery: DeliveryCertainty::Unknown
        })
    ));
    assert_eq!(monitor.snapshot().phase, TransferPhase::Cancelled);
    release.send(()).unwrap();
    cancelling.join().unwrap();
    server.join().unwrap();
}

#[test]
fn headers_are_scoped_rotatable_and_redacted() {
    let (listener, base) = listener();
    let server = thread::spawn(move || {
        for token in ["Bearer initial-synthetic", "Bearer rotated-synthetic"] {
            let mut stream = accept(&listener);
            let request = read_request(&mut stream);
            assert_eq!(request.line, "POST /query HTTP/1.1");
            assert_eq!(request.headers["authorization"], token);
            assert_eq!(request.headers["content-type"], "application/json");
            assert_eq!(
                serde_json::from_slice::<Value>(&request.body).unwrap(),
                json!({"query":1})
            );
            respond(&mut stream, 200, b"{\"code\":0}");
        }
    });
    let headers = RequestHeaders::bearer("initial-synthetic").unwrap();
    let client = HttpClient::new(&base, options(), headers.clone()).unwrap();
    assert!(!format!("{headers:?} {client:?}").contains("initial-synthetic"));
    runtime().block_on(async {
        client
            .post_json("/query", &json!({"query":1}), &CancellationToken::new())
            .await
            .unwrap();
        headers.replace_bearer("rotated-synthetic").unwrap();
        client
            .post_json("/query", &json!({"query":1}), &CancellationToken::new())
            .await
            .unwrap();
    });
    server.join().unwrap();
}

#[test]
fn plaintext_and_header_injection_require_valid_configuration() {
    assert!(matches!(
        HttpClient::new(
            "http://127.0.0.1",
            HttpOptions::default(),
            RequestHeaders::new()
        ),
        Err(HttpError::Configuration(_))
    ));
    assert!(
        HttpClient::new(
            "https://user:password@example.invalid",
            HttpOptions::default(),
            RequestHeaders::new()
        )
        .is_err()
    );
    let headers = RequestHeaders::new();
    assert!(headers.insert("host", "example.invalid").is_err());
    assert!(headers.insert("x-test", "a\r\nb").is_err());
    assert!(UploadFile::new("anything", "../file.gcode", "file").is_err());
    let c = client("http://127.0.0.1:1");
    for route in [
        "//example.invalid/",
        "https://example.invalid/",
        "/path?token=secret",
    ] {
        assert!(matches!(
            runtime().block_on(c.get_json(route, &CancellationToken::new())),
            Err(HttpError::Configuration(_))
        ));
    }
}

#[test]
fn redirect_is_returned_without_forwarding_credentials() {
    let (origin, base) = listener();
    let (other, other_base) = listener();
    other.set_nonblocking(true).unwrap();
    let server = thread::spawn(move || {
        let mut stream = accept(&origin);
        read_request(&mut stream);
        write!(stream,"HTTP/1.1 302 Found\r\nLocation: {other_base}/stolen\r\nContent-Length: 0\r\nConnection: close\r\n\r\n").unwrap();
    });
    let c = HttpClient::new(
        &base,
        options(),
        RequestHeaders::bearer("synthetic-private").unwrap(),
    )
    .unwrap();
    assert!(matches!(
        runtime().block_on(c.get_json("/redirect", &CancellationToken::new())),
        Err(HttpError::Status { status: 302 })
    ));
    server.join().unwrap();
    assert_eq!(
        other.accept().unwrap_err().kind(),
        std::io::ErrorKind::WouldBlock
    );
}

#[test]
fn bounds_cover_declared_and_chunked_response_bodies() {
    for chunked in [false, true] {
        let (listener, base) = listener();
        let server = thread::spawn(move || {
            let mut stream = accept(&listener);
            read_request(&mut stream);
            if chunked {
                stream.write_all(b"HTTP/1.1 200 OK\r\nTransfer-Encoding: chunked\r\nConnection: close\r\n\r\n10\r\n0123456789abcdef\r\n10\r\n0123456789abcdef\r\n0\r\n\r\n").unwrap();
            } else {
                respond(&mut stream, 200, b"01234567890123456789012345678901");
            }
        });
        let c = HttpClient::new(
            &base,
            HttpOptions {
                max_response_bytes: 20,
                ..options()
            },
            RequestHeaders::new(),
        )
        .unwrap();
        assert!(matches!(
            runtime().block_on(c.get_json("/large", &CancellationToken::new())),
            Err(HttpError::ResponseTooLarge { limit: 20 })
        ));
        server.join().unwrap();
    }
}

#[test]
fn total_deadline_bounds_a_stalled_response() {
    let (listener, base) = listener();
    let server = thread::spawn(move || {
        let mut stream = accept(&listener);
        read_request(&mut stream);
        thread::sleep(Duration::from_millis(220));
    });
    let c = HttpClient::new(
        &base,
        HttpOptions {
            request_timeout: Duration::from_millis(80),
            ..options()
        },
        RequestHeaders::new(),
    )
    .unwrap();
    let start = Instant::now();
    assert!(matches!(
        runtime().block_on(c.get_json("/stall", &CancellationToken::new())),
        Err(HttpError::Timeout)
    ));
    assert!(start.elapsed() < Duration::from_secs(1));
    server.join().unwrap();
}

#[test]
fn cancellation_distinguishes_before_send_from_in_flight() {
    let (unused, base) = listener();
    unused.set_nonblocking(true).unwrap();
    let cancellation = CancellationToken::new();
    cancellation.cancel();
    assert!(matches!(
        runtime().block_on(client(&base).get_json("/cancel", &cancellation)),
        Err(HttpError::Cancelled {
            delivery: DeliveryCertainty::NotSent
        })
    ));
    assert!(unused.accept().is_err());
    let (listener, base) = listener();
    let (tx, rx) = mpsc::channel();
    let server = thread::spawn(move || {
        let mut stream = accept(&listener);
        read_request(&mut stream);
        tx.send(()).unwrap();
        thread::sleep(Duration::from_millis(180));
    });
    let cancellation = CancellationToken::new();
    let trigger = cancellation.clone();
    let canceller = thread::spawn(move || {
        rx.recv_timeout(Duration::from_secs(2)).unwrap();
        trigger.cancel();
    });
    assert!(matches!(
        runtime().block_on(client(&base).post_json("/submit", &json!({}), &cancellation)),
        Err(HttpError::Cancelled {
            delivery: DeliveryCertainty::Unknown
        })
    ));
    canceller.join().unwrap();
    server.join().unwrap();
}

#[test]
fn lan_upload_uses_one_file_part_and_verified_headers() {
    let dir = TempDir::new();
    let path = dir.0.join("input.gcode");
    let data = vec![b'G'; 192 * 1024];
    std::fs::write(&path, &data).unwrap();
    let (listener, base) = listener();
    let server = thread::spawn(move || {
        let mut stream = accept(&listener);
        let request = read_request(&mut stream);
        assert_eq!(request.line, "POST /uploadGcode HTTP/1.1");
        assert_eq!(request.headers["serialnumber"], "synthetic-serial");
        assert_eq!(request.headers["checkcode"], "synthetic-access");
        assert_eq!(request.headers["filesize"], (192 * 1024).to_string());
        assert_eq!(request.headers["printnow"], "false");
        assert_eq!(request.headers["levelingbeforeprint"], "true");
        assert_eq!(request.headers["materialmappings"], "[]");
        let body = String::from_utf8(request.body).unwrap();
        assert!(body.contains("name=\"gcodeFile\"; filename=\"demo.gcode\""));
        assert!(!body.contains("name=\"serialNumber\""));
        assert!(body.contains(&"G".repeat(192 * 1024)));
        respond(&mut stream, 200, b"{\"code\":0}");
    });
    let lan = LanClient::new(client(&base), "synthetic-serial", "synthetic-access").unwrap();
    assert!(!format!("{lan:?}").contains("synthetic-access"));
    let monitor = TransferMonitor::default();
    let request = LanUpload {
        path,
        file_name: "demo.gcode".into(),
        options: PrintOptions {
            leveling_before_print: true,
            ..PrintOptions::default()
        },
        gcode_tool_count: 1,
        material_mappings: Vec::new(),
    };
    runtime()
        .block_on(lan.upload_gcode(&request, &CancellationToken::new(), &monitor))
        .unwrap();
    assert_eq!(monitor.snapshot().processed_bytes, 192 * 1024);
    assert_eq!(monitor.snapshot().phase, TransferPhase::Complete);
    server.join().unwrap();
}

#[test]
fn lan_detail_uses_exact_general_body_and_top_level_detail() {
    let (listener, base) = listener();
    let server = thread::spawn(move || {
        for valid in [true, false] {
            let mut stream = accept(&listener);
            let request = read_request(&mut stream);
            assert_eq!(request.line, "POST /detail HTTP/1.1");
            assert_eq!(
                serde_json::from_slice::<Value>(&request.body).unwrap(),
                json!({"serialNumber":"synthetic","checkCode":"access"})
            );
            let detail = json!({"name":"loopback","printProgress":0.5,"status":"printing"});
            let body = if valid {
                json!({"code":0,"detail":detail})
            } else {
                json!({"code":0,"data":{"detail":detail}})
            };
            respond(&mut stream, 200, body.to_string().as_bytes());
        }
    });
    let lan = LanClient::new(client(&base), "synthetic", "access").unwrap();
    runtime().block_on(async {
        let detail = lan.detail(&CancellationToken::new()).await.unwrap();
        assert_eq!(detail.snapshot.name.as_deref(), Some("loopback"));
        assert!(matches!(
            lan.detail(&CancellationToken::new()).await,
            Err(HttpError::DeviceEnvelope)
        ));
    });
    server.join().unwrap();
}

#[test]
fn cloud_pair_is_ordered_and_has_cumulative_progress() {
    let dir = TempDir::new();
    let gp = dir.0.join("gcode");
    let tp = dir.0.join("thumb");
    std::fs::write(&gp, b"G1 X1\n").unwrap();
    std::fs::write(&tp, b"image").unwrap();
    let (listener, base) = listener();
    let server = thread::spawn(move || {
        for route in ["/gcode", "/thumbnail"] {
            let mut stream = accept(&listener);
            let request = read_request(&mut stream);
            assert_eq!(request.line, format!("POST {route} HTTP/1.1"));
            respond(&mut stream, 204, b"");
        }
    });
    let gt = MultipartTarget {
        client: client(&base),
        route: "/gcode".into(),
        fields: BTreeMap::from([("policy".into(), "synthetic-policy".into())]),
    };
    let tt = MultipartTarget {
        client: client(&base),
        route: "/thumbnail".into(),
        fields: BTreeMap::new(),
    };
    let gf = UploadFile::new(gp, "test.gcode", "file").unwrap();
    let tf = UploadFile::new(tp, "test.png", "file").unwrap();
    let monitor = TransferMonitor::default();
    runtime()
        .block_on(upload_cloud_pair(
            &gt,
            &gf,
            &tt,
            &tf,
            &CancellationToken::new(),
            &monitor,
        ))
        .unwrap();
    assert_eq!(monitor.snapshot().processed_bytes, 11);
    assert_eq!(monitor.snapshot().total_bytes, Some(11));
    assert_eq!(monitor.snapshot().phase, TransferPhase::Complete);
    server.join().unwrap();
}

#[test]
fn cloud_pair_preserves_first_failure_and_skips_thumbnail() {
    let dir = TempDir::new();
    let path = dir.0.join("input");
    std::fs::write(&path, b"data").unwrap();
    let (listener, base) = listener();
    let clone = listener.try_clone().unwrap();
    let server = thread::spawn(move || {
        let mut stream = accept(&listener);
        let request = read_request(&mut stream);
        assert_eq!(request.line, "POST /gcode HTTP/1.1");
        respond(&mut stream, 503, b"busy");
    });
    let file = UploadFile::new(path, "input", "file").unwrap();
    let gt = MultipartTarget {
        client: client(&base),
        route: "/gcode".into(),
        fields: BTreeMap::new(),
    };
    let tt = MultipartTarget {
        client: client(&base),
        route: "/thumbnail".into(),
        fields: BTreeMap::new(),
    };
    let monitor = TransferMonitor::default();
    assert!(matches!(
        runtime().block_on(upload_cloud_pair(
            &gt,
            &file,
            &tt,
            &file,
            &CancellationToken::new(),
            &monitor
        )),
        Err(HttpError::Status { status: 503 })
    ));
    server.join().unwrap();
    clone.set_nonblocking(true).unwrap();
    assert!(clone.accept().is_err());
    assert_eq!(monitor.snapshot().phase, TransferPhase::Failed);
}

#[test]
fn cloud_pair_retains_partial_completion_if_thumbnail_cannot_be_sent() {
    let dir = TempDir::new();
    let path = dir.0.join("input");
    std::fs::write(&path, b"data").unwrap();
    let (listener, base) = listener();
    let server = thread::spawn(move || {
        let mut stream = accept(&listener);
        let request = read_request(&mut stream);
        assert_eq!(request.line, "POST /gcode HTTP/1.1");
        respond(&mut stream, 204, b"");
    });
    let file = UploadFile::new(path, "input", "file").unwrap();
    let gt = MultipartTarget {
        client: client(&base),
        route: "/gcode".into(),
        fields: BTreeMap::new(),
    };
    let tt = MultipartTarget {
        client: client(&base),
        route: "//invalid-authority".into(),
        fields: BTreeMap::new(),
    };
    let monitor = TransferMonitor::default();
    let error = runtime()
        .block_on(upload_cloud_pair(
            &gt,
            &file,
            &tt,
            &file,
            &CancellationToken::new(),
            &monitor,
        ))
        .unwrap_err();
    assert_eq!(error.delivery_certainty(), DeliveryCertainty::Unknown);
    match error {
        HttpError::PartialUpload {
            gcode_status: 204,
            cause,
        } => assert_eq!(cause.delivery_certainty(), DeliveryCertainty::NotSent),
        other => panic!("unexpected error {other:?}"),
    }
    assert_eq!(monitor.snapshot().processed_bytes, 4);
    assert_eq!(monitor.snapshot().phase, TransferPhase::Failed);
    server.join().unwrap();
}

#[test]
fn lan_control_rejects_an_application_error_inside_http_success() {
    use flashforge_sdk::commands::{DeviceCommand, SwitchAction};
    let (listener, base) = listener();
    let server = thread::spawn(move || {
        let mut stream = accept(&listener);
        let request = read_request(&mut stream);
        assert_eq!(request.line, "POST /control HTTP/1.1");
        assert_eq!(
            serde_json::from_slice::<Value>(&request.body).unwrap(),
            json!({"serialNumber":"synthetic","checkCode":"access","payload":{"cmd":"lightControl_cmd","args":{"status":"open"}}})
        );
        respond(&mut stream, 200, b"{\"code\":7}");
    });
    let lan = LanClient::new(client(&base), "synthetic", "access").unwrap();
    assert!(matches!(
        runtime().block_on(lan.control(
            &DeviceCommand::Light {
                status: SwitchAction::Open
            },
            &CancellationToken::new()
        )),
        Err(HttpError::DeviceRejected { code: 7 })
    ));
    server.join().unwrap();
}

#[test]
fn downloads_commit_without_overwrite_and_remove_staging_files() {
    let dir = TempDir::new();
    let destination = dir.0.join("download.bin");
    let (listener, base) = listener();
    let server = thread::spawn(move || {
        for _ in 0..2 {
            let mut stream = accept(&listener);
            read_request(&mut stream);
            respond(&mut stream, 200, b"verified-download");
        }
    });
    let c = client(&base);
    let monitor = TransferMonitor::default();
    runtime().block_on(async {
        let receipt = c
            .download_file(
                "/file",
                &destination,
                1024,
                &CancellationToken::new(),
                &monitor,
            )
            .await
            .unwrap();
        assert_eq!(receipt.bytes, 17);
        assert!(matches!(
            c.download_file(
                "/file",
                &destination,
                1024,
                &CancellationToken::new(),
                &monitor
            )
            .await,
            Err(HttpError::File {
                kind: std::io::ErrorKind::AlreadyExists
            })
        ));
    });
    assert_eq!(std::fs::read(&destination).unwrap(), b"verified-download");
    assert_eq!(std::fs::read_dir(&dir.0).unwrap().count(), 1);
    server.join().unwrap();
}

#[test]
fn interrupted_download_cleans_up_its_partial_file() {
    let dir = TempDir::new();
    let destination = dir.0.join("download.bin");
    let (listener, base) = listener();
    let server = thread::spawn(move || {
        let mut stream = accept(&listener);
        read_request(&mut stream);
        stream
            .write_all(
                b"HTTP/1.1 200 OK\r\nContent-Length: 100\r\nConnection: close\r\n\r\npartial",
            )
            .unwrap();
    });
    let monitor = TransferMonitor::default();
    assert!(
        runtime()
            .block_on(client(&base).download_file(
                "/file",
                &destination,
                1024,
                &CancellationToken::new(),
                &monitor
            ))
            .is_err()
    );
    server.join().unwrap();
    assert!(!destination.exists());
    assert_eq!(std::fs::read_dir(&dir.0).unwrap().count(), 0);
    assert_eq!(monitor.snapshot().phase, TransferPhase::Failed);
}

#[test]
fn cancelled_download_cleans_up_its_partial_file() {
    let dir = TempDir::new();
    let destination = dir.0.join("download.bin");
    let (listener, base) = listener();
    let server = thread::spawn(move || {
        let mut stream = accept(&listener);
        read_request(&mut stream);
        stream
            .write_all(
                b"HTTP/1.1 200 OK\r\nContent-Length: 100\r\nConnection: close\r\n\r\npartial",
            )
            .unwrap();
        thread::sleep(Duration::from_millis(300));
    });
    let monitor = TransferMonitor::default();
    let observed = monitor.clone();
    let cancellation = CancellationToken::new();
    let trigger = cancellation.clone();
    let canceller = thread::spawn(move || {
        let deadline = Instant::now() + Duration::from_secs(2);
        while observed.snapshot().processed_bytes == 0 {
            assert!(Instant::now() < deadline);
            thread::sleep(Duration::from_millis(2));
        }
        trigger.cancel();
    });
    assert!(matches!(
        runtime().block_on(client(&base).download_file(
            "/file",
            &destination,
            1024,
            &cancellation,
            &monitor
        )),
        Err(HttpError::Cancelled { .. })
    ));
    canceller.join().unwrap();
    server.join().unwrap();
    assert!(!destination.exists());
    assert_eq!(std::fs::read_dir(&dir.0).unwrap().count(), 0);
    assert_eq!(monitor.snapshot().phase, TransferPhase::Cancelled);
}

#[allow(deprecated)] // Same explicit ring backend as the transport under test.
fn tls_fixture(name: &str) -> (Arc<rustls::ServerConfig>, Vec<u8>) {
    let generated = rcgen::generate_simple_self_signed(vec![name.to_owned()]).unwrap();
    let pem = generated.cert.pem().into_bytes();
    let key = rustls::pki_types::PrivatePkcs8KeyDer::from(generated.key_pair.serialize_der());
    let config = rustls::ServerConfig::builder_with_provider(Arc::new(
        rustls::crypto::ring::default_provider(),
    ))
    .with_safe_default_protocol_versions()
    .unwrap()
    .with_no_client_auth()
    .with_single_cert(vec![generated.cert.der().clone()], key.into())
    .unwrap();
    (Arc::new(config), pem)
}

#[test]
fn https_trusts_only_the_configured_ca_and_matching_hostname() {
    for (hostname, trust, success) in [
        ("localhost", true, true),
        ("localhost", false, false),
        ("different.invalid", true, false),
    ] {
        let (listener, _) = listener();
        let port = listener.local_addr().unwrap().port();
        let (tls, pem) = tls_fixture(hostname);
        let server = thread::spawn(move || {
            let socket = accept(&listener);
            let conn = rustls::ServerConnection::new(tls).unwrap();
            let mut stream = rustls::StreamOwned::new(conn, socket);
            if success {
                read_request(&mut stream);
                respond(&mut stream, 200, b"{}");
            } else {
                let mut byte = [0];
                assert!(stream.read(&mut byte).is_err());
            }
        });
        let options = HttpOptions {
            additional_ca_pem: if trust { pem } else { Vec::new() },
            ..options()
        };
        let c = HttpClient::new(
            &format!("https://localhost:{port}"),
            options,
            RequestHeaders::new(),
        )
        .unwrap();
        let result = runtime().block_on(c.get_json("/secure", &CancellationToken::new()));
        assert_eq!(result.is_ok(), success);
        server.join().unwrap();
    }
}

#[test]
fn cancelled_upload_keeps_its_terminal_progress_after_body_teardown() {
    let dir = TempDir::new();
    let path = dir.0.join("large.gcode");
    std::fs::write(&path, vec![b'G'; 8 * 1024 * 1024]).unwrap();
    let (listener, base) = listener();
    let (started_tx, started_rx) = mpsc::channel();
    let (release_tx, release_rx) = mpsc::channel();
    let server = thread::spawn(move || {
        let mut socket = accept(&listener);
        let mut head = Vec::new();
        while !head.ends_with(b"\r\n\r\n") {
            let mut byte = [0];
            socket.read_exact(&mut byte).unwrap();
            head.push(byte[0]);
            assert!(head.len() < 64 * 1024);
        }
        let mut body = [0; 1024];
        socket.read_exact(&mut body).unwrap();
        started_tx.send(()).unwrap();
        release_rx.recv_timeout(Duration::from_secs(3)).unwrap();
    });
    let cancellation = CancellationToken::new();
    let trigger = cancellation.clone();
    let canceller = thread::spawn(move || {
        started_rx.recv_timeout(Duration::from_secs(3)).unwrap();
        trigger.cancel();
    });
    let monitor = TransferMonitor::default();
    let file = UploadFile::new(path, "large.gcode", "file").unwrap();
    let runtime = tokio::runtime::Builder::new_multi_thread()
        .worker_threads(2)
        .enable_all()
        .build()
        .unwrap();
    let result = runtime.block_on(client(&base).upload_multipart(
        "/upload",
        &file,
        &BTreeMap::new(),
        &cancellation,
        &monitor,
    ));
    assert!(result.is_err());
    let terminal = monitor.snapshot();
    assert!(matches!(
        terminal.phase,
        TransferPhase::Cancelled | TransferPhase::Failed
    ));
    canceller.join().unwrap();
    release_tx.send(()).unwrap();
    server.join().unwrap();
    assert_eq!(monitor.snapshot(), terminal);
}
