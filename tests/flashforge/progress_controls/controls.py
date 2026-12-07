"""Exact whole-source controls for original progress state and rendering."""
from __future__ import annotations
import re

CASES = [
    "constructors_preserve_native_identity_height_floor_range_and_font",
    "appearance_setters_and_custom_disable_preserve_existing_contract",
    "negative_progress_reenables_without_changing_value_and_reset_clears_state",
    "vertical_spacing_minimum_size_and_height_boundaries_preserve_layout",
    "original_memory_renderer_handles_zero_partial_full_and_lazy_clamp",
    "custom_disabled_fill_is_independent_of_native_enable_state",
    "vertical_inset_moves_both_fills_and_preserves_outside_margins",
    "rounded_render_inflates_small_nonzero_progress_but_preserves_zero",
    "numeric_text_uses_reserved_right_gutter_and_exact_percentage_raster",
    "disabled_text_uses_original_external_font_and_number_visibility",
    "bound_native_paint_event_executes_original_renderer_without_screen_capture",
    "native_parent_destruction_releases_both_original_progress_controls",
]

GEOMETRY = "bar.GetClientSize()==wxSize(200,40) && floor.GetClientSize()==wxSize(200,14)"
CONSTRUCTOR_FLOOR_RADIUS = "floor.m_miniHeight==14 && close_to(floor.m_radius,14.0/2.4)"
PROGRESS = "bar.m_step==37 && !bar.m_disable"
INSET = "bar.m_verticalSpace==6 && close_to(bar.m_radius,14.0)"
CLAMP = "bar.m_step==100 && close_to(bar.m_proportion,200.0)"
NORMAL_PIXELS = "pixel(image,20,20)==foreground && pixel(image,75,20)==background"
DISABLED_PIXELS = "pixel(image,50,20)==disabled && pixel(image,150,20)==background"
TOP_MARGIN = "pixel(image,50,2)==untouched && pixel(image,150,2)==untouched"
BOTTOM_MARGIN = "pixel(image,50,38)==untouched && pixel(image,150,38)==untouched"
TEXT = "same_region(image,reference,bar_width+1,0,image.GetWidth(),image.GetHeight())"
SMALL_ENABLED = "if (m_proportion < m_radius * 2  && m_proportion != 0) { m_proportion = m_radius * 2; }"
SMALL_DISABLED = "if (m_proportion < m_radius * 2 && m_proportion != 0) { m_proportion = m_radius * 2; }"


def control(name,scope,before,after,assertion,completed,classification="injected_fault"):
    return {"name":name,"source":"ProgressBar.cpp","scope":scope,"before":before,"after":after,
            "expected_assertion":assertion,"completed_cases":completed,"classification":classification}


VARIANTS = [
    control("constructor_uses_wrong_height_floor","ProgressBar::ProgressBar(",
            "m_miniHeight = miniHeight;","m_miniHeight = miniHeight + 2;",GEOMETRY,0),
    control("constructor_ignores_requested_range","ProgressBar::ProgressBar(",
            "m_max = max;","m_max = 100;","bar.m_max==100 && floor.m_max==80",0),
    control("constructor_ignores_number_visibility","ProgressBar::ProgressBar(",
            "m_shownumber = shown;","m_shownumber = false;","!bar.m_shownumber && floor.m_shownumber",0),
    control("foreground_named_setter_updates_fill_instead_of_background","ProgressBar::SetProgressForedColour(",
            "m_progress_background_colour = colour;","m_progress_colour = colour;",
            "bar.m_progress_background_colour==background",1,"policy_change"),
    control("repeated_disable_overwrites_existing_text","ProgressBar::Disable(",
            "if (m_disable) return;","/* repeated disable no longer returns */",
            'bar.m_disable_text=="Paused"',1),
    control("setvalue_omits_progress_update","ProgressBar::SetValue(",
            "SetProgress(step);","(void)step;",PROGRESS,2),
    control("negative_progress_preserves_disabled_mode","ProgressBar::SetProgress(",
            "m_disable = false;","/* custom disabled mode retained */",PROGRESS,2,"policy_change"),
    control("negative_progress_changes_existing_value","ProgressBar::SetProgress(",
            "if (step < 0) return;","/* negative value guard omitted */",PROGRESS,2),
    control("reset_selects_one_instead_of_zero","ProgressBar::Reset(",
            "SetValue(0);","SetValue(1);",'bar.m_step==0 && !bar.m_disable && bar.m_disable_text=="Reset me"',2),
    control("vertical_spacing_accepts_exact_half_height","ProgressBar::SetVerticalSpace(",
            "space * 2 >= m_miniHeight","space * 2 > m_miniHeight",INSET,3),
    control("vertical_spacing_discards_requested_offset","ProgressBar::SetVerticalSpace(",
            "m_verticalSpace = space;","m_verticalSpace = 0;",INSET,3),
    control("vertical_spacing_does_not_reduce_radius","ProgressBar::SetVerticalSpace(",
            "m_radius        = m_miniHeight / 2 - space;","m_radius        = m_miniHeight / 2;",INSET,3),
    control("minimum_size_rejects_exact_height_floor","ProgressBar::SetMinSize(",
            "size.y >= miniHeight","size.y > miniHeight",
            CONSTRUCTOR_FLOOR_RADIUS,0),
    control("minimum_size_changes_current_geometry_instead_of_constraint","ProgressBar::SetMinSize(",
            "wxWindow::SetMinSize({size.x, m_miniHeight});","wxWindow::SetSize({size.x, m_miniHeight});",
            "bar.GetMinSize()==wxSize(80,24) && bar.m_miniHeight==24 && close_to(bar.m_radius,10.0)",3),
    control("renderer_omits_lazy_range_clamp","ProgressBar::doRender(",
            "if (m_step >= m_max) m_step = m_max;","/* range clamp omitted */",CLAMP,4),
    control("normal_fill_uses_background_brush","ProgressBar::doRender(",
            "dc.SetBrush(wxBrush(m_progress_colour));","dc.SetBrush(wxBrush(m_progress_background_colour));",NORMAL_PIXELS,4),
    control("disabled_fill_uses_normal_brush","ProgressBar::doRender(",
            "dc.SetBrush(wxBrush(m_progress_colour_disable));","dc.SetBrush(wxBrush(m_progress_colour));",DISABLED_PIXELS,5),
    control("inset_adds_height_instead_of_removing_margins","ProgressBar::doRender(",
            "size.y -= m_verticalSpace * 2;","size.y += m_verticalSpace * 2;",BOTTOM_MARGIN,6),
    control("background_rectangle_ignores_vertical_offset","ProgressBar::doRender(",
            "dc.DrawRectangle(0, m_verticalSpace, size.x, size.y);","dc.DrawRectangle(0, 0, size.x, size.y);",TOP_MARGIN,6),
    control("normal_fill_rectangle_ignores_vertical_offset","ProgressBar::doRender(",
            "dc.SetBrush(wxBrush(m_progress_colour));\n        if (m_radius == 0) {\n            dc.DrawRectangle(0, m_verticalSpace, m_proportion, size.y);",
            "dc.SetBrush(wxBrush(m_progress_colour));\n        if (m_radius == 0) {\n            dc.DrawRectangle(0, 0, m_proportion, size.y);",TOP_MARGIN,6),
    control("rounded_enabled_fill_omits_minimum_nonzero_width","ProgressBar::doRender(",
            SMALL_ENABLED,"/* minimum visible width omitted */","close_to(bar.m_proportion,20.0)",7),
    control("rounded_enabled_zero_is_inflated","ProgressBar::doRender(",
            SMALL_ENABLED,"if (m_proportion < m_radius * 2) { m_proportion = m_radius * 2; }","close_to(bar.m_proportion,0.0)",7),
    control("rounded_disabled_fill_omits_minimum_nonzero_width","ProgressBar::doRender(",
            SMALL_DISABLED,"/* disabled minimum visible width omitted */","close_to(bar.m_proportion,20.0)",7),
    control("rounded_disabled_zero_is_inflated","ProgressBar::doRender(",
            SMALL_DISABLED,"if (m_proportion < m_radius * 2) { m_proportion = m_radius * 2; }","close_to(bar.m_proportion,0.0)",7),
    control("numeric_gutter_uses_ten_pixel_spacing","ProgressBar::doRender(",
            "size.x  = size.x - textSize.x -  20;","size.x  = size.x - textSize.x -  10;",
            "close_to(bar.m_proportion,double(bar_width)*double(value)/100.0)",8,"policy_change"),
    control("numeric_text_uses_wrong_suffix","ProgressBar::doRender(",
            'dc.DrawText(text + wxString("%"), pt);','dc.DrawText(text + wxString("!"), pt);',TEXT,8),
    control("single_digit_percentage_uses_next_value","ProgressBar::doRender(",
            'if (m_step < 10) {\n                text = wxString::Format("%d", m_step);',
            'if (m_step < 10) {\n                text = wxString::Format("%d", m_step + 1);',TEXT,8),
    control("multiple_digit_percentage_uses_next_value","ProgressBar::doRender(",
            '} else {\n                text = wxString::Format("%d", m_step);',
            '} else {\n                text = wxString::Format("%d", m_step + 1);',TEXT,8),
    control("disabled_text_uses_control_font","ProgressBar::doRender(",
            "dc.SetFont(::Label::Head_12);","dc.SetFont(GetFont());",TEXT,9),
    control("disabled_text_omits_gutter_gap","ProgressBar::doRender(",
            "pt.x = size.x + 10;","pt.x = size.x;",TEXT,9),
    control("native_paint_omits_original_render","ProgressBar::paintEvent(",
            "render(dc);","/* native render call omitted */",CLAMP,10),
]

PROFILES = ("linux_gtk", "full_unvalidated")
GTK_UNEXECUTED_CONTROL = "minimum_size_changes_current_geometry_instead_of_constraint"
GTK_UNEXECUTED_REASON = (
    "wxWindowGTK::Create invokes CreateBase before allocating m_widget. "
    "CreateBase dispatches virtual ProgressBar::SetMinSize. This original control "
    "replaces the constraint setter with SetSize and reaches GTK DoSetSize while "
    "m_widget is absent, violating its wxCHECK_RET native precondition. "
    "A framework failure cannot stand in for the declared later semantic assertion."
)


def select_controls(profile):
    if profile not in PROFILES:
        raise ValueError("Unsupported progress control profile: " + str(profile))
    if profile == "full_unvalidated":
        return list(VARIANTS), []
    pending = [variant for variant in VARIANTS if variant["name"] == GTK_UNEXECUTED_CONTROL]
    if len(pending) != 1:
        raise RuntimeError("The explicit GTK pending control must remain unique")
    unexecuted = [{"name": pending[0]["name"], "status": "UNEXECUTED", "reason": GTK_UNEXECUTED_REASON,
                   "expected_assertion": pending[0]["expected_assertion"],
                   "completed_cases_before_rejection": pending[0]["completed_cases"],
                   "coverage_credit": False, "excluded_from_raw_coverage": False}]
    return [variant for variant in VARIANTS if variant["name"] != GTK_UNEXECUTED_CONTROL], unexecuted


def masked_cpp(source):
    pattern=r'//[^\n]*|/\*[\s\S]*?\*/|"(?:\\.|[^"\\])*"|\x27(?:\\.|[^\x27\\])*\x27'
    return re.sub(pattern,lambda match:"".join("\n" if char=="\n" else " " for char in match.group()),source)


def mutated_source(original,variant):
    if original.count(variant["scope"])!=1:
        raise RuntimeError("Nonunique source scope: "+variant["name"])
    start=original.index(variant["scope"]); masked=masked_cpp(original); opening=masked.index("{",start)
    depth=0; stop=None
    for offset in range(opening,len(masked)):
        depth+=(masked[offset]=="{")-(masked[offset]=="}")
        if depth==0:stop=offset+1;break
    if stop is None:raise RuntimeError("Unbalanced source definition: "+variant["name"])
    region=original[start:stop]
    if region.count(variant["before"])!=1 or variant["before"]==variant["after"]:
        raise RuntimeError("Nonunique or ineffective scoped anchor: "+variant["name"])
    return original[:start]+region.replace(variant["before"],variant["after"],1)+original[stop:]
