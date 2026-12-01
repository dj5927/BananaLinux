#pragma once

#include <cerrno>
#include <cmath>
#include <cstdio>
#include <cstdlib>
#include <filesystem>
#include <fstream>
#include <iomanip>
#include <locale>
#include <sstream>
#include <string>
#include <unistd.h>
#include <vector>

namespace banana::dscore {

inline std::string environment(const char* name, const std::string& fallback)
{
	const char* v = std::getenv(name);
	return v && *v ? v : fallback;
}
inline std::string path(const std::string& data)
{
	return environment("BANANA_DSCORE_DATA", data + "/emulators/dscore") + "/config/dsperate/dsperate.ini";
}
inline std::string share()
{
	return environment("BANANA_DSCORE_SHARE", "/usr/share/banana/dscore");
}
inline std::string trim(const std::string& s)
{
	const auto b = s.find_first_not_of(" \t\r");
	return b == s.npos ? "" : s.substr(b, s.find_last_not_of(" \t\r") - b + 1);
}
inline std::vector<std::string> split(const std::string& s, char delimiter)
{
	std::vector<std::string> out;
	size_t start = 0, end;
	while ((end = s.find(delimiter, start)) != s.npos) {
		out.push_back(s.substr(start, end - start));
		start = end + 1;
	}
	out.push_back(s.substr(start));
	return out;
}

struct Choice { std::string key, def; std::vector<std::string> values; };

inline std::vector<Choice> catalog()
{
	std::vector<Choice> choices;
	std::ifstream in(share() + "/settings.tsv");
	std::string line;
	while (std::getline(in, line)) {
		auto f = split(line, '\t');
		if (f.size() != 7) continue;
		Choice c{f[2], f[4], {}};
		if (f[5].compare(0, 2, "e:") == 0)
			c.values = split(f[5].substr(2), '|');
		else if (f[5].compare(0, 2, "n:") == 0) {
			auto range = split(f[5].substr(2), ':');
			if (range.size() != 3) continue;
			double bounds[3];
			bool valid = true;
			for (int i = 0; i < 3; ++i) {
				std::istringstream s(range[i]);
				s.imbue(std::locale::classic());
				if (!(s >> bounds[i]) || s.peek() != EOF || !std::isfinite(bounds[i])) valid = false;
			}
			if (!valid || bounds[2] <= 0 || bounds[1] < bounds[0]) continue;
			for (int i = 0; i < 100; ++i) {
				double n = bounds[0] + i * bounds[2];
				if (n > bounds[1] + 1e-8) break;
				std::ostringstream s;
				s.imbue(std::locale::classic());
				s << std::setprecision(10) << n;
				c.values.push_back(s.str());
			}
		}
		if (!c.values.empty()) choices.push_back(std::move(c));
	}
	return choices;
}

inline size_t comment(const std::string& s, size_t from = 0)
{
	for (size_t i = from; i < s.size(); ++i)
		if ((s[i] == '#' || s[i] == ';') &&
		    (i == from || s[i - 1] == ' ' || s[i - 1] == '\t')) return i;
	return s.size();
}

struct Ini {
	std::vector<std::string> lines;

	bool read(const std::string& file)
	{
		std::ifstream in(file);
		if (!in) return false;
		lines.clear();
		std::string line;
		while (std::getline(in, line)) lines.push_back(line);
		return !in.bad() && in.eof();
	}

	// Find the last occurrence: this is the assignment the DSCore reader uses.
	size_t locate(const std::string& section, const std::string& key, size_t& insertAt) const
	{
		size_t found = lines.size();
		insertAt = lines.size() + 1;
		bool inside = false;
		for (size_t i = 0; i < lines.size(); ++i) {
			const auto body = trim(lines[i].substr(0, comment(lines[i])));
			if (body.size() >= 2 && body.front() == '[' && body.back() == ']') {
				inside = trim(body.substr(1, body.size() - 2)) == section;
				if (inside) insertAt = i + 1;
			} else if (inside) {
				insertAt = i + 1;
				const auto eq = body.find('=');
				if (eq != body.npos && trim(body.substr(0, eq)) == key) found = i;
			}
		}
		return found;
	}

	static std::string section(const std::string& key) { return key.substr(0, key.find('.')); }
	static std::string option(const std::string& key) { return key.substr(key.find('.') + 1); }

	std::string get(const std::string& key, const std::string& fallback) const
	{
		size_t insertAt;
		auto index = locate(section(key), option(key), insertAt);
		if (index >= lines.size()) return fallback;
		const auto& line = lines[index];
		const auto start = line.find('=') + 1;
		return trim(line.substr(start, comment(line, start) - start));
	}

	void set(const std::string& key, const std::string& value)
	{
		size_t insertAt;
		const auto name = option(key);
		const auto index = locate(section(key), name, insertAt);
		if (index < lines.size()) {
			auto& line = lines[index];
			const auto start = line.find('=') + 1;
			const auto end = comment(line, start);
			const auto first = line.find_first_not_of(" \t", start);
			auto last = end;
			while (last > start && (line[last - 1] == ' ' || line[last - 1] == '\t' || line[last - 1] == '\r')) --last;
			if (first < last) line = line.substr(0, first) + value + line.substr(last);
			else line = line.substr(0, start) + " " + value +
			            (end < line.size() ? " " + line.substr(end) : "");
		} else {
			if (insertAt > lines.size()) {
				if (!lines.empty() && !trim(lines.back()).empty()) lines.emplace_back();
				lines.push_back("[" + section(key) + "]");
				insertAt = lines.size();
			}
			while (insertAt > 0 && trim(lines[insertAt - 1]).empty()) --insertAt;
			lines.insert(lines.begin() + insertAt, name + " = " + value);
		}
	}

	bool write(const std::string& file) const
	{
		std::error_code ec;
		std::filesystem::create_directories(std::filesystem::path(file).parent_path(), ec);
		if (ec) return false;
		std::string temp = file + ".XXXXXX";
		const int fd = mkstemp(temp.data());
		if (fd < 0) return false;
		FILE* out = fdopen(fd, "w");
		bool ok = out != nullptr;
		if (out) {
			for (const auto& line : lines)
				if (std::fwrite(line.data(), 1, line.size(), out) != line.size() || std::fputc('\n', out) == EOF) {
					ok = false;
					break;
				}
			if (std::fflush(out) != 0 || fsync(fd) != 0) ok = false;
			if (std::fclose(out) != 0) ok = false;
		} else close(fd);
		if (ok) ok = std::rename(temp.c_str(), file.c_str()) == 0;
		if (!ok) unlink(temp.c_str());
		return ok;
	}
};

inline std::string get(const std::string& file, const std::string& key, const std::string& fallback)
{
	Ini current;
	if (current.read(file)) return current.get(key, fallback);
	Ini defaults;
	return defaults.read(share() + "/banana.ini") ? defaults.get(key, fallback) : fallback;
}

inline bool put(const std::string& file, const std::string& key, const std::string& value)
{
	Ini current;
	if (!current.read(file)) {
		std::error_code ec;
		const auto info = std::filesystem::symlink_status(file, ec);
		// Do not replace an unreadable user's configuration or a dangling link.
		if (info.type() != std::filesystem::file_type::not_found ||
		    (ec && ec != std::errc::no_such_file_or_directory) ||
		    !current.read(share() + "/banana.ini")) return false;
	}
	current.set(key, value);
	return current.write(file);
}

} // namespace banana::dscore
