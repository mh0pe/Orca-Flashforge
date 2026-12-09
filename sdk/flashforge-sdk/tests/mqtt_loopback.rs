#![cfg(feature = "mqtt")]

//! Actual socket tests against a small, local MQTT 3.1.1 fixture broker.
//! Every endpoint is an ephemeral loopback listener. No production credentials.

use flashforge_sdk::{
    mqtt::{
        DisconnectKind, MqttAdapter, MqttConfig, MqttCredentials, MqttEndpoint, MqttError,
        MqttEvent, MqttEvents, MqttQos, StopReason, Subscription,
    },
    transport::{CancellationToken, DeliveryCertainty, Topic, TransportErrorKind},
};
use std::{
    io::{self, Read, Write},
    net::{SocketAddr, TcpListener, TcpStream},
    sync::{Arc, mpsc},
    thread,
    time::{Duration, Instant},
};

const TEST_TIMEOUT: Duration = Duration::from_secs(5);

fn listener() -> (TcpListener, SocketAddr) {
    let listener = TcpListener::bind("127.0.0.1:0").unwrap();
    listener.set_nonblocking(true).unwrap();
    let address = listener.local_addr().unwrap();
    (listener, address)
}

fn tls_listener() -> (TcpListener, SocketAddr) {
    // Match the client's localhost resolver ordering without weakening DNS-name
    // verification or spending the 500 ms budget on a different address family.
    let listener = TcpListener::bind(("localhost", 0)).unwrap();
    listener.set_nonblocking(true).unwrap();
    let address = listener.local_addr().unwrap();
    assert!(address.ip().is_loopback());
    (listener, address)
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
            Err(error) if error.kind() == io::ErrorKind::WouldBlock => {
                assert!(Instant::now() < deadline, "fixture accept timed out");
                thread::sleep(Duration::from_millis(5));
            }
            Err(error) => panic!("fixture accept: {error}"),
        }
    }
}

#[derive(Debug)]
struct Packet {
    header: u8,
    body: Vec<u8>,
}

fn read_packet(stream: &mut impl Read) -> io::Result<Packet> {
    let mut byte = [0u8; 1];
    stream.read_exact(&mut byte)?;
    let header = byte[0];
    let mut remaining = 0usize;
    let mut multiplier = 1usize;
    for index in 0..4 {
        stream.read_exact(&mut byte)?;
        remaining += usize::from(byte[0] & 0x7f) * multiplier;
        if byte[0] & 0x80 == 0 {
            if remaining > 1024 * 1024 {
                return Err(io::Error::new(
                    io::ErrorKind::InvalidData,
                    "fixture packet limit",
                ));
            }
            let mut body = vec![0; remaining];
            stream.read_exact(&mut body)?;
            return Ok(Packet { header, body });
        }
        if index == 3 {
            return Err(io::Error::new(io::ErrorKind::InvalidData, "invalid length"));
        }
        multiplier *= 128;
    }
    unreachable!()
}

fn write_packet(stream: &mut impl Write, header: u8, body: &[u8]) -> io::Result<()> {
    stream.write_all(&[header])?;
    let mut remaining = body.len();
    loop {
        let mut byte = (remaining % 128) as u8;
        remaining /= 128;
        if remaining != 0 {
            byte |= 0x80;
        }
        stream.write_all(&[byte])?;
        if remaining == 0 {
            break;
        }
    }
    stream.write_all(body)?;
    stream.flush()
}

fn application_packet(stream: &mut (impl Read + Write)) -> Packet {
    loop {
        let packet = read_packet(stream).unwrap();
        if packet.header >> 4 == 12 {
            write_packet(stream, 0xd0, &[]).unwrap();
        } else {
            return packet;
        }
    }
}

fn mqtt_string(bytes: &[u8], index: &mut usize) -> String {
    let size = usize::from(u16::from_be_bytes([bytes[*index], bytes[*index + 1]]));
    *index += 2;
    let value = String::from_utf8(bytes[*index..*index + size].to_vec()).unwrap();
    *index += size;
    value
}

fn encoded_string(value: &str) -> Vec<u8> {
    let mut encoded = (value.len() as u16).to_be_bytes().to_vec();
    encoded.extend_from_slice(value.as_bytes());
    encoded
}

#[derive(Debug)]
struct ConnectFields {
    client_id: String,
    username: Option<String>,
    password: Option<String>,
    clean_session: bool,
}

fn read_connect(stream: &mut impl Read) -> ConnectFields {
    let packet = read_packet(stream).unwrap();
    assert_eq!(packet.header, 0x10);
    let mut index = 0;
    assert_eq!(mqtt_string(&packet.body, &mut index), "MQTT");
    assert_eq!(packet.body[index], 4);
    let flags = packet.body[index + 1];
    assert_eq!(flags & 0x04, 0, "fixture expects no will");
    index += 4;
    let client_id = mqtt_string(&packet.body, &mut index);
    let username = (flags & 0x80 != 0).then(|| mqtt_string(&packet.body, &mut index));
    let password = (flags & 0x40 != 0).then(|| mqtt_string(&packet.body, &mut index));
    assert_eq!(index, packet.body.len());
    ConnectFields {
        client_id,
        username,
        password,
        clean_session: flags & 0x02 != 0,
    }
}

fn acknowledge_connection(stream: &mut impl Write) {
    write_packet(stream, 0x20, &[0, 0]).unwrap();
}

fn acknowledge_subscription(stream: &mut (impl Read + Write), expected_filter: &str) {
    let packet = application_packet(stream);
    assert_eq!(packet.header, 0x82);
    let mut index = 2;
    assert_eq!(mqtt_string(&packet.body, &mut index), expected_filter);
    assert!(packet.body[index] <= 2);
    assert_eq!(index + 1, packet.body.len());
    write_packet(stream, 0x90, &[packet.body[0], packet.body[1], 0]).unwrap();
}

fn broker_publish(stream: &mut impl Write, topic: &str, payload: &[u8]) {
    let mut body = encoded_string(topic);
    body.extend_from_slice(payload);
    write_packet(stream, 0x30, &body).unwrap();
}

fn config(address: SocketAddr) -> MqttConfig {
    let mut config = MqttConfig::new(
        MqttEndpoint::plaintext(address.ip().to_string(), address.port()).unwrap(),
        format!("fixture-client-{}", address.port()),
    );
    config.connection_timeout = Duration::from_millis(500);
    config.command_timeout = Duration::from_secs(1);
    config.shutdown_timeout = Duration::from_secs(2);
    config.keep_alive = Duration::from_secs(1);
    config.reconnect.initial_delay = Duration::from_millis(20);
    config.reconnect.maximum_delay = Duration::from_millis(50);
    config.reconnect.maximum_attempts = Some(3);
    config
}

fn event_category(event: &MqttEvent) -> String {
    match event {
        MqttEvent::Connected { .. } => "connected".into(),
        MqttEvent::Disconnected { reason, .. } => format!("disconnected:{reason:?}"),
        MqttEvent::SubscriptionAcknowledged { .. } => "subscription_acknowledged".into(),
        MqttEvent::UnsubscriptionAcknowledged { .. } => "unsubscription_acknowledged".into(),
        MqttEvent::PublicationAcknowledged { .. } => "publication_acknowledged".into(),
        MqttEvent::Message(_) => "message".into(),
    }
}

fn pending_event_categories(events: &MqttEvents) -> Vec<String> {
    std::iter::from_fn(|| events.try_recv().ok().flatten())
        .take(32)
        .map(|event| event_category(&event))
        .collect()
}

fn wait_event(events: &MqttEvents, predicate: impl Fn(&MqttEvent) -> bool) -> MqttEvent {
    let deadline = Instant::now() + TEST_TIMEOUT;
    let mut observed = Vec::new();
    loop {
        let remaining = deadline.saturating_duration_since(Instant::now());
        assert!(
            !remaining.is_zero(),
            "fixture event timed out; observed categories: {observed:?}"
        );
        let event = events.recv_timeout(remaining).unwrap_or_else(|error| {
            panic!("fixture event receive failed: {error:?}; observed categories: {observed:?}")
        });
        if predicate(&event) {
            return event;
        }
        observed.push(event_category(&event));
        if observed.len() > 32 {
            observed.remove(0);
        }
    }
}

#[test]
fn connect_auth_subscribe_receive_publish_and_clean_join() {
    let (listener, address) = listener();
    let username = format!("fixture-user-{}", address.port());
    let password = format!("fixture-password-{}", address.port());
    let mut cfg = config(address);
    let client_id = cfg.client_id.clone();
    cfg.credentials = Some(MqttCredentials::new(username.clone(), password.clone()).unwrap());
    cfg.subscriptions
        .push(Subscription::new("fixture/+/status", MqttQos::AtLeastOnce).unwrap());
    let broker = thread::spawn(move || {
        let mut stream = accept(&listener);
        let fields = read_connect(&mut stream);
        acknowledge_connection(&mut stream);
        acknowledge_subscription(&mut stream, "fixture/+/status");
        broker_publish(&mut stream, "fixture/device/status", b"{\"progress\":0.5}");
        let publish = application_packet(&mut stream);
        assert_eq!(publish.header, 0x30, "outgoing publications use QoS 0");
        let mut index = 0;
        assert_eq!(
            mqtt_string(&publish.body, &mut index),
            "fixture/device/commands"
        );
        assert_eq!(&publish.body[index..], b"synthetic-job");
        assert_eq!(application_packet(&mut stream).header, 0xe0);
        fields
    });

    let (adapter, events) = MqttAdapter::start(cfg).unwrap();
    let epoch = adapter
        .wait_connected(TEST_TIMEOUT, &CancellationToken::new())
        .unwrap();
    assert_eq!(epoch, 1);
    wait_event(&events, |event| {
        matches!(
            event,
            MqttEvent::SubscriptionAcknowledged { accepted: true, .. }
        )
    });
    let message = wait_event(&events, |event| matches!(event, MqttEvent::Message(_)));
    match message {
        MqttEvent::Message(message) => {
            assert_eq!(message.topic, "fixture/device/status");
            assert_eq!(message.payload, b"{\"progress\":0.5}");
            assert_eq!(message.connection_epoch, epoch);
        }
        _ => unreachable!(),
    }
    let receipt = adapter
        .publish_message(
            &Topic::new("fixture/device/commands").unwrap(),
            b"synthetic-job",
            &CancellationToken::new(),
        )
        .unwrap();
    assert!(receipt.local_message_id.unwrap().starts_with("mqtt:1:"));
    adapter.shutdown().unwrap();
    assert!(!adapter.status().connected);
    let fields = broker.join().unwrap();
    assert_eq!(fields.client_id, client_id);
    assert_eq!(fields.username.as_deref(), Some(username.as_str()));
    assert_eq!(fields.password.as_deref(), Some(password.as_str()));
    assert!(fields.clean_session);
}

#[test]
fn cancellation_before_admission_sends_no_publish() {
    let (listener, address) = listener();
    let broker = thread::spawn(move || {
        let mut stream = accept(&listener);
        read_connect(&mut stream);
        acknowledge_connection(&mut stream);
        assert_eq!(application_packet(&mut stream).header, 0xe0);
    });
    let (adapter, _events) = MqttAdapter::start(config(address)).unwrap();
    adapter
        .wait_connected(TEST_TIMEOUT, &CancellationToken::new())
        .unwrap();
    let cancellation = CancellationToken::new();
    cancellation.cancel();
    let error = adapter
        .publish_message(
            &Topic::new("fixture/commands").unwrap(),
            b"must-not-send",
            &cancellation,
        )
        .unwrap_err();
    assert_eq!(error.kind, TransportErrorKind::Cancelled);
    assert_eq!(error.delivery, DeliveryCertainty::NotSent);
    adapter.shutdown().unwrap();
    broker.join().unwrap();
}

#[test]
fn reconnect_restores_subscriptions_without_replaying_jobs() {
    reconnect_preserves_no_replay(MqttQos::AtMostOnce);
}

#[test]
fn reconnect_does_not_replay_an_unacknowledged_qos_one_publication() {
    reconnect_preserves_no_replay(MqttQos::AtLeastOnce);
}

#[test]
fn reconnect_does_not_replay_an_unacknowledged_qos_two_publication() {
    reconnect_preserves_no_replay(MqttQos::ExactlyOnce);
}

fn reconnect_preserves_no_replay(qos: MqttQos) {
    let (listener, address) = listener();
    let mut cfg = config(address);
    cfg.subscriptions
        .push(Subscription::new("fixture/status", MqttQos::AtMostOnce).unwrap());
    let broker = thread::spawn(move || {
        let mut first = accept(&listener);
        read_connect(&mut first);
        acknowledge_connection(&mut first);
        acknowledge_subscription(&mut first, "fixture/status");
        let publication = application_packet(&mut first);
        assert_eq!(
            publication.header,
            match qos {
                MqttQos::AtMostOnce => 0x30,
                MqttQos::AtLeastOnce => 0x32,
                MqttQos::ExactlyOnce => 0x34,
            }
        );
        drop(first);

        let mut second = accept(&listener);
        let fields = read_connect(&mut second);
        assert!(fields.clean_session);
        acknowledge_connection(&mut second);
        acknowledge_subscription(&mut second, "fixture/status");
        // Any replayed job here would be PUBLISH rather than the expected shutdown.
        assert_eq!(application_packet(&mut second).header, 0xe0);
    });
    let (adapter, events) = MqttAdapter::start(cfg).unwrap();
    wait_event(&events, |event| {
        matches!(
            event,
            MqttEvent::SubscriptionAcknowledged {
                connection_epoch: 1,
                accepted: true,
                ..
            }
        )
    });
    adapter
        .publish_message_with_qos(
            &Topic::new("fixture/job").unwrap(),
            b"single-admission",
            qos,
            &CancellationToken::new(),
        )
        .unwrap();
    wait_event(&events, |event| {
        matches!(
            event,
            MqttEvent::Disconnected {
                retry_after_millis: Some(_),
                ..
            }
        )
    });
    wait_event(&events, |event| {
        matches!(
            event,
            MqttEvent::SubscriptionAcknowledged {
                connection_epoch: 2,
                accepted: true,
                ..
            }
        )
    });
    assert_eq!(adapter.status().connection_epoch, Some(2));
    adapter.shutdown().unwrap();
    broker.join().unwrap();
}

#[test]
fn dynamic_subscription_and_unsubscription_are_encoded() {
    let (listener, address) = listener();
    let broker = thread::spawn(move || {
        let mut stream = accept(&listener);
        read_connect(&mut stream);
        acknowledge_connection(&mut stream);
        acknowledge_subscription(&mut stream, "fixture/dynamic/#");
        let unsubscribe = application_packet(&mut stream);
        assert_eq!(unsubscribe.header, 0xa2);
        let mut index = 2;
        assert_eq!(
            mqtt_string(&unsubscribe.body, &mut index),
            "fixture/dynamic/#"
        );
        write_packet(&mut stream, 0xb0, &unsubscribe.body[..2]).unwrap();
        assert_eq!(application_packet(&mut stream).header, 0xe0);
    });
    let (adapter, events) = MqttAdapter::start(config(address)).unwrap();
    adapter
        .wait_connected(TEST_TIMEOUT, &CancellationToken::new())
        .unwrap();
    adapter
        .subscribe(
            Subscription::new("fixture/dynamic/#", MqttQos::AtMostOnce).unwrap(),
            &CancellationToken::new(),
        )
        .unwrap();
    wait_event(&events, |event| {
        matches!(
            event,
            MqttEvent::SubscriptionAcknowledged { accepted: true, .. }
        )
    });
    adapter
        .unsubscribe("fixture/dynamic/#", &CancellationToken::new())
        .unwrap();
    wait_event(&events, |event| {
        matches!(event, MqttEvent::UnsubscriptionAcknowledged { .. })
    });
    adapter.shutdown().unwrap();
    broker.join().unwrap();
}

#[test]
fn rejected_credentials_are_terminal_and_not_blindly_retried() {
    let (listener, address) = listener();
    let broker = thread::spawn(move || {
        let mut stream = accept(&listener);
        read_connect(&mut stream);
        write_packet(&mut stream, 0x20, &[0, 5]).unwrap();
        drop(stream);
        listener
    });
    let (adapter, events) = MqttAdapter::start(config(address)).unwrap();
    assert_eq!(
        adapter.wait_connected(TEST_TIMEOUT, &CancellationToken::new()),
        Err(MqttError::WorkerStopped(StopReason::ConnectionRejected))
    );
    wait_event(&events, |event| {
        matches!(
            event,
            MqttEvent::Disconnected {
                reason: DisconnectKind::Rejected,
                retry_after_millis: None,
                ..
            }
        )
    });
    adapter.shutdown().unwrap();
    let listener = broker.join().unwrap();
    assert_eq!(
        listener.accept().unwrap_err().kind(),
        io::ErrorKind::WouldBlock
    );
}

#[test]
fn stalled_handshake_can_be_cancelled_and_joined() {
    let (listener, address) = listener();
    let (connected, accepted) = mpsc::sync_channel(1);
    let broker = thread::spawn(move || {
        let mut stream = accept(&listener);
        read_connect(&mut stream);
        connected.send(()).unwrap();
        let mut byte = [0];
        assert_eq!(stream.read(&mut byte).unwrap(), 0);
    });
    let (adapter, _events) = MqttAdapter::start(config(address)).unwrap();
    accepted.recv_timeout(TEST_TIMEOUT).unwrap();
    let cancellation = CancellationToken::new();
    cancellation.cancel();
    assert_eq!(
        adapter.wait_connected(TEST_TIMEOUT, &cancellation),
        Err(MqttError::Cancelled)
    );
    let started = Instant::now();
    adapter.shutdown().unwrap();
    assert!(started.elapsed() < Duration::from_secs(1));
    broker.join().unwrap();
}

#[test]
fn full_event_queue_is_an_explicit_terminal_outcome() {
    let (listener, address) = listener();
    let broker = thread::spawn(move || {
        let mut stream = accept(&listener);
        read_connect(&mut stream);
        acknowledge_connection(&mut stream);
        broker_publish(&mut stream, "fixture/status", b"bounded-event");
        let mut byte = [0];
        let _ = stream.read(&mut byte);
    });
    let mut cfg = config(address);
    cfg.event_capacity = 1;
    let (adapter, events) = MqttAdapter::start(cfg).unwrap();
    let deadline = Instant::now() + TEST_TIMEOUT;
    while adapter.status().stop_reason.is_none() {
        assert!(Instant::now() < deadline);
        thread::sleep(Duration::from_millis(5));
    }
    assert_eq!(
        adapter.status().stop_reason,
        Some(StopReason::EventQueueOverflow)
    );
    adapter.shutdown().unwrap();
    assert!(matches!(
        events.try_recv().unwrap(),
        Some(MqttEvent::Connected { .. })
    ));
    assert_eq!(
        events.try_recv(),
        Err(MqttError::WorkerStopped(StopReason::EventQueueOverflow))
    );
    broker.join().unwrap();
}

#[test]
fn dropping_event_consumer_stops_and_joins_the_worker() {
    let (listener, address) = listener();
    let broker = thread::spawn(move || {
        let mut stream = accept(&listener);
        read_connect(&mut stream);
        acknowledge_connection(&mut stream);
        assert_eq!(application_packet(&mut stream).header, 0xe0);
    });
    let (adapter, events) = MqttAdapter::start(config(address)).unwrap();
    adapter
        .wait_connected(TEST_TIMEOUT, &CancellationToken::new())
        .unwrap();
    drop(events);
    adapter.shutdown().unwrap();
    assert_eq!(
        adapter.status().stop_reason,
        Some(StopReason::EventConsumerDropped)
    );
    broker.join().unwrap();
}

#[allow(deprecated)] // Exercise the same explicitly selected provider as the client.
fn tls_server(name: &str) -> (Arc<rustls::ServerConfig>, Vec<u8>) {
    let generated = rcgen::generate_simple_self_signed(vec![name.to_owned()]).unwrap();
    let ca_pem = generated.cert.pem().into_bytes();
    let certificate = generated.cert.der().clone();
    let key = rustls::pki_types::PrivatePkcs8KeyDer::from(generated.key_pair.serialize_der());
    let config = rustls::ServerConfig::builder_with_provider(Arc::new(
        rustls::crypto::ring::default_provider(),
    ))
    .with_safe_default_protocol_versions()
    .unwrap()
    .with_no_client_auth()
    .with_single_cert(vec![certificate], key.into())
    .unwrap();
    (Arc::new(config), ca_pem)
}

#[test]
fn tls_accepts_the_injected_ca_and_verified_hostname() {
    let (listener, address) = tls_listener();
    let (server_config, ca_pem) = tls_server("localhost");
    let broker = thread::spawn(move || {
        let stream = accept(&listener);
        let connection = rustls::ServerConnection::new(server_config).unwrap();
        let mut tls = rustls::StreamOwned::new(connection, stream);
        read_connect(&mut tls);
        acknowledge_connection(&mut tls);
        assert_eq!(application_packet(&mut tls).header, 0xe0);
    });
    let mut cfg = config(address);
    cfg.endpoint = MqttEndpoint::tls_with_ca("localhost", address.port(), ca_pem).unwrap();
    let (adapter, events) = MqttAdapter::start(cfg).unwrap();
    adapter
        .wait_connected(TEST_TIMEOUT, &CancellationToken::new())
        .unwrap_or_else(|error| {
            panic!(
                "verified TLS connection failed: {error:?}; observed categories: {:?}",
                pending_event_categories(&events)
            )
        });
    adapter.shutdown().unwrap();
    broker.join().unwrap();
}

fn rejected_tls_test(certificate_name: &str, trust_ca: bool) {
    let (listener, address) = tls_listener();
    let (server_config, ca_pem) = tls_server(certificate_name);
    let broker = thread::spawn(move || {
        let stream = accept(&listener);
        let connection = rustls::ServerConnection::new(server_config).unwrap();
        let mut tls = rustls::StreamOwned::new(connection, stream);
        let mut application_byte = [0];
        assert!(
            tls.read(&mut application_byte).is_err(),
            "untrusted TLS must not send CONNECT"
        );
    });
    let mut cfg = config(address);
    cfg.reconnect.maximum_attempts = Some(1);
    cfg.endpoint = if trust_ca {
        MqttEndpoint::tls_with_ca("localhost", address.port(), ca_pem).unwrap()
    } else {
        MqttEndpoint::tls("localhost", address.port()).unwrap()
    };
    let (adapter, events) = MqttAdapter::start(cfg).unwrap();
    assert_eq!(
        adapter.wait_connected(TEST_TIMEOUT, &CancellationToken::new()),
        Err(MqttError::WorkerStopped(StopReason::RetryLimit))
    );
    wait_event(&events, |event| {
        matches!(
            event,
            MqttEvent::Disconnected {
                reason: DisconnectKind::Tls,
                retry_after_millis: None,
                ..
            }
        )
    });
    adapter.shutdown().unwrap();
    broker.join().unwrap();
}

#[test]
fn tls_rejects_untrusted_server_certificates() {
    rejected_tls_test("localhost", false);
}

#[test]
fn tls_rejects_a_trusted_certificate_for_the_wrong_hostname() {
    rejected_tls_test("different-name.invalid", true);
}

fn publication_acknowledgement(qos: MqttQos) {
    let (listener, address) = listener();
    let (seen_tx, seen_rx) = mpsc::channel();
    let (ack_tx, ack_rx) = mpsc::channel();
    let (pubrel_tx, pubrel_rx) = mpsc::channel();
    let (complete_tx, complete_rx) = mpsc::channel();
    let broker = thread::spawn(move || {
        let mut stream = accept(&listener);
        read_connect(&mut stream);
        acknowledge_connection(&mut stream);
        let packet = application_packet(&mut stream);
        assert_eq!(
            packet.header,
            if qos == MqttQos::AtLeastOnce {
                0x32
            } else {
                0x34
            }
        );
        let mut index = 0;
        assert_eq!(mqtt_string(&packet.body, &mut index), "fixture/login");
        let packet_id = [packet.body[index], packet.body[index + 1]];
        assert_ne!(u16::from_be_bytes(packet_id), 0);
        assert_eq!(&packet.body[index + 2..], b"synthetic-login");
        seen_tx.send(u16::from_be_bytes(packet_id)).unwrap();
        ack_rx.recv_timeout(TEST_TIMEOUT).unwrap();
        if qos == MqttQos::AtLeastOnce {
            write_packet(&mut stream, 0x40, &packet_id).unwrap();
        } else {
            write_packet(&mut stream, 0x50, &packet_id).unwrap();
            let release = application_packet(&mut stream);
            assert_eq!(release.header, 0x62);
            assert_eq!(release.body, packet_id);
            pubrel_tx.send(()).unwrap();
            complete_rx.recv_timeout(TEST_TIMEOUT).unwrap();
            write_packet(&mut stream, 0x70, &packet_id).unwrap();
        }
        assert_eq!(application_packet(&mut stream).header, 0xe0);
    });
    let (adapter, events) = MqttAdapter::start(config(address)).unwrap();
    adapter
        .wait_connected(TEST_TIMEOUT, &CancellationToken::new())
        .unwrap();
    wait_event(&events, |event| {
        matches!(event, MqttEvent::Connected { .. })
    });
    let receipt = adapter
        .publish_message_with_qos(
            &Topic::new("fixture/login").unwrap(),
            b"synthetic-login",
            qos,
            &CancellationToken::new(),
        )
        .unwrap();
    let packet_id = seen_rx.recv_timeout(TEST_TIMEOUT).unwrap();
    assert!(
        events.try_recv().unwrap().is_none(),
        "local admission is not a broker acknowledgement"
    );
    ack_tx.send(()).unwrap();
    if qos == MqttQos::ExactlyOnce {
        pubrel_rx.recv_timeout(TEST_TIMEOUT).unwrap();
        assert!(
            events.try_recv().unwrap().is_none(),
            "PUBREC does not complete QoS 2 delivery"
        );
        complete_tx.send(()).unwrap();
    }
    let ack = wait_event(&events, |event| {
        matches!(event, MqttEvent::PublicationAcknowledged { .. })
    });
    assert_eq!(
        ack,
        MqttEvent::PublicationAcknowledged {
            connection_epoch: 1,
            packet_id,
            local_message_id: receipt.local_message_id.unwrap(),
            qos,
        }
    );
    adapter.shutdown().unwrap();
    broker.join().unwrap();
}

#[test]
fn qos_one_correlates_puback_with_the_local_receipt() {
    publication_acknowledgement(MqttQos::AtLeastOnce);
}

#[test]
fn qos_two_waits_for_pubcomp_before_acknowledging_the_publication() {
    publication_acknowledgement(MqttQos::ExactlyOnce);
}
