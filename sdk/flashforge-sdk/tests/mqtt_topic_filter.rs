use flashforge_sdk::connection_events::topic_matches_filter;
use flashforge_sdk::protocol::CodecError;

#[test]
fn mqtt_filters_match_levels_without_normalizing_topic_names() {
    // Independent examples from the MQTT 3.1.1 section 4.7 rules. Empty topic
    // levels are real levels; a terminal # also matches the parent itself.
    for (topic, filter, expected) in [
        ("device/A", "device/A", true),
        ("device/A", "device/a", false),
        ("device/A", "device", false),
        ("device", "device/A", false),
        ("device", "device/#", true),
        ("device/", "device/#", true),
        ("device/A/events", "device/#", true),
        ("device/A", "device/+", true),
        ("device/", "device/+", true),
        ("device", "device/+", false),
        ("device/A/events", "device/+", false),
        ("device/A/events", "device/+/events", true),
        ("device//events", "device/+/events", true),
        ("device/A/other", "device/+/events", false),
        ("/", "+/+", true),
        ("/", "+", false),
        ("/device", "/+", true),
        ("device", "/device", false),
        ("device ", "device", false),
        ("device//", "device/+/+", true),
        ("device//", "device/+", false),
        ("device/A", "#", true),
        ("device", "+/#", true),
    ] {
        assert_eq!(
            topic_matches_filter(topic, filter).unwrap(),
            expected,
            "{topic:?} vs {filter:?}"
        );
    }
}

#[test]
fn dollar_topics_require_an_explicit_first_level() {
    for (topic, filter, expected) in [
        ("$SYS/monitor/Clients", "#", false),
        ("$SYS/monitor/Clients", "+/monitor/Clients", false),
        ("$SYS/monitor/Clients", "$SYS/#", true),
        ("$SYS/monitor/Clients", "$SYS/monitor/+", true),
        ("$SYS", "$SYS/#", true),
        ("$SYS", "$SYS", true),
        ("$OTHER/item", "$SYS/#", false),
        ("device/$value", "device/+", true),
        ("/$SYS/item", "+/#", true),
    ] {
        assert_eq!(
            topic_matches_filter(topic, filter).unwrap(),
            expected,
            "{topic:?} vs {filter:?}"
        );
    }
}

#[test]
fn utf8_topics_are_matched_as_text_without_unicode_normalization() {
    for (topic, filter, expected) in [
        ("打印机/状态", "+/状态", true),
        ("打印机/状态", "打印机/#", true),
        ("🖨/state", "🖨/+", true),
        ("é/state", "e\u{301}/state", false),
        ("\u{feff}device", "device", false),
        ("\u{feff}device", "+", true),
    ] {
        assert_eq!(
            topic_matches_filter(topic, filter).unwrap(),
            expected,
            "{topic:?} vs {filter:?}"
        );
    }
}

#[test]
fn invalid_names_and_filters_are_errors_even_when_they_could_not_match() {
    for topic in ["", "device/+", "device/#", "device\0A"] {
        assert!(matches!(
            topic_matches_filter(topic, "other"),
            Err(CodecError::InvalidRequest { field: "topic", .. })
        ));
    }
    for filter in [
        "",
        "device/part+",
        "device/+part",
        "device/#/child",
        "device/part#",
        "##",
        "device\0A",
    ] {
        assert!(matches!(
            topic_matches_filter("other", filter),
            Err(CodecError::InvalidRequest {
                field: "filter",
                ..
            })
        ));
    }
    let exact_byte_limit = "界".repeat(21845);
    assert_eq!(exact_byte_limit.len(), 65535);
    assert!(topic_matches_filter(&exact_byte_limit, &exact_byte_limit).unwrap());
    let over_byte_limit = format!("{exact_byte_limit}a");
    assert!(topic_matches_filter(&over_byte_limit, "#").is_err());
    assert!(topic_matches_filter("ordinary", &over_byte_limit).is_err());
}
