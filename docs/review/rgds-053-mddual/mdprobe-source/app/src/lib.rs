// SPDX-License-Identifier: GPL-3.0-only
//! MD Companion: the program that the host runs. It joins the console (`mdengine`), what single games add
//! (`games`), saves and settings (`mdprogram`), the states of earlier versions (`older`), the game list and menus
//! (`mdmenus`) and the game's pages (`panels`).

pub mod app;
mod beside;
mod buttons;
mod carrying;
mod clock;
mod desk;
pub mod earlier;
mod find;
mod follow;
pub mod games;
mod marks;
mod notes;
mod over;
pub mod older;
mod pads;
mod page;
mod panels;
mod place;
mod play;
mod record;
mod roms;
mod tree;
mod tweaks;

pub use panels::screen;

use std::io::{self, ErrorKind, Read};

mdhost::program!(app::make);

/// Reads a file to its end. One of more than `most` bytes is refused as `InvalidData`.
fn read_most(file: impl Read, most: u64) -> io::Result<Vec<u8>> {
    let mut bytes = Vec::new();
    file.take(most + 1).read_to_end(&mut bytes)?;
    if bytes.len() as u64 > most { Err(ErrorKind::InvalidData.into()) } else { Ok(bytes) }
}

fn log(text: &str) {
    mdhost::note(text);
}

/// Reports only the same second-screen capability the emulator enables after
/// opening the selected ROM. It does not start graphics, alter saves, or guess
/// from the filename. Archives use the same reader and cartridge selection.
pub fn probe_dual(path: &std::path::Path) -> Result<bool, String> {
    let name = path.file_name().ok_or("invalid path")?.to_string_lossy().into_owned();
    let meta = std::fs::metadata(path).map_err(|e| e.to_string())?;
    if !meta.is_file() { return Err("not a regular file".into()); }
    let file = std::fs::File::open(path).map_err(|e| e.to_string())?;
    let folder = path.parent().unwrap_or(std::path::Path::new(".")).to_path_buf();
    let found = find::find(find::Wanted::File { name, file }, folder)?;
    Ok(found.copy.extras && found.copy.game.is_some_and(|i| games::has_companion_pages(i, &found.rom)))
}
