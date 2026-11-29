import { chromium } from 'playwright';

async function testKSplat(modelName, outFilename) {
  console.log(`\n================ Testing KSplat: ${modelName} ================`);
  const browser = await chromium.launch({
    executablePath: 'C:\\Program Files\\BraveSoftware\\Brave-Browser\\Application\\brave.exe',
    headless: false,
    args: ['--enable-webgl', '--ignore-gpu-blocklist']
  });
  const page = await browser.newPage({ viewport: { width: 1400, height: 900 } });

  const errors = [];
  page.on('console', msg => {
    if (msg.type() === 'error') errors.push(msg.text());
    console.log(`[${modelName} CONSOLE]`, msg.type(), msg.text());
  });
  page.on('pageerror', err => {
    errors.push(err.message);
    console.error(`[${modelName} PAGE ERROR]`, err);
  });

  const url = `http://localhost:5173/?scene=13th-floor&model=${modelName}&format=ksplat`;
  console.log('Navigating to', url);
  await page.goto(url, { waitUntil: 'networkidle' });
  await page.waitForTimeout(6000);

  const hudInfo = await page.evaluate(() => {
    return {
      hudScene: document.getElementById('hud-scene')?.textContent,
      hudRenderer: document.getElementById('hud-renderer')?.textContent,
      hudModel: document.getElementById('hud-model')?.textContent,
      hudProgress: document.getElementById('hud-progress')?.textContent,
      hudSplat: document.getElementById('hud-splat')?.textContent,
      hudCam: document.getElementById('hud-cam')?.textContent,
      hudFps: document.getElementById('hud-fps')?.textContent,
      hudError: document.getElementById('hud-error')?.textContent,
      hudErrorDisplay: document.getElementById('hud-error')?.style.display,
      splatCount: window._root?.children?.find(c => c.viewer)?.splatMesh?.getSplatCount(),
      instanceCount: window._root?.children?.find(c => c.viewer)?.splatMesh?.geometry?.instanceCount,
    };
  });
  console.log('HUD Info:', JSON.stringify(hudInfo, null, 2));

  const outPath = `C:/Users/abhij/.gemini/antigravity/brain/3ac3c0b0-ecd2-4c50-bf33-4e685e64c44f/${outFilename}`;
  await page.screenshot({ path: outPath });
  console.log('Screenshot saved to', outPath);

  await browser.close();
  return { hudInfo, errors };
}

async function main() {
  await testKSplat('gate2', 'viewer_gate2_ksplat_test.png');
}

main().catch(console.error);
