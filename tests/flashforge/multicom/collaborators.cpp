// Explicit uninstrumented collaborators. No MultiComUtils method is replaced.
#include "fixture.hpp"
#include "MultiComMgr.hpp"
#include <algorithm>
#include <cstdio>
#include <cstring>
#include <stdexcept>

namespace fixture {
unsigned checks=0,cases=0;
State state;
fnet::FlashNetworkIntfc *network=nullptr;
time_t wall_time=1700000000;
const std::string access="access-token-with-independent-owned-storage";
const std::string refresh="refresh-token-with-independent-owned-storage";
const std::string message_text="server-message-with-independent-owned-storage";
void require(bool value,const char *text,int line){++checks;if(!value)throw std::runtime_error(std::to_string(line)+": "+text);}
char *copy(const std::string &text){auto value=new char[text.size()+1];std::memcpy(value,text.c_str(),text.size()+1);return value;}
void State::cleanup(){
    allocation::disable();
    delete[] lan;lan=nullptr;
    if(token){delete[] token->accessToken;delete[] token->refreshToken;delete token;token=nullptr;}
    if(profile){delete[] profile->uid;delete[] profile->nickname;delete[] profile->headImgUrl;delete[] profile->email;delete profile;profile=nullptr;}
    delete bind;bind=nullptr;
    if(mqtt){delete[] mqtt->userTopic;for(int i=0;i<mqtt->commonTopicCnt;++i)delete[] mqtt->commonTopics[i];delete[] mqtt->commonTopics;delete mqtt;mqtt=nullptr;}
    if(file){delete[] file->data;delete file;file=nullptr;}
    delete[] message;message=nullptr;
}
void State::reset(){cleanup();*this=State{};wall_time=1700000000;}
void finish(const char *text){++cases;std::printf("PASS multicom %s\n",text);}
void record(const char *operation,std::initializer_list<const char*> values,int timeout){
    ++state.calls;state.operation=operation;state.timeout=timeout;
    for(auto *value:values){CHECK(value!=nullptr);state.arguments.emplace_back(value);state.argument_pointers.push_back(value);}
    // A changed clock in the external request distinguishes capture-before-call.
    wall_time=1900000000;
    if(state.throw_callback)throw std::runtime_error("injected external collaborator failure");
}
void arm(){if(state.fail_after>=0)allocation::arm(state.fail_after);}
void fill_message(char **out){if(state.with_message){CHECK(out!=nullptr);*out=state.message=copy(message_text);}}
void fill_token(fnet_token_data_t **out){if(state.result==FNET_OK)*out=state.token=new fnet_token_data_t{3713,copy(access),copy(refresh)};}
fnet_lan_dev_info_t expected_lan(int index){
    fnet_lan_dev_info_t value{};std::snprintf(value.serialNumber,sizeof(value.serialNumber),"serial-%d",index);std::snprintf(value.name,sizeof(value.name),"printer-%d",index);std::snprintf(value.ip,sizeof(value.ip),"192.0.2.%d",index+10);
    value.port=8899+index;value.vid=0x1234+index;value.pid=0x4321+index;value.connectMode=index%2;value.bindStatus=(index+1)%2;value.bindType=index%2;return value;
}
int lan(fnet_lan_dev_info_t **out,int *count,int timeout){
    record("lan",{},timeout);if(state.result==FNET_OK){*count=state.count;*out=state.lan=new fnet_lan_dev_info_t[std::max(1,*count)]{};for(int i=0;i<*count;++i)(*out)[i]=expected_lan(i);}arm();return state.result;
}
void free_lan(fnet_lan_dev_info_t *value){CHECK(value==state.lan);++state.frees[Lan];delete[] value;state.lan=nullptr;}
int password(const char *user,const char *secret,const char *language,fnet_token_data_t **out,char **message,int timeout){record("password",{user,secret,language},timeout);fill_message(message);fill_token(out);arm();return state.result;}
int sms_token(const char *user,const char *code,const char *language,fnet_token_data_t **out,char **message,int timeout){record("sms-token",{user,code,language},timeout);fill_message(message);fill_token(out);arm();return state.result;}
int refresh_token(const char *token,const char *language,fnet_token_data_t **out,char **message,int timeout){record("refresh",{token,language},timeout);CHECK(message==nullptr);fill_token(out);arm();return state.result;}
void free_token(fnet_token_data_t *value){CHECK(value==state.token);++state.frees[Token];delete[] value->accessToken;delete[] value->refreshToken;delete value;state.token=nullptr;}
int sms(const char *number,const char *language,char **message,int timeout){record("sms",{number,language},timeout);fill_message(message);arm();return state.result;}
void free_string(const char *value){++state.frees[String];CHECK(value==nullptr || value==state.message);if(value){delete[] value;state.message=nullptr;}}
int profile(const char *token,fnet_user_profile_t **out,int timeout){record("profile",{token},timeout);if(state.result==FNET_OK)*out=state.profile=new fnet_user_profile_t{copy("user-id-with-owned-storage"),copy("nickname-with-owned-storage"),copy("head-image-with-owned-storage"),copy("email-with-owned-storage")};arm();return state.result;}
void free_profile(fnet_user_profile_t *value){CHECK(value==state.profile);++state.frees[Profile];delete[] value->uid;delete[] value->nickname;delete[] value->headImgUrl;delete[] value->email;delete value;state.profile=nullptr;}
int bind(const char *client,const char *token,const char *email,fnet_bind_account_relp_result_t **out,int timeout){record("bind",{client,token,email},timeout);if(state.result==FNET_OK)*out=state.bind=new fnet_bind_account_relp_result_t{state.points};arm();return state.result;}
void free_bind(fnet_bind_account_relp_result_t *value){CHECK(value==state.bind);++state.frees[Bind];delete value;state.bind=nullptr;}
int mqtt(const char *client,const char *token,fnet_mqtt_config_t **out,int timeout){
    record("mqtt",{client,token},timeout);if(state.result==FNET_OK){state.mqtt=new fnet_mqtt_config_t{copy("owned-user-topic"),new char*[std::max(1,state.count)]{},state.count};for(int i=0;i<state.count;++i)state.mqtt->commonTopics[i]=copy("owned-common-topic-"+std::to_string(i));*out=state.mqtt;}arm();return state.result;
}
void free_mqtt(fnet_mqtt_config_t *value){CHECK(value==state.mqtt);++state.frees[Mqtt];delete[] value->userTopic;for(int i=0;i<value->commonTopicCnt;++i)delete[] value->commonTopics[i];delete[] value->commonTopics;delete value;state.mqtt=nullptr;}
int download(const char *url,fnet_file_data_t **out,fnet_progress_callback_t callback,void *data,int connect,int timeout){
    record("memory",{url},timeout);state.connect_timeout=connect;state.callback=callback;state.callback_data=data;
    if(callback && callback(37,101,data))return FNET_ABORTED_BY_CALLBACK;
    if(state.result==FNET_OK){state.file=new fnet_file_data_t{new char[std::max(std::size_t{1},state.bytes.size())],unsigned(state.bytes.size())};if(!state.bytes.empty())std::memcpy(state.file->data,state.bytes.data(),state.bytes.size());*out=state.file;}arm();return state.result;
}
int disk(const char *url,const char *name,fnet_progress_callback_t callback,void *data,int connect,int timeout){record("disk",{url,name},timeout);state.connect_timeout=connect;state.callback=callback;state.callback_data=data;if(callback && callback(37,101,data))return FNET_ABORTED_BY_CALLBACK;arm();return state.result;}
void free_file(fnet_file_data_t *value){CHECK(value==state.file);++state.frees[File];delete[] value->data;delete value;state.file=nullptr;}
void dispose_manager(){delete Slic3r::GUI::MultiComMgr::inst();}
}

extern "C" time_t __wrap_time(time_t *out)noexcept{if(out)*out=fixture::wall_time;return fixture::wall_time;}

namespace fnet {
FlashNetworkIntfc::FlashNetworkIntfc(const char*,const char*,const fnet_log_settings_t&)
#include "network_initializers.inc"
{
    getLanDevList=fixture::lan;freeLanDevInfos=fixture::free_lan;getTokenByPassword=fixture::password;refreshToken=fixture::refresh_token;freeToken=fixture::free_token;
    sendSMSCode=fixture::sms;getTokenBySMSCode=fixture::sms_token;freeString=fixture::free_string;getUserProfile=fixture::profile;freeUserProfile=fixture::free_profile;
    bindAccountRelp=fixture::bind;freeBindAccountRelpResult=fixture::free_bind;getMqttConfig=fixture::mqtt;freeMqttConfig=fixture::free_mqtt;
    downloadFileMem=fixture::download;downloadFileDisk=fixture::disk;freeFileData=fixture::free_file;
}
FlashNetworkIntfc::~FlashNetworkIntfc()=default;
}
namespace Slic3r::GUI {
MultiComMgr::MultiComMgr():m_idNum(0),m_login(false),m_httpOnline(false),m_connOnline(false),m_connFirstConnected(false),m_blockCommandFailedUpdate(false),m_threadExitEvent(false){}
fnet::FlashNetworkIntfc *MultiComMgr::networkIntfc(){return fixture::network;}
}
