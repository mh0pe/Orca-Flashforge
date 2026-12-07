#!/usr/bin/env python3
"""Write declarative expectations. This generator never reads application code or run output."""
import json
from pathlib import Path

T = 1700000000000
S = 1700000000
U = {"$undefined": True}
NAN = {"$number": "NaN"}
API = "/api/v2/external/shop-center/apps/"
cases = []

def message(command, **extra):
    return dict(sequence_id=S, command=command, **extra)

def network(endpoint, request_type, sequence=S):
    return dict(sequence_id=sequence, command="send_network_request_get", data=dict(url=API + endpoint, request_type=request_type))

def five(email="", language="en", stamp=T, sequence=S):
    return [network("user_points", f"get_total_point_{stamp}", sequence),
            network("channels?language=" + language, f"get_channel_list_{stamp}", sequence),
            network("multi_info?client_type=slicer&email=" + email, f"get_site_url_{stamp}", sequence),
            network("benefits?language=" + language, f"get_benefits_list_{stamp}", sequence),
            network("points_details?language=" + language + "&types=all&currentPage=1&pageSize=10", f"get_points_list_{stamp}", sequence)]

def global_call(name, *args): return dict(op="global", name=name, args=list(args))
def component(name, *args): return dict(op="component", name=name, args=list(args))
def host(command, **data): return dict(op="host", message=dict(command=command, **data))
def response(kind, data, error=0, stamp=T, raw=False):
    return host("network_request_get", request_type=f"get_{kind}_{stamp}", error_code=error, data=data if raw else json.dumps(data, ensure_ascii=False, separators=(",", ":")))
def phase(id, actions, **expect): return dict(id=id, actions=actions, expect=expect)
def case(id, purpose, phases, **options):
    cases.append(dict(id=id, purpose=purpose, phases=phases, **options))

LOGIN = dict(name="Alice", avatar="default.jpg", email="alice@example.test", show_user_points=True)
LOADINGS = dict(loading_total_point=False, loading_channel_list=False, loading_site_url=False, loading_benefits_list=False, loading_points_list=False)
def login_phase(data=None):
    data = LOGIN if data is None else data
    return phase("login", [host("studio_userlogin", data=data)], messages=five(data["email"]), point_events=1,
                 state={"app": dict(user_name=data["name"], user_email=data["email"], show_user_points=data["show_user_points"], page_lang="en", table_loading=True, **LOADINGS)})

case("initial-and-wrappers", "Actual onload plus five added native-command wrappers", [
    phase("idle", [], state={"app": dict(user_name="", user_email="", show_user_points=False, user_points=0, pointsList=[], channel_list=[], benefits_list=[], page=1, pageSize=10, total=0, table_loading=False, **LOADINGS), "selected_menus": ["recent"], "point_event_count": 0, "mounted": True}),
    phase("commands", [global_call("OnClickOpenImageGenerate3D"), global_call("OpenUrl", "https://shop.example.test/p?q=one&lang=zh"), global_call("SendNetworkRequestGet", "/api/example?x=1", "fixture_request"), global_call("SendShowPromoShare", {"name": "referral", "redirect": "https://example.test/邀请", "points": 3}), global_call("SendTrackShopifyClick")], messages=[message("image_generate_3d"), message("common_openurl", url="https://shop.example.test/p?q=one&lang=zh"), message("send_network_request_get", data={"url": "/api/example?x=1", "request_type": "fixture_request"}), message("show_promo_share", data={"name": "referral", "redirect": "https://example.test/邀请", "points": 3}), message("track_shopify_click")]),
])
case("wrapper-rounding", "Sequence IDs round milliseconds and preserve Unicode payloads", [
    phase("rounded", [{"op": "clock", "ms": T + 500}, global_call("OpenUrl", "https://example.test/打印")], messages=[{"sequence_id": S + 1, "command": "common_openurl", "url": "https://example.test/打印"}])
])
case("outside-slicer", "Actual native helper gates on the real user-agent string", [
    phase("commands-dropped", [global_call("OnClickOpenImageGenerate3D"), global_call("OpenUrl", "https://example.test/"), global_call("SendNetworkRequestGet", "/path", "r"), global_call("SendShowPromoShare", {"name": "referral"}), global_call("SendTrackShopifyClick")])
], user_agent="OrdinaryBrowser/1.0", native_disabled=True)
case("wrapper-native-failure", "Throwing native receiver is an explicit boundary and recovery is observable", [
    phase("throw", [{"op": "native_fault", "command": "common_openurl"}, global_call("OpenUrl", "https://example.test/")], messages=[{"message": message("common_openurl", url="https://example.test/"), "outcome": "threw"}], error={"name": "Error", "includes": "homepage native boundary failed: common_openurl"}),
    phase("restore", [{"op": "native_fault", "command": None}, global_call("OpenUrl", "https://example.test/retry")], messages=[message("common_openurl", url="https://example.test/retry")]),
])
case("missing-native", "Missing WX receiver propagates through unchanged wrapper code", [
    phase("missing", [{"op": "missing_native"}, global_call("SendTrackShopifyClick")], error={"name": "TypeError", "includes": "postMessage"})
])
case("wrapper-serialization", "Original JSON serialization omits undefined payloads and rejects cycles", [
    phase("undefined", [global_call("OpenUrl", U), global_call("SendNetworkRequestGet", U, U), global_call("SendShowPromoShare", U)], messages=[message("common_openurl"), message("send_network_request_get", data={}), message("show_promo_share")]),
    phase("cyclic", [global_call("SendShowPromoShare", {"$circular": True})], error={"name": "TypeError", "includes": "circular"}),
])

case("login-and-menus", "Real login and points-menu events refresh actual Vue state", [
    login_phase(),
    phase("login-dom", [], state={"selected_menus": ["recent"]}, dom=[{"selector": "#UserName", "text": "Alice"}, {"selector": "#my_point", "count": 1}, {"selector": ".total_point_num", "text": "0"}, {"selector": "#Login1", "style": {"name": "display", "value": "none"}}, {"selector": "#Login2", "style": {"name": "display", "value": "flex"}}]),
    phase("unknown", [global_call("GotoMenu", "unknown-menu")], point_events=0, state={"selected_menus": ["recent"]}),
    phase("points", [host("jump_to_user_points")], messages=five("alice@example.test"), point_events=1, state={"selected_menus": ["my_point"]}),
    phase("repeat-points", [global_call("GotoMenu", "my_point")], messages=five("alice@example.test"), point_events=1, state={"selected_menus": ["my_point"]}),
    phase("recent", [host("studio_clickmenu", data={"menu": "recent"})], point_events=0, state={"selected_menus": ["recent"]}),
])
case("avatar-and-text", "Legacy login setter retains exact default/same avatar and inserts text", [
    phase("new", [global_call("SetLoginInfo", "https://example.test/alice.png", "<b>Alice</b>")], messages=five(), point_events=1, state={"app": {"user_name": "", "user_email": "", "show_user_points": False}}, dom=[{"selector": "#UserName", "text": "<b>Alice</b>"}, {"selector": "#UserName b", "count": 0}, {"selector": "#UserAvatarIcon", "attribute": {"name": "src", "value": "https://example.test/alice.png"}}]),
    phase("same", [global_call("SetLoginInfo", "https://example.test/alice.png", "Same")], messages=five(), point_events=1, dom=[{"selector": "#UserAvatarIcon", "attribute": {"name": "src", "value": "https://example.test/alice.png"}}, {"selector": "#UserName", "text": "Same"}]),
    phase("sentinel", [global_call("SetLoginInfo", "default.jpg", "Default")], messages=five(), point_events=1, dom=[{"selector": "#UserAvatarIcon", "attribute": {"name": "src", "value": "https://example.test/alice.png"}}]),
])
case("hidden-points-refresh", "Hidden points feature does not suppress the login-triggered network requests", [
    login_phase(dict(LOGIN, show_user_points=False)),
    phase("still-hidden", [], dom=[{"selector": "#my_point", "count": 0}, {"selector": '[menu="my_point"]', "count": 0}]),
    phase("missing-menu-event", [global_call("GotoMenu", "my_point")], messages=five("alice@example.test"), point_events=1, state={"selected_menus": ["recent"]}),
], behavior_note="Refresh occurs while points UI is absent; intended product policy is not asserted")
case("malformed-host", "Original legacy handler runs before and can prevent Vue dispatch", [
    phase("unknown", [host("not_a_command")], state={"app": {"user_name": "", "show_user_points": False}, "point_event_count": 0}),
    phase("missing-login-data", [host("studio_userlogin")], error={"name": "TypeError", "includes": "avatar"}, state={"app": {"user_name": "", "show_user_points": False}, "point_event_count": 0}),
    phase("null", [{"op": "host", "message": None}], error={"name": "TypeError", "includes": "command"}),
])

ROWS = [{"create_at": "2024-01-02T03:04:05Z", "description": "Fixture purchase", "history_type": 0, "amount": 5}, {"create_at": "2024-01-03T03:04:05Z", "description": "Fixture redemption", "history_type": 1, "amount": 2}]
BENEFITS = [
    {"name": "orca_list_mypoints_benefits_product", "description": "Product benefit", "redirect": "https://shop.example.test", "invalid": False, "data": {"valid_url": "https://images.example.test/product.png"}},
    {"name": "orca_list_mypoints_benefits_image3d", "description": "AI benefit", "invalid": False, "data": {"valid_url": "https://images.example.test/ai.png"}},
    {"name": "orca_list_mypoints_benefits_product", "description": "Unavailable benefit", "redirect": "https://invalid.example.test", "invalid": True, "data": {"invalid_url": "https://images.example.test/invalid.png"}},
    {"name": "unknown-benefit", "description": "Unknown benefit", "invalid": False, "data": {}},
]
CHANNELS = [
    {"name": "orca_list_mypoints_earn_refer", "description": "Refer a person", "points": 0, "redirect": "https://refer.example.test"},
    {"name": "orca_list_mypoints_earn_refershop", "description": "Refer a shop", "points": 7, "redirect": "https://refer-shop.example.test"},
    {"name": "orca_list_mypoints_earn_birthday", "description": "Birthday", "points": 9, "invalid": True, "redirect": "https://birthday.example.test"},
]
case("mounted-response-success", "Actual response handler updates real Vue DOM, cards and table", [
    login_phase(),
    phase("responses", [response("total_point", {"total": 17}), response("channel_list", CHANNELS), response("benefits_list", BENEFITS), response("points_list", {"result": ROWS, "total_acquire": 5, "total_spend": 2, "total": "1000"}), response("site_url", {"multipass_token": "background-token"})],
          state={"app": dict(user_points=17, channel_list=CHANNELS, benefits_list=BENEFITS, pointsList=ROWS, total_income=5, total_expenditure=2, total=1000, table_loading=False, request_type_site_url=[], site_url="", **LOADINGS)},
          dom=[{"selector": ".total_point_num", "text": "17"}, {"selector": ".benefits_card_list_item", "count": 4}, {"selector": ".channel_item", "count": 3}, {"selector": ".el-table__body tbody tr", "count": 2}, {"selector": ".total_income_num", "index": 0, "text": "5"}, {"selector": ".total_income_num", "index": 1, "text": "2"}]),
])
failed_points = phase("failed-responses", [response("total_point", "ignored", 7, raw=True), response("channel_list", "ignored", 7, raw=True), response("benefits_list", "ignored", 7, raw=True), response("points_list", "ignored", 7, raw=True)],
                      state={"app": dict(user_points=U, channel_list={}, benefits_list={}, pointsList=[], total_income=0, total_expenditure=0, total=NAN, table_loading=False, **LOADINGS)})
failed_points["controls"] = {"finite_total": {"state": {"app": dict(user_points=U, channel_list={}, benefits_list={}, pointsList=[], total_income=0, total_expenditure=0, total=0, table_loading=False, **LOADINGS)}}}
case("response-errors", "Error payloads are not parsed and missing total remains NaN", [login_phase(dict(LOGIN, show_user_points=False)), failed_points], known_defect="Truthy empty error objects and Number(undefined) semantics")
case("null-responses", "Null successful data takes explicit array/default paths", [
    login_phase(dict(LOGIN, show_user_points=False)),
    phase("null", [response("total_point", None), response("channel_list", None), response("benefits_list", None), response("points_list", {"total": None, "result": None, "total_acquire": None, "total_spend": None})], state={"app": {"user_points": U, "channel_list": [], "benefits_list": [], "pointsList": [], "total_income": 0, "total_expenditure": 0, "total": 0, "table_loading": False}}),
])
case("unmatched-malformed-response", "JSON parses before request matching and string error-code zero is not success", [
    phase("valid-unmatched", [host("network_request_get", request_type="unrelated", error_code=0, data='{"total":99}')], state={"app": {"user_points": 0}}),
    phase("malformed-unmatched", [host("network_request_get", request_type="unrelated", error_code=0, data="not-json")], error={"name": "SyntaxError"}, state={"app": {"user_points": 0, "table_loading": False}}),
    phase("request", [component("getTotalPoint")], messages=[five()[0]]),
    phase("string-zero", [host("network_request_get", request_type=f"get_total_point_{T}", error_code="0", data='{"total":99}')], state={"app": {"user_points": U}}),
], known_defect="An unmatched malformed response still throws")
case("stale-and-duplicate-response", "Scalar IDs remain after completion; stale IDs are ignored", [
    phase("first-request", [component("getTotalPoint")], messages=[five()[0]]),
    phase("second-request", [{"op": "clock", "ms": T+1000}, component("getTotalPoint")], messages=[five(stamp=T+1000, sequence=S+1)[0]]),
    phase("stale", [response("total_point", {"total": 3})], state={"app": {"user_points": 0, "request_type_total_point": f"get_total_point_{T+1000}"}}),
    phase("current", [response("total_point", {"total": 11}, stamp=T+1000)], state={"app": {"user_points": 11}}),
    phase("duplicate", [response("total_point", {"total": 12}, stamp=T+1000)], state={"app": {"user_points": 12, "request_type_total_point": f"get_total_point_{T+1000}"}}),
])
case("pagination-retains-page", "Tab and size methods preserve page while real Element Plus is mounted", [
    login_phase(),
    phase("seed", [response("points_list", {"result": ROWS, "total": 1000, "total_acquire": 5, "total_spend": 2})], state={"app": {"total": 1000, "table_loading": False}}),
    phase("page-three", [component("handleCurrentChange", 3)], messages=[network("points_details?language=en&types=all&currentPage=3&pageSize=10", f"get_points_list_{T}")], state={"app": {"page": 3, "pointsList": ROWS, "table_loading": True}}),
    phase("tab", [{"op": "click", "selector": ".table_operation_btn_item", "index": 1}], messages=[network("points_details?language=en&types=acquire&currentPage=3&pageSize=10", f"get_points_list_{T}")], state={"app": {"page": 3, "point_tab_current": "acquire", "pointsList": [], "total": 1000, "total_income": 5}}),
    phase("size", [component("handleSizeChange", 20)], messages=[network("points_details?language=en&types=acquire&currentPage=3&pageSize=20", f"get_points_list_{T}")], state={"app": {"page": 3, "pageSize": 20, "table_loading": True}}),
], behavior_note="Tab and size changes retain page; intended pagination policy is not asserted")
case("history-send-failure", "Unawaited getter failure retains loading and appears as a real rejection", [
    phase("failure", [{"op": "native_fault", "command": "send_network_request_get", "request_prefix": "get_points_list_"}, component("changeTab", "spend")], messages=[{"message": network("points_details?language=en&types=spend&currentPage=1&pageSize=10", f"get_points_list_{T}"), "outcome": "threw"}], state={"app": {"table_loading": True, "point_tab_current": "spend", "request_type_points_list": f"get_points_list_{T}"}}, unhandled_rejections=[{"name": "Error", "message": "homepage native boundary failed: send_network_request_get"}]),
], known_defect="getPointsList has no failure cleanup")

case("benefits-dom-actions", "Original Vue click listeners apply invalid/name guards", [
    login_phase(),
    phase("cards", [response("benefits_list", BENEFITS)], dom=[{"selector": ".benefits_card_list_item", "count": 4}]),
    phase("invalid", [{"op": "click", "selector": ".benefits_card_list_item", "index": 2}], state={"app": {"has_open_site_url": []}}),
    phase("unknown", [{"op": "click", "selector": ".benefits_card_list_item", "index": 3}], state={"app": {"has_open_site_url": []}}),
    phase("image3d", [{"op": "click", "selector": ".benefits_card_list_item", "index": 1}], messages=[message("image_generate_3d")]),
    phase("product", [{"op": "click", "selector": ".benefits_card_list_item", "index": 0}], messages=[five("alice@example.test")[2]], state={"app": {"has_open_site_url": ["https://shop.example.test"], "request_type_site_url": [f"get_site_url_{T}", f"get_site_url_{T}"]}}),
])
case("channels-dom-actions", "Original channel clicks distinguish referrals; earned/invalid status is not a click guard", [
    login_phase(),
    phase("cards", [response("channel_list", CHANNELS)], dom=[{"selector": ".channel_item", "count": 3}]),
    phase("refer", [{"op": "click", "selector": ".channel_item", "index": 0}], messages=[message("show_promo_share", data=CHANNELS[0])]),
    phase("refershop", [{"op": "click", "selector": ".channel_item", "index": 1}], messages=[message("show_promo_share", data=CHANNELS[1])]),
    phase("earned-invalid", [{"op": "click", "selector": ".channel_item", "index": 2}], messages=[five("alice@example.test")[2]], state={"app": {"has_open_site_url": ["https://birthday.example.test"]}}),
])
case("public-format-and-channel", "Actual returned handlers cover whitelist and time-format branches", [
    phase("whitelist", [component("showChannel", {"name": n}) for n in ["orca_list_mypoints_earn_signup_officialshop", "orca_list_mypoints_earn_birthday", "orca_list_mypoints_earn_profile", "orca_list_mypoints_earn_subscribe", "orca_list_mypoints_earn_refer", "unknown"]], returned=[True, True, True, True, False, False]),
    phase("times", [component("formatLocalTime", {}, {}, "2024-01-02T03:04:05Z"), component("formatLocalTime", {}, {}, None), component("formatLocalTime", {}, {}, "not-a-date")], returned=["2024-01-02 03:04:05", "", "NaN-NaN-NaN NaN:NaN:NaN"]),
])

PRODUCT = {"name": "orca_list_mypoints_benefits_product", "redirect": "https://a.example.test"}
def queued_phase(url="https://a.example.test", stamp=T, sequence=S):
    return phase("queue", [component("channelClick", {"name": "ordinary", "redirect": url})], messages=[five(stamp=stamp, sequence=sequence)[2]], state={"app": {"has_open_site_url": [url], "request_type_site_url": [f"get_site_url_{stamp}"]}})
def opened(url, token, sequence=S): return [{"sequence_id": sequence, "command": "track_shopify_click"}, {"sequence_id": sequence, "command": "common_openurl", "url": url + "/account/login/multipass/" + token}]
case("queue-out-of-order", "Matching tokens consume the first queued URL, not the matched request index", [
    queued_phase(),
    phase("second", [{"op": "clock", "ms": T+1000}, component("channelClick", {"name": "ordinary", "redirect": "https://b.example.test"})], messages=[five(stamp=T+1000, sequence=S+1)[2]], state={"app": {"has_open_site_url": ["https://a.example.test", "https://b.example.test"]}}),
    phase("second-response-first", [response("site_url", {"multipass_token": "token-B"}, stamp=T+1000)], messages=opened("https://a.example.test", "token-B", S+1), state={"app": {"has_open_site_url": ["https://b.example.test"], "request_type_site_url": [f"get_site_url_{T}"], "site_url": ""}}),
    phase("first-response-last", [response("site_url", {"multipass_token": "token-A"})], messages=opened("https://b.example.test", "token-A", S+1), state={"app": {"has_open_site_url": [], "request_type_site_url": []}}),
    phase("duplicate", [response("site_url", {"multipass_token": "token-A"})], state={"app": {"has_open_site_url": [], "request_type_site_url": []}}),
], known_defect="Out-of-order replies swap token and queued URL associations")
for id, payload, error in [("queue-error-token", "not-json", 8), ("queue-missing-token", {}, 0)]:
    case(id, "A missing token still opens a URL ending in undefined", [queued_phase(), phase("token", [response("site_url", payload, error=error, raw=bool(error))], messages=opened("https://a.example.test", "undefined"), state={"app": {"has_open_site_url": [], "request_type_site_url": [], "site_url": ""}})], known_defect="No success/token guard before navigation")
for command in ["track_shopify_click", "common_openurl"]:
    events = opened("https://a.example.test", "token")
    events = [{"message": value, "outcome": "threw" if value["command"] == command else "returned"} for value in events[:1 if command == "track_shopify_click" else 2]]
    case("queue-failure-" + command, "Pending ID removal precedes throwing native navigation", [queued_phase(), phase("failure", [{"op": "native_fault", "command": command}, response("site_url", {"multipass_token": "token"})], messages=events, error={"name": "Error", "includes": "homepage native boundary failed: " + command}, state={"app": {"has_open_site_url": ["https://a.example.test"], "request_type_site_url": []}})], known_defect="Queue survives after the response ID is consumed")
advancing = phase("advance", [{"op": "clock", "ms": T, "step": 1}, component("channelClick", {"name": "ordinary", "redirect": "https://clock.example.test"})], messages=[network("multi_info?client_type=slicer&email=", f"get_site_url_{T+1}")], state={"app": {"request_type_site_url": [f"get_site_url_{T}"], "has_open_site_url": ["https://clock.example.test"]}})
advancing["controls"] = {"stable_site_id": {"messages": [five()[2]], "state": {"app": {"request_type_site_url": [f"get_site_url_{T}"], "has_open_site_url": ["https://clock.example.test"]}}}}
case("site-clock-mismatch", "Two adjacent clock readings give different recorded and emitted IDs", [
    advancing,
    phase("emitted-id-response", [response("site_url", {"multipass_token": "token"}, stamp=T+1)], state={"app": {"request_type_site_url": [f"get_site_url_{T}"], "has_open_site_url": ["https://clock.example.test"]}}),
    phase("recorded-id-response", [response("site_url", {"multipass_token": "recorded-token"})], messages=opened("https://clock.example.test", "recorded-token"), state={"app": {"request_type_site_url": [], "has_open_site_url": []}}),
], known_defect="Pending site ID differs from the emitted network request ID; original accepts the stored ID it never sent")
case("logout-retains-pending-state", "Logout clears identity display while pending data and navigation survive", [
    login_phase(),
    phase("seed", [response("total_point", {"total": 17}), component("benefitsClick", PRODUCT)], messages=[five("alice@example.test")[2]], state={"app": {"user_points": 17, "has_open_site_url": ["https://a.example.test"]}}),
    phase("logout", [host("studio_useroffline")], state={"app": {"user_name": "", "show_user_points": False, "user_email": "alice@example.test", "user_points": 17, "table_loading": True, "has_open_site_url": ["https://a.example.test"]}, "selected_menus": ["recent"]}, dom=[{"selector": "#my_point", "count": 0}, {"selector": "#UserName", "text": ""}, {"selector": "#UserAvatarIcon", "attribute": {"name": "src", "value": "img/c.jpg"}}]),
    phase("late-token", [response("site_url", {"multipass_token": "late-token"})], messages=opened("https://a.example.test", "late-token"), state={"app": {"has_open_site_url": [], "request_type_site_url": [f"get_site_url_{T}"]}}),
], known_defect="Pending authenticated navigation survives logout")
case("unmount-listener", "Real Vue unmount restores the host handler but leaves the points listener", [
    login_phase(dict(LOGIN, show_user_points=False)),
    phase("unmount", [{"op": "unmount"}], state={"mounted": False, "host_handler_is_base": True}),
    phase("event-after-unmount", [global_call("GotoMenu", "my_point")], messages=five("alice@example.test"), point_events=1, state={"mounted": False, "host_handler_is_base": True, "app": {"request_type_site_url": [f"get_site_url_{T}", f"get_site_url_{T}"]}}),
], known_defect="Anonymous points listener is not removed")

def helper_start(id="a", request="helper-A", loading=True): return {"op": "helper_start", "id": id, "url": "/helper", "request_type": request, "with_loading": loading}
def helper_response(request="helper-A", value={"ok": True}, error=0, raw=False): return host("network_request_get", request_type=request, error_code=error, data=value if raw else json.dumps(value, separators=(",", ":")))
def helper_message(request="helper-A"): return message("send_network_request_get", data={"url": "/helper", "request_type": request})
def helper_state(status="pending", loading=True, value=U, restored=False): return dict(status=status, loading=loading, value=value, error=None, handler_restored=restored)
case("helper-success", "Actual request factory wraps and restores the mounted host callback", [
    phase("start", [helper_start()], messages=[helper_message()], state={"helpers": {"a": helper_state()}}),
    phase("mismatch", [helper_response("other", {"ignored": True})], state={"helpers": {"a": helper_state()}}),
    phase("success", [helper_response()], state={"helpers": {"a": helper_state("fulfilled", False, {"ok": True}, True)}, "host_handler_is_initial_mounted": True}),
], boundary="actual_original_request_factory_with_actual_Vue_ref")
case("helper-failure-no-ref", "Failure response resolves null without a loading ref", [
    phase("start", [helper_start(loading=False)], messages=[helper_message()], state={"helpers": {"a": helper_state(loading=U)}}),
    phase("failure", [helper_response(value="not-json", error=4, raw=True)], state={"helpers": {"a": helper_state("fulfilled", U, None, True)}}),
], boundary="actual_original_request_factory_with_actual_mounted_handler")
case("helper-native-failure", "Actual helper catch clears loading, logs and rejects", [
    phase("reject", [{"op": "native_fault", "command": "send_network_request_get"}, helper_start()], messages=[{"message": helper_message(), "outcome": "threw"}], diagnostics={"errors": 1, "warnings": 0}, diagnostic_entries=[{"type": "error", "values": ["Request failed:", {"name": "Error", "message": "homepage native boundary failed: send_network_request_get"}]}], state={"helpers": {"a": {"status": "rejected", "loading": False, "value": U, "handler_restored": True, "error": {"name": "Error", "message": "homepage native boundary failed: send_network_request_get"}}}}),
], boundary="actual_original_request_factory_with_actual_Vue_ref")
case("helper-synchronous-response", "A synchronous reply reaches the actual old handler before the helper wrapper exists", [
    phase("early-reply", [{"op": "native_response", "message": {"command": "network_request_get", "request_type": "helper-A", "error_code": 0, "data": '{"early":true}'}}, helper_start()], messages=[helper_message()], state={"helpers": {"a": helper_state()}}),
    phase("later-reply", [helper_response(value={"later": True})], state={"helpers": {"a": helper_state("fulfilled", False, {"later": True}, True)}}),
], known_defect="Helper installs its response wrapper after sending", boundary="actual_request_factory_with_explicit_synchronous_native_reply")
for mounted in [True, False]:
    phases = [] if mounted else [phase("unmount", [{"op": "unmount"}], state={"mounted": False, "host_handler_is_base": True})]
    phases += [phase("start", [helper_start()], messages=[helper_message()]), phase("malformed", [helper_response(value="not-json", raw=True)], error={"name": "SyntaxError"}, state={"helpers": {"a": helper_state(loading=mounted, restored=not mounted)}})]
    case("helper-malformed-" + ("mounted" if mounted else "unmounted"), "Malformed response ordering controls whether helper cleanup has occurred", phases, known_defect="Promise remains pending after response parse throws", boundary="actual_request_factory_after_real_mount" if mounted else "actual_request_factory_after_real_unmount")
case("helper-empty-after-unmount", "Helper uses its own empty-data fallback once the main handler is unmounted", [
    phase("unmount", [{"op": "unmount"}]), phase("start", [helper_start()], messages=[helper_message()]), phase("empty", [helper_response(value="", raw=True)], state={"helpers": {"a": helper_state("fulfilled", False, {}, True)}}),
], boundary="actual_request_factory_after_real_unmount")
case("helper-concurrent-in-order", "First completion restores the base handler and orphans the second pending request", [
    phase("start", [helper_start(), helper_start("b", "helper-B")], messages=[helper_message(), helper_message("helper-B")]),
    phase("first", [helper_response()], state={"helpers": {"a": helper_state("fulfilled", False, {"ok": True}, True), "b": helper_state()}, "host_handler_is_initial_mounted": True}),
    phase("second-lost", [helper_response("helper-B", {"second": True})], state={"helpers": {"b": helper_state()}, "host_handler_is_initial_mounted": True}),
], known_defect="Overlapping request wrappers lose the later handler", boundary="actual_original_request_factory_with_two_actual_Vue_refs")
case("helper-concurrent-reverse", "Reverse response order restores each live wrapper in turn", [
    phase("start", [helper_start(), helper_start("b", "helper-B")], messages=[helper_message(), helper_message("helper-B")]),
    phase("second", [helper_response("helper-B", {"second": True})], state={"helpers": {"a": helper_state(), "b": helper_state("fulfilled", False, {"second": True}, True)}}),
    phase("first", [helper_response()], state={"helpers": {"a": helper_state("fulfilled", False, {"ok": True}, True), "b": helper_state("fulfilled", False, {"second": True}, False)}}),
], boundary="actual_original_request_factory_with_two_actual_Vue_refs")
case("helper-same-request-id", "Duplicate request types resolve both promises but leave an old wrapper installed", [
    phase("start", [helper_start(), helper_start("b")], messages=[helper_message(), helper_message()]),
    phase("reply", [helper_response()], state={"helpers": {"a": helper_state("fulfilled", False, {"ok": True}, False), "b": helper_state("fulfilled", False, {"ok": True}, True)}, "host_handler_is_initial_mounted": False}),
], known_defect="Completed duplicate request wrapper remains installed", boundary="actual_original_request_factory_with_two_actual_Vue_refs")
case("unmount-discards-helper", "Real unmount discards a pending helper wrapper", [
    phase("start", [helper_start()], messages=[helper_message()]),
    phase("unmount", [{"op": "unmount"}], state={"host_handler_is_base": True, "helpers": {"a": helper_state()}}),
    phase("reply-lost", [helper_response()], state={"helpers": {"a": helper_state()}, "host_handler_is_base": True}),
], known_defect="Pending helper callback is replaced at unmount", boundary="actual_original_request_factory_and_real_unmount")

for id, query, storage, points, ai, stored in [
    ("english", "lang=en", {}, "My Points", "AI model generation", "en"),
    ("chinese", "lang=zh_CN", {}, "我的积分", "AI模型生成", "zh_CN"),
    ("unsupported", "lang=not_a_locale", {}, "My Points", "AI model generation", "not_a_locale"),
    ("stored", "", {"BambuWebLang": "zh_CN"}, "我的积分", "AI模型生成", "zh_CN"),
    ("absent", "", {}, "My Points", "AI model generation", None),
]:
    case("translation-" + id, "Original translator applies query/storage/fallback to explicit valid tid inputs", [
        phase("translate", [{"op": "fixture", "name": "translation-probes"}, global_call("TranslatePageMyPoint")], state={"lang_storage": stored}, dom=[{"selector": "#probe-points", "text": points}, {"selector": "#probe-ai", "text": ai}, {"selector": "#probe-unknown", "text": "Keep this text"}, {"selector": "#probe-no-tid", "text": "No translation id"}]),
    ], query=query, storage=storage, boundary="actual_mounted_page_plus_explicit_translation_probe_DOM")
for id, query, language, state_language in [("plain-en", "lang=en", "undefined", U), ("lithuanian-map", "lang=lt_LT", "it", "it"), ("unknown-map", "lang=not_a_locale", "undefined", U)]:
    case("api-locale-" + id, "Actual points-event API language map is distinct from translation fallback", [
        phase("event", [global_call("GotoMenu", "my_point")], messages=five(language=language), point_events=1, state={"app": {"page_lang": state_language}}),
    ], query=query, behavior_note="Current API language-map values; remote API acceptance is untested")

missing_query_login = login_phase()
missing_query_login["expect"].update({
    "diagnostics": {"errors": 1, "warnings": 0},
    "diagnostic_entries": [{"type": "error", "values": [{"name": "Error", "message": "23"}]}],
    "dom": [{"selector": ".point_content", "count": 1}, {"selector": ".BtnItem", "count": 0}, {"selector": "#UserName", "count": 0, "text": None}, {"selector": "#my_point", "count": 0}],
    "expressions": {"i18n.global.locale.value": None},
})
missing_query_login["expect"]["state"].update({"selected_menus": [], "lang_storage": None, "mounted": True})
missing_query_login["controls"] = {"default_i18n_locale": {
    "messages": five("alice@example.test"), "point_events": 1,
    "diagnostic_entries": [],
    "state": {"app": dict(user_name="Alice", user_email="alice@example.test", show_user_points=True, page_lang="en", table_loading=True, **LOADINGS), "selected_menus": ["recent"], "lang_storage": None, "mounted": True},
    "dom": [{"selector": ".point_content", "count": 1}, {"selector": ".BtnItem", "count": 2}, {"selector": "#UserName", "count": 1, "text": "Alice"}, {"selector": "#my_point", "count": 1}],
    "expressions": {"i18n.global.locale.value": "en"},
}}
case("missing-query-mounted-login", "Actual login dispatches the points event without a query: API fallback runs while null I18n locale breaks rendering", [missing_query_login], query="", known_defect="Null locale produces the original Vue-I18n Error 23 and Vue replaces the rendered application subtree")

MODEL = {"design": {"id": 42, "title": "Fixture model", "cover": "https://images.example.test/model.png", "designCreator": {"name": "Fixture creator", "avatar": "https://images.example.test/creator.png"}}}
MODEL2 = {"design": {"id": 43, "title": "Second model", "cover": "https://images.example.test/second.png", "designCreator": {"name": "Another creator", "avatar": "https://images.example.test/another.png"}}}
case("legacy-staff-rendering", "Original staff renderer and real Swiper use an explicit legacy DOM fixture", [
    phase("fixture", [{"op": "fixture", "name": "legacy-panels"}]),
    phase("empty", [host("modelmall_model_advise_get", hits=[])], dom=[{"selector": "#HotModelList", "html": ""}, {"selector": "#HotModelArea", "style": {"name": "display", "value": "none"}}]),
    phase("model", [host("modelmall_model_advise_get", hits=[MODEL]), {"op": "remember_expression", "id": "staff", "expression": "StaffPickSwiper"}], dom=[{"selector": ".HotModelPiece", "count": 1}, {"selector": ".HotModel_NameText", "text": "Fixture model", "attribute": {"name": "title", "value": None}}, {"selector": ".HotModel_PrevImg", "attribute": {"name": "src", "value": "https://images.example.test/model.png?image_process=resize,w_200/format,webp"}}], expressions={"StaffPickSwiper !== null": True}),
    phase("same", [host("modelmall_model_advise_get", hits=[MODEL])], state={"reference_identity": {"staff": True}}, dom=[{"selector": ".HotModelPiece", "count": 1}, {"selector": ".HotModel_NameText", "text": "Fixture model"}]),
    phase("replace", [host("modelmall_model_advise_get", hits=[MODEL2])], state={"reference_identity": {"staff": False}}, dom=[{"selector": ".HotModelPiece", "count": 1}, {"selector": ".HotModel_NameText", "text": "Second model", "attribute": {"name": "title", "value": None}}]),
    phase("open", [{"op": "click", "selector": ".HotModelPiece", "original_attribute": True}], messages=[message("modelmall_model_open", data={"id": 43})]),
    phase("clear", [host("modelmall_model_advise_get", hits=[])], dom=[{"selector": ".HotModelPiece", "count": 0}]),
    phase("malformed", [host("modelmall_model_advise_get", hits=[{}])], error={"name": "TypeError", "includes": "id"}),
], boundary="actual_original_renderer_and_Swiper_with_explicit_legacy_DOM")
case("legacy-host-dispatch", "Legacy host branches manipulate explicit absent-from-current-page collaborators", [
    phase("fixture", [{"op": "fixture", "name": "legacy-panels"}]),
    phase("show", [host("network_plugin_installtip", show="1")], dom=[{"selector": "#NoPluginTip", "style": {"name": "display", "value": "flex"}}]),
    phase("hide", [host("network_plugin_installtip", show=0)], dom=[{"selector": "#NoPluginTip", "style": {"name": "display", "value": "none"}}]),
    phase("mall", [host("studio_set_mallurl", data={"url": "https://mall.example.test"})], dom=[{"selector": "#MallWeb", "attribute": {"name": "src", "value": "https://mall.example.test"}}]),
    phase("recent-empty", [host("get_recent_projects", response=[])], dom=[{"selector": "#FileList", "html": ""}, {"selector": "#RecentClearAllBtn", "style": {"name": "display", "value": "none"}}]),
    phase("update-points", [host("update_user_points")], messages=[five()[0]]),
], boundary="actual_mounted_page_plus_explicit_legacy_DOM")

output = {"schema_version": 1, "expectation_origin": "Declarative expectations authored from frozen source and a separate read-only source oracle; never copied from application results", "finite_corpus_only": True, "cases": cases}
Path(__file__).with_name("cases.json").write_text(json.dumps(output, indent=2, ensure_ascii=False) + "\n")
print(json.dumps({"cases": len(cases), "phases": sum(len(c["phases"]) for c in cases), "actions": sum(len(p["actions"]) for c in cases for p in c["phases"])}))
