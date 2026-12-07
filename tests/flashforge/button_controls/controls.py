"""One-edit complete-source controls with exact public-observation failures."""
from __future__ import annotations

CASES = [
    "constructors_forward_identity_background_and_icon_requests",
    "label_overloads_preserve_text_and_apply_padding_and_minimum_clamps",
    "real_frame_paints_normal_text_empty_rounded_and_borderless_controls",
    "text_mouse_handlers_prioritize_press_clear_on_leave_and_propagate",
    "native_and_soft_enable_preserve_return_values_and_disabled_precedence",
    "uniform_color_setters_replace_all_four_visible_states",
    "border_width_zero_removes_outline_and_explicit_width_changes_pixels",
    "release_queues_command_identity_without_press_even_when_soft_disabled",
    "text_focus_and_erase_handlers_propagate_original_events",
    "icon_handlers_select_real_bitmaps_and_retain_press_on_leave",
    "icon_native_disable_and_focus_handlers_keep_expected_bitmap",
    "native_parent_destruction_releases_all_controls_and_queued_paints",
]

BACKGROUND = "pixel(image,12,12)==state.background"
BORDER = "pixel(image,2,image.GetHeight()/2)==state.border"
FONT = "has_ink(image,state.font)"
ICON = "pixel(image,2,2)==expected && pixel(image,12,12)==expected"
MOUSE = "probe.mouse_count==before+1 && probe.object==&control && probe.type==type && probe.id==control.GetId()"
FOCUS = "probe.focus_count==before+1 && probe.object==&control && probe.type==type && probe.id==control.GetId()"


def control(name,scope,before,after,assertion,completed,classification="injected_fault"):
    return {"name":name,"source":"FFButton.cpp","scope":scope,"before":before,"after":after,
            "expected_assertion":assertion,"completed_cases":completed,"classification":classification}


VARIANTS = [
    control("icon_constructor_requests_wrong_hover_asset","FFPushButton::FFPushButton(",
            "create_scaled_bitmap(hoverIcon.ToStdString(), this, iconSize)",
            "create_scaled_bitmap(normalIcon.ToStdString(), this, iconSize)",
            "call.name==names[i] && call.window==&icon && call.pixels==14",0),
    control("simple_label_omits_base_label","FFButton::SetLabel(const wxString & label)",
            "wxWindow::SetLabel(label);","/* base label omitted by control */",
            "text.GetId()==1001 && icon.GetId()==1004 && text.GetLabel()==unicode && icon.GetLabel().empty()",0),
    control("minimum_label_ignores_width_clamp","FFButton::SetLabel(const wxString& label, int minWidth, int minHeight)",
            "std::max(textSize.GetWidth() + FromDIP(32), minWidth)","textSize.GetWidth() + FromDIP(32)",
            "text.GetMinSize()==wxSize(500,120)",1),
    control("explicit_padding_omits_second_horizontal_side","FFButton::SetLabel(const wxString& label, int minWidth, int paddingX, int minHeight, int paddingY)",
            "paddingX * 2","paddingX",
            "text.GetMinSize()==extent+wxSize(26,14)",1),
    control("normal_font_setter_omits_assignment","FFButton::SetFontColor(",
            "m_fontColor = color;","(void)color;",FONT,2),
    control("normal_border_setter_omits_assignment","FFButton::SetBorderColor(",
            "m_borderColor = color;","(void)color;",BORDER,2),
    control("normal_background_setter_omits_assignment","FFButton::SetBGColor(",
            "m_bgColor = color;","(void)color;",BACKGROUND,2),
    control("hover_font_setter_copies_normal","FFButton::SetFontHoverColor(",
            "m_fontHoverColor = color;","m_fontHoverColor = m_fontColor;",FONT,3),
    control("hover_border_setter_copies_normal","FFButton::SetBorderHoverColor(",
            "m_borderHoverColor = color;","m_borderHoverColor = m_borderColor;",BORDER,3),
    control("hover_background_setter_copies_normal","FFButton::SetBGHoverColor(",
            "m_bgHoverColor = color;","m_bgHoverColor = m_bgColor;",BACKGROUND,3),
    control("text_press_does_not_set_flag","FFButton::FFButton(",
            "m_pressFlag = true;","m_pressFlag = false;",BACKGROUND,3),
    control("text_leave_retains_press","FFButton::FFButton(",
            "m_hoverFlag = false; m_pressFlag = false;","m_hoverFlag = false;",BACKGROUND,3),
    control("text_press_stops_parent_propagation","FFButton::FFButton(",
            "Bind(wxEVT_LEFT_DOWN, [this](wxMouseEvent& e) { m_pressFlag = true; Refresh(); e.Skip(); });",
            "Bind(wxEVT_LEFT_DOWN, [this](wxMouseEvent& e) { m_pressFlag = true; Refresh(); });",MOUSE,3),
    control("pressed_font_setter_copies_normal","FFButton::SetFontPressColor(",
            "m_fontPressColor = color;","m_fontPressColor = m_fontColor;",FONT,3),
    control("pressed_border_setter_copies_normal","FFButton::SetBorderPressColor(",
            "m_borderPressColor = color;","m_borderPressColor = m_borderColor;",BORDER,3),
    control("pressed_background_setter_copies_normal","FFButton::SetBGPressColor(",
            "m_bgPressColor = color;","m_bgPressColor = m_bgColor;",BACKGROUND,3),
    control("soft_enable_flag_ignored","FFButton::SetEnable(",
            "m_enable = enable;","(void)enable;",BACKGROUND,4),
    control("disabled_font_setter_copies_normal","FFButton::SetFontDisableColor(",
            "m_fontDisableColor = color;","m_fontDisableColor = m_fontColor;",FONT,4),
    control("disabled_border_setter_copies_normal","FFButton::SetBorderDisableColor(",
            "m_borderDisableColor = color;","m_borderDisableColor = m_borderColor;",BORDER,4),
    control("disabled_background_setter_copies_normal","FFButton::SetBGDisableColor(",
            "m_bgDisableColor = color;","m_bgDisableColor = m_bgColor;",BACKGROUND,4),
    control("uniform_font_omits_disabled_state","FFButton::SetFontUniformColor(",
            "m_fontDisableColor = color;","/* disabled font omitted by control */",FONT,5),
    control("uniform_border_omits_hover_state","FFButton::SetBorderUniformColor(",
            "m_borderHoverColor = color;","/* hover border omitted by control */",BORDER,5),
    control("uniform_background_omits_pressed_state","FFButton::SetBGUniformColor(",
            "m_bgPressColor = color;","/* pressed background omitted by control */",BACKGROUND,5),
    control("border_width_zero_ignored","FFButton::SetBorderWidth(",
            "m_borderWidth = width;","if (width != 0) m_borderWidth = width;",
            "pixel(no_border,2,no_border.GetHeight()/2)==normal.background",6),
    control("queued_click_omitted","FFButton::sendEvent(",
            "wxPostEvent(this, event);","/* queued command omitted by control */",
            "until([&]{return probe->commands==commands_before+1;})",7),
    control("queued_click_made_synchronous","FFButton::sendEvent(",
            "wxPostEvent(this, event);","GetEventHandler()->ProcessEvent(event);",
            "probe->commands==commands_before",7),
    control("queued_click_has_wrong_id","FFButton::sendEvent(",
            "event.SetId(GetId());","event.SetId(GetId() + 1);",
            "probe->command_object==&text && probe->command_id==text.GetId()",7),
    control("suppress_release_while_soft_disabled","FFButton::sendEvent(",
            "wxPostEvent(this, event);","if (IsEnabled() && m_enable) wxPostEvent(this, event);",
            "until([&]{return probe->commands==soft_before+1;})",7,"policy_change"),
    control("text_focus_stops_parent_propagation","FFButton::FFButton(",
            "Bind(wxEVT_SET_FOCUS, [this](wxFocusEvent &e) { Refresh(); e.Skip(); });",
            "Bind(wxEVT_SET_FOCUS, [this](wxFocusEvent &e) { Refresh(); });",FOCUS,8),
    control("icon_press_paints_hover_bitmap","FFPushButton::OnPaint(",
            "dc.DrawBitmap(m_pressBitmap, 0, 0, true);","dc.DrawBitmap(m_hoverBitmap, 0, 0, true);",ICON,9),
    control("clear_icon_press_on_leave","FFPushButton::FFPushButton(",
            "Bind(wxEVT_LEAVE_WINDOW, &FFPushButton::OnMouseLeave, this);",
            "Bind(wxEVT_LEAVE_WINDOW, [this](wxMouseEvent& e) { OnMouseRelease(e); OnMouseLeave(e); });",ICON,9,"policy_change"),
    control("icon_disabled_paints_normal_bitmap","FFPushButton::OnPaint(",
            "dc.DrawBitmap(m_disableBitmap, 0, 0, true);","dc.DrawBitmap(m_normalBitmap, 0, 0, true);",ICON,10),
    control("icon_focus_stops_parent_propagation","FFPushButton::FFPushButton(",
            "Bind(wxEVT_SET_FOCUS, &FFPushButton::OnSetFocus, this);",
            "Bind(wxEVT_SET_FOCUS, [this](wxFocusEvent& e) { OnSetFocus(e); e.Skip(false); });",FOCUS,10),
]


PROFILE_NAMES = ("linux-text-subset", "full")
GTK_ICON_LIMIT = (
    "The recorded wxGTK native wxButton backend does not dispatch an ordinary "
    "wxEVT_PAINT to FFPushButton. Its icon bitmap scenarios remain unexecuted; "
    "no direct OnPaint call or synthetic paint event substitutes for them."
)


def profile_contract(name):
    """Select execution without removing any original case, control or source."""
    if name == "full":
        return {"name": name, "cases": list(CASES), "variants": list(VARIANTS),
                "pending_scenarios": [], "pending_controls": []}
    if name != "linux-text-subset":
        raise ValueError("Unknown button execution profile: " + str(name))
    pending_scenarios = [{"name": value, "status": "UNEXECUTED", "coverage_credit": False,
                          "excluded_from_source_or_branch_denominator": False, "reason": GTK_ICON_LIMIT}
                         for value in CASES[9:11]]
    pending_controls = [{"name": value["name"], "status": "UNEXECUTED", "coverage_credit": False,
                         "classification": value["classification"], "expected_assertion": value["expected_assertion"],
                         "full_fixture_completed_cases_before_rejection": value["completed_cases"],
                         "excluded_from_source_or_branch_denominator": False, "reason": GTK_ICON_LIMIT}
                        for value in VARIANTS[29:]]
    return {"name": name, "cases": list(CASES[:9]) + list(CASES[-1:]), "variants": list(VARIANTS[:29]),
            "pending_scenarios": pending_scenarios, "pending_controls": pending_controls}


def mutated_source(original,variant):
    """Edit one unique anchor within one complete, retained original definition."""
    if original.count(variant["scope"])!=1:
        raise RuntimeError("Nonunique source scope: "+variant["name"])
    start=original.index(variant["scope"])
    opening=original.index("\n{",start)
    stop=original.index("\n}",opening)+2
    region=original[start:stop]
    if region.count(variant["before"])!=1 or variant["before"]==variant["after"]:
        raise RuntimeError("Nonunique or ineffective scoped anchor: "+variant["name"])
    return original[:start]+region.replace(variant["before"],variant["after"],1)+original[stop:]
