cmake_minimum_required(VERSION 3.16)
project(OrcaGlbRepairRegressions LANGUAGES CXX)

# This standalone target never enters the full slicer build or modifies source.
# Native Windows CI uses MinGW GCC, which supports fixture-only private access.
if(MSVC)
    message(FATAL_ERROR "Use GCC or Clang (MinGW on Windows) for the private-validator fixture")
endif()

get_filename_component(ORCA_ROOT "${CMAKE_CURRENT_SOURCE_DIR}/../../../.." ABSOLUTE)
set(CONVERSION_DIR "${ORCA_ROOT}/src/slic3r/GUI/ConvertModel")
find_package(Eigen3 3.3 REQUIRED NO_MODULE)
find_package(Boost REQUIRED COMPONENTS log log_setup filesystem thread chrono atomic)
find_package(wxWidgets REQUIRED COMPONENTS core base)
include(${wxWidgets_USE_FILE})

add_library(glb_repair_production STATIC
    "${CONVERSION_DIR}/CMLoadGlb.cpp"
    "${CONVERSION_DIR}/ConvertModelUtils.cpp"
    "${CONVERSION_DIR}/tinygltf/tiny_gltf.cc"
)
target_compile_features(glb_repair_production PUBLIC cxx_std_17)
target_include_directories(glb_repair_production PUBLIC "${CONVERSION_DIR}" "${ORCA_ROOT}/src")
# Boost's imported targets select the matching static/shared logging ABI.
# Forcing BOOST_LOG_DYN_LINK conflicts when the package selects static archives.
target_compile_definitions(glb_repair_production PUBLIC _GLIBCXX_ASSERTIONS)
target_precompile_headers(glb_repair_production PRIVATE <cmath> <climits> <cfloat> <memory> <cassert>)
target_link_libraries(glb_repair_production PUBLIC Eigen3::Eigen
    Boost::log Boost::log_setup Boost::filesystem Boost::thread Boost::chrono Boost::atomic
    ${wxWidgets_LIBRARIES}
)

add_executable(glb_repair_regressions test_glb_repairs.cpp)
target_compile_options(glb_repair_regressions PRIVATE -fno-access-control)
target_link_libraries(glb_repair_regressions PRIVATE glb_repair_production)

enable_testing()
add_test(NAME glb_repair_regressions
    COMMAND glb_repair_regressions "${CMAKE_CURRENT_BINARY_DIR}/fixtures")
