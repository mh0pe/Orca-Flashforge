#include "capture_cocoa.hpp"
#import <Cocoa/Cocoa.h>
#import <CoreGraphics/CoreGraphics.h>
#include <cmath>
#include <cstdio>
#include <fstream>
#include <signal.h>
#include <string>
#include <unistd.h>

namespace {
CGRect window_bounds(CGWindowID window, CaptureCheck check)
{
    CFArrayRef info = CGWindowListCopyWindowInfo(kCGWindowListOptionIncludingWindow, window);
    check(info && CFArrayGetCount(info) == 1, "one actual WindowServer window for capture");
    CFDictionaryRef details = static_cast<CFDictionaryRef>(CFArrayGetValueAtIndex(info, 0));
    auto owner_value = static_cast<CFNumberRef>(CFDictionaryGetValue(details, kCGWindowOwnerPID));
    auto visible_value = static_cast<CFBooleanRef>(CFDictionaryGetValue(details, kCGWindowIsOnscreen));
    auto rect_value = static_cast<CFDictionaryRef>(CFDictionaryGetValue(details, kCGWindowBounds));
    int owner = -1;
    CGRect bounds = CGRectZero;
    const bool have_owner = owner_value && CFNumberGetValue(owner_value, kCFNumberIntType, &owner);
    const bool visible = visible_value && CFBooleanGetValue(visible_value);
    const bool have_bounds = rect_value && CGRectMakeWithDictionaryRepresentation(rect_value, &bounds);
    CFRelease(info);
    check(have_owner && owner == getpid(), "capture window belongs to this fixture process");
    check(visible, "capture window is actually on screen");
    check(have_bounds && bounds.size.width > 0 && bounds.size.height > 0,
          "WindowServer supplies positive screen-space bounds");
    return bounds;
}
}

wxImage CaptureCocoaControl(wxWindow& control, const char* filename, CaptureCheck check)
{
    @autoreleasepool {
        NSView* view = static_cast<NSView*>(control.GetHandle());
        NSWindow* window = view ? [view window] : nil;
        check(window && [window isVisible] && control.IsShownOnScreen(),
              "native capture target is a visible Cocoa window");
        const CGWindowID window_id = static_cast<CGWindowID>([window windowNumber]);
        const CGRect before = window_bounds(window_id, check);
        const wxPoint origin = control.ClientToScreen(wxPoint(0, 0));
        const wxSize size = control.GetClientSize();
        check(size.x > 0 && size.y > 0, "capture target has positive client dimensions");

        bool preflight = false;
        if (@available(macOS 10.15, *)) preflight = CGPreflightScreenCaptureAccess();
        std::printf("MAC_CAPTURE window=%u owner=%d preflight=%d bounds=%.3f,%.3f,%.3f,%.3f client=%d,%d,%d,%d\n",
            window_id, getpid(), preflight, before.origin.x, before.origin.y,
            before.size.width, before.size.height, origin.x, origin.y, size.x, size.y);

        // The system tool captures this one visible WindowServer window. It
        // does not invoke the widget's paint callback or change OS consent.
        const std::string whole_name = std::string(filename) + ".window.png";
        NSString* whole_path = [[NSFileManager defaultManager].currentDirectoryPath
            stringByAppendingPathComponent:[NSString stringWithUTF8String:whole_name.c_str()]];
        NSTask* task = [[[NSTask alloc] init] autorelease];
        NSPipe* errors = [NSPipe pipe];
        [task setExecutableURL:[NSURL fileURLWithPath:@"/usr/sbin/screencapture"]];
        [task setArguments:@[@"-x", @"-o", @"-l",
            [NSString stringWithFormat:@"%u", window_id], @"-t", @"png", whole_path]];
        [task setStandardOutput:[NSFileHandle fileHandleWithNullDevice]];
        [task setStandardError:errors];
        NSError* launch_error = nil;
        const bool launched = [task launchAndReturnError:&launch_error];
        if (!launched) std::fprintf(stderr, "MAC_CAPTURE launch: %s\n",
            [[launch_error localizedDescription] UTF8String]);
        check(launched, "native screenshot executable launched");
        NSDate* deadline = [NSDate dateWithTimeIntervalSinceNow:10.0];
        while ([task isRunning] && [deadline timeIntervalSinceNow] > 0)
            [[NSRunLoop currentRunLoop] runUntilDate:[NSDate dateWithTimeIntervalSinceNow:0.01]];
        const bool timed_out = [task isRunning];
        if (timed_out) kill([task processIdentifier], SIGKILL);
        [task waitUntilExit];
        NSData* stderr_data = [[errors fileHandleForReading] readDataToEndOfFile];
        NSString* stderr_text = [[[NSString alloc] initWithData:stderr_data encoding:NSUTF8StringEncoding] autorelease];
        std::fprintf(stderr, "MAC_CAPTURE status=%d timeout=%d stderr=%s\n",
            [task terminationStatus], timed_out, stderr_text ? [stderr_text UTF8String] : "");
        check(!timed_out, "native screenshot completed within its deadline");
        check([task terminationStatus] == 0,
              "native screenshot succeeded; OS consent may be required if capture is denied");

        const CGRect after = window_bounds(window_id, check);
        check(CGRectEqualToRect(before, after) && control.ClientToScreen(wxPoint(0, 0)) == origin
              && control.GetClientSize() == size, "window and client geometry stayed fixed during capture");
        wxImage whole(wxString::FromUTF8(whole_name.c_str()), wxBITMAP_TYPE_PNG);
        check(whole.IsOk(), "system screenshot produced a readable native PNG");
        const double scale_x = whole.GetWidth() / before.size.width;
        const double scale_y = whole.GetHeight() / before.size.height;
        const double native_scale = [window backingScaleFactor];
        check(std::fabs(scale_x - scale_y) < 0.01 && scale_x >= 1.0,
              "native image has a consistent point-to-pixel scale");
        check(std::fabs(scale_x - native_scale) < 0.01 || std::fabs(scale_x - 1.0) < 0.01,
              "native image scale matches Cocoa backing pixels or logical pixels");
        const wxRect crop(static_cast<int>(std::lround((origin.x - before.origin.x) * scale_x)),
                          static_cast<int>(std::lround((origin.y - before.origin.y) * scale_y)),
                          static_cast<int>(std::lround(size.x * scale_x)),
                          static_cast<int>(std::lround(size.y * scale_y)));
        check(crop.x >= 0 && crop.y >= 0 && crop.width > 0 && crop.height > 0
              && crop.GetRight() < whole.GetWidth() && crop.GetBottom() < whole.GetHeight(),
              "exact client crop lies entirely inside the captured native window");
        std::printf("MAC_CAPTURE pixels=%d,%d scale=%.6f crop=%d,%d,%d,%d\n",
            whole.GetWidth(), whole.GetHeight(), scale_x, crop.x, crop.y, crop.width, crop.height);
        std::ofstream geometry(std::string(filename) + ".geometry.json");
        geometry << "{\n  \"backend\": \"macOS screencapture own visible window\",\n"
            << "  \"window_id\": " << window_id << ",\n  \"owner_pid\": " << getpid()
            << ",\n  \"screen_capture_preflight\": " << (preflight ? "true" : "false")
            << ",\n  \"pixel_scale\": " << scale_x
            << ",\n  \"window_pixels\": [" << whole.GetWidth() << ", " << whole.GetHeight()
            << "],\n  \"client_crop_pixels\": [" << crop.x << ", " << crop.y << ", "
            << crop.width << ", " << crop.height << "]\n}\n";
        geometry.close();
        check(static_cast<bool>(geometry), "capture geometry receipt written");
        wxImage image = whole.GetSubImage(crop);
        // Retain native pixels without rescaling. The fixture uses this
        // explicit logical height only to exclude its existing 40-point footer.
        image.SetOption("fftextctrl.logical_height", size.y);
        return image;
    }
}
