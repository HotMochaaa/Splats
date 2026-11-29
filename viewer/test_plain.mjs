import { chromium } from 'playwright';

(async () => {
  const browser = await chromium.launch({ headless: true });
  const page = await browser.newPage();
  const logs = [];
  page.on('console', msg => logs.push(msg.text()));
  page.on('pageerror', err => logs.push('ERROR: ' + err.message));
  await page.goto('http://localhost:5173/?scene=13th-floor', { waitUntil: 'networkidle' });
  await page.waitForTimeout(4000);
  console.log('Logs:\n' + logs.join('\n'));
  const splatText = await page.$eval('#hud-splat', el => el.textContent).catch(e => e.message);
  const errorText = await page.$eval('#hud-error', el => el.textContent).catch(e => e.message);
  const hudModel = await page.$eval('#hud-model', el => el.textContent).catch(e => e.message);
  console.log('HUD splat:', splatText);
  console.log('HUD error:', errorText);
  console.log('HUD model:', hudModel);
  await page.screenshot({ path: 'C:/Users/abhij/.gemini/antigravity/brain/3ac3c0b0-ecd2-4c50-bf33-4e685e64c44f/test_plain_13th_floor.png' });
  await browser.close();
})();
