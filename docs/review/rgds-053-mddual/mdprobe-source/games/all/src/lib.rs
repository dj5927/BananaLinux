// SPDX-License-Identifier: GPL-3.0-only
//! Every game with code of its own. `build.rs` makes the list from the dependencies in `Cargo.toml`.

use shared::facts::Listed;
use shared::Module;

static ALL: &[&Module] = include!(concat!(env!("OUT_DIR"), "/games.rs"));

pub fn all() -> impl Iterator<Item = &'static Module> {
    ALL.iter().copied()
}

/// The entry in `shared/src/list.rs`. Panics when there is none.
pub fn listed(id: &str) -> &'static Listed {
    shared::list::LIST.iter().find(|l| l.id == id).unwrap_or_else(|| panic!("{id} has no entry in games/shared/src/list.rs"))
}

/// Companion pages depend on both the recognised game and its cartridge layout.
/// Reuse the individual page modules' cartridge predicates when present.
pub fn has_companion_pages(module: &Module, rom: &[u8]) -> bool {
    if module.pages.is_none() || !listed(module.game.id).pages { return false; }
    match module.game.id {
        "micro-machines" => micro_machines::track::known_cartridge(rom),
        "speedball-2" => speedball_2::facts::known_cartridge(rom),
        "new-zealand-story" => new_zealand_story::level::known_cartridge(rom),
        _ => true,
    }
}

#[cfg(test)]
mod dual_page_tests {
    use super::*;
    #[test]
    fn micro_machines_layout_requires_all_markers() {
        let mut rom = vec![0; 0x80000];
        let m = all().find(|m| m.game.id == "micro-machines").unwrap();
        assert!(!has_companion_pages(m, &rom));
        for (at, word) in [(0x59c6, 0x2f007000u32), (0x5d66, 0x907880a6), (0x5f14, 0x3d7c5000), (0x3a20, 0x2278bf66), (0x142e, 0x50f88047)] {
            rom[at..at+4].copy_from_slice(&word.to_be_bytes());
        }
        assert!(has_companion_pages(m, &rom));
        rom[0x59c6] ^= 1;
        assert!(!has_companion_pages(m, &rom));
    }
}
