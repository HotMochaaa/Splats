import { chromium } from 'playwright';
import fs from 'fs';

const bravePath = 'C:\\Program Files\\BraveSoftware\\Brave-Browser\\Application\\brave.exe';
const ARTIFACT_DIR = 'C:/Users/abhij/.gemini/antigravity/brain/3ac3c0b0-ecd2-4c50-bf33-4e685e64c44f';
const RAW_DIR = `${ARTIFACT_DIR}/raw_1080p`;
if (!fs.existsSync(RAW_DIR)) fs.mkdirSync(RAW_DIR, { recursive: true });

const cfg = JSON.parse(fs.readFileSync('c:/Users/abhij/OneDrive/Desktop/Ref/Nammaspace/viewer/render_poses_config.json'));

(async () => {
  const targetModelId = process.argv[2];
  const models = targetModelId ? cfg.models.filter(m => m.id === targetModelId) : cfg.models;

  for (const m of models) {
    console.log(`\n========================================`);
    console.log(`Loading Model: ${m.label} (${m.file}) -> ${m.url}`);
    console.log(`========================================`);

    const browser = await chromium.launch({
      executablePath: bravePath,
      headless: false,
      args: ['--enable-webgl', '--ignore-gpu-blocklist', '--window-size=1920,1080']
    });
    const context = await browser.newContext({ viewport: { width: 1920, height: 1080 } });
    const page = await context.newPage();

    page.on('console', msg => {
      const txt = msg.text();
      if (txt.includes('Splat loaded') || txt.includes('error')) console.log('PAGE:', txt);
    });

    await page.goto(m.url, { waitUntil: 'networkidle' });
    await page.waitForTimeout(4000);

    // Disable all navigation controls & hide UI overlays for clean comparison capture
    await page.evaluate(() => {
      if (window._orbitControls) window._orbitControls.enabled = false;
      if (window._fpControls) window._fpControls.enabled = false;
      if (window._navigationController) window._navigationController.toggleDebugOverlay(false);

      const hudEls = document.querySelectorAll('#top-nav-bar, #nav-hud-pill, #error-banner, #hud-top-left, #loading-indicator');
      hudEls.forEach(el => { el.style.visibility = 'hidden'; });
    });
    await page.waitForTimeout(500);

    // Capture each pose
    for (const p of cfg.poses) {
      console.log(`Setting exact camera pose: ${p.name}...`);
      await page.evaluate(({ pos, dir, up }) => {
        const cam = window._camera;
        cam.position.set(pos[0], pos[1], pos[2]);
        cam.up.set(up[0], up[1], up[2]);
        cam.lookAt(pos[0] + dir[0] * 10, pos[1] + dir[1] * 10, pos[2] + dir[2] * 10);
        cam.updateProjectionMatrix();
        cam.updateMatrixWorld(true);
      }, p);
      await page.waitForTimeout(1000);

      const shotPath = `${RAW_DIR}/${p.id}_${m.id}.png`;
      await page.screenshot({ path: shotPath });
      console.log(`Saved: ${shotPath}`);
    }

    await browser.close();
  }

  console.log('\nCaptures finished successfully!');
})();
