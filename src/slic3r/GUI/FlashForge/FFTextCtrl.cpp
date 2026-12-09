#include "FFTextCtrl.hpp"

#include <algorithm>
#include <wx/clipbrd.h>
#include <wx/dataobj.h>
#include <wx/dcbuffer.h>
#include <wx/event.h>
#include <wx/sizer.h>
#include <wx/textwrapper.h>
#include <vector>

namespace Slic3r { namespace GUI {

namespace {
class TextChangedEventsGuard
{
public:
    explicit TextChangedEventsGuard(wxTextCtrl& editor) : m_editor(editor)
    {
        m_editor.ForwardEnableTextChangedEvents(false);
    }
    ~TextChangedEventsGuard()
    {
        m_editor.ForwardEnableTextChangedEvents(true);
    }
    TextChangedEventsGuard(const TextChangedEventsGuard&) = delete;
    TextChangedEventsGuard& operator=(const TextChangedEventsGuard&) = delete;

private:
    wxTextCtrl& m_editor;
};

class HintPanel : public wxPanel
{
public:
    explicit HintPanel(wxWindow* parent) { Create(parent); }
    // Stay in the native tab chain while hidden. When the empty editor is
    // hidden instead, this page forwards keyboard focus to the editor.
    bool AcceptsFocusFromKeyboard() const override { return true; }
};

class HintLines : public wxTextWrapper
{
public:
    std::vector<wxString> lines;
private:
    void OnOutputLine(const wxString& line) override { lines.push_back(line); }
};
}

FFTextCtrl::FFTextCtrl(wxWindow* parent, wxString text, wxSize size, int style, wxString hint)
    : wxPanel(parent, wxID_ANY, wxDefaultPosition, size, wxTAB_TRAVERSAL | wxBORDER_NONE)
    , m_hint(hint)
    , m_old_text(text)
{
    m_input_area = new wxPanel(this);
    m_editor = new wxTextCtrl(m_input_area, wxID_ANY, text, wxDefaultPosition, wxDefaultSize, style);
    m_editor->SetName("FFTextCtrl.editor");
    m_length_label = new wxStaticText(this, wxID_ANY, "");
    m_length_label->SetName("FFTextCtrl.length");
    wxFont count_font = GetFont();
    count_font.SetPointSize(10);
    m_length_label->SetFont(count_font);
    m_length_label->SetForegroundColour(wxColour("#999999"));

    // Native multi-line hints are not supported by every wx port. A separate
    // page avoids both unsupported children and native text widgets occluding
    // an overlaid label. It disappears when editing starts.
    m_hint_page = new HintPanel(m_input_area);
    m_hint_page->SetName("FFTextCtrl.hint");
    m_hint_page->SetBackgroundStyle(wxBG_STYLE_PAINT);
    m_hint_page->Bind(wxEVT_PAINT, &FFTextCtrl::OnHintPaint, this);
    m_hint_page->Bind(wxEVT_LEFT_DOWN, [this](wxMouseEvent&) { SetFocus(); });
    m_hint_page->Bind(wxEVT_SET_FOCUS, [this](wxFocusEvent&) { SetFocus(); });
    auto* input_sizer = new wxBoxSizer(wxVERTICAL);
    input_sizer->Add(m_editor, 1, wxEXPAND);
    input_sizer->Add(m_hint_page, 1, wxEXPAND);
    m_input_area->SetSizer(input_sizer);

    auto* sizer = new wxBoxSizer(wxVERTICAL);
    sizer->Add(m_input_area, 1, wxEXPAND);
    sizer->Add(m_length_label, 0, wxALIGN_RIGHT | wxRIGHT | wxBOTTOM, FromDIP(16));
    SetSizer(sizer);

    m_editor->Bind(wxEVT_TEXT, &FFTextCtrl::OnText, this);
    m_editor->Bind(wxEVT_TEXT_PASTE, &FFTextCtrl::OnPaste, this);
    m_editor->Bind(wxEVT_SET_FOCUS, [this](wxFocusEvent& event) {
        UpdateHint();
        event.Skip();
    });
    m_editor->Bind(wxEVT_KILL_FOCUS, [this](wxFocusEvent& event) {
        // Focus ownership can still refer to the old native widget in this
        // callback. Re-evaluate after wx has completed the focus transition.
        CallAfter([this] { UpdateHint(); });
        event.Skip();
    });
    Bind(wxEVT_SIZE, [this](wxSizeEvent& event) {
        Layout();
        UpdateHint();
        event.Skip();
    });
    SetBackgroundColour(parent ? parent->GetBackgroundColour() : *wxWHITE);
    UpdatePresentation();
    Layout();
    UpdateHint();
}

wxString FFTextCtrl::GetValue() const { return m_editor->GetValue(); }

void FFTextCtrl::ApplyValue(const wxString& value, bool notify)
{
    const bool rejected = value.Length() > static_cast<size_t>(m_max_length);
    // Keep accepted state separate from transient native edits. A silent
    // ChangeValue is still a real state change and must become rollback history.
    m_old_text = rejected ? m_old_text.Left(m_max_length) : value;
    m_editor->ChangeValue(m_old_text);
    if (rejected)
        m_editor->SetInsertionPointEnd();
    UpdatePresentation();
    if (notify)
        NotifyTextChanged();
}

void FFTextCtrl::SetValue(const wxString& value) { ApplyValue(value, true); }
void FFTextCtrl::ChangeValue(const wxString& value) { ApplyValue(value, false); }
void FFTextCtrl::Clear() { SetValue(wxEmptyString); }
void FFTextCtrl::WriteText(const wxString& text)
{
    {
        // wxMSW can notify after deleting the selection but before inserting
        // its replacement. Reconcile once the whole native operation returns.
        wxEventBlocker blocker(m_editor, wxEVT_TEXT);
        // Block native changes too: GTK can defer them until the keypress ends,
        // after a wx-only event blocker has already left this scope.
        TextChangedEventsGuard native_events(*m_editor);
        m_editor->WriteText(text);
    }
    FinishNativeEdit();
}

void FFTextCtrl::AppendText(const wxString& text)
{
    {
        wxEventBlocker blocker(m_editor, wxEVT_TEXT);
        TextChangedEventsGuard native_events(*m_editor);
        m_editor->AppendText(text);
    }
    FinishNativeEdit();
}
void FFTextCtrl::SetSelection(long from, long to) { m_editor->SetSelection(from, to); }
void FFTextCtrl::GetSelection(long* from, long* to) const { m_editor->GetSelection(from, to); }
wxString FFTextCtrl::GetStringSelection() const { return m_editor->GetStringSelection(); }
long FFTextCtrl::GetInsertionPoint() const { return m_editor->GetInsertionPoint(); }
void FFTextCtrl::SetInsertionPoint(long position) { m_editor->SetInsertionPoint(position); }
void FFTextCtrl::SetInsertionPointEnd() { m_editor->SetInsertionPointEnd(); }
long FFTextCtrl::GetLastPosition() const { return m_editor->GetLastPosition(); }
void FFTextCtrl::SetEditable(bool editable) { m_editor->SetEditable(editable); }
bool FFTextCtrl::IsEditable() const { return m_editor->IsEditable(); }

void FFTextCtrl::Paste()
{
    wxClipboardTextEvent event(wxEVT_TEXT_PASTE, m_editor->GetId());
    event.SetEventObject(m_editor);
    m_editor->GetEventHandler()->ProcessEvent(event);
}

void FFTextCtrl::SetFocus()
{
    m_entering_editor = true;
    UpdateHint();
    m_editor->SetFocus();
    m_entering_editor = false;
}

bool FFTextCtrl::SetFont(const wxFont& font)
{
    const bool changed = wxPanel::SetFont(font);
    if (m_editor) m_editor->SetFont(font);
    if (m_hint_page) m_hint_page->SetFont(font);
    UpdateHint();
    return changed;
}

bool FFTextCtrl::SetBackgroundColour(const wxColour& colour)
{
    const bool changed = wxPanel::SetBackgroundColour(colour);
    if (m_input_area) m_input_area->SetBackgroundColour(colour);
    if (m_editor) m_editor->SetBackgroundColour(colour);
    if (m_hint_page) m_hint_page->SetBackgroundColour(colour);
    if (m_length_label) m_length_label->SetBackgroundColour(colour);
    return changed;
}

void FFTextCtrl::OnText(wxCommandEvent& event)
{
    if (event.GetEventObject() != m_editor) {
        event.Skip();
        return;
    }
    FinishNativeEdit();
}

void FFTextCtrl::FinishNativeEdit()
{
    const wxString text = m_editor->GetValue();
    if (text.Length() > static_cast<size_t>(m_max_length)) {
        m_editor->ChangeValue(m_old_text.Left(m_max_length));
        m_editor->SetInsertionPointEnd();
    }
    m_old_text = m_editor->GetValue();
    UpdatePresentation();
    // Consume the child event and publish one event with the original public
    // control identity, after the value and counter are consistent.
    NotifyTextChanged();
}

void FFTextCtrl::NotifyTextChanged()
{
    wxCommandEvent event(wxEVT_TEXT, GetId());
    event.SetEventObject(this);
    event.SetString(GetValue());
    GetEventHandler()->ProcessEvent(event);
}

void FFTextCtrl::OnPaste(wxClipboardTextEvent& event)
{
    if (event.GetEventObject() != m_editor) {
        event.Skip();
        return;
    }
    if (!m_editor->IsEditable()) return;
    wxClipboardLocker clipboard;
    if (!clipboard) return;
    wxTextDataObject data;
    if (!wxTheClipboard->GetData(data)) return;

    // Native selection positions may count CRLF differently from wxString.
    // Use selected text for capacity, and let WriteText place the native caret.
    const size_t retained = GetValue().Length() - GetStringSelection().Length();
    const size_t limit = static_cast<size_t>(m_max_length);
    if (retained >= limit) return;
    const wxString insert = data.GetText().Left(limit - retained);
    if (!insert.empty()) WriteText(insert);
}

void FFTextCtrl::SetTextHint(const wxString& hint)
{
    m_hint = hint;
    UpdateHint();
}

void FFTextCtrl::SetMaxLength(int max_length)
{
    m_max_length = std::max(0, max_length);
    // Preserve current text when a remote configuration lowers its limit. The
    // counter exposes that state; a subsequent oversized edit rolls back to a
    // prefix within the new limit, without unsigned subtraction in paste.
    UpdatePresentation();
}

void FFTextCtrl::UpdatePresentation()
{
    m_length_label->SetLabel(wxString::Format("%zu/%d", GetValue().Length(), m_max_length));
    Layout();
    UpdateHint();
}

void FFTextCtrl::UpdateHint()
{
    if (!m_editor || !m_hint_page) return;
    const bool show = GetValue().empty() && !m_hint.empty() && !m_editor->HasFocus() && !m_entering_editor;
    m_editor->Show(!show);
    m_hint_page->Show(show);
    m_input_area->Layout();
    if (!show) return;
    m_hint_page->Refresh();
}

void FFTextCtrl::OnHintPaint(wxPaintEvent&)
{
    wxAutoBufferedPaintDC dc(m_hint_page);
    dc.SetBackground(wxBrush(m_hint_page->GetBackgroundColour()));
    dc.Clear();
    dc.SetFont(m_hint_page->GetFont());
    dc.SetTextForeground(wxColour(150, 150, 150));
    const int inset = FromDIP(5);
    const int width = std::max(1, m_hint_page->GetClientSize().x - 2 * inset);
    HintLines wrapped;
    wrapped.Wrap(m_hint_page, m_hint, width);
    int y = inset;
    for (const wxString& line : wrapped.lines) {
        dc.DrawText(line, inset, y);
        y += dc.GetCharHeight();
    }
}

}} // namespace Slic3r::GUI
