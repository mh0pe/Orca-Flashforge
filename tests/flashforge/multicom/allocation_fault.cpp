// Only the test executable defines replaceable allocation functions. The
// production source is unchanged. The first injected failure disarms itself.
#include "fixture.hpp"
#include <cstdlib>
#include <new>

namespace fixture::allocation {
thread_local long remaining=-1;
thread_local bool did_trigger=false;
void arm(long count){remaining=count;did_trigger=false;}
void disable(){remaining=-1;}
bool triggered(){return did_trigger;}
void *allocate(std::size_t size){
    if(remaining==0){remaining=-1;did_trigger=true;throw std::bad_alloc();}
    if(remaining>0)--remaining;
    if(void *value=std::malloc(size?size:1))return value;
    throw std::bad_alloc();
}
}
void *operator new(std::size_t size){return fixture::allocation::allocate(size);}
void *operator new[](std::size_t size){return fixture::allocation::allocate(size);}
void operator delete(void *value)noexcept{std::free(value);}
void operator delete[](void *value)noexcept{std::free(value);}
void operator delete(void *value,std::size_t)noexcept{std::free(value);}
void operator delete[](void *value,std::size_t)noexcept{std::free(value);}
