import { chromium } from 'playwright';

async function main() {
  console.log("Launching Brave browser for In-Viewer Debug Nav capture...");
  const browser = await chromium.launch({
    executablePath: 'C:\\Program Files\\BraveSoftware\\Brave-Browser\\Application\\brave.exe',
    headless: false,
    args: ['--enable-webgl', '--ignore-gpu-blocklist']
  });
  const page = await browser.newPage({ viewport: { width: 1400, height: 900 } });

  page.on('console', msg => console.log('BROWSER LOG:', msg.text()));
  page.on('pageerror', err => console.log('BROWSER ERROR:', err));

  const url = 'http://localhost:5173/?scene=13th-floor&model=gate2&debug_nav=1';
  console.log('Navigating to:', url);
  await page.goto(url, { waitUntil: 'networkidle' });

  // Wait until navData is loaded and debugGroup has children
  await page.waitForFunction(() => {
    const nav = window._navigationController;
    return nav && nav.navData && nav.debugGroup && nav.debugGroup.children.length > 0;
  }, { timeout: 30000 });

  // Ensure debugGroup is visible
  const debugStatus = await page.evaluate(() => {
    const nav = window._navigationController;
    if (nav) {
      nav.toggleDebugOverlay(true);
    }
    const btn = document.getElementById('btn-debug-nav');
    return {
      btnText: btn?.textContent,
      debugVisible: nav?.debugGroup?.visible,
      childCount: nav?.debugGroup?.children?.length,
      childrenTypes: nav?.debugGroup?.children?.map(c => c.type + (c.isInstancedMesh ? ` (count: ${c.count})` : ''))
    };
  });
  console.log('Debug Nav Status:', JSON.stringify(debugStatus));

  // Let scene stabilize
  await page.waitForTimeout(2000);

  // Define 3 poses requested by user
  const poses = [
    {
      name: "viewer_debug_nav_pose1_entrance.png",
      desc: "Pose 1: Corridor Entrance / Elevator Lobby",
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
      desc: "Pose 3: Balcony Gallery / North Corridor",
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

    await page.waitForTimeout(2000);

    const outPath = `C:/Users/abhij/.gemini/antigravity/brain/3ac3c0b0-ecd2-4c50-bf33-4e685e64c44f/${p.name}`;
    await page.screenshot({ path: outPath });
    console.log(`Saved screenshot: ${outPath}`);
  }

  await browser.close();
  console.log("All 3 in-viewer debug nav screenshots captured successfully!");
}

main().catch(console.error);
