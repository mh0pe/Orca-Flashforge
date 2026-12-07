#include "fixture.hpp"
#include <wx/app.h>
#include <climits>
#include <cstdio>
#include <cstring>
#include <functional>
#include <new>
#include <stdexcept>

using namespace Slic3r::GUI;
using namespace fixture;
namespace {
const std::string &access=fixture::access;
const std::string user="user-name-with-owned-storage",password="password-with-owned-storage",language="de",client="client-id-with-owned-storage",email="email-with-owned-storage",url="https://example.invalid/binary";
const com_token_data_t initial{17,"old-access","old-refresh",77};
bool same(const com_token_data_t &a,const com_token_data_t &b){return a.expiresIn==b.expiresIn && a.accessToken==b.accessToken && a.refreshToken==b.refreshToken && a.startTime==b.startTime;}
bool same_lan(const fnet_lan_dev_info_t &a,const fnet_lan_dev_info_t &b){return std::strcmp(a.serialNumber,b.serialNumber)==0 && std::strcmp(a.name,b.name)==0 && std::strcmp(a.ip,b.ip)==0 && a.port==b.port && a.vid==b.vid && a.pid==b.pid && a.connectMode==b.connectMode && a.bindStatus==b.bindStatus && a.bindType==b.bindType;}
void token_value(const com_token_data_t &value){CHECK(value.expiresIn==3713 && value.accessToken==access && value.refreshToken==fixture::refresh && value.startTime==1700000000);}
void args(const std::string &operation,std::vector<std::string> expected,int timeout){CHECK(state.calls==1 && state.operation==operation && state.arguments==expected && state.timeout==timeout);}

void mapping(){
    const std::pair<int,ComErrno> values[]={{FNET_OK,COM_OK},{FNET_ABORTED_BY_CALLBACK,COM_ABORTED_BY_USER},{FNET_DIVICE_IS_BUSY,COM_DEVICE_IS_BUSY},{FNET_GCODE_NOT_FOUND,COM_GCODE_NOT_FOUND},{FNET_VERIFY_LAN_DEV_FAILED,COM_VERIFY_LAN_DEV_FAILED},{FNET_UNAUTHORIZED,COM_UNAUTHORIZED},{FNET_INVALID_VALIDATION,COM_INVALID_VALIDATION},{FNET_DEVICE_HAS_BEEN_BOUND,COM_DEVICE_HAS_BEEN_BOUND},{FNET_ABORT_AI_JOB_FAILED,COM_ABORT_AI_JOB_FAILED},{FENT_AI_JOB_NOT_ENOUGH_POINTS,COM_AI_JOB_NOT_ENOUGH_POINTS},{FNET_NO_EXISTING_AI_MODEL_JOB,COM_NO_EXISTING_AI_MODEL_JOB},{FNET_INPUT_FAILED_THE_REVIEW,COM_INPUT_FAILED_THE_REVIEW},{FNET_PRINT_LIST_MODEL_COUNT_EXCEEDED,COM_PRINT_LIST_MODEL_COUNT_EXCEEDED},{FNET_CONN_SEND_ERROR,COM_CONN_SEND_ERROR},{FNET_ERROR,COM_ERROR},{INT_MIN,COM_ERROR},{INT_MAX,COM_ERROR},{123456,COM_ERROR}};
    for(auto [input,expected]:values){CHECK(MultiComUtils::fnetRet2ComErrno(input)==expected);finish("protocol result mapping matches independent expected values");}
    CHECK(MultiComUtils::comMaterialMappings2Fnet({}).empty());
    std::vector<com_material_mapping_t> input{{-3,7,"PLA-with-owned-storage","#102030","#abcdef"},{5,-1,"PETG","#654321","#555555"}};
    auto output=MultiComUtils::comMaterialMappings2Fnet(input);CHECK(output.size()==2);
    for(std::size_t i=0;i<input.size();++i){CHECK(output[i].toolId==input[i].toolId && output[i].slotId==input[i].slotId);CHECK(output[i].materialName==input[i].materialName.c_str() && output[i].toolMaterialColor==input[i].toolMaterialColor.c_str() && output[i].slotMaterialColor==input[i].slotMaterialColor.c_str());}
    input[0].materialName[0]='Q';CHECK(output[0].materialName[0]=='Q');finish("material conversion preserves numbers and borrows actual live source string storage");
    allocation::arm(0);bool threw=false;try{MultiComUtils::comMaterialMappings2Fnet(input);}catch(const std::bad_alloc&){threw=true;}allocation::disable();CHECK(threw && allocation::triggered() && input[0].materialName[0]=='Q');finish("material-vector allocation failure propagates without modifying source values");
}

void unavailable(){
    state.reset();network=nullptr;com_token_data_t token=initial;std::string message="unchanged";com_user_profile_t profile{"a","b","c","d"};com_mqtt_config_t config{"old",{"old-common"}};bool points=true;std::vector<char> bytes{'x'};std::vector<fnet_lan_dev_info_t> lan{expected_lan(9)};
    CHECK(MultiComUtils::getLanDevList(lan)==COM_ERROR);
    CHECK(MultiComUtils::getTokenByPassword(user,password,language,token,message,511)==COM_ERROR);
    CHECK(MultiComUtils::refreshToken(password,token,512)==COM_ERROR);
    CHECK(MultiComUtils::sendSMSCode(user,language,message,513)==COM_ERROR);
    CHECK(MultiComUtils::getTokenBySMSCode(user,password,language,token,message,514)==COM_ERROR);
    CHECK(MultiComUtils::getUserProfile(access,profile,515)==COM_ERROR);
    CHECK(MultiComUtils::bindAccountRelp(client,access,email,points,516)==COM_ERROR);
    CHECK(MultiComUtils::getMqttConfig(client,access,config,517)==COM_ERROR);
    CHECK(MultiComUtils::downloadFileMem(url,bytes,nullptr,nullptr,31,518)==COM_ERROR);
    CHECK(MultiComUtils::downloadFileDisk(url,wxString("out.bin"),nullptr,nullptr,32,519)==COM_ERROR);
    CHECK(state.calls==0 && same(token,initial) && message=="unchanged" && profile.uid=="a" && profile.email=="d" && points && bytes==std::vector<char>{'x'});
    CHECK(config.userTopic=="old" && config.commonTopics==std::vector<std::string>{"old-common"} && lan.size()==1 && same_lan(lan[0],expected_lan(9)));
    finish("all network wrappers preserve caller outputs when manager network is absent");
}

void manager_initialization_failures(){
    // No earlier case initializes the actual Singleton<MultiComMgr>. Repeated
    // allocation failures leave its C++ static guard retryable. All argument
    // storage is prepared before arming the allocator.
    for(int method=0;method<10;++method){
        state.reset();network=nullptr;auto token=initial;std::string message;com_user_profile_t profile;com_mqtt_config_t mqtt;bool points=false;std::vector<char> bytes;std::vector<fnet_lan_dev_info_t> lan;const wxString save("out.bin");bool threw=false;
        allocation::arm(0);
        try{switch(method){case 0:MultiComUtils::getLanDevList(lan);break;case 1:MultiComUtils::getTokenByPassword(user,password,language,token,message,1);break;case 2:MultiComUtils::refreshToken(password,token,1);break;case 3:MultiComUtils::sendSMSCode(user,language,message,1);break;case 4:MultiComUtils::getTokenBySMSCode(user,password,language,token,message,1);break;case 5:MultiComUtils::getUserProfile(access,profile,1);break;case 6:MultiComUtils::bindAccountRelp(client,access,email,points,1);break;case 7:MultiComUtils::getMqttConfig(client,access,mqtt,1);break;case 8:MultiComUtils::downloadFileMem(url,bytes,nullptr,nullptr,0,1);break;default:MultiComUtils::downloadFileDisk(url,save,nullptr,nullptr,0,1);break;}}
        catch(const std::bad_alloc&){threw=true;}
        allocation::disable();CHECK(threw && allocation::triggered() && state.calls==0 && same(token,initial));finish("manager singleton allocation failure propagates before network use and remains retryable");
    }
}

void lans(){
    for(int count:{0,2}){state.reset();state.count=count;std::vector<fnet_lan_dev_info_t> output{expected_lan(9)};CHECK(MultiComUtils::getLanDevList(output)==COM_OK);args("lan",{},500);CHECK(output.size()==std::size_t(count) && state.frees[Lan]==1 && state.lan==nullptr);for(int i=0;i<count;++i)CHECK(same_lan(output[i],expected_lan(i)));finish("LAN list replaces old values, preserves every field and frees the returned allocation");}
    state.reset();state.result=FNET_UNAUTHORIZED;std::vector<fnet_lan_dev_info_t> output{expected_lan(9)};CHECK(MultiComUtils::getLanDevList(output)==COM_UNAUTHORIZED);CHECK(output.size()==1 && same_lan(output[0],expected_lan(9)) && state.frees[Lan]==0);finish("LAN error preserves prior output");
}

void tokens(){
    for(int method=0;method<3;++method)for(int result:{FNET_OK,FNET_UNAUTHORIZED})for(bool message_present:{false,true}){
        if(method==2 && message_present)continue;
        state.reset();state.result=result;state.with_message=message_present;auto token=initial;std::string message="prior message";ComErrno actual;
        if(method==0)actual=MultiComUtils::getTokenByPassword(user,password,language,token,message,711);
        else if(method==1)actual=MultiComUtils::getTokenBySMSCode(user,password,language,token,message,711);
        else actual=MultiComUtils::refreshToken(password,token,711);
        CHECK(actual==(result==FNET_OK?COM_OK:COM_UNAUTHORIZED));
        args(method==0?"password":method==1?"sms-token":"refresh",method==2?std::vector<std::string>{password,"en"}:std::vector<std::string>{user,password,language},711);
        CHECK(state.argument_pointers[0]==(method==2?password.c_str():user.c_str()));
        if(result==FNET_OK){token_value(token);CHECK(state.frees[Token]==1 && state.token==nullptr);}else CHECK(same(token,initial) && state.frees[Token]==0);
        if(method!=2){CHECK(message==(message_present?message_text:"prior message"));CHECK(state.frees[String]==1);CHECK((state.message!=nullptr)==message_present);}else CHECK(message=="prior message" && state.frees[String]==0);
        finish("token wrapper forwards arguments, captures pre-request time, copies success and preserves failure output");
    }
    for(int result:{FNET_OK,FNET_UNAUTHORIZED})for(bool message_present:{false,true}){
        state.reset();state.result=result;state.with_message=message_present;std::string message="prior message";CHECK(MultiComUtils::sendSMSCode(user,language,message,713)==(result==FNET_OK?COM_OK:COM_UNAUTHORIZED));args("sms",{user,language},713);CHECK(message==(message_present?message_text:"prior message") && state.frees[String]==1 && (state.message!=nullptr)==message_present);finish("SMS code wrapper copies optional message and characterizes captured-null cleanup");
    }
}

void profile_bind_mqtt(){
    for(int result:{FNET_OK,FNET_UNAUTHORIZED}){
        state.reset();state.result=result;com_user_profile_t output{"a","b","c","d"};CHECK(MultiComUtils::getUserProfile(access,output,811)==(result==FNET_OK?COM_OK:COM_UNAUTHORIZED));args("profile",{access},811);
        if(result==FNET_OK)CHECK(output.uid=="user-id-with-owned-storage" && output.nickname=="nickname-with-owned-storage" && output.headImgUrl=="head-image-with-owned-storage" && output.email=="email-with-owned-storage" && state.frees[Profile]==1 && state.profile==nullptr);
        else CHECK(output.uid=="a" && output.nickname=="b" && output.headImgUrl=="c" && output.email=="d" && state.frees[Profile]==0);
        finish("user profile copies every owned string and leaves failure values intact");
    }
    for(int value:{0,7,-3}){state.reset();state.points=value;bool output=value==0;CHECK(MultiComUtils::bindAccountRelp(client,access,email,output,812)==COM_OK);args("bind",{client,access,email},812);CHECK(output==(value!=0) && state.frees[Bind]==1 && state.bind==nullptr);finish("binding maps zero and nonzero integer points flags to bool and releases result");}
    state.reset();state.result=FNET_UNAUTHORIZED;bool output=true;CHECK(MultiComUtils::bindAccountRelp(client,access,email,output,812)==COM_UNAUTHORIZED && output && state.frees[Bind]==0);finish("binding error preserves existing bool");
    com_mqtt_config_t config{"previous-user",{"existing-topic"}};
    for(int count:{2,0,2}){state.reset();state.count=count;const auto before=config.commonTopics;CHECK(MultiComUtils::getMqttConfig(client,access,config,813)==COM_OK);args("mqtt",{client,access},813);auto expected=before;for(int i=0;i<count;++i)expected.push_back("owned-common-topic-"+std::to_string(i));CHECK(config.userTopic=="owned-user-topic" && config.commonTopics==expected && state.frees[Mqtt]==1 && state.mqtt==nullptr);finish("MQTT configuration appends common topics to preexisting output and frees all owned result fields");}
    state.reset();state.result=FNET_UNAUTHORIZED;const auto prior=config;CHECK(MultiComUtils::getMqttConfig(client,access,config,813)==COM_UNAUTHORIZED);CHECK(config.userTopic==prior.userTopic && config.commonTopics==prior.commonTopics && state.frees[Mqtt]==0);finish("MQTT error leaves both outputs unchanged");
}

struct Progress{int calls=0;bool abort=false;};
int progress(long long now,long long total,void *data){auto &value=*static_cast<Progress*>(data);CHECK(now==37 && total==101);++value.calls;return value.abort?1:0;}
void downloads(){
    for(bool empty:{false,true}){state.reset();if(empty)state.bytes.clear();Progress p;std::vector<char> bytes{'x'};CHECK(MultiComUtils::downloadFileMem(url,bytes,progress,&p,333,777)==COM_OK);args("memory",{url},777);CHECK(bytes==state.bytes && state.frees[File]==1 && state.file==nullptr && state.connect_timeout==333 && state.callback==progress && state.callback_data==&p && p.calls==1);finish("memory download copies empty or binary bytes, forwards callback state and frees its buffer");}
    for(bool abort:{false,true}){state.reset();state.result=abort?FNET_OK:FNET_UNAUTHORIZED;Progress p{0,abort};std::vector<char> bytes{'x'};CHECK(MultiComUtils::downloadFileMem(url,bytes,progress,&p,333,777)==(abort?COM_ABORTED_BY_USER:COM_UNAUTHORIZED));CHECK(bytes==std::vector<char>{'x'} && state.frees[File]==0 && p.calls==1);finish("download errors and callback cancellation preserve existing bytes");}
    const std::string name="directory/\xC3\xA9-\xE6\xB5\x8B\xE8\xAF\x95.bin";const wxString saved=wxString::FromUTF8(name);
    for(int result:{FNET_OK,FNET_UNAUTHORIZED}){state.reset();state.result=result;Progress p;CHECK(MultiComUtils::downloadFileDisk(url,saved,progress,&p,-1,881)==(result==FNET_OK?COM_OK:COM_UNAUTHORIZED));args("disk",{url,name},881);CHECK(state.connect_timeout==-1 && state.callback==progress && state.callback_data==&p && p.calls==1);finish("disk download preserves UTF-8 filename, callback identity and both timeouts");}
    state.reset();CHECK(MultiComUtils::downloadFileDisk(url,wxString(),nullptr,nullptr,0,0)==COM_OK);args("disk",{url,""},0);CHECK(state.callback==nullptr && state.callback_data==nullptr && state.connect_timeout==0);finish("disk download accepts empty filename and null callback without inventing arguments");
}

void exception_paths(){
    struct Action{const char *name;std::function<void()> call;FreeKind released;int minimum;};
    const std::vector<Action> actions{
        {"LAN",[]{std::vector<fnet_lan_dev_info_t> out;CHECK(MultiComUtils::getLanDevList(out)==COM_OK);},Lan,2},
        {"refresh",[]{auto out=initial;CHECK(MultiComUtils::refreshToken(password,out,911)==COM_OK);},Token,2},
        {"password",[]{auto out=initial;std::string msg;CHECK(MultiComUtils::getTokenByPassword(user,password,language,out,msg,911)==COM_OK);},Token,2},
        {"SMS token",[]{auto out=initial;std::string msg;CHECK(MultiComUtils::getTokenBySMSCode(user,password,language,out,msg,911)==COM_OK);},Token,2},
        {"profile",[]{com_user_profile_t out;CHECK(MultiComUtils::getUserProfile(access,out,911)==COM_OK);},Profile,4},
        {"MQTT",[]{com_mqtt_config_t out;CHECK(MultiComUtils::getMqttConfig(client,access,out,911)==COM_OK);},Mqtt,5},
        {"memory",[]{std::vector<char> out;CHECK(MultiComUtils::downloadFileMem(url,out,nullptr,nullptr,17,911)==COM_OK);},File,1}
    };
    for(const auto &action:actions){int failures=0;bool completed=false;for(long n=0;n<12;++n){state.reset();state.fail_after=n;bool threw=false;try{action.call();}catch(const std::bad_alloc&){threw=true;}allocation::disable();CHECK(state.frees[action.released]==1);if(!threw){completed=true;break;}CHECK(allocation::triggered());++failures;}CHECK(completed && failures>=action.minimum);finish("allocation failures propagate and original RAII releases successful external result allocations");}
    for(int method:{0,1,2}){
        state.reset();state.with_message=true;state.fail_after=0;auto token=initial;std::string message;bool threw=false;
        try{if(method==0)MultiComUtils::getTokenByPassword(user,password,language,token,message,912);else if(method==1)MultiComUtils::getTokenBySMSCode(user,password,language,token,message,912);else MultiComUtils::sendSMSCode(user,language,message,912);}catch(const std::bad_alloc&){threw=true;}
        allocation::disable();CHECK(threw && allocation::triggered() && state.frees[String]==1 && state.message!=nullptr && same(token,initial));
        CHECK(state.frees[Token]==0 && (state.token!=nullptr)==(method!=2));
        finish("message-copy allocation failure exposes captured-null message cleanup and late token guard");
    }
    for(int method=0;method<10;++method){
        state.reset();state.throw_callback=true;auto token=initial;std::string message="old";com_user_profile_t profile;com_mqtt_config_t mqtt;bool points=false;std::vector<char> bytes;std::vector<fnet_lan_dev_info_t> lan;bool threw=false;
        try{switch(method){case 0:MultiComUtils::getLanDevList(lan);break;case 1:MultiComUtils::getTokenByPassword(user,password,language,token,message,1);break;case 2:MultiComUtils::refreshToken(password,token,1);break;case 3:MultiComUtils::sendSMSCode(user,language,message,1);break;case 4:MultiComUtils::getTokenBySMSCode(user,password,language,token,message,1);break;case 5:MultiComUtils::getUserProfile(access,profile,1);break;case 6:MultiComUtils::bindAccountRelp(client,access,email,points,1);break;case 7:MultiComUtils::getMqttConfig(client,access,mqtt,1);break;case 8:MultiComUtils::downloadFileMem(url,bytes,nullptr,nullptr,0,1);break;default:MultiComUtils::downloadFileDisk(url,wxString("out.bin"),nullptr,nullptr,0,1);break;}}
        catch(const std::runtime_error &error){threw=std::string(error.what())=="injected external collaborator failure";}
        CHECK(threw && state.calls==1 && same(token,initial));CHECK(state.frees[String]==((method==1 || method==3 || method==4)?1:0));finish("external C++ collaborator exception propagates without reading uninitialized output pointers");
    }
}
}

int main(int argc,char **argv){
    wxApp::SetInstance(new wxAppConsole);if(!wxEntryStart(argc,argv))return 2;
    int result=0;
    try{CHECK(wxTheApp->CallOnInit());const fnet_log_settings_t logs{nullptr,0,FNET_LOG_LEVEL_OFF};fnet::FlashNetworkIntfc target(nullptr,nullptr,logs);
        mapping();manager_initialization_failures();unavailable();network=&target;lans();tokens();profile_bind_mqtt();downloads();exception_paths();state.cleanup();network=nullptr;dispose_manager();
        std::printf("PASS multicom cases=%u assertions=%u\n",cases,checks);
    }catch(const std::exception &error){allocation::disable();std::fprintf(stderr,"FAIL multicom: %s\n",error.what());state.cleanup();result=1;}
    wxEntryCleanup();return result;
}
