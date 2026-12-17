import * as THREE from 'three';

export class POIManager {
  constructor(scene, camera, renderer, containerEl, config = null) {
    this.scene = scene;
    this.camera = camera;
    this.renderer = renderer;
    this.containerEl = containerEl;
    this.config = config;

    this.poiData = [];
    this.markers = [];
    this.touchZones = [];
    this._portalTriggered = false;
    this.searchQuery = '';
    this.selectedPOIId = null;
    this.minimap = null;
    this.isARMode = false;
    this.isWalkMode = false;
    this.onSelectCallback = null;
    this._tempWorld = new THREE.Vector3();
    this._tempCam = new THREE.Vector3();
    this._tempProj = new THREE.Vector3();
    this._camWorldPos = new THREE.Vector3();
    this._localCamPos = new THREE.Vector3();

    this.zoneGroup = new THREE.Group();
    this.zoneGroup.name = 'poi-zone-polygons';
    this.scene.add(this.zoneGroup);

    this.initUI();
  }

  setConfig(config) {
    this.config = config;
  }

  setPOIs(pois) {
    this.poiData = Array.isArray(pois) ? pois : [];
    this.renderMarkers();
  }

  async loadPOILabels(activeScene) {
    try {
      const url = `/scenes/${activeScene}/poi_labels.json`;
      const res = await fetch(url, { cache: 'no-store' });
      const contentType = res.headers.get('content-type') || '';
      if (res.ok && contentType.toLowerCase().includes('json')) {
        const data = await res.json();
        console.log(`[POIManager] Loaded verified room POIs from ${url}`);
        if (data && data.objects) {
          this.setPOIs(data.objects);
        }
      } else {
        console.log(`[POIManager] No custom POIs defined yet for ${activeScene}`);
      }
    } catch (err) {
      console.warn('[POIManager] Notice while loading POI data:', err);
    }
  }

  initUI() {

    this.hudContainer = document.createElement('div');
    this.hudContainer.id = 'poi-hud';
    this.hudContainer.style.cssText = `
      position: absolute;
      top: 94px;
      right: 12px;
      z-index: 20;
      background: rgba(15, 18, 25, 0.85);
      backdrop-filter: blur(8px);
      border: 1px solid rgba(255, 255, 255, 0.15);
      border-radius: 8px;
      padding: 10px 12px;
      color: #e2e8f0;
      font-family: system-ui, -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif;
      font-size: 12px;
      min-width: 250px;
      box-shadow: 0 4px 14px rgba(0,0,0,0.35);
    `;

    this.hudContainer.innerHTML = `
      <div style="font-weight: 600; margin-bottom: 4px; display: flex; align-items: center; justify-content: space-between; gap: 8px;">
        <span>🏷️ Room POIs</span>
        <div style="display: flex; align-items: center; gap: 6px;">
          <span id="poi-count-tag" style="background:#3b82f6; color:#fff; font-size:10px; padding:1px 6px; border-radius:10px; font-weight: 600;">0 POIs</span>
          <button id="poi-list-toggle" type="button" aria-label="Hide POI list" aria-expanded="true"
            style="background:#222a35; border:1px solid #3c4856; color:#d0dae5; padding:2px 6px; border-radius:4px; font-size:10px; cursor:pointer;">Hide</button>
        </div>
      </div>
      <div id="poi-panel-content">
      <div style="font-size: 10px; color: #38bdf8; margin-bottom: 6px; font-weight: 500;">🧭 Select a POI to show route guidance</div>
      <div id="poi-results-list" style="max-height: 190px; overflow-y: auto; font-size: 11px; scrollbar-width: thin;">
        <div style="color: #94a3b8; font-style: italic;">Awaiting room definitions...</div>
      </div>
      </div>
    `;

    document.body.appendChild(this.hudContainer);

    this.resultsList = document.getElementById('poi-results-list');
    this.countTag = document.getElementById('poi-count-tag');
    this.poiPanelContent = document.getElementById('poi-panel-content');
    this.poiListToggle = document.getElementById('poi-list-toggle');
    this.resultsList.addEventListener('click', (event) => {
      const portalBtn = event.target.closest('.poi-list-portal');
      if (portalBtn && this.resultsList.contains(portalBtn)) {
        event.stopPropagation();
        const targetScene = portalBtn.getAttribute('data-scene');
        if (targetScene) {
          const item = this.poiData.find((p) => p.targetScene === targetScene);
          this.openLinkedScene(item || { targetScene });
        }
        return;
      }
      const row = event.target.closest('.poi-list-item');
      if (!row || !this.resultsList.contains(row)) return;
      const found = this.poiData.find((item) => item.id === row.getAttribute('data-id'));
      if (found) this.selectPOI(found);
    });
    this.poiListToggle.addEventListener('click', () => {
      const expanded = this.poiListToggle.getAttribute('aria-expanded') === 'true';
      this.poiPanelContent.hidden = expanded;
      this.poiListToggle.setAttribute('aria-expanded', String(!expanded));
      this.poiListToggle.setAttribute('aria-label', `${expanded ? 'Show' : 'Hide'} POI list`);
      this.poiListToggle.textContent = expanded ? 'Show' : 'Hide';
    });

    this.markerOverlay = document.createElement('div');
    this.markerOverlay.style.cssText = `
      position: absolute;
      top: 0; left: 0;
      width: 100%; height: 100%;
      pointer-events: none;
      z-index: 15;
    `;
    document.body.appendChild(this.markerOverlay);
  }

  renderMarkers() {
    this.markerOverlay.innerHTML = '';
    this.markers = [];
    this.touchZones = [];
    this.countTag.textContent = `${this.poiData.length} POIs`;

    // Clear existing 3D zone meshes
    while (this.zoneGroup.children.length > 0) {
      const c = this.zoneGroup.children[0];
      if (c.geometry) c.geometry.dispose();
      if (c.material) c.material.dispose();
      this.zoneGroup.remove(c);
    }

    this.poiData.forEach((item) => {
      // Create 3D Room Floor Zone Polygon if available
      if (item.polygon && item.polygon.length >= 3) {
        const shape = new THREE.Shape();
        const p0 = item.polygon[0];
        shape.moveTo(p0[0], p0[1]);
        for (let i = 1; i < item.polygon.length; i++) {
          shape.lineTo(item.polygon[i][0], item.polygon[i][1]);
        }
        shape.closePath();

        const geo = new THREE.ShapeGeometry(shape);
        geo.rotateX(Math.PI / 2); // Lay flat on XZ plane

        const colorHex = item.color || '#3b82f6';
        const mat = new THREE.MeshBasicMaterial({
          color: new THREE.Color(colorHex),
          transparent: true,
          opacity: 0.22,
          side: THREE.DoubleSide,
          depthWrite: false
        });

        const zoneMesh = new THREE.Mesh(geo, mat);
        zoneMesh.position.y = 0.02; // Just above floor plane
        zoneMesh.userData = { poiItem: item };
        this.zoneGroup.add(zoneMesh);

        // Add zone border outline
        const edges = new THREE.EdgesGeometry(geo);
        const lineMat = new THREE.LineBasicMaterial({ color: new THREE.Color(colorHex), linewidth: 2, transparent: true, opacity: 0.8 });
        const outline = new THREE.LineSegments(edges, lineMat);
        outline.position.y = 0.022;
        this.zoneGroup.add(outline);
      }

      // Create 3D Touch Loading Zone volume when touchTrigger is enabled
      if (item.touchTrigger && item.targetScene && Array.isArray(item.position) && item.position.length === 3) {
        const size = Array.isArray(item.size) && item.size.length === 3 ? item.size : [1.0, 1.8, 1.0];
        const [sx, sy, sz] = size.map((v) => Math.max(0.2, Number(v) || 1.0));
        const [cx, cy, cz] = item.position.map((v) => Number(v) || 0);
        const colorHex = item.color || '#f59e0b';

        const boxGeo = new THREE.BoxGeometry(sx, sy, sz);
        const boxMat = new THREE.MeshBasicMaterial({
          color: new THREE.Color(colorHex),
          transparent: true,
          opacity: 0.12,
          side: THREE.DoubleSide,
          depthWrite: false,
        });
        const triggerMesh = new THREE.Mesh(boxGeo, boxMat);
        triggerMesh.position.set(cx, cy, cz);
        triggerMesh.userData = { poiItem: item, isTouchTrigger: true };
        this.zoneGroup.add(triggerMesh);

        const edges = new THREE.EdgesGeometry(boxGeo);
        const lineMat = new THREE.LineBasicMaterial({
          color: new THREE.Color(colorHex),
          transparent: true,
          opacity: 0.85,
        });
        const outline = new THREE.LineSegments(edges, lineMat);
        outline.position.set(cx, cy, cz);
        this.zoneGroup.add(outline);

        this.touchZones.push({
          item,
          cx,
          cy,
          cz,
          halfX: sx * 0.5,
          halfY: sy * 0.5,
          halfZ: sz * 0.5,
          armed: false,
        });
      }
      const posRaw = new THREE.Vector3(...item.position);
      const posWorld = posRaw.clone();

      const el = document.createElement('div');
      el.className = 'poi-marker-pin';
      el.style.cssText = `
        position: absolute;
        left: 0;
        top: 0;
        transform: translate3d(-9999px, -9999px, 0) translate(-50%, -100%);
        will-change: transform;
        background: rgba(30, 41, 59, 0.92);
        border: 1.5px solid #60a5fa;
        color: #f8fafc;
        padding: 4px 8px;
        border-radius: 6px;
        font-size: 11px;
        font-weight: 500;
        pointer-events: auto;
        cursor: pointer;
        display: flex;
        align-items: center;
        gap: 5px;
        white-space: nowrap;
        box-shadow: 0 2px 8px rgba(0,0,0,0.4);
        transition: border-color 0.15s ease, background-color 0.15s ease;
        user-select: none;
      `;

      const isPortal = Boolean(item.targetScene);
      const isAlmirah = item.label.toLowerCase().includes('almirah');
      const isSuitcase = item.label.toLowerCase().includes('suitcase');
      const isBottle = item.label.toLowerCase().includes('bottle');
      const dotColor = isPortal ? '#f59e0b' : isAlmirah ? '#f59e0b' : isSuitcase ? '#10b981' : isBottle ? '#06b6d4' : '#3b82f6';
      if (isPortal) {
        el.style.borderColor = '#f59e0b';
      }

      const portalActionHtml = isPortal
        ? `<button type="button" class="poi-portal-btn" title="${item.note || 'Open linked scene'}" style="margin-left:4px;background:#b45309;color:#fffbeb;border:1px solid #f59e0b;border-radius:4px;padding:1px 6px;font-size:10px;font-weight:700;cursor:pointer;">${item.targetLabel || 'Enter'} ↗</button>`
        : '';

      el.innerHTML = `
        <span style="display:inline-block; width:8px; height:8px; border-radius:50%; background:${dotColor};"></span>
        <span>${item.label}</span>
        <span class="poi-dist" style="display:none; color:#7dd3fc; font-size:10px; font-weight:600;"></span>
        ${portalActionHtml}
      `;
      const distEl = el.querySelector('.poi-dist');
      const portalBtn = el.querySelector('.poi-portal-btn');
      if (portalBtn) {
        portalBtn.addEventListener('click', (event) => {
          event.stopPropagation();
          this.openLinkedScene(item);
        });
      }

      const markerRecord = {
        data: item,
        element: el,
        distEl,
        posWorld: posWorld,
        hovered: false,
        wasVisible: false,
        lastVisible: null,
        lastDistText: '',
        lastX: NaN,
        lastY: NaN,
        lastHovered: false,
        smoothedX: 0,
        smoothedY: 0,
        declutterY: 0,
      };

      el.addEventListener('mouseenter', () => {
        markerRecord.hovered = true;
        el.style.borderColor = '#93c5fd';
        el.style.zIndex = '25';
      });
      el.addEventListener('mouseleave', () => {
        markerRecord.hovered = false;
        el.style.borderColor = item.id === this.selectedPOIId ? '#38bdf8' : (item.targetScene ? '#f59e0b' : '#60a5fa');
        el.style.zIndex = item.id === this.selectedPOIId ? '22' : '15';
      });

      el.addEventListener('click', (event) => {
        event.stopPropagation();
        if (this.isARMode || this.isWalkMode) {
          this.selectPOI(item);
        } else {
          this.focusOnPOI(item);
        }
      });

      this.markerOverlay.appendChild(el);
      this.markers.push(markerRecord);
    });

    this.minimap?.setPOIs(this.poiData);
    this.updateResultsList();
  }

  updateResultsList() {
    if (!this.poiData.length) return;

    const filtered = this.poiData.filter(item =>
      !this.searchQuery ||
      item.label.toLowerCase().includes(this.searchQuery) ||
      item.category.toLowerCase().includes(this.searchQuery)
    );

    this.resultsList.innerHTML = filtered.map(item => `
      <div class="poi-list-item" data-id="${item.id}" style="
        padding: 4px 6px;
        border-radius: 4px;
        cursor: pointer;
        display: flex;
        justify-content: space-between;
        align-items: center;
        gap: 6px;
        margin-bottom: 2px;
        background: ${item.id === this.selectedPOIId ? 'rgba(59, 130, 246, 0.3)' : 'rgba(255,255,255,0.05)'};
        transition: background 0.15s ease;
      ">
        <span style="font-weight:500;">${item.targetScene ? '' : '📌 '}${item.label}</span>
        ${item.targetScene
          ? `<button type="button" class="poi-list-portal" data-scene="${item.targetScene}" title="${item.note || ''}" style="background:#b45309;color:#fffbeb;border:1px solid #f59e0b;border-radius:4px;padding:1px 6px;font-size:10px;font-weight:700;cursor:pointer;flex-shrink:0;">${item.targetLabel || 'Enter'} ↗</button>`
          : `<span style="color:#94a3b8; font-size:10px;">${item.views_count} views</span>`}
      </div>
    `).join('');

    this.resultsList.querySelectorAll('.poi-list-item').forEach(row => {
      row.addEventListener('mouseenter', () => {
        row.style.background = 'rgba(59, 130, 246, 0.2)';
      });
      row.addEventListener('mouseleave', () => {
        const selected = row.getAttribute('data-id') === this.selectedPOIId;
        row.style.background = selected ? 'rgba(59, 130, 246, 0.3)' : 'rgba(255,255,255,0.05)';
      });
    });
  }

  updateFilter() {
    this.updateResultsList();

    this.markers.forEach(m => {
      const match = !this.searchQuery ||
        m.data.label.toLowerCase().includes(this.searchQuery) ||
        m.data.category.toLowerCase().includes(this.searchQuery);

      m.element.style.display = match ? 'flex' : 'none';
    });
  }

  setControls(orbitControls) {
    this.orbitControls = orbitControls;
  }

  setMinimap(minimap) {
    this.minimap = minimap;
    this.minimap?.setPOIs(this.poiData);
  }

  setNavigationController(navController) {
    this.navController = navController;
  }

  setOnSelect(callback) {
    this.onSelectCallback = callback;
  }

  openLinkedScene(item) {
    if (!item?.targetScene || this._portalTriggered) return;
    this._portalTriggered = true;
    if (typeof document !== 'undefined' && document.pointerLockElement) {
      document.exitPointerLock?.();
    }
    const transitionEl = typeof document !== 'undefined' ? document.getElementById('scene-transition') : null;
    const transitionLabel = typeof document !== 'undefined' ? document.getElementById('scene-transition-label') : null;
    if (transitionEl && transitionLabel) {
      transitionEl.dataset.direction = 'to-scene';
      transitionLabel.textContent = `Loading ${item.targetLabel || item.targetScene}...`;
      transitionEl.classList.remove('active');
      void transitionEl.offsetWidth;
      transitionEl.classList.add('active');
    }
    setTimeout(() => {
      window.location.search = `?scene=${encodeURIComponent(item.targetScene)}`;
    }, 120);
  }

  setARMode(enabled) {
    this.isARMode = Boolean(enabled);
    this.markers.forEach((m) => {
      if (m.distEl) {
        m.distEl.style.display = this.isARMode ? 'inline' : 'none';
      }
      const selected = m.data.id === this.selectedPOIId;
      m.element.style.borderColor = selected ? '#22d3ee' : '#60a5fa';
      m.element.style.background = selected
        ? 'rgba(8, 47, 73, 0.94)'
        : 'rgba(15, 23, 42, 0.84)';
      m.element.style.zIndex = selected ? '22' : '15';
    });
  }

  setWalkMode(enabled) {
    this.isWalkMode = Boolean(enabled);
  }

  selectPOIAtScreenPoint(x, y) {
    const target = document.elementFromPoint(x, y)?.closest('.poi-marker-pin');
    const marker = this.markers.find((entry) => entry.element === target);
    if (!marker) return false;
    this.selectPOI(marker.data);
    return true;
  }

  selectPOI(item) {
    this.selectedPOIId = item.id;
    this.minimap?.setRoute([], item.id);
    this.navController?.navigateToPOI(item);
    this.updateResultsList();
    this.setARMode(this.isARMode);
    if (typeof this.onSelectCallback === 'function') {
      this.onSelectCallback(item);
    }
  }

  focusOnPOI(item) {
    console.log(`[POIManager] Focusing on ${item.label} at`, item.position);
    this.selectPOI(item);
    const targetPos = new THREE.Vector3(...item.position);

    const sizeMax = item.size ? Math.max(...item.size) : 0.8;
    const offsetDist = Math.max(1.2, Math.min(1.8, sizeMax * 0.35 + 1.1));

    let viewDir = this.camera.position.clone().sub(targetPos);
    if (viewDir.length() < 0.1) {
      viewDir.set(0.3, 0.4, 0.8);
    }
    viewDir.normalize();

    const cameraOffset = targetPos.clone().add(viewDir.multiplyScalar(offsetDist));
    cameraOffset.y = targetPos.y + (offsetDist * Math.tan(15 * (Math.PI / 180)));

    const startCamPos = this.camera.position.clone();
    const startTarget = this.orbitControls ? this.orbitControls.target.clone() : targetPos.clone();
    const startTime = performance.now();
    const duration = 800;

    const animateCam = (now) => {
      const elapsed = now - startTime;
      const progress = Math.min(1.0, elapsed / duration);
      const ease = 1 - Math.pow(1 - progress, 3);

      this.camera.position.lerpVectors(startCamPos, cameraOffset, ease);

      if (this.orbitControls) {
        this.orbitControls.target.lerpVectors(startTarget, targetPos, ease);
        this.orbitControls.update();
      } else {
        this.camera.lookAt(targetPos);
      }

      if (progress < 1.0) {
        requestAnimationFrame(animateCam);
      }
    };

    requestAnimationFrame(animateCam);
  }

  _hideMarker(m) {
    m.wasVisible = false;
    if (m.lastVisible !== false) {
      m.lastVisible = false;
      m.element.style.opacity = '0';
      m.element.style.visibility = 'hidden';
      m.element.style.pointerEvents = 'none';
    }
  }

  update(dt = 0.016) {
    if (!this.markers.length && !this.touchZones.length) return;

    const xrPresenting = Boolean(this.renderer?.xr?.isPresenting);
    const xrCam = xrPresenting ? this.renderer.xr.getCamera() : null;
    const activeCam = (xrCam?.cameras && xrCam.cameras.length > 0)
      ? xrCam.cameras[0]
      : (xrCam || this.camera);

    // Ensure world anchor and camera matrices are current before projecting
    this.scene.updateMatrixWorld();
    if (!xrPresenting) {
      activeCam.updateMatrixWorld();
    } else {
      activeCam.matrixWorldInverse.copy(activeCam.matrixWorld).invert();
    }
    activeCam.getWorldPosition(this._camWorldPos);

    if (!this._portalTriggered && this.touchZones.length > 0) {
      this._localCamPos.copy(this._camWorldPos);
      this.scene.worldToLocal(this._localCamPos);
      for (let i = 0; i < this.touchZones.length; i++) {
        const z = this.touchZones[i];
        const inside =
          Math.abs(this._localCamPos.x - z.cx) <= z.halfX &&
          Math.abs(this._localCamPos.y - z.cy) <= z.halfY &&
          Math.abs(this._localCamPos.z - z.cz) <= z.halfZ;
        if (!inside) {
          z.armed = true;
        } else if (z.armed) {
          console.log(`[POIManager] Touch loading zone entered (${z.item.id}) -> ${z.item.targetScene}`);
          this.openLinkedScene(z.item);
          break;
        }
      }
    }

    const width = window.innerWidth;
    const height = window.innerHeight;
    const widthHalf = width / 2;
    const heightHalf = height / 2;
    const nearLimit = -Math.max(activeCam.near || 0.05, 0.05);
    const declutterSmooth = 1 - Math.exp(-14 * dt);

    const screenPositions = [];

    for (let idx = 0; idx < this.markers.length; idx++) {
      const m = this.markers[idx];
      if (m.element.style.display === 'none') continue;

      this._tempWorld.copy(m.posWorld).applyMatrix4(this.scene.matrixWorld);
      this._tempCam.copy(this._tempWorld).applyMatrix4(activeCam.matrixWorldInverse);

      // Behind camera or nearer than near clipping plane
      if (this._tempCam.z >= nearLimit) {
        this._hideMarker(m);
        continue;
      }

      this._tempProj.copy(this._tempCam).applyMatrix4(activeCam.projectionMatrix);
      const rawX = (this._tempProj.x * widthHalf) + widthHalf;
      const rawY = -(this._tempProj.y * heightHalf) + heightHalf;

      if (!Number.isFinite(rawX) || !Number.isFinite(rawY)
        || rawX < -100 || rawX > width + 100 || rawY < -80 || rawY > height + 80) {
        this._hideMarker(m);
        continue;
      }

      if (!m.wasVisible) {
        m.wasVisible = true;
        m.smoothedX = rawX;
        m.smoothedY = rawY;
        m.declutterY = 0;
      } else if (this.isARMode) {
        // Velocity-adaptive screen smoothing eliminates 1-2px sensor jitter while staying responsive on pans
        const movePx = Math.hypot(rawX - m.smoothedX, rawY - m.smoothedY);
        const alpha = movePx > 16 ? 0.92 : movePx > 4 ? 0.65 : 0.35;
        m.smoothedX += (rawX - m.smoothedX) * alpha;
        m.smoothedY += (rawY - m.smoothedY) * alpha;
      } else {
        m.smoothedX = rawX;
        m.smoothedY = rawY;
      }

      if (this.isARMode && m.distEl) {
        const dist = this._camWorldPos.distanceTo(this._tempWorld);
        const distText = `${dist.toFixed(1)}m`;
        if (distText !== m.lastDistText) {
          m.lastDistText = distText;
          m.distEl.textContent = distText;
        }
      }

      // Smooth anti-overlap decluttering (prevents discrete 28px jumping)
      let targetDeclutter = 0;
      for (let p = 0; p < screenPositions.length; p++) {
        const prev = screenPositions[p];
        const dx = Math.abs(m.smoothedX - prev.x);
        const dy = Math.abs((m.smoothedY + targetDeclutter) - prev.y);
        if (dx < 120 && dy < 32) {
          targetDeclutter += 28;
        }
      }
      m.declutterY += (targetDeclutter - m.declutterY) * declutterSmooth;

      const drawX = m.smoothedX;
      const drawY = m.smoothedY + m.declutterY;
      screenPositions.push({ x: drawX, y: drawY, idx });

      if (m.lastVisible !== true) {
        m.lastVisible = true;
        m.element.style.visibility = 'visible';
        m.element.style.opacity = '1';
        m.element.style.pointerEvents = 'auto';
      }

      if (!Number.isFinite(m.lastX) || !Number.isFinite(m.lastY)
        || Math.abs(drawX - m.lastX) > 0.15
        || Math.abs(drawY - m.lastY) > 0.15
        || m.hovered !== m.lastHovered) {
        m.lastX = drawX;
        m.lastY = drawY;
        m.lastHovered = m.hovered;
        const scale = m.hovered ? ' scale(1.08)' : '';
        m.element.style.transform = `translate3d(${drawX.toFixed(1)}px, ${drawY.toFixed(1)}px, 0) translate(-50%, -100%)${scale}`;
      }
    }
  }
}
