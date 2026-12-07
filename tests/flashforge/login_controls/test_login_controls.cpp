#include "fixture.hpp"
#include <chrono>
#include <cstdio>
#include <cstdlib>
#include <functional>
#include <set>
#include <wx/app.h>
#include <wx/evtloop.h>
#include <wx/image.h>
#include <wx/log.h>
#include <wx/valtext.h>
#include <wx/weakref.h>

using namespace login_fixture;
using namespace Slic3r::GUI;

namespace login_fixture {
unsigned cases=0, assertions=0;
void require(bool condition, const char* expression, int line) {
    ++assertions;
    if (!condition) throw std::runtime_error(std::to_string(line) + ": " + expression);
}
}

class LoginTestApp : public wxApp {
public:
    bool OnInit() override { SetExitOnFrameDelete(false); return true; }
};
wxIMPLEMENT_APP_NO_MAIN(LoginTestApp);

static void native_assert(const wxString& file,int line,const wxString& function,
                          const wxString& condition,const wxString& message) {
    std::fprintf(stderr,"WX_ASSERT: %s:%d %s %s %s\n",file.utf8_str().data(),line,
                 function.utf8_str().data(),condition.utf8_str().data(),message.utf8_str().data());
    std::fflush(stderr);
    std::exit(3); // Framework failures must never count as semantic mutation kills.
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

static std::vector<wxWindow*> children(wxWindow& window) {
    std::vector<wxWindow*> result;
    for (auto node=window.GetChildren().GetFirst();node;node=node->GetNext()) result.push_back(node->GetData());
    return result;
}
struct Parts {
    wxPanel* page=nullptr;
    wxTextCtrl* text=nullptr;
    wxTextCtrl* plain=nullptr;
    wxStaticBitmap* logo=nullptr;
    wxStaticBitmap* eye=nullptr;
};
static Parts inspect(wxWindow& control,bool password) {
    Parts result;
    auto direct=children(control); CHECK(direct.size()==1);
    result.page=dynamic_cast<wxPanel*>(direct[0]); CHECK(result.page!=nullptr);
    auto inner=children(*result.page); CHECK(inner.size()==(password ? 4u : 2u));
    for (auto* child:inner) {
        if (auto* text=dynamic_cast<wxTextCtrl*>(child)) {
            if (!password || (text->GetWindowStyleFlag() & wxTE_PASSWORD)) {
                CHECK(result.text==nullptr); result.text=text;
            } else { CHECK(result.plain==nullptr); result.plain=text; }
        } else if (auto* bitmap=dynamic_cast<wxStaticBitmap*>(child)) {
            CHECK(bitmap->GetBitmap().IsOk());
            if (bitmap->GetBitmap().GetWidth()==18) { CHECK(result.logo==nullptr); result.logo=bitmap; }
            else { CHECK(result.eye==nullptr); result.eye=bitmap; }
        } else { CHECK(false); }
    }
    CHECK(result.text!=nullptr && result.logo!=nullptr);
    CHECK((result.plain!=nullptr)==password && (result.eye!=nullptr)==password);
    return result;
}
static std::array<unsigned char,3> bitmap_color(wxStaticBitmap& widget) {
    wxBitmap bitmap=widget.GetBitmap(); CHECK(bitmap.IsOk());
    wxImage image=bitmap.ConvertToImage(); CHECK(image.IsOk() && image.GetWidth()>0 && image.GetHeight()>0);
    return {image.GetRed(0,0),image.GetGreen(0,0),image.GetBlue(0,0)};
}
static std::shared_ptr<unsigned> watch_paint(wxWindow& control) {
    auto count=std::make_shared<unsigned>(0);
    control.Bind(wxEVT_PAINT,[count](wxPaintEvent& event){++*count;event.Skip();});
    return count;
}
static void paint(wxWindow& control,const std::shared_ptr<unsigned>& count) {
    const unsigned before=*count;
    control.Refresh(); control.Update();
    CHECK(until([&]{return *count>before;}));
}
static void click(wxStaticBitmap& eye) {
    wxMouseEvent event(wxEVT_LEFT_UP);
    event.SetEventObject(&eye); event.SetId(eye.GetId());
    event.SetPosition(wxPoint(eye.GetClientSize().x/2,eye.GetClientSize().y/2));
    CHECK(eye.GetEventHandler()->ProcessEvent(event));
    CHECK(!event.GetSkipped());
}
struct FrameOwner {
    wxWeakRef<wxFrame> frame;
    FrameOwner():frame(new wxFrame(nullptr,wxID_ANY,"Original login control characterization",wxPoint(0,0),wxSize(900,600))) {
        frame->SetClientSize(900,600); wxTheApp->SetTopWindow(frame.get());
    }
    ~FrameOwner() {
        if (frame) { frame->Destroy(); pump(); }
    }
};

static void suite() {
    FrameOwner owner;
    wxTextValidator supplied_validator(wxFILTER_DIGITS);
    auto* username_ptr=new UserNameCtrl(owner.frame.get(),1001,wxString::FromUTF8(u8"ignored-user-猫"),
        wxPoint(30,30),wxSize(410,70),wxTE_READONLY,supplied_validator,"supplied-username-name");
    auto* password_ptr=new PasswordCtrl(owner.frame.get(),1002,wxString::FromUTF8(u8"ignored-pass-🔒"),
        wxPoint(30,150),wxSize(410,70),wxTE_READONLY,supplied_validator,"supplied-password-name");
    auto* verify_ptr=new VerifyCodeCtrl(owner.frame.get(),1003,wxString::FromUTF8(u8"ignored-code-四"),
        wxPoint(30,270),wxSize(300,70),wxTE_READONLY,supplied_validator,"supplied-code-name");
    auto& username=*username_ptr; auto& password=*password_ptr; auto& verify=*verify_ptr;
    auto username_parts=inspect(username,false), password_parts=inspect(password,true), verify_parts=inspect(verify,false);
    auto username_paint=watch_paint(username), password_paint=watch_paint(password), verify_paint=watch_paint(verify);
    CHECK(username.GetValue().empty());
    CHECK(password.GetValue().empty());
    CHECK(verify.GetValue().empty());
    CHECK(username.GetId()==1001 && password.GetId()==1002 && verify.GetId()==1003);
    CHECK(username.GetName()!=wxString("supplied-username-name") && password.GetName()!=wxString("supplied-password-name") && verify.GetName()!=wxString("supplied-code-name"));
    CHECK(dynamic_cast<wxTextValidator*>(username.GetValidator())==nullptr);
    CHECK(dynamic_cast<wxTextValidator*>(password.GetValidator())==nullptr);
    CHECK(dynamic_cast<wxTextValidator*>(verify.GetValidator())==nullptr);
    CHECK(username_parts.text->IsEditable() && password_parts.text->IsEditable() && verify_parts.text->IsEditable());
    CHECK(username_parts.text->GetHint()==wxGetTranslation("Phone Number"));
    CHECK(password_parts.text->GetHint()==wxGetTranslation("Password") && password_parts.plain->GetHint()==wxGetTranslation("Password"));
    CHECK(verify_parts.text->GetHint()==wxGetTranslation("Code"));
    CHECK((password_parts.text->GetWindowStyleFlag() & wxTE_PASSWORD)!=0);
    CHECK((password_parts.plain->GetWindowStyleFlag() & wxTE_PASSWORD)==0);
    CHECK((password_parts.text->GetWindowStyleFlag() & wxTE_PROCESS_ENTER)!=0 && (password_parts.plain->GetWindowStyleFlag() & wxTE_PROCESS_ENTER)!=0);
    CHECK(password_parts.text->IsShown() && !password_parts.plain->IsShown());
    CHECK(icon_calls.size()==5);
    CHECK(icon_calls[0].name=="login-usr" && icon_calls[0].window==&username && icon_calls[0].pixels==18);
    CHECK(icon_calls[1].name=="login-lock" && icon_calls[1].window==&password && icon_calls[1].pixels==18);
    CHECK(icon_calls[2].name=="login-eye-off" && icon_calls[2].window==&password && icon_calls[2].pixels==10);
    CHECK(icon_calls[3].name=="login-eye-on" && icon_calls[3].window==&password && icon_calls[3].pixels==10);
    CHECK(icon_calls[4].name=="login-verify" && icon_calls[4].window==&verify && icon_calls[4].pixels==18);
    for (const auto& call:icon_calls) CHECK(!call.grayscale && call.new_color.empty() && !call.menu_bitmap && !call.resize && !call.bitmap2 && call.array_new_color.empty());
    CHECK(bitmap_color(*username_parts.logo)==icon_color("login-usr"));
    CHECK(bitmap_color(*password_parts.logo)==icon_color("login-lock"));
    CHECK(bitmap_color(*verify_parts.logo)==icon_color("login-verify"));
    CHECK(bitmap_color(*password_parts.eye)==icon_color("login-eye-off"));
    finish("constructors_ignore_supplied_text_style_validator_name_and_request_exact_real_icons");

    owner.frame->Show();
    CHECK(until([&]{return username.IsShownOnScreen() && password.IsShownOnScreen() && verify.IsShownOnScreen() && *username_paint && *password_paint && *verify_paint;}));
    paint(username,username_paint); paint(password,password_paint); paint(verify,verify_paint);
    CHECK(username_parts.page->GetPosition()==wxPoint(10,(username.GetSize().y-18)/2));
    CHECK(password_parts.page->GetPosition()==wxPoint(10,(password.GetSize().y-18)/2));
    CHECK(verify_parts.page->GetPosition()==wxPoint(10,(verify.GetSize().y-18)/2));
    CHECK(username.GetMinSize()==wxSize(username.FromDIP(276),username.FromDIP(42)));
    CHECK(password.GetMinSize()==wxSize(password.FromDIP(276),password.FromDIP(42)));
    CHECK(verify.GetMinSize()==wxSize(verify.FromDIP(170),verify.FromDIP(42)));
    CHECK(username_parts.text->GetMinSize()==wxSize(username.FromDIP(200),username.FromDIP(20)));
    CHECK(password_parts.text->GetMinSize()==wxSize(password.FromDIP(200),password.FromDIP(20)));
    CHECK(verify_parts.text->GetMinSize()==wxSize(verify.FromDIP(110),verify.FromDIP(20)));
    finish("native_frame_and_bound_paint_handlers_position_real_child_panels");

    username.SetTextHint(1); CHECK(username_parts.text->GetHint()==wxGetTranslation("Phone Number / email"));
    username.SetTextHint(2); CHECK(username_parts.text->GetHint()==wxGetTranslation("Email"));
    username.SetTextHint(-1); CHECK(username_parts.text->GetHint()==wxGetTranslation("Email"));
    username.SetTextHint(3); CHECK(username_parts.text->GetHint()==wxGetTranslation("Email"));
    username.SetTextHint(0); CHECK(username_parts.text->GetHint()==wxGetTranslation("Phone Number"));
    const wxString user_value=wxString::FromUTF8(u8"用户+é@example.test 🖨");
    username_parts.text->SetValue(user_value); CHECK(username.GetValue()==user_value);
    username.ClearTxt(); CHECK(username.GetValue().empty() && username_parts.text->GetValue().empty());
    username.ClearTxt(); CHECK(username.GetValue().empty());
    const wxString code_value=wxString::FromUTF8(u8"四٢3-é🔑");
    verify_parts.text->SetValue(code_value); CHECK(verify.GetValue()==code_value);
    verify.ClearTxt(); CHECK(verify.GetValue().empty() && verify_parts.text->GetValue().empty());
    verify.ClearTxt(); CHECK(verify.GetValue().empty());
    finish("username_hint_modes_and_unicode_username_code_roundtrips_and_clear");

    settle(); unsigned before=*username_paint; username.SetRadius(14);
    CHECK(until([&]{return *username_paint>before;}));
    settle(); before=*password_paint; password.SetRadius(0);
    CHECK(until([&]{return *password_paint>before;}));
    settle(); before=*verify_paint; verify.SetRadius(17);
    CHECK(until([&]{return *verify_paint>before;}));
    username.SetSize(430,90); password.SetSize(430,90); verify.SetSize(320,90);
    paint(username,username_paint); paint(password,password_paint); paint(verify,verify_paint);
    CHECK(username_parts.page->GetPosition()==wxPoint(10,(username.GetSize().y-18)/2));
    CHECK(password_parts.page->GetPosition()==wxPoint(10,(password.GetSize().y-18)/2));
    CHECK(verify_parts.page->GetPosition()==wxPoint(10,(verify.GetSize().y-18)/2));
    finish("radius_setters_request_real_redraw_and_resize_repositions_children");

    const wxPoint original_eye_position=password_parts.eye->GetPosition();
    password.RefreshEyePicPosition();
    CHECK(password_parts.eye->GetPosition()==original_eye_position && password_parts.eye->IsShown());
    const wxString masked_value=wxString::FromUTF8(u8"Mäsked-猫-🔒-é");
    password_parts.text->SetValue(masked_value); CHECK(password.GetValue()==masked_value);
    const wxPoint masked_position=password_parts.text->GetPosition();
    const wxSize masked_size=password_parts.text->GetSize();
    click(*password_parts.eye);
    CHECK(!password_parts.text->IsShown() && password_parts.plain->IsShown());
    CHECK(password_parts.plain->GetPosition()==masked_position && password_parts.plain->GetSize()==masked_size);
    CHECK(password_parts.plain->GetValue()==masked_value && password.GetValue()==masked_value);
    CHECK(bitmap_color(*password_parts.eye)==icon_color("login-eye-on"));
    finish("real_eye_release_handler_reveals_and_copies_masked_unicode_value");

    // wxSizer naturally relocates the eye when its masked text item is hidden.
    // The target's public repair method and its real paint handler restore it.
    password_parts.page->Layout();
    CHECK(password_parts.eye->GetPosition()!=original_eye_position);
    password.RefreshEyePicPosition();
    CHECK(password_parts.eye->GetPosition()==original_eye_position && password_parts.eye->IsShown());
    password_parts.page->Layout(); CHECK(password_parts.eye->GetPosition()!=original_eye_position);
    paint(password,password_paint);
    CHECK(password_parts.eye->GetPosition()==original_eye_position && password_parts.eye->IsShown());
    const wxString plain_value=wxString::FromUTF8(u8"Plain-改-🔓-ß");
    password_parts.plain->SetValue(plain_value);
    CHECK(password_parts.text->GetValue()==masked_value);
    CHECK(password.GetValue()==plain_value);
    click(*password_parts.eye);
    CHECK(password_parts.text->IsShown() && !password_parts.plain->IsShown());
    CHECK(password_parts.text->GetValue()==plain_value && password.GetValue()==plain_value);
    CHECK(bitmap_color(*password_parts.eye)==icon_color("login-eye-off"));
    finish("plain_eye_layout_repair_and_reverse_unicode_synchronization");

    click(*password_parts.eye);
    const wxString retained_plain=wxString::FromUTF8(u8"retain-hidden-秘密");
    password_parts.plain->SetValue(retained_plain);
    CHECK(password.GetValue()==retained_plain && !password_parts.text->GetValue().empty());
    password.ShowEncrypt();
    CHECK(password.GetValue().empty());
    CHECK(password_parts.text->GetValue().empty() && password_parts.text->IsShown() && !password_parts.plain->IsShown());
    CHECK(password_parts.plain->GetValue()==retained_plain);
    CHECK(bitmap_color(*password_parts.eye)==icon_color("login-eye-off"));
    click(*password_parts.eye);
    CHECK(password.GetValue().empty() && password_parts.plain->GetValue().empty());
    click(*password_parts.eye); password_parts.text->SetValue(masked_value); password.ShowEncrypt();
    CHECK(password.GetValue().empty() && password_parts.text->IsShown() && !password_parts.plain->IsShown());
    finish("show_encrypt_clears_masked_value_retains_hidden_plain_then_next_reveal_clears_it");

    password_parts.text->SetValue(masked_value); click(*password_parts.eye);
    password_parts.plain->SetValue(plain_value); password.ClearTxt();
    CHECK(password_parts.text->GetValue().empty() && password_parts.plain->GetValue().empty());
    CHECK(password.GetValue().empty() && password_parts.plain->IsShown() && !password_parts.text->IsShown());
    password_parts.plain->SetValue(plain_value); click(*password_parts.eye); password.ClearTxt();
    CHECK(password_parts.text->GetValue().empty() && password_parts.plain->GetValue().empty());
    CHECK(password.GetValue().empty() && password_parts.text->IsShown() && !password_parts.plain->IsShown());
    password.ClearTxt(); CHECK(password.GetValue().empty());
    CHECK(icon_calls.size()==5); // Mode changes reuse the original real bitmaps.
    finish("clear_txt_clears_both_actual_controls_in_each_mode_without_reloading_icons");

    std::vector<wxWindow*> windows{owner.frame.get(),&username,&password,&verify,
        username_parts.page,password_parts.page,verify_parts.page,username_parts.text,password_parts.text,
        password_parts.plain,verify_parts.text,username_parts.logo,password_parts.logo,verify_parts.logo,password_parts.eye};
    std::vector<wxWeakRef<wxWindow>> weak;
    auto destroyed=std::make_shared<std::set<wxWindow*>>();
    for (auto* window:windows) {
        weak.emplace_back(window);
        window->Bind(wxEVT_DESTROY,[destroyed,window](wxWindowDestroyEvent& event){
            if (event.GetEventObject()==window) destroyed->insert(window);
            event.Skip();
        });
    }
    username.Refresh(); password.Refresh(); verify.Refresh();
    owner.frame->Destroy();
    CHECK(until([&]{for (const auto& item:weak) if (item) return false; return true;}));
    CHECK(destroyed->size()==windows.size());
    CHECK(!owner.frame);
    finish("real_parent_destruction_releases_controls_native_children_and_queued_paints");
}

int main(int argc,char** argv) {
    wxSetAssertHandler(native_assert);
    if (!wxEntryStart(argc,argv)) { std::fprintf(stderr,"FAIL login_controls: wxEntryStart failed\n"); return 2; }
    wxLog::SetActiveTarget(new wxLogStderr);
    if (!wxTheApp->CallOnInit()) { wxEntryCleanup(); return 2; }
    int result=0;
    {
        wxEventLoop loop; wxEventLoopActivator active(&loop);
        try {
            const wxSize display_size=wxGetDisplaySize();
            const char* display=std::getenv("DISPLAY");
            std::printf("NATIVE_ENV wx=%s display=%s screen=%dx%d depth=%d\n",wxString(wxVERSION_STRING).utf8_str().data(),
                        display ? display : "",display_size.x,display_size.y,wxDisplayDepth());
            CHECK(display_size.x>=900 && display_size.y>=600 && wxDisplayDepth()==24);
            suite(); pump();
            std::printf("PASS login_controls cases=%u assertions=%u\n",cases,assertions);
        } catch (const std::exception& error) {
            std::fprintf(stderr,"FAIL login_controls: %s\n",error.what()); result=1;
        }
    }
    wxTheApp->OnExit(); wxEntryCleanup(); return result;
}
