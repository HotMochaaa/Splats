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

  const check = await page.evaluate(() => {
    const root = window._root;
    const dropIn = root?.children?.find(c => c.viewer);
    const viewer = dropIn?.viewer;
    const dropInMesh = dropIn?.splatMesh;
    const viewerMesh = viewer?.splatMesh;

    return {
      sameMesh: dropInMesh === viewerMesh,
      dropInInstanceCount: dropInMesh?.geometry?.instanceCount,
      viewerInstanceCount: viewerMesh?.geometry?.instanceCount,
      dropInSplatCount: dropInMesh?.getSplatCount(),
      viewerSplatCount: viewerMesh?.getSplatCount(),
      geometryDrawRange: dropInMesh?.geometry?.drawRange,
      geometryAttributes: Object.keys(dropInMesh?.geometry?.attributes || {}),
      splatIndexCount: dropInMesh?.geometry?.attributes?.splatIndex?.count,
      splatIndexNeedsUpdate: dropInMesh?.geometry?.attributes?.splatIndex?.needsUpdate,
      dropInVisible: dropIn?.visible,
      meshVisible: dropInMesh?.visible,
      rootChildren: root?.children?.map(c => ({ name: c.name, type: c.type, visible: c.visible })),
    };
  });

  console.log('Mesh Check:', JSON.stringify(check, null, 2));
  await browser.close();
}

main().catch(console.error);
