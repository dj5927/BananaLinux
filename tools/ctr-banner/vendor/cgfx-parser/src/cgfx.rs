use crate::{
    AnimatedValue, AnimationTrackData, CameraAnimationTarget, Interpolation, KeyFrame,
    KeyFrameCurve, LightAnimationTarget, MaterialAnimationTarget, ParseError, ParseErrorKind,
    ParsedAnimationTrack, PicaCommandStream, PicaMaterialState, RepeatMode, Result,
    reader::{Reader, c_string, slice},
};

pub const CGFX_BOM: u16 = 0xFEFF;

#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub struct CgfxHeader {
    pub byte_order_mark: u16,
    pub header_length: u16,
    pub revision: u32,
    pub file_length: u32,
    pub section_count: u32,
}

#[derive(Debug)]
pub struct Cgfx<'a> {
    data: &'a [u8],
    pub header: CgfxHeader,
    pub sections: Vec<CgfxSection<'a>>,
    pub data_section: DataSection<'a>,
}

impl<'a> Cgfx<'a> {
    pub const fn bytes(&self) -> &'a [u8] {
        self.data
    }

    pub fn dictionary(&self, kind: ResourceKind) -> &ResourceDictionary<'a> {
        &self.data_section.dictionaries[kind.index()]
    }

    pub fn textures(&self) -> Result<Vec<CgfxTexture<'a>>> {
        self.dictionary(ResourceKind::Textures)
            .entries
            .iter()
            .map(|entry| parse_texture(self.data, entry.data_offset))
            .collect()
    }

    pub fn models(&self) -> Result<Vec<CgfxModel<'a>>> {
        self.dictionary(ResourceKind::Models)
            .entries
            .iter()
            .map(|entry| parse_model(self.data, entry.data_offset))
            .collect()
    }

    pub fn animations(&self) -> Result<Vec<CgfxAnimation<'a>>> {
        ResourceKind::ANIMATION_KINDS
            .iter()
            .flat_map(|kind| {
                self.dictionary(*kind)
                    .entries
                    .iter()
                    .map(move |entry| (*kind, entry))
            })
            .map(|(kind, entry)| parse_animation(self.data, kind, entry.data_offset))
            .collect()
    }

    pub fn lookup_tables(&self) -> Result<Vec<CgfxLookupTable<'a>>> {
        self.dictionary(ResourceKind::LookupTables)
            .entries
            .iter()
            .map(|entry| parse_cgfx_lookup_table(self.data, entry.data_offset))
            .collect()
    }

    pub fn cameras(&self) -> Result<Vec<CgfxCamera<'a>>> {
        self.dictionary(ResourceKind::Cameras)
            .entries
            .iter()
            .map(|entry| parse_cgfx_camera(self.data, entry.data_offset))
            .collect()
    }

    pub fn lights(&self) -> Result<Vec<CgfxLight<'a>>> {
        self.dictionary(ResourceKind::Lights)
            .entries
            .iter()
            .map(|entry| parse_cgfx_light(self.data, entry.data_offset))
            .collect()
    }

    pub fn fogs(&self) -> Result<Vec<CgfxFog<'a>>> {
        self.dictionary(ResourceKind::Fogs)
            .entries
            .iter()
            .map(|entry| parse_cgfx_fog(self.data, entry.data_offset))
            .collect()
    }

    pub fn scenes(&self) -> Result<Vec<CgfxScene<'a>>> {
        self.dictionary(ResourceKind::Scenes)
            .entries
            .iter()
            .map(|entry| parse_cgfx_scene(self.data, entry.data_offset))
            .collect()
    }

    /// Returns emitter roots with their complete on-disk bodies preserved.
    ///
    /// Nintendo did not publish the particle payload schema and known CGFX
    /// producers use revision-specific bodies. The body is therefore bounded by
    /// the next top-level resource rather than guessed into unstable fields.
    pub fn emitters(&self) -> Result<Vec<CgfxEmitter<'a>>> {
        let section_end = self
            .data_section
            .offset
            .checked_add(self.data_section.length as usize)
            .ok_or_else(|| {
                ParseError::new(self.data_section.offset, ParseErrorKind::InvalidOffset)
            })?
            .min(self.data.len());
        let mut resource_offsets = self
            .data_section
            .dictionaries
            .iter()
            .flat_map(|dictionary| dictionary.entries.iter())
            .map(|entry| entry.data_offset)
            .filter(|offset| *offset < section_end)
            .collect::<Vec<_>>();
        resource_offsets.sort_unstable();
        resource_offsets.dedup();
        self.dictionary(ResourceKind::Emitters)
            .entries
            .iter()
            .map(|entry| {
                let end = resource_offsets
                    .iter()
                    .copied()
                    .find(|offset| *offset > entry.data_offset)
                    .unwrap_or(section_end);
                Ok(CgfxEmitter {
                    offset: entry.data_offset,
                    name: entry.name.unwrap_or("<unnamed>"),
                    body: slice(
                        self.data,
                        entry.data_offset,
                        end.saturating_sub(entry.data_offset),
                    )?,
                })
            })
            .collect()
    }
}

#[derive(Debug)]
pub struct CgfxSection<'a> {
    pub magic: [u8; 4],
    pub offset: usize,
    pub length: u32,
    pub bytes: &'a [u8],
}

#[derive(Debug)]
pub struct DataSection<'a> {
    pub offset: usize,
    pub length: u32,
    pub dictionaries: Vec<ResourceDictionary<'a>>,
}

#[derive(Debug, Clone, Copy, PartialEq, Eq, Hash)]
pub enum ResourceKind {
    Models,
    Textures,
    LookupTables,
    Materials,
    Shaders,
    Cameras,
    Lights,
    Fogs,
    Scenes,
    SkeletalAnimations,
    MaterialAnimations,
    VisibilityAnimations,
    CameraAnimations,
    LightAnimations,
    FogAnimations,
    Emitters,
}

impl ResourceKind {
    /// Logical resource order. Revision 4 files serialize the first 14 entries and
    /// `Emitters`; revision 5 added `FogAnimations` immediately before `Emitters`.
    pub const ALL: [Self; 16] = [
        Self::Models,
        Self::Textures,
        Self::LookupTables,
        Self::Materials,
        Self::Shaders,
        Self::Cameras,
        Self::Lights,
        Self::Fogs,
        Self::Scenes,
        Self::SkeletalAnimations,
        Self::MaterialAnimations,
        Self::VisibilityAnimations,
        Self::CameraAnimations,
        Self::LightAnimations,
        Self::FogAnimations,
        Self::Emitters,
    ];

    pub const ANIMATION_KINDS: [Self; 6] = [
        Self::SkeletalAnimations,
        Self::MaterialAnimations,
        Self::VisibilityAnimations,
        Self::CameraAnimations,
        Self::LightAnimations,
        Self::FogAnimations,
    ];

    pub const fn index(self) -> usize {
        match self {
            Self::Models => 0,
            Self::Textures => 1,
            Self::LookupTables => 2,
            Self::Materials => 3,
            Self::Shaders => 4,
            Self::Cameras => 5,
            Self::Lights => 6,
            Self::Fogs => 7,
            Self::Scenes => 8,
            Self::SkeletalAnimations => 9,
            Self::MaterialAnimations => 10,
            Self::VisibilityAnimations => 11,
            Self::CameraAnimations => 12,
            Self::LightAnimations => 13,
            Self::FogAnimations => 14,
            Self::Emitters => 15,
        }
    }
}

#[derive(Debug, Clone)]
pub struct ResourceDictionary<'a> {
    pub kind: ResourceKind,
    pub declared_count: u32,
    pub offset: Option<usize>,
    pub length: u32,
    pub root: Option<DictionaryNode<'a>>,
    pub entries: Vec<DictionaryNode<'a>>,
}

impl ResourceDictionary<'_> {
    fn empty(kind: ResourceKind, declared_count: u32, offset: Option<usize>) -> Self {
        Self {
            kind,
            declared_count,
            offset,
            length: 0,
            root: None,
            entries: Vec::new(),
        }
    }
}

#[derive(Debug, Clone)]
pub struct DictionaryNode<'a> {
    pub reference_bit: i32,
    pub left_index: u16,
    pub right_index: u16,
    pub name_offset: Option<usize>,
    pub data_offset: usize,
    pub name: Option<&'a str>,
}

#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub enum TextureFormat {
    Rgba8,
    Rgb8,
    Rgba5551,
    Rgb565,
    Rgba4,
    La8,
    Hilo8,
    L8,
    A8,
    La4,
    L4,
    A4,
    Etc1,
    Etc1A4,
    Unknown(u32),
}

impl From<u32> for TextureFormat {
    fn from(value: u32) -> Self {
        match value {
            0 => Self::Rgba8,
            1 => Self::Rgb8,
            2 => Self::Rgba5551,
            3 => Self::Rgb565,
            4 => Self::Rgba4,
            5 => Self::La8,
            6 => Self::Hilo8,
            7 => Self::L8,
            8 => Self::A8,
            9 => Self::La4,
            10 => Self::L4,
            11 => Self::A4,
            12 => Self::Etc1,
            13 => Self::Etc1A4,
            other => Self::Unknown(other),
        }
    }
}

#[derive(Debug)]
pub struct CgfxTexture<'a> {
    pub offset: usize,
    pub object_type: u32,
    pub revision: u32,
    pub name: &'a str,
    pub user_data_count: u32,
    pub user_data_offset: Option<usize>,
    pub width: u32,
    pub height: u32,
    pub open_gl_format: u32,
    pub open_gl_type: u32,
    pub mip_levels: u32,
    pub texture_object: u32,
    pub location_flags: u32,
    pub format: TextureFormat,
    pub data_offset: usize,
    pub data: &'a [u8],
    pub dynamic_allocator: u32,
    pub bits_per_pixel: u32,
    pub location_address: u32,
    pub memory_address: u32,
    /// The six images of a cube texture in the order stored by CGFX.
    ///
    /// Ordinary image textures expose their sole image through the legacy
    /// fields above and leave this as `None`. For cube textures those fields
    /// mirror face zero so consumers that only support 2D textures can still
    /// inspect a valid image.
    pub cube_faces: Option<[CgfxTextureImage<'a>; 6]>,
}

#[derive(Debug, Clone, Copy)]
pub struct CgfxTextureImage<'a> {
    pub offset: usize,
    pub width: u32,
    pub height: u32,
    pub data_offset: usize,
    pub data: &'a [u8],
    pub dynamic_allocator: u32,
    pub bits_per_pixel: u32,
    pub location_address: u32,
    pub memory_address: u32,
}

#[derive(Debug)]
pub struct CgfxLookupTable<'a> {
    pub offset: usize,
    pub flags: u32,
    pub revision: u32,
    pub name: &'a str,
    pub samplers: Vec<CgfxLookupTableSampler<'a>>,
}

#[derive(Debug)]
pub struct CgfxLookupTableSampler<'a> {
    pub offset: usize,
    pub flags: u32,
    pub name: &'a str,
    pub is_absolute: bool,
    pub commands: PicaCommandStream,
}

#[derive(Debug)]
pub struct CgfxAnimation<'a> {
    pub kind: ResourceKind,
    pub offset: usize,
    pub revision: u32,
    pub name: &'a str,
    pub target_group: &'a str,
    pub loop_mode: u32,
    pub frame_count: f32,
    pub members: ResourceDictionary<'a>,
    pub tracks: Vec<ParsedAnimationTrack<'a>>,
    pub user_data_count: u32,
    pub user_data_offset: Option<usize>,
}

/// A revision-faithful emitter root.
///
/// Particle emitter bodies have no stable public field schema. Keeping the
/// bounded root bytes makes them available to downstream decoders without
/// discarding or inventing representation.
#[derive(Debug, Clone, Copy)]
pub struct CgfxEmitter<'a> {
    pub offset: usize,
    pub name: &'a str,
    pub body: &'a [u8],
}

#[derive(Debug)]
pub struct CgfxNodeTransform<'a> {
    pub offset: usize,
    pub object_type: u32,
    pub magic: [u8; 4],
    pub revision: u32,
    pub name: &'a str,
    pub user_data_count: u32,
    pub user_data_offset: Option<usize>,
    pub branch_visibility_flags: u32,
    pub branch_visible: bool,
    pub child_count: u32,
    pub child_table_offset: Option<usize>,
    pub animation_groups: ResourceDictionary<'a>,
    pub scale: [f32; 3],
    pub rotation: [f32; 3],
    pub translation: [f32; 3],
    pub local_matrix: [[f32; 4]; 3],
    pub world_matrix: [[f32; 4]; 3],
}

#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub enum CgfxCameraViewType {
    Aim,
    LookAt,
    Rotate,
    Unknown(u32),
}

impl From<u32> for CgfxCameraViewType {
    fn from(value: u32) -> Self {
        match value {
            0 => Self::Aim,
            1 => Self::LookAt,
            2 => Self::Rotate,
            other => Self::Unknown(other),
        }
    }
}

#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub enum CgfxCameraProjectionType {
    Perspective,
    Frustum,
    Orthogonal,
    Unknown(u32),
}

impl From<u32> for CgfxCameraProjectionType {
    fn from(value: u32) -> Self {
        match value {
            0 => Self::Perspective,
            1 => Self::Frustum,
            2 => Self::Orthogonal,
            other => Self::Unknown(other),
        }
    }
}

#[derive(Debug, Clone, Copy)]
pub enum CgfxCameraView {
    Aim {
        type_tag: u32,
        flags: u32,
        target: [f32; 3],
        twist: f32,
    },
    LookAt {
        type_tag: u32,
        flags: u32,
        target: [f32; 3],
        up: [f32; 3],
    },
    Rotate {
        type_tag: u32,
        inherit_rotation: bool,
        rotation: [f32; 3],
    },
    Unknown {
        type_tag: u32,
        offset: usize,
    },
}

#[derive(Debug, Clone, Copy)]
pub enum CgfxCameraProjection {
    Perspective {
        type_tag: u32,
        near: f32,
        far: f32,
        aspect_ratio: f32,
        vertical_fov: f32,
    },
    Frustum {
        type_tag: u32,
        near: f32,
        far: f32,
        aspect_ratio: f32,
        height: f32,
        center: [f32; 2],
    },
    Orthogonal {
        type_tag: u32,
        near: f32,
        far: f32,
        aspect_ratio: f32,
        height: f32,
        center: [f32; 2],
    },
    Unknown {
        type_tag: u32,
        offset: usize,
    },
}

#[derive(Debug)]
pub struct CgfxCamera<'a> {
    pub node: CgfxNodeTransform<'a>,
    pub view_type: CgfxCameraViewType,
    pub projection_type: CgfxCameraProjectionType,
    pub view_offset: Option<usize>,
    pub projection_offset: Option<usize>,
    pub view: Option<CgfxCameraView>,
    pub projection: Option<CgfxCameraProjection>,
    pub w_scale: f32,
}

#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub enum CgfxLightType {
    Directional,
    Point,
    Spot,
    Unknown(u32),
}

impl From<u32> for CgfxLightType {
    fn from(value: u32) -> Self {
        match value {
            0 => Self::Directional,
            1 => Self::Point,
            2 => Self::Spot,
            other => Self::Unknown(other),
        }
    }
}

#[derive(Debug)]
pub struct CgfxLutReference<'a> {
    pub offset: usize,
    pub type_tag: u32,
    pub sampler_name: Option<&'a str>,
    pub table_name: Option<&'a str>,
    pub target_offset: Option<usize>,
}

#[derive(Debug)]
pub struct CgfxFragmentLightLut<'a> {
    pub offset: usize,
    pub input: u32,
    pub scale: u32,
    pub sampler_offset: Option<usize>,
    pub sampler: Option<CgfxLutReference<'a>>,
}

#[derive(Debug)]
pub struct CgfxFragmentLightBody<'a> {
    pub light_type: CgfxLightType,
    pub ambient_float: [f32; 4],
    pub diffuse_float: [f32; 4],
    pub specular0_float: [f32; 4],
    pub specular1_float: [f32; 4],
    pub ambient: [u8; 4],
    pub diffuse: [u8; 4],
    pub specular0: [u8; 4],
    pub specular1: [u8; 4],
    pub direction: [f32; 3],
    pub distance_sampler_offset: Option<usize>,
    pub distance_sampler: Option<CgfxLutReference<'a>>,
    pub angle_sampler_offset: Option<usize>,
    pub angle_sampler: Option<CgfxFragmentLightLut<'a>>,
    pub attenuation_start: f32,
    pub attenuation_end: f32,
    pub inverse_attenuation_scale_f20: u32,
    pub attenuation_bias_f20: u32,
    pub dirty: bool,
    pub flags: u32,
}

#[derive(Debug)]
pub enum CgfxLightBody<'a> {
    Fragment(Box<CgfxFragmentLightBody<'a>>),
    Hemisphere {
        ground_color: [f32; 4],
        sky_color: [f32; 4],
        direction: [f32; 3],
        lerp_factor: f32,
    },
    Vertex {
        light_type: CgfxLightType,
        ambient: [f32; 4],
        diffuse: [f32; 4],
        direction: [f32; 3],
        attenuation_constant: f32,
        attenuation_linear: f32,
        attenuation_quadratic: f32,
        attenuation_enabled: f32,
        spot_exponent: f32,
        spot_cutoff_angle: f32,
        flags: u32,
    },
    Ambient {
        color_float: [f32; 4],
        color: [u8; 4],
        dirty: bool,
    },
    Unknown {
        object_type: u32,
        body_offset: usize,
    },
}

#[derive(Debug)]
pub struct CgfxLight<'a> {
    pub node: CgfxNodeTransform<'a>,
    pub enabled: bool,
    pub body: CgfxLightBody<'a>,
}

#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub enum CgfxFogUpdater {
    Linear,
    Exponential,
    ExponentialSquared,
    Unknown(u32),
}

impl From<u32> for CgfxFogUpdater {
    fn from(value: u32) -> Self {
        match value {
            1 => Self::Linear,
            2 => Self::Exponential,
            3 => Self::ExponentialSquared,
            other => Self::Unknown(other),
        }
    }
}

#[derive(Debug)]
pub struct CgfxFogBuffer {
    pub offset: usize,
    pub words: [u32; 137],
}

#[derive(Debug, Clone, Copy)]
pub struct CgfxFogData {
    pub offset: usize,
    pub type_raw: u32,
    pub updater: CgfxFogUpdater,
    pub minimum_depth: f32,
    pub maximum_depth: f32,
    pub density: f32,
}

#[derive(Debug)]
pub struct CgfxFog<'a> {
    pub node: CgfxNodeTransform<'a>,
    pub color_float: [f32; 4],
    pub fog_buffer_offset: Option<usize>,
    pub fog_buffer: Option<CgfxFogBuffer>,
    pub data_offset: Option<usize>,
    pub data: Option<CgfxFogData>,
}

#[derive(Debug)]
pub struct CgfxSceneReference<'a> {
    pub offset: usize,
    pub slot_index: u32,
    pub name: &'a str,
    pub padding: u32,
}

#[derive(Debug)]
pub struct CgfxSceneLightSet<'a> {
    pub offset: usize,
    pub slot_index: u32,
    pub light_reference_offset: Option<usize>,
    pub lights: Vec<CgfxSceneReference<'a>>,
}

#[derive(Debug)]
pub struct CgfxScene<'a> {
    pub offset: usize,
    pub object_type: u32,
    pub magic: [u8; 4],
    pub revision: u32,
    pub name: &'a str,
    pub user_data_count: u32,
    pub user_data_offset: Option<usize>,
    pub camera_reference_offset: Option<usize>,
    pub cameras: Vec<CgfxSceneReference<'a>>,
    pub light_set_offset: Option<usize>,
    pub light_sets: Vec<CgfxSceneLightSet<'a>>,
    pub fog_reference_offset: Option<usize>,
    pub fogs: Vec<CgfxSceneReference<'a>>,
}

#[derive(Debug)]
pub struct CgfxModel<'a> {
    pub offset: usize,
    pub flags: u32,
    pub revision: u32,
    pub name: &'a str,
    pub user_data_count: u32,
    pub user_data_offset: Option<usize>,
    pub branch_visible: bool,
    pub child_count: u32,
    pub animation_groups: ResourceDictionary<'a>,
    pub scale: [f32; 3],
    pub rotation: [f32; 3],
    pub translation: [f32; 3],
    pub local_matrix: [[f32; 4]; 3],
    pub world_matrix: [[f32; 4]; 3],
    pub materials: Vec<CgfxMaterial<'a>>,
    pub shapes: Vec<CgfxShape<'a>>,
    pub objects: Vec<CgfxObject<'a>>,
    pub object_nodes: ResourceDictionary<'a>,
    pub object_node_values: Vec<CgfxObjectNode<'a>>,
    pub visible: bool,
    pub non_uniform_scalable: bool,
    pub cull_mode: u32,
    pub layer_id: u32,
    pub skeleton_offset: Option<usize>,
    pub skeleton: Option<CgfxSkeleton<'a>>,
}

#[derive(Debug, Clone, Copy)]
pub struct CgfxObjectNode<'a> {
    pub offset: usize,
    pub name: &'a str,
    pub visible: bool,
}

#[derive(Debug)]
pub struct CgfxMaterial<'a> {
    pub offset: usize,
    pub flags: u32,
    pub revision: u32,
    pub name: &'a str,
    pub material_flags: u32,
    pub texture_coordinate_config: u32,
    pub translucency_kind: u32,
    pub rasterization_flags: u32,
    pub rasterization_cull_mode: u32,
    pub polygon_offset_unit: f32,
    pub depth_flags: u32,
    pub blend_mode: u32,
    pub colors: [[u8; 4]; 11],
    pub diffuse_rgba: [u8; 4],
    pub texture_coordinators: [TextureCoordinator; 3],
    pub texture_mappers: [Option<TextureMapper<'a>>; 3],
    /// Scene light-set slot used when fragment or vertex lighting is enabled.
    pub light_set_index: i32,
    /// Scene fog slot selected by this material.
    pub fog_index: i32,
    /// Material-color slot selected as the dynamic TEV constant for each
    /// combiner stage: Constant0..5, Emission, Ambient, Diffuse, Specular0,
    /// or Specular1.
    pub tev_constant_selectors: [Option<u8>; 6],
    pub pica_commands: PicaCommandStream,
    pub pica_state: PicaMaterialState,
    pub fragment_lighting: crate::FragmentLighting<'a>,
}

#[derive(Debug, Clone, Copy)]
pub struct TextureCoordinator {
    pub source_coordinate: u32,
    pub projection: u32,
    pub reference_camera: u32,
    pub matrix_mode: u32,
    pub scale: [f32; 2],
    pub rotation: f32,
    pub translation: [f32; 2],
    pub enabled: bool,
    pub matrix: [[f32; 4]; 3],
}

#[derive(Debug)]
pub struct TextureMapper<'a> {
    pub offset: usize,
    pub flags: u32,
    pub texture_name: Option<&'a str>,
    pub lod_bias: f32,
    pub commands: PicaCommandStream,
}

#[derive(Debug)]
pub struct CgfxSkeleton<'a> {
    pub offset: usize,
    pub flags: u32,
    pub revision: u32,
    pub name: &'a str,
    pub root_bone_offset: Option<usize>,
    pub scaling_rule: u32,
    pub translate_animation_enabled: bool,
    pub bones: Vec<CgfxBone<'a>>,
}

#[derive(Debug)]
pub struct CgfxBone<'a> {
    pub offset: usize,
    pub name: &'a str,
    pub flags: u32,
    pub id: u32,
    pub parent_id: i32,
    pub parent_offset: i32,
    pub child_offset: i32,
    pub previous_sibling_offset: i32,
    pub next_sibling_offset: i32,
    pub scale: [f32; 3],
    pub rotation: [f32; 3],
    pub translation: [f32; 3],
    pub local_matrix: [[f32; 4]; 3],
    pub world_matrix: [[f32; 4]; 3],
    pub inverse_bind_matrix: [[f32; 4]; 3],
    pub billboard_mode: i32,
    pub segment_scale_compensate: bool,
    pub user_data_count: u32,
    pub user_data_offset: Option<usize>,
}

#[derive(Debug)]
pub struct CgfxShape<'a> {
    pub offset: usize,
    pub flags: u32,
    pub revision: u32,
    pub name: &'a str,
    pub position_offset: [f32; 3],
    pub bounding_box_offset: Option<usize>,
    pub vertex_buffers: Vec<VertexBuffer<'a>>,
    /// Per-shape attributes supplied as a single constant vector instead of a
    /// vertex stream (for example an opaque/transparent primary color).
    pub fixed_attributes: Vec<FixedVertexAttribute>,
    pub face_groups: Vec<FaceGroup<'a>>,
    pub blend_shape_offset: Option<usize>,
}

#[derive(Debug, Clone)]
pub struct FixedVertexAttribute {
    pub offset: usize,
    pub semantic: VertexSemantic,
    pub data_type: VertexDataType,
    pub component_count: u32,
    pub value: [f32; 4],
}

#[derive(Debug)]
pub struct VertexBuffer<'a> {
    pub offset: usize,
    pub flags: u32,
    pub buffer_object: u32,
    pub location_flags: u32,
    pub stride: u32,
    pub data_offset: usize,
    pub data: &'a [u8],
    pub attributes: Vec<VertexAttribute>,
}

#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub enum VertexSemantic {
    Position,
    Normal,
    Tangent,
    Color,
    TexCoord0,
    TexCoord1,
    TexCoord2,
    BoneIndex,
    BoneWeight,
    User(u32),
}

impl From<u32> for VertexSemantic {
    fn from(value: u32) -> Self {
        match value {
            0 => Self::Position,
            1 => Self::Normal,
            2 => Self::Tangent,
            3 => Self::Color,
            4 => Self::TexCoord0,
            5 => Self::TexCoord1,
            6 => Self::TexCoord2,
            7 => Self::BoneIndex,
            8 => Self::BoneWeight,
            other => Self::User(other),
        }
    }
}

#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub enum VertexDataType {
    SignedByte,
    UnsignedByte,
    SignedShort,
    Float,
    Unknown(u32),
}

impl From<u32> for VertexDataType {
    fn from(value: u32) -> Self {
        match value {
            0 => Self::SignedByte,
            1 => Self::UnsignedByte,
            2 => Self::SignedShort,
            6 => Self::Float,
            other => Self::Unknown(other),
        }
    }
}

#[derive(Debug, Clone)]
pub struct VertexAttribute {
    pub offset: usize,
    pub flags: u32,
    pub semantic: VertexSemantic,
    pub interleaving: u32,
    pub buffer_object: u32,
    pub location_flags: u32,
    pub stream_length: u32,
    pub stream_offset: Option<usize>,
    pub data_type: VertexDataType,
    pub component_count: u32,
    pub scale: f32,
    pub byte_offset: u32,
}

#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub enum SkinningMode {
    None,
    Rigid,
    Smooth,
    Unknown(u32),
}

impl From<u32> for SkinningMode {
    fn from(value: u32) -> Self {
        match value {
            0 => Self::None,
            1 => Self::Rigid,
            2 => Self::Smooth,
            other => Self::Unknown(other),
        }
    }
}

#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub enum IndexFormat {
    U8,
    U16,
}

#[derive(Debug)]
pub struct FaceGroup<'a> {
    pub offset: usize,
    pub bone_nodes: Vec<u32>,
    pub skinning_mode: SkinningMode,
    pub index_format: IndexFormat,
    pub index_data_offset: usize,
    pub index_data: &'a [u8],
}

impl FaceGroup<'_> {
    pub fn indices(&self) -> Vec<u16> {
        match self.index_format {
            IndexFormat::U8 => self
                .index_data
                .iter()
                .map(|value| u16::from(*value))
                .collect(),
            IndexFormat::U16 => self
                .index_data
                .chunks_exact(2)
                .map(|value| u16::from_le_bytes([value[0], value[1]]))
                .collect(),
        }
    }
}

#[derive(Debug)]
pub struct CgfxObject<'a> {
    pub offset: usize,
    pub flags: u32,
    pub revision: u32,
    pub name: &'a str,
    pub shape_index: u32,
    pub material_index: u32,
    pub owner_model_offset: Option<usize>,
    pub visible: bool,
    pub render_priority: u8,
    pub visibility_node_index: u16,
    pub primitive_index: u16,
}

pub fn parse_cgfx(data: &[u8]) -> Result<Cgfx<'_>> {
    let mut reader = Reader::new(data, 0);
    expect_magic(&mut reader, b"CGFX", "CGFX")?;
    let byte_order_mark = reader.u16()?;
    if byte_order_mark != CGFX_BOM {
        return Err(ParseError::new(
            4,
            ParseErrorKind::UnsupportedEndian(byte_order_mark),
        ));
    }
    let header_length = reader.u16()?;
    let revision = reader.u32()?;
    let file_length = reader.u32()?;
    let section_count = reader.u32()?;
    if file_length as usize > data.len() {
        return Err(ParseError::new(
            12,
            ParseErrorKind::UnexpectedEof {
                needed: file_length as usize,
            },
        ));
    }

    let header = CgfxHeader {
        byte_order_mark,
        header_length,
        revision,
        file_length,
        section_count,
    };

    let data_offset = header_length as usize;
    let mut sections = Vec::with_capacity(section_count as usize);
    let mut section_offset = data_offset;
    for _ in 0..section_count {
        let mut section_reader = Reader::new(data, section_offset);
        let magic: [u8; 4] = section_reader
            .bytes(4)?
            .try_into()
            .expect("four-byte section magic");
        let length = section_reader.u32()?;
        if length < 8 {
            return Err(ParseError::new(
                section_offset + 4,
                ParseErrorKind::InvalidValue("section length"),
            ));
        }
        let section_bytes = slice(data, section_offset, length as usize)?;
        sections.push(CgfxSection {
            magic,
            offset: section_offset,
            length,
            bytes: section_bytes,
        });
        section_offset = section_offset
            .checked_add(length as usize)
            .ok_or_else(|| ParseError::new(section_offset, ParseErrorKind::InvalidOffset))?;
    }

    reader.seek(data_offset)?;
    expect_magic(&mut reader, b"DATA", "DATA")?;
    let data_length = reader.u32()?;
    let mut dictionaries = Vec::with_capacity(ResourceKind::ALL.len());
    for kind in &ResourceKind::ALL[..ResourceKind::LightAnimations.index() + 1] {
        dictionaries.push(parse_resource_dictionary_pair(data, &mut reader, *kind)?);
    }

    // Fog animations were inserted before emitters in revision 5. Some revision-5
    // producers retain the old 15-pair DATA header, so the revision alone cannot
    // distinguish the layouts. A valid extra pair must fit before the first DICT
    // body and either be empty or point at a DICT.
    let tail_position = reader.position();
    let tail_count = reader.u32()?;
    let tail_offset = reader.relative_offset()?;
    let first_dictionary = dictionaries
        .iter()
        .filter_map(|dictionary| dictionary.offset)
        .chain(tail_offset)
        .min();
    let section_end = data_offset
        .checked_add(data_length as usize)
        .ok_or_else(|| ParseError::new(data_offset, ParseErrorKind::InvalidOffset))?;
    let header_boundary = first_dictionary.unwrap_or(section_end).min(section_end);
    let has_fog_animation_pair = reader
        .position()
        .checked_add(8)
        .is_some_and(|end| end <= header_boundary)
        && resource_dictionary_pair_is_valid(data, reader.position());

    if has_fog_animation_pair {
        dictionaries.push(resource_dictionary_from_values(
            data,
            ResourceKind::FogAnimations,
            tail_count,
            tail_offset,
            tail_position + 4,
        )?);
        dictionaries.push(parse_resource_dictionary_pair(
            data,
            &mut reader,
            ResourceKind::Emitters,
        )?);
    } else {
        dictionaries.push(ResourceDictionary::empty(
            ResourceKind::FogAnimations,
            0,
            None,
        ));
        dictionaries.push(resource_dictionary_from_values(
            data,
            ResourceKind::Emitters,
            tail_count,
            tail_offset,
            tail_position + 4,
        )?);
    }

    Ok(Cgfx {
        data,
        header,
        sections,
        data_section: DataSection {
            offset: data_offset,
            length: data_length,
            dictionaries,
        },
    })
}

fn parse_resource_dictionary_pair<'a>(
    data: &'a [u8],
    reader: &mut Reader<'_>,
    kind: ResourceKind,
) -> Result<ResourceDictionary<'a>> {
    let count = reader.u32()?;
    let pointer_field = reader.position();
    let offset = reader.relative_offset()?;
    resource_dictionary_from_values(data, kind, count, offset, pointer_field)
}

fn resource_dictionary_from_values<'a>(
    data: &'a [u8],
    kind: ResourceKind,
    count: u32,
    offset: Option<usize>,
    pointer_field: usize,
) -> Result<ResourceDictionary<'a>> {
    match (count, offset) {
        (0, _) => Ok(ResourceDictionary::empty(kind, count, offset)),
        (_, Some(offset)) => parse_dictionary(data, kind, count, offset),
        (_, None) => Err(ParseError::new(
            pointer_field,
            ParseErrorKind::InvalidOffset,
        )),
    }
}

fn resource_dictionary_pair_is_valid(data: &[u8], offset: usize) -> bool {
    let mut reader = Reader::new(data, offset);
    let Ok(count) = reader.u32() else {
        return false;
    };
    let Ok(dictionary_offset) = reader.relative_offset() else {
        return false;
    };
    match (count, dictionary_offset) {
        (0, None) => true,
        (_, None) => false,
        (_, Some(dictionary_offset)) => data
            .get(dictionary_offset..dictionary_offset.saturating_add(4))
            .is_some_and(|magic| magic == b"DICT"),
    }
}

fn parse_dictionary<'a>(
    data: &'a [u8],
    kind: ResourceKind,
    declared_count: u32,
    offset: usize,
) -> Result<ResourceDictionary<'a>> {
    let mut reader = Reader::new(data, offset);
    expect_magic(&mut reader, b"DICT", "DICT")?;
    let length = reader.u32()?;
    let count = reader.u32()?;
    if count != declared_count {
        return Err(ParseError::new(
            offset + 8,
            ParseErrorKind::InvalidValue("dictionary entry count"),
        ));
    }
    let root = parse_dictionary_node(data, &mut reader, true)?;
    let mut entries = Vec::with_capacity(count as usize);
    for _ in 0..count {
        entries.push(parse_dictionary_node(data, &mut reader, false)?);
    }
    Ok(ResourceDictionary {
        kind,
        declared_count,
        offset: Some(offset),
        length,
        root: Some(root),
        entries,
    })
}

fn parse_dictionary_node<'a>(
    data: &'a [u8],
    reader: &mut Reader<'a>,
    root: bool,
) -> Result<DictionaryNode<'a>> {
    let reference_bit = reader.i32()?;
    let left_index = reader.u16()?;
    let right_index = reader.u16()?;
    let name_offset = reader.relative_offset()?;
    let data_offset = reader.relative_offset()?.unwrap_or(0);
    let name = name_offset
        .map(|offset| c_string(data, offset))
        .transpose()?;
    if !root && data_offset == 0 {
        return Err(ParseError::new(
            reader.position() - 4,
            ParseErrorKind::InvalidOffset,
        ));
    }
    Ok(DictionaryNode {
        reference_bit,
        left_index,
        right_index,
        name_offset,
        data_offset,
        name,
    })
}

fn parse_cgfx_lookup_table(data: &[u8], offset: usize) -> Result<CgfxLookupTable<'_>> {
    let mut reader = Reader::new(data, offset);
    let flags = reader.u32()?;
    expect_magic(&mut reader, b"LUTS", "LUTS")?;
    let revision = reader.u32()?;
    let name = c_string(data, required_relative(&mut reader)?)?;
    let metadata_count = reader.u32()?;
    let metadata_offset = reader.relative_offset()?;
    if metadata_count != 0 && metadata_offset.is_none() {
        return Err(ParseError::new(
            reader.position() - 4,
            ParseErrorKind::InvalidOffset,
        ));
    }
    let sampler_count = reader.u32()?;
    let sampler_dictionary_offset = reader.relative_offset()?;
    let samplers = match (sampler_count, sampler_dictionary_offset) {
        (0, _) => Vec::new(),
        (_, Some(dictionary_offset)) => parse_dictionary(
            data,
            ResourceKind::LookupTables,
            sampler_count,
            dictionary_offset,
        )?
        .entries
        .into_iter()
        .map(|entry| parse_cgfx_lookup_table_sampler(data, entry.data_offset))
        .collect::<Result<_>>()?,
        (_, None) => {
            return Err(ParseError::new(
                reader.position() - 4,
                ParseErrorKind::InvalidOffset,
            ));
        }
    };
    Ok(CgfxLookupTable {
        offset,
        flags,
        revision,
        name,
        samplers,
    })
}

fn parse_cgfx_lookup_table_sampler(
    data: &[u8],
    offset: usize,
) -> Result<CgfxLookupTableSampler<'_>> {
    let mut reader = Reader::new(data, offset);
    let flags = reader.u32()?;
    let name = c_string(data, required_relative(&mut reader)?)?;
    let is_absolute = reader.u32()? != 0;
    let command_byte_count = reader.u32()?;
    if command_byte_count & 3 != 0 {
        return Err(ParseError::new(
            reader.position() - 4,
            ParseErrorKind::InvalidValue("LUT command byte count"),
        ));
    }
    let command_offset = required_relative(&mut reader)?;
    Ok(CgfxLookupTableSampler {
        offset,
        flags,
        name,
        is_absolute,
        commands: PicaCommandStream::parse(data, command_offset, command_byte_count / 4)?,
    })
}

fn parse_texture(data: &[u8], offset: usize) -> Result<CgfxTexture<'_>> {
    const CUBE_TEXTURE_TYPE: u32 = 9;

    let mut reader = Reader::new(data, offset);
    let object_type = reader.u32()?;
    expect_magic(&mut reader, b"TXOB", "TXOB")?;
    let revision = reader.u32()?;
    let name_offset = required_relative(&mut reader)?;
    let name = c_string(data, name_offset)?;
    let user_data_count = reader.u32()?;
    let user_data_offset = reader.relative_offset()?;
    let height = reader.u32()?;
    let width = reader.u32()?;
    let open_gl_format = reader.u32()?;
    let open_gl_type = reader.u32()?;
    let mip_levels = reader.u32()?;
    let texture_object = reader.u32()?;
    let location_flags = reader.u32()?;
    let format = reader.u32()?.into();
    let (image, cube_faces) = if object_type & 0xff == CUBE_TEXTURE_TYPE {
        let face_offsets = [
            required_relative(&mut reader)?,
            required_relative(&mut reader)?,
            required_relative(&mut reader)?,
            required_relative(&mut reader)?,
            required_relative(&mut reader)?,
            required_relative(&mut reader)?,
        ];
        let faces = [
            parse_texture_image(data, face_offsets[0])?,
            parse_texture_image(data, face_offsets[1])?,
            parse_texture_image(data, face_offsets[2])?,
            parse_texture_image(data, face_offsets[3])?,
            parse_texture_image(data, face_offsets[4])?,
            parse_texture_image(data, face_offsets[5])?,
        ];
        (faces[0], Some(faces))
    } else {
        reader.bytes(12)?;
        (
            parse_texture_image_body(data, &mut reader, offset, width, height)?,
            None,
        )
    };
    Ok(CgfxTexture {
        offset,
        object_type,
        revision,
        name,
        user_data_count,
        user_data_offset,
        width,
        height,
        open_gl_format,
        open_gl_type,
        mip_levels,
        texture_object,
        location_flags,
        format,
        data_offset: image.data_offset,
        data: image.data,
        dynamic_allocator: image.dynamic_allocator,
        bits_per_pixel: image.bits_per_pixel,
        location_address: image.location_address,
        memory_address: image.memory_address,
        cube_faces,
    })
}

fn parse_texture_image(data: &[u8], offset: usize) -> Result<CgfxTextureImage<'_>> {
    let mut reader = Reader::new(data, offset);
    let width = reader.u32()?;
    let height = reader.u32()?;
    parse_texture_image_body(data, &mut reader, offset, width, height)
}

fn parse_texture_image_body<'a>(
    data: &'a [u8],
    reader: &mut Reader<'a>,
    offset: usize,
    width: u32,
    height: u32,
) -> Result<CgfxTextureImage<'a>> {
    let data_length = reader.u32()? as usize;
    let data_offset = required_relative(reader)?;
    let dynamic_allocator = reader.u32()?;
    let bits_per_pixel = reader.u32()?;
    let location_address = reader.u32()?;
    let memory_address = reader.u32()?;
    Ok(CgfxTextureImage {
        offset,
        width,
        height,
        data_offset,
        data: slice(data, data_offset, data_length)?,
        dynamic_allocator,
        bits_per_pixel,
        location_address,
        memory_address,
    })
}

fn parse_animation<'a>(
    data: &'a [u8],
    kind: ResourceKind,
    offset: usize,
) -> Result<CgfxAnimation<'a>> {
    let mut reader = Reader::new(data, offset);
    expect_magic(&mut reader, b"CANM", "CANM")?;
    let revision = reader.u32()?;
    let name = c_string(data, required_relative(&mut reader)?)?;
    let target_group = c_string(data, required_relative(&mut reader)?)?;
    let loop_mode = reader.u32()?;
    let frame_count = reader.f32()?;
    let member_count = reader.u32()?;
    let member_offset = reader.relative_offset()?;
    let members = match (member_count, member_offset) {
        (0, _) => ResourceDictionary::empty(kind, 0, member_offset),
        (_, Some(member_offset)) => parse_dictionary(data, kind, member_count, member_offset)?,
        _ => {
            return Err(ParseError::new(
                reader.position() - 4,
                ParseErrorKind::InvalidOffset,
            ));
        }
    };
    let user_data_count = reader.u32()?;
    let user_data_offset = reader.relative_offset()?;
    let tracks = members
        .entries
        .iter()
        .map(|entry| {
            parse_cgfx_animation_track(
                data,
                kind,
                revision,
                entry.name.unwrap_or("<unnamed>"),
                entry.data_offset,
            )
        })
        .collect::<Result<_>>()?;
    Ok(CgfxAnimation {
        kind,
        offset,
        revision,
        name,
        target_group,
        loop_mode,
        frame_count,
        members,
        tracks,
        user_data_count,
        user_data_offset,
    })
}

fn parse_cgfx_animation_track<'a>(
    data: &'a [u8],
    kind: ResourceKind,
    revision: u32,
    dictionary_name: &'a str,
    offset: usize,
) -> Result<ParsedAnimationTrack<'a>> {
    let mut reader = Reader::new(data, offset);
    let flags = reader.u32()?;
    let path = reader
        .relative_offset()?
        .map(|path| c_string(data, path))
        .transpose()?
        .filter(|path| !path.is_empty())
        .unwrap_or(dictionary_name);
    if revision >> 24 < 7 {
        reader.bytes(8)?;
    }
    let segment_type = reader.u32()?;
    let track_data = match kind {
        ResourceKind::SkeletalAnimations => match segment_type {
            5 => parse_cgfx_transform(data, &mut reader, flags)?,
            8 => parse_cgfx_quaternion_transform(data, &mut reader, flags)?,
            9 => parse_cgfx_matrix_transform(data, &mut reader)?,
            _ => AnimationTrackData::Unsupported { segment_type },
        },
        ResourceKind::MaterialAnimations => {
            parse_cgfx_material_track(data, &mut reader, flags, segment_type, path)?
        }
        ResourceKind::CameraAnimations => {
            parse_cgfx_camera_animation_track(data, &mut reader, flags, segment_type, path)?
        }
        ResourceKind::LightAnimations => {
            parse_cgfx_light_animation_track(data, &mut reader, flags, segment_type, path)?
        }
        ResourceKind::FogAnimations if segment_type == 6 => AnimationTrackData::Color {
            values: Box::new(parse_cgfx_animated_values::<4>(data, &mut reader, flags)?),
            exists: std::array::from_fn(|component| flags & (1 << (4 + component)) == 0),
        },
        _ => AnimationTrackData::Unsupported { segment_type },
    };
    Ok(ParsedAnimationTrack {
        name: path,
        source_offset: offset,
        flags,
        data: track_data,
    })
}

fn parse_cgfx_environment_values(
    data: &[u8],
    reader: &mut Reader<'_>,
    flags: u32,
    segment_type: u32,
) -> Result<Vec<AnimatedValue>> {
    if segment_type == 5 {
        let AnimationTrackData::Transform {
            scale,
            rotation,
            translation,
        } = parse_cgfx_transform(data, reader, flags)?
        else {
            unreachable!("transform parser returned a non-transform track")
        };
        let mut values = Vec::with_capacity(9);
        values.extend(*scale);
        values.extend(*rotation);
        values.extend(*translation);
        return Ok(values);
    }
    match segment_type {
        0..=2 => Ok(parse_cgfx_animated_values::<1>(data, reader, flags)?.into()),
        4 => Ok(parse_cgfx_animated_values::<3>(data, reader, flags)?.into()),
        6 => Ok(parse_cgfx_animated_values::<4>(data, reader, flags)?.into()),
        _ => Ok(Vec::new()),
    }
}

fn parse_cgfx_camera_animation_track(
    data: &[u8],
    reader: &mut Reader<'_>,
    flags: u32,
    segment_type: u32,
    path: &str,
) -> Result<AnimationTrackData> {
    let values = parse_cgfx_environment_values(data, reader, flags, segment_type)?;
    if values.is_empty() {
        return Ok(AnimationTrackData::Unsupported { segment_type });
    }
    let target = if path.contains("Transform") {
        CameraAnimationTarget::Transform
    } else if path.contains("Target") {
        CameraAnimationTarget::TargetPosition
    } else if path.contains("Twist") {
        CameraAnimationTarget::Twist
    } else if path.contains("Up") {
        CameraAnimationTarget::UpwardVector
    } else if path.contains("View") || path.contains("Rotate") {
        CameraAnimationTarget::ViewRotation
    } else if path.contains("Near") {
        CameraAnimationTarget::Near
    } else if path.contains("Far") {
        CameraAnimationTarget::Far
    } else if path.contains("Fovy") || path.contains("FovY") {
        CameraAnimationTarget::VerticalFov
    } else if path.contains("Aspect") {
        CameraAnimationTarget::AspectRatio
    } else if path.contains("Height") {
        CameraAnimationTarget::Height
    } else {
        CameraAnimationTarget::Unknown(0xff)
    };
    Ok(AnimationTrackData::Camera { target, values })
}

fn parse_cgfx_light_animation_track(
    data: &[u8],
    reader: &mut Reader<'_>,
    flags: u32,
    segment_type: u32,
    path: &str,
) -> Result<AnimationTrackData> {
    let values = parse_cgfx_environment_values(data, reader, flags, segment_type)?;
    if values.is_empty() {
        return Ok(AnimationTrackData::Unsupported { segment_type });
    }
    let target = if path.contains("Transform") {
        LightAnimationTarget::Transform
    } else if path.contains("Ambient") {
        LightAnimationTarget::Ambient
    } else if path.contains("Diffuse") {
        LightAnimationTarget::Diffuse
    } else if path.contains("Specular0") {
        LightAnimationTarget::Specular0
    } else if path.contains("Specular1") {
        LightAnimationTarget::Specular1
    } else if path.contains("Direction") {
        LightAnimationTarget::Direction
    } else if path.contains("AttenuationStart") {
        LightAnimationTarget::DistanceAttenuationStart
    } else if path.contains("AttenuationEnd") {
        LightAnimationTarget::DistanceAttenuationEnd
    } else if path.contains("Enabled") || path.contains("Enable") {
        LightAnimationTarget::Enabled
    } else {
        LightAnimationTarget::Unknown(0xff)
    };
    Ok(AnimationTrackData::Light { target, values })
}

fn parse_cgfx_matrix_transform(data: &[u8], reader: &mut Reader<'_>) -> Result<AnimationTrackData> {
    let offset = required_relative(reader)?;
    let mut matrices_reader = Reader::new(data, offset);
    let start_frame = matrices_reader.f32()?;
    let end_frame = matrices_reader.f32()?;
    let pre_repeat = RepeatMode::from(matrices_reader.u8()?);
    let post_repeat = RepeatMode::from(matrices_reader.u8()?);
    matrices_reader.u16()?;
    if !start_frame.is_finite() || !end_frame.is_finite() || end_frame < start_frame {
        return Err(ParseError::new(
            offset,
            ParseErrorKind::InvalidValue("matrix animation frame range"),
        ));
    }
    let matrix_count = (end_frame - start_frame).floor() as usize + 2;
    let mut matrices = Vec::with_capacity(matrix_count);
    for _ in 0..matrix_count {
        matrices.push(matrices_reader.matrix_4x3()?);
    }
    Ok(AnimationTrackData::MatrixTransform {
        start_frame,
        end_frame,
        pre_repeat,
        post_repeat,
        matrices,
    })
}

fn parse_cgfx_material_track(
    data: &[u8],
    reader: &mut Reader<'_>,
    flags: u32,
    segment_type: u32,
    path: &str,
) -> Result<AnimationTrackData> {
    if segment_type == 7 {
        return parse_cgfx_texture_track(data, reader, path);
    }
    let component_count = match segment_type {
        0..=2 => 1,
        3 => 2,
        4 => 3,
        6 => 4,
        _ => return Ok(AnimationTrackData::Unsupported { segment_type }),
    };
    let values = match component_count {
        1 => parse_cgfx_animated_values::<1>(data, reader, flags)?.into(),
        2 => parse_cgfx_animated_values::<2>(data, reader, flags)?.into(),
        3 => parse_cgfx_animated_values::<3>(data, reader, flags)?.into(),
        4 => parse_cgfx_animated_values::<4>(data, reader, flags)?.into(),
        _ => unreachable!("validated component count"),
    };
    Ok(AnimationTrackData::Material {
        target: cgfx_material_target(path),
        values,
    })
}

fn parse_cgfx_texture_track(
    data: &[u8],
    reader: &mut Reader<'_>,
    path: &str,
) -> Result<AnimationTrackData> {
    let selector_offset = required_relative(reader)?;
    let texture_count = reader.u32()? as usize;
    let pointer_size = reader.u32()?;
    if pointer_size != 4 {
        return Err(ParseError::new(
            reader.position() - 4,
            ParseErrorKind::InvalidValue("texture animation pointer size"),
        ));
    }
    let mut texture_names = Vec::with_capacity(texture_count);
    for _ in 0..texture_count {
        let texture_offset = required_relative(reader)?;
        let mut texture = Reader::new(data, texture_offset);
        let object_type = texture.u32()?;
        expect_magic(&mut texture, b"TXOB", "TXOB")?;
        texture.u32()?;
        let object_name = c_string(data, required_relative(&mut texture)?)?;
        let texture_name = if object_type == 0x2000_0004 {
            // Texture animation entries use a lightweight TXOB reference. Its
            // regular object name is empty; the referenced texture name follows
            // the common user-data fields.
            texture.u32()?;
            texture.u32()?;
            c_string(data, required_relative(&mut texture)?)?
        } else {
            object_name
        };
        texture_names.push(texture_name.to_owned());
    }
    Ok(AnimationTrackData::MaterialTexture {
        unit: texture_coordinate_from_path(path),
        value: AnimatedValue::Curve(parse_cgfx_texture_selector(data, selector_offset)?),
        texture_names,
    })
}

fn parse_cgfx_texture_selector(data: &[u8], offset: usize) -> Result<KeyFrameCurve> {
    let mut selector = Reader::new(data, offset);
    let start_frame = selector.f32()?;
    let end_frame = selector.f32()?;
    let repeat_flags = selector.u32()?;
    selector.u32()?;
    let curve_count = selector.u32()? as usize;
    let curve_offsets = (0..curve_count)
        .map(|_| required_relative(&mut selector))
        .collect::<Result<Vec<_>>>()?;
    let mut keys = Vec::new();
    for curve_offset in curve_offsets {
        let mut curve = Reader::new(data, curve_offset);
        curve.f32()?;
        curve.f32()?;
        let segment_flags = curve.u32()?;
        let quantization = segment_flags >> 5;
        if quantization != 6 {
            return Err(ParseError::new(
                curve.position() - 4,
                ParseErrorKind::InvalidValue("texture animation quantization"),
            ));
        }
        let count = curve.u32()? as usize;
        curve.f32()?;
        for _ in 0..count {
            let frame = curve.f32()?;
            let value = curve.f32()?;
            if keys.last().is_some_and(|key: &KeyFrame| key.frame == frame) {
                keys.pop();
            }
            keys.push(KeyFrame {
                frame,
                value,
                in_slope: 0.0,
                out_slope: 0.0,
            });
        }
    }
    Ok(KeyFrameCurve {
        start_frame,
        end_frame,
        interpolation: Interpolation::Step,
        pre_repeat: RepeatMode::from((repeat_flags & 0xff) as u8),
        post_repeat: RepeatMode::from(((repeat_flags >> 8) & 0xff) as u8),
        keys,
    })
}

fn parse_cgfx_animated_values<const N: usize>(
    data: &[u8],
    reader: &mut Reader<'_>,
    flags: u32,
) -> Result<[AnimatedValue; N]> {
    let mut values = std::array::from_fn(|_| AnimatedValue::Absent);
    for (component, value) in values.iter_mut().enumerate() {
        if flags & (1 << (N + component)) != 0 {
            reader.u32()?;
            continue;
        }
        *value = if flags & (1 << component) != 0 {
            AnimatedValue::constant(reader.f32()?)
        } else {
            AnimatedValue::Curve(parse_cgfx_curve(data, required_relative(reader)?)?)
        };
    }
    Ok(values)
}

fn cgfx_material_target(path: &str) -> MaterialAnimationTarget {
    let coordinate = texture_coordinate_from_path(path);
    if path.ends_with(".Rotate") {
        MaterialAnimationTarget::TextureRotation(coordinate)
    } else if path.ends_with(".Scale") {
        MaterialAnimationTarget::TextureScale(coordinate)
    } else if path.ends_with(".Translate") {
        MaterialAnimationTarget::TextureTranslation(coordinate)
    } else if path.contains("Diffuse") {
        MaterialAnimationTarget::Diffuse
    } else if path.contains("Ambient") {
        MaterialAnimationTarget::Ambient
    } else {
        MaterialAnimationTarget::Unknown(0xff)
    }
}

fn texture_coordinate_from_path(path: &str) -> u8 {
    if path.contains("[2]") {
        2
    } else if path.contains("[1]") {
        1
    } else {
        0
    }
}

fn parse_cgfx_transform(
    data: &[u8],
    reader: &mut Reader<'_>,
    flags: u32,
) -> Result<AnimationTrackData> {
    let mut not_exist_mask = 0x1_0000;
    let mut constant_mask = 0x40;
    let mut groups = [
        [
            AnimatedValue::Absent,
            AnimatedValue::Absent,
            AnimatedValue::Absent,
        ],
        [
            AnimatedValue::Absent,
            AnimatedValue::Absent,
            AnimatedValue::Absent,
        ],
        [
            AnimatedValue::Absent,
            AnimatedValue::Absent,
            AnimatedValue::Absent,
        ],
    ];
    // The native segment contains ten four-byte component slots: scale XYZ,
    // rotation XYZW, and translation XYZ. Euler tracks do not expose W, but
    // its placeholder still advances both the stream and flag masks.
    for element in 0..10 {
        if element == 6 {
            reader.u32()?;
        } else {
            let missing = flags & not_exist_mask != 0;
            let constant = flags & constant_mask != 0;
            let value = if missing {
                reader.u32()?;
                AnimatedValue::Absent
            } else if constant {
                AnimatedValue::constant(reader.f32()?)
            } else {
                let curve_offset = required_relative(reader)?;
                AnimatedValue::Curve(parse_cgfx_curve(data, curve_offset)?)
            };
            let (group, component) = if element < 3 {
                (0, element)
            } else if element < 6 {
                (1, element - 3)
            } else {
                (2, element - 7)
            };
            groups[group][component] = value;
        }
        not_exist_mask <<= 1;
        constant_mask <<= 1;
    }
    Ok(AnimationTrackData::Transform {
        scale: Box::new(groups[0].clone()),
        rotation: Box::new(groups[1].clone()),
        translation: Box::new(groups[2].clone()),
    })
}

fn parse_cgfx_quaternion_transform(
    data: &[u8],
    reader: &mut Reader<'_>,
    flags: u32,
) -> Result<AnimationTrackData> {
    let rotation_offset = reader.relative_offset()?;
    let translation_offset = reader.relative_offset()?;
    let scale_offset = reader.relative_offset()?;
    let (scale, scale_start) = if flags & 0x20 == 0 {
        parse_cgfx_vector_frames::<3>(
            data,
            scale_offset.ok_or_else(|| {
                ParseError::new(reader.position() - 4, ParseErrorKind::InvalidOffset)
            })?,
        )?
    } else {
        (Vec::new(), 0.0)
    };
    let (rotation, rotation_start) = if flags & 0x10 == 0 {
        parse_cgfx_vector_frames::<4>(
            data,
            rotation_offset.ok_or_else(|| {
                ParseError::new(reader.position() - 12, ParseErrorKind::InvalidOffset)
            })?,
        )?
    } else {
        (Vec::new(), 0.0)
    };
    let (translation, translation_start) = if flags & 8 == 0 {
        parse_cgfx_vector_frames::<3>(
            data,
            translation_offset.ok_or_else(|| {
                ParseError::new(reader.position() - 8, ParseErrorKind::InvalidOffset)
            })?,
        )?
    } else {
        (Vec::new(), 0.0)
    };
    Ok(AnimationTrackData::QuaternionTransform {
        scale,
        rotation,
        translation,
        start_frame: scale_start.max(rotation_start).max(translation_start),
    })
}

fn parse_cgfx_vector_frames<const N: usize>(
    data: &[u8],
    offset: usize,
) -> Result<(Vec<[f32; N]>, f32)> {
    let mut reader = Reader::new(data, offset);
    let start_frame = reader.f32()?;
    let end_frame = reader.f32()?;
    reader.u32()?;
    let constant = reader.u32()? & 1 != 0;
    let count = if constant {
        1
    } else {
        (end_frame - start_frame).max(0.0) as usize
    };
    let mut values = Vec::with_capacity(count);
    for _ in 0..count {
        let mut value = [0.0; N];
        for component in &mut value {
            *component = reader.f32()?;
        }
        values.push(value);
        if !constant {
            reader.u32()?;
        }
    }
    Ok((values, start_frame))
}

fn parse_cgfx_curve(data: &[u8], offset: usize) -> Result<KeyFrameCurve> {
    let mut reader = Reader::new(data, offset);
    let start_frame = reader.f32()?;
    let end_frame = reader.f32()?;
    let repeat_flags = reader.u32()?;
    reader.u32()?;
    let segment_count = reader.u32()? as usize;
    if segment_count == 0 || segment_count > data.len().saturating_sub(reader.position()) / 4 {
        return Err(ParseError::new(
            reader.position() - 4,
            ParseErrorKind::InvalidValue("animation segment count"),
        ));
    }
    let segment_offsets = (0..segment_count)
        .map(|_| required_relative(&mut reader))
        .collect::<Result<Vec<_>>>()?;
    let mut interpolation = Interpolation::Step;
    let mut keys = Vec::new();
    for segment_offset in segment_offsets {
        let (segment_interpolation, segment_keys) = parse_cgfx_curve_segment(data, segment_offset)?;
        interpolation = match (interpolation, segment_interpolation) {
            (Interpolation::Hermite, _) | (_, Interpolation::Hermite) => Interpolation::Hermite,
            (Interpolation::Linear, _) | (_, Interpolation::Linear) => Interpolation::Linear,
            _ => Interpolation::Step,
        };
        for key in segment_keys {
            if keys
                .last()
                .is_some_and(|previous: &KeyFrame| previous.frame == key.frame)
            {
                keys.pop();
            }
            keys.push(key);
        }
    }
    keys.sort_by(|left, right| left.frame.total_cmp(&right.frame));
    Ok(KeyFrameCurve {
        start_frame,
        end_frame,
        interpolation,
        pre_repeat: RepeatMode::from((repeat_flags & 0xff) as u8),
        post_repeat: RepeatMode::from(((repeat_flags >> 8) & 0xff) as u8),
        keys,
    })
}

fn parse_cgfx_curve_segment(data: &[u8], offset: usize) -> Result<(Interpolation, Vec<KeyFrame>)> {
    let mut reader = Reader::new(data, offset);
    let start_frame = reader.f32()?;
    reader.f32()?;
    let segment_flags = reader.u32()?;
    let interpolation = match segment_flags & 0xf {
        0 => Interpolation::Step,
        4 => Interpolation::Linear,
        8 => Interpolation::Hermite,
        _ => Interpolation::Linear,
    };
    let quantization = segment_flags >> 5;
    let count = reader.u32()? as usize;
    reader.f32()?;
    let (value_scale, value_offset, frame_scale) = match quantization {
        // Float frame/value encodings need no dequantization parameters.
        0 | 3 | 6 => (1.0, 0.0, 1.0),
        // These encodings retain enough frame bits for native frame units and
        // only store value scale/offset. Reading a third float here consumes
        // the first packed key (often zero) and corrupts the whole curve.
        1 | 4 | 7 => (reader.f32()?, reader.f32()?, 1.0),
        // Eight-bit frame encodings additionally carry a frame scale.
        2 | 5 => (reader.f32()?, reader.f32()?, reader.f32()?),
        _ => {
            return Err(ParseError::new(
                reader.position(),
                ParseErrorKind::InvalidValue("animation quantization"),
            ));
        }
    };
    let key_size = match quantization {
        0 => 16,
        1 => 8,
        2 => 6,
        3 => 12,
        4 => 6,
        5 => 4,
        6 => 8,
        7 => 4,
        _ => unreachable!("validated quantization"),
    };
    if count > data.len().saturating_sub(reader.position()) / key_size {
        return Err(ParseError::new(
            reader.position(),
            ParseErrorKind::InvalidValue("animation key count"),
        ));
    }
    let keys = parse_quantized_keys(
        &mut reader,
        count,
        quantization,
        value_scale,
        value_offset,
        frame_scale,
        start_frame,
    )?;
    Ok((interpolation, keys))
}

pub(crate) fn parse_quantized_keys(
    reader: &mut Reader<'_>,
    count: usize,
    quantization: u32,
    value_scale: f32,
    value_offset: f32,
    frame_scale: f32,
    frame_offset: f32,
) -> Result<Vec<KeyFrame>> {
    let mut keys = Vec::with_capacity(count);
    for _ in 0..count {
        let (frame, value, in_slope, out_slope) = match quantization {
            0 => (reader.f32()?, reader.f32()?, reader.f32()?, reader.f32()?),
            1 => {
                let packed = reader.u32()?;
                (
                    (packed & 0xfff) as f32,
                    (packed >> 12) as f32,
                    reader.i16()? as f32 / 256.0,
                    reader.i16()? as f32 / 256.0,
                )
            }
            2 => {
                let frame = reader.u8()? as f32;
                let value = reader.u16()? as f32;
                let low = reader.u8()?;
                let middle = reader.u8()?;
                let high = reader.u8()?;
                (
                    frame,
                    value,
                    sign_extend(u32::from(low) | (u32::from(middle & 0xf) << 8), 12) as f32 / 32.0,
                    sign_extend(u32::from(middle >> 4) | (u32::from(high) << 4), 12) as f32 / 32.0,
                )
            }
            3 => {
                let frame = reader.f32()?;
                let value = reader.f32()?;
                let slope = reader.f32()?;
                (frame, value, slope, slope)
            }
            4 => {
                let frame = reader.u16()? as f32 / 32.0;
                let value = reader.u16()? as f32;
                let slope = reader.i16()? as f32 / 256.0;
                (frame, value, slope, slope)
            }
            5 => {
                let frame = reader.u8()? as f32;
                let packed = reader.u16()?;
                let high = reader.u8()?;
                let slope =
                    sign_extend(u32::from(packed >> 12) | (u32::from(high) << 4), 12) as f32 / 32.0;
                (frame, f32::from(packed & 0xfff), slope, slope)
            }
            6 => (reader.f32()?, reader.f32()?, 0.0, 0.0),
            7 => {
                let packed = reader.u32()?;
                ((packed & 0xfff) as f32, (packed >> 12) as f32, 0.0, 0.0)
            }
            _ => {
                return Err(ParseError::new(
                    reader.position(),
                    ParseErrorKind::InvalidValue("animation quantization"),
                ));
            }
        };
        keys.push(KeyFrame {
            frame: frame * frame_scale + frame_offset,
            value: value * value_scale + value_offset,
            in_slope,
            out_slope,
        });
    }
    Ok(keys)
}

fn sign_extend(value: u32, bits: u32) -> i32 {
    ((value << (32 - bits)) as i32) >> (32 - bits)
}

fn read_vec4(reader: &mut Reader<'_>) -> Result<[f32; 4]> {
    Ok([reader.f32()?, reader.f32()?, reader.f32()?, reader.f32()?])
}

fn read_rgba8(reader: &mut Reader<'_>) -> Result<[u8; 4]> {
    let bytes = reader.bytes(4)?;
    Ok([bytes[0], bytes[1], bytes[2], bytes[3]])
}

fn optional_relative_string<'a>(
    data: &'a [u8],
    reader: &mut Reader<'_>,
) -> Result<Option<&'a str>> {
    reader
        .relative_offset()?
        .map(|offset| c_string(data, offset))
        .transpose()
}

fn parse_cgfx_node_transform(data: &[u8], offset: usize) -> Result<(CgfxNodeTransform<'_>, usize)> {
    let mut reader = Reader::new(data, offset);
    let object_type = reader.u32()?;
    let magic: [u8; 4] = reader
        .bytes(4)?
        .try_into()
        .expect("four-byte revision-header magic");
    let revision = reader.u32()?;
    let name = c_string(data, required_relative(&mut reader)?)?;
    let user_data_count = reader.u32()?;
    let user_data_offset = reader.relative_offset()?;
    let branch_visibility_flags = reader.u32()?;
    let branch_visible = reader.u32()? != 0;
    let child_count = reader.u32()?;
    let child_table_offset = reader.relative_offset()?;
    let animation_count = reader.u32()?;
    let animation_offset = reader.relative_offset()?;
    let animation_groups = optional_dictionary(
        data,
        ResourceKind::Scenes,
        animation_count,
        animation_offset,
    )?;
    let scale = reader.vec3()?;
    let rotation = reader.vec3()?;
    let translation = reader.vec3()?;
    let local_matrix = reader.matrix_4x3()?;
    let world_matrix = reader.matrix_4x3()?;
    let body_offset = reader.position();
    Ok((
        CgfxNodeTransform {
            offset,
            object_type,
            magic,
            revision,
            name,
            user_data_count,
            user_data_offset,
            branch_visibility_flags,
            branch_visible,
            child_count,
            child_table_offset,
            animation_groups,
            scale,
            rotation,
            translation,
            local_matrix,
            world_matrix,
        },
        body_offset,
    ))
}

fn parse_cgfx_camera(data: &[u8], offset: usize) -> Result<CgfxCamera<'_>> {
    let (node, body_offset) = parse_cgfx_node_transform(data, offset)?;
    let mut reader = Reader::new(data, body_offset);
    let view_type = CgfxCameraViewType::from(reader.u32()?);
    let projection_type = CgfxCameraProjectionType::from(reader.u32()?);
    let view_offset = reader.relative_offset()?;
    let projection_offset = reader.relative_offset()?;
    let w_scale = reader.f32()?;
    let view = view_offset
        .map(|view_offset| parse_cgfx_camera_view(data, view_offset))
        .transpose()?;
    let projection = projection_offset
        .map(|projection_offset| parse_cgfx_camera_projection(data, projection_offset))
        .transpose()?;
    Ok(CgfxCamera {
        node,
        view_type,
        projection_type,
        view_offset,
        projection_offset,
        view,
        projection,
        w_scale,
    })
}

fn parse_cgfx_camera_view(data: &[u8], offset: usize) -> Result<CgfxCameraView> {
    let mut reader = Reader::new(data, offset);
    let type_tag = reader.u32()?;
    Ok(match type_tag {
        0x8000_0000 => CgfxCameraView::Aim {
            type_tag,
            flags: reader.u32()?,
            target: reader.vec3()?,
            twist: reader.f32()?,
        },
        0x4000_0000 => CgfxCameraView::LookAt {
            type_tag,
            flags: reader.u32()?,
            target: reader.vec3()?,
            up: reader.vec3()?,
        },
        0x2000_0000 => CgfxCameraView::Rotate {
            type_tag,
            inherit_rotation: reader.u32()? != 0,
            rotation: reader.vec3()?,
        },
        _ => CgfxCameraView::Unknown { type_tag, offset },
    })
}

fn parse_cgfx_camera_projection(data: &[u8], offset: usize) -> Result<CgfxCameraProjection> {
    let mut reader = Reader::new(data, offset);
    let type_tag = reader.u32()?;
    let near = reader.f32()?;
    let far = reader.f32()?;
    Ok(match type_tag {
        0x2000_0000 => CgfxCameraProjection::Perspective {
            type_tag,
            near,
            far,
            aspect_ratio: reader.f32()?,
            vertical_fov: reader.f32()?,
        },
        0x4000_0000 | 0x8000_0000 => {
            let aspect_ratio = reader.f32()?;
            let height = reader.f32()?;
            let center = [reader.f32()?, reader.f32()?];
            if type_tag == 0x4000_0000 {
                CgfxCameraProjection::Orthogonal {
                    type_tag,
                    near,
                    far,
                    aspect_ratio,
                    height,
                    center,
                }
            } else {
                CgfxCameraProjection::Frustum {
                    type_tag,
                    near,
                    far,
                    aspect_ratio,
                    height,
                    center,
                }
            }
        }
        _ => CgfxCameraProjection::Unknown { type_tag, offset },
    })
}

fn parse_cgfx_lut_reference(data: &[u8], offset: usize) -> Result<CgfxLutReference<'_>> {
    let mut reader = Reader::new(data, offset);
    let type_tag = reader.u32()?;
    let sampler_name = optional_relative_string(data, &mut reader)?;
    let table_name = optional_relative_string(data, &mut reader)?;
    let target_offset = reader.relative_offset()?;
    Ok(CgfxLutReference {
        offset,
        type_tag,
        sampler_name,
        table_name,
        target_offset,
    })
}

fn parse_cgfx_fragment_light_lut(data: &[u8], offset: usize) -> Result<CgfxFragmentLightLut<'_>> {
    let mut reader = Reader::new(data, offset);
    let input = reader.u32()?;
    let scale = reader.u32()?;
    let sampler_offset = reader.relative_offset()?;
    let sampler = sampler_offset
        .map(|sampler_offset| parse_cgfx_lut_reference(data, sampler_offset))
        .transpose()?;
    Ok(CgfxFragmentLightLut {
        offset,
        input,
        scale,
        sampler_offset,
        sampler,
    })
}

fn parse_cgfx_light(data: &[u8], offset: usize) -> Result<CgfxLight<'_>> {
    const FRAGMENT: u32 = 0x4000_00a2;
    const HEMISPHERE: u32 = 0x4000_0122;
    const VERTEX: u32 = 0x4000_0222;
    const AMBIENT: u32 = 0x4000_0422;

    let (node, body_offset) = parse_cgfx_node_transform(data, offset)?;
    let mut reader = Reader::new(data, body_offset);
    let enabled = reader.u32()? != 0;
    let body = match node.object_type {
        FRAGMENT => {
            let light_type = reader.u32()?.into();
            let ambient_float = read_vec4(&mut reader)?;
            let diffuse_float = read_vec4(&mut reader)?;
            let specular0_float = read_vec4(&mut reader)?;
            let specular1_float = read_vec4(&mut reader)?;
            let ambient = read_rgba8(&mut reader)?;
            let diffuse = read_rgba8(&mut reader)?;
            let specular0 = read_rgba8(&mut reader)?;
            let specular1 = read_rgba8(&mut reader)?;
            let direction = reader.vec3()?;
            let distance_sampler_offset = reader.relative_offset()?;
            let angle_sampler_offset = reader.relative_offset()?;
            let attenuation_start = reader.f32()?;
            let attenuation_end = reader.f32()?;
            let inverse_attenuation_scale_f20 = reader.u32()?;
            let attenuation_bias_f20 = reader.u32()?;
            let dirty = reader.u32()? != 0;
            let flags = reader.u32()?;
            let distance_sampler = distance_sampler_offset
                .map(|sampler_offset| parse_cgfx_lut_reference(data, sampler_offset))
                .transpose()?;
            let angle_sampler = angle_sampler_offset
                .map(|sampler_offset| parse_cgfx_fragment_light_lut(data, sampler_offset))
                .transpose()?;
            CgfxLightBody::Fragment(Box::new(CgfxFragmentLightBody {
                light_type,
                ambient_float,
                diffuse_float,
                specular0_float,
                specular1_float,
                ambient,
                diffuse,
                specular0,
                specular1,
                direction,
                distance_sampler_offset,
                distance_sampler,
                angle_sampler_offset,
                angle_sampler,
                attenuation_start,
                attenuation_end,
                inverse_attenuation_scale_f20,
                attenuation_bias_f20,
                dirty,
                flags,
            }))
        }
        HEMISPHERE => CgfxLightBody::Hemisphere {
            ground_color: read_vec4(&mut reader)?,
            sky_color: read_vec4(&mut reader)?,
            direction: reader.vec3()?,
            lerp_factor: reader.f32()?,
        },
        VERTEX => CgfxLightBody::Vertex {
            light_type: reader.u32()?.into(),
            ambient: read_vec4(&mut reader)?,
            diffuse: read_vec4(&mut reader)?,
            direction: reader.vec3()?,
            attenuation_constant: reader.f32()?,
            attenuation_linear: reader.f32()?,
            attenuation_quadratic: reader.f32()?,
            attenuation_enabled: reader.f32()?,
            spot_exponent: reader.f32()?,
            spot_cutoff_angle: reader.f32()?,
            flags: reader.u32()?,
        },
        AMBIENT => CgfxLightBody::Ambient {
            color_float: read_vec4(&mut reader)?,
            color: read_rgba8(&mut reader)?,
            dirty: reader.u32()? != 0,
        },
        object_type => CgfxLightBody::Unknown {
            object_type,
            body_offset: reader.position(),
        },
    };
    Ok(CgfxLight {
        node,
        enabled,
        body,
    })
}

fn parse_cgfx_fog(data: &[u8], offset: usize) -> Result<CgfxFog<'_>> {
    let (node, body_offset) = parse_cgfx_node_transform(data, offset)?;
    let mut reader = Reader::new(data, body_offset);
    let color_float = read_vec4(&mut reader)?;
    let fog_buffer_offset = reader.relative_offset()?;
    let data_offset = reader.relative_offset()?;
    let fog_buffer = fog_buffer_offset
        .map(|fog_buffer_offset| {
            let mut buffer_reader = Reader::new(data, fog_buffer_offset);
            let words = (0..137)
                .map(|_| buffer_reader.u32())
                .collect::<Result<Vec<_>>>()?
                .try_into()
                .expect("exactly 137 fog-buffer words");
            Ok(CgfxFogBuffer {
                offset: fog_buffer_offset,
                words,
            })
        })
        .transpose()?;
    let data = data_offset
        .map(|data_offset| {
            let mut data_reader = Reader::new(data, data_offset);
            let type_raw = data_reader.u32()?;
            Ok(CgfxFogData {
                offset: data_offset,
                type_raw,
                updater: type_raw.into(),
                minimum_depth: data_reader.f32()?,
                maximum_depth: data_reader.f32()?,
                density: data_reader.f32()?,
            })
        })
        .transpose()?;
    Ok(CgfxFog {
        node,
        color_float,
        fog_buffer_offset,
        fog_buffer,
        data_offset,
        data,
    })
}

fn parse_cgfx_scene_references<'a>(
    data: &'a [u8],
    count: u32,
    offset: Option<usize>,
) -> Result<Vec<CgfxSceneReference<'a>>> {
    if count == 0 {
        return Ok(Vec::new());
    }
    pointer_table(data, count, offset)?
        .into_iter()
        .map(|offset| {
            let mut reader = Reader::new(data, offset);
            let slot_index = reader.u32()?;
            let name = c_string(data, required_relative(&mut reader)?)?;
            let padding = reader.u32()?;
            Ok(CgfxSceneReference {
                offset,
                slot_index,
                name,
                padding,
            })
        })
        .collect()
}

fn parse_cgfx_scene_light_sets<'a>(
    data: &'a [u8],
    count: u32,
    offset: Option<usize>,
) -> Result<Vec<CgfxSceneLightSet<'a>>> {
    pointer_table(data, count, offset)?
        .into_iter()
        .map(|offset| {
            let mut reader = Reader::new(data, offset);
            let slot_index = reader.u32()?;
            let light_count = reader.u32()?;
            let light_reference_offset = reader.relative_offset()?;
            Ok(CgfxSceneLightSet {
                offset,
                slot_index,
                light_reference_offset,
                lights: parse_cgfx_scene_references(data, light_count, light_reference_offset)?,
            })
        })
        .collect()
}

fn parse_cgfx_scene(data: &[u8], offset: usize) -> Result<CgfxScene<'_>> {
    let mut reader = Reader::new(data, offset);
    let object_type = reader.u32()?;
    let magic: [u8; 4] = reader
        .bytes(4)?
        .try_into()
        .expect("four-byte revision-header magic");
    let revision = reader.u32()?;
    let name = c_string(data, required_relative(&mut reader)?)?;
    let user_data_count = reader.u32()?;
    let user_data_offset = reader.relative_offset()?;
    let camera_count = reader.u32()?;
    let camera_reference_offset = reader.relative_offset()?;
    let light_set_count = reader.u32()?;
    let light_set_offset = reader.relative_offset()?;
    let fog_count = reader.u32()?;
    let fog_reference_offset = reader.relative_offset()?;
    Ok(CgfxScene {
        offset,
        object_type,
        magic,
        revision,
        name,
        user_data_count,
        user_data_offset,
        camera_reference_offset,
        cameras: parse_cgfx_scene_references(data, camera_count, camera_reference_offset)?,
        light_set_offset,
        light_sets: parse_cgfx_scene_light_sets(data, light_set_count, light_set_offset)?,
        fog_reference_offset,
        fogs: parse_cgfx_scene_references(data, fog_count, fog_reference_offset)?,
    })
}

fn parse_model(data: &[u8], offset: usize) -> Result<CgfxModel<'_>> {
    let mut reader = Reader::new(data, offset);
    let flags = reader.u32()?;
    let has_skeleton = flags & 0x80 != 0;
    expect_magic(&mut reader, b"CMDL", "CMDL")?;
    let revision = reader.u32()?;
    let name = c_string(data, required_relative(&mut reader)?)?;
    let user_data_count = reader.u32()?;
    let user_data_offset = reader.relative_offset()?;
    reader.u32()?;
    let branch_flags = reader.u32()?;
    let child_count = reader.u32()?;
    reader.u32()?;
    let animation_count = reader.u32()?;
    let animation_offset = reader.relative_offset()?;
    let animation_groups = optional_dictionary(
        data,
        ResourceKind::Scenes,
        animation_count,
        animation_offset,
    )?;
    let scale = reader.vec3()?;
    let rotation = reader.vec3()?;
    let translation = reader.vec3()?;
    let local_matrix = reader.matrix_4x3()?;
    let world_matrix = reader.matrix_4x3()?;
    let object_count = reader.u32()?;
    let object_table = reader.relative_offset()?;
    let material_count = reader.u32()?;
    let material_dictionary = reader.relative_offset()?;
    let material_dictionary = optional_dictionary(
        data,
        ResourceKind::Materials,
        material_count,
        material_dictionary,
    )?;
    let shape_count = reader.u32()?;
    let shape_table = reader.relative_offset()?;
    let object_node_count = reader.u32()?;
    let object_node_dictionary = reader.relative_offset()?;
    let object_nodes = optional_dictionary(
        data,
        ResourceKind::Scenes,
        object_node_count,
        object_node_dictionary,
    )?;
    let object_node_values = object_nodes
        .entries
        .iter()
        .map(|entry| parse_object_node(data, entry.data_offset))
        .collect::<Result<Vec<_>>>()?;
    let model_flags = reader.u32()?;
    let cull_mode = reader.u32()?;
    let layer_id = reader.u32()?;
    let skeleton_offset = if has_skeleton {
        reader.relative_offset()?
    } else {
        None
    };

    let materials = material_dictionary
        .entries
        .iter()
        .map(|entry| parse_material(data, entry.data_offset))
        .collect::<Result<_>>()?;
    let shapes = pointer_table(data, shape_count, shape_table)?
        .into_iter()
        .map(|offset| parse_shape(data, offset))
        .collect::<Result<_>>()?;
    let objects = pointer_table(data, object_count, object_table)?
        .into_iter()
        .map(|offset| parse_object(data, offset))
        .collect::<Result<_>>()?;
    let skeleton = skeleton_offset
        .map(|skeleton_offset| parse_skeleton(data, skeleton_offset))
        .transpose()?;

    Ok(CgfxModel {
        offset,
        flags,
        revision,
        name,
        user_data_count,
        user_data_offset,
        branch_visible: branch_flags & 1 != 0,
        child_count,
        animation_groups,
        scale,
        rotation,
        translation,
        local_matrix,
        world_matrix,
        materials,
        shapes,
        objects,
        object_nodes,
        object_node_values,
        visible: model_flags & 1 != 0,
        non_uniform_scalable: model_flags & 0x100 != 0,
        cull_mode,
        layer_id,
        skeleton_offset,
        skeleton,
    })
}

fn parse_object_node(data: &[u8], offset: usize) -> Result<CgfxObjectNode<'_>> {
    let mut reader = Reader::new(data, offset);
    let name = c_string(data, required_relative(&mut reader)?)?;
    let visible = reader.u32()? == 1;
    Ok(CgfxObjectNode {
        offset,
        name,
        visible,
    })
}

fn parse_material(data: &[u8], offset: usize) -> Result<CgfxMaterial<'_>> {
    let mut reader = Reader::new(data, offset);
    let flags = reader.u32()?;
    expect_magic(&mut reader, b"MTOB", "MTOB")?;
    let revision = reader.u32()?;
    let name = c_string(data, required_relative(&mut reader)?)?;
    reader.u32()?;
    reader.relative_offset()?;
    let material_flags = reader.u32()?;
    let texture_coordinate_config = reader.u32()?;
    let translucency_kind = reader.u32()?;
    reader.bytes(11 * 16)?;
    let mut color_values = Vec::with_capacity(11);
    for _ in 0..11 {
        let color = reader.bytes(4)?;
        color_values.push([color[0], color[1], color[2], color[3]]);
    }
    let colors: [[u8; 4]; 11] = color_values
        .try_into()
        .expect("exactly eleven material colors");
    let diffuse_rgba = colors[2];

    let rasterization_flags = reader.u32()?;
    let rasterization_cull_mode = reader.u32()?;
    let polygon_offset_unit = reader.f32()?;
    reader.bytes(12)?;

    let depth_flags = reader.u32()?;
    let depth_commands = PicaCommandStream::parse(data, reader.position(), 4)?;
    reader.bytes(16)?;
    let blend_mode = reader.u32()?;
    reader.bytes(16)?;
    let blend_commands = PicaCommandStream::parse(data, reader.position(), 5)?;
    reader.bytes(20)?;
    reader.u32()?;
    let stencil_commands = PicaCommandStream::parse(data, reader.position(), 4)?;
    reader.bytes(16)?;

    reader.u32()?;
    let mut coordinator_values = Vec::with_capacity(3);
    for _ in 0..3 {
        coordinator_values.push(TextureCoordinator {
            source_coordinate: reader.u32()?,
            projection: reader.u32()?,
            reference_camera: reader.u32()?,
            matrix_mode: reader.u32()?,
            scale: [reader.f32()?, reader.f32()?],
            rotation: reader.f32()?,
            translation: [reader.f32()?, reader.f32()?],
            enabled: reader.u32()? & 1 != 0,
            matrix: reader.matrix_4x3()?,
        });
    }
    let texture_coordinators: [TextureCoordinator; 3] = coordinator_values
        .try_into()
        .expect("exactly three texture coordinators");
    let mapper_offsets = [
        reader.relative_offset()?,
        reader.relative_offset()?,
        reader.relative_offset()?,
        reader.relative_offset()?,
    ];
    let mut mapper_values = Vec::with_capacity(3);
    for (index, mapper_offset) in mapper_offsets.iter().take(3).copied().enumerate() {
        mapper_values.push(
            mapper_offset
                .map(|mapper_offset| parse_texture_mapper(data, mapper_offset, index))
                .transpose()?,
        );
    }
    let texture_mappers: [Option<TextureMapper<'_>>; 3] = mapper_values
        .try_into()
        .expect("exactly three texture mappers");

    // Shader and fragment-shader pointers follow the mapper table.
    reader.relative_offset()?;
    let fragment_shader_offset = reader.relative_offset()?;
    reader.u32()?;
    let shader_parameter_count = reader.u32()?;
    let shader_parameter_table = reader.relative_offset()?;
    if shader_parameter_count != 0 && shader_parameter_table.is_none() {
        return Err(ParseError::new(
            reader.position() - 4,
            ParseErrorKind::InvalidOffset,
        ));
    }
    let light_set_index = reader.i32()?;
    let fog_index = reader.i32()?;
    reader.bytes(14 * 4)?;

    let mut pica_commands = PicaCommandStream::default();
    pica_commands.append(&depth_commands);
    pica_commands.append(&blend_commands);
    pica_commands.append(&stencil_commands);
    for mapper in texture_mappers.iter().flatten() {
        pica_commands.append(&mapper.commands);
    }
    let mut fragment_lighting = crate::FragmentLighting {
        enabled: material_flags & 1 != 0,
        ..Default::default()
    };
    let mut tev_buffer_color = None;
    let mut tev_constant_selectors = [None; 6];
    if let Some(fragment_shader_offset) = fragment_shader_offset {
        let mut fragment = Reader::new(data, fragment_shader_offset);
        let buffer_color = [
            fragment.f32()?,
            fragment.f32()?,
            fragment.f32()?,
            fragment.f32()?,
        ];
        tev_buffer_color =
            Some(buffer_color.map(|channel| (channel.clamp(0.0, 1.0) * 255.0).round() as u8));
        let lighting_flags = fragment.u32()?;
        fragment_lighting.clamp_highlights = lighting_flags & 1 != 0;
        fragment_lighting.geometry_factor0 = lighting_flags & 8 != 0;
        fragment_lighting.geometry_factor1 = lighting_flags & 0x10 != 0;
        fragment.u32()?;
        let fresnel_config = fragment.u32()?;
        fragment_lighting.fresnel_selector = fresnel_config as u8;
        fragment_lighting.bump_texture = fragment.u32()? as u8;
        fragment_lighting.bump_mode = fragment.u32()? as u8;
        fragment_lighting.bump_renormalize = fragment.u32()? & 1 != 0;
        let lighting_table_offset = fragment.relative_offset()?;
        if let Some(lighting_table_offset) = lighting_table_offset {
            parse_cgfx_fragment_lighting(data, lighting_table_offset, &mut fragment_lighting)?;
        }
        fragment_lighting.samplers[0].enabled = lighting_flags & 2 != 0;
        fragment_lighting.samplers[1].enabled = lighting_flags & 4 != 0;
        fragment_lighting.samplers[2].enabled = fresnel_config != 0;
        for sampler in &mut fragment_lighting.samplers[3..] {
            sampler.enabled = lighting_flags & 0x20 != 0;
        }
        for constant_selector in &mut tev_constant_selectors {
            let selector = fragment.u32()?;
            *constant_selector = u8::try_from(selector)
                .ok()
                .filter(|selector| usize::from(*selector) < 11);
            let commands = PicaCommandStream::parse(data, fragment.position(), 6)?;
            pica_commands.append(&commands);
            fragment.bytes(24)?;
        }
        let alpha_commands = PicaCommandStream::parse(data, fragment.position(), 2)?;
        pica_commands.append(&alpha_commands);
        fragment.bytes(2 * 4)?;
        // GfxFragShader ends with its own six-word command block. Besides
        // lighting setup this carries GPUREG_TEXENV_UPDATE_BUFFER, which is
        // required by materials that use the previous-buffer TEV source.
        let fragment_commands = PicaCommandStream::parse(data, fragment.position(), 6)?;
        pica_commands.append(&fragment_commands);
    }
    let mut pica_state = pica_commands.material_state();
    // This field uses NintendoWare's GfxFaceCulling enum, not the raw PICA
    // register encoding. Preserve the established two-sided treatment for
    // FrontFace because converted banner meshes can mix source winding, but
    // do distinguish BackFace: treating its value as PICA front-face culling
    // removes the visible upper faces of horizontal stage meshes.
    pica_state.cull = match rasterization_cull_mode & 0xf {
        0 | 3 => crate::CullMode::None,
        1 | 2 => crate::CullMode::Back,
        value => crate::CullMode::Unknown(value),
    };
    pica_state.depth.enabled = depth_flags & 1 != 0;
    pica_state.depth.write_enabled = depth_flags & 2 != 0;
    if let Some(tev_buffer_color) = tev_buffer_color {
        pica_state.tev_buffer_color = tev_buffer_color;
    }
    Ok(CgfxMaterial {
        offset,
        flags,
        revision,
        name,
        material_flags,
        texture_coordinate_config,
        translucency_kind,
        rasterization_flags,
        rasterization_cull_mode,
        polygon_offset_unit,
        depth_flags,
        blend_mode,
        colors,
        diffuse_rgba,
        texture_coordinators,
        texture_mappers,
        light_set_index,
        fog_index,
        tev_constant_selectors,
        pica_commands,
        pica_state,
        fragment_lighting,
    })
}

fn parse_cgfx_fragment_lighting<'a>(
    data: &'a [u8],
    offset: usize,
    lighting: &mut crate::FragmentLighting<'a>,
) -> Result<()> {
    let mut reader = Reader::new(data, offset);
    let mut offsets = Vec::with_capacity(6);
    for _ in 0..6 {
        offsets.push(reader.relative_offset()?);
    }
    // CGFX stores R/G/B/D0/D1/Fresnel; expose D0/D1/Fresnel/R/G/B.
    for (source, destination) in [3, 4, 5, 0, 1, 2].into_iter().enumerate() {
        let Some(sampler_offset) = offsets[source] else {
            continue;
        };
        let mut sampler = Reader::new(data, sampler_offset);
        lighting.samplers[destination].input = sampler.u32()? as u8;
        lighting.samplers[destination].scale = sampler.u32()? as u8;
        let Some(data_offset) = sampler.relative_offset()? else {
            continue;
        };
        let mut sampler_data = Reader::new(data, data_offset);
        sampler_data.u32()?;
        lighting.samplers[destination].table_name = sampler_data
            .relative_offset()?
            .map(|offset| c_string(data, offset))
            .transpose()?;
        lighting.samplers[destination].sampler_name = sampler_data
            .relative_offset()?
            .map(|offset| c_string(data, offset))
            .transpose()?;
    }
    Ok(())
}

fn parse_texture_mapper(data: &[u8], offset: usize, unit: usize) -> Result<TextureMapper<'_>> {
    let mut reader = Reader::new(data, offset);
    let flags = reader.u32()?;
    reader.u32()?;
    let texture_header_offset = reader.relative_offset()?;
    let sampler_offset = reader.relative_offset()?;
    let commands = PicaCommandStream::parse(data, reader.position(), 13)?;
    let texture_name = texture_header_offset
        .map(|header| {
            let mut name_reader = Reader::new(data, header + 0x18);
            let name_offset = required_relative(&mut name_reader)?;
            c_string(data, name_offset)
        })
        .transpose()?;
    let lod_bias = sampler_offset
        .map(|sampler| {
            let mut sampler_reader = Reader::new(data, sampler);
            sampler_reader.bytes(16)?;
            sampler_reader.f32()
        })
        .transpose()?
        .unwrap_or_default();
    // Unit-specific registers are retained verbatim in `commands`.
    let _ = unit;
    Ok(TextureMapper {
        offset,
        flags,
        texture_name,
        lod_bias,
        commands,
    })
}

fn parse_skeleton(data: &[u8], offset: usize) -> Result<CgfxSkeleton<'_>> {
    let mut reader = Reader::new(data, offset);
    let flags = reader.u32()?;
    expect_magic(&mut reader, b"SOBJ", "SOBJ")?;
    let revision = reader.u32()?;
    let name = c_string(data, required_relative(&mut reader)?)?;
    reader.u32()?;
    reader.u32()?;
    let bone_count = reader.u32()?;
    let bone_dictionary_offset = reader.relative_offset()?;
    let bones_dictionary = optional_dictionary(
        data,
        ResourceKind::Scenes,
        bone_count,
        bone_dictionary_offset,
    )?;
    let root_bone_offset = reader.relative_offset()?;
    let scaling_rule = reader.u32()?;
    // NintendoWare stores this as bit 1 of the skeleton flags word. Bit 0 is
    // reserved; treating it as the enable bit silently disabled translation
    // animation on ordinary CGFX skeletons (whose value is typically 2).
    let translate_animation_enabled = reader.u32()? & 2 != 0;
    let bones = bones_dictionary
        .entries
        .iter()
        .map(|entry| parse_bone(data, entry.data_offset))
        .collect::<Result<_>>()?;
    Ok(CgfxSkeleton {
        offset,
        flags,
        revision,
        name,
        root_bone_offset,
        scaling_rule,
        translate_animation_enabled,
        bones,
    })
}

fn parse_bone(data: &[u8], offset: usize) -> Result<CgfxBone<'_>> {
    let mut reader = Reader::new(data, offset);
    let name = c_string(data, required_relative(&mut reader)?)?;
    let flags = reader.u32()?;
    let id = reader.u32()?;
    let parent_id = reader.i32()?;
    let parent_offset = reader.i32()?;
    let child_offset = reader.i32()?;
    let previous_sibling_offset = reader.i32()?;
    let next_sibling_offset = reader.i32()?;
    let scale = reader.vec3()?;
    let rotation = reader.vec3()?;
    let translation = reader.vec3()?;
    let local_matrix = reader.matrix_4x3()?;
    let world_matrix = reader.matrix_4x3()?;
    let inverse_bind_matrix = reader.matrix_4x3()?;
    let billboard_mode = reader.i32()?;
    let user_data_count = reader.u32()?;
    let user_data_offset = reader.relative_offset()?;
    Ok(CgfxBone {
        offset,
        name,
        flags,
        id,
        parent_id,
        parent_offset,
        child_offset,
        previous_sibling_offset,
        next_sibling_offset,
        scale,
        rotation,
        translation,
        local_matrix,
        world_matrix,
        inverse_bind_matrix,
        billboard_mode,
        segment_scale_compensate: flags & 0x20 != 0,
        user_data_count,
        user_data_offset,
    })
}

fn parse_shape(data: &[u8], offset: usize) -> Result<CgfxShape<'_>> {
    let mut reader = Reader::new(data, offset);
    let flags = reader.u32()?;
    expect_magic(&mut reader, b"SOBJ", "SOBJ")?;
    let revision = reader.u32()?;
    let name = c_string(data, required_relative(&mut reader)?)?;
    reader.u32()?;
    reader.relative_offset()?;
    reader.u32()?;
    let bounding_box_offset = reader.relative_offset()?;
    let position_offset = reader.vec3()?;
    let face_count = reader.u32()?;
    let face_table = reader.relative_offset()?;
    reader.u32()?;
    let vertex_count = reader.u32()?;
    let vertex_table = reader.relative_offset()?;
    let blend_shape_offset = reader.relative_offset()?;
    let vertex_pointers = pointer_table(data, vertex_count, vertex_table)?;
    let vertex_buffers = vertex_pointers
        .iter()
        .copied()
        .filter_map(|offset| match vertex_buffer_kind(data, offset) {
            Some(0x4000_0001) => Some(parse_planar_vertex_buffer(data, offset)),
            Some(0x4000_0002) => Some(parse_vertex_buffer(data, offset)),
            _ => None,
        })
        .collect::<Result<_>>()?;
    let fixed_attributes = vertex_pointers
        .iter()
        .copied()
        .filter(|offset| vertex_buffer_kind(data, *offset) == Some(0x8000_0000))
        .map(|offset| parse_fixed_vertex_attribute(data, offset))
        .collect::<Result<_>>()?;
    let face_groups = pointer_table(data, face_count, face_table)?
        .into_iter()
        .map(|offset| parse_face_group(data, offset))
        .collect::<Result<_>>()?;
    Ok(CgfxShape {
        offset,
        flags,
        revision,
        name,
        position_offset,
        bounding_box_offset,
        vertex_buffers,
        fixed_attributes,
        face_groups,
        blend_shape_offset,
    })
}

fn vertex_buffer_kind(data: &[u8], offset: usize) -> Option<u32> {
    let end = offset.checked_add(4)?;
    Some(u32::from_le_bytes(data.get(offset..end)?.try_into().ok()?))
}

fn parse_fixed_vertex_attribute(data: &[u8], offset: usize) -> Result<FixedVertexAttribute> {
    let mut reader = Reader::new(data, offset);
    reader.u32()?;
    let semantic = reader.u32()?.into();
    reader.u32()?;
    let data_type = (reader.u32()? & 0xf).into();
    let component_count = reader.u32()?;
    reader.f32()?;
    let value_count = reader.u32()?;
    let value_offset = reader.relative_offset()?;
    let mut value = [0.0; 4];
    if let Some(value_offset) = value_offset {
        let mut values = Reader::new(data, value_offset);
        for component in value.iter_mut().take(value_count.min(4) as usize) {
            *component = values.f32()?;
        }
    }
    Ok(FixedVertexAttribute {
        offset,
        semantic,
        data_type,
        component_count,
        value,
    })
}

// A shape may supply one tightly packed stream per attribute (no interleaved group).
fn parse_planar_vertex_buffer(data: &[u8], offset: usize) -> Result<VertexBuffer<'_>> {
    let mut attribute = parse_vertex_attribute(data, offset)?;
    let width = match attribute.data_type {
        VertexDataType::SignedByte | VertexDataType::UnsignedByte => 1,
        VertexDataType::SignedShort => 2,
        VertexDataType::Float => 4,
        VertexDataType::Unknown(_) => 0,
    };
    let stride = width * attribute.component_count.clamp(1, 4);
    let data_offset = attribute.stream_offset.unwrap_or(data.len());
    let bytes = slice(data, data_offset, attribute.stream_length as usize)?;
    attribute.byte_offset = 0; // the attribute begins each vertex in this stream
    Ok(VertexBuffer {
        offset, flags: attribute.flags, buffer_object: attribute.buffer_object,
        location_flags: attribute.location_flags, stride, data_offset,
        data: if stride != 0 { bytes } else { &[] }, attributes: vec![attribute],
    })
}

fn parse_vertex_buffer(data: &[u8], offset: usize) -> Result<VertexBuffer<'_>> {
    let mut reader = Reader::new(data, offset);
    let flags = reader.u32()?;
    reader.u32()?;
    reader.u32()?;
    let buffer_object = reader.u32()?;
    let location_flags = reader.u32()?;
    let data_length = reader.u32()? as usize;
    let data_offset = required_relative(&mut reader)?;
    reader.u32()?;
    reader.u32()?;
    let stride = reader.u32()?;
    let attribute_count = reader.u32()?;
    let attribute_table = reader.relative_offset()?;
    let attributes = pointer_table(data, attribute_count, attribute_table)?
        .into_iter()
        .map(|offset| parse_vertex_attribute(data, offset))
        .collect::<Result<_>>()?;
    Ok(VertexBuffer {
        offset,
        flags,
        buffer_object,
        location_flags,
        stride,
        data_offset,
        data: slice(data, data_offset, data_length)?,
        attributes,
    })
}

fn parse_vertex_attribute(data: &[u8], offset: usize) -> Result<VertexAttribute> {
    let mut reader = Reader::new(data, offset);
    let flags = reader.u32()?;
    let semantic = reader.u32()?.into();
    let interleaving = reader.u32()?;
    let buffer_object = reader.u32()?;
    let location_flags = reader.u32()?;
    let stream_length = reader.u32()?;
    let stream_offset = reader.relative_offset()?;
    reader.u32()?;
    reader.u32()?;
    let data_type = (reader.u32()? & 0xF).into();
    let component_count = reader.u32()?;
    let scale = reader.f32()?;
    let byte_offset = reader.u32()?;
    Ok(VertexAttribute {
        offset,
        flags,
        semantic,
        interleaving,
        buffer_object,
        location_flags,
        stream_length,
        stream_offset,
        data_type,
        component_count,
        scale,
        byte_offset,
    })
}

fn parse_face_group(data: &[u8], offset: usize) -> Result<FaceGroup<'_>> {
    let mut reader = Reader::new(data, offset);
    let node_count = reader.u32()?;
    let node_offset = reader.relative_offset()?;
    let skinning_mode = reader.u32()?.into();
    let face_header_count = reader.u32()?;
    let face_header_table = reader.relative_offset()?;
    let bone_nodes = match node_offset {
        Some(node_offset) => {
            let mut nodes = Reader::new(data, node_offset);
            (0..node_count)
                .map(|_| nodes.u32())
                .collect::<Result<Vec<_>>>()?
        }
        None if node_count == 0 => Vec::new(),
        None => return Err(ParseError::new(offset + 4, ParseErrorKind::InvalidOffset)),
    };
    let face_headers = pointer_table(data, face_header_count, face_header_table)?;
    let face_header = *face_headers
        .first()
        .ok_or_else(|| ParseError::new(offset, ParseErrorKind::InvalidValue("face header")))?;
    let mut header = Reader::new(data, face_header);
    let descriptor_count = header.u32()?;
    let descriptor_table = header.relative_offset()?;
    header.bytes(12)?;
    let descriptors = pointer_table(data, descriptor_count, descriptor_table)?;
    let descriptor = *descriptors.first().ok_or_else(|| {
        ParseError::new(face_header, ParseErrorKind::InvalidValue("face descriptor"))
    })?;
    let mut descriptor_reader = Reader::new(data, descriptor);
    let format_flags = descriptor_reader.u32()?;
    descriptor_reader.u32()?;
    let index_length = descriptor_reader.u32()? as usize;
    let index_data_offset = required_relative(&mut descriptor_reader)?;
    let index_format = if format_flags & 2 != 0 {
        IndexFormat::U16
    } else {
        IndexFormat::U8
    };
    Ok(FaceGroup {
        offset,
        bone_nodes,
        skinning_mode,
        index_format,
        index_data_offset,
        index_data: slice(data, index_data_offset, index_length)?,
    })
}

fn parse_object(data: &[u8], offset: usize) -> Result<CgfxObject<'_>> {
    let mut reader = Reader::new(data, offset);
    let flags = reader.u32()?;
    expect_magic(&mut reader, b"SOBJ", "SOBJ")?;
    let revision = reader.u32()?;
    let name = c_string(data, required_relative(&mut reader)?)?;
    reader.u32()?;
    reader.relative_offset()?;
    let shape_index = reader.u32()?;
    let material_index = reader.u32()?;
    let owner_model_offset = reader.relative_offset()?;
    let visible = reader.u8()? & 1 != 0;
    let render_priority = reader.u8()?;
    let visibility_node_index = reader.u16()?;
    let primitive_index = reader.u16()?;
    Ok(CgfxObject {
        offset,
        flags,
        revision,
        name,
        shape_index,
        material_index,
        owner_model_offset,
        visible,
        render_priority,
        visibility_node_index,
        primitive_index,
    })
}

fn pointer_table(data: &[u8], count: u32, offset: Option<usize>) -> Result<Vec<usize>> {
    match (count, offset) {
        (0, _) => Ok(Vec::new()),
        (_, Some(offset)) => {
            let mut reader = Reader::new(data, offset);
            (0..count).map(|_| required_relative(&mut reader)).collect()
        }
        (_, None) => Err(ParseError::new(0, ParseErrorKind::InvalidOffset)),
    }
}

fn optional_dictionary<'a>(
    data: &'a [u8],
    kind: ResourceKind,
    count: u32,
    offset: Option<usize>,
) -> Result<ResourceDictionary<'a>> {
    match (count, offset) {
        (0, _) => Ok(ResourceDictionary::empty(kind, count, offset)),
        (_, Some(offset)) => parse_dictionary(data, kind, count, offset),
        (_, None) => Err(ParseError::new(0, ParseErrorKind::InvalidOffset)),
    }
}

fn required_relative(reader: &mut Reader<'_>) -> Result<usize> {
    let field = reader.position();
    reader
        .relative_offset()?
        .ok_or_else(|| ParseError::new(field, ParseErrorKind::InvalidOffset))
}

fn expect_magic(reader: &mut Reader<'_>, magic: &[u8], label: &'static str) -> Result<()> {
    let offset = reader.position();
    if reader.bytes(magic.len())? != magic {
        return Err(ParseError::new(
            offset,
            ParseErrorKind::InvalidMagic { expected: label },
        ));
    }
    Ok(())
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn parses_kid_icarus_multi_segment_color_animation() {
        let cgfx = parse_cgfx(include_bytes!("../../../kid_icarus_cgfx/entry_10.cgfx")).unwrap();
        let animation = cgfx
            .animations()
            .unwrap()
            .into_iter()
            .find(|animation| animation.name == "USA_EN")
            .unwrap();
        assert_eq!(animation.tracks.len(), 6);
        let track = animation
            .tracks
            .iter()
            .find(|track| track.name.ends_with("Constant1"))
            .unwrap();
        let AnimationTrackData::Material { values, .. } = &track.data else {
            panic!("expected a material color track");
        };
        assert!(
            values[..3].iter().all(|value| {
                matches!(value, AnimatedValue::Curve(curve) if curve.keys.len() > 3)
            })
        );
        assert_eq!(values[3], AnimatedValue::Absent);
    }

    #[test]
    fn parses_animal_crossing_fixed_vertex_color() {
        let cgfx = parse_cgfx(include_bytes!(
            "../../../animal_crossing_new_leaf_cgfx/entry_00.cgfx"
        ))
        .unwrap();
        let model = &cgfx.models().unwrap()[0];

        for shape_index in [2, 3] {
            let fixed = &model.shapes[shape_index].fixed_attributes;
            assert_eq!(fixed.len(), 1);
            assert_eq!(fixed[0].semantic, VertexSemantic::Color);
            assert_eq!(fixed[0].component_count, 4);
            assert_eq!(fixed[0].value, [1.0, 1.0, 1.0, 0.0]);
        }
    }

    #[test]
    fn parses_animal_crossing_fragment_shader_buffer_commands() {
        let cgfx = parse_cgfx(include_bytes!(
            "../../../animal_crossing_new_leaf_cgfx/entry_00.cgfx"
        ))
        .unwrap();
        let model = &cgfx.models().unwrap()[0];
        let body = model
            .materials
            .iter()
            .find(|material| material.name == "b0")
            .unwrap();
        let cloth = model
            .materials
            .iter()
            .find(|material| material.name == "cloth")
            .unwrap();

        assert_eq!(body.pica_state.tev_buffer_update_rgb, 2);
        assert_eq!(cloth.pica_state.tev_buffer_update_rgb, 1);
        assert_eq!(body.pica_state.tev_buffer_update_alpha, 0);
        assert_eq!(cloth.pica_state.tev_buffer_update_alpha, 0);
    }

    #[test]
    fn parses_animal_crossing_material_light_sets() {
        let cgfx = parse_cgfx(include_bytes!(
            "../../../animal_crossing_new_leaf_cgfx/entry_00.cgfx"
        ))
        .unwrap();
        let model = &cgfx.models().unwrap()[0];
        let ground = model
            .materials
            .iter()
            .find(|material| material.name == "m_ground")
            .unwrap();
        let character = model
            .materials
            .iter()
            .find(|material| material.name == "b0")
            .unwrap();

        assert_eq!(character.light_set_index, 0);
        assert_eq!(ground.light_set_index, 1);
        assert_eq!(ground.rasterization_cull_mode, 1);
        assert_eq!(ground.pica_state.cull, crate::CullMode::Back);
    }

    const BANNER: &[u8] = include_bytes!("../../../banner_cgfx/entry_10.cgfx");
    const FATES_BANNER: &[u8] = include_bytes!("../../../fates_cgfx/entry_00.cgfx");
    const AWAKENING_BANNER: &[u8] = include_bytes!("../../../awakening_cgfx/entry_00.cgfx");
    const ACTIVITY_LOG_ENGLISH: &[u8] = include_bytes!("../../../activity_log_cgfx/entry_01.cgfx");

    #[test]
    fn rejects_unknown_magic() {
        let error = parse_cgfx(b"nope").unwrap_err();
        assert_eq!(error.offset, 0);
    }

    #[test]
    fn parses_cube_texture_faces() {
        let cgfx = parse_cgfx(AWAKENING_BANNER).unwrap();
        let texture = cgfx
            .textures()
            .unwrap()
            .into_iter()
            .find(|texture| texture.name == "COMMON4")
            .unwrap();
        let faces = texture.cube_faces.unwrap();

        assert_eq!(texture.object_type & 0xff, 9);
        assert_eq!((texture.width, texture.height), (16, 16));
        assert_eq!(texture.data.len(), 128);
        assert!(faces.iter().all(|face| {
            face.width == 16
                && face.height == 16
                && face.data.len() == 128
                && face.bits_per_pixel == 4
        }));
        assert_eq!(faces[1].data_offset - faces[0].data_offset, 128);
    }

    #[test]
    fn parses_awakening_tev_selectors_before_their_stage_commands() {
        let cgfx = parse_cgfx(AWAKENING_BANNER).unwrap();
        let model = &cgfx.models().unwrap()[0];
        let logo = model
            .materials
            .iter()
            .find(|material| material.name == "logoA_mat")
            .unwrap();

        // Stage two composites the dark Constant2 text over the Constant0
        // cream glow. Reading selectors after each command block shifts this
        // value onto stage one, where that operand is unused.
        assert_eq!(
            logo.tev_constant_selectors,
            [Some(0), Some(0), Some(2), Some(0), Some(0), Some(0)]
        );
        assert_eq!(logo.colors[7], [31, 26, 23, 255]);
    }

    #[test]
    fn parses_empty_data_section() {
        let mut bytes = Vec::new();
        bytes.extend_from_slice(b"CGFX");
        bytes.extend_from_slice(&CGFX_BOM.to_le_bytes());
        bytes.extend_from_slice(&20u16.to_le_bytes());
        bytes.extend_from_slice(&0u32.to_le_bytes());
        bytes.extend_from_slice(&148u32.to_le_bytes());
        bytes.extend_from_slice(&1u32.to_le_bytes());
        bytes.extend_from_slice(b"DATA");
        bytes.extend_from_slice(&128u32.to_le_bytes());
        bytes.resize(148, 0);

        let cgfx = parse_cgfx(&bytes).expect("minimal CGFX should parse");
        assert_eq!(cgfx.sections.len(), 1);
        assert_eq!(cgfx.sections[0].magic, *b"DATA");
        assert_eq!(cgfx.data_section.dictionaries.len(), 16);
        assert!(
            cgfx.data_section
                .dictionaries
                .iter()
                .all(|dictionary| dictionary.entries.is_empty())
        );
    }

    #[test]
    fn preserves_old_emitter_slot_and_new_fog_animation_slot() {
        let old = resource_table_fixture(false, ResourceKind::Emitters);
        let old = parse_cgfx(&old).unwrap();
        assert_eq!(old.dictionary(ResourceKind::Emitters).entries.len(), 1);
        assert!(
            old.dictionary(ResourceKind::FogAnimations)
                .entries
                .is_empty()
        );
        assert_eq!(old.emitters().unwrap()[0].body, &[0x11, 0x22, 0x33, 0x44]);

        let new_fog = resource_table_fixture(true, ResourceKind::FogAnimations);
        let new_fog = parse_cgfx(&new_fog).unwrap();
        assert_eq!(
            new_fog
                .dictionary(ResourceKind::FogAnimations)
                .entries
                .len(),
            1
        );
        assert!(
            new_fog
                .dictionary(ResourceKind::Emitters)
                .entries
                .is_empty()
        );

        let new_emitter = resource_table_fixture(true, ResourceKind::Emitters);
        let new_emitter = parse_cgfx(&new_emitter).unwrap();
        assert_eq!(
            new_emitter.dictionary(ResourceKind::Emitters).entries.len(),
            1
        );
        assert!(
            new_emitter
                .dictionary(ResourceKind::FogAnimations)
                .entries
                .is_empty()
        );
    }

    #[test]
    fn parses_banner_skeleton_and_animation_bodies() {
        let cgfx = parse_cgfx(BANNER).unwrap();
        let models = cgfx.models().unwrap();
        let skeleton = models[0].skeleton.as_ref().unwrap();
        assert_eq!(skeleton.bones.len(), 2);
        assert_eq!(skeleton.bones[1].parent_id, 0);
        assert!(skeleton.translate_animation_enabled);

        let animations = cgfx.animations().unwrap();
        let skeletal = animations
            .iter()
            .find(|animation| animation.kind == ResourceKind::SkeletalAnimations)
            .unwrap();
        assert!(matches!(
            skeletal.tracks[0].data,
            AnimationTrackData::Transform { .. }
        ));
        let AnimationTrackData::Transform {
            rotation,
            translation,
            ..
        } = &skeletal.tracks[0].data
        else {
            unreachable!()
        };
        assert_eq!(rotation[0], AnimatedValue::Absent);
        assert_eq!(rotation[1], AnimatedValue::Absent);
        assert!(matches!(rotation[2], AnimatedValue::Curve(_)));
        assert!(
            translation
                .iter()
                .all(|value| *value == AnimatedValue::Absent)
        );
        let material = animations
            .iter()
            .find(|animation| animation.kind == ResourceKind::MaterialAnimations)
            .unwrap();
        assert_eq!(material.tracks.len(), 2);
        assert!(matches!(
            material.tracks[0].data,
            AnimationTrackData::Material {
                target: MaterialAnimationTarget::TextureRotation(1),
                ..
            }
        ));
    }

    #[test]
    fn parses_euler_transform_scale_slots() {
        let mut bytes = vec![0; 40];
        for (component, value) in [0.1, 0.2, 0.3].into_iter().enumerate() {
            put_f32(&mut bytes, component * 4, value);
        }
        let flags = (0x40 | 0x80 | 0x100) | 0x03f8_0000;
        let data = parse_cgfx_transform(&bytes, &mut Reader::new(&bytes, 0), flags).unwrap();
        let AnimationTrackData::Transform {
            scale,
            rotation,
            translation,
        } = data
        else {
            panic!("expected an Euler transform");
        };
        assert_eq!(
            *scale,
            [
                AnimatedValue::Constant(0.1),
                AnimatedValue::Constant(0.2),
                AnimatedValue::Constant(0.3),
            ]
        );
        assert!(rotation.iter().all(|value| *value == AnimatedValue::Absent));
        assert!(
            translation
                .iter()
                .all(|value| *value == AnimatedValue::Absent)
        );
    }

    #[test]
    fn parses_unified_hermite48_without_consuming_a_frame_scale() {
        let mut bytes = vec![0; 64];
        put_f32(&mut bytes, 4, 10.0);
        put_u32(&mut bytes, 12, 4);
        put_u32(&mut bytes, 16, 1);
        put_u32(&mut bytes, 20, 4);
        put_f32(&mut bytes, 28, 10.0);
        put_u32(&mut bytes, 32, (4 << 5) | 8);
        put_u32(&mut bytes, 36, 2);
        put_f32(&mut bytes, 40, 0.1);
        put_f32(&mut bytes, 44, 0.01);
        put_f32(&mut bytes, 48, 0.1);
        bytes[58..60].copy_from_slice(&320u16.to_le_bytes());
        bytes[60..62].copy_from_slice(&90u16.to_le_bytes());

        let curve = parse_cgfx_curve(&bytes, 0).unwrap();
        assert_eq!(curve.keys.len(), 2);
        assert_eq!(curve.keys[0].frame, 0.0);
        assert!((curve.keys[0].value - 0.1).abs() < 1e-6);
        assert_eq!(curve.keys[1].frame, 10.0);
        assert!((curve.keys[1].value - 1.0).abs() < 1e-6);
    }

    #[test]
    fn parses_activity_log_discrete_walking_texture_track() {
        let cgfx = parse_cgfx(ACTIVITY_LOG_ENGLISH).unwrap();
        let material = cgfx
            .animations()
            .unwrap()
            .into_iter()
            .find(|animation| animation.kind == ResourceKind::MaterialAnimations)
            .unwrap();
        let track = material
            .tracks
            .iter()
            .find(|track| track.name.contains("l_mt_03") && track.name.ends_with(".Texture"))
            .unwrap();
        let AnimationTrackData::MaterialTexture {
            unit,
            value,
            texture_names,
        } = &track.data
        else {
            panic!("walking texture track was not decoded");
        };
        assert_eq!(*unit, 0);
        assert_eq!(texture_names, &["TEX3", "TEX4"]);
        let AnimatedValue::Curve(curve) = value else {
            panic!("texture selector was not decoded as a curve");
        };
        assert_eq!(curve.interpolation, Interpolation::Step);
        assert_eq!(curve.keys.len(), 13);
        assert_eq!(curve.keys[0].value, 0.0);
        assert_eq!(curve.keys[1].value, 1.0);
    }

    #[test]
    fn parses_fates_lookup_tables_and_sparse_material_animation() {
        let cgfx = parse_cgfx(FATES_BANNER).unwrap();
        let tables = cgfx.lookup_tables().unwrap();
        assert_eq!(tables.len(), 1);
        assert_eq!(tables[0].name, "LUT");
        assert_eq!(tables[0].samplers.len(), 2);
        assert_eq!(tables[0].samplers[0].flags, 0x8000_0000);
        assert_eq!(tables[0].samplers[0].name, "LookupTable_MAIN");
        assert!(tables[0].samplers[0].is_absolute);
        assert_eq!(tables[0].samplers[1].name, "LookupTable_RIM");

        let animations = cgfx.animations().unwrap();
        let AnimationTrackData::Material { target, values } = &animations[0].tracks[0].data else {
            panic!("expected a material animation");
        };
        assert_eq!(*target, MaterialAnimationTarget::TextureTranslation(0));
        assert_eq!(values[0], AnimatedValue::Absent);
        assert!(matches!(values[1], AnimatedValue::Curve(_)));

        let model = &cgfx.models().unwrap()[0];
        let logo = model
            .materials
            .iter()
            .find(|material| material.name == "MtLogo")
            .unwrap();
        assert_eq!(logo.tev_constant_selectors[0], Some(0));
        assert_eq!(logo.colors[5], [255; 4]);
        let sword = model
            .materials
            .iter()
            .find(|material| material.name == "MtYato")
            .unwrap();
        assert_eq!(sword.fragment_lighting.samplers[0].table_name, Some("LUT"));
        assert_eq!(
            sword.fragment_lighting.samplers[0].sampler_name,
            Some("LookupTable_MAIN")
        );
    }

    #[test]
    fn parses_fog_color_animation_body() {
        let mut bytes = vec![0; 160];
        let track = 32;
        put_u32(&mut bytes, track, 0xf);
        put_relative(&mut bytes, track + 4, 112);
        put_u32(&mut bytes, track + 8, 6);
        for (index, value) in [0.1, 0.2, 0.3, 0.4].into_iter().enumerate() {
            put_f32(&mut bytes, track + 12 + index * 4, value);
        }
        bytes[112..134].copy_from_slice(b"Fogs[\"mist\"].FogColor\0");
        let track = parse_cgfx_animation_track(
            &bytes,
            ResourceKind::FogAnimations,
            0x0700_0000,
            "mist",
            track,
        )
        .unwrap();
        let AnimationTrackData::Color { values, exists } = track.data else {
            panic!("expected a fog color track");
        };
        assert_eq!(exists, [true; 4]);
        assert_eq!(values[2], AnimatedValue::Constant(0.3));

        put_u32(&mut bytes, 32, 0x20 | 0xd);
        put_f32(&mut bytes, 44, 0.1);
        put_u32(&mut bytes, 48, 0);
        put_f32(&mut bytes, 52, 0.3);
        put_f32(&mut bytes, 56, 0.4);
        let track = parse_cgfx_animation_track(
            &bytes,
            ResourceKind::FogAnimations,
            0x0700_0000,
            "mist",
            32,
        )
        .unwrap();
        let AnimationTrackData::Color { values, exists } = track.data else {
            panic!("expected a fog color track");
        };
        assert_eq!(exists, [true, false, true, true]);
        assert_eq!(values[1], AnimatedValue::Absent);
        assert_eq!(values[2], AnimatedValue::Constant(0.3));
    }

    #[test]
    fn parses_camera_and_light_animation_bodies() {
        let mut bytes = vec![0; 240];
        let camera_track = 32;
        put_u32(&mut bytes, camera_track, 1);
        put_relative(&mut bytes, camera_track + 4, 176);
        put_u32(&mut bytes, camera_track + 8, 0);
        put_f32(&mut bytes, camera_track + 12, 2.5);
        bytes[176..196].copy_from_slice(b"Cameras[\"cam\"].Near\0");

        let light_track = 80;
        put_u32(&mut bytes, light_track, 0xf);
        put_relative(&mut bytes, light_track + 4, 208);
        put_u32(&mut bytes, light_track + 8, 6);
        for (index, value) in [0.1, 0.2, 0.3, 0.4].into_iter().enumerate() {
            put_f32(&mut bytes, light_track + 12 + index * 4, value);
        }
        bytes[208..230].copy_from_slice(b"Lights[\"key\"].Diffuse\0");

        let camera = parse_cgfx_animation_track(
            &bytes,
            ResourceKind::CameraAnimations,
            0x0700_0000,
            "cam",
            camera_track,
        )
        .unwrap();
        let AnimationTrackData::Camera { target, values } = camera.data else {
            panic!("expected a camera animation track");
        };
        assert_eq!(target, CameraAnimationTarget::Near);
        assert_eq!(values, [AnimatedValue::Constant(2.5)]);

        let light = parse_cgfx_animation_track(
            &bytes,
            ResourceKind::LightAnimations,
            0x0700_0000,
            "key",
            light_track,
        )
        .unwrap();
        let AnimationTrackData::Light { target, values } = light.data else {
            panic!("expected a light animation track");
        };
        assert_eq!(target, LightAnimationTarget::Diffuse);
        assert_eq!(values[2], AnimatedValue::Constant(0.3));
    }

    #[test]
    fn decodes_banner_pica_material_state() {
        let cgfx = parse_cgfx(BANNER).unwrap();
        let models = cgfx.models().unwrap();
        let material = &models[0].materials[0];
        assert_eq!(material.pica_state.tev.len(), 6);
        assert!(!material.pica_commands.writes.is_empty());
        assert_eq!(material.pica_state.tev_buffer_color, [0, 0, 0, 255]);
        assert_eq!(material.pica_state.color_write_mask, 0xf);
        assert_eq!(
            models[0]
                .materials
                .iter()
                .map(|material| {
                    (
                        material.depth_flags,
                        material.pica_state.depth.write_enabled,
                    )
                })
                .collect::<Vec<_>>(),
            [(3, true), (3, true), (3, true), (1, false), (1, false)],
        );
        assert_eq!(
            models[0]
                .object_node_values
                .iter()
                .map(|node| (node.name, node.visible))
                .collect::<Vec<_>>(),
            [
                ("base_01", true),
                ("chara_01", true),
                ("d_gate", true),
                ("makura", true),
                ("shadow", true),
                ("title", true),
            ],
        );
    }

    #[test]
    fn parses_polymorphic_camera_body() {
        let mut bytes = vec![0; 512];
        let object = 32;
        put_u32(&mut bytes, object, 0x4000_000a);
        bytes[object + 4..object + 8].copy_from_slice(b"CCAM");
        put_u32(&mut bytes, object + 8, 1);
        put_relative(&mut bytes, object + 12, 460);
        put_u32(&mut bytes, object + 28, 1);
        put_f32(&mut bytes, object + 48, 1.0);
        put_f32(&mut bytes, object + 52, 1.0);
        put_f32(&mut bytes, object + 56, 1.0);

        let body = object + 180;
        put_u32(&mut bytes, body, 1);
        put_u32(&mut bytes, body + 4, 0);
        put_relative(&mut bytes, body + 8, 260);
        put_relative(&mut bytes, body + 12, 320);
        put_f32(&mut bytes, body + 16, 1.0);

        put_u32(&mut bytes, 260, 0x4000_0000);
        put_u32(&mut bytes, 264, 7);
        for (index, value) in [1.0, 2.0, 3.0, 0.0, 1.0, 0.0].into_iter().enumerate() {
            put_f32(&mut bytes, 268 + index * 4, value);
        }
        put_u32(&mut bytes, 320, 0x2000_0000);
        for (index, value) in [0.1, 100.0, 5.0 / 3.0, 0.5].into_iter().enumerate() {
            put_f32(&mut bytes, 324 + index * 4, value);
        }
        bytes[460..467].copy_from_slice(b"camera\0");

        let camera = parse_cgfx_camera(&bytes, object).unwrap();
        assert_eq!(camera.node.name, "camera");
        assert_eq!(camera.view_type, CgfxCameraViewType::LookAt);
        assert!(matches!(
            camera.view,
            Some(CgfxCameraView::LookAt { flags: 7, .. })
        ));
        assert!(matches!(
            camera.projection,
            Some(CgfxCameraProjection::Perspective {
                aspect_ratio,
                ..
            }) if aspect_ratio == 5.0 / 3.0
        ));
    }

    #[test]
    fn parses_cgfx_fog_buffer_and_data() {
        let mut bytes = vec![0; 1024];
        let object = 32;
        put_u32(&mut bytes, object, 0x4000_0042);
        bytes[object + 4..object + 8].copy_from_slice(b"CFOG");
        put_u32(&mut bytes, object + 8, 1);
        put_relative(&mut bytes, object + 12, 960);
        put_u32(&mut bytes, object + 28, 1);
        for (index, value) in [1.0, 1.0, 1.0].into_iter().enumerate() {
            put_f32(&mut bytes, object + 48 + index * 4, value);
        }

        let body = object + 180;
        for (index, value) in [0.25, 0.5, 0.75, 1.0].into_iter().enumerate() {
            put_f32(&mut bytes, body + index * 4, value);
        }
        put_relative(&mut bytes, body + 16, 300);
        put_relative(&mut bytes, body + 20, 900);
        put_u32(&mut bytes, 300, 0x8000_0000);
        put_u32(&mut bytes, 900, 3);
        put_f32(&mut bytes, 904, 1.0);
        put_f32(&mut bytes, 908, 100.0);
        put_f32(&mut bytes, 912, 0.5);
        bytes[960..964].copy_from_slice(b"fog\0");

        let fog = parse_cgfx_fog(&bytes, object).unwrap();
        assert_eq!(fog.color_float, [0.25, 0.5, 0.75, 1.0]);
        assert_eq!(fog.fog_buffer.as_ref().unwrap().words[0], 0x8000_0000);
        let data = fog.data.unwrap();
        assert_eq!(data.updater, CgfxFogUpdater::ExponentialSquared);
        assert_eq!(data.maximum_depth, 100.0);
    }

    #[test]
    fn parses_cgfx_scene_light_sets_and_indirect_references() {
        let mut bytes = vec![0; 512];
        let object = 32;
        put_u32(&mut bytes, object, 0x0080_0000);
        bytes[object + 4..object + 8].copy_from_slice(b"CENV");
        put_relative(&mut bytes, object + 12, 400);
        put_u32(&mut bytes, object + 24, 1);
        put_relative(&mut bytes, object + 28, 160);
        put_u32(&mut bytes, object + 32, 1);
        put_relative(&mut bytes, object + 36, 176);
        put_u32(&mut bytes, object + 40, 1);
        put_relative(&mut bytes, object + 44, 192);

        put_relative(&mut bytes, 160, 208);
        put_relative(&mut bytes, 176, 240);
        put_relative(&mut bytes, 192, 272);
        put_u32(&mut bytes, 208, 2);
        put_relative(&mut bytes, 212, 408);
        put_u32(&mut bytes, 240, 4);
        put_u32(&mut bytes, 244, 1);
        put_relative(&mut bytes, 248, 256);
        put_relative(&mut bytes, 256, 288);
        put_relative(&mut bytes, 276, 424);
        put_relative(&mut bytes, 292, 416);
        bytes[400..406].copy_from_slice(b"scene\0");
        bytes[408..412].copy_from_slice(b"cam\0");
        bytes[416..422].copy_from_slice(b"light\0");
        bytes[424..428].copy_from_slice(b"fog\0");

        let scene = parse_cgfx_scene(&bytes, object).unwrap();
        assert_eq!(scene.cameras[0].name, "cam");
        assert_eq!(scene.light_sets[0].slot_index, 4);
        assert_eq!(scene.light_sets[0].lights[0].name, "light");
        assert_eq!(scene.fogs[0].name, "fog");
    }

    fn put_u32(bytes: &mut [u8], offset: usize, value: u32) {
        bytes[offset..offset + 4].copy_from_slice(&value.to_le_bytes());
    }

    fn put_f32(bytes: &mut [u8], offset: usize, value: f32) {
        bytes[offset..offset + 4].copy_from_slice(&value.to_le_bytes());
    }

    fn put_relative(bytes: &mut [u8], field: usize, target: usize) {
        let value = i32::try_from(target).unwrap() - i32::try_from(field).unwrap();
        bytes[field..field + 4].copy_from_slice(&value.to_le_bytes());
    }

    fn resource_table_fixture(new_layout: bool, kind: ResourceKind) -> Vec<u8> {
        let pair_count = if new_layout { 16 } else { 15 };
        let dictionary = 28 + pair_count * 8;
        let name = dictionary + 44;
        let body = name + 4;
        let file_length = body + 4;
        let mut bytes = vec![0; file_length];
        bytes[..4].copy_from_slice(b"CGFX");
        bytes[4..6].copy_from_slice(&CGFX_BOM.to_le_bytes());
        bytes[6..8].copy_from_slice(&20u16.to_le_bytes());
        put_u32(&mut bytes, 8, if new_layout { 0x0500_0000 } else { 0 });
        put_u32(&mut bytes, 12, file_length as u32);
        put_u32(&mut bytes, 16, 1);
        bytes[20..24].copy_from_slice(b"DATA");
        put_u32(&mut bytes, 24, (file_length - 20) as u32);

        let physical_index = match (new_layout, kind) {
            (false, ResourceKind::Emitters) => 14,
            (true, ResourceKind::FogAnimations) => 14,
            (true, ResourceKind::Emitters) => 15,
            _ => unreachable!("fixture only covers the revision-dependent tail"),
        };
        let count_field = 28 + physical_index * 8;
        put_u32(&mut bytes, count_field, 1);
        put_relative(&mut bytes, count_field + 4, dictionary);

        bytes[dictionary..dictionary + 4].copy_from_slice(b"DICT");
        put_u32(&mut bytes, dictionary + 4, 44);
        put_u32(&mut bytes, dictionary + 8, 1);
        let entry = dictionary + 28;
        put_relative(&mut bytes, entry + 8, name);
        put_relative(&mut bytes, entry + 12, body);
        bytes[name..name + 2].copy_from_slice(b"x\0");
        bytes[body..body + 4].copy_from_slice(&[0x11, 0x22, 0x33, 0x44]);
        bytes
    }
}
