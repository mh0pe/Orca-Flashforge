// Typed external collaborators. No target command method is implemented here.
#include "fixture.hpp"
#include "allocation_fault.hpp"
#include "MultiComMgr.hpp"
#include "ComWanConn.hpp"
#include <algorithm>
#include <cstdio>
#include <cstring>
#include <stdexcept>
namespace fixture {
unsigned assertions = 0, cases = 0;
State state;
fnet::FlashNetworkIntfc *managerNetwork = nullptr;
void require(bool condition, const char *expression, int line)
{ ++assertions; if (!condition) throw std::runtime_error(std::to_string(line) + ": " + expression); }
void State::reset() { CHECK(liveObjects == 0); *this = State{}; }
void finishCase(const char *description) { CHECK(state.liveObjects == 0); ++cases; std::printf("PASS %s\n", description); }
char *copy(const char *value) { char *p = new char[std::strlen(value) + 1]; std::strcpy(p, value); return p; }
void lan(const char *op, const char *ip, unsigned short port, const char *serial, const char *check, int timeout)
{
    ++state.calls; state.route = "lan"; state.operation = op;
    state.arguments = {ip, serial, check}; state.argumentPointers = {ip, serial, check}; state.port = port; state.timeout = timeout;
}
void cloud(const char *op, const char *client, const char *access, const char *device, int timeout)
{
    ++state.calls; state.route = "cloud"; state.operation = op;
    state.arguments = {client, access, device}; state.argumentPointers = {client, access, device};
    state.initialCloudArguments = state.arguments; state.initialCloudArgumentPointers = state.argumentPointers; state.timeout = timeout;
}
void wan(const char *op, const char *topic)
{ ++state.wanCalls; state.route = "wan"; state.operation = op; state.arguments = {topic}; state.argumentPointers = {topic}; }
fnet_dev_product_t *newProduct() { ++state.liveObjects; return state.lastProduct = new fnet_dev_product_t{1,2,3,4,5,6}; }
fnet_dev_detail_t *newDetail()
{ auto p = new fnet_dev_detail_t{}; p->pid = 173; p->printProgress = .375; ++state.liveObjects; return state.lastDetail = p; }
int product(const char *ip, unsigned short port, const char *serial, const char *check, fnet_dev_product_t **out, int timeout)
{ lan("product", ip, port, serial, check, timeout); if (state.result == FNET_OK) *out = newProduct(); return state.result; }
int detail(const char *ip, unsigned short port, const char *serial, const char *check, fnet_dev_detail_t **out, int timeout)
{ lan("detail", ip, port, serial, check, timeout); if (state.result == FNET_OK) *out = newDetail(); return state.result; }
int productDetail(const char *client, const char *access, const char *dev, fnet_dev_product_t **product, fnet_dev_detail_t **detail, int timeout)
{ cloud("product-detail", client, access, dev, timeout); if (state.result == FNET_OK) { *product = newProduct(); *detail = newDetail(); } return state.result; }
void freeProduct(fnet_dev_product_t *p) { CHECK(p == state.lastProduct); delete p; ++state.productFrees; --state.liveObjects; state.lastProduct = nullptr; }
void freeDetail(const fnet_dev_detail_t *p) { CHECK(p == state.lastDetail); delete p; ++state.detailFrees; --state.liveObjects; state.lastDetail = nullptr; }
void listResult(fnet_gcode_data_t **out, int *count)
{
    *count = state.listCount; *out = new fnet_gcode_data_t[std::max(1,*count)]{};
    for (int i=0;i<*count;++i) { (*out)[i].printingTime=i+.5; (*out)[i].totalFilamentWeight=i+2.75; }
    state.lastList=*out; ++state.liveObjects;
}
int lanList(const char *ip,unsigned short port,const char *serial,const char *check,fnet_gcode_data_t **out,int *count,int timeout)
{ lan("gcode-list",ip,port,serial,check,timeout); if(state.result==FNET_OK)listResult(out,count); return state.result; }
int cloudList(const char *client,const char *access,const char *dev,fnet_gcode_data_t **out,int *count,int timeout)
{ cloud("gcode-list",client,access,dev,timeout); if(state.result==FNET_OK)listResult(out,count); return state.result; }
void freeList(fnet_gcode_data_t *p,int count)
{ CHECK(p==state.lastList && count==state.listCount); delete[] p; ++state.listFrees; --state.liveObjects; state.lastList=nullptr; }
int videos(const char *client,const char *access,const char *dev,int limit,fnet_time_lapse_video_data_t **out,int *count,int timeout)
{
    cloud("videos",client,access,dev,timeout); state.limit=limit;
    if(state.result==FNET_OK) { *count=state.listCount; *out=new fnet_time_lapse_video_data_t[std::max(1,*count)]{};
        for(int i=0;i<*count;++i) { (*out)[i].width=1920+i; (*out)[i].height=1080+i; } state.lastVideos=*out; ++state.liveObjects; }
    return state.result;
}
void freeVideos(fnet_time_lapse_video_data_t *p,int count)
{ CHECK(p==state.lastVideos && count==state.listCount); delete[] p; ++state.videoFrees; --state.liveObjects; state.lastVideos=nullptr; }
int deleteVideos(const char *client,const char *access,const char **ids,int count,int timeout)
{
    ++state.calls; state.route="cloud"; state.operation="delete-videos"; state.arguments={client,access}; state.argumentPointers={client,access};
    state.timeout=timeout; state.jobIds.clear(); for(int i=0;i<count;++i)state.jobIds.emplace_back(ids[i]);
    if(state.throwDeletingVideos)throw InjectedFailure{}; return state.result;
}
void fileResult(fnet_file_data_t **out)
{ *out=new fnet_file_data_t{new char[std::max(std::size_t{1},state.bytes.size())],unsigned(state.bytes.size())};
  if(!state.bytes.empty())std::memcpy((*out)->data,state.bytes.data(),state.bytes.size()); ++state.liveObjects; }
void freeFile(fnet_file_data_t *p)
{ CHECK(p!=nullptr); delete[] p->data; delete p; ++state.fileFrees; --state.liveObjects; }
int thumb(const char *ip,unsigned short port,const char *serial,const char *check,const char *name,fnet_file_data_t **out,int timeout)
{
    lan("thumb",ip,port,serial,check,timeout); state.arguments.emplace_back(name);
    if(state.throwBeforeThumbResult)throw InjectedFailure{};
    if(state.result==FNET_OK)fileResult(out); if(state.failAllocationAfterFileResult)allocation_fault::arm(0); return state.result;
}
int download(const char *url,fnet_file_data_t **out,fnet_progress_callback_t callback,void *data,int connectTimeout,int timeout)
{
    CHECK(callback==nullptr && data==nullptr); ++state.calls; state.route="download"; state.operation="thumb";
    state.arguments={url}; state.connectTimeout=connectTimeout; state.timeout=timeout;
    if(state.result==FNET_OK)fileResult(out); return state.result;
}
int startJob(const char *ip,unsigned short port,const char *serial,const char *check,const fnet_local_job_data_t *value,int timeout)
{ lan("start-job",ip,port,serial,check,timeout); CHECK(value && bool(state.job)); state.job(*value); return state.result; }
int addJob(const char *client,const char *access,const char *dev,const fnet_local_job_data_t *value,fnet_add_job_result_t **out,int timeout)
{
    cloud("add-job",client,access,dev,timeout); CHECK(value && bool(state.job)); state.job(*value);
    if(state.result==FNET_OK) { *out=new fnet_add_job_result_t{copy("new-job-id"),copy("new-thumb-url")}; state.liveJobResult=*out; ++state.liveObjects; }
    if(state.failAllocationAfterJobResult)allocation_fault::arm(0); return state.result;
}
void freeJob(fnet_add_job_result_t *p)
{ CHECK(p==state.liveJobResult); delete[] p->jobId; delete[] p->thumbUrl; delete p; ++state.jobFrees; --state.liveObjects; state.liveJobResult=nullptr; }
int sendGcode(const char *ip,unsigned short port,const char *serial,const char *check,const fnet_send_gcode_data_t *value,int timeout)
{
    lan("send-gcode",ip,port,serial,check,timeout); CHECK(value && bool(state.send)); state.send(*value);
    if(state.result!=FNET_OK)return state.result;
    for(auto [now,total]:state.progress) { int result=value->callback(now,total,value->callbackData); state.callbackResults.push_back(result); if(result)return FNET_ABORTED_BY_CALLBACK; }
    return FNET_OK;
}
#define LAN_CONTROL(Type, field, method) \
int method(const char *ip,unsigned short port,const char *serial,const char *check,const Type *value,int timeout) \
{ lan(#field,ip,port,serial,check,timeout); CHECK(value && bool(state.field)); state.field(*value); return state.result; }
LAN_CONTROL(fnet_temp_ctrl_t,temp,temperature)
LAN_CONTROL(fnet_light_ctrl_t,light,light)
LAN_CONTROL(fnet_air_filter_ctrl_t,air,air)
LAN_CONTROL(fnet_clear_fan_ctrl_t,clear,clear)
LAN_CONTROL(fnet_move_ctrl_t,move,move)
LAN_CONTROL(fnet_extrude_ctrl_t,extrude,extrude)
LAN_CONTROL(fnet_matl_station_ctrl_t,station,station)
LAN_CONTROL(fnet_indep_matl_ctrl_t,independent,independent)
LAN_CONTROL(fnet_print_ctrl_t,print,print)
LAN_CONTROL(fnet_job_ctrl_t,jobControl,jobControl)
LAN_CONTROL(fnet_state_ctrl_t,stateControl,stateControl)
LAN_CONTROL(fnet_error_code_ctrl_t,error,error)
LAN_CONTROL(fnet_plate_detect_ctrl_t,plate,plate)
LAN_CONTROL(fnet_first_layer_detect_ctrl_t,firstLayer,firstLayer)
LAN_CONTROL(fnet_matl_station_config_t,stationConfig,stationConfig)
LAN_CONTROL(fnet_indep_matl_config_t,independentConfig,independentConfig)
#undef LAN_CONTROL
int homing(const char *ip,unsigned short port,const char *serial,const char *check,int timeout)
{ lan("homing",ip,port,serial,check,timeout); return state.result; }
void destroySingletons() { delete MultiComMgr::inst(); delete ComWanConn::inst(); }
}
namespace fnet {
FlashNetworkIntfc::FlashNetworkIntfc(const char *,const char *,const fnet_log_settings_t &)
#include "network_initializers.inc"
{
    getLanDevProduct=fixture::product; freeDevProduct=fixture::freeProduct;
    getLanDevDetail=fixture::detail; freeDevDetail=fixture::freeDetail; getWanDevProductDetail=fixture::productDetail;
    getLanDevGcodeList=fixture::lanList; getWanDevGcodeList=fixture::cloudList; freeGcodeList=fixture::freeList;
    getWanDevTimeLapseVideoList=fixture::videos; freeTimeLapseVideoList=fixture::freeVideos; deleteTimeLapseVideo=fixture::deleteVideos;
    getLanDevGcodeThumb=fixture::thumb; downloadFileMem=fixture::download; freeFileData=fixture::freeFile;
    lanDevStartJob=fixture::startJob; wanDevAddJob=fixture::addJob; freeAddJobResult=fixture::freeJob; lanDevSendGcode=fixture::sendGcode;
    ctrlLanDevTemp=fixture::temperature; ctrlLanDevLight=fixture::light; ctrlLanDevAirFilter=fixture::air; ctrlLanDevClearFan=fixture::clear;
    ctrlLanDevMove=fixture::move; ctrlLanDevExtrude=fixture::extrude; ctrlLanDevHoming=fixture::homing;
    ctrlLanDevMatlStation=fixture::station; ctrlLanDevIndepMatl=fixture::independent; ctrlLanDevPrint=fixture::print;
    ctrlLanDevJob=fixture::jobControl; ctrlLanDevState=fixture::stateControl; ctrlLanDevErrorCode=fixture::error;
    ctrlLanDevPlateDetect=fixture::plate; ctrlLanDevFirstLayerDetect=fixture::firstLayer;
    configLanDevMatlStation=fixture::stationConfig; configLanDevIndepMatl=fixture::independentConfig;
}
FlashNetworkIntfc::~FlashNetworkIntfc()=default;
}
namespace Slic3r { namespace GUI {
MultiComMgr::MultiComMgr()
    :m_idNum(0),m_login(false),m_httpOnline(false),m_connOnline(false),m_connFirstConnected(false),m_blockCommandFailedUpdate(false),m_threadExitEvent(false) {}
fnet::FlashNetworkIntfc *MultiComMgr::networkIntfc() { return fixture::managerNetwork; }
ComWanConn::ComWanConn():m_networkIntfc(nullptr),m_conn(nullptr),m_threadPool(1,1),m_threadExitEvent(false) {}
ComErrno ComWanConn::sendStartJob(const char *topic,const fnet_local_job_data_t &value)
{
    fixture::wan("start-job",topic); CHECK(fixture::state.liveJobResult && bool(fixture::state.job));
    CHECK(value.jobId==fixture::state.liveJobResult->jobId && value.thumbUrl==fixture::state.liveJobResult->thumbUrl);
    fixture::state.job(value); return fixture::state.wanResult;
}
#define WAN_CONTROL(Type, field, method) \
ComErrno ComWanConn::method(const char *topic,const Type &value) \
{ fixture::wan(#field,topic); CHECK(bool(fixture::state.field)); fixture::state.field(value); return fixture::state.wanResult; }
WAN_CONTROL(fnet_temp_ctrl_t,temp,sendTempCtrl)
WAN_CONTROL(fnet_light_ctrl_t,light,sendLightCtrl)
WAN_CONTROL(fnet_air_filter_ctrl_t,air,sendAirFilterCtrl)
WAN_CONTROL(fnet_clear_fan_ctrl_t,clear,sendClearFanCtrl)
WAN_CONTROL(fnet_move_ctrl_t,move,sendMoveCtrl)
WAN_CONTROL(fnet_extrude_ctrl_t,extrude,sendExtrudeCtrl)
WAN_CONTROL(fnet_matl_station_ctrl_t,station,sendMatlStationCtrl)
WAN_CONTROL(fnet_indep_matl_ctrl_t,independent,sendIndepMatlCtrl)
WAN_CONTROL(fnet_print_ctrl_t,print,sendPrintCtrl)
WAN_CONTROL(fnet_job_ctrl_t,jobControl,sendJobCtrl)
WAN_CONTROL(fnet_state_ctrl_t,stateControl,sendStateCtrl)
WAN_CONTROL(fnet_error_code_ctrl_t,error,sendErrorCodeCtrl)
WAN_CONTROL(fnet_plate_detect_ctrl_t,plate,sendPlateDetectCtrl)
WAN_CONTROL(fnet_first_layer_detect_ctrl_t,firstLayer,sendFirstLayerDetectCtrl)
WAN_CONTROL(fnet_camera_stream_ctrl_t,camera,sendCameraStreamCtrl)
WAN_CONTROL(fnet_matl_station_config_t,stationConfig,sendMatlStationConfig)
WAN_CONTROL(fnet_indep_matl_config_t,independentConfig,sendIndepMatlConfig)
#undef WAN_CONTROL
ComErrno ComWanConn::sendHomingCtrl(const char *topic) { fixture::wan("homing",topic); return fixture::state.wanResult; }
}}
