// Test the complete, unchanged header implementation and its custom CSS path.
#define NANOSVG_IMPLEMENTATION
#ifndef NANOSVG_TEST_HEADER
#define NANOSVG_TEST_HEADER "nanosvg/nanosvg.h"
#endif
#include NANOSVG_TEST_HEADER
#include <cstdint>
#include <cstdio>
#include <iostream>
#include <memory>
#include <stdexcept>
#include <string>
#include <vector>

namespace {
std::size_t cases=0,assertions=0;
void check(bool value,const char *message){++assertions;if(!value)throw std::runtime_error(message);}
using Image=std::unique_ptr<NSVGimage,decltype(&nsvgDelete)>;
Image parse(std::string body){
    std::string xml="<svg xmlns=\"http://www.w3.org/2000/svg\" width=\"100\" height=\"100\">"+body+"</svg>";
    std::vector<char> bytes(xml.begin(),xml.end());bytes.push_back(0);
    return Image(nsvgParse(bytes.data(),"px",96),nsvgDelete);
}
std::string rect(const std::string &attributes){return "<rect x=\"1\" y=\"2\" width=\"8\" height=\"9\" "+attributes+"/>";}
void fill(const Image &image,unsigned red,unsigned green,unsigned blue){
    check(bool(image) && image->shapes,"parsed rectangle exists");
    auto &shape=*image->shapes;check(shape.fill.type==NSVG_PAINT_COLOR,"solid fill");
    check((shape.fill.color&0xffffff)==(red|(green<<8)|(blue<<16)),"rectangle RGB matches CSS contract");
    check(shape.bounds[0]==1 && shape.bounds[1]==2 && shape.bounds[2]==9 && shape.bounds[3]==11,"geometry unchanged by style resolution");
}
void tests(){
    {++cases;auto image=parse(rect("fill=\"#123456\""));fill(image,0x12,0x34,0x56);}
    {++cases;auto image=parse("<style>.paint{fill:#231815;stroke:#fff;stroke-width:2;}</style>"+rect("class=\"paint\""));fill(image,0x23,0x18,0x15);
     check(image->shapes->stroke.type==NSVG_PAINT_COLOR && (image->shapes->stroke.color&0xffffff)==0xffffff,"class stroke");check(image->shapes->strokeWidth==2,"class stroke width");}
    {++cases;auto image=parse("<style>.paint{fill:red;}</style>"+rect("class=\"absent\""));fill(image,0,0,0);}
    {++cases;auto image=parse(rect("class=\"paint\""));fill(image,0,0,0);}
    {++cases;auto image=parse("<style></style>"+rect("class=\"paint\""));fill(image,0,0,0);}
    {++cases;auto image=parse("<style>.paint{fill:red;}.paint{fill:blue;}</style>"+rect("class=\"paint\""));fill(image,255,0,0);}
    {++cases;auto image=parse("<style>.red{fill:red;}.blue{fill:blue;}</style>"+rect("class=\"red blue\""));fill(image,0,0,0);}
    {++cases;auto image=parse("<style>.red {fill:red;}</style>"+rect("class=\"red\""));fill(image,0,0,0);}
    {++cases;auto image=parse("<style>.red{fill:red;}</style>"+rect("class=\"red\" style=\"fill:blue\""));fill(image,0,0,255);}
    {++cases;auto image=parse(rect("class=\"red\"")+"<style>.red{fill:red;}</style>"+rect("class=\"red\""));fill(image,0,0,0);
     check(image->shapes->next && (image->shapes->next->fill.color&0xffffff)==255,"style affects subsequent shapes only");}
    {++cases;std::string styles="<style>",shapes;
     for(int i=0;i<12;++i){char rgb[8];std::snprintf(rgb,sizeof(rgb),"%02x0102",i*10);styles+=".c"+std::to_string(i)+"{fill:#"+rgb+";}";shapes+=rect("class=\"c"+std::to_string(i)+"\"");}
     auto image=parse(styles+"</style>"+shapes);check(bool(image),"many classes parsed");auto *shape=image->shapes;
     for(int i=0;i<12;++i){check(shape && (shape->fill.color&0xffffff)==unsigned(i*10|(1<<8)|(2<<16)),"CSS storage expansion preserves each class");shape=shape->next;}
     check(!shape,"twelve shapes retain order");}
    {++cases;auto image=parse("<style>.red{fill:red;}</style><style>.blue{fill:blue;}</style>"+rect("class=\"blue\""));fill(image,0,0,255);}
}
}
int main(int argc,char **argv){
    if(argc>1 && std::string(argv[1])=="--malformed-style"){
        // Run only in an isolated ASan process, with no coverage credit.
        auto image=parse("<style>.broken{fill:red</style>");
        std::cerr<<"Malformed style unexpectedly returned\n";return 2;
    }
    try{tests();std::cout<<"PASS nanosvg: "<<cases<<" cases, "<<assertions<<" assertions\n";return 0;}
    catch(const std::exception &error){std::cerr<<"FAIL nanosvg: "<<error.what()<<"\n";return 1;}
}
