import { chromium } from 'playwright';

async function main() {
  console.log("Launching Brave browser for Navigation screenshots...");
  const browser = await chromium.launch({
    executablePath: 'C:\\Program Files\\BraveSoftware\\Brave-Browser\\Application\\brave.exe',
    headless: false,
    args: ['--enable-webgl', '--ignore-gpu-blocklist']
  });

  // 1. CAPTURE DIAGNOSTIC SCREENSHOT AT v1_0011
  console.log("\n--- Capturing Diagnostic Screenshot (Obstacle Sources) at v1_0011 ---");
  const diagPage = await browser.newPage({ viewport: { width: 1400, height: 900 } });
  const diagUrl = 'http://localhost:5173/?scene=13th-floor&model=gate2&debug_nav=1&diagnose=1';
  console.log('Navigating to:', diagUrl);
  await diagPage.goto(diagUrl, { waitUntil: 'networkidle' });

  await diagPage.waitForFunction(() => {
    const nav = window._navigationController;
    return nav && nav.navData && nav.debugGroup && nav.debugGroup.children.length > 0;
  }, { timeout: 30000 });

  await diagPage.evaluate(() => {
    const nav = window._navigationController;
    if (nav) nav.toggleDebugOverlay(true);
    const camera = window._camera;
    const controls = window._orbitControls;
    if (camera && controls) {
      camera.position.set(0.0, 1.31, -3.0);
      controls.target.set(-1.44, 1.23, -0.37);
      controls.update();
    }
  });

  await diagPage.waitForTimeout(3000);
  const diagPath = 'C:/Users/abhij/.gemini/antigravity/brain/3ac3c0b0-ecd2-4c50-bf33-4e685e64c44f/viewer_diagnose_obstacle_sources_v1_0011.png';
  await diagPage.screenshot({ path: diagPath });
  console.log(`Saved Diagnostic Screenshot: ${diagPath}`);
  await diagPage.close();

  // 2. CAPTURE REBUILT NAVMESH SCREENSHOTS (3 POSES)
  console.log("\n--- Capturing Rebuilt NavMesh Screenshots (3 Poses) ---");
  const page = await browser.newPage({ viewport: { width: 1400, height: 900 } });
  const navUrl = 'http://localhost:5173/?scene=13th-floor&model=gate2&debug_nav=1';
  console.log('Navigating to:', navUrl);
  await page.goto(navUrl, { waitUntil: 'networkidle' });

  await page.waitForFunction(() => {
    const nav = window._navigationController;
    return nav && nav.navData && nav.navData.metadata && nav.navData.metadata.status === 'REBUILT_CARVED_SLICES_VERIFIED' && nav.debugGroup && nav.debugGroup.children.length > 0;
  }, { timeout: 30000 });

  await page.evaluate(() => {
    const nav = window._navigationController;
    if (nav) nav.toggleDebugOverlay(true);
  });

  const poses = [
    {
      name: "viewer_debug_nav_pose1_entrance.png",
      desc: "Pose 1: Corridor ahead of v1_0011 (green floor, red walls)",
      pos: [0.0, 1.31, -3.0],
      target: [-1.44, 1.23, -0.37]
    },
    {
      name: "viewer_debug_nav_pose2_squash_glass.png",
      desc: "Pose 2: Squash Court Glass Enclosure",
      pos: [-1.90, 1.45, 1.27],
      target: [-2.71, 1.45, 1.06]
    },
    {
      name: "viewer_debug_nav_pose3_balcony.png",
      desc: "Pose 3: Gallery / North Corridor",
      pos: [-2.99, 1.44, 3.16],
      target: [-2.50, 1.44, 2.00]
    }
  ];

  for (const p of poses) {
    console.log(`Setting camera for ${p.desc}...`);
    await page.evaluate(({ pos, target }) => {
      const controls = window._orbitControls;
      const camera = window._camera;
      if (camera && controls) {
        camera.position.set(pos[0], pos[1], pos[2]);
        controls.target.set(target[0], target[1], target[2]);
        controls.update();
      }
    }, p);

    await page.waitForTimeout(2500);

    const outPath = `C:/Users/abhij/.gemini/antigravity/brain/3ac3c0b0-ecd2-4c50-bf33-4e685e64c44f/${p.name}`;
    await page.screenshot({ path: outPath });
    console.log(`Saved screenshot: ${outPath}`);
  }

  await browser.close();
  console.log("All screenshots captured successfully!");
}

main().catch(console.error);
