use flashforge_sdk::discovery::*;
use std::net::{Ipv4Addr, SocketAddrV4};

const LEGACY: &[u8] = include_bytes!("fixtures/discovery_legacy.bin");
const EXTENDED: &[u8] = include_bytes!("fixtures/discovery_extended.bin");

#[test]
fn probe_encodes_reply_endpoint_and_caller_supplied_tail_exactly() {
    assert_eq!(
        encode_probe(
            SocketAddrV4::new(Ipv4Addr::new(192, 0, 2, 7), 18001),
            [0xab, 0xcd]
        ),
        [192, 0, 2, 7, 0x46, 0x51, 0xab, 0xcd]
    );
    assert_eq!(
        MULTICAST_TARGET,
        SocketAddrV4::new(Ipv4Addr::new(225, 0, 0, 9), 19000)
    );
    assert_eq!(BROADCAST_PORT, 48899);
}

#[test]
fn named_receiver_profile_pins_artifact_scope_and_canonical_tail() {
    let profile: ProbeProfile = serde_json::from_str("\"creator5_pro_firmware_43fd21\"").unwrap();
    assert_eq!(profile, ProbeProfile::Creator5ProFirmware43fd21);
    assert_eq!(
        profile.firmware_sha256(),
        "43fd21cd0a7566e7580b42ddb0024bc9d92f4fed2d32fb93f4c2b3cdd6c8c81d"
    );
    assert_eq!(
        encode_probe_for_profile(
            SocketAddrV4::new(Ipv4Addr::new(192, 0, 2, 7), 18001),
            profile
        ),
        [192, 0, 2, 7, 0x46, 0x51, 0, 0]
    );
    assert_eq!(
        serde_json::to_string(&profile).unwrap(),
        "\"creator5_pro_firmware_43fd21\""
    );
    assert!(serde_json::from_str::<ProbeProfile>("\"all_flashforge_devices\"").is_err());
}

#[test]
fn profile_config_preserves_explicit_host_choices_and_generic_tail_requirement() {
    let bind = SocketAddrV4::new(Ipv4Addr::LOCALHOST, 0);
    let target = SocketAddrV4::new(Ipv4Addr::LOCALHOST, 19000);
    let config = DiscoveryConfig::for_profile(
        ProbeProfile::Creator5ProFirmware43fd21,
        bind,
        vec![target],
        321,
        7,
        19,
    );
    assert_eq!(config.bind_address, bind);
    assert_eq!(config.targets, vec![target]);
    assert_eq!(config.probe_trailing_bytes, [0, 0]);
    assert_eq!(config.timeout_ms, 321);
    assert_eq!(config.max_devices, 7);
    assert_eq!(config.max_datagrams, 19);

    let mut generic = serde_json::to_value(config).unwrap();
    generic
        .as_object_mut()
        .unwrap()
        .remove("probe_trailing_bytes");
    assert!(serde_json::from_value::<DiscoveryConfig>(generic).is_err());
}

#[test]
fn legacy_fixture_reads_network_order_fields_and_sender_identity() {
    let sender = Ipv4Addr::new(192, 0, 2, 9);
    let device = decode_response(LEGACY, sender).unwrap();
    assert_eq!(device.serial_number, "SYNTHETIC-SN-001");
    assert_eq!(device.name, "Synthetic fixture printer");
    assert_eq!(device.ip_address, sender);
    assert_eq!(device.port, 8898);
    assert_eq!(device.vendor_id, 0x2b71);
    assert_eq!(device.product_id, 0x0102);
    assert_eq!(device.connection_mode, 0);
    assert_eq!(device.binding_status, 1);
    assert_eq!(device.binding_type, None);
}

#[test]
fn extended_binding_type_requires_its_own_marker_and_full_length() {
    assert_eq!(
        decode_response(EXTENDED, Ipv4Addr::LOCALHOST)
            .unwrap()
            .binding_type,
        Some(1)
    );
    let mut bytes = EXTENDED.to_vec();
    bytes[274] = 0;
    assert_eq!(
        decode_response(&bytes, Ipv4Addr::LOCALHOST)
            .unwrap()
            .binding_type,
        None
    );
    for length in 276..280 {
        assert_eq!(
            decode_response(&EXTENDED[..length], Ipv4Addr::LOCALHOST)
                .unwrap()
                .binding_type,
            None
        );
    }
}

#[test]
fn unknown_mode_and_binding_codes_are_retained() {
    let mut bytes = EXTENDED.to_vec();
    bytes[144] = 17;
    bytes[145] = 18;
    bytes[276] = 19;
    let device = decode_response(&bytes, Ipv4Addr::LOCALHOST).unwrap();
    assert_eq!(
        (
            device.connection_mode,
            device.binding_status,
            device.binding_type
        ),
        (17, 18, Some(19))
    );
}

#[test]
fn every_truncated_prefix_and_oversize_frame_fails_without_partial_data() {
    for length in 0..LEGACY_RESPONSE_BYTES {
        assert!(matches!(
            decode_response(&LEGACY[..length], Ipv4Addr::LOCALHOST),
            Err(DiscoveryError::InvalidLength { .. })
        ));
    }
    assert!(decode_response(&vec![0; MAX_RESPONSE_BYTES + 1], Ipv4Addr::LOCALHOST).is_err());
    let mut bytes = LEGACY.to_vec();
    bytes[140] ^= 1;
    assert!(matches!(
        decode_response(&bytes, Ipv4Addr::LOCALHOST),
        Err(DiscoveryError::InvalidSignature)
    ));
}

#[test]
fn bounded_strings_and_required_identity_follow_documented_sdk_policy() {
    let mut bytes = LEGACY.to_vec();
    bytes[..128].fill(b'x');
    assert!(decode_response(&bytes, Ipv4Addr::LOCALHOST).is_err());
    let mut bytes = LEGACY.to_vec();
    bytes[0] = 0xff;
    assert!(decode_response(&bytes, Ipv4Addr::LOCALHOST).is_err());
    let mut bytes = LEGACY.to_vec();
    bytes[146] = 0;
    assert!(decode_response(&bytes, Ipv4Addr::LOCALHOST).is_err());
    let mut bytes = LEGACY.to_vec();
    bytes[142..144].fill(0);
    assert!(decode_response(&bytes, Ipv4Addr::LOCALHOST).is_err());
    let mut bytes = LEGACY.to_vec();
    bytes[0] = 0;
    assert_eq!(
        decode_response(&bytes, Ipv4Addr::LOCALHOST).unwrap().name,
        ""
    );
}

#[test]
fn device_dto_roundtrip_preserves_absent_extension() {
    let device = decode_response(LEGACY, Ipv4Addr::LOCALHOST).unwrap();
    let bytes = serde_json::to_vec(&device).unwrap();
    assert_eq!(
        serde_json::from_slice::<DiscoveredDevice>(&bytes).unwrap(),
        device
    );
}

#[cfg(feature = "discovery")]
mod socket_tests {
    use super::*;
    use flashforge_sdk::transport::CancellationToken;
    use std::net::{SocketAddr, UdpSocket};
    use std::time::{Duration, Instant};

    fn config(target: SocketAddrV4) -> DiscoveryConfig {
        DiscoveryConfig {
            bind_address: SocketAddrV4::new(Ipv4Addr::LOCALHOST, 0),
            targets: vec![target],
            probe_trailing_bytes: [0xab, 0xcd],
            timeout_ms: 1000,
            max_devices: 8,
            max_datagrams: 3,
        }
    }

    #[test]
    fn loopback_discovery_verifies_probe_deduplication_and_datagram_bound() {
        let peer = UdpSocket::bind((Ipv4Addr::LOCALHOST, 0)).unwrap();
        peer.set_read_timeout(Some(Duration::from_secs(2))).unwrap();
        let SocketAddr::V4(target) = peer.local_addr().unwrap() else {
            unreachable!()
        };
        let worker = std::thread::spawn(move || {
            let mut probe = [0; 32];
            let (count, sender) = peer.recv_from(&mut probe).unwrap();
            assert_eq!(count, PROBE_BYTES);
            assert_eq!(&probe[..4], &[127, 0, 0, 1]);
            assert_eq!(&probe[4..6], &sender.port().to_be_bytes());
            assert_eq!(&probe[6..8], &[0xab, 0xcd]);
            peer.send_to(LEGACY, sender).unwrap();
            peer.send_to(EXTENDED, sender).unwrap();
            peer.send_to(b"synthetic invalid response", sender).unwrap();
        });
        let report = discover(&config(target), &CancellationToken::new()).unwrap();
        worker.join().unwrap();
        assert_eq!(report.devices.len(), 1);
        assert_eq!(report.devices[0].binding_type, None);
        assert_eq!(report.duplicate_datagrams, 1);
        assert_eq!(report.rejected_datagrams, 1);
        assert!(report.datagram_limit_reached);
        assert!(!report.device_limit_reached);
    }

    #[test]
    fn cancellation_stops_waiting_without_waiting_for_the_scan_deadline() {
        let peer = UdpSocket::bind((Ipv4Addr::LOCALHOST, 0)).unwrap();
        let SocketAddr::V4(target) = peer.local_addr().unwrap() else {
            unreachable!()
        };
        let token = CancellationToken::new();
        let cancellation = token.clone();
        let worker = std::thread::spawn(move || {
            std::thread::sleep(Duration::from_millis(30));
            cancellation.cancel();
        });
        let mut settings = config(target);
        settings.timeout_ms = 5000;
        let start = Instant::now();
        assert!(matches!(
            discover(&settings, &token),
            Err(DiscoveryError::Cancelled)
        ));
        assert!(start.elapsed() < Duration::from_secs(2));
        worker.join().unwrap();
    }

    #[test]
    fn timeout_is_bounded_and_precancelled_attempts_return_immediately() {
        let peer = UdpSocket::bind((Ipv4Addr::LOCALHOST, 0)).unwrap();
        let SocketAddr::V4(target) = peer.local_addr().unwrap() else {
            unreachable!()
        };
        let mut settings = config(target);
        settings.timeout_ms = 40;
        let start = Instant::now();
        assert!(
            discover(&settings, &CancellationToken::new())
                .unwrap()
                .devices
                .is_empty()
        );
        assert!(start.elapsed() < Duration::from_secs(2));
        let cancelled = CancellationToken::new();
        cancelled.cancel();
        assert!(matches!(
            discover(&settings, &cancelled),
            Err(DiscoveryError::Cancelled)
        ));
    }

    #[test]
    fn invalid_configuration_fails_before_network_use() {
        let target = SocketAddrV4::new(Ipv4Addr::LOCALHOST, 1);
        let mut settings = config(target);
        settings.bind_address.set_ip(Ipv4Addr::UNSPECIFIED);
        assert!(matches!(
            discover(&settings, &CancellationToken::new()),
            Err(DiscoveryError::InvalidConfiguration(_))
        ));
        let mut settings = config(target);
        settings.targets.clear();
        assert!(discover(&settings, &CancellationToken::new()).is_err());
        let mut settings = config(target);
        settings.timeout_ms = 0;
        assert!(discover(&settings, &CancellationToken::new()).is_err());
        let mut settings = config(target);
        settings.max_datagrams = 0;
        assert!(discover(&settings, &CancellationToken::new()).is_err());
    }
}
