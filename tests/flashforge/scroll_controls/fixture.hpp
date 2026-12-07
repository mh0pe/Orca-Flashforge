#pragma once
#include "FFButton.hpp"
#include "slic3r/GUI/wxExtensions.hpp"
#include <array>
#include <stdexcept>

namespace button_fixture {
struct IconCall {
    std::string name;
    wxWindow* window;
    int pixels;
    bool grayscale;
    std::string new_color;
    bool menu_bitmap, resize, bitmap2;
    std::vector<std::string> array_new_color;
};
extern std::vector<IconCall> icon_calls;
std::array<unsigned char,3> icon_color(const std::string& name);
extern unsigned cases, assertions;
void require(bool condition,const char* expression,int line);
#define CHECK(...) ::button_fixture::require(bool((__VA_ARGS__)),#__VA_ARGS__,__LINE__)
}
