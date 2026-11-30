// Naver MYBOX Open API: read-only file and folder navigation.
// https://developers.mybox.naver.com/docs/dms_root
// https://developers.mybox.naver.com/docs/dms_list
// https://developers.mybox.naver.com/docs/files_download
#include "remote.h"
#include "cloud_http.h"
#include "../json.h"

#include <algorithm>
#include <chrono>
#include <cmath>
#include <ctime>
#include <map>
#include <set>
#include <utility>

namespace banana::fetch
{
	namespace
	{
		constexpr const char* API = "https://open-api.mybox.naver.com/v1/drive";
		constexpr size_t PAGE_COUNT = 200;
		constexpr size_t MAX_PAGES = 64;
		constexpr size_t MAX_ENTRIES = 12800;

		std::string tokenFrom(const std::string& raw)
		{
			const auto start = raw.find_first_not_of(" \t\r\n");
			if (start == std::string::npos) return {};
			std::string token = raw.substr(start, raw.find_last_not_of(" \t\r\n") - start + 1);
			if (token.compare(0, 7, "Bearer ") == 0) token.erase(0, 7);
			if (token.empty() || token.size() > 4096) return {};
			for (unsigned char c : token)
				if (!((c >= 'a' && c <= 'z') || (c >= 'A' && c <= 'Z') ||
				      (c >= '0' && c <= '9') || c == '-' || c == '_' || c == '.' ||
				      c == '~' || c == '+' || c == '/' || c == '=')) return {};
			return token;
		}

		bool validPart(const std::string& s)
		{
			if (s.empty() || s == "." || s == ".." || s.size() > 4096) return false;
			return std::none_of(s.begin(), s.end(), [](unsigned char c) { return c < 32 || c == 127 || c == '/'; });
		}

		bool validId(const std::string& s)
		{
			// IDs and cursors are opaque and URL-encoded at the point of use.
			if (s.empty() || s.size() > 4096 || s == "." || s == "..") return false;
			return std::none_of(s.begin(), s.end(), [](unsigned char c) { return c < 32 || c == 127; });
		}

		int64_t timestamp(const std::string& value)
		{
			std::tm tm{};
			const char* t = strptime(value.c_str(), "%Y-%m-%dT%H:%M:%S", &tm);
			if (!t) return 0;
			if (*t == '.') { ++t; while (*t >= '0' && *t <= '9') ++t; }
			if (*t == 'Z' && !t[1]) return timegm(&tm);
			const std::string zone(t);
			if (zone.size() != 6 || (zone[0] != '+' && zone[0] != '-') || zone[3] != ':') return 0;
			for (size_t i : {1u, 2u, 4u, 5u}) if (zone[i] < '0' || zone[i] > '9') return 0;
			const int h = (zone[1] - '0') * 10 + zone[2] - '0';
			const int m = (zone[4] - '0') * 10 + zone[5] - '0';
			if (h > 23 || m > 59) return 0;
			const int delta = (h * 60 + m) * 60 * (zone[0] == '+' ? 1 : -1);
			return timegm(&tm) - delta;
		}

		bool safeStorageUrl(const std::string& url)
		{
			// Naver's API can return a separate storage host. Its signed URL is the
			// credential for that request: the PAT is deliberately absent.
			if (url.compare(0, 8, "https://") != 0 || url.size() > 16384) return false;
			const auto stop = url.find_first_of("/?#", 8);
			if (stop == std::string::npos || url[stop] != '/') return false;
			std::string host = url.substr(8, stop - 8);
			if (host.size() > 4 && host.compare(host.size() - 4, 4, ":443") == 0) host.resize(host.size() - 4);
			if (host.empty() || host.size() > 253 || host.find('.') == std::string::npos) return false;
			bool letter = false;
			for (unsigned char c : host)
			{
				if ((c >= 'A' && c <= 'Z') || (c >= 'a' && c <= 'z')) letter = true;
				else if (!((c >= '0' && c <= '9') || c == '.' || c == '-')) return false;
			}
			return letter && std::none_of(url.begin(), url.end(),
				[](unsigned char c) { return c <= 32 || c == 127 || c == '\\' || c == '#'; });
		}

		struct Node
		{
			Entry entry;
			std::string id;
		};

		class Mybox final : public Backend
		{
			using Clock = std::chrono::steady_clock;
			struct Listing { Clock::time_point at; std::vector<Node> entries; };

			CloudHttp http;
			std::string token;
			std::map<std::string, Listing> cache;

			Result api(const std::string& route, JPtr& reply)
			{
				if (token.empty()) return {Err::AUTH, "Enter a valid MYBOX PAT."};
				std::string body;
				auto res = http.text(std::string(API) + route, {"Authorization: Bearer " + token, "Accept: application/json"}, body);
				if (!res)
				{
					// No request URL, response text or PAT in logs or UI.
					if (res.err == Err::AUTH) return {Err::AUTH, "MYBOX rejected the PAT. Check whether it expired."};
					return res;
				}
				reply = parseJson(body);
				if (!reply || !reply->isObj()) return {Err::OTHER, "Unexpected MYBOX response."};
				return {};
			}

			Result page(const std::string& folder, const std::string& cursor, size_t count, JPtr& response)
			{
				std::string route = folder.empty() ? "/resources" : "/folders/" + CloudHttp::encode(folder) + "/resources";
				route += "?count=" + std::to_string(count);
				if (!cursor.empty()) route += "&cursor=" + CloudHttp::encode(cursor);
				auto r = api(route, response);
				if (!r) return r;
				const JVal* resources = response->get("resources");
				if (!resources || !resources->isArr() || resources->arr.size() > count)
					return {Err::OTHER, "Invalid MYBOX folder listing."};
				return {};
			}

			Result contents(const std::string& folder, bool refresh, const std::vector<Node>*& entries)
			{
				auto old = cache.find(folder);
				auto now = Clock::now();
				if (!refresh && old != cache.end() && now - old->second.at < std::chrono::seconds(30))
				{
					entries = &old->second.entries;
					return {};
				}

				Listing found{now, {}};
				std::set<std::string> cursors, names;
				std::string cursor;
				for (size_t i = 0; i < MAX_PAGES; ++i)
				{
					JPtr response;
					auto r = page(folder, cursor, PAGE_COUNT, response);
					if (!r) return r;
					for (const auto& item : response->get("resources")->arr)
					{
						if (!item || !item->isObj()) return {Err::OTHER, "Invalid MYBOX item."};
						const std::string type = item->str("type");
						if (type != "file" && type != "folder") continue;
						Node node;
						node.id = item->str("resourceId");
						node.entry.name = item->str("name");
						if (!validId(node.id) || !validPart(node.entry.name))
							return {Err::UNSAFE, "MYBOX returned an invalid item name or ID."};
						if (!names.insert(node.entry.name).second)
							return {Err::OTHER, "MYBOX returned duplicate item names."};
						node.entry.dir = type == "folder";
						const double sz = item->num("size", -1);
						// The theme JSON reader uses double: boundaries avoid rounded integer conversion.
						if (!node.entry.dir && (!std::isfinite(sz) || sz < 0 || sz > 9007199254740991.0 || sz != std::floor(sz)))
							return {Err::OTHER, "MYBOX returned an invalid file size."};
						node.entry.size = node.entry.dir ? -1 : static_cast<int64_t>(sz);
						node.entry.mtime = timestamp(item->str("modifiedAt"));
						found.entries.emplace_back(std::move(node));
					}
					const JVal* metadata = response->get("responseMetaData");
					const JVal* next = metadata ? metadata->get("nextCursor") : nullptr;
					if (next && !next->isStr() && next->kind != JVal::NUL)
						return {Err::OTHER, "Invalid MYBOX page cursor."};
					cursor = next && next->isStr() ? next->s : "";
					if (cursor.empty())
					{
						if (cache.size() >= 8 && cache.find(folder) == cache.end()) cache.clear();
						entries = &cache.insert_or_assign(folder, std::move(found)).first->second.entries;
						return {};
					}
					if (!validId(cursor) || !cursors.insert(cursor).second)
						return {Err::OTHER, "Repeated or invalid MYBOX page cursor."};
					if (found.entries.size() >= MAX_ENTRIES) break;
				}
				return {Err::UNSUPPORTED, "MYBOX folder exceeds the listing limit."};
			}

			Result resolve(const std::string& path, Node& out)
			{
				out = {};
				out.entry.dir = true;
				if (path.empty() || path[0] != '/' || path.size() > 16384)
					return {Err::UNSAFE, "Invalid MYBOX path."};
				unsigned depth = 0;
				for (size_t begin = 1; begin < path.size(); )
				{
					if (++depth > 64) return {Err::UNSAFE, "MYBOX path is too deep."};
					const size_t end = path.find('/', begin);
					const std::string name = path.substr(begin, end - begin);
					if (!validPart(name)) return {Err::UNSAFE, "Invalid MYBOX path."};
					if (!out.entry.dir) return {Err::NOT_FOUND, "Not a MYBOX folder."};
					const std::vector<Node>* entries = nullptr;
					auto r = contents(out.id, false, entries);
					if (!r) return r;
					auto here = std::find_if(entries->begin(), entries->end(), [&](const Node& n) { return n.entry.name == name; });
					if (here == entries->end()) return {Err::NOT_FOUND, "MYBOX item not found."};
					out = *here;
					if (end == std::string::npos) break;
					begin = end + 1;
				}
				return {};
			}

		public:
			explicit Mybox(const Server& s) : token(tokenFrom(s.password)) {}
			Result connect() override
			{
				cache.clear();
				JPtr reply;
				return page({}, {}, 1, reply);
			}

			Result list(const std::string& dir, std::vector<Entry>& out) override
			{
				out.clear();
				Node node;
				auto r = resolve(dir, node);
				if (!r) return r;
				if (!node.entry.dir) return {Err::NOT_FOUND, "Not a MYBOX folder."};
				const std::vector<Node>* entries = nullptr;
				r = contents(node.id, true, entries);
				if (!r) return r;
				out.reserve(entries->size());
				for (const auto& found : *entries) out.emplace_back(found.entry);
				sortEntries(out);
				return {};
			}

			Result fetch(const std::string& path, int64_t offset, const Sink& sink) override
			{
				Node node;
				auto r = resolve(path, node);
				if (!r) return r;
				if (node.entry.dir || node.id.empty()) return {Err::NOT_FOUND, "Not a MYBOX file."};
				if (offset < 0 || offset > node.entry.size) return {Err::NO_RESUME, "Invalid MYBOX download offset."};
				if (offset > 0 && offset == node.entry.size) return {};
				JPtr reply;
				r = api("/files/" + CloudHttp::encode(node.id) + "/download", reply);
				if (!r) return r;
				const auto url = reply->str("downloadUrl");
				if (!safeStorageUrl(url)) return {Err::UNSAFE, "Invalid MYBOX download URL."};
				return http.stream(url, {}, offset, sink);
			}

			void abort() override { http.abort(); }
		};
	}

	std::unique_ptr<Backend> makeMybox(const Server& s) { return std::make_unique<Mybox>(s); }
}
