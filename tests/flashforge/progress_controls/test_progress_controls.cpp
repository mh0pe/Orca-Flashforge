#include "ProgressBar.hpp"
#include "Label.hpp"
#include <chrono>
#include <cmath>
#include <cstdio>
#include <cstdlib>
#include <filesystem>
#include <functional>
#include <set>
#include <stdexcept>
#include <wx/app.h>
#include <wx/evtloop.h>
#include <wx/frame.h>
#include <wx/image.h>
#include <wx/log.h>
#include <wx/utils.h>
#include <wx/weakref.h>

namespace progress_fixture {
unsigned cases=0, assertions=0;
void require(bool condition,const char* expression,int line) {
    ++assertions;
    if (!condition) throw std::runtime_error(std::to_string(line)+": "+expression);
}
}
#define CHECK(...) ::progress_fixture::require(bool((__VA_ARGS__)),#__VA_ARGS__,__LINE__)

class ProgressTestApp : public wxApp {
public:
    bool OnInit() override { SetExitOnFrameDelete(false); return true; }
};
wxIMPLEMENT_APP_NO_MAIN(ProgressTestApp);

// Standard subclass access to the original protected drawing entry point.
// The original renderer and every native drawing operation remain intact.
class ProgressProbe : public ProgressBar {
public:
    using ProgressBar::ProgressBar;
    using ProgressBar::render;
};

static const wxColour background(231,227,219), foreground(23,113,197), disabled(255,111,0), untouched(7,11,19);
static void native_assert(const wxString& file,int line,const wxString& function,
                          const wxString& condition,const wxString& message) {
    std::fprintf(stderr,"WX_ASSERT: %s:%d %s %s %s\n",file.utf8_str().data(),line,
                 function.utf8_str().data(),condition.utf8_str().data(),message.utf8_str().data());
    std::fflush(stderr); std::exit(3);
}
static void pump() { wxTheApp->Yield(true); wxTheApp->ProcessPendingEvents(); wxTheApp->ProcessIdle(); }
static bool until(const std::function<bool()>& condition) {
    const auto deadline=std::chrono::steady_clock::now()+std::chrono::seconds(3);
    do { pump(); if (condition()) return true; wxMilliSleep(5); }
    while (std::chrono::steady_clock::now()<deadline);
    return condition();
}
static bool close_to(double actual,double expected) { return std::abs(actual-expected)<=0.00001; }
static void finish(const char* name) {
    ++progress_fixture::cases; std::printf("CASE %s\n",name); std::fflush(stdout);
}
struct FrameOwner {
    wxWeakRef<wxFrame> frame;
    FrameOwner():frame(new wxFrame(nullptr,wxID_ANY,"Original progress controls",wxPoint(40,40),wxSize(480,300))) {
        frame->SetClientSize(480,300); wxTheApp->SetTopWindow(frame.get());
    }
    ~FrameOwner() { if (frame) { frame->Destroy(); pump(); } }
};
static wxColour pixel(const wxImage& image,int x,int y) {
    return wxColour(image.GetRed(x,y),image.GetGreen(x,y),image.GetBlue(x,y));
}
static void save_image(const wxImage& image,const char* label) {
    const char* directory=std::getenv("PROGRESS_CAPTURE_DIR"); CHECK(directory!=nullptr);
    std::filesystem::create_directories(directory); static unsigned serial=0; char filename[100];
    std::snprintf(filename,sizeof(filename),"%03u-%s.png",++serial,label);
    CHECK(image.SaveFile(wxString::FromUTF8((std::filesystem::path(directory)/filename).string()),wxBITMAP_TYPE_PNG));
}
static wxImage render(ProgressProbe& bar,const char* label) {
    const wxSize size=bar.GetClientSize(); CHECK(size==wxSize(200,40));
    wxBitmap bitmap(size.x,size.y,24); CHECK(bitmap.IsOk());
    wxMemoryDC dc(bitmap); dc.SetBackground(wxBrush(untouched)); dc.Clear(); dc.SetFont(bar.GetFont());
    bar.render(dc);
    dc.SelectObject(wxNullBitmap);
    wxImage image=bitmap.ConvertToImage(); CHECK(image.IsOk()); save_image(image,label);
    return image;
}
static wxSize text_extent(const wxFont& font,const wxString& text) {
    wxBitmap bitmap(1,1,24); wxMemoryDC dc(bitmap); dc.SetFont(font);
    const wxSize result=dc.GetMultiLineTextExtent(text); dc.SelectObject(wxNullBitmap);
    return result;
}
static wxImage text_reference(const wxSize& size,const wxFont& font,const wxString& literal,int x,const char* label) {
    wxBitmap bitmap(size.x,size.y,24); CHECK(bitmap.IsOk());
    wxMemoryDC dc(bitmap); dc.SetBackground(wxBrush(untouched)); dc.Clear();
    dc.SetFont(font); dc.SetTextForeground(wxColour(51,51,51));
    const wxSize extent=dc.GetMultiLineTextExtent(literal);
    dc.DrawText(literal,x,(size.y-extent.y)/2);
    dc.SelectObject(wxNullBitmap);
    wxImage image=bitmap.ConvertToImage(); CHECK(image.IsOk()); save_image(image,label);
    return image;
}
static bool same_region(const wxImage& actual,const wxImage& expected,int left,int top,int right,int bottom) {
    if (actual.GetSize()!=expected.GetSize()) return false;
    for (int y=top;y<bottom;++y) for (int x=left;x<right;++x)
        if (pixel(actual,x,y)!=pixel(expected,x,y)) return false;
    return true;
}
static unsigned ink_count(const wxImage& image,int left,int top,int right,int bottom) {
    unsigned count=0;
    for (int y=top;y<bottom;++y) for (int x=left;x<right;++x)
        if (pixel(image,x,y)!=untouched) ++count;
    return count;
}
static void expect_text_gutter(const wxImage& image,const wxImage& reference,int bar_width) {
    CHECK(ink_count(reference,bar_width+1,0,image.GetWidth(),image.GetHeight())>0);
    CHECK(same_region(image,reference,bar_width+1,0,image.GetWidth(),image.GetHeight()));
}
static void log_constructor_state(const char* name,const ProgressBar& bar) {
    const wxSize client=bar.GetClientSize(), minimum=bar.GetMinSize();
    std::printf("CONSTRUCTOR_STATE %s id=%d client=%dx%d minimum=%dx%d mini_height=%d radius=%.17g range=%d shown=%d\n",
                name,bar.GetId(),client.x,client.y,minimum.x,minimum.y,
                bar.m_miniHeight,bar.m_radius,bar.m_max,int(bar.m_shownumber));
    std::fflush(stdout);
}

static void suite() {
    FrameOwner owner;
    auto& bar=*new ProgressProbe(owner.frame.get(),1001,100,wxPoint(20,30),wxSize(200,40),false);
    auto& floor=*new ProgressProbe(owner.frame.get(),1002,80,wxPoint(20,100),wxSize(200,8),true);
    log_constructor_state("bar",bar); log_constructor_state("floor",floor);
    CHECK(bar.GetParent()==owner.frame.get() && floor.GetParent()==owner.frame.get());
    CHECK(bar.GetId()==1001 && floor.GetId()==1002);
    CHECK(bar.GetClientSize()==wxSize(200,40) && floor.GetClientSize()==wxSize(200,14));
    // Native CreateBase dispatches the original virtual SetMinSize(size),
    // replacing the constructor's earlier height/2 radius with height/2.4.
    CHECK(bar.m_miniHeight==40 && close_to(bar.m_radius,40.0/2.4));
    CHECK(floor.m_miniHeight==14 && close_to(floor.m_radius,14.0/2.4));
    CHECK(bar.m_max==100 && floor.m_max==80);
    CHECK(!bar.m_shownumber && floor.m_shownumber);
    CHECK(bar.m_step==0 && !bar.m_disable && bar.m_verticalSpace==0);
    CHECK(bar.GetFont()==Label::Head_12 && floor.GetFont()==Label::Head_12);
    CHECK(bar.GetBackgroundColour()==*wxWHITE);
    finish("constructors_preserve_native_identity_height_floor_range_and_font");

    bar.SetProgressForedColour(background); CHECK(bar.m_progress_background_colour==background);
    bar.SetProgressBackgroundColour(foreground); CHECK(bar.m_progress_colour==foreground);
    bar.SetRadius(3.5); CHECK(close_to(bar.m_radius,3.5));
    bar.ShowNumber(true); CHECK(bar.m_shownumber); bar.ShowNumber(false); CHECK(!bar.m_shownumber);
    bar.Disable("Paused"); CHECK(bar.m_disable && bar.m_disable_text=="Paused");
    CHECK(bar.IsEnabled());
    bar.Disable("Replacement"); CHECK(bar.m_disable_text=="Paused");
    const wxSize prior_size=bar.GetSize(); const double prior_radius=bar.m_radius;
    bar.Rescale(); CHECK(bar.GetSize()==prior_size && close_to(bar.m_radius,prior_radius) && bar.m_disable);
    finish("appearance_setters_and_custom_disable_preserve_existing_contract");

    bar.SetValue(37); CHECK(bar.m_step==37 && !bar.m_disable);
    bar.Disable("Still paused"); bar.SetProgress(-1);
    CHECK(bar.m_step==37 && !bar.m_disable);
    bar.SetProgress(0); CHECK(bar.m_step==0);
    bar.SetProgress(150); CHECK(bar.m_step==150);
    bar.Disable("Reset me"); bar.Reset();
    CHECK(bar.m_step==0 && !bar.m_disable && bar.m_disable_text=="Reset me");
    finish("negative_progress_reenables_without_changing_value_and_reset_clears_state");

    bar.SetVerticalSpace(6); CHECK(bar.m_verticalSpace==6 && close_to(bar.m_radius,14.0));
    bar.SetVerticalSpace(20); CHECK(bar.m_verticalSpace==6 && close_to(bar.m_radius,14.0));
    bar.SetVerticalSpace(21); CHECK(bar.m_verticalSpace==6 && close_to(bar.m_radius,14.0));
    bar.SetVerticalSpace(19); CHECK(bar.m_verticalSpace==19 && close_to(bar.m_radius,1.0));
    bar.SetVerticalSpace(-3); CHECK(bar.m_verticalSpace==-3 && close_to(bar.m_radius,23.0));
    const wxSize before_minimum=bar.GetSize();
    bar.SetMinSize(wxSize(80,24));
    CHECK(bar.GetMinSize()==wxSize(80,24) && bar.m_miniHeight==24 && close_to(bar.m_radius,10.0));
    CHECK(bar.GetSize()==before_minimum);
    bar.SetMinSize(wxSize(90,13));
    CHECK(bar.GetMinSize()==wxSize(80,24) && bar.m_miniHeight==24 && close_to(bar.m_radius,10.0));
    bar.SetMinSize(wxSize(90,14));
    CHECK(bar.GetMinSize()==wxSize(90,14) && bar.m_miniHeight==14 && close_to(bar.m_radius,14.0/2.4));
    bar.SetHeight(25);
    CHECK(bar.GetSize()==wxSize(200,25) && bar.GetMinSize()==wxSize(90,25));
    CHECK(bar.m_miniHeight==14 && close_to(bar.m_radius,12.0));
    bar.SetMinSize(wxSize(80,40)); bar.SetSize(200,40); bar.SetVerticalSpace(0); bar.SetRadius(0);
    finish("vertical_spacing_minimum_size_and_height_boundaries_preserve_layout");

    bar.SetValue(0); auto image=render(bar,"rect-zero");
    CHECK(close_to(bar.m_proportion,0.0)); CHECK(pixel(image,50,20)==background);
    bar.SetValue(25); image=render(bar,"rect-quarter");
    CHECK(close_to(bar.m_proportion,50.0));
    CHECK(pixel(image,20,20)==foreground && pixel(image,75,20)==background);
    bar.SetValue(100); image=render(bar,"rect-full");
    CHECK(close_to(bar.m_proportion,200.0)); CHECK(pixel(image,180,20)==foreground);
    bar.SetValue(150); CHECK(bar.m_step==150); image=render(bar,"rect-clamped");
    CHECK(bar.m_step==100 && close_to(bar.m_proportion,200.0));
    finish("original_memory_renderer_handles_zero_partial_full_and_lazy_clamp");

    bar.SetValue(50); bar.Disable("Stopped"); image=render(bar,"disabled-half");
    CHECK(close_to(bar.m_proportion,100.0));
    CHECK(pixel(image,50,20)==disabled && pixel(image,150,20)==background);
    CHECK(bar.IsEnabled());
    bar.SetValue(25); CHECK(bar.wxWindow::Disable()); CHECK(!bar.IsEnabled() && !bar.m_disable);
    image=render(bar,"native-disabled-custom-enabled");
    CHECK(pixel(image,20,20)==foreground && pixel(image,75,20)==background);
    CHECK(bar.Enable()); CHECK(bar.IsEnabled());
    finish("custom_disabled_fill_is_independent_of_native_enable_state");

    bar.SetVerticalSpace(6); bar.SetRadius(0); bar.SetValue(50); image=render(bar,"vertical-inset");
    CHECK(pixel(image,50,2)==untouched && pixel(image,150,2)==untouched);
    CHECK(pixel(image,50,38)==untouched && pixel(image,150,38)==untouched);
    CHECK(pixel(image,50,20)==foreground && pixel(image,150,20)==background);
    finish("vertical_inset_moves_both_fills_and_preserves_outside_margins");

    bar.SetVerticalSpace(0); bar.SetRadius(10); bar.SetValue(1); image=render(bar,"rounded-small");
    CHECK(close_to(bar.m_proportion,20.0));
    CHECK(pixel(image,10,20)==foreground && pixel(image,40,20)==background);
    CHECK(pixel(image,1,1)==untouched);
    bar.SetValue(0); image=render(bar,"rounded-zero");
    CHECK(close_to(bar.m_proportion,0.0)); CHECK(pixel(image,10,20)==background);
    bar.SetValue(50); image=render(bar,"rounded-half"); CHECK(close_to(bar.m_proportion,100.0));
    bar.SetValue(1); bar.Disable("Rounded"); image=render(bar,"rounded-disabled-small");
    CHECK(close_to(bar.m_proportion,20.0)); CHECK(pixel(image,10,20)==disabled);
    bar.SetValue(0); bar.Disable("Rounded zero"); image=render(bar,"rounded-disabled-zero");
    CHECK(close_to(bar.m_proportion,0.0)); CHECK(pixel(image,10,20)==background);
    finish("rounded_render_inflates_small_nonzero_progress_but_preserves_zero");

    const wxFont control_font(wxFontInfo(16).Family(wxFONTFAMILY_SWISS)); CHECK(control_font.IsOk());
    bar.SetFont(control_font); bar.SetRadius(0); bar.ShowNumber(true);
    const int bar_width=200-text_extent(control_font,"000%").x-20;
    CHECK(bar_width>60 && bar_width<180);
    for (int value:{9,25,100}) {
        bar.SetValue(value); image=render(bar,"numeric-progress");
        CHECK(close_to(bar.m_proportion,double(bar_width)*double(value)/100.0));
        const wxImage reference=text_reference(image.GetSize(),control_font,wxString::Format("%d%%",value),bar_width+10,"numeric-reference");
        expect_text_gutter(image,reference,bar_width);
        CHECK(pixel(image,bar_width+5,20)==untouched);
    }
    finish("numeric_text_uses_reserved_right_gutter_and_exact_percentage_raster");

    bar.SetValue(25); bar.Disable("OK"); image=render(bar,"disabled-number");
    CHECK(close_to(bar.m_proportion,double(bar_width)/4.0));
    const wxImage reference=text_reference(image.GetSize(),Label::Head_12,"OK",bar_width+10,"disabled-reference");
    expect_text_gutter(image,reference,bar_width);
    bar.ShowNumber(false); image=render(bar,"disabled-number-hidden");
    CHECK(close_to(bar.m_proportion,50.0)); CHECK(pixel(image,180,20)==background);
    finish("disabled_text_uses_original_external_font_and_number_visibility");

    auto paints=std::make_shared<unsigned>(0);
    bar.Bind(wxEVT_PAINT,[paints](wxPaintEvent& event){ ++*paints; event.Skip(); });
    bar.SetValue(150); CHECK(bar.m_step==150); const unsigned before=*paints;
    owner.frame->Show(); CHECK(until([&]{return *paints>before;}));
    CHECK(owner.frame->IsShownOnScreen() && bar.IsShownOnScreen());
    CHECK(bar.m_step==100 && close_to(bar.m_proportion,200.0));
    bar.SetValue(50); const unsigned next=*paints; bar.Refresh(); bar.Update();
    CHECK(until([&]{return *paints>next;})); CHECK(close_to(bar.m_proportion,100.0));
    finish("bound_native_paint_event_executes_original_renderer_without_screen_capture");

    std::vector<wxWindow*> windows{owner.frame.get(),&bar,&floor};
    std::vector<wxWeakRef<wxWindow>> weak; auto destroyed=std::make_shared<std::set<wxWindow*>>();
    for (auto* window:windows) {
        weak.emplace_back(window); window->Bind(wxEVT_DESTROY,[destroyed,window](wxWindowDestroyEvent& event){
            if (event.GetEventObject()==window) destroyed->insert(window); event.Skip();
        });
    }
    owner.frame->Destroy();
    CHECK(until([&]{for (const auto& item:weak) if (item) return false; return true;}));
    CHECK(destroyed->size()==windows.size() && !owner.frame);
    finish("native_parent_destruction_releases_both_original_progress_controls");
}

int main(int argc,char** argv) {
    wxSetAssertHandler(native_assert);
    if (!wxEntryStart(argc,argv)) { std::fprintf(stderr,"FAIL progress_controls: wxEntryStart failed\n"); return 2; }
    wxLog::SetActiveTarget(new wxLogStderr);
    if (!wxTheApp->CallOnInit()) { wxEntryCleanup(); return 2; }
    wxInitAllImageHandlers(); Label::Head_12=wxFont(wxFontInfo(12).Family(wxFONTFAMILY_SWISS));
    int result=0;
    { wxEventLoop loop; wxEventLoopActivator active(&loop);
      try {
        CHECK(Label::Head_12.IsOk());
        const wxSize size=wxGetDisplaySize(); const char* display=std::getenv("DISPLAY");
        std::printf("NATIVE_ENV wx=%s display=%s screen=%dx%d depth=%d font=%s\n",wxString(wxVERSION_STRING).utf8_str().data(),display?display:"",size.x,size.y,wxDisplayDepth(),Label::Head_12.GetNativeFontInfoDesc().utf8_str().data());
        CHECK(size.x>=640 && size.y>=480 && wxDisplayDepth()==24);
        suite(); pump(); std::printf("PASS progress_controls cases=%u assertions=%u\n",progress_fixture::cases,progress_fixture::assertions);
      } catch (const std::exception& error) { std::fprintf(stderr,"FAIL progress_controls: %s\n",error.what()); result=1; }
    }
    Label::Head_12=wxNullFont;
    wxTheApp->OnExit(); wxEntryCleanup(); return result;
}
