use cgfx_parser::{
    AnimatedValue, AnimationTrackData, Interpolation, KeyFrameCurve, MaterialAnimationTarget,
    RepeatMode,
};
use glam::{EulerRot, Mat4, Quat, Vec3};

use crate::{AnimationClip, AnimationKind, Material, Scene, TextureTransform};

#[derive(Debug, Clone)]
pub struct EvaluatedScene {
    pub frame: f32,
    pub models: Vec<EvaluatedModel>,
    pub materials: Vec<EvaluatedMaterial>,
    pub fogs: Vec<EvaluatedFog>,
}

#[derive(Debug, Clone)]
pub struct EvaluatedModel {
    /// Host-supplied transform applied outside the authored model transform.
    ///
    /// The Nintendo 3DS HOME Menu uses this level for its procedural banner
    /// turn, leaving the CGFX model and bone transforms untouched.
    pub presentation_transform: Mat4,
    pub bone_matrices: Vec<Mat4>,
    pub mesh_visibility: Vec<bool>,
}

#[derive(Debug, Clone)]
pub struct EvaluatedMaterial {
    pub diffuse: [f32; 4],
    pub colors: [[f32; 4]; 11],
    pub texture_index: Option<usize>,
    pub texture_indices: [Option<usize>; 3],
    pub texture_transforms: [TextureTransform; 3],
}

#[derive(Debug, Clone, Copy)]
pub struct EvaluatedFog {
    pub color: [f32; 4],
}

impl From<&Material> for EvaluatedMaterial {
    fn from(material: &Material) -> Self {
        Self {
            diffuse: material.diffuse,
            colors: material.colors,
            texture_index: material.texture_index,
            texture_indices: material.texture_indices,
            texture_transforms: material.texture_transforms,
        }
    }
}

impl Scene {
    /// Returns the scene's unanimated pose in the same representation used by
    /// sampled animation clips. This is useful for presentation-time motion
    /// that is supplied by the host rather than stored as a CGFX `CANM`.
    pub fn rest_evaluation(&self, frame: f32) -> EvaluatedScene {
        self.base_evaluation(frame)
    }

    pub fn evaluate(&self, animation_index: usize, frame: f32) -> Option<EvaluatedScene> {
        self.animations
            .get(animation_index)
            .map(|clip| self.evaluate_clip(clip, frame))
    }

    /// Evaluates all animation categories sharing the selected clip's name.
    ///
    /// CGFX stores skeletal, material, visibility, and environmental animation
    /// controllers in separate dictionaries even when they form one logical
    /// animation. This combines those parallel clips into one scene result.
    pub fn evaluate_group(&self, animation_index: usize, frame: f32) -> Option<EvaluatedScene> {
        let selected = self.animations.get(animation_index)?;
        let indices = self
            .animations
            .iter()
            .enumerate()
            .filter_map(|(index, clip)| (clip.name == selected.name).then_some(index))
            .collect::<Vec<_>>();
        self.evaluate_set(&indices, frame)
    }

    /// Evaluates one logical animation group from every composed resource layer.
    ///
    /// The selected clip chooses the group for its own layer. Other layers use
    /// their first group, allowing a common CBMD scene and its locale-specific
    /// model/material controllers to play concurrently.
    pub fn evaluate_composed(&self, animation_index: usize, frame: f32) -> Option<EvaluatedScene> {
        let selected = self.animations.get(animation_index)?;
        let mut layers = self
            .animations
            .iter()
            .map(|animation| animation.layer)
            .collect::<Vec<_>>();
        layers.sort_unstable();
        layers.dedup();

        let mut indices = Vec::new();
        for layer in layers {
            let name = if layer == selected.layer {
                selected.name.as_str()
            } else {
                self.animations
                    .iter()
                    .find(|animation| animation.layer == layer)?
                    .name
                    .as_str()
            };
            indices.extend(
                self.animations
                    .iter()
                    .enumerate()
                    .filter_map(|(index, animation)| {
                        (animation.layer == layer && animation.name == name).then_some(index)
                    }),
            );
        }
        self.evaluate_set(&indices, frame)
    }

    /// Evaluates and combines explicitly selected parallel animation clips.
    pub fn evaluate_set(&self, animation_indices: &[usize], frame: f32) -> Option<EvaluatedScene> {
        let mut output = self.base_evaluation(frame);
        let mut evaluated_any = false;
        for &index in animation_indices {
            let Some(clip) = self.animations.get(index) else {
                continue;
            };
            evaluated_any = true;
            let evaluated = self.evaluate_clip(clip, frame);
            match clip.kind {
                AnimationKind::Skeletal => {
                    for (model_index, (target, source)) in
                        output.models.iter_mut().zip(evaluated.models).enumerate()
                    {
                        let Some(model) = self.models.get(model_index) else {
                            continue;
                        };
                        for (bone_index, (target, source)) in target
                            .bone_matrices
                            .iter_mut()
                            .zip(source.bone_matrices)
                            .enumerate()
                        {
                            if skeletal_clip_affects_bone(clip, model, bone_index) {
                                *target = source;
                            }
                        }
                    }
                }
                AnimationKind::Visibility => {
                    for (model_index, (target, source)) in
                        output.models.iter_mut().zip(evaluated.models).enumerate()
                    {
                        let Some(model) = self.models.get(model_index) else {
                            continue;
                        };
                        for (mesh_index, (target, source)) in target
                            .mesh_visibility
                            .iter_mut()
                            .zip(source.mesh_visibility)
                            .enumerate()
                        {
                            if model.meshes.get(mesh_index).is_some_and(|mesh| {
                                clip.tracks.iter().any(|track| {
                                    track.name == mesh.name
                                        && matches!(
                                            &track.data,
                                            AnimationTrackData::Visibility { .. }
                                        )
                                })
                            }) {
                                *target = source;
                            }
                        }
                    }
                }
                AnimationKind::Material => {
                    for (material_index, (target, source)) in output
                        .materials
                        .iter_mut()
                        .zip(evaluated.materials)
                        .enumerate()
                    {
                        if self
                            .materials
                            .get(material_index)
                            .is_some_and(|material| material_clip_targets(clip, &material.name))
                        {
                            *target = source;
                        }
                    }
                }
                AnimationKind::Fog => {
                    for (fog_index, (target, source)) in
                        output.fogs.iter_mut().zip(evaluated.fogs).enumerate()
                    {
                        if self
                            .fogs
                            .get(fog_index)
                            .is_some_and(|fog| fog_clip_targets(clip, &fog.name, self.fogs.len()))
                        {
                            *target = source;
                        }
                    }
                }
                AnimationKind::Camera | AnimationKind::Light => {}
            }
        }
        evaluated_any.then_some(output)
    }

    pub fn evaluate_clip(&self, clip: &AnimationClip, frame: f32) -> EvaluatedScene {
        let frame = normalize_clip_frame(clip, frame);
        let models = self
            .models
            .iter()
            .map(|model| {
                let rest_globals = skeleton_globals(&model.skeleton, None, frame);
                let animated_globals = if clip.kind == AnimationKind::Skeletal {
                    skeleton_globals(&model.skeleton, Some(clip), frame)
                } else {
                    rest_globals.clone()
                };
                let bone_matrices = animated_globals
                    .iter()
                    .zip(&rest_globals)
                    .map(|(animated, rest)| animation_delta(*animated, *rest))
                    .collect();
                let mesh_visibility = model
                    .meshes
                    .iter()
                    .map(|mesh| {
                        if clip.kind != AnimationKind::Visibility {
                            return mesh.visible;
                        }
                        clip.tracks
                            .iter()
                            .find(|track| track.name == mesh.name)
                            .and_then(|track| match &track.data {
                                AnimationTrackData::Visibility {
                                    default_value,
                                    values,
                                } => {
                                    let index = frame.max(0.0).floor() as usize;
                                    Some(values.get(index).copied().unwrap_or(*default_value))
                                }
                                _ => None,
                            })
                            .unwrap_or(mesh.visible)
                    })
                    .collect();
                EvaluatedModel {
                    presentation_transform: Mat4::IDENTITY,
                    bone_matrices,
                    mesh_visibility,
                }
            })
            .collect();
        let mut materials = self
            .materials
            .iter()
            .map(EvaluatedMaterial::from)
            .collect::<Vec<_>>();
        if clip.kind == AnimationKind::Material {
            for track in &clip.tracks {
                let material_name = material_name_from_track(&track.name);
                let Some((_, material)) = self
                    .materials
                    .iter()
                    .enumerate()
                    .find(|(_, material)| material.name == material_name)
                else {
                    continue;
                };
                let material_index = self
                    .materials
                    .iter()
                    .position(|candidate| std::ptr::eq(candidate, material))
                    .expect("material belongs to scene");
                match &track.data {
                    AnimationTrackData::Material { target, values } => apply_material_track(
                        &mut materials[material_index],
                        *target,
                        values,
                        frame,
                        clip,
                        self,
                    ),
                    AnimationTrackData::MaterialTexture {
                        unit,
                        value,
                        texture_names,
                    } => apply_material_texture_track(
                        &mut materials[material_index],
                        *unit,
                        value,
                        texture_names,
                        frame,
                        self,
                    ),
                    _ => {}
                }
            }
        }
        let mut fogs = self
            .fogs
            .iter()
            .map(|fog| EvaluatedFog { color: fog.color })
            .collect::<Vec<_>>();
        if clip.kind == AnimationKind::Fog {
            for track in &clip.tracks {
                let AnimationTrackData::Color { values, exists } = &track.data else {
                    continue;
                };
                let target_name = resource_name_from_track(&track.name, "Fogs");
                let Some(fog_index) = self
                    .fogs
                    .iter()
                    .position(|fog| fog.name == target_name)
                    .or_else(|| (self.fogs.len() == 1).then_some(0))
                else {
                    continue;
                };
                for index in 0..4 {
                    if exists[index] {
                        fogs[fog_index].color[index] = sample_value(&values[index], frame);
                    }
                }
            }
        }
        EvaluatedScene {
            frame,
            models,
            materials,
            fogs,
        }
    }

    fn base_evaluation(&self, frame: f32) -> EvaluatedScene {
        EvaluatedScene {
            frame,
            models: self
                .models
                .iter()
                .map(|model| EvaluatedModel {
                    presentation_transform: Mat4::IDENTITY,
                    bone_matrices: vec![Mat4::IDENTITY; model.skeleton.bones.len()],
                    mesh_visibility: model.meshes.iter().map(|mesh| mesh.visible).collect(),
                })
                .collect(),
            materials: self.materials.iter().map(EvaluatedMaterial::from).collect(),
            fogs: self
                .fogs
                .iter()
                .map(|fog| EvaluatedFog { color: fog.color })
                .collect(),
        }
    }
}

impl EvaluatedScene {
    /// Applies the HOME Menu's procedural banner-root turn and NintendoWare
    /// billboard compensation to the evaluated pose.
    ///
    /// `camera_world` is the camera's world transform. Billboard modes 1/3
    /// remain parallel to its image plane, modes 2/4 face its position, and
    /// modes 5/6 apply the corresponding Y-axis-only behavior.
    pub fn apply_home_menu_presentation(&mut self, scene: &Scene, angle: f32, camera_world: Mat4) {
        let presentation = Mat4::from_rotation_y(angle);
        for (model_index, model) in scene.models.iter().enumerate() {
            let Some(evaluated) = self.models.get_mut(model_index) else {
                continue;
            };
            evaluated.presentation_transform = presentation;
            apply_billboards(model, evaluated, presentation, camera_world);
        }
    }

    /// Applies a local-space rotation to one bone relative to its rest pose.
    ///
    /// CGFX banners can rely on HOME Menu presentation behavior for motion
    /// without embedding a `CANM` clip. The resulting matrices include the
    /// selected bone's descendants and can be uploaded with `apply_evaluation`.
    pub fn set_rest_pose_bone_rotation(
        &mut self,
        scene: &Scene,
        model_index: usize,
        bone_index: usize,
        rotation: Quat,
    ) -> bool {
        let Some(model) = scene.models.get(model_index) else {
            return false;
        };
        let Some(target) = self.models.get_mut(model_index) else {
            return false;
        };
        if bone_index >= model.skeleton.bones.len() {
            return false;
        }
        let rest_globals = model.skeleton.rest_globals();
        let mut posed_locals = model.skeleton.rest_locals();
        let (scale, rest_rotation, translation) =
            posed_locals[bone_index].to_scale_rotation_translation();
        posed_locals[bone_index] = Mat4::from_scale_rotation_translation(
            scale,
            (rest_rotation * rotation).normalize(),
            translation,
        );
        let posed_globals = globals_from_locals(&model.skeleton, &posed_locals);
        target.bone_matrices = posed_globals
            .iter()
            .zip(rest_globals)
            .map(|(posed, rest)| *posed * rest.inverse())
            .collect();
        true
    }
}

fn globals_from_locals(skeleton: &crate::Skeleton, locals: &[Mat4]) -> Vec<Mat4> {
    let mut globals = Vec::with_capacity(skeleton.bones.len());
    for (index, bone) in skeleton.bones.iter().enumerate() {
        let local = locals.get(index).copied().unwrap_or(Mat4::IDENTITY);
        let global = bone
            .parent_index
            .filter(|parent| *parent < index)
            .map(|parent| globals[parent] * local)
            .unwrap_or(local);
        globals.push(global);
    }
    globals
}

fn apply_billboards(
    model: &crate::Model,
    evaluated: &mut EvaluatedModel,
    presentation: Mat4,
    camera_world: Mat4,
) {
    if model.skeleton.bones.is_empty()
        || !model
            .skeleton
            .bones
            .iter()
            .any(|bone| bone.billboard_mode != 0)
    {
        return;
    }

    let rest_globals = skeleton_globals(&model.skeleton, None, 0.0);
    let original_globals = evaluated
        .bone_matrices
        .iter()
        .zip(&rest_globals)
        .map(|(delta, rest)| *delta * *rest)
        .collect::<Vec<_>>();
    let model_world = presentation * model.transform;
    let inverse_model_world = model_world.inverse();
    let (_, camera_rotation, camera_position) = camera_world.to_scale_rotation_translation();
    let camera_up = camera_rotation * Vec3::Y;
    let mut corrections = vec![Mat4::IDENTITY; original_globals.len()];

    for (index, bone) in model.skeleton.bones.iter().enumerate() {
        let inherited = bone
            .parent_index
            .filter(|parent| *parent < corrections.len())
            .map_or(Mat4::IDENTITY, |parent| corrections[parent]);
        let inherited_global = inherited * original_globals[index];
        if bone.billboard_mode == 0 {
            corrections[index] = inherited;
            evaluated.bone_matrices[index] = inherited_global * rest_globals[index].inverse();
            continue;
        }

        let world = model_world * inherited_global;
        let (scale, current_rotation, position) = world.to_scale_rotation_translation();
        let viewpoint = matches!(bone.billboard_mode, 2 | 4 | 6);
        let y_axial = matches!(bone.billboard_mode, 5 | 6);
        let desired_rotation = if y_axial {
            y_axial_billboard_rotation(
                current_rotation,
                position,
                camera_position,
                camera_rotation,
                viewpoint,
            )
        } else if viewpoint {
            viewpoint_billboard_rotation(position, camera_position, camera_up)
                .unwrap_or(camera_rotation)
        } else {
            camera_rotation
        };
        let corrected_world =
            Mat4::from_scale_rotation_translation(scale, desired_rotation, position);
        let corrected_global = inverse_model_world * corrected_world;
        corrections[index] = corrected_global * original_globals[index].inverse();
        evaluated.bone_matrices[index] = corrected_global * rest_globals[index].inverse();
    }
}

fn viewpoint_billboard_rotation(position: Vec3, camera: Vec3, up: Vec3) -> Option<Quat> {
    let forward = (camera - position).normalize_or_zero();
    if forward.length_squared() == 0.0 {
        return None;
    }
    let right = up.cross(forward).normalize_or_zero();
    if right.length_squared() == 0.0 {
        return None;
    }
    let corrected_up = forward.cross(right).normalize_or_zero();
    Some(Quat::from_mat3(&glam::Mat3::from_cols(
        right,
        corrected_up,
        forward,
    )))
}

fn y_axial_billboard_rotation(
    current: Quat,
    position: Vec3,
    camera_position: Vec3,
    camera_rotation: Quat,
    viewpoint: bool,
) -> Quat {
    let forward = if viewpoint {
        let mut direction = camera_position - position;
        direction.y = 0.0;
        direction.normalize_or_zero()
    } else {
        let mut direction = camera_rotation * Vec3::Z;
        direction.y = 0.0;
        direction.normalize_or_zero()
    };
    if forward.length_squared() == 0.0 {
        return current;
    }
    Quat::from_rotation_y(forward.x.atan2(forward.z))
}

fn animation_delta(animated: Mat4, rest: Mat4) -> Mat4 {
    animated * rest.inverse()
}

fn normalize_clip_frame(clip: &AnimationClip, frame: f32) -> f32 {
    if clip.looping && clip.frame_count > 0.0 {
        frame.rem_euclid(clip.frame_count)
    } else {
        frame.clamp(0.0, clip.frame_count.max(0.0))
    }
}

fn skeleton_globals(
    skeleton: &crate::Skeleton,
    clip: Option<&AnimationClip>,
    frame: f32,
) -> Vec<Mat4> {
    if clip.is_none() {
        return skeleton.rest_globals();
    }
    let mut globals: Vec<Mat4> = Vec::with_capacity(skeleton.bones.len());
    let mut local_scales: Vec<Vec3> = Vec::with_capacity(skeleton.bones.len());
    for (index, bone) in skeleton.bones.iter().enumerate() {
        // NintendoWare evaluates animated skeletons from the authored SRT
        // channels, including their DCC scale-compensation values. The inverse
        // bind matrices are authoritative for the stopped/rest pose, but
        // decomposing those matrices here discards the Maya joint scales that
        // segment-scale compensation needs.
        let mut scale = bone.scale;
        let mut rotation = bone.rotation;
        let mut translation = bone.translation;
        let mut orbit_rotation = None;
        let mut baked_global = None;
        if let Some(track) = clip.and_then(|clip| {
            clip.tracks
                .iter()
                .find(|track| track.name == bone.name || track.name.ends_with(&bone.name))
        }) {
            match &track.data {
                AnimationTrackData::Transform {
                    scale: values_scale,
                    rotation: values_rotation,
                    translation: values_translation,
                } => {
                    scale = sample_vec3(values_scale, frame, scale);
                    let (rest_z, rest_y, rest_x) = rotation.to_euler(EulerRot::ZYX);
                    let euler =
                        sample_vec3(values_rotation, frame, Vec3::new(rest_x, rest_y, rest_z));
                    rotation = Quat::from_euler(EulerRot::ZYX, euler.z, euler.y, euler.x);
                    translation = sample_vec3(values_translation, frame, translation);
                    if clip.is_some_and(|clip| is_paired_banner_orbit(skeleton, clip, index, track))
                    {
                        // Nintendo's banner rigs use a pair of X-rotation
                        // tracks on oppositely translated rigid bones to make
                        // objects travel around the banner plane. The local X
                        // turn tips the object through depth; the matching
                        // parent-space Y turn carries its pivot around the
                        // logo. The second object is half a cycle behind and
                        // is naturally hidden by the logo's depth state.
                        orbit_rotation = Some(Quat::from_rotation_y(-(euler.x - rest_x)));
                    }
                }
                AnimationTrackData::QuaternionTransform {
                    scale: values_scale,
                    rotation: values_rotation,
                    translation: values_translation,
                    start_frame,
                } => {
                    scale = sample_frames3(values_scale, frame - start_frame, scale);
                    rotation = sample_frames4(values_rotation, frame - start_frame, rotation);
                    translation =
                        sample_frames3(values_translation, frame - start_frame, translation);
                }
                AnimationTrackData::MatrixTransform {
                    start_frame,
                    end_frame,
                    pre_repeat,
                    post_repeat,
                    matrices,
                } if !matrices.is_empty() => {
                    let index = matrix_frame_index(
                        frame,
                        *start_frame,
                        *end_frame,
                        *pre_repeat,
                        *post_repeat,
                        matrices.len(),
                    );
                    baked_global = Some(matrix_4x3(matrices[index]));
                }
                _ => {}
            }
        }
        if let Some(global) = baked_global {
            globals.push(global);
            local_scales.push(scale);
            continue;
        }
        if let Some(orbit) = orbit_rotation {
            translation = orbit * translation;
            rotation = orbit * rotation;
        }
        let global = if let Some(parent) = bone.parent_index.filter(|parent| *parent < index) {
            if bone.segment_scale_compensate {
                // Maya segment-scale compensation removes only the parent's
                // local joint scale. Cancelling the decomposed global scale
                // also removes intentional scale inherited from ancestors
                // (notably the 0.15 HOME Menu root used by New Leaf).
                globals[parent]
                    * Mat4::from_translation(translation)
                    * Mat4::from_scale(local_scales[parent].recip())
                    * Mat4::from_quat(rotation)
                    * Mat4::from_scale(scale)
            } else {
                globals[parent]
                    * Mat4::from_scale_rotation_translation(scale, rotation, translation)
            }
        } else {
            Mat4::from_scale_rotation_translation(scale, rotation, translation)
        };
        globals.push(global);
        local_scales.push(scale);
    }
    globals
}

fn is_paired_banner_orbit(
    skeleton: &crate::Skeleton,
    clip: &AnimationClip,
    bone_index: usize,
    track: &crate::AnimationTrack,
) -> bool {
    let Some(bone) = skeleton.bones.get(bone_index) else {
        return false;
    };
    if !is_x_rotation_only(track)
        || bone.translation.x.abs() < 0.001
        || bone.translation.y.abs() > 0.001
        || bone.translation.z.abs() > 0.001
    {
        return false;
    }

    skeleton.bones.iter().enumerate().any(|(index, other)| {
        index != bone_index
            && other.parent_index == bone.parent_index
            && (other.translation + bone.translation).length() < 0.001
            && clip
                .tracks
                .iter()
                .find(|candidate| {
                    candidate.name == other.name || candidate.name.ends_with(&other.name)
                })
                .is_some_and(is_x_rotation_only)
    })
}

fn is_x_rotation_only(track: &crate::AnimationTrack) -> bool {
    let AnimationTrackData::Transform {
        rotation,
        translation,
        ..
    } = &track.data
    else {
        return false;
    };
    !matches!(rotation[0], AnimatedValue::Absent)
        && matches!(rotation[1], AnimatedValue::Absent)
        && matches!(rotation[2], AnimatedValue::Absent)
        && translation
            .iter()
            .all(|value| matches!(value, AnimatedValue::Absent))
}

fn matrix_frame_index(
    frame: f32,
    start: f32,
    end: f32,
    pre_repeat: RepeatMode,
    post_repeat: RepeatMode,
    count: usize,
) -> usize {
    let duration = end - start;
    let repeat = if frame < start {
        pre_repeat
    } else if frame > end {
        post_repeat
    } else {
        RepeatMode::None
    };
    let sampled = if duration > 0.0 && !matches!(repeat, RepeatMode::None | RepeatMode::Unknown(_))
    {
        let cycles = ((frame - start) / duration).floor();
        let phase = (frame - start).rem_euclid(duration);
        if repeat == RepeatMode::Mirror && cycles as i64 & 1 != 0 {
            end - phase
        } else {
            start + phase
        }
    } else {
        frame.clamp(start, end)
    };
    ((sampled - start).floor().max(0.0) as usize).min(count - 1)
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

fn sample_vec3(values: &[AnimatedValue; 3], frame: f32, fallback: Vec3) -> Vec3 {
    let fallback = fallback.to_array();
    let sampled = std::array::from_fn(|index| match &values[index] {
        AnimatedValue::Absent => fallback[index],
        value => sample_value(value, frame),
    });
    let value = Vec3::from_array(sampled);
    if value.is_finite() {
        value
    } else {
        Vec3::from_array(fallback)
    }
}

fn sample_frames3(values: &[[f32; 3]], frame: f32, fallback: Vec3) -> Vec3 {
    if values.is_empty() {
        return fallback;
    }
    let left = frame.floor().max(0.0) as usize;
    let right = (left + 1).min(values.len() - 1);
    Vec3::from_array(values[left.min(values.len() - 1)])
        .lerp(Vec3::from_array(values[right]), frame.fract())
}

fn sample_frames4(values: &[[f32; 4]], frame: f32, fallback: Quat) -> Quat {
    if values.is_empty() {
        return fallback;
    }
    let left = frame.floor().max(0.0) as usize;
    let right = (left + 1).min(values.len() - 1);
    Quat::from_array(values[left.min(values.len() - 1)])
        .slerp(Quat::from_array(values[right]), frame.fract())
        .normalize()
}

fn material_name_from_track(track: &str) -> &str {
    resource_name_from_track(track, "Materials")
}

fn skeletal_clip_affects_bone(
    clip: &AnimationClip,
    model: &crate::Model,
    mut bone_index: usize,
) -> bool {
    loop {
        let Some(bone) = model.skeleton.bones.get(bone_index) else {
            return false;
        };
        if clip.tracks.iter().any(|track| {
            (track.name == bone.name || track.name.ends_with(&bone.name))
                && matches!(
                    &track.data,
                    AnimationTrackData::Transform { .. }
                        | AnimationTrackData::QuaternionTransform { .. }
                        | AnimationTrackData::MatrixTransform { .. }
                )
        }) {
            return true;
        }
        let Some(parent) = bone.parent_index else {
            return false;
        };
        bone_index = parent;
    }
}

fn material_clip_targets(clip: &AnimationClip, material_name: &str) -> bool {
    clip.tracks.iter().any(|track| {
        material_name_from_track(&track.name) == material_name
            && matches!(
                &track.data,
                AnimationTrackData::Material { .. } | AnimationTrackData::MaterialTexture { .. }
            )
    })
}

fn fog_clip_targets(clip: &AnimationClip, fog_name: &str, fog_count: usize) -> bool {
    clip.tracks.iter().any(|track| {
        matches!(&track.data, AnimationTrackData::Color { .. })
            && (resource_name_from_track(&track.name, "Fogs") == fog_name || fog_count == 1)
    })
}

fn resource_name_from_track<'a>(track: &'a str, group: &str) -> &'a str {
    track
        .strip_prefix(group)
        .and_then(|value| value.strip_prefix("[\""))
        .and_then(|value| value.split_once("\"]").map(|(name, _)| name))
        .unwrap_or(track)
}

fn apply_material_track(
    material: &mut EvaluatedMaterial,
    target: MaterialAnimationTarget,
    values: &[AnimatedValue],
    frame: f32,
    clip: &AnimationClip,
    scene: &Scene,
) {
    let sampled = values
        .iter()
        .map(|value| match value {
            AnimatedValue::Absent => None,
            value => Some(sample_value(value, frame)),
        })
        .collect::<Vec<_>>();
    match target {
        MaterialAnimationTarget::Emission => apply_sampled_color(&mut material.colors[0], &sampled),
        MaterialAnimationTarget::Ambient => apply_sampled_color(&mut material.colors[1], &sampled),
        MaterialAnimationTarget::Diffuse => {
            apply_sampled_color(&mut material.colors[2], &sampled);
            material.diffuse = material.colors[2];
        }
        MaterialAnimationTarget::Specular0 => {
            apply_sampled_color(&mut material.colors[3], &sampled)
        }
        MaterialAnimationTarget::Specular1 => {
            apply_sampled_color(&mut material.colors[4], &sampled)
        }
        MaterialAnimationTarget::Constant(index) if index < 6 => {
            apply_sampled_color(&mut material.colors[5 + index as usize], &sampled);
        }
        MaterialAnimationTarget::TextureIndex(unit) if unit < 3 => {
            if let Some(name_index) = sampled.first().copied().flatten() {
                let name_index = name_index.round().max(0.0) as usize;
                material.texture_indices[unit as usize] =
                    clip.texture_names.get(name_index).and_then(|name| {
                        scene
                            .textures
                            .iter()
                            .position(|texture| texture.name == *name)
                    });
                material.texture_index = material.texture_indices[0];
            }
        }
        MaterialAnimationTarget::TextureScale(unit) if unit < 3 => {
            let transform = &mut material.texture_transforms[unit as usize];
            transform.scale = [
                sampled
                    .first()
                    .copied()
                    .flatten()
                    .unwrap_or(transform.scale[0]),
                sampled
                    .get(1)
                    .copied()
                    .flatten()
                    .unwrap_or(transform.scale[1]),
            ];
        }
        MaterialAnimationTarget::TextureRotation(unit) if unit < 3 => {
            if let Some(rotation) = sampled.first().copied().flatten() {
                material.texture_transforms[unit as usize].rotation = rotation;
            }
        }
        MaterialAnimationTarget::TextureTranslation(unit) if unit < 3 => {
            let transform = &mut material.texture_transforms[unit as usize];
            transform.translation = [
                sampled
                    .first()
                    .copied()
                    .flatten()
                    .unwrap_or(transform.translation[0]),
                sampled
                    .get(1)
                    .copied()
                    .flatten()
                    .unwrap_or(transform.translation[1]),
            ];
        }
        _ => {}
    }
}

fn apply_material_texture_track(
    material: &mut EvaluatedMaterial,
    unit: u8,
    value: &AnimatedValue,
    texture_names: &[String],
    frame: f32,
    scene: &Scene,
) {
    let Some(target) = material.texture_indices.get_mut(unit as usize) else {
        return;
    };
    let name_index = sample_value(value, frame).round().max(0.0) as usize;
    *target = texture_names.get(name_index).and_then(|name| {
        scene
            .textures
            .iter()
            .position(|texture| texture.name == *name)
    });
    material.texture_index = material.texture_indices[0];
}

fn apply_sampled_color(color: &mut [f32; 4], sampled: &[Option<f32>]) {
    for (component, value) in color.iter_mut().zip(sampled) {
        if let Some(value) = value {
            *component = *value;
        }
    }
}

pub fn sample_value(value: &AnimatedValue, frame: f32) -> f32 {
    match value {
        AnimatedValue::Absent => 0.0,
        AnimatedValue::Constant(value) => *value,
        AnimatedValue::Curve(curve) => sample_curve(curve, frame),
    }
}

pub fn sample_curve(curve: &KeyFrameCurve, frame: f32) -> f32 {
    let Some(first) = curve.keys.first() else {
        return 0.0;
    };
    let Some(last) = curve.keys.last() else {
        return first.value;
    };
    let (frame, relative) = repeat_frame(curve, frame, first.value, last.value);
    if frame <= first.frame {
        return first.value + relative;
    }
    if frame >= last.frame {
        return last.value + relative;
    }
    let right = curve
        .keys
        .partition_point(|key| key.frame <= frame)
        .min(curve.keys.len() - 1);
    let left = right.saturating_sub(1);
    let a = curve.keys[left];
    let b = curve.keys[right];
    let distance = b.frame - a.frame;
    if distance <= f32::EPSILON {
        return a.value + relative;
    }
    let t = (frame - a.frame) / distance;
    let value = match curve.interpolation {
        Interpolation::Step => a.value,
        Interpolation::Linear => a.value + (b.value - a.value) * t,
        Interpolation::Hermite => {
            let t2 = t * t;
            let t3 = t2 * t;
            (2.0 * t3 - 3.0 * t2 + 1.0) * a.value
                + (t3 - 2.0 * t2 + t) * distance * a.out_slope
                + (-2.0 * t3 + 3.0 * t2) * b.value
                + (t3 - t2) * distance * b.in_slope
        }
    };
    value + relative
}

fn repeat_frame(curve: &KeyFrameCurve, frame: f32, first: f32, last: f32) -> (f32, f32) {
    let (boundary, repeat) = if frame < curve.start_frame {
        (curve.start_frame, curve.pre_repeat)
    } else if frame > curve.end_frame {
        (curve.end_frame, curve.post_repeat)
    } else {
        return (frame, 0.0);
    };
    let duration = curve.end_frame - curve.start_frame;
    if duration <= f32::EPSILON || matches!(repeat, RepeatMode::None | RepeatMode::Unknown(_)) {
        return (boundary, 0.0);
    }
    let cycles = ((frame - curve.start_frame) / duration).floor();
    let phase = (frame - curve.start_frame).rem_euclid(duration);
    let repeated = match repeat {
        RepeatMode::Mirror if cycles as i64 & 1 != 0 => curve.end_frame - phase,
        _ => curve.start_frame + phase,
    };
    let relative = if repeat == RepeatMode::RelativeRepeat {
        cycles * (last - first)
    } else {
        0.0
    };
    (repeated, relative)
}

#[cfg(test)]
mod tests {
    use cgfx_parser::{KeyFrame, KeyFrameCurve};

    use super::*;

    #[test]
    fn evaluates_linear_and_hermite_curves() {
        let mut curve = KeyFrameCurve {
            start_frame: 0.0,
            end_frame: 10.0,
            interpolation: Interpolation::Linear,
            pre_repeat: RepeatMode::None,
            post_repeat: RepeatMode::None,
            keys: vec![
                KeyFrame {
                    frame: 0.0,
                    value: 2.0,
                    in_slope: 0.0,
                    out_slope: 0.0,
                },
                KeyFrame {
                    frame: 10.0,
                    value: 4.0,
                    in_slope: 0.0,
                    out_slope: 0.0,
                },
            ],
        };
        assert_eq!(sample_curve(&curve, 5.0), 3.0);
        curve.interpolation = Interpolation::Hermite;
        assert_eq!(sample_curve(&curve, 5.0), 3.0);
    }

    #[test]
    fn repeats_relative_curves() {
        let curve = KeyFrameCurve {
            start_frame: 0.0,
            end_frame: 10.0,
            interpolation: Interpolation::Linear,
            pre_repeat: RepeatMode::RelativeRepeat,
            post_repeat: RepeatMode::RelativeRepeat,
            keys: vec![
                KeyFrame {
                    frame: 0.0,
                    value: 0.0,
                    in_slope: 0.0,
                    out_slope: 0.0,
                },
                KeyFrame {
                    frame: 10.0,
                    value: 1.0,
                    in_slope: 0.0,
                    out_slope: 0.0,
                },
            ],
        };
        assert!((sample_curve(&curve, 25.0) - 2.5).abs() < 0.0001);
    }

    #[test]
    fn baked_matrix_tracks_are_global_transforms() {
        let skeleton = crate::Skeleton {
            bones: vec![
                crate::Bone {
                    name: "parent".to_owned(),
                    parent_index: None,
                    scale: Vec3::ONE,
                    rotation: Quat::IDENTITY,
                    translation: Vec3::new(10.0, 0.0, 0.0),
                    inverse_bind_matrix: None,
                    billboard_mode: 0,
                    segment_scale_compensate: false,
                },
                crate::Bone {
                    name: "child".to_owned(),
                    parent_index: Some(0),
                    scale: Vec3::ONE,
                    rotation: Quat::IDENTITY,
                    translation: Vec3::ZERO,
                    inverse_bind_matrix: None,
                    billboard_mode: 0,
                    segment_scale_compensate: false,
                },
            ],
            ..Default::default()
        };
        let clip = AnimationClip {
            name: "baked".to_owned(),
            target_group: String::new(),
            layer: 0,
            kind: AnimationKind::Skeletal,
            frame_count: 1.0,
            looping: true,
            texture_names: Vec::new(),
            tracks: vec![crate::AnimationTrack {
                name: "child".to_owned(),
                source_offset: 0,
                data: AnimationTrackData::MatrixTransform {
                    start_frame: 0.0,
                    end_frame: 0.0,
                    pre_repeat: RepeatMode::None,
                    post_repeat: RepeatMode::None,
                    matrices: vec![[
                        [1.0, 0.0, 0.0, 4.0],
                        [0.0, 1.0, 0.0, 5.0],
                        [0.0, 0.0, 1.0, 6.0],
                    ]],
                },
            }],
        };
        let globals = skeleton_globals(&skeleton, Some(&clip), 0.0);
        assert_eq!(
            globals[1].transform_point3(Vec3::ZERO),
            Vec3::new(4.0, 5.0, 6.0)
        );
    }

    #[test]
    fn evaluates_fog_color_tracks() {
        let scene = Scene {
            fogs: vec![crate::Fog {
                name: "mist".to_owned(),
                transform: crate::Transform::default(),
                updater: crate::FogUpdater::Linear,
                z_flip: false,
                attenuate_distance: false,
                color: [0.0, 0.0, 0.0, 1.0],
                minimum_depth: 0.0,
                maximum_depth: 1.0,
                density: 1.0,
                lut: None,
            }],
            ..Default::default()
        };
        let clip = AnimationClip {
            name: "fog".to_owned(),
            target_group: "Fogs".to_owned(),
            layer: 0,
            kind: AnimationKind::Fog,
            frame_count: 1.0,
            looping: false,
            texture_names: Vec::new(),
            tracks: vec![crate::AnimationTrack {
                name: "Fogs[\"mist\"].FogColor".to_owned(),
                source_offset: 0,
                data: AnimationTrackData::Color {
                    values: Box::new([
                        AnimatedValue::constant(0.25),
                        AnimatedValue::constant(0.5),
                        AnimatedValue::constant(0.75),
                        AnimatedValue::constant(1.0),
                    ]),
                    exists: [true; 4],
                },
            }],
        };
        assert_eq!(
            scene.evaluate_clip(&clip, 0.5).fogs[0].color,
            [0.25, 0.5, 0.75, 1.0]
        );
    }

    #[test]
    fn evaluates_parallel_banner_animation_categories_as_one_group() {
        let cgfx =
            cgfx_parser::parse_cgfx(include_bytes!("../../../banner_cgfx/entry_10.cgfx")).unwrap();
        let scene = Scene::from_cgfx(&cgfx).unwrap();
        let evaluated = scene.evaluate_group(0, 125.0).unwrap();
        let initial = scene.evaluate_group(0, 0.0).unwrap();
        let title_bone = scene.models[0]
            .skeleton
            .bones
            .iter()
            .position(|bone| bone.name == "title")
            .unwrap();
        let gate_material = scene
            .materials
            .iter()
            .position(|material| material.name == "Mat_d_gate")
            .unwrap();

        let initial_title_delta = initial.models[0].bone_matrices[title_bone];
        assert!(initial_title_delta.w_axis.truncate().length() < 0.0001);
        assert_ne!(
            evaluated.models[0].bone_matrices[title_bone],
            Mat4::IDENTITY
        );
        assert!(
            (evaluated.materials[gate_material].texture_transforms[1].rotation
                + 0.5 * std::f32::consts::PI)
                .abs()
                < 0.0001
        );
        assert!(
            (evaluated.materials[gate_material].texture_transforms[2].rotation
                - std::f32::consts::PI)
                .abs()
                < 0.0001
        );
        assert_eq!(
            evaluated.materials[gate_material].texture_transforms[1].matrix_mode,
            2
        );
        assert_eq!(
            evaluated.materials[gate_material].texture_transforms[2].matrix_mode,
            2
        );
    }

    #[test]
    fn home_menu_presentation_turns_root_and_cancels_awakening_billboard() {
        let cgfx = cgfx_parser::parse_cgfx(include_bytes!("../../../awakening_cgfx/entry_00.cgfx"))
            .unwrap();
        let scene = Scene::from_cgfx(&cgfx).unwrap();
        let model = &scene.models[0];
        let logo = model
            .skeleton
            .bones
            .iter()
            .position(|bone| bone.name == "logo")
            .unwrap();
        let sword = model
            .skeleton
            .bones
            .iter()
            .position(|bone| bone.name == "sword")
            .unwrap();
        let rest = skeleton_globals(&model.skeleton, None, 0.0);
        let angle = -0.5 * std::f32::consts::PI;
        let presentation = Mat4::from_rotation_y(angle);
        let camera_world = Mat4::from_translation(Vec3::new(0.0, 0.0, 45.0));
        let mut evaluated = scene.rest_evaluation(150.0);
        evaluated.apply_home_menu_presentation(&scene, angle, camera_world);

        assert_eq!(evaluated.models[0].presentation_transform, presentation);
        let logo_world =
            presentation * model.transform * evaluated.models[0].bone_matrices[logo] * rest[logo];
        let sword_world =
            presentation * model.transform * evaluated.models[0].bone_matrices[sword] * rest[sword];
        let (_, logo_rotation, _) = logo_world.to_scale_rotation_translation();
        let (_, sword_rotation, _) = sword_world.to_scale_rotation_translation();
        assert!(1.0 - logo_rotation.dot(Quat::IDENTITY).abs() < 0.0001);
        assert!(1.0 - sword_rotation.dot(Quat::from_rotation_y(angle)).abs() < 0.0001);
    }

    #[test]
    fn sparse_fates_material_animation_preserves_absent_component() {
        let cgfx =
            cgfx_parser::parse_cgfx(include_bytes!("../../../fates_cgfx/entry_00.cgfx")).unwrap();
        let mut scene = Scene::from_cgfx(&cgfx).unwrap();
        let star_material = scene
            .materials
            .iter()
            .position(|material| material.name == "MtStar")
            .unwrap();
        scene.materials[star_material].texture_transforms[0].translation[0] = 0.25;

        let evaluated = scene.evaluate(0, 300.0).unwrap();
        let translation = evaluated.materials[star_material].texture_transforms[0].translation;
        assert!((translation[0] - 0.25).abs() < 0.0001);
        assert!((translation[1] - 0.5).abs() < 0.0001);
    }

    #[test]
    fn applies_local_rest_pose_rotation_to_only_the_selected_bone() {
        let cgfx = cgfx_parser::parse_cgfx(include_bytes!("../../../awakening_cgfx/entry_00.cgfx"))
            .unwrap();
        let scene = Scene::from_cgfx(&cgfx).unwrap();
        let sword = scene.models[0]
            .skeleton
            .bones
            .iter()
            .position(|bone| bone.name == "sword")
            .unwrap();
        let mut evaluated = scene.rest_evaluation(0.0);

        assert!(evaluated.set_rest_pose_bone_rotation(
            &scene,
            0,
            sword,
            Quat::from_rotation_y(std::f32::consts::FRAC_PI_2),
        ));
        assert_eq!(evaluated.models[0].bone_matrices[0], Mat4::IDENTITY);
        assert_ne!(evaluated.models[0].bone_matrices[sword], Mat4::IDENTITY);
    }

    #[test]
    fn composed_activity_log_pencils_orbit_in_front_of_and_behind_logo() {
        let common =
            cgfx_parser::parse_cgfx(include_bytes!("../../../activity_log_cgfx/entry_00.cgfx"))
                .unwrap();
        let locale =
            cgfx_parser::parse_cgfx(include_bytes!("../../../activity_log_cgfx/entry_01.cgfx"))
                .unwrap();
        let scene = Scene::from_cgfxs(&[common, locale]).unwrap();
        let animation = scene
            .animations
            .iter()
            .position(|animation| {
                animation.kind == AnimationKind::Skeletal && animation.name == "COMMON"
            })
            .unwrap();
        let pen_g = scene.models[0]
            .skeleton
            .bones
            .iter()
            .position(|bone| bone.name == "penG")
            .unwrap();
        let pen_r = scene.models[0]
            .skeleton
            .bones
            .iter()
            .position(|bone| bone.name == "penR")
            .unwrap();

        let initial = scene.evaluate(animation, 0.0).unwrap();
        assert!(initial.models[0].bone_matrices[pen_g].abs_diff_eq(Mat4::IDENTITY, 0.0001));
        assert!(initial.models[0].bone_matrices[pen_r].abs_diff_eq(Mat4::IDENTITY, 0.0001));

        // At a quarter cycle the green pencil has travelled from the right
        // edge to the foreground center and points left. Its paired red pencil
        // is at the same X coordinate behind the logo.
        let quarter_turn = scene.evaluate(animation, 150.0).unwrap();
        let green_center = quarter_turn.models[0].bone_matrices[pen_g]
            .transform_point3(scene.models[0].skeleton.bones[pen_g].translation);
        let red_center = quarter_turn.models[0].bone_matrices[pen_r]
            .transform_point3(scene.models[0].skeleton.bones[pen_r].translation);
        assert!(green_center.abs_diff_eq(Vec3::new(0.0, 0.0, 15.0), 0.001));
        assert!(red_center.abs_diff_eq(Vec3::new(0.0, 0.0, -15.0), 0.001));

        let green_direction =
            quarter_turn.models[0].bone_matrices[pen_g].transform_vector3(Vec3::Y);
        assert!(green_direction.abs_diff_eq(-Vec3::X, 0.001));

        // Half a cycle later the pencils have exchanged left/right sides.
        let half_turn = scene.evaluate(animation, 300.0).unwrap();
        let green_center = half_turn.models[0].bone_matrices[pen_g]
            .transform_point3(scene.models[0].skeleton.bones[pen_g].translation);
        let red_center = half_turn.models[0].bone_matrices[pen_r]
            .transform_point3(scene.models[0].skeleton.bones[pen_r].translation);
        assert!(green_center.abs_diff_eq(Vec3::new(-15.0, 0.0, 0.0), 0.001));
        assert!(red_center.abs_diff_eq(Vec3::new(15.0, 0.0, 0.0), 0.001));
    }

    #[test]
    fn composed_activity_log_plays_locale_walking_texture_and_skeleton() {
        let common =
            cgfx_parser::parse_cgfx(include_bytes!("../../../activity_log_cgfx/entry_00.cgfx"))
                .unwrap();
        let locale =
            cgfx_parser::parse_cgfx(include_bytes!("../../../activity_log_cgfx/entry_01.cgfx"))
                .unwrap();
        let scene = Scene::from_cgfxs(&[common, locale]).unwrap();
        let common_animation = scene
            .animations
            .iter()
            .position(|animation| {
                animation.layer == 0
                    && animation.kind == AnimationKind::Skeletal
                    && animation.name == "COMMON"
            })
            .unwrap();
        assert_eq!(
            scene
                .animations
                .iter()
                .map(|animation| animation.layer)
                .collect::<Vec<_>>(),
            [0, 1, 1]
        );

        let common_only = scene.evaluate_group(common_animation, 25.0).unwrap();
        let composed = scene.evaluate_composed(common_animation, 25.0).unwrap();
        let locale_model = scene
            .models
            .iter()
            .position(|model| model.name == "EUR_EN")
            .unwrap();
        assert!(
            common_only.models[locale_model].bone_matrices[0].abs_diff_eq(Mat4::IDENTITY, 0.0001)
        );
        assert!(
            !composed.models[locale_model].bone_matrices[0].abs_diff_eq(Mat4::IDENTITY, 0.0001)
        );

        let walking_material = scene
            .materials
            .iter()
            .position(|material| material.name == "l_mt_03")
            .unwrap();
        let tex3 = scene
            .textures
            .iter()
            .position(|texture| texture.name == "TEX3")
            .unwrap();
        let tex4 = scene
            .textures
            .iter()
            .position(|texture| texture.name == "TEX4")
            .unwrap();
        assert_eq!(
            common_only.materials[walking_material].texture_indices[0],
            Some(tex3)
        );
        assert_eq!(
            composed.materials[walking_material].texture_indices[0],
            Some(tex4)
        );
        assert_ne!(
            composed.materials[walking_material].texture_transforms[0].translation,
            scene.materials[walking_material].texture_transforms[0].translation
        );

        let pen_g = scene.models[0]
            .skeleton
            .bones
            .iter()
            .position(|bone| bone.name == "penG")
            .unwrap();
        assert!(
            !composed.models[0].bone_matrices[pen_g].abs_diff_eq(Mat4::IDENTITY, 0.0001),
            "the locale skeletal clip must not reset the common pencil clip"
        );
    }
}
