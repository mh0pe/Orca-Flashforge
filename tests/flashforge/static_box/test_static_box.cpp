#include "fixture.hpp"
#include "capture.hpp"
#include <cstdio>
#include <cstring>
#include <wx/debug.h>
#include <wx/dcclient.h>
#include <wx/evtloop.h>
#include <wx/frame.h>
#include <wx/log.h>
#include <wx/panel.h>
#include <wx/weakref.h>

namespace static_box_fixture {
unsigned cases=0, assertions=0;
void require(bool condition,const char* expression,int line) {
    ++assertions;
    if (!condition) throw std::runtime_error(std::to_string(line)+": "+expression);
}
}
using namespace static_box_fixture;
struct HarnessFailure : std::runtime_error { using std::runtime_error::runtime_error; };
static void admit(bool condition,const char* message) { if (!condition) throw HarnessFailure(message); }
class StaticBoxTestApp : public wxApp {
public:
    bool OnInit() override { SetExitOnFrameDelete(false); return true; }
};
wxIMPLEMENT_APP_NO_MAIN(StaticBoxTestApp);
static void native_assert(const wxString& file,int line,const wxString& function,
                          const wxString& condition,const wxString& message) {
    std::fprintf(stderr,"WX_ASSERT: %s:%d %s %s %s\n",file.utf8_str().data(),line,
                 function.utf8_str().data(),condition.utf8_str().data(),message.utf8_str().data());
    std::fflush(stderr); std::exit(3);
}
static void assertion_admission(const char* checkpoint) {
#if wxDEBUG_LEVEL > 0
    admit(wxTheAssertHandler==native_assert,"The actual wx assertion handler changed");
    std::printf("ASSERTION_ADMITTED checkpoint=%s wx_debug_level=%d handler_exact=1\n",checkpoint,wxDEBUG_LEVEL);
    std::fflush(stdout);
#else
    (void)checkpoint;
    throw HarnessFailure("This selected profile requires genuine enabled wx assertion support");
#endif
}
static void finish(const char* name) {
    static unsigned previous=0;
    ++cases;
    std::printf("CASE %s\nCASE_ASSERTIONS %s %u\n",name,name,assertions-previous);
    previous=assertions; std::fflush(stdout);
}
struct Owner {
    wxWeakRef<wxFrame> frame;
    Owner():frame(new wxFrame(nullptr,wxID_ANY,"Original StaticBox",wxPoint(40,40),wxSize(420,240))) {
        frame->SetClientSize(420,240); wxTheApp->SetTopWindow(frame.get());
    }
    ~Owner() { if (frame) { frame->Destroy(); pump(); } }
};
struct LightModeRestoration {
    ~LightModeRestoration() { StateColor::SetDarkMode(false); }
};
static std::shared_ptr<unsigned> observe_paints(wxWindow& window) {
    auto count=std::make_shared<unsigned>(0);
    window.Bind(wxEVT_PAINT,[count](wxPaintEvent& event) { ++*count; event.Skip(); });
    return count;
}
struct Snapshot { wxImage image; unsigned serial; };
static Snapshot snapshot(wxWindow& window,const std::shared_ptr<unsigned>& paints,const char* role) {
    const unsigned before=*paints;
    auto image=capture(window,paints);
    static unsigned serial=0;
    std::printf("CAPTURE serial=%u role=%s width=%d height=%d paints_before=%u paints_after=%u\n",
                ++serial,role,image.GetWidth(),image.GetHeight(),before,*paints);
    return {image,serial};
}
static bool point_is(const wxImage& image,int x,int y,const wxColour& color) {
    return x>=0 && y>=0 && x<image.GetWidth() && y<image.GetHeight() &&
        image.GetRed(x,y)==color.Red() && image.GetGreen(x,y)==color.Green() && image.GetBlue(x,y)==color.Blue();
}
static bool uniform(const wxImage& image,const wxColour& color) {
    for (int y=0;y<image.GetHeight();++y) for (int x=0;x<image.GetWidth();++x)
        if (!point_is(image,x,y,color)) return false;
    return true;
}
static bool identical(const wxImage& left,const wxImage& right) {
    return left.GetSize()==right.GetSize() &&
        std::memcmp(left.GetData(),right.GetData(),3u*left.GetWidth()*left.GetHeight())==0;
}
static bool gradient(const wxImage& image,const wxColour& start,const wxColour& stop,const wxColour& background) {
    // Keep the arithmetic oracle independent of the original remainder loops.
    // Let the genuine SDK rasterize its one-pixel round-capped line endpoints.
    // This includes every endpoint pixel, rather than assuming full coverage.
    try {
        const wxSize size=image.GetSize(); const int height=size.y;
        admit(image.IsOk() && size.x>0 && height>0,"Gradient reference needs a positive captured extent");
        admit(start.Alpha()==255 && stop.Alpha()==255 && background.Alpha()==255,
              "Gradient reference requires the declared opaque colors");
        wxBitmap bitmap(size.x,height,24);
        admit(bitmap.IsOk() && bitmap.GetDepth()==24 && bitmap.GetScaleFactor()==1.0,
              "Gradient reference bitmap is not actual 24-bit unit scale");
        {
            wxMemoryDC dc(bitmap);
            admit(dc.IsOk() && dc.GetContentScaleFactor()==1.0,"Gradient reference needs a genuine unit-scale memory DC");
            dc.SetBackground(wxBrush(background)); dc.Clear();
            for (int y=0;y<height;++y) {
                // C++ integer division truncates toward zero.
                const wxColour expected(int(start.Red())+(int(stop.Red())-int(start.Red()))*y/height,
                                        int(start.Green())+(int(stop.Green())-int(start.Green()))*y/height,
                                        int(start.Blue())+(int(stop.Blue())-int(start.Blue()))*y/height);
                const wxPen pen(expected);
                admit(pen.IsOk() && pen.GetWidth()==1 && pen.GetCap()==wxCAP_ROUND && pen.GetStyle()==wxPENSTYLE_SOLID,
                      "Gradient reference default pen differs from the genuine selected profile");
                dc.SetPen(pen); dc.DrawLine(0,y,size.x,y);
            }
            dc.SelectObject(wxNullBitmap);
        }
        const wxImage expected=bitmap.ConvertToImage();
        admit(expected.IsOk() && expected.GetSize()==size,"Gradient reference image is invalid");
        const char* directory=std::getenv("STATIC_BOX_REFERENCE_DIR");
        admit(directory && *directory,"Missing explicit gradient reference directory");
        const std::filesystem::path folder(directory);
        const auto expected_folder=std::filesystem::canonical("/proc/self/exe").parent_path()/"references";
        admit(folder.is_absolute() && folder==expected_folder && std::filesystem::canonical(folder)==folder &&
              std::filesystem::is_directory(folder),"Gradient reference directory is not binary-owned and canonical");
        static unsigned serial=0; char filename[64];
        std::snprintf(filename,sizeof(filename),"%03u-gradient.png",++serial);
        const auto path=folder/filename;
        admit(!std::filesystem::exists(path),"Gradient reference output already exists");
        admit(expected.SaveFile(wxString::FromUTF8(path.string()),wxBITMAP_TYPE_PNG),"Gradient reference PNG save failed");
        const wxImage reloaded(wxString::FromUTF8(path.string()),wxBITMAP_TYPE_PNG);
        admit(reloaded.IsOk() && identical(expected,reloaded),"Gradient reference PNG readback differs");
        std::printf("REFERENCE serial=%u width=%d height=%d scale=1 depth=24 pen_width=1 pen_cap=round "
                    "start=%u,%u,%u stop=%u,%u,%u background=%u,%u,%u\n",serial,size.x,height,
                    unsigned(start.Red()),unsigned(start.Green()),unsigned(start.Blue()),
                    unsigned(stop.Red()),unsigned(stop.Green()),unsigned(stop.Blue()),
                    unsigned(background.Red()),unsigned(background.Green()),unsigned(background.Blue()));
        std::fflush(stdout);
        return identical(image,expected);
    } catch (const HarnessFailure&) { throw; }
      catch (const std::exception& error) { throw HarnessFailure(std::string("Gradient reference failure: ")+error.what()); }
}
static std::shared_ptr<unsigned> observe_events(wxWindow& window) {
    auto count=std::make_shared<unsigned>(0);
    auto observer=[count](wxEvent& event) {
        if (event.GetTimestamp()==142580329) ++*count;
        event.Skip();
    };
    window.Bind(wxEVT_ENTER_WINDOW,observer); window.Bind(wxEVT_LEAVE_WINDOW,observer);
    window.Bind(wxEVT_LEFT_DOWN,observer); window.Bind(wxEVT_LEFT_UP,observer);
    window.Bind(wxEVT_SET_FOCUS,observer); window.Bind(wxEVT_KILL_FOCUS,observer);
    window.Bind(EVT_ENABLE_CHANGED,observer);
    return count;
}
static void dispatch(wxWindow& window,wxEvent& event,const std::shared_ptr<unsigned>& count,const char* name) {
    const unsigned before=*count;
    event.SetEventObject(&window); event.SetId(window.GetId()); event.SetTimestamp(142580329);
    // Real bound production handlers receive a constructed input event. This
    // is not a claim that a physical pointer/keyboard produced the event.
    window.GetEventHandler()->ProcessEvent(event);
    CHECK(*count==before+1);
    std::printf("EVENT name=%s deliveries_before=%u deliveries_after=%u\n",name,before,*count);
}
static void mouse(wxWindow& window,wxEventType type,const std::shared_ptr<unsigned>& count,const char* name) {
    wxMouseEvent event(type); event.SetPosition(wxPoint(20,20)); event.SetLeftDown(type==wxEVT_LEFT_DOWN);
    dispatch(window,event,count,name);
}
static void focus(wxWindow& window,wxEventType type,const std::shared_ptr<unsigned>& count,const char* name) {
    wxFocusEvent event(type,window.GetId()); dispatch(window,event,count,name);
}
static void enabled_notification(wxWindow& window,const std::shared_ptr<unsigned>& count,const char* name) {
    wxCommandEvent event(EVT_ENABLE_CHANGED,window.GetId()); dispatch(window,event,count,name);
}

static void suite() {
    const wxColour white(255,255,255), host_color(235,239,243);
    admit(StateColor::darkModeColorFor(white)==white,"The fresh original process is not in light mode");
    LightModeRestoration light_restoration;
    Owner owner;
    auto& host=*new wxPanel(owner.frame.get(),wxID_ANY);
    host.SetBackgroundColour(host_color);
    assertion_admission("before_default_constructor");
    auto* control_ptr=new StaticBox;
    auto& control=*control_ptr;
    assertion_admission("before_two_phase_create");
    const bool created=control.Create(&host,3301,wxPoint(30,30),wxSize(96,64),wxBORDER_NONE);
    assertion_admission("before_parent_constructor");
    auto* parent_box=new StaticBox(&host,3302,wxPoint(160,30),wxSize(96,64));
    parent_box->Hide();
    auto paints=observe_paints(control); auto events=observe_events(control);
    owner.frame->Show();
    admit(until([&]{return control.IsShownOnScreen();}),"Original native child did not become visible");
    settle();
    { wxClientDC dc(&control); admit(dc.GetContentScaleFactor()==1.0,"Selected profile requires an observed unit-scale native DC"); }
    std::printf("NATIVE_GEOMETRY width=%d height=%d content_scale=1 original_window_handle=%d\n",
                control.GetClientSize().x,control.GetClientSize().y,control.GetHandle()!=nullptr);
    CHECK(created);
    CHECK(control.GetHandle()!=nullptr && parent_box->GetHandle()!=nullptr);
    CHECK(control.GetParent()==&host && parent_box->GetParent()==&host && control.GetId()==3301 && parent_box->GetId()==3302);
    CHECK(control.GetClientSize()==wxSize(96,64));
    CHECK(control.GetEventHandler()!=&control);
    CHECK(parent_box->GetEventHandler()!=parent_box);
    CHECK(control.GetBackgroundColour()==host_color && parent_box->GetBackgroundColour()==host_color);
    CHECK(StaticBox::GetParentBackgroundColor(nullptr)==white);
    CHECK(StaticBox::GetParentBackgroundColor(&host)==host_color);
    finish("native_constructors_and_parent_initialization");

    const wxColour first(11,70,201), second(42,121,22), mean(26,95,111), fallback(71,83,97);
    parent_box->SetBackgroundColorNormal(first);
    CHECK(StaticBox::GetParentBackgroundColor(parent_box)==host_color);
    parent_box->SetBackgroundColor(StateColor(first));
    CHECK(StaticBox::GetParentBackgroundColor(parent_box)==first);
    parent_box->SetBackgroundColor2(StateColor(second));
    CHECK(StaticBox::GetParentBackgroundColor(parent_box)==mean);
    parent_box->SetBackgroundColour(fallback);
    CHECK(StaticBox::GetParentBackgroundColor(parent_box)==mean);
    parent_box->SetBackgroundColor(StateColor());
    CHECK(StaticBox::GetParentBackgroundColor(parent_box)==fallback);
    parent_box->SetBackgroundColor2(StateColor());
    CHECK(StaticBox::GetParentBackgroundColor(parent_box)==fallback);
    parent_box->SetBackgroundColor(StateColor(first)); parent_box->SetBackgroundColorNormal(second);
    CHECK(StaticBox::GetParentBackgroundColor(parent_box)==second);
    parent_box->SetBackgroundColor(StateColor()); parent_box->SetBackgroundColour(host_color);
    CHECK(StaticBox::GetParentBackgroundColor(parent_box)==host_color);
    finish("parent_fallback_primary_and_integer_channel_mean");

    const wxColour fill_a(18,64,130), fill_b(211,37,83), border(23,131,71), border_next(37,61,181);
    control.SetCornerRadius(0); control.SetBorderColor(StateColor());
    control.SetBackgroundColor(StateColor()); control.SetBackgroundColor2(StateColor());
    control.SetBackgroundColorNormal(fill_a); // Replacing an absent Normal entry does not insert it.
    auto empty=snapshot(control,paints,"empty_colors"); CHECK(uniform(empty.image,host_color));
    control.SetBackgroundColor(StateColor(fill_a));
    auto flat_a=snapshot(control,paints,"flat_initial"); CHECK(uniform(flat_a.image,fill_a));
    control.SetBackgroundColorNormal(fill_b);
    auto flat_b=snapshot(control,paints,"flat_normal_replaced"); CHECK(uniform(flat_b.image,fill_b));
    control.SetBorderColor(StateColor(border));
    auto borderless=snapshot(control,paints,"constructor_borderless"); CHECK(uniform(borderless.image,fill_b));
    finish("empty_normal_replace_and_borderless_flat_pixels");

    control.SetBorderWidth(3);
    auto rectangle=snapshot(control,paints,"border_three_square");
    CHECK(point_is(rectangle.image,1,32,border)); CHECK(point_is(rectangle.image,48,32,fill_b));
    CHECK(point_is(rectangle.image,48,1,border));
    control.SetCornerRadius(12);
    auto rounded=snapshot(control,paints,"border_three_rounded");
    CHECK(point_is(rounded.image,0,0,host_color)); CHECK(point_is(rounded.image,1,32,border));
    CHECK(point_is(rounded.image,48,32,fill_b)); CHECK(!identical(rectangle.image,rounded.image));
    control.SetBorderColorNormal(border_next); control.SetBorderWidth(4);
    auto rounded_wide=snapshot(control,paints,"border_four_rounded");
    CHECK(point_is(rounded_wide.image,2,32,border_next)); CHECK(point_is(rounded_wide.image,48,32,fill_b));
    CHECK(point_is(rounded_wide.image,0,0,host_color));
    control.SetCornerRadius(0);
    auto square_wide=snapshot(control,paints,"border_four_square");
    CHECK(point_is(square_wide.image,2,2,border_next)); CHECK(!identical(rounded_wide.image,square_wide.image));
    finish("native_square_rounded_and_border_width_pixels");

    const wxColour gradient_start(10,220,70), gradient_stop(199,31,74);
    control.SetClientSize(79,7); CHECK(control.GetClientSize()==wxSize(79,7));
    control.SetBackgroundColor(StateColor(gradient_start)); control.SetBackgroundColor2(StateColor(gradient_stop));
    auto ascending=snapshot(control,paints,"gradient_mixed_channels");
    CHECK(ascending.image.GetSize()==wxSize(79,7)); CHECK(gradient(ascending.image,gradient_start,gradient_stop,host_color));
    control.SetCornerRadius(19); control.SetBorderWidth(8);
    auto gradient_geometry=snapshot(control,paints,"gradient_ignores_border_geometry"); CHECK(identical(ascending.image,gradient_geometry.image));
    control.SetBackgroundColor(StateColor(gradient_stop)); control.SetBackgroundColor2(StateColor(gradient_start));
    auto descending=snapshot(control,paints,"gradient_reversed"); CHECK(gradient(descending.image,gradient_stop,gradient_start,host_color));
    control.SetClientSize(1,1); CHECK(control.GetClientSize()==wxSize(1,1));
    auto one_pixel=snapshot(control,paints,"gradient_one_pixel");
    CHECK(one_pixel.image.GetSize()==wxSize(1,1)); CHECK(gradient(one_pixel.image,gradient_stop,gradient_start,host_color));
    finish("exact_gradient_remainders_and_positive_size_boundaries");

    const wxColour normal(191,47,61), hover(37,151,79), pressed(43,67,193), disabled(161,53,173);
    control.SetClientSize(96,64); CHECK(control.GetClientSize()==wxSize(96,64));
    control.SetCornerRadius(0); control.SetBorderWidth(0); control.SetBorderColor(StateColor());
    control.SetBackgroundColor2(StateColor());
    control.SetBackgroundColor(StateColor(std::make_pair(pressed,int(StateColor::Pressed)),
        std::make_pair(hover,int(StateColor::Hovered)),std::make_pair(normal,int(StateColor::Normal))));
    mouse(control,wxEVT_LEAVE_WINDOW,events,"leave_normal");
    auto state_normal=snapshot(control,paints,"state_normal"); CHECK(uniform(state_normal.image,normal));
    mouse(control,wxEVT_ENTER_WINDOW,events,"enter_hover");
    auto state_hover=snapshot(control,paints,"state_hover"); CHECK(uniform(state_hover.image,hover));
    mouse(control,wxEVT_LEFT_DOWN,events,"press");
    auto state_pressed=snapshot(control,paints,"state_pressed"); CHECK(uniform(state_pressed.image,pressed));
    mouse(control,wxEVT_LEFT_UP,events,"release_hover");
    auto state_released=snapshot(control,paints,"state_released"); CHECK(uniform(state_released.image,hover));
    mouse(control,wxEVT_LEAVE_WINDOW,events,"leave_after_release");
    auto state_left=snapshot(control,paints,"state_left"); CHECK(uniform(state_left.image,normal));
    focus(control,wxEVT_SET_FOCUS,events,"focus_alias");
    auto state_focused=snapshot(control,paints,"state_focused"); CHECK(uniform(state_focused.image,hover));
    focus(control,wxEVT_KILL_FOCUS,events,"focus_clear");
    auto state_unfocused=snapshot(control,paints,"state_unfocused"); CHECK(uniform(state_unfocused.image,normal));
    finish("bound_hover_press_focus_and_release_transitions");

    control.SetBackgroundColor(StateColor(std::make_pair(disabled,int(StateColor::Disabled)),std::make_pair(normal,int(StateColor::Normal))));
    // Plain StaticBox inherits wxWindow::Enable and does not emit the custom
    // notification. Characterize its cached state, then explicitly deliver the
    // same public event used by callers. No automatic color switch is assumed.
    CHECK(control.Enable(false)); CHECK(!control.IsEnabled());
    auto disabled_unnotified=snapshot(control,paints,"disabled_without_custom_notification"); CHECK(uniform(disabled_unnotified.image,normal));
    enabled_notification(control,events,"disabled_notification");
    auto disabled_notified=snapshot(control,paints,"disabled_after_custom_notification"); CHECK(uniform(disabled_notified.image,disabled));
    CHECK(control.Enable(true)); CHECK(control.IsEnabled());
    auto enabled_unnotified=snapshot(control,paints,"enabled_without_custom_notification"); CHECK(uniform(enabled_unnotified.image,disabled));
    enabled_notification(control,events,"enabled_notification");
    auto enabled_notified=snapshot(control,paints,"enabled_after_custom_notification"); CHECK(uniform(enabled_notified.image,normal));
    finish("native_enable_and_explicit_custom_notification_characterization");

    const wxColour dark_white(45,45,49);
    control.SetBackgroundColor(StateColor(white));
    auto light=snapshot(control,paints,"light_map_entry"); CHECK(uniform(light.image,white));
    CHECK(StateColor::darkModeColorFor(white)==white);
    StateColor::SetDarkMode(true);
    auto dark=snapshot(control,paints,"dark_map_entry"); CHECK(uniform(dark.image,dark_white));
    CHECK(StaticBox::GetParentBackgroundColor(&control)==dark_white);
    StateColor::SetDarkMode(false);
    auto restored=snapshot(control,paints,"light_map_restored"); CHECK(uniform(restored.image,white));
    CHECK(StateColor::darkModeColorFor(white)==white); CHECK(identical(light.image,restored.image));
    finish("known_dark_map_and_observed_global_restoration");

    wxWeakRef<wxWindow> target_lifetime(&control), parent_lifetime(parent_box), host_lifetime(&host);
    CHECK(host.GetChildren().GetCount()==2);
    control.Destroy(); CHECK(until([&]{return !target_lifetime;}));
    CHECK(host.GetChildren().GetCount()==1);
    parent_box->Destroy(); CHECK(until([&]{return !parent_lifetime;}));
    CHECK(host.GetChildren().IsEmpty());
    CHECK(StaticBox::GetParentBackgroundColor(&host)==host_color);
    CHECK(StateColor::darkModeColorFor(white)==white);
    owner.frame->Destroy(); CHECK(until([&]{return !owner.frame && !host_lifetime;}));
    std::puts("LIFECYCLE target_expired=1 second_target_expired=1 host_expired=1 frame_expired=1 light_mode_restored=1");
}

int main(int argc,char** argv) {
    int result=0;
    wxSetAssertHandler(native_assert);
    try {
#if !defined(__WXGTK__) || !defined(NDEBUG)
        throw HarnessFailure("The selected fixture requires real wxGTK and the recorded release application profile");
#endif
        admit(wxMAJOR_VERSION==3 && wxMINOR_VERSION==2 && wxRELEASE_NUMBER==4,"The source-reviewed wx header version differs");
        admit(wxEntryStart(argc,argv),"wxEntryStart failed");
        admit(wxTheApp && wxTheApp->CallOnInit(),"The genuine wx application did not initialize");
        assertion_admission("after_app_init");
        wxInitAllImageHandlers();
        {
            wxEventLoop event_loop; wxEventLoopActivator active(&event_loop);
            std::puts("PROFILE static_box linux-wxgtk3.2.4-cairo-v2 ndebug=1 scale=1");
            suite();
        }
        wxTheApp->OnExit(); wxEntryCleanup();
        CHECK(wxTheApp==nullptr);
        finish("native_lifetime_and_global_restoration");
        std::printf("PASS static_box cases=%u assertions=%u\n",cases,assertions);
    } catch (const HarnessFailure& error) {
        std::fprintf(stderr,"HARNESS_ERROR static_box: %s\n",error.what()); result=3;
    } catch (const std::exception& error) {
        std::fprintf(stderr,"FAIL static_box: %s\n",error.what()); result=1;
    }
    if (wxTheApp) { wxTheApp->OnExit(); wxEntryCleanup(); }
    return result;
}
