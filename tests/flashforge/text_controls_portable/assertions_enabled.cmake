# Require real SDK assertion symbols as well as enabled application headers.
# Overriding wxDEBUG_LEVEL in the fixture cannot repair a debug-disabled DLL.
include(CMakePushCheckState)
include(CheckCXXSourceCompiles)
cmake_push_check_state(RESET)
set(CMAKE_REQUIRED_INCLUDES ${wxWidgets_INCLUDE_DIRS})
set(CMAKE_REQUIRED_FLAGS "${wxWidgets_CXX_FLAGS}")
set(CMAKE_REQUIRED_LIBRARIES ${wxWidgets_LIBRARIES})
foreach(definition IN LISTS wxWidgets_DEFINITIONS)
    list(APPEND CMAKE_REQUIRED_DEFINITIONS "-D${definition}")
endforeach()
unset(FFTEXTCTRL_WX_ASSERTIONS_AVAILABLE CACHE)
check_cxx_source_compiles("
#include <wx/debug.h>
#if wxDEBUG_LEVEL < 1
#error Native wxWidgets assertions are disabled
#endif
int main() { return wxTheAssertHandler == 0; }
" FFTEXTCTRL_WX_ASSERTIONS_AVAILABLE)
cmake_pop_check_state()
if(NOT FFTEXTCTRL_WX_ASSERTIONS_AVAILABLE)
    message(FATAL_ERROR
        "FFTextCtrl regression requires wxWidgets headers and libraries built with "
        "wxDEBUG_LEVEL >= 1. Do not override only the application header macro. "
        "Use build_wx_sdk.py for a pinned debug-enabled SDK, then select its "
        "WX_CONFIG and CMAKE_PREFIX_PATH.")
endif()
