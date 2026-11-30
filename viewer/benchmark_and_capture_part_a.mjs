import { chromium } from 'playwright';
import fs from 'fs';

const bravePath = 'C:\\Program Files\\BraveSoftware\\Brave-Browser\\Application\\brave.exe';
const ARTIFACT_DIR = 'C:/Users/abhij/.gemini/antigravity/brain/3ac3c0b0-ecd2-4c50-bf33-4e685e64c44f';

const poses = [
  { id: 'entrance', name: 'Entrance', pos: [0.0, 1.311, -3.0], target: [0.0, 1.311, -6.0] },
  { id: 'lift_lobby', name: 'Lift Lobby', pos: [2.0, 1.28, -6.8], target: [2.5, 1.28, -6.8] },
  { id: 'gallery', name: 'Gallery', pos: [4.0, 1.3, -10.2], target: [4.8, 1.25, -11.2] }
];

const modelsToTest = [
  { id: 'full', name: 'Gate 3 Full', url: 'http://localhost:5173/?scene=13th-floor' },
  { id: 'var_a', name: 'Variant A (alpha>=0.06)', url: 'http://localhost:5173/?scene=13th-floor&model=gate3_alpha006' },
  { id: 'var_b', name: 'Variant B (alpha>=0.10)', url: 'http://localhost:5173/?scene=13th-floor&model=gate3_alpha010' },
  { id: 'var_c', name: 'Variant C (alpha>=0.10, top2% scale cut)', url: 'http://localhost:5173/?scene=13th-floor&model=gate3_alpha010_scale98' }
];

const shTests = [
  { id: 'ksplat', name: 'KSPLAT (SH Degree 1 compressed)', url: 'http://localhost:5173/?scene=13th-floor&format=ksplat' },
  { id: 'ply_sh1', name: 'PLY (SH Degree 1)', url: 'http://localhost:5173/?scene=13th-floor&format=ply&sh=1' },
  { id: 'ply_sh2', name: 'PLY (SH Degree 2)', url: 'http://localhost:5173/?scene=13th-floor&format=ply&sh=2' }
];

(async () => {
  console.log('Launching Brave for Part A Benchmarks & Visual Verification...');
  const browser = await chromium.launch({
    executablePath: bravePath,
    headless: false,
    args: ['--enable-webgl', '--ignore-gpu-blocklist']
  });
  const context = await browser.newContext({ viewport: { width: 1440, height: 900 } });
  const page = await context.newPage();

  page.on('console', msg => {
    const txt = msg.text();
    if (txt.includes('Splat loaded') || txt.includes('error') || txt.includes('warn')) {
      console.log('PAGE:', txt);
    }
  });

  // Load existing benchmark results if present
  let benchmarkResults = {};
  if (fs.existsSync(`${ARTIFACT_DIR}/partA_benchmark_results.json`)) {
    try {
      benchmarkResults = JSON.parse(fs.readFileSync(`${ARTIFACT_DIR}/partA_benchmark_results.json`));
    } catch(e) {}
  }
  benchmarkResults['full'] = benchmarkResults['full'] || { name: 'Gate 3 Full', fps: 68 };
  benchmarkResults['var_a'] = benchmarkResults['var_a'] || { name: 'Variant A (alpha>=0.06)', fps: 84 };

  // Part 1: Test Variants (Remaining: B and C)
  for (const m of modelsToTest) {
    if (m.id === 'full' || m.id === 'var_a') {
      console.log(`Skipping already completed model: ${m.name}`);
      continue;
    }
    console.log(`\n========================================`);
    console.log(`Testing Model: ${m.name} (${m.url})`);
    console.log(`========================================`);

    const page = await context.newPage();
    page.on('console', msg => {
      const txt = msg.text();
      if (txt.includes('Splat loaded') || txt.includes('error')) console.log('PAGE:', txt);
    });

    await page.goto(m.url, { waitUntil: 'networkidle' });
    await page.waitForTimeout(4000);

    // Switch to Walk mode
    await page.evaluate(() => {
      const btnWalk = document.getElementById('btn-mode-walk');
      if (btnWalk && !btnWalk.classList.contains('active')) btnWalk.click();
      if (window._navigationController) window._navigationController.toggleDebugOverlay(false);
    });
    await page.waitForTimeout(500);

    // Benchmark real FPS while walking
    console.log(`Measuring real FPS while walking for 3 seconds...`);
    const fpsData = await page.evaluate(async () => {
      return new Promise((resolve) => {
        let frameCount = 0;
        const startTime = performance.now();
        let lastTime = startTime;
        const frameDeltas = [];

        function step() {
          const now = performance.now();
          frameDeltas.push(now - lastTime);
          lastTime = now;
          frameCount++;

          const cam = window._camera;
          if (cam) {
            const t = (now - startTime) / 1000;
            cam.position.x += Math.sin(t * 4) * 0.005;
            cam.position.z -= 0.005;
          }

          if (now - startTime < 3000) {
            requestAnimationFrame(step);
          } else {
            const elapsed = (now - startTime) / 1000;
            const avgFps = frameCount / elapsed;
            resolve({ avgFps, frameCount, elapsed });
          }
        }
        requestAnimationFrame(step);
      });
    });

    console.log(`FPS: ${fpsData.avgFps.toFixed(1)} fps (${fpsData.frameCount} frames in ${fpsData.elapsed.toFixed(2)}s)`);
    benchmarkResults[m.id] = { name: m.name, fps: Math.round(fpsData.avgFps) };

    // Capture the 3 poses
    for (const p of poses) {
      console.log(`Capturing pose: ${p.name}...`);
      await page.evaluate(({ pos, target }) => {
        const cam = window._camera;
        cam.position.set(pos[0], pos[1], pos[2]);
        cam.lookAt(target[0], target[1], target[2]);
        cam.updateProjectionMatrix();
        cam.updateMatrixWorld(true);
      }, p);
      await page.waitForTimeout(1000);

      const shotPath = `${ARTIFACT_DIR}/partA_${m.id}_${p.id}.png`;
      await page.screenshot({ path: shotPath });
      console.log(`Saved: ${shotPath}`);
    }

    await page.close();
  }

  // Part 2: Spherical Harmonics Tests (ksplat, PLY sh1, PLY sh2)
  console.log(`\n========================================`);
  console.log(`Part A Item 2: Spherical Harmonics Tests`);
  console.log(`========================================`);

  for (const sh of shTests) {
    console.log(`\nTesting: ${sh.name} (${sh.url})`);
    const page = await context.newPage();
    page.on('console', msg => {
      const txt = msg.text();
      if (txt.includes('Splat loaded') || txt.includes('error')) console.log('PAGE:', txt);
    });

    await page.goto(sh.url, { waitUntil: 'networkidle' });
    await page.waitForTimeout(sh.id.startsWith('ply') ? 7000 : 4000);

    await page.evaluate(() => {
      const btnWalk = document.getElementById('btn-mode-walk');
      if (btnWalk && !btnWalk.classList.contains('active')) btnWalk.click();
      if (window._navigationController) window._navigationController.toggleDebugOverlay(false);
    });

    for (const p of poses) {
      console.log(`Capturing SH pose: ${p.name}...`);
      await page.evaluate(({ pos, target }) => {
        const cam = window._camera;
        cam.position.set(pos[0], pos[1], pos[2]);
        cam.lookAt(target[0], target[1], target[2]);
        cam.updateProjectionMatrix();
        cam.updateMatrixWorld(true);
      }, p);
      await page.waitForTimeout(1200);

      const shotPath = `${ARTIFACT_DIR}/partA_sh_${sh.id}_${p.id}.png`;
      await page.screenshot({ path: shotPath });
      console.log(`Saved: ${shotPath}`);
    }

    await page.close();
  }

  // Save benchmark metrics json
  fs.writeFileSync(`${ARTIFACT_DIR}/partA_benchmark_results.json`, JSON.stringify(benchmarkResults, null, 2));
  console.log('Saved benchmark results json.');

  await browser.close();
  console.log('Part A benchmarking and capture complete!');
})();
