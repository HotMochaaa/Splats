import { chromium } from 'playwright';
import fs from 'fs';

const edgePath = 'C:\\Program Files (x86)\\Microsoft\\Edge\\Application\\msedge.exe';
const artifactDir = 'C:\\Users\\abhij\\.gemini\\antigravity\\brain\\3ac3c0b0-ecd2-4c50-bf33-4e685e64c44f';

const browser = await chromium.launch({
  executablePath: edgePath,
  headless: true,
  args: [
    '--headless=new',
    '--enable-webgl',
    '--ignore-gpu-blocklist',
    '--use-gl=angle',
    '--use-angle=d3d11',
    '--disable-gpu-sandbox'
  ]
});

async function capture(url, outPath, label) {
  console.log(`Loading ${label}: ${url}`);
  const page = await browser.newPage({ viewport: { width: 1280, height: 720 } });
  
  page.on('console', msg => {
    if (msg.type() === 'error') console.log(`[Browser Console Error]`, msg.text());
  });

  await page.goto(url, { waitUntil: 'domcontentloaded', timeout: 30000 });

  // Wait for 6 seconds for WebGL splat / points to load and stabilize
  await new Promise(r => setTimeout(r, 6000));

  const hudData = await page.evaluate(() => {
    return {
      scene: document.getElementById('hud-scene')?.innerText || '',
      splat: document.getElementById('hud-splat')?.innerText || '',
      cam: document.getElementById('hud-cam')?.innerText || '',
      fps: document.getElementById('hud-fps')?.innerText || ''
    };
  });

  await page.screenshot({ path: outPath });
  console.log(`[Captured ${label}] HUD:`, JSON.stringify(hudData), `Saved to: ${outPath}`);
  await page.close();
  return hudData;
}

try {
  const splatHud = await capture('http://localhost:5173/?scene=13th-floor', `${artifactDir}\\viewer_splat_mode.png`, 'Splat Mode');
  const pointsHud = await capture('http://localhost:5173/?scene=13th-floor&mode=points', `${artifactDir}\\viewer_points_mode.png`, 'Points Fallback Mode');

  console.log('\n=== VIEWER QA RESULTS ===');
  console.log('Splat Mode HUD:', splatHud);
  console.log('Points Mode HUD:', pointsHud);
  console.log('=========================');
} catch (e) {
  console.error('QA capture error:', e);
} finally {
  await browser.close();
}
