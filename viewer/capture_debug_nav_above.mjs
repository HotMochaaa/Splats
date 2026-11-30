import { chromium } from 'playwright';

const bravePath = 'C:\\Program Files\\BraveSoftware\\Brave-Browser\\Application\\brave.exe';
const ARTIFACT_DIR = 'C:/Users/abhij/.gemini/antigravity/brain/3ac3c0b0-ecd2-4c50-bf33-4e685e64c44f';

(async () => {
  console.log('Launching Brave for Item 5: Debug Nav overhead capture...');
  const browser = await chromium.launch({
    executablePath: bravePath,
    headless: false,
    args: ['--enable-webgl', '--ignore-gpu-blocklist']
  });
  const context = await browser.newContext({ viewport: { width: 1440, height: 900 } });
  const page = await context.newPage();

  page.on('console', msg => console.log('PAGE LOG:', msg.text()));
  page.on('pageerror', err => console.log('PAGE ERROR:', err.message));

  console.log('Navigating to http://localhost:5173/?scene=13th-floor&debug_nav=1');
  await page.goto('http://localhost:5173/?scene=13th-floor&debug_nav=1', { waitUntil: 'networkidle' });
  await page.waitForTimeout(5000);

  // Set camera above (4.0, -10.2) looking down
  await page.evaluate(() => {
    const cam = window._camera;
    // Overhead looking down from height Y = 6.0 at (4.0, -10.2)
    cam.position.set(4.0, 6.0, -10.2);
    cam.up.set(0, 0, -1);
    cam.lookAt(4.0, 0.0, -10.2);
    cam.updateProjectionMatrix();
    cam.updateMatrixWorld(true);

    if (window._orbitControls) {
      window._orbitControls.target.set(4.0, 0.0, -10.2);
      window._orbitControls.update();
    }
  });

  await page.waitForTimeout(3000);

  const shotDebugNavAbove = `${ARTIFACT_DIR}/debug_nav_gallery_from_above.png`;
  await page.screenshot({ path: shotDebugNavAbove });
  console.log(`Saved: ${shotDebugNavAbove}`);

  await browser.close();
  console.log('Overhead capture completed successfully!');
})();
