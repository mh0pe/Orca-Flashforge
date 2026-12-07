#include <wx/wx.h>
#include <wx/clipbrd.h>
#include <wx/weakref.h>
#include <wx/versioninfo.h>
#include <cstdio>
#include <cstring>
#include <cstdlib>
#include <memory>
#include <stdexcept>
#include <string>
#include "slic3r/GUI/FlashForge/FFTextCtrl.hpp"
#include "slic3r/GUI/Widgets/Label.hpp"

namespace {
unsigned checks = 0, cases = 0;
const char* current = "startup";
class TestApp : public wxApp {
public:
    bool OnInit() override { SetExitOnFrameDelete(false); return true; }
};
void require(bool ok, const char* why) {
    if (!ok) throw std::runtime_error(std::string(current) + ": " + why);
    ++checks;
}
void begin(const char* name) { current = name; std::printf("CASE_BEGIN %s\n", name); }
void done() { ++cases; std::printf("CASE_PASS %s assertions=%u\n", current, checks); }
void assertion(const wxString& file, int line, const wxString& fn,
               const wxString& condition, const wxString& text) {
    std::fprintf(stderr, "WX_ASSERT %s:%d %s %s %s\n", file.utf8_str().data(), line,
        fn.utf8_str().data(), condition.utf8_str().data(), text.utf8_str().data());
    std::exit(86);
}
void pump() { for (int i=0;i<8;++i) { wxTheApp->Yield(true); wxMilliSleep(10); } }
void paste(Slic3r::GUI::FFTextCtrl& ctrl, wxObject* object=nullptr) {
    wxClipboardTextEvent evt(wxEVT_TEXT_PASTE, ctrl.GetId());
    evt.SetEventObject(object ? object : &ctrl);
    ctrl.GetEventHandler()->ProcessEvent(evt);
}
void clipboard_text(const wxString& text) {
    require(wxTheClipboard->Open(), "native clipboard open");
    require(wxTheClipboard->SetData(new wxTextDataObject(text)), "native clipboard text ownership");
    wxTheClipboard->Close();
}
wxImage capture(wxWindow& control,const char* path) {
    const auto size=control.GetClientSize();
    const auto origin=control.ClientToScreen(wxPoint(0,0));
    require(size.x>0 && size.y>0,"positive native capture extent");
    wxBitmap bitmap(size.x,size.y,24);
    wxMemoryDC destination(bitmap);
    wxScreenDC screen;
    require(destination.Blit(0,0,size.x,size.y,&screen,origin.x,origin.y),"genuine screen blit");
    destination.SelectObject(wxNullBitmap);
    wxImage image=bitmap.ConvertToImage();
    require(image.IsOk(),"native captured image");
    require(image.SaveFile(path,wxBITMAP_TYPE_PNG),"native PNG saved");
    return image;
}
bool different(const wxImage& a,const wxImage& b) {
    require(a.GetSize()==b.GetSize(),"comparison has exact same extent");
    const auto bytes=static_cast<std::size_t>(a.GetWidth())*a.GetHeight()*3;
    return std::memcmp(a.GetData(),b.GetData(),bytes)!=0;
}
}
wxIMPLEMENT_APP_NO_MAIN(TestApp);

int main(int argc, char** argv) {
    std::setvbuf(stdout,nullptr,_IONBF,0);
    std::setvbuf(stderr,nullptr,_IONBF,0);
    try {
        wxSetAssertHandler(assertion);
        require(wxEntryStart(argc,argv), "real wx startup");
        require(wxTheApp->CallOnInit(), "real app initialization");
        wxInitAllImageHandlers();
        require(wxTheAssertHandler==assertion, "assertion handler active");
        require(wxPlatformInfo::Get().GetPortIdName().Contains("MSW"), "genuine wxMSW port");
        std::printf("NATIVE_ENV compiled_wx=%s loaded_wx=%s port=%s wx_debug_level=%d\n",
            wxString(wxVERSION_STRING).utf8_str().data(),wxGetLibraryVersionInfo().GetVersionString().utf8_str().data(),
            wxPlatformInfo::Get().GetPortIdName().utf8_str().data(), wxDEBUG_LEVEL);
        // Public support globals use real wx fonts. The unused original font
        // resource loader and application logging are not replaced or executed.
        Label::Body_14 = wxSystemSettings::GetFont(wxSYS_DEFAULT_GUI_FONT);
        Label::Body_10 = Label::Body_14;
        Label::Body_10.SetPointSize(10);
        require(Label::Body_14.IsOk() && Label::Body_10.IsOk(), "native fonts initialized");
        {
            std::unique_ptr<wxFrame> frame(new wxFrame(nullptr,wxID_ANY,"Original FFTextCtrl MSW",wxDefaultPosition,wxSize(520,340)));
            auto* panel=new wxPanel(frame.get());
            panel->SetBackgroundColour(*wxWHITE);
            auto* focus_target=new wxButton(panel,wxID_ANY,"Focus guard",wxPoint(350,20));
            begin("constructor_and_public_limit");
            auto* ctrl=new Slic3r::GUI::FFTextCtrl(panel,"",wxSize(320,160),wxBORDER_NONE|wxTE_MULTILINE,"empty hint");
            // No event pump or text operation precedes limit initialization.
            ctrl->SetMaxLength(5);
            require(ctrl->GetParent()==panel,"native parent retained");
            require(ctrl->GetHandle()!=nullptr,"native HWND exists");
            require(ctrl->GetChildren().size()==1,"one original native child");
            auto* count=dynamic_cast<Label*>(ctrl->GetChildren().front());
            require(count!=nullptr,"original Label class");
            require(count->GetLabel()=="0/5","public limit updates label");
            ctrl->SetSize(wxRect(20,20,320,160));
            done();

            begin("edits_and_rollback");
            ctrl->SetValue("abc");
            require(ctrl->GetValue()=="abc","ordinary edit accepted");
            require(count->GetLabel()=="3/5","ordinary edit counter");
            ctrl->SetValue("abcdef");
            require(ctrl->GetValue()=="abc","oversized edit restores old value");
            require(ctrl->GetInsertionPoint()==3,"rollback caret at end");
            require(count->GetLabel()=="3/5","rollback preserves previous counter");
            done();

            begin("silent_change_history_and_lower_limit");
            ctrl->ChangeValue("stale");
            require(count->GetLabel()=="3/5","ChangeValue does not update custom counter");
            ctrl->SetValue("abcdef");
            require(ctrl->GetValue()=="abc","silent value does not replace saved edit history");
            ctrl->SetValue("abcde");
            ctrl->SetMaxLength(3);
            require(ctrl->GetValue()=="abcde","lowering limit does not truncate current text");
            require(count->GetLabel()=="5/3","lowered limit reports oversized existing text");
            ctrl->SetValue("abcdef");
            require(ctrl->GetValue()=="abc","rollback trims saved history to new limit");
            require(count->GetLabel()=="5/3","rollback early return retains old label");
            ctrl->SetValue("ab");
            require(count->GetLabel()=="2/3","next accepted edit refreshes label");
            done();

            begin("unicode_counter_units");
            ctrl->SetMaxLength(12);
            ctrl->SetValue(wxString::FromUTF8("\xc3\xa9\xe4\xb8\xad"));
            require(ctrl->GetValue().Length()==2,"two BMP characters");
            require(count->GetLabel()=="2/12","text event reports two BMP units");
            ctrl->SetValue(wxString::FromUTF8("\xc3\xa9\xe4\xb8\xad!"));
            require(count->GetLabel()=="3/12","text event reports wx string units");
            done();

            begin("foreign_text_event");
            wxCommandEvent foreign(wxEVT_TEXT,ctrl->GetId());
            foreign.SetEventObject(panel);
            ctrl->GetEventHandler()->ProcessEvent(foreign);
            require(ctrl->GetValue()==wxString::FromUTF8("\xc3\xa9\xe4\xb8\xad!"),"foreign event preserves value");
            require(count->GetLabel()=="3/12","foreign event preserves counter");
            done();

            begin("real_clipboard_capacity_and_insertion");
            ctrl->SetValue("ab"); ctrl->SetMaxLength(5); ctrl->SetInsertionPoint(1);
            clipboard_text("WXYZ");
            paste(*ctrl);
            require(ctrl->GetValue()=="aWXYb","paste trims actual clipboard text to spare capacity");
            require(ctrl->GetInsertionPoint()==4,"paste caret follows inserted prefix");
            require(count->GetLabel()=="5/5","paste-generated text event updates counter");
            clipboard_text("more");paste(*ctrl);
            require(ctrl->GetValue()=="aWXYb","full control admits no further paste");
            done();

            begin("paste_foreign_and_nontext_clipboard");
            paste(*ctrl,panel);
            require(ctrl->GetValue()=="aWXYb","foreign paste ignored");
            require(wxTheClipboard->Open(),"native nontext clipboard open");
            require(wxTheClipboard->SetData(new wxBitmapDataObject(wxBitmap(2,2))),"native bitmap clipboard ownership");
            wxTheClipboard->Close();paste(*ctrl);
            require(ctrl->GetValue()=="aWXYb","nontext clipboard leaves value intact");
            done();

            begin("native_empty_and_nonempty_paint");
            unsigned paints=0;
            ctrl->Bind(wxEVT_PAINT,[&](wxPaintEvent& evt){++paints;evt.Skip();});
            frame->Show();pump();focus_target->SetFocus();pump();
            require(!ctrl->HasFocus(),"caret excluded by genuine focus transfer");
            ctrl->SetValue("");ctrl->SetTextHint("");
            ctrl->SetSize(wxRect(20,20,90,160));ctrl->Refresh();ctrl->Update();pump();
            require(ctrl->IsShownOnScreen(),"native control shown");
            require(paints>0,"actual native paint dispatched");
            wxImage blank=capture(*ctrl,"hint_empty.png");
            ctrl->SetTextHint("A hint with several words across a narrow field.");
            ctrl->Refresh();ctrl->Update();pump();
            wxImage words=capture(*ctrl,"hint_words.png");
            require(different(blank,words),"nonempty hint changes native raster");
            unsigned before=paints;
            ctrl->SetTextHint("");ctrl->Refresh();ctrl->Update();pump();
            require(paints>before,"empty hint receives native paint");
            wxImage erased=capture(*ctrl,"hint_erased.png");
            require(!different(blank,erased),"empty hint restores exact blank raster");
            ctrl->SetValue("text");before=paints;ctrl->Refresh();ctrl->Update();pump();
            require(paints>before,"nonempty value receives native paint");
            require(ctrl->GetValue()=="text","paint preserves text");
            done();

            begin("native_owner_cleanup");
            wxWeakRef<wxWindow> weak_ctrl(ctrl),weak_label(count);
            frame.reset();
            require(!weak_ctrl && !weak_label,"owner destruction releases original controls");
            done();
        }
        wxTheApp->OnExit();wxEntryCleanup();
        std::printf("COMPLETE cases=%u assertions=%u source_unmodified=1\n",cases,checks);
        return 0;
    } catch(const std::exception& err) {
        std::fprintf(stderr,"FAIL %s completed_cases=%u assertions=%u\n",err.what(),cases,checks);
        return 1;
    }
}
