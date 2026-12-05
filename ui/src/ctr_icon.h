#pragma once
#include <cstdint>
#include <string>
#include <vector>

namespace banana
{
    // A native 48x48 RGBA icon, or empty if the image has no readable SMDH.
    std::vector<uint8_t> readCtrIcon(const std::string& path);
    std::vector<uint8_t> readCtrBanner(const std::string& path);
}
