// SPDX-License-Identifier: GPL-3.0-only
//! The games that have a module of their own, from `../games/all`. Any other cartridge runs on the plain console.

use mdprogram::rom::{classify, Facts};
use shared::Module;
use std::sync::LazyLock;

pub static GAMES: LazyLock<Vec<&Module>> = LazyLock::new(|| games::all().collect());

/// How each game is recognised, in the order of `GAMES`.
pub static FACTS: LazyLock<Vec<Facts>> = LazyLock::new(|| {
    let facts = |m: &&'static Module| Facts { game: m.game, cartridges: m.cartridges, tweaks: m.tweaks, listed: games::listed(m.game.id) };
    GAMES.iter().map(facts).collect()
});

/// A game's title, or the id itself for a game that has no module.
pub fn title(id: &str) -> &str {
    FACTS.iter().find(|facts| facts.game.id == id).map_or(id, |facts| facts.game.title)
}

/// The module for this cartridge, if its game has one.
pub fn of(rom: &[u8]) -> Option<&'static Module> {
    classify(&FACTS, rom).ok()?.game.map(|n| GAMES[n])
}

pub fn has_companion_pages(index: usize, rom: &[u8]) -> bool {
    GAMES.get(index).is_some_and(|m| games::has_companion_pages(m, rom))
}
