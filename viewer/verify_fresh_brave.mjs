import { chromium } from 'playwright';

(async () => {
  const browser = await chromium.launch({
    executablePath: 'C:\\Program Files\\BraveSoftware\\Brave-Browser\\Application\\brave.exe',
    headless: false,
    args: ['--enable-webgl', '--ignore-gpu-blocklist']
  });
  const page = await browser.newPage({ viewport: { width: 1400, height: 900 } });
  
  const url = 'http://localhost:5173/?scene=13th-floor';
  console.log('Navigating to', url);
  await page.goto(url, { waitUntil: 'networkidle' });

  // Wait for splat and navigation to fully load
  await page.waitForFunction(() => {
    const hudSplat = document.getElementById('hud-splat')?.textContent;
    return hudSplat && hudSplat.includes('1,199,997');
  }, { timeout: 30000 });

  await page.waitForTimeout(2000);

  const hudInfo = await page.evaluate(() => {
    return {
      hudScene: document.getElementById('hud-scene')?.textContent,
      hudRenderer: document.getElementById('hud-renderer')?.textContent,
      hudModel: document.getElementById('hud-model')?.textContent,
      hudProgress: document.getElementById('hud-progress')?.textContent,
      hudSplat: document.getElementById('hud-splat')?.textContent,
      hudCam: document.getElementById('hud-cam')?.textContent,
      hudFps: document.getElementById('hud-fps')?.textContent,
      buttons: Array.from(document.querySelectorAll('#toolbar .btn')).map(b => b.textContent.trim()),
    };
  });
  console.log('HUD Info:', JSON.stringify(hudInfo, null, 2));

  const outPath = 'C:/Users/abhij/.gemini/antigravity/brain/3ac3c0b0-ecd2-4c50-bf33-4e685e64c44f/brave_fresh_default_13th_floor.png';
  await page.screenshot({ path: outPath });
  console.log('Screenshot saved to', outPath);

  await browser.close();
})();
