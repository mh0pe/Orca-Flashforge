#pragma once
#include <cstddef>
namespace allocation_fault {
struct Observation { std::size_t calls; bool triggered; };
void arm(std::size_t failAt) noexcept;
Observation disarm() noexcept;
long long outstanding() noexcept;
}
