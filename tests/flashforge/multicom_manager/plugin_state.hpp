#pragma once
#include "FlashNetwork.h"

// The only substitute is the external proprietary C ABI, loaded by the original
// FlashNetworkIntfc. These plain snapshots are synchronized inside the plugin.
struct ManagerPluginState {
    int init_calls, uninit_calls, user_agent_calls, product_calls, detail_calls;
    int product_frees, detail_frees, list_calls, list_frees, profile_calls;
    int live_products, live_details, live_lists, invalid_frees;
    int hours, level, last_port, last_timeout;
    char server[1024], directory[1024], user_agent[512];
    char serial[128], ip[64], check_code[128];
};
