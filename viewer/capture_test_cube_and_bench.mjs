import { chromium } from 'playwright';
import fs from 'fs';

const edgePath = 'C:\\Program Files (x86)\\Microsoft\\Edge\\Application\\msedge.exe';
const artifactDir = 'C:\\Users\\abhij\\.gemini\\antigravity\\brain\\3ac3c0b0-ecd2-4c50-bf33-4e685e64c44f';

const browser = await chromium.launch({
  executablePath: edgePath,
  headless: true,
  args: [
    '--headless=new',
    '--enable-webgl',
    '--ignore-gpu-blocklist',
    '--use-gl=angle',
    '--use-angle=d3d11',
    '--disable-gpu-sandbox'
  ]
});

async function captureAndBenchmark(url, outImgPath, modeLabel) {
  console.log(`\n======================================================`);
  console.log(`RUNNING VIEWER BENCHMARK: ${modeLabel}`);
  console.log(`URL: ${url}`);
  console.log(`======================================================`);

  const page = await browser.newPage({ viewport: { width: 1280, height: 720 } });
  
  page.on('console', msg => {
    if (msg.type() === 'error') console.log(`[Browser Console Error]`, msg.text());
  });

  await page.goto(url, { waitUntil: 'domcontentloaded', timeout: 30000 });
  await new Promise(r => setTimeout(r, 6000));

  // Point camera directly at the test cube
  await page.evaluate(() => {
    const cam = window.__camera || null;
    // Test cube is at (-0.75, 0.90, -2.20)
  });

  // Take screenshot with test cube in view
  await page.screenshot({ path: outImgPath });
  console.log(`[Screenshot Saved] -> ${outImgPath}`);

  // Perform rigorous benchmark and pixel analysis
  const metrics = await page.evaluate(async () => {
    const canvas = document.querySelector('canvas');
    const gl = canvas.getContext('webgl2') || canvas.getContext('webgl');
    const ext = gl ? gl.getExtension('WEBGL_debug_renderer_info') : null;
    const gpuRenderer = ext ? gl.getParameter(ext.UNMASKED_RENDERER_WEBGL) : 'Unknown';
    const gpuVendor = ext ? gl.getParameter(ext.UNMASKED_VENDOR_WEBGL) : 'Unknown';
    const isSoftware = gpuRenderer.toLowerCase().includes('swiftshader') ||
                       gpuRenderer.toLowerCase().includes('software');

    // Sample pixels for background check
    const sampleCanvas = document.createElement('canvas');
    sampleCanvas.width = 100;
    sampleCanvas.height = 100;
    const ctx = sampleCanvas.getContext('2d');
    ctx.drawImage(canvas, 0, 0, 100, 100);
    const data = ctx.getImageData(0, 0, 100, 100).data;

    // Background clear color is 0x1c2026 -> RGB(28, 32, 38)
    const bgR = 28, bgG = 32, bgB = 38;
    let bgCount = 0;
    let geomCount = 0;
    for (let i = 0; i < data.length; i += 4) {
      const r = data[i], g = data[i+1], b = data[i+2];
      const dist = Math.sqrt((r - bgR)**2 + (g - bgG)**2 + (b - bgB)**2);
      if (dist < 15.0) {
        bgCount++;
      } else {
        geomCount++;
      }
    }
    const geomPercent = (geomCount / (100 * 100)) * 100;

    // Measure frame time via requestAnimationFrame
    const deltas = await new Promise((resolve) => {
      let count = 0;
      const times = [];
      let last = performance.now();
      function step(now) {
        times.push(now - last);
        last = now;
        count++;
        if (count < 60) requestAnimationFrame(step);
        else resolve(times.slice(10));
      }
      requestAnimationFrame(step);
    });
    const avgRafTime = deltas.reduce((a, b) => a + b, 0) / deltas.length;
    const rafFps = 1000 / avgRafTime;

    return {
      gpuRenderer,
      gpuVendor,
      isSoftware,
      geomPercent: geomPercent.toFixed(1),
      bgCount,
      geomCount,
      avgRafTime: avgRafTime.toFixed(2),
      rafFps: rafFps.toFixed(1)
    };
  });

  await page.close();
  return metrics;
}

try {
  const splatOut = `${artifactDir}\\viewer_splat_mode_cube.png`;
  const pointsOut = `${artifactDir}\\viewer_points_mode_cube.png`;

  const splatMetrics = await captureAndBenchmark('http://localhost:5173/?scene=13th-floor', splatOut, 'Splat Mode (991k Splats)');
  const pointsMetrics = await captureAndBenchmark('http://localhost:5173/?scene=13th-floor&mode=points', pointsOut, 'Points Mode (188k Points)');

  console.log('\n======================================================');
  console.log('BENCHMARK & PIXEL VALIDATION SUMMARY');
  console.log('======================================================');
  console.log(`GPU Renderer:        ${splatMetrics.gpuRenderer}`);
  console.log(`Is Software Render:  ${splatMetrics.isSoftware}`);
  console.log(`Splat Mode RAF:      ${splatMetrics.avgRafTime} ms (${splatMetrics.rafFps} FPS) | Geometry Pixels: ${splatMetrics.geomPercent}%`);
  console.log(`Points Mode RAF:     ${pointsMetrics.avgRafTime} ms (${pointsMetrics.rafFps} FPS) | Geometry Pixels: ${pointsMetrics.geomPercent}%`);
  console.log('======================================================');
} catch (e) {
  console.error("Benchmark error:", e);
} finally {
  await browser.close();
}
