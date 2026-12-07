"""Generate a complete typed fake *external* C ABI for the genuine loader."""
from pathlib import Path
import re

def generate(source, destination):
    header = (source / 'FlashNetwork.h').read_text()
    bindings = re.findall(r'^\s*INIT_FUNC_PTR\((\w+), (fnet_\w+)\);', (source / 'FlashNetworkIntfc.cpp').read_text(), re.M)
    prototypes = {}
    for pattern in (r'^FNET_API\s+(.+?)\s+(fnet_\w+)(\([^;]*?\));', r'^FNET_API\s+(.+?\*)\s*(fnet_\w+)(\([^;]*?\));'):
        for m in re.finditer(pattern, header, re.M):
            prototypes[m[2]] = m[1].strip() + ' ' + m[2] + m[3]
    prefix = r'''
#include "plugin_state.hpp"
#include <mutex>
#include <set>
#include <cstring>
#include <cstdio>
#include <cstdlib>
namespace {
std::mutex lock;
ManagerPluginState state{};
int init_result = FNET_OK, profile_result = FNET_ERROR;
std::set<void*> products, details, lists;
template<size_t N> void copy(char (&dst)[N], const char *src) {
    std::snprintf(dst, N, "%s", src ? src : "<null>");
}
void route(const char *ip, unsigned short port, const char *serial, const char *check, int timeout) {
    copy(state.ip, ip); copy(state.serial, serial); copy(state.check_code, check);
    state.last_port = port; state.last_timeout = timeout;
}
}
extern "C" void fixture_snapshot(ManagerPluginState *out) {
    std::lock_guard<std::mutex> guard(lock); *out=state;
}
extern "C" void fixture_init_result(int value) { std::lock_guard<std::mutex> guard(lock); init_result=value; }
extern "C" void fixture_profile_result(int value) { std::lock_guard<std::mutex> guard(lock); profile_result=value; }
'''
    bodies = {
      'fnet_initlize': '{ std::lock_guard<std::mutex> guard(lock); ++state.init_calls; copy(state.server,serverSettingsPath); copy(state.directory,logSettings->fileDir); state.hours=logSettings->expireHours; state.level=logSettings->level; return init_result; }',
      'fnet_uninitlize': '{ std::lock_guard<std::mutex> guard(lock); ++state.uninit_calls; }',
      'fnet_getVersion': '{ return "3.0.0"; }',
      'fnet_setUserAgent': '{ std::lock_guard<std::mutex> guard(lock); ++state.user_agent_calls; copy(state.user_agent,userAgent); }',
      'fnet_getLanDevProduct': '{ std::lock_guard<std::mutex> guard(lock); ++state.product_calls; route(ip,port,serialNumber,checkCode,msTimeout); *product=new fnet_dev_product_t{}; products.insert(*product); ++state.live_products; return FNET_OK; }',
      'fnet_getLanDevDetail': '{ std::lock_guard<std::mutex> guard(lock); ++state.detail_calls; route(ip,port,serialNumber,checkCode,msTimeout); *detail=new fnet_dev_detail_t{}; (*detail)->pid=173; (*detail)->printProgress=0.375; details.insert(*detail); ++state.live_details; return FNET_OK; }',
      'fnet_freeDevProduct': '{ std::lock_guard<std::mutex> guard(lock); if(!product)return; if(products.erase(product)!=1){++state.invalid_frees;return;} delete product; ++state.product_frees; --state.live_products; }',
      'fnet_freeDevDetail': '{ std::lock_guard<std::mutex> guard(lock); if(!detail)return; if(details.erase(const_cast<fnet_dev_detail_t*>(detail))!=1){++state.invalid_frees;return;} delete detail; ++state.detail_frees; --state.live_details; }',
      'fnet_getLanDevGcodeList': '{ std::lock_guard<std::mutex> guard(lock); ++state.list_calls; route(ip,port,serialNumber,checkCode,msTimeout); *gcodeCnt=2; *gcodeDatas=new fnet_gcode_data_t[2]{}; (*gcodeDatas)[0].printingTime=12.5; (*gcodeDatas)[1].printingTime=25.0; lists.insert(*gcodeDatas); ++state.live_lists; return FNET_OK; }',
      'fnet_freeGcodeList': '{ std::lock_guard<std::mutex> guard(lock); if(!gcodeDatas)return; if(gcodeCnt!=2||lists.erase(gcodeDatas)!=1){++state.invalid_frees;return;} delete[] gcodeDatas; ++state.list_frees; --state.live_lists; }',
      'fnet_freeTimeLapseVideoList': '{ if(videoDatas || videoCnt)std::abort(); }',
      'fnet_getUserProfile': '{ std::lock_guard<std::mutex> guard(lock); ++state.profile_calls; *profile=nullptr; return profile_result; }',
      'fnet_freeUserProfile': '{ if(profile)std::abort(); }',
    }
    if not bindings or any(name not in prototypes for _, name in bindings):
        raise RuntimeError('Incomplete actual network ABI signature census')
    for _, name in bindings:
        # An unplanned external call aborts. It cannot manufacture a successful
        # target result, valid output pointer or target branch observation.
        body = bodies.get(name, '{ std::fprintf(stderr,"UNPLANNED_ABI '+name+'\\n"); std::abort(); }')
        prefix += '\nextern "C" ' + prototypes[name] + ' ' + body + '\n'
    Path(destination).write_text(prefix)
    return [{'field':field,'symbol':name} for field,name in bindings]
