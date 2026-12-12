use flashforge_sdk::cloud::{CloudMethod, CloudSession};
use flashforge_sdk::presets::*;
use flashforge_sdk::protocol::{CodecError, MAX_DOCUMENT_BYTES};
use serde_json::json;
use std::collections::BTreeMap;

fn session() -> CloudSession {
    CloudSession {
        client_id: "synthetic-client".into(),
        access_token: "synthetic-token".into(),
        user_agent: "offline-fixture/1".into(),
    }
}

#[test]
fn exact_preset_routes_and_metadata_are_separate_from_values() {
    let query = build_preset_query_request(&session()).unwrap();
    assert_eq!(query.method, CloudMethod::Get);
    assert_eq!(
        query.relative_path,
        "/api/v3/model/preset-setting/user-preset/query"
    );
    assert_eq!(query.body_json, None);
    let values = BTreeMap::from([
        ("setting_id".into(), "old-id".into()),
        ("type".into(), "filament".into()),
        ("base_id".into(), "base-1".into()),
        ("baseId".into(), "ignored-fallback".into()),
        ("name".into(), "old-name".into()),
        ("updated_time".into(), "1700000000000".into()),
        ("deleted".into(), "false".into()),
        ("inherits".into(), "Generic PLA".into()),
        ("nozzle_temperature".into(), "220".into()),
    ]);
    let input = PresetPushRequest::from_orca_values("new-id", "PLA test", &values).unwrap();
    let push = build_preset_push_request(&session(), &input).unwrap();
    assert_eq!(push.method, CloudMethod::Post);
    assert_eq!(
        push.relative_path,
        "/api/v3/model/preset-setting/user-preset/push"
    );
    assert_eq!(
        push.body_json,
        Some(
            json!({"settingId":"new-id","name":"PLA test","type":"filament",
        "baseId":"base-1","inherits":"Generic PLA","values":{"nozzle_temperature":"220"}})
        )
    );
    let delete = build_preset_delete_request(&session(), "new-id").unwrap();
    assert_eq!(delete.method, CloudMethod::Post);
    assert_eq!(delete.body_json, Some(json!({"settingId":"new-id"})));
}

#[test]
fn preset_list_retains_tombstones_missing_metadata_and_structured_values() {
    let records =
        decode_preset_query_response(include_bytes!("fixtures/cloud_presets.json")).unwrap();
    assert_eq!(records.len(), 3);
    assert_eq!(
        records[0]
            .updated_time
            .as_ref()
            .unwrap()
            .unix_epoch_milliseconds,
        1700000000000
    );
    let values = records[0].orca_values();
    assert_eq!(values["updated_time"], "1700000000000");
    assert_eq!(values["temperature"], "220");
    assert_eq!(values["enabled"], "true");
    assert_eq!(values["array"], "[1,2]");
    assert_eq!(records[1].deleted, Some(true));
    assert_eq!(records[2].preset_type, None);
    assert_eq!(records[2].values, None);
    assert!(!records[2].orca_values().contains_key("type"));
}

#[test]
fn preset_timestamp_numeric_iso_offset_and_fraction_forms_agree() {
    assert_eq!(normalize_updated_time("1700000000").unwrap(), 1700000000000);
    assert_eq!(
        normalize_updated_time("1700000000000").unwrap(),
        1700000000000
    );
    assert_eq!(normalize_updated_time("1970-01-01T00:00:00Z").unwrap(), 0);
    assert_eq!(normalize_updated_time("1970-01-01T00:00:00").unwrap(), 0);
    assert_eq!(
        normalize_updated_time("1970-01-01T01:30:00+01:30").unwrap(),
        0
    );
    assert_eq!(
        normalize_updated_time("1969-12-31T18:00:00-06:00").unwrap(),
        0
    );
    assert_eq!(
        normalize_updated_time("2000-02-29T12:00:00.123456z").unwrap(),
        951825600123
    );
    assert_eq!(
        normalize_updated_time("1969-12-31T23:59:59.999500Z").unwrap(),
        0
    );
    assert_eq!(
        normalize_updated_time("1969-12-31T23:59:59.998500Z").unwrap(),
        -1
    );
    for bad in [
        "",
        "123",
        "2025-02-29T00:00:00Z",
        "1900-02-29T00:00:00Z",
        "2024-01-01T24:00:00Z",
        "2024-01-01T00:00:00+24:00",
        "2024-01-01T00:00:00+01:99",
        "2024-01-01T00:00:60Z",
        "2024-01-01T00:00:00.1234567Z",
        "２０２４-01-01T00:00:00Z",
    ] {
        assert!(normalize_updated_time(bad).is_err(), "{bad}");
    }
}

#[test]
fn query_and_write_timestamp_alias_precedence_differs() {
    let query = json!({"code":200,"data":{"settings":[{"settingId":"s",
        "updatedTime":"1700000000","updateTime":"1700000001"}]}});
    let record = decode_preset_query_response(&serde_json::to_vec(&query).unwrap())
        .unwrap()
        .remove(0);
    assert_eq!(
        record.updated_time.unwrap().unix_epoch_milliseconds,
        1700000000000
    );
    let write=decode_preset_push_response(br#"{"code":"200","data":{"settingId":"s","updateTime":"1700000001","updatedTime":"1700000000"}}"#).unwrap();
    assert_eq!(write.updated_time.unix_epoch_milliseconds, 1700000001000);
    assert!(decode_preset_push_response(br#"{"code":0,"data":{"settingId":"s"}}"#).is_err());
}

#[test]
fn delete_is_correlated_and_not_found_is_explicit() {
    assert_eq!(
        decode_preset_delete_response(br#"{"code":"120003"}"#, "s").unwrap(),
        PresetDeleteOutcome::AlreadyAbsent {
            setting_id: "s".into()
        }
    );
    assert_eq!(
        decode_preset_delete_response(br#"{"code":0,"data":{"settingId":"s"}}"#, "s").unwrap(),
        PresetDeleteOutcome::Deleted {
            setting_id: "s".into()
        }
    );
    assert!(
        decode_preset_delete_response(br#"{"code":0,"data":{"settingId":"other"}}"#, "s").is_err()
    );
    assert!(matches!(
        decode_preset_query_response(br#"{"code":120004}"#),
        Err(CodecError::RemoteFailure { code: 120004 })
    ));
    for code in [json!("00"), json!(0.0), json!(true), json!("success")] {
        let value = json!({"code":code,"data":{"settings":[]}});
        assert!(decode_preset_query_response(&serde_json::to_vec(&value).unwrap()).is_err());
    }
}

#[test]
fn typed_push_rejects_metadata_inside_values_and_bounds_data() {
    let mut request = PresetPushRequest {
        setting_id: "s".into(),
        name: "test".into(),
        preset_type: "filament".into(),
        base_id: "".into(),
        inherits: "".into(),
        values: BTreeMap::from([("updated_time".into(), "1700000000".into())]),
    };
    assert!(build_preset_push_request(&session(), &request).is_err());
    request.values.clear();
    request
        .values
        .insert("description".into(), "x".repeat(MAX_DOCUMENT_BYTES));
    assert!(matches!(
        build_preset_push_request(&session(), &request),
        Err(CodecError::DocumentTooLarge { .. })
    ));
    assert!(matches!(
        decode_preset_query_response(&vec![b' '; MAX_DOCUMENT_BYTES + 1]),
        Err(CodecError::DocumentTooLarge { .. })
    ));
    assert!(
        decode_preset_query_response(
            br#"{"code":0,"data":{"settings":[{"settingId":"s","deleted":1}]}}"#
        )
        .is_err()
    );
}
