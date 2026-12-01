#pragma once

#include <sstream>
#include <string>
#include <unordered_map>
#include <unordered_set>
#include <vector>

namespace banana::shelf_order
{
	inline constexpr const char* key = "shelf_order";

	// Ignore duplicate/stale IDs. Append any added by an OTA or by a card in their configured order.
	inline std::vector<std::string> resolve(const std::vector<std::string>& defaults, const std::string& saved)
	{
		std::unordered_set<std::string> remaining(defaults.begin(), defaults.end());
		std::vector<std::string> order;
		std::istringstream is(saved);
		for (std::string id; std::getline(is, id, ','); )
			if (remaining.erase(id)) order.push_back(id);
		for (const auto& id : defaults)
			if (remaining.erase(id)) order.push_back(id);
		return order;
	}

	inline std::string serialize(const std::vector<std::string>& order)
	{
		std::string saved;
		for (const auto& id : order) {
			if (!saved.empty()) saved += ',';
			saved += id;
		}
		return saved;
	}

	inline bool before(bool favoriteA, int rankA, bool favoriteB, int rankB)
	{
		return favoriteA != favoriteB ? favoriteA : rankA < rankB;
	}
}
