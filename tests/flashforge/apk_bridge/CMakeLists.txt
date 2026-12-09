cmake_minimum_required(VERSION 3.16)
project(FlashforgeObjContracts LANGUAGES CXX)

get_filename_component(ORCA_ROOT "${CMAKE_CURRENT_LIST_DIR}/../../.." ABSOLUTE)
find_package(wxWidgets REQUIRED COMPONENTS base core)
include(${wxWidgets_USE_FILE})
find_package(Boost REQUIRED COMPONENTS log log_setup filesystem thread chrono atomic)

add_executable(flashforge_obj_contracts
    test_obj_contracts.cpp
    "${ORCA_ROOT}/src/slic3r/GUI/ConvertModel/CMLoadObj.cpp"
    "${ORCA_ROOT}/src/slic3r/GUI/ConvertModel/CMSaveObj.cpp"
    "${ORCA_ROOT}/src/libslic3r/Format/objparser.cpp"
    "${ORCA_ROOT}/src/libslic3r/LocalesUtils.cpp")
target_compile_features(flashforge_obj_contracts PRIVATE cxx_std_17)
target_include_directories(flashforge_obj_contracts PRIVATE
    "${ORCA_ROOT}/src"
    "${ORCA_ROOT}/src/fast_float"
    "${ORCA_ROOT}/src/slic3r/GUI/ConvertModel")
# Boost's imported targets select the matching static/shared logging ABI.
# Forcing BOOST_LOG_DYN_LINK conflicts when the package selects static archives.
target_precompile_headers(flashforge_obj_contracts PRIVATE <memory> <cassert> <cmath> <iomanip>)
target_link_libraries(flashforge_obj_contracts PRIVATE ${wxWidgets_LIBRARIES}
    Boost::log Boost::log_setup Boost::filesystem Boost::thread Boost::chrono Boost::atomic)

enable_testing()
foreach(group bounds relative-uv material-colors)
    add_test(NAME "obj_${group}" COMMAND flashforge_obj_contracts "${group}"
        "${CMAKE_CURRENT_BINARY_DIR}/fixtures/${group}")
endforeach()
