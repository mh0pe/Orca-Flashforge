"""Complete-source semantic controls with precise public-observation oracles."""
from __future__ import annotations
import re

CASES = [
    "constructors_preserve_native_identity_geometry_background_and_asset_requests",
    "checkbox_setvalue_updates_all_four_public_bitmap_states",
    "checkbox_disabled_bitmap_tracks_value_and_native_enable_state",
    "checkbox_toggle_refreshes_actual_native_value_and_propagates_opposed_payload",
    "checkbox_rescale_visits_every_asset_refreshes_bitmaps_and_retains_minimum",
    "radiobox_value_refresh_and_inline_enable_wrappers_preserve_native_behavior",
    "radiobox_rescale_refreshes_both_assets_and_preserves_minimum",
    "radiobox_unbound_toggle_propagates_without_refreshing_stored_bitmap",
    "shown_native_radiobutton_paints_false_normal_and_consumes_leave",
    "radiobutton_paints_all_value_hover_states_and_consumes_mouse_events",
    "radiobutton_inline_enable_wrappers_preserve_value_and_selected_paint",
    "native_parent_destruction_releases_all_three_choice_controls",
]

BITMAP_COLOR = "pixel(image,0,0)==expected && pixel(image,pixels-1,pixels-1)==expected"
BITMAP_SIZE = "bitmap.IsOk() && bitmap.GetSize()==wxSize(pixels,pixels)"
PAINT = "pixel(image,2,2)==expected && pixel(image,14,14)==expected"
TOGGLE = "probe.toggles==before+1 && probe.object==&control && probe.id==control.GetId() && probe.payload==payload"
RESCALE = "rescales.size()==before+names.size()"


def control(name,source,scope,before,after,assertion,completed,classification="injected_fault"):
    return {"name":name,"source":source,"scope":scope,"before":before,"after":after,
            "expected_assertion":assertion,"completed_cases":completed,"classification":classification}


VARIANTS = [
    control("checkbox_constructor_uses_wrong_on_asset","FFCheckBox.cpp","FFCheckBox::FFCheckBox(",
            'm_on(this, "ff_check_on", 16)','m_on(this, "ff_check_off", 16)',
            "record.name==all_names[i] && record.owner==expected_owner && record.requested_pixels==(i>=6 && i<8 ? 18 : 16)",0),
    control("checkbox_inherits_parent_background","FFCheckBox.cpp","FFCheckBox::FFCheckBox(",
            "SetBackgroundColour(*wxWHITE);","SetBackgroundColour(parent->GetBackgroundColour());",
            "check.GetBackgroundColour()==*wxWHITE",0,"policy_change"),
    control("checkbox_uses_wrong_minimum_size","FFCheckBox.cpp","FFCheckBox::FFCheckBox(",
            "SetMinSize(m_on.GetBmpSize());","SetMinSize(wxSize(1,1));",
            "check.GetSize()==wxSize(16,16) && check.GetMinSize()==wxSize(16,16)",0),
    control("checkbox_setvalue_omits_native_update","FFCheckBox.cpp","FFCheckBox::SetValue(",
            "wxBitmapToggleButton::SetValue(value);","(void)value;","check.GetValue()",1),
    control("checkbox_label_bitmap_inverts_value","FFCheckBox.cpp","FFCheckBox::update(",
            "SetBitmapLabel((GetValue() ? m_on : m_off).bmp());","SetBitmapLabel((GetValue() ? m_off : m_on).bmp());",BITMAP_COLOR,1),
    control("checkbox_disabled_bitmap_always_off","FFCheckBox.cpp","FFCheckBox::update(",
            "SetBitmapDisabled((GetValue() ? m_on : m_off).bmp());","SetBitmapDisabled(m_off.bmp());",BITMAP_COLOR,1),
    control("checkbox_pressed_bitmap_uses_hover_asset","FFCheckBox.cpp","FFCheckBox::update(",
            "SetBitmapPressed((GetValue() ? m_on_pressed : m_off_pressed).bmp());","SetBitmapPressed((GetValue() ? m_on_focused : m_off_focused).bmp());",BITMAP_COLOR,1),
    control("checkbox_current_bitmap_always_off","FFCheckBox.cpp","FFCheckBox::update(",
            "SetBitmapCurrent((GetValue() ? m_on_focused : m_off_focused).bmp());","SetBitmapCurrent(m_off_focused.bmp());",BITMAP_COLOR,1),
    control("checkbox_toggle_omits_refresh","FFCheckBox.cpp","FFCheckBox::FFCheckBox(",
            "Bind(wxEVT_TOGGLEBUTTON, [this](auto& e) { update(); e.Skip(); });",
            "Bind(wxEVT_TOGGLEBUTTON, [this](auto& e) { e.Skip(); });",BITMAP_COLOR,3),
    control("checkbox_toggle_stops_propagation","FFCheckBox.cpp","FFCheckBox::FFCheckBox(",
            "Bind(wxEVT_TOGGLEBUTTON, [this](auto& e) { update(); e.Skip(); });",
            "Bind(wxEVT_TOGGLEBUTTON, [this](auto& e) { update(); });",TOGGLE,3),
    control("checkbox_rescale_omits_pressed_asset","FFCheckBox.cpp","FFCheckBox::Rescale(",
            "m_on_pressed.msw_rescale();","/* asset omitted by control */",RESCALE,4),
    control("checkbox_rescale_omits_bitmap_refresh","FFCheckBox.cpp","FFCheckBox::Rescale(",
            "update();","/* bitmap refresh omitted by control */",BITMAP_SIZE,4),
    control("radiobox_getvalue_inverts_native_value","RadioBox.cpp","RadioBox::GetValue(",
            "return wxBitmapToggleButton::GetValue();","return !wxBitmapToggleButton::GetValue();",
            "!check.GetValue() && !radio.GetValue() && !button.GetValue()",0),
    control("radiobox_setvalue_omits_native_update","RadioBox.cpp","RadioBox::SetValue(",
            "wxBitmapToggleButton::SetValue(value);","(void)value;","radio.GetValue()",5),
    control("radiobox_refresh_always_uses_off_asset","RadioBox.cpp","RadioBox::update(",
            "SetBitmap((GetValue() ? m_on : m_off).bmp());","SetBitmap(m_off.bmp());",BITMAP_COLOR,5),
    control("radiobox_rescale_omits_off_asset","RadioBox.cpp","RadioBox::Rescale(",
            "m_off.msw_rescale();","/* asset omitted by control */",RESCALE,6),
    control("radiobox_rescale_omits_bitmap_refresh","RadioBox.cpp","RadioBox::Rescale(",
            "update();","/* bitmap refresh omitted by control */",BITMAP_SIZE,6),
    control("radiobox_refreshes_on_toggle_command","RadioBox.cpp","RadioBox::RadioBox(",
            "// Bind(wxEVT_TOGGLEBUTTON, [this](auto& e) { update(); e.Skip(); });",
            "Bind(wxEVT_TOGGLEBUTTON, [this](auto& e) { update(); e.Skip(); });",BITMAP_COLOR,7,"policy_change"),
    control("radiobutton_getvalue_inverts_native_value","RadioBox.cpp","RadioButton::GetValue(",
            "return wxBitmapToggleButton::GetValue();","return !wxBitmapToggleButton::GetValue();",
            "!check.GetValue() && !radio.GetValue() && !button.GetValue()",0),
    control("radiobutton_setvalue_omits_native_update","RadioBox.cpp","RadioButton::SetValue(",
            "wxBitmapToggleButton::SetValue(value);","(void)value;","button.GetValue()",9),
    control("radiobutton_enter_retains_normal_mode","RadioBox.cpp","RadioButton::OnMouseEnter(",
            "m_mode = PaintMode::Hover;","m_mode = PaintMode::Normal;",PAINT,9),
    control("radiobutton_leave_retains_hover_mode","RadioBox.cpp","RadioButton::OnMouseLeave(",
            "m_mode = PaintMode::Normal;","m_mode = PaintMode::Hover;",PAINT,8),
    control("radiobutton_normal_false_uses_hover_asset","RadioBox.cpp","RadioButton::paintEvent(",
            "dc.DrawBitmap(m_off_normal.bmp(), 0, 0);","dc.DrawBitmap(m_off_hover.bmp(), 0, 0);",PAINT,8),
    control("radiobutton_hover_true_uses_false_asset","RadioBox.cpp","RadioButton::paintEvent(",
            "dc.DrawBitmap(m_on_hover.bmp(), 0, 0);","dc.DrawBitmap(m_off_hover.bmp(), 0, 0);",PAINT,9),
    control("radiobutton_hover_false_uses_true_asset","RadioBox.cpp","RadioButton::paintEvent(",
            "dc.DrawBitmap(m_off_hover.bmp(), 0, 0);","dc.DrawBitmap(m_on_hover.bmp(), 0, 0);",PAINT,9),
    control("radiobutton_enter_propagates_to_parent","RadioBox.cpp","RadioButton::OnMouseEnter(",
            "Refresh();","Refresh(); event.Skip();","probe.mice==before",9,"policy_change"),
    control("radiobutton_enter_binding_omitted","RadioBox.cpp","RadioButton::connectEvent(",
            "Bind(wxEVT_ENTER_WINDOW, &RadioButton::OnMouseEnter, this);","/* enter binding omitted by control */","probe.mice==before",9),
]


def masked_cpp(source):
    # Preserve offsets while excluding braces inside comments and string literals.
    pattern=r'//[^\n]*|/\*[\s\S]*?\*/|"(?:\\.|[^"\\])*"|\x27(?:\\.|[^\x27\\])*\x27'
    return re.sub(pattern,lambda m:"".join("\n" if c=="\n" else " " for c in m.group()),source)


def execution_profile(name):
    """Select observable scenarios without excluding any production obligation."""
    if name == "full":
        return {"name": name, "cases": CASES, "controls": VARIANTS,
                "pending_cases": [], "pending_controls": []}
    if name == "linux-native-bitmap-subset":
        return {"name": name, "cases": [*CASES[:8], CASES[-1]],
                "controls": [item for item in VARIANTS if item["completed_cases"] < 8],
                "pending_cases": CASES[8:11],
                "pending_controls": [item for item in VARIANTS if item["completed_cases"] >= 8]}
    raise ValueError("Unknown choice test profile: " + name)


def mutated_source(original,variant):
    if original.count(variant["scope"])!=1:
        raise RuntimeError("Nonunique source scope: "+variant["name"])
    start=original.index(variant["scope"]); masked=masked_cpp(original); opening=masked.index("{",start)
    depth=0; stop=None
    for i in range(opening,len(masked)):
        depth+=(masked[i]=="{")-(masked[i]=="}")
        if depth==0:stop=i+1;break
    if stop is None:raise RuntimeError("Unbalanced source definition: "+variant["name"])
    region=original[start:stop]
    if region.count(variant["before"])!=1 or variant["before"]==variant["after"]:
        raise RuntimeError("Nonunique or ineffective scoped anchor: "+variant["name"])
    return original[:start]+region.replace(variant["before"],variant["after"],1)+original[stop:]
