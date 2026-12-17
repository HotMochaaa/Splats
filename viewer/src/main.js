import * as THREE from 'three';
import { FirstPersonControls } from './firstPersonControls.js';
import { loadScene } from './sceneLoader.js';
import { POIManager } from './poiManager.js';
import { Minimap } from './minimap.js';
import { CollisionBoxManager } from './collisionBoxes.js';

const errPanel = document.createElement('div');
errPanel.style.cssText = 'position:fixed;top:8px;right:8px;max-width:46vw;max-height:60vh;overflow:auto;'
  + 'z-index:99;font:11px/1.4 monospace;color:#ff9b9b;background:rgba(30,0,0,0.72);'
  + 'padding:8px 10px;border:1px solid #663;border-radius:6px;white-space:pre-wrap;display:none;';
document.body.appendChild(errPanel);
function logErr(tag, msg) {
  errPanel.style.display = 'block';
  errPanel.textContent += `[${tag}] ${msg}\n`;
}
window.addEventListener('error', (e) => logErr('error', e.message + (e.filename ? ` @ ${e.filename}:${e.lineno}` : '')));
window.addEventListener('unhandledrejection', (e) => logErr('promise', String(e.reason && e.reason.message || e.reason)));
const _cerr = console.error.bind(console);
console.error = (...a) => { logErr('console', a.map(String).join(' ')); _cerr(...a); };
const _cwarn = console.warn.bind(console);
console.warn = (...a) => { _cwarn(...a); };

const urlParams = new URLSearchParams(window.location.search);
const activeScene = urlParams.get('scene') || 'custom-video-v3D';
const SCENE_URL = activeScene.endsWith('.json') ? `/scenes/${activeScene}` : `/scenes/${activeScene}/scene.json`;

const appEl = document.getElementById('app');
const overlay = document.getElementById('overlay');
const crosshair = document.getElementById('crosshair');
const sceneTransition = document.getElementById('scene-transition');
const sceneTransitionLabel = document.getElementById('scene-transition-label');
const hudScene = document.getElementById('hud-scene');
const hudRenderer = document.getElementById('hud-renderer');
const hudModel = document.getElementById('hud-model');
const hudProgress = document.getElementById('hud-progress');
const hudSplat = document.getElementById('hud-splat');
const hudCam = document.getElementById('hud-cam');
const hudFps = document.getElementById('hud-fps');
const hudError = document.getElementById('hud-error');

const renderer = new THREE.WebGLRenderer({ antialias: true, alpha: true, preserveDrawingBuffer: true });
renderer.setPixelRatio(Math.min(window.devicePixelRatio, 2));
renderer.setSize(window.innerWidth, window.innerHeight);
renderer.outputColorSpace = THREE.SRGBColorSpace;
appEl.appendChild(renderer.domElement);

// Extract WebGL GPU Renderer Name
try {
  const gl = renderer.getContext();
  const debugInfo = gl.getExtension('WEBGL_debug_renderer_info');
  const gpuName = debugInfo ? gl.getParameter(debugInfo.UNMASKED_RENDERER_WEBGL) : gl.getParameter(gl.RENDERER);
  if (hudRenderer) hudRenderer.textContent = `gpu: ${gpuName}`;
} catch (e) {
  if (hudRenderer) hudRenderer.textContent = 'gpu: WebGL';
}

const scene = new THREE.Scene();
const worldGroup = new THREE.Group();
worldGroup.name = 'ar-world-anchor';
scene.add(worldGroup);

let bgModeIndex = 0;
const bgColors = [
  { name: 'Soft Neutral Room Tone', color: 0x1c2026 },
  { name: 'Pitch Dark', color: 0x0b0d10 },
  { name: 'Debug Magenta', color: 0xff00ff }
];
scene.background = new THREE.Color(bgColors[0].color);

const camera = new THREE.PerspectiveCamera(70, window.innerWidth / window.innerHeight, 0.05, 1000);

import { OrbitControls } from 'three/examples/jsm/controls/OrbitControls.js';
import { NavigationController } from './navigation.js';
import { ARNavigationController } from './arNavigation.js';

let fpControls = null;
let orbitControls = null;
let poiManager = null;
let navigationController = null;
let arController = null;
let minimap = null;
let collisionBoxManager = null;
let activeMode = 'orbit';
let angleLimitActive = false;
const clock = new THREE.Clock();

async function init() {
  const requestedModel = urlParams.get('model') || (activeScene === '13th-floor' ? 'gate3' : 'default');
  const selectedModel = activeScene === '13th-floor' && ['gate1', 'gate2'].includes(requestedModel)
    ? 'gate3'
    : requestedModel;
  if (hudModel) hudModel.textContent = `model: ${selectedModel.toUpperCase()}`;
  if (hudProgress) hudProgress.textContent = 'load: connecting...';

  const { config, root, debug } = await loadScene(SCENE_URL, {
    onProgress: (percent, percentStr) => {
      if (hudProgress) {
        hudProgress.textContent = percent >= 100 ? 'load: 100% (ready)' : `load: ${percentStr || (Math.round(percent) + '%')}`;
      }
    }
  });

  minimap = new Minimap(document.getElementById('minimap-canvas'), camera, config.bounds);
  worldGroup.add(root);
  window._scene = scene;
  window._worldGroup = worldGroup;
  window._root = root;
  window._camera = camera;
  window._renderer = renderer;

  poiManager = new POIManager(worldGroup, camera, renderer, appEl);
  poiManager.setMinimap(minimap);
  await poiManager.loadPOILabels(activeScene);

  if (debug && debug.sampledTone) {
    bgColors[0].color = debug.sampledTone;
    scene.background = debug.sampledTone;
    console.log('[main] Set default background to sampled room tone:', `#${debug.sampledTone.getHexString()}`);
  }

  if (debug && debug.splatError) {
    if (hudError) {
      hudError.style.display = 'block';
      hudError.textContent = `LOAD ERROR: ${debug.splatError}`;
    }
  }

  const splatCountFormatted = typeof debug?.splatCount === 'number'
    ? debug.splatCount.toLocaleString()
    : (debug?.splatCount ?? '(none)');
  hudSplat.textContent = `splat: count ${splatCountFormatted}`;

  orbitControls = new OrbitControls(camera, renderer.domElement);
  orbitControls.enableDamping = true;
  orbitControls.dampingFactor = 0.05;
  orbitControls.minDistance = 0.2;
  orbitControls.maxDistance = (config.id === '13th-floor' || config.id === 'auditorium-20k' || config.id === 'corridor-r1' || config.id === 'corridor-r2' || config.id === 'corridor-r4' || config.id === 'sac-third-floor') ? 45.0 : 8.0;
  window._orbitControls = orbitControls;

  navigationController = new NavigationController(worldGroup, camera, orbitControls);
  navigationController.setMinimap(minimap);
  navigationController.setCollisionBounds(config.bounds);
  window._navigationController = navigationController;
  window._scene = scene;
  window._camera = camera;
  await navigationController.loadNavMesh(activeScene);

  if (poiManager && !poiManager.poiData.length && Array.isArray(navigationController.navData?.pois)) {
    poiManager.setPOIs(navigationController.navData.pois.map((poi) => ({
      id: poi.id,
      label: poi.label || poi.name,
      name: poi.name || poi.label,
      category: 'Navigation',
      position: poi.pos,
      size: [0, 0, 0],
      views_count: 0,
    })));
  }

  if (poiManager) {
    poiManager.setControls(orbitControls);
    poiManager.setNavigationController(navigationController);
  }

  fpControls = new FirstPersonControls(camera, renderer.domElement, config);
  navigationController.setControls(orbitControls, fpControls);
  if (navigationController?.navData) {
    fpControls.setNavMesh(navigationController.navData);
  }
  if (config.assets?.collision) {
    const collisionUrl = `/scenes/${config.id}/${config.assets.collision}`;
    const collisionResponse = await fetch(collisionUrl, { cache: 'no-store' });
    if (!collisionResponse.ok) {
      throw new Error(`Procedural collision data not found: ${collisionUrl} (${collisionResponse.status})`);
    }
    fpControls.setCollisionVolume(await collisionResponse.json());
    console.info(`[main] Loaded procedural voxel collision for ${config.id}.`);
  }
  const doorZones = poiManager?.poiData
    .filter((poi) => String(poi.category || '').toLowerCase().includes('door'))
    .map((poi) => ({
      position: poi.position,
      size: poi.size,
    })) ?? [];
  collisionBoxManager = new CollisionBoxManager({
    scene: worldGroup,
    camera,
    renderer,
    config,
    fpControls,
    doorZones,
  });
  await collisionBoxManager.load();
  window._collisionBoxManager = collisionBoxManager;
  window._fpControls = fpControls;
  scene.add(fpControls.object);

  const arPanel = document.getElementById('ar-nav-panel');
  const btnArNav = document.getElementById('btn-ar-nav');
  const arForward = new THREE.Vector3();
  arController = new ARNavigationController({
    scene,
    worldGroup,
    camera,
    renderer,
    root,
    fpControls,
    poiManager,
    navigationController,
    config,
    getDefaultBgColor: () => new THREE.Color(bgColors[bgModeIndex].color),
    dom: {
      panel: arPanel,
      targetSelect: document.getElementById('ar-target-select'),
      startSelect: document.getElementById('ar-start-select'),
      directionArrow: document.getElementById('ar-direction-arrow'),
      destinationEl: document.getElementById('ar-destination'),
      distanceEl: document.getElementById('ar-distance'),
      routeStatusEl: document.getElementById('ar-route-status'),
      cameraFeed: document.getElementById('ar-camera-feed'),
      liveOverlay: document.getElementById('ar-live-overlay'),
      liveArrow: document.getElementById('ar-live-arrow'),
      liveName: document.getElementById('ar-live-name'),
      liveStatus: document.getElementById('ar-live-status'),
      liveTurnPrompt: document.getElementById('ar-live-turn'),
      trackingBadge: document.getElementById('ar-tracking-badge'),
      calibrateBtn: document.getElementById('ar-calibrate'),
      twinToggleBtn: document.getElementById('ar-twin-toggle'),
      walkHoldBtn: document.getElementById('ar-walk-hold'),
      webxrBtn: document.getElementById('ar-webxr-btn'),
      enableSensorsBtn: document.getElementById('ar-enable-sensors'),
    },
  });
  window._arController = arController;

  const btn13thFloor = document.getElementById('btn-13th-floor');
  const btnV3dSuperclean = document.getElementById('btn-v3d-superclean');
  const btnAuditorium = document.getElementById('btn-auditorium');
  const btnSac3f = document.getElementById('btn-sac-3f');
  const btnModelGate3 = document.getElementById('btn-model-gate3');
  const btnOrbit = document.getElementById('btn-orbit');
  const btnWalk = document.getElementById('btn-walk');
  const btnVerticalMotion = document.getElementById('btn-vertical-motion');
  const btnDebugNav = document.getElementById('btn-debug-nav');
  const btnCollisionBoxes = document.getElementById('btn-collision-boxes');
  const btnExportCollision = document.getElementById('btn-export-collision');
  const btnAngleLimit = document.getElementById('btn-angle-limit');
  const btnBgToggle = document.getElementById('btn-bg-toggle');
  const btnPointsToggle = document.getElementById('btn-points-toggle');
  const btnReset = document.getElementById('btn-reset');

  btnModelGate3?.classList.add('active');

  function playSceneTransition(toAR) {
    if (!sceneTransition || !sceneTransitionLabel) return;
    sceneTransition.dataset.direction = toAR ? 'to-ar' : 'to-scene';
    sceneTransitionLabel.textContent = toAR ? 'AR Link Established' : 'Reconstructed View Restored';
    sceneTransition.classList.remove('active');
    void sceneTransition.offsetWidth;
    sceneTransition.classList.add('active');
  }

  sceneTransition?.addEventListener('animationend', (event) => {
    if (event.target === sceneTransition && event.animationName === 'scene-transition-reveal') {
      sceneTransition.classList.remove('active');
    }
  });

  btnModelGate3?.addEventListener('click', () => {
    const p = new URLSearchParams(window.location.search);
    p.set('scene', '13th-floor');
    p.set('model', 'gate3');
    window.location.search = p.toString();
  });

  const currentMode = new URLSearchParams(window.location.search).get('mode');
  if (currentMode === 'points') {
    btnPointsToggle?.classList.add('active');
    btnPointsToggle.textContent = '✨ Splat Mode';
  }

  btnPointsToggle?.addEventListener('click', () => {
    const params = new URLSearchParams(window.location.search);
    if (params.get('mode') === 'points') {
      params.delete('mode');
    } else {
      params.set('mode', 'points');
    }
    window.location.search = params.toString();
  });

  let debugNavActive = urlParams.has('debug_nav');
  if (debugNavActive) {
    if (btnDebugNav) {
      btnDebugNav.textContent = `🛠️ Debug Nav: ON`;
      btnDebugNav.classList.add('active');
    }
    navigationController?.toggleDebugOverlay(true);
  }
  btnDebugNav?.addEventListener('click', () => {
    debugNavActive = !debugNavActive;
    btnDebugNav.textContent = `🛠️ Debug Nav: ${debugNavActive ? 'ON' : 'OFF'}`;
    btnDebugNav.classList.toggle('active', debugNavActive);
    navigationController?.toggleDebugOverlay(debugNavActive);
  });

  const devMode = urlParams.has('dev') || urlParams.has('author');
  if (btnExportCollision) {
    btnExportCollision.hidden = !devMode;
  }
  function updateCollisionLabel() {
    if (!btnCollisionBoxes) return;
    const collisionOn = fpControls?.collisionEnabled !== false;
    const boxesShown = collisionBoxManager?.outlinesShown === true;
    btnCollisionBoxes.textContent = `🧱 Collision: ${collisionOn ? 'ON' : 'OFF'} · Boxes: ${boxesShown ? 'SHOWN' : 'HIDDEN'}`;
    btnCollisionBoxes.classList.toggle('active', boxesShown);
    btnCollisionBoxes.setAttribute('aria-pressed', String(boxesShown));
    btnCollisionBoxes.title = 'Toggle hitbox outlines (H). Press C to turn collision on/off.';
  }
  updateCollisionLabel();
  btnCollisionBoxes?.addEventListener('click', () => {
    collisionBoxManager?.toggleOutlines(!collisionBoxManager.outlinesShown);
    updateCollisionLabel();
  });
  btnExportCollision?.addEventListener('click', () => collisionBoxManager?.exportJSON());

  if (activeScene === '13th-floor') {
    btn13thFloor?.classList.add('active');
  } else {
    btn13thFloor?.classList.remove('active');
  }

  btn13thFloor?.addEventListener('click', () => {
    window.location.search = '?scene=13th-floor&model=' + (urlParams.get('model') || 'gate3');
  });

  if (activeScene === 'custom-video-v3D') {
    btnV3dSuperclean?.classList.add('active');
  } else {
    btnV3dSuperclean?.classList.remove('active');
  }

  btnV3dSuperclean?.addEventListener('click', () => {
    window.location.search = '?scene=custom-video-v3D';
  });

  if (activeScene === 'auditorium-20k') {
    btnAuditorium?.classList.add('active');
  } else {
    btnAuditorium?.classList.remove('active');
  }
  btnAuditorium?.addEventListener('click', () => {
    window.location.search = '?scene=auditorium-20k';
  });

  if (activeScene === 'sac-third-floor') {
    btnSac3f?.classList.add('active');
  } else {
    btnSac3f?.classList.remove('active');
  }
  btnSac3f?.addEventListener('click', () => {
    window.location.search = '?scene=sac-third-floor';
  });

  function setMode(mode) {
    const prevMode = activeMode;
    activeMode = mode;
    const arActive = mode === 'ar';
    if (prevMode !== mode && (prevMode === 'ar' || arActive)) {
      playSceneTransition(arActive);
    }
    poiManager?.setWalkMode(mode === 'fp');
    document.body.classList.toggle('ar-navigation-active', arActive);
    arPanel.classList.toggle('visible', arActive);
    arPanel.setAttribute('aria-hidden', String(!arActive));
    btnArNav?.classList.toggle('active', arActive);
    btnArNav?.setAttribute('aria-pressed', String(arActive));
    if (mode === 'orbit') {
      document.exitPointerLock?.();
      arController?.stop();
      fpControls?.clearKeys?.();
      orbitControls.enabled = true;
      btnOrbit?.classList.add('active');
      btnWalk?.classList.remove('active');
      overlay?.classList.add('hidden');
      crosshair.style.display = 'none';
      hudScene.textContent = `scene: ${config.name ?? config.id ?? 'scene'} [Orbit: Drag to Rotate, Wheel to Zoom]`;
    } else if (arActive) {
      document.exitPointerLock?.();
      fpControls?.clearKeys?.();
      orbitControls.enabled = false;
      btnWalk?.classList.remove('active');
      btnOrbit?.classList.remove('active');
      overlay?.classList.add('hidden');
      crosshair.style.display = 'none';
      hudScene.textContent = `scene: ${config.name ?? config.id ?? 'scene'} [AR Navigation]`;
      arController?.start(prevMode === 'orbit');
    } else {
      arController?.stop();
      orbitControls.enabled = false;
      btnWalk?.classList.add('active');
      btnOrbit?.classList.remove('active');
      document.activeElement?.blur?.();
      if (!document.pointerLockElement) {
        fpControls.lock();
      }
      hudScene.textContent = `scene: ${config.name ?? config.id ?? 'scene'} [Walk: WASD · Aim dot + click POI · Enter Auto-Walk · ESC to Orbit]`;
    }
  }

  function setAngleLimit(enabled) {
    angleLimitActive = enabled;
    if (btnAngleLimit) {
      btnAngleLimit.textContent = `🔭 Angle Limit: ${enabled ? 'ON' : 'OFF'}`;
      btnAngleLimit.classList.toggle('active', enabled);
    }
    if (orbitControls) {
      orbitControls.maxPolarAngle = enabled ? Math.PI * 0.52 : Math.PI;
    }
    if (fpControls) {
      fpControls.setAngleLimit(enabled);
    }
  }

  btnAngleLimit?.addEventListener('click', () => {
    setAngleLimit(!angleLimitActive);
  });

  btnVerticalMotion?.addEventListener('click', () => {
    const enabled = !fpControls.verticalMotionEnabled;
    fpControls.setVerticalMotionEnabled(enabled);
    btnVerticalMotion.textContent = `↕ Vertical Motion: ${enabled ? 'ON' : 'OFF'}`;
    btnVerticalMotion.classList.toggle('active', enabled);
    btnVerticalMotion.setAttribute('aria-pressed', String(enabled));
    btnVerticalMotion.title = enabled
      ? 'Lock vertical motion'
      : 'Unlock vertical motion (E/Space up, Q down)';
  });

  function cycleBg() {
    bgModeIndex = (bgModeIndex + 1) % bgColors.length;
    if (!arController?.active || (!arController.hasLiveCamera && !arController.xrSession)) {
      scene.background = new THREE.Color(bgColors[bgModeIndex].color);
    }
    console.log('[BG Mode]', bgColors[bgModeIndex].name);
  }
  btnBgToggle?.addEventListener('click', cycleBg);

  function setStartCameraPose() {
    setMode('orbit');
    if (activeScene === '13th-floor') {
      // Start camera from real aligned camera pose v1_0011 in model_aligned_sim3d/images.txt
      camera.position.set(0.0, 1.311, -3.0);
      orbitControls.target.set(-1.44, 1.23, -0.37);
    } else if (activeScene === 'custom-video-v3D') {
      // Original center pose for custom-video-v3D
      camera.position.set(0.25, 0.2, 0.85);
      orbitControls.target.set(0.25, -0.2, -0.4);
    } else if (Array.isArray(config.spawn?.position)) {
      const sp = config.spawn.position;
      camera.position.set(sp[0], sp[1], sp[2]);
      if (Array.isArray(config.spawn.target)) {
        const tg = config.spawn.target;
        orbitControls.target.set(tg[0], tg[1], tg[2]);
      } else {
        const yaw = config.spawn.yaw ?? 0;
        orbitControls.target.set(sp[0] - Math.sin(yaw) * 2.5, sp[1], sp[2] - Math.cos(yaw) * 2.5);
      }
    } else {
      camera.position.set(0.25, 0.2, 0.85);
      orbitControls.target.set(0.25, -0.2, -0.4);
    }
    orbitControls.update();
  }

  function frameBoundingBox() {
    setMode('orbit');
    const dropIn = root.children.find(c => c.viewer);
    const mesh = dropIn?.splatMesh;
    if (mesh) {
      mesh.computeBoundingBox();
      const box = mesh.boundingBox;
      if (box && isFinite(box.min.x)) {
        const center = new THREE.Vector3();
        box.getCenter(center);
        const size = new THREE.Vector3();
        box.getSize(size);
        const maxDim = Math.max(size.x, size.y, size.z);
        const fov = camera.fov * (Math.PI / 180);
        let dist = Math.abs(maxDim / 2 / Math.tan(fov / 2)) * 1.1;
        orbitControls.target.copy(center);
        camera.position.set(center.x, center.y + size.y * 0.35, center.z + dist);
        orbitControls.update();
        return;
      }
    }
    setStartCameraPose();
  }

  // Initialize camera to start pose looking down corridor
  setStartCameraPose();

  hudScene.textContent = `scene: ${config.name ?? config.id ?? 'scene'}`;

  btnOrbit?.addEventListener('click', () => setMode('orbit'));
  btnWalk?.addEventListener('click', () => setMode('fp'));
  renderer.domElement.addEventListener('pointerdown', (event) => {
    if (activeMode !== 'fp' || event.button !== 0) return;
    const selected = poiManager?.selectPOIAtScreenPoint(window.innerWidth / 2, window.innerHeight / 2);
    if (selected) event.preventDefault();
  });
  btnArNav?.addEventListener('click', () => {
    if (activeMode === 'ar') {
      camera.getWorldDirection(arForward);
      orbitControls.target.copy(camera.position).addScaledVector(arForward, 2);
      setMode('orbit');
      return;
    }
    setMode('ar');
  });
  document.getElementById('ar-nav-close')?.addEventListener('click', () => btnArNav?.click());
  btnReset?.addEventListener('click', frameBoundingBox);

  window.addEventListener('keydown', (e) => {
    if (e.code === 'Tab') {
      e.preventDefault();
      setMode(activeMode === 'orbit' ? 'fp' : 'orbit');
    } else if (e.code === 'KeyR') {
      if (activeMode !== 'fp') btnReset?.click();
    } else if (e.code === 'KeyB') {
      cycleBg();
    } else if (e.code === 'Enter' && activeMode === 'fp') {
      e.preventDefault();
      if (!e.repeat) navigationController?.toggleAutoWalk();
    } else if (e.code === 'KeyC' && !e.repeat) {
      fpControls?.toggleCollision();
      updateCollisionLabel();
    } else if (e.code === 'KeyH' && !e.repeat) {
      collisionBoxManager?.toggleOutlines(!collisionBoxManager.outlinesShown);
      updateCollisionLabel();
    } else if (e.code === 'KeyT' && devMode && !e.repeat) {
      e.preventDefault();
      setMode('orbit');
      collisionBoxManager?.toggleEditor(!collisionBoxManager.editorActive);
    }
  });

  fpControls.onLockChange(
    () => {
      if (activeMode === 'ar') return;
      crosshair.style.display = 'block';
      if (activeMode !== 'fp') setMode('fp');
    },
    () => {
      if (activeMode === 'ar') return;
      crosshair.style.display = 'none';
      if (activeMode !== 'orbit') setMode('orbit');
    }
  );

  renderer.setAnimationLoop(animate);
}

let fpsAccum = 0, fpsFrames = 0, fpsTimer = 0;

function animate(_time, xrFrame) {
  const dt = Math.min(clock.getDelta(), 0.1);
  if (activeMode === 'fp' && fpControls) fpControls.update(dt);
  if (activeMode === 'ar' && arController) arController.update(dt, xrFrame);
  if (activeMode === 'orbit' && orbitControls) orbitControls.update();
  if (navigationController) navigationController.update(dt);
  if (minimap) minimap.update();
  if (!arController?.shouldRenderScene || arController.shouldRenderScene()) {
    renderer.render(scene, camera);
  }
  if (poiManager) poiManager.update(dt);

  fpsAccum += dt; fpsFrames++; fpsTimer += dt;
  if (fpsTimer >= 0.5) {
    hudFps.textContent = `fps: ${Math.round(fpsFrames / fpsAccum)}`;
    const p = camera.position;
    hudCam.textContent = `cam: ${p.x.toFixed(1)}, ${p.y.toFixed(1)}, ${p.z.toFixed(1)}`;
    fpsAccum = 0; fpsFrames = 0; fpsTimer = 0;
  }
}

window.addEventListener('resize', () => {
  camera.aspect = window.innerWidth / window.innerHeight;
  camera.updateProjectionMatrix();
  renderer.setSize(window.innerWidth, window.innerHeight);
});

window.addEventListener('pagehide', () => {
  collisionBoxManager?.dispose();
});

init().catch((err) => {
  console.error('[init error]', err);
  if (hudError) {
    hudError.style.display = 'block';
    hudError.textContent = `FATAL LOAD ERROR: ${err.message}`;
  }
  if (overlay) {
    overlay.classList.remove('hidden');
    overlay.querySelector('.cta').textContent = `Failed to load scene: ${err.message}`;
  }
});
