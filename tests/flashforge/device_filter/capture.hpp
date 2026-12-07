#pragma once
#include "fixture.hpp"
#include <cairo.h>
#include <chrono>
#include <cstdio>
#include <cstdlib>
#include <filesystem>
#include <functional>
#include <wx/app.h>
#include <wx/dcmemory.h>
#include <wx/dcscreen.h>
#include <wx/graphics.h>
#include <wx/image.h>
#include <wx/utils.h>

static void pump() {
    wxTheApp->Yield(true); wxTheApp->ProcessPendingEvents(); wxTheApp->ProcessIdle();
}
static void settle() { for (unsigned n=0;n<12;++n) { pump(); wxMilliSleep(5); } }
static bool until(const std::function<bool()>& condition,unsigned milliseconds=3000) {
    const auto deadline=std::chrono::steady_clock::now()+std::chrono::milliseconds(milliseconds);
    do { pump(); if (condition()) return true; wxMilliSleep(5); }
    while (std::chrono::steady_clock::now()<deadline);
    return condition();
}
static wxImage capture(wxWindow& control,const std::shared_ptr<unsigned>& count) {
    const unsigned before=*count;
    control.Refresh(); control.Update();
    CHECK(until([&]{return *count>before;}));
    // A paint callback can precede GTK's presentation of its backing surface.
    // Process the native frame clock before observing the X11 screen pixels.
    settle();
    // A display round trip occurs through a genuine screen-to-memory blit.
    const wxPoint point=control.ClientToScreen(wxPoint(0,0)); const wxSize size=control.GetClientSize();
    CHECK(point.x>=0 && point.y>=0 && size.x>0 && size.y>0);
    wxBitmap bitmap(size.x,size.y,24); CHECK(bitmap.IsOk());
    wxScreenDC screen; wxMemoryDC destination(bitmap);
    wxGraphicsContext* graphics=screen.GetGraphicsContext();
    if (!graphics || !graphics->GetNativeContext())
        throw std::runtime_error("screen capture has no native Cairo context");
    auto* context=static_cast<cairo_t*>(graphics->GetNativeContext());
    if (cairo_status(context)!=CAIRO_STATUS_SUCCESS)
        throw std::runtime_error("screen capture has an invalid Cairo context");
    cairo_surface_t* surface=cairo_get_target(context);
    if (cairo_surface_status(surface)!=CAIRO_STATUS_SUCCESS)
        throw std::runtime_error("screen capture has an invalid Cairo target");
    cairo_surface_flush(surface);
    cairo_surface_mark_dirty(surface);
    CHECK(destination.Blit(0,0,size.x,size.y,&screen,point.x,point.y));
    destination.SelectObject(wxNullBitmap);
    wxImage image=bitmap.ConvertToImage(); CHECK(image.IsOk());
    const char* directory=std::getenv("BUTTON_CAPTURE_DIR"); CHECK(directory!=nullptr);
    std::filesystem::create_directories(directory);
    static unsigned serial=0; char filename[64];
    std::snprintf(filename,sizeof(filename),"%03u-window-%d.png",++serial,control.GetId());
    const auto path=std::filesystem::path(directory)/filename;
    CHECK(image.SaveFile(wxString::FromUTF8(path.string()),wxBITMAP_TYPE_PNG));
    return image;
}
