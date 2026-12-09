use flashforge_sdk::cloud::{decode_device_list_response, decode_mqtt_config_response};
use flashforge_sdk::connection_events::*;
use flashforge_sdk::protocol::{CodecError, MAX_DOCUMENT_BYTES};
use serde_json::{Value, json};

#[test]
fn session_sync_plan_uses_the_reported_user_topic_and_qos_one() {
    let plan = build_sync_login_publication("synthetic-client", "synthetic/user/A").unwrap();
    assert_eq!(plan.topic, "synthetic/user/A");
    assert_eq!(plan.qos, 1);
    assert_eq!(
        serde_json::from_slice::<Value>(&plan.payload).unwrap(),
        json!({
            "eventType":"kickoff", "payload":{"clientType":"pc","clientId":"synthetic-client"},
        })
    );
    assert_eq!(
        decode_connection_event(&plan.payload).unwrap(),
        ConnectionEvent::SessionSync(SessionSync {
            client_type: "pc".into(),
            client_id: "synthetic-client".into(),
        })
    );
    assert!(build_sync_login_publication("client", "synthetic/#").is_err());
    assert!(encode_sync_login("").is_err());
}

#[test]
fn subscription_topics_keep_user_device_and_common_assignments_distinct() {
    let mut config =
        decode_mqtt_config_response(include_bytes!("fixtures/cloud_mqtt_config.json")).unwrap();
    let devices =
        decode_device_list_response(include_bytes!("fixtures/cloud_device_list.json")).unwrap();
    let topics = SubscriptionTopics::from_config(&config, &devices.devices).unwrap();
    assert_eq!(topics.user_topic, "synthetic/user/A");
    assert_eq!(
        topics.device_topics[0].device_id.as_str(),
        "synthetic-device-A"
    );
    assert_eq!(topics.device_topics[0].topic, "synthetic/device/A");
    assert_eq!(topics.common_topics.as_ref().unwrap().len(), 2);
    config.common_topics = None;
    let topics = SubscriptionTopics::from_config(&config, &[]).unwrap();
    assert!(topics.common_topics.is_none());
    assert!(topics.device_topics.is_empty());
    config.common_topics = Some(vec!["synthetic/+/events/#".into()]);
    assert!(SubscriptionTopics::from_config(&config, &[]).is_ok());
    config.common_topics = Some(vec!["synthetic/#/invalid".into()]);
    assert!(SubscriptionTopics::from_config(&config, &[]).is_err());
}

#[test]
fn device_status_requires_its_action_discriminator_and_keeps_unknown_documents() {
    let value = json!({"eventType":"device_action","payload":{
        "action_type":"device_status","data":{"deviceID":"synthetic-device-A","pid":"0102","status":"printing"},
    }});
    let ConnectionEvent::DeviceDetail(data) =
        decode_connection_event(&serde_json::to_vec(&value).unwrap()).unwrap()
    else {
        panic!("detail expected");
    };
    assert_eq!(data.product_id, Some(258));
    let future = json!({"eventType":"device_action","payload":{"action_type":"future_action","data":{"unknown":true}}});
    let decoded = decode_connection_event(&serde_json::to_vec(&future).unwrap()).unwrap();
    assert!(matches!(decoded, ConnectionEvent::Unknown { document, .. } if document == future));
    assert!(decode_connection_event(br#"{"eventType":null,"cmd":"future_command"}"#).is_err());
    let command = json!({"cmd":"upload_log_cmd","args":{"opaque":"synthetic request"}});
    assert!(
        matches!(decode_connection_event(&serde_json::to_vec(&command).unwrap()).unwrap(),
        ConnectionEvent::Unknown { command:Some(name), document, .. } if name == "upload_log_cmd" && document == command)
    );
}

#[test]
fn binding_online_and_keepalive_use_their_exact_identity_scope() {
    for (kind, bound) in [("bind_device_sync", true), ("unbind_device_sync", false)] {
        let decoded = decode_connection_event(
            &serde_json::to_vec(&json!({"eventType":kind,
            "payload":{"from":"synthetic-client","deviceID":"synthetic-device-A"}}))
            .unwrap(),
        )
        .unwrap();
        let data = if bound {
            let ConnectionEvent::DeviceBound(data) = decoded else {
                panic!("bind")
            };
            data
        } else {
            let ConnectionEvent::DeviceUnbound(data) = decoded else {
                panic!("unbind")
            };
            data
        };
        assert_eq!(data.from_client_id, "synthetic-client");
        assert_eq!(data.device_id.as_str(), "synthetic-device-A");
    }
    let decoded = decode_connection_event(br#"{"eventType":"online_message","payload":{"uid":"synthetic-user","deviceID":"synthetic-device-A"}}"#).unwrap();
    assert!(
        matches!(decoded, ConnectionEvent::DeviceOnline(data) if data.user_id == "synthetic-user")
    );
    assert!(
        matches!(decode_connection_event(br#"{"eventType":"device_keep_alive","deviceID":"synthetic-device-A"}"#).unwrap(),
        ConnectionEvent::DeviceKeepAlive(id) if id.as_str() == "synthetic-device-A")
    );
    assert!(
        decode_connection_event(
            br#"{"eventType":"device_keep_alive","payload":{"deviceID":"wrong-scope"}}"#
        )
        .is_err()
    );
}

#[test]
fn job_events_keep_download_and_unzip_distinct_without_execution_claims() {
    for (kind, download) in [("job_download", true), ("job_unzip", false)] {
        let event = decode_connection_event(&serde_json::to_vec(&json!({"eventType":kind,"payload":{
            "jobId":"synthetic-job","deviceId":"synthetic-device-A","status":"completed","percentage":100,
        }})).unwrap()).unwrap();
        let info = if download {
            let ConnectionEvent::JobDownload(info) = event else {
                panic!("download")
            };
            info
        } else {
            let ConnectionEvent::JobUnzip(info) = event else {
                panic!("unzip")
            };
            info
        };
        assert_eq!(info.job_id.as_str(), "synthetic-job");
    }
}

#[test]
fn slicing_preserves_missing_values_and_raw_timestamp_without_inventing_units() {
    let input = json!({"eventType":"slice_status_update","payload":{
        "sliceTaskId":"synthetic-task","deviceId":"synthetic-device-A","status":"future-state",
        "queueInfo":{"waitingCount":0},"sliceProgress":{"percentage":25},
        "fileMeta":{"fileName":"synthetic.gcode","thumbnailPath":"","modelWeight":0.5},
        "timestamp":9223372036854775807_i64,
    }});
    let ConnectionEvent::SliceState(data) =
        decode_connection_event(&serde_json::to_vec(&input).unwrap()).unwrap()
    else {
        panic!("slice")
    };
    assert_eq!(data.waiting_count, Some(0));
    assert_eq!(data.progress.unwrap().get(), 0.25);
    assert_eq!(data.reported_timestamp, i64::MAX);
    assert_eq!(data.model_weight, Some(0.5));
    assert_eq!(data.thumbnail_path.as_deref(), Some(""));
    let mut missing = input.clone();
    missing["payload"]
        .as_object_mut()
        .unwrap()
        .remove("queueInfo");
    missing["payload"]["sliceProgress"] = Value::Null;
    missing["payload"]["fileMeta"] = json!({});
    let ConnectionEvent::SliceState(data) =
        decode_connection_event(&serde_json::to_vec(&missing).unwrap()).unwrap()
    else {
        panic!("slice")
    };
    assert!(data.waiting_count.is_none());
    assert!(data.progress.is_none());
    assert!(data.file_name.is_none());
    for bad in [json!({"percentage":1.5}), json!({"percentage":101})] {
        let mut input = input.clone();
        input["payload"]["sliceProgress"] = bad;
        assert!(decode_connection_event(&serde_json::to_vec(&input).unwrap()).is_err());
    }
}

#[test]
fn notices_and_profile_events_do_not_execute_received_content() {
    let notice = json!({"eventType":"system_notice_message","payload":{"text":"synthetic notice","extra":17}});
    assert_eq!(
        decode_connection_event(&serde_json::to_vec(&notice).unwrap()).unwrap(),
        ConnectionEvent::SystemNotice(notice["payload"].clone())
    );
    assert_eq!(
        decode_connection_event(
            br#"{"eventType":"app_slicer_sync","payload":{"action":"updateUserProfile"}}"#
        )
        .unwrap(),
        ConnectionEvent::UserProfileSync
    );
    assert_eq!(
        decode_connection_event(
            br#"{"eventType":"app_slicer_sync","payload":{"action":"userUnregister_cmd"}}"#
        )
        .unwrap(),
        ConnectionEvent::UserUnregisterSync
    );
    assert!(decode_connection_event(b"{}").is_err());
    assert!(matches!(
        decode_connection_event(&vec![b' '; MAX_DOCUMENT_BYTES + 1]),
        Err(CodecError::DocumentTooLarge { .. })
    ));
}

#[test]
fn neutral_job_event_json_keeps_the_percentage_invariant() {
    use flashforge_sdk::protocol::JobEvent;
    let base = json!({"job_id":"synthetic-job","device_id":"synthetic-device","status":"future","error_code":null});
    let missing: JobEvent = serde_json::from_value(base.clone()).unwrap();
    assert!(missing.percentage.is_none());
    for percentage in [json!(101), json!(255), json!(-1), json!(25.5)] {
        let mut input = base.clone();
        input["percentage"] = percentage;
        assert!(serde_json::from_value::<JobEvent>(input).is_err());
    }
    let mut input = base;
    input["percentage"] = json!(100);
    let job: JobEvent = serde_json::from_value(input).unwrap();
    assert_eq!(job.percentage, Some(100));
    assert_eq!(
        serde_json::from_value::<JobEvent>(serde_json::to_value(&job).unwrap()).unwrap(),
        job
    );
}
