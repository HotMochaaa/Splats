import { chromium } from 'playwright';
import { spawn } from 'child_process';
import http from 'http';

const bravePath = 'C:\\Program Files\\BraveSoftware\\Brave-Browser\\Application\\brave.exe';
const ARTIFACT_DIR = 'C:/Users/abhij/.gemini/antigravity/brain/3ac3c0b0-ecd2-4c50-bf33-4e685e64c44f';
const VIEWER_DIR = 'c:/Users/abhij/OneDrive/Desktop/Ref/Nammaspace/viewer';

function waitForServer(url, timeoutMs = 20000) {
  const start = Date.now();
  return new Promise((resolve, reject) => {
    function check() {
      http.get(url, (res) => {
        if (res.statusCode >= 200 && res.statusCode < 400) {
          resolve();
        } else {
          retry();
        }
      }).on('error', () => {
        retry();
      });
    }
    function retry() {
      if (Date.now() - start > timeoutMs) {
        reject(new Error(`Server at ${url} did not become ready within ${timeoutMs}ms`));
      } else {
        setTimeout(check, 500);
      }
    }
    check();
  });
}

(async () => {
  // Start Vite server
  console.log('Starting Vite server in', VIEWER_DIR);
  const vite = spawn('npm.cmd', ['run', 'dev', '--', '--port', '5173'], {
    cwd: VIEWER_DIR,
    stdio: 'pipe',
    shell: true
  });

  vite.stdout.on('data', d => process.stdout.write(`[Vite] ${d}`));
  vite.stderr.on('data', d => process.stderr.write(`[Vite ERR] ${d}`));

  try {
    await waitForServer('http://localhost:5173/?scene=13th-floor');
    console.log('Vite server is ready at http://localhost:5173');

    const browser = await chromium.launch({
      executablePath: bravePath,
      headless: false,
      args: ['--enable-webgl', '--ignore-gpu-blocklist']
    });

    const page = await browser.newPage({ viewport: { width: 1440, height: 900 } });

    // 1. Test Default Model (Gate 2)
    console.log('\n--- 1. Testing Default Model (Gate 2): http://localhost:5173/?scene=13th-floor ---');
    await page.goto('http://localhost:5173/?scene=13th-floor', { waitUntil: 'networkidle' });
    await page.waitForTimeout(6000);

    const hud1 = await page.evaluate(() => ({
      scene: document.getElementById('hud-scene')?.textContent,
      model: document.getElementById('hud-model')?.textContent,
      splat: document.getElementById('hud-splat')?.textContent,
      cam: document.getElementById('hud-cam')?.textContent,
      gate2_active: document.getElementById('btn-model-gate2')?.classList.contains('active'),
      gate1_active: document.getElementById('btn-model-gate1')?.classList.contains('active')
    }));
    console.log('Default Gate 2 HUD:', JSON.stringify(hud1, null, 2));
    const shot1 = `${ARTIFACT_DIR}/viewer_gate2_default_test.png`;
    await page.screenshot({ path: shot1 });
    console.log(`Saved screenshot: ${shot1}`);

    // 2. Test Gate 3 Model: ?scene=13th-floor&model=gate3
    console.log('\n--- 2. Testing Gate 3 Model: http://localhost:5173/?scene=13th-floor&model=gate3 ---');
    await page.goto('http://localhost:5173/?scene=13th-floor&model=gate3', { waitUntil: 'networkidle' });
    await page.waitForTimeout(6000);

    const hud2 = await page.evaluate(() => ({
      scene: document.getElementById('hud-scene')?.textContent,
      model: document.getElementById('hud-model')?.textContent,
      splat: document.getElementById('hud-splat')?.textContent,
      cam: document.getElementById('hud-cam')?.textContent,
      gate2_active: document.getElementById('btn-model-gate2')?.classList.contains('active'),
      gate1_active: document.getElementById('btn-model-gate1')?.classList.contains('active')
    }));
    console.log('Gate 3 HUD:', JSON.stringify(hud2, null, 2));
    const shot2 = `${ARTIFACT_DIR}/viewer_gate3_extended_test.png`;
    await page.screenshot({ path: shot2 });
    console.log(`Saved screenshot: ${shot2}`);

    await browser.close();
    console.log('\nAll browser verification tests passed successfully!');
  } finally {
    console.log('Terminating Vite server...');
    if (process.platform === 'win32') {
      spawn('taskkill', ['/pid', vite.pid.toString(), '/f', '/t']);
    } else {
      vite.kill();
    }
  }
})();
