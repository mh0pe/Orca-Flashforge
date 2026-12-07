// Characterize the original FFUtils TU using real wx/GTK and real libcurl.
// No application singleton, web view, target method or network API is replaced.
#include <array>
#include <chrono>
#include <cerrno>
#include <clocale>
#include <condition_variable>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <exception>
#include <filesystem>
#include <fstream>
#include <functional>
#include <map>
#include <mutex>
#include <stdexcept>
#include <string>
#include <thread>
#include <unordered_map>
#include <vector>
#include <arpa/inet.h>
#include <netinet/in.h>
#include <poll.h>
#include <sys/socket.h>
#include <unistd.h>
#include <curl/curl.h>
#include <wx/wx.h>
#include <wx/dcmemory.h>
#include <wx/weakref.h>
#include "slic3r/GUI/FFUtils.hpp"

using Slic3r::GUI::FFPrinterPreset;
using Slic3r::GUI::FFUtils;
namespace fs = std::filesystem;

namespace {
unsigned cases=0;
unsigned long long assertions=0;
unsigned long long completed_assertions=0;
struct AssertionFailure : std::runtime_error { using std::runtime_error::runtime_error; };
void require(bool condition,const char* expression,int line) {
    ++assertions;
    if (!condition) throw AssertionFailure(std::to_string(line)+": "+expression);
}
#define CHECK(expression) require(bool(expression),#expression,__LINE__)
void admit(bool condition,const char* message) {
    if (!condition) throw std::runtime_error(std::string("admission: ")+message);
}
void finish(const char* name) {
    ++cases;
    std::printf("CASE %s\n",name);
    std::printf("CASE_ASSERTIONS %s count=%llu total=%llu\n",name,assertions-completed_assertions,assertions);
    completed_assertions=assertions;
    std::fflush(stdout);
}
void pump() {
    wxTheApp->Yield(true);
    wxTheApp->ProcessPendingEvents();
    wxTheApp->ProcessIdle();
}
void save(const fs::path& path,const std::string& bytes) {
    std::ofstream stream(path,std::ios::binary);
    if (!stream || !stream.write(bytes.data(),static_cast<std::streamsize>(bytes.size())))
        throw std::runtime_error("cannot retain loopback transcript: "+path.string());
}

// This is an actual IPv4 server. Its only bind address is 127.0.0.1, it accepts
// one real connection, and it retains request and response bytes separately.
class LoopbackServer {
public:
    enum class Mode { response, close_without_headers, await_client_timeout };
    LoopbackServer(const fs::path& folder,const std::string& name,std::string response,
                   Mode mode=Mode::response)
        : folder_(folder),name_(name),response_(std::move(response)),mode_(mode) {
        listener_=::socket(AF_INET,SOCK_STREAM,0);
        if (listener_<0) throw std::runtime_error("loopback socket failed");
        sockaddr_in address{};
        address.sin_family=AF_INET;
        address.sin_addr.s_addr=htonl(INADDR_LOOPBACK);
        if (::bind(listener_,reinterpret_cast<sockaddr*>(&address),sizeof(address))!=0 ||
            ::listen(listener_,1)!=0) {
            ::close(listener_); listener_=-1;
            throw std::runtime_error("loopback bind/listen failed");
        }
        socklen_t size=sizeof(address);
        if (::getsockname(listener_,reinterpret_cast<sockaddr*>(&address),&size)!=0) {
            ::close(listener_); listener_=-1;
            throw std::runtime_error("loopback getsockname failed");
        }
        port_=ntohs(address.sin_port);
        worker_=std::thread([this] { serve(); });
    }
    LoopbackServer(const LoopbackServer&)=delete;
    LoopbackServer& operator=(const LoopbackServer&)=delete;
    ~LoopbackServer() {
        stop();
        if (worker_.joinable()) worker_.join();
        if (listener_>=0) ::close(listener_);
    }
    std::string url() const { return "http://127.0.0.1:"+std::to_string(port_)+"/fixture"; }
    void complete() {
        stop();
        if (worker_.joinable()) worker_.join();
        save(folder_/(name_+".request.txt"),request_);
        save(folder_/(name_+".response-configured.txt"),response_);
        save(folder_/(name_+".response-written.txt"),written_);
        if (error_) std::rethrow_exception(error_);
        admit(request_.find("\r\n\r\n")!=std::string::npos,"server received a complete HTTP request");
    }
    const std::string& request() const { return request_; }
private:
    void stop() {
        { std::lock_guard<std::mutex> lock(mutex_); stopped_=true; }
        condition_.notify_all();
    }
    void serve() noexcept {
        int client=-1;
        try {
            pollfd incoming{listener_,POLLIN,0};
            if (::poll(&incoming,1,5000)!=1 || !(incoming.revents&POLLIN))
                throw std::runtime_error("loopback accept deadline");
            client=::accept(listener_,nullptr,nullptr);
            if (client<0) throw std::runtime_error("loopback accept failed");
            while (request_.find("\r\n\r\n")==std::string::npos && request_.size()<16384) {
                pollfd readable{client,POLLIN,0};
                if (::poll(&readable,1,5000)!=1 || !(readable.revents&POLLIN))
                    throw std::runtime_error("loopback request deadline");
                char buffer[2048];
                const auto count=::recv(client,buffer,sizeof(buffer),0);
                if (count<=0) throw std::runtime_error("incomplete loopback request");
                request_.append(buffer,static_cast<std::size_t>(count));
            }
            if (request_.find("\r\n\r\n")==std::string::npos)
                throw std::runtime_error("oversized loopback request");
            if (mode_==Mode::await_client_timeout) {
                std::unique_lock<std::mutex> lock(mutex_);
                condition_.wait_for(lock,std::chrono::seconds(5),[this] { return stopped_; });
            } else if (mode_==Mode::response) {
                while (written_.size()<response_.size()) {
                    const auto count=::send(client,response_.data()+written_.size(),response_.size()-written_.size(),MSG_NOSIGNAL);
                    if (count<=0) {
                        if ((errno==EPIPE || errno==ECONNRESET) && written_.find("\r\n\r\n")!=std::string::npos) break;
                        throw std::runtime_error("loopback response write failed");
                    }
                    written_.append(response_,written_.size(),static_cast<std::size_t>(count));
                }
            }
        } catch (...) { error_=std::current_exception(); }
        if (client>=0) { ::shutdown(client,SHUT_RDWR); ::close(client); }
    }
    fs::path folder_;
    std::string name_,response_,request_,written_;
    Mode mode_;
    int listener_=-1;
    unsigned port_=0;
    std::thread worker_;
    std::mutex mutex_;
    std::condition_variable condition_;
    bool stopped_=false;
    std::exception_ptr error_;
};

class RefusedPort {
public:
    RefusedPort() {
        fd_=::socket(AF_INET,SOCK_STREAM,0);
        if (fd_<0) throw std::runtime_error("refused-port socket failed");
        sockaddr_in address{};
        address.sin_family=AF_INET;
        address.sin_addr.s_addr=htonl(INADDR_LOOPBACK);
        socklen_t size=sizeof(address);
        if (::bind(fd_,reinterpret_cast<sockaddr*>(&address),sizeof(address))!=0 ||
            ::getsockname(fd_,reinterpret_cast<sockaddr*>(&address),&size)!=0) {
            ::close(fd_); fd_=-1;
            throw std::runtime_error("refused-port reservation failed");
        }
        port_=ntohs(address.sin_port);
        // Retain the bound socket without listen(), so no unrelated listener can
        // race to occupy the selected port before the actual curl request.
    }
    ~RefusedPort() { if (fd_>=0) ::close(fd_); }
    std::string url() const { return "http://127.0.0.1:"+std::to_string(port_)+"/refused"; }
private:
    int fd_=-1;
    unsigned port_=0;
};

struct FrameOwner {
    wxWeakRef<wxFrame> frame;
    FrameOwner():frame(new wxFrame(nullptr,wxID_ANY,"Original FFUtils characterization",wxPoint(30,30),wxSize(400,200))) {
        wxTheApp->SetTopWindow(frame.get());
        frame->SetFont(wxFont(wxFontInfo(12).Family(wxFONTFAMILY_TELETYPE)));
        frame->Show();
        for (unsigned n=0;n<12;++n) { pump(); wxMilliSleep(5); }
        admit(frame->IsShownOnScreen(),"real wxFrame is shown on the supplied X11 display");
    }
    ~FrameOwner() { if (frame) { frame->Destroy(); pump(); } }
};

void business_cases() {
    {
        FFPrinterPreset empty;
        CHECK(empty.bmp_file_name.empty() && empty.name.empty() && empty.model_id.empty());
        const std::string binary("id\0tail",7);
        FFPrinterPreset named("image",u8"打印机",binary);
        CHECK(named.bmp_file_name=="image");
        CHECK(named.name==u8"打印机");
        CHECK(named.model_id==binary);
        finish("preset_constructors");
    }
    struct Preset { unsigned short pid; const char* bitmap; const char* name; const char* model; };
    const std::array<Preset,8> presets{{
        {0x23,"adventurer_5m","Adventurer 5M","Flashforge-Adventurer-5M"},
        {0x24,"adventurer_5m_pro","Adventurer 5M Pro","Flashforge-Adventurer-5M-Pro"},
        {0x25,"guider4","Flashforge Guider 4","Flashforge-Guider4"},
        {0x26,"ad5x","Flashforge AD5X","Flashforge-AD5X"},
        {0x27,"guider4_pro","Flashforge Guider4 Pro","Flashforge-Guider4-Pro"},
        {0x28,"guider_3_ultra","Guider 3 Ultra","Flashforge-U1"},
        {0xBB,"adventurer_a5","Adventurer A5","Flashforge-Adventurer-A5"},
        {0x1F,"guider_3_ultra","Guider 3 Ultra","Flashforge-Guider-3-Ultra"}
    }};
    CHECK(FFUtils::printer_preset_map.size()==presets.size());
    for (const auto& item:presets) {
        CHECK(FFUtils::getBitmapFileName(item.pid)==wxString::FromUTF8(item.bitmap));
        CHECK(FFUtils::getPrinterName(item.pid)==item.name);
        CHECK(FFUtils::getPrinterModelId(item.pid)==item.model);
    }
    for (unsigned short pid:std::array<unsigned short,5>{{0,1,0x22,0x29,0xFFFF}}) {
        CHECK(FFUtils::getBitmapFileName(pid).empty());
        CHECK(FFUtils::getPrinterName(pid).empty());
        CHECK(FFUtils::getPrinterModelId(pid).empty());
    }
    CHECK(FFUtils::printer_preset_map.size()==presets.size());
    finish("printer_catalog");
    // One exhaustive finite-domain case, not 65,536 separate test cases.
    for (unsigned raw=0;raw<=65535;++raw) {
        const auto pid=static_cast<unsigned short>(raw);
        const bool expected_ams=raw==0x26 || raw==0x25 || raw==0x27;
        const bool expected_cooling=raw!=0x26;
        const bool expected_filter=raw!=0x25 && raw!=0x26 && raw!=0x23;
        const bool expected_nozzles=raw==0x28;
        CHECK(FFUtils::isPrinterSupportAms(pid)==expected_ams);
        CHECK(FFUtils::isPrinterSupportCoolingFan(pid)==expected_cooling);
        CHECK(FFUtils::isPrinterSupportDeviceFilter(pid)==expected_filter);
        CHECK(FFUtils::isNozzlesPrinter(pid)==expected_nozzles);
    }
    std::printf("DOMAIN capability_pid_values=65536 predicate_comparisons=262144\n");
    finish("capability_pid_domain");
    {
        struct Restore {
            decltype(FFUtils::printer_preset_map) original=FFUtils::printer_preset_map;
            ~Restore() { FFUtils::printer_preset_map.swap(original); }
        } restore;
        FFUtils::printer_preset_map.emplace(0x1234,FFPrinterPreset("custom-image","Public map entry","custom-id"));
        CHECK(FFUtils::getBitmapFileName(0x1234)=="custom-image");
        CHECK(FFUtils::getPrinterName(0x1234)=="Public map entry");
        CHECK(FFUtils::getPrinterModelId(0x1234)=="custom-id");
        FFUtils::printer_preset_map.at(0x1234).name="Updated public entry";
        CHECK(FFUtils::getPrinterName(0x1234)=="Updated public entry");
        FFUtils::printer_preset_map.erase(0x1234);
        CHECK(FFUtils::getPrinterName(0x1234).empty());
    }
    CHECK(FFUtils::printer_preset_map.size()==presets.size());
    finish("public_preset_map_updates");
    struct Status { const char* input; const char* label; const char* color; };
    const std::array<Status,15> statuses{{
        {"","Idle","#00CD6D"},{"unknown","Idle","#00CD6D"},{"Printing","Idle","#00CD6D"},
        {"offline","Offline","#999999"},{"printing","Printing","#4D54FF"},{"canceling","Printing","#4D54FF"},
        {"pause","Paused","#982187"},{"pausing","Paused","#982187"},{"error","Error","#FD4A29"},
        {"busy","Busy","#F9B61C"},{"calibrate_doing","Busy","#F9B61C"},{"heating","Busy","#F9B61C"},
        {"completed","Completed","#328DFB"},{"cancel","Completed","#328DFB"},{"idle","Idle","#00CD6D"}
    }};
    for (const auto& item:statuses) {
        wxColour color(17,19,23);
        CHECK(FFUtils::convertStatus(item.input)==wxString::FromUTF8(item.label));
        CHECK(FFUtils::convertStatus(item.input,color)==wxString::FromUTF8(item.label));
        CHECK(color==wxColour(item.color));
    }
    finish("status_aliases_and_colors");
    const std::array<std::pair<const char*,const char*>,19> errors{{
        {"E0001","The printer move out of range.Please go home again!"},
        {"E0002","Lost communication with MCU eboard"},{"E0003","TMC reports error:GSTAT"},
        {"E0004","Unable to read tmc"},{"E0005","MCU eboard: Unable to connect"},{"E0006","Nozzle temperature error."},
        {"E0007","Extruder not heating at expected.Please check extruder."},
        {"E0008","Extruder not heating at expected.Please check extruder."},
        {"E0009","Platform not heating at expected.Please check platform."},
        {"E0010","Chamber not heating at expected.Please check chamber."},{"E0011","Host error, please restart !"},
        {"E0012","Z-Axis go home error."},{"E0013","Y-Axis go home error."},{"E0014","X-Axis go home error."},
        {"E0015","Extruder temperature error !"},{"E0016","Platform temperature error !"},
        {"E0017","Move queue overflow"},{"E0018","No filament"},
        {"E0115","Lidar focus failure detected. Please check the Lidar."}
    }};
    for (const auto& item:errors) CHECK(FFUtils::converDeviceError(item.first)==wxString::FromUTF8(item.second));
    for (const auto* input:std::array<const char*,4>{{"","E9999","e0001"," E0001"}})
        CHECK(FFUtils::converDeviceError(input).empty());
    finish("device_error_codes");
}

void text_and_geometry_cases(wxFrame& window) {
    CHECK(FFUtils::utf8Substr("alphabet",2,3)=="pha");
    CHECK(FFUtils::utf8Substr("abc",3,1).empty());
    CHECK(FFUtils::utf8Substr("abc",0,0).empty());
    CHECK(FFUtils::utf8Substr("abc",1,20)=="bc");
    CHECK(FFUtils::utf8Substr("",0,1).empty());
    const std::string utf8=u8"AéB";
    // Input is valid UTF-8. Results are compared as raw bytes and are never
    // passed to a Unicode decoder: the original implementation cuts a lead byte.
    CHECK(FFUtils::utf8Substr(utf8,0,2)==std::string("A\xC3",2));
    CHECK(FFUtils::utf8Substr(utf8,1,1)==std::string("\xC3",1));
    CHECK(FFUtils::utf8Substr(utf8,2,1)==std::string("\xA9" "B",2));
    CHECK(FFUtils::utf8Substr(utf8,0,3)==utf8);
    bool range_error=false;
    try { (void)FFUtils::utf8Substr("abc",4,1); } catch (const std::out_of_range&) { range_error=true; }
    CHECK(range_error);
    finish("utf8_substring_byte_characterization");
    CHECK(FFUtils::truncateString("",0).empty());
    CHECK(FFUtils::truncateString("abc",3)=="abc");
    CHECK(FFUtils::truncateString("abc",8)=="abc");
    CHECK(FFUtils::truncateString("abc",0)=="...");
    CHECK(FFUtils::truncateString("alphabet",3)=="alp...");
    CHECK(FFUtils::truncateString(utf8,utf8.size())==utf8);
    CHECK(FFUtils::truncateString(utf8,2)==std::string("A\xC3...",5));
    finish("truncation_byte_characterization");
    const std::string unicode=u8"打印机-é-🔧";
    CHECK(FFUtils::wxString2StdString(wxString::FromUTF8(unicode))==unicode);
    CHECK(FFUtils::wxString2StdString(wxString()).empty());
    const std::string with_nul("A\0B",3);
    CHECK(FFUtils::wxString2StdString(wxString::FromUTF8(with_nul.data(),with_nul.size()))==with_nul);
    finish("wx_utf8_roundtrip");

    wxBitmap bitmap(360,120,24);
    admit(bitmap.IsOk(),"real wxBitmap for font metrics");
    wxMemoryDC dc(bitmap);
    dc.SetFont(window.GetFont());
    const wxString text="MMMMMMMMMMMMMMMMMMMM";
    const int dc_dot=dc.GetTextExtent("...").x;
    const int dc_m=dc.GetTextExtent("M").x;
    const int dc_full=dc.GetTextExtent(text).x;
    const int win_dot=window.GetTextExtent("...").x;
    const int win_m=window.GetTextExtent("M").x;
    const int win_full=window.GetTextExtent(text).x;
    admit(dc_dot>0 && dc_m>0 && win_dot>0 && win_m>0,"positive actual glyph extents");
    admit(dc_full>2*dc_dot && dc.GetTextExtent("M...").x>dc_dot,"DC elision boundary supported by actual font");
    admit(win_full>2*win_dot && window.GetTextExtent("M...").x>win_dot,"window elision boundary supported by actual font");
    std::printf("FONT_METRICS dc_m=%d dc_ellipsis=%d dc_full=%d window_m=%d window_ellipsis=%d window_full=%d\n",
                dc_m,dc_dot,dc_full,win_m,win_dot,win_full);
    CHECK(FFUtils::trimString(dc,text,dc_full)==text);
    CHECK(FFUtils::trimString(dc,"",0).empty());
    CHECK(FFUtils::trimString(dc,text,0)=="...");
    CHECK(FFUtils::trimString(dc,text,2*dc_dot-1)=="...");
    CHECK(FFUtils::trimString(dc,text,2*dc_dot)=="M...");
    finish("dc_trim_boundaries");
    CHECK(FFUtils::elideString(nullptr,text,0)==text);
    CHECK(FFUtils::elideString(&window,text,win_full)==text);
    CHECK(FFUtils::elideString(&window,"",0).empty());
    CHECK(FFUtils::elideString(&window,text,0)=="...");
    CHECK(FFUtils::elideString(&window,text,2*win_dot-1)=="...");
    CHECK(FFUtils::elideString(&window,text,2*win_dot)=="M...");
    finish("window_elision_boundaries");
    const int pair_width=2*win_m+win_m/4;
    admit(window.GetTextExtent("MM").x<=pair_width && window.GetTextExtent("MMM").x>pair_width,
          "font supports a progressing two-glyph wrap boundary");
    admit(2*win_m<=pair_width && 3*win_m>pair_width,"per-glyph accumulation agrees at tested boundary");
    CHECK(FFUtils::elideString(nullptr,text,0,2)==text);
    CHECK(FFUtils::elideString(&window,text,win_full,2)==text);
    CHECK(FFUtils::elideString(&window,text,0,0)=="...");
    CHECK(FFUtils::elideString(&window,text,0,-3)=="...");
    CHECK(FFUtils::elideString(&window,text,0,2)=="\n...");
    CHECK(FFUtils::elideString(&window,"MMMM",pair_width,2)=="MM\nMM");
    finish("multiline_elision");
    CHECK(FFUtils::wrapString(nullptr,text,0)==text);
    CHECK(FFUtils::wrapString(&window,text,win_full)==text);
    CHECK(FFUtils::wrapString(&window,"",0).empty());
    CHECK(FFUtils::wrapString(&window,"MMMMMM",pair_width)=="MM\nMM\nMM");
    // Width below the first glyph would not advance the original loop. That
    // unresolved liveness obligation is recorded; it is not run in this process.
    finish("window_wrap_progressing_inputs");
    admit(dc.GetTextExtent("A B").x>dc.GetTextExtent("A").x,"actual ASCII token width boundary");
    CHECK(FFUtils::wrapString(dc,"A B C",10000)=="A B C");
    CHECK(FFUtils::wrapString(dc,"A B C",dc.GetTextExtent("A").x)=="A\n B\n C");
    CHECK(FFUtils::wrapString(dc,"abc-def",0)=="abc\n-def");
    CHECK(FFUtils::wrapString(dc,"A\tB",0)=="A\n\tB");
    CHECK(FFUtils::wrapString(dc,"unbroken",0)=="unbroken");
    CHECK(FFUtils::wrapString(dc,"",0).empty());
    finish("dc_ascii_wrap_delimiters");
    CHECK(FFUtils::getStringLines("")==1);
    CHECK(FFUtils::getStringLines("plain")==1);
    CHECK(FFUtils::getStringLines("\n")==2);
    CHECK(FFUtils::getStringLines("a\n\nb\n")==4);
    CHECK(FFUtils::getStringLines("a\rb")==1);
    CHECK(FFUtils::getStringLines("a\r\nb")==2);
    finish("newline_counting");
    CHECK(FFUtils::calcContainedRect(wxSize(100,80),wxSize(0,20),false)==wxRect(0,0,100,80));
    CHECK(FFUtils::calcContainedRect(wxSize(100,80),wxSize(20,0),true)==wxRect(0,0,100,80));
    CHECK(FFUtils::calcContainedRect(wxSize(100,80),wxSize(200,100),false)==wxRect(0,15,100,50));
    CHECK(FFUtils::calcContainedRect(wxSize(100,80),wxSize(100,200),false)==wxRect(30,0,40,80));
    CHECK(FFUtils::calcContainedRect(wxSize(100,80),wxSize(20,10),false)==wxRect(40,35,20,10));
    CHECK(FFUtils::calcContainedRect(wxSize(100,80),wxSize(20,10),true)==wxRect(0,15,100,50));
    CHECK(FFUtils::calcContainedRect(wxSize(101,79),wxSize(12,8),false)==wxRect(44,35,12,8));
    CHECK(FFUtils::calcContainedRect(wxSize(10,10),wxSize(3,2),true)==wxRect(0,2,10,6));
    CHECK(FFUtils::calcContainedRect(wxSize(100,80),wxSize(100,80),false)==wxRect(0,0,100,80));
    CHECK(FFUtils::calcContainedRect(wxSize(0,80),wxSize(20,10),false)==wxRect(0,40,0,0));
    CHECK(FFUtils::calcContainedRect(wxSize(100,0),wxSize(20,10),false)==wxRect(50,0,0,0));
    CHECK(FFUtils::calcContainedRect(wxSize(0,0),wxSize(20,10),true)==wxRect(0,0,0,0));
    finish("contained_rectangles");
    const auto before=std::chrono::duration_cast<std::chrono::milliseconds>(std::chrono::system_clock::now().time_since_epoch()).count();
    const std::string stamp=FFUtils::getTimestampMsStr();
    const auto after=std::chrono::duration_cast<std::chrono::milliseconds>(std::chrono::system_clock::now().time_since_epoch()).count();
    admit(after>=before,"system clock did not move backward during timestamp observation");
    CHECK(!stamp.empty() && stamp.find_first_not_of("0123456789")==std::string::npos);
    std::size_t consumed=0;
    const auto value=std::stoll(stamp,&consumed);
    CHECK(consumed==stamp.size());
    CHECK(before<=value && value<=after);
    finish("real_clock_timestamp");
    CHECK(FFUtils::urlUnescape("").empty());
    CHECK(FFUtils::urlUnescape("a+b")=="a+b");
    CHECK(FFUtils::urlUnescape("a%20b%2Fc")=="a b/c");
    CHECK(FFUtils::urlUnescape("%41%4a%4A")=="AJJ");
    CHECK(FFUtils::urlUnescape("%2520")=="%20");
    CHECK(FFUtils::urlUnescape("A%00B")==std::string("A\0B",3));
    CHECK(FFUtils::urlUnescape("%E6%89%93%E5%8D%B0%E6%9C%BA")==u8"打印机");
    finish("real_curl_binary_url_decode");
}

void http_cases(const fs::path& artifacts) {
    const std::string agent="X-FFUtils-Fixture-Agent: marker-must-not-be-forwarded";
    {
        LoopbackServer server(artifacts,"selected","HTTP/1.1 200 OK\r\nContent-Length: 0\r\nX-Trace: alpha\r\nX-Other: ignored\r\nConnection: close\r\n\r\n");
        std::map<std::string,std::string> headers;
        const auto code=FFUtils::getHttpHeaders(server.url(),{"x-trace","content-length","missing"},agent,headers,2000);
        server.complete();
        CHECK(code==200);
        CHECK(headers["x-trace"]=="X-Trace: alpha\r\n");
        CHECK(headers["content-length"]=="Content-Length: 0\r\n");
        CHECK(headers.size()==2 && headers.find("missing")==headers.end());
        CHECK(server.request().find("GET /fixture HTTP/1.1\r\n")==0);
        CHECK(server.request().find("marker-must-not-be-forwarded")==std::string::npos);
        finish("http_selected_ascii_headers");
    }
    {
        LoopbackServer server(artifacts,"prefix","HTTP/1.1 200 OK\r\nX-Trace-Long: alpha\r\nContent-Length: 0\r\nConnection: close\r\n\r\n");
        std::map<std::string,std::string> headers;
        const auto code=FFUtils::getHttpHeaders(server.url(),{"X","X-Trace-Long"},agent,headers,2000);
        server.complete();
        CHECK(code==200);
        CHECK(headers.size()==1 && headers["X"]=="X-Trace-Long: alpha\r\n");
        CHECK(headers.find("X-Trace-Long")==headers.end());
        finish("http_prefix_key_precedence");
    }
    {
        LoopbackServer server(artifacts,"duplicates","HTTP/1.1 200 OK\r\nX-Keep: new\r\nX-Repeat: first\r\nX-Repeat: second\r\nContent-Length: 0\r\nConnection: close\r\n\r\n");
        std::map<std::string,std::string> headers{{"x-keep","caller-owned"},{"unrelated","untouched"}};
        const auto code=FFUtils::getHttpHeaders(server.url(),{"x-keep","x-repeat"},agent,headers,2000);
        server.complete();
        CHECK(code==200);
        CHECK(headers["x-keep"]=="caller-owned");
        CHECK(headers["x-repeat"]=="X-Repeat: first\r\n");
        CHECK(headers["unrelated"]=="untouched" && headers.size()==3);
        finish("http_preserves_existing_and_first_duplicate");
    }
    {
        LoopbackServer server(artifacts,"empty-key","HTTP/1.1 200 OK\r\nX-Trace: alpha\r\nContent-Length: 0\r\nConnection: close\r\n\r\n");
        std::map<std::string,std::string> headers;
        const auto code=FFUtils::getHttpHeaders(server.url(),{"","x-trace"},agent,headers,2000);
        server.complete();
        CHECK(code==200);
        CHECK(headers.size()==1 && headers[""]=="HTTP/1.1 200 OK\r\n");
        CHECK(headers.find("x-trace")==headers.end());
        finish("http_empty_key_characterization");
    }
    {
        LoopbackServer server(artifacts,"body","HTTP/1.1 404 Not Found\r\nX-Trace: retained\r\nContent-Length: 4\r\nConnection: close\r\n\r\nbody");
        std::map<std::string,std::string> headers;
        const auto code=FFUtils::getHttpHeaders(server.url(),{"x-trace"},agent,headers,2000);
        server.complete();
        CHECK(code==404);
        CHECK(headers["x-trace"]=="X-Trace: retained\r\n");
        finish("http_status_survives_body_callback_abort");
    }
    {
        LoopbackServer server(artifacts,"no-keys","HTTP/1.1 204 No Content\r\nX-Trace: ignored\r\nConnection: close\r\n\r\n");
        std::map<std::string,std::string> headers{{"sentinel","retained"}};
        const auto code=FFUtils::getHttpHeaders(server.url(),{},agent,headers,2000);
        server.complete();
        CHECK(code==204);
        CHECK(headers.size()==1 && headers["sentinel"]=="retained");
        finish("http_empty_selection");
    }
    {
        LoopbackServer server(artifacts,"closed","",LoopbackServer::Mode::close_without_headers);
        std::map<std::string,std::string> headers{{"sentinel","retained"}};
        const auto code=FFUtils::getHttpHeaders(server.url(),{"x-trace"},agent,headers,2000);
        server.complete();
        CHECK(code==0);
        CHECK(headers.size()==1 && headers["sentinel"]=="retained");
        finish("http_connection_closed_without_response");
    }
    {
        RefusedPort port;
        std::map<std::string,std::string> headers{{"sentinel","retained"}};
        const auto code=FFUtils::getHttpHeaders(port.url(),{"x-trace"},agent,headers,2000);
        CHECK(code==0);
        CHECK(headers.size()==1 && headers["sentinel"]=="retained");
        finish("http_connection_refused");
    }
    {
        LoopbackServer server(artifacts,"timeout","",LoopbackServer::Mode::await_client_timeout);
        std::map<std::string,std::string> headers{{"sentinel","retained"}};
        const auto before=std::chrono::steady_clock::now();
        const auto code=FFUtils::getHttpHeaders(server.url(),{"x-trace"},agent,headers,150);
        const auto elapsed=std::chrono::duration_cast<std::chrono::milliseconds>(std::chrono::steady_clock::now()-before).count();
        server.complete();
        CHECK(code==0);
        CHECK(headers.size()==1 && headers["sentinel"]=="retained");
        CHECK(elapsed>=50 && elapsed<5000);
        std::printf("HTTP_TIMEOUT requested_ms=150 observed_ms=%lld\n",static_cast<long long>(elapsed));
        finish("http_real_response_timeout");
    }
}
} // namespace

class FFUtilsTestApp : public wxApp {
public:
    bool OnInit() override { SetExitOnFrameDelete(false); return true; }
};
wxIMPLEMENT_APP_NO_MAIN(FFUtilsTestApp);

static void native_assert(const wxString& file,int line,const wxString& function,
                          const wxString& condition,const wxString& message) {
    std::fprintf(stderr,"WX_ASSERT: %s:%d %s %s %s\n",file.utf8_str().data(),line,
                 function.utf8_str().data(),condition.utf8_str().data(),message.utf8_str().data());
    std::fflush(stderr);
    std::exit(3);
}

int main(int argc,char** argv) {
    int result=0;
    bool wx_started=false,curl_started=false;
    try {
        admit(argc==1,"native invocation must contain only the executable");
        const char* artifact_value=std::getenv("FFUTILS_HTTP_ARTIFACT_DIR");
        admit(artifact_value!=nullptr && *artifact_value!='\0',"explicit FFUTILS_HTTP_ARTIFACT_DIR required");
        const fs::path artifacts(artifact_value);
        admit(artifacts.is_absolute() && artifacts==artifacts.lexically_normal(),"canonical absolute transcript directory required");
        admit(fs::is_directory(artifacts) && fs::is_empty(artifacts),"fresh loopback transcript directory required");
        admit(fs::canonical(artifacts)==artifacts,"transcript directory must not traverse a symbolic link");
        admit(artifacts==fs::canonical(fs::path(argv[0])).parent_path()/"http-transcripts",
              "transcripts must belong to this exact positive or control binary directory");
        admit(std::setlocale(LC_ALL,"C.UTF-8")!=nullptr,"actual C.UTF-8 locale required");
        admit(curl_global_init(CURL_GLOBAL_DEFAULT)==CURLE_OK,"actual libcurl global initialization");
        curl_started=true;
        wxSetAssertHandler(native_assert);
        admit(wxEntryStart(argc,argv),"real wxEntryStart");
        wx_started=true;
        admit(wxTheApp->CallOnInit(),"real wxApp initialization");
        admit(wxPlatformInfo::Get().GetPortIdName().Contains("GTK"),"this lane requires actual wxGTK");
        std::printf("NATIVE_ENV wx=%s port=%s curl=%s locale=%s\n",wxString(wxVERSION_STRING).utf8_str().data(),
                    wxPlatformInfo::Get().GetPortIdName().utf8_str().data(),curl_version(),std::setlocale(LC_ALL,nullptr));
        {
            FrameOwner owner;
            business_cases();
            text_and_geometry_cases(*owner.frame.get());
            http_cases(artifacts);
        }
        std::printf("PASS ffutils cases=%u assertions=%llu\n",cases,assertions);
    } catch (const AssertionFailure& error) {
        std::fprintf(stderr,"FAIL ffutils: %s\n",error.what()); result=1;
    } catch (const std::exception& error) {
        std::fprintf(stderr,"HARNESS_ERROR ffutils: %s\n",error.what()); result=4;
    }
    if (wx_started) { wxTheApp->OnExit(); wxEntryCleanup(); }
    if (curl_started) curl_global_cleanup();
    return result;
}
