import { chromium } from 'playwright';

const edgePath = 'C:\\Program Files (x86)\\Microsoft\\Edge\\Application\\msedge.exe';

(async () => {
  const browser = await chromium.launch({
    executablePath: edgePath,
    headless: true,
    args: [
      '--headless=new',
      '--enable-webgl',
      '--ignore-gpu-blocklist',
      '--use-gl=angle',
      '--use-angle=d3d11',
      '--disable-gpu-sandbox'
    ]
  });
  const context = await browser.newContext({ ignoreHTTPSErrors: true });
  const page = await context.newPage();

  const consoleLogs = [];
  page.on('console', msg => {
    consoleLogs.push(`[${msg.type()}] ${msg.text()}`);
  });
  page.on('pageerror', err => {
    consoleLogs.push(`[pageerror] ${err.message}`);
  });

  console.log('Navigating to http://localhost:5173/?scene=13th-floor...');
  await page.goto('http://localhost:5173/?scene=13th-floor', { waitUntil: 'networkidle' });
  await page.waitForTimeout(4000);

  const errors = consoleLogs.filter(l => l.startsWith('[error]') || l.startsWith('[pageerror]'));
  console.log('Console logs count:', consoleLogs.length);
  console.log('Errors caught:', errors);

  const hudScene = await page.evaluate(() => document.getElementById('hud-scene')?.textContent);
  const hudSplat = await page.evaluate(() => document.getElementById('hud-splat')?.textContent);
  const hudCam = await page.evaluate(() => document.getElementById('hud-cam')?.textContent);
  const hudFps = await page.evaluate(() => document.getElementById('hud-fps')?.textContent);

  console.log({ hudScene, hudSplat, hudCam, hudFps });

  const screenshotPath = 'c:/Users/abhij/OneDrive/Desktop/Ref/Nammaspace/viewer/live_browser_check.png';
  await page.screenshot({ path: screenshotPath });
  console.log('Screenshot saved to', screenshotPath);

  await browser.close();
})();
