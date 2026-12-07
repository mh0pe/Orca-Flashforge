#pragma once
#include <wx/string.h>
#include "FlashNetworkIntfc.h"
#include "MultiComDef.hpp"
#include <functional>
#include <string>
#include <vector>
namespace fixture {
using namespace Slic3r::GUI;
extern unsigned assertions, cases;
void require(bool condition, const char *expression, int line);
#define CHECK(expression) ::fixture::require(bool(expression), #expression, __LINE__)
struct State {
    int result = FNET_OK;
    ComErrno wanResult = COM_OK;
    std::string operation, route;
    std::vector<std::string> arguments, initialCloudArguments;
    std::vector<const char *> argumentPointers, initialCloudArgumentPointers;
    unsigned short port = 0;
    int timeout = 0, connectTimeout = 0, limit = 0, calls = 0, wanCalls = 0, listCount = 2;
    int liveObjects = 0, productFrees = 0, detailFrees = 0, listFrees = 0, videoFrees = 0, fileFrees = 0, jobFrees = 0;
    bool failAllocationAfterFileResult = false, failAllocationAfterJobResult = false;
    bool throwBeforeThumbResult = false, throwDeletingVideos = false;
    std::vector<char> bytes{'A', '\0', char(0xff), 'Z'};
    std::vector<std::string> jobIds;
    fnet_dev_product_t *lastProduct = nullptr;
    fnet_dev_detail_t *lastDetail = nullptr;
    fnet_gcode_data_t *lastList = nullptr;
    fnet_time_lapse_video_data_t *lastVideos = nullptr;
    fnet_add_job_result_t *liveJobResult = nullptr;
    std::vector<std::pair<long long, long long>> progress;
    std::vector<int> callbackResults;
    std::function<void(const fnet_local_job_data_t &)> job;
    std::function<void(const fnet_send_gcode_data_t &)> send;
    std::function<void(const fnet_temp_ctrl_t &)> temp;
    std::function<void(const fnet_light_ctrl_t &)> light;
    std::function<void(const fnet_air_filter_ctrl_t &)> air;
    std::function<void(const fnet_clear_fan_ctrl_t &)> clear;
    std::function<void(const fnet_move_ctrl_t &)> move;
    std::function<void(const fnet_extrude_ctrl_t &)> extrude;
    std::function<void(const fnet_matl_station_ctrl_t &)> station;
    std::function<void(const fnet_indep_matl_ctrl_t &)> independent;
    std::function<void(const fnet_print_ctrl_t &)> print;
    std::function<void(const fnet_job_ctrl_t &)> jobControl;
    std::function<void(const fnet_state_ctrl_t &)> stateControl;
    std::function<void(const fnet_error_code_ctrl_t &)> error;
    std::function<void(const fnet_plate_detect_ctrl_t &)> plate;
    std::function<void(const fnet_first_layer_detect_ctrl_t &)> firstLayer;
    std::function<void(const fnet_camera_stream_ctrl_t &)> camera;
    std::function<void(const fnet_matl_station_config_t &)> stationConfig;
    std::function<void(const fnet_indep_matl_config_t &)> independentConfig;
    void reset();
};
extern State state;
extern fnet::FlashNetworkIntfc *managerNetwork;
void finishCase(const char *description);
void destroySingletons();
struct InjectedFailure {};
}
