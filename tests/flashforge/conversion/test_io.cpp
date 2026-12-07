// Characterize the frozen implementation through real parsers, wxImage and files.
// Fixture-only -fno-access-control exposes validation without changing source.
#include "CMLoadObj.hpp"
#include "CMLoadGlb.hpp"
#include "CMSaveObj.hpp"
#include "ConvertModel.hpp"
#include <wx/app.h>
#include <wx/imagpng.h>
#include <algorithm>
#include <cmath>
#include <filesystem>
#include <fstream>
#include <iostream>
#include <iterator>
#include <stdexcept>
#include <cstring>

using namespace Slic3r::GUI;
namespace fs = std::filesystem;
namespace {
std::size_t cases=0, assertions=0;
fs::path directory;
void check(bool value,const char *message) {
    ++assertions;
    if (!value) throw std::runtime_error(message);
}
wxString path(const fs::path &p) { return wxString::FromUTF8(p.string()); }
void write_text(const fs::path &p,const std::string &text) {
    std::ofstream stream(p,std::ios::binary); stream<<text;
    if (!stream) throw std::runtime_error("fixture write failed");
}
std::string read_text(const fs::path &p) {
    std::ifstream stream(p,std::ios::binary);
    return {std::istreambuf_iterator<char>(stream),{}};
}
const std::string obj_header=
    "mtllib model.mtl\nv 0 0 0\nv 2 0 0\nv 2 1 0\nv 0 1 0\n"
    "vt 0 0\nvt 1 0\nvt 1 1\nvt 0 1\n";

ObjParser::ObjData polygon(int count,bool delimiter) {
    ObjParser::ObjData data{};
    data.coordinates.resize(count*7); data.textureCoordinates.resize(count*2);
    for (int i=0;i<count;++i) data.vertices.push_back({i,i,-1});
    if (delimiter) data.vertices.push_back({-1,-1,-1});
    data.usemtls.push_back({0,-1,0,-1,"red"});
    return data;
}
void obj_tests() {
    for (auto color:std::vector<std::pair<std::string,cvt_color_t>>{
            {"red",{255,0,0}},{"blue",{0,0,255}}}) {
        wxImage image(2,2);
        for(int i=0;i<4;++i)std::copy(color.second.begin(),color.second.end(),image.GetData()+i*3);
        check(image.SaveFile(path(directory/(color.first+".png")),wxBITMAP_TYPE_PNG),"real PNG fixture");
    }
    write_text(directory/"model.mtl","newmtl red\nmap_Kd red.png\nnewmtl red-again\nmap_Kd red.png\nnewmtl blue\nmap_Kd blue.png\n");
    const std::vector<std::string> faces{
        "usemtl red\nf 1/1 2/2 3/3\n",
        "usemtl red\nf 1/1 2/2 3/3 4/4\n",
        "usemtl red\nf 1/1 2/2 3/3\nusemtl red-again\nf 1/1 3/3 4/4\n",
        "usemtl red\nf 1/1 2/2 3/3\nusemtl blue\nf 1/1 3/3 4/4\n"};
    for (std::size_t i=0;i<faces.size();++i) {
        ++cases;auto file=directory/("valid-"+std::to_string(i)+".obj");write_text(file,obj_header+faces[i]);
        CMLoadObj loader;in_model_data_t input{};ObjParser::ObjData data{};obj_extra_data_t extra;
        check(loader.loadObj(path(file),input,data,extra),"textured OBJ loads");
        check(input.vertexCnt==4 && input.texCoordCnt==4 && input.triangleCnt==(i?2:1),"OBJ dimensions");
        check(input.vertexStride==7*sizeof(float) && input.texCoordStride==2*sizeof(float),"OBJ strides");
        const auto &texture=extra.textureDatas.front();
        check(texture.width==2 && texture.height==2 && texture.channels==3 && texture.flipY,"OBJ image metadata");
        check(texture.wraps[0]==TEX_WRAP_REPEAT && texture.wraps[1]==TEX_WRAP_REPEAT && texture.bits[0]==255,"OBJ texture contract");
        if(i==1)check(extra.vertexIndices==std::vector<int32_t>{0,1,2,0,2,3},"quad fan triangulation");
        if(i==2)check(extra.textureDatas.size()==1 && extra.materialDatas[0].textureData==extra.materialDatas[1].textureData,"shared PNG keeps one stable texture");
        if(i==3)check(extra.textureDatas.size()==2 && extra.textureDatas.back().bits[2]==255,"separate blue texture");
    }
    std::vector<std::string> invalid{
        "","v 0 0 0\n","v 0 0 0\nvt 0 0\n",obj_header+"f 1/1 2/2 3/3\n",
        obj_header+"usemtl absent\nf 1/1 2/2 3/3\n",
        "mtllib missing.mtl\n"+obj_header.substr(obj_header.find('\n')+1)+faces[0]};
    for(std::size_t i=0;i<invalid.size();++i){
        ++cases;auto file=directory/("invalid-"+std::to_string(i)+".obj");write_text(file,invalid[i]);
        CMLoadObj loader;in_model_data_t input{};ObjParser::ObjData data{};obj_extra_data_t extra;
        check(!loader.loadObj(path(file),input,data,extra),"invalid OBJ rejected");
    }
    {++cases;CMLoadObj loader;in_model_data_t input{};ObjParser::ObjData data{};obj_extra_data_t extra;
     check(!loader.loadObj(path(directory/"absent.obj"),input,data,extra),"missing OBJ rejected");}
    write_text(directory/"missing-image.mtl","newmtl red\nmap_Kd absent.png\n");
    write_text(directory/"missing-image.obj","mtllib missing-image.mtl\n"+obj_header.substr(obj_header.find('\n')+1)+faces[0]);
    {++cases;CMLoadObj loader;in_model_data_t input{};ObjParser::ObjData data{};obj_extra_data_t extra;
     check(!loader.loadObj(path(directory/"missing-image.obj"),input,data,extra),"missing PNG rejected");}
    CMLoadObj loader;
    for(int count=1;count<=5;++count)for(bool delimiter:{false,true}){
        ++cases;auto data=polygon(count,delimiter);int triangles=-1,max_poly=-1;
        bool valid=loader.checkObjData(data,triangles,max_poly);
        check(valid==(count==3 || count==4),"supported polygon arity");
        if(valid)check(triangles==count-2 && max_poly==count,"polygon triangle count");
    }
    for(int field:{0,1})for(int value:{-2,1000}){
        ++cases;auto data=polygon(3,true);int triangles,max_poly;
        if(field==0)data.vertices[0].coordIdx=value;else data.vertices[0].textureCoordIdx=value;
        check(!loader.checkObjIndex(data,triangles,max_poly),"invalid OBJ index rejected");
        check(!loader.checkObjData(data,triangles,max_poly),"index rejection propagates");
    }
    for(int mode=0;mode<5;++mode){
        ++cases;auto data=polygon(3,true);
        if(mode==0)data.usemtls.clear();
        if(mode==1)data.usemtls[0].face_start=1;
        if(mode==2)data.usemtls[0].face_end=3;
        if(mode==3){data.usemtls[0].face_end=0;data.usemtls.push_back({0,-1,3,-1,"red"});}
        if(mode==4)data.usemtls[0].face_end=0;
        check(loader.checkObjMtl(data,1)==(mode==4),"OBJ material intervals");
    }
    {++cases;auto data=polygon(3,true);data.usemtls[0].face_end=0;data.usemtls.push_back({0,-1,1,1,"blue"});
     check(loader.checkObjMtl(data,2),"consecutive material intervals");}
    {++cases;auto data=polygon(3,true);data.vertices[0].coordIdx=5;data.vertices[0].textureCoordIdx=4;int triangles,max_poly;
     check(loader.checkObjIndex(data,triangles,max_poly),"baseline defect: validator compares indices with float counts");}
    {++cases;auto data=polygon(3,true);auto quad=polygon(4,true);data.vertices.insert(data.vertices.end(),quad.vertices.begin(),quad.vertices.end());
     obj_extra_data_t extra;loader.makeExtraIncides(data,extra);
     check(extra.vertexIndices==std::vector<int32_t>{0,1,2,0,1,2,0,2,3},"mixed triangle and quad expansion");}
}

out_model_data_t output_mesh() {
    out_model_data_t data;data.vertices={{0,0,0},{1.25f,0,0},{0,-2.5f,3}};
    data.colors={{255,0,0},{0,0,255}};data.triangles={{{0,1,2},1},{{2,1,0},0}};return data;
}
void save_tests() {
    auto mesh=output_mesh();
    {++cases;CMSaveObj save;check(save.saveObj(mesh,path(directory/"saved.obj"),path(directory/"saved.mtl")),"OBJ/MTL save succeeds");
     check(read_text(directory/"saved.obj")=="mtllib saved.mtl\nv 0.000000 0.000000 0.000000\nv 1.250000 0.000000 0.000000\nv 0.000000 -2.500000 3.000000\nusemtl #ff00\nf 3 2 1\nusemtl #00ff\nf 1 2 3\n","exact OBJ material grouping, precision and one-based indices");
     check(read_text(directory/"saved.mtl")=="newmtl #ff00\nKd 1.000000 0.000000 0.000000\nnewmtl #00ff\nKd 0.000000 0.000000 1.000000\n","normalized MTL colors");}
    {++cases;CMSaveObj save;out_model_data_t empty;check(save.saveObj(empty,path(directory/"empty.obj"),path(directory/"empty.mtl")),"empty output saves");}
    {++cases;CMSaveObj save;check(!save.saveObj(mesh,path(directory/"absent/a.obj"),path(directory/"a.mtl")),"OBJ open error");}
    {++cases;CMSaveObj save;check(!save.saveObj(mesh,path(directory/"a.obj"),path(directory/"absent/a.mtl")),"MTL open error");}
    {++cases;CMSaveObj save;auto large=mesh;large.vertices.resize(4000,{1.25f,2.5f,-3.75f});
     check(save.saveObj(large,path(directory/"large.obj"),path(directory/"large.mtl")),"buffered large mesh saves");
     check(fs::file_size(directory/"large.obj")>102400,"large write crosses buffer threshold");}
    for(int stage=0;stage<4;++stage){
        ++cases;CMSaveObj save;auto data=mesh;
        if(stage==0)save.m_tmpWriteBuf.assign(102400,'x');
        if(stage==1)data.vertices.resize(4000,{1.25f,2.5f,-3.75f});
        if(stage==2)data.triangles.resize(13000,{{0,1,2},0});
        check(!save.saveObj(data,"/dev/full",path(directory/"failure.mtl")),"real output write failure propagates");
    }
    for(int stage=0;stage<3;++stage){
        ++cases;CMSaveObj save;
        if(stage==0)save.m_tmpWriteBuf.assign(102400,'x');
        if(stage==1)save.m_tmpWriteBuf.assign(102385,'x');
        check(!save.saveMtl(mesh,"/dev/full"),"MTL header, color or final flush failure");
    }
    for(int stage=0;stage<3;++stage){
        ++cases;CMSaveObj save;wxFile file("/dev/full",wxFile::write);check(file.IsOpened(),"Linux failure device opened");
        save.m_tmpWriteBuf.assign(102400,'x');
        bool result=stage==0?save.writeMtllib(file,"x.mtl"):stage==1?save.writeVertex(file,mesh):save.writeFace(file,mesh);
        check(!result,"private writer propagates failed buffer flush");
    }
    for(std::size_t prefill:{std::size_t(0),std::size_t(102399),std::size_t(102400)}){
        ++cases;CMSaveObj save;wxFile file(path(directory/"buffer.bin"),wxFile::write);
        check(save.flushWriteBuf(file),"empty flush succeeds");save.m_tmpWriteBuf.assign(prefill,'x');
        check(save.write(file,"abc"),"buffer boundary write");check(save.flushWriteBuf(file),"final flush");
        file.Close();check(fs::file_size(directory/"buffer.bin")==prefill+3,"no bytes lost across buffer boundary");
    }
    {++cases;auto data=mesh;data.colors={{1,16,0},{17,0,0}};CMSaveObj save;
     check(save.saveMtl(data,path(directory/"collision.mtl")),"collision fixture saves");
     auto text=read_text(directory/"collision.mtl");auto first=text.find("newmtl #1100\n");
     check(first!=std::string::npos && text.find("newmtl #1100\n",first+1)!=std::string::npos,"baseline defect: unpadded hexadecimal material names collide");}
}

template<class T> std::size_t append(tinygltf::Buffer &buffer,const std::vector<T> &values) {
    while(buffer.data.size()%4)buffer.data.push_back(0);
    std::size_t offset=buffer.data.size();const auto *bytes=reinterpret_cast<const unsigned char*>(values.data());
    buffer.data.insert(buffer.data.end(),bytes,bytes+values.size()*sizeof(T));return offset;
}
tinygltf::Model glb_model(int component=TINYGLTF_COMPONENT_TYPE_UNSIGNED_INT,int count=3,int mode=TINYGLTF_MODE_TRIANGLES) {
    tinygltf::Model model;model.asset.version="2.0";model.defaultScene=0;
    model.scenes.resize(1);model.scenes[0].nodes={0};model.nodes.resize(1);model.nodes[0].mesh=0;
    model.meshes.resize(1);model.meshes[0].primitives.resize(1);auto &primitive=model.meshes[0].primitives[0];
    primitive.indices=0;primitive.material=0;primitive.attributes={{"POSITION",1},{"TEXCOORD_0",2}};primitive.mode=mode;
    model.buffers.resize(1);auto &buffer=model.buffers[0];std::size_t index_offset,index_bytes;
    if(component==TINYGLTF_COMPONENT_TYPE_UNSIGNED_BYTE){std::vector<uint8_t> v;for(int i=0;i<count;++i)v.push_back(i);index_offset=append(buffer,v);index_bytes=v.size();}
    else if(component==TINYGLTF_COMPONENT_TYPE_UNSIGNED_SHORT){std::vector<uint16_t> v;for(int i=0;i<count;++i)v.push_back(i);index_offset=append(buffer,v);index_bytes=v.size()*2;}
    else {std::vector<uint32_t> v;for(int i=0;i<count;++i)v.push_back(i);index_offset=append(buffer,v);index_bytes=v.size()*4;}
    std::vector<float> positions,uv;
    for(int i=0;i<count;++i){positions.insert(positions.end(),{float(i%2),float(i/2),0});uv.insert(uv.end(),{float(i%2),float(i/2)});}
    auto position_offset=append(buffer,positions),uv_offset=append(buffer,uv);
    model.bufferViews.resize(3);
    const std::size_t offsets[]{index_offset,position_offset,uv_offset},lengths[]{index_bytes,positions.size()*4,uv.size()*4};
    for(int i=0;i<3;++i){model.bufferViews[i].buffer=0;model.bufferViews[i].byteOffset=offsets[i];model.bufferViews[i].byteLength=lengths[i];}
    model.accessors.resize(3);
    for(int i=0;i<3;++i){model.accessors[i].bufferView=i;model.accessors[i].count=count;model.accessors[i].componentType=i?TINYGLTF_COMPONENT_TYPE_FLOAT:component;model.accessors[i].type=i==0?TINYGLTF_TYPE_SCALAR:i==1?TINYGLTF_TYPE_VEC3:TINYGLTF_TYPE_VEC2;}
    model.materials.resize(1);model.materials[0].pbrMetallicRoughness.baseColorTexture.index=0;
    model.textures.resize(1);model.textures[0].source=0;model.textures[0].sampler=-1;
    model.images.resize(1);auto &image=model.images[0];image.width=1;image.height=1;image.component=3;image.bits=8;image.pixel_type=TINYGLTF_COMPONENT_TYPE_UNSIGNED_BYTE;image.image={255,0,0};image.mimeType="image/png";
    return model;
}
fs::path write_glb(const tinygltf::Model &source,const std::string &name) {
    auto model=source;auto file=directory/name;tinygltf::TinyGLTF writer;
    check(writer.WriteGltfSceneToFile(&model,file.string(),true,true,false,true),"real GLB fixture serialization");return file;
}
void glb_tests() {
    for(int component:{TINYGLTF_COMPONENT_TYPE_UNSIGNED_BYTE,TINYGLTF_COMPONENT_TYPE_UNSIGNED_SHORT,TINYGLTF_COMPONENT_TYPE_UNSIGNED_INT})
    for(int mode:{TINYGLTF_MODE_TRIANGLES,TINYGLTF_MODE_TRIANGLE_FAN,TINYGLTF_MODE_TRIANGLE_STRIP})
    for(int count:{3,4,5,7,8}){
        ++cases;auto model=glb_model(component,count,mode);CMLoadGlb loader;loader.m_baseIndex=0;glb_data_t data;CMLoadGlb::indices_info_t info;
        check(loader.addIndices(model,mode,0,data,info),"supported index representation");
        const int wanted=mode==TINYGLTF_MODE_TRIANGLES?count/3:count-2;
        check(info.cnt==wanted,"declared triangle count");std::vector<int32_t> expected;
        for(int i=0;i<wanted;++i){
            if(mode==TINYGLTF_MODE_TRIANGLES)expected.insert(expected.end(),{i*3,i*3+1,i*3+2});
            else if(mode==TINYGLTF_MODE_TRIANGLE_FAN)expected.insert(expected.end(),{0,i+1,i+2});
            else if(i%4<2){if(i%2)expected.insert(expected.end(),{i+1,i,i+2});else expected.insert(expected.end(),{i,i+1,i+2});}
        }
        check(data.texCoordIndices==expected,"baseline index expansion including strip omission defect");
        if(mode==TINYGLTF_MODE_TRIANGLE_STRIP && count>=5)check(int(data.texCoordIndices.size())<wanted*3,"strip defect stays visible");
    }
    for(int variant=0;variant<9;++variant){
        ++cases;auto model=glb_model();CMLoadGlb loader;loader.m_baseIndex=0;glb_data_t data;CMLoadGlb::indices_info_t info;int accessor=0,mode=TINYGLTF_MODE_TRIANGLES;
        if(variant==0)mode=TINYGLTF_MODE_LINE;
        if(variant==1)accessor=-1;if(variant==2)accessor=9;
        if(variant==3)model.accessors[0].bufferView=-1;if(variant==4)model.accessors[0].bufferView=9;
        if(variant==5)model.accessors[0].count=2;
        if(variant==6)model.bufferViews[0].buffer=-1;if(variant==7)model.bufferViews[0].buffer=9;
        if(variant==8)model.accessors[0].componentType=TINYGLTF_COMPONENT_TYPE_FLOAT;
        bool accepted=variant==0 || variant==5 || variant==8;
        check(loader.addIndices(model,mode,accessor,data,info)==accepted,"index metadata validation");
        check(data.texCoordIndices.empty(),"no indices emitted for invalid or unsupported primitive");
    }
    {++cases;CMLoadGlb loader;tinygltf::Node node;check(loader.getNodeMatrix(node).isIdentity(),"default node identity");
     node.translation={2,3,4};node.rotation={0,0,2,0};node.scale={2,3,4};Eigen::Vector4f v=loader.getNodeMatrix(node)*Eigen::Vector4f(1,1,1,1);
     check(v.isApprox(Eigen::Vector4f(0,0,8,1)),"TRS order and quaternion normalization");
     node.matrix={1,0,0,0,0,1,0,0,0,0,1,0,5,6,7,1};v=loader.getNodeMatrix(node)*Eigen::Vector4f(1,1,1,1);
     check(v.isApprox(Eigen::Vector4f(6,7,8,1)),"explicit column-major matrix overrides TRS");}
    for(int variant=0;variant<10;++variant){
        ++cases;auto model=glb_model();int material=0,index=-99;CMLoadGlb loader;
        if(variant==0)material=-1;if(variant==1)material=2;
        if(variant>=2)model.materials[0].pbrMetallicRoughness.baseColorTexture.index=-1;
        if(variant==3)model.materials[0].pbrMetallicRoughness.baseColorTexture.index=99;
        tinygltf::Value::Object ext,diffuse;
        if(variant>=5)ext["diffuseTexture"]=tinygltf::Value(diffuse);
        if(variant>=6){diffuse["index"]=variant==6?tinygltf::Value(1.0):tinygltf::Value(variant==9?99:0);ext["diffuseTexture"]=tinygltf::Value(diffuse);}
        if(variant>=4)model.materials[0].extensions["KHR_materials_pbrSpecularGlossiness"]=tinygltf::Value(ext);
        bool accepted=variant>=7;
        check(loader.getTextureIndex(model,material,index)==accepted,"texture fallback metadata validation");
        if(variant==9)check(index==99,"baseline defect: extension texture index is not bounds-checked");
    }
    for(int variant=0;variant<4;++variant){
        ++cases;auto model=glb_model();CMLoadGlb loader;glb_data_t data;data.texCoordIndices={0,1,2};in_model_data_t input{};
        if(variant==0)model.textures[0].source=-1;if(variant==1)model.textures[0].source=9;if(variant==2)model.images[0].bits=16;
        check(loader.addMaterial(model,0,input,data)==(variant==3),"image metadata validation");
        if(variant==3){check(!data.textureDatas[0].flipY && data.textureDatas[0].bits[0]==255,"GLB texture copied without Y flip");
            data.texCoordIndices.resize(6);check(loader.addMaterial(model,0,input,data),"repeat current material");check(data.materialDatas.size()==1 && data.materialDatas[0].endTriangleIndex==2,"adjacent image span coalesced");
            model.images.push_back(model.images[0]);model.images[1].image={0,0,255};model.textures[0].source=1;data.texCoordIndices.resize(9);
            check(loader.addMaterial(model,0,input,data),"second image creates span");model.textures[0].source=0;data.texCoordIndices.resize(12);
            check(loader.addMaterial(model,0,input,data),"earlier image reused");check(data.materialDatas.size()==3 && data.textureDatas.size()==2,"nonadjacent span retains shared texture");}
    }
    for(int sampler:{-1,0}){++cases;auto model=glb_model();model.samplers.resize(1);model.samplers[0].wrapS=TINYGLTF_TEXTURE_WRAP_MIRRORED_REPEAT;model.textures[0].sampler=sampler;
        texture_wrap_type_t wraps[2]{TEX_WRAP_CLAMP_TO_EDGE,TXT_WRAP_MIRRORED_REPEAT};CMLoadGlb loader;
        check(loader.getWrapType(model,0,wraps),"baseline sampler method reports success");
        check(wraps[0]==TEX_WRAP_CLAMP_TO_EDGE && wraps[1]==TXT_WRAP_MIRRORED_REPEAT,"baseline defect: default and valid samplers leave wrap outputs unchanged");}
    for(int variant=0;variant<16;++variant){
        ++cases;auto model=glb_model();auto &p=model.meshes[0].primitives[0];CMLoadGlb loader;loader.m_baseIndex=0;glb_data_t data;CMLoadGlb::indices_info_t info{2,1};
        if(variant==0)p.attributes.erase("POSITION");if(variant==1)p.attributes["POSITION"]=-1;if(variant==2)p.attributes["POSITION"]=9;
        if(variant==3)model.accessors[1].bufferView=-1;if(variant==4)model.accessors[1].bufferView=9;
        if(variant==5)model.bufferViews[1].buffer=-1;if(variant==6)model.bufferViews[1].buffer=9;
        if(variant==7)p.attributes.erase("TEXCOORD_0");if(variant==8)p.attributes["TEXCOORD_0"]=-1;if(variant==9)p.attributes["TEXCOORD_0"]=9;
        if(variant==10)model.accessors[2].bufferView=-1;if(variant==11)model.accessors[2].bufferView=9;
        if(variant==12)model.bufferViews[2].buffer=-1;if(variant==13)model.bufferViews[2].buffer=9;
        if(variant==14)info.maxIndex=3;if(variant==15)model.accessors[2].count=2;
        check(!loader.addCoords(model,p,info,Eigen::Matrix4f::Identity(),data),"coordinate metadata rejection");
    }
    for(int variant=0;variant<8;++variant){
        ++cases;auto model=glb_model();CMLoadGlb loader;loader.m_baseIndex=0;glb_data_t data;in_model_data_t input{};int node=0;
        if(variant==0)node=-1;if(variant==1)node=9;if(variant==2)model.nodes[0].mesh=9;
        if(variant==3)model.nodes[0].children={0};if(variant==4)model.nodes[0].children={9};
        if(variant==5)model.meshes[0].primitives[0].indices=-1;
        if(variant==6)model.meshes[0].primitives[0].material=-1;
        if(variant==7)model.meshes[0].primitives[0].attributes.clear();
        check(loader.addNode(model,node,Eigen::Matrix4f::Identity(),input,data)==(variant==2),"node validation and invalid-mesh skip contract");
    }
    auto valid=write_glb(glb_model(),"valid.glb");
    {++cases;CMLoadGlb loader;in_model_data_t input{};glb_data_t data;
     check(loader.loadGlb(path(valid),input,data),"public GLB loader");
     check(input.triangleCnt==1 && input.vertexCnt==3 && input.materialCnt==1 && input.texCoordCnt==3,"public GLB dimensions");
     check(input.vertexStride==12 && input.texCoordStride==8 && input.faceIndexStride==12,"public GLB strides");
     check(data.vertexIndices==std::vector<int32_t>{0,1,2},"public GLB remapped indices");}
    {++cases;auto model=glb_model();model.nodes.resize(3);model.nodes[0].mesh=-1;model.nodes[0].translation={2,0,0};model.nodes[0].children={1,2};
     for(int i:{1,2}){model.nodes[i].mesh=0;model.nodes[i].translation={0,3,0};}
     auto file=write_glb(model,"hierarchy.glb");CMLoadGlb loader;in_model_data_t input{};glb_data_t data;
     check(loader.loadGlb(path(file),input,data),"nested GLB load");
     check(input.triangleCnt==2 && input.vertexCnt==3 && input.texCoordCnt==6,"shared positions deduplicated, UV identity retained");
     check(data.vertices[0]==2 && data.vertices[1]==3,"parent-child transforms compose");}
    for(int variant=0;variant<7;++variant){
        ++cases;auto model=glb_model();auto file=directory/("bad-"+std::to_string(variant)+".glb");
        if(variant==0)file=directory/"absent.glb";
        else if(variant==1)write_text(file,"not a glb");
        else {if(variant==2)model.defaultScene=7;if(variant==3)model.defaultScene=-1;if(variant==4)model.scenes[0].nodes.clear();if(variant==5)model.meshes[0].primitives[0].mode=TINYGLTF_MODE_LINE;if(variant==6)model.nodes[0].children={0};file=write_glb(model,file.filename().string());}
        CMLoadGlb loader;in_model_data_t input{};glb_data_t data;check(!loader.loadGlb(path(file),input,data),"invalid public GLB rejected");
    }
}
void facade_tests() {
    ConvertModel converter;in_cvt_params_t params;params.minModelExtent=0;params.subdivideMaxEdgeLenRatio=300;params.colorMinAreaRatio=0;
    {++cases;convert_model_data_t data;check(converter.clusterColors(data,2).empty(),"uninitialized facade palette");check(!converter.doConvert(data,{},"x","y"),"uninitialized conversion fails");
     check(!converter.initConvertObj(path(directory/"absent.obj"),params,data),"OBJ init failure");check(!converter.initConvertGlb(path(directory/"absent.glb"),params,data),"GLB init failure");}
    for(bool glb:{false,true})for(bool error:{false,true}){
        ++cases;convert_model_data_t data;
        bool ok=glb?converter.initConvertGlb(path(directory/"valid.glb"),params,data):converter.initConvertObj(path(directory/"valid-1.obj"),params,data);
        check(ok,"facade initializes original converter");check(data.objExtraData.vertexIndices.empty() && data.glbData.vertices.empty(),"copied geometry released after initialization");
        auto colors=converter.clusterColors(data,1);check(colors==cvt_colors_t{{255,0,0}},"facade color sampling");
        check(converter.doConvert(data,colors,path(directory/(error?"absent/facade.obj":"facade.obj")),path(directory/"facade.mtl"))==!error,"facade save outcome");
        check(!data.convertProc,"conversion consumed even if save fails");
    }
}
}
int main(int argc,char **argv) {
    try {
        if(argc!=2)throw std::runtime_error("fixture directory required");
        directory=argv[1];fs::create_directories(directory);
        wxApp::SetInstance(new wxAppConsole);
        if(!wxEntryStart(argc,argv))throw std::runtime_error("wx initialization failed");
        wxImage::AddHandler(new wxPNGHandler);
        obj_tests();save_tests();glb_tests();facade_tests();
        wxEntryCleanup();
        std::cout<<"PASS conversion-io: "<<cases<<" cases, "<<assertions<<" assertions\n";
        return 0;
    } catch(const std::exception &error) {
        std::cerr<<"FAIL conversion-io: "<<error.what()<<" after "<<assertions<<" assertions\n";return 1;
    }
}
