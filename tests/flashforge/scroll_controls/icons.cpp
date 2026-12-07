#include "fixture.hpp"
#include <wx/image.h>

namespace button_fixture {
std::vector<IconCall> icon_calls;
std::array<unsigned char,3> icon_color(const std::string& name) {
    if (name=="fixture-normal") return {211,23,41};
    if (name=="fixture-hover") return {19,167,67};
    if (name=="fixture-press") return {37,59,211};
    if (name=="fixture-disable") return {171,31,181};
    throw std::runtime_error("Unexpected icon resource: "+name);
}
}

// Exact existing production declaration, including every defaulted argument.
// Only application asset loading is replaced; wxImage and wxBitmap are real.
wxBitmap create_scaled_bitmap(const std::string& name,wxWindow* window,const int pixels,
    const bool grayscale,const std::string& new_color,const bool menu_bitmap,const bool resize,
    const bool bitmap2,const std::vector<std::string>& array_new_color) {
    button_fixture::icon_calls.push_back({name,window,pixels,grayscale,new_color,menu_bitmap,resize,bitmap2,array_new_color});
    if (pixels<=0) throw std::runtime_error("Nonpositive requested icon size");
    const auto color=button_fixture::icon_color(name);
    wxImage image(pixels,pixels);
    image.SetRGB(wxRect(0,0,pixels,pixels),color[0],color[1],color[2]);
    wxBitmap bitmap(image,24);
    if (!bitmap.IsOk()) throw std::runtime_error("Native bitmap creation failed");
    return bitmap;
}
