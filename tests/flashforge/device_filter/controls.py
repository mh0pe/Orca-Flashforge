"""Exact one-edit whole-TU negative controls for the bounded public native profile."""
from inventory import mask_noncode, close_brace

PROFILE = "linux-wxgtk3.2.4-cairo-public-v1"
PROFILE_LINE = "PROFILE device_filter linux-wxgtk3.2.4-cairo-public-v1 ndebug=1 scale=1"
CASES = [
    "native_construction_and_public_state",
    "native_font_metrics_and_original_elision",
    "clone_preserves_custom_payload_and_characterizes_base_reset",
    "all_press_hit_transitions_and_invalid_flag_characterization",
    "status_storage_and_queued_display_payload",
    "native_color_precedence_and_rectangular_corner_flags",
    "native_hide_resets_transients_and_retains_selection",
    "linux_popup_empty_and_maximum_width_layout",
    "clear_readd_direct_dismiss_and_native_outside_dismiss",
    "native_owner_and_queued_event_cleanup",
]
ASSERTIONS_BY_CASE = [10,10,9,48,14,112,13,8,17,4]
CAPTURES_BY_CASE = [0,0,0,0,0,12,1,0,0,0]


def variant(name, scope, before, after, prefix, assertion, captures=0, *, unit="DeviceFilterPopup.cpp", occurrence=0, scope_count=1):
    return {"name": name, "unit": unit, "scope": scope, "scope_occurrence": occurrence, "scope_count": scope_count,
        "before": before, "after": after, "completed_cases": prefix, "expected_assertion": assertion,
        "expected_capture_count": sum(CAPTURES_BY_CASE[:prefix])+captures,
        "classification": "exact_original_source_semantic_fault", "instrumented": False}


VARIANTS = [
    variant("minimum_width_eighty_one", "void DeviceFilterItem::messureSize()", "min_width = FromDIP(80);", "min_width = FromDIP(81);", 0,
        "item->GetMinSize()==wxSize(initial_width,item->FromDIP(30))"),
    variant("native_elision_bypassed", "void DeviceFilterItem::SetLabel(", "FFUtils::elideString(m_text, label, FromDIP(170))", "label", 1,
        "text.GetLabel()==expected_elided"),
    variant("elision_second_ellipsis_omitted", "wxString FFUtils::elideString(wxWindow* wnd, const wxString& str, int width)", 'elide_width + wnd->GetTextExtent(wxT("...")).x > width',
        'elide_width > width', 1, "text.GetLabel()==expected_elided", unit="FFUtils.cpp"),
    variant("repeated_press_not_idempotent", "void DeviceFilterItem::SetPressed(", "if (m_press_flag != pressed)", "if (true)", 3,
        "events->size()==expected_events"),
    variant("hit_guard_omitted", "void DeviceFilterItem::SetPressed(", "if (hit)", "if (true)", 3,
        "events->size()==expected_events"),
    variant("release_uses_empty_down_callback", "void DeviceFilterItem::SetPressed(", "mouseUpEvent();", "mouseDownEvent();", 3,
        "events->size()==expected_events"),
    variant("base_full_payload_is_elided", "void DeviceFilterItem::mouseUpEvent()", "sendEvent(GetLabel(), m_text->GetLabel(), 0);", "sendEvent(m_text->GetLabel(), m_text->GetLabel(), 0);", 3,
        "event.full==full"),
    variant("queued_integer_payload_changed", "void DeviceFilterItem::sendEvent(", "full_data, trim_data, int_data, this", "full_data, trim_data, int_data + 1, this", 3,
        "event.value==0"),
    variant("status_uses_display_as_full_payload", "void DeviceStatusFilterItem::mouseUpEvent()", "sendEvent(m_status, m_text->GetLabel(), 0);", "sendEvent(GetLabel(), m_text->GetLabel(), 0);", 4,
        "event.full==full"),
    variant("status_storage_not_updated", "void DeviceStatusFilterItem::SetStatus(", "m_status = status;", "(void)status;", 4,
        'status->GetStatus()=="Busy" && status->GetLabel()=="Busy"'),
    variant("normal_background_black", "void DeviceFilterItem::onPaint(", 'wxColour color("#ffffff"), fcolor("#333333");', 'wxColour color("#000000"), fcolor("#333333");', 5,
        "pixel(image,2,image.GetHeight()/2)==expected_bg", 1),
    variant("pressed_color_has_selection_blue", "void DeviceFilterItem::onPaint(", 'if (m_press_flag) {\n        color = wxColour("#D9EAFF");', 'if (m_press_flag) {\n        color = wxColour("#328DFB");', 5,
        "pixel(image,2,image.GetHeight()/2)==expected_bg", 5),
    variant("selection_overrides_hover", "void DeviceFilterItem::onPaint(", "else if (m_hover_flag)", "else if (m_hover_flag && !m_select_flag)", 5,
        "pixel(image,2,image.GetHeight()/2)==expected_bg", 4),
    variant("selected_text_stays_dark", "void DeviceFilterItem::onPaint(", '        fcolor = wxColour("#ffffff");', '        fcolor = wxColour("#333333");', 5,
        "rgb(text.GetForegroundColour())==expected_fg", 2),
    variant("hidden_pressed_state_preserved", "DeviceFilterItem::DeviceFilterItem(", "m_hover_flag = false; m_press_flag = false;", "m_hover_flag = false;", 6,
        "!item->IsShown() && !item->IsPressed() && item->IsSelect()"),
    variant("hidden_hover_state_preserved", "DeviceFilterItem::DeviceFilterItem(", "m_hover_flag = false; m_press_flag = false;", "m_press_flag = false;", 6,
        "pixel(reset,2,reset.GetHeight()/2)==selected", 1),
    variant("linux_popup_uses_last_row_width", "void DeviceFilterPopupWindow::Create()", "std::max(btn->GetMinSize().x, max_width)", "btn->GetMinSize().x", 7,
        "popup->GetSize()==wxSize(wide_width+2,2*row_height+2)", occurrence=1, scope_count=2),
    variant("linux_clear_keeps_rows_shown", "void DeviceFilterPopupWindow::ClearItems()", "iter->Show(false);", "iter->Show(true);", 8,
        "!wide->IsShown() && !narrow->IsShown()", occurrence=1, scope_count=2),
    variant("linux_clear_keeps_row_vector", "void DeviceFilterPopupWindow::ClearItems()", "m_items.clear();", "(void)m_items;", 8,
        "popup->GetSize()==wxSize(2,2)", occurrence=1, scope_count=2),
    variant("linux_native_dismiss_keeps_items", "void DeviceFilterPopupWindow::OnDismiss()", "ClearItems();", "(void)m_items;", 8,
        "rows_sizer(*popup).GetItemCount()==0", occurrence=1, scope_count=2),
]


def mutated_source(original, control):
    starts=[]; offset=0
    while (index := original.find(control["scope"],offset)) >= 0:
        starts.append(index); offset=index+len(control["scope"])
    if len(starts) != control["scope_count"] or not 0 <= control["scope_occurrence"] < len(starts):
        raise ValueError("Exact original function scope differs: "+control["name"])
    start=starts[control["scope_occurrence"]]; masked=mask_noncode(original)
    opening=masked.index("{",start); end=close_brace(masked,opening)
    body=original[start:end]
    if body.count(control["before"]) != 1: raise ValueError("Control has no unique exact original edit: "+control["name"])
    changed=body.replace(control["before"],control["after"],1)
    return original[:start]+changed+original[end:]
