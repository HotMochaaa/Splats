import { chromium } from 'playwright';

async function main() {
  const browser = await chromium.launch({
    executablePath: 'C:\\Program Files\\BraveSoftware\\Brave-Browser\\Application\\brave.exe',
    headless: false,
    args: ['--enable-webgl', '--ignore-gpu-blocklist']
  });
  const page = await browser.newPage({ viewport: { width: 1400, height: 900 } });

  // Expose function to log from page
  await page.exposeFunction('logWorker', (msg) => {
    console.log('[WORKER LOG]', JSON.stringify(msg));
  });

  await page.addInitScript(() => {
    // Intercept Worker creation
    const OrigWorker = window.Worker;
    window.Worker = function(scriptUrl, options) {
      const w = new OrigWorker(scriptUrl, options);
      const origPostMessage = w.postMessage;
      w.postMessage = function(data, transfer) {
        if (data.init) {
          window.logWorker({ type: 'TO_WORKER_INIT', splatCount: data.init.splatCount, useSharedMemory: data.init.useSharedMemory });
        } else if (data.centers) {
          window.logWorker({ type: 'TO_WORKER_CENTERS', byteLength: data.centers.byteLength, range: data.range });
        } else if (data.sort) {
          window.logWorker({ type: 'TO_WORKER_SORT', splatSortCount: data.sort.splatSortCount, splatRenderCount: data.sort.splatRenderCount });
        } else {
          window.logWorker({ type: 'TO_WORKER_OTHER', keys: Object.keys(data) });
        }
        return origPostMessage.call(this, data, transfer);
      };

      const origAddEventListener = w.addEventListener;
      w.addEventListener('message', (e) => {
        window.logWorker({
          type: 'FROM_WORKER',
          sortDone: e.data.sortDone,
          splatSortCount: e.data.splatSortCount,
          splatRenderCount: e.data.splatRenderCount,
          sortedIndexesLength: e.data.sortedIndexes ? e.data.sortedIndexes.length : 0
        });
      });
      return w;
    };
  });

  await page.goto('http://localhost:5173/?scene=13th-floor&model=gate1', { waitUntil: 'networkidle' });
  await page.waitForTimeout(6000);

  await browser.close();
}

main().catch(console.error);
