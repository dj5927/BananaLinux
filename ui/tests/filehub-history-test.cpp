#include "../src/fetch/jobfile.h"
#include <cassert>
#include <filesystem>
#include <fstream>
#include <iostream>
#include <iterator>

namespace fs = std::filesystem;
using namespace banana::fetch;

static void contents(const fs::path& p, const std::string& value)
{
	std::ofstream f(p);
	f << value;
	assert(f);
}
static std::string contents(const fs::path& p)
{
	std::ifstream f(p);
	assert(f);
	return { std::istreambuf_iterator<char>(f), {} };
}
static std::vector<std::string> paths(const std::vector<HistoryEntry>& history)
{
	std::vector<std::string> out;
	for (const auto& record : history) out.push_back(record.path);
	return out;
}

int main(int argc, char** argv)
{
	assert(argc == 2);
	const fs::path root = argv[1], metadata = root / "downloads";
	assert(fs::create_directory(metadata));
	const fs::path destination = root / "received.bin", partial = root / "waiting.bin.part", outside = root / "outside.finished";
	contents(destination, "finished-payload");
	contents(partial, "unfinished-payload");
	Job get;
	get.server = "network";
	get.title = "Completed transfer";
	get.items.push_back({false, 16, "/on-server", destination.string()});
	for (int i = 10; i < 19; ++i)
	{
		const auto p = metadata / (std::to_string(i) + ".finished");
		get.title = "Completed transfer " + std::to_string(i);
		assert(writeJob(p.string(), get));
		addOutcome(p.string() + ".done", {0, i == 18 ? "failed" : "got", ""});
	}
	assert(writeJob(outside.string(), get));
	assert(writeJob((metadata / "09.job").string(), get));	  // queued/paused/resumable
	addOutcome((metadata / "09.job.done").string(), {0, "got", ""});
	assert(writeJob((metadata / "08.finished").string(), get)); // midway through runner's two-rename publication
	addOutcome((metadata / "08.job.done").string(), {0, "got", ""});
	assert(writeJob((metadata / "07.finished").string(), get)); // same base still pending
	assert(writeJob((metadata / "07.job").string(), get));
	assert(writeJob((metadata / "06.finished").string(), get));
	fs::create_symlink(destination, metadata / "06.finished.done");
	fs::create_symlink(outside, metadata / "05.finished");
	fs::create_directory(metadata / "04.finished");
	Job extract;
	extract.title = "Local unpack";
	extract.items.push_back({true, 0, destination.string(), root.string()});
	assert(writeJob((metadata / "03.finished").string(), extract));

	auto history = downloadHistory(metadata.string(), {});
	assert(history.size() == 9 && history.front().title == "Completed transfer 18" && history.back().title == "Completed transfer 10");
	assert(history.front().result.failed == 1 && history.back().result.downloaded == 1);
	assert(history.back().items == 1 && history.back().when > 0);
	const auto confirmed = paths(history);
	assert(paths(downloadHistory(metadata.string(), history)) == confirmed);

	assert(!clearDownloadHistory(metadata.string(), {(metadata / "../outside.finished").string(), outside.string(),
		(metadata / "09.job").string(), (metadata / "08.finished").string(), (metadata / "07.finished").string(),
		(metadata / "06.finished").string(), (metadata / "05.finished").string(), (metadata / "04.finished").string(),
		(metadata / "03.finished").string()}));
	assert(paths(downloadHistory(metadata.string(), history)) == confirmed);
	assert(fs::exists(outside) && fs::is_symlink(metadata / "05.finished") && fs::is_symlink(metadata / "06.finished.done"));

	// When the runner completes a new job after confirmation, the metadata
	// clear primitive can only remove IDs explicitly present in the snapshot.
	assert(writeJob((metadata / "19.finished").string(), get));
	assert(clearDownloadHistory(metadata.string(), confirmed));
	for (const auto& p : confirmed) assert(!fs::exists(p) && !fs::exists(p + ".done"));
	assert(contents(destination) == "finished-payload" && contents(partial) == "unfinished-payload");
	for (const char* p : {"09.job", "09.job.done", "08.finished", "08.job.done", "07.finished", "07.job", "03.finished"})
		assert(fs::exists(metadata / p));
	const auto recent = downloadHistory(metadata.string(), history);
	assert(recent.size() == 1 && fs::path(recent.front().path).filename() == "19.finished");
	assert(clearDownloadHistory(metadata.string(), paths(recent)));
	assert(downloadHistory(metadata.string(), recent).empty());
	std::cout << "FileHub history: 9 completed entries, newest first, mixed real results; compound clear keeps files, partials, queue, unpacking, unsafe metadata and newly completed job.\n";
}
