#include "fixture.hpp"
#include "FFScrollButton.hpp"
#include "capture.hpp"
#include <algorithm>
#include <array>
#include <cstring>
#include <memory>
#include <stdexcept>
#include <wx/dcclient.h>
#include <wx/evtloop.h>
#include <wx/frame.h>
#include <wx/log.h>
#include <wx/panel.h>
#include <wx/timer.h>
#include <wx/weakref.h>

using namespace button_fixture;
namespace button_fixture {
unsigned cases=0, assertions=0;
void require(bool condition,const char* expression,int line) {
    ++assertions;
    if (!condition) throw std::runtime_error(std::to_string(line)+": "+expression);
}
}
struct HarnessFailure : std::runtime_error { using std::runtime_error::runtime_error; };
static void admit(bool condition,const char* message) { if (!condition) throw HarnessFailure(message); }
class ScrollTestApp : public wxApp {
public:
    bool OnInit() override { SetExitOnFrameDelete(false); return true; }
};
wxIMPLEMENT_APP_NO_MAIN(ScrollTestApp);
static void native_assert(const wxString& file,int line,const wxString& function,
                          const wxString& condition,const wxString& message) {
    std::fprintf(stderr,"WX_ASSERT: %s:%d %s %s %s\n",file.utf8_str().data(),line,
                 function.utf8_str().data(),condition.utf8_str().data(),message.utf8_str().data());
    std::fflush(stderr); std::exit(3);
}
static void finish(const char* name) {
    static unsigned previous=0;
    ++cases;
    std::printf("CASE %s\nCASE_ASSERTIONS %s %u\n",name,name,assertions-previous);
    previous=assertions; std::fflush(stdout);
}
struct FrameOwner {
    wxWeakRef<wxFrame> frame;
    FrameOwner():frame(new wxFrame(nullptr,wxID_ANY,"Original scroll button",wxPoint(40,40),wxSize(740,460))) {
        frame->SetClientSize(740,460); wxTheApp->SetTopWindow(frame.get());
    }
    ~FrameOwner() { if (frame) { frame->Destroy(); pump(); } }
};
struct Probe {
    wxTimer* timer=nullptr;
    wxEvtHandler* owner=nullptr;
    unsigned deliveries=0, stop_at=1, bad_identity=0, sizes=0, propagated_mouse=0;
    int first_interval=-1;
    bool first_running=false, first_periodic=false;
};
static std::shared_ptr<Probe> observe(FFScrollButton& control,wxWindow& parent) {
    auto p=std::make_shared<Probe>(); p->owner=&control;
    control.Bind(wxEVT_TIMER,[p](wxTimerEvent& event) {
        wxTimer& timer=event.GetTimer();
        if (!p->timer) {
            p->timer=&timer; p->first_interval=timer.GetInterval();
            p->first_running=timer.IsRunning(); p->first_periodic=!timer.IsOneShot();
        }
        if (p->timer!=&timer || timer.GetOwner()!=p->owner || event.GetEventObject()!=p->owner ||
            event.GetId()!=timer.GetId() || event.GetInterval()!=25) ++p->bad_identity;
        ++p->deliveries;
        // Stop only the real observed timer. The already delivered event still
        // reaches the unchanged production handler through ordinary Skip().
        if (p->deliveries>=p->stop_at) timer.Stop();
        event.Skip();
    });
    control.Bind(wxEVT_SIZE,[p](wxSizeEvent& event) { ++p->sizes; event.Skip(); });
    auto mouse=[p](wxMouseEvent& event) {
        if (event.GetTimestamp()!=142580329) { event.Skip(); return; }
        if (event.GetEventObject()==p->owner) ++p->propagated_mouse;
    };
    parent.Bind(wxEVT_ENTER_WINDOW,mouse); parent.Bind(wxEVT_LEAVE_WINDOW,mouse);
    parent.Bind(wxEVT_LEFT_DOWN,mouse); parent.Bind(wxEVT_LEFT_UP,mouse);
    return p;
}
static std::shared_ptr<unsigned> observe_paints(FFScrollButton& control) {
    auto p=std::make_shared<unsigned>(0);
    control.Bind(wxEVT_PAINT,[p](wxPaintEvent& event) { ++*p; event.Skip(); });
    return p;
}
static void resize(FFScrollButton& control,int width,const Probe& p) {
    const unsigned before=p.sizes;
    const bool changed=control.GetClientSize()!=wxSize(width,84);
    control.SetMinSize(wxSize(1,1)); control.SetClientSize(width,84);
    CHECK(!changed || until([&]{return p.sizes>before;}));
    CHECK(control.GetClientSize()==wxSize(width,84));
}
static void mouse(FFScrollButton& control,wxEventType type,Probe& p) {
    const unsigned before=p.propagated_mouse;
    wxMouseEvent event(type); event.SetEventObject(&control); event.SetId(control.GetId());
    event.SetTimestamp(142580329); event.SetPosition(wxPoint(5,5));
    event.SetLeftDown(type==wxEVT_LEFT_DOWN); event.ResumePropagation(wxEVENT_PROPAGATE_MAX);
    CHECK(control.GetEventHandler()->ProcessEvent(event));
    CHECK(p.propagated_mouse==before+1);
}
static void advance(Probe& p,const std::shared_ptr<unsigned>& paints,unsigned ticks,bool expect_repaint) {
    admit(p.timer && !p.timer->IsRunning() && ticks>0 && ticks<300,"Invalid native timer admission");
    const unsigned before=p.deliveries, paint_before=*paints;
    p.stop_at=before+ticks;
    CHECK(p.timer->Start(25,false));
    CHECK(until([&]{return p.deliveries>=p.stop_at;},1000+ticks*75));
    CHECK(p.deliveries==before+ticks && !p.timer->IsRunning() && p.bad_identity==0);
    if (expect_repaint) CHECK(until([&]{return *paints>paint_before;}));
    std::printf("TIMER delivered_before=%u delivered_after=%u requested=%u paint_before=%u paint_after=%u stopped=true\n",
                before,p.deliveries,ticks,paint_before,*paints);
}
struct Snapshot { wxImage image; unsigned serial; };
static Snapshot snapshot(wxWindow& control,const std::shared_ptr<unsigned>& paints,Probe& p) {
    const unsigned before=p.deliveries;
    CHECK(p.timer!=nullptr && !p.timer->IsRunning());
    wxImage image=capture(control,paints);
    CHECK(p.deliveries==before && !p.timer->IsRunning());
    static unsigned serial=0;
    std::printf("CAPTURE serial=%u width=%d height=%d deliveries=%u\n",++serial,image.GetWidth(),image.GetHeight(),p.deliveries);
    return {image,serial};
}
static const std::array<unsigned char,3> background{240,242,244};
static const wxColour normal(211,23,41), hover(19,167,67), pressed(37,59,211), disabled(171,31,181);
static constexpr int reference_padding=32;
static bool uniform_background(const wxImage& image) {
    for (int y=0;y<image.GetHeight();++y) for (int x=0;x<image.GetWidth();++x)
        if (image.GetRed(x,y)!=background[0] || image.GetGreen(x,y)!=background[1] || image.GetBlue(x,y)!=background[2]) return false;
    return true;
}
static unsigned ink_count(const wxImage& image,const wxColour& color) {
    unsigned count=0;
    for (int y=0;y<image.GetHeight();++y) for (int x=0;x<image.GetWidth();++x)
        if (std::abs(int(image.GetRed(x,y))-int(color.Red()))<=3 &&
            std::abs(int(image.GetGreen(x,y))-int(color.Green()))<=3 &&
            std::abs(int(image.GetBlue(x,y))-int(color.Blue()))<=3) ++count;
    return count;
}
static bool identical(const wxImage& a,const wxImage& b) {
    return a.GetSize()==b.GetSize() && std::memcmp(a.GetData(),b.GetData(),3u*a.GetWidth()*a.GetHeight())==0;
}
static bool matches_pattern(const wxImage& actual,const wxImage& reference,int content_width,int offset,bool scrolling) {
    if (actual.GetHeight()!=reference.GetHeight() || content_width<=0 ||
        reference.GetWidth()!=content_width+2*reference_padding) return false;
    for (int y=0;y<actual.GetHeight();++y) for (int x=0;x<actual.GetWidth();++x) {
        auto expected=background;
        for (int copy=0;copy<(scrolling?2:1);++copy) {
            const int source_x=x-offset-copy*(content_width+20)+reference_padding;
            if (source_x>=0 && source_x<reference.GetWidth()) {
                const std::array<unsigned char,3> ink{reference.GetRed(source_x,y),reference.GetGreen(source_x,y),reference.GetBlue(source_x,y)};
                // Native DrawText has a transparent background. Reference
                // admission keeps the two copies' painted ink disjoint.
                if (ink!=background) expected=ink;
            }
        }
        if (actual.GetRed(x,y)!=expected[0] || actual.GetGreen(x,y)!=expected[1] || actual.GetBlue(x,y)!=expected[2]) return false;
    }
    return true;
}
static void expect_pattern(const Snapshot& actual,const Snapshot& reference,int content_width,int offset,bool scrolling) {
    std::printf("ORACLE pattern image=%u reference=%u content_width=%d offset=%d copies=%u gap=20 reference_origin=%d\n",
                actual.serial,reference.serial,content_width,offset,scrolling?2u:1u,reference_padding);
    CHECK(matches_pattern(actual.image,reference.image,content_width,offset,scrolling));
}
static void expect_ink(const Snapshot& image,const wxColour& color) {
    std::printf("ORACLE ink image=%u red=%u green=%u blue=%u minimum=12 tolerance=3\n",
                image.serial,unsigned(color.Red()),unsigned(color.Green()),unsigned(color.Blue()));
    CHECK(ink_count(image.image,color)>=12);
}

class FontReferenceSurface : public wxWindow {
    wxString text;
public:
    std::shared_ptr<unsigned> paints=std::make_shared<unsigned>(0);
    FontReferenceSurface(wxWindow* parent,const wxFont& font)
        :wxWindow(parent,wxID_ANY,wxPoint(30,150),wxSize(64,84)) {
        SetFont(font); SetBackgroundStyle(wxBG_STYLE_PAINT);
        Bind(wxEVT_PAINT,[this](wxPaintEvent&) {
            ++*paints;
            wxPaintDC dc(this);
            dc.SetBackground(wxBrush(wxColour(background[0],background[1],background[2])));
            dc.Clear(); dc.SetFont(GetFont()); dc.SetTextForeground(normal);
            dc.SetBackgroundMode(wxBRUSHSTYLE_TRANSPARENT);
            dc.DrawText(text,wxPoint(reference_padding,(GetClientSize().GetHeight()-dc.GetCharHeight())/2));
        });
    }
    void configure(const wxString& value,int logical_width) {
        text=value; SetMinSize(wxSize(1,1));
        SetClientSize(logical_width+2*reference_padding,84); Show();
    }
};
static Snapshot capture_font_reference(FontReferenceSurface& surface,const char* role,
                                      const wxString& label,int logical_width,Probe& p) {
    surface.configure(label,logical_width);
    admit(logical_width>0 && surface.GetClientSize()==wxSize(logical_width+2*reference_padding,84),
          "Native reference surface has unexpected dimensions");
    const auto result=snapshot(surface,surface.paints,p); expect_ink(result,normal);
    int left=result.image.GetWidth(), right=-1, top=result.image.GetHeight(), bottom=-1;
    for (int y=0;y<result.image.GetHeight();++y) for (int x=0;x<result.image.GetWidth();++x) {
        if (result.image.GetRed(x,y)==background[0] && result.image.GetGreen(x,y)==background[1] &&
            result.image.GetBlue(x,y)==background[2]) continue;
        left=std::min(left,x); right=std::max(right,x); top=std::min(top,y); bottom=std::max(bottom,y);
    }
    // Preserve the observed overhang inside wide blank guards. These bounded
    // font admissions also keep ink from the two 20-pixel-gap copies disjoint.
    admit(right>=left && left>=reference_padding-8 && right<reference_padding+logical_width+8 &&
          top>0 && bottom<result.image.GetHeight()-1,"Native reference ink exceeds its padded admission");
    std::printf("REFERENCE role=%s image=%u window=%d label=%s logical_width=%d origin=%d ink_left=%d ink_right=%d ink_top=%d ink_bottom=%d\n",
                role,result.serial,surface.GetId(),label.utf8_str().data(),logical_width,reference_padding,left,right,top,bottom);
    return result;
}

static void suite() {
    FrameOwner owner;
    // A frame expands its unique child to the full client area. Let a genuine
    // panel receive that layout while the tested control keeps its exact size.
    auto& host=*new wxPanel(owner.frame.get(),wxID_ANY);
    auto& control=*new FFScrollButton(&host,1101,"pending",0,false);
    // The original constructor leaves m_should_scroll uninitialized. Establish
    // its state through the public override before ANY event-loop pumping.
    control.SetLabel("");
    auto p=observe(control,host); auto paints=observe_paints(control);
    control.SetBGUniformColor(wxColour(background[0],background[1],background[2]));
    control.SetFontColor(normal); control.SetFontHoverColor(hover);
    control.SetFontPressColor(pressed); control.SetFontDisableColor(disabled);
    control.SetMinSize(wxSize(1,1)); control.SetSize(30,30,240,84);
    owner.frame->Show();
    CHECK(until([&]{return p->deliveries>0;}));
    CHECK(p->deliveries==1 && p->timer!=nullptr && p->bad_identity==0);
    CHECK(p->first_interval==25 && p->first_running && p->first_periodic && !p->timer->IsRunning());
    CHECK(control.GetLabel().empty() && control.GetParent()==&host && host.GetParent()==owner.frame.get() && control.GetId()==1101);
    CHECK(icon_calls.empty());
    mouse(control,wxEVT_LEAVE_WINDOW,*p); settle();
    auto empty=snapshot(control,paints,*p); CHECK(uniform_background(empty.image));
    finish("constructor_timer_and_public_empty_label_establish_initialized_state");

    control.SetFont(wxFont(wxFontInfo(28).Family(wxFONTFAMILY_TELETYPE).FaceName("DejaVu Sans Mono")));
    wxScreenDC metric; metric.SetFont(control.GetFont());
    wxString label; int width=0; wxSize extent;
    for (const char* candidate:{"MWQH7N2K","MWQH7N2KX2","MWQH7N2KX2R4"}) {
        const wxString value=wxString::FromUTF8(candidate); const wxSize size=metric.GetTextExtent(value);
        if (size.x>=100 && size.x<=220 && size.x%2==0) { label=value; width=size.x; extent=size; break; }
    }
    admit(!label.empty() && width%2==0,"No bounded even-width native font metric for exact wrap equality");
    admit(metric.GetTextExtent(label+label).x==2*width,"Repeated native glyph metrics are not additive");
    const int period=width+20; const unsigned half_period=unsigned(period/2), middle=unsigned(period/4);
    std::printf("METRIC label=%s width=%d height=%d period=%d speed=2\n",label.utf8_str().data(),width,extent.y,period);
    // Logical text width does not bound glyph ink. Capture each exact label on
    // a separate genuine native paint surface without changing target state.
    auto& reference_surface=*new FontReferenceSurface(&host,control.GetFont());
    const wxString reference_short_label="MW";
    const wxSize reference_short_extent=metric.GetTextExtent(reference_short_label);
    admit(reference_short_extent.x>0 && reference_short_extent.x<width-1,
          "Short reference label must fit the actual native panel");
    const auto font_reference=capture_font_reference(reference_surface,"original",label,width,*p);
    const auto short_font_reference=capture_font_reference(reference_surface,"short",reference_short_label,reference_short_extent.x,*p);
    const auto doubled_font_reference=capture_font_reference(reference_surface,"doubled",label+label,2*width,*p);
    reference_surface.Hide();
    control.SetLabel(label);
    CHECK(control.GetLabel()==label && control.GetMinSize()==extent+wxSize(control.FromDIP(32),control.FromDIP(12)));
    resize(control,width,*p);
    const auto reference=snapshot(control,paints,*p); expect_ink(reference,normal);
    expect_pattern(reference,font_reference,width,0,false);
    advance(*p,paints,3,false);
    const auto paused=snapshot(control,paints,*p); CHECK(identical(paused.image,reference.image));
    finish("exact_measured_text_width_fits_and_native_timer_preserves_pause");

    resize(control,width-1,*p);
    expect_pattern(snapshot(control,paints,*p),font_reference,width,0,true);
    advance(*p,paints,1,true);
    expect_pattern(snapshot(control,paints,*p),font_reference,width,-2,true);
    advance(*p,paints,middle-1,true);
    expect_pattern(snapshot(control,paints,*p),font_reference,width,-2*int(middle),true);
    finish("native_resize_and_timer_scroll_two_pixels_with_a_second_text_copy");

    advance(*p,paints,half_period-1-middle,true);
    expect_pattern(snapshot(control,paints,*p),font_reference,width,-period+2,true);
    advance(*p,paints,1,true);
    expect_pattern(snapshot(control,paints,*p),font_reference,width,-period,true);
    advance(*p,paints,1,true);
    // Equality is visually periodic. This NEXT tick distinguishes '<' from '<='.
    expect_pattern(snapshot(control,paints,*p),font_reference,width,0,true);
    advance(*p,paints,1,true);
    expect_pattern(snapshot(control,paints,*p),font_reference,width,-2,true);
    finish("strict_wrap_boundary_holds_phase_then_resets_on_the_next_tick");

    resize(control,width+40,*p);
    const auto centered=snapshot(control,paints,*p); expect_pattern(centered,font_reference,width,20,false);
    advance(*p,paints,3,false);
    const auto centered_paused=snapshot(control,paints,*p); CHECK(identical(centered_paused.image,centered.image));
    finish("wider_native_resize_resets_scroll_and_centers_the_original_text");

    resize(control,width-1,*p); advance(*p,paints,2,true);
    const wxString short_label="MW"; const wxSize short_extent=metric.GetTextExtent(short_label);
    admit(short_extent.x>0 && short_extent.x<width-1,"Short label must fit the actual native panel");
    control.SetLabel(short_label);
    CHECK(control.GetLabel()==short_label && control.GetMinSize()==short_extent+wxSize(control.FromDIP(32),control.FromDIP(12)));
    resize(control,width-1,*p);
    const auto shorter=snapshot(control,paints,*p);
    expect_pattern(shorter,short_font_reference,short_extent.x,(width-1-short_extent.x)/2,false);
    advance(*p,paints,3,false);
    const auto shorter_paused=snapshot(control,paints,*p); CHECK(identical(shorter_paused.image,shorter.image));
    finish("public_short_label_replaces_text_and_resets_a_scrolled_offset");

    control.SetLabel(""); CHECK(control.GetLabel().empty()); resize(control,64,*p);
    auto cleared=snapshot(control,paints,*p); CHECK(uniform_background(cleared.image));
    advance(*p,paints,3,false);
    auto cleared_paused=snapshot(control,paints,*p); CHECK(identical(cleared_paused.image,cleared.image));
    finish("empty_label_clears_native_paint_and_remains_paused");

    control.SetLabel(label); resize(control,width+40,*p);
    expect_ink(snapshot(control,paints,*p),normal);
    mouse(control,wxEVT_ENTER_WINDOW,*p); expect_ink(snapshot(control,paints,*p),hover);
    mouse(control,wxEVT_LEFT_DOWN,*p); expect_ink(snapshot(control,paints,*p),pressed);
    mouse(control,wxEVT_ENTER_WINDOW,*p); expect_ink(snapshot(control,paints,*p),pressed);
    CHECK(control.Enable(false)); CHECK(!control.IsEnabled()); expect_ink(snapshot(control,paints,*p),disabled);
    CHECK(control.Enable(true)); CHECK(control.IsEnabled()); expect_ink(snapshot(control,paints,*p),pressed);
    control.SetEnable(false); CHECK(control.IsEnabled()); expect_ink(snapshot(control,paints,*p),disabled);
    control.SetEnable(true); expect_ink(snapshot(control,paints,*p),pressed);
    mouse(control,wxEVT_LEAVE_WINDOW,*p); expect_ink(snapshot(control,paints,*p),normal);
    finish("native_paint_preserves_hover_press_and_both_disabled_priorities");

    resize(control,width-1,*p); advance(*p,paints,3,true);
    expect_pattern(snapshot(control,paints,*p),font_reference,width,-6,true);
    control.SetLabel(label+label); CHECK(control.GetLabel()==label+label);
    resize(control,width-1,*p);
    expect_pattern(snapshot(control,paints,*p),doubled_font_reference,2*width,-6,true);
    advance(*p,paints,1,true);
    expect_pattern(snapshot(control,paints,*p),doubled_font_reference,2*width,-8,true);
    finish("a_still_wide_replacement_label_preserves_the_existing_scroll_offset");

    wxWeakRef<wxWindow> weak_control(&control), weak_host(&host), weak_reference(&reference_surface); wxWeakRef<wxFrame> weak_frame(owner.frame.get());
    auto destroyed=std::make_shared<unsigned>(0), deliveries_at_destruction=std::make_shared<unsigned>(0);
    control.Bind(wxEVT_DESTROY,[destroyed,deliveries_at_destruction,p](wxWindowDestroyEvent& event) {
        ++*destroyed; *deliveries_at_destruction=p->deliveries; event.Skip();
    });
    p->stop_at=p->deliveries+100;
    CHECK(p->timer->Start(25,false)); CHECK(p->timer->IsRunning());
    const unsigned before_destroy=p->deliveries;
    owner.frame->Destroy();
    CHECK(until([&]{return !weak_control && !weak_host && !weak_reference && !weak_frame;}));
    p->timer=nullptr;
    for (unsigned n=0;n<20;++n) { pump(); wxMilliSleep(5); }
    CHECK(*destroyed==1 && !owner.frame && !weak_host && !weak_reference && p->deliveries==*deliveries_at_destruction);
    std::printf("DESTROY deliveries_before_request=%u deliveries_at_destruction=%u deliveries_after_wait=%u\n",
                before_destroy,*deliveries_at_destruction,p->deliveries);
    finish("native_destruction_removes_the_running_timer_and_pending_widget");
}

int main(int argc,char** argv) {
    wxSetAssertHandler(native_assert);
    if (!wxEntryStart(argc,argv)) { std::fprintf(stderr,"HARNESS scroll_controls: wxEntryStart failed\n"); return 2; }
    wxLog::SetActiveTarget(new wxLogStderr);
    if (!wxTheApp->CallOnInit()) { wxEntryCleanup(); return 2; }
    wxInitAllImageHandlers(); int result=0;
    {
        wxEventLoop loop; wxEventLoopActivator active(&loop);
        try {
            const wxSize display=wxGetDisplaySize();
            std::printf("NATIVE_ENV wx=%s screen=%dx%d depth=%d\n",wxString(wxVERSION_STRING).utf8_str().data(),display.x,display.y,wxDisplayDepth());
            CHECK(display.x>=900 && display.y>=600 && wxDisplayDepth()==24);
            const char* profile=std::getenv("SCROLL_TEST_PROFILE");
            admit(profile && std::string(profile)=="linux-native-timer","Explicit linux-native-timer profile is required");
            std::printf("PROFILE scroll_controls selection=linux-native-timer selected_cases=10 constructor_before_SetLabel=UNEXECUTED\n");
            suite(); pump(); std::printf("PASS scroll_controls cases=%u assertions=%u\n",cases,assertions);
        } catch (const HarnessFailure& error) {
            std::fprintf(stderr,"HARNESS scroll_controls: %s\n",error.what()); result=2;
        } catch (const std::exception& error) {
            std::fprintf(stderr,"FAIL scroll_controls: %s\n",error.what()); result=1;
        }
    }
    wxTheApp->OnExit(); wxEntryCleanup(); return result;
}
