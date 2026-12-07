#pragma once
#include <memory>
#include <stdexcept>
#include "slic3r/GUI/FlashForge/DeviceFilterPopup.hpp"

namespace device_filter_fixture {
extern unsigned cases, assertions;
void require(bool condition,const char* expression,int line);
}
#define CHECK(...) ::device_filter_fixture::require(bool((__VA_ARGS__)), #__VA_ARGS__, __LINE__)
