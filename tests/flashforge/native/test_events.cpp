#include "MultiComEvent.hpp"
#include <cstdio>
#include <memory>
#include <set>
#include <stdexcept>

using namespace Slic3r::GUI;
namespace {
unsigned checks=0,cases=0;
void require(bool value,const char *text,int line){++checks;if(!value)throw std::runtime_error(std::to_string(line)+": "+text);}
#define CHECK(expression) require(bool(expression),#expression,__LINE__)
template<class Event>std::unique_ptr<Event> cloned(const Event &source){
    std::unique_ptr<Event> copy(source.Clone());CHECK(copy.get()!=&source);CHECK(copy->GetEventType()==source.GetEventType());return copy;
}
void base(const ComConnectionEvent &event,int id,int command){CHECK(event.id==id && event.commandId==command);}
void done(const char *name){++cases;std::printf("PASS events %s\n",name);}

void pointers(){
    fnet_dev_product_t product{};fnet_dev_detail_t detail{};product.chamberTempCtrlState=1;
    ComConnectionReadyEvent ready(COM_CONNECTION_READY_EVENT,17,&product,&detail);auto r=cloned(ready);base(*r,17,ComInvalidCommandId);CHECK(r->devProduct==&product && r->devDetail==&detail);r.reset();CHECK(product.chamberTempCtrlState==1);
    ComConnectionExitEvent exit(COM_CONNECTION_EXIT_EVENT,18,COM_CONN_SEND_ERROR);auto e=cloned(exit);base(*e,18,ComInvalidCommandId);CHECK(e->ret==COM_CONN_SEND_ERROR);
    ComWanDevInfoUpdateEvent info(COM_WAN_DEV_INFO_UPDATE_EVENT,19);auto i=cloned(info);base(*i,19,ComInvalidCommandId);
    ComDevDetailUpdateEvent update(COM_DEV_DETAIL_UPDATE_EVENT,20,91,&detail);auto d=cloned(update);base(*d,20,91);CHECK(d->devDetail==&detail);
    done("connection event clones preserve IDs and borrowed pointers");
}
void lists(){
    fnet_gcode_data_t lan[2]{},wan[1]{};fnet_time_lapse_video_data_t videos[3]{};
    ComGetDevGcodeListEvent event(COM_GET_DEV_GCODE_LIST_EVENT,21,92,COM_DEVICE_IS_BUSY,{2,lan},{1,wan});auto copy=cloned(event);base(*copy,21,92);CHECK(copy->ret==COM_DEVICE_IS_BUSY);CHECK(copy->lanGcodeList.gcodeCnt==2 && copy->lanGcodeList.gcodeDatas==lan);CHECK(copy->wanGcodeList.gcodeCnt==1 && copy->wanGcodeList.gcodeDatas==wan);
    ComGetTimeLapseVideoListEvent video(COM_GET_TIME_LAPSE_VIDEO_LIST_EVENT,22,93,COM_OK,{3,videos});auto v=cloned(video);base(*v,22,93);CHECK(v->ret==COM_OK && v->wanTimeLapseVideoList.videoCnt==3 && v->wanTimeLapseVideoList.videoDatas==videos);
    ComDeleteTimeLapseVideoEvent deletion(COM_DELETE_TIME_LAPSE_VIDEO_EVENT,23,94,COM_UNAUTHORIZED);auto d=cloned(deletion);base(*d,23,94);CHECK(d->ret==COM_UNAUTHORIZED);
    ComStartJobEvent start(COM_START_JOB_EVENT,24,95,COM_GCODE_NOT_FOUND);auto s=cloned(start);base(*s,24,95);CHECK(s->ret==COM_GCODE_NOT_FOUND);
    done("list clones preserve counts, borrowed storage and operation errors");
}
void thumbnail(){
    for(auto bytes:{std::vector<char>{},std::vector<char>{'a',0,char(255),'z'}}){
        const auto expected=bytes;ComGetGcodeThumbEvent event(COM_GET_GCODE_THUMB_EVENT,25,96,COM_OK,bytes);CHECK(event.thumbData==expected && bytes.empty());
        std::unique_ptr<ComGetGcodeThumbEvent> copy(event.MoveClone());base(*copy,25,96);CHECK(copy->GetEventType()==COM_GET_GCODE_THUMB_EVENT && copy->ret==COM_OK && copy->thumbData==expected && event.thumbData.empty());
    }
    done("thumbnail move construction and move clone transfer empty and binary payloads");
}
void progress(){
    ComSendGcodeProgressEvent event(COM_SEND_GCODE_PROGRESS_EVENT,26,97,-0.5,123.75);auto p=cloned(event);base(*p,26,97);CHECK(p->now==-0.5 && p->total==123.75);
    ComSendGcodeProgressEvent cloud(COM_SEND_GCODE_PROGRESS_EVENT,17.25,0);auto c=cloned(cloud);base(*c,ComInvalidId,ComInvalidCommandId);CHECK(c->now==17.25 && c->total==0);
    ComSendGcodeFinishEvent local(COM_SEND_GCODE_FINISH_EVENT,27,98,COM_ABORTED_BY_USER);auto l=cloned(local);base(*l,27,98);CHECK(l->ret==COM_ABORTED_BY_USER && l->errorMap.empty());
    std::map<std::string,ComCloundJobErrno> errors{{"owned-printer-one",COM_CLOUND_JOB_DEVICE_BUSY},{"owned-printer-two",COM_CLOUND_JOB_DEVICE_NOT_FOUND}};
    ComSendGcodeFinishEvent multi(COM_SEND_GCODE_FINISH_EVENT,errors,COM_ERROR);auto m=cloned(multi);errors.clear();multi.errorMap.clear();base(*m,ComInvalidId,ComInvalidCommandId);CHECK(m->ret==COM_ERROR && m->errorMap.size()==2 && m->errorMap.at("owned-printer-one")==COM_CLOUND_JOB_DEVICE_BUSY && m->errorMap.at("owned-printer-two")==COM_CLOUND_JOB_DEVICE_NOT_FOUND);
    done("progress and finish clones preserve counters, invalid cloud IDs and independent error maps");
}
void owned_values(){
    ComWanDevMaintainEvent maintain(COM_WAN_DEV_MAINTAIN_EVENT,true,false,COM_ERROR);auto m=cloned(maintain);CHECK(m->login && !m->online && m->ret==COM_ERROR);
    com_user_profile_t profile{"owned-user-id","owned-nickname","owned-image-url","owned-email"};ComGetUserProfileEvent user(COM_GET_USER_PROFILE_EVENT,profile,COM_OK);auto u=cloned(user);profile.uid="changed";user.userProfile.email="changed";CHECK(u->userProfile.uid=="owned-user-id" && u->userProfile.nickname=="owned-nickname" && u->userProfile.headImgUrl=="owned-image-url" && u->userProfile.email=="owned-email" && u->ret==COM_OK);
    com_token_data_t token{3713,"owned-access-token","owned-refresh-token",127};ComRefreshTokenEvent refresh(COM_REFRESH_TOKEN_EVENT,token,COM_UNAUTHORIZED);auto t=cloned(refresh);token.accessToken="changed";refresh.tokenData.refreshToken="changed";CHECK(t->tokenData.expiresIn==3713 && t->tokenData.startTime==127 && t->tokenData.accessToken=="owned-access-token" && t->tokenData.refreshToken=="owned-refresh-token" && t->ret==COM_UNAUTHORIZED);
    done("maintenance, profile and token clones own independent value payloads");
}
void bus(){
    const int64_t request=(int64_t{1}<<45)+73;std::string message="owned-message",response="owned-response",payload="owned-system-payload";
    ComBusRequestEvent base_event(COM_REPORT_MODEL_EVENT,request,message,COM_ERROR);auto b=cloned(base_event);CHECK(b->requestId==request && b->message==message && b->ret==COM_ERROR);
    ComBusGetRequestEvent get(COM_BUS_GET_REQUEST_EVENT,request+1,message,response,COM_OK);auto g=cloned(get);get.responseData="changed";CHECK(g->requestId==request+1 && g->responseData==response && g->message==message && g->ret==COM_OK);
    ComBusPostRequestEvent post(COM_BUS_POST_REQUEST_EVENT,request+2,message,503,COM_CONN_SEND_ERROR);auto p=cloned(post);message="changed";CHECK(p->requestId==request+2 && p->message=="owned-message" && p->code==503 && p->ret==COM_CONN_SEND_ERROR);
    ComConnSysNotifyEvent notify(COM_CONN_SYS_NOTIFY_EVENT,payload);auto n=cloned(notify);payload="changed";notify.payload="also changed";CHECK(n->payload=="owned-system-payload");
    std::set<wxEventType> types{COM_CONNECTION_READY_EVENT,COM_CONNECTION_EXIT_EVENT,COM_WAN_DEV_INFO_UPDATE_EVENT,COM_DEV_DETAIL_UPDATE_EVENT,COM_GET_DEV_GCODE_LIST_EVENT,COM_GET_GCODE_THUMB_EVENT,COM_GET_TIME_LAPSE_VIDEO_LIST_EVENT,COM_DELETE_TIME_LAPSE_VIDEO_EVENT,COM_START_JOB_EVENT,COM_SEND_GCODE_PROGRESS_EVENT,COM_SEND_GCODE_FINISH_EVENT,COM_WAN_DEV_MAINTAIN_EVENT,COM_GET_USER_PROFILE_EVENT,COM_REFRESH_TOKEN_EVENT,COM_ADD_PRINT_LIST_MODEL_EVENT,COM_REMOVE_PRINT_LIST_MODEL_EVENT,COM_REPORT_MODEL_EVENT,COM_BUS_GET_REQUEST_EVENT,COM_BUS_POST_REQUEST_EVENT,COM_CONN_SYS_NOTIFY_EVENT};CHECK(types.size()==20 && !types.count(wxEVT_NULL));
    done("bus clones preserve wide IDs, response/code values and independent strings; event types are distinct");
}
}
int main(){try{pointers();lists();thumbnail();progress();owned_values();bus();std::printf("PASS events cases=%u assertions=%u\n",cases,checks);return 0;}catch(const std::exception &error){std::fprintf(stderr,"FAIL events: %s\n",error.what());return 1;}}
