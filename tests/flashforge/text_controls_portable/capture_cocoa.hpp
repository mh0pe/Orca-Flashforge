#pragma once
#include <wx/image.h>
#include <wx/window.h>

// Read the fixture's own visible native window; retain original captured pixels.
using CaptureCheck = void (*)(bool, const char*);
wxImage CaptureCocoaControl(wxWindow& control, const char* filename, CaptureCheck check);
