#pragma once
#include "UserNameCtrl.hpp"
#include "PasswordCtrl.hpp"
#include "VerifyCodeCtrl.hpp"
#include <array>
#include <stdexcept>

namespace login_fixture {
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
extern unsigned cases, assertions;
void require(bool condition, const char* expression, int line);
#define CHECK(...) ::login_fixture::require(bool((__VA_ARGS__)), #__VA_ARGS__, __LINE__)
std::array<unsigned char, 3> icon_color(const std::string& name);
}
