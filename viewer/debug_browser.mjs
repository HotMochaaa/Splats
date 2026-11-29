import { chromium } from 'playwright';

async function testModel(modelName, outFilename) {
  console.log(`\n================ Testing Model: ${modelName} ================`);
  const browser = await chromium.launch({
    executablePath: 'C:\\Program Files\\BraveSoftware\\Brave-Browser\\Application\\brave.exe',
    headless: false,
    args: ['--enable-webgl', '--ignore-gpu-blocklist']
  });
  const page = await browser.newPage({ viewport: { width: 1400, height: 900 } });

  page.on('console', msg => console.log(`[${modelName} CONSOLE]`, msg.type(), msg.text()));
  page.on('pageerror', err => console.error(`[${modelName} PAGE ERROR]`, err));

  const url = `http://localhost:5173/?scene=13th-floor&model=${modelName}`;
  console.log('Navigating to', url);
  await page.goto(url, { waitUntil: 'networkidle' });

  // Wait for splat loading and sorting
  console.log('Waiting for splat loading and first frames...');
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
  return hudInfo;
}

async function main() {
  await testModel('gate1', 'viewer_gate1_ply_direct.png');
  await testModel('gate2', 'viewer_gate2_ply_direct.png');
}

main().catch(console.error);
