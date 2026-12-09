cmake_minimum_required(VERSION 3.16)
project(fftextctrl_regression LANGUAGES CXX)

find_package(wxWidgets 3.2 REQUIRED COMPONENTS core base)
include(${wxWidgets_USE_FILE})
include("${CMAKE_CURRENT_LIST_DIR}/assertions_enabled.cmake")
find_package(Python3 REQUIRED COMPONENTS Interpreter)

get_filename_component(ORCA_ROOT "${CMAKE_CURRENT_LIST_DIR}/../../.." ABSOLUTE)
add_executable(fftextctrl_regression
    test_fftextctrl.cpp
    "${ORCA_ROOT}/src/slic3r/GUI/FlashForge/FFTextCtrl.cpp")
target_include_directories(fftextctrl_regression PRIVATE "${ORCA_ROOT}/src")
target_compile_features(fftextctrl_regression PRIVATE cxx_std_17)
if(APPLE)
    enable_language(OBJCXX)
    target_sources(fftextctrl_regression PRIVATE capture_cocoa.mm)
    set_target_properties(fftextctrl_regression PROPERTIES
        OBJCXX_STANDARD 17 OBJCXX_STANDARD_REQUIRED YES)
    find_library(FFTEXTCTRL_COCOA_FRAMEWORK Cocoa)
    find_library(FFTEXTCTRL_COREGRAPHICS_FRAMEWORK CoreGraphics)
    if(NOT FFTEXTCTRL_COCOA_FRAMEWORK OR NOT FFTEXTCTRL_COREGRAPHICS_FRAMEWORK)
        message(FATAL_ERROR "Native Cocoa capture requires Cocoa and CoreGraphics frameworks")
    endif()
    target_link_libraries(fftextctrl_regression PRIVATE
        ${FFTEXTCTRL_COCOA_FRAMEWORK} ${FFTEXTCTRL_COREGRAPHICS_FRAMEWORK})
elseif(WIN32)
    target_link_libraries(fftextctrl_regression PRIVATE user32)
endif()
target_link_libraries(fftextctrl_regression PRIVATE ${wxWidgets_LIBRARIES})
if(UNIX AND NOT APPLE)
    find_package(PkgConfig REQUIRED)
    pkg_check_modules(GTK3 REQUIRED IMPORTED_TARGET gtk+-3.0)
    target_link_libraries(fftextctrl_regression PRIVATE PkgConfig::GTK3)
endif()
set(FFTEXTCTRL_COVERAGE_BACKEND "unsupported")
if(CMAKE_CXX_COMPILER_ID STREQUAL "GNU")
    set(FFTEXTCTRL_COVERAGE_BACKEND "gcov")
    target_compile_options(fftextctrl_regression PRIVATE -O0 -g --coverage -fprofile-abs-path -fno-inline)
    target_link_options(fftextctrl_regression PRIVATE --coverage)
elseif(CMAKE_CXX_COMPILER_ID MATCHES "^(AppleClang|Clang)$"
       AND NOT CMAKE_CXX_SIMULATE_ID STREQUAL "MSVC")
    set(FFTEXTCTRL_COVERAGE_BACKEND "llvm-source-coverage")
    target_compile_options(fftextctrl_regression PRIVATE -O0 -g -fno-inline
        -fprofile-instr-generate -fcoverage-mapping)
    target_link_options(fftextctrl_regression PRIVATE -fprofile-instr-generate)
endif()
file(GENERATE OUTPUT "${CMAKE_CURRENT_BINARY_DIR}/coverage-toolchain.json" CONTENT
    "{\n  \"backend\": \"${FFTEXTCTRL_COVERAGE_BACKEND}\",\n  \"compiler_id\": \"${CMAKE_CXX_COMPILER_ID}\",\n  \"compiler_version\": \"${CMAKE_CXX_COMPILER_VERSION}\"\n}\n")

enable_testing()
add_test(NAME fftextctrl_regression COMMAND
    "${Python3_EXECUTABLE}" "${CMAKE_CURRENT_LIST_DIR}/run_native.py"
    "$<TARGET_FILE:fftextctrl_regression>")
set_tests_properties(fftextctrl_regression PROPERTIES TIMEOUT 120)
add_test(NAME fftextctrl_coverage_parser_contracts COMMAND
    "${Python3_EXECUTABLE}" "${CMAKE_CURRENT_LIST_DIR}/test_coverage_tools.py")
