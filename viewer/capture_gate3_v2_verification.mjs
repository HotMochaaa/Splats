import { chromium } from 'playwright';

const bravePath = 'C:\\Program Files\\BraveSoftware\\Brave-Browser\\Application\\brave.exe';
const ARTIFACT_DIR = 'C:/Users/abhij/.gemini/antigravity/brain/3ac3c0b0-ecd2-4c50-bf33-4e685e64c44f';

(async () => {
  console.log('Launching Brave...');
  const browser = await chromium.launch({
    executablePath: bravePath,
    headless: false,
    args: ['--enable-webgl', '--ignore-gpu-blocklist']
  });

  const page = await browser.newPage({ viewport: { width: 1440, height: 900 } });

  page.on('console', msg => console.log('PAGE LOG:', msg.text()));
  page.on('pageerror', err => console.log('PAGE ERROR:', err.message));

  // 1. Test Gate 2 Default
  console.log('\n--- 1. Testing Default Scene (Gate 2) ---');
  await page.goto('http://localhost:5173/?scene=13th-floor', { waitUntil: 'networkidle', timeout: 30000 });
  await page.waitForTimeout(5000);
  const hud1 = await page.evaluate(() => ({
    scene: document.getElementById('hud-scene')?.textContent,
    model: document.getElementById('hud-model')?.textContent,
    splat: document.getElementById('hud-splat')?.textContent,
    gate2_active: document.getElementById('btn-model-gate2')?.classList.contains('active'),
    gate3_active: document.getElementById('btn-model-gate3')?.classList.contains('active')
  }));
  console.log('Gate 2 HUD:', hud1);
  const shot1 = `${ARTIFACT_DIR}/viewer_gate2_default_test.png`;
  await page.screenshot({ path: shot1 });
  console.log(`Saved screenshot: ${shot1}`);

  // 2. Test Gate 3 (ext)
  console.log('\n--- 2. Testing Gate 3 Model: ?scene=13th-floor&model=gate3 ---');
  await page.goto('http://localhost:5173/?scene=13th-floor&model=gate3', { waitUntil: 'networkidle', timeout: 30000 });
  await page.waitForTimeout(5000);
  const hud2 = await page.evaluate(() => ({
    scene: document.getElementById('hud-scene')?.textContent,
    model: document.getElementById('hud-model')?.textContent,
    splat: document.getElementById('hud-splat')?.textContent,
    gate2_active: document.getElementById('btn-model-gate2')?.classList.contains('active'),
    gate3_active: document.getElementById('btn-model-gate3')?.classList.contains('active')
  }));
  console.log('Gate 3 HUD:', hud2);
  const shot2 = `${ARTIFACT_DIR}/viewer_gate3_extended_test.png`;
  await page.screenshot({ path: shot2 });
  console.log(`Saved screenshot: ${shot2}`);

  await browser.close();
  console.log('Done browser verification!');
})();
