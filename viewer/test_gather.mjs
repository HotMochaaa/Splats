import { chromium } from 'playwright';

async function main() {
  const browser = await chromium.launch({
    executablePath: 'C:\\Program Files\\BraveSoftware\\Brave-Browser\\Application\\brave.exe',
    headless: false,
    args: ['--enable-webgl', '--ignore-gpu-blocklist']
  });
  const page = await browser.newPage({ viewport: { width: 1400, height: 900 } });
  await page.goto('http://localhost:5173/?scene=13th-floor&model=gate1', { waitUntil: 'networkidle' });
  await page.waitForTimeout(5000);

  const res = await page.evaluate(() => {
    const root = window._root;
    const dropIn = root?.children?.find(c => c.viewer);
    const viewer = dropIn?.viewer;
    const mesh = dropIn?.splatMesh;
    
    let gAll = null, gNorm = null;
    try { gAll = viewer?.gatherSceneNodesForSort(true); } catch(e) { gAll = e.message; }
    try { gNorm = viewer?.gatherSceneNodesForSort(false); } catch(e) { gNorm = e.message; }

    return {
      splatTree: !!mesh?.getSplatTree(),
      gatherAll: gAll,
      gatherNormal: gNorm,
      sortWorkerIndexesToSortLen: viewer?.sortWorkerIndexesToSort?.length,
      splatCount: mesh?.getSplatCount(),
      maxSplatCount: mesh?.getMaxSplatCount(),
      lastSortTime: viewer?.lastSortTime,
      splatRenderCount: viewer?.splatRenderCount,
      instanceCount: mesh?.geometry?.instanceCount,
    };
  });
  console.log('Gather test result:', JSON.stringify(res, null, 2));
  await browser.close();
}

main().catch(console.error);
