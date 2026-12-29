// SPDX-License-Identifier: GPL-3.0-only
// Lightweight read-only ROM inspection used by the BananaOS library.
fn main() {
    let mut args = std::env::args_os().skip(1);
    let Some(path) = args.next() else { std::process::exit(2); };
    if args.next().is_some() { std::process::exit(2); }
    #[cfg(target_os = "linux")]
    {
        // Background scan should never compete with the game or UI.
        // No external command, paths are passed as literal argv.
        match mdcompanion::probe_dual(std::path::Path::new(&path)) {
            Ok(true) => std::process::exit(0),
            Ok(false) => std::process::exit(1),
            Err(_) => std::process::exit(2),
        }
    }
    #[cfg(not(target_os = "linux"))]
    std::process::exit(2);
}
