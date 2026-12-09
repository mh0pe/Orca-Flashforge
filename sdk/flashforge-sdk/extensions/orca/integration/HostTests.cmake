# Include after upstream creates slic3rutils_tests. Normal upstream builds do
# not compile or discover this qualification unless explicitly enabled.
option(FLASHFORGE_ORCA_HOST_TESTS "Qualify the Flashforge wheel in the actual Orca plugin host" OFF)
if (FLASHFORGE_ORCA_HOST_TESTS)
    if (NOT TARGET slic3rutils_tests)
        message(FATAL_ERROR "Flashforge host qualification requires the upstream slic3rutils_tests target")
    endif ()
    target_sources(slic3rutils_tests PRIVATE
        "${CMAKE_CURRENT_LIST_DIR}/test_flashforge_orca_loader.cpp")
    target_include_directories(slic3rutils_tests PRIVATE
        "${CMAKE_SOURCE_DIR}/tests/slic3rutils")
endif ()
