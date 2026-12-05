#pragma once
#include "../rnds/RndsUI.h"
#include <future>
#include <string>
#include <vector>

// One selected game only. The Vulkan renderer runs in a separate process and owns no display.
class CtrBannerPreview {
public:
    ~CtrBannerPreview();
    bool update(const std::string& path, double now, rnds::Backend& backend);
    bool busy() const { return scheduled || pid > 0 || loading.valid(); }
    const rnds::TexPtr& frame() const { return texture; }
private:
    void stop();
    bool start(const std::vector<uint8_t>& bytes);
    std::future<std::vector<uint8_t>> loading;
    std::string path, loadingPath;
    bool scheduled = false;
    double due = 0, deadline = 0;
    int pid = -1, stream = -1;
    size_t used = 0;
    rnds::Bitmap bitmap;
    rnds::TexPtr texture;
};
