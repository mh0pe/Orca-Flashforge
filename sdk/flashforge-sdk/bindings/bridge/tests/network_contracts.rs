#![cfg(feature = "network")]

use flashforge_sdk_bridge::{API_VERSION, Bridge};
use serde_json::{Value, json};
use std::{
    io::{Read, Write},
    net::{TcpListener, TcpStream},
    sync::{Arc, mpsc},
    thread::{self, JoinHandle},
    time::{Duration, Instant},
};

const TEST_TIMEOUT: Duration = Duration::from_secs(3);

fn call(bridge: &Bridge, operation: &str, args: Value) -> Value {
    let response: Value = serde_json::from_str(
        &bridge.dispatch(
            &json!({
                "api_version": API_VERSION,
                "request_id": "network-contract",
                "operation": operation,
                "args": args,
            })
            .to_string(),
        ),
    )
    .expect("bridge response must be JSON");
    assert_eq!(response["api_version"], API_VERSION);
    assert_eq!(response["request_id"], "network-contract");
    response
}

fn success(response: Value) -> Value {
    assert_eq!(
        response["ok"], true,
        "unexpected bridge response: {response}"
    );
    response["result"].clone()
}

fn assert_error(response: &Value, code: &str) {
    assert_eq!(response["ok"], false, "expected {code}: {response}");
    assert_eq!(response["error"]["code"], code, "{response}");
}

fn assert_cancelled(response: &Value, delivery: &str) {
    assert_error(response, "cancelled");
    assert!(
        response["error"]["message"]
            .as_str()
            .expect("diagnostic string")
            .contains(delivery),
        "expected {delivery} delivery certainty: {response}"
    );
}

fn bridge() -> Arc<Bridge> {
    let bridge = Arc::new(Bridge::new().expect("network runtime must start"));
    let info = success(call(&bridge, "sdk.info", json!({})));
    assert_eq!(info["network_enabled"], true);
    assert!(
        info["operations"]
            .as_array()
            .unwrap()
            .contains(&json!("http.post_json"))
    );
    bridge
}

fn open_args(id: &str, base: &str) -> Value {
    json!({
        "id": id,
        "base_url": base,
        "options": {
            "allow_plaintext": true,
            "connect_timeout_ms": 1000,
            "request_timeout_ms": 5000,
            "read_timeout_ms": 4000,
        },
    })
}

fn open_http(bridge: &Bridge, id: &str, base: &str) {
    assert_eq!(
        success(call(bridge, "http.open", open_args(id, base)))["id"],
        id
    );
}

fn create_operation(bridge: &Bridge, id: &str) {
    let created = success(call(bridge, "operation.create", json!({"id": id})));
    assert_eq!(created["id"], id);
    assert_eq!(created["phase"], "created");
}

fn post_args(client_id: &str, operation_id: &str) -> Value {
    json!({
        "client_id": client_id,
        "operation_id": operation_id,
        "route": "/submit",
        "body": {"fixture": "one explicit request"},
    })
}

fn listener() -> (TcpListener, String) {
    let listener = TcpListener::bind("127.0.0.1:0").unwrap();
    listener.set_nonblocking(true).unwrap();
    let base = format!("http://{}", listener.local_addr().unwrap());
    (listener, base)
}

fn accept(listener: &TcpListener) -> TcpStream {
    let deadline = Instant::now() + TEST_TIMEOUT;
    loop {
        match listener.accept() {
            Ok((stream, _)) => {
                // BSD/macOS may inherit the listener's nonblocking mode.
                stream.set_nonblocking(false).unwrap();
                stream.set_read_timeout(Some(TEST_TIMEOUT)).unwrap();
                stream.set_write_timeout(Some(TEST_TIMEOUT)).unwrap();
                return stream;
            }
            Err(error) if error.kind() == std::io::ErrorKind::WouldBlock => {
                assert!(Instant::now() < deadline, "loopback accept timed out");
                thread::sleep(Duration::from_millis(2));
            }
            Err(error) => panic!("loopback accept failed: {error}"),
        }
    }
}

#[derive(Debug)]
struct Request {
    line: String,
    body: Value,
}

fn read_request(stream: &mut TcpStream) -> Request {
    let mut head = Vec::new();
    while !head.ends_with(b"\r\n\r\n") {
        let mut byte = [0];
        stream.read_exact(&mut byte).unwrap();
        head.push(byte[0]);
        assert!(head.len() <= 16 * 1024, "fixture request header too large");
    }
    let head = String::from_utf8(head).unwrap();
    let mut lines = head.split("\r\n");
    let line = lines.next().unwrap().to_owned();
    let length = lines
        .filter_map(|line| line.split_once(':'))
        .find(|(name, _)| name.eq_ignore_ascii_case("content-length"))
        .map(|(_, value)| value.trim().parse::<usize>().unwrap())
        .expect("JSON request must have a content length");
    assert!(length <= 64 * 1024, "fixture request body too large");
    let mut body = vec![0; length];
    stream.read_exact(&mut body).unwrap();
    Request {
        line,
        body: serde_json::from_slice(&body).unwrap(),
    }
}

fn assert_request(request: &Request) {
    assert_eq!(request.line, "POST /submit HTTP/1.1");
    assert_eq!(request.body, json!({"fixture": "one explicit request"}));
}

fn assert_no_connection(listener: &TcpListener) {
    match listener.accept() {
        Err(error) if error.kind() == std::io::ErrorKind::WouldBlock => {}
        Err(error) => panic!("unexpected loopback listener error: {error}"),
        Ok(_) => panic!("an unrequested or replayed connection reached the listener"),
    }
}

#[test]
fn object_upload_and_wan_notification_execute_only_explicit_native_operations() {
    let bridge = bridge();
    let (listener, base) = listener();
    let server = thread::spawn(move || {
        let mut stream = accept(&listener);
        let request = read_request(&mut stream);
        assert_eq!(
            request.line,
            "PUT /object?signature=fixture%2Bvalue HTTP/1.1"
        );
        assert_eq!(request.body, json!({"fixture":"raw object bytes"}));
        stream
            .write_all(b"HTTP/1.1 204 No Content\r\nContent-Length: 0\r\nConnection: close\r\n\r\n")
            .unwrap();
        let mut stream = accept(&listener);
        let request = read_request(&mut stream);
        assert_eq!(request.line, "POST /notifyWanBind HTTP/1.1");
        assert_eq!(request.body, json!({"serialNumber":"fixture-serial"}));
        let body = br#"{"code":0}"#;
        write!(
            stream,
            "HTTP/1.1 200 OK\r\nContent-Length: {}\r\nConnection: close\r\n\r\n",
            body.len()
        )
        .unwrap();
        stream.write_all(body).unwrap();
        listener
    });
    let path = std::env::temp_dir().join(format!(
        "flashforge-bridge-object-{}.gcode",
        std::process::id()
    ));
    struct RemoveOnDrop(std::path::PathBuf);
    impl Drop for RemoveOnDrop {
        fn drop(&mut self) {
            let _ = std::fs::remove_file(&self.0);
        }
    }
    let mut file = std::fs::OpenOptions::new()
        .write(true)
        .create_new(true)
        .open(&path)
        .unwrap();
    let _cleanup = RemoveOnDrop(path.clone());
    let bytes = br#"{"fixture":"raw object bytes"}"#;
    file.write_all(bytes).unwrap();
    drop(file);
    open_http(&bridge, "fixture", &base);
    create_operation(&bridge, "object");
    let receipt = success(call(
        &bridge,
        "http.cloud_upload_object",
        json!({
            "client_id":"fixture","operation_id":"object","path":path,"expected_size":bytes.len(),
            "plan":{"method":"put","object_key":"fixture.gcode","upload_url":format!("{base}/object?signature=fixture%2Bvalue"),"storage_url":"https://storage.example.invalid/bucket/fixture.gcode","headers":{}}
        }),
    ));
    assert_eq!(receipt["status"], 204);
    assert_eq!(receipt["bytes"], bytes.len());
    let operation = success(call(&bridge, "operation.status", json!({"id":"object"})));
    assert_eq!(operation["transfer"]["phase"], "complete");
    create_operation(&bridge, "notify");
    success(call(
        &bridge,
        "http.lan_notify_wan_bind",
        json!({"client_id":"fixture","operation_id":"notify","serial_number":"fixture-serial","check_code":"fixture-check"}),
    ));
    assert_no_connection(&server.join().unwrap());
    bridge.close().unwrap();
}

fn spawn_post(
    bridge: Arc<Bridge>,
    operation_id: &'static str,
) -> (JoinHandle<()>, mpsc::Receiver<Value>) {
    let (sender, receiver) = mpsc::sync_channel(1);
    let handle = thread::spawn(move || {
        let response = call(&bridge, "http.post_json", post_args("client", operation_id));
        let _ = sender.send(response);
    });
    (handle, receiver)
}

fn finish_call(handle: JoinHandle<()>, receiver: mpsc::Receiver<Value>) -> Value {
    let result = receiver
        .recv_timeout(TEST_TIMEOUT)
        .expect("network call must finish after cancellation");
    handle.join().expect("dispatch thread must not panic");
    result
}

/// Holds the accepted request until the test releases it, so cancellation can
/// only be classified after actual receipt rather than from scheduling guesses.
struct StalledServer {
    listener: TcpListener,
    received: mpsc::Receiver<Request>,
    release: Option<mpsc::SyncSender<()>>,
    handle: Option<JoinHandle<()>>,
}

impl StalledServer {
    fn start() -> (Self, String) {
        let (listener, base) = listener();
        let server_listener = listener.try_clone().unwrap();
        let (received_tx, received) = mpsc::sync_channel(1);
        let (release, released) = mpsc::sync_channel(1);
        let handle = thread::spawn(move || {
            let mut stream = accept(&server_listener);
            let request = read_request(&mut stream);
            received_tx.send(request).unwrap();
            // This bound also releases a request if a broken registry lock
            // prevents the test's concurrent status/cancel call from returning.
            let _ = released.recv_timeout(Duration::from_secs(4));
            drop(stream);
        });
        (
            Self {
                listener,
                received,
                release: Some(release),
                handle: Some(handle),
            },
            base,
        )
    }

    fn await_request(&self) {
        assert_request(
            &self
                .received
                .recv_timeout(TEST_TIMEOUT)
                .expect("server must receive the request"),
        );
    }

    fn finish(mut self) {
        if let Some(release) = self.release.take() {
            let _ = release.send(());
        }
        self.handle
            .take()
            .unwrap()
            .join()
            .expect("loopback fixture must finish");
        assert_no_connection(&self.listener);
    }
}

impl Drop for StalledServer {
    fn drop(&mut self) {
        // Dropping the sender wakes the server even while a test is unwinding.
        drop(self.release.take());
        if let Some(handle) = self.handle.take() {
            let _ = handle.join();
        }
    }
}

#[test]
fn operation_and_http_registries_enforce_limits_and_release_capacity() {
    let bridge = bridge();
    let (listener, base) = listener();

    for index in 0..128 {
        create_operation(&bridge, &format!("operation-{index}"));
    }
    assert_error(
        &call(&bridge, "operation.create", json!({"id": "operation-0"})),
        "operation_exists",
    );
    assert_error(
        &call(&bridge, "operation.create", json!({"id": "overflow"})),
        "state_capacity",
    );
    assert_eq!(
        success(call(
            &bridge,
            "operation.remove",
            json!({"id": "operation-0"})
        ))["removed"],
        true
    );
    create_operation(&bridge, "replacement");

    for index in 0..16 {
        open_http(&bridge, &format!("http-{index}"), &base);
    }
    assert_error(
        &call(&bridge, "http.open", open_args("http-0", &base)),
        "client_exists",
    );
    assert_error(
        &call(&bridge, "http.open", open_args("http-overflow", &base)),
        "state_capacity",
    );
    assert_eq!(
        success(call(&bridge, "http.close", json!({"id": "http-0"})))["removed"],
        true
    );
    open_http(&bridge, "http-replacement", &base);
    assert_no_connection(&listener);
    bridge.close().unwrap();
}

#[test]
fn explicit_operation_creation_and_pre_cancel_prevent_any_send() {
    let bridge = bridge();
    let (listener, base) = listener();
    open_http(&bridge, "client", &base);

    assert_error(
        &call(&bridge, "http.post_json", post_args("client", "absent")),
        "operation_not_found",
    );
    create_operation(&bridge, "cancelled");
    let cancelled = success(call(
        &bridge,
        "operation.cancel",
        json!({"id": "cancelled"}),
    ));
    assert_eq!(cancelled["phase"], "created");
    assert_eq!(cancelled["cancellation_requested"], true);
    assert_cancelled(
        &call(&bridge, "http.post_json", post_args("client", "cancelled")),
        "NotSent",
    );
    let status = success(call(
        &bridge,
        "operation.status",
        json!({"id": "cancelled"}),
    ));
    assert_eq!(status["phase"], "finished");
    assert_eq!(status["cancellation_requested"], true);
    assert_error(
        &call(&bridge, "http.post_json", post_args("client", "cancelled")),
        "operation_used",
    );
    assert_eq!(
        success(call(
            &bridge,
            "operation.remove",
            json!({"id": "cancelled"})
        ))["removed"],
        true
    );
    assert_no_connection(&listener);
    bridge.close().unwrap();
}

#[test]
fn completed_operation_token_cannot_publish_a_second_http_request() {
    let bridge = bridge();
    let (listener, base) = listener();
    let server_listener = listener.try_clone().unwrap();
    let server = thread::spawn(move || {
        let mut stream = accept(&server_listener);
        assert_request(&read_request(&mut stream));
        let body = b"{\"acknowledged\":true}";
        write!(stream, "HTTP/1.1 200 OK\r\nContent-Type: application/json\r\nContent-Length: {}\r\nConnection: close\r\n\r\n", body.len()).unwrap();
        stream.write_all(body).unwrap();
        stream.flush().unwrap();
    });
    open_http(&bridge, "client", &base);
    create_operation(&bridge, "once");
    let response = success(call(&bridge, "http.post_json", post_args("client", "once")));
    assert_eq!(response["status"], 200);
    assert_eq!(response["body"], json!({"acknowledged": true}));
    server.join().unwrap();
    assert_error(
        &call(&bridge, "http.post_json", post_args("client", "once")),
        "operation_used",
    );
    assert_no_connection(&listener);
    bridge.close().unwrap();
}

#[test]
fn concurrent_cancellation_preserves_unknown_delivery_and_running_token() {
    let bridge = bridge();
    let (server, base) = StalledServer::start();
    open_http(&bridge, "client", &base);
    create_operation(&bridge, "in-flight");
    let (worker, result) = spawn_post(Arc::clone(&bridge), "in-flight");
    server.await_request();

    let status = success(call(
        &bridge,
        "operation.status",
        json!({"id": "in-flight"}),
    ));
    assert_eq!(status["phase"], "running");
    assert_error(
        &call(&bridge, "operation.remove", json!({"id": "in-flight"})),
        "operation_running",
    );
    assert_error(
        &call(&bridge, "http.post_json", post_args("client", "in-flight")),
        "operation_used",
    );
    create_operation(&bridge, "independent");
    let cancelled = success(call(
        &bridge,
        "operation.cancel",
        json!({"id": "in-flight"}),
    ));
    assert_eq!(cancelled["cancellation_requested"], true);
    assert_cancelled(&finish_call(worker, result), "Unknown");

    let status = success(call(
        &bridge,
        "operation.status",
        json!({"id": "in-flight"}),
    ));
    assert_eq!(status["phase"], "finished");
    assert_eq!(
        success(call(
            &bridge,
            "operation.remove",
            json!({"id": "in-flight"})
        ))["removed"],
        true
    );
    server.finish();
    bridge.close().unwrap();
}

#[test]
fn received_request_is_not_automatically_replayed_after_connection_loss() {
    let bridge = bridge();
    let (listener, base) = listener();
    let server_listener = listener.try_clone().unwrap();
    let server = thread::spawn(move || {
        let mut stream = accept(&server_listener);
        assert_request(&read_request(&mut stream));
        // Close after receiving the whole request, with no acknowledgement.
        drop(stream);
    });
    open_http(&bridge, "client", &base);
    create_operation(&bridge, "unknown");
    let response = call(&bridge, "http.post_json", post_args("client", "unknown"));
    server.join().unwrap();
    assert_error(&response, "http_error");
    assert!(
        response["error"]["message"]
            .as_str()
            .unwrap()
            .contains("Unknown")
    );
    assert_error(
        &call(&bridge, "http.post_json", post_args("client", "unknown")),
        "operation_used",
    );
    assert_no_connection(&listener);
    bridge.close().unwrap();
}

#[test]
fn closing_http_client_cancels_its_request_and_blocks_later_admission() {
    let bridge = bridge();
    let (server, base) = StalledServer::start();
    open_http(&bridge, "client", &base);
    create_operation(&bridge, "in-flight");
    create_operation(&bridge, "not-admitted");
    let (worker, result) = spawn_post(Arc::clone(&bridge), "in-flight");
    server.await_request();

    assert_eq!(
        success(call(&bridge, "http.close", json!({"id": "client"})))["removed"],
        true
    );
    assert_error(
        &call(
            &bridge,
            "http.post_json",
            post_args("client", "not-admitted"),
        ),
        "client_not_found",
    );
    assert_eq!(
        success(call(
            &bridge,
            "operation.status",
            json!({"id": "not-admitted"})
        ))["phase"],
        "created"
    );
    assert_cancelled(&finish_call(worker, result), "Unknown");
    assert_eq!(
        success(call(&bridge, "http.close", json!({"id": "client"})))["removed"],
        false
    );
    server.finish();
    bridge.close().unwrap();
}

#[test]
fn bridge_close_cancels_in_flight_http_and_rejects_new_operations_and_clients() {
    let bridge = bridge();
    let (server, base) = StalledServer::start();
    open_http(&bridge, "client", &base);
    create_operation(&bridge, "in-flight");
    create_operation(&bridge, "not-admitted");
    let (worker, result) = spawn_post(Arc::clone(&bridge), "in-flight");
    server.await_request();

    bridge.close().unwrap();
    assert!(bridge.is_closed());
    assert_error(
        &call(&bridge, "operation.create", json!({"id": "after-close"})),
        "client_closed",
    );
    assert_error(
        &call(&bridge, "http.open", open_args("after-close", &base)),
        "client_closed",
    );
    assert_error(
        &call(
            &bridge,
            "http.post_json",
            post_args("client", "not-admitted"),
        ),
        "client_closed",
    );
    assert_cancelled(&finish_call(worker, result), "Unknown");
    server.finish();
    bridge.close().unwrap();
}

fn mqtt_packet(stream: &mut TcpStream) -> (u8, Vec<u8>) {
    let deadline = Instant::now() + TEST_TIMEOUT;
    loop {
        let remaining_time = deadline.saturating_duration_since(Instant::now());
        assert!(!remaining_time.is_zero(), "MQTT fixture packet timed out");
        stream.set_read_timeout(Some(remaining_time)).unwrap();
        let mut byte = [0u8];
        stream.read_exact(&mut byte).unwrap();
        let header = byte[0];
        let mut length = 0usize;
        let mut multiplier = 1usize;
        for index in 0..4 {
            stream.read_exact(&mut byte).unwrap();
            length += usize::from(byte[0] & 0x7f) * multiplier;
            if byte[0] & 0x80 == 0 {
                break;
            }
            assert!(index < 3, "MQTT remaining length exceeds four bytes");
            multiplier *= 128;
        }
        assert!(length <= 16 * 1024, "MQTT fixture packet too large");
        let mut body = vec![0; length];
        stream.read_exact(&mut body).unwrap();
        if header == 0xc0 {
            assert!(body.is_empty());
            mqtt_write(stream, 0xd0, &[]);
        } else {
            return (header, body);
        }
    }
}

fn mqtt_write(stream: &mut TcpStream, header: u8, body: &[u8]) {
    let mut packet = vec![header];
    let mut remaining = body.len();
    loop {
        let mut byte = (remaining % 128) as u8;
        remaining /= 128;
        if remaining != 0 {
            byte |= 0x80;
        }
        packet.push(byte);
        if remaining == 0 {
            break;
        }
    }
    packet.extend_from_slice(body);
    stream.write_all(&packet).unwrap();
    stream.flush().unwrap();
}

fn mqtt_string<'a>(bytes: &'a [u8], cursor: &mut usize) -> &'a str {
    let length = usize::from(u16::from_be_bytes([bytes[*cursor], bytes[*cursor + 1]]));
    *cursor += 2;
    let value = std::str::from_utf8(&bytes[*cursor..*cursor + length]).unwrap();
    *cursor += length;
    value
}

#[test]
fn lan_current_job_control_preserves_empty_wire_id_and_device_rejection() {
    let bridge = bridge();
    let (listener, base) = listener();
    let server = thread::spawn(move || {
        for (action, response_code) in [("pause", 0), ("continue", 0), ("cancel", 19)] {
            let mut stream = accept(&listener);
            let request = read_request(&mut stream);
            assert_eq!(request.line, "POST /control HTTP/1.1");
            assert_eq!(
                request.body,
                json!({
                    "serialNumber":"synthetic-device", "checkCode":"synthetic-code",
                    "payload":{"cmd":"jobCtl_cmd", "args":{"jobID":"", "action":action}},
                })
            );
            let body = json!({"code":response_code}).to_string();
            write!(stream, "HTTP/1.1 200 OK\r\nContent-Length: {}\r\nContent-Type: application/json\r\nConnection: close\r\n\r\n{}", body.len(), body).unwrap();
            stream.flush().unwrap();
        }
    });
    open_http(&bridge, "lan", &base);
    for action in ["pause", "continue", "cancel"] {
        create_operation(&bridge, action);
        let response = call(
            &bridge,
            "http.lan_current_job_control",
            json!({
                "client_id":"lan", "operation_id":action, "serial_number":"synthetic-device",
                "check_code":"synthetic-code", "action":action,
            }),
        );
        if action == "cancel" {
            assert_error(&response, "http_error");
            assert!(
                response["error"]["message"]
                    .as_str()
                    .unwrap()
                    .contains("code 19")
            );
        } else {
            success(response);
        }
        assert_eq!(
            success(call(&bridge, "operation.status", json!({"id":action})))["phase"],
            "finished"
        );
    }
    bridge.close().unwrap();
    server.join().unwrap();
}

fn wait_mqtt_event(bridge: &Bridge, kind: &str) -> Value {
    let deadline = Instant::now() + TEST_TIMEOUT;
    loop {
        let batch = success(call(
            bridge,
            "mqtt.events",
            json!({"client_id": "mqtt-client", "max_events": 16}),
        ));
        assert!(batch["receiver_error"].is_null(), "{batch}");
        assert!(batch["status"]["stop_reason"].is_null(), "{batch}");
        for event in batch["events"].as_array().unwrap() {
            if event["kind"] == kind {
                return event.clone();
            }
        }
        assert!(Instant::now() < deadline, "missing MQTT event {kind}");
        // Event delivery is observed through the public nonblocking JSON API.
        // No fixed delay is used to infer connection or acknowledgement state.
        thread::yield_now();
    }
}

#[test]
fn mqtt_json_dispatch_connects_authenticates_subscribes_publishes_receives_and_closes() {
    mqtt_json_roundtrip(0);
}

#[test]
fn mqtt_json_qos_one_returns_a_correlated_broker_acknowledgement() {
    mqtt_json_roundtrip(1);
}

#[test]
fn mqtt_json_qos_two_returns_a_correlated_broker_acknowledgement() {
    mqtt_json_roundtrip(2);
}

fn mqtt_json_roundtrip(qos: u8) {
    let bridge = bridge();
    let (listener, _) = listener();
    let port = listener.local_addr().unwrap().port();
    let client_id = format!("bridge-fixture-{port}");
    let username = format!("fixture-user-{port}");
    let password = format!("fixture-password-{port}");
    let expected_client_id = client_id.clone();
    let expected_username = username.clone();
    let expected_password = password.clone();
    let (acknowledged, acknowledgement_checked) = mpsc::sync_channel(1);
    let server_listener = listener.try_clone().unwrap();
    let server = thread::spawn(move || {
        let mut stream = accept(&server_listener);
        let (header, connect) = mqtt_packet(&mut stream);
        assert_eq!(header, 0x10);
        let mut cursor = 0;
        assert_eq!(mqtt_string(&connect, &mut cursor), "MQTT");
        assert_eq!(connect[cursor], 4, "MQTT 3.1.1 protocol level");
        assert_eq!(
            connect[cursor + 1],
            0xc2,
            "username, password and clean session"
        );
        assert_eq!(&connect[cursor + 2..cursor + 4], &[0, 5]);
        cursor += 4;
        assert_eq!(mqtt_string(&connect, &mut cursor), expected_client_id);
        assert_eq!(mqtt_string(&connect, &mut cursor), expected_username);
        assert_eq!(mqtt_string(&connect, &mut cursor), expected_password);
        assert_eq!(cursor, connect.len());
        mqtt_write(&mut stream, 0x20, &[0, 0]);

        let (header, subscribe) = mqtt_packet(&mut stream);
        assert_eq!(header, 0x82);
        let mut cursor = 2;
        assert_eq!(mqtt_string(&subscribe, &mut cursor), "fixture/+/status");
        assert_eq!(&subscribe[cursor..], &[1]);
        mqtt_write(&mut stream, 0x90, &[subscribe[0], subscribe[1], 1]);

        let (header, publication) = mqtt_packet(&mut stream);
        assert_eq!(
            header,
            0x30 | (qos << 1),
            "publication uses explicit QoS without retain"
        );
        let mut cursor = 0;
        assert_eq!(mqtt_string(&publication, &mut cursor), "fixture/command");
        let packet_id = if qos > 0 {
            let value = [publication[cursor], publication[cursor + 1]];
            cursor += 2;
            assert_ne!(value, [0, 0]);
            Some(value)
        } else {
            None
        };
        assert_eq!(
            &publication[cursor..],
            br#"{"command":"fixture-observe","request":7}"#
        );

        if let Some(packet_id) = packet_id {
            if qos == 1 {
                mqtt_write(&mut stream, 0x40, &packet_id);
            } else {
                mqtt_write(&mut stream, 0x50, &packet_id);
                let (header, body) = mqtt_packet(&mut stream);
                assert_eq!(header, 0x62);
                assert_eq!(body, packet_id);
                mqtt_write(&mut stream, 0x70, &packet_id);
            }
            acknowledgement_checked.recv_timeout(TEST_TIMEOUT).unwrap();
        }

        let topic = "fixture/device/status";
        let mut message = (topic.len() as u16).to_be_bytes().to_vec();
        message.extend_from_slice(topic.as_bytes());
        message.extend_from_slice(br#"{"sequence":7,"status":"ready"}"#);
        mqtt_write(&mut stream, 0x30, &message);

        let (header, disconnect) = mqtt_packet(&mut stream);
        assert_eq!(header, 0xe0);
        assert!(disconnect.is_empty());
    });

    let opened = success(call(
        &bridge,
        "mqtt.open",
        json!({
            "id": "mqtt-client",
            "host": "127.0.0.1",
            "port": port,
            "client_id": client_id,
            "tls": false,
            "credentials": {"username": username, "password": password},
            "connection_timeout_ms": 1000,
            "command_timeout_ms": 1000,
            "shutdown_timeout_ms": 1000,
            "keep_alive_secs": 5,
        }),
    ));
    assert_eq!(opened["id"], "mqtt-client");
    create_operation(&bridge, "mqtt-connect");
    let connected = success(call(
        &bridge,
        "mqtt.wait_connected",
        json!({"client_id": "mqtt-client", "operation_id": "mqtt-connect", "timeout_ms": 2000}),
    ));
    assert_eq!(connected["connection_epoch"], 1);
    assert_eq!(
        success(call(&bridge, "mqtt.status", json!({"id": "mqtt-client"})))["connected"],
        true
    );

    create_operation(&bridge, "mqtt-subscribe");
    let subscribed = success(call(
        &bridge,
        "mqtt.subscribe",
        json!({
            "client_id": "mqtt-client",
            "operation_id": "mqtt-subscribe",
            "subscription": {"filter": "fixture/+/status", "qos": 1},
        }),
    ));
    assert_eq!(subscribed["locally_accepted"], true);
    let ack = wait_mqtt_event(&bridge, "subscription_acknowledged");
    assert_eq!(ack["data"]["connection_epoch"], 1);
    assert_eq!(ack["data"]["accepted"], true);
    assert!(ack["data"]["packet_id"].as_u64().unwrap() > 0);

    create_operation(&bridge, "mqtt-publish");
    assert_error(
        &call(
            &bridge,
            "mqtt.publish",
            json!({
                "client_id":"mqtt-client", "operation_id":"mqtt-publish",
                "topic":"fixture/command", "payload":{}, "qos":3,
            }),
        ),
        "invalid_arguments",
    );
    assert_eq!(
        success(call(
            &bridge,
            "operation.status",
            json!({"id":"mqtt-publish"})
        ))["phase"],
        "created"
    );
    let published = success(call(
        &bridge,
        "mqtt.publish",
        json!({
            "client_id": "mqtt-client",
            "operation_id": "mqtt-publish",
            "topic": "fixture/command",
            "payload": {"command": "fixture-observe", "request": 7},
            "qos": qos,
        }),
    ));
    assert_eq!(published["locally_accepted"], true);
    assert!(
        published["local_message_id"]
            .as_str()
            .unwrap()
            .starts_with("mqtt:1:")
    );
    if qos > 0 {
        let ack = wait_mqtt_event(&bridge, "publication_acknowledged");
        assert_eq!(ack["data"]["connection_epoch"], 1);
        assert_eq!(
            ack["data"]["local_message_id"],
            published["local_message_id"]
        );
        assert_eq!(
            ack["data"]["qos"],
            if qos == 1 {
                "at_least_once"
            } else {
                "exactly_once"
            }
        );
        acknowledged.send(()).unwrap();
    }
    let incoming = wait_mqtt_event(&bridge, "message");
    assert_eq!(incoming["data"]["connection_epoch"], 1);
    assert_eq!(incoming["data"]["topic"], "fixture/device/status");
    assert_eq!(incoming["data"]["retained"], false);
    assert_eq!(
        incoming["data"]["payload"],
        json!(br#"{"sequence":7,"status":"ready"}"#.to_vec())
    );
    for id in ["mqtt-connect", "mqtt-subscribe", "mqtt-publish"] {
        assert_eq!(
            success(call(&bridge, "operation.status", json!({"id": id})))["phase"],
            "finished"
        );
    }

    assert_eq!(
        success(call(&bridge, "mqtt.close", json!({"id": "mqtt-client"})))["removed"],
        true
    );
    server
        .join()
        .expect("MQTT fixture must complete every handshake");
    assert_error(
        &call(&bridge, "mqtt.status", json!({"id": "mqtt-client"})),
        "client_not_found",
    );
    assert_no_connection(&listener);
    bridge.close().unwrap();
}
