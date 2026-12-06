# MKXP graphical controller profiles

Open **This game → Visual key bindings** for an individual project, or **Other systems → Buttons → MKXP → Visual key bindings** for the default. Select a physical button, then toggle one or more RGSS symbols. The editor covers the D-pad, both sticks, A/B/X/Y, L1/R1, L2/R2, L3/R3, Select and Start. F is deliberately excluded. Save with START, or back out without saving. In a game's editor, X on the diagram can copy controller mappings from one valid `keybindings.mkxp1/2/3` beside the project. The input is never rewritten.

Each button can have a short and long assignment. A button with no long assignment is immediate, like ordinary MKXP. If a long assignment is set, short input is emitted on release before 500 ms; long input starts at 500 ms and stays held up to release. A long input does not also emit the short input. The engine still decides how RGSS `Input.trigger?`, `Input.press?`, and `Input.repeat?` consume each assigned symbol. Quick save/load only work if the game itself binds actions to those symbols: there is no generic MKXP save state.

Existing per-game profiles trump the global profile. A game with no graphic profile uses the global profile, and if neither exists the legacy mappings are unchanged. Graphics profiles are written as private per-game native RGSS binding files at launch. Keyboard, text entry, touch, and system shortcuts are independent.

Ship the patched UI and patched MKXP binaries for all bundled Ruby runtimes together with the updated launcher and helper. Carry the change through the versioned RPG runtime image and its manifest for both boards. Do not publish a UI-only image; older standalone engine builds do not read the private profile.
