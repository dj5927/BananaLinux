// Read-only TeraBox account access, based on FileHub's authenticated
// /api/list and /api/filemetas flow. Never retries a verification denial.
#include "remote.h"
#include "cloud_http.h"
#include "../json.h"
#include <charconv>
#include <cmath>
#include <set>
#include <string_view>
#include <utility>

namespace banana::fetch
{
	namespace
	{
		constexpr const char* Origin = "https://www.terabox.com";
		constexpr const char* Query = "&app_id=250528&channel=dubox&clienttype=0";
		constexpr size_t PageSize = 100;

		bool asciiLetter(unsigned char c)
		{
			return (c >= 'a' && c <= 'z') || (c >= 'A' && c <= 'Z');
		}

		bool asciiDigit(unsigned char c) { return c >= '0' && c <= '9'; }

		std::string makeCookie(const std::string& input)
		{
			// This field is only for NDUS, not an entire browser cookie jar.
			std::string token = trim(input);
			if (lower(token.substr(0, 5)) == "ndus=") token.erase(0, 5);
			if (token.size() < 10 || token.size() > 4096) return {};
			for (unsigned char c : token)
				if (!asciiLetter(c) && !asciiDigit(c) &&
					std::string_view("._~%+-/=:").find(static_cast<char>(c)) == std::string_view::npos)
					return {};
			return "ndus=" + token;
		}

		bool validName(std::string_view name)
		{
			if (name.empty() || name == "." || name == ".." || name.size() > 1024) return false;
			for (unsigned char c : name)
				if (c < 32 || c == 127 || c == '/' || c == '\\') return false;
			return true;
		}

		bool validPath(std::string_view path)
		{
			if (path.empty() || path.front() != '/' || path.size() > 16384) return false;
			if (path == "/") return true;
			for (size_t i = 1;;)
			{
				const size_t slash = path.find('/', i);
				if (!validName(path.substr(i, slash == std::string_view::npos ? slash : slash - i))) return false;
				if (slash == std::string_view::npos) return true;
				i = slash + 1;
			}
		}

		bool integer(const JVal* value, int64_t& result)
		{
			if (!value) return false;
			if (value->isNum())
			{
				// Our JSON value is a double, so don't silently round integers.
				const double n = value->n;
				if (!std::isfinite(n) || n < -9007199254740991.0 || n > 9007199254740991.0 || std::trunc(n) != n)
					return false;
				result = static_cast<int64_t>(n);
				return true;
			}
			if (!value->isStr() || value->s.empty()) return false;
			const auto* end = value->s.data() + value->s.size();
			const auto parsed = std::from_chars(value->s.data(), end, result);
			return parsed.ec == std::errc{} && parsed.ptr == end;
		}

		Result apiStatus(const JVal& doc, bool required = true)
		{
			const auto* v = doc.get("errno");
			if (!v && !required) return {};
			int64_t code = 0;
			if (!integer(v, code)) return {Err::OTHER, "TeraBox returned an unexpected response."};
			if (code == 0) return {};
			if (code == -6)
				return {Err::AUTH, "TeraBox could not use this NDUS session. Check or renew it."};
			return {Err::OTHER, "TeraBox rejected the request (code " + std::to_string(code) + ")."};
		}

		std::string jsonTarget(const std::string& path)
		{
			std::string out = "[\"";
			for (char c : path)
			{
				if (c == '"' || c == '\\') out += '\\';
				out += c;
			}
			return out + "\"]";
		}

		bool officialDownload(const std::string& url)
		{
			if (url.compare(0, 8, "https://") || url.size() > 16384) return false;
			for (unsigned char c : url)
				if (c <= 32 || c >= 127 || c == '\\' || c == '#') return false;
			const size_t sep = url.find_first_of("/?", 8);
			std::string host = lower(url.substr(8, sep == std::string::npos ? sep : sep - 8));
			if (host.size() > 4 && host.compare(host.size() - 4, 4, ":443") == 0)
				host.resize(host.size() - 4);
			if (host.empty() || host.size() > 253 || host.front() == '.' ||
				host.back() == '.' || host.find("..") != std::string::npos)
				return false;
			for (unsigned char c : host)
				if (!asciiLetter(c) && !asciiDigit(c) && c != '.' && c != '-') return false;
			const auto under = [&host](std::string_view root) {
				return host == root || (host.size() > root.size() &&
					host[host.size() - root.size() - 1] == '.' &&
					host.compare(host.size() - root.size(), root.size(), root) == 0);
			};
			// Initial dlinks are on these hosts in the FileHub Android source.
			// CloudHttp strips authentication headers from cross-host redirects.
			return under("terabox.com") || under("nephobox.com");
		}

		class Terabox final : public Backend
		{
			CloudHttp http;
			const std::string cookie;

			Result json(const std::string& path, JPtr& doc)
			{
				if (cookie.empty()) return {Err::AUTH, "Enter a valid TeraBox NDUS session."};
				std::string body;
				const auto r = http.text(std::string(Origin) + path, {"Accept: application/json",
					"Cookie: " + cookie, "Referer: https://www.terabox.com/",
					"X-Requested-With: XMLHttpRequest"}, body);
				if (!r) return r;
				doc = parseJson(body);
				if (!doc || !doc->isObj()) return {Err::OTHER, "TeraBox returned an unexpected response."};
				return apiStatus(*doc);
			}

			Result page(const std::string& dir, int number, JPtr& doc)
			{
				return json("/api/list?dir=" + CloudHttp::encode(dir) +
					"&page=" + std::to_string(number) + "&num=" + std::to_string(PageSize) + Query, doc);
			}

		public:
			explicit Terabox(const Server& server) : cookie(makeCookie(server.password)) {}
			void abort() override { http.abort(); }

			Result connect() override
			{
				JPtr doc;
				const auto r = page("/", 1, doc);
				if (!r) return r;
				const auto* rows = doc->get("list");
				return rows && rows->isArr() ? Result{} :
					Result{Err::OTHER, "TeraBox returned an unexpected list."};
			}

			Result list(const std::string& dir, std::vector<Entry>& out) override
			{
				if (!validPath(dir)) return {Err::UNSAFE, "Invalid TeraBox folder path."};
				std::vector<Entry> entries;
				std::set<std::string> names;
				for (int n = 1; n <= 100; ++n)
				{
					JPtr doc;
					const auto r = page(dir, n, doc);
					if (!r) return r;
					const auto* rows = doc->get("list");
					if (!rows || !rows->isArr() || rows->arr.size() > PageSize)
						return {Err::OTHER, "TeraBox returned an unexpected list."};
					for (const auto& item : rows->arr)
					{
						if (!item || !item->isObj()) continue;
						Entry e;
						e.name = item->str("server_filename");
						if (!validName(e.name)) continue;
						const auto* kind = item->get("isdir");
						int64_t number = 0;
						if (kind && kind->kind == JVal::BOOL) e.dir = kind->b;
						else if (integer(kind, number) && (number == 0 || number == 1)) e.dir = number == 1;
						else continue;
						if (!names.insert(e.name).second) continue;
						int64_t size = -1, mtime = 0;
						if (!e.dir && integer(item->get("size"), size) && size >= 0) e.size = size;
						if ((integer(item->get("server_mtime"), mtime) || integer(item->get("local_mtime"), mtime)) &&
							mtime > 0 && mtime <= 253402300799LL) e.mtime = mtime;
						entries.push_back(std::move(e));
					}
					if (rows->arr.size() < PageSize)
					{
						out.swap(entries);
						return {};
					}
				}
				return {Err::OTHER, "TeraBox folder listing exceeded the page limit."};
			}

			Result fetch(const std::string& path, int64_t offset, const Sink& sink) override
			{
				if (path == "/" || !validPath(path) || offset < 0)
					return {Err::UNSAFE, "Invalid TeraBox file path."};
				JPtr doc;
				const auto r = json("/api/filemetas?target=" + CloudHttp::encode(jsonTarget(path)) + "&dlink=1" + Query, doc);
				if (!r) return r;
				const auto* rows = doc->get("info");
				if (!rows || !rows->isArr() || rows->arr.size() != 1 ||
					!rows->arr[0] || !rows->arr[0]->isObj())
					return {Err::OTHER, "TeraBox did not return file metadata."};
				const auto& item = *rows->arr[0];
				const auto status = apiStatus(item, false);
				if (!status) return status;
				const std::string url = item.str("dlink");
				if (url.empty()) return {Err::DENIED, "TeraBox did not issue a direct download link for this file."};
				if (!officialDownload(url)) return {Err::UNSAFE, "TeraBox returned an untrusted download address."};
				return http.stream(url, {"Cookie: " + cookie, "Referer: https://www.terabox.com/"}, offset, sink);
			}
		};
	}

	std::unique_ptr<Backend> makeTerabox(const Server& server)
	{
		return std::make_unique<Terabox>(server);
	}
}
