"""Exact full-source semantic controls for the selected original StaticBox profile."""
from __future__ import annotations
from inventory import mask_noncode, close_brace

PROFILE = "linux-wxgtk3.2.4-cairo-v2"
PROFILE_LINE = "PROFILE static_box linux-wxgtk3.2.4-cairo-v2 ndebug=1 scale=1"
CASES = [
    "native_constructors_and_parent_initialization",
    "parent_fallback_primary_and_integer_channel_mean",
    "empty_normal_replace_and_borderless_flat_pixels",
    "native_square_rounded_and_border_width_pixels",
    "exact_gradient_remainders_and_positive_size_boundaries",
    "bound_hover_press_focus_and_release_transitions",
    "native_enable_and_explicit_custom_notification_characterization",
    "known_dark_map_and_observed_global_restoration",
    "native_lifetime_and_global_restoration",
]
ASSERTIONS_BY_CASE = [9, 8, 32, 40, 36, 64, 38, 28, 9]
CAPTURES_BY_CASE = [0, 0, 4, 4, 4, 7, 4, 3, 0]
REFERENCES_BY_CASE = [0, 0, 0, 0, 3, 0, 0, 0, 0]
REFERENCE_SPECS = [
    {"capture_role": "gradient_mixed_channels", "size": [79, 7], "start": [10, 220, 70], "stop": [199, 31, 74]},
    {"capture_role": "gradient_reversed", "size": [79, 7], "start": [199, 31, 74], "stop": [10, 220, 70]},
    {"capture_role": "gradient_one_pixel", "size": [1, 1], "start": [199, 31, 74], "stop": [10, 220, 70]},
]
REFERENCE_BACKGROUND = [235, 239, 243]
ADMISSION_CHECKPOINTS = ["after_app_init", "before_default_constructor", "before_two_phase_create", "before_parent_constructor"]


def variant(name, unit, scope, before, after, prefix, assertion):
    return {"name": name, "unit": unit, "scope": scope, "before": before, "after": after,
            "completed_cases": prefix, "expected_assertion": assertion,
            "classification": "exact_original_source_semantic_fault", "instrumented": False}


VARIANTS = [
    variant("null_parent_black", "StaticBox.cpp", "wxColor StaticBox::GetParentBackgroundColor(",
        "return *wxWHITE;", "return *wxBLACK;", 0, "StaticBox::GetParentBackgroundColor(nullptr)==white"),
    variant("native_parent_black", "StaticBox.cpp", "wxColor StaticBox::GetParentBackgroundColor(",
        "return parent->GetBackgroundColour();", "return *wxBLACK;", 0,
        "control.GetBackgroundColour()==host_color && parent_box->GetBackgroundColour()==host_color"),
    variant("single_primary_ignored", "StaticBox.cpp", "wxColor StaticBox::GetParentBackgroundColor(",
        "box->background_color.count() > 0", "box->background_color.count() > 1", 1,
        "StaticBox::GetParentBackgroundColor(parent_box)==first"),
    variant("red_average_divisor_three", "StaticBox.cpp", "wxColor StaticBox::GetParentBackgroundColor(",
        "(s.Red() + e.Red()) / 2", "(s.Red() + e.Red()) / 3", 1,
        "StaticBox::GetParentBackgroundColor(parent_box)==mean"),
    variant("green_average_wrong_channel", "StaticBox.cpp", "wxColor StaticBox::GetParentBackgroundColor(",
        "(s.Green() + e.Green()) / 2", "(s.Green() + e.Red()) / 2", 1,
        "StaticBox::GetParentBackgroundColor(parent_box)==mean"),
    variant("blue_average_rounds_up", "StaticBox.cpp", "wxColor StaticBox::GetParentBackgroundColor(",
        "(s.Blue() + e.Blue()) / 2", "(s.Blue() + e.Blue() + 1) / 2", 1,
        "StaticBox::GetParentBackgroundColor(parent_box)==mean"),
    variant("background_normal_replace_omitted", "StaticBox.cpp", "void StaticBox::SetBackgroundColorNormal(",
        "background_color.setColorForStates(color, 0);", "(void)color;", 1,
        "StaticBox::GetParentBackgroundColor(parent_box)==second"),
    variant("borderless_creation_keeps_border", "StaticBox.cpp", "bool StaticBox::Create(",
        "border_width = 0;", "border_width = 1;", 2, "uniform(borderless.image,fill_b)"),
    variant("border_width_forced_one", "StaticBox.cpp", "void StaticBox::SetBorderWidth(",
        "border_width = width;", "border_width = 1;", 3, "point_is(rectangle.image,1,32,border)"),
    variant("corner_radius_forced_square", "StaticBox.cpp", "void StaticBox::SetCornerRadius(",
        "this->radius = radius;", "this->radius = 0;", 3, "point_is(rounded.image,0,0,host_color)"),
    variant("border_normal_replace_omitted", "StaticBox.cpp", "void StaticBox::SetBorderColorNormal(",
        "border_color.setColorForStates(color, 0);", "(void)color;", 3, "point_is(rounded_wide.image,2,32,border_next)"),
    variant("gradient_red_increment_reversed", "StaticBox.cpp", "void StaticBox::doRender(",
        "lr += dr;", "lr -= dr;", 4, "gradient(ascending.image,gradient_start,gradient_stop,host_color)"),
    variant("gradient_positive_threshold_strict", "StaticBox.cpp", "void StaticBox::doRender(",
        "while (lr >= size.y)", "while (lr > size.y)", 4, "gradient(ascending.image,gradient_start,gradient_stop,host_color)"),
    variant("gradient_negative_threshold_strict", "StaticBox.cpp", "void StaticBox::doRender(",
        "while (lg <= -size.y)", "while (lg < -size.y)", 4, "gradient(ascending.image,gradient_start,gradient_stop,host_color)"),
    variant("gradient_red_only_one_increment", "StaticBox.cpp", "void StaticBox::doRender(",
        "while (lr >= size.y)", "if (lr >= size.y)", 4, "gradient(ascending.image,gradient_start,gradient_stop,host_color)"),
    variant("gradient_final_row_omitted", "StaticBox.cpp", "void StaticBox::doRender(",
        "y < size.y;", "y < size.y - 1;", 4, "gradient(ascending.image,gradient_start,gradient_stop,host_color)"),
    variant("state_positive_edge_clears", "StateHandler.cpp", "void StateHandler::changed(wxEvent &event)",
        "states_ |= 1 << i;", "states_ &= ~(1 << i);", 5, "uniform(state_hover.image,hover)"),
    variant("state_negative_edge_sets", "StateHandler.cpp", "void StateHandler::changed(wxEvent &event)",
        "states_ &= ~(1 << i);", "states_ |= 1 << i;", 5, "uniform(state_normal.image,normal)"),
    variant("state_color_existing_entry_not_replaced", "StateColor.cpp", "bool StateColor::setColorForStates(",
        "colors_[i] = color;", "(void)color;", 1, "StaticBox::GetParentBackgroundColor(parent_box)==second"),
]

FAILED_CASE_CAPTURES = {
    "borderless_creation_keeps_border": 4,
    "border_width_forced_one": 1,
    "corner_radius_forced_square": 2,
    "border_normal_replace_omitted": 3,
    "gradient_red_increment_reversed": 1,
    "gradient_positive_threshold_strict": 1,
    "gradient_negative_threshold_strict": 1,
    "gradient_red_only_one_increment": 1,
    "gradient_final_row_omitted": 1,
    "state_positive_edge_clears": 2,
    "state_negative_edge_sets": 1,
}
for item in VARIANTS:
    item["expected_capture_count"] = sum(CAPTURES_BY_CASE[:item["completed_cases"]]) + FAILED_CASE_CAPTURES.get(item["name"], 0)
    item["expected_reference_count"] = sum(REFERENCES_BY_CASE[:item["completed_cases"]]) + (1 if item["name"].startswith("gradient_") else 0)


def mutated_source(original, control):
    if original.count(control["scope"]) != 1:
        raise ValueError("Control function scope is not unique: " + control["name"])
    start = original.index(control["scope"])
    masked = mask_noncode(original)
    opening = masked.index("{", start)
    end = close_brace(masked, opening)
    body = original[start:end]
    if body.count(control["before"]) != 1:
        raise ValueError("Control replacement is not unique in its original body: " + control["name"])
    changed = body.replace(control["before"], control["after"], 1)
    return original[:start] + changed + original[end:]
