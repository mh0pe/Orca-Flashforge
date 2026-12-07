"""One-edit whole-source variants and exact public-observation rejection oracles."""
from __future__ import annotations

CASES = [
    "constructors_forward_identity_label_geometry_and_parent_background",
    "color_setters_defer_visible_changes_until_setvalue_refresh",
    "bitmap_setters_defer_visible_changes_and_real_frame_is_shown",
    "text_mouse_handlers_prioritize_press_reset_on_leave_and_propagate",
    "text_selected_states_and_setvalue_refresh_preserve_mouse_flags",
    "text_toggle_handler_refreshes_actual_value_and_propagates_payload",
    "bitmap_mouse_handlers_prioritize_press_reset_on_leave_and_propagate",
    "bitmap_selected_press_uses_selected_bitmap_and_setvalue_preserves_flags",
    "bitmap_toggle_handler_refreshes_actual_value_and_propagates_payload",
    "native_parent_destruction_releases_both_controls_and_queued_paints",
]

MOUSE_PROPAGATION = "probe.mouse_count==before+1 && probe.last_object==&control && probe.last_type==type && probe.last_id==control.GetId()"
COMMAND_PROPAGATION = "probe.command_count==before+1 && probe.last_object==&control && probe.last_type==wxEVT_TOGGLEBUTTON && probe.last_id==control.GetId() && probe.last_int==payload"


def control(name, scope, before, after, assertion, completed, classification="injected_fault"):
    return {"name": name, "source": "FFToggleButton.cpp", "scope": scope,
            "classification": classification, "before": before, "after": after,
            "expected_assertion": assertion, "completed_cases": completed}


VARIANTS = [
    control("text_constructor_omits_initial_refresh", "FFToggleButton::FFToggleButton(",
            "\n\tupdateState();\n}", "\n\t/* omitted by negative control */\n}",
            'text.GetForegroundColour()==wxColour("#999999")', 0),
    control("text_normal_setter_writes_selected", "FFToggleButton::setNormalColor(",
            "m_normalColor = color;", "m_selectColor = color;",
            "!text.GetValue() && text.GetForegroundColour()==normal", 1),
    control("text_normal_setter_refreshes_early", "FFToggleButton::setNormalColor(",
            "m_normalColor = color;", "m_normalColor = color; updateState();",
            "text.GetForegroundColour()==original_foreground", 1),
    control("text_setvalue_omits_refresh", "FFToggleButton::SetValue(",
            "\n\tupdateState();", "\n\t/* omitted by negative control */",
            "!text.GetValue() && text.GetForegroundColour()==normal", 1),
    control("text_enter_omits_hover_flag", "FFToggleButton::FFToggleButton(",
            "m_hoverFlag = true;", "m_hoverFlag = false;",
            "text.GetForegroundColour()==normal_hover", 3),
    control("text_down_omits_press_flag", "FFToggleButton::FFToggleButton(",
            "m_pressFlag = true;", "m_pressFlag = false;",
            "text.GetForegroundColour()==normal_press", 3),
    control("text_release_retains_press", "FFToggleButton::FFToggleButton(",
            "Bind(wxEVT_LEFT_UP, [this](wxMouseEvent& e) { m_pressFlag = false;",
            "Bind(wxEVT_LEFT_UP, [this](wxMouseEvent& e) { m_pressFlag = true;",
            "text.GetForegroundColour()==normal_hover", 3),
    control("text_leave_retains_press", "FFToggleButton::FFToggleButton(",
            "m_hoverFlag = false; m_pressFlag = false;", "m_hoverFlag = false;",
            "text.GetForegroundColour()==normal", 3),
    control("text_down_stops_propagation", "FFToggleButton::FFToggleButton(",
            "Bind(wxEVT_LEFT_DOWN, [this](wxMouseEvent& e) { m_pressFlag = true; updateState(); e.Skip(); });",
            "Bind(wxEVT_LEFT_DOWN, [this](wxMouseEvent& e) { m_pressFlag = true; updateState(); });",
            MOUSE_PROPAGATION, 3),
    control("text_selected_press_uses_hover_color", "FFToggleButton::updateState(",
            "SetForegroundColour(m_selectPressColor);", "SetForegroundColour(m_selectHoverColor);",
            "text.GetForegroundColour()==selected_press", 4),
    control("text_toggle_omits_refresh", "FFToggleButton::FFToggleButton(",
            "Bind(wxEVT_TOGGLEBUTTON, [this](wxCommandEvent& e) { updateState(); e.Skip(); });",
            "Bind(wxEVT_TOGGLEBUTTON, [this](wxCommandEvent& e) { e.Skip(); });",
            "text.GetValue() && text.GetForegroundColour()==changed_selected", 5),
    control("bitmap_idle_uses_hover_image", "FFBitmapToggleButton::updateState(",
            "SetBitmap(m_normalBitmap);", "SetBitmap(m_normalHoverBitmap);",
            "!bitmap.GetValue() && bitmap_color(bitmap)==normal", 2),
    control("bitmap_setvalue_omits_refresh", "FFBitmapToggleButton::SetValue(",
            "\n\tupdateState();", "\n\t/* omitted by negative control */",
            "bitmap.IsOk()", 2),
    control("bitmap_selected_press_setter_refreshes_early", "FFBitmapToggleButton::setSelectPressBitmap(",
            "m_selectPressBitmap = bmp;", "m_selectPressBitmap = bmp; updateState();",
            "!bitmap.GetBitmap().IsOk()", 2),
    control("bitmap_enter_omits_hover_flag", "FFBitmapToggleButton::FFBitmapToggleButton(",
            "m_hoverFlag = true;", "m_hoverFlag = false;",
            "bitmap_color(bitmap)==normal_hover", 6),
    control("bitmap_down_omits_press_flag", "FFBitmapToggleButton::FFBitmapToggleButton(",
            "m_pressFlag = true;", "m_pressFlag = false;",
            "bitmap_color(bitmap)==normal_press", 6),
    control("bitmap_release_retains_press", "FFBitmapToggleButton::FFBitmapToggleButton(",
            "Bind(wxEVT_LEFT_UP, [this](wxMouseEvent& e) { m_pressFlag = false;",
            "Bind(wxEVT_LEFT_UP, [this](wxMouseEvent& e) { m_pressFlag = true;",
            "bitmap_color(bitmap)==normal_hover", 6),
    control("bitmap_leave_retains_press", "FFBitmapToggleButton::FFBitmapToggleButton(",
            "m_hoverFlag = false; m_pressFlag = false;", "m_hoverFlag = false;",
            "bitmap_color(bitmap)==normal", 6),
    control("bitmap_selected_hover_uses_idle", "FFBitmapToggleButton::updateState(",
            "SetBitmap(m_selectHoverBitmap);", "SetBitmap(m_selectBitmap);",
            "bitmap_color(bitmap)==selected_hover", 7),
    control("use_configured_selected_press_bitmap", "FFBitmapToggleButton::updateState(",
            "if (m_pressFlag) {\n\t\t\tSetBitmap(m_selectBitmap);",
            "if (m_pressFlag) {\n\t\t\tSetBitmap(m_selectPressBitmap);",
            "bitmap_color(bitmap)==selected", 7, "policy_change"),
    control("bitmap_toggle_omits_refresh", "FFBitmapToggleButton::FFBitmapToggleButton(",
            "Bind(wxEVT_TOGGLEBUTTON, [this](wxCommandEvent& e) { updateState(); e.Skip(); });",
            "Bind(wxEVT_TOGGLEBUTTON, [this](wxCommandEvent& e) { e.Skip(); });",
            "bitmap.GetValue() && bitmap_color(bitmap)==changed_selected", 8),
    control("bitmap_toggle_stops_propagation", "FFBitmapToggleButton::FFBitmapToggleButton(",
            "Bind(wxEVT_TOGGLEBUTTON, [this](wxCommandEvent& e) { updateState(); e.Skip(); });",
            "Bind(wxEVT_TOGGLEBUTTON, [this](wxCommandEvent& e) { updateState(); });",
            COMMAND_PROPAGATION, 8),
]


def mutated_source(original, variant):
    """Alter exactly one anchor within exactly one unmodified source definition.

    The target uses top-level definitions whose opening/closing braces occupy
    unindented lines. Their complete bytes are retained, not reconstructed.
    """
    scope = variant["scope"]
    if original.count(scope) != 1:
        raise RuntimeError("Nonunique source scope: " + variant["name"])
    start = original.index(scope)
    opening = original.index("\n{", start)
    stop = original.index("\n}", opening) + 2
    region = original[start:stop]
    if region.count(variant["before"]) != 1 or variant["before"] == variant["after"]:
        raise RuntimeError("Nonunique or ineffective scoped anchor: " + variant["name"])
    changed = region.replace(variant["before"], variant["after"], 1)
    return original[:start] + changed + original[stop:]
