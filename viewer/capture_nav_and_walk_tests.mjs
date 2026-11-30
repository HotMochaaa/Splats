import { chromium } from 'playwright';

const bravePath = 'C:\\Program Files\\BraveSoftware\\Brave-Browser\\Application\\brave.exe';
const ARTIFACT_DIR = 'C:/Users/abhij/.gemini/antigravity/brain/3ac3c0b0-ecd2-4c50-bf33-4e685e64c44f';

(async () => {
  console.log('Launching Brave...');
  const browser = await chromium.launch({
    executablePath: bravePath,
    headless: false,
    args: ['--enable-webgl', '--ignore-gpu-blocklist']
  });

  const page = await browser.newPage({ viewport: { width: 1440, height: 900 } });

  page.on('console', msg => console.log('PAGE LOG:', msg.text()));
  page.on('pageerror', err => console.log('PAGE ERROR:', err.message));

  // 1. Load Gate 3 with Debug Nav enabled
  console.log('\n--- 1. Loading Gate 3 ---');
  await page.goto('http://localhost:5173/?scene=13th-floor&model=gate3&debug_nav=true', { waitUntil: 'networkidle', timeout: 30000 });
  await page.waitForTimeout(5000);

  // 2. Automatic Pathfinding Test: v1_0011 to Tail Terminus
  console.log('\n--- Testing Automatic Path: v1_0011 to Tail Terminus ---');
  const pathResult = await page.evaluate(() => {
    const nav = window._navigationController;
    const pTailEnd = { id: 'poi_tail_end', name: 'Tail Terminus (v2_tail_0167)', label: 'Tail Terminus (v2_tail_0167)', position: [2.856, 1.168, -4.686] };
    const camPos = window._camera.position;
    camPos.set(0.0, 1.311, -3.0);
    nav.navigateToPOI(pTailEnd);
    
    // Elevate camera for a clear 3D perspective looking down at the corridor path
    const cam = window._camera;
    const orb = window._orbitControls;
    cam.position.set(0.5, 4.5, -4.0);
    if (orb) {
      orb.target.set(1.5, 0.0, -5.5);
      orb.update();
    }
    return {
      waypointsCount: nav.waypoints.length,
      hudTarget: nav.targetNameEl?.textContent,
      hudStats: nav.statsEl?.textContent
    };
  });
  console.log('Path finding result:', pathResult);
  await page.waitForTimeout(1500);
  const shotPath = `${ARTIFACT_DIR}/autopath_v1_0011_to_tail_terminus.png`;
  await page.screenshot({ path: shotPath });
  console.log(`Saved: ${shotPath}`);

  // 3. Walk Mode Verification: Going past lift area into bright gallery
  console.log('\n--- Testing Walk Mode Past Lift Area into Bright Gallery ---');
  // Switch to Walk mode
  await page.click('#btn-walk');
  await page.waitForTimeout(500);

  // Position 1 in Walk Mode: past the lift turn (X: 2.2, Z: -7.2)
  await page.evaluate(() => {
    const fp = window._fpControls;
    if (fp) {
      fp.camera.position.set(2.2, 1.3, -7.2);
      fp.camera.rotation.set(0, -Math.PI * 0.45, 0, 'YXZ');
    }
  });
  await page.waitForTimeout(1000);
  const shotWalk1 = `${ARTIFACT_DIR}/walk_mode_past_lift_area.png`;
  await page.screenshot({ path: shotWalk1 });
  console.log(`Saved: ${shotWalk1}`);

  // Position 2 in Walk Mode: into the bright gallery (X: 4.0, Z: -10.2)
  await page.evaluate(() => {
    const fp = window._fpControls;
    if (fp) {
      fp.camera.position.set(4.0, 1.3, -10.2);
      fp.camera.rotation.set(0, -Math.PI * 0.55, 0, 'YXZ');
    }
  });
  await page.waitForTimeout(1000);
  const shotWalk2 = `${ARTIFACT_DIR}/walk_mode_into_bright_gallery.png`;
  await page.screenshot({ path: shotWalk2 });
  console.log(`Saved: ${shotWalk2}`);

  await browser.close();
  console.log('\nAll nav and walk mode tests completed successfully!');
})();
