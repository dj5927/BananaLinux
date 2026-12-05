//! Safe, format-faithful readers for Nintendo 3DS graphics formats.
//!
//! The parser keeps file offsets, flags, dictionaries, and raw payloads visible.
//! Higher-level mesh and texture conversion belongs in `cgfx-renderer`.

mod animation;
mod bch;
mod cgfx;
mod error;
mod pica;
mod reader;

pub use animation::*;
pub use bch::*;
pub use cgfx::*;
pub use error::{ParseError, ParseErrorKind, Result};
pub use pica::*;

/// Identifies and parses a supported 3DS graphics container.
pub fn parse(data: &[u8]) -> Result<GraphicsFile<'_>> {
    match data.get(..4) {
        Some(b"CGFX") => parse_cgfx(data).map(GraphicsFile::Cgfx),
        Some([b'B', b'C', b'H', 0]) => parse_bch(data).map(GraphicsFile::Bch),
        _ => Err(ParseError::new(
            0,
            ParseErrorKind::InvalidMagic {
                expected: "CGFX or BCH",
            },
        )),
    }
}

#[derive(Debug)]
pub enum GraphicsFile<'a> {
    Cgfx(Cgfx<'a>),
    Bch(Bch<'a>),
}
