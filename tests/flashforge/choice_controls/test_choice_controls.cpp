#include "fixture.hpp"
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
#include <wx/image.h>
#include <wx/log.h>
#include <wx/utils.h>
#include <wx/weakref.h>

using namespace choice_fixture;
using Slic3r::GUI::RadioBox;
using Slic3r::GUI::RadioButton;
namespace choice_fixture {
unsigned cases=0, assertions=0;
void require(bool condition,const char* expression,int line) {
    ++assertions;
    if (!condition) throw std::runtime_error(std::to_string(line)+": "+expression);
}
}
class ChoiceTestApp : public wxApp {
public:
    bool OnInit() override { SetExitOnFrameDelete(false); return true; }
};
wxIMPLEMENT_APP_NO_MAIN(ChoiceTestApp);
static void native_assert(const wxString& file,int line,const wxString& function,
                          const wxString& condition,const wxString& message) {
    std::fprintf(stderr,"WX_ASSERT: %s:%d %s %s %s\n",file.utf8_str().data(),line,
                 function.utf8_str().data(),condition.utf8_str().data(),message.utf8_str().data());
    std::fflush(stderr); std::exit(3);
}
static void pump() { wxTheApp->Yield(true); wxTheApp->ProcessPendingEvents(); wxTheApp->ProcessIdle(); }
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
    FrameOwner():frame(new wxFrame(nullptr,wxID_ANY,"Original choice controls",wxPoint(40,40),wxSize(480,280))) {
        frame->SetClientSize(480,280); wxTheApp->SetTopWindow(frame.get());
    }
    ~FrameOwner() { if (frame) { frame->Destroy(); pump(); } }
};
struct Probe {
    static constexpr long marker=142580337;
    unsigned toggles=0, mice=0;
    wxObject* object=nullptr;
    int id=wxID_ANY, payload=-1;
};
static std::shared_ptr<Probe> watch(wxFrame& frame) {
    auto probe=std::make_shared<Probe>();
    frame.Bind(wxEVT_TOGGLEBUTTON,[probe](wxCommandEvent& event){
        if (event.GetTimestamp()!=Probe::marker) { event.Skip(); return; }
        ++probe->toggles; probe->object=event.GetEventObject(); probe->id=event.GetId(); probe->payload=event.GetInt();
    });
    auto mouse=[probe](wxMouseEvent& event){
        if (event.GetTimestamp()!=Probe::marker) { event.Skip(); return; }
        ++probe->mice; probe->object=event.GetEventObject(); probe->id=event.GetId();
    };
    frame.Bind(wxEVT_ENTER_WINDOW,mouse); frame.Bind(wxEVT_LEAVE_WINDOW,mouse);
    return probe;
}
static void toggle(wxWindow& control,int payload,Probe& probe) {
    const unsigned before=probe.toggles;
    wxCommandEvent event(wxEVT_TOGGLEBUTTON,control.GetId()); event.SetEventObject(&control);
    event.SetTimestamp(Probe::marker); event.SetInt(payload);
    CHECK(control.GetEventHandler()->ProcessEvent(event));
    CHECK(probe.toggles==before+1 && probe.object==&control && probe.id==control.GetId() && probe.payload==payload);
}
static void mouse(RadioButton& control,wxEventType type,Probe& probe) {
    const unsigned before=probe.mice;
    wxMouseEvent event(type); event.SetEventObject(&control); event.SetId(control.GetId());
    event.SetTimestamp(Probe::marker); event.SetPosition(wxPoint(5,5)); event.ResumePropagation(wxEVENT_PROPAGATE_MAX);
    CHECK(control.GetEventHandler()->ProcessEvent(event));
    CHECK(probe.mice==before);
    CHECK(!event.GetSkipped());
}
static wxColour pixel(const wxImage& image,int x,int y) {
    return wxColour(image.GetRed(x,y),image.GetGreen(x,y),image.GetBlue(x,y));
}
static void expect_bitmap(const wxBitmap& bitmap,const std::string& name,unsigned generation,int pixels) {
    CHECK(bitmap.IsOk() && bitmap.GetSize()==wxSize(pixels,pixels));
    const wxImage image=bitmap.ConvertToImage(); CHECK(image.IsOk());
    const auto rgb=asset_color(name,generation); const wxColour expected(rgb[0],rgb[1],rgb[2]);
    CHECK(pixel(image,0,0)==expected && pixel(image,pixels-1,pixels-1)==expected);
}
static void expect_check(FFCheckBox& control,const std::string& normal,const std::string& hover,
                         const std::string& pressed,unsigned generation,int pixels) {
    expect_bitmap(control.GetBitmap(),normal,generation,pixels);
    expect_bitmap(control.GetBitmapDisabled(),normal,generation,pixels);
    expect_bitmap(control.GetBitmapPressed(),pressed,generation,pixels);
    expect_bitmap(control.GetBitmapCurrent(),hover,generation,pixels);
}
static std::shared_ptr<unsigned> watch_paint(wxWindow& control) {
    auto count=std::make_shared<unsigned>(0);
    control.Bind(wxEVT_PAINT,[count](wxPaintEvent& event){ ++*count; event.Skip(); });
    return count;
}
static wxImage capture(wxWindow& control,const std::shared_ptr<unsigned>& count) {
    const unsigned before=*count; control.Refresh(); control.Update();
    CHECK(until([&]{return *count>before;}));
    // A paint callback can precede presentation by the GTK frame clock.
    // Settle the genuine loop without replaying state events or changing pixels.
    settle();
    const wxPoint point=control.ClientToScreen(wxPoint(0,0)); const wxSize size=control.GetClientSize();
    CHECK(point.x>=0 && point.y>=0 && size.x>0 && size.y>0);
    wxBitmap bitmap(size.x,size.y,24); CHECK(bitmap.IsOk());
    wxScreenDC screen; wxMemoryDC destination(bitmap);
    CHECK(destination.Blit(0,0,size.x,size.y,&screen,point.x,point.y));
    destination.SelectObject(wxNullBitmap); wxImage image=bitmap.ConvertToImage(); CHECK(image.IsOk());
    const char* directory=std::getenv("CHOICE_CAPTURE_DIR"); CHECK(directory!=nullptr);
    std::filesystem::create_directories(directory); static unsigned serial=0; char filename[64];
    std::snprintf(filename,sizeof(filename),"%03u-window-%d.png",++serial,control.GetId());
    CHECK(image.SaveFile(wxString::FromUTF8((std::filesystem::path(directory)/filename).string()),wxBITMAP_TYPE_PNG));
    return image;
}
static void expect_paint(RadioButton& control,const std::shared_ptr<unsigned>& paints,const std::string& name) {
    const wxImage image=capture(control,paints); const auto rgb=asset_color(name,0); const wxColour expected(rgb[0],rgb[1],rgb[2]);
    CHECK(pixel(image,2,2)==expected && pixel(image,14,14)==expected);
}
static void rescale_records(std::size_t before,wxWindow& owner,const std::vector<std::string>& names,unsigned generation,int pixels) {
    CHECK(rescales.size()==before+names.size());
    std::set<std::string> visited;
    for (std::size_t i=0;i<names.size();++i) {
        const auto& record=rescales[before+i];
        CHECK(record.owner==&owner && record.generation==generation && record.size==wxSize(pixels,pixels));
        CHECK(visited.insert(record.name).second);
    }
    CHECK(visited==std::set<std::string>(names.begin(),names.end()));
}

static void suite(bool native_bitmap_subset) {
    FrameOwner owner; const wxColour parent(17,29,43); owner.frame->SetBackgroundColour(parent);
    auto& check=*new FFCheckBox(owner.frame.get(),1001);
    auto& radio=*new RadioBox(owner.frame.get());
    auto& button=*new RadioButton(owner.frame.get());
    CHECK(check.GetParent()==owner.frame.get() && radio.GetParent()==owner.frame.get() && button.GetParent()==owner.frame.get());
    CHECK(check.GetId()==1001);
    CHECK(!check.GetValue() && !radio.GetValue() && !button.GetValue());
    CHECK(check.GetBackgroundColour()==*wxWHITE);
    CHECK(radio.GetBackgroundColour()==parent);
    CHECK(check.GetSize()==wxSize(16,16) && check.GetMinSize()==wxSize(16,16));
    CHECK(radio.GetSize()==wxSize(18,18) && radio.GetMinSize()==wxSize(18,18));
    CHECK((check.GetWindowStyleFlag() & wxBORDER_MASK)==wxBORDER_NONE);
    CHECK((radio.GetWindowStyleFlag() & wxBORDER_MASK)==wxBORDER_NONE);
    CHECK((button.GetWindowStyleFlag() & wxBORDER_MASK)==wxBORDER_NONE);
    CHECK(creations.size()==12);
    const std::vector<std::string> checkbox_names{"ff_check_on","ff_check_off","ff_check_on_hover","ff_check_off_hover","ff_check_on_press","ff_check_off_press"};
    const std::vector<std::string> radio_names{"radio_on","radio_off"};
    const std::vector<std::string> button_names{"radio_true_normal","radio_true_hover","radio_false_normal","radio_false_hover"};
    std::vector<std::string> all_names=checkbox_names; all_names.insert(all_names.end(),radio_names.begin(),radio_names.end());
    all_names.insert(all_names.end(),button_names.begin(),button_names.end());
    for (unsigned i=0;i<all_names.size();++i) {
        const auto& record=creations[i]; wxWindow* expected_owner=i<6 ? static_cast<wxWindow*>(&check) : i<8 ? static_cast<wxWindow*>(&radio) : static_cast<wxWindow*>(&button);
        CHECK(record.name==all_names[i] && record.owner==expected_owner && record.requested_pixels==(i>=6 && i<8 ? 18 : 16));
        CHECK(!record.grayscale && !record.resize && !record.bitmap2 && record.colors.empty() && record.generation==0);
    }
    auto probe=watch(*owner.frame);
    finish("constructors_preserve_native_identity_geometry_background_and_asset_requests");

    check.SetValue(true); CHECK(check.GetValue());
    expect_check(check,"ff_check_on","ff_check_on_hover","ff_check_on_press",0,16);
    check.SetValue(false); CHECK(!check.GetValue());
    expect_check(check,"ff_check_off","ff_check_off_hover","ff_check_off_press",0,16);
    finish("checkbox_setvalue_updates_all_four_public_bitmap_states");

    CHECK(check.Disable()); CHECK(!check.IsEnabled());
    check.SetValue(true); CHECK(check.GetValue());
    expect_check(check,"ff_check_on","ff_check_on_hover","ff_check_on_press",0,16);
    CHECK(check.Enable()); CHECK(check.IsEnabled());
    check.SetValue(false);
    finish("checkbox_disabled_bitmap_tracks_value_and_native_enable_state");

    check.wxBitmapToggleButton::SetValue(true); toggle(check,0,*probe); CHECK(check.GetValue());
    expect_check(check,"ff_check_on","ff_check_on_hover","ff_check_on_press",0,16);
    check.wxBitmapToggleButton::SetValue(false); toggle(check,1,*probe); CHECK(!check.GetValue());
    expect_check(check,"ff_check_off","ff_check_off_hover","ff_check_off_press",0,16);
    finish("checkbox_toggle_refreshes_actual_native_value_and_propagates_opposed_payload");

    check.SetValue(true); asset_generation=1; auto before=rescales.size(); check.Rescale();
    rescale_records(before,check,checkbox_names,1,32);
    CHECK(check.GetSize()==wxSize(32,32) && check.GetMinSize()==wxSize(16,16));
    expect_check(check,"ff_check_on","ff_check_on_hover","ff_check_on_press",1,32);
    check.SetValue(false); expect_check(check,"ff_check_off","ff_check_off_hover","ff_check_off_press",1,32);
    asset_generation=0; before=rescales.size(); check.Rescale(); rescale_records(before,check,checkbox_names,0,16);
    CHECK(check.GetSize()==wxSize(16,16)); expect_check(check,"ff_check_off","ff_check_off_hover","ff_check_off_press",0,16);
    finish("checkbox_rescale_visits_every_asset_refreshes_bitmaps_and_retains_minimum");

    radio.SetValue(true); CHECK(radio.GetValue()); expect_bitmap(radio.GetBitmap(),"radio_on",0,18);
    CHECK(radio.Disable()); CHECK(!radio.IsEnabled()); CHECK(!radio.Disable());
    CHECK(radio.Enable()); CHECK(radio.IsEnabled()); CHECK(!radio.Enable());
    radio.SetValue(false); CHECK(!radio.GetValue()); expect_bitmap(radio.GetBitmap(),"radio_off",0,18);
    finish("radiobox_value_refresh_and_inline_enable_wrappers_preserve_native_behavior");

    radio.SetValue(true); asset_generation=1; before=rescales.size(); radio.Rescale();
    rescale_records(before,radio,radio_names,1,36);
    CHECK(radio.GetSize()==wxSize(36,36) && radio.GetMinSize()==wxSize(18,18));
    expect_bitmap(radio.GetBitmap(),"radio_on",1,36);
    radio.SetValue(false); expect_bitmap(radio.GetBitmap(),"radio_off",1,36);
    asset_generation=0; before=rescales.size(); radio.Rescale(); rescale_records(before,radio,radio_names,0,18);
    CHECK(radio.GetSize()==wxSize(18,18)); expect_bitmap(radio.GetBitmap(),"radio_off",0,18);
    finish("radiobox_rescale_refreshes_both_assets_and_preserves_minimum");

    radio.wxBitmapToggleButton::SetValue(true); toggle(radio,0,*probe); CHECK(radio.GetValue());
    expect_bitmap(radio.GetBitmap(),"radio_off",0,18);
    radio.SetValue(true); expect_bitmap(radio.GetBitmap(),"radio_on",0,18);
    radio.wxBitmapToggleButton::SetValue(false); toggle(radio,1,*probe); CHECK(!radio.GetValue());
    expect_bitmap(radio.GetBitmap(),"radio_on",0,18);
    radio.SetValue(false); expect_bitmap(radio.GetBitmap(),"radio_off",0,18);
    finish("radiobox_unbound_toggle_propagates_without_refreshing_stored_bitmap");

    check.SetPosition(wxPoint(30,30)); radio.SetPosition(wxPoint(80,30)); button.SetSize(30,100,32,32);
    auto paints=watch_paint(button); owner.frame->Show(); settle();
    CHECK(owner.frame->IsShownOnScreen() && check.IsShownOnScreen() && radio.IsShownOnScreen() && button.IsShownOnScreen());
    // Native GTK toggle buttons have no ordinary wxPaintEvent bridge. Keep
    // these original visual scenarios available for a validated paint backend.
    if (!native_bitmap_subset) {
    mouse(button,wxEVT_LEAVE_WINDOW,*probe); expect_paint(button,paints,"radio_false_normal");
    finish("shown_native_radiobutton_paints_false_normal_and_consumes_leave");

    mouse(button,wxEVT_ENTER_WINDOW,*probe); expect_paint(button,paints,"radio_false_hover");
    button.SetValue(true); CHECK(button.GetValue()); expect_paint(button,paints,"radio_true_hover");
    mouse(button,wxEVT_LEAVE_WINDOW,*probe); expect_paint(button,paints,"radio_true_normal");
    button.SetValue(false); CHECK(!button.GetValue()); expect_paint(button,paints,"radio_false_normal");
    mouse(button,wxEVT_ENTER_WINDOW,*probe); button.SetValue(false); expect_paint(button,paints,"radio_false_hover");
    mouse(button,wxEVT_LEAVE_WINDOW,*probe);
    finish("radiobutton_paints_all_value_hover_states_and_consumes_mouse_events");

    button.SetValue(true); CHECK(button.Disable()); CHECK(!button.IsEnabled()); CHECK(!button.Disable());
    expect_paint(button,paints,"radio_true_normal");
    CHECK(button.Enable()); CHECK(button.IsEnabled()); CHECK(!button.Enable()); expect_paint(button,paints,"radio_true_normal");
    CHECK(creations.size()==12);
    finish("radiobutton_inline_enable_wrappers_preserve_value_and_selected_paint");
    }

    std::vector<wxWindow*> windows{owner.frame.get(),&check,&radio,&button};
    std::vector<wxWeakRef<wxWindow>> weak; auto destroyed=std::make_shared<std::set<wxWindow*>>();
    for (auto* window:windows) {
        weak.emplace_back(window); window->Bind(wxEVT_DESTROY,[destroyed,window](wxWindowDestroyEvent& event){
            if (event.GetEventObject()==window) destroyed->insert(window); event.Skip();
        });
    }
    check.Refresh(); radio.Refresh(); button.Refresh(); owner.frame->Destroy();
    CHECK(until([&]{for (const auto& item:weak) if (item) return false; return true;}));
    CHECK(destroyed->size()==windows.size()); CHECK(!owner.frame);
    finish("native_parent_destruction_releases_all_three_choice_controls");
}
int main(int argc,char** argv) {
    wxSetAssertHandler(native_assert);
    if (!wxEntryStart(argc,argv)) { std::fprintf(stderr,"FAIL choice_controls: wxEntryStart failed\n"); return 2; }
    wxLog::SetActiveTarget(new wxLogStderr);
    if (!wxTheApp->CallOnInit()) { wxEntryCleanup(); return 2; }
    wxInitAllImageHandlers(); int result=0;
    { wxEventLoop loop; wxEventLoopActivator active(&loop);
      try {
        const wxSize size=wxGetDisplaySize(); const char* display=std::getenv("DISPLAY");
        std::printf("NATIVE_ENV wx=%s display=%s screen=%dx%d depth=%d\n",wxString(wxVERSION_STRING).utf8_str().data(),display?display:"",size.x,size.y,wxDisplayDepth());
        CHECK(size.x>=900 && size.y>=600 && wxDisplayDepth()==24);
        const char* requested_profile=std::getenv("CHOICE_CONTROLS_PROFILE");
        const std::string profile=requested_profile ? requested_profile : "full";
        if (profile!="full" && profile!="linux-native-bitmap-subset")
            throw std::runtime_error("unknown choice test profile");
        std::printf("PROFILE choice_controls=%s\n",profile.c_str()); std::fflush(stdout);
        suite(profile=="linux-native-bitmap-subset"); pump();
        std::printf("PASS choice_controls cases=%u assertions=%u\n",cases,assertions);
      } catch (const std::exception& error) { std::fprintf(stderr,"FAIL choice_controls: %s\n",error.what()); result=1; }
    }
    wxTheApp->OnExit(); wxEntryCleanup(); return result;
}
