use std::{error::Error, io::{self, Read, Write}, time::{Duration, Instant}};
use cgfx_renderer::Scene;
use cgfx_wgpu::{HomeMenuCamera, PicaLightEnvironment, Renderer};
use wgpu::*;
use glam::Vec3;

const WIDTH: u32 = 320;
const HEIGHT: u32 = 210; // Half-resolution upper panel under the 60px status bar
const DEPTH: TextureFormat = TextureFormat::Depth24PlusStencil8;
const COLOR: TextureFormat = TextureFormat::Rgba8UnormSrgb;

fn main() -> Result<(), Box<dyn Error>> {
    let mut bytes = Vec::new();
    io::stdin().take(0x200001).read_to_end(&mut bytes)?;
    if bytes.len() > 0x200000 || !bytes.starts_with(b"CGFX") {
        return Err("invalid banner data".into());
    }
    pollster::block_on(render(&bytes))
}

fn fit_camera(scene: &Scene) -> Result<HomeMenuCamera, Box<dyn Error>> {
    let mut low = Vec3::splat(f32::INFINITY);
    let mut high = Vec3::splat(f32::NEG_INFINITY);
    for model in &scene.models {
        for mesh in &model.meshes {
            for vertex in &mesh.vertices {
                let p = model.transform.transform_point3(Vec3::from_array(vertex.position));
                if !p.is_finite() { return Err("non-finite scene geometry".into()); }
                low = low.min(p);
                high = high.max(p);
            }
        }
    }
    let size = high - low;
    if !size.is_finite() || size.max_element() <= 0.0 {
        return Err("empty scene".into());
    }
    let mut camera = HomeMenuCamera::default();
    camera.aspect_ratio = WIDTH as f32 / HEIGHT as f32;
    let center = (low + high) * 0.5;
    let half = size * 0.5;
    let tan_v = (camera.vertical_fov_radians * 0.5).tan();
    let width = half.x + half.z * 0.35 + center.x.abs() * 0.05;
    let height = half.y + half.z * 0.15;
    let depth = half.z + half.x * 0.35 + center.x.abs() * 0.35;
    let fit = 1.15 * (height / tan_v).max(width / (tan_v * camera.aspect_ratio)) + depth;
    let distance = fit.max(2.0);
    camera.target = center;
    camera.eye = center + Vec3::new(0.0, distance * 0.10, distance);
    // A close near plane preserves depth precision for layered lettering.
    camera.near = (distance - depth * 1.5).max(distance * 0.1);
    camera.far = distance + depth * 2.5 + size.max_element();
    Ok(camera)
}

async fn render(bytes: &[u8]) -> Result<(), Box<dyn Error>> {
    let cgfx_parser::GraphicsFile::Cgfx(file) = cgfx_parser::parse(bytes)? else {
        return Err("not a CGFX banner".into());
    };
    let scene = Scene::from_cgfx(&file)?;
    let mut desc = InstanceDescriptor::new_without_display_handle();
    desc.backends = Backends::VULKAN;
    // The launcher pins the Mesa PanVK ICD. Mali-G52 can render offscreen
    // even though this driver release does not report Khronos conformance.
    desc.flags |= InstanceFlags::ALLOW_UNDERLYING_NONCOMPLIANT_ADAPTER;
    let instance = Instance::new(desc);
    let adapter = instance.request_adapter(&RequestAdapterOptions::default()).await?;
    if adapter.get_info().device_type == DeviceType::Cpu
        && std::env::var_os("BANANA_BANNER_ALLOW_CPU_TEST").is_none() {
        return Err("software Vulkan not suitable for menu previews".into());
    }
    let (device, queue) = adapter.request_device(&DeviceDescriptor::default()).await?;
    let renderer = Renderer::new(&device, COLOR, Some(DEPTH));
    let mut uploaded = renderer.upload_scene(&device, &queue, &scene)?;
    let camera = fit_camera(&scene)?;
    renderer.use_home_menu_camera(&queue, camera);
    let mut light = PicaLightEnvironment::default();
    light.lights[0].position_or_direction = [-0.2, -0.5, -1.0];
    renderer.update_light_environment(&queue, &light);
    let extent = Extent3d { width: WIDTH, height: HEIGHT, depth_or_array_layers: 1 };
    let texture = |format, usage| device.create_texture(&TextureDescriptor {
        label: None, size: extent, mip_level_count: 1, sample_count: 1,
        dimension: TextureDimension::D2, format, usage, view_formats: &[],
    });
    let color = texture(COLOR, TextureUsages::RENDER_ATTACHMENT | TextureUsages::COPY_SRC);
    let depth = texture(DEPTH, TextureUsages::RENDER_ATTACHMENT);
    let cv = color.create_view(&Default::default());
    let dv = depth.create_view(&Default::default());
    let readback = device.create_buffer(&BufferDescriptor {
        label: None, size: u64::from(WIDTH * HEIGHT * 4),
        usage: BufferUsages::MAP_READ | BufferUsages::COPY_DST, mapped_at_creation: false,
    });
    let mut out = io::stdout().lock();
    let cadence = Duration::from_millis(67);
    let start = Instant::now();
    // Bounded to eight seconds of motion per selection; the UI retains the last frame.
    while start.elapsed() < Duration::from_secs(8) {
        let tick = Instant::now();
        let t = start.elapsed().as_secs_f32() * 30.0;
        let mut pose = scene.evaluate_composed(0, t).unwrap_or_else(|| scene.rest_evaluation(t));
        pose.apply_home_menu_presentation(&scene, 0.35 * (t * 0.035).sin(), camera.view_matrix().inverse());
        renderer.apply_evaluation(&device, &queue, &scene, &mut uploaded, &pose);
        let mut enc = device.create_command_encoder(&Default::default());
        {
            let mut pass = enc.begin_render_pass(&RenderPassDescriptor {
                label: None,
                color_attachments: &[Some(RenderPassColorAttachment {
                    view: &cv, depth_slice: None, resolve_target: None,
                    ops: Operations { load: LoadOp::Clear(wgpu::Color {
                        r: 0.85, g: 0.90, b: 0.98, a: 1.0,
                    }), store: StoreOp::Store },
                })],
                depth_stencil_attachment: Some(RenderPassDepthStencilAttachment {
                    view: &dv,
                    depth_ops: Some(Operations { load: LoadOp::Clear(1.), store: StoreOp::Discard }),
                    stencil_ops: Some(Operations { load: LoadOp::Clear(0), store: StoreOp::Discard }),
                }),
                timestamp_writes: None, occlusion_query_set: None, multiview_mask: None,
            });
            renderer.render(&uploaded, &mut pass);
        }
        enc.copy_texture_to_buffer(
            TexelCopyTextureInfo { texture: &color, mip_level: 0, origin: Origin3d::ZERO, aspect: TextureAspect::All },
            TexelCopyBufferInfo { buffer: &readback, layout: TexelCopyBufferLayout {
                offset: 0, bytes_per_row: Some(WIDTH * 4), rows_per_image: Some(HEIGHT),
            } }, extent);
        let index = queue.submit([enc.finish()]);
        let slice = readback.slice(..);
        let (send, recv) = std::sync::mpsc::channel();
        slice.map_async(MapMode::Read, move |res| { let _ = send.send(res); });
        device.poll(PollType::Wait { submission_index: Some(index), timeout: Some(Duration::from_secs(2)) })?;
        recv.recv_timeout(Duration::from_millis(100))??;
        {
            let pixels = slice.get_mapped_range();
            if let Err(e) = out.write_all(&pixels).and_then(|_| out.flush()) {
                if e.kind() == io::ErrorKind::BrokenPipe { break; }
                return Err(e.into());
            }
        }
        readback.unmap();
        std::thread::sleep(cadence.saturating_sub(tick.elapsed()));
    }
    Ok(())
}
