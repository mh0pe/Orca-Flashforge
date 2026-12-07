#include "fixture.hpp"
#include <algorithm>
#include <wx/image.h>

namespace choice_fixture {
std::vector<AssetRecord> creations, rescales;
unsigned asset_generation=0;
static std::map<const ScalableBitmap*,AssetRecord> catalog;
std::array<unsigned char,3> asset_color(const std::string& name,unsigned generation) {
    static const std::array<std::string,12> names{
        "ff_check_on","ff_check_off","ff_check_on_hover","ff_check_off_hover","ff_check_on_press","ff_check_off_press",
        "radio_on","radio_off","radio_true_normal","radio_true_hover","radio_false_normal","radio_false_hover"};
    const auto found=std::find(names.begin(),names.end(),name);
    if (found==names.end() || generation>1) throw std::runtime_error("Unexpected asset request: "+name);
    const unsigned index=unsigned(found-names.begin());
    return {static_cast<unsigned char>(31+17*index+7*generation),
            static_cast<unsigned char>(41+13*index+9*generation),
            static_cast<unsigned char>(53+11*index+11*generation)};
}
static wxBitmap image_for(const AssetRecord& record) {
    const auto color=asset_color(record.name,record.generation);
    wxImage image(record.size.x,record.size.y);
    image.SetRGB(wxRect(wxPoint(0,0),record.size),color[0],color[1],color[2]);
    wxBitmap bitmap(image,24);
    if (!bitmap.IsOk()) throw std::runtime_error("Native asset bitmap creation failed");
    return bitmap;
}
}

// Three explicit external asset-collaborator definitions, with genuine original
// declarations and actual wxBitmap payloads. No wxExtensions.cpp coverage claim.
ScalableBitmap::ScalableBitmap(wxWindow* parent,const std::string& name,const int pixels,
    const bool grayscale,const bool resize,const bool bitmap2,const std::vector<std::string>& colors)
    : m_parent(parent),m_icon_name(name),m_px_cnt(pixels),m_grayscale(grayscale),m_resize(resize) {
    if (!parent || pixels<=0) throw std::runtime_error("Unexpected asset owner or size");
    const int side=pixels*int(choice_fixture::asset_generation+1);
    choice_fixture::AssetRecord record{this,parent,name,pixels,grayscale,resize,bitmap2,colors,
                                      choice_fixture::asset_generation,wxSize(side,side)};
    choice_fixture::catalog.emplace(this,record);
    choice_fixture::creations.push_back(record);
    m_bmp=choice_fixture::image_for(record);
}
wxSize ScalableBitmap::GetBmpSize() const {
    return choice_fixture::catalog.at(this).size;
}
void ScalableBitmap::msw_rescale() {
    auto& record=choice_fixture::catalog.at(this);
    record.generation=choice_fixture::asset_generation;
    const int side=record.requested_pixels*int(record.generation+1);
    record.size=wxSize(side,side);
    choice_fixture::rescales.push_back(record);
    m_bmp=choice_fixture::image_for(record);
}
