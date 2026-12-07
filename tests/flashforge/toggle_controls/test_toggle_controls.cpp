#include "FFToggleButton.hpp"
#include <array>
#include <chrono>
#include <cstdio>
#include <cstdlib>
#include <functional>
#include <memory>
#include <set>
#include <stdexcept>
#include <string>
#include <vector>
#include <wx/app.h>
#include <wx/evtloop.h>
#include <wx/frame.h>
#include <wx/image.h>
#include <wx/log.h>
#include <wx/utils.h>
#include <wx/weakref.h>

namespace {
unsigned cases=0, assertions=0;
void require(bool condition,const char* expression,int line) {
    ++assertions;
    if (!condition) throw std::runtime_error(std::to_string(line)+": "+expression);
}
#define CHECK(expression) require(bool(expression),#expression,__LINE__)
}

class ToggleTestApp : public wxApp {
public:
    bool OnInit() override { SetExitOnFrameDelete(false); return true; }
};
wxIMPLEMENT_APP_NO_MAIN(ToggleTestApp);

static void native_assert(const wxString& file,int line,const wxString& function,
                          const wxString& condition,const wxString& message) {
    std::fprintf(stderr,"WX_ASSERT: %s:%d %s %s %s\n",file.utf8_str().data(),line,
                 function.utf8_str().data(),condition.utf8_str().data(),message.utf8_str().data());
    std::fflush(stderr);
    std::exit(3);
}
static void pump() {
    wxTheApp->Yield(true);
    wxTheApp->ProcessPendingEvents();
    wxTheApp->ProcessIdle();
}
static void settle() {
    for (unsigned n=0;n<12;++n) { pump(); wxMilliSleep(5); }
}
static bool until(const std::function<bool()>& condition) {
    const auto deadline=std::chrono::steady_clock::now()+std::chrono::seconds(3);
    do {
        pump();
        if (condition()) return true;
        wxMilliSleep(5);
    } while (std::chrono::steady_clock::now()<deadline);
    return condition();
}
static void finish(const char* name) {
    ++cases; std::printf("CASE %s\n",name); std::fflush(stdout);
}

struct FrameOwner {
    wxWeakRef<wxFrame> frame;
    FrameOwner():frame(new wxFrame(nullptr,wxID_ANY,"Original toggle controls",wxPoint(40,40),wxSize(520,280))) {
        frame->SetClientSize(520,280); wxTheApp->SetTopWindow(frame.get());
    }
    ~FrameOwner() { if (frame) { frame->Destroy(); pump(); } }
};

// A real parent event handler observes propagation after the original lambda.
// Only explicitly marked constructed events count. Real GTK events are ignored.
// Mouse events request propagation because wxMouseEvent does not do so by default.
struct PropagationProbe {
    static constexpr long marker=142580321;
    unsigned mouse_count=0, command_count=0;
    wxObject* last_object=nullptr;
    wxEventType last_type=wxEVT_NULL;
    int last_id=wxID_ANY, last_int=-1;
};
static std::shared_ptr<PropagationProbe> watch_propagation(wxFrame& frame) {
    auto probe=std::make_shared<PropagationProbe>();
    auto mouse=[probe](wxMouseEvent& event) {
        if (event.GetTimestamp()!=PropagationProbe::marker) { event.Skip(); return; }
        ++probe->mouse_count;
        probe->last_object=event.GetEventObject(); probe->last_type=event.GetEventType(); probe->last_id=event.GetId();
    };
    frame.Bind(wxEVT_ENTER_WINDOW,mouse);
    frame.Bind(wxEVT_LEAVE_WINDOW,mouse);
    frame.Bind(wxEVT_LEFT_DOWN,mouse);
    frame.Bind(wxEVT_LEFT_UP,mouse);
    frame.Bind(wxEVT_TOGGLEBUTTON,[probe](wxCommandEvent& event) {
        if (event.GetTimestamp()!=PropagationProbe::marker) { event.Skip(); return; }
        ++probe->command_count;
        probe->last_object=event.GetEventObject(); probe->last_type=event.GetEventType();
        probe->last_id=event.GetId(); probe->last_int=event.GetInt();
    });
    return probe;
}
static void mouse(wxWindow& control,wxEventType type,PropagationProbe& probe) {
    const unsigned before=probe.mouse_count;
    wxMouseEvent event(type);
    event.SetEventObject(&control); event.SetId(control.GetId());
    event.SetTimestamp(PropagationProbe::marker);
    event.SetPosition(wxPoint(5,5)); event.SetLeftDown(type==wxEVT_LEFT_DOWN);
    event.ResumePropagation(wxEVENT_PROPAGATE_MAX);
    CHECK(control.GetEventHandler()->ProcessEvent(event));
    CHECK(probe.mouse_count==before+1 && probe.last_object==&control && probe.last_type==type && probe.last_id==control.GetId());
}
static void toggle(wxWindow& control,int payload,PropagationProbe& probe) {
    const unsigned before=probe.command_count;
    wxCommandEvent event(wxEVT_TOGGLEBUTTON,control.GetId());
    event.SetEventObject(&control); event.SetInt(payload); event.SetTimestamp(PropagationProbe::marker);
    CHECK(control.GetEventHandler()->ProcessEvent(event));
    CHECK(probe.command_count==before+1 && probe.last_object==&control && probe.last_type==wxEVT_TOGGLEBUTTON && probe.last_id==control.GetId() && probe.last_int==payload);
}
static wxBitmap colored_bitmap(const wxColour& color) {
    wxImage image(13,9);
    CHECK(image.IsOk());
    image.SetRGB(wxRect(0,0,13,9),color.Red(),color.Green(),color.Blue());
    wxBitmap bitmap(image,24); CHECK(bitmap.IsOk()); return bitmap;
}
static wxColour bitmap_color(const FFBitmapToggleButton& control) {
    const wxBitmap bitmap=control.GetBitmap();
    CHECK(bitmap.IsOk());
    const wxImage image=bitmap.ConvertToImage();
    CHECK(image.IsOk() && image.GetWidth()==13 && image.GetHeight()==9);
    const wxColour first(image.GetRed(0,0),image.GetGreen(0,0),image.GetBlue(0,0));
    const wxColour last(image.GetRed(12,8),image.GetGreen(12,8),image.GetBlue(12,8));
    CHECK(first==last);
    return first;
}

static void suite() {
    FrameOwner owner;
    const wxColour background(31,47,63);
    owner.frame->SetBackgroundColour(background);
    const wxString label=wxString::FromUTF8(u8"切换-猫-🔧");
    auto& text=*new FFToggleButton(owner.frame.get(),label,1001);
    auto& bitmap=*new FFBitmapToggleButton(owner.frame.get(),1002,wxPoint(20,90),wxSize(140,60));
    CHECK(text.GetParent()==owner.frame.get() && bitmap.GetParent()==owner.frame.get());
    CHECK(text.GetId()==1001 && bitmap.GetId()==1002);
    CHECK(text.GetLabel()==label);
    CHECK(bitmap.GetPosition()==wxPoint(20,90) && bitmap.GetSize()==wxSize(140,60));
    CHECK((text.GetWindowStyleFlag() & wxBORDER_MASK)==wxBORDER_NONE);
    CHECK((bitmap.GetWindowStyleFlag() & wxBORDER_MASK)==wxBORDER_NONE);
    CHECK(text.GetBackgroundColour()==background && bitmap.GetBackgroundColour()==background);
    CHECK(!text.GetValue() && !bitmap.GetValue());
    CHECK(text.GetForegroundColour()==wxColour("#999999"));
    CHECK(!bitmap.GetBitmap().IsOk());
    text.SetSize(20,20,240,50);
    auto probe=watch_propagation(*owner.frame);
    finish("constructors_forward_identity_label_geometry_and_parent_background");

    const wxColour normal(11,21,31), normal_hover(42,52,62), normal_press(73,83,93);
    const wxColour selected(104,114,124), selected_hover(135,145,155), selected_press(166,176,186);
    const wxColour original_foreground=text.GetForegroundColour();
    text.setNormalColor(normal); CHECK(text.GetForegroundColour()==original_foreground);
    text.setNormalHoverColor(normal_hover); CHECK(text.GetForegroundColour()==original_foreground);
    text.setNormalPressColor(normal_press); CHECK(text.GetForegroundColour()==original_foreground);
    text.setSelectColor(selected); CHECK(text.GetForegroundColour()==original_foreground);
    text.setSelectHoverColor(selected_hover); CHECK(text.GetForegroundColour()==original_foreground);
    text.setSelectPressColor(selected_press); CHECK(text.GetForegroundColour()==original_foreground);
    text.SetValue(false);
    CHECK(!text.GetValue() && text.GetForegroundColour()==normal);
    finish("color_setters_defer_visible_changes_until_setvalue_refresh");

    // All bitmap states are initialized before exposing a real window to GTK.
    // No null parent, null private owner or reconstructed private state is used.
    const wxBitmap b_normal=colored_bitmap(normal), b_hover=colored_bitmap(normal_hover), b_press=colored_bitmap(normal_press);
    const wxBitmap b_selected=colored_bitmap(selected), b_selected_hover=colored_bitmap(selected_hover), b_selected_press=colored_bitmap(selected_press);
    bitmap.setNormalBitmap(b_normal); CHECK(!bitmap.GetBitmap().IsOk());
    bitmap.setNormalHoverBitmap(b_hover); CHECK(!bitmap.GetBitmap().IsOk());
    bitmap.setNormalPressBitmap(b_press); CHECK(!bitmap.GetBitmap().IsOk());
    bitmap.setSelectBitmap(b_selected); CHECK(!bitmap.GetBitmap().IsOk());
    bitmap.setSelectHoverBitmap(b_selected_hover); CHECK(!bitmap.GetBitmap().IsOk());
    bitmap.setSelectPressBitmap(b_selected_press); CHECK(!bitmap.GetBitmap().IsOk());
    bitmap.SetValue(false);
    CHECK(!bitmap.GetValue() && bitmap_color(bitmap)==normal);
    owner.frame->Show(); settle();
    CHECK(owner.frame->IsShownOnScreen() && text.IsShownOnScreen() && bitmap.IsShownOnScreen());
    // Reset through real bound handlers after any initial GTK pointer events.
    mouse(text,wxEVT_LEAVE_WINDOW,*probe); mouse(bitmap,wxEVT_LEAVE_WINDOW,*probe);
    CHECK(text.GetForegroundColour()==normal && bitmap_color(bitmap)==normal);
    finish("bitmap_setters_defer_visible_changes_and_real_frame_is_shown");

    mouse(text,wxEVT_ENTER_WINDOW,*probe); CHECK(text.GetForegroundColour()==normal_hover);
    mouse(text,wxEVT_LEFT_DOWN,*probe); CHECK(text.GetForegroundColour()==normal_press);
    mouse(text,wxEVT_ENTER_WINDOW,*probe); CHECK(text.GetForegroundColour()==normal_press);
    mouse(text,wxEVT_LEFT_UP,*probe); CHECK(text.GetForegroundColour()==normal_hover);
    mouse(text,wxEVT_LEFT_DOWN,*probe); CHECK(text.GetForegroundColour()==normal_press);
    mouse(text,wxEVT_LEAVE_WINDOW,*probe); CHECK(text.GetForegroundColour()==normal);
    mouse(text,wxEVT_LEFT_UP,*probe); CHECK(text.GetForegroundColour()==normal);
    CHECK(!text.GetValue());
    finish("text_mouse_handlers_prioritize_press_reset_on_leave_and_propagate");

    text.SetValue(true); CHECK(text.GetValue() && text.GetForegroundColour()==selected);
    mouse(text,wxEVT_ENTER_WINDOW,*probe); CHECK(text.GetForegroundColour()==selected_hover);
    mouse(text,wxEVT_LEFT_DOWN,*probe); CHECK(text.GetForegroundColour()==selected_press);
    text.SetValue(false); CHECK(!text.GetValue() && text.GetForegroundColour()==normal_press);
    text.SetValue(true); CHECK(text.GetValue() && text.GetForegroundColour()==selected_press);
    mouse(text,wxEVT_LEFT_UP,*probe); CHECK(text.GetForegroundColour()==selected_hover);
    mouse(text,wxEVT_LEFT_DOWN,*probe); CHECK(text.GetForegroundColour()==selected_press);
    mouse(text,wxEVT_LEAVE_WINDOW,*probe); CHECK(text.GetForegroundColour()==selected);
    mouse(text,wxEVT_LEFT_UP,*probe); CHECK(text.GetForegroundColour()==selected);
    finish("text_selected_states_and_setvalue_refresh_preserve_mouse_flags");

    // Public base setters emulate the native toolkit setting its actual value
    // before dispatching a command event. Event payload deliberately disagrees.
    const wxColour changed_selected(197,207,217), changed_normal(218,228,238);
    text.setSelectColor(changed_selected); CHECK(text.GetForegroundColour()==selected);
    text.wxToggleButton::SetValue(true); toggle(text,0,*probe);
    CHECK(text.GetValue() && text.GetForegroundColour()==changed_selected);
    text.setNormalColor(changed_normal); CHECK(text.GetForegroundColour()==changed_selected);
    text.wxToggleButton::SetValue(false); toggle(text,1,*probe);
    CHECK(!text.GetValue() && text.GetForegroundColour()==changed_normal);
    finish("text_toggle_handler_refreshes_actual_value_and_propagates_payload");

    mouse(bitmap,wxEVT_ENTER_WINDOW,*probe); CHECK(bitmap_color(bitmap)==normal_hover);
    mouse(bitmap,wxEVT_LEFT_DOWN,*probe); CHECK(bitmap_color(bitmap)==normal_press);
    mouse(bitmap,wxEVT_ENTER_WINDOW,*probe); CHECK(bitmap_color(bitmap)==normal_press);
    mouse(bitmap,wxEVT_LEFT_UP,*probe); CHECK(bitmap_color(bitmap)==normal_hover);
    mouse(bitmap,wxEVT_LEFT_DOWN,*probe); CHECK(bitmap_color(bitmap)==normal_press);
    mouse(bitmap,wxEVT_LEAVE_WINDOW,*probe); CHECK(bitmap_color(bitmap)==normal);
    mouse(bitmap,wxEVT_LEFT_UP,*probe); CHECK(bitmap_color(bitmap)==normal);
    CHECK(!bitmap.GetValue());
    finish("bitmap_mouse_handlers_prioritize_press_reset_on_leave_and_propagate");

    bitmap.SetValue(true); CHECK(bitmap.GetValue() && bitmap_color(bitmap)==selected);
    mouse(bitmap,wxEVT_ENTER_WINDOW,*probe); CHECK(bitmap_color(bitmap)==selected_hover);
    // This is current source behavior: selected press uses the selected bitmap.
    mouse(bitmap,wxEVT_LEFT_DOWN,*probe); CHECK(bitmap_color(bitmap)==selected);
    bitmap.SetValue(false); CHECK(!bitmap.GetValue() && bitmap_color(bitmap)==normal_press);
    bitmap.SetValue(true); CHECK(bitmap.GetValue() && bitmap_color(bitmap)==selected);
    mouse(bitmap,wxEVT_LEFT_UP,*probe); CHECK(bitmap_color(bitmap)==selected_hover);
    mouse(bitmap,wxEVT_LEFT_DOWN,*probe); CHECK(bitmap_color(bitmap)==selected);
    mouse(bitmap,wxEVT_LEAVE_WINDOW,*probe); CHECK(bitmap_color(bitmap)==selected);
    mouse(bitmap,wxEVT_LEFT_UP,*probe); CHECK(bitmap_color(bitmap)==selected);
    finish("bitmap_selected_press_uses_selected_bitmap_and_setvalue_preserves_flags");

    const wxBitmap b_changed_selected=colored_bitmap(changed_selected), b_changed_normal=colored_bitmap(changed_normal);
    bitmap.setSelectBitmap(b_changed_selected); CHECK(bitmap_color(bitmap)==selected);
    bitmap.wxToggleButton::SetValue(true); toggle(bitmap,0,*probe);
    CHECK(bitmap.GetValue() && bitmap_color(bitmap)==changed_selected);
    bitmap.setNormalBitmap(b_changed_normal); CHECK(bitmap_color(bitmap)==changed_selected);
    bitmap.wxToggleButton::SetValue(false); toggle(bitmap,1,*probe);
    CHECK(!bitmap.GetValue() && bitmap_color(bitmap)==changed_normal);
    finish("bitmap_toggle_handler_refreshes_actual_value_and_propagates_payload");

    std::vector<wxWindow*> windows{owner.frame.get(),&text,&bitmap};
    std::vector<wxWeakRef<wxWindow>> weak;
    auto destroyed=std::make_shared<std::set<wxWindow*>>();
    for (auto* window:windows) {
        weak.emplace_back(window);
        window->Bind(wxEVT_DESTROY,[destroyed,window](wxWindowDestroyEvent& event) {
            if (event.GetEventObject()==window) destroyed->insert(window);
            event.Skip();
        });
    }
    text.Refresh(); bitmap.Refresh();
    owner.frame->Destroy();
    CHECK(until([&]{for (const auto& item:weak) if (item) return false; return true;}));
    CHECK(destroyed->size()==windows.size()); CHECK(!owner.frame);
    finish("native_parent_destruction_releases_both_controls_and_queued_paints");
}

int main(int argc,char** argv) {
    wxSetAssertHandler(native_assert);
    if (!wxEntryStart(argc,argv)) { std::fprintf(stderr,"FAIL toggle_controls: wxEntryStart failed\n"); return 2; }
    wxLog::SetActiveTarget(new wxLogStderr);
    if (!wxTheApp->CallOnInit()) { wxEntryCleanup(); return 2; }
    int result=0;
    {
        wxEventLoop loop; wxEventLoopActivator active(&loop);
        try {
            const wxSize display_size=wxGetDisplaySize(); const char* display=std::getenv("DISPLAY");
            std::printf("NATIVE_ENV wx=%s display=%s screen=%dx%d depth=%d\n",wxString(wxVERSION_STRING).utf8_str().data(),
                        display ? display : "",display_size.x,display_size.y,wxDisplayDepth());
            CHECK(display_size.x>=900 && display_size.y>=600 && wxDisplayDepth()==24);
            suite(); pump();
            std::printf("PASS toggle_controls cases=%u assertions=%u\n",cases,assertions);
        } catch (const std::exception& error) {
            std::fprintf(stderr,"FAIL toggle_controls: %s\n",error.what()); result=1;
        }
    }
    wxTheApp->OnExit(); wxEntryCleanup(); return result;
}
