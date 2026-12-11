#pragma once
#include <cstdint>
#include <string>
#include <vector>

namespace banana {
	// Extract only the bounded static ICON0.PNG. Empty for unsupported or malformed images.
	std::vector<uint8_t> readPspIcon(const std::string& path);
	std::string readPspDiscId(const std::string& path);
}
