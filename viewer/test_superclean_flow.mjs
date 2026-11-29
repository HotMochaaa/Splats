import { chromium } from 'playwright';

(async () => {
  const browser = await chromium.launch({
    executablePath: 'C:\\Program Files\\BraveSoftware\\Brave-Browser\\Application\\brave.exe',
    headless: false,
    args: ['--enable-webgl', '--ignore-gpu-blocklist']
  });
  const page = await browser.newPage({ viewport: { width: 1400, height: 900 } });
  const logs = [];
  page.on('console', msg => logs.push(`[${msg.type()}] ${msg.text()}`));
  page.on('pageerror', err => logs.push(`[PAGEERROR] ${err.message}`));

  console.log('--- 1. Testing SuperClean (?scene=custom-video-v3D) ---');
  await page.goto('http://localhost:5173/?scene=custom-video-v3D', { waitUntil: 'networkidle' });
  await page.waitForTimeout(5000);

  const hud1 = await page.evaluate(() => ({
    scene: document.getElementById('hud-scene')?.textContent,
    renderer: document.getElementById('hud-renderer')?.textContent,
    model: document.getElementById('hud-model')?.textContent,
    progress: document.getElementById('hud-progress')?.textContent,
    splat: document.getElementById('hud-splat')?.textContent,
    cam: document.getElementById('hud-cam')?.textContent,
    fps: document.getElementById('hud-fps')?.textContent,
    error: document.getElementById('hud-error')?.textContent,
    errorDisplay: document.getElementById('hud-error')?.style.display,
    buttons: Array.from(document.querySelectorAll('#toolbar .btn')).map(b => ({
      text: b.textContent.trim(),
      active: b.classList.contains('active'),
      display: getComputedStyle(b).display
    }))
  }));

  console.log('HUD 1 (SuperClean):', JSON.stringify(hud1, null, 2));
  console.log('Logs:\n' + logs.join('\n'));

  await page.screenshot({ path: 'C:/Users/abhij/.gemini/antigravity/brain/3ac3c0b0-ecd2-4c50-bf33-4e685e64c44f/test_superclean_scene.png' });

  // Toolbar close-up
  const toolbarEl = await page.$('#toolbar');
  if (toolbarEl) {
    await toolbarEl.screenshot({ path: 'C:/Users/abhij/.gemini/antigravity/brain/3ac3c0b0-ecd2-4c50-bf33-4e685e64c44f/test_toolbar_all_buttons.png' });
  }

  console.log('\n--- 2. Clicking 13th Floor button ---');
  await page.click('#btn-13th-floor');
  await page.waitForTimeout(6000);

  const hud2 = await page.evaluate(() => ({
    scene: document.getElementById('hud-scene')?.textContent,
    renderer: document.getElementById('hud-renderer')?.textContent,
    model: document.getElementById('hud-model')?.textContent,
    progress: document.getElementById('hud-progress')?.textContent,
    splat: document.getElementById('hud-splat')?.textContent,
    cam: document.getElementById('hud-cam')?.textContent,
    fps: document.getElementById('hud-fps')?.textContent,
    error: document.getElementById('hud-error')?.textContent,
    errorDisplay: document.getElementById('hud-error')?.style.display
  }));
  console.log('HUD 2 (Returned to 13th Floor):', JSON.stringify(hud2, null, 2));

  await page.screenshot({ path: 'C:/Users/abhij/.gemini/antigravity/brain/3ac3c0b0-ecd2-4c50-bf33-4e685e64c44f/test_returned_13th_floor.png' });

  await browser.close();
})();
