import { chromium } from 'playwright';

async function test(url, name) {
  const browser = await chromium.launch({
    executablePath: 'C:\\Program Files\\BraveSoftware\\Brave-Browser\\Application\\brave.exe',
    headless: false,
    args: ['--enable-webgl', '--ignore-gpu-blocklist']
  });
  const page = await browser.newPage({ viewport: { width: 1280, height: 720 } });
  const logs = [];
  page.on('console', msg => logs.push(msg.text()));
  page.on('pageerror', err => logs.push('ERROR: ' + err.message));
  await page.goto(url, { waitUntil: 'networkidle' });
  await page.waitForTimeout(4000);
  console.log(`\n=== ${name} (${url}) ===`);
  console.log('Logs:\n' + logs.join('\n'));
  const splat = await page.$eval('#hud-splat', el => el.textContent).catch(e => e.message);
  const err = await page.$eval('#hud-error', el => el.textContent).catch(e => e.message);
  const model = await page.$eval('#hud-model', el => el.textContent).catch(e => e.message);
  console.log('HUD model:', model);
  console.log('HUD splat:', splat);
  console.log('HUD error:', err);
  await page.screenshot({ path: `C:/Users/abhij/.gemini/antigravity/brain/3ac3c0b0-ecd2-4c50-bf33-4e685e64c44f/${name}.png` });
  await browser.close();
}

(async () => {
  await test('http://localhost:5173/?scene=13th-floor', 'test_plain_default_now_gate2');
  await test('http://localhost:5173/?scene=13th-floor&model=gate1', 'test_explicit_gate1');
  await test('http://localhost:5173/?scene=13th-floor&model=gate2', 'test_explicit_gate2');
})();
