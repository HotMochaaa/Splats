import * as THREE from 'three';

export class NavigationController {
  constructor(scene, camera, orbitControls, fpControls = null) {
    this.scene = scene;
    this.camera = camera;
    this.orbitControls = orbitControls;
    this.fpControls = fpControls;

    this.navData = null;
    this.activePath = null;
    this.pathLine = null;
    this.waypoints = [];
    this.isAutoWalking = false;
    this.autoWalkIndex = 0;
    this.autoWalkSpeed = 1.6; // m/s
    this.pulseTime = 0;

    this.navGroup = new THREE.Group();
    this.navGroup.name = 'navigation-layer';
    this.scene.add(this.navGroup);

    this.debugGroup = new THREE.Group();
    this.debugGroup.name = 'debug-navmesh-layer';
    this.debugGroup.visible = false;
    this.scene.add(this.debugGroup);

    this.initUI();
  }

  toggleDebugOverlay(enabled) {
    this.debugGroup.visible = enabled;
    console.log('[NavigationController] Debug Nav overlay:', enabled ? 'ENABLED' : 'DISABLED');
  }

  buildDebugMeshes() {
    if (!this.navData || !this.navData.metadata) return;

    while (this.debugGroup.children.length > 0) {
      const c = this.debugGroup.children[0];
      if (c.geometry) c.geometry.dispose();
      if (c.material) c.material.dispose();
      this.debugGroup.remove(c);
    }

    const meta = this.navData.metadata;
    const cs = meta.cell_size;

    // 1. Level Ground Floor Plane Grid
    const floorWidth = meta.max_x - meta.min_x + 2.0;
    const floorDepth = meta.max_z - meta.min_z + 2.0;
    const centerX = (meta.min_x + meta.max_x) / 2.0;
    const centerZ = (meta.min_z + meta.max_z) / 2.0;

    const gridHelper = new THREE.GridHelper(Math.max(floorWidth, floorDepth), Math.round(Math.max(floorWidth, floorDepth) / 0.5), 0x06b6d4, 0x1e293b);
    gridHelper.position.set(centerX, 0.005, centerZ);
    this.debugGroup.add(gridHelper);

    // 2. Obstacles and Walkable cell visualization (InstancedMesh for fast 60fps rendering)
    const walkableCells = [];
    const grid = this.navData.grid_rle;

    if (grid) {
      const h = grid.length;
      const w = grid[0].length;

      for (let gz = 0; gz < h; gz++) {
        for (let gx = 0; gx < w; gx++) {
          const val = grid[gz][gx];
          const wx = meta.min_x + (gx + 0.5) * cs;
          const wz = meta.min_z + (gz + 0.5) * cs;
          if (val === 1) {
            walkableCells.push([wx, wz]);
          }
        }
      }
    }

    // 2. InstancedMesh for Walkable Green Tiles (translucent green quads at Y=0.02)
    if (walkableCells.length > 0) {
      const tileGeo = new THREE.PlaneGeometry(cs * 0.95, cs * 0.95);
      tileGeo.rotateX(-Math.PI / 2);
      const tileMat = new THREE.MeshBasicMaterial({ color: 0x10b981, transparent: true, opacity: 0.45, depthWrite: false, side: THREE.DoubleSide });
      const instMesh = new THREE.InstancedMesh(tileGeo, tileMat, walkableCells.length);
      const dummy = new THREE.Object3D();

      walkableCells.forEach((c, idx) => {
        dummy.position.set(c[0], 0.02, c[1]);
        dummy.updateMatrix();
        instMesh.setMatrixAt(idx, dummy.matrix);
      });
      instMesh.instanceMatrix.needsUpdate = true;
      this.debugGroup.add(instMesh);
    }

    // 3. InstancedMesh for Obstacle Cells (by source or unified)
    if (this.navData.sparse_only_cells || this.navData.splat_only_cells) {
      const addCategoryMesh = (cells, colorHex) => {
        if (!cells || cells.length === 0) return;
        const boxGeo = new THREE.BoxGeometry(cs * 0.92, 0.45, cs * 0.92);
        const boxMat = new THREE.MeshBasicMaterial({ color: colorHex, transparent: true, opacity: 0.60, depthWrite: false });
        const mesh = new THREE.InstancedMesh(boxGeo, boxMat, cells.length);
        const dummy = new THREE.Object3D();
        cells.forEach((c, idx) => {
          dummy.position.set(c[0], 0.25, c[1]);
          dummy.updateMatrix();
          mesh.setMatrixAt(idx, dummy.matrix);
        });
        mesh.instanceMatrix.needsUpdate = true;
        this.debugGroup.add(mesh);
      };
      addCategoryMesh(this.navData.sparse_only_cells, 0xf59e0b); // Amber: sparse-only
      addCategoryMesh(this.navData.splat_only_cells, 0xef4444);  // Red: splat-only
      addCategoryMesh(this.navData.both_cells, 0xa855f7);        // Purple: both
    } else {
      const obstacleCells = this.navData.obstacle_cells || [];
      if (obstacleCells.length > 0) {
        const boxGeo = new THREE.BoxGeometry(cs * 0.92, 0.5, cs * 0.92);
        const boxMat = new THREE.MeshBasicMaterial({ color: 0xef4444, transparent: true, opacity: 0.40, depthWrite: false });
        const obsMesh = new THREE.InstancedMesh(boxGeo, boxMat, obstacleCells.length);
        const dummy = new THREE.Object3D();

        obstacleCells.forEach((c, idx) => {
          dummy.position.set(c[0], 0.25, c[1]);
          dummy.updateMatrix();
          obsMesh.setMatrixAt(idx, dummy.matrix);
        });
        obsMesh.instanceMatrix.needsUpdate = true;
        this.debugGroup.add(obsMesh);
      }
    }

    // 3. Render all precomputed paths in the debug group as bright cyan ribbons
    if (this.navData.paths) {
      for (const [key, p] of Object.entries(this.navData.paths)) {
        if (!p.waypoints || p.waypoints.length < 2) continue;
        const pts = p.waypoints.map(w => new THREE.Vector3(w[0], 0.03, w[2]));
        const lineGeo = new THREE.BufferGeometry().setFromPoints(pts);
        const lineMat = new THREE.LineBasicMaterial({ color: 0xf59e0b, transparent: true, opacity: 0.6, linewidth: 2 });
        this.debugGroup.add(new THREE.Line(lineGeo, lineMat));
      }
    }

    console.log(`[NavigationController] Built debug overlay: ${walkableCells.length} walkable navmesh tiles.`);
  }

  setControls(orbitControls, fpControls) {
    this.orbitControls = orbitControls;
    this.fpControls = fpControls;
  }

  async loadNavMesh(sceneId) {
    try {
      const isDiag = typeof location !== 'undefined' && new URLSearchParams(location.search).has('diagnose');
      const url = isDiag ? `/scenes/${sceneId}/diagnostic_navmesh.json` : `/scenes/${sceneId}/navmesh.json`;
      const res = await fetch(url, { cache: 'no-store' });
      if (res.ok) {
        this.navData = await res.json();
        console.log(`[NavigationController] Loaded NavMesh for ${sceneId}:`, this.navData.metadata);
        this.buildDebugMeshes();
        if (typeof location !== 'undefined' && new URLSearchParams(location.search).has('debug_nav')) {
          this.toggleDebugOverlay(true);
        }
      } else {
        console.warn(`[NavigationController] No NavMesh found at ${url}`);
      }
    } catch (e) {
      console.warn('[NavigationController] Failed loading navmesh:', e);
    }
  }

  initUI() {
    this.hudPill = document.createElement('div');
    this.hudPill.id = 'nav-hud-pill';
    this.hudPill.style.cssText = `
      position: fixed;
      bottom: 24px;
      left: 50%;
      transform: translateX(-50%);
      background: rgba(15, 23, 42, 0.92);
      border: 1px solid #38bdf8;
      border-radius: 9999px;
      padding: 8px 18px;
      color: #f8fafc;
      font-family: system-ui, sans-serif;
      font-size: 13px;
      font-weight: 500;
      display: none;
      align-items: center;
      gap: 12px;
      z-index: 30;
      box-shadow: 0 4px 20px rgba(0, 0, 0, 0.5), 0 0 12px rgba(56, 189, 248, 0.35);
      backdrop-filter: blur(8px);
    `;

    this.hudPill.innerHTML = `
      <span style="display:inline-flex; align-items:center; gap:6px;">
        <span style="display:inline-block; width:8px; height:8px; border-radius:50%; background:#22c55e; box-shadow:0 0 8px #22c55e;"></span>
        <span id="nav-target-name">Navigating...</span>
      </span>
      <span style="color:#94a3b8;">|</span>
      <span id="nav-stats" style="color:#38bdf8; font-weight:600;">0.0 units · 0s</span>
      <button id="btn-auto-walk" style="
        background: #0284c7; border: none; color: #fff; padding: 4px 10px; border-radius: 6px;
        cursor: pointer; font-size: 12px; font-weight: 600; display: inline-flex; align-items: center; gap: 4px;
      ">🚶 Auto-Walk</button>
      <button id="btn-clear-nav" style="
        background: #334155; border: none; color: #cbd5e1; padding: 4px 8px; border-radius: 6px;
        cursor: pointer; font-size: 12px;
      ">✕</button>
    `;

    document.body.appendChild(this.hudPill);

    this.btnAutoWalk = this.hudPill.querySelector('#btn-auto-walk');
    this.btnClearNav = this.hudPill.querySelector('#btn-clear-nav');
    this.targetNameEl = this.hudPill.querySelector('#nav-target-name');
    this.statsEl = this.hudPill.querySelector('#nav-stats');

    this.btnAutoWalk.addEventListener('click', () => {
      this.toggleAutoWalk();
    });

    this.btnClearNav.addEventListener('click', () => {
      this.clearPath();
    });
  }

  navigateToPOI(poiItem) {
    if (!this.navData) {
      console.warn('[NavigationController] NavData not loaded yet.');
      return;
    }

    const targetPos = poiItem.position;
    const camPos = this.camera.position;

    // Match POI with flexible ID matching (handles underscores and hyphens)
    const normId = poiItem.id.replace(/[-_]/g, '').toLowerCase();
    let selectedPath = null;
    if (this.navData.paths) {
      for (const [key, p] of Object.entries(this.navData.paths)) {
        const toNorm = (p.to || '').replace(/[-_]/g, '').toLowerCase();
        const fromNorm = (p.from || '').replace(/[-_]/g, '').toLowerCase();
        if (p.to === poiItem.id || p.from === poiItem.id ||
          toNorm.includes(normId) || normId.includes(toNorm) ||
          fromNorm.includes(normId) || normId.includes(fromNorm)) {
          selectedPath = p;
          break;
        }
      }
    }

    if (!selectedPath && this.navData.pois) {
      // Find closest POI to current camera position
      let closestPoi = null, minDist = Infinity;
      for (const p of this.navData.pois) {
        const d = Math.hypot(p.pos[0] - camPos.x, p.pos[2] - camPos.z);
        if (d < minDist) {
          minDist = d;
          closestPoi = p;
        }
      }
      if (closestPoi) {
        const key1 = `${closestPoi.id}->${poiItem.id}`;
        const key2 = `${poiItem.id}->${closestPoi.id}`;
        selectedPath = this.navData.paths[key1] || this.navData.paths[key2];
      }
    }

    if (selectedPath) {
      const waypoints = selectedPath.waypoints.map(w => new THREE.Vector3(w[0], 0.04, w[2]));
      this.renderFloorPath(waypoints, poiItem.label || poiItem.name, selectedPath.distance_m, selectedPath.eta_seconds);
    } else {
      console.warn('[NavigationController] No direct path found for POI:', poiItem);
    }
  }

  renderFloorPath(waypoints, targetName, distanceM, etaS) {
    this.clearPathVisuals();
    this.waypoints = waypoints;

    // Create ribbon line geometry
    const curve = new THREE.CatmullRomCurve3(waypoints);
    const points = curve.getPoints(Math.max(50, waypoints.length * 10));
    const geometry = new THREE.BufferGeometry().setFromPoints(points);

    const material = new THREE.LineBasicMaterial({
      color: 0x38bdf8,
      linewidth: 3,
      transparent: true,
      opacity: 0.95
    });

    this.pathLine = new THREE.Line(geometry, material);
    this.navGroup.add(this.pathLine);

    // Add waypoint markers
    const markerGeo = new THREE.RingGeometry(0.12, 0.18, 24);
    markerGeo.rotateX(-Math.PI / 2);
    const markerMat = new THREE.MeshBasicMaterial({ color: 0x22c55e, side: THREE.DoubleSide });

    waypoints.forEach(pt => {
      const ring = new THREE.Mesh(markerGeo, markerMat);
      ring.position.copy(pt);
      ring.position.y = 0.05;
      this.navGroup.add(ring);
    });

    // Update HUD Pill
    this.targetNameEl.textContent = targetName;
    this.statsEl.textContent = `${distanceM} units · ~${etaS}s walk`;
    this.hudPill.style.display = 'flex';
    this.isAutoWalking = false;
    this.btnAutoWalk.textContent = '🚶 Auto-Walk';
  }

  toggleAutoWalk() {
    if (this.isAutoWalking) {
      this.isAutoWalking = false;
      this.btnAutoWalk.textContent = '🚶 Auto-Walk';
    } else {
      if (this.waypoints.length < 2) return;
      this.isAutoWalking = true;
      this.autoWalkIndex = 0;
      this.btnAutoWalk.textContent = '⏸ Pause';
    }
  }

  clearPathVisuals() {
    while (this.navGroup.children.length > 0) {
      const child = this.navGroup.children[0];
      if (child.geometry) child.geometry.dispose();
      if (child.material) child.material.dispose();
      this.navGroup.remove(child);
    }
  }

  clearPath() {
    this.isAutoWalking = false;
    this.clearPathVisuals();
    this.hudPill.style.display = 'none';
    this.waypoints = [];
  }

  update(dt) {
    this.pulseTime += dt;
    if (this.pathLine && this.pathLine.material) {
      this.pathLine.material.opacity = 0.75 + 0.25 * Math.sin(this.pulseTime * 4.0);
    }

    if (this.isAutoWalking && this.waypoints.length > 1) {
      const targetWp = this.waypoints[this.autoWalkIndex];
      const targetPos = new THREE.Vector3(targetWp.x, 1.55, targetWp.z);
      const curPos = this.camera.position;

      const toTarget = targetPos.clone().sub(curPos);
      toTarget.y = 0;
      const dist = toTarget.length();

      if (dist < 0.2) {
        this.autoWalkIndex++;
        if (this.autoWalkIndex >= this.waypoints.length) {
          this.isAutoWalking = false;
          this.btnAutoWalk.textContent = '✅ Arrived';
          return;
        }
      } else {
        toTarget.normalize();
        curPos.addScaledVector(toTarget, this.autoWalkSpeed * dt);
        curPos.y = 1.55;

        // Smooth camera heading
        const lookTarget = targetPos.clone().add(toTarget.clone().multiplyScalar(2.0));
        this.camera.lookAt(lookTarget);
        if (this.orbitControls) {
          this.orbitControls.target.copy(lookTarget);
        }
      }
    }
  }
}
