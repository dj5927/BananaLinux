#pragma once
// Trusted RG DS UI binding: no environment/browser/SD inputs grant readiness.
// The firmware-side supervisor must retain the controller and callbacks until
// the game panel exits, and revoke on loss of runtime, lease, audio or lid.
#include "game_panel_controller.hpp"
namespace tube {
struct RgdsGameBinding {
    GamePanelController<>* controller=nullptr;
    std::function<bool()> ready={};
    std::function<bool()> awake={};
};
}
