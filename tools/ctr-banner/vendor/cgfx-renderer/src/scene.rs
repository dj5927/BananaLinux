use cgfx_parser::{
    AnimationTrackData, Bch, Cgfx, CgfxModel, FaceGroup, PicaCommandStream, PicaMaterialState,
    ResourceKind, SkinningMode, TextureCoordinator, VertexAttribute, VertexBuffer, VertexDataType,
    VertexSemantic,
};
use glam::{EulerRot, Mat4, Quat, Vec3};
use thiserror::Error;

use crate::{DecodedTexture, TextureDecodeError, decode_bch_texture, decode_texture};

#[derive(Debug, Error)]
pub enum LoadError {
    #[error(transparent)]
    Parse(#[from] cgfx_parser::ParseError),
    #[error(transparent)]
    Texture(#[from] TextureDecodeError),
    #[error("model {model}, shape {shape}: {message}")]
    Geometry {
        model: String,
        shape: String,
        message: &'static str,
    },
}

#[derive(Debug, Default)]
pub struct Scene {
    pub models: Vec<Model>,
    pub materials: Vec<Material>,
    pub textures: Vec<DecodedTexture>,
    pub animations: Vec<AnimationClip>,
    pub lookup_tables: Vec<LightingLookupTable>,
    pub cameras: Vec<Camera>,
    pub lights: Vec<Light>,
    pub fogs: Vec<Fog>,
    pub environments: Vec<SceneEnvironment>,
    pub emitters: Vec<Emitter>,
}

impl Scene {
    /// Loads and composes CGFX resource layers in order.
    ///
    /// Resources from later files replace resources of the same kind and name
    /// from earlier files. This matches CBMD locale overlays, where a regional
    /// texture such as `COMMON1` replaces the common placeholder without
    /// duplicating the common model, animation, lights, or environment.
    pub fn from_cgfxs(cgfxs: &[Cgfx<'_>]) -> Result<Self, LoadError> {
        let mut scene = Self::default();
        for cgfx in cgfxs {
            scene.merge_override(Self::from_cgfx(cgfx)?);
        }
        Ok(scene)
    }

    pub fn from_cgfx(cgfx: &Cgfx<'_>) -> Result<Self, LoadError> {
        let textures = cgfx
            .textures()?
            .iter()
            .map(decode_texture)
            .collect::<Result<Vec<_>, _>>()?;
        let lookup_tables = cgfx
            .lookup_tables()?
            .into_iter()
            .map(|table| LightingLookupTable {
                name: table.name.to_owned(),
                samplers: table
                    .samplers
                    .into_iter()
                    .map(|sampler| LightingLookupSampler {
                        name: sampler.name.to_owned(),
                        is_absolute: sampler.is_absolute,
                        entries: lut_entries(&sampler.commands),
                    })
                    .collect(),
            })
            .collect::<Vec<_>>();
        let parsed_models = cgfx.models()?;
        let mut materials = Vec::new();
        let mut models = Vec::with_capacity(parsed_models.len());
        for parsed in &parsed_models {
            let material_base = materials.len();
            materials.extend(
                parsed
                    .materials
                    .iter()
                    .enumerate()
                    .map(|(index, material)| {
                        let mut texture_indices =
                            material.texture_mappers.each_ref().map(|mapper| {
                                mapper
                                    .as_ref()
                                    .and_then(|mapper| mapper.texture_name)
                                    .and_then(|name| {
                                        textures.iter().position(|texture| texture.name == name)
                                    })
                            });
                        texture_indices[0] = texture_indices[0]
                            .or_else(|| choose_texture(material.name, index, &textures));
                        let mut pica_state = material.pica_state.clone();
                        for (unit, mapper) in material.texture_mappers.iter().enumerate() {
                            // In CGFX the mapper object is the authoritative
                            // indication that a unit is present. The compact
                            // mapper command block often omits register 0x80,
                            // so its zero-filled command-stream value alone
                            // must not disable a bound texture.
                            pica_state.textures[unit].enabled = mapper.is_some();
                            if unit == 0
                                && texture_indices[unit]
                                    .is_some_and(|index| textures[index].cube_faces.is_some())
                            {
                                // A CGFX cube TXOB is authoritative even when
                                // the compact mapper command stream omits the
                                // unit-zero texture-type bits.
                                pica_state.textures[unit].texture_type = 1;
                            }
                        }
                        Material {
                            name: material.name.to_owned(),
                            diffuse: material
                                .diffuse_rgba
                                .map(|component| f32::from(component) / 255.0),
                            texture_index: texture_indices[0],
                            texture_indices,
                            texture_names: material.texture_mappers.each_ref().map(|mapper| {
                                mapper
                                    .as_ref()
                                    .and_then(|mapper| mapper.texture_name)
                                    .map(str::to_owned)
                            }),
                            texture_transforms: material
                                .texture_coordinators
                                .map(TextureTransform::from),
                            colors: material
                                .colors
                                .map(|color| color.map(|component| f32::from(component) / 255.0)),
                            tev_constant_selectors: material.tev_constant_selectors,
                            light_set_index: material.light_set_index,
                            fog_index: material.fog_index,
                            translucency_kind: material.translucency_kind,
                            pica_state: Some(pica_state),
                            blend_enabled: matches!(material.blend_mode, 1 | 2),
                            vertex_lighting_enabled: material.material_flags & 2 != 0,
                            fragment_lighting: fragment_lighting_with_tables(
                                &material.fragment_lighting,
                                &lookup_tables,
                            ),
                        }
                    }),
            );
            models.push(load_model(parsed, material_base)?);
        }
        let animations = cgfx
            .animations()?
            .into_iter()
            .map(|animation| AnimationClip {
                name: animation.name.to_owned(),
                target_group: animation.target_group.to_owned(),
                layer: 0,
                kind: animation.kind.into(),
                frame_count: animation.frame_count,
                looping: animation.loop_mode != 0,
                texture_names: Vec::new(),
                tracks: animation
                    .tracks
                    .into_iter()
                    .map(|track| AnimationTrack {
                        name: track.name.to_owned(),
                        source_offset: track.source_offset,
                        data: track.data,
                    })
                    .collect(),
            })
            .collect();
        let cameras = cgfx.cameras()?.iter().map(camera_from_cgfx).collect();
        let lights = cgfx.lights()?.iter().map(light_from_cgfx).collect();
        let fogs = cgfx.fogs()?.iter().map(fog_from_cgfx).collect();
        let environments = cgfx.scenes()?.iter().map(environment_from_cgfx).collect();
        let emitters = cgfx
            .emitters()?
            .into_iter()
            .map(|emitter| Emitter {
                name: emitter.name.to_owned(),
                source_offset: emitter.offset,
                body: emitter.body.to_vec(),
            })
            .collect();
        Ok(Self {
            models,
            materials,
            textures,
            animations,
            lookup_tables,
            cameras,
            lights,
            fogs,
            environments,
            emitters,
        })
    }

    /// Merges an owned scene as a higher-priority resource layer.
    ///
    /// Each resource namespace is merged independently by name. Existing
    /// slots are replaced in place so indices held by common models remain
    /// stable. Incoming texture and material indices are remapped to the
    /// composed namespaces before incoming models are installed.
    pub fn merge_override(&mut self, overlay: Self) {
        let Self {
            mut models,
            mut materials,
            textures,
            animations,
            lookup_tables,
            cameras,
            lights,
            fogs,
            environments,
            emitters,
        } = overlay;
        let animation_layer = self
            .animations
            .iter()
            .map(|animation| animation.layer)
            .max()
            .map_or(0, |layer| layer + 1);

        let texture_map = merge_named(&mut self.textures, textures, |texture| &texture.name);
        // A common CBMD layer may refer to a locale texture that is not present
        // until a later overlay (for example Pushmo's `TEX1` title logo). Its
        // initial fallback index is necessarily provisional, so rebind existing
        // materials by name after every texture namespace merge.
        for material in &mut self.materials {
            for unit in 0..material.texture_indices.len() {
                if let Some(index) = material.texture_names[unit].as_ref().and_then(|name| {
                    self.textures
                        .iter()
                        .position(|texture| texture.name == *name)
                }) {
                    material.texture_indices[unit] = Some(index);
                }
            }
            material.texture_index = material.texture_indices[0];
        }
        for material in &mut materials {
            for unit in 0..material.texture_indices.len() {
                let by_name = material.texture_names[unit].as_ref().and_then(|name| {
                    self.textures
                        .iter()
                        .position(|texture| texture.name == *name)
                });
                let by_source_index = material.texture_indices[unit]
                    .and_then(|index| texture_map.get(index).copied());
                material.texture_indices[unit] = by_name.or(by_source_index);
            }
            material.texture_index = material.texture_indices[0];
        }

        let material_map = merge_named(&mut self.materials, materials, |material| &material.name);
        for model in &mut models {
            for mesh in &mut model.meshes {
                if let Some(&material_index) = material_map.get(mesh.material_index) {
                    mesh.material_index = material_index;
                }
            }
        }
        merge_named(&mut self.models, models, |model| &model.name);

        for mut animation in animations {
            animation.layer += animation_layer;
            if let Some(index) = self.animations.iter().position(|candidate| {
                candidate.kind == animation.kind && candidate.name == animation.name
            }) {
                self.animations[index] = animation;
            } else {
                self.animations.push(animation);
            }
        }
        merge_named(&mut self.lookup_tables, lookup_tables, |table| &table.name);
        merge_named(&mut self.cameras, cameras, |camera| &camera.name);
        merge_named(&mut self.lights, lights, |light| &light.name);
        merge_named(&mut self.fogs, fogs, |fog| &fog.name);
        merge_named(&mut self.environments, environments, |environment| {
            &environment.name
        });
        merge_named(&mut self.emitters, emitters, |emitter| &emitter.name);

        refresh_fragment_lighting_lut_modes(&mut self.materials, &self.lookup_tables);
    }

    pub fn from_bch(bch: &Bch<'_>) -> Result<Self, LoadError> {
        let textures = bch
            .textures()?
            .iter()
            .map(decode_bch_texture)
            .collect::<Result<Vec<_>, _>>()?;
        let parsed_models = bch.models()?;
        let lookup_tables = bch
            .lookup_tables()?
            .into_iter()
            .map(|table| LightingLookupTable {
                name: table.name.to_owned(),
                samplers: table
                    .samplers
                    .into_iter()
                    .map(|sampler| {
                        let mut entries = vec![[0.0, 0.0]; 256];
                        for write in sampler.commands.lighting_lut_writes() {
                            entries[usize::from(write.index)] =
                                [write.entry.value, write.entry.difference];
                        }
                        LightingLookupSampler {
                            name: sampler.name.to_owned(),
                            is_absolute: false,
                            entries,
                        }
                    })
                    .collect(),
            })
            .collect();
        let mut materials = Vec::new();
        let mut models = Vec::with_capacity(parsed_models.len());
        for model in parsed_models {
            let material_base = materials.len();
            materials.extend(model.materials.iter().map(|material| {
                let texture_indices = material.texture_names.map(|name| {
                    name.and_then(|name| textures.iter().position(|texture| texture.name == name))
                });
                let mut pica_commands = material.fragment_commands.clone().unwrap_or_default();
                if let Some(texture_commands) = &material.texture_commands {
                    pica_commands.append(texture_commands);
                }
                Material {
                    name: material.name.to_owned(),
                    diffuse: material.colors[2].map(|component| f32::from(component) / 255.0),
                    texture_index: texture_indices[0],
                    texture_indices,
                    texture_names: material.texture_names.map(|name| name.map(str::to_owned)),
                    texture_transforms: std::array::from_fn(|unit| TextureTransform {
                        source_coordinate: unit as u32,
                        ..TextureTransform::default()
                    }),
                    colors: material
                        .colors
                        .map(|color| color.map(|component| f32::from(component) / 255.0)),
                    tev_constant_selectors: [None; 6],
                    light_set_index: 0,
                    fog_index: 0,
                    translucency_kind: u32::from(material.blend_mode != 0),
                    pica_state: Some(pica_commands.material_state()),
                    blend_enabled: matches!(material.blend_mode, 1 | 2),
                    vertex_lighting_enabled: material.vertex_lighting_enabled,
                    fragment_lighting: FragmentLighting::from(&material.fragment_lighting),
                }
            }));
            let meshes = model
                .objects
                .iter()
                .enumerate()
                .map(|(index, object)| {
                    load_bch_mesh(
                        bch,
                        &model,
                        object,
                        if object.name == "<unnamed>" {
                            format!("mesh{index}")
                        } else {
                            object.name.clone()
                        },
                        material_base + usize::from(object.material_index),
                    )
                })
                .collect::<Result<Vec<_>, _>>()?;
            models.push(Model {
                name: model.name.to_owned(),
                transform: matrix_4x3(model.world_matrix),
                meshes,
                visible: true,
                skeleton: Skeleton {
                    bones: model
                        .bones
                        .iter()
                        .map(|bone| Bone {
                            name: bone.name.to_owned(),
                            parent_index: (bone.parent_id >= 0).then_some(bone.parent_id as usize),
                            scale: Vec3::from_array(bone.scale),
                            rotation: skeleton_rotation(bone.rotation),
                            translation: Vec3::from_array(bone.translation),
                            inverse_bind_matrix: Some(matrix_4x3(bone.inverse_bind_matrix)),
                            billboard_mode: 0,
                            segment_scale_compensate: bone.segment_scale_compensate,
                        })
                        .collect(),
                    scaling_rule: 0,
                    translation_animation_enabled: true,
                },
            });
        }
        let animations = bch
            .skeletal_animations()?
            .into_iter()
            .chain(bch.material_animations()?)
            .chain(bch.visibility_animations()?)
            .chain(bch.light_animations()?)
            .chain(bch.camera_animations()?)
            .chain(bch.fog_animations()?)
            .map(|animation| AnimationClip {
                name: animation.name.to_owned(),
                target_group: String::new(),
                layer: 0,
                kind: animation.kind.into(),
                frame_count: animation.frame_count,
                looping: animation.looping,
                texture_names: animation
                    .texture_names
                    .iter()
                    .map(|name| (*name).to_owned())
                    .collect(),
                tracks: animation
                    .tracks
                    .into_iter()
                    .map(|track| AnimationTrack {
                        name: track.name.to_owned(),
                        source_offset: track.source_offset,
                        data: track.data,
                    })
                    .collect(),
            })
            .collect();
        let cameras = bch.cameras()?.iter().map(camera_from_bch).collect();
        let lights = bch.lights()?.iter().map(light_from_bch).collect();
        let fogs = bch.fogs()?.iter().map(fog_from_bch).collect();
        let environments = bch.scenes()?.iter().map(environment_from_bch).collect();
        Ok(Self {
            models,
            materials,
            textures,
            animations,
            lookup_tables,
            cameras,
            lights,
            fogs,
            environments,
            emitters: Vec::new(),
        })
    }
}

fn merge_named<T>(target: &mut Vec<T>, incoming: Vec<T>, name: impl Fn(&T) -> &str) -> Vec<usize> {
    incoming
        .into_iter()
        .map(|item| {
            if let Some(index) = target
                .iter()
                .position(|candidate| name(candidate) == name(&item))
            {
                target[index] = item;
                index
            } else {
                let index = target.len();
                target.push(item);
                index
            }
        })
        .collect()
}

fn refresh_fragment_lighting_lut_modes(materials: &mut [Material], tables: &[LightingLookupTable]) {
    for material in materials {
        for sampler in &mut material.fragment_lighting.samplers {
            if sampler.absolute {
                continue;
            }
            sampler.absolute = tables.iter().any(|table| {
                sampler
                    .table_name
                    .as_ref()
                    .is_none_or(|name| table.name == *name)
                    && table.samplers.iter().any(|candidate| {
                        candidate.is_absolute
                            && sampler
                                .sampler_name
                                .as_ref()
                                .is_none_or(|name| candidate.name == *name)
                    })
            });
        }
    }
}

#[derive(Debug, Clone, Copy)]
pub struct Transform {
    pub scale: Vec3,
    pub rotation: Vec3,
    pub translation: Vec3,
    pub local_matrix: Mat4,
    pub world_matrix: Mat4,
}

impl Default for Transform {
    fn default() -> Self {
        Self {
            scale: Vec3::ONE,
            rotation: Vec3::ZERO,
            translation: Vec3::ZERO,
            local_matrix: Mat4::IDENTITY,
            world_matrix: Mat4::IDENTITY,
        }
    }
}

#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub enum CameraViewType {
    Aim,
    LookAt,
    Rotate,
    Unknown(u32),
}

#[derive(Debug, Clone, Copy)]
pub enum CameraView {
    Aim {
        target: Vec3,
        twist: f32,
        inherit_target_rotation: bool,
        inherit_target_translation: bool,
    },
    LookAt {
        target: Vec3,
        up: Vec3,
        inherit_up_rotation: bool,
        inherit_target_rotation: bool,
        inherit_target_translation: bool,
    },
    Rotate {
        rotation: Vec3,
        inherit_rotation: bool,
    },
    Unknown,
}

#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub enum CameraProjectionType {
    Perspective,
    Frustum,
    Orthogonal,
    Unknown(u32),
}

#[derive(Debug, Clone, Copy)]
pub enum CameraProjection {
    Perspective {
        near: f32,
        far: f32,
        aspect_ratio: f32,
        vertical_fov: f32,
    },
    Frustum {
        near: f32,
        far: f32,
        aspect_ratio: f32,
        height: f32,
        center: [f32; 2],
    },
    Orthogonal {
        near: f32,
        far: f32,
        aspect_ratio: f32,
        height: f32,
        center: [f32; 2],
    },
    Unknown,
}

#[derive(Debug, Clone)]
pub struct Camera {
    pub name: String,
    pub transform: Transform,
    pub view_type: CameraViewType,
    pub projection_type: CameraProjectionType,
    pub view: CameraView,
    pub projection: CameraProjection,
    pub w_scale: f32,
}

#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub enum LightUse {
    Hemisphere,
    Ambient,
    Vertex,
    Fragment,
    Unknown(u32),
}

#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub enum LightType {
    Directional,
    Point,
    Spot,
    NotApplicable,
    Unknown(u32),
}

#[derive(Debug, Clone, Default)]
pub struct LightLutReference {
    pub table_name: Option<String>,
    pub sampler_name: Option<String>,
    pub input: u8,
    pub scale: u8,
}

#[derive(Debug, Clone)]
pub struct Light {
    pub name: String,
    pub transform: Transform,
    pub enabled: bool,
    pub use_kind: LightUse,
    pub light_type: LightType,
    pub ambient: [f32; 4],
    pub diffuse: [f32; 4],
    pub specular0: [f32; 4],
    pub specular1: [f32; 4],
    pub ground_color: [f32; 4],
    pub sky_color: [f32; 4],
    pub direction: Vec3,
    pub lerp_factor: f32,
    pub attenuation_constant: f32,
    pub attenuation_linear: f32,
    pub attenuation_quadratic: f32,
    pub attenuation_start: f32,
    pub attenuation_end: f32,
    pub spot_exponent: f32,
    pub spot_cutoff_angle: f32,
    pub two_sided_diffuse: bool,
    pub distance_attenuation_enabled: bool,
    pub inherit_direction_rotation: bool,
    pub distance_lut: LightLutReference,
    pub angle_lut: LightLutReference,
}

impl Default for Light {
    fn default() -> Self {
        Self {
            name: String::new(),
            transform: Transform::default(),
            enabled: false,
            use_kind: LightUse::Unknown(u32::MAX),
            light_type: LightType::Unknown(u32::MAX),
            ambient: [0.0; 4],
            diffuse: [0.0; 4],
            specular0: [0.0; 4],
            specular1: [0.0; 4],
            ground_color: [0.0; 4],
            sky_color: [0.0; 4],
            direction: Vec3::ZERO,
            lerp_factor: 0.0,
            attenuation_constant: 1.0,
            attenuation_linear: 0.0,
            attenuation_quadratic: 0.0,
            attenuation_start: 0.0,
            attenuation_end: 1.0,
            spot_exponent: 0.0,
            spot_cutoff_angle: 180.0,
            two_sided_diffuse: false,
            distance_attenuation_enabled: false,
            inherit_direction_rotation: false,
            distance_lut: LightLutReference::default(),
            angle_lut: LightLutReference::default(),
        }
    }
}

#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub enum FogUpdater {
    Linear,
    Exponential,
    ExponentialSquared,
    Unknown(u32),
}

#[derive(Debug, Clone)]
pub struct Fog {
    pub name: String,
    pub transform: Transform,
    pub updater: FogUpdater,
    pub z_flip: bool,
    pub attenuate_distance: bool,
    pub color: [f32; 4],
    pub minimum_depth: f32,
    pub maximum_depth: f32,
    pub density: f32,
    /// Native PICA `[value, signed difference]` fog LUT when present in CGFX.
    pub lut: Option<Vec<[f32; 2]>>,
}

#[derive(Debug, Clone)]
pub struct SceneReference {
    pub slot_index: u32,
    pub name: String,
}

#[derive(Debug, Clone)]
pub struct SceneEnvironment {
    pub name: String,
    pub cameras: Vec<SceneReference>,
    pub lights: Vec<SceneReference>,
    pub fogs: Vec<SceneReference>,
}

/// A preserved CGFX particle-emitter root ready for a particle-system backend.
#[derive(Debug, Clone)]
pub struct Emitter {
    pub name: String,
    pub source_offset: usize,
    pub body: Vec<u8>,
}

fn transform_from_cgfx(node: &cgfx_parser::CgfxNodeTransform<'_>) -> Transform {
    Transform {
        scale: Vec3::from_array(node.scale),
        rotation: Vec3::from_array(node.rotation),
        translation: Vec3::from_array(node.translation),
        local_matrix: matrix_4x3(node.local_matrix),
        world_matrix: matrix_4x3(node.world_matrix),
    }
}

fn transform_from_components(
    scale: [f32; 3],
    rotation: [f32; 3],
    translation: [f32; 3],
) -> Transform {
    let scale = Vec3::from_array(scale);
    let rotation = Vec3::from_array(rotation);
    let translation = Vec3::from_array(translation);
    let matrix = Mat4::from_scale_rotation_translation(
        scale,
        Quat::from_euler(EulerRot::XYZ, rotation.x, rotation.y, rotation.z),
        translation,
    );
    Transform {
        scale,
        rotation,
        translation,
        local_matrix: matrix,
        world_matrix: matrix,
    }
}

fn camera_from_cgfx(value: &cgfx_parser::CgfxCamera<'_>) -> Camera {
    let view_type = match value.view_type {
        cgfx_parser::CgfxCameraViewType::Aim => CameraViewType::Aim,
        cgfx_parser::CgfxCameraViewType::LookAt => CameraViewType::LookAt,
        cgfx_parser::CgfxCameraViewType::Rotate => CameraViewType::Rotate,
        cgfx_parser::CgfxCameraViewType::Unknown(value) => CameraViewType::Unknown(value),
    };
    let view = match value.view {
        Some(cgfx_parser::CgfxCameraView::Aim {
            flags,
            target,
            twist,
            ..
        }) => CameraView::Aim {
            target: Vec3::from_array(target),
            twist,
            inherit_target_rotation: flags & 1 != 0,
            inherit_target_translation: flags & 2 != 0,
        },
        Some(cgfx_parser::CgfxCameraView::LookAt {
            flags, target, up, ..
        }) => CameraView::LookAt {
            target: Vec3::from_array(target),
            up: Vec3::from_array(up),
            inherit_up_rotation: flags & 1 != 0,
            inherit_target_rotation: flags & 2 != 0,
            inherit_target_translation: flags & 4 != 0,
        },
        Some(cgfx_parser::CgfxCameraView::Rotate {
            inherit_rotation,
            rotation,
            ..
        }) => CameraView::Rotate {
            rotation: Vec3::from_array(rotation),
            inherit_rotation,
        },
        _ => CameraView::Unknown,
    };
    let projection_type = match value.projection_type {
        cgfx_parser::CgfxCameraProjectionType::Perspective => CameraProjectionType::Perspective,
        cgfx_parser::CgfxCameraProjectionType::Frustum => CameraProjectionType::Frustum,
        cgfx_parser::CgfxCameraProjectionType::Orthogonal => CameraProjectionType::Orthogonal,
        cgfx_parser::CgfxCameraProjectionType::Unknown(value) => {
            CameraProjectionType::Unknown(value)
        }
    };
    let projection = match value.projection {
        Some(cgfx_parser::CgfxCameraProjection::Perspective {
            near,
            far,
            aspect_ratio,
            vertical_fov,
            ..
        }) => CameraProjection::Perspective {
            near,
            far,
            aspect_ratio,
            vertical_fov,
        },
        Some(cgfx_parser::CgfxCameraProjection::Frustum {
            near,
            far,
            aspect_ratio,
            height,
            center,
            ..
        }) => CameraProjection::Frustum {
            near,
            far,
            aspect_ratio,
            height,
            center,
        },
        Some(cgfx_parser::CgfxCameraProjection::Orthogonal {
            near,
            far,
            aspect_ratio,
            height,
            center,
            ..
        }) => CameraProjection::Orthogonal {
            near,
            far,
            aspect_ratio,
            height,
            center,
        },
        _ => CameraProjection::Unknown,
    };
    Camera {
        name: value.node.name.to_owned(),
        transform: transform_from_cgfx(&value.node),
        view_type,
        projection_type,
        view,
        projection,
        w_scale: value.w_scale,
    }
}

fn camera_from_bch(value: &cgfx_parser::BchCamera<'_>) -> Camera {
    let view_type = match value.view_type {
        cgfx_parser::BchCameraViewType::Aim => CameraViewType::Aim,
        cgfx_parser::BchCameraViewType::LookAt => CameraViewType::LookAt,
        cgfx_parser::BchCameraViewType::Rotate => CameraViewType::Rotate,
        cgfx_parser::BchCameraViewType::Unknown(value) => CameraViewType::Unknown(u32::from(value)),
    };
    let view = match value.view {
        Some(cgfx_parser::BchCameraView::Aim { target, twist }) => CameraView::Aim {
            target: Vec3::from_array(target),
            twist,
            inherit_target_rotation: value.inherit_target_rotation,
            inherit_target_translation: value.inherit_target_translation,
        },
        Some(cgfx_parser::BchCameraView::LookAt { target, up }) => CameraView::LookAt {
            target: Vec3::from_array(target),
            up: Vec3::from_array(up),
            inherit_up_rotation: value.inherit_up_rotation,
            inherit_target_rotation: value.inherit_target_rotation,
            inherit_target_translation: value.inherit_target_translation,
        },
        Some(cgfx_parser::BchCameraView::Rotate { rotation }) => CameraView::Rotate {
            rotation: Vec3::from_array(rotation),
            inherit_rotation: value.inherit_target_rotation,
        },
        _ => CameraView::Unknown,
    };
    let projection_type = match value.projection_type {
        cgfx_parser::BchCameraProjectionType::Perspective => CameraProjectionType::Perspective,
        cgfx_parser::BchCameraProjectionType::Orthogonal => CameraProjectionType::Orthogonal,
        cgfx_parser::BchCameraProjectionType::Unknown(value) => {
            CameraProjectionType::Unknown(u32::from(value))
        }
    };
    let projection = match value.projection {
        Some(cgfx_parser::BchCameraProjection::Perspective {
            near,
            far,
            aspect_ratio,
            vertical_fov,
        }) => CameraProjection::Perspective {
            near,
            far,
            aspect_ratio,
            vertical_fov,
        },
        Some(cgfx_parser::BchCameraProjection::Orthogonal {
            near,
            far,
            aspect_ratio,
            height,
        }) => CameraProjection::Orthogonal {
            near,
            far,
            aspect_ratio,
            height,
            center: [0.0; 2],
        },
        _ => CameraProjection::Unknown,
    };
    Camera {
        name: value.name.to_owned(),
        transform: transform_from_components(value.scale, value.rotation, value.translation),
        view_type,
        projection_type,
        view,
        projection,
        w_scale: value.w_scale,
    }
}

fn light_type_from_cgfx(value: cgfx_parser::CgfxLightType) -> LightType {
    match value {
        cgfx_parser::CgfxLightType::Directional => LightType::Directional,
        cgfx_parser::CgfxLightType::Point => LightType::Point,
        cgfx_parser::CgfxLightType::Spot => LightType::Spot,
        cgfx_parser::CgfxLightType::Unknown(value) => LightType::Unknown(value),
    }
}

fn light_from_cgfx(value: &cgfx_parser::CgfxLight<'_>) -> Light {
    let mut output = Light {
        name: value.node.name.to_owned(),
        transform: transform_from_cgfx(&value.node),
        enabled: value.enabled,
        ..Light::default()
    };
    match &value.body {
        cgfx_parser::CgfxLightBody::Fragment(fragment) => {
            output.use_kind = LightUse::Fragment;
            output.light_type = light_type_from_cgfx(fragment.light_type);
            output.ambient = rgba_f32(fragment.ambient);
            output.diffuse = rgba_f32(fragment.diffuse);
            output.specular0 = rgba_f32(fragment.specular0);
            output.specular1 = rgba_f32(fragment.specular1);
            output.direction = Vec3::from_array(fragment.direction);
            output.attenuation_start = fragment.attenuation_start;
            output.attenuation_end = fragment.attenuation_end;
            output.two_sided_diffuse = fragment.flags & 2 != 0;
            output.distance_attenuation_enabled = fragment.flags & 4 != 0;
            output.inherit_direction_rotation = fragment.flags & 8 != 0;
            if let Some(reference) = &fragment.distance_sampler {
                output.distance_lut.table_name = reference.table_name.map(str::to_owned);
                output.distance_lut.sampler_name = reference.sampler_name.map(str::to_owned);
            }
            if let Some(angle) = &fragment.angle_sampler {
                output.angle_lut.input = angle.input as u8;
                output.angle_lut.scale = angle.scale as u8;
                if let Some(reference) = &angle.sampler {
                    output.angle_lut.table_name = reference.table_name.map(str::to_owned);
                    output.angle_lut.sampler_name = reference.sampler_name.map(str::to_owned);
                }
            }
        }
        cgfx_parser::CgfxLightBody::Hemisphere {
            ground_color,
            sky_color,
            direction,
            lerp_factor,
        } => {
            output.use_kind = LightUse::Hemisphere;
            output.light_type = LightType::NotApplicable;
            output.ground_color = *ground_color;
            output.sky_color = *sky_color;
            output.direction = Vec3::from_array(*direction);
            output.lerp_factor = *lerp_factor;
        }
        cgfx_parser::CgfxLightBody::Vertex {
            light_type,
            ambient,
            diffuse,
            direction,
            attenuation_constant,
            attenuation_linear,
            attenuation_quadratic,
            attenuation_enabled,
            spot_exponent,
            spot_cutoff_angle,
            flags,
            ..
        } => {
            output.use_kind = LightUse::Vertex;
            output.light_type = light_type_from_cgfx(*light_type);
            output.ambient = *ambient;
            output.diffuse = *diffuse;
            output.direction = Vec3::from_array(*direction);
            output.attenuation_constant = *attenuation_constant;
            output.attenuation_linear = *attenuation_linear;
            output.attenuation_quadratic = *attenuation_quadratic;
            output.distance_attenuation_enabled = *attenuation_enabled != 0.0;
            output.spot_exponent = *spot_exponent;
            output.spot_cutoff_angle = *spot_cutoff_angle;
            output.inherit_direction_rotation = flags & 2 != 0;
        }
        cgfx_parser::CgfxLightBody::Ambient { color, .. } => {
            output.use_kind = LightUse::Ambient;
            output.light_type = LightType::NotApplicable;
            output.ambient = rgba_f32(*color);
        }
        cgfx_parser::CgfxLightBody::Unknown { object_type, .. } => {
            output.use_kind = LightUse::Unknown(*object_type);
            output.light_type = LightType::Unknown(*object_type);
        }
    }
    output
}

fn light_type_from_bch(value: cgfx_parser::BchLightType) -> LightType {
    match value {
        cgfx_parser::BchLightType::Directional => LightType::Directional,
        cgfx_parser::BchLightType::Point => LightType::Point,
        cgfx_parser::BchLightType::Spot => LightType::Spot,
        cgfx_parser::BchLightType::NotApplicable => LightType::NotApplicable,
        cgfx_parser::BchLightType::Unknown(value) => LightType::Unknown(u32::from(value)),
    }
}

fn light_from_bch(value: &cgfx_parser::BchLight<'_>) -> Light {
    let mut output = Light {
        name: value.name.to_owned(),
        transform: transform_from_components(value.scale, value.rotation, value.translation),
        enabled: value.enabled,
        light_type: light_type_from_bch(value.light_type),
        two_sided_diffuse: value.two_sided_diffuse,
        distance_attenuation_enabled: value.distance_attenuation_enabled,
        ..Light::default()
    };
    match &value.body {
        cgfx_parser::BchLightBody::Hemisphere {
            ground_color,
            sky_color,
            direction,
            lerp_factor,
        } => {
            output.use_kind = LightUse::Hemisphere;
            output.ground_color = *ground_color;
            output.sky_color = *sky_color;
            output.direction = Vec3::from_array(*direction);
            output.lerp_factor = *lerp_factor;
        }
        cgfx_parser::BchLightBody::Ambient { color } => {
            output.use_kind = LightUse::Ambient;
            output.ambient = rgba_f32(*color);
        }
        cgfx_parser::BchLightBody::Vertex {
            ambient,
            diffuse,
            direction,
            attenuation_constant,
            attenuation_linear,
            attenuation_quadratic,
            spot_exponent,
            spot_cutoff_angle,
        } => {
            output.use_kind = LightUse::Vertex;
            output.ambient = *ambient;
            output.diffuse = *diffuse;
            output.direction = Vec3::from_array(*direction);
            output.attenuation_constant = *attenuation_constant;
            output.attenuation_linear = *attenuation_linear;
            output.attenuation_quadratic = *attenuation_quadratic;
            output.spot_exponent = *spot_exponent;
            output.spot_cutoff_angle = *spot_cutoff_angle;
        }
        cgfx_parser::BchLightBody::Fragment {
            ambient,
            diffuse,
            specular0,
            specular1,
            direction,
            attenuation_start,
            attenuation_end,
            distance_table_name,
            distance_sampler_name,
            angle_table_name,
            angle_sampler_name,
            ..
        } => {
            output.use_kind = LightUse::Fragment;
            output.ambient = rgba_f32(*ambient);
            output.diffuse = rgba_f32(*diffuse);
            output.specular0 = rgba_f32(*specular0);
            output.specular1 = rgba_f32(*specular1);
            output.direction = Vec3::from_array(*direction);
            output.attenuation_start = *attenuation_start;
            output.attenuation_end = *attenuation_end;
            output.distance_lut = LightLutReference {
                table_name: distance_table_name.map(str::to_owned),
                sampler_name: distance_sampler_name.map(str::to_owned),
                ..LightLutReference::default()
            };
            output.angle_lut = LightLutReference {
                table_name: angle_table_name.map(str::to_owned),
                sampler_name: angle_sampler_name.map(str::to_owned),
                input: value.angle_sampler_input,
                scale: value.angle_sampler_scale,
            };
        }
        cgfx_parser::BchLightBody::Unknown { .. } => {
            output.use_kind = match value.use_kind {
                cgfx_parser::BchLightUse::Unknown(value) => LightUse::Unknown(u32::from(value)),
                _ => LightUse::Unknown(u32::MAX),
            };
        }
    }
    output
}

fn fog_from_cgfx(value: &cgfx_parser::CgfxFog<'_>) -> Fog {
    let (updater, minimum_depth, maximum_depth, density) =
        value
            .data
            .map_or((FogUpdater::Unknown(u32::MAX), 0.0, 1.0, 0.0), |data| {
                (
                    match data.updater {
                        cgfx_parser::CgfxFogUpdater::Linear => FogUpdater::Linear,
                        cgfx_parser::CgfxFogUpdater::Exponential => FogUpdater::Exponential,
                        cgfx_parser::CgfxFogUpdater::ExponentialSquared => {
                            FogUpdater::ExponentialSquared
                        }
                        cgfx_parser::CgfxFogUpdater::Unknown(value) => FogUpdater::Unknown(value),
                    },
                    data.minimum_depth,
                    data.maximum_depth,
                    data.density,
                )
            });
    Fog {
        name: value.node.name.to_owned(),
        transform: transform_from_cgfx(&value.node),
        updater,
        z_flip: false,
        attenuate_distance: false,
        color: [
            value.color_float[0],
            value.color_float[1],
            value.color_float[2],
            1.0,
        ],
        minimum_depth,
        maximum_depth,
        density,
        lut: value.fog_buffer.as_ref().and_then(cgfx_fog_lut),
    }
}

fn fog_from_bch(value: &cgfx_parser::BchFog<'_>) -> Fog {
    Fog {
        name: value.name.to_owned(),
        transform: transform_from_components(value.scale, value.rotation, value.translation),
        updater: match value.updater {
            cgfx_parser::BchFogUpdater::Linear => FogUpdater::Linear,
            cgfx_parser::BchFogUpdater::Exponential => FogUpdater::Exponential,
            cgfx_parser::BchFogUpdater::ExponentialSquared => FogUpdater::ExponentialSquared,
            cgfx_parser::BchFogUpdater::Unknown(value) => FogUpdater::Unknown(u32::from(value)),
        },
        z_flip: value.z_flip,
        attenuate_distance: value.attenuate_distance,
        color: rgba_f32(value.color),
        minimum_depth: value.minimum_depth,
        maximum_depth: value.maximum_depth,
        density: value.density,
        lut: None,
    }
}

fn cgfx_fog_lut(buffer: &cgfx_parser::CgfxFogBuffer) -> Option<Vec<[f32; 2]>> {
    let commands =
        PicaCommandStream::from_words(&buffer.words[5..136], buffer.offset + 5 * 4).ok()?;
    let entries = commands
        .writes
        .iter()
        .filter(|write| (0xe8..=0xef).contains(&write.register))
        .take(128)
        .map(|write| {
            let difference = ((write.value & 0x1fff) << 19) as i32 >> 19;
            [
                ((write.value >> 13) & 0x7ff) as f32 / 2047.0,
                difference as f32 / 2047.0,
            ]
        })
        .collect::<Vec<_>>();
    (entries.len() == 128).then_some(entries)
}

fn environment_from_cgfx(value: &cgfx_parser::CgfxScene<'_>) -> SceneEnvironment {
    SceneEnvironment {
        name: value.name.to_owned(),
        cameras: value
            .cameras
            .iter()
            .map(|reference| SceneReference {
                slot_index: reference.slot_index,
                name: reference.name.to_owned(),
            })
            .collect(),
        lights: value
            .light_sets
            .iter()
            .flat_map(|light_set| {
                light_set.lights.iter().map(|reference| SceneReference {
                    slot_index: light_set.slot_index,
                    name: reference.name.to_owned(),
                })
            })
            .collect(),
        fogs: value
            .fogs
            .iter()
            .map(|reference| SceneReference {
                slot_index: reference.slot_index,
                name: reference.name.to_owned(),
            })
            .collect(),
    }
}

fn environment_from_bch(value: &cgfx_parser::BchScene<'_>) -> SceneEnvironment {
    SceneEnvironment {
        name: value.name.to_owned(),
        cameras: value
            .cameras
            .iter()
            .map(|reference| SceneReference {
                slot_index: reference.slot_index,
                name: reference.name.to_owned(),
            })
            .collect(),
        lights: value
            .light_sets
            .iter()
            .flat_map(|light_set| {
                light_set.light_names.iter().map(|name| SceneReference {
                    slot_index: light_set.slot_index,
                    name: (*name).to_owned(),
                })
            })
            .collect(),
        fogs: value
            .fogs
            .iter()
            .map(|reference| SceneReference {
                slot_index: reference.slot_index,
                name: reference.name.to_owned(),
            })
            .collect(),
    }
}

fn rgba_f32(value: [u8; 4]) -> [f32; 4] {
    value.map(|component| f32::from(component) / 255.0)
}

#[derive(Debug, Default)]
pub struct Model {
    pub name: String,
    pub transform: Mat4,
    pub meshes: Vec<Mesh>,
    pub visible: bool,
    pub skeleton: Skeleton,
}

#[derive(Debug, Default)]
pub struct Mesh {
    pub name: String,
    pub material_index: usize,
    pub vertices: Vec<Vertex>,
    pub indices: Vec<u32>,
    pub visible: bool,
    pub render_priority: u8,
}

#[derive(Debug, Clone, Copy)]
#[repr(C)]
pub struct Vertex {
    pub position: [f32; 3],
    pub normal: [f32; 3],
    pub color: [f32; 4],
    pub tex_coord: [f32; 2],
    pub tex_coord1: [f32; 2],
    pub tex_coord2: [f32; 2],
    pub tex_coord_q: [f32; 3],
    pub joints: [u16; 4],
    pub weights: [f32; 4],
}

impl Default for Vertex {
    fn default() -> Self {
        Self {
            position: [0.0; 3],
            normal: [0.0, 0.0, 1.0],
            color: [1.0; 4],
            tex_coord: [0.0; 2],
            tex_coord1: [0.0; 2],
            tex_coord2: [0.0; 2],
            tex_coord_q: [1.0; 3],
            joints: [0; 4],
            weights: [1.0, 0.0, 0.0, 0.0],
        }
    }
}

#[derive(Debug, Clone)]
pub struct Material {
    pub name: String,
    pub diffuse: [f32; 4],
    pub texture_index: Option<usize>,
    pub texture_indices: [Option<usize>; 3],
    pub texture_names: [Option<String>; 3],
    pub texture_transforms: [TextureTransform; 3],
    pub colors: [[f32; 4]; 11],
    /// Constant0 through Constant5 selected for each PICA TEV stage.
    pub tev_constant_selectors: [Option<u8>; 6],
    /// Scene light-set slot selected by this material.
    pub light_set_index: i32,
    /// Scene fog slot selected by this material.
    pub fog_index: i32,
    /// NintendoWare render layer: zero is opaque, nonzero is translucent.
    pub translucency_kind: u32,
    pub pica_state: Option<PicaMaterialState>,
    pub blend_enabled: bool,
    pub vertex_lighting_enabled: bool,
    pub fragment_lighting: FragmentLighting,
}

#[derive(Debug, Clone, Copy)]
pub struct TextureTransform {
    pub source_coordinate: u32,
    /// CGFX texture-generation mode (UV, camera cube/sphere, projection, or shadow).
    pub projection: u32,
    /// Authoring-package texture matrix convention used by CGFX.
    ///
    /// `0`, `1`, and `2` are the Maya, Softimage, and 3ds Max conventions.
    pub matrix_mode: u32,
    pub scale: [f32; 2],
    pub rotation: f32,
    pub translation: [f32; 2],
}

impl Default for TextureTransform {
    fn default() -> Self {
        Self {
            source_coordinate: 0,
            projection: 0,
            matrix_mode: 0,
            scale: [1.0; 2],
            rotation: 0.0,
            translation: [0.0; 2],
        }
    }
}

impl From<TextureCoordinator> for TextureTransform {
    fn from(value: TextureCoordinator) -> Self {
        Self {
            source_coordinate: value.source_coordinate,
            projection: value.projection,
            matrix_mode: value.matrix_mode,
            scale: value.scale,
            rotation: value.rotation,
            translation: value.translation,
        }
    }
}

#[derive(Debug, Clone, Default)]
pub struct FragmentLighting {
    pub enabled: bool,
    pub clamp_highlights: bool,
    pub geometry_factor0: bool,
    pub geometry_factor1: bool,
    pub fresnel_selector: u8,
    pub bump_mode: u8,
    pub bump_texture: u8,
    pub bump_renormalize: bool,
    pub samplers: [FragmentLightingSampler; 6],
}

impl From<&cgfx_parser::FragmentLighting<'_>> for FragmentLighting {
    fn from(value: &cgfx_parser::FragmentLighting<'_>) -> Self {
        Self {
            enabled: value.enabled,
            clamp_highlights: value.clamp_highlights,
            geometry_factor0: value.geometry_factor0,
            geometry_factor1: value.geometry_factor1,
            fresnel_selector: value.fresnel_selector,
            bump_mode: value.bump_mode,
            bump_texture: value.bump_texture,
            bump_renormalize: value.bump_renormalize,
            samplers: value.samplers.map(|sampler| FragmentLightingSampler {
                table_name: sampler.table_name.map(str::to_owned),
                sampler_name: sampler.sampler_name.map(str::to_owned),
                input: sampler.input,
                scale: sampler.scale,
                absolute: sampler.absolute,
                enabled: sampler.enabled,
            }),
        }
    }
}

#[derive(Debug, Clone, Default)]
pub struct FragmentLightingSampler {
    pub table_name: Option<String>,
    pub sampler_name: Option<String>,
    pub input: u8,
    pub scale: u8,
    pub absolute: bool,
    pub enabled: bool,
}

#[derive(Debug, Clone)]
pub struct LightingLookupTable {
    pub name: String,
    pub samplers: Vec<LightingLookupSampler>,
}

#[derive(Debug, Clone)]
pub struct LightingLookupSampler {
    pub name: String,
    pub is_absolute: bool,
    pub entries: Vec<[f32; 2]>,
}

fn lut_entries(commands: &cgfx_parser::PicaCommandStream) -> Vec<[f32; 2]> {
    let mut entries = vec![[0.0, 0.0]; 256];
    for write in commands.lighting_lut_writes() {
        entries[usize::from(write.index)] = [write.entry.value, write.entry.difference];
    }
    entries
}

fn fragment_lighting_with_tables(
    value: &cgfx_parser::FragmentLighting<'_>,
    tables: &[LightingLookupTable],
) -> FragmentLighting {
    let mut output = FragmentLighting::from(value);
    for sampler in &mut output.samplers {
        if sampler.absolute {
            continue;
        }
        sampler.absolute = tables.iter().any(|table| {
            sampler
                .table_name
                .as_ref()
                .is_none_or(|name| table.name == *name)
                && table.samplers.iter().any(|candidate| {
                    candidate.is_absolute
                        && sampler
                            .sampler_name
                            .as_ref()
                            .is_none_or(|name| candidate.name == *name)
                })
        });
    }
    output
}

#[derive(Debug, Clone, Default)]
pub struct Skeleton {
    pub bones: Vec<Bone>,
    pub scaling_rule: u32,
    pub translation_animation_enabled: bool,
}

impl Skeleton {
    /// Returns the authoritative bind-pose globals when the source format
    /// provides inverse-bind matrices, falling back to the bone hierarchy for
    /// synthetic scenes.
    pub fn rest_globals(&self) -> Vec<Mat4> {
        let mut output = Vec::with_capacity(self.bones.len());
        for (index, bone) in self.bones.iter().enumerate() {
            let global = bone
                .inverse_bind_matrix
                .map(|matrix| matrix.inverse())
                .unwrap_or_else(|| {
                    let local = Mat4::from_scale_rotation_translation(
                        bone.scale,
                        bone.rotation,
                        bone.translation,
                    );
                    bone.parent_index
                        .filter(|parent| *parent < index)
                        .map(|parent| output[parent] * local)
                        .unwrap_or(local)
                });
            output.push(global);
        }
        output
    }

    /// Returns bind-pose locals derived from the authoritative global pose.
    /// Some Maya-authored CGFX files store compensating SRT values that cannot
    /// be reproduced by an ordinary scene-graph hierarchy on their own.
    pub fn rest_locals(&self) -> Vec<Mat4> {
        let globals = self.rest_globals();
        globals
            .iter()
            .enumerate()
            .map(|(index, global)| {
                self.bones[index]
                    .parent_index
                    .filter(|parent| *parent < globals.len())
                    .map(|parent| globals[parent].inverse() * *global)
                    .unwrap_or(*global)
            })
            .collect()
    }
}

#[derive(Debug, Clone)]
pub struct Bone {
    pub name: String,
    pub parent_index: Option<usize>,
    pub scale: Vec3,
    pub rotation: Quat,
    pub translation: Vec3,
    /// Source-provided inverse bind matrix. CGFX scaling rules can make this
    /// differ from a naive multiplication of the stored local SRT values.
    pub inverse_bind_matrix: Option<Mat4>,
    /// NintendoWare billboard mode (`0` is disabled).
    pub billboard_mode: i32,
    pub segment_scale_compensate: bool,
}

#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub enum AnimationKind {
    Skeletal,
    Material,
    Visibility,
    Camera,
    Light,
    Fog,
}

impl From<ResourceKind> for AnimationKind {
    fn from(value: ResourceKind) -> Self {
        match value {
            ResourceKind::SkeletalAnimations => Self::Skeletal,
            ResourceKind::MaterialAnimations => Self::Material,
            ResourceKind::VisibilityAnimations => Self::Visibility,
            ResourceKind::CameraAnimations => Self::Camera,
            ResourceKind::LightAnimations => Self::Light,
            ResourceKind::FogAnimations => Self::Fog,
            _ => unreachable!("only animation resource kinds are converted"),
        }
    }
}

impl From<cgfx_parser::BchResourceKind> for AnimationKind {
    fn from(value: cgfx_parser::BchResourceKind) -> Self {
        match value {
            cgfx_parser::BchResourceKind::SkeletalAnimations => Self::Skeletal,
            cgfx_parser::BchResourceKind::MaterialAnimations => Self::Material,
            cgfx_parser::BchResourceKind::VisibilityAnimations => Self::Visibility,
            cgfx_parser::BchResourceKind::CameraAnimations => Self::Camera,
            cgfx_parser::BchResourceKind::LightAnimations => Self::Light,
            cgfx_parser::BchResourceKind::FogAnimations => Self::Fog,
            _ => unreachable!("only animation resource kinds are converted"),
        }
    }
}

#[derive(Debug, Clone)]
pub struct AnimationClip {
    pub name: String,
    pub target_group: String,
    /// Resource-composition layer that supplied this controller.
    pub layer: usize,
    pub kind: AnimationKind,
    pub frame_count: f32,
    pub looping: bool,
    pub texture_names: Vec<String>,
    pub tracks: Vec<AnimationTrack>,
}

#[derive(Debug, Clone)]
pub struct AnimationTrack {
    pub name: String,
    pub source_offset: usize,
    pub data: AnimationTrackData,
}

fn load_model(model: &CgfxModel<'_>, material_base: usize) -> Result<Model, LoadError> {
    let rotation = Quat::from_euler(
        EulerRot::XYZ,
        model.rotation[0],
        model.rotation[1],
        model.rotation[2],
    );
    let transform = Mat4::from_scale_rotation_translation(
        Vec3::from_array(model.scale),
        rotation,
        Vec3::from_array(model.translation),
    );
    let mut meshes = Vec::new();
    for object in &model.objects {
        let shape = model
            .shapes
            .get(object.shape_index as usize)
            .ok_or_else(|| LoadError::Geometry {
                model: model.name.to_owned(),
                shape: object.name.to_owned(),
                message: "object references a missing shape",
            })?;
        if shape.vertex_buffers.is_empty() {
            return Err(geometry_error(model, shape, "shape has no vertex stream"));
        }
        let mut mesh = Mesh {
            name: if object.name.is_empty() {
                model
                    .object_nodes
                    .entries
                    .get(object.visibility_node_index as usize)
                    .and_then(|entry| entry.name)
                    .filter(|name| !name.is_empty())
                    .unwrap_or(shape.name)
                    .to_owned()
            } else {
                object.name.to_owned()
            },
            material_index: material_base + object.material_index as usize,
            visible: model
                .object_node_values
                .get(object.visibility_node_index as usize)
                .map(|node| node.visible)
                .unwrap_or(object.visible),
            render_priority: object.render_priority,
            ..Mesh::default()
        };
        for face_group in &shape.face_groups {
            append_face_group(model, shape, face_group, &mut mesh)?;
        }
        meshes.push(mesh);
    }
    meshes.sort_by_key(|mesh| mesh.render_priority);
    Ok(Model {
        name: model.name.to_owned(),
        transform,
        meshes,
        visible: model.visible,
        skeleton: load_skeleton(model),
    })
}

fn load_skeleton(model: &CgfxModel<'_>) -> Skeleton {
    let parsed = model.skeleton.as_ref();
    Skeleton {
        bones: parsed
            .map(|skeleton| {
                skeleton
                    .bones
                    .iter()
                    .map(|bone| Bone {
                        name: bone.name.to_owned(),
                        parent_index: (bone.parent_id >= 0).then_some(bone.parent_id as usize),
                        scale: Vec3::from_array(bone.scale),
                        rotation: skeleton_rotation(bone.rotation),
                        translation: Vec3::from_array(bone.translation),
                        inverse_bind_matrix: Some(matrix_4x3(bone.inverse_bind_matrix)),
                        billboard_mode: bone.billboard_mode,
                        segment_scale_compensate: bone.segment_scale_compensate,
                    })
                    .collect()
            })
            .unwrap_or_default(),
        scaling_rule: parsed.map_or(0, |skeleton| skeleton.scaling_rule),
        translation_animation_enabled: parsed
            .is_some_and(|skeleton| skeleton.translate_animation_enabled),
    }
}

fn matrix_4x3(value: [[f32; 4]; 3]) -> Mat4 {
    Mat4::from_cols_array(&[
        value[0][0],
        value[1][0],
        value[2][0],
        0.0,
        value[0][1],
        value[1][1],
        value[2][1],
        0.0,
        value[0][2],
        value[1][2],
        value[2][2],
        0.0,
        value[0][3],
        value[1][3],
        value[2][3],
        1.0,
    ])
}

fn load_bch_mesh(
    bch: &Bch<'_>,
    model: &cgfx_parser::BchModel<'_>,
    object: &cgfx_parser::BchObject,
    name: String,
    material_index: usize,
) -> Result<Mesh, LoadError> {
    let mut mesh = Mesh {
        name,
        material_index,
        visible: object.visible,
        render_priority: object.render_priority as u8,
        ..Mesh::default()
    };
    for face in &object.faces {
        for &source_index in &face.indices {
            let base = object
                .vertex_layout
                .data_offset
                .checked_add(usize::from(source_index) * usize::from(object.vertex_layout.stride))
                .ok_or_else(|| LoadError::Geometry {
                    model: "<BCH>".to_owned(),
                    shape: mesh.name.clone(),
                    message: "vertex offset overflow",
                })?;
            let mut vertex = Vertex::default();
            let mut has_joints = false;
            let mut has_weights = false;
            for attribute in &object.vertex_layout.attributes {
                let values = read_bch_attribute(
                    bch.bytes(),
                    base + usize::from(attribute.byte_offset),
                    *attribute,
                )
                .ok_or_else(|| LoadError::Geometry {
                    model: "<BCH>".to_owned(),
                    shape: mesh.name.clone(),
                    message: "vertex attribute is out of bounds",
                })?;
                let scales = object.vertex_layout.scales;
                match attribute.semantic {
                    0 => {
                        vertex.position = [
                            values[0] * scales.position + scales.position_offset[0],
                            values[1] * scales.position + scales.position_offset[1],
                            values[2] * scales.position + scales.position_offset[2],
                        ];
                    }
                    1 => {
                        vertex.normal = [
                            values[0] * scales.normal,
                            values[1] * scales.normal,
                            values[2] * scales.normal,
                        ];
                    }
                    3 => {
                        vertex.color = values.map(|value| value * scales.color);
                    }
                    4..=6 => {
                        let tex_coord = [
                            values[0] * scales.tex_coord[0],
                            values[1] * scales.tex_coord[0],
                        ];
                        match attribute.semantic {
                            4 => {
                                vertex.tex_coord = tex_coord;
                                if attribute.component_count >= 3 {
                                    vertex.tex_coord_q[0] = values[2] * scales.tex_coord[0];
                                }
                            }
                            5 => {
                                vertex.tex_coord1 = tex_coord;
                                if attribute.component_count >= 3 {
                                    vertex.tex_coord_q[1] = values[2] * scales.tex_coord[1];
                                }
                            }
                            _ => {
                                vertex.tex_coord2 = tex_coord;
                                if attribute.component_count >= 3 {
                                    vertex.tex_coord_q[2] = values[2] * scales.tex_coord[2];
                                }
                            }
                        }
                    }
                    7 => {
                        has_joints = true;
                        for (target, value) in vertex.joints.iter_mut().zip(values) {
                            let local = value as usize;
                            *target = face.bone_nodes.get(local).copied().unwrap_or(local as u16);
                        }
                    }
                    8 => {
                        has_weights = true;
                        vertex.weights = values.map(|value| value * scales.bone_weight);
                    }
                    _ => {}
                }
            }
            if !has_joints && face.bone_nodes.len() <= 4 {
                for (target, source) in vertex.joints.iter_mut().zip(&face.bone_nodes) {
                    *target = *source;
                }
            }
            if !has_weights {
                vertex.weights = [1.0, 0.0, 0.0, 0.0];
            }
            if face.skinning_mode == 1
                && let Some(transform) = bch_bind_global(model, usize::from(vertex.joints[0]))
            {
                vertex.position = transform
                    .transform_point3(Vec3::from_array(vertex.position))
                    .to_array();
                vertex.normal = transform
                    .transform_vector3(Vec3::from_array(vertex.normal))
                    .normalize_or_zero()
                    .to_array();
            }
            mesh.indices.push(mesh.vertices.len() as u32);
            mesh.vertices.push(vertex);
        }
    }
    Ok(mesh)
}

fn bch_bind_global(model: &cgfx_parser::BchModel<'_>, index: usize) -> Option<Mat4> {
    let bone = model.bones.get(index)?;
    let rotation = skeleton_rotation(bone.rotation);
    let local = Mat4::from_scale_rotation_translation(
        Vec3::from_array(bone.scale),
        rotation,
        Vec3::from_array(bone.translation),
    );
    Some(if bone.parent_id >= 0 {
        bch_bind_global(model, bone.parent_id as usize)? * local
    } else {
        local
    })
}

fn read_bch_attribute(
    bytes: &[u8],
    offset: usize,
    attribute: cgfx_parser::BchVertexAttribute,
) -> Option<[f32; 4]> {
    let mut output = [0.0; 4];
    let width = match attribute.data_type {
        0 | 1 => 1,
        2 => 2,
        3 => 4,
        _ => return None,
    };
    let count = usize::from(attribute.component_count).min(4);
    let source = bytes.get(offset..offset.checked_add(width * count)?)?;
    for (component, target) in output.iter_mut().take(count).enumerate() {
        let position = component * width;
        *target = match attribute.data_type {
            0 => f32::from(source[position] as i8),
            1 => f32::from(source[position]),
            2 => f32::from(i16::from_le_bytes([source[position], source[position + 1]])),
            3 => f32::from_le_bytes([
                source[position],
                source[position + 1],
                source[position + 2],
                source[position + 3],
            ]),
            _ => unreachable!(),
        };
    }
    Some(output)
}

fn append_face_group(
    model: &CgfxModel<'_>,
    shape: &cgfx_parser::CgfxShape<'_>,
    faces: &FaceGroup<'_>,
    output: &mut Mesh,
) -> Result<(), LoadError> {
    for source_index in faces.indices() {
        let mut vertex = Vertex::default();
        for attribute in &shape.fixed_attributes {
            apply_vertex_values(
                &mut vertex,
                attribute.semantic,
                attribute.component_count,
                attribute.value,
                faces,
            );
        }
        let mut has_bone_attribute = false;
        let mut has_weight_attribute = false;
        for buffer in &shape.vertex_buffers {
            let base = usize::from(source_index)
                .checked_mul(buffer.stride as usize)
                .ok_or_else(|| geometry_error(model, shape, "vertex offset overflow"))?;
            for attribute in &buffer.attributes {
                let values = read_attribute(buffer, base, attribute)
                    .ok_or_else(|| geometry_error(model, shape, "vertex attribute is out of bounds"))?;
                apply_attribute(&mut vertex, attribute, values, faces);
                has_bone_attribute |= attribute.semantic == VertexSemantic::BoneIndex;
                has_weight_attribute |= attribute.semantic == VertexSemantic::BoneWeight;
            }
        }
        for (value, offset) in vertex.position.iter_mut().zip(shape.position_offset.iter()) {
            *value += *offset;
        }
        apply_implicit_cgfx_skinning(
            &mut vertex,
            &faces.bone_nodes,
            faces.skinning_mode,
            has_bone_attribute,
            has_weight_attribute,
        );
        let bone = has_bone_attribute
            .then_some(u32::from(vertex.joints[0]))
            .or_else(|| faces.bone_nodes.first().copied());
        // NintendoWare treats a non-empty face bone palette as the rigid bind
        // node even when the skinning mode is None. Only smooth meshes keep
        // their bind-space positions for weighted animation evaluation.
        if faces.skinning_mode != SkinningMode::Smooth
            && let Some(bone) = bone
            && let Some(transform) = cgfx_bind_global(model, bone as usize)
        {
            if let Ok(bone) = u16::try_from(bone) {
                // Keep the rigid bind node after baking its rest transform so
                // later rest-relative bone matrices animate this vertex.
                vertex.joints[0] = bone;
            }
            vertex.position = transform
                .transform_point3(Vec3::from_array(vertex.position))
                .to_array();
            vertex.normal = transform
                .transform_vector3(Vec3::from_array(vertex.normal))
                .normalize_or_zero()
                .to_array();
        }
        output.indices.push(output.vertices.len() as u32);
        output.vertices.push(vertex);
    }
    Ok(())
}

fn apply_implicit_cgfx_skinning(
    vertex: &mut Vertex,
    bone_nodes: &[u32],
    skinning_mode: SkinningMode,
    has_bone_attribute: bool,
    has_weight_attribute: bool,
) {
    // A CGFX face group may omit per-vertex bone indices when the palette
    // itself is the implicit index sequence. This is common for one-bone
    // rigid-looking meshes, and also occurs with two weighted bones (for
    // example a prop plus its billboarded effect joint). Keep global skeleton
    // indices in Vertex so glTF JOINTS_0 addresses the skin.
    if !has_bone_attribute {
        for (target, source) in vertex.joints.iter_mut().zip(bone_nodes) {
            if let Ok(source) = u16::try_from(*source) {
                *target = source;
            }
        }
    }
    if skinning_mode == SkinningMode::Smooth && !has_weight_attribute && !bone_nodes.is_empty() {
        vertex.weights[0] = 1.0;
    }
}

fn cgfx_bind_global(model: &CgfxModel<'_>, index: usize) -> Option<Mat4> {
    let skeleton = model.skeleton.as_ref()?;
    let bone = skeleton.bones.get(index)?;
    let inverse_bind = matrix_4x3(bone.inverse_bind_matrix);
    if inverse_bind.determinant().abs() > f32::EPSILON {
        return Some(inverse_bind.inverse());
    }
    let rotation = skeleton_rotation(bone.rotation);
    let local = Mat4::from_scale_rotation_translation(
        Vec3::from_array(bone.scale),
        rotation,
        Vec3::from_array(bone.translation),
    );
    Some(if bone.parent_id >= 0 {
        cgfx_bind_global(model, bone.parent_id as usize)? * local
    } else {
        local
    })
}

/// NintendoWare skeletal SRT stores component angles as X/Y/Z but composes
/// them in Z/Y/X order. glam's intrinsic ZYX API takes the sequence angles,
/// so the source components are passed in reverse order.
fn skeleton_rotation(rotation: [f32; 3]) -> Quat {
    Quat::from_euler(EulerRot::ZYX, rotation[2], rotation[1], rotation[0])
}

fn geometry_error(
    model: &CgfxModel<'_>,
    shape: &cgfx_parser::CgfxShape<'_>,
    message: &'static str,
) -> LoadError {
    LoadError::Geometry {
        model: model.name.to_owned(),
        shape: shape.name.to_owned(),
        message,
    }
}

fn read_attribute(
    buffer: &VertexBuffer<'_>,
    vertex_base: usize,
    attribute: &VertexAttribute,
) -> Option<[f32; 4]> {
    let mut output = [0.0; 4];
    let start = vertex_base.checked_add(attribute.byte_offset as usize)?;
    let component_count = usize::try_from(attribute.component_count).ok()?.min(4);
    let width = match attribute.data_type {
        VertexDataType::SignedByte | VertexDataType::UnsignedByte => 1,
        VertexDataType::SignedShort => 2,
        VertexDataType::Float => 4,
        VertexDataType::Unknown(_) => return None,
    };
    let bytes = buffer
        .data
        .get(start..start.checked_add(component_count * width)?)?;
    for (component, value) in output.iter_mut().take(component_count).enumerate() {
        let offset = component * width;
        *value = match attribute.data_type {
            VertexDataType::SignedByte => f32::from(bytes[offset] as i8),
            VertexDataType::UnsignedByte => f32::from(bytes[offset]),
            VertexDataType::SignedShort => {
                f32::from(i16::from_le_bytes([bytes[offset], bytes[offset + 1]]))
            }
            VertexDataType::Float => f32::from_le_bytes([
                bytes[offset],
                bytes[offset + 1],
                bytes[offset + 2],
                bytes[offset + 3],
            ]),
            VertexDataType::Unknown(_) => unreachable!(),
        } * attribute.scale;
    }
    Some(output)
}

fn apply_attribute(
    vertex: &mut Vertex,
    attribute: &VertexAttribute,
    values: [f32; 4],
    faces: &FaceGroup<'_>,
) {
    apply_vertex_values(
        vertex,
        attribute.semantic,
        attribute.component_count,
        values,
        faces,
    );
}

fn apply_vertex_values(
    vertex: &mut Vertex,
    semantic: VertexSemantic,
    component_count: u32,
    values: [f32; 4],
    faces: &FaceGroup<'_>,
) {
    match semantic {
        VertexSemantic::Position => vertex.position.copy_from_slice(&values[..3]),
        VertexSemantic::Normal => vertex.normal.copy_from_slice(&values[..3]),
        VertexSemantic::Color => vertex.color = values,
        VertexSemantic::TexCoord0 => {
            vertex.tex_coord.copy_from_slice(&values[..2]);
            if component_count >= 3 {
                vertex.tex_coord_q[0] = values[2];
            }
        }
        VertexSemantic::TexCoord1 => {
            vertex.tex_coord1.copy_from_slice(&values[..2]);
            if component_count >= 3 {
                vertex.tex_coord_q[1] = values[2];
            }
        }
        VertexSemantic::TexCoord2 => {
            vertex.tex_coord2.copy_from_slice(&values[..2]);
            if component_count >= 3 {
                vertex.tex_coord_q[2] = values[2];
            }
        }
        VertexSemantic::BoneIndex => {
            let count = usize::try_from(component_count).unwrap_or(0).min(4);
            for (target, value) in vertex.joints.iter_mut().zip(values).take(count) {
                let local = value as usize;
                *target = faces.bone_nodes.get(local).copied().unwrap_or(local as u32) as u16;
            }
        }
        VertexSemantic::BoneWeight if faces.skinning_mode == SkinningMode::Smooth => {
            vertex.weights = values;
        }
        _ => {}
    }
}

fn choose_texture(
    material_name: &str,
    material_index: usize,
    textures: &[DecodedTexture],
) -> Option<usize> {
    let material = material_name.to_ascii_lowercase();
    let tokens = material
        .trim_start_matches("mat_")
        .trim_end_matches(|character: char| character.is_ascii_digit() || character == '_');
    textures
        .iter()
        .position(|texture| texture.name.to_ascii_lowercase().contains(tokens))
        .or_else(|| (material_index < textures.len()).then_some(material_index))
}

#[cfg(test)]
mod fog_tests {
    use super::*;

    #[test]
    fn cgfx_mapper_presence_enables_shader_texture_units() {
        let cgfx =
            cgfx_parser::parse_cgfx(include_bytes!("../../../banner_cgfx/entry_10.cgfx")).unwrap();
        let scene = Scene::from_cgfx(&cgfx).unwrap();

        assert_eq!(
            scene.materials[0]
                .pica_state
                .as_ref()
                .unwrap()
                .textures
                .map(|texture| texture.enabled),
            [true, false, false],
        );
        assert_eq!(
            scene.materials[2]
                .pica_state
                .as_ref()
                .unwrap()
                .textures
                .map(|texture| texture.enabled),
            [true, true, true],
        );
    }

    #[test]
    fn fates_none_skinning_faces_apply_their_bind_bones() {
        let cgfx =
            cgfx_parser::parse_cgfx(include_bytes!("../../../fates_cgfx/entry_00.cgfx")).unwrap();
        let scene = Scene::from_cgfx(&cgfx).unwrap();
        let sword = &scene.models[0].meshes[3];
        let (minimum, maximum) = sword.vertices.iter().fold(
            (Vec3::splat(f32::INFINITY), Vec3::splat(f32::NEG_INFINITY)),
            |(minimum, maximum), vertex| {
                let position = Vec3::from_array(vertex.position);
                (minimum.min(position), maximum.max(position))
            },
        );
        let extent = maximum - minimum;
        assert!(extent.y > extent.z * 4.0);
        assert!(minimum.y < 0.0 && maximum.y > 8.0);
        let sword_material = &scene.materials[sword.material_index];
        assert!(sword_material.fragment_lighting.samplers[0].absolute);
        assert!(sword_material.fragment_lighting.samplers[1].absolute);
    }

    #[test]
    fn xenoblade_static_field_and_monado_use_presentation_axes() {
        let cgfx = cgfx_parser::parse_cgfx(include_bytes!("../../../xenoblade_cgfx/entry_00.cgfx"))
            .unwrap();
        let scene = Scene::from_cgfx(&cgfx).unwrap();
        let model = &scene.models[0];
        let bounds = |mesh: &Mesh| {
            mesh.vertices.iter().fold(
                (Vec3::splat(f32::INFINITY), Vec3::splat(f32::NEG_INFINITY)),
                |(minimum, maximum), vertex| {
                    let position = Vec3::from_array(vertex.position);
                    (minimum.min(position), maximum.max(position))
                },
            )
        };
        let grass = model
            .meshes
            .iter()
            .find(|mesh| scene.materials[mesh.material_index].name == "grass")
            .unwrap();
        let monado = model
            .meshes
            .iter()
            .find(|mesh| scene.materials[mesh.material_index].name == "monado")
            .unwrap();
        let (grass_minimum, grass_maximum) = bounds(grass);
        let (monado_minimum, monado_maximum) = bounds(monado);
        let grass_extent = grass_maximum - grass_minimum;
        let monado_extent = monado_maximum - monado_minimum;

        assert!(grass_extent.y < grass_extent.x && grass_extent.y < grass_extent.z);
        assert!(
            monado_extent.y > monado_extent.x * 2.0,
            "unexpected Monado extent {monado_extent:?}"
        );
    }

    #[test]
    fn smooth_cgfx_faces_use_their_implicit_bone_palette() {
        let mut weighted = Vertex::default();
        weighted.weights = [0.75, 0.25, 0.0, 0.0];
        apply_implicit_cgfx_skinning(&mut weighted, &[3, 4], SkinningMode::Smooth, false, true);
        assert_eq!(weighted.joints, [3, 4, 0, 0]);
        assert_eq!(weighted.weights, [0.75, 0.25, 0.0, 0.0]);

        let mut single = Vertex::default();
        apply_implicit_cgfx_skinning(&mut single, &[5], SkinningMode::Smooth, false, false);
        assert_eq!(single.joints[0], 5);
        assert_eq!(single.weights[0], 1.0);
    }

    #[test]
    fn awakening_cube_texture_drives_camera_cube_sampling() {
        let cgfx = cgfx_parser::parse_cgfx(include_bytes!("../../../awakening_cgfx/entry_00.cgfx"))
            .unwrap();
        let scene = Scene::from_cgfx(&cgfx).unwrap();
        let material = scene
            .materials
            .iter()
            .find(|material| material.name == "wep_mat")
            .unwrap();

        assert_eq!(material.texture_names[0].as_deref(), Some("COMMON4"));
        assert_eq!(material.texture_transforms[0].projection, 1);
        assert_eq!(
            material.pica_state.as_ref().unwrap().textures[0].texture_type,
            1
        );
    }

    #[test]
    fn awakening_rigid_sword_vertices_retain_their_bind_bone() {
        let cgfx = cgfx_parser::parse_cgfx(include_bytes!("../../../awakening_cgfx/entry_00.cgfx"))
            .unwrap();
        let scene = Scene::from_cgfx(&cgfx).unwrap();
        let sword = scene.models[0]
            .meshes
            .iter()
            .find(|mesh| scene.materials[mesh.material_index].name == "wep_mat")
            .unwrap();

        assert!(
            sword
                .vertices
                .iter()
                .all(|vertex| vertex.joints[0] == 2 && vertex.weights[0] == 1.0)
        );
    }

    #[test]
    fn eshop_locale_texture_overrides_common_placeholder_by_name() {
        let common =
            cgfx_parser::parse_cgfx(include_bytes!("../../../eshop_cgfx/entry_00.cgfx")).unwrap();
        let usa_english =
            cgfx_parser::parse_cgfx(include_bytes!("../../../eshop_cgfx/entry_10.cgfx")).unwrap();
        let common_scene = Scene::from_cgfx(&common).unwrap();
        let common_logo = common_scene
            .textures
            .iter()
            .find(|texture| texture.name == "COMMON1")
            .unwrap();
        assert_eq!((common_logo.width, common_logo.height), (8, 8));

        let scene = Scene::from_cgfxs(&[common, usa_english]).unwrap();
        assert_eq!(scene.models.len(), 1);
        assert_eq!(scene.materials.len(), 3);
        assert_eq!(scene.textures.len(), 3);
        assert_eq!(scene.animations.len(), 1);
        assert_eq!(scene.lights.len(), 2);
        assert_eq!(scene.environments.len(), 1);

        let logo_texture_index = scene
            .textures
            .iter()
            .position(|texture| texture.name == "COMMON1")
            .unwrap();
        let logo_texture = &scene.textures[logo_texture_index];
        assert_eq!((logo_texture.width, logo_texture.height), (512, 128));

        let logo_material = scene
            .materials
            .iter()
            .find(|material| material.name == "M_logo_00")
            .unwrap();
        assert_eq!(logo_material.texture_names[0].as_deref(), Some("COMMON1"));
        assert_eq!(logo_material.texture_indices[0], Some(logo_texture_index));
    }

    #[test]
    fn pushmo_locale_texture_rebinds_existing_common_material_by_name() {
        let common =
            cgfx_parser::parse_cgfx(include_bytes!("../../../pushmo_cgfx/entry_00.cgfx")).unwrap();
        let english =
            cgfx_parser::parse_cgfx(include_bytes!("../../../pushmo_cgfx/entry_10.cgfx")).unwrap();
        let common_scene = Scene::from_cgfx(&common).unwrap();
        let common_logo = common_scene
            .materials
            .iter()
            .find(|material| material.name == "mt_TtlLogo")
            .unwrap();
        assert_eq!(common_logo.texture_names[0].as_deref(), Some("TEX1"));
        assert!(
            common_logo.texture_indices[0]
                .is_some_and(|index| common_scene.textures[index].name != "TEX1")
        );

        let scene = Scene::from_cgfxs(&[common, english]).unwrap();
        let logo_texture_index = scene
            .textures
            .iter()
            .position(|texture| texture.name == "TEX1")
            .unwrap();
        let logo_material = scene
            .materials
            .iter()
            .find(|material| material.name == "mt_TtlLogo")
            .unwrap();
        assert_eq!(logo_material.texture_indices[0], Some(logo_texture_index));
    }

    #[test]
    fn fixed_primary_alpha_reaches_animal_crossing_logo_vertices() {
        let cgfx = cgfx_parser::parse_cgfx(include_bytes!(
            "../../../animal_crossing_new_leaf_cgfx/entry_00.cgfx"
        ))
        .unwrap();
        let scene = Scene::from_cgfx(&cgfx).unwrap();
        let logo_meshes = scene.models[0]
            .meshes
            .iter()
            .filter(|mesh| scene.materials[mesh.material_index].name == "m_logo")
            .collect::<Vec<_>>();

        assert_eq!(
            logo_meshes
                .iter()
                .filter(|mesh| mesh
                    .vertices
                    .iter()
                    .all(|vertex| vertex.color == [1.0, 1.0, 1.0, 0.0]))
                .count(),
            2
        );
    }

    #[test]
    fn kingdom_hearts_sora_rotation_matches_authoritative_bind_pose() {
        let cgfx = cgfx_parser::parse_cgfx(include_bytes!(
            "../../../kingdom_hearts_3d_cgfx/entry_00.cgfx"
        ))
        .unwrap();
        let scene = Scene::from_cgfx(&cgfx).unwrap();
        let skeleton = &scene.models[0].skeleton;
        let sora = skeleton
            .bones
            .iter()
            .position(|bone| bone.name == "p_ex01_hara")
            .unwrap();
        let (_, bind_rotation, _) = skeleton.rest_locals()[sora].to_scale_rotation_translation();

        assert!(1.0 - skeleton.bones[sora].rotation.dot(bind_rotation).abs() < 0.00001);
    }

    #[test]
    fn animal_crossing_rigid_cloth_uses_authoritative_bind_matrices() {
        let cgfx = cgfx_parser::parse_cgfx(include_bytes!(
            "../../../animal_crossing_new_leaf_cgfx/entry_00.cgfx"
        ))
        .unwrap();
        let scene = Scene::from_cgfx(&cgfx).unwrap();
        let cloth = scene.models[0]
            .meshes
            .iter()
            .find(|mesh| scene.materials[mesh.material_index].name == "cloth")
            .unwrap();
        let evaluation = scene.evaluate_group(0, 0.0).unwrap();
        let (minimum, maximum) = cloth.vertices.iter().fold(
            (Vec3::splat(f32::INFINITY), Vec3::splat(f32::NEG_INFINITY)),
            |(minimum, maximum), vertex| {
                let matrix = vertex
                    .joints
                    .iter()
                    .zip(vertex.weights)
                    .filter_map(|(joint, weight)| {
                        evaluation.models[0]
                            .bone_matrices
                            .get(usize::from(*joint))
                            .map(|matrix| *matrix * weight)
                    })
                    .fold(Mat4::ZERO, |sum, matrix| sum + matrix);
                let position = matrix.transform_point3(Vec3::from_array(vertex.position));
                (minimum.min(position), maximum.max(position))
            },
        );

        assert!((maximum - minimum).max_element() < 8.0);
    }

    #[test]
    fn decodes_native_pica_fog_lut_values_and_signed_differences() {
        let mut words = [0_u32; 137];
        words[5] = 0;
        words[6] = 0x000f_00e6;
        let encoded = (1024 << 13) | 0x1f00;
        words[7] = encoded;
        words[8] = 0x07ff_00e8;
        words[9..136].fill(encoded);
        let buffer = cgfx_parser::CgfxFogBuffer { offset: 0, words };
        let lut = cgfx_fog_lut(&buffer).unwrap();
        assert_eq!(lut.len(), 128);
        assert!((lut[0][0] - 1024.0 / 2047.0).abs() < 0.0001);
        assert!((lut[0][1] - (-256.0 / 2047.0)).abs() < 0.0001);
    }
}
