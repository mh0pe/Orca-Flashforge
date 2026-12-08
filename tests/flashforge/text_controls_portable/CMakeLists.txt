cmake_minimum_required(VERSION 3.16)
project(fftextctrl_regression LANGUAGES CXX)

find_package(wxWidgets 3.2 REQUIRED COMPONENTS core base)
include(${wxWidgets_USE_FILE})
find_package(Python3 REQUIRED COMPONENTS Interpreter)

get_filename_component(ORCA_ROOT "${CMAKE_CURRENT_LIST_DIR}/../../.." ABSOLUTE)
add_executable(fftextctrl_regression
    test_fftextctrl.cpp
    "${ORCA_ROOT}/src/slic3r/GUI/FlashForge/FFTextCtrl.cpp")
target_include_directories(fftextctrl_regression PRIVATE "${ORCA_ROOT}/src")
target_compile_features(fftextctrl_regression PRIVATE cxx_std_17)
target_link_libraries(fftextctrl_regression PRIVATE ${wxWidgets_LIBRARIES})
if(UNIX AND NOT APPLE)
    find_package(PkgConfig REQUIRED)
    pkg_check_modules(GTK3 REQUIRED IMPORTED_TARGET gtk+-3.0)
    target_link_libraries(fftextctrl_regression PRIVATE PkgConfig::GTK3)
endif()
if(CMAKE_CXX_COMPILER_ID STREQUAL "GNU" AND NOT WIN32)
    target_compile_options(fftextctrl_regression PRIVATE -O0 -g --coverage -fprofile-abs-path -fno-inline)
    target_link_options(fftextctrl_regression PRIVATE --coverage)
endif()

enable_testing()
add_test(NAME fftextctrl_regression COMMAND
    "${Python3_EXECUTABLE}" "${CMAKE_CURRENT_LIST_DIR}/run_native.py"
    "$<TARGET_FILE:fftextctrl_regression>")
set_tests_properties(fftextctrl_regression PROPERTIES TIMEOUT 120)
