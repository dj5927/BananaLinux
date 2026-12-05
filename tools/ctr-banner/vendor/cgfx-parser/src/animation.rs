//! Animation primitives shared by CGFX and BCH.

#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub enum Interpolation {
    Step,
    Linear,
    Hermite,
}

#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub enum RepeatMode {
    None,
    Repeat,
    Mirror,
    RelativeRepeat,
    Unknown(u8),
}

impl From<u8> for RepeatMode {
    fn from(value: u8) -> Self {
        match value {
            0 => Self::None,
            1 => Self::Repeat,
            2 => Self::Mirror,
            3 => Self::RelativeRepeat,
            other => Self::Unknown(other),
        }
    }
}

#[derive(Debug, Clone, Copy, PartialEq)]
pub struct KeyFrame {
    pub frame: f32,
    pub value: f32,
    pub in_slope: f32,
    pub out_slope: f32,
}

#[derive(Debug, Clone, PartialEq)]
pub struct KeyFrameCurve {
    pub start_frame: f32,
    pub end_frame: f32,
    pub interpolation: Interpolation,
    pub pre_repeat: RepeatMode,
    pub post_repeat: RepeatMode,
    pub keys: Vec<KeyFrame>,
}

#[derive(Debug, Clone, PartialEq)]
pub enum AnimatedValue {
    /// The animation segment does not provide this component. Consumers must
    /// retain the target's authored/rest value rather than applying zero.
    Absent,
    Constant(f32),
    Curve(KeyFrameCurve),
}

impl AnimatedValue {
    pub const fn constant(value: f32) -> Self {
        Self::Constant(value)
    }
}

#[derive(Debug, Clone, PartialEq)]
pub enum AnimationTrackData {
    Transform {
        scale: Box<[AnimatedValue; 3]>,
        rotation: Box<[AnimatedValue; 3]>,
        translation: Box<[AnimatedValue; 3]>,
    },
    QuaternionTransform {
        scale: Vec<[f32; 3]>,
        rotation: Vec<[f32; 4]>,
        translation: Vec<[f32; 3]>,
        start_frame: f32,
    },
    /// Frame-baked global bone transforms, stored as the native 4x3 column matrix.
    MatrixTransform {
        start_frame: f32,
        end_frame: f32,
        pre_repeat: RepeatMode,
        post_repeat: RepeatMode,
        matrices: Vec<[[f32; 4]; 3]>,
    },
    Material {
        target: MaterialAnimationTarget,
        values: Vec<AnimatedValue>,
    },
    /// A discrete CGFX texture-mapper animation. Values select an entry from
    /// the track-local texture-name table.
    MaterialTexture {
        unit: u8,
        value: AnimatedValue,
        texture_names: Vec<String>,
    },
    Camera {
        target: CameraAnimationTarget,
        values: Vec<AnimatedValue>,
    },
    Light {
        target: LightAnimationTarget,
        values: Vec<AnimatedValue>,
    },
    /// A four-component RGBA track used by fog resources.
    Color {
        values: Box<[AnimatedValue; 4]>,
        exists: [bool; 4],
    },
    Visibility {
        default_value: bool,
        values: Vec<bool>,
    },
    Unsupported {
        segment_type: u32,
    },
}

#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub enum CameraAnimationTarget {
    Transform,
    TargetPosition,
    Twist,
    UpwardVector,
    ViewRotation,
    Near,
    Far,
    VerticalFov,
    AspectRatio,
    Height,
    Unknown(u8),
}

#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub enum LightAnimationTarget {
    Transform,
    Ambient,
    Diffuse,
    Specular0,
    Specular1,
    Direction,
    DistanceAttenuationStart,
    DistanceAttenuationEnd,
    Enabled,
    Unknown(u8),
}

#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub enum MaterialAnimationTarget {
    Emission,
    Ambient,
    Diffuse,
    Specular0,
    Specular1,
    Constant(u8),
    BorderColor(u8),
    TextureIndex(u8),
    BlendColor,
    TextureScale(u8),
    TextureRotation(u8),
    TextureTranslation(u8),
    Unknown(u8),
}

#[derive(Debug, Clone, PartialEq)]
pub struct ParsedAnimationTrack<'a> {
    pub name: &'a str,
    pub source_offset: usize,
    pub flags: u32,
    pub data: AnimationTrackData,
}
