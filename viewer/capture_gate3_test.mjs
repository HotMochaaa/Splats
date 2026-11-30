import { chromium } from 'playwright';

const bravePath = 'C:\\Program Files\\BraveSoftware\\Brave-Browser\\Application\\brave.exe';
const ARTIFACT_DIR = 'C:/Users/abhij/.gemini/antigravity/brain/3ac3c0b0-ecd2-4c50-bf33-4e685e64c44f';

(async () => {
  const browser = await chromium.launch({
    executablePath: bravePath,
    headless: false,
    args: ['--enable-webgl', '--ignore-gpu-blocklist']
  });

  const page = await browser.newPage({ viewport: { width: 1440, height: 900 } });
  const logs = [];
  page.on('console', msg => logs.push(`[${msg.type()}] ${msg.text()}`));
  page.on('pageerror', err => logs.push(`[PAGEERROR] ${err.message}`));

  console.log('Navigating to http://localhost:5173/?scene=13th-floor&model=gate3 ...');
  await page.goto('http://localhost:5173/?scene=13th-floor&model=gate3', { waitUntil: 'networkidle' });
  await page.waitForTimeout(6000);

  const hud = await page.evaluate(() => ({
    scene: document.getElementById('hud-scene')?.textContent,
    model: document.getElementById('hud-model')?.textContent,
    splat: document.getElementById('hud-splat')?.textContent,
    cam: document.getElementById('hud-cam')?.textContent,
    progress: document.getElementById('hud-progress')?.textContent,
    error: document.getElementById('hud-error')?.textContent,
    errorVisible: document.getElementById('hud-error')?.style.display !== 'none'
  }));

  console.log('HUD:', JSON.stringify(hud, null, 2));
  console.log('Console errors:', logs.filter(l => l.includes('error') || l.includes('PAGEERROR')));

  const shot = `${ARTIFACT_DIR}/viewer_gate3_extended_test.png`;
  await page.screenshot({ path: shot });
  console.log(`Saved screenshot to ${shot}`);

  await browser.close();
})();
