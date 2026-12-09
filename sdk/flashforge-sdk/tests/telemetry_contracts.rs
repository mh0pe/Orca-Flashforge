use flashforge_sdk::protocol::{CodecError, DeviceDetailDialect};
use flashforge_sdk::telemetry::*;
use serde_json::{Value, json};

#[test]
fn lan_extended_telemetry_preserves_reported_units_and_unknown_states() {
    let data = decode_extended_device_detail(
        DeviceDetailDialect::LanHttp,
        include_bytes!("fixtures/extended_lan_detail.json"),
    )
    .unwrap();
    assert_eq!(data.nozzles.declared_count, Some(2));
    assert_eq!(data.nozzles.temperatures.unwrap()[1].get(), 205.25);
    assert_eq!(data.capabilities.camera.unwrap().enabled(), Some(true));
    assert_eq!(data.capabilities.lidar.unwrap().enabled(), Some(false));
    assert_eq!(data.capabilities.move_control.unwrap().enabled(), None);
    assert_eq!(data.capabilities.extrude_control.unwrap().code(), 17);
    assert_eq!(data.coordinate.unwrap().x_mm, -1.25);
    let station = data.material_station.unwrap();
    assert_eq!(station.declared_slot_count, Some(2));
    assert_eq!(station.current_load_slot, Some(-1));
    let slots = station.slots.unwrap();
    assert_eq!(slots[0].has_filament, Some(false));
    assert_eq!(slots[0].material_name.as_deref(), Some(""));
    assert_eq!(slots[1].material_color.as_deref(), Some("#123456"));
    assert_eq!(data.independent_material.unwrap().state_action, Some(99));
    assert_eq!(data.cooling_fan.unwrap().get(), 1.0);
    assert_eq!(data.cooling_left_fan.unwrap().get(), 0.25);
    assert_eq!(data.chamber_fan.unwrap().get(), 0.0);
    assert_eq!(data.print_speed_percent, Some(150.0));
    assert_eq!(data.clear_fan_status.as_deref(), Some("future-state"));
    assert_eq!(data.error_code.as_deref(), Some(""));
}

#[test]
fn connection_fields_use_the_observed_spelling_and_not_lan_aliases() {
    let data = decode_extended_connection_status_event(include_bytes!(
        "fixtures/extended_connection_status.json"
    ))
    .unwrap();
    assert_eq!(data.nozzles.declared_count, Some(1));
    assert_eq!(data.has_left_filament, Some(true));
    assert_eq!(data.has_material_station, Some(false));
    assert_eq!(data.current_print_speed_mm_per_second, Some(80.25));
    assert_eq!(data.cooling_fan.unwrap().get(), 0.5);
    assert_eq!(data.internal_fan_status.as_deref(), Some("close"));
    assert_eq!(data.material_station.unwrap().slots, Some(vec![]));
    assert!(data.independent_material.is_none());
}

#[test]
fn camera_metadata_is_retained_without_rewriting_url_or_format() {
    let data = decode_extended_device_detail(
        DeviceDetailDialect::LanHttp,
        include_bytes!("fixtures/extended_lan_detail.json"),
    )
    .unwrap();
    assert_eq!(data.camera_live_format.as_deref(), Some("FLV"));
    assert_eq!(
        data.camera_stream_url.as_deref(),
        Some("https://camera.invalid/live.m3u8?fixture=synthetic")
    );
}

#[test]
fn connection_format_hint_falls_back_to_payload_only_when_inner_key_is_absent() {
    let data =
        decode_extended_connection_status_event(br#"{"payload":{"liveFormat":"flv","data":{}}}"#)
            .unwrap();
    assert_eq!(data.camera_live_format.as_deref(), Some("flv"));
    let data = decode_extended_connection_status_event(
        br#"{"payload":{"liveFormat":"flv","data":{"liveFormat":"m3u8"}}}"#,
    )
    .unwrap();
    assert_eq!(data.camera_live_format.as_deref(), Some("m3u8"));
    let data = decode_extended_connection_status_event(
        br#"{"payload":{"liveFormat":"flv","data":{"liveFormat":null}}}"#,
    )
    .unwrap();
    assert!(data.camera_live_format.is_none());
}

#[test]
fn lan_response_requires_success_and_top_level_detail() {
    let data = decode_lan_detail_response(br#"{"code":0,"detail":{"camera":1}}"#).unwrap();
    assert_eq!(data.capabilities.camera.unwrap().enabled(), Some(true));
    assert!(matches!(
        decode_lan_detail_response(br#"{"code":17}"#),
        Err(CodecError::RemoteFailure { code: 17 })
    ));
    for bad in [
        br#"{"code":0,"data":{"detail":{}}}"#.as_slice(),
        br#"{"code":0,"detail":[]}"#,
        br#"{"code":0.0,"detail":{}}"#,
    ] {
        assert!(decode_lan_detail_response(bad).is_err());
    }
}

#[test]
fn missing_zero_null_and_empty_remain_distinct() {
    let missing = decode_extended_device_detail(DeviceDetailDialect::CloudHttp, b"{}").unwrap();
    assert_eq!(missing, DeviceTelemetry::default());
    let data = decode_extended_device_detail(DeviceDetailDialect::CloudHttp,
        br#"{"nozzleCount":0,"nozzleTemps":[],"nozzleTargetTemps":null,"hasMs":false,"hlsStream":"","matlStationInfo":{}}"#).unwrap();
    assert_eq!(data.nozzles.declared_count, Some(0));
    assert_eq!(data.nozzles.temperatures, Some(vec![]));
    assert!(data.nozzles.target_temperatures.is_none());
    assert_eq!(data.camera_stream_url.as_deref(), Some(""));
    assert_eq!(
        data.material_station,
        Some(MaterialStationTelemetry::default())
    );
}

#[test]
fn partial_arrays_do_not_invent_a_count_or_missing_temperatures() {
    let data = decode_extended_device_detail(
        DeviceDetailDialect::LanHttp,
        br#"{"nozzleTemps":[21.25],"matlStationInfo":{"slotCnt":4}}"#,
    )
    .unwrap();
    assert!(data.nozzles.declared_count.is_none());
    assert_eq!(data.nozzles.temperatures.unwrap()[0].get(), 21.25);
    assert!(data.material_station.unwrap().slots.is_none());
}

#[test]
fn bad_known_fields_and_conflicting_array_counts_fail() {
    let bad = [
        json!({"nozzleCnt":2,"nozzleTemps":[200]}),
        json!({"nozzleCnt":-1}),
        json!({"nozzleTemps":[true]}),
        json!({"camera":true}),
        json!({"camera":1.5}),
        json!({"cameraStreamUrl":{}}),
        json!({"hasMatlStation":1}),
        json!({"coordinate":[1,2]}),
        json!({"coordinate":[1,"2",3]}),
        json!({"coolingFanSpeed":101}),
        json!({"currentPrintSpeed":-1}),
        json!({"matlStationInfo":{"slotCnt":1,"slotInfos":[]}}),
        json!({"matlStationInfo":{"slotInfos":[{"hasFilament":0}]}}),
        json!({"indepMatlInfo":[]}),
    ];
    for document in bad {
        assert!(
            decode_extended_device_detail(
                DeviceDetailDialect::LanHttp,
                &serde_json::to_vec(&document).unwrap()
            )
            .is_err(),
            "{document}"
        );
    }
}

#[test]
fn nested_field_errors_point_to_the_slot() {
    let error = decode_extended_device_detail(
        DeviceDetailDialect::LanHttp,
        br#"{"matlStationInfo":{"slotInfos":[{"slotId":"wrong"}]}}"#,
    )
    .unwrap_err();
    assert!(
        matches!(error, CodecError::InvalidField { field, .. } if field == "$.matlStationInfo.slotInfos[0].slotId")
    );
}

#[test]
fn extended_connection_decoder_requires_the_proven_envelope() {
    for input in [
        b"{}".as_slice(),
        br#"{"data":{}}"#,
        br#"{"payload":{}}"#,
        br#"{"payload":{"data":[]}}"#,
    ] {
        assert!(decode_extended_connection_status_event(input).is_err());
    }
}

#[test]
fn dto_roundtrip_keeps_unknown_capabilities_and_reported_zero() {
    let data = decode_extended_device_detail(
        DeviceDetailDialect::LanHttp,
        include_bytes!("fixtures/extended_lan_detail.json"),
    )
    .unwrap();
    let encoded = serde_json::to_vec(&data).unwrap();
    assert_eq!(
        serde_json::from_slice::<DeviceTelemetry>(&encoded).unwrap(),
        data
    );
    let wire: Value = serde_json::from_slice(&encoded).unwrap();
    assert_eq!(wire["capabilities"]["extrude_control"], 17);
    assert_eq!(wire["chamber_fan"], 0.0);
}

#[test]
fn desktop_lan_fields_preserve_signed_offsets_units_and_opaque_metadata() {
    let data = decode_extended_device_detail(
        DeviceDetailDialect::LanHttp,
        include_bytes!("fixtures/desktop_lan_telemetry.json"),
    )
    .unwrap();
    assert_eq!(data.product_id, Some(258));
    assert_eq!(data.measure.as_deref(), Some("220*220*250"));
    assert_eq!(data.mac_address.as_deref(), Some("02:00:00:00:00:01"));
    assert_eq!(data.reported_ip_address.as_deref(), Some("192.0.2.12"));
    assert_eq!(data.location.as_deref(), Some("Synthetic test room"));
    assert_eq!(
        data.print_file_name.as_deref(),
        Some("synthetic-current-job.gcode")
    );
    assert_eq!(
        data.print_file_thumbnail_url.as_deref(),
        Some("https://thumbnail.invalid/synthetic.png")
    );
    assert_eq!(data.print_layer, Some(0));
    assert_eq!(data.target_print_layer, Some(240));
    assert_eq!(data.fill_fraction.unwrap().get(), 0.125);
    assert_eq!(data.z_axis_compensation_mm, Some(-0.15));
    assert_eq!(data.right_filament_type.as_deref(), Some("SYNTHETIC-PLA"));
    assert_eq!(data.left_filament_type.as_deref(), Some("SYNTHETIC-PETG"));
    assert_eq!(data.estimated_right_length.unwrap().get(), 1234.5);
    assert_eq!(data.estimated_left_length.unwrap().get(), 0.0);
    assert_eq!(data.estimated_right_weight, Some(3.25));
    assert_eq!(data.estimated_left_weight, Some(0.0));
    assert!(data.model_weight.is_none());
    assert_eq!(data.auto_shutdown_status.as_deref(), Some("future-state"));
    assert_eq!(data.auto_shutdown_after.unwrap().get(), 1.5);
    assert_eq!(data.tvoc, Some(0.125));
}

#[test]
fn cloud_entry_takes_product_id_from_outer_scope_and_keeps_model_weight_separate() {
    let data =
        decode_cloud_device_entry(include_bytes!("fixtures/desktop_cloud_device_entry.json"))
            .unwrap();
    assert_eq!(data.product_id, Some(258));
    assert_eq!(data.left_filament_type.as_deref(), Some("SYNTHETIC-PETG"));
    assert_eq!(data.model_weight, Some(3.25));
    assert!(data.estimated_right_weight.is_none());
    assert!(data.estimated_left_weight.is_none());
    assert_eq!(data.estimated_right_length.unwrap().get(), 1234.5);
    assert_eq!(data.estimated_left_length.unwrap().get(), 0.0);
    assert_eq!(data.print_layer, Some(0));
    assert_eq!(data.target_print_layer, Some(240));
    assert_eq!(data.fill_fraction.unwrap().get(), 0.125);
    assert_eq!(data.z_axis_compensation_mm, Some(-0.15));
    assert_eq!(data.auto_shutdown_after.unwrap().get(), 1.5);
    assert_eq!(data.tvoc, Some(-1.0));
    let entry: Value =
        serde_json::from_slice(include_bytes!("fixtures/desktop_cloud_device_entry.json")).unwrap();
    let inner = decode_extended_device_detail(
        DeviceDetailDialect::CloudHttp,
        &serde_json::to_vec(&entry["detail"]).unwrap(),
    )
    .unwrap();
    assert!(inner.product_id.is_none());
    assert_eq!(inner.model_weight, data.model_weight);
}

#[test]
fn connection_product_id_is_hexadecimal_and_uses_lowercase_left_filament_key() {
    let data = decode_extended_connection_status_event(
        br#"{"payload":{"data":{"pid":"0x0102","leftFilamentType":"PLA","LeftFilamentType":"wrong","fileName":"job.gcode","modelWeight":0,"estimatedLeftWeight":99,"delayTime":0}}}"#,
    ).unwrap();
    assert_eq!(data.product_id, Some(258));
    assert_eq!(data.left_filament_type.as_deref(), Some("PLA"));
    assert_eq!(data.print_file_name.as_deref(), Some("job.gcode"));
    assert_eq!(data.model_weight, Some(0.0));
    assert!(data.estimated_left_weight.is_none());
    assert_eq!(data.auto_shutdown_after.unwrap().get(), 0.0);
}

#[test]
fn cloud_entry_requires_the_observed_outer_shape_and_complete_hex_id() {
    for input in [
        json!({"detail":{}}),
        json!({"pid":"0102"}),
        json!({"pid":258,"detail":{}}),
        json!({"pid":"0102","detail":[]}),
        json!({"pid":"","detail":{}}),
        json!({"pid":"0102suffix","detail":{}}),
        json!({"pid":"-1","detail":{}}),
        json!({"pid":"80000000","detail":{}}),
        json!({"pid":" 0102","detail":{}}),
    ] {
        assert!(
            decode_cloud_device_entry(&serde_json::to_vec(&input).unwrap()).is_err(),
            "{input}"
        );
    }
    for pid in ["0102", "0x0102", "0X0102", "102"] {
        let data = decode_cloud_device_entry(
            &serde_json::to_vec(&json!({"pid":pid,"detail":{}})).unwrap(),
        )
        .unwrap();
        assert_eq!(data.product_id, Some(258));
    }
}

#[test]
fn desktop_fields_reject_known_invalid_values_without_conflating_zero_and_missing() {
    for input in [
        json!({"pid":"0102"}),
        json!({"printLayer":-1}),
        json!({"targetPrintLayer":1.5}),
        json!({"measure":[]}),
        json!({"printFileName":false}),
        json!({"fillAmount":101}),
        json!({"zAxisCompensation":"-0.1"}),
        json!({"estimatedRightLen":-1}),
        json!({"estimatedLeftWeight":-1}),
        json!({"autoShutdownTime":-1}),
        json!({"tvoc":false}),
    ] {
        assert!(
            decode_extended_device_detail(
                DeviceDetailDialect::LanHttp,
                &serde_json::to_vec(&input).unwrap()
            )
            .is_err(),
            "{input}"
        );
    }
    let data = decode_extended_device_detail(DeviceDetailDialect::LanHttp,
        br#"{"printLayer":0,"targetPrintLayer":null,"printFileName":"","estimatedRightWeight":0,"estimatedLeftWeight":null,"zAxisCompensation":0,"autoShutdownTime":0}"#).unwrap();
    assert_eq!(data.print_layer, Some(0));
    assert!(data.target_print_layer.is_none());
    assert_eq!(data.print_file_name.as_deref(), Some(""));
    assert_eq!(data.estimated_right_weight, Some(0.0));
    assert!(data.estimated_left_weight.is_none());
    assert_eq!(data.z_axis_compensation_mm, Some(0.0));
    assert_eq!(data.auto_shutdown_after.unwrap().get(), 0.0);
}
