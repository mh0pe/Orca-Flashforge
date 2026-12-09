use flashforge_sdk::commands::*;
use flashforge_sdk::models::{Celsius, JobId, MaterialMapping, PrintOptions};
use flashforge_sdk::protocol::{CodecError, MAX_DOCUMENT_BYTES};
use serde_json::{Value, json};

fn mapping() -> MaterialMapping {
    MaterialMapping {
        tool_id: 0,
        slot_id: 2,
        material_name: "PLA synthetic".into(),
        tool_material_color: "#112233".into(),
        slot_material_color: "#aabbcc".into(),
    }
}

fn options() -> PrintOptions {
    PrintOptions {
        print_now: true,
        leveling_before_print: false,
        flow_calibration: true,
        first_layer_inspection: false,
        time_lapse_video: true,
        use_material_station: true,
    }
}

fn local_job() -> ConnectionLocalFileJob {
    ConnectionLocalFileJob {
        job_id: JobId::new("synthetic-local-1").unwrap(),
        thumbnail_path: "thumb.png".into(),
        file_name: "synthetic.3mf".into(),
        options: options(),
        gcode_tool_count: 1,
        material_mappings: vec![mapping()],
    }
}

fn parsed(bytes: Vec<u8>) -> Value {
    serde_json::from_slice(&bytes).unwrap()
}

#[test]
fn all_recovered_control_commands_match_independent_contract_fixture() {
    let cases: Vec<Value> =
        serde_json::from_str(include_str!("fixtures/connection_controls.json")).unwrap();
    assert_eq!(cases.len(), 19);
    for case in cases {
        let command: DeviceCommand = serde_json::from_value(case["input"].clone()).unwrap();
        assert_eq!(
            parsed(encode_connection_command(&command).unwrap()),
            case["wire"],
            "{:?}",
            case["input"]
        );
    }
}

#[test]
fn lan_current_job_uses_the_proven_empty_id_without_weakening_connection_ids() {
    for (action, wire_action) in [
        (JobAction::Pause, "pause"),
        (JobAction::Continue, "continue"),
        (JobAction::Cancel, "cancel"),
    ] {
        let wire = parsed(
            encode_lan_current_job_control("synthetic-serial", "synthetic-check", action).unwrap(),
        );
        assert_eq!(
            wire,
            json!({
                "serialNumber":"synthetic-serial", "checkCode":"synthetic-check",
                "payload":{"cmd":"jobCtl_cmd", "args":{"jobID":"", "action":wire_action}},
            })
        );
    }
    assert!(
        serde_json::from_value::<DeviceCommand>(json!({
            "kind":"job", "parameters":{"job_id":"", "action":"pause"},
        }))
        .is_err()
    );
    let command = DeviceCommand::Job {
        job_id: JobId::new("synthetic-job").unwrap(),
        action: JobAction::Pause,
    };
    assert_eq!(
        parsed(encode_connection_command(&command).unwrap())["args"]["jobID"],
        "synthetic-job"
    );
}

#[test]
fn local_connection_job_keeps_case_and_wan_color_correspondence() {
    let wire = parsed(encode_connection_local_file_job(&local_job()).unwrap());
    assert_eq!(
        wire,
        json!({
            "cmd":"newLocalJob_cmd",
            "args": {
                "jobId":"synthetic-local-1", "thumbPath":"thumb.png", "fileName":"synthetic.3mf",
                "printNow":true, "leveling":false, "flowCalibration":true,
                "firstLayerInspection":false, "timeLapseVideo":true, "useMs":true,
                "tCount":1, "ms":[{"tNum":0,"slot":2,"mt":"PLA synthetic","sRgb":"#112233","tRgb":"#aabbcc"}]
            }
        })
    );
}

#[test]
fn cloud_connection_job_pairs_serial_numbers_with_each_job_id() {
    let job = ConnectionCloudFileJob {
        targets: vec![
            ConnectionJobTarget {
                serial_number: "synthetic-serial-A".into(),
                job_id: JobId::new("job-A").unwrap(),
            },
            ConnectionJobTarget {
                serial_number: "synthetic-serial-B".into(),
                job_id: JobId::new("job-B").unwrap(),
            },
        ],
        file_name: "file.3mf".into(),
        file_md5: "synthetic-digest".into(),
        file_path: "https://files.invalid/file.3mf".into(),
        thumbnail_path: "https://files.invalid/thumb.png".into(),
        options: PrintOptions::default(),
        gcode_tool_count: 0,
        material_mappings: vec![],
    };
    let wire = parsed(encode_connection_cloud_file_job(&job).unwrap());
    assert_eq!(
        wire["jobInfo"],
        json!([
            ["synthetic-serial-A", "job-A"],
            ["synthetic-serial-B", "job-B"]
        ])
    );
    assert_eq!(wire["cmd"], "newJob_cmd");
    assert_eq!(wire["args"]["filename"], "file.3mf");
    assert_eq!(wire["args"]["fileMd5"], "synthetic-digest");
    assert_eq!(wire["args"]["filepath"], "https://files.invalid/file.3mf");
    assert_eq!(wire["args"]["thumbPath"], "https://files.invalid/thumb.png");
    assert!(wire["args"].get("fileMeta").is_none());
    assert!(wire["args"].get("fileName").is_none());
    let mut invalid = job;
    invalid.targets[0].serial_number.clear();
    assert!(encode_connection_cloud_file_job(&invalid).is_err());
    invalid.targets.clear();
    assert!(encode_connection_cloud_file_job(&invalid).is_err());
}

#[test]
fn control_job_id_is_uppercase_id_while_create_job_uses_mixed_case() {
    for action in [JobAction::Pause, JobAction::Continue, JobAction::Cancel] {
        let wire = parsed(
            encode_connection_command(&DeviceCommand::Job {
                job_id: JobId::new("opaque ID").unwrap(),
                action,
            })
            .unwrap(),
        );
        assert_eq!(wire["args"]["jobID"], "opaque ID");
        assert!(wire["args"].get("jobId").is_none());
    }
}

#[test]
fn lan_control_nests_command_under_payload_with_explicit_pairing_values() {
    let wire = parsed(
        encode_lan_control(
            "synthetic-SN",
            "synthetic-code",
            &DeviceCommand::Light {
                status: SwitchAction::Open,
            },
        )
        .unwrap(),
    );
    assert_eq!(
        wire,
        json!({"serialNumber":"synthetic-SN","checkCode":"synthetic-code","payload":{"cmd":"lightControl_cmd","args":{"status":"open"}}})
    );
    assert!(encode_lan_control("SN", "code", &DeviceCommand::UpdateDetail).is_err());
    assert!(
        encode_lan_control(
            "SN",
            "code",
            &DeviceCommand::CameraStream {
                action: SwitchAction::Open
            }
        )
        .is_err()
    );
}

#[test]
fn lan_print_body_has_verified_local_job_fields_only() {
    let job = LanPrintJob {
        file_name: "synthetic.3mf".into(),
        leveling_before_print: true,
        flow_calibration: false,
        first_layer_inspection: true,
        time_lapse_video: false,
        use_material_station: true,
        gcode_tool_count: 1,
        material_mappings: vec![mapping()],
    };
    let wire = parsed(encode_lan_print_job("SN", "fixture-code", &job).unwrap());
    assert_eq!(
        wire,
        json!({
            "serialNumber":"SN","checkCode":"fixture-code","fileName":"synthetic.3mf",
            "levelingBeforePrint":true,"flowCalibration":false,"firstLayerInspection":true,
            "timeLapseVideo":false,"useMatlStation":true,"gcodeToolCnt":1,
            "materialMappings":[{"toolId":0,"slotId":2,"materialName":"PLA synthetic","toolMaterialColor":"#112233","slotMaterialColor":"#aabbcc"}]
        })
    );
    assert_eq!(wire.as_object().unwrap().len(), 10);
}

#[test]
fn thumbnail_body_preserves_filename_and_exact_field_names() {
    let wire =
        parsed(encode_lan_thumbnail_request("SN", "fixture-code", "folder/part α.3mf").unwrap());
    assert_eq!(
        wire,
        json!({"serialNumber":"SN","checkCode":"fixture-code","fileName":"folder/part α.3mf"})
    );
}

#[test]
fn scalar_temperature_rounding_is_distinct_from_nozzle_array_values() {
    let command = DeviceCommand::Temperature(TemperatureControl {
        platform: Celsius::new(20.5).unwrap(),
        right_nozzle: Celsius::new(-1.5).unwrap(),
        left_nozzle: Celsius::new(0.49).unwrap(),
        chamber: Celsius::new(-0.49).unwrap(),
        nozzles: vec![Celsius::new(20.5).unwrap()],
    });
    let wire = parsed(encode_connection_command(&command).unwrap());
    assert_eq!(wire["args"]["platform"], 21);
    assert_eq!(wire["args"]["rightNozzle"], -2);
    assert_eq!(wire["args"]["leftNozzle"], 0);
    assert_eq!(wire["args"]["chamber"], 0);
    assert_eq!(wire["args"]["nozzles"], json!([20.5]));
}

#[test]
fn command_values_reject_nonfinite_and_unrepresentable_numbers() {
    for delta_mm in [f64::NAN, f64::INFINITY, f64::NEG_INFINITY] {
        assert!(
            encode_connection_command(&DeviceCommand::Move {
                axis: MoveAxis::X,
                delta_mm
            })
            .is_err()
        );
    }
    let command = DeviceCommand::Temperature(TemperatureControl {
        platform: Celsius::new(i32::MAX as f64 + 1.0).unwrap(),
        right_nozzle: Celsius::new(0.0).unwrap(),
        left_nozzle: Celsius::new(0.0).unwrap(),
        chamber: Celsius::new(0.0).unwrap(),
        nozzles: vec![],
    });
    assert!(encode_connection_command(&command).is_err());
}

#[test]
fn unknown_actions_and_empty_required_job_ids_fail_at_dto_boundary() {
    for value in [
        json!({"kind":"job","parameters":{"job_id":"","action":"pause"}}),
        json!({"kind":"job","parameters":{"job_id":"id","action":"resume"}}),
        json!({"kind":"move","parameters":{"axis":"e","delta_mm":1}}),
    ] {
        assert!(serde_json::from_value::<DeviceCommand>(value).is_err());
    }
}

#[test]
fn mappings_and_document_size_are_bounded() {
    let mut job = local_job();
    job.gcode_tool_count = 2;
    assert!(encode_connection_local_file_job(&job).is_err());
    job.material_mappings.clear();
    assert!(encode_connection_local_file_job(&job).is_ok());
    job.gcode_tool_count = i32::MAX as u32 + 1;
    assert!(encode_connection_local_file_job(&job).is_err());
    job.gcode_tool_count = 0;
    job.file_name = "x".repeat(MAX_DOCUMENT_BYTES);
    assert!(matches!(
        encode_connection_local_file_job(&job),
        Err(CodecError::DocumentTooLarge { .. })
    ));
}

#[test]
fn wan_bind_notification_has_its_own_serial_only_body() {
    let encoded = encode_lan_wan_bind_notification("SYNTHETIC-SN").unwrap();
    let value: serde_json::Value = serde_json::from_slice(&encoded).unwrap();
    assert_eq!(value, serde_json::json!({"serialNumber":"SYNTHETIC-SN"}));
    assert!(encode_lan_wan_bind_notification("").is_err());
}
