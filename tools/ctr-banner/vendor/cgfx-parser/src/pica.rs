//! PICA200 command-stream and fixed-function material state decoding.

use crate::{ParseError, ParseErrorKind, Result, reader::Reader};

pub const REG_CULLING: u16 = 0x40;
pub const REG_TEX0_BORDER: u16 = 0x81;
pub const REG_TEX0_SIZE: u16 = 0x82;
pub const REG_TEX0_PARAM: u16 = 0x83;
pub const REG_TEX0_LOD: u16 = 0x84;
pub const REG_TEX0_ADDRESS: u16 = 0x85;
pub const REG_TEX0_CUBE_NEGATIVE_X: u16 = 0x86;
pub const REG_TEX0_CUBE_NEGATIVE_Z: u16 = 0x8a;
pub const REG_TEX0_SHADOW: u16 = 0x8b;
pub const REG_TEX0_TYPE: u16 = 0x8e;
pub const REG_TEXUNIT_CONFIG: u16 = 0x80;
pub const REG_PROCTEX_CONFIG: u16 = 0xa8;
pub const REG_PROCTEX_NOISE_U: u16 = 0xa9;
pub const REG_PROCTEX_NOISE_V: u16 = 0xaa;
pub const REG_PROCTEX_NOISE_FREQUENCY: u16 = 0xab;
pub const REG_PROCTEX_LUT: u16 = 0xac;
pub const REG_PROCTEX_LUT_OFFSET: u16 = 0xad;
pub const REG_PROCTEX_LUT_CONFIG: u16 = 0xaf;
pub const REG_PROCTEX_LUT_DATA0: u16 = 0xb0;
pub const REG_PROCTEX_LUT_DATA7: u16 = 0xb7;
pub const REG_TEV_BUFFER_UPDATE: u16 = 0xe0;
pub const REG_TEV_BUFFER_COLOR: u16 = 0xfd;
pub const REG_COLOR_OPERATION: u16 = 0x100;
pub const REG_BLEND: u16 = 0x101;
pub const REG_LOGIC_OP: u16 = 0x102;
pub const REG_BLEND_COLOR: u16 = 0x103;
pub const REG_ALPHA_TEST: u16 = 0x104;
pub const REG_STENCIL_TEST: u16 = 0x105;
pub const REG_STENCIL_OP: u16 = 0x106;
pub const REG_DEPTH_TEST: u16 = 0x107;
pub const REG_LIGHTING_LUT_CONFIG: u16 = 0x1c5;
pub const REG_LIGHTING_LUT_DATA0: u16 = 0x1c8;
pub const REG_LIGHTING_LUT_DATA7: u16 = 0x1cf;
pub const REG_LIGHTING_LUT_ABSOLUTE: u16 = 0x1d0;
pub const REG_LIGHTING_LUT_INPUT: u16 = 0x1d1;
pub const REG_LIGHTING_LUT_SCALE: u16 = 0x1d2;

#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub struct PicaWrite {
    pub register: u16,
    pub mask: u8,
    pub value: u32,
    pub source_offset: usize,
}

#[derive(Debug, Clone, Copy, Default, PartialEq)]
pub struct PicaLightingLutEntry {
    pub value: f32,
    pub difference: f32,
}

#[derive(Debug, Clone, Copy, PartialEq)]
pub struct PicaLightingLutWrite {
    pub table: u8,
    pub index: u8,
    pub entry: PicaLightingLutEntry,
}

#[derive(Debug, Clone, Copy, PartialEq, Eq)]
struct PicaProceduralLutWrite {
    table: u8,
    index: u8,
    value: u32,
}

#[derive(Debug, Clone, Copy, Default, PartialEq, Eq)]
pub struct FragmentLightingSampler<'a> {
    pub table_name: Option<&'a str>,
    pub sampler_name: Option<&'a str>,
    pub input: u8,
    pub scale: u8,
    pub absolute: bool,
    pub enabled: bool,
}

#[derive(Debug, Clone, Default, PartialEq, Eq)]
pub struct FragmentLighting<'a> {
    pub enabled: bool,
    pub clamp_highlights: bool,
    pub geometry_factor0: bool,
    pub geometry_factor1: bool,
    /// 0 = none, 1 = primary alpha, 2 = secondary alpha, 3 = both.
    pub fresnel_selector: u8,
    /// 0 = none, 1 = normal map, 2 = tangent map.
    pub bump_mode: u8,
    pub bump_texture: u8,
    pub bump_renormalize: bool,
    /// D0, D1, Fresnel, reflect-R, reflect-G, and reflect-B.
    pub samplers: [FragmentLightingSampler<'a>; 6],
}

#[derive(Debug, Clone, Default, PartialEq)]
pub struct PicaCommandStream {
    pub writes: Vec<PicaWrite>,
    registers: Vec<(u16, u32)>,
    float_uniforms: Vec<(u32, Vec<f32>)>,
    current_float_uniform: Option<u32>,
    lighting_lut_writes: Vec<PicaLightingLutWrite>,
    current_lighting_lut: Option<(u8, u8)>,
    procedural_lut_writes: Vec<PicaProceduralLutWrite>,
    current_procedural_lut: Option<(u8, u8)>,
}

impl PicaCommandStream {
    pub fn parse(data: &[u8], offset: usize, word_count: u32) -> Result<Self> {
        let mut reader = Reader::new(data, offset);
        let words = (0..word_count)
            .map(|_| reader.u32())
            .collect::<Result<Vec<_>>>()?;
        Self::from_words(&words, offset)
    }

    pub fn from_words(words: &[u32], source_offset: usize) -> Result<Self> {
        let mut output = Self::default();
        let mut cursor = 0;
        while cursor < words.len() {
            if cursor + 1 >= words.len() {
                return Err(ParseError::new(
                    source_offset + cursor * 4,
                    ParseErrorKind::UnexpectedEof { needed: 8 },
                ));
            }
            let first = words[cursor];
            let header = words[cursor + 1];
            cursor += 2;
            let register = header as u16;
            let mask = ((header >> 16) & 0xf) as u8;
            let extra = ((header >> 20) & 0x7ff) as usize;
            let consecutive = header & 0x8000_0000 != 0;
            output.write(register, mask, first, source_offset + (cursor - 2) * 4);
            for index in 0..extra {
                let value = *words.get(cursor).ok_or_else(|| {
                    ParseError::new(
                        source_offset + cursor * 4,
                        ParseErrorKind::UnexpectedEof { needed: 4 },
                    )
                })?;
                cursor += 1;
                output.write(
                    register.wrapping_add(if consecutive { index as u16 + 1 } else { 0 }),
                    mask,
                    value,
                    source_offset + (cursor - 1) * 4,
                );
            }
            // Command blocks are padded to an even number of words.
            if cursor & 1 != 0 {
                cursor += 1;
            }
        }
        Ok(output)
    }

    fn write(&mut self, register: u16, mask: u8, value: u32, source_offset: usize) {
        let old = self.register(register).unwrap_or_default();
        let mut merged = old;
        for byte in 0..4 {
            if mask == 0 || mask & (1 << byte) != 0 {
                let byte_mask = 0xff_u32 << (byte * 8);
                merged = (merged & !byte_mask) | (value & byte_mask);
            }
        }
        if let Some(entry) = self.registers.iter_mut().find(|entry| entry.0 == register) {
            entry.1 = merged;
        } else {
            self.registers.push((register, merged));
        }
        self.writes.push(PicaWrite {
            register,
            mask,
            value,
            source_offset,
        });
        if register == 0x2c0 {
            self.current_float_uniform = Some(value & 0x7fff_ffff);
        } else if (0x2c1..=0x2c8).contains(&register)
            && let Some(uniform) = self.current_float_uniform
        {
            if let Some((_, values)) = self
                .float_uniforms
                .iter_mut()
                .find(|entry| entry.0 == uniform)
            {
                values.push(f32::from_bits(value));
            } else {
                self.float_uniforms
                    .push((uniform, vec![f32::from_bits(value)]));
            }
        } else if register == REG_LIGHTING_LUT_CONFIG {
            self.current_lighting_lut = Some((((merged >> 8) & 0x1f) as u8, merged as u8));
        } else if (REG_LIGHTING_LUT_DATA0..=REG_LIGHTING_LUT_DATA7).contains(&register) {
            let (table, index) = self.current_lighting_lut.unwrap_or((0, 0));
            let magnitude = ((merged >> 12) & 0x7ff) as f32 / 2047.0;
            self.lighting_lut_writes.push(PicaLightingLutWrite {
                table,
                index,
                entry: PicaLightingLutEntry {
                    value: (merged & 0xfff) as f32 / 4095.0,
                    difference: if merged & 0x0080_0000 != 0 {
                        -magnitude
                    } else {
                        magnitude
                    },
                },
            });
            self.current_lighting_lut = Some((table, index.wrapping_add(1)));
        } else if register == REG_PROCTEX_LUT_CONFIG {
            self.current_procedural_lut = Some((((merged >> 8) & 0xf) as u8, merged as u8));
        } else if (REG_PROCTEX_LUT_DATA0..=REG_PROCTEX_LUT_DATA7).contains(&register) {
            let (table, index) = self.current_procedural_lut.unwrap_or((0, 0));
            self.procedural_lut_writes.push(PicaProceduralLutWrite {
                table,
                index,
                value: merged,
            });
            self.current_procedural_lut = Some((table, index.wrapping_add(1)));
        }
    }

    pub fn register(&self, register: u16) -> Option<u32> {
        self.registers
            .iter()
            .rev()
            .find_map(|entry| (entry.0 == register).then_some(entry.1))
    }

    pub fn append(&mut self, other: &Self) {
        for write in &other.writes {
            self.write(write.register, write.mask, write.value, write.source_offset);
        }
    }

    pub fn register_write(&self, register: u16) -> Option<PicaWrite> {
        self.writes
            .iter()
            .rev()
            .find(|write| write.register == register)
            .copied()
    }

    pub fn float_uniform(&self, register: u32) -> Option<&[f32]> {
        self.float_uniforms
            .iter()
            .find_map(|entry| (entry.0 == register).then_some(entry.1.as_slice()))
    }

    pub fn lighting_lut_writes(&self) -> &[PicaLightingLutWrite] {
        &self.lighting_lut_writes
    }

    pub fn material_state(&self) -> PicaMaterialState {
        PicaMaterialState::from_commands(self)
    }
}

#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub enum CompareFunction {
    Never,
    Always,
    Equal,
    NotEqual,
    Less,
    LessEqual,
    Greater,
    GreaterEqual,
}

impl From<u32> for CompareFunction {
    fn from(value: u32) -> Self {
        match value & 7 {
            0 => Self::Never,
            1 => Self::Always,
            2 => Self::Equal,
            3 => Self::NotEqual,
            4 => Self::Less,
            5 => Self::LessEqual,
            6 => Self::Greater,
            _ => Self::GreaterEqual,
        }
    }
}

#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub enum CullMode {
    None,
    Front,
    Back,
    Unknown(u32),
}

#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub enum BlendEquation {
    Add,
    Subtract,
    ReverseSubtract,
    Min,
    Max,
    Unknown(u32),
}

#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub enum BlendFactor {
    Zero,
    One,
    SourceColor,
    OneMinusSourceColor,
    DestinationColor,
    OneMinusDestinationColor,
    SourceAlpha,
    OneMinusSourceAlpha,
    DestinationAlpha,
    OneMinusDestinationAlpha,
    ConstantColor,
    OneMinusConstantColor,
    ConstantAlpha,
    OneMinusConstantAlpha,
    SourceAlphaSaturate,
    Unknown(u32),
}

fn blend_factor(value: u32) -> BlendFactor {
    use BlendFactor::*;
    match value & 0xf {
        0 => Zero,
        1 => One,
        2 => SourceColor,
        3 => OneMinusSourceColor,
        4 => DestinationColor,
        5 => OneMinusDestinationColor,
        6 => SourceAlpha,
        7 => OneMinusSourceAlpha,
        8 => DestinationAlpha,
        9 => OneMinusDestinationAlpha,
        10 => ConstantColor,
        11 => OneMinusConstantColor,
        12 => ConstantAlpha,
        13 => OneMinusConstantAlpha,
        14 => SourceAlphaSaturate,
        other => Unknown(other),
    }
}

fn blend_equation(value: u32) -> BlendEquation {
    match value & 0xff {
        0 => BlendEquation::Add,
        1 => BlendEquation::Subtract,
        2 => BlendEquation::ReverseSubtract,
        3 => BlendEquation::Min,
        4 => BlendEquation::Max,
        other => BlendEquation::Unknown(other),
    }
}

#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub struct PicaBlendState {
    pub color_equation: BlendEquation,
    pub alpha_equation: BlendEquation,
    pub source_color: BlendFactor,
    pub destination_color: BlendFactor,
    pub source_alpha: BlendFactor,
    pub destination_alpha: BlendFactor,
}

#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub struct PicaTestState {
    pub enabled: bool,
    pub function: CompareFunction,
    pub reference: u8,
    pub mask: u8,
}

#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub struct PicaDepthState {
    pub enabled: bool,
    pub write_enabled: bool,
    pub function: CompareFunction,
}

#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub enum StencilOperation {
    Keep,
    Zero,
    Replace,
    IncrementClamp,
    DecrementClamp,
    Invert,
    IncrementWrap,
    DecrementWrap,
}

#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub struct PicaStencilState {
    pub enabled: bool,
    pub function: CompareFunction,
    pub reference: u8,
    pub read_mask: u8,
    pub write_mask: u8,
    pub fail: StencilOperation,
    pub depth_fail: StencilOperation,
    pub pass: StencilOperation,
}

#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub enum TextureWrap {
    ClampToEdge,
    ClampToBorder,
    Repeat,
    MirroredRepeat,
    Unknown(u8),
}

#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub struct PicaTextureSampler {
    pub enabled: bool,
    pub texture_type: u8,
    pub coordinate: u8,
    pub wrap_u: TextureWrap,
    pub wrap_v: TextureWrap,
    pub mag_linear: bool,
    pub min_filter: u8,
    pub lod_bias_raw: i16,
    pub min_lod: u8,
    pub max_lod: u8,
    pub border_color: [u8; 4],
}

#[derive(Debug, Clone, Copy, Default, PartialEq, Eq)]
pub struct PicaShadowTexture {
    pub orthographic: bool,
    pub bias: u32,
}

#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub struct TevStage {
    pub rgb_sources: [u8; 3],
    pub alpha_sources: [u8; 3],
    pub rgb_operands: [u8; 3],
    pub alpha_operands: [u8; 3],
    pub rgb_operator: u8,
    pub alpha_operator: u8,
    pub constant: [u8; 4],
    pub rgb_scale: u8,
    pub alpha_scale: u8,
}

#[derive(Debug, Clone, PartialEq, Eq)]
pub struct PicaProceduralTexture {
    pub enabled: bool,
    pub coordinate: u8,
    pub config: u32,
    pub noise_u: u32,
    pub noise_v: u32,
    pub noise_frequency: u32,
    pub lut: u32,
    pub lut_offsets: u32,
    /// Noise, color-map, and alpha-map LUT entries.
    pub map_tables: [[u32; 128]; 3],
    pub color_table: [u32; 256],
    pub color_difference_table: [u32; 256],
}

impl Default for PicaProceduralTexture {
    fn default() -> Self {
        Self {
            enabled: false,
            coordinate: 0,
            config: 0,
            noise_u: 0,
            noise_v: 0,
            noise_frequency: 0,
            lut: 0,
            lut_offsets: 0,
            map_tables: [[0; 128]; 3],
            color_table: [0; 256],
            color_difference_table: [0; 256],
        }
    }
}

#[derive(Debug, Clone, PartialEq, Eq)]
pub struct PicaMaterialState {
    pub cull: CullMode,
    pub depth: PicaDepthState,
    pub alpha_test: PicaTestState,
    pub stencil: PicaStencilState,
    pub blend: PicaBlendState,
    pub blend_enabled: bool,
    pub logic_operation: u8,
    pub blend_color: [u8; 4],
    pub color_write_mask: u8,
    pub tev: [TevStage; 6],
    pub tev_buffer_color: [u8; 4],
    pub tev_buffer_update_rgb: u8,
    pub tev_buffer_update_alpha: u8,
    /// PICA texturing mode from register 0xE0 (0 = none, 5 = fog, 7 = gas).
    pub fog_mode: u8,
    pub fog_flip: bool,
    pub textures: [PicaTextureSampler; 3],
    /// Positive-X uses texture unit zero's main address; the remaining entries
    /// preserve the five dedicated cube-face address registers.
    pub cube_face_addresses: [u32; 6],
    pub shadow_texture: PicaShadowTexture,
    pub procedural_texture: PicaProceduralTexture,
}

impl PicaMaterialState {
    pub fn from_commands(commands: &PicaCommandStream) -> Self {
        let cull = match commands
            .register(REG_CULLING)
            .or_else(|| commands.register(0x108))
            .unwrap_or(0)
            & 0xf
        {
            0 => CullMode::None,
            1 => CullMode::Front,
            2 => CullMode::Back,
            value => CullMode::Unknown(value),
        };
        let depth = commands.register(REG_DEPTH_TEST).unwrap_or(0);
        let alpha = commands.register(REG_ALPHA_TEST).unwrap_or(0);
        let stencil = commands.register(REG_STENCIL_TEST).unwrap_or(0);
        let stencil_op = commands.register(REG_STENCIL_OP).unwrap_or(0);
        let blend = commands.register(REG_BLEND).unwrap_or(0);
        let color_operation = commands.register(REG_COLOR_OPERATION).unwrap_or(0);
        let tev_buffer_update = commands.register(REG_TEV_BUFFER_UPDATE).unwrap_or(0);
        // CGFX commonly serializes only the low byte of DEPTH_COLOR_MASK. In
        // that case the color-channel bits were not part of the command at
        // all, and treating the zero-filled merged register as an explicit
        // mask disables every color write in downstream renderers.
        let color_mask_written = commands.writes.iter().any(|write| {
            write.register == REG_DEPTH_TEST && (write.mask == 0 || write.mask & 0b0010 != 0)
        });
        let color_write_mask = if color_mask_written {
            ((depth >> 8) & 0xf) as u8
        } else {
            0xf
        };
        let blend_color = commands
            .register(REG_BLEND_COLOR)
            .unwrap_or(0)
            .to_le_bytes();
        Self {
            cull,
            depth: PicaDepthState {
                enabled: depth & 1 != 0,
                write_enabled: depth & 0x1000 != 0,
                function: ((depth >> 4) & 7).into(),
            },
            alpha_test: PicaTestState {
                enabled: alpha & 1 != 0,
                function: ((alpha >> 4) & 7).into(),
                reference: (alpha >> 8) as u8,
                mask: 0xff,
            },
            stencil: PicaStencilState {
                enabled: stencil & 1 != 0,
                function: ((stencil >> 4) & 7).into(),
                reference: (stencil >> 16) as u8,
                read_mask: (stencil >> 24) as u8,
                write_mask: (stencil >> 8) as u8,
                fail: decode_stencil_operation(stencil_op),
                depth_fail: decode_stencil_operation(stencil_op >> 4),
                pass: decode_stencil_operation(stencil_op >> 8),
            },
            blend: PicaBlendState {
                color_equation: blend_equation(blend),
                alpha_equation: blend_equation(blend >> 8),
                source_color: blend_factor(blend >> 16),
                destination_color: blend_factor(blend >> 20),
                source_alpha: blend_factor(blend >> 24),
                destination_alpha: blend_factor(blend >> 28),
            },
            blend_enabled: color_operation & 0x100 != 0,
            logic_operation: commands.register(REG_LOGIC_OP).unwrap_or(3) as u8 & 0xf,
            blend_color,
            color_write_mask,
            tev: std::array::from_fn(|stage| {
                let base = if stage < 4 {
                    0xc0 + stage as u16 * 8
                } else {
                    0xf0 + (stage as u16 - 4) * 8
                };
                decode_tev(commands, base)
            }),
            tev_buffer_color: commands
                .register(REG_TEV_BUFFER_COLOR)
                .unwrap_or_default()
                .to_le_bytes(),
            tev_buffer_update_rgb: ((tev_buffer_update >> 8) & 0xf) as u8,
            tev_buffer_update_alpha: ((tev_buffer_update >> 12) & 0xf) as u8,
            fog_mode: (tev_buffer_update & 7) as u8,
            fog_flip: tev_buffer_update & 0x1_0000 != 0,
            textures: std::array::from_fn(|unit| decode_texture_sampler(commands, unit)),
            cube_face_addresses: std::array::from_fn(|face| {
                if face == 0 {
                    commands.register(REG_TEX0_ADDRESS).unwrap_or(0)
                } else {
                    commands
                        .register(REG_TEX0_CUBE_NEGATIVE_X + face as u16 - 1)
                        .unwrap_or(0)
                }
            }),
            shadow_texture: {
                let shadow = commands.register(REG_TEX0_SHADOW).unwrap_or(0);
                PicaShadowTexture {
                    orthographic: shadow & 1 != 0,
                    bias: (shadow >> 1) & 0x7f_ffff,
                }
            },
            procedural_texture: decode_procedural_texture(commands),
        }
    }
}

fn decode_procedural_texture(commands: &PicaCommandStream) -> PicaProceduralTexture {
    let texture_config = commands.register(REG_TEXUNIT_CONFIG).unwrap_or(0);
    let mut output = PicaProceduralTexture {
        enabled: texture_config & (1 << 10) != 0,
        coordinate: ((texture_config >> 8) & 3) as u8,
        config: commands.register(REG_PROCTEX_CONFIG).unwrap_or(0),
        noise_u: commands.register(REG_PROCTEX_NOISE_U).unwrap_or(0),
        noise_v: commands.register(REG_PROCTEX_NOISE_V).unwrap_or(0),
        noise_frequency: commands.register(REG_PROCTEX_NOISE_FREQUENCY).unwrap_or(0),
        lut: commands.register(REG_PROCTEX_LUT).unwrap_or(0),
        lut_offsets: commands.register(REG_PROCTEX_LUT_OFFSET).unwrap_or(0),
        ..Default::default()
    };
    for write in &commands.procedural_lut_writes {
        match write.table {
            0 => output.map_tables[0][usize::from(write.index) % 128] = write.value,
            2 => output.map_tables[1][usize::from(write.index) % 128] = write.value,
            3 => output.map_tables[2][usize::from(write.index) % 128] = write.value,
            4 => output.color_table[usize::from(write.index)] = write.value,
            5 => output.color_difference_table[usize::from(write.index)] = write.value,
            _ => {}
        }
    }
    output
}

fn decode_stencil_operation(value: u32) -> StencilOperation {
    match value & 7 {
        0 => StencilOperation::Keep,
        1 => StencilOperation::Zero,
        2 => StencilOperation::Replace,
        3 => StencilOperation::IncrementClamp,
        4 => StencilOperation::DecrementClamp,
        5 => StencilOperation::Invert,
        6 => StencilOperation::IncrementWrap,
        _ => StencilOperation::DecrementWrap,
    }
}

fn decode_texture_sampler(commands: &PicaCommandStream, unit: usize) -> PicaTextureSampler {
    let (border_reg, param_reg, lod_reg) = match unit {
        0 => (0x81, 0x83, 0x84),
        1 => (0x91, 0x93, 0x94),
        _ => (0x99, 0x9b, 0x9c),
    };
    let parameter = commands.register(param_reg).unwrap_or(0);
    let config = commands.register(REG_TEXUNIT_CONFIG).unwrap_or(0);
    let lod = commands.register(lod_reg).unwrap_or(0);
    let wrap = |value: u8| match value {
        0 => TextureWrap::ClampToEdge,
        1 => TextureWrap::ClampToBorder,
        2 => TextureWrap::Repeat,
        3 => TextureWrap::MirroredRepeat,
        other => TextureWrap::Unknown(other),
    };
    PicaTextureSampler {
        enabled: config & (1 << unit) != 0,
        texture_type: if unit == 0 {
            ((parameter >> 28) & 7) as u8
        } else {
            0
        },
        coordinate: if unit == 2 && config & (1 << 13) != 0 {
            1
        } else {
            unit as u8
        },
        wrap_u: wrap(((parameter >> 12) & 7) as u8),
        wrap_v: wrap(((parameter >> 8) & 7) as u8),
        mag_linear: parameter >> 1 & 1 != 0,
        min_filter: (((parameter >> 2) & 1) | ((parameter >> 23) & 2)) as u8,
        lod_bias_raw: (((lod & 0x1fff) as i16) << 3) >> 3,
        min_lod: ((lod >> 24) & 0xf) as u8,
        max_lod: ((lod >> 16) & 0xf) as u8,
        border_color: commands.register(border_reg).unwrap_or(0).to_le_bytes(),
    }
}

fn decode_tev(commands: &PicaCommandStream, base: u16) -> TevStage {
    let source = commands.register(base).unwrap_or(0);
    let operand = commands.register(base + 1).unwrap_or(0);
    let combine = commands.register(base + 2).unwrap_or(0);
    let constant = commands.register(base + 3).unwrap_or(0).to_le_bytes();
    let scale = commands.register(base + 4).unwrap_or(0);
    TevStage {
        rgb_sources: [
            source as u8 & 0xf,
            (source >> 4) as u8 & 0xf,
            (source >> 8) as u8 & 0xf,
        ],
        alpha_sources: [
            (source >> 16) as u8 & 0xf,
            (source >> 20) as u8 & 0xf,
            (source >> 24) as u8 & 0xf,
        ],
        rgb_operands: [
            operand as u8 & 0xf,
            (operand >> 4) as u8 & 0xf,
            (operand >> 8) as u8 & 0xf,
        ],
        alpha_operands: [
            (operand >> 12) as u8 & 0x7,
            (operand >> 16) as u8 & 0x7,
            (operand >> 20) as u8 & 0x7,
        ],
        rgb_operator: combine as u8,
        alpha_operator: (combine >> 16) as u8,
        constant,
        rgb_scale: tev_scale(scale as u8 & 3),
        alpha_scale: tev_scale((scale >> 16) as u8 & 3),
    }
}

const fn tev_scale(value: u8) -> u8 {
    if value < 3 { 1 << value } else { 1 }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn decodes_consecutive_register_writes() {
        let stream = PicaCommandStream::from_words(&[0x11, 0x8020_0081, 0x22, 0x33], 0).unwrap();
        assert_eq!(stream.register(0x81), Some(0x11));
        assert_eq!(stream.register(0x82), Some(0x22));
        assert_eq!(stream.register(0x83), Some(0x33));
    }

    #[test]
    fn decodes_lighting_lut_values_and_signed_differences() {
        let raw = 0x0080_0000 | (1024 << 12) | 2048;
        let stream = PicaCommandStream::from_words(
            &[
                0x0000_0607,
                u32::from(REG_LIGHTING_LUT_CONFIG),
                raw,
                u32::from(REG_LIGHTING_LUT_DATA0),
            ],
            0,
        )
        .unwrap();
        let write = stream.lighting_lut_writes()[0];
        assert_eq!((write.table, write.index), (6, 7));
        assert!((write.entry.value - 2048.0 / 4095.0).abs() < 0.0001);
        assert!((write.entry.difference + 1024.0 / 2047.0).abs() < 0.0001);
    }

    #[test]
    fn decodes_tev_buffer_framebuffer_and_texture_state() {
        let command = |register: u16| u32::from(register);
        let stream = PicaCommandStream::from_words(
            &[
                0x0000_2005,
                command(REG_TEXUNIT_CONFIG),
                0x5100_0004,
                command(0x83),
                0x0207_1f00,
                command(0x84),
                0x0001_2345,
                command(REG_TEX0_ADDRESS),
                0x0002_3456,
                command(REG_TEX0_CUBE_NEGATIVE_X),
                0x00ab_cdef,
                command(REG_TEX0_SHADOW),
                0x0000_1541,
                command(REG_DEPTH_TEST),
                0xa55a_3c61,
                command(REG_STENCIL_TEST),
                0x0000_0000,
                command(REG_COLOR_OPERATION),
                0x0000_000a,
                command(REG_LOGIC_OP),
                0x0001_a505,
                command(REG_TEV_BUFFER_UPDATE),
                0x4433_2211,
                command(REG_TEV_BUFFER_COLOR),
                0x0003_0002,
                command(0xc4),
            ],
            0,
        )
        .unwrap();

        let state = stream.material_state();
        assert!(!state.blend_enabled);
        assert_eq!(state.logic_operation, 10);
        assert!(state.depth.enabled);
        assert!(state.depth.write_enabled);
        assert_eq!(state.depth.function, CompareFunction::Less);
        assert_eq!(state.color_write_mask, 5);
        assert!(state.stencil.enabled);
        assert_eq!(state.stencil.function, CompareFunction::Greater);
        assert_eq!(state.stencil.write_mask, 0x3c);
        assert_eq!(state.stencil.reference, 0x5a);
        assert_eq!(state.stencil.read_mask, 0xa5);
        assert_eq!(state.tev_buffer_color, [0x11, 0x22, 0x33, 0x44]);
        assert_eq!(state.tev_buffer_update_rgb, 5);
        assert_eq!(state.tev_buffer_update_alpha, 10);
        assert_eq!(state.fog_mode, 5);
        assert!(state.fog_flip);
        assert_eq!((state.tev[0].rgb_scale, state.tev[0].alpha_scale), (4, 1));
        assert!(state.textures[0].enabled);
        assert!(!state.textures[1].enabled);
        assert!(state.textures[2].enabled);
        assert_eq!(state.textures[2].coordinate, 1);
        assert_eq!(state.textures[0].texture_type, 5);
        assert_eq!(state.textures[0].min_filter, 3);
        assert_eq!(state.textures[0].lod_bias_raw, -256);
        assert_eq!(
            (state.textures[0].min_lod, state.textures[0].max_lod),
            (2, 7)
        );
        assert_eq!(state.cube_face_addresses[..2], [0x0001_2345, 0x0002_3456]);
        assert!(state.shadow_texture.orthographic);
        assert_eq!(state.shadow_texture.bias, 0x55_e6f7);
    }

    #[test]
    fn preserves_procedural_texture_registers_and_luts() {
        let command = |register: u16| u32::from(register);
        let stream = PicaCommandStream::from_words(
            &[
                0x0000_0500,
                command(REG_TEXUNIT_CONFIG),
                0x1234_5678,
                command(REG_PROCTEX_CONFIG),
                0x0000_0407,
                command(REG_PROCTEX_LUT_CONFIG),
                0x4433_2211,
                command(REG_PROCTEX_LUT_DATA0),
                0x0000_0509,
                command(REG_PROCTEX_LUT_CONFIG),
                0x8877_6655,
                command(REG_PROCTEX_LUT_DATA0),
            ],
            0,
        )
        .unwrap();
        let procedural = stream.material_state().procedural_texture;
        assert!(procedural.enabled);
        assert_eq!(procedural.coordinate, 1);
        assert_eq!(procedural.config, 0x1234_5678);
        assert_eq!(procedural.color_table[7], 0x4433_2211);
        assert_eq!(procedural.color_difference_table[9], 0x8877_6655);
    }

    #[test]
    fn partial_depth_command_keeps_default_color_writes() {
        let stream = PicaCommandStream::from_words(
            &[0x0000_0041, u32::from(REG_DEPTH_TEST) | (0b0001 << 16)],
            0,
        )
        .unwrap();

        let state = stream.material_state();
        assert!(state.depth.enabled);
        assert_eq!(state.depth.function, CompareFunction::Less);
        assert_eq!(state.color_write_mask, 0xf);
    }
}
