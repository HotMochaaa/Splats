import { chromium } from 'playwright';

const bravePath = 'C:\\Program Files\\BraveSoftware\\Brave-Browser\\Application\\brave.exe';
const ARTIFACT_DIR = 'C:/Users/abhij/.gemini/antigravity/brain/3ac3c0b0-ecd2-4c50-bf33-4e685e64c44f';

(async () => {
  const browser = await chromium.launch({
    executablePath: bravePath,
    headless: false,
    args: ['--enable-webgl', '--ignore-gpu-blocklist']
  });
  const context = await browser.newContext({ viewport: { width: 1440, height: 900 } });
  const page = await context.newPage();

  // Test 1: Plain default URL: http://localhost:5173/?scene=13th-floor
  console.log('Navigating to default URL: http://localhost:5173/?scene=13th-floor');
  await page.goto('http://localhost:5173/?scene=13th-floor', { waitUntil: 'networkidle' });
  await page.waitForTimeout(4000);

  // Hard reload (Ctrl+Shift+R equivalent: ignoreCache)
  console.log('Performing hard refresh...');
  await page.reload({ waitUntil: 'networkidle' });
  await page.waitForTimeout(5000);

  const hudDefault = await page.evaluate(() => ({
    scene: document.getElementById('hud-scene')?.textContent,
    model: document.getElementById('hud-model')?.textContent,
    splat: document.getElementById('hud-splat')?.textContent,
    cam: document.getElementById('hud-cam')?.textContent,
    gate3_active: document.getElementById('btn-model-gate3')?.classList.contains('active'),
    gate2_active: document.getElementById('btn-model-gate2')?.classList.contains('active'),
    gate1_active: document.getElementById('btn-model-gate1')?.classList.contains('active')
  }));
  console.log('Default Scene HUD:', JSON.stringify(hudDefault, null, 2));

  const shotDefault = `${ARTIFACT_DIR}/default_url_gate3_hard_refresh.png`;
  await page.screenshot({ path: shotDefault });
  console.log(`Saved screenshot: ${shotDefault}`);

  // Test 2: Verify Gate 2 button still works (?model=gate2)
  console.log('Navigating to Gate 2 URL: http://localhost:5173/?scene=13th-floor&model=gate2');
  await page.goto('http://localhost:5173/?scene=13th-floor&model=gate2', { waitUntil: 'networkidle' });
  await page.waitForTimeout(4000);

  const hudGate2 = await page.evaluate(() => ({
    model: document.getElementById('hud-model')?.textContent,
    splat: document.getElementById('hud-splat')?.textContent,
    gate2_active: document.getElementById('btn-model-gate2')?.classList.contains('active'),
    gate3_active: document.getElementById('btn-model-gate3')?.classList.contains('active')
  }));
  console.log('Gate 2 HUD:', JSON.stringify(hudGate2, null, 2));

  const shotGate2 = `${ARTIFACT_DIR}/gate2_button_url_test.png`;
  await page.screenshot({ path: shotGate2 });
  console.log(`Saved screenshot: ${shotGate2}`);

  await browser.close();
  console.log('Default model test completed successfully!');
})();
