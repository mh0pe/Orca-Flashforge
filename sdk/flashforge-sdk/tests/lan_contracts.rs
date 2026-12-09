use flashforge_sdk::lan::*;
use flashforge_sdk::protocol::{CodecError, MAX_DOCUMENT_BYTES};
use serde_json::{Value, json};

fn detailed_file() -> Value {
    json!({
        "gcodeFileName":"fixture.gcode", "printingTime":0,
        "totalFilamentWeight":0, "useMatlStation":false, "gcodeToolCnt":0
    })
}

#[test]
fn product_codes_are_distinct_from_detail_capability_codes() {
    let product = decode_product_response(include_bytes!("fixtures/lan_product.json")).unwrap();
    assert_eq!(product.nozzle_temperature_control.enabled(), Some(true));
    assert_eq!(product.chamber_temperature_control.enabled(), Some(false));
    assert_eq!(product.bed_temperature_control.enabled(), Some(true));
    assert_eq!(product.light_control.code(), 2);
    assert_eq!(product.light_control.enabled(), None);
    assert_eq!(product.internal_fan_control.code(), 17);
    assert_eq!(product.external_fan_control.code(), -1);
    assert_eq!(
        serde_json::from_value::<LanProduct>(serde_json::to_value(&product).unwrap()).unwrap(),
        product
    );
}

#[test]
fn product_requires_the_observed_object_and_integer_fields() {
    let fixture: Value =
        serde_json::from_slice(include_bytes!("fixtures/lan_product.json")).unwrap();
    for value in [
        Value::Null,
        json!(true),
        json!("1"),
        json!(1.0),
        json!(2147483648_i64),
    ] {
        let mut changed = fixture.clone();
        changed["product"]["lightCtrlState"] = value;
        assert!(decode_product_response(&serde_json::to_vec(&changed).unwrap()).is_err());
    }
    let mut missing = fixture.clone();
    missing["product"]
        .as_object_mut()
        .unwrap()
        .remove("lightCtrlState");
    assert!(
        matches!(decode_product_response(&serde_json::to_vec(&missing).unwrap()),
        Err(CodecError::MissingField { field }) if field == "$.product.lightCtrlState")
    );
    let wrong_scope = json!({"code":0,"data":{"product":fixture["product"]}});
    assert!(decode_product_response(&serde_json::to_vec(&wrong_scope).unwrap()).is_err());
}

#[test]
fn legacy_metadata_is_unavailable_and_file_names_are_opaque() {
    let list =
        decode_gcode_list_response(br#"{"code":0,"gcodeList":["fixture.gcode",""]}"#).unwrap();
    assert_eq!(list.format, GcodeListFormat::Legacy);
    assert_eq!(list.files.len(), 2);
    assert_eq!(list.files[1].file_name, "");
    for file in list.files {
        assert!(file.printing_time.is_none());
        assert!(file.total_filament_weight_grams.is_none());
        assert!(file.uses_material_station.is_none());
        assert!(file.tool_count.is_none());
        assert!(file.tools.is_none());
    }
    assert!(decode_gcode_list_response(br#"{"code":0,"gcodeList":[{}]}"#).is_err());
}

#[test]
fn detailed_list_preserves_fractional_seconds_grams_and_reported_zero() {
    let list =
        decode_gcode_list_response(include_bytes!("fixtures/lan_gcode_list_detail.json")).unwrap();
    assert_eq!(list.format, GcodeListFormat::Detailed);
    assert_eq!(list.files.len(), 2);
    let file = &list.files[0];
    assert_eq!(file.file_name, "synthetic-two-tools.gcode");
    assert_eq!(file.printing_time.unwrap().get(), 3600.5);
    assert_eq!(file.total_filament_weight_grams, Some(12.75));
    assert_eq!(file.uses_material_station, Some(true));
    assert_eq!(file.tool_count, Some(2));
    let tools = file.tools.as_ref().unwrap();
    assert_eq!(tools[0].slot_id, -1);
    assert_eq!(tools[0].filament_weight_grams, 0.5);
    assert_eq!(tools[1].material_color, "opaque-color-value");
    assert_eq!(list.files[1].printing_time.unwrap().get(), 0.0);
    assert_eq!(list.files[1].total_filament_weight_grams, Some(0.0));
    assert_eq!(list.files[1].uses_material_station, Some(false));
    assert_eq!(list.files[1].tool_count, Some(0));
    assert_eq!(list.files[1].tools, Some(vec![]));
}

#[test]
fn present_detailed_key_selects_contract_even_when_invalid() {
    for value in [Value::Null, json!({}), json!("wrong")] {
        let document = json!({"code":0,"gcodeListDetail":value,"gcodeList":["fallback.gcode"]});
        assert!(decode_gcode_list_response(&serde_json::to_vec(&document).unwrap()).is_err());
    }
    let list =
        decode_gcode_list_response(br#"{"code":0,"gcodeListDetail":[],"gcodeList":["ignored"]}"#)
            .unwrap();
    assert_eq!(list.format, GcodeListFormat::Detailed);
    assert!(list.files.is_empty());
}

#[test]
fn optional_tool_array_does_not_invent_slots_from_a_count() {
    for present_null in [false, true] {
        let mut file = detailed_file();
        file["gcodeToolCnt"] = json!(4);
        if present_null {
            file["gcodeToolDatas"] = Value::Null;
        }
        let list = decode_gcode_list_response(
            &serde_json::to_vec(&json!({"code":0,"gcodeListDetail":[file]})).unwrap(),
        )
        .unwrap();
        assert_eq!(list.files[0].tool_count, Some(4));
        assert!(list.files[0].tools.is_none());
    }
}

#[test]
fn invalid_detailed_metadata_and_tool_mismatches_fail() {
    for (field, value) in [
        ("printingTime", json!(-1)),
        ("printingTime", json!("1")),
        ("totalFilamentWeight", json!(-0.5)),
        ("useMatlStation", json!(0)),
        ("gcodeToolCnt", json!(-1)),
        ("gcodeToolCnt", json!(1.5)),
        ("gcodeToolDatas", json!({})),
        ("gcodeToolDatas", json!([{}])),
    ] {
        let mut file = detailed_file();
        file[field] = value;
        assert!(
            decode_gcode_list_response(
                &serde_json::to_vec(&json!({"code":0,"gcodeListDetail":[file]})).unwrap()
            )
            .is_err(),
            "{field}"
        );
    }
    let mut document: Value =
        serde_json::from_slice(include_bytes!("fixtures/lan_gcode_list_detail.json")).unwrap();
    let tool = document["gcodeListDetail"][0]["gcodeToolDatas"][0]
        .as_object_mut()
        .unwrap();
    let weight = tool.remove("filamentWeight").unwrap();
    tool.insert("filemanetWeight".into(), weight);
    assert!(
        matches!(decode_gcode_list_response(&serde_json::to_vec(&document).unwrap()),
        Err(CodecError::MissingField { field }) if field.ends_with(".filamentWeight"))
    );
}

#[test]
fn thumbnail_decodes_opaque_bytes_and_provides_canonical_base64() {
    let thumbnail = decode_thumbnail_response(br#"{"code":0,"imageData":"AP8QAEE="}"#).unwrap();
    assert_eq!(thumbnail.image_bytes, vec![0, 255, 16, 0, 65]);
    assert_eq!(thumbnail.image_data_base64(), "AP8QAEE=");
    let empty = decode_thumbnail_response(br#"{"code":0,"imageData":""}"#).unwrap();
    assert!(empty.image_bytes.is_empty());
    for encoded in ["AP8QAEE", "AP8QAEE=\n", "AP8QAEE===", "AP8QAEE-", "AB=="] {
        let document = json!({"code":0,"imageData":encoded});
        assert!(
            decode_thumbnail_response(&serde_json::to_vec(&document).unwrap()).is_err(),
            "{encoded:?}"
        );
    }
}

#[test]
fn all_lan_responses_enforce_success_type_and_document_bound() {
    type Decoder = fn(&[u8]) -> Result<(), CodecError>;
    let decoders: [Decoder; 3] = [
        |input| decode_product_response(input).map(|_| ()),
        |input| decode_gcode_list_response(input).map(|_| ()),
        |input| decode_thumbnail_response(input).map(|_| ()),
    ];
    for decode in decoders {
        assert!(matches!(
            decode(br#"{"code":19}"#),
            Err(CodecError::RemoteFailure { code: 19 })
        ));
        for input in [
            b"{}".as_slice(),
            br#"{"code":0.0}"#,
            br#"{"code":"0"}"#,
            b"[]",
        ] {
            assert!(decode(input).is_err());
        }
        assert!(matches!(
            decode(&vec![b' '; MAX_DOCUMENT_BYTES + 1]),
            Err(CodecError::DocumentTooLarge { .. })
        ));
    }
}
