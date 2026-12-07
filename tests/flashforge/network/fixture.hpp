#pragma once
#include "FlashNetworkIntfc.h"

struct PluginState {
    int init_calls;
    int version_calls;
    int uninit_calls;
    const char *server;
    const fnet_log_settings_t *settings;
    const char *directory;
    int hours;
    fnet_log_level_t level;
};
