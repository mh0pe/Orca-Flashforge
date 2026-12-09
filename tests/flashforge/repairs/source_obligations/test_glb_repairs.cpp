// Test the complete production GLB loader with real tinygltf serialization.
// Private access is enabled only for this fixture to isolate boundary contracts.
#include "CMLoadGlb.hpp"
#include <wx/app.h>
#include <array>
#include <cstring>
#include <filesystem>
#include <iostream>
#include <stdexcept>

using namespace Slic3r::GUI;
namespace fs = std::filesystem;
namespace {
std::size_t cases = 0, assertions = 0;
fs::path directory;

void check(bool value, const char *message) {
    ++assertions;
    if (!value) throw std::runtime_error(message);
}

template<class T>
std::size_t append(tinygltf::Buffer &buffer, const std::vector<T> &values) {
    while (buffer.data.size() % 4) buffer.data.push_back(0);
    const auto offset = buffer.data.size();
    const auto *begin = reinterpret_cast<const unsigned char *>(values.data());
    buffer.data.insert(buffer.data.end(), begin, begin + values.size() * sizeof(T));
    return offset;
}

tinygltf::Model triangle_model(int count = 3, int component = TINYGLTF_COMPONENT_TYPE_UNSIGNED_INT,
                              int mode = TINYGLTF_MODE_TRIANGLES) {
    tinygltf::Model model;
    model.asset.version = "2.0";
    model.defaultScene = 0;
    model.scenes.resize(1);
    model.scenes[0].nodes = {0};
    model.nodes.resize(1);
    model.nodes[0].mesh = 0;
    model.meshes.resize(1);
    model.meshes[0].primitives.resize(1);
    auto &primitive = model.meshes[0].primitives[0];
    primitive.mode = mode;
    primitive.indices = 0;
    primitive.material = 0;
    primitive.attributes = {{"POSITION", 1}, {"TEXCOORD_0", 2}};
    model.buffers.resize(1);
    auto &buffer = model.buffers[0];
    std::size_t index_offset, index_length;
    if (component == TINYGLTF_COMPONENT_TYPE_UNSIGNED_BYTE) {
        std::vector<uint8_t> values;
        for (int i = 0; i < count; ++i) values.push_back(i);
        index_offset = append(buffer, values);
        index_length = values.size();
    } else if (component == TINYGLTF_COMPONENT_TYPE_UNSIGNED_SHORT) {
        std::vector<uint16_t> values;
        for (int i = 0; i < count; ++i) values.push_back(i);
        index_offset = append(buffer, values);
        index_length = values.size() * sizeof(uint16_t);
    } else {
        std::vector<uint32_t> values;
        for (int i = 0; i < count; ++i) values.push_back(i);
        index_offset = append(buffer, values);
        index_length = values.size() * sizeof(uint32_t);
    }
    std::vector<float> positions, uvs;
    for (int i = 0; i < count; ++i) {
        positions.insert(positions.end(), {float(i % 2), float(i / 2), 0});
        uvs.insert(uvs.end(), {float(i % 2), float(i / 2)});
    }
    const auto positions_offset = append(buffer, positions), uvs_offset = append(buffer, uvs);
    const std::size_t offsets[] = {index_offset, positions_offset, uvs_offset};
    const std::size_t lengths[] = {index_length, positions.size() * sizeof(float), uvs.size() * sizeof(float)};
    model.bufferViews.resize(3);
    model.accessors.resize(3);
    for (int i = 0; i < 3; ++i) {
        model.bufferViews[i].buffer = 0;
        model.bufferViews[i].byteOffset = offsets[i];
        model.bufferViews[i].byteLength = lengths[i];
        model.accessors[i].bufferView = i;
        model.accessors[i].count = count;
        model.accessors[i].componentType = i ? TINYGLTF_COMPONENT_TYPE_FLOAT : component;
        model.accessors[i].type = i == 0 ? TINYGLTF_TYPE_SCALAR : i == 1 ? TINYGLTF_TYPE_VEC3 : TINYGLTF_TYPE_VEC2;
    }
    model.materials.resize(1);
    model.materials[0].pbrMetallicRoughness.baseColorTexture.index = 0;
    model.textures.resize(1);
    model.textures[0].source = 0;
    model.images.resize(1);
    auto &image = model.images[0];
    image.width = 1;
    image.height = 1;
    image.component = 3;
    image.bits = 8;
    image.pixel_type = TINYGLTF_COMPONENT_TYPE_UNSIGNED_BYTE;
    image.image = {255, 0, 0};
    image.mimeType = "image/png";
    return model;
}

fs::path write_model(tinygltf::Model model, const std::string &suffix = "") {
    const auto path = directory / ("case-" + std::to_string(cases) + suffix + ".glb");
    tinygltf::TinyGLTF writer;
    check(writer.WriteGltfSceneToFile(&model, path.string(), true, true, false, true),
          "serialize actual GLB fixture");
    return path;
}

bool public_load(tinygltf::Model model, glb_data_t &data, in_model_data_t &input) {
    const auto path = write_model(model);
    CMLoadGlb loader;
    return loader.loadGlb(wxString::FromUTF8(path.string()), input, data);
}

void default_sampler() {
    for (int unused_samplers : {0, 2}) {
        ++cases;
        auto model = triangle_model();
        model.samplers.resize(unused_samplers);
        CMLoadGlb loader;
        texture_wrap_type_t wraps[] = {TEX_WRAP_CLAMP_TO_EDGE, TXT_WRAP_MIRRORED_REPEAT};
        check(loader.getWrapType(model, 0, wraps), "omitted sampler succeeds");
        check(wraps[0] == TEX_WRAP_REPEAT && wraps[1] == TEX_WRAP_REPEAT, "omitted sampler writes repeat to both axes");
        glb_data_t data;
        in_model_data_t input{};
        check(public_load(model, data, input), "public GLB load with omitted sampler");
        check(data.textureDatas.at(0).wraps[0] == TEX_WRAP_REPEAT && data.textureDatas.at(0).wraps[1] == TEX_WRAP_REPEAT,
              "omitted sampler survives parsing and material construction");
    }
}

void explicit_samplers() {
    const std::array<std::pair<int, texture_wrap_type_t>, 3> modes{{
        {TINYGLTF_TEXTURE_WRAP_REPEAT, TEX_WRAP_REPEAT},
        {TINYGLTF_TEXTURE_WRAP_CLAMP_TO_EDGE, TEX_WRAP_CLAMP_TO_EDGE},
        {TINYGLTF_TEXTURE_WRAP_MIRRORED_REPEAT, TXT_WRAP_MIRRORED_REPEAT},
    }};
    for (const auto &s : modes) for (const auto &t : modes) {
        ++cases;
        auto model = triangle_model();
        model.samplers.resize(2);
        model.textures[0].sampler = 1;
        model.samplers[1].wrapS = s.first;
        model.samplers[1].wrapT = t.first;
        CMLoadGlb loader;
        texture_wrap_type_t wraps[] = {TXT_WRAP_MIRRORED_REPEAT, TEX_WRAP_CLAMP_TO_EDGE};
        check(loader.getWrapType(model, 0, wraps), "valid sampler succeeds");
        check(wraps[0] == s.second && wraps[1] == t.second, "explicit sampler axes use requested modes");
        glb_data_t data;
        in_model_data_t input{};
        check(public_load(model, data, input), "public GLB load with explicit sampler");
        check(data.textureDatas.at(0).wraps[0] == s.second && data.textureDatas.at(0).wraps[1] == t.second,
              "explicit sampler survives parsing and material construction");
    }
}

void invalid_samplers() {
    for (int index : {-2, 0, 1, 100}) {
        ++cases;
        auto model = triangle_model();
        model.samplers.resize(index == 0 ? 0 : 1);
        model.textures[0].sampler = index;
        CMLoadGlb loader;
        texture_wrap_type_t wraps[] = {TEX_WRAP_CLAMP_TO_EDGE, TXT_WRAP_MIRRORED_REPEAT};
        check(!loader.getWrapType(model, 0, wraps), "invalid sampler index rejected before indexing");
        check(wraps[0] == TEX_WRAP_CLAMP_TO_EDGE && wraps[1] == TXT_WRAP_MIRRORED_REPEAT,
              "invalid sampler leaves outputs unchanged");
        if (index >= 0) {
            glb_data_t data;
            in_model_data_t input{};
            check(!public_load(model, data, input), "public GLB load rejects invalid sampler");
        }
    }
    for (int axis : {0, 1}) for (int invalid : {-1, 0, 33070, 33072, 10498}) {
        ++cases;
        auto model = triangle_model();
        model.samplers.resize(1);
        model.textures[0].sampler = 0;
        if (axis == 0) model.samplers[0].wrapS = invalid;
        else model.samplers[0].wrapT = invalid;
        CMLoadGlb loader;
        texture_wrap_type_t wraps[] = {TEX_WRAP_CLAMP_TO_EDGE, TXT_WRAP_MIRRORED_REPEAT};
        check(!loader.getWrapType(model, 0, wraps), "unknown sampler wrap constant rejected");
        check(wraps[0] == TEX_WRAP_CLAMP_TO_EDGE && wraps[1] == TXT_WRAP_MIRRORED_REPEAT,
              "failed conversion does not publish partial wrap outputs");
    }
}

void extension_texture_bounds() {
    for (int index : {-2, -1, 0, 1, 100}) {
        ++cases;
        auto model = triangle_model();
        model.materials[0].pbrMetallicRoughness.baseColorTexture.index = -1;
        tinygltf::Value::Object diffuse{{"index", tinygltf::Value(index)}};
        tinygltf::Value::Object extension{{"diffuseTexture", tinygltf::Value(diffuse)}};
        model.materials[0].extensions["KHR_materials_pbrSpecularGlossiness"] = tinygltf::Value(extension);
        CMLoadGlb loader;
        int found = -99;
        check(loader.getTextureIndex(model, 0, found) == (index == 0), "extension texture index validated");
        glb_data_t data;
        in_model_data_t input{};
        check(public_load(model, data, input) == (index == 0), "public extension texture bounds");
    }
}

void triangle_strip_winding() {
    // Independent explicit WebGL/glTF strip oracle for twelve input indices.
    const std::vector<int32_t> winding = {
        0, 1, 2, 2, 1, 3, 2, 3, 4, 4, 3, 5, 4, 5, 6,
        6, 5, 7, 6, 7, 8, 8, 7, 9, 8, 9, 10, 10, 9, 11,
    };
    for (int component : {TINYGLTF_COMPONENT_TYPE_UNSIGNED_BYTE,
                          TINYGLTF_COMPONENT_TYPE_UNSIGNED_SHORT,
                          TINYGLTF_COMPONENT_TYPE_UNSIGNED_INT}) {
        for (int count = 3; count <= 12; ++count) {
            ++cases;
            auto model = triangle_model(count, component, TINYGLTF_MODE_TRIANGLE_STRIP);
            CMLoadGlb loader;
            loader.m_baseIndex = 5;
            glb_data_t indices;
            CMLoadGlb::indices_info_t info{};
            check(loader.addIndices(model, TINYGLTF_MODE_TRIANGLE_STRIP, 0, indices, info), "strip accepted");
            std::vector<int32_t> expected(winding.begin(), winding.begin() + (count - 2) * 3);
            auto shifted = expected;
            for (auto &index : shifted) index += 5;
            check(indices.texCoordIndices == shifted, "all strip triangles preserve winding and base offset");
            check(info.cnt == count - 2 && info.maxIndex == count - 1, "strip counts match all triangles");
            glb_data_t data;
            in_model_data_t input{};
            check(public_load(model, data, input), "public strip GLB accepted");
            check(data.vertexIndices == expected && data.texCoordIndices == expected,
                  "public strip GLB emits every triangle in order");
            check(input.triangleCnt == count - 2, "public strip declared count equals emitted faces");
        }
    }
}

void shared_image_sampler_identity() {
    ++cases;
    auto model = triangle_model();
    model.textures.resize(2);
    model.textures[0].source = model.textures[1].source = 0;
    model.textures[0].sampler = 0;
    model.textures[1].sampler = 1;
    model.samplers.resize(2);
    model.samplers[0].wrapS = TINYGLTF_TEXTURE_WRAP_CLAMP_TO_EDGE;
    model.samplers[0].wrapT = TINYGLTF_TEXTURE_WRAP_REPEAT;
    model.samplers[1].wrapS = TINYGLTF_TEXTURE_WRAP_MIRRORED_REPEAT;
    model.samplers[1].wrapT = TINYGLTF_TEXTURE_WRAP_CLAMP_TO_EDGE;
    model.materials.push_back(model.materials[0]);
    model.materials[1].pbrMetallicRoughness.baseColorTexture.index = 1;
    const auto first = model.meshes[0].primitives[0];
    auto second = first;
    second.material = 1;
    model.meshes[0].primitives = {first, second, first};
    glb_data_t data;
    in_model_data_t input{};
    check(public_load(model, data, input), "shared-image materials load");
    check(data.textureDatas.size() == 2 && data.materialDatas.size() == 3,
          "shared image retains distinct sampler states");
    const auto *a = data.materialDatas[0].textureData;
    const auto *b = data.materialDatas[1].textureData;
    check(a != b && data.materialDatas[2].textureData == a, "texture cache reuses exact texture identity");
    check(a->wraps[0] == TEX_WRAP_CLAMP_TO_EDGE && a->wraps[1] == TEX_WRAP_REPEAT,
          "first texture keeps its sampler");
    check(b->wraps[0] == TXT_WRAP_MIRRORED_REPEAT && b->wraps[1] == TEX_WRAP_CLAMP_TO_EDGE,
          "second texture keeps its sampler");
    check(a->bits[0] == 255 && b->bits[0] == 255 && a->bits[1] == 0 && b->bits[1] == 0,
          "both textures retain original shared image pixels");
    check(data.materialDatas[0].endTriangleIndex == 1 && data.materialDatas[1].endTriangleIndex == 2
          && data.materialDatas[2].endTriangleIndex == 3, "material spans retain triangle ordering");
}

void reuse_after_rejected_cycle() {
    ++cases;
    auto cyclic = triangle_model();
    cyclic.nodes.resize(2);
    cyclic.nodes[0].mesh = -1;
    cyclic.nodes[0].children = {1};
    cyclic.nodes[1].mesh = 0;
    cyclic.nodes[1].children = {0};
    const auto bad_file = write_model(cyclic, "-cycle");
    CMLoadGlb loader;
    glb_data_t rejected;
    in_model_data_t rejected_input{};
    check(!loader.loadGlb(wxString::FromUTF8(bad_file.string()), rejected_input, rejected),
          "cyclic scene is rejected");
    auto valid = cyclic;
    valid.nodes[1].children.clear();
    const auto good_file = write_model(valid, "-valid");
    glb_data_t data;
    in_model_data_t input{};
    check(loader.loadGlb(wxString::FromUTF8(good_file.string()), input, data),
          "loader recovers from prior rejected graph");
    check(data.vertexIndices == std::vector<int32_t>{0, 1, 2} && input.triangleCnt == 1,
          "reused loader emits intact geometry");
}
}

int main(int argc, char **argv) {
    try {
        if (argc != 2) throw std::runtime_error("fixture directory required");
        directory = argv[1];
        fs::create_directories(directory);
        wxApp::SetInstance(new wxAppConsole);
        if (!wxEntryStart(argc, argv)) throw std::runtime_error("wx initialization failed");
        default_sampler();
        explicit_samplers();
        invalid_samplers();
        extension_texture_bounds();
        triangle_strip_winding();
        shared_image_sampler_identity();
        reuse_after_rejected_cycle();
        wxEntryCleanup();
        std::cout << "PASS glb-repairs: " << cases << " cases, " << assertions << " assertions\n";
        return 0;
    } catch (const std::exception &error) {
        std::cerr << "FAIL glb-repairs: " << error.what() << " after " << assertions << " assertions\n";
        return 1;
    }
}
