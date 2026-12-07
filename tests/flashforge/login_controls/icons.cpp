#include "fixture.hpp"
#include <wx/image.h>

namespace login_fixture {
std::vector<IconCall> icon_calls;
std::array<unsigned char, 3> icon_color(const std::string& name) {
    if (name == "login-usr") return {221,17,31};
    if (name == "login-lock") return {17,193,37};
    if (name == "login-verify") return {23,61,223};
    if (name == "login-eye-off") return {191,29,173};
    if (name == "login-eye-on") return {37,181,211};
    throw std::runtime_error("Unexpected icon resource request: " + name);
}
}

// The only production collaborator in this suite. This is the existing global
// declaration from the original wxExtensions.hpp, including every argument.
// Real wxImage/wxBitmap objects are returned; bitmap/window APIs are not mocked.
wxBitmap create_scaled_bitmap(const std::string& name, wxWindow* window, const int pixels,
    const bool grayscale, const std::string& new_color, const bool menu_bitmap, const bool resize,
    const bool bitmap2, const std::vector<std::string>& array_new_color) {
    login_fixture::icon_calls.push_back({name,window,pixels,grayscale,new_color,menu_bitmap,resize,bitmap2,array_new_color});
    if (pixels <= 0) throw std::runtime_error("Nonpositive icon size");
    const auto color=login_fixture::icon_color(name);
    wxImage image(pixels,pixels);
    image.SetRGB(wxRect(0,0,pixels,pixels),color[0],color[1],color[2]);
    wxBitmap bitmap(image,24);
    if (!bitmap.IsOk()) throw std::runtime_error("Native wxBitmap creation failed");
    return bitmap;
}
