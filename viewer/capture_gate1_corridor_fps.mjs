import { chromium } from 'playwright';

const edgePath = 'C:\\Program Files (x86)\\Microsoft\\Edge\\Application\\msedge.exe';

(async () => {
  console.log('Launching headless browser with vsync disabled...');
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

  const consoleLogs = [];
  page.on('console', msg => consoleLogs.push(`[${msg.type()}] ${msg.text()}`));
  page.on('pageerror', err => consoleLogs.push(`[error] ${err.message}`));

  console.log('Navigating to http://localhost:5173/?scene=13th-floor...');
  await page.goto('http://localhost:5173/?scene=13th-floor', { waitUntil: 'networkidle' });

  // Wait 5 seconds for splat scene to parse and upload to GPU
  await page.waitForTimeout(5000);

  // Measure rAF frame times across 120 consecutive frames
  const frameStats = await page.evaluate(async () => {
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
          const fps = 1000 / avg;
          resolve({
            sampleCount: deltas.length,
            avgFrameTimeMs: avg,
            fps: fps,
            minFrameTimeMs: Math.min(...deltas),
            maxFrameTimeMs: Math.max(...deltas)
          });
        }
      }
      requestAnimationFrame(record);
    });
  });

  const hudScene = await page.evaluate(() => document.getElementById('hud-scene')?.textContent);
  const hudSplat = await page.evaluate(() => document.getElementById('hud-splat')?.textContent);
  const hudCam = await page.evaluate(() => document.getElementById('hud-cam')?.textContent);
  const hudFps = await page.evaluate(() => document.getElementById('hud-fps')?.textContent);

  console.log('HUD Telemetry:', { hudScene, hudSplat, hudCam, hudFps });
  console.log('rAF Measured Frame Stats (vsync off):', frameStats);

  const screenshotPath = 'C:/Users/abhij/.gemini/antigravity/brain/3ac3c0b0-ecd2-4c50-bf33-4e685e64c44f/viewer_gate1_corridor_vsync_off.png';
  await page.screenshot({ path: screenshotPath });
  console.log('Corridor screenshot saved to:', screenshotPath);

  await browser.close();
})();
