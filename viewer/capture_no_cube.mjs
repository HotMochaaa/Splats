import { chromium } from 'playwright';

async function main() {
  const browser = await chromium.launch({
    executablePath: 'C:\\Program Files\\BraveSoftware\\Brave-Browser\\Application\\brave.exe',
    headless: false,
    args: ['--enable-webgl', '--ignore-gpu-blocklist']
  });
  const page = await browser.newPage({ viewport: { width: 1400, height: 900 } });
  await page.goto('http://localhost:5173/?scene=13th-floor&model=gate2', { waitUntil: 'networkidle' });
  await page.waitForTimeout(5000);

  const info = await page.evaluate(() => {
    const root = window._root;
    const testCube = root?.getObjectByName("verification-test-cube");
    return {
      hudModel: document.getElementById('hud-model')?.textContent,
      hudSplat: document.getElementById('hud-splat')?.textContent,
      hudProgress: document.getElementById('hud-progress')?.textContent,
      hudFps: document.getElementById('hud-fps')?.textContent,
      testCubePresent: !!testCube,
    };
  });
  console.log('Viewer Gate2 check:', JSON.stringify(info, null, 2));

  const outPath = 'C:/Users/abhij/.gemini/antigravity/brain/3ac3c0b0-ecd2-4c50-bf33-4e685e64c44f/viewer_gate2_no_cube.png';
  await page.screenshot({ path: outPath });
  console.log('Saved screenshot to', outPath);

  await browser.close();
}

main().catch(console.error);
