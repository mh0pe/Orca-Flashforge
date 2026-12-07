#pragma once
#include "FFCheckBox.hpp"
#include "RadioBox.hpp"
#include <array>
#include <map>
#include <stdexcept>

namespace choice_fixture {
struct AssetRecord {
    const ScalableBitmap* object;
    wxWindow* owner;
    std::string name;
    int requested_pixels;
    bool grayscale, resize, bitmap2;
    std::vector<std::string> colors;
    unsigned generation;
    wxSize size;
};
extern std::vector<AssetRecord> creations, rescales;
extern unsigned asset_generation;
std::array<unsigned char,3> asset_color(const std::string& name,unsigned generation);
extern unsigned cases, assertions;
void require(bool condition,const char* expression,int line);
#define CHECK(...) ::choice_fixture::require(bool((__VA_ARGS__)),#__VA_ARGS__,__LINE__)
}
