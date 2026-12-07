#include "fixture.hpp"
#include <cairo.h>
#include <chrono>
#include <cstdio>
#include <cstdlib>
#include <filesystem>
#include <functional>
#include <set>
#include <wx/app.h>
#include <wx/dcmemory.h>
#include <wx/dcscreen.h>
#include <wx/evtloop.h>
#include <wx/frame.h>
#include <wx/graphics.h>
#include <wx/image.h>
#include <wx/log.h>
#include <wx/utils.h>
#include <wx/weakref.h>

using namespace button_fixture;
namespace button_fixture {
unsigned cases=0, assertions=0;
void require(bool condition,const char* expression,int line) {
    ++assertions;
    if (!condition) throw std::runtime_error(std::to_string(line)+": "+expression);
}
}

class ButtonTestApp : public wxApp {
public:
    bool OnInit() override { SetExitOnFrameDelete(false); return true; }
};
wxIMPLEMENT_APP_NO_MAIN(ButtonTestApp);

static void native_assert(const wxString& file,int line,const wxString& function,
                          const wxString& condition,const wxString& message) {
    std::fprintf(stderr,"WX_ASSERT: %s:%d %s %s %s\n",file.utf8_str().data(),line,
                 function.utf8_str().data(),condition.utf8_str().data(),message.utf8_str().data());
    std::fflush(stderr); std::exit(3);
}
static void pump() {
    wxTheApp->Yield(true); wxTheApp->ProcessPendingEvents(); wxTheApp->ProcessIdle();
}
static void settle() { for (unsigned n=0;n<12;++n) { pump(); wxMilliSleep(5); } }
static bool until(const std::function<bool()>& condition) {
    const auto deadline=std::chrono::steady_clock::now()+std::chrono::seconds(3);
    do { pump(); if (condition()) return true; wxMilliSleep(5); }
    while (std::chrono::steady_clock::now()<deadline);
    return condition();
}
static void finish(const char* name) { ++cases; std::printf("CASE %s\n",name); std::fflush(stdout); }
struct FrameOwner {
    wxWeakRef<wxFrame> frame;
    FrameOwner():frame(new wxFrame(nullptr,wxID_ANY,"Original button controls",wxPoint(40,40),wxSize(740,460))) {
        frame->SetClientSize(740,460); wxTheApp->SetTopWindow(frame.get());
    }
    ~FrameOwner() { if (frame) { frame->Destroy(); pump(); } }
};

struct Probe {
    static constexpr long marker=142580329;
    unsigned mouse_count=0, focus_count=0, erase_count=0, commands=0;
    wxObject* object=nullptr;
    wxEventType type=wxEVT_NULL;
    int id=wxID_ANY;
    wxObject* command_object=nullptr;
    int command_id=wxID_ANY;
};
static std::shared_ptr<Probe> watch(wxFrame& frame) {
    auto probe=std::make_shared<Probe>();
    auto mouse=[probe](wxMouseEvent& event) {
        if (event.GetTimestamp()!=Probe::marker) { event.Skip(); return; }
        ++probe->mouse_count; probe->object=event.GetEventObject();
        probe->type=event.GetEventType(); probe->id=event.GetId();
    };
    frame.Bind(wxEVT_ENTER_WINDOW,mouse); frame.Bind(wxEVT_LEAVE_WINDOW,mouse);
    frame.Bind(wxEVT_LEFT_DOWN,mouse); frame.Bind(wxEVT_LEFT_UP,mouse);
    auto focus=[probe](wxFocusEvent& event) {
        if (event.GetTimestamp()!=Probe::marker) { event.Skip(); return; }
        ++probe->focus_count; probe->object=event.GetEventObject();
        probe->type=event.GetEventType(); probe->id=event.GetId();
    };
    frame.Bind(wxEVT_SET_FOCUS,focus); frame.Bind(wxEVT_KILL_FOCUS,focus);
    frame.Bind(wxEVT_ERASE_BACKGROUND,[probe](wxEraseEvent& event) {
        if (event.GetTimestamp()!=Probe::marker) { event.Skip(); return; }
        ++probe->erase_count; probe->object=event.GetEventObject(); probe->id=event.GetId();
    });
    frame.Bind(wxEVT_BUTTON,[probe](wxCommandEvent& event) {
        ++probe->commands; probe->command_object=event.GetEventObject(); probe->command_id=event.GetId();
    });
    return probe;
}
static void mouse(wxWindow& control,wxEventType type,Probe& probe) {
    const unsigned before=probe.mouse_count;
    wxMouseEvent event(type); event.SetEventObject(&control); event.SetId(control.GetId());
    event.SetTimestamp(Probe::marker); event.SetPosition(wxPoint(5,5)); event.SetLeftDown(type==wxEVT_LEFT_DOWN);
    event.ResumePropagation(wxEVENT_PROPAGATE_MAX);
    CHECK(control.GetEventHandler()->ProcessEvent(event));
    CHECK(probe.mouse_count==before+1 && probe.object==&control && probe.type==type && probe.id==control.GetId());
}
static void focus(wxWindow& control,wxEventType type,Probe& probe) {
    const unsigned before=probe.focus_count;
    wxFocusEvent event(type,control.GetId()); event.SetEventObject(&control); event.SetTimestamp(Probe::marker);
    event.ResumePropagation(wxEVENT_PROPAGATE_MAX);
    CHECK(control.GetEventHandler()->ProcessEvent(event));
    CHECK(probe.focus_count==before+1 && probe.object==&control && probe.type==type && probe.id==control.GetId());
}
static std::shared_ptr<unsigned> watch_paint(wxWindow& control) {
    auto count=std::make_shared<unsigned>(0);
    control.Bind(wxEVT_PAINT,[count](wxPaintEvent& event){ ++*count; event.Skip(); });
    return count;
}
static wxImage capture(wxWindow& control,const std::shared_ptr<unsigned>& count) {
    const unsigned before=*count;
    control.Refresh(); control.Update();
    CHECK(until([&]{return *count>before;}));
    // A paint callback can precede GTK's presentation of its backing surface.
    // Process the native frame clock before observing the X11 screen pixels.
    settle();
    // A display round trip occurs through a genuine screen-to-memory blit.
    const wxPoint point=control.ClientToScreen(wxPoint(0,0)); const wxSize size=control.GetClientSize();
    CHECK(point.x>=0 && point.y>=0 && size.x>0 && size.y>0);
    wxBitmap bitmap(size.x,size.y,24); CHECK(bitmap.IsOk());
    wxScreenDC screen; wxMemoryDC destination(bitmap);
    wxGraphicsContext* graphics=screen.GetGraphicsContext();
    if (!graphics || !graphics->GetNativeContext())
        throw std::runtime_error("screen capture has no native Cairo context");
    auto* context=static_cast<cairo_t*>(graphics->GetNativeContext());
    if (cairo_status(context)!=CAIRO_STATUS_SUCCESS)
        throw std::runtime_error("screen capture has an invalid Cairo context");
    cairo_surface_t* surface=cairo_get_target(context);
    if (cairo_surface_status(surface)!=CAIRO_STATUS_SUCCESS)
        throw std::runtime_error("screen capture has an invalid Cairo target");
    cairo_surface_flush(surface);
    cairo_surface_mark_dirty(surface);
    CHECK(destination.Blit(0,0,size.x,size.y,&screen,point.x,point.y));
    destination.SelectObject(wxNullBitmap);
    wxImage image=bitmap.ConvertToImage(); CHECK(image.IsOk());
    const char* directory=std::getenv("BUTTON_CAPTURE_DIR"); CHECK(directory!=nullptr);
    std::filesystem::create_directories(directory);
    static unsigned serial=0; char filename[64];
    std::snprintf(filename,sizeof(filename),"%03u-window-%d.png",++serial,control.GetId());
    const auto path=std::filesystem::path(directory)/filename;
    CHECK(image.SaveFile(wxString::FromUTF8(path.string()),wxBITMAP_TYPE_PNG));
    return image;
}
static wxColour pixel(const wxImage& image,int x,int y) {
    return wxColour(image.GetRed(x,y),image.GetGreen(x,y),image.GetBlue(x,y));
}
static bool has_ink(const wxImage& image,const wxColour& expected) {
    unsigned pixels=0;
    for (int y=12;y<image.GetHeight()-12;++y)
        for (int x=16;x<image.GetWidth()-16;++x) {
            const wxColour color=pixel(image,x,y);
            if (std::abs(int(color.Red())-int(expected.Red()))<=3 &&
                std::abs(int(color.Green())-int(expected.Green()))<=3 &&
                std::abs(int(color.Blue())-int(expected.Blue()))<=3) ++pixels;
        }
    return pixels>=12;
}
struct Palette {
    wxColour font, border, background;
};
static const Palette normal{wxColour(211,23,41),wxColour(27,41,53),wxColour(245,230,210)};
static const Palette hover{wxColour(19,167,67),wxColour(61,79,97),wxColour(215,239,225)};
static const Palette press{wxColour(37,59,211),wxColour(101,119,137),wxColour(223,227,249)};
static const Palette disabled{wxColour(171,31,181),wxColour(141,159,177),wxColour(234,221,239)};
static void set_palette(FFButton& text) {
    text.SetFontColor(normal.font); text.SetFontHoverColor(hover.font);
    text.SetFontPressColor(press.font); text.SetFontDisableColor(disabled.font);
    text.SetBorderColor(normal.border); text.SetBorderHoverColor(hover.border);
    text.SetBorderPressColor(press.border); text.SetBorderDisableColor(disabled.border);
    text.SetBGColor(normal.background); text.SetBGHoverColor(hover.background);
    text.SetBGPressColor(press.background); text.SetBGDisableColor(disabled.background);
}
static void expect_text(FFButton& text,const std::shared_ptr<unsigned>& paints,const Palette& state) {
    const wxImage image=capture(text,paints);
    CHECK(pixel(image,12,12)==state.background);
    CHECK(pixel(image,2,image.GetHeight()/2)==state.border);
    CHECK(has_ink(image,state.font));
}
static void expect_icon(FFPushButton& icon,const std::shared_ptr<unsigned>& paints,const std::string& name) {
    const wxImage image=capture(icon,paints); const auto color=icon_color(name);
    const wxColour expected(color[0],color[1],color[2]);
    CHECK(pixel(image,2,2)==expected && pixel(image,12,12)==expected);
}

static void suite(bool full_fixture) {
    FrameOwner owner; const wxColour parent_color(17,23,31); owner.frame->SetBackgroundColour(parent_color);
    const wxString unicode=wxString::FromUTF8(u8"按钮-猫-🔧");
    auto& text=*new FFButton(owner.frame.get(),1001,unicode,0,true);
    auto& rounded=*new FFButton(owner.frame.get(),1002,"",20,true);
    auto& borderless=*new FFButton(owner.frame.get(),1003,"",0,false);
    auto& icon=*new FFPushButton(owner.frame.get(),1004,"fixture-normal","fixture-hover","fixture-press","fixture-disable",14);
    CHECK(text.GetParent()==owner.frame.get() && icon.GetParent()==owner.frame.get());
    CHECK(text.GetId()==1001 && icon.GetId()==1004 && text.GetLabel()==unicode && icon.GetLabel().empty());
    CHECK((text.GetWindowStyleFlag() & wxBORDER_MASK)==wxBORDER_NONE);
    CHECK(text.GetBackgroundColour()==parent_color);
    CHECK(text.IsEnabled() && icon.IsEnabled());
    CHECK(icon.GetMinSize()==wxSize(icon.FromDIP(21),icon.FromDIP(21)) && icon.GetMaxSize()==icon.GetMinSize());
    CHECK(icon_calls.size()==4);
    const std::array<std::string,4> names{"fixture-normal","fixture-hover","fixture-press","fixture-disable"};
    for (unsigned i=0;i<names.size();++i) {
        const auto& call=icon_calls[i];
        CHECK(call.name==names[i] && call.window==&icon && call.pixels==14);
        CHECK(!call.grayscale && call.new_color.empty() && !call.menu_bitmap && !call.resize && !call.bitmap2 && call.array_new_color.empty());
    }
    finish("constructors_forward_identity_background_and_icon_requests");

    text.SetFont(wxFont(wxFontInfo(24).Family(wxFONTFAMILY_SWISS).Bold()));
    wxScreenDC metric; metric.SetFont(text.GetFont());
    const wxString label="MMMM"; const wxSize extent=metric.GetTextExtent(label);
    text.SetLabel(label);
    CHECK(text.GetLabel()==label && text.GetMinSize()==extent+wxSize(text.FromDIP(32),text.FromDIP(12)));
    text.SetLabel(label,500,120); CHECK(text.GetMinSize()==wxSize(500,120));
    text.SetLabel(label,0,0); CHECK(text.GetMinSize()==extent+wxSize(text.FromDIP(32),text.FromDIP(12)));
    text.SetLabel(label,500,13,120,7); CHECK(text.GetMinSize()==wxSize(500,120));
    text.SetLabel(label,0,13,0,7); CHECK(text.GetMinSize()==extent+wxSize(26,14));
    text.SetLabel(""); CHECK(text.GetLabel().empty());
    text.SetLabel(label); CHECK(text.GetLabel()==label);
    finish("label_overloads_preserve_text_and_apply_padding_and_minimum_clamps");

    text.SetSize(30,30,240,84); rounded.SetSize(30,160,180,84); borderless.SetSize(260,160,180,84);
    icon.SetSize(30,300,icon.FromDIP(21),icon.FromDIP(21));
    set_palette(text); text.SetBorderWidth(6);
    const wxColour extra_fill(217,157,79); rounded.SetBGUniformColor(extra_fill); borderless.SetBGUniformColor(extra_fill);
    auto probe=watch(*owner.frame);
    auto text_paints=watch_paint(text), round_paints=watch_paint(rounded), borderless_paints=watch_paint(borderless), icon_paints=watch_paint(icon);
    owner.frame->Show(); settle();
    CHECK(owner.frame->IsShownOnScreen() && text.IsShownOnScreen() && icon.IsShownOnScreen());
    mouse(text,wxEVT_LEAVE_WINDOW,*probe); mouse(icon,wxEVT_LEFT_UP,*probe); mouse(icon,wxEVT_LEAVE_WINDOW,*probe);
    expect_text(text,text_paints,normal);
    const auto round_image=capture(rounded,round_paints); const auto plain_image=capture(borderless,borderless_paints);
    CHECK(pixel(round_image,0,0)==parent_color && pixel(round_image,90,42)==extra_fill);
    CHECK(pixel(plain_image,0,42)==extra_fill && pixel(plain_image,90,42)==extra_fill);
    finish("real_frame_paints_normal_text_empty_rounded_and_borderless_controls");

    mouse(text,wxEVT_ENTER_WINDOW,*probe); expect_text(text,text_paints,hover);
    mouse(text,wxEVT_LEFT_DOWN,*probe); expect_text(text,text_paints,press);
    mouse(text,wxEVT_ENTER_WINDOW,*probe); expect_text(text,text_paints,press);
    mouse(text,wxEVT_LEFT_UP,*probe); expect_text(text,text_paints,hover);
    mouse(text,wxEVT_LEFT_DOWN,*probe); mouse(text,wxEVT_LEAVE_WINDOW,*probe); expect_text(text,text_paints,normal);
    finish("text_mouse_handlers_prioritize_press_clear_on_leave_and_propagate");

    CHECK(text.Enable(false)); CHECK(!text.IsEnabled()); CHECK(!text.Enable(false));
    expect_text(text,text_paints,disabled);
    CHECK(text.Enable(true)); CHECK(text.IsEnabled()); CHECK(!text.Enable(true));
    expect_text(text,text_paints,normal);
    text.SetEnable(false); CHECK(text.IsEnabled()); expect_text(text,text_paints,disabled);
    mouse(text,wxEVT_ENTER_WINDOW,*probe); mouse(text,wxEVT_LEFT_DOWN,*probe); expect_text(text,text_paints,disabled);
    text.SetEnable(true); expect_text(text,text_paints,press);
    mouse(text,wxEVT_LEAVE_WINDOW,*probe); expect_text(text,text_paints,normal);
    finish("native_and_soft_enable_preserve_return_values_and_disabled_precedence");

    const Palette uniform{wxColour(213,11,197),wxColour(17,193,181),wxColour(231,237,241)};
    text.SetFontUniformColor(uniform.font); text.SetBorderUniformColor(uniform.border); text.SetBGUniformColor(uniform.background);
    expect_text(text,text_paints,uniform);
    mouse(text,wxEVT_ENTER_WINDOW,*probe); expect_text(text,text_paints,uniform);
    mouse(text,wxEVT_LEFT_DOWN,*probe); expect_text(text,text_paints,uniform);
    text.SetEnable(false); expect_text(text,text_paints,uniform);
    text.SetEnable(true); mouse(text,wxEVT_LEAVE_WINDOW,*probe); set_palette(text);
    finish("uniform_color_setters_replace_all_four_visible_states");

    text.SetBorderWidth(0); auto no_border=capture(text,text_paints);
    CHECK(pixel(no_border,2,no_border.GetHeight()/2)==normal.background);
    text.SetBorderWidth(8); auto wide_border=capture(text,text_paints);
    CHECK(pixel(wide_border,6,wide_border.GetHeight()/2)==normal.border);
    text.SetBorderWidth(6);
    finish("border_width_zero_removes_outline_and_explicit_width_changes_pixels");

    settle();
    const unsigned commands_before=probe->commands;
    mouse(text,wxEVT_LEFT_UP,*probe);
    CHECK(probe->commands==commands_before);
    CHECK(until([&]{return probe->commands==commands_before+1;}));
    CHECK(probe->command_object==&text && probe->command_id==text.GetId());
    text.SetEnable(false); const unsigned soft_before=probe->commands;
    mouse(text,wxEVT_LEFT_UP,*probe);
    CHECK(probe->commands==soft_before);
    CHECK(until([&]{return probe->commands==soft_before+1;}));
    CHECK(probe->command_object==&text && probe->command_id==text.GetId());
    text.SetEnable(true);
    finish("release_queues_command_identity_without_press_even_when_soft_disabled");

    focus(text,wxEVT_SET_FOCUS,*probe); focus(text,wxEVT_KILL_FOCUS,*probe);
    const unsigned erase_before=probe->erase_count;
    wxEraseEvent erase(text.GetId()); erase.SetEventObject(&text); erase.SetTimestamp(Probe::marker);
    erase.ResumePropagation(wxEVENT_PROPAGATE_MAX);
    CHECK(text.GetEventHandler()->ProcessEvent(erase));
    CHECK(probe->erase_count==erase_before+1 && probe->object==&text && probe->id==text.GetId());
    finish("text_focus_and_erase_handlers_propagate_original_events");

    if (full_fixture) {
    expect_icon(icon,icon_paints,"fixture-normal");
    mouse(icon,wxEVT_ENTER_WINDOW,*probe); expect_icon(icon,icon_paints,"fixture-hover");
    mouse(icon,wxEVT_LEFT_DOWN,*probe); expect_icon(icon,icon_paints,"fixture-press");
    mouse(icon,wxEVT_ENTER_WINDOW,*probe); expect_icon(icon,icon_paints,"fixture-press");
    mouse(icon,wxEVT_LEAVE_WINDOW,*probe); expect_icon(icon,icon_paints,"fixture-press");
    mouse(icon,wxEVT_LEFT_UP,*probe); expect_icon(icon,icon_paints,"fixture-normal");
    mouse(icon,wxEVT_ENTER_WINDOW,*probe); mouse(icon,wxEVT_LEFT_DOWN,*probe); mouse(icon,wxEVT_LEFT_UP,*probe);
    expect_icon(icon,icon_paints,"fixture-hover");
    mouse(icon,wxEVT_LEAVE_WINDOW,*probe);
    finish("icon_handlers_select_real_bitmaps_and_retain_press_on_leave");

    CHECK(icon.Enable(false)); expect_icon(icon,icon_paints,"fixture-disable");
    CHECK(icon.Enable(true)); expect_icon(icon,icon_paints,"fixture-normal");
    focus(icon,wxEVT_SET_FOCUS,*probe); focus(icon,wxEVT_KILL_FOCUS,*probe);
    expect_icon(icon,icon_paints,"fixture-normal");
    CHECK(icon_calls.size()==4);
    finish("icon_native_disable_and_focus_handlers_keep_expected_bitmap");

    }

    std::vector<wxWindow*> windows{owner.frame.get(),&text,&rounded,&borderless,&icon};
    std::vector<wxWeakRef<wxWindow>> weak; auto destroyed=std::make_shared<std::set<wxWindow*>>();
    for (auto* window:windows) {
        weak.emplace_back(window);
        window->Bind(wxEVT_DESTROY,[destroyed,window](wxWindowDestroyEvent& event){
            if (event.GetEventObject()==window) destroyed->insert(window); event.Skip();
        });
    }
    text.Refresh(); icon.Refresh(); owner.frame->Destroy();
    CHECK(until([&]{for (const auto& item:weak) if (item) return false; return true;}));
    CHECK(destroyed->size()==windows.size()); CHECK(!owner.frame);
    finish("native_parent_destruction_releases_all_controls_and_queued_paints");
}

int main(int argc,char** argv) {
    wxSetAssertHandler(native_assert);
    if (!wxEntryStart(argc,argv)) { std::fprintf(stderr,"FAIL button_controls: wxEntryStart failed\n"); return 2; }
    wxLog::SetActiveTarget(new wxLogStderr);
    if (!wxTheApp->CallOnInit()) { wxEntryCleanup(); return 2; }
    wxInitAllImageHandlers(); int result=0;
    {
        wxEventLoop loop; wxEventLoopActivator active(&loop);
        try {
            const wxSize size=wxGetDisplaySize(); const char* display=std::getenv("DISPLAY");
            std::printf("NATIVE_ENV wx=%s display=%s screen=%dx%d depth=%d\n",wxString(wxVERSION_STRING).utf8_str().data(),
                        display ? display : "",size.x,size.y,wxDisplayDepth());
            CHECK(size.x>=900 && size.y>=600 && wxDisplayDepth()==24);
            const char* requested=std::getenv("BUTTON_TEST_PROFILE");
            const std::string selection=requested ? requested : "";
            if (selection!="linux-text-subset" && selection!="full")
                throw std::runtime_error("BUTTON_TEST_PROFILE must explicitly select linux-text-subset or full");
            const bool full_fixture=selection=="full";
            std::printf("PROFILE button_controls selection=%s selected_cases=%u full_fixture_selected=%s\n",
                        selection.c_str(),full_fixture ? 12u : 10u,full_fixture ? "true" : "false");
            std::fflush(stdout);
            suite(full_fixture); pump(); std::printf("PASS button_controls cases=%u assertions=%u\n",cases,assertions);
        } catch (const std::exception& error) { std::fprintf(stderr,"FAIL button_controls: %s\n",error.what()); result=1; }
    }
    wxTheApp->OnExit(); wxEntryCleanup(); return result;
}
