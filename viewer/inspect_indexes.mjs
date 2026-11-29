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

  const debug = await page.evaluate(async () => {
    const root = window._root;
    const dropIn = root?.children?.find(c => c.viewer);
    const viewer = dropIn?.viewer;
    const mesh = dropIn?.splatMesh;
    
    // Intercept sortWorker.onmessage
    const workerMessages = [];
    if (viewer?.sortWorker) {
      const origOnMessage = viewer.sortWorker.onmessage;
      viewer.sortWorker.onmessage = (e) => {
        workerMessages.push({
          sortDone: e.data.sortDone,
          splatSortCount: e.data.splatSortCount,
          splatRenderCount: e.data.splatRenderCount,
          sortTime: e.data.sortTime,
          hasSortedIndexes: !!e.data.sortedIndexes,
          sortedIndexesLength: e.data.sortedIndexes?.length,
        });
        if (origOnMessage) origOnMessage(e);
      };
    }

    // Trigger runSplatSort(true, true)
    await viewer.runSplatSort(true, true);
    await new Promise(r => setTimeout(r, 1000));

    return {
      splatCount: mesh?.getSplatCount(),
      instanceCount: mesh?.geometry?.instanceCount,
      workerMessages,
    };
  });

  console.log('Worker onmessage Intercept:', JSON.stringify(debug, null, 2));
  await browser.close();
}

main().catch(console.error);
