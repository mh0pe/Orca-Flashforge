// Diagnostic only. This program does not implement or replace any target method.
#include <wx/wx.h>
#include <wx/weakref.h>
#include <wx/versioninfo.h>
#include <wx/stopwatch.h>
#include <wx/utils.h>
#include <clocale>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <memory>
#include <stdexcept>
#include "slic3r/GUI/FlashForge/FFTextCtrl.hpp"
#include "slic3r/GUI/Widgets/Label.hpp"

namespace {
const char* mode = "unselected";
const char* stage = "startup";

class WitnessApp : public wxApp {
public:
    bool OnInit() override { SetExitOnFrameDelete(false); return true; }
};

void stage_at(const char* value) {
    stage = value;
    std::printf("STAGE mode=%s name=%s\n", mode, stage);
}

void require(bool condition, const char* message) {
    if (!condition) throw std::runtime_error(message);
}

void assertion_observed(const wxString& file, int line, const wxString& function,
                        const wxString& condition, const wxString& message) {
    std::fprintf(stderr, "WX_ASSERT mode=%s stage=%s file=%s line=%d function=%s condition=%s message=%s\n",
        mode, stage, file.utf8_str().data(), line, function.utf8_str().data(),
        condition.utf8_str().data(), message.utf8_str().data());
    std::fflush(nullptr);
    // An observed framework assertion is failure evidence. Do not return into
    // AddChildGTK's predicted null dereference or classify this as a test pass.
    std::_Exit(86);
}

void admit_assertion_handler(const char* checkpoint) {
#if wxDEBUG_LEVEL > 0
    require(wxTheAssertHandler == assertion_observed, "the actual installed wx assertion handler changed");
    std::printf("ASSERTION_HANDLER_ADMITTED mode=%s checkpoint=%s wx_debug_level=%d exact_handler=1\n",
        mode, checkpoint, wxDEBUG_LEVEL);
#else
    require(false, "this genuine wx configuration disables assertion handlers");
#endif
}

void ordinary_control(wxFrame& frame, wxPanel& parent) {
    const wxString text = wxString::FromUTF8("Panel + original Label: \xC3\xA9 \xE4\xB8\xAD");
    stage_at("panel_label_construct");
    Label* label = new Label(&parent, text);
    label->SetFont(Label::Body_10);
    label->SetPosition(wxPoint(16, 16));
    require(label->GetParent() == &parent, "original Label has the wrong public parent");
    require(label->GetLabel() == text, "original Label did not retain its actual Unicode value");
    require(label->GetFont().IsOk(), "original Label has no genuine font");
    require(label->GetBackgroundColour() == parent.GetBackgroundColour(), "original parent-color query differs");
    std::printf("CONTROL_CONSTRUCTOR_RETURNED parent=wxPanel child=Label unicode_bytes=%zu unicode_units=%zu\n",
        text.utf8_string().size(), static_cast<std::size_t>(text.Length()));
    auto paints = std::make_shared<unsigned>(0);
    parent.Bind(wxEVT_PAINT, [paints](wxPaintEvent& event) { ++*paints; event.Skip(); });
    stage_at("panel_native_paint");
    frame.Show();
    parent.Refresh();
    parent.Update();
    wxStopWatch elapsed;
    while ((*paints == 0 || !parent.IsShownOnScreen() || !label->IsShownOnScreen()) && elapsed.Time() < 3000) {
        wxTheApp->Yield(true);
        wxMilliSleep(10);
    }
    require(*paints > 0, "ordinary wxPanel received no genuine paint event");
    require(parent.IsShownOnScreen() && label->IsShownOnScreen(), "ordinary control is not shown on the actual display");
    require(label->GetLabel() == text, "original Label text changed while pumping the native display");
    std::printf("CONTROL_NATIVE_OBSERVATIONS panel_paints=%u label_shown=1 label_value_retained=1\n", *paints);
    // The native window's bound callback owns this small counter until its own
    // destruction, so it never captures a local object by reference.
}

void target_constructor(wxPanel& parent) {
    stage_at("fftextctrl_construct");
    admit_assertion_handler("before_fftextctrl_construct");
    auto* target = new Slic3r::GUI::FFTextCtrl(&parent, "", wxSize(320, 160),
        wxBORDER_NONE | wxTE_MULTILINE, "constructor witness");
    // If this backend unexpectedly permits construction, initialize the public
    // limit immediately. There is no pump or edit before this call and no read
    // of the constructor's uninitialized m_max_length.
    target->SetMaxLength(150);
    stage_at("fftextctrl_returned_and_limit_initialized");
    std::printf("TARGET_CONSTRUCTOR_RETURNED public_limit_initialized=1 coverage_credit=0\n");
}
} // namespace

wxIMPLEMENT_APP_NO_MAIN(WitnessApp);

int main(int argc, char** argv) {
    std::setvbuf(stdout, nullptr, _IONBF, 0);
    std::setvbuf(stderr, nullptr, _IONBF, 0);
    bool started = false;
    int result = 0;
    try {
        require(argc == 1, "the diagnostic binary takes no command-line options");
        mode = std::getenv("ORCA_TEXT_CONSTRUCTOR_MODE");
        require(mode && (std::strcmp(mode, "panel_label") == 0 || std::strcmp(mode, "fftextctrl") == 0),
            "the exact diagnostic mode must be supplied by its recorded execution input");
        require(std::setlocale(LC_ALL, "C.UTF-8") != nullptr, "actual C.UTF-8 locale is unavailable");
        wxSetAssertHandler(assertion_observed);
        require(wxEntryStart(argc, argv), "real wxEntryStart failed");
        started = true;
        require(wxTheApp->CallOnInit(), "real wxApp initialization failed");
        stage_at("assertion_admission_after_app_init");
        admit_assertion_handler("after_app_init");
        require(wxPlatformInfo::Get().GetPortIdName().Contains("GTK"), "the proposed diagnostic requires genuine wxGTK");
        std::printf("NATIVE_ENV mode=%s compiled_wx=%s loaded_wx=%s port=%s wx_debug_level=%d ndebug=%d locale=%s\n",
            mode, wxString(wxVERSION_STRING).utf8_str().data(), wxGetLibraryVersionInfo().GetVersionString().utf8_str().data(),
            wxPlatformInfo::Get().GetPortIdName().utf8_str().data(), wxDEBUG_LEVEL,
#ifdef NDEBUG
            1,
#else
            0,
#endif
            std::setlocale(LC_ALL, nullptr));
        stage_at("original_font_initialization");
        Label::Body_14 = Label::sysFont(14);
        Label::Body_10 = Label::sysFont(10);
        require(Label::Body_14.IsOk() && Label::Body_10.IsOk(), "actual original font initialization failed");
        std::printf("ORIGINAL_FONTS body14=%s body10=%s\n", Label::Body_14.GetFaceName().utf8_str().data(),
            Label::Body_10.GetFaceName().utf8_str().data());
        {
            std::unique_ptr<wxFrame> frame(new wxFrame(nullptr, wxID_ANY, "Original constructor diagnostic",
                wxDefaultPosition, wxSize(500, 300)));
            auto* panel = new wxPanel(frame.get());
            panel->SetBackgroundColour(wxColour(231, 233, 235));
            stage_at("hidden_parent_ready");
            require(!frame->IsShown(), "the constructor parent must remain hidden before the target call");
            if (std::strcmp(mode, "panel_label") == 0) ordinary_control(*frame, *panel);
            else target_constructor(*panel);
            stage_at("original_window_destruction");
            wxWeakRef<wxWindow> weak(frame.get());
            frame.reset();
            require(!weak, "ordinary wx window destruction did not complete");
        }
        stage_at("wx_shutdown");
        wxTheApp->OnExit();
        wxEntryCleanup();
        started = false;
        std::printf("DIAGNOSTIC_PROCESS_COMPLETED mode=%s coverage_credit=0\n", mode);
    } catch (const std::exception& error) {
        std::fprintf(stderr, "DIAGNOSTIC_ERROR mode=%s stage=%s message=%s\n", mode ? mode : "missing", stage, error.what());
        result = 4;
    }
    if (started) { wxTheApp->OnExit(); wxEntryCleanup(); }
    return result;
}
