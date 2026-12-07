#include "fixture.hpp"
#include "capture.hpp"
#include <algorithm>
#include <array>
#include <cstdio>
#include <cstring>
#include <vector>
#include <wx/debug.h>
#include <wx/evtloop.h>
#include <wx/frame.h>
#include <wx/panel.h>
#include <wx/uiaction.h>
#include <wx/weakref.h>

using namespace Slic3r::GUI;
using namespace device_filter_fixture;
namespace device_filter_fixture {
unsigned cases=0, assertions=0;
void require(bool condition,const char* expression,int line) {
    ++assertions;
    if (!condition) throw std::runtime_error(std::to_string(line)+": "+expression);
}
}
struct HarnessFailure : std::runtime_error { using std::runtime_error::runtime_error; };
static void admit(bool condition,const char* message) { if (!condition) throw HarnessFailure(message); }
class DeviceFilterTestApp : public wxApp {
public:
    bool OnInit() override { SetExitOnFrameDelete(false); return true; }
};
wxIMPLEMENT_APP_NO_MAIN(DeviceFilterTestApp);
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
static void drain_queue() {
    auto barrier=std::make_shared<bool>(false);
    wxTheApp->CallAfter([barrier]{*barrier=true;});
    admit(until([&]{return *barrier;}),"The real queued-event barrier did not run");
    settle();
}
struct FrameOwner {
    wxWeakRef<wxFrame> frame;
    FrameOwner():frame(new wxFrame(nullptr,wxID_ANY,"Original device filter",wxPoint(50,50),wxSize(600,420))) {
        frame->SetClientSize(600,420); wxTheApp->SetTopWindow(frame.get());
    }
    ~FrameOwner() { if (frame) { frame->Destroy(); pump(); } }
};
static wxStaticText& label_child(DeviceFilterItem& item) {
    wxStaticText* found=nullptr;
    for (wxWindow* child : item.GetChildren()) {
        if (auto* text=dynamic_cast<wxStaticText*>(child)) {
            admit(found==nullptr,"More than one native label child"); found=text;
        }
    }
    admit(found!=nullptr,"The original native label child is missing"); return *found;
}
static wxSizer& rows_sizer(DeviceFilterPopupWindow& popup) {
    auto* outer=popup.GetSizer();
    admit(outer && outer->GetItemCount()==1,"The original popup outer sizer differs");
    auto* rows=outer->GetItem(size_t(0))->GetSizer();
    admit(rows!=nullptr,"The original popup rows sizer is absent"); return *rows;
}
struct EventObservation {
    wxString full,elided;
    int value,id;
    wxEventType type;
    wxWindow* custom_object;
    wxObject* base_object;
};
using Events=std::vector<EventObservation>;
static std::shared_ptr<Events> observe_events(DeviceFilterItem& item) {
    auto events=std::make_shared<Events>();
    item.Bind(EVT_DEVICE_FILTER_ITEM_CLICKED,[events](DeviceFilterEvent& event) {
        events->push_back({event.fullStringValue,event.elidedStringValue,event.intValue,
            event.GetId(),event.GetEventType(),event.eventObject,event.GetEventObject()});
    });
    return events;
}
static void check_payload(const EventObservation& event,DeviceFilterItem& item,const wxString& full,const wxString& elided) {
    CHECK(event.full==full); CHECK(event.elided==elided); CHECK(event.value==0);
    CHECK(event.id==item.GetId()); CHECK(event.type==EVT_DEVICE_FILTER_ITEM_CLICKED);
    CHECK(event.custom_object==&item); CHECK(event.base_object==nullptr);
}
static std::shared_ptr<unsigned> observe_paints(wxWindow& window) {
    auto count=std::make_shared<unsigned>(0);
    window.Bind(wxEVT_PAINT,[count](wxPaintEvent& event){++*count; event.Skip();});
    return count;
}
static wxImage snapshot(DeviceFilterItem& item,const std::shared_ptr<unsigned>& paints,const char* role) {
    const auto before=*paints;
    auto image=capture(item,paints);
    static unsigned serial=0;
    std::printf("CAPTURE serial=%u role=%s width=%d height=%d paints_before=%u paints_after=%u\n",
        ++serial,role,image.GetWidth(),image.GetHeight(),before,*paints);
    return image;
}
static unsigned rgb(const wxColour& color) {
    return (unsigned(color.Red())<<16)|(unsigned(color.Green())<<8)|unsigned(color.Blue());
}
static unsigned pixel(const wxImage& image,int x,int y) {
    admit(x>=0 && y>=0 && x<image.GetWidth() && y<image.GetHeight(),"The native image does not contain the declared observation");
    return (unsigned(image.GetRed(x,y))<<16)|(unsigned(image.GetGreen(x,y))<<8)|unsigned(image.GetBlue(x,y));
}
static void record_layout(const char* stage,DeviceFilterPopupWindow& popup,const std::vector<int>& widths) {
    const int row_height=popup.FromDIP(30);
    admit(row_height>0 && row_height<=256 && widths.size()<=2,"Native layout input is outside the bounded model domain");
    for (int width : widths) admit(width>0 && width<=4096,"A native row width is outside the bounded model domain");
    std::string list;
    for (int width : widths) { if (!list.empty()) list+=","; list+=std::to_string(width); }
    std::printf("MODEL_LAYOUT stage=%s widths=%s row_height=%d width=%d height=%d\n",stage,
        list.empty()?"-":list.c_str(),row_height,popup.GetSize().x,popup.GetSize().y);
}

static void suite() {
    FrameOwner owner;
    auto* host=new wxPanel(owner.frame.get(),wxID_ANY,wxPoint(0,0),wxSize(600,420));
    auto* item=new DeviceFilterItem(host,"Idle"); item->SetId(3401); item->SetPosition(wxPoint(25,25));
    auto* status=new DeviceStatusFilterItem(host,"Ready"); status->SetId(3402); status->SetPosition(wxPoint(25,90));
    wxStaticText& text=label_child(*item);
    wxStaticText& status_text=label_child(*status);
    auto paints=observe_paints(*item);
    auto events=observe_events(*item), status_events=observe_events(*status);
    owner.frame->Show(); owner.frame->Raise(); host->SetFocus(); settle();
    // wxGTK's simulator asks the focused widget for its content scale. Map and
    // focus the genuine host before using it, rather than issuing input while
    // no GTK widget can supply that scale.
    admit(wxWindow::FindFocus()!=nullptr,"The native input simulator requires a mapped focused widget");
    wxUIActionSimulator input;
    admit(input.MouseMove(1,1),"Native X11 input simulation is unavailable"); settle();
    admit(item->GetHandle()!=nullptr && status->GetHandle()!=nullptr && item->IsShownOnScreen(),"The original native items are not mapped");
    admit(item->GetContentScaleFactor()==1.0 && item->FromDIP(30)==30,"This profile requires a native unit-scale display");
    std::puts("NATIVE_ADMISSION mapped_items=2 unit_scale=1 pointer_outside=1");
    CHECK(item->GetParent()==host && status->GetParent()==host);
    CHECK(item->IsValid() && !item->IsSelect() && !item->IsPressed());
    CHECK(status->GetStatus()=="Ready" && status->GetLabel()=="Ready");
    CHECK(item->GetLabel()=="Idle" && text.GetLabel()=="Idle");
    const int initial_width=std::max(item->FromDIP(80),text.GetTextExtent("Idle").x+item->FromDIP(35));
    admit(text.GetTextExtent("Idle").x+item->FromDIP(35)<item->FromDIP(80),"The selected default native font must exercise the strict minimum-width branch");
    CHECK(item->GetMinSize()==wxSize(initial_width,item->FromDIP(30)));
    CHECK(item->GetSize()==item->GetMinSize());
    CHECK(item->GetMaxSize().y==item->FromDIP(30));
    CHECK(item->GetChildren().GetCount()==1 && status->GetChildren().GetCount()==1);
    item->SetValid(false); CHECK(!item->IsValid()); item->SetValid(true); CHECK(item->IsValid());
    finish("native_construction_and_public_state");

    const wxFont font(wxFontInfo(10).Family(wxFONTFAMILY_TELETYPE).FaceName("DejaVu Sans Mono"));
    admit(font.IsOk() && font.GetFaceName()=="DejaVu Sans Mono","The declared genuine native font is unavailable");
    text.SetFont(font); status_text.SetFont(font);
    item->SetLabel(""); CHECK(item->GetLabel().empty() && text.GetLabel().empty());
    CHECK(item->GetMinSize()==wxSize(item->FromDIP(80),item->FromDIP(30)));
    item->SetLabel("Short"); CHECK(text.GetLabel()=="Short");
    const int short_width=std::max(item->FromDIP(80),text.GetTextExtent("Short").x+item->FromDIP(35));
    CHECK(item->GetMinSize().x==short_width && item->GetSize().x==short_width);
    const wxString long_label('W',80);
    const int glyph=text.GetTextExtent("W").x, dots=text.GetTextExtent("...").x, budget=item->FromDIP(170);
    admit(glyph>0 && dots>0 && 2*dots<=budget && text.GetTextExtent(long_label).x>budget,"The native font does not admit the intended long-label boundary");
    for (unsigned prefix=0;prefix<80;++prefix)
        admit(text.GetTextExtent(long_label.Left(prefix)+"...").x==int(prefix)*glyph+dots,"The selected native mono font has non-linear prefix metrics");
    const int retained=(budget-2*dots)/glyph+1;
    admit(retained>0 && retained<80,"The measured native truncation boundary is outside the corpus");
    const wxString expected_elided=long_label.Left(retained)+"...";
    item->SetLabel(long_label);
    CHECK(item->GetLabel()==long_label);
    CHECK(text.GetLabel()==expected_elided);
    CHECK(text.GetTextExtent(expected_elided).x+dots>budget);
    CHECK(text.GetTextExtent(long_label.Left(retained-1)+"...").x+dots<=budget);
    const int elided_width=std::max(item->FromDIP(80),text.GetTextExtent(expected_elided).x+item->FromDIP(35));
    CHECK(item->GetMinSize()==wxSize(elided_width,item->FromDIP(30)));
    CHECK(item->GetSize()==item->GetMinSize());
    std::printf("NATIVE_FONT glyph=%d dots=%d budget=%d retained=%d elided_width=%d short_width=%d\n",glyph,dots,budget,retained,elided_width,short_width);
    finish("native_font_metrics_and_original_elision");

    wxCommandEvent fresh_base(EVT_DEVICE_FILTER_ITEM_CLICKED,731);
    admit(fresh_base.GetEventObject()==nullptr && fresh_base.GetString().empty() && fresh_base.GetInt()==0 && fresh_base.GetTimestamp()==0,
        "The genuine freshly constructed wx command-event defaults differ");
    DeviceFilterEvent original(EVT_DEVICE_FILTER_ITEM_CLICKED,731,long_label,expected_elided,42,item);
    original.SetEventObject(item); original.SetString("base-only"); original.SetInt(99); original.SetTimestamp(1234);
    std::unique_ptr<wxEvent> copy_base(original.Clone());
    auto* copy=dynamic_cast<DeviceFilterEvent*>(copy_base.get());
    CHECK(copy!=nullptr && copy!=&original);
    CHECK(copy->GetEventType()==original.GetEventType()); CHECK(copy->GetId()==731);
    CHECK(copy->fullStringValue==long_label && copy->elidedStringValue==expected_elided);
    CHECK(copy->intValue==42 && copy->eventObject==item);
    CHECK(copy->GetEventObject()==nullptr);
    CHECK(copy->GetString().empty() && copy->GetInt()==0 && copy->GetTimestamp()==0);
    copy->fullStringValue="changed"; CHECK(original.fullStringValue==long_label);
    CHECK(original.GetEventObject()==item && original.GetString()=="base-only" && original.GetInt()==99);
    finish("clone_preserves_custom_payload_and_characterizes_base_reset");

    // Exercise every old/new/hit combination through public production setters.
    // Setup uses hit=false; observations are cleared only before the named step.
    for (int old=0;old<2;++old) for (int next=0;next<2;++next) for (int hit=0;hit<2;++hit) {
        item->SetPressed(bool(old),false); drain_queue(); events->clear();
        CHECK(item->IsPressed()==bool(old));
        item->SetPressed(bool(next),bool(hit));
        CHECK(item->IsPressed()==bool(next)); CHECK(events->empty());
        drain_queue();
        const size_t expected_events=size_t(old!=next && next==0 && hit!=0);
        CHECK(events->size()==expected_events);
        if (expected_events) check_payload(events->front(),*item,long_label,expected_elided);
        std::printf("MODEL_PRESS old=%d next=%d hit=%d pressed=%d emitted=%zu\n",old,next,hit,int(item->IsPressed()),events->size());
    }
    item->SetPressed(false,false); drain_queue(); events->clear();
    item->SetValid(false); item->SetPressed(true,true); item->SetPressed(false,true);
    CHECK(events->empty()); drain_queue(); CHECK(events->size()==1);
    check_payload(events->front(),*item,long_label,expected_elided);
    item->SetValid(true); events->clear();
    finish("all_press_hit_transitions_and_invalid_flag_characterization");

    status->SetStatus("Busy"); CHECK(status->GetStatus()=="Busy" && status->GetLabel()=="Busy");
    CHECK(status_text.GetLabel()=="Busy");
    status->SetLabel("Display only");
    CHECK(status->GetStatus()=="Busy" && status->GetLabel()=="Display only");
    CHECK(status_text.GetLabel()=="Display only");
    status->SetPressed(true,true); status->SetPressed(false,true); CHECK(status_events->empty());
    drain_queue(); CHECK(status_events->size()==1);
    check_payload(status_events->front(),*status,"Busy","Display only");
    status->SetStatus(""); CHECK(status->GetStatus().empty() && status->GetLabel().empty() && status_text.GetLabel().empty());
    status_events->clear();
    finish("status_storage_and_queued_display_payload");

    const unsigned white=0xffffff, dark=0x333333, selected=0x328dfb, active=0xd9eaff;
    for (int pressed=0;pressed<2;++pressed) for (int hover=0;hover<2;++hover) for (int select=0;select<2;++select) {
        item->SetSelect(bool(select)); item->SetHover(bool(hover)); item->SetPressed(bool(pressed),false);
        auto image=snapshot(*item,paints,"color_precedence");
        const unsigned expected_bg=(pressed || hover)?active:select?selected:white;
        const unsigned expected_fg=(!pressed && !hover && select)?white:dark;
        CHECK(pixel(image,2,image.GetHeight()/2)==expected_bg);
        CHECK(rgb(text.GetBackgroundColour())==expected_bg);
        CHECK(rgb(text.GetForegroundColour())==expected_fg);
        std::printf("MODEL_COLOR pressed=%d hover=%d selected=%d background=%u foreground=%u\n",pressed,hover,select,
            pixel(image,2,image.GetHeight()/2),rgb(text.GetForegroundColour()));
    }
    item->SetPressed(false,false); item->SetHover(false); item->SetSelect(false);
    for (int round=0;round<4;++round) {
        item->SetTopCornerRound(bool(round&1)); item->SetBottomCornerRound(bool(round&2));
        auto image=snapshot(*item,paints,"corner_flags_are_rectangular");
        CHECK(pixel(image,0,0)==white && pixel(image,image.GetWidth()-1,image.GetHeight()-1)==white);
    }
    finish("native_color_precedence_and_rectangular_corner_flags");

    item->SetSelect(true); item->SetHover(true); item->SetPressed(true,false);
    CHECK(item->Show(false)); drain_queue();
    CHECK(!item->IsShown() && !item->IsPressed() && item->IsSelect());
    CHECK(item->Show(true)); settle();
    auto reset=snapshot(*item,paints,"hide_resets_hover_and_press");
    CHECK(pixel(reset,2,reset.GetHeight()/2)==selected);
    CHECK(rgb(text.GetForegroundColour())==white);
    CHECK(events->empty());
    finish("native_hide_resets_transients_and_retains_selection");

    auto* popup=new DeviceFilterPopupWindow(owner.frame.get());
    popup->Create(); settle();
    CHECK(popup->GetSize()==wxSize(2,2)); CHECK(rows_sizer(*popup).GetItemCount()==0);
    record_layout("empty",*popup,{});
    auto* wide=new DeviceStatusFilterItem(popup,"WWWWWWWWWWWWWWWW"); wide->SetId(3403);
    auto* narrow=new DeviceStatusFilterItem(popup,"I"); narrow->SetId(3404);
    wxWeakRef<wxWindow> wide_lifetime(wide), narrow_lifetime(narrow), popup_lifetime(popup);
    const int wide_width=wide->GetMinSize().x, narrow_width=narrow->GetMinSize().x, row_height=popup->FromDIP(30);
    admit(wide_width>narrow_width && narrow_width>0,"Native popup labels do not distinguish maximum from last row");
    popup->AddItem(wide); popup->AddItem(narrow); popup->Create(); settle();
    CHECK(rows_sizer(*popup).GetItemCount()==2);
    CHECK(popup->GetSize()==wxSize(wide_width+2,2*row_height+2));
    CHECK(wide->GetSize()==wxSize(wide_width,row_height) && narrow->GetSize()==wxSize(wide_width,row_height));
    CHECK(wide->GetPosition()==wxPoint(1,1) && narrow->GetPosition()==wxPoint(1,1+row_height));
    CHECK(wide->GetMinSize().x==wide_width && narrow->GetMinSize().x==narrow_width);
    CHECK(wide->IsShown() && narrow->IsShown());
    record_layout("two_rows",*popup,{wide_width,narrow_width});
    finish("linux_popup_empty_and_maximum_width_layout");

    // Show the real transient first so each row receives an actual hide event.
    popup->Popup(item); admit(until([&]{return popup->IsShownOnScreen();}),"The native transient popup did not map");
    CHECK(popup->GetPosition()==item->ClientToScreen(wxPoint(0,item->GetSize().y+2)));
    wide->SetSelect(true); wide->SetHover(true); wide->SetPressed(true,false);
    popup->ClearItems(); drain_queue();
    CHECK(!wide->IsShown() && !narrow->IsShown()); CHECK(wide_lifetime && narrow_lifetime);
    CHECK(popup->GetChildren().GetCount()==2 && rows_sizer(*popup).GetItemCount()==0);
    CHECK(!wide->IsPressed() && wide->IsSelect());
    popup->Dismiss(); popup->Create(); settle();
    CHECK(popup->GetSize()==wxSize(2,2)); record_layout("cleared",*popup,{});
    popup->AddItem(narrow); popup->Create(); settle();
    CHECK(narrow->IsShown() && !wide->IsShown()); CHECK(rows_sizer(*popup).GetItemCount()==1);
    CHECK(popup->GetSize()==wxSize(narrow_width+2,row_height+2));
    record_layout("readded_one",*popup,{narrow_width});
    popup->AddItem(wide); popup->Create(); settle();
    CHECK(rows_sizer(*popup).GetItemCount()==2 && popup->GetChildren().GetCount()==2);
    CHECK(popup->GetSize()==wxSize(wide_width+2,2*row_height+2));
    CHECK(narrow->GetPosition()==wxPoint(1,1) && wide->GetPosition()==wxPoint(1,1+row_height));
    record_layout("readded_two",*popup,{narrow_width,wide_width});
    popup->Popup(); admit(until([&]{return popup->IsShownOnScreen();}),"Readded native popup did not map");
    popup->Dismiss(); drain_queue();
    CHECK(!popup->IsShown() && rows_sizer(*popup).GetItemCount()==2);
    CHECK(narrow->IsShown() && wide->IsShown());
    popup->Popup(item); admit(until([&]{return popup->IsShownOnScreen();}),"Popup before outside click did not map");
    const wxPoint outside=host->ClientToScreen(wxPoint(520,340));
    admit(!popup->GetScreenRect().Contains(outside),"The chosen real click is not outside the transient");
    admit(input.MouseMove(outside.x,outside.y) && input.MouseClick(),"Native outside-click injection failed");
    admit(until([&]{return !popup->IsShown();}),"The genuine transient did not dismiss after the outside click");
    drain_queue();
    CHECK(rows_sizer(*popup).GetItemCount()==0);
    CHECK(!wide->IsShown() && !narrow->IsShown());
    CHECK(wide_lifetime && narrow_lifetime && popup->GetChildren().GetCount()==2);
    std::puts("NATIVE_DISMISS outside_click=1 hidden=1 layout_items=0 retained_children=2");
    finish("clear_readd_direct_dismiss_and_native_outside_dismiss");

    wxWeakRef<wxWindow> item_lifetime(item), status_lifetime(status), host_lifetime(host);
    popup->Destroy(); CHECK(until([&]{return !popup_lifetime && !wide_lifetime && !narrow_lifetime;}));
    CHECK(item_lifetime && status_lifetime && host_lifetime);
    owner.frame->Destroy(); CHECK(until([&]{return !owner.frame && !item_lifetime && !status_lifetime && !host_lifetime;}));
    std::puts("LIFECYCLE popup_expired=1 rows_expired=2 items_expired=2 host_expired=1 frame_expired=1");
}

int main(int argc,char** argv) {
    int result=0; wxSetAssertHandler(native_assert);
    try {
#if !defined(__WXGTK__) || !defined(NDEBUG)
        throw HarnessFailure("The selected profile requires genuine wxGTK and the release application macro");
#endif
#if wxDEBUG_LEVEL == 0
        throw HarnessFailure("The selected profile requires active genuine wx assertion support");
#endif
        admit(wxMAJOR_VERSION==3 && wxMINOR_VERSION==2 && wxRELEASE_NUMBER==4,"The source-reviewed wx header version differs");
        admit(wxEntryStart(argc,argv),"wxEntryStart failed");
        admit(wxTheApp && wxTheApp->CallOnInit(),"The genuine wx application did not initialize");
        admit(wxTheAssertHandler==native_assert,"The active wx assertion handler differs");
        wxInitAllImageHandlers();
        {
            wxEventLoop loop; wxEventLoopActivator active(&loop);
            std::puts("PROFILE device_filter linux-wxgtk3.2.4-cairo-public-v1 ndebug=1 scale=1");
            suite();
        }
        wxTheApp->OnExit(); wxEntryCleanup(); CHECK(wxTheApp==nullptr);
        finish("native_owner_and_queued_event_cleanup");
        std::printf("PASS device_filter cases=%u assertions=%u\n",cases,assertions);
    } catch (const HarnessFailure& error) {
        std::fprintf(stderr,"HARNESS_ERROR device_filter: %s\n",error.what()); result=3;
    } catch (const std::exception& error) {
        std::fprintf(stderr,"FAIL device_filter: %s\n",error.what()); result=1;
    }
    if (wxTheApp) { wxTheApp->OnExit(); wxEntryCleanup(); }
    return result;
}
