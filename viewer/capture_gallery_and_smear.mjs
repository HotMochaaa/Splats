import { chromium } from 'playwright';

const bravePath = 'C:\\Program Files\\BraveSoftware\\Brave-Browser\\Application\\brave.exe';
const ARTIFACT_DIR = 'C:/Users/abhij/.gemini/antigravity/brain/3ac3c0b0-ecd2-4c50-bf33-4e685e64c44f';

(async () => {
  console.log('Launching Brave for Gallery Smear and Obstacle Captures...');
  const browser = await chromium.launch({
    executablePath: bravePath,
    headless: false,
    args: ['--enable-webgl', '--ignore-gpu-blocklist']
  });
  const context = await browser.newContext({ viewport: { width: 1440, height: 900 } });
  const page = await context.newPage();

  // Load default Gate 3 scene
  console.log('Navigating to http://localhost:5173/?scene=13th-floor');
  await page.goto('http://localhost:5173/?scene=13th-floor', { waitUntil: 'networkidle' });
  await page.waitForTimeout(5000);

  // Switch to Walk mode & ensure Debug Nav is OFF for Item 4
  await page.evaluate(() => {
    const btnWalk = document.getElementById('btn-mode-walk');
    if (btnWalk && !btnWalk.classList.contains('active')) {
      btnWalk.click();
    }
    if (window._navigationController) {
      window._navigationController.toggleDebugOverlay(false);
    }
  });
  await page.waitForTimeout(1000);

  // VIEW 1: Exact pose of v2_tail_0102
  console.log('Setting camera to exact pose of v2_tail_0102...');
  await page.evaluate(() => {
    const cam = window._camera;
    // Position: [6.1492, 1.2345, -11.1074]
    // Dir: [-0.4018, -0.0983, 0.9104]
    cam.position.set(6.1492, 1.2345, -11.1074);
    cam.lookAt(6.1492 - 0.4018 * 10, 1.2345 - 0.0983 * 10, -11.1074 + 0.9104 * 10);
    cam.updateProjectionMatrix();
    cam.updateMatrixWorld(true);
  });
  await page.waitForTimeout(2000);
  const shotPoseExact = `${ARTIFACT_DIR}/walk_mode_gate3_v2_tail_0102_exact.png`;
  await page.screenshot({ path: shotPoseExact });
  console.log(`Saved: ${shotPoseExact}`);

  // VIEW 2: 1 unit to the left of v2_tail_0102
  console.log('Setting camera to 1 unit left of v2_tail_0102...');
  await page.evaluate(() => {
    const cam = window._camera;
    // Left vector: [+0.9138, +0.0213, +0.4056]
    // Pos: [7.0630, 1.2558, -10.7019]
    cam.position.set(7.0630, 1.2558, -10.7019);
    cam.lookAt(7.0630 - 0.4018 * 10, 1.2558 - 0.0983 * 10, -10.7019 + 0.9104 * 10);
    cam.updateProjectionMatrix();
    cam.updateMatrixWorld(true);
  });
  await page.waitForTimeout(2000);
  const shotPoseLeft = `${ARTIFACT_DIR}/walk_mode_gate3_v2_tail_0102_1u_left.png`;
  await page.screenshot({ path: shotPoseLeft });
  console.log(`Saved: ${shotPoseLeft}`);

  // VIEW 3: Position (4.0, 1.3, -10.2) looking down bright gallery
  console.log('Setting camera to (4.0, 1.3, -10.2)...');
  await page.evaluate(() => {
    const cam = window._camera;
    // Position: [4.0, 1.3, -10.2]
    // Looking along gallery direction: [0.41, -0.12, -0.90]
    cam.position.set(4.0, 1.3, -10.2);
    cam.lookAt(4.0 + 0.41 * 10, 1.3 - 0.12 * 10, -10.2 - 0.90 * 10);
    cam.updateProjectionMatrix();
    cam.updateMatrixWorld(true);
  });
  await page.waitForTimeout(2000);
  const shotPoseGallery = `${ARTIFACT_DIR}/walk_mode_gate3_gallery_4_0_neg10_2.png`;
  await page.screenshot({ path: shotPoseGallery });
  console.log(`Saved: ${shotPoseGallery}`);

  // ITEM 5: Obstacles in the gallery - Debug Nav at (4.0, -10.2) from above
  console.log('Switching to Orbit mode & enabling Debug Nav from above (4.0, -10.2)...');
  await page.evaluate(() => {
    const btnOrbit = document.getElementById('btn-mode-orbit');
    if (btnOrbit) btnOrbit.click();

    if (window._navigationController) {
      window._navigationController.toggleDebugOverlay(true);
    }
    const cam = window._camera;
    // Top-down overhead view: positioned at (4.0, 6.5, -10.2) looking straight down at (4.0, 0.0, -10.2)
    cam.position.set(4.0, 6.5, -10.2);
    cam.up.set(0, 0, -1); // Camera up is negative Z (towards gallery windows)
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
  console.log('All gallery and obstacle captures completed successfully!');
})();
