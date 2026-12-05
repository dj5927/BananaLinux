use crate::{
    AnimatedValue, AnimationTrackData, CameraAnimationTarget, Interpolation, KeyFrame,
    KeyFrameCurve, LightAnimationTarget, MaterialAnimationTarget, ParseError, ParseErrorKind,
    ParsedAnimationTrack, PicaCommandStream, RepeatMode, Result, TextureFormat,
    cgfx::parse_quantized_keys,
    reader::{Reader, c_string, slice},
};

#[derive(Debug)]
pub struct Bch<'a> {
    data: &'a [u8],
    pub header: BchHeader,
    pub content: BchContent,
    pub relocations: Vec<BchRelocation>,
}

impl<'a> Bch<'a> {
    pub const fn bytes(&self) -> &'a [u8] {
        self.data
    }

    pub fn section(&self, section: BchSection) -> Result<&'a [u8]> {
        let (offset, length) = match section {
            BchSection::MainHeader => (
                self.header.main_header_offset,
                self.header.main_header_length,
            ),
            BchSection::Strings => (
                self.header.string_table_offset,
                self.header.string_table_length,
            ),
            BchSection::GpuCommands => (
                self.header.gpu_commands_offset,
                self.header.gpu_commands_length,
            ),
            BchSection::Data => (self.header.data_offset, self.header.data_length),
            BchSection::ExtendedData => (
                self.header.extended_data_offset.unwrap_or(0),
                self.header.extended_data_length.unwrap_or(0),
            ),
            BchSection::Relocations => (
                self.header.relocation_table_offset,
                self.header.relocation_table_length,
            ),
        };
        slice(self.data, offset as usize, length as usize)
    }

    /// Resolves a BCH pointer at its on-disk field location without mutating the file.
    pub fn pointer_at(&self, field_offset: usize) -> Result<Option<usize>> {
        let mut reader = Reader::new(self.data, field_offset);
        let raw = reader.u32()?;
        if raw == 0 {
            return Ok(None);
        }
        let value = self
            .relocations
            .iter()
            .find(|relocation| relocation.field_offset as usize == field_offset)
            .map_or(u64::from(raw), |relocation| {
                u64::from(raw) + u64::from(relocation.base_offset)
            });
        usize::try_from(value)
            .ok()
            .filter(|offset| *offset < self.data.len())
            .map(Some)
            .ok_or_else(|| ParseError::new(field_offset, ParseErrorKind::InvalidOffset))
    }

    pub fn resource_offsets(&self, kind: BchResourceKind) -> Result<Vec<usize>> {
        let group = self.content.group(kind);
        let mut output = Vec::with_capacity(group.entry_count as usize);
        for index in 0..group.entry_count {
            let field = group.pointer_table_offset as usize + index as usize * 4;
            output.push(
                self.pointer_at(field)?
                    .ok_or_else(|| ParseError::new(field, ParseErrorKind::InvalidOffset))?,
            );
        }
        Ok(output)
    }

    pub fn textures(&self) -> Result<Vec<BchTexture<'a>>> {
        self.resource_offsets(BchResourceKind::Textures)?
            .into_iter()
            .map(|offset| parse_bch_texture(self, offset))
            .collect()
    }

    pub fn models(&self) -> Result<Vec<BchModel<'a>>> {
        self.resource_offsets(BchResourceKind::Models)?
            .into_iter()
            .map(|offset| parse_bch_model(self, offset))
            .collect()
    }

    pub fn skeletal_animations(&self) -> Result<Vec<BchAnimation<'a>>> {
        self.parse_animations(BchResourceKind::SkeletalAnimations)
    }

    pub fn material_animations(&self) -> Result<Vec<BchAnimation<'a>>> {
        self.parse_animations(BchResourceKind::MaterialAnimations)
    }

    pub fn visibility_animations(&self) -> Result<Vec<BchAnimation<'a>>> {
        self.parse_animations(BchResourceKind::VisibilityAnimations)
    }

    pub fn light_animations(&self) -> Result<Vec<BchAnimation<'a>>> {
        self.parse_animations(BchResourceKind::LightAnimations)
    }

    pub fn camera_animations(&self) -> Result<Vec<BchAnimation<'a>>> {
        self.parse_animations(BchResourceKind::CameraAnimations)
    }

    pub fn fog_animations(&self) -> Result<Vec<BchAnimation<'a>>> {
        self.parse_animations(BchResourceKind::FogAnimations)
    }

    pub fn lookup_tables(&self) -> Result<Vec<BchLookupTable<'a>>> {
        self.resource_offsets(BchResourceKind::MaterialLookupTables)?
            .into_iter()
            .map(|offset| parse_bch_lookup_table(self, offset))
            .collect()
    }

    pub fn lights(&self) -> Result<Vec<BchLight<'a>>> {
        self.resource_offsets(BchResourceKind::Lights)?
            .into_iter()
            .map(|offset| parse_bch_light(self, offset))
            .collect()
    }

    pub fn cameras(&self) -> Result<Vec<BchCamera<'a>>> {
        self.resource_offsets(BchResourceKind::Cameras)?
            .into_iter()
            .map(|offset| parse_bch_camera(self, offset))
            .collect()
    }

    pub fn fogs(&self) -> Result<Vec<BchFog<'a>>> {
        self.resource_offsets(BchResourceKind::Fogs)?
            .into_iter()
            .map(|offset| parse_bch_fog(self, offset))
            .collect()
    }

    pub fn scenes(&self) -> Result<Vec<BchScene<'a>>> {
        self.resource_offsets(BchResourceKind::Scenes)?
            .into_iter()
            .map(|offset| parse_bch_scene(self, offset))
            .collect()
    }

    fn parse_animations(&self, kind: BchResourceKind) -> Result<Vec<BchAnimation<'a>>> {
        self.resource_offsets(kind)?
            .into_iter()
            .map(|offset| parse_bch_animation(self, kind, offset))
            .collect()
    }
}

#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub enum BchSection {
    MainHeader,
    Strings,
    GpuCommands,
    Data,
    ExtendedData,
    Relocations,
}

#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub struct BchHeader {
    pub backward_compatibility: u8,
    pub forward_compatibility: u8,
    pub version: u16,
    pub main_header_offset: u32,
    pub string_table_offset: u32,
    pub gpu_commands_offset: u32,
    pub data_offset: u32,
    pub extended_data_offset: Option<u32>,
    pub relocation_table_offset: u32,
    pub main_header_length: u32,
    pub string_table_length: u32,
    pub gpu_commands_length: u32,
    pub data_length: u32,
    pub extended_data_length: Option<u32>,
    pub relocation_table_length: u32,
    pub uninitialized_data_length: u32,
    pub uninitialized_description_length: u32,
    pub flags: Option<u16>,
    pub address_count: Option<u16>,
}

#[derive(Debug, Clone)]
pub struct BchContent {
    pub groups: Vec<BchResourceGroup>,
}

impl BchContent {
    pub fn group(&self, kind: BchResourceKind) -> &BchResourceGroup {
        &self.groups[kind.index()]
    }
}

#[derive(Debug, Clone, Copy, PartialEq, Eq, Hash)]
pub enum BchResourceKind {
    Models,
    Materials,
    Shaders,
    Textures,
    MaterialLookupTables,
    Lights,
    Cameras,
    Fogs,
    SkeletalAnimations,
    MaterialAnimations,
    VisibilityAnimations,
    LightAnimations,
    CameraAnimations,
    FogAnimations,
    Scenes,
}

impl BchResourceKind {
    pub const ALL: [Self; 15] = [
        Self::Models,
        Self::Materials,
        Self::Shaders,
        Self::Textures,
        Self::MaterialLookupTables,
        Self::Lights,
        Self::Cameras,
        Self::Fogs,
        Self::SkeletalAnimations,
        Self::MaterialAnimations,
        Self::VisibilityAnimations,
        Self::LightAnimations,
        Self::CameraAnimations,
        Self::FogAnimations,
        Self::Scenes,
    ];

    const fn index(self) -> usize {
        match self {
            Self::Models => 0,
            Self::Materials => 1,
            Self::Shaders => 2,
            Self::Textures => 3,
            Self::MaterialLookupTables => 4,
            Self::Lights => 5,
            Self::Cameras => 6,
            Self::Fogs => 7,
            Self::SkeletalAnimations => 8,
            Self::MaterialAnimations => 9,
            Self::VisibilityAnimations => 10,
            Self::LightAnimations => 11,
            Self::CameraAnimations => 12,
            Self::FogAnimations => 13,
            Self::Scenes => 14,
        }
    }
}

#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub struct BchResourceGroup {
    pub kind: BchResourceKind,
    pub pointer_table_offset: u32,
    pub entry_count: u32,
    pub name_tree_offset: u32,
}

#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub struct BchRelocation {
    pub table_offset: u32,
    pub target_offset: u32,
    pub flag: u8,
    pub field_offset: u32,
    pub base_offset: u32,
}

#[derive(Debug)]
pub struct BchTexture<'a> {
    pub offset: usize,
    pub name: &'a str,
    pub width: u32,
    pub height: u32,
    pub mip_levels: u32,
    pub format: TextureFormat,
    pub data_offset: usize,
    pub data: &'a [u8],
    pub commands: [Option<PicaCommandStream>; 3],
}

#[derive(Debug)]
pub struct BchModel<'a> {
    pub offset: usize,
    pub flags: u8,
    pub skeleton_scaling_type: u8,
    pub world_matrix: [[f32; 4]; 3],
    pub name: &'a str,
    pub materials: Vec<BchMaterial<'a>>,
    pub bones: Vec<BchBone<'a>>,
    pub objects: Vec<BchObject>,
}

#[derive(Debug)]
pub struct BchMaterial<'a> {
    pub offset: usize,
    pub parameters_offset: Option<usize>,
    pub name: &'a str,
    pub texture_names: [Option<&'a str>; 3],
    pub texture_commands: Option<PicaCommandStream>,
    pub fragment_commands: Option<PicaCommandStream>,
    pub colors: [[u8; 4]; 11],
    pub blend_mode: u8,
    pub vertex_lighting_enabled: bool,
    pub fragment_lighting: crate::FragmentLighting<'a>,
}

#[derive(Debug)]
pub struct BchLookupTable<'a> {
    pub offset: usize,
    pub name: &'a str,
    pub samplers: Vec<BchLookupTableSampler<'a>>,
}

#[derive(Debug)]
pub struct BchLookupTableSampler<'a> {
    pub name: &'a str,
    pub commands: PicaCommandStream,
}

#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub enum BchLightUse {
    Hemisphere,
    Ambient,
    Vertex,
    Fragment,
    Unknown(u8),
}

#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub enum BchLightType {
    Directional,
    Point,
    Spot,
    NotApplicable,
    Unknown(u8),
}

#[derive(Debug)]
pub enum BchLightBody<'a> {
    Hemisphere {
        ground_color: [f32; 4],
        sky_color: [f32; 4],
        direction: [f32; 3],
        lerp_factor: f32,
    },
    Ambient {
        color: [u8; 4],
    },
    Vertex {
        ambient: [f32; 4],
        diffuse: [f32; 4],
        direction: [f32; 3],
        attenuation_constant: f32,
        attenuation_linear: f32,
        attenuation_quadratic: f32,
        spot_exponent: f32,
        spot_cutoff_angle: f32,
    },
    Fragment {
        ambient: [u8; 4],
        diffuse: [u8; 4],
        specular0: [u8; 4],
        specular1: [u8; 4],
        direction: [f32; 3],
        reserved_offsets: [Option<usize>; 2],
        attenuation_start: f32,
        attenuation_end: f32,
        distance_table_name: Option<&'a str>,
        distance_sampler_name: Option<&'a str>,
        angle_table_name: Option<&'a str>,
        angle_sampler_name: Option<&'a str>,
    },
    Unknown {
        body_offset: usize,
    },
}

#[derive(Debug)]
pub struct BchLight<'a> {
    pub offset: usize,
    pub name: &'a str,
    pub scale: [f32; 3],
    pub rotation: [f32; 3],
    pub translation: [f32; 3],
    pub flags: u32,
    pub use_kind: BchLightUse,
    pub light_type: BchLightType,
    pub enabled: bool,
    pub two_sided_diffuse: bool,
    pub distance_attenuation_enabled: bool,
    pub angle_sampler_input: u8,
    pub angle_sampler_scale: u8,
    pub metadata_offset: Option<usize>,
    pub body: BchLightBody<'a>,
}

#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub enum BchCameraViewType {
    Aim,
    LookAt,
    Rotate,
    Unknown(u8),
}

#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub enum BchCameraProjectionType {
    Perspective,
    Orthogonal,
    Unknown(u8),
}

#[derive(Debug, Clone, Copy)]
pub enum BchCameraView {
    Aim { target: [f32; 3], twist: f32 },
    LookAt { target: [f32; 3], up: [f32; 3] },
    Rotate { rotation: [f32; 3] },
    Unknown { offset: usize },
}

#[derive(Debug, Clone, Copy)]
pub enum BchCameraProjection {
    Perspective {
        near: f32,
        far: f32,
        aspect_ratio: f32,
        vertical_fov: f32,
    },
    Orthogonal {
        near: f32,
        far: f32,
        aspect_ratio: f32,
        height: f32,
    },
    Unknown {
        offset: usize,
    },
}

#[derive(Debug)]
pub struct BchCamera<'a> {
    pub offset: usize,
    pub name: &'a str,
    pub scale: [f32; 3],
    pub rotation: [f32; 3],
    pub translation: [f32; 3],
    pub flags: u32,
    pub view_type: BchCameraViewType,
    pub projection_type: BchCameraProjectionType,
    pub inherit_target_rotation: bool,
    pub inherit_target_translation: bool,
    pub inherit_up_rotation: bool,
    pub w_scale: f32,
    pub view_offset: Option<usize>,
    pub projection_offset: Option<usize>,
    pub metadata_offset: Option<usize>,
    pub view: Option<BchCameraView>,
    pub projection: Option<BchCameraProjection>,
}

#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub enum BchFogUpdater {
    Linear,
    Exponential,
    ExponentialSquared,
    Unknown(u8),
}

#[derive(Debug)]
pub struct BchFog<'a> {
    pub offset: usize,
    pub name: &'a str,
    pub scale: [f32; 3],
    pub rotation: [f32; 3],
    pub translation: [f32; 3],
    pub flags: u32,
    pub updater: BchFogUpdater,
    pub z_flip: bool,
    pub attenuate_distance: bool,
    pub color: [u8; 4],
    pub minimum_depth: f32,
    pub maximum_depth: f32,
    pub density: f32,
    pub metadata_offset: Option<usize>,
}

#[derive(Debug)]
pub struct BchSceneReference<'a> {
    pub slot_index: u32,
    pub name: &'a str,
}

#[derive(Debug)]
pub struct BchSceneLightSet<'a> {
    pub slot_index: u32,
    pub light_name_table_offset: Option<usize>,
    pub light_names: Vec<&'a str>,
}

#[derive(Debug)]
pub struct BchScene<'a> {
    pub offset: usize,
    pub name: &'a str,
    pub camera_reference_offset: Option<usize>,
    pub cameras: Vec<BchSceneReference<'a>>,
    pub light_set_offset: Option<usize>,
    pub light_sets: Vec<BchSceneLightSet<'a>>,
    pub fog_reference_offset: Option<usize>,
    pub fogs: Vec<BchSceneReference<'a>>,
    pub metadata_offset: Option<usize>,
}

#[derive(Debug)]
pub struct BchBone<'a> {
    pub offset: usize,
    pub flags: u32,
    pub parent_id: i16,
    pub name: &'a str,
    pub scale: [f32; 3],
    pub rotation: [f32; 3],
    pub translation: [f32; 3],
    pub inverse_bind_matrix: [[f32; 4]; 3],
    pub segment_scale_compensate: bool,
    pub billboard_mode: u8,
}

#[derive(Debug, Clone)]
pub struct BchObject {
    pub name: String,
    pub visible: bool,
    pub material_index: u16,
    pub flags: u16,
    pub node_id: u16,
    pub render_priority: u16,
    pub vertex_commands_offset: usize,
    pub vertex_commands_word_count: u32,
    pub face_header_offset: usize,
    pub face_header_count: u32,
    pub center: [f32; 3],
    pub vertex_commands: PicaCommandStream,
    pub vertex_layout: BchVertexLayout,
    pub faces: Vec<BchFace>,
}

#[derive(Debug, Clone)]
pub struct BchVertexLayout {
    pub data_offset: usize,
    pub stride: u8,
    pub attributes: Vec<BchVertexAttribute>,
    pub scales: BchVertexScales,
}

#[derive(Debug, Clone, Copy)]
pub struct BchVertexAttribute {
    pub semantic: u8,
    pub data_type: u8,
    pub component_count: u8,
    pub byte_offset: u8,
}

#[derive(Debug, Clone, Copy)]
pub struct BchVertexScales {
    pub position_offset: [f32; 3],
    pub position: f32,
    pub normal: f32,
    pub tangent: f32,
    pub color: f32,
    pub tex_coord: [f32; 3],
    pub bone_weight: f32,
}

#[derive(Debug, Clone)]
pub struct BchFace {
    pub skinning_mode: u16,
    pub bone_nodes: Vec<u16>,
    pub index_data_offset: usize,
    pub indices: Vec<u16>,
}

#[derive(Debug)]
pub struct BchAnimation<'a> {
    pub kind: BchResourceKind,
    pub offset: usize,
    pub name: &'a str,
    pub looping: bool,
    pub frame_count: f32,
    pub texture_names: Vec<&'a str>,
    pub tracks: Vec<ParsedAnimationTrack<'a>>,
}

fn read_bch_pointer(bch: &Bch<'_>, reader: &mut Reader<'_>) -> Result<Option<usize>> {
    let field = reader.position();
    reader.u32()?;
    bch.pointer_at(field)
}

fn required_bch_pointer(bch: &Bch<'_>, reader: &mut Reader<'_>) -> Result<usize> {
    let field = reader.position();
    read_bch_pointer(bch, reader)?
        .ok_or_else(|| ParseError::new(field, ParseErrorKind::InvalidOffset))
}

fn read_bch_string<'a>(bch: &Bch<'a>, reader: &mut Reader<'a>) -> Result<&'a str> {
    c_string(bch.data, required_bch_pointer(bch, reader)?)
}

fn read_bch_optional_string<'a>(bch: &Bch<'a>, reader: &mut Reader<'a>) -> Result<Option<&'a str>> {
    read_bch_pointer(bch, reader)?
        .map(|offset| c_string(bch.data, offset))
        .transpose()
}

fn read_bch_vec4(reader: &mut Reader<'_>) -> Result<[f32; 4]> {
    Ok([reader.f32()?, reader.f32()?, reader.f32()?, reader.f32()?])
}

fn read_bch_rgba8(reader: &mut Reader<'_>) -> Result<[u8; 4]> {
    let bytes = reader.bytes(4)?;
    Ok([bytes[0], bytes[1], bytes[2], bytes[3]])
}

fn bch_light_kind(flags: u32) -> (BchLightUse, BchLightType) {
    match (flags & 0xf) as u8 {
        1 => (BchLightUse::Hemisphere, BchLightType::NotApplicable),
        2 => (BchLightUse::Ambient, BchLightType::NotApplicable),
        5 => (BchLightUse::Vertex, BchLightType::Directional),
        6 => (BchLightUse::Vertex, BchLightType::Point),
        7 => (BchLightUse::Vertex, BchLightType::Spot),
        9 => (BchLightUse::Fragment, BchLightType::Directional),
        10 => (BchLightUse::Fragment, BchLightType::Point),
        11 => (BchLightUse::Fragment, BchLightType::Spot),
        other => (BchLightUse::Unknown(other), BchLightType::Unknown(other)),
    }
}

fn parse_bch_light<'a>(bch: &Bch<'a>, offset: usize) -> Result<BchLight<'a>> {
    let mut reader = Reader::new(bch.data, offset);
    let name = read_bch_string(bch, &mut reader)?;
    let scale = reader.vec3()?;
    let rotation = reader.vec3()?;
    let translation = reader.vec3()?;
    let flags = reader.u32()?;
    let (use_kind, light_type) = bch_light_kind(flags);
    let metadata_offset = read_bch_pointer(bch, &mut reader)?;
    let body = match use_kind {
        BchLightUse::Hemisphere => BchLightBody::Hemisphere {
            ground_color: read_bch_vec4(&mut reader)?,
            sky_color: read_bch_vec4(&mut reader)?,
            direction: reader.vec3()?,
            lerp_factor: reader.f32()?,
        },
        BchLightUse::Ambient => BchLightBody::Ambient {
            color: read_bch_rgba8(&mut reader)?,
        },
        BchLightUse::Vertex => BchLightBody::Vertex {
            ambient: read_bch_vec4(&mut reader)?,
            diffuse: read_bch_vec4(&mut reader)?,
            direction: reader.vec3()?,
            attenuation_constant: reader.f32()?,
            attenuation_linear: reader.f32()?,
            attenuation_quadratic: reader.f32()?,
            spot_exponent: reader.f32()?,
            spot_cutoff_angle: reader.f32()?,
        },
        BchLightUse::Fragment => {
            let ambient = read_bch_rgba8(&mut reader)?;
            let diffuse = read_bch_rgba8(&mut reader)?;
            let specular0 = read_bch_rgba8(&mut reader)?;
            let specular1 = read_bch_rgba8(&mut reader)?;
            let direction = reader.vec3()?;
            let reserved_offsets = [
                read_bch_pointer(bch, &mut reader)?,
                read_bch_pointer(bch, &mut reader)?,
            ];
            let attenuation_start = reader.f32()?;
            let attenuation_end = reader.f32()?;
            let distance_table_name = read_bch_optional_string(bch, &mut reader)?;
            let distance_sampler_name = read_bch_optional_string(bch, &mut reader)?;
            let angle_table_name = read_bch_optional_string(bch, &mut reader)?;
            let angle_sampler_name = read_bch_optional_string(bch, &mut reader)?;
            BchLightBody::Fragment {
                ambient,
                diffuse,
                specular0,
                specular1,
                direction,
                reserved_offsets,
                attenuation_start,
                attenuation_end,
                distance_table_name,
                distance_sampler_name,
                angle_table_name,
                angle_sampler_name,
            }
        }
        BchLightUse::Unknown(_) => BchLightBody::Unknown {
            body_offset: reader.position(),
        },
    };
    Ok(BchLight {
        offset,
        name,
        scale,
        rotation,
        translation,
        flags,
        use_kind,
        light_type,
        enabled: flags & 0x100 != 0,
        two_sided_diffuse: flags & 0x1_0000 != 0,
        distance_attenuation_enabled: flags & 0x2_0000 != 0,
        angle_sampler_input: (flags >> 24) as u8 & 0xf,
        angle_sampler_scale: (flags >> 28) as u8 & 0xf,
        metadata_offset,
        body,
    })
}

fn parse_bch_camera<'a>(bch: &Bch<'a>, offset: usize) -> Result<BchCamera<'a>> {
    let mut reader = Reader::new(bch.data, offset);
    let name = read_bch_string(bch, &mut reader)?;
    let scale = reader.vec3()?;
    let rotation = reader.vec3()?;
    let translation = reader.vec3()?;
    let flags = reader.u32()?;
    let view_type = match (flags & 0xf) as u8 {
        0 => BchCameraViewType::Aim,
        1 => BchCameraViewType::LookAt,
        2 => BchCameraViewType::Rotate,
        other => BchCameraViewType::Unknown(other),
    };
    let projection_type = match ((flags >> 8) & 0xf) as u8 {
        0 => BchCameraProjectionType::Perspective,
        1 => BchCameraProjectionType::Orthogonal,
        other => BchCameraProjectionType::Unknown(other),
    };
    let w_scale = reader.f32()?;
    let view_offset = read_bch_pointer(bch, &mut reader)?;
    let projection_offset = read_bch_pointer(bch, &mut reader)?;
    let metadata_offset = read_bch_pointer(bch, &mut reader)?;
    let view = view_offset
        .map(|view_offset| {
            let mut view_reader = Reader::new(bch.data, view_offset);
            Ok(match view_type {
                BchCameraViewType::Aim => BchCameraView::Aim {
                    target: view_reader.vec3()?,
                    twist: view_reader.f32()?,
                },
                BchCameraViewType::LookAt => BchCameraView::LookAt {
                    target: view_reader.vec3()?,
                    up: view_reader.vec3()?,
                },
                BchCameraViewType::Rotate => BchCameraView::Rotate {
                    rotation: view_reader.vec3()?,
                },
                BchCameraViewType::Unknown(_) => BchCameraView::Unknown {
                    offset: view_offset,
                },
            })
        })
        .transpose()?;
    let projection = projection_offset
        .map(|projection_offset| {
            let mut projection_reader = Reader::new(bch.data, projection_offset);
            Ok(match projection_type {
                BchCameraProjectionType::Perspective => BchCameraProjection::Perspective {
                    near: projection_reader.f32()?,
                    far: projection_reader.f32()?,
                    aspect_ratio: projection_reader.f32()?,
                    vertical_fov: projection_reader.f32()?,
                },
                BchCameraProjectionType::Orthogonal => BchCameraProjection::Orthogonal {
                    near: projection_reader.f32()?,
                    far: projection_reader.f32()?,
                    aspect_ratio: projection_reader.f32()?,
                    height: projection_reader.f32()?,
                },
                BchCameraProjectionType::Unknown(_) => BchCameraProjection::Unknown {
                    offset: projection_offset,
                },
            })
        })
        .transpose()?;
    Ok(BchCamera {
        offset,
        name,
        scale,
        rotation,
        translation,
        flags,
        view_type,
        projection_type,
        inherit_target_rotation: flags & 0x1_0000 != 0,
        inherit_target_translation: flags & 0x2_0000 != 0,
        inherit_up_rotation: flags & 0x4_0000 != 0,
        w_scale,
        view_offset,
        projection_offset,
        metadata_offset,
        view,
        projection,
    })
}

fn parse_bch_fog<'a>(bch: &Bch<'a>, offset: usize) -> Result<BchFog<'a>> {
    let mut reader = Reader::new(bch.data, offset);
    let name = read_bch_string(bch, &mut reader)?;
    let scale = reader.vec3()?;
    let rotation = reader.vec3()?;
    let translation = reader.vec3()?;
    let flags = reader.u32()?;
    let updater = match (flags & 0xf) as u8 {
        0 => BchFogUpdater::Linear,
        1 => BchFogUpdater::Exponential,
        2 => BchFogUpdater::ExponentialSquared,
        other => BchFogUpdater::Unknown(other),
    };
    let color = read_bch_rgba8(&mut reader)?;
    let minimum_depth = reader.f32()?;
    let maximum_depth = reader.f32()?;
    let density = reader.f32()?;
    let metadata_offset = read_bch_pointer(bch, &mut reader)?;
    Ok(BchFog {
        offset,
        name,
        scale,
        rotation,
        translation,
        flags,
        updater,
        z_flip: flags & 0x100 != 0,
        attenuate_distance: flags & 0x200 != 0,
        color,
        minimum_depth,
        maximum_depth,
        density,
        metadata_offset,
    })
}

fn parse_bch_scene_references<'a>(
    bch: &Bch<'a>,
    count: u32,
    offset: Option<usize>,
) -> Result<Vec<BchSceneReference<'a>>> {
    if count == 0 {
        return Ok(Vec::new());
    }
    let offset = offset.ok_or_else(|| ParseError::new(0, ParseErrorKind::InvalidOffset))?;
    let mut reader = Reader::new(bch.data, offset);
    (0..count)
        .map(|_| {
            let slot_index = reader.u32()?;
            let name = read_bch_string(bch, &mut reader)?;
            Ok(BchSceneReference { slot_index, name })
        })
        .collect()
}

fn parse_bch_scene_light_sets<'a>(
    bch: &Bch<'a>,
    count: u32,
    offset: Option<usize>,
) -> Result<Vec<BchSceneLightSet<'a>>> {
    if count == 0 {
        return Ok(Vec::new());
    }
    let offset = offset.ok_or_else(|| ParseError::new(0, ParseErrorKind::InvalidOffset))?;
    let mut reader = Reader::new(bch.data, offset);
    (0..count)
        .map(|_| {
            let slot_index = reader.u32()?;
            let light_name_table_offset = read_bch_pointer(bch, &mut reader)?;
            let light_count = reader.u32()?;
            let light_names = if light_count == 0 {
                Vec::new()
            } else {
                let table_offset = light_name_table_offset.ok_or_else(|| {
                    ParseError::new(reader.position(), ParseErrorKind::InvalidOffset)
                })?;
                let mut names_reader = Reader::new(bch.data, table_offset);
                (0..light_count)
                    .map(|_| read_bch_string(bch, &mut names_reader))
                    .collect::<Result<Vec<_>>>()?
            };
            Ok(BchSceneLightSet {
                slot_index,
                light_name_table_offset,
                light_names,
            })
        })
        .collect()
}

fn parse_bch_scene<'a>(bch: &Bch<'a>, offset: usize) -> Result<BchScene<'a>> {
    let mut reader = Reader::new(bch.data, offset);
    let name = read_bch_string(bch, &mut reader)?;
    let camera_reference_offset = read_bch_pointer(bch, &mut reader)?;
    let camera_count = reader.u32()?;
    let light_set_offset = read_bch_pointer(bch, &mut reader)?;
    let light_set_count = reader.u32()?;
    let fog_reference_offset = read_bch_pointer(bch, &mut reader)?;
    let fog_count = reader.u32()?;
    let metadata_offset = read_bch_pointer(bch, &mut reader)?;
    Ok(BchScene {
        offset,
        name,
        camera_reference_offset,
        cameras: parse_bch_scene_references(bch, camera_count, camera_reference_offset)?,
        light_set_offset,
        light_sets: parse_bch_scene_light_sets(bch, light_set_count, light_set_offset)?,
        fog_reference_offset,
        fogs: parse_bch_scene_references(bch, fog_count, fog_reference_offset)?,
        metadata_offset,
    })
}

fn parse_bch_texture<'a>(bch: &Bch<'a>, offset: usize) -> Result<BchTexture<'a>> {
    let mut reader = Reader::new(bch.data, offset);
    let mut command_info = Vec::with_capacity(3);
    for _ in 0..3 {
        command_info.push((read_bch_pointer(bch, &mut reader)?, reader.u32()?));
    }
    reader.u32()?;
    let name = read_bch_string(bch, &mut reader)?;
    let mut commands = [None, None, None];
    for (unit, (command_offset, word_count)) in command_info.into_iter().enumerate() {
        if let Some(command_offset) = command_offset {
            commands[unit] = Some(PicaCommandStream::parse(
                bch.data,
                command_offset,
                word_count,
            )?);
        }
    }
    let unit0 = commands[0]
        .as_ref()
        .ok_or_else(|| ParseError::new(offset, ParseErrorKind::InvalidValue("texture commands")))?;
    let size = unit0.register(crate::REG_TEX0_SIZE).unwrap_or(0);
    let width = size >> 16;
    let height = size & 0xffff;
    let format: TextureFormat = unit0
        .register(crate::REG_TEX0_TYPE)
        .unwrap_or(u32::MAX)
        .into();
    let address_write = unit0
        .register_write(crate::REG_TEX0_ADDRESS)
        .ok_or_else(|| ParseError::new(offset, ParseErrorKind::InvalidValue("texture address")))?;
    let data_offset = bch
        .pointer_at(address_write.source_offset)?
        .unwrap_or(address_write.value as usize);
    let maximum_level = unit0.register(crate::REG_TEX0_LOD).unwrap_or(0) >> 16 & 0xf;
    let mip_levels = texture_mip_levels(width, height, maximum_level);
    let byte_length = (0..mip_levels)
        .map(|level| texture_byte_length(width >> level, height >> level, format))
        .sum();
    Ok(BchTexture {
        offset,
        name,
        width,
        height,
        mip_levels,
        format,
        data_offset,
        data: slice(bch.data, data_offset, byte_length)?,
        commands,
    })
}

fn texture_mip_levels(mut width: u32, mut height: u32, maximum_level: u32) -> u32 {
    let mut levels = 1;
    while levels <= maximum_level && width > 8 && height > 8 {
        levels += 1;
        width >>= 1;
        height >>= 1;
    }
    levels
}

fn texture_byte_length(width: u32, height: u32, format: TextureFormat) -> usize {
    let pixels = width as usize * height as usize;
    match format {
        TextureFormat::Rgba8 => pixels * 4,
        TextureFormat::Rgb8 => pixels * 3,
        TextureFormat::Rgba5551
        | TextureFormat::Rgb565
        | TextureFormat::Rgba4
        | TextureFormat::La8
        | TextureFormat::Hilo8 => pixels * 2,
        TextureFormat::L8 | TextureFormat::A8 => pixels,
        TextureFormat::La4 | TextureFormat::L4 | TextureFormat::A4 | TextureFormat::Etc1 => {
            pixels.div_ceil(2)
        }
        TextureFormat::Etc1A4 => pixels,
        TextureFormat::Unknown(_) => 0,
    }
}

fn parse_bch_model<'a>(bch: &Bch<'a>, offset: usize) -> Result<BchModel<'a>> {
    let mut reader = Reader::new(bch.data, offset);
    let flags = reader.u8()?;
    let skeleton_scaling_type = reader.u8()?;
    reader.u16()?;
    let world_matrix = reader.matrix_4x3()?;
    let materials_offset = required_bch_pointer(bch, &mut reader)?;
    let material_count = reader.u32()?;
    read_bch_pointer(bch, &mut reader)?;
    let objects_offset = required_bch_pointer(bch, &mut reader)?;
    let object_count = reader.u32()?;
    reader.bytes(if bch.header.backward_compatibility > 6 {
        0x28
    } else {
        0x20
    })?;
    let skeleton_offset = read_bch_pointer(bch, &mut reader)?;
    let bone_count = reader.u32()?;
    read_bch_pointer(bch, &mut reader)?;
    let visibility_offset = read_bch_pointer(bch, &mut reader)?;
    reader.u32()?;
    let name = read_bch_string(bch, &mut reader)?;
    let object_name_count = reader.u32()?;
    let object_name_tree_offset = read_bch_pointer(bch, &mut reader)?;
    reader.u32()?;
    read_bch_pointer(bch, &mut reader)?;

    let material_stride = if bch.header.backward_compatibility < 0x21 {
        0x58
    } else {
        0x2c
    };
    let materials = (0..material_count)
        .map(|index| parse_bch_material(bch, materials_offset + index as usize * material_stride))
        .collect::<Result<Vec<_>>>()?;
    let bones = match skeleton_offset {
        Some(skeleton_offset) => (0..bone_count)
            .map(|index| parse_bch_bone(bch, skeleton_offset + index as usize * 0x64))
            .collect::<Result<_>>()?,
        None => Vec::new(),
    };
    let mut object_reader = Reader::new(bch.data, objects_offset);
    let visibility_mask = visibility_offset
        .map(|offset| {
            let mut visibility = Reader::new(bch.data, offset);
            visibility.u32()
        })
        .transpose()?
        .unwrap_or(u32::MAX);
    let object_names = if let Some(name_tree_offset) = object_name_tree_offset {
        let mut names = Reader::new(bch.data, name_tree_offset);
        names.bytes(8)?;
        read_bch_pointer(bch, &mut names)?;
        (0..object_name_count)
            .map(|_| {
                names.bytes(8)?;
                read_bch_string(bch, &mut names)
            })
            .collect::<Result<Vec<_>>>()?
    } else {
        Vec::new()
    };
    let objects = (0..object_count)
        .map(|_| {
            let material_index = object_reader.u16()?;
            let flags = object_reader.u16()?;
            let node_id = object_reader.u16()?;
            let render_priority = object_reader.u16()?;
            let vertex_commands_offset = required_bch_pointer(bch, &mut object_reader)?;
            let vertex_commands_word_count = object_reader.u32()?;
            let face_header_offset = read_bch_pointer(bch, &mut object_reader)?.unwrap_or(0);
            let face_header_count = object_reader.u32()?;
            let extra_commands_offset = read_bch_pointer(bch, &mut object_reader)?;
            let extra_commands_word_count = object_reader.u32()?;
            let center = object_reader.vec3()?;
            object_reader.bytes(12)?;
            let (vertex_commands, vertex_layout, faces) = parse_bch_object_body(
                bch,
                vertex_commands_offset,
                vertex_commands_word_count,
                extra_commands_offset,
                extra_commands_word_count,
                face_header_offset,
                face_header_count,
            )?;
            Ok(BchObject {
                name: object_names
                    .get(usize::from(node_id))
                    .copied()
                    .unwrap_or("<unnamed>")
                    .to_owned(),
                visible: node_id < 32 && visibility_mask & (1 << node_id) != 0,
                material_index,
                flags,
                node_id,
                render_priority,
                vertex_commands_offset,
                vertex_commands_word_count,
                face_header_offset,
                face_header_count,
                center,
                vertex_commands,
                vertex_layout,
                faces,
            })
        })
        .collect::<Result<_>>()?;
    Ok(BchModel {
        offset,
        flags,
        skeleton_scaling_type,
        world_matrix,
        name,
        materials,
        bones,
        objects,
    })
}

fn parse_bch_object_body(
    bch: &Bch<'_>,
    command_offset: usize,
    command_count: u32,
    extra_offset: Option<usize>,
    extra_count: u32,
    face_header_offset: usize,
    face_count: u32,
) -> Result<(PicaCommandStream, BchVertexLayout, Vec<BchFace>)> {
    let mut commands = PicaCommandStream::parse(bch.data, command_offset, command_count)?;
    if let Some(extra_offset) = extra_offset {
        let extra = PicaCommandStream::parse(bch.data, extra_offset, extra_count)?;
        commands.append(&extra);
    }
    let data_write = commands
        .register_write(0x203)
        .or_else(|| commands.register_write(0x200))
        .ok_or_else(|| {
            ParseError::new(
                command_offset,
                ParseErrorKind::InvalidValue("vertex buffer address"),
            )
        })?;
    let data_offset = bch
        .pointer_at(data_write.source_offset)?
        .unwrap_or(data_write.value as usize);
    let buffer_state = commands.register(0x205).unwrap_or(0);
    let stride = ((buffer_state >> 16) & 0xff) as u8;
    let attribute_count = ((buffer_state >> 28) & 0xf) as usize;
    let format_bits = u64::from(commands.register(0x201).unwrap_or(0))
        | (u64::from(commands.register(0x202).unwrap_or(0)) << 32);
    let semantic_bits = u64::from(commands.register(0x2bb).unwrap_or(0))
        | (u64::from(commands.register(0x2bc).unwrap_or(0)) << 32);
    let permutation_bits =
        u64::from(commands.register(0x204).unwrap_or(0)) | (u64::from(buffer_state & 0xffff) << 32);
    let mut byte_offset = 0u8;
    let mut attributes = Vec::with_capacity(attribute_count);
    for slot in 0..attribute_count {
        let attribute_index = ((permutation_bits >> (slot * 4)) & 0xf) as usize;
        let semantic = ((semantic_bits >> (attribute_index * 4)) & 0xf) as u8;
        let format = ((format_bits >> (attribute_index * 4)) & 0xf) as u8;
        let data_type = format & 3;
        let component_count = (format >> 2) + 1;
        attributes.push(BchVertexAttribute {
            semantic,
            data_type,
            component_count,
            byte_offset,
        });
        let width = if data_type == 2 {
            2
        } else if data_type == 3 {
            4
        } else {
            1
        };
        byte_offset = byte_offset.saturating_add(width * component_count);
    }
    let uniforms6 = commands.float_uniform(6).unwrap_or(&[]);
    let uniforms7 = commands.float_uniform(7).unwrap_or(&[]);
    let pop = |values: &[f32], index: usize, default: f32| {
        values
            .len()
            .checked_sub(index + 1)
            .and_then(|index| values.get(index))
            .copied()
            .unwrap_or(default)
    };
    let scales = BchVertexScales {
        position_offset: [
            pop(uniforms6, 0, 0.0),
            pop(uniforms6, 1, 0.0),
            pop(uniforms6, 2, 0.0),
        ],
        tex_coord: [
            pop(uniforms7, 0, 1.0),
            pop(uniforms7, 1, 1.0),
            pop(uniforms7, 2, 1.0),
        ],
        bone_weight: pop(uniforms7, 3, 1.0),
        position: pop(uniforms7, 4, 1.0),
        normal: pop(uniforms7, 5, 1.0),
        tangent: pop(uniforms7, 6, 1.0),
        color: pop(uniforms7, 7, 1.0),
    };
    let faces = (0..face_count)
        .map(|face_index| {
            let base = face_header_offset + face_index as usize * 0x34;
            let mut face = Reader::new(bch.data, base);
            let skinning_mode = face.u16()?;
            let bone_count = face.u16()? as usize;
            let bone_nodes = (0..bone_count)
                .map(|_| face.u16())
                .collect::<Result<Vec<_>>>()?;
            let mut command_header = Reader::new(bch.data, base + 0x2c);
            let index_commands_offset = required_bch_pointer(bch, &mut command_header)?;
            let index_commands_count = command_header.u32()?;
            let index_commands =
                PicaCommandStream::parse(bch.data, index_commands_offset, index_commands_count)?;
            let index_config = index_commands.register(0x227).unwrap_or(0);
            let address_write = index_commands.register_write(0x227).ok_or_else(|| {
                ParseError::new(
                    index_commands_offset,
                    ParseErrorKind::InvalidValue("index buffer address"),
                )
            })?;
            let index_data_offset = bch
                .pointer_at(address_write.source_offset)?
                .unwrap_or((index_config & 0x7fff_ffff) as usize);
            let count = index_commands.register(0x228).unwrap_or(0) as usize;
            let relocation_flag = bch
                .relocations
                .iter()
                .find(|relocation| relocation.field_offset as usize == address_write.source_offset)
                .map(|relocation| relocation.flag);
            let is_u16 = index_config >> 31 != 0
                || matches!(
                    (bch.header.backward_compatibility, relocation_flag),
                    (0..=5, Some(0x26))
                        | (6..=7, Some(0x27))
                        | (8..=0x20, Some(0x28))
                        | (0x21.., Some(0x27))
                        | (0x21.., Some(0x2c))
                );
            let mut indices = Reader::new(bch.data, index_data_offset);
            let indices = (0..count)
                .map(|_| {
                    if is_u16 {
                        indices.u16()
                    } else {
                        indices.u8().map(u16::from)
                    }
                })
                .collect::<Result<_>>()?;
            Ok(BchFace {
                skinning_mode,
                bone_nodes,
                index_data_offset,
                indices,
            })
        })
        .collect::<Result<Vec<_>>>()?;
    Ok((
        commands,
        BchVertexLayout {
            data_offset,
            stride,
            attributes,
            scales,
        },
        faces,
    ))
}

fn parse_bch_material<'a>(bch: &Bch<'a>, offset: usize) -> Result<BchMaterial<'a>> {
    let mut reader = Reader::new(bch.data, offset);
    let parameters_offset = read_bch_pointer(bch, &mut reader)?;
    reader.bytes(12)?;
    let texture_commands_offset = read_bch_pointer(bch, &mut reader)?;
    let texture_commands_word_count = reader.u32()?;
    if bch.header.backward_compatibility < 0x21 {
        reader.bytes(0x30)?;
    } else {
        read_bch_pointer(bch, &mut reader)?;
    }
    let texture_names = [
        read_bch_pointer(bch, &mut reader)?
            .map(|offset| c_string(bch.data, offset))
            .transpose()?,
        read_bch_pointer(bch, &mut reader)?
            .map(|offset| c_string(bch.data, offset))
            .transpose()?,
        read_bch_pointer(bch, &mut reader)?
            .map(|offset| c_string(bch.data, offset))
            .transpose()?,
    ];
    let name = read_bch_string(bch, &mut reader)?;
    let texture_commands = texture_commands_offset
        .map(|commands| PicaCommandStream::parse(bch.data, commands, texture_commands_word_count))
        .transpose()?;
    let mut colors = [[255; 4]; 11];
    let mut fragment_commands = None;
    let mut blend_mode = 0;
    let mut vertex_lighting_enabled = false;
    let mut fragment_lighting = crate::FragmentLighting::default();
    if let Some(parameters_offset) = parameters_offset {
        let mut parameters = Reader::new(bch.data, parameters_offset);
        parameters.u32()?;
        let material_flags = parameters.u16()?;
        let fragment_flags = parameters.u16()?;
        fragment_lighting.enabled = material_flags & 1 != 0;
        vertex_lighting_enabled = material_flags & 2 != 0;
        fragment_lighting.bump_renormalize = fragment_flags & 1 != 0;
        fragment_lighting.clamp_highlights = fragment_flags & 2 != 0;
        fragment_lighting.geometry_factor0 = fragment_flags & 0x10 != 0;
        fragment_lighting.geometry_factor1 = fragment_flags & 0x20 != 0;
        blend_mode = ((fragment_flags >> 10) & 3) as u8;
        parameters.u32()?;
        parameters.bytes(3 * 24)?;
        parameters.bytes(4)?;
        for color in &mut colors {
            let bytes = parameters.bytes(4)?;
            *color = [bytes[0], bytes[1], bytes[2], bytes[3]];
        }
        parameters.bytes(4 + 4 + 24)?;
        parameters.u8()?;
        let fresnel_selector = parameters.u8()?;
        fragment_lighting.fresnel_selector = fresnel_selector;
        fragment_lighting.bump_mode = parameters.u8()?;
        fragment_lighting.bump_texture = parameters.u8()?;
        let lighting_commands = PicaCommandStream::parse(bch.data, parameters.position(), 6)?;
        parameters.bytes(24)?;
        let lighting_absolute = lighting_commands
            .register(crate::REG_LIGHTING_LUT_ABSOLUTE)
            .unwrap_or_default();
        let lighting_input = lighting_commands
            .register(crate::REG_LIGHTING_LUT_INPUT)
            .unwrap_or_default();
        let lighting_scale = lighting_commands
            .register(crate::REG_LIGHTING_LUT_SCALE)
            .unwrap_or_default();
        for (index, sampler) in fragment_lighting.samplers.iter_mut().enumerate() {
            let shift = [0, 4, 12, 24, 20, 16][index];
            sampler.input = ((lighting_input >> shift) & 7) as u8;
            sampler.scale = ((lighting_scale >> shift) & 7) as u8;
            let bit = [2, 0x20, 0x2000, 0x0200_0000, 0x0020_0000, 0x0002_0000][index];
            sampler.absolute = lighting_absolute & bit == 0;
        }
        fragment_lighting.samplers[0].enabled = fragment_flags & 4 != 0;
        fragment_lighting.samplers[1].enabled = fragment_flags & 8 != 0;
        fragment_lighting.samplers[2].enabled = fresnel_selector != 0;
        for sampler in &mut fragment_lighting.samplers[3..] {
            sampler.enabled = fragment_flags & 0x10 != 0;
        }
        parameters.bytes(4 + 4)?;
        let fragment_offset = read_bch_pointer(bch, &mut parameters)?;
        let fragment_count = parameters.u32()?;
        fragment_commands = fragment_offset
            .map(|fragment_offset| {
                PicaCommandStream::parse(bch.data, fragment_offset, fragment_count)
            })
            .transpose()?;
        parameters.u32()?;
        for sampler in &mut fragment_lighting.samplers {
            sampler.table_name = read_bch_pointer(bch, &mut parameters)?
                .map(|offset| c_string(bch.data, offset))
                .transpose()?;
        }
        for sampler in &mut fragment_lighting.samplers {
            sampler.sampler_name = read_bch_pointer(bch, &mut parameters)?
                .map(|offset| c_string(bch.data, offset))
                .transpose()?;
        }
    }
    Ok(BchMaterial {
        offset,
        parameters_offset,
        name,
        texture_names,
        texture_commands,
        fragment_commands,
        colors,
        blend_mode,
        vertex_lighting_enabled,
        fragment_lighting,
    })
}

fn parse_bch_lookup_table<'a>(bch: &Bch<'a>, offset: usize) -> Result<BchLookupTable<'a>> {
    let mut reader = Reader::new(bch.data, offset);
    reader.u32()?;
    let sampler_count = reader.u32()?;
    let name = read_bch_string(bch, &mut reader)?;
    let mut samplers = Vec::with_capacity(sampler_count as usize);
    for _ in 0..sampler_count {
        reader.u32()?;
        let commands_offset = required_bch_pointer(bch, &mut reader)?;
        let command_word_count = reader.u32()?;
        let sampler_name = read_bch_string(bch, &mut reader)?;
        samplers.push(BchLookupTableSampler {
            name: sampler_name,
            commands: PicaCommandStream::parse(bch.data, commands_offset, command_word_count)?,
        });
    }
    Ok(BchLookupTable {
        offset,
        name,
        samplers,
    })
}

fn parse_bch_bone<'a>(bch: &Bch<'a>, offset: usize) -> Result<BchBone<'a>> {
    let mut reader = Reader::new(bch.data, offset);
    let flags = reader.u32()?;
    let parent_id = reader.i16()?;
    reader.u16()?;
    let scale = reader.vec3()?;
    let rotation = reader.vec3()?;
    let translation = reader.vec3()?;
    let inverse_bind_matrix = reader.matrix_4x3()?;
    let name = read_bch_string(bch, &mut reader)?;
    read_bch_pointer(bch, &mut reader)?;
    Ok(BchBone {
        offset,
        flags,
        parent_id,
        name,
        scale,
        rotation,
        translation,
        inverse_bind_matrix,
        segment_scale_compensate: flags & 0x0040_0000 != 0,
        billboard_mode: ((flags >> 16) & 0xf) as u8,
    })
}

fn parse_bch_animation<'a>(
    bch: &Bch<'a>,
    kind: BchResourceKind,
    offset: usize,
) -> Result<BchAnimation<'a>> {
    let mut reader = Reader::new(bch.data, offset);
    let name = read_bch_string(bch, &mut reader)?;
    let animation_flags = reader.u32()?;
    let frame_count = reader.f32()?;
    let table_offset = required_bch_pointer(bch, &mut reader)?;
    let track_count = reader.u32()?;
    reader.u32()?;
    let mut texture_names = Vec::new();
    if kind == BchResourceKind::MaterialAnimations {
        let names_offset = read_bch_pointer(bch, &mut reader)?;
        let name_count = reader.u32()?;
        if let Some(names_offset) = names_offset {
            let mut names = Reader::new(bch.data, names_offset);
            for _ in 0..name_count {
                texture_names.push(read_bch_string(bch, &mut names)?);
            }
        }
    } else if kind == BchResourceKind::VisibilityAnimations {
        reader.u32()?;
    }
    let mut table = Reader::new(bch.data, table_offset);
    let mut tracks = Vec::with_capacity(track_count as usize);
    for _ in 0..track_count {
        let track_offset = required_bch_pointer(bch, &mut table)?;
        tracks.push(parse_bch_animation_track(bch, kind, track_offset)?);
    }
    Ok(BchAnimation {
        kind,
        offset,
        name,
        looping: animation_flags & 1 != 0,
        frame_count,
        texture_names,
        tracks,
    })
}

fn parse_bch_animation_track<'a>(
    bch: &Bch<'a>,
    kind: BchResourceKind,
    offset: usize,
) -> Result<ParsedAnimationTrack<'a>> {
    let mut reader = Reader::new(bch.data, offset);
    let name = read_bch_string(bch, &mut reader)?;
    let type_flags = reader.u32()?;
    let flags = reader.u32()?;
    let segment_type = (type_flags >> 16) & 0xf;
    let data = match kind {
        BchResourceKind::SkeletalAnimations => match segment_type {
            4 => parse_bch_transform(bch, offset, flags)?,
            7 => parse_bch_quaternion_transform(bch, &mut reader, flags)?,
            9 => parse_bch_matrix_transform(bch, &mut reader)?,
            _ => AnimationTrackData::Unsupported { segment_type },
        },
        BchResourceKind::MaterialAnimations => {
            parse_bch_material_animation_track(bch, offset, type_flags, flags, segment_type)?
        }
        BchResourceKind::CameraAnimations => {
            parse_bch_camera_animation_track(bch, offset, type_flags, flags, segment_type)?
        }
        BchResourceKind::LightAnimations => {
            parse_bch_light_animation_track(bch, offset, type_flags, flags, segment_type)?
        }
        BchResourceKind::VisibilityAnimations if segment_type == 8 => {
            parse_bch_visibility_track(bch, &mut reader)?
        }
        BchResourceKind::FogAnimations if segment_type == 5 => AnimationTrackData::Color {
            values: Box::new(parse_bch_animated_values::<4>(bch, offset, flags)?),
            exists: std::array::from_fn(|component| flags & (0x100 << component) == 0),
        },
        _ => AnimationTrackData::Unsupported { segment_type },
    };
    Ok(ParsedAnimationTrack {
        name,
        source_offset: offset,
        flags,
        data,
    })
}

fn parse_bch_camera_animation_track(
    bch: &Bch<'_>,
    offset: usize,
    type_flags: u32,
    flags: u32,
    segment_type: u32,
) -> Result<AnimationTrackData> {
    let values = parse_bch_environment_values(bch, offset, flags, segment_type)?;
    if values.is_empty() {
        return Ok(AnimationTrackData::Unsupported { segment_type });
    }
    Ok(AnimationTrackData::Camera {
        target: match type_flags as u8 {
            5 => CameraAnimationTarget::Transform,
            6 => CameraAnimationTarget::TargetPosition,
            7 => CameraAnimationTarget::Twist,
            8 => CameraAnimationTarget::UpwardVector,
            9 => CameraAnimationTarget::ViewRotation,
            0xa => CameraAnimationTarget::Near,
            0xb => CameraAnimationTarget::Far,
            0xc => CameraAnimationTarget::VerticalFov,
            0xd => CameraAnimationTarget::AspectRatio,
            0xe => CameraAnimationTarget::Height,
            other => CameraAnimationTarget::Unknown(other),
        },
        values,
    })
}

fn parse_bch_light_animation_track(
    bch: &Bch<'_>,
    offset: usize,
    type_flags: u32,
    flags: u32,
    segment_type: u32,
) -> Result<AnimationTrackData> {
    let values = parse_bch_environment_values(bch, offset, flags, segment_type)?;
    if values.is_empty() {
        return Ok(AnimationTrackData::Unsupported { segment_type });
    }
    Ok(AnimationTrackData::Light {
        target: match type_flags as u8 {
            0x1c => LightAnimationTarget::Transform,
            0x1d => LightAnimationTarget::Ambient,
            0x1e => LightAnimationTarget::Diffuse,
            0x1f => LightAnimationTarget::Specular0,
            0x20 => LightAnimationTarget::Specular1,
            0x21 => LightAnimationTarget::Direction,
            0x22 => LightAnimationTarget::DistanceAttenuationStart,
            0x23 => LightAnimationTarget::DistanceAttenuationEnd,
            0x24 => LightAnimationTarget::Enabled,
            other => LightAnimationTarget::Unknown(other),
        },
        values,
    })
}

fn parse_bch_environment_values(
    bch: &Bch<'_>,
    offset: usize,
    flags: u32,
    segment_type: u32,
) -> Result<Vec<AnimatedValue>> {
    if segment_type == 4 {
        let mut values = Vec::with_capacity(9);
        let mut constant_mask = 0x40;
        for component in 0..9 {
            if flags & (0x1_0000 << component) != 0 {
                values.push(AnimatedValue::Absent);
            } else {
                let mut field = Reader::new(bch.data, offset + 0xc + component * 4);
                values.push(if flags & constant_mask != 0 {
                    AnimatedValue::constant(field.f32()?)
                } else {
                    AnimatedValue::Curve(parse_bch_curve(
                        bch,
                        required_bch_pointer(bch, &mut field)?,
                    )?)
                });
            }
            constant_mask <<= if component == 5 { 2 } else { 1 };
        }
        return Ok(values);
    }
    if segment_type == 8 {
        let mut field = Reader::new(bch.data, offset + 0xc);
        let default = (field.u32()? >> 24) & 1;
        field.u32()?;
        let values_offset = read_bch_pointer(bch, &mut field)?;
        let count = field.u32()? as usize;
        let Some(values_offset) = values_offset else {
            return Ok(vec![AnimatedValue::constant(default as f32)]);
        };
        let bytes = slice(bch.data, values_offset, count.div_ceil(8))?;
        let keys = (0..count)
            .map(|frame| KeyFrame {
                frame: frame as f32,
                value: ((bytes[frame / 8] >> (frame % 8)) & 1) as f32,
                in_slope: 0.0,
                out_slope: 0.0,
            })
            .collect();
        return Ok(vec![AnimatedValue::Curve(KeyFrameCurve {
            start_frame: 0.0,
            end_frame: count.saturating_sub(1) as f32,
            interpolation: Interpolation::Step,
            pre_repeat: RepeatMode::None,
            post_repeat: RepeatMode::None,
            keys,
        })]);
    }
    match segment_type {
        0 => Ok(parse_bch_animated_values::<1>(bch, offset, flags)?.into()),
        3 => Ok(parse_bch_animated_values::<3>(bch, offset, flags)?.into()),
        5 => Ok(parse_bch_animated_values::<4>(bch, offset, flags)?.into()),
        _ => Ok(Vec::new()),
    }
}

fn parse_bch_matrix_transform(
    bch: &Bch<'_>,
    reader: &mut Reader<'_>,
) -> Result<AnimationTrackData> {
    reader.u32()?;
    reader.u32()?;
    let matrices_offset = required_bch_pointer(bch, reader)?;
    let matrix_count = reader.u32()? as usize;
    let mut matrices_reader = Reader::new(bch.data, matrices_offset);
    let mut matrices = Vec::with_capacity(matrix_count);
    for _ in 0..matrix_count {
        let mut matrix = [[0.0; 4]; 3];
        for column in &mut matrix {
            for component in column {
                *component = matrices_reader.f32()?;
            }
        }
        matrices.push(matrix);
    }
    Ok(AnimationTrackData::MatrixTransform {
        start_frame: 0.0,
        end_frame: matrix_count.saturating_sub(1) as f32,
        pre_repeat: RepeatMode::None,
        post_repeat: RepeatMode::None,
        matrices,
    })
}

fn parse_bch_transform(bch: &Bch<'_>, offset: usize, flags: u32) -> Result<AnimationTrackData> {
    let mut reader = Reader::new(bch.data, offset + 0x18);
    let mut not_exist_mask = 0x8_0000;
    let mut constant_mask = 0x200;
    let mut groups = [
        [
            AnimatedValue::constant(0.0),
            AnimatedValue::constant(0.0),
            AnimatedValue::constant(0.0),
        ],
        [
            AnimatedValue::constant(0.0),
            AnimatedValue::constant(0.0),
            AnimatedValue::constant(0.0),
        ],
    ];
    for group in &mut groups {
        for value in group {
            *value = if flags & not_exist_mask != 0 {
                reader.u32()?;
                AnimatedValue::Absent
            } else if flags & constant_mask != 0 {
                AnimatedValue::constant(reader.f32()?)
            } else {
                let curve = required_bch_pointer(bch, &mut reader)?;
                AnimatedValue::Curve(parse_bch_curve(bch, curve)?)
            };
            not_exist_mask <<= 1;
            constant_mask <<= 1;
        }
        constant_mask <<= 1;
    }
    Ok(AnimationTrackData::Transform {
        scale: Box::new([
            AnimatedValue::constant(1.0),
            AnimatedValue::constant(1.0),
            AnimatedValue::constant(1.0),
        ]),
        rotation: Box::new(groups[0].clone()),
        translation: Box::new(groups[1].clone()),
    })
}

fn parse_bch_quaternion_transform(
    bch: &Bch<'_>,
    reader: &mut Reader<'_>,
    flags: u32,
) -> Result<AnimationTrackData> {
    let scale_offset = read_bch_pointer(bch, reader)?;
    let rotation_offset = read_bch_pointer(bch, reader)?;
    let translation_offset = read_bch_pointer(bch, reader)?;
    let (scale, scale_start) = parse_bch_vector_frames::<3>(bch, scale_offset, flags, 0x20, 4)?;
    let (rotation, rotation_start) =
        parse_bch_vector_frames::<4>(bch, rotation_offset, flags, 0x10, 2)?;
    let (translation, translation_start) =
        parse_bch_vector_frames::<3>(bch, translation_offset, flags, 8, 1)?;
    Ok(AnimationTrackData::QuaternionTransform {
        scale,
        rotation,
        translation,
        start_frame: scale_start.max(rotation_start).max(translation_start),
    })
}

fn parse_bch_vector_frames<const N: usize>(
    bch: &Bch<'_>,
    offset: Option<usize>,
    flags: u32,
    missing_mask: u32,
    constant_mask: u32,
) -> Result<(Vec<[f32; N]>, f32)> {
    if flags & missing_mask != 0 {
        return Ok((Vec::new(), 0.0));
    }
    let offset = offset.ok_or_else(|| ParseError::new(0, ParseErrorKind::InvalidOffset))?;
    let mut reader = Reader::new(bch.data, offset);
    if flags & constant_mask != 0 {
        let mut value = [0.0; N];
        for component in &mut value {
            *component = reader.f32()?;
        }
        return Ok((vec![value], 0.0));
    }
    let start = reader.f32()?;
    reader.f32()?;
    reader.u32()?;
    let values_offset = required_bch_pointer(bch, &mut reader)?;
    let count = reader.u32()? as usize;
    let mut values_reader = Reader::new(bch.data, values_offset);
    let mut values = Vec::with_capacity(count);
    for _ in 0..count {
        let mut value = [0.0; N];
        for component in &mut value {
            *component = values_reader.f32()?;
        }
        values.push(value);
    }
    Ok((values, start))
}

fn parse_bch_material_animation_track(
    bch: &Bch<'_>,
    offset: usize,
    type_flags: u32,
    flags: u32,
    segment_type: u32,
) -> Result<AnimationTrackData> {
    let component_count = match segment_type {
        5 => 4,
        2 => 2,
        0 | 6 => 1,
        _ => return Ok(AnimationTrackData::Unsupported { segment_type }),
    };
    let values = match component_count {
        1 => parse_bch_animated_values::<1>(bch, offset, flags)?.into(),
        2 => parse_bch_animated_values::<2>(bch, offset, flags)?.into(),
        4 => parse_bch_animated_values::<4>(bch, offset, flags)?.into(),
        _ => unreachable!("validated component count"),
    };
    Ok(AnimationTrackData::Material {
        target: bch_material_target(type_flags as u8),
        values,
    })
}

fn parse_bch_animated_values<const N: usize>(
    bch: &Bch<'_>,
    offset: usize,
    flags: u32,
) -> Result<[AnimatedValue; N]> {
    let mut values = std::array::from_fn(|_| AnimatedValue::constant(0.0));
    for (component, value) in values.iter_mut().enumerate() {
        if flags & (0x100 << component) != 0 {
            continue;
        }
        let mut field = Reader::new(bch.data, offset + 0xc + component * 4);
        *value = if flags & (1 << component) != 0 {
            AnimatedValue::constant(field.f32()?)
        } else {
            let curve = required_bch_pointer(bch, &mut field)?;
            AnimatedValue::Curve(parse_bch_curve(bch, curve)?)
        };
    }
    Ok(values)
}

fn bch_material_target(value: u8) -> MaterialAnimationTarget {
    match value {
        1..=6 => MaterialAnimationTarget::Constant(value - 1),
        7 => MaterialAnimationTarget::Emission,
        8 => MaterialAnimationTarget::Ambient,
        9 => MaterialAnimationTarget::Diffuse,
        0xa => MaterialAnimationTarget::Specular0,
        0xb => MaterialAnimationTarget::Specular1,
        0xc => MaterialAnimationTarget::BorderColor(0),
        0xd => MaterialAnimationTarget::TextureIndex(0),
        0xe => MaterialAnimationTarget::BorderColor(1),
        0xf => MaterialAnimationTarget::TextureIndex(1),
        0x10 => MaterialAnimationTarget::BorderColor(2),
        0x11 => MaterialAnimationTarget::TextureIndex(2),
        0x12 => MaterialAnimationTarget::BlendColor,
        0x13 => MaterialAnimationTarget::TextureScale(0),
        0x14 => MaterialAnimationTarget::TextureRotation(0),
        0x15 => MaterialAnimationTarget::TextureTranslation(0),
        0x16 => MaterialAnimationTarget::TextureScale(1),
        0x17 => MaterialAnimationTarget::TextureRotation(1),
        0x18 => MaterialAnimationTarget::TextureTranslation(1),
        0x19 => MaterialAnimationTarget::TextureScale(2),
        0x1a => MaterialAnimationTarget::TextureRotation(2),
        0x1b => MaterialAnimationTarget::TextureTranslation(2),
        other => MaterialAnimationTarget::Unknown(other),
    }
}

fn parse_bch_visibility_track(
    bch: &Bch<'_>,
    reader: &mut Reader<'_>,
) -> Result<AnimationTrackData> {
    let default_value = reader.u32()? >> 24 & 1 != 0;
    reader.u32()?;
    let values_offset = required_bch_pointer(bch, reader)?;
    let count = reader.u32()? as usize;
    let bytes = slice(bch.data, values_offset, count.div_ceil(8))?;
    let values = (0..count)
        .map(|frame| bytes[frame / 8] & (1 << (frame & 7)) != 0)
        .collect();
    Ok(AnimationTrackData::Visibility {
        default_value,
        values,
    })
}

fn parse_bch_curve(bch: &Bch<'_>, offset: usize) -> Result<KeyFrameCurve> {
    let mut reader = Reader::new(bch.data, offset);
    let start_frame = reader.f32()?;
    let end_frame = reader.f32()?;
    let frame_flags = reader.u32()?;
    let segment_flags = reader.u32()?;
    let interpolation = match segment_flags & 0xf {
        0 => Interpolation::Step,
        1 => Interpolation::Linear,
        2 => Interpolation::Hermite,
        _ => Interpolation::Linear,
    };
    let quantization = (segment_flags >> 8) & 0xff;
    let count = (segment_flags >> 16) as usize;
    let value_scale = reader.f32()?;
    let value_offset = reader.f32()?;
    let frame_scale = reader.f32()?;
    let frame_offset = reader.f32()?;
    let data_offset = required_bch_pointer(bch, &mut reader)?;
    let mut keys_reader = Reader::new(bch.data, data_offset);
    let keys = parse_quantized_keys(
        &mut keys_reader,
        count,
        quantization,
        value_scale,
        value_offset,
        frame_scale,
        frame_offset,
    )?;
    Ok(KeyFrameCurve {
        start_frame,
        end_frame,
        interpolation,
        pre_repeat: RepeatMode::from((frame_flags & 0xf) as u8),
        post_repeat: RepeatMode::from(((frame_flags >> 8) & 0xf) as u8),
        keys,
    })
}

pub fn parse_bch(data: &[u8]) -> Result<Bch<'_>> {
    let mut reader = Reader::new(data, 0);
    if reader.bytes(4)? != b"BCH\0" {
        return Err(ParseError::new(
            0,
            ParseErrorKind::InvalidMagic { expected: "BCH" },
        ));
    }
    let backward_compatibility = reader.u8()?;
    let forward_compatibility = reader.u8()?;
    let version = reader.u16()?;
    let main_header_offset = reader.u32()?;
    let string_table_offset = reader.u32()?;
    let gpu_commands_offset = reader.u32()?;
    let data_offset = reader.u32()?;
    let extended_data_offset = (backward_compatibility > 0x20)
        .then(|| reader.u32())
        .transpose()?;
    let relocation_table_offset = reader.u32()?;
    let main_header_length = reader.u32()?;
    let string_table_length = reader.u32()?;
    let gpu_commands_length = reader.u32()?;
    let data_length = reader.u32()?;
    let extended_data_length = (backward_compatibility > 0x20)
        .then(|| reader.u32())
        .transpose()?;
    let relocation_table_length = reader.u32()?;
    let uninitialized_data_length = reader.u32()?;
    let uninitialized_description_length = reader.u32()?;
    let (flags, address_count) = if backward_compatibility > 7 {
        (Some(reader.u16()?), Some(reader.u16()?))
    } else {
        (None, None)
    };

    let header = BchHeader {
        backward_compatibility,
        forward_compatibility,
        version,
        main_header_offset,
        string_table_offset,
        gpu_commands_offset,
        data_offset,
        extended_data_offset,
        relocation_table_offset,
        main_header_length,
        string_table_length,
        gpu_commands_length,
        data_length,
        extended_data_length,
        relocation_table_length,
        uninitialized_data_length,
        uninitialized_description_length,
        flags,
        address_count,
    };
    validate_sections(data.len(), &header)?;

    reader.seek(relocation_table_offset as usize)?;
    let relocation_count = relocation_table_length / 4;
    let relocations = (0..relocation_count)
        .map(|index| {
            let value = reader.u32()?;
            let target_offset = value & 0x01FF_FFFF;
            let flag = (value >> 25) as u8;
            let (field_offset, base_offset) = relocation_location(&header, target_offset, flag);
            Ok(BchRelocation {
                table_offset: relocation_table_offset + index * 4,
                target_offset,
                flag,
                field_offset,
                base_offset,
            })
        })
        .collect::<Result<Vec<_>>>()?;

    reader.seek(main_header_offset as usize)?;
    let mut groups = Vec::with_capacity(BchResourceKind::ALL.len());
    for kind in BchResourceKind::ALL {
        let pointer_field = reader.position();
        let raw_pointer = reader.u32()?;
        let pointer_table_offset =
            resolve_raw_pointer(data.len(), raw_pointer, pointer_field, &relocations)? as u32;
        let entry_count = reader.u32()?;
        let name_field = reader.position();
        let raw_name = reader.u32()?;
        let name_tree_offset =
            resolve_raw_pointer(data.len(), raw_name, name_field, &relocations)? as u32;
        groups.push(BchResourceGroup {
            kind,
            pointer_table_offset,
            entry_count,
            name_tree_offset,
        });
    }

    Ok(Bch {
        data,
        header,
        content: BchContent { groups },
        relocations,
    })
}

fn relocation_location(header: &BchHeader, target: u32, flag: u8) -> (u32, u32) {
    match flag {
        0 => (
            header.main_header_offset + target * 4,
            header.main_header_offset,
        ),
        1 => (
            header.main_header_offset + target,
            header.string_table_offset,
        ),
        2 => (
            header.main_header_offset + target * 4,
            header.gpu_commands_offset,
        ),
        7 | 0xc => (header.main_header_offset + target * 4, header.data_offset),
        other => {
            let base = if header.backward_compatibility > 0x20 && matches!(other, 0x2b..=0x2d) {
                header.extended_data_offset.unwrap_or(header.data_offset)
            } else {
                header.data_offset
            };
            (header.gpu_commands_offset + target * 4, base)
        }
    }
}

fn resolve_raw_pointer(
    data_length: usize,
    raw: u32,
    field_offset: usize,
    relocations: &[BchRelocation],
) -> Result<usize> {
    if raw == 0 {
        return Ok(0);
    }
    let value = relocations
        .iter()
        .find(|relocation| relocation.field_offset as usize == field_offset)
        .map_or(u64::from(raw), |relocation| {
            u64::from(raw) + u64::from(relocation.base_offset)
        });
    usize::try_from(value)
        .ok()
        .filter(|offset| *offset < data_length)
        .ok_or_else(|| ParseError::new(field_offset, ParseErrorKind::InvalidOffset))
}

fn validate_sections(data_length: usize, header: &BchHeader) -> Result<()> {
    let sections = [
        (header.main_header_offset, header.main_header_length),
        (header.string_table_offset, header.string_table_length),
        (header.gpu_commands_offset, header.gpu_commands_length),
        (header.data_offset, header.data_length),
        (
            header.relocation_table_offset,
            header.relocation_table_length,
        ),
    ];
    for (offset, length) in sections {
        let end = (offset as usize)
            .checked_add(length as usize)
            .ok_or_else(|| ParseError::new(offset as usize, ParseErrorKind::InvalidOffset))?;
        if end > data_length {
            return Err(ParseError::new(
                offset as usize,
                ParseErrorKind::UnexpectedEof {
                    needed: length as usize,
                },
            ));
        }
    }
    if let (Some(offset), Some(length)) = (header.extended_data_offset, header.extended_data_length)
    {
        let end = (offset as usize)
            .checked_add(length as usize)
            .ok_or_else(|| ParseError::new(offset as usize, ParseErrorKind::InvalidOffset))?;
        if end > data_length {
            return Err(ParseError::new(
                offset as usize,
                ParseErrorKind::UnexpectedEof {
                    needed: length as usize,
                },
            ));
        }
    }
    Ok(())
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn parses_empty_bch_content_table() {
        let main_offset = 0x40_u32;
        let main_length = 15 * 12;
        let string_offset = main_offset + main_length;
        let gpu_offset = string_offset + 4;
        let data_offset = gpu_offset + 8;
        let relocation_offset = data_offset + 16;
        let mut bytes = vec![0; relocation_offset as usize];
        bytes[0..4].copy_from_slice(b"BCH\0");
        bytes[6..8].copy_from_slice(&1_u16.to_le_bytes());
        let header = [
            main_offset,
            string_offset,
            gpu_offset,
            data_offset,
            relocation_offset,
            main_length,
            4,
            8,
            16,
            0,
            0,
            0,
        ];
        for (index, value) in header.into_iter().enumerate() {
            let offset = 8 + index * 4;
            bytes[offset..offset + 4].copy_from_slice(&value.to_le_bytes());
        }
        let bch = parse_bch(&bytes).unwrap();
        assert_eq!(bch.content.groups.len(), 15);
        assert!(
            bch.content
                .groups
                .iter()
                .all(|group| group.entry_count == 0)
        );
    }

    #[test]
    fn computes_versioned_relocation_bases() {
        let header = BchHeader {
            backward_compatibility: 0x21,
            forward_compatibility: 0,
            version: 0,
            main_header_offset: 0x40,
            string_table_offset: 0x100,
            gpu_commands_offset: 0x200,
            data_offset: 0x300,
            extended_data_offset: Some(0x400),
            relocation_table_offset: 0x500,
            main_header_length: 0,
            string_table_length: 0,
            gpu_commands_length: 0,
            data_length: 0,
            extended_data_length: Some(0),
            relocation_table_length: 0,
            uninitialized_data_length: 0,
            uninitialized_description_length: 0,
            flags: None,
            address_count: None,
        };
        assert_eq!(relocation_location(&header, 2, 0), (0x48, 0x40));
        assert_eq!(relocation_location(&header, 2, 1), (0x42, 0x100));
        assert_eq!(relocation_location(&header, 2, 0x2b), (0x208, 0x400));
    }

    #[test]
    fn parses_bch_camera_body_and_flags() {
        let mut bytes = vec![0; 512];
        let object = 32;
        put_u32(&mut bytes, object, 460);
        for (index, value) in [1.0, 1.0, 1.0].into_iter().enumerate() {
            put_f32(&mut bytes, object + 4 + index * 4, value);
        }
        let flags = 1 | (1 << 8) | 0x1_0000 | 0x2_0000 | 0x4_0000;
        put_u32(&mut bytes, object + 40, flags);
        put_f32(&mut bytes, object + 44, 1.0);
        put_u32(&mut bytes, object + 48, 240);
        put_u32(&mut bytes, object + 52, 280);
        put_u32(&mut bytes, object + 56, 0);
        for (index, value) in [2.0, 3.0, 4.0, 0.0, 1.0, 0.0].into_iter().enumerate() {
            put_f32(&mut bytes, 240 + index * 4, value);
        }
        for (index, value) in [0.1, 100.0, 5.0 / 3.0, 20.0].into_iter().enumerate() {
            put_f32(&mut bytes, 280 + index * 4, value);
        }
        bytes[460..467].copy_from_slice(b"camera\0");

        let bch = synthetic_bch(&bytes);
        let camera = parse_bch_camera(&bch, object).unwrap();
        assert_eq!(camera.name, "camera");
        assert_eq!(camera.view_type, BchCameraViewType::LookAt);
        assert_eq!(camera.projection_type, BchCameraProjectionType::Orthogonal);
        assert!(camera.inherit_target_rotation);
        assert!(camera.inherit_target_translation);
        assert!(camera.inherit_up_rotation);
        assert!(matches!(
            camera.view,
            Some(BchCameraView::LookAt {
                target: [2.0, 3.0, 4.0],
                ..
            })
        ));
    }

    #[test]
    fn parses_bch_scene_reference_lists() {
        let mut bytes = vec![0; 512];
        let object = 32;
        put_u32(&mut bytes, object, 440);
        put_u32(&mut bytes, object + 4, 160);
        put_u32(&mut bytes, object + 8, 1);
        put_u32(&mut bytes, object + 12, 176);
        put_u32(&mut bytes, object + 16, 1);
        put_u32(&mut bytes, object + 20, 208);
        put_u32(&mut bytes, object + 24, 1);
        put_u32(&mut bytes, object + 28, 0);
        for (offset, slot, name_offset) in [(160, 2, 448), (208, 1, 464)] {
            put_u32(&mut bytes, offset, slot);
            put_u32(&mut bytes, offset + 4, name_offset);
        }
        put_u32(&mut bytes, 176, 4);
        put_u32(&mut bytes, 180, 224);
        put_u32(&mut bytes, 184, 1);
        put_u32(&mut bytes, 224, 456);
        bytes[440..446].copy_from_slice(b"scene\0");
        bytes[448..452].copy_from_slice(b"cam\0");
        bytes[456..462].copy_from_slice(b"light\0");
        bytes[464..468].copy_from_slice(b"fog\0");

        let bch = synthetic_bch(&bytes);
        let scene = parse_bch_scene(&bch, object).unwrap();
        assert_eq!(scene.name, "scene");
        assert_eq!(scene.cameras[0].slot_index, 2);
        assert_eq!(scene.light_sets[0].slot_index, 4);
        assert_eq!(scene.light_sets[0].light_names[0], "light");
        assert_eq!(scene.fogs[0].name, "fog");
    }

    #[test]
    fn parses_bch_fog_color_animation_body() {
        let mut bytes = vec![0; 256];
        let track = 32;
        put_u32(&mut bytes, track, 200);
        put_u32(&mut bytes, track + 4, 5 << 16);
        put_u32(&mut bytes, track + 8, 0xf);
        for (index, value) in [0.1, 0.2, 0.3, 0.4].into_iter().enumerate() {
            put_f32(&mut bytes, track + 12 + index * 4, value);
        }
        bytes[200..204].copy_from_slice(b"fog\0");
        let bch = synthetic_bch(&bytes);
        let track = parse_bch_animation_track(&bch, BchResourceKind::FogAnimations, track).unwrap();
        let AnimationTrackData::Color { values, exists } = track.data else {
            panic!("expected a fog color track");
        };
        assert_eq!(exists, [true; 4]);
        assert_eq!(values[1], AnimatedValue::Constant(0.2));
    }

    #[test]
    fn parses_bch_camera_and_light_animation_bodies() {
        let mut bytes = vec![0; 320];
        let camera_track = 32;
        put_u32(&mut bytes, camera_track, 256);
        put_u32(&mut bytes, camera_track + 4, 0x0a);
        put_u32(&mut bytes, camera_track + 8, 1);
        put_f32(&mut bytes, camera_track + 12, 2.5);
        bytes[256..260].copy_from_slice(b"cam\0");

        let light_track = 96;
        put_u32(&mut bytes, light_track, 272);
        put_u32(&mut bytes, light_track + 4, 0x1e | (5 << 16));
        put_u32(&mut bytes, light_track + 8, 0xf);
        for (index, value) in [0.1, 0.2, 0.3, 0.4].into_iter().enumerate() {
            put_f32(&mut bytes, light_track + 12 + index * 4, value);
        }
        bytes[272..278].copy_from_slice(b"light\0");

        let bch = synthetic_bch(&bytes);
        let camera =
            parse_bch_animation_track(&bch, BchResourceKind::CameraAnimations, camera_track)
                .unwrap();
        let AnimationTrackData::Camera { target, values } = camera.data else {
            panic!("expected a camera animation track");
        };
        assert_eq!(target, CameraAnimationTarget::Near);
        assert_eq!(values, [AnimatedValue::Constant(2.5)]);

        let light =
            parse_bch_animation_track(&bch, BchResourceKind::LightAnimations, light_track).unwrap();
        let AnimationTrackData::Light { target, values } = light.data else {
            panic!("expected a light animation track");
        };
        assert_eq!(target, LightAnimationTarget::Diffuse);
        assert_eq!(values[2], AnimatedValue::Constant(0.3));
    }

    fn synthetic_bch(data: &[u8]) -> Bch<'_> {
        Bch {
            data,
            header: BchHeader {
                backward_compatibility: 0,
                forward_compatibility: 0,
                version: 0,
                main_header_offset: 0,
                string_table_offset: 0,
                gpu_commands_offset: 0,
                data_offset: 0,
                extended_data_offset: None,
                relocation_table_offset: 0,
                main_header_length: 0,
                string_table_length: 0,
                gpu_commands_length: 0,
                data_length: 0,
                extended_data_length: None,
                relocation_table_length: 0,
                uninitialized_data_length: 0,
                uninitialized_description_length: 0,
                flags: None,
                address_count: None,
            },
            content: BchContent { groups: Vec::new() },
            relocations: Vec::new(),
        }
    }

    fn put_u32(bytes: &mut [u8], offset: usize, value: u32) {
        bytes[offset..offset + 4].copy_from_slice(&value.to_le_bytes());
    }

    fn put_f32(bytes: &mut [u8], offset: usize, value: f32) {
        bytes[offset..offset + 4].copy_from_slice(&value.to_le_bytes());
    }
}
