#ifndef _Slic3r_GUI_FFTextCtrl_hpp_
#define _Slic3r_GUI_FFTextCtrl_hpp_

#include <wx/panel.h>
#include <wx/stattext.h>
#include <wx/textctrl.h>

namespace Slic3r { namespace GUI {

// A text control is a native leaf widget on wxGTK and cannot own the counter
// or a client-area paint handler. Keep these controls as siblings in a panel.
class FFTextCtrl : public wxPanel
{
public:
    FFTextCtrl(wxWindow* parent = nullptr, wxString text = "", wxSize size = wxDefaultSize, int style = 0, wxString hint = "");
    void SetTextHint(const wxString& hint);
    void SetMaxLength(int max_length);

    wxString GetValue() const;
    void SetValue(const wxString& value);
    void ChangeValue(const wxString& value);
    void Clear();
    void WriteText(const wxString& text);
    void AppendText(const wxString& text);
    void SetSelection(long from, long to);
    void GetSelection(long* from, long* to) const;
    wxString GetStringSelection() const;
    long GetInsertionPoint() const;
    void SetInsertionPoint(long position);
    void SetInsertionPointEnd();
    long GetLastPosition() const;
    void SetEditable(bool editable);
    bool IsEditable() const;
    void Paste();

    void SetFocus() override;
    bool AcceptsFocusFromKeyboard() const override { return true; }
    bool SetFont(const wxFont& font) override;
    bool SetBackgroundColour(const wxColour& colour) override;

private:
    void OnText(wxCommandEvent& event);
    void OnPaste(wxClipboardTextEvent& event);
    void OnHintPaint(wxPaintEvent& event);
    void ApplyValue(const wxString& value, bool notify);
    void FinishNativeEdit();
    void NotifyTextChanged();
    void UpdatePresentation();
    void UpdateHint();

private:
    wxPanel*      m_input_area{nullptr};
    wxTextCtrl*   m_editor{nullptr};
    wxPanel*      m_hint_page{nullptr};
    wxStaticText* m_length_label{nullptr};
    wxString     m_hint;
    wxString     m_old_text;
    int          m_max_length{150};
    bool         m_entering_editor{false};
};

}} // namespace Slic3r::GUI

#endif
