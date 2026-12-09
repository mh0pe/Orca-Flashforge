use flashforge_sdk::saved_devices::{SavedDeviceMetadata, plan_legacy_device_import};
use serde_json::json;

fn row(id: &str, name: &str) -> serde_json::Value {
    json!({"dev_id": id, "dev_name": name, "dev_placement": "Workshop", "dev_pid": "65535"})
}

#[test]
fn imports_only_the_four_retained_metadata_fields() {
    let document = json!({
        "local_machines": [{"dev_id":"opaque-id","dev_name":"Printer","dev_placement":"机房","dev_pid":"123",
            "host":"192.0.2.1", "access_code":"never-copy-pairing", "token":"never-copy-token"}],
        "selected_machine":"opaque-id", "user_token":"never-copy-session", "password":"never-copy-password",
    });
    let plan = plan_legacy_device_import(&serde_json::to_vec(&document).unwrap(), &[]).unwrap();
    assert_eq!(plan.added, 1);
    assert_eq!(
        plan.devices[0],
        SavedDeviceMetadata {
            device_id: "opaque-id".into(),
            name: "Printer".into(),
            placement: Some("机房".into()),
            product_id: Some(123),
        }
    );
    let serialized = serde_json::to_string(&plan).unwrap();
    for discarded in [
        "never-copy",
        "192.0.2.1",
        "selected_machine",
        "access_code",
        "token",
        "password",
    ] {
        assert!(!serialized.contains(discarded));
    }
}

#[test]
fn replay_is_idempotent_and_conflicts_preserve_current_metadata() {
    let input =
        serde_json::to_vec(&json!({"local_machines":[row("one","Original"), row("two","Second")]}))
            .unwrap();
    let first = plan_legacy_device_import(&input, &[]).unwrap();
    let replay = plan_legacy_device_import(&input, &first.devices).unwrap();
    assert_eq!(replay.devices, first.devices);
    assert_eq!((replay.added, replay.unchanged), (0, 2));
    let changed = serde_json::to_vec(
        &json!({"local_machines":[row("one","Incoming"), row("three","Third")]}),
    )
    .unwrap();
    let plan = plan_legacy_device_import(&changed, &first.devices).unwrap();
    assert_eq!(plan.conflicts, ["one"]);
    assert_eq!(plan.devices[0].name, "Original");
    assert_eq!(plan.devices[1].device_id, "two");
    assert_eq!(plan.devices[2].device_id, "three");
    assert_eq!(plan.added, 1);
}

#[test]
fn accepts_the_exact_windows_trailer_without_claiming_checksum_verification() {
    let json = r#"{"local_machines":[{"dev_id":"one","dev_name":""}]}"#;
    let with_trailer = format!("{json}\r\n# MD5 checksum 0123456789ABCDEF0123456789ABCDEF\r\n");
    let plan = plan_legacy_device_import(with_trailer.as_bytes(), &[]).unwrap();
    assert!(plan.checksum_trailer_present);
    assert_eq!(plan.devices[0].product_id, None);
    assert_eq!(plan.devices[0].placement, None);
    assert!(
        !plan_legacy_device_import(json.as_bytes(), &[])
            .unwrap()
            .checksum_trailer_present
    );
    for trailing in [
        "{}",
        "# arbitrary",
        "# MD5 checksum wrong",
        "# MD5 checksum 0123456789ABCDEF0123456789ABCDEF\n{}",
    ] {
        assert!(plan_legacy_device_import(format!("{json}\n{trailing}").as_bytes(), &[]).is_err());
    }
}

#[test]
fn malformed_ambiguous_and_oversized_inputs_are_rejected_without_partial_results() {
    for input in [
        json!({}),
        json!({"local_machines":null}),
        json!({"local_machines":[{"dev_id":"one"}]}),
        json!({"local_machines":[row("one","First"),row("one","Second")]}),
        json!({"local_machines":[row("","Name")]}),
        json!({"local_machines":[{"dev_id":"one","dev_name":"Name","dev_pid":123}]}),
        json!({"local_machines":[{"dev_id":"one","dev_name":"Name","dev_pid":"65536"}]}),
        json!({"local_machines":[row("one","bad\nname")]}),
    ] {
        assert!(plan_legacy_device_import(&serde_json::to_vec(&input).unwrap(), &[]).is_err());
    }
    let duplicate = SavedDeviceMetadata {
        device_id: "one".into(),
        name: "Name".into(),
        placement: None,
        product_id: None,
    };
    assert!(
        plan_legacy_device_import(br#"{"local_machines":[]}"#, &[duplicate.clone(), duplicate])
            .is_err()
    );
    assert!(plan_legacy_device_import(&vec![b' '; 1024 * 1024 + 1], &[]).is_err());
    let rows: Vec<_> = (0..257).map(|n| row(&n.to_string(), "Name")).collect();
    assert!(
        plan_legacy_device_import(
            &serde_json::to_vec(&json!({"local_machines":rows})).unwrap(),
            &[]
        )
        .is_err()
    );
}
