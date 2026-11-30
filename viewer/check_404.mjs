import { chromium } from 'playwright';

const bravePath = 'C:\\Program Files\\BraveSoftware\\Brave-Browser\\Application\\brave.exe';

(async () => {
  const browser = await chromium.launch({
    executablePath: bravePath,
    headless: false,
    args: ['--enable-webgl', '--ignore-gpu-blocklist']
  });

  const page = await browser.newPage({ viewport: { width: 1440, height: 900 } });
  
  page.on('console', msg => console.log(`[CONSOLE ${msg.type()}]`, msg.text()));
  page.on('pageerror', err => console.log('[PAGEERROR]', err.message));
  page.on('requestfailed', req => console.log('[REQ FAILED]', req.url(), req.failure()?.errorText));
  page.on('response', res => {
    if (res.status() >= 400) {
      console.log(`[HTTP ${res.status()}]`, res.url());
    }
  });

  await page.goto('http://localhost:5173/?scene=13th-floor&model=gate3', { waitUntil: 'networkidle' });
  await page.waitForTimeout(4000);

  const debug = await page.evaluate(() => {
    const root = window.viewerRoot || window.scene;
    return {
      splatCount: document.getElementById('hud-splat')?.textContent,
      model: document.getElementById('hud-model')?.textContent,
      cam: document.getElementById('hud-cam')?.textContent
    };
  });
  console.log('Page Debug:', debug);

  await browser.close();
})();
