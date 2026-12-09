// Public-source regression tests informed by the FlashStudio color/export audit.
// Every input is generated here. No APK, private profile, or extracted library is used.
#include "CMLoadObj.hpp"
#include "CMSaveObj.hpp"
#include <wx/imagpng.h>
#include <algorithm>
#include <array>
#include <cmath>
#include <filesystem>
#include <fstream>
#include <iostream>
#include <map>
#include <set>
#include <sstream>
#include <stdexcept>
#include <string>

using namespace Slic3r::GUI;
namespace fs = std::filesystem;
static std::size_t cases = 0, assertions = 0;
static fs::path directory;

static void check(bool value, const char *message)
{
    ++assertions;
    if (!value) throw std::runtime_error(message);
}

static void write_text(const fs::path &path, const std::string &text)
{
    std::ofstream output(path, std::ios::binary);
    output << text;
    check(bool(output), "fixture write failed");
}

static std::string obj_prefix(int vertices, int textures)
{
    std::ostringstream text;
    text << "mtllib texture.mtl\n";
    for (int i = 0; i < vertices; ++i)
        text << "v " << i << ' ' << (i % 2) << " 0\n";
    for (int i = 0; i < textures; ++i)
        text << "vt " << i * 0.125 << ' ' << (i % 2) * 0.5 << '\n';
    text << "usemtl color\n";
    return text.str();
}

static bool load(const std::string &text, in_model_data_t &input,
                 ObjParser::ObjData &data, obj_extra_data_t &extra)
{
    auto file = directory / "input.obj";
    write_text(file, text);
    CMLoadObj loader;
    return loader.loadObj(wxString::FromUTF8(file.string()), input, data, extra);
}

static void texture_fixture()
{
    wxImage::AddHandler(new wxPNGHandler);
    wxImage texture(1, 1);
    texture.GetData()[0] = 17;
    texture.GetData()[1] = 32;
    texture.GetData()[2] = 255;
    check(texture.SaveFile(wxString::FromUTF8((directory / "texture.png").string()), wxBITMAP_TYPE_PNG),
          "native PNG fixture write failed");
    write_text(directory / "texture.mtl", "newmtl color\nmap_Kd texture.png\n");
}

static void bounds()
{
    texture_fixture();
    for (int vertices = 3; vertices <= 8; ++vertices) {
        for (int textures = 3; textures <= 8; ++textures) {
            auto prefix = obj_prefix(vertices, textures);
            // Positive controls exercise the last available vertex and UV independently.
            {
                ++cases;
                in_model_data_t input{}; ObjParser::ObjData data{}; obj_extra_data_t extra;
                const auto face = "f 1/1 2/2 " + std::to_string(vertices) + "/" + std::to_string(textures) + "\n";
                check(load(prefix + face, input, data, extra), "last valid OBJ indices rejected");
                check(input.vertexCnt == vertices && input.texCoordCnt == textures && input.triangleCnt == 1,
                      "valid OBJ counts changed");
                check(data.vertices[2].coordIdx == vertices - 1 && data.vertices[2].textureCoordIdx == textures - 1,
                      "valid OBJ indices changed");
            }
            // The old validator wrongly admitted this entire float-count interval.
            for (int vertex = vertices + 1; vertex <= 7 * vertices; ++vertex) {
                ++cases;
                in_model_data_t input{}; ObjParser::ObjData data{}; obj_extra_data_t extra;
                check(!load(prefix + "f 1/1 2/2 " + std::to_string(vertex) + "/3\n", input, data, extra),
                      "OBJ out-of-range vertex accepted");
                check(input.vertices == nullptr && input.texCoords == nullptr && extra.materialDatas.empty(),
                      "rejected OBJ exposed model pointers");
            }
            for (int uv = textures + 1; uv <= 2 * textures; ++uv) {
                ++cases;
                in_model_data_t input{}; ObjParser::ObjData data{}; obj_extra_data_t extra;
                check(!load(prefix + "f 1/1 2/2 3/" + std::to_string(uv) + "\n", input, data, extra),
                      "OBJ out-of-range UV accepted");
                check(input.vertices == nullptr && input.texCoords == nullptr && extra.materialDatas.empty(),
                      "rejected UV exposed model pointers");
            }
            for (const auto &face : std::array<std::string, 4>{
                "f 1/1 2/2 0/3\n", "f 1/1 2/2 3/0\n",
                "f 1/1 2/2 " + std::to_string(-vertices - 1) + "/3\n",
                "f 1/1 2/2 3/" + std::to_string(-textures - 1) + "\n"}) {
                ++cases;
                in_model_data_t input{}; ObjParser::ObjData data{}; obj_extra_data_t extra;
                check(!load(prefix + face, input, data, extra), "OBJ invalid zero or relative index accepted");
            }
        }
    }
}

static void relative_uv()
{
    texture_fixture();
    for (int vertices = 3; vertices <= 12; ++vertices) {
        for (int textures = 3; textures <= 12; ++textures) {
            ++cases;
            const auto prefix = obj_prefix(vertices, textures);
            const std::array<int, 3> v{0, 1, vertices - 1};
            const std::array<int, 3> t{0, 1, textures - 1};
            std::ostringstream positive, relative;
            positive << prefix << "f";
            relative << prefix << "f";
            for (int corner = 0; corner < 3; ++corner) {
                positive << ' ' << v[corner] + 1 << '/' << t[corner] + 1;
                relative << ' ' << v[corner] - vertices << '/' << t[corner] - textures;
            }
            positive << '\n'; relative << '\n';
            ObjParser::ObjData positive_data{}, relative_data{};
            std::istringstream a(positive.str()), b(relative.str());
            check(ObjParser::objparse(a, positive_data) && ObjParser::objparse(b, relative_data),
                  "OBJ relative syntax rejected by parser");
            check(positive_data.vertices == relative_data.vertices, "OBJ relative UV addresses different texels");
            for (int corner = 0; corner < 3; ++corner) {
                check(relative_data.vertices[corner].coordIdx == v[corner], "relative vertex address wrong");
                check(relative_data.vertices[corner].textureCoordIdx == t[corner], "relative UV address wrong");
            }
            in_model_data_t input{}; ObjParser::ObjData loaded{}; obj_extra_data_t extra;
            check(load(relative.str(), input, loaded, extra), "valid relative OBJ failed conversion admission");
            check(input.triangleCnt == 1 && loaded.vertices == positive_data.vertices,
                  "relative OBJ changed face-corner correspondence");
        }
    }
}

static std::string rgb_name(const std::array<uint8_t, 3> &rgb)
{
    // Independent digit lookup, without printf or stream width formatting.
    const char digits[] = "0123456789abcdef";
    std::string result = "#";
    for (uint8_t channel : rgb) {
        result += digits[channel >> 4];
        result += digits[channel & 15];
    }
    return result;
}

static void material_colors()
{
    ++cases;
    out_model_data_t mesh;
    // The first two produced the same old name, #1100, despite different RGB.
    mesh.colors = {{1,16,0}, {17,0,0}, {0,1,16}, {0,17,0}, {0,0,0}, {255,255,255},
                   {15,16,17}, {16,15,17}, {17,16,15}, {0,0,255}, {0,255,0}, {255,0,0}};
    for (size_t i = 0; i < mesh.colors.size(); ++i) {
        auto first = int32_t(mesh.vertices.size());
        mesh.vertices.push_back({float(i),0,0});
        mesh.vertices.push_back({float(i)+0.25f,0,0});
        mesh.vertices.push_back({float(i),0.5f,1});
        // Deliberately reverse palette order to check material regrouping.
        mesh.triangles.push_back({{first, first+1, first+2}, int32_t(mesh.colors.size()-1-i)});
    }
    const auto obj = directory / "palette.obj", mtl = directory / "palette.mtl";
    CMSaveObj writer;
    check(writer.saveObj(mesh, wxString::FromUTF8(obj.string()), wxString::FromUTF8(mtl.string())),
          "OBJ/MTL export failed");
    ObjParser::MtlData materials{};
    check(ObjParser::mtlparse(mtl.string().c_str(), materials), "exported MTL did not parse");
    check(materials.new_mtl_unmap.size() == mesh.colors.size(), "distinct colors collapsed to duplicate material names");
    ObjParser::ObjData model{};
    check(ObjParser::objparse(obj.string().c_str(), model), "exported OBJ did not parse");
    check(model.usemtls.size() == mesh.colors.size(), "OBJ material group count changed");
    check(model.vertices.size() == 4 * mesh.triangles.size(), "OBJ face-corner count changed");
    check(model.coordinates.size() == OBJ_VERTEX_LENGTH * mesh.vertices.size(), "OBJ vertex count changed");
    std::set<std::string> emitted_names;
    for (size_t i = 0; i < mesh.colors.size(); ++i) {
        const auto name = rgb_name(mesh.colors[i]);
        check(name.size() == 7 && emitted_names.insert(name).second, "RGB oracle collision");
        check(model.usemtls[i].name == name, "OBJ usemtl does not preserve RGB identity");
        check(materials.new_mtl_unmap.count(name) == 1, "OBJ material reference has no matching MTL definition");
        const auto &material = *materials.new_mtl_unmap.at(name);
        for (int channel = 0; channel < 3; ++channel)
            check(std::abs(material.Kd[channel] - mesh.colors[i][channel] / 255.0) < 0.000001,
                  "MTL color differs from input palette");
        const auto &triangle = mesh.triangles[mesh.triangles.size()-1-i];
        for (int corner = 0; corner < 3; ++corner) {
            int index = model.vertices[i*4 + corner].coordIdx;
            check(index == triangle.vertexIndices[corner], "material regrouping changed face-corner indices");
            for (int axis = 0; axis < 3; ++axis)
                check(model.coordinates[index*OBJ_VERTEX_LENGTH + axis] == mesh.vertices[index][axis],
                      "material regrouping changed face-corner geometry");
        }
    }
    check(model.usemtls[0].name == "#011000" && model.usemtls[1].name == "#110000",
          "known color-name collision not repaired");
}

int main(int argc, char **argv)
{
    try {
        if (argc != 3) throw std::runtime_error("usage: obj-contracts GROUP OUTPUT_DIRECTORY");
        directory = argv[2]; fs::create_directories(directory);
        std::string group = argv[1];
        if (group == "bounds") bounds();
        else if (group == "relative-uv") relative_uv();
        else if (group == "material-colors") material_colors();
        else throw std::runtime_error("unknown group");
        std::cout << "PASS obj-contracts group=" << group << " cases=" << cases << " assertions=" << assertions << '\n';
        return 0;
    } catch (const std::exception &error) {
        std::cerr << "FAIL obj-contracts: " << error.what() << '\n';
        return 1;
    }
}
