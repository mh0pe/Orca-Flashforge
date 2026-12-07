#pragma once
#include <wx/string.h>
#include "MultiComUtils.hpp"
#include <array>
#include <string>
#include <vector>

namespace fixture {
extern unsigned checks,cases;
void require(bool,const char *,int);
#define CHECK(expression) fixture::require(bool(expression),#expression,__LINE__)
enum FreeKind { Lan,Token,Profile,Bind,Mqtt,File,String,FreeKinds };
struct State {
    int result=FNET_OK;
    int calls=0,timeout=0,connect_timeout=0;
    int count=2,points=7;
    bool with_message=false,abort_callback=false,throw_callback=false;
    long fail_after=-1;
    std::string operation;
    std::vector<std::string> arguments;
    std::vector<const char*> argument_pointers;
    fnet_progress_callback_t callback=nullptr;
    void *callback_data=nullptr;
    std::array<int,FreeKinds> frees{};
    fnet_lan_dev_info_t *lan=nullptr;
    fnet_token_data_t *token=nullptr;
    fnet_user_profile_t *profile=nullptr;
    fnet_bind_account_relp_result_t *bind=nullptr;
    fnet_mqtt_config_t *mqtt=nullptr;
    fnet_file_data_t *file=nullptr;
    char *message=nullptr;
    std::vector<char> bytes{'a',0,char(255),'z'};
    void reset();
    void cleanup();
};
extern State state;
extern fnet::FlashNetworkIntfc *network;
extern time_t wall_time;
extern const std::string access,refresh,message_text;
fnet_lan_dev_info_t expected_lan(int);
void finish(const char *);
void dispose_manager();
namespace allocation {
void arm(long);
void disable();
bool triggered();
}
}
