#include <catch2/catch_test_macros.hpp>

#include "libslic3r/GCode.hpp"
#include "libslic3r/GCode/PressureEqualizer.hpp"
#include "libslic3r/PrintConfig.hpp"

#include <string>
#include <vector>

namespace {
Slic3r::GCodeConfig pressure_config()
{
    Slic3r::GCodeConfig config;
    config.use_relative_e_distances.value = true;
    config.filament_diameter.values = {1.75};
    config.max_volumetric_extrusion_rate_slope.value = 1.0;
    config.max_volumetric_extrusion_rate_slope_segment_length.value = 2.0;
    config.extrusion_rate_smoothing_external_perimeter_only.value = false;
    return config;
}
}

TEST_CASE("Retained pressure segmentation accepts layers without extrusion", "[PressureEqualizer][FlashforgeMigration]")
{
    const std::vector<std::string> layers = {
        "", "; empty layer\n", "G1 X1 Y1 F1800\nG1 X2 Y2\n",
        "G1 E-0.8 F1800\nG1 X5 Y5\nG1 E0.8\n",
    };
    for (const std::string &gcode : layers) {
        DYNAMIC_SECTION("nonextruding input " << gcode) {
            Slic3r::PressureEqualizer equalizer(pressure_config());
            REQUIRE(equalizer.process_layer(Slic3r::LayerResult{gcode, 0}).nop_layer_result);
            const auto output = equalizer.process_layer(Slic3r::LayerResult::make_nop_layer_result());
            CHECK_FALSE(output.nop_layer_result);
            CHECK(output.layer_id == 0);
            CHECK(output.gcode == gcode);
        }
    }
}

TEST_CASE("Retained pressure segmentation preserves unadjustable toolpaths across travel gaps", "[PressureEqualizer][FlashforgeMigration]")
{
    // No adjustable-extrusion tags: segmentation must still traverse real
    // extrusions and travel gaps, but has no authority to change these lines.
    const std::vector<std::string> gaps = {
        "", "; intervening comment\n", "G1 X10 Y0\n", "G1 X11 Y0\n",
        "G1 X13 Y0\n", "G1 X14 Y0\n", "G1 E-0.8\nG1 X11 Y0\nG1 E0.8\n",
    };
    for (const std::string &gap : gaps) {
        DYNAMIC_SECTION("gap " << gap) {
            const std::string gcode = "G1 X0 Y0 F1800\nG1 X10 Y0 E1\n" + gap +
                "G1 X20 Y0 E1\nG1 X30 Y0 E1\nG1 X40 Y0\n";
            Slic3r::PressureEqualizer equalizer(pressure_config());
            REQUIRE(equalizer.process_layer(Slic3r::LayerResult{gcode, 0}).nop_layer_result);
            const auto output = equalizer.process_layer(Slic3r::LayerResult::make_nop_layer_result());
            CHECK(output.gcode == gcode);
        }
    }
}

TEST_CASE("Retained pressure segmentation keeps buffered layer identity and trailing travels", "[PressureEqualizer][FlashforgeMigration]")
{
    Slic3r::PressureEqualizer equalizer(pressure_config());
    const std::string first = "G1 X0 Y0 F1800\nG1 X10 Y0 E1\nG1 X11 Y0\n";
    const std::string second = "G1 X20 Y0 E1\nG1 X30 Y0 E1\nG1 X40 Y0\n";
    REQUIRE(equalizer.process_layer(Slic3r::LayerResult{first, 7}).nop_layer_result);
    const auto first_output = equalizer.process_layer(Slic3r::LayerResult{second, 8});
    CHECK(first_output.layer_id == 7);
    CHECK(first_output.gcode == first);
    const auto second_output = equalizer.process_layer(Slic3r::LayerResult::make_nop_layer_result());
    CHECK(second_output.layer_id == 8);
    CHECK(second_output.gcode == second);
}
