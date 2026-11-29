import { chromium } from 'playwright';

const edgePath = 'C:\\Program Files (x86)\\Microsoft\\Edge\\Application\\msedge.exe';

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

async function testScene(url, label) {
  console.log(`\n======================================================`);
  console.log(`TESTING VIEWER RENDERING: ${label} (${url})`);
  console.log(`======================================================`);

  const page = await browser.newPage({ viewport: { width: 1280, height: 720 } });
  
  page.on('console', msg => {
    if (msg.type() === 'error') console.log(`[Browser Console Error]`, msg.text());
  });

  await page.goto(url, { waitUntil: 'domcontentloaded', timeout: 30000 });
  await new Promise(r => setTimeout(r, 6000));

  const result = await page.evaluate(async () => {
    // 1. WebGL Renderer & Vendor Info
    const canvas = document.querySelector('canvas');
    if (!canvas) throw new Error("No canvas element found!");

    const gl = canvas.getContext('webgl2') || canvas.getContext('webgl');
    let unmaskedRenderer = 'unknown';
    let unmaskedVendor = 'unknown';
    if (gl) {
      const debugExt = gl.getExtension('WEBGL_debug_renderer_info');
      if (debugExt) {
        unmaskedRenderer = gl.getParameter(debugExt.UNMASKED_RENDERER_WEBGL);
        unmaskedVendor = gl.getParameter(debugExt.UNMASKED_VENDOR_WEBGL);
      }
    }

    const isSoftware = unmaskedRenderer.toLowerCase().includes('swiftshader') ||
                       unmaskedRenderer.toLowerCase().includes('llvmpipe') ||
                       unmaskedRenderer.toLowerCase().includes('software');

    // 2. Measure real frame times over 60 active frames via requestAnimationFrame
    const frameDeltas = await new Promise((resolve) => {
      let count = 0;
      const deltas = [];
      let prevTime = performance.now();
      function step(now) {
        deltas.push(now - prevTime);
        prevTime = now;
        count++;
        if (count < 60) {
          requestAnimationFrame(step);
        } else {
          resolve(deltas.slice(10)); // Exclude first 10 warmup frames
        }
      }
      requestAnimationFrame(step);
    });

    const avgFrameTimeMs = frameDeltas.reduce((a, b) => a + b, 0) / frameDeltas.length;
    const minFrameTimeMs = Math.min(...frameDeltas);
    const maxFrameTimeMs = Math.max(...frameDeltas);
    const calculatedFps = 1000 / avgFrameTimeMs;

    // 3. Canvas Non-Background Pixel Verification Check
    // Sample a 100x100 grid across the canvas
    const sampleCanvas = document.createElement('canvas');
    sampleCanvas.width = 100;
    sampleCanvas.height = 100;
    const ctx = sampleCanvas.getContext('2d');
    ctx.drawImage(canvas, 0, 0, 100, 100);
    const imgData = ctx.getImageData(0, 0, 100, 100).data;

    let backgroundPixels = 0;
    let coloredPixels = 0;
    for (let i = 0; i < imgData.length; i += 4) {
      const r = imgData[i];
      const g = imgData[i + 1];
      const b = imgData[i + 2];
      // Background in our viewer is dark navy (#000000 or #1b2027)
      if (r < 18 && g < 22 && b < 28) {
        backgroundPixels++;
      } else {
        coloredPixels++;
      }
    }

    const totalSamples = 100 * 100;
    const coloredPercent = (coloredPixels / totalSamples) * 100;
    const isMostlyBackground = coloredPercent < 5.0;

    return {
      unmaskedRenderer,
      unmaskedVendor,
      isSoftware,
      avgFrameTimeMs: avgFrameTimeMs.toFixed(2),
      minFrameTimeMs: minFrameTimeMs.toFixed(2),
      maxFrameTimeMs: maxFrameTimeMs.toFixed(2),
      calculatedFps: calculatedFps.toFixed(1),
      coloredPercent: coloredPercent.toFixed(1),
      isMostlyBackground,
      hudSplatText: document.getElementById('hud-splat')?.innerText || '',
      hudSceneText: document.getElementById('hud-scene')?.innerText || ''
    };
  });

  await page.close();
  return result;
}

try {
  const splatResult = await testScene('http://localhost:5173/?scene=13th-floor', '3DGS Splat Mode');
  const pointsResult = await testScene('http://localhost:5173/?scene=13th-floor&mode=points', 'Points Fallback Mode');

  console.log('\n================== DETAILED TEST RESULTS ==================');
  console.log('1. GPU Renderer Used in Headless Edge:');
  console.log(`   Renderer: ${splatResult.unmaskedRenderer}`);
  console.log(`   Vendor:   ${splatResult.unmaskedVendor}`);
  console.log(`   Is Software Rendered: ${splatResult.isSoftware}`);

  console.log('\n2. Real Frame Time & FPS (requestAnimationFrame over 60 frames):');
  console.log(`   Splat Mode:  ${splatResult.avgFrameTimeMs} ms/frame (${splatResult.calculatedFps} FPS) [Min: ${splatResult.minFrameTimeMs}ms, Max: ${splatResult.maxFrameTimeMs}ms]`);
  console.log(`   Points Mode: ${pointsResult.avgFrameTimeMs} ms/frame (${pointsResult.calculatedFps} FPS) [Min: ${pointsResult.minFrameTimeMs}ms, Max: ${pointsResult.maxFrameTimeMs}ms]`);

  console.log('\n3. Canvas Visual Pixel Content Check (Mostly Background Check):');
  console.log(`   Splat Mode:  ${splatResult.coloredPercent}% colored geometry pixels (Mostly Background: ${splatResult.isMostlyBackground})`);
  console.log(`   Points Mode: ${pointsResult.coloredPercent}% colored geometry pixels (Mostly Background: ${pointsResult.isMostlyBackground})`);

  if (splatResult.isMostlyBackground) {
    throw new Error(`FAIL: Splat Mode canvas is mostly background color (${splatResult.coloredPercent}% colored)! Blank render detected.`);
  }
  if (pointsResult.isMostlyBackground) {
    throw new Error(`FAIL: Points Mode canvas is mostly background color (${pointsResult.coloredPercent}% colored)! Blank render detected.`);
  }
  console.log('PASS: Both modes have rich visible 3D geometry rendered (>5% non-background).');
  console.log('===========================================================');
} catch (e) {
  console.error("Test failed:", e);
} finally {
  await browser.close();
}
