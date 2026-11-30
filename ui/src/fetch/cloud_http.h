#pragma once
#include "remote.h"
#include <atomic>
namespace banana::fetch {
struct CloudHttp {
    void abort() { stopped.store(true, std::memory_order_relaxed); }
    Result text(const std::string& url, const std::vector<std::string>& headers, std::string& body);
    Result stream(const std::string& url, const std::vector<std::string>& headers, int64_t offset, const Sink& sink);
    static std::string encode(const std::string&);
private:
    std::atomic<bool> stopped{false};
    Result request(std::string url, const std::vector<std::string>& headers, int64_t offset,
                   const Sink* sink, std::string* body);
};
}
