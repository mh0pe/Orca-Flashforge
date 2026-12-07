"""Complete-source one-edit controls and the fixed native scenario contract."""
from __future__ import annotations

CASES = [
    "constructor_timer_and_public_empty_label_establish_initialized_state",
    "exact_measured_text_width_fits_and_native_timer_preserves_pause",
    "native_resize_and_timer_scroll_two_pixels_with_a_second_text_copy",
    "strict_wrap_boundary_holds_phase_then_resets_on_the_next_tick",
    "wider_native_resize_resets_scroll_and_centers_the_original_text",
    "public_short_label_replaces_text_and_resets_a_scrolled_offset",
    "empty_label_clears_native_paint_and_remains_paused",
    "native_paint_preserves_hover_press_and_both_disabled_priorities",
    "a_still_wide_replacement_label_preserves_the_existing_scroll_offset",
    "native_destruction_removes_the_running_timer_and_pending_widget",
]
ASSERTIONS_BY_CASE = [18, 57, 40, 56, 25, 32, 26, 105, 43, 4]
PROFILE = "linux-native-timer"
PROFILE_LINE = "PROFILE scroll_controls selection=linux-native-timer selected_cases=10 constructor_before_SetLabel=UNEXECUTED"
PATTERN = "matches_pattern(actual.image,reference.image,content_width,offset,scrolling)"
INK = "ink_count(image.image,color)>=12"
PAUSED = "identical(paused.image,reference.image)"
REPAINT = "until([&]{return *paints>paint_before;})"


def control(name, scope, before, after, assertion, completed):
    return {"name": name, "source": "FFScrollButton.cpp", "scope": scope,
            "before": before, "after": after, "expected_assertion": assertion,
            "completed_cases": completed, "classification": "injected_fault"}


VARIANTS = [
    control("constructor_timer_interval_changed", "FFScrollButton::FFScrollButton(",
            "m_timer->Start(25);", "m_timer->Start(10);",
            "p->deliveries==1 && p->timer!=nullptr && p->bad_identity==0", 0),
    control("constructor_timer_never_started", "FFScrollButton::FFScrollButton(",
            "m_timer->Start(25);", "/* real timer start omitted by control */",
            "until([&]{return p->deliveries>0;})", 0),
    control("label_does_not_reach_public_base_label", "FFScrollButton::SetLabel(",
            "FFButton::SetLabel(label);", "/* base label call omitted by control */",
            "control.GetLabel().empty() && control.GetParent()==&host && host.GetParent()==owner.frame.get() && control.GetId()==1101", 0),
    control("internal_label_assignment_omitted", "FFScrollButton::SetLabel(",
            "m_text = label;", "/* internal label omitted by control */", INK, 1),
    control("internal_label_is_duplicated", "FFScrollButton::SetLabel(",
            "m_text = label;", "m_text = label + label;", PAUSED, 1),
    control("timer_ignores_paused_state", "FFScrollButton::OnTimer(",
            "if (!m_should_scroll)", "if (false)", PATTERN, 2),
    control("timer_scrolls_right", "FFScrollButton::OnTimer(",
            "m_offset -= m_speed;", "m_offset += m_speed;", PATTERN, 2),
    control("timer_scrolls_three_pixels", "FFScrollButton::OnTimer(",
            "m_offset -= m_speed;", "m_offset -= m_speed + 1;", PATTERN, 2),
    control("timer_does_not_advance", "FFScrollButton::OnTimer(",
            "m_offset -= m_speed;", "(void)m_speed;", PATTERN, 2),
    control("timer_omits_native_refresh", "FFScrollButton::OnTimer(",
            "Refresh();", "/* timer refresh omitted by control */", REPAINT, 2),
    control("wrap_resets_at_equality", "FFScrollButton::OnTimer(",
            "m_offset < -GetTextWidth() - m_extra_offset", "m_offset <= -GetTextWidth() - m_extra_offset", PATTERN, 3),
    control("wrap_omits_twenty_pixel_gap", "FFScrollButton::OnTimer(",
            "m_offset < -GetTextWidth() - m_extra_offset", "m_offset < -GetTextWidth()", PATTERN, 3),
    control("wrap_resets_to_gap_instead_of_zero", "FFScrollButton::OnTimer(",
            "m_offset = 0;", "m_offset = m_extra_offset;", PATTERN, 3),
    control("text_never_enters_scroll_mode", "FFScrollButton::CheckIfScrollNeeded(",
            "m_should_scroll = (textWidth > panelWidth);", "m_should_scroll = false;", REPAINT, 2),
    control("equal_width_incorrectly_scrolls", "FFScrollButton::CheckIfScrollNeeded(",
            "textWidth > panelWidth", "textWidth >= panelWidth", PAUSED, 1),
    control("fit_uses_panel_height", "FFScrollButton::CheckIfScrollNeeded(",
            "GetClientSize().GetWidth()", "GetClientSize().GetHeight()", PAUSED, 1),
    control("fit_resets_offset_to_two", "FFScrollButton::CheckIfScrollNeeded(",
            "m_offset = 0;", "m_offset = 2;", PATTERN, 2),
    control("wide_label_always_resets_existing_offset", "FFScrollButton::CheckIfScrollNeeded(",
            "if (!m_should_scroll)", "if (true)", PATTERN, 8),
    control("resize_omits_fit_recalculation", "FFScrollButton::OnSize(",
            "CheckIfScrollNeeded();", "/* resize fit check omitted by control */", REPAINT, 2),
    control("text_width_is_one_pixel_too_wide", "FFScrollButton::GetTextWidth(",
            "return dc.GetTextExtent(m_text).GetWidth();", "return dc.GetTextExtent(m_text).GetWidth() + 1;", PAUSED, 1),
    control("first_scrolling_copy_omitted", "FFScrollButton::OnPaint(",
            "dc.DrawText(m_text, wxPoint(m_offset, y));", "/* first copy omitted by control */", PATTERN, 2),
    control("second_scrolling_copy_omitted", "FFScrollButton::OnPaint(",
            "dc.DrawText(m_text, wxPoint(textWidth + m_offset + m_extra_offset, y));", "/* second copy omitted by control */", PATTERN, 2),
    control("first_scrolling_copy_stays_at_zero", "FFScrollButton::OnPaint(",
            "wxPoint(m_offset, y)", "wxPoint(0, y)", PATTERN, 2),
    control("painted_second_copy_omits_gap", "FFScrollButton::OnPaint(",
            "textWidth + m_offset + m_extra_offset", "textWidth + m_offset", PATTERN, 2),
    control("paint_always_uses_static_layout", "FFScrollButton::OnPaint(",
            "if (m_should_scroll)", "if (false)", PATTERN, 2),
    control("paint_propagates_to_base_renderer", "FFScrollButton::OnPaint(",
            "//event.Skip();", "event.Skip();", PATTERN, 2),
    control("fitting_text_is_not_centered", "FFScrollButton::OnPaint(",
            "(size.GetWidth() - textSize.x) / 2", "0", PATTERN, 4),
    control("normal_text_uses_hover_color", "FFScrollButton::OnPaint(",
            "dc.SetTextForeground(m_fontColor);", "dc.SetTextForeground(m_fontHoverColor);", INK, 1),
    control("hover_text_uses_normal_color", "FFScrollButton::OnPaint(",
            "dc.SetTextForeground(m_fontHoverColor);", "dc.SetTextForeground(m_fontColor);", INK, 7),
    control("pressed_text_uses_hover_color", "FFScrollButton::OnPaint(",
            "dc.SetTextForeground(m_fontPressColor);", "dc.SetTextForeground(m_fontHoverColor);", INK, 7),
    control("disabled_text_uses_normal_color", "FFScrollButton::OnPaint(",
            "dc.SetTextForeground(m_fontDisableColor);", "dc.SetTextForeground(m_fontColor);", INK, 7),
    control("soft_disabled_text_ignores_visual_enable_flag", "FFScrollButton::OnPaint(",
            "!IsEnabled() || !m_enable", "!IsEnabled()", INK, 7),
]


def mutated_source(original, variant):
    """Replace one unique anchor inside a complete original definition."""
    if original.count(variant["scope"]) != 1:
        raise RuntimeError("Nonunique scope: " + variant["name"])
    start = original.index(variant["scope"])
    opening = original.index("\n{", start)
    end = original.index("\n}", opening) + 2
    region = original[start:end]
    if region.count(variant["before"]) != 1 or variant["before"] == variant["after"]:
        raise RuntimeError("Nonunique or ineffective anchor: " + variant["name"])
    return original[:start] + region.replace(variant["before"], variant["after"], 1) + original[end:]
