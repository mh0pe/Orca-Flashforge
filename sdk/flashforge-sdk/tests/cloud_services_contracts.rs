use flashforge_sdk::cloud::{CloudMethod, CloudSession};
use flashforge_sdk::cloud_services::*;
use flashforge_sdk::models::{DeviceId, JobId};
use flashforge_sdk::protocol::{CodecError, MAX_DOCUMENT_BYTES};
use serde_json::{Value, json};

fn session() -> CloudSession {
    CloudSession {
        client_id: "synthetic-client".into(),
        access_token: "synthetic-token".into(),
        user_agent: "offline-fixture/1".into(),
    }
}

#[test]
fn binding_body_has_hex_pid_and_no_transport_selector() {
    let plan = build_bind_device_request(
        &session(),
        &BindDeviceRequest {
            serial_number: "SYNTHETIC-SN".into(),
            product_id: 0x21a,
            name: "Lab".into(),
        },
    )
    .unwrap();
    assert_eq!(plan.method, CloudMethod::Post);
    assert_eq!(plan.relative_path, "/api/v2/external/truck/device/create");
    assert_eq!(
        plan.body_json,
        Some(json!({"sn":"SYNTHETIC-SN","pid":"021a","name":"Lab","modelName":""}))
    );
    assert_eq!(plan.headers["Content-Type"], "application/json");
    let bound =
        decode_bind_device_response(br#"{"code":0,"data":{"id":"dev-1","sn":"SYNTHETIC-SN"}}"#)
            .unwrap();
    assert_eq!(bound.device_id.as_str(), "dev-1");
}

#[test]
fn delete_methods_and_body_key_names_are_exact() {
    let id = DeviceId::new("dev-1").unwrap();
    let unbind = build_unbind_device_request(&session(), &id).unwrap();
    assert_eq!(unbind.method, CloudMethod::Delete);
    assert_eq!(unbind.relative_path, "/api/v2/external/truck/device/delete");
    assert_eq!(unbind.body_json, Some(json!({"id":"dev-1"})));
    let videos =
        build_time_lapse_delete_request(&session(), &[JobId::new("job-1").unwrap()]).unwrap();
    assert_eq!(videos.method, CloudMethod::Delete);
    assert_eq!(
        videos.relative_path,
        "/api/v2/external/truck/device/batch/delay_video"
    );
    assert_eq!(videos.body_json, Some(json!({"ids":["job-1"]})));
    assert!(build_time_lapse_delete_request(&session(), &[]).is_err());
    assert!(matches!(
        decode_service_acknowledgement(br#"{"code":37}"#),
        Err(CodecError::RemoteFailure { code: 37 })
    ));
}

#[test]
fn timelapse_retains_future_resolution_and_missing_thumbnail() {
    let plan =
        build_time_lapse_list_request(&session(), &DeviceId::new("a&b").unwrap(), 10).unwrap();
    assert!(
        plan.relative_path
            .ends_with("id=a%26b&currentPage=1&pageSize=10")
    );
    assert!(build_time_lapse_list_request(&session(), &DeviceId::new("x").unwrap(), 0).is_err());
    let videos =
        decode_time_lapse_list_response(include_bytes!("fixtures/cloud_time_lapse.json")).unwrap();
    assert_eq!(
        videos[0].resolution,
        Some(VideoResolution {
            width: 1920,
            height: 1080
        })
    );
    assert_eq!(videos[0].thumbnail_url, None);
    assert_eq!(
        videos[1].reported_resolution.as_deref(),
        Some("future-format")
    );
    assert_eq!(videos[1].resolution, None);
    assert_eq!(videos[2].reported_resolution, None);
    assert_eq!(videos[2].resolution, None);
    assert!(decode_time_lapse_list_response(br#"{"code":0,"data":{"videos":[{"jobID":"j","filename":"f","videoUrl":"u","resolution":123}]}}"#).is_err());
}

#[test]
fn cloud_file_list_uses_capital_tool_ids_and_preserves_absent_details() {
    let mut document = json!({"code":0,"data":[
        {"file_name":"one.gcode","file_obj":{"url":"https://example.invalid/thumb.png"}},
        {"file_name":"two.gcode","file_obj":{"url":""},"file_detail":{
            "printingTime":12.5,"totalFilamentWeight":4.25,"useMatlStation":true,
            "gcodeToolCnt":1,"gcodeToolDatas":[{"toolID":2,"slotID":3,
                "materialName":"PLA","materialColor":"#abcdef","filamentWeight":4.25}]}}
    ]});
    let files = decode_cloud_gcode_list_response(&serde_json::to_vec(&document).unwrap()).unwrap();
    assert_eq!(files[0].file.printing_time, None);
    assert_eq!(files[1].file.printing_time.unwrap().get(), 12.5);
    assert_eq!(files[1].file.tools.as_ref().unwrap()[0].tool_id, 2);
    document["data"][1]["file_detail"]["gcodeToolDatas"][0]
        .as_object_mut()
        .unwrap()
        .remove("toolID");
    document["data"][1]["file_detail"]["gcodeToolDatas"][0]["toolId"] = json!(2);
    assert!(decode_cloud_gcode_list_response(&serde_json::to_vec(&document).unwrap()).is_err());
}

#[test]
fn job_results_keep_unknown_error_codes_and_do_not_claim_execution() {
    let result = decode_cloud_job_results(br#"{"code":0,"data":{"startResult":{"printer-a":"job-1"},"startError":{"printer-b":999999}}}"#).unwrap();
    assert_eq!(result.accepted[0].job_id.as_str(), "job-1");
    assert_eq!(result.rejected[0].code, 999999);
    assert!(
        decode_cloud_job_results(
            br#"{"code":0,"data":{"startResult":{"printer-a":""},"startError":{}}}"#
        )
        .is_err()
    );
    assert!(
        decode_cloud_job_results(
            br#"{"code":0,"data":{"startResult":{},"startError":{"printer-b":"999999"}}}"#
        )
        .is_err()
    );
}

#[test]
fn upload_policy_and_put_plan_keep_url_roles_separate() {
    let keys = vec!["objects/gcodeFile/one file.gcode".into()];
    let request =
        build_upload_policy_request(&session(), &UploadPolicyRequest { keys: keys.clone() })
            .unwrap();
    assert_eq!(
        request.relative_path,
        "/api/v2/external/truck/device/upload/config"
    );
    assert_eq!(
        request.body_json,
        Some(json!({"opType":"common","keys":keys}))
    );
    let policy =
        decode_upload_policy_response(include_bytes!("fixtures/cloud_upload_policy.json"), &keys)
            .unwrap();
    let plan = build_object_upload_plan(&policy, &keys[0]).unwrap();
    assert_eq!(plan.method, ObjectUploadMethod::Put);
    assert_eq!(
        plan.upload_url,
        "https://upload.example.invalid/signed-object?signature=synthetic"
    );
    assert_eq!(
        plan.storage_url,
        "https://synthetic-bucket.storage.example.invalid/objects/gcodeFile/one%20file.gcode"
    );
    assert!(plan.headers.is_empty());
    assert!(!format!("{policy:?} {plan:?}").contains("signature"));
    assert!(build_object_upload_plan(&policy, "unrequested").is_err());
    assert!(
        decode_upload_policy_response(
            include_bytes!("fixtures/cloud_upload_policy.json"),
            &["unreturned".into()]
        )
        .is_err()
    );
}

#[test]
fn object_plan_rejects_ambiguous_hosts_paths_and_unsafe_target_schemes() {
    let keys = vec!["objects/gcodeFile/one file.gcode".into()];
    let original =
        decode_upload_policy_response(include_bytes!("fixtures/cloud_upload_policy.json"), &keys)
            .unwrap();
    for target in [
        "http://example.invalid/x",
        "https://user@example.invalid/x",
        "https://example.invalid/x#fragment",
        "https://example.invalid/\nx",
    ] {
        let mut policy = original.clone();
        policy.key_map.insert(keys[0].clone(), target.into());
        assert!(build_object_upload_plan(&policy, &keys[0]).is_err());
    }
    assert!(object_storage_url(&original, "objects/../test.gcode").is_err());
    assert!(object_storage_url(&original, "objects?query/test.gcode").is_err());
    let mut policy = original;
    policy.endpoint = "storage.example.invalid/path".into();
    assert!(object_storage_url(&policy, &keys[0]).is_err());
}

#[test]
fn account_boolean_is_not_coerced_and_documents_are_bounded() {
    let plan = build_account_relationship_request(&session(), "a@example.invalid").unwrap();
    assert_eq!(plan.body_json, Some(json!({"email":"a@example.invalid"})));
    assert!(
        decode_account_relationship_response(br#"{"code":0,"data":{"rewards_3d":true}}"#)
            .unwrap()
            .show_user_points
    );
    assert!(
        decode_account_relationship_response(br#"{"code":0,"data":{"rewards_3d":1}}"#).is_err()
    );
    assert!(matches!(
        decode_cloud_job_results(&vec![b' '; MAX_DOCUMENT_BYTES + 1]),
        Err(CodecError::DocumentTooLarge { .. })
    ));
    let too_large = build_account_relationship_request(&session(), &"x".repeat(MAX_DOCUMENT_BYTES));
    assert!(matches!(
        too_large,
        Err(CodecError::DocumentTooLarge { .. })
    ));
    let ack: Value = decode_service_acknowledgement(br#"{"code":0,"future":"retained"}"#).unwrap();
    assert_eq!(ack["future"], "retained");
}

#[test]
fn slice_actions_preserve_observed_method_and_different_query_keys() {
    let cancel = build_cancel_slice_task_request(&session(), "task/&one").unwrap();
    assert_eq!(cancel.method, CloudMethod::Get);
    assert_eq!(
        cancel.relative_path,
        "/api/v3/model/orca_job/cancel?sliceTaskId=task%2F%26one"
    );
    let retry = build_retry_slice_task_request(&session(), "task/&one").unwrap();
    assert_eq!(retry.method, CloudMethod::Post);
    assert_eq!(
        retry.relative_path,
        "/api/v3/model/orca_job/retry?taskId=task%2F%26one"
    );
    assert_eq!(cancel.body_json, None);
    assert_eq!(retry.body_json, None);
    assert!(build_retry_slice_task_request(&session(), "").is_err());
}
