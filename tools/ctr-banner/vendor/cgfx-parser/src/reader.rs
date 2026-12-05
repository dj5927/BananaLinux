use nom::{
    Parser,
    bytes::complete::take,
    number::complete::{le_f32, le_i16, le_i32, le_u8, le_u16, le_u32},
};

use crate::{ParseError, ParseErrorKind, Result};

#[derive(Clone)]
pub(crate) struct Reader<'a> {
    data: &'a [u8],
    position: usize,
}

impl<'a> Reader<'a> {
    pub(crate) const fn new(data: &'a [u8], position: usize) -> Self {
        Self { data, position }
    }

    pub(crate) const fn position(&self) -> usize {
        self.position
    }

    pub(crate) fn seek(&mut self, position: usize) -> Result<()> {
        if position > self.data.len() {
            return Err(ParseError::new(position, ParseErrorKind::InvalidOffset));
        }
        self.position = position;
        Ok(())
    }

    pub(crate) fn bytes(&mut self, length: usize) -> Result<&'a [u8]> {
        let input = self
            .data
            .get(self.position..)
            .ok_or_else(|| ParseError::new(self.position, ParseErrorKind::InvalidOffset))?;
        let (_, value) = take::<usize, _, nom::error::Error<_>>(length)
            .parse(input)
            .map_err(|_| {
                ParseError::new(
                    self.position,
                    ParseErrorKind::UnexpectedEof { needed: length },
                )
            })?;
        self.position += length;
        Ok(value)
    }

    pub(crate) fn u8(&mut self) -> Result<u8> {
        self.number(le_u8)
    }

    pub(crate) fn u16(&mut self) -> Result<u16> {
        self.number(le_u16)
    }

    pub(crate) fn i16(&mut self) -> Result<i16> {
        self.number(le_i16)
    }

    pub(crate) fn u32(&mut self) -> Result<u32> {
        self.number(le_u32)
    }

    pub(crate) fn i32(&mut self) -> Result<i32> {
        self.number(le_i32)
    }

    pub(crate) fn f32(&mut self) -> Result<f32> {
        self.number(le_f32)
    }

    fn number<T>(&mut self, parser: fn(&'a [u8]) -> nom::IResult<&'a [u8], T>) -> Result<T> {
        let input = self
            .data
            .get(self.position..)
            .ok_or_else(|| ParseError::new(self.position, ParseErrorKind::InvalidOffset))?;
        let (remaining, value) = parser(input).map_err(|_| {
            ParseError::new(
                self.position,
                ParseErrorKind::UnexpectedEof {
                    needed: std::mem::size_of::<T>(),
                },
            )
        })?;
        self.position = self.data.len() - remaining.len();
        Ok(value)
    }

    /// Reads a CGFX relative pointer. The pointer is relative to its own field.
    pub(crate) fn relative_offset(&mut self) -> Result<Option<usize>> {
        let base = self.position;
        let value = self.i32()?;
        if value == 0 {
            return Ok(None);
        }
        let absolute = (base as i64)
            .checked_add(i64::from(value))
            .and_then(|offset| usize::try_from(offset).ok())
            .filter(|offset| *offset < self.data.len())
            .ok_or_else(|| ParseError::new(base, ParseErrorKind::InvalidOffset))?;
        Ok(Some(absolute))
    }

    pub(crate) fn vec3(&mut self) -> Result<[f32; 3]> {
        Ok([self.f32()?, self.f32()?, self.f32()?])
    }

    pub(crate) fn matrix_4x3(&mut self) -> Result<[[f32; 4]; 3]> {
        Ok([
            [self.f32()?, self.f32()?, self.f32()?, self.f32()?],
            [self.f32()?, self.f32()?, self.f32()?, self.f32()?],
            [self.f32()?, self.f32()?, self.f32()?, self.f32()?],
        ])
    }
}

pub(crate) fn slice(data: &[u8], offset: usize, length: usize) -> Result<&[u8]> {
    data.get(
        offset
            ..offset
                .checked_add(length)
                .ok_or_else(|| ParseError::new(offset, ParseErrorKind::InvalidOffset))?,
    )
    .ok_or_else(|| ParseError::new(offset, ParseErrorKind::UnexpectedEof { needed: length }))
}

pub(crate) fn c_string(data: &[u8], offset: usize) -> Result<&str> {
    let tail = data
        .get(offset..)
        .ok_or_else(|| ParseError::new(offset, ParseErrorKind::InvalidOffset))?;
    let length = tail
        .iter()
        .position(|byte| *byte == 0)
        .ok_or_else(|| ParseError::new(offset, ParseErrorKind::InvalidValue("string")))?;
    std::str::from_utf8(&tail[..length])
        .map_err(|_| ParseError::new(offset, ParseErrorKind::InvalidUtf8))
}
