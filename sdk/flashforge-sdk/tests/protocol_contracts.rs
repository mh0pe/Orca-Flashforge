use flashforge_sdk::models::{DeviceId, DeviceSnapshot, MaterialMapping, PrintOptions};
use flashforge_sdk::protocol::{
    CloudFileJob, CloudFileMetadata, CloudLocalFileJob, CodecError, DeviceDetailDialect,
    MAX_DOCUMENT_BYTES, MaterialMappingDialect, decode_connection_status_event,
    decode_device_detail, decode_job_event, decode_local_job_response, encode_cloud_file_job,
    encode_cloud_local_file_job, encode_material_mappings,
};
use serde_json::{Value, json};

fn mappings() -> Vec<MaterialMapping> {
    vec![
        MaterialMapping {
            tool_id: 0,
            slot_id: 3,
            material_name: "PLA".into(),
            tool_material_color: "#FF0000".into(),
            slot_material_color: "#0000FF".into(),
        },
        MaterialMapping {
            tool_id: 1,
            slot_id: 7,
            material_name: "PETG".into(),
            tool_material_color: "#00FF00".into(),
            slot_material_color: "#FFFF00".into(),
        },
    ]
}

fn options() -> PrintOptions {
    PrintOptions {
        print_now: true,
        leveling_before_print: true,
        flow_calibration: false,
        first_layer_inspection: true,
        time_lapse_video: false,
        use_material_station: true,
    }
}

fn local_job() -> CloudLocalFileJob {
    CloudLocalFileJob {
        device_id: DeviceId::new("fixture-device").unwrap(),
        file_name: "fixture plate.3mf".into(),
        options: options(),
        gcode_tool_count: 2,
        material_mappings: mappings(),
    }
}

fn cloud_job() -> CloudFileJob {
    CloudFileJob {
        device_ids: vec![
            DeviceId::new("fixture-device").unwrap(),
            DeviceId::new("fixture-device-2").unwrap(),
        ],
        bucket: "fixture-bucket".into(),
        endpoint: "https://storage.invalid".into(),
        file: CloudFileMetadata {
            name: "fixture plate.3mf".into(),
            content_type: "3mf".into(),
            md5: "00000000000000000000000000000000".into(),
            size_bytes: 12345,
            storage_url: "https://storage.invalid/fixture.3mf".into(),
            storage_key: "fixture.3mf".into(),
        },
        thumbnail: CloudFileMetadata {
            name: "fixture.png".into(),
            content_type: "png".into(),
            md5: "11111111111111111111111111111111".into(),
            size_bytes: 234,
            storage_url: "https://storage.invalid/fixture.png".into(),
            storage_key: "fixture.png".into(),
        },
        union_id: "fixture-union".into(),
        plate_number: 2,
        options: options(),
        gcode_tool_count: 2,
        material_mappings: mappings(),
    }
}

fn parse(input: &[u8]) -> Value {
    serde_json::from_slice(input).unwrap()
}

#[test]
fn material_dialects_match_independent_fixtures_and_do_not_swap_colors() {
    assert_eq!(
        encode_material_mappings(MaterialMappingDialect::Lan, &mappings()),
        parse(include_bytes!("fixtures/material_mappings_lan.json")),
    );
    assert_eq!(
        encode_material_mappings(MaterialMappingDialect::Wan, &mappings()),
        parse(include_bytes!("fixtures/material_mappings_wan.json")),
    );
    assert_eq!(
        encode_material_mappings(MaterialMappingDialect::Wan, &[]),
        json!([]),
    );
}

#[test]
fn local_file_cloud_request_matches_recovered_contract() {
    assert_eq!(
        parse(&encode_cloud_local_file_job(&local_job()).unwrap()),
        parse(include_bytes!("fixtures/cloud_local_file_job.json")),
    );
}

#[test]
fn uploaded_file_cloud_request_preserves_distinct_leveling_key_and_metadata() {
    assert_eq!(
        parse(&encode_cloud_file_job(&cloud_job()).unwrap()),
        parse(include_bytes!("fixtures/cloud_file_job.json")),
    );
}

#[test]
fn all_false_print_options_are_real_booleans() {
    let mut request = local_job();
    request.options = PrintOptions::default();
    let body = parse(&encode_cloud_local_file_job(&request).unwrap());
    for field in [
        "printNow",
        "leveling",
        "flowCalibration",
        "firstLayerInspection",
        "timeLapseVideo",
        "useMs",
    ] {
        assert_eq!(body[field], false);
    }
}

#[test]
fn strings_are_owned_and_json_escaped_without_normalization() {
    let mut request = local_job();
    request.file_name = "quoted \"part\"\n雪.3mf".into();
    request.device_id = DeviceId::new(" exact opaque ID ").unwrap();
    let body = parse(&encode_cloud_local_file_job(&request).unwrap());
    assert_eq!(body["fileName"], request.file_name);
    assert_eq!(body["deviceID"], " exact opaque ID ");
}

#[test]
fn empty_mapping_array_does_not_invent_material_assignments() {
    let mut request = local_job();
    request.material_mappings.clear();
    let body = parse(&encode_cloud_local_file_job(&request).unwrap());
    assert_eq!(body["tCount"], 2);
    assert_eq!(body["ms"], json!([]));
}

#[test]
fn nonempty_mapping_count_must_match_declared_tool_count() {
    let mut request = local_job();
    request.material_mappings.pop();
    assert!(matches!(
        encode_cloud_local_file_job(&request),
        Err(CodecError::InvalidRequest {
            field: "material_mappings",
            ..
        })
    ));
}

#[test]
fn encoded_numeric_ranges_match_the_public_protocol_widths() {
    let mut local = local_job();
    local.gcode_tool_count = u32::MAX;
    assert!(matches!(
        encode_cloud_local_file_job(&local),
        Err(CodecError::InvalidRequest {
            field: "gcode_tool_count",
            ..
        })
    ));
    let mut cloud = cloud_job();
    cloud.file.size_bytes = i64::MAX as u64 + 1;
    assert!(matches!(
        encode_cloud_file_job(&cloud),
        Err(CodecError::InvalidRequest {
            field: "file.size_bytes",
            ..
        })
    ));
    cloud.file.size_bytes = 0;
    cloud.thumbnail.size_bytes = u64::MAX;
    assert!(matches!(
        encode_cloud_file_job(&cloud),
        Err(CodecError::InvalidRequest {
            field: "thumbnail.size_bytes",
            ..
        })
    ));
}

#[test]
fn cloud_job_requires_a_target() {
    let mut request = cloud_job();
    request.device_ids.clear();
    assert!(matches!(
        encode_cloud_file_job(&request),
        Err(CodecError::InvalidRequest {
            field: "device_ids",
            ..
        })
    ));
}

#[test]
fn three_device_dialects_normalize_to_the_same_selected_quantities() {
    let lan = decode_device_detail(
        DeviceDetailDialect::LanHttp,
        include_bytes!("fixtures/lan_device_detail.json"),
    )
    .unwrap();
    let mut cloud = decode_device_detail(
        DeviceDetailDialect::CloudHttp,
        include_bytes!("fixtures/cloud_device_detail.json"),
    )
    .unwrap();
    let mut connection =
        decode_connection_status_event(include_bytes!("fixtures/connection_status_event.json"))
            .unwrap();
    assert_eq!(cloud.device_id.as_ref().unwrap().as_str(), "fixture-device");
    assert_eq!(connection.job_id.as_ref().unwrap().as_str(), "fixture-job");
    assert_eq!(
        connection.reported_cumulative_print_seconds.unwrap().get(),
        0.0
    );
    cloud.device_id = None;
    cloud.job_id = None;
    connection.device_id = None;
    connection.job_id = None;
    connection.reported_cumulative_print_seconds = None;
    assert_eq!(lan, cloud);
    assert_eq!(lan, connection);
    assert_eq!(lan.print_duration.unwrap().get(), 90.5);
    assert_eq!(lan.print_progress.unwrap().get(), 0.25);
    assert_eq!(lan.cumulative_print_time.unwrap().get(), 12.5);
}

#[test]
fn missing_and_null_telemetry_remain_distinct_from_reported_zero() {
    assert_eq!(
        decode_device_detail(DeviceDetailDialect::LanHttp, b"{}").unwrap(),
        DeviceSnapshot::default(),
    );
    let missing =
        decode_device_detail(DeviceDetailDialect::LanHttp, br#"{"printDuration":null}"#).unwrap();
    assert!(missing.print_duration.is_none());
    let zero =
        decode_device_detail(DeviceDetailDialect::LanHttp, br#"{"printDuration":0}"#).unwrap();
    assert_eq!(zero.print_duration.unwrap().get(), 0.0);
    assert_ne!(missing, zero);
}

#[test]
fn cumulative_seconds_availability_is_transport_specific_and_never_derived() {
    let body = br#"{"cumulativePrintTime":2.5,"cumulativePrintTimeSecond":0}"#;
    for dialect in [DeviceDetailDialect::LanHttp, DeviceDetailDialect::CloudHttp] {
        let detail = decode_device_detail(dialect, body).unwrap();
        assert_eq!(detail.cumulative_print_time.unwrap().get(), 2.5);
        assert!(detail.reported_cumulative_print_seconds.is_none());
    }
    let reported = decode_device_detail(DeviceDetailDialect::Connection, body).unwrap();
    assert_eq!(
        reported.reported_cumulative_print_seconds.unwrap().get(),
        0.0
    );
    let unavailable = decode_device_detail(
        DeviceDetailDialect::Connection,
        br#"{"cumulativePrintTime":2.5}"#,
    )
    .unwrap();
    assert!(unavailable.reported_cumulative_print_seconds.is_none());
}

#[test]
fn transport_specific_keys_are_not_guessed_aliases() {
    let lan = decode_device_detail(
        DeviceDetailDialect::LanHttp,
        br#"{"progress":0.5,"duration":1}"#,
    )
    .unwrap();
    assert!(lan.print_progress.is_none());
    assert!(lan.print_duration.is_none());
    let cloud =
        decode_device_detail(DeviceDetailDialect::CloudHttp, br#"{"chamberTemp":30}"#).unwrap();
    assert!(cloud.chamber_temperature.is_none());
    let connection = decode_device_detail(
        DeviceDetailDialect::Connection,
        br#"{"chamberTemperature":30}"#,
    )
    .unwrap();
    assert!(connection.chamber_temperature.is_none());
}

#[test]
fn unknown_status_is_retained_and_empty_telemetry_job_means_no_active_job() {
    let detail = decode_device_detail(
        DeviceDetailDialect::CloudHttp,
        br#"{"status":"future_state","jobID":"","newField":{"a":1}}"#,
    )
    .unwrap();
    assert_eq!(detail.status.unwrap().as_wire(), "future_state");
    assert!(detail.job_id.is_none());
    let error =
        decode_device_detail(DeviceDetailDialect::CloudHttp, br#"{"deviceID":""}"#).unwrap_err();
    assert!(matches!(error, CodecError::Validation { .. }));
}

#[test]
fn bad_known_telemetry_fields_fail_instead_of_becoming_zero() {
    for body in [
        br#"{"printProgress":25}"#.as_slice(),
        br#"{"printProgress":-0.1}"#.as_slice(),
        br#"{"printDuration":-1}"#.as_slice(),
        br#"{"printDuration":"90"}"#.as_slice(),
        br#"{"rightTemp":false}"#.as_slice(),
        br#"{"status":1}"#.as_slice(),
    ] {
        assert!(decode_device_detail(DeviceDetailDialect::LanHttp, body).is_err());
    }
    assert!(decode_device_detail(DeviceDetailDialect::LanHttp, br#"{"rightTemp":-10}"#).is_ok());
}

#[test]
fn connection_status_requires_the_proven_envelope() {
    for body in [
        b"{}".as_slice(),
        br#"{"payload":null}"#,
        br#"{"payload":{"data":[]}}"#,
    ] {
        assert!(decode_connection_status_event(body).is_err());
    }
}

#[test]
fn http_acknowledgement_uses_capitalized_job_id_and_does_not_imply_execution() {
    let ack =
        decode_local_job_response(include_bytes!("fixtures/local_job_response.json")).unwrap();
    assert_eq!(ack.job_id.as_str(), "fixture-job");
    assert_eq!(ack.thumbnail_path, "https://storage.invalid/fixture.png");
    assert!(
        decode_local_job_response(br#"{"code":0,"data":{"jobId":"x","thumbPath":""}}"#).is_err()
    );
    assert!(
        decode_local_job_response(br#"{"code":0,"data":{"jobID":"","thumbPath":""}}"#).is_err()
    );
}

#[test]
fn remote_failure_is_preserved_without_requiring_success_fields() {
    assert!(matches!(
        decode_local_job_response(br#"{"code":701,"message":"synthetic failure"}"#),
        Err(CodecError::RemoteFailure { code: 701 })
    ));
    assert!(decode_local_job_response(br#"{"code":"0","data":{}}"#).is_err());
}

#[test]
fn job_event_percentage_and_error_absence_do_not_default_to_zero_or_empty() {
    let event = decode_job_event(include_bytes!("fixtures/job_event.json")).unwrap();
    assert_eq!(event.status, "future-firmware-state");
    assert_eq!(event.percentage, Some(0));
    assert_eq!(event.error_code.as_deref(), Some(""));
    let sparse =
        decode_job_event(br#"{"payload":{"jobId":"j","deviceId":"d","status":"unknown"}}"#)
            .unwrap();
    assert_eq!(sparse.percentage, None);
    assert_eq!(sparse.error_code, None);
}

#[test]
fn job_percentage_is_an_integer_percentage_and_event_ids_are_required() {
    for percentage in [json!(-1), json!(101), json!(0.5), json!("50")] {
        let body =
            json!({"payload":{"jobId":"j","deviceId":"d","status":"x","percentage":percentage}});
        assert!(decode_job_event(&serde_json::to_vec(&body).unwrap()).is_err());
    }
    for body in [
        br#"{"payload":{"jobId":"","deviceId":"d","status":"x"}}"#.as_slice(),
        br#"{"payload":{"jobID":"j","deviceId":"d","status":"x"}}"#.as_slice(),
        br#"{"payload":{"jobId":"j","deviceId":"","status":"x"}}"#.as_slice(),
    ] {
        assert!(decode_job_event(body).is_err());
    }
}

#[test]
fn invalid_json_shapes_trailing_data_and_oversized_documents_are_rejected() {
    for body in [b"[1,2]".as_slice(), b"{".as_slice(), b"{} {}".as_slice()] {
        assert!(decode_device_detail(DeviceDetailDialect::LanHttp, body).is_err());
    }
    let oversized = vec![b' '; MAX_DOCUMENT_BYTES + 1];
    assert!(matches!(
        decode_device_detail(DeviceDetailDialect::LanHttp, &oversized),
        Err(CodecError::DocumentTooLarge { .. })
    ));
    let mut request = local_job();
    request.file_name = "a".repeat(MAX_DOCUMENT_BYTES);
    assert!(matches!(
        encode_cloud_local_file_job(&request),
        Err(CodecError::DocumentTooLarge { .. })
    ));
}
