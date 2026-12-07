#include "slic3r/GUI/FlashForge/MultiComUtils.hpp"

#include <charconv>
#include <iostream>
#include <limits>
#include <string>

static_assert(std::numeric_limits<int>::is_signed && std::numeric_limits<int>::digits == 31,
              "This protocol comparison requires a signed 32-bit C++ int");

int main()
{
    std::string line;
    while (std::getline(std::cin, line)) {
        int value = 0;
        const auto parsed = std::from_chars(line.data(), line.data() + line.size(), value);
        if (parsed.ec != std::errc() || parsed.ptr != line.data() + line.size()) {
            std::cerr << "Expected a signed 32-bit decimal integer\n";
            return 2;
        }
        const auto result = Slic3r::GUI::MultiComUtils::fnetRet2ComErrno(value);
        std::cout << value << ' ' << static_cast<int>(result) << '\n';
    }
    return std::cin.bad() || !std::cout ? 3 : 0;
}
