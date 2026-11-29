import { chromium } from 'playwright';
import fs from 'fs';
import path from 'path';

const edgePath = 'C:\\Program Files (x86)\\Microsoft\\Edge\\Application\\msedge.exe';
const ARTIFACT_DIR = 'C:/Users/abhij/.gemini/antigravity/brain/3ac3c0b0-ecd2-4c50-bf33-4e685e64c44f';
const VIEWER_DIR = 'c:/Users/abhij/OneDrive/Desktop/Ref/Nammaspace/viewer';
const SCENE_JSON = path.join(VIEWER_DIR, 'public', 'scenes', '13th-floor', 'scene.json');

// Helper to set scene.json splat asset and spawn
function updateSceneJson(splatFile, spawnPos, targetPos) {
  const cfg = JSON.parse(fs.readFileSync(SCENE_JSON, 'utf8'));
  cfg.assets.splat = splatFile;
  cfg.assets.mesh = null;
  cfg.spawn = {
    position: spawnPos,
    target: targetPos,
    yaw: 0.0
  };
  fs.writeFileSync(SCENE_JSON, JSON.stringify(cfg, null, 2));
}

(async () => {
  console.log('Launching headless Edge with VSync OFF and WebGL GPU enabled...');
  const browser = await chromium.launch({
    executablePath: edgePath,
    headless: true,
    args: [
      '--headless=new',
      '--enable-webgl',
      '--ignore-gpu-blocklist',
      '--use-gl=angle',
      '--use-angle=d3d11',
      '--disable-gpu-sandbox',
      '--disable-frame-rate-limit',
      '--disable-gpu-vsync'
    ]
  });

  const context = await browser.newContext({
    viewport: { width: 1280, height: 720 },
    ignoreHTTPSErrors: true
  });
  const page = await context.newPage();

  page.on('console', msg => {
    const txt = msg.text();
    if (txt.includes('WebGL') || txt.includes('error') || txt.includes('Splat')) {
      console.log(`[Browser] ${txt}`);
    }
  });

  // --- PART 1: GATE 2 (scene_gate2_aligned.ksplat) ---
  console.log('\n========================================');
  console.log('TESTING GATE 2 ALIGNED (15,000 steps, 1.2M splats)');
  console.log('========================================');

  // 1. Position 1: Entrance
  updateSceneJson('scene_gate2_aligned.ksplat', [0.000, 1.311, -3.000], [0.140, 1.331, -5.500]);
  console.log('Navigating to entrance...');
  await page.goto('http://localhost:5173/?scene=13th-floor', { waitUntil: 'networkidle' });
  await page.waitForTimeout(5000);

  // Query GPU Information
  const gpuInfo = await page.evaluate(() => {
    const canvas = document.querySelector('canvas');
    if (!canvas) return { error: 'No canvas found' };
    const gl = canvas.getContext('webgl2') || canvas.getContext('webgl');
    if (!gl) return { error: 'No WebGL context' };
    const dbg = gl.getExtension('WEBGL_debug_renderer_info');
    return {
      vendor: dbg ? gl.getParameter(dbg.UNMASKED_VENDOR_WEBGL) : 'Unknown',
      renderer: dbg ? gl.getParameter(dbg.UNMASKED_RENDERER_WEBGL) : 'Unknown',
      glVersion: gl.getParameter(gl.VERSION),
      shadingLangVersion: gl.getParameter(gl.SHADING_LANGUAGE_VERSION)
    };
  });
  console.log('GPU Hardware Info:', gpuInfo);

  // Measure Gate 2 FPS
  const gate2FpsStats = await page.evaluate(async () => {
    return new Promise(resolve => {
      const times = [];
      const targetCount = 120;
      function record(t) {
        times.push(t);
        if (times.length < targetCount) {
          requestAnimationFrame(record);
        } else {
          const deltas = [];
          for (let i = 1; i < times.length; i++) {
            deltas.push(times[i] - times[i - 1]);
          }
          const sum = deltas.reduce((a, b) => a + b, 0);
          const avg = sum / deltas.length;
          resolve({
            sampleCount: deltas.length,
            avgFrameTimeMs: avg,
            fps: 1000 / avg,
            minFrameTimeMs: Math.min(...deltas),
            maxFrameTimeMs: Math.max(...deltas)
          });
        }
      }
      requestAnimationFrame(record);
    });
  });
  console.log('Gate 2 Measured Frame Stats (vsync off):', gate2FpsStats);

  // Capture Screenshot 1: Entrance
  const p1Path = path.join(ARTIFACT_DIR, 'viewer_gate2_aligned_1_entrance.png');
  await page.screenshot({ path: p1Path });
  console.log('Saved Entrance screenshot:', p1Path);

  // 2. Position 2: Mid-Corridor
  console.log('\nNavigating to mid-corridor...');
  await page.evaluate(() => {
    if (window.camera) {
      window.camera.position.set(0.140, 1.331, -3.011);
      window.camera.lookAt(0.140, 1.331, -6.500);
    }
  });
  await page.waitForTimeout(2000);
  const p2Path = path.join(ARTIFACT_DIR, 'viewer_gate2_aligned_2_mid_corridor.png');
  await page.screenshot({ path: p2Path });
  console.log('Saved Mid-Corridor screenshot:', p2Path);

  // 3. Position 3: Off the walked path (Balcony Gallery corner)
  console.log('\nNavigating to off-path balcony gallery...');
  await page.evaluate(() => {
    if (window.camera) {
      window.camera.position.set(2.251, 1.283, -6.794);
      window.camera.lookAt(0.500, 1.283, -6.794);
    }
  });
  await page.waitForTimeout(2000);
  const p3Path = path.join(ARTIFACT_DIR, 'viewer_gate2_aligned_3_offpath_balcony.png');
  await page.screenshot({ path: p3Path });
  console.log('Saved Off-Path screenshot:', p3Path);

  // --- PART 2: GATE 1 (gate1.ksplat) ON SAME SETUP ---
  console.log('\n========================================');
  console.log('TESTING GATE 1 BASELINE (7,000 steps, 640k splats)');
  console.log('========================================');

  updateSceneJson('gate1.ksplat', [0.000, 1.311, -3.000], [0.140, 1.331, -5.500]);
  await page.goto('http://localhost:5173/?scene=13th-floor', { waitUntil: 'networkidle' });
  await page.waitForTimeout(5000);

  const gate1FpsStats = await page.evaluate(async () => {
    return new Promise(resolve => {
      const times = [];
      const targetCount = 120;
      function record(t) {
        times.push(t);
        if (times.length < targetCount) {
          requestAnimationFrame(record);
        } else {
          const deltas = [];
          for (let i = 1; i < times.length; i++) {
            deltas.push(times[i] - times[i - 1]);
          }
          const sum = deltas.reduce((a, b) => a + b, 0);
          const avg = sum / deltas.length;
          resolve({
            sampleCount: deltas.length,
            avgFrameTimeMs: avg,
            fps: 1000 / avg,
            minFrameTimeMs: Math.min(...deltas),
            maxFrameTimeMs: Math.max(...deltas)
          });
        }
      }
      requestAnimationFrame(record);
    });
  });
  console.log('Gate 1 Measured Frame Stats (vsync off):', gate1FpsStats);

  // Restore scene.json to Gate 2 aligned
  updateSceneJson('scene_gate2_aligned.ksplat', [0.000, 1.311, -3.000], [0.140, 1.331, -5.500]);

  // Output summary
  const summary = {
    gpu: gpuInfo,
    gate2_fps: gate2FpsStats,
    gate1_fps: gate1FpsStats
  };
  fs.writeFileSync(path.join(ARTIFACT_DIR, 'fps_benchmark_results.json'), JSON.stringify(summary, null, 2));
  console.log('\nSummary saved to fps_benchmark_results.json');

  await browser.close();
})();
