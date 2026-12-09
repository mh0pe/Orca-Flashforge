#include <wx/wx.h>
#include <wx/clipbrd.h>
#include <wx/uiaction.h>
#include <wx/evtloop.h>
#include <wx/weakref.h>
#include <wx/versioninfo.h>
#ifdef __WXGTK3__
#include <gtk/gtk.h>
#endif
#ifdef __WXMSW__
#include <wx/msw/wrapwin.h>
#endif
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <memory>
#include <stdexcept>
#include <string>
#include <vector>
#include "slic3r/GUI/FlashForge/FFTextCtrl.hpp"
#ifdef __WXOSX_COCOA__
#include "capture_cocoa.hpp"
#endif

using Slic3r::GUI::FFTextCtrl;

namespace {
unsigned cases = 0, assertions = 0;
const char* current = "startup";
class TestApp : public wxApp {
public:
    bool OnInit() override { SetExitOnFrameDelete(false); return true; }
};
void require(bool condition, const char* description) {
    if (!condition) throw std::runtime_error(std::string(current) + ": " + description);
    ++assertions;
}
void begin(const char* name) { current = name; std::printf("CASE_BEGIN %s\n", current); }
void done() { ++cases; std::printf("CASE_PASS %s assertions=%u\n", current, assertions); }
void assertion_handler(const wxString& file, int line, const wxString& function,
                       const wxString& condition, const wxString& message) {
    std::fprintf(stderr, "WX_ASSERT %s:%d %s %s %s\n", file.utf8_str().data(), line,
        function.utf8_str().data(), condition.utf8_str().data(), message.utf8_str().data());
    std::exit(86);
}
void pump() { for (int i = 0; i < 12; ++i) { wxTheApp->Yield(true); wxMilliSleep(15); } }
void native_click(wxUIActionSimulator& simulator, wxWindow& target, const wxPoint& client) {
    // Cocoa posts mouse movement asynchronously. Its next MouseDown reads
    // the current pointer location, so wait for and verify the real move.
    const wxPoint point = target.ClientToScreen(client);
    const wxPoint before = wxGetMousePosition();
    require(simulator.MouseMove(point.x, point.y), "native mouse move"); pump();
    const wxPoint actual = wxGetMousePosition();
    std::printf("NATIVE_CLICK target=%s wanted=%d,%d before=%d,%d actual=%d,%d\n",
        target.GetName().utf8_str().data(), point.x, point.y,
        before.x, before.y, actual.x, actual.y);
    require(actual == point, "native pointer reaches the target before mouse down");
    require(simulator.MouseClick(), "native mouse click"); pump();
}
void native_paste_keys(wxUIActionSimulator& simulator) {
    require(!wxGetKeyState(WXK_CONTROL), "native paste modifier is initially released");
    struct ReleaseKeys {
        wxUIActionSimulator& simulator;
        bool modifier_attempted{false};
        bool key_attempted{false};
        ~ReleaseKeys() noexcept {
            if (key_attempted) {
                try { simulator.KeyUp('V'); }
                catch (...) { std::fputs("NATIVE_PASTE_KEYS V cleanup raised an exception\n", stderr); }
            }
            if (modifier_attempted) {
                try { simulator.KeyUp(WXK_CONTROL); }
                catch (...) { std::fputs("NATIVE_PASTE_KEYS modifier cleanup raised an exception\n", stderr); }
            }
        }
    } cleanup{simulator};
    // wx maps WXK_CONTROL to Command on Cocoa and Control on other ports.
    // Let the native modifier state settle before constructing the V events.
    cleanup.modifier_attempted = true;
    require(simulator.KeyDown(WXK_CONTROL), "native paste modifier down injected"); pump();
    const bool modifier_down = wxGetKeyState(WXK_CONTROL);
    std::printf("NATIVE_PASTE_KEYS modifier_down=%d\n", modifier_down);
    require(modifier_down, "native paste modifier is held before the V key");
    cleanup.key_attempted = true;
    require(simulator.KeyDown('V'), "native paste V key down injected");
    require(simulator.KeyUp('V'), "native paste V key up injected");
    pump();
    require(!wxGetKeyState(static_cast<wxKeyCode>('V')), "native paste V key is released after its key events");
    cleanup.key_attempted = false;
    require(wxGetKeyState(WXK_CONTROL), "native paste modifier stays held through the key events");
    require(simulator.KeyUp(WXK_CONTROL), "native paste modifier up injected");
    pump();
    const bool modifier_up = !wxGetKeyState(WXK_CONTROL);
    std::printf("NATIVE_PASTE_KEYS modifier_released=%d\n", modifier_up);
    require(modifier_up, "native paste modifier is released after the gesture");
    cleanup.modifier_attempted = false;
}
void clipboard(const wxString& text) {
    require(wxTheClipboard->Open(), "native clipboard open");
    require(wxTheClipboard->SetData(new wxTextDataObject(text)), "native text ownership");
    wxTheClipboard->Close();
}
wxImage capture(wxWindow& control, const char* filename) {
    const wxSize size = control.GetClientSize();
    const wxPoint origin = control.ClientToScreen(wxPoint(0, 0));
#if defined(__WXOSX_COCOA__)
    wxImage image = CaptureCocoaControl(control, filename, require);
#elif defined(__WXGTK3__)
    // wxGTK3's wxScreenDC blits from a Cairo root surface which can retain
    // stale pixels after native child windows redraw. Read the real screen
    // through GDK instead. Independent X11 capture corroborates this backend.
    GdkPixbuf* pixels = gdk_pixbuf_get_from_window(gdk_get_default_root_window(),
        origin.x, origin.y, size.x, size.y);
    require(pixels != nullptr, "native GDK screen capture");
    wxImage image(gdk_pixbuf_get_width(pixels), gdk_pixbuf_get_height(pixels));
    const int channels = gdk_pixbuf_get_n_channels(pixels);
    const int stride = gdk_pixbuf_get_rowstride(pixels);
    const auto* data = gdk_pixbuf_get_pixels(pixels);
    for (int y = 0; y < image.GetHeight(); ++y)
        for (int x = 0; x < image.GetWidth(); ++x) {
            const auto* pixel = data + y * stride + x * channels;
            image.SetRGB(x, y, pixel[0], pixel[1], pixel[2]);
        }
    g_object_unref(pixels);
#else
    wxBitmap bitmap(size.x, size.y, 24);
    wxMemoryDC memory(bitmap);
    wxScreenDC screen;
    require(memory.Blit(0, 0, size.x, size.y, &screen, origin.x, origin.y), "native screen capture");
    memory.SelectObject(wxNullBitmap);
    wxImage image = bitmap.ConvertToImage();
#endif
    require(image.IsOk() && image.SaveFile(filename, wxBITMAP_TYPE_PNG), "saved real raster");
    return image;
}
bool differs(const wxImage& first, const wxImage& second) {
    require(first.GetSize() == second.GetSize(), "same raster dimensions");
    return std::memcmp(first.GetData(), second.GetData(), first.GetWidth() * first.GetHeight() * 3) != 0;
}
unsigned text_row_groups(const wxImage& image) {
    unsigned groups = 0;
    bool previous = false;
    int footer = 40;
    if (image.HasOption("fftextctrl.logical_height")) {
        const int logical_height = image.GetOptionInt("fftextctrl.logical_height");
        require(logical_height > 0, "positive logical height for native raster");
        footer = static_cast<int>(40.0 * image.GetHeight() / logical_height + 0.5);
        require(footer > 0 && footer < image.GetHeight(), "native footer exclusion stays inside raster");
    }
    for (int y = 0; y < image.GetHeight() - footer; ++y) {
        bool ink = false;
        for (int x = 0; x < image.GetWidth(); ++x) {
            if (image.GetRed(x, y) < 220 && image.GetGreen(x, y) < 220 && image.GetBlue(x, y) < 220) ink = true;
        }
        if (ink && !previous) ++groups;
        previous = ink;
    }
    return groups;
}
}

wxIMPLEMENT_APP_NO_MAIN(TestApp);

int main(int argc, char** argv) {
    std::setvbuf(stdout, nullptr, _IONBF, 0);
    std::setvbuf(stderr, nullptr, _IONBF, 0);
    try {
        wxSetAssertHandler(assertion_handler);
        require(wxEntryStart(argc, argv), "native wx startup");
        require(wxTheApp->CallOnInit(), "native application initialization");
        require(wxTheAssertHandler == assertion_handler, "wx assertions active");
        wxInitAllImageHandlers();
        std::printf("ENV wx=%s port=%s wx_debug_level=%d\n",
            wxGetLibraryVersionInfo().GetVersionString().utf8_str().data(),
            wxPlatformInfo::Get().GetPortIdName().utf8_str().data(), wxDEBUG_LEVEL);
        {
            // MSW Yield dispatches queued input through the active loop. A
            // temporary unactivated loop cannot deliver those native messages.
            wxGUIEventLoop event_loop;
            wxEventLoopActivator activate(&event_loop);
            const bool loop_active = wxEventLoopBase::GetActive() == &event_loop;
            std::printf("NATIVE_EVENT_LOOP active=%d\n", loop_active);
            require(loop_active, "native GUI event loop is active during fixture execution");
            std::unique_ptr<wxFrame> frame(new wxFrame(nullptr, wxID_ANY,
                "FFTextCtrl production regression", wxDefaultPosition, wxSize(620, 440)));
            auto* panel = new wxPanel(frame.get());
            panel->SetBackgroundColour(*wxWHITE);
            // Cocoa may reject focus on buttons when full keyboard access is
            // disabled. A real text field is an eligible guard on every port.
            auto* focus_guard = new wxTextCtrl(panel, wxID_ANY, "Focus guard", wxPoint(410, 20), wxSize(160, -1));
            focus_guard->SetName("FFTextCtrl.focus_guard");
            begin("constructor_before_limit");
            auto* control = new FFTextCtrl(panel, wxString::FromUTF8("\xc3\xa9\xe4\xb8\xad"),
                wxSize(360, 240), wxBORDER_NONE | wxTE_MULTILINE, "A wrapped hint for an empty editor.");
            control->SetPosition(wxPoint(20, 20));
            auto* editor = dynamic_cast<wxTextCtrl*>(wxWindow::FindWindowByName("FFTextCtrl.editor", control));
            auto* count = dynamic_cast<wxStaticText*>(wxWindow::FindWindowByName("FFTextCtrl.length", control));
            auto* hint = dynamic_cast<wxPanel*>(wxWindow::FindWindowByName("FFTextCtrl.hint", control));
            require(editor && count && hint, "actual native editor, counter and hint panel");
            auto focus_away = [&] {
                focus_guard->SetFocus(); pump();
                wxWindow* actual = wxWindow::FindFocus();
                std::printf("FOCUS_GUARD guard=%d editor=%d actual=%s\n",
                    focus_guard->HasFocus(), editor->HasFocus(),
                    actual ? actual->GetName().utf8_str().data() : "none");
                require(focus_guard->HasFocus(), "native text guard actually receives focus");
                require(!editor->HasFocus(), "editor actually loses focus before hint checks");
            };
            require(editor->GetChildren().empty(), "native leaf has no unsupported child windows");
            require(count->GetParent() == control && hint->GetParent() != editor, "counter and hint owned outside native leaf");
            require(count->GetLabel() == "2/150", "initialized default limit and Unicode initial count");
            control->SetValue("before setter");
            require(control->GetValue() == "before setter", "editing before first limit setter");
            require(count->GetLabel() == "13/150", "default limit is active");
            done();

            begin("public_caller_api_and_events");
            // These are the API patterns used by ReportWindow and ModelApiPanel.
            control->SetMinSize(wxSize(360, 240));
            control->SetMaxSize(wxSize(360, 240));
            wxFont input_font = wxSystemSettings::GetFont(wxSYS_DEFAULT_GUI_FONT);
            input_font.SetPointSize(12);
            control->SetFont(input_font);
            control->SetBackgroundColour(*wxWHITE);
            control->SetMaxLength(5);
            control->ChangeValue("");
            unsigned notifications = 0, parent_notifications = 0;
            wxString last_notified_value;
            control->Bind(wxEVT_TEXT, [&](wxCommandEvent& event) {
                ++notifications;
                last_notified_value = event.GetString();
                require(event.GetEventObject() == control && event.GetId() == control->GetId(), "public event identity");
                require(event.GetString() == control->GetValue(), "event value already normalized");
                require(count->GetLabel() == wxString::Format("%zu/5", control->GetValue().Length()), "counter updated before callback");
                event.Skip();
            });
            panel->Bind(wxEVT_TEXT, [&](wxCommandEvent& event) {
                if (event.GetEventObject() == control) ++parent_notifications;
                event.Skip();
            });
            control->SetValue("abc");
            require(notifications == 1 && parent_notifications == 1, "exactly one outward text event");
            require(editor->GetFont() == input_font && hint->GetFont() == input_font, "caller font forwarded");
            require(editor->GetBackgroundColour() == *wxWHITE && count->GetBackgroundColour() == *wxWHITE, "caller background forwarded");
            done();

            begin("programmatic_rollback_and_caret");
            control->SetValue("abcdef");
            require(control->GetValue() == "abc", "oversized SetValue rolls back");
            require(control->GetInsertionPoint() == 3, "rollback caret at end after SetValue returns");
            require(count->GetLabel() == "3/5", "rollback counter matches value");
            require(notifications == 2 && parent_notifications == 2, "rejected SetValue still sends one normalized event");
            done();

            begin("silent_value_becomes_history");
            const unsigned before_silent = notifications;
            control->ChangeValue("wxyz");
            require(notifications == before_silent, "ChangeValue emits no notification");
            require(count->GetLabel() == "4/5", "silent change updates counter");
            control->SetValue("too long");
            require(control->GetValue() == "wxyz", "rollback uses silent replacement as accepted history");
            require(control->GetInsertionPoint() == 4, "silent history rollback caret");
            done();

            begin("selected_clipboard_replacement");
            control->SetValue("abcde");
            control->SetSelection(1, 4);
            long from = -1, to = -1;
            control->GetSelection(&from, &to);
            require(from == 1 && to == 4 && control->GetStringSelection() == "bcd", "native selection API");
            clipboard("WXYZ");
            const unsigned before_paste = notifications, before_parent_paste = parent_notifications;
            control->Paste();
            std::printf("SELECTED_PASTE value=%s count=%s caret=%ld notified=%s events=%u parent_events=%u\n",
                control->GetValue().utf8_str().data(), count->GetLabel().utf8_str().data(),
                control->GetInsertionPoint(), last_notified_value.utf8_str().data(),
                notifications - before_paste, parent_notifications - before_parent_paste);
            require(control->GetValue() == "aWXYe", "selected text frees capacity for paste");
            require(control->GetInsertionPoint() == 4, "native paste caret follows replacement");
            require(count->GetLabel() == "5/5", "selected replacement counter");
            require(last_notified_value == "aWXYe", "paste callback observes final replacement, not intermediate deletion");
            require(notifications == before_paste + 1 && parent_notifications == before_parent_paste + 1,
                "selected paste emits one final public event and one parent event");
            require(!wxTheClipboard->IsOpened(), "clipboard ownership released");
            control->SetValue("too long");
            require(control->GetValue() == "aWXYe", "selected paste becomes accepted rollback history");
            require(control->GetInsertionPoint() == 5 && count->GetLabel() == "5/5", "paste history rollback caret and counter");
            done();

            begin("selected_native_write_and_rollback");
            control->SetValue("abcde"); control->SetSelection(1, 4);
            const unsigned before_write = notifications, before_parent_write = parent_notifications;
            control->WriteText("XY");
            require(control->GetValue() == "aXYe" && count->GetLabel() == "4/5", "selected native write synchronizes final counter");
            require(control->GetInsertionPoint() == 3, "selected native write retains native caret");
            require(last_notified_value == "aXYe", "selected native write publishes final replacement");
            require(notifications == before_write + 1 && parent_notifications == before_parent_write + 1,
                "selected native write emits one final public event and one parent event");
            control->SetSelection(1, 3);
            const unsigned before_rejected_write = notifications;
            control->WriteText("WXYZ");
            require(control->GetValue() == "aXYe" && count->GetLabel() == "4/5", "oversized selected write restores whole accepted value");
            require(control->GetInsertionPoint() == 4, "selected write rejection places caret after completed native write");
            require(last_notified_value == "aXYe" && notifications == before_rejected_write + 1,
                "rejected selected write publishes one restored value");
            const unsigned before_rejected_append = notifications;
            control->AppendText("zz");
            require(control->GetValue() == "aXYe" && count->GetLabel() == "4/5", "oversized native append restores whole accepted value");
            require(control->GetInsertionPoint() == 4, "append rejection places caret after completed native write");
            require(last_notified_value == "aXYe" && notifications == before_rejected_append + 1,
                "rejected append publishes one restored value");
            done();

            begin("native_keyboard_and_paste");
            frame->Show(); frame->Raise(); pump();
            control->SetValue("ab"); control->SetInsertionPoint(1); control->SetFocus(); pump();
            require(editor->HasFocus(), "public focus reaches real editor");
            wxUIActionSimulator simulator;
#ifdef __WXMSW__
            const HWND foreground_before = ::GetForegroundWindow();
#endif
            // Thread-local editor focus alone does not establish the desktop's
            // input target. Activate the shown editor through a real click.
            native_click(simulator, *editor, wxPoint(8, 8));
            require(editor->HasFocus(), "native editor click retains keyboard focus");
#ifdef __WXMSW__
            const HWND foreground_after = ::GetForegroundWindow();
            DWORD foreground_pid = 0;
            ::GetWindowThreadProcessId(foreground_after, &foreground_pid);
            std::printf("MSW_FOREGROUND before=%p after=%p frame=%p thread_focus=%p owner=%lu self=%lu\n",
                static_cast<void*>(foreground_before), static_cast<void*>(foreground_after),
                static_cast<void*>(frame->GetHandle()), static_cast<void*>(::GetFocus()),
                static_cast<unsigned long>(foreground_pid), static_cast<unsigned long>(::GetCurrentProcessId()));
            require(foreground_after == reinterpret_cast<HWND>(frame->GetHandle()),
                "fixture owns the actual Windows foreground window before keyboard input");
#endif
            control->SetInsertionPoint(1);
            clipboard("WXYZ");
            const unsigned before_native_paste = notifications;
            const unsigned before_native_parent_paste = parent_notifications;
            native_paste_keys(simulator);
            std::printf("NATIVE_PASTE value=%s count=%s caret=%ld events=%u parent_events=%u notified=%s editor_focus=%d\n",
                control->GetValue().utf8_str().data(), count->GetLabel().utf8_str().data(),
                control->GetInsertionPoint(), notifications - before_native_paste,
                parent_notifications - before_native_parent_paste,
                last_notified_value.utf8_str().data(), editor->HasFocus());
            require(control->GetValue() == "aWXYb", "actual keyboard paste bounded");
            require(control->GetInsertionPoint() == 4, "actual keyboard paste caret");
            require(last_notified_value == "aWXYb", "native keyboard paste callback observes the final accepted value");
            require(notifications == before_native_paste + 1 && parent_notifications == before_native_parent_paste + 1,
                "native keyboard paste emits one final public event and one parent event");
            control->SetValue(""); control->SetFocus(); pump();
            require(simulator.Text("ab"), "actual native typing injected"); pump();
            require(control->GetValue() == "ab" && count->GetLabel() == "2/5", "native typing updates history and counter");
            require(simulator.Text("cdef"), "native oversized typing injected"); pump();
            require(control->GetValue() == "abcde", "native overflow rolls back only excess edit");
            require(control->GetInsertionPoint() == 5, "native overflow caret remains at end");
            done();

            begin("unicode_setter_and_paste");
            control->SetValue(wxString::FromUTF8("\xc3\xa9\xe4\xb8\xad"));
            control->SetMaxLength(5);
            require(count->GetLabel() == "2/5", "setter counts text units rather than UTF8 bytes");
            control->SetSelection(0, control->GetLastPosition());
            clipboard(wxString::FromUTF8("\xe4\xb8\xad\xc3\xa9xyz!"));
            control->Paste();
            require(control->GetValue() == wxString::FromUTF8("\xe4\xb8\xad\xc3\xa9xyz"), "Unicode paste keeps full characters");
            require(count->GetLabel() == "5/5", "Unicode paste uses same count units");
            done();

            begin("multiline_native_selection_positions");
            control->SetValue("a\nb");
            control->SetSelection(0, control->GetLastPosition());
            clipboard("x\ny\nz"); control->Paste();
            require(control->GetValue() == "x\ny\nz", "multiline selection frees logical character capacity");
            require(control->GetInsertionPoint() == control->GetLastPosition(), "native caret accounts for platform newline positions");
            done();

            begin("clipboard_nontext_empty_readonly_and_full");
            control->SetValue("abcde"); control->SetInsertionPointEnd();
            clipboard("z"); control->Paste();
            require(control->GetValue() == "abcde", "full control rejects further paste");
            control->SetValue("ab");
            clipboard(""); control->Paste();
            require(control->GetValue() == "ab", "empty clipboard text does not erase value");
            require(wxTheClipboard->Open(), "nontext clipboard open");
            require(wxTheClipboard->SetData(new wxBitmapDataObject(wxBitmap(2, 2))), "nontext native data ownership");
            wxTheClipboard->Close(); control->Paste();
            require(control->GetValue() == "ab", "nontext clipboard leaves value intact");
            control->SetEditable(false); clipboard("xy"); control->Paste();
            require(!control->IsEditable() && control->GetValue() == "ab", "readonly control rejects paste");
            control->SetEditable(true);
            require(control->IsEditable(), "editable state restored");
            done();

            begin("native_write_append_and_clear");
            control->SetValue("a"); control->SetInsertionPointEnd(); control->WriteText("b");
            require(control->GetValue() == "ab", "WriteText delegates to native editor");
            control->AppendText("cd");
            require(control->GetValue() == "abcd" && count->GetLabel() == "4/5", "AppendText event synchronization");
            control->Clear();
            require(control->GetValue().empty() && count->GetLabel() == "0/5", "Clear event synchronization");
            done();

            begin("hint_focus_wrap_and_raster");
#ifdef __WXOSX_COCOA__
            // Retain an actual observation of the original fixture's button
            // assumption without making keyboard-navigation preferences a gate.
            auto* original_button = new wxButton(panel, wxID_ANY, "Original focus probe", wxPoint(410, 70));
            original_button->SetName("FFTextCtrl.original_button_focus_probe");
            original_button->SetFocus(); pump();
            wxWindow* observed_focus = wxWindow::FindFocus();
            std::printf("COCOA_BUTTON_FOCUS shown=%d button=%d editor=%d actual=%s\n",
                original_button->IsShownOnScreen(), original_button->HasFocus(), editor->HasFocus(),
                observed_focus ? observed_focus->GetName().utf8_str().data() : "none");
            original_button->Destroy(); pump();
#endif
            focus_away();
            control->SetTextHint(""); pump();
            require(!hint->IsShown(), "empty hint hidden");
            wxImage blank = capture(*control, "hint-empty.png");
            control->SetTextHint("A hint with several words to wrap in a narrow text field.");
            control->SetMinSize(wxSize(180, 240)); control->SetMaxSize(wxSize(180, 240)); control->SetSize(180, 240);
            pump();
            require(hint->IsShownOnScreen(), "unfocused empty control shows real hint");
            wxImage narrow = capture(*control, "hint-wrapped.png");
            require(text_row_groups(narrow) >= 2, "narrow hint renders multiple text rows");
            control->SetMinSize(wxSize(360, 240)); control->SetMaxSize(wxSize(360, 240)); control->SetSize(360, 240); pump();
            wxImage words = capture(*control, "hint-visible.png");
            require(differs(blank, words), "visible native hint changes raster");
            unsigned hint_mouse_downs = 0;
            hint->Bind(wxEVT_LEFT_DOWN, [&](wxMouseEvent& event) {
                if (event.GetEventObject() == hint) ++hint_mouse_downs;
                event.Skip();
            });
            native_click(simulator, *hint, wxPoint(8, 8));
            wxWindow* click_focus = wxWindow::FindFocus();
            std::printf("HINT_CLICK_RESULT delivered=%u editor=%d hint_shown=%d focus=%s\n",
                hint_mouse_downs, editor->HasFocus(), hint->IsShown(),
                click_focus ? click_focus->GetName().utf8_str().data() : "none");
            require(hint_mouse_downs == 1, "native mouse down reaches the hint exactly once");
            require(editor->HasFocus() && !hint->IsShown(), "hint click focuses editor and exposes input");
            focus_away();
            require(hint->IsShown(), "hint returns after empty editor loses focus");
            control->SetValue("text");
            require(!hint->IsShown(), "nonempty text hides hint");
            done();

            begin("keyboard_navigation_and_explicit_hint_lines");
            control->ChangeValue("");
            control->SetTextHint("First line\nSecond line");
            focus_away();
            require(text_row_groups(capture(*control, "hint-explicit-lines.png")) == 2, "explicit hint line breaks render");
            require(simulator.Char(WXK_TAB), "native tab into composite"); pump();
            require(editor->HasFocus() && !hint->IsShown(), "keyboard tab reaches editor through visible hint");
            require(simulator.Char(WXK_TAB), "native tab out of composite"); pump();
            require(focus_guard->HasFocus(), "keyboard tab leaves editor once");
            done();

            // A second instance exercises limits independently of the first
            // control's fixed-limit callback contract.
            begin("lowered_zero_negative_limits");
            auto* limits = new FFTextCtrl(panel, "abcde", wxSize(180, 100), wxTE_MULTILINE);
            auto* limits_count = dynamic_cast<wxStaticText*>(wxWindow::FindWindowByName("FFTextCtrl.length", limits));
            limits->SetMaxLength(3);
            require(limits->GetValue() == "abcde" && limits_count->GetLabel() == "5/3", "lowered limit preserves visible existing text");
            limits->SetInsertionPointEnd(); clipboard("more"); limits->Paste();
            require(limits->GetValue() == "abcde", "oversized existing value cannot underflow paste capacity");
            limits->SetSelection(0, limits->GetLastPosition()); clipboard("WXYZ"); limits->Paste();
            require(limits->GetValue() == "WXY" && limits_count->GetLabel() == "3/3", "selection can replace oversized existing value within new limit");
            limits->SetMaxLength(2); limits->SetValue("abcdef");
            require(limits->GetValue() == "WX" && limits_count->GetLabel() == "2/2", "lower-limit rollback refreshes counter");
            require(limits->GetInsertionPoint() == 2, "lower-limit rollback caret");
            limits->SetMaxLength(-1); limits->SetValue("x");
            require(limits->GetValue().empty() && limits_count->GetLabel() == "0/0", "negative limit safely clamps to zero");
            limits->SetMaxLength(0); clipboard("z"); limits->Paste();
            require(limits->GetValue().empty(), "zero limit permits no paste");
            limits->Destroy(); pump();
            done();

            begin("owner_lifetime_and_queued_focus_cleanup");
            wxWeakRef<wxWindow> weak_editor(editor), weak_count(count), weak_hint(hint), weak_control(control);
            control->SetFocus(); pump(); focus_guard->SetFocus();
            frame.reset(); pump();
            require(!weak_control && !weak_editor && !weak_count && !weak_hint, "owner destroys all native children and queued callbacks safely");
            done();
        }
        wxTheApp->OnExit(); wxEntryCleanup();
        std::printf("COMPLETE cases=%u assertions=%u\n", cases, assertions);
        return 0;
    } catch (const std::exception& error) {
        std::fprintf(stderr, "FAIL %s completed_cases=%u assertions=%u\n", error.what(), cases, assertions);
        return 1;
    }
}
