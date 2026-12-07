#pragma once
#include <memory>
#include <stdexcept>
#include "slic3r/GUI/Widgets/StaticBox.hpp"

namespace static_box_fixture {
extern unsigned cases, assertions;
void require(bool condition, const char* expression, int line);
}
#define CHECK(...) ::static_box_fixture::require(bool((__VA_ARGS__)), #__VA_ARGS__, __LINE__)
