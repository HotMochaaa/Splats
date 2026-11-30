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

  // 1. Test Gate 2
  console.log('Testing Gate 2...');
  await page.goto('http://localhost:5173/?scene=13th-floor&model=gate2', { waitUntil: 'networkidle' });
  await page.waitForTimeout(4000);
  await page.screenshot({ path: `${ARTIFACT_DIR}/verify_g2.png` });

  // 2. Test Gate 3 (current scene_gate3_aligned_v2.ksplat)
  console.log('Testing Gate 3 v2...');
  await page.goto('http://localhost:5173/?scene=13th-floor&model=gate3', { waitUntil: 'networkidle' });
  await page.waitForTimeout(4000);
  await page.screenshot({ path: `${ARTIFACT_DIR}/verify_g3_v2.png` });

  await browser.close();
  console.log('Done!');
})();
