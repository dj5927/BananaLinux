#pragma once
#include <string_view>

namespace banana {
inline bool classicRetroMenu(std::string_view id)
{
    return id=="dos" || id=="pcengine" || id=="pcenginecd" || id=="pc98" ||
           id=="wonderswan" || id=="wonderswancolor" || id=="msx" ||
           id=="ngp" || id=="ngpc";
}
inline bool classicGameMenu(std::string_view id)
{
    return classicRetroMenu(id) || id=="scummvm";
}
}
