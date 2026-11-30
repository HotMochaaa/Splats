import { chromium } from 'playwright';
import fs from 'fs';

const bravePath = 'C:\\Program Files\\BraveSoftware\\Brave-Browser\\Application\\brave.exe';
const ARTIFACT_DIR = 'C:/Users/abhij/.gemini/antigravity/brain/3ac3c0b0-ecd2-4c50-bf33-4e685e64c44f';

const poses = [
  { id: 'entrance', name: 'Entrance', pos: [0.0, 1.311, -3.0], target: [0.0, 1.311, -6.0] },
  { id: 'lift_lobby', name: 'Lift Lobby', pos: [2.0, 1.28, -6.8], target: [2.5, 1.28, -6.8] },
  { id: 'gallery', name: 'Gallery', pos: [4.0, 1.3, -10.2], target: [4.8, 1.25, -11.2] }
];

async function runSingleSession(url, prefix, measureFps = false) {
  console.log(`\n========================================`);
  console.log(`Running Session: ${prefix} -> ${url}`);
  console.log(`========================================`);

  const browser = await chromium.launch({
    executablePath: bravePath,
    headless: false,
    args: ['--enable-webgl', '--ignore-gpu-blocklist']
  });
  const context = await browser.newContext({ viewport: { width: 1440, height: 900 } });
  const page = await context.newPage();

  page.on('console', msg => {
    const txt = msg.text();
    if (txt.includes('Splat loaded') || txt.includes('error')) console.log('PAGE:', txt);
  });

  await page.goto(url, { waitUntil: 'networkidle' });
  await page.waitForTimeout(url.includes('format=ply') ? 8000 : 4000);

  // Switch to Walk mode
  await page.evaluate(() => {
    const btnWalk = document.getElementById('btn-mode-walk');
    if (btnWalk && !btnWalk.classList.contains('active')) btnWalk.click();
    if (window._navigationController) window._navigationController.toggleDebugOverlay(false);
  });
  await page.waitForTimeout(1000);

  let fps = null;
  if (measureFps) {
    console.log(`Measuring real FPS while walking...`);
    const fpsData = await page.evaluate(async () => {
      return new Promise((resolve) => {
        let frameCount = 0;
        const startTime = performance.now();
        let lastTime = startTime;
        function step() {
          const now = performance.now();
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
            resolve(frameCount / ((now - startTime) / 1000));
          }
        }
        requestAnimationFrame(step);
      });
    });
    fps = Math.round(fpsData);
    console.log(`Measured FPS: ${fps}`);
  }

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

    const shotPath = `${ARTIFACT_DIR}/${prefix}_${p.id}.png`;
    await page.screenshot({ path: shotPath });
    console.log(`Saved: ${shotPath}`);
  }

  await browser.close();
  return fps;
}

(async () => {
  const [targetTask] = process.argv.slice(2);

  if (!targetTask || targetTask === 'var_c') {
    const fpsC = await runSingleSession(
      'http://localhost:5173/?scene=13th-floor&model=gate3_alpha010_scale98',
      'partA_var_c',
      true
    );
    console.log(`Variant C completed with FPS: ${fpsC}`);
  }

  if (!targetTask || targetTask === 'sh') {
    await runSingleSession(
      'http://localhost:5173/?scene=13th-floor&format=ksplat',
      'partA_sh_ksplat',
      false
    );

    await runSingleSession(
      'http://localhost:5173/?scene=13th-floor&format=ply&sh=1',
      'partA_sh_ply_sh1',
      false
    );

    await runSingleSession(
      'http://localhost:5173/?scene=13th-floor&format=ply&sh=2',
      'partA_sh_ply_sh2',
      false
    );
  }

  console.log('All remaining Part A runs finished successfully!');
})();
