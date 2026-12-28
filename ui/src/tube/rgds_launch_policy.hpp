// RG DS Tube panel launch eligibility. GPL-3.0-only. Trusted launcher/lease facts only.
#pragma once
#include <string_view>
namespace tube {
struct RgdsLaunchFacts {
    bool topSingleLease=false, lowerTouch=false, parental=false;
    bool actualDual=false, lowerEngineControls=false;
    bool scopedPcmCompatible=false;
};
constexpr bool eligibleGameLaunch(RgdsLaunchFacts f) noexcept {
    return f.topSingleLease && f.lowerTouch && !f.parental && !f.actualDual &&
        !f.lowerEngineControls && f.scopedPcmCompatible;
}
constexpr bool trustedRetroarchWrapper(std::string_view run) noexcept {
    using S=std::string_view;
    return run.find(S{"/usr/libexec/banana/run-retroarch "})==0 ||
           run.find(S{"/usr/libexec/banana/run-bananafront "})==0 ||
           run.find(S{"/usr/libexec/banana/run-ps1 "})==0 ||
           run.find(S{"/usr/libexec/banana/run-pico8 "})==0;
}
}
