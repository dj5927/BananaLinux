use std::fmt;

/// Error returned when a binary structure is malformed or unsupported.
#[derive(Debug, Clone, PartialEq, Eq)]
pub struct ParseError {
    pub offset: usize,
    pub kind: ParseErrorKind,
}

impl ParseError {
    pub(crate) const fn new(offset: usize, kind: ParseErrorKind) -> Self {
        Self { offset, kind }
    }
}

impl fmt::Display for ParseError {
    fn fmt(&self, f: &mut fmt::Formatter<'_>) -> fmt::Result {
        write!(f, "{} at file offset 0x{:X}", self.kind, self.offset)
    }
}

impl std::error::Error for ParseError {}

#[derive(Debug, Clone, PartialEq, Eq)]
pub enum ParseErrorKind {
    UnexpectedEof { needed: usize },
    InvalidMagic { expected: &'static str },
    UnsupportedEndian(u16),
    InvalidOffset,
    InvalidUtf8,
    InvalidValue(&'static str),
    Unsupported(&'static str),
}

impl fmt::Display for ParseErrorKind {
    fn fmt(&self, f: &mut fmt::Formatter<'_>) -> fmt::Result {
        match self {
            Self::UnexpectedEof { needed } => {
                write!(f, "unexpected end of input (needed {needed} bytes)")
            }
            Self::InvalidMagic { expected } => write!(f, "expected {expected} magic"),
            Self::UnsupportedEndian(bom) => write!(f, "unsupported byte-order mark 0x{bom:04X}"),
            Self::InvalidOffset => f.write_str("offset points outside the file"),
            Self::InvalidUtf8 => f.write_str("name is not valid UTF-8"),
            Self::InvalidValue(field) => write!(f, "invalid {field}"),
            Self::Unsupported(feature) => write!(f, "unsupported {feature}"),
        }
    }
}

pub type Result<T> = std::result::Result<T, ParseError>;
