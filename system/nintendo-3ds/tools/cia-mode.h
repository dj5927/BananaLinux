// SPDX-License-Identifier: GPL-2.0-or-later
#pragma once
#include "core/hle/service/am/am.h"
#include "core/hw/aes/key.h"

inline int BananaCiaMode(int argc, char** argv) {
    if (argc != 4) return 64;
    const bool probe = std::strcmp(argv[1], "--banana-title-id") == 0;
    if (!probe && std::strcmp(argv[1], "--banana-install-cia") != 0) return 64;
    std::error_code ec;
    if (!fs::is_regular_file(argv[2], ec) || !fs::is_directory(argv[3], ec)) return 64;
    FileUtil::SetUserPath((fs::path(argv[3]) / "Azahar").string() + "/");
    Common::Log::Initialize();
    Common::Log::Start();
    HW::AES::InitKeys();
    if (probe) {
        auto loader = Loader::GetLoader(argv[2]);
        u64 id{};
        if (!loader || loader->ReadProgramId(id) != Loader::ResultStatus::Success) return 65;
        std::printf("TITLE %016llx\n", static_cast<unsigned long long>(id));
        return 0;
    }
    unsigned previous = 101;
    const auto result = Service::AM::InstallCIA(argv[2], [&](std::size_t done, std::size_t total) {
        const unsigned pct = total ? static_cast<unsigned>(std::min(99.0, 100.0 * done / total)) : 0;
        if (pct != previous) {
            std::printf("PROGRESS %u\n", pct);
            std::fflush(stdout);
            previous = pct;
        }
    });
    if (result == Service::AM::InstallStatus::Success) return 0;
    return result == Service::AM::InstallStatus::ErrorEncrypted ? 66 : 65;
}
