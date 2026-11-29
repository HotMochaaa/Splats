import { chromium } from 'playwright';
import fs from 'fs';
import path from 'path';

async function runQC() {
  console.log('=======================================================');
  console.log('Automated QC Test Suite (13th Floor Web Viewer)');
  console.log('=======================================================\n');

  const report = {
    timestamp: new Date().toISOString(),
    tests: [],
    passed: 0,
    failed: 0,
  };

  function record(name, pass, details) {
    report.tests.push({ name, pass, details });
    if (pass) {
      report.passed++;
      console.log(`[PASS] ${name}: ${details}`);
    } else {
      report.failed++;
      console.error(`[FAIL] ${name}: ${details}`);
    }
  }

  // TEST 1: NavMesh JSON Integrity & Path Verification
  const navmeshPath = path.resolve('public/scenes/13th-floor/navmesh.json');
  if (!fs.existsSync(navmeshPath)) {
    record('NavMesh File Existence', false, 'navmesh.json not found');
  } else {
    const navmesh = JSON.parse(fs.readFileSync(navmeshPath, 'utf8'));
    record('NavMesh File Existence', true, `Found 5cm grid (${navmesh.metadata.width}x${navmesh.metadata.height})`);

    const poiCount = navmesh.pois.length;
    record('POI Count Verification', poiCount === 5, `Expected 5 POIs, found ${poiCount}`);

    const pathCount = Object.keys(navmesh.paths).length;
    record('Precomputed Paths Coverage', pathCount === 10, `Expected 10 bidirectional paths, found ${pathCount}`);

    let allPathsOnFloor = true;
    let maxElevation = -Infinity, minElevation = Infinity;
    for (const [key, p] of Object.entries(navmesh.paths)) {
      for (const wp of p.waypoints) {
        minElevation = Math.min(minElevation, wp[1]);
        maxElevation = Math.max(maxElevation, wp[1]);
        if (wp[1] < 0.0 || wp[1] > 0.20) {
          allPathsOnFloor = false;
        }
      }
    }
    record('Path Floor Elevation (Y-up)', allPathsOnFloor, `Elevations between ${minElevation.toFixed(2)}m and ${maxElevation.toFixed(2)}m (Floor Y=0.00m)`);
  }

  // TEST 2: Scene JSON Configuration
  const scenePath = path.resolve('public/scenes/13th-floor/scene.json');
  if (!fs.existsSync(scenePath)) {
    record('Scene Spec Existence', false, 'scene.json not found');
  } else {
    const sc = JSON.parse(fs.readFileSync(scenePath, 'utf8'));
    record('Scene ID & Coordinate System', sc.id === '13th-floor' && sc.coordinateSystem === 'y-up', `ID=${sc.id}, Units=${sc.units}`);
    record('Spawn Position Validity', sc.spawn && sc.spawn.position.length === 3, `Spawn: [${sc.spawn.position.join(', ')}]`);
  }

  // TEST 3: Browser UI & WebGL Runtime Automation
  console.log('\nLaunching Chromium/Edge browser for WebGL validation...');
  let browser = null;
  const edgePath = 'C:\\Program Files (x86)\\Microsoft\\Edge\\Application\\msedge.exe';
  try {
    browser = await chromium.launch({
      executablePath: fs.existsSync(edgePath) ? edgePath : undefined,
      channel: fs.existsSync(edgePath) ? undefined : 'msedge',
      headless: true,
      args: ['--use-gl=angle', '--use-angle=gl', '--no-sandbox', '--disable-gpu-sandbox']
    });

    const page = await browser.newPage({ viewport: { width: 1440, height: 900 } });
    const consoleLogs = [];
    page.on('console', msg => consoleLogs.push(`[${msg.type()}] ${msg.text()}`));
    page.on('pageerror', err => consoleLogs.push(`[error] ${err.message}`));

    const targetUrl = 'http://localhost:5173/?scene=13th-floor';
    console.log(`Navigating to ${targetUrl}...`);
    const resp = await page.goto(targetUrl, { waitUntil: 'domcontentloaded', timeout: 15000 });

    record('HTTP 200 Server Response', resp.status() === 200, `Status code ${resp.status()}`);

    // Wait for canvas
    await page.waitForSelector('canvas', { timeout: 10000 });
    record('WebGL Canvas Element Rendered', true, 'Canvas tag mounted to DOM');

    // Wait 2 seconds for Three.js initialization and POI loading
    await page.waitForTimeout(2500);

    // Verify POI list in DOM
    const poiItems = await page.$$('.poi-list-item');
    record('POI UI Markers Rendered', poiItems.length >= 5, `Found ${poiItems.length} active POI list entries in HUD`);

    // Click Squash Court POI
    const squashPoi = await page.$('.poi-list-item[data-id="poi_squash_court"]');
    if (squashPoi) {
      await squashPoi.click();
      await page.waitForTimeout(1000);

      // Check Nav HUD pill display
      const pillDisplay = await page.$eval('#nav-hud-pill', el => window.getComputedStyle(el).display);
      const pillText = await page.$eval('#nav-target-name', el => el.textContent);
      const statsText = await page.$eval('#nav-stats', el => el.textContent);

      record('Interactive Nav Path Activation', pillDisplay === 'flex', `Pill displayed (${pillDisplay}), Target="${pillText}", Stats="${statsText}"`);
    } else {
      record('Interactive Nav Path Activation', false, 'Squash court POI element not clickable');
    }

    // Capture screenshot evidence
    const qaDir = 'c:/Users/abhij/OneDrive/Desktop/Ref/Nammaspace/reconstruction/workspaces/13th_floor/qa';
    const screenshotPath = path.join(qaDir, 'playwright_13th_floor_qa.png');
    await page.screenshot({ path: screenshotPath, fullPage: false });
    record('QA Screenshot Capture', fs.existsSync(screenshotPath), `Saved to ${screenshotPath}`);

    // Copy to artifact directory
    const artifactPath = 'C:/Users/abhij/.gemini/antigravity/brain/3ac3c0b0-ecd2-4c50-bf33-4e685e64c44f/playwright_13th_floor_qa.png';
    fs.copyFileSync(screenshotPath, artifactPath);

  } catch (err) {
    record('Browser Automation Runtime', false, `Error: ${err.message}`);
  } finally {
    if (browser) await browser.close();
  }

  console.log('\n-------------------------------------------------------');
  console.log(`QC Summary: ${report.passed} Passed, ${report.failed} Failed`);
  console.log('-------------------------------------------------------');

  // Save report JSON
  fs.writeFileSync(
    'c:/Users/abhij/OneDrive/Desktop/Ref/Nammaspace/reconstruction/workspaces/13th_floor/qa/qc_results.json',
    JSON.stringify(report, null, 2)
  );

  return report.failed === 0 ? 0 : 1;
}

runQC().then(code => process.exit(code));
