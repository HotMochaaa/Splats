import * as THREE from 'three';

const ZEE = new THREE.Vector3(0, 0, 1);
const UP = new THREE.Vector3(0, 1, 0);
const CAM_BACK_OFFSET = new THREE.Quaternion(-Math.SQRT1_2, 0, 0, Math.SQRT1_2); // -PI/2 around X

const VIO_W = 48;
const VIO_H = 36;
const VIO_PATCH_HALF = 2; // 5x5 patch
const VIO_SEARCH = 3;

function normalizeAngleRad(angle) {
  return Math.atan2(Math.sin(angle), Math.cos(angle));
}

function yawFromDirection(x, z) {
  return Math.atan2(-x, -z);
}

function median(values) {
  if (!values.length) return 0;
  const sorted = values.slice().sort((a, b) => a - b);
  const mid = sorted.length >> 1;
  return sorted.length % 2 ? sorted[mid] : (sorted[mid - 1] + sorted[mid]) * 0.5;
}

/**
 * Lightweight gyro-compensated optical flow tracker for 3D camera translation
 * estimation on live <video> feeds when WebXR 6DoF is unavailable (e.g. iOS Safari).
 */
class VisualFlowTracker {
  constructor() {
    this.canvas = document.createElement('canvas');
    this.canvas.width = VIO_W;
    this.canvas.height = VIO_H;
    this.ctx = this.canvas.getContext('2d', { willReadFrequently: true });
    this.prevLuma = null;
    this.currLuma = new Uint8Array(VIO_W * VIO_H);
    this.prevQuat = new THREE.Quaternion();
    this.hasPrevQuat = false;
    this.lastSampleMs = 0;

    this._invPrevQuat = new THREE.Quaternion();
    this._deltaQuat = new THREE.Quaternion();
    this._deltaEuler = new THREE.Euler(0, 0, 0, 'YXZ');

    // 3x3 patch centers around the middle of the frame
    this.patches = [];
    for (let gy = -1; gy <= 1; gy++) {
      for (let gx = -1; gx <= 1; gx++) {
        this.patches.push({
          cx: Math.round(VIO_W / 2 + gx * 10),
          cy: Math.round(VIO_H / 2 + gy * 8),
          ox: gx * 10,
          oy: gy * 8,
        });
      }
    }
    this._resXs = [];
    this._resYs = [];
    this._divs = [];
  }

  reset() {
    this.prevLuma = null;
    this.hasPrevQuat = false;
    this.lastSampleMs = 0;
  }

  /**
   * Returns camera-local displacement { right, up, forward } in meters, or null.
   */
  update(video, cameraQuat, fovDeg, nowMs) {
    if (!this.ctx || !video || video.readyState < 2 || !video.videoWidth) return null;
    if (nowMs - this.lastSampleMs < 80) return null; // ~12.5Hz for minimal main-thread cost
    this.lastSampleMs = nowMs;

    this.ctx.drawImage(video, 0, 0, VIO_W, VIO_H);
    const rgba = this.ctx.getImageData(0, 0, VIO_W, VIO_H).data;
    for (let i = 0, p = 0; i < this.currLuma.length; i++, p += 4) {
      this.currLuma[i] = (rgba[p] * 77 + rgba[p + 1] * 150 + rgba[p + 2] * 29) >> 8;
    }

    if (!this.prevLuma || !this.hasPrevQuat) {
      this.prevLuma = new Uint8Array(this.currLuma);
      this.prevQuat.copy(cameraQuat);
      this.hasPrevQuat = true;
      return null;
    }

    // Expected pixel shift caused purely by camera rotation
    this._invPrevQuat.copy(this.prevQuat).invert();
    this._deltaQuat.multiplyQuaternions(this._invPrevQuat, cameraQuat);
    this._deltaEuler.setFromQuaternion(this._deltaQuat, 'YXZ');
    const dPitch = this._deltaEuler.x; // + = tilted up -> features move down (+y)
    const dYaw = this._deltaEuler.y;   // + = turned left -> features move right (+x)

    const fovRad = THREE.MathUtils.degToRad(fovDeg || 70);
    const focalPx = (VIO_H * 0.5) / Math.tan(fovRad * 0.5);
    const rotShiftX = Math.round(dYaw * focalPx);
    const rotShiftY = Math.round(dPitch * focalPx);

    // Skip visual flow during very fast whip-pans to avoid motion blur false positives
    if (Math.abs(dYaw) > 0.25 || Math.abs(dPitch) > 0.25) {
      this.prevLuma.set(this.currLuma);
      this.prevQuat.copy(cameraQuat);
      return null;
    }

    const resXs = this._resXs;
    const resYs = this._resYs;
    const divs = this._divs;
    resXs.length = 0;
    resYs.length = 0;
    divs.length = 0;
    const margin = VIO_PATCH_HALF + VIO_SEARCH + 2;

    for (const patch of this.patches) {
      const { cx, cy, ox, oy } = patch;
      // Check patch texture variance
      let sum = 0;
      let sumSq = 0;
      const count = (VIO_PATCH_HALF * 2 + 1) ** 2;
      for (let py = -VIO_PATCH_HALF; py <= VIO_PATCH_HALF; py++) {
        const row = (cy + py) * VIO_W;
        for (let px = -VIO_PATCH_HALF; px <= VIO_PATCH_HALF; px++) {
          const val = this.prevLuma[row + cx + px];
          sum += val;
          sumSq += val * val;
        }
      }
      const mean = sum / count;
      const variance = sumSq / count - mean * mean;
      if (variance < 65) continue; // Skip flat/textureless regions

      const searchCenterX = THREE.MathUtils.clamp(cx + rotShiftX, margin, VIO_W - margin - 1);
      const searchCenterY = THREE.MathUtils.clamp(cy + rotShiftY, margin, VIO_H - margin - 1);

      let bestSad = Infinity;
      let bestDx = 0;
      let bestDy = 0;
      for (let sy = -VIO_SEARCH; sy <= VIO_SEARCH; sy++) {
        for (let sx = -VIO_SEARCH; sx <= VIO_SEARCH; sx++) {
          let sad = 0;
          const tx = searchCenterX + sx;
          const ty = searchCenterY + sy;
          for (let py = -VIO_PATCH_HALF; py <= VIO_PATCH_HALF; py++) {
            const pRow = (cy + py) * VIO_W;
            const cRow = (ty + py) * VIO_W;
            for (let px = -VIO_PATCH_HALF; px <= VIO_PATCH_HALF; px++) {
              sad += Math.abs(this.prevLuma[pRow + cx + px] - this.currLuma[cRow + tx + px]);
            }
          }
          if (sad < bestSad) {
            bestSad = sad;
            bestDx = tx - cx;
            bestDy = ty - cy;
          }
        }
      }

      // Accept patch only if match quality is decent
      if (bestSad / count > 24) continue;

      const resX = bestDx - dYaw * focalPx;
      const resY = bestDy - dPitch * focalPx;
      resXs.push(resX);
      resYs.push(resY);

      const r2 = ox * ox + oy * oy;
      if (r2 > 20) {
        divs.push((resX * ox + resY * oy) / r2);
      }
    }

    this.prevLuma.set(this.currLuma);
    this.prevQuat.copy(cameraQuat);

    if (resXs.length < 4) return null;

    const medX = median(resXs);
    const medY = median(resYs);
    const medDiv = divs.length >= 3 ? median(divs) : 0;

    // Deadzone against sensor noise; scale pixels -> approximate metric motion
    const right = Math.abs(medX) > 0.45 ? THREE.MathUtils.clamp(-medX * 0.018, -0.14, 0.14) : 0;
    const up = Math.abs(medY) > 0.45 ? THREE.MathUtils.clamp(medY * 0.014, -0.08, 0.08) : 0;
    const forward = Math.abs(medDiv) > 0.016 ? THREE.MathUtils.clamp(medDiv * 1.15, -0.16, 0.16) : 0;

    if (right === 0 && up === 0 && forward === 0) return null;
    return { right, up, forward };
  }
}

export class ARNavigationController {
  constructor(options) {
    this.scene = options.scene;
    this.worldGroup = options.worldGroup || options.scene;
    this.camera = options.camera;
    this.renderer = options.renderer;
    this.root = options.root;
    this.fpControls = options.fpControls;
    this.poiManager = options.poiManager;
    this.navigationController = options.navigationController;
    this.config = options.config || {};
    this.getDefaultBgColor = options.getDefaultBgColor || (() => new THREE.Color(0x1c2026));
    this.dom = options.dom;

    this.active = false;
    this.stream = null;
    this.hasLiveCamera = false;
    this.showTwinOverlay = false;

    // Sensor permission & 3D Device Orientation state
    this.sensorPermissionState = window.isSecureContext ? 'unknown' : 'insecure';
    this.hasDeviceOrientation = false;
    this.lastRelOrientationMs = 0;
    this.yawOffsetRad = 0;
    this.pendingAutoAlignYaw = null;
    this.screenOrientationRad = 0;
    this._rawYaw = 0;
    this._euler = new THREE.Euler();
    this._rawQuat = new THREE.Quaternion();
    this._targetQuat = new THREE.Quaternion();
    this._offsetQuat = new THREE.Quaternion();
    this._screenQuat = new THREE.Quaternion();
    this._tmpVec = new THREE.Vector3();

    // IMU Linear Acceleration + Step Detection + Visual Flow fusion
    this.hasMotionSensor = false;
    this._gravityEma = 9.81;
    this._stepArmed = false;
    this._lastStepMs = 0;
    this._stepCount = 0;
    this._pendingStepDistance = 0;
    this.stepLength = 0.65;
    this.isHoldingWalk = false;
    this._linearVel = new THREE.Vector3();
    this._lastMotionMs = 0;
    this._stillMs = 0;
    this._accelLocal = new THREE.Vector3();
    this._accelWorld = new THREE.Vector3();
    this._vioVel = new THREE.Vector3();
    this.visualFlow = new VisualFlowTracker();
    this._hudCache = Object.create(null);

    // Pointer drag look / yaw fine-tune state
    this._dragPointerId = null;
    this._dragX = 0;
    this._dragY = 0;

    // WebXR 6DoF state (transforms worldGroup around the real-world XR camera)
    this.xrSession = null;
    this.xrSupported = false;
    this._xrAnchorReady = false;
    this._xrBasePos = new THREE.Vector3();
    this._xrBaseYaw = 0;
    this._sceneAnchorPos = new THREE.Vector3();
    this._sceneAnchorYaw = 0;
    this._xrCamPos = new THREE.Vector3();
    this._xrCamQuat = new THREE.Quaternion();
    this._rotatedAnchor = new THREE.Vector3();
    this._localCamPos = new THREE.Vector3();
    this._localCamForward = new THREE.Vector3();
    this._invWorldQuat = new THREE.Quaternion();

    // Scratch vectors for guidance & movement
    this._forward = new THREE.Vector3();
    this._right = new THREE.Vector3();
    this._toTarget = new THREE.Vector3();
    this._wish = new THREE.Vector3();

    this._onOrientation = (e) => this._handleOrientation(e, false);
    this._onOrientationAbsolute = (e) => this._handleOrientation(e, true);
    this._onDeviceMotion = (e) => this._handleDeviceMotion(e);
    this._onScreenOrientationChange = () => this._updateScreenOrientation();

    this._initUI();
    this._checkWebXRSupport();
    this.navigationController?.setCameraPoseProvider(() => this.getSceneCameraPose());
  }

  _initUI() {
    const {
      targetSelect,
      startSelect,
      calibrateBtn,
      twinToggleBtn,
      walkHoldBtn,
      webxrBtn,
      enableSensorsBtn,
    } = this.dom;

    if (targetSelect) {
      targetSelect.replaceChildren(new Option(
        this.poiManager.poiData.length ? 'Choose a destination' : 'No destinations in this scene',
        '',
      ));
      targetSelect.disabled = this.poiManager.poiData.length === 0;
      for (const poi of this.poiManager.poiData) {
        targetSelect.add(new Option(poi.label || poi.name || poi.id, poi.id));
      }
      targetSelect.addEventListener('change', () => {
        const target = this.poiManager.poiData.find((poi) => poi.id === targetSelect.value);
        if (target) {
          this.poiManager.selectPOI(target);
        } else {
          this.poiManager.selectedPOIId = null;
          this.navigationController.clearPath();
        }
        this.updateGuidance();
      });
    }

    if (startSelect) {
      startSelect.replaceChildren(new Option('📍 Scene Start', '__start__'));
      for (const poi of this.poiManager.poiData) {
        startSelect.add(new Option(`Near: ${poi.label || poi.name || poi.id}`, poi.id));
      }
      startSelect.addEventListener('change', () => {
        this.alignAtLocation(startSelect.value);
      });
    }

    this.poiManager.setOnSelect((item) => {
      if (targetSelect && item?.id) {
        targetSelect.value = item.id;
      }
      this.updateGuidance();
    });

    calibrateBtn?.addEventListener('click', () => {
      this._requestSensorPermissions();
      this.alignAtLocation(startSelect?.value || '__start__');
    });

    enableSensorsBtn?.addEventListener('click', async () => {
      await this._requestSensorPermissions(true);
      this._updateSensorPromptUI();
    });

    twinToggleBtn?.addEventListener('click', () => {
      this.showTwinOverlay = !this.showTwinOverlay;
      this._syncCanvasVisualMode();
      this._updateTwinToggleUI();
    });

    if (walkHoldBtn) {
      const stopHold = () => { this.isHoldingWalk = false; };
      walkHoldBtn.addEventListener('pointerdown', (e) => {
        e.preventDefault();
        this.isHoldingWalk = true;
        walkHoldBtn.setPointerCapture?.(e.pointerId);
      });
      walkHoldBtn.addEventListener('pointerup', stopHold);
      walkHoldBtn.addEventListener('pointercancel', stopHold);
      walkHoldBtn.addEventListener('lostpointercapture', stopHold);
    }

    webxrBtn?.addEventListener('click', () => {
      if (this.xrSession) {
        this.xrSession.end().catch(() => {});
      } else {
        this.startWebXRSession();
      }
    });

    this._bindPointerLook();
  }

  _bindPointerLook() {
    const surface = this.renderer.domElement;
    surface.addEventListener('pointerdown', (event) => {
      if (!this.active || this.xrSession) return;
      this._dragPointerId = event.pointerId;
      this._dragX = event.clientX;
      this._dragY = event.clientY;
      surface.setPointerCapture?.(event.pointerId);
    });

    surface.addEventListener('pointermove', (event) => {
      if (!this.active || this.xrSession || event.pointerId !== this._dragPointerId) return;
      const deltaX = event.clientX - this._dragX;
      const deltaY = event.clientY - this._dragY;
      this._dragX = event.clientX;
      this._dragY = event.clientY;

      if (this.hasDeviceOrientation) {
        this.yawOffsetRad = normalizeAngleRad(this.yawOffsetRad - deltaX * 0.004);
      } else {
        this.camera.rotation.order = 'YXZ';
        this.camera.rotation.y -= deltaX * 0.004;
        this.camera.rotation.x = THREE.MathUtils.clamp(
          this.camera.rotation.x - deltaY * 0.004,
          -Math.PI / 2 + 0.05,
          Math.PI / 2 - 0.05,
        );
      }
      event.preventDefault();
    });

    const stopLook = (event) => {
      if (event.pointerId === this._dragPointerId) {
        this._dragPointerId = null;
      }
    };
    surface.addEventListener('pointerup', stopLook);
    surface.addEventListener('pointercancel', stopLook);
  }

  async _checkWebXRSupport() {
    if (!navigator.xr?.isSessionSupported) return;
    try {
      this.xrSupported = await navigator.xr.isSessionSupported('immersive-ar');
      if (this.dom.webxrBtn) {
        this.dom.webxrBtn.hidden = !this.xrSupported;
      }
    } catch {
      this.xrSupported = false;
    }
  }

  _updateScreenOrientation() {
    const angleDeg = window.screen?.orientation?.angle ?? window.orientation ?? 0;
    this.screenOrientationRad = THREE.MathUtils.degToRad(Number(angleDeg) || 0);
  }

  _getStartPoseForLocation(locationId) {
    const eyeHeight = this.fpControls?.eyeHeight ?? this.config.player?.eyeHeight ?? 1.3;
    if (!locationId || locationId === '__start__') {
      const spawn = this.config.spawn || this.fpControls?.spawn || { position: [0, eyeHeight, 0], yaw: 0 };
      const pos = new THREE.Vector3(
        spawn.position?.[0] ?? 0,
        spawn.position?.[1] ?? eyeHeight,
        spawn.position?.[2] ?? 0,
      );
      let yaw = spawn.yaw ?? 0;
      if (Array.isArray(spawn.target) && spawn.target.length >= 3) {
        const dx = spawn.target[0] - pos.x;
        const dz = spawn.target[2] - pos.z;
        if (Math.hypot(dx, dz) > 0.01) {
          yaw = yawFromDirection(dx, dz);
        }
      }
      return { position: pos, yaw };
    }

    const poi = this.poiManager.poiData.find((p) => p.id === locationId);
    if (!poi || !Array.isArray(poi.position)) {
      return this._getStartPoseForLocation('__start__');
    }

    const pos = new THREE.Vector3(poi.position[0], eyeHeight, poi.position[2]);
    let yaw = 0;
    const dest = this.poiManager.poiData.find((p) => p.id === this.poiManager.selectedPOIId);
    if (dest && dest.id !== poi.id && Array.isArray(dest.position)) {
      const dx = dest.position[0] - pos.x;
      const dz = dest.position[2] - pos.z;
      if (Math.hypot(dx, dz) > 0.01) {
        yaw = yawFromDirection(dx, dz);
      }
    }
    return { position: pos, yaw };
  }

  alignAtLocation(locationId = '__start__') {
    const { position, yaw } = this._getStartPoseForLocation(locationId);
    this._pendingStepDistance = 0;
    this._linearVel.set(0, 0, 0);
    this._vioVel.set(0, 0, 0);
    this.visualFlow.reset();

    if (!this.xrSession) {
      this.camera.position.copy(position);
    }

    let alignYaw = yaw;
    const selected = this.poiManager.poiData.find((p) => p.id === this.poiManager.selectedPOIId);
    if (selected) {
      this.navigationController.navigateToPOI(selected);
      const state = this.navigationController.getGuidanceState();
      if (state.routeDirection) {
        alignYaw = yawFromDirection(state.routeDirection.x, state.routeDirection.z);
      }
    }

    if (this.xrSession) {
      this._xrAnchorReady = false;
      this._sceneAnchorPos.copy(position);
      this._sceneAnchorYaw = alignYaw;
    } else if (this.hasDeviceOrientation) {
      this.yawOffsetRad = normalizeAngleRad(alignYaw - this._rawYaw);
      this.pendingAutoAlignYaw = null;
      this._applyIMUQuaternion(1);
    } else {
      this.pendingAutoAlignYaw = alignYaw;
      this.camera.rotation.set(0, alignYaw, 0, 'YXZ');
    }

    this.updateGuidance();
  }

  async _requestSensorPermissions(explicitTap = false) {
    if (!window.isSecureContext) {
      this.sensorPermissionState = 'insecure';
      return;
    }
    const needsOrientPerm = typeof DeviceOrientationEvent !== 'undefined'
      && typeof DeviceOrientationEvent.requestPermission === 'function';
    const needsMotionPerm = typeof DeviceMotionEvent !== 'undefined'
      && typeof DeviceMotionEvent.requestPermission === 'function';

    if (!needsOrientPerm && !needsMotionPerm) {
      this.sensorPermissionState = 'granted';
      return;
    }

    try {
      if (needsOrientPerm) {
        const res = await DeviceOrientationEvent.requestPermission();
        this.sensorPermissionState = res === 'granted' ? 'granted' : 'denied';
      }
      if (needsMotionPerm && this.sensorPermissionState !== 'denied') {
        await DeviceMotionEvent.requestPermission().catch(() => 'denied');
      }
      if (this.sensorPermissionState === 'granted') {
        this._attachSensorListeners();
      }
    } catch {
      if (explicitTap || this.sensorPermissionState === 'unknown') {
        this.sensorPermissionState = 'prompt';
      }
    }
  }

  _attachSensorListeners() {
    window.removeEventListener('deviceorientationabsolute', this._onOrientationAbsolute, true);
    window.removeEventListener('deviceorientation', this._onOrientation, true);
    window.removeEventListener('devicemotion', this._onDeviceMotion, true);

    if ('ondeviceorientationabsolute' in window) {
      window.addEventListener('deviceorientationabsolute', this._onOrientationAbsolute, true);
    }
    window.addEventListener('deviceorientation', this._onOrientation, true);
    window.addEventListener('devicemotion', this._onDeviceMotion, true);
  }

  _updateSensorPromptUI() {
    const btn = this.dom.enableSensorsBtn;
    if (!btn) return;
    if (this.xrSession || this.hasDeviceOrientation) {
      btn.hidden = true;
      return;
    }
    const needsPrompt = this.sensorPermissionState === 'prompt'
      || this.sensorPermissionState === 'denied'
      || (typeof DeviceOrientationEvent !== 'undefined'
        && typeof DeviceOrientationEvent.requestPermission === 'function');
    btn.hidden = !needsPrompt;
  }

  async start(fromOrbitMode = false) {
    this.active = true;
    this._prevLimitLookUp = this.fpControls ? this.fpControls.limitLookUp : true;
    if (this.fpControls) this.fpControls.limitLookUp = false;

    this.hasDeviceOrientation = false;
    this.lastRelOrientationMs = 0;
    this.hasMotionSensor = false;
    this._stepCount = 0;
    this._pendingStepDistance = 0;
    this._linearVel.set(0, 0, 0);
    this._vioVel.set(0, 0, 0);
    this._hudCache = Object.create(null);
    this.visualFlow.reset();
    this._updateScreenOrientation();

    const startLocationId = this.dom.startSelect?.value || '__start__';
    if (fromOrbitMode) {
      const { position, yaw } = this._getStartPoseForLocation(startLocationId);
      this.camera.position.copy(position);
      this.camera.rotation.set(0, yaw, 0, 'YXZ');
      this.pendingAutoAlignYaw = yaw;
    } else {
      this.camera.getWorldDirection(this._forward);
      this.pendingAutoAlignYaw = yawFromDirection(this._forward.x, this._forward.z);
    }

    this.poiManager.setARMode(true);
    this.navigationController.setARMode(true);
    if (this.dom.targetSelect) {
      this.dom.targetSelect.value = this.poiManager.selectedPOIId || '';
    }
    if (this.poiManager.selectedPOIId) {
      const selected = this.poiManager.poiData.find((p) => p.id === this.poiManager.selectedPOIId);
      if (selected) this.navigationController.navigateToPOI(selected);
    }

    this.dom.liveOverlay?.classList.add('visible');
    this.dom.liveOverlay?.setAttribute('aria-hidden', 'false');
    if (this.dom.liveStatus) {
      this.dom.liveStatus.textContent = 'Starting AR camera & 3D sensors…';
    }

    // Request iOS permissions synchronously on the click gesture before any await
    const permPromise = this._requestSensorPermissions(false);

    // If Android Chrome WebXR immersive-ar is supported, launch true 6DoF SLAM directly
    if (this.xrSupported && window.isSecureContext) {
      const xrStarted = await this.startWebXRSession();
      if (xrStarted) {
        this._updateSensorPromptUI();
        this.updateGuidance();
        return;
      }
    }

    await permPromise;
    this._attachSensorListeners();
    window.addEventListener('orientationchange', this._onScreenOrientationChange);
    window.screen?.orientation?.addEventListener?.('change', this._onScreenOrientationChange);

    await this._startCameraFeed();
    this._syncCanvasVisualMode();
    this._updateTwinToggleUI();
    this._updateSensorPromptUI();
    this.updateGuidance();
  }

  async _startCameraFeed() {
    const { cameraFeed, liveStatus, routeStatus } = this.dom;
    if (!navigator.mediaDevices?.getUserMedia) {
      this.hasLiveCamera = false;
      if (cameraFeed) cameraFeed.style.display = 'none';
      if (liveStatus) {
        liveStatus.textContent = window.isSecureContext
          ? '3D AR preview (camera unavailable)'
          : 'HTTPS required for live phone camera & motion sensors';
      }
      if (routeStatus) routeStatus.textContent = 'Drag to look · WASD / Hold Walk to move';
      return;
    }

    try {
      this.stream = await navigator.mediaDevices.getUserMedia({
        video: {
          facingMode: { ideal: 'environment' },
          width: { ideal: 640 },
          height: { ideal: 360 },
          frameRate: { ideal: 30, max: 30 },
        },
        audio: false,
      });
      if (!this.active) {
        this.stream.getTracks().forEach((t) => t.stop());
        this.stream = null;
        return;
      }
      cameraFeed.srcObject = this.stream;
      cameraFeed.style.display = 'block';
      await cameraFeed.play();
      this.hasLiveCamera = true;
      if (liveStatus) {
        liveStatus.textContent = this.hasDeviceOrientation
          ? 'Camera + 3D spatial tracking active'
          : 'Camera live · move phone or tap Align View';
      }
    } catch (error) {
      this.hasLiveCamera = false;
      if (cameraFeed) cameraFeed.style.display = 'none';
      if (liveStatus) liveStatus.textContent = `3D AR preview (${error?.message || 'camera blocked'})`;
    }
  }

  stop() {
    this.active = false;
    this.isHoldingWalk = false;
    this._pendingStepDistance = 0;
    this._linearVel.set(0, 0, 0);
    this._vioVel.set(0, 0, 0);
    this.visualFlow.reset();

    if (this.xrSession) {
      this.xrSession.end().catch(() => {});
      this.xrSession = null;
    }

    this.worldGroup.position.set(0, 0, 0);
    this.worldGroup.quaternion.identity();

    window.removeEventListener('deviceorientationabsolute', this._onOrientationAbsolute, true);
    window.removeEventListener('deviceorientation', this._onOrientation, true);
    window.removeEventListener('devicemotion', this._onDeviceMotion, true);
    window.removeEventListener('orientationchange', this._onScreenOrientationChange);
    window.screen?.orientation?.removeEventListener?.('change', this._onScreenOrientationChange);

    if (this.stream) {
      this.stream.getTracks().forEach((track) => track.stop());
      this.stream = null;
    }
    this.hasLiveCamera = false;

    if (this.dom.cameraFeed) {
      this.dom.cameraFeed.pause();
      this.dom.cameraFeed.srcObject = null;
      this.dom.cameraFeed.style.display = 'none';
    }
    this.dom.liveOverlay?.classList.remove('visible');
    this.dom.liveOverlay?.setAttribute('aria-hidden', 'true');
    if (this.dom.enableSensorsBtn) this.dom.enableSensorsBtn.hidden = true;

    this.poiManager.setARMode(false);
    this.navigationController.setARMode(false);
    if (this.fpControls && this._prevLimitLookUp !== undefined) {
      this.fpControls.limitLookUp = this._prevLimitLookUp;
    }

    if (this.root) this.root.visible = true;
    this.scene.background = this.getDefaultBgColor();
    this.renderer.setClearColor(0x000000, 1);
    this.renderer.setPixelRatio(Math.min(window.devicePixelRatio, 2));
    this.renderer.xr.enabled = false;
  }

  _syncCanvasVisualMode() {
    if (!this.active) return;
    if (this.hasLiveCamera || this.xrSession) {
      this.scene.background = null;
      this.renderer.setClearColor(0x000000, 0);
      this.renderer.setPixelRatio(this.xrSession
        ? Math.min(window.devicePixelRatio, 2)
        : this.showTwinOverlay ? Math.min(window.devicePixelRatio, 1.25) : 1);
      if (this.root) this.root.visible = this.showTwinOverlay;
      if (!this.showTwinOverlay && !this.xrSession) {
        this.renderer.clear(true, true, true);
      }
    } else {
      this.scene.background = this.getDefaultBgColor();
      this.renderer.setClearColor(0x000000, 1);
      this.renderer.setPixelRatio(Math.min(window.devicePixelRatio, 2));
      if (this.root) this.root.visible = true;
    }
  }

  shouldRenderScene() {
    return !this.hasLiveCamera || this.showTwinOverlay || Boolean(this.xrSession);
  }

  _updateTwinToggleUI() {
    const btn = this.dom.twinToggleBtn;
    if (!btn) return;
    btn.style.display = this.hasLiveCamera || this.xrSession ? 'inline-flex' : 'none';
    btn.classList.toggle('active', this.showTwinOverlay);
    btn.textContent = this.showTwinOverlay ? '👁 3D Twin: ON' : '👁 3D Twin: OFF';
  }

  _handleOrientation(event, isAbsoluteEvent) {
    if (!this.active || this.xrSession) return;
    if (!Number.isFinite(event.alpha) || !Number.isFinite(event.beta) || !Number.isFinite(event.gamma)) {
      return;
    }

    const now = performance.now();
    if (isAbsoluteEvent) {
      // Prefer smooth 60Hz deviceorientation stream whenever it is actively arriving
      if (now - this.lastRelOrientationMs < 250) return;
    } else {
      this.lastRelOrientationMs = now;
    }

    const alphaRad = THREE.MathUtils.degToRad(event.alpha);
    const betaRad = THREE.MathUtils.degToRad(event.beta);
    const gammaRad = THREE.MathUtils.degToRad(event.gamma);

    this._euler.set(betaRad, alphaRad, -gammaRad, 'YXZ');
    this._rawQuat.setFromEuler(this._euler);
    this._rawQuat.multiply(CAM_BACK_OFFSET);
    this._screenQuat.setFromAxisAngle(ZEE, -this.screenOrientationRad);
    this._rawQuat.multiply(this._screenQuat);

    this._tmpVec.set(0, 0, -1).applyQuaternion(this._rawQuat);
    this._rawYaw = yawFromDirection(this._tmpVec.x, this._tmpVec.z);

    if (!this.hasDeviceOrientation) {
      this.hasDeviceOrientation = true;
      this.sensorPermissionState = 'granted';
      this._updateSensorPromptUI();
      if (this.pendingAutoAlignYaw !== null) {
        this.yawOffsetRad = normalizeAngleRad(this.pendingAutoAlignYaw - this._rawYaw);
        this.pendingAutoAlignYaw = null;
      }
      this._applyIMUQuaternion(1);
    }
  }

  _applyIMUQuaternion(alpha) {
    this._offsetQuat.setFromAxisAngle(UP, this.yawOffsetRad);
    this._targetQuat.multiplyQuaternions(this._offsetQuat, this._rawQuat);
    if (alpha >= 1) {
      this.camera.quaternion.copy(this._targetQuat);
    } else {
      this.camera.quaternion.slerp(this._targetQuat, alpha);
    }
  }

  _applyIMUQuaternionAdaptive(dt) {
    this._offsetQuat.setFromAxisAngle(UP, this.yawOffsetRad);
    this._targetQuat.multiplyQuaternions(this._offsetQuat, this._rawQuat);
    const dot = Math.min(1, Math.abs(this.camera.quaternion.dot(this._targetQuat)));
    const angleDelta = 2 * Math.acos(dot);
    // Low cutoff when hand is steady (kills tremor); fast cutoff when turning
    const cutoffHz = angleDelta > 0.08 ? 28 : angleDelta > 0.02 ? 16 : 9;
    const slerpFactor = 1 - Math.exp(-cutoffHz * dt);
    this.camera.quaternion.slerp(this._targetQuat, slerpFactor);
  }

  _handleDeviceMotion(event) {
    if (!this.active || this.xrSession) return;
    const now = performance.now();
    const dtMotion = this._lastMotionMs ? Math.min((now - this._lastMotionMs) / 1000, 0.1) : 0;
    this._lastMotionMs = now;

    // 1. 3D linear acceleration (with ZUPT zero-velocity clamp when stationary)
    const linAcc = event.acceleration;
    if (linAcc && Number.isFinite(linAcc.x) && Number.isFinite(linAcc.y) && Number.isFinite(linAcc.z) && dtMotion > 0) {
      this.hasMotionSensor = true;
      const linMag = Math.hypot(linAcc.x, linAcc.y, linAcc.z);
      if (linMag > 0.35) {
        this._stillMs = 0;
        // Device coordinates: +X right, +Y up (screen top), +Z out of screen (toward user)
        this._accelLocal.set(linAcc.x, linAcc.y, linAcc.z);
        this._accelWorld.copy(this._accelLocal).applyQuaternion(this.camera.quaternion);
        this._linearVel.addScaledVector(this._accelWorld, dtMotion);
        this._linearVel.clampLength(0, 1.8);
      } else {
        this._stillMs += dtMotion * 1000;
        if (this._stillMs > 120) {
          this._linearVel.multiplyScalar(0.5);
        }
      }
    }

    // 2. Step detection from accelerationIncludingGravity
    const acc = event.accelerationIncludingGravity;
    if (!acc || !Number.isFinite(acc.x) || !Number.isFinite(acc.y) || !Number.isFinite(acc.z)) return;

    this.hasMotionSensor = true;
    const mag = Math.hypot(acc.x, acc.y, acc.z);
    this._gravityEma = this._gravityEma * 0.9 + mag * 0.1;
    const dyn = mag - this._gravityEma;

    if (dyn < -0.45) {
      this._stepArmed = true;
    }
    if (this._stepArmed && dyn > 1.3 && (now - this._lastStepMs) > 340) {
      this._stepArmed = false;
      this._lastStepMs = now;
      this._stepCount++;
      this._pendingStepDistance = Math.min(this._pendingStepDistance + this.stepLength, 1.4);
    }
  }

  async startWebXRSession() {
    if (!this.xrSupported || !navigator.xr) return false;
    try {
      const session = await navigator.xr.requestSession('immersive-ar', {
        optionalFeatures: ['local-floor', 'local', 'dom-overlay'],
        domOverlay: { root: document.body },
      });

      if (this.stream) {
        this.stream.getTracks().forEach((t) => t.stop());
        this.stream = null;
      }
      this.hasLiveCamera = false;
      if (this.dom.cameraFeed) this.dom.cameraFeed.style.display = 'none';

      this.xrSession = session;
      this._xrAnchorReady = false;
      this._sceneAnchorPos.copy(this.camera.position);
      this.camera.getWorldDirection(this._forward);
      this._sceneAnchorYaw = yawFromDirection(this._forward.x, this._forward.z);

      this.renderer.xr.enabled = true;
      this.renderer.xr.setReferenceSpaceType('local-floor');
      try {
        await this.renderer.xr.setSession(session);
      } catch {
        this.renderer.xr.setReferenceSpaceType('local');
        await this.renderer.xr.setSession(session);
      }
      this._syncCanvasVisualMode();
      this._updateTwinToggleUI();

      if (this.dom.webxrBtn) {
        this.dom.webxrBtn.textContent = '⏹ Exit 6DoF';
        this.dom.webxrBtn.classList.add('active');
      }

      session.addEventListener('end', () => {
        const lastPose = this.getSceneCameraPose();
        this.xrSession = null;
        this.renderer.xr.enabled = false;
        this.worldGroup.position.set(0, 0, 0);
        this.worldGroup.quaternion.identity();
        if (lastPose?.position) {
          this.camera.position.copy(lastPose.position);
        }
        if (this.dom.webxrBtn) {
          this.dom.webxrBtn.textContent = '🎯 6DoF WebXR';
          this.dom.webxrBtn.classList.remove('active');
        }
        if (this.active) {
          this._attachSensorListeners();
          this._startCameraFeed().then(() => {
            this._syncCanvasVisualMode();
            this._updateTwinToggleUI();
            this._updateSensorPromptUI();
          });
        }
      });
      return true;
    } catch (err) {
      if (this.dom.liveStatus) {
        this.dom.liveStatus.textContent = `Using Camera + IMU (${err?.message || 'WebXR declined'})`;
      }
      return false;
    }
  }

  _updateWebXRPose(frame) {
    if (!this.xrSession || !frame) return;
    const refSpace = this.renderer.xr.getReferenceSpace();
    if (!refSpace) return;
    const pose = frame.getViewerPose(refSpace);
    if (!pose) return;

    const { position, orientation } = pose.transform;
    this._xrCamPos.set(position.x, position.y, position.z);
    this._xrCamQuat.set(orientation.x, orientation.y, orientation.z, orientation.w);

    this._tmpVec.set(0, 0, -1).applyQuaternion(this._xrCamQuat);
    const xrYaw = yawFromDirection(this._tmpVec.x, this._tmpVec.z);

    if (!this._xrAnchorReady) {
      this._xrAnchorReady = true;
      this._xrBasePos.copy(this._xrCamPos);
      this._xrBaseYaw = xrYaw;

      const yawDelta = normalizeAngleRad(this._xrBaseYaw - this._sceneAnchorYaw);
      this.worldGroup.quaternion.setFromAxisAngle(UP, yawDelta);
      this._rotatedAnchor.copy(this._sceneAnchorPos).applyQuaternion(this.worldGroup.quaternion);
      this.worldGroup.position.subVectors(this._xrBasePos, this._rotatedAnchor);
      this.worldGroup.updateMatrixWorld();
    }
  }

  /**
   * Returns current camera { position, forward } expressed in worldGroup local coordinates.
   */
  getSceneCameraPose() {
    if (this.xrSession && this._xrAnchorReady) {
      this.worldGroup.updateMatrixWorld();
      this._localCamPos.copy(this._xrCamPos);
      this.worldGroup.worldToLocal(this._localCamPos);

      this._localCamForward.set(0, 0, -1).applyQuaternion(this._xrCamQuat);
      this._invWorldQuat.copy(this.worldGroup.quaternion).invert();
      this._localCamForward.applyQuaternion(this._invWorldQuat).normalize();
      return { position: this._localCamPos, forward: this._localCamForward };
    }

    this.camera.getWorldDirection(this._localCamForward);
    return {
      position: this._localCamPos.copy(this.camera.position),
      forward: this._localCamForward,
    };
  }

  _moveVerticalClamped(deltaY) {
    if (!deltaY || !this.fpControls) return;
    const eyeHeight = this.fpControls.eyeHeight ?? 1.3;
    const minY = Math.max(this.fpControls.min?.y ?? 0.2, eyeHeight - 0.5);
    const maxY = Math.min(this.fpControls.max?.y ?? 3.5, eyeHeight + 0.5);
    this.camera.position.y = THREE.MathUtils.clamp(this.camera.position.y + deltaY, minY, maxY);
  }

  update(dt, xrFrame = null) {
    if (!this.active) return;

    if (this.xrSession) {
      this._updateWebXRPose(xrFrame);
    } else {
      if (this.hasDeviceOrientation) {
        this._applyIMUQuaternionAdaptive(dt);
      }

      this.camera.getWorldDirection(this._forward);
      this._forward.y = 0;
      if (this._forward.lengthSq() > 0.0001) {
        this._forward.normalize();
      } else {
        this._forward.set(0, 0, -1);
      }
      this._right.crossVectors(this._forward, UP).normalize();

      let dx = 0;
      let dz = 0;
      let dy = 0;

      // 1. Keyboard WASD / Arrow movement (desktop / accessibility)
      if (this.fpControls?.keys) {
        const keys = this.fpControls.keys;
        const speed = (this.fpControls.walkSpeed || 2.0) * (keys.sprint ? (this.fpControls.sprintMultiplier || 2) : 1);
        this._wish.set(0, 0, 0);
        if (keys.forward) this._wish.add(this._forward);
        if (keys.back) this._wish.sub(this._forward);
        if (keys.right) this._wish.add(this._right);
        if (keys.left) this._wish.sub(this._right);
        if (this._wish.lengthSq() > 0) {
          this._wish.normalize().multiplyScalar(speed * dt);
          dx += this._wish.x;
          dz += this._wish.z;
        }
      }

      // 2. Manual Hold-to-Walk or IMU step-detection forward displacement
      let stepAdvance = 0;
      if (this.isHoldingWalk) {
        stepAdvance = (this.fpControls?.walkSpeed || 1.6) * 0.85 * dt;
      } else if (this._pendingStepDistance > 0.001) {
        stepAdvance = Math.min(this._pendingStepDistance, 2.0 * dt);
        this._pendingStepDistance -= stepAdvance;
      }
      if (stepAdvance > 0) {
        dx += this._forward.x * stepAdvance;
        dz += this._forward.z * stepAdvance;
      }

      // 3. IMU linear velocity integration (decays smoothly via ZUPT)
      if (this._linearVel.lengthSq() > 0.001) {
        dx += this._linearVel.x * dt;
        dz += this._linearVel.z * dt;
        dy += this._linearVel.y * dt * 0.4;
        this._linearVel.multiplyScalar(Math.exp(-5 * dt));
      }

      // 4. Gyro-compensated visual optical flow on live camera frames -> smoothed velocity
      if (this.hasLiveCamera && this.dom.cameraFeed) {
        const flow = this.visualFlow.update(
          this.dom.cameraFeed,
          this.camera.quaternion,
          this.camera.fov,
          performance.now(),
        );
        if (flow) {
          const targetVx = (this._forward.x * flow.forward + this._right.x * flow.right) * 10;
          const targetVz = (this._forward.z * flow.forward + this._right.z * flow.right) * 10;
          const targetVy = flow.up * 5;
          const vBlend = 1 - Math.exp(-12 * dt);
          this._vioVel.x += (targetVx - this._vioVel.x) * vBlend;
          this._vioVel.y += (targetVy - this._vioVel.y) * vBlend;
          this._vioVel.z += (targetVz - this._vioVel.z) * vBlend;
        } else {
          this._vioVel.multiplyScalar(Math.exp(-8 * dt));
        }
        if (this._vioVel.lengthSq() > 0.0004) {
          dx += this._vioVel.x * dt;
          dz += this._vioVel.z * dt;
          dy += this._vioVel.y * dt;
        }
      }

      if ((dx !== 0 || dz !== 0) && this.fpControls) {
        this.fpControls.moveHorizontal(dx, dz);
      }
      if (dy !== 0) {
        this._moveVerticalClamped(dy);
      }
    }

    this.updateGuidance();
  }

  _setText(key, el, value) {
    if (!el || this._hudCache[key] === value) return;
    this._hudCache[key] = value;
    el.textContent = value;
  }

  _setRot(key, el, deg) {
    const rounded = Math.round(deg * 2) / 2;
    if (!el || this._hudCache[key] === rounded) return;
    this._hudCache[key] = rounded;
    el.style.transform = `rotate(${rounded}deg)`;
  }

  updateGuidance() {
    const {
      destinationEl,
      distanceEl,
      routeStatusEl,
      directionArrow,
      liveArrow,
      liveName,
      liveStatus,
      liveTurnPrompt,
      trackingBadge,
    } = this.dom;

    if (trackingBadge) {
      let badgeText;
      if (this.xrSession) {
        badgeText = 'WebXR 6DoF Tracking';
      } else if (this.hasLiveCamera && this.hasDeviceOrientation) {
        badgeText = this.hasMotionSensor
          ? `Camera + 3D IMU + VIO (${this._stepCount} steps)`
          : 'Camera + 3D IMU + Visual Flow';
      } else if (this.hasLiveCamera) {
        badgeText = !window.isSecureContext
          ? 'Live Camera · HTTPS needed for IMU'
          : 'Live Camera · Visual Flow + Drag';
      } else {
        badgeText = '3D Twin AR Preview';
      }
      this._setText('badge', trackingBadge, badgeText);
    }

    const guidance = this.navigationController.getGuidanceState();
    const target = this.poiManager.poiData.find((poi) => poi.id === this.poiManager.selectedPOIId);
    const camPose = this.getSceneCameraPose();
    const camPos = camPose.position;
    const camFwd = camPose.forward;

    if (!target || !Array.isArray(target.position) || target.position.length < 3) {
      this._setText('dest', destinationEl, this.poiManager.poiData.length
        ? 'Choose a destination'
        : 'No destinations configured');
      this._setText('dist', distanceEl, '—');
      this._setRot('dirArrow', directionArrow, 0);
      this._setRot('liveArrow', liveArrow, 0);
      this._setText('liveName', liveName, 'Tap a destination or floating POI');
      this._setText('liveTurn', liveTurnPrompt, 'Move & pan phone to explore POIs');
      const statusText = this.xrSession
        ? '6DoF tracking active · POIs locked in space'
        : this.hasDeviceOrientation
          ? '3D spatial tracking active · POIs locked to room'
          : !window.isSecureContext
            ? 'Open over HTTPS to enable phone IMU & camera'
            : 'Drag view or tap Enable Sensors for 3D tracking';
      this._setText('liveStatus', liveStatus, statusText);
      this._setText('routeStatus', routeStatusEl, this.poiManager.poiData.length
        ? 'Select a destination above or tap any floating POI pin.'
        : 'This scene has no saved points of interest.');
      return;
    }

    const label = target.label || target.name || 'Destination';
    const tp = target.position;
    let dirX = tp[0] - camPos.x;
    let dirZ = tp[2] - camPos.z;

    if (guidance.hasRoute && guidance.routeDirection) {
      dirX = guidance.routeDirection.x;
      dirZ = guidance.routeDirection.z;
    }

    const distance = Math.hypot(tp[0] - camPos.x, tp[2] - camPos.z);
    const distStr = `${distance.toFixed(1)} m`;
    this._setText('dest', destinationEl, label);
    this._setText('dist', distanceEl, distStr);

    this._forward.copy(camFwd);
    this._forward.y = 0;
    if (this._forward.lengthSq() < 0.0001) this._forward.set(0, 0, -1);
    this._forward.normalize();
    this._right.set(-this._forward.z, 0, this._forward.x);
    this._toTarget.set(dirX, 0, dirZ);

    const relRad = Math.atan2(this._toTarget.dot(this._right), this._toTarget.dot(this._forward));
    const relDeg = THREE.MathUtils.radToDeg(relRad);

    this._setRot('dirArrow', directionArrow, relDeg);
    this._setRot('liveArrow', liveArrow, relDeg);
    this._setText('liveName', liveName, `${label} · ${distStr}`);

    let turnText = 'Walk straight ahead';
    if (distance < 0.75) {
      turnText = 'Arrived at destination';
    } else if (Math.abs(relDeg) > 135) {
      turnText = 'Turn around';
    } else if (relDeg > 25) {
      turnText = `Turn right ${Math.round(relDeg)}°`;
    } else if (relDeg < -25) {
      turnText = `Turn left ${Math.round(-relDeg)}°`;
    }

    this._setText('liveTurn', liveTurnPrompt, turnText);
    this._setText('liveStatus', liveStatus, guidance.hasRoute
      ? 'Follow the blue floor path & 3D arrow'
      : 'Direct bearing · follow the arrow');
    this._setText('routeStatus', routeStatusEl, distance < 0.75
      ? 'You have arrived at the destination.'
      : guidance.hasRoute
        ? `${turnText} · obstacle-free path active`
        : `${turnText} · direct bearing`);
  }
}
