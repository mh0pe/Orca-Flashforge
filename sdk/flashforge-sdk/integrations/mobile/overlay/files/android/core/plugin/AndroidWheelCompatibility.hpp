// SPDX-License-Identifier: AGPL-3.0-only
#pragma once
#include <string>

namespace orca::plugins {
// Used by the real upstream wheel loader on Android, and by the host unit test.
inline bool android_wheel_tag_compatible(const std::string& tag, const std::string& python_abi,
                                         unsigned device_api, const std::string& architecture)
{
    if (tag == "py3-none-any" || tag == python_abi + "-none-any") return true;
    if (architecture != "arm64_v8a" && architecture != "x86_64") return false;
    const auto first = tag.find('-');
    const auto second = first == std::string::npos ? first : tag.find('-', first + 1);
    if (first == std::string::npos || second == std::string::npos || tag.find('-', second + 1) != std::string::npos)
        return false;
    if (tag.substr(0, first) != python_abi) return false;
    const auto abi = tag.substr(first + 1, second - first - 1);
    if (abi != "abi3" && abi != python_abi) return false;
    const auto platform = tag.substr(second + 1);
    if (platform.rfind("android_", 0) != 0) return false;
    const auto separator = platform.find('_', 8);
    if (separator == std::string::npos || separator < 9 || separator > 11) return false;
    unsigned api = 0;
    for (size_t i = 8; i < separator; ++i) {
        if (platform[i] < '0' || platform[i] > '9') return false;
        api = api * 10 + static_cast<unsigned>(platform[i] - '0');
    }
    return api >= 21 && api <= device_api && platform.substr(separator + 1) == architecture;
}
} // namespace orca::plugins
