#include "AndroidWheelCompatibility.hpp"
#include <cassert>
int main()
{
    using orca::plugins::android_wheel_tag_compatible;
    const auto accepts = [](const std::string& tag) { return android_wheel_tag_compatible(tag, "cp312", 35, "arm64_v8a"); };
    assert(accepts("cp312-abi3-android_29_arm64_v8a"));
    assert(accepts("cp312-cp312-android_35_arm64_v8a"));
    assert(accepts("py3-none-any"));
    assert(accepts("cp312-none-any"));
    assert(!accepts("cp312-abi3-manylinux_2_34_aarch64"));
    assert(!accepts("cp312-abi3-linux_aarch64"));
    assert(!accepts("cp312-abi3-android_36_arm64_v8a"));
    assert(!accepts("cp312-abi3-android_29_x86_64"));
    assert(!accepts("cp313-abi3-android_29_arm64_v8a"));
    assert(!accepts("cp312-none-android_29_arm64_v8a"));
    assert(!accepts("xpy3-none-any"));
    assert(!accepts("cp312-abi3-android_-1_arm64_v8a"));
    assert(!accepts("cp312-abi3-android_9999999999_arm64_v8a"));
    assert(android_wheel_tag_compatible("cp312-abi3-android_29_x86_64", "cp312", 29, "x86_64"));
    return 0;
}
