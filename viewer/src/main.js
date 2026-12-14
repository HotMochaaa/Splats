import * as THREE from 'three';
import { FirstPersonControls } from './firstPersonControls.js';
import { loadScene } from './sceneLoader.js';
import { POIManager } from './poiManager.js';
import { Minimap } from './minimap.js';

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
console.warn = (...a) => { logErr('warn', a.map(String).join(' ')); _cwarn(...a); };

const urlParams = new URLSearchParams(window.location.search);
const activeScene = urlParams.get('scene') || 'custom-video-v3D';
const SCENE_URL = activeScene.endsWith('.json') ? `/scenes/${activeScene}` : `/scenes/${activeScene}/scene.json`;

const appEl = document.getElementById('app');
const overlay = document.getElementById('overlay');
const crosshair = document.getElementById('crosshair');
const hudScene = document.getElementById('hud-scene');
const hudRenderer = document.getElementById('hud-renderer');
const hudModel = document.getElementById('hud-model');
const hudProgress = document.getElementById('hud-progress');
const hudSplat = document.getElementById('hud-splat');
const hudCam = document.getElementById('hud-cam');
const hudFps = document.getElementById('hud-fps');
const hudError = document.getElementById('hud-error');

const renderer = new THREE.WebGLRenderer({ antialias: true, preserveDrawingBuffer: true });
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

let fpControls = null;
let orbitControls = null;
let poiManager = null;
let navigationController = null;
let minimap = null;
let activeMode = 'orbit';
let angleLimitActive = false;
let updateARGuidance = () => {};
let arStream = null;
let arOrientationHeading = null;
let arCompassOffset = 0;
let arOrientationHandler = null;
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
  scene.add(root);
  window._scene = scene;
  window._root = root;
  window._camera = camera;
  window._renderer = renderer;

  poiManager = new POIManager(scene, camera, renderer, appEl);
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
  orbitControls.maxDistance = config.id === '13th-floor' ? 45.0 : 8.0;
  window._orbitControls = orbitControls;

  navigationController = new NavigationController(scene, camera, orbitControls);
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

  const arTargetSelect = document.getElementById('ar-target-select');
  const arPanel = document.getElementById('ar-nav-panel');
  const arDirectionArrow = document.getElementById('ar-direction-arrow');
  const arDestination = document.getElementById('ar-destination');
  const arDistance = document.getElementById('ar-distance');
  const arRouteStatus = document.getElementById('ar-route-status');
  const arCameraFeed = document.getElementById('ar-camera-feed');
  const arLiveOverlay = document.getElementById('ar-live-overlay');
  const arLiveArrow = document.getElementById('ar-live-arrow');
  const arLiveName = document.getElementById('ar-live-name');
  const arLiveStatus = document.getElementById('ar-live-status');
  const arCalibrate = document.getElementById('ar-calibrate');
  const btnArNav = document.getElementById('btn-ar-nav');
  const arForward = new THREE.Vector3();
  const arRight = new THREE.Vector3();
  const arToTarget = new THREE.Vector3();

  async function requestOrientationPermission() {
    if (typeof DeviceOrientationEvent !== 'undefined'
      && typeof DeviceOrientationEvent.requestPermission === 'function') {
      try {
        const result = await DeviceOrientationEvent.requestPermission();
        if (result !== 'granted') {
          arLiveStatus.textContent = 'Orientation permission denied';
          arRouteStatus.textContent = 'Camera active · compass permission denied';
        }
      } catch (error) {
        arLiveStatus.textContent = 'Orientation permission unavailable';
        arRouteStatus.textContent = 'Camera active · compass unavailable';
      }
    }
  }

  arOrientationHandler = (event) => {
    if (Number.isFinite(event.webkitCompassHeading)) {
      arOrientationHeading = event.webkitCompassHeading;
    } else if (Number.isFinite(event.alpha)) {
      arOrientationHeading = (360 - event.alpha) % 360;
    }
  };

  async function startLiveARCamera() {
    arCameraFeed.style.display = 'block';
    arLiveOverlay.classList.add('visible');
    arLiveOverlay.setAttribute('aria-hidden', 'false');
    arLiveStatus.textContent = 'Starting phone camera…';

    if (!navigator.mediaDevices?.getUserMedia) {
      arLiveStatus.textContent = 'Camera access requires HTTPS and a supported browser';
      arRouteStatus.textContent = 'Phone camera unavailable';
      return;
    }

    try {
      await requestOrientationPermission();
      arStream = await navigator.mediaDevices.getUserMedia({
        video: {
          facingMode: { ideal: 'environment' },
          width: { ideal: 1280 },
          height: { ideal: 720 },
        },
        audio: false,
      });
      arCameraFeed.srcObject = arStream;
      await arCameraFeed.play();
      window.addEventListener('deviceorientation', arOrientationHandler, true);
      arLiveStatus.textContent = arOrientationHeading === null
        ? 'Camera live · move slowly to establish compass'
        : 'Camera live · compass active';
      arRouteStatus.textContent = arOrientationHeading === null
        ? 'Camera live · waiting for compass'
        : 'Camera live · following route';
    } catch (error) {
      arLiveStatus.textContent = `Camera unavailable: ${error.message || error}`;
      arRouteStatus.textContent = 'Camera permission is required';
    }
  }

  function stopLiveARCamera() {
    window.removeEventListener('deviceorientation', arOrientationHandler, true);
    if (arStream) {
      arStream.getTracks().forEach((track) => track.stop());
      arStream = null;
    }
    arCameraFeed.pause();
    arCameraFeed.srcObject = null;
    arCameraFeed.style.display = 'none';
    arLiveOverlay.classList.remove('visible');
    arLiveOverlay.setAttribute('aria-hidden', 'true');
  }

  arTargetSelect.replaceChildren(new Option(
    poiManager.poiData.length ? 'Choose a destination' : 'No destinations in this scene',
    '',
  ));
  arTargetSelect.disabled = poiManager.poiData.length === 0;
  for (const poi of poiManager.poiData) {
    const option = new Option(poi.label || poi.name || poi.id, poi.id);
    arTargetSelect.add(option);
  }
  updateARGuidance = () => {
    const target = poiManager.poiData.find((poi) => poi.id === poiManager.selectedPOIId);
    if (!target || !Array.isArray(target.position) || target.position.length < 3) {
      arDestination.textContent = poiManager.poiData.length
        ? 'Choose a destination'
        : 'No destinations configured';
      arDistance.textContent = '—';
      arDirectionArrow.style.transform = 'rotate(0deg)';
      arRouteStatus.textContent = poiManager.poiData.length
        ? 'Select a point of interest to begin.'
        : 'This scene has no saved points of interest.';
      return;
    }

    arDestination.textContent = target.label || target.name || 'Destination';
    const targetPosition = target.position;
    let directionX = targetPosition[0] - camera.position.x;
    let directionZ = targetPosition[2] - camera.position.z;
    const route = navigationController.activePOI?.id === target.id
      && navigationController.routePoints.length > 1;
    if (route) {
      const waypoint = navigationController.routePoints[
        Math.min(navigationController.guidanceIndex, navigationController.routePoints.length - 1)
      ];
      const waypointX = waypoint[0] - camera.position.x;
      const waypointZ = waypoint[1] - camera.position.z;
      if (Math.hypot(waypointX, waypointZ) > 0.001) {
        directionX = waypointX;
        directionZ = waypointZ;
      }
    }

    const distance = Math.hypot(targetPosition[0] - camera.position.x, targetPosition[2] - camera.position.z);
    arDistance.textContent = `${distance.toFixed(1)} units`;
    camera.getWorldDirection(arForward);
    arForward.y = 0;
    arForward.normalize();
    arRight.set(-arForward.z, 0, arForward.x);
    arToTarget.set(directionX, 0, directionZ);
    const heading = Math.atan2(arToTarget.dot(arRight), arToTarget.dot(arForward));
    const sceneHeading = (THREE.MathUtils.radToDeg(Math.atan2(directionX, directionZ)) + 360) % 360;
    let liveHeading = THREE.MathUtils.radToDeg(heading);
    if (arOrientationHeading !== null) {
      liveHeading = ((sceneHeading - arOrientationHeading + arCompassOffset + 540) % 360) - 180;
    }
    arDirectionArrow.style.transform = `rotate(${THREE.MathUtils.radToDeg(heading)}deg)`;
    arLiveArrow.style.transform = `translate(-50%, -50%) rotate(${liveHeading}deg)`;
    arLiveName.textContent = target.label || target.name || 'Destination';
    arLiveStatus.textContent = arOrientationHeading === null
      ? 'Waiting for phone compass'
      : route
        ? `${distance.toFixed(1)} units · follow the route`
        : `${distance.toFixed(1)} units · direct bearing`;
    arRouteStatus.textContent = distance < 0.6
      ? 'You are at the destination.'
      : route
        ? 'Mapped route · follow the blue floor path.'
        : 'Direct bearing only · no mapped route is available.';
  };
  arTargetSelect.addEventListener('change', () => {
    const target = poiManager.poiData.find((poi) => poi.id === arTargetSelect.value);
    if (target) {
      poiManager.selectPOI(target);
    } else {
      poiManager.selectedPOIId = null;
      navigationController.clearPath();
    }
    updateARGuidance();
  });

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
  window._fpControls = fpControls;
  scene.add(fpControls.object);

  const btn13thFloor = document.getElementById('btn-13th-floor');
  const btnV3dSuperclean = document.getElementById('btn-v3d-superclean');
  const btnModelGate3 = document.getElementById('btn-model-gate3');
  const btnOrbit = document.getElementById('btn-orbit');
  const btnWalk = document.getElementById('btn-walk');
  const btnDebugNav = document.getElementById('btn-debug-nav');
  const btnCollisionBoxes = document.getElementById('btn-collision-boxes');
  const btnAngleLimit = document.getElementById('btn-angle-limit');
  const btnBgToggle = document.getElementById('btn-bg-toggle');
  const btnPointsToggle = document.getElementById('btn-points-toggle');
  const btnReset = document.getElementById('btn-reset');

  btnModelGate3?.classList.add('active');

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

  let collisionBoxesActive = false;
  if (btnCollisionBoxes) {
    btnCollisionBoxes.disabled = !navigationController?.navData;
    if (btnCollisionBoxes.disabled) {
      btnCollisionBoxes.title = 'Collision boxes are available for scenes with a navmesh.';
    }
  }
  btnCollisionBoxes?.addEventListener('click', () => {
    const enabled = !collisionBoxesActive;
    if (!navigationController?.toggleCollisionBoxes(enabled)) return;
    collisionBoxesActive = enabled;
    btnCollisionBoxes.textContent = `🧱 Collision Boxes: ${enabled ? 'ON' : 'OFF'}`;
    btnCollisionBoxes.classList.toggle('active', enabled);
    btnCollisionBoxes.setAttribute('aria-pressed', String(enabled));
  });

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

  function setMode(mode) {
    activeMode = mode;
    const arActive = mode === 'ar';
    document.body.classList.toggle('ar-navigation-active', arActive);
    arPanel.classList.toggle('visible', arActive);
    arPanel.setAttribute('aria-hidden', String(!arActive));
    btnArNav?.classList.toggle('active', arActive);
    btnArNav?.setAttribute('aria-pressed', String(arActive));
    if (mode === 'orbit') {
      document.exitPointerLock?.();
      stopLiveARCamera();
      orbitControls.enabled = true;
      btnOrbit?.classList.add('active');
      btnWalk?.classList.remove('active');
      overlay?.classList.add('hidden');
      crosshair.style.display = 'none';
      hudScene.textContent = `scene: ${config.name ?? config.id ?? 'scene'} [Orbit: Drag to Rotate, Wheel to Zoom]`;
    } else if (arActive) {
      document.exitPointerLock?.();
      orbitControls.enabled = false;
      btnWalk?.classList.remove('active');
      btnOrbit?.classList.remove('active');
      overlay?.classList.add('hidden');
      crosshair.style.display = 'none';
      arTargetSelect.value = poiManager.selectedPOIId || '';
      hudScene.textContent = `scene: ${config.name ?? config.id ?? 'scene'} [AR Navigation]`;
      startLiveARCamera();
      updateARGuidance();
    } else {
      stopLiveARCamera();
      orbitControls.enabled = false;
      btnWalk?.classList.add('active');
      btnOrbit?.classList.remove('active');
      fpControls.lock();
      hudScene.textContent = `scene: ${config.name ?? config.id ?? 'scene'} [Walk: WASD to Move, ESC to Orbit]`;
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

  function cycleBg() {
    bgModeIndex = (bgModeIndex + 1) % bgColors.length;
    scene.background = new THREE.Color(bgColors[bgModeIndex].color);
    console.log('[BG Mode]', bgColors[bgModeIndex].name);
  }
  btnBgToggle?.addEventListener('click', cycleBg);

  function setStartCameraPose() {
    setMode('orbit');
    if (activeScene === '13th-floor') {
      // Start camera from real aligned camera pose v1_0011 in model_aligned_sim3d/images.txt
      camera.position.set(0.0, 1.311, -3.0);
      orbitControls.target.set(-1.44, 1.23, -0.37);
    } else {
      // Original center pose for custom-video-v3D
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
  btnArNav?.addEventListener('click', () => {
    if (activeMode === 'ar') {
      camera.getWorldDirection(arForward);
      orbitControls.target.copy(camera.position).addScaledVector(arForward, 2);
      setMode('orbit');
      return;
    }
    if (activeMode === 'orbit') fpControls.reset();
    setMode('ar');
  });
  document.getElementById('ar-nav-close')?.addEventListener('click', () => btnArNav?.click());
  arCalibrate?.addEventListener('click', () => {
    fpControls.reset();
    camera.getWorldDirection(arForward);
    arForward.y = 0;
    arForward.normalize();
    const sceneForwardHeading = (THREE.MathUtils.radToDeg(Math.atan2(arForward.x, arForward.z)) + 360) % 360;
    if (arOrientationHeading !== null) {
      arCompassOffset = (arOrientationHeading - sceneForwardHeading + 360) % 360;
      arLiveStatus.textContent = 'Aligned at scene start · compass and route active';
      arRouteStatus.textContent = 'Start position aligned · route active';
    } else {
      arLiveStatus.textContent = 'Move phone until compass becomes available';
      arRouteStatus.textContent = 'Waiting for phone compass';
    }
    updateARGuidance();
  });
  btnReset?.addEventListener('click', frameBoundingBox);

  let arLookPointerId = null;
  let arLookX = 0;
  let arLookY = 0;
  renderer.domElement.addEventListener('pointerdown', (event) => {
    if (activeMode !== 'ar') return;
    arLookPointerId = event.pointerId;
    arLookX = event.clientX;
    arLookY = event.clientY;
    renderer.domElement.setPointerCapture?.(event.pointerId);
  });
  renderer.domElement.addEventListener('pointermove', (event) => {
    if (activeMode !== 'ar' || event.pointerId !== arLookPointerId) return;
    const deltaX = event.clientX - arLookX;
    const deltaY = event.clientY - arLookY;
    arLookX = event.clientX;
    arLookY = event.clientY;
    camera.rotation.order = 'YXZ';
    camera.rotation.y -= deltaX * 0.004;
    camera.rotation.x = THREE.MathUtils.clamp(camera.rotation.x - deltaY * 0.004, -Math.PI / 2 + 0.05, Math.PI / 2 - 0.05);
    event.preventDefault();
  });
  const stopARLook = (event) => {
    if (event.pointerId === arLookPointerId) arLookPointerId = null;
  };
  renderer.domElement.addEventListener('pointerup', stopARLook);
  renderer.domElement.addEventListener('pointercancel', stopARLook);
  document.querySelectorAll('#ar-controls [data-move]').forEach((button) => {
    const key = button.getAttribute('data-move');
    const stopMoving = () => { fpControls.keys[key] = false; };
    button.addEventListener('pointerdown', (event) => {
      event.preventDefault();
      fpControls.keys[key] = true;
      button.setPointerCapture?.(event.pointerId);
    });
    button.addEventListener('pointerup', stopMoving);
    button.addEventListener('pointercancel', stopMoving);
    button.addEventListener('lostpointercapture', stopMoving);
  });

  window.addEventListener('keydown', (e) => {
    if (e.code === 'Tab') {
      e.preventDefault();
      setMode(activeMode === 'orbit' ? 'fp' : 'orbit');
    } else if (e.code === 'KeyR') {
      btnReset?.click();
    } else if (e.code === 'KeyB') {
      cycleBg();
    }
  });

  fpControls.onLockChange(
    () => {
      if (activeMode === 'ar') return;
      crosshair.style.display = 'block';
      setMode('fp');
    },
    () => {
      if (activeMode === 'ar') return;
      crosshair.style.display = 'none';
      setMode('orbit');
    }
  );

  animate();
}

let fpsAccum = 0, fpsFrames = 0, fpsTimer = 0;

function animate() {
  requestAnimationFrame(animate);
  const dt = Math.min(clock.getDelta(), 0.1);
  if ((activeMode === 'fp' || activeMode === 'ar') && fpControls) fpControls.update(dt);
  if (activeMode === 'orbit' && orbitControls) orbitControls.update();
  if (poiManager) poiManager.update();
  if (navigationController) navigationController.update(dt);
  if (activeMode === 'ar') updateARGuidance();
  if (minimap) minimap.update();
  renderer.render(scene, camera);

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
