#include "ctr_banner_preview.h"
#include "ctr_icon.h"
#include <cerrno>
#include <fcntl.h>
#include <signal.h>
#include <spawn.h>
#include <sys/mman.h>
#include <sys/wait.h>
#include <unistd.h>

extern char** environ;
namespace {
constexpr int width = 320, height = 210; // 640x420 viewport underneath the 60px status bar
constexpr size_t frameBytes = width * height * 4;
}
CtrBannerPreview::~CtrBannerPreview() { stop(); }

void CtrBannerPreview::stop()
{
    if (stream >= 0) close(stream);
    stream = -1;
    used = 0;
    if (pid > 0) {
        // Keep the PID until reaped; no blocking wait on a graphics driver from the input loop.
        kill(pid, SIGKILL);
        int status;
        const int result = waitpid(pid, &status, WNOHANG);
        if (result == pid || (result < 0 && errno == ECHILD)) pid = -1;
    }
}

bool CtrBannerPreview::start(const std::vector<uint8_t>& bytes)
{
    const char* helper = "/usr/libexec/banana/banana-ctr-banner";
#ifdef BANANA_BANNER_TEST
    if (const char* override = getenv("BANANA_BANNER_HELPER")) helper = override;
#endif
    if (access(helper, X_OK) != 0) return false;
    int input = memfd_create("banana-ctr-banner", MFD_CLOEXEC);
    if (input < 0) return false;
    size_t offset = 0;
    while (offset < bytes.size()) {
        const ssize_t n = write(input, bytes.data() + offset, bytes.size() - offset);
        if (n < 0 && errno == EINTR) continue;
        if (n <= 0) { close(input); return false; }
        offset += n;
    }
    int pipe[2];
    if (lseek(input, 0, SEEK_SET) != 0 || pipe2(pipe, O_CLOEXEC) < 0) { close(input); return false; }
    const int flags = fcntl(pipe[0], F_GETFL);
    posix_spawn_file_actions_t actions;
    int result = posix_spawn_file_actions_init(&actions);
    if (!result) {
        result = flags < 0 || fcntl(pipe[0], F_SETFL, flags | O_NONBLOCK) < 0
            || posix_spawn_file_actions_adddup2(&actions, input, STDIN_FILENO)
            || posix_spawn_file_actions_adddup2(&actions, pipe[1], STDOUT_FILENO);
        if (!result) {
            pid_t child;
            char* argv[]{const_cast<char*>(helper), nullptr};
            result = posix_spawn(&child, helper, &actions, nullptr, argv, environ);
            if (!result) { pid = child; stream = pipe[0]; }
        }
        posix_spawn_file_actions_destroy(&actions);
    }
    close(input); close(pipe[1]);
    if (result) { close(pipe[0]); return false; }
    bitmap.w = width; bitmap.h = height;
    bitmap.px.resize(frameBytes);
    return true;
}

bool CtrBannerPreview::update(const std::string& next, double now, rnds::Backend& backend)
{
    bool changed = false;
    if (next != path) {
        stop();
        changed = bool(texture);
        texture.reset();
        path = next;
        scheduled = !path.empty();
        due = now + 350;
    }
    if (pid > 0 && stream < 0) {
        int status;
        const int result = waitpid(pid, &status, WNOHANG);
        if (result == pid || (result < 0 && errno == ECHILD)) pid = -1;
    }
    if (loading.valid() && loading.wait_for(std::chrono::seconds(0)) == std::future_status::ready) {
        try {
            auto payload = loading.get();
            if (loadingPath == path && !scheduled && !payload.empty() && start(payload)) deadline = now + 12000;
        } catch (const std::exception&) { /* no banner; keep normal art */ }
    }
    if (scheduled && now >= due && pid < 0 && !loading.valid()) {
        scheduled = false;
        loadingPath = path;
        try { loading = std::async(std::launch::async, banana::readCtrBanner, loadingPath); }
        catch (const std::exception&) { /* no banner; keep normal art */ }
    }
    if (stream >= 0 && now > deadline) stop();
    // At most one upload per menu tick. Do not wait for data, including partial writes.
    for (int reads = 0; stream >= 0 && reads < 64; ++reads) {
        const ssize_t n = read(stream, bitmap.px.data() + used, frameBytes - used);
        if (n > 0) {
            used += n;
            if (used != frameBytes) continue;
            texture = backend.upload(bitmap, true);
            used = 0;
            return true;
        }
        if (n < 0 && errno == EINTR) continue;
        if (n < 0 && (errno == EAGAIN || errno == EWOULDBLOCK)) break;
        close(stream);
        stream = -1;
    }
    return changed;
}
