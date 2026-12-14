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
    this.searchQuery = '';
    this.selectedPOIId = null;
    this.minimap = null;
    this.isARMode = false;
    this.onSelectCallback = null;
    this._tempWorld = new THREE.Vector3();
    this._tempCam = new THREE.Vector3();
    this._tempProj = new THREE.Vector3();
    this._camWorldPos = new THREE.Vector3();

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
      if (res.ok) {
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
      top: 55px;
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
      const posRaw = new THREE.Vector3(...item.position);
      const posWorld = posRaw.clone();

      const el = document.createElement('div');
      el.className = 'poi-marker-pin';
      el.style.cssText = `
        position: absolute;
        transform: translate(-50%, -100%);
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
        transition: transform 0.15s ease, border-color 0.15s ease;
        user-select: none;
      `;

      const isAlmirah = item.label.toLowerCase().includes('almirah');
      const isSuitcase = item.label.toLowerCase().includes('suitcase');
      const isBottle = item.label.toLowerCase().includes('bottle');
      const dotColor = isAlmirah ? '#f59e0b' : isSuitcase ? '#10b981' : isBottle ? '#06b6d4' : '#3b82f6';

      el.innerHTML = `
        <span style="display:inline-block; width:8px; height:8px; border-radius:50%; background:${dotColor};"></span>
        <span>${item.label}</span>
        <span class="poi-dist" style="display:none; color:#7dd3fc; font-size:10px; font-weight:600;"></span>
      `;
      const distEl = el.querySelector('.poi-dist');

      el.addEventListener('mouseenter', () => {
        el.style.transform = 'translate(-50%, -105%) scale(1.08)';
        el.style.borderColor = '#93c5fd';
        el.style.zIndex = '25';
      });
      el.addEventListener('mouseleave', () => {
        el.style.transform = 'translate(-50%, -100%) scale(1.0)';
        el.style.borderColor = item.id === this.selectedPOIId ? '#38bdf8' : '#60a5fa';
        el.style.zIndex = item.id === this.selectedPOIId ? '22' : '15';
      });

      el.addEventListener('click', (event) => {
        event.stopPropagation();
        if (this.isARMode) {
          this.selectPOI(item);
        } else {
          this.focusOnPOI(item);
        }
      });

      this.markerOverlay.appendChild(el);

      this.markers.push({
        data: item,
        element: el,
        distEl,
        posWorld: posWorld
      });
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
        margin-bottom: 2px;
        background: ${item.id === this.selectedPOIId ? 'rgba(59, 130, 246, 0.3)' : 'rgba(255,255,255,0.05)'};
        transition: background 0.15s ease;
      ">
        <span style="font-weight:500;">📌 ${item.label}</span>
        <span style="color:#94a3b8; font-size:10px;">${item.views_count} views</span>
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

  update() {
    if (!this.markers.length) return;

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

    const width = window.innerWidth;
    const height = window.innerHeight;
    const widthHalf = width / 2;
    const heightHalf = height / 2;
    const nearLimit = -Math.max(activeCam.near || 0.05, 0.05);

    const screenPositions = [];

    this.markers.forEach((m, idx) => {
      if (m.element.style.display === 'none') return;

      this._tempWorld.copy(m.posWorld).applyMatrix4(this.scene.matrixWorld);
      this._tempCam.copy(this._tempWorld).applyMatrix4(activeCam.matrixWorldInverse);
      // Behind camera or nearer than near clipping plane
      if (this._tempCam.z >= nearLimit) {
        m.element.style.opacity = '0';
        m.element.style.visibility = 'hidden';
        m.element.style.pointerEvents = 'none';
        return;
      }

      this._tempProj.copy(this._tempCam).applyMatrix4(activeCam.projectionMatrix);
      let x = (this._tempProj.x * widthHalf) + widthHalf;
      let y = -(this._tempProj.y * heightHalf) + heightHalf;

      if (!Number.isFinite(x) || !Number.isFinite(y)
        || x < -100 || x > width + 100 || y < -80 || y > height + 80) {
        m.element.style.opacity = '0';
        m.element.style.visibility = 'hidden';
        m.element.style.pointerEvents = 'none';
        return;
      }

      if (this.isARMode && m.distEl) {
        const dist = this._camWorldPos.distanceTo(this._tempWorld);
        m.distEl.textContent = `${dist.toFixed(1)}m`;
      }

      // Anti-overlap decluttering: offset overlapping markers
      for (const prev of screenPositions) {
        const dx = Math.abs(x - prev.x);
        const dy = Math.abs(y - prev.y);
        if (dx < 120 && dy < 32) {
          y += 28; // Shift downwards to avoid occlusion
        }
      }

      screenPositions.push({ x, y, idx });

      m.element.style.visibility = 'visible';
      m.element.style.opacity = '1';
      m.element.style.pointerEvents = 'auto';
      m.element.style.left = `${x}px`;
      m.element.style.top = `${y}px`;
    });
  }
}
