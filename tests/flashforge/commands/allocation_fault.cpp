// Uninstrumented one-shot ordinary allocation failure injection.
#include "allocation_fault.hpp"
#include <atomic>
#include <cstdlib>
#include <new>
namespace {
thread_local bool enabled = false, triggered = false;
thread_local std::size_t failureIndex = 0, calls = 0;
std::atomic<long long> liveBlocks{0};
void *allocate(std::size_t bytes)
{
    if (enabled && calls++ == failureIndex) {
        enabled = false; triggered = true; throw std::bad_alloc();
    }
    if (void *result = std::malloc(bytes ? bytes : 1)) { ++liveBlocks; return result; }
    throw std::bad_alloc();
}
void release(void *pointer) noexcept { if (pointer) { --liveBlocks; std::free(pointer); } }
}
namespace allocation_fault {
void arm(std::size_t index) noexcept { failureIndex = index; calls = 0; triggered = false; enabled = true; }
Observation disarm() noexcept { enabled = false; return {calls, triggered}; }
long long outstanding() noexcept { return liveBlocks.load(); }
}
void *operator new(std::size_t bytes) { return allocate(bytes); }
void *operator new[](std::size_t bytes) { return allocate(bytes); }
void operator delete(void *pointer) noexcept { release(pointer); }
void operator delete[](void *pointer) noexcept { release(pointer); }
void operator delete(void *pointer, std::size_t) noexcept { release(pointer); }
void operator delete[](void *pointer, std::size_t) noexcept { release(pointer); }
