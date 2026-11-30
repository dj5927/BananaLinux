#include "cloud_http.h"
#include <curl/curl.h>
#include <charconv>
#include <memory>
#include <string_view>
#include <strings.h>

namespace banana::fetch {
namespace {
struct Url {
    std::string origin;
    explicit Url(const std::string& value)
    {
        if (value.empty() || value.size() > 32768 ||
            value.find_first_of("\r\n\t ") != std::string::npos || value.find('\0') != std::string::npos) return;
        std::unique_ptr<CURLU, decltype(&curl_url_cleanup)> url(curl_url(), curl_url_cleanup);
        if (!url || curl_url_set(url.get(), CURLUPART_URL, value.c_str(), CURLU_DISALLOW_USER)) return;
        auto get = [&](CURLUPart part, unsigned int flags = 0) {
            char* raw = nullptr;
            if (curl_url_get(url.get(), part, &raw, flags) != CURLUE_OK) return std::string{};
            std::unique_ptr<char, decltype(&curl_free)> hold(raw, curl_free);
            return std::string(raw);
        };
        const auto scheme = get(CURLUPART_SCHEME), host = get(CURLUPART_HOST), port = get(CURLUPART_PORT, CURLU_DEFAULT_PORT);
        if (scheme != "https" || host.empty() || port != "443") return;
        origin = host;
    }
};
struct Request {
    const Sink* sink;
    std::string* body;
    std::atomic<bool>& stopped;
    int64_t offset;
    long status = 0;
    int64_t rangeStart = -1;
    bool tooLarge = false, sinkStopped = false, badRange = false;
    static int progress(void* p, curl_off_t, curl_off_t, curl_off_t, curl_off_t)
    {
        return static_cast<Request*>(p)->stopped.load(std::memory_order_relaxed) ? 1 : 0;
    }
    static size_t header(char* buf, size_t size, size_t n, void* ptr)
    {
        auto& r = *static_cast<Request*>(ptr);
        std::string_view line(buf, size*n);
        if (line.substr(0, 5) == "HTTP/") {
            r.status = 0;
            r.rangeStart = -1;
            const auto pos = line.find(' ');
            if (pos != line.npos && line.size() >= pos + 4)
                std::from_chars(line.data()+pos+1, line.data()+pos+4, r.status);
        } else if (line.size() >= 14 && !strncasecmp(line.data(),"Content-Range:",14)) {
            line.remove_prefix(14);
            while (!line.empty() && (line[0] == ' ' || line[0] == '\t')) line.remove_prefix(1);
            if (line.substr(0, 6) == "bytes ") {
                line.remove_prefix(6);
                const auto dash = line.find('-');
                if (dash != line.npos && dash > 0) {
                    int64_t start = -1;
                    auto parsed = std::from_chars(line.data(),line.data()+dash,start);
                    if (parsed.ec == std::errc{} && parsed.ptr == line.data()+dash) r.rangeStart = start;
                }
            }
        }
        return size*n;
    }
    static size_t write(char* p, size_t size, size_t n, void* ptr)
    {
        auto& r = *static_cast<Request*>(ptr);
        const size_t len = size*n;
        if (r.stopped.load(std::memory_order_relaxed)) return 0;
        if (r.status < 200 || r.status > 299) return len;
        if (r.body) {
            if (len > 8*1024*1024 - r.body->size()) { r.tooLarge = true; return 0; }
            r.body->append(p, len);
        } else {
            if ((r.offset > 0 && (r.status != 206 || r.rangeStart != r.offset)) ||
                (r.offset == 0 && r.status != 200 && !(r.status == 206 && r.rangeStart == 0))) {
                r.badRange = true; return 0;
            }
            if (!(*r.sink)(p, len)) { r.sinkStopped = true; return 0; }
        }
        return len;
    }
};
}
std::string CloudHttp::encode(const std::string& value)
{
    static constexpr char hex[] = "0123456789ABCDEF";
    std::string out;
    out.reserve(value.size());
    for (unsigned char c : value) {
        if ((c >= 'a' && c <= 'z') || (c >= 'A' && c <= 'Z') || (c >= '0' && c <= '9') ||
            c == '-' || c == '_' || c == '.' || c == '~') out += char(c);
        else { out += '%'; out += hex[c >> 4]; out += hex[c & 15]; }
    }
    return out;
}
Result CloudHttp::text(const std::string& url,const std::vector<std::string>& headers,std::string& body)
{
    body.clear();
    return request(url,headers,0,nullptr,&body);
}
Result CloudHttp::stream(const std::string& url,const std::vector<std::string>& headers,int64_t offset,const Sink& sink)
{
    if (offset < 0) return {Err::LOCAL, "Invalid cloud download offset."};
    return request(url,headers,offset,&sink,nullptr);
}
Result CloudHttp::request(std::string url,const std::vector<std::string>& headers,int64_t offset,const Sink* sink,std::string* body)
{
    const Url start(url);
    if (start.origin.empty()) return {Err::UNSAFE, "The cloud returned an unsafe URL."};
    bool useHeaders = true;
    for (int hop=0; hop<6; ++hop) {
        if (stopped.load(std::memory_order_relaxed)) return {Err::STOPPED};
        std::unique_ptr<CURL, decltype(&curl_easy_cleanup)> curl(curl_easy_init(), curl_easy_cleanup);
        if (!curl) return {Err::LOCAL, "Couldn't start the cloud connection."};
        curl_slist* list = nullptr;
        if (useHeaders) for (const auto& h : headers) {
            if (h.find_first_of("\r\n") != std::string::npos || h.find('\0') != std::string::npos) {
                curl_slist_free_all(list); return {Err::UNSAFE, "Invalid cloud connection credential."};
            }
            auto* next = curl_slist_append(list, h.c_str());
            if (!next) { curl_slist_free_all(list); return {Err::NO_MEMORY}; }
            list = next;
        }
        std::unique_ptr<curl_slist, decltype(&curl_slist_free_all)> keepHeaders(list, curl_slist_free_all);
        Request req{sink,body,stopped,offset};
        auto* c = curl.get();
        curl_easy_setopt(c, CURLOPT_URL, url.c_str());
        curl_easy_setopt(c, CURLOPT_PROTOCOLS_STR, "https");
        curl_easy_setopt(c, CURLOPT_FOLLOWLOCATION, 0L);
        curl_easy_setopt(c, CURLOPT_NOSIGNAL, 1L);
        curl_easy_setopt(c, CURLOPT_SSL_VERIFYPEER, 1L);
        curl_easy_setopt(c, CURLOPT_SSL_VERIFYHOST, 2L);
        curl_easy_setopt(c, CURLOPT_CONNECTTIMEOUT, 12L);
        curl_easy_setopt(c, CURLOPT_LOW_SPEED_LIMIT, 1L);
        curl_easy_setopt(c, CURLOPT_LOW_SPEED_TIME, 30L);
        if (body) curl_easy_setopt(c, CURLOPT_TIMEOUT, 40L);
        curl_easy_setopt(c, CURLOPT_HTTPHEADER, list);
        curl_easy_setopt(c, CURLOPT_USERAGENT, "FileHub-BananaOS/1");
        curl_easy_setopt(c, CURLOPT_WRITEFUNCTION, &Request::write);
        curl_easy_setopt(c, CURLOPT_WRITEDATA, &req);
        curl_easy_setopt(c, CURLOPT_HEADERFUNCTION, &Request::header);
        curl_easy_setopt(c, CURLOPT_HEADERDATA, &req);
        curl_easy_setopt(c, CURLOPT_NOPROGRESS, 0L);
        curl_easy_setopt(c, CURLOPT_XFERINFOFUNCTION, &Request::progress);
        curl_easy_setopt(c, CURLOPT_XFERINFODATA, &req);
        // Don't let libcurl automatically decode a gzip content encoding on a ranged download.
        const auto range = (offset > 0) ? std::to_string(offset) + "-" : std::string{};
        if (offset > 0) curl_easy_setopt(c, CURLOPT_RANGE, range.c_str());
        const auto code = curl_easy_perform(c);
        if (req.tooLarge) return {Err::UNSAFE, "The cloud response was too large."};
        if (req.badRange) return {offset > 0 ? Err::NO_RESUME : Err::UNSAFE, "The cloud did not return the requested file bytes."};
        if (req.sinkStopped || stopped.load(std::memory_order_relaxed) || code == CURLE_ABORTED_BY_CALLBACK) return {Err::STOPPED};
        if (code == CURLE_OPERATION_TIMEDOUT) return {Err::TIMEOUT, "The cloud connection timed out."};
        if (code == CURLE_PEER_FAILED_VERIFICATION || code == CURLE_SSL_CACERT_BADFILE)
            return {Err::DENIED, "The cloud TLS certificate could not be verified."};
        if (code != CURLE_OK) return {Err::NETWORK, "The cloud connection failed."};
        if (req.status >= 300 && req.status < 400) {
            char* next = nullptr;
            if (!sink || curl_easy_getinfo(c, CURLINFO_REDIRECT_URL, &next) != CURLE_OK || !next)
                return {Err::UNSAFE, "Unexpected redirect from the cloud."};
            const Url redirect(next);
            if (redirect.origin.empty()) return {Err::UNSAFE, "The cloud returned an unsafe redirect."};
            if (strcasecmp(start.origin.c_str(),redirect.origin.c_str())) useHeaders = false;
            url = next;
            continue;
        }
        if (req.status == 401 || req.status == 403) return {Err::AUTH, "Cloud login failed or expired."};
        if (req.status == 404) return {Err::NOT_FOUND, "The cloud file or folder was not found."};
        if (req.status == 416 && offset > 0) return {Err::NO_RESUME, "Cloud download cannot resume."};
        if (req.status == 429 || req.status >= 500) return {Err::NETWORK, "The cloud service is temporarily unavailable."};
        if (req.status < 200 || req.status >= 300) return {Err::OTHER, "The cloud rejected the request."};
        if (sink && offset > 0 && (req.status != 206 || req.rangeStart != offset)) return {Err::NO_RESUME};
        if (sink && offset == 0 && req.status != 200 && !(req.status == 206 && req.rangeStart == 0))
            return {Err::UNSAFE};
        return {};
    }
    return {Err::UNSAFE, "Too many cloud redirects."};
}
}
