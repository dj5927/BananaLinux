use cgfx_parser::{BchTexture, CgfxTexture, TextureFormat};
use thiserror::Error;

#[derive(Debug, Clone)]
pub struct DecodedTexture {
    pub name: String,
    pub width: u32,
    pub height: u32,
    pub rgba8: Vec<u8>,
    /// Additional levels after the base image, in largest-to-smallest order.
    pub mipmaps: Vec<DecodedMipLevel>,
    /// Decoded cube images in the order stored by CGFX.
    pub cube_faces: Option<[DecodedCubeFace; 6]>,
}

#[derive(Debug, Clone)]
pub struct DecodedMipLevel {
    pub width: u32,
    pub height: u32,
    pub rgba8: Vec<u8>,
}

#[derive(Debug, Clone)]
pub struct DecodedCubeFace {
    pub width: u32,
    pub height: u32,
    pub rgba8: Vec<u8>,
    pub mipmaps: Vec<DecodedMipLevel>,
}

#[derive(Debug, Error)]
pub enum TextureDecodeError {
    #[error("texture {name} uses unsupported format {format:?}")]
    Unsupported { name: String, format: TextureFormat },
    #[error("texture {name} data is truncated")]
    Truncated { name: String },
    #[error("texture {name} has invalid dimensions {width}x{height}")]
    InvalidDimensions {
        name: String,
        width: u32,
        height: u32,
    },
}

const TILE_ORDER: [usize; 64] = [
    0, 1, 8, 9, 2, 3, 10, 11, 16, 17, 24, 25, 18, 19, 26, 27, 4, 5, 12, 13, 6, 7, 14, 15, 20, 21,
    28, 29, 22, 23, 30, 31, 32, 33, 40, 41, 34, 35, 42, 43, 48, 49, 56, 57, 50, 51, 58, 59, 36, 37,
    44, 45, 38, 39, 46, 47, 52, 53, 60, 61, 54, 55, 62, 63,
];

const ETC1_MODIFIERS: [[i16; 4]; 8] = [
    [2, 8, -2, -8],
    [5, 17, -5, -17],
    [9, 29, -9, -29],
    [13, 42, -13, -42],
    [18, 60, -18, -60],
    [24, 80, -24, -80],
    [33, 106, -33, -106],
    [47, 183, -47, -183],
];

pub fn decode_texture(texture: &CgfxTexture<'_>) -> Result<DecodedTexture, TextureDecodeError> {
    let mut decoded = decode_texture_levels(
        texture.name,
        texture.width,
        texture.height,
        texture.format,
        texture.data,
        texture.mip_levels.max(1),
    )?;
    if let Some(faces) = &texture.cube_faces {
        let faces = faces
            .iter()
            .map(|face| {
                decode_texture_levels(
                    texture.name,
                    face.width,
                    face.height,
                    texture.format,
                    face.data,
                    texture.mip_levels.max(1),
                )
                .map(|face| DecodedCubeFace {
                    width: face.width,
                    height: face.height,
                    rgba8: face.rgba8,
                    mipmaps: face.mipmaps,
                })
            })
            .collect::<Result<Vec<_>, _>>()?
            .try_into()
            .expect("a CGFX cube always has six faces");
        decoded.cube_faces = Some(faces);
    }
    Ok(decoded)
}

pub fn decode_bch_texture(texture: &BchTexture<'_>) -> Result<DecodedTexture, TextureDecodeError> {
    decode_texture_levels(
        texture.name,
        texture.width,
        texture.height,
        texture.format,
        texture.data,
        texture.mip_levels.max(1),
    )
}

pub fn decode_texture_data(
    name: &str,
    source_width: u32,
    source_height: u32,
    format: TextureFormat,
    data: &[u8],
) -> Result<DecodedTexture, TextureDecodeError> {
    decode_texture_levels(name, source_width, source_height, format, data, 1)
}

fn decode_texture_levels(
    name: &str,
    source_width: u32,
    source_height: u32,
    format: TextureFormat,
    data: &[u8],
    level_count: u32,
) -> Result<DecodedTexture, TextureDecodeError> {
    let mut levels = Vec::with_capacity(level_count as usize);
    let mut source_offset = 0usize;
    for level in 0..level_count {
        let width = (source_width >> level).max(1);
        let height = (source_height >> level).max(1);
        let byte_length = encoded_level_size(width, height, format).ok_or_else(|| {
            TextureDecodeError::Unsupported {
                name: name.to_owned(),
                format,
            }
        })?;
        let level_data = data
            .get(source_offset..source_offset.saturating_add(byte_length))
            .ok_or_else(|| TextureDecodeError::Truncated {
                name: name.to_owned(),
            })?;
        source_offset += byte_length;
        let texture = TextureView {
            name,
            width,
            height,
            data: level_data,
        };
        levels.push(DecodedMipLevel {
            width,
            height,
            rgba8: decode_texture_view(&texture, format)?,
        });
    }
    let base = levels.remove(0);
    Ok(DecodedTexture {
        name: name.to_owned(),
        width: base.width,
        height: base.height,
        rgba8: base.rgba8,
        mipmaps: levels,
        cube_faces: None,
    })
}

fn decode_texture_view(
    texture: &TextureView<'_>,
    format: TextureFormat,
) -> Result<Vec<u8>, TextureDecodeError> {
    let width = usize::try_from(texture.width).unwrap_or(0);
    let height = usize::try_from(texture.height).unwrap_or(0);
    if width == 0 || height == 0 {
        return Err(TextureDecodeError::InvalidDimensions {
            name: texture.name.to_owned(),
            width: texture.width,
            height: texture.height,
        });
    }
    Ok(match format {
        TextureFormat::Etc1 => decode_etc1(texture, false)?,
        TextureFormat::Etc1A4 => decode_etc1(texture, true)?,
        TextureFormat::Unknown(_) => {
            return Err(TextureDecodeError::Unsupported {
                name: texture.name.to_owned(),
                format,
            });
        }
        format => decode_tiled(texture, format)?,
    })
}

fn encoded_level_size(width: u32, height: u32, format: TextureFormat) -> Option<usize> {
    let pixels = usize::try_from(width)
        .ok()?
        .checked_mul(usize::try_from(height).ok()?)?;
    Some(match format {
        TextureFormat::Rgba8 => pixels.checked_mul(4)?,
        TextureFormat::Rgb8 => pixels.checked_mul(3)?,
        TextureFormat::Rgba5551
        | TextureFormat::Rgb565
        | TextureFormat::Rgba4
        | TextureFormat::La8
        | TextureFormat::Hilo8 => pixels.checked_mul(2)?,
        TextureFormat::L8 | TextureFormat::A8 | TextureFormat::La4 => pixels,
        TextureFormat::L4 | TextureFormat::A4 | TextureFormat::Etc1 => pixels / 2,
        TextureFormat::Etc1A4 => pixels,
        TextureFormat::Unknown(_) => return None,
    })
}

struct TextureView<'a> {
    name: &'a str,
    width: u32,
    height: u32,
    data: &'a [u8],
}

fn decode_tiled(
    texture: &TextureView<'_>,
    format: TextureFormat,
) -> Result<Vec<u8>, TextureDecodeError> {
    let width = texture.width as usize;
    let height = texture.height as usize;
    let mut output = vec![0; width * height * 4];
    let mut source = 0usize;
    let mut nibble_high = false;
    for tile_y in 0..height.div_ceil(8) {
        for tile_x in 0..width.div_ceil(8) {
            for morton in TILE_ORDER {
                let x = tile_x * 8 + morton % 8;
                let y = tile_y * 8 + morton / 8;
                let pixel = match format {
                    TextureFormat::Rgba8 => {
                        let value = bytes(texture, source, 4)?;
                        source += 4;
                        [value[3], value[2], value[1], value[0]]
                    }
                    TextureFormat::Rgb8 => {
                        let value = bytes(texture, source, 3)?;
                        source += 3;
                        [value[2], value[1], value[0], 255]
                    }
                    TextureFormat::Rgba5551 => {
                        let value = u16::from_le_bytes(bytes2(texture, source)?);
                        source += 2;
                        [
                            expand5((value >> 11) as u8),
                            expand5((value >> 6) as u8),
                            expand5((value >> 1) as u8),
                            if value & 1 != 0 { 255 } else { 0 },
                        ]
                    }
                    TextureFormat::Rgb565 => {
                        let value = u16::from_le_bytes(bytes2(texture, source)?);
                        source += 2;
                        [
                            expand5((value >> 11) as u8),
                            expand6((value >> 5) as u8),
                            expand5(value as u8),
                            255,
                        ]
                    }
                    TextureFormat::Rgba4 => {
                        let value = u16::from_le_bytes(bytes2(texture, source)?);
                        source += 2;
                        [
                            expand4((value >> 12) as u8),
                            expand4((value >> 8) as u8),
                            expand4((value >> 4) as u8),
                            expand4(value as u8),
                        ]
                    }
                    TextureFormat::La8 => {
                        let value = bytes(texture, source, 2)?;
                        source += 2;
                        [value[1], value[1], value[1], value[0]]
                    }
                    TextureFormat::Hilo8 => {
                        let value = bytes(texture, source, 2)?;
                        source += 2;
                        [value[1], value[0], 0, 255]
                    }
                    TextureFormat::L8 => {
                        let value = *bytes(texture, source, 1)?.first().expect("one-byte slice");
                        source += 1;
                        [value, value, value, 255]
                    }
                    TextureFormat::A8 => {
                        let value = *bytes(texture, source, 1)?.first().expect("one-byte slice");
                        source += 1;
                        [255, 255, 255, value]
                    }
                    TextureFormat::La4 => {
                        let value = *bytes(texture, source, 1)?.first().expect("one-byte slice");
                        source += 1;
                        let luminance = expand4(value >> 4);
                        [luminance, luminance, luminance, expand4(value)]
                    }
                    TextureFormat::L4 | TextureFormat::A4 => {
                        let value = *bytes(texture, source, 1)?.first().expect("one-byte slice");
                        let nibble = if nibble_high { value >> 4 } else { value & 0xF };
                        if nibble_high {
                            source += 1;
                        }
                        nibble_high = !nibble_high;
                        if format == TextureFormat::L4 {
                            let luminance = expand4(nibble);
                            [luminance, luminance, luminance, 255]
                        } else {
                            [255, 255, 255, expand4(nibble)]
                        }
                    }
                    _ => unreachable!(),
                };
                if x < width && y < height {
                    output[(y * width + x) * 4..(y * width + x + 1) * 4].copy_from_slice(&pixel);
                }
            }
        }
    }
    Ok(output)
}

fn decode_etc1(texture: &TextureView<'_>, alpha: bool) -> Result<Vec<u8>, TextureDecodeError> {
    let width = texture.width as usize;
    let height = texture.height as usize;
    let block_width = width.div_ceil(4);
    let block_height = height.div_ceil(4);
    let mut linear = vec![0u8; width * height * 4];
    let mut source = 0usize;
    for block_y in 0..block_height {
        for block_x in 0..block_width {
            let alpha_block = if alpha {
                let value = bytes(texture, source, 8)?;
                source += 8;
                Some(value)
            } else {
                None
            };
            let color_bytes = bytes(texture, source, 8)?;
            source += 8;
            let block = u64::from_be_bytes(color_bytes.try_into().expect("eight-byte slice"));
            let colors = decode_etc1_block(block);
            for y in 0..4 {
                for x in 0..4 {
                    let target_x = block_x * 4 + x;
                    let target_y = block_y * 4 + y;
                    if target_x >= width || target_y >= height {
                        continue;
                    }
                    let source_pixel = (y * 4 + x) * 4;
                    let target_pixel = (target_y * width + target_x) * 4;
                    linear[target_pixel..target_pixel + 3]
                        .copy_from_slice(&colors[source_pixel..source_pixel + 3]);
                    linear[target_pixel + 3] = alpha_block
                        .map(|values| {
                            let index = x * 4 + y;
                            let nibble = if index & 1 == 0 {
                                values[index / 2] & 0xF
                            } else {
                                values[index / 2] >> 4
                            };
                            expand4(nibble)
                        })
                        .unwrap_or(255);
                }
            }
        }
    }

    // ETC blocks are stored in a 2x2 Morton order inside each 8x8 tile.
    let mut output = vec![0u8; linear.len()];
    let order = etc1_block_order(block_width, block_height);
    for (destination, source_block) in order.into_iter().enumerate() {
        let dst_x = destination % block_width;
        let dst_y = destination / block_width;
        let src_x = source_block % block_width;
        let src_y = source_block / block_width;
        for y in 0..4 {
            for x in 0..4 {
                if dst_x * 4 + x >= width
                    || dst_y * 4 + y >= height
                    || src_x * 4 + x >= width
                    || src_y * 4 + y >= height
                {
                    continue;
                }
                let src = ((src_y * 4 + y) * width + src_x * 4 + x) * 4;
                let dst = ((dst_y * 4 + y) * width + dst_x * 4 + x) * 4;
                output[dst..dst + 4].copy_from_slice(&linear[src..src + 4]);
            }
        }
    }
    Ok(output)
}

fn decode_etc1_block(block: u64) -> [u8; 64] {
    // PICA stores each ETC1 block as the selector word followed by the color
    // word. This is the opposite 32-bit half order from the canonical ETC1
    // bit layout, while the bytes inside each word remain big-endian.
    let high = block as u32;
    let low = (block >> 32) as u32;
    let differential = high & 0x0200_0000 != 0;
    let flip = high & 0x0100_0000 != 0;
    let (base1, base2) = if differential {
        let r1 = ((high >> 3) & 0x1F) as i16;
        let g1 = ((high >> 11) & 0x1F) as i16;
        let b1 = ((high >> 19) & 0x1F) as i16;
        let r2 = r1 + sign3((high & 7) as i16);
        let g2 = g1 + sign3(((high >> 8) & 7) as i16);
        let b2 = b1 + sign3(((high >> 16) & 7) as i16);
        (
            [expand5(r1 as u8), expand5(g1 as u8), expand5(b1 as u8)],
            [expand5(r2 as u8), expand5(g2 as u8), expand5(b2 as u8)],
        )
    } else {
        (
            [
                expand4((high >> 4) as u8),
                expand4((high >> 12) as u8),
                expand4((high >> 20) as u8),
            ],
            [
                expand4(high as u8),
                expand4((high >> 8) as u8),
                expand4((high >> 16) as u8),
            ],
        )
    };
    let tables = [((high >> 29) & 7) as usize, ((high >> 26) & 7) as usize];
    let mut output = [0u8; 64];
    for y in 0..4 {
        for x in 0..4 {
            let second = if flip { y >= 2 } else { x >= 2 };
            let bit = x * 4 + y;
            let most_significant = low << 1;
            let index = if bit < 8 {
                ((low >> (bit + 24)) & 1) + ((most_significant >> (bit + 8)) & 2)
            } else {
                ((low >> (bit + 8)) & 1) + ((most_significant >> (bit - 8)) & 2)
            } as usize;
            let modifier = ETC1_MODIFIERS[tables[usize::from(second)]][index];
            let base = if second { base2 } else { base1 };
            let target = (y * 4 + x) * 4;
            output[target] = clamp(i16::from(base[0]) + modifier);
            output[target + 1] = clamp(i16::from(base[1]) + modifier);
            output[target + 2] = clamp(i16::from(base[2]) + modifier);
            output[target + 3] = 255;
        }
    }
    output
}

fn etc1_block_order(width: usize, height: usize) -> Vec<usize> {
    let mut output = Vec::with_capacity(width * height);
    let mut base_accumulator = 0isize;
    let mut row_accumulator = 0isize;
    let mut base_number = 0isize;
    let mut row_number = 0isize;
    for tile in 0..width * height {
        if tile % width == 0 && tile > 0 {
            if row_accumulator < 1 {
                row_accumulator += 1;
                row_number += 2;
                base_number = row_number;
            } else {
                row_accumulator = 0;
                base_number -= 2;
                row_number = base_number;
            }
        }
        output.push(base_number.max(0) as usize);
        if base_accumulator < 1 {
            base_accumulator += 1;
            base_number += 1;
        } else {
            base_accumulator = 0;
            base_number += 3;
        }
    }
    output
}

fn bytes<'a>(
    texture: &'a TextureView<'_>,
    offset: usize,
    length: usize,
) -> Result<&'a [u8], TextureDecodeError> {
    texture
        .data
        .get(offset..offset.saturating_add(length))
        .ok_or_else(|| TextureDecodeError::Truncated {
            name: texture.name.to_owned(),
        })
}

fn bytes2(texture: &TextureView<'_>, offset: usize) -> Result<[u8; 2], TextureDecodeError> {
    Ok(bytes(texture, offset, 2)?
        .try_into()
        .expect("two-byte slice"))
}

const fn expand4(value: u8) -> u8 {
    let value = value & 0xF;
    (value << 4) | value
}

const fn expand5(value: u8) -> u8 {
    let value = value & 0x1F;
    (value << 3) | (value >> 2)
}

const fn expand6(value: u8) -> u8 {
    let value = value & 0x3F;
    (value << 2) | (value >> 4)
}

const fn sign3(value: i16) -> i16 {
    if value & 4 != 0 { value - 8 } else { value }
}

fn clamp(value: i16) -> u8 {
    value.clamp(0, 255) as u8
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn tile_order_is_a_permutation() {
        let mut order = TILE_ORDER;
        order.sort_unstable();
        assert_eq!(order, std::array::from_fn(|index| index));
    }

    #[test]
    fn channel_expansion_reaches_endpoints() {
        assert_eq!(expand4(0xF), 255);
        assert_eq!(expand5(0x1F), 255);
        assert_eq!(expand6(0x3F), 255);
    }

    #[test]
    fn decodes_la8_and_hilo8_channel_order() {
        let bytes = [0x22, 0xCC].repeat(8 * 8);
        let la8 = decode_texture_data("la8", 8, 8, TextureFormat::La8, &bytes).unwrap();
        let hilo8 = decode_texture_data("hilo8", 8, 8, TextureFormat::Hilo8, &bytes).unwrap();

        assert!(
            la8.rgba8
                .chunks_exact(4)
                .all(|pixel| pixel == [0xCC, 0xCC, 0xCC, 0x22])
        );
        assert!(
            hilo8
                .rgba8
                .chunks_exact(4)
                .all(|pixel| pixel == [0xCC, 0x22, 0, 255])
        );
    }

    #[test]
    fn decodes_declared_mip_chain() {
        let bytes = vec![0; 16 * 16 * 4 + 8 * 8 * 4];
        let texture =
            decode_texture_levels("mips", 16, 16, TextureFormat::Rgba8, &bytes, 2).unwrap();
        assert_eq!((texture.width, texture.height), (16, 16));
        assert_eq!(texture.rgba8.len(), 16 * 16 * 4);
        assert_eq!(texture.mipmaps.len(), 1);
        assert!(texture.cube_faces.is_none());
        assert_eq!(
            (
                texture.mipmaps[0].width,
                texture.mipmaps[0].height,
                texture.mipmaps[0].rgba8.len(),
            ),
            (8, 8, 8 * 8 * 4)
        );
    }

    #[test]
    fn decodes_cgfx_cube_faces() {
        let cgfx = cgfx_parser::parse_cgfx(include_bytes!("../../../awakening_cgfx/entry_00.cgfx"))
            .unwrap();
        let texture = cgfx
            .textures()
            .unwrap()
            .into_iter()
            .find(|texture| texture.name == "COMMON4")
            .unwrap();
        let decoded = decode_texture(&texture).unwrap();
        let faces = decoded.cube_faces.unwrap();

        assert!(faces.iter().all(|face| {
            face.width == 16
                && face.height == 16
                && face.rgba8.len() == 16 * 16 * 4
                && face.mipmaps.is_empty()
        }));
        assert_ne!(faces[0].rgba8, faces[1].rgba8);
    }

    #[test]
    fn decodes_banner_etc1_word_layout() {
        let cgfx =
            cgfx_parser::parse_cgfx(include_bytes!("../../../banner_cgfx/entry_10.cgfx")).unwrap();
        let texture = cgfx
            .textures()
            .unwrap()
            .into_iter()
            .find(|texture| texture.name == "banner_base")
            .unwrap();
        let decoded = decode_texture(&texture).unwrap();
        let center = ((decoded.height / 2 * decoded.width + decoded.width / 2) * 4) as usize;

        assert_eq!(&decoded.rgba8[center..center + 4], &[84, 224, 10, 255]);
    }

    #[test]
    fn decodes_banner_packed_color_channel_order() {
        let cgfx =
            cgfx_parser::parse_cgfx(include_bytes!("../../../banner_cgfx/entry_10.cgfx")).unwrap();
        let texture = cgfx
            .textures()
            .unwrap()
            .into_iter()
            .find(|texture| texture.name == "banner_chara")
            .unwrap();
        let decoded = decode_texture(&texture).unwrap();
        let mario_red = ((24 * decoded.width + 42) * 4) as usize;

        assert_eq!(&decoded.rgba8[mario_red..mario_red + 4], &[189, 8, 8, 255],);
    }
}
