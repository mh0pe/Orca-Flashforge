# Local MQTT topic matching

`connection_events::topic_matches_filter(topic, filter)` validates a concrete
publication topic and a subscription filter, then returns their match as
`Result<bool, CodecError>`. It is available without a network feature. It does
not subscribe, grant permission, authenticate an event, or connect to a broker.
Hosts can use it to check the user, selected-device and common scopes returned
by `SubscriptionTopics`, while keeping device identity and connection epoch
checks separate.

The contract follows the [OASIS MQTT 3.1.1 standard, sections 4.7.1 through
4.7.3](https://docs.oasis-open.org/mqtt/mqtt/v3.1.1/os/mqtt-v3.1.1-os.html#_Toc398718106).
`+` occupies one complete level, including an empty level. A final `#` matches
zero or more levels. Topics beginning with `$` require an explicit first level
in the filter. Names remain case sensitive and retain all Unicode, spaces and
leading, trailing or repeated separators. No normalization is performed.

Both strings must be nonempty, contain no NUL, and fit the 65,535-byte UTF-8
limit. Topic names cannot contain wildcards. Invalid inputs are errors rather
than an ordinary non-match, even if their prefixes differ.

The implementation uses the SDK's existing topic validation and a UTF-8-safe
level iterator. The cached `rumqttc` 0.25.1 matcher was evaluated but cannot
supply this contract directly: its early dollar-topic check also rejects an
explicit `$SYS/#` filter. These are standard MQTT semantics, not new claims
about Flashforge service behavior.

`tests/mqtt_topic_filter.rs` supplies offline conformance cases for exact and
wildcard matching, empty levels, dollar topics, leading multibyte Unicode,
byte limits and invalid input. Adding these cases does not establish broker or
printer qualification. Test execution belongs in the integration receipt for
the revision that includes this follow-up.

## Native bridge

Python and Android callers use `codec.mqtt_topic_matches_filter` with
`{"topic":"device/A/status","filter":"device/+/status"}`. A valid request
returns `{"matches":true}`. Invalid topic names, invalid filters and unknown
arguments produce the versioned structured error response. The operation is
advertised by `sdk.info` and requires no network handle.
