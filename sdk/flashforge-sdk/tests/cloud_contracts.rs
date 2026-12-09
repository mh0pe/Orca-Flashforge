use flashforge_sdk::cloud::*;
use flashforge_sdk::models::DeviceId;
use flashforge_sdk::protocol::{CodecError, MAX_DOCUMENT_BYTES};
use serde_json::{Value, json};

fn session() -> CloudSession {
    CloudSession {
        client_id: "synthetic-runtime-client".into(),
        access_token: "synthetic-access-token".into(),
        user_agent: "Synthetic SDK fixture".into(),
    }
}

#[test]
fn oauth_password_query_is_encoded_and_keeps_an_empty_post_body() {
    let input = PasswordTokenRequest {
        oauth_client_id: "synthetic oauth client".into(),
        user_name: "name+tag@example.invalid".into(),
        password: "synthetic &=? 密码".into(),
        language: "en".into(),
        user_agent: "Synthetic SDK fixture".into(),
    };
    let plan = build_password_token_request(&input).unwrap();
    assert_eq!(plan.method, CloudMethod::Post);
    assert_eq!(
        plan.relative_path,
        "/oauth/token?grant_type=password&scope=*&password_type=password&client_id=synthetic%20oauth%20client&username=name%2Btag%40example.invalid&password=synthetic%20%26%3D%3F%20%E5%AF%86%E7%A0%81"
    );
    assert!(plan.body_json.is_none());
    assert_eq!(plan.headers["Accept"], "application/json");
    assert_eq!(plan.headers["Accept-Language"], "en");
    assert!(!plan.headers.contains_key("Authorization"));
    let debug = format!("{plan:?} {input:?}");
    assert!(!debug.contains("tag@example"));
    assert!(!debug.contains("oauth%20client"));
    assert!(!debug.contains("密码"));
    assert_eq!(
        serde_json::from_value::<CloudRequest>(serde_json::to_value(&plan).unwrap()).unwrap(),
        plan
    );
}

#[test]
fn refresh_profile_and_device_headers_are_separate_contracts() {
    let refresh = build_refresh_token_request(&RefreshTokenRequest {
        oauth_client_id: "synthetic-oauth".into(),
        refresh_token: "synthetic+refresh/token".into(),
        language: "zh".into(),
        user_agent: "Synthetic SDK fixture".into(),
    })
    .unwrap();
    assert_eq!(
        refresh.relative_path,
        "/oauth/token?grant_type=refresh_token&client_id=synthetic-oauth&refresh_token=synthetic%2Brefresh%2Ftoken"
    );
    assert!(refresh.body_json.is_none());
    let profile = build_creator_profile_request(&CreatorProfileRequest {
        access_token: "synthetic-access-token".into(),
        user_agent: "Synthetic SDK fixture".into(),
    })
    .unwrap();
    assert_eq!(profile.method, CloudMethod::Get);
    assert_eq!(
        profile.headers["Authorization"],
        "Bearer synthetic-access-token"
    );
    assert!(!profile.headers.contains_key("clientId"));
    let mqtt = build_mqtt_config_request(&session()).unwrap();
    assert_eq!(mqtt.headers["clientType"], "pc");
    assert_eq!(mqtt.headers["clientId"], "synthetic-runtime-client");
    assert_eq!(mqtt.headers["token"], "synthetic-access-token");
    assert!(!mqtt.headers.contains_key("Authorization"));
    assert!(!format!("{mqtt:?} {:?}", session()).contains("synthetic-access-token"));
}

#[test]
fn device_requests_use_caller_selectors_and_one_explicit_page() {
    let query = DeviceListQuery {
        current_page: 2,
        app_id: 1234567890123,
        platform_id: 7,
    };
    let plan = build_device_list_request(&session(), &query).unwrap();
    assert_eq!(
        plan.relative_path,
        "/api/v2/external/truck/device/list?currentPage=2&pageSize=100&appId=1234567890123&platform=7"
    );
    let id = DeviceId::new("opaque-device/A?x=1").unwrap();
    assert_eq!(
        build_device_product_detail_request(&session(), &id)
            .unwrap()
            .relative_path,
        "/api/v2/external/truck/device/details?id=opaque-device%2FA%3Fx%3D1"
    );
    assert_eq!(
        build_device_gcode_list_request(&session(), &id)
            .unwrap()
            .relative_path,
        "/api/v2/external/truck/device/local_files?id=opaque-device%2FA%3Fx%3D1"
    );
    assert!(
        build_device_list_request(
            &session(),
            &DeviceListQuery {
                current_page: 0,
                ..query
            }
        )
        .is_err()
    );
    assert!(
        build_device_list_request(
            &session(),
            &DeviceListQuery {
                current_page: u32::MAX,
                ..query
            }
        )
        .is_err()
    );
    let mut bad = session();
    bad.access_token = "invalid\r\nheader".into();
    assert!(build_mqtt_config_request(&bad).is_err());
}

#[test]
fn token_response_is_top_level_and_retains_zero_expiry_and_unknown_errors() {
    let outcome = decode_token_response(br#"{"access_token":"synthetic-access","refresh_token":"synthetic-refresh","expires_in":0}"#).unwrap();
    let TokenOutcome::Granted(tokens) = outcome else {
        panic!("grant expected");
    };
    assert_eq!(tokens.expires_in_seconds, 0);
    assert_eq!(tokens.access_token, "synthetic-access");
    assert!(!format!("{tokens:?}").contains("synthetic-access"));
    let error = decode_token_response(
        br#"{"error":"future_error","message":"","msg":"unused","access_token":"not-a-grant"}"#,
    )
    .unwrap();
    assert_eq!(
        error,
        TokenOutcome::Rejected(OAuthFailure {
            error: "future_error".into(),
            message: Some("".into())
        })
    );
    for input in [
        json!({"code":0,"data":{"access_token":"a","refresh_token":"r","expires_in":1}}),
        json!({"access_token":"a","refresh_token":"r","expires_in":1.5}),
        json!({"access_token":"a","refresh_token":"r","expires_in":-1}),
        json!({"access_token":"","refresh_token":"r","expires_in":1}),
        json!({"error":null}),
        json!({"error":"bad","message":123}),
    ] {
        assert!(
            decode_token_response(&serde_json::to_vec(&input).unwrap()).is_err(),
            "{input}"
        );
    }
}

#[test]
fn creator_profile_uses_proven_wrapper_order_integer_ids_and_nested_avatar_paths() {
    let input = json!({"data":{"result":{"profile":{"user":{
        "uid":"", "id":1234567890123456789_u64, "userId":"unused",
        "nickname":"", "nickName":"Synthetic name", "avatar":{"url":"https://images.invalid/a.png"},
        "email":null, "mail":"person@example.invalid",
    }}}}});
    let profile = decode_creator_profile_response(&serde_json::to_vec(&input).unwrap()).unwrap();
    assert_eq!(profile.user_id, "1234567890123456789");
    assert_eq!(profile.nickname.as_deref(), Some("Synthetic name"));
    assert_eq!(
        profile.head_image_url.as_deref(),
        Some("https://images.invalid/a.png")
    );
    assert_eq!(profile.email.as_deref(), Some("person@example.invalid"));
    let minimal = decode_creator_profile_response(br#"{"uid":0,"nickname":""}"#).unwrap();
    assert_eq!(minimal.user_id, "0");
    assert_eq!(minimal.nickname.as_deref(), Some(""));
    assert!(minimal.email.is_none());
    for input in [
        json!({}),
        json!({"uid":true}),
        json!({"uid":1.5}),
        json!({"uid":"valid","email":false}),
    ] {
        assert!(decode_creator_profile_response(&serde_json::to_vec(&input).unwrap()).is_err());
    }
}

#[test]
fn device_list_preserves_pagination_topics_and_unknown_status() {
    let page =
        decode_device_list_response(include_bytes!("fixtures/cloud_device_list.json")).unwrap();
    assert!(page.has_next);
    let device = &page.devices[0];
    assert_eq!(device.device_id.as_str(), "synthetic-device-A");
    assert_eq!(device.model, "Synthetic reported model");
    assert_eq!(device.status, "future-connectivity-state");
    assert_eq!(device.device_topic, "synthetic/device/A");
    assert_eq!(device.location, "");
    let upgrade = device.upgrade_info.as_ref().unwrap();
    assert_eq!(upgrade.status.as_deref(), Some("future-upgrade-state"));
    assert_eq!(upgrade.content.as_deref(), Some(""));
    assert!(upgrade.tips.is_none());
    assert_eq!(
        serde_json::from_value::<DeviceListPage>(serde_json::to_value(&page).unwrap()).unwrap(),
        page
    );
    let empty =
        decode_device_list_response(br#"{"code":0,"data":{"next":false,"detail":[]}}"#).unwrap();
    assert!(!empty.has_next);
    assert!(empty.devices.is_empty());
    for input in [
        json!({"code":0,"data":{"next":0,"detail":[]}}),
        json!({"code":0,"data":{"next":false,"detail":[{}]}}),
    ] {
        assert!(decode_device_list_response(&serde_json::to_vec(&input).unwrap()).is_err());
    }
}

#[test]
fn mqtt_config_preserves_uri_and_missing_empty_topic_distinction() {
    let config =
        decode_mqtt_config_response(include_bytes!("fixtures/cloud_mqtt_config.json")).unwrap();
    assert_eq!(config.server, "ssl://broker.invalid:8883");
    assert_eq!(config.user_topic, "synthetic/user/A");
    assert_eq!(config.common_topics.as_ref().unwrap().len(), 2);
    assert!(!format!("{config:?}").contains("SYNTHETIC-PASSWORD"));
    let mut input: Value =
        serde_json::from_slice(include_bytes!("fixtures/cloud_mqtt_config.json")).unwrap();
    input["data"]
        .as_object_mut()
        .unwrap()
        .remove("commonTopics");
    assert!(
        decode_mqtt_config_response(&serde_json::to_vec(&input).unwrap())
            .unwrap()
            .common_topics
            .is_none()
    );
    input["data"]["commonTopics"] = json!([]);
    assert_eq!(
        decode_mqtt_config_response(&serde_json::to_vec(&input).unwrap())
            .unwrap()
            .common_topics,
        Some(vec![])
    );
    input["data"]["commonTopics"] = json!([1]);
    assert!(decode_mqtt_config_response(&serde_json::to_vec(&input).unwrap()).is_err());
}

#[test]
fn cloud_product_detail_uses_its_own_capability_keys_and_outer_pid() {
    let input = json!({"code":0,"data":{
        "pid":"0102", "product":{"nozzle_temperature":1,"calibration_temperature":0,
            "platform_temperature":1,"light_ctl":17,"circulate":1},
        "detail":{"LeftFilamentType":"SYNTHETIC-PLA"},
    }});
    let response =
        decode_device_product_detail_response(&serde_json::to_vec(&input).unwrap()).unwrap();
    assert_eq!(
        response.product.chamber_temperature_control.enabled(),
        Some(false)
    );
    assert_eq!(response.product.light_control.code(), 17);
    assert_eq!(response.product.air_filter_control.enabled(), Some(true));
    assert_eq!(response.telemetry.product_id, Some(258));
    assert_eq!(
        response.telemetry.left_filament_type.as_deref(),
        Some("SYNTHETIC-PLA")
    );
}

#[test]
fn cloud_service_decoders_enforce_code_type_envelopes_and_document_limit() {
    type Decoder = fn(&[u8]) -> Result<(), CodecError>;
    let decoders: [Decoder; 3] = [
        |input| decode_device_list_response(input).map(|_| ()),
        |input| decode_mqtt_config_response(input).map(|_| ()),
        |input| decode_device_product_detail_response(input).map(|_| ()),
    ];
    for decode in decoders {
        assert!(matches!(
            decode(br#"{"code":31}"#),
            Err(CodecError::RemoteFailure { code: 31 })
        ));
        assert!(decode(br#"{"code":0.0,"data":{}}"#).is_err());
        assert!(matches!(
            decode(&vec![b' '; MAX_DOCUMENT_BYTES + 1]),
            Err(CodecError::DocumentTooLarge { .. })
        ));
    }
}

#[test]
fn sms_and_signout_use_their_exact_normal_account_contracts() {
    let token = build_sms_token_request(&SmsTokenRequest {
        oauth_client_id: "synthetic-app".into(),
        user_name: "+1 555".into(),
        sms_code: "001234".into(),
        language: "en".into(),
        user_agent: "offline/1".into(),
    })
    .unwrap();
    assert_eq!(
        token.relative_path,
        "/oauth/token?grant_type=password&scope=*&password_type=captcha&client_id=synthetic-app&username=%2B1%20555&password=001234"
    );
    assert_eq!(token.body_json, None);
    let sms = build_sms_code_request(&SmsCodeRequest {
        phone_number: "+1 555".into(),
        language: "en".into(),
        user_agent: "offline/1".into(),
    })
    .unwrap();
    assert_eq!(sms.relative_path, "/user/sendMobileCaptcha");
    assert_eq!(sms.body_json, Some(json!({"mobile":"+1 555","node":"1"})));
    let signout = build_sign_out_request(&SignOutRequest {
        access_token: "synthetic-token".into(),
        user_agent: "offline/1".into(),
    })
    .unwrap();
    assert_eq!(signout.method, CloudMethod::Post);
    assert_eq!(signout.relative_path, "/user/signOut");
    assert_eq!(signout.body_json, None);
    assert_eq!(signout.headers["Authorization"], "Bearer synthetic-token");
    assert!(!format!("{signout:?}").contains("synthetic-token"));
}
