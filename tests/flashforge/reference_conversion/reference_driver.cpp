// Real-reference harness. Only this fixture is compiled with private access enabled.
#include <algorithm>
#include <cstdlib>
#include <fstream>
#include <iostream>
#include <new>
#include <stdexcept>
#include <string>
#include <wx/image.h>
#include "CMLoadObj.hpp"
#include "CMLoadGlb.hpp"
#include "tinygltf/json.hpp"

using namespace Slic3r::GUI;
using json = nlohmann::json;

// Public MTL references contain Latin-1 bytes. JSON carries a lossless byte-to-codepoint
// representation so invalid UTF-8 in an original name cannot break the test transport.
static std::string byte_string(const std::string& source) {
    std::string out;
    for (unsigned char c:source) {
        if(c<128) out.push_back(char(c));
        else {out.push_back(char(0xc0|(c>>6)));out.push_back(char(0x80|(c&63)));}
    }
    return out;
}

static long allocation_target = -1;
static long allocation_index = 0;
static bool allocation_failed = false;
void* operator new(std::size_t n) {
    if (allocation_target >= 0 && allocation_index++ == allocation_target) {
        allocation_target = -1;
        allocation_failed = true;
        throw std::bad_alloc();
    }
    if (void* p = std::malloc(n ? n : 1)) return p;
    throw std::bad_alloc();
}
void* operator new[](std::size_t n) { return ::operator new(n); }
void operator delete(void* p) noexcept { std::free(p); }
void operator delete[](void* p) noexcept { std::free(p); }
void operator delete(void* p, std::size_t) noexcept { std::free(p); }
void operator delete[](void* p, std::size_t) noexcept { std::free(p); }

static json parser_data(const ObjParser::ObjData& d) {
    json j = {{"coordinates", d.coordinates}, {"textureCoordinates", d.textureCoordinates},
        {"normals", d.normals}, {"parameters", d.parameters},
        {"has_vertex_color", d.has_vertex_color}, {"mtllibs", d.mtllibs}};
    j["vertices"] = json::array();
    for (const auto& v : d.vertices) j["vertices"].push_back({v.coordIdx,v.textureCoordIdx,v.normalIdx});
    j["usemtls"] = json::array();
    for (const auto& m : d.usemtls) j["usemtls"].push_back({{"name",m.name},
        {"first",m.vertexIdxFirst},{"end",m.vertexIdxEnd},{"face_start",m.face_start},{"face_end",m.face_end}});
    return j;
}

static json layout(const in_model_data_t& d) {
    return {{"vertexCnt",d.vertexCnt},{"texCoordCnt",d.texCoordCnt},{"triangleCnt",d.triangleCnt},
        {"materialCnt",d.materialCnt},{"vertexStride",d.vertexStride},{"texCoordStride",d.texCoordStride},
        {"vertexIndexStride",d.vertexIndexStride},{"texCoordIndexStride",d.texCoordIndexStride},
        {"faceIndexStride",d.faceIndexStride}};
}

template<class Data> static json textures(const Data& d) {
    json j = json::array();
    for (const auto& t : d.textureDatas) {
        if (!t.bits || t.width <= 0 || t.height <= 0 || t.channels <= 0)
            throw std::runtime_error("invalid successful texture storage");
        j.push_back({{"width",t.width},{"height",t.height},{"channels",t.channels},
            {"bytePerLine",t.bytePerLine},{"wraps",{int(t.wraps[0]),int(t.wraps[1])}},
            {"flipY",t.flipY},{"firstPixel",std::vector<uint8_t>(t.bits,t.bits+t.channels)}});
    }
    return j;
}

template<class Data> static json materials(const Data& d) {
    json j = json::array();
    for (const auto& m : d.materialDatas) {
        int id = -1;
        for (size_t i=0;i<d.textureDatas.size();++i) if (&d.textureDatas[i] == m.textureData) id=int(i);
        if (id < 0) throw std::runtime_error("material points outside live texture storage");
        j.push_back({m.endTriangleIndex,id});
    }
    return j;
}

static json obj_case(const std::string& path) {
    ObjParser::ObjData file,stream,loaded;
    bool parsed = ObjParser::objparse(path.c_str(),file);
    std::ifstream input(path);
    bool streamed = ObjParser::objparse(input,stream);
    CMLoadObj loader;
    obj_extra_data_t extra;
    in_model_data_t data{};
    bool accepted = loader.loadObj(wxString::FromUTF8(path),data,loaded,extra);
    json result = {{"kind","obj"},{"file_ok",parsed},{"stream_ok",streamed},
        {"file",parser_data(file)},{"stream",parser_data(stream)},
        {"loader_ok",accepted},{"loader_parsed",parser_data(loaded)}};
    if (accepted) {
        result["layout"]=layout(data);
        result["textures"]=textures(extra);
        result["materials"]=materials(extra);
        json vertex_ids=json::array(),uv_ids=json::array();
        for (int f=0;f<data.triangleCnt;++f) for (int c=0;c<3;++c) {
            const auto* v=reinterpret_cast<const int32_t*>(reinterpret_cast<const char*>(data.vertexIndecis)+f*data.faceIndexStride+c*data.vertexIndexStride);
            const auto* t=reinterpret_cast<const int32_t*>(reinterpret_cast<const char*>(data.texCoordIndices)+f*data.faceIndexStride+c*data.texCoordIndexStride);
            vertex_ids.push_back(*v);uv_ids.push_back(*t);
        }
        result["vertexIndices"]=vertex_ids;result["texCoordIndices"]=uv_ids;
    }
    return result;
}

static json mtl_case(const std::string& path) {
    ObjParser::MtlData data;
    bool ok=ObjParser::mtlparse(path.c_str(),data);
    json values=json::object();
    for (const auto& item:data.new_mtl_unmap) {
        const auto& m=*item.second;
        values[byte_string(item.first)]={{"Ns",m.Ns},{"Ni",m.Ni},{"d",m.d},{"illum",m.illum},
            {"Tr",m.Tr},{"Tf",m.Tf},{"Ka",m.Ka},{"Kd",m.Kd},{"Ks",m.Ks},{"Ke",m.Ke},{"map_Kd",byte_string(m.map_Kd)}};
    }
    return {{"kind","mtl"},{"ok",ok},{"materials",values}};
}

static json glb_observation(bool ok,const glb_data_t& glb,const in_model_data_t& data) {
    json result={{"kind","glb"},{"loader_ok",ok},
        {"vertices",glb.vertices},{"texCoords",glb.texCoords},
        {"vertexIndices",glb.vertexIndices},{"texCoordIndices",glb.texCoordIndices},
        {"textures",textures(glb)},{"materials",materials(glb)}};
    if (ok) result["layout"]=layout(data);
    return result;
}

static json glb_case(const std::string& path) {
    CMLoadGlb loader;glb_data_t glb;in_model_data_t data{};
    bool ok=loader.loadGlb(wxString::FromUTF8(path),data,glb);
    return glb_observation(ok,glb,data);
}

static json boundary_case(const std::string& path) {
    CMLoadObj loader;ObjParser::ObjData source;obj_extra_data_t loaded;in_model_data_t data{};
    if (!loader.loadObj(wxString::FromUTF8(path),data,source,loaded) || data.triangleCnt<=0)
        throw std::runtime_error("boundary case requires a real accepted textured reference");
    // The original index validator explicitly permits a final three-vertex face without a sentinel.
    ObjParser::ObjData tail;
    tail.coordinates=source.coordinates;tail.textureCoordinates=source.textureCoordinates;
    tail.vertices.assign(source.vertices.begin(),source.vertices.begin()+3);
    int count=-1,max_polygon=-1;
    bool valid=loader.checkObjIndex(tail,count,max_polygon);
    obj_extra_data_t expanded;loader.makeExtraIncides(tail,expanded);
    json fault_results=json::array();
    // The two reservations are the only allocations for a three-vertex face.
    for (long ordinal=0;ordinal<2;++ordinal) {
        obj_extra_data_t destination;
        bool caught=false;allocation_index=0;allocation_failed=false;allocation_target=ordinal;
        try { loader.makeExtraIncides(tail,destination); }
        catch(const std::bad_alloc&) { caught=true; }
        allocation_target=-1;
        fault_results.push_back({{"ordinal",ordinal},{"injected",allocation_failed},{"caught",caught},
            {"vertex_size",destination.vertexIndices.size()},{"uv_size",destination.texCoordIndices.size()}});
    }
    // checkObjMtl also explicitly accepts -1 as the open final material range.
    auto open=source;open.usemtls.back().face_end=-1;
    CMLoadObj::mtl_map_t mtl;
    wxString directory=wxString::FromUTF8(path.substr(0,path.find_last_of('/')));
    bool mtl_ok=loader.loadMtlLibs(directory,open,mtl);
    bool checked=loader.checkObjMtl(open,data.triangleCnt);
    obj_extra_data_t rebuilt;
    bool reconstructed=loader.makeExtraData(directory,open,data.triangleCnt,mtl,rebuilt);
    return {{"kind","boundaries"},{"valid",valid},{"triangle_count",count},{"max_polygon",max_polygon},
        {"vertexIndices",expanded.vertexIndices},{"texCoordIndices",expanded.texCoordIndices},
        {"allocation_faults",fault_results},{"mtl_ok",mtl_ok},{"material_range_valid",checked},
        {"reconstructed",reconstructed},{"materials",materials(rebuilt)},
        {"textures",textures(rebuilt)},{"reference_triangle_count",data.triangleCnt}};
}

static json glb_fault_case(const std::string& path) {
    const json reference=glb_case(path);
    if(!reference.at("loader_ok").get<bool>()) throw std::runtime_error("fault reference must import successfully");
    tinygltf::Model model;tinygltf::TinyGLTF decoder;std::string error,warning;
    if(!decoder.LoadBinaryFromFile(&model,&error,&warning,path)) throw std::runtime_error("cannot decode fault reference");
    // Injection is scoped to the original post-parse path. The separate diagnostic
    // public-parser sweep reached a vendor noexcept termination and is uncredited.
    auto convert=[&](CMLoadGlb& loader,glb_data_t& glb,in_model_data_t& data) {
        loader.m_baseIndex=0;
        for(int node:model.scenes.at(model.defaultScene).nodes)
            if(!loader.addNode(model,node,Eigen::Matrix4f::Identity(),data,glb)) return false;
        loader.postProcess(data,glb);
        return !glb.vertexIndices.empty();
    };
    long allocation_count=0;
    {
        CMLoadGlb loader;glb_data_t glb;in_model_data_t data{};
        allocation_index=0;allocation_target=LONG_MAX;allocation_failed=false;
        bool ok=convert(loader,glb,data);
        allocation_target=-1;allocation_count=allocation_index;
        if(!ok || allocation_failed || glb_observation(ok,glb,data)!=reference)
            throw std::runtime_error("post-parse allocation census differs from public import");
    }
    if(allocation_count<=0 || allocation_count>256) throw std::runtime_error("post-parse census exceeds reviewed bound");
    json faults=json::array();
    for(long ordinal=0;ordinal<allocation_count;++ordinal) {
        std::cout << "INJECT_POSTPARSE_ALLOCATION " << ordinal << std::endl;
        bool caught=false,returned=false;
        {
            CMLoadGlb loader;glb_data_t glb;in_model_data_t data{};
            allocation_index=0;allocation_failed=false;allocation_target=ordinal;
            try {returned=convert(loader,glb,data);}
            catch(const std::bad_alloc&) {caught=true;}
            allocation_target=-1;
        }
        bool injected=allocation_failed;
        CMLoadGlb restored_loader;glb_data_t restored_glb;in_model_data_t restored_data{};
        bool restored_ok=convert(restored_loader,restored_glb,restored_data);
        bool restored=(glb_observation(restored_ok,restored_glb,restored_data)==reference);
        faults.push_back({{"ordinal",ordinal},{"injected",injected},{"bad_alloc",caught},
            {"returned_true",returned},{"restored_exactly",restored}});
    }
    return {{"kind","glb_faults"},{"scope","original post-parse addNode and postProcess"},
        {"allocation_count",allocation_count},{"public_import_restored",glb_case(path)==reference},{"faults",faults}};
}

int main(int argc,char** argv) {
    if (argc!=4) {std::cerr << "usage: reference-driver KIND INPUT OUTPUT\n";return 2;}
    try {
        wxInitAllImageHandlers();
        std::string kind=argv[1],path=argv[2];json result;
        if(kind=="obj") result=obj_case(path);
        else if(kind=="mtl") result=mtl_case(path);
        else if(kind=="glb") result=glb_case(path);
        else if(kind=="boundaries") result=boundary_case(path);
        else if(kind=="glb_faults") result=glb_fault_case(path);
        else throw std::runtime_error("unknown case kind");
        std::ofstream out(argv[3]);out << result.dump(2) << '\n';
        if(!out) throw std::runtime_error("cannot persist observations");
        std::cout << "REFERENCE_OBSERVATION " << kind << '\n';
        return 0;
    } catch(const std::exception& error) {
        allocation_target=-1;std::cerr << "FAIL reference-conversion: " << error.what() << '\n';return 1;
    }
}
