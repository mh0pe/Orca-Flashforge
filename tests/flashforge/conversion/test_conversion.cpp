#include <algorithm>
#include <array>
#include <cmath>
#include <cstdint>
#include <iostream>
#include <map>
#include <numeric>
#include <stdexcept>
#include <string>
#include <vector>
#include "ConvertModelProc.hpp"
#include "ConvertModelUtils.hpp"
#include "KMeansCluster.hpp"
#include "MakeOutData.hpp"
#include "MeshSubdivide.hpp"
#include "MeshSubdivideBase.hpp"
#include "RemoveSmallPatches.hpp"
#include "SampleColorData.hpp"
#include "TextureSample.hpp"
#include "Vertex2FaceColor.hpp"
using namespace Slic3r::GUI;
namespace {
std::size_t cases = 0, assertions = 0;
void check(bool value, const std::string &message) { ++assertions; if (!value) throw std::runtime_error(message); }
void near(double value, double expected, const std::string &message) {
    check(std::isfinite(value) && std::isfinite(expected) && std::abs(value - expected) <= 1e-5 * std::max(1.0, std::abs(expected)), message);
}
const std::array<texture_wrap_type_t, 3> wraps{TEX_WRAP_CLAMP_TO_EDGE, TEX_WRAP_REPEAT, TXT_WRAP_MIRRORED_REPEAT};
int wrap_spec(int p, int size, texture_wrap_type_t mode) {
    if (mode == TEX_WRAP_CLAMP_TO_EDGE) return std::max(0, std::min(size - 1, p));
    int period = mode == TEX_WRAP_REPEAT ? size : 2 * size;
    int q = ((p % period) + period) % period;
    return mode == TEX_WRAP_REPEAT || q < size ? q : period - 1 - q;
}
void texture_tests() {
    for (int width : {1, 2, 4, 8}) for (int height : {1, 2, 4})
    for (int channels : {3, 4}) for (bool flip : {false, true}) for (auto wx : wraps) for (auto wy : wraps) {
        ++cases;
        int stride = width * channels + 7;
        std::vector<uint8_t> pixels(height * stride, 233);
        for (int y = 0; y < height; ++y) for (int x = 0; x < width; ++x) {
            pixels[y * stride + x * channels] = x * 11;
            pixels[y * stride + x * channels + 1] = y * 17;
            pixels[y * stride + x * channels + 2] = (x + y) * 7;
        }
        in_texture_data_t data{pixels.data(), width, height, channels, stride, {wx, wy}, flip};
        TextureSample sample(data);
        for (int py = -17; py <= 17; ++py) for (int px = -17; px <= 17; ++px) {
            int x = wrap_spec(px, width, wx), y = wrap_spec(py, height, wy);
            if (flip) y = height - y - 1;
            cvt_color_t expected{uint8_t(x * 11), uint8_t(y * 17), uint8_t((x + y) * 7)};
            check(sample.getTextureColor((px + 0.5f) / width, (py + 0.5f) / height) == expected, "texture wrap/stride/flip contract");
        }
        check(sample.getTextureColor(0, 0) == sample.getTextureColor(0.5f / width, 0.5f / height), "fractional coordinate truncates toward zero");
    }
}
void dump_wrap_oracle() {
    for (int size : {1, 2, 4, 8, 16}) {
        std::vector<uint8_t> pixels(size * 3);
        for (int i = 0; i < size; ++i) pixels[i * 3] = i;
        for (int mode = 0; mode < 3; ++mode) {
            in_texture_data_t data{pixels.data(), size, 1, 3, size * 3, {wraps[mode], TEX_WRAP_CLAMP_TO_EDGE}, false};
            TextureSample sample(data);
            for (int p = -128; p <= 128; ++p)
                std::cout << size << ' ' << mode << ' ' << p << ' ' << int(sample.getTextureColor((p + 0.5f) / size, 0.5f)[0]) << '\n';
        }
    }
}
void utility_tests() {
    ++cases;
    ConvertModelUtils::PointHash hash;
    check(hash({0, 0, 0}) == hash({-0.0f, -0.0f, -0.0f}), "signed zero hash equality");
    for (int mask = 0; mask < 8; ++mask) {
        std::array<float, 3> point{mask & 1 ? 1.25f : 0, mask & 2 ? -2.5f : 0, mask & 4 ? 3.75f : 0};
        check(hash(point) == hash(point), "point hash deterministic");
    }
    ConvertModelUtils::EdgeHash edge_hash;
    check(edge_hash({2, 7}) == edge_hash({7, 2}), "reverse edge hash bucket");
    ConvertModelProc::RootPointHash root_hash;
    ConvertModelProc::RootPointEqual equal;
    cvt_root_point_t root{};
    for (int field = 0; field < 6; ++field) {
        auto other = root;
        if (field < 3) other.coord[field] = 1;
        else if (field < 5) other.texCoord[field - 3] = 1;
        else other.texIndex = 1;
        check(!equal(root, other) && equal(other, other), "root point identity includes every geometry/material field");
        check(root_hash(other) == root_hash(other), "root point hash deterministic");
    }
    cvt_root_half_edge_t edge;
    edge.twin = -1; edge.points = {{1, 0, false}, {2, CvtEdgePosMax, false}};
    check(ConvertModelUtils::findPoint(edge, 0)->rootPoint == 1, "first point lookup");
    check(ConvertModelUtils::findPoint(edge, CvtEdgePosMax)->rootPoint == 2, "last point lookup");
    check(ConvertModelUtils::findPoint(edge, 5) == edge.points.end(), "interior missing point");
    const auto &read_only = edge;
    check(ConvertModelUtils::findPoint(read_only, 0)->rootPoint == 1, "const first point lookup");
    check(ConvertModelUtils::findPoint(read_only, 5) == read_only.points.end(), "const missing point lookup");
    auto inserted = ConvertModelUtils::insertPoint(edge, {3, 100, false});
    check(inserted->rootPoint == 3 && edge.points[1].pos == 100, "sorted insertion");
    ConvertModelUtils::insertPoint(edge, {4, 100, false});
    check(edge.points[1].rootPoint == 3 && edge.points[2].rootPoint == 4, "equal-position insertion is stable");
    for (cvt_color_t a : cvt_colors_t{{0,0,0},{255,0,0},{0,255,0},{0,0,255}}) {
        check(ConvertModelUtils::getColorDist2(a, a) == 0, "color distance identity");
        for (cvt_color_t b : cvt_colors_t{{0,0,0},{255,255,255}})
            check(ConvertModelUtils::getColorDist2(a,b) == ConvertModelUtils::getColorDist2(b,a), "color distance symmetry");
    }
    int index = -1;
    check(ConvertModelUtils::getColorMinDist2({{0,0,0},{255,0,0},{255,0,0}}, {255,0,0}, index) == 0 && index == 1, "nearest palette color keeps first tie");
    float a[3]{0,0,0}, b[3]{3,0,0}, c[3]{0,4,0};
    near(ConvertModelUtils::getTriangleArea(a,b,c), 6, "right triangle area");
    near(ConvertModelUtils::getTriangleArea(a,a,c), 0, "degenerate triangle area");
}
void clustering_tests() {
    ++cases;
    cvt_color_datas_t weighted{{{255,0,0},1},{{0,0,255},3}};
    KMeansCluster one(weighted);
    check(one.clusterColors(1) == cvt_colors_t{{64,0,191}}, "weighted single centroid");
    KMeansCluster unchanged(weighted);
    check(unchanged.clusterColors(4) == cvt_colors_t{{255,0,0},{0,0,255}}, "large palette preserves sample order");
    cvt_color_datas_t groups{{{0,0,200},1},{{0,0,240},1},{{200,0,0},1},{{240,0,0},1}};
    for (int iterations : {0,1,100}) {
        ++cases;
        KMeansCluster cluster(groups);
        auto colors = cluster.clusterColors(2, iterations);
        check(colors.size() == 2, "two clusters retained at every iteration budget");
        if (iterations == 100) check(colors == cvt_colors_t{{0,0,220},{220,0,0}}, "separated weighted groups");
    }
    groups.push_back({{0,200,0},1}); groups.push_back({{0,240,0},1});
    KMeansCluster three(groups);
    check(three.clusterColors(3) == cvt_colors_t{{0,0,220},{0,220,0},{220,0,0}}, "three separated groups");
    cvt_color_datas_t empty; KMeansCluster zero(empty);
    check(zero.clusterColors(2).empty(), "empty input for non-single cluster request");
}
struct Mesh {
    cvt_faces_t faces;
    cvt_root_half_edges_t edges;
    cvt_root_points_t points;
    std::vector<uint8_t> pixels;
    texture_sample_ptrs_t textures;
    cvt_colors_t palette{{0,0,0},{255,0,0},{0,255,0},{0,0,255}};
    Mesh(const std::vector<std::array<float,3>> &vertices, const std::vector<std::array<int32_t,3>> &triangles, int pattern) : pixels(48) {
        for (int y=0;y<4;++y) for(int x=0;x<4;++x) {
            int color = pattern == 0 ? 1 : pattern == 1 ? (x+y)%4 : pattern == 2 ? x%4 : (x==0 && y==0 ? 1 : 3);
            for(int k=0;k<3;++k) pixels[(4*y+x)*3+k]=palette[color][k];
        }
        in_texture_data_t data{pixels.data(),4,4,3,12,{TEX_WRAP_REPEAT,TEX_WRAP_REPEAT},false};
        textures.emplace_back(new TextureSample(data));
        for(std::size_t i=0;i<vertices.size();++i) {
            cvt_root_point_t point{}; std::copy(vertices[i].begin(),vertices[i].end(),point.coord);
            point.texCoord[0]=0.125f+float((i*3)%4)/4; point.texCoord[1]=0.125f+float((i*2)%4)/4;
            point.color=textures[0]->getTextureColor(point.texCoord[0],point.texCoord[1]); points.push_back(point);
        }
        std::map<std::pair<int,int>,int> pending;
        for(auto triangle:triangles) {
            cvt_face_t face{}; face.children.fill(-1);
            for(int e=0;e<3;++e) {
                int a=triangle[e],b=triangle[(e+1)%3],i=edges.size();
                cvt_root_half_edge_t edge; edge.twin=-1; edge.points={{a,0,false},{b,CvtEdgePosMax,false}};
                auto twin=pending.find({b,a});
                if(twin!=pending.end()){edge.twin=twin->second;edges[twin->second].twin=i;pending.erase(twin);}
                else pending[{a,b}]=i;
                edges.push_back(edge);face.edges[e]={i,{0,CvtEdgePosMax}};
            }
            faces.push_back(face);
        }
    }
};
double area(const out_model_data_t &data) {
    double result=0;
    for(auto face:data.triangles) {
        for(int index:face.vertexIndices) check(index>=0 && std::size_t(index)<data.vertices.size(),"output vertex in bounds");
        check(face.colorIndex>=0 && std::size_t(face.colorIndex)<data.colors.size(),"output color in bounds");
        auto a=data.vertices[face.vertexIndices[0]],b=data.vertices[face.vertexIndices[1]],c=data.vertices[face.vertexIndices[2]];
        result+=std::abs(a[0]*(b[1]-c[1])+b[0]*(c[1]-a[1])+c[0]*(a[1]-b[1]))/2;
    }
    return result;
}
void subdivision_tests() {
    std::vector<std::array<float,3>> vertices{{0,0,0},{2,0,0},{0.25f,0.75f,0}};
    for(int pattern=0;pattern<4;++pattern) for(bool reverse:{false,true}) for(int rotation=0;rotation<3;++rotation)
    for(float limit:{0.4f,0.8f,1.8f,1.95f,2.0f,3.0f}) {
        ++cases; std::array<int32_t,3> tri{0,1,2}; if(reverse) std::swap(tri[1],tri[2]);std::rotate(tri.begin(),tri.begin()+rotation,tri.end());
        Mesh mesh(vertices,{tri},pattern); SampleColorData sampling(mesh.faces,mesh.edges,mesh.points,mesh.textures);
        auto samples=sampling.getColorDatas(1,limit);double weight=0;
        for(auto sample:samples){check(sample.weight>=0 && std::isfinite(sample.weight),"nonnegative finite sampling weight");weight+=sample.weight;}
        near(weight,2.25,"sampling weight conserves three times triangle area");
        MeshSubdivide(mesh.faces,mesh.edges,mesh.points,mesh.palette,mesh.textures).subdivideRootFaces(1,limit);
        Vertex2FaceColor(mesh.faces,mesh.edges,mesh.points).subdivideMixedColorFaces(1);
        out_model_data_t out;MakeOutData(mesh.faces,mesh.edges,mesh.points).makeData(1,out);
        check(!out.triangles.empty(),"subdivision retains faces");near(area(out),0.75,"subdivision conserves area");
        if(pattern==0)check(out.triangles.size()==1,"uniform color discards unnecessary subdivisions");
    }
    for(int pattern=0;pattern<3;++pattern) {
        ++cases; Mesh mesh({{0,0,0},{1,0,0},{1,1,0},{0,1,0}},{{0,1,2},{0,2,3}},pattern);
        MeshSubdivide(mesh.faces,mesh.edges,mesh.points,mesh.palette,mesh.textures).subdivideRootFaces(2,0.35f);
        Vertex2FaceColor(mesh.faces,mesh.edges,mesh.points).subdivideMixedColorFaces(2);
        out_model_data_t out;MakeOutData make(mesh.faces,mesh.edges,mesh.points);make.makeData(2,out);near(area(out),1,"twin subdivision conserves quad area");
        auto faces=out.triangles.size(),points=out.vertices.size();make.makeData(2,out);
        check(out.triangles.size()==2*faces && out.vertices.size()==2*points,"output builder appends");
    }
}
struct BaseProbe:MeshSubdivideBase {
    BaseProbe(Mesh &m):MeshSubdivideBase(m.faces,m.edges,m.points,m.palette,m.textures){}
    using MeshSubdivideBase::insertRootPoint;using MeshSubdivideBase::pushRootEdgePair;
    using MeshSubdivideBase::setIsolatedData;using MeshSubdivideBase::insertTwinRootPoint;using MeshSubdivideBase::getTextureColor;
};
void half_edge_tests() {
    ++cases;Mesh mesh({{0,0,0},{2,0,0},{0,1,0}},{{0,1,2}},0);BaseProbe base(mesh);
    auto pair=base.pushRootEdgePair(0,1);check(mesh.edges[pair.first].twin==pair.second && mesh.edges[pair.second].twin==pair.first,"reversed twin pair");
    auto end=base.insertRootPoint(mesh.edges[pair.first],0);check(end.first==0 && !end.second,"endpoint reuse");
    auto middle=base.insertRootPoint(mesh.edges[pair.first],CvtEdgePosMax/2);check(middle.second,"new midpoint");near(mesh.points[middle.first].coord[0],1,"midpoint interpolation");
    cvt_half_edge_t edge{pair.first,{0,CvtEdgePosMax}};base.setIsolatedData(edge,middle.first,CvtEdgePosMax/2);
    check(mesh.edges[pair.second].points.size()==3 && mesh.edges[pair.second].points[1].isolated,"isolated paired midpoint");
    cvt_half_edge_t twin{pair.second,{0,CvtEdgePosMax}};base.setIsolatedData(twin,middle.first,CvtEdgePosMax/2);
    check(!mesh.edges[pair.second].points[1].isolated && mesh.edges[pair.second].points.size()==3,"paired midpoint becomes shared");
    auto p0=mesh.points[0],p1=mesh.points[1];p0.texCoord[0]=0.25f;p1.texCoord[0]=0.75f;
    int a=mesh.points.size();mesh.points.push_back(p0);int b=mesh.points.size();mesh.points.push_back(p1);
    mesh.edges[pair.second].points.front().rootPoint=b;mesh.edges[pair.second].points.back().rootPoint=a;
    int seam=base.insertTwinRootPoint(edge,middle.first,CvtEdgePosMax/2);check(seam!=middle.first,"UV seam distinct root");
    near(mesh.points[seam].coord[0],1,"UV seam geometry");near(mesh.points[seam].texCoord[0],0.5,"UV seam interpolation");
    mesh.textures.clear();check(base.getTextureColor(0,0,0)==cvt_color_t{0,0,0},"untextured fallback");
}
void patch_tests() {
    out_model_data_t mesh;
    mesh.vertices={{0,0,0},{10,0,0},{10,10,0},{0,10,0},{0.01f,0.01f,0}};
    mesh.colors={{255,0,0},{0,0,255}};
    mesh.triangles={{{0,1,4},0},{{1,2,4},1},{{2,3,4},1},{{3,0,4},0}};
    float dimensions[3]{10,10,0};
    for(float threshold:{0.0f,-1.0f}){++cases;auto copy=mesh;RemoveSmallPatches().mergeSmallPatchesColor(copy,dimensions,threshold);check(copy.triangles[0].colorIndex==0,"disabled patch merge");}
    ++cases;RemoveSmallPatches().mergeSmallPatchesColor(mesh,dimensions,100);
    check(std::all_of(mesh.triangles.begin(),mesh.triangles.end(),[](auto f){return f.colorIndex==1;}),"small red patch merges to blue");near(area(mesh),100,"patch merge preserves area");
    ++cases;out_model_data_t detached;detached.vertices={{0,0,0},{.01f,0,0},{0,.01f,0}};detached.colors={{255,0,0}};detached.triangles={{{0,1,2},0}};
    RemoveSmallPatches().mergeSmallPatchesColor(detached,dimensions,100);check(detached.triangles[0].colorIndex==0,"isolated patch keeps color");
    out_model_data_t empty;RemoveSmallPatches().mergeSmallPatchesColor(empty,dimensions,100);check(empty.triangles.empty(),"empty patch input");
    for(int pattern=0;pattern<3;++pattern){
        ++cases;out_model_data_t grid;grid.colors={{255,0,0},{0,255,0},{0,0,255}};
        for(int y=0;y<=4;++y)for(int x=0;x<=4;++x)grid.vertices.push_back({float(x),float(y),0});
        for(int y=0;y<4;++y)for(int x=0;x<4;++x){int a=y*5+x;grid.triangles.push_back({{a,a+1,a+6},(x+y+pattern)%3});grid.triangles.push_back({{a,a+6,a+5},(x+y+1+pattern)%3});}
        float size[3]{4,4,0};RemoveSmallPatches().mergeSmallPatchesColor(grid,size,pattern==0?100:10000);
        check(grid.triangles.size()==32 && grid.vertices.size()==25,"grid topology unchanged");near(area(grid),16,"grid merge preserves area");
    }
    ++cases;out_model_data_t tetra;tetra.vertices={{0,0,0},{1,0,0},{0,1,0},{0,0,1}};tetra.colors={{255,0,0},{0,255,0},{0,0,255}};
    tetra.triangles={{{0,2,1},0},{{0,1,3},1},{{1,2,3},2},{{2,0,3},2}};float size[3]{1,1,1};RemoveSmallPatches().mergeSmallPatchesColor(tetra,size,100000);
    int color=tetra.triangles.front().colorIndex;check(std::all_of(tetra.triangles.begin(),tetra.triangles.end(),[color](auto f){return f.colorIndex==color;}),"three-neighbor closed surface merges to one color");
}
void pipeline_tests() {
    struct Vertex{float xyz[3];float unused;};struct UV{float uv[2];float unused;};struct Index{int32_t vertex,uv;};
    std::vector<Vertex> vertices{{{0,0,0},99},{{2,0,0},99},{{2,1,0},99},{{0,1,0},99}};
    std::vector<UV> uv{{{.25f,.25f},88},{{.75f,.25f},88},{{.75f,.75f},88},{{.25f,.75f},88}};
    std::vector<Index> indices{{0,0},{1,1},{2,2},{0,0},{2,2},{3,3}};
    uint8_t red[3]{255,0,0},blue[3]{0,0,255};in_texture_data_t textures[2]{{red,1,1,3,3,{TEX_WRAP_CLAMP_TO_EDGE,TEX_WRAP_CLAMP_TO_EDGE},false},{blue,1,1,3,3,{TEX_WRAP_CLAMP_TO_EDGE,TEX_WRAP_CLAMP_TO_EDGE},false}};
    for(bool two:{false,true})for(bool rotate:{false,true})for(float print_size:{.5f,20.f})for(float minimum:{0.f,5.f}){
        ++cases;in_material_data_t materials[2]{{two?1:0,&textures[0]},{2,&textures[1]}};
        in_model_data_t input{vertices[0].xyz,uv[0].uv,&indices[0].vertex,&indices[0].uv,materials,4,4,2,two?2:1,sizeof(Vertex),sizeof(UV),sizeof(Index),sizeof(Index),3*sizeof(Index)};
        in_cvt_params_t params;params.transCoordSys=rotate;params.minModelExtent=minimum;std::fill(std::begin(params.maxPrintSize),std::end(params.maxPrintSize),print_size);params.subdivideMaxEdgeLenRatio=300;params.colorMinAreaRatio=0;
        ConvertModelProc proc(input,params);auto palette=proc.clusterColors(2);check(palette.size()==(two?2:1),"material color sampling");out_model_data_t out;proc.doConvert(palette,out);
        check(out.triangles.size()==2 && out.vertices.size()==4,"uniform conversion preserves topology");double expected=print_size<2?print_size:std::max(2.f,minimum);double extent[3]{};
        for(auto point:out.vertices)for(int axis=0;axis<3;++axis)extent[axis]=std::max(extent[axis],std::abs(double(point[axis])));
        near(extent[0],expected,"print/minimum scaling");near(extent[rotate?2:1],expected/2,"coordinate rotation shape");near(extent[rotate?1:2],0,"coordinate rotation planar axis");
        auto count=out.triangles.size();proc.doConvert(palette,out);check(out.triangles.size()==count,"consumed converter no-op");
    }
    ++cases;in_material_data_t material{0,&textures[0]};in_model_data_t input{vertices[0].xyz,uv[0].uv,&indices[0].vertex,&indices[0].uv,&material,1,1,0,1,sizeof(Vertex),sizeof(UV),sizeof(Index),sizeof(Index),3*sizeof(Index)};
    in_cvt_params_t params;ConvertModelProc proc(input,params);check(proc.clusterColors(2).empty(),"zero-face palette");out_model_data_t out;proc.doConvert({},out);check(out.triangles.empty(),"zero-face output");
    out.vertices.push_back({2,3,4});proc.transformModel(out);check(out.vertices[0]==std::array<float,3>{2,3,4},"infinite zero-extent scaling not applied");
}
}
int main(int argc,char **argv){
    try{if(argc>1 && std::string(argv[1])=="--wrap-oracle"){dump_wrap_oracle();return 0;}
        texture_tests();utility_tests();clustering_tests();subdivision_tests();half_edge_tests();patch_tests();pipeline_tests();
        std::cout<<"PASS conversion: "<<cases<<" cases, "<<assertions<<" assertions\n";return 0;
    }catch(const std::exception &error){std::cerr<<"FAIL conversion: "<<error.what()<<" after "<<assertions<<" assertions\n";return 1;}
}
