#pragma once

#include <cerrno>
#include <cstdint>
#include <cstring>
#include <string>
#include <sys/inotify.h>
#include <unistd.h>

namespace banana
{
	// Watch sd2's public protocol, independent of ROM-copy debouncing.
	// The parent watch covers a late or recreated announcement directory.
	class Sd2Watch
	{
		std::string run, dir;
		int parent = -1, slot = -1;
		bool busy = false;
		double due = 0;
		static constexpr uint32_t events = IN_CREATE | IN_DELETE | IN_MOVED_FROM | IN_MOVED_TO |
			IN_CLOSE_WRITE | IN_DELETE_SELF | IN_MOVE_SELF;
		void arm()
		{
			if (parent < 0) parent = inotify_add_watch(fd, run.c_str(), events);
			if (slot < 0) slot = inotify_add_watch(fd, dir.c_str(), events);
		}
	public:
		const int fd;
		explicit Sd2Watch(const std::string& runDir)
			: run(runDir), dir(runDir + "/sd2"), fd(inotify_init1(IN_NONBLOCK | IN_CLOEXEC))
		{
			arm();
			busy = access((dir + "/busy").c_str(), F_OK) == 0;
		}
		Sd2Watch(const Sd2Watch&) = delete;
		~Sd2Watch() { if (fd >= 0) close(fd); }

		void request(double now)
		{
			// Leave enough time for a top-screen frame even if mount and announcement
			// finished before poll drained the events. Copy events cannot push this back.
			due = now + 600;
		}

		bool read(double now)
		{
			bool changed = false;
			alignas(inotify_event) char buffer[4096];
			for (;;)
			{
				const ssize_t size = ::read(fd, buffer, sizeof buffer);
				if (size < 0 && errno == EINTR) continue;
				if (size <= 0) break;
				for (const char* p = buffer; p < buffer + size;)
				{
					const auto* e = reinterpret_cast<const inotify_event*>(p);
					p += sizeof(*e) + e->len;
					if (e->mask & IN_Q_OVERFLOW) { changed = true; continue; }
					if (e->wd == parent)
					{
						if (e->mask & IN_IGNORED) parent = -1;
						if (e->len && !strcmp(e->name, "sd2"))
						{
							if (slot >= 0) inotify_rm_watch(fd, slot);
							slot = -1;
							changed = true;
						}
					}
					else if (e->wd == slot)
					{
						if (e->mask & (IN_IGNORED | IN_MOVE_SELF | IN_DELETE_SELF))
						{
							if (e->mask & IN_MOVE_SELF) inotify_rm_watch(fd, slot);
							slot = -1;
							changed = true;
						}
						else if (e->len && !strcmp(e->name, "roms")) changed = true;
					}
				}
			}
			arm();
			const bool wasBusy = busy;
			busy = access((dir + "/busy").c_str(), F_OK) == 0;
			if (changed) request(now);
			return changed || wasBusy != busy;
		}

		double deadline() const { return due; }
		void scanned() { due = 0; }
		// 2: mounting, 1: library rebuild pending, 0: no SD2 work.
		int banner() const { return busy ? 2 : due > 0 ? 1 : 0; }
	};
}
