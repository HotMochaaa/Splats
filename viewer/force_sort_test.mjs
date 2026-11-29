import { chromium } from 'playwright';

async function main() {
  const browser = await chromium.launch({
    executablePath: 'C:\\Program Files\\BraveSoftware\\Brave-Browser\\Application\\brave.exe',
    headless: false,
    args: ['--enable-webgl', '--ignore-gpu-blocklist']
  });
  const page = await browser.newPage({ viewport: { width: 1400, height: 900 } });
  await page.goto('http://localhost:5173/?scene=13th-floor&model=gate1', { waitUntil: 'networkidle' });
  await page.waitForTimeout(4000);

  const debugResult = await page.evaluate(async () => {
    const root = window._root;
    const dropIn = root?.children?.find(c => c.viewer);
    const viewer = dropIn?.viewer;
    const mesh = dropIn?.splatMesh;
    
    const before = {
      splatCount: mesh?.getSplatCount(),
      instanceCount: mesh?.geometry?.instanceCount,
      splatRenderCount: viewer?.splatRenderCount,
      sortRunning: viewer?.sortRunning,
      initialized: viewer?.initialized,
      splatRenderReady: viewer?.splatRenderReady,
    };

    let gatherRes = null;
    try {
      gatherRes = viewer.gatherSceneNodesForSort(true);
    } catch(err) {
      gatherRes = 'gatherError: ' + err.message;
    }

    let sortPromiseRes = null;
    try {
      sortPromiseRes = await viewer.runSplatSort(true, true);
    } catch(err) {
      sortPromiseRes = 'sortError: ' + err.message;
    }

    await new Promise(r => setTimeout(r, 1500));

    const after = {
      instanceCount: mesh?.geometry?.instanceCount,
      splatRenderCount: viewer?.splatRenderCount,
      lastSortTime: viewer?.lastSortTime,
      sortRunning: viewer?.sortRunning,
    };

    return { before, gatherRes, sortPromiseRes, after };
  });

  console.log('Force Sort Diagnosis:', JSON.stringify(debugResult, null, 2));
  await page.screenshot({ path: 'C:/Users/abhij/.gemini/antigravity/brain/3ac3c0b0-ecd2-4c50-bf33-4e685e64c44f/viewer_gate1_after_force_sort.png' });
  await browser.close();
}

main().catch(console.error);
